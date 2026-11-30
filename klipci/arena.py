"""ARENA DÖVÜŞLERİ: kare arenada sekerek dövüşen karakterler. Üç seri (üç ayrı hesap):
  top     — sade renkli toplar, her birinin bir silahı/yeteneği ("weapon balls" tarzı)
  ozel    — efsane / özel karakterler, güç evreleri (POWER UP!), zaman durdurma, ölüm sayacı...
  gunluk  — günlük hayattan karakterler (golfçü, kovboy, asker...), kendi aletleriyle; 3'e 3 takım dövüşü

Her karakter "yapı taşlarından" oluşur (arena_kadro.py). Kazananı FİZİK belirler; karakterlerin dayanıklılığı
otomatik denge testiyle ayarlanır (arena_denge.json). Tamamen kendi çizimimiz, telifli karakter yok.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .kayit import _PENCERESIZ, arac
from .merge import FPS, H, W, _tts

log = logging.getLogger("arena")

AX0, AY0, AS = 90, 600, 900            # arena: sol üst köşe + kenar
R0 = 60
HIZ = 520.0
HASAR_KAT = 0.62                        # dövüşler 30-50 sn sürsün
DENGE_YOL = Path(__file__).with_name("arena_denge.json")
_ASCII = str.maketrans("İIıŞşĞğÜüÖöÇç", "IIiSsGgUuOoCc")


def kadro(seri: str | None = None) -> dict[str, dict]:
    from .arena_kadro import tum_kadro
    try:
        denge = json.loads(DENGE_YOL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        denge = {}
    out = {}
    for k in tum_kadro():
        if seri and k["seri"] != seri:
            continue
        k = dict(k)
        k["dayan"] = float(denge.get(k["id"], 1.0))
        out[k["id"]] = k
    return out


# ================================================================ simülasyon
class Dovus:
    def __init__(self, a: dict, b: dict, rnd: random.Random, can_a=None, can_b=None, kayit=True, ani_t=44.0):
        self.rnd, self.kayit, self.ani_t = rnd, kayit, ani_t
        self.gorsel = random.Random(7)   # sadece görsel rastgelelik: kayıtlı/kayıtsız simülasyon AYNI sonucu versin
        self.f = [self._yeni(a, 0.27, 0.3, can_a), self._yeni(b, 0.73, 0.7, can_b)]
        self.mermi, self.alan, self.isin, self.minyon = [], [], [], []
        self.diken, self.engel, self.tren = [], [], []
        self.ray = [[], []]
        self.yazi, self.olay = [], []
        self.t = 0.0
        self.kazanan = None
        self.bitis = None
        self.ani = False
        self.zaman_dur = 0.0       # zaman durdurma aktif (görsel)

    def _yeni(self, k, fx, fy, can) -> dict:
        a = self.rnd.uniform(0, 2 * math.pi)
        d = {"k": k, "p": np.array([AX0 + AS * fx, AY0 + AS * fy]), "v": np.array([math.cos(a), math.sin(a)]),
             "hiz": HIZ * k.get("hiz", 1.0), "r": R0 * k.get("boy", 1.0), "can": float(k.get("can", 100)) if can is None else float(can),
             "maxcan": float(k.get("can", 100)),
             "sars": 0.0, "ulti": 0.0, "ulti_oldu": False, "zehir": 0, "yavas": 0.0, "donuk": 0.0, "kucuk": 0.0,
             "verilen": 0.0, "evre": 0, "evre_t": -9.0, "saldiri": [dict(s) for s in k.get("saldiri", [])],
             "durum": [], "vur": 0.0, "kacis": 0.0, "kopyaladi": False, "goz": 0.0, "guc": 1.0, "ors_t": -9.0, "atis_t": -9.0}
        for s in d["saldiri"]:
            d["durum"].append({"bek": s.get("ilk", self.rnd.uniform(0.4, 1.2)), "aci": self.rnd.uniform(0, 6.28),
                               "uzun": float(s.get("uzun", 0)), "sayi": float(s.get("sayi", 1)),
                               "sarjor": s.get("sarjor", 0), "sayac": None, "hedef": None, "vur": 0.0})
        return d

    # ---------------------------------------------------- hasar / evre
    def carpan(self, d) -> float:
        ev = d["k"].get("evreler") or []
        m = ev[d["evre"]].get("carpan", 1.0) if ev else 1.0
        if d["ulti"] > 0:
            m *= 1.6
        m *= d.get("guc", 1.0)
        pas = d["k"].get("pasif", {})
        if pas.get("ofke") and d["can"] < 0.35 * d["maxcan"]:
            m *= 1 + pas["ofke"]
        return m

    def hasar(self, i, miktar, tur, kaynak=None) -> float:
        if self.kazanan is not None or miktar <= 0:
            return 0.0
        d = self.f[i]
        s = self.f[kaynak] if kaynak is not None else None
        m = miktar * HASAR_KAT * (2 if self.ani else 1)
        if s is not None:
            m *= self.carpan(s)
            if self.rnd.random() < s["k"].get("pasif", {}).get("kritik", 0):
                m *= 2
                tur += "!"
        pas = d["k"].get("pasif", {})
        m = m * (1 - pas.get("zirh", 0)) / max(0.3, d["k"].get("dayan", 1.0))
        m = round(m, 1)
        if m <= 0:
            return 0.0
        d["can"] = max(0.0, d["can"] - m)
        d["sars"] = 0.2
        if self.kayit:
            self.yazi.append([d["p"][0] + self.gorsel.uniform(-35, 35), d["p"][1] - d["r"] - 14, f"-{m:g}", self.t,
                              tur.endswith("!")])
        self.olay.append((self.t, tur.rstrip("!"), m, i))
        if s is not None:
            s["verilen"] += m
            sp = s["k"].get("pasif", {})
            if sp.get("vampir"):
                s["can"] = min(s["maxcan"], s["can"] + m * sp["vampir"])
            ev = s["k"].get("evreler") or []
            while s["evre"] + 1 < len(ev) and s["verilen"] >= ev[s["evre"] + 1]["esik"]:
                s["evre"] += 1
                s["evre_t"] = self.t
                self.olay.append((self.t, "evre", s["evre"], kaynak))
        if pas.get("diken") and s is not None and not tur.startswith("diken"):
            self.hasar(kaynak, round(m * pas["diken"], 1), "diken", i)
        if pas.get("kacis") and d["kacis"] <= 0 and d["can"] > 0:
            d["kacis"] = 3.0
            d["p"] = self._rastgele_nokta(90)
            self.olay.append((self.t, "isinlan", 0, i))
        if not d["ulti_oldu"] and 0 < d["can"] < 0.3 * d["maxcan"]:
            d["ulti_oldu"], d["ulti"] = True, 4.0
            self.olay.append((self.t, "ulti", 0, i))
        if d["can"] <= 0 and self.kazanan is None:
            self.kazanan, self.bitis = 1 - i, self.t
            self.olay.append((self.t, "ko", 0, 1 - i))
        return m

    # ---------------------------------------------------- yardımcılar
    def _yon(self, a, b):
        v = b - a
        return v / max(1e-6, float(np.linalg.norm(v)))

    @staticmethod
    def _seg(a, b, c, r) -> bool:
        ab = b - a
        t = float(np.clip(np.dot(c - a, ab) / max(1e-6, float(np.dot(ab, ab))), 0, 1))
        return float(np.linalg.norm(a + ab * t - c)) <= r

    def _rastgele_nokta(self, pay=40):
        return np.array([self.rnd.uniform(AX0 + pay, AX0 + AS - pay), self.rnd.uniform(AY0 + pay, AY0 + AS - pay)])

    def _kirp(self, p, pay=25):
        return np.clip(p, (AX0 + pay, AY0 + pay), (AX0 + AS - pay, AY0 + AS - pay))

    # ---------------------------------------------------- adım
    def adim(self, dt: float) -> None:
        self.t += dt
        if not self.ani and self.t >= self.ani_t:
            self.ani = True
            self.olay.append((self.t, "ani", 0, -1))
        self.zaman_dur = max(0.0, self.zaman_dur - dt)
        if self.kazanan is not None:
            return
        f = self.f
        for i, d in enumerate(f):
            o = f[1 - i]
            for k in ("sars", "ulti", "yavas", "donuk", "kucuk", "vur", "kacis"):
                d[k] = max(0.0, d[k] - dt)
            d["goz"] += dt
            pas = d["k"].get("pasif", {})
            if pas.get("yenilen"):
                d["can"] = min(d["maxcan"], d["can"] + pas["yenilen"] * dt)
            if d["zehir"]:
                d.setdefault("zehir_t", 0.0)
                d["zehir_t"] -= dt
                if d["zehir_t"] <= 0:
                    d["zehir_t"] = 1.0
                    self.hasar(i, 0.8 * d["zehir"], "zehir", 1 - i)
            if d["donuk"] > 0:     # zaman durdu / dondu: hareket ve saldırı yok
                continue
            kov = d["k"].get("kovala", 0.0)
            if kov:
                hd = o["p"] - d["p"]
                ha, va = math.atan2(hd[1], hd[0]), math.atan2(d["v"][1], d["v"][0])
                fa = (ha - va + math.pi) % (2 * math.pi) - math.pi
                va += max(-1.0, min(1.0, fa)) * kov * dt
                d["v"] = np.array([math.cos(va), math.sin(va)])
            hiz = d["hiz"] * (0.45 if d["yavas"] > 0 else 1.0) * (1.2 if d["ulti"] > 0 else 1.0)
            d["p"] = d["p"] + d["v"] * hiz * dt
            r = d["r"] * (0.6 if d["kucuk"] > 0 else 1.0)
            for k in (0, 1):
                lo, hi = (AX0 if k == 0 else AY0) + r, (AX0 if k == 0 else AY0) + AS - r
                if d["p"][k] < lo or d["p"][k] > hi:
                    d["p"][k] = min(max(d["p"][k], lo), hi)
                    d["v"][k] *= -1
                    a = math.atan2(d["v"][1], d["v"][0]) + self.rnd.uniform(-0.12, 0.12)
                    d["v"] = np.array([math.cos(a), math.sin(a)])
                    self._duvar_diken(i)
            for e in self.engel:          # inşaatçının blokları
                fark = d["p"] - e["p"]
                uz = float(np.linalg.norm(fark))
                if uz < r + e["r"]:
                    n = fark / max(uz, 1e-6)
                    d["p"] = e["p"] + n * (r + e["r"])
                    d["v"] = d["v"] - 2 * np.dot(d["v"], n) * n
        a, b = f
        fark = b["p"] - a["p"]
        uz = float(np.linalg.norm(fark))
        if uz < a["r"] + b["r"]:
            n = fark / max(uz, 1e-6)
            if a["donuk"] <= 0:
                a["v"] = a["v"] - 2 * np.dot(a["v"], n) * n
            if b["donuk"] <= 0:
                b["v"] = b["v"] - 2 * np.dot(b["v"], -n) * -n
            ic = (a["r"] + b["r"] - uz) / 2
            a["p"], b["p"] = a["p"] - n * ic, b["p"] + n * ic
            for i in (0, 1):
                self._temas(i)
        for i in (0, 1):
            d = f[i]
            if self.kazanan is not None or d["donuk"] > 0:
                continue
            for s, st in zip(d["saldiri"], d["durum"]):
                st["bek"] -= dt
                st["vur"] = max(0.0, st["vur"] - dt)
                getattr(self, "_s_" + s["t"], lambda *_: None)(i, s, st, dt)
        self._mermiler(dt)
        self._alanlar(dt)
        self._minyonlar(dt)
        self._trenler(dt)
        self.engel = [e for e in self.engel if self.t < e["son"]]
        self.isin = [x for x in self.isin if self.t - x["t"] < 0.25]
        if self.kayit:
            self.yazi = [y for y in self.yazi if self.t - y[3] < 0.9]

    def _duvar_diken(self, i):
        """Duvara çarpan rakip, oradaki dikenlere değerse hasar alır."""
        d = self.f[i]
        for dk in self.diken:
            if dk["sahip"] != i and float(np.linalg.norm(d["p"] - dk["p"])) < d["r"] + dk["boy"] + 10:
                self.hasar(i, dk["hasar"], "diken", dk["sahip"])
                return

    def _temas(self, i):
        s, o = self.f[i], self.f[1 - i]
        if s["vur"] > 0 or s["donuk"] > 0:
            return
        for sv in s["saldiri"]:
            if sv["t"] != "temas":
                continue
            s["vur"] = sv.get("bek", 0.45)
            hs = sv.get("hasar", 5) * (s["r"] / (R0 * s["k"].get("boy", 1.0)) if sv.get("buyu") else 1.0)
            self.hasar(1 - i, round(hs, 1), sv.get("ad", "temas"), i)
            if sv.get("buyu"):
                s["r"] = min(R0 * 2.4, s["r"] + sv["buyu"])
            if sv.get("hizlan"):
                s["hiz"] = min(HIZ * 2.3, s["hiz"] * (1 + sv["hizlan"]))
            if sv.get("emme"):
                s["can"] = min(s["maxcan"], s["can"] + hs * sv["emme"])
            if sv.get("zehir"):
                o["zehir"] = min(sv.get("zehir_en", 4), o["zehir"] + sv["zehir"])
            if sv.get("dondur"):
                o["donuk"] = max(o["donuk"], sv["dondur"])
            if sv.get("yavas"):
                o["yavas"] = sv["yavas"]
            if sv.get("kucult"):
                o["kucuk"] = sv["kucult"]
            if sv.get("itme"):
                o["v"] = self._yon(s["p"], o["p"])
                o["p"] = o["p"] + o["v"] * sv["itme"]
        if not s["kopyaladi"] and any(x["t"] == "kopya" for x in s["saldiri"]):
            s["kopyaladi"] = True
            yeni = [dict(x) for x in o["saldiri"] if x["t"] != "kopya"]
            s["saldiri"] = [x for x in s["saldiri"] if x["t"] == "kopya"] + yeni
            s["durum"] = s["durum"][:1] + [{"bek": 0.5, "aci": 0.0, "uzun": float(x.get("uzun", 0)),
                                             "sayi": float(x.get("sayi", 1)), "sarjor": x.get("sarjor", 0),
                                             "sayac": None, "hedef": None, "vur": 0.0} for x in yeni]
            self.olay.append((self.t, "kopya", 0, i))

    # ---------------------------------------------------- yapı taşları
    def _s_bicak(self, i, s, st, dt):
        d, o = self.f[i], self.f[1 - i]
        st["aci"] += (3.0 + st["uzun"] / 220) * s.get("donme", 1.0) * dt * (1.3 if d["ulti"] > 0 else 1.0)
        if st["vur"] > 0:
            return
        n = s.get("adet", 1)
        for j in range(n):
            a = st["aci"] + j * 2 * math.pi / n
            uc = d["p"] + np.array([math.cos(a), math.sin(a)]) * (d["r"] + st["uzun"])
            if self._seg(d["p"], uc, o["p"], o["r"] * (0.6 if o["kucuk"] > 0 else 1)):
                st["vur"] = s.get("bek", 0.45)
                if s.get("buyu"):
                    st["uzun"] = min(s.get("en_uzun", 420), st["uzun"] + s["buyu"])
                self.hasar(1 - i, s.get("hasar", 8), "bicak", i)
                if s.get("emme"):
                    d["can"] = min(d["maxcan"], d["can"] + s["hasar"] * s["emme"])
                if s.get("yavas"):
                    o["yavas"] = s["yavas"]
                o["v"] = self._yon(d["p"], o["p"])
                return

    def _s_mermi(self, i, s, st, dt):
        d, o = self.f[i], self.f[1 - i]
        if st["bek"] > 0:
            return
        if s.get("sarjor"):
            st["sarjor"] -= 1
            st["bek"] = s.get("bek", 0.3) if st["sarjor"] > 0 else s.get("dolum", 2.0)
            if st["sarjor"] <= 0:
                st["sarjor"] = s["sarjor"]
        else:
            st["bek"] = s.get("bek", 1.4)
        if s.get("hedef") == "rastgele":
            temel = self.rnd.uniform(0, 2 * math.pi)
        else:
            hd = o["p"] - d["p"]
            temel = math.atan2(hd[1], hd[0]) + self.rnd.uniform(-1, 1) * s.get("sapma", 0.0)
        n = int(st["sayi"])
        for j in range(n):
            a = temel + (j - (n - 1) / 2) * s.get("acilim", 0.16)
            self.mermi.append({"p": d["p"].copy(), "v": np.array([math.cos(a), math.sin(a)]) * s.get("hiz", 1100),
                               "r": s.get("boy", 9), "hasar": s.get("hasar", 5), "sahip": i, "sekil": s.get("sekil", "top"),
                               "etki": s.get("etki", ""), "geri": s.get("geri", False), "sekme": s.get("sekme", 0),
                               "omur": 0.0, "renk": s.get("renk", d["k"]["renk"]), "kaynak": st, "s": s})
        d["atis_t"] = self.t
        self.olay.append((self.t, "atis", n, i))

    def _s_alan(self, i, s, st, dt):
        o = self.f[1 - i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 1.7)
        for _ in range(s.get("adet", 1)):
            h = s.get("hedef", "tahmin")
            if h == "tahmin":
                p = o["p"] + o["v"] * o["hiz"] * self.rnd.uniform(0.2, 0.7)
            elif h == "rastgele":
                p = self._rastgele_nokta()
            else:
                p = o["p"] + np.array([self.rnd.uniform(-80, 80), self.rnd.uniform(-80, 80)])
            self.alan.append({"p": self._kirp(p), "r": s.get("r", 150), "gecikme": s.get("gecikme", 0.9),
                              "hasar": s.get("hasar", 10), "sahip": i, "tur": "gecikmeli",
                              "sekil": s.get("sekil", "bomba"), "etki": s.get("etki", ""), "yas": 0.0})

    def _s_mayin(self, i, s, st, dt):
        d = self.f[i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 1.2)
        if sum(1 for z in self.alan if z["tur"] == "mayin" and z["sahip"] == i) < s.get("en_fazla", 6):
            self.alan.append({"p": d["p"].copy(), "r": s.get("r", 110), "hasar": s.get("hasar", 10), "sahip": i,
                              "tur": "mayin", "kur": 0.6, "sekil": s.get("sekil", "mayin"), "yas": 0.0})

    def _s_iz(self, i, s, st, dt):
        d = self.f[i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 0.15)
        self.alan.append({"p": d["p"].copy(), "r": s.get("r", 40), "hasar": s.get("hasar", 1.5), "sahip": i,
                          "tur": "sureli", "sure": s.get("sure", 2.5), "tik": 0.0, "sekil": s.get("sekil", "ates"),
                          "etki": s.get("etki", ""), "yas": 0.0})

    def _s_isin(self, i, s, st, dt):
        d, o = self.f[i], self.f[1 - i]
        if st["bek"] <= 0 and st["hedef"] is None:
            st["bek"] = s.get("bek", 2.2)
            st["hedef"] = o["p"].copy()
            st["sarj"] = s.get("sarj", 0.5)
        if st["hedef"] is not None:
            st["sarj"] -= dt
            if st["sarj"] <= 0:
                yon = self._yon(d["p"], st["hedef"])
                uc = d["p"] + yon * 1700
                self.isin.append({"a": d["p"].copy(), "b": uc, "t": self.t, "renk": s.get("renk", d["k"]["renk"]),
                                  "kalin": s.get("kalin", 26)})
                if self._seg(d["p"], uc, o["p"], o["r"] + s.get("kalin", 26) / 2):
                    self.hasar(1 - i, s.get("hasar", 14), "isin", i)
                    if s.get("etki") == "dondur":
                        o["donuk"] = max(o["donuk"], 1.0)
                self.olay.append((self.t, "isin", 0, i))
                st["hedef"] = None

    def _s_cekim(self, i, s, st, dt):
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.0)
        self.alan.append({"p": self._rastgele_nokta(200), "r": s.get("r", 220), "hasar": s.get("hasar", 3), "sahip": i,
                          "tur": "sureli", "sure": s.get("sure", 2.5), "tik": 0.0, "sekil": "kara_delik", "etki": "cek",
                          "yas": 0.0})

    def _s_miknatis(self, i, s, st, dt):
        d, o = self.f[i], self.f[1 - i]
        o["v"] = o["v"] - self._yon(d["p"], o["p"]) * s.get("guc", 1.0) * dt * 1.5
        o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))

    def _s_kalkan(self, i, s, st, dt):
        st["aci"] += s.get("donme", 2.5) * dt

    def _s_klon(self, i, s, st, dt):
        d = self.f[i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        if sum(1 for m in self.minyon if m["sahip"] == i) < s.get("en_fazla", 3):
            a = self.rnd.uniform(0, 6.28)
            self.minyon.append({"p": d["p"].copy(), "v": np.array([math.cos(a), math.sin(a)]) * s.get("hiz", 620),
                                "r": s.get("boy", 20), "hasar": s.get("hasar", 4), "sahip": i, "bek": 0.0,
                                "can": s.get("can", 3), "sekil": s.get("sekil", "klon")})

    def _s_diken_duvar(self, i, s, st, dt):
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 2.0)
        kenar = self.rnd.randrange(4)
        u = self.rnd.uniform(60, AS - 60)
        p = [(AX0 + u, AY0), (AX0 + u, AY0 + AS), (AX0, AY0 + u), (AX0 + AS, AY0 + u)][kenar]
        self.diken.append({"p": np.array(p, float), "kenar": kenar, "boy": s.get("boy", 34), "hasar": s.get("hasar", 6),
                           "sahip": i, "renk": s.get("renk", self.f[i]["k"]["renk"])})
        self.diken = self.diken[-40:]

    def _s_ray(self, i, s, st, dt):
        d = self.f[i]
        if st["bek"] <= 0:
            st["bek"] = max(1.1, s.get("bek", 0.5))
            self.ray[i].append(d["p"].copy())
            self.ray[i] = self.ray[i][-7:]   # az ve düzgün ray: ekran karman çorman olmasın
        st.setdefault("tren", s.get("tren_bek", 5.0))
        st["tren"] -= dt
        if st["tren"] <= 0 and len(self.ray[i]) >= 4:
            st["tren"] = s.get("tren_bek", 5.0)
            self.tren.append({"yol": [p.copy() for p in self.ray[i]], "k": 0, "p": self.ray[i][0].copy(),
                              "sahip": i, "hasar": s.get("hasar", 14), "vurdu": False})
            self.olay.append((self.t, "tren", 0, i))

    def _s_ors(self, i, s, st, dt):
        """Örse vurur: her vuruşta kalıcı olarak güçlenir (CLANG! DMG +%)."""
        d = self.f[i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        d["guc"] = min(s.get("en_fazla", 3.0), d["guc"] + s.get("artis", 0.15))
        d["ors_t"] = self.t
        if self.kayit:
            self.yazi.append([float(d["p"][0]), float(d["p"][1]) - d["r"] - 30, "CLANG!", self.t, True])
        self.olay.append((self.t, "ors", 0, i))

    def _s_zaman(self, i, s, st, dt):
        o = self.f[1 - i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 7.0)
        o["donuk"] = max(o["donuk"], s.get("sure", 1.8))
        self.zaman_dur = s.get("sure", 1.8)
        self.olay.append((self.t, "zaman", 0, i))

    def _s_defter(self, i, s, st, dt):
        if st["sayac"] is None:
            st["sayac"] = self.rnd.uniform(s.get("min", 4), s.get("max", 8))
        st["sayac"] -= dt
        if st["sayac"] <= 0:
            st["sayac"] = None
            self.hasar(1 - i, s.get("hasar", 30), "defter", i)
            self.olay.append((self.t, "defter", 0, i))

    def _s_isinlan(self, i, s, st, dt):
        d, o = self.f[i], self.f[1 - i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        a = self.rnd.uniform(0, 6.28)
        d["p"] = self._kirp(o["p"] + np.array([math.cos(a), math.sin(a)]) * (d["r"] + o["r"] + 5), d["r"])
        self.hasar(1 - i, s.get("hasar", 8), "isinlan", i)
        self.olay.append((self.t, "isinlan", 0, i))

    def _s_iyiles(self, i, s, st, dt):
        d = self.f[i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.0)
        d["can"] = min(d["maxcan"], d["can"] + s.get("miktar", 8))
        if self.kayit:
            self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, f"+{s.get('miktar', 8):g}", self.t, "iyi"])

    def _s_kopya(self, i, s, st, dt):
        pass   # temasta kopyalar

    def _s_zar(self, i, s, st, dt):
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 2.4)
        secim = self.rnd.choice(ZAR_HAVUZU)
        self.olay.append((self.t, "zar", 0, i))
        tmp = {"bek": 0.0, "aci": 0.0, "uzun": 0.0, "sayi": float(secim.get("sayi", 1)), "sarjor": 0, "sayac": None,
               "hedef": None, "vur": 0.0}
        getattr(self, "_s_" + secim["t"])(i, secim, tmp, dt)

    def _s_duvar(self, i, s, st, dt):
        d, o = self.f[i], self.f[1 - i]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        p = (d["p"] + o["p"]) / 2 + np.array([self.rnd.uniform(-60, 60), self.rnd.uniform(-60, 60)])
        if np.linalg.norm(p - d["p"]) > d["r"] + 60 and np.linalg.norm(p - o["p"]) > o["r"] + 60:
            self.engel.append({"p": self._kirp(p, 50), "r": s.get("r", 45), "son": self.t + s.get("sure", 4.0),
                               "renk": s.get("renk", (60, 120, 180))})

    # ---------------------------------------------------- nesneler
    def _mermiler(self, dt):
        kalan = []
        for mm in self.mermi:
            mm["omur"] += dt
            if mm["omur"] > 5:
                continue
            sahip = self.f[mm["sahip"]]
            if sahip["donuk"] > 0 and self.zaman_dur <= 0:
                kalan.append(mm)
                continue
            if mm["geri"] and mm["omur"] > 0.55:
                yon = sahip["p"] - mm["p"]
                uz = float(np.linalg.norm(yon))
                if uz < sahip["r"]:
                    continue
                mm["v"] = yon / max(1e-6, uz) * float(np.linalg.norm(mm["v"]))
            mm["p"] = mm["p"] + mm["v"] * dt
            o = self.f[1 - mm["sahip"]]
            # kalkan yansıtır
            yansidi = False
            for sv, st in zip(o["saldiri"], o["durum"]):
                if sv["t"] == "kalkan" and float(np.linalg.norm(mm["p"] - o["p"])) < o["r"] + 45:
                    a = math.atan2(mm["p"][1] - o["p"][1], mm["p"][0] - o["p"][0])
                    if abs((a - st["aci"] + math.pi) % (2 * math.pi) - math.pi) < sv.get("yay", 1.3):
                        mm["sahip"], mm["v"], mm["geri"] = 1 - mm["sahip"], -mm["v"], False
                        self.olay.append((self.t, "savus", 0, mm["sahip"]))
                        yansidi = True
                if sv["t"] == "bicak" and sv.get("savus", True) and mm["sekil"] not in ("ates", "lazer"):
                    for j in range(sv.get("adet", 1)):
                        a = st["aci"] + j * 2 * math.pi / sv.get("adet", 1)
                        uc = o["p"] + np.array([math.cos(a), math.sin(a)]) * (o["r"] + st["uzun"])
                        if self._seg(o["p"], uc, mm["p"], mm["r"] + 6):
                            mm["omur"] = 99
                            self.olay.append((self.t, "savus", 0, 1 - mm["sahip"]))
            if mm["omur"] > 50:
                continue
            if yansidi:
                kalan.append(mm)
                continue
            engelde = any(float(np.linalg.norm(mm["p"] - e["p"])) < e["r"] + mm["r"] for e in self.engel)
            if engelde:
                continue
            rr = o["r"] * (0.6 if o["kucuk"] > 0 else 1)
            if float(np.linalg.norm(mm["p"] - o["p"])) < rr + mm["r"]:
                s, st = mm["s"], mm["kaynak"]
                if s.get("artis"):
                    st["sayi"] = min(s.get("en_fazla", 6), st["sayi"] + s["artis"])
                e = mm["etki"]
                if e == "yavas":
                    o["yavas"] = 1.8
                elif e == "dondur":
                    o["donuk"] = max(o["donuk"], 0.8)
                elif e == "zehir":
                    o["zehir"] = min(4, o["zehir"] + 1)
                elif e == "kucult":
                    o["kucuk"] = 3.0
                elif e == "itme":
                    o["v"] = mm["v"] / max(1e-6, float(np.linalg.norm(mm["v"])))
                    o["p"] = o["p"] + o["v"] * 40
                elif e == "ates":
                    self.alan.append({"p": mm["p"].copy(), "r": 110, "hasar": 2, "sahip": mm["sahip"], "tur": "sureli",
                                      "sure": 2.0, "tik": 0.0, "sekil": "ates", "etki": "", "yas": 0.0})
                elif e == "patla":
                    self.alan.append({"p": mm["p"].copy(), "r": 130, "gecikme": 0.0, "hasar": 0, "sahip": mm["sahip"],
                                      "tur": "gecikmeli", "sekil": "bomba", "etki": "", "yas": 0.0})
                self.hasar(1 - mm["sahip"], mm["hasar"], "mermi_" + mm["sekil"], mm["sahip"])
                if mm["geri"]:
                    mm["omur"] = max(mm["omur"], 0.56)
                    kalan.append(mm)
                continue
            ic = AX0 < mm["p"][0] < AX0 + AS and AY0 < mm["p"][1] < AY0 + AS
            if not ic and not mm["geri"]:
                if mm["sekme"] > 0:
                    mm["sekme"] -= 1
                    if not AX0 < mm["p"][0] < AX0 + AS:
                        mm["v"][0] *= -1
                    if not AY0 < mm["p"][1] < AY0 + AS:
                        mm["v"][1] *= -1
                    mm["p"] = self._kirp(mm["p"], 2)
                    kalan.append(mm)
                continue
            kalan.append(mm)
        self.mermi = kalan

    def _alanlar(self, dt):
        kalan = []
        for z in self.alan:
            o = self.f[1 - z["sahip"]]
            mes = float(np.linalg.norm(o["p"] - z["p"]))
            z["yas"] += dt
            if z["tur"] == "mayin":
                z["kur"] -= dt
                if z["kur"] <= 0 and mes < o["r"] + 30:
                    self.hasar(1 - z["sahip"], z["hasar"], "mayin", z["sahip"])
                    kalan.append({**z, "tur": "patlama", "yas": 0.0})
                    self.olay.append((self.t, "patlama", 0, z["sahip"]))
                    continue
                kalan.append(z)
            elif z["tur"] == "patlama":
                if z["yas"] < 0.45:
                    kalan.append(z)
            elif z["tur"] == "gecikmeli":
                z["gecikme"] -= dt
                if z["gecikme"] <= 0:
                    if mes < z["r"] + o["r"] and z["hasar"]:
                        self.hasar(1 - z["sahip"], z["hasar"], "alan_" + z["sekil"], z["sahip"])
                        if z.get("etki") == "dondur":
                            o["donuk"] = max(o["donuk"], 1.2)
                        if z.get("etki") == "yavas":
                            o["yavas"] = 2.0
                    self.olay.append((self.t, "simsek" if z["sekil"] == "yildirim" else "patlama", 0, z["sahip"]))
                    kalan.append({**z, "tur": "patlama", "yas": 0.0})
                else:
                    kalan.append(z)
            else:
                z["sure"] -= dt
                if z["sure"] <= 0:
                    continue
                z["tik"] -= dt
                if mes < z["r"] + o["r"] and z["tik"] <= 0:
                    z["tik"] = 0.5
                    self.hasar(1 - z["sahip"], z["hasar"], "alan_" + z["sekil"], z["sahip"])
                    if z.get("etki") == "yavas":
                        o["yavas"] = 1.0
                    if z.get("etki") == "zehir":
                        o["zehir"] = min(4, o["zehir"] + 1)
                if z.get("etki") == "cek" and mes < z["r"] * 2.2:
                    o["v"] = o["v"] + (z["p"] - o["p"]) / max(1.0, mes) * 3.0 * dt
                    o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))
                kalan.append(z)
        self.alan = kalan

    def _minyonlar(self, dt):
        kalan = []
        for mn in self.minyon:
            mn["p"] = mn["p"] + mn["v"] * dt
            mn["bek"] -= dt
            for k in (0, 1):
                lo, hi = (AX0 if k == 0 else AY0) + mn["r"], (AX0 if k == 0 else AY0) + AS - mn["r"]
                if mn["p"][k] < lo or mn["p"][k] > hi:
                    mn["p"][k] = min(max(mn["p"][k], lo), hi)
                    mn["v"][k] *= -1
            o = self.f[1 - mn["sahip"]]
            if mn["bek"] <= 0 and float(np.linalg.norm(mn["p"] - o["p"])) < o["r"] + mn["r"]:
                mn["bek"], mn["can"], mn["v"] = 0.6, mn["can"] - 1, -mn["v"]
                self.hasar(1 - mn["sahip"], mn["hasar"], "klon", mn["sahip"])
            if mn["can"] > 0:
                kalan.append(mn)
        self.minyon = kalan

    def _trenler(self, dt):
        kalan = []
        for tr in self.tren:
            yol = tr["yol"]
            adim = 1100 * dt
            while adim > 0 and tr["k"] < len(yol) - 1:
                hedef = yol[tr["k"] + 1]
                v = hedef - tr["p"]
                uz = float(np.linalg.norm(v))
                if uz <= adim:
                    tr["p"], adim = hedef.copy(), adim - uz
                    tr["k"] += 1
                else:
                    tr["p"] = tr["p"] + v / uz * adim
                    adim = 0
            o = self.f[1 - tr["sahip"]]
            if not tr["vurdu"] and float(np.linalg.norm(o["p"] - tr["p"])) < o["r"] + 40:
                tr["vurdu"] = True
                self.hasar(1 - tr["sahip"], tr["hasar"], "tren", tr["sahip"])
            if tr["k"] < len(yol) - 1:
                kalan.append(tr)
        self.tren = kalan

    def durum(self):
        return {"f": [{"k": d["k"], "p": d["p"].copy(), "v": d["v"].copy(), "r": d["r"], "can": d["can"],
                       "maxcan": d["maxcan"], "sars": d["sars"], "ulti": d["ulti"], "zehir": d["zehir"], "yavas": d["yavas"], "donuk": d["donuk"],
                       "kucuk": d["kucuk"], "evre": d["evre"], "evre_t": d["evre_t"], "goz": d["goz"],
                       "ors_t": d["ors_t"], "atis_t": d["atis_t"],
                       "carpan": self.carpan(d), "saldiri": d["saldiri"],
                       "durum": [{"aci": st["aci"], "uzun": st["uzun"], "hedef": st["hedef"] is not None,
                                  "sayac": st["sayac"]} for st in d["durum"]]} for d in self.f],
                "mermi": [(m["p"].copy(), m["v"].copy(), m["sekil"], m["r"], m["renk"]) for m in self.mermi],
                "alan": [dict(p=z["p"].copy(), r=z["r"], tur=z["tur"], sekil=z.get("sekil", ""), yas=z["yas"],
                              gecikme=z.get("gecikme", 0)) for z in self.alan],
                "isin": [dict(a=x["a"], b=x["b"], renk=x["renk"], kalin=x["kalin"], yas=self.t - x["t"]) for x in self.isin],
                "minyon": [(m["p"].copy(), m["r"], m["sahip"], m["sekil"]) for m in self.minyon],
                "diken": [(dk["p"].copy(), dk["kenar"], dk["boy"], dk["renk"]) for dk in self.diken],
                "ray": [[p.copy() for p in r] for r in self.ray],
                "tren": [(tr["p"].copy(), tr["sahip"]) for tr in self.tren],
                "engel": [(e["p"].copy(), e["r"], e["renk"]) for e in self.engel],
                "yazi": [list(y) for y in self.yazi], "t": self.t, "zaman": self.zaman_dur}


ZAR_HAVUZU = [
    {"t": "mermi", "hasar": 6, "hiz": 1100, "sayi": 3, "sekil": "top", "renk": (60, 220, 255)},
    {"t": "alan", "hasar": 12, "r": 150, "sekil": "bomba"},
    {"t": "isin", "hasar": 12, "sarj": 0.0, "kalin": 22, "renk": (255, 80, 255)},
    {"t": "alan", "hasar": 10, "r": 100, "sekil": "yildirim", "adet": 2, "hedef": "yakin", "gecikme": 0.6},
    {"t": "mermi", "hasar": 3, "hiz": 900, "sayi": 8, "acilim": 0.785, "sekil": "yildiz", "renk": (60, 220, 255)},
]


def dovus(a, b, tohum, kayit=True, can_a=None, can_b=None, en_uzun=58.0):
    rnd = random.Random(tohum)
    d = Dovus(a, b, rnd, can_a, can_b, kayit, ani_t=en_uzun - 14)
    kareler = []
    while True:
        d.adim(1 / FPS / 2)
        d.adim(1 / FPS / 2)
        if kayit:
            kareler.append(d.durum())
        if d.kazanan is None and d.t >= en_uzun + 6:
            d.kazanan = 0 if d.f[0]["can"] / d.f[0]["maxcan"] >= d.f[1]["can"] / d.f[1]["maxcan"] else 1
            d.bitis = d.t
            d.olay.append((d.t, "ko", 0, d.kazanan))
        if d.kazanan is not None and (not kayit or d.t - d.bitis >= 2.4):
            break
    return kareler, d.olay, d.kazanan, d.bitis, [x["can"] for x in d.f]


def yakin_tohum(a, b, tohum, deneme: int = 24, can_a=None, can_b=None, en_uzun=58.0, en_kisa=22.0) -> int:
    """Kapışması YAKIN biten tohumu seç: kazananın kalan canı en az olan (ölümüne dövüş, son saniyeye kadar heyecan).
    Çok kısa biten ya da süreye kalan maçlar cezalı."""
    en_iyi, puan_en = tohum, 1e9
    for j in range(deneme):
        t = tohum + j * 7919
        _k, _o, z, bitis, canlar = dovus(a, b, t, False, can_a, can_b, en_uzun)
        puan = max(0.0, canlar[z])
        if bitis < en_kisa:
            puan += 40 + (en_kisa - bitis) * 3
        if bitis > en_uzun:
            puan += 25
        if puan < puan_en:
            en_iyi, puan_en = t, puan
        if puan_en <= 8:
            break
    return en_iyi


def _denge_mac(is_):
    _i, _x, _y, ka, kb, th = is_
    return dovus(ka, kb, th, kayit=False)[2]


def denge_ayarla(seri: str, tur: int = 6, mac: int = 14, tohum: int = 1, paralel: bool = True) -> dict[str, float]:
    """Bir serideki her karakterin dayanıklılığını, kazanma oranı ~%50 olacak şekilde ayarla (arena_denge.json)."""
    try:
        denge = json.loads(DENGE_YOL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        denge = {}
    kd = kadro(seri)
    ids = list(kd)
    dayan = {i: float(denge.get(i, 1.0)) for i in ids}
    rnd = random.Random(tohum)
    from concurrent.futures import ProcessPoolExecutor
    havuz = ProcessPoolExecutor() if paralel else None
    for it in range(tur):
        kaz = {i: [] for i in ids}
        isler = []
        for i in ids:
            for j in range(mac):
                b = rnd.choice([x for x in ids if x != i])
                x, y = (i, b) if j % 2 else (b, i)
                isler.append((i, x, y, {**kd[x], "dayan": dayan[x]}, {**kd[y], "dayan": dayan[y]}, rnd.randrange(10 ** 9)))
        sonuc = (havuz.map(_denge_mac, isler, chunksize=8) if havuz else map(_denge_mac, isler))
        for (i, x, y, *_), z in zip(isler, sonuc):
            kaz[i].append(1.0 if (x, y)[z] == i else 0.0)
        for i in ids:
            oran = sum(kaz[i]) / len(kaz[i])
            dayan[i] = float(min(3.0, max(0.35, dayan[i] * (1 + 0.7 * (0.5 - oran)))))
        log.info("denge %s turu %d", seri, it + 1)
    if havuz:
        havuz.shutdown()
    try:
        denge = json.loads(DENGE_YOL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        denge = {}
    denge.update({k: round(v, 3) for k, v in dayan.items()})
    DENGE_YOL.write_text(json.dumps(denge, indent=1), encoding="utf-8")
    return dayan
