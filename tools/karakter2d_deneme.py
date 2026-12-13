"""2D karakter parçalarını çiz (PNG, şeffaf): değişken kalınlıkta fırça çizgisi + kafada küre ışığı."""
import cv2, numpy as np, sys, math
OUT = sys.argv[1]
S = 4  # süper örnekleme

def tuval(w, h):
    return np.zeros((h * S, w * S, 4), np.float32)

def kucult(im):
    h, w = im.shape[:2]
    return cv2.resize(im, (w // S, h // S), interpolation=cv2.INTER_AREA)

def kaydet(ad, im):
    im = kucult(im)
    a = im[..., 3:4]
    rgb = np.where(a > 0, im[..., :3] / np.maximum(a, 1e-6), 0)
    o = np.dstack([np.clip(rgb, 0, 1), np.clip(a, 0, 1)])
    cv2.imwrite(f"{OUT}/{ad}.png", (o[..., [2, 1, 0, 3]] * 255).astype(np.uint8))

def maske_cokgen(w, h, pts):
    m = np.zeros((h * S, w * S), np.uint8)
    cv2.fillPoly(m, [np.int32(np.array(pts) * S)], 255, cv2.LINE_AA)
    return m.astype(np.float32) / 255

def boya(im, m, renk):
    c = np.array(renk[::-1] if False else renk, np.float32) / 255
    a = m[..., None]
    im[..., :3] = im[..., :3] * (1 - a) + c * a
    im[..., 3:4] = im[..., 3:4] * (1 - a) + a

def firca_cizgi(m, kalin_px, isik=(-0.7, -0.7)):
    """Maskenin kenarına değişken kalınlıkta mürekkep: sağ-alt kalın, sol-üst ince (örneklerdeki gibi)."""
    k = int(kalin_px * S)
    dis = cv2.dilate((m > 0.5).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
    # kalınlığı yöne göre değiştir: maskeyi sağ-alta kaydırıp genişlet
    kay = np.float32([[1, 0, k * 0.55], [0, 1, k * 0.55]])
    m2 = cv2.warpAffine((m > 0.5).astype(np.uint8), kay, (m.shape[1], m.shape[0]))
    dis2 = cv2.dilate(m2, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(1.2 * k) | 1, int(1.2 * k) | 1)))
    halka = np.maximum(dis, dis2).astype(np.float32)
    return cv2.GaussianBlur(halka, (0, 0), S * 0.6)

def parca(ad, w, h, pts, renk, kalin=3.0, golge=0.18, kure=False):
    im = tuval(w, h)
    m = maske_cokgen(w, h, pts)
    cizgi = firca_cizgi(m, kalin)
    boya(im, cizgi, (22, 20, 24))
    # dolgu + gölge
    yy, xx = np.mgrid[0:h * S, 0:w * S].astype(np.float32)
    ys, xs = np.nonzero(m > 0.5)
    cx, cy = xs.mean(), ys.mean()
    rx, ry = (xs.max() - xs.min()) / 2, (ys.max() - ys.min()) / 2
    if kure:   # düz yüze küre ışığı: sol üst aydınlık, sağ alt hafif gölge + kenarda yumuşak koyulaşma
        nx, ny = (xx - cx) / rx, (yy - cy) / ry
        r2 = np.clip(nx * nx + ny * ny, 0, 1)
        nz = np.sqrt(1 - r2)
        L = np.array([-0.45, -0.55, 0.7]); L /= np.linalg.norm(L)
        d = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
        ton = 0.80 + 0.2 * np.clip(d * 1.25, 0, 1)
    else:
        t = ((xx - cx) / max(rx, 1) * 0.5 + (yy - cy) / max(ry, 1) * 0.5)
        ton = 1 - golge * np.clip(t + 0.3, 0, 1)
    c = np.array(renk, np.float32) / 255
    dolgu = c[None, None, :] * ton[..., None]
    a = m[..., None]
    im[..., :3] = im[..., :3] * (1 - a) + dolgu * a
    im[..., 3:4] = np.maximum(im[..., 3:4], a)
    return im

def elips(cx, cy, rx, ry, n=80, alt_bas=1.0):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n) * (alt_bas if math.sin(2 * math.pi * i / n) > 0 else 1)) for i in range(n)]

def cizgi_ciz(im, pts, kalin, renk=(22, 20, 24)):
    m = np.zeros(im.shape[:2], np.uint8)
    cv2.polylines(m, [np.int32(np.array(pts) * S)], False, 255, int(kalin * S), cv2.LINE_AA)
    boya(im, cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), S * 0.5), renk)

