import math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
BLACK = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
BOLD = "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf"

def font(p, s): return ImageFont.truetype(p, int(s))

def radial(w, h, cx, cy, r, c_in, c_out):
    y, x = np.mgrid[0:h, 0:w]
    d = np.clip(np.hypot(x - cx, y - cy) / r, 0, 1)[..., None]
    a = np.array(c_in, float); b = np.array(c_out, float)
    return Image.fromarray((a * (1 - d) + b * d).astype(np.uint8), "RGB")

def linear(w, h, stops, vertical=True):
    t = np.linspace(0, 1, h if vertical else w)
    cols = np.zeros((len(t), 3))
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]; p1, c1 = stops[i + 1]
        m = (t >= p0) & (t <= p1)
        k = ((t[m] - p0) / (p1 - p0))[:, None]
        cols[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    arr = np.repeat(cols[:, None, :], w, 1) if vertical else np.repeat(cols[None, :, :], h, 0)
    return Image.fromarray(arr.astype(np.uint8), "RGB")

def glow(base, layer, blur, strength=1.0):
    g = layer.filter(ImageFilter.GaussianBlur(blur))
    for _ in range(int(strength)):
        base.alpha_composite(g)
    base.alpha_composite(layer)

def ball(size, color, hi=(255, 255, 255)):
    """Parlak 3B top (RGBA)."""
    s = size
    y, x = np.mgrid[0:s, 0:s]
    cx = cy = s / 2; r = s / 2 - 2
    d = np.hypot(x - cx, y - cy)
    inside = d <= r
    lx, ly = cx - r * 0.35, cy - r * 0.4
    shade = 1 - np.clip(np.hypot(x - lx, y - ly) / (r * 1.7), 0, 1)
    c = np.array(color, float)
    rgb = c * (0.35 + 0.85 * shade[..., None])
    spec = np.clip(1 - np.hypot(x - (cx - r * 0.38), y - (cy - r * 0.45)) / (r * 0.28), 0, 1) ** 2
    rgb = rgb * (1 - spec[..., None]) + np.array(hi) * spec[..., None]
    rim = np.clip((d - r * 0.9) / (r * 0.1), 0, 1)[..., None]
    rgb = rgb * (1 - rim * 0.45)
    a = np.clip(r - d + 1, 0, 1) * 255
    img = np.dstack([np.clip(rgb, 0, 255), a]).astype(np.uint8)
    return Image.fromarray(img, "RGBA")

def text_c(d, xy, s, f, fill, stroke=0, sfill=(0, 0, 0)):
    d.text(xy, s, font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=sfill)

def fit_font(path, text, maxw, start):
    s = start
    while s > 10:
        f = font(path, s)
        if f.getbbox(text)[2] - f.getbbox(text)[0] <= maxw:
            return f
        s -= 2
    return font(path, s)

def rot_poly(pts, ang, cx, cy):
    c, s = math.cos(ang), math.sin(ang)
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]

