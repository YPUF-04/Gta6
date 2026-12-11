"""İzleyici yorumu kartı: "yorumda istediniz, yaptık" göstermek için videonun altına kısa süre konan yorum görüntüsü.

Kart, sosyal medyadaki yorum kutusuna benzer: yuvarlak profil harfi, @kullanıcı adı, yorum metni, kalp sayısı ve
üstünde küçük bir etiket ("YORUMDAN İSTEK" / "SİZ SEÇTİNİZ"). Ücretsiz: PIL ile çizilir, ffmpeg ile videoya konur.
"""
from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

from .kayit import arac, _PENCERESIZ as PENCERESIZ

log = logging.getLogger(__name__)

GENISLIK = 900          # kartın eni (1080 genişlikli videoda)
_RENKLER = [(229, 57, 53), (30, 136, 229), (67, 160, 71), (251, 140, 0), (142, 36, 170), (0, 137, 123),
            (216, 27, 96), (94, 53, 177)]
_PLATFORM = {"youtube": ("YouTube", (255, 0, 0)), "instagram": ("Instagram", (225, 48, 108)),
             "facebook": ("Facebook", (24, 119, 242)), "threads": ("Threads", (20, 20, 20))}
YAZI = {
    "tr": {"istek": "YORUMDAN İSTEK", "secim": "SİZ SEÇTİNİZ", "yaptik": "İstediniz, yaptık!"},
    "en": {"istek": "YOU ASKED IN THE COMMENTS", "secim": "YOU CHOSE", "yaptik": "You asked, we made it!"},
}


def _font(boy: int, kalin: bool = False):
    from PIL import ImageFont
    adlar = (["seguisb.ttf", "C:/Windows/Fonts/seguisb.ttf", "arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"] if kalin else
             ["segoeui.ttf", "C:/Windows/Fonts/segoeui.ttf", "arial.ttf", "C:/Windows/Fonts/arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"])
    for ad in adlar:
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            continue
    return ImageFont.load_default()


def _temiz(metin: str) -> str:
    """Emojiler normal yazı tipinde kutu (□) çıkıyor: at."""
    return " ".join("".join(ch for ch in str(metin) if ord(ch) < 0x2190 or 0x3000 <= ord(ch) < 0xD800
                            or 0xF900 <= ord(ch) < 0xFE00).split())


