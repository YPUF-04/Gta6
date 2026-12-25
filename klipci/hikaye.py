"""HİKAYE videoları ("Sen Karar Ver"): bölüm bölüm dizi, her bölüm A/B sorusuyla biter, yorumlar sonraki bölümü seçer.

Bir bölüm = sahneler (yapay zekâ görseli + anlatım cümlesi). Hepsi ücretsiz:
- görseller: Pollinations (ücretsiz yapay zekâ), aynı karakter tarifi + aynı tohum ile tutarlı yüzler,
- anlatım: edge-tts (Microsoft'un ücretsiz sesi), kelime kelime zamanlı -> kelime kelime yanan büyük altyazı,
- görüntü: yavaş yakınlaşma / kaydırma (Ken Burns), sahne geçişinde kısa flaş, altta hafif duygusal müzik.
İlk sahne hep en çarpıcı an (ilk 3 saniye kural), son sahne soru kartı: A mı B mi?

Kullanım:  python -m klipci.hikaye temizlikcinin_oglu 1 [tr|en] [cikti.mp4]
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from functools import lru_cache
from pathlib import Path

import numpy as np

from .kayit import _PENCERESIZ, arac

log = logging.getLogger(__name__)

W, H, FPS = 1080, 1920, 30
SR = 48000
VERI = Path(__file__).parent / "hikaye_veri"
BILGI = Path(__file__).parent / "bilgi_veri"        # "Neden...?" bilgi videoları (aynı biçim, tek bölüm)
GORSEL_KLASOR = Path("hikaye_gorsel")
SES = {"tr": "tr-TR-AhmetNeural", "en": "en-US-AndrewMultilingualNeural"}
YAZI = {"tr": {"bolum": "PART", "yorum": "YORUMA A YA DA B YAZ", "karar": "SEN KARAR VER",
               "gonder": "ARKADAŞINA GÖNDER, O NE SEÇERDİ?"},
        "en": {"bolum": "PART", "yorum": "COMMENT A OR B", "karar": "YOU DECIDE",
               "gonder": "SEND TO A FRIEND: WHAT WOULD THEY PICK?"}}


# ---------------- veri ----------------
OTO_VERI: list[Path] = []      # botun kendi yazdığı / hesaba kopyaladığı diziler (uygulama ayarlar)


def kayan_ort(x, k: int) -> np.ndarray:
    """np.convolve(x, np.ones(k)/k, "same") ile aynı sonuç, ama uzun pencerede yüzlerce kat hızlı (birikimli toplam)."""
    x = np.asarray(x, np.float64)
    n_ = len(x)
    s_ = np.concatenate(([0.0], np.cumsum(x)))
    n = np.arange((k - 1) // 2, (k - 1) // 2 + n_)
    return (s_[np.minimum(n + 1, n_)] - s_[np.maximum(0, n - k + 1)]) / k


def hikaye_oku(hid: str) -> dict:
    yol = VERI / f"{hid}.json"
    for ek in OTO_VERI:
        if (ek / f"{hid}.json").exists():
            yol = ek / f"{hid}.json"
    if not yol.exists() and (BILGI / f"{hid}.json").exists():
        yol = BILGI / f"{hid}.json"
    return json.loads(yol.read_text(encoding="utf-8"))


def bilgiler() -> list[str]:
    return sorted(p.stem for p in BILGI.glob("*.json"))


def bilgi_aciklama(sonuc: dict, h: dict, dil: str = "tr") -> str:
    kay = ", ".join(h.get("kaynak_adlari", [])[:3])
    if dil == "tr":
        return (f"{sonuc['baslik']} 🤔\n{sonuc['soru']} Yorumlara yaz 👇\n"
                + (f"\nKaynak: {kay}\n" if kay else "\n")
                + "#bilgi #tarih #nedenböyle #öğren #keşfet #shorts")
    return (f"{sonuc['baslik']} 🤔\n{sonuc['soru']} Tell us in the comments 👇\n"
            + (f"\nSources: {kay}\n" if kay else "\n")
            + "#didyouknow #history #learnontiktok #facts #shorts")


def hikayeler() -> list[str]:
    return sorted(p.stem for p in VERI.glob("*.json"))


def _m(d: dict, alan: str, dil: str) -> str:
    """Dile göre metin: İngilizce için 'metin_en' varsa o (yoksa Türkçesi)."""
    return d.get(f"{alan}_{dil}") or d[alan] if dil != "tr" else d[alan]


def _istem(h: dict, sahne: dict) -> str:
    t = sahne["gorsel"]
    for ad, tarif in h["karakterler"].items():
        t = t.replace(ad, f"{ad.title()} ({tarif})" if ad in t else ad)
    return f"{t}, {h['stil']}, no text, no letters, no watermark"


# ---------------- görsel ----------------
def gorsel_al(istem: str, hedef: Path, tohum: int, deneme: int = 6) -> Path | None:
    """Pollinations'tan dikey görsel. Sağ alttaki küçük logo, alttan kesilerek atılır."""
    import cv2
    import httpx
    if hedef.exists():
        return hedef
    hedef.parent.mkdir(parents=True, exist_ok=True)
    for j in range(deneme):
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(istem) +
               f"?width=768&height=1365&nologo=true&seed={tohum + j * 101}")
        try:
            from .arena_resim_uret import pol_basliklar
            r = httpx.get(url, timeout=240, follow_redirects=True, headers=pol_basliklar())
            if r.status_code == 200 and len(r.content) > 30_000:
                im = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
                if im is not None:
                    h = im.shape[0]
                    cv2.imwrite(str(hedef), im[: int(h * 0.93)])     # logo şeridini at
                    return hedef
            if r.status_code in (402, 429):      # ücretsiz sınır: bekle, tekrar dene
                time.sleep(20 + 10 * j)
        except Exception as e:  # noqa: BLE001
            log.debug("görsel alınamadı: %r", e)
    return None


# ---------------- ses ----------------
# Bir ses servis tarafında geçici olarak yanıt vermezse sıradaki benzer ses denenir
YEDEK_SES = {"en-US": ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-BrianNeural"],
             "tr-TR": ["tr-TR-AhmetNeural", "tr-TR-EmelNeural"]}

# Duyguya göre okuma: hız, ses perdesi, ses yüksekliği (korkuda hızlı ve gergin, üzgünken yavaş ve alçak...)
DUYGU = {"normal": ("+4%", "+0Hz", "+0%"), "korku": ("+7%", "+3Hz", "-5%"), "heyecan": ("+9%", "+5Hz", "+4%"),
         "uzgun": ("-7%", "-4Hz", "-4%"), "sinsi": ("-5%", "-3Hz", "-3%"), "ofke": ("+5%", "-2Hz", "+6%"),
         "merak": ("-2%", "+2Hz", "-2%"), "sok": ("-3%", "+4Hz", "+3%"), "fisilti": ("-4%", "-1Hz", "-10%"),
         "mutlu": ("+5%", "+3Hz", "+3%")}   # hafif duygu: doğal okuma, abartı yok


def _prozodi(duygu: str, ses_ayar: dict | None = None) -> tuple[str, str, str]:
    """Duygu + karakterin kendi sesi (ör. yaşlı adam: perde -15Hz, hız -10%) birleşimi."""
    def sayi(x):
        return int(str(x).rstrip("%Hz").replace("+", "") or 0)
    h, p, v = DUYGU.get(duygu or "normal", DUYGU["normal"])
    a = ses_ayar or {}
    h2 = sayi(h) + sayi(a.get("hiz", "0%"))
    p2 = sayi(p) + sayi(a.get("perde", "0Hz"))
    return f"{h2:+d}%", f"{p2:+d}Hz", v