# ---------------- motifler (W x H tuval üzerine, merkez cx,cy, ölçek k) ----------------
def motif_toplar(im, cx, cy, k):
    kx, ky = cx, cy - k * 150          # silahların kesiştiği yer
    for (x, y, col) in ((cx - k * 250, cy + k * 170, (235, 50, 60)), (cx + k * 250, cy + k * 170, (40, 120, 240))):
        sz = int(k * 360)
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).ellipse(
            [x - sz / 2 + k * 10, y - sz / 2 + k * 20, x + sz / 2 + k * 10, y + sz / 2 + k * 20], fill=(0, 0, 0, 140))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(k * 20)))
        gl = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(gl).ellipse(
            [x - sz / 2, y - sz / 2, x + sz / 2, y + sz / 2], fill=col + (200,))
        im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(k * 30)))
        im.alpha_composite(ball(sz, col), (int(x - sz / 2), int(y - sz / 2)))
        de = ImageDraw.Draw(im)
        bak = sz * 0.025 if x < cx else -sz * 0.025
        for ex in (-1, 1):
            exx = x + ex * sz * 0.17 + bak; eyy = y - sz * 0.02
            de.ellipse([exx - sz * 0.075, eyy - sz * 0.075, exx + sz * 0.075, eyy + sz * 0.075], fill="white")
            de.ellipse([exx - sz * 0.035 + bak, eyy - sz * 0.02, exx + sz * 0.035 + bak, eyy + sz * 0.05], fill=(15, 15, 25))
            kas = ([(exx - sz * 0.1, eyy - sz * 0.15), (exx + sz * 0.09, eyy - sz * 0.07)] if ex < 0 else
                   [(exx - sz * 0.09, eyy - sz * 0.07), (exx + sz * 0.1, eyy - sz * 0.15)])
            de.line(kas, fill=(15, 15, 25), width=int(sz * 0.05))
        de.arc([x - sz * 0.12 + bak, y + sz * 0.12, x + sz * 0.12 + bak, y + sz * 0.3], 200, 340, fill=(15, 15, 25), width=int(sz * 0.035))
    W = Image.new("RGBA", im.size, (0, 0, 0, 0)); dw = ImageDraw.Draw(W)
    # kılıç: sol toptan kesişme noktasına
    bx, by = cx - k * 330, cy + k * 60
    ang = math.atan2(ky - by, kx - bx) + math.pi / 2
    L = math.hypot(kx - bx, ky - by) + k * 90
    blade = [(-k * 22, 0), (k * 22, 0), (k * 18, -L * 0.88), (0, -L), (-k * 18, -L * 0.88)]
    dw.polygon(rot_poly(blade, ang, bx, by), fill=(230, 238, 252, 255), outline=(90, 100, 125, 255), width=int(k * 6))
    dw.polygon(rot_poly([(-k * 3, -k * 10), (k * 3, -k * 10), (k * 3, -L * 0.85), (-k * 3, -L * 0.85)], ang, bx, by), fill=(160, 170, 190, 255))
    dw.polygon(rot_poly([(-k * 80, 0), (k * 80, 0), (k * 80, k * 26), (-k * 80, k * 26)], ang, bx, by), fill=(245, 190, 50, 255), outline=(120, 80, 10, 255), width=int(k * 4))
    dw.polygon(rot_poly([(-k * 14, k * 26), (k * 14, k * 26), (k * 14, k * 110), (-k * 14, k * 110)], ang, bx, by), fill=(110, 60, 30, 255))
    # balta: sağ toptan
    ax, ay = cx + k * 330, cy + k * 60
    ang2 = math.atan2(ky - ay, kx - ax) + math.pi / 2
    L2 = math.hypot(kx - ax, ky - ay) + k * 60
    dw.polygon(rot_poly([(-k * 14, k * 110), (k * 14, k * 110), (k * 14, -L2), (-k * 14, -L2)], ang2, ax, ay), fill=(150, 95, 50, 255), outline=(80, 45, 20, 255), width=int(k * 4))
    head = [(k * 10, -L2 + k * 10), (k * 150, -L2 - k * 50), (k * 175, -L2 + k * 40), (k * 150, -L2 + k * 130), (k * 10, -L2 + k * 75)]
    dw.polygon(rot_poly(head, ang2, ax, ay), fill=(205, 215, 230, 255), outline=(90, 100, 125, 255), width=int(k * 6))
    im.alpha_composite(W)
    sp = Image.new("RGBA", im.size, (0, 0, 0, 0)); ds = ImageDraw.Draw(sp)
    for i in range(16):
        a = i / 16 * 2 * math.pi + 0.2
        ln = k * (200 if i % 2 else 120)
        p = [(kx + math.cos(a + 0.25) * k * 20, ky + math.sin(a + 0.25) * k * 20), (kx + math.cos(a) * ln, ky + math.sin(a) * ln),
             (kx + math.cos(a - 0.25) * k * 20, ky + math.sin(a - 0.25) * k * 20)]
        ds.polygon(p, fill=(255, 225, 120, 255))
    ds.ellipse([kx - k * 45, ky - k * 45, kx + k * 45, ky + k * 45], fill=(255, 255, 230, 255))
    glow(im, sp, k * 30, 2)

