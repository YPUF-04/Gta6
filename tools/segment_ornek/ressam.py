"""2D karakter parçaları (Segment Zero tarzı): fırça çizgisi (sağ-alt kalın), düz yüze küre ışığı, şapkalar."""
import cv2, numpy as np, math, sys
S = 4
MUREKKEP = (24, 20, 22)

class Tuval:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = np.zeros((h * S, w * S, 4), np.float32)

    def _m(self, ciz):
        m = np.zeros((self.h * S, self.w * S), np.uint8)
        ciz(m)
        return m.astype(np.float32) / 255

    def poly_maske(self, pts):
        return self._m(lambda m: cv2.fillPoly(m, [np.int32(np.array(pts) * S)], 255, cv2.LINE_AA))

    def boya(self, a, renk):
        c = np.array(renk, np.float32) / 255
        a = np.clip(a, 0, 1)[..., None]
        self.im[..., :3] = self.im[..., :3] * (1 - a) + c * a
        self.im[..., 3:4] = self.im[..., 3:4] * (1 - a) + a

    def murekkep(self, m, kalin):
        """değişken kalın dış çizgi: sağ-alt kalın, sol-üst ince"""
        b = (m > 0.5).astype(np.uint8)
        k = max(1, int(kalin * S))
        el = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        ince = cv2.dilate(b, el(int(k * 0.55)))
        kay = cv2.warpAffine(b, np.float32([[1, 0, k * 0.6], [0, 1, k * 0.6]]), (b.shape[1], b.shape[0]))
        kalin_ = cv2.dilate(kay, el(int(k * 0.75)))
        h = np.maximum(ince, kalin_).astype(np.float32)
        self.boya(cv2.GaussianBlur(h, (0, 0), S * 0.5), MUREKKEP)

    def sekil(self, pts, renk, kalin=4.0, golge=0.22, kure=False, isik=(-0.5, -0.6), desen=0.0):
        m = self.poly_maske(pts)
        self.murekkep(m, kalin)
        self.dolgu(m, renk, golge, kure, isik, desen)
        return m

    def dolgu(self, m, renk, golge=0.22, kure=False, isik=(-0.5, -0.6), desen=0.0):
        ys, xs = np.nonzero(m > 0.5)
        if len(xs) == 0:
            return
        yy, xx = np.mgrid[0:self.h * S, 0:self.w * S].astype(np.float32)
        cx, cy = xs.mean(), ys.mean()
        rx, ry = max(1, (xs.max() - xs.min()) / 2), max(1, (ys.max() - ys.min()) / 2)
        nx, ny = (xx - cx) / rx, (yy - cy) / ry
        if kure:      # düz yüzeye küre ışığı (yüz yuvarlak görünür)
            r2 = np.clip(nx * nx + ny * ny, 0, 1)
            nz = np.sqrt(1 - r2)
            L = np.array([isik[0], isik[1], 0.75]); L /= np.linalg.norm(L)
            d = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
            ton = (1 - golge) + golge * np.clip(d * 1.3, 0, 1)
        else:         # kumaş: ışık sol üstten, sağ-alt kenara doğru koyulaşır + kenar gölgesi
            t = np.clip(nx * 0.5 + ny * 0.5 + 0.25, 0, 1)
            kenar = cv2.GaussianBlur((m > 0.5).astype(np.float32), (0, 0), S * 6)
            ton = (1 - golge * t) * (0.82 + 0.18 * kenar)
        if desen:
            g = cv2.GaussianBlur(np.random.default_rng(7).normal(0, 1, m.shape).astype(np.float32), (0, 0), S * 1.2)
            ton = ton * (1 + desen * g)
        # hacim: kenara yakın yerde ışığa bakan taraf parlak (kenar ışığı), karşı taraf koyu (çekirdek gölge)
        ic = cv2.distanceTransform((m > 0.5).astype(np.uint8), cv2.DIST_L2, 5) / S
        kb = np.clip(1 - ic / 9.0, 0, 1) ** 1.6
        nn = np.sqrt(nx * nx + ny * ny) + 1e-4
        yon = (nx * isik[0] + ny * isik[1]) / nn / math.hypot(*isik)
        ton = ton * (1 + 0.2 * kb * np.clip(yon, 0, 1)) * (1 - 0.22 * kb * np.clip(-yon, 0, 1))
        c = np.array(renk, np.float32) / 255
        a = m[..., None]
        self.im[..., :3] = self.im[..., :3] * (1 - a) + np.clip(c * ton[..., None], 0, 1) * a
        self.im[..., 3:4] = np.maximum(self.im[..., 3:4], a)

    def cizgi(self, pts, kalin, renk=MUREKKEP, kapali=False):
        a = self._m(lambda m: cv2.polylines(m, [np.int32(np.array(pts) * S)], kapali, 255, max(1, int(kalin * S)), cv2.LINE_AA))
        self.boya(cv2.GaussianBlur(a, (0, 0), S * 0.4), renk)

    def daire(self, cx, cy, r, renk):
        self.boya(self._m(lambda m: cv2.circle(m, (int(cx * S), int(cy * S)), int(r * S), 255, -1, cv2.LINE_AA)), renk)

    def elips_boya(self, cx, cy, rx, ry, renk, aci=0):
        self.boya(self._m(lambda m: cv2.ellipse(m, (int(cx * S), int(cy * S)), (int(rx * S), int(ry * S)), aci, 0, 360, 255, -1, cv2.LINE_AA)), renk)

    def yumusak_leke(self, cx, cy, rx, ry, renk, guc):
        m = self._m(lambda m: cv2.ellipse(m, (int(cx * S), int(cy * S)), (int(rx * S), int(ry * S)), 0, 0, 360, 255, -1))
        m = cv2.GaussianBlur(m, (0, 0), S * rx * 0.35) * guc
        a = m[..., None] * (self.im[..., 3:4] > 0.5)
        self.im[..., :3] = self.im[..., :3] * (1 - a) + np.array(renk, np.float32) / 255 * a

    def kaydet(self, yol):
        im = cv2.resize(self.im, (self.w, self.h), interpolation=cv2.INTER_AREA)
        cv2.imwrite(yol, (np.clip(im[..., [2, 1, 0, 3]], 0, 1) * 255).astype(np.uint8))


