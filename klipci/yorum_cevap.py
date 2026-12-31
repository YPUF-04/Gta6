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
    "satranc": ("günlük satranç bulmacaları (2-3 hamlede mat, önce düşünme süresi sonra çözüm)",
                "daily chess puzzles (mate in 2 or 3: thinking time first, then the solution)"),
}


TON = {
    "tr": ("Write like a friendly young Turkish creator replying on their own channel: natural spoken Turkish, warm, "
           "a bit playful, never formal (no 'değerli izleyicimiz', no 'Merhaba,'). Correct Turkish spelling with ç ş ğ ı ö ü."),
    "en": "Write like a friendly young creator replying on their own channel: natural, warm, a bit playful, never formal.",
}

ISTEK_NOTU = {
    "arena": ("Fight requests in comments are really read by our system: comments naming 2, 3 or 4 characters are queued "
              "and made into videos. So if someone suggests a matchup, you may say it's on the list (but never a date)."),
    "hikaye": "Story ideas from comments are read when writing new episodes, but never promise a specific plot.",
    "gta": "",
    "satranc": ("Viewers try to solve the puzzle. The video info has the full correct solution: if a comment gives a "
                "move, tell them warmly whether it is the right first move (the video shows the solution anyway). "
                "Chess notation may be in Turkish (Ş=K king, V=Q queen, K=R rook, F=B bishop, A=N knight). "
                "Never invent moves that are not in the video info."),
}


# İyi cevap örnekleri (modele ton ve "yoruma özel olma" seviyesini göstermek için; aynen kopyalanmaz)
ORNEK = {
    "arena": {
        "tr": [("ateş topu niye hep kazanıyor ya", "Ateş topu bu ara gerçekten çok formda 🔥 Sence onu kim durdurur?"),
               ("kara delik vs ayna yapın lütfen", "Kara delik ayna'yı yutar mı, ayna onu yansıtır mı 🤯 Listeye yazdık!"),
               ("zar kazanır demiştim 😎", "Tahmin tuttu, helal 😎 Sıradaki maçta kimin kazanacağını da bil bakalım!"),
               ("sıkıcı olmuş bu sefer", "Haklısın, bu maç biraz uzun sürdü 😅 Sıradakini daha hızlı ve sert yapacağız!"),
               ("aga yine ateş kazandı 🙄", "Ateş biraz fazla şımardı galiba 😅 Onu yenebilecek bir top söyle, deneyelim!"),
               ("😂😂😂", "O son vuruşa biz de böyle güldük 😂"),
               ("neden hiç cevap vermiyorsun ya", "Buradayız, gördük seni 🙌 Hangi dövüşü görmek istersin, söyle hemen sıraya alalım!")],
        "en": [("why does fire always win", "Fire is on a crazy streak lately 🔥 Who do you think can finally stop it?"),
               ("do black hole vs mirror pls", "Black hole vs mirror would be wild 🤯 It's on the list!"),
               ("called it, dice wins 😎", "You called it 😎 Now guess the winner of the next one!")],
    },
    "hikaye": {
        "tr": [("annesi çok haksızlık yaptı ya", "Aynen, o sahnede biz de çok üzüldük 😢 Sence affetmeli mi?"),
               ("2. bölüm ne zaman", "Her gün yeni bölüm geliyor 🎬 Sence ne olacak, tahminin ne?"),
               ("bu tam benim hayatım 😂", "Herkesin evinde bir tane var galiba 😂 Senin evde bu kim?"),
               ("😢😢", "O sahne bizi de çok etkiledi 😢 Sonraki bölümde işler düzelecek mi dersin?"),
               ("bana da cevap verin artık", "Tabii ki 🙌 Her yorumu okuyoruz, seninki de gözümüzden kaçmadı. Hikayede en çok kimi seviyorsun?")],
        "en": [("the mom was so unfair", "Right? That scene hurt 😢 Do you think he should forgive her?"),
               ("when is part 2", "New episodes drop every day 🎬 What do you think happens next?"),
               ("this is literally my life 😂", "Every family has one of these 😂 Who is it in yours?")],
    },
    "gta": {
        "tr": [("en son sahne efsane 😂", "O son saniye bizi de bitirdi 😂 Sen olsan kaçar mıydın?"),
               ("polis neden öyle yaptı", "Polis o an tamamen kafayı yedi 😅 GTA'da her şey mümkün!")],
        "en": [("the ending is legendary 😂", "That last second got us too 😂 Would you have run?"),
               ("why did the cop do that", "That cop completely lost it 😅 Anything can happen in GTA!")],
    },
    "satranc": {
        "tr": [("ah6 şah", "Aynen, Ah6+ ile başlıyor ♟️ Gerisini de buldun mu?"),
               ("buldum ama 10 saniyede değil 😅", "Bulmak önemli, süre sonra gelir 😅 Yarınkini daha hızlı bulursun!"),
               ("vezir alırım", "Güzel fikir ama burada vezir almak matı kaçırıyor 🤔 İlk hamle bir şah çekiyor!"),
               ("çok kolaydı", "Usta göz 😎 Daha zorunu görmek ister misin?")],
        "en": [("nh6 check", "Yes, Nh6+ is the start ♟️ Did you see the rest too?"),
               ("too easy", "Sharp eyes 😎 Want a harder one next?"),
               ("i'd take the queen", "Tempting, but taking the queen lets the king escape 🤔 Look for a check first!")],
    },
}

