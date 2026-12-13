"""Claude (Pro aboneliği) ile yazdırma: bilgisayardaki Claude Code programı (`claude`) üzerinden.

Kurulum (bir kere, bot bilgisayarında):
    1) Claude Code'u kur  (https://code.claude.com  ->  Windows kurulum komutu)
    2) Komut satırında `claude` yaz, açılınca Pro hesabınla giriş yap, sonra çık.
Bundan sonra bot hikaye / senaryo yazarken önce Claude'u dener; Claude'un limiti dolarsa ya da yoksa ücretsiz
Gemini'ye geçer. API anahtarı gerekmez, kart gerekmez: abonelik kotası kullanılır.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time

log = logging.getLogger(__name__)

AYAR = {"acik": True, "model": "", "zaman_asimi": 900}
KAPALI_DOSYA = "claude_kapali.txt"      # bu dosya varsa Claude kullanılmaz (/claude kapat)


def _kapali() -> bool:
    return not AYAR.get("acik", True) or os.path.exists(KAPALI_DOSYA)


def ac_kapat(ac: bool) -> None:
    if ac:
        if os.path.exists(KAPALI_DOSYA):
            os.remove(KAPALI_DOSYA)
    else:
        with open(KAPALI_DOSYA, "w", encoding="utf-8") as f:
            f.write("kapali")
_DINLEN = [0.0]          # limit dolunca bu zamana kadar Claude'a sorma
_SON_HATA = [""]


def yol() -> str:
    """`claude` programının yolu (yoksa boş)."""
    for ad in ("claude", "claude.cmd", "claude.exe"):
        y = shutil.which(ad)
        if y:
            return y
    ev = os.path.expanduser("~")
    for y in (os.path.join(ev, ".local", "bin", "claude.exe"), os.path.join(ev, ".local", "bin", "claude"),
              os.path.join(ev, ".claude", "local", "claude")):
        if os.path.isfile(y):
            return y
    return ""


def acik() -> bool:
    return not _kapali() and bool(yol()) and time.time() >= _DINLEN[0]


def _ortam() -> dict:
    e = dict(os.environ)
    # API anahtarı ortamda varsa Claude Code onu (ücretli) kullanır: abonelik kullanılsın diye çıkarıyoruz
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        e.pop(k, None)
    return e


def yaz(istem: str, arama: bool = False) -> str:
    """Claude'a metin yazdır. Olmazsa boş döner (çağıran Gemini'ye geçer)."""
    p = yol()
    if not p or _kapali() or time.time() < _DINLEN[0]:
        return ""
    komut = [p, "-p", "--output-format", "json"]
    if AYAR.get("model"):
        komut += ["--model", AYAR["model"]]
    if arama:
        komut += ["--allowedTools", "WebSearch,WebFetch"]
    else:
        komut += ["--disallowedTools", "Bash,Edit,Write,WebSearch,WebFetch"]
    try:
        with tempfile.TemporaryDirectory(prefix="klipci_claude_") as d:   # proje dosyalarına dokunmasın
            r = subprocess.run(komut, input=istem, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=d, env=_ortam(), timeout=int(AYAR.get("zaman_asimi", 900)))
    except (OSError, subprocess.SubprocessError) as e:
        _SON_HATA[0] = repr(e)[:200]
        log.warning("Claude çalışmadı: %r", e)
        return ""
    cikti = (r.stdout or "").strip()
    try:
        veri = json.loads(cikti)
    except ValueError:
        veri = {"is_error": True, "result": cikti or r.stderr}
    metin = str(veri.get("result") or "")
    if veri.get("is_error") or r.returncode != 0:
        k = (metin + " " + (r.stderr or "")).lower()
        if any(s in k for s in ("limit", "usage", "quota", "rate")):
            _DINLEN[0] = time.time() + 3600              # abonelik limiti: 1 saat dinlen, Gemini'ye geç
        elif any(s in k for s in ("login", "log in", "auth", "invalid api key", "credential")):
            _DINLEN[0] = time.time() + 6 * 3600          # giriş yapılmamış
        _SON_HATA[0] = (metin or r.stderr or "")[:200]
        log.info("Claude yazamadı: %s", _SON_HATA[0])
        return ""
    _SON_HATA[0] = ""
    return metin


def durum() -> str:
    """Telegram /claude için kısa durum yazısı."""
    p = yol()
    if not p:
        return ("🤖 Claude bağlı değil: bu bilgisayarda Claude Code yok.\n"
                "Kurmak için: code.claude.com adresindeki Windows kurulum komutunu çalıştır, sonra komut satırında "
                "`claude` yazıp Pro hesabınla giriş yap. Bitince /claude yaz.")
    if _kapali():
        return "🤖 Claude kurulu ama kapalı (/claude ac ile aç)."
    s = f"🤖 Claude kurulu ({p}).\n"
    if time.time() < _DINLEN[0]:
        s += f"⏸ Şu an dinleniyor ({int((_DINLEN[0] - time.time()) / 60)} dk), bu arada Gemini yazıyor.\n"
    if _SON_HATA[0]:
        s += f"Son hata: {_SON_HATA[0]}\n"
    return s + ("Hikayeleri önce Claude yazar; olmazsa ücretsiz Gemini devreye girer.\n"
                "Komutlar: /claude dene · /claude kapat · /claude ac")


def dene() -> str:
    _DINLEN[0] = 0.0
    m = yaz('Reply with exactly: {"ok": true}')
    return "✅ Claude çalışıyor (Pro hesabı bağlı)." if "ok" in m else "❌ Claude cevap vermedi.\n" + durum()
