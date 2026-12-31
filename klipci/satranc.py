"""Satranç bulmacası reels (SATRANC_TR / SATRANC_EN hesapları): eğik 3B tahta, gölgeli taşlar, dar uzun başlık,
geri sayım, "süre doldu", hamle hamle çözüm (hamle çipleri, !! ve # rozetleri, parıltılı mat), mat teması ve yorum
çağrısı. Sesler kodla üretilir (ücretsiz): sakin düşünme müziği, taş kalkma / konma / alma, şah, fedakarlık, mat.
Bulmacalar Lichess'in açık bulmaca arşivinden (CC0, ücretsiz) bir kez indirilir; 1200-2000 puan, 2 ve 3 hamlede mat.
Açılış seslendirmesi (Yusuf'un yapay zekâya okuttuğu): satranc_veri/acilis_tr_3.mp3 gibi dosya varsa videonun başına
eklenir, konuşurken müzik kısılır. 1080x1920, 30 fps."""
from __future__ import annotations

import csv
import io
import json
import logging
import math
import random
import subprocess
import tempfile
import wave
from pathlib import Path

import chess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .kayit import arac, _PENCERESIZ

log = logging.getLogger(__name__)
VERI = Path(__file__).resolve().parent / "satranc_veri"
W, H, FPS = 1080, 1920, 30
F_BLACK = str(VERI / "InterDisplay-Black.otf")
F_BOLD = str(VERI / "Inter-ExtraBold.otf")
F_GLY = str(VERI / "DejaVuSans.ttf")
GLY = {"k": "\u265a", "q": "\u265b", "r": "\u265c", "b": "\u265d", "n": "\u265e", "p": "\u265f"}
ACIK, KOYU = (236, 228, 204), (78, 104, 158)
SARI = (255, 196, 40)
TB = 960                     # düz tahta boyu (iç), kare 120
KS = TB // 8
CER = 34                     # çerçeve kalınlığı
FT = TB + 2 * CER            # düz tahta + çerçeve
# tahtanın ekrandaki eğik hali (alt kenar geniş, üst biraz dar: hafif yukarıdan bakış)
UST_Y, ALT_Y = 470, 1370
DST = np.float32([[95, UST_Y], [W - 95, UST_Y], [W - 30, ALT_Y], [30, ALT_Y]])
SRC = np.float32([[0, 0], [FT, 0], [FT, FT], [0, FT]])
MAT_P = cv2.getPerspectiveTransform(SRC, DST)

M = {
    "tr": {"baslik": "{n} HAMLEDE MAT", "alt": "GÖREBİLİR MİSİN?", "w": "BEYAZ OYNAR", "b": "SİYAH OYNAR", "etiket": "GÜNÜN BULMACASI",
           "durdur": "DÜŞÜNMEK İÇİN VİDEOYU DURDUR", "cozum": "ÇÖZÜM", "bul": "BULABİLDİN Mİ?", "yorum": "YORUMA", "veya": "YA DA",
           "evet": "EVET", "hayir": "HAYIR", "takip": "HER GÜN YENİ BULMACA İÇİN TAKİP ET", "ciftesah": "ÇİFTE ŞAH", "zorunlu": "ZORUNLU",
           "sah": "ŞAH", "sure": "SÜRE DOLDU", "fedakarlik": "FEDAKARLIK!", "mat": "MAT!", "yazar": "YAZ"},
    "en": {"baslik": "MATE IN {n}", "alt": "CAN YOU SEE IT?", "w": "WHITE TO MOVE", "b": "BLACK TO MOVE", "etiket": "DAILY PUZZLE",
           "durdur": "PAUSE IF YOU NEED MORE TIME", "cozum": "THE SOLUTION", "bul": "DID YOU FIND IT?", "yorum": "COMMENT", "veya": "OR",
           "evet": "YES", "hayir": "NO", "takip": "FOLLOW FOR A NEW PUZZLE EVERY DAY", "ciftesah": "DOUBLE CHECK", "zorunlu": "FORCED",
           "sah": "CHECK", "sure": "TIME'S UP", "fedakarlik": "SACRIFICE!", "mat": "CHECKMATE", "yazar": ""},
}


_FONT: dict = {}


def font(yol, boy):
    k = (yol, int(boy))
    if k not in _FONT:
        _FONT[k] = ImageFont.truetype(yol, int(boy))
    return _FONT[k]


def yazi_img(metin, boy, renk, kenar=0, yol=F_BLACK, dar=0.8, aralik=0):
    """Metni RGBA olarak çizer; dar < 1 ise yatayda sıkıştırıp ince uzun başlık yazısı yapar."""
    fn = font(yol, boy)
    if aralik:
        metin = (" " * 0).join(metin)
    x0, y0, x1, y1 = fn.getbbox(metin, stroke_width=kenar)
    w, h = x1 - x0 + 20 + aralik * len(metin), y1 - y0 + 20
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if aralik:
        x = 10
        for ch in metin:
            d.text((x - x0, 10 - y0), ch, font=fn, fill=renk, stroke_width=kenar, stroke_fill=(0, 0, 0))
            x += d.textlength(ch, font=fn) + aralik
    else:
        d.text((10 - x0, 10 - y0), metin, font=fn, fill=renk, stroke_width=kenar, stroke_fill=(0, 0, 0))
    if dar != 1:
        im = im.resize((max(1, int(w * dar)), h), Image.LANCZOS)
    return im


def gradyan_yazi(metin, boy, ust, alt, dar=0.8):
    m = yazi_img(metin, boy, (255, 255, 255), 0, dar=dar)
    a = np.asarray(m)[:, :, 3]
    h = a.shape[0]
    t = np.linspace(0, 1, h)[:, None, None]
    rgb = (np.array(ust) * (1 - t) + np.array(alt) * t) * np.ones((1, a.shape[1], 1))
    im = Image.fromarray(np.dstack([rgb.astype(np.uint8), a]))
    golge = Image.new("RGBA", im.size, (0, 0, 0, 0))
    golge.putalpha(Image.fromarray(a).filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.8)))
    out = Image.new("RGBA", (im.width + 10, im.height + 14), (0, 0, 0, 0))
    out.alpha_composite(golge, (5, 10))
    out.alpha_composite(im, (2, 2))
    return out


def koy_orta(base, img, y, x=None):
    x = (W - img.width) // 2 if x is None else int(x - img.width / 2)
    base.alpha_composite(img, (int(x), int(y)))