# bot gibi duran, hiçbir şey söylemeyen cevaplar: bunlar gönderilmez (hiç cevap vermemek daha iyi)
_BOS_CEVAP = re.compile(
    r"^\W*(çok\s+)?(teşekkür(ler| ederiz| ederim)?|teşekkürler+|sağ\s*ol(un)?|eyvallah|thanks?(\s+you)?( so much)?|"
    r"thank you( so much)?|ty|❤️|🙏|💙|👍)\W*[\W\s]*$", re.I)


def bos_mu(cevap: str, yorum: str = "") -> bool:
    """Yoruma hiçbir şey katmayan cevap mı ("Teşekkürler!", "Sağ ol 🙏")? Uzun bir yoruma çok kısa cevap da sayılır."""
    c = (cevap or "").strip()
    if not c or _BOS_CEVAP.match(c):
        return True
    harf = len(re.sub(r"[^\w]", "", c))
    return harf < 8 or (len(str(yorum or "")) >= 40 and harf < 18)


def kadro_notu(tur: str, dil: str) -> str:
    """Arena hesabında hangi karakterler var: istenen karakter yoksa söz verilmesin, en yakını önerilsin."""
    if not tur.startswith("arena"):
        return ""
    seri = tur.split("_", 1)[1] if "_" in tur else "top"
    try:
        from . import arena as ar
        from .arena_ciz import TR_CEVIRI
        adlar = [TR_CEVIRI.get(k["ad"], k["ad"]) if dil == "tr" else k["ad"] for k in ar.kadro(seri).values()]
    except Exception:  # noqa: BLE001
        return ""
    if not adlar:
        return ""
    return ("\nCharacters that exist on this channel (only these can fight): " + ", ".join(sorted(set(adlar)))
            + ". If someone asks for a character that is NOT in this list, never say it's on the list; tell them "
              "warmly we don't have it yet and suggest the closest one we do have.")