def elips(cx, cy, rx, ry, n=96, a0=0, a1=2 * math.pi):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / (n - 1)), cy + ry * math.sin(a0 + (a1 - a0) * i / (n - 1))) for i in range(n)]


# ------------------------------------------------------------------ kafa
KW, KH = 420, 460        # kafa tuvali; yüz yumurtası ortada, şapka yukarı taşar
YX, YY, YRX, YRY = 210, 285, 122, 138   # yüz merkezi ve yarıçapları

def kafa(yol, tip, agiz="kapali", goz="acik", ifade="sikkin"):
    t = Tuval(KW, KH)
    # şapkanın arka kenarı (yüzün arkasında kalan siper)
    if tip == "cavus":
        t.sekil(elips(YX, YY - 92, 190, 40), (120, 92, 52), kalin=4.5, golge=0.25)
    elif tip == "asker":
        t.sekil(elips(YX, YY - 70, 178, 42), (92, 96, 60), kalin=4.5, golge=0.25)
    # kulaklar (yüzün arkasında, yanlardan taşar)
    for s in (-1, 1):
        t.sekil(elips(YX + s * (YRX - 4), YY + 6, 26, 34), (244, 238, 232), kalin=4.5, golge=0.3, kure=True)
        t.cizgi(elips(YX + s * (YRX + 2), YY + 8, 11, 18, 40, math.pi * (0.5 - 0.5 * s) + 0.6, math.pi * (0.5 - 0.5 * s) + 2.6), 3, (196, 170, 160))
    # yüz
    yuz = elips(YX, YY, YRX, YRY)
    ym = t.sekil(yuz, (250, 248, 244), kalin=5.5, golge=0.34, kure=True)
    # şapka/kask siperinin alnına düşen yumuşak gölge + çene altı sıcak gölge
    golge_m = t._m(lambda m: cv2.ellipse(m, (int(YX * S), int((YY - 96) * S)), (int(150 * S), int(44 * S)), 0, 0, 360, 255, -1))
    golge_m = cv2.GaussianBlur(golge_m, (0, 0), S * 10) * ym * 0.32
    t.im[..., :3] = t.im[..., :3] * (1 - golge_m[..., None]) + np.array([0.55, 0.5, 0.55], np.float32) * golge_m[..., None]
    # sol üstte yumuşak parlama (cilt parlaklığı)
    t.yumusak_leke(YX - 50, YY - 50, 34, 24, (255, 255, 255), 0.35)
    if tip == "cavus":     # öfkeden kızarmış yanaklar
        t.yumusak_leke(YX, YY + 40, 110, 70, (238, 150, 135), 0.45)
    t.yumusak_leke(YX - 70, YY + 45, 26, 15, (240, 150, 140), 0.5)
    t.yumusak_leke(YX + 70, YY + 45, 26, 15, (240, 150, 140), 0.5)
    if tip == "asker":     # çiller
        for dx, dy in ((-78, 38), (-66, 50), (-88, 52), (70, 40), (82, 52), (62, 52)):
            t.daire(YX + dx, YY + dy, 2.6, (170, 110, 80))
        # sarı perçem (kaskın altından)
        for i in range(7):
            x = YX - 90 + i * 30
            t.sekil([(x - 14, YY - 82), (x + 2, YY - 52 - (i % 2) * 10), (x + 16, YY - 84)], (236, 196, 80), kalin=2.5, golge=0.1)
    # gözler: beyaz + renkli iris + bebek + ışıltı, üst kapakla kırpılır (ifade buradan gelir)
    for s in (-1, 1):
        gx, gy = YX + s * 46, YY - 2
        if goz == "kapali":
            t.cizgi([(gx - 20, gy + 2), (gx, gy + 7), (gx + 20, gy + 2)], 6)
        else:
            rx, ry = 21, 19
            beyaz = t._m(lambda m: cv2.ellipse(m, (int(gx * S), int(gy * S)), (int(rx * S), int(ry * S)), 0, 0, 360, 255, -1, cv2.LINE_AA))
            if tip == "cavus":       # kızgın: kapak çizgisi iç uca doğru aşağı eğik
                kapak = [(gx - s * (rx + 6), gy - 4), (gx + s * (rx + 6), gy - 16)]
            else:                    # sıkkın: göz yarıya kadar kapalı
                kapak = [(gx - rx - 6, gy + 1), (gx + rx + 6, gy + 1 + s)]
            (x0, y0), (x1, y1) = kapak
            ust = t._m(lambda m: cv2.fillPoly(m, [np.int32(np.array([(x0, y0), (x1, y1), (x1, gy - 60), (x0, gy - 60)]) * S)], 255, cv2.LINE_AA))
            gor = beyaz * (1 - ust)
            t.murekkep(gor, 2.6)
            t.boya(gor, (252, 252, 250))
            ix, iy = gx + s * 2, gy + (5 if tip == "asker" else 3)
            iris_renk = (92, 62, 40) if tip == "cavus" else (70, 120, 170)
            for r, renk in ((12.5, iris_renk), (6.5, MUREKKEP)):
                d = t._m(lambda m: cv2.circle(m, (int(ix * S), int(iy * S)), int(r * S), 255, -1, cv2.LINE_AA))
                t.boya(d * gor, renk)
            t.boya(t._m(lambda m: cv2.circle(m, (int((ix - 4) * S), int((iy - 4) * S)), int(3.4 * S), 255, -1, cv2.LINE_AA)) * gor, (255, 255, 255))
            # kapağın gölgesi gözün üst kısmında
            gm = cv2.GaussianBlur(ust, (0, 0), S * 2.5) * gor * 0.35
            t.im[..., :3] = t.im[..., :3] * (1 - gm[..., None])
            t.cizgi(kapak, 6.5)
        # kaş
        if tip == "cavus":
            t.cizgi([(gx - s * 26, gy - 24), (gx + s * 24, gy - 44)], 10)   # kızgın kaş: iç uç aşağı
        else:
            t.cizgi([(gx - 20, gy - 34), (gx + 2, gy - 38), (gx + 22, gy - 34)], 7, (200, 150, 60))
    # burun: yumuşak, gölgeli küçük top
    if tip == "cavus":
        t.sekil(elips(YX, YY + 24, 17, 14), (246, 206, 196), kalin=3.5, golge=0.35, kure=True)
    else:
        t.cizgi(elips(YX + 4, YY + 30, 10, 8, 48, 0.3, 2.6), 3.5, (160, 130, 120))
    # bıyık (çavuş)
    if tip == "cavus":
        for s in (-1, 1):
            pts = [(YX, YY + 30), (YX + s * 18, YY + 22), (YX + s * 52, YY + 30), (YX + s * 72, YY + 52), (YX + s * 58, YY + 62),
                   (YX + s * 30, YY + 52), (YX, YY + 50)]
            t.sekil(pts, (205, 200, 192), kalin=3.5, golge=0.25)
    # ağız
    ay = YY + (82 if tip == "cavus" else 66)
    if agiz == "kapali":
        if tip == "cavus":
            t.cizgi([(YX - 22, ay + 4), (YX, ay - 2), (YX + 22, ay + 4)], 6)
        else:
            t.cizgi([(YX - 18, ay), (YX + 2, ay + 6), (YX + 22, ay - 2)], 6)
    else:
        boy = 26 if agiz == "acik" else 14
        m = t.sekil(elips(YX, ay + 4, 26 if tip == "cavus" else 20, boy), (70, 18, 24), kalin=3, golge=0.05)
        t.elips_boya(YX, ay + 4 + boy * 0.5, 14, boy * 0.35, (215, 90, 95))
    # şapkanın ön kısmı
    if tip == "cavus":     # kampanya şapkası: kubbe + ortası çökük + bant + geniş siper
        t.sekil([(YX - 105, YY - 95), (YX - 92, YY - 175), (YX - 40, YY - 205), (YX, YY - 188), (YX + 40, YY - 205),
                 (YX + 92, YY - 175), (YX + 105, YY - 95)], (132, 102, 58), kalin=5, golge=0.28, desen=0.04)
        t.cizgi([(YX, YY - 188), (YX, YY - 150)], 4, (90, 66, 36))
        t.sekil([(YX - 106, YY - 112), (YX + 106, YY - 112), (YX + 106, YY - 94), (YX - 106, YY - 94)], (70, 100, 120), kalin=2.5, golge=0.1)
        t.sekil(elips(YX, YY - 92, 196, 30, a0=0, a1=math.pi), (128, 98, 56), kalin=4.5, golge=0.3)
        t.daire(YX + 85, YY - 102, 6, (200, 170, 90))
    elif tip == "asker":   # Brodie kask: yayvan kubbe + geniş kenar
        t.sekil(elips(YX, YY - 72, 112, 92, a0=math.pi, a1=2 * math.pi) + [(YX + 112, YY - 70), (YX - 112, YY - 70)],
                (104, 108, 66), kalin=5, golge=0.3, desen=0.05)
        t.sekil(elips(YX, YY - 70, 182, 26, a0=0, a1=math.pi), (98, 102, 62), kalin=4.5, golge=0.3)
        t.cizgi([(YX - 172, YY - 66), (YX + 172, YY - 66)], 3, (70, 72, 44))
    t.kaydet(yol)


