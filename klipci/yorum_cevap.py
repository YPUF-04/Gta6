"""Yorumlara otomatik, yoruma UYGUN ve samimi cevaplar (Instagram, YouTube, Facebook, Threads).

Cevapları ücretsiz Gemini yazar (olmazsa bilgisayardaki Claude). Kötü / spam / hakaret içeren yorumlara cevap
yazılmaz. Cevaplarda bağlantı, etiket (@ / #) ve söz verme ("yarın yaparım") yoktur."""
from __future__ import annotations

import json
import logging
import re

log = logging.getLogger(__name__)

EN_FAZLA_UZUNLUK = 180

TUR_ACIKLAMA = {
    "arena_top": ("renkli top karakterlerin (ateş, ayna, kara delik, zar, katana...) arenada dövüştüğü simülasyon videoları",
                  "simulation videos where colorful ball characters (fire, mirror, black hole, dice, katana...) fight in an arena"),
    "arena_ozel": ("ünlü kahramanların (Goku, Naruto, Batman...) top hâlinde arenada dövüştüğü simülasyon videoları",
                   "simulation videos where famous heroes (Goku, Naruto, Batman...) fight as balls in an arena"),
    "arena_gunluk": ("meslekleri temsil eden top karakterlerin dövüştüğü simülasyon videoları",
                     "simulation videos where balls representing jobs fight each other"),
    "hikaye": ("3D animasyonlu kısa hikâye bölümleri (dizi gibi, her gün yeni bölüm)",
               "short 3D animated story episodes (like a series, new episode every day)"),
    "gta": ("GTA yayınlarından komik ve heyecanlı kısa klipler", "funny and exciting short clips from GTA streams"),
}


def _istem(yorumlar: list[dict], tur: str, dil: str, video: str) -> str:
    tr = dil == "tr"
    acik = TUR_ACIKLAMA.get(tur, TUR_ACIKLAMA["gta"])[0 if tr else 1]
    liste = "\n".join(json.dumps({"id": y["id"], "kim": y.get("kim", ""), "video": y.get("video") or video or "-",
                                  "yorum": y["metin"][:400]}, ensure_ascii=False) for y in yorumlar)
    dil_ad = "Türkçe" if tr else "English"
    return f"""You manage a social media account that posts {acik}.
Each comment line also says which video it is under ("video").
Write a reply to each viewer comment below, as the account owner. Rules:
- Reply in {dil_ad} (if the comment is clearly in another language, reply in that language).
- The reply must fit what the person actually said: answer their question, react to their joke, thank them for praise,
  agree warmly with an idea. Never a generic copy-paste reply; each reply different.
- Short and natural like a real friendly person: 1 sentence, max 2, under {EN_FAZLA_UZUNLUK} characters. 0-2 emojis.
- If they suggest a fight / character / story idea: say you love the idea and noted it. NEVER promise a date or say it
  is already made.
- No links, no @mentions, no hashtags, no asking for money, no begging for follows (a light "stay tuned" is fine rarely).
- Never insult, argue, or talk about politics, religion, or anyone's private life.
- If a comment is spam, a link, hateful, sexual, insulting, or meaningless, return an empty string for it (no reply).
Comments (one JSON per line):
{liste}

Return ONLY a JSON object mapping each id to its reply text, e.g. {{"123": "reply", "456": ""}}."""


_YASAK = re.compile(r"https?://|www\.|\.com\b|@\w|#\w", re.I)


def temizle(metin: str) -> str:
    """Modelin cevabını güvenli hale getir: bağlantı / etiket / hashtag varsa cevap verilmez."""
    m = re.sub(r"\s+", " ", str(metin or "")).strip().strip('"').strip()
    if not m or _YASAK.search(m):
        return ""
    if len(m) > EN_FAZLA_UZUNLUK + 40:
        kes = m[:EN_FAZLA_UZUNLUK + 40]
        nokta = max(kes.rfind("."), kes.rfind("!"), kes.rfind("?"))
        m = kes[:nokta + 1] if nokta > 40 else ""
    return m