def _istem(yorumlar: list[dict], tur: str, dil: str, video: str, ek: str = "") -> str:
    tr = dil == "tr"
    acik = TUR_ACIKLAMA.get(tur, TUR_ACIKLAMA["gta"])[0 if tr else 1]
    grup = _grup(tur)
    def satir(y):
        d = {"id": y["id"], "kim": y.get("kim", ""), "video": y.get("video") or video or "-", "yorum": y["metin"][:400]}
        if y.get("sohbet"):     # bizim cevabımıza gelen cevap: önceki mesajlar (SEN = bizim hesap)
            d["sohbet"] = [f"{k}: {m}" for k, m in y["sohbet"]]
        return json.dumps(d, ensure_ascii=False)
    liste = "\n".join(satir(y) for y in yorumlar)
    dil_ad = "Turkish" if tr else "English"
    ornek = "\n".join(f'  comment: "{y}"  ->  reply: "{c}"' for y, c in ORNEK[grup]["tr" if tr else "en"])
    return f"""You run a social media account that posts {acik}.
{TON["tr" if tr else "en"]}
{ISTEK_NOTU[grup]}{kadro_notu(tur, dil)}{(chr(10) + ek) if ek else ""}

Examples of the level we want (style only, never copy them):
{ornek}

For EACH viewer comment below, FIRST work out what the person really means, then write the reply the account owner
would post. Read it like a native speaker of their language: internet slang and abbreviations ("aga", "kanka",
"ya", "lan", "xd", "sjsj", "fr", "ngl", "bro"), typos and missing letters, sarcasm or irony (a "great, again 🙄" is a
complaint, not praise), a question hidden in a statement ("fire never loses" = they want to know why or want it
beaten), an emoji-only comment (😂 -> they found it funny; 😢 -> the scene touched them; 🔥 -> hype), a request
written casually, or their feelings about a character. Reply to THAT meaning, not to the literal words. Each line gives the comment and the
video it is under ("video": its title/description; use the character names and topic from it when relevant).

Special cases:
- A line with "sohbet" is a person answering YOUR earlier reply ("SEN" = you). Continue that conversation
  naturally: react to their latest message in context, do not repeat what you already said, keep it short. If the
  chat has run its course, close it warmly (no question).
- Someone asking to be noticed or upset that nobody answers ("neden cevap vermiyorsun", "bana da cevap at",
  "kimseye cevap vermiyor", "notice me", "why don't you reply") must get a warm, personal reply: say you see them,
  answer whatever they asked before if it is in their comment, and make them feel welcome. Never ignore these.

How a good reply looks:
- It reacts to exactly what this person said. Question -> answer it (only with facts from the video info; if you
  don't know, answer playfully without inventing facts). Joke -> joke back. Praise -> thank them warmly and add a
  small personal touch. Idea/request -> show excitement about that specific idea. Prediction -> react to their pick.
  Criticism -> thank them politely, no arguing.
- Mention something concrete from their comment (the character, the scene, their guess) so it is obvious a real
  person read it. A reply that would fit under any comment ("Thanks!", "Glad you liked it") is a failure.
- In about half of the replies, end with a short, easy question that keeps them talking (their prediction, their
  pick, what they would do). Not for criticism or questions you just answered.
- 1 sentence (2 short ones at most), under {EN_FAZLA_UZUNLUK} characters, 0-2 fitting emojis.
- Every reply is different: never reuse the same opening or phrase in this batch (no "Teşekkürler!" every time).
- Reply in {dil_ad}; if the comment is clearly in another language, reply in that language.
- No links, no @mentions, no hashtags, no money talk, no begging for likes/follows.
- Never insult, argue, or touch politics, religion or anyone's private life. Never invent results that are not in
  the video info.
- Return an empty string for comments that are spam, links, ads, hateful, sexual, insulting or meaningless gibberish.

Comments (one JSON per line):
{liste}

Return ONLY a JSON object mapping each id to {{"anlam": "what they really mean, in a few words", "cevap": "reply"}},
e.g. {{"123": {{"anlam": "wants fire beaten", "cevap": "reply"}}, "456": {{"anlam": "spam", "cevap": ""}}}}."""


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