# ------------------------------------------------------------------ gövde, kol, bacak
def yumusat(pts, tur=3):
    """Chaikin: köşeli çokgeni yumuşak, kıvrımlı hale getir (sevimli çizgi film formu)"""
    for _ in range(tur):
        q = []
        n = len(pts)
        for i in range(n):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            q += [(0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1), (0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1)]
        pts = q
    return pts


def govde(yol, renk, tip):
    t = Tuval(300, 320)
    koyu = tuple(int(c * 0.6) for c in renk)
    acik = tuple(min(255, int(c * 1.12)) for c in renk)
    # boyun (gövdenin arkasında görünen ten)
    t.sekil(yumusat([(122, 0), (178, 0), (176, 40), (124, 40)], 2), (236, 220, 205), kalin=4, golge=0.25)
    # tombul, armut biçimli ceket: omuzlar yuvarlak, bel hafif içerde, etek dışa açık
    ceket = yumusat([(70, 20), (230, 20), (262, 52), (258, 150), (248, 214), (270, 300), (30, 300), (52, 214), (42, 150), (38, 52)], 3)
    t.sekil(ceket, renk, kalin=5.5, golge=0.32, kure=True, isik=(-0.45, -0.7), desen=0.06)
    # yaka (iki kanat) + düğme hattı
    t.sekil(yumusat([(104, 20), (150, 20), (150, 84), (124, 60)], 2), acik, kalin=3.5, golge=0.12)
    t.sekil(yumusat([(196, 20), (150, 20), (150, 84), (176, 60)], 2), acik, kalin=3.5, golge=0.12)
    t.cizgi([(150, 84), (150, 296)], 3, koyu)
    for y in (112, 160, 208):
        t.daire(158, y, 6.5, (214, 184, 98))
        t.daire(156, y - 2, 2.2, (255, 240, 190))
    for x in (100, 200):                                   # kapaklı cepler
        t.sekil(yumusat([(x - 32, 104), (x + 32, 104), (x + 30, 162), (x - 30, 162)], 2), tuple(int(c * 0.93) for c in renk), kalin=3, golge=0.18)
        t.sekil(yumusat([(x - 34, 100), (x + 34, 100), (x + 32, 122), (x, 130), (x - 32, 122)], 2), acik, kalin=3, golge=0.1)
        t.daire(x, 120, 4.5, (214, 184, 98))
    t.sekil(yumusat([(44, 232), (256, 232), (260, 260), (40, 260)], 2), (92, 64, 40), kalin=3.5, golge=0.2)   # kemer
    t.sekil(yumusat([(136, 228), (164, 228), (164, 264), (136, 264)], 1), (214, 184, 98), kalin=2.5, golge=0.15)
    t.sekil(yumusat([(143, 236), (157, 236), (157, 256), (143, 256)], 1), (92, 64, 40), kalin=1.5, golge=0.0)
    if tip == "cavus":                                     # rütbe şeritleri
        for i in range(3):
            t.cizgi([(56, 86 + i * 13), (72, 75 + i * 13), (88, 86 + i * 13)], 5, (226, 190, 96))
    else:                                                  # askerin çanta askısı
        t.sekil([(70, 22), (88, 20), (246, 214), (232, 226)], (120, 96, 60), kalin=3, golge=0.2)
    t.kaydet(yol)