def pill(metin, nokta=SARI, boy=26):
    t = yazi_img(metin, boy, (235, 238, 255), 0, yol=F_BOLD, dar=1.0, aralik=3)
    w, h = t.width + 70, t.height + 18
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=(20, 22, 48, 220), outline=(90, 96, 150, 255), width=2)
    d.ellipse((22, h / 2 - 7, 36, h / 2 + 7), fill=nokta)
    im.alpha_composite(t, (46, (h - t.height) // 2))
    return im


# ---------------- arka plan ----------------
def arka_yap():
    y = np.linspace(0, 1, H)[:, None, None]
    ust, orta, alt = np.array([22, 26, 64]), np.array([34, 30, 92]), np.array([14, 12, 36])
    c = np.where(y < 0.5, ust * (1 - y * 2) + orta * y * 2, orta * (1 - (y - 0.5) * 2) + alt * (y - 0.5) * 2) * np.ones((1, W, 1))
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((xx - W / 2) / 520) ** 2 + ((yy - 900) / 560) ** 2))
    c = c + glow[:, :, None] * np.array([40, 46, 110])
    vin = 1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.7)) ** 2)
    c = c * np.clip(vin, 0.35, 1)[:, :, None]
    return Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).convert("RGBA")


YILDIZ = np.random.default_rng(3).uniform([0, 0, 0.5, 0], [W, H, 2.5, 6.28], (90, 4))


def yildizlar(im, t):
    d = ImageDraw.Draw(im)
    for x, y, r, f in YILDIZ:
        a = int(70 + 70 * math.sin(t * 1.5 + f))
        yy = (y - t * 12 * r) % H
        d.ellipse((x - r, yy - r, x + r, yy + r), fill=(180, 190, 255, a))


# ---------------- taşlar ----------------
_TAS = {}


def tas_img(p, boy=KS):
    key = (p.symbol(), boy)
    if key in _TAS:
        return _TAS[key]
    S = boy * 2
    fn = font(F_GLY, S * 0.98)
    g = GLY[p.symbol().lower()]
    mask = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(mask)
    w = d.textlength(g, font=fn)
    d.text(((S - w) / 2, -S * 0.05), g, font=fn, fill=255)
    a = np.asarray(mask).astype(np.float32) / 255
    yy = np.linspace(0, 1, S)[:, None]
    if p.color == chess.WHITE:
        ust, alt, ken = np.array([255, 255, 252]), np.array([205, 200, 188]), (40, 36, 34)
    else:
        ust, alt, ken = np.array([88, 88, 100]), np.array([18, 18, 24]), (225, 225, 230)
    rgb = (ust * (1 - yy[..., None]) + alt * yy[..., None]) * np.ones((1, S, 1))
    # kenar çizgisi: maskeyi genişletip farkını boyar
    k = cv2.dilate((a > 0.5).astype(np.uint8), np.ones((9, 9), np.uint8))
    kenar = (k > 0) & (a < 0.5)
    out = np.zeros((S, S, 4), np.float32)
    out[..., :3] = rgb
    out[..., 3] = a * 255
    out[kenar, :3] = ken
    out[kenar, 3] = 255
    # parlama
    par = np.clip(1 - ((yy - 0.25) / 0.25) ** 2, 0, 1) * 40 * (p.color == chess.WHITE)
    out[..., :3] = np.clip(out[..., :3] + par[..., None] * (a[..., None] > 0.5), 0, 255)
    im = Image.fromarray(out.astype(np.uint8)).resize((boy, boy), Image.LANCZOS)
    # gölge
    sh = Image.new("RGBA", (boy + 16, boy + 16), (0, 0, 0, 0))
    al = im.getchannel("A").filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * 0.55))
    sh.paste(Image.new("RGBA", im.size, (0, 0, 10, 255)), (10, 12), al)
    sh.alpha_composite(im, (2, 0))
    _TAS[key] = sh
    return sh


# ---------------- düz tahta ----------------
def kare_xy(sq):
    return CER + chess.square_file(sq) * KS, CER + (7 - chess.square_rank(sq)) * KS


def merkez(sq):
    x, y = kare_xy(sq)
    return x + KS / 2, y + KS / 2


def duz_tahta(b, gizle=(), sari=(), kirmizi=(), oklar=(), hayalet=None, rozet=None, halka=None, t=0.0):
    im = Image.new("RGBA", (FT, FT), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, FT - 1, FT - 1), 26, fill=(28, 30, 52), outline=(70, 76, 120), width=4)
    d.rounded_rectangle((CER - 6, CER - 6, CER + TB + 6, CER + TB + 6), 8, fill=(12, 12, 24))
    kf = font(F_BOLD, 18)
    for sq in chess.SQUARES:
        x, y = kare_xy(sq)
        acik = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
        r = ACIK if acik else KOYU
        if sq in sari:
            r = tuple(int(c * 0.45 + k * 0.55) for c, k in zip(r, (250, 205, 70)))
        if sq in kirmizi:
            r = tuple(int(c * 0.3 + k * 0.7) for c, k in zip(r, (235, 60, 80)))
        d.rectangle((x, y, x + KS, y + KS), fill=r)
    for i in range(8):
        d.text((CER + i * KS + KS - 18, CER + TB - 24), "abcdefgh"[i], font=kf, fill=(70, 80, 110))
        d.text((CER + 5, CER + i * KS + 3), str(8 - i), font=kf, fill=(70, 80, 110))
    for sq in kirmizi:                                   # şah altında kırmızı parıltı
        cx, cy = merkez(sq)
        gl = Image.new("RGBA", (FT, FT), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse((cx - 80, cy - 80, cx + 80, cy + 80), fill=(255, 60, 80, 130))
        im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(26)))
    for a_, b_, renk in oklar:
        ok_ciz(im, a_, b_, renk)
    for sq, p in b.piece_map().items():
        if sq in gizle:
            continue
        x, y = kare_xy(sq)
        im.alpha_composite(tas_img(p), (int(x - 2), int(y - 4)))
    if hayalet is not None:
        p, x, y, olc = hayalet
        ti = tas_img(p, int(KS * olc))
        im.alpha_composite(ti, (int(x - (ti.width - KS) / 2), int(y - (ti.height - KS) / 2)))
    if halka is not None:                               # hamle yapan taşın etrafında beyaz ışık halkası
        sq, u = halka
        cx, cy = merkez(sq)
        gl = Image.new("RGBA", (FT, FT), (0, 0, 0, 0))
        rr = 58 + 30 * u
        ImageDraw.Draw(gl).ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(255, 255, 235, int(230 * (1 - u))), width=6)
        im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(2)))
    if rozet is not None:                               # "!!", "#", "?" rozetleri
        sq, yazi_, renk = rozet
        cx, cy = merkez(sq)
        bx, by = cx + 34, cy - 40
        d = ImageDraw.Draw(im)
        d.ellipse((bx - 24, by - 24, bx + 24, by + 24), fill=renk, outline=(255, 255, 255), width=4)
        fi = yazi_img(yazi_, 30, (255, 255, 255), 0, yol=F_BLACK, dar=1.0)
        im.alpha_composite(fi, (int(bx - fi.width / 2), int(by - fi.height / 2)))
    return im