def motif_kahraman(im, cx, cy, k, renk=(255, 190, 40)):
    # enerji halkaları
    R = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(R)
    for i, rr in enumerate((420, 340)):
        dr.ellipse([cx - k * rr, cy - k * rr, cx + k * rr, cy + k * rr], outline=renk + (255 if i else 170,), width=int(k * (10 if i else 6)))
    for i in range(24):
        a = i / 24 * 2 * math.pi
        r1, r2 = k * 440, k * (520 if i % 2 else 480)
        dr.line([(cx + math.cos(a) * r1, cy + math.sin(a) * r1), (cx + math.cos(a) * r2, cy + math.sin(a) * r2)], fill=renk + (220,), width=int(k * 8))
    glow(im, R, k * 25, 2)
    sz = int(k * 560)
    gl = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(gl).ellipse([cx - sz / 2, cy - sz / 2, cx + sz / 2, cy + sz / 2], fill=renk + (255,))
    im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(k * 60)))
    im.alpha_composite(ball(sz, renk, (255, 255, 230)), (int(cx - sz / 2), int(cy - sz / 2)))
    # şimşek
    bolt = [(k * 40, -k * 210), (-k * 110, k * 30), (-k * 5, k * 30), (-k * 50, k * 220), (k * 120, -k * 40), (k * 15, -k * 40), (k * 70, -k * 210)]
    B = Image.new("RGBA", im.size, (0, 0, 0, 0)); db = ImageDraw.Draw(B)
    pts = [(cx + x, cy + y) for x, y in bolt]
    db.polygon(pts, fill=(255, 255, 255, 255), outline=(120, 60, 0, 255), width=int(k * 10))
    glow(im, B, k * 18, 1)

def motif_karar(im, cx, cy, k, w_alan):
    # A (kırmızı) | B (mavi) kartları, ortada ?
    for sx, harf, col in ((-1, "A", (230, 45, 70)), (1, "B", (40, 120, 245))):
        x = cx + sx * k * 230
        C = Image.new("RGBA", im.size, (0, 0, 0, 0)); dc = ImageDraw.Draw(C)
        dc.rounded_rectangle([x - k * 190, cy - k * 240, x + k * 190, cy + k * 240], radius=int(k * 50), fill=col + (255,))
        glow(im, C, k * 40, 1)
        dc2 = ImageDraw.Draw(im)
        dc2.rounded_rectangle([x - k * 190, cy - k * 240, x + k * 190, cy + k * 240], radius=int(k * 50), outline=(255, 255, 255), width=int(k * 10))
        text_c(dc2, (x, cy + k * 5), harf, font(BLACK, k * 300), (255, 255, 255))
    Q = Image.new("RGBA", im.size, (0, 0, 0, 0)); dq = ImageDraw.Draw(Q)
    dq.ellipse([cx - k * 115, cy - k * 115, cx + k * 115, cy + k * 115], fill=(255, 210, 50, 255), outline=(255, 255, 255, 255), width=int(k * 12))
    glow(im, Q, k * 30, 2)
    text_c(ImageDraw.Draw(im), (cx, cy + k * 4), "?", font(BLACK, k * 170), (30, 20, 40))

