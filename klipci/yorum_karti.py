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
    if int(begeni or 0) > 0:     # 0 beğeni yazmak yorumu değersiz gösteriyordu: o zaman sadece "yaptık"
        _kalp(c, tx + 14, ky, 14, (237, 73, 86))
        c.text((tx + 40, ky - 18), str(int(begeni)), font=f_kucuk, fill=(90, 90, 90))
        yx = tx + 110
    else:
        yx = tx
    c.text((yx, ky - 18), y_["yaptik"] if tur == "istek" else "", font=f_kucuk, fill=(67, 160, 71))
    # üstteki etiket
    et = y_["istek"] if tur == "istek" else y_["secim"] + (f": {ek}" if ek else "")
    ew = c.textlength(et, font=f_etiket) + 56
    c.rounded_rectangle([pad - 6, 0, pad - 6 + ew, etiket_h], etiket_h // 2, fill=(255, 196, 0))
    c.text((pad - 6 + ew / 2, etiket_h / 2), et, font=f_etiket, fill=(20, 20, 20), anchor="mm")
    return im


def sonuc_karti(harf: str, yuzde: int, secenek: str, dil: str = "tr", toplam: int = 0):
    """Oylama sonucu: '%55 oyla A seçildi' + seçeneğin yazısı + A/B yüzde çubuğu (RGBA PIL resmi)."""
    from PIL import Image, ImageDraw
    harf = harf.upper()
    yuzde = max(0, min(100, int(round(yuzde))))
    ya, yb = (yuzde, 100 - yuzde) if harf == "A" else (100 - yuzde, yuzde)
    W = GENISLIK
    f_bas, f_buyuk, f_sec, f_kucuk = _font(32, True), _font(64, True), _font(42), _font(34, True)
    gecici = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    satirlar = _sar(gecici, "“" + _temiz(secenek) + "”", f_sec, W - 100, 2)
    H = 40 + 44 + 80 + len(satirlar) * 54 + 30 + 66 + 40
    im = Image.new("RGBA", (W + 20, H + 20), (0, 0, 0, 0))
    c = ImageDraw.Draw(im)
    c.rounded_rectangle([12, 12, W + 12, H + 12], 40, fill=(0, 0, 0, 60))
    c.rounded_rectangle([0, 0, W, H], 40, fill=(22, 24, 38, 242))
    y = 40
    bas = ("OYLAMA SONUCU" if dil == "tr" else "VOTE RESULT") + (f"  ·  {toplam} {'oy' if dil == 'tr' else 'votes'}"
                                                                 if toplam else "")
    c.text((W / 2, y + 16), bas, font=f_bas, fill=(255, 196, 0), anchor="mm")
    y += 44
    buyuk = (f"%{yuzde} oyla {harf} seçildi!" if dil == "tr" else f"{harf} won with {yuzde}%!")
    c.text((W / 2, y + 38), buyuk, font=f_buyuk, fill="white", anchor="mm")
    y += 80
    for s_ in satirlar:
        c.text((W / 2, y + 24), s_, font=f_sec, fill=(230, 230, 240), anchor="mm")
        y += 54
    y += 30
    # yüzde çubuğu: A mavi, B kırmızı; kazanan taraf parlak
    x0, x1, h = 50, W - 50, 66
    orta = x0 + (x1 - x0) * ya / 100
    a_r, b_r = (30, 136, 229), (229, 57, 53)
    c.rounded_rectangle([x0, y, x1, y + h], h // 2, fill=b_r)
    if ya > 0:
        c.rounded_rectangle([x0, y, max(x0 + h, orta), y + h], h // 2, fill=a_r)
        if 0 < yb:
            c.rectangle([max(x0 + h / 2, orta - h / 2), y, orta, y + h], fill=a_r)
    c.text((x0 + 26, y + h / 2), f"A %{ya}" if dil == "tr" else f"A {ya}%", font=f_kucuk, fill="white", anchor="lm")
    c.text((x1 - 26, y + h / 2), f"%{yb} B" if dil == "tr" else f"{yb}% B", font=f_kucuk, fill="white", anchor="rm")
    return im


def videoya_ekle_cok(mp4: Path, kartlar: list) -> bool:
    """Birden çok kart: [(kart, bas, bit, 'alt' | 'ust'), ...]. Alttakiler aşağıdan, üsttekiler yukarıdan kayarak
    gelir, sonunda solar. Başarılıysa True."""
    mp4 = Path(mp4)
    if not kartlar:
        return True
    try:
        with tempfile.TemporaryDirectory() as td:
            girdiler, parcalar, onceki = [], [], "0:v"
            gir = 0.35
            for i, (kart, bas, bit, konum) in enumerate(kartlar, 1):
                png = Path(td) / f"kart{i}.png"
                kart.save(png)
                girdiler += ["-loop", "1", "-t", str(bit + 1), "-i", str(png)]
                kay = f"if(lt(t,{bas + gir}),(1-(t-{bas})/{gir}),0)"
                y_ifade = (f"H-h-{ALT_BOSLUK}+{kay}*(h+{ALT_BOSLUK})" if konum == "alt"
                           else f"{UST_BOSLUK}-{kay}*(h+{UST_BOSLUK})")
                parcalar.append(f"[{i}:v]format=rgba,fade=t=out:st={bit - 0.4}:d=0.4:alpha=1[k{i}]")
                parcalar.append(f"[{onceki}][k{i}]overlay=x=(W-w)/2:y='{y_ifade}':"
                                f"enable='between(t,{bas},{bit})'[v{i}]")
                onceki = f"v{i}"
            gecici = Path(td) / "cikti.mp4"
            subprocess.run([arac("ffmpeg"), "-y", "-v", "error", "-i", str(mp4), *girdiler,
                            "-filter_complex", ";".join(parcalar), "-map", f"[{onceki}]", "-map", "0:a?",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-c:a", "copy", "-movflags", "+faststart", str(gecici)],
                           check=True, timeout=900, creationflags=PENCERESIZ)
            gecici.replace(mp4)
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("kart videoya eklenemedi: %r", e)
        return False


ALT_BOSLUK = 220      # alttaki kart: videonun altından bu kadar yukarıda (Instagram yazıları altta kalır)
UST_BOSLUK = 230      # üstteki kart: hikayenin üst şeridinin (dizi adı) altında


def videoya_ekle(mp4: Path, kart, bas: float = 0.4, bit: float = 5.0) -> bool:
    """Kartı videonun ALT kısmına [bas, bit] saniyeleri arasında koy."""
    return videoya_ekle_cok(mp4, [(kart, bas, bit, "alt")])


def en_iyi_yorum(yorumlar: list[dict], uygun) -> dict | None:
    """uygun(metin) True olan yorumlardan en çok kalp alanı (eşitse en uzun/anlamlı olanı)."""
    adaylar = [y for y in yorumlar if str(y.get("metin", "")).strip() and uygun(str(y.get("metin", "")))]
    if not adaylar:
        return None
    return max(adaylar, key=lambda y: (int(y.get("begeni") or 0), min(len(str(y.get("metin", ""))), 60)))