def ok_ciz(im, a_, b_, renk):
    ax, ay = merkez(a_)
    bx, by = merkez(b_)
    an = math.atan2(by - ay, bx - ax)
    bx2, by2 = bx - 30 * math.cos(an), by - 30 * math.sin(an)
    gl = Image.new("RGBA", (FT, FT), (0, 0, 0, 0))
    d = ImageDraw.Draw(gl)
    d.line((ax, ay, bx2, by2), fill=renk + (160,), width=34)
    im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(im)
    d.line((ax, ay, bx2, by2), fill=renk + (240,), width=20)
    uc = [(bx + 4 * math.cos(an), by + 4 * math.sin(an)),
          (bx2 - 30 * math.cos(an - 0.9), by2 - 30 * math.sin(an - 0.9)),
          (bx2 - 30 * math.cos(an + 0.9), by2 - 30 * math.sin(an + 0.9))]
    d.polygon(uc, fill=renk + (255,))


def tahtayi_koy(base, duz, t):
    """Düz tahtayı eğip gölgesi ve arkadaki ışıkla sahneye yerleştirir."""
    arr = np.asarray(duz)
    egik = cv2.warpPerspective(arr, MAT_P, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    eg = Image.fromarray(egik)
    # alt gölge
    al = eg.getchannel("A").point(lambda v: int(v * 0.7)).filter(ImageFilter.GaussianBlur(26))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", (W, H), (0, 0, 8, 255)), (0, 0), al)
    base.alpha_composite(sh, (0, 34))
    base.alpha_composite(eg)


def ekran_xy(x, y):
    v = MAT_P @ np.array([x, y, 1.0])
    return v[0] / v[2], v[1] / v[2]


def kivilcim(base, sq, u, seed=0):
    """Matta taşın çevresinde saçılan altın parıltılar."""
    cx, cy = ekran_xy(*merkez(sq))
    rng = np.random.default_rng(seed)
    d = ImageDraw.Draw(base)
    for _ in range(70):
        a = rng.uniform(0, 6.28); v = rng.uniform(80, 300); r = rng.uniform(2, 6)
        x, y = cx + math.cos(a) * v * u, cy + math.sin(a) * v * u - 40 * u
        al = int(255 * max(0.0, 1 - u))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, rng.integers(180, 240), 90, al))
    gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rr = 60 + 260 * u
    ImageDraw.Draw(gl).ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(255, 210, 90, int(200 * (1 - u))), width=int(30 * (1 - u)) + 2)
    base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(8)))