def motif_gearly(im, cx, cy, k):
    # dişli + play
    G = Image.new("RGBA", im.size, (0, 0, 0, 0)); dg = ImageDraw.Draw(G)
    n = 10; R1, R2 = k * 330, k * 400
    pts = []
    for i in range(n * 4):
        a = i / (n * 4) * 2 * math.pi
        r = R2 if (i % 4) in (1, 2) else R1
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    dg.polygon(pts, fill=(255, 255, 255, 255))
    dg.ellipse([cx - k * 250, cy - k * 250, cx + k * 250, cy + k * 250], fill=(0, 0, 0, 0))
    glow(im, G, k * 30, 2)
    d = ImageDraw.Draw(im)
    d.ellipse([cx - k * 250, cy - k * 250, cx + k * 250, cy + k * 250], fill=(25, 10, 45))
    P = Image.new("RGBA", im.size, (0, 0, 0, 0)); dp = ImageDraw.Draw(P)
    dp.polygon([(cx - k * 85, cy - k * 140), (cx - k * 85, cy + k * 140), (cx + k * 155, cy)], fill=(255, 70, 160, 255))
    glow(im, P, k * 25, 2)

TEMALAR = {
    "ARENA1": dict(ad="BRAWLVERSE", alt="BALLS", motif="toplar", bg=((70, 20, 110), (10, 5, 25)), vurgu=(255, 200, 60)),
    "ARENA4": dict(ad="BRAWLVERSE", alt="TOPLAR", motif="toplar", bg=((110, 20, 40), (15, 5, 15)), vurgu=(255, 200, 60)),
    "ARENA2": dict(ad="BRAWLVERSE", alt="HEROES", motif="kahraman", bg=((140, 60, 10), (20, 8, 5)), vurgu=(255, 190, 40)),
    "ARENA5": dict(ad="BRAWLVERSE", alt="KAHRAMANLAR", motif="kahraman", bg=((20, 60, 140), (5, 8, 25)), vurgu=(80, 220, 255)),
    "HIKAYE_TR": dict(ad="SEN KARAR VER", alt="A mı B mi?", motif="karar", bg=((45, 25, 70), (8, 5, 15)), vurgu=(255, 210, 50)),
    "HIKAYE_EN": dict(ad="YOU DECIDE", alt="A or B?", motif="karar", bg=((45, 25, 70), (8, 5, 15)), vurgu=(255, 210, 50)),
    "TR": dict(ad="GEARLY", alt="TR", motif="gearly", bg=None, vurgu=(255, 70, 160)),
    "EN": dict(ad="GEARLY", alt="EN", motif="gearly", bg=None, vurgu=(255, 70, 160)),
}