def cevaplar_yaz(yorumlar: list[dict], tur: str, dil: str, video: str = "", yazici=None) -> dict[str, str]:
    """{yorum id: cevap}. Cevap verilmeyecek yorumlar listede olmaz."""
    yorumlar = [y for y in yorumlar if y.get("id") and str(y.get("metin", "")).strip()]
    if not yorumlar:
        return {}
    if yazici is None:
        from . import hikaye_yazar as hy

        def yazici(istem: str) -> str:
            return hy.gemini_yaz(istem, sicaklik=0.9) or hy.yazdir(istem, sicaklik=0.9)
    try:
        ham = yazici(_istem(yorumlar, tur, dil, video))
    except Exception as e:  # noqa: BLE001
        log.warning("yorum cevapları yazılamadı: %r", e)
        return {}
    ham = re.sub(r"```(?:json)?", "", ham or "")
    a, b = ham.find("{"), ham.rfind("}")
    if a < 0 or b <= a:
        return {}
    try:
        j = json.loads(ham[a:b + 1])
    except ValueError:
        return {}
    gecerli = {str(y["id"]) for y in yorumlar}
    out = {}
    for k, v in j.items():
        if str(k) in gecerli:
            c = temizle(v)
            if c:
                out[str(k)] = c
    return out


# ---------------------------------------------------------------- ilk yorum: izleyiciyi konuşturan soru
ILK_YORUM = {
    "arena": {
        "tr": ["Sence kim kazandı? Bir sonraki dövüşü sen seç: yoruma iki karakter yaz 👇",
               "Bu maçı tahmin edebildin mi? 🔥 Sıradaki kapışmayı yorumlara yaz, en çok istenen yapılıyor!",
               "Kazananı baştan bilen var mı? 😅 Sıradaki dövüş için 2, 3 ya da 4 karakter yaz 👇",
               "Rövanş olsun mu? 🤔 Yoruma 'rövanş' ya da görmek istediğin yeni eşleşmeyi yaz!"],
        "en": ["Who did you think would win? Pick the next fight: comment two characters 👇",
               "Did you call it? 🔥 Comment the next matchup, the most requested one gets made!",
               "Anyone guess the winner from the start? 😅 Comment 2, 3 or 4 characters for the next battle 👇",
               "Rematch? 🤔 Comment 'rematch' or the new matchup you want to see!"],
    },
    "hikaye": {
        "tr": ["Sence sonraki bölümde ne olacak? Tahminini yaz, en iyi fikir hikayeye girebilir 👇",
               "Sen olsan ne yapardın? 🤔 Yorumlara yaz!",
               "Bu bölümde en çok kimi sevdin? Yorumlara yaz, sonraki bölümde daha çok görünsün 👇"],
        "en": ["What do you think happens next? Comment your guess, the best idea might make it into the story 👇",
               "What would you have done? 🤔 Tell us in the comments!",
               "Who was your favorite in this episode? Comment and they'll get more screen time 👇"],
    },
    "gta": {
        "tr": ["En komik an hangisiydi? 😂 Yorumlara yaz!", "Sen olsan ne yapardın? 😅 Yaz bakalım 👇",
               "Bundan daha iyi bir an gördün mü? 🔥 Yorumlara yaz, sıradaki videoya bakalım!"],
        "en": ["What was the funniest part? 😂 Comment below!", "What would you have done here? 😅 Tell us 👇",
               "Seen a crazier moment than this? 🔥 Comment it, we might clip it next!"],
    },
}


def ilk_yorum(tur: str, dil: str, rnd=None) -> str:
    import random
    rnd = rnd or random
    grup = ILK_YORUM["arena" if tur.startswith("arena") else ("hikaye" if tur == "hikaye" else "gta")]
    return rnd.choice(grup["tr" if dil == "tr" else "en"])