def daire(im, cx, cy, r, renk):
    m = np.zeros(im.shape[:2], np.uint8)
    cv2.circle(m, (int(cx * S), int(cy * S)), int(r * S), 255, -1, cv2.LINE_AA)
    boya(im, m.astype(np.float32) / 255, renk)

# ---- kafa (yumurta, hafif dikey) + yüz
def kafa(ad, ifade):
    W, H = 300, 320
    im = parca(ad, W, H, elips(150, 160, 118, 132, alt_bas=0.96), (250, 249, 246), kalin=5.5, kure=True)
    # yanak pembeliği
    for x in (95, 205):
        m = np.zeros(im.shape[:2], np.float32); cv2.ellipse(m, (x * S, 200 * S), (22 * S, 12 * S), 0, 0, 360, 1, -1)
        m = cv2.GaussianBlur(m, (0, 0), 8 * S) * 0.35
        im[..., :3] = im[..., :3] * (1 - m[..., None]) + np.array([0.96, 0.62, 0.6]) * m[..., None]
    # gözler: yarı kapalı kapak çizgisi + bebek (örneklerdeki "sıkılmış" bakış)
    for s in (-1, 1):
        gx = 150 + s * 42
        if ifade == "saskin":
            daire(im, gx, 150, 20, (22, 20, 24)); daire(im, gx, 150, 15, (255, 255, 255)); daire(im, gx, 152, 7, (22, 20, 24))
        else:
            daire(im, gx, 156, 9, (22, 20, 24))
            cizgi_ciz(im, [(gx - 20, 146 - (4 if ifade == "kizgin" and s < 0 else 0) * s), (gx + 20, 146 + (4 if ifade == "kizgin" else 0) * s * -1)], 6)
            # kapak: göz bebeğinin üst yarısı kapalı
            m = np.zeros(im.shape[:2], np.uint8); cv2.rectangle(m, ((gx - 18) * S, 132 * S), ((gx + 18) * S, 147 * S), 255, -1)
            boya(im, m.astype(np.float32) / 255 * 0, (0, 0, 0))
        # kaş
        if ifade == "kizgin":
            cizgi_ciz(im, [(gx - s * 4 - 22 * s * 0, 118 + 10), (gx + s * 22, 112)], 8)
        elif ifade != "sikkin":
            cizgi_ciz(im, [(gx - 20, 118), (gx, 112), (gx + 20, 118)], 7)
    # ağız
    if ifade in ("normal", "sikkin"):
        cizgi_ciz(im, [(132, 222), (150, 228), (170, 221)], 6)
    elif ifade == "kizgin":
        m = maske_cokgen(W, H, elips(150, 228, 24, 14)); boya(im, m, (40, 14, 18))
    else:
        m = maske_cokgen(W, H, elips(150, 226, 16, 20)); boya(im, m, (40, 14, 18))
    kaydet(ad, im)

# ---- gövde (palto / mont), kol, bacak
def govde(ad, renk):
    W, H = 260, 300
    pts = [(70, 20), (190, 20), (215, 60), (232, 280), (28, 280), (45, 60)]
    im = parca(ad, W, H, pts, renk, kalin=5)
    cizgi_ciz(im, [(130, 30), (130, 270)], 3, tuple(int(c * 0.55) for c in renk))     # fermuar
    for y in (90, 150, 210):
        daire(im, 145, y, 5, (230, 200, 90))
    kaydet(ad, im)

def kol(ad, renk):
    W, H = 60, 170
    im = parca(ad, W, H, [(18, 5), (42, 5), (40, 120), (20, 120)], renk, kalin=4)
    im2 = parca(ad + "x", W, H, elips(30, 140, 20, 22), (120, 80, 50), kalin=4)   # eldiven
    a = im2[..., 3:4]; im[..., :3] = im[..., :3] * (1 - a) + im2[..., :3] * a; im[..., 3:4] = np.maximum(im[..., 3:4], a)
    kaydet(ad, im)

def bacak(ad):
    W, H = 70, 190
    im = tuval(W, H)
    cizgi_ciz(im, [(35, 0), (35, 165)], 9)
    m = maske_cokgen(W, H, elips(42, 172, 26, 13)); boya(im, firca_cizgi(m, 3), (22, 20, 24)); boya(im, m, (70, 50, 38))
    kaydet(ad, im)

for i in ("normal", "kizgin", "saskin", "sikkin"):
    kafa("kafa_" + i, i)
govde("govde_mavi", (40, 110, 160)); govde("govde_kahve", (120, 85, 50))
kol("kol_mavi", (40, 110, 160)); kol("kol_kahve", (120, 85, 50)); bacak("bacak")
print("ok")
