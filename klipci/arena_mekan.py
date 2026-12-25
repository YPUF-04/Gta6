"""Arena mekanları: her videoda farklı bir yer (36 mekan: spor sahaları, şehir, doğa, uzay, fantastik yerler).

Her mekanın kendi zemini, çevresi (süsleri), sınırı (ip, korkuluk, cam, neon, çatı kenarı, kaya) ve bazılarında
canlı hareketi var (otoyolda geçen arabalar, kulüpte yanıp sönen dans pisti, yanardağda lav kabarcıkları).
Sınıra çarpınca sınır mekana göre tepki verir: ipler esner, korkuluk eğilip düzelir, cam çatlar, neon titrer,
çatı kenarından taş parçaları düşer. Hepsi bir süre sonra eski haline döner (ekranda kırık yığını birikmesin).
Yanardağ arenası yuvarlaktır (fizik de yuvarlak: arena.YUVARLAK).
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from . import arena as ar
from .merge import H, W

AX0, AY0, AS = ar.AX0, ar.AY0, ar.AS
MX, MY = AX0 + AS / 2, AY0 + AS / 2

# BGR renkler. sinir: sınırın türü; parca: kırıntı rengi
MEKANLAR = {
    "ring": dict(sinir="ip", parca=(240, 240, 240)),
    "cati": dict(sinir="kenar", parca=(170, 172, 175)),
    "kafe": dict(sinir="ahsap", parca=(60, 110, 160)),
    "ofis": dict(sinir="cam", parca=(245, 235, 210)),
    "kulup": dict(sinir="neon", parca=(200, 90, 255)),
    "otoyol": dict(sinir="bariyer", parca=(205, 205, 210)),
    "yanardag": dict(sinir="kaya", parca=(40, 120, 255), yuvarlak=True),
    "meydan": dict(sinir="insan", parca=(120, 140, 160), yuvarlak=True),
    "futbol": dict(sinir="pano", parca=(240, 240, 240)),
    "basket": dict(sinir="ped", parca=(40, 110, 230)),
    "tenis": dict(sinir="cit", parca=(90, 140, 70)),
    "buzgolu": dict(sinir="cam", parca=(255, 240, 220), yuvarlak=True),
    "plaj": dict(sinir="ahsap", parca=(120, 190, 230)),
    "uzay": dict(sinir="neon", parca=(255, 200, 120)),
    "orman": dict(sinir="ahsap", parca=(70, 110, 80), yuvarlak=True),
    "col": dict(sinir="kenar", parca=(110, 170, 215)),
    "gemi": dict(sinir="ahsap", parca=(60, 100, 150)),
    "satranc": dict(sinir="kenar", parca=(240, 240, 240)),
    "gecesehir": dict(sinir="neon", parca=(255, 120, 60)),
    "bahce": dict(sinir="cit", parca=(90, 160, 90), yuvarlak=True),
    "havuz": dict(sinir="kenar", parca=(230, 200, 120)),
    "kutuphane": dict(sinir="ahsap", parca=(60, 100, 150)),
    "mutfak": dict(sinir="kenar", parca=(240, 240, 240)),
    "kale": dict(sinir="kenar", parca=(140, 150, 160)),
    "dojo": dict(sinir="ahsap", parca=(120, 190, 200)),
    "piramit": dict(sinir="kenar", parca=(120, 180, 215)),
    "bulut": dict(sinir="cam", parca=(255, 255, 255), yuvarlak=True),
    "seker": dict(sinir="neon", parca=(200, 120, 250)),
    "lunapark": dict(sinir="insan", parca=(60, 200, 250), yuvarlak=True),
    "sualti": dict(sinir="cam", parca=(230, 200, 120)),
    "mars": dict(sinir="kaya", parca=(70, 110, 190), yuvarlak=True),
    "ciftlik": dict(sinir="ahsap", parca=(90, 190, 220)),
    "otopark": dict(sinir="bariyer", parca=(200, 200, 205)),
    "hokey": dict(sinir="cam", parca=(250, 250, 250)),
    "laboratuvar": dict(sinir="cam", parca=(230, 200, 60)),
    "pazar": dict(sinir="ahsap", parca=(60, 160, 230)),
    "sirk": dict(sinir="insan", parca=(60, 60, 220), yuvarlak=True),
    "bowling": dict(sinir="ped", parca=(240, 240, 240)),
    "yilbasi": dict(sinir="ahsap", parca=(250, 250, 250)),
}


def yilbasi_donemi(gun=None) -> bool:
    """20 Aralık - 7 Ocak arası."""
    import datetime as _dt
    gun = gun or _dt.date.today()
    return (gun.month == 12 and gun.day >= 20) or (gun.month == 1 and gun.day <= 7)


def sec(tohum: int, gun=None) -> str:
    """Yılbaşı döneminde her 3 videodan biri karlı yılbaşı arenası; dönem dışında o mekan hiç çıkmaz."""
    if yilbasi_donemi(gun) and int(tohum) % 3 == 0:
        return "yilbasi"
    adlar = [a for a in MEKANLAR if a != "yilbasi"]
    return adlar[int(tohum) % len(adlar)]


def yuvarlak_mu(ad: str) -> bool:
    return bool(MEKANLAR.get(ad, {}).get("yuvarlak"))


# ------------------------------------------------------------------ yardımcılar
def _gecis(ust, alt, h=H, w=W) -> np.ndarray:
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    return (np.array(ust, np.float32) + (np.array(alt, np.float32) - np.array(ust, np.float32)) * yy) * np.ones((1, w, 1),
                                                                                                                np.float32)


def _gurultu(rnd, h, w, sigma, guc) -> np.ndarray:
    import cv2
    return cv2.GaussianBlur(rnd.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigma)[..., None] * guc


def _arena_maske(yuvarlak: bool) -> np.ndarray:
    import cv2
    k = 3
    m = np.zeros((H * k, W * k), np.uint8)
    if yuvarlak:
        cv2.circle(m, (int(MX * k), int(MY * k)), int(AS / 2 * k), 255, -1)
    else:
        cv2.rectangle(m, (AX0 * k, AY0 * k), ((AX0 + AS) * k, (AY0 + AS) * k), 255, -1)
    return (cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255)[..., None]


def _gol(img, x0, y0, x1, y1, guc=0.45, yumus=14):
    """Bir kutunun altına yumuşak gölge."""
    import cv2
    m = np.zeros((H, W), np.float32)
    cv2.rectangle(m, (int(x0), int(y0) + 8), (int(x1), int(y1) + 14), 1.0, -1)
    m = cv2.GaussianBlur(m, (0, 0), yumus)[..., None]
    return img * (1 - guc * m)


def _yuvarlak_kutu(img, x0, y0, x1, y1, r, renk):
    import cv2
    x0, y0, x1, y1, r = int(x0), int(y0), int(x1), int(y1), int(r)
    LA = cv2.LINE_AA
    cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), renk, -1, LA)
    cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), renk, -1, LA)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(img, (cx, cy), r, renk, -1, LA)


def _disarida(x, y, pay=40) -> bool:
    return not (AX0 - pay < x < AX0 + AS + pay and AY0 - pay < y < AY0 + AS + pay)


def _bos_yerler(rnd, n, ust_y=330, pay=70):
    """Arena dışında (üstte ve altta) süs koymaya uygun noktalar."""
    out = []
    deneme = 0
    while len(out) < n and deneme < n * 40:
        deneme += 1
        x, y = rnd.uniform(60, W - 60), rnd.uniform(ust_y, H - 40)
        if _disarida(x, y, pay) and all(math.hypot(x - a, y - b) > 150 for a, b in out):
            out.append((x, y))
    return out


# ------------------------------------------------------------------ zeminler ve çevreler
def _ring(rnd):
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((26, 20, 24), (40, 32, 34))
    kat = np.zeros((H, W, 3), np.uint8)
    for _ in range(900):        # seyirciler: koyu kafalar, arada telefon flaşı
        x, y = rnd.uniform(0, W), rnd.uniform(250, H)
        if not _disarida(x, y, 80):
            continue
        c = [(60, 50, 50), (70, 60, 80), (50, 60, 70), (90, 80, 70)][int(rnd.integers(0, 4))]
        cv2.circle(kat, (int(x), int(y)), int(rnd.uniform(9, 15)), c, -1, LA)
    img = np.maximum(img, kat.astype(np.float32))
    # ring önlüğü (iplerin dışındaki kenar) lacivert
    cv2.rectangle(img, (AX0 - 46, AY0 - 46), (AX0 + AS + 46, AY0 + AS + 46), (120, 46, 24), -1)
    cv2.rectangle(img, (AX0 - 46, AY0 - 46), (AX0 + AS + 46, AY0 + AS + 46), (40, 20, 12), 3, LA)
    img = _gol(img, AX0 - 46, AY0 - 46, AX0 + AS + 46, AY0 + AS + 46, 0.5, 20)
    # yukarıdan spot ışıkları
    spot = np.zeros((H, W, 3), np.float32)
    for x in (W * 0.2, W * 0.8):
        pts = np.array([(int(x) - 30, 0), (int(x) + 30, 0), (int(MX + (x - MX) * 0.25) + 360, AY0 + AS),
                        (int(MX + (x - MX) * 0.25) - 360, AY0 + AS)], np.int32)
        cv2.fillPoly(spot, [pts], (200, 230, 255), LA)
    img = img + cv2.GaussianBlur(spot, (0, 0), 40) * 0.18
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.hypot((xv - MX) / AS, (yv - MY) / AS)
    zem = np.array([200, 218, 230], np.float32) + (np.array([170, 190, 205], np.float32) - np.array([200, 218, 230],
                                                                                                    np.float32)) * np.clip(d / 0.7, 0, 1)[..., None]
    zem = zem + _gurultu(rnd, H, W, 1.0, 3)
    logo = (np.abs(np.hypot(xv - MX, yv - MY) - 190) < 6).astype(np.float32)[..., None]
    zem = zem - logo * 24
    return img, zem


def _cati(rnd):
    import cv2
    LA = cv2.LINE_AA
    # aşağıda gece şehri: binaların çatıları, ışıklı pencereler, sokak ışıkları
    img = _gecis((60, 34, 22), (80, 52, 34))
    for _ in range(70):
        w, h = rnd.uniform(90, 260), rnd.uniform(90, 260)
        x, y = rnd.uniform(-60, W), rnd.uniform(200, H)
        c = float(rnd.uniform(38, 70))
        cv2.rectangle(img, (int(x), int(y)), (int(x + w), int(y + h)), (c + 14, c + 6, c), -1)
        cv2.rectangle(img, (int(x), int(y)), (int(x + w), int(y + h)), (c * 0.6, c * 0.6, c * 0.6), 2)
        for _ in range(int(w * h / 2500)):
            px, py = x + rnd.uniform(6, w - 6), y + rnd.uniform(6, h - 6)
            if rnd.uniform() < 0.45:
                cv2.rectangle(img, (int(px), int(py)), (int(px) + 5, int(py) + 5), (110, 210, 250), -1)
    for _ in range(160):        # sokaklarda araba farları
        cv2.circle(img, (int(rnd.uniform(0, W)), int(rnd.uniform(200, H))), 2, (180, 230, 255), -1, LA)
    img = cv2.GaussianBlur(img, (0, 0), 2.2)          # uzakta: biraz bulanık
    img = img * 0.75 + np.array([70, 40, 20], np.float32) * 0.25      # gece sisi
    # çatının kendisi (arenadan biraz geniş) + derinlik gölgesi
    img = _gol(img, AX0 - 30, AY0 - 30, AX0 + AS + 30, AY0 + AS + 30, 0.7, 30)
    zem = np.full((H, W, 3), (150, 152, 150), np.float32) + _gurultu(rnd, H, W, 1.2, 6) + _gurultu(rnd, H, W, 18, 10)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dikis = (((xv - AX0) % 225 < 3) | ((yv - AY0) % 225 < 3)).astype(np.float32)[..., None]
    zem = zem - dikis * 30
    # helikopter pisti
    hp = np.zeros((H, W, 3), np.float32)
    cv2.circle(hp, (int(MX), int(MY)), 270, (40, 200, 245), 14, LA)
    from .arena_ciz import yazi, koy
    zem = zem * (1 - (hp.max(axis=2, keepdims=True) > 0) * 0.55) + hp * 0.55
    z8 = np.clip(zem, 0, 255).astype(np.uint8)
    h_ = yazi("H", 300, (235, 235, 235), 0)
    h_[:, :, 3] = (h_[:, :, 3].astype(np.float32) * 0.45).astype(np.uint8)
    koy(z8, h_, int(MX), int(MY))
    return img, z8.astype(np.float32)


def _kafe(rnd):
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dama = (((xv // 90) + (yv // 90)) % 2)[..., None]
    img = np.array([210, 220, 228], np.float32) * (1 - dama) + np.array([186, 196, 206], np.float32) * dama
    for x, y in _bos_yerler(rnd, 9):
        img = _gol(img, x - 50, y - 50, x + 50, y + 50, 0.25, 10)
        for a in rnd.uniform(0, 6.28, int(rnd.integers(2, 4))):      # sandalyeler
            cx, cy = x + math.cos(a) * 72, y + math.sin(a) * 72
            _yuvarlak_kutu(img, cx - 24, cy - 24, cx + 24, cy + 24, 9, (50, 90, 140))
        cv2.circle(img, (int(x), int(y)), 50, (245, 248, 250), -1, LA)            # masa
        cv2.circle(img, (int(x), int(y)), 50, (160, 170, 180), 2, LA)
        for j in range(int(rnd.integers(1, 3))):                                  # fincan + tabak
            fx, fy = x + rnd.uniform(-22, 22), y + rnd.uniform(-22, 22)
            cv2.circle(img, (int(fx), int(fy)), 14, (225, 230, 235), -1, LA)
            cv2.circle(img, (int(fx), int(fy)), 8, (30, 60, 100), -1, LA)
    for x, y in _bos_yerler(rnd, 4):     # saksı bitkileri
        cv2.circle(img, (int(x), int(y)), 30, (60, 80, 120), -1, LA)
        for a in np.linspace(0, 6.28, 7):
            cv2.circle(img, (int(x + math.cos(a) * 26), int(y + math.sin(a) * 26)), 20, (70, 150, 80), -1, LA)
        cv2.circle(img, (int(x), int(y)), 18, (90, 175, 100), -1, LA)
    # ahşap zemin (yatay tahtalar)
    zem = np.zeros((H, W, 3), np.float32)
    t = 60
    for j, y in enumerate(range(AY0, AY0 + AS, t)):
        ton = rnd.uniform(-14, 14)
        zem[y:y + t] = np.array([62 + ton, 108 + ton, 155 + ton], np.float32)
        zem[y:y + 2] -= 28
        for x in range(AX0 + int(rnd.uniform(0, 280)), AX0 + AS, 300):
            zem[y:y + t, x:x + 2] -= 26
    damar = np.sin(yv / 5.0 + _gurultu(rnd, H, W, 8, 3)[..., 0])[..., None]
    zem = zem + damar * 5 + _gurultu(rnd, H, W, 1, 3)
    return img, zem


def _ofis(rnd):
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (206, 206, 202), np.float32) + _gurultu(rnd, H, W, 1.0, 2)
    for x, y in _bos_yerler(rnd, 7, pay=90):
        w, h = 230, 112
        img = _gol(img, x - w / 2, y - h / 2, x + w / 2, y + h / 2, 0.25, 10)
        cv2.circle(img, (int(x), int(y + h / 2 + 34)), 30, (60, 55, 55), -1, LA)                  # sandalye
        _yuvarlak_kutu(img, x - w / 2, y - h / 2, x + w / 2, y + h / 2, 10, (150, 188, 214))      # masa
        cv2.rectangle(img, (int(x - 60), int(y - 40)), (int(x + 60), int(y - 28)), (40, 38, 38), -1)  # monitör
        cv2.rectangle(img, (int(x - 8), int(y - 28)), (int(x + 8), int(y - 16)), (70, 70, 70), -1)
        cv2.rectangle(img, (int(x - 45), int(y + 4)), (int(x + 45), int(y + 22)), (225, 225, 225), -1)  # klavye
        cv2.circle(img, (int(x + 70), int(y + 14)), 9, (230, 230, 230), -1, LA)                   # kupa
    for x, y in _bos_yerler(rnd, 3, pay=90):
        for a in np.linspace(0, 6.28, 6):
            cv2.circle(img, (int(x + math.cos(a) * 22), int(y + math.sin(a) * 22)), 18, (70, 150, 80), -1, LA)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dama = ((((xv - AX0) // 150) + ((yv - AY0) // 150)) % 2)[..., None]
    zem = np.array([128, 112, 98], np.float32) * (1 - dama) + np.array([138, 122, 108], np.float32) * dama
    zem = zem + _gurultu(rnd, H, W, 0.8, 5)
    return img, zem


def _kulup(rnd):
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((30, 12, 26), (22, 8, 18))
    isik = np.zeros((H, W, 3), np.float32)
    for x, y in _bos_yerler(rnd, 7, pay=60):
        c = [(200, 60, 255), (255, 200, 40), (255, 80, 160)][int(rnd.integers(0, 3))]
        cv2.circle(isik, (int(x), int(y)), int(rnd.uniform(80, 150)), c, -1, LA)
    img = img + cv2.GaussianBlur(isik, (0, 0), 60) * 0.35
    # DJ masası (üstte) ve bar tezgâhı (altta)
    _yuvarlak_kutu(img, MX - 220, AY0 - 210, MX + 220, AY0 - 110, 18, (40, 30, 36))
    for dx in (-120, 120):
        cv2.circle(img, (int(MX + dx), int(AY0 - 160)), 38, (20, 20, 22), -1, LA)
        cv2.circle(img, (int(MX + dx), int(AY0 - 160)), 8, (200, 200, 200), -1, LA)
    _yuvarlak_kutu(img, 60, H - 190, W - 60, H - 100, 20, (50, 40, 46))
    for x in range(110, W - 100, 46):
        c = [(60, 160, 60), (40, 90, 200), (200, 200, 230), (40, 40, 160)][int(rnd.integers(0, 4))]
        cv2.circle(img, (x, H - 145), 12, c, -1, LA)
    for sx in (40, W - 40):          # hoparlörler
        _yuvarlak_kutu(img, sx - 30, AY0 - 240, sx + 30, AY0 - 110, 8, (30, 26, 30))
        cv2.circle(img, (sx, AY0 - 150), 20, (60, 56, 60), -1, LA)
    zem = np.full((H, W, 3), (34, 22, 34), np.float32)
    return img, zem


def _otoyol(rnd):
    import cv2
    img = np.full((H, W, 3), (70, 140, 82), np.float32) + _gurultu(rnd, H, W, 1.2, 8)    # çim
    for y0, y1 in YOLLAR:
        img[y0:y1] = np.array([78, 78, 82], np.float32)
        img[y0:y0 + 6] = (220, 220, 220)
        img[y1 - 6:y1] = (220, 220, 220)
        orta = (y0 + y1) // 2
        for x in range(0, W, 120):
            cv2.rectangle(img, (x, orta - 3), (x + 60, orta + 3), (60, 210, 240), -1)
    img = img + _gurultu(rnd, H, W, 0.8, 4)
    zem = np.full((H, W, 3), (96, 96, 100), np.float32) + _gurultu(rnd, H, W, 0.8, 7) + _gurultu(rnd, H, W, 20, 6)
    # yaya geçidi (üst ve alt kenarda) + ortada kesik şerit
    for y in (AY0 + 30, AY0 + AS - 110):
        for x in range(AX0 + 40, AX0 + AS - 40, 80):
            zem[y:y + 80, x:x + 44] = (205, 205, 210)
    for x in range(AX0 + 20, AX0 + AS, 110):
        zem[int(MY) - 5:int(MY) + 5, x:x + 60] = (205, 205, 210)
    return img, zem


YOLLAR = [(352, 584), (1640, 1872)]      # otoyolda arabaların geçtiği yollar (üstte ve altta)


def _yanardag(rnd):
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    # lav gölü: sıcak turuncu-sarı, akış dalgaları
    akis = _gurultu(rnd, H, W, 45, 1.0)[..., 0]
    akis = (akis - akis.min()) / max(1e-6, float(akis.max() - akis.min()))
    lav = np.array([15, 60, 215], np.float32) + akis[..., None] * np.array([45, 130, 40], np.float32)
    kabuk = np.clip((_gurultu(rnd, H, W, 22, 1.0)[..., 0] - 0.25) * 5, 0, 1)[..., None]     # soğumuş koyu kabuklar
    lav = lav * (1 - kabuk * 0.65) + np.array([30, 30, 45], np.float32) * kabuk * 0.65
    # yanardağ duvarı (üstte koyu kaya, yukarı doğru kararır)
    kaya_m = np.clip(1 - (yv - 120) / 300, 0, 1)[..., None]
    kaya = np.array([40, 38, 46], np.float32) + _gurultu(rnd, H, W, 4, 10)
    img = lav * (1 - kaya_m) + kaya * kaya_m
    # arenanın etrafında lavın parlaması
    par = np.zeros((H, W), np.float32)
    cv2.circle(par, (int(MX), int(MY)), int(AS / 2 + 40), 1.0, -1, LA)
    par = cv2.GaussianBlur(par, (0, 0), 40)[..., None]
    img = img + par * np.array([10, 70, 160], np.float32) * 0.35
    zem = np.array([56, 52, 60], np.float32) + _gurultu(rnd, H, W, 1.2, 8) + _gurultu(rnd, H, W, 14, 10)
    catlak = np.zeros((H, W), np.uint8)
    for _ in range(6):          # az sayıda, yumuşak kıvrımlı lav damarı
        p = np.array([MX, MY]) + rnd.uniform(-1, 1, 2) * AS * 0.32
        a = rnd.uniform(0, 6.28)
        for _ in range(7):
            a += rnd.uniform(-0.5, 0.5)
            q = p + np.array([math.cos(a), math.sin(a)]) * rnd.uniform(28, 50)
            cv2.line(catlak, tuple(p.astype(int)), tuple(q.astype(int)), 255, 2, LA)
            p = q
    c = catlak.astype(np.float32)[..., None] / 255
    parla = cv2.GaussianBlur(catlak.astype(np.float32), (0, 0), 6)[..., None] / 255
    zem = zem * (1 - c * 0.8) + np.array([40, 140, 255], np.float32) * c * 0.8 + parla * np.array([10, 60, 160], np.float32) * 0.6
    return img, zem


def _meydan(rnd):
    """Sokak/meydan dövüşü: taş döşeli meydan, etrafta binaların kenarları, ağaçlar."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.full((H, W, 3), (150, 165, 175), np.float32) + _gurultu(rnd, H, W, 1.2, 6)
    tas = ((xv % 46 < 3) | (((yv + (xv // 46 % 2) * 23) % 46) < 3)).astype(np.float32)[..., None]
    img = img - tas * 30
    for x, y in _bos_yerler(rnd, 6, pay=150):        # ağaçlar (yukarıdan)
        img = _gol(img, x - 60, y - 60, x + 60, y + 60, 0.35, 16)
        for a in np.linspace(0, 6.28, 8):
            cv2.circle(img, (int(x + math.cos(a) * 34), int(y + math.sin(a) * 34)), 36, (60, 130, 70), -1, LA)
        cv2.circle(img, (int(x - 10), int(y - 10)), 34, (80, 160, 90), -1, LA)
    zem = np.full((H, W, 3), (120, 140, 155), np.float32) + _gurultu(rnd, H, W, 1.0, 7) + _gurultu(rnd, H, W, 25, 10)
    zem = zem - tas * 26
    return img, zem


def _futbol(rnd):
    """Futbol sahası, kaleye yakın kısım: ceza sahası çizgileri, penaltı noktası, yay; üstte kale ve file."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    serit = ((yv // 110) % 2)[..., None]
    cim = np.array([60, 150, 70], np.float32) * (1 - serit) + np.array([70, 168, 82], np.float32) * serit
    cim = cim + _gurultu(rnd, H, W, 1.0, 5)
    img = cim.copy()
    beyaz = (240, 240, 240)
    # kale (arenanın üstünde): direkler ve file
    kx0, kx1, ky = int(MX - 200), int(MX + 200), AY0 - 70
    for x in range(kx0, kx1 + 1, 22):
        cv2.line(img, (x, ky - 120), (x, ky), (225, 225, 225), 1, LA)
    for y in range(ky - 120, ky + 1, 22):
        cv2.line(img, (kx0, y), (kx1, y), (225, 225, 225), 1, LA)
    cv2.line(img, (kx0, ky), (kx1, ky), beyaz, 10, LA)
    cv2.circle(img, (kx0, ky), 8, beyaz, -1, LA)
    cv2.circle(img, (kx1, ky), 8, beyaz, -1, LA)
    cv2.line(img, (0, ky), (W, ky), beyaz, 5, LA)           # kale çizgisi
    zem = cim.copy()
    # ceza sahası çizgileri (arenanın içinde)
    cv2.line(zem, (AX0, AY0 + 6), (AX0 + AS, AY0 + 6), beyaz, 6, LA)
    cv2.rectangle(zem, (int(MX - 200), AY0), (int(MX + 200), AY0 + 170), beyaz, 6, LA)
    cv2.rectangle(zem, (int(MX - 410), AY0), (int(MX + 410), AY0 + 560), beyaz, 6, LA)
    cv2.circle(zem, (int(MX), AY0 + 380), 9, beyaz, -1, LA)
    cv2.ellipse(zem, (int(MX), AY0 + 380), (300, 300), 0, 42, 138, beyaz, 6, LA)
    return img, zem


def _basket(rnd):
    """Basketbol sahası: parke, boyalı alan (pota altı), üç sayı yayı; üstte pota ve tabela; dışarıda tribün."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((40, 30, 30), (60, 45, 40))
    for _ in range(700):        # tribünde seyirciler
        x, y = rnd.uniform(0, W), rnd.uniform(250, H)
        if _disarida(x, y, 110):
            c = [(60, 50, 140), (140, 90, 40), (70, 70, 70), (40, 120, 200)][int(rnd.integers(0, 4))]
            cv2.circle(img, (int(x), int(y)), int(rnd.uniform(9, 14)), c, -1, LA)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    zem = np.zeros((H, W, 3), np.float32)
    t = 45
    for j, x in enumerate(range(AX0 - 50, AX0 + AS + 50, t)):
        ton = rnd.uniform(-10, 10)
        zem[:, x:x + t] = np.array([110 + ton, 170 + ton, 215 + ton], np.float32)
        zem[:, x:x + 2] -= 20
    zem = zem + _gurultu(rnd, H, W, 6, 4)
    img[AY0 - 60:AY0 + AS + 60, AX0 - 60:AX0 + AS + 60] = zem[AY0 - 60:AY0 + AS + 60, AX0 - 60:AX0 + AS + 60]
    beyaz = (245, 245, 245)
    boya = (40, 60, 200)
    cv2.rectangle(zem, (int(MX - 160), AY0), (int(MX + 160), AY0 + 520), boya, -1)
    cv2.rectangle(zem, (int(MX - 160), AY0), (int(MX + 160), AY0 + 520), beyaz, 6, LA)
    cv2.ellipse(zem, (int(MX), AY0 + 520), (160, 160), 0, 0, 180, beyaz, 6, LA)
    cv2.ellipse(zem, (int(MX), AY0 + 60), (420, 420), 0, 0, 180, beyaz, 6, LA)
    cv2.line(zem, (int(MX - 420), AY0), (int(MX - 420), AY0 + 60), beyaz, 6, LA)
    cv2.line(zem, (int(MX + 420), AY0), (int(MX + 420), AY0 + 60), beyaz, 6, LA)
    # pota ve tabela (üstte, arenanın dışında)
    cv2.rectangle(img, (int(MX - 110), AY0 - 70), (int(MX + 110), AY0 - 54), (245, 245, 245), -1)
    cv2.circle(img, (int(MX), AY0 - 26), 30, (40, 110, 240), 6, LA)
    return img, zem


def _tenis(rnd):
    """Tenis kortu (sert zemin, mavi): kort çizgileri; üstte file; dışarısı yeşil."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (90, 150, 80), np.float32) + _gurultu(rnd, H, W, 1.0, 4)
    zem = np.full((H, W, 3), (170, 110, 50), np.float32) + _gurultu(rnd, H, W, 0.9, 5)
    beyaz = (245, 245, 245)
    cv2.rectangle(zem, (AX0 + 70, AY0 + 70), (AX0 + AS - 70, AY0 + AS + 200), beyaz, 7, LA)
    cv2.line(zem, (AX0 + 170, AY0 + 70), (AX0 + 170, AY0 + AS), beyaz, 7, LA)
    cv2.line(zem, (AX0 + AS - 170, AY0 + 70), (AX0 + AS - 170, AY0 + AS), beyaz, 7, LA)
    cv2.line(zem, (AX0 + 170, AY0 + 520), (AX0 + AS - 170, AY0 + 520), beyaz, 7, LA)
    cv2.line(zem, (int(MX), AY0 + 70), (int(MX), AY0 + 520), beyaz, 7, LA)
    # file (üstte, arenanın dışında)
    fy = AY0 - 70
    for x in range(40, W - 40, 14):
        cv2.line(img, (x, fy - 14), (x, fy + 14), (40, 40, 40), 1, LA)
    cv2.line(img, (40, fy - 14), (W - 40, fy - 14), (250, 250, 250), 6, LA)
    cv2.line(img, (40, fy + 14), (W - 40, fy + 14), (60, 60, 60), 2, LA)
    for x in (40, W - 40):
        cv2.circle(img, (x, fy), 10, (60, 60, 60), -1, LA)
    return img, zem


def _buzgolu(rnd):
    """Donmuş göl: buz zemin (çatlak çizgiler, kar tozu), dışarıda karlı kıyı ve çam ağaçları."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (235, 228, 222), np.float32) + _gurultu(rnd, H, W, 3, 8) + _gurultu(rnd, H, W, 30, 10)
    for x, y in _bos_yerler(rnd, 9, pay=170):            # çamlar (yukarıdan: koyu yeşil yıldız, karlı uçlar)
        img = _gol(img, x - 55, y - 55, x + 55, y + 55, 0.3, 14)
        for r, c in ((58, (60, 90, 50)), (40, (80, 115, 65)), (20, (110, 140, 90))):
            pts = [(x + math.cos(a) * (r if j % 2 == 0 else r * 0.55), y + math.sin(a) * (r if j % 2 == 0 else r * 0.55))
                   for j, a in enumerate(np.linspace(0, 6.28, 16, endpoint=False))]
            cv2.fillPoly(img, [np.array(pts, np.int32)], c, LA)
        cv2.circle(img, (int(x - 8), int(y - 10)), 9, (245, 245, 245), -1, LA)
    zem = np.array([235, 205, 170], np.float32) + _gurultu(rnd, H, W, 40, 18)[..., [0]] * np.array([1.0, 0.8, 0.5])
    zem = zem + _gurultu(rnd, H, W, 1.0, 4)
    catlak = np.zeros((H, W), np.uint8)
    for _ in range(9):
        p = np.array([MX, MY]) + rnd.uniform(-1, 1, 2) * AS * 0.42
        a = rnd.uniform(0, 6.28)
        for _ in range(int(rnd.integers(4, 9))):
            a += rnd.uniform(-0.7, 0.7)
            q = p + np.array([math.cos(a), math.sin(a)]) * rnd.uniform(30, 70)
            cv2.line(catlak, tuple(p.astype(int)), tuple(q.astype(int)), 255, 2, LA)
            p = q
    c = catlak.astype(np.float32)[..., None] / 255
    zem = zem * (1 - c * 0.35) + np.array([255, 250, 245], np.float32) * c * 0.35
    return img, zem


def _plaj(rnd):
    """Plaj: kum zemin (ayak izleri, deniz kabukları), üstte deniz ve köpüklü dalga, dışarıda şemsiyeler."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    kum = np.array([150, 205, 235], np.float32) + _gurultu(rnd, H, W, 1.0, 6) + _gurultu(rnd, H, W, 20, 8)
    deniz_m = np.clip((AY0 - 120 - yv) / 60, 0, 1)[..., None]
    deniz = np.array([190, 150, 40], np.float32) + (np.array([140, 100, 20], np.float32) - np.array([190, 150, 40],
                                                                                                    np.float32)) * np.clip((AY0 - 120 - yv) / 300, 0, 1)[..., None]
    img = kum * (1 - deniz_m) + deniz * deniz_m
    kopuk = (np.abs(yv - (AY0 - 120) + 10 * np.sin(xv / 45)) < 7).astype(np.float32)[..., None]
    img = img * (1 - kopuk) + 250 * kopuk
    renkler = [(40, 40, 220), (40, 200, 250), (200, 120, 40), (180, 80, 200)]
    for x, y in _bos_yerler(rnd, 5, ust_y=AY0 - 40, pay=150):     # şemsiyeler (yukarıdan dilimli daire)
        img = _gol(img, x - 60, y - 50, x + 70, y + 70, 0.3, 14)
        c1, c2 = renkler[int(rnd.integers(0, 4))], (245, 245, 245)
        for j in range(8):
            cv2.ellipse(img, (int(x), int(y)), (62, 62), 0, j * 45, j * 45 + 45, c1 if j % 2 == 0 else c2, -1, LA)
        cv2.circle(img, (int(x), int(y)), 6, (60, 60, 60), -1, LA)
    zem = kum.copy()
    for _ in range(14):        # ayak izleri ve kabuklar
        x, y = rnd.uniform(AX0 + 60, AX0 + AS - 60), rnd.uniform(AY0 + 60, AY0 + AS - 60)
        if rnd.random() < 0.5:
            cv2.ellipse(zem, (int(x), int(y)), (9, 15), rnd.uniform(0, 180), 0, 360, (120, 175, 205), -1, LA)
        else:
            cv2.circle(zem, (int(x), int(y)), 7, (220, 230, 250), -1, LA)
    return img, zem


def _uzay(rnd):
    """Uzay istasyonu: metal panelli zemin (ışıklı çizgiler), dışarıda yıldızlar, gezegen."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((30, 12, 18), (50, 20, 30))
    yild = np.zeros((H, W, 3), np.float32)
    for _ in range(500):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        b = rnd.uniform(120, 255)
        cv2.circle(yild, (int(x), int(y)), 1 if rnd.random() < 0.85 else 2, (b, b, b), -1, LA)
    img = np.maximum(img, yild)
    neb = _gurultu(rnd, H, W, 60, 1.0)[..., 0]
    img = img + np.clip(neb, 0, None)[..., None] * np.array([120, 40, 110], np.float32) * 0.8
    gx, gy = W - 160, AY0 + AS + 230        # gezegen (alt köşe)
    cv2.circle(img, (gx, gy), 120, (90, 120, 200), -1, LA)
    cv2.circle(img, (gx - 30, gy - 30), 90, (120, 160, 230), -1, LA)
    cv2.ellipse(img, (gx, gy), (190, 40), -20, 0, 360, (200, 210, 230), 4, LA)
    zem = np.array([88, 80, 78], np.float32) + _gurultu(rnd, H, W, 1.0, 4)
    for x in range(AX0, AX0 + AS + 1, 150):
        cv2.line(zem, (x, AY0), (x, AY0 + AS), (60, 54, 52), 4, LA)
    for y in range(AY0, AY0 + AS + 1, 150):
        cv2.line(zem, (AX0, y), (AX0 + AS, y), (60, 54, 52), 4, LA)
    for x in range(AX0 + 75, AX0 + AS, 150):     # perçinler
        for y in range(AY0 + 75, AY0 + AS, 150):
            cv2.circle(zem, (x, y), 5, (120, 112, 110), -1, LA)
    cv2.circle(zem, (int(MX), int(MY)), 200, (255, 200, 120), 5, LA)
    return img, zem


def _orman(rnd):
    """Orman açıklığı: çimen zemin (çiçekler, yapraklar), dışarıda sık ağaç tepeleri."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (40, 80, 45), np.float32) + _gurultu(rnd, H, W, 2, 8)
    for x, y in _bos_yerler(rnd, 22, pay=140):
        r = rnd.uniform(55, 95)
        img = _gol(img, x - r, y - r, x + r, y + r, 0.35, 16)
        for j in range(7):
            a = j * 0.9 + rnd.uniform(0, 0.5)
            c = (40 + rnd.uniform(0, 30), 100 + rnd.uniform(0, 40), 50 + rnd.uniform(0, 25))
            cv2.circle(img, (int(x + math.cos(a) * r * 0.45), int(y + math.sin(a) * r * 0.45)), int(r * 0.6), c, -1, LA)
    zem = np.array([70, 150, 90], np.float32) + _gurultu(rnd, H, W, 1.0, 7) + _gurultu(rnd, H, W, 25, 14)
    for _ in range(60):
        x, y = rnd.uniform(AX0, AX0 + AS), rnd.uniform(AY0, AY0 + AS)
        c = [(240, 240, 250), (60, 220, 250), (200, 120, 240)][int(rnd.integers(0, 3))]
        cv2.circle(zem, (int(x), int(y)), 4, c, -1, LA)
    return img, zem


def _col(rnd):
    """Çöl: kum tepeleri (dalgalı gölgeler), kayalar ve kaktüsler; arena eski taş platform."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dalga = np.sin(xv / 90 + np.sin(yv / 140) * 2) * 0.5 + 0.5
    img = np.array([110, 170, 220], np.float32) + dalga[..., None] * np.array([25, 30, 25], np.float32)
    img = img + _gurultu(rnd, H, W, 1.0, 5)
    for x, y in _bos_yerler(rnd, 8, pay=150):
        if rnd.random() < 0.5:          # kaktüs (yukarıdan: yeşil yıldız)
            img = _gol(img, x - 30, y - 30, x + 30, y + 30, 0.3, 10)
            cv2.circle(img, (int(x), int(y)), 26, (60, 130, 70), -1, LA)
            for a in np.linspace(0, 6.28, 6, endpoint=False):
                cv2.line(img, (int(x), int(y)), (int(x + math.cos(a) * 26), int(y + math.sin(a) * 26)), (90, 170, 100), 3, LA)
        else:                          # kaya
            img = _gol(img, x - 50, y - 35, x + 50, y + 40, 0.35, 12)
            cv2.ellipse(img, (int(x), int(y)), (48, 32), rnd.uniform(0, 180), 0, 360, (90, 120, 150), -1, LA)
            cv2.ellipse(img, (int(x - 10), int(y - 8)), (26, 14), 0, 0, 360, (120, 150, 180), -1, LA)
    zem = np.array([140, 175, 200], np.float32) + _gurultu(rnd, H, W, 1.0, 6)
    for x in range(AX0, AX0 + AS, 112):         # büyük taş bloklar
        for y in range(AY0, AY0 + AS, 112):
            ton = rnd.uniform(-12, 12)
            cv2.rectangle(zem, (x + 3, y + 3), (x + 109, y + 109), (140 + ton, 175 + ton, 200 + ton), -1)
            cv2.rectangle(zem, (x, y), (x + 112, y + 112), (100, 130, 155), 3)
    return img, zem


def _gemi(rnd):
    """Korsan gemisi güvertesi: ahşap tahtalar, dışarıda dalgalı deniz, halatlar ve fıçılar."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dalga = np.sin(xv / 50 + yv / 70) * np.sin(yv / 40 - xv / 120)
    img = np.array([150, 110, 30], np.float32) + dalga[..., None] * np.array([25, 25, 10], np.float32)
    kopuk = (dalga > 0.85).astype(np.float32)[..., None]
    img = img * (1 - kopuk * 0.6) + 240 * kopuk * 0.6
    # geminin gövdesi (arenayı çevreleyen koyu ahşap)
    cv2.rectangle(img, (AX0 - 70, AY0 - 140), (AX0 + AS + 70, AY0 + AS + 140), (30, 60, 95), -1)
    img = _gol(img, AX0 - 70, AY0 - 140, AX0 + AS + 70, AY0 + AS + 140, 0.5, 24)
    for x, y in ((AX0 - 20, AY0 - 100), (AX0 + AS + 20, AY0 - 100), (AX0 - 20, AY0 + AS + 100), (AX0 + AS + 20, AY0 + AS + 100)):
        cv2.circle(img, (x, y), 34, (40, 80, 120), -1, LA)            # fıçılar
        cv2.circle(img, (x, y), 34, (25, 45, 70), 4, LA)
        cv2.circle(img, (x, y), 20, (60, 60, 65), 3, LA)
    zem = np.zeros((H, W, 3), np.float32)
    for j, y in enumerate(range(AY0 - 60, AY0 + AS + 60, 52)):
        ton = rnd.uniform(-10, 10)
        zem[y:y + 52] = np.array([55 + ton, 105 + ton, 155 + ton], np.float32)
        zem[y:y + 3] = np.array([30, 60, 90], np.float32)
        for x in rnd.uniform(AX0, AX0 + AS, 3):
            cv2.line(zem, (int(x), y), (int(x), y + 52), (30, 60, 90), 2)
    zem = zem + _gurultu(rnd, H, W, 1.0, 5)
    return img, zem


def _satranc(rnd):
    """Dev satranç tahtası: siyah-beyaz kareler, dışarıda koyu salon ve dev taşlar."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((30, 25, 30), (45, 35, 40)) + _gurultu(rnd, H, W, 2, 5)
    for x, y in _bos_yerler(rnd, 6, pay=160):     # dev satranç taşları (yukarıdan)
        img = _gol(img, x - 50, y - 50, x + 50, y + 50, 0.4, 14)
        c = (235, 235, 235) if rnd.random() < 0.5 else (40, 40, 45)
        cv2.circle(img, (int(x), int(y)), 44, c, -1, LA)
        cv2.circle(img, (int(x), int(y)), 44, (120, 120, 120), 3, LA)
        cv2.circle(img, (int(x), int(y)), 20, tuple(int(v * 0.8) for v in c), -1, LA)
    zem = np.zeros((H, W, 3), np.float32)
    k = AS // 8
    for i in range(8):
        for j in range(8):
            c = (225, 230, 235) if (i + j) % 2 == 0 else (60, 70, 95)
            zem[AY0 + j * k:AY0 + (j + 1) * k, AX0 + i * k:AX0 + (i + 1) * k] = c
    zem = zem + _gurultu(rnd, H, W, 1.0, 4)
    return img, zem


def _gecesehir(rnd):
    """Gece şehir çatısı: yukarıdan gökdelenler ve ışıklı pencereler, neon tabelalar; arena heliport."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (40, 25, 25), np.float32)
    for _ in range(26):       # binalar (yukarıdan dikdörtgen çatılar, pencereler)
        x, y = rnd.uniform(-50, W), rnd.uniform(220, H)
        w_, h_ = rnd.uniform(120, 260), rnd.uniform(120, 260)
        if not (_disarida(x, y, 40) and _disarida(x + w_, y + h_, 40) and _disarida(x + w_, y, 40) and _disarida(x, y + h_, 40)):
            continue
        img = _gol(img, x, y, x + w_, y + h_, 0.5, 20)
        ton = rnd.uniform(-8, 12)
        cv2.rectangle(img, (int(x), int(y)), (int(x + w_), int(y + h_)), (70 + ton, 55 + ton, 55 + ton), -1)
        for _ in range(int(rnd.integers(4, 12))):
            px, py = rnd.uniform(x + 8, x + w_ - 20), rnd.uniform(y + 8, y + h_ - 14)
            cv2.rectangle(img, (int(px), int(py)), (int(px + 12), int(py + 8)), (120, 220, 255), -1)
        if rnd.random() < 0.4:
            c = [(255, 80, 200), (80, 255, 255), (255, 200, 60)][int(rnd.integers(0, 3))]
            cv2.rectangle(img, (int(x + 10), int(y + 10)), (int(x + w_ - 10), int(y + 26)), c, 3, LA)
    zem = np.array([75, 70, 72], np.float32) + _gurultu(rnd, H, W, 1.0, 5) + _gurultu(rnd, H, W, 18, 6)
    cv2.circle(zem, (int(MX), int(MY)), 300, (60, 200, 250), 10, LA)      # heliport işareti
    cv2.putText(zem, "H", (int(MX) - 95, int(MY) + 95), cv2.FONT_HERSHEY_SIMPLEX, 8, (235, 235, 235), 28, LA)
    return img, zem


def _cicek(img, x, y, r, c, rnd):
    import cv2
    LA = cv2.LINE_AA
    for a in np.linspace(0, 6.28, 5, endpoint=False):
        cv2.circle(img, (int(x + math.cos(a) * r), int(y + math.sin(a) * r)), int(r * 0.8), c, -1, LA)
    cv2.circle(img, (int(x), int(y)), int(r * 0.6), (60, 210, 250), -1, LA)


def _bahce(rnd):
    """Çiçek bahçesi: çimen, renkli çiçek tarhları, ortada taş döşeli yuvarlak meydan."""
    import cv2
    img = np.full((H, W, 3), (60, 140, 75), np.float32) + _gurultu(rnd, H, W, 1.0, 6) + _gurultu(rnd, H, W, 25, 12)
    renk = [(60, 60, 230), (200, 120, 240), (60, 200, 250), (250, 250, 250), (160, 80, 230)]
    for x, y in _bos_yerler(rnd, 14, pay=110):
        c = renk[int(rnd.integers(0, len(renk)))]
        for _ in range(7):
            _cicek(img, x + rnd.uniform(-45, 45), y + rnd.uniform(-45, 45), rnd.uniform(6, 10), c, rnd)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    zem = np.full((H, W, 3), (170, 180, 190), np.float32) + _gurultu(rnd, H, W, 1.0, 6)
    hal = np.hypot(xv - MX, yv - MY)
    tas = ((hal % 70 < 4) | ((np.degrees(np.arctan2(yv - MY, xv - MX)) % 15) < 0.6)).astype(np.float32)[..., None]
    zem = zem - tas * 35
    return img, zem


def _havuz(rnd):
    """Yüzme havuzu kenarı: arena fayanslı zemin, dışarıda mavi su, kulvar ipleri, şezlonglar."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dalga = np.sin(xv / 35 + np.sin(yv / 50) * 2) * np.sin(yv / 30)
    img = np.array([215, 170, 60], np.float32) + dalga[..., None] * np.array([25, 20, 10], np.float32)
    isik = (dalga > 0.75).astype(np.float32)[..., None]
    img = img * (1 - isik * 0.4) + 255 * isik * 0.4
    for y in (300, 450, AY0 + AS + 120, AY0 + AS + 270):         # kulvar ipleri
        for x in range(0, W, 26):
            c = (40, 40, 220) if (x // 26) % 3 == 0 else (245, 245, 245)
            cv2.circle(img, (x, y), 9, c, -1, LA)
    zem = np.full((H, W, 3), (175, 200, 215), np.float32) + _gurultu(rnd, H, W, 1.0, 3)
    for x in range(AX0, AX0 + AS, 75):
        cv2.line(zem, (x, AY0), (x, AY0 + AS), (140, 165, 180), 2)
    for y in range(AY0, AY0 + AS, 75):
        cv2.line(zem, (AX0, y), (AX0 + AS, y), (140, 165, 180), 2)
    cv2.rectangle(zem, (AX0 + 40, AY0 + 40), (AX0 + AS - 40, AY0 + AS - 40), (230, 170, 60), 8, LA)
    return img, zem


def _kutuphane(rnd):
    """Kütüphane: ahşap parke, dışarıda renkli kitap sırtlı raflar."""
    import cv2
    img = np.full((H, W, 3), (40, 60, 90), np.float32)
    for y in range(230, H, 70):            # raflar: her satırda yan yana kitaplar
        x = 0
        cv2.rectangle(img, (0, y + 58), (W, y + 70), (25, 40, 60), -1)
        while x < W:
            w_ = int(rnd.integers(14, 30))
            h_ = int(rnd.integers(40, 58))
            c = [(40, 40, 160), (140, 80, 30), (40, 120, 60), (40, 160, 200), (120, 50, 110), (180, 180, 180)][int(rnd.integers(0, 6))]
            cv2.rectangle(img, (x, y + 58 - h_), (x + w_ - 2, y + 58), c, -1)
            cv2.line(img, (x + 3, y + 62 - h_), (x + w_ - 5, y + 62 - h_), tuple(min(255, v + 60) for v in c), 2)
            x += w_
    zem = np.full((H, W, 3), (70, 115, 160), np.float32)
    for y in range(AY0 - 40, AY0 + AS + 40, 40):
        for x in range(AX0 - 40 + (y // 40 % 2) * 60, AX0 + AS + 40, 120):
            ton = rnd.uniform(-12, 12)
            cv2.rectangle(zem, (x, y), (x + 118, y + 38), (70 + ton, 115 + ton, 160 + ton), -1)
    zem = zem + _gurultu(rnd, H, W, 1.0, 4)
    cv2.ellipse(zem, (int(MX), int(MY)), (300, 200), 0, 0, 360, (40, 40, 140), -1, cv2.LINE_AA)        # kırmızı halı
    cv2.ellipse(zem, (int(MX), int(MY)), (300, 200), 0, 0, 360, (60, 170, 220), 6, cv2.LINE_AA)
    return img, zem


def _mutfak(rnd):
    """Mutfak: dama fayans zemin, dışarıda tezgahlar, tabaklar, tencereler."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (200, 215, 225), np.float32) + _gurultu(rnd, H, W, 1.0, 3)
    for y0, y1 in ((230, AY0 - 60), (AY0 + AS + 60, H - 20)):     # tezgahlar
        cv2.rectangle(img, (20, int(y0)), (W - 20, int(y1)), (150, 160, 170), -1)
        cv2.rectangle(img, (20, int(y0)), (W - 20, int(y1)), (90, 100, 110), 4)
    for x, y in _bos_yerler(rnd, 8, pay=120):
        if rnd.random() < 0.5:     # tabak
            cv2.circle(img, (int(x), int(y)), 48, (245, 245, 245), -1, LA)
            cv2.circle(img, (int(x), int(y)), 30, (225, 225, 230), 3, LA)
        else:                      # tencere
            cv2.circle(img, (int(x), int(y)), 50, (60, 60, 65), -1, LA)
            cv2.circle(img, (int(x), int(y)), 40, (100, 100, 110), -1, LA)
            cv2.line(img, (int(x + 45), int(y)), (int(x + 95), int(y)), (40, 40, 45), 12, LA)
    zem = np.zeros((H, W, 3), np.float32)
    k = 90
    for i in range(0, AS, k):
        for j in range(0, AS, k):
            zem[AY0 + j:AY0 + j + k, AX0 + i:AX0 + i + k] = (240, 240, 240) if ((i + j) // k) % 2 == 0 else (60, 60, 200)
    zem = zem + _gurultu(rnd, H, W, 1.0, 3)
    return img, zem


def _kale(rnd):
    """Kale avlusu: taş döşeme, dışarıda surlar, kuleler ve bayraklar."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (70, 120, 80), np.float32) + _gurultu(rnd, H, W, 2, 8)
    cv2.rectangle(img, (AX0 - 70, AY0 - 70), (AX0 + AS + 70, AY0 + AS + 70), (120, 125, 130), -1)
    for x in range(AX0 - 70, AX0 + AS + 70, 50):         # mazgallar
        for y in (AY0 - 70, AY0 + AS + 48):
            cv2.rectangle(img, (x, y), (x + 26, y + 22), (95, 100, 105), -1)
    img = _gol(img, AX0 - 70, AY0 - 70, AX0 + AS + 70, AY0 + AS + 70, 0.4, 18)
    for cx, cy in ((AX0 - 40, AY0 - 40), (AX0 + AS + 40, AY0 - 40), (AX0 - 40, AY0 + AS + 40), (AX0 + AS + 40, AY0 + AS + 40)):
        cv2.circle(img, (cx, cy), 80, (100, 105, 112), -1, LA)
        cv2.circle(img, (cx, cy), 80, (70, 72, 78), 6, LA)
        cv2.circle(img, (cx, cy), 50, (40, 50, 140), -1, LA)        # kırmızı kule çatısı
        cv2.line(img, (cx, cy), (cx + 70, cy - 20), (200, 200, 200), 3, LA)
        cv2.rectangle(img, (cx + 50, cy - 40), (cx + 90, cy - 18), (40, 180, 240), -1)
    zem = np.full((H, W, 3), (140, 150, 160), np.float32) + _gurultu(rnd, H, W, 1.0, 6)
    for y in range(AY0, AY0 + AS, 60):
        for x in range(AX0 + (y // 60 % 2) * 45, AX0 + AS, 90):
            ton = rnd.uniform(-15, 15)
            cv2.rectangle(zem, (x + 2, y + 2), (x + 88, y + 58), (140 + ton, 150 + ton, 160 + ton), -1)
    return img, zem


def _dojo(rnd):
    """Dojo: tatami minderler, dışarıda ahşap zemin ve pembe kiraz ağaçları."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (80, 130, 170), np.float32) + _gurultu(rnd, H, W, 1.0, 5)
    for x in range(0, W, 60):
        cv2.line(img, (x, 0), (x, H), (60, 100, 135), 2)
    for x, y in _bos_yerler(rnd, 7, pay=160):
        img = _gol(img, x - 70, y - 70, x + 70, y + 70, 0.3, 16)
        for _ in range(9):
            cv2.circle(img, (int(x + rnd.uniform(-45, 45)), int(y + rnd.uniform(-45, 45))), int(rnd.uniform(26, 40)),
                       (200 + rnd.uniform(0, 30), 170 + rnd.uniform(0, 30), 250), -1, LA)
    zem = np.full((H, W, 3), (120, 190, 200), np.float32)
    for j, y in enumerate(range(AY0, AY0 + AS, 225)):
        for i, x in enumerate(range(AX0, AX0 + AS, 450)):
            ofs = 225 if j % 2 else 0
            x0 = x - ofs if i else x
            for xx in (x0, x0 + 450):
                cv2.rectangle(zem, (max(AX0, xx), y), (min(AX0 + AS, xx + 450), y + 225), (40, 60, 50), 6)
    zem = zem + _gurultu(rnd, H, W, 1.0, 5)
    cv2.circle(zem, (int(MX), int(MY)), 120, (40, 40, 200), -1, LA)        # kırmızı güneş
    return img, zem


def _piramit(rnd):
    """Mısır: kumtaşı bloklar, dışarıda kum ve piramit tepeleri."""
    import cv2
    LA = cv2.LINE_AA
    img = np.array([120, 185, 225], np.float32) + _gurultu(rnd, H, W, 30, 12) + _gurultu(rnd, H, W, 1.0, 4)
    for x, y in _bos_yerler(rnd, 5, pay=170):          # piramitler (yukarıdan: 4 üçgen)
        r = rnd.uniform(70, 110)
        c = [(x, y)]
        kose = [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)]
        for j, ton in enumerate((0.95, 0.75, 0.6, 0.85)):
            pts = np.array([c[0], kose[j], kose[(j + 1) % 4]], np.int32)
            cv2.fillPoly(img, [pts], (100 * ton + 20, 170 * ton + 20, 215 * ton + 20), LA)
    zem = np.full((H, W, 3), (130, 185, 215), np.float32) + _gurultu(rnd, H, W, 1.0, 5)
    for y in range(AY0, AY0 + AS, 75):
        for x in range(AX0 + (y // 75 % 2) * 75, AX0 + AS, 150):
            cv2.rectangle(zem, (x, y), (x + 150, y + 75), (90, 140, 170), 3)
    for _ in range(26):      # oyma semboller
        x, y = rnd.uniform(AX0 + 40, AX0 + AS - 40), rnd.uniform(AY0 + 40, AY0 + AS - 40)
        k = int(rnd.integers(0, 3))
        if k == 0:
            cv2.circle(zem, (int(x), int(y)), 10, (90, 140, 170), 3, LA)
        elif k == 1:
            cv2.line(zem, (int(x), int(y - 12)), (int(x), int(y + 12)), (90, 140, 170), 3, LA)
        else:
            cv2.ellipse(zem, (int(x), int(y)), (14, 8), 0, 0, 360, (90, 140, 170), 3, LA)
    return img, zem


def _bulut(rnd):
    """Bulutların üstü: gökyüzü, yumuşak bulutlar; arena bulut platformu (yuvarlak)."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((240, 190, 130), (250, 220, 180))
    for x, y in _bos_yerler(rnd, 12, ust_y=230, pay=90):
        for _ in range(6):
            cv2.circle(img, (int(x + rnd.uniform(-60, 60)), int(y + rnd.uniform(-25, 25))), int(rnd.uniform(30, 55)),
                       (252, 250, 248), -1, LA)
    img = cv2.GaussianBlur(img, (0, 0), 3)
    zem = np.full((H, W, 3), (225, 205, 185), np.float32) + _gurultu(rnd, H, W, 18, 14)
    zem = zem - np.clip(_gurultu(rnd, H, W, 40, 1.0), 0, None) * 18
    return img, zem


def _seker(rnd):
    """Şeker diyarı: pembe-beyaz şeker zemin, dışarıda lolipoplar ve renkli şekerler."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (210, 190, 250), np.float32) + _gurultu(rnd, H, W, 1.0, 4)
    for x, y in _bos_yerler(rnd, 12, pay=110):
        if rnd.random() < 0.5:        # lolipop: spiral
            c = [(80, 80, 240), (240, 150, 60), (90, 220, 120)][int(rnd.integers(0, 3))]
            cv2.circle(img, (int(x), int(y)), 46, (250, 250, 250), -1, LA)
            for k in range(0, 360, 60):
                cv2.ellipse(img, (int(x), int(y)), (46, 46), k, 0, 30, c, -1, LA)
            cv2.circle(img, (int(x), int(y)), 46, (200, 200, 220), 3, LA)
        else:                          # yuvarlak şekerler
            for _ in range(5):
                c = [(80, 80, 240), (240, 150, 60), (90, 220, 120), (60, 220, 250)][int(rnd.integers(0, 4))]
                cv2.circle(img, (int(x + rnd.uniform(-40, 40)), int(y + rnd.uniform(-30, 30))), 14, c, -1, LA)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    aci = np.arctan2(yv - MY, xv - MX) + np.hypot(xv - MX, yv - MY) / 140
    serit = ((np.sin(aci * 6) > 0)).astype(np.float32)[..., None]
    zem = np.array([245, 240, 250], np.float32) * (1 - serit) + np.array([190, 160, 250], np.float32) * serit
    return img, zem


def _lunapark(rnd):
    """Lunapark: dönme dolap, atlıkarınca, renkli ışıklar; arena renkli dilimli zemin (yuvarlak)."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((60, 30, 40), (80, 40, 55))
    gx, gy = W // 2, 330                  # dönme dolap (üstte)
    cv2.circle(img, (gx, gy), 150, (220, 220, 230), 6, LA)
    for a in np.linspace(0, 6.28, 12, endpoint=False):
        q = (int(gx + math.cos(a) * 150), int(gy + math.sin(a) * 150))
        cv2.line(img, (gx, gy), q, (180, 180, 190), 3, LA)
        cv2.circle(img, q, 18, [(60, 60, 230), (60, 200, 250), (230, 130, 60), (90, 220, 120)][int(a * 2) % 4], -1, LA)
    for cx in (200, W - 200):             # atlıkarıncalar (altta)
        cy = AY0 + AS + 220
        for j in range(8):
            cv2.ellipse(img, (cx, cy), (130, 130), 0, j * 45, j * 45 + 45, (60, 60, 230) if j % 2 else (240, 240, 240), -1, LA)
        cv2.circle(img, (cx, cy), 30, (40, 180, 240), -1, LA)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    dilim = ((np.degrees(np.arctan2(yv - MY, xv - MX)) + 180) // 30 % 4).astype(np.int32)
    renk = np.array([(80, 80, 230), (60, 200, 250), (230, 140, 70), (100, 210, 120)], np.float32)
    zem = renk[dilim] * 0.55 + 100 + _gurultu(rnd, H, W, 1.0, 4)
    return img, zem


def _sualti(rnd):
    """Su altı: kum zemin (ışık dalgaları), dışarıda koyu mavi su ve mercanlar."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((140, 90, 20), (90, 50, 10))
    for x, y in _bos_yerler(rnd, 12, pay=110):
        c = [(80, 90, 240), (180, 90, 230), (60, 180, 250)][int(rnd.integers(0, 3))]
        for _ in range(6):         # mercan dalları
            a = rnd.uniform(0, 6.28)
            cv2.line(img, (int(x), int(y)), (int(x + math.cos(a) * 40), int(y + math.sin(a) * 40)), c, 10, LA)
            cv2.circle(img, (int(x + math.cos(a) * 40), int(y + math.sin(a) * 40)), 8, c, -1, LA)
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    kost = np.abs(np.sin(xv / 40 + np.sin(yv / 55) * 2) * np.sin(yv / 35 + np.sin(xv / 60)))
    zem = np.array([150, 190, 210], np.float32) + (kost > 0.8).astype(np.float32)[..., None] * 35
    zem = zem + _gurultu(rnd, H, W, 1.0, 5)
    return img, zem


def _mars(rnd):
    """Mars: kızıl tozlu zemin, kraterler; dışarıda kızıl kayalar (yuvarlak arena)."""
    import cv2
    LA = cv2.LINE_AA
    img = np.array([50, 80, 160], np.float32) + _gurultu(rnd, H, W, 2, 10) + _gurultu(rnd, H, W, 30, 18)
    for x, y in _bos_yerler(rnd, 14, pay=90):
        r = rnd.uniform(20, 50)
        img = _gol(img, x - r, y - r, x + r, y + r, 0.35, 10)
        cv2.ellipse(img, (int(x), int(y)), (int(r), int(r * 0.7)), rnd.uniform(0, 180), 0, 360, (40, 65, 130), -1, LA)
    zem = np.array([70, 110, 190], np.float32) + _gurultu(rnd, H, W, 1.0, 6) + _gurultu(rnd, H, W, 25, 12)
    for _ in range(9):
        x, y = MX + rnd.uniform(-1, 1) * AS * 0.35, MY + rnd.uniform(-1, 1) * AS * 0.35
        r = rnd.uniform(25, 60)
        cv2.circle(zem, (int(x), int(y)), int(r), (55, 90, 165), -1, LA)
        cv2.circle(zem, (int(x), int(y)), int(r), (95, 140, 215), 4, LA)
    return img, zem


def _ciftlik(rnd):
    """Çiftlik: toprak ve saman zemin, dışarıda çimen, saman balyaları, kırmızı ahır çatısı."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (70, 150, 90), np.float32) + _gurultu(rnd, H, W, 1.0, 6) + _gurultu(rnd, H, W, 25, 10)
    x0, x1, y0, y1 = W // 2 - 260, W // 2 + 260, 240, AY0 - 90       # ahır çatısı (yukarıdan): iki yüz, mahya
    ym = (y0 + y1) // 2
    img = _gol(img, x0 - 10, y0 - 4, x1 + 22, y1 + 22, 0.35, 14)
    cv2.rectangle(img, (x0, y0), (x1, ym), (52, 52, 170), -1)                 # güneş alan yüz
    cv2.rectangle(img, (x0, ym), (x1, y1), (34, 34, 128), -1)                 # gölgedeki yüz
    for y in range(y0 + 22, ym - 4, 22):                                      # kiremit/oluk sıraları
        cv2.line(img, (x0 + 6, y), (x1 - 6, y), (40, 40, 140), 2, LA)
    for y in range(ym + 22, y1 - 4, 22):
        cv2.line(img, (x0 + 6, y), (x1 - 6, y), (26, 26, 100), 2, LA)
    cv2.rectangle(img, (x0, y0), (x1, y1), (225, 230, 235), 6, LA)          # beyaz saçak kenarı
    cv2.line(img, (x0, ym), (x1, ym), (225, 230, 235), 8, LA)                 # mahya
    cv2.rectangle(img, (x1 - 120, y0 + 18), (x1 - 80, y0 + 58), (60, 60, 70), -1)   # baca
    cv2.circle(img, (W // 2, ym), 16, (60, 160, 210), -1, LA)                # rüzgârgülü tepesi
    cv2.line(img, (W // 2 - 30, ym), (W // 2 + 30, ym), (40, 40, 45), 4, LA)
    for x, y in _bos_yerler(rnd, 8, ust_y=AY0 - 40, pay=110):       # saman balyaları
        img = _gol(img, x - 45, y - 45, x + 45, y + 45, 0.3, 10)
        cv2.circle(img, (int(x), int(y)), 42, (90, 190, 220), -1, LA)
        for r in (30, 18, 8):
            cv2.circle(img, (int(x), int(y)), r, (60, 150, 190), 2, LA)
    zem = np.array([70, 115, 150], np.float32) + _gurultu(rnd, H, W, 1.0, 7) + _gurultu(rnd, H, W, 20, 12)
    for _ in range(120):     # saman çöpleri
        x, y = rnd.uniform(AX0, AX0 + AS), rnd.uniform(AY0, AY0 + AS)
        a = rnd.uniform(0, 6.28)
        cv2.line(zem, (int(x), int(y)), (int(x + math.cos(a) * 18), int(y + math.sin(a) * 18)), (100, 200, 230), 2, LA)
    return img, zem


def _otopark(rnd):
    """Otopark: asfalt, beyaz park çizgileri; dışarıda park etmiş arabalar."""
    import cv2
    img = np.full((H, W, 3), (70, 72, 75), np.float32) + _gurultu(rnd, H, W, 1.0, 5)
    renk = [(40, 40, 220), (220, 120, 30), (240, 240, 240), (40, 200, 250), (60, 60, 60), (80, 170, 60)]
    for y in (330, 450, AY0 + AS + 120, AY0 + AS + 240):
        for x in range(90, W - 60, 190):
            if rnd.random() < 0.75:
                _araba(img, x, y, 1 if rnd.random() < 0.5 else -1, renk[int(rnd.integers(0, len(renk)))])
    zem = np.full((H, W, 3), (80, 82, 85), np.float32) + _gurultu(rnd, H, W, 1.0, 6)
    for x in range(AX0 + 150, AX0 + AS, 150):
        cv2.line(zem, (x, AY0), (x, AY0 + 200), (235, 235, 235), 6)
        cv2.line(zem, (x, AY0 + AS - 200), (x, AY0 + AS), (235, 235, 235), 6)
    for x in range(AX0 + 40, AX0 + AS - 40, 90):
        cv2.line(zem, (x, int(MY)), (x + 45, int(MY)), (40, 200, 240), 6)
    return img, zem


def _hokey(rnd):
    """Buz hokeyi pisti: beyaz buz, kırmızı ve mavi çizgiler, orta yuvarlak; dışarıda tribün."""
    import cv2
    LA = cv2.LINE_AA
    img = _gecis((40, 32, 30), (55, 45, 42))
    for _ in range(800):
        x, y = rnd.uniform(0, W), rnd.uniform(250, H)
        if _disarida(x, y, 80):
            c = [(60, 60, 200), (200, 120, 40), (240, 240, 240), (70, 70, 70)][int(rnd.integers(0, 4))]
            cv2.circle(img, (int(x), int(y)), int(rnd.uniform(9, 14)), c, -1, LA)
    zem = np.full((H, W, 3), (250, 245, 240), np.float32) + _gurultu(rnd, H, W, 20, 6)
    cv2.line(zem, (AX0, int(MY)), (AX0 + AS, int(MY)), (50, 50, 210), 12, LA)
    for y in (AY0 + 260, AY0 + AS - 260):
        cv2.line(zem, (AX0, y), (AX0 + AS, y), (200, 120, 40), 12, LA)
    cv2.circle(zem, (int(MX), int(MY)), 150, (200, 120, 40), 6, LA)
    cv2.circle(zem, (int(MX), int(MY)), 10, (200, 120, 40), -1, LA)
    for cx, cy in ((MX - 250, AY0 + 140), (MX + 250, AY0 + 140), (MX - 250, AY0 + AS - 140), (MX + 250, AY0 + AS - 140)):
        cv2.circle(zem, (int(cx), int(cy)), 90, (50, 50, 210), 5, LA)
        cv2.circle(zem, (int(cx), int(cy)), 9, (50, 50, 210), -1, LA)
    return img, zem


def _laboratuvar(rnd):
    """Bilim laboratuvarı: beyaz fayans zemin ve parlayan çizgiler; dışarıda yeşil sıvılı tüpler, masalar."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (95, 90, 85), np.float32) + _gurultu(rnd, H, W, 1.0, 4)
    for x, y in _bos_yerler(rnd, 9, pay=110):
        c = [(90, 230, 120), (240, 200, 80), (200, 90, 240)][int(rnd.integers(0, 3))]
        cv2.circle(img, (int(x), int(y)), 48, (200, 210, 215), -1, LA)
        cv2.circle(img, (int(x), int(y)), 40, c, -1, LA)
        cv2.circle(img, (int(x - 12), int(y - 14)), 10, (255, 255, 255), -1, LA)
        img = img + 0
    zem = np.full((H, W, 3), (232, 230, 226), np.float32) + _gurultu(rnd, H, W, 1.0, 3)
    for x in range(AX0, AX0 + AS, 100):
        cv2.line(zem, (x, AY0), (x, AY0 + AS), (200, 198, 194), 2)
    for y in range(AY0, AY0 + AS, 100):
        cv2.line(zem, (AX0, y), (AX0 + AS, y), (200, 198, 194), 2)
    cv2.rectangle(zem, (AX0 + 60, AY0 + 60), (AX0 + AS - 60, AY0 + AS - 60), (230, 200, 60), 5, LA)
    cv2.circle(zem, (int(MX), int(MY)), 160, (230, 200, 60), 5, LA)
    return img, zem


def _pazar(rnd):
    """Semt pazarı: çizgili tenteli tezgâhlar, sebze-meyve kasaları; zeminde taş ve dökülmüş yapraklar."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.full((H, W, 3), (140, 150, 158), np.float32) + _gurultu(rnd, H, W, 1.2, 6)
    tente = [((40, 40, 200), (235, 235, 235)), ((60, 140, 40), (235, 235, 235)), ((180, 110, 30), (60, 200, 250)),
             ((40, 120, 230), (235, 235, 235))]
    meyve = [(40, 50, 220), (40, 160, 250), (50, 170, 60), (60, 210, 240), (80, 40, 140)]
    for x, y in _bos_yerler(rnd, 7, pay=120):          # tezgâh: yukarıdan çizgili tente + önünde kasalar
        c1, c2 = tente[int(rnd.integers(0, len(tente)))]
        img = _gol(img, x - 95, y - 55, x + 105, y + 70, 0.35, 14)
        for i in range(8):
            cv2.rectangle(img, (int(x - 90 + i * 22), int(y - 50)), (int(x - 68 + i * 22), int(y + 25)), c1 if i % 2 else c2, -1)
        cv2.rectangle(img, (int(x - 90), int(y - 50)), (int(x + 86), int(y + 25)), (40, 40, 45), 3, LA)
        for k in range(3):                              # kasalar ve içindeki meyveler
            kx = int(x - 80 + k * 58)
            cv2.rectangle(img, (kx, int(y + 30)), (kx + 50, int(y + 62)), (60, 110, 160), -1)
            c = meyve[int(rnd.integers(0, len(meyve)))]
            for j in range(6):
                cv2.circle(img, (kx + 9 + (j % 3) * 16, int(y + 39 + (j // 3) * 14)), 7, c, -1, LA)
    zem = np.full((H, W, 3), (128, 138, 146), np.float32) + _gurultu(rnd, H, W, 1.0, 7) + _gurultu(rnd, H, W, 25, 10)
    tas = ((xv % 40 < 3) | (((yv + (xv // 40 % 2) * 20) % 40) < 3)).astype(np.float32)[..., None]
    zem = zem - tas * 22
    for _ in range(40):                                 # yere düşmüş marul yaprakları ve kabuklar
        px, py = rnd.uniform(AX0 + 30, AX0 + AS - 30), rnd.uniform(AY0 + 30, AY0 + AS - 30)
        cv2.ellipse(zem, (int(px), int(py)), (9, 5), rnd.uniform(0, 180), 0, 360,
                    [(70, 170, 90), (60, 200, 240), (60, 90, 200)][int(rnd.integers(0, 3))], -1, LA)
    return img, zem


def _sirk(rnd):
    """Sirk çadırı: yukarıdan kırmızı-beyaz dilimli çadır zemini, ortada talaş serili yuvarlak pist, kenarda seyirci."""
    import cv2
    LA = cv2.LINE_AA
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    aci = (np.arctan2(yv - MY, xv - MX) + np.pi) / (2 * np.pi)
    dilim = (np.floor(aci * 24) % 2)[..., None]
    img = dilim * np.array([235, 235, 240], np.float32) + (1 - dilim) * np.array([50, 50, 200], np.float32)
    img = img * 0.8 + _gurultu(rnd, H, W, 1.2, 5)
    for _ in range(700):                                 # pistin çevresinde seyirci başları
        x, y = rnd.uniform(0, W), rnd.uniform(250, H)
        uz = math.hypot(x - MX, y - MY)
        if AS / 2 + 70 < uz < AS / 2 + 260:
            c = [(60, 60, 200), (200, 120, 40), (240, 240, 240), (40, 190, 250), (70, 70, 70)][int(rnd.integers(0, 5))]
            cv2.circle(img, (int(x), int(y)), int(rnd.uniform(9, 13)), c, -1, LA)
    cv2.circle(img, (int(MX), int(MY)), AS // 2 + 40, (40, 160, 230), 26, LA)      # pist kenarı (sarı)
    zem = np.full((H, W, 3), (120, 175, 215), np.float32) + _gurultu(rnd, H, W, 1.0, 9) + _gurultu(rnd, H, W, 18, 10)
    for _ in range(500):                                 # talaş kırıntıları
        x, y = rnd.uniform(AX0, AX0 + AS), rnd.uniform(AY0, AY0 + AS)
        a = rnd.uniform(0, 6.28)
        cv2.line(zem, (int(x), int(y)), (int(x + math.cos(a) * 7), int(y + math.sin(a) * 7)), (90, 150, 200), 2, LA)
    cv2.circle(zem, (int(MX), int(MY)), 120, (60, 60, 210), 8, LA)               # ortada kırmızı halka
    cv2.circle(zem, (int(MX), int(MY)), 30, (40, 200, 250), -1, LA)
    return img, zem


def _bowling(rnd):
    """Bowling salonu: parlak akçaağaç pist tahtaları, oluklar, ok işaretleri; dışarıda karanlık salon ve diğer pistler."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (40, 30, 35), np.float32) + _gurultu(rnd, H, W, 1.2, 4)
    for x0 in range(-60, W, 170):                      # yan pistler (dışarıda), uçlarında lobutlar
        cv2.rectangle(img, (x0, 240), (x0 + 130, AY0 - 30), (110, 170, 215), -1)
        cv2.rectangle(img, (x0 - 14, 240), (x0, AY0 - 30), (60, 60, 65), -1)
        for j, (dx, dy) in enumerate(((65, 280), (50, 262), (80, 262), (35, 244), (65, 244), (95, 244))):
            cv2.circle(img, (x0 + dx, dy + 10), 8, (245, 245, 245), -1, LA)
            cv2.circle(img, (x0 + dx, dy + 10), 8, (40, 40, 200), 2, LA)
    for x0 in range(-60, W, 170):
        cv2.rectangle(img, (x0, AY0 + AS + 30), (x0 + 130, H), (110, 170, 215), -1)
    zem = np.zeros((H, W, 3), np.float32)
    for k, x in enumerate(range(AX0, AX0 + AS, 36)):    # tahta şeritler
        c = (120 + (k % 3) * 8, 175 + (k % 2) * 8, 220)
        zem[:, x:x + 36] = c
        zem[:, x:x + 2] = (90, 140, 185)
    zem += _gurultu(rnd, H, W, 1.0, 5)
    for x in (AX0 + 40, AX0 + AS - 40):                 # oluklar
        cv2.rectangle(zem, (x - 26, AY0), (x + 26, AY0 + AS), (70, 70, 75), -1)
    for j in range(7):                                  # yön okları
        x = int(MX + (j - 3) * 90)
        y = int(MY + 220 + abs(j - 3) * 25)
        cv2.fillPoly(zem, [np.array([(x, y - 24), (x - 12, y + 10), (x + 12, y + 10)], np.int32)], (60, 90, 140), LA)
    return img, zem


_YAP = {"bahce": _bahce, "havuz": _havuz, "kutuphane": _kutuphane, "mutfak": _mutfak, "kale": _kale, "dojo": _dojo,
        "piramit": _piramit, "bulut": _bulut, "seker": _seker, "lunapark": _lunapark, "sualti": _sualti, "mars": _mars,
        "ciftlik": _ciftlik, "otopark": _otopark, "hokey": _hokey, "laboratuvar": _laboratuvar,
        "buzgolu": _buzgolu, "plaj": _plaj, "uzay": _uzay, "orman": _orman, "col": _col, "gemi": _gemi,
        "satranc": _satranc, "gecesehir": _gecesehir,
        "meydan": _meydan, "futbol": _futbol, "basket": _basket, "tenis": _tenis, "ring": _ring, "cati": _cati, "kafe": _kafe, "ofis": _ofis, "kulup": _kulup, "otoyol": _otoyol,
        "yanardag": _yanardag, "pazar": _pazar, "sirk": _sirk, "bowling": _bowling}


def _yilbasi(rnd):
    """Karlı yılbaşı meydanı (yukarıdan): karla kaplı çam ağaçları, renkli süsler, hediye kutuları; arena buz pisti."""
    import cv2
    LA = cv2.LINE_AA
    img = np.full((H, W, 3), (246, 240, 236), np.float32) + _gurultu(rnd, H, W, 6, 6) + _gurultu(rnd, H, W, 1, 3)
    noktalar = _bos_yerler(rnd, 14, pay=110)
    for n_, (x, y) in enumerate(noktalar):
        if n_ % 3 == 2:                                  # hediye kutusu
            r = int(rnd.uniform(34, 50))
            c = [(60, 60, 210), (70, 150, 60), (200, 120, 50), (60, 180, 230)][int(rnd.integers(0, 4))]
            img = _gol(img, x - r, y - r, x + r, y + r, 0.35, 10)
            cv2.rectangle(img, (int(x - r), int(y - r)), (int(x + r), int(y + r)), c, -1, LA)
            cv2.rectangle(img, (int(x - r), int(y - r)), (int(x + r), int(y + r)), tuple(v * 0.6 for v in c), 3, LA)
            kur = (60, 210, 245) if c != (60, 180, 230) else (60, 60, 210)
            cv2.rectangle(img, (int(x - 7), int(y - r)), (int(x + 7), int(y + r)), kur, -1)
            cv2.rectangle(img, (int(x - r), int(y - 7)), (int(x + r), int(y + 7)), kur, -1)
            cv2.circle(img, (int(x), int(y)), 12, kur, -1, LA)
            continue
        r = rnd.uniform(70, 105)                         # çam ağacı (yukarıdan): katmanlı yıldız
        img = _gol(img, x - r, y - r, x + r, y + r, 0.35, 18)
        for kat, (oran, ton) in enumerate(((1.0, 0.75), (0.72, 0.9), (0.45, 1.05))):
            pts = []
            for i in range(16):
                a = i * math.pi / 8 + kat * 0.2
                rr = r * oran * (1.0 if i % 2 == 0 else 0.68)
                pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
            yesil = (60 * ton, 120 * ton, 40 * ton)
            cv2.fillPoly(img, [np.int32(pts)], yesil, LA)
            for i in range(0, 16, 2):                    # dal uçlarında kar
                px, py = pts[i]
                cv2.circle(img, (int(px), int(py)), int(6 + 3 * oran), (250, 250, 252), -1, LA)
        for _ in range(9):                               # renkli süs topları
            a, rr = rnd.uniform(0, 6.28), rnd.uniform(0.2, 0.8) * r
            c = [(50, 50, 230), (40, 200, 250), (230, 120, 60), (200, 80, 200)][int(rnd.integers(0, 4))]
            cv2.circle(img, (int(x + rr * math.cos(a)), int(y + rr * math.sin(a))), 9, c, -1, LA)
            cv2.circle(img, (int(x + rr * math.cos(a)) - 3, int(y + rr * math.sin(a)) - 3), 3, (255, 255, 255), -1, LA)
        yp = [(x + (22 if i % 2 == 0 else 9) * math.cos(-math.pi / 2 + i * math.pi / 5),
               y + (22 if i % 2 == 0 else 9) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
        cv2.fillPoly(img, [np.int32(yp)], (40, 215, 255), LA)        # tepede yıldız
    zem = np.array([245, 228, 205], np.float32) + _gurultu(rnd, H, W, 14, 7) + _gurultu(rnd, H, W, 1.0, 3)
    for _ in range(40):                                  # buzda paten izleri
        x0, y0 = rnd.uniform(AX0, AX0 + AS), rnd.uniform(AY0, AY0 + AS)
        a = rnd.uniform(0, 6.28)
        L = rnd.uniform(60, 180)
        cv2.line(zem, (int(x0), int(y0)), (int(x0 + L * math.cos(a)), int(y0 + L * math.sin(a))),
                 (252, 242, 230), 2, LA)
    return img, zem


_YAP["yilbasi"] = _yilbasi


@lru_cache(maxsize=8)
def arka_plan(ad: str) -> np.ndarray:
    """Mekanın sabit görüntüsü (sınır hariç: sınır her karede çizilir, çarpınca esner/çatlar)."""
    import cv2
    rnd = np.random.default_rng(sum(map(ord, ad)) * 7)
    dis, zem = _YAP.get(ad, _ring)(rnd)
    m = _arena_maske(yuvarlak_mu(ad))
    img = np.asarray(dis, np.float32) * (1 - m) + np.asarray(zem, np.float32) * m
    # kenara yakın iç gölge (derinlik)
    ic = cv2.GaussianBlur(1 - m[..., 0], (0, 0), 12)[..., None] * m
    img = img * (1 - 0.25 * ic)
    # üst panel okunaklı olsun: en üst biraz koyu
    yy = np.clip(1 - np.linspace(0, 1, H, dtype=np.float32) / 0.17, 0, 1)[:, None, None]
    img = img * (1 - 0.45 * yy)
    return np.clip(img, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ canlı hareket
@lru_cache(maxsize=1)
def _led_izgara() -> tuple:
    n = 8
    rnd = np.random.default_rng(5)
    faz = rnd.uniform(0, 6.28, (n, n))
    renk = np.array([(200, 60, 255), (255, 200, 40), (255, 80, 160), (80, 255, 120)], np.float32)
    secim = rnd.integers(0, 4, (n, n))
    return faz, renk[secim]


def canli(img: np.ndarray, ad: str, t: float) -> None:
    """Her karede değişen şeyler (arena zemini ve çevresi; karakterlerden önce çizilir)."""
    import cv2
    LA = cv2.LINE_AA
    if ad == "kulup":            # dans pisti: kareler sırayla yanıp söner
        faz, renk = _led_izgara()
        parlak = (0.5 + 0.5 * np.sin(t * 3.2 + faz)) ** 2
        kucuk = (renk * parlak[..., None] * 0.55).astype(np.float32)
        buyuk = cv2.resize(kucuk, (AS, AS), interpolation=cv2.INTER_NEAREST)
        hucre = AS // 8
        izgara = np.ones((AS, AS, 1), np.float32)
        for j in range(0, AS, hucre):
            izgara[j:j + 6] = 0.25
            izgara[:, j:j + 6] = 0.25
        bol = img[AY0:AY0 + AS, AX0:AX0 + AS].astype(np.float32)
        img[AY0:AY0 + AS, AX0:AX0 + AS] = np.clip(bol + buyuk * izgara, 0, 255).astype(np.uint8)
    elif ad == "otoyol":         # iki yolda karşılıklı geçen arabalar
        for yi, (y0, y1) in enumerate(YOLLAR):
            for serit in (0, 1):
                yon = 1 if serit == 0 else -1
                yc = y0 + (y1 - y0) * (0.27 if serit == 0 else 0.73)
                for j in range(3):
                    rnd = np.random.default_rng(yi * 100 + serit * 10 + j)
                    hiz = rnd.uniform(380, 560)
                    bas = rnd.uniform(0, W + 600)
                    x = (bas + yon * hiz * t) % (W + 600) - 300
                    _araba(img, x, yc, yon, tuple(int(c) for c in rnd.choice(
                        [(40, 40, 220), (220, 120, 30), (240, 240, 240), (40, 200, 250), (60, 60, 60), (80, 170, 60)])))
    elif ad == "pazar":          # arena dışında gagalayarak gezen güvercinler
        for j in range(7):
            rnd = np.random.default_rng(300 + j)
            while True:
                x0, y0 = rnd.uniform(40, W - 40), rnd.uniform(300, H - 40)
                if _disarida(x0, y0, 60):
                    break
            yon = 1 if rnd.random() < 0.5 else -1
            x = x0 + math.sin(t * 0.4 + j) * 40 * yon
            gaga = (int(t * 3 + j) % 3) == 0                  # ara ara başını eğip gagalar
            cv2.ellipse(img, (int(x), int(y0)), (16, 11), 0, 0, 360, (120, 115, 125), -1, LA)
            cv2.ellipse(img, (int(x - 4 * yon), int(y0 - 2)), (9, 6), 0, 0, 360, (95, 90, 100), -1, LA)
            hx, hy = int(x + 15 * yon), int(y0 - (2 if gaga else 9))
            cv2.circle(img, (hx, hy), 7, (110, 120, 100), -1, LA)
            cv2.circle(img, (hx + 4 * yon, hy - 1), 2, (20, 20, 20), -1, LA)
            cv2.line(img, (hx + 6 * yon, hy + 1), (hx + 11 * yon, hy + 3), (60, 120, 220), 2, LA)
    elif ad == "yanardag":       # lavda kabarcıklar, yukarı uçan korlar
        for j in range(26):
            rnd = np.random.default_rng(j)
            per = rnd.uniform(1.5, 3.0)
            u = ((t + rnd.uniform(0, per)) % per) / per
            while True:
                x, y = rnd.uniform(20, W - 20), rnd.uniform(300, H - 20)
                if math.hypot(x - MX, y - MY) > AS / 2 + 50:
                    break
            r = int(4 + 16 * u)
            cv2.circle(img, (int(x), int(y)), r, (60, 200, 255), 2 if u < 0.9 else 1, LA)
            if u < 0.9:
                cv2.circle(img, (int(x - r * 0.3), int(y - r * 0.3)), max(1, r // 4), (150, 240, 255), -1, LA)
        for j in range(30):
            rnd = np.random.default_rng(500 + j)
            per = rnd.uniform(2.0, 4.0)
            u = ((t + rnd.uniform(0, per)) % per) / per
            x = rnd.uniform(0, W) + math.sin(t * 2 + j) * 12
            y = H - u * (H - 250)
            if _disarida(x, y, 20) or math.hypot(x - MX, y - MY) > AS / 2 + 10:
                cv2.circle(img, (int(x), int(y)), 3, (80, 180, 255), -1, LA)
    elif ad == "uzay":           # yanıp sönen yıldızlar
        for j in range(40):
            rnd = np.random.default_rng(900 + j)
            x, y = rnd.uniform(0, W), rnd.uniform(220, H)
            if _disarida(x, y, 30):
                b = 0.5 + 0.5 * math.sin(t * rnd.uniform(2, 5) + j)
                cv2.circle(img, (int(x), int(y)), 2, (int(255 * b), int(255 * b), int(255 * b)), -1, LA)
    elif ad in ("buzgolu", "yilbasi"):        # yağan kar
        for j in range(60):
            rnd = np.random.default_rng(700 + j)
            per = rnd.uniform(4, 8)
            u = ((t + rnd.uniform(0, per)) % per) / per
            x = (rnd.uniform(0, W) + math.sin(t + j) * 20) % W
            y = 220 + u * (H - 220)
            cv2.circle(img, (int(x), int(y)), int(rnd.uniform(2, 4)), (255, 255, 255), -1, LA)
    elif ad == "gecesehir":      # yanıp sönen pencere ışıkları
        k = int(t * 3)
        for j in range(8):
            rnd = np.random.default_rng(k * 20 + j)
            x, y = rnd.uniform(0, W), rnd.uniform(240, H)
            if _disarida(x, y, 60):
                cv2.rectangle(img, (int(x), int(y)), (int(x) + 12, int(y) + 8), (150, 240, 255), -1)
    elif ad == "dojo":           # düşen kiraz yaprakları
        for j in range(40):
            rnd = np.random.default_rng(1100 + j)
            per = rnd.uniform(5, 9)
            u = ((t + rnd.uniform(0, per)) % per) / per
            x = (rnd.uniform(0, W) + math.sin(t * 1.5 + j) * 30) % W
            y = 220 + u * (H - 220)
            cv2.ellipse(img, (int(x), int(y)), (6, 4), (t * 90 + j * 40) % 360, 0, 360, (210, 180, 255), -1, LA)
    elif ad == "sualti":         # yükselen kabarcıklar ve yüzen balıklar
        for j in range(30):
            rnd = np.random.default_rng(1300 + j)
            per = rnd.uniform(3, 6)
            u = ((t + rnd.uniform(0, per)) % per) / per
            x = rnd.uniform(0, W) + math.sin(t * 2 + j) * 10
            y = H - u * (H - 220)
            if _disarida(x, y, 20):
                cv2.circle(img, (int(x), int(y)), int(rnd.uniform(3, 7)), (255, 240, 220), 2, LA)
        for j in range(5):
            rnd = np.random.default_rng(1400 + j)
            yon = 1 if j % 2 else -1
            y = [300, 420, AY0 + AS + 120, AY0 + AS + 260, AY0 + AS + 360][j]
            x = (rnd.uniform(0, W) + yon * 90 * t) % (W + 200) - 100
            c = [(40, 160, 250), (230, 150, 60), (90, 220, 250), (200, 100, 240), (60, 200, 120)][j]
            cv2.ellipse(img, (int(x), int(y)), (26, 14), 0, 0, 360, c, -1, LA)
            kuy = x - yon * 26
            cv2.fillPoly(img, [np.array([(kuy, y), (kuy - yon * 16, y - 12), (kuy - yon * 16, y + 12)], np.int32)], c, LA)
            cv2.circle(img, (int(x + yon * 14), int(y - 3)), 3, (20, 20, 20), -1, LA)
    elif ad == "lunapark":       # yanıp sönen lunapark ışıkları
        for j in range(24):
            a = j / 24 * 6.28 + t * 0.6
            q = (int(W // 2 + math.cos(a) * 150), int(330 + math.sin(a) * 150))
            on = (j + int(t * 6)) % 3 == 0
            cv2.circle(img, q, 6, (120, 240, 255) if on else (60, 90, 120), -1, LA)
    elif ad == "ring":           # seyircide fotoğraf flaşları
        k = int(t * 6)
        for j in range(4):
            rnd = np.random.default_rng(k * 10 + j)
            x, y = rnd.uniform(0, W), rnd.uniform(300, H)
            if _disarida(x, y, 90):
                cv2.circle(img, (int(x), int(y)), 7, (255, 255, 255), -1, LA)
                cv2.circle(img, (int(x), int(y)), 16, (230, 240, 255), 2, LA)


def _araba(img, x, y, yon, renk) -> None:
    """Yukarıdan görünen araba."""
    import cv2
    LA = cv2.LINE_AA
    L, G = 150, 70
    x0, x1 = x - L / 2, x + L / 2
    _yuvarlak_kutu(img, x0 + 4, y - G / 2 + 8, x1 + 4, y + G / 2 + 8, 16, (40, 44, 46))      # gölge
    _yuvarlak_kutu(img, x0, y - G / 2, x1, y + G / 2, 16, renk)
    on = x1 - 34 if yon > 0 else x0 + 34
    arka = x0 + 30 if yon > 0 else x1 - 30
    cam = (60, 50, 45)
    _yuvarlak_kutu(img, min(on, on - 26 * yon), y - G / 2 + 9, max(on, on - 26 * yon), y + G / 2 - 9, 6, cam)
    _yuvarlak_kutu(img, min(arka, arka + 18 * yon), y - G / 2 + 11, max(arka, arka + 18 * yon), y + G / 2 - 11, 5, cam)
    fx = x1 - 4 if yon > 0 else x0 + 4
    for dy in (-G / 2 + 12, G / 2 - 12):
        cv2.circle(img, (int(fx), int(y + dy)), 6, (200, 245, 255), -1, LA)


# ------------------------------------------------------------------ sınır (her karede, çarpınca tepki verir)
@lru_cache(maxsize=2)
def _yol(yuvarlak: bool) -> tuple:
    """Sınır çizgisi boyunca noktalar ve dışa doğru normaller (kapalı)."""
    if yuvarlak:
        a = np.linspace(0, 2 * np.pi, 241)[:-1]
        n = np.stack([np.cos(a), np.sin(a)], 1)
        return np.array([MX, MY]) + n * AS / 2, n
    pts, nor = [], []
    adim = 12
    for x in np.arange(AX0, AX0 + AS, adim):
        pts.append((x, AY0)), nor.append((0, -1))
    for y in np.arange(AY0, AY0 + AS, adim):
        pts.append((AX0 + AS, y)), nor.append((1, 0))
    for x in np.arange(AX0 + AS, AX0, -adim):
        pts.append((x, AY0 + AS)), nor.append((0, 1))
    for y in np.arange(AY0 + AS, AY0, -adim):
        pts.append((AX0, y)), nor.append((-1, 0))
    return np.array(pts, float), np.array(nor, float)


ESNEK = {"insan": (40.0, 2.2, 6.0), "pano": (14.0, 5.0, 16.0), "ped": (22.0, 4.0, 12.0), "cit": (30.0, 3.5, 15.0),
         "ip": (46.0, 3.0, 17.0), "ahsap": (20.0, 4.5, 14.0), "bariyer": (26.0, 3.5, 12.0), "neon": (16.0, 4.0, 22.0)}


def _sekil_degisimi(pts, sinir, gocuklar, t) -> np.ndarray:
    """Çarpmaların sınırı ne kadar dışarı ittiği (yay gibi salınıp söner)."""
    if sinir not in ESNEK:
        return np.zeros(len(pts))
    tepe, sonum, frek = ESNEK[sinir]
    d = np.zeros(len(pts))
    for g in gocuklar:
        yas = t - g["t"]
        if yas < 0 or yas > 2.0:
            continue
        guc = min(1.0, yas / 0.06) * math.exp(-yas * sonum) * math.cos(yas * frek)
        A = tepe * min(1.4, g.get("derin", 12) / 14) * guc
        uz = np.hypot(pts[:, 0] - g["p"][0], pts[:, 1] - g["p"][1])
        d += A * np.exp(-(uz / 85.0) ** 2)
    return d


def _cizgi(img, pts, renk, kalin, kapali=True):
    import cv2
    cv2.polylines(img, [np.round(pts).astype(np.int32)], kapali, renk, int(kalin), cv2.LINE_AA)


def sinir_ciz(img: np.ndarray, ad: str, t: float, gocuklar: list) -> None:
    import cv2
    LA = cv2.LINE_AA
    M = MEKANLAR.get(ad, MEKANLAR["ring"])
    sinir = M["sinir"]
    pts, nor = _yol(yuvarlak_mu(ad))
    d = _sekil_degisimi(pts, sinir, gocuklar, t)

    def kay(ofs):
        return pts + nor * (d + ofs)[:, None]
    if sinir == "ip":            # üç ip (kırmızı, beyaz, mavi) + köşe direkleri
        for ofs, c in ((26, (200, 60, 30)), (15, (245, 245, 245)), (4, (40, 40, 220))):
            _cizgi(img, kay(ofs), (25, 20, 20), 10)
            _cizgi(img, kay(ofs), c, 6)
        for j, (cx, cy) in enumerate(((AX0, AY0), (AX0 + AS, AY0), (AX0 + AS, AY0 + AS), (AX0, AY0 + AS))):
            c = (40, 40, 210) if j % 2 == 0 else (200, 70, 30)
            _yuvarlak_kutu(img, cx - 22, cy - 22, cx + 22, cy + 22, 8, (25, 20, 20))
            _yuvarlak_kutu(img, cx - 18, cy - 18, cx + 18, cy + 18, 6, c)
            cv2.circle(img, (int(cx - 6), int(cy - 6)), 5, (255, 255, 255), -1, LA)
    elif sinir == "ahsap":       # kafe: ahşap korkuluk, direkler
        _cizgi(img, kay(10), (25, 45, 70), 22)
        _cizgi(img, kay(10), (45, 90, 140), 16)
        _cizgi(img, kay(6), (80, 140, 195), 4)
        k = kay(10)
        for j in range(0, len(k), 9):
            x, y = k[j]
            _yuvarlak_kutu(img, x - 13, y - 13, x + 13, y + 13, 5, (30, 60, 95))
    elif sinir == "bariyer":     # otoyol: metal bariyer, direkler, sarı-siyah uyarı
        _cizgi(img, kay(10), (60, 60, 65), 20)
        _cizgi(img, kay(10), (200, 200, 205), 14)
        _cizgi(img, kay(10), (130, 130, 135), 3)
        k = kay(10)
        for j in range(0, len(k), 8):
            x, y = k[j]
            cv2.rectangle(img, (int(x - 9), int(y - 9)), (int(x + 9), int(y + 9)), (70, 70, 75), -1)
            cv2.rectangle(img, (int(x - 5), int(y - 5)), (int(x + 5), int(y + 5)), (40, 200, 250), -1)
    elif sinir == "neon":        # kulüp: pembe neon tüp (çarpınca titrer)
        titre = any(0 <= t - g["t"] < 0.45 and int((t - g["t"]) * 30) % 2 == 0 for g in gocuklar)
        _cizgi(img, kay(8), (90, 30, 130), 20)
        if not titre:
            _cizgi(img, kay(8), (200, 90, 255), 10)
            _cizgi(img, kay(8), (250, 220, 255), 3)
    elif sinir == "cam":         # ofis: cam bölme (ince, açık mavi), çerçeve direkleri
        _cizgi(img, kay(6), (150, 140, 120), 12)
        _cizgi(img, kay(6), (245, 230, 200), 8)
        _cizgi(img, kay(3), (255, 255, 255), 2)
        k = kay(6)
        for j in range(0, len(k), 19):
            x, y = k[j]
            cv2.rectangle(img, (int(x - 7), int(y - 7)), (int(x + 7), int(y + 7)), (90, 90, 95), -1)
    elif sinir == "kenar":       # çatı kenarı (alçak beton duvar)
        _cizgi(img, kay(14), (90, 92, 95), 30)
        _cizgi(img, kay(13), (185, 188, 190), 22)
        _cizgi(img, kay(5), (215, 218, 220), 4)
    elif sinir == "kaya":        # yanardağ: kaya halka, dışı parlayan lav
        _cizgi(img, kay(16), (40, 130, 255), 40)
        _cizgi(img, kay(13), (34, 32, 40), 28)
        rnd = np.random.default_rng(3)
        k = kay(13)
        for j in range(0, len(k), 3):
            x, y = k[j] + rnd.uniform(-8, 8, 2)
            cv2.circle(img, (int(x), int(y)), int(rnd.uniform(3, 7)), (62, 58, 68), -1, LA)
    elif sinir == "insan":       # meydan: insanlardan oluşan, biraz yamuk halka (çocuklar da var)
        for kisi in _kalabalik():
            a, ofs, olcek, govde, sac, faz, ten, kol = kisi
            nn = np.array([math.cos(a), math.sin(a)])
            tg = np.array([-nn[1], nn[0]])
            j = int(round(a / (2 * np.pi) * len(pts))) % len(pts)
            uz = AS / 2 + ofs + d[j] + math.sin(t * 3.0 + faz) * 2.5
            c = np.array([MX, MY]) + nn * uz
            ang = math.degrees(a) + 90
            omuz = (int(24 * olcek), int(15 * olcek))
            cv2.ellipse(img, (int(c[0] + 4), int(c[1] + 6)), omuz, ang, 0, 360, (45, 45, 50), -1, LA)    # gölge
            if kol:              # tezahürat: eller yukarıda (arenaya doğru)
                for sg in (-1, 1):
                    el = c - nn * 20 * olcek + tg * sg * 20 * olcek + nn * math.sin(t * 9 + faz) * 4
                    cv2.line(img, tuple((c + tg * sg * 14 * olcek).astype(int)), tuple(el.astype(int)), govde,
                             int(8 * olcek), LA)
                    cv2.circle(img, tuple(el.astype(int)), int(5 * olcek), ten, -1, LA)
            cv2.ellipse(img, (int(c[0]), int(c[1])), omuz, ang, 0, 360, govde, -1, LA)
            cv2.ellipse(img, (int(c[0]), int(c[1])), omuz, ang, 0, 360, tuple(int(v * 0.6) for v in govde), 2, LA)
            kafa = c - nn * 2 * olcek
            cv2.circle(img, tuple(kafa.astype(int)), int(13 * olcek), ten, -1, LA)
            cv2.ellipse(img, tuple(kafa.astype(int)), (int(13 * olcek), int(13 * olcek)), math.degrees(a), -110, 110,
                        sac, -1, LA)       # saç: başın arka yarısı (arenaya bakıyorlar)
    elif sinir == "pano":        # futbol: reklam panoları (renkli şeritler)
        _cizgi(img, kay(12), (30, 30, 30), 22)
        k = kay(12)
        renkler = [(40, 40, 210), (220, 150, 40), (40, 200, 240), (240, 240, 240)]
        for j in range(0, len(k) - 1):
            c = renkler[(j // 14) % len(renkler)]
            cv2.line(img, tuple(np.round(k[j]).astype(int)), tuple(np.round(k[j + 1]).astype(int)), c, 16, LA)
    elif sinir == "ped":         # basketbol: yastıklı kenar
        _cizgi(img, kay(11), (30, 30, 40), 24)
        _cizgi(img, kay(11), (150, 60, 30), 18)
        _cizgi(img, kay(7), (200, 110, 70), 4)
    elif sinir == "cit":         # tenis: tel örgü çit (yeşil)
        k = kay(9)
        _cizgi(img, k, (40, 70, 40), 14)
        _cizgi(img, k, (90, 140, 80), 8)
        for j in range(0, len(k), 2):
            x, y = k[j]
            cv2.circle(img, (int(x), int(y)), 3, (150, 190, 150), -1, LA)
        for j in range(0, len(k), 16):
            x, y = k[j]
            cv2.circle(img, (int(x), int(y)), 9, (50, 60, 50), -1, LA)
    for g in gocuklar:
        _darbe(img, M, g, t)


@lru_cache(maxsize=1)
def _kalabalik() -> list:
    """Meydandaki halkayı oluşturan insanlar: iki sıra, biraz düzensiz, aralarında çocuklar; bazıları tezahürat yapar."""
    rnd = np.random.default_rng(11)
    out = []
    for sira, (taban, adet) in enumerate(((34, 54), (84, 60))):
        for j in range(adet):
            a = (j + rnd.uniform(-0.25, 0.25) + sira * 0.5) / adet * 2 * np.pi
            cocuk = rnd.uniform() < 0.2
            olcek = (rnd.uniform(0.66, 0.76) if cocuk else rnd.uniform(0.95, 1.12)) * 1.2
            ofs = taban + rnd.uniform(-8, 12) + 14 * math.sin(a * 3 + 1.3) + (-10 if cocuk and sira == 0 else 0)
            govde = tuple(int(c) for c in rnd.choice([(40, 40, 200), (200, 120, 40), (60, 170, 60), (225, 225, 225),
                                                      (40, 160, 230), (140, 60, 140), (60, 60, 70), (180, 140, 90),
                                                      (90, 90, 230), (200, 200, 80)]))
            sac = tuple(int(c) for c in rnd.choice([(30, 30, 35), (40, 60, 90), (60, 100, 150), (20, 20, 20),
                                                    (90, 160, 210)]))
            ten = tuple(int(c) for c in rnd.choice([(150, 185, 225), (120, 160, 205), (90, 125, 170), (170, 205, 240)]))
            out.append((a, ofs, olcek, govde, sac, rnd.uniform(0, 6.28), ten, bool(rnd.uniform() < 0.3)))
    out.sort(key=lambda k: -k[1])       # önce dış sıra, sonra iç sıra çizilsin
    return out


def _darbe(img, M, g, t) -> None:
    """Çarpma anı: beyaz halka, (sert sınırlarda) çatlak ve sönen kırıntılar."""
    import cv2
    LA = cv2.LINE_AA
    yas = t - g["t"]
    if yas < 0 or yas > 2.2:
        return
    p = np.array(g["p"], float)
    nn = g.get("n")
    if nn is None:
        nn = {0: (-1.0, 0.0), 1: (1.0, 0.0), 2: (0.0, -1.0), 3: (0.0, 1.0)}[g.get("kenar", 0)]
    n = np.array(nn, float)
    tg = np.array([-n[1], n[0]])
    rnd = np.random.default_rng(int(g["t"] * 1000) + int(p[0]) * 7)
    sinir = M["sinir"]
    if yas < 0.25:
        u = yas / 0.25
        kat = img.copy()
        cv2.circle(kat, (int(p[0]), int(p[1])), int(20 + 70 * u), (255, 255, 255), 5, LA)
        a = 0.7 * (1 - u)
        cv2.addWeighted(kat, a, img, 1 - a, 0, dst=img)
    if sinir in ("cam", "kenar", "kaya") and yas < 1.6:
        s = 1 - yas / 1.6
        renk = (255, 255, 255) if sinir == "cam" else (50, 50, 55)
        renk = tuple(int(c * s + 128 * (1 - s)) for c in renk)
        for _ in range(7 if sinir == "cam" else 4):
            q = p.copy()
            yon = -n + tg * rnd.uniform(-1.2, 1.2)
            for _ in range(3):
                yon = yon / (np.linalg.norm(yon) + 1e-9)
                q2 = q + yon * rnd.uniform(12, 26)
                cv2.line(img, tuple(q.astype(int)), tuple(q2.astype(int)), renk, 2, LA)
                q = q2
                yon = yon + tg * rnd.uniform(-0.6, 0.6)
    if yas < 0.9:
        adet = 10 if sinir in ("cam", "kenar", "kaya") else 5
        renk = M.get("parca", (200, 200, 200))
        for _ in range(adet):
            hiz = rnd.uniform(200, 480)
            yon = -n * rnd.uniform(0.4, 1.0) + tg * rnd.uniform(-1, 1)
            yon = yon / (np.linalg.norm(yon) + 1e-9)
            q = p + yon * hiz * yas + np.array([0, 650 * yas * yas])
            b = max(1.0, rnd.uniform(4, 9) * (1 - yas / 0.9))
            aci = rnd.uniform(0, 6.28) + yas * 8
            ucg = np.array([[math.cos(aci + k * 2.09) * b, math.sin(aci + k * 2.09) * b] for k in range(3)]) + q
            cv2.fillPoly(img, [np.round(ucg).astype(np.int32)], tuple(int(c) for c in renk), LA)
