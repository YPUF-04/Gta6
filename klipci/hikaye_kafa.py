""""Koca kafa" tarzı hikaye videoları: karakterler kodla çizilir (beyaz yuvarlak kafa, kalın kaşlar, takım elbise),
bu yüzden her sahnede BİREBİR aynı görünürler. Konuşurken ağız oynar, göz kırpar, hafifçe sallanırlar.
Sahne: arka plan (sokak / ev / ofis, kodla çizilir) + karakterler + damga ("İFLAS") / para sayacı + tek kelime altyazı.

Kullanım:  python -m klipci.hikaye_kafa son_yuz_lira 1 [tr|en] [cikti.mp4]
"""
from __future__ import annotations

import asyncio
import math
import random
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from .hikaye import (SES, SR, YAZI, H, W, FPS, _m, _mp3_oku, _muzik, _pil_yaz, _tts_kelimeli, _vus, buyuk, hikaye_oku,
                     soru_karti)
from .kayit import _PENCERESIZ, arac

SIYAH = (22, 22, 26)


# ---------------- karakter ----------------
def _kalin_cizgi(d, p0, p1, w, renk=SIYAH):
    d.line([p0, p1], fill=renk, width=int(w))
    for p in (p0, p1):
        d.ellipse((p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2), fill=renk)


def _kas(d, cx, cy, uz, kal, aci, ters):
    """Kaş: kalın yuvarlak uçlu çizgi. aci>0: iç uç aşağıda (kızgın)."""
    a = math.radians(aci) * (-1 if ters else 1)
    dx, dy = math.cos(a) * uz / 2, math.sin(a) * uz / 2
    _kalin_cizgi(d, (cx - dx, cy - dy), (cx + dx, cy + dy), kal)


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
@lru_cache(maxsize=8)
def arka_plan(yer: str) -> np.ndarray:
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
    a = p[:, :, 3:4].astype(np.float32) / 255
    img[ay0:ay1, ax0:ax1] = (img[ay0:ay1, ax0:ax1] * (1 - a) + p[:, :, :3] * a).astype(np.uint8)