def cevaplar_yaz(yorumlar: list[dict], tur: str, dil: str, video: str = "", yazici=None, ek: str = "") -> dict[str, str]:
    """{yorum id: cevap}. Cevap verilmeyecek yorumlar listede olmaz."""
    yorumlar = [y for y in yorumlar if y.get("id") and str(y.get("metin", "")).strip()]
    if not yorumlar:
        return {}
    if yazici is None:
        from . import hikaye_yazar as hy

        def yazici(istem: str) -> str:
            return hy.gemini_yaz(istem, sicaklik=0.8) or hy.yazdir(istem, sicaklik=0.8)
    metinler = {str(y["id"]): str(y.get("metin", "")) for y in yorumlar}
    out: dict[str, str] = {}
    sira = yorumlar
    for deneme in range(2):
        istem = _istem(sira, tur, dil, video, ek)
        if deneme:
            istem += ("\n\nIMPORTANT: your previous replies to these comments were too generic (like a plain "
                      "'thanks'). Write a reply that clearly reacts to what each person wrote.")
        try:
            ham = yazici(istem)
        except Exception as e:  # noqa: BLE001
            log.warning("yorum cevapları yazılamadı: %r", e)
            return out
        j = _json_ayikla(ham)
        if j is None:
            return out
        tekrar = []
        for k, v in j.items():
            if str(k) not in metinler or str(k) in out:
                continue
            if isinstance(v, dict):                        # {"anlam": ..., "cevap": ...}: önce anladı, sonra yazdı
                v = v.get("cevap") or v.get("reply") or ""
            c = temizle(v)
            if not c:
                continue                                   # spam / hakaret: model bilerek boş bıraktı
            if bos_mu(c, metinler[str(k)]):                # "Teşekkürler!" gibi boş cevap: bir kez daha yazdır
                tekrar.append(str(k))
                continue
            out[str(k)] = c
        sira = [y for y in yorumlar if str(y["id"]) in tekrar]
        if not sira:
            break
    return out


def _json_ayikla(ham) -> dict | None:
    ham = re.sub(r"```(?:json)?", "", ham or "")
    a, b = ham.find("{"), ham.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        j = json.loads(ham[a:b + 1])
    except ValueError:
        return None
    return j if isinstance(j, dict) else None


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
    "satranc": {
        "tr": ["İlk hamleyi kaç saniyede buldun? ♟️ Yoruma yaz 👇",
               "Videoyu durdurmadan bulan var mı? 😎 İlk hamleni yaz!",
               "Sen hangi taşla başlardın? ♟️ Tahminini yorumlara yaz 👇"],
        "en": ["How many seconds did it take you to find the first move? ♟️",
               "Anyone solve it without pausing? 😎 Drop your first move!",
               "Which piece would you move first? ♟️ Comment your guess 👇"],
    },
}


def ilk_yorum(tur: str, dil: str, rnd=None, konu: str = "", yazici=None) -> str:
    """Videoya özel, izleyiciyi yorum yazmaya çağıran tek soru (sonucu söylemeden). Yazıcı yoksa hazır kalıplar."""
    import random
    rnd = rnd or random
    grup = ILK_YORUM[_grup(tur)]
    yedek = rnd.choice(grup["tr" if dil == "tr" else "en"])
    if not konu or _grup(tur) == "satranc":      # satranç: hazır soru (yapay zekâ çözümü ağzından kaçırmasın)
        return yedek
    if yazici is None:
        from . import hikaye_yazar as hy

        def yazici(istem: str) -> str:
            return hy.gemini_yaz(istem, sicaklik=1.0) or hy.yazdir(istem, sicaklik=1.0)
    acik = TUR_ACIKLAMA.get(tur, TUR_ACIKLAMA["gta"])[0 if dil == "tr" else 1]
    ornek = "\n".join(f"- {o}" for o in ILK_ORNEK[_grup(tur)]["tr" if dil == "tr" else "en"])
    istem = (f"You run a social media account that posts {acik}. {TON['tr' if dil == 'tr' else 'en']}\n"
             f"Write the FIRST comment you post under your own new video, to get viewers talking. Video: {konu}\n"
             f"Rules: {'Turkish' if dil == 'tr' else 'English'}; one short question viewers can easily answer "
             f"(a prediction, a pick between the characters, what happens next, their own idea); use the names from "
             f"the video; do NOT reveal who wins or how it ends; under 120 characters; 1-2 emojis; no links, no "
             f"hashtags, no @, no asking to like/follow/subscribe. A question that fits ANY video is bad: it must "
             f"be about THIS video. Good examples (other videos, same style):\n{ornek}\nReturn only the comment text.")
    adlar = _konu_adlari(konu)
    for deneme in range(2):
        try:
            ham = (yazici(istem if deneme == 0 else istem + _ILK_GENEL_NOT) or "").strip()
            metin = temizle(ham.splitlines()[0]) if ham else ""
        except Exception:  # noqa: BLE001
            metin = ""
        if not (10 <= len(metin) <= 160 and "?" in metin) or _sonucu_soyler(metin):
            continue
        if adlar and not any(a in metin.casefold() for a in adlar) and deneme == 0:
            continue                      # videoya özel değil: bir kez daha iste
        return metin
    return yedek