def arka(w, h, t):
    if t["motif"] == "gearly":
        im = linear(w, h, [(0, (40, 10, 80)), (0.55, (220, 40, 120)), (1, (255, 150, 60))])
    else:
        im = radial(w, h, w / 2, h * 0.45, max(w, h) * 0.75, *t["bg"])
    im = im.convert("RGBA")
    # ince ışık çizgileri
    L = Image.new("RGBA", (w, h), (0, 0, 0, 0)); dl = ImageDraw.Draw(L)
    for i in range(-10, 30):
        x = i * w / 18
        dl.line([(x, 0), (x - h * 0.6, h)], fill=(255, 255, 255, 10), width=max(2, w // 300))
    im.alpha_composite(L)
    return im

def ciz_motif(im, t, cx, cy, k):
    m = t["motif"]
    if m == "toplar": motif_toplar(im, cx, cy, k)
    elif m == "kahraman": motif_kahraman(im, cx, cy, k, t["vurgu"])
    elif m == "karar": motif_karar(im, cx, cy, k, im.size[0])
    else: motif_gearly(im, cx, cy, k)

def profil(hesap, t, S=2160):
    im = arka(S, S, t)
    ciz_motif(im, t, S / 2, S * 0.44, S / 1080 * 0.78)
    d = ImageDraw.Draw(im)
    # alt etiket (dairede görünür kalacak şekilde ortada)
    etiket = t["alt"] if t["motif"] != "karar" else t["ad"]
    f = fit_font(BLACK, etiket, S * 0.62, S * 0.13)
    y = S * 0.80
    bb = d.textbbox((S / 2, y), etiket, font=f, anchor="mm")
    pad = S * 0.03
    P = Image.new("RGBA", im.size, (0, 0, 0, 0)); dp = ImageDraw.Draw(P)
    dp.rounded_rectangle([bb[0] - pad * 1.5, bb[1] - pad, bb[2] + pad * 1.5, bb[3] + pad], radius=int(S * 0.05), fill=t["vurgu"] + (255,))
    glow(im, P, S * 0.02, 1)
    d = ImageDraw.Draw(im)
    text_c(d, (S / 2, y), etiket, f, (20, 10, 30))
    if t["motif"] == "gearly":
        text_c(d, (S / 2, S * 0.80), etiket, f, (255, 255, 255))
        d2 = ImageDraw.Draw(im)
        # GEARLY yazısını etiketin içine koy: etiket = 'GEARLY TR'
    im = im.convert("RGB").resize((1080, 1080), Image.LANCZOS)
    return im

def profil_gearly(hesap, t, S=2160):
    im = arka(S, S, t)
    motif_gearly(im, S / 2, S * 0.42, S / 1080 * 0.72)
    d = ImageDraw.Draw(im)
    f = fit_font(BLACK, "GEARLY", S * 0.6, S * 0.16)
    text_c(d, (S / 2, S * 0.79), "GEARLY", f, (255, 255, 255), stroke=int(S * 0.008), sfill=(40, 10, 60))
    f2 = font(BLACK, S * 0.06)
    bb = d.textbbox((S / 2, S * 0.885), t["alt"], font=f2, anchor="mm")
    d.rounded_rectangle([bb[0] - S * 0.03, bb[1] - S * 0.015, bb[2] + S * 0.03, bb[3] + S * 0.015], radius=int(S * 0.02), fill=(30, 10, 50))
    text_c(d, (S / 2, S * 0.885), t["alt"], f2, (255, 220, 120))
    return im.convert("RGB").resize((1080, 1080), Image.LANCZOS)

def banner(hesap, t, W=2560, H=1440):
    im = arka(W, H, t)
    # güvenli alan: ortada 1546x423 (her cihazda görünür) -> motif solda, yazı sağda
    cy = H / 2
    k = 0.40
    mx = W / 2 - 480
    sc = {"karar": 0.62, "gearly": 0.5, "toplar": 0.6, "kahraman": 0.42}[t["motif"]]
    ciz_motif(im, t, mx, cy + (30 if t["motif"] == "toplar" else 0), sc)
    d = ImageDraw.Draw(im)
    x0 = W / 2 - 150
    baslik = t["ad"] if t["motif"] != "gearly" else f"GEARLY {t['alt']}"
    if t["motif"] in ("toplar", "kahraman"):
        baslik = f"{t['ad']} {t['alt']}"
    f = fit_font(BLACK, baslik, 900, 130)
    d.text((x0, cy - 40), baslik, font=f, fill=(255, 255, 255), anchor="lm", stroke_width=6, stroke_fill=(20, 10, 30))
    alt = {"ARENA1": "New battle every day", "ARENA4": "Her gün yeni dövüş", "ARENA2": "Who would win? Daily battles",
           "ARENA5": "Kim kazanır? Her gün yeni dövüş", "HIKAYE_TR": "Hikayenin devamını yorumlar seçiyor",
           "HIKAYE_EN": "The comments write this story", "TR": "En komik GTA 6 anları", "EN": "The funniest GTA 6 moments"}[hesap]
    f2 = fit_font(BOLD, alt, 900, 60)
    d.text((x0 + 4, cy + 65), alt, font=f2, fill=(255, 230, 120) if t["motif"] == "gearly" else t["vurgu"], anchor="lm")
    return im.convert("RGB")

for hesap, t in TEMALAR.items():
    p = profil_gearly(hesap, t) if t["motif"] == "gearly" else profil(hesap, t)
    p.save(OUT / f"{hesap}_profil.png")
    banner(hesap, t).save(OUT / f"{hesap}_kapak.jpg", quality=92)
    print("ok", hesap)
