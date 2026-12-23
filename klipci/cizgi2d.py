"""Hikaye için 2D çizgi film karakterleri, tamamen kodla çizilir (internet yok, Blender yok, ücretsiz).
Örnek videodaki gibi: koyu kahve kalın çizgi, düz renk, köşeli yüz, büyük gözler, kanca burun, göğüsten yukarı,
arkada bulanık boyalı sahne, film greni. Karakter her sahnede birebir aynı kalır; ağız sesle açılıp kapanır,
gözler kırpar, eller ifadeye göre hareket eder."""
from __future__ import annotations

import hashlib
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

S = 2                      # çizim inceliği: 2 kat büyük çizilip küçültülür (yumuşak kenar)
SW, SH = 1000, 2000        # karakter kağıdı (son boyut)
CIZGI = (52, 32, 26)       # koyu kahve çizgi
KAL = 7                    # çizgi kalınlığı (son boyut)
TEN = [(236, 190, 150), (222, 168, 125), (198, 140, 100), (168, 112, 78), (245, 205, 170)]
GOZ_REN = [(92, 60, 36), (70, 110, 70), (60, 95, 140), (110, 90, 50)]
SAC_REN = {"siyah": (40, 32, 30), "kahve": (100, 62, 36), "sari": (226, 186, 92), "beyaz": (238, 236, 228),
           "kizil": (170, 72, 40), "gri": (150, 148, 144), "kumral": (140, 98, 60)}


def _kar(r, oran=0.78):
    return tuple(int(c * oran) for c in r)


def _ac(r, oran=0.25):
    return tuple(int(c + (255 - c) * oran) for c in r)


def _rgb(v, vars_=(120, 120, 125)):
    try:
        r, g, b = (int(x) for x in v)
        return (r, g, b)
    except (TypeError, ValueError):
        return vars_


def _tohum(ad: str) -> int:
    return int(hashlib.md5(ad.encode("utf-8")).hexdigest()[:8], 16)


