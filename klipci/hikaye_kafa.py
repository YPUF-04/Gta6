""""Koca kafa" tarzı hikaye videoları: karakterler kodla çizilir (beyaz yuvarlak kafa, kalın kaşlar, takım elbise),
bu yüzden her sahnede BİREBİR aynı görünürler. Konuşurken ağız oynar, göz kırpar, hafifçe sallanırlar.
Sahne: arka plan (sokak / ev / ofis, kodla çizilir) + karakterler + damga ("İFLAS") / para sayacı + tek kelime altyazı.

Kullanım:  python -m klipci.hikaye_kafa son_yuz_lira 1 [tr|en] [cikti.mp4]
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from .hikaye import (seslendir, ses_seviyele, SES, SR, YAZI, H, W, FPS, _m, _mp3_oku, _muzik, _pil_yaz, _tts_kelimeli, _vus, buyuk, hikaye_oku,
                     soru_karti, konusma_araliklari, cumlelere_bol)
from .kayit import _PENCERESIZ, arac

SIYAH = (22, 22, 26)
SARI = (255, 212, 40)
BILDIR = None     # uygulama atar: kısa bilgi mesajı (ör. "Blender indiriliyor") Telegram'a gider


# ---------------- karakter ----------------

def _kayan_ort(x, k: int):
    from .hikaye import kayan_ort
    return kayan_ort(x, k)


def _kalin_cizgi(d, p0, p1, w, renk=SIYAH):
    d.line([p0, p1], fill=renk, width=int(w))
    for p in (p0, p1):
        d.ellipse((p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2), fill=renk)


def _kas(d, cx, cy, uz, kal, aci, ters):
    """Kaş: kalın yuvarlak uçlu çizgi. aci>0: iç uç aşağıda (kızgın)."""
    a = math.radians(aci) * (-1 if ters else 1)
    dx, dy = math.cos(a) * uz / 2, math.sin(a) * uz / 2
    _kalin_cizgi(d, (cx - dx, cy - dy), (cx + dx, cy + dy), kal)


ISTEK_ROZET = {"tr": "YORUMLARDAN GELEN İSTEK", "en": "REQUESTED IN THE COMMENTS"}
def istek_rozeti(img: np.ndarray, t: float, dil: str, sinema: bool, bas: float = 0.35) -> np.ndarray:
    """İlk saniyelerde üstte küçük "yorumlardan gelen istek" rozeti: izleyici fikrinin görüldüğünü bilsin, yorum yazsın."""
    if not bas < t < bas + 2.55:
        return img
    import cv2
    gor = min(1.0, (t - bas) / 0.2, (bas + 2.55 - t) / 0.3)
    kat = img.copy()
    yr = 250 if sinema else 215
    cv2.rectangle(kat, (W // 2 - 340, yr - 44), (W // 2 + 340, yr + 44), (40, 30, 30), -1, cv2.LINE_AA)
    cv2.rectangle(kat, (W // 2 - 340, yr - 44), (W // 2 + 340, yr + 44), (60, 200, 255), 5, cv2.LINE_AA)
    _pil_yaz(kat, [(ISTEK_ROZET.get(dil, ISTEK_ROZET["en"]), (255, 225, 90))], yr, 52, 5, 640)
    return cv2.addWeighted(kat, 0.92 * gor, img, 1 - 0.92 * gor, 0)


BOLUM_ROZET = {"tr": ("BÖLÜM {n}", "SON BÖLÜM"), "en": ("PART {n}", "FINAL PART")}
BOLUM_ROZET_SURE = (0.15, 2.7)


@lru_cache(maxsize=16)
def _bolum_resmi(metin: str, son: bool) -> np.ndarray:
    """Küçük yuvarlak hap: koyu zemin, renkli çerçeve; dizinin kaçıncı bölümü olduğunu söyler."""
    from PIL import Image, ImageDraw
    f = _ince_font(44, True)
    bos = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    gw = int(bos.textlength(metin, font=f))
    w, h = gw + 90, 78
    im = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    vurgu = (255, 80, 70) if son else (255, 205, 60)
    d.rounded_rectangle((4, 4, w + 4, h + 4), radius=h // 2, fill=(18, 18, 24, 225), outline=vurgu + (255,), width=4)
    d.ellipse((32, h // 2 - 3, 46, h // 2 + 11), fill=vurgu + (255,))
    d.text((60, h // 2 + 4), metin, font=f, fill=(255, 255, 255, 255), anchor="lm")
    return _bgra(im)


def bolum_metni(bolum_no, son: bool, dil: str) -> str:
    """"BÖLÜM 3" ya da final bölümünde "SON BÖLÜM"."""
    kal = BOLUM_ROZET.get(dil, BOLUM_ROZET["en"])
    return kal[1] if son else kal[0].format(n=int(bolum_no))


def bolum_rozeti(img: np.ndarray, t: float, metin: str, son: bool, y: int = 150) -> np.ndarray:
    """Açılışta üstte küçük "BÖLÜM N" hapı: diziye ortadan gelen izleyici baştan izlemek için profile gitsin."""
    b0, b1 = BOLUM_ROZET_SURE
    if not metin or not b0 < t < b1:
        return img
    u = min(1.0, (t - b0) / 0.2, (b1 - t) / 0.3)
    kat = img.copy()
    rz = _bolum_resmi(metin, son)
    _yapistir(kat, rz, W // 2, y - int(18 * (1 - min(1.0, (t - b0) / 0.2))), min(1.0, (W - 40) / max(1, rz.shape[1])))
    if u >= 1:
        return kat
    import cv2
    return cv2.addWeighted(kat, u, img, 1 - u, 0)


KANCA_YAZI = True     # ilk saniyelerde üstte merak cümlesi (paylaşım kancası): kaydırmayı durdursun


def kanca_yazisi(img: np.ndarray, t: float, metin: str, dil: str) -> np.ndarray:
    """Videonun ilk ~2.7 sn'sinde üstte büyük, kenarlı merak cümlesi (en fazla 3 satır); hafif büyüyerek gelir."""
    if not metin or not KANCA_YAZI or t >= 2.7:
        return img
    import cv2
    from .hikaye import _secenek_satirlari, buyuk
    gor = min(1.0, (2.7 - t) / 0.3)
    pop = min(1.0, t / 0.18)
    kat = img.copy()
    yazi = buyuk(metin) if dil == "tr" else metin.upper()
    satirlar, boy, ara = _secenek_satirlari(yazi, 24), 62, 76
    if len(satirlar) > 3:                      # uzun cümle: kesmek yerine küçült (yarım cümle merak değil, kafa karıştırır)
        satirlar, boy, ara = _secenek_satirlari(yazi, 30), 50, 62
    if len(satirlar) > 4:
        return img
    for k, satir in enumerate(satirlar):       # saçın/alnın hizasında: yakın çekimde yüzü kapatmasın
        _pil_yaz(kat, [(satir, (255, 235, 70))], 300 + k * ara, int(boy + 8 * (1 - pop)), 8, 1000)
    return cv2.addWeighted(kat, gor, img, 1 - gor, 0) if gor < 1 else kat