def cipler(base, liste, y, solgun=1.0):
    """Altta biriken hamle çipleri: '1. Nh6+'  'Kh8'  '2. Qg8+!!' ..."""
    ims = []
    for metin, beyaz, unlem in liste:
        t = yazi_img(metin, 30, (255, 255, 255), 0, yol=F_BOLD, dar=1.0)
        u = yazi_img(unlem, 30, (60, 230, 140), 0, yol=F_BLACK, dar=1.0) if unlem else None
        w = t.width + (u.width - 8 if u else 0) + 22
        im = Image.new("RGBA", (w, 56), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, 55), 12, fill=(46, 42, 32, 235) if beyaz else (40, 48, 86, 235),
                            outline=(150, 130, 80, 255) if beyaz else (90, 100, 160, 255), width=2)
        im.alpha_composite(t, (10, (56 - t.height) // 2))
        if u:
            im.alpha_composite(u, (10 + t.width - 8, (56 - u.height) // 2))
        ims.append(im)
    top = sum(i.width for i in ims) + 10 * (len(ims) - 1)
    x = (W - top) / 2
    for i in ims:
        if solgun < 1:
            i = i.copy(); i.putalpha(i.getchannel("A").point(lambda v: int(v * solgun)))
        base.alpha_composite(i, (int(x), int(y)))
        x += i.width + 10


# ---------------- video ----------------
def uret(fen, cozum, n, tema, tema_alt, dil, cikis, etiket=None, acilis_ses=None):
    """Bulmaca videosunu çizer. Kareler doğrudan ffmpeg'e akar (bellek dolmaz); ses sonra eklenir. Süreyi döndürür."""
    T = M[dil]
    td = Path(tempfile.mkdtemp(prefix="satranc_"))
    sessiz = td / "goruntu.mp4"
    ff = subprocess.Popen([arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                           "-pix_fmt", "yuv420p", str(sessiz)], stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
    tr = dil == "tr"
    ARKA = arka_yap()
    b0 = chess.Board(fen)
    kareler, olay = [], []
    mat_t = None
    zaman = [0.0]

    def yeni():
        im = ARKA.copy()
        yildizlar(im, zaman[0])
        return im

    def ekle(im):
        ff.stdin.write(im.convert("RGB").tobytes())
        zaman[0] += 1 / FPS

    sira = T["w"] if b0.turn == chess.WHITE else T["b"]
    rakip_sah = b0.king(not b0.turn)
    etk = pill(f"{sira}  ·  {etiket or T['etiket']}")
    bas = gradyan_yazi(T["baslik"].format(n=n), 150, (255, 255, 255), (205, 210, 230))
    alt = gradyan_yazi(T["alt"], 96, (255, 214, 80), (245, 150, 20))
    duz0 = duz_tahta(b0, kirmizi=(rakip_sah,), rozet=(rakip_sah, "?", (230, 60, 80)))
    # 1) soru + 5 sn geri sayım
    GIR, GERI = int(2.5 * FPS), 10                       # açılış (seslendirme yeri) + düşünme süresi
    for i in range(GIR + GERI * FPS):
        im = yeni()
        giris = min(1.0, i / 10)
        koy_orta(im, etk, 70)
        s = 0.85 + 0.15 * giris
        koy_orta(im, bas.resize((int(bas.width * s), int(bas.height * s))), 150 + (1 - giris) * 40)
        koy_orta(im, alt, 318)
        tahtayi_koy(im, duz0, zaman[0])
        kalan = GERI - (i - GIR) // FPS if i >= GIR else GERI
        if 1 <= kalan <= GERI and i >= GIR:
            u = ((i - GIR) % FPS) / FPS
            cx, cy = W / 2, 1530
            renk = SARI if kalan > 3 else (240, 70, 80)
            d = ImageDraw.Draw(im)
            d.ellipse((cx - 78, cy - 78, cx + 78, cy + 78), fill=(16, 18, 40, 230), outline=(60, 64, 100), width=8)
            d.arc((cx - 78, cy - 78, cx + 78, cy + 78), -90, -90 + 360 * (1 - u), fill=renk, width=10)
            sy = yazi_img(str(kalan), 104 * (1.15 - 0.15 * min(1, u * 4)), (255, 255, 255) if kalan > 3 else (255, 90, 100), 0, dar=0.85)
            koy_orta(im, sy, cy - sy.height / 2 - 4)
            koy_orta(im, yazi_img("❚❚ " + T["durdur"] if False else T["durdur"], 24, (190, 196, 230), 0, yol=F_BOLD, dar=1.0, aralik=3), 1640)
            if (i - GIR) % FPS == 0:
                olay.append((zaman[0], "tik"))
        ekle(im)
    # 1b) süre doldu
    olay.append((zaman[0], "sure"))
    sure_img = gradyan_yazi(T["sure"], 150, (255, 255, 255), (205, 210, 230))
    merkez = ekran_xy(4.0, 4.0) if False else (W / 2, 920)
    for i in range(int(1.3 * FPS)):
        im = yeni()
        sc = 1.3 - 0.3 * min(1, i / 6)
        koy_orta(im, sure_img.resize((int(sure_img.width * sc), int(sure_img.height * sc))), 150 - (sc - 1) * 60)
        tahtayi_koy(im, duz0, zaman[0])
        u = i / (1.3 * FPS)
        r = 120 + 520 * u
        ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
        dd = ImageDraw.Draw(ov)
        for k_, w_ in ((0, 14), (18, 6)):
            dd.ellipse((merkez[0] - r - k_, merkez[1] - r - k_, merkez[0] + r + k_, merkez[1] + r + k_), outline=(255, 255, 255, int(200 * (1 - u))), width=w_)
        im.alpha_composite(ov.filter(ImageFilter.GaussianBlur(3)))
        ekle(im)
    # 2) çözüm
    cozum_bas = zaman[0]
    olay.append((zaman[0], "cozum"))
    b = b0.copy()
    cips = []
    cozum_pill = pill(T["cozum"])
    for k, uci in enumerate(cozum):
        m = chess.Move.from_uci(uci)
        san = b.san(m)
        beyaz = b.turn == chess.WHITE
        p = b.piece_at(m.from_square)
        bb = b.copy(); bb.push(m)
        # açıklama
        unlem = ""
        aciklama = ""
        if bb.is_checkmate():
            aciklama = T["mat"]
        elif bb.is_check() and len(bb.checkers()) > 1:
            aciklama = T["ciftesah"]
        elif bb.is_check():
            aciklama = T["sah"]
        if k > 0 and b.legal_moves.count() == 1:
            aciklama = T["zorunlu"]
        if k + 1 < len(cozum):                           # sonraki hamle bu taşı alıyorsa: fedakarlık !!
            sm = chess.Move.from_uci(cozum[k + 1])
            if sm.to_square == m.to_square and beyaz == (b0.turn == chess.WHITE):
                unlem, aciklama = "!!", T["fedakarlik"]
        san_g = san
        if tr:
            san_g = san.translate(str.maketrans({"K": "Ş", "Q": "V", "R": "K", "B": "F", "N": "A"}))
        no = (k // 2) + 1 if b0.turn == chess.WHITE else None
        cip_metin = f"{(k // 2) + 1}. {san_g}" if (beyaz and b0.turn == chess.WHITE) else san_g
        baslik_m = san_g if beyaz else "..." + san_g
        san_img = gradyan_yazi(baslik_m, 170, (255, 255, 255), (200, 205, 225))
        acik_img = yazi_img(aciklama, 34, SARI, 0, yol=F_BOLD, dar=1.0, aralik=5) if aciklama else None
        ax, ay = kare_xy(m.from_square)
        bx_, by_ = kare_xy(m.to_square)
        hareket = int(0.6 * FPS)
        indi = zaman[0] + hareket / FPS
        olay.append((zaman[0], "kalk"))
        olay.append((indi, "al" if b.is_capture(m) else "koy"))
        if unlem == "!!":
            olay.append((indi, "fedakarlik"))
        elif bb.is_check() and not bb.is_checkmate():
            olay.append((indi, "sah"))
        olay.append((indi + 0.12, "pop"))
        sure_ = 2.2 if k < len(cozum) - 1 else 1.8
        for i in range(int(sure_ * FPS)):
            im = yeni()
            koy_orta(im, cozum_pill, 70)
            gir = min(1.0, i / 6)
            sc = 1.25 - 0.25 * gir
            koy_orta(im, san_img.resize((int(san_img.width * sc), int(san_img.height * sc))), 140 - (sc - 1) * 60)
            if acik_img is not None and i > 6:
                koy_orta(im, acik_img, 345)
            kir = (bb.king(bb.turn),) if bb.is_check() else ()
            if i < hareket:
                u = 0.5 - 0.5 * math.cos(math.pi * i / hareket)
                duz = duz_tahta(b, gizle=(m.from_square,), sari=(m.from_square, m.to_square), oklar=((m.from_square, m.to_square, SARI),),
                                hayalet=(p, ax + (bx_ - ax) * u, ay + (by_ - ay) * u - 70 * math.sin(math.pi * u), 1.0 + 0.18 * math.sin(math.pi * u)))
            else:
                u2 = min(1.0, (i - hareket) / 12)
                rozet = (m.to_square, unlem, (40, 190, 120)) if unlem else ((m.to_square, "#", (240, 170, 30)) if bb.is_checkmate() else None)
                duz = duz_tahta(bb, sari=(m.from_square, m.to_square), kirmizi=kir, halka=(m.to_square, u2) if u2 < 1 else None, rozet=rozet)
            tahtayi_koy(im, duz, zaman[0])
            cipler(im, cips + ([(cip_metin, beyaz, unlem)] if i >= hareket else []), 1440)
            if bb.is_checkmate() and i >= hareket:
                kivilcim(im, m.to_square, min(1.0, (i - hareket) / 20))
                if i == hareket:
                    olay.append((zaman[0], "mat"))
                    mat_t = zaman[0]
            ekle(im)
        cips.append((cip_metin, beyaz, unlem))
        b = bb
    # 3) tema + 4) yorum çağrısı
    tema_img = gradyan_yazi(tema, 128, (255, 214, 80), (240, 150, 20))
    tema_alt_img = yazi_img(tema_alt, 34, (230, 232, 250), 0, yol=F_BOLD, dar=1.0)
    son = b.peek()
    bul = gradyan_yazi(T["bul"], 120, (255, 255, 255), (205, 210, 230))
    for i in range(int(7 * FPS)):
        im = yeni()
        koy_orta(im, cozum_pill, 70)
        gir = min(1.0, i / 8)
        sc = 1.3 - 0.3 * gir
        koy_orta(im, tema_img.resize((int(tema_img.width * sc), int(tema_img.height * sc))), 140 - (sc - 1) * 50)
        if i > 8:
            koy_orta(im, tema_alt_img, 318)
        duz = duz_tahta(b, sari=(son.from_square, son.to_square), kirmizi=(b.king(b.turn),), rozet=(son.to_square, "#", (240, 170, 30)))
        tahtayi_koy(im, duz, zaman[0])
        if i < 40:
            cipler(im, cips, 1440, solgun=1.0 - max(0, i - 20) / 20)
        if i >= 40:
            g2 = min(1.0, (i - 40) / 8)
            b_im = bul.resize((int(bul.width * (0.8 + 0.2 * g2)), int(bul.height * (0.8 + 0.2 * g2))))
            koy_orta(im, b_im, 1420)
            # YORUM [EVET] YA DA [HAYIR]
            p1 = yazi_img(T["yorum"], 30, (235, 238, 255), 0, yol=F_BOLD, dar=1.0, aralik=4)
            p2 = yazi_img(T["veya"], 30, (235, 238, 255), 0, yol=F_BOLD, dar=1.0, aralik=4)
            e = yazi_img(T["evet"], 44, (255, 255, 255), 0, dar=0.9)
            h = yazi_img(T["hayir"], 44, (255, 255, 255), 0, dar=0.9)
            ew, hw = e.width + 30, h.width + 30
            top = p1.width + 14 + ew + 14 + p2.width + 14 + hw + (14 + yazi_img(T["yazar"], 30, (0, 0, 0), yol=F_BOLD, dar=1.0, aralik=4).width if T["yazar"] else 0)
            x = (W - top) / 2
            yy = 1580
            im.alpha_composite(p1, (int(x), yy + 12)); x += p1.width + 14
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((x, yy, x + ew, yy + 66), 12, fill=(30, 200, 140)); im.alpha_composite(e, (int(x + 15), yy + (66 - e.height) // 2)); x += ew + 14
            im.alpha_composite(p2, (int(x), yy + 12)); x += p2.width + 14
            d.rounded_rectangle((x, yy, x + hw, yy + 66), 12, fill=(235, 60, 80)); im.alpha_composite(h, (int(x + 15), yy + (66 - h.height) // 2)); x += hw + 14
            if T["yazar"]:
                im.alpha_composite(yazi_img(T["yazar"], 30, (235, 238, 255), 0, yol=F_BOLD, dar=1.0, aralik=4), (int(x), yy + 12))
            if i >= 55:
                koy_orta(im, yazi_img(T["takip"], 26, SARI, 0, yol=F_BOLD, dar=1.0, aralik=4), 1690)
        ekle(im)
    sure = zaman[0]
    # ---- ses: sakin düşünme müziği + efektler + (varsa) açılış seslendirmesi ----
    ses = ses_yap(sure, olay, cozum_bas, mat_t, acilis_ses)
    ff.stdin.close()
    ff.wait()
    wv = td / "ses.wav"
    with wave.open(str(wv), "wb") as w_:
        w_.setnchannels(2); w_.setsampwidth(2); w_.setframerate(SR); w_.writeframes((ses * 32000).astype(np.int16).tobytes())
    Path(cikis).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-i", str(sessiz), "-i", str(wv),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(Path(cikis).resolve())],
                   check=True, creationflags=_PENCERESIZ)
    import shutil
    shutil.rmtree(td, ignore_errors=True)
    return sure


SR = 48000


def _t(n):
    return np.arange(n) / SR


def _nota(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _pad(f, sure):
    t = _t(int(sure * SR))
    x = sum(np.sin(2 * np.pi * f * k * t + k) / k ** 1.6 for k in (1, 2, 3)) + 0.4 * np.sin(2 * np.pi * f * 1.004 * t)
    zarf = np.minimum(1, t / 0.6) * np.minimum(1, (sure - t) / 0.8)
    return x * zarf


def _pluck(f, sure=0.9):
    t = _t(int(sure * SR))
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)) * np.exp(-t * 5) * np.minimum(1, t / 0.004)


def _yanki(x, gec=0.28, oran=0.35, kez=4):
    y = x.copy()
    d = int(gec * SR)
    for k in range(1, kez + 1):
        y[d * k:] += x[:len(x) - d * k] * oran ** k
    return y


def ses_yap(sure, olay, cozum_bas, mat_t, acilis_ses=None):
    """Sakin, merak uyandıran düşünme müziği (Am-F-C-G pad + yankılı arpej), geri sayımda tık ve kalp atışı, çözümde
    yumuşak ritim girer, mat anında parlak akor ve zil. Varsa açılış seslendirmesi başta, altında müzik kısılır."""
    n = int((sure + 1) * SR)
    L = np.zeros(n, np.float32)
    R = np.zeros(n, np.float32)
    vur = 60 / 84
    akor = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
    bar = 4 * vur
    t0, k = 0.0, 0
    rng = np.random.default_rng(5)

    def koy(buf, i, x, kat=1.0):
        if i >= n:
            return
        e = min(n, i + len(x))
        buf[i:e] += (x[:e - i] * kat).astype(np.float32)
    while t0 < sure:
        c = akor[k % 4]
        for m in c:
            p = _pad(_nota(m - 12), bar + 0.6) * 0.035
            koy(L, int(t0 * SR), p); koy(R, int(t0 * SR), p, 0.9)
        for j in range(8):
            m = c[[0, 1, 2, 1, 0, 2, 1, 2][j]] + (12 if j % 4 == 3 else 0)
            p = _pluck(_nota(m + 12)) * (0.07 if t0 >= cozum_bas else 0.05)
            pan = 0.5 + 0.35 * math.sin(j)
            i = int((t0 + j * vur / 2) * SR)
            koy(L, i, p, (1 - pan)); koy(R, i, p, pan)
        if t0 + bar > cozum_bas:
            for j in range(4):
                tj = t0 + j * vur
                if tj < cozum_bas:
                    continue
                kt = _t(int(0.25 * SR))
                kick = np.sin(2 * np.pi * (90 - 50 * kt) * kt) * np.exp(-kt * 14) * 0.12
                koy(L, int(tj * SR), kick); koy(R, int(tj * SR), kick)
                hh = rng.standard_normal(int(0.04 * SR)) * np.exp(-_t(int(0.04 * SR)) * 120) * 0.025
                koy(L, int((tj + vur / 2) * SR), hh, 0.7); koy(R, int((tj + vur / 2) * SR), hh)
        t0 += bar
        k += 1
    L = _yanki(L)
    R = _yanki(R, 0.31)
    S = np.zeros(n, np.float32)                                   # efekt kanalı (sonra hafif yankı)

    def tahta(tt, guc=1.0, ton=1.0):                              # ahşap taş sesi: birkaç rezonans + tok gövde + kısa çıtırtı
        x = sum(a * np.sin(2 * np.pi * f * ton * tt) * np.exp(-tt * d) for f, a, d in ((780, 0.5, 45), (1320, 0.35, 60), (2150, 0.22, 80), (3400, 0.1, 120)))
        x = x + np.sin(2 * np.pi * (150 * ton - 60 * tt) * tt) * np.exp(-tt * 22) * 0.9
        x = x + rng.standard_normal(len(tt)) * np.exp(-tt * 260) * 0.6
        return x * guc * np.minimum(1, tt / 0.0008)

    def gurultu_suz(nn, k):
        return np.convolve(rng.standard_normal(nn), np.ones(k) / k, "same")
    for z, tur in olay:
        i = int(z * SR)
        if tur == "tik":                                          # geri sayım: saat tıkı + kalp atışı
            tt = _t(int(0.06 * SR))
            x = np.sin(2 * np.pi * 2200 * tt) * np.exp(-tt * 90) * 0.25
            hb = _t(int(0.5 * SR))
            kalp = (np.sin(2 * np.pi * 55 * hb) * np.exp(-hb * 18) + 0.7 * np.sin(2 * np.pi * 50 * hb) * np.exp(-np.maximum(0, hb - 0.18) * 18) * (hb > 0.18)) * 0.35
            x = np.pad(x, (0, len(kalp) - len(x))) + kalp
        elif tur == "kalk":                                       # taş kalkar: hafif tık + havada süzülme hışırtısı
            tt = _t(int(0.6 * SR))
            x = tahta(tt, 0.18, 1.3) + gurultu_suz(len(tt), 18) * np.sin(np.pi * tt / tt[-1]) ** 2 * 0.3
            x = x + np.sin(2 * np.pi * (500 + 700 * tt / tt[-1]) * tt) * np.sin(np.pi * tt / tt[-1]) ** 2 * 0.03
        elif tur == "koy":                                        # taş konur: tok ahşap "tak"
            tt = _t(int(0.35 * SR))
            x = tahta(tt, 0.75)
        elif tur == "al":                                         # taş alma: sert vuruş + düşen taş + yuvarlanma tıkırtısı
            tt = _t(int(0.9 * SR))
            x = tahta(tt, 1.0, 0.92)
            for gec, g in ((0.07, 0.55), (0.16, 0.3), (0.24, 0.18), (0.30, 0.1), (0.35, 0.06)):
                j = int(gec * SR)
                x[j:] += tahta(tt[: len(tt) - j], g, 1.15 + rng.random() * 0.4)
            x = x + np.sin(2 * np.pi * 70 * tt) * np.exp(-tt * 9) * 0.5            # alt vuruş (darbe hissi)
            x = x + gurultu_suz(len(tt), 6) * np.exp(-tt * 14) * 0.25
        elif tur == "sah":                                        # şah: gerilimli ses (uyumsuz akor kabarır) + derin "dum"
            tt = _t(int(1.1 * SR))
            zarf = np.minimum(1, tt / 0.04) * np.exp(-tt * 2.6)
            x = sum(np.sign(np.sin(2 * np.pi * _nota(m) * tt)) * 0.25 + np.sin(2 * np.pi * _nota(m) * tt) for m in (50, 56, 62)) * zarf * 0.06
            x = np.convolve(x, np.ones(8) / 8, "same")
            x = x + np.sin(2 * np.pi * (60 - 15 * tt) * tt) * np.exp(-tt * 6) * 0.45
        elif tur == "fedakarlik":                                 # fedakarlık: tersine emilen ses, sonra büyük darbe + parıltı
            tt = _t(int(0.6 * SR))
            ters = (gurultu_suz(len(tt), 10) * 0.5 + np.sin(2 * np.pi * (200 + 600 * tt / tt[-1]) * tt) * 0.15) * (tt / tt[-1]) ** 3
            j = max(0, i - len(ters))
            koy(S, j, ters[len(ters) - (i - j):] if i - j < len(ters) else ters)
            tt = _t(int(1.6 * SR))
            x = np.sin(2 * np.pi * (55 - 20 * tt) * tt) * np.exp(-tt * 5) * 0.9
            x = x + gurultu_suz(len(tt), 3) * np.exp(-tt * 6) * 0.3
            x = x + sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * 3) * (tt > dl) for f, dl in ((1568, 0.05), (2093, 0.1), (2637, 0.15))) * 0.05
        elif tur == "sure":                                       # süre doldu: derin vuruş + gong
            tt = _t(int(1.5 * SR))
            x = np.sin(2 * np.pi * (70 - 25 * tt) * tt) * np.exp(-tt * 5) * 0.8
            x = x + sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * dd) for f, dd in ((196, 2.5), (294, 3), (466, 4))) * 0.09
            x = x + gurultu_suz(len(tt), 4) * np.exp(-tt * 12) * 0.2
        elif tur == "pop":                                        # hamle çipi belirir: küçük "pop"
            tt = _t(int(0.08 * SR))
            x = np.sin(2 * np.pi * (900 + 1400 * tt / tt[-1]) * tt) * np.exp(-tt * 50) * 0.12
        elif tur == "cozum":                                      # çözüme geçiş: yükselen süpürme
            tt = _t(int(0.7 * SR))
            x = gurultu_suz(len(tt), 12) * (tt / tt[-1]) ** 2 * 0.35
            x = x + np.sin(2 * np.pi * (300 + 900 * tt / tt[-1]) * tt) * (tt / tt[-1]) * 0.05
            i = max(0, i - len(x))
        elif tur == "mat":                                        # mat: büyük darbe + zil + zafer akoru
            tt = _t(int(2.4 * SR))
            x = np.sin(2 * np.pi * (48 - 18 * tt) * tt) * np.exp(-tt * 3.5) * 1.0
            x = x + gurultu_suz(len(tt), 2) * np.exp(-tt * 3) * 0.25
            x = x + sum(np.sin(2 * np.pi * _nota(m) * tt) * np.exp(-tt * 1.8) * (tt > dl) for m, dl in ((69, 0.05), (73, 0.11), (76, 0.17), (81, 0.23), (85, 0.29))) * 0.08
            x = x + np.sin(2 * np.pi * 2093 * tt) * np.exp(-tt * 3) * 0.08
        else:
            continue
        koy(S, i, x)
    S = S + _yanki(S, 0.09, 0.25, 3) * 0.5                       # oda yankısı
    if mat_t is not None:                                         # matta müzik bir an kısılıp geri gelir
        g = np.ones(n, np.float32)
        j = int(mat_t * SR)
        m_ = min(n - j, int(0.5 * SR))
        g[j:j + m_] = np.linspace(0.3, 1, int(0.5 * SR))[:m_]
        L *= g; R *= g
    L += S
    R += np.concatenate([np.zeros(int(0.004 * SR), np.float32), S[: n - int(0.004 * SR)]])   # hafif stereo genişlik
    if acilis_ses:
        ham = subprocess.run([arac("ffmpeg"), "-loglevel", "error", "-i", str(acilis_ses), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                             capture_output=True, creationflags=_PENCERESIZ).stdout
        v = np.frombuffer(ham, np.int16).astype(np.float32) / 32768
        if len(v):
            v = v / max(1e-6, float(np.abs(v).max())) * 0.85
            i = int(0.3 * SR)
            e = min(n, i + len(v))
            kis = np.ones(n, np.float32)
            kis[i:e] = 0.35
            L *= kis; R *= kis
            koy(L, i, v); koy(R, i, v)
    st = np.stack([L, R], 1)
    rms = float(np.sqrt(np.mean(st ** 2))) + 1e-9
    st = np.tanh(st * (0.13 / rms) * 1.1) / 1.1                  # sesi duyulur seviyeye çek, tepeleri yumuşak sınırla
    return st.astype(np.float32)


# ---------------------------------------------------------------- bulmacalar
ARSIV_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"   # Lichess açık bulmaca arşivi (CC0)
PUAN_ALT, PUAN_UST = 1200, 2000

# Lichess tema adı -> (TR başlık, TR açıklama, EN başlık, EN açıklama)
TEMALAR = {
    "smotheredMate": ("BOĞULMUŞ MAT", "Şah kendi taşlarının arasında sıkıştı.", "SMOTHERED MATE", "The king is trapped by its own pieces."),
    "backRankMate": ("ARKA SIRA MATI", "Şah kendi piyonlarının arkasında kaldı.", "BACK RANK MATE", "The king is trapped behind its own pawns."),
    "anastasiaMate": ("ANASTASİA MATI", "At ve kale şahı kenarda kıskaca aldı.", "ANASTASIA'S MATE", "Knight and rook trap the king on the edge."),
    "arabianMate": ("ARAP MATI", "At ve kale köşedeki şahı bitirdi.", "ARABIAN MATE", "Knight and rook finish the king in the corner."),
    "hookMate": ("KANCA MATI", "At, kale ve piyon birlikte çalıştı.", "HOOK MATE", "Knight, rook and pawn work together."),
    "bodenMate": ("BODEN MATI", "İki fil çapraz ateşle şahı yakaladı.", "BODEN'S MATE", "Two bishops catch the king in a crossfire."),
    "doubleBishopMate": ("ÇİFT FİL MATI", "İki fil yan yana çaprazları kapattı.", "DOUBLE BISHOP MATE", "Two bishops close every diagonal."),
    "dovetailMate": ("KIRLANGIÇ MATI", "Vezir şahı kendi taşlarıyla kapattı.", "DOVETAIL MATE", "The queen seals the king in with its own pieces."),
    "operaMate": ("OPERA MATI", "Kale ve fil arka sırada birleşti.", "OPERA MATE", "Rook and bishop team up on the back rank."),
    "pillsburysMate": ("PILLSBURY MATI", "Kale ve fil kenardaki şahı yakaladı.", "PILLSBURY'S MATE", "Rook and bishop catch the king on the edge."),
    "morphysMate": ("MORPHY MATI", "Fil ve kale köşeyi kapattı.", "MORPHY'S MATE", "Bishop and rook shut the corner."),
    "killBoxMate": ("KUTU MATI", "Kale ve vezir şahı kutuya kapattı.", "KILL BOX MATE", "Rook and queen box the king in."),
    "vukovicMate": ("VUKOVİÇ MATI", "Kale ve at birlikte bitirdi.", "VUKOVIC MATE", "Rook and knight finish it together."),
    "balestraMate": ("BALESTRA MATI", "Fil ve vezir uzaktan bitirdi.", "BALESTRA MATE", "Bishop and queen finish it from afar."),
    "blindSwineMate": ("KÖR DOMUZ MATI", "İki kale yedinci sırada ezdi.", "BLIND SWINE MATE", "Two rooks crush the seventh rank."),
    "triangleMate": ("ÜÇGEN MATI", "Vezir ve kale şahı üçgene aldı.", "TRIANGLE MATE", "Queen and rook trap the king in a triangle."),
    "cornerMate": ("KÖŞE MATI", "Şah köşede çıkış bulamadı.", "CORNER MATE", "The king has no way out of the corner."),
    "epauletteMate": ("APOLET MATI", "Şahın iki yanındaki taşlar yolu kapattı.", "EPAULETTE MATE", "The king's own pieces block both sides."),
    "swallowstailMate": ("KIRLANGIÇ KUYRUĞU", "Vezir şahı kendi taşlarıyla kapattı.", "SWALLOW'S TAIL MATE", "The queen seals the king in."),
}
GENEL = {"sacrifice": ("MUHTEŞEM FEDAKARLIK", "Bir taş verdi, oyunu kazandı.", "BRILLIANT SACRIFICE", "Give up a piece, win the game."),
         "": ("MAT!", "Doğru hamlelerle şah kaçamadı.", "CHECKMATE!", "The right moves leave the king nowhere to go.")}

# arşiv inmezse kullanılacak, elle doğrulanmış birkaç bulmaca (konum: hamle sırası bulmacayı çözende)
YEDEK = [
    {"id": "yedek1", "fen": "r1b2rk1/ppp2Npp/2np4/2b5/2Q5/8/PPP2PPP/R1B3K1 w - - 0 1",
     "cozum": ["f7h6", "g8h8", "c4g8", "f8g8", "h6f7"], "n": 3, "puan": 1500, "tema": "smotheredMate"},
    {"id": "yedek2", "fen": "3r2k1/4Rppp/8/8/6q1/5B2/4QPPP/6K1 w - - 0 1",
     "cozum": ["e7e8", "d8e8", "e2e8"], "n": 2, "puan": 1300, "tema": "backRankMate"},
]


def dogrula(fen: str, cozum: list[str]) -> bool:
    """Hamleler yasal mı ve sonunda mat mı?"""
    try:
        b = chess.Board(fen)
        for u in cozum:
            m = chess.Move.from_uci(u)
            if m not in b.legal_moves:
                return False
            b.push(m)
        return b.is_checkmate()
    except (ValueError, AssertionError):
        return False


def satir_isle(r: dict) -> dict | None:
    """Lichess arşivinin bir satırı -> bulmaca (beyaz oynar, 2-3 hamlede mat, 1200-2000 puan, sevilen) ya da None.
    Arşivde FEN rakibin hamlesinden ÖNCEKİ konumdur; ilk hamle rakibin hamlesidir, gerisi çözüm."""
    try:
        puan = int(r["Rating"])
        sev = int(r.get("Popularity") or 0)
        oyn = int(r.get("NbPlays") or 0)
    except (KeyError, ValueError):
        return None
    temalar = str(r.get("Themes") or "").split()
    n = 2 if "mateIn2" in temalar else (3 if "mateIn3" in temalar else 0)
    if not n or not (PUAN_ALT <= puan <= PUAN_UST) or sev < 85 or oyn < 300:
        return None
    hamleler = str(r.get("Moves") or "").split()
    if len(hamleler) != 2 * n:
        return None
    try:
        b = chess.Board(r["FEN"])
        b.push(chess.Move.from_uci(hamleler[0]))
    except (ValueError, KeyError, AssertionError):
        return None
    if b.turn != chess.WHITE:          # tahta hep beyaz tarafından çiziliyor: sadece "beyaz oynar" bulmacaları
        return None
    cozum = hamleler[1:]
    if not dogrula(b.fen(), cozum):
        return None
    tema = next((t for t in TEMALAR if t in temalar), "sacrifice" if "sacrifice" in temalar else "")
    return {"id": r.get("PuzzleId", ""), "fen": b.fen(), "cozum": cozum, "n": n, "puan": puan, "tema": tema}


def arsivden_oku(akis, adet: int = 4000) -> list[dict]:
    """Açılmış CSV akışından (metin) her türden (2 ve 3 hamle) en çok 'adet' bulmaca toplar, yeterince olunca durur."""
    out: dict[int, list] = {2: [], 3: []}
    for r in csv.DictReader(akis):
        bm = satir_isle(r)
        if bm and len(out[bm["n"]]) < adet:
            out[bm["n"]].append(bm)
            if all(len(v) >= adet for v in out.values()):
                break
    return out[2] + out[3]


def bulmacalari_hazirla(dosya: Path, adet: int = 4000) -> int:
    """Bulmaca listesi yoksa Lichess arşivini indirip süzer (bir kez; ~5-10 dk). Kaç bulmaca olduğunu döndürür."""
    dosya = Path(dosya)
    if dosya.exists():
        try:
            return len(json.loads(dosya.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    import httpx
    import zstandard
    log.info("♟️ Lichess bulmaca arşivi indiriliyor (bir kez)...")
    with httpx.stream("GET", ARSIV_URL, timeout=120, follow_redirects=True) as yanit:
        yanit.raise_for_status()

        class _Akis(io.RawIOBase):
            def __init__(self, it):
                self.it, self.kalan = it, b""

            def readable(self):
                return True

            def readinto(self, b):
                while not self.kalan:
                    try:
                        self.kalan = next(self.it)
                    except StopIteration:
                        return 0
                n = min(len(b), len(self.kalan))
                b[:n], self.kalan = self.kalan[:n], self.kalan[n:]
                return n
        ham = zstandard.ZstdDecompressor().stream_reader(_Akis(yanit.iter_bytes(1 << 16)))
        liste = arsivden_oku(io.TextIOWrapper(ham, encoding="utf-8", newline=""), adet)
    if not liste:
        raise RuntimeError("arşivde uygun bulmaca bulunamadı")
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    log.info("♟️ %d bulmaca hazır", len(liste))
    return len(liste)


def bulmaca_sec(dosya: Path, yapilan: set, rnd: random.Random | None = None) -> dict:
    """Daha önce yapılmamış bir bulmaca: yarısı 2, yarısı 3 hamlede mat. Liste yoksa / bittiyse yedeklerden."""
    rnd = rnd or random.Random()
    try:
        liste = json.loads(Path(dosya).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        liste = []
    kalan = [b for b in liste if b.get("id") not in yapilan] or [b for b in YEDEK if b["id"] not in yapilan] or YEDEK
    n = rnd.choice([2, 3])
    tur = [b for b in kalan if b.get("n") == n] or kalan
    return rnd.choice(tur)


def tema_yazi(tema: str, dil: str) -> tuple[str, str]:
    t = TEMALAR.get(tema) or GENEL.get(tema) or GENEL[""]
    return (t[0], t[1]) if dil == "tr" else (t[2], t[3])


def acilis_dosyasi(dil: str, n: int) -> Path | None:
    """Yusuf'un açılış seslendirmesi: satranc_veri/acilis_tr_3.mp3 (ya da .wav/.m4a/.ogg) varsa."""
    for uz in ("mp3", "wav", "m4a", "ogg"):
        y = VERI / f"acilis_{dil}_{n}.{uz}"
        if y.exists():
            return y
    return None


def cozum_san(fen: str, cozum: list[str], dil: str) -> str:
    """Çözümün okunuşu (açıklama / yorum cevabı için): 1. Ah6+ Şh8 2. Vg8+ Kxg8 3. Af7#"""
    b = chess.Board(fen)
    out = []
    for i, u in enumerate(cozum):
        m = chess.Move.from_uci(u)
        san = b.san(m)
        if dil == "tr":
            san = san.translate(str.maketrans({"K": "Ş", "Q": "V", "R": "K", "B": "F", "N": "A"}))
        out.append((f"{i // 2 + 1}. " if i % 2 == 0 else "") + san)
        b.push(m)
    return " ".join(out)


def video(cikis: Path, bm: dict, dil: str) -> dict:
    """Bulmacadan video yapar; {"sure", "baslik", "tema", "cozum"} döndürür."""
    tema, tema_alt = tema_yazi(bm.get("tema", ""), dil)
    etiket = (f"{bm['puan']} PUAN" if dil == "tr" else f"RATING {bm['puan']}") if bm.get("puan") else None
    sure = uret(bm["fen"], bm["cozum"], bm["n"], tema, tema_alt, dil, str(cikis), etiket=etiket,
                acilis_ses=acilis_dosyasi(dil, bm["n"]))
    return {"sure": float(sure), "tema": tema, "cozum": cozum_san(bm["fen"], bm["cozum"], dil)}
