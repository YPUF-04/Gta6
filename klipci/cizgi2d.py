"""Hikaye için 2D çizgi film karakterleri, tamamen kodla çizilir (internet yok, Blender yok, ücretsiz).
Örnek videodaki gibi: koyu kahve kalın çizgi, düz renk, köşeli yüz, büyük gözler, kanca burun, göğüsten yukarı,
arkada bulanık boyalı sahne, film greni. Karakter her sahnede birebir aynı kalır; ağız sesle açılıp kapanır,
gözler kırpar, eller ifadeye göre hareket eder."""
from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

S = 2                      # çizim inceliği: 2 kat büyük çizilip küçültülür (yumuşak kenar)
SW, SH = 1000, 2000        # karakter kağıdı (son boyut)
CIZGI = (52, 32, 26)       # koyu kahve çizgi
KAL = 9                    # çizgi kalınlığı (son boyut)
TEN = [(236, 190, 150), (222, 168, 125), (198, 140, 100), (168, 112, 78), (245, 205, 170)]
GOZ_REN = [(92, 60, 36), (70, 110, 70), (60, 95, 140), (110, 90, 50)]
SAC_REN = {"siyah": (40, 32, 30), "kahve": (100, 62, 36), "sari": (226, 186, 92), "beyaz": (238, 236, 228),
           "kizil": (170, 72, 40), "gri": (150, 148, 144), "kumral": (140, 98, 60)}


def _kayan_ort(x, k: int):
    from .hikaye import kayan_ort
    return kayan_ort(x, k)


def _kar(r, oran=0.78):
    return tuple(int(c * oran) for c in r)


def _ac(r, oran=0.25):
    return tuple(int(c + (255 - c) * oran) for c in r)


_RENK_AD = {"kirmizi": (200, 50, 45), "red": (200, 50, 45), "bordo": (120, 30, 40), "maroon": (120, 30, 40),
            "mavi": (50, 100, 190), "blue": (50, 100, 190), "lacivert": (30, 40, 90), "navy": (30, 40, 90),
            "acik_mavi": (120, 170, 220), "turkuaz": (40, 170, 170), "teal": (40, 140, 140), "yesil": (60, 140, 70),
            "green": (60, 140, 70), "haki": (120, 120, 70), "sari": (230, 190, 50), "yellow": (230, 190, 50),
            "turuncu": (230, 130, 40), "orange": (230, 130, 40), "mor": (120, 70, 150), "purple": (120, 70, 150),
            "pembe": (230, 130, 170), "pink": (230, 130, 170), "kahverengi": (120, 80, 50), "kahve": (120, 80, 50),
            "brown": (120, 80, 50), "bej": (215, 195, 160), "beige": (215, 195, 160), "krem": (240, 230, 205),
            "beyaz": (240, 238, 232), "white": (240, 238, 232), "siyah": (40, 40, 45), "black": (40, 40, 45),
            "gri": (130, 130, 135), "gray": (130, 130, 135), "grey": (130, 130, 135), "fume": (80, 80, 88),
            "altin": (210, 170, 60), "gold": (210, 170, 60), "gumus": (190, 190, 195), "silver": (190, 190, 195)}


def _rgb(v, vars_=(120, 120, 125)):
    try:
        r, g, b = (int(x) for x in v)
        return (r, g, b)
    except (TypeError, ValueError):
        pass
    if isinstance(v, str):                          # yazar renk adı ya da #rrggbb yazmış olabilir
        t_ = v.strip().lower()
        if re.fullmatch(r"#?[0-9a-f]{6}", t_):
            t_ = t_.lstrip("#")
            return tuple(int(t_[i:i + 2], 16) for i in (0, 2, 4))
        t_ = t_.translate(str.maketrans("çğıöşüâî -", "cgiosuai__"))
        if t_ in _RENK_AD:
            return _RENK_AD[t_]
        for k_ in sorted(_RENK_AD, key=len, reverse=True):     # "koyu_mavi", "acik_yesil_ceket"
            if k_ in t_:
                return _RENK_AD[k_]
    return vars_


def _canli(r):
    """Renkleri biraz daha sıcak ve doygun yap (örnek videodaki koyu sıcak renkler)."""
    import colorsys
    h, l, sat = colorsys.rgb_to_hls(*(c / 255 for c in r))
    if sat > 0.05:
        sat = min(1.0, sat * 1.25 + 0.05)
    l = min(0.88, max(0.16, l))
    rr, gg, bb = colorsys.hls_to_rgb(h, l, sat)
    return (int(min(255, rr * 255 * 1.03)), int(gg * 255), int(bb * 255 * 0.95))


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

    def poly(self, pts, fill, kal=KAL, yumusak=True):
        if yumusak and len(pts) >= 3:
            pts = _chaikin(pts, 2)
        pts = _titret(pts)
        p = self._p(pts)
        if kal:
            self.d.polygon(p, fill=CIZGI)
            self.d.line(p + [p[0]], fill=CIZGI, width=int(kal * S * 2), joint="curve")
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

    def kol(self, pts, renk, kal=110, kolluk=None):
        """Tek parça, kıvrımlı, uca doğru hafif incelen kol (dirsekte kopmaz): kalın yuvarlak uçlu çizgilerle."""
        pts = _chaikin_acik(pts, 3)
        n = len(pts)
        gen = [kal * (1.06 - 0.22 * i / max(1, n - 1)) for i in range(n)]
        for ek, renk_ in ((KAL * 2, CIZGI), (0, renk)):
            for i in range(n - 1):
                (x0, y0), (x1, y1) = pts[i], pts[i + 1]
                w = (gen[i] + gen[i + 1]) / 2 + ek
                self.d.line([(x0 * S, y0 * S), (x1 * S, y1 * S)], fill=renk_, width=int(w * S))
                r = gen[i] / 2 + ek / 2
                self.d.ellipse(((x0 - r) * S, (y0 - r) * S, (x0 + r) * S, (y0 + r) * S), fill=renk_)
            r = gen[-1] / 2 + ek / 2
            x1, y1 = pts[-1]
            self.d.ellipse(((x1 - r) * S, (y1 - r) * S, (x1 + r) * S, (y1 + r) * S), fill=renk_)
        if kolluk:
            (xa, ya), (xb, yb) = pts[-1], pts[-3]
            L = math.hypot(xa - xb, ya - yb) or 1
            ux, uy = (xa - xb) / L, (ya - yb) / L
            w = kal * 0.82 / 2
            c = (xa - ux * 34, ya - uy * 34)
            self.poly([(c[0] - uy * w - ux * 16, c[1] + ux * w - uy * 16), (c[0] + uy * w - ux * 16, c[1] - ux * w - uy * 16),
                       (c[0] + uy * w + ux * 16, c[1] - ux * w + uy * 16), (c[0] - uy * w + ux * 16, c[1] + ux * w + uy * 16)],
                      kolluk, 6)

    def bitir(self):
        import cv2
        from PIL import Image
        # alan ortalamasıyla küçültme: LANCZOS'tan ~9 kat hızlı, sonuç gözle aynı (ortalama fark < 0.2/255)
        a = cv2.resize(np.asarray(self.im), (self.im.width // S, self.im.height // S),
                       interpolation=cv2.INTER_AREA).astype(np.float32)
        a[..., :3] *= _doku(a.shape[0], a.shape[1])             # suluboya/kağıt dokusu ve yukarıdan ışık
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


def _chaikin(pts, n=2):
    """Köşeleri yumuşat (kıvrımlı, elle çizilmiş gibi şekiller)."""
    for _ in range(n):
        q = []
        for i in range(len(pts)):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
            q += [(x0 * .75 + x1 * .25, y0 * .75 + y1 * .25), (x0 * .25 + x1 * .75, y0 * .25 + y1 * .75)]
        pts = q
    return pts


def _chaikin_acik(pts, n=2):
    for _ in range(n):
        q = [pts[0]]
        for i in range(len(pts) - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            q += [(x0 * .75 + x1 * .25, y0 * .75 + y1 * .25), (x0 * .25 + x1 * .75, y0 * .25 + y1 * .75)]
        pts = q + [pts[-1]]
    return pts


def _titret(pts, guc=1.6):
    """Çizgiyi hafif düzensiz yap (elle çizilmiş his), her seferinde aynı (noktalardan tohum)."""
    t = int(abs(pts[0][0] * 31 + pts[0][1] * 17)) % 100000
    r = np.random.default_rng(t)
    d = r.normal(0, guc, (len(pts), 2))
    d = (d + np.roll(d, 1, 0) + np.roll(d, -1, 0)) / 3
    return [(x + a, y + b) for (x, y), (a, b) in zip(pts, d)]


@lru_cache(maxsize=4)
def _doku(h, w):
    import cv2
    r = np.random.default_rng(11)
    kaba = cv2.resize(r.normal(0, 1, (h // 40 + 2, w // 40 + 2)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    ince = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 0.8)
    isik = np.linspace(1.05, 0.93, h, dtype=np.float32)[:, None]
    return (isik * (1 + 0.025 * kaba + 0.008 * ince))[..., None]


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


_RENK_KEL = [("navy", (30, 40, 90)), ("lacivert", (30, 40, 90)), ("light blue", (150, 190, 225)),
             ("açık mavi", (150, 190, 225)), ("blue", (50, 90, 170)), ("mavi", (50, 90, 170)), ("red", (190, 45, 45)),
             ("kırmızı", (190, 45, 45)), ("green", (60, 120, 70)), ("yeşil", (60, 120, 70)), ("grey", (120, 120, 125)),
             ("gray", (120, 120, 125)), ("gri", (120, 120, 125)), ("black", (35, 35, 40)), ("siyah", (35, 35, 40)),
             ("brown", (120, 80, 50)), ("kahverengi", (120, 80, 50)), ("white", (235, 235, 230)), ("beyaz", (235, 235, 230)),
             ("yellow", (230, 190, 50)), ("sarı", (230, 190, 50)), ("pink", (225, 140, 170)), ("pembe", (225, 140, 170)),
             ("purple", (120, 70, 150)), ("mor", (120, 70, 150)), ("orange", (235, 130, 40)), ("turuncu", (235, 130, 40))]


def _metinden_karakter(m: str) -> dict:
    """Eski (Blender dönemi) hikâyelerde karakter düz yazı tarifti: anahtar kelimelerden çizim alanları çıkarılır."""
    t = " " + str(m).lower().replace("İ", "i") + " "
    k: dict = {}
    if any(w in t for w in (" woman", " girl", " lady", " mother", " grandmother", " kadın", " kız", " anne", " teyze")):
        k["cinsiyet"] = "kadin"
    import re
    yas_ = re.search(r"(\d{1,2})[ -]years?[ -]old|(\d{1,2}) yaşında", t)
    n_ = int(yas_.group(1) or yas_.group(2)) if yas_ else None
    if n_ is not None:
        k["yas"] = "cocuk" if n_ < 13 else "yasli" if n_ >= 60 else "genc"
    elif any(w in t for w in (" old man", " old woman", " old lady", " elderly", " grand", " yaşlı", " dede", " nine",
                                " 60s", " 70s", " 80s")):
        k["yas"] = "yasli"
    elif any(w in t for w in (" child", " kid ", " little ", " çocuk")):
        k["yas"] = "cocuk"
    for kel, sac in (("blond", "sari"), ("sarışın", "sari"), ("red hair", "kizil"), ("ginger", "kizil"),
                     ("white hair", "beyaz"), ("grey hair", "gri"), ("gray hair", "gri"), ("black hair", "siyah"),
                     ("siyah saç", "siyah"), ("brown hair", "kahve")):
        if kel in t:
            k["sac"] = sac
            break
    for kel, tip in (("curly", "kivircik"), ("kıvırcık", "kivircik"), ("bald", "kel"), ("ponytail", "atkuyrugu"),
                     ("bun", "topuz"), ("long hair", "uzun"), ("short", "kisa")):
        if kel in t:
            k["sac_tip"] = tip
            break
    for w in ("headscarf", "hijab", "başörtü", "tesettür", "scarf"):
        i = t.find(w)
        if i >= 0:
            once = t[max(0, i - 16):i]                 # "white headscarf" -> beyaz
            k["esarp"] = next((list(r) for kel, r in _RENK_KEL if kel in once), True)
            break
    if "sunglasses" in t or "güneş gözlü" in t:
        k["gozluk"] = "gunes"
    elif "glasses" in t or "gözlük" in t:
        k["gozluk"] = "normal"
    if "mustache" in t or "moustache" in t or "bıyık" in t:
        k["biyik"] = True
    if "beard" in t or "sakal" in t:
        k["sakal"] = True
    if any(w in t for w in ("suit", "blazer", "takım elbise", "ceket")):
        k["yaka"] = "takim"
    elif any(w in t for w in ("dress", "elbise")):
        k["yaka"] = "elbise"
    elif "hoodie" in t or "kapüşon" in t:
        k["yaka"] = "kapusonlu"
    elif "coat" in t or "palto" in t:
        k["yaka"] = "palto"
    elif "apron" in t or "önlük" in t:
        k["onluk"] = True
    if "tie" in t.split() or "kravat" in t:
        k["boyun"] = "kravat"
    for kel, renk in _RENK_KEL:                       # ilk geçen renk kıyafetin rengi
        i = t.find(kel)
        if i >= 0 and not any(t[i:i + 30].find(x) >= 0 for x in (" hair", " eyes", " saç", " göz")):
            k["govde"] = list(renk)
            break
    return k


_KIYAFET_REN = [(60, 100, 170), (170, 60, 60), (70, 130, 90), (200, 140, 50), (120, 80, 150), (60, 130, 140),
                (150, 90, 60), (90, 90, 110)]      # yazar renk vermediyse: herkes gri değil, adından gelen sabit bir renk


_SAC_ES = {"blonde": "sari", "blond": "sari", "sarisin": "sari", "black": "siyah", "brown": "kahve", "kahverengi": "kahve",
           "koyu_kahve": "kahve", "red": "kizil", "ginger": "kizil", "white": "beyaz", "ak": "beyaz", "gray": "gri",
           "grey": "gri", "kirlasmis": "gri", "kestane": "kumral", "acik_kahve": "kumral", "light_brown": "kumral"}


_YAKALAR = ("takim", "yelek", "tulum", "isci", "kapusonlu", "palto", "duz", "elbise", "doktor", "asci", "polis")
_YAKA_ES = {"takim_elbise": "takim", "suit": "takim", "ceket": "takim", "blazer": "takim", "vest": "yelek",
            "overall": "tulum", "worker": "isci", "is_kiyafeti": "isci", "hoodie": "kapusonlu", "sweatshirt": "kapusonlu",
            "mont": "palto", "kaban": "palto", "coat": "palto", "trenckot": "palto", "tisort": "duz", "t_shirt": "duz",
            "kazak": "duz", "sweater": "duz", "gomlek": "duz", "shirt": "duz", "dress": "elbise", "etek": "elbise",
            "onluk": "doktor", "lab": "doktor", "chef": "asci", "uniforma": "polis", "uniform": "polis"}
_SAPKALAR = ("kasket", "melon", "silindir", "hasir", "fotr", "bere", "baret", "kep", "kask", "pilot", "polis", "asci",
             "yok")
_SAPKA_ES = {"cap": "kep", "beyzbol": "kep", "beanie": "bere", "top_hat": "silindir", "fedora": "fotr",
             "straw": "hasir", "helmet": "kask", "bowler": "melon", "hard_hat": "baret", "none": "yok", "no": "yok"}


def _secenek(v, liste, es: dict) -> str:
    """Yazarın "takım elbise", "hoodie", "fedora" gibi yazdığını çizilen seçeneğe çevir; bilinmiyorsa boş."""
    t_ = str(v or "").strip().lower().translate(str.maketrans("çğıöşüâî -", "cgiosuai__"))
    if not t_ or t_ in liste:
        return t_
    if t_ in es:
        return es[t_]
    for x in sorted(list(es) + list(liste), key=len, reverse=True):
        if len(x) >= 3 and x in t_:
            return es.get(x, x)
    return ""


def _sac_ad(v) -> str:
    """Saç rengini çizilen renklerden birine çevir ("sarı", "blonde", "kestane"); bilinmiyorsa boş."""
    t_ = str(v or "").strip().lower().translate(str.maketrans("çğıöşüâî -", "cgiosuai__"))
    if not t_:
        return ""
    if t_ in SAC_REN:
        return t_
    if t_ in _SAC_ES:
        return _SAC_ES[t_]
    for x in sorted(list(SAC_REN) + list(_SAC_ES), key=len, reverse=True):     # "kestane_rengi", "koyu_kahve"
        if len(x) >= 3 and x in t_:
            return _SAC_ES.get(x, x)
    return ""


def tarif(ad: str, k: dict) -> dict:
    """Karakter verisinden çizim tarifi (her sahnede aynı: tohum adından gelir; HASAN ile HASAN_ZENGIN aynı yüz)."""
    if not isinstance(k, dict):
        k = _metinden_karakter(str(k or ""))
    t = _tohum(str(k.get("ikiz") or ad).split("_")[0])     # ikizler aynı yüzü taşır (ten, göz, saç)
    kadin = str(k.get("cinsiyet", "")).lower() in ("kadin", "kadın", "female", "woman") or \
        str(k.get("sac_tip", "")) in ("topuz", "uzun", "at_kuyrugu", "atkuyrugu") or bool(k.get("esarp")) or bool(k.get("duvak"))
    yas = str(k.get("yas", "")).lower()
    sac = _sac_ad(k.get("sac")) or (("beyaz" if t % 2 else "gri") if yas == "yasli" else
                                    "siyah" if t % 3 == 0 else "kahve" if t % 3 == 1 else "kumral")
    yasli = yas == "yasli" or sac in ("beyaz", "gri")
    return {
        "ad": ad, "kadin": kadin, "yasli": yasli, "cocuk": yas == "cocuk",
        "ten": TEN[t % len(TEN)], "goz": GOZ_REN[(t // 7) % len(GOZ_REN)],
        "sac": SAC_REN.get(sac, SAC_REN["kahve"]),
        "sac_tip": str(k.get("sac_tip", "") or ("" if yasli or yas == "cocuk" or k.get("esarp") or k.get("duvak") else
                                                ("", "atkuyrugu", "topuz", "", "kivircik", "")[(t // 17) % 6]
                                                if kadin else
                                                ("", "", "kazima", "kabarik", "", "kivircik")[(t // 17) % 6])),
        "kel": str(k.get("sac_tip", "")) == "kel" or (yasli and not kadin and (t // 11) % 2 == 0
                                                      and not k.get("sac_tip")),
        "biyik": bool(k.get("biyik")), "sakal": bool(k.get("sakal")) or (yasli and not kadin and (t // 13) % 3 == 0),
        "gozluk": str(k.get("gozluk") or ""), "govde": _canli(_rgb(k.get("govde"), _KIYAFET_REN[(t // 5) % len(_KIYAFET_REN)])),
        "gomlek": _rgb(k.get("gomlek"), (240, 238, 230)), "yaka": str(_secenek(k.get("yaka"), _YAKALAR, _YAKA_ES) or (("elbise", "duz", "palto", "kapusonlu")[(t // 3) % 4] if kadin else
                                       ("duz", "kapusonlu", "palto", "yelek", "takim")[(t // 3) % 5])),
        "kravat": _rgb(k.get("kravat"), None) if k.get("kravat") else None, "papyon": k.get("boyun") == "papyon",
        "sapka": _secenek(k.get("sapka"), _SAPKALAR, _SAPKA_ES), "sapka_renk": _canli(_rgb(k.get("sapka_renk"), (60, 60, 70))),
        "tulum": _rgb(k.get("tulum_renk"), (240, 140, 40) if k.get("yaka") == "isci" else (60, 90, 150)), "kalin": k.get("kas") == "kalin",
        "esarp": bool(k.get("esarp")), "atki": bool(k.get("atki")), "duvak": bool(k.get("duvak")),
        "esarp_renk": _rgb(k.get("esarp"), None) if isinstance(k.get("esarp"), (list, tuple)) else None,
        "biyik_tip": str(k.get("biyik")) if str(k.get("biyik")) in ("burma", "ince") else "",
        "keci": str(k.get("sakal")) == "keci", "fular": k.get("boyun") == "fular",
        "onluk": _rgb(k.get("onluk"), None) if isinstance(k.get("onluk"), (list, tuple)) else
        ((245, 245, 240) if k.get("onluk") else None),
        "baston": bool(k.get("baston")), "sirt": bool(k.get("sirt_cantasi")), "hamile": bool(k.get("hamile")),
        "meslek": str(k.get("meslek") or ""), "no": 1000 + t % 9000,
    }


KOL_POZ = {"kizgin": "yumruk", "saskin": "yanak", "korku": "yanak", "mutlu": "selam", "dusunceli": "cene",
           "konus": "avuc", "kahkaha": "alkis", "asik": "asagi", "utangac": "asagi"}
HAREKET_POZ = {"el_sallama": "selam", "isaret_etme": "isaret", "kol_kavusturma": "kavustur", "yuz_kapama": "yuz_kapa",
               "telefon_konusma": "telefon", "alkis": "alkis", "fikir": "fikir", "kafa_kasima": "kasima", "sus": "sus",
               "kutlama": "kutlama", "teklif": "yuzuk", "hayir": "isaret", "kalp_kirilmasi": "yuz_kapa",
               "omuz_silkme": "avuc", "el_ovusturma": "alkis", "selfie": "selfie", "saat_bakma": "saat", "dua": "dua", "esneme": "esneme", "yemek": "yemek", "para_sayma": "para_sayma",
               "kitap_okuma": "kitap", "yazma": "yazma", "supurme": "supurme", "kapi_calma": "kapi_calma",
                "icme": "icme", "asker_selami": "asker_selami", "yumruk_salla": "yumruk_salla",
                "besleme": "besleme", "kartopu": "kartopu", "mum_ufleme": "mum_ufleme", "valiz_cekme": "valiz_cekme", "gozyasi_silme": "gozyasi_silme", "cicek_verme": "cicek_verme", "mesaj_yazma": "mesaj_yazma", "gitar_calma": "gitar_calma", "semsiye_tutma": "semsiye_tutma", "baston": "baston", "yemek_pisirme": "yemek_pisirme", "resim_yapma": "resim_yapma", "balik_tutma": "balik_tutma", "sarki_soyleme": "sarki_soyleme", "bebek_tutma": "bebek_tutma", "sulama": "sulama", "fotograf_cekme": "fotograf_cekme", "ip_atlama": "ip_atlama", "ucurtma_ucurma": "ucurtma_ucurma", "top_sektirme": "top_sektirme"}


@lru_cache(maxsize=24)
def _govde_cache(tarif_json: str, ifade: str, poz: str):
    import json
    return ciz(json.loads(tarif_json), ifade, 0, 1, poz)


YAMA = (190, 230, 810, 1060)        # yüz bölgesi (ağız/göz değişince sadece burası yeniden çizilir)


@lru_cache(maxsize=128)
def _yama_cache(tarif_json: str, ifade: str, agiz: int, goz: int, poz: str):
    import json
    return ciz(json.loads(tarif_json), ifade, agiz, goz, poz).crop(YAMA)


def karakter_anahtar(tr: dict, ifade: str = "normal", agiz: int = 0, goz: int = 1, poz: str | None = None):
    import json
    poz = poz if poz is not None else KOL_POZ.get(ifade, "asagi")
    return json.dumps(tr, sort_keys=True), ifade, agiz, goz, poz


def karakter(tr: dict, ifade: str = "normal", agiz: int = 0, goz: int = 1, poz: str | None = None):
    """Karakter resmi (RGBA PIL). agiz: 0 kapalı, 1 yarı, 2 açık. goz: 1 açık, 0 kapalı.
    Gövde her ifade/poz için bir kez çizilir; konuşurken ve göz kırparken sadece yüz parçası değişir (hızlı)."""
    tj, ifade, agiz, goz, poz = karakter_anahtar(tr, ifade, agiz, goz, poz)
    g = _govde_cache(tj, ifade, poz)
    if agiz == 0 and goz == 1:
        return g
    g = g.copy()
    g.paste(_yama_cache(tj, ifade, agiz, goz, poz), YAMA[:2])
    return g


_OLCEKLI: dict = {}
_OLCEKLI_BAYT = [0]
OLCEKLI_SINIR = 320 * 2 ** 20                 # küçültülmüş karakter önbelleği en çok ~320 MB (laptop belleği için)


def _olcekli(anahtar, olcek: float):
    """Küçültülmüş karakter, karıştırmaya hazır (önbellekli): (renk*alfa, 256-alfa) uint16."""
    import cv2
    k = (anahtar, round(olcek, 3))
    v = _OLCEKLI.pop(k, None)
    if v is not None:
        _OLCEKLI[k] = v                       # en son kullanılan sona (LRU)
    else:
        a = np.asarray(_karakter_anahtardan(anahtar))
        w, h = int(a.shape[1] * olcek), int(a.shape[0] * olcek)
        a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA if olcek < 1 else cv2.INTER_LINEAR)
        H0, W0 = a.shape[:2]
        dolu = np.argwhere(a[..., 3] > 0)                                  # boş kenarları at: daha az piksel karışır
        (ya, xa), (yb, xb) = (dolu.min(0), dolu.max(0) + 1) if len(dolu) else ((0, 0), (1, 1))
        a = a[ya:yb, xa:xb]
        al = a[..., 3:4].astype(np.uint16) + (a[..., 3:4] > 127)          # 0..256
        v = ((a[..., 2::-1].astype(np.uint16) * al), (256 - al).astype(np.uint16), int(xa), int(ya), W0, H0)
        _OLCEKLI[k] = v
        _OLCEKLI_BAYT[0] += v[0].nbytes + v[1].nbytes
        while _OLCEKLI_BAYT[0] > OLCEKLI_SINIR and len(_OLCEKLI) > 4:     # bellek sınırı: en eski kullanılanı at
            eski = _OLCEKLI.pop(next(iter(_OLCEKLI)))
            _OLCEKLI_BAYT[0] -= eski[0].nbytes + eski[1].nbytes
    return v


def _karakter_anahtardan(anahtar):
    import json
    tj, ifade, agiz, goz, poz = anahtar
    return karakter(json.loads(tj), ifade, agiz, goz, poz)


def ciz(tr: dict, ifade: str = "normal", agiz: int = 0, goz: int = 1, poz: str = "asagi"):
    tr = {a: (tuple(v) if isinstance(v, list) else v) for a, v in tr.items()}
    k = Kalem()
    cx = SW / 2
    cocuk = tr["cocuk"]
    hy, hrx, hry = (600, 212, 222) if not cocuk else (660, 210, 212)
    omuz = 300 if tr["kalin"] else 265
    if tr["kadin"]:
        omuz -= 40
    if cocuk:
        omuz -= 70
    oy = hy + hry + 45                              # omuz çizgisi
    ten, govde = tr["ten"], tr["govde"]
    kol_renk = tr["gomlek"] if tr["yaka"] in ("yelek", "tulum") else govde
    if tr["yaka"] == "doktor":
        kol_renk = (245, 245, 245)

    # ---- gelin duvağı: başın arkasından omuzlara inen tül (yüzü kapatmaz)
    if tr["duvak"]:
        k.poly([(cx - hrx + 20, hy - hry + 30), (cx + hrx - 20, hy - hry + 30), (cx + hrx + 150, hy + 520),
                (cx + hrx + 60, hy + 640), (cx - hrx - 60, hy + 640), (cx - hrx - 150, hy + 520)], (246, 246, 250), 6)
    # ---- başörtüsünün arkası: başı sarar, boyundan omuzlara iner
    if tr["esarp"]:
        er = tuple(tr.get("esarp_renk") or _ESARP_REN[_tohum(tr["ad"]) % len(_ESARP_REN)])
        k.poly(_yay(cx, hy + 10, hrx + 48, hry + 52, 180, 360, 22) +
               [(cx + hrx + 60, hy + 200), (cx + hrx + 110, oy + 90), (cx - hrx - 110, oy + 90),
                (cx - hrx - 60, hy + 200)], er, KAL)
    # ---- arkadaki saç (uzun saç) ve kapüşon
    if tr["sac_tip"] == "afro" and not tr["esarp"]:
        k.elips(cx, hy - 70, hrx + 90, hry + 50, tr["sac"])
    if tr["sac_tip"] == "atkuyrugu" and not tr["esarp"]:
        k.poly([(cx + hrx - 20, hy - 60), (cx + hrx + 80, hy + 20), (cx + hrx + 90, hy + 260), (cx + hrx + 30, hy + 300),
                (cx + hrx + 10, hy + 60)], tr["sac"])
    elif (tr["kadin"] and tr["sac_tip"] not in ("topuz", "kisa", "afro", "kel") or tr["sac_tip"] == "uzun") \
            and not tr["esarp"]:
        if tr["sac_tip"] == "kivircik":              # kıvırcık: kabarık, dalgalı kenar
            pts = []
            for i in range(41):
                a = math.radians(180 + 180 * i / 40)
                r = 1 + 0.07 * math.sin(i * 1.9)
                pts.append((cx + (hrx + 85) * r * math.cos(a), hy + 60 + (hry + 160) * r * math.sin(a)))
            yan = [(cx + hrx + 100 + 18 * math.sin(j), hy + 60 + j * 45) for j in range(0, 8)]
            k.poly(pts + yan + [(cx - hrx - 100 + 18 * math.sin(j), hy + 60 + j * 45) for j in range(7, -1, -1)],
                   tr["sac"])
        else:
            k.poly(_yay(cx, hy + 60, hrx + 60, hry + 150, 180, 360, 20) + [(cx + hrx + 75, oy + 120),
                   (cx - hrx - 75, oy + 120)], tr["sac"])
    if tr["yaka"] == "kapusonlu":
        k.poly(_yay(cx, oy + 10, hrx + 95, 110, 180, 360, 18), _kar(govde, 0.82))

    # ---- gövde
    gov = [(cx - omuz - 40, SH + 60), (cx - omuz - 20, oy + 260), (cx - omuz, oy + 110), (cx - omuz + 70, oy + 25),
           (cx - 130, oy - 12), (cx + 130, oy - 12), (cx + omuz - 70, oy + 25), (cx + omuz, oy + 110),
           (cx + omuz + 20, oy + 260), (cx + omuz + 40, SH + 60)]
    k.poly(gov, govde if tr["yaka"] not in ("yelek", "tulum") else tr["gomlek"])
    # yan gölge
    k.poly([(cx + omuz - 60, oy + 60), (cx + omuz + 6, oy + 125), (cx + omuz + 16, SH + 20), (cx + omuz - 70, SH + 20)],
           _kar(govde if tr["yaka"] not in ("yelek", "tulum") else tr["gomlek"], 0.86), kal=0)
    # boyun
    k.poly([(cx - 62, hy + hry - 60), (cx + 62, hy + hry - 60), (cx + 66, oy + 18), (cx - 66, oy + 18)], _kar(ten, 0.88))
    _kiyafet(k, tr, cx, oy, omuz)
    _meslek_detay(k, tr, cx, oy, omuz)
    kat = _kar(govde if tr["yaka"] not in ("yelek", "tulum") else tr["gomlek"], 0.72)
    for z in (-1, 1):                             # kumaş kırışıkları
        k.cizgi([(cx + z * (omuz - 70), oy + 300), (cx + z * (omuz - 100), oy + 420), (cx + z * (omuz - 90), oy + 520)],
                4, kat)
    if tr["yaka"] in ("palto", "duz", "elbise", "kapusonlu", "asci"):
        by = oy + 620                             # kemer / alt kenar şeridi
        kr = (190, 150, 60) if tr["yaka"] in ("palto", "elbise") else _kar(govde, 0.7)
        yari = lambda y: omuz + 20 + 20 * (y - oy - 260) / (SH + 60 - oy - 260) - 6   # noqa: E731
        k.poly([(cx - yari(by), by), (cx + yari(by), by), (cx + yari(by + 46), by + 46), (cx - yari(by + 46), by + 46)],
               kr, 6, yumusak=False)
        if tr["yaka"] in ("palto", "elbise"):
            k.poly([(cx - 34, by - 6), (cx + 34, by - 6), (cx + 34, by + 52), (cx - 34, by + 52)], (225, 190, 80), 6)

    _aksesuar(k, tr, cx, oy, omuz)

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
    if tr.get("yarali"):                                  # gözün çevresinde morluk (yüz çiziminin altında)
        k.elips(cx + 72, hy - 20, 70, 66, (150, 95, 140), kal=0)
        k.elips(cx + 72, hy - 20, 52, 48, (125, 80, 130), kal=0)
    _sac_on(k, tr, cx, hy, hrx, hry)
    _yuz(k, tr, cx, hy, ifade, agiz, goz)
    if tr.get("yarali"):                                  # yanakta çapraz yara bandı
        bx, by = cx - 135, hy + 90
        for a in (35, -35):
            r = math.radians(a)
            pts = [(bx + x * math.cos(r) - y * math.sin(r), by + x * math.sin(r) + y * math.cos(r))
                   for x, y in ((-55, -16), (55, -16), (55, 16), (-55, 16))]
            k.poly(pts, (238, 205, 165), 5, yumusak=False)
        k.elips(bx, by, 14, 14, (250, 232, 205), kal=3)
    _sapka(k, tr, cx, hy, hrx, hry)
    _kollar(k, tr, cx, hy, oy, omuz, poz, kol_renk, hry)
    if tr.get("baston") and poz in ("asagi", "avuc", None):    # baston: sağ elin önünde yere iner
        bx = cx + omuz + 95
        k.cizgi([(bx, oy + 560), (bx + 10, SH - 10)], 24, (120, 78, 42))
        k.cizgi(_yay(bx - 44, oy + 560, 44, 40, 180, 360, 10), 24, (120, 78, 42))
    _duygu_isareti(k, ifade, cx, hy, hrx)
    return k.bitir()


def _duygu_isareti(k, ifade: str, cx: float, hy: float, hrx: float) -> None:
    """Çizgi film duygu işaretleri: korkuda ter damlası, öfkede alında damar, aşıkta kalpler, uykuda Zzz."""
    if ifade == "korku":
        x, y = cx + hrx - 5, hy - 150
        k.poly([(x, y - 70), (x + 34, y), (x + 30, y + 30), (x, y + 44), (x - 30, y + 30), (x - 34, y)],
               (150, 205, 245), 6)
        k.elips(x - 10, y + 10, 8, 12, (235, 248, 255), kal=0)
    elif ifade == "kizgin":
        x, y = cx + 150, hy - 215
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):   # dört kıvrık parça: çizgi filmdeki damar işareti
            k.cizgi([(x + sx * 16, y + sy * 62), (x + sx * 26, y + sy * 26), (x + sx * 62, y + sy * 16)], 24)
            k.cizgi([(x + sx * 16, y + sy * 62), (x + sx * 26, y + sy * 26), (x + sx * 62, y + sy * 16)], 14,
                    (225, 45, 45))
    elif ifade == "asik":
        for x, y, b in ((cx + hrx + 20, hy - 230, 1.0), (cx + hrx - 50, hy - 310, 0.7)):
            k.poly([(x, y + 40 * b), (x - 45 * b, y), (x - 40 * b, y - 30 * b), (x - 18 * b, y - 38 * b), (x, y - 20 * b),
                    (x + 18 * b, y - 38 * b), (x + 40 * b, y - 30 * b), (x + 45 * b, y)], (230, 70, 100), 6)
    elif ifade == "uyku":
        from PIL import ImageFont
        f = None
        for ad in ("seguibl.ttf", "C:/Windows/Fonts/seguibl.ttf", "DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            try:
                f = ImageFont.truetype(ad, 1)
                break
            except OSError:
                continue
        for i, (dx, dy, boy) in enumerate(((cx + hrx - 10, hy - 200, 60), (cx + hrx + 50, hy - 270, 75),
                                           (cx + hrx + 115, hy - 350, 90))):
            if f is None:
                break
            ff = f.font_variant(size=int(boy * S))
            k.d.text((dx * S, dy * S), "Z", font=ff, fill=(90, 110, 190), stroke_width=int(6 * S), stroke_fill=CIZGI)


def _kalin_font(boy: int):
    from PIL import ImageFont
    for ad in ("seguibl.ttf", "C:/Windows/Fonts/seguibl.ttf", "arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf",
               "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            continue
    return None


def _aksesuar(k, tr, cx, oy, omuz):
    """Yazarın verdiği ek ayrıntılar: hamile karnı, önlük, fular, sırt çantası askıları, baston."""
    g = tr["govde"]
    if tr.get("hamile"):                                   # bebek karnı
        k.elips(cx, oy + 580, omuz - 40, 180, _ac(g, 0.05), 0)
        k.cizgi(_yay(cx, oy + 580, omuz - 40, 180, -10, 190, 16), 6)                      # karnın alt kıvrımı
        k.cizgi(_yay(cx - 40, oy + 560, omuz - 120, 120, 200, 260, 8), 8, _ac(g, 0.3))    # hafif parlaklık
    if tr.get("onluk"):                                    # önlük: boyun askısı + cep
        o = tuple(tr["onluk"])
        k.poly([(cx - 140, oy + 230), (cx + 140, oy + 230), (cx + 200, SH - 120), (cx - 200, SH - 120)], o, 6,
               yumusak=False)
        for sx in (-1, 1):
            k.cizgi([(cx + sx * 130, oy + 236), (cx + sx * 70, oy + 6)], 10, _kar(o, 0.8))
        k.poly([(cx - 70, oy + 560), (cx + 70, oy + 560), (cx + 70, oy + 660), (cx - 70, oy + 660)], _kar(o, 0.92), 5)
    if tr.get("sirt"):                                     # sırt çantası askıları (önden)
        for sx in (-1, 1):
            k.poly([(cx + sx * (omuz - 110), oy + 2), (cx + sx * (omuz - 50), oy + 10), (cx + sx * (omuz - 40), oy + 380),
                    (cx + sx * (omuz - 95), oy + 380)], (200, 70, 60), 5)
            k.elips(cx + sx * (omuz - 68), oy + 300, 14, 10, (235, 200, 80), 3)
    if tr.get("fular"):                                    # boyunda fular
        f = tuple(tr["kravat"]) if tr.get("kravat") else (190, 55, 70)
        k.poly([(cx - 100, oy - 10), (cx + 100, oy - 10), (cx + 30, oy + 60), (cx, oy + 130), (cx - 30, oy + 60)], f, 5)
        k.elips(cx, oy + 20, 26, 20, _kar(f, 0.85), 4)


def _meslek_detay(k, tr, cx, oy, omuz):
    """Mesleği bir bakışta anlatan küçük ayrıntılar (mahkum numarası, pilot kanadı, postacı çantası, hemşire haçı)."""
    m = tr.get("meslek", "")
    if m == "mahkum":                                     # göğüste beyaz numara etiketi
        k.poly([(cx - 95, oy + 300), (cx + 95, oy + 300), (cx + 95, oy + 380), (cx - 95, oy + 380)], (245, 245, 240), 5)
        f = _kalin_font(int(56 * S))
        if f is not None:
            yazi = str(tr.get("no", 1234))
            w = k.d.textlength(yazi, font=f)
            k.d.text(((cx * S) - w / 2, (oy + 308) * S), yazi, font=f, fill=CIZGI)
    elif m == "futbolcu":                                 # forma: beyaz yaka şeridi, omuz bantları, göğüste numara
        k.elips(cx, oy + 5, 90, 26, (245, 245, 245), 5)
        for s_ in (-1, 1):
            k.cizgi([(cx + s_ * 120, oy + 20), (cx + s_ * 200, oy + 120)], 18, (245, 245, 245))
        f = _kalin_font(int(110 * S))
        if f is not None:
            yazi = str(7 + (tr.get("no", 1234) % 4) * 3)
            w = k.d.textlength(yazi, font=f)
            k.d.text(((cx * S) - w / 2, (oy + 200) * S), yazi, font=f, fill=(250, 250, 250), stroke_width=int(5 * S),
                     stroke_fill=CIZGI)
    elif m == "berber":                                   # göğüs cebinde tarak ve makas, omzunda beyaz havlu
        bx, by = cx + 120, oy + 190
        k.poly([(bx - 55, by), (bx + 55, by), (bx + 55, by + 80), (bx - 55, by + 80)], _kar(tr["govde"], 0.75), 4)
        k.poly([(bx - 40, by - 70), (bx - 10, by - 70), (bx - 10, by + 20), (bx - 40, by + 20)], (60, 60, 65), 3)   # tarak
        for j in range(6):
            k.cizgi([(bx - 40, by - 60 + j * 13), (bx - 52, by - 60 + j * 13)], 4, (60, 60, 65))
        for s_ in (-1, 1):                                                                                     # makas
            k.cizgi([(bx + 22, by + 10), (bx + 22 + s_ * 14, by - 80)], 7, (200, 200, 210))
            k.elips(bx + 22 + s_ * 16, by + 24, 13, 13, (200, 60, 60), 5)
        k.poly([(cx - 230, oy + 10), (cx - 120, oy - 10), (cx - 140, oy + 230), (cx - 215, oy + 230)], (250, 250, 250), 5)  # havlu
    elif m == "pilot":                                    # altın kanat rozeti + kol şeritleri
        bx, by = cx + 120, oy + 150
        k.poly([(bx - 70, by), (bx - 20, by - 18), (bx, by + 6), (bx + 20, by - 18), (bx + 70, by), (bx + 18, by + 24),
                (bx, by + 16), (bx - 18, by + 24)], (235, 195, 70), 4)
        k.elips(bx, by + 4, 13, 13, (250, 225, 120), 4)
    elif m == "postaci":                                  # çapraz askı ve kahverengi mektup çantası
        k.poly([(cx - 150, oy + 10), (cx - 110, oy - 5), (cx + 200, oy + 420), (cx + 160, oy + 440)], (120, 80, 45), 4)
        k.poly([(cx + 70, oy + 400), (cx + 250, oy + 400), (cx + 260, oy + 560), (cx + 60, oy + 560)], (150, 100, 55), 6)
        k.poly([(cx + 70, oy + 400), (cx + 250, oy + 400), (cx + 240, oy + 470), (cx + 80, oy + 470)], (125, 82, 45), 5)
        k.poly([(cx + 120, oy + 495), (cx + 200, oy + 495), (cx + 200, oy + 535), (cx + 120, oy + 535)],
               (250, 250, 245), 3)
    elif m == "hemsire":                                  # göğüste kırmızı haç
        bx, by = cx + 125, oy + 150
        k.poly([(bx - 12, by - 36), (bx + 12, by - 36), (bx + 12, by - 12), (bx + 36, by - 12), (bx + 36, by + 12),
                (bx + 12, by + 12), (bx + 12, by + 36), (bx - 12, by + 36), (bx - 12, by + 12), (bx - 36, by + 12),
                (bx - 36, by - 12), (bx - 12, by - 12)], (210, 40, 45), 3)
    elif m == "asker":                                    # göğüste isim bandı ve rütbe şeritleri
        k.poly([(cx + 70, oy + 140), (cx + 190, oy + 140), (cx + 190, oy + 172), (cx + 70, oy + 172)],
               _kar(tr["govde"], 0.7), 3)
        for i in range(2):
            y_ = oy + 120 + i * 30
            k.cizgi([(cx - 205, y_), (cx - 165, y_ + 22), (cx - 125, y_)], 9, (230, 195, 70))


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
        t = tr["tulum"]                              # itfaiyeci kırmızı, inşaatçı turuncu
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


_ESARP_REN = [(150, 40, 60), (60, 90, 140), (110, 70, 130), (70, 120, 100), (40, 130, 140), (40, 40, 50)]  # saça benzemez


def _sac_on(k, tr, cx, hy, hrx, hry):
    s = tr["sac"]
    if tr["esarp"]:                                  # önü: yüzü çerçeveler, kaşları kapatmaz
        r = tuple(tr.get("esarp_renk") or _ESARP_REN[_tohum(tr["ad"]) % len(_ESARP_REN)])
        ic = _yay(cx, hy + 20, hrx - 16, hry - 28, 0, -180, 22)          # yüz kenarını izleyen iç çizgi
        k.poly(_yay(cx, hy + 10, hrx + 45, hry + 50, 180, 360, 22) + [(cx + hrx + 50, hy + 160)] +
               [(cx + hrx - 10, hy + 150)] + ic + [(cx - hrx + 10, hy + 150), (cx - hrx - 50, hy + 160)], r, KAL)
        k.cizgi(_yay(cx, hy + 20, hrx - 6, hry - 18, 200, 340, 12), 5, _kar(r, 0.75))      # kıvrım çizgisi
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
    elif tr["sac_tip"] == "kazima":                 # kısa kazıtılmış: başa yapışık ince saç, alın açık
        ust = _yay(cx, hy - 20, hrx + 4, hry + 4, 192, 348, 18)
        on = [(cx + hrx + 2, hy - 60), (cx + hrx - 40, hy - 150), (cx, hy - 168), (cx - hrx + 40, hy - 150),
              (cx - hrx - 2, hy - 60)]
        k.poly(ust + on, _ac(s, 0.12), 5)
        for dx in (-80, -20, 40, 100):              # kazıma dokusu
            k.cizgi([(cx + dx, hy - hry + 10), (cx + dx + 8, hy - hry + 30)], 3, _kar(s, 0.75))
        return
    elif tr["sac_tip"] == "kabarik":                # önü yukarı kabartılmış (fönlü perçem)
        dis = [(cx - hrx - 10, hy - 20), (cx - hrx - 6, hy - 160), (cx - hrx + 40, hy - 255), (cx - 60, hy - 330),
               (cx + 40, hy - 352), (cx + 130, hy - 310), (cx + hrx - 6, hy - 235), (cx + hrx + 10, hy - 150),
               (cx + hrx + 10, hy - 20)]
        alin = [(cx + hrx - 18, hy - 60), (cx + hrx - 50, hy - 135), (cx, hy - 150), (cx - hrx + 50, hy - 130),
                (cx - hrx + 18, hy - 60)]
        k.poly(dis + alin, s, KAL)
        for i in range(3):                          # kabarık perçemin dalga çizgileri
            k.cizgi([(cx - 80 + i * 50, hy - 170), (cx - 60 + i * 55, hy - 270), (cx + i * 40, hy - 320)], 4,
                    _kar(s, 0.72))
        return
    else:
        stil = 2 if tr["sac_tip"] in ("kivircik", "afro") else _tohum(tr["ad"].split("_")[0]) % \
            (2 if tr["sac_tip"] == "kisa" else 3)          # "kısa" düz taranmış olur, kirpi değil
        z = 1 if stil == 0 else -1
        if stil < 2:                               # yana taranmış perçem
            on = [(cx + z * (hrx + 10), hy - 20), (cx + z * (hrx - 6), hy - 100), (cx + z * (hrx - 60), hy - 150),
                  (cx + z * 40, hy - 150), (cx - z * 40, hy - 125), (cx - z * (hrx - 50), hy - 75),
                  (cx - z * (hrx + 8), hy - 20)]
            if z < 0:
                on = on[::-1]
        else:                                      # dik, kirpi saç: tepesi sivri sivri
            ust = []
            for i in range(15):
                a = math.radians(192 + 156 * i / 14)
                b = 1.0 if i % 2 == 0 else 1.22
                ust.append((cx + (hrx + 18) * b * math.cos(a), hy - 20 + (hry + 22) * b * math.sin(a)))
            on = [(cx + hrx + 10, hy - 30), (cx + hrx - 30, hy - 120), (cx + 60, hy - 135), (cx - 20, hy - 115),
                  (cx - 90, hy - 132), (cx - hrx + 30, hy - 120), (cx - hrx - 10, hy - 30)]
    k.poly(ust + on, s, KAL)
    for dx in (-110, -40, 40, 110):              # saç telleri
        k.cizgi([(cx + dx * 0.9, hy - hry + 6), (cx + dx * 1.05, hy - hry + 60), (cx + dx * 1.2, hy - 110)], 4,
                _kar(s, 0.72) if s != SAC_REN["beyaz"] else (200, 196, 186))


def _yuz(k, tr, cx, hy, ifade, agiz, goz):
    ten = tr["ten"]
    orj = ifade
    ifade = {"aglama": "uzgun", "utangac": "mutlu", "kahkaha": "mutlu", "uyku": "normal", "asik": "mutlu",
             "gurur": "mutlu"}.get(ifade, ifade)
    if orj in ("uyku", "kahkaha", "gurur"):
        goz = 0
    if orj == "kahkaha":
        agiz = 2
    ey = hy - 30
    kas_r = SAC_REN["siyah"] if tr["sac"] == SAC_REN["beyaz"] and not tr["yasli"] else _kar(tr["sac"], 0.8)
    if tr["yasli"]:
        kas_r = (215, 212, 205) if tr["sac"] in (SAC_REN["beyaz"], SAC_REN["gri"]) else kas_r
    bak = {"sinsi": 14, "dusunceli": -10}.get(ifade, 0) + {2: -13, 3: 13}.get(goz, 0)   # 2/3: sola/sağa bakar
    asagi_bak = 12 if orj in ("utangac", "aglama") else 20 if goz == 4 else 0      # 4: aşağı (saate) bakar
    for s in (-1, 1):
        x = cx + s * 72
        if goz:
            gy = 48 if ifade not in ("saskin", "korku") else 56
            k.elips(x, ey, 40, gy, (252, 250, 245), kal=5)
            k.elips(x + bak, ey + 6 + asagi_bak, 27, 29, tr["goz"], kal=3)
            k.elips(x + bak, ey + 6 + asagi_bak, 13, 14, (20, 16, 14), kal=0)
            k.elips(x + bak - 7, ey - 2 + asagi_bak, 5, 5, (255, 255, 255), kal=0)
            k.cizgi(_yay(x, ey + 2, 44, gy + 4, 200, 340, 12), 9)          # kalın üst kirpik çizgisi
            if ifade in ("sinsi", "uzgun", "ciddi", "kizgin"):       # göz kapağı
                kap = {"sinsi": 0, "uzgun": 18, "ciddi": 10, "kizgin": -10}[ifade]
                k.poly([(x - 52, ey - 60), (x + 52, ey - 60), (x + 52, ey - 14 + s * kap * 0), (x - 52, ey - 14)]
                       if ifade == "sinsi" else
                       [(x - 52, ey - 60), (x + 52, ey - 60), (x + 52, ey - 22 + (kap if s == 1 else -kap) * -s),
                        (x - 52, ey - 22 + (-kap if s == 1 else kap) * -s)], ten, 0)
                k.cizgi([(x - 44, ey - 14 if ifade == "sinsi" else ey - 22), (x + 44, ey - 14 if ifade == "sinsi"
                                                                             else ey - 22)], 5)
            if ifade == "yorgun":                   # yorgun: yarıya inmiş ağır göz kapağı, göz altı torbası
                k.poly([(x - 52, ey - 60), (x + 52, ey - 60), (x + 52, ey + 2), (x - 52, ey + 2)], ten, 0)
                k.cizgi(_yay(x, ey + 2, 42, 8, 200, 340, 10), 7)
                k.cizgi(_yay(x, ey + 44, 30, 12, 20, 160, 8), 4, _kar(ten, 0.72))
            if tr["kadin"] and ifade != "yorgun":
                for i in (-1, 0, 1):
                    k.cizgi([(x + s * (30 + i * 10), ey - 46 + abs(i) * 6), (x + s * (42 + i * 14), ey - 66)], 4)
        elif orj in ("kahkaha", "gurur"):         # gülmekten / gururdan kısılmış gözler (^ ^)
            k.cizgi(_yay(x, ey + 10, 36, 24, 200, 340, 10), 8)
        else:
            k.cizgi(_yay(x, ey - 4, 40, 18, 10, 170, 10), 6)
        if orj == "aglama":                        # gözyaşı
            k.poly([(x + s * 10, ey + 50), (x + s * 26, ey + 120), (x + s * 14, ey + 150), (x, ey + 128)],
                   (130, 190, 235), 4)
        if tr["yasli"]:
            k.cizgi(_yay(x, ey + 50, 30, 10, 20, 160, 8), 3, _kar(ten, 0.7))
        # kaş
        a = {"kizgin": 26, "uzgun": -24, "saskin": -6, "korku": -18, "sinsi": 10 if s == 1 else -12,
             "dusunceli": -10 if s == 1 else 8, "mutlu": -6, "ciddi": 14, "yorgun": -14}.get(ifade, 0)
        yk = ey - 76 - (22 if ifade in ("saskin", "korku") else 0)
        ic, dis = (x - s * 40, yk + a), (x + s * 46, yk - 8)
        k.cizgi([ic, ((ic[0] + dis[0]) / 2, yk - 10), dis], 20 if not tr["kadin"] else 11, kas_r)
    if tr["gozluk"]:
        cam = (30, 30, 36) if tr["gozluk"] == "gunes" else None
        for s in (-1, 1):
            if cam:
                k.elips(cx + s * 72, ey + 2, 56, 48, cam)
                k.cizgi([(cx + s * 72 - 30, ey - 22), (cx + s * 72 - 10, ey - 30)], 5, (120, 120, 130))
            elif tr["gozluk"] == "koseli":           # köşeli çerçeve
                k.d.rounded_rectangle(((cx + s * 72 - 60) * S, (ey - 46) * S, (cx + s * 72 + 60) * S, (ey + 46) * S),
                                      10 * S, outline=CIZGI, width=8 * S)
            else:
                k.d.ellipse(((cx + s * 72 - 58) * S, (ey - 56) * S, (cx + s * 72 + 58) * S, (ey + 56) * S),
                            outline=CIZGI, width=7 * S)
        k.cizgi([(cx - 16, ey), (cx + 16, ey)], 7)
    # yanaklar, burun
    for s in (-1, 1):
        if orj in ("utangac", "asik"):
            k.elips(cx + s * 112, hy + 66, 40, 22, (235, 120, 120), kal=0)
        k.elips(cx + s * 110, hy + 70, 14, 10, (210, 110, 90), kal=0)
    k.poly([(cx + 4, hy + 10), (cx - 20, hy + 72), (cx - 10, hy + 90), (cx + 12, hy + 92), (cx + 24, hy + 80)],
           _kar(ten, 0.92), 6)
    k.elips(cx + 10, hy + 70, 8, 6, _ac(ten, 0.35), 0)
    if not tr["cocuk"]:
        for z in (-1, 1):                         # gülme çizgileri, göz altı
            k.cizgi([(cx + z * 62, hy + 70), (cx + z * 78, hy + 120)], 3, _kar(ten, 0.72))
            k.cizgi(_yay(cx + z * 72, hy + 18, 24, 8, 20, 160, 6), 3, _kar(ten, 0.78))
    # bıyık / sakal
    my = hy + 140
    if tr.get("keci") and not tr["yasli"]:             # keçi sakal: sadece çenede
        b = tr["sac"]
        k.poly([(cx - 46, hy + 200), (cx + 46, hy + 200), (cx + 30, hy + 270), (cx, hy + 300), (cx - 30, hy + 270)], b, 5)
    elif tr["sakal"]:
        b = tr["sac"] if tr["sac"] != SAC_REN["sari"] else _kar(tr["sac"], 0.9)
        k.poly([(cx - 160, hy + 40), (cx - 120, hy + 190), (cx - 50, hy + 290 + (70 if tr["yasli"] else 0)),
                (cx, hy + 310 + (90 if tr["yasli"] else 0)), (cx + 50, hy + 290 + (70 if tr["yasli"] else 0)),
                (cx + 120, hy + 190), (cx + 160, hy + 40), (cx + 110, hy + 120), (cx - 110, hy + 120)], b, KAL)
        for dx in (-80, -30, 30, 80):
            k.cizgi([(cx + dx, hy + 170), (cx + dx * 0.8, hy + 250 + (60 if tr["yasli"] else 0) - abs(dx))], 4,
                    _kar(b, 0.75) if b != SAC_REN["beyaz"] else (205, 200, 190))
    if tr["biyik"] or tr["sakal"]:
        b = tr["sac"]
        bt = tr.get("biyik_tip", "")
        for s in (-1, 1):
            if bt == "ince":                            # ince bıyık
                k.poly([(cx, my - 24), (cx + s * 44, my - 30), (cx + s * 80, my - 16), (cx + s * 40, my - 18)], b, 4)
            else:
                k.poly([(cx, my - 28), (cx + s * 40, my - 40), (cx + s * 92, my - 12), (cx + s * 78, my + 6),
                        (cx + s * 30, my - 8)], b, 5)
            if bt == "burma":                           # burma uçlar yukarı kıvrılır
                k.cizgi(_yay(cx + s * 104, my - 20, 22, 22, 90 - s * 90, 270 - s * 90 + (180 if s < 0 else 0), 8), 9, b)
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
    elif ifade == "yorgun":                       # düz, hafif aşağı sarkan ağız
        k.cizgi([(cx - 32, my + 4), (cx, my + 2), (cx + 32, my + 6)], 7)
    else:
        k.cizgi(_yay(cx, my - 6, 30, 10, 20, 160, 10), 7)
    if tr["kadin"] and not agiz and ifade not in ("saskin", "korku"):
        k.cizgi(_yay(cx, my - 6, 26, 8, 20, 160, 10), 5, (180, 60, 70))


def _sapka(k, tr, cx, hy, hrx, hry):
    s, r = tr["sapka"], tr["sapka_renk"]
    ust = hy - hry
    if s in ("", "yok") and not tr["duvak"]:
        return
    if tr["duvak"]:                                   # başın üstünde çiçekli taç bandı
        k.cizgi([(cx - hrx + 40, ust + 50), (cx, ust + 18), (cx + hrx - 40, ust + 50)], 22, (240, 240, 245))
        for dx in (-90, -30, 30, 90):
            k.elips(cx + dx, ust + 34 + abs(dx) * 0.18, 20, 20, (255, 230, 235), 4)
            k.elips(cx + dx, ust + 34 + abs(dx) * 0.18, 7, 7, (245, 200, 90), 0)
    if s == "silindir":
        k.poly([(cx - 130, ust - 160), (cx + 130, ust - 160), (cx + 120, ust + 60), (cx - 120, ust + 60)], r, KAL,
               yumusak=False)
        k.poly([(cx - 122, ust + 10), (cx + 122, ust + 10), (cx + 122, ust + 50), (cx - 122, ust + 50)], (150, 40, 40), 5,
               yumusak=False)
        k.elips(cx, ust + 66, hrx + 70, 26, r)
        return
    if s in ("melon", "fotr"):
        k.elips(cx, ust + 66, hrx + (110 if s == "fotr" else 60), 30, r)
        k.poly(_yay(cx, ust + 60, hrx - 20, 120 if s == "melon" else 105, 180, 360, 16), r)
        k.poly([(cx - hrx + 22, ust + 20), (cx + hrx - 22, ust + 20), (cx + hrx - 22, ust + 50), (cx - hrx + 22, ust + 50)],
               _kar(r, 0.55), 4, yumusak=False)
        return
    if s == "kasket":
        k.poly(_yay(cx, ust + 70, hrx + 20, 90, 180, 360, 16), r)
        k.poly([(cx - hrx + 10, ust + 60), (cx + hrx + 20, ust + 50), (cx + hrx + 70, ust + 90), (cx - hrx + 20, ust + 95)],
               _kar(r, 0.75), 6)
        return
    if s in ("kep", "polis", "pilot"):
        k.poly(_yay(cx, ust + 50, hrx + 14, 95, 180, 360, 16), r)
        k.poly([(cx - hrx - 20, ust + 50), (cx + hrx + 20, ust + 50), (cx + hrx + 60, ust + 80), (cx - hrx - 10, ust + 80)],
               _kar(r, 0.7), 6)
        if s != "kep":
            k.elips(cx, ust - 5, 20, 22, (225, 190, 70), 5)
    elif s in ("bere",):                              # bere: yana yatık, kenarsız yumuşak disk + tepede düğme
        pts = []
        for i in range(24):
            a = 2 * math.pi * i / 24
            x_, y_ = (hrx + 40) * math.cos(a), 62 * math.sin(a)
            c_, s_ = math.cos(math.radians(-9)), math.sin(math.radians(-9))
            pts.append((cx + 28 + x_ * c_ - y_ * s_, ust + 52 + x_ * s_ + y_ * c_))
        k.poly(pts, r)
        k.cizgi(_yay(cx + 28, ust + 60, hrx + 20, 40, 20, 160, 10), 5, _kar(r, 0.7))
        k.elips(cx + 40, ust - 12, 12, 16, _kar(r, 0.8), 4)
    elif s == "kask":                                 # kask: başı yanlara kadar saran kubbe, ortada şerit
        k.poly(_yay(cx, ust + 110, hrx + 34, 175, 180, 360, 18) + [(cx + hrx + 34, ust + 170), (cx - hrx - 34, ust + 170)],
               r)
        k.cizgi([(cx, ust - 62), (cx, ust + 60)], 26, _ac(r, 0.45))
        k.poly([(cx - hrx - 34, ust + 110), (cx + hrx + 34, ust + 110), (cx + hrx + 34, ust + 150),
                (cx - hrx - 34, ust + 150)], _kar(r, 0.75), 5, yumusak=False)
    elif s == "baret":                                # baret: kubbe + sırt + önde geniş siper
        k.poly(_yay(cx, ust + 70, hrx + 26, 140, 180, 360, 16), r)
        k.cizgi([(cx, ust - 66), (cx, ust + 60)], 18, _kar(r, 0.82))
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
    kol = _kar(ten, 0.9)
    if acik:
        for dx, dy, h in ((-40, -62, 46), (-14, -78, 52), (13, -78, 52), (39, -64, 44)):
            k.elips(x + dx * z, y + dy * z, 17 * z, h * z, ten, 6)
        t = 1 if sol else -1
        k.elips(x + t * 62 * z, y + 4 * z, 34 * z, 20 * z, ten, 6)
        k.poly([(x - 58 * z, y - 50 * z), (x + 58 * z, y - 50 * z), (x + 56 * z, y + 40 * z), (x, y + 62 * z),
                (x - 56 * z, y + 40 * z)], ten, 6)
        for dx in (-40, -14, 13, 39):
            k.elips(x + dx * z, y - 52 * z, 13 * z, 10 * z, ten, 0)
        k.cizgi(_yay(x, y + 6 * z, 30 * z, 18 * z, 20, 160, 8), 3, kol)
    else:
        k.poly([(x - 62 * z, y - 52 * z), (x + 62 * z, y - 52 * z), (x + 66 * z, y + 40 * z), (x - 66 * z, y + 40 * z)],
               ten, 7)
        for dx in (-36, -4, 28):
            k.cizgi(_yay(x + (dx + 15) * z, y - 52 * z, 16 * z, 14 * z, 180, 360, 6), 5)
        k.poly([(x - 66 * z, y - 6 * z), (x - 8 * z, y - 16 * z), (x - 2 * z, y + 10 * z), (x - 62 * z, y + 18 * z)],
               ten, 5)


def _kollar(k, tr, cx, hy, oy, omuz, poz, renk, hry=222):
    ten = tr["ten"]
    kk = _ac(renk, 0.35) if sum(renk) < 600 else _kar(renk, 0.85)
    _kol = k.kol
    k.kol = lambda pts, r, kal=110: _kol(pts, r, kal, kolluk=kk if pts[-1][1] < SH else None)  # noqa: E731
    sol = (cx - omuz + 40, oy + 95)
    sag = (cx + omuz - 40, oy + 95)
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
    elif poz == "saat":                         # kolundaki saate bakar: önkol göğüs önünde yatay
        k.kol(yan(sol, -1), renk, kal)
        el = (cx - 80, oy + 300)
        k.kol([sag, (sag[0] + 60, oy + 420), (cx + 60, oy + 330), (el[0] + 60, el[1])], renk, kal)
        k.poly([(cx - 10, oy + 285), (cx + 50, oy + 285), (cx + 50, oy + 345), (cx - 10, oy + 345)], (40, 40, 46), 5,
               yumusak=False)                                      # saat kayışı
        k.elips(cx + 20, oy + 315, 40, 40, (230, 200, 90), 6)
        k.elips(cx + 20, oy + 315, 28, 28, (250, 250, 245), 0)
        k.cizgi([(cx + 20, oy + 315), (cx + 20, oy + 295)], 5)
        k.cizgi([(cx + 20, oy + 315), (cx + 34, oy + 320)], 5)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.9)
    elif poz == "selfie":                       # selfie: kol yukarı uzanmış, telefon kendine dönük
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 300, hy - 150)
        k.kol([sag, (sag[0] + 120, oy + 120), (el[0], el[1] + 80)], renk, kal)
        k.poly([(el[0] - 70, el[1] - 120), (el[0] + 20, el[1] - 140), (el[0] + 50, el[1] + 20), (el[0] - 40, el[1] + 40)],
               (40, 40, 48), 7, yumusak=False)
        k.elips(el[0] - 20, el[1] - 100, 10, 10, (90, 90, 100), 0)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
    elif poz == "yuzuk":                        # evlilik teklifi: iki elle açık yüzük kutusunu öne uzatır
        el = (cx + 40, oy + 260)
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 40, oy + 380), (el[0] + s_ * 70, el[1] + 60)], renk, kal)
        k.poly([(el[0] - 90, el[1] - 20), (el[0] + 90, el[1] - 20), (el[0] + 90, el[1] + 60), (el[0] - 90, el[1] + 60)],
               (150, 30, 50), 6, yumusak=False)                    # kutu
        k.poly([(el[0] - 90, el[1] - 20), (el[0] + 90, el[1] - 20), (el[0] + 80, el[1] - 110), (el[0] - 80, el[1] - 110)],
               (170, 40, 60), 6, yumusak=False)                    # açık kapak
        k.elips(el[0], el[1] - 30, 34, 26, (230, 195, 80), 6)     # yüzük
        k.elips(el[0], el[1] - 30, 20, 14, (150, 30, 50), 0)
        k.elips(el[0], el[1] - 62, 16, 16, (210, 240, 255), 5)    # taş
        for s_ in (-1, 1):
            _el(k, el[0] + s_ * 80, el[1] + 40, ten, acik=False, buyuk=0.8)
    elif poz in ("mektup", "foto"):             # iki elle kâğıt (mektup) ya da eski fotoğraf tutup bakar
        el = (cx + 20, oy + 290)
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 30, oy + 420), (el[0] + s_ * 100, el[1] + 60)], renk, kal)
        if poz == "mektup":
            k.poly([(el[0] - 120, el[1] - 160), (el[0] + 120, el[1] - 150), (el[0] + 115, el[1] + 90),
                    (el[0] - 125, el[1] + 80)], (250, 246, 232), 6, yumusak=False)
            for i in range(5):
                k.cizgi([(el[0] - 90, el[1] - 115 + i * 38), (el[0] + 85 - (i % 2) * 40, el[1] - 112 + i * 38)], 5,
                        (90, 90, 150))
        else:
            k.poly([(el[0] - 115, el[1] - 150), (el[0] + 115, el[1] - 150), (el[0] + 115, el[1] + 90),
                    (el[0] - 115, el[1] + 90)], (245, 240, 225), 6, yumusak=False)
            k.poly([(el[0] - 95, el[1] - 130), (el[0] + 95, el[1] - 130), (el[0] + 95, el[1] + 30),
                    (el[0] - 95, el[1] + 30)], (175, 140, 100), 0, yumusak=False)        # sepya resim
            for dx in (-40, 40):
                k.elips(el[0] + dx, el[1] - 60, 24, 24, (130, 95, 65), 0)
                k.elips(el[0] + dx, el[1] + 10, 40, 30, (130, 95, 65), 0)
        for s_ in (-1, 1):
            _el(k, el[0] + s_ * 105, el[1] + 40, ten, acik=False, buyuk=0.8)
    elif poz == "mesaj":                        # telefonu iki eliyle göğüs önünde tutup mesajı okur
        el = (cx + 20, oy + 300)
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 30, oy + 420), (el[0] + s_ * 60, el[1] + 50)], renk, kal)
        k.poly([(el[0] - 60, el[1] - 110), (el[0] + 60, el[1] - 110), (el[0] + 60, el[1] + 70), (el[0] - 60, el[1] + 70)],
               (40, 40, 48), 7, yumusak=False)
        k.poly([(el[0] - 46, el[1] - 96), (el[0] + 46, el[1] - 96), (el[0] + 46, el[1] + 56), (el[0] - 46, el[1] + 56)],
               (150, 200, 240), 0, yumusak=False)                  # parlayan ekran
        for i in range(3):
            k.cizgi([(el[0] - 32, el[1] - 70 + i * 34), (el[0] + 32 - i * 14, el[1] - 70 + i * 34)], 7, (250, 250, 250))
        for s_ in (-1, 1):
            _el(k, el[0] + s_ * 62, el[1] + 40, ten, acik=False, buyuk=0.8)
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
    elif poz == "isaret":                       # yana işaret etme
        k.kol(yan(sol, -1), renk, kal)
        el = (sag[0] + 190, oy + 60)
        k.kol([sag, (sag[0] + 120, oy + 230), (el[0] - 50, el[1] + 30)], renk, kal)
        _kol([(el[0] + 20, el[1] - 20), (el[0] + 95, el[1] - 45)], ten, 34)
        _el(k, el[0], el[1], ten, acik=False)
    elif poz == "kavustur":                     # kollar göğüste bağlı
        k.kol([sol, (sol[0] - 30, oy + 300), (cx + 150, oy + 380)], renk, kal)
        k.kol([sag, (sag[0] + 30, oy + 290), (cx - 150, oy + 350)], renk, kal)
        _el(k, cx - 190, oy + 340, ten, acik=False, buyuk=0.8)
        _el(k, cx + 190, oy + 370, ten, acik=False, buyuk=0.8)
    elif poz == "yuz_kapa":                     # elleriyle yüzünü kapatır
        for s_, o in ((-1, sol), (1, sag)):
            el = (cx + s_ * 75, hy + 20)
            k.kol([o, (o[0] + s_ * 60, oy + 330), (el[0] + s_ * 30, el[1] + 110)], renk, kal)
            _el(k, el[0], el[1], ten, acik=True, sol=(s_ == -1))
    elif poz == "telefon":                      # telefonla konuşma
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 225, hy + 50)
        k.kol([sag, (sag[0] + 110, oy + 330), (el[0] + 20, el[1] + 90)], renk, kal)
        k.poly([(el[0] - 40, el[1] - 140), (el[0] + 30, el[1] - 150), (el[0] + 40, el[1] + 60), (el[0] - 30, el[1] + 70)],
               (40, 40, 48), 7, yumusak=False)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
    elif poz == "alkis":                        # alkış: eller göğüs önünde birleşik
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 40, oy + 360), (cx + s_ * 60, oy + 300)], renk, kal)
        _el(k, cx - 35, oy + 240, ten, acik=True, sol=True, buyuk=0.85)
        _el(k, cx + 35, oy + 230, ten, acik=True, buyuk=0.85)
    elif poz == "fikir":                        # aklına bir fikir geldi: parmak havada
        k.kol(yan(sol, -1), renk, kal)
        el = (sag[0] + 60, hy - 40)
        k.kol([sag, (sag[0] + 140, oy + 280), (el[0] + 10, el[1] + 80)], renk, kal)
        _kol([(el[0] - 20, el[1] - 40), (el[0] - 20, el[1] - 130)], ten, 34)
        _el(k, el[0], el[1], ten, acik=False)
    elif poz == "kasima":                       # kafa kaşıma
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 130, hy - hry + 10) if False else (cx + 140, hy - 190)
        k.kol([sag, (sag[0] + 170, oy + 120), (el[0] + 60, el[1] + 80)], renk, kal)
        _el(k, el[0], el[1], ten, acik=True, buyuk=0.9)
    elif poz == "sus":                          # parmak dudakta: sus
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 20, hy + 230)
        k.kol([sag, (sag[0] + 60, oy + 380), (el[0] + 40, el[1] + 90)], renk, kal)
        _kol([(el[0] - 20, el[1] - 40), (el[0] - 20, el[1] - 120)], ten, 32)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
    elif poz == "kapi_calma":                   # kapı çalma: yumruk yana, baş hizasında kapıya vurur
        k.kol(yan(sol, -1), renk, kal)
        k.poly([(cx + 400, hy - 260), (cx + 470, hy - 260), (cx + 470, oy + 900), (cx + 400, oy + 900)],
               (140, 90, 55), 8, yumusak=False)                                   # kapının kenarı
        k.elips(cx + 420, oy + 260, 16, 16, (220, 180, 70), 4)                     # kapı kolu
        el = (cx + 345, hy + 80)
        k.kol([sag, (sag[0] + 170, oy + 220), (el[0] - 40, el[1] + 60)], renk, kal)
        _el(k, el[0], el[1], ten, acik=False)
        for dy in (-55, 0, 55):                                                    # vuruş çizgileri
            k.cizgi([(el[0] + 30, el[1] + dy), (el[0] + 52, el[1] + dy * 1.3)], 6, (90, 80, 80))
    elif poz == "supurme":                      # süpürme: iki elle çapraz tutulan süpürge, fırçası yerde
        ust_ = (cx - 60, oy + 200)
        alt_ = (cx + 230, oy + 760)
        k.cizgi([ust_, alt_], 22, (150, 105, 60))                                  # sap
        k.poly([(alt_[0] - 70, alt_[1] - 10), (alt_[0] + 60, alt_[1] - 40), (alt_[0] + 110, alt_[1] + 70),
                (alt_[0] - 60, alt_[1] + 110)], (225, 190, 90), 7)                 # fırça
        for i in range(5):
            k.cizgi([(alt_[0] - 40 + i * 30, alt_[1] + 10 - i * 6), (alt_[0] - 30 + i * 32, alt_[1] + 90 - i * 6)], 4,
                    (170, 135, 60))
        e1 = (ust_[0] + 50, ust_[1] + 95)
        e2 = (ust_[0] + 160, ust_[1] + 305)
        k.kol([sol, (sol[0] - 20, oy + 220), (e1[0] - 30, e1[1] + 60)], renk, kal)
        k.kol([sag, (sag[0] + 60, oy + 330), (e2[0] + 40, e2[1] + 70)], renk, kal)
        _el(k, e1[0], e1[1], ten, acik=False, buyuk=0.8)
        _el(k, e2[0], e2[1], ten, acik=False, buyuk=0.8)
    elif poz == "yazma":                        # yazı yazma / imza: sol elde kâğıt altlığı, sağ elde kalem
        el = (cx - 30, oy + 300)
        k.kol([sol, (sol[0] - 40, oy + 420), (el[0] - 120, el[1] + 60)], renk, kal)
        k.poly([(el[0] - 150, el[1] - 120), (el[0] + 120, el[1] - 120), (el[0] + 120, el[1] + 90),
                (el[0] - 150, el[1] + 90)], (150, 110, 70), 7, yumusak=False)          # altlık
        k.poly([(el[0] - 130, el[1] - 100), (el[0] + 100, el[1] - 100), (el[0] + 100, el[1] + 75),
                (el[0] - 130, el[1] + 75)], (250, 248, 240), 4, yumusak=False)         # kâğıt
        for i in range(4):
            y_ = el[1] - 70 + i * 34
            k.cizgi([(el[0] - 110, y_), (el[0] + (80 if i < 3 else 0), y_)], 4, (150, 150, 165))
        _el(k, el[0] - 140, el[1] + 30, ten, acik=False, buyuk=0.8)
        pe = (el[0] + 40, el[1] + 20)
        k.kol([sag, (sag[0] + 50, oy + 430), (pe[0] + 60, pe[1] + 70)], renk, kal)
        k.cizgi([(pe[0] - 10, pe[1] - 10), (pe[0] + 40, pe[1] - 80)], 12, (40, 60, 160))   # kalem
        _el(k, pe[0] + 20, pe[1] + 10, ten, acik=False, buyuk=0.8)
    elif poz == "kitap":                        # kitap okuma: iki elle göğüs önünde açık kitap
        el = (cx + 10, oy + 290)
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 30, oy + 420), (el[0] + s_ * 120, el[1] + 60)], renk, kal)
        k.poly([(el[0] - 170, el[1] - 110), (el[0], el[1] - 80), (el[0] + 170, el[1] - 110), (el[0] + 170, el[1] + 80),
                (el[0], el[1] + 110), (el[0] - 170, el[1] + 80)], (120, 60, 45), 7, yumusak=False)
        k.poly([(el[0] - 155, el[1] - 115), (el[0] - 4, el[1] - 88), (el[0] - 4, el[1] + 96), (el[0] - 155, el[1] + 70)],
               (250, 244, 225), 5, yumusak=False)
        k.poly([(el[0] + 4, el[1] - 88), (el[0] + 155, el[1] - 115), (el[0] + 155, el[1] + 70), (el[0] + 4, el[1] + 96)],
               (250, 244, 225), 5, yumusak=False)
        for i in range(4):
            y_ = el[1] - 60 + i * 36
            k.cizgi([(el[0] - 130, y_), (el[0] - 30, y_ + 12)], 4, (150, 145, 150))
            k.cizgi([(el[0] + 30, y_ + 12), (el[0] + 130, y_)], 4, (150, 145, 150))
        for s_ in (-1, 1):
            _el(k, el[0] + s_ * 160, el[1] + 40, ten, acik=False, buyuk=0.8)
    elif poz == "para_sayma":                   # para sayma: iki elle göğüs önünde yelpaze gibi açılmış banknotlar
        el = (cx + 10, oy + 300)
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 30, oy + 420), (el[0] + s_ * 70, el[1] + 60)], renk, kal)
        for j, a in enumerate((-30, -15, 0, 15, 30)):
            r_ = math.radians(a - 90)
            u_ = (math.cos(r_), math.sin(r_))
            v_ = (-u_[1], u_[0])
            p0 = (el[0] + u_[0] * 20, el[1] + u_[1] * 20)
            pts = [(p0[0] + v_[0] * s1 * 42 + u_[0] * s2 * 150, p0[1] + v_[1] * s1 * 42 + u_[1] * s2 * 150)
                   for s1, s2 in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
            k.poly(pts, (110, 175, 105) if j % 2 == 0 else (125, 190, 120), 5, yumusak=False)
            mx_ = (pts[0][0] + pts[2][0]) / 2
            my_ = (pts[0][1] + pts[2][1]) / 2
            k.elips(mx_, my_, 16, 16, (90, 150, 85), 3)
        for s_ in (-1, 1):
            _el(k, el[0] + s_ * 72, el[1] + 40, ten, acik=False, buyuk=0.8)
    elif poz == "yemek":                        # yemek: sol elde tabak, sağ elde ağza giden kaşık
        tab = (cx - 60, oy + 330)
        k.kol([sol, (sol[0] - 40, oy + 380), (tab[0] - 60, tab[1] + 30)], renk, kal)
        k.elips(tab[0], tab[1], 130, 34, (245, 245, 240), 7)
        k.elips(tab[0], tab[1] - 8, 85, 20, (230, 160, 70), 0)                    # tabakta yemek
        _el(k, tab[0] - 95, tab[1] + 20, ten, acik=False, buyuk=0.8)
        el = (cx + 70, hy + 250)
        k.kol([sag, (sag[0] + 80, oy + 360), (el[0] + 50, el[1] + 90)], renk, kal)
        k.cizgi([(el[0] - 10, el[1] - 10), (el[0] - 60, el[1] - 70)], 9, (190, 190, 200))       # kaşık sapı
        k.elips(el[0] - 70, el[1] - 82, 20, 14, (200, 200, 210), 4)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
    elif poz == "icme":                         # içme: sağ elde ağza götürülen kupa, buhar
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 75, hy + 255)
        k.kol([sag, (sag[0] + 80, oy + 360), (el[0] + 50, el[1] + 90)], renk, kal)
        k.poly([(el[0] - 110, el[1] - 110), (el[0] - 5, el[1] - 110), (el[0] - 15, el[1] + 20), (el[0] - 100, el[1] + 20)],
               (200, 70, 60), 7, yumusak=False)                                   # kupa
        k.elips(el[0] - 57, el[1] - 110, 52, 13, (90, 50, 30), 0)                  # içindeki kahve
        for j in range(3):
            k.cizgi([(el[0] - 85 + j * 25, el[1] - 135), (el[0] - 75 + j * 25, el[1] - 185), (el[0] - 87 + j * 25, el[1] - 235)],
                    5, (235, 235, 235))
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
    elif poz == "besleme":                      # kuş besleme: sol elde yarım simit, sağ el öne uzanıp kırıntı atar
        sim = (cx - 150, oy + 330)
        k.kol([sol, (sol[0] - 40, oy + 380), (sim[0] - 10, sim[1] + 50)], renk, kal)
        k.elips(sim[0], sim[1] - 30, 70, 56, (200, 130, 60), 9)                    # simit
        k.elips(sim[0], sim[1] - 30, 26, 20, (250, 245, 235), 0)
        for dx, dy in ((-40, -60), (0, -78), (40, -60), (-55, -20), (52, -24)):
            k.elips(sim[0] + dx, sim[1] + dy, 6, 4, (245, 240, 230), 0)              # susamlar
        _el(k, sim[0], sim[1], ten, acik=False, buyuk=0.85)
        el = (cx + 260, oy + 300)
        k.kol([sag, (sag[0] + 120, oy + 260), (el[0] - 30, el[1] - 10)], renk, kal)
        _el(k, el[0], el[1], ten, acik=True, buyuk=0.85)
        for j, (dx, dy) in enumerate(((40, 60), (75, 120), (20, 150), (90, 190), (55, 230))):
            k.elips(el[0] + dx, el[1] + dy, 9, 7, (215, 160, 90), 3)               # düşen kırıntılar
    elif poz == "gozyasi_silme":                # gözyaşı silme: sağ elde beyaz mendil gözün altında, sol kol göğsünde
        el = (cx + 175, hy + 40)
        k.kol([sag, (sag[0] + 110, oy + 200), (el[0] + 60, el[1] + 110)], renk, kal)
        k.poly([(el[0] - 70, el[1] - 40), (el[0] + 30, el[1] - 55), (el[0] + 45, el[1] + 30), (el[0] - 50, el[1] + 45)],
               (250, 250, 250), 5)                                                             # mendil
        k.cizgi([(el[0] - 40, el[1] + 45), (el[0] - 60, el[1] + 110)], 5, (230, 230, 235))
        _el(k, el[0] + 20, el[1] + 40, ten, acik=False, buyuk=0.8)
        el2 = (cx - 40, oy + 250)
        k.kol([sol, (sol[0] - 40, oy + 280), (el2[0] - 40, el2[1] + 20)], renk, kal)
        _el(k, el2[0], el2[1], ten, acik=True, buyuk=0.8)
    elif poz == "bebek_tutma":                  # bebek tutma: iki kol önde beşik gibi, kundaklı bebek (açık mavi battaniye, küçük yüz, uyuyan gözler)
        el = (cx + 170, oy + 420)
        el2 = (cx - 180, oy + 420)
        k.kol([sag, (sag[0] + 60, oy + 380), (el[0], el[1])], renk, kal)
        bx, by = cx + 10, oy + 300
        k.elips(bx, by, 250, 125, (190, 215, 240), 8)                                                  # kundak
        k.elips(bx - 140, by - 25, 82, 78, (250, 220, 195), 6)                                         # bebek yüzü
        k.elips(bx - 140, by - 85, 70, 30, (190, 215, 240), 0)                                         # başlık
        for dx in (-22, 18):
            k.cizgi([(bx - 140 + dx * 1.3 - 12, by - 28), (bx - 140 + dx * 1.3 + 10, by - 22)], 6, (60, 45, 40))       # uyuyan gözler
        k.elips(bx - 140, by + 18, 11, 7, (220, 130, 130), 0)                                           # ağız
        k.elips(bx - 108, by - 2, 14, 10, (250, 180, 180), 0)                                           # yanak
        for j in range(3):
            k.cizgi([(bx - 20 + j * 65, by - 80), (bx + 5 + j * 65, by + 90)], 5, (165, 195, 225))      # battaniye kıvrımları
        k.kol([sol, (sol[0] - 50, oy + 380), (el2[0], el2[1])], renk, kal)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        _el(k, el2[0], el2[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "top_sektirme":                 # basketbol topu sektirme: sağ el aşağıda açık, altında turuncu top, yerde sekme çizgileri
        el = (cx + 250, oy + 430)
        k.kol([sag, (sag[0] + 120, oy + 260), (el[0], el[1])], renk, kal)
        k.kol(yan(sol, -1), renk, kal)
        bx, by = el[0] + 10, oy + 650
        k.elips(bx, by, 95, 95, (230, 120, 40), 8)                                                     # top
        k.cizgi([(bx - 95, by), (bx + 95, by)], 6, (60, 30, 20))
        k.cizgi([(bx, by - 95), (bx, by + 95)], 6, (60, 30, 20))
        k.cizgi([(bx - 65, by - 70), (bx - 30, by), (bx - 65, by + 70)], 5, (60, 30, 20))
        k.cizgi([(bx + 65, by - 70), (bx + 30, by), (bx + 65, by + 70)], 5, (60, 30, 20))
        for dx in (-90, 0, 90):                                                                          # sekme çizgileri
            k.cizgi([(bx + dx, by + 120), (bx + dx * 1.4, by + 170)], 7, (120, 120, 120))
        _el(k, el[0], el[1], ten, acik=True, buyuk=0.85)
    elif poz == "ucurtma_ucurma":               # uçurtma uçurma: sağ el havada makarayı tutar, ip yukarıda dalgalanan renkli baklava uçurtmaya gider
        el = (cx + 260, oy - 260)
        k.kol([sag, (sag[0] + 120, oy - 40), (el[0], el[1])], renk, kal)
        k.kol([sol, (sol[0] - 60, oy + 200), (cx - 90, oy + 320)], renk, kal)
        ux, uy = cx + 360, oy - 640
        pts = [(el[0] + (ux - el[0]) * u_ + 50 * math.sin(u_ * 6 + 2.0) * u_, el[1] + (uy + 130 - el[1]) * u_) for u_ in [j / 20 for j in range(21)]]
        k.cizgi(pts, 5, (90, 90, 90))                                                                    # ip
        k.poly([(ux, uy - 150), (ux + 110, uy), (ux, uy + 130), (ux - 110, uy)], (230, 70, 70), 8, yumusak=False)   # uçurtma
        k.poly([(ux, uy - 150), (ux + 110, uy), (ux, uy)], (250, 200, 60), 0, yumusak=False)
        k.poly([(ux, uy + 130), (ux - 110, uy), (ux, uy)], (70, 140, 220), 0, yumusak=False)
        k.cizgi([(ux, uy - 150), (ux, uy + 130)], 5, (60, 40, 30))
        k.cizgi([(ux - 110, uy), (ux + 110, uy)], 5, (60, 40, 30))
        kuyruk = [(ux + 20 * math.sin(j * 0.9 + 2.8), uy + 130 + j * 45) for j in range(8)]
        k.cizgi(kuyruk, 5, (90, 90, 90))                                                                 # kuyruk
        for j in (2, 4, 6):
            k.poly([(kuyruk[j][0] - 22, kuyruk[j][1] - 12), (kuyruk[j][0] + 22, kuyruk[j][1] + 12), (kuyruk[j][0] + 22, kuyruk[j][1] - 12),
                    (kuyruk[j][0] - 22, kuyruk[j][1] + 12)], (230, 70, 70) if j % 4 else (70, 140, 220), 0, yumusak=False)
        k.elips(el[0], el[1] + 40, 36, 30, (150, 100, 60), 5)                                            # makara
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        _el(k, cx - 90, oy + 320, ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "ip_atlama":                    # ip atlama: iki elde sap, ip başın üstünden kavis çizer, ayak altında toz çizgileri
        el, el2 = (cx + 330, oy + 300), (cx - 330, oy + 300)
        k.kol([sag, (sag[0] + 130, oy + 240), (el[0], el[1])], renk, kal)
        k.kol([sol, (sol[0] - 130, oy + 240), (el2[0], el2[1])], renk, kal)
        tepe = oy - 860
        pts = [(cx - math.cos(math.pi * u_) * 330 * (1 + 0.12 * math.sin(math.pi * u_)),
                el[1] - math.sin(math.pi * u_) ** 0.45 * (el[1] - tepe)) for u_ in [j / 24 for j in range(25)]]
        k.cizgi(pts, 13, (200, 60, 70))                                                                  # ip
        for e_ in (el, el2):
            k.poly([(e_[0] - 16, e_[1] - 40), (e_[0] + 16, e_[1] - 40), (e_[0] + 16, e_[1] + 50), (e_[0] - 16, e_[1] + 50)], (240, 200, 60), 5, yumusak=False)   # saplar
        for dx in (-170, -60, 60, 170):                                                                  # zıplama çizgileri
            k.cizgi([(cx + dx, oy + 860), (cx + dx * 1.25, oy + 920)], 7, (120, 120, 120))
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        _el(k, el2[0], el2[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "fotograf_cekme":               # fotoğraf çekme: iki elle öne tutulan fotoğraf makinesi, objektif karşıya bakar, flaş parlar
        kx, ky = cx + 250, oy + 60
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 30 + 60, oy + 200), (kx + s_ * 120, ky + 60)], renk, kal)
        k.poly([(kx - 150, ky - 80), (kx + 150, ky - 80), (kx + 150, ky + 110), (kx - 150, ky + 110)], (45, 45, 52), 8, yumusak=False)   # gövde
        k.poly([(kx - 120, ky - 80), (kx - 40, ky - 80), (kx - 50, ky - 125), (kx - 110, ky - 125)], (45, 45, 52), 6, yumusak=False)    # vizör
        k.poly([(kx + 70, ky - 80), (kx + 130, ky - 80), (kx + 125, ky - 105), (kx + 75, ky - 105)], (200, 60, 60), 5, yumusak=False)   # deklanşör
        k.elips(kx + 10, ky + 15, 78, 78, (25, 25, 30), 8)                                               # objektif
        k.elips(kx + 10, ky + 15, 52, 52, (80, 130, 190), 0)
        k.elips(kx - 8, ky - 3, 16, 16, (220, 240, 255), 0)
        k.poly([(kx - 140, ky - 70), (kx - 95, ky - 70), (kx - 95, ky - 40), (kx - 140, ky - 40)], (250, 245, 200), 0, yumusak=False)  # flaş
        for j in range(8):                                                                                # flaş parlaması
            a_ = j * math.pi / 4
            k.cizgi([(kx - 118 + math.cos(a_) * 45, ky - 55 + math.sin(a_) * 45),
                     (kx - 118 + math.cos(a_) * 95, ky - 55 + math.sin(a_) * 95)], 9, (255, 250, 190))
        _el(k, kx - 120, ky + 60, ten, acik=False, sol=True, buyuk=0.8)
        _el(k, kx + 120, ky + 60, ten, acik=False, buyuk=0.8)
    elif poz == "sulama":                       # çiçek sulama: sağ elde eğik yeşil kova, ağzından süzülen damlalar, yerde saksıda çiçek
        el = (cx + 110, oy + 160)
        k.kol([sag, (sag[0] + 80, oy + 220), (el[0], el[1])], renk, kal)
        kx, ky = el[0] + 30, el[1] + 10
        k.poly([(kx - 110, ky - 110), (kx + 90, ky - 60), (kx + 65, ky + 110), (kx - 130, ky + 60)], (90, 175, 105), 9)   # gövde
        k.cizgi([(kx - 95, ky - 120), (kx - 30, ky - 200), (kx + 70, ky - 75)], 16, (60, 140, 80))                     # sap
        k.poly([(kx + 70, ky - 10), (kx + 230, ky + 70), (kx + 235, ky + 100), (kx + 60, ky + 50)], (90, 175, 105), 8)    # emzik
        k.elips(kx + 245, ky + 88, 32, 44, (60, 140, 80), 7)                                                          # süzgeç
        for j in range(4):
            k.elips(kx + 240 + (j % 3 - 1) * 22, ky + 150 + j * 42, 13, 22, (110, 180, 245), 0)                      # damlalar
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        px, py = kx + 240, oy + 640
        k.poly([(px - 100, py - 80), (px + 100, py - 80), (px + 75, py + 70), (px - 75, py + 70)], (190, 110, 70), 8)    # saksı
        k.cizgi([(px - 110, py - 80), (px + 110, py - 80)], 22, (160, 90, 55))
        k.cizgi([(px, py - 90), (px, py - 150)], 12, (70, 150, 70))
        for a_ in (-1, 1):
            k.elips(px + a_ * 50, py - 115, 46, 20, (90, 180, 80), 5)                                                 # yapraklar
        for j in range(6):
            aa = j * math.pi / 3
            k.elips(px + int(math.cos(aa) * 38), py - 185 + int(math.sin(aa) * 38), 27, 27, (240, 120, 150), 5)      # taç yaprak
        k.elips(px, py - 185, 25, 25, (250, 210, 70), 0)
        el2 = (cx - 170, oy + 420)
        k.kol([sol, (sol[0] - 50, oy + 300), (el2[0], el2[1])], renk, kal)
        _el(k, el2[0], el2[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "sarki_soyleme":                # şarkı söyleme: sağ elde ağzına tutulan mikrofon, sol kol açık, havada uçuşan notalar
        el = (cx + 110, oy + 50)
        k.kol([sag, (sag[0] + 110, oy + 220), (el[0], el[1])], renk, kal)
        k.cizgi([(el[0] - 10, el[1] + 20), (el[0] - 50, el[1] - 60)], 18, (40, 40, 45))                 # mikrofon sapı
        k.elips(el[0] - 60, el[1] - 85, 34, 34, (160, 160, 170), 7)                                      # mikrofon başı
        for j in range(3):
            k.cizgi([(el[0] - 85, el[1] - 95 + j * 14), (el[0] - 35, el[1] - 95 + j * 14)], 3, (110, 110, 120))
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        el2 = (cx - 300, oy + 60)
        k.kol([sol, (sol[0] - 120, oy + 150), (el2[0], el2[1])], renk, kal)
        _el(k, el2[0], el2[1], ten, acik=True, sol=True, buyuk=0.8)
        for nx, ny, rn in ((cx + 260, oy - 260, (200, 60, 120)), (cx + 380, oy - 120, (60, 120, 200)), (cx - 330, oy - 230, (230, 150, 40))):
            k.elips(nx, ny, 26, 20, rn, 5)                                                                 # notalar
            k.cizgi([(nx + 22, ny), (nx + 22, ny - 90)], 8, rn)
            k.cizgi([(nx + 22, ny - 90), (nx + 60, ny - 65)], 8, rn)
    elif poz == "balik_tutma":                  # balık tutma: iki elle tutulan uzun olta, ucundan sarkan misina, kırmızı-beyaz şamandıra, makara
        el = (cx + 120, oy + 360)
        el2 = (cx + 20, oy + 420)
        k.kol([sag, (sag[0] + 40, oy + 330), (el[0], el[1])], renk, kal)
        k.kol([sol, (sol[0] - 20, oy + 380), (el2[0], el2[1])], renk, kal)
        uc = (cx + 470, oy - 160)
        k.cizgi([(el2[0] - 40, el2[1] + 40), uc], 13, (120, 80, 45))                                  # olta kamışı
        k.elips(el[0] + 20, el[1] + 30, 26, 26, (170, 170, 180), 5)                                   # makara
        sal = 0
        k.cizgi([uc, (uc[0] + 20, oy + 520 + sal)], 3, (235, 235, 240))                               # misina
        sx, sy = uc[0] + 20, oy + 520 + sal
        k.elips(sx, sy, 20, 22, (220, 50, 50), 4)                                                     # şamandıra
        k.poly([(sx - 20, sy), (sx + 20, sy), (sx + 14, sy + 16), (sx - 14, sy + 16)], (250, 250, 250), 3, yumusak=False)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        _el(k, el2[0], el2[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "resim_yapma":                  # resim yapma: sağda şövale ve tuval (güneşli tepe resmi), sağ elde fırça; sol elde boya paleti
        tx, ty = cx + 255, oy + 120
        for a_, b_ in (((tx - 40, ty + 420), (tx + 20, ty - 60)), ((tx + 200, ty + 420), (tx + 140, ty - 60)), ((tx + 80, ty + 430), (tx + 80, ty + 40))):
            k.cizgi([a_, b_], 14, (140, 95, 55))                                                         # şövale ayakları
        k.poly([(tx - 30, ty - 40), (tx + 190, ty - 40), (tx + 190, ty + 230), (tx - 30, ty + 230)], (250, 248, 240), 7, yumusak=False)
        k.poly([(tx - 20, ty + 220), (tx + 40, ty + 120), (tx + 110, ty + 170), (tx + 180, ty + 100), (tx + 180, ty + 220)],
               (110, 180, 100), 0, yumusak=False)                                                        # resimdeki tepe
        k.elips(tx + 130, ty + 30, 28, 28, (250, 200, 60), 0)                                            # resimdeki güneş
        el = (cx + 200, oy + 260)
        k.kol([sag, (sag[0] + 70, oy + 240), (el[0], el[1])], renk, kal)
        k.cizgi([(el[0] + 5, el[1] - 5), (el[0] + 90, el[1] - 80)], 9, (180, 130, 70))                    # fırça
        k.elips(el[0] + 95, el[1] - 85, 12, 12, (220, 60, 60), 0)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.8)
        el2 = (cx - 210, oy + 330)
        k.kol([sol, (sol[0] - 70, oy + 290), (el2[0], el2[1])], renk, kal)
        k.elips(el2[0] - 60, el2[1] - 20, 120, 80, (215, 175, 120), 7)                                   # palet
        for j, rn in enumerate(((220, 60, 60), (250, 200, 60), (70, 130, 220), (90, 170, 90), (250, 250, 250))):
            k.elips(el2[0] - 140 + j * 38, el2[1] - 50 + (j % 2) * 30, 15, 13, rn, 0)
        _el(k, el2[0], el2[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "yemek_pisirme":                # yemek pişirme: sağ elde tava, havada dönen omlet/krep, tütmekte buhar; sol elde spatula
        el = (cx + 150, oy + 330)
        k.kol([sag, (sag[0] + 80, oy + 260), (el[0], el[1])], renk, kal)
        k.cizgi([(el[0] - 10, el[1] + 5), (el[0] + 70, el[1] - 20)], 16, (40, 40, 45))                 # tava sapı
        k.elips(el[0] + 160, el[1] - 40, 110, 36, (55, 55, 60), 9)                                       # tava
        k.elips(el[0] + 160, el[1] - 210, 66, 24, (250, 215, 110), 6)                                    # havada krep
        for j in range(3):
            x0 = el[0] + 105 + j * 55
            k.cizgi([(x0, el[1] - 90), (x0 + 15, el[1] - 120), (x0 - 5, el[1] - 150)], 6, (235, 235, 240))  # buhar
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
        el2 = (cx - 200, oy + 300)
        k.kol([sol, (sol[0] - 70, oy + 260), (el2[0], el2[1])], renk, kal)
        k.cizgi([(el2[0], el2[1]), (el2[0] - 40, el2[1] - 170)], 10, (120, 80, 50))                      # spatula
        k.poly([(el2[0] - 75, el2[1] - 170), (el2[0] - 5, el2[1] - 170), (el2[0] - 15, el2[1] - 250), (el2[0] - 65, el2[1] - 250)],
               (200, 200, 205), 5, yumusak=False)
        _el(k, el2[0], el2[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "baston":                       # bastona dayanma: sağ elde kıvrık saplı ahşap baston yere değer, sol el belde
        el = (cx + 300, oy + 420)
        k.kol([sag, (sag[0] + 80, oy + 230), (el[0] - 5, el[1] - 20)], renk, kal)
        k.cizgi([(el[0] + 5, el[1] - 20), (el[0] + 30, SH + 60)], 30, (110, 70, 40))                 # baston gövdesi
        k.cizgi([(el[0] - 60, el[1] - 40), (el[0] - 40, el[1] - 85), (el[0] + 10, el[1] - 90), (el[0] + 20, el[1] - 30)],
                30, (110, 70, 40))                                                                    # kıvrık sap
        k.elips(el[0] + 30, SH + 60, 16, 10, (40, 40, 45), 0)
        _el(k, el[0], el[1] - 40, ten, acik=False, buyuk=0.85)
        bel = (cx - 150, oy + 380)
        k.kol([sol, (sol[0] - 70, oy + 250), (bel[0], bel[1])], renk, kal)
        _el(k, bel[0], bel[1], ten, acik=False, sol=True, buyuk=0.8)
    elif poz == "semsiye_tutma":                # şemsiye tutma: sağ elde başın üstüne kaldırılmış renkli açık şemsiye
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 200, oy + 120)
        k.kol([sag, (sag[0] + 90, oy + 260), (el[0] + 10, el[1] + 80)], renk, kal)
        ux, uy = cx + 60, hy - 330
        k.cizgi([(el[0], el[1] + 60), (ux, uy)], 12, (60, 50, 45))                                # sap
        k.cizgi([(el[0], el[1] + 60), (el[0] - 10, el[1] + 110), (el[0] - 45, el[1] + 115)], 12, (60, 50, 45))
        ren = (215, 50, 55)
        pts = [(ux - 360, uy + 150)]
        for j in range(21):
            a_ = math.pi + j * math.pi / 20
            pts.append((ux + math.cos(a_) * 360, uy + 150 + math.sin(a_) * 230))
        for j in range(3, -1, -1):                                                                 # dalgalı alt kenar
            pts.append((ux - 360 + j * 180 + 90, uy + 185))
            pts.append((ux - 360 + j * 180, uy + 150))
        k.poly(pts, ren, 8)
        for dx in (-180, 0, 180):
            k.cizgi([(ux, uy - 80), (ux + dx, uy + 165)], 5, _kar(ren, 0.75))
        k.elips(ux, uy - 85, 14, 14, (60, 50, 45), 0)
        _el(k, el[0], el[1] + 60, ten, acik=False, buyuk=0.85)
    elif poz == "gitar_calma":                  # gitar çalma: göğüs önünde çapraz akustik gitar, sol el sapta, sağ el tellerde, notalar
        gx, gy = cx - 10, oy + 360
        k.cizgi([(gx + 60, gy - 30), (gx - 330, gy - 250)], 34, (110, 70, 40))                   # sap
        for j in range(5):
            px, py = gx - 120 - j * 45, gy - 130 - j * 25
            k.cizgi([(px - 4, py - 16), (px + 4, py + 16)], 4, (220, 210, 190))
        k.poly([(gx - 360, gy - 270), (gx - 320, gy - 290), (gx - 300, gy - 240), (gx - 340, gy - 225)], (90, 55, 30), 5)
        k.elips(gx + 40, gy + 30, 150, 125, (205, 140, 70), 8)                                     # gövde
        k.elips(gx + 150, gy + 70, 120, 105, (205, 140, 70), 8)
        k.elips(gx + 60, gy + 30, 42, 42, (60, 40, 25), 0)                                         # ses deliği
        for j in range(3):
            k.cizgi([(gx - 330 + j * 4, gy - 252 + j * 8), (gx + 190, gy + 75 + j * 8)], 2, (235, 230, 215))   # teller
        k.kol([sol, (sol[0] - 80, oy + 260), (gx - 230, gy - 170)], renk, kal)
        _el(k, gx - 230, gy - 180, ten, acik=False, sol=True, buyuk=0.8)
        k.kol([sag, (sag[0] + 60, oy + 340), (gx + 60, gy + 20)], renk, kal)
        _el(k, gx + 60, gy + 10, ten, acik=False, buyuk=0.8)
        for j, (nx, ny) in enumerate(((cx + 260, hy - 120), (cx + 330, hy - 230), (cx + 220, hy - 300))):   # notalar
            k.elips(nx, ny, 20, 15, (40, 40, 50), 0)
            k.cizgi([(nx + 16, ny), (nx + 16, ny - 70)], 6, (40, 40, 50))
            k.cizgi([(nx + 16, ny - 70), (nx + 40, ny - 48)], 7, (40, 40, 50))
    elif poz == "mesaj_yazma":                  # mesaj yazma: iki elle göğüs önünde tutulan telefon, ekran ışığı, "yazıyor..." balonu
        tx, ty = cx + 20, oy + 260
        for s_, o in ((-1, sol), (1, sag)):
            k.kol([o, (o[0] + s_ * 30, oy + 380), (tx + s_ * 55, ty + 60)], renk, kal)
        k.poly([(tx - 70, ty - 110), (tx + 70, ty - 110), (tx + 70, ty + 110), (tx - 70, ty + 110)], (40, 40, 48), 8, yumusak=False)
        k.poly([(tx - 56, ty - 92), (tx + 56, ty - 92), (tx + 56, ty + 92), (tx - 56, ty + 92)], (170, 215, 250), 0, yumusak=False)
        for j in range(3):                                                              # ekrandaki mesaj satırları
            k.cizgi([(tx - 40 + (j % 2) * 20, ty - 60 + j * 34), (tx + 20 + (j % 2) * 20, ty - 60 + j * 34)], 10,
                    (255, 255, 255) if j % 2 else (120, 200, 140))
        _el(k, tx - 55, ty + 60, ten, acik=False, sol=True, buyuk=0.8)
        _el(k, tx + 55, ty + 60, ten, acik=False, buyuk=0.8)
        bx, by = cx + 250, hy - 230                                                     # "yazıyor..." balonu
        k.elips(bx, by, 95, 55, (255, 255, 255), 6)
        k.poly([(bx - 60, by + 35), (bx - 95, by + 85), (bx - 25, by + 48)], (255, 255, 255), 5)
        for j in range(3):
            k.elips(bx - 40 + j * 40, by, 13, 13, (130, 130, 140), 0)
    elif poz == "cicek_verme":                  # çiçek verme: iki elle öne uzatılan, kağıda sarılı renkli buket
        bx, by = cx + 230, oy + 230
        k.kol([sag, (sag[0] + 120, oy + 300), (bx + 10, by + 150)], renk, kal)
        k.kol([sol, (sol[0] + 40, oy + 330), (bx - 40, by + 170)], renk, kal)
        for dx, dy in ((-60, -40), (0, -70), (60, -40), (-30, 0), (30, 0)):           # saplar
            k.cizgi([(bx + dx * 0.3, by + 160), (bx + dx, by + dy)], 7, (70, 150, 70))
        k.poly([(bx - 95, by - 10), (bx + 95, by - 10), (bx + 20, by + 230), (bx - 20, by + 230)],
               (245, 235, 215), 6, yumusak=False)                                         # kağıt
        for j, (dx, dy) in enumerate(((-60, -40), (0, -70), (60, -40), (-30, -5), (30, -5))):
            ren = [(230, 60, 80), (250, 200, 60), (240, 120, 170), (200, 80, 200), (250, 130, 60)][j]
            for a_ in range(5):                                                         # beş yapraklı çiçek
                aa = a_ * 2 * math.pi / 5
                k.elips(bx + dx + math.cos(aa) * 30, by + dy + math.sin(aa) * 30, 25, 25, ren, 0)
            k.elips(bx + dx, by + dy, 17, 17, (255, 230, 120), 0)
        k.cizgi([(bx - 50, by + 120), (bx + 50, by + 120)], 12, (220, 60, 90))           # kurdele
        _el(k, bx + 10, by + 150, ten, acik=False, buyuk=0.85)
        _el(k, bx - 40, by + 170, ten, acik=False, buyuk=0.8)
    elif poz == "valiz_cekme":                  # yola çıkış: sağ elde arkadan çekilen tekerlekli valiz, sol kol yanda
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 250, oy + 420)
        k.kol([sag, (sag[0] + 90, oy + 250), (el[0] - 10, el[1] - 20)], renk, kal)
        vx, vy = cx + 330, oy + 560
        k.cizgi([(el[0], el[1]), (vx + 10, vy - 160)], 12, (60, 60, 70))                 # çekme kolu
        k.poly([(vx - 80, vy - 160), (vx + 110, vy - 190), (vx + 150, vy + 240), (vx - 40, vy + 270)],
               (170, 60, 70), 7, yumusak=False)                                           # valiz gövdesi
        for j in range(3):
            k.cizgi([(vx - 50 + j * 60, vy - 165 - j * 9), (vx - 10 + j * 60, vy + 255 - j * 9)], 5, (140, 45, 55))
        for dx in (-25, 115):
            k.elips(vx + dx, vy + 270 - (dx + 25) * 0.2, 20, 20, (40, 40, 45), 5)            # tekerlekler
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
    elif poz == "mum_ufleme":                   # doğum günü: iki elle tutulan pasta, yanan mumlar, üflenen hava çizgileri
        pas = (cx, oy + 330)
        for s_ in (-1, 1):
            k.kol([sol if s_ < 0 else sag, (cx + s_ * 200, oy + 380), (pas[0] + s_ * 150, pas[1] + 60)], renk, kal)
        k.poly([(pas[0] - 170, pas[1] - 60), (pas[0] + 170, pas[1] - 60), (pas[0] + 170, pas[1] + 70), (pas[0] - 170, pas[1] + 70)],
               (245, 220, 230), 7, yumusak=False)                                          # pasta gövdesi
        k.elips(pas[0], pas[1] - 60, 170, 40, (250, 245, 245), 7)                       # krema üstü
        for dx in (-120, -60, 0, 60, 120):                                              # krema damlaları
            k.elips(pas[0] + dx, pas[1] - 25, 18, 24, (250, 245, 245), 0)
        k.cizgi([(pas[0] - 170, pas[1] + 20), (pas[0] + 170, pas[1] + 20)], 10, (230, 90, 120))
        for j, dx in enumerate((-80, 0, 80)):                                            # mumlar ve alevler
            k.poly([(pas[0] + dx - 10, pas[1] - 150), (pas[0] + dx + 10, pas[1] - 150), (pas[0] + dx + 10, pas[1] - 75),
                    (pas[0] + dx - 10, pas[1] - 75)], [(120, 170, 240), (240, 200, 80), (150, 220, 150)][j], 5, yumusak=False)
            k.elips(pas[0] + dx + 6, pas[1] - 180, 12, 22, (255, 190, 60), 0)
        for s_ in (-1, 1):
            _el(k, pas[0] + s_ * 160, pas[1] + 50, ten, acik=False, buyuk=0.8)
        for j in range(3):                                                              # üfleme çizgileri
            k.cizgi([(cx - 40 + j * 40, hy + 170), (cx - 55 + j * 45, hy + 260)], 6, (200, 225, 245))
    elif poz == "kartopu":                      # kartopu atma: sağ el başın arkasında kartopuyla, sol kol hedefi gösterir
        el = (cx + 250, hy - 170)
        k.kol([sag, (sag[0] + 150, oy + 20), (el[0] + 10, el[1] + 90)], renk, kal)
        k.elips(el[0] + 20, el[1] - 85, 80, 76, (250, 252, 255), 8)                # kartopu
        k.elips(el[0] - 5, el[1] - 110, 22, 18, (215, 225, 240), 0)
        _el(k, el[0], el[1], ten, acik=False, buyuk=0.85)
        hed = (cx - 300, oy + 150)
        k.kol([sol, (sol[0] - 120, oy + 200), (hed[0] + 30, hed[1] + 10)], renk, kal)
        _el(k, hed[0], hed[1], ten, acik=True, buyuk=0.8)
        for j in range(8):                                                         # çevrede kar taneleri
            a_ = j * 0.8
            k.elips(int(cx + math.cos(a_) * 330), int(hy - 60 + math.sin(a_) * 220), 9, 9, (255, 255, 255), 0)
    elif poz == "asker_selami":                 # asker selamı: sağ el kaşın üstünde, sol kol yanda dimdik
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 120, hy - 125)
        k.kol([sag, (sag[0] + 200, oy + 40), (el[0] + 100, el[1] + 30)], renk, kal)
        _el(k, el[0], el[1], ten, acik=True, buyuk=0.85)
    elif poz == "yumruk_salla":                 # öfkeyle yumruk sallama: kalkık yumruk, yanında öfke çizgileri
        k.kol(yan(sol, -1), renk, kal)
        el = (cx + 330, hy - 230)
        k.kol([sag, (sag[0] + 160, oy + 40), (el[0] - 20, el[1] + 100)], renk, kal)
        _el(k, el[0], el[1], ten, acik=False)
        for dx, dy in ((70, -50), (85, 10), (60, 60)):
            k.cizgi([(el[0] + dx, el[1] + dy), (el[0] + dx + 30, el[1] + dy * 1.3)], 6, (60, 60, 200))
    elif poz == "esneme":                       # esneme: bir el ağzın önünde, öbür kol gerinir gibi yukarı
        el = (cx + 15, hy + 265)
        k.kol([sag, (sag[0] + 70, oy + 380), (el[0] + 50, el[1] + 90)], renk, kal)
        _el(k, el[0], el[1], ten, acik=True, buyuk=0.85)
        ust = (cx - 230, hy - 160)
        k.kol([sol, (sol[0] - 110, oy - 20), (ust[0], ust[1] + 80)], renk, kal)
        _el(k, ust[0], ust[1], ten, acik=False)
    elif poz == "dua":                          # iki el göğüs hizasında açık, avuçlar yukarı: dua
        for s_, o in ((-1, sol), (1, sag)):
            el = (cx + s_ * 150, oy + 230)
            k.kol([o, (o[0] + s_ * 50, oy + 390), (el[0] + s_ * 10, el[1] + 80)], renk, kal)
            _el(k, el[0], el[1], ten, acik=True, sol=(s_ == -1), buyuk=0.9)
    elif poz == "kutlama":                      # iki kol havada
        for s_, o in ((-1, sol), (1, sag)):
            el = (cx + s_ * 300, hy - 170)
            k.kol([o, (o[0] + s_ * 120, oy - 40), (el[0], el[1] + 80)], renk, kal)
            _el(k, el[0], el[1], ten, acik=False)
    else:
        k.kol(yan(sol, -1), renk, kal)
        k.kol(yan(sag, 1), renk, kal)
    k.kol = _kol


# ---------------------------------------------------------------- arka planlar
def _bulanik_sahne(yer: str, tohum: int = 0):
    """Suluboya dokulu, ayrıntılı ama hafif flu sahne arkası (1080x1920, BGR). yer 'sokak|gece' gibi olabilir."""
    import cv2
    from PIL import Image, ImageDraw, ImageFilter
    W, H = 1080, 1920
    yer, *ekler = str(yer or "").split("|")
    gece = "gece" in ekler
    aksam = "gun_batimi" in ekler
    rng = np.random.default_rng(_tohum(yer) + tohum)
    im = Image.new("RGB", (W, H), (200, 180, 150))
    d = ImageDraw.Draw(im)
    C = (70, 45, 35)

    def dikey(ust, alt, y0=0, y1=H):
        for y in range(y0, y1):
            t = (y - y0) / max(1, y1 - y0)
            d.line([(0, y), (W, y)], fill=tuple(int(ust[i] * (1 - t) + alt[i] * t) for i in range(3)))

    def gok():
        if gece:
            dikey((25, 30, 70), (90, 70, 110), 0, 1300)
            for _ in range(90):
                x, y, r = int(rng.integers(0, W)), int(rng.integers(0, 1000)), float(rng.uniform(1.5, 4))
                d.ellipse((x - r, y - r, x + r, y + r), fill=(250, 245, 220))
            d.ellipse((700, 120, 940, 360), fill=(250, 240, 210))
            d.ellipse((740, 170, 790, 210), fill=(230, 220, 190))
            if "fisek" in ekler:                          # yılbaşı gecesi: gökyüzünde havai fişekler
                for fx, fy, fr, renk in ((230, 260, 150, (255, 90, 110)), (560, 520, 120, (120, 220, 255)),
                                         (300, 760, 100, (255, 215, 90)), (880, 650, 90, (170, 255, 140))):
                    for i in range(18):
                        a = i * math.pi / 9
                        x1, y1 = fx + math.cos(a) * fr * 0.25, fy + math.sin(a) * fr * 0.25
                        x2, y2 = fx + math.cos(a) * fr, fy + math.sin(a) * fr
                        d.line([(x1, y1), (x2, y2)], fill=renk, width=5)
                        d.ellipse((x2 - 7, y2 - 7, x2 + 7, y2 + 7), fill=(255, 250, 230))
                    d.ellipse((fx - 12, fy - 12, fx + 12, fy + 12), fill=(255, 250, 230))
        else:
            if "yagmur" in ekler or "kar" in ekler or "sis" in ekler:      # kapalı, gri gökyüzü
                dikey((150, 155, 165), (215, 215, 215), 0, 1300)
            elif aksam:
                dikey((230, 130, 90), (250, 200, 120), 0, 1300)
                d.ellipse((380, 700, 700, 1020), fill=(255, 220, 140))
            else:
                dikey((95, 150, 200), (245, 215, 170), 0, 1300)
                if "gokkusagi" in ekler:                  # yağmur sonrası gökkuşağı: yedi renkli geniş yay
                    for j, renk in enumerate(((235, 70, 70), (245, 150, 60), (250, 225, 80), (110, 200, 100),
                                              (80, 160, 230), (90, 100, 200), (150, 90, 190))):
                        rr = 700 - j * 34
                        d.arc((W // 2 - rr, 900 - rr, W // 2 + rr, 900 + rr), 185, 355, fill=renk, width=36)
            kapali = "yagmur" in ekler or "kar" in ekler
            for _ in range(5 if not kapali else 9):    # bulutlar
                bx, by = int(rng.integers(-100, W)), int(rng.integers(80, 650))
                b_renk = ((205, 200, 200) if kapali else (250, 175, 150) if aksam else (250, 244, 232))
                alt_renk = ((175, 172, 175) if kapali else (215, 125, 120) if aksam else (225, 222, 222))
                parca = [(int(rng.integers(-110, 110)), int(rng.integers(-30, 30)), int(rng.integers(55, 110)))
                         for _k in range(5)]
                for ox, oy, r in parca:                 # bulutun gölgeli alt kenarı
                    d.ellipse((bx + ox - r, by + oy - r * 0.6 + 14, bx + ox + r, by + oy + r * 0.6 + 14), fill=alt_renk)
                for ox, oy, r in parca:
                    d.ellipse((bx + ox - r, by + oy - r * 0.6, bx + ox + r, by + oy + r * 0.6), fill=b_renk)

    def tas_duvar(renk, y0=0, y1=H):
        d.rectangle((0, y0, W, y1), fill=renk)
        y = y0
        sira = 0
        while y < y1:
            h = int(rng.integers(70, 100))
            x = -int(rng.integers(0, 120)) if sira % 2 else 0
            while x < W:
                w = int(rng.integers(120, 210))
                ton = tuple(int(c * v) for c in renk) if (v := rng.uniform(0.93, 1.04)) else renk
                d.rounded_rectangle((x + 4, y + 4, x + w - 4, y + h - 4), 14, fill=ton, outline=_kar(renk, 0.72), width=4)
                x += w
            y += h
            sira += 1

    def kemerli_pencere(x, y, w, h, ic):
        d.rectangle((x, y + w // 2, x + w, y + h), fill=ic, outline=C, width=10)
        d.pieslice((x, y, x + w, y + w), 180, 360, fill=ic, outline=C, width=10)
        d.line([(x + w // 2, y + 10), (x + w // 2, y + h)], fill=C, width=7)
        d.rectangle((x - 20, y + h, x + w + 20, y + h + 30), fill=(210, 190, 150), outline=C, width=6)

    disari = yer in ("sokak", "park", "plaj", "koy", "cati", "orman", "kampus", "mezarlik", "bahce", "yol", "istasyon",
                     "siper", "insaat", "pazar", "lunapark", "vapur", "kayak", "stadyum", "durak", "cay_bahcesi", "kopru", "barinak", "fener", "kamp", "dag")
    if disari and yer in ("plaj", "siper", "koy", "pazar", "lunapark", "vapur", "kayak", "stadyum", "durak", "cay_bahcesi", "kopru", "barinak", "fener", "kamp", "dag"):
        gok()
        _ozel_dis(d, yer, rng, gece, W, H, C)
    elif disari:
        gok()
        if yer in ("sokak", "cati", "kampus", "yol", "istasyon", "insaat"):
            x = -40
            while x < W:
                w = int(rng.integers(150, 260))
                h = int(rng.integers(650, 1150))
                renk = [(214, 120, 90), (232, 190, 120), (150, 175, 150), (205, 150, 130), (180, 190, 215),
                        (228, 205, 170), (190, 110, 110)][int(rng.integers(0, 7))]
                if gece:
                    renk = _kar(renk, 0.55)
                d.rectangle((x, H - h, x + w, H), fill=renk, outline=C, width=6)
                d.polygon([(x - 14, H - h), (x + w + 14, H - h), (x + w // 2, H - h - 80)], fill=(170, 75, 55),
                          outline=C)
                for wy in range(H - h + 60, H - 200, 150):
                    for wx in range(x + 30, x + w - 60, 80):
                        yan = rng.random() < (.55 if gece else .25)
                        d.rounded_rectangle((wx, wy, wx + 46, wy + 74), 18, fill=(255, 215, 120) if yan
                                            else (80, 100, 130), outline=C, width=4)
                if yer == "sokak" and h > 800 and rng.random() < 0.6:     # zemin katta dükkan: tente ve vitrin
                    tr_ = [(200, 60, 60), (60, 120, 190), (60, 150, 90), (230, 160, 40)][int(rng.integers(0, 4))]
                    ay, cam = 1470, (255, 220, 140) if gece else (170, 210, 230)
                    d.rectangle((x + 16, ay, x + w - 16, 1700), fill=cam, outline=C, width=6)
                    d.line([(x + w // 2, ay), (x + w // 2, 1700)], fill=C, width=5)
                    for j_ in range(0, w, 40):
                        d.polygon([(x + j_, ay - 90), (x + j_ + 40, ay - 90), (x + j_ + 50, ay), (x + j_ + 10, ay)],
                                  fill=tr_ if (j_ // 40) % 2 == 0 else (245, 240, 230), outline=C)
                    d.rounded_rectangle((x + 20, ay - 160, x + w - 20, ay - 100), 8, fill=(245, 230, 190), outline=C,
                                        width=5)
                    for j_ in range(3):                           # tabelada yazı yerine kısa çizgiler
                        d.line([(x + 40 + j_ * (w - 80) // 3, ay - 130), (x + 40 + (j_ + 1) * (w - 80) // 3 - 14, ay - 130)],
                               fill=tr_, width=10)
                x += w + int(rng.integers(0, 16))
            d.rectangle((0, 1700, W, H), fill=(150, 130, 110) if not gece else (70, 60, 70))
        else:
            for _ in range(10):
                tx, ty = int(rng.integers(-40, W + 40)), int(rng.integers(450, 1050))
                d.rectangle((tx - 20, ty, tx + 20, H), fill=(105, 70, 45), outline=C, width=4)
                g = (int(rng.integers(70, 130)), int(rng.integers(120, 160)), 60)
                if gece:
                    g = _kar(g, 0.5)
                for _k in range(4):
                    ox, oy, r = int(rng.integers(-90, 90)), int(rng.integers(-150, 0)), int(rng.integers(90, 150))
                    d.ellipse((tx + ox - r, ty + oy - r, tx + ox + r, ty + oy + r), fill=g, outline=_kar(g, 0.7), width=5)
                    if "kar" in ekler:                            # dallarda kar
                        d.chord((tx + ox - r * 0.9, ty + oy - r, tx + ox + r * 0.9, ty + oy + r * 0.2), 180, 360,
                                fill=(240, 244, 250))
            d.rectangle((0, 1450, W, H), fill=(120, 160, 75) if not gece else (50, 70, 50))
        _ozel_dis(d, yer, rng, gece, W, H, C)
    else:
        duvar = {"ofis": (175, 180, 175), "hastane": (190, 215, 200), "kafe": (165, 95, 70), "mutfak": (225, 205, 165),
                 "okul": (215, 195, 150), "dukkan": (205, 170, 130), "market": (215, 210, 190),
                 "banka": (195, 185, 165), "cezaevi": (130, 125, 120), "saray": (205, 155, 90),
                 "asansor": (160, 150, 140), "ucak": (230, 228, 220), "otobus": (210, 210, 205),
                 "metro": (200, 205, 210), "kuafor": (235, 220, 225), "karakol": (200, 205, 210),
                 "ameliyathane": (175, 210, 205), "eczane": (215, 232, 222), "hamam": (232, 228, 218), "pastane": (245, 215, 220), "muze": (222, 214, 196), "akvaryum": (60, 90, 130), "sirk": (200, 60, 60), "sera": (200, 230, 210), "bowling": (60, 50, 90)}.get(yer, (205, 160, 115))
        if gece:
            duvar = _kar(duvar, 0.7)
        if yer in ("cezaevi", "kafe", "saray", "koy") or (yer not in DUZ_DUVAR and rng.random() < 0.35):
            tas_duvar(duvar)
        else:
            dikey(_ac(duvar, 0.1), _kar(duvar, 0.82))
            for x in range(40, W, 160):                       # duvar kağıdı deseni
                for y in range(60, 1450, 200):
                    d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=_kar(duvar, 0.9))
        aplik_x = [240, 840]
        if yer not in ("okul", "cezaevi", "asansor", "market", "sinema", "havaalani", "mahkeme", "kuyumcu", "spor",
                       "galeri", "ucak", "otobus", "metro", "kuafor", "ameliyathane", "kutuphane", "hastane", "eczane", "hamam", "pastane", "muze", "akvaryum", "sirk", "sera", "bowling"):
            wx = 80 if yer in ("banka", "ofis", "karakol") else int(rng.choice([80, 640]))   # sağda kasa / grafik / pano
            if yer == "yatak_odasi":
                wx = 640                                       # solda gardırop var: pencere sağda
            aplik_x[:] = [lx for lx in aplik_x if not wx - 40 < lx < wx + 380]   # lamba pencerenin üstüne binmesin
            dis = ((30, 40, 80) if gece else (245, 175, 120) if aksam else (200, 205, 210) if "sis" in ekler
                   else (170, 210, 230))                       # pencereden gün batımı / sisli gri gök
            kemerli_pencere(wx, 200, 340, 760, dis)
            ufuk = 650                                         # camdan görünen uzak binalar
            bx = wx + 14
            while bx < wx + 330:
                bw = int(rng.integers(40, 80))
                bh = int(rng.integers(120, 300))
                d.rectangle((bx, ufuk + 300 - bh, min(bx + bw, wx + 330), 950),
                            fill=(40, 45, 75) if gece else (150, 170, 190))
                if gece:                                       # yanan pencereler
                    for yy in range(ufuk + 320 - bh, 940, 30):
                        for xx in range(bx + 8, min(bx + bw, wx + 330) - 10, 20):
                            if rng.random() < 0.4:
                                d.rectangle((xx, yy, xx + 8, yy + 12), fill=(255, 220, 130))
                bx += bw + 4
            if gece and "fisek" in ekler:                   # camdan görünen havai fişekler
                for fx, fy, fr, renk in ((wx + 80, 330, 55, (255, 90, 110)), (wx + 250, 470, 45, (120, 220, 255))):
                    for i in range(14):
                        a = i * math.pi / 7
                        d.line([(fx + math.cos(a) * fr * 0.3, fy + math.sin(a) * fr * 0.3),
                                (fx + math.cos(a) * fr, fy + math.sin(a) * fr)], fill=renk, width=4)
            if "kar" in ekler:                                 # camın ardında yağan kar
                for _ in range(40):
                    sx, sy = int(rng.integers(wx + 12, wx + 328)), int(rng.integers(230, 940))
                    d.ellipse((sx - 4, sy - 4, sx + 4, sy + 4), fill=(245, 248, 252))
            elif "yagmur" in ekler:                            # camda yağmur çizgileri
                for _ in range(30):
                    sx, sy = int(rng.integers(wx + 12, wx + 320)), int(rng.integers(230, 900))
                    d.line([(sx, sy), (sx - 6, sy + 34)], fill=(190, 205, 225), width=3)
            d.line([(wx + 170, 210), (wx + 170, 960)], fill=C, width=7)
            if gece:
                d.ellipse((wx + 200, 300, wx + 280, 380), fill=(250, 240, 210))
            px = 700 if wx < 500 else 110
            if yer not in ("banka", "ofis", "karakol"):        # duvardaki tablo
                d.rounded_rectangle((px, 320, px + 260, 560), 10, fill=(220, 190, 120), outline=C, width=9)
                d.rectangle((px + 22, 342, px + 238, 538), fill=(120, 150, 110))
                d.ellipse((px + 90, 380, px + 170, 460), fill=(240, 200, 120), outline=C, width=5)
        if yer == "okul":
            for x in range(-40, W, 300):                      # arkada sıra sıra öğrenci masaları
                d.rectangle((x, 1240, x + 240, 1290), fill=(190, 140, 90), outline=C, width=6)
                d.rectangle((x + 20, 1290, x + 40, 1450), fill=(120, 120, 125))
                d.rectangle((x + 200, 1290, x + 220, 1450), fill=(120, 120, 125))
                d.rounded_rectangle((x + 60, 1150, x + 180, 1250), 14, fill=(60, 110, 170), outline=C, width=5)
            d.rectangle((80, 250, 1000, 820), fill=(50, 90, 70), outline=C, width=14)
            for _ in range(5):
                y = int(rng.integers(320, 760))
                d.line([(int(rng.integers(140, 400)), y), (int(rng.integers(500, 900)), y)], fill=(220, 230, 220), width=5)
        if yer == "mutfak":
            d.rectangle((60, 180, 1020, 620), fill=(160, 110, 70), outline=C, width=8)
            for x in range(60, 1020, 240):
                d.rectangle((x, 180, x + 240, 620), outline=C, width=6)
        if yer == "cezaevi":
            d.rectangle((120, 1240, 520, 1330), fill=(150, 150, 155), outline=C, width=7)   # ranza
            d.rectangle((120, 1200, 520, 1245), fill=(235, 235, 230), outline=C, width=5)
            d.rectangle((640, 1260, 760, 1400), fill=(225, 225, 225), outline=C, width=6)   # lavabo
            for i in range(4):                                # duvarda gün sayma çentikleri
                d.line([(760 + i * 30, 500), (760 + i * 30, 600)], fill=_kar(duvar, 0.5), width=8)
            d.line([(745, 590), (870, 510)], fill=_kar(duvar, 0.5), width=8)
            for x in range(60, W, 140):
                d.rectangle((x, 0, x + 28, H), fill=(80, 80, 85), outline=C, width=5)
        _mekan_esyalari(d, yer, duvar, rng, gece)
        if "tv" in ekler:                                # son dakika haberi: duvarda açık televizyon
            d.rounded_rectangle((250, 210, 830, 590), 18, fill=(30, 30, 34), outline=C, width=10)
            d.rectangle((280, 240, 800, 560), fill=(40, 70, 130))
            d.ellipse((470, 300, 610, 420), fill=(225, 180, 140))          # spiker
            d.rectangle((440, 410, 640, 560), fill=(35, 35, 45))
            d.polygon([(520, 410), (560, 410), (540, 470)], fill=(240, 240, 240))
            d.rectangle((280, 470, 800, 530), fill=(210, 35, 40))           # kırmızı haber bandı
            d.rectangle((280, 530, 800, 560), fill=(245, 245, 245))
            d.line([(440, 590), (400, 650)], fill=C, width=10)
            d.line([(640, 590), (680, 650)], fill=C, width=10)
        if yer in ("ev", "salon", "otel", "yatak_odasi", "ofis", "kafe", "restoran", "saray", ""):
            for lx in aplik_x:                                # duvar lambası / meşale ışığı
                d.ellipse((lx - 120, 680, lx + 120, 920), fill=_ac(duvar, 0.25))
                d.rounded_rectangle((lx - 26, 740, lx + 26, 860), 12, fill=(210, 170, 90), outline=C, width=6)
        d.rectangle((0, 1450, W, H), fill=_kar(duvar, 0.55))
        for x in range(0, W, 180):
            d.line([(x, 1450), (x - 60, H)], fill=_kar(duvar, 0.45), width=4)
        if "fisek" in ekler and yer in ("ev", "salon", "otel", "yatak_odasi", "ofis", "kafe", "restoran", "malikane",
                                        "mutfak", ""):
            tx = 950                                      # yılbaşı: köşede süslü çam ve hediyeler
            d.rectangle((tx - 22, 1420, tx + 22, 1500), fill=(110, 70, 40), outline=C, width=5)
            for y0, y1, w_ in ((960, 1180, 150), (1080, 1320, 200), (1200, 1440, 250)):
                d.polygon([(tx, y0), (tx - w_ // 2, y1), (tx + w_ // 2, y1)], fill=(50, 120, 60), outline=C, width=6)
            for _ in range(14):
                oy = int(rng.integers(1010, 1420))
                yari = (oy - 960) * 0.5
                ox = int(tx + rng.uniform(-0.8, 0.8) * min(yari, 120))
                renk = tuple(int(v) for v in rng.choice([(230, 60, 60), (250, 210, 60), (70, 140, 230), (240, 240, 240)]))
                d.ellipse((ox - 13, oy - 13, ox + 13, oy + 13), fill=renk, outline=C, width=3)
            yp = [(tx + (38 if i % 2 == 0 else 16) * math.cos(-math.pi / 2 + i * math.pi / 5),
                   935 + (38 if i % 2 == 0 else 16) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
            d.polygon(yp, fill=(250, 210, 60), outline=C, width=4)
            for gx, gw, renk in ((820, 90, (200, 50, 60)), (1010, 80, (60, 110, 200))):
                d.rectangle((gx - gw // 2, 1500 - gw, gx + gw // 2, 1500), fill=renk, outline=C, width=5)
                d.rectangle((gx - 8, 1500 - gw, gx + 8, 1500), fill=(250, 220, 90))
    if yer in KALABALIK_YER and not (gece and yer in ("park", "kampus")):
        _arka_insanlar(d, rng, zemin_y(yer), gece, "yagmur" if "yagmur" in ekler and disari else
                       "kar" if "kar" in ekler and disari else "")
    if "kar" in ekler and disari:                    # karlı zemin: yer beyaz, hafif mavi gölgeli
        zy = zemin_y(yer) - 30
        d.rectangle((0, zy, W, H), fill=(236, 240, 246))
        ix = int(rng.integers(100, 400))                  # karda bir çift ayak izi çizgisi
        for i in range(10):
            fx = ix + i * 70
            fy = zy + 80 + (i % 2) * 34 + i * 6
            d.ellipse((fx - 14, fy - 8, fx + 14, fy + 8), fill=(200, 210, 225))
        for _ in range(14):
            x_ = int(rng.integers(0, W))
            y_ = int(rng.integers(zy + 20, H))
            d.ellipse((x_ - 90, y_ - 14, x_ + 90, y_ + 14), fill=(214, 222, 235))
        if yer in ("park", "bahce", "koy", "kampus", "orman"):     # kardan adam
            sx, sy = 150, zy + 40
            for r_, dy_ in ((95, 0), (70, -140), (50, -250)):
                d.ellipse((sx - r_, sy + dy_ - r_, sx + r_, sy + dy_ + r_), fill=(250, 252, 255), outline=C, width=6)
            for dx_ in (-18, 18):
                d.ellipse((sx + dx_ - 7, sy - 270, sx + dx_ + 7, sy - 256), fill=C)
            d.polygon([(sx, sy - 250), (sx + 60, sy - 240), (sx, sy - 232)], fill=(240, 140, 40), outline=C)
            d.rectangle((sx - 60, sy - 205, sx + 60, sy - 185), fill=(200, 50, 50), outline=C, width=4)   # atkı
            for dx_ in (-1, 1):
                d.line([(sx + dx_ * 60, sy - 150), (sx + dx_ * 150, sy - 220)], fill=(110, 70, 40), width=9)
    lambalar = []
    if gece and disari and yer not in ("plaj", "deniz", "orman", "dag", "kamp"):   # sokak lambaları
        zy = zemin_y(yer)
        for lx in (int(W * 0.1), int(W * 0.9)):
            ly = zy - 640
            d.rectangle((lx - 9, ly, lx + 9, zy + 10), fill=(38, 38, 48))
            d.line([(lx, ly + 4), (lx + (40 if lx < W / 2 else -40), ly - 30)], fill=(38, 38, 48), width=12)
            hx = lx + (40 if lx < W / 2 else -40)
            d.ellipse((hx - 34, ly - 52, hx + 34, ly - 10), fill=(255, 236, 170))
            lambalar.append((hx, ly - 30, zy))
    elif gece and not disari and yer in ("ev", "salon", "otel", "yatak_odasi", "ofis", "kafe", "restoran", "saray", ""):
        for lx in (aplik_x if "aplik_x" in locals() else (240, 840)):   # gece duvar lambaları yanar
            d.rounded_rectangle((lx - 26, 740, lx + 26, 860), 12, fill=(255, 230, 150), outline=C, width=6)
            lambalar.append((lx, 800, None))
    im = im.filter(ImageFilter.GaussianBlur(4.5))
    a = np.asarray(im).astype(np.float32)
    if lambalar:                                     # lamba ışığı: başta hale, yerde sarı ışık havuzu
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        isik = np.zeros((H, W), np.float32)
        for hx, hy, zy in lambalar:
            isik += np.exp(-((xx - hx) ** 2 + (yy - hy) ** 2) / (2 * 110.0 ** 2))
            if zy is not None:
                isik += 0.6 * np.exp(-((xx - hx) ** 2 / (2 * 190.0 ** 2) + (yy - zy - 60) ** 2 / (2 * 60.0 ** 2)))
        a += np.minimum(isik, 1.2)[..., None] * np.array([150, 120, 60], np.float32)
        a = np.minimum(a, 255)
    if aksam and disari:                             # gün batımı: güneşin etrafında sıcak parıltı, ufukta altın ışık
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        isik = np.exp(-((xx - 540) ** 2 + (yy - 860) ** 2) / (2 * 330.0 ** 2)) + \
            0.35 * np.exp(-((yy - 1250) ** 2) / (2 * 140.0 ** 2))
        a += np.minimum(isik, 1.0)[..., None] * np.array([120, 70, 10], np.float32)
        a = np.minimum(a, 255)
    if "sis" in ekler and disari:                    # sis: uzak yukarısı daha çok kaybolur (içeride sis olmaz)
        g = np.linspace(0.62, 0.38, H, dtype=np.float32)[:, None, None]
        a = a * (1 - g) + np.array([222, 224, 228], np.float32) * g
    if "yagmur" in ekler or "kar" in ekler:
        a *= np.array([0.85, 0.9, 1.0], np.float32)
    r = np.random.default_rng(3)
    kaba = cv2.resize(r.normal(0, 1, (H // 60, W // 60)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    orta = cv2.resize(r.normal(0, 1, (H // 12, W // 12)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    ince = cv2.GaussianBlur(r.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 1.0)
    a *= (1 + 0.05 * kaba + 0.02 * orta + 0.012 * ince)[..., None]       # suluboya lekeleri, kağıt
    return np.clip(a, 0, 255).astype(np.uint8)[:, :, ::-1]


DUZ_DUVAR = ("eczane", "hastane", "ameliyathane", "ucak", "otobus", "metro", "asansor", "havaalani", "kuyumcu",
             "kuafor", "hamam", "pastane", "muze", "akvaryum", "sirk", "sera", "bowling")              # bu iç mekânlarda taş/tuğla duvar olmaz (uçakta tuğla olmaz)
KALABALIK_YER = ("sokak", "park", "kampus", "istasyon", "havaalani", "market", "kafe", "restoran", "metro", "plaj",
                 "dugun", "okul", "hastane", "banka", "galeri", "spor", "kutuphane", "pazar", "lunapark", "vapur", "kayak", "stadyum", "durak", "cay_bahcesi")


def _arka_insanlar(d, rng, zemin: int, gece: bool = False, hava: str = "") -> None:
    """Arkada uzakta duran 3-5 kişi (sade siluet, flu kalır): mekân boş görünmesin."""
    C = (70, 45, 35)
    renk = [(150, 70, 70), (70, 100, 150), (90, 130, 90), (170, 140, 80), (120, 90, 140), (80, 80, 90)]
    n = int(rng.integers(3, 6))
    xs = sorted(float(x) for x in rng.uniform(40, 1040, n))
    for x in xs:
        boy = float(rng.uniform(300, 390))
        olc = boy / 360
        g = renk[int(rng.integers(0, len(renk)))]
        if gece:
            g = tuple(int(v * 0.6) for v in g)
        ten = [(225, 180, 140), (190, 140, 100), (140, 95, 65)][int(rng.integers(0, 3))]
        y0 = zemin - boy
        d.rounded_rectangle((x - 48 * olc, y0 + 95 * olc, x + 48 * olc, zemin), int(30 * olc), fill=g,
                            outline=C, width=5)
        d.ellipse((x - 40 * olc, y0, x + 40 * olc, y0 + 88 * olc), fill=ten, outline=C, width=5)
        d.chord((x - 42 * olc, y0 - 4 * olc, x + 42 * olc, y0 + 60 * olc), 180, 360,
                fill=[(60, 40, 30), (30, 25, 25), (150, 110, 60)][int(rng.integers(0, 3))])
        if hava == "yagmur":                         # yağmurda arkadakiler de şemsiyeli
            sr = [(200, 50, 55), (40, 40, 48), (50, 100, 190), (230, 180, 40)][int(rng.integers(0, 4))]
            d.line([(x + 30 * olc, y0 - 60 * olc), (x + 30 * olc, y0 + 150 * olc)], fill=C, width=5)
            d.chord((x - 90 * olc, y0 - 140 * olc, x + 150 * olc, y0 + 20 * olc), 180, 360, fill=sr, outline=C,
                    width=5)
        elif hava == "kar":                          # karda bere ve atkı
            d.chord((x - 44 * olc, y0 - 14 * olc, x + 44 * olc, y0 + 50 * olc), 180, 360, fill=(200, 50, 55),
                    outline=C, width=4)
            d.rectangle((x - 42 * olc, y0 + 92 * olc, x + 42 * olc, y0 + 116 * olc), fill=(240, 240, 235),
                        outline=C, width=3)


SEHIR_YER = ("sokak", "cati", "kampus", "koy", "yol", "istasyon", "insaat")
DIS_YER = SEHIR_YER + ("park", "plaj", "orman", "mezarlik", "bahce", "siper", "pazar", "lunapark", "vapur", "kayak", "stadyum", "durak", "cay_bahcesi", "kopru", "barinak", "fener", "kamp", "dag")


def zemin_y(yer: str) -> int:
    """Arkadaki kişilerin ayaklarının bastığı yükseklik (şehirde kaldırım daha aşağıda)."""
    y = str(yer).split("|")[0]
    return 1740 if y in SEHIR_YER else 1470 if y in DIS_YER else 1455


YURUYEN_YER = ("sokak", "park", "kampus", "istasyon", "plaj", "yol", "havaalani", "market")


@lru_cache(maxsize=8)
def _yuruyen(no: int, gece: bool = False):
    """Arkadan geçen uzak kişi (flu RGBA sprite, iki adım karesi)."""
    import cv2
    from PIL import Image, ImageDraw
    renk = [(150, 70, 70), (70, 100, 150), (90, 130, 90), (170, 140, 80), (120, 90, 140)][no % 5]
    if gece:
        renk = tuple(int(v * 0.6) for v in renk)
    ten = [(225, 180, 140), (190, 140, 100), (140, 95, 65)][no % 3]
    out = []
    for adim in (0, 1):
        im = Image.new("RGBA", (160, 400), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        C = (70, 45, 35, 255)
        for s_ in (-1, 1):                                  # bacaklar
            dx = s_ * (18 if adim == 0 else -18)
            d.line([(80, 300), (80 + dx, 392)], fill=C, width=26)
            d.line([(80, 300), (80 + dx, 392)], fill=(60, 60, 70, 255), width=16)
        d.rounded_rectangle((40, 100, 120, 310), 30, fill=renk + (255,), outline=C, width=5)
        d.ellipse((44, 20, 116, 100), fill=ten + (255,), outline=C, width=5)
        d.chord((42, 16, 118, 70), 180, 360, fill=(50, 35, 28, 255))
        a = cv2.GaussianBlur(np.asarray(im), (0, 0), 2.5)
        a = cv2.resize(a, None, fx=0.95, fy=0.95, interpolation=cv2.INTER_AREA)
        al = a[..., 3:4].astype(np.float32) / 255
        out.append(((a[..., 2::-1] * al).astype(np.float32), (1 - al).astype(np.float32)))   # hazır karıştırma
    return out


def yuruyenler_ciz(img, tt: float, tohum: int, gece: bool = False, zemin: int = 1470, yagmur: bool = False,
                   kar: bool = False) -> None:
    """Uzakta yürüyüp geçen 2 kişi (sahne canlı görünsün). Yağmurda şemsiyeleriyle."""
    H, W = img.shape[:2]
    for j in range(2):
        no = (tohum + j * 3) % 7
        hz = 55 + 25 * ((tohum + j) % 3)
        yon = 1 if (tohum + j) % 2 == 0 else -1
        span = W + 300
        x = (tt * hz + j * 610 + tohum * 97) % span - 150
        if yon < 0:
            x = W - x
        renk, ters = _yuruyen(no, gece)[int(tt * 4 + j) % 2]
        if yon < 0:
            renk, ters = renk[:, ::-1], ters[:, ::-1]
        h, w = renk.shape[:2]
        x0, y0 = int(x - w / 2), int(zemin - h + math.sin(tt * 8 + j) * 3)
        sx0, dx0, dx1 = max(0, -x0), max(0, x0), min(W, x0 + w)
        if dx1 <= dx0 or y0 < 0 or y0 + h > H:
            continue
        sl = slice(sx0, sx0 + dx1 - dx0)
        img[y0:y0 + h, dx0:dx1] = (img[y0:y0 + h, dx0:dx1] * ters[:, sl] + renk[:, sl]).astype(np.uint8)
        if kar:                                       # karda bere
            import cv2
            bx, by, bo = int(x), int(y0 + 0.02 * h), h / 400
            cv2.ellipse(img, (bx, by + int(14 * bo)), (int(34 * bo), int(26 * bo)), 0, 180, 360, (60, 50, 200), -1,
                        cv2.LINE_AA)
            cv2.circle(img, (bx, by - int(14 * bo)), max(3, int(9 * bo)), (245, 245, 245), -1, cv2.LINE_AA)
        if yagmur:
            semsiye_ciz(img, x - 40 * h / 400 * yon, y0 + 0.26 * h, h / 1550,
                        _SEMSIYE_REN[(no + j) % len(_SEMSIYE_REN)])


def _ozel_dis(d, yer: str, rng, gece: bool, W: int, H: int, C) -> None:
    """Dış mekânları birbirinden ayıran ayrıntılar (plaj, köy, siper, mezarlık, inşaat, yol)."""
    k_ = (lambda c: _kar(c, 0.55)) if gece else (lambda c: c)
    if yer == "dag":                                          # dağ zirvesi: arkada karlı sıradağlar, aşağıda bulut denizi, kayalık zemin, zirve bayrağı
        for x0, h, ren in ((-200, 620, (150, 160, 185)), (280, 760, (130, 140, 170)), (760, 560, (150, 160, 185))):
            d.polygon([(x0, 1100), (x0 + 380, 1100 - h), (x0 + 760, 1100)], fill=k_(ren), outline=C)
            d.polygon([(x0 + 300, 1100 - h + 90), (x0 + 380, 1100 - h), (x0 + 460, 1100 - h + 90), (x0 + 420, 1100 - h + 120),
                       (x0 + 380, 1100 - h + 85), (x0 + 340, 1100 - h + 120)], fill=(250, 250, 252), outline=C)   # karlı tepe
        for x in range(-80, W + 80, 170):                                                  # bulut denizi
            d.ellipse((x, 1020, x + 260, 1140), fill=k_((245, 245, 250)))
        d.polygon([(0, 1150), (300, 1110), (620, 1140), (W, 1100), (W, H), (0, H)], fill=k_((120, 110, 100)), outline=C)   # kayalık zemin
        for rx, ry in ((120, 1300), (420, 1250), (800, 1320), (980, 1230)):
            d.ellipse((rx - 60, ry - 30, rx + 60, ry + 30), fill=k_((140, 130, 120)), outline=C, width=4)
        d.line([(900, 1110), (900, 880)], fill=C, width=10)                                 # zirve bayrağı
        d.polygon([(905, 885), (1040, 920), (905, 960)], fill=(220, 50, 50), outline=C)
        return
    if yer == "kamp":                                         # kamp: çam ağaçları, turuncu çadır, kütüklerle çevrili kamp ateşi
        d.rectangle((0, 1150, W, H), fill=k_((90, 120, 70)))              # orman zemini
        for tx in (-60, 380, 700, 1100):                                   # çam ağaçları
            d.rectangle((tx - 18, 900, tx + 18, 1160), fill=k_((90, 60, 40)))
            for j in range(4):
                w_, y_ = 170 - j * 35, 900 - j * 130
                d.polygon([(tx - w_, y_), (tx, y_ - 230), (tx + w_, y_)], fill=k_((40, 100, 60)), outline=C)
        d.polygon([(-20, 1180), (160, 880), (340, 1180)], fill=k_((230, 120, 40)), outline=C)   # çadır
        d.polygon([(120, 1180), (160, 960), (200, 1180)], fill=k_((60, 40, 30)), outline=C)
        d.line([(160, 880), (160, 840)], fill=C, width=6)
        fx, fy = 930, 1250                                                 # kamp ateşi
        for dx, a_ in ((-60, 20), (60, -20), (0, 0)):
            d.rounded_rectangle((fx + dx - 70, fy - 14, fx + dx + 70, fy + 14), 12, fill=k_((110, 70, 40)), outline=C, width=4)
        for rx in (-110, -60, 0, 60, 110):
            d.ellipse((fx + rx - 22, fy + 20, fx + rx + 22, fy + 50), fill=k_((130, 130, 135)), outline=C, width=3)
        d.polygon([(fx - 55, fy), (fx - 30, fy - 110), (fx, fy - 60), (fx + 20, fy - 150), (fx + 55, fy)], fill=(250, 150, 40))
        d.polygon([(fx - 28, fy), (fx - 10, fy - 70), (fx + 12, fy - 100), (fx + 28, fy)], fill=(255, 225, 110))
        return
    if yer == "fener":                                        # deniz feneri: kayalık burun, kırmızı-beyaz kule, deniz; gece ışık huzmesi
        d.rectangle((0, 820, W, H), fill=k_((55, 100, 150)))             # deniz
        for j in range(70):
            wx, wy = int(rng.integers(0, W)), int(rng.integers(840, 1250))
            d.line([(wx, wy), (wx + 50, wy)], fill=k_((110, 160, 200)), width=3)
        d.polygon([(560, 1250), (640, 950), (760, 900), (920, 930), (1000, 1000), (W, 1080), (W, 1250)],
                  fill=k_((110, 105, 100)), outline=C)                                          # kayalık burun
        for rx, ry in ((700, 1000), (860, 980), (960, 1060)):
            d.ellipse((rx - 60, ry - 30, rx + 60, ry + 30), fill=k_((90, 85, 80)))
        tx = 800                                                                                # kule
        for j in range(6):
            y0, y1 = 420 + j * 85, 505 + j * 85
            w0, w1 = 60 + j * 8, 68 + j * 8
            d.polygon([(tx - w0, y0), (tx + w0, y0), (tx + w1, y1), (tx - w1, y1)],
                      fill=k_((210, 50, 50) if j % 2 == 0 else (245, 245, 245)), outline=C)
        d.rectangle((tx - 55, 330, tx + 55, 420), fill=(255, 235, 150) if gece else k_((200, 230, 240)), outline=C, width=6)
        d.polygon([(tx - 75, 330), (tx, 240), (tx + 75, 330)], fill=k_((40, 40, 45)), outline=C)
        d.rectangle((tx - 80, 415, tx + 80, 430), fill=k_((40, 40, 45)))
        if gece:                                                                                # dönen ışık huzmesi
            d.polygon([(tx, 375), (-200, 120), (-200, 420)], fill=(255, 245, 200))
            d.polygon([(tx, 375), (W + 200, 300), (W + 200, 480)], fill=(255, 240, 190))
        d.rectangle((0, 1250, W, H), fill=k_((190, 175, 140)))           # kıyı patikası
        return
    if yer == "barinak":                                      # hayvan barınağı: tel çit, renkli kulübeler, mama kapları, tabela
        d.rectangle((0, 1150, W, H), fill=k_((150, 170, 110)))            # çimen/toprak avlu
        for j in range(90):
            gx, gy = int(rng.integers(0, W)), int(rng.integers(1160, H))
            d.line([(gx, gy), (gx + 4, gy - 16)], fill=k_((110, 140, 80)), width=3)
        for j, kx in enumerate((40, 400, 760)):                             # kulübeler
            ren = [(200, 80, 70), (70, 130, 200), (230, 180, 60)][j]
            d.rectangle((kx, 930, kx + 280, 1150), fill=k_(ren), outline=C, width=6)
            d.polygon([(kx - 30, 940), (kx + 140, 790), (kx + 310, 940)], fill=k_(_kar(ren, 0.7)), outline=C)
            d.ellipse((kx + 80, 1000, kx + 200, 1150), fill=k_((40, 35, 35)), outline=C, width=5)
            d.rectangle((kx + 80, 1075, kx + 200, 1150), fill=k_((40, 35, 35)))
            d.ellipse((kx + 200, 1160, kx + 290, 1200), fill=k_((170, 170, 180)), outline=C, width=4)   # mama kabı
            d.ellipse((kx + 212, 1162, kx + 278, 1182), fill=k_((150, 100, 60)))
        for x in range(0, W + 1, 60):                                       # tel çit
            d.line([(x, 560), (x + 60, 760)], fill=k_((150, 155, 160)), width=3)
            d.line([(x + 60, 560), (x, 760)], fill=k_((150, 155, 160)), width=3)
        for px in range(0, W + 1, 240):
            d.rectangle((px - 8, 540, px + 8, 790), fill=k_((110, 115, 120)), outline=C, width=3)
        d.line([(0, 560), (W, 560)], fill=C, width=5)
        d.rounded_rectangle((330, 420, 750, 520), 16, fill=k_((250, 245, 230)), outline=C, width=6)   # tabela + pati izi
        for dx, dy, rr in ((540, 480, 28), (505, 440, 11), (530, 430, 11), (555, 430, 11), (580, 440, 11)):
            d.ellipse((dx - rr, dy - rr, dx + rr, dy + rr), fill=k_((150, 90, 60)))
        return
    if yer == "kopru":                                        # köprü: aşağıda deniz, karşı kıyıda tepeler ve ışıklar, kablolar, korkuluk, fenerler
        d.rectangle((0, 760, W, H), fill=k_((60, 110, 160)))            # deniz
        for j in range(60):
            wx, wy = int(rng.integers(0, W)), int(rng.integers(780, 1150))
            d.line([(wx, wy), (wx + 40, wy)], fill=(250, 220, 140) if gece and j % 3 == 0 else k_((120, 165, 205)), width=3)
        for j, (hx, hr) in enumerate(((120, 260), (480, 200), (860, 300))):       # karşı kıyı tepeleri
            d.ellipse((hx - hr * 1.6, 760 - hr * 0.7, hx + hr * 1.6, 760 + hr * 0.7), fill=k_((80, 120, 90)))
        for j in range(26):                                             # kıyıdaki evler / ışıklar
            ex = int(rng.integers(0, W)); ey = int(rng.integers(650, 750))
            d.rectangle((ex, ey, ex + 26, ey + 22), fill=(255, 225, 140) if gece else k_((235, 225, 210)))
        for kx in (220, 860):                                           # kule ve asma kablolar
            d.rectangle((kx - 26, 200, kx + 26, 1200), fill=k_((215, 215, 220)), outline=C, width=5)
            d.rectangle((kx - 40, 330, kx + 40, 360), fill=k_((190, 190, 198)), outline=C, width=4)
        d.line([(-40, 520), (220, 210), (540, 760), (860, 210), (W + 40, 520)], fill=C, width=7)
        for x in range(260, 840, 45):
            d.line([(x, 210 + (550 - abs(x - 540) * 550 / 320)), (x, 1200)], fill=k_((170, 170, 180)), width=3)
        d.rectangle((0, 1200, W, H), fill=k_((150, 150, 155)))          # köprü yolu / yaya kaldırımı
        d.rectangle((0, 1160, W, 1200), fill=k_((90, 110, 130)), outline=C, width=4)    # korkuluk üst bandı
        for x in range(0, W, 60):
            d.rectangle((x, 1200, x + 14, 1330), fill=k_((90, 110, 130)), outline=C, width=2)
        d.rectangle((0, 1330, W, 1350), fill=k_((90, 110, 130)), outline=C, width=3)
        for fx in (90, 990):                                            # fenerler
            d.rectangle((fx - 8, 700, fx + 8, 1200), fill=k_((60, 60, 70)))
            d.ellipse((fx - 30, 660, fx + 30, 720), fill=(255, 230, 150) if gece else k_((240, 240, 220)), outline=C, width=4)
        return
    if yer == "cay_bahcesi":                                  # çay bahçesi: ağaç gölgesi, ampul zinciri, küçük masalar, ince belli bardaklar
        for tx in (60, 420, 860):                                  # ağaçlar
            d.rectangle((tx - 22, 500, tx + 22, 1250), fill=k_((110, 80, 55)), outline=C, width=4)
            for dx, dy, rr in ((-120, -40, 150), (0, -120, 170), (120, -40, 150), (0, 40, 140)):
                d.ellipse((tx + dx - rr, 420 + dy - rr, tx + dx + rr, 420 + dy + rr), fill=k_((80, 150, 80)))
        for x0 in range(-20, W, 70):                               # ampul zinciri
            yy = 300 + 40 * math.sin(x0 / 120)
            d.line([(x0, yy), (x0 + 70, 300 + 40 * math.sin((x0 + 70) / 120))], fill=C, width=3)
            d.ellipse((x0 - 12, yy, x0 + 12, yy + 28), fill=(255, 230, 150) if gece else k_((250, 235, 180)), outline=C, width=2)
        d.rectangle((0, 1250, W, H), fill=k_((190, 170, 140)))     # çakıl zemin
        for j in range(140):
            gx, gy = int(rng.integers(0, W)), int(rng.integers(1260, H))
            d.ellipse((gx - 5, gy - 3, gx + 5, gy + 3), fill=k_((165, 145, 120)))
        for mx in (180, 560, 920):                                 # masalar, bardaklar, tabureler
            d.ellipse((mx - 120, 1150, mx + 120, 1210), fill=k_((230, 230, 225)), outline=C, width=4)
            d.rectangle((mx - 8, 1180, mx + 8, 1320), fill=k_((120, 120, 125)))
            for gx in (mx - 40, mx + 35):
                d.polygon([(gx - 16, 1100), (gx + 16, 1100), (gx + 9, 1125), (gx + 16, 1165), (gx - 16, 1165), (gx - 9, 1125)],
                          fill=k_((175, 70, 40)), outline=C)
            for sx in (mx - 160, mx + 160):
                d.rounded_rectangle((sx - 40, 1240, sx + 40, 1270), 8, fill=k_((80, 140, 200)), outline=C, width=4)
        return
    if yer == "durak":                                        # otobüs durağı: cam sığınak, bank, durak tabelası, karşıda binalar
        for j, bx in enumerate(range(-40, W, 230)):                # karşı kaldırımdaki binalar
            renk = [(200, 160, 130), (170, 180, 200), (210, 190, 150), (180, 150, 160)][j % 4]
            bh = 500 + (j * 97) % 260
            d.rectangle((bx, 1180 - bh, bx + 210, 1180), fill=k_(renk), outline=C, width=4)
            for wy in range(1180 - bh + 40, 1140, 110):
                for wx in (bx + 30, bx + 120):
                    d.rectangle((wx, wy, wx + 55, wy + 70), fill=(255, 235, 160) if gece else k_((150, 190, 220)))
        d.rectangle((0, 1180, W, 1330), fill=k_((90, 90, 95)))      # yol
        for x in range(0, W, 200):
            d.rectangle((x, 1250, x + 110, 1262), fill=k_((240, 240, 240)))
        d.rectangle((0, 1330, W, H), fill=k_((185, 180, 175)))       # kaldırım
        d.rectangle((90, 760, 990, 800), fill=k_((60, 110, 160)), outline=C, width=5)   # sığınak çatısı
        for px in (110, 960):
            d.rectangle((px - 10, 800, px + 10, 1420), fill=k_((150, 155, 165)), outline=C, width=4)
        d.rectangle((120, 820, 950, 1300), fill=k_((205, 225, 235)), outline=C, width=4)    # arka cam
        d.rounded_rectangle((260, 1180, 820, 1230), 14, fill=k_((140, 100, 70)), outline=C, width=5)   # bank
        d.rectangle((1000, 640, 1016, 1430), fill=k_((150, 155, 165)), outline=C, width=4)  # durak direği + tabela
        d.ellipse((945, 560, 1070, 685), fill=k_((40, 120, 200)), outline=C, width=5)
        d.rectangle((975, 605, 1040, 640), fill=k_((250, 250, 250)))
        return
    if yer == "stadyum":                                      # stadyum: dolu tribünler, projektörler, yeşil saha
        d.rectangle((0, 380, W, 1150), fill=k_((70, 75, 90)))     # tribün
        for y in range(400, 1150, 46):
            d.line([(0, y), (W, y)], fill=k_((55, 60, 72)), width=6)
            for x in range(10 + (y // 46 % 2) * 20, W, 40):
                renk = [(220, 50, 50), (250, 210, 60), (240, 240, 240), (60, 110, 220)][int(rng.integers(0, 4))]
                d.ellipse((x, y - 26, x + 26, y), fill=k_(renk))
        for px in (120, W - 120):                                # projektörler
            d.rectangle((px - 8, 120, px + 8, 400), fill=k_((150, 150, 160)), outline=C, width=4)
            d.rounded_rectangle((px - 70, 60, px + 70, 140), 10, fill=k_((200, 200, 210)), outline=C, width=5)
            for j in range(4):
                d.ellipse((px - 60 + j * 32, 75, px - 36 + j * 32, 125), fill=(255, 250, 210) if gece else k_((240, 240, 230)))
        d.rectangle((0, 1150, W, H), fill=k_((70, 160, 80)))     # saha çimi, beyaz çizgi
        for y in range(1150, H, 120):
            d.rectangle((0, y, W, y + 60), fill=k_((80, 175, 90)))
        d.line([(0, 1300), (W, 1300)], fill=k_((245, 245, 245)), width=10)
        d.rectangle((0, 1140, W, 1160), fill=k_((40, 40, 50)))   # reklam panosu şeridi
        return
    if yer == "kayak":                                        # kayak merkezi: karlı dağlar, çam ağaçları, teleferik
        d.polygon([(0, 1000), (260, 560), (520, 900), (800, 480), (W, 860), (W, 1330), (0, 1330)], fill=k_((235, 240, 250)))
        for tx, ty, tr in ((260, 560, 90), (800, 480, 110)):     # zirvede gölge tarafı
            d.polygon([(tx, ty), (tx + tr, ty + tr * 2), (tx + 10, ty + tr * 2.4)], fill=k_((200, 210, 230)))
        d.line([(0, 420), (W, 760)], fill=C, width=5)            # teleferik halatı ve sandalyeler
        for x in (180, 520, 860):
            yy = int(420 + (760 - 420) * x / W)
            d.line([(x, yy), (x, yy + 60)], fill=C, width=5)
            d.rounded_rectangle((x - 46, yy + 56, x + 46, yy + 90), 10, fill=k_((220, 60, 60)), outline=C, width=5)
        for j in range(9):                                       # karlı çamlar
            cx = int(rng.integers(30, W - 30))
            cy = int(rng.integers(1000, 1300))
            sc = rng.uniform(0.7, 1.1)
            d.rectangle((cx - 10 * sc, cy, cx + 10 * sc, cy + 40 * sc), fill=k_((110, 80, 60)))
            for kat in range(3):
                w_, y_ = (90 - kat * 22) * sc, cy - kat * 55 * sc
                d.polygon([(cx - w_, y_), (cx + w_, y_), (cx, y_ - 90 * sc)], fill=k_((50, 120, 80)), outline=C)
                d.polygon([(cx - w_ * 0.4, y_ - 55 * sc), (cx + w_ * 0.4, y_ - 55 * sc), (cx, y_ - 90 * sc)], fill=k_((250, 250, 255)))
        d.rectangle((0, 1330, W, H), fill=k_((245, 248, 255)))   # kar zemin, kayak izleri
        for x0 in (140, 420, 760):
            d.line([(x0, H), (x0 + 120, 1340)], fill=k_((205, 215, 235)), width=6)
            d.line([(x0 + 30, H), (x0 + 150, 1340)], fill=k_((205, 215, 235)), width=6)
        for j in range(60):                                      # kar taneleri
            fx_, fy_ = int(rng.integers(0, W)), int(rng.integers(0, 1300))
            d.ellipse((fx_ - 5, fy_ - 5, fx_ + 5, fy_ + 5), fill=(255, 255, 255))
        return
    if yer == "vapur":                                        # vapur güvertesi: deniz, karşı kıyı, korkuluk, martılar
        d.rectangle((0, 900, W, 1330), fill=k_((60, 120, 170)))
        x = -20                                                  # karşı kıyıda tepeler, kubbeler, ince kuleler
        d.polygon([(0, 905), (180, 830), (420, 860), (640, 800), (900, 850), (W, 820), (W, 905)], fill=k_((120, 130, 150)))
        for kx, kr in ((300, 70), (720, 90)):
            d.chord((kx - kr, 800 - kr // 2, kx + kr, 800 + kr), 180, 360, fill=k_((150, 155, 175)), outline=_kar((150, 155, 175), 0.8), width=4)
            d.rectangle((kx - kr, 830, kx + kr, 880), fill=k_((150, 155, 175)))
            for sg in (-1, 1):
                tx = kx + sg * (kr + 40)
                d.rectangle((tx - 8, 690, tx + 8, 880), fill=k_((160, 165, 185)))
                d.polygon([(tx - 9, 692), (tx + 9, 692), (tx, 640)], fill=k_((130, 135, 160)))
        for y in range(930, 1320, 60):                           # dalgalar
            for x in range(-40 + (y // 60 % 2) * 70, W, 150):
                d.arc((x, y, x + 100, y + 30), 200, 340, fill=k_((200, 225, 240)), width=5)
        for j in range(4):                                       # martılar
            mx_, my_ = int(rng.integers(80, W - 80)), int(rng.integers(260, 640))
            d.arc((mx_ - 40, my_, mx_, my_ + 30), 200, 340, fill=C, width=6)
            d.arc((mx_, my_, mx_ + 40, my_ + 30), 200, 340, fill=C, width=6)
        d.rectangle((0, 1330, W, H), fill=k_((165, 120, 80)))     # güverte tahtası
        for y in range(1360, H, 70):
            d.line([(0, y), (W, y)], fill=_kar((165, 120, 80), 0.8), width=4)
        d.rectangle((0, 1180, W, 1205), fill=k_((245, 245, 245)), outline=C, width=5)    # korkuluk
        d.rectangle((0, 1270, W, 1288), fill=k_((245, 245, 245)), outline=C, width=4)
        for x in range(20, W, 130):
            d.rectangle((x, 1180, x + 16, 1335), fill=k_((245, 245, 245)), outline=C, width=4)
        d.ellipse((W - 210, 1060, W - 110, 1160), fill=k_((235, 90, 60)), outline=C, width=6)   # can simidi
        d.ellipse((W - 180, 1090, W - 140, 1130), fill=k_((60, 120, 170)))
        return
    if yer == "lunapark":                                     # lunapark: dev dönme dolap, ışık zinciri, pamuk şeker
        mx, my, R = 760, 640, 380
        d.ellipse((mx - R, my - R, mx + R, my + R), outline=k_((230, 230, 235)), width=14)
        d.ellipse((mx - R + 40, my - R + 40, mx + R - 40, my + R - 40), outline=k_((200, 200, 210)), width=6)
        for i in range(12):                                   # kollar ve kabinler
            a = i * math.pi / 6
            ex, ey = mx + R * math.cos(a), my + R * math.sin(a)
            d.line([(mx, my), (ex, ey)], fill=k_((220, 220, 228)), width=6)
            renk = [(230, 70, 70), (70, 150, 230), (250, 200, 60), (90, 190, 110)][i % 4]
            d.rounded_rectangle((ex - 34, ey + 4, ex + 34, ey + 58), 12, fill=k_(renk), outline=C, width=5)
            if gece:
                d.ellipse((ex - 8, ey - 8, ex + 8, ey + 8), fill=(255, 235, 150))
        d.ellipse((mx - 34, my - 34, mx + 34, my + 34), fill=k_((200, 60, 70)), outline=C, width=6)
        d.polygon([(mx - 40, my), (mx - 170, 1300), (mx - 130, 1300)], fill=k_((180, 180, 190)), outline=C)
        d.polygon([(mx + 40, my), (mx + 170, 1300), (mx + 130, 1300)], fill=k_((180, 180, 190)), outline=C)
        for x0 in range(-20, W, 60):                          # ışık zinciri
            yy = 230 + 30 * math.sin(x0 / 90)
            renk = [(255, 90, 90), (255, 220, 90), (120, 220, 255), (140, 255, 150)][(x0 // 60) % 4]
            d.ellipse((x0 - 9, yy - 9, x0 + 9, yy + 9), fill=renk if gece else k_(renk))
        d.rectangle((60, 1100, 330, 1330), fill=k_((250, 245, 240)), outline=C, width=6)        # pamuk şeker tezgâhı
        for j in range(5):
            d.polygon([(60 + j * 54, 1100), (114 + j * 54, 1100), (87 + j * 54, 1040)],
                      fill=k_((240, 120, 170) if j % 2 == 0 else (250, 250, 250)), outline=C)
        for cx_ in (130, 200, 270):
            d.line([(cx_, 1220), (cx_, 1160)], fill=C, width=4)
            d.ellipse((cx_ - 26, 1120, cx_ + 26, 1170), fill=k_((250, 170, 210)), outline=C, width=3)
        d.rectangle((0, 1330, W, H), fill=k_((165, 150, 130)))
    elif yer == "pazar":                                        # semt pazarı: çizgili tenteli tezgâhlar, sebze meyve
        for x0 in range(-60, W, 230):                         # arkada apartmanlar
            h_ = int(rng.integers(380, 560))
            d.rectangle((x0, 1080 - h_, x0 + 210, 1080), fill=k_((205, 190, 170)), outline=C, width=5)
            for yy in range(1080 - h_ + 40, 1040, 90):
                for xx in (x0 + 30, x0 + 120):
                    d.rectangle((xx, yy, xx + 50, yy + 50), fill=(255, 215, 120) if gece else k_((140, 175, 200)),
                                outline=C, width=3)
        d.rectangle((0, 1080, W, H), fill=k_((165, 160, 155)))
        renkler = [(220, 60, 50), (40, 120, 200), (40, 150, 80), (240, 170, 40)]
        urunler = [(230, 60, 50), (250, 150, 40), (240, 220, 60), (110, 170, 60), (140, 60, 120)]
        for i, x0 in enumerate(range(-40, W, 280)):
            r_ = renkler[(i + int(rng.integers(0, 4))) % 4]
            for j in range(8):                                # çizgili tente
                x1 = x0 + j * 32
                d.polygon([(x1, 1080), (x1 + 32, 1080), (x1 + 40, 1170), (x1 + 8, 1170)],
                          fill=k_(r_ if j % 2 == 0 else (245, 245, 240)))
            d.line([(x0 + 10, 1170), (x0 + 10, 1420)], fill=C, width=8)
            d.line([(x0 + 250, 1170), (x0 + 250, 1420)], fill=C, width=8)
            d.rectangle((x0 + 4, 1300, x0 + 258, 1420), fill=k_((170, 120, 75)), outline=C, width=6)
            for k in range(3):                               # kasalarda ürünler
                kx = x0 + 18 + k * 80
                d.rectangle((kx, 1260, kx + 70, 1305), fill=k_((190, 145, 95)), outline=C, width=4)
                u = urunler[int(rng.integers(0, len(urunler)))]
                for m in range(4):
                    d.ellipse((kx + 4 + m * 16, 1238, kx + 24 + m * 16, 1262), fill=k_(u), outline=_kar(u, 0.7), width=2)
            if i % 2 == 0:                                   # fiyat kartonu
                d.rectangle((x0 + 90, 1200, x0 + 170, 1240), fill=k_((250, 248, 235)), outline=C, width=3)
                d.line([(x0 + 102, 1220), (x0 + 158, 1220)], fill=(200, 40, 40), width=6)
        d.rectangle((0, 1420, W, H), fill=k_((150, 145, 140)))
    elif yer == "plaj":                                         # deniz, dalga, kum, şemsiye
        d.rectangle((0, 1000, W, 1340), fill=k_((70, 150, 200)))
        for y in range(1030, 1320, 70):
            for x in range(-40, W, 160):
                d.arc((x, y, x + 120, y + 40), 200, 340, fill=k_((235, 245, 250)), width=6)
        if gece:                                              # ayın denizdeki yansıması: titrek parlak çizgiler
            for j, y in enumerate(range(1020, 1320, 26)):
                w_ = 50 + (j % 3) * 30 + j * 4
                d.line([(820 - w_ // 2, y), (820 + w_ // 2, y)], fill=(235, 230, 200), width=8)
        d.rectangle((0, 1320, W, H), fill=k_((236, 210, 150)))
        d.line([(830, 1180), (860, 1500)], fill=C, width=12)
        d.pieslice((660, 1080, 1020, 1320), 180, 360, fill=k_((230, 80, 70)), outline=C, width=8)
    elif yer == "koy":                                        # tepeler, alçak taş evler, çit
        for x0, r in ((-200, 520), (420, 640), (900, 480)):
            d.ellipse((x0, 1050, x0 + 2 * r, 1050 + r), fill=k_((110, 165, 90)), outline=_kar((110, 165, 90), 0.7), width=5)
        mx = int(rng.integers(620, 960))                      # tepenin ardında köy camisinin minaresi
        d.rectangle((mx - 16, 760, mx + 16, 1120), fill=k_((235, 230, 220)), outline=C, width=5)
        d.rectangle((mx - 26, 880, mx + 26, 905), fill=k_((235, 230, 220)), outline=C, width=4)
        d.polygon([(mx - 18, 762), (mx + 18, 762), (mx, 650)], fill=k_((120, 130, 150)), outline=C)
        d.chord((mx - 130, 1000, mx - 10, 1120), 180, 360, fill=k_((150, 160, 175)), outline=C, width=5)
        for i in range(int(rng.integers(3, 6))):              # tepelerde kuru ot balyaları
            bx = int(rng.integers(40, W - 120))
            by = int(rng.integers(1160, 1260))
            d.ellipse((bx, by, bx + 90, by + 60), fill=k_((225, 190, 100)), outline=C, width=4)
            d.arc((bx + 20, by + 12, bx + 70, by + 48), 0, 300, fill=_kar((225, 190, 100), 0.7), width=4)
        x = 30
        while x < W - 80:
            w = int(rng.integers(220, 300))
            h = int(rng.integers(260, 360))
            y0 = 1470 - h
            d.rectangle((x, y0, x + w, 1470), fill=k_((225, 205, 165)), outline=C, width=7)
            d.polygon([(x - 24, y0), (x + w + 24, y0), (x + w // 2, y0 - 120)], fill=k_((180, 80, 55)), outline=C)
            d.rectangle((x + w // 2 - 32, 1470 - 130, x + w // 2 + 32, 1470), fill=k_((120, 80, 50)), outline=C, width=5)
            d.rectangle((x + 24, y0 + 50, x + 84, y0 + 110), fill=(255, 215, 120) if gece else (120, 160, 190),
                        outline=C, width=5)
            x += w + int(rng.integers(60, 140))
        d.rectangle((0, 1470, W, H), fill=k_((150, 135, 95)))
        for x in range(0, W, 70):                              # tahta çit
            d.rectangle((x, 1420, x + 18, 1520), fill=k_((170, 125, 80)), outline=C, width=3)
        d.line([(0, 1450), (W, 1450)], fill=k_((170, 125, 80)), width=12)
    elif yer == "siper":                                      # toprak siper, kum torbaları
        for x in (int(rng.integers(120, 400)), int(rng.integers(650, 960))):   # uzakta yükselen ince duman
            for j in range(7):
                r_ = 22 + j * 9
                cy_ = 1200 - j * 70
                cx2 = x + j * 26 + int(10 * np.sin(j * 1.3 + x))     # rüzgârla yana kayar
                g_ = 175 + j * 7
                d.ellipse((cx2 - r_, cy_ - r_, cx2 + r_, cy_ + r_), fill=k_((g_, g_ - 4, g_ - 8)))
        x = 0                                                 # ufukta yıkık bina siluetleri
        while x < W:
            w = int(rng.integers(90, 170))
            h = int(rng.integers(80, 220))
            pts = [(x, 1300), (x, 1300 - h), (x + w * 0.3, 1300 - h + int(rng.integers(20, 60))),
                   (x + w * 0.6, 1300 - h - 20), (x + w, 1300 - h + 40), (x + w, 1300)]
            d.polygon(pts, fill=k_((105, 100, 100)), outline=C)
            x += w + int(rng.integers(40, 160))
        d.rectangle((0, 1300, W, H), fill=k_((125, 100, 70)))
        for x in range(30, W, 190):                           # dikenli tel ve kazıkları
            d.line([(x, 1200), (x - 8, 1320)], fill=k_((95, 70, 45)), width=12)
        for y in (1218, 1262):
            pts = [(x, y + (12 if (x // 24) % 2 else -12)) for x in range(0, W + 24, 24)]
            d.line(pts, fill=(70, 70, 75), width=4)
        for sira, y in enumerate((1330, 1385)):
            for x in range(-60 if sira else 0, W, 130):
                d.rounded_rectangle((x, y, x + 124, y + 58), 24, fill=k_((190, 170, 120)), outline=C, width=5)
    elif yer == "mezarlik":                                   # sade mezar taşları
        for i, x in enumerate(range(60, W, 210)):
            h = 150 + (i % 3) * 25
            y = 1450 - h + (i % 2) * 20
            d.rounded_rectangle((x, y, x + 110, 1470 + (i % 2) * 20), 40, fill=k_((175, 175, 170)), outline=C, width=6)
            d.line([(x + 30, y + 50), (x + 80, y + 50)], fill=_kar((175, 175, 170), 0.7), width=6)
    elif yer == "insaat":                                     # sarı vinç + iskele
        cx_ = 760
        d.rectangle((cx_, 150, cx_ + 46, 1700), fill=k_((240, 190, 40)), outline=C, width=5)
        for y in range(170, 1700, 70):
            d.line([(cx_, y), (cx_ + 46, y + 70)], fill=C, width=4)
        d.rectangle((140, 150, cx_ + 220, 196), fill=k_((240, 190, 40)), outline=C, width=5)
        d.line([(300, 196), (300, 560)], fill=C, width=4)
        d.rectangle((270, 560, 330, 610), fill=k_((150, 150, 155)), outline=C, width=4)
        for x in range(40, 520, 120):                          # iskele
            d.line([(x, 1100), (x, 1700)], fill=k_((150, 150, 160)), width=10)
        for y in range(1100, 1700, 150):
            d.line([(40, y), (520, y)], fill=k_((150, 150, 160)), width=10)
    elif yer == "istasyon":                                   # peronda bekleyen tren, sarı güvenlik çizgisi
        d.rectangle((0, 1180, W, 1680), fill=k_((200, 60, 55)), outline=C, width=9)
        d.rectangle((0, 1590, W, 1640), fill=k_((240, 235, 225)))
        for x in range(40, W, 210):
            d.rounded_rectangle((x, 1250, x + 160, 1440), 20, fill=(255, 215, 120) if gece else (150, 190, 215),
                                outline=C, width=7)
        d.rectangle((0, 1690, W, H), fill=k_((165, 160, 150)))
        d.rectangle((0, 1695, W, 1720), fill=(240, 205, 50))
    elif yer == "cati":                                       # çatı: korkuluk, su deposu, anten
        d.rectangle((60, 1080, 300, 1380), fill=k_((150, 120, 90)), outline=C, width=8)
        for x in (90, 270):
            d.line([(x, 1380), (x - 10, 1640)], fill=C, width=12)
        d.line([(880, 1640), (880, 980)], fill=C, width=8)
        for y, w in ((1020, 120), (1080, 90), (1140, 60)):
            d.line([(880 - w, y), (880 + w, y)], fill=C, width=6)
        d.rectangle((0, 1640, W, H), fill=k_((120, 115, 115)))
        d.rectangle((0, 1600, W, 1650), fill=k_((175, 165, 150)), outline=C, width=6)
    elif yer == "park":                                       # ahşap bank ve çöp kutusu
        for y in (1300, 1350):
            d.rounded_rectangle((180, y, 760, y + 34), 10, fill=k_((170, 110, 60)), outline=C, width=5)
        d.rounded_rectangle((180, 1400, 760, 1434), 10, fill=k_((170, 110, 60)), outline=C, width=5)
        for x in (220, 700):
            d.rectangle((x, 1290, x + 26, 1520), fill=k_((60, 60, 65)), outline=C, width=4)
        d.rectangle((880, 1360, 980, 1520), fill=k_((80, 120, 80)), outline=C, width=6)
    elif yer == "orman":                                      # çalılar, kütük, mantarlar
        for x, r in ((80, 110), (330, 90), (760, 120), (1000, 100)):
            d.ellipse((x - r, 1400 - r * 0.8, x + r, 1400 + r * 0.6), fill=k_((70, 130, 60)), outline=C, width=6)
        d.rounded_rectangle((480, 1440, 760, 1500), 26, fill=k_((120, 80, 45)), outline=C, width=6)
        d.ellipse((730, 1440, 790, 1500), fill=k_((180, 140, 90)), outline=C, width=5)
        for x in (420, 860):
            d.rectangle((x - 8, 1480, x + 8, 1520), fill=(240, 235, 220))
            d.chord((x - 30, 1455, x + 30, 1500), 180, 360, fill=k_((210, 50, 45)), outline=C, width=4)
    elif yer == "yol":                                        # asfalt ve kesik çizgi
        d.rectangle((0, 1700, W, H), fill=k_((90, 90, 95)))
        for x in range(0, W, 200):
            d.rectangle((x + 20, 1800, x + 130, 1818), fill=(245, 240, 220))


def _mekan_esyalari(d, yer: str, duvar: tuple, rng, gece: bool = False) -> None:
    """Mekânı ilk bakışta tanıtan duvar eşyaları (karakterlerin arkasında, üst yarıda kalan yerlere)."""
    C = (70, 45, 35)
    W = 1080
    dis = (30, 40, 80) if gece else (170, 210, 235)
    if yer == "ucak":                                           # üstte bagaj dolabı, oval pencereler, koltuk sırtları
        d.rectangle((0, 120, W, 330), fill=(225, 225, 220), outline=C, width=8)
        for x in range(0, W, 270):
            d.line([(x, 120), (x, 330)], fill=C, width=5)
        for x in range(90, W, 260):
            d.ellipse((x, 470, x + 110, 640), fill=(235, 235, 230), outline=C, width=8)
            d.ellipse((x + 16, 488, x + 94, 622), fill=dis)
        for x in range(-40, W, 230):
            d.rounded_rectangle((x, 1080, x + 200, 1460), 40, fill=(60, 90, 160), outline=C, width=7)
            d.rounded_rectangle((x + 30, 1100, x + 170, 1170), 20, fill=(240, 240, 235), outline=C, width=5)
    elif yer in ("otobus", "metro"):                            # geniş camlar, tutunma direği ve askılar, koltuklar
        d.rectangle((0, 330, W, 860), fill=dis, outline=C, width=10)
        for x in range(0, W, 270):
            d.rectangle((x - 8, 330, x + 8, 860), fill=(200, 200, 205), outline=C, width=4)
        if not gece:
            for x in range(20, W, 160):                         # camdan görünen binalar
                h = int(rng.integers(160, 320))
                d.rectangle((x, 860 - h, x + 120, 860), fill=(205, 175, 150))
        d.line([(0, 230), (W, 230)], fill=(200, 200, 205), width=16)
        for x in range(80, W, 160):
            d.line([(x, 230), (x, 290)], fill=(90, 90, 95), width=5)
            d.ellipse((x - 22, 290, x + 22, 334), outline=(90, 90, 95), width=7)
        for x in (150, 930):
            d.rectangle((x - 12, 230, x + 12, 1460), fill=(235, 200, 60), outline=C, width=4)
        for x in range(-30, W, 250):
            d.rounded_rectangle((x, 1150, x + 210, 1460), 30, fill=(180, 60, 60) if yer == "otobus" else (60, 120, 170),
                                outline=C, width=6)
        return
    elif yer == "bowling":                                      # bowling salonu: mor duvar, neon şeritler, uzayan cilalı pistler, uçta beyaz lobutlar, skor ekranları
        d.rectangle((0, 0, W, 1250), fill=(60, 50, 90))
        for j, renk_ in enumerate(((240, 80, 200), (80, 220, 240), (250, 220, 80))):                # neon şeritler
            d.line([(0, 120 + j * 50), (W, 120 + j * 50)], fill=renk_, width=10)
        for j in range(4):                                                                         # skor ekranları
            x0 = 60 + j * 260
            d.rectangle((x0, 300, x0 + 200, 420), fill=(20, 20, 40), outline=C, width=6)
            for q_ in range(4):
                d.rectangle((x0 + 15 + q_ * 46, 320, x0 + 52 + q_ * 46, 360), outline=(80, 220, 240), width=3)
            d.text((x0 + 70, 370), "X", fill=(250, 220, 80))
        ufuk_ = 640
        d.rectangle((0, ufuk_ - 30, W, ufuk_), fill=(30, 25, 45))                                    # pist sonu karanlık
        for j in range(5):                                                                         # pistler (perspektif)
            xu0, xu1 = W / 2 + (j - 2.5) * 130, W / 2 + (j - 1.5) * 130
            xa0, xa1 = W / 2 + (j - 2.5) * 520, W / 2 + (j - 1.5) * 520
            d.polygon([(xu0, ufuk_), (xu1, ufuk_), (xa1, 1250), (xa0, 1250)], fill=(225, 185, 130) if j % 2 else (215, 170, 115), outline=C)
            cx_ = (xu0 + xu1) / 2
            for q_, (ox_, oy_) in enumerate(((0, 0), (-14, -10), (14, -10), (-28, -20), (0, -20), (28, -20))):   # lobutlar
                d.ellipse((cx_ + ox_ - 7, ufuk_ - 40 + oy_, cx_ + ox_ + 7, ufuk_ - 8 + oy_), fill=(250, 250, 250), outline=C, width=2)
                d.line([(cx_ + ox_ - 6, ufuk_ - 30 + oy_), (cx_ + ox_ + 6, ufuk_ - 30 + oy_)], fill=(220, 40, 50), width=3)
        for j in range(4):                                                                         # oluklar
            xu_, xa_ = W / 2 + (j - 1.5) * 130, W / 2 + (j - 1.5) * 520
            d.line([(xu_, ufuk_), (xa_, 1250)], fill=(40, 35, 60), width=14)
        d.ellipse((W / 2 - 60, 1060, W / 2 + 60, 1180), fill=(60, 90, 220), outline=C, width=6)    # yuvarlanan top
        for x_, y_ in ((W / 2 - 18, 1095), (W / 2 + 10, 1090), (W / 2 - 4, 1120)):
            d.ellipse((x_ - 9, y_ - 9, x_ + 9, y_ + 9), fill=(20, 20, 40))
        return
    elif yer == "sera":                                         # sera: cam paneller ve ince demir çerçeve, sarkan sarmaşıklar, rafta saksılar, kocaman yapraklar
        d.rectangle((0, 0, W, 1250), fill=(205, 235, 225))
        for j in range(7):                                                                         # cam paneller
            x0 = j * W / 6
            d.line([(x0, 0), (x0, 1000)], fill=(90, 110, 100), width=10)
        for y_ in (240, 520, 800):
            d.line([(0, y_), (W, y_)], fill=(90, 110, 100), width=8)
        for j in range(6):                                                                         # cam parıltısı
            x0 = 40 + j * W / 6
            d.line([(x0, 80), (x0 + 60, 20)], fill=(255, 255, 255), width=8)
        for x_ in range(30, W, 70):                                                                # sarkan sarmaşıklar
            uz_ = 120 + (x_ * 37) % 180
            d.line([(x_, 0), (x_ + 10, uz_)], fill=(60, 140, 70), width=6)
            for q_ in range(0, uz_, 40):
                d.ellipse((x_ - 14 + q_ % 20, q_, x_ + 14 + q_ % 20, q_ + 22), fill=(90, 180, 90), outline=C, width=3)
        d.rectangle((0, 900, W, 950), fill=(150, 105, 70), outline=C, width=6)                     # raf
        for j, x_ in enumerate(range(70, W, 140)):                                                 # saksılar ve çiçekler
            d.polygon([(x_ - 45, 820), (x_ + 45, 820), (x_ + 32, 900), (x_ - 32, 900)], fill=(200, 110, 70), outline=C)
            for a_ in (-30, 0, 30):
                d.ellipse((x_ + a_ - 22, 740 - abs(a_), x_ + a_ + 22, 800 - abs(a_)), fill=(80, 170, 90), outline=C, width=4)
            d.ellipse((x_ - 18, 700, x_ + 18, 736), fill=((240, 90, 120), (250, 200, 60), (170, 110, 220))[j % 3], outline=C, width=4)
        for x_, s_ in ((-40, 1), (W + 40, -1)):                                                    # önde kocaman yapraklar
            for q_ in range(3):
                d.polygon([(x_, 1250), (x_ + s_ * (220 + q_ * 60), 980 - q_ * 120), (x_ + s_ * (120 + q_ * 40), 1250)], fill=(50, 130 + q_ * 20, 70), outline=C)
        return
    elif yer == "sirk":                                         # sirk çadırı: kırmızı-beyaz dilimli tavan, bayrak dizisi, spot ışıkları, kum serili arena halkası
        for j in range(12):                                                                        # çadır dilimleri tepe noktasında birleşir
            x0 = j * W / 12
            d.polygon([(W / 2, -80), (x0, 700), (x0 + W / 12, 700)], fill=(210, 50, 60) if j % 2 == 0 else (245, 240, 235))
        d.line([(0, 700), (W, 700)], fill=C, width=8)
        for j in range(14):                                                                        # bayrak dizisi
            x_ = 40 + j * 75
            yy_ = 260 + 40 * math.sin(j * 0.45)
            d.polygon([(x_, yy_), (x_ + 60, yy_ + 6), (x_ + 30, yy_ + 60)], fill=((250, 210, 60), (60, 140, 230), (90, 200, 110))[j % 3], outline=C)
        d.line([(40 + 75 * j + (0 if j == 0 else 0), 260 + 40 * math.sin(j * 0.45)) for j in range(15)], fill=C, width=4)
        for x_ in (180, 900):                                                                      # spot ışıkları
            d.polygon([(x_, 60), (x_ - 160, 1160), (x_ + 160, 1160)], fill=(255, 245, 200))
            d.ellipse((x_ - 40, 30, x_ + 40, 100), fill=(70, 70, 80), outline=C, width=5)
        d.ellipse((40, 950, W - 40, 1250), fill=(225, 195, 140), outline=(200, 40, 50), width=26)  # arena halkası
        for x_, y_ in ((300, 860), (780, 860)):                                                    # renkli kasnaklar / küçük platformlar
            d.ellipse((x_ - 70, y_ - 20, x_ + 70, y_ + 20), fill=(60, 140, 230), outline=C, width=5)
            d.rectangle((x_ - 60, y_, x_ + 60, y_ + 80), fill=(250, 210, 60), outline=C, width=5)
        return
    elif yer == "akvaryum":                                     # akvaryum: duvar boyu mavi cam tank, yosunlar, kabarcıklar, renkli balıklar, köpekbalığı silueti
        d.rectangle((40, 140, W - 40, 1180), fill=(40, 120, 190), outline=C, width=12)              # tank
        for y in range(140, 1180, 70):
            d.rectangle((52, y, W - 52, y + 35), fill=(50, 135, 205))                                  # ışık bantları
        d.polygon([(52, 1180), (W - 52, 1180), (W - 52, 1080), (800, 1040), (500, 1090), (200, 1050), (52, 1090)], fill=(220, 200, 150))   # kum
        for x in (120, 260, 820, 960):                                                                # yosunlar
            pts = [(x + 25 * math.sin(j * 0.8 + x), 1080 - j * 60) for j in range(9)]
            d.line(pts, fill=(60, 160, 90), width=22)
        d.polygon([(360, 330), (640, 300), (720, 340), (640, 380), (360, 360), (300, 300)], fill=(70, 90, 120))     # köpekbalığı silueti
        d.polygon([(520, 300), (560, 230), (590, 305)], fill=(70, 90, 120))
        for i_, (bx, by, ren) in enumerate(((220, 520, (250, 150, 40)), (780, 460, (240, 220, 60)), (600, 640, (230, 90, 110)),
                                            (330, 760, (250, 150, 40)), (880, 720, (120, 200, 240)), (500, 880, (240, 220, 60)))):
            yon = 1 if i_ % 2 == 0 else -1
            d.ellipse((bx - 45, by - 25, bx + 45, by + 25), fill=ren, outline=C, width=4)            # balık gövdesi
            d.polygon([(bx - yon * 40, by), (bx - yon * 80, by - 28), (bx - yon * 80, by + 28)], fill=ren, outline=C)   # kuyruk
            d.ellipse((bx + yon * 22 - 6, by - 10, bx + yon * 22 + 6, by + 2), fill=(20, 20, 20))     # göz
        for j in range(22):                                                                           # kabarcıklar
            x_, y_ = 90 + (j * 157) % 900, 1000 - (j * 97) % 820
            d.ellipse((x_ - 9, y_ - 9, x_ + 9, y_ + 9), outline=(200, 235, 255), width=3)
        d.rectangle((0, 1180, W, 1260), fill=(50, 60, 80), outline=C, width=6)                       # tank altı
        return
    elif yer == "muze":                                         # müze: yüksek salon, ortada dinozor iskeleti, kadife kordonlu direkler, kaideler
        for x in (60, 1020):                                                                       # sütunlar
            d.rectangle((x - 36, 120, x + 36, 1200), fill=(240, 236, 226), outline=C, width=8)
            d.rectangle((x - 50, 100, x + 50, 140), fill=(230, 224, 210), outline=C, width=6)
        d.rectangle((140, 120, 940, 210), fill=(200, 60, 60), outline=C, width=6)               # sergi afişi
        for j in range(5):
            d.ellipse((260 + j * 120, 150, 300 + j * 120, 180), fill=(250, 230, 200))
        K_ = (245, 240, 228)
        bx, by = 540, 600                                                                          # dinozor iskeleti (yandan)
        d.rectangle((bx - 420, by - 260, bx + 470, by + 300), fill=(70, 75, 90), outline=C, width=8)     # koyu sergi duvarı
        for j in range(3):
            d.ellipse((bx - 300 + j * 300, by - 250, bx - 200 + j * 300, by - 200), fill=(250, 235, 170))   # spot ışıkları
        d.line([(bx - 330, by + 40), (bx - 150, by - 40), (bx + 60, by - 60), (bx + 220, by - 10)], fill=C, width=34)
        d.line([(bx - 330, by + 40), (bx - 150, by - 40), (bx + 60, by - 60), (bx + 220, by - 10)], fill=K_, width=24)   # omurga+kuyruk
        for j in range(7):                                                                         # kaburgalar
            xx = bx - 110 + j * 40
            d.arc((xx - 30, by - 70, xx + 30, by + 110), 20, 160, fill=K_, width=14)
        d.line([(bx + 220, by - 10), (bx + 290, by - 140)], fill=K_, width=22)                     # boyun
        d.polygon([(bx + 250, by - 200), (bx + 400, by - 190), (bx + 410, by - 140), (bx + 280, by - 110)], fill=K_, outline=C)   # kafatası
        d.ellipse((bx + 300, by - 185, bx + 330, by - 160), fill=C)                               # göz çukuru
        for j in range(5):
            d.polygon([(bx + 300 + j * 20, by - 140), (bx + 310 + j * 20, by - 120), (bx + 320 + j * 20, by - 140)], fill=(255, 255, 255), outline=C)
        for x0, x1 in ((bx - 80, bx - 120), (bx - 10, bx + 20), (bx + 120, bx + 100), (bx + 170, bx + 200)):   # bacaklar
            d.line([(x0, by), (x1, by + 220), (x1 + 30, by + 300)], fill=K_, width=20)
            d.line([(x1 + 30, by + 300), (x1 + 70, by + 300)], fill=K_, width=14)
        d.rectangle((bx - 380, by + 300, bx + 460, by + 340), fill=(110, 100, 95), outline=C, width=6)   # sergi kaidesi
        for x in (120, 400, 680, 960):                                                             # kordon direkleri
            d.rectangle((x - 10, 1020, x + 10, 1160), fill=(200, 170, 60), outline=C, width=3)
            d.ellipse((x - 18, 1000, x + 18, 1036), fill=(220, 190, 70), outline=C, width=3)
        for x0, x1 in ((120, 400), (400, 680), (680, 960)):
            d.arc((x0, 960, x1, 1080), 20, 160, fill=(170, 30, 40), width=12)                      # kadife kordon
        return
    elif yer == "pastane":                                      # pastane: raflarda ekmek ve kurabiye, camlı tezgâhta pastalar, çizgili tente
        for x in range(0, W, 120):                                                     # çizgili tente
            d.rectangle((x, 120, x + 60, 260), fill=(230, 90, 110))
            d.rectangle((x + 60, 120, x + 120, 260), fill=(250, 245, 240))
        for x in range(0, W, 60):
            d.pieslice((x, 230, x + 60, 290), 0, 180, fill=(230, 90, 110) if (x // 60) % 2 == 0 else (250, 245, 240), outline=C, width=3)
        d.line([(0, 260), (W, 260)], fill=C, width=5)
        for y in (400, 600):                                                             # raflar
            d.rectangle((60, y, 1020, y + 22), fill=(170, 120, 80), outline=C, width=5)
            for x in range(90, 1000, 120):
                if (x // 120 + y // 200) % 2 == 0:
                    d.ellipse((x, y - 70, x + 100, y), fill=(215, 160, 90), outline=C, width=5)          # somun ekmek
                    for j in range(3):
                        d.line([(x + 25 + j * 22, y - 55), (x + 35 + j * 22, y - 20)], fill=(170, 110, 60), width=4)
                else:
                    for j in range(3):
                        d.ellipse((x + j * 30, y - 34, x + j * 30 + 34, y), fill=(200, 150, 100), outline=C, width=4)   # kurabiye
                        d.ellipse((x + j * 30 + 12, y - 22, x + j * 30 + 18, y - 16), fill=(80, 50, 30))
        d.rectangle((40, 820, W - 40, 1120), fill=(220, 235, 240), outline=C, width=8)      # camlı tezgâh
        d.line([(40, 960), (W - 40, 960)], fill=(170, 190, 200), width=5)
        for i_, x in enumerate(range(110, W - 120, 210)):                                    # tezgâhtaki pastalar
            ren = ((240, 170, 190), (120, 70, 50), (250, 240, 220), (230, 120, 80))[i_ % 4]
            d.rectangle((x, 880, x + 150, 950), fill=ren, outline=C, width=5)
            d.ellipse((x, 865, x + 150, 895), fill=_ac(ren, 0.25), outline=C, width=4)
            d.ellipse((x + 62, 850, x + 88, 876), fill=(210, 40, 50), outline=C, width=3)       # çilek
            d.line([(x + 30, 1000), (x + 120, 1000)], fill=(250, 250, 250), width=3)
        d.line([(80, 850), (300, 1100)], fill=(250, 250, 255), width=6)                    # cam parlaması
        return
    elif yer == "hamam":                                        # hamam: kubbe ve yıldız pencereler, mermer göbek taşı, kurna, buhar
        d.pieslice((-60, -420, W + 60, 620), 0, 180, fill=(225, 220, 210), outline=C, width=10)   # kubbe
        for x, y in ((200, 120), (380, 60), (540, 40), (700, 60), (880, 120), (300, 200), (540, 160), (780, 200)):
            pts = [(x + (26 if j % 2 == 0 else 11) * math.cos(j * math.pi / 5 - math.pi / 2),
                    y + (26 if j % 2 == 0 else 11) * math.sin(j * math.pi / 5 - math.pi / 2)) for j in range(10)]
            d.polygon(pts, fill=(255, 245, 190) if not gece else (120, 140, 190), outline=C)       # yıldız pencereler
        for x in (60, 1020):                                                                       # mermer sütunlar
            d.rectangle((x - 40, 300, x + 40, 1200), fill=(240, 238, 232), outline=C, width=8)
        for x in range(160, 960, 120):                                                             # duvar mermer kaplama
            d.line([(x, 640), (x, 1150)], fill=(215, 210, 200), width=4)
        d.line([(100, 900), (980, 900)], fill=(215, 210, 200), width=4)
        d.ellipse((150, 1180, 930, 1360), fill=(245, 243, 238), outline=C, width=10)              # göbek taşı
        d.ellipse((190, 1200, 890, 1320), outline=(215, 210, 200), width=5)
        for kx in (200, 880):                                                                      # kurnalar
            d.pieslice((kx - 90, 980, kx + 90, 1140), 0, 180, fill=(235, 232, 225), outline=C, width=7)
            d.rectangle((kx - 12, 920, kx + 12, 990), fill=(200, 170, 80), outline=C, width=4)    # pirinç musluk
            d.line([(kx, 990), (kx, 1060)], fill=(150, 200, 230), width=6)                       # akan su
        for j in range(6):                                                                         # buhar
            bx, by = 180 + j * 150, 760 + (j % 3) * 60
            d.ellipse((bx - 90, by - 40, bx + 90, by + 40), fill=(250, 250, 250))
        return
    elif yer == "kuafor":                                       # ampullü aynalar, tezgâh
        for x in (90, 600):
            d.rectangle((x, 260, x + 390, 880), fill=(205, 225, 235), outline=C, width=12)
            d.line([(x + 60, 320), (x + 200, 460)], fill=(245, 250, 255), width=10)
            for bx in range(x + 30, x + 390, 70):
                d.ellipse((bx - 14, 232, bx + 14, 260), fill=(255, 235, 160), outline=C, width=3)
        d.rectangle((40, 900, W - 40, 980), fill=(240, 240, 235), outline=C, width=7)
        for x in (180, 720):                                    # kuaför koltukları
            d.rounded_rectangle((x, 1080, x + 200, 1290), 30, fill=(60, 60, 70), outline=C, width=7)
            d.rounded_rectangle((x - 20, 1260, x + 220, 1340), 20, fill=(70, 70, 80), outline=C, width=7)
            d.rectangle((x + 90, 1340, x + 110, 1440), fill=(180, 180, 185), outline=C, width=4)
            d.ellipse((x + 30, 1420, x + 170, 1460), fill=(180, 180, 185), outline=C, width=4)
        for x in (420, 470):                                    # tezgâhta makas ve tarak
            d.ellipse((x, 870, x + 26, 896), outline=C, width=5)
        d.line([(446, 880), (520, 860)], fill=(150, 150, 160), width=6)
        return
    elif yer == "karakol":                                      # mavi şerit ve ilan panosu
        d.rectangle((0, 1050, W, 1120), fill=(50, 80, 150))
        d.rectangle((560, 230, 960, 620), fill=(185, 140, 90), outline=C, width=9)
        for i, (x, y) in enumerate(((590, 260), (720, 280), (840, 255), (610, 430), (760, 420))):
            d.rectangle((x, y, x + 100, y + 140), fill=(245, 240, 225), outline=C, width=4)
            d.ellipse((x + 40, y - 6, x + 60, y + 14), fill=(210, 50, 50))
        d.rectangle((560, 1200, 1060, 1250), fill=(110, 100, 95), outline=C, width=6)          # masa
        d.rectangle((580, 1250, 1040, 1450), fill=(95, 90, 85), outline=C, width=6)
        d.rounded_rectangle((640, 1090, 780, 1200), 10, fill=(40, 45, 55), outline=C, width=5)  # ekran
        d.chord((880, 1130, 960, 1210), 180, 360, fill=(40, 90, 220), outline=C, width=4)       # tepe lambası
        d.rectangle((880, 1170, 960, 1200), fill=(50, 50, 55), outline=C, width=4)
    elif yer in ("ev", "salon"):                                # arkada koltuk ve saksı bitkisi
        renk = (150, 70, 60) if not gece else (100, 50, 45)
        d.rounded_rectangle((90, 1100, 990, 1300), 50, fill=_kar(renk, 0.85), outline=C, width=8)   # sırt
        d.rounded_rectangle((60, 1230, 1020, 1420), 40, fill=renk, outline=C, width=8)            # oturak
        for x in (60, 900):
            d.rounded_rectangle((x - 20, 1160, x + 140, 1430), 40, fill=_kar(renk, 0.92), outline=C, width=8)
        for x in (330, 560):
            d.rounded_rectangle((x, 1140, x + 190, 1260), 30, fill=(235, 200, 110), outline=C, width=6)  # yastıklar
        d.rectangle((960, 860, 1060, 1000), fill=(190, 110, 70), outline=C, width=6)                # saksı
        for a in (-60, -25, 10, 45):
            r = math.radians(a - 90)
            d.ellipse((1010 + 120 * math.cos(r) - 40, 860 + 140 * math.sin(r) - 70,
                       1010 + 120 * math.cos(r) + 40, 860 + 140 * math.sin(r) + 70), fill=(80, 150, 80), outline=C,
                      width=5)
    elif yer == "yatak_odasi":                                  # arkada gardırop ve komodinde gece lambası
        d.rectangle((40, 600, 330, 1450), fill=(170, 120, 80), outline=C, width=9)
        d.line([(185, 600), (185, 1450)], fill=C, width=6)
        for x in (160, 210):
            d.ellipse((x - 10, 1000, x + 10, 1020), fill=(230, 200, 90), outline=C, width=3)
        d.rectangle((830, 1180, 1040, 1450), fill=(160, 110, 75), outline=C, width=8)
        d.line([(835, 1310), (1035, 1310)], fill=C, width=5)
        d.rectangle((920, 1080, 950, 1180), fill=(90, 90, 95))
        d.polygon([(860, 1080), (1010, 1080), (980, 980), (890, 980)], fill=(255, 225, 150) if gece else (240, 220, 180),
                  outline=C)
    elif yer == "mutfak":                                       # tezgâh, ocak ve buzdolabı
        d.rectangle((0, 1150, 760, 1450), fill=(200, 170, 130), outline=C, width=8)
        d.rectangle((0, 1120, 760, 1160), fill=(235, 230, 220), outline=C, width=6)
        d.rectangle((260, 1060, 520, 1125), fill=(60, 60, 65), outline=C, width=6)              # ocak
        for x in (310, 450):
            d.ellipse((x - 30, 1075, x + 30, 1105), outline=(200, 80, 50), width=6)
        d.rounded_rectangle((800, 620, 1060, 1450), 24, fill=(230, 235, 240), outline=C, width=9)  # buzdolabı
        d.line([(800, 900), (1060, 900)], fill=C, width=7)
        for y in (760, 1000):
            d.rectangle((830, y, 850, y + 90), fill=(150, 150, 160))
    elif yer == "otel":                                         # resepsiyon tezgâhı, zil ve anahtar dolabı
        d.rectangle((60, 1080, 1020, 1300), fill=(120, 75, 45), outline=C, width=9)
        d.rectangle((60, 1060, 1020, 1090), fill=(200, 160, 90), outline=C, width=5)
        d.chord((480, 1010, 580, 1080), 180, 360, fill=(230, 195, 80), outline=C, width=5)
        for i in range(6):                                      # tezgâh önünde asılı oda anahtarları
            x = 160 + i * 130
            d.line([(x, 1100), (x, 1150)], fill=C, width=4)
            d.ellipse((x - 14, 1150, x + 14, 1178), fill=(230, 195, 80), outline=C, width=4)
            d.rectangle((x - 18, 1178, x + 18, 1220), fill=(200, 60, 60), outline=C, width=3)
    elif yer == "asansor":                                      # kat göstergesi ve düğme paneli
        d.rectangle((420, 120, 660, 230), fill=(30, 30, 35), outline=C, width=8)
        d.text((500, 135), "5", fill=(255, 90, 60), font=_kalin_font(80))
        d.rectangle((860, 520, 990, 980), fill=(190, 190, 195), outline=C, width=7)
        for i in range(6):
            for j in range(2):
                d.ellipse((885 + j * 56, 550 + i * 70, 925 + j * 56, 590 + i * 70), fill=(235, 235, 230), outline=C,
                          width=4)
        d.line([(540, 260), (540, 1450)], fill=_kar(duvar, 0.6), width=8)
    if yer in ("malikane", "saray"):                            # mermer şömine, içinde yanan ateş
        d.rectangle((640, 1080, 1040, 1450), fill=(230, 225, 215), outline=C, width=9)
        d.rectangle((610, 1050, 1070, 1100), fill=(240, 235, 225), outline=C, width=8)
        d.rectangle((720, 1180, 960, 1450), fill=(40, 30, 28), outline=C, width=7)
        for dx, h_, r in ((-60, 140, (240, 120, 40)), (0, 190, (250, 170, 50)), (60, 130, (240, 120, 40))):
            d.polygon([(840 + dx - 45, 1440), (840 + dx + 45, 1440), (840 + dx, 1440 - h_)], fill=r)
        d.polygon([(810, 1440), (870, 1440), (840, 1330)], fill=(255, 230, 130))
        d.rectangle((700, 950, 780, 1050), fill=(205, 165, 80), outline=C, width=5)       # şömine üstünde çerçeve
    if yer in ("malikane", "otel", "saray"):                    # tavanda avize
        d.line([(540, 0), (540, 120)], fill=C, width=6)
        d.ellipse((400, 110, 680, 220), fill=(235, 200, 110), outline=C, width=7)
        for x in range(420, 680, 52):
            d.line([(x, 200), (x, 290)], fill=(250, 240, 200), width=6)
            d.ellipse((x - 12, 280, x + 12, 312), fill=(255, 240, 180), outline=C, width=3)
    if yer == "ameliyathane":                                   # tavanda ameliyat lambası, kalp monitörü
        d.line([(540, 0), (540, 110)], fill=C, width=12)
        d.ellipse((330, 90, 750, 250), fill=(225, 230, 235), outline=C, width=9)
        for x in (420, 540, 660):
            d.ellipse((x - 46, 140, x + 46, 210), fill=(255, 250, 220), outline=C, width=5)
        d.rectangle((760, 520, 1020, 720), fill=(30, 40, 45), outline=C, width=9)
        d.line([(780, 640), (840, 640), (860, 570), (885, 690), (905, 620), (1000, 620)], fill=(90, 240, 120), width=6)
        d.rectangle((880, 720, 900, 1450), fill=(150, 150, 155))
        return
    if yer in ("hastane", "ameliyathane"):
        d.rounded_rectangle((420, 200, 660, 440), 20, fill=(245, 245, 240), outline=C, width=9)
        d.rectangle((510, 240, 570, 400), fill=(60, 170, 110))
        d.rectangle((460, 290, 620, 350), fill=(60, 170, 110))
        for x in (60, 900):                                   # serum askısı / perde
            d.line([(x + 60, 300), (x + 60, 1450)], fill=C, width=10)
            d.rounded_rectangle((x + 20, 330, x + 100, 450), 16, fill=(215, 235, 245), outline=C, width=6)
        d.rectangle((720, 620, 900, 760), fill=(30, 40, 45), outline=C, width=8)     # kalp monitörü
        d.line([(735, 700), (770, 700), (785, 650), (805, 740), (820, 685), (885, 685)], fill=(90, 240, 120), width=5)
        d.line([(810, 760), (810, 820)], fill=C, width=8)
        d.rectangle((160, 1220, 400, 1450), fill=(235, 235, 235), outline=C, width=7)  # komodin, üstünde çiçek
        d.rectangle((250, 1150, 310, 1220), fill=(170, 210, 230), outline=C, width=5)
        for dx in (-30, 0, 30):
            d.ellipse((280 + dx - 22, 1100, 280 + dx + 22, 1144), fill=(240, 120, 150), outline=C, width=4)
    elif yer == "market":
        renk = [(210, 60, 60), (240, 190, 60), (70, 130, 200), (90, 170, 90), (230, 130, 60), (200, 90, 160)]
        for y in (220, 470, 720, 970):
            d.rectangle((0, y + 190, W, y + 215), fill=(150, 110, 70), outline=C, width=6)
            x = 10
            while x < W:
                g = int(rng.integers(50, 90))
                h = int(rng.integers(100, 180))
                d.rounded_rectangle((x, y + 190 - h, x + g, y + 190), 8, fill=renk[int(rng.integers(0, 6))],
                                    outline=C, width=5)
                x += g + 8
        d.polygon([(740, 1250), (1020, 1250), (990, 1390), (770, 1390)], outline=(150, 150, 160), width=10)   # araba
        for i in range(1, 5):
            d.line([(740 + i * 56, 1250), (770 + i * 44, 1390)], fill=(150, 150, 160), width=5)
        d.line([(1020, 1250), (1060, 1200)], fill=(150, 150, 160), width=10)
        for x in (790, 970):
            d.ellipse((x - 18, 1400, x + 18, 1436), fill=(50, 50, 55))
    elif yer in ("banka", "kuyumcu"):
        if yer == "banka":                                    # kasa kapısı
            d.ellipse((620, 220, 1000, 600), fill=(165, 170, 175), outline=C, width=12)
            d.ellipse((740, 340, 880, 480), fill=(130, 135, 140), outline=C, width=8)
            for a in range(0, 360, 60):
                r = math.radians(a)
                d.line([(810, 410), (810 + 110 * math.cos(r), 410 + 110 * math.sin(r))], fill=C, width=10)
        d.rectangle((0, 980, W, 1100), fill=(120, 80, 50), outline=C, width=9)   # tezgâh
        d.rectangle((0, 900, W, 985), fill=(200, 230, 235), outline=C, width=6)
        if yer == "banka":                                    # gişe camı bölmeleri ve sıra numarası ekranı
            for x in range(0, W, 270):
                d.line([(x, 640), (x, 985)], fill=C, width=8)
            d.rectangle((0, 640, W, 900), outline=C, width=6)
            d.rounded_rectangle((90, 240, 330, 380), 14, fill=(30, 30, 35), outline=C, width=8)
            d.text((140, 255), "A27", fill=(255, 90, 60), font=_kalin_font(80))
        if yer == "kuyumcu":
            for x in range(60, W, 130):
                d.ellipse((x, 920, x + 60, 975), outline=(230, 190, 60), width=10)
            for x in range(110, W, 260):                          # vitrinde parıltılar
                cx_, cy_ = x, 930
                d.polygon([(cx_, cy_ - 22), (cx_ + 6, cy_ - 6), (cx_ + 22, cy_), (cx_ + 6, cy_ + 6), (cx_, cy_ + 22),
                           (cx_ - 6, cy_ + 6), (cx_ - 22, cy_), (cx_ - 6, cy_ - 6)], fill=(255, 255, 240))
            d.rectangle((0, 1100, W, 1450), fill=(70, 30, 35))       # kırmızı kadife tezgâh önü
            for x in range(40, W, 260):
                d.rectangle((x, 220, x + 200, 700), fill=(110, 40, 45), outline=C, width=8)
                for y in (300, 420, 540, 640):
                    d.ellipse((x + 70, y, x + 130, y + 50), outline=(235, 195, 70), width=9)
    elif yer == "mahkeme":
        d.rectangle((0, 820, W, 1060), fill=(110, 70, 40), outline=C, width=10)   # hâkim kürsüsü
        d.rectangle((380, 160, 700, 520), fill=(130, 90, 55), outline=C, width=10)
        d.line([(540, 230), (540, 450)], fill=(225, 185, 70), width=12)            # terazi
        d.line([(430, 270), (650, 270)], fill=(225, 185, 70), width=12)
        for x in (430, 650):
            d.chord((x - 55, 300, x + 55, 400), 0, 180, fill=(225, 185, 70), outline=C, width=5)
        d.rectangle((640, 770, 760, 800), fill=(110, 70, 40), outline=C, width=5)    # tokmak
        d.rounded_rectangle((620, 730, 720, 775), 12, fill=(140, 90, 50), outline=C, width=5)
        d.line([(670, 750), (760, 690)], fill=(140, 90, 50), width=14)
        for x in range(0, W, 220):                            # dinleyici sıraları
            d.rectangle((x, 1250, x + 190, 1290), fill=(120, 80, 45), outline=C, width=5)
            d.rectangle((x, 1180, x + 20, 1450), fill=(120, 80, 45), outline=C, width=4)
    elif yer == "ofis":
        d.rectangle((640, 920, 1000, 1160), fill=(40, 45, 55), outline=C, width=9)   # bilgisayar ekranı
        d.rectangle((665, 945, 975, 1135), fill=(120, 180, 220) if not gece else (80, 120, 170))
        d.rectangle((660, 220, 1000, 520), fill=(245, 245, 240), outline=C, width=9)  # grafik
        pts = [(690, 480), (760, 420), (820, 450), (890, 330), (960, 260)]
        d.line(pts, fill=(200, 60, 60), width=12)
        d.rectangle((40, 1230, 560, 1270), fill=(150, 110, 70), outline=C, width=6)
        for x in (60, 520):
            d.rectangle((x, 1270, x + 22, 1450), fill=(120, 120, 125))
        d.rounded_rectangle((180, 1100, 300, 1230), 10, fill=(40, 45, 55), outline=C, width=5)
        d.rectangle((400, 1180, 460, 1230), fill=(240, 240, 235), outline=C, width=3)
        d.rectangle((920, 1250, 1010, 1450), fill=(190, 110, 70), outline=C, width=6)
        for a in (-50, -15, 20, 55):
            r = math.radians(a - 90)
            d.ellipse((965 + 110 * math.cos(r) - 34, 1250 + 150 * math.sin(r) - 70,
                       965 + 110 * math.cos(r) + 34, 1250 + 150 * math.sin(r) + 70), fill=(70, 140, 75), outline=C,
                      width=5)
    elif yer in ("restoran", "kafe"):
        for x in (180, 540, 900):                             # sarkan lambalar
            d.line([(x, 0), (x, 250)], fill=C, width=7)
            d.chord((x - 90, 220, x + 90, 360), 180, 360, fill=(230, 170, 70), outline=C, width=7)
            d.ellipse((x - 30, 270, x + 30, 330), fill=(255, 235, 170))
        for x in (40, 790):                                   # arkada örtülü masalar, sandalyeler
            d.rectangle((x + 10, 1180, x + 30, 1340), fill=(110, 70, 45), outline=C, width=4)
            d.rectangle((x + 220, 1180, x + 240, 1340), fill=(110, 70, 45), outline=C, width=4)
            d.chord((x - 20, 1090, x + 270, 1250), 180, 360, fill=(245, 245, 240), outline=C, width=6)
            d.rectangle((x - 20, 1168, x + 270, 1200), fill=(245, 245, 240))
            for i, dx in enumerate((60, 190)):
                d.rounded_rectangle((x + dx - 26, 1110, x + dx + 26, 1168), 10,
                                    fill=(250, 250, 250) if i else (180, 60, 60), outline=C, width=4)  # fincan / tabak
        if yer == "kafe":                                     # tezgâhta kahve makinesi
            d.rectangle((420, 1000, 660, 1160), fill=(120, 80, 50), outline=C, width=8)
            d.rounded_rectangle((460, 840, 620, 1000), 16, fill=(190, 190, 195), outline=C, width=7)
            d.rectangle((500, 960, 580, 990), fill=(60, 60, 65))
        else:                                                 # restoran: kareli masa örtüsü, mum, şarap şişesi
            for x in (40, 790):
                for i in range(0, 290, 36):
                    for j, y in enumerate((1168, 1184)):
                        if (i // 36 + j) % 2 == 0:
                            d.rectangle((x - 20 + i, y, x - 20 + min(i + 36, 290), y + 16), fill=(200, 60, 60))
                d.rectangle((x + 120, 1080, x + 140, 1168), fill=(245, 235, 210), outline=C, width=3)    # mum
                d.ellipse((x + 122, 1052, x + 138, 1080), fill=(255, 200, 80))
                d.rounded_rectangle((x + 225, 1050, x + 255, 1168), 8, fill=(60, 30, 50), outline=C, width=4)
            d.rounded_rectangle((420, 900, 660, 1100), 10, fill=(40, 45, 40), outline=(120, 80, 50), width=12)
            for y in range(940, 1080, 34):                    # tebeşirle yazılmış menü
                d.line([(450, y), (450 + int(rng.integers(90, 180)), y)], fill=(235, 235, 225), width=5)
    elif yer == "tiyatro":                                     # tiyatro sahnesi: kırmızı kadife perdeler, saçak, tahta sahne, spot ışıkları
        d.rectangle((0, 100, W, 1200), fill=(40, 30, 40) if not gece else (25, 20, 30))
        for sx in (420, 660):                                                            # spot ışık konileri (perdelerin arasında)
            d.polygon([(sx - 20, 100), (sx + 20, 100), (sx + 150, 1180), (sx - 150, 1180)], fill=(95, 80, 60))
        for x0, x1 in ((-20, 300), (780, W + 20)):                                     # yan perdeler (pileli)
            d.rectangle((x0, 100, x1, 1200), fill=(160, 25, 35), outline=C, width=8)
            for x in range(x0 + 40, x1, 60):
                d.line([(x, 110), (x + 10, 1190)], fill=(120, 15, 25), width=10)
        d.rectangle((-10, 60, W + 10, 230), fill=(170, 30, 40), outline=C, width=8)     # üst saçak
        for x in range(0, W, 90):
            d.pieslice((x - 10, 170, x + 100, 290), 0, 180, fill=(170, 30, 40), outline=C, width=5)
            d.ellipse((x + 38, 270, x + 52, 284), fill=(230, 190, 60))
        d.rectangle((0, 1180, W, 1260), fill=(120, 75, 40), outline=C, width=8)          # sahne önü
        for x in range(0, W, 120):
            d.line([(x, 1185), (x, 1255)], fill=(95, 60, 30), width=4)
        return
    elif yer == "sinema":
        d.rectangle((60, 160, 1020, 760), fill=(235, 235, 245) if not gece else (200, 205, 220), outline=C, width=12)
        for x in (0, 960):
            d.rectangle((x, 120, x + 120, 900), fill=(150, 30, 40), outline=C, width=8)
        for sira, y in enumerate((1180, 1300)):                # koltuk sırtları
            for x in range(-60 + sira * 70, W, 150):
                d.rounded_rectangle((x, y, x + 130, y + 150), 30, fill=(170, 40, 50), outline=C, width=6)
    elif yer == "havaalani":
        d.rectangle((0, 760, W, 1120), fill=(150, 200, 235) if not gece else (30, 40, 80), outline=C, width=10)
        for x in range(0, W, 270):                             # büyük cam ve dışarıda uçak
            d.line([(x, 760), (x, 1120)], fill=C, width=8)
        d.rounded_rectangle((300, 950, 820, 1030), 40, fill=(240, 240, 245), outline=C, width=6)
        d.polygon([(480, 990), (640, 990), (560, 1100)], fill=(225, 225, 230), outline=C)
        d.polygon([(760, 960), (820, 960), (840, 880)], fill=(60, 110, 200), outline=C)
        for x in range(360, 760, 50):
            d.ellipse((x, 975, x + 18, 993), fill=(60, 80, 110))
        d.rectangle((80, 200, 1000, 640), fill=(30, 35, 45), outline=C, width=10)    # kalkış ekranı
        for y in range(250, 600, 70):
            d.rectangle((120, y, 520, y + 40), fill=(240, 200, 70))
            d.rectangle((560, y, 960, y + 40), fill=(120, 200, 120) if rng.random() < 0.7 else (220, 80, 70))
    elif yer == "spor":
        d.rectangle((60, 980, 1020, 1020), fill=(80, 80, 85), outline=C, width=6)
        for x in range(110, 1000, 150):
            d.rounded_rectangle((x, 900, x + 90, 990), 20, fill=(50, 50, 55), outline=C, width=6)
        d.rectangle((300, 220, 780, 620), fill=(200, 225, 235), outline=C, width=10)   # ayna
        d.rectangle((70, 1170, 420, 1300), fill=(60, 60, 65), outline=C, width=7)      # koşu bandı
        d.line([(380, 1170), (400, 1030)], fill=(120, 120, 125), width=14)
        d.rectangle((360, 1000, 440, 1040), fill=(40, 40, 45), outline=C, width=4)
        d.line([(640, 1180), (1000, 1180)], fill=(110, 110, 115), width=14)          # halter
        for x in (650, 700, 940, 990):
            d.rectangle((x - 16, 1110, x + 16, 1250), fill=(40, 40, 45), outline=C, width=4)
    elif yer == "dugun":
        for x in range(0, W, 120):                            # süs zinciri
            d.chord((x, 120, x + 120, 260), 0, 180, outline=(220, 120, 150), width=10)
            d.ellipse((x + 40, 230, x + 80, 270), fill=(240, 200, 220), outline=C, width=4)
        d.arc((190, 340, 890, 1300), 180, 360, fill=(250, 250, 245), width=46)     # çiçekli gelin kemeri
        for i in range(13):
            a = math.pi + math.pi * i / 12
            fx, fy = 540 + 350 * math.cos(a), 820 + 480 * math.sin(a)
            d.ellipse((fx - 30, fy - 30, fx + 30, fy + 30), fill=((240, 150, 170), (250, 250, 240), (245, 200, 90))[i % 3],
                      outline=C, width=4)
        for x in (190, 890):
            d.line([(x, 820), (x, 1450)], fill=(250, 250, 245), width=40)
        for x in (120, 960):                                  # yuvarlak masalar
            d.ellipse((x - 110, 1260, x + 110, 1330), fill=(250, 250, 245), outline=C, width=6)
            d.rectangle((x - 100, 1295, x + 100, 1450), fill=(250, 250, 245), outline=C, width=6)
        px = 960                                              # masada üç katlı düğün pastası
        for i, (w_, h_) in enumerate(((150, 80), (110, 70), (70, 60))):
            y_ = 1265 - sum(hh for _ww, hh in ((150, 80), (110, 70), (70, 60))[:i + 1])
            d.rounded_rectangle((px - w_ // 2, y_, px + w_ // 2, y_ + h_), 10, fill=(255, 250, 245), outline=C, width=5)
            d.line([(px - w_ // 2 + 6, y_ + 18), (px + w_ // 2 - 6, y_ + 18)], fill=(240, 160, 180), width=6)
        d.ellipse((px - 14, 1036, px + 14, 1062), fill=(240, 120, 150), outline=C, width=4)
    elif yer == "kutuphane":                                  # duvar boyu kitap rafları, uzun okuma masası, lamba
        for x0 in (0, 560):
            d.rectangle((x0 + 20, 120, x0 + 500, 1000), fill=(120, 75, 45), outline=C, width=9)
            for y in range(150, 980, 140):
                d.rectangle((x0 + 40, y + 112, x0 + 480, y + 126), fill=(90, 55, 35))
                x = x0 + 46
                while x < x0 + 470:
                    w = int(rng.integers(18, 34))
                    h = int(rng.integers(80, 110))
                    renk = tuple(int(v) for v in rng.choice([(150, 50, 45), (50, 80, 130), (60, 110, 70),
                                                             (190, 150, 60), (110, 70, 120), (200, 190, 170)]))
                    d.rectangle((x, y + 112 - h, x + w, y + 112), fill=renk, outline=C, width=3)
                    if w > 24:
                        d.line([(x + 5, y + 112 - h + 18), (x + w - 5, y + 112 - h + 18)], fill=(230, 200, 120), width=3)
                    x += w + 2
        d.rectangle((60, 1240, 1020, 1290), fill=(140, 90, 55), outline=C, width=7)    # okuma masası
        for x in (300, 780):                                  # yeşil kütüphane lambası
            d.rectangle((x - 6, 1170, x + 6, 1240), fill=(200, 170, 80), outline=C, width=3)
            d.chord((x - 60, 1130, x + 60, 1210), 180, 360, fill=(40, 120, 70), outline=C, width=5)
        d.rectangle((140, 1220, 230, 1240), fill=(200, 60, 50), outline=C, width=3)    # masada açık kitap
        d.rectangle((230, 1220, 320, 1240), fill=(245, 240, 225), outline=C, width=3)
    elif yer == "eczane":                                     # ilaç rafları, yeşil haç tabelası, beyaz tezgâh
        d.rectangle((440, 110, 640, 310), fill=(245, 245, 240), outline=C, width=7)
        d.rectangle((515, 135, 565, 285), fill=(40, 180, 90))
        d.rectangle((465, 185, 615, 235), fill=(40, 180, 90))
        for x0 in (20, 670):
            d.rectangle((x0, 360, x0 + 390, 1020), fill=(235, 235, 230), outline=C, width=8)
            for y in range(380, 1000, 125):
                d.rectangle((x0 + 12, y + 105, x0 + 378, y + 117), fill=(170, 170, 165))
                x = x0 + 22
                while x < x0 + 360:
                    w = min(int(rng.integers(34, 56)), x0 + 376 - x)
                    h = int(rng.integers(50, 92))
                    if w < 20:
                        break
                    renk = tuple(int(v) for v in rng.choice([(250, 250, 250), (90, 150, 220), (230, 90, 80),
                                                             (120, 200, 140), (250, 200, 90), (200, 160, 220)]))
                    d.rectangle((x, y + 105 - h, x + w, y + 105), fill=renk, outline=C, width=3)
                    d.line([(x + 6, y + 105 - h + 14), (x + w - 6, y + 105 - h + 14)], fill=(255, 255, 255), width=4)
                    x += w + 4
        d.rectangle((60, 1150, 1020, 1290), fill=(250, 250, 248), outline=C, width=8)  # tezgâh
        d.rectangle((60, 1150, 1020, 1175), fill=(40, 170, 90), outline=C, width=5)
        d.rectangle((820, 1080, 960, 1150), fill=(70, 75, 85), outline=C, width=5)     # yazar kasa
        d.rectangle((838, 1094, 942, 1120), fill=(120, 220, 160))
    elif yer == "galeri":
        for x, y, w, h in ((60, 240, 300, 380), (430, 200, 220, 300), (720, 260, 300, 360)):
            d.rectangle((x, y, x + w, y + h), fill=(205, 165, 80), outline=C, width=9)
            d.rectangle((x + 25, y + 25, x + w - 25, y + h - 25),
                        fill=tuple(int(v) for v in rng.integers(70, 220, 3)))
        for x in (210, 820):                                  # heykel kaidesi ve büst
            d.rectangle((x - 70, 1150, x + 70, 1450), fill=(235, 235, 230), outline=C, width=7)
            d.ellipse((x - 55, 1000, x + 55, 1110), fill=(215, 215, 210), outline=C, width=6)
            d.chord((x - 70, 1080, x + 70, 1180), 180, 360, fill=(215, 215, 210), outline=C, width=6)
        d.line([(80, 1130), (1000, 1130)], fill=(200, 60, 60), width=6)              # kordon


@lru_cache(maxsize=12)
def arka_plan(yer: str, tohum: int = 0):
    return _bulanik_sahne(yer, tohum)


# ---------------------------------------------------------------- kare kurma
@lru_cache(maxsize=16)
def yazi_font(boy: int):
    """Örnek videodaki gibi yuvarlak kalın yazı: Windows'ta Segoe UI Black, yoksa her zamanki kalın yazı."""
    from PIL import ImageFont
    for ad in ("seguibl.ttf", "C:/Windows/Fonts/seguibl.ttf", "Nunito-Black.ttf", "ariblk.ttf"):
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            continue
    from . import hikaye as hk
    return hk._font(boy)


def yazi(img, metin: str, y: int | None = None):
    """Altyazı: ortada, kalın beyaz, siyah kenarlı; uzunsa iki satır."""
    from . import hikaye as hk
    y = y or int(1920 * 0.64)
    kel = metin.split()
    if len(metin) > 22 and len(kel) > 2:
        yar = min(range(1, len(kel)), key=lambda i: max(len(" ".join(kel[:i])), len(" ".join(kel[i:]))))
        for i, sat in enumerate((" ".join(kel[:yar]), " ".join(kel[yar:]))):
            hk._pil_yaz(img, [(sat, (255, 255, 255))], y - 52 + i * 104, 96, 11, font=yazi_font)
    else:
        hk._pil_yaz(img, [(metin, (255, 255, 255))], y, 96, 11, font=yazi_font)


FISEK_KELIME = ("yılbaşı", "yilbasi", "yeni yıl", "new year", "havai fişek", "fireworks", "geri sayım", "countdown")


def fisek_mi(s: dict) -> bool:
    """Sahne yılbaşı gecesinden söz ediyorsa (dışarıda, gece) gökyüzüne havai fişek çizilir."""
    metin = " ".join(str(s.get(a) or "") for a in ("metin", "metin_en", "replik", "replik_en")).lower()
    return any(k in metin for k in FISEK_KELIME)


def gece_mi(s: dict) -> bool:
    m = f'{s.get("metin", "")} {s.get("metin_en", "")} {s.get("yer", "")}'.lower()
    return any(w in m for w in ("gece", "night", "karanlık", "midnight", "gece yarısı", "ay ışığı"))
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


def yapistir_hizli(img, anahtar, x_merkez: float, alt: float, olcek: float, bob: float = 0.0):
    pm, ters, ox, oy, w0, h0 = _olcekli(anahtar, olcek)
    h, w = pm.shape[:2]
    x0, y0 = int(x_merkez - w0 / 2) + ox, int(alt - h0 + bob) + oy
    H, W = img.shape[:2]
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return img
    import cv2
    roi = img[dy0:dy1, dx0:dx1].astype(np.uint16)
    t = np.ascontiguousarray(ters[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0, 0])
    cv2.multiply(roi, cv2.merge([t, t, t]), dst=roi)                 # cv2: numpy'den ~2.5 kat hızlı
    cv2.add(roi, np.ascontiguousarray(pm[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]), dst=roi)
    img[dy0:dy1, dx0:dx1] = cv2.convertScaleAbs(roi, alpha=1 / 256)
    return img


@lru_cache(maxsize=8)
def _buyuk_arka(yer: str, tohum: int):
    import cv2
    return cv2.resize(arka_plan(yer, tohum), None, fx=1.06, fy=1.06, interpolation=cv2.INTER_LINEAR)


HAYVAN_REN = {"kopek": [(190, 140, 90), (120, 80, 50), (230, 215, 190), (60, 55, 55)],
              "kedi": [(235, 150, 70), (110, 110, 115), (60, 55, 55), (240, 235, 225)],
              "kus": [(150, 155, 170), (120, 125, 140), (235, 235, 240), (170, 150, 140)],
              "marti": [(250, 250, 248), (245, 245, 240), (250, 250, 250), (240, 242, 245)],
              "tavuk": [(250, 248, 240), (190, 110, 60), (245, 240, 230), (160, 90, 50)],
              "kuzu": [(248, 246, 240), (235, 230, 220), (245, 242, 235), (230, 225, 215)],
              "ordek": [(250, 250, 248), (250, 225, 90), (170, 130, 90), (245, 245, 240)],
              "inek": [(250, 250, 248), (245, 240, 235), (250, 248, 245), (240, 235, 230)],
              "at": [(150, 95, 55), (90, 60, 40), (225, 200, 160), (60, 55, 55)],
              "esek": [(150, 145, 140), (120, 110, 100), (175, 165, 150), (100, 95, 95)],
              "baykus": [(140, 105, 70), (170, 150, 120), (230, 225, 215), (110, 95, 80)],
              "kurbaga": [(90, 180, 80), (130, 200, 70), (70, 150, 110), (150, 190, 90)],
              "tavsan": [(240, 240, 240), (200, 170, 140), (150, 140, 135), (230, 220, 200)],
              "sincap": [(190, 100, 50), (160, 90, 60), (130, 120, 115), (210, 130, 70)]}


@lru_cache(maxsize=8)
def hayvan_ciz(tur: str, renk_no: int = 0, kuyruk: int = 0):
    """Oturan köpek ya da kedi (RGBA, 700x700, aynı kalın çizgi ve doku). kuyruk: sallanan kuyruğun karesi."""
    k = Kalem(700, 700)
    r = HAYVAN_REN.get(tur, HAYVAN_REN["kopek"])[renk_no % 4]
    ac = _ac(r, 0.25)
    if tur == "kus":                                   # yerde duran güvercin; kuyruk karesinde başını eğip kaldırır
        egil = 40 * kuyruk
        k.poly([(470, 560), (600, 520), (610, 560), (480, 600)], _kar(r, 0.7), 7)                  # kuyruk
        k.elips(380, 560, 150, 95, r, KAL)                                                          # gövde
        k.poly([(330, 520), (470, 500), (520, 580), (400, 600)], _kar(r, 0.82), 6)                  # kanat
        for x in (350, 410):                                                                        # bacaklar
            k.cizgi([(x, 640), (x - 5, 690)], 9, (220, 110, 100))
            k.cizgi([(x - 25, 690), (x + 15, 690)], 8, (220, 110, 100))
        k.elips(260, 455 + egil, 70, 62, r, KAL)                                                    # baş
        k.elips(285, 500 + egil * 0.6, 40, 26, (120, 170, 150), 0)                                  # boyunda yeşil parlaklık
        k.poly([(195, 450 + egil), (150, 470 + egil), (198, 478 + egil)], (230, 170, 80), 5)        # gaga
        k.elips(245, 440 + egil, 12, 12, (30, 25, 25), 0)
        k.elips(241, 436 + egil, 4, 4, (255, 255, 255), 0)
        return np.asarray(k.bitir())
    if tur == "kuzu":                                  # kuzu: kabarık yün bulutu gövde, siyah yüz ve bacaklar; kuyruk karesinde başını sallar
        egil = 25 * kuyruk
        for x in (300, 360, 440, 500):                                                              # siyah bacaklar
            k.cizgi([(x, 560), (x, 690)], 22, (185, 150, 125))
        for dx, dy, rr in ((-110, -10, 80), (-40, -50, 85), (40, -50, 85), (110, -10, 80), (-70, 40, 80), (0, 30, 90),
                           (70, 40, 80)):
            k.elips(400 + dx, 500 + dy, rr, rr * 0.85, r, 7)                                       # yün
        k.elips(230, 420 + egil, 62, 74, (205, 175, 150), KAL)                                      # açık kahve yüz
        for s_ in (-1, 1):                                                                          # sarkık kulaklar
            k.elips(230 + s_ * 70, 405 + egil, 30, 15, (185, 150, 125), 5)
        k.elips(208, 410 + egil, 7, 8, (30, 25, 25), 0)
        k.elips(252, 410 + egil, 7, 8, (30, 25, 25), 0)
        k.elips(230, 455 + egil, 16, 9, (190, 120, 120), 0)                                         # burun
        k.elips(230, 350 + egil, 45, 30, r, 5)                                                      # alnındaki yün
        return np.asarray(k.bitir())
    if tur == "sincap":                                # sincap: dal üstünde, kocaman kabarık S kuyruk, ön patilerinde fındık; kuyruk karesinde kuyruğu sallar
        k.poly([(40, 640), (680, 610), (680, 650), (40, 680)], (120, 80, 50), 8)                    # dal
        sw_ = 40 if kuyruk else 0
        k.poly([(470, 560), (600 + sw_, 470), (640 + sw_, 330), (580 + sw_, 200), (480 + sw_, 170), (430 + sw_, 230), (520 + sw_, 290),
                (540 + sw_, 400), (450, 500)], _ac(r, 0.15), KAL)                                     # kuyruk
        k.elips(370, 520, 110, 120, r, KAL)                                                         # gövde
        k.elips(370, 560, 60, 70, _ac(r, 0.45), 0)                                                  # açık karın
        k.elips(300, 360, 95, 88, r, KAL)                                                           # baş
        for s_ in (-1, 1):                                                                          # kulaklar
            k.poly([(300 + s_ * 50, 300), (300 + s_ * 80, 230), (300 + s_ * 20, 285)], r, 6)
        k.elips(262, 350, 14, 17, (30, 30, 30), 0)
        k.elips(258, 343, 5, 5, (255, 255, 255), 0)
        k.elips(332, 350, 14, 17, (30, 30, 30), 0)
        k.elips(328, 343, 5, 5, (255, 255, 255), 0)
        k.elips(296, 392, 10, 8, (60, 40, 40), 0)                                                  # burun
        k.elips(300, 470, 34, 30, (150, 100, 50), 6)                                               # fındık
        k.elips(300, 450, 30, 12, (110, 70, 40), 0)
        for x_ in (330, 420):
            k.elips(x_, 630, 30, 16, _kar(r, 0.8), 5)                                               # ayaklar
        return np.asarray(k.bitir())
    if tur == "tavsan":                                # tavşan: çimen üstünde tombul gövde, uzun kulaklar, pembe burun; kuyruk karesinde kulak oynatır
        k.elips(360, 640, 260, 40, (110, 170, 90), 0)                                               # çimen
        k.elips(380, 540, 160, 120, r, KAL)                                                         # gövde
        k.elips(520, 560, 40, 36, (255, 255, 255), 6)                                              # pamuk kuyruk
        k.elips(260, 420, 110, 100, r, KAL)                                                         # baş
        for s_, aci_ in ((-1, -12), (1, 14 if not kuyruk else 40)):                                # kulaklar
            bx = 260 + s_ * 40
            k.poly([(bx - 28, 340), (bx + 28, 340), (bx + 22 + aci_ * 2, 150), (bx - 18 + aci_ * 2, 140)], r, 7)
            k.poly([(bx - 14, 330), (bx + 14, 330), (bx + 10 + aci_ * 2, 175), (bx - 8 + aci_ * 2, 170)], (245, 180, 190), 0)
        for s_ in (-1, 1):
            k.elips(260 + s_ * 42, 410, 16, 20, (30, 30, 30), 0)                                    # gözler
            k.elips(260 + s_ * 42 - 5, 402, 5, 5, (255, 255, 255), 0)
            k.cizgi([(260 + s_ * 20, 460), (260 + s_ * 90, 450)], 3, (120, 120, 120))              # bıyıklar
        k.elips(260, 450, 14, 10, (245, 150, 170), 0)                                              # burun
        k.cizgi([(260, 460), (248, 482)], 4, _kar(r, 0.5))
        k.cizgi([(260, 460), (272, 482)], 4, _kar(r, 0.5))
        for x_ in (330, 430):                                                                       # ayaklar
            k.elips(x_, 640, 46, 20, _ac(r, 0.2), 5)
        return np.asarray(k.bitir())
    if tur == "kurbaga":                               # kurbağa: nilüfer yaprağı üstünde tombul gövde, iri pörtlek gözler; kuyruk karesinde gırtlak kesesi şişer
        k.elips(360, 610, 260, 70, (60, 150, 80), KAL)                                              # nilüfer yaprağı
        k.poly([(360, 610), (560, 570), (580, 640)], (90, 180, 120), 0)                            # yaprak çentiği
        k.elips(360, 500, 170, 120, r, KAL)                                                         # gövde
        k.elips(360, 540, 110, 60, _ac(r, 0.45), 0)                                                 # açık karın
        for s_ in (-1, 1):
            k.elips(360 + s_ * 170, 570, 70, 32, _kar(r, 0.85), 6)                                   # arka bacaklar
            k.elips(360 + s_ * 90, 600, 40, 22, _kar(r, 0.85), 5)                                    # ön ayaklar
            k.elips(360 + s_ * 85, 380, 58, 58, r, KAL)                                              # göz tümsekleri
            k.elips(360 + s_ * 85, 375, 40, 40, (250, 245, 220), 5)
            k.elips(360 + s_ * 85, 378, 18, 26, (20, 20, 20), 0)
            k.elips(360 + s_ * 79, 366, 7, 7, (255, 255, 255), 0)
        k.cizgi([(270, 470), (330, 490), (390, 490), (450, 470)], 7, _kar(r, 0.5))                   # ağız
        if kuyruk:
            k.elips(360, 530, 80, 55, (230, 220, 170), 6)                                          # şişen gırtlak kesesi
        for x_, y_ in ((300, 450), (420, 440), (360, 560)):
            k.elips(x_, y_, 12, 9, _kar(r, 0.75), 0)                                                 # benekler
        return np.asarray(k.bitir())
    if tur == "baykus":                                # baykuş: dal üstünde tombul gövde, kocaman sarı gözler, kulak tüyleri; kuyruk karesinde göz kırpar
        k.cizgi([(150, 640), (600, 640)], 26, (110, 80, 55))                                         # dal
        k.elips(360, 470, 150, 175, r, KAL)                                                         # gövde
        k.elips(360, 540, 95, 105, _ac(r, 0.4), 0)                                                  # açık göğüs
        for j in range(3):
            for q in range(3):
                k.cizgi([(320 + q * 40 - 12, 500 + j * 45), (320 + q * 40, 512 + j * 45), (320 + q * 40 + 12, 500 + j * 45)], 4, _kar(r, 0.75))
        for s_ in (-1, 1):
            k.elips(360 + s_ * 150, 470, 45, 110, _kar(r, 0.85), 6)                                  # kanatlar
            k.poly([(360 + s_ * 60, 330), (360 + s_ * 110, 240), (360 + s_ * 120, 345)], r, 6)       # kulak tüyleri
            gx = 360 + s_ * 62
            k.elips(gx, 390, 55, 55, (250, 245, 235), 6)
            if kuyruk:
                k.cizgi([(gx - 35, 392), (gx + 35, 392)], 8, (40, 30, 25))                         # göz kırpma
            else:
                k.elips(gx, 390, 34, 34, (250, 200, 50), 0)
                k.elips(gx, 390, 17, 17, (20, 20, 20), 0)
                k.elips(gx - 8, 382, 6, 6, (255, 255, 255), 0)
        k.poly([(345, 425), (375, 425), (360, 465)], (230, 160, 60), 4)                             # gaga
        for x in (320, 400):                                                                        # pençeler
            for dx in (-14, 0, 14):
                k.cizgi([(x, 630), (x + dx, 655)], 6, (230, 160, 60))
        return np.asarray(k.bitir())
    if tur == "esek":                                  # eşek: kısa bacak, tombul gri gövde, kocaman uzun kulaklar, açık renk burun; kuyruk karesinde başını kaldırıp anırır
        egil = -35 * kuyruk
        for x in (310, 360, 480, 530):                                                              # kısa bacaklar
            k.cizgi([(x, 540), (x, 680)], 28, r)
            k.elips(x, 690, 22, 11, (50, 45, 45), 0)
        k.cizgi([(590, 470), (630, 590)], 9, _kar(r, 0.6))                                           # kuyruk
        k.elips(630, 600, 14, 22, (60, 55, 55), 0)                                                  # püskül
        k.elips(430, 480, 180, 100, r, KAL)                                                         # gövde
        k.elips(430, 540, 120, 40, _ac(r, 0.35), 0)                                                 # açık karın
        k.poly([(270, 480), (330, 420), (300, 300 + egil), (240, 310 + egil)], r, KAL)              # boyun
        k.elips(215, 340 + egil, 72, 58, r, KAL)                                                    # baş
        k.elips(160, 365 + egil, 48, 40, (225, 215, 205), 5)                                         # açık burun
        k.elips(150, 360 + egil, 6, 8, (40, 30, 30), 0)
        if kuyruk:
            k.elips(160, 395 + egil, 26, 10, (90, 40, 40), 0)                                        # anırırken açık ağız
        for dx, a_ in ((-10, -20), (30, 15)):                                                        # kocaman uzun kulaklar
            k.poly([(235 + dx, 300 + egil), (215 + dx + a_, 150 + egil), (265 + dx + a_, 160 + egil), (260 + dx, 300 + egil)], r, 6)
            k.poly([(240 + dx, 290 + egil), (225 + dx + a_, 175 + egil), (255 + dx + a_, 180 + egil), (252 + dx, 290 + egil)], (220, 190, 185), 0)
        k.elips(215, 325 + egil, 11, 12, (30, 25, 25), 0)
        k.elips(212, 321 + egil, 4, 4, (255, 255, 255), 0)
        return np.asarray(k.bitir())
    if tur == "at":                                    # at: uzun bacaklı gövde, uzun boyun ve baş, koyu yele ve kuyruk; kuyruk karesinde başını kaldırır
        egil = -30 * kuyruk
        yele = (40, 30, 25) if renk_no % 4 != 3 else (200, 195, 190)
        for x in (300, 350, 500, 550):                                                              # ince uzun bacaklar
            k.cizgi([(x, 520), (x, 680)], 26, r)
            k.elips(x, 690, 22, 11, (40, 35, 35), 0)                                                 # toynak
        k.poly([(600, 440), (650, 470), (665, 600), (630, 610), (615, 500)], yele, 6)                # kuyruk
        k.elips(430, 450, 190, 100, r, KAL)                                                         # gövde
        k.poly([(250, 470), (330, 400), (300, 260 + egil), (230, 270 + egil)], r, KAL)              # boyun
        k.poly([(320, 400), (300, 255 + egil), (280, 250 + egil), (300, 330 + egil), (310, 410)], yele, 0)   # yele
        k.elips(205, 300 + egil, 70, 55, r, KAL)                                                    # baş
        k.elips(150, 320 + egil, 45, 38, _ac(r, 0.35), 5)                                            # burun
        k.elips(140, 312 + egil, 7, 9, (40, 30, 30), 0)
        k.poly([(240, 250 + egil), (255, 200 + egil), (270, 255 + egil)], r, 6)                      # kulak
        k.elips(210, 285 + egil, 11, 12, (30, 25, 25), 0)
        k.elips(207, 281 + egil, 4, 4, (255, 255, 255), 0)
        k.elips(225, 262 + egil, 26, 10, (250, 250, 245), 0)                                          # alında beyaz leke
        return np.asarray(k.bitir())
    if tur == "inek":                                  # inek: beyaz gövde siyah lekeler, pembe burun, küçük boynuzlar, boynunda çan
        egil = 20 * kuyruk
        for x in (290, 370, 480, 560):                                                              # bacaklar
            k.cizgi([(x, 560), (x, 690)], 30, r)
            k.elips(x, 690, 20, 10, (60, 55, 55), 0)
        k.cizgi([(610, 450), (650, 560)], 8, (60, 55, 55))                                          # kuyruk
        k.elips(430, 470, 200, 120, r, KAL)                                                         # gövde
        for dx, dy, rx, ry in ((-70, -30, 60, 40), (80, 20, 70, 45), (130, -60, 40, 30)):
            k.elips(430 + dx, 470 + dy, rx, ry, (45, 40, 40), 0)                                     # lekeler
        k.elips(470, 590, 40, 25, (240, 170, 180), 5)                                               # meme
        k.elips(230, 400 + egil, 95, 100, r, KAL)                                                   # baş
        k.elips(255, 360 + egil, 35, 25, (45, 40, 40), 0)
        for s_ in (-1, 1):
            k.elips(230 + s_ * 95, 330 + egil, 35, 16, r, 5)                                         # kulaklar
            k.cizgi([(230 + s_ * 45, 305 + egil), (230 + s_ * 65, 265 + egil)], 12, (235, 225, 200))  # boynuzlar
        k.elips(230, 460 + egil, 70, 45, (245, 180, 185), 6)                                         # burun
        for s_ in (-1, 1):
            k.elips(230 + s_ * 25, 460 + egil, 9, 12, (150, 90, 100), 0)
            k.elips(230 + s_ * 40, 385 + egil, 11, 12, (30, 25, 25), 0)
        k.cizgi([(180, 520), (290, 520)], 10, (150, 60, 50))                                          # tasma
        k.elips(235, 555, 22, 26, (235, 190, 60), 5)                                                  # çan
        return np.asarray(k.bitir())
    if tur == "ordek":                                 # ördek: tombul gövde, kalkık kuyruk, turuncu yassı gaga ve perdeli ayaklar; kuyruk karesinde gagasını açar
        egil = 18 * kuyruk
        k.poly([(510, 500), (600, 420), (590, 520)], _kar(r, 0.85), 7)                              # kalkık kuyruk
        k.elips(390, 540, 180, 115, r, KAL)                                                         # gövde
        k.poly([(330, 500), (500, 480), (530, 570), (370, 590)], _kar(r, 0.88), 6)                  # kanat
        for x in (350, 430):                                                                        # perdeli turuncu ayaklar
            k.cizgi([(x, 640), (x, 680)], 11, (245, 150, 40))
            k.poly([(x - 35, 695), (x + 30, 695), (x, 670)], (245, 150, 40), 4)
        k.elips(250, 390, 85, 80, r, KAL)                                                           # baş
        k.poly([(180, 395), (95, 400 - egil), (100, 420 - egil), (180, 412)], (245, 150, 40), 5)   # üst gaga
        k.poly([(180, 418), (100, 425 + egil), (110, 440 + egil), (180, 428)], (230, 125, 30), 5)  # alt gaga
        k.elips(232, 370, 12, 12, (30, 25, 25), 0)
        k.elips(228, 366, 4, 4, (255, 255, 255), 0)
        return np.asarray(k.bitir())
    if tur == "tavuk":                                 # tavuk: tombul gövde, kırmızı ibik ve sakal, kuyruk tüyleri; kuyruk karesinde gagalar
        egil = 70 * kuyruk
        for j, a_ in enumerate((-40, -15, 10)):                                                     # kuyruk tüyleri
            k.poly([(500, 480), (600 + j * 10, 330 + a_), (560 + j * 12, 500)], _kar(r, 0.8), 7)
        k.elips(380, 520, 170, 140, r, KAL)                                                         # gövde
        k.poly([(320, 480), (480, 460), (500, 560), (360, 590)], _kar(r, 0.85), 6)                  # kanat
        for x in (340, 420):                                                                        # sarı bacaklar
            k.cizgi([(x, 650), (x - 5, 690)], 11, (240, 180, 60))
            k.cizgi([(x - 30, 690), (x + 20, 690)], 9, (240, 180, 60))
        k.elips(250, 370 + egil, 80, 78, r, KAL)                                                    # baş
        for dx in (-30, 0, 30):                                                                     # ibik
            k.elips(250 + dx, 290 + egil, 24, 30, (220, 50, 50), 5)
        k.poly([(180, 380 + egil), (120, 400 + egil), (182, 415 + egil)], (245, 180, 60), 5)       # gaga
        k.elips(195, 440 + egil, 18, 26, (220, 50, 50), 4)                                          # sakal
        k.elips(232, 360 + egil, 12, 12, (30, 25, 25), 0)
        k.elips(228, 356 + egil, 4, 4, (255, 255, 255), 0)
        return np.asarray(k.bitir())
    if tur == "marti":                                 # martı: beyaz gövde, gri kanat, siyah kanat ucu, sarı gaga
        egil = 30 * kuyruk
        k.poly([(470, 520), (620, 470), (630, 515), (490, 570)], (40, 40, 45), 7)                  # siyah kuyruk/kanat ucu
        k.elips(370, 540, 170, 100, r, KAL)                                                         # gövde
        k.poly([(300, 490), (500, 470), (560, 540), (380, 580)], (170, 175, 185), 6)                # gri kanat
        for x in (340, 410):                                                                        # pembe bacaklar
            k.cizgi([(x, 630), (x - 5, 690)], 10, (230, 150, 130))
            k.cizgi([(x - 28, 690), (x + 18, 690)], 9, (230, 150, 130))
        k.elips(240, 420 + egil, 78, 70, r, KAL)                                                    # baş
        k.poly([(170, 420 + egil), (90, 440 + egil), (172, 452 + egil)], (250, 200, 60), 5)         # sarı gaga
        k.elips(118, 445 + egil, 9, 7, (220, 60, 50), 0)                                            # gagada kırmızı nokta
        k.elips(222, 402 + egil, 12, 12, (30, 25, 25), 0)
        k.elips(218, 398 + egil, 4, 4, (255, 255, 255), 0)
        return np.asarray(k.bitir())
    kedi = tur == "kedi"
    a = math.radians(-25 + 25 * kuyruk)
    kx, ky = 470, 560
    k.cizgi([(kx, ky), (kx + 90, ky - 40), (kx + 90 + 110 * math.cos(a), ky - 40 - 110 * math.cos(a) - 60 * math.sin(a))],
            46 if not kedi else 36)
    k.cizgi([(kx, ky), (kx + 90, ky - 40), (kx + 90 + 110 * math.cos(a), ky - 40 - 110 * math.cos(a) - 60 * math.sin(a))],
            30 if not kedi else 22, r)
    k.poly([(230, 660), (220, 470), (280, 360), (420, 350), (490, 460), (500, 660)], r, KAL)          # gövde
    k.poly([(290, 660), (300, 480), (360, 430), (420, 480), (430, 660)], ac, 0)                        # göğüs
    for x in (285, 425):                                                                               # ön ayaklar
        k.poly([(x - 35, 690), (x - 30, 520), (x + 30, 520), (x + 35, 690)], r, 7)
        k.elips(x, 680, 44, 24, ac, 6)
    k.elips(350, 270, 135, 120, r, KAL)                                                                # kafa
    if kedi:
        for s_ in (-1, 1):
            k.poly([(350 + s_ * 120, 230), (350 + s_ * 115, 110), (350 + s_ * 40, 170)], r, 8)
            k.poly([(350 + s_ * 100, 210), (350 + s_ * 100, 145), (350 + s_ * 60, 180)], (235, 160, 165), 0)
    else:
        for s_ in (-1, 1):                                                                             # sarkık kulak
            k.poly([(350 + s_ * 95, 180), (350 + s_ * 165, 210), (350 + s_ * 170, 330), (350 + s_ * 120, 320)],
                   _kar(r, 0.75), 8)
    k.elips(350, 320, 70, 50, ac, 6)                                                                   # ağız
    k.elips(350, 290, 26, 18, (45, 35, 35), 4)                                                         # burun
    for s_ in (-1, 1):
        k.elips(350 + s_ * 55, 245, 20, 24, (40, 32, 30), 3)
        k.elips(350 + s_ * 55 - 6, 237, 7, 8, (255, 255, 255), 0)
        if kedi:
            for dy in (-8, 8):
                k.cizgi([(350 + s_ * 70, 320 + dy), (350 + s_ * 150, 312 + dy * 2)], 4)
    k.cizgi([(330, 345), (350, 360), (370, 345)], 5)
    return np.asarray(k.bitir())


def hayvan_yapistir(img, tur: str, tt: float, x: float, alt: float, olc: float, renk_no: int = 0):
    import cv2
    a = hayvan_ciz(tur, renk_no % 4, int(tt * 3) % 2)
    a = cv2.resize(a, None, fx=olc, fy=olc, interpolation=cv2.INTER_AREA)
    H, W = img.shape[:2]
    h, w = a.shape[:2]
    x0, y0 = int(x - w / 2), int(alt - h + math.sin(tt * 3) * 4)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0, dx1, dy1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    p = a[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    al = p[..., 3:4].astype(np.float32) / 255
    img[dy0:dy1, dx0:dx1] = (img[dy0:dy1, dx0:dx1] * (1 - al) + p[..., 2::-1] * al).astype(np.uint8)


@lru_cache(maxsize=2)
def _konfeti(n: int = 90):
    r = np.random.default_rng(11)
    return r.uniform(0, 1, (n, 5)).astype(np.float32)


KONFETI_REN = [(60, 60, 230), (60, 200, 250), (230, 140, 50), (90, 200, 90), (200, 80, 200), (250, 250, 250)]


def konfeti_ciz(img, tt: float, tohum: int = 0) -> None:
    """Renkli kâğıt parçaları sallanarak düşer (kutlama, alkış)."""
    import cv2
    H, W = img.shape[:2]
    for i, (x0, y0, hz, faz, b) in enumerate(_konfeti()):
        y = (y0 * H + tt * (260 + 220 * hz)) % (H + 80) - 40
        x = (x0 * W + math.sin(tt * 3 + faz * 6) * 40) % W
        a = tt * (4 + 6 * b) + faz * 6
        w_, h_ = 14 + 10 * b, 7 + 4 * b
        ca, sa = math.cos(a), math.sin(a) * abs(math.sin(tt * 5 + faz * 9))
        pts = np.array([(x + dx * ca - dy * sa, y + dx * sa + dy * ca)
                        for dx, dy in ((-w_, -h_), (w_, -h_), (w_, h_), (-w_, h_))], np.int32)
        cv2.fillPoly(img, [pts], KONFETI_REN[(i + tohum) % len(KONFETI_REN)], cv2.LINE_AA)


def telefon_bolunmus(yer: str, kisiler: list[dict], tt: float, konusan: str | None, agiz: int, tohum: int):
    """Telefon konuşması: ekran ikiye bölünür, iki taraf da elinde telefonla yakın planda (dram videolarındaki gibi)."""
    import cv2
    W, H = 1080, 1920
    out = np.zeros((H, W, 3), np.uint8)
    for i, p in enumerate(kisiler):
        q = dict(p, poz="telefon", x=0)
        yer_i = yer if i == 0 else ("ev" + ("|" + yer.split("|", 1)[1] if "|" in yer else ""))
        k = kare(yer_i, [q], tt + i * 0.7, False, p["tr"]["ad"], agiz if p["tr"]["ad"] == konusan else 0, tohum + i)
        out[:, i * W // 2:(i + 1) * W // 2] = k[:, W // 4:W // 4 + W // 2]
        if p["tr"]["ad"] == konusan:                  # konuşan taraf hafif parlak çerçeve
            cv2.rectangle(out, (i * W // 2 + 6, 6), ((i + 1) * W // 2 - 7, H - 7), (90, 220, 255), 8)
    cv2.line(out, (W // 2, 0), (W // 2, H), (26, 32, 52), 14)
    cv2.line(out, (W // 2, 0), (W // 2, H), (245, 245, 245), 6)
    return out


def kare(yer: str, kisiler: list[dict], tt: float, yakin: bool, konusan: str | None = None, agiz: int = 0,
         tohum: int = 0, hayvan: str | None = None, hayvan_renk: int = 0, hareket: str | None = None,
         u: float = 0.0, hedef: str | None = None, st: float | None = None, efekt: str | None = None,
         uzak: bool = False):
    """Bir video karesi (BGR, 1080x1920). kisiler: [{"tr": tarif, "ifade": .., "x": -1..1}].
    hareket: sahnenin hareketi (sarılma, koşma, tokat...), u: çekimin ilerlemesi 0..1, hedef: hareketi yapan."""
    import cv2
    W, H = 1080, 1920
    b = _buyuk_arka(yer, tohum)                    # arka plan yavaşça kayar (kamera hareketi)
    ox = int((b.shape[1] - W) * (0.5 + 0.45 * math.sin(tt * 0.25)))
    oy = int((b.shape[0] - H) * (0.5 + 0.45 * math.cos(tt * 0.21)))
    bg = b[oy:oy + H, ox:ox + W].copy()
    if yakin:
        ana = next((p for p in kisiler if p["tr"]["ad"] == konusan), kisiler[0] if kisiler else None)
        sec = [(ana, W / 2, 1.32 if yakin == "cok" else 1.0)] if ana else []
    else:
        n = len(kisiler)
        olc = {1: 0.9, 2: 0.8}.get(n, 0.72) * (0.62 if uzak else 1.0)
        xs = [W / 2] if n == 1 else [W / 2 + (i - (n - 1) / 2) * (W / max(n, 1)) * (0.62 if uzak else 0.95)
                                     for i in range(n)]
        sira = sorted(range(n), key=lambda i: float(kisiler[i].get("x", 0) or 0))
        sec = [(kisiler[j], xs[i], olc) for i, j in enumerate(sira)]
        sec.sort(key=lambda s: 0 if s[0]["tr"]["ad"] == konusan else -1)          # konuşan önde
    yer0, *_ek = yer.split("|")
    if yer0 in YURUYEN_YER and not ("gece" in _ek and yer0 in ("park", "kampus", "plaj")):
        yuruyenler_ciz(bg, tt, tohum % 50, "gece" in _ek, zemin_y(yer0), "yagmur" in _ek and yer0 in DIS_YER,
                       "kar" in _ek and yer0 in DIS_YER)
    if "yagmur" in yer.split("|")[1:] and yer.split("|")[0] in DIS_YER:
        su_halkalari(bg, tt, zemin_y(yer))
    if yer0 in DIS_YER and not set(_ek) & {"gece", "yagmur", "kar", "sis"} and not yakin:
        kuslar_ciz(bg, tt, tohum, yer0 == "plaj")
    if yer0 in ("sokak", "yol") and not yakin:
        araba_gecir(bg, tt, tohum, "gece" in _ek, zemin_y(yer0))
    titre = 0.0
    damla: list = []
    buhar: list = []
    unlem: list = []
    nokta: list = []
    parilti: list = []
    yildiz: list = []
    ust_isaret: list = []
    if not yakin and len(sec) >= 2 and hareket in ("sarilma", "el_sikisma"):     # birbirine yaklaşırlar
        yak = (0.55 if hareket == "sarilma" else 0.1) * min(1.0, u * 2.2)
        sec = [(p, W / 2 + (x - W / 2) * (1 - yak), o) for p, x, o in sec]
    temas = []                                     # sarılma / el sıkışma: çizimden sonra kol ve eller eklenir
    for p, x, olc in sec:
        hedef_y = (760 if olc > 1.2 else 700) if yakin else (1180 if uzak else {0.9: 800, 0.8: 860}.get(olc, 920))
        t = p["tr"]
        faz = _tohum(t["ad"]) % 100 / 15
        kirp = (tt + faz) % 3.7 < 0.13
        ag = agiz if t["ad"] == konusan else 0
        poz = p.get("poz")
        if not yakin and len(sec) >= 2 and hareket in ("sarilma", "el_sikisma") and u > 0.3:
            poz = "asagi"                           # temas anında el sallamaz, kollar aşağıda (temas ayrıca çizilir)
        if not poz and t["ad"] == konusan and p.get("ifade", "normal") in ("normal", "ciddi", "sinsi", "uzgun"):
            poz = "avuc" if int((tt + faz) / 2.2) % 2 == 0 else "asagi"
        elif not poz and st is not None and KOL_POZ.get(p.get("ifade", "")) in ("yanak", "selam") and \
                st > 1.8 + (faz % 0.6):                       # ilk tepkiden sonra eller iner (sürekli el sallamaz)
            poz = ("avuc" if int((tt + faz) / 2.2) % 2 == 0 else "asagi") if t["ad"] == konusan else "asagi"
        goz_ = 1                                       # iki kişi varsa konuşana (konuşan da karşısındakine) bakar
        if len(sec) > 1 and konusan and p.get("ifade", "normal") not in ("sinsi", "dusunceli", "uyku", "kahkaha"):
            hedef_x = [q[1] for q in sec if (q[0]["tr"]["ad"] == konusan) != (t["ad"] == konusan)]
            if hedef_x and abs(hedef_x[0] - x) > 40 and (t["ad"] != konusan or int((tt + faz) / 1.7) % 2 == 0):
                goz_ = 2 if hedef_x[0] < x else 3
        if "kar" in yer.split("|")[1:] and yer.split("|")[0] in DIS_YER and not (t.get("atki") or t.get("esarp")
                                                                                  or t.get("duvak")):
            t = dict(t, atki=True)                     # karda herkes atkı takar
        if poz in ("saat", "yuzuk", "mesaj", "mektup", "foto", "kitap", "para_sayma", "yazma") or p.get("ifade") == "utangac":
            goz_ = 4                                   # saate / yüzüğe / telefona bakar
        if poz == "dua" and ag == 0:
            goz_ = 0                                   # dua ederken gözler kapalı (konuşurken açılır)
        if poz == "esneme" and ag == 0:
            goz_, ag = 0, 2                            # esnerken gözler kapalı, ağız kocaman açık
        ank = karakter_anahtar(t, p.get("ifade", "normal"), ag, 0 if kirp else goz_, poz)
        bob = math.sin((tt + faz) * 2.4) * 7 * olc
        ifd = p.get("ifade", "normal")
        if ifd == "korku":                                    # korkudan titrer
            x += math.sin(tt * 47 + faz) * 5 * olc
            bob = math.sin(tt * 39) * 3 * olc
        elif ifd == "kahkaha":                                # gülerken zıplar
            bob = -abs(math.sin(tt * 9)) * 18 * olc
        elif ifd == "uyku":                                   # uykuda yavaş nefes
            bob = math.sin(tt * 1.3) * 10 * olc
        elif ifd == "utangac":                                # utangaçlıkla hafif sağa sola kıvranır
            x += math.sin(tt * 3.2 + faz) * 10 * olc
            bob = abs(math.sin(tt * 3.2 + faz)) * 6 * olc
        elif ifd == "aglama":                                 # gözlerden damlalar düşer
            for k_ in range(4):
                g_ = ((tt + faz) * 1.4 + k_ * 0.25) % 1.0
                yan = -1 if k_ % 2 == 0 else 1
                damla.append((x + yan * (78 + 24 * g_) * olc, hedef_y + 35 * olc + g_ * 240 * olc, olc, g_))
        elif ifd == "kizgin" and (tt + faz) % 2.2 < 0.9:      # öfkeden kafadan buhar
            buhar.append((x, hedef_y - 40 * olc, olc, ((tt + faz) % 2.2) / 0.9))
        kafa_y = 660 if t["cocuk"] else 600
        alt = hedef_y + (SH - kafa_y) * olc
        yapan = hedef is None or t["ad"] == hedef
        if hareket and yapan:
            if hareket in ("gitme", "kosma") and u > 0.35:          # kadrajdan çıkar
                hz = 1.6 if hareket == "kosma" else 0.9
                yon_k = 1 if x >= W / 2 else -1
                x += ((u - 0.35) / 0.65) ** 1.4 * W * hz * yon_k
                bob += math.sin(tt * (16 if hareket == "kosma" else 9)) * 14 * olc
                if hareket == "kosma" and u > 0.42:                    # koşarken arkada hız çizgileri
                    for j_ in range(6):
                        yy_ = int(hedef_y + (80 + 110 * j_) * olc)
                        bas_ = x - yon_k * (250 + 30 * (j_ % 3)) * olc
                        uz_ = (220 + 90 * ((j_ * 7 + int(tt * 20)) % 3)) * olc
                        son_ = (int(bas_ - yon_k * uz_), yy_)
                        cv2.line(bg, (int(bas_), yy_), son_, (40, 34, 30), max(4, int(16 * olc)), cv2.LINE_AA)
                        cv2.line(bg, (int(bas_), yy_), son_, (250, 250, 245), max(2, int(9 * olc)), cv2.LINE_AA)
            elif hareket == "dans":
                x += math.sin(tt * 6) * 45 * olc
                bob += abs(math.sin(tt * 6)) * -25 * olc
            elif hareket == "evet":                                 # baş sallama: hızlı aşağı yukarı
                bob += math.sin(tt * 13) * 12 * olc
            elif hareket == "hayir":                                # "hayır": sağa sola sallanır
                x += math.sin(tt * 13) * 14 * olc
            elif hareket == "omuz_silkme" and 0.3 < u < 0.7:        # omuz silker: kısa yukarı kalkış
                bob -= math.sin((u - 0.3) / 0.4 * math.pi) * 28 * olc
            elif hareket == "el_ovusturma":                         # sinsice ellerini ovuşturur: hafif öne arkaya
                bob += math.sin(tt * 10) * 5 * olc
            elif hareket in ("diz_cokme", "teklif"):                 # teklifte de tek diz yere iner
                alt += (260 if hareket == "diz_cokme" else 200) * olc * min(1.0, u * 3)
            elif hareket == "bayilma" and (st > 0.85 if st is not None else u > 0.45):   # yere yığılır (1.2'de düşer)
                g_ = (st - 0.85) / 0.35 if st is not None else (u - 0.45) / 0.3
                alt += min(1.0, g_) ** 2 * 900 * olc
                ank = karakter_anahtar(t, "uzgun", 0, 0, "asagi")         # gözler kapalı
        tokat_an = (1.35 < st < 1.75) if st is not None else (0.35 < u < 0.6)   # ses efektiyle aynı an
        if hareket == "tokat" and not yapan and tokat_an:   # tokadı yiyen sarsılır
            titre = 1.0
            x += math.sin(tt * 70) * 22
            yildiz.append((x + (-120 if x > W / 2 else 120) * olc, hedef_y + 30 * olc, olc))
        if p.get("ifade") == "sinsi" and st is not None and 0.5 < st < 0.95:    # "parıltı" sesiyle gözde ışıltı
            parilti.append((x + 72 * olc * (1.0 if yakin else 0.95), hedef_y - 40 * olc, olc, (st - 0.5) / 0.45))
        if p.get("ifade") == "asik" and st is not None and 0.35 < st < 1.0:
            for k_, (dx_, dy_) in enumerate(((-290, -160), (290, -40), (-270, 110))):
                parilti.append((x + dx_ * olc, hedef_y + dy_ * olc, olc * 0.8, min(1.0, (st - 0.35 - k_ * 0.1) / 0.5)))
        if p.get("ifade") == "dusunceli" and st is not None and st > 0.4 and t["ad"] != konusan:
            nokta.append((x + 200 * olc, hedef_y - 330 * olc, olc, st))     # düşünürken başının üstünde "..."
        if p.get("ifade") == "saskin" and st is not None and 0.5 < st < 1.7:     # "boing" sesiyle "!" fırlar
            unlem.append((x + 170 * olc, hedef_y - 250 * olc, olc, st))
        if hareket in ("fikir", "kalp_kirilmasi", "selfie") and yapan and st is not None:
            ust_isaret.append((hareket, x + 40 * olc, hedef_y - 400 * olc, olc * 1.4, st))
        if hareket == "tokat" and yakin and tokat_an:
            titre = 1.0
            x += math.sin(tt * 70) * 22
        if t["cocuk"] and not yakin and any(not q[0]["tr"]["cocuk"] for q in sec):
            olc = olc * 0.8                        # yetişkinlerin yanında çocuk daha küçük (ayakları aynı yerde)
        yatak = bool(p.get("yatakta")) and not uzak and yer.split("|")[0] in ("yatak_odasi", "hastane")
        if yatak:
            yatak_arka(bg, x, hedef_y, olc, yer.split("|")[0] == "hastane")
        yapistir_hizli(bg, ank, x, alt, olc, bob)
        temas.append((x, hedef_y + bob, olc, t))
        if "kar" in yer.split("|")[1:] and yer.split("|")[0] in DIS_YER:      # soğukta nefes buharı
            g_ = ((tt + faz) % 2.6) / 1.1
            if g_ < 1:
                kat_ = bg.copy()
                yon_ = -1 if x < W / 2 - 60 else 1               # dışa doğru üfler (yandakinin yüzüne değil)
                for j_ in range(4):
                    r_ = int((26 + 20 * j_) * olc * (0.7 + g_))
                    cv2.circle(kat_, (int(x + yon_ * (40 + 60 * j_ + 110 * g_) * olc),
                                      int(hedef_y + bob + (170 - 30 * j_ - 50 * g_) * olc)), r_, (250, 250, 250), -1,
                               cv2.LINE_AA)
                a_ = 0.85 * (1 - g_) ** 0.7
                bg = cv2.addWeighted(kat_, a_, bg, 1 - a_, 0)
        if "yagmur" in yer.split("|")[1:] and yer.split("|")[0] in DIS_YER and \
                _tohum(t["ad"]) % 3 != 0 and not hareket:            # yağmurda çoğu kişi şemsiye tutar
            semsiye_ciz(bg, x, hedef_y + bob, olc, _SEMSIYE_REN[_tohum(t["ad"]) // 3 % len(_SEMSIYE_REN)])
        if yatak:
            yatak_on(bg, x, hedef_y, olc, yer.split("|")[0] == "hastane", tt)
    if len(temas) >= 2 and not yakin and hareket in ("sarilma", "el_sikisma") and u > 0.3:
        temas_ciz(bg, hareket, temas[0], temas[1], tt)
    if len(temas) >= 2 and not yakin and hareket == "tokat" and \
            ((1.25 < st < 1.6) if st is not None else (0.3 < u < 0.55)):          # tokadı atan elin savruluşu
        vuran = next((q for q in temas if hedef is None or q[3]["ad"] == hedef), temas[0])
        yiyen = next(q for q in temas if q is not vuran)
        tokat_kavis(bg, vuran, yiyen)
    for nx, ny, no, nst in nokta:                   # sırayla beliren üç düşünce noktası
        n_ = int((nst - 0.4) / 0.35) % 4
        for i in range(n_):
            c_ = (int(nx + i * 90 * no), int(ny - i * 55 * no))
            cv2.circle(bg, c_, int((30 + 10 * i) * no), (40, 34, 30), -1, cv2.LINE_AA)
            cv2.circle(bg, c_, int((23 + 10 * i) * no), (250, 250, 250), -1, cv2.LINE_AA)
    for dx_, dy_, do_, g_ in damla:                  # düşen gözyaşı
        r_ = int(16 * do_)
        c_ = (int(dx_), int(dy_))
        pts = np.array([(c_[0], c_[1] - 2 * r_), (c_[0] + r_, c_[1]), (c_[0], c_[1] + r_), (c_[0] - r_, c_[1])],
                       np.int32)
        cv2.fillPoly(bg, [pts], (245, 205, 140), cv2.LINE_AA)
        cv2.circle(bg, c_, r_, (245, 205, 140), -1, cv2.LINE_AA)
        cv2.circle(bg, (c_[0] - r_ // 3, c_[1] - r_ // 3), max(2, r_ // 3), (255, 245, 230), -1, cv2.LINE_AA)
    for bx_, by_, bo, g_ in buhar:                   # iki yandan yükselen buhar bulutları
        kat = bg.copy()
        for yon in (-1, 1):
            for k_ in range(3):
                r_ = int((40 + 22 * k_) * bo * (0.6 + 0.6 * g_))
                cx_ = int(bx_ + yon * (235 + 55 * k_ + 70 * g_) * bo)
                cy_ = int(by_ - (70 * k_ + 160 * g_) * bo)
                cv2.circle(kat, (cx_, cy_), r_, (245, 245, 245), -1, cv2.LINE_AA)
        bg = cv2.addWeighted(kat, 0.85 * (1 - g_ * 0.7), bg, 1 - 0.85 * (1 - g_ * 0.7), 0)
    for px_, py_, po, g_ in parilti:                 # dört köşeli parıltı: büyüyüp söner
        if not 0 <= g_ <= 1:
            continue
        r_ = 60 * po * math.sin(g_ * math.pi)
        if r_ < 3:
            continue
        pts = []
        for j in range(8):
            a_ = j * math.pi / 4
            rr = r_ if j % 2 == 0 else r_ * 0.22
            pts.append((int(px_ + rr * math.cos(a_)), int(py_ + rr * math.sin(a_))))
        cv2.fillPoly(bg, [np.array(pts, np.int32)], (250, 255, 255), cv2.LINE_AA)
        cv2.polylines(bg, [np.array(pts, np.int32)], True, (90, 200, 245), max(2, int(4 * po)), cv2.LINE_AA)
    for ux, uy, uo, ust_ in unlem:                   # şaşkınlık ünlemi: büyüyerek gelir, hafif sallanır
        g_ = min(1.0, (ust_ - 0.5) / 0.12)
        sk = 1.6 * uo * (0.6 + 0.5 * g_) * (1 + 0.05 * math.sin(tt * 20))
        uy += -30 * g_ * uo
        K = (26, 32, 52)
        gov = np.array([(ux - 22 * sk, uy - 120 * sk), (ux + 22 * sk, uy - 120 * sk), (ux + 12 * sk, uy + 10 * sk),
                        (ux - 12 * sk, uy + 10 * sk)], np.int32)
        cv2.fillPoly(bg, [gov], (50, 50, 230), cv2.LINE_AA)
        cv2.polylines(bg, [gov], True, K, max(3, int(7 * sk)), cv2.LINE_AA)
        cv2.circle(bg, (int(ux), int(uy + 48 * sk)), int(17 * sk), (50, 50, 230), -1, cv2.LINE_AA)
        cv2.circle(bg, (int(ux), int(uy + 48 * sk)), int(17 * sk), K, max(3, int(7 * sk)), cv2.LINE_AA)
    for yx, yy, yo in yildiz:                       # tokadın yanakta patlaması
        pts = []
        for j in range(16):
            r_ = (110 if j % 2 == 0 else 50) * yo
            a_ = j * math.pi / 8 + tt * 3
            pts.append((int(yx + r_ * math.cos(a_)), int(yy + r_ * math.sin(a_))))
        cv2.fillPoly(bg, [np.array(pts, np.int32)], (40, 200, 255), cv2.LINE_AA)
        cv2.polylines(bg, [np.array(pts, np.int32)], True, (26, 32, 52), max(3, int(7 * yo)), cv2.LINE_AA)
    for tur, ix, iy, io, ist in ust_isaret:          # başın üstünde ampul / kırılan kalp; selfie flaşı
        K = (26, 32, 52)
        if tur == "fikir" and ist > 0.55:
            yan = ist > 0.7
            r_ = int(70 * io)
            cv2.circle(bg, (int(ix), int(iy)), r_ + 6, K, -1, cv2.LINE_AA)
            cv2.circle(bg, (int(ix), int(iy)), r_, (90, 235, 255) if yan else (200, 220, 225), -1, cv2.LINE_AA)
            cv2.rectangle(bg, (int(ix - 30 * io), int(iy + r_ - 4)), (int(ix + 30 * io), int(iy + r_ + 40 * io)),
                          (150, 150, 160), -1)
            cv2.rectangle(bg, (int(ix - 30 * io), int(iy + r_ - 4)), (int(ix + 30 * io), int(iy + r_ + 40 * io)), K, 5)
            if yan:
                for j in range(8):
                    a_ = j * math.pi / 4
                    p0 = (int(ix + (r_ + 25) * math.cos(a_)), int(iy + (r_ + 25) * math.sin(a_)))
                    p1 = (int(ix + (r_ + 55) * math.cos(a_)), int(iy + (r_ + 55) * math.sin(a_)))
                    if math.sin(a_) < 0.5:
                        cv2.line(bg, p0, p1, (60, 220, 255), max(4, int(9 * io)), cv2.LINE_AA)
        elif tur == "kalp_kirilmasi" and ist > 0.6:
            ac_ = max(0.0, min(1.0, (ist - 1.15) / 0.4)) * 45 * io          # iki yarım ayrılır
            for yon in (-1, 1):
                pts = []
                for j in range(0, 181, 12):
                    a_ = math.radians(j)
                    hx = 16 * math.sin(a_) ** 3
                    hy_ = -(13 * math.cos(a_) - 5 * math.cos(2 * a_) - 2 * math.cos(3 * a_) - math.cos(4 * a_))
                    pts.append((ix + yon * hx * 5 * io + yon * ac_, iy + hy_ * 5 * io + ac_ * 0.4))
                zik = [(ix + yon * ac_, iy - 25 * io + ac_ * 0.4), (ix + yon * ac_ - 15 * io, iy + 5 * io + ac_ * 0.4),
                       (ix + yon * ac_ + 12 * io, iy + 30 * io + ac_ * 0.4)]
                arr = np.array([(int(a), int(b_)) for a, b_ in pts + zik[::-1]], np.int32)
                cv2.fillPoly(bg, [arr], (70, 60, 220), cv2.LINE_AA)
                cv2.polylines(bg, [arr], True, K, max(3, int(6 * io)), cv2.LINE_AA)
        elif tur == "selfie" and 1.25 < ist < 1.42:
            bg = cv2.addWeighted(bg, 0.3, np.full_like(bg, 255), 0.7, 0)
    if titre and int(tt * 30) % 4 == 0:            # tokat anı: kısa beyaz çakma
        bg = cv2.addWeighted(bg, 0.65, np.full_like(bg, 255), 0.35, 0)
    if hayvan in HAYVAN_REN:                       # evcil hayvan önde, köşede oturur
        sag = len(kisiler) != 1 or yakin
        hx_ = W * (0.84 if sag else 0.16)
        hayvan_yapistir(bg, hayvan, tt, hx_, H + 30, (1.0 if yakin else 0.85) * {"kus": 0.75, "marti": 0.9, "tavuk": 0.8, "kuzu": 0.9, "ordek": 0.75, "inek": 1.15, "at": 1.3, "esek": 1.1, "baykus": 0.7, "kurbaga": 0.65, "tavsan": 0.7, "sincap": 0.65}.get(hayvan, 1.0),
                        hayvan_renk)
        ses_ = {"kopek": "havlama", "kedi": "miyav", "kus": "cik", "marti": "marti", "tavuk": "gidak", "kuzu": "mee", "ordek": "vak", "inek": "moo", "at": "kisneme", "esek": "anirma", "baykus": "huhu", "kurbaga": "vrak", "tavsan": "tup", "sincap": "cik"}[hayvan]
        if efekt == ses_ and st is not None and 0.2 < st < 1.4:     # havlarken / miyavlarken balon
            yazi_ = {"kopek": ("HAV!", "WOOF!"), "kedi": ("MİYAV!", "MEOW!"),
                     "kus": ("CİK CİK!", "TWEET!"), "marti": ("ÇIĞLIK!", "SQUAWK!"), "tavuk": ("GIDAK!", "CLUCK!"), "kuzu": ("MEEE!", "BAAA!"), "ordek": ("VAK VAK!", "QUACK!"), "inek": ("MÖÖÖ!", "MOO!"), "at": ("İHİHİHİ!", "NEIGH!"), "esek": ("Aİİİ-AAA!", "HEE-HAW!"), "baykus": ("HU HUU!", "HOO HOO!"), "kurbaga": ("VRAK VRAK!", "RIBBIT!"), "tavsan": ("ZIP ZIP!", "THUMP!"), "sincap": ("ÇIT ÇIT!", "CHITTER!")}[hayvan][0 if _DIL[0] == "tr" else 1]
            balon_ciz(bg, yazi_, hx_ + (-120 if sag else 120), H - 640, 0.2 < st < 0.35, sola=not sag)
    ekler = yer.split("|")[1:]
    if ("yagmur" in ekler or "kar" in ekler) and yer.split("|")[0] in DIS_YER:   # içeride yağmur/kar yağmaz
        hava_ciz(bg, "kar" if "kar" in ekler else "yagmur", tt)
    if "ruzgarli" in ekler and yer.split("|")[0] in DIS_YER:   # rüzgârlı: soldan sağa savrulan sarı-turuncu yapraklar
        import cv2 as _cv
        rs = np.random.default_rng(77)
        for j in range(26):
            hiz_, y0_, faz_ = rs.uniform(500, 900), rs.uniform(200, 1700), rs.uniform(0, 1)
            x_ = ((tt * hiz_ / 1300 + faz_) % 1.0) * 1300 - 110
            y_ = y0_ + 60 * math.sin(tt * 3 + j) + (x_ * 0.12)
            ren_ = [(40, 140, 230), (30, 90, 200), (60, 180, 240), (40, 110, 170)][j % 4]
            a_ = (tt * 300 + j * 40) % 360
            _cv.ellipse(bg, (int(x_), int(y_)), (34, 15), a_, 0, 360, ren_, -1, _cv.LINE_AA)
            _cv.line(bg, (int(x_ - 34 * math.cos(math.radians(a_))), int(y_ - 22 * math.sin(math.radians(a_)))),
                     (int(x_ + 22 * math.cos(math.radians(a_))), int(y_ + 22 * math.sin(math.radians(a_)))), (20, 60, 110), 2, _cv.LINE_AA)
    if "sicak" in ekler and yer.split("|")[0] in DIS_YER:      # sıcak: sağ üstte dönen ışınlı kocaman güneş, sıcak turuncu ton
        import cv2 as _cv
        gx_, gy_ = 880, 260
        for j in range(12):
            a_ = j * math.pi / 6 + tt * 0.4
            _cv.line(bg, (int(gx_ + math.cos(a_) * 150), int(gy_ + math.sin(a_) * 150)),
                     (int(gx_ + math.cos(a_) * 230), int(gy_ + math.sin(a_) * 230)), (90, 215, 255), 14, _cv.LINE_AA)
        _cv.circle(bg, (gx_, gy_), 125, (110, 225, 255), -1, _cv.LINE_AA)
        _cv.circle(bg, (gx_, gy_), 125, (60, 170, 240), 6, _cv.LINE_AA)
        bg[:] = (bg * 0.9 + np.array([60, 150, 255]) * 0.1).astype(np.uint8)
    if "aurora" in ekler and yer.split("|")[0] in DIS_YER:      # kutup ışıkları: lacivert gece göğü, dalgalanan yeşil-mor ışık perdeleri, yıldızlar
        import cv2 as _cv
        bg[:] = (bg * 0.45 + np.array([70, 30, 20]) * 0.55).astype(np.uint8)
        kat_ = np.zeros_like(bg)
        for j, (renk_, y0_, hz_) in enumerate((((140, 230, 90), 70, 0.35), ((200, 120, 170), 170, 0.27), ((170, 240, 120), 270, 0.42))):
            pts_ = []
            for x_ in range(-40, 1121, 40):
                pts_.append((x_, int(y0_ + 70 * math.sin(x_ / 180 + tt * hz_ * 6 + j) + 30 * math.sin(x_ / 70 - tt * 2))))
            for k_ in range(4):                                                     # aşağı sarkan ışık perdesi
                kay_ = np.array([(x_, y_ + k_ * 26) for x_, y_ in pts_], np.int32)
                _cv.polylines(kat_, [kay_], False, tuple(int(c_ * (1 - k_ / 7)) for c_ in renk_), 30, _cv.LINE_AA)
        kat_ = _cv.GaussianBlur(kat_, (0, 0), 18)
        bg[:] = np.clip(bg.astype(np.int16) + kat_.astype(np.int16), 0, 255).astype(np.uint8)
        rs = np.random.default_rng(91)
        for j in range(60):
            x_, y_ = rs.uniform(0, 1080), rs.uniform(0, 900)
            p_ = 0.6 + 0.4 * math.sin(tt * 3 + j)
            _cv.circle(bg, (int(x_), int(y_)), 2 + (j % 3 == 0), tuple(int(255 * p_) for _ in range(3)), -1, _cv.LINE_AA)
    if "dolu" in ekler and yer.split("|")[0] in DIS_YER:        # dolu: gri gökyüzü, çapraz yağan beyaz buz taneleri, yerde seken ve biriken dolu
        import cv2 as _cv
        bg[:] = (bg * 0.68 + np.array([120, 120, 128]) * 0.32).astype(np.uint8)
        rs = np.random.default_rng(57)
        for j in range(48):
            x0_, f_, hz_ = rs.uniform(-100, 1180), rs.uniform(0, 1), rs.uniform(1.3, 1.9)
            u_ = (tt * hz_ + f_) % 1.0
            x_, y_ = x0_ + 160 * u_, -40 + 1940 * u_
            _cv.line(bg, (int(x_ - 14), int(y_ - 90)), (int(x_), int(y_)), (215, 220, 230), 4, _cv.LINE_AA)   # düşüş izi
            _cv.circle(bg, (int(x_), int(y_)), 14, (90, 95, 110), -1, _cv.LINE_AA)
            _cv.circle(bg, (int(x_), int(y_)), 11, (235, 245, 255), -1, _cv.LINE_AA)
            _cv.circle(bg, (int(x_ - 4), int(y_ - 4)), 4, (255, 255, 255), -1, _cv.LINE_AA)
        for j in range(40):                                                     # yerde biriken taneler
            x_, y_ = rs.uniform(0, 1080), rs.uniform(1700, 1900)
            _cv.circle(bg, (int(x_), int(y_)), 7, (235, 240, 245), -1, _cv.LINE_AA)
    if "atesbocegi" in ekler and yer.split("|")[0] in DIS_YER:  # ateş böcekleri: karanlıkta süzülen, yanıp sönen sarı-yeşil ışıklar
        import cv2 as _cv
        rs = np.random.default_rng(91)
        for j in range(22):
            if j % 2 == 0:                                       # yarısı gökyüzünde, yarısı iki kenarda: yüzlerin üstüne binmesin
                x0_, y0_ = rs.uniform(60, 1020), rs.uniform(180, 600)
            else:
                x0_, y0_ = rs.choice([rs.uniform(30, 150), rs.uniform(930, 1050)]), rs.uniform(650, 1500)
            f_ = rs.uniform(0, 6.28)
            x_ = x0_ + (70 if j % 2 == 0 else 30) * math.sin(tt * 0.6 + f_) + 20 * math.sin(tt * 1.7 + j)
            y_ = y0_ + 50 * math.cos(tt * 0.5 + f_ * 1.3)
            par_ = max(0.0, math.sin(tt * 2.2 + f_ * 3)) ** 2
            if par_ < 0.05:
                continue
            hale_ = bg.copy()
            _cv.circle(hale_, (int(x_), int(y_)), 38, (110, 255, 200), -1, _cv.LINE_AA)
            bg[:] = _cv.addWeighted(hale_, 0.35 * par_, bg, 1 - 0.35 * par_, 0)
            _cv.circle(bg, (int(x_), int(y_)), 11, (190, 255, 235), -1, _cv.LINE_AA)
    if "yildizli" in ekler and yer.split("|")[0] in DIS_YER:   # yıldızlı gece: ara ara gökyüzünü çizen kayan yıldız
        import cv2 as _cv
        faz_ = tt % 2.6
        if faz_ < 0.7:
            rs = np.random.default_rng(int(tt / 2.6) * 13 + 5)
            x0_, y0_ = rs.uniform(100, 700), rs.uniform(80, 420)
            u_ = faz_ / 0.7
            hx_, hy_ = x0_ + 520 * u_, y0_ + 210 * u_
            for q in range(10):
                uq = max(0.0, u_ - q * 0.025)
                _cv.circle(bg, (int(x0_ + 520 * uq), int(y0_ + 210 * uq)), max(1, 7 - q // 2), (230, 245, 255), -1, _cv.LINE_AA)
            _cv.circle(bg, (int(hx_), int(hy_)), 10, (255, 255, 255), -1, _cv.LINE_AA)
    if "firtina" in ekler:                                     # fırtına: ara ara şimşek çakar, her yer bir an aydınlanır
        faz = tt % FIRTINA_ARALIK
        if faz < 0.16:
            import cv2 as _cv
            dis_ = yer.split("|")[0] in DIS_YER
            parla = (0.55 if faz < 0.06 or 0.1 < faz < 0.13 else 0.25) * (1.0 if dis_ else 0.45)
            bg[:] = (bg * (1 - parla) + np.array([255, 245, 235]) * parla).astype(np.uint8)
            if dis_ and faz < 0.13:
                rs = np.random.default_rng(int(tt / FIRTINA_ARALIK) * 31 + 7)
                x_, y_ = int(rs.choice([rs.uniform(80, 260), rs.uniform(820, 1000)])), 0
                pts = [(x_, y_)]
                while y_ < 520:
                    x_ += int(rs.uniform(-70, 70)); y_ += int(rs.uniform(50, 110))
                    pts.append((x_, y_))
                _cv.polylines(bg, [np.array(pts, np.int32)], False, (255, 230, 200), 18, _cv.LINE_AA)
                _cv.polylines(bg, [np.array(pts, np.int32)], False, (255, 255, 255), 7, _cv.LINE_AA)
    if "sis" in ekler and not yakin and yer.split("|")[0] in DIS_YER:    # önden süzülen sis bantları
        sis_ciz(bg, tt)
    if hareket in ("kutlama", "dans") or efekt == "alkis":     # konfeti yağar
        konfeti_ciz(bg, tt, tohum)
    ses_yazi = SES_YAZI.get(efekt or "")
    if ses_yazi and st is not None and 0.05 < st < 1.05:          # çizgi film ses yazısı (TAK TAK, DIRIN...)
        yz = ses_yazi[0 if _DIL[0] == "tr" else 1]
        if efekt == "gok" and st < 0.2:
            bg = cv2.addWeighted(bg, 0.35, np.full_like(bg, 255), 0.65, 0)
        ses_patlamasi(bg, yz, W * 0.74, 330 if yakin else 430, 1.12 if st < 0.2 else 1.0, tt)
    renk = _ISIK.get(next((e for e in ("gece", "gun_batimi", "sis") if e in ekler), ""))
    if renk is not None:                           # gece mavi-koyu, gün batımı turuncu ışık: karakterler de o ışıkta
        bg = ((bg.astype(np.uint32) * renk) >> 8).clip(0, 255).astype(np.uint8)
    return bg


def ses_patlamasi(img, yazi: str, x: float, y: float, olc: float = 1.0, tt: float = 0.0) -> None:
    """Çizgi roman ses yazısı: sarı tırtıklı patlama, içinde kalın kırmızı yazı (konuşma balonu değil)."""
    import cv2
    from PIL import Image, ImageDraw
    f = yazi_font(int(70 * olc))
    tw = int(f.getlength(yazi))
    rx, ry = tw / 2 + 70, 105 * olc
    w, h = int(rx * 2 + 40), int(ry * 2 + 40)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = []
    for j in range(28):
        a = j * math.pi / 14 + 0.1 * math.sin(tt * 9)
        r = 1.0 if j % 2 == 0 else 0.74
        pts.append((w / 2 + rx * r * math.cos(a), h / 2 + ry * r * math.sin(a)))
    d.polygon(pts, fill=(255, 220, 70, 255), outline=(52, 32, 26, 255), width=9)
    d.text((w / 2, h / 2), yazi, font=f, fill=(215, 40, 40, 255), anchor="mm", stroke_width=5,
           stroke_fill=(255, 255, 255, 255))
    a = np.asarray(im)
    H, W = img.shape[:2]
    x = min(max(x, w / 2 + 10), W - w / 2 - 10)        # ekrandan taşmasın
    x0, y0 = int(x - w / 2), int(y - h / 2)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0, dx1, dy1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    p = a[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    al = p[..., 3:4].astype(np.float32) / 255
    img[dy0:dy1, dx0:dx1] = (img[dy0:dy1, dx0:dx1] * (1 - al) + p[..., 2::-1] * al).astype(np.uint8)


SES_YAZI = {"kapi": ("TAK TAK!", "KNOCK KNOCK!"), "telefon": ("DIRIN DIRIN!", "RING RING!"),
            "zil": ("DİNG DONG!", "DING DONG!"), "cam": ("ŞANGIR!", "CRASH!"), "carpma": ("GÜM!", "BAM!"),
            "gok": ("GÜRÜLTÜ!", "BOOM!"), "para": ("ŞIKIR!", "KA-CHING!")}
_DIL = ["tr"]      # Kareler bölümün dilini buraya yazar (balon yazıları için)


def balon_ciz(img, yazi: str, x: float, y: float, pop: bool = False, sola: bool = False) -> None:
    """Çizgi film konuşma balonu (beyaz, kalın kenarlı, kısa kuyruklu)."""
    import cv2
    from PIL import Image, ImageDraw
    f = yazi_font(int(78 * (1.15 if pop else 1.0)))
    tw = int(f.getlength(yazi)) + 60
    th = 130
    im = Image.new("RGBA", (tw + 40, th + 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((10, 10, tw + 30, th + 10), fill=(255, 255, 255, 255), outline=(52, 32, 26, 255), width=9)
    k_ = -1 if sola else 1                       # kuyruk konuşana doğru
    cx_ = (tw + 40) // 2
    d.polygon([(cx_ - k_ * 20, th - 4), (cx_ + k_ * 45, th + 60), (cx_ + k_ * 30, th - 10)], fill=(255, 255, 255, 255))
    d.line([(cx_ - k_ * 20, th + 2), (cx_ + k_ * 45, th + 60), (cx_ + k_ * 32, th + 6)], fill=(52, 32, 26, 255), width=9)
    d.text(((tw + 40) / 2, (th + 20) / 2), yazi, font=f, fill=(40, 40, 50, 255), anchor="mm")
    a = np.asarray(im)
    H, W = img.shape[:2]
    h, w = a.shape[:2]
    x0, y0 = int(x - w / 2), int(y - h / 2)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0, dx1, dy1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    p = a[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    al = p[..., 3:4].astype(np.float32) / 255
    img[dy0:dy1, dx0:dx1] = (img[dy0:dy1, dx0:dx1] * (1 - al) + p[..., 2::-1] * al).astype(np.uint8)


_ISIK = {k: np.array(v, np.uint32) for k, v in {"gece": (242, 212, 198), "gun_batimi": (212, 238, 262),
                                                 "sis": (240, 240, 236)}.items()}     # BGR çarpanları (/256)


@lru_cache(maxsize=2)
def _hava_parcalari(tur: str):
    r = np.random.default_rng(5 if tur == "kar" else 6)
    n = 140 if tur == "kar" else 220
    return r.uniform(0, 1, (n, 4)).astype(np.float32)


FIRTINA_ARALIK = 3.1     # fırtınada şimşek aralığı (sn); ses tarafı gök gürültüsünü buna göre koyar


def hava_ciz(img, tur: str, tt: float):
    """Yağmur çizgileri ya da kar taneleri (önde, hareketli)."""
    import cv2
    H, W = img.shape[:2]
    p = _hava_parcalari(tur)
    kat = img.copy()
    for x0, y0, hz, b in p:
        if tur == "kar":
            y = (y0 * H + tt * (90 + 90 * hz)) % H
            x = (x0 * W + math.sin(tt * 1.5 + b * 6) * 30) % W
            cv2.circle(kat, (int(x), int(y)), int(6 + 9 * b), (252, 252, 252), -1, cv2.LINE_AA)
        else:
            y = (y0 * H + tt * (1400 + 900 * hz)) % H
            x = (x0 * W + y * 0.12) % W
            cv2.line(kat, (int(x), int(y)), (int(x + 10), int(y + 60 + 40 * b)), (235, 225, 215), 3, cv2.LINE_AA)
    cv2.addWeighted(kat, 0.55, img, 0.45, 0, img)
    return img


def yatak_arka(img, x: float, hy: float, olc: float, hastane: bool) -> None:
    """Yatakta oturan kişinin arkasındaki başlık ve yastık."""
    import cv2
    K = (40, 34, 30)
    if hastane:                                          # metal boru başlık
        for dx in (-330, 330):
            cv2.line(img, (int(x + dx * olc), int(hy - 170 * olc)), (int(x + dx * olc), int(hy + 420 * olc)),
                     (190, 190, 185), max(6, int(22 * olc)), cv2.LINE_AA)
        for dy in (-160, -70):
            cv2.line(img, (int(x - 330 * olc), int(hy + dy * olc)), (int(x + 330 * olc), int(hy + dy * olc)),
                     (190, 190, 185), max(5, int(16 * olc)), cv2.LINE_AA)
    else:                                                # ahşap başlık
        p0, p1 = (int(x - 360 * olc), int(hy - 120 * olc)), (int(x + 360 * olc), int(hy + 420 * olc))
        cv2.rectangle(img, p0, p1, (60, 95, 140), -1, cv2.LINE_AA)
        cv2.rectangle(img, p0, p1, K, max(3, int(7 * olc)), cv2.LINE_AA)
        cv2.rectangle(img, (p0[0] + int(40 * olc), p0[1] + int(40 * olc)), (p1[0] - int(40 * olc), p1[1]),
                      (75, 115, 165), max(2, int(5 * olc)), cv2.LINE_AA)
    c = (int(x), int(hy + 40 * olc))                     # yastık başın arkasında
    ax = (int(330 * olc), int(170 * olc))
    cv2.ellipse(img, c, ax, 0, 0, 360, (250, 250, 248), -1, cv2.LINE_AA)
    cv2.ellipse(img, c, ax, 0, 0, 360, K, max(3, int(6 * olc)), cv2.LINE_AA)


def yatak_on(img, x: float, hy: float, olc: float, hastane: bool, tt: float) -> None:
    """Belden aşağısını örten battaniye (nefesle hafif kabarır)."""
    import cv2
    H, W = img.shape[:2]
    K = (40, 34, 30)
    renk = (235, 225, 205) if hastane else (150, 110, 200)
    yb = hy + (420 + 4 * math.sin(tt * 1.6)) * olc
    x0, x1 = int(x - 420 * olc), int(x + 420 * olc)
    ust = [(x0, int(yb + 30 * olc))]
    for j in range(9):
        u = j / 8
        ust.append((int(x0 + (x1 - x0) * u), int(yb + math.sin(u * math.pi * 3) * 12 * olc)))
    ust.append((x1, int(yb + 30 * olc)))
    poly = np.array(ust + [(x1 + int(20 * olc), H), (x0 - int(20 * olc), H)], np.int32)
    cv2.fillPoly(img, [poly], renk, cv2.LINE_AA)
    cv2.polylines(img, [poly], True, K, max(3, int(7 * olc)), cv2.LINE_AA)
    kat = (255, 255, 255) if hastane else (200, 170, 235)        # üstte katlanmış çarşaf şeridi
    cv2.line(img, (x0 + int(20 * olc), int(yb + 70 * olc)), (x1 - int(20 * olc), int(yb + 70 * olc)), kat,
             max(6, int(26 * olc)), cv2.LINE_AA)
    for dx in (-0.45, 0.1, 0.5):                                 # kumaş kıvrımları
        cv2.line(img, (int(x + dx * 420 * olc), int(yb + 140 * olc)),
                 (int(x + (dx + 0.08) * 420 * olc), int(yb + 380 * olc)), K, max(2, int(4 * olc)), cv2.LINE_AA)


_SEMSIYE_REN = [(215, 50, 55), (40, 110, 200), (245, 190, 40), (40, 40, 48), (60, 160, 90), (150, 70, 170)]


def temas_ciz(img, hareket: str, arka, on, tt: float) -> None:
    """Sarılma: arkadaki kişinin kolu öndekinin sırtına dolanır, üstte kalp. El sıkışma: ortada sıkışan eller."""
    import cv2
    K = (40, 34, 30)
    (xa, ya, oa, ta), (xo, yo, oo, to) = arka, on
    bgr = lambda c: (int(c[2]), int(c[1]), int(c[0]))          # noqa: E731
    if hareket == "sarilma":
        y_ = int(yo + 360 * oo)
        yon = 1 if xo > xa else -1
        pts = np.array([(xa + yon * 150 * oa, y_ - 20 * oo), (xo - yon * 40 * oo, y_ + 30 * oo),
                        (xo + yon * 130 * oo, y_ + 10 * oo)], np.int32)
        cv2.polylines(img, [pts], False, K, int(96 * oo), cv2.LINE_AA)
        cv2.polylines(img, [pts], False, bgr(ta["govde"]), int(80 * oo), cv2.LINE_AA)
        cv2.ellipse(img, tuple(pts[-1]), (int(46 * oo), int(40 * oo)), 0, 0, 360, K, -1, cv2.LINE_AA)
        cv2.ellipse(img, tuple(pts[-1]), (int(40 * oo), int(34 * oo)), 0, 0, 360, bgr(ta["ten"]), -1, cv2.LINE_AA)
        hx, hy = int((xa + xo) / 2), int(min(ya, yo) - 330 * oo - 20 * math.sin(tt * 3))
        r = int(44 * oo * (1 + 0.08 * math.sin(tt * 8)))
        for dx in (-1, 1):
            cv2.circle(img, (hx + dx * r // 2, hy), r // 2 + 4, K, -1, cv2.LINE_AA)
        cv2.fillPoly(img, [np.array([(hx - r - 4, hy + 4), (hx + r + 4, hy + 4), (hx, hy + r + 14)], np.int32)], K,
                     cv2.LINE_AA)
        for dx in (-1, 1):
            cv2.circle(img, (hx + dx * r // 2, hy), r // 2, (90, 70, 235), -1, cv2.LINE_AA)
        cv2.fillPoly(img, [np.array([(hx - r, hy + 4), (hx + r, hy + 4), (hx, hy + r + 6)], np.int32)], (90, 70, 235),
                     cv2.LINE_AA)
    else:
        mx = int((xa + xo) / 2)
        my = int((ya + yo) / 2 + 560 * oo + math.sin(tt * 14) * 12 * oo)        # el sallanır
        for (x_, y_, o_, t_) in (arka, on):
            yon = 1 if mx > x_ else -1
            bas = (int(x_ + yon * 200 * o_), int(y_ + 380 * o_))
            cv2.line(img, bas, (mx - yon * 30, my), K, int(80 * o_), cv2.LINE_AA)
            cv2.line(img, bas, (mx - yon * 30, my), bgr(t_["govde"]), int(64 * o_), cv2.LINE_AA)
        for (x_, y_, o_, t_), dx in ((arka, -14), (on, 14)):
            cv2.ellipse(img, (mx + dx, my), (int(52 * o_), int(36 * o_)), 0, 0, 360, K, -1, cv2.LINE_AA)
            cv2.ellipse(img, (mx + dx, my), (int(46 * o_), int(30 * o_)), 0, 0, 360, bgr(t_["ten"]), -1, cv2.LINE_AA)


def tokat_kavis(img, vuran, yiyen) -> None:
    """Tokat: vuranın omzundan yiyenin yanağına savrulan kol izi (kavisli hız çizgileri) ve yanakta açık el."""
    import cv2
    K = (40, 34, 30)
    (xv, yv, ov, tv), (xy, yy, oy, ty) = vuran, yiyen
    yon = 1 if xy > xv else -1
    a = np.array([xv + yon * 150 * ov, yv + 330 * ov])
    b = np.array([xy - yon * 150 * oy, yy + 120 * oy])            # yanak hizası (gözleri kapatmaz)
    orta = (a + b) / 2 + np.array([0, -220 * ov])
    for j, k_ in enumerate((0.0, 0.12, 0.24)):                  # üç kavisli hız çizgisi
        pts = []
        for u in np.linspace(0.15, 0.95, 14):
            p = (1 - u) ** 2 * a + 2 * (1 - u) * u * orta + u ** 2 * b
            pts.append((p[0], p[1] + (j - 1) * 34 * ov))
        pts = np.array(pts, np.int32)
        cv2.polylines(img, [pts], False, K, int(18 * ov), cv2.LINE_AA)
        cv2.polylines(img, [pts], False, (250, 250, 245), int(10 * ov), cv2.LINE_AA)
    bgr = (int(tv["ten"][2]), int(tv["ten"][1]), int(tv["ten"][0]))
    c = (int(b[0]), int(b[1]))
    cv2.ellipse(img, c, (int(48 * oy), int(56 * oy)), 0, 0, 360, K, -1, cv2.LINE_AA)
    cv2.ellipse(img, c, (int(41 * oy), int(49 * oy)), 0, 0, 360, bgr, -1, cv2.LINE_AA)
    for i in range(4):                                         # parmaklar
        fx = int(c[0] + (-30 + 20 * i) * oy)
        cv2.ellipse(img, (fx, int(c[1] - 56 * oy)), (int(12 * oy), int(28 * oy)), 0, 0, 360, K, -1, cv2.LINE_AA)
        cv2.ellipse(img, (fx, int(c[1] - 56 * oy)), (int(8 * oy), int(24 * oy)), 0, 0, 360, bgr, -1, cv2.LINE_AA)


def semsiye_ciz(img, x: float, hy: float, olc: float, renk) -> None:
    """Başın üstünde açık şemsiye; sap yandan ele iner."""
    import cv2
    K = (40, 34, 30)
    cx, cy = int(x + 120 * olc), int(hy - 300 * olc)
    r = int(420 * olc)
    hx = cx + int(190 * olc)                                # sap başın yanından aşağı iner, yüzü kapatmaz
    renk = tuple(int(v) for v in renk[::-1])                # RGB -> BGR
    pts = [(cx + r * math.cos(a), cy - r * 0.55 * math.sin(a)) for a in np.linspace(0, math.pi, 25)]
    alt = []
    for i in range(6):                                      # alt kenar dalgalı (6 dilim)
        x0, x1 = cx + r - 2 * r * i / 6, cx + r - 2 * r * (i + 1) / 6
        for u in np.linspace(0, 1, 6)[1:]:
            alt.append((x0 + (x1 - x0) * u, cy + math.sin(u * math.pi) * 26 * olc))
    poly = np.array(pts + alt, np.int32)
    cv2.line(img, (hx, cy), (hx, int(hy + 420 * olc)), K, max(4, int(14 * olc)), cv2.LINE_AA)
    cv2.ellipse(img, (hx - int(26 * olc), int(hy + 420 * olc)), (int(26 * olc), int(26 * olc)), 0, 0, 180,
                K, max(4, int(14 * olc)), cv2.LINE_AA)
    cv2.fillPoly(img, [poly], renk, cv2.LINE_AA)
    for i in range(1, 6):                                   # dilim çizgileri
        bx = cx + r - 2 * r * i / 6
        cv2.line(img, (cx, int(cy - r * 0.55)), (int(bx), cy), tuple(int(v * 0.75) for v in renk),
                 max(2, int(5 * olc)), cv2.LINE_AA)
    cv2.polylines(img, [poly], True, K, max(3, int(8 * olc)), cv2.LINE_AA)
    cv2.circle(img, (cx, int(cy - r * 0.55)), max(3, int(12 * olc)), K, -1, cv2.LINE_AA)


@lru_cache(maxsize=8)
def _araba(renk_no: int, gece: bool):
    """Yandan çizgi film araba (RGBA 520x240), hazır karıştırma dizileriyle."""
    k = Kalem(520, 240)
    r = [(210, 60, 60), (60, 120, 200), (240, 190, 60), (90, 170, 100), (240, 240, 235), (60, 60, 70)][renk_no % 6]
    if gece:
        r = _kar(r, 0.6)
    k.poly([(30, 170), (40, 110), (130, 100), (190, 40), (360, 40), (430, 100), (500, 115), (505, 170)], r)
    for x0, x1 in ((205, 285), (300, 375)):
        k.poly([(x0, 55), (x1, 55), (x1 + (40 if x1 > 300 else 0), 100), (x0 - 10, 100)], (175, 215, 235), 6,
               yumusak=False)
    k.elips(490, 135, 14, 10, (255, 240, 170) if gece else (250, 250, 240), 4)
    if gece:                                               # yanan farın önündeki ışık hüzmesi
        k.d.polygon([(500 * S, 125 * S), (520 * S, 90 * S), (520 * S, 180 * S), (500 * S, 145 * S)],
                    fill=(255, 240, 170, 160))
    for x in (130, 400):
        k.elips(x, 175, 46, 46, (40, 40, 45))
        k.elips(x, 175, 20, 20, (180, 180, 185), 0)
    a = np.asarray(k.bitir()).astype(np.float32) / 255
    al = a[..., 3:4]
    return (a[..., 2::-1] * al * 255).astype(np.float32), (1 - al).astype(np.float32)


def araba_gecir(img, tt: float, tohum: int, gece: bool, zemin: int) -> None:
    """Arkadan ara sıra soldan sağa (ya da tersi) geçen bir araba: sokak canlı görünsün."""
    per = 7.0 + (tohum % 3)
    g = ((tt + tohum * 1.7) % per) / 2.2                  # 2.2 sn'de ekranı geçer, sonra bir süre yok
    if g >= 1:
        return
    renk, ters = _araba(tohum % 6, gece)
    sag = tohum % 2 == 0
    if not sag:
        renk, ters = renk[:, ::-1], ters[:, ::-1]
    h, w = renk.shape[:2]
    H, W = img.shape[:2]
    x0 = int(-w + (W + w) * g) if sag else int(W - (W + w) * g)
    y0 = int(zemin - h + 30)
    sx0, dx0 = max(0, -x0), max(0, x0)
    dx1 = min(W, x0 + w)
    if dx1 <= dx0 or y0 < 0 or y0 + h > H:
        return
    bolge = img[y0:y0 + h, dx0:dx1].astype(np.float32)
    img[y0:y0 + h, dx0:dx1] = (bolge * ters[:, sx0:sx0 + dx1 - dx0] + renk[:, sx0:sx0 + dx1 - dx0]).astype(np.uint8)


def kuslar_ciz(img, tt: float, tohum: int, marti: bool = False) -> None:
    """Gökyüzünde kanat çırparak geçen birkaç kuş (plajda martı). Sahneye canlılık katar, dikkati çekmez."""
    import cv2
    H, W = img.shape[:2]
    rng = np.random.default_rng(1000 + tohum)
    renk = (245, 245, 245) if marti else (60, 55, 55)
    for j in range(int(rng.integers(2, 5))):
        hiz = float(rng.uniform(70, 130))
        yon = 1 if rng.random() < 0.5 else -1
        x0, y0 = float(rng.uniform(0, W)), float(rng.uniform(140, 620))
        x = (x0 + yon * hiz * tt) % (W + 200) - 100
        y = y0 + math.sin(tt * 1.3 + j) * 14
        b = float(rng.uniform(16, 26))
        kan = math.sin(tt * float(rng.uniform(9, 13)) + j * 2.1)          # kanat çırpma
        uc = -b * 0.5 * kan
        pts = np.array([(x - b, y + uc), (x - b * 0.45, y - b * 0.25 - abs(kan) * 4), (x, y),
                        (x + b * 0.45, y - b * 0.25 - abs(kan) * 4), (x + b, y + uc)], np.int32)
        cv2.polylines(img, [pts], False, (40, 34, 30) if marti else renk, 6 if marti else 5, cv2.LINE_AA)
        if marti:
            cv2.polylines(img, [pts], False, renk, 3, cv2.LINE_AA)


@lru_cache(maxsize=1)
def _sis_bandi():
    import cv2
    H, W = 1920, 2160
    m = np.zeros((H, W), np.float32)
    rng = np.random.default_rng(5)
    for _ in range(14):
        cv2.ellipse(m, (int(rng.uniform(0, W)), int(rng.uniform(1150, 1900))), (int(rng.uniform(260, 520)), 70), 0, 0,
                    360, float(rng.uniform(0.35, 0.6)), -1)
    m = cv2.GaussianBlur(m, (0, 0), 45)
    m = (np.minimum(m, 0.55)[1000:] * 256).astype(np.uint16)          # sadece alt kısım (y >= 1000)
    m = np.concatenate([m, m], axis=1)                                   # kaydırma için iki kat genişlik
    return m[..., None], (256 - m)[..., None], (m[..., None].astype(np.uint32) * 228).astype(np.uint32)


def sis_ciz(img, tt: float) -> None:
    """Karakterlerin önünden yavaşça kayan sis bantları (alt yarıda, tamsayı karıştırma)."""
    m, ters, renkli = _sis_bandi()
    H, W = img.shape[:2]
    kay = int(tt * 40) % 2160
    sl = slice(2160 - kay, 2160 - kay + W) if kay else slice(0, W)
    alt = img[1000:]
    alt[:] = ((alt.astype(np.uint32) * ters[:, sl] + renkli[:, sl]) >> 8).astype(np.uint8)


def su_halkalari(img, tt: float, zemin: int) -> None:
    """Yağmurda yerde açılan su halkaları (karakterlerin arkasında, sadece zeminde)."""
    import cv2
    H, W = img.shape[:2]
    p = _hava_parcalari("yagmur")
    for x0, y0, hz, b in p[:30]:
        g = (tt * (1.1 + hz) + b) % 1.0
        cx, cy = int(x0 * W), int(zemin + 20 + y0 * (H - zemin - 30))
        rx, ry = int(8 + 46 * g), int(3 + 13 * g)
        renk = tuple(int(v * (1 - g) + 140 * g) for v in (240, 235, 225))
        cv2.ellipse(img, (cx, cy), (rx, ry), 0, 0, 360, renk, 3, cv2.LINE_AA)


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
    ornek = [("sokak|gece", [{"tr": a, "ifade": "saskin"}], True, a["ad"], 2, "Cüzdanında son 100 lira kalmıştı."),
             ("ev", [{"tr": a, "ifade": "normal", "x": -1}, {"tr": b, "ifade": "mutlu", "x": 1}], False, b["ad"], 1,
              '"Bunda da bir hayır var."'),
             ("ofis", [{"tr": b, "ifade": "kizgin"}], True, b["ad"], 2, '"Hemen odama gel!"')]
    out = []
    for i, (yer, kis, yakin, kon, ag, metin) in enumerate(ornek):
        img = kare(yer, kis, 1.0 + i, yakin, kon, ag, i)
        img = cizgi.eskit(img)
        globals()["yazi"](img, metin)
        p = Path(klasor) / f"kare_{i}.jpg"
        cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        out.append(p)
    return out


# ---------------------------------------------------------------- yakın çekim eşyalar (örnek videodaki ara planlar)
ESYA_KELIME = {
    "para": ("para", "lira", "dolar", "kuruş", "maaş", "borç", "money", "cash", "dollar", "salary", "debt", "bill"),
    "telefon": ("telefon", "mesaj", "aradı", "arama", "phone", "call", "texted", "message"),
    "mektup": ("mektup", "zarf", "not bıraktı", "kağıt", "letter", "envelope", "note"),
    "anahtar": ("anahtar", "key"),
    "saat": ("saat", "dakika", "geç kaldı", "clock", "watch", "minutes", "late"),
    "yuzuk": ("yüzük", "evlenme", "nişan", "ring", "propos", "engage"),
    "cuzdan": ("cüzdan", "wallet"),
    "hediye": ("hediye", "kutu", "paket", "gift", "box", "present"),
    "bilet": ("bilet", "piyango", "ticket", "lottery"),
    "fotograf": ("fotoğraf", "resim", "photo", "picture"),
    "cicek": ("çiçek", "gül ", "buket", "flower", "roses", "bouquet"),
    "pasta": ("pasta", "doğum günü", "cake", "birthday"),
    "ilac": ("ilaç", "hap ", "reçete", "pill", "medicine", "prescription"),
    "valiz": ("valiz", "bavul", "suitcase", "luggage"),
    "kolye": ("kolye", "necklace", "locket"),
    "semsiye": ("şemsiye", "umbrella"),
    "balon": ("balon", "balloon"),
    "kalem": ("kalem", "imzala", "imza at", " pen ", "sign the"),
    "sozlesme": ("sözleşme", "vasiyet", "senet", "tapu", "contract", "the will", "deed"),
    "gunluk": ("günlüğ", "günlük defter", "diary", "journal"),
    "koli": ("koli", "kargo", "parcel", "delivery box"),
    "kitap": ("kitab", "kitap", "roman ", " book", "novel"),
    "simit": ("simit", "simid", "bagel"),
    "futbol_topu": ("futbol topu", "topu kaptı", "topa vur", "soccer ball", "football"),
    "oyuncak_ayi": ("oyuncak ayı", "ayıcı", "pelüş ayı", "teddy"),
    "kestane": ("kestane", "közde kestane", "kebap kestane", "chestnut"),
    "dondurma": ("dondurma", "külah dondurma", "ice cream"),
    "harita": ("hazine harita", "eski harita", "treasure map", "old map"),
    "el_feneri": ("el fener", "fenerini yak", "feneri yak", "flashlight", "torch light"),
    "pusula": ("pusula", "compass"),
    "durbun": ("dürbün", "binocular"),
    "kupa": ("kupayı", "kupa kazan", "şampiyonluk kupa", "altın kupa", "trophy"),
    "sandik": ("hazine sandı", "sandığı aç", "eski sandık", "treasure chest"),
    "gazete": ("gazete", "manşet", "newspaper", "headline"),
    "pizza": ("pizza", "pizzayı", "pizza kutusu", "dilim pizza"),
    "tac": ("taç", "tacı", "tacını", "crown", "kraliçe tacı", "kral tacı"),
    "mikrofon": ("mikrofon", "mikrofonu", "microphone", "sahneye çık"),
    "cay": ("çay bardağ", "bir çay", "çayını", "çayı ", "tea glass", "cup of tea"),
}       # "bebek" kelimeyle seçilmez ("bebeğim" sevgi sözü de olur): yalnız yazar nesne=bebek derse


NESNE_ESYA = {"para": "para", "telefon": "telefon", "zarf": "mektup", "mektup": "mektup", "sozlesme": "sozlesme",
              "gunluk": "gunluk", "anahtar": "anahtar", "yuzuk": "yuzuk", "kolye": "kolye", "hediye": "hediye",
              "koli": "koli", "bebek": "bebek", "kitap": "kitap", "bilet": "bilet", "canta": "cuzdan", "fotograf": "fotograf", "cicek": "cicek",
              "pasta": "pasta", "ilac": "ilac", "valiz": "valiz", "semsiye": "semsiye", "balon": "balon",
              "kalem": "kalem", "simit": "simit", "cay": "cay", "futbol_topu": "futbol_topu", "oyuncak_ayi": "oyuncak_ayi", "kestane": "kestane", "dondurma": "dondurma", "harita": "harita", "el_feneri": "el_feneri", "pusula": "pusula", "kupa": "kupa", "sandik": "sandik", "gazete": "gazete", "pizza": "pizza", "tac": "tac", "mikrofon": "mikrofon", "durbun": "durbun"}     # hikaye yazarının "nesne" alanı


HAREKET_ESYA = {"saat_bakma": "saat", "teklif": "yuzuk"}     # bu hareketlerde eşya yakın planı gelir


def esya_bul(metin: str) -> str | None:
    m = f" {str(metin).lower()} "
    for ad, kel in ESYA_KELIME.items():
        if any(k in m for k in kel):
            return ad
    return None


@lru_cache(maxsize=16)
def esya_ciz(ad: str, ten: tuple = (222, 168, 125)):
    """Bir eşyanın büyük yakın planı (RGBA 1000x1000), gerekiyorsa elde tutulur."""
    k = Kalem(1000, 1000)
    c = 500
    elde = ad in ("para", "telefon", "mektup", "anahtar", "bilet", "yuzuk", "fotograf", "cicek", "ilac",
                  "balon", "kalem", "semsiye", "simit")
    if elde:                                        # tutan kol ve el (alttan)
        k.kol([(c + 120, 1080), (c + 70, 820), (c + 20, 690)], (150, 50, 50), 150)
    if ad == "para":
        for i, (dx, dy, a) in enumerate(((-30, 20, -12), (0, 0, -4), (30, -20, 6))):
            r = math.radians(a)
            pts = [(-230, -120), (230, -120), (230, 120), (-230, 120)]
            pts = [(c + dx + x * math.cos(r) - y * math.sin(r), 470 + dy + x * math.sin(r) + y * math.cos(r)) for x, y in pts]
            k.poly(pts, (120, 175, 110) if i != 1 else (110, 165, 100), 8, yumusak=False)
            cx_, cy_ = sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4
            k.elips(cx_, cy_, 60, 60, (90, 140, 85), 6)
            k.elips(cx_, cy_, 30, 30, (200, 220, 170), 4)
    elif ad == "mikrofon":                          # mikrofon: sahne ayağında gümüş ızgaralı mikrofon, kablo, arkada spot ışığı ve notalar
        k.poly([(c - 360, 120), (c + 360, 120), (c + 200, 980), (c - 200, 980)], (255, 240, 190), 0, yumusak=False)   # spot ışığı
        k.cizgi([(c, 560), (c, 900)], 22, (60, 60, 70))                                                   # ayak
        k.elips(c, 910, 170, 30, (50, 50, 60), 7)                                                        # taban
        k.poly([(c - 40, 430), (c + 40, 430), (c + 30, 600), (c - 30, 600)], (40, 40, 50), 8, yumusak=False)   # sap
        k.elips(c, 330, 120, 140, (190, 195, 205), 9)                                                    # başlık
        for j in range(-4, 5):                                                                            # ızgara
            k.cizgi([(c + j * 24, 210 + abs(j) * 6), (c + j * 24, 450 - abs(j) * 6)], 4, (120, 125, 140))
        for j in range(-4, 5):
            k.cizgi([(c - 110 + abs(j) * 6, 330 + j * 26), (c + 110 - abs(j) * 6, 330 + j * 26)], 4, (120, 125, 140))
        k.poly([(c - 125, 400), (c + 125, 400), (c + 125, 440), (c - 125, 440)], (220, 60, 70), 6, yumusak=False)   # kırmızı halka
        k.cizgi([(c + 30, 600), (c + 140, 760), (c + 260, 720), (c + 330, 900)], 9, (40, 40, 50))       # kablo
        for x_, y_ in ((c - 300, 260), (c + 300, 200), (c + 260, 470)):                                  # notalar
            k.elips(x_, y_, 30, 22, (60, 60, 200), 0)
            k.cizgi([(x_ + 26, y_), (x_ + 26, y_ - 100)], 8, (60, 60, 200))
            k.cizgi([(x_ + 26, y_ - 100), (x_ + 70, y_ - 70)], 8, (60, 60, 200))
    elif ad == "tac":                               # taç: kadife yastık üstünde altın taç, sivri uçlarda incili toplar, ortada kırmızı ve mavi taşlar
        k.elips(c, 780, 330, 90, (150, 40, 60), 9)                                                       # kadife yastık
        k.elips(c, 760, 300, 60, (180, 60, 80), 0)
        for x_ in (c - 320, c + 320):
            k.elips(x_, 800, 30, 30, (240, 200, 70), 5)                                                  # püsküller
        A_ = (245, 195, 60)
        uc_ = [(c - 250, 680), (c - 260, 360), (c - 140, 500), (c, 300), (c + 140, 500), (c + 260, 360), (c + 250, 680)]
        k.poly(uc_, A_, 9, yumusak=False)                                                                  # gövde ve sivri uçlar
        k.poly([(c - 250, 600), (c + 250, 600), (c + 250, 690), (c - 250, 690)], (225, 170, 40), 7, yumusak=False)   # alt bant
        for x_, y_ in ((c - 260, 345), (c, 285), (c + 260, 345)):
            k.elips(x_, y_, 30, 30, (250, 250, 245), 6)                                                  # inciler
        for x_, renk_ in ((c - 150, (60, 90, 220)), (c, (220, 40, 60)), (c + 150, (60, 170, 90))):
            k.elips(x_, 645, 34, 28, renk_, 6)                                                           # taşlar
            k.elips(x_ - 10, 635, 9, 7, (255, 255, 255), 0)
        k.elips(c, 470, 40, 52, (220, 40, 60), 7)                                                        # ortadaki büyük yakut
        k.elips(c - 12, 452, 12, 14, (255, 255, 255), 0)
        for x_, y_ in ((c - 330, 300), (c + 340, 260), (c + 300, 520)):                                   # parıltılar
            k.cizgi([(x_ - 30, y_), (x_ + 30, y_)], 6, (255, 240, 170))
            k.cizgi([(x_, y_ - 30), (x_, y_ + 30)], 6, (255, 240, 170))
    elif ad == "pizza":                             # pizza: açık karton kutuda dilimli pizza, bir dilim peynir uzatarak kalkıyor
        k.poly([(c - 360, 300), (c + 360, 300), (c + 360, 860), (c - 360, 860)], (200, 160, 110), 9, yumusak=False)     # kutu
        k.poly([(c - 330, 330), (c + 330, 330), (c + 330, 830), (c - 330, 830)], (225, 190, 140), 0, yumusak=False)
        cy_ = 580
        k.elips(c, cy_, 240, 230, (215, 150, 70), 9)                                                             # hamur kenarı
        k.elips(c, cy_, 205, 195, (230, 80, 50), 0)                                                              # sos
        k.elips(c, cy_, 190, 180, (250, 215, 110), 0)                                                            # peynir
        for ax_, ay_ in ((-90, -80), (60, -110), (110, 20), (-30, 60), (-120, 40), (40, 120), (130, -60)):      # sucuk
            k.elips(c + ax_, cy_ + ay_, 26, 24, (180, 50, 40), 4)
        for ax_, ay_ in ((-10, -40), (80, 80), (-80, 110), (20, -130)):                                         # zeytin / yeşillik
            k.elips(c + ax_, cy_ + ay_, 12, 12, (60, 120, 60), 0)
        for j in range(4):                                                                                       # dilim çizgileri
            a_ = j * 3.14159 / 4
            k.cizgi([(c - 205 * np.cos(a_), cy_ - 195 * np.sin(a_)), (c + 205 * np.cos(a_), cy_ + 195 * np.sin(a_))], 5, (200, 130, 60))
        k.poly([(c + 70, 470), (c + 230, 250), (c + 340, 330)], (250, 215, 110), 8, yumusak=False)                # kalkan dilim
        k.cizgi([(c + 230, 250), (c + 340, 330)], 22, (215, 150, 70))                                           # dilimin kenarı
        k.elips(c + 230, 340, 20, 18, (180, 50, 40), 4)
        for j in range(3):                                                                                       # uzayan peynir
            k.cizgi([(c + 80 + j * 22, 470 - j * 30), (c + 40 + j * 22, 540 - j * 20)], 6, (250, 225, 140))
    elif ad == "gazete":                            # gazete: katlanmış kâğıt, kalın manşet çubuğu, fotoğraf kutusu, sütun çizgileri
        k.poly([(c - 330, 220), (c + 330, 220), (c + 340, 860), (c - 320, 870)], (240, 236, 225), 9, yumusak=False)   # sayfa
        k.poly([(c - 290, 260), (c + 290, 260), (c + 290, 300), (c - 290, 300)], (40, 40, 45), 0, yumusak=False)      # gazete adı şeridi
        for j in range(2):                                                                                         # manşet
            k.poly([(c - 290, 340 + j * 60), (c + (290 if j == 0 else 120), 340 + j * 60), (c + (290 if j == 0 else 120), 380 + j * 60),
                    (c - 290, 380 + j * 60)], (60, 60, 65), 0, yumusak=False)
        k.poly([(c - 290, 480), (c - 20, 480), (c - 20, 690), (c - 290, 690)], (170, 190, 210), 6, yumusak=False)   # fotoğraf
        k.elips(c - 160, 560, 50, 50, (120, 140, 160), 0)
        k.poly([(c - 270, 680), (c - 200, 610), (c - 140, 660), (c - 80, 590), (c - 30, 680)], (90, 110, 130), 0, yumusak=False)
        for j in range(8):                                                                                         # sütun çizgileri
            k.cizgi([(c + 20, 495 + j * 26), (c + 290, 495 + j * 26)], 6, (150, 150, 155))
        for j in range(5):
            k.cizgi([(c - 290, 720 + j * 26), (c + 290, 720 + j * 26)], 6, (150, 150, 155))
        k.cizgi([(c, 220), (c + 10, 870)], 4, (200, 196, 185))                                                     # katlama izi
    elif ad == "sandik":                            # hazine sandığı: tahta gövde, demir kuşaklar, yarı açık kapak, taşan altınlar ve parıltı
        T_, D_ = (150, 95, 50), (90, 90, 100)
        k.poly([(c - 300, 480), (c + 300, 480), (c + 300, 820), (c - 300, 820)], T_, 10, yumusak=False)        # gövde
        k.poly([(c - 300, 480), (c + 300, 480), (c + 260, 260), (c - 260, 260)], _ac(T_, 0.15), 10, yumusak=False)   # açık kapak
        for x_ in (c - 220, c + 220):                                                                         # demir kuşaklar
            k.poly([(x_ - 26, 480), (x_ + 26, 480), (x_ + 26, 820), (x_ - 26, 820)], D_, 6, yumusak=False)
            k.poly([(x_ - 22, 300), (x_ + 22, 300), (x_ + 26, 480), (x_ - 26, 480)], D_, 6, yumusak=False)
        k.poly([(c - 50, 560), (c + 50, 560), (c + 50, 660), (c - 50, 660)], (220, 180, 60), 6, yumusak=False)   # kilit
        k.elips(c, 600, 14, 20, (40, 30, 20), 0)
        for x_, y_ in ((c - 180, 470), (c - 90, 450), (c, 440), (c + 90, 455), (c + 180, 470), (c - 130, 420), (c + 40, 410), (c + 140, 425)):
            k.elips(x_, y_, 48, 26, (240, 195, 60), 5)                                                       # taşan altınlar
            k.elips(x_ - 10, y_ - 6, 14, 6, (255, 240, 170), 0)
        for x_, y_ in ((c - 300, 300), (c + 320, 340), (c - 40, 300)):                                      # parıltılar
            k.poly([(x_, y_ - 40), (x_ + 10, y_ - 10), (x_ + 40, y_), (x_ + 10, y_ + 10), (x_, y_ + 40), (x_ - 10, y_ + 10), (x_ - 40, y_), (x_ - 10, y_ - 10)],
                   (255, 245, 180), 0, yumusak=False)
    elif ad == "kupa":                              # kupa: parlak altın kupa, iki kulp, ayak ve kaide, üstünde yıldız
        AL = (235, 185, 50)
        k.poly([(c - 190, 300), (c + 190, 300), (c + 150, 560), (c + 60, 640), (c - 60, 640), (c - 150, 560)], AL, 10)   # hazne
        k.elips(c, 300, 190, 40, _ac(AL, 0.35), 8)                                                         # ağız
        for s_ in (-1, 1):                                                                                 # kulplar
            k.cizgi([(c + s_ * 185, 340), (c + s_ * 290, 360), (c + s_ * 290, 470), (c + s_ * 160, 520)], 26, (40, 30, 20))
            k.cizgi([(c + s_ * 185, 340), (c + s_ * 290, 360), (c + s_ * 290, 470), (c + s_ * 160, 520)], 16, AL)
        k.poly([(c - 30, 640), (c + 30, 640), (c + 40, 760), (c - 40, 760)], AL, 8, yumusak=False)       # ayak
        k.poly([(c - 160, 760), (c + 160, 760), (c + 180, 860), (c - 180, 860)], (90, 60, 40), 9, yumusak=False)   # kaide
        k.poly([(c - 90, 790), (c + 90, 790), (c + 90, 830), (c - 90, 830)], (220, 200, 150), 0, yumusak=False)    # isim plakası
        pts = [(c + (60 if j % 2 == 0 else 25) * math.cos(j * math.pi / 5 - math.pi / 2),
                450 + (60 if j % 2 == 0 else 25) * math.sin(j * math.pi / 5 - math.pi / 2)) for j in range(10)]
        k.poly(pts, (255, 240, 150), 5, yumusak=False)                                                     # yıldız
        k.cizgi([(c - 140, 340), (c - 100, 540)], 14, (255, 245, 200))                                     # parlama
    elif ad == "durbun":                            # dürbün: iki siyah tüp, ortada ayar tekerleği, mavi parlayan mercekler, boyun askısı
        k.cizgi([(c - 260, 300), (c - 120, 180), (c + 120, 180), (c + 260, 300)], 8, (150, 60, 50))   # askı
        for s_ in (-1, 1):
            x0 = c + s_ * 150
            k.poly([(x0 - 95, 330), (x0 + 95, 330), (x0 + 115, 720), (x0 - 115, 720)], (45, 45, 50), 9, yumusak=False)
            k.poly([(x0 - 100, 460), (x0 + 100, 460), (x0 + 104, 540), (x0 - 104, 540)], (75, 75, 80), 0, yumusak=False)   # kauçuk bant
            k.elips(x0, 735, 112, 46, (30, 30, 35), 8)
            k.elips(x0, 735, 88, 34, (110, 170, 220), 0)                                                # mercek
            k.elips(x0 - 30, 725, 26, 10, (220, 240, 255), 0)
        k.poly([(c - 60, 380), (c + 60, 380), (c + 60, 600), (c - 60, 600)], (60, 60, 65), 8, yumusak=False)   # köprü
        k.elips(c, 360, 50, 34, (110, 110, 115), 7)                                                      # ayar tekerleği
    elif ad == "pusula":                            # pusula: pirinç kasa, cam kadran, dört yön harfi, kırmızı-beyaz ibre
        k.elips(c, 520, 300, 300, (200, 160, 80), 12)                                                 # pirinç kasa
        k.elips(c, 200, 50, 40, (200, 160, 80), 9)                                                    # halka
        k.elips(c, 520, 250, 250, (245, 240, 225), 8)                                                 # kadran
        for j in range(16):
            a_ = j * math.pi / 8
            u0, u1 = (200, 240) if j % 4 == 0 else (220, 240)
            k.cizgi([(c + math.cos(a_) * u0, 520 + math.sin(a_) * u0), (c + math.cos(a_) * u1, 520 + math.sin(a_) * u1)],
                    8 if j % 4 == 0 else 4, (70, 60, 50))
        for harf_x, harf_y in ((0, -165), (0, 165), (-165, 0), (165, 0)):                              # yön işaretleri (küçük üçgenler)
            k.poly([(c + harf_x - 18, 520 + harf_y), (c + harf_x + 18, 520 + harf_y), (c + harf_x * 1.12, 520 + harf_y * 1.12)],
                   (70, 60, 50), 0, yumusak=False)
        k.poly([(c - 26, 520), (c + 26, 520), (c, 330)], (210, 50, 50), 5, yumusak=False)              # kuzey ibresi
        k.poly([(c - 26, 520), (c + 26, 520), (c, 710)], (240, 240, 245), 5, yumusak=False)
        k.elips(c, 520, 22, 22, (200, 160, 80), 5)
        k.elips(c - 90, 430, 60, 30, (255, 255, 255), 0)                                              # cam parlaması
    elif ad == "el_feneri":                         # el feneri: siyah gövde, kauçuk tutamak, parlak cam, önüne yayılan sarı ışık konisi
        k.poly([(c + 40, 430), (c + 470, 230), (c + 470, 770), (c + 40, 570)], (255, 245, 170), 0, yumusak=False)   # ışık konisi
        k.poly([(c - 380, 450), (c - 40, 450), (c - 40, 550), (c - 380, 550)], (45, 45, 50), 9, yumusak=False)          # gövde
        for j in range(5):
            k.cizgi([(c - 340 + j * 50, 455), (c - 340 + j * 50, 545)], 8, (70, 70, 75))                             # tutamak çizgileri
        k.poly([(c - 60, 410), (c + 50, 380), (c + 50, 620), (c - 60, 590)], (60, 60, 65), 9, yumusak=False)           # baş
        k.elips(c + 50, 500, 30, 118, (255, 250, 210), 7)                                                              # cam
        k.poly([(c - 220, 440), (c - 180, 440), (c - 180, 460), (c - 220, 460)], (220, 60, 50), 4, yumusak=False)       # düğme
    elif ad == "harita":                            # hazine haritası: kenarları kıvrık eski parşömen, kesik çizgili yol, ada, kırmızı X
        k.poly([(c - 360, 260), (c + 330, 230), (c + 370, 760), (c - 340, 790)], (235, 215, 165), 10)
        k.elips(c - 345, 520, 40, 270, (215, 190, 135), 6)                                            # kıvrık kenarlar
        k.elips(c + 355, 495, 40, 270, (215, 190, 135), 6)
        k.poly([(c - 220, 420), (c - 60, 360), (c + 140, 400), (c + 200, 560), (c + 60, 660), (c - 180, 640), (c - 250, 540)],
               (150, 190, 110), 6)                                                                    # ada
        for j in range(7):                                                                            # kesik çizgili yol
            x0, y0 = c - 180 + j * 45, 600 - j * 28 + (j % 2) * 18
            k.cizgi([(x0, y0), (x0 + 25, y0 - 12)], 8, (120, 80, 50))
        k.cizgi([(c + 120, 400), (c + 180, 460)], 14, (200, 40, 40))                                  # kırmızı X
        k.cizgi([(c + 180, 400), (c + 120, 460)], 14, (200, 40, 40))
        k.elips(c - 260, 330, 40, 40, (235, 215, 165), 5)                                             # pusula gülü
        k.cizgi([(c - 260, 280), (c - 260, 380)], 5, (90, 60, 40))
        k.cizgi([(c - 310, 330), (c - 210, 330)], 5, (90, 60, 40))
        for dx, dy in ((-60, 0), (60, 30)):                                                           # dalgalar
            k.cizgi([(c + 230 + dx, 700 + dy), (c + 250 + dx, 690 + dy), (c + 270 + dx, 700 + dy)], 5, (80, 130, 170))
    elif ad == "dondurma":                          # külah dondurma: kafes desenli külah, üç top (çilek, vanilya, çikolata), tepede kiraz
        k.poly([(c - 170, 560), (c + 170, 560), (c, 1000)], (215, 165, 95), 10)                     # külah
        for j in range(-6, 7):                                                                       # kafes deseni (külahın içinde kalır)
            for yon in (1, -1):
                for q_ in range(12):
                    y0, y1 = 560 + q_ * 30, 560 + (q_ + 1) * 30
                    x0, x1 = c + j * 55 + yon * (y0 - 560) * 0.5, c + j * 55 + yon * (y1 - 560) * 0.5
                    if all(abs(x_ - c) < 165 * (1000 - y_) / 440 - 8 for x_, y_ in ((x0, y0), (x1, y1))):
                        k.cizgi([(x0, y0), (x1, y1)], 5, (175, 120, 60))
        k.poly([(c - 170, 560), (c + 170, 560), (c + 175, 520), (c - 175, 520)], (215, 165, 95), 8, yumusak=False)
        for dx, dy, renk in ((-95, 470, (240, 160, 180)), (95, 470, (250, 240, 215)), (0, 330, (120, 75, 45))):
            k.elips(c + dx, dy, 135, 120, renk, 9)                                                     # toplar
            k.elips(c + dx - 45, dy - 45, 28, 18, (255, 255, 255), 0)                                   # parlama
        k.elips(c - 60, 575, 30, 40, (240, 160, 180), 0)                                               # akan damla
        k.elips(c + 20, 210, 34, 34, (210, 40, 40), 7)                                                 # kiraz
        k.cizgi([(c + 20, 180), (c + 55, 110)], 6, (60, 110, 60))
    elif ad == "kestane":                           # kâğıt külahta sıcak kestaneler, üstünden tüten buhar
        k.poly([(c - 230, 420), (c + 230, 420), (c, 960)], (240, 225, 190), 10)                      # külah
        k.cizgi([(c - 120, 600), (c + 120, 600)], 6, (200, 180, 140))
        for dx, dy in ((-150, 390), (-60, 370), (40, 380), (130, 395), (-100, 310), (0, 300), (95, 315), (-40, 235), (55, 240)):
            k.elips(c + dx, dy, 62, 54, (120, 70, 40), 8)                                          # kestane
            k.elips(c + dx, dy + 28, 50, 22, (225, 195, 150), 0)                                     # açık dip
            k.elips(c + dx - 18, dy - 18, 14, 10, (175, 120, 80), 0)                                  # parlama
        for j in range(3):                                                                           # buhar
            x0 = c - 90 + j * 90
            k.cizgi([(x0, 170), (x0 + 25, 120), (x0 - 10, 70), (x0 + 20, 20)], 10, (240, 240, 245))
    elif ad == "oyuncak_ayi":                       # pelüş oyuncak ayı: tombul gövde, yuvarlak kulaklar, boynunda kurdele
        kah, ac_ = (175, 120, 75), (225, 185, 145)
        k.elips(c, 690, 230, 230, kah, 10)                                                         # gövde
        k.elips(c, 720, 130, 140, ac_, 0)
        for s_ in (-1, 1):
            k.elips(c + s_ * 230, 620, 80, 110, kah, 9)                                            # kollar
            k.elips(c + s_ * 140, 900, 100, 80, kah, 9)                                            # bacaklar
            k.elips(c + s_ * 140, 920, 55, 45, ac_, 0)
            k.elips(c + s_ * 150, 160, 80, 80, kah, 9)                                             # kulaklar
            k.elips(c + s_ * 150, 160, 42, 42, ac_, 0)
        k.elips(c, 330, 210, 190, kah, 10)                                                         # baş
        k.elips(c, 400, 95, 75, ac_, 6)                                                            # ağız çevresi
        k.elips(c, 370, 34, 24, (50, 35, 30), 0)                                                   # burun
        for s_ in (-1, 1):
            k.elips(c + s_ * 75, 300, 20, 22, (30, 25, 25), 0)
            k.elips(c + s_ * 75 - 6, 294, 7, 7, (255, 255, 255), 0)
        k.poly([(c - 110, 500), (c, 545), (c - 110, 590)], (220, 60, 80), 6)                       # kurdele
        k.poly([(c + 110, 500), (c, 545), (c + 110, 590)], (220, 60, 80), 6)
        k.elips(c, 545, 26, 26, (200, 45, 65), 5)
    elif ad == "futbol_topu":                       # futbol topu: beyaz, siyah beşgenler (yakın plan, yerde)
        k.elips(c, 860, 300, 50, (90, 90, 90), 0)                                                     # gölge
        k.elips(c, 470, 330, 330, (250, 250, 250), 12)
        def besgen(x0, y0, r0, a0=0.0):
            k.poly([(x0 + r0 * math.cos(a0 + j * 2 * math.pi / 5 - math.pi / 2),
                     y0 + r0 * math.sin(a0 + j * 2 * math.pi / 5 - math.pi / 2)) for j in range(5)], (35, 35, 40), 6,
                   yumusak=False)
        besgen(c, 470, 95)
        for j in range(5):
            a_ = j * 2 * math.pi / 5 - math.pi / 2
            besgen(c + math.cos(a_) * 245, 470 + math.sin(a_) * 245, 75, a_ + math.pi)
            k.cizgi([(c + math.cos(a_) * 95, 470 + math.sin(a_) * 95), (c + math.cos(a_) * 185, 470 + math.sin(a_) * 185)], 7,
                    (60, 60, 65))
    elif ad == "simit":                             # susamlı simit: kalın halka, kızarmış kabuk, susamlar
        k.elips(c, 470, 290, 250, (190, 115, 55), 12)
        k.elips(c - 20, 445, 230, 190, (210, 140, 70), 0)
        k.elips(c, 470, 115, 95, (245, 240, 230), 10)
        k.d.ellipse(((c - 105) * S, (470 - 85) * S, (c + 105) * S, (470 + 85) * S), fill=(0, 0, 0, 0))   # delik
        rng_ = np.random.default_rng(5)
        for _ in range(70):
            a_ = rng_.uniform(0, 2 * math.pi)
            u_ = rng_.uniform(0.5, 0.92)
            k.elips(c + math.cos(a_) * 270 * u_, 470 + math.sin(a_) * 230 * u_, 11, 7, (250, 240, 215), 0)
    elif ad == "cay":                               # ince belli çay bardağı, tabak, şeker
        k.elips(c, 780, 300, 70, (230, 230, 235), 10)                                   # tabak
        k.elips(c, 770, 240, 45, (210, 60, 60), 0)
        k.poly([(c - 150, 250), (c + 150, 250), (c + 95, 480), (c + 150, 730), (c - 150, 730), (c - 95, 480)],
               (170, 50, 30), 10)                                                       # çay
        k.poly([(c - 150, 250), (c + 150, 250), (c + 135, 300), (c - 135, 300)], (215, 120, 70), 0)
        k.cizgi([(c - 120, 330), (c - 85, 470)], 12, (255, 255, 255))                   # parıltı
        k.poly([(c + 230, 690), (c + 310, 690), (c + 310, 760), (c + 230, 760)], (250, 250, 250), 6, yumusak=False)
        for j in range(3):
            k.cizgi([(c - 60 + j * 60, 220), (c - 40 + j * 60, 150), (c - 60 + j * 60, 80)], 8, (235, 235, 235))
    elif ad == "telefon":
        k.poly([(c - 150, 230), (c + 150, 230), (c + 150, 780), (c - 150, 780)], (40, 40, 48), 9, yumusak=False)
        k.poly([(c - 120, 270), (c + 120, 270), (c + 120, 720), (c - 120, 720)], (150, 210, 240), 5, yumusak=False)
        for y in (330, 430, 530):
            k.poly([(c - 90, y), (c + 60, y), (c + 60, y + 60), (c - 90, y + 60)], (250, 250, 250), 4)
        k.elips(c, 750, 14, 14, (80, 80, 90), 3)
    elif ad == "mektup":
        k.poly([(c - 280, 300), (c + 280, 300), (c + 280, 660), (c - 280, 660)], (240, 225, 190), 9, yumusak=False)
        k.poly([(c - 280, 300), (c, 500), (c + 280, 300)], (225, 205, 165), 8, yumusak=False)
        k.elips(c, 500, 50, 50, (180, 40, 40), 7)
    elif ad == "anahtar":
        k.elips(c - 170, 420, 110, 110, (225, 185, 70), 10)
        k.elips(c - 170, 420, 45, 45, (120, 110, 100), 6)
        k.poly([(c - 70, 395), (c + 260, 395), (c + 260, 445), (c - 70, 445)], (225, 185, 70), 9, yumusak=False)
        for x in (c + 150, c + 210):
            k.poly([(x, 445), (x + 40, 445), (x + 40, 520), (x, 520)], (225, 185, 70), 8, yumusak=False)
    elif ad == "saat":
        k.elips(c, 480, 290, 290, (190, 140, 70), 12)
        k.elips(c, 480, 240, 240, (250, 245, 230), 8)
        for i in range(12):
            a = math.radians(i * 30)
            k.cizgi([(c + 200 * math.cos(a), 480 + 200 * math.sin(a)), (c + 225 * math.cos(a), 480 + 225 * math.sin(a))], 8)
        k.cizgi([(c, 480), (c, 300)], 14)
        k.cizgi([(c, 480), (c + 120, 540)], 12)
        k.elips(c, 480, 20, 20, (180, 40, 40), 5)
    elif ad == "yuzuk":
        k.elips(c, 520, 170, 150, (225, 185, 70), 12)
        k.elips(c, 520, 115, 95, (0, 0, 0, 0), 0)
        k.d.ellipse(((c - 115) * S, (520 - 95) * S, (c + 115) * S, (520 + 95) * S), fill=(0, 0, 0, 0))
        k.poly([(c - 70, 360), (c, 260), (c + 70, 360), (c, 420)], (130, 200, 235), 8)
    elif ad == "cuzdan":                            # açık cüzdan: içinden kart ve para görünür, dikiş izi
        k.poly([(c - 170, 250), (c + 120, 250), (c + 120, 420), (c - 170, 420)], (110, 170, 110), 7, yumusak=False)
        k.poly([(c - 60, 230), (c + 200, 230), (c + 200, 380), (c - 60, 380)], (70, 120, 200), 7, yumusak=False)
        k.poly([(c - 30, 270), (c + 40, 270), (c + 40, 320), (c - 30, 320)], (230, 200, 90), 0, yumusak=False)
        k.poly([(c - 260, 300), (c + 260, 300), (c + 260, 680), (c - 260, 680)], (120, 75, 45), 10, yumusak=False)
        k.poly([(c - 260, 300), (c + 260, 300), (c + 260, 460), (c - 260, 460)], (140, 90, 55), 8, yumusak=False)
        for x in range(c - 235, c + 240, 32):             # dikiş izi
            k.cizgi([(x, 662), (x + 16, 662)], 4, (190, 150, 110))
        k.elips(c + 200, 450, 28, 28, (225, 185, 70), 6)
    elif ad == "hediye":
        k.poly([(c - 250, 400), (c + 250, 400), (c + 250, 780), (c - 250, 780)], (190, 50, 60), 10, yumusak=False)
        k.poly([(c - 280, 320), (c + 280, 320), (c + 280, 420), (c - 280, 420)], (210, 60, 70), 10, yumusak=False)
        k.poly([(c - 40, 320), (c + 40, 320), (c + 40, 780), (c - 40, 780)], (240, 200, 80), 7, yumusak=False)
        k.elips(c - 80, 290, 80, 50, (240, 200, 80), 8)
        k.elips(c + 80, 290, 80, 50, (240, 200, 80), 8)
    elif ad == "bilet":                             # piyango bileti: kırmızı başlık bandı, numara topları, koçan
        k.poly([(c - 280, 350), (c + 280, 350), (c + 280, 620), (c - 280, 620)], (245, 210, 110), 9, yumusak=False)
        k.poly([(c - 272, 358), (c + 112, 358), (c + 112, 418), (c - 272, 418)], (200, 60, 55), 0, yumusak=False)
        for x in (c - 230, c - 80, c + 70):           # başlık bandında yıldızlar
            k.poly([(x, 368), (x + 9, 384), (x + 27, 386), (x + 14, 398), (x + 18, 414), (x, 405), (x - 18, 414),
                    (x - 14, 398), (x - 27, 386), (x - 9, 384)], (255, 225, 120), 0)
        for j, x in enumerate(range(c - 235, c + 90, 64)):     # numara topları
            k.elips(x, 480, 26, 26, (255, 252, 240) if j % 2 else (255, 235, 200), 5)
        k.cizgi([(c - 230, 555), (c + 60, 555)], 9, (190, 120, 60))
        for y in range(365, 615, 22):                 # yırtma yeri (delikli çizgi)
            k.elips(c + 120, y, 5, 5, (190, 120, 60), 0)
        for x in range(c + 145, c + 262, 13):         # koçanda barkod
            k.cizgi([(x, 400), (x, 570)], 4 if (x // 13) % 3 else 8, (60, 50, 45))
    elif ad == "fotograf":
        r = math.radians(-6)
        def don(pts, cx=c, cy=450):
            return [(cx + x * math.cos(r) - y * math.sin(r), cy + x * math.sin(r) + y * math.cos(r)) for x, y in pts]
        k.poly(don([(-250, -230), (250, -230), (250, 250), (-250, 250)]), (245, 240, 228), 9, yumusak=False)
        k.poly(don([(-210, -190), (210, -190), (210, 150), (-210, 150)]), (150, 185, 205), 5, yumusak=False)
        k.poly(don([(-210, 150), (-90, 20), (20, 110), (110, 40), (210, 150)]), (110, 140, 95), 5)
        for dx in (-70, 70):                         # fotoğraftaki iki küçük kişi
            k.elips(*don([(dx, -60)])[0], 38, 40, (225, 180, 140), 5)
            k.poly(don([(dx - 55, 110), (dx - 40, -10), (dx + 40, -10), (dx + 55, 110)]),
                   (170, 70, 70) if dx < 0 else (70, 100, 160), 5)
    elif ad == "cicek":
        for x0, y0, renk in ((c - 120, 330, (210, 60, 80)), (c + 110, 310, (235, 160, 60)), (c - 10, 230, (220, 90, 140)),
                             (c + 170, 450, (210, 60, 80)), (c - 180, 470, (235, 200, 70))):
            k.cizgi([(x0, y0), (c + 10, 700)], 10, (70, 120, 60))
            for i in range(6):
                a = math.radians(i * 60)
                k.elips(x0 + 48 * math.cos(a), y0 + 48 * math.sin(a), 42, 42, renk, 6)
            k.elips(x0, y0, 30, 30, (245, 210, 90), 5)
        k.poly([(c - 110, 560), (c + 130, 560), (c + 60, 760), (c - 40, 760)], (235, 225, 200), 8)
    elif ad == "pasta":
        k.poly([(c - 300, 520), (c + 300, 520), (c + 300, 780), (c - 300, 780)], (240, 195, 210), 10, yumusak=False)
        k.poly([(c - 300, 520), (c + 300, 520), (c + 300, 580), (c + 200, 610), (c + 100, 575), (c, 615),
                (c - 100, 575), (c - 200, 610), (c - 300, 580)], (250, 245, 240), 8)
        k.poly([(c - 360, 780), (c + 360, 780), (c + 360, 820), (c - 360, 820)], (220, 220, 225), 8, yumusak=False)
        for x in (c - 150, c, c + 150):
            k.poly([(x - 16, 380), (x + 16, 380), (x + 16, 520), (x - 16, 520)], (130, 190, 230), 6, yumusak=False)
            k.elips(x, 350, 20, 32, (250, 190, 60), 5)
        for x in (c - 220, c - 70, c + 80, c + 230):
            k.elips(x, 690, 22, 22, (200, 50, 70), 5)
    elif ad == "ilac":
        k.poly([(c - 130, 330), (c + 130, 330), (c + 130, 700), (c - 130, 700)], (215, 140, 60), 10, yumusak=False)
        k.poly([(c - 150, 250), (c + 150, 250), (c + 150, 340), (c - 150, 340)], (245, 245, 245), 9, yumusak=False)
        k.poly([(c - 110, 420), (c + 110, 420), (c + 110, 590), (c - 110, 590)], (250, 248, 235), 5, yumusak=False)
        k.cizgi([(c - 60, 505), (c + 60, 505)], 18, (200, 50, 50))
        k.cizgi([(c, 445), (c, 565)], 18, (200, 50, 50))
    elif ad == "sozlesme":                          # sözleşme: üstte başlık, satırlar, altta imza çizgisi ve mühür
        k.poly([(c - 230, 200), (c + 230, 200), (c + 230, 800), (c - 230, 800)], (250, 248, 240), 9, yumusak=False)
        k.cizgi([(c - 120, 260), (c + 120, 260)], 14, (60, 60, 70))
        for y in range(330, 640, 42):
            k.cizgi([(c - 180, y), (c + (180 if y % 84 else 120), y)], 6, (150, 150, 160))
        k.cizgi([(c - 180, 720), (c - 20, 720)], 5, (60, 60, 70))
        k.cizgi([(c - 170, 705), (c - 130, 680), (c - 95, 712), (c - 60, 684), (c - 30, 706)], 6, (40, 60, 150))
        k.elips(c + 130, 710, 50, 50, (200, 60, 55), 6)
        k.elips(c + 130, 710, 28, 28, (230, 110, 100), 0)
    elif ad == "gunluk":                            # kilitli günlük defter, kurdele ayraç
        k.poly([(c - 230, 240), (c + 210, 240), (c + 210, 780), (c - 230, 780)], (150, 60, 90), 10, yumusak=False)
        k.poly([(c - 230, 240), (c - 180, 240), (c - 180, 780), (c - 230, 780)], (110, 40, 65), 6, yumusak=False)
        k.poly([(c + 190, 470), (c + 250, 470), (c + 250, 550), (c + 190, 550)], (220, 180, 70), 6, yumusak=False)
        k.elips(c + 222, 510, 10, 10, (60, 50, 40), 0)
        for dx in (-25, 65):                              # kapakta kalp
            k.elips(c + dx, 450, 50, 50, (235, 200, 215), 0)
        k.poly([(c - 73, 470), (c + 113, 470), (c + 20, 575)], (235, 200, 215), 0)
        k.poly([(c + 120, 780), (c + 150, 780), (c + 150, 870), (c + 135, 850), (c + 120, 870)], (220, 60, 70), 5)
    elif ad == "koli":                              # kargo kolisi: bantlı kapak, ok işaretleri
        k.poly([(c - 290, 380), (c + 290, 380), (c + 290, 800), (c - 290, 800)], (200, 150, 95), 10, yumusak=False)
        k.poly([(c - 290, 300), (c + 290, 300), (c + 290, 380), (c - 290, 380)], (215, 165, 110), 9, yumusak=False)
        k.poly([(c - 45, 300), (c + 45, 300), (c + 45, 800), (c - 45, 800)], (225, 205, 160), 4, yumusak=False)
        for x in (c - 210, c - 150):                   # "bu taraf yukarı" okları
            k.cizgi([(x, 620), (x, 520)], 9, (90, 60, 40))
            k.cizgi([(x - 22, 548), (x, 520), (x + 22, 548)], 9, (90, 60, 40))
        k.poly([(c + 110, 600), (c + 250, 600), (c + 250, 700), (c + 110, 700)], (250, 250, 245), 5, yumusak=False)
        for y in (625, 650, 675):
            k.cizgi([(c + 130, y), (c + 230, y)], 5, (120, 120, 130))
    elif ad == "kitap":                             # açık eski kitap, sayfalar arasında kurdele
        k.poly([(c - 330, 330), (c, 380), (c + 330, 330), (c + 330, 760), (c, 810), (c - 330, 760)],
               (120, 60, 45), 10, yumusak=False)                    # kapak
        k.poly([(c - 300, 320), (c - 5, 365), (c - 5, 780), (c - 300, 740)], (250, 244, 225), 7, yumusak=False)
        k.poly([(c + 5, 365), (c + 300, 320), (c + 300, 740), (c + 5, 780)], (250, 244, 225), 7, yumusak=False)
        for i in range(8):                                # satırlar
            y = 420 + i * 40
            k.cizgi([(c - 260, y), (c - 40, y + 30)], 5, (150, 145, 150))
            if i != 3:
                k.cizgi([(c + 40, y + 30), (c + 260, y)], 5, (150, 145, 150))
        k.poly([(c + 120, 520), (c + 240, 505), (c + 240, 595), (c + 120, 610)], (175, 140, 100), 4, yumusak=False)
        k.poly([(c - 15, 360), (c + 15, 360), (c + 15, 880), (c, 860), (c - 15, 880)], (200, 50, 55), 5)
    elif ad == "bebek":                             # kundaktaki bebek
        k.elips(c, 560, 250, 300, (180, 210, 240), 10)
        k.elips(c, 430, 120, 115, (235, 195, 165), 8)
        k.elips(c, 330, 135, 70, (180, 210, 240), 0)                 # başlık
        for dx in (-40, 40):                              # kapalı uykulu gözler
            k.cizgi([(c + dx - 20, 425), (c + dx, 438), (c + dx + 20, 425)], 6, (70, 45, 35))
        k.elips(c, 480, 14, 9, (220, 120, 120), 0)
        for dx in (-70, 70):
            k.elips(c + dx, 465, 20, 12, (245, 160, 150), 0)
        k.cizgi([(c - 200, 600), (c, 680), (c + 200, 600)], 8, (150, 180, 215))
    elif ad == "valiz":
        k.poly([(c - 300, 340), (c + 300, 340), (c + 300, 820), (c - 300, 820)], (60, 90, 130), 11, yumusak=False)
        k.poly([(c - 100, 250), (c + 100, 250), (c + 100, 345), (c + 60, 345), (c + 60, 290), (c - 60, 290),
                (c - 60, 345), (c - 100, 345)], (50, 45, 45), 8, yumusak=False)
        for x in (c - 150, c + 150):
            k.poly([(x - 25, 340), (x + 25, 340), (x + 25, 820), (x - 25, 820)], (150, 105, 60), 6, yumusak=False)
        k.elips(c - 200, 850, 34, 34, (40, 40, 40), 6)
        k.elips(c + 200, 850, 34, 34, (40, 40, 40), 6)
    elif ad == "kolye":                            # avuçtan sarkan zincir yerine masada duran kolye
        zincir = ([(c - 60, 510), (c - 200, 440)]
                  + [(c + 240 * math.cos(math.radians(a)), 380 + 190 * math.sin(math.radians(a))) for a in range(-170, -9, 10)]
                  + [(c + 200, 440), (c + 60, 510)])
        k.cizgi(zincir, 22)
        k.cizgi(zincir, 10, (230, 190, 75))
        k.elips(c, 640, 120, 140, (225, 185, 70), 12)
        k.elips(c, 640, 75, 92, (190, 60, 70), 7)
        k.elips(c - 25, 600, 18, 26, (240, 150, 160), 0)
    elif ad == "semsiye":
        k.cizgi([(c, 300), (c, 690)], 16, (70, 55, 45))
        k.poly([(c - 380, 330), (c - 300, 180), (c - 150, 90), (c, 60), (c + 150, 90), (c + 300, 180), (c + 380, 330),
                (c + 250, 300), (c + 125, 330), (c, 300), (c - 125, 330), (c - 250, 300)], (180, 45, 60), 11)
        for x in (c - 125, c + 125):
            k.cizgi([(c, 70), (x, 325)], 6, (130, 30, 45))
    elif ad == "balon":
        for x0, y0, renk in ((c - 150, 260, (215, 60, 70)), (c + 140, 230, (70, 130, 210)), (c, 140, (240, 195, 60))):
            k.cizgi([(x0, y0 + 120), (c, 690)], 4, (90, 80, 70))
            k.elips(x0, y0, 120, 145, renk, 10)
            k.elips(x0 - 40, y0 - 55, 22, 32, (255, 255, 255), 0)
    elif ad == "kalem":                            # yumruğun içinden geçen kalem
        a, b = (c - 110, 800), (c + 230, 330)
        k.cizgi([a, b], 60)
        k.cizgi([a, b], 44, (40, 50, 110))
        k.poly([(b[0] - 26, b[1] - 18), (b[0] + 22, b[1] + 16), (b[0] + 75, b[1] - 85)], (225, 185, 70), 8, yumusak=False)
    if elde:
        _el(k, c, 690, ten, acik=False, buyuk=1.6)
    return k.bitir()


@lru_cache(maxsize=4)
def _esya_arka(yer: str, tohum: int):
    """Eşya ara planının flu arka planı (bir kez bulanıklaştırılır)."""
    import cv2
    return cv2.GaussianBlur(np.ascontiguousarray(_buyuk_arka(yer, tohum)[:1920, :1080]), (0, 0), 6)


def esya_karesi(yer: str, ad: str, tt: float, ilerleme: float, tohum: int = 0, ten=(222, 168, 125)):
    """Ara plan: arka plan daha flu, ortada eşya büyük; yavaşça yaklaşır (tek dönüşüm + tamsayı karıştırma)."""
    import cv2
    W, H = 1080, 1920
    bg = _esya_arka(yer, tohum).copy()
    kar = np.asarray(esya_ciz(ad, tuple(ten)))
    olc = 1.45 + 0.15 * ilerleme
    r = math.sin(tt * 1.5) * 2.0
    m = cv2.getRotationMatrix2D((kar.shape[1] / 2, kar.shape[0] / 2), r, olc)
    m[0, 2] += W / 2 - kar.shape[1] / 2
    m[1, 2] += H * 0.42 + math.sin(tt * 2) * 8 - kar.shape[0] / 2
    a = cv2.warpAffine(kar, m, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    ys = np.nonzero(a[..., 3].max(1))[0]                      # eşyanın kapladığı satırlar
    y0, y1 = (int(ys.min()), int(ys.max()) + 1) if len(ys) else (0, 0)
    p = a[y0:y1]
    al = p[..., 3:4].astype(np.uint16)
    al += al > 127
    bg[y0:y1] = ((bg[y0:y1].astype(np.uint16) * (256 - al) + p[..., 2::-1].astype(np.uint16) * al) >> 8).astype(np.uint8)
    return bg


# ---------------------------------------------------------------- tam bölüm videosu
_SON: dict = {}


def son_isle(img):
    """Eski film havası + alt gölge tek adımda (sıcak renk, köşe kararması), hızlı tamsayı çarpımı."""
    from . import cizgi
    from . import hikaye as hk
    h, w = img.shape[:2]
    m = _SON.get((h, w))
    if m is None:
        cizgi.eskit(np.zeros((h, w, 3), np.uint8))
        carp = np.broadcast_to(cizgi.eskit._m * hk._alt_golge()[:h], (h, w, 3))
        m = _SON[(h, w)] = np.clip(carp * 256, 0, 256).astype(np.uint16)       # en çok 256: taşma olmasın
    import cv2
    r = img.astype(np.uint16)
    cv2.multiply(r, m, dst=r)                                       # m <= 256: taşma olmaz; cv2 ~3 kat hızlı
    return cv2.convertScaleAbs(r, alpha=1 / 256)

def _cekimler(b: dict, sahne_bas: list[float], kar_ids: set) -> list[dict]:
    """Her sahneyi 1.4 sn'den kısa olmayan çekimlere böl, geniş/yakın sırayla (örnek videodaki hızlı kesmeler)."""
    out = []
    kullanilan: set = set()                # her eşya bölümde bir kez, en çok 2 ara plan (sık gelince sıkıyor)
    for i, s in enumerate(b["sahneler"]):
        s0, s1 = sahne_bas[i], sahne_bas[i + 1]
        kisiler = [x for x in s.get("kisiler") or [] if x.get("id") in kar_ids]
        parca = max(1, min(3, int((s1 - s0) / 1.4)))
        yakin0 = s.get("kamera") in ("yakin", "cok_yakin")
        nes = NESNE_ESYA.get(str(s.get("nesne") or "")) or HAREKET_ESYA.get(str(s.get("hareket") or ""))
        esya = (nes or esya_bul(f'{s.get("metin", "")} {s.get("metin_en", "")}')) if parca >= 2 else None
        if esya in kullanilan or len(kullanilan) >= 2 or s.get("kanca_mi"):
            esya = None
        if esya:
            kullanilan.add(esya)
        yeni_yer = i > 0 and str(s.get("yer", "")) != str(b["sahneler"][i - 1].get("yer", "")) \
            and not s.get("kanca_mi")
        for j in range(parca):
            yk = (("cok" if s.get("kamera") == "cok_yakin" else True) if yakin0 else False) \
                if j % 2 == 0 else (False if yakin0 else True)
            out.append({"bas": s0 + (s1 - s0) * j / parca, "son": s0 + (s1 - s0) * (j + 1) / parca, "sahne": i,
                        "yakin": yk, "kisiler": kisiler, "esya": esya if (esya and j == 1) else None,
                        # yeni mekâna geçişte ilk çekim uzaktan: izleyici nerede olduğunu görsün
                        "uzak": bool(yeni_yer and j == 0 and not yk and parca >= 2)})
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
        konusma = _kayan_ort(np.abs(ana) > 0.02, SR // 5)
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
            for g in hk._satirlara_bol(kel, 3):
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
        ilk = next(iter(trf))
        try:
            for f in range(nk):
                tt = f / FPS
                kart = tt >= kart_bas
                c = cek[-1] if kart else next((c for c in cek if c["bas"] <= tt < c["son"]), cek[-1])
                s = b["sahneler"][c["sahne"]]
                kim = s.get("konusan") if s.get("replik") else None
                poz = HAREKET_POZ.get(str(s.get("hareket") or "")) or sahne_pozu(s)
                hedef = kim or (c["kisiler"][0]["id"] if c["kisiler"] else None)
                kis = [{"tr": dict(trf[x["id"]], yarali=True) if x.get("yarali") else trf[x["id"]],
                        "ifade": x.get("ifade", "normal"), "x": x.get("x", 0), "yatakta": x.get("yatakta"),
                        "poz": poz if x["id"] == hedef else None} for x in c["kisiler"]]
                if not kis:
                    kis = [{"tr": trf[kim if kim in trf else ilk], "ifade": "normal", "x": 0, "poz": poz}]
                hava = str(s.get("hava") or "")
                yer_ = str(s.get("yer", "")) + ("|gece" if hava in ("gece", "yildizli", "atesbocegi") or gece_mi(s) else "") + ("|fisek" if fisek_mi(s) else "") + \
                    (f"|{hava}" if hava in ("yagmur", "kar", "sis", "gun_batimi", "gokkusagi", "ruzgarli", "sicak", "yildizli", "atesbocegi", "dolu", "aurora") else "") + ("|yagmur|firtina" if hava == "firtina" else "") + \
            ("|tv" if isinstance(s.get("haber"), dict) else "")
                if c.get("esya") and not kart:
                    img = esya_karesi(yer_, c["esya"], tt, (tt - c["bas"]) / max(0.3, c["son"] - c["bas"]),
                                      c["sahne"] + tohum0 % 7, kis[0]["tr"]["ten"])
                else:
                    img = kare(yer_, kis, tt, c["yakin"], kim, int(agizlar[f]) if not kart else 0,
                           c["sahne"] + tohum0 % 7)
                dt = tt - c["bas"]
                if dt < 0.1 and c is not cek[0] and not kart:      # kesmede kısa vuruş
                    m = cv2.getRotationMatrix2D((W / 2, H / 2), 0, 1 + 0.04 * (1 - dt / 0.1))
                    img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                img = son_isle(img)
                if not kart:
                    g = next((g for g in gruplar if g[0] - 0.05 <= tt <= g[1] + 0.3), None)
                    if g:
                        yazi(img, g[2])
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


_ESKI_YER = [("cafeteria", "restoran"), ("kitchen", "mutfak"), ("classroom", "okul"), ("school", "okul"),
             ("hospital", "hastane"), ("office", "ofis"), ("bank", "banka"), ("street", "sokak"), ("park", "park"),
             ("bedroom", "yatak_odasi"), ("living room", "ev"), ("apartment", "ev"), ("house", "ev"), ("home", "ev"),
             ("cafe", "kafe"), ("restaurant", "restoran"), ("market", "market"), ("airport", "havaalani"),
             ("court", "mahkeme"), ("wedding", "dugun"), ("beach", "plaj"), ("village", "koy"), ("bus", "otobus"),
             ("prison", "cezaevi"), ("police", "karakol"), ("mansion", "malikane"), ("hotel", "otel"),
             ("rooftop", "cati"), ("forest", "orman"), ("station", "istasyon"), ("gate", "sokak")]
_ESKI_IFADE = [("crying", "aglama"), ("tears", "aglama"), ("angry", "kizgin"), ("furious", "kizgin"),
               ("shocked", "saskin"), ("surprised", "saskin"), ("stunned", "saskin"), ("laughing", "kahkaha"),
               ("smiling", "mutlu"), ("happy", "mutlu"), ("smirk", "sinsi"), ("scared", "korku"), ("afraid", "korku"),
               ("sad", "uzgun"), ("tired", "uzgun"), ("thinking", "dusunceli"), ("serious", "ciddi"),
               ("sleeping", "uyku"), ("embarrass", "utangac")]


def eski_sahne(s: dict, kar_ids: list) -> dict:
    """Eski (Blender dönemi) sahnede sadece "gorsel" yazısı var: mekân, kişiler ve yüz ifadesi yazıdan çıkarılır.
    Yeni biçimdeki sahne olduğu gibi döner."""
    if s.get("kisiler") or not s.get("gorsel"):
        return s
    g = " " + str(s["gorsel"]).lower() + " "
    s = dict(s)
    if not s.get("yer"):
        s["yer"] = next((y for kel, y in _ESKI_YER if kel in g), "ev")
    if not s.get("hava") and any(w in g for w in (" night", " dark ", " dawn", "moonlight")):
        s["hava"] = "gece"
    if not s.get("hava") and " rain" in g:
        s["hava"] = "yagmur"
    ifade = next((i for kel, i in _ESKI_IFADE if kel in g), "normal")
    ad_g = str(s["gorsel"])
    bulunan = sorted(((ad_g.find(a), a) for a in kar_ids if a and ad_g.find(a) >= 0))[:3]
    n = len(bulunan)
    s["kisiler"] = [{"id": a, "ifade": ifade if j == 0 else "normal", "x": (0 if n == 1 else -1 + 2 * j / (n - 1))}
                    for j, (_i, a) in enumerate(bulunan)]
    return s


def sahne_pozu(s: dict) -> str | None:
    """Hareketi olmayan sahnede de olaya uyan duruş: mesaj gelince telefona bakar, arama gelince telefon kulakta."""
    if isinstance(s.get("mesaj"), dict):
        return "mesaj"
    if isinstance(s.get("arama"), dict):
        return "telefon"
    if isinstance(s.get("not"), dict):
        return "mektup"
    if isinstance(s.get("foto"), dict):
        return "foto"
    if s.get("ic_ses") and not s.get("replik"):
        return "cene"                                  # içinden geçirirken eli çenesinde düşünür
    return None


class Kareler:
    """hikaye_kafa.bolum_video için kare kaynağı (Blender'ın yerine): al(f) -> BGR kare. Ses, yazılar, kart orada."""
    sinema = True

    def __init__(self, h: dict, b: dict, parcalar: list, sahne_bas: list, kart_bas: float, sure: float, kopru, fps: int):
        from . import hikaye as hk
        b = {**b, "sahneler": [eski_sahne(s_, list((h.get("karakterler") or {}).keys())) for s_ in b["sahneler"]]}
        self.h, self.b, self.fps, self.kart_bas = h, b, fps, kart_bas
        self.sahne_bas = list(sahne_bas)
        self.efektler: dict = {}          # hikaye_kafa'daki ses efekti seçimiyle aynı (yazı sesle birlikte çıksın)
        duyuldu: set = set()
        for i, s_ in enumerate(b["sahneler"]):
            ef = s_.get("efekt") or {"kosma": "adim", "kutlama": "alkis", "alkis": "alkis", "dans": "dans"}.get(
                s_.get("hareket"))
            if not ef and s_.get("hayvan") in ("kopek", "kedi", "kus", "marti", "tavuk", "kuzu", "ordek", "inek", "at", "esek", "baykus", "kurbaga", "tavsan", "sincap") and s_["hayvan"] not in duyuldu:
                ef = {"kopek": "havlama", "kedi": "miyav", "kus": "cik", "marti": "marti", "tavuk": "gidak", "kuzu": "mee", "ordek": "vak", "inek": "moo", "at": "kisneme", "esek": "anirma", "baykus": "huhu", "kurbaga": "vrak", "tavsan": "tup", "sincap": "cik"}[s_["hayvan"]]
            if s_.get("hayvan"):
                duyuldu.add(s_["hayvan"])
            if ef:
                self.efektler[i] = str(ef)
        self.trf = {ad: tarif(ad, k) for ad, k in (h.get("karakterler") or {}).items()}
        self.ilk = next(iter(self.trf), None)
        sr = hk.SR
        n = int(sure * sr) + sr
        konusan = np.zeros(n, np.float32)
        for i, p in enumerate(parcalar):
            bas, x = p[0], p[1]
            if i < len(b["sahneler"]) and b["sahneler"][i].get("konusan"):
                x = x[: int((kopru[0] - 0.2 - bas) * sr)] if (i == 0 and kopru) else x
                s0 = int(bas * sr)
                konusan[s0:s0 + len(x)] += x[: max(0, n - s0)]
        adim = sr // fps
        nk = int(sure * fps) + 2
        guc = np.array([float(np.sqrt(np.mean(konusan[i * adim:(i + 1) * adim] ** 2) + 1e-12)) for i in range(nk)])
        tepe = float(np.percentile(guc[guc > 1e-4], 90)) if (guc > 1e-4).any() else 1.0
        self.agiz = np.where(guc > tepe * 0.55, 2, np.where(guc > tepe * 0.18, 1, 0))
        self.cek = _cekimler(b, list(sahne_bas), set(self.trf))
        self.tohum = sum(map(ord, str(h.get("id", "")))) % 7
        self.esya_plani = False

    def al(self, f: int):
        import cv2
        W, H = 1080, 1920
        tt = f / self.fps
        kart = tt >= self.kart_bas
        cek = self.cek
        if kart:      # A/B kartının arkası: son sahnenin karakterli çekimi (eşya ara planı değil)
            c = next((c for c in reversed(cek) if not c.get("esya")), cek[-1])
        else:
            c = next((c for c in cek if c["bas"] <= tt < c["son"]), cek[-1])
        self.esya_plani = bool(c.get("esya")) and not kart    # üst yazılar eşyanın üstüne binmesin diye
        s = self.b["sahneler"][c["sahne"]]
        kim = s.get("konusan") if s.get("konusan") in self.trf else None
        poz = HAREKET_POZ.get(str(s.get("hareket") or "")) or sahne_pozu(s)
        hedef = kim or (c["kisiler"][0]["id"] if c["kisiler"] else None)
        kis = [{"tr": dict(self.trf[x["id"]], yarali=True) if x.get("yarali") else self.trf[x["id"]],
                "ifade": x.get("ifade", "normal"), "x": x.get("x", 0), "yatakta": x.get("yatakta"),
                "poz": poz if x["id"] == hedef else None} for x in c["kisiler"]]
        if not kis and self.ilk:
            kis = [{"tr": self.trf[kim or self.ilk], "ifade": "normal", "x": 0, "poz": poz}]
        hava = str(s.get("hava") or "")
        yer = str(s.get("yer", "")) + ("|gece" if hava in ("gece", "yildizli", "atesbocegi") or gece_mi(s) else "") + ("|fisek" if fisek_mi(s) else "") + \
            (f"|{hava}" if hava in ("yagmur", "kar", "sis", "gun_batimi", "gokkusagi", "ruzgarli", "sicak", "yildizli", "atesbocegi", "dolu", "aurora") else "") + ("|yagmur|firtina" if hava == "firtina" else "") + \
            ("|tv" if isinstance(s.get("haber"), dict) else "")
        ag = int(self.agiz[min(f, len(self.agiz) - 1)]) if not kart else 0
        if c.get("esya") and not kart:
            img = esya_karesi(yer, c["esya"], tt, (tt - c["bas"]) / max(0.3, c["son"] - c["bas"]),
                              c["sahne"] + self.tohum, kis[0]["tr"]["ten"] if kis else (222, 168, 125))
        elif s.get("hareket") == "telefon_konusma" and len(kis) >= 2 and not kart:
            img = telefon_bolunmus(yer, kis[:2], tt, kim, ag, c["sahne"] + self.tohum)
        else:
            img = kare(yer, kis, tt, c["yakin"], kim, ag, c["sahne"] + self.tohum,
                       str(s.get("hayvan") or "") or None, self.tohum, str(s.get("hareket") or "") or None,
                       (tt - c["bas"]) / max(0.3, c["son"] - c["bas"]), hedef,
                       tt - self.sahne_bas[c["sahne"]] if c["sahne"] < len(self.sahne_bas) else None,
                       self.efektler.get(c["sahne"]), bool(c.get("uzak")))
        dt = tt - c["bas"]
        olc = 1.0
        if dt < 0.1 and c is not cek[0] and not kart:      # kesmede kısa vuruş
            olc = 1 + 0.04 * (1 - dt / 0.1)
        elif c["yakin"] and not kart and not c.get("esya"):  # yakın planda kamera yavaşça yüze yaklaşır
            olc = 1 + 0.07 * min(1.0, dt / max(0.5, c["son"] - c["bas"]))
        if olc > 1.001:
            m = cv2.getRotationMatrix2D((W / 2, H * 0.4), 0, olc)
            img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return son_isle(img)