@lru_cache(maxsize=64)
def _damga(metin: str, renk: tuple) -> np.ndarray:
    """Kırmızı/mavi 'İFLAS' damgası (çift çerçeveli)."""
    from PIL import Image, ImageDraw
    from .hikaye import _font
    f = _font(110)
    w = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(metin, font=f)) + 110
    im = Image.new("RGBA", (w, 230), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = tuple(renk[::-1])
    d.rounded_rectangle((6, 6, w - 6, 224), radius=26, fill=(255, 255, 255, 235), outline=r + (255,), width=14)
    d.rounded_rectangle((26, 26, w - 26, 204), radius=16, outline=r + (255,), width=6)
    d.text((55, 50), metin, font=f, fill=r + (255,))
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
    rak = re.sub(r"\D", "", hedef)
    if not rak:
        return hedef
    n = int(int(rak) * min(1.0, u) ** 0.6)
    s = f"{n:,}".replace(",", ".")
    return re.sub(r"[\d.]+", s, hedef, count=1)


def _ses_efekti(tur: str) -> np.ndarray:
    t = np.arange(int(0.5 * SR)) / SR
    if tur == "damga":      # tok "güm"
        return (np.sin(2 * np.pi * 70 * t) * np.exp(-t * 14) * 0.7 +
                np.random.default_rng(1).standard_normal(len(t)) * np.exp(-t * 40) * 0.25).astype(np.float32)
    # para sesi "çiling"
    return (sum(np.sin(2 * np.pi * f * t) for f in (1568, 2093, 2637)) * np.exp(-t * 7) * 0.12).astype(np.float32)


# ---------------- video ----------------
def bolum_video(hid: str, bolum: int | str, cikti: Path, dil: str = "tr") -> dict:
    import json
    import cv2
    h = hikaye_oku(hid)
    b = h["bolumler"][str(bolum)]
    ses_adi = SES.get(dil, SES["tr"])
    tarifler = {ad: json.dumps(t, sort_keys=True) for ad, t in h["karakterler"].items()}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        parcalar, t = [], 0.0
        for i, s in enumerate(b["sahneler"]):
            yol = td / f"a{i}.mp3"
            kel = asyncio.run(_tts_kelimeli(_m(s, "metin", dil), ses_adi, yol))
            x = _mp3_oku(yol)
            parcalar.append((t, x, kel))
            t += len(x) / SR + 0.3
        kart_bas = t + 0.2
        b = {**b, **{k: _m(b, k, dil) for k in ("soru", "a", "b", "kapanis")}}
        yol = td / "kart.mp3"
        asyncio.run(_tts_kelimeli(f"{b['soru']} A: {b['a']} B: {b['b']} {b['kapanis']}", ses_adi, yol))
        kart_ses = _mp3_oku(yol)
        sure = kart_bas + len(kart_ses) / SR + 1.6
        sahne_bas = [p[0] for p in parcalar] + [kart_bas]
        # ses
        n = int(sure * SR)
        ana = np.zeros(n, np.float32)
        for bas, x in [(p[0], p[1]) for p in parcalar] + [(kart_bas, kart_ses)]:
            s0 = int(bas * SR)
            ana[s0:s0 + len(x)] += x[: n - s0]
        muzik = _muzik(sure, sum(map(ord, hid)))
        konusma = np.convolve(np.abs(ana) > 0.02, np.ones(SR // 5) / (SR // 5), "same")
        muzik *= 1 - 0.5 * np.clip(konusma * 3, 0, 1)
        for i, s in enumerate(b["sahneler"]):
            bas = sahne_bas[i]
            if i:
                v = _vus(int(0.3 * SR))
                s0 = max(0, int((bas - 0.15) * SR))
                ana[s0:s0 + len(v)] += v[: n - s0] * 0.8
            for tur in ("damga", "sayac"):
                if s.get(tur):
                    e = _ses_efekti(tur)
                    s0 = int((bas + (0.35 if tur == "damga" else 1.0)) * SR)
                    ana[s0:s0 + len(e)] += e[: max(0, n - s0)]
        mono = ana + muzik * 0.7
        mono /= max(1.0, float(np.abs(mono).max()) / 0.95)
        (td / "ses.raw").write_bytes(np.stack([mono, mono], 1).astype(np.float32).tobytes())
        # kelimeler (altyazı + ağız)
        kelimeler = []
        for i, (bas, _x, kel) in enumerate(parcalar):
            kelimeler += [(bas + kb, bas + ke, k, i) for kb, ke, k in kel]
        ust = f"{h['dizi'].get(dil, h['dizi']['tr'])}  ·  {YAZI[dil]['bolum']} {bolum}"
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(td / "ses.raw"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(Path(cikti).resolve())],
            stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
        son = len(b["sahneler"]) - 1
        for f in range(int(sure * FPS)):
            t = f / FPS
            si = max(i for i, s in enumerate(sahne_bas) if s <= t + 1e-6)
            kart = si > son
            gi = min(si, son)
            sh = b["sahneler"][gi]
            dt = t - sahne_bas[gi]
            img = arka_plan(sh.get("yer", "sokak")).copy()
            konusuyor = any(kb <= t <= ke for kb, ke, _k, i in kelimeler if i == gi)
            yakin = sh.get("kamera") == "genis" and False or sh.get("kamera") == "yakin"
            kisiler = sh.get("kisiler", [])
            for j, ks in enumerate(kisiler):
                konusan = sh.get("konusan", ks["id"] if yakin else None) == ks["id"]
                agiz = ("acik" if (f // 3) % 2 == 0 else "yarim") if (konusan and konusuyor and not kart) else ""
                goz = (t + j * 1.3) % 3.4 < 0.12
                spr = karakter_sprite(tarifler[ks["id"]], ks.get("ifade", "normal"), agiz, goz)
                giris = min(1.0, dt / 0.22)
                pop = 0.85 + 0.15 * (1 - (1 - giris) ** 3)
                sallan = math.sin(t * 2.2 + j) * 8
                if yakin:      # yakın çekim: kafa ekranı doldurur, yavaşça yaklaşır
                    olcek = 1.6 * pop * (1 + 0.05 * min(1.0, dt / 4))
                    x, y = W / 2, 1230 + sallan
                else:
                    olcek = 0.7 * ks.get("olcek", 1.0) * pop
                    x = W * (0.5 + (ks.get("x", 0.5) - 0.5) * 1.15)
                    y = 1380 + (1 - ks.get("olcek", 1.0)) * 140 + sallan
                _yapistir(img, spr, x, y, olcek)
            if not kart:
                if sh.get("damga") and dt > 0.35:
                    u = min(1.0, (dt - 0.35) / 0.18)
                    _yapistir(img, _damga(buyuk(sh["damga"]["metin"]) if dil == "tr" else sh["damga"]["metin"].upper(),
                                          tuple(sh["damga"].get("renk", [40, 40, 220]))),
                              W / 2, 1270 if yakin else 520, 2.2 - 1.2 * u, -7)   # yakında çeneye, genişte üste
                if sh.get("sayac") and dt > 0.2:
                    u = min(1.0, (dt - 0.2) / 0.8)
                    _yapistir(img, _sayac_resmi(_sayac_metni(sh["sayac"]["metin"], u),
                                                tuple(sh["sayac"].get("renk", [60, 200, 90]))),
                              W / 2, 420, 0.8 + 0.2 * min(1.0, dt / 0.15))
                # tek kelime altyazı (söylenen kelime, büyük)
                kel = next((k for kb, ke, k, i in kelimeler if kb - 0.03 <= t <= ke + 0.12 and i == gi), None)
                if kel:
                    _pil_yaz(img, [(kel, (255, 255, 255))], 1560, 104, 12)
            else:
                img = soru_karti(img, t, kart_bas, b, dil)
            # üst şerit
            from .hikaye import _kutu
            _kutu(img, 160, 70, W - 160, 150, (40, 20, 200), 0.85)
            _pil_yaz(img, [(ust, (255, 255, 255))], 108, 40, 4, 720)
            if 0 < si and t - sahne_bas[si] < 0.08:      # sert kesme + kısa flaş
                img = cv2.addWeighted(img, 0.6, np.full_like(img, 255), 0.4, 0)
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        ff.wait()
    return {"yol": cikti, "sure": round(sure, 1), "baslik": h["dizi"].get(dil, h["dizi"]["tr"]), "bolum": int(bolum),
            "soru": b["soru"], "a": b["a"], "b": b["b"]}


if __name__ == "__main__":
    a = sys.argv[1:]
    hid = a[0] if a else "son_yuz_lira"
    bolum = a[1] if len(a) > 1 else "1"
    dil = a[2] if len(a) > 2 else "tr"
    out = Path(a[3]) if len(a) > 3 else Path(f"{hid}_b{bolum}_{dil}.mp4")
    print(bolum_video(hid, bolum, out, dil))
