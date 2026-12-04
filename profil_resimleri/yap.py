"""Sade, sticker tarzı (düz renk + kalın kontur) profil resimleri ve bannerlar."""
import math, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
BLACK = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
BOLD = "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf"
INK = (24, 22, 36)
S = 2160            # çizim boyutu (sonra küçültülür: yumuşak kenar)


def F(p, s): return ImageFont.truetype(p, int(s))


def rot(pts, a, cx, cy):
    c, s = math.cos(a), math.sin(a)
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]


def sticker_poly(d, pts, fill, w):
    d.polygon(pts, fill=fill, outline=INK, width=w)


def top(d, x, y, r, renk, bak=1, kizgin=True, w=28):
    """Düz renk top: kalın kontur, tek parlama lekesi, basit yüz."""
    d.ellipse([x - r + 18, y - r + 26, x + r + 18, y + r + 26], fill=INK)              # düz gölge (offset)
    d.ellipse([x - r, y - r, x + r, y + r], fill=renk, outline=INK, width=w)
    d.ellipse([x - r * 0.55, y - r * 0.62, x - r * 0.2, y - r * 0.38], fill=(255, 255, 255))  # parlama
    for ex in (-1, 1):
        gx, gy = x + ex * r * 0.32 + bak * r * 0.08, y - r * 0.02
        d.ellipse([gx - r * 0.15, gy - r * 0.15, gx + r * 0.15, gy + r * 0.15], fill="white", outline=INK, width=w // 2)
        d.ellipse([gx - r * 0.07 + bak * r * 0.05, gy - r * 0.05, gx + r * 0.07 + bak * r * 0.05, gy + r * 0.09], fill=INK)
        if kizgin:
            if ex < 0:
                d.line([(gx - r * 0.2, gy - r * 0.3), (gx + r * 0.17, gy - r * 0.15)], fill=INK, width=int(r * 0.1))
            else:
                d.line([(gx - r * 0.17, gy - r * 0.15), (gx + r * 0.2, gy - r * 0.3)], fill=INK, width=int(r * 0.1))
    d.line([(x - r * 0.18 + bak * r * 0.08, y + r * 0.38), (x + r * 0.18 + bak * r * 0.08, y + r * 0.33)],
           fill=INK, width=int(r * 0.08))


def kilic(d, bx, by, ang, L, k, w):
    sticker_poly(d, rot([(-44 * k, 0), (44 * k, 0), (38 * k, -L * 0.84), (0, -L), (-38 * k, -L * 0.84)], ang, bx, by),
                 (236, 241, 250), w)
    d.line(rot([(0, -20 * k), (0, -L * 0.8)], ang, bx, by), fill=(175, 185, 205), width=int(10 * k))
    sticker_poly(d, rot([(-120 * k, -10 * k), (120 * k, -10 * k), (120 * k, 34 * k), (-120 * k, 34 * k)], ang, bx, by),
                 (250, 196, 40), w)
    sticker_poly(d, rot([(-26 * k, 34 * k), (26 * k, 34 * k), (26 * k, 140 * k), (-26 * k, 140 * k)], ang, bx, by),
                 (120, 70, 40), w)


def balta(d, bx, by, ang, L, k, w):
    sticker_poly(d, rot([(-26 * k, 140 * k), (26 * k, 140 * k), (26 * k, -L), (-26 * k, -L)], ang, bx, by),
                 (160, 100, 55), w)
    sticker_poly(d, rot([(20 * k, -L + 10 * k), (230 * k, -L - 90 * k), (265 * k, -L + 70 * k), (230 * k, -L + 230 * k),
                         (20 * k, -L + 130 * k)], ang, bx, by), (214, 222, 234), w)


def motif_toplar(d, cx, cy, k):
    w = int(24 * k)
    wk = int(16 * k)
    kx, ky = cx, cy - 230 * k
    top(d, cx - 300 * k, cy + 230 * k, 220 * k, (232, 64, 72), bak=1, w=w)
    top(d, cx + 300 * k, cy + 230 * k, 220 * k, (56, 132, 240), bak=-1, w=w)
    sx, sy = cx - 250 * k, cy + 60 * k
    kilic(d, sx, sy, math.atan2(ky - sy, kx - sx) + math.pi / 2, math.hypot(kx - sx, ky - sy) + 150 * k, k, wk)
    ax, ay = cx + 250 * k, cy + 60 * k
    balta(d, ax, ay, math.atan2(ky - ay, kx - ax) + math.pi / 2, math.hypot(kx - ax, ky - ay) + 70 * k, k, wk)
    yil = []
    for i in range(16):
        a = i / 16 * 2 * math.pi
        r = (120 if i % 2 == 0 else 55) * k
        yil.append((kx + math.cos(a) * r, ky - 40 * k + math.sin(a) * r))
    sticker_poly(d, yil, (255, 236, 90), wk)


def motif_kahraman(d, cx, cy, k, renk, pelerin):
    w = int(26 * k)
    r = 330 * k
    # pelerin
    sticker_poly(d, [(cx - r * 0.75, cy - r * 0.35), (cx + r * 0.75, cy - r * 0.35), (cx + r * 1.35, cy + r * 1.15),
                     (cx + r * 0.5, cy + r * 0.95), (cx, cy + r * 1.2), (cx - r * 0.5, cy + r * 0.95),
                     (cx - r * 1.35, cy + r * 1.15)], pelerin, w)
    top(d, cx, cy, r, renk, bak=0, kizgin=False, w=w)
    # kahraman maskesi (göz bandı)
    mask = [(cx - r * 0.78, cy - r * 0.2), (cx - r * 0.1, cy - r * 0.08), (cx, cy - r * 0.16), (cx + r * 0.1, cy - r * 0.08),
            (cx + r * 0.78, cy - r * 0.2), (cx + r * 0.7, cy + r * 0.14), (cx + r * 0.1, cy + r * 0.12),
            (cx, cy + r * 0.04), (cx - r * 0.1, cy + r * 0.12), (cx - r * 0.7, cy + r * 0.14)]
    sticker_poly(d, mask, INK, 2)
    for ex in (-1, 1):
        gx, gy = cx + ex * r * 0.36, cy - r * 0.03
        d.ellipse([gx - r * 0.13, gy - r * 0.09, gx + r * 0.13, gy + r * 0.09], fill="white")
    d.arc([cx - r * 0.28, cy + r * 0.22, cx + r * 0.28, cy + r * 0.52], 20, 160, fill=INK, width=int(r * 0.07))
    # göğüste yıldız rozeti yerine alında şimşek
    sim = [(10, -95), (-45, 5), (-5, 5), (-25, 85), (40, -15), (0, -15), (25, -95)]
    sticker_poly(d, [(cx + x * r / 330 * 1.3, cy - r * 0.62 + y * r / 330 * 1.3) for x, y in sim], (255, 220, 60),
                 int(14 * k))


def motif_karar(d, cx, cy, k):
    w = int(26 * k)
    for sx, harf, col, ac in ((-1, "A", (232, 64, 72), -0.08), (1, "B", (56, 132, 240), 0.08)):
        x = cx + sx * 245 * k
        kart = rot([(-185 * k, -250 * k), (185 * k, -250 * k), (185 * k, 250 * k), (-185 * k, 250 * k)], ac, x, cy)
        d.polygon([(a + 18 * k, b + 26 * k) for a, b in kart], fill=INK)
        sticker_poly(d, kart, col, w)
        d.text((x, cy + 10 * k), harf, font=F(BLACK, 330 * k), fill="white", anchor="mm",
               stroke_width=int(14 * k), stroke_fill=INK)


def motif_gearly(d, cx, cy, k, bg):
    w = int(26 * k)
    n, R1, R2 = 9, 330 * k, 420 * k
    pts = []
    for i in range(n * 4):
        a = i / (n * 4) * 2 * math.pi - math.pi / 2
        pts.append((cx + math.cos(a) * (R2 if i % 4 in (1, 2) else R1), cy + math.sin(a) * (R2 if i % 4 in (1, 2) else R1)))
    d.polygon([(a + 18 * k, b + 26 * k) for a, b in pts], fill=INK)
    sticker_poly(d, pts, (255, 255, 255), w)
    d.ellipse([cx - 230 * k, cy - 230 * k, cx + 230 * k, cy + 230 * k], fill=bg, outline=INK, width=w)
    sticker_poly(d, [(cx - 70 * k, cy - 120 * k), (cx - 70 * k, cy + 120 * k), (cx + 125 * k, cy)], (255, 214, 60), w)


T = {  # hesap: (dosya, motif, arka plan, banner başlık, banner alt yazı)
    "brawlverse_balls": ("toplar", (255, 196, 46), "BRAWLVERSE BALLS", "a new fight every day"),
    "brawlverse_toplar": ("toplar", (255, 196, 46), "BRAWLVERSE TOPLAR", "her gün yeni maç"),
    "brawlverse_heroes": ("kahraman", (124, 92, 255), "BRAWLVERSE HEROES", "who would actually win?"),
    "brawlverse_kahramanlar": ("kahraman", (124, 92, 255), "BRAWLVERSE KAHRAMANLAR", "kim gerçekten kazanır?"),
    "sen_karar_ver": ("karar", (255, 236, 200), "SEN KARAR VER", "hikayeyi yorumlar yazıyor"),
    "you_decide": ("karar", (255, 236, 200), "YOU DECIDE", "the comments write this story"),
    "gearly_tr": ("gearly", (255, 64, 129), "GEARLY", "gta 6'nın en komik anları"),
    "gearly_en": ("gearly", (255, 64, 129), "GEARLY", "the funniest gta 6 moments"),
}
TR_FARK = {"brawlverse_toplar": (240, 60, 70), "brawlverse_kahramanlar": (20, 170, 150)}  # TR/EN karışmasın


def desen(d, W, H, bg, adim):
    """Çok hafif nokta deseni (düz rengi canlandırır, dikkat çekmez)."""
    koyu = tuple(max(0, int(c * 0.92)) for c in bg)
    for j, y in enumerate(range(0, H + adim, adim)):
        for x in range((j % 2) * adim // 2, W + adim, adim):
            d.ellipse([x - adim * 0.08, y - adim * 0.08, x + adim * 0.08, y + adim * 0.08], fill=koyu)


def ciz(d, motif, cx, cy, k, bg):
    if motif == "toplar":
        motif_toplar(d, cx, cy, k)
    elif motif == "kahraman":
        motif_kahraman(d, cx, cy, k, (255, 214, 60) if bg[0] < 100 else (250, 90, 70), (230, 56, 70) if bg[0] < 100 else (40, 60, 120))
    elif motif == "karar":
        motif_karar(d, cx, cy, k)
    else:
        motif_gearly(d, cx, cy, k, bg)


for ad, (motif, bg, baslik, alt) in T.items():
    bg = TR_FARK.get(ad, bg)
    im = Image.new("RGB", (S, S), bg)
    d = ImageDraw.Draw(im)
    desen(d, S, S, bg, 150)
    ciz(d, motif, S / 2, S * (0.47 if motif != "kahraman" else 0.43), S / 1080 * 0.8, bg)
    im.resize((1080, 1080), Image.LANCZOS).save(OUT / f"{ad}_profil.png")
    # banner 2560x1440 (YouTube); her cihazda görünen orta alan ~1546x423
    W, H = 2560 * 2, 1440 * 2
    b = Image.new("RGB", (W, H), bg)
    db = ImageDraw.Draw(b)
    desen(db, W, H, bg, 160)
    bk = {"toplar": 0.98, "kahraman": 0.78, "karar": 0.95, "gearly": 0.92}[motif]
    ciz(db, motif, W / 2 - 900, H / 2 + (-40 if motif == "toplar" else -90 if motif == "kahraman" else 0), bk, bg)
    yazi_r = INK if sum(bg) > 450 else (255, 255, 255)
    f = F(BLACK, 190)
    while db.textlength(baslik, font=f) > 1750:
        f = F(BLACK, f.size - 6)
    db.text((W / 2 - 300, H / 2 - 70), baslik, font=f, fill=yazi_r, anchor="lm",
            stroke_width=0 if yazi_r == INK else 10, stroke_fill=INK)
    db.text((W / 2 - 292, H / 2 + 110), alt, font=F(BOLD, 105), fill=yazi_r, anchor="lm")
    b.resize((2560, 1440), Image.LANCZOS).save(OUT / f"{ad}_kapak.jpg", quality=93)
    print("ok", ad)