class Kalem:
    """S kat büyük RGBA kağıt üzerine çizgili şekiller (koordinatlar son boyutta verilir)."""

    def __init__(self, w=SW, h=SH):
        from PIL import Image, ImageDraw
        self.im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def _p(pts):
        return [(x * S, y * S) for x, y in pts]

    def poly(self, pts, fill, kal=KAL):
        p = self._p(pts)
        if kal:
            self.d.polygon(p, fill=CIZGI)
            self.d.line(p + [p[0]], fill=CIZGI, width=int(kal * S * 2), joint="curve")
            for (x, y) in p:
                r = kal * S
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=CIZGI)
        self.d.polygon(p, fill=fill)

    def elips(self, cx, cy, rx, ry, fill, kal=KAL):
        if kal:
            self.d.ellipse(((cx - rx - kal) * S, (cy - ry - kal) * S, (cx + rx + kal) * S, (cy + ry + kal) * S),
                           fill=CIZGI)
        self.d.ellipse(((cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S), fill=fill)

    def cizgi(self, pts, kal=KAL, renk=CIZGI):
        p = self._p(pts)
        self.d.line(p, fill=renk, width=int(kal * S), joint="curve")
        r = kal * S / 2
        for x, y in (p[0], p[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=renk)

    def kol(self, pts, renk, kal=110):
        """Kalın kol/kolluk: önce çizgi rengiyle geniş, sonra kendi rengiyle."""
        self.cizgi(pts, kal + KAL * 2, CIZGI)
        self.cizgi(pts, kal, renk)

    def bitir(self):
        from PIL import Image
        return self.im.resize((self.im.width // S, self.im.height // S), Image.LANCZOS)


def _yay(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _kafa_noktalari(cx, cy, rx, ry, cocuk=False):
    """Örnek videodaki gibi köşeli (altıgene yakın) yüz: geniş elmacık, sivri olmayan düz çene."""
    k = 0.86 if cocuk else 0.72
    return [(cx - rx * 0.80, cy - ry * 0.88), (cx - rx * 0.30, cy - ry), (cx + rx * 0.30, cy - ry),
            (cx + rx * 0.80, cy - ry * 0.88), (cx + rx, cy - ry * 0.35), (cx + rx * 0.98, cy + ry * 0.30),
            (cx + rx * k, cy + ry * 0.82), (cx + rx * 0.32, cy + ry), (cx - rx * 0.32, cy + ry),
            (cx - rx * k, cy + ry * 0.82), (cx - rx * 0.98, cy + ry * 0.30), (cx - rx, cy - ry * 0.35)]


def tarif(ad: str, k: dict) -> dict:
    """Karakter verisinden çizim tarifi (her sahnede aynı: tohum adından gelir; HASAN ile HASAN_ZENGIN aynı yüz)."""
    t = _tohum(str(ad).split("_")[0])
    kadin = str(k.get("cinsiyet", "")).lower() in ("kadin", "kadın", "female", "woman") or \
        str(k.get("sac_tip", "")) in ("topuz", "uzun", "at_kuyrugu") or bool(k.get("esarp")) or bool(k.get("duvak"))
    yas = str(k.get("yas", "")).lower()
    sac = str(k.get("sac", "") or ("siyah" if t % 3 == 0 else "kahve" if t % 3 == 1 else "kumral"))
    yasli = yas == "yasli" or sac in ("beyaz", "gri")
    return {
        "ad": ad, "kadin": kadin, "yasli": yasli, "cocuk": yas == "cocuk",
        "ten": TEN[t % len(TEN)], "goz": GOZ_REN[(t // 7) % len(GOZ_REN)],
        "sac": SAC_REN.get(sac, SAC_REN["kahve"]), "sac_tip": str(k.get("sac_tip", "")),
        "kel": yasli and not kadin and (t // 11) % 2 == 0,
        "biyik": bool(k.get("biyik")), "sakal": bool(k.get("sakal")) or (yasli and not kadin and (t // 13) % 3 == 0),
        "gozluk": str(k.get("gozluk") or ""), "govde": _rgb(k.get("govde")),
        "gomlek": _rgb(k.get("gomlek"), (240, 238, 230)), "yaka": str(k.get("yaka", "duz")),
        "kravat": _rgb(k.get("kravat"), None) if k.get("kravat") else None, "papyon": k.get("boyun") == "papyon",
        "sapka": str(k.get("sapka", "") or ""), "sapka_renk": _rgb(k.get("sapka_renk"), (60, 60, 70)),
        "tulum": _rgb(k.get("tulum_renk"), (60, 90, 150)), "kalin": k.get("kas") == "kalin",
        "esarp": bool(k.get("esarp")), "atki": bool(k.get("atki")), "duvak": bool(k.get("duvak")),
    }


KOL_POZ = {"kizgin": "yumruk", "saskin": "yanak", "korku": "yanak", "mutlu": "selam", "dusunceli": "cene",
           "konus": "avuc"}


@lru_cache(maxsize=40)
def _karakter_cache(anahtar: str, ifade: str, agiz: int, goz: int, poz: str, tarif_json: str):
    import json
    return ciz(json.loads(tarif_json), ifade, agiz, goz, poz)


def karakter(tr: dict, ifade: str = "normal", agiz: int = 0, goz: int = 1, poz: str | None = None):
    """Önbellekli karakter resmi (RGBA PIL). agiz: 0 kapalı, 1 yarı, 2 açık. goz: 1 açık, 0 kapalı."""
    import json
    poz = poz if poz is not None else KOL_POZ.get(ifade, "asagi")
    return _karakter_cache(tr["ad"], ifade, agiz, goz, poz, json.dumps(tr, sort_keys=True))


def ciz(tr: dict, ifade: str = "normal", agiz: int = 0, goz: int = 1, poz: str = "asagi"):
    tr = {a: (tuple(v) if isinstance(v, list) else v) for a, v in tr.items()}
    k = Kalem()
    cx = SW / 2
    cocuk = tr["cocuk"]
    hy, hrx, hry = (600, 175, 205) if not cocuk else (660, 180, 200)
    omuz = 360 if tr["kalin"] else 320
    if tr["kadin"]:
        omuz -= 40
    if cocuk:
        omuz -= 70
    oy = hy + hry + 45                              # omuz çizgisi
    ten, govde = tr["ten"], tr["govde"]
    kol_renk = tr["gomlek"] if tr["yaka"] in ("yelek", "tulum") else govde
    if tr["yaka"] == "doktor":
        kol_renk = (245, 245, 245)

    # ---- arkadaki saç (uzun saç) ve kapüşon
    if tr["kadin"] and tr["sac_tip"] not in ("topuz", "kisa") and not tr["esarp"]:
        k.poly(_yay(cx, hy + 60, hrx + 60, hry + 150, 180, 360, 20) + [(cx + hrx + 75, oy + 120),
               (cx - hrx - 75, oy + 120)], tr["sac"])
    if tr["yaka"] == "kapusonlu":
        k.poly(_yay(cx, oy + 10, hrx + 95, 110, 180, 360, 18), _kar(govde, 0.82))

    # ---- gövde
    gov = [(cx - omuz - 20, SH + 20), (cx - omuz - 10, oy + 120), (cx - omuz + 40, oy + 25), (cx - 120, oy - 10),
           (cx + 120, oy - 10), (cx + omuz - 40, oy + 25), (cx + omuz + 10, oy + 120), (cx + omuz + 20, SH + 20)]
    k.poly(gov, govde if tr["yaka"] not in ("yelek", "tulum") else tr["gomlek"])
    # yan gölge
    k.poly([(cx + omuz - 60, oy + 60), (cx + omuz + 6, oy + 125), (cx + omuz + 16, SH + 20), (cx + omuz - 70, SH + 20)],
           _kar(govde if tr["yaka"] not in ("yelek", "tulum") else tr["gomlek"], 0.86), kal=0)
    # boyun
    k.poly([(cx - 62, hy + hry - 60), (cx + 62, hy + hry - 60), (cx + 66, oy + 18), (cx - 66, oy + 18)], _kar(ten, 0.88))
    _kiyafet(k, tr, cx, oy, omuz)

    # ---- kulaklar, kafa
    for s in (-1, 1):
        k.elips(cx + s * (hrx + 6), hy + 20, 30, 46, ten)
        k.cizgi([(cx + s * (hrx + 4), hy + 2), (cx + s * (hrx + 14), hy + 30)], 4)
    yuz = _kafa_noktalari(cx, hy, hrx, hry, cocuk)
    k.poly(yuz, ten)
    k.poly([(cx + hrx * 0.62, hy - hry * 0.5), (cx + hrx * 0.97, hy - hry * 0.32), (cx + hrx * 0.95, hy + hry * 0.30),
            (cx + hrx * 0.68, hy + hry * 0.80), (cx + hrx * 0.40, hy + hry * 0.90), (cx + hrx * 0.72, hy + hry * 0.2)],
           _kar(ten, 0.9), kal=0)
    if tr["yasli"]:
        for i in (0, 1):
            k.cizgi([(cx - 60, hy - 120 - i * 22), (cx + 60, hy - 120 - i * 22)], 3, _kar(ten, 0.7))
    _sac_on(k, tr, cx, hy, hrx, hry)
    _yuz(k, tr, cx, hy, ifade, agiz, goz)
    _sapka(k, tr, cx, hy, hrx, hry)
    _kollar(k, tr, cx, hy, oy, omuz, poz, kol_renk)
    return k.bitir()


def _kiyafet(k, tr, cx, oy, omuz):
    g, y = tr["govde"], tr["yaka"]
    if y == "kapusonlu":
        for s in (-1, 1):
            k.cizgi([(cx + s * 45, oy + 15), (cx + s * 52, oy + 190)], 6, (235, 230, 220))
            k.elips(cx + s * 52, oy + 196, 9, 12, (235, 230, 220), kal=3)
        k.poly([(cx - 170, SH - 120), (cx + 170, SH - 120), (cx + 210, SH + 20), (cx - 210, SH + 20)], _kar(g, 0.9), 5)
    elif y in ("takim", "palto", "doktor", "asci", "polis"):
        ic = (40, 90, 150) if y == "doktor" else tr["gomlek"]
        k.poly([(cx - 105, oy - 5), (cx + 105, oy - 5), (cx, oy + 330)], ic, 5)
        if y in ("takim", "polis") and (tr["kravat"] or y == "polis") and not tr["papyon"]:
            kr = tr["kravat"] or (25, 30, 60)
            k.poly([(cx - 24, oy + 2), (cx + 24, oy + 2), (cx + 16, oy + 40), (cx - 16, oy + 40)], kr, 5)
            k.poly([(cx - 16, oy + 40), (cx + 16, oy + 40), (cx + 30, oy + 250), (cx, oy + 290), (cx - 30, oy + 250)],
                   kr, 5)
        if tr["papyon"]:
            kr = tr["kravat"] or (20, 20, 20)
            k.poly([(cx, oy + 20), (cx - 55, oy - 5), (cx - 55, oy + 50)], kr, 5)
            k.poly([(cx, oy + 20), (cx + 55, oy - 5), (cx + 55, oy + 50)], kr, 5)
            k.elips(cx, oy + 20, 14, 14, kr, 4)
        lap = (245, 245, 245) if y in ("doktor", "asci") else _kar(g, 0.8)
        derin = 380 if y == "palto" else 340
        for s in (-1, 1):
            k.poly([(cx + s * 110, oy - 12), (cx + s * 170, oy + 40), (cx + s * 120, oy + 140),
                    (cx + s * 12, oy + derin)], lap, 5)
        for i in range(3 if y != "palto" else 4):
            k.elips(cx - (28 if y == "palto" else 0), oy + 380 + i * 90, 11, 11, _kar(g, 0.6), 4)
            if y == "palto":
                k.elips(cx + 28, oy + 380 + i * 90, 11, 11, _kar(g, 0.6), 4)
        if y == "doktor":
            k.cizgi([(cx - 120, oy + 30), (cx - 150, oy + 200), (cx - 80, oy + 300)], 7, (50, 50, 55))
            k.elips(cx - 80, oy + 310, 18, 18, (170, 170, 180), 4)
        if y == "polis":
            k.poly([(cx - 200, oy + 150), (cx - 110, oy + 150), (cx - 110, oy + 190), (cx - 200, oy + 190)],
                   _kar(g, 0.85), 4)
            k.poly([(cx + 120, oy + 140), (cx + 160, oy + 125), (cx + 200, oy + 140), (cx + 190, oy + 190),
                    (cx + 160, oy + 205), (cx + 130, oy + 190)], (220, 185, 60), 4)
    elif y == "yelek":
        k.poly([(cx - omuz + 40, oy + 30), (cx - 60, oy), (cx, oy + 300), (cx + 60, oy), (cx + omuz - 40, oy + 30),
                (cx + omuz - 20, SH + 20), (cx - omuz + 20, SH + 20)], g, 6)
        k.poly([(cx - 4, oy + 300), (cx + 4, oy + 300), (cx + 4, SH + 20), (cx - 4, SH + 20)], _kar(g, 0.7), 0)
        for i in range(3):
            k.elips(cx + 22, oy + 360 + i * 85, 10, 10, _kar(g, 0.55), 4)
        if tr["papyon"] or tr["kravat"]:
            kr = tr["kravat"] or (20, 20, 20)
            k.poly([(cx, oy + 20), (cx - 50, oy - 4), (cx - 50, oy + 46)], kr, 5)
            k.poly([(cx, oy + 20), (cx + 50, oy - 4), (cx + 50, oy + 46)], kr, 5)
    elif y in ("tulum", "isci"):
        t = tr["tulum"] if y == "tulum" else (240, 140, 40)
        k.poly([(cx - 190, oy + 230), (cx + 190, oy + 230), (cx + 210, SH + 20), (cx - 210, SH + 20)], t, 6)
        for s in (-1, 1):
            k.poly([(cx + s * 150, oy + 230), (cx + s * 190, oy + 230), (cx + s * 230, oy + 10), (cx + s * 190, oy + 5)],
                   t, 5)
            k.elips(cx + s * 165, oy + 255, 13, 13, (230, 200, 90), 4)
        if y == "isci":
            for yy in (oy + 330, oy + 420):
                k.poly([(cx - 200, yy), (cx + 200, yy), (cx + 202, yy + 24), (cx - 202, yy + 24)], (235, 235, 120), 0)
    elif y == "elbise":
        k.poly(_yay(cx, oy - 10, 120, 70, 0, 180, 14), _kar(tr["ten"], 0.88), 5)
    else:                                     # düz: yuvarlak yaka
        k.poly(_yay(cx, oy - 6, 98, 56, 0, 180, 14) + [(cx - 98, oy - 6)], _kar(tr["ten"], 0.86), 5)
        k.cizgi(_yay(cx, oy - 6, 112, 70, 5, 175, 14), 12, _kar(g, 0.78))
    if tr["atki"] or (y == "palto" and _tohum(tr["ad"]) % 2):
        ak = (190, 50, 45)
        k.poly([(cx - 150, oy - 20), (cx + 150, oy - 20), (cx + 160, oy + 50), (cx - 160, oy + 50)], ak, 6)
        k.poly([(cx + 60, oy + 40), (cx + 130, oy + 40), (cx + 120, oy + 230), (cx + 60, oy + 230)], ak, 6)


def _sac_on(k, tr, cx, hy, hrx, hry):
    s = tr["sac"]
    if tr["esarp"]:
        r = (150, 40, 60)
        k.poly(_yay(cx, hy + 10, hrx + 45, hry + 50, 180, 360, 22) + [(cx + hrx + 50, hy + 150),
               (cx + hrx - 10, hy + 40), (cx, hy - hry + 50), (cx - hrx + 10, hy + 40), (cx - hrx - 50, hy + 150)],
               r, KAL)
        return
    if tr["kel"]:
        for z in (-1, 1):
            k.poly([(cx + z * (hrx + 8), hy - 80), (cx + z * (hrx - 30), hy - 110), (cx + z * (hrx - 25), hy - 10),
                    (cx + z * (hrx + 6), hy + 20)], s, 5)
        return
    if tr["sac_tip"] == "topuz":
        k.elips(cx, hy - hry - 40, 70, 60, s)
    ust = _yay(cx, hy - 20, hrx + 18, hry + 22, 192, 348, 18)
    if tr["kadin"]:
        on = [(cx + hrx + 12, hy + 40), (cx + hrx - 30, hy - 110), (cx + 40, hy - 150), (cx - 60, hy - 120),
              (cx - hrx + 20, hy - 80), (cx - hrx - 12, hy + 40)]
    else:
        on = [(cx + hrx + 10, hy - 40), (cx + hrx - 40, hy - 120), (cx + 70, hy - 132), (cx + 20, hy - 112),
              (cx - 30, hy - 134), (cx - 90, hy - 118), (cx - hrx + 30, hy - 128), (cx - hrx - 10, hy - 40)]
    k.poly(ust + on, s, KAL)
    k.cizgi([(cx - 40, hy - hry + 10), (cx + 10, hy - hry + 40)], 4, _kar(s, 0.75))


def _yuz(k, tr, cx, hy, ifade, agiz, goz):
    ten = tr["ten"]
    ey = hy - 30
    kas_r = SAC_REN["siyah"] if tr["sac"] == SAC_REN["beyaz"] and not tr["yasli"] else _kar(tr["sac"], 0.8)
    if tr["yasli"]:
        kas_r = (215, 212, 205) if tr["sac"] in (SAC_REN["beyaz"], SAC_REN["gri"]) else kas_r
    bak = {"sinsi": 14, "dusunceli": -10}.get(ifade, 0)
    for s in (-1, 1):
        x = cx + s * 72
        if goz:
            gy = 48 if ifade not in ("saskin", "korku") else 56
            k.elips(x, ey, 40, gy, (252, 250, 245), kal=5)
            k.elips(x + bak, ey + 6, 21, 23, tr["goz"], kal=0)
            k.elips(x + bak, ey + 6, 11, 12, (20, 16, 14), kal=0)
            k.elips(x + bak - 7, ey - 2, 5, 5, (255, 255, 255), kal=0)
            k.cizgi(_yay(x, ey + 2, 44, gy + 4, 200, 340, 12), 9)          # kalın üst kirpik çizgisi
            if ifade in ("sinsi", "uzgun", "ciddi", "kizgin"):       # göz kapağı
                kap = {"sinsi": 0, "uzgun": 18, "ciddi": 10, "kizgin": -10}[ifade]
                k.poly([(x - 52, ey - 60), (x + 52, ey - 60), (x + 52, ey - 14 + s * kap * 0), (x - 52, ey - 14)]
                       if ifade == "sinsi" else
                       [(x - 52, ey - 60), (x + 52, ey - 60), (x + 52, ey - 22 + (kap if s == 1 else -kap) * -s),
                        (x - 52, ey - 22 + (-kap if s == 1 else kap) * -s)], ten, 0)
                k.cizgi([(x - 44, ey - 14 if ifade == "sinsi" else ey - 22), (x + 44, ey - 14 if ifade == "sinsi"
                                                                             else ey - 22)], 5)
            if tr["kadin"]:
                for i in (-1, 0, 1):
                    k.cizgi([(x + s * (30 + i * 10), ey - 46 + abs(i) * 6), (x + s * (42 + i * 14), ey - 66)], 4)
        else:
            k.cizgi(_yay(x, ey - 4, 40, 18, 10, 170, 10), 6)
        if tr["yasli"]:
            k.cizgi(_yay(x, ey + 50, 30, 10, 20, 160, 8), 3, _kar(ten, 0.7))
        # kaş
        a = {"kizgin": 26, "uzgun": -24, "saskin": -6, "korku": -18, "sinsi": 10 if s == 1 else -12,
             "dusunceli": -10 if s == 1 else 8, "mutlu": -6, "ciddi": 14}.get(ifade, 0)
        yk = ey - 76 - (22 if ifade in ("saskin", "korku") else 0)
        ic, dis = (x - s * 40, yk + a), (x + s * 46, yk - 8)
        k.cizgi([ic, ((ic[0] + dis[0]) / 2, yk - 10), dis], 20 if not tr["kadin"] else 11, kas_r)
    if tr["gozluk"]:
        cam = (30, 30, 36) if tr["gozluk"] == "gunes" else None
        for s in (-1, 1):
            if cam:
                k.elips(cx + s * 72, ey + 2, 56, 48, cam)
                k.cizgi([(cx + s * 72 - 30, ey - 22), (cx + s * 72 - 10, ey - 30)], 5, (120, 120, 130))
            else:
                k.d.ellipse(((cx + s * 72 - 58) * S, (ey - 56) * S, (cx + s * 72 + 58) * S, (ey + 56) * S),
                            outline=CIZGI, width=7 * S)
        k.cizgi([(cx - 16, ey), (cx + 16, ey)], 7)
    # yanaklar, burun
    for s in (-1, 1):
        k.elips(cx + s * 110, hy + 70, 14, 10, (210, 110, 90), kal=0)
    k.cizgi([(cx + 4, hy - 10), (cx - 22, hy + 70), (cx + 6, hy + 92), (cx + 26, hy + 78)], 7)
    # bıyık / sakal
    my = hy + 140
    if tr["sakal"]:
        b = tr["sac"] if tr["sac"] != SAC_REN["sari"] else _kar(tr["sac"], 0.9)
        k.poly([(cx - 160, hy + 40), (cx - 120, hy + 190), (cx - 50, hy + 290 + (70 if tr["yasli"] else 0)),
                (cx, hy + 310 + (90 if tr["yasli"] else 0)), (cx + 50, hy + 290 + (70 if tr["yasli"] else 0)),
                (cx + 120, hy + 190), (cx + 160, hy + 40), (cx + 110, hy + 120), (cx - 110, hy + 120)], b, KAL)
    if tr["biyik"] or tr["sakal"]:
        b = tr["sac"]
        for s in (-1, 1):
            k.poly([(cx, my - 28), (cx + s * 40, my - 40), (cx + s * 92, my - 12), (cx + s * 78, my + 6),
                    (cx + s * 30, my - 8)], b, 5)
        my += 12
    # ağız
    if agiz or ifade in ("saskin", "korku"):
        a = max(agiz, 1 if ifade in ("saskin", "korku") else 0)
        ry = 16 if a == 1 else 30
        rx = 40 if ifade not in ("saskin", "korku") else 26
        if ifade == "mutlu":
            k.poly(_yay(cx, my - 4, rx + 10, ry + 12, 0, 180, 14), (110, 30, 35), 6)
            k.poly(_yay(cx, my - 4, rx + 2, 9, 0, 180, 8), (255, 255, 255), 0)
        else:
            k.elips(cx, my + 4, rx, ry, (110, 30, 35), 6)
            k.elips(cx, my + 4 + ry * 0.5, rx * 0.55, ry * 0.35, (220, 100, 100), 0)
            k.poly([(cx - rx * 0.7, my + 4 - ry * 0.75), (cx + rx * 0.7, my + 4 - ry * 0.75),
                    (cx + rx * 0.6, my + 4 - ry * 0.35), (cx - rx * 0.6, my + 4 - ry * 0.35)], (255, 255, 255), 0)
    elif ifade == "mutlu":
        k.cizgi(_yay(cx, my - 12, 44, 22, 15, 165, 12), 7)
    elif ifade in ("uzgun", "korku"):
        k.cizgi(_yay(cx, my + 16, 36, 16, 195, 345, 12), 7)
    elif ifade == "kizgin":
        k.poly([(cx - 42, my - 6), (cx + 42, my - 6), (cx + 38, my + 16), (cx - 38, my + 16)], (255, 255, 255), 6)
        k.cizgi([(cx - 38, my + 5), (cx + 38, my + 5)], 3)
    elif ifade == "sinsi":
        k.cizgi([(cx - 34, my), (cx + 10, my + 2), (cx + 40, my - 14)], 7)
    else:
        k.cizgi(_yay(cx, my - 6, 30, 10, 20, 160, 10), 7)
    if tr["kadin"] and not agiz and ifade not in ("saskin", "korku"):
        k.cizgi(_yay(cx, my - 6, 26, 8, 20, 160, 10), 5, (180, 60, 70))


def _sapka(k, tr, cx, hy, hrx, hry):
    s, r = tr["sapka"], tr["sapka_renk"]
    ust = hy - hry
    if s in ("", "yok") and not tr["duvak"]:
        return
    if tr["duvak"]:
        k.poly([(cx - 150, ust + 10), (cx + 150, ust + 10), (cx + 260, hy + 300), (cx - 260, hy + 300)],
               (250, 250, 250, 170), 3)
    if s in ("kep", "polis", "pilot"):
        k.poly(_yay(cx, ust + 50, hrx + 14, 95, 180, 360, 16), r)
        k.poly([(cx - hrx - 20, ust + 50), (cx + hrx + 20, ust + 50), (cx + hrx + 60, ust + 80), (cx - hrx - 10, ust + 80)],
               _kar(r, 0.7), 6)
        if s != "kep":
            k.elips(cx, ust - 5, 20, 22, (225, 190, 70), 5)
    elif s in ("bere",):
        k.poly(_yay(cx, ust + 60, hrx + 22, 130, 180, 360, 16), r)
        k.poly([(cx - hrx - 24, ust + 40), (cx + hrx + 24, ust + 40), (cx + hrx + 24, ust + 90), (cx - hrx - 24, ust + 90)],
               _kar(r, 0.8), 6)
    elif s in ("kask", "baret"):
        k.poly(_yay(cx, ust + 70, hrx + 26, 140, 180, 360, 16), r)
        k.poly([(cx - hrx - 50, ust + 60), (cx + hrx + 50, ust + 60), (cx + hrx + 50, ust + 85), (cx - hrx - 50, ust + 85)],
               _kar(r, 0.8), 6)
    elif s == "asci":
        k.poly([(cx - 130, ust + 60), (cx + 130, ust + 60), (cx + 140, ust - 40), (cx - 140, ust - 40)], (250, 250, 250))
        for z in (-90, 0, 90):
            k.elips(cx + z, ust - 60, 70, 60, (250, 250, 250))
    elif s == "hasir":
        k.elips(cx, ust + 55, hrx + 120, 40, (220, 185, 105))
        k.poly(_yay(cx, ust + 50, hrx - 10, 110, 180, 360, 14), (225, 190, 110))
        k.poly([(cx - hrx + 10, ust + 20), (cx + hrx - 10, ust + 20), (cx + hrx - 10, ust + 45), (cx - hrx + 10, ust + 45)],
               (160, 50, 40), 4)


def _el(k, x, y, ten, acik=True, sol=False, buyuk=1.0):
    z = buyuk
    if acik:
        for i, (dx, dy, uz) in enumerate([(-36, -10, 70), (-12, -20, 82), (12, -20, 82), (36, -12, 70)]):
            k.poly([(x + (dx - 11) * z, y + dy * z), (x + (dx + 11) * z, y + dy * z), (x + (dx + 11) * z, y + (dy - uz) * z),
                    (x + dx * z, y + (dy - uz - 12) * z), (x + (dx - 11) * z, y + (dy - uz) * z)], ten, 5)
        t = -1 if not sol else 1
        k.poly([(x + t * 40 * z, y + 30 * z), (x + t * 86 * z, y - 10 * z), (x + t * 98 * z, y + 4 * z),
                (x + t * 60 * z, y + 50 * z)], ten, 5)
        k.poly([(x - 52 * z, y - 30 * z), (x + 52 * z, y - 30 * z), (x + 48 * z, y + 50 * z), (x, y + 64 * z),
                (x - 48 * z, y + 50 * z)], ten, 5)
        k.poly([(x - 44 * z, y - 26 * z), (x + 44 * z, y - 26 * z), (x + 40 * z, y + 44 * z), (x, y + 58 * z),
                (x - 40 * z, y + 44 * z)], ten, 0)
    else:
        k.poly([(x - 55 * z, y - 50 * z), (x + 55 * z, y - 50 * z), (x + 60 * z, y + 40 * z), (x - 60 * z, y + 40 * z)], ten, 6)
        for i in (-1, 0, 1):
            k.cizgi([(x + i * 28 * z, y - 50 * z), (x + i * 28 * z, y - 18 * z)], 4)
        k.poly([(x - 60 * z, y - 10 * z), (x - 10 * z, y - 18 * z), (x - 6 * z, y + 4 * z), (x - 58 * z, y + 12 * z)],
               ten, 4)


def _kollar(k, tr, cx, hy, oy, omuz, poz, renk):
    ten = tr["ten"]
    sol = (cx - omuz + 10, oy + 90)
    sag = (cx + omuz - 10, oy + 90)
    kal = 120 if tr["kalin"] else 100
    yan = lambda o, s: [o, (o[0] + s * 50, o[1] + 220), (o[0] + s * 60, SH + 40)]   # noqa: E731
    if poz == "asagi":
        k.kol(yan(sol, -1), renk, kal)
        k.kol(yan(sag, 1), renk, kal)
    elif poz == "yumruk":
        k.kol(yan(sol, -1), renk, kal)
        dirsek = (sag[0] + 130, oy + 330)
        el = (sag[0] + 40, hy + 40)
        k.kol([sag, dirsek, (el[0] + 10, el[1] + 80)], renk, kal)
        _el(k, el[0], el[1], ten, acik=False)
    elif poz in ("selam", "avuc"):
        k.kol(yan(sol, -1), renk, kal)
        dirsek = (sag[0] + 150, oy + 300)
        el = (sag[0] + (130 if poz == "selam" else 60), hy + (20 if poz == "selam" else 230))
        k.kol([sag, dirsek, (el[0], el[1] + 70)], renk, kal)
        _el(k, el[0], el[1], ten, acik=True)
    elif poz == "cene":
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 60, hy + 250)
        k.kol([sag, (cx + 200, oy + 360), (el[0] + 30, el[1] + 70)], renk, kal)
        _el(k, el[0], el[1], ten, acik=False)
    elif poz == "yanak":
        for s, o in ((-1, sol), (1, sag)):
            el = (cx + s * 255, hy + 60)
            k.kol([o, (o[0] + s * 110, oy + 320), (el[0] + s * 10, el[1] + 80)], renk, kal)
            _el(k, el[0], el[1], ten, acik=True, sol=(s == -1))
    else:
        k.kol(yan(sol, -1), renk, kal)
        k.kol(yan(sag, 1), renk, kal)


# ---------------------------------------------------------------- arka planlar
def _bulanik_sahne(yer: str, tohum: int = 0):
    """Boyalı, hafif bulanık sahne arkası (1080x1920 RGB PIL). Örnek videodaki gibi karakter öne çıksın diye bulanık."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = 1080, 1920
    rng = np.random.default_rng(_tohum(yer) + tohum)
    im = Image.new("RGB", (W, H), (200, 180, 150))
    d = ImageDraw.Draw(im)
    yer = str(yer or "")

    def dikey_renk(ust, alt):
        for y in range(H):
            t = y / H
            d.line([(0, y), (W, y)], fill=tuple(int(ust[i] * (1 - t) + alt[i] * t) for i in range(3)))

    if yer in ("sokak", "park", "plaj", "koy", "cati", "orman", "kampus", "mezarlik", "bahce"):
        gece = rng.random() < 0.0
        dikey_renk((120, 170, 205) if not gece else (40, 40, 80), (235, 215, 180))
        if yer in ("sokak", "cati", "kampus"):
            x = -40
            while x < W:
                w = int(rng.integers(150, 260))
                h = int(rng.integers(700, 1200))
                renk = [(214, 120, 90), (230, 190, 120), (150, 170, 150), (200, 150, 130), (180, 190, 210),
                        (225, 210, 180)][int(rng.integers(0, 6))]
                d.rectangle((x, H - h, x + w, H), fill=renk, outline=CIZGI, width=6)
                d.polygon([(x - 10, H - h), (x + w + 10, H - h), (x + w // 2, H - h - 70)], fill=(160, 70, 55),
                          outline=CIZGI)
                for wy in range(H - h + 60, H - 200, 150):
                    for wx in range(x + 30, x + w - 60, 80):
                        d.rectangle((wx, wy, wx + 46, wy + 74), fill=(250, 230, 160) if rng.random() < .3
                                    else (90, 110, 140), outline=CIZGI, width=4)
                x += w + int(rng.integers(0, 20))
        else:
            for i in range(9):
                tx = int(rng.integers(0, W))
                ty = int(rng.integers(500, 1100))
                d.rectangle((tx - 18, ty, tx + 18, H), fill=(110, 75, 50))
                d.ellipse((tx - 170, ty - 200, tx + 170, ty + 120), fill=(90 + int(rng.integers(0, 50)), 140, 70),
                          outline=CIZGI, width=6)
            d.rectangle((0, 1500, W, H), fill=(120, 165, 80))
    else:
        duvar = {"ofis": (170, 185, 195), "hastane": (190, 220, 205), "kafe": (170, 95, 70), "mutfak": (230, 215, 175),
                 "okul": (215, 200, 160), "dukkan": (210, 180, 140), "market": (220, 220, 205),
                 "banka": (200, 195, 180), "cezaevi": (150, 150, 145), "saray": (200, 150, 90)}.get(yer, (205, 160, 120))
        dikey_renk(_ac(duvar, 0.15), _kar(duvar, 0.8))
        if yer == "kafe":
            for y in range(0, H, 60):
                for x in range((y // 60) % 2 * 60, W, 120):
                    d.rectangle((x, y, x + 116, y + 56), outline=_kar(duvar, 0.7), width=4)
        if yer in ("ev", "salon", "yatak_odasi", "ofis", "hastane", "otel", "") or yer not in (
                "kafe", "mutfak", "okul", "cezaevi"):
            wx = 640 if rng.random() < .5 else 90
            d.rectangle((wx, 220, wx + 360, 900), fill=(170, 210, 230), outline=CIZGI, width=10)
            d.line([(wx + 180, 220), (wx + 180, 900)], fill=CIZGI, width=8)
            d.line([(wx, 560), (wx + 360, 560)], fill=CIZGI, width=8)
            d.rectangle((wx - 40, 180, wx + 60, 980), fill=(170, 60, 60) if yer != "ofis" else (230, 230, 235),
                        outline=CIZGI, width=6)
            d.rectangle((wx + 300, 180, wx + 400, 980), fill=(170, 60, 60) if yer != "ofis" else (230, 230, 235),
                        outline=CIZGI, width=6)
            px = 120 if wx > 500 else 700
            d.rectangle((px, 330, px + 260, 560), fill=(225, 200, 140), outline=CIZGI, width=8)
            d.ellipse((px + 70, 380, px + 190, 500), fill=(120, 160, 120), outline=CIZGI, width=5)
        if yer == "okul":
            d.rectangle((80, 250, 1000, 800), fill=(50, 90, 70), outline=CIZGI, width=12)
        if yer == "mutfak":
            for y in range(900, H, 90):
                for x in range(0, W, 90):
                    d.rectangle((x, y, x + 88, y + 88), fill=(240, 240, 235), outline=(180, 190, 200), width=3)
            d.rectangle((60, 200, 1020, 640), fill=(160, 110, 70), outline=CIZGI, width=8)
        if yer == "cezaevi":
            for x in range(60, W, 140):
                d.rectangle((x, 0, x + 26, H), fill=(80, 80, 85), outline=CIZGI, width=4)
        d.rectangle((0, 1450, W, H), fill=_kar(duvar, 0.55))
    im = im.filter(ImageFilter.GaussianBlur(9))
    a = np.asarray(im).astype(np.float32)
    doku = np.random.default_rng(3).normal(0, 7, (H // 4, W // 4)).astype(np.float32)
    import cv2
    doku = cv2.resize(cv2.GaussianBlur(doku, (0, 0), 1.2), (W, H))[..., None]
    return np.clip(a + doku, 0, 255).astype(np.uint8)[:, :, ::-1]      # BGR


@lru_cache(maxsize=32)
def arka_plan(yer: str, tohum: int = 0):
    return _bulanik_sahne(yer, tohum)


# ---------------------------------------------------------------- kare kurma
def yapistir(img, kar, x_merkez: float, alt: float, olcek: float, bob: float = 0.0, aci: float = 0.0):
    """RGBA karakteri (PIL) BGR kareye koy: x_merkez piksel, alt = karakter kağıdının altının ekrandaki y'si."""
    import cv2
    a = np.asarray(kar)
    w = int(a.shape[1] * olcek)
    h = int(a.shape[0] * olcek)
    a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA if olcek < 1 else cv2.INTER_LINEAR)
    if aci:
        m = cv2.getRotationMatrix2D((w / 2, h), aci, 1.0)
        a = cv2.warpAffine(a, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    x0 = int(x_merkez - w / 2)
    y0 = int(alt - h + bob)
    H, W = img.shape[:2]
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return img
    p = a[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    al = p[..., 3:4].astype(np.float32) / 255
    img[dy0:dy1, dx0:dx1] = (img[dy0:dy1, dx0:dx1] * (1 - al) + p[..., 2::-1].astype(np.float32) * al).astype(np.uint8)
    return img


def kare(yer: str, kisiler: list[dict], tt: float, yakin: bool, konusan: str | None = None, agiz: int = 0,
         tohum: int = 0):
    """Bir video karesi (BGR, 1080x1920). kisiler: [{"tr": tarif, "ifade": .., "x": -1..1}]."""
    import cv2
    W, H = 1080, 1920
    bg = arka_plan(yer, tohum).copy()
    z = 1.04 + 0.02 * math.sin(tt * 0.3)
    bg = cv2.resize(bg, None, fx=z, fy=z)[int(H * (z - 1) / 2):][:H, int(W * (z - 1) / 2):][:, :W]
    bg = np.ascontiguousarray(bg)
    if bg.shape[:2] != (H, W):
        bg = cv2.resize(bg, (W, H))
    if yakin:
        ana = next((p for p in kisiler if p["tr"]["ad"] == konusan), kisiler[0] if kisiler else None)
        sec = [(ana, W / 2, 1.1)] if ana else []
    else:
        n = len(kisiler)
        olc = {1: 0.95, 2: 0.84}.get(n, 0.78)
        xs = [W / 2] if n == 1 else [W / 2 + (i - (n - 1) / 2) * (W / max(n, 1)) * 0.95 for i in range(n)]
        sira = sorted(range(n), key=lambda i: float(kisiler[i].get("x", 0) or 0))
        sec = [(kisiler[j], xs[i], olc) for i, j in enumerate(sira)]
        sec.sort(key=lambda s: 0 if s[0]["tr"]["ad"] == konusan else -1)          # konuşan önde
    for p, x, olc in sec:
        hedef_y = 690 if yakin else (800 if olc >= 0.9 else 880)     # kafanın ekrandaki yüksekliği
        t = p["tr"]
        faz = _tohum(t["ad"]) % 100 / 15
        kirp = (tt + faz) % 3.7 < 0.13
        ag = agiz if t["ad"] == konusan else 0
        poz = None
        if t["ad"] == konusan and p.get("ifade", "normal") in ("normal", "ciddi", "sinsi", "uzgun"):
            poz = "avuc" if int((tt + faz) / 2.2) % 2 == 0 else "asagi"
        kar = karakter(t, p.get("ifade", "normal"), ag, 0 if kirp else 1, poz)
        bob = math.sin((tt + faz) * 2.4) * 6 * olc
        aci = math.sin((tt + faz) * 1.3) * 0.8
        kafa_y = 660 if t["cocuk"] else 600
        yapistir(bg, kar, x, hedef_y + (SH - kafa_y) * olc, olc, bob, aci)
    return bg


def ornek_kareler(klasor: Path, dil: str = "tr") -> list[Path]:
    """3 örnek kare (gerçek bir dizinin karakterleriyle). İnternet gerekmez."""
    import cv2
    from . import cizgi
    from . import hikaye as hk
    Path(klasor).mkdir(parents=True, exist_ok=True)
    hid = "son_yuz_lira"
    h = hk.hikaye_oku(hid)
    kar = h["karakterler"]
    ad = list(kar)
    a = tarif(ad[0], kar[ad[0]])
    b = tarif(ad[1], kar[ad[1]])
    ornek = [("sokak", [{"tr": a, "ifade": "saskin"}], True, a["ad"], 2, "Cüzdanında son 100 lira kalmıştı."),
             ("ev", [{"tr": a, "ifade": "normal", "x": -1}, {"tr": b, "ifade": "mutlu", "x": 1}], False, b["ad"], 1,
              '"Bunda da bir hayır var."'),
             ("ofis", [{"tr": b, "ifade": "kizgin"}], True, b["ad"], 2, '"Hemen odama gel!"')]
    out = []
    for i, (yer, kis, yakin, kon, ag, yazi) in enumerate(ornek):
        img = kare(yer, kis, 1.0 + i, yakin, kon, ag, i)
        img = cizgi.eskit(img)
        hk._pil_yaz(img, [(yazi, (255, 255, 255))], int(1920 * 0.64), 92, 10)
        p = Path(klasor) / f"kare_{i}.jpg"
        cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        out.append(p)
    return out


# ---------------------------------------------------------------- tam bölüm videosu
def _cekimler(b: dict, sahne_bas: list[float], kar_ids: set) -> list[dict]:
    """Her sahneyi 1.4 sn'den kısa olmayan çekimlere böl, geniş/yakın sırayla (örnek videodaki hızlı kesmeler)."""
    out = []
    for i, s in enumerate(b["sahneler"]):
        s0, s1 = sahne_bas[i], sahne_bas[i + 1]
        kisiler = [x for x in s.get("kisiler") or [] if x.get("id") in kar_ids]
        parca = max(1, min(3, int((s1 - s0) / 1.4)))
        yakin0 = s.get("kamera") == "yakin"
        for j in range(parca):
            out.append({"bas": s0 + (s1 - s0) * j / parca, "son": s0 + (s1 - s0) * (j + 1) / parca, "sahne": i,
                        "yakin": yakin0 if j % 2 == 0 else not yakin0, "kisiler": kisiler})
    return out


def bolum_video(hid: str, bolum, cikti: Path, dil: str = "tr", kanca: bool = True) -> dict:
    """Bölüm videosu, kodla çizilen 2D çizgi film karakterleriyle (internet ve Blender gerekmez)."""
    import re
    import subprocess
    import tempfile

    import cv2

    from . import cizgi
    from . import hikaye as hk
    from .hikaye_kafa import KART_SORU, karakter_sesi
    from .kayit import _PENCERESIZ, arac
    hk.SES_DIL[0] = dil
    h = hk.hikaye_oku(hid)
    b = dict(h["bolumler"][str(bolum)])
    trf = {ad: tarif(ad, k) for ad, k in (h.get("karakterler") or {}).items()}
    if not trf:
        raise RuntimeError("dizide karakter yok")
    tohum0 = sum(map(ord, hid)) * 1000 + sum(map(ord, str(bolum))) * 37
    ses_adi = hk.SES.get(dil, hk.SES["tr"])
    SR, W, H, FPS = hk.SR, hk.W, hk.H, hk.FPS
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        parcalar, t = [], 0.2
        for i, s in enumerate(b["sahneler"]):
            kim = s.get("konusan") if s.get("replik") else None
            ayar = karakter_sesi(h, kim) if kim else None
            x, kel = hk.seslendir(hk._m(s, "metin", dil), ((ayar or {}).get(dil) or ses_adi), td, f"a{i}",
                                  s.get("duygu", "normal"), ayar)
            parcalar.append((t, x, kel, kim))
            t += len(x) / SR + 0.25
        kart_bas = t + 0.15
        b = {**b, **{k: hk._m(b, k, dil) for k in ("soru", "a", "b") if b.get(k)}}
        b.setdefault("a", "")
        b.setdefault("b", "")
        kart_ses, _ = hk.seslendir(f"{b.get('soru', '')} {KART_SORU.get(dil, KART_SORU['en'])}", ses_adi, td,
                                   "kart", "merak")
        sure = kart_bas + len(kart_ses) / SR + 1.2
        n = int(sure * SR)
        ana = np.zeros(n, np.float32)
        konusan_ses = np.zeros(n, np.float32)            # ağız hareketi için sadece karakter replikleri
        for bas, x, _k, kim in parcalar:
            s0 = int(bas * SR)
            ana[s0:s0 + len(x)] += x[: n - s0]
            if kim:
                konusan_ses[s0:s0 + len(x)] += x[: n - s0]
        s0 = int(kart_bas * SR)
        ana[s0:s0 + len(kart_ses)] += kart_ses[: n - s0]
        muzik = hk._muzik(sure, tohum0 % 1_000_000)
        konusma = np.convolve(np.abs(ana) > 0.02, np.ones(SR // 5) / (SR // 5), "same")
        muzik *= 1 - 0.5 * np.clip(konusma * 3, 0, 1)
        sahne_bas = [p[0] for p in parcalar] + [kart_bas]
        for bas in sahne_bas[1:]:
            v = hk._vus(int(0.3 * SR))
            s0 = max(0, int((bas - 0.15) * SR))
            ana[s0:s0 + len(v)] += v[: n - s0] * 0.8
        mono = ana + muzik * 0.75
        mono /= max(1.0, float(np.abs(mono).max()) / 0.95)
        (td / "ses.raw").write_bytes(np.stack([mono, mono], 1).astype(np.float32).tobytes())
        # karede ağız açıklığı (ses yüksekliğinden)
        adim = SR // FPS
        nk = int(sure * FPS)
        guc = np.array([float(np.sqrt(np.mean(konusan_ses[i * adim:(i + 1) * adim] ** 2) + 1e-12)) for i in range(nk)])
        tepe = float(np.percentile(guc[guc > 1e-4], 90)) if (guc > 1e-4).any() else 1.0
        agizlar = np.where(guc > tepe * 0.55, 2, np.where(guc > tepe * 0.18, 1, 0))
        cek = _cekimler(b, sahne_bas, set(trf))
        gruplar = []
        for bas, _x, kel, _k in parcalar:
            for g in hk._satirlara_bol(kel, 4):
                gruplar.append((bas + kel[g[0]][0], bas + kel[g[-1]][1], " ".join(kel[j][2] for j in g)))
        cikti = Path(cikti)
        cikti.parent.mkdir(parents=True, exist_ok=True)
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(td / "ses.raw"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(cikti.resolve())],
            stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
        golge = hk._alt_golge()
        ilk = next(iter(trf))
        try:
            for f in range(nk):
                tt = f / FPS
                kart = tt >= kart_bas
                c = cek[-1] if kart else next((c for c in cek if c["bas"] <= tt < c["son"]), cek[-1])
                s = b["sahneler"][c["sahne"]]
                kim = s.get("konusan") if s.get("replik") else None
                kis = [{"tr": trf[x["id"]], "ifade": x.get("ifade", "normal"), "x": x.get("x", 0)} for x in c["kisiler"]]
                if not kis:
                    kis = [{"tr": trf[kim if kim in trf else ilk], "ifade": "normal", "x": 0}]
                img = kare(str(s.get("yer", "")), kis, tt, c["yakin"], kim, int(agizlar[f]) if not kart else 0,
                           c["sahne"] + tohum0 % 7)
                dt = tt - c["bas"]
                if dt < 0.1 and c is not cek[0] and not kart:      # kesmede kısa vuruş
                    m = cv2.getRotationMatrix2D((W / 2, H / 2), 0, 1 + 0.04 * (1 - dt / 0.1))
                    img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                img = cizgi.eskit(img)
                img = (img.astype(np.float32) * golge).astype(np.uint8)
                if not kart:
                    g = next((g for g in gruplar if g[0] - 0.05 <= tt <= g[1] + 0.3), None)
                    if g:
                        hk._pil_yaz(img, [(g[2], (255, 255, 255))], int(H * 0.64), 92, 10)
                else:
                    img = hk.soru_karti(img, tt, kart_bas, b, dil)
                ff.stdin.write(img.tobytes())
        finally:
            ff.stdin.close()
            ff.wait()
    if not cikti.exists():
        raise RuntimeError("çizgi film videosu yazılamadı")
    return {"yol": cikti, "sure": round(sure, 1), "baslik": h["dizi"].get(dil, h["dizi"]["tr"]),
            "bolum": int(re.match(r"\d+", str(bolum)).group()), "soru": b.get("soru", ""), "a": b.get("a", ""),
            "b": b.get("b", ""), "tarz": "cizgi",
            "ozet": " ".join(str(s.get("metin_en" if dil != "tr" else "metin") or s.get("metin") or "")
                             for s in b["sahneler"])[:500]}
