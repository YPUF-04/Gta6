"""SADE KONSOL: siyah pencerede (cmd) sadece ne olduğu anlaşılır kısa satırlar görünür.
Ayrıntıların hepsi yine logs/klipci.log dosyasına yazılır (hata ayıklamak için oraya bak).
config.yaml'da  konsol_detay: true  yazarsan eski ayrıntılı görünüm geri gelir."""
from __future__ import annotations

import logging
import time

_log = logging.getLogger("klipci.durum")
_son: dict[str, float] = {}


def yaz(metin: str, tekrar_sn: float = 0) -> None:
    """Konsola sade bir satır. tekrar_sn verilirse aynı satır bu süre içinde tekrar yazılmaz."""
    if tekrar_sn and time.time() - _son.get(metin, 0) < tekrar_sn:
        return
    _son[metin] = time.time()
    _log.info(metin)


class SadeBicim(logging.Formatter):
    """Konsol: '14:05  ✅ TR: yeni video hazır'. Uyarı/hata tek satır, ayrıntısı dosyada."""

    def format(self, r: logging.LogRecord) -> str:
        saat = time.strftime("%H:%M", time.localtime(r.created))
        mesaj = r.getMessage().replace("\n", " ")
        if r.name == "klipci.durum":
            return f"{saat}  {mesaj}"
        ikon = "❌ HATA" if r.levelno >= logging.ERROR else "⚠️"
        modul = r.name.rsplit(".", 1)[-1]
        ek = " (ayrıntı: logs\\klipci.log)" if r.exc_info or r.levelno >= logging.ERROR else ""
        return f"{saat}  {ikon} [{modul}] {mesaj[:220]}{ek}"


class SadeSuzgec(logging.Filter):
    """Konsola: durum satırları + uyarılar/hatalar. (Bilgi satırları sadece dosyaya.)"""

    def filter(self, r: logging.LogRecord) -> bool:
        return r.name == "klipci.durum" or r.levelno >= logging.WARNING