def kol(yol, renk):
    t = Tuval(80, 230)
    acik = tuple(min(255, int(c * 1.1)) for c in renk)
    t.sekil(yumusat([(16, 4), (62, 4), (62, 40), (56, 160), (24, 160), (18, 40)], 3), renk, kalin=4.5, golge=0.3, kure=True, desen=0.05)
    t.sekil(yumusat([(22, 146), (58, 146), (60, 168), (20, 168)], 2), acik, kalin=3.5, golge=0.15)   # kol ağzı
    # eldiven: yuvarlak avuç + başparmak
    t.sekil(elips(56, 184, 10, 14), (232, 230, 226), kalin=3.5, golge=0.2)
    t.sekil(elips(40, 192, 23, 26), (240, 238, 234), kalin=4, golge=0.25, kure=True)
    t.cizgi([(30, 200), (50, 200)], 2.5, (170, 168, 164))
    t.kaydet(yol)


def bacak(yol, renk):
    t = Tuval(90, 220)
    t.sekil(yumusat([(20, 0), (70, 0), (66, 90), (62, 150), (28, 150), (24, 90)], 3), renk, kalin=4, golge=0.3, kure=True)
    for i in range(4):                                     # dolgu sargı (puttee)
        y = 100 + i * 14
        t.cizgi([(27, y + 6), (63, y - 2)], 3, tuple(int(c * 0.7) for c in renk))
    t.sekil(yumusat([(22, 150), (62, 148), (84, 178), (84, 204), (16, 204), (16, 170)], 3), (66, 46, 30), kalin=4.5, golge=0.35, kure=True)
    t.cizgi([(26, 172), (74, 172)], 2.5, (110, 80, 54))
    t.kaydet(yol)


if __name__ == "__main__":
    o = sys.argv[1]
    for agiz in ("kapali", "acik", "yarim"):
        kafa(f"{o}/cavus_{agiz}.png", "cavus", agiz)
        kafa(f"{o}/asker_{agiz}.png", "asker", agiz)
    kafa(f"{o}/asker_kirp.png", "asker", "kapali", "kapali")
    kafa(f"{o}/cavus_kirp.png", "cavus", "kapali", "kapali")
    govde(f"{o}/cavus_govde.png", (104, 104, 62), "cavus")
    govde(f"{o}/asker_govde.png", (150, 128, 84), "asker")
    kol(f"{o}/cavus_kol.png", (104, 104, 62)); kol(f"{o}/asker_kol.png", (150, 128, 84))
    bacak(f"{o}/cavus_bacak.png", (96, 96, 58)); bacak(f"{o}/asker_bacak.png", (92, 100, 62))
    print("ok")