ILK_ORNEK = {
    "arena": {
        "tr": ["Kara Delik herkesi yutar mı yoksa Ayna onu da yansıtır mı? 🤔 Tahminin?",
               "Zar 6 atarsa Ateş'in işi biter mi? 🎲 Sence kim son ayakta kalır?",
               "Katana mı hızlı, Kalkan mı sağlam? ⚔️ Bir tarafı seç!"],
        "en": ["Can Black Hole swallow everyone or will Mirror bounce it back? 🤔 Your call?",
               "If Dice rolls a 6, is Fire done for? 🎲 Who's last one standing?",
               "Katana speed or Shield defense? ⚔️ Pick a side!"],
    },
    "hikaye": {
        "tr": ["Ali sence o kapıyı açmalı mıydı? 🚪 Sen olsan açar mıydın?",
               "Elif'in sakladığı şey ne olabilir? 🤫 Tahminini yaz!"],
        "en": ["Should Ali have opened that door? 🚪 Would you?",
               "What do you think Elif is hiding? 🤫 Drop your guess!"],
    },
    "gta": {
        "tr": ["O polis kovalamacasından sen kurtulabilir miydin? 🚓😂", "O rampadan sen atlar mıydın? 😅"],
        "en": ["Could you have escaped that police chase? 🚓😂", "Would you have taken that jump? 😅"],
    },
    "satranc": {"tr": ["İlk hamleyi kaç saniyede buldun? ♟️"], "en": ["How fast did you find the first move? ♟️"]},
}
_ILK_GENEL_NOT = ("\nIMPORTANT: your last try was too generic. Use at least one name or moment from the video "
                  "description above.")
_SONUC = re.compile(r"\b(kazand[ıi]|kazanan\s+\w+\s+oldu|wins|won|winner is|elendi|kaybetti)\b", re.I)
_BAGLAC = {"vs", "ve", "and", "the", "bir", "ile", "part", "bölüm", "bolum", "episode", "who", "kim"}


def _grup(tur: str) -> str:
    if tur == "satranc":
        return "satranc"
    return "arena" if tur.startswith("arena") else ("hikaye" if tur == "hikaye" else "gta")


def _sonucu_soyler(metin: str) -> bool:
    return bool(_SONUC.search(metin))


def _konu_adlari(konu: str) -> list:
    """Konudaki büyük harfle başlayan adlar (Ateş, Black Hole...): ilk yorumda en az biri geçmeli."""
    adlar = []
    for k in re.findall(r"\b[A-ZÇĞİÖŞÜ][\wçğıöşü']{2,}", konu or ""):
        k = k.split("'")[0].casefold()
        if k not in _BAGLAC and k not in adlar:
            adlar.append(k)
    return adlar[:12]