def _sar(ciz, metin: str, font, en: int, satir_max: int = 3) -> list[str]:
    kelimeler, satirlar, su = str(metin).split(), [], ""
    for k in kelimeler:
        dene = (su + " " + k).strip()
        if ciz.textlength(dene, font=font) <= en:
            su = dene
            continue
        if su:
            satirlar.append(su)
        su = k
        while ciz.textlength(su, font=font) > en and len(su) > 4:   # çok uzun tek kelime
            satirlar.append(su[: len(su) // 2])
            su = su[len(su) // 2:]
    if su:
        satirlar.append(su)
    if len(satirlar) > satir_max:
        satirlar = satirlar[:satir_max]
        while satirlar[-1] and ciz.textlength(satirlar[-1] + "…", font=font) > en:
            satirlar[-1] = satirlar[-1][:-1]
        satirlar[-1] += "…"
    return satirlar or [""]


def _kalp(ciz, x: float, y: float, r: float, renk) -> None:
    """Küçük kalp (emoji fontu olmadan)."""
    ciz.ellipse([x - r, y - r * 0.6, x, y + r * 0.4], fill=renk)
    ciz.ellipse([x, y - r * 0.6, x + r, y + r * 0.4], fill=renk)
    ciz.polygon([(x - r * 0.98, y), (x + r * 0.98, y), (x, y + r * 1.1)], fill=renk)


def kart_ciz(kim: str, metin: str, begeni: int = 0, dil: str = "tr", plat: str = "youtube",
             tur: str = "istek", ek: str = ""):
    """Yorum kartı (RGBA PIL resmi). tur: 'istek' (kapışma isteği) ya da 'secim' (hikaye oyu). ek: etikete eklenen
    kısa yazı (ör. 'B')."""
    from PIL import Image, ImageDraw
    y_ = YAZI.get(dil, YAZI["en"])
    kim = _temiz(kim or "?").strip() or "?"
    if not kim.startswith("@"):
        kim = "@" + kim.replace(" ", "")
    f_ad, f_metin, f_etiket, f_kucuk = _font(38, True), _font(40), _font(30, True), _font(30, True)
    gecici = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    pad, av = 34, 92
    metin_en = GENISLIK - pad * 3 - av
    satirlar = _sar(gecici, _temiz(metin), f_metin, metin_en)
    satir_h = 52
    govde_h = max(av, 50 + len(satirlar) * satir_h + 50) + pad * 2
    etiket_h = 62
    H = govde_h + etiket_h // 2 + 12
    im = Image.new("RGBA", (GENISLIK + 20, H + 20), (0, 0, 0, 0))
    c = ImageDraw.Draw(im)
    ust = etiket_h // 2
    # gölge + kart
    c.rounded_rectangle([14, ust + 14, GENISLIK + 14, ust + govde_h + 14], 36, fill=(0, 0, 0, 60))
    c.rounded_rectangle([0, ust, GENISLIK, ust + govde_h], 36, fill=(255, 255, 255, 250))
    # profil harfi
    renk = _RENKLER[sum(map(ord, kim)) % len(_RENKLER)]
    ax, ay = pad, ust + pad
    c.ellipse([ax, ay, ax + av, ay + av], fill=renk)
    harf = (kim.lstrip("@")[:1] or "?").upper()
    fh = _font(50, True)
    c.text((ax + av / 2, ay + av / 2), harf, font=fh, fill="white", anchor="mm")
    # ad + platform
    tx = ax + av + pad
    c.text((tx, ay + 2), kim[:28], font=f_ad, fill=(20, 20, 20))
    p_ad, p_renk = _PLATFORM.get(plat, ("", (120, 120, 120)))
    if p_ad:
        px = tx + c.textlength(kim[:28], font=f_ad) + 18
        c.text((px, ay + 8), "· " + p_ad, font=_font(30), fill=p_renk)
    # yorum
    for i, s in enumerate(satirlar):
        c.text((tx, ay + 56 + i * satir_h), s, font=f_metin, fill=(35, 35, 35))
    # kalp + sayı
    ky = ay + 56 + len(satirlar) * satir_h + 22
    _kalp(c, tx + 14, ky, 14, (237, 73, 86))
    c.text((tx + 40, ky - 18), str(int(begeni or 0)), font=f_kucuk, fill=(90, 90, 90))
    c.text((tx + 110, ky - 18), y_["yaptik"] if tur == "istek" else "", font=f_kucuk, fill=(67, 160, 71))
    # üstteki etiket
    et = y_["istek"] if tur == "istek" else y_["secim"] + (f": {ek}" if ek else "")
    ew = c.textlength(et, font=f_etiket) + 56
    c.rounded_rectangle([pad - 6, 0, pad - 6 + ew, etiket_h], etiket_h // 2, fill=(255, 196, 0))
    c.text((pad - 6 + ew / 2, etiket_h / 2), et, font=f_etiket, fill=(20, 20, 20), anchor="mm")
    return im


def videoya_ekle(mp4: Path, kart, bas: float = 0.4, bit: float = 5.0, alt_bosluk: int = 220) -> bool:
    """Kartı videonun ALT kısmına [bas, bit] saniyeleri arasında kayarak gelip giden şekilde koy. Başarılıysa True."""
    mp4 = Path(mp4)
    try:
        with tempfile.TemporaryDirectory() as td:
            png = Path(td) / "kart.png"
            kart.save(png)
            gecici = Path(td) / "cikti.mp4"
            gir = 0.35
            # x: ortada; y: alttan alt_bosluk yukarıda; ilk 0.35 sn aşağıdan kayarak gelir, sonda solar
            y_ifade = (f"H-h-{alt_bosluk}+if(lt(t,{bas + gir}),(1-(t-{bas})/{gir})*(h+{alt_bosluk}),0)")
            filtre = (f"[1:v]format=rgba,fade=t=out:st={bit - 0.4}:d=0.4:alpha=1[k];"
                      f"[0:v][k]overlay=x=(W-w)/2:y='{y_ifade}':enable='between(t,{bas},{bit})'[v]")
            subprocess.run([arac("ffmpeg"), "-y", "-v", "error", "-i", str(mp4), "-loop", "1", "-t", str(bit + 1),
                            "-i", str(png), "-filter_complex", filtre, "-map", "[v]", "-map", "0:a?",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-c:a", "copy", "-movflags", "+faststart", str(gecici)],
                           check=True, timeout=600, creationflags=PENCERESIZ)
            gecici.replace(mp4)
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("yorum kartı videoya eklenemedi: %r", e)
        return False


def en_iyi_yorum(yorumlar: list[dict], uygun) -> dict | None:
    """uygun(metin) True olan yorumlardan en çok kalp alanı (eşitse en uzun/anlamlı olanı)."""
    adaylar = [y for y in yorumlar if str(y.get("metin", "")).strip() and uygun(str(y.get("metin", "")))]
    if not adaylar:
        return None
    return max(adaylar, key=lambda y: (int(y.get("begeni") or 0), min(len(str(y.get("metin", ""))), 60)))