async def _tts_kelimeli(metin: str, ses: str, yol: Path, deneme: int = 5, duygu: str = "normal",
                        ses_ayar: dict | None = None) -> list[tuple[float, float, str]]:
    """Servis ara sıra boş döner: birkaç kez dener."""
    hiz, perde, guc = _prozodi(duygu, ses_ayar)
    sesler = [ses] + [x for x in YEDEK_SES.get(ses[:5], []) if x != ses]   # ses yanıt vermezse benzeri
    for i in range(deneme):
        try:
            return await _tts_kelimeli_tek(metin, sesler[min(i // 2, len(sesler) - 1)], yol, hiz, perde, guc)
        except Exception:  # noqa: BLE001
            if i == deneme - 1:
                raise
            await asyncio.sleep(2 * (i + 1))
    return []


async def _tts_kelimeli_tek(metin: str, ses: str, yol: Path, hiz: str = "+6%", perde: str = "+0Hz",
                            guc: str = "+0%") -> list[tuple[float, float, str]]:
    import edge_tts
    vekil = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    c = edge_tts.Communicate(metin, ses, rate=hiz, pitch=perde, volume=guc, boundary="WordBoundary", proxy=vekil)
    kelimeler, ses_b = [], bytearray()
    async for p in c.stream():
        if p["type"] == "audio":
            ses_b += p["data"]
        elif p["type"] == "WordBoundary":
            kelimeler.append((p["offset"] / 1e7, (p["offset"] + p["duration"]) / 1e7, p["text"]))
    yol.write_bytes(bytes(ses_b))
    return kelimeler


# ---------------- daha güzel seslendirme ----------------
# Radyo/podcast işlemesi: gürültü altını kes, göğüs sesini ısıt, netliği aç, "s" seslerini yumuşat, dinamiği sıkıştır,
# çok hafif oda yankısı (kuru, robotik olmasın)
SES_ZINCIRI = ("highpass=f=75,equalizer=f=170:t=q:w=1.1:g=1.5,equalizer=f=3200:t=q:w=1.3:g=1.2,"
               "deesser=i=0.3,acompressor=threshold=-20dB:ratio=2:attack=10:release=180:makeup=1.5,"
               "aecho=0.9:0.4:28:0.05")   # hafif işlem: doğal ses, bastırma/parlatma az


def ses_guzellestir(x: np.ndarray, sr: int = SR) -> np.ndarray:
    """Konuşma sesine işlem uygula (ffmpeg). Hata olursa sesi olduğu gibi döndürür."""
    if len(x) < sr // 10:
        return x
    try:
        r = subprocess.run([arac("ffmpeg"), "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                            "-af", SES_ZINCIRI, "-f", "f32le", "-ar", str(sr), "-ac", "1", "-"],
                           input=x.astype(np.float32).tobytes(), capture_output=True, timeout=120,
                           creationflags=_PENCERESIZ)
        y = np.frombuffer(r.stdout, np.float32).copy()
        return y if len(y) > len(x) * 0.9 else x
    except Exception:  # noqa: BLE001
        return x


def _loudnorm_olc(stereo: np.ndarray, sr: int) -> str:
    """loudnorm 1. geçiş: ölçülen değerler (2. geçişte kullanılırsa hedefe tam oturur; tek geçiş ~-15.5'te kalıyordu)."""
    import json as _json
    try:
        r = subprocess.run([arac("ffmpeg"), "-hide_banner", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
                            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                           input=stereo.astype(np.float32).tobytes(), capture_output=True, timeout=300,
                           creationflags=_PENCERESIZ)
        m = _json.loads(r.stderr.decode("utf-8", "replace")[r.stderr.decode("utf-8", "replace").rindex("{"):])
        return (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    except Exception:  # noqa: BLE001
        return ""


def ses_seviyele(stereo: np.ndarray, sr: int = SR) -> np.ndarray:
    """Son karışımı sosyal medya ses seviyesine getir (-14 LUFS, tepe -1.5 dB), iki geçişli."""
    try:
        olcum = _loudnorm_olc(stereo, sr)
        r = subprocess.run([arac("ffmpeg"), "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
                            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11" + olcum, "-ar", str(sr),
                            "-f", "f32le", "-ac", "2", "-"],
                           input=stereo.astype(np.float32).tobytes(), capture_output=True, timeout=300,
                           creationflags=_PENCERESIZ)
        y = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()
        if len(y) >= len(stereo) * 0.95:
            out = np.zeros_like(stereo)
            out[: min(len(y), len(out))] = y[: len(out)]
            return out
    except Exception:  # noqa: BLE001
        pass
    return stereo


def _sessizligi_kirp(x: np.ndarray, esik: float = 0.012) -> tuple[np.ndarray, float]:
    """Baştaki/sondaki boşluğu kırp (30 ms pay bırak). -> (ses, baştan kırpılan saniye)"""
    idx = np.where(np.abs(x) > esik)[0]
    if not len(idx):
        return x, 0.0
    a = max(0, idx[0] - int(0.03 * SR))
    b_ = min(len(x), idx[-1] + int(0.06 * SR))
    return x[a:b_], a / SR


def cumlelere_bol(metin: str) -> list[str]:
    # noktalamadan böl ama sayıların içindeki noktadan (1.000.000) bölme
    parca = re.split(r"(?<=[.!?…])(?<!\d\.)(?<!\d\.\.)\s+", metin.strip())
    return [p.strip() for p in parca if p.strip()]


async def _bir_cumle(c: str, ses: str, yol: Path, hiz: str, perde: str, guc: str):
    sesler = [ses] + [x for x in YEDEK_SES.get(ses[:5], []) if x != ses]
    for i in range(5):
        try:
            return await _tts_kelimeli_tek(c, sesler[min(i // 2, len(sesler) - 1)], yol, hiz, perde, guc)
        except Exception:  # noqa: BLE001
            if i == 4:
                raise
            await asyncio.sleep(2 * (i + 1))
    return []


# ---------------- Gemini sesi (isteğe bağlı, ücretsiz anahtar: aistudio.google.com) ----------------
# Gerçek seslendirme sanatçısı gibi, tarif edilen duyguyla okur. Anahtar yoksa / çalışmazsa Microsoft sesi kullanılır.
GEMINI_ANAHTAR_DOSYA = Path("gemini_anahtar.txt")
# Model adları zamanla değişiyor: sırayla denenir, çalışan hatırlanır. Ücretsiz kota modele göre günde ~100 istek;
# biten model o gün atlanır, hepsi biterse Microsoft sesine dönülür (para çekilmez: faturalandırma yoksa ücretli
# kullanım zaten mümkün değil).
GEMINI_MODELLER = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview",
                   "gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
# Duygu HAFİF olsun: doğal anlatıcı, abartı yok (izleyici "fazla bastırıyor" demesin)
_DOGAL = (", natural and understated, never theatrical or over-acted. Read the text EXACTLY as written, word for word "
          "and in the same order: do not add, remove, repeat or reorder any words, and do not add sounds like "
          "'ah', 'uh', 'um', 'oh', sighs, breaths, laughs or gasps")
GEMINI_DUYGU = {"normal": "in a calm, natural, conversational storytelling voice" + _DOGAL,
                "korku": "with a little tension in the voice" + _DOGAL,
                "heyecan": "with a bit more energy than usual" + _DOGAL,
                "uzgun": "slightly sad and a little slower" + _DOGAL,
                "sinsi": "a little quieter, with a hint of mischief" + _DOGAL,
                "ofke": "with mild irritation" + _DOGAL,
                "merak": "with light curiosity" + _DOGAL,
                "sok": "a little surprised" + _DOGAL,
                "fisilti": "softly, a bit quieter" + _DOGAL,
                "mutlu": "warmly, with a slight smile" + _DOGAL}
GEMINI_DUYGU["spiker"] = ("like an excited sports fight announcer: energetic, punchy and loud, but clear. "
                          "Read the text EXACTLY as written, word for word")
# Videonun bitiş çağrısı ("Sırada kim dövüşsün? Yoruma yaz!"): bağırmadan, izleyiciyle sohbet eder gibi sıcak
GEMINI_DUYGU["kapanis"] = ("like a friendly, warm show host talking directly to the viewers with a smile: relaxed, "
                           "clear and inviting, medium energy, not shouting. Read the text EXACTLY as written, word for word")
# Okunacak metnin dili: Gemini'ye açıkça söylenir, yoksa Türkçe metni bazen İngilizce okuyor/çeviriyor
SES_DIL = ["tr"]
_TR_HARF = set("çğıöşüÇĞİÖŞÜ")


def _dil_notu(c: str) -> str:
    dil = SES_DIL[0]
    if dil != "tr" and sum(ch in _TR_HARF for ch in c) >= 2:
        dil = "tr"
    if dil == "tr":
        return (". The text is Turkish: speak it in Turkish with natural native Turkish pronunciation and accent. "
                "Never translate it and never speak English; names stay as written")
    if dil == "en":
        return ". The text is English: speak it in natural English"
    return ""


GEMINI_ONBELLEK = Path("ses_onbellek")
# Gemini anahtarı varsa ses HEP Gemini olsun: kota biterse Microsoft sesine düşmek yerine video ertelenir
# (aynı videoda/hesapta iki farklı ses olmasın). config: "gemini_zorunlu": false -> eski davranış.
GEMINI_ZORUNLU = [True]


class GeminiSesYok(RuntimeError):
    """Gemini sesi şu an alınamıyor (çoğunlukla günlük ücretsiz kota). Video sonra tekrar denenmeli."""
# model/bicim: çalışan model ve istek biçimi · kapali: bu zamana kadar deneme (0 = açık) · biten: {model: gün}
# hata: son hatanın kısa açıklaması (/sesdene gösterir) · kullanildi/dustu: bölüm içinde ses karıştı mı
_GEMINI_DURUM = {"model": None, "bicim": None, "kapali": False, "biten": {}, "hata": "",
                 "kullanildi": False, "dustu": False}


# kim okuttu? (hikaye / arena) — günlük sayaç ses_onbellek/sayac.json'da tutulur (/sesdurum gösterir)
GEMINI_KAYNAK = ["hikaye"]
# arena spikeri / merge kısa sesleri günde en fazla bu kadar YENİ okuma (önbellekten gelenler sayılmaz).
# Böylece ücretsiz kota hikaye seslerine kalır. config: "arena_gemini_gunluk"
GEMINI_KISA_SINIR = [25]


def _sayac_yol() -> Path:
    return GEMINI_ONBELLEK / "sayac.json"


def gemini_sayac() -> dict:
    """Bugünkü Gemini okuma sayıları: {"gun":..., "hikaye": n, "arena": n, "onbellek": n, "olmadi": n}"""
    import json
    gun = _gemini_gun()
    try:
        d = json.loads(_sayac_yol().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return d if d.get("gun") == gun else {"gun": gun}


def _sayac_arttir(ad: str) -> None:
    import json
    d = gemini_sayac()
    d[ad] = int(d.get(ad, 0)) + 1
    try:
        GEMINI_ONBELLEK.mkdir(exist_ok=True)
        _sayac_yol().write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass


def gemini_anahtarlari() -> list[str]:
    """Bütün Gemini anahtarları (dosyada her satırda bir tane). Birinin günlük kotası bitince sıradakine geçilir."""
    ham = os.environ.get("GEMINI_API_KEY", "")
    if not ham.strip():
        try:
            ham = GEMINI_ANAHTAR_DOSYA.read_text(encoding="utf-8")
        except OSError:
            ham = ""
    out = []
    for a in ham.replace(",", "\n").split():
        a = a.strip().strip('"\'<>`')
        if len(a) >= 20 and a not in out:
            out.append(a)
    return out


def gemini_anahtari() -> str:
    """Şu an kullanılabilecek ilk anahtar (kotası bugün bitmemiş, reddedilmemiş); hepsi bittiyse ilki."""
    ks = gemini_anahtarlari()
    D = _GEMINI_DURUM
    gun = _gemini_gun()
    for a in ks:
        if D.get("kotu", {}).get(a, 0) > time.time():
            continue
        if all(D["biten"].get(f"{a[-8:]}|{m}") == gun for m in GEMINI_MODELLER):
            continue
        return a
    return ks[0] if ks else ""


def gemini_acik() -> bool:
    k = _GEMINI_DURUM.get("kapali")
    return bool(gemini_anahtari()) and not (k and (k is True or time.time() < float(k)))


def _gemini_ses_adi(ses_ayar: dict | None) -> str:
    a = ses_ayar or {}
    if a.get("gemini"):
        return a["gemini"]
    perde = int(str(a.get("perde", "0")).rstrip("Hz").replace("+", "") or 0)
    return "Algenib" if perde <= -10 else "Puck" if perde >= 5 else "Charon" if not a else "Orus"


def _gemini_govde(c: str, stil: str, ses: str, bicim: str) -> dict:
    if bicim == "yeni":     # 3.x modelleri: metin aynen okunur, duygu ayrı alanda
        return {"contents": [{"role": "user", "parts": [{"text": c, "speechMetadata": {"style": stil}}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"voice": ses}}}}
    return {"contents": [{"parts": [{"text": f"Read the following text aloud {stil}.\nTEXT: {c}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": ses}}}}}


def _gemini_coz(veri: bytes, mime: str = "") -> np.ndarray:
    """Gemini sesi (WAV ya da başlıksız 16 bit PCM) -> 48 kHz float."""
    if veri[:4] == b"RIFF":
        giris = ["-i", "-"]
    else:
        hz = re.search(r"rate=(\d+)", mime or "")
        giris = ["-f", "s16le", "-ar", hz.group(1) if hz else "24000", "-ac", "1", "-i", "-"]
    ham = subprocess.run([arac("ffmpeg"), "-v", "error", *giris, "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
                         input=veri, capture_output=True, timeout=60, creationflags=_PENCERESIZ).stdout
    return np.frombuffer(ham, np.float32).copy()


def _gemini_gun() -> str:
    """Google'ın günlük kotası Pasifik gece yarısı sıfırlanır (UTC-8 yeterince yakın)."""
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() - 8 * 3600))


def _gemini_en_uzun(c: str) -> float:
    """Bu metin en fazla kaç saniye sürmeli? (yavaş okumada ~1.7 kelime/sn + cümle araları + pay)"""
    kelime = max(1, len(c.split()))
    cumle = max(1, len(re.findall(r"[.!?…]+", c)))
    return kelime / 1.7 + cumle * 0.6 + 2.0


# Gemini bazen metni değiştiriyor ("naber ahmet" -> "ah uh ahmet naber"). Program açılınca altyazı modeli buraya
# bağlanır: gelen ses yazıya dökülüp metinle karşılaştırılır; tutmazsa tekrar istenir, yine tutmazsa normal ses okur.
SES_YAZIYA = None          # (ses_16k_float32) -> str ; yoksa kontrol yapılmaz
_DOLGU = {"ah", "aah", "ahh", "uh", "uhh", "um", "umm", "hmm", "hm", "eh", "ehh", "oh", "ooh", "ıı", "ııı", "ii",
          "aa", "aaa", "ee", "eee", "mm", "mmm", "huh", "ha", "haha"}


def _kelimeler(t: str) -> list[str]:
    t = t.replace("İ", "i").replace("I", "ı").lower()
    return re.findall(r"[0-9a-zçğıöşüâîû']+", t)


def metin_uyumu(beklenen: str, duyulan: str) -> tuple[bool, str]:
    """Okunan ses metne sadık mı? (araya 'ah/uh', eksik/fazla ya da yeri değişmiş kelime -> False)
    Kelimeler yaklaşık eşleşir (Whisper Türkçede ek/harf kaçırabilir), sıra önemlidir (en uzun ortak sıra)."""
    import difflib
    b, d = _kelimeler(beklenen), _kelimeler(duyulan)
    if not b:
        return True, ""
    dolgu = [w for w in d if w in _DOLGU and w not in b]
    if dolgu:
        return False, "araya ses ekledi: " + " ".join(dolgu[:3])

    def ayni(x: str, y: str) -> bool:
        return x == y or (min(len(x), len(y)) >= 3 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.7)
    # sıralı yaklaşık eşleşme (LCS)
    L = [[0] * (len(d) + 1) for _ in range(len(b) + 1)]
    for i in range(len(b) - 1, -1, -1):
        for j in range(len(d) - 1, -1, -1):
            L[i][j] = L[i + 1][j + 1] + 1 if ayni(b[i], d[j]) else max(L[i + 1][j], L[i][j + 1])
    esles = L[0][0]
    hata = (len(b) - esles) + (len(d) - esles)      # eksik + fazla/yeri değişmiş kelime
    izin = max(1, round(len(b) * 0.15)) if len(b) >= 4 else 0
    if hata > izin:
        return False, f"metni değiştirdi: {' '.join(d[:12])}"
    return True, ""


def _gemini_dogru_mu(c: str, x: np.ndarray) -> tuple[bool, str]:
    if SES_YAZIYA is None:
        return True, ""
    try:
        a = np.asarray(x, np.float32)
        k = max(1, SR // 16000)
        ses16 = a[: len(a) // k * k].reshape(-1, k).mean(axis=1)     # 48 kHz -> 16 kHz
        duyulan = SES_YAZIYA(ses16)
    except Exception as e:  # noqa: BLE001
        log.debug("Gemini sesi kontrol edilemedi: %r", e)
        return True, ""
    if not duyulan:
        return True, ""
    return metin_uyumu(c, duyulan)


def _gemini_cumle(c: str, duygu: str, ses_ayar: dict | None) -> np.ndarray | None:
    """Metin (bir ya da birkaç cümle) -> 48 kHz float ses, olmazsa None. Aynı metin önbellekten gelir (kota harcamaz)."""
    import base64
    import hashlib
    import httpx
    D = _GEMINI_DURUM
    if not gemini_anahtarlari() or not gemini_acik():
        return None
    stil, ses = GEMINI_DUYGU.get(duygu, GEMINI_DUYGU["normal"]) + _dil_notu(c), _gemini_ses_adi(ses_ayar)
    ob = GEMINI_ONBELLEK / (hashlib.sha1(f"{c}|{stil}|{ses}".encode()).hexdigest() + ".ses")
    try:
        if ob.exists():
            x = _gemini_coz(ob.read_bytes(), "")
            if len(x) > SR // 5:
                _sayac_arttir("onbellek")
                return x
    except OSError:
        pass
    if GEMINI_KAYNAK[0] != "hikaye" and int(gemini_sayac().get(GEMINI_KAYNAK[0], 0)) >= GEMINI_KISA_SINIR[0]:
        D["hata_kisa"] = "arena günlük sınırı doldu (kota hikayelere kalsın)"
        return None
    D.setdefault("kotu", {})
    for anahtar in gemini_anahtarlari():               # kota bitince / reddedilince sıradaki anahtar
        if D["kotu"].get(anahtar, 0) > time.time():
            continue
        x = _gemini_cumle_tek(c, stil, ses, anahtar, ob)
        if isinstance(x, str):                         # "SONRAKI": bu anahtar bugün olmuyor
            continue
        _sayac_arttir(GEMINI_KAYNAK[0] if x is not None else "olmadi")
        return x
    _sayac_arttir("olmadi")
    D["kapali"] = time.time() + 3600            # bütün anahtarlar bitti: 1 saat sonra tekrar dener
    log.warning("Gemini sesi kullanılamadı (%s)", D["hata"] or "bilinmiyor")
    return None


def _gemini_cumle_tek(c: str, stil: str, ses: str, anahtar: str, ob: Path):
    """Tek anahtarla dene. Döner: ses | None (bu metin olmadı) | "SONRAKI" (anahtarın kotası bitti/reddedildi)."""
    import base64
    import httpx
    D = _GEMINI_DURUM
    ak = anahtar[-8:]
    gun = _gemini_gun()
    modeller = ([D["model"]] if D["model"] else []) + [m for m in GEMINI_MODELLER if m != D["model"]]
    for m in modeller:
        if D["biten"].get(f"{ak}|{m}") == gun:
            continue
        bicimler = ([D["bicim"]] if D["model"] == m and D["bicim"] else
                    ["yeni", "eski"] if m.startswith("gemini-3") else ["eski", "yeni"])
        sonraki_model = False
        for bicim in bicimler:
            if sonraki_model:
                break
            for deneme in range(3):
                try:
                    r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                   params={"key": anahtar}, json=_gemini_govde(c, stil, ses, bicim), timeout=120)
                except httpx.HTTPError as e:
                    D["hata"] = f"bağlantı: {e!r}"[:160]
                    time.sleep(3)
                    continue
                metin = r.text[:400]
                if r.status_code == 429:
                    if "PerDay" in metin or "per day" in metin.lower() or "limit: 0" in metin:
                        D["biten"][f"{ak}|{m}"] = gun  # bu modelin bugünkü ücretsiz kotası bitti: sıradaki model
                        D["hata"] = f"{m}: bugünkü ücretsiz kota doldu"
                        sonraki_model = True
                        break
                    D["hata"] = f"{m}: dakikalık sınır, bekleniyor"
                    time.sleep(30 * (deneme + 1))      # dakikalık sınır geçicidir: 30+60+90 sn bekle
                    continue
                if r.status_code == 404:
                    D["hata"] = f"{m}: model yok"
                    sonraki_model = True
                    break
                if r.status_code in (401, 403):
                    D["hata"] = f"anahtar kabul edilmedi ({r.status_code}): {metin[:200]}"
                    log.warning("Gemini anahtarı kabul edilmedi (%s): %s", r.status_code, metin[:300])
                    D["kotu"][anahtar] = time.time() + 3600     # bu anahtar bir saat denenmez, sıradakine geç
                    return "SONRAKI"
                if r.status_code != 200:
                    D["hata"] = f"{m} ({r.status_code}): {metin[:200]}"
                    log.info("Gemini %s/%s olmadı (%s): %s", m, bicim, r.status_code, metin[:200])
                    break                              # 400 vb.: diğer istek biçimini dene
                try:
                    parca = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                    veri = base64.b64decode(parca["data"])
                except (KeyError, IndexError, ValueError, TypeError):
                    D["hata"] = f"{m}: ses gelmedi ({metin[:120]})"
                    break
                x = _gemini_coz(veri, parca.get("mimeType", ""))
                if len(x) < SR // 5:
                    D["hata"] = f"{m}: ses çözülemedi"
                    break
                if len(x) / SR > _gemini_en_uzun(c) and deneme < 2:
                    # beklenenden çok uzun: büyük ihtimalle araya "ah/uh", nefes ya da fazladan kelime eklemiş -> tekrar iste
                    log.info("Gemini sesi metne göre fazla uzun (%.1f sn), tekrar isteniyor", len(x) / SR)
                    D["hata"] = f"{m}: metne fazladan ses ekledi, tekrar denendi"
                    continue
                dogru, neden = _gemini_dogru_mu(c, x)
                if not dogru:
                    log.info("Gemini metni aynen okumadı (%s), %s", neden,
                             "tekrar isteniyor" if deneme < 2 else "bu sahne normal sesle okunacak")
                    D["hata"] = f"{m}: {neden}"
                    if deneme < 2:
                        continue
                    D["sadakatsiz"] = D.get("sadakatsiz", 0) + 1
                    if not GEMINI_ZORUNLU[0]:
                        return None                # sadece bu sahne normal ses; Gemini kapanmaz
                    log.info("Gemini 3 denemede birebir okumadı; ses aynı kalsın diye son okuma kullanılıyor")
                D["model"], D["bicim"], D["hata"] = m, bicim, ""
                try:
                    GEMINI_ONBELLEK.mkdir(exist_ok=True)
                    for eski in GEMINI_ONBELLEK.glob("*.ses"):      # 3 günden eskiyi sil
                        if time.time() - eski.stat().st_mtime > 3 * 86400:
                            eski.unlink(missing_ok=True)
                    ob.write_bytes(veri)
                except OSError:
                    pass
                return x
    return "SONRAKI"


def konusma_araliklari(x, esik_oran: float = 0.1, bosluk: float = 0.09, en_kisa: float = 0.05) -> list:
    """Seste gerçekten konuşulan aralıklar [(bas, bit)] (sn). Ağız tam sesle birlikte açılıp kapansın diye
    (Gemini kelime zamanı vermez; tahmini zamanla ağız bazen susarken oynuyor, konuşurken duruyordu)."""
    x = np.asarray(x, np.float32)
    p = int(0.02 * SR)
    n = len(x) // p
    if n == 0:
        return []
    e = np.sqrt((x[:n * p].reshape(n, p) ** 2).mean(1))
    tepe = float(np.percentile(e, 95))
    if tepe <= 1e-5:
        return []
    ses = e > tepe * esik_oran
    out: list = []
    i = 0
    while i < n:
        if ses[i]:
            j = i
            while j < n and ses[j]:
                j += 1
            if out and i * p / SR - out[-1][1] < bosluk:
                out[-1][1] = j * p / SR
            else:
                out.append([i * p / SR, j * p / SR])
            i = j
        else:
            i += 1
    return [(a, b) for a, b in out if b - a >= en_kisa]


def _tahmini_kelimeler(c: str, sure: float, x=None) -> list[tuple[float, float, str]]:
    """Gemini kelime zamanı vermez: kelimeleri uzunluklarına göre süreye dağıt (altyazı / ağız için yeterli).
    Ses verilirse kelimeler sadece konuşulan yerlere dağılır (duraklarda altyazı ilerlemesin)."""
    kel = c.split()
    if not kel:
        return []
    seg = konusma_araliklari(x, bosluk=0.16) if x is not None else []
    S = sum(b - a for a, b in seg)
    if seg and S > 0.25 * sure:
        agirlik = np.array([len(re.sub(r"\W", "", k)) + 2 for k in kel], float)
        sinir = np.concatenate([[0], np.cumsum(agirlik) / agirlik.sum() * S])

        def gercek(s: float) -> float:
            for a, b in seg:
                if s <= b - a:
                    return a + s
                s -= b - a
            return seg[-1][1]
        out = []
        for i, k in enumerate(kel):
            kb, ke = gercek(sinir[i] + 1e-6), gercek(sinir[i + 1])
            for a, b in seg:     # iki parçaya taşan kelime: büyük payı olan parçaya otursun (durağı kapsamasın)
                if a < ke and b > kb and b < ke:
                    if b - kb >= ke - b:
                        ke = b
                    else:
                        kb = next((a2 for a2, _b2 in seg if a2 >= b), kb)
                    break
            out.append((float(kb), float(max(kb + 0.05, ke - 0.03)), k.strip(".,!?…:;\"'")))
        return out
    # cümle sonu / virgülden sonra okuyucu durur: o kelimeye biraz daha süre ver
    agirlik = np.array([len(re.sub(r"\W", "", k)) + 2 + (4 if k.endswith((".", "!", "?", "…")) else
                                                          2 if k.endswith((",", ":", ";")) else 0) for k in kel], float)
    sinir = np.concatenate([[0], np.cumsum(agirlik) / agirlik.sum() * sure])
    return [(float(sinir[i]), float(sinir[i + 1]) - 0.03, k.strip(".,!?…:;\"'")) for i, k in enumerate(kel)]


def gemini_dosya(metin: str, yol: Path, duygu: str = "spiker", ses_adi: str = "Fenrir", dil: str | None = None) -> bool:
    """Kısa bir cümleyi Gemini sesiyle WAV dosyasına yaz (arena spikeri, merge videoları). Microsoft sesine
    DÜŞMEZ: Gemini olmazsa False döner, o cümle sessiz geçer. Aynı cümle önbellekten gelir (kota harcamaz)."""
    import wave
    eski, eski_dil = GEMINI_KAYNAK[0], SES_DIL[0]
    GEMINI_KAYNAK[0] = "arena"
    if dil:
        SES_DIL[0] = dil
    try:
        x = _gemini_cumle(metin, duygu, {"gemini": ses_adi})
    except Exception as e:  # noqa: BLE001
        log.debug("Gemini kısa ses olmadı: %r", e)
        x = None
    finally:
        GEMINI_KAYNAK[0], SES_DIL[0] = eski, eski_dil
    if x is None or len(x) < SR // 5:
        return False
    x, _k = _sessizligi_kirp(x)
    v = (np.clip(np.asarray(x, np.float32), -1, 1) * 32767).astype("<i2")
    with wave.open(str(yol), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(v.tobytes())
    return Path(yol).exists() and Path(yol).stat().st_size > 1000


def seslendir(metin: str, ses: str, td: Path, ad: str, duygu: str = "normal",
              ses_ayar: dict | None = None) -> tuple[np.ndarray, list[tuple[float, float, str]]]:
    """Cümle cümle, doğal duraklarla, duyguya göre okunmuş ve işlenmiş ses + kelime zamanları.
    Soru cümlesi soru tonuyla biter; sahnenin son cümlesi biraz daha yavaş ve vurgulu; '...' sonrası daha uzun es."""
    def sayi(v):
        return int(str(v).rstrip("%Hz").replace("+", "") or 0)
    if not gemini_anahtari() and GEMINI_ZORUNLU[0]:
        raise GeminiSesYok("Gemini anahtarı yok: /sesanahtar ile anahtar gir (ses sadece Gemini)")
    if gemini_anahtari():
        # Gemini: sahnenin tamamı tek istekte (doğal akış + günlük kotayı az harcar)
        g = _gemini_cumle(metin, duygu, ses_ayar)
        if g is not None and len(g) > SR // 5:
            _GEMINI_DURUM["kullanildi"] = True
            x, _k = _sessizligi_kirp(g)
            return ses_guzellestir(x), _tahmini_kelimeler(metin, len(x) / SR, x)
        _GEMINI_DURUM["dustu"] = True
        if GEMINI_ZORUNLU[0]:
            raise GeminiSesYok(_GEMINI_DURUM.get("hata") or "Gemini sesi alınamadı")
    hiz0, perde0, guc0 = _prozodi(duygu, ses_ayar)
    cumleler = cumlelere_bol(metin) or [metin]
    parcalar, kelimeler, t = [], [], 0.0
    for j, c in enumerate(cumleler):
        hz, pr, gc = sayi(hiz0), sayi(perde0), sayi(guc0)
        if c.endswith("?"):
            pr += 6
        if c.endswith("!"):
            gc += 6
            hz += 4
        if len(cumleler) > 1 and j == len(cumleler) - 1:
            hz -= 6                       # son cümle: yavaş, vurgulu
        yol = td / f"{ad}_{j}.mp3"
        kel = asyncio.run(_bir_cumle(c, ses, yol, f"{hz:+d}%", f"{pr:+d}Hz", f"{gc:+d}%"))
        x, kirp = _sessizligi_kirp(_mp3_oku(yol))
        kelimeler += [(t + kb - kirp, t + ke - kirp, k) for kb, ke, k in kel]
        parcalar.append(x)
        es = 0.42 if c.endswith(("...", "…")) else 0.26 if j < len(cumleler) - 1 else 0.0
        if es:
            parcalar.append(np.zeros(int(es * SR), np.float32))
        t += len(x) / SR + es
    return ses_guzellestir(np.concatenate(parcalar)), kelimeler


def _mp3_oku(yol: Path) -> np.ndarray:
    ham = subprocess.run([arac("ffmpeg"), "-v", "error", "-i", str(yol), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, timeout=60, creationflags=_PENCERESIZ).stdout
    return np.frombuffer(ham, np.float32).copy()


_HK_YURUYUS = [   # hikaye fonu: (kök yarım ton, minör mü), dört ölçü
    [(0, 1), (8, 0), (3, 0), (10, 0)], [(0, 1), (5, 1), (8, 0), (7, 0)], [(0, 1), (10, 0), (8, 0), (7, 0)],
    [(0, 1), (3, 0), (8, 0), (5, 1)], [(0, 0), (9, 1), (5, 0), (7, 0)], [(0, 0), (4, 1), (9, 1), (5, 0)],
    [(9, 1), (5, 0), (0, 0), (7, 0)], [(0, 1), (8, 0), (10, 0), (0, 1)],
]


def _hk_sentez(calgi: str, f: float, sure: float) -> np.ndarray:
    tt = np.arange(int(sure * SR)) / SR
    w = 2 * np.pi * f * tt
    if calgi == "piyano":
        x = (np.sin(w) + 0.35 * np.sin(2 * w) + 0.12 * np.sin(3 * w)) * np.exp(-tt * 2.6)
    elif calgi == "kutu":        # müzik kutusu
        x = (np.sin(w) + 0.3 * np.sin(4.02 * w)) * np.exp(-tt * 3.5)
    elif calgi == "pluck":
        x = (np.sin(w) + 0.5 * np.sin(2 * w)) * np.exp(-tt * 6)
    else:                        # yumuşak flüt/ıslık
        x = (np.sin(w) + 0.08 * np.sin(2 * w)) * np.minimum(1, tt / 0.12) * np.exp(-tt * 1.4)
    return (x * np.minimum(1, tt / 0.004)).astype(np.float32)


def muzik_sec(tohum: int) -> dict:
    rnd = random.Random(tohum)
    yur = rnd.choice(_HK_YURUYUS)
    return {"yur": yur, "ton": rnd.randint(-4, 5), "bar": rnd.choice([2.6, 3.0, 3.4, 4.0]),
            "calgi": rnd.choice(["piyano", "piyano", "kutu", "pluck", "flut"]),
            "vurus": rnd.random() < 0.45,                  # hafif lo-fi davul
            "arp": rnd.random() < 0.5, "pad": rnd.uniform(0.6, 1.0),
            "olcek": [0, 2, 3, 5, 7, 8, 10] if yur[0][1] else [0, 2, 4, 5, 7, 9, 11]}


def _muzik(sure: float, tohum: int) -> np.ndarray:
    """Hafif fon müziği; her tohum ayrı şarkı (muzik_sec): ton, akor yürüyüşü, tempo, çalgı, arpej, lo-fi davul."""
    m = muzik_sec(tohum)
    rnd = random.Random(tohum * 7 + 1)
    n = int(sure * SR)
    t = np.arange(n) / SR
    out = np.zeros(n + SR * 6, np.float32)
    bar = m["bar"]
    kok0 = 57 + m["ton"]

    def nota(mi):
        return 440.0 * 2 ** ((mi - 69) / 12)

    def ekle(t0, x, kat):
        i = int(t0 * SR)
        if 0 <= i < len(out):
            k = min(len(x), len(out) - i)
            out[i:i + k] += x[:k] * kat
    tt_bar = np.arange(int((bar + 0.6) * SR)) / SR
    zarf = np.minimum(1, tt_bar / 1.0) * np.minimum(1, np.maximum(0, (bar + 0.6 - tt_bar) / 0.9))
    kick_t = np.arange(int(0.4 * SR)) / SR
    kick = (np.sin(2 * np.pi * np.cumsum(48 + 60 * np.exp(-kick_t * 25)) / SR) * np.exp(-kick_t * 10)).astype(np.float32)
    g = np.random.default_rng(tohum % 100000).standard_normal(int(0.2 * SR)).astype(np.float32)
    g = np.convolve(g, np.ones(6) / 6, "same")
    snare = g * np.exp(-np.arange(len(g)) / SR * 22) * 0.5
    for k in range(int(sure / bar) + 1):
        kok, minor = m["yur"][k % 4]
        kok += kok0
        akor = [kok, kok + (3 if minor else 4), kok + 7]
        t0 = k * bar
        for mi in akor:                      # pad
            f = nota(mi - 12)
            ekle(t0, ((0.05 * np.sin(2 * np.pi * f * tt_bar) + 0.02 * np.sin(2 * np.pi * f * 2.003 * tt_bar)) * zarf
                      ).astype(np.float32), m["pad"])
        if m["arp"]:                         # yumuşak arpej (8'lik)
            for j in range(8):
                mi = (akor + [kok + 12])[[0, 1, 2, 3, 2, 1, 2, 3][j]]
                ekle(t0 + j * bar / 8, _hk_sentez(m["calgi"], nota(mi), 0.9), 0.022)
        for _ in range(rnd.choice([1, 2, 2, 3])):     # melodi notaları (ölçekten, akora yakın)
            d = rnd.choice([0, 2, 4, 4, 7, 9])
            mi = kok0 + 12 + m["olcek"][d % 7] if rnd.random() < 0.5 else rnd.choice(akor) + 12
            ekle(t0 + rnd.choice([0, 1, 2, 3, 4, 5, 6]) * bar / 8, _hk_sentez(m["calgi"], nota(mi), 1.8), 0.055)
        if m["vurus"] and k >= 1:
            for j in range(4):
                if j in (0, 2):
                    ekle(t0 + j * bar / 4, kick, 0.12)
                else:
                    ekle(t0 + j * bar / 4, snare, 0.05)
    out = out[:n]
    r = float(np.sqrt(np.mean(out ** 2))) if n else 0.0
    return (out * (0.056 / r)).astype(np.float32) if r > 1e-6 else out     # her şarkı aynı yükseklikte


def _vus(n: int) -> np.ndarray:
    """Sahne geçişi 'vuuş' sesi."""
    x = np.random.default_rng(5).standard_normal(n).astype(np.float32)
    k = np.ones(40, np.float32) / 40
    x = np.convolve(x, k, "same")
    zarf = np.sin(np.linspace(0, np.pi, n)) ** 2
    return x * zarf * 0.25


# ---------------- çizim ----------------
@lru_cache(maxsize=8)
def _font(boy: int):
    from .arena_ciz import _font as f
    return f(boy)


def _kapla(im: np.ndarray) -> np.ndarray:
    """Görseli 1080x1920'yi tam kaplayacak şekilde büyüt (biraz fazlası: kaydırma payı)."""
    import cv2
    h, w = im.shape[:2]
    o = max(W * 1.14 / w, H * 1.14 / h)
    return cv2.resize(im, (int(w * o), int(h * o)), interpolation=cv2.INTER_CUBIC)


def _ken_burns(im: np.ndarray, u: float, yon: int, vurus: bool = False) -> np.ndarray:
    import cv2
    h, w = im.shape[:2]
    z = 1.0 + 0.07 * u if yon % 2 == 0 else 1.07 - 0.07 * u
    if vurus:                                     # ilk sahne: sert yakınlaşma ile açılış
        z += 0.12 * max(0.0, 1 - u * 6)
    cw, ch = W * 1.0 / z * (w / (W * 1.14)), H * 1.0 / z * (h / (H * 1.14))
    px = (w - cw) * (0.5 + 0.35 * (u - 0.5) * (1 if yon % 3 == 0 else -1))
    py = (h - ch) * (0.45 + 0.1 * (u - 0.5))
    m = np.float32([[W / cw, 0, -px * W / cw], [0, H / ch, -py * H / ch]])
    return cv2.warpAffine(im, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


@lru_cache(maxsize=1)
def _alt_golge() -> np.ndarray:
    y = np.linspace(0, 1, H, dtype=np.float32)
    g = np.clip((y - 0.55) / 0.45, 0, 1) ** 1.5 * 0.75 + np.clip((0.12 - y) / 0.12, 0, 1) * 0.55
    return (1 - g)[:, None, None]


def buyuk(metin: str) -> str:
    """Türkçe büyük harf: i -> İ, ı -> I (Python'un upper()'ı 'i'yi 'I' yapar)."""
    return metin.replace("i", "İ").replace("ı", "I").upper()


def _pil_yaz(img: np.ndarray, parcalar: list[tuple[str, tuple]], y: int, boy: int, kenar: int = 10,
             max_w: int = 960, cx: float = W / 2, font=None) -> None:
    """Ortalanmış, kenarlı, kelime kelime renkli tek satır yazı (BGR görüntü üzerine)."""
    from PIL import Image, ImageDraw
    _font = font or globals()["_font"]
    f = _font(boy)
    bos = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    genis = sum(bos.textlength(m + " ", font=f) for m, _ in parcalar)
    while genis > max_w and boy > 40:
        boy -= 6
        f = _font(boy)
        genis = sum(bos.textlength(m + " ", font=f) for m, _ in parcalar)
    kat = Image.new("RGBA", (W, boy * 2 + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(kat)
    x = cx - genis / 2
    bb = d.textbbox((0, 0), "".join(m for m, _ in parcalar), font=f, stroke_width=kenar)
    ty = kat.size[1] / 2 - (bb[1] + bb[3]) / 2        # dikeyde tam ortala
    for m, renk in parcalar:
        d.text((x, ty), m, font=f, fill=renk + (255,), stroke_width=kenar, stroke_fill=(0, 0, 0, 255))
        x += d.textlength(m + " ", font=f)
    a = np.array(kat)
    y0 = int(y - a.shape[0] / 2)
    y1 = min(H, y0 + a.shape[0])
    if y0 < 0 or y0 >= H:
        return
    alfa = a[: y1 - y0, :, 3:4].astype(np.float32) / 255
    renk = a[: y1 - y0, :, 2::-1].astype(np.float32)
    img[y0:y1] = (img[y0:y1] * (1 - alfa) + renk * alfa).astype(np.uint8)


def _satirlara_bol(kelimeler: list, en_cok: int = 3) -> list[list[int]]:
    """Kelimeleri 2-3'lük altyazı parçalarına böl (noktalamada bitir)."""
    gruplar, g = [], []
    for i, (_b, _e, k) in enumerate(kelimeler):
        g.append(i)
        if len(g) >= en_cok or k.endswith((".", "!", "?", ",", ":")) or len("".join(kelimeler[j][2] for j in g)) > 16:
            gruplar.append(g)
            g = []
    if g:
        gruplar.append(g)
    return gruplar


def _kutu(img, x0, y0, x1, y1, renk, alfa=0.9):
    import cv2
    kat = img.copy()
    cv2.rectangle(kat, (x0, y0), (x1, y1), renk, -1, cv2.LINE_AA)
    img[:] = cv2.addWeighted(kat, alfa, img, 1 - alfa, 0)
    cv2.rectangle(img, (x0, y0), (x1, y1), (0, 0, 0), 6, cv2.LINE_AA)


def _secenek_satirlari(metin: str, uzun: int = 22) -> list[str]:
    out, satir = [], ""
    for k in metin.split():
        if len(satir) + len(k) + 1 > uzun and satir:
            out.append(satir)
            satir = k
        else:
            satir = (satir + " " + k).strip()
    if satir:
        out.append(satir)
    return out


def soru_karti(img: np.ndarray, t: float, kart_bas: float, b: dict, dil: str) -> np.ndarray:
    """Bölüm sonu A/B kartı: sahne arkada oynamaya devam eder (hafif karartılır), soru + iki seçenek hızla gelir."""
    import cv2
    ku = min(1.0, (t - kart_bas) / 0.25)
    img = cv2.addWeighted(img, 1 - 0.35 * ku, np.zeros_like(img), 0.35 * ku, 0)
    _pil_yaz(img, [(buyuk(b["soru"]) if dil == "tr" else b["soru"].upper(), (255, 255, 255))], int(560 - 40 * (1 - ku)), 92, 11)
    for j, (harf, metin, renk) in enumerate((("A", b["a"], (40, 190, 255)), ("B", b["b"], (230, 90, 170)))):
        gor = min(1.0, max(0.0, (t - kart_bas - 0.2 - 0.25 * j) / 0.2))
        if gor <= 0:
            continue
        yy = 720 + j * 400                      # kutunun üstü
        satir = _secenek_satirlari(metin, 20)
        yuk = max(220, 74 * len(satir) + 70)
        x_off = int((1 - gor) * (300 if j == 0 else -300))
        kat = img.copy()
        _kutu(kat, 70 + x_off, yy, W - 70 + x_off, yy + yuk, renk, 0.93)
        cv2.circle(kat, (175 + x_off, yy + yuk // 2), 72, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(kat, (175 + x_off, yy + yuk // 2), 72, (0, 0, 0), 6, cv2.LINE_AA)
        img = cv2.addWeighted(kat, gor, img, 1 - gor, 0)
        if gor > 0.6:
            _pil_yaz(img, [(harf, renk[::-1])], yy + yuk // 2, 100, 0, 200, 175 + x_off)
            for k, s_ in enumerate(satir):
                _pil_yaz(img, [(buyuk(s_) if dil == "tr" else s_.upper(), (255, 255, 255))],
                         yy + yuk // 2 + int((k - (len(satir) - 1) / 2) * 74), 60, 8, 700, 610 + x_off)
    nab = 0.5 + 0.5 * math.sin(t * 6)
    _pil_yaz(img, [(YAZI[dil]["yorum"], (255, int(200 + 55 * nab), 40))], 1620, 70, 10)
    if t - kart_bas > 1.2:     # DM paylaşımı Instagram'da en güçlü sinyal: arkadaşına sorsun
        _pil_yaz(img, [(YAZI[dil]["gonder"], (255, 255, 255))], 1740, 52, 8)
    return img


# ---------------- bölüm videosu ----------------
def bolum_video(hid: str, bolum: int | str, cikti: Path, dil: str = "tr", gorsel_klasor: Path | None = None,
                kanca: bool = True) -> dict:
    """Bölüm videosu. Gemini sesi bölümün ortasında biterse (kota) bölüm tek ses olsun diye Microsoft sesiyle baştan yapılır."""
    D = _GEMINI_DURUM
    D.update(kullanildi=False, dustu=False)
    sonuc = _bolum_video(hid, bolum, cikti, dil, gorsel_klasor, kanca)
    if D["kullanildi"] and D["dustu"] and not GEMINI_ZORUNLU[0]:
        log.info("Gemini sesi bölümün ortasında bitti: bölüm tek sesle (Microsoft) yeniden yapılıyor")
        eski = D["kapali"]
        D["kapali"] = time.time() + 3600 if not eski else eski
        try:
            sonuc = _bolum_video(hid, bolum, cikti, dil, gorsel_klasor, kanca)
        finally:
            D.update(kullanildi=False, dustu=False)
    return sonuc


def _bolum_video(hid: str, bolum: int | str, cikti: Path, dil: str = "tr", gorsel_klasor: Path | None = None,
                 kanca: bool = True) -> dict:
    import cv2
    h = hikaye_oku(hid)
    SES_DIL[0] = dil
    if h.get("tarz") == "kafa":          # kodla çizilen "koca kafa" karakterler: her sahnede birebir aynı
        from . import cizgi, hikaye_kafa
        if cizgi.tarz_oku() == "cizgi":  # elle çizilmiş çizgi film tarzı (Blender'sız); çizilemezse 3D ile yapılır
            try:      # ses, kanca, yazılar, kart, kapak eski yoldan; görüntü kodla çizilen 2D çizgi film
                return hikaye_kafa.bolum_video(hid, bolum, cikti, dil, kanca=kanca, cizgi=True)
            except Exception as e:  # noqa: BLE001
                if isinstance(e, GeminiSesYok):
                    raise
                log.warning("çizgi film tarzı olmadı, 3D ile yapılıyor: %r", e)
        return hikaye_kafa.bolum_video(hid, bolum, cikti, dil, kanca=kanca)
    b = h["bolumler"][str(bolum)]
    gk = (gorsel_klasor or GORSEL_KLASOR) / hid
    tohum0 = sum(map(ord, hid)) * 1000 + sum(map(ord, str(bolum))) * 37
    # 1) görseller (paralel)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        yollar = list(ex.map(lambda ij: gorsel_al(_istem(h, ij[1]), gk / f"b{bolum}_s{ij[0]}.jpg", tohum0 + ij[0]),
                             enumerate(b["sahneler"])))
    if sum(1 for y in yollar if y) < max(3, len(yollar) - 2):
        raise RuntimeError("hikaye görselleri üretilemedi (internet / görsel servisi)")
    gorseller = [(_kapla(im) if (im := (cv2.imread(str(y)) if y else None)) is not None else None) for y in yollar]
    for i in range(len(gorseller)):      # inmeyen görselin yerine en yakın sahnenin görseli
        if gorseller[i] is None:
            gorseller[i] = next(g for j in sorted(range(len(gorseller)), key=lambda j: abs(j - i))
                                if (g := gorseller[j]) is not None)
    ses_adi = SES.get(dil, SES["tr"])
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # 2) anlatım (sahne sahne, kelime zamanlı)
        parcalar = []   # (baş, ses dizisi, kelimeler)
        t = 0.0
        for i, s in enumerate(b["sahneler"]):
            yol = td / f"a{i}.mp3"
            x, kel = seslendir(_m(s, "metin", dil), ses_adi, td, f"a{i}")   # Gemini sesi
            parcalar.append((t, x, kel))
            t += len(x) / SR + (0.25 if i else 0.15)
        kart_bas = t + 0.2
        b = {**b, **{k: _m(b, k, dil) for k in ("soru", "a", "b", "kapanis")}}
        kart_metin = f"{b['soru']} A: {b['a']} B: {b['b']} {b['kapanis']}"
        yol = td / "kart.mp3"
        kart_ses, kart_kel = seslendir(kart_metin, ses_adi, td, "kart", "merak")   # Gemini sesi
        sure = kart_bas + len(kart_ses) / SR + 1.6
        sahne_bas = [p[0] for p in parcalar] + [kart_bas]
        # 3) ses karışımı
        n = int(sure * SR)
        anlatim = np.zeros(n, np.float32)
        for bas, x, _k in parcalar + [(kart_bas, kart_ses, None)]:
            s0 = int(bas * SR)
            anlatim[s0:s0 + len(x)] += x[: n - s0]
        muzik = _muzik(sure, tohum0)
        konusma_var = kayan_ort(np.abs(anlatim) > 0.02, SR // 5)
        muzik *= 1 - 0.45 * np.clip(konusma_var * 3, 0, 1)
        for bas in sahne_bas[1:]:
            s0 = max(0, int((bas - 0.18) * SR))
            v = _vus(int(0.36 * SR))
            anlatim[s0:s0 + len(v)] += v[: n - s0]
        mono = anlatim * 1.0 + muzik * 0.8
        mono /= max(1.0, float(np.abs(mono).max()) / 0.95)
        stereo = np.stack([mono, mono], 1).astype(np.float32)
        (td / "ses.raw").write_bytes(stereo.tobytes())
        # 4) görüntü
        kelimeler = []   # (baş, bitiş, kelime, sahne)
        for i, (bas, _x, kel) in enumerate(parcalar):
            kelimeler += [(bas + kb, bas + ke, k, i) for kb, ke, k in kel]
        gruplar = []
        for i, (bas, _x, kel) in enumerate(parcalar):
            for g in _satirlara_bol(kel):
                gruplar.append(([(bas + kel[j][0], bas + kel[j][1], kel[j][2]) for j in g]))
        ust = f"{h['dizi'].get(dil, h['dizi']['tr'])}  ·  {YAZI[dil]['bolum']} {re.match(r'\d+', str(bolum)).group()}"
        cikti.parent.mkdir(parents=True, exist_ok=True)
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(td / "ses.raw"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(Path(cikti).resolve())],
            stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
        golge = _alt_golge()
        son_sahne = len(b["sahneler"]) - 1
        for f in range(int(sure * FPS)):
            t = f / FPS
            si = max(i for i, s in enumerate(sahne_bas) if s <= t + 1e-6)
            kart = si > son_sahne
            gi = min(si, son_sahne)
            s0 = sahne_bas[gi]
            s1 = sahne_bas[gi + 1] if gi + 1 < len(sahne_bas) else sure
            if kart:   # soru kartında son görsel yavaşça devam eder
                s0, s1 = sahne_bas[son_sahne], sure
            u = min(1.0, (t - s0) / max(0.1, s1 - s0))
            img = _ken_burns(gorseller[gi], u, gi, vurus=(gi == 0))
            img = (img.astype(np.float32) * golge).astype(np.uint8)
            # sahne geçişi: kısa beyaz flaş
            dt = t - sahne_bas[si]
            if 0 < si and dt < 0.12:
                img = cv2.addWeighted(img, 1 - (0.12 - dt) / 0.12 * 0.7, np.full_like(img, 255), (0.12 - dt) / 0.12 * 0.7, 0)
            # üst şerit: dizi adı + bölüm
            _kutu(img, 140, 70, W - 140, 160, (40, 20, 200), 0.85)
            _pil_yaz(img, [(ust, (255, 255, 255))], 112, 44, 4, 760)
            if not kart:
                # kelime kelime altyazı: o anki parça, söylenen kelime sarı
                g = next((g for g in gruplar if g[0][0] - 0.05 <= t <= g[-1][1] + 0.35), None)
                if g:
                    parca = [(buyuk(k) if dil == "tr" else k.upper(), (255, 225, 40) if kb - 0.02 <= t <= ke + 0.08 else (255, 255, 255))
                             for kb, ke, k in g]
                    _pil_yaz(img, parca, 1380, 92, 11)
            else:
                img = soru_karti(img, t, kart_bas, b, dil)
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        ff.wait()
    return {"yol": cikti, "sure": round(sure, 1), "baslik": h["dizi"].get(dil, h["dizi"]["tr"]), "bolum": int(re.match(r"\d+", str(bolum)).group()),
            "soru": b["soru"], "a": b["a"], "b": b["b"]}


def sonraki_bolum(h: dict, simdiki: str | None, oy: str | None) -> str | None:
    """Sıradaki bölüm anahtarı: '1' -> '2' ya da oylamaya göre '2A' / '2B' (yazılmamışsa None).
    Dallar birleşebilir: '3' yazılmışsa hem 2A'dan hem 2B'den sonra o gelir."""
    bl = h.get("bolumler") or {}
    if simdiki is None:
        return "1" if "1" in bl else (sorted(bl)[0] if bl else None)
    n = int(re.match(r"\d+", str(simdiki)).group()) + 1
    for aday in ([f"{n}{oy}"] if oy else []) + [str(n), f"{n}A", f"{n}B"]:
        if aday in bl:
            return aday
    return None


def oy_say(yorumlar: list) -> tuple[int, int]:
    """Yorumlarda 'A' / 'B' oyları ('A', 'A!', 'a şıkkı', 'bence B', '🅰️' ...).
    Yorum {'metin', 'begeni'} ise yorumun kalpleri de oy sayılır: 'A' yorumu + 5 kalp = 6 oy A.
    Cümle içindeki İngilizce 'a' (what a great story) oy sayılmaz: oy ilk ya da son kelimedir."""
    a = b = 0
    for y in yorumlar:
        agirlik = 1 + max(0, int(y.get("begeni") or 0)) if isinstance(y, dict) else 1
        ham = str(y.get("metin", "") if isinstance(y, dict) else y).lower()
        kel = re.sub(r"[^a-zçğıöşü0-9 ]", " ", ham).split()
        uc = set(kel[:1] + kel[-1:]) | ({"a", "b"} & set(kel[1:2]) if kel[:1] in (["bence"], ["i"]) else set())
        if kel[1:2] == ["şıkkı"] or kel[1:2] == ["şıkkı"]:
            uc.add(kel[0])
        va = "🅰" in ham or "a" in uc
        vb = "🅱" in ham or "b" in uc
        if va and not vb:
            a += agirlik
        elif vb and not va:
            b += agirlik
    return a, b


def baslik_yaz(metin: str, dil: str = "tr") -> str:
    """Başlık harfleri: 'para için her şey' -> 'Para İçin Her Şey' (Python .title() Türkçe i'yi bozar: 'Için')."""
    if dil != "tr":
        return str(metin).title()
    kucuk = str(metin).replace("I", "ı").replace("İ", "i").lower()
    return " ".join((k[:1].replace("i", "İ").replace("ı", "I").upper() + k[1:]) if k else k for k in kucuk.split(" "))


def aciklama(sonuc: dict, dil: str = "tr") -> str:
    sonuc = {**sonuc, "baslik": baslik_yaz(sonuc["baslik"], dil)}
    ilk = f"{sonuc['paylasim']}\n\n" if sonuc.get("paylasim") else ""
    sec = sonuc.get("secilen")
    if isinstance(sec, dict) and sec.get("harf") and sec.get("metin"):
        ilk += (f"Geçen bölümde çoğunluk {sec['harf']} dedi: {sec['metin']}. Bakalım ne oldu...\n\n" if dil == "tr"
                else f"Last episode most of you chose {sec['harf']}: {sec['metin']}. Let's see what happened...\n\n")
    if sonuc.get("istek"):
        ilk += ("Bu dizi yorumlarınızdaki bir istekten doğdu. Sıradaki fikir senden gelsin, yorumlara yaz.\n\n"
                if dil == "tr" else "This series came from a request in your comments. Write your idea for the next one.\n\n")
    son = bool(sonuc.get("son"))      # dizinin son bölümü: A/B sıradaki yeni hikaye fikri, PART N+1 yok
    onceki = ""
    if int(sonuc.get("bolum") or 1) > 1:  # diziye ortadan gelen: baştan izlemek için profile gitsin
        onceki = ("\nÖnceki bölümler profilimde, kaçırdıysan baştan izle 👆" if dil == "tr"
                  else "\nMissed the start? Earlier parts are on my profile 👆")
    if dil == "tr":
        ek = "".join(f" #{e}" for e in (sonuc.get("etiketler") or [])[:4]) + (" #yılbaşı" if sonuc.get("yilbasi") else "")
        cagri = ("Bu dizinin son bölümüydü. Sıradaki hikaye hangisi olsun? Yorumlara A ya da B yaz 👇\n"
                 "Takip et, yeni hikaye gelince kaçırma." if son else
                 f"Yorumlara A ya da B yaz 👇 Çoğunluk ne derse PART {sonuc['bolum'] + 1} öyle devam edecek!\n"
                 f"Takip et, PART {sonuc['bolum'] + 1} gelince kaçırma.")
        return (f"{ilk}{sonuc['baslik']} | {'SON BÖLÜM' if son else 'PART ' + str(sonuc['bolum'])} 📖\n{sonuc['soru']}\n"
                f"🅰️ {sonuc['a']}\n🅱️ {sonuc['b']}\n{cagri}{onceki}\n\n"
                f"#hikaye #dizi #senkararver #keşfet #duygusal #shorts{ek}")
    cagri = ("That was the final episode. Which story should come next? Comment A or B 👇\n"
             "Follow so you don't miss the new story." if son else
             f"Comment A or B 👇 The majority decides how PART {sonuc['bolum'] + 1} goes!\n"
             f"Follow so you don't miss PART {sonuc['bolum'] + 1}.")
    return (f"{ilk}{sonuc['baslik']} | {'FINAL PART' if son else 'PART ' + str(sonuc['bolum'])} 📖\n{sonuc['soru']}\n"
            f"🅰️ {sonuc['a']}\n🅱️ {sonuc['b']}\n{cagri}{onceki}\n\n#story #youdecide #drama #shorts"
            + (" #newyear" if sonuc.get("yilbasi") else ""))


def yt_baslik(sonuc: dict, dil: str = "tr") -> str:
    """YouTube başlığı: varsa merak cümlesi önde (aramada ve listede ilk o okunur), sonra dizi adı ve bölüm."""
    ad = f"{baslik_yaz(sonuc['baslik'], dil)} | PART {sonuc['bolum']}"
    if sonuc.get("paylasim"):
        tam = f"{sonuc['paylasim']} | {ad} #shorts"
        if len(tam) <= 100:
            return tam
    return f"{ad} 📖 #shorts"[:100]

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    a = sys.argv[1:]
    hid, bolum = (a + ["temizlikcinin_oglu", "1"])[:2] if len(a) < 2 else a[:2]
    dil = a[2] if len(a) > 2 else "tr"
    out = Path(a[3]) if len(a) > 3 else Path(f"{hid}_b{bolum}_{dil}.mp4")
    print(bolum_video(hid, bolum, out, dil))
