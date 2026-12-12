"""Altyazı çevirisi. Önce GEMINI (ücretsiz anahtarlar, /sesanahtar; doğal, argo/oyun dilini anlayan çeviri),
bütün anahtarların günlük kotası biterse Google Çeviri'nin herkese açık adresi (yedek).

Yabancı dilde (Arapça, Almanca...) konuşan yayıncının altyazısı Türkçe ve İngilizce hesaplar için çevrilir.
Olmazsa None döner; program İngilizce için Whisper'ın kendi çevirisini kullanır.
"""
from __future__ import annotations

import json
import logging
import time

import httpx

log = logging.getLogger("ceviri")
ADRES = "https://translate.googleapis.com/translate_a/single"
_AYRAC = "\n"


_bekle_bitis = 0.0   # "çok fazla istek" (429) gelince bir süre hiç deneme


def cevir(metinler: list[str], hedef: str, kaynak: str = "auto") -> list[str] | None:
    """Her satırı ayrı çevirir (sıra ve sayı korunur). Olmazsa None."""
    global _bekle_bitis
    if not metinler:
        return []
    g = gemini_cevir(metinler, hedef, kaynak)
    if g is not None:
        return g
    if time.time() < _bekle_bitis:
        return None
    try:
        return _cevir(metinler, hedef, kaynak)
    except _CokIstek:
        _bekle_bitis = time.time() + 30 * 60
        log.warning("yedek çeviri (Google) de 'çok fazla istek' dedi: 30 dk dinlenecek")
        return None


DILLER = {"tr": "Turkish", "en": "English", "de": "German", "es": "Spanish", "fr": "French", "ar": "Arabic",
          "pt": "Portuguese", "ru": "Russian", "it": "Italian", "ja": "Japanese", "ko": "Korean"}
MODELLER = ["gemini-flash-lite-latest", "gemini-2.5-flash-lite", "gemini-flash-latest", "gemini-2.5-flash"]
_BITEN: dict[str, float] = {}      # "anahtar|model" -> bu zamana kadar deneme (kota doldu)
_UYARI = [0.0]


def gemini_cevir(metinler: list[str], hedef: str, kaynak: str = "auto") -> list[str] | None:
    """Gemini ile satır satır çeviri (sıra ve sayı korunur). Anahtar yoksa / hepsinin kotası bittiyse None."""
    try:
        from . import hikaye
        anahtarlar = hikaye.gemini_anahtarlari()
    except Exception:  # noqa: BLE001
        return None
    if not anahtarlar:
        return None
    temiz = [m.replace("\n", " ").strip() for m in metinler]
    istem = (f"Translate each line of this JSON array from {DILLER.get(kaynak, 'the source language')} into natural, "
             f"casual {DILLER.get(hedef, hedef)} as a native speaker would say it in a gaming/stream clip subtitle. "
             "Keep slang, jokes and swearing mild but natural, keep names and game terms. Same number of lines, same "
             "order. Output ONLY a JSON array of strings.\n" + json.dumps(temiz, ensure_ascii=False))
    simdi = time.time()
    for a in anahtarlar:
        for m in MODELLER:
            k = f"{a[-8:]}|{m}"
            if _BITEN.get(k, 0) > simdi:
                continue
            try:
                r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                               params={"key": a}, timeout=60,
                               json={"contents": [{"role": "user", "parts": [{"text": istem}]}],
                                     "generationConfig": {"temperature": 0.3,
                                                          "responseMimeType": "application/json"}})
            except httpx.HTTPError as e:
                log.debug("Gemini çeviri bağlantı: %r", e)
                return None
            if r.status_code == 429:
                gunluk = "perday" in r.text.lower().replace(" ", "") or "limit: 0" in r.text
                _BITEN[k] = simdi + (6 * 3600 if gunluk else 120)
                continue
            if r.status_code in (400, 401, 403):
                if "API_KEY" in r.text or r.status_code in (401, 403):
                    break                                  # anahtar geçersiz: sıradaki anahtar
                _BITEN[k] = simdi + 6 * 3600               # bu model yok
                continue
            if r.status_code != 200:
                _BITEN[k] = simdi + 300
                continue
            try:
                metin = "".join(p_.get("text", "") for p_ in r.json()["candidates"][0]["content"]["parts"])
                a_, b_ = metin.find("["), metin.rfind("]")
                out = [str(x).strip() for x in json.loads(metin[a_:b_ + 1])]
            except (KeyError, IndexError, ValueError, TypeError):
                continue
            if len(out) == len(temiz) and all(out):
                return out
    if time.time() - _UYARI[0] > 3600:
        _UYARI[0] = time.time()
        log.warning("Gemini çevirisi şu an yapılamadı (kota?) — yedek çeviri (Google) kullanılıyor")
    return None


class _CokIstek(Exception):
    pass


def _cevir(metinler: list[str], hedef: str, kaynak: str = "auto") -> list[str] | None:
    temiz = [m.replace("\n", " ").strip() for m in metinler]
    try:
        r = httpx.get(ADRES, params={"client": "gtx", "sl": kaynak or "auto", "tl": hedef, "dt": "t",
                                     "q": _AYRAC.join(temiz)},
                      headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        if getattr(r, "status_code", 200) == 429:
            raise _CokIstek()
        r.raise_for_status()
        j = r.json()
        cikti = "".join(parca[0] for parca in (j[0] or []) if parca and parca[0])
        satirlar = [s.strip() for s in cikti.split(_AYRAC)]
        if len(satirlar) != len(temiz):
            # satır sayısı tutmadıysa tek tek çevir
            satirlar = []
            for m in temiz:
                tek = cevir_tek(m, hedef, kaynak)
                if tek is None:
                    return None
                satirlar.append(tek)
        return satirlar
    except _CokIstek:
        raise
    except Exception as e:  # noqa: BLE001
        log.warning("çeviri yapılamadı (%s→%s): %r", kaynak, hedef, e)
        return None


def cevir_tek(metin: str, hedef: str, kaynak: str = "auto") -> str | None:
    try:
        r = httpx.get(ADRES, params={"client": "gtx", "sl": kaynak or "auto", "tl": hedef, "dt": "t", "q": metin},
                      headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        return "".join(p[0] for p in (r.json()[0] or []) if p and p[0]).strip()
    except Exception as e:  # noqa: BLE001
        log.warning("çeviri yapılamadı: %r", e)
        return None