@lru_cache(maxsize=8)
def _ince_font(boy: int, kalin: bool = False):
    """Telefon bildirimi yazısı: sade (Arial/Segoe/DejaVu), Arial Black değil."""
    from PIL import ImageFont
    adlar = (("arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if kalin else
             ("arial.ttf", "C:/Windows/Fonts/arial.ttf", "segoeui.ttf", "DejaVuSans.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    for ad in adlar:
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            continue
    from .hikaye import _font
    return _font(boy)


def _satirla(d, metin: str, font, genis: int, en_cok: int) -> list:
    satir, out = "", []
    for k in metin.split():
        dene = (satir + " " + k).strip()
        if d.textlength(dene, font=font) <= genis or not satir:
            satir = dene
        else:
            out.append(satir)
            satir = k
    if satir:
        out.append(satir)
    if len(out) > en_cok:
        out = out[:en_cok]
        while out[-1] and d.textlength(out[-1] + "…", font=font) > genis:
            out[-1] = out[-1][:-1]
        out[-1] = out[-1].rstrip() + "…"
    return out


@lru_cache(maxsize=16)
def _bildirim_resmi(kimden: str, metin: str, simdi: str) -> np.ndarray:
    """Telefon kilit ekranı bildirimi (BGRA): yuvarlak köşeli buzlu kutu, yeşil mesaj simgesi, gönderen, mesaj."""
    from PIL import Image, ImageDraw, ImageFilter
    gw, pad = 980, 36
    fk, fm, fs = _ince_font(47, True), _ince_font(46), _ince_font(33)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    satirlar = _satirla(d0, metin, fm, gw - 2 * pad - 130, 3)
    gh = 128 + 56 * len(satirlar) + 26
    kat = Image.new("RGBA", (gw + 60, gh + 60), (0, 0, 0, 0))
    golge = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).rounded_rectangle((30, 40, 30 + gw, 40 + gh), 46, fill=(0, 0, 0, 110))
    kat.alpha_composite(golge.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(kat)
    x0, y0 = 30, 30
    d.rounded_rectangle((x0, y0, x0 + gw, y0 + gh), 46, fill=(246, 246, 250, 238))
    ix, iy = x0 + pad, y0 + 36                                  # mesaj uygulaması simgesi
    d.rounded_rectangle((ix, iy, ix + 92, iy + 92), 24, fill=(52, 199, 89, 255))
    d.ellipse((ix + 18, iy + 22, ix + 74, iy + 64), fill=(255, 255, 255, 255))
    d.polygon([(ix + 28, iy + 56), (ix + 22, iy + 74), (ix + 44, iy + 62)], fill=(255, 255, 255, 255))
    tx = ix + 92 + 28
    d.text((tx, y0 + 34), kimden, font=fk, fill=(20, 20, 24, 255))
    sw = d.textlength(simdi, font=fs)
    d.text((x0 + gw - pad - sw, y0 + 42), simdi, font=fs, fill=(130, 130, 138, 255))
    for k, st in enumerate(satirlar):
        d.text((tx, y0 + 34 + 62 + k * 56), st, font=fm, fill=(45, 45, 50, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


@lru_cache(maxsize=16)
def _arama_resmi(kimden: str, alt: str) -> np.ndarray:
    """Gelen arama ekranı (BGRA): koyu buzlu kutu, baş harfli yuvarlak avatar, arayanın adı, "Gelen arama",
    sağda kırmızı (reddet) ve yeşil (aç) yuvarlak tuşlar."""
    from PIL import Image, ImageDraw, ImageFilter
    gw, gh = 980, 210
    fk, fs, fb = _ince_font(56, True), _ince_font(36), _ince_font(62, True)
    kat = Image.new("RGBA", (gw + 60, gh + 60), (0, 0, 0, 0))
    golge = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).rounded_rectangle((30, 40, 30 + gw, 40 + gh), 54, fill=(0, 0, 0, 120))
    kat.alpha_composite(golge.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(kat)
    x0, y0 = 30, 30
    d.rounded_rectangle((x0, y0, x0 + gw, y0 + gh), 54, fill=(28, 28, 34, 240))
    ax, ay, r = x0 + 40, y0 + 45, 60                              # avatar: baş harf
    d.ellipse((ax, ay, ax + 2 * r, ay + 2 * r), fill=(120, 126, 140, 255))
    bh = (kimden.strip()[:1] or "?").upper()
    bw_ = d.textlength(bh, font=fb)
    d.text((ax + r - bw_ / 2, ay + r - 38), bh, font=fb, fill=(255, 255, 255, 255))
    tx = ax + 2 * r + 30
    ad = kimden
    while d.textlength(ad, font=fk) > gw - (tx - x0) - 300 and len(ad) > 3:
        ad = ad[:-2] + "…"
    d.text((tx, y0 + 50), ad, font=fk, fill=(255, 255, 255, 255))
    d.text((tx, y0 + 122), alt, font=fs, fill=(170, 172, 182, 255))
    for k, renk in enumerate(((235, 64, 52), (52, 199, 89))):      # reddet / aç
        cx, cy = x0 + gw - 220 + k * 130, y0 + gh / 2
        d.ellipse((cx - 50, cy - 50, cx + 50, cy + 50), fill=(*renk, 255))
        ahize = [(cx - 26, cy + 4), (cx - 18, cy - 8), (cx, cy - 12), (cx + 18, cy - 8), (cx + 26, cy + 4),
                 (cx + 16, cy + 8), (cx + 10, cy), (cx - 10, cy), (cx - 16, cy + 8)]
        if k == 0:                                                 # reddet: ahize yatık
            ahize = [(x, cy + (y - cy) * 0.9 + 4) for x, y in ahize]
        d.polygon(ahize, fill=(255, 255, 255, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


@lru_cache(maxsize=32)
def _isim_resmi(ad: str, rol: str, renk: tuple) -> np.ndarray:
    """Karakter isim etiketi (BGRA): koyu yarı saydam kutu, solda karakterin renginde şerit, büyük isim, altında rol."""
    from PIL import Image, ImageDraw, ImageFilter
    fa, fr = _ince_font(60, True), _ince_font(38)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    gw = int(max(d0.textlength(ad, font=fa), d0.textlength(rol, font=fr) if rol else 0) + 92)
    gh = 96 + (50 if rol else 0)
    kat = Image.new("RGBA", (gw + 40, gh + 40), (0, 0, 0, 0))
    golge = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).rounded_rectangle((20, 26, 20 + gw, 26 + gh), 22, fill=(0, 0, 0, 120))
    kat.alpha_composite(golge.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(kat)
    d.rounded_rectangle((20, 20, 20 + gw, 20 + gh), 22, fill=(18, 18, 24, 215))
    r_, g_, b_ = (int(x) for x in renk)
    if r_ + g_ + b_ < 150:                                   # çok koyu kıyafet: şerit görünsün diye açılır
        r_, g_, b_ = (min(255, x + 110) for x in (r_, g_, b_))
    d.rounded_rectangle((20, 20, 34, 20 + gh), 7, fill=(r_, g_, b_, 255))
    d.text((58, 28), ad, font=fa, fill=(255, 255, 255, 255))
    if rol:
        d.text((60, 28 + 76), rol, font=fr, fill=(205, 205, 215, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


ISIM_SURE = 2.5     # isim etiketi ekranda kaç saniye


def isim_etiketi(img: np.ndarray, u: float, ad: str, rol: str, renk, y: int, sag: bool = False) -> np.ndarray:
    """Karakter ilk kez görününce yandan kayarak gelen isim etiketi; biraz kalır, geldiği yana kayıp gider.
    İki kişi aynı anda tanıtılırsa ikincisi sağdan gelir (sahnede de sağda durur)."""
    if not ad or u < 0 or u > ISIM_SURE:
        return img
    spr = _isim_resmi(ad, rol or "", tuple(renk))
    olc = min(1.0, (W - 60) / max(1, spr.shape[1]))           # uzun ad/rol ekrandan taşmasın
    w = spr.shape[1] * olc
    gel = 1 - (1 - min(1.0, u / 0.28)) ** 3
    git = min(1.0, max(0.0, (ISIM_SURE - u) / 0.25))
    k = min(gel, git)
    x = 30 + w / 2 - (1 - k) * (w + 60)
    if sag:
        x = W - x
    _yapistir(img, spr, x, y, olc)
    return img


KAPAK_SN = 1.2     # Instagram kapağı: açılış yazısının tam göründüğü an (profil ızgarasında merak cümlesi görünür)


def kapak_karesi_yaz(cikti, sure: float, an: float = KAPAK_SN) -> None:
    """Videonun klasörüne kapak.json yazar: paylaşırken Instagram'a kapak karesi olarak bu an verilir.
    Klasörde zaten kapak.json varsa (başka bir şey seçmiş) dokunmaz."""
    try:
        yol = Path(cikti).parent / "kapak.json"
        if yol.exists() or sure < an + 0.5:
            return
        yol.write_text(json.dumps({"ms": int(round(an * 1000))}), encoding="utf-8")
    except OSError:
        pass


def isim_plani(sahneler: list, sahne_bas: list, tarifler: dict, dil: str, kopru, en_cok: int = 3) -> list:
    """Her karakter bölümde ilk göründüğü sahnede bir kez tanıtılır: [(başlangıç_sn, ad, rol, renk, sıra)].
    Kanca/geri sarma sırasında ve açılış yazısı ekrandayken etiket çıkmaz; sığmazsa sonraki sahnesine kalır."""
    goruldu, plan = set(), []
    for i, sh in enumerate(sahneler):
        if i + 1 >= len(sahne_bas):
            break
        bas, son_ = sahne_bas[i], sahne_bas[i + 1]
        t0 = bas + 0.5
        if kopru and i == 0:
            continue
        t0 = max(t0, 3.0)
        if sh.get("zaman"):
            t0 = max(t0, bas + 1.8)                          # zaman atlaması yazısı bitsin
        sira = 0
        for ks in sh.get("kisiler") or []:
            kid = ks.get("id")
            t = tarifler.get(kid) or {}
            if kid in goruldu or not t or len(plan) >= en_cok:
                continue
            ts = t0 + sira * 0.35
            if ts + ISIM_SURE > son_ - 0.1:
                continue                                     # sahne kısa: sonraki sahnesinde tanıtılır
            ad = str(t.get("ad_en" if dil != "tr" else "ad_tr") or t.get("ad_tr") or "").strip()
            if not ad:
                continue
            rol = str(t.get("rol_en" if dil != "tr" else "rol_tr") or "").strip()
            goruldu.add(kid)
            plan.append((ts, ad, rol, tuple(t.get("govde") or (70, 90, 140)), sira))
            sira += 1
    return plan


MESAJ_BAS, MESAJ_SURE = 0.55, 3.4    # sahne içinde bildirimin gelişi ve ekranda kalış süresi (sn)


def mesaj_bildirimi(img: np.ndarray, dt: float, kimden: str, metin: str, dil: str, y: int = 440) -> np.ndarray:
    """Sahnenin başında üstten kayarak gelen telefon mesajı bildirimi; biraz kalır, yukarı kayıp gider."""
    u = dt - MESAJ_BAS
    if not metin or u < 0 or u > MESAJ_SURE:
        return img
    spr = _bildirim_resmi(kimden or ("Mesaj" if dil == "tr" else "Message"), metin, "şimdi" if dil == "tr" else "now")
    gel = min(1.0, u / 0.32)
    git = min(1.0, max(0.0, (MESAJ_SURE - u) / 0.3))
    k = min(gel, git)
    yy = y - (1 - k) ** 2 * (y + spr.shape[0])               # üstten kayarak gelir, yukarı kayıp gider
    olc = 1.0 + 0.04 * max(0.0, 1 - abs(u - 0.32) / 0.12) if u < 0.5 else 1.0     # gelince hafif "tık"
    _yapistir(img, spr, W / 2, yy, olc)
    return img


HABER_BAS, HABER_SURE = 0.4, 4.2    # "SON DAKİKA" haber bandının gelişi ve ekranda kalışı (sn)


@lru_cache(maxsize=8)
def _haber_resmi(metin: str, etiket: str) -> np.ndarray:
    """Haber bandı (BGRA): solda kırmızı "SON DAKİKA" etiketi, yanında beyaz bant üstünde kalın siyah manşet."""
    from PIL import Image, ImageDraw, ImageFilter
    fe, fm = _ince_font(42, True), _ince_font(50, True)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    ew = int(d0.textlength(etiket, font=fe)) + 56
    satirlar = _satirla(d0, metin, fm, 1000 - 60, 2)
    gw, gh = 1000, 96 + 60 * (len(satirlar) - 1) + 40
    kat = Image.new("RGBA", (gw + 40, gh + 110), (0, 0, 0, 0))
    golge = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).rectangle((20, 80, 20 + gw, 80 + gh), fill=(0, 0, 0, 120))
    kat.alpha_composite(golge.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(kat)
    x0, y0 = 20, 70
    d.rectangle((x0, y0 - 62, x0 + ew, y0), fill=(214, 28, 36, 255))            # kırmızı etiket
    d.ellipse((x0 + 16, y0 - 40, x0 + 34, y0 - 22), fill=(255, 255, 255, 255))   # "canlı" noktası
    d.text((x0 + 44, y0 - 54), etiket, font=fe, fill=(255, 255, 255, 255))
    d.rectangle((x0, y0, x0 + gw, y0 + gh), fill=(250, 250, 250, 248))
    d.rectangle((x0, y0, x0 + 14, y0 + gh), fill=(214, 28, 36, 255))
    for k, st in enumerate(satirlar):
        d.text((x0 + 40, y0 + 22 + k * 60), st, font=fm, fill=(18, 18, 22, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


def haber_bandi(img: np.ndarray, dt: float, metin: str, dil: str, y: int = 330) -> np.ndarray:
    """Sahnenin başında soldan kayarak gelen "SON DAKİKA" manşeti; bir süre kalır, sağa kayıp gider."""
    u = dt - HABER_BAS
    if not metin or u < 0 or u > HABER_SURE:
        return img
    spr = _haber_resmi(metin, "SON DAKİKA" if dil == "tr" else "BREAKING NEWS")
    gel = min(1.0, u / 0.35)
    git = min(1.0, max(0.0, (HABER_SURE - u) / 0.35))
    w = spr.shape[1]
    x = W / 2 - (1 - gel) ** 2 * (W / 2 + w / 2) + (1 - git) ** 2 * (W / 2 + w / 2)
    _yapistir(img, spr, x, y, 1.0)
    return img


NOT_BAS, NOT_SURE = 0.45, 4.0    # ekranda okunan mektup / not kâğıdının gelişi ve kalışı (sn)


@lru_cache(maxsize=4)
def _el_yazisi(boy: int):
    """Mektup yazısı: Windows'ta el yazısı (Segoe Print / Ink Free), yoksa eğik tırnaklı yazı."""
    from PIL import ImageFont
    for ad in ("segoepr.ttf", "C:/Windows/Fonts/segoepr.ttf", "Inkfree.ttf", "C:/Windows/Fonts/Inkfree.ttf",
               "georgiai.ttf", "C:/Windows/Fonts/georgiai.ttf",
               "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"):
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            continue
    return _ince_font(boy)


@lru_cache(maxsize=8)
def _not_resmi(metin: str) -> np.ndarray:
    """Mektup / not kâğıdı (BGRA): krem kâğıt, mavi çizgiler, kırmızı kenar çizgisi, mürekkep renginde el yazısı."""
    from PIL import Image, ImageDraw, ImageFilter
    fy = _el_yazisi(54)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    gw, pad = 820, 70
    satirlar = _satirla(d0, metin, fy, gw - pad - 50, 5)
    ara = 78
    gh = 90 + ara * len(satirlar) + 60
    kat = Image.new("RGBA", (gw + 60, gh + 60), (0, 0, 0, 0))
    golge = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).rectangle((34, 42, 30 + gw, 40 + gh), fill=(0, 0, 0, 120))
    kat.alpha_composite(golge.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(kat)
    x0, y0 = 30, 30
    d.rectangle((x0, y0, x0 + gw, y0 + gh), fill=(250, 244, 226, 255))
    for k in range(len(satirlar) + 1):                                # mavi satır çizgileri
        yy = y0 + 80 + ara * k + 8
        d.line((x0 + 18, yy, x0 + gw - 18, yy), fill=(170, 195, 225, 255), width=3)
    d.line((x0 + pad - 14, y0, x0 + pad - 14, y0 + gh), fill=(225, 120, 120, 255), width=4)   # kenar çizgisi
    for k, st in enumerate(satirlar):
        d.text((x0 + pad, y0 + 80 + ara * k - 62), st, font=fy, fill=(28, 45, 110, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


def not_kagidi(img: np.ndarray, dt: float, metin: str, y: int = 420) -> np.ndarray:
    """Sahnenin başında aşağıdan hafif dönerek gelen, okunan mektup / not; biraz kalır, aşağı inip gider."""
    u = dt - NOT_BAS
    if not metin or u < 0 or u > NOT_SURE:
        return img
    spr = _not_resmi(metin)
    gel = _yumusak_k(min(1.0, u / 0.45))
    git = _yumusak_k(min(1.0, max(0.0, (NOT_SURE - u) / 0.35)))
    aci = -2.5 + 6.0 * (1 - gel)
    yy = y + (1 - gel) * (H - y) + (1 - git) * (H - y)
    _yapistir(img, spr, W / 2, yy, 1.0, aci)
    return img


def _yumusak_k(u: float) -> float:
    return u * u * (3 - 2 * u)


FOTO_BAS, FOTO_SURE = 0.5, 3.8    # ekranda gösterilen eski fotoğrafın gelişi ve kalışı (sn)
_FOTO_KARE: dict = {}             # sahne başına donmuş fotoğraf karesi (bir kez alınır)


def _foto_resmi(kare: np.ndarray, yazi: str) -> np.ndarray:
    """Eski polaroid (BGRA): sahnenin donmuş karesi sepya, solgun, köşeleri kararmış; altta el yazısı not."""
    import cv2
    from PIL import Image, ImageDraw, ImageFilter
    fw, fh = 620, 620
    h, w = kare.shape[:2]
    kx = min(w, int(h * fw / fh))
    x0 = (w - kx) // 2
    ky = min(h, int(kx * fh / fw))
    y0 = max(0, min(h - ky, int(h * 0.42 - ky / 2)))                 # yüzlerin hizası ortada kalsın
    kes = kare[y0:y0 + ky, x0:x0 + kx]
    kes = cv2.resize(kes, (fw, fh), interpolation=cv2.INTER_AREA).astype(np.float32)
    gri = kes.mean(axis=2, keepdims=True)
    sep = np.concatenate([gri * 0.72 + 20, gri * 0.92 + 22, gri * 1.08 + 28], axis=2)      # BGR sepya
    yy, xx = np.mgrid[0:fh, 0:fw].astype(np.float32)
    vin = 1 - 0.55 * (((xx - fw / 2) / (fw / 2)) ** 2 + ((yy - fh / 2) / (fh / 2)) ** 2) / 2
    sep = np.clip(sep * vin[..., None] * 0.95 + 18, 0, 255).astype(np.uint8)
    sep = cv2.GaussianBlur(sep, (0, 0), 1.1)
    pad, alt = 34, 150
    kat = Image.new("RGBA", (fw + 2 * pad + 60, fh + pad + alt + 60), (0, 0, 0, 0))
    golge = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).rectangle((36, 44, 30 + fw + 2 * pad, 40 + fh + pad + alt), fill=(0, 0, 0, 130))
    kat.alpha_composite(golge.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(kat)
    d.rectangle((30, 30, 30 + fw + 2 * pad, 30 + fh + pad + alt), fill=(240, 234, 218, 255))
    kat.paste(Image.fromarray(sep[:, :, ::-1]).convert("RGBA"), (30 + pad, 30 + pad))
    if yazi:
        fy = _el_yazisi(56)
        tw = d.textlength(yazi, font=fy)
        while tw > fw and fy.size > 30:
            fy = _el_yazisi(fy.size - 4)
            tw = d.textlength(yazi, font=fy)
        d.text((30 + pad + (fw - tw) / 2, 30 + pad + fh + 34), yazi, font=fy, fill=(40, 50, 105, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


def foto_goster(img: np.ndarray, dt: float, yazi: str, anahtar, y: int = 760) -> np.ndarray:
    """Sahnenin başında yandan dönerek gelen eski fotoğraf (o anın donmuş, sepya karesi); biraz kalır, gider."""
    u = dt - FOTO_BAS
    if u < 0 or u > FOTO_SURE:
        return img
    if anahtar not in _FOTO_KARE:
        if len(_FOTO_KARE) > 6:                        # bot gün boyu çalışır: eski videoların karelerini tutma
            _FOTO_KARE.clear()
        _FOTO_KARE[anahtar] = _foto_resmi(img.copy(), yazi)
    spr = _FOTO_KARE[anahtar]
    gel = _yumusak_k(min(1.0, u / 0.45))
    git = _yumusak_k(min(1.0, max(0.0, (FOTO_SURE - u) / 0.35)))
    aci = 4.0 + 18.0 * (1 - gel) - 14.0 * (1 - git)
    x = W / 2 + (1 - gel) * (W * 0.9) - (1 - git) * (W * 0.9)
    _yapistir(img, spr, x, y, 0.8, aci)
    return img


BAYILMA_AN = 1.2   # blender_sahne.BAYILMA_AN ile aynı: bayılanın yere düştüğü an
TOKAT_AN = 1.4     # blender_sahne.TOKAT_AN ile aynı: tokadın yüze değdiği an
SELFIE_AN = 1.3    # blender_sahne.SELFIE_AN ile aynı: selfie flaşının patladığı an
KALP_KIRIK_AN = 1.15   # blender_sahne.KALP_KIRIK_AN ile aynı: kalbin kırıldığı an
FIKIR_AN = 0.7     # blender_sahne.FIKIR_AN ile aynı: fikir ampulünün yandığı an
SIMSEK_CAKMA = ((0.05, 0.13, 0.62), (0.22, 0.48, 0.48))   # gök gürültüsünde iki şimşek çakması: (baş, son, güç)


def tokat_sarsinti(img: np.ndarray, dt: float) -> np.ndarray:
    """Tokat anında ekran kısa, sönümlü bir sarsıntıyla titrer (darbe hissi)."""
    w = dt - TOKAT_AN
    if w < 0 or w > 0.3:
        return img
    gen = 14 * math.exp(-w * 14)
    dx = int(round(gen * math.sin(w * 90)))
    dy = int(round(gen * 0.5 * math.cos(w * 70)))
    if dx == 0 and dy == 0:
        return img
    return np.roll(np.roll(img, dx, axis=1), dy, axis=0)


def simsek(img: np.ndarray, dt: float) -> np.ndarray:
    """Gök gürültüsü efektiyle aynı anda ekran iki kez soğuk mavi-beyaz parlar (şimşek ışığı)."""
    for bas, son, guc in SIMSEK_CAKMA:
        if bas <= dt <= son:
            u = (dt - bas) / (son - bas)
            a = guc * (1 - u) ** 1.6 * min(1.0, u / 0.12 + 0.35)
            parlak = img.astype(np.float32) * (1 + 1.3 * a) + np.array((255, 225, 200), np.float32) * a * 0.5
            return np.clip(parlak, 0, 255).astype(np.uint8)
    return img


KONFETI_BAS, KONFETI_SURE = 0.45, 3.4    # kutlamada yukarıdan yağan konfetinin başlangıcı ve süresi (sn)
KONFETI_RENK = ((60, 70, 235), (40, 200, 255), (90, 210, 90), (235, 150, 60), (200, 90, 230), (255, 255, 255))   # BGR


def konfeti(img: np.ndarray, dt: float, tohum: int = 0, adet: int = 110) -> np.ndarray:
    """Kutlama sahnesinde yukarıdan sallanarak düşen, dönerken parlayıp kararan renkli kâğıt parçaları."""
    import cv2
    u = dt - KONFETI_BAS
    if u < 0 or u > KONFETI_SURE:
        return img
    r = np.random.default_rng(1000 + tohum)
    x0 = r.uniform(-40, W + 40, adet)
    y0 = r.uniform(-H * 0.55, -30, adet)
    vy = r.uniform(360, 640, adet)
    gen, fr, faz = r.uniform(15, 55, adet), r.uniform(0.8, 1.8, adet), r.uniform(0, 6.3, adet)
    dw, dh = r.uniform(20, 34, adet), r.uniform(10, 16, adet)
    don, takla = r.uniform(-4, 4, adet), r.uniform(5, 11, adet)
    renk = r.integers(0, len(KONFETI_RENK), adet)
    sol = min(1.0, max(0.0, (KONFETI_SURE - u) / 0.6))
    kat = img.copy() if sol < 1 else img
    for i in range(adet):
        y = y0[i] + vy[i] * u
        if y < -30 or y > H + 30:
            continue
        x = x0[i] + gen[i] * math.sin(2 * math.pi * fr[i] * u + faz[i])
        a = don[i] * u + faz[i]
        c = math.cos(takla[i] * u + faz[i])          # kâğıt takla atar: boyu daralıp genişler
        hw, hh = dw[i] / 2, max(1.5, dh[i] / 2 * abs(c))
        ca, sa = math.cos(a), math.sin(a)
        pts = np.array([[x + ca * px - sa * py, y + sa * px + ca * py]
                        for px, py in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))], np.int32)
        b, g, rr = KONFETI_RENK[renk[i]]
        k = 0.65 + 0.35 * abs(c)                      # yan dönünce gölgede kalır
        cv2.fillConvexPoly(kat, pts, (int(b * k), int(g * k), int(rr * k)), lineType=cv2.LINE_AA)
    if sol < 1:
        return cv2.addWeighted(kat, sol, img, 1 - sol, 0)
    return kat


ARAMA_BAS, ARAMA_SURE = 0.5, 3.0    # gelen arama ekranının gelişi ve ekranda kalış süresi (sn)


def arama_bildirimi(img: np.ndarray, dt: float, kimden: str, dil: str, y: int = 440) -> np.ndarray:
    """Sahnenin başında üstten kayarak gelen arama ekranı; çalarken kısa titreşimlerle sallanır, sonra gider."""
    u = dt - ARAMA_BAS
    if not kimden or u < 0 or u > ARAMA_SURE:
        return img
    spr = _arama_resmi(kimden, "Gelen arama..." if dil == "tr" else "Incoming call...")
    gel = min(1.0, u / 0.32)
    git = min(1.0, max(0.0, (ARAMA_SURE - u) / 0.3))
    k = min(gel, git)
    yy = y - (1 - k) ** 2 * (y + spr.shape[0])
    titre = 7.0 * math.sin(u * 70.0) if (u % 1.2) < 0.8 and 0.35 < u < ARAMA_SURE - 0.3 else 0.0   # zil çalarken titrer
    _yapistir(img, spr, W / 2 + titre, yy, 1.0)
    return img


@lru_cache(maxsize=16)
def _bulut_resmi(metin: str) -> np.ndarray:
    """İç ses (düşünce) bulutu (BGRA): kabarık beyaz bulut, altında karaktere inen küçük yuvarlaklar."""
    from PIL import Image, ImageDraw, ImageFilter
    f = _ince_font(48, True)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    satirlar = _satirla(d0, metin, f, 700, 3)
    tw = max(d0.textlength(st, font=f) for st in satirlar)
    bw, bh = int(tw + 150), 70 + 62 * len(satirlar) + 40
    gw, gh = bw + 80, bh + 170
    kat = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    sekil = Image.new("L", (gw, gh), 0)
    d = ImageDraw.Draw(sekil)
    x0, y0 = 40, 30
    d.rounded_rectangle((x0 + 30, y0 + 30, x0 + bw - 30, y0 + bh - 30), 60, fill=255)
    rnd = np.random.default_rng(len(metin))
    n = max(5, int(bw / 120))
    for k in range(n + 1):                                   # üst ve alt kenarda kabarıklar
        cx = x0 + 40 + (bw - 80) * k / n
        for cy, r in ((y0 + 42, 48 + rnd.integers(0, 14)), (y0 + bh - 42, 44 + rnd.integers(0, 12))):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    for cy in (y0 + bh * 0.38, y0 + bh * 0.66):               # yanlarda
        for cx in (x0 + 38, x0 + bw - 38):
            d.ellipse((cx - 46, cy - 46, cx + 46, cy + 46), fill=255)
    for k, r in enumerate((30, 20, 12)):                     # karaktere inen düşünce yuvarlakları
        cx, cy = x0 + bw * 0.36 - k * 34, y0 + bh + 26 + k * 44
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    golge = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    golge.putalpha(sekil.filter(ImageFilter.GaussianBlur(12)).point(lambda v: v * 0.45))
    kat.alpha_composite(golge, (0, 10))
    beyaz = Image.new("RGBA", (gw, gh), (252, 252, 255, 255))
    beyaz.putalpha(sekil)
    kat.alpha_composite(beyaz)
    d = ImageDraw.Draw(kat)
    for k, st in enumerate(satirlar):
        w = d.textlength(st, font=f)
        d.text((x0 + bw / 2 - w / 2, y0 + 58 + k * 62), st, font=f, fill=(55, 55, 70, 255))
    a = np.array(kat)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


IC_SES_BAS, IC_SES_SURE = 0.4, 3.0


def ic_ses_bulutu(img: np.ndarray, dt: float, metin: str, y: int = 470) -> np.ndarray:
    """Karakterin içinden geçen (sesli söylenmeyen) düşünce: bulut "pop" ile açılır, hafif süzülür, söner."""
    import cv2
    u = dt - IC_SES_BAS
    if not metin or u < 0 or u > IC_SES_SURE:
        return img
    spr = _bulut_resmi(metin)
    pop = min(1.0, u / 0.22)
    olc = (0.55 + 0.45 * pop) * (1 + 0.06 * math.sin(min(1.0, u / 0.22) * math.pi))
    gor = min(1.0, (IC_SES_SURE - u) / 0.3)
    kat = img.copy()
    _yapistir(kat, spr, W / 2, y + 6 * math.sin(u * 2.4), olc)
    return cv2.addWeighted(kat, gor, img, 1 - gor, 0) if gor < 1 else kat


def zaman_atlama(img: np.ndarray, dt: float, metin: str) -> np.ndarray:
    """Zaman atlaması ("1 HAFTA SONRA"): sahne başında ekran kısa kararır, ortada büyük yazı belirir,
    sonra yukarı süzülüp söner (toplam ~1.7 sn)."""
    if not metin or dt > 1.7:
        return img
    import cv2
    kar = 0.62 * min(1.0, dt / 0.08) * min(1.0, max(0.0, (0.95 - dt) / 0.35))
    out = cv2.addWeighted(img, 1 - kar, np.zeros_like(img), kar, 0) if kar > 0 else img.copy()
    pop = min(1.0, dt / 0.16)
    kalk = max(0.0, (dt - 0.85) / 0.85)                       # 0.85 sn'den sonra yukarı süzülür
    y = int(H * 0.42 - 420 * kalk ** 1.6)
    kat = out.copy()
    _pil_yaz(kat, [(metin, (255, 255, 255))], y, int(106 * (0.8 + 0.2 * pop) - 30 * kalk), 10, 980)
    gor = min(pop, 1.0 - kalk)
    return cv2.addWeighted(kat, gor, out, 1 - gor, 0) if gor < 1 else kat


@lru_cache(maxsize=4)
def _gren(i: int) -> np.ndarray:
    """Eski film greni (birkaç hazır desen sırayla döner): int16, ±."""
    return np.random.default_rng(100 + i).normal(0, 9, (H, W, 1)).astype(np.int16)


def gecmis_filtre(img: np.ndarray, f: int) -> np.ndarray:
    """Geçmiş sahnesi (flashback): sıcak sepya, solgun renk, film greni, koyu kenar, ara ara ince çizik ve titreme."""
    g = img.astype(np.float32).mean(axis=2, keepdims=True)
    sepya = np.concatenate([g * 0.72 + 8, g * 0.9 + 14, g * 1.04 + 24], axis=2)      # BGR: sıcak kahve tonu
    out = img.astype(np.float32) * 0.22 + sepya * 0.78
    out *= _vinyet() ** 1.6 * (0.97 + 0.03 * math.sin(f * 1.7))                   # kenarlar koyu, hafif ışık titremesi
    out = out.astype(np.int16) + _gren(f % 4)
    rnd = np.random.default_rng(f // 3)
    for _ in range(int(rnd.integers(0, 3))):                                     # dikey film çizikleri
        x = int(rnd.integers(40, W - 40))
        out[:, x:x + 2] += 40
    return np.clip(out, 0, 255).astype(np.uint8)


def gecmis_yazi(img: np.ndarray, dt: float, metin: str, y: int = 230) -> np.ndarray:
    """Geçmiş sahnesinin başında üstte "10 YIL ÖNCE" yazısı: harf harf yazılır, 2.6 sn sonra söner."""
    if not metin or dt > 2.9:
        return img
    import cv2
    n = max(1, min(len(metin), int(len(metin) * dt / 0.6) + 1))
    gor = min(1.0, (2.9 - dt) / 0.3, dt / 0.08 if dt < 0.08 else 1.0)
    kat = img.copy()
    _pil_yaz(kat, [(metin[:n], (205, 235, 255))], y, 62, 7, 900)
    return cv2.addWeighted(kat, gor, img, 1 - gor, 0) if gor < 1 else kat


SECIM_ROZET = {"tr": "ÇOĞUNLUK {h} DEDİ", "en": "MOST OF YOU CHOSE {h}"}


def secim_rozeti(img: np.ndarray, t: float, bas: float, secilen: dict, dil: str, sinema: bool) -> np.ndarray:
    """Hikaye başlarken (kancadan sonra) üstte "çoğunluk B dedi: <seçenek>": izleyici oyunun işe yaradığını görsün."""
    if not secilen or not bas < t < bas + 2.8:
        return img
    import cv2
    from .hikaye import buyuk
    gor = min(1.0, (t - bas) / 0.2, (bas + 2.8 - t) / 0.3)
    kat = img.copy()
    yr = 260 if sinema else 225
    renk = (255, 175, 30) if secilen.get("harf") == "A" else (160, 80, 220)      # BGR: kartla aynı (A mavi, B pembe)
    cv2.rectangle(kat, (W // 2 - 380, yr - 70), (W // 2 + 380, yr + 78), (30, 25, 25), -1, cv2.LINE_AA)
    cv2.rectangle(kat, (W // 2 - 380, yr - 70), (W // 2 + 380, yr + 78), renk, 6, cv2.LINE_AA)
    _pil_yaz(kat, [(SECIM_ROZET.get(dil, SECIM_ROZET["en"]).format(h=secilen.get("harf", "")), (255, 225, 90))],
             yr - 28, 46, 5, 700)
    metin = str(secilen.get(dil) or secilen.get("en") or secilen.get("tr") or "")
    _pil_yaz(kat, [(buyuk(metin) if dil == "tr" else metin.upper(), (255, 255, 255))], yr + 34, 44, 5, 700)
    return cv2.addWeighted(kat, 0.93 * gor, img, 1 - 0.93 * gor, 0)


# 2B çizimde olmayan ifadeler en yakın ifadeyle çizilir
IFADE_2D = {"aglama": "uzgun", "utangac": "mutlu", "kahkaha": "mutlu", "uyku": "normal", "asik": "mutlu"}


@lru_cache(maxsize=256)
def karakter_sprite(tarif_json: str, ifade: str, agiz: str, goz_kapali: bool) -> np.ndarray:
    """Karakterin BGRA resmi (900x1300). Kafa merkezi (450, 430), yarıçap 360."""
    import json
    from PIL import Image, ImageDraw, ImageFilter
    k = json.loads(tarif_json)
    S, R, cx, cy = 3, 360, 450, 430            # 3 kat büyük çizip küçült: pürüzsüz kenarlar
    im = Image.new("RGBA", (900 * S, 1300 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = lambda v: v * S                         # noqa: E731
    govde = tuple(k.get("govde", [40, 40, 48]))
    acik = tuple(min(255, int(c * 1.35 + 18)) for c in govde)
    # ---- gövde ----
    omuz_y = cy + R * 0.82
    d.rounded_rectangle((s(cx - 300), s(omuz_y), s(cx + 300), s(1300 + 200)), radius=s(150), fill=govde + (255,))
    yaka = k.get("yaka", "takim")
    if yaka == "takim":
        d.polygon([(s(cx - 105), s(omuz_y - 10)), (s(cx + 105), s(omuz_y - 10)), (s(cx), s(omuz_y + 250))], fill=(245, 245, 245, 255))
        kr = tuple(k.get("kravat", [200, 30, 40]))
        d.polygon([(s(cx - 26), s(omuz_y + 5)), (s(cx + 26), s(omuz_y + 5)), (s(cx + 14), s(omuz_y + 40)),
                   (s(cx - 14), s(omuz_y + 40))], fill=kr + (255,))
        d.polygon([(s(cx - 14), s(omuz_y + 40)), (s(cx + 14), s(omuz_y + 40)), (s(cx + 30), s(omuz_y + 215)),
                   (s(cx), s(omuz_y + 260)), (s(cx - 30), s(omuz_y + 215))], fill=kr + (255,))
        for sg in (-1, 1):   # yakalar
            d.polygon([(s(cx + sg * 105), s(omuz_y - 10)), (s(cx + sg * 165), s(omuz_y + 40)),
                       (s(cx + sg * 40), s(omuz_y + 290)), (s(cx + sg * 8), s(omuz_y + 255))],
                      fill=tuple(max(0, int(c * 0.75)) for c in govde) + (255,))
    elif yaka == "kapusonlu":
        d.ellipse((s(cx - 230), s(omuz_y - 70), s(cx + 230), s(omuz_y + 110)), fill=acik + (255,))
        d.ellipse((s(cx - 160), s(omuz_y - 40), s(cx + 160), s(omuz_y + 60)), fill=govde + (255,))
        for sg in (-1, 1):
            _kalin_cizgi(d, (s(cx + sg * 55), s(omuz_y + 40)), (s(cx + sg * 62), s(omuz_y + 200)), s(14), (235, 235, 235, 255))
        d.rounded_rectangle((s(cx - 150), s(omuz_y + 330), s(cx + 150), s(omuz_y + 460)), radius=s(30),
                            fill=tuple(max(0, int(c * 0.8)) for c in govde) + (255,))
    elif yaka == "palto":
        d.polygon([(s(cx - 120), s(omuz_y - 15)), (s(cx + 120), s(omuz_y - 15)), (s(cx), s(omuz_y + 150))], fill=(200, 190, 170, 255))
        for sg in (-1, 1):
            d.polygon([(s(cx + sg * 120), s(omuz_y - 15)), (s(cx + sg * 200), s(omuz_y + 30)),
                       (s(cx + sg * 20), s(omuz_y + 240))], fill=acik + (255,))
        for j in range(3):
            d.ellipse((s(cx - 16), s(omuz_y + 260 + j * 90), s(cx + 16), s(omuz_y + 292 + j * 90)), fill=SIYAH + (255,))
    # ---- kafa (gölgeli beyaz) ----
    golge = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(golge).ellipse((s(cx - R + 10), s(cy - R + 30), s(cx + R + 10), s(cy + R + 30)), fill=(0, 0, 0, 90))
    im.alpha_composite(golge.filter(ImageFilter.GaussianBlur(s(18))))
    kafa = Image.new("L", (s(2 * R), s(2 * R)), 0)
    ImageDraw.Draw(kafa).ellipse((0, 0, s(2 * R) - 1, s(2 * R) - 1), fill=255)
    yy, xx = np.mgrid[0:s(2 * R), 0:s(2 * R)].astype(np.float32) / s(2 * R)
    ton = 255 - 38 * np.clip(np.hypot(xx - 0.36, yy - 0.3) / 0.85, 0, 1) ** 1.6
    renk = np.dstack([ton, ton, ton * 1.0, np.array(kafa)]).astype(np.uint8)
    im.alpha_composite(Image.fromarray(renk, "RGBA"), (s(cx - R), s(cy - R)))
    d = ImageDraw.Draw(im)
    if k.get("sac") == "beyaz":     # yanlarda kır saç tutamları
        for sg in (-1, 1):
            for j in range(3):
                x0 = cx + sg * (R * 0.93) - 30
                y0 = cy - R * 0.15 + j * 48
                d.ellipse((s(x0), s(y0), s(x0 + 60), s(y0 + 60)), fill=(205, 205, 210, 255))
    # ---- yüz ----
    kal = 40 if k.get("kas") == "kalin" else 32
    ex, ey = R * 0.30, cy - R * 0.02
    by = cy - R * 0.33
    kaslar = {"normal": (0, 0, 0), "kizgin": (16, 16, 6), "ciddi": (9, 9, 0), "uzgun": (-18, -18, 0),
              "saskin": (-6, -6, -40), "sinsi": (10, -14, 0), "dusunceli": (0, -16, -10), "mutlu": (-4, -4, -12)}
    a_sol, a_sag, yukari = kaslar.get(ifade, (0, 0, 0))
    _kas(d, s(cx - ex), s(by + yukari + (0 if a_sol >= 0 else 0)), s(130), s(kal), a_sol, False)
    _kas(d, s(cx + ex), s(by + yukari + (-14 if ifade in ("sinsi", "dusunceli") else 0)), s(130), s(kal), a_sag, True)
    for sg in (-1, 1):
        gx, gy = cx + sg * ex, ey
        if goz_kapali:
            _kalin_cizgi(d, (s(gx - 38), s(gy)), (s(gx + 38), s(gy)), s(16))
        elif ifade == "saskin":
            d.ellipse((s(gx - 64), s(gy - 64), s(gx + 64), s(gy + 64)), outline=SIYAH, width=s(22))
            d.ellipse((s(gx - 15), s(gy - 15), s(gx + 15), s(gy + 15)), fill=SIYAH)
        elif ifade == "mutlu":
            d.arc((s(gx - 42), s(gy - 30), s(gx + 42), s(gy + 40)), 200, 340, fill=SIYAH, width=s(17))
        elif ifade in ("sinsi", "dusunceli", "ciddi"):
            d.ellipse((s(gx - 30), s(gy - 26), s(gx + 30), s(gy + 34)), fill=SIYAH)
            d.rectangle((s(gx - 46), s(gy - 50), s(gx + 46), s(gy + 2)), fill=(250, 250, 250, 255))
            _kalin_cizgi(d, (s(gx - 42), s(gy + 2)), (s(gx + 42), s(gy + 2)), s(13))
        else:
            d.ellipse((s(gx - 28), s(gy - 40), s(gx + 28), s(gy + 40)), fill=SIYAH)
    gz = k.get("gozluk")
    if gz == "gunes":
        for sg in (-1, 1):
            d.rounded_rectangle((s(cx + sg * ex - 78), s(ey - 52), s(cx + sg * ex + 78), s(ey + 52)), radius=s(30), fill=SIYAH)
        _kalin_cizgi(d, (s(cx - ex + 70), s(ey - 20)), (s(cx + ex - 70), s(ey - 20)), s(14))
    elif gz:
        for sg in (-1, 1):
            d.ellipse((s(cx + sg * ex - 70), s(ey - 70), s(cx + sg * ex + 70), s(ey + 70)), outline=SIYAH, width=s(12))
    my = cy + R * 0.43
    if k.get("biyik"):
        for sg in (-1, 1):
            d.chord((s(cx - 110 if sg < 0 else cx - 4), s(my - 95), s(cx + 4 if sg < 0 else cx + 110), s(my - 25)),
                    0, 180, fill=SIYAH)
        my += 10
    # ağız
    if agiz == "acik":
        d.ellipse((s(cx - 34), s(my - 30), s(cx + 34), s(my + 42)), fill=SIYAH)
        d.ellipse((s(cx - 18), s(my + 10), s(cx + 18), s(my + 36)), fill=(200, 70, 80, 255))
    elif agiz == "yarim":
        d.ellipse((s(cx - 40), s(my - 14), s(cx + 40), s(my + 22)), fill=SIYAH)
    elif ifade == "mutlu":
        d.chord((s(cx - 95), s(my - 70), s(cx + 95), s(my + 70)), 0, 180, fill=SIYAH)
        d.rectangle((s(cx - 70), s(my), s(cx + 70), s(my + 16)), fill=(250, 250, 250, 255))
    elif ifade in ("uzgun", "kizgin"):
        d.arc((s(cx - 60), s(my - 5), s(cx + 60), s(my + 60)), 200, 340, fill=SIYAH, width=s(16))
    elif ifade == "sinsi":
        d.arc((s(cx - 20), s(my - 60), s(cx + 90), s(my + 20)), 30, 140, fill=SIYAH, width=s(15))
    elif ifade == "saskin":
        d.ellipse((s(cx - 26), s(my - 22), s(cx + 26), s(my + 34)), fill=SIYAH)
    else:
        _kalin_cizgi(d, (s(cx - 45), s(my)), (s(cx + 45), s(my)), s(15))
    im = im.resize((900, 1300), Image.LANCZOS)
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


# ---------------- arka plan ----------------
YER_ISTEM = {
    "sokak": "empty city street at night, neon signs, wet asphalt reflections, street lamps, shop fronts, no people",
    "ofis": "empty luxury executive office, big window with city skyline at sunset, wooden desk, bookshelves, no people",
    "ev": "empty small humble apartment hallway with an open front door, warm morning light, no people",
    "bar": "empty cozy bar interior, glowing shelves full of colorful bottles, warm lamps, wooden counter, no people",
    "okul": "empty school corridor with lockers, bright daylight, no people",
    "banka": "empty grand bank lobby, marble floor, gold details, no people",
}
YER_STIL = ("stylized 3D animated movie background, Pixar style environment, cinematic warm lighting, rich details, "
            "depth of field, vertical composition, no characters, no text, no watermark")
_YER_ONBELLEK: dict[str, np.ndarray] = {}


def yer_hazirla(yer: str, istem: str = "", klasor: Path = Path("hikaye_gorsel") / "yerler") -> bool:
    """Mekânı yapay zekâyla bir kez üret (insansız), diske kaydet. Olmazsa kodla çizilen yedek kullanılır."""
    from .hikaye import gorsel_al
    hedef = klasor / f"{yer}.jpg"
    if hedef.exists():
        return True
    p = gorsel_al(f"{istem or YER_ISTEM.get(yer, yer.replace('_', ' ') + ', no people')}, {YER_STIL}", hedef,
                  sum(map(ord, yer)) * 7, deneme=4)
    return p is not None


def arka_plan(yer: str, klasor: Path = Path("hikaye_gorsel") / "yerler") -> np.ndarray:
    """Önce yapay zekâ ile üretilmiş mekân resmi (varsa), yoksa kodla çizilen yedek."""
    import cv2
    if yer in _YER_ONBELLEK:
        return _YER_ONBELLEK[yer]
    yol = klasor / f"{yer}.jpg"
    im = cv2.imread(str(yol)) if yol.exists() else None
    if im is not None:
        h, w = im.shape[:2]
        o = max(W / w, H / h)
        im = cv2.resize(im, (int(w * o) + 1, int(h * o) + 1), interpolation=cv2.INTER_CUBIC)
        y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
        im = cv2.GaussianBlur(im[y0:y0 + H, x0:x0 + W], (0, 0), 2.2)              # karakterler öne çıksın
        im = cv2.convertScaleAbs(im, alpha=0.88, beta=0)
    else:
        im = _kod_arka_plan(yer)
    _YER_ONBELLEK[yer] = im
    return im


@lru_cache(maxsize=8)
def _kod_arka_plan(yer: str) -> np.ndarray:
    import cv2
    rnd = random.Random(sum(map(ord, yer)))
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    def grad(ust, alt):
        return (np.array(ust, np.float32) * (1 - y) + np.array(alt, np.float32) * y) * np.ones((1, W, 1), np.float32)
    if yer == "sokak":
        img = grad((70, 30, 25), (110, 40, 70))                    # BGR: koyu lacivert -> mor gece
        for _ in range(9):                                         # bina siluetleri + ışıklı pencereler
            bx, bw, bh = rnd.randint(-60, W), rnd.randint(160, 320), rnd.randint(700, 1300)
            y0 = int(H * 0.78) - bh
            cv2.rectangle(img, (bx, y0), (bx + bw, int(H * 0.78)), (45 + rnd.randint(0, 15), 22, 28), -1)
            for wy in range(y0 + 40, int(H * 0.76) - 40, 90):
                for wx in range(bx + 25, bx + bw - 40, 70):
                    if rnd.random() < 0.45:
                        cv2.rectangle(img, (wx, wy), (wx + 34, wy + 48), (90, 200, 255), -1)
        cv2.rectangle(img, (0, int(H * 0.78)), (W, H), (40, 30, 34), -1)
        for lx in (180, 880):                                      # sokak lambası ışığı
            cv2.circle(img, (lx, int(H * 0.36)), 26, (180, 240, 255), -1)
            cv2.line(img, (lx, int(H * 0.36)), (lx, int(H * 0.78)), (30, 25, 28), 14)
        isik = np.zeros_like(img)
        for lx in (180, 880):
            cv2.circle(isik, (lx, int(H * 0.36)), 260, (60, 140, 220), -1)
        img += cv2.GaussianBlur(isik, (0, 0), 120) * 0.6
    elif yer == "ofis":
        img = grad((40, 55, 85), (25, 35, 55))                     # koyu ahşap
        cv2.rectangle(img, (150, 260), (W - 150, 1000), (30, 30, 40), -1)   # pencere çerçevesi
        pen = grad((120, 90, 240), (170, 120, 250))[260:1000, 165:W - 165].copy()
        for _ in range(14):
            bx, bh = rnd.randint(0, pen.shape[1]), rnd.randint(150, 520)
            cv2.rectangle(pen, (bx, pen.shape[0] - bh), (bx + rnd.randint(60, 140), pen.shape[0]), (70, 40, 60), -1)
        img[260:1000, 165:W - 165] = pen
        for sx in (30, W - 130):                                   # kitaplıklar
            for ry in range(300, 1200, 120):
                cv2.rectangle(img, (sx, ry), (sx + 100, ry + 12), (20, 35, 60), -1)
                for kx in range(sx + 6, sx + 94, 16):
                    c = [(60, 60, 170), (60, 140, 60), (170, 110, 50), (60, 170, 200)][rnd.randint(0, 3)]
                    cv2.rectangle(img, (kx, ry - rnd.randint(60, 95)), (kx + 12, ry), c, -1)
        cv2.rectangle(img, (0, int(H * 0.8)), (W, H), (25, 50, 80), -1)     # masa
        isik = np.zeros_like(img)
        cv2.circle(isik, (W // 2, 620), 420, (80, 140, 230), -1)
        img += cv2.GaussianBlur(isik, (0, 0), 150) * 0.5
    else:   # ev: sıcak oda + kapı
        img = grad((60, 95, 140), (40, 60, 95))
        cv2.rectangle(img, (620, 520), (960, 1500), (40, 70, 110), -1)
        cv2.rectangle(img, (620, 520), (960, 1500), (25, 40, 70), 18)
        cv2.circle(img, (910, 1030), 16, (80, 200, 240), -1)
        cv2.rectangle(img, (0, int(H * 0.78)), (W, H), (45, 70, 100), -1)
        isik = np.zeros_like(img)
        cv2.circle(isik, (300, 420), 300, (120, 200, 255), -1)
        img += cv2.GaussianBlur(isik, (0, 0), 140) * 0.55
    img = cv2.GaussianBlur(np.clip(img, 0, 255).astype(np.uint8), (0, 0), 3)   # alan derinliği
    return img


# ---------------- yardımcılar ----------------
def _yapistir(img, bgra, x, y, olcek=1.0, aci=0.0):
    import cv2
    if olcek != 1.0 or aci:
        h, w = bgra.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2, h / 2), aci, olcek)
        cos, sin = abs(m[0, 0]), abs(m[0, 1])
        nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
        m[0, 2] += nw / 2 - w / 2
        m[1, 2] += nh / 2 - h / 2
        bgra = cv2.warpAffine(bgra, m, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    h, w = bgra.shape[:2]
    x0, y0 = int(x - w / 2), int(y - h / 2)
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(img.shape[1], x0 + w), min(img.shape[0], y0 + h)
    if ax0 >= ax1 or ay0 >= ay1:
        return
    p = bgra[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
    a = p[:, :, 3].astype(np.float32) * (1 / 255)
    img[ay0:ay1, ax0:ax1] = cv2.blendLinear(np.ascontiguousarray(img[ay0:ay1, ax0:ax1]),
                                            np.ascontiguousarray(p[:, :, :3]), 1 - a, a)   # ~3 kat hızlı


@lru_cache(maxsize=64)
def _damga(metin: str, renk: tuple) -> np.ndarray:
    """Ekran yazısı ('SON 100 ₺', 'ERTESİ SABAH'): kutusuz, kalın, renkli harf + koyu kalın kenar + aşağı doğru
    kabartma gölgesi (örnek videolardaki '50 SEATS' gibi). Renk sahnenin damga rengi, biraz aydınlatılmış."""
    from PIL import Image, ImageDraw, ImageFilter
    from .hikaye import _font
    boy = 128
    f = _font(boy)
    olc = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    while olc.textlength(metin, font=f) > 900 and boy > 60:
        boy -= 8
        f = _font(boy)
    bb = olc.textbbox((0, 0), metin, font=f, stroke_width=24)
    w, h = bb[2] - bb[0] + 60, bb[3] - bb[1] + 80
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0 = 30 - bb[0], 24 - bb[1]
    r = np.array(renk[::-1], float)
    dolgu = tuple(int(v) for v in np.clip(r * 0.8 + 255 * 0.2 + 20, 0, 255))
    koyu = tuple(int(v) for v in r * 0.22 + 8)
    golge = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(golge).text((x0 + 4, y0 + 16), metin, font=f, fill=(0, 0, 0, 150), stroke_width=16,
                               stroke_fill=(0, 0, 0, 150))
    im.alpha_composite(golge.filter(ImageFilter.GaussianBlur(6)))
    for k in range(12, -1, -2):         # beyaz çıkartma kenarı (her arka planda okunsun), kabartmayla birlikte
        d.text((x0, y0 + k), metin, font=f, fill=(255, 255, 255, 255), stroke_width=24, stroke_fill=(255, 255, 255, 255))
    for k in range(10, 0, -2):          # kabartma: koyu katmanlar aşağı doğru
        d.text((x0, y0 + k), metin, font=f, fill=koyu + (255,), stroke_width=12, stroke_fill=koyu + (255,))
    d.text((x0, y0), metin, font=f, fill=dolgu + (255,), stroke_width=12, stroke_fill=(18, 18, 28, 255))
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


@lru_cache(maxsize=256)
def _sayac_resmi(metin: str, renk: tuple) -> np.ndarray:
    from PIL import Image, ImageDraw
    from .hikaye import _font
    f = _font(96)
    w = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(metin, font=f)) + 90
    im = Image.new("RGBA", (w, 170), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = tuple(renk[::-1])
    d.rounded_rectangle((4, 4, w - 4, 166), radius=40, fill=r + (255,), outline=(20, 60, 30, 255), width=8)
    d.text((45, 30), metin, font=f, fill=(255, 255, 255, 255), stroke_width=6, stroke_fill=(20, 60, 30, 255))
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


def _sayac_metni(hedef: str, u: float) -> str:
    """'1.000.000 ₺' -> sayarak artan sayı."""
    m = re.search(r"\d[\d.]*", hedef)          # sadece ilk sayı sayar ("5 x 100 ₺" -> 5)
    if not m:
        return hedef
    rak = m.group().replace(".", "")
    n = int(int(rak) * min(1.0, u) ** 0.6)
    s = f"{n:,}".replace(",", ".")
    return hedef[:m.start()] + s + hedef[m.end():]


def _bant(x: np.ndarray, f0: float, f1: float) -> np.ndarray:
    """FFT ile bant geçiren süzgeç (scipy gerektirmez)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X[(f < f0) | (f > f1)] = 0
    y = np.fft.irfft(X, len(x)).astype(np.float32)
    return y / max(1e-6, float(np.abs(y).max()))


DIS_YERLER = {"sokak", "park", "siper", "havaalani", "otobus", "koy", "plaj", "insaat", "orman", "mezarlik", "cati", "yol", "istasyon",
              "pazar", "bahce", "kampus", "lunapark", "vapur", "kayak", "stadyum", "durak", "cay_bahcesi", "kopru", "barinak", "fener", "kamp", "dag"}


def _yagmur_sesi(n: int, tohum: int) -> np.ndarray:
    rng = np.random.default_rng(100 + tohum)
    t = np.arange(n) / SR
    h = _bant(rng.standard_normal(n).astype(np.float32), 900, 7000) * (0.85 + 0.15 * np.sin(t * 0.7 + tohum))
    out = h * 0.055
    tt = np.arange(int(0.025 * SR)) / SR
    for k in rng.uniform(0, max(0.01, n / SR - 0.03), int(n / SR * 14)):
        s0 = int(k * SR)
        tik = np.sin(2 * np.pi * rng.uniform(1800, 3800) * tt) * np.exp(-tt * 260) * rng.uniform(0.02, 0.06)
        out[s0:s0 + len(tik)] += tik[: n - s0]
    return out.astype(np.float32)


def _sis_sesi(n: int, tohum: int) -> np.ndarray:
    """Sisli havada boğuk rüzgâr: çok alçak, yavaşça inip kalkan uğultu."""
    rnd = np.random.default_rng(tohum + 77)
    t = np.arange(n) / SR
    ruzgar = _bant(rnd.standard_normal(n).astype(np.float32), 50, 380)
    zarf = 0.55 + 0.45 * np.sin(2 * np.pi * 0.09 * t + rnd.uniform(0, 6)) * np.sin(2 * np.pi * 0.23 * t + 1.0)
    return (ruzgar * zarf * 0.03).astype(np.float32)


def _ortam(yer: str, n: int, tohum: int) -> np.ndarray:
    """Mekân sesi: sokakta trafik uğultusu ve geçen arabalar, barda kalabalık mırıltısı, odada hafif oda sesi + saat."""
    if yer == "fener":                 # deniz feneri: kıyıya vuran dalgalar ve martılar (plaj sesi)
        yer = "plaj"
    rnd = np.random.default_rng(tohum)
    t = np.arange(n) / SR
    oda = _bant(rnd.standard_normal(n).astype(np.float32), 80, 900) * 0.010
    if yer in ("sokak", "durak"):
        out = _bant(rnd.standard_normal(n).astype(np.float32), 40, 300) * 0.035 + oda
        for k in np.arange(rnd.uniform(1, 4), n / SR, rnd.uniform(5, 8)):      # geçen arabalar
            s0, uz = int(k * SR), int(2.5 * SR)
            if s0 + uz < n:
                araba = _bant(rnd.standard_normal(uz).astype(np.float32), 90, 1200)
                out[s0:s0 + uz] += araba * np.sin(np.linspace(0, np.pi, uz)) ** 2 * 0.03
        return out
    if yer in ("bar", "kafe", "restoran", "dugun", "market", "pazar", "eczane", "lunapark", "cay_bahcesi"):     # kalabalık mırıltısı
        mir = _bant(rnd.standard_normal(n).astype(np.float32), 250, 1100)
        guc = {"market": 0.014, "restoran": 0.022, "pazar": 0.034, "eczane": 0.008, "lunapark": 0.03}.get(yer, 0.03)
        out = mir * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * t + rnd.uniform(0, 6))) * guc + oda
        if yer == "lunapark":                         # uzaktan atlıkarınca müziği (basit org arpeji)
            notlar = [523.3, 659.3, 784.0, 659.3, 587.3, 698.5, 880.0, 698.5]
            uz = int(0.28 * SR)
            tt = np.arange(uz) / SR
            for j, k in enumerate(np.arange(0.0, n / SR - 0.3, 0.3)):
                f = notlar[j % len(notlar)]
                ton = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * 6) * 0.006
                s0 = int(k * SR)
                out[s0:s0 + uz] += ton[: max(0, n - s0)]
        if yer in ("restoran", "cay_bahcesi"):        # ara ara çatal-bıçak / kadeh / çay kaşığı tıngırtısı
            for k in np.arange(rnd.uniform(0.5, 2), n / SR, rnd.uniform(1.5, 3.0)):
                s0, uz = int(k * SR), int(0.15 * SR)
                if s0 + uz < n:
                    tt = np.arange(uz) / SR
                    out[s0:s0 + uz] += np.sin(2 * np.pi * rnd.uniform(2500, 4200) * tt) * np.exp(-tt * 40) * 0.012
        return out.astype(np.float32)
    if yer in ("hastane", "ameliyathane"):            # hasta monitörü: saniyede bir yumuşak "bip"
        out = oda.copy()
        bip = np.sin(2 * np.pi * 1000 * np.arange(int(0.12 * SR)) / SR) * np.hanning(int(0.12 * SR)) * 0.018
        for k in np.arange(rnd.uniform(0.2, 0.9), n / SR, 1.05):
            s0 = int(k * SR)
            if s0 + len(bip) < n:
                out[s0:s0 + len(bip)] += bip
        return out.astype(np.float32)
    if yer in ("ucak", "otobus"):                     # uçak kabini / otobüs: sürekli alçak motor uğultusu
        ug = _bant(rnd.standard_normal(n).astype(np.float32), 40, 350 if yer == "ucak" else 220)
        out = ug * (0.04 if yer == "ucak" else 0.03) + oda
        if yer == "otobus":                           # ara ara yol tümseği
            for k in np.arange(rnd.uniform(1, 3), n / SR, rnd.uniform(4, 7)):
                s0, uz = int(k * SR), int(0.3 * SR)
                if s0 + uz < n:
                    tt = np.arange(uz) / SR
                    out[s0:s0 + uz] += np.sin(2 * np.pi * 70 * tt) * np.exp(-tt * 14) * 0.05
        return out.astype(np.float32)
    if yer == "ofis":                                 # ofis: klima uğultusu + ara ara klavye tıkırtısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 500) * 0.012 + oda
        for k in np.arange(rnd.uniform(0.5, 2), n / SR, rnd.uniform(2.5, 4.5)):
            for j in range(int(rnd.integers(4, 9))):
                a0, uz = int((k + j * rnd.uniform(0.08, 0.16)) * SR), int(0.02 * SR)
                if a0 + uz < n:
                    out[a0:a0 + uz] += _bant(rnd.standard_normal(uz).astype(np.float32), 1500, 6000) \
                        * np.exp(-np.arange(uz) / uz * 6) * 0.01
        return out.astype(np.float32)
    if yer in ("okul", "havaalani"):                  # okul koridoru / terminal: uzaktan kalabalık uğultusu
        mir = _bant(rnd.standard_normal(n).astype(np.float32), 300, 1400)
        out = mir * (0.6 + 0.4 * np.sin(2 * np.pi * 0.25 * t + rnd.uniform(0, 6))) * 0.018 + oda
        if yer == "havaalani":                        # anons öncesi "ding-dong"
            tt = np.arange(int(0.5 * SR)) / SR
            dd = np.concatenate([np.sin(2 * np.pi * 784 * tt), np.sin(2 * np.pi * 622 * tt)]) \
                * np.concatenate([np.exp(-tt * 5), np.exp(-tt * 5)]) * 0.02
            s0 = int(rnd.uniform(1.5, 3.5) * SR)
            if s0 + len(dd) < n:
                out[s0:s0 + len(dd)] += dd
        return out.astype(np.float32)
    if yer == "bowling":                              # bowling: salon uğultusu, uzun yuvarlanma gürültüsü, ardından lobut çarpışma takırtısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 150, 1500) * 0.008 + oda
        for k in np.arange(rnd.uniform(1.0, 2.5), n / SR, rnd.uniform(4.0, 6.5)):
            s0, uz = int(k * SR), int(2.2 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                yuv_ = _bant(rnd.standard_normal(uz).astype(np.float32), 40, 300) * np.clip(tt / 1.6, 0, 1) * (tt < 1.7) * 0.06
                carp_ = np.zeros(uz, np.float32)
                for q in range(8):
                    c0 = int((1.7 + q * 0.04 + rnd.uniform(0, 0.03)) * SR)
                    if c0 + 600 < uz:
                        carp_[c0:c0 + 600] += (rnd.standard_normal(600) * np.exp(-np.arange(600) / 90.0)).astype(np.float32)
                out[s0:s0 + uz] += (yuv_ + _bant(carp_, 800, 5000) * 0.05).astype(np.float32)
        return out.astype(np.float32)
    if yer == "sera":                                 # sera: hafif nemli uğultu, ara ara su damlası ve uzakta kuş cıvıltısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 300, 2500) * 0.005 + oda
        for k in np.arange(rnd.uniform(0.5, 2.0), n / SR, rnd.uniform(1.5, 3.0)):
            s0, uz = int(k * SR), int(0.12 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                out[s0:s0 + uz] += (np.sin(2 * np.pi * (900 + 1400 * tt) * tt) * np.exp(-tt * 40) * 0.04).astype(np.float32)
        for k in np.arange(rnd.uniform(2.0, 4.0), n / SR, rnd.uniform(4.0, 7.0)):
            s0, uz = int(k * SR), int(0.35 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                out[s0:s0 + uz] += (np.sin(2 * np.pi * (2600 + 600 * np.sin(2 * np.pi * 18 * tt)) * tt) * np.sin(np.pi * tt / tt[-1]) * 0.012).astype(np.float32)
        return out.astype(np.float32)
    if yer == "sirk":                                 # sirk: kalabalık uğultusu, ara ara davul tremolosu ve kısa bando ezgisi
        out = _bant(rnd.standard_normal(n).astype(np.float32), 200, 1800) * 0.009 + oda
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(5.0, 8.0)):
            s0, uz = int(k * SR), int(1.2 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                tr_ = _bant(rnd.standard_normal(uz).astype(np.float32), 100, 900) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 14 * tt))) * tt / tt[-1]
                ez_ = sum(np.sin(2 * np.pi * f * tt) * ((tt > a) & (tt < a + 0.15)) for f, a in ((523, 0.8), (659, 0.95), (784, 1.05)))
                out[s0:s0 + uz] += (tr_ * 0.05 + ez_ * 0.02).astype(np.float32)
        return out.astype(np.float32)
    if yer == "akvaryum":                             # akvaryum: su pompasının boğuk uğultusu, sürekli kabarcık fokurtusu
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 400) * 0.008 + oda
        uz = int(0.05 * SR)
        tt = np.arange(uz) / SR
        for k in np.arange(0.05, n / SR, 0.11):
            s0 = int((k + rnd.uniform(0, 0.08)) * SR)
            if s0 + uz < n:
                f_ = rnd.uniform(500, 1100)
                out[s0:s0 + uz] += (np.sin(2 * np.pi * (f_ + 3000 * tt) * tt) * np.exp(-tt * 70) * 0.012).astype(np.float32)
        return out.astype(np.float32)
    if yer == "muze":                                 # müze: geniş salonun yankılı sessizliği, uzaktan yavaş ayak sesleri, fısıltı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 120, 700) * 0.004 + oda
        uz = int(0.12 * SR)
        tt = np.arange(uz) / SR
        for k in np.arange(rnd.uniform(0.5, 1.5), n / SR, rnd.uniform(0.75, 0.95)):
            s0 = int(k * SR)
            if s0 + uz * 4 < n:
                tik = _bant(rnd.standard_normal(uz).astype(np.float32), 400, 3000) * np.exp(-tt * 40) * 0.03
                out[s0:s0 + uz] += tik.astype(np.float32)
                out[s0 + uz:s0 + 2 * uz] += (tik * 0.35).astype(np.float32)                 # salon yankısı
        return out.astype(np.float32)
    if yer == "pastane":                              # pastane: hafif kalabalık uğultusu, ara ara kapı zili "ding-dong", fırın vınlaması
        out = _bant(rnd.standard_normal(n).astype(np.float32), 200, 1500) * 0.006 + oda
        out = out + (np.sin(2 * np.pi * 120 * t) * 0.0015).astype(np.float32)
        uz = int(0.8 * SR)
        tt = np.arange(uz) / SR
        for k in np.arange(rnd.uniform(1.5, 4.0), n / SR, rnd.uniform(7.0, 11.0)):
            s0 = int(k * SR)
            if s0 + uz < n:
                zil = np.sin(2 * np.pi * 1318.5 * tt) * np.exp(-tt * 6) * (tt < 0.3) + \
                    np.sin(2 * np.pi * 1046.5 * (tt - 0.3)) * np.exp(-np.clip(tt - 0.3, 0, None) * 5) * (tt >= 0.3)
                out[s0:s0 + uz] += (zil * 0.025).astype(np.float32)
        return out.astype(np.float32)
    if yer == "tiyatro":                              # tiyatro: salonda alçak uğultu, ara ara öksürük ve koltuk gıcırtısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 150, 900) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.15 * t)) * 0.008 + oda
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(4.0, 7.0)):
            s0, uz = int(k * SR), int(0.18 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                out[s0:s0 + uz] += (_bant(rnd.standard_normal(uz).astype(np.float32), 300, 2500) * np.exp(-tt * 18) * 0.05).astype(np.float32)
        return out.astype(np.float32)
    if yer == "sinema":                               # sinema: projektör tıkırtılı vızıltısı, uzaktan film sesi
        out = (np.sign(np.sin(2 * np.pi * 24 * t)) * 0.5 + 0.5) * _bant(rnd.standard_normal(n).astype(np.float32),
                                                                         800, 3000) * 0.004
        out = out + _bant(rnd.standard_normal(n).astype(np.float32), 100, 600) \
            * (0.5 + 0.5 * np.sin(2 * np.pi * 0.4 * t)) * 0.012 + oda
        return out.astype(np.float32)
    if yer == "kutuphane":                            # kütüphane: neredeyse sessiz, ara ara sayfa çevirme
        out = oda * 0.6
        for k in np.arange(rnd.uniform(1, 3), n / SR, rnd.uniform(4, 7)):
            s0, uz = int(k * SR), int(0.25 * SR)
            if s0 + uz < n:
                out[s0:s0 + uz] += _bant(rnd.standard_normal(uz).astype(np.float32), 1500, 7000) \
                    * np.sin(np.pi * np.arange(uz) / uz) * 0.008
        return out.astype(np.float32)
    if yer == "mutfak":                               # mutfak: ocakta hafif cızırtı, ara ara kaşık tıngırtısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 2000, 7000) * 0.006 + oda
        for k in np.arange(rnd.uniform(1, 3), n / SR, rnd.uniform(3, 6)):
            s0, uz = int(k * SR), int(0.12 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                out[s0:s0 + uz] += np.sin(2 * np.pi * rnd.uniform(1800, 3000) * tt) * np.exp(-tt * 45) * 0.012
        return out.astype(np.float32)
    if yer in ("karakol", "mahkeme", "banka"):        # resmi daire: klima uğultusu, uzakta telefon zili / kâğıt
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 400) * 0.011 + oda
        if yer == "karakol":
            for k in np.arange(rnd.uniform(2, 4), n / SR, rnd.uniform(7, 11)):
                s0, uz = int(k * SR), int(0.8 * SR)
                if s0 + uz < n:
                    tt = np.arange(uz) / SR
                    zil = np.sin(2 * np.pi * 1400 * tt) * (np.sin(2 * np.pi * 20 * tt) > 0) * np.exp(-tt * 2)
                    out[s0:s0 + uz] += zil * 0.006
        return out.astype(np.float32)
    if yer == "siper":                                # siper: uzakta boğuk top atışları
        out = _bant(rnd.standard_normal(n).astype(np.float32), 30, 200) * 0.02 + oda
        for k in np.arange(rnd.uniform(1, 3), n / SR, rnd.uniform(4, 7)):
            s0, uz = int(k * SR), int(1.6 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                out[s0:s0 + uz] += _bant(rnd.standard_normal(uz).astype(np.float32), 25, 160) * np.exp(-tt * 3) * 0.06
        return out.astype(np.float32)
    if yer == "insaat":                               # şantiye: uzakta uğultu + ara ara çekiç tıkırtısı, matkap vızıltısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 40, 400) * 0.022 + oda
        for k in np.arange(rnd.uniform(0.5, 2.0), n / SR, rnd.uniform(2.5, 4.5)):
            for j in range(int(rnd.integers(2, 5))):    # çekiç: kısa metalik tık serisi
                a0 = int((k + j * 0.42) * SR)
                uz = int(0.09 * SR)
                if a0 + uz >= n:
                    break
                tt = np.arange(uz) / SR
                out[a0:a0 + uz] += (np.sin(2 * np.pi * 2300 * tt) * 0.6 + np.sin(2 * np.pi * 3400 * tt) * 0.4) \
                    * np.exp(-tt * 55) * 0.02
        for k in np.arange(rnd.uniform(3.0, 6.0), n / SR, rnd.uniform(9.0, 13.0)):   # uzakta matkap
            a0, uz = int(k * SR), int(1.3 * SR)
            if a0 + uz < n:
                tt = np.arange(uz) / SR
                out[a0:a0 + uz] += np.sign(np.sin(2 * np.pi * 190 * tt)) * np.sin(np.pi * tt / tt[-1]) ** 2 * 0.006
        return out.astype(np.float32)
    if yer == "stadyum":                              # stadyum: dalgalanan seyirci uğultusu + ara ara tezahürat ve düdük
        ugul = _bant(rnd.standard_normal(n).astype(np.float32), 200, 1500)
        out = ugul * (0.7 + 0.3 * np.sin(2 * np.pi * t / 4.0 + rnd.uniform(0, 6))) * 0.035
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(4.0, 6.0)):     # "oooo" tezahürat kabarması
            a0, uz = int(k * SR), int(1.6 * SR)
            if a0 + uz < n:
                kab = _bant(rnd.standard_normal(uz).astype(np.float32), 300, 1200)
                out[a0:a0 + uz] += kab * np.sin(np.linspace(0, np.pi, uz)) ** 2 * 0.04
        return out.astype(np.float32)
    if yer == "kayak":                                # kayak merkezi: dağ rüzgârı + uzaktan teleferik + kar üstünde kayan kayaklar
        ruz = _bant(rnd.standard_normal(n).astype(np.float32), 150, 900)
        out = ruz * (0.5 + 0.5 * np.sin(2 * np.pi * t / 5.3 + rnd.uniform(0, 6)) ** 2) * 0.02
        out += np.sin(2 * np.pi * 70 * t) * 0.002 + oda * 0.5          # teleferik motoru
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(4.0, 7.0)):    # geçen kayakçı: şşşşt
            a0, uz = int(k * SR), int(1.2 * SR)
            if a0 + uz < n:
                kay = _bant(rnd.standard_normal(uz).astype(np.float32), 1500, 6000)
                out[a0:a0 + uz] += kay * np.sin(np.linspace(0, np.pi, uz)) ** 2 * 0.02
        return out.astype(np.float32)
    if yer == "vapur":                                # vapur: motor uğultusu + su şıpırtısı + martı + ara sıra düdük
        out = _bant(rnd.standard_normal(n).astype(np.float32), 40, 160) * 0.03 \
            + _bant(rnd.standard_normal(n).astype(np.float32), 300, 2500) * 0.008 * (0.6 + 0.4 * np.sin(2 * np.pi * t / 3.1))
        dud = rnd.uniform(2.0, 4.0)
        if dud + 1.6 < n / SR:                         # derin vapur düdüğü
            a0, uz = int(dud * SR), int(1.4 * SR)
            tt = np.arange(uz) / SR
            out[a0:a0 + uz] += (np.sin(2 * np.pi * 110 * tt) + 0.5 * np.sin(2 * np.pi * 165 * tt)) \
                * np.minimum(1, tt / 0.15) * np.minimum(1, (tt[-1] - tt) / 0.3) * 0.03
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(3.0, 5.0)):
            uz = int(0.22 * SR)
            a0 = int(k * SR)
            if a0 + uz >= n:
                break
            tt = np.arange(uz) / SR
            faz = 2 * np.pi * np.cumsum(rnd.uniform(1100, 1500) * (1 - 0.25 * tt / tt[-1])) / SR
            out[a0:a0 + uz] += (np.sign(np.sin(faz)) * 0.3 + np.sin(faz)) * np.sin(np.pi * tt / tt[-1]) * 0.006
        return out.astype(np.float32)
    if yer == "dag":                                  # dağ zirvesi: inip kalkan güçlü rüzgâr, uzaktan kartal çığlığı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 90, 900) * (0.012 + 0.02 * np.clip(np.sin(2 * np.pi * t / 4.1), 0, 1) ** 2)
        uz = int(0.7 * SR)
        tt = np.arange(uz) / SR
        for k in np.arange(rnd.uniform(2.0, 5.0), n / SR, rnd.uniform(9.0, 14.0)):
            s0 = int(k * SR)
            if s0 + uz < n:
                f = 2600 - 900 * tt / tt[-1]
                cig = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.minimum(1, tt / 0.05) * np.exp(-tt * 3)
                out[s0:s0 + uz] += (cig * 0.012).astype(np.float32)
        return out.astype(np.float32)
    if yer == "kamp":                                 # kamp: çıtırdayan ateş + cırcır böcekleri + hafif rüzgâr
        out = _bant(rnd.standard_normal(n).astype(np.float32), 200, 1200) * 0.006
        for k in np.arange(0.0, n / SR, rnd.uniform(0.05, 0.15)):              # çıtırtılar
            a0 = int(k * SR) + int(rnd.uniform(0, 0.1) * SR)
            uz = int(0.01 * SR)
            if a0 + uz < n and rnd.random() < 0.5:
                out[a0:a0 + uz] += rnd.standard_normal(uz).astype(np.float32) * rnd.uniform(0.02, 0.08)
        cir = np.sin(2 * np.pi * 4300 * t) * (np.sin(2 * np.pi * 28 * t) > 0.3) * (np.sin(2 * np.pi * 0.7 * t) > -0.2) * 0.006
        return (out + cir).astype(np.float32)
    if yer == "barinak":                              # barınak: hafif rüzgâr, uzaktan ara ara havlamalar, zincir şıkırtısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 500) * 0.012
        hav = _ses_efekti("havlama") * 0.25
        for k in np.arange(rnd.uniform(0.8, 2.0), n / SR - 1.0, rnd.uniform(2.2, 3.6)):
            a0 = int(k * SR)
            out[a0:a0 + len(hav)] += hav[: max(0, n - a0)]
        return out.astype(np.float32)
    if yer == "kopru":                                # köprü: sürekli rüzgâr, alttan geçen araçların uğultusu, uzakta vapur düdüğü
        out = _bant(rnd.standard_normal(n).astype(np.float32), 80, 700) * (0.02 + 0.01 * np.sin(2 * np.pi * t / 4.0))
        for k in np.arange(rnd.uniform(0.5, 2.0), n / SR, rnd.uniform(2.0, 3.5)):     # geçen araç
            uz = int(1.6 * SR)
            a0 = int(k * SR)
            if a0 + uz >= n:
                break
            tt = np.arange(uz) / SR
            out[a0:a0 + uz] += _bant(rnd.standard_normal(uz).astype(np.float32), 50, 400) * np.sin(np.pi * tt / tt[-1]) ** 2 * 0.03
        k = rnd.uniform(2.0, 5.0)
        if k + 1.5 < n / SR:                                    # vapur düdüğü
            a0, uz = int(k * SR), int(1.4 * SR)
            tt = np.arange(uz) / SR
            out[a0:a0 + uz] += (np.sin(2 * np.pi * 140 * tt) + 0.5 * np.sin(2 * np.pi * 210 * tt)) * np.minimum(1, tt / 0.1) * np.minimum(1, (tt[-1] - tt) / 0.3) * 0.012
        return out.astype(np.float32)
    if yer == "plaj":                                 # dalga: yavaş kabarıp kıyıya vuran hışırtı + uzakta martı
        dalga = _bant(rnd.standard_normal(n).astype(np.float32), 150, 2500)
        kab = np.clip(np.sin(2 * np.pi * t / 6.5 + rnd.uniform(0, 6)), 0, 1) ** 2.2
        out = dalga * (0.012 + 0.05 * kab) + _bant(rnd.standard_normal(n).astype(np.float32), 40, 220) * 0.02
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(4.0, 7.0)):
            for j in range(2):                         # "kaa-kaa"
                uz = int(0.22 * SR)
                a0 = int(k * SR) + j * int(0.3 * SR)
                if a0 + uz >= n:
                    break
                tt = np.arange(uz) / SR
                f0 = rnd.uniform(1100, 1500) * (1 - 0.25 * tt / tt[-1])
                faz = 2 * np.pi * np.cumsum(f0) / SR
                out[a0:a0 + uz] += (np.sign(np.sin(faz)) * 0.3 + np.sin(faz)) * np.sin(np.pi * tt / tt[-1]) * 0.006
        return out.astype(np.float32)
    if yer in ("koy", "park", "orman"):              # doğa: hafif rüzgâr + ara ara kuş cıvıltısı (köyde horoz)
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 500) * 0.012 \
            * (0.6 + 0.4 * np.sin(2 * np.pi * 0.15 * t + rnd.uniform(0, 6)))
        for k in np.arange(rnd.uniform(0.3, 1.5), n / SR, rnd.uniform(1.2, 2.5)):
            s0 = int(k * SR)
            for j in range(rnd.integers(2, 5)):        # cik cik: hızlı, perdesi kayan kısa ıslıklar
                uz = int(0.07 * SR)
                a0 = s0 + j * int(0.11 * SR)
                if a0 + uz >= n:
                    break
                tt = np.arange(uz) / SR
                f0 = rnd.uniform(3000, 4500)
                faz = 2 * np.pi * np.cumsum(f0 * (1 + 0.35 * tt / tt[-1])) / SR
                out[a0:a0 + uz] += (np.sin(faz) * np.sin(np.pi * tt / tt[-1]) * 0.012).astype(np.float32)
        if yer == "orman":                           # kamp ateşi: alçak uğultu + çıtırtılar
            out += _bant(rnd.standard_normal(n).astype(np.float32), 80, 400) * 0.006
            cit = np.zeros(n, np.float32)
            for k in rnd.uniform(0, n, int(n / SR * 9)).astype(int):
                uz = min(int(rnd.uniform(0.004, 0.02) * SR), n - k)
                if uz > 4:
                    cit[k:k + uz] += rnd.standard_normal(uz).astype(np.float32) * np.exp(-np.arange(uz) / (uz / 4)) \
                        * rnd.uniform(0.3, 1.0)
            out += _bant(cit, 900, 5000) * 0.03
        return out.astype(np.float32)
    if yer in ("otel", "galeri", "kuyumcu"):          # sakin lüks salon: yumuşak mırıltı + ara ara zil / cam tınısı
        mir = _bant(rnd.standard_normal(n).astype(np.float32), 250, 1000)
        out = mir * (0.7 + 0.3 * np.sin(2 * np.pi * 0.2 * t + rnd.uniform(0, 6))) * 0.009 + oda
        frek = {"otel": (2093.0, 9.0), "galeri": (1320.0, 12.0), "kuyumcu": (3520.0, 7.0)}[yer]
        for k in np.arange(rnd.uniform(2.0, 5.0), n / SR, rnd.uniform(frek[1], frek[1] * 1.5)):
            s0, uz = int(k * SR), int(1.2 * SR)
            if s0 + uz < n:
                tt = np.arange(uz) / SR
                zil = np.sin(2 * np.pi * frek[0] * tt) + 0.4 * np.sin(2 * np.pi * frek[0] * 2.76 * tt)
                out[s0:s0 + uz] += (zil * np.exp(-tt * 4.5) * 0.008).astype(np.float32)
        return out.astype(np.float32)
    if yer == "spor":                                 # spor salonu: alçak ritmik müzik vuruşu + ara ara demir tıngırtısı
        out = oda.copy()
        tt = np.arange(int(0.12 * SR)) / SR
        vurus = (np.sin(2 * np.pi * 58 * tt) * np.exp(-tt * 28) * 0.02).astype(np.float32)
        for k in np.arange(rnd.uniform(0, 0.5), n / SR, 0.5):
            s0 = int(k * SR)
            out[s0:s0 + len(vurus)] += vurus[: max(0, n - s0)]
        for k in np.arange(rnd.uniform(1.5, 4.0), n / SR, rnd.uniform(4.0, 7.0)):
            s0, uz = int(k * SR), int(0.6 * SR)
            if s0 + uz < n:
                t2 = np.arange(uz) / SR
                tin = np.sin(2 * np.pi * 820 * t2) + 0.6 * np.sin(2 * np.pi * 1370 * t2)
                out[s0:s0 + uz] += (tin * np.exp(-t2 * 9) * 0.012).astype(np.float32)
        return out
    if yer == "mezarlik":                             # mezarlık: alçak, iç çeken rüzgâr + uzakta seyrek karga
        out = _bant(rnd.standard_normal(n).astype(np.float32), 50, 350) * 0.016 \
            * (0.45 + 0.55 * np.sin(2 * np.pi * 0.09 * t + rnd.uniform(0, 6)) ** 2)
        uz = int(0.28 * SR)
        tt = np.arange(uz) / SR
        for k in np.arange(rnd.uniform(1.5, 3.0), n / SR, rnd.uniform(5.0, 7.0)):
            for j in range(2):                         # "gak gak": gırtlaklı, perdesi düşen iki kısa ses
                a0 = int((k + j * 0.38) * SR)
                if a0 + uz >= n:
                    break
                f = 520 * (1 - 0.25 * tt / tt[-1])
                faz = 2 * np.pi * np.cumsum(f) / SR
                ses = np.sign(np.sin(faz)) * 0.5 + np.sin(2 * faz) * 0.5
                out[a0:a0 + uz] += (_bant(ses.astype(np.float32), 300, 2500) * np.sin(np.pi * tt / tt[-1]) ** 2
                                    * 0.006).astype(np.float32)
        return out.astype(np.float32)
    if yer == "istasyon":                             # tren peronu: bekleyen trenin vızıltısı, uzak uğultu, anons gongu
        out = _bant(rnd.standard_normal(n).astype(np.float32), 80, 900) * 0.008
        out += (np.sin(2 * np.pi * 100 * t) * 0.5 + np.sin(2 * np.pi * 300 * t) * 0.2).astype(np.float32) * 0.0035
        tg = np.arange(int(0.9 * SR)) / SR
        for k0, fr in ((0.0, 659.3), (0.32, 523.3), (0.64, 784.0)):        # di-dı-dong: anons öncesi gong
            s0 = int((rnd.uniform(1.0, 2.0) + k0) * SR) if k0 == 0.0 else s0_ + int(k0 * SR)
            if k0 == 0.0:
                s0_ = s0
            nota = ((np.sin(2 * np.pi * fr * tg) + 0.3 * np.sin(4 * np.pi * fr * tg)) * np.exp(-tg * 3.5)
                    * 0.016).astype(np.float32)
            if s0 + len(nota) < n:
                out[s0:s0 + len(nota)] += nota
        for k in np.arange(rnd.uniform(4.0, 6.0), n / SR, rnd.uniform(9, 13)):   # uzaktan geçen tren gürültüsü
            s0, uz = int(k * SR), int(3.0 * SR)
            if s0 + uz < n:
                tr_ = _bant(rnd.standard_normal(uz).astype(np.float32), 60, 700)
                ritim = 0.7 + 0.3 * (np.sin(2 * np.pi * 3.2 * np.arange(uz) / SR) > 0.6)
                out[s0:s0 + uz] += tr_ * ritim * np.exp(-((np.linspace(-1, 1, uz)) ** 2) * 5) * 0.02
        return out.astype(np.float32)
    if yer == "yol":                                  # yol kenarı: gece cırcır böcekleri, dörtlü tıkırtısı, ara ara geçen araba
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 500) * 0.006
        tt = np.arange(int(0.025 * SR)) / SR
        tik = (np.sin(2 * np.pi * 2400 * tt) * np.exp(-tt * 260)).astype(np.float32)
        for k in np.arange(0.1, n / SR, 0.4):          # dörtlüler: tik ... tak
            s0 = int(k * SR)
            if s0 + len(tik) < n:
                out[s0:s0 + len(tik)] += tik * (0.010 if int(k / 0.4) % 2 == 0 else 0.007)
        cir = np.sin(2 * np.pi * 4300 * t) * (np.sin(2 * np.pi * 26 * t) > 0.3) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.6 * t))
        out += (cir * 0.0035).astype(np.float32)
        for k in np.arange(rnd.uniform(1.5, 3.0), n / SR, rnd.uniform(6, 9)):     # hızla geçen araba
            s0, uz = int(k * SR), int(2.2 * SR)
            if s0 + uz < n:
                ar = _bant(rnd.standard_normal(uz).astype(np.float32), 80, 1500)
                out[s0:s0 + uz] += ar * np.exp(-((np.linspace(-1, 1, uz)) ** 2) * 6) * 0.03
        return out.astype(np.float32)
    if yer == "cati":                                 # çatı: aşağıdan gelen uzak şehir uğultusu + rüzgâr, ara ara uzak korna
        ug = _bant(rnd.standard_normal(n).astype(np.float32), 50, 600) * 0.014
        ruz = _bant(rnd.standard_normal(n).astype(np.float32), 200, 1400) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.17 * t)) * 0.008
        out = ug + ruz
        tk = np.arange(int(0.45 * SR)) / SR
        korna = ((np.sign(np.sin(2 * np.pi * 410 * tk)) + np.sign(np.sin(2 * np.pi * 517 * tk)))
                 * np.clip(tk / 0.02, 0, 1) * np.clip((tk[-1] - tk) / 0.05, 0, 1) * 0.004).astype(np.float32)
        for k in np.arange(rnd.uniform(0.8, 2.0), n / SR, 3.3):
            s0 = int(k * SR)
            if s0 + len(korna) < n:
                out[s0:s0 + len(korna)] += _bant(korna, 300, 1800) * 0.012     # _bant tepeyi 1e çeker: kıs
        return out.astype(np.float32)
    if yer == "cezaevi":                              # cezaevi: boş yankılı uğultu, damlayan su, uzakta demir kapı çarpması
        out = _bant(rnd.standard_normal(n).astype(np.float32), 60, 500) * 0.006
        tt = np.arange(int(0.09 * SR)) / SR
        damla = (np.sin(2 * np.pi * (900 + 900 * np.exp(-tt * 40)) * tt) * np.exp(-tt * 45) * 0.025).astype(np.float32)
        for k in np.arange(rnd.uniform(0.3, 1.0), n / SR, 1.7):
            s0 = int(k * SR)
            if s0 + len(damla) < n:
                out[s0:s0 + len(damla)] += damla
        tk = np.arange(int(1.2 * SR)) / SR
        kapi = (_bant(rnd.standard_normal(len(tk)).astype(np.float32), 120, 2400) * np.exp(-tk * 4.5) * 0.02
                + np.sin(2 * np.pi * 210 * tk) * np.exp(-tk * 3) * 0.012).astype(np.float32)
        s0 = int(rnd.uniform(1.2, 2.4) * SR)
        if s0 + len(kapi) < n:
            out[s0:s0 + len(kapi)] += kapi
        return out.astype(np.float32)
    if yer == "metro":                                # metro: alçak raylı uğultu + düzenli ray tıkırtısı + ara ara fren cızırtısı
        ug = _bant(rnd.standard_normal(n).astype(np.float32), 40, 400)
        out = ug * (0.8 + 0.2 * np.sin(2 * np.pi * 0.3 * t)) * 0.02
        tt = np.arange(int(0.06 * SR)) / SR
        tik = (np.sin(2 * np.pi * 180 * tt) * np.exp(-tt * 60) * 0.03).astype(np.float32)
        for k in np.arange(rnd.uniform(0, 0.4), n / SR, 1.1):
            for j in (0.0, 0.16):
                s0 = int((k + j) * SR)
                if s0 + len(tik) < n:
                    out[s0:s0 + len(tik)] += tik
        return out.astype(np.float32)
    if yer == "asansor":                              # asansör: alçak motor uğultusu + başta yumuşak "ding"
        hum = _bant(rnd.standard_normal(n).astype(np.float32), 70, 260)
        out = hum * 0.006 + oda * 0.5
        uz = int(1.4 * SR)
        if uz + int(0.4 * SR) < n:
            tt = np.arange(uz) / SR
            for j, f in enumerate((1318.5, 1046.5)):
                s0 = int((0.4 + j * 0.35) * SR)
                d = np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2 * tt)
                out[s0:s0 + uz] += (d * np.exp(-tt * 3.5) * 0.01)[: n - s0].astype(np.float32)
        return out.astype(np.float32)
    if yer == "hamam":                                # hamam: yankılı damlalar, akan kurna suyu, ara ara buhar fısıltısı
        out = _bant(rnd.standard_normal(n).astype(np.float32), 300, 2000) * 0.004                  # kurnadan akan su
        uz = int(0.25 * SR)
        tt = np.arange(uz) / SR
        for k in np.arange(rnd.uniform(0.2, 1.0), n / SR, rnd.uniform(0.6, 1.4)):                   # damlalar (yankılı)
            s0 = int(k * SR)
            f = rnd.uniform(900, 1600)
            dam = np.sin(2 * np.pi * f * (1 + 2 * tt) * tt) * np.exp(-tt * 30) * 0.03
            for gec, kaz in ((0, 1.0), (0.11, 0.4), (0.23, 0.18)):
                a0 = s0 + int(gec * SR)
                if a0 + uz < n:
                    out[a0:a0 + uz] += (dam * kaz).astype(np.float32)
        for k in np.arange(rnd.uniform(2.0, 4.0), n / SR, rnd.uniform(5.0, 8.0)):                   # buhar fısıltısı
            s0, u2 = int(k * SR), int(1.2 * SR)
            if s0 + u2 < n:
                zarf = np.sin(np.pi * np.arange(u2) / u2)
                out[s0:s0 + u2] += (_bant(rnd.standard_normal(u2).astype(np.float32), 2500, 7000) * zarf * 0.01).astype(np.float32)
        return out.astype(np.float32)
    if yer == "kuafor":                               # kuaför: ara ara fön uğultusu + makas şıkırtısı
        out = oda.copy()
        for k in np.arange(rnd.uniform(0.5, 2.0), n / SR, rnd.uniform(5.0, 8.0)):
            s0, uz = int(k * SR), int(rnd.uniform(1.5, 2.5) * SR)
            if s0 + uz < n:
                fon = _bant(rnd.standard_normal(uz).astype(np.float32), 600, 3200)
                zarf = np.minimum(1, np.minimum(np.arange(uz), uz - np.arange(uz)) / (0.25 * SR))
                out[s0:s0 + uz] += (fon * zarf * 0.012).astype(np.float32)
        tt = np.arange(int(0.03 * SR)) / SR
        for k in np.arange(rnd.uniform(1.0, 3.0), n / SR, rnd.uniform(3.0, 5.0)):
            for j in range(3):
                s0 = int((k + j * 0.18) * SR)
                if s0 + len(tt) < n:
                    out[s0:s0 + len(tt)] += (np.sin(2 * np.pi * 4200 * tt) * np.exp(-tt * 180) * 0.015).astype(np.float32)
        return out
    if yer == "malikane":                             # şömine çıtırtısı
        out = oda.copy()
        for k in rnd.uniform(0, n / SR, int(n / SR * 6)):
            s0, uz = int(k * SR), int(0.01 * SR)
            if s0 + uz < n:
                out[s0:s0 + uz] += rnd.standard_normal(uz).astype(np.float32) * np.exp(-np.arange(uz) / uz * 5) \
                    * rnd.uniform(0.005, 0.018)
        return out
    out = oda.copy()
    if yer == "ev":                                   # tik tak
        tik = np.exp(-np.arange(int(0.02 * SR)) / SR * 300) * 0.05
        for k in np.arange(0.5, n / SR, 1.0):
            s0 = int(k * SR)
            out[s0:s0 + len(tik)] += tik[: n - s0]
    return out


def _yilbasi_bolumu(sahneler: list) -> bool:
    """Bölüm yılbaşından söz ediyor mu (açıklamaya #yılbaşı etiketi için)."""
    from .cizgi2d import fisek_mi
    return any(isinstance(s, dict) and fisek_mi(s) for s in sahneler)


def _fisekli(s: dict) -> bool:
    """Sahnede gökyüzünde havai fişek görünüyor mu (yılbaşı gecesi, dış mekân)."""
    from .cizgi2d import DIS_YER, fisek_mi, gece_mi
    return (str(s.get("yer", "")) in DIS_YER and (s.get("hava") == "gece" or gece_mi(s)) and fisek_mi(s))


def _ses_efekti(tur: str) -> np.ndarray:
    if tur == "geri":       # geri sarma: hızlanan bant cızırtısı, perdesi yükselen "vıııınn"
        tt = np.arange(int(0.9 * SR)) / SR
        frek = 300 + 2200 * (tt / 0.9) ** 1.6
        faz = 2 * np.pi * np.cumsum(frek) / SR
        ton = np.sign(np.sin(faz)) * 0.04 + np.sin(faz * 1.5) * 0.04
        g = _bant(np.random.default_rng(5).standard_normal(len(tt)).astype(np.float32), 1500, 7000) * 0.05
        zarf = np.clip(tt / 0.08, 0, 1) * np.clip((0.9 - tt) / 0.15, 0, 1) * (0.8 + 0.2 * np.sin(tt * 90))
        return ((ton + g) * zarf).astype(np.float32)
    if tur == "sok":        # ters köşe / şok: "dan-dan-DAAAN" (alçalan üç kalın nota, sonuncusu uzun)
        out = np.zeros(int(1.9 * SR), np.float32)
        for k, (bas_, f0, uz, guc) in enumerate(((0.0, 196.0, 0.18, 0.5), (0.24, 185.0, 0.18, 0.5),
                                                 (0.48, 147.0, 1.3, 0.75))):
            tt = np.arange(int(uz * SR)) / SR
            faz = 2 * np.pi * f0 * tt
            ton = sum(np.sin(faz * h) / h ** 1.25 for h in range(1, 8))          # pirinç gibi dolgun
            ton += 0.6 * np.sin(faz * 0.5)                                        # altta oktav
            zarf = np.clip(tt / 0.015, 0, 1) * (np.exp(-tt * (9 if uz < 0.5 else 1.6)))
            s0 = int(bas_ * SR)
            out[s0:s0 + len(tt)] += (ton * zarf * guc * 0.12).astype(np.float32)
        tt = np.arange(len(out)) / SR                                             # altta gürleyen timpani
        out += (np.sin(2 * np.pi * 55 * tt) * np.exp(-np.clip(tt - 0.48, 0, None) * 3) * (tt >= 0.48) * 0.18
                ).astype(np.float32)
        return out
    if tur == "zaman":      # zaman atlaması: hızla geçen "vuuuş"
        tt = np.arange(int(0.8 * SR)) / SR
        g = np.random.default_rng(7).standard_normal(len(tt)).astype(np.float32)
        lo = _bant(g, 300, 1200)
        hi = _bant(g, 1500, 6000)
        u = tt / tt[-1]
        zarf = np.sin(np.pi * u) ** 1.5
        return ((lo * (1 - u) + hi * u) * zarf * 0.22).astype(np.float32)
    if tur == "gecmis":     # geçmişe dönüş: yükselen, yankılı rüya arpeji
        out = np.zeros(int(1.6 * SR), np.float32)
        for k, f0 in enumerate((523.0, 659.0, 784.0, 1047.0, 1319.0)):
            tt = np.arange(int(1.0 * SR)) / SR
            ton = (np.sin(2 * np.pi * f0 * tt) + 0.3 * np.sin(2 * np.pi * f0 * 2 * tt)) * np.exp(-tt * 3.2)
            s0 = int(k * 0.11 * SR)
            out[s0:s0 + len(tt)] += (ton * 0.05).astype(np.float32)
        return out
    t = np.arange(int(0.5 * SR)) / SR
    if tur == "damga":      # tok "güm"
        return (np.sin(2 * np.pi * 70 * t) * np.exp(-t * 14) * 0.7 +
                np.random.default_rng(1).standard_normal(len(t)) * np.exp(-t * 40) * 0.25).astype(np.float32)
    if tur == "kalp":       # "güm-güm"
        tek = np.sin(2 * np.pi * 52 * t) * np.exp(-t * 22)
        out = tek * 0.55
        k = int(0.18 * SR)
        out[k:] += tek[: len(t) - k] * 0.4
        return out.astype(np.float32)
    if tur == "tokat":      # tokat: keskin "ŞAK" (geniş bant patlama, çok kısa) + alçak tok vuruş
        rng = np.random.default_rng(17)
        tt = np.arange(int(0.35 * SR)) / SR
        sak = _bant(rng.standard_normal(len(tt)).astype(np.float32), 900, 9000) * np.exp(-tt * 55) * 0.6
        tok = np.sin(2 * np.pi * 140 * tt) * np.exp(-tt * 30) * 0.3
        return (sak + tok).astype(np.float32)
    if tur == "zil":        # kapı zili: "ding-dong" (iki yumuşak çan tonu, harmonikli, yavaş sönen)
        out = np.zeros(int(1.9 * SR), np.float32)
        for bas, f in ((0.0, 659.3), (0.45, 523.3)):
            tt = np.arange(int(1.4 * SR)) / SR
            ton = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt)
                   + 0.12 * np.sin(2 * np.pi * 3.01 * f * tt)) * np.exp(-tt * 3.2) * np.clip(tt / 0.006, 0, 1)
            s0 = int(bas * SR)
            out[s0:s0 + len(tt)] += (ton * 0.22)[: len(out) - s0].astype(np.float32)
        return out
    if tur == "dusme":      # yere yığılan beden: boğuk, alçak "puf-güm"
        rng = np.random.default_rng(7)
        tt = np.arange(int(0.6 * SR)) / SR
        gum = np.sin(2 * np.pi * 55 * tt * (1 - 0.3 * tt)) * np.exp(-tt * 11) * 0.6
        gum += _bant(rng.standard_normal(len(tt)).astype(np.float32), 60, 700) * np.exp(-tt * 18) * 0.4
        return gum.astype(np.float32)
    if tur == "carpma":     # kapı çarpması: tok, sert "GÜM" + kısa çerçeve tıkırtısı
        rng = np.random.default_rng(5)
        tt = np.arange(int(0.8 * SR)) / SR
        gum = np.sin(2 * np.pi * 62 * tt * (1 - 0.25 * tt)) * np.exp(-tt * 9) * 0.55
        gum += _bant(rng.standard_normal(len(tt)).astype(np.float32), 80, 1800) * np.exp(-tt * 25) * 0.35
        tik = _bant(rng.standard_normal(len(tt)).astype(np.float32), 1500, 6000) * np.exp(-np.abs(tt - 0.13) * 90) * 0.12
        return (gum + tik).astype(np.float32)
    if tur == "kartopu":    # kartopu: fırlatma hışırtısı + yumuşak "puf" çarpması
        rng = np.random.default_rng(31)
        out = np.zeros(int(1.4 * SR), np.float32)
        tt = np.arange(int(0.35 * SR)) / SR
        out[int(0.1 * SR):int(0.1 * SR) + len(tt)] += _bant(rng.standard_normal(len(tt)).astype(np.float32), 600, 3000) \
            * np.sin(np.pi * tt / tt[-1]) ** 2 * 0.12
        tt = np.arange(int(0.25 * SR)) / SR
        out[int(0.6 * SR):int(0.6 * SR) + len(tt)] += _bant(rng.standard_normal(len(tt)).astype(np.float32), 120, 1500) \
            * np.exp(-tt * 22) * 0.4
        return out.astype(np.float32)
    if tur == "supurge":    # süpürge: ritmik "şşık şşık" fırça sürtmesi
        rng = np.random.default_rng(29)
        out = np.zeros(int(2.6 * SR), np.float32)
        for bas in (0.1, 0.75, 1.4, 2.05):
            tt = np.arange(int(0.4 * SR)) / SR
            out[int(bas * SR):int(bas * SR) + len(tt)] += _bant(rng.standard_normal(len(tt)).astype(np.float32),
                                                                 1200, 6000) * np.sin(np.pi * tt / 0.4) ** 2 * 0.14
        return out.astype(np.float32)
    if tur == "catal":      # yemek: tabağa değen kaşık/çatal tıngırtıları
        rng = np.random.default_rng(23)
        out = np.zeros(int(2.4 * SR), np.float32)
        for bas in (0.1, 0.7, 1.5):
            tt = np.arange(int(0.18 * SR)) / SR
            f = rng.uniform(2800, 4200)
            out[int(bas * SR):int(bas * SR) + len(tt)] += (np.sin(2 * np.pi * f * tt)
                                                           + 0.5 * np.sin(2 * np.pi * f * 1.5 * tt)) * np.exp(-tt * 35) * 0.12
        return out.astype(np.float32)
    if tur == "tup":        # tavşan: arka ayakla yere iki boğuk "tup-tup"
        out = np.zeros(int(0.6 * SR), np.float32)
        for bas in (0.0, 0.22):
            uz = int(0.12 * SR)
            tt = np.arange(uz) / SR
            ses = np.sin(2 * np.pi * (110 - 300 * tt) * tt) * np.exp(-tt * 35)
            s0 = int(bas * SR)
            out[s0:s0 + uz] += (ses * 0.35).astype(np.float32)
        return out
    if tur == "vrak":       # kurbağa: iki kısa, gırtlaktan titreşen "vrak-vrak"
        out = np.zeros(int(0.9 * SR), np.float32)
        for bas in (0.0, 0.32):
            uz = int(0.2 * SR)
            tt = np.arange(uz) / SR
            ton = np.sign(np.sin(2 * np.pi * 180 * tt)) * (0.5 + 0.5 * np.sin(2 * np.pi * 28 * tt))
            ses = _bant(ton.astype(np.float32), 150, 1800) * np.clip(np.sin(np.pi * tt / tt[-1]), 0, None)
            s0 = int(bas * SR)
            out[s0:s0 + uz] += (ses * 0.25).astype(np.float32)
        return out
    if tur == "huhu":       # baykuş: alçak, yumuşak, yankılı "huu... hu-huu"
        out = np.zeros(int(1.6 * SR), np.float32)
        for bas, uz, f in ((0.0, 0.42, 380), (0.6, 0.18, 400), (0.85, 0.55, 360)):
            tt = np.arange(int(uz * SR)) / SR
            ses = (np.sin(2 * np.pi * f * tt) + 0.15 * np.sin(2 * np.pi * 2 * f * tt)) * np.clip(np.sin(np.pi * tt / tt[-1]), 0, None) ** 1.5
            s0 = int(bas * SR)
            out[s0:s0 + len(tt)] += (ses * 0.14).astype(np.float32)
        return out
    if tur == "anirma":     # eşek: "aiii" (içe çekerken tiz) - "aaa" (verirken kalın), iki kez
        out = np.zeros(int(1.8 * SR), np.float32)
        for k_, bas in enumerate((0.0, 0.85)):
            for parca, (f0, f1, uz) in enumerate(((900, 1100, 0.32), (260, 200, 0.42))):
                tt = np.arange(int(uz * SR)) / SR
                f = f0 + (f1 - f0) * tt / tt[-1]
                faz = 2 * np.pi * np.cumsum(f) / SR
                ses = np.sign(np.sin(faz)) * 0.35 + np.sin(faz) * 0.5 + np.sin(2 * faz) * 0.3
                ses *= np.minimum(1, tt / 0.03) * np.minimum(1, (tt[-1] - tt) / 0.06)
                s0 = int((bas + parca * 0.36) * SR)
                out[s0:s0 + len(tt)] += (ses * 0.12).astype(np.float32)
        return out
    if tur == "kisneme":    # at: titreyen yüksek "ihihihi" kişnemesi, sonunda burundan "pfff"
        tt = np.arange(int(1.2 * SR)) / SR
        f0 = (620 - 260 * tt / tt[-1]) * (1 + 0.06 * np.sin(2 * np.pi * 14 * tt))
        faz = 2 * np.pi * np.cumsum(f0) / SR
        ses = np.sin(faz) + 0.5 * np.sin(2 * faz) + 0.3 * np.sin(3 * faz)
        ses *= np.minimum(1, tt / 0.05) * np.minimum(1, (tt[-1] - tt) / 0.25)
        out = (ses * 0.08).astype(np.float32)
        nf = int(0.35 * SR)
        pf = np.random.default_rng(3).standard_normal(nf).astype(np.float32) * np.exp(-np.arange(nf) / SR * 8) * 0.05
        return np.concatenate([out, pf]).astype(np.float32)
    if tur == "moo":        # inek: alçak, uzun, burnundan "mööööö"
        tt = np.arange(int(1.4 * SR)) / SR
        f0 = 130 * (1 + 0.12 * np.sin(np.pi * tt / tt[-1])) * (1 - 0.15 * tt / tt[-1])
        faz = 2 * np.pi * np.cumsum(f0) / SR
        ses = np.sin(faz) + 0.7 * np.sin(2 * faz) + 0.45 * np.sin(3 * faz) + 0.25 * np.sin(4 * faz)
        ses *= np.minimum(1, tt / 0.15) * np.minimum(1, (tt[-1] - tt) / 0.3)
        return (ses * 0.09).astype(np.float32)
    if tur == "vak":        # ördek: iki kez genizden "vak vak" (yassı, vızıltılı)
        out = np.zeros(int(0.9 * SR), np.float32)
        for bas in (0.0, 0.32):
            tt = np.arange(int(0.2 * SR)) / SR
            f0 = 330 * (1 - 0.15 * tt / tt[-1])
            faz = 2 * np.pi * np.cumsum(f0) / SR
            ses = np.sign(np.sin(faz)) * 0.5 + np.sin(3 * faz) * 0.5 + np.sin(5 * faz) * 0.4
            ses *= np.minimum(1, tt / 0.01) * np.minimum(1, (tt[-1] - tt) / 0.05)
            out[int(bas * SR):int(bas * SR) + len(tt)] += ses * 0.1
        return out.astype(np.float32)
    if tur == "mee":        # kuzu: titrek "meeee" (hızlı titreşen, hafif genizden)
        tt = np.arange(int(0.9 * SR)) / SR
        f0 = 520 * (1 + 0.04 * np.sin(2 * np.pi * 14 * tt)) * (1 - 0.1 * tt / tt[-1])
        faz = 2 * np.pi * np.cumsum(f0) / SR
        ses = (np.sin(faz) + 0.6 * np.sin(2 * faz) + 0.3 * np.sin(3 * faz)) * (0.6 + 0.4 * np.sin(2 * np.pi * 14 * tt))
        ses *= np.minimum(1, tt / 0.05) * np.minimum(1, (tt[-1] - tt) / 0.15)
        return (ses * 0.14).astype(np.float32)
    if tur == "gidak":      # tavuk: "gıt gıt gıt gıdaaak" (kısa kesik vuruşlar, sonda uzayan yükselen ses)
        out = np.zeros(int(1.3 * SR), np.float32)
        for bas, uz_, f in ((0.0, 0.08, 620), (0.16, 0.08, 640), (0.32, 0.08, 610), (0.5, 0.42, 780)):
            tt = np.arange(int(uz_ * SR)) / SR
            f0 = f * (1 + (0.35 * tt / tt[-1] if uz_ > 0.2 else 0))
            faz = 2 * np.pi * np.cumsum(f0) / SR
            ses = (np.sign(np.sin(faz)) * 0.4 + np.sin(faz) + 0.5 * np.sin(3 * faz)) * np.sin(np.pi * tt / tt[-1]) ** 0.5
            s0 = int(bas * SR)
            out[s0:s0 + len(tt)] += ses * 0.18
        return out.astype(np.float32)
    if tur == "marti":      # martı: iki kez çatlak, inen "kaaa-kaa" çığlığı
        rng = np.random.default_rng(23)
        out = np.zeros(int(1.2 * SR), np.float32)
        for bas, uz_ in ((0.0, 0.32), (0.42, 0.22)):
            tt = np.arange(int(uz_ * SR)) / SR
            f0 = 1350 * (1 - 0.3 * tt / tt[-1])
            faz = 2 * np.pi * np.cumsum(f0) / SR
            ses = (np.sign(np.sin(faz)) * 0.35 + np.sin(faz) + 0.3 * np.sin(2 * faz)) * np.sin(np.pi * tt / tt[-1]) ** 0.6
            ses += _bant(rng.standard_normal(len(tt)).astype(np.float32), 1500, 5000) * 0.15
            s0 = int(bas * SR)
            out[s0:s0 + len(tt)] += ses * 0.22
        return out.astype(np.float32)
    if tur == "cik":        # güvercin/kuş: iki kısa, tiz "cik cik" ve hafif kanat pırpırı
        out = np.zeros(int(0.9 * SR), np.float32)
        tt = np.arange(int(0.09 * SR)) / SR
        cik = np.sin(2 * np.pi * (3200 + 2600 * tt / 0.09) * tt) * np.sin(np.pi * tt / 0.09) * 0.3
        for bas in (0.0, 0.16):
            s0 = int(bas * SR)
            out[s0:s0 + len(cik)] += cik
        rng = np.random.default_rng(19)
        tp = np.arange(int(0.35 * SR)) / SR
        pir = _bant(rng.standard_normal(len(tp)).astype(np.float32), 300, 2500) \
            * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 14 * tp))) * np.sin(np.pi * tp / 0.35) * 0.12
        out[int(0.45 * SR):int(0.45 * SR) + len(pir)] += pir
        return out.astype(np.float32)
    if tur == "horlama":    # horlama: iki kez hırıltılı nefes alış + ıslıklı veriş (komik, alçak sesle)
        rng = np.random.default_rng(17)
        out = np.zeros(int(4.4 * SR), np.float32)
        for bas in (0.2, 2.4):
            tt = np.arange(int(1.1 * SR)) / SR
            hir = _bant(rng.standard_normal(len(tt)).astype(np.float32), 60, 400) \
                * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 28 * tt))) * np.sin(np.pi * tt / 1.1) ** 1.2
            s0 = int(bas * SR)
            out[s0:s0 + len(tt)] += hir * 0.6
            tv = np.arange(int(0.8 * SR)) / SR
            isl = (np.sin(2 * np.pi * (700 - 250 * tv / 0.8) * tv) * 0.15
                   + _bant(rng.standard_normal(len(tv)).astype(np.float32), 500, 3000) * 0.2) * np.sin(np.pi * tv / 0.8)
            v0 = s0 + len(tt) + int(0.1 * SR)
            out[v0:v0 + len(tv)] += isl[: max(0, len(out) - v0)]
        return (out / max(1e-6, np.abs(out).max()) * 0.3).astype(np.float32)
    if tur == "esneme":     # esneme: uzun, alçalan "haaaah" (nefesli, sesli)
        rng = np.random.default_rng(13)
        tt = np.arange(int(1.4 * SR)) / SR
        zarf = np.sin(np.pi * np.clip(tt / 1.4, 0, 1)) ** 1.5
        f = 330 - 150 * tt / 1.4
        faz = 2 * np.pi * np.cumsum(f) / SR
        ses = (np.sin(faz) + 0.5 * np.sin(2 * faz) + 0.25 * np.sin(3 * faz)) * 0.25
        nefes = _bant(rng.standard_normal(len(tt)).astype(np.float32), 400, 2500) * 0.35
        out = (ses + nefes) * zarf
        return (out / max(1e-6, np.abs(out).max()) * 0.35).astype(np.float32)
    if tur == "fisek":      # havai fişekler: ıslık, patlama, çıtırtı (üç kez, uzaktan)
        rng = np.random.default_rng(11)
        out = np.zeros(int(3.0 * SR), np.float32)
        for k, (bas, ton) in enumerate(((0.0, 1.0), (0.9, 0.8), (1.6, 0.9))):
            tt = np.arange(int(0.45 * SR)) / SR
            islik = np.sin(2 * np.pi * (900 + 1400 * tt) * tt) * np.clip(tt / 0.05, 0, 1) * 0.06
            s0 = int(bas * SR)
            out[s0:s0 + len(tt)] += islik.astype(np.float32)
            p0 = s0 + len(tt)
            tp = np.arange(int(0.9 * SR)) / SR
            pat = _bant(rng.standard_normal(len(tp)).astype(np.float32), 40, 900) * np.exp(-tp * 9) * 0.5 * ton
            cit = np.zeros(len(tp), np.float32)
            for c_ in rng.uniform(0.08, 0.8, 30):
                c0 = int(c_ * SR)
                uz = int(0.006 * SR)
                cit[c0:c0 + uz] += rng.standard_normal(min(uz, len(tp) - c0)).astype(np.float32) * 0.12
            seg = pat + cit
            out[p0:p0 + len(seg)] += seg[: max(0, len(out) - p0)]
        return (out / max(1e-6, np.abs(out).max()) * 0.45).astype(np.float32)
    if tur == "gok":        # gök gürültüsü: önce sert çatırtı, sonra uzun, yuvarlanan alçak gümbürtü
        rng = np.random.default_rng(9)
        tt = np.arange(int(3.2 * SR)) / SR
        catir = _bant(rng.standard_normal(len(tt)).astype(np.float32), 600, 5000) * np.exp(-tt * 14) * 0.5
        gumbur = _bant(rng.standard_normal(len(tt)).astype(np.float32), 25, 160) \
            * (np.clip(tt / 0.15, 0, 1) * np.exp(-tt * 1.1)) * (0.75 + 0.25 * np.sin(2 * np.pi * 2.3 * tt))
        out = catir * 0.4 + gumbur * 0.6
        return (out / max(1e-6, np.abs(out).max()) * 0.5).astype(np.float32)
    if tur == "kapi":       # tak tak tak
        out = np.zeros(int(0.9 * SR), np.float32)
        tt = np.arange(int(0.12 * SR)) / SR
        vur = (np.sin(2 * np.pi * 140 * tt) * 0.6 + np.random.default_rng(2).standard_normal(len(tt)) * 0.3) * np.exp(-tt * 45)
        for k in (0.0, 0.22, 0.44):
            s0 = int(k * SR)
            out[s0:s0 + len(vur)] += vur
        return out
    if tur == "nefes":      # şaşkınlık nefesi "hıh!"
        tt = np.arange(int(0.45 * SR)) / SR
        g = _bant(np.random.default_rng(3).standard_normal(len(tt)).astype(np.float32), 700, 3500)
        return (g * np.sin(np.pi * np.clip(tt / 0.45, 0, 1)) ** 0.6 * np.exp(-tt * 3) * 0.6).astype(np.float32)
    if tur == "kagit":      # kâğıt açılması: iki kısa, kuru hışırtı
        rng = np.random.default_rng(7)
        out = np.zeros(int(0.7 * SR), np.float32)
        for bas, uz in ((0.0, 0.16), (0.24, 0.22)):
            m = int(uz * SR)
            tt = np.arange(m) / SR
            zarf = np.sin(np.pi * tt / tt[-1]) ** 1.5 * (0.6 + 0.4 * rng.random(m))
            g = _bant(rng.standard_normal(m).astype(np.float32), 1500, 7000) * zarf * 0.14
            out[int(bas * SR):int(bas * SR) + m] += g.astype(np.float32)
        return out
    if tur == "haber":      # haber jeneriği: alçak vuruş + yükselen üç parlak nota
        out = np.zeros(int(1.3 * SR), np.float32)
        tt = np.arange(int(0.5 * SR)) / SR
        out[: len(tt)] += (np.sin(2 * np.pi * 65 * tt) * np.exp(-tt * 7) * 0.15).astype(np.float32)
        for k, fr in ((0.0, 784.0), (0.13, 988.0), (0.26, 1175.0)):
            nota = (np.sin(2 * np.pi * fr * tt) + 0.35 * np.sin(4 * np.pi * fr * tt)) * np.exp(-tt * 6) * 0.09
            s0 = int(k * SR)
            out[s0:s0 + len(nota)] += nota[: len(out) - s0].astype(np.float32)
        return out
    if tur == "boing":      # çizgi film şaşkınlığı: perdesi hızla fırlayıp titreyerek inen yaylı "boyiiing"
        tt = np.arange(int(0.42 * SR)) / SR
        fr = 260 + 520 * np.exp(-tt * 9) * (1 + 0.12 * np.sin(2 * np.pi * 22 * tt))
        faz = 2 * np.pi * np.cumsum(fr) / SR
        out = (np.sin(faz) + 0.35 * np.sin(2 * faz)) * np.minimum(1.0, tt * 200) * np.exp(-tt * 6.5) * 0.12
        return out.astype(np.float32)
    if tur == "duduk":      # tren kalkarken uzun, iki kademeli tren düdüğü (akor)
        tt = np.arange(int(1.4 * SR)) / SR
        zarf = np.minimum(1.0, tt / 0.06) * np.clip((tt[-1] - tt) / 0.35, 0, 1)
        out = np.zeros(len(tt))
        for fr in (277.2, 349.2, 415.3):
            faz = 2 * np.pi * fr * tt * (1 + 0.003 * np.sin(2 * np.pi * 5 * tt))
            out += np.sin(faz) + 0.45 * np.sin(2 * faz) + 0.2 * np.sin(3 * faz)
        out = _bant((out * zarf).astype(np.float32), 200, 3000) * 0.085
        return out.astype(np.float32)
    if tur == "sus":        # "şşşt": dudaktan çıkan, yükselip alçalan yumuşak hışırtı
        tt = np.arange(int(0.9 * SR)) / SR
        rng = np.random.default_rng(3)
        g = _bant(rng.standard_normal(len(tt)).astype(np.float32), 2200, 6500)
        zarf = np.minimum(1.0, tt / 0.12) * np.clip((tt[-1] - tt) / 0.25, 0, 1) * (0.85 + 0.15 * np.sin(2 * np.pi * 3 * tt))
        out = g / (np.abs(g).max() + 1e-9) * zarf * 0.07
        return out.astype(np.float32)
    if tur == "kirilma":    # kalp kırılması: kuru çatırtı + aşağı inen, yavaş iki hüzünlü nota
        out = np.zeros(int(1.6 * SR), np.float32)
        rng = np.random.default_rng(5)
        tc = np.arange(int(0.12 * SR)) / SR
        cat = rng.standard_normal(len(tc)) * np.exp(-tc * 45) * (1 + (rng.random(len(tc)) > 0.97) * 3)
        cat = _bant(cat.astype(np.float32), 1500, 9000)
        out[: len(cat)] += cat / (np.abs(cat).max() + 1e-9) * 0.12
        tt = np.arange(int(0.7 * SR)) / SR
        for k, fr in ((0.2, 659.3), (0.6, 523.3)):
            nota = (np.sin(2 * np.pi * fr * tt) + 0.3 * np.sin(4 * np.pi * fr * tt)) * np.minimum(1.0, tt * 60) * np.exp(-tt * 3.2) * 0.06
            s0 = int(k * SR)
            out[s0:s0 + len(nota)] += nota[: len(out) - s0].astype(np.float32)
        return out
    if tur == "tiktak":     # saat: iki saniye boyunca sırayla tik / tak
        out = np.zeros(int(2.3 * SR), np.float32)
        tt = np.arange(int(0.03 * SR)) / SR
        for k in range(5):
            fr = 3200.0 if k % 2 == 0 else 2500.0
            tik = (np.sin(2 * np.pi * fr * tt) * np.exp(-tt * 260)).astype(np.float32) * 0.09
            s0 = int(k * 0.5 * SR)
            out[s0:s0 + len(tik)] += tik[: len(out) - s0]
        return out
    if tur == "deklansor":  # telefon kamerası deklanşörü: iki hızlı mekanik tık + kısa hışırtı
        out = np.zeros(int(0.35 * SR), np.float32)
        rng = np.random.default_rng(11)
        for k, gu in ((0.0, 1.0), (0.085, 0.7)):
            tt = np.arange(int(0.06 * SR)) / SR
            tik = (rng.standard_normal(len(tt)) * 0.6 + np.sin(2 * np.pi * 2300 * tt)) * np.exp(-tt * 120) * 0.11 * gu
            s0 = int(k * SR)
            b_ = _bant(tik.astype(np.float32), 800, 7000)
            out[s0:s0 + len(tik)] += (b_ / (np.abs(b_).max() + 1e-9) * 0.13 * gu)[: len(out) - s0]
        return out
    if tur == "ding":       # fikir ampulü yanınca parlak, çınlayan tek zil "ding!"
        tt = np.arange(int(0.8 * SR)) / SR
        out = np.zeros(len(tt))
        for fr, gu, sn in ((1760.0, 1.0, 5.0), (4420.0, 0.35, 9.0), (2650.0, 0.18, 7.0), (880.0, 0.25, 4.0)):
            out += gu * np.sin(2 * np.pi * fr * tt) * np.exp(-tt * sn)
        out *= np.minimum(1.0, tt * 400) * 0.075
        return out.astype(np.float32)
    if tur == "parilti":    # sinsi bakış: gözde yıldız parlarken kısa, metalik "çiiling"
        tt = np.arange(int(0.6 * SR)) / SR
        out = np.zeros(len(tt))
        for fr, gu in ((3136.0, 1.0), (4186.0, 0.55), (5274.0, 0.3)):
            out += gu * np.sin(2 * np.pi * fr * tt * (1 + 0.004 * np.sin(2 * np.pi * 14 * tt)))
        out *= np.minimum(1.0, tt * 300) * np.exp(-tt * 6) * 0.05
        return out.astype(np.float32)
    if tur == "pirilti":    # aşık / büyülenme: yükselen, ışıltılı dört nota
        out = np.zeros(int(0.9 * SR), np.float32)
        for k, fr in enumerate((1318.5, 1568.0, 1975.5, 2637.0)):
            tt = np.arange(int(0.5 * SR)) / SR
            nota = (np.sin(2 * np.pi * fr * tt) + 0.25 * np.sin(6 * np.pi * fr * tt)) * np.exp(-tt * 7) * 0.07
            s0 = int(k * 0.09 * SR)
            out[s0:s0 + len(nota)] += nota[: len(out) - s0].astype(np.float32)
        return out
    if tur == "mesaj":      # mesaj geldi: kısa, parlak iki notalı "di-ding"
        out = np.zeros(int(0.6 * SR), np.float32)
        for k, fr in ((0.0, 1568.0), (0.11, 2093.0)):
            tt = np.arange(int(0.45 * SR)) / SR
            nota = (np.sin(2 * np.pi * fr * tt) + 0.3 * np.sin(4 * np.pi * fr * tt)) * np.exp(-tt * 9) * 0.16
            s0 = int(k * SR)
            out[s0:s0 + len(nota)] += nota[: len(out) - s0].astype(np.float32)
        return out
    if tur == "telefon":    # zil: iki ton, iki kez
        out = np.zeros(int(2.2 * SR), np.float32)
        tt = np.arange(int(0.8 * SR)) / SR
        zil = (np.sin(2 * np.pi * 1300 * tt) + np.sin(2 * np.pi * 1650 * tt)) * (np.sin(2 * np.pi * 20 * tt) > 0) * 0.08
        for k in (0.0, 1.2):
            s0 = int(k * SR)
            out[s0:s0 + len(zil)] += zil[: len(out) - s0]
        return out
    if tur == "adim":       # koşan/yürüyen ayak sesleri: tok "tap tap" (sağ-sol biraz farklı)
        out = np.zeros(int(1.6 * SR), np.float32)
        tt = np.arange(int(0.09 * SR)) / SR
        rng = np.random.default_rng(6)
        for i, k in enumerate(np.arange(0.0, 1.5, 0.21)):
            vur = (np.sin(2 * np.pi * (95 + 18 * (i % 2)) * tt) * 0.5
                   + _bant(rng.standard_normal(len(tt)).astype(np.float32), 300, 2500) * 0.25) * np.exp(-tt * 55)
            s0 = int(k * SR)
            out[s0:s0 + len(vur)] += vur * (0.6 + 0.4 * min(1.0, k / 0.4))
        return out
    if tur == "dans":       # dans ritmi: 120 vuruş / dakika, kick + el çırpma + hi-hat, iki ölçü
        out = np.zeros(int(4.2 * SR), np.float32)
        rng = np.random.default_rng(7)
        tk = np.arange(int(0.25 * SR)) / SR
        kick = (np.sin(2 * np.pi * (55 + 90 * np.exp(-tk * 30)) * tk) * np.exp(-tk * 14)).astype(np.float32)
        th = np.arange(int(0.05 * SR)) / SR
        hat = (rng.standard_normal(len(th)) * np.exp(-th * 90)).astype(np.float32)
        tc = np.arange(int(0.15 * SR)) / SR
        clap = (rng.standard_normal(len(tc)) * np.exp(-tc * 28)).astype(np.float32)
        for b_ in range(16):                                    # sekizlikler
            s0 = int(b_ * 0.25 * SR)
            if b_ % 2 == 0:
                out[s0:s0 + len(kick)] += kick[: len(out) - s0] * 0.16
            if b_ % 4 == 2:
                out[s0:s0 + len(clap)] += clap[: len(out) - s0] * 0.05
            out[s0:s0 + len(hat)] += hat[: len(out) - s0] * (0.03 if b_ % 2 else 0.018)
        kenar = int(0.4 * SR)
        out[-kenar:] *= np.linspace(1, 0, kenar).astype(np.float32)
        return out
    if tur == "alkis":      # alkış: çok sayıda kısa, parlak el çırpması; kabarıp söner
        sure = 2.2
        out = np.zeros(int(sure * SR), np.float32)
        rng = np.random.default_rng(7)
        tt = np.arange(int(0.03 * SR)) / SR
        for k in rng.uniform(0, sure - 0.05, 260):
            vur = _bant(rng.standard_normal(len(tt)).astype(np.float32), 900 + rng.uniform(0, 900), 5500)
            vur *= np.exp(-tt * 160) * rng.uniform(0.3, 1.0)
            s0 = int(k * SR)
            out[s0:s0 + len(vur)] += vur
        z = np.arange(len(out)) / SR
        out *= np.clip(z / 0.25, 0, 1) * np.clip((sure - z) / 0.7, 0, 1) * 0.55
        return out.astype(np.float32)
    if tur == "cam":        # cam kırılması: sert vuruş + dağılan tiz şıngırtılar
        out = np.zeros(int(1.2 * SR), np.float32)
        rng = np.random.default_rng(8)
        tt = np.arange(len(out)) / SR
        out += _bant(rng.standard_normal(len(out)).astype(np.float32), 2500, 9000) * np.exp(-tt * 9) * 0.35
        for k in rng.uniform(0.02, 0.9, 30):
            f = rng.uniform(2500, 6000)
            t2 = np.arange(int(0.12 * SR)) / SR
            s0 = int(k * SR)
            out[s0:s0 + len(t2)] += (np.sin(2 * np.pi * f * t2) * np.exp(-t2 * 40) * 0.08)[: len(out) - s0]
        return out
    if tur == "ofli":       # kalabalığın "ooo"su: birkaç sesli, aşağı kayan perdeli insan sesi
        sure = 1.4
        tt = np.arange(int(sure * SR)) / SR
        rng = np.random.default_rng(9)
        out = np.zeros(len(tt), np.float32)
        for _ in range(9):
            f0 = rng.uniform(150, 320)
            frek = f0 * (1.08 - 0.16 * tt / sure)
            faz = 2 * np.pi * np.cumsum(frek) / SR + rng.uniform(0, 6)
            ses = sum(np.sin(faz * h) / h for h in (1, 2, 3, 4))
            out += _bant(ses.astype(np.float32), 250, 1100) * rng.uniform(0.5, 1.0)
        out *= np.clip(tt / 0.2, 0, 1) * np.clip((sure - tt) / 0.6, 0, 1)
        return (out / max(1e-6, float(np.abs(out).max())) * 0.3).astype(np.float32)
    if tur == "havlama":    # köpek: iki kısa "hav hav" (perdesi düşen, gırtlaklı)
        out = np.zeros(int(0.75 * SR), np.float32)
        rng = np.random.default_rng(10)
        tt = np.arange(int(0.17 * SR)) / SR
        for k, f0 in ((0.0, 520), (0.3, 470)):
            frek = f0 * (1.25 - 0.55 * tt / tt[-1])
            faz = 2 * np.pi * np.cumsum(frek) / SR
            ses = sum(np.sin(faz * h) / h ** 0.7 for h in range(1, 7)) + rng.standard_normal(len(tt)) * 0.6
            ses = _bant(ses.astype(np.float32), 350, 2600) * np.clip(tt / 0.015, 0, 1) * np.exp(-tt * 14)
            s0 = int(k * SR)
            out[s0:s0 + len(ses)] += ses * 0.45
        return out
    if tur == "miyav":      # kedi: "miyaav" (perdesi yükselip inen, burundan)
        sure = 0.7
        tt = np.arange(int(sure * SR)) / SR
        u = tt / sure
        frek = 560 + 300 * np.sin(np.pi * np.clip(u * 1.2, 0, 1)) - 120 * u
        faz = 2 * np.pi * np.cumsum(frek) / SR
        ses = sum(np.sin(faz * h) * (0.9 ** h) for h in range(1, 9))
        ses = _bant(ses.astype(np.float32), 450, 4200)
        zarf = np.clip(u / 0.08, 0, 1) * np.clip((1 - u) / 0.35, 0, 1) * (1 + 0.15 * np.sin(tt * 38))
        return (ses * zarf * 0.32).astype(np.float32)
    # para sesi "çiling"
    return (sum(np.sin(2 * np.pi * f * t) for f in (1568, 2093, 2637)) * np.exp(-t * 7) * 0.12).astype(np.float32)


def _cekim_plani(sahneler, parcalar, kart_bas):
    """Her sahneyi cümle/virgüllerden 1-2 sn'lik çekimlere böl, kamera açısını değiştir:
    geniş -> konuşanın yakını -> diğerinin yakını ... / tek kişide yakın -> çok yakın -> yandan."""
    out = []
    for i, (sh, (bas, _x, kel)) in enumerate(zip(sahneler, parcalar)):
        n = len(sh.get("kisiler", []))
        sinir = [0.0]
        son = 0.0
        for kb, ke, k in kel:
            if (k.endswith((".", "!", "?", "…", ":")) and ke - son > 0.9) or (k.endswith(",") and ke - son > 1.4) \
                    or ke - son > 2.0:
                sinir.append(ke + 0.05)
                son = ke
        bitis = (parcalar[i + 1][0] if i + 1 < len(parcalar) else kart_bas) - bas
        sinir = [x for x in sinir if x < bitis - 0.6]
        if n <= 1:
            dongu = [("yakin", 0), ("cok_yakin", 0), ("yakin_kayik", 0)]
            if sh.get("kamera") == "genis":
                dongu = [("genis", 0)] + dongu
        else:
            ids = [k["id"] for k in sh["kisiler"]]
            kon = ids.index(sh["konusan"]) if sh.get("konusan") in ids else 0
            dongu = [("genis", 0), ("yakin", kon), ("genis", 0), ("yakin", (kon + 1) % n)]
            if sh.get("kamera") == "yakin":
                dongu = dongu[1:] + dongu[:1]
        # mekân değişti: önce uzaktan, ortam görünsün (ilk sahne hariç: açılış yakın ve çarpıcı olmalı)
        yeni_yer = i > 0 and sh.get("yer") != sahneler[i - 1].get("yer")
        if yeni_yer and len(sinir) >= 2:
            dongu = [("uzak", 0)] + dongu
        # yeni sahne bir öncekiyle aynı kadrajla (aynı mod, aynı kişi) açılmasın: kesme fark edilsin
        ofs = 0
        while out and ofs < len(dongu) - 1 and dongu[ofs] == tuple(out[-1][2:4]):
            ofs += 1
        gid, git_an = None, None
        if sh.get("hareket") == "gitme" and n >= 2:        # giden kadrajdan çıkınca yakın çekim kalanı göstersin
            kis = sh["kisiler"]
            gid = next((j for j, k in enumerate(kis) if k.get("ifade") in ("kizgin", "ofke", "uzgun", "aglama", "ciddi")), 0)
            git_an = max(0.5, min(bitis, 3.2) * 0.35) + 0.6
        elif sh.get("hareket") == "bayilma" and n >= 2:    # yere düşen kadraj dışında kalır: yakın çekim yanındakine
            kis = sh["kisiler"]
            gid = next((j for j, k in enumerate(kis) if k.get("ifade") in ("sok", "saskin", "korku", "aglama", "uzgun")), 0)
            git_an = BAYILMA_AN - 0.2
        for j, x in enumerate(sinir):
            mod, odak = dongu[(j + ofs) % len(dongu)]
            if gid is not None and x >= git_an and odak == gid and mod != "genis":
                odak = (gid + 1) % n
            out.append((bas + x, i, mod, odak))
    return out


def _bgra(im) -> np.ndarray:
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


def _bindir(img: np.ndarray, bgra: np.ndarray, x0: int, y0: int, alfa: float = 1.0) -> None:
    """BGRA resmi sol üst köşesi (x0, y0) olacak şekilde, saydamlıkla bindir."""
    h, w = bgra.shape[:2]
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if ax0 >= ax1 or ay0 >= ay1 or alfa <= 0:
        return
    import cv2
    p = bgra[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
    a = p[:, :, 3].astype(np.float32) * (alfa / 255)
    img[ay0:ay1, ax0:ax1] = cv2.blendLinear(np.ascontiguousarray(img[ay0:ay1, ax0:ax1]),
                                            np.ascontiguousarray(p[:, :, :3]), 1 - a, a)   # ~3 kat hızlı


def _cumle_harfi(m: str) -> str:
    m = m.strip()
    return (buyuk(m[0]) + m[1:]) if m else m


@lru_cache(maxsize=32)
def _soru_resmi(soru: str) -> np.ndarray:
    from PIL import Image, ImageDraw
    from .hikaye import _font
    satir = _satirlara_bol(soru, 20)
    boy = 80
    f = _font(boy)
    olc = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    while boy > 50 and max(olc.textlength(st, font=f) for st in satir) + 20 > W - 70:   # geniş harfler taşmasın
        boy -= 4
        f = _font(boy)
    ara = int(boy * 1.375)
    im = Image.new("RGBA", (W, ara * len(satir) + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for j, st in enumerate(satir):
        d.text((W / 2, 20 + j * ara + ara // 2 - 5), st, font=f, anchor="mm", fill=(255, 255, 255, 255),
               stroke_width=10, stroke_fill=(10, 10, 18, 255))
    return _bgra(im)


@lru_cache(maxsize=32)
def _secenek_resmi(harf: str, metin: str, renk: tuple) -> np.ndarray:
    """Beyaz yuvarlak köşeli kart, solda renkli harf rozeti, koyu yazı (cümle düzeni), altında yumuşak gölge."""
    from PIL import Image, ImageDraw, ImageFilter
    from .hikaye import _font, _secenek_satirlari
    f = _font(52)
    satir = _secenek_satirlari(metin, 22)
    gw, gh = 940, max(176, 66 * len(satir) + 74)
    pay = 30
    im = Image.new("RGBA", (gw + 2 * pay, gh + 2 * pay), (0, 0, 0, 0))
    gol = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(gol).rounded_rectangle((pay, pay + 12, pay + gw, pay + gh + 12), 40, fill=(0, 0, 0, 140))
    im.alpha_composite(gol.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(im)
    r = tuple(renk[::-1])
    d.rounded_rectangle((pay, pay, pay + gw, pay + gh), 40, fill=(255, 255, 255, 250))
    d.rounded_rectangle((pay, pay, pay + 26, pay + gh), 13, fill=r + (255,))         # sol renk şeridi
    cx, cy = pay + 112, pay + gh // 2
    d.ellipse((cx - 60, cy - 60, cx + 60, cy + 60), fill=r + (255,))
    d.text((cx, cy + 2), harf, font=_font(84), anchor="mm", fill=(255, 255, 255, 255))
    for k, st in enumerate(satir):
        d.text((pay + 205, cy + (k - (len(satir) - 1) / 2) * 66), st, font=f, anchor="lm", fill=(28, 28, 38, 255))
    return _bgra(im)


def secim_karti(img, t: float, kart_bas: float, b: dict, dil: str, sonraki: str = ""):
    """Bölüm sonu A/B kartı (yeni): sahne arkada bulanıklaşıp kararır; soru yukarıda, iki temiz kart sırayla
    aşağıdan kayarak gelir; altında 'yorumlara A ya da B yaz'. Hepsi Instagram'ın alt yazılarının üstünde kalır."""
    import cv2
    u = t - kart_bas
    ku = min(1.0, u / 0.3)
    k = int(1 + 30 * ku) | 1
    arka = cv2.GaussianBlur(img, (k, k), 0) if k > 1 else img
    img = cv2.addWeighted(arka, 1 - 0.45 * ku, np.zeros_like(img), 0.45 * ku, 0)

    def yumusak(v):
        v = min(1.0, max(0.0, v))
        return 1 - (1 - v) ** 3
    sr = _soru_resmi(buyuk(b["soru"]) if dil == "tr" else b["soru"].upper())
    g = yumusak(u / 0.3)
    _bindir(img, sr, 0, int(470 - sr.shape[0] / 2 + 40 * (1 - g)), g)
    y = 470 + sr.shape[0] // 2 + 40
    for j, (harf, metin, renk) in enumerate((("A", b["a"], (30, 175, 255)), ("B", b["b"], (220, 80, 160)))):
        g = yumusak((u - 0.25 - 0.3 * j) / 0.3)
        kr = _secenek_resmi(harf, _cumle_harfi(metin), renk)
        if g > 0:
            nab = 1 + 0.015 * math.sin((t + j) * 5) * g
            kr_ = cv2.resize(kr, None, fx=nab, fy=nab, interpolation=cv2.INTER_LINEAR) if abs(nab - 1) > 0.002 else kr
            _bindir(img, kr_, (W - kr_.shape[1]) // 2, int(y + 160 * (1 - g)), g)
        y += kr.shape[0] - 10
    if u > 0.9:
        nab = 0.5 + 0.5 * math.sin(t * 6)
        _pil_yaz(img, [(YAZI[dil]["yorum"], (255, int(205 + 50 * nab), 40))], min(1470, y + 70), 64, 10)
    takip = (f"BÖLÜM {sonraki} İÇİN TAKİP ET" if dil == "tr" else f"FOLLOW FOR PART {sonraki}") if sonraki else ""
    if sonraki and b.get("son"):        # dizinin son bölümü: yeni hikâye için
        takip = "YENİ HİKAYE İÇİN TAKİP ET" if dil == "tr" else "FOLLOW FOR THE NEXT STORY"
    if u > 1.4:      # DM paylaşımı Instagram'da en güçlü sinyal: arkadaşına sorsun; sonra "takip et" (dizi izleyicisi)
        gec = min(1.0, max(0.0, (u - TAKIP_BAS) / 0.25)) if takip else 0.0
        yy = min(1550, y + 160)
        if gec < 1:
            kat = img.copy()
            _pil_yaz(kat, [(YAZI[dil]["gonder"], (255, 255, 255))], yy, 42, 7)
            img = cv2.addWeighted(kat, 1 - gec, img, gec, 0) if gec > 0 else kat
        if gec > 0:
            kat = img.copy()
            _pil_yaz(kat, [(takip, (120, 205, 255))], yy, int(48 + 4 * max(0.0, math.sin((u - TAKIP_BAS) * 5))), 8)
            img = cv2.addWeighted(kat, gec, img, 1 - gec, 0) if gec < 1 else kat
    return img


TAKIP_BAS = 3.3     # A/B kartında "arkadaşına gönder" yazısı bu saniyeden sonra "Bölüm N için takip et"e döner


def bilgi_karti(img, t: float, kart_bas: float, b: dict, dil: str):
    """Bilgi videosu sonu: soru büyük, altında 'yorumlara yaz' ve 'takip et'."""
    import cv2
    ku = min(1.0, (t - kart_bas) / 0.25)
    img = cv2.addWeighted(img, 1 - 0.4 * ku, np.zeros_like(img), 0.4 * ku, 0)
    satirlar = _satirlara_bol(buyuk(b["soru"]) if dil == "tr" else b["soru"].upper(), 16)
    for j, st in enumerate(satirlar):
        _pil_yaz(img, [(st, (255, 255, 255))], int(640 + j * 120 - 40 * (1 - ku)), 100, 12)
    if t - kart_bas > 0.4:
        y = 700 + len(satirlar) * 120
        _pil_yaz(img, [("YORUMLARA YAZ" if dil == "tr" else "COMMENT BELOW", SARI)], y, 92, 11)
        if t - kart_bas > 0.9:
            _pil_yaz(img, [("BUNU BİLMEYEN ARKADAŞINA GÖNDER" if dil == "tr" else "SEND THIS TO A FRIEND", (255, 255, 255))],
                     y + 150, 70, 9)
    return img


def _satirlara_bol(metin: str, n: int) -> list:
    out, cur = [], ""
    for k in metin.split():
        if cur and len(cur) + 1 + len(k) > n:
            out.append(cur)
            cur = k
        else:
            cur = (cur + " " + k).strip()
    return out + ([cur] if cur else [])


def _kelime_gruplari(kelimeler: list) -> list:
    """Altyazı grupları: en fazla 2 kelime (ya da ~11 harf); noktalama grubu bitirir."""
    out, cur = [], []
    for kb, ke, k, i in kelimeler:
        if cur and (cur[-1][3] != i or len(cur) >= 2 or sum(len(x[2]) for x in cur) + len(k) > 11
                    or kb - cur[-1][1] > 0.25):      # durak varsa (cümle bitti) yeni grup: "adam Peki" gibi birleşmesin
            out.append(cur)
            cur = []
        cur.append((kb, ke, k, i))
        if k.endswith((".", "!", "?", ",", "…", ":")):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [(g[0][0], g[-1][1], [(kb, ke, k) for kb, ke, k, _i in g], g[0][3]) for g in out]


ALTYAZI_SARI = (255, 214, 40)


@lru_cache(maxsize=512)
def _altyazi_resmi(kelimeler: tuple, aktif: int, boy: int) -> np.ndarray:
    """Altyazı grubu (BGRA): söylenen kelime sarı, diğerleri beyaz; kalın siyah kenar + yumuşak gölge."""
    from PIL import Image, ImageDraw, ImageFilter
    from .hikaye import _font
    f = _font(boy)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    bosluk = d0.textlength(" ", font=f)
    gen = [d0.textlength(k, font=f) for k in kelimeler]
    while sum(gen) + bosluk * (len(gen) - 1) > 960 and boy > 50:
        boy -= 6
        f = _font(boy)
        bosluk = d0.textlength(" ", font=f)
        gen = [d0.textlength(k, font=f) for k in kelimeler]
    ken = max(8, boy // 7)
    pay = ken + 24
    Wt = int(sum(gen) + bosluk * (len(gen) - 1)) + 2 * pay
    Ht = int(boy * 1.45) + 2 * pay
    bb = d0.textbbox((0, 0), "".join(kelimeler), font=f, stroke_width=ken)
    ty = Ht / 2 - (bb[1] + bb[3]) / 2
    golge = Image.new("RGBA", (Wt, Ht), (0, 0, 0, 0))
    kat = Image.new("RGBA", (Wt, Ht), (0, 0, 0, 0))
    dg, dk = ImageDraw.Draw(golge), ImageDraw.Draw(kat)
    x = pay
    for i, (k, g) in enumerate(zip(kelimeler, gen)):
        renk = ALTYAZI_SARI if i == aktif else (255, 255, 255)
        dg.text((x + 5, ty + 9), k, font=f, fill=(0, 0, 0, 150), stroke_width=ken, stroke_fill=(0, 0, 0, 150))
        dk.text((x, ty), k, font=f, fill=renk + (255,), stroke_width=ken, stroke_fill=(12, 12, 16, 255))
        x += g + bosluk
    golge = golge.filter(ImageFilter.GaussianBlur(6))
    golge.alpha_composite(kat)
    a = np.array(golge)
    return np.ascontiguousarray(a[:, :, [2, 1, 0, 3]])


def altyazi_sinema(img: np.ndarray, grp: tuple, t: float, y: int, boy: int = 92) -> None:
    """Örnek videolardaki gibi: grup gelince hafif taşarak büyür (pop), söylenen kelime sarı yanar."""
    kel = grp[2]
    aktif = max((j for j, (kb, _ke, _k) in enumerate(kel) if kb - 0.03 <= t), default=0)
    u = min(1.0, max(0.0, (t - grp[0] + 0.03) / 0.14))
    v = u - 1
    olc = 1 + 2.2 * v ** 3 + 1.2 * v ** 2 if u < 1 else 1.0       # 0.0 -> 1.0 hafif taşarak
    olc = max(0.35, olc)
    kb_ = kel[aktif][0]
    zip_ = 0.06 * max(0.0, 1 - (t - kb_) / 0.12) if aktif > 0 else 0.0   # yeni kelime: küçük sıçrama
    _yapistir(img, _altyazi_resmi(tuple(k for _a, _b, k in kel), aktif, boy), W / 2, y, olc * (1 + zip_), 0)


@lru_cache(maxsize=1)
def _vinyet() -> np.ndarray:
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.hypot((x - W / 2) / (W * 0.75), (y - H * 0.48) / (H * 0.62))
    return np.clip(1.08 - 0.45 * d ** 2.2, 0.55, 1.0)[:, :, None]


SOK_VURUS = ((0.0, 1.03), (0.24, 1.06), (0.48, 1.11))    # "dan-dan-DAAN" notalarıyla kademeli yakınlaşma


def sok_yakinlik(dt: float) -> tuple[float, float, float]:
    """Ters köşe anında kamera: her notada bir kademe yakınlaşır, büyük notada sarsılır, sonra yavaşça geri açılır.
    Döner: (yakınlık, x kayması, y kayması) piksel."""
    if dt < 0 or dt > 2.0:
        return 1.0, 0.0, 0.0
    z = 1.0
    for bas, hedef in SOK_VURUS:
        if dt >= bas:
            onceki = z
            z = onceki + (hedef - onceki) * min(1.0, (dt - bas) / 0.05)
    if dt > 1.2:                                   # geri açıl
        u = min(1.0, (dt - 1.2) / 0.8)
        z = 1.0 + (z - 1.0) * (1 - u * u * (3 - 2 * u))
    dx = dy = 0.0
    if 0.48 <= dt < 1.0:                           # büyük notada sönümlü sarsıntı
        g = 11.0 * math.exp(-(dt - 0.48) * 6.0)
        dx, dy = g * math.sin(dt * 71.0), g * 0.7 * math.cos(dt * 53.0)
    return z, dx, dy


def sok_uygula(img: np.ndarray, dt: float) -> np.ndarray:
    z, dx, dy = sok_yakinlik(dt)
    if z <= 1.001 and not dx and not dy:
        return img
    import cv2
    m = np.float32([[z, 0, (1 - z) * W / 2 + dx], [0, z, (1 - z) * H * 0.45 + dy]])
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def _yakinlas(img: np.ndarray, z: float) -> np.ndarray:
    import cv2
    if z <= 1.001:
        return img.copy()
    cw, ch = int(W / z), int(H / z)
    x0, y0 = (W - cw) // 2, int((H - ch) * 0.45)
    return cv2.resize(img[y0:y0 + ch, x0:x0 + cw], (W, H), interpolation=cv2.INTER_LINEAR)


@lru_cache(maxsize=16)
def _nesne(tur: str) -> np.ndarray:
    """Sahneye giren eşya: para destesi, sözleşme, para çantası, telefon."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (520, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if tur == "para":
        for j in range(5):
            y = 300 - j * 34
            d.rounded_rectangle((40, y, 480, y + 90), radius=12, fill=(70, 160, 80, 255), outline=(25, 70, 30, 255), width=6)
            d.ellipse((215, y + 18, 305, y + 72), outline=(200, 240, 200, 255), width=6)
        d.rectangle((200, 150, 320, 390), fill=(240, 230, 200, 255), outline=(120, 100, 60, 255), width=5)
    elif tur == "pasta":
        d.rectangle((110, 230, 410, 380), fill=(245, 205, 220, 255), outline=(150, 70, 100, 255), width=6)
        d.rectangle((160, 150, 360, 235), fill=(250, 230, 238, 255), outline=(150, 70, 100, 255), width=6)
        for j in range(3):
            x = 200 + j * 60
            d.rectangle((x - 8, 80, x + 8, 150), fill=(90, 160, 240, 255))
            d.ellipse((x - 14, 40, x + 14, 85), fill=(255, 190, 80, 255))
    elif tur == "balon":
        for bx, by, renk in ((170, 120, (235, 60, 80)), (260, 80, (250, 200, 50)), (350, 125, (70, 150, 235))):
            d.line((bx, by + 95, 260, 405), fill=(240, 240, 240, 255), width=4)
            d.ellipse((bx - 70, by - 85, bx + 70, by + 85), fill=renk + (255,), outline=(40, 40, 50, 255), width=5)
            d.ellipse((bx - 40, by - 60, bx - 15, by - 20), fill=(255, 255, 255, 150))
    elif tur == "hediye":
        d.rectangle((90, 160, 430, 400), fill=(220, 50, 70, 255), outline=(110, 20, 30, 255), width=6)
        d.rectangle((70, 120, 450, 175), fill=(235, 70, 90, 255), outline=(110, 20, 30, 255), width=6)
        d.rectangle((235, 120, 285, 400), fill=(250, 210, 70, 255))
        d.ellipse((165, 50, 260, 125), outline=(250, 210, 70, 255), width=16)
        d.ellipse((260, 50, 355, 125), outline=(250, 210, 70, 255), width=16)
    elif tur == "cicek":
        for j, (fx, fy) in enumerate(((190, 110), (260, 70), (330, 110), (225, 170), (295, 170))):
            d.line((fx, fy, 260, 400), fill=(60, 140, 70, 255), width=8)
        for j, (fx, fy) in enumerate(((190, 110), (260, 70), (330, 110), (225, 170), (295, 170))):
            renk = [(230, 60, 90), (250, 240, 240), (250, 170, 60)][j % 3]
            d.ellipse((fx - 42, fy - 42, fx + 42, fy + 42), fill=renk + (255,), outline=(90, 30, 50, 255), width=4)
            d.ellipse((fx - 12, fy - 12, fx + 12, fy + 12), fill=(250, 210, 70, 255))
    elif tur in ("yuzuk", "anahtar"):
        if tur == "yuzuk":
            d.ellipse((150, 150, 370, 370), outline=(235, 195, 80, 255), width=26)
            d.polygon([(260, 60), (310, 120), (260, 175), (210, 120)], fill=(190, 230, 250, 255),
                      outline=(90, 140, 170, 255))
        else:
            d.ellipse((60, 140, 220, 300), outline=(225, 185, 70, 255), width=26)
            d.rectangle((210, 205, 460, 235), fill=(225, 185, 70, 255))
            for x in (380, 425):
                d.rectangle((x, 235, x + 22, 290), fill=(225, 185, 70, 255))
    elif tur == "kolye":
        d.rounded_rectangle((60, 90, 460, 380), radius=24, fill=(25, 35, 80, 255))
        d.arc((150, 60, 370, 330), 20, 160, fill=(235, 200, 90, 255), width=12)
        d.ellipse((235, 290, 285, 340), fill=(230, 60, 90, 255))
    elif tur in ("sozlesme", "zarf", "mektup", "fotograf", "bilet", "gunluk"):
        d.rectangle((90, 20, 430, 410), fill=(250, 250, 245, 255), outline=(60, 60, 60, 255), width=6)
        for j in range(8):
            d.line((130, 70 + j * 32, 390 - (j % 3) * 40, 70 + j * 32), fill=(120, 120, 130, 255), width=7)
        d.line((140, 360, 200, 330, 250, 370, 320, 335), fill=(30, 40, 160, 255), width=8)
    elif tur == "semsiye":       # açık şemsiye: koyu kırmızı kubbe, siyah sap, J kulp
        d.pieslice((40, 40, 480, 330), 180, 360, fill=(150, 30, 45, 255), outline=(70, 15, 20, 255), width=7)
        for x in (150, 260, 370):
            d.line((260, 50, x, 185), fill=(100, 20, 30, 255), width=5)
        d.line((260, 185, 260, 380), fill=(40, 40, 44, 255), width=12)
        d.arc((200, 340, 262, 410), 0, 180, fill=(60, 40, 30, 255), width=12)
    elif tur == "valiz":         # tekerlekli valiz: teleskop sap, petrol mavisi gövde, iki teker
        d.rectangle((230, 22, 248, 110), fill=(170, 175, 180, 255))
        d.rectangle((302, 22, 320, 110), fill=(170, 175, 180, 255))
        d.rounded_rectangle((215, 8, 335, 36), radius=10, fill=(30, 30, 34, 255))
        d.rounded_rectangle((140, 100, 410, 380), radius=32, fill=(40, 95, 110, 255), outline=(20, 50, 60, 255), width=7)
        for x in (215, 335):
            d.rectangle((x - 8, 128, x + 8, 352), fill=(30, 72, 84, 255))
        d.rectangle((392, 190, 420, 236), fill=(240, 200, 60, 255))
        for x in (185, 365):
            d.ellipse((x - 20, 374, x + 20, 414), fill=(25, 25, 28, 255))
    elif tur == "bebek":         # kundaktaki bebek: mavi battaniye, uykulu yüz, minik bere
        d.ellipse((60, 150, 470, 380), fill=(175, 205, 238, 255), outline=(90, 110, 140, 255), width=7)
        d.ellipse((200, 200, 440, 330), fill=(240, 240, 245, 255))
        d.ellipse((70, 120, 230, 280), fill=(246, 214, 190, 255), outline=(120, 90, 70, 255), width=6)
        d.chord((65, 95, 235, 215), 180, 360, fill=(175, 205, 238, 255), outline=(90, 110, 140, 255), width=6)
        for x in (115, 175):
            d.arc((x - 16, 190, x + 16, 214), 20, 160, fill=(60, 40, 35, 255), width=6)
        d.ellipse((95, 225, 120, 245), fill=(240, 160, 160, 255))
        d.ellipse((180, 225, 205, 245), fill=(240, 160, 160, 255))
    elif tur == "koli":          # karton koli: içinden saksı bitki, kupa ve çerçeve taşar
        d.rectangle((300, 120, 360, 250), fill=(230, 230, 235, 255), outline=(60, 60, 70, 255), width=5)
        d.ellipse((150, 40, 260, 150), fill=(70, 160, 80, 255), outline=(30, 80, 40, 255), width=5)
        d.rectangle((180, 140, 230, 200), fill=(200, 110, 60, 255), outline=(110, 60, 30, 255), width=5)
        d.rounded_rectangle((380, 150, 440, 215), radius=8, fill=(230, 80, 70, 255), outline=(120, 40, 35, 255), width=5)
        d.rectangle((60, 190, 460, 400), fill=(196, 150, 96, 255), outline=(110, 80, 45, 255), width=7)
        d.polygon([(60, 190), (20, 150), (150, 150), (170, 190)], fill=(176, 132, 82, 255), outline=(110, 80, 45, 255))
        d.polygon([(460, 190), (500, 150), (370, 150), (350, 190)], fill=(176, 132, 82, 255), outline=(110, 80, 45, 255))
        d.rectangle((60, 280, 460, 300), fill=(210, 190, 140, 255))
    elif tur == "kitap":         # açık kitap
        d.polygon([(30, 110), (260, 150), (490, 110), (490, 380), (260, 410), (30, 380)], fill=(120, 60, 45, 255))
        d.polygon([(50, 100), (255, 140), (255, 390), (50, 360)], fill=(250, 244, 225, 255), outline=(60, 50, 40, 255))
        d.polygon([(265, 140), (470, 100), (470, 360), (265, 390)], fill=(250, 244, 225, 255), outline=(60, 50, 40, 255))
        for j in range(6):
            d.line([(80, 150 + j * 36), (230, 175 + j * 36)], fill=(150, 145, 150, 255), width=5)
            d.line([(290, 175 + j * 36), (440, 150 + j * 36)], fill=(150, 145, 150, 255), width=5)
    elif tur == "canta":
        d.rounded_rectangle((190, 60, 330, 140), radius=30, outline=(20, 20, 24, 255), width=22)
        d.rounded_rectangle((40, 120, 480, 400), radius=34, fill=(28, 28, 34, 255))
        d.rectangle((40, 220, 480, 236), fill=(60, 60, 70, 255))
        d.rounded_rectangle((230, 200, 290, 260), radius=8, fill=(210, 170, 60, 255))
    else:   # telefon
        d.rounded_rectangle((170, 20, 350, 400), radius=34, fill=(25, 25, 30, 255))
        d.rounded_rectangle((185, 50, 335, 360), radius=16, fill=(90, 170, 240, 255))
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


# ---------------- video ----------------
KANCA = {"tr": ["Sonunu sen seçiyorsun", "Bunu kimse beklemiyordu...", "Sonuna kadar izle!", "Sen olsan ne yapardın?",
                "Gerçek sonda ortaya çıkıyor"],
         "en": ["You decide the ending", "Nobody saw this coming...", "Watch till the end!", "What would you do?",
                "The truth comes out at the end"]}


KART_SORU = {"tr": "A mı, B mi? Yorumlara yaz.", "en": "A or B? Comment below."}
UST_SURE = 2.2      # dizi adı şeridi ve kanca yazısı kaç saniye görünsün
ALTYAZI_Y = 0.66    # altyazı ekranın %66'sında (ortada değil, biraz aşağıda; Instagram yazılarının üstünde)
KOPRU = {"tr": ["Peki her şey nasıl başladı?", "Ama önce baştan başlayalım.", "Peki buraya nasıl gelindi?"],
         "en": ["So how did it all begin?", "But let's start from the beginning.", "So how did we get here?"]}
KANCA_DUYGU = ("sok", "korku", "ofke", "heyecan", "sinsi")


def kanca_sec(sahneler: list) -> int | None:
    """Videonun başına konacak en çarpıcı sahne: yazar 'kanca' işaretlediyse o; yoksa damgalı, sert duygulu,
    replikli ve hikayenin ilerisindeki sahne. İlk sahne (zaten baş) ve son sahne (soruya bağlanıyor) hariç."""
    n = len(sahneler)
    if n < 3:
        return None
    for i, s in enumerate(sahneler):
        if s.get("kanca") and 0 < i:
            return i

    def puan(i):
        s = sahneler[i]
        m = s.get("metin", "")
        return (2 * bool(s.get("damga")) + 2 * (s.get("duygu") in KANCA_DUYGU) + bool(s.get("replik"))
                + 1.5 * i / n + ("..." in m or "…" in m or "!" in m))
    return max(range(1, n - 1), key=puan)


def _kisalt(metin: str, en_cok: int = 12) -> str:
    """Kanca için: ilk cümle(ler), en çok ~12 kelime."""
    out = []
    for c in cumlelere_bol(metin) or [metin]:
        if out and len(" ".join(out + [c]).split()) > en_cok:
            break
        out.append(c)
        if len(" ".join(out).split()) >= 8:
            break
    return " ".join(out)


def kancali(sahneler: list) -> list:
    """Sahnelerin başına en çarpıcı sahnenin kısa bir kopyasını ekle (kanca). Sonra hikaye baştan anlatılır."""
    i = kanca_sec(sahneler)
    if i is None:
        return list(sahneler)
    k = {a: v for a, v in sahneler[i].items() if a not in ("sayac", "kanca", "efekt")}
    for a in [a for a in k if a == "metin" or a.startswith("metin_")]:
        k[a] = _kisalt(k[a])
    k["kamera"] = "yakin"
    k["kanca_mi"] = True
    return [k] + list(sahneler)


def oyuncu_sec(h: dict, sh: dict, dil: str = "tr") -> str | None:
    """Anlatıcı okurken ağzı ve beden diliyle sahneyi taşıyan karakter: metinde adı ilk geçen, yoksa ilki."""
    kisiler = sh.get("kisiler", [])
    if not kisiler:
        return None
    metin = (sh.get("metin", "") + " " + sh.get(f"metin_{dil}", "")).lower()
    kar = h.get("karakterler") or {}

    def ilk(kid):
        t = kar.get(kid) or {}
        yer = [metin.find(x.lower()) for x in (kid.split("_")[0], t.get("ad_tr"), t.get("ad_en")) if x]
        yer = [y for y in yer if y >= 0]
        return min(yer) if yer else 10 ** 6
    return min(kisiler, key=lambda k: ilk(k["id"]))["id"]


def _geri_sar(img: np.ndarray, u: float, t: float) -> np.ndarray:
    """Kancadan sonra 'geri sarma' görüntüsü: renk biraz solar, yatay bant kayar, köşede ◀◀."""
    import cv2
    gri = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    img = cv2.addWeighted(img, 0.55, gri, 0.45, 0)
    img = cv2.addWeighted(img, 0.9, np.full_like(img, (60, 30, 10)), 0.1, 0)
    rnd = random.Random(int(t * 1000))
    for _ in range(3):                       # kayan bantlar
        y0 = rnd.randrange(0, H - 60)
        hh = rnd.randrange(8, 40)
        img[y0:y0 + hh] = np.roll(img[y0:y0 + hh], rnd.randrange(-40, 40), axis=1)
    img[::4] = (img[::4].astype(np.float32) * 0.85).astype(np.uint8)
    if int(t * 4) % 2 == 0:                  # yanıp sönen ◀◀
        for dx in (0, 70):
            pts = np.array([[150 + dx, 150], [90 + dx, 195], [150 + dx, 240]], np.int32)
            cv2.fillPoly(img, [pts], (255, 255, 255), cv2.LINE_AA)
    return img
DAMGA_SURE = 1.9    # damga sahnenin başında vurur, bu saniyede kaybolur (bütün sahne boyunca yüzü kapatmasın)


def _ekran_metni(d: dict | None, dil: str) -> str | None:
    """Damga/sayaç yazısı videonun dilinde. Türkçe dışı videoda çevirisi yoksa: sayıysa para birimi atılıp sayı gösterilir,
    yazıysa hiç gösterilmez (İngilizce videoda Türkçe 'ERTESİ SABAH' görünmesin)."""
    if not d or not d.get("metin"):
        return None
    if dil == "tr":
        return d["metin"]
    if d.get(f"metin_{dil}"):
        return d[f"metin_{dil}"]
    m = d["metin"].replace("₺", "").strip()
    if re.fullmatch(r"[\d.,]+", m):
        return m.replace(".", ",")
    return None


# Karakter replikleri için Gemini sesleri (anlatıcı "Charon"dan farklı): kadın karaktere kadın sesi, yaşlıya olgun
# ses; aynı hikayedeki karakterler sırayla farklı ses alır, böylece kimin konuştuğu kulaktan da anlaşılır
KADIN_SES = ["Kore", "Aoede", "Sulafat", "Despina", "Zephyr", "Autonoe"]
ERKEK_SES = ["Orus", "Puck", "Iapetus", "Umbriel", "Enceladus", "Algieba"]
YASLI_SES = {"kadin": "Gacrux", "erkek": "Algenib"}
COCUK_SES = {"kadin": "Leda", "erkek": "Puck"}


def kadin_mi(t: dict) -> bool:
    """3B çizimdeki kuralın aynısı: yüz kadınsa ses de kadın olsun."""
    c = str(t.get("cinsiyet") or "").lower()
    if c in ("erkek", "e", "male", "m"):
        return False
    return c in ("kadin", "kadın", "k", "female", "f") or t.get("sac_tip") in ("uzun", "topuz", "atkuyrugu") \
        or bool(t.get("esarp")) or t.get("yaka") == "elbise"


def _tarif_sozluk(t) -> dict:
    """Eski hikayelerde karakter tarifi düz yazı ("a tired kind Turkish woman..."): cinsiyet/yaş yazıdan çıkarılır."""
    if isinstance(t, dict):
        return t
    if not isinstance(t, str):
        return {}
    y = t.lower()
    d: dict = {}
    if re.search(r"\b(woman|girl|mother|mom|lady|wife|grandma|grandmother|sister|daughter|aunt)\b|kad[ıi]n|k[ıi]z|anne|teyze|nine", y):
        d["cinsiyet"] = "kadin"
    if re.search(r"(?<!year )(?<!years )(?<!year-)\bold\b|\b(elderly|grandpa|grandfather|grandma|grandmother)\b"
                 r"|ya[şs]l[ıi]|dede|nine", y):
        d["yas"] = "yasli"
    elif re.search(r"\b(child|kid|little boy|little girl)\b|\b([1-9]|1[0-2])[ -]years?[ -]old|[çc]ocuk", y):
        d["yas"] = "cocuk"
    return d


def karakter_sesi(h: dict, kim: str) -> dict:
    """Konuşan karakterin ses ayarı (perde/hız korunur) + cinsiyetine ve yaşına uyan, hikayede ona ait Gemini sesi."""
    kar = {k: _tarif_sozluk(v) for k, v in (h.get("karakterler") or {}).items()}
    t = kar.get(kim) or {}
    ayar = dict(t.get("ses") or {})
    if ayar.get("gemini"):
        return ayar
    sira = {"kadin": 0, "erkek": 0}
    for kid, tt in kar.items():
        cins = "kadin" if kadin_mi(tt) else "erkek"
        yas = tt.get("yas")
        if yas == "yasli":
            ses = YASLI_SES[cins]
        elif yas == "cocuk":
            ses = COCUK_SES[cins]
        else:
            havuz = KADIN_SES if cins == "kadin" else ERKEK_SES
            ses = havuz[sira[cins] % len(havuz)]
            sira[cins] += 1
        if kid == kim:
            ayar["gemini"] = ses
            return ayar
    ayar["gemini"] = ERKEK_SES[0]
    return ayar


def bolum_video(hid: str, bolum: int | str, cikti: Path, dil: str = "tr", kanca: bool = True,
                cizgi: bool = False) -> dict:
    """cizgi=True: görüntü Blender yerine kodla çizilen 2D çizgi film (cizgi2d); ses, kanca, yazılar, kart aynı."""
    import json
    import cv2
    bolum_i = sum(map(ord, str(bolum)))
    from . import hikaye as _hk
    _hk.SES_DIL[0] = dil                 # Gemini'ye metnin dili açıkça söylenir (Türkçe videoda İngilizce okumasın)
    h = hikaye_oku(hid)
    b = h["bolumler"][str(bolum)]
    if h.get("tur") != "bilgi":
        # KANCA: en çarpıcı an başa, sonra hikaye baştan anlatılır (A/B: kancasız da denenir)
        sahneler_ = kancali(b["sahneler"]) if kanca else list(b["sahneler"])
        # anlatıcı okurken de sahnede biri ağzı ve bedeniyle anlatsın (iki kişilik sahnede ağızlar duruyordu)
        b = {**b, "sahneler": [s if s.get("konusan") or not s.get("kisiler") else {**s, "konusan": oyuncu_sec(h, s, dil)}
                               for s in sahneler_]}
    kanca_var = bool(b["sahneler"] and b["sahneler"][0].get("kanca_mi"))
    kopru = None        # (başlangıç, bitiş) sn: kanca cümlesinden sonra anlatıcının "her şey nasıl başladı?" kısmı
    ses_adi = SES.get(dil, SES["tr"])
    tarifler = {ad: json.dumps(t, sort_keys=True) for ad, t in h["karakterler"].items()}
    for yer in ([] if cizgi else dict.fromkeys(sh.get("yer", "sokak") for sh in b["sahneler"])):   # mekânlar
        try:
            yer_hazirla(yer, (h.get("yerler") or {}).get(yer, ""))
        except Exception:  # noqa: BLE001
            pass
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        parcalar, t = [], 0.0
        for i, s in enumerate(b["sahneler"]):
            yol = td / f"a{i}.mp3"
            # replik: karakter kendi sesiyle konuşur (karakterin 'ses' ayarı); değilse anlatıcı. Duyguya göre okunur.
            kim = s.get("konusan") if s.get("replik") else None
            ayar = karakter_sesi(h, kim) if kim else None
            x, kel = seslendir(_m(s, "metin", dil), ((ayar or {}).get(dil) or ses_adi), td, f"a{i}",
                               s.get("duygu", "normal"), ayar)
            if i == 0 and kanca_var:     # kanca cümlesi + kısa es + anlatıcı: "Peki her şey nasıl başladı?"
                kl = KOPRU.get(dil, KOPRU["en"])
                xb, kb_ = seslendir(kl[(sum(map(ord, hid)) + bolum_i) % len(kl)], ses_adi, td, "kopru", "merak")
                k0 = len(x) / SR + 0.35
                kopru = (t + k0, t + k0 + len(xb) / SR)
                x = np.concatenate([x, np.zeros(int(0.35 * SR), np.float32), xb])
                kel = list(kel) + [(k0 + a, k0 + e, k) for a, e, k in kb_]
            parcalar.append((t, x, kel))
            t += len(x) / SR + 0.3
        kart_bas = t + 0.2
        if h.get("tur") == "bilgi":        # bilgi videosunda A/B yok
            b = {"a": "", "b": "", **b}
        b = {**b, **{k: _m(b, k, dil) for k in ("soru", "a", "b", "kapanis")}}
        paylasim = _m(b, "paylasim", dil) if b.get("paylasim") else ""
        yol = td / "kart.mp3"
        bilgi = h.get("tur") == "bilgi"
        istek_rozet = bool(h.get("izleyici_istegi")) and not bilgi
        if bilgi:
            b = {**b, "a": "", "b": ""}
            kart_ses, _ = seslendir(b["soru"], ses_adi, td, "kart", "merak")      # kapanış ekranda yazar, okunmaz
        else:   # kısa kart: seçenekleri ekranda görür, anlatıcı sadece soruyu sorar (uzun kartta izleyen kaydırıp gidiyor)
            kart_ses, _ = seslendir(f"{b['soru']} {KART_SORU.get(dil, KART_SORU['en'])}", ses_adi, td, "kart", "merak")
        sure = kart_bas + len(kart_ses) / SR + 0.9
        sahne_bas = [p[0] for p in parcalar] + [kart_bas]
        secilen = b.get("secilen") if isinstance(b.get("secilen"), dict) and not bilgi else None
        rozet_bas = 2.8 if (paylasim and not bilgi and KANCA_YAZI) else 0.35     # rozetler kanca yazısından sonra
        secim_bas = max(rozet_bas, (sahne_bas[1] + 0.1) if (kanca_var and len(sahne_bas) > 2) else 0.35)
        # ses
        n = int(sure * SR)
        ana = np.zeros(n, np.float32)
        for bas, x in [(p[0], p[1]) for p in parcalar] + [(kart_bas, kart_ses)]:
            s0 = int(bas * SR)
            ana[s0:s0 + len(x)] += x[: n - s0]
        muzik = _muzik(sure, int.from_bytes(os.urandom(4), "little") % 1_000_000)   # her bölüm farklı fon
        konusma = _kayan_ort(np.abs(ana) > 0.02, SR // 5)
        muzik *= 1 - 0.5 * np.clip(konusma * 3, 0, 1)
        for i, s in enumerate(b["sahneler"]):
            bas = sahne_bas[i]
            if i:
                v = _vus(int(0.3 * SR))
                s0 = max(0, int((bas - 0.15) * SR))
                ana[s0:s0 + len(v)] += v[: n - s0] * 0.8
            if s.get("duygu") == "korku":     # korku: arkada kalp atışı
                son_t = sahne_bas[i + 1] if i + 1 < len(sahne_bas) else kart_bas
                kalp = _ses_efekti("kalp")
                for tk in np.arange(bas + 0.2, son_t - 0.3, 0.75):
                    s0 = int(tk * SR)
                    ana[s0:s0 + len(kalp)] += kalp[: max(0, n - s0)]
            if i == 0 and kopru:
                e = _ses_efekti("geri")
                s0 = int(kopru[0] * SR) - int(0.1 * SR)
                ana[s0:s0 + len(e)] += e[: max(0, n - s0)]
            for tur in ("damga", "sayac"):
                if s.get(tur):
                    e = _ses_efekti(tur)
                    s0 = int((bas + (0.35 if tur == "damga" else 1.0)) * SR)
                    ana[s0:s0 + len(e)] += e[: max(0, n - s0)]
        # mekân sesi (sahne sahne, yumuşak geçişli) + sahne efekti (kapı, nefes, telefon)
        ortam = np.zeros(n, np.float32)
        hayvan_duyuldu = set()
        sok_say = 0
        sok_anlari = []
        for i, s in enumerate(b["sahneler"]):
            s0 = int(sahne_bas[i] * SR)
            s1 = int((sahne_bas[i + 1] if i + 1 < len(sahne_bas) else sure) * SR)
            if s1 - s0 > SR // 4:
                o = _ortam(s.get("yer", "sokak"), s1 - s0, i)
                if s.get("hava") == "ruzgarli" and s.get("yer", "sokak") in DIS_YERLER:   # rüzgâr: inip kalkan uğultu + yaprak hışırtısı
                    tt_ = np.arange(s1 - s0) / SR
                    o = o + _bant(np.random.default_rng(i + 31).standard_normal(s1 - s0).astype(np.float32), 120, 1400) \
                        * (0.02 + 0.03 * np.clip(np.sin(2 * np.pi * tt_ / 3.7 + i), 0, 1) ** 2)
                if s.get("hava") == "aurora" and s.get("yer", "sokak") in DIS_YERLER:   # kutup ışıkları: sessiz soğuk gece, yumuşak cam çanı tınısı
                    n_ = s1 - s0
                    tt_ = np.arange(n_) / SR
                    o = o + (np.sin(2 * np.pi * 523 * tt_) * 0.5 + np.sin(2 * np.pi * 784 * tt_) * 0.3).astype(np.float32) * \
                        (0.004 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * tt_))).astype(np.float32)
                if s.get("hava") == "dolu" and s.get("yer", "sokak") in DIS_YERLER:     # dolu: sert, yoğun tıkırtılar (çatıya, yere seken buz)
                    rng_ = np.random.default_rng(i + 71)
                    n_ = s1 - s0
                    tik_ = np.zeros(n_, np.float32)
                    for k_ in rng_.integers(0, max(1, n_ - 400), size=int(n_ / SR * 35)):
                        tik_[k_:k_ + 300] += (rng_.standard_normal(300) * np.exp(-np.arange(300) / 40.0)).astype(np.float32)
                    o = o + _bant(tik_, 1500, 7000) * 0.03
                if s.get("hava") == "atesbocegi" and s.get("yer", "sokak") in DIS_YERLER:   # yaz gecesi: cırcır böceklerinin ritmik cırıltısı
                    tt_ = np.arange(s1 - s0) / SR
                    cir_ = np.sin(2 * np.pi * 4300 * tt_) * (np.sin(2 * np.pi * 2.6 * tt_ + i) > 0.55) * (0.5 + 0.5 * np.sin(2 * np.pi * 30 * tt_))
                    o = o + (cir_ * 0.006).astype(np.float32)
                if s.get("hava") == "sicak" and s.get("yer", "sokak") in DIS_YERLER:     # sıcak: ağustos böceklerinin cızırtısı
                    tt_ = np.arange(s1 - s0) / SR
                    cir_ = np.sin(2 * np.pi * 5200 * tt_) * (0.5 + 0.5 * np.sin(2 * np.pi * 55 * tt_)) \
                        * np.clip(np.sin(2 * np.pi * tt_ / 4.3 + i), 0.15, 1)
                    o = o + (cir_ * 0.008).astype(np.float32)
                if s.get("hava") == "firtina":       # fırtına: güçlü yağmur + şimşeklerin hemen ardından gök gürültüsü
                    y_ = _yagmur_sesi(s1 - s0, i) * 1.4
                    if s.get("yer", "sokak") not in DIS_YERLER:
                        y_ = _bant(y_, 150, 1600) * 0.05
                    o = o + y_
                    from .cizgi2d import FIRTINA_ARALIK
                    gok_ = _ses_efekti("gok") * 0.7
                    k_ = math.ceil(s0 / SR / FIRTINA_ARALIK) * FIRTINA_ARALIK + 0.25
                    while k_ < s1 / SR - 0.4:
                        a_ = int(k_ * SR) - s0
                        o[a_:a_ + len(gok_)] += gok_[: max(0, len(o) - a_)]
                        k_ += FIRTINA_ARALIK
                elif s.get("hava") == "yagmur":        # yağmur sesi: hışırtı + ara ara iri damla tıkırtısı
                    y_ = _yagmur_sesi(s1 - s0, i)
                    if s.get("yer", "sokak") not in DIS_YERLER:     # içeride: camın ardından boğuk yağmur
                        y_ = _bant(y_, 150, 1600) * 0.045     # _bant tepeyi 1.0 yapar
                    o = o + y_
                elif s.get("hava") == "sis":         # sis: boğuk, inip kalkan alçak rüzgâr (ürpertici sessizlik)
                    o = o * 0.6 + _sis_sesi(s1 - s0, i)
                elif s.get("hava") == "gokkusagi" and s.get("yer", "sokak") in DIS_YERLER:   # gökkuşağı: damlayan su + kuş cıvıltısı
                    cik = _ses_efekti("cik") * 0.35
                    for k_ in np.arange(0.4, (s1 - s0) / SR - 1.0, 2.3):
                        a_ = int(k_ * SR)
                        o[a_:a_ + len(cik)] += cik[: max(0, len(o) - a_)]
                kenar = min(len(o) // 4, int(0.12 * SR))
                o[:kenar] *= np.linspace(0, 1, kenar)
                o[-kenar:] *= np.linspace(1, 0, kenar)
                ortam[s0:s1] += o
            efekt = s.get("efekt") or {"kosma": "adim", "kutlama": "alkis", "alkis": "alkis", "dans": "dans",
                                         "esneme": "esneme", "yemek": "catal", "para_sayma": "para",
                                         "kitap_okuma": "kagit", "yazma": "kagit",
                                         "supurme": "supurge", "kapi_calma": "kapi",
                                         "yumruk_salla": "carpma", "kartopu": "kartopu", "mum_ufleme": "nefes"}.get(s.get("hareket"))
            if not efekt and any((k or {}).get("ifade") == "uyku" for k in (s.get("kisiler") or [])
                                 if isinstance(k, dict)) and not s.get("replik") \
                    and s.get("yer") not in ("hastane", "ameliyathane", "mezarlik") \
                    and s.get("duygu") not in ("uzgun", "korku", "sok"):
                efekt = "horlama"                        # uyuyan karakter horlar (konuşma yoksa)
            if not efekt and _fisekli(s):
                efekt = "fisek"                          # yılbaşı gecesi dışarıda: havai fişek sesi
            if not efekt and s.get("hayvan") in ("kopek", "kedi", "kus", "marti", "tavuk", "kuzu", "ordek", "inek", "at", "esek", "baykus", "kurbaga", "tavsan", "sincap") and s["hayvan"] not in hayvan_duyuldu:
                efekt = {"kopek": "havlama", "kedi": "miyav", "kus": "cik", "marti": "marti", "tavuk": "gidak", "kuzu": "mee", "ordek": "vak", "inek": "moo", "at": "kisneme", "esek": "anirma", "baykus": "huhu", "kurbaga": "vrak", "tavsan": "tup", "sincap": "cik"}[s["hayvan"]]    # hayvan ilk göründüğünde sesini duyur
            if s.get("hayvan"):
                hayvan_duyuldu.add(s["hayvan"])
            if efekt:
                e = _ses_efekti(efekt)
                e0 = int((sahne_bas[i] + 0.05) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "gitme" and efekt != "adim":   # giden kişinin uzaklaşan ayak sesleri
                sure_ = (sahne_bas[i + 1] if i + 1 < len(sahne_bas) else n / SR) - sahne_bas[i]
                e = _ses_efekti("adim") * 0.8
                e0 = int((sahne_bas[i] + max(0.5, min(sure_, 3.2) * 0.35) + 0.2) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            ifadeler = {k.get("ifade") for k in s.get("kisiler", [])}
            for ifd, ses_, an_ in (("saskin", "boing", 0.55), ("asik", "pirilti", 0.4), ("sinsi", "parilti", 0.55)):
                if ifd in ifadeler and efekt not in ("sok", ses_):   # "!" fırlarken boing, kalp gözlerde pırıltı
                    e = _ses_efekti(ses_)
                    e0 = int((sahne_bas[i] + an_) * SR)
                    ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "bayilma":                 # bayılanın yere düşme sesi
                e = _ses_efekti("dusme")
                e0 = int((sahne_bas[i] + BAYILMA_AN) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "el_sallama" and s.get("yer") == "istasyon":   # tren kalkarken düdük
                e = _ses_efekti("duduk")
                e0 = int((sahne_bas[i] + 0.35) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "sus":                     # parmak dudaktayken uzun, yumuşak "şşşşt"
                e = _ses_efekti("sus")
                e0 = int((sahne_bas[i] + 0.55) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "kalp_kirilmasi":          # kalp çatlarken kırılma sesi + inen hüzünlü iki nota
                e = _ses_efekti("kirilma")
                e0 = int((sahne_bas[i] + KALP_KIRIK_AN - 0.05) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "saat_bakma":              # saatine bakarken duyulan tik-tak
                e = _ses_efekti("tiktak")
                e0 = int((sahne_bas[i] + 0.4) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "selfie":                  # flaş patlarken telefonun deklanşör "çık-çık" sesi
                e = _ses_efekti("deklansor")
                e0 = int((sahne_bas[i] + SELFIE_AN - 0.04) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "fikir":                   # ampul yanarken "ding!"
                e = _ses_efekti("ding")
                e0 = int((sahne_bas[i] + FIKIR_AN) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("hareket") == "tokat":                   # tokat sesi, el yüze değdiği anda
                e = _ses_efekti("tokat")
                e0 = int((sahne_bas[i] + TOKAT_AN) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            for alan, ses_ad, gec in (("zaman", "zaman", 0.0), ("gecmis", "gecmis", 0.05)):
                if s.get(alan):                              # zaman atlaması "vuuş", geçmişe dönüş arpeji
                    e = _ses_efekti(ses_ad)
                    e0 = int((sahne_bas[i] + gec) * SR)
                    ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if s.get("duygu") == "sok" and i > 0 and sok_say < 2:   # ters köşe anı: dramatik "dan-dan-DAAN"
                sok_say += 1
                sok_anlari.append(sahne_bas[i] + 0.02)
                e = _ses_efekti("sok")
                e0 = int((sahne_bas[i] + 0.02) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if isinstance(s.get("haber"), dict):            # son dakika: haber jeneriği (yükselen üç nota + vuruş)
                e = _ses_efekti("haber")
                e0 = int((sahne_bas[i] + HABER_BAS) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if isinstance(s.get("foto"), dict):             # fotoğraf çıkarılırken kâğıt hışırtısı
                e = _ses_efekti("kagit") * 0.8
                e0 = int((sahne_bas[i] + FOTO_BAS) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if isinstance(s.get("not"), dict):              # mektup açılırken kâğıt hışırtısı
                e = _ses_efekti("kagit")
                e0 = int((sahne_bas[i] + NOT_BAS) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if isinstance(s.get("arama"), dict):            # gelen arama: telefon zili
                e = _ses_efekti("telefon") * 0.8
                e0 = int((sahne_bas[i] + ARAMA_BAS + 0.1) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
            if isinstance(s.get("mesaj"), dict):            # mesaj bildirimi gelince "ding"
                e = _ses_efekti("mesaj")
                e0 = int((sahne_bas[i] + MESAJ_BAS) * SR)
                ana[e0:e0 + len(e)] += e[: max(0, n - e0)]
        mono = ana + muzik * 0.7 + ortam
        mono /= max(1.0, float(np.abs(mono).max()) / 0.95)
        (td / "ses.raw").write_bytes(ses_seviyele(np.stack([mono, mono], 1)).astype(np.float32).tobytes())
        # kelimeler (altyazı + ağız)
        kelimeler = []
        for i, (bas, _x, kel) in enumerate(parcalar):
            kelimeler += [(bas + kb, bas + ke, k, i) for kb, ke, k in kel]
        bolum_no = re.match(r"\d+", str(bolum)).group()
        ust = (h['dizi'].get(dil, h['dizi']['tr']) if bilgi
               else f"{h['dizi'].get(dil, h['dizi']['tr'])}  ·  {YAZI[dil]['bolum']} {bolum_no}")
        bolum_yazi = bolum_metni(bolum_no, bool(b.get("son")), dil) if not bilgi else ""
        cekimler = _cekim_plani(b["sahneler"], parcalar, kart_bas)
        gruplar = _kelime_gruplari(kelimeler)
        yazisiz: list = []          # açılışta altyazısız kalan anlar: kapak karesi oradan seçilir
        # 3D görüntü (Blender): yoksa ya da hata verirse aşağıdaki 2D çizim kullanılır
        kareler3d = None
        kok3d = None
        sinema = False         # örnek videolar görünümü: ortada karışık harfli altyazı, bulanık geçiş, üst bant yok
        if cizgi:
            from . import cizgi2d
            cizgi2d._DIL[0] = dil
            kareler3d = cizgi2d.Kareler(h, b, parcalar, sahne_bas, kart_bas, sure, kopru, FPS)
            sinema = True
        try:
            from . import hikaye3d
            komut = hikaye3d.hazir_mi(BILDIR) if not cizgi else None
            if komut:
                plan = hikaye3d.plan_yap(h, b, sahne_bas, kart_bas, sure, cekimler, kelimeler, FPS)
                # ağız: tahmini kelime zamanına değil SESİN KENDİSİNE göre açılıp kapanır
                for i, (bas, x, _kel) in enumerate(parcalar):
                    ps = plan["sahneler"][i]
                    if ps.get("konusan"):
                        son_t = kopru[0] - 0.2 if (i == 0 and kopru) else 1e9
                        ps["agiz"] = {ps["konusan"]: [[bas + a, min(bas + e_, son_t)]
                                                      for a, e_ in konusma_araliklari(x) if bas + a < son_t]}
                if kopru:        # geri sarma sırasında kanca kareleri tersten oynar: o aralık yeniden çizilmez
                    plan["kareler"] = [f for f in plan["kareler"]
                                       if not (kopru[0] + 1.0 / FPS <= f / FPS < sahne_bas[1])]
                kok3d = hikaye3d.onbellek_klasoru(plan)     # kalıcı: yeniden başlarsa kaldığı yerden devam
                if hikaye3d.ciz(plan, kok3d, komut):
                    kareler3d = hikaye3d.Kareler(kok3d, plan, W, H)
                    sinema = kareler3d.sinema
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("3D çizim kullanılamadı, 2D'ye dönülüyor: %r", e)
        try:
            from . import durum, hikaye3d as _h3
            if kareler3d is None and not cizgi and _h3.AYAR.get("etkin", True):
                durum.yaz("⚠️ Bu hikaye videosu 3D değil, eski 2D çizimle yapılıyor: "
                          + ("Blender bulunamadı/indirilemedi" if not _h3.blender_bul() else "3D çizim hata verdi")
                          + " (Telegram'da /blender yaz)", 1800)
        except Exception:  # noqa: BLE001
            pass
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(td / "ses.raw"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(Path(cikti).resolve())],
            stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
        son = len(b["sahneler"]) - 1
        vin = _vinyet()
        isimler = isim_plani(b["sahneler"], sahne_bas, h.get("karakterler") or {}, dil, kopru) if not bilgi else []
        for f in range(int(sure * FPS)):
            t = f / FPS
            si = max(i for i, s in enumerate(sahne_bas) if s <= t + 1e-6)
            kart = si > son
            gi = min(si, son)
            sh = b["sahneler"][gi]
            dt = t - sahne_bas[gi]
            c_bas, _ci, mod, odak = max((c for c in cekimler if c[0] <= t + 1e-6), key=lambda c: c[0], default=cekimler[0])
            if kart:
                mod, odak, c_bas = "yakin", odak, cekimler[-1][0]
            cdt = t - c_bas
            itme = 1 + 0.06 * min(1.0, cdt / 3.5) + 0.07 * max(0.0, 1 - cdt / 0.14)   # yavaş yaklaşma + kesmede vuruş
            if kareler3d is not None:
                img = kareler3d.al(f)
                sa = next((a for a in sok_anlari if 0 <= t - a <= 2.0), None)
                if sa is not None and not kart:        # ters köşe: notalarla yakınlaş + sarsıl
                    img = sok_uygula(img, t - sa)
            else:
                img = _yakinlas(arka_plan(sh.get("yer", "sokak")),
                                1.0 + (0.05 if mod not in ("genis", "uzak") else 0) + 0.02 * min(1, cdt / 3.5))
            konusuyor = any(kb <= t <= ke for kb, ke, _k, i in kelimeler if i == gi)
            kisiler = sh.get("kisiler", [])
            yakin = mod not in ("genis", "uzak")
            for j, ks in enumerate(kisiler if kareler3d is None else []):
                if yakin and j != odak:
                    continue
                konusan_id = sh.get("konusan") or (ks["id"] if len(kisiler) == 1 else None)
                agiz = ("acik" if (f // 3) % 2 == 0 else "yarim") if (konusan_id == ks["id"] and konusuyor and not kart) else ""
                goz = (t + j * 1.3) % 3.4 < 0.12
                spr = karakter_sprite(tarifler[ks["id"]], IFADE_2D.get(ks.get("ifade", "normal"), ks.get("ifade", "normal")), agiz, goz)
                pop = 0.88 + 0.12 * (1 - (1 - min(1.0, cdt / 0.2)) ** 3)
                sallan = math.sin(t * 2.2 + j) * 8
                aci = 0.0
                if mod == "yakin":
                    olcek, x, y = 1.22, W / 2, 1330
                elif mod == "cok_yakin":       # sadece yüz: kafa ekrandan taşar
                    olcek, x, y = 1.65, W / 2, 1420
                elif mod == "yakin_kayik":     # yandan, kafa kenardan taşar, hafif eğik
                    olcek, x, y, aci = 1.38, W * 0.62, 1360, 4.0
                else:
                    olcek = 0.62 * ks.get("olcek", 1.0)
                    x = W * (0.5 + (ks.get("x", 0.5) - 0.5) * 1.15)
                    y = 1420 + (1 - ks.get("olcek", 1.0)) * 130
                _yapistir(img, spr, x, y + sallan, olcek * pop * itme, aci)
            if sh.get("nesne") and not kart and kareler3d is None:
                u = min(1.0, max(0.0, (dt - 0.5) / 0.25))
                if u > 0:
                    _yapistir(img, _nesne(sh["nesne"]), W / 2 + (300 if yakin else 0), 1300 if yakin else 1290,
                              (0.6 + 0.4 * (1 - (1 - u) ** 3)) * (1.25 if yakin else 1.0), -6 if yakin else 0)
            # çekim değişince temiz kesme (silinerek/bulanık geçiş yok)
            if not sinema:
                img = (img.astype(np.float32) * vin).astype(np.uint8)
            gecmis_m = _m(sh, "gecmis", dil) if sh.get("gecmis") and not kart else ""
            if gecmis_m:                                       # geçmiş sahnesi: eski film görünümü + "10 YIL ÖNCE"
                img = gecmis_yazi(gecmis_filtre(img, f), dt, buyuk(gecmis_m) if dil == "tr" else gecmis_m.upper(),
                                  230 if t > 2.8 else int(H * 0.36))   # açılış yazısı üstteyken altına
            zaman_m = _m(sh, "zaman", dil) if sh.get("zaman") and not kart else ""
            if zaman_m:                                        # zaman atlaması: "1 HAFTA SONRA"
                img = zaman_atlama(img, dt, buyuk(zaman_m) if dil == "tr" else zaman_m.upper())
            ic_ses = _m(sh, "ic_ses", dil) if sh.get("ic_ses") and not kart else ""
            if ic_ses:                                         # iç ses: düşünce bulutu
                img = ic_ses_bulutu(img, dt, ic_ses, 470 if t > 2.8 else 840)
            if sh.get("efekt") == "gok" and not kart:          # gök gürültüsüyle şimşek ışığı
                img = simsek(img, dt)
            if sh.get("hareket") == "tokat" and not kart:      # tokat anında ekran sarsılır
                img = tokat_sarsinti(img, dt)
            mesaj = sh.get("mesaj") if isinstance(sh.get("mesaj"), dict) and not kart else None
            if mesaj:                                          # sahneye gelen telefon mesajı (bildirim)
                img = mesaj_bildirimi(img, dt, _m(mesaj, "kimden", dil), _m(mesaj, "metin", dil), dil,
                                      440 if t > 2.8 else 820)
            haber = sh.get("haber") if isinstance(sh.get("haber"), dict) and not kart else None
            if haber:                                          # "SON DAKİKA" manşeti
                img = haber_bandi(img, dt, _m(haber, "metin", dil), dil, 330 if t > 2.8 else 760)
            if sh.get("hareket") == "kutlama" and not kart:      # kutlamada konfeti yağar
                img = konfeti(img, dt, gi)
            foto = sh.get("foto") if isinstance(sh.get("foto"), dict) and not kart else None
            if foto:                                           # eski fotoğraf (sahnenin sepya, donmuş karesi)
                img = foto_goster(img, dt, _m(foto, "yazi", dil), (id(b), gi, dil), 800 if t > 2.8 else 1000)
            notk = sh.get("not") if isinstance(sh.get("not"), dict) and not kart else None
            if notk:                                           # okunan mektup / not
                img = not_kagidi(img, dt, _m(notk, "metin", dil), 430 if t > 2.8 else 820)
            arama = sh.get("arama") if isinstance(sh.get("arama"), dict) and not kart else None
            if arama:                                          # sahnenin başında gelen arama ekranı
                img = arama_bildirimi(img, dt, _m(arama, "kimden", dil), dil, 440 if t > 2.8 else 820)
            for ts, ad_, rol_, renk_, sira_ in (isimler if not kart else []):   # karakter ilk kez: isim etiketi
                if ts <= t <= ts + ISIM_SURE:
                    img = isim_etiketi(img, t - ts, ad_, rol_, renk_, int(H * 0.775), sag=sira_ % 2 == 1)
            if kopru and kopru[0] <= t < sahne_bas[1]:      # kanca bitti: geri sarılır, hikaye baştan başlar
                u = (t - kopru[0]) / max(0.1, sahne_bas[1] - kopru[0])
                kaynak = kopru[0] - u * (kopru[0] - 0.0)
                img = _geri_sar(kareler3d.al(int(kaynak * FPS)) if kareler3d is not None else img, u, t)
            yakin = mod not in ("genis", "uzak")
            if not kart:
                if 0.15 < t < UST_SURE and not (paylasim and KANCA_YAZI and not bilgi):
                    # KANCA: ilk saniyelerde üstte merak uyandıran yazı (bölümün kendi kanca cümlesi varsa o yazılır)
                    kanca = KANCA[dil if dil in KANCA else "en"][(sum(map(ord, hid)) + bolum_i) % len(KANCA["tr"])]
                    _pil_yaz(img, [(buyuk(kanca) if dil == "tr" else kanca.upper(), (255, 255, 255))], 250, 66, 10, 980)
                damga_m = _ekran_metni(sh.get("damga"), dil)
                if damga_m and 0.35 < dt < DAMGA_SURE + 0.4:      # yazı patlayarak gelir, kısa durur, küçülüp kaybolur
                    u = (dt - 0.35) / 0.22
                    v = min(1.0, u) - 1
                    dmg = _damga(buyuk(damga_m) if dil == "tr" else damga_m.upper(),
                                 tuple(sh["damga"].get("renk", [40, 40, 220])))
                    tavan = max(1.0, min(1.6, (W - 40) / max(1, dmg.shape[1])))     # ekrandan taşmasın
                    gir = tavan - (tavan - 1) * (1 + 2.70158 * v ** 3 + 1.70158 * v ** 2)   # büyükten gelir, sekerek oturur
                    cik = min(1.0, max(0.0, (dt - DAMGA_SURE) / 0.4))
                    sigdir = min(1.0, (W - 40) / max(1, dmg.shape[1]))          # uzun damga: oturduğunda da sığsın
                    olc = gir * sigdir * (1 - 0.7 * cik) * (1 + 0.02 * math.sin(dt * 9))
                    if olc > 0.3:
                        esya_pl = bool(getattr(kareler3d, "esya_plani", False))   # eşya ara planı: eşyanın üstüne
                        _yapistir(img, dmg, W / 2, 330 if esya_pl else
                                  (1270 if kareler3d is None else 1060) if yakin else 500, olc, -3)
                    # yakında yüzü kapatmasın: göğse; genişte/uzakta üste
                sayac_m = _ekran_metni(sh.get("sayac"), dil)
                sayac_t0 = DAMGA_SURE + 0.4 if damga_m else 0.2      # damgayla üst üste binmesin
                if sayac_m and dt > sayac_t0:
                    u = min(1.0, (dt - sayac_t0) / 0.8)
                    _yapistir(img, _sayac_resmi(_sayac_metni(sayac_m, u),
                                                tuple(sh["sayac"].get("renk", [60, 200, 90]))),
                              W / 2, 1060 if (sinema and yakin) else 420, 0.8 + 0.2 * min(1.0, (dt - sayac_t0) / 0.15))
                    # sinema yakın planında yüz üstte: sayaç göğse iner, gözleri kapatmasın
                # tek kelime altyazı (söylenen kelime, büyük)
                alt_var = False
                if kareler3d is None:
                    kel = next((k for kb, ke, k, i in kelimeler if kb - 0.03 <= t <= ke + 0.12 and i == gi), None)
                    if kel:
                        alt_var = True
                        _pil_yaz(img, [(kel, (255, 255, 255))], 1560, 104, 12)
                elif sinema:     # örnek videolar: 1-2 kelime, normal harf, kalın siyah kenar; ortanın biraz altında
                    grp = next((g for g in gruplar if g[0] - 0.03 <= t <= g[1] + 0.15 and g[3] == gi), None)
                    if grp:
                        alt_var = True
                        altyazi_sinema(img, grp, t, int(H * ALTYAZI_Y))
                else:      # 3D: 1-2 kelime, sade beyaz, kelime gelince hafif büyüyerek "pop" eder
                    grp = next((g for g in gruplar if g[0] - 0.03 <= t <= g[1] + 0.15 and g[3] == gi), None)
                    alt_var = bool(grp)
                    if grp:
                        pop = min(1.0, max(0.0, (t - grp[0] + 0.03) / 0.09))
                        _pil_yaz(img, [(" ".join(k for _kb, _ke, k in grp[2]).upper() if dil != "tr"
                                        else buyuk(" ".join(k for _kb, _ke, k in grp[2])), (255, 255, 255))],
                                 int(H * ALTYAZI_Y), int(96 + 20 * (1 - pop)), 12)
                if not alt_var and 0.8 <= t <= 2.3:
                    yazisiz.append(round(t, 2))
            else:
                img = bilgi_karti(img, t, kart_bas, b, dil) if bilgi else secim_karti(img, t, kart_bas, b, dil,
                                                                                         str(int(bolum_no) + 1))
            # üst şerit: sadece ilk saniyelerde (sonra ekran temiz kalsın, örnek videolardaki gibi)
            if t < UST_SURE and not sinema:
                from .hikaye import _kutu
                gor = min(1.0, (UST_SURE - t) / 0.25)
                kat = img.copy()
                _kutu(kat, 160, 70, W - 160, 150, (40, 20, 200), 0.85)
                _pil_yaz(kat, [(ust, (255, 255, 255))], 108, 40, 4, 720)
                img = cv2.addWeighted(kat, gor, img, 1 - gor, 0) if gor < 1 else kat
            if not bilgi and paylasim:
                img = kanca_yazisi(img, t, paylasim, dil)
            if bolum_yazi and sinema and t < BOLUM_ROZET_SURE[1]:
                img = bolum_rozeti(img, t, bolum_yazi, bool(b.get("son")))
            if istek_rozet and not secilen:
                img = istek_rozeti(img, t, dil, sinema, rozet_bas)
            if secilen:
                img = secim_rozeti(img, t, secim_bas, secilen, dil, sinema)
            if 0 < si and t - sahne_bas[si] < 0.08 and not sinema:      # yeni sahne: sert kesme + kısa flaş
                img = cv2.addWeighted(img, 0.6, np.full_like(img, 255), 0.4, 0)
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        ff.wait()
        if kok3d is not None and ff.returncode == 0:      # video tamam: kalıcı kareler artık gerekmez
            import shutil
            shutil.rmtree(kok3d, ignore_errors=True)
    try:     # kapak: açılış yazısı tam görünürken, altyazı kelimesi ekranda olmayan bir an (yarım cümle kapakta çirkin)
        if yazisiz:          # çizerken gerçekten altyazısız kalan kareler (kanca sahnesinde zaman kayıyor)
            kapak_sn = min(yazisiz, key=lambda x: abs(x - 1.2))
        else:
            kapak_sn = next((x / 100 for x in range(80, 231, 5)
                             if not any(g[0] - 0.03 <= x / 100 <= g[1] + 0.15 for g in gruplar)), KAPAK_SN)
    except Exception:  # noqa: BLE001
        kapak_sn = KAPAK_SN
    kapak_karesi_yaz(cikti, sure, kapak_sn)
    return {"yol": cikti, "sure": round(sure, 1), "baslik": h["dizi"].get(dil, h["dizi"]["tr"]), "bolum": int(re.match(r"\d+", str(bolum)).group()),
            "soru": b["soru"], "a": b["a"], "b": b["b"], "paylasim": paylasim,
            "etiketler": (b.get("etiketler") or []) if dil == "tr" else [],
            "istek": bool(h.get("izleyici_istegi")), "son": bool(b.get("son")),
            "yilbasi": _yilbasi_bolumu(b.get("sahneler") or []),
            # bölümün kısa özeti (yorum cevapları bölümde ne olduğunu bilsin)
            "ozet": " ".join(str(sh.get("metin_en" if dil != "tr" else "metin") or sh.get("metin") or "")
                             for sh in b["sahneler"])[:500],
            "secilen": {"harf": b["secilen"].get("harf"), "metin": b["secilen"].get(dil) or b["secilen"].get("tr")}
            if isinstance(b.get("secilen"), dict) else None}


if __name__ == "__main__":
    a = sys.argv[1:]
    hid = a[0] if a else "son_yuz_lira"
    bolum = a[1] if len(a) > 1 else "1"
    dil = a[2] if len(a) > 2 else "tr"
    out = Path(a[3]) if len(a) > 3 else Path(f"{hid}_b{bolum}_{dil}.mp4")
    print(bolum_video(hid, bolum, out, dil))
