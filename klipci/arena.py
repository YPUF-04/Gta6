"""ARENA DÖVÜŞÜ: kare arenada sekerek dövüşen retro piksel karakterler (tamamen kendi çizimimiz, telifli yok).

- Kadro: arena_kadro.py (40 karakter, 20 farklı yetenek türü + pasif özellikler, her birinin piksel portresi).
- Can barları, uçan hasar sayıları, vuruş sesleri, seslendirme, "ULTİ" anı (canı azalınca arena kararır, güçlenir).
- Kazananı FİZİK belirler (önceden yazılmaz). Canlar otomatik denge testiyle ayarlanır (arena_denge.json).
- Formatlar: 1'e 1 ("X vs Y") ve seri (bir karakter arka arkaya 3 rakiple, canı taşınır).
- Yorumlardan eşleşme: "kaze vs volt" yazanları sayar, bir sonraki dövüş o olur.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .kayit import _PENCERESIZ, arac
from .merge import FPS, H, W, _tts

log = logging.getLogger("arena")

AX0, AY0, AS = 90, 560, 900            # arena: sol üst köşe + kenar (kare)
R0 = 50                                 # dövüşçü yarıçapı
HIZ = 540.0
DENGE_YOL = Path(__file__).with_name("arena_denge.json")


def kadro() -> dict[str, dict]:
    from .arena_kadro import KADRO
    try:
        denge = json.loads(DENGE_YOL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        denge = {}
    out = {}
    for k in KADRO:
        k = dict(k)
        k["can"] = float(denge.get(k["id"], k.get("can", 100)))
        out[k["id"]] = k
    return out


# ================================================================ simülasyon
class Dovus:
    def __init__(self, a: dict, b: dict, rnd, can_a=None, can_b=None, kayit: bool = True, ani_t: float = 44.0):
        self.rnd, self.kayit, self.ani_t = rnd, kayit, ani_t
        self.f = [self._yeni(a, AX0 + AS * 0.28, AY0 + AS * 0.3, can_a),
                  self._yeni(b, AX0 + AS * 0.72, AY0 + AS * 0.7, can_b)]
        self.mermi: list[dict] = []
        self.alan: list[dict] = []
        self.isin: list[dict] = []
        self.minyon: list[dict] = []
        self.yazi: list[list] = []
        self.olay: list[tuple] = []
        self.t = 0.0
        self.kazanan: int | None = None
        self.bitis: float | None = None
        self.ani = False

    def _yeni(self, k: dict, x: float, y: float, can) -> dict:
        a = self.rnd.uniform(0, 2 * math.pi)
        p = k.get("p", {})
        cm = float(k.get("can", 100))
        return {"k": k, "m": k["m"], "p": np.array([x, y], float), "v": np.array([math.cos(a), math.sin(a)]),
                "hiz": HIZ * p.get("hiz", 1.0), "r": R0 * p.get("boy", 1.0), "can": cm if can is None else float(can),
                "can_max": cm, "aci": self.rnd.uniform(0, 6.28), "uzun": float(p.get("uzun", 120)), "sayi": 1.0,
                "bek": {"vur": 0.0, "atis": float(p.get("ilk", 1.0)), "ozel": 0.0, "zehir": 0.0, "kacis": 0.0},
                "zehir": 0, "yavas": 0.0, "sars": 0.0, "ulti": 0.0, "ulti_oldu": False, "kalkan": 0.0,
                "lazer_hedef": None}

    def hasar(self, i: int, miktar: float, tur: str, kaynak: int | None = None) -> float:
        if self.kazanan is not None or miktar <= 0:
            return 0.0
        d = self.f[i]
        s = self.f[kaynak] if kaynak is not None else None
        m = miktar * (2 if self.ani else 1)
        if s is not None:
            sp = s["k"].get("pasif", {})
            if s["ulti"] > 0:
                m *= 1.8
            if self.rnd.random() < sp.get("kritik", 0):
                m *= 2
            if sp.get("ofke") and s["can"] < s["can_max"] * 0.35:
                m *= 1 + sp["ofke"]
        pas = d["k"].get("pasif", {})
        m = round(m * (1 - pas.get("zirh", 0)), 1)
        d["can"] = max(0.0, d["can"] - m)
        d["sars"] = 0.22
        if self.kayit:
            self.yazi.append([d["p"][0] + self.rnd.uniform(-30, 30), d["p"][1] - d["r"] - 10, f"-{m:g}", self.t])
        self.olay.append((self.t, tur, m, i))
        if s is not None and s["k"].get("pasif", {}).get("vampir"):
            s["can"] = min(s["can_max"], s["can"] + m * s["k"]["pasif"]["vampir"])
        if pas.get("diken") and s is not None and tur != "diken":
            self.hasar(kaynak, round(m * pas["diken"], 1), "diken", i)
        if pas.get("kacis") and d["bek"]["kacis"] <= 0 and d["can"] > 0:
            d["bek"]["kacis"] = 3.0
            d["p"] = np.array([self.rnd.uniform(AX0 + 80, AX0 + AS - 80), self.rnd.uniform(AY0 + 80, AY0 + AS - 80)])
            self.olay.append((self.t, "isinlan", 0, i))
        if not d["ulti_oldu"] and 0 < d["can"] < d["can_max"] * 0.3:
            d["ulti_oldu"], d["ulti"] = True, 4.0
            self.olay.append((self.t, "ulti", 0, i))
        if d["can"] <= 0 and self.kazanan is None:
            self.kazanan, self.bitis = 1 - i, self.t
            self.olay.append((self.t, "ko", 0, 1 - i))
        return m

    def _yon(self, s, o) -> np.ndarray:
        v = o["p"] - s["p"]
        return v / max(1e-6, float(np.linalg.norm(v)))

    @staticmethod
    def _seg(a, b, c, r) -> bool:
        ab = b - a
        t = float(np.clip(np.dot(c - a, ab) / max(1e-6, float(np.dot(ab, ab))), 0, 1))
        return float(np.linalg.norm(a + ab * t - c)) <= r

    def adim(self, dt: float) -> None:
        self.t += dt
        if not self.ani and self.t >= self.ani_t:
            self.ani = True
            self.olay.append((self.t, "ani", 0, -1))
        if self.kazanan is not None:
            return
        f = self.f
        for i, d in enumerate(f):
            for k in d["bek"]:
                d["bek"][k] -= dt
            d["sars"] = max(0.0, d["sars"] - dt)
            d["ulti"] = max(0.0, d["ulti"] - dt)
            d["yavas"] = max(0.0, d["yavas"] - dt)
            p = d["k"].get("p", {})
            d["kalkan"] += dt * p.get("donme", 2.5)
            pas = d["k"].get("pasif", {})
            if pas.get("yenilen"):
                d["can"] = min(d["can_max"], d["can"] + pas["yenilen"] * dt)
            if d["zehir"] and d["bek"]["zehir"] <= 0:
                d["bek"]["zehir"] = 1.0
                self.hasar(i, round(1.0 * d["zehir"], 1), "zehir", 1 - i)
            o = f[1 - i]
            kov = p.get("kovala", 0.0)
            if kov:
                hd = o["p"] - d["p"]
                ha = math.atan2(hd[1], hd[0])
                va = math.atan2(d["v"][1], d["v"][0])
                fa = (ha - va + math.pi) % (2 * math.pi) - math.pi
                va += max(-1.0, min(1.0, fa)) * kov * dt
                d["v"] = np.array([math.cos(va), math.sin(va)])
            hiz = d["hiz"] * (0.45 if d["yavas"] > 0 else 1.0) * (1.25 if d["ulti"] > 0 else 1.0)
            d["p"] = d["p"] + d["v"] * hiz * dt
            for k in (0, 1):
                lo, hi = (AX0 if k == 0 else AY0) + d["r"], (AX0 if k == 0 else AY0) + AS - d["r"]
                if d["p"][k] < lo or d["p"][k] > hi:
                    d["p"][k] = min(max(d["p"][k], lo), hi)
                    d["v"][k] *= -1
                    aci = math.atan2(d["v"][1], d["v"][0]) + self.rnd.uniform(-0.12, 0.12)
                    d["v"] = np.array([math.cos(aci), math.sin(aci)])
            if d["m"] in ("kilic", "mizrak", "cift"):
                d["aci"] += (3.0 + d["uzun"] / 220) * p.get("donme", 1.0) * dt
        a, b = f
        fark = b["p"] - a["p"]
        uz = float(np.linalg.norm(fark))
        if uz < a["r"] + b["r"]:
            n = fark / max(uz, 1e-6)
            a["v"] = a["v"] - 2 * np.dot(a["v"], n) * n
            b["v"] = b["v"] - 2 * np.dot(b["v"], -n) * -n
            ic = (a["r"] + b["r"] - uz) / 2
            a["p"] = a["p"] - n * ic
            b["p"] = b["p"] + n * ic
            for i in (0, 1):
                self._temas(i)
        for i in (0, 1):
            if self.kazanan is None:
                fn = getattr(self, "_m_" + f[i]["m"], None)
                if fn:
                    fn(i, dt)
        self._mermiler(dt)
        self._alanlar(dt)
        self._minyonlar(dt)
        self.isin = [x for x in self.isin if self.t - x["t"] < x["sure"]]
        if self.kayit:
            self.yazi = [y for y in self.yazi if self.t - y[3] < 0.9]

    def _temas(self, i: int) -> None:
        s, o = self.f[i], self.f[1 - i]
        p = s["k"].get("p", {})
        if s["bek"]["vur"] > 0:
            return
        m = s["m"]
        if m == "zehir":
            o["zehir"] = min(p.get("zehir_en", 4), o["zehir"] + 1)
            s["bek"]["vur"] = 0.5
            self.hasar(1 - i, p.get("temas", 2), "zehir_vur", i)
        elif m == "buz_temas":
            o["yavas"] = 2.0
            s["bek"]["vur"] = 0.5
            self.hasar(1 - i, p.get("temas", 6), "buz", i)
        elif m in ("dev", "hizli", "vampir", "diken", "miknatis", "kalkan"):
            s["bek"]["vur"] = 0.45
            hs = p.get("temas", 6) * (s["r"] / R0 if m == "dev" else 1.0)
            self.hasar(1 - i, round(hs, 1), m, i)
            if m == "dev":
                s["r"] = min(R0 * 2.4, s["r"] + p.get("buyu", 6))
            if m == "hizli":
                s["hiz"] = min(HIZ * 2.2, s["hiz"] * (1 + p.get("hizlan", 0.08)))
            if m == "vampir":
                s["can"] = min(s["can_max"], s["can"] + hs * p.get("emme", 0.6))

    # ---- yetenekler
    def _bicak(self, i, sayi: int):
        s, o = self.f[i], self.f[1 - i]
        p = s["k"].get("p", {})
        if s["bek"]["vur"] > 0:
            return
        for j in range(sayi):
            aci = s["aci"] + j * 2 * math.pi / sayi
            uc = s["p"] + np.array([math.cos(aci), math.sin(aci)]) * (s["r"] + s["uzun"])
            if self._seg(s["p"], uc, o["p"], o["r"]):
                s["bek"]["vur"] = p.get("bek", 0.45)
                if p.get("buyu"):
                    s["uzun"] = min(p.get("en_uzun", 400), s["uzun"] + p["buyu"])
                self.hasar(1 - i, p.get("hasar", 8), "kilic", i)
                o["v"] = self._yon(s, o)
                return

    def _m_kilic(self, i, dt):
        self._bicak(i, 1)

    def _m_mizrak(self, i, dt):
        self._bicak(i, 1)

    def _m_cift(self, i, dt):
        self._bicak(i, 2)

    def _atis(self, i, tur, hiz, hasar, r=8.0, etki="", sayi=1, acilim=0.16, geri=False):
        s, o = self.f[i], self.f[1 - i]
        hd = o["p"] - s["p"]
        temel = math.atan2(hd[1], hd[0])
        for j in range(sayi):
            a = temel + (j - (sayi - 1) / 2) * acilim
            self.mermi.append({"p": s["p"].copy(), "v": np.array([math.cos(a), math.sin(a)]) * hiz, "r": r,
                               "hasar": hasar, "sahip": i, "tur": tur, "etki": etki, "geri": geri, "omur": 0.0})
        self.olay.append((self.t, "atis", sayi, i))

    def _m_yay(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 1.4)
            self._atis(i, "ok", p.get("mhiz", 1250), p.get("hasar", 5), 8, sayi=int(s["sayi"]))

    def _m_buz(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 1.3)
            self._atis(i, "buz", p.get("mhiz", 900), p.get("hasar", 4), 14, etki="yavas", sayi=p.get("sayi", 1),
                       acilim=0.3)

    def _m_ates(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 2.0)
            self._atis(i, "ates", p.get("mhiz", 700), p.get("hasar", 10), 22, etki="ates")

    def _m_bumerang(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 1.8)
            self._atis(i, "bumerang", p.get("mhiz", 900), p.get("hasar", 6), 18, sayi=p.get("sayi", 1), acilim=0.5,
                       geri=True)

    def _m_bomba(self, i, dt):
        s, o = self.f[i], self.f[1 - i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 1.7)
            h = o["p"] + o["v"] * o["hiz"] * self.rnd.uniform(0.2, 0.7)
            h = np.clip(h, (AX0 + 30, AY0 + 30), (AX0 + AS - 30, AY0 + AS - 30))
            self.alan.append({"p": h, "r": p.get("alan", 170), "gecikme": p.get("fitil", 0.9), "sure": 0.0,
                              "hasar": p.get("hasar", 11), "sahip": i, "tur": "bomba"})

    def _m_mayin(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 1.2)
            if sum(1 for x in self.alan if x["tur"] == "mayin" and x["sahip"] == i) < p.get("en_fazla", 6):
                self.alan.append({"p": s["p"].copy(), "r": p.get("alan", 110), "gecikme": 0.0, "sure": 0.0,
                                  "hasar": p.get("hasar", 10), "sahip": i, "tur": "mayin", "kur": 0.6})

    def _m_yildirim(self, i, dt):
        s, o = self.f[i], self.f[1 - i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 1.6)
            for _ in range(p.get("sayi", 1)):
                h = o["p"] + np.array([self.rnd.uniform(-90, 90), self.rnd.uniform(-90, 90)])
                self.alan.append({"p": np.clip(h, (AX0 + 20, AY0 + 20), (AX0 + AS - 20, AY0 + AS - 20)),
                                  "r": p.get("alan", 95), "gecikme": p.get("uyari", 0.7), "sure": 0.0,
                                  "hasar": p.get("hasar", 12), "sahip": i, "tur": "yildirim"})

    def _m_lazer(self, i, dt):
        s, o = self.f[i], self.f[1 - i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0 and s["lazer_hedef"] is None:
            s["bek"]["atis"] = p.get("bek", 2.2)
            s["bek"]["ozel"] = p.get("sarj", 0.5)
            s["lazer_hedef"] = o["p"].copy()
        if s["lazer_hedef"] is not None and s["bek"]["ozel"] <= 0:
            yon = s["lazer_hedef"] - s["p"]
            yon = yon / max(1e-6, float(np.linalg.norm(yon)))
            uc = s["p"] + yon * 1600
            self.isin.append({"a": s["p"].copy(), "b": uc, "t": self.t, "sure": 0.25, "renk": s["k"]["renk"],
                              "kalin": p.get("kalin", 26)})
            if self._seg(s["p"], uc, o["p"], o["r"] + p.get("kalin", 26) / 2):
                self.hasar(1 - i, p.get("hasar", 14), "lazer", i)
            self.olay.append((self.t, "lazer", 0, i))
            s["lazer_hedef"] = None

    def _m_miknatis(self, i, dt):
        s, o = self.f[i], self.f[1 - i]
        p = s["k"]["p"]
        o["v"] = o["v"] - self._yon(s, o) * p.get("guc", 260) / max(1.0, o["hiz"]) * 4 * dt
        o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))

    def _m_cekim(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 4.0)
            merkez = np.array([AX0 + AS / 2, AY0 + AS / 2]) + self.rnd.uniform(-200, 200, 2)
            self.alan.append({"p": merkez, "r": p.get("alan", 230), "gecikme": 0.0, "sure": p.get("sure", 2.5),
                              "hasar": p.get("hasar", 3), "sahip": i, "tur": "kara_delik", "tik": 0.0})

    def _m_klon(self, i, dt):
        s = self.f[i]
        p = s["k"]["p"]
        if s["bek"]["atis"] <= 0:
            s["bek"]["atis"] = p.get("bek", 3.0)
            if sum(1 for x in self.minyon if x["sahip"] == i) < p.get("en_fazla", 3):
                a = self.rnd.uniform(0, 6.28)
                self.minyon.append({"p": s["p"].copy(), "v": np.array([math.cos(a), math.sin(a)]) * p.get("mhiz", 620),
                                    "r": p.get("mboy", 20), "hasar": p.get("hasar", 4), "sahip": i, "bek": 0.0,
                                    "can": p.get("mcan", 3)})

    # ---- mermi / alan / minyon
    def _mermiler(self, dt):
        kalan = []
        for mm in self.mermi:
            mm["omur"] += dt
            if mm["geri"] and mm["omur"] > 0.55:
                s = self.f[mm["sahip"]]
                yon = s["p"] - mm["p"]
                uz = float(np.linalg.norm(yon))
                if uz < s["r"]:
                    continue
                mm["v"] = yon / max(1e-6, uz) * float(np.linalg.norm(mm["v"]))
            mm["p"] = mm["p"] + mm["v"] * dt
            o = self.f[1 - mm["sahip"]]
            if o["m"] == "kalkan" and float(np.linalg.norm(mm["p"] - o["p"])) < o["r"] + 45:
                a = math.atan2(mm["p"][1] - o["p"][1], mm["p"][0] - o["p"][0])
                if abs((a - o["kalkan"] + math.pi) % (2 * math.pi) - math.pi) < o["k"]["p"].get("yay", 1.3):
                    mm["sahip"], mm["v"], mm["geri"] = 1 - mm["sahip"], -mm["v"], False
                    self.olay.append((self.t, "savus", 0, mm["sahip"]))
                    kalan.append(mm)
                    continue
            if o["m"] in ("kilic", "mizrak", "cift") and mm["tur"] != "ates":
                kes = False
                for j in range(2 if o["m"] == "cift" else 1):
                    aci = o["aci"] + j * math.pi
                    uc = o["p"] + np.array([math.cos(aci), math.sin(aci)]) * (o["r"] + o["uzun"])
                    kes = kes or self._seg(o["p"], uc, mm["p"], mm["r"] + 6)
                if kes:
                    self.olay.append((self.t, "savus", 0, 1 - mm["sahip"]))
                    continue
            if float(np.linalg.norm(mm["p"] - o["p"])) < o["r"] + mm["r"]:
                s = self.f[mm["sahip"]]
                if mm["tur"] == "ok":
                    s["sayi"] = min(s["k"]["p"].get("en_fazla", 6), s["sayi"] + s["k"]["p"].get("artis", 0.5))
                if mm["etki"] == "yavas":
                    o["yavas"] = 1.8
                if mm["etki"] == "ates":
                    self.alan.append({"p": mm["p"].copy(), "r": 120, "gecikme": 0.0, "sure": 2.0, "hasar": 2,
                                      "sahip": mm["sahip"], "tur": "ates", "tik": 0.0})
                self.hasar(1 - mm["sahip"], mm["hasar"], mm["tur"], mm["sahip"])
                if mm["geri"]:
                    mm["omur"] = max(mm["omur"], 0.56)
                    kalan.append(mm)
                continue
            if mm["geri"] or (AX0 - 40 < mm["p"][0] < AX0 + AS + 40 and AY0 - 40 < mm["p"][1] < AY0 + AS + 40):
                kalan.append(mm)
        self.mermi = kalan

    def _alanlar(self, dt):
        kalan = []
        for z in self.alan:
            o = self.f[1 - z["sahip"]]
            mesafe = float(np.linalg.norm(o["p"] - z["p"]))
            if z["tur"] == "mayin":
                z["kur"] -= dt
                if z["kur"] <= 0 and mesafe < o["r"] + 30:
                    self.hasar(1 - z["sahip"], z["hasar"], "mayin", z["sahip"])
                    kalan.append({**z, "tur": "patlama_gorsel", "yas": 0.0})
                    self.olay.append((self.t, "patlama", 0, z["sahip"]))
                    continue
                kalan.append(z)
            elif z["tur"] == "patlama_gorsel":
                z["yas"] += dt
                if z["yas"] < 0.45:
                    kalan.append(z)
            elif z["tur"] in ("bomba", "yildirim"):
                z["gecikme"] -= dt
                if z["gecikme"] <= 0:
                    if mesafe < z["r"] + o["r"]:
                        self.hasar(1 - z["sahip"], z["hasar"], z["tur"], z["sahip"])
                    self.olay.append((self.t, "patlama" if z["tur"] == "bomba" else "simsek", 0, z["sahip"]))
                    kalan.append({**z, "tur": "patlama_gorsel", "yas": 0.0, "simsek": z["tur"] == "yildirim"})
                else:
                    kalan.append(z)
            else:   # süreli: ateş, kara delik
                z["sure"] -= dt
                if z["sure"] <= 0:
                    continue
                z["tik"] -= dt
                if mesafe < z["r"] + o["r"] and z["tik"] <= 0:
                    z["tik"] = 0.5
                    self.hasar(1 - z["sahip"], z["hasar"], z["tur"], z["sahip"])
                if z["tur"] == "kara_delik" and mesafe < z["r"] * 2.2:
                    o["v"] = o["v"] + (z["p"] - o["p"]) / max(1.0, mesafe) * 3.0 * dt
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
                mn["bek"] = 0.6
                mn["can"] -= 1
                mn["v"] = -mn["v"]
                self.hasar(1 - mn["sahip"], mn["hasar"], "klon", mn["sahip"])
            if mn["can"] > 0:
                kalan.append(mn)
        self.minyon = kalan

    def durum(self):
        return ([{"k": d["k"], "p": d["p"].copy(), "v": d["v"].copy(), "r": d["r"], "can": d["can"],
                  "can_max": d["can_max"], "aci": d["aci"], "uzun": d["uzun"], "zehir": d["zehir"], "yavas": d["yavas"],
                  "sars": d["sars"], "ulti": d["ulti"], "kalkan": d["kalkan"], "m": d["m"],
                  "sarj": d["lazer_hedef"] is not None} for d in self.f],
                [(m["p"].copy(), m["v"].copy(), m["tur"], m["r"]) for m in self.mermi],
                [dict(p=z["p"].copy(), r=z["r"], tur=z["tur"], gecikme=z.get("gecikme", 0), yas=z.get("yas", 0),
                      simsek=z.get("simsek", False)) for z in self.alan],
                [dict(a=x["a"], b=x["b"], renk=x["renk"], kalin=x["kalin"], yas=self.t - x["t"]) for x in self.isin],
                [(mn["p"].copy(), mn["r"], mn["sahip"]) for mn in self.minyon],
                [list(y) for y in self.yazi], self.t)


def dovus(a: dict, b: dict, tohum: int, kayit: bool = True, can_a=None, can_b=None, en_uzun: float = 58.0):
    """(kareler, olaylar, kazanan 0/1, bitiş saniyesi, kalan canlar)"""
    rnd = np.random.default_rng(tohum)
    d = Dovus(a, b, rnd, can_a, can_b, kayit, ani_t=en_uzun - 14)
    kareler = []
    while True:
        d.adim(1 / FPS / 2)
        d.adim(1 / FPS / 2)
        if kayit:
            kareler.append(d.durum())
        if d.kazanan is None and d.t >= en_uzun + 6:
            d.kazanan = 0 if d.f[0]["can"] / d.f[0]["can_max"] >= d.f[1]["can"] / d.f[1]["can_max"] else 1
            d.bitis = d.t
            d.olay.append((d.t, "ko", 0, d.kazanan))
        if d.kazanan is not None and (not kayit or d.t - d.bitis >= 2.6):
            break
    return kareler, d.olay, d.kazanan, d.bitis, [x["can"] for x in d.f]


# ================================================================ çizim
_ASCII = str.maketrans("İIıŞşĞğÜüÖöÇç", "IIiSsGgUuOoCc")
TEN = [(190, 215, 250), (150, 190, 235), (110, 160, 215), (80, 120, 175), (50, 80, 120)]   # BGR


def portre(k: dict, boyut: int) -> np.ndarray:
    """Retro piksel portre (16x16 çizilip büyütülür, piksel görünümü korunur). BGRA."""
    import cv2
    g = k.get("gor", {})
    P = np.zeros((16, 16, 4), np.uint8)

    def boya(y0, y1, x0, x1, renk):
        P[y0:y1, x0:x1, :3] = renk
        P[y0:y1, x0:x1, 3] = 255
    ten = TEN[g.get("ten", 1) % len(TEN)]
    sac = tuple(int(c) for c in g.get("sac", (30, 30, 30)))
    boya(4, 14, 4, 12, ten)                       # yüz
    boya(14, 16, 6, 10, ten)                      # boyun
    tip = g.get("sac_tip", "diken")
    if tip == "diken":
        boya(2, 5, 3, 13, sac)
        for x in range(3, 13, 2):
            boya(1, 2, x, x + 1, sac)
    elif tip == "uzun":
        boya(2, 5, 3, 13, sac)
        boya(5, 13, 2, 4, sac)
        boya(5, 13, 12, 14, sac)
    elif tip == "mohikan":
        boya(0, 5, 7, 9, sac)
    elif tip == "at":
        boya(2, 5, 3, 13, sac)
        boya(3, 9, 13, 15, sac)
    elif tip in ("kask", "sapka", "kapuson"):
        boya(1, 5, 3, 13, sac)
        if tip == "sapka":
            boya(4, 5, 1, 15, sac)
        if tip == "kapuson":
            boya(5, 14, 2, 4, sac)
            boya(5, 14, 12, 14, sac)
        if tip == "kask":
            boya(5, 7, 3, 4, sac)
            boya(5, 7, 12, 13, sac)
    elif tip == "bandana":
        boya(3, 5, 3, 13, sac)
    if g.get("bant") and tip not in ("kask", "sapka", "kapuson"):
        boya(5, 6, 3, 13, tuple(int(c) for c in g["bant"]))
        boya(5, 8, 13, 14, tuple(int(c) for c in g["bant"]))
    goz = tuple(int(c) for c in g.get("goz", (255, 255, 255)))
    boya(7, 9, 5, 7, goz)
    boya(7, 9, 9, 11, goz)
    boya(8, 9, 6, 7, (20, 20, 20))
    boya(8, 9, 9, 10, (20, 20, 20))
    boya(6, 7, 5, 7, (30, 30, 30))                # kaşlar (kızgın)
    boya(6, 7, 9, 11, (30, 30, 30))
    if g.get("agiz") == "dis":
        boya(11, 12, 6, 10, (240, 240, 240))
        boya(12, 13, 6, 7, (240, 240, 240))
        boya(12, 13, 9, 10, (240, 240, 240))
    else:
        boya(11, 12, 6, 10, (40, 40, 120))
    if g.get("sakal"):
        boya(11, 14, 4, 6, sac)
        boya(11, 14, 10, 12, sac)
        boya(13, 14, 6, 10, sac)
    if g.get("iz"):
        boya(6, 10, 10, 11, (60, 60, 160))
    return cv2.resize(P, (boyut, boyut), interpolation=cv2.INTER_NEAREST)


_PORTRE_ON: dict = {}


def _portre_koy(img, k, x, y, r) -> None:
    boy = int(r * 1.5) // 16 * 16 or 16
    anahtar = (k["id"], boy)
    if anahtar not in _PORTRE_ON:
        _PORTRE_ON[anahtar] = portre(k, boy)
    p = _PORTRE_ON[anahtar]
    x0, y0 = x - boy // 2, y - boy // 2 - int(r * 0.05)
    if x0 < 0 or y0 < 0 or x0 + boy > img.shape[1] or y0 + boy > img.shape[0]:
        return
    alfa = p[:, :, 3:4] / 255.0
    bolge = img[y0:y0 + boy, x0:x0 + boy]
    img[y0:y0 + boy, x0:x0 + boy] = (bolge * (1 - alfa) + p[:, :, :3] * alfa).astype(np.uint8)


def _zemin() -> np.ndarray:
    import cv2
    img = np.zeros((H, W, 3), np.uint8)
    yy = np.linspace(0, 1, H)[:, None]
    img[:, :, 0] = (60 + 40 * yy).astype(np.uint8)
    img[:, :, 1] = (35 + 20 * yy).astype(np.uint8)
    img[:, :, 2] = (45 + 25 * yy).astype(np.uint8)
    # arena zemini: retro dövüş oyunu gibi kareli taş zemin
    for yy_ in range(AY0, AY0 + AS, 60):
        for xx_ in range(AX0, AX0 + AS, 60):
            c = 78 if ((xx_ - AX0) // 60 + (yy_ - AY0) // 60) % 2 else 88
            cv2.rectangle(img, (xx_, yy_), (min(xx_ + 60, AX0 + AS), min(yy_ + 60, AY0 + AS)), (c, c, c + 4), -1)
    cv2.rectangle(img, (AX0 - 6, AY0 - 6), (AX0 + AS + 6, AY0 + AS + 6), (20, 20, 20), 12)
    cv2.rectangle(img, (AX0 - 14, AY0 - 14), (AX0 + AS + 14, AY0 + AS + 14), (40, 180, 230), 4)
    return img


def _ulti_zemin() -> np.ndarray:
    import cv2
    rnd = np.random.default_rng(5)
    img = np.zeros((AS, AS, 3), np.uint8)
    yy, xx = np.mgrid[0:AS, 0:AS]
    m = np.hypot(xx - AS / 2, yy - AS / 2) / (AS / 2)
    img[:, :, 0] = np.clip(110 * (1 - m) + 25, 0, 255).astype(np.uint8)
    img[:, :, 1] = np.clip(30 * (1 - m), 0, 255).astype(np.uint8)
    img[:, :, 2] = np.clip(70 * (1 - m) + 10, 0, 255).astype(np.uint8)
    for _ in range(300):
        cv2.circle(img, (int(rnd.uniform(0, AS)), int(rnd.uniform(0, AS))), int(rnd.integers(1, 3)),
                   (255, 255, 255), -1, cv2.LINE_AA)
    return img


def _dovuscu(img, d) -> None:
    import cv2
    k = d["k"]
    x, y, r = int(d["p"][0]), int(d["p"][1]), int(d["r"])
    renk = tuple(int(c) for c in k["renk"])
    if d["sars"] > 0:
        x += int(np.random.uniform(-6, 6))
    m = d["m"]
    if m in ("kilic", "mizrak", "cift"):   # silah karakterin altında
        for j in range(2 if m == "cift" else 1):
            a = d["aci"] + j * math.pi
            uc = (int(x + math.cos(a) * (r + d["uzun"])), int(y + math.sin(a) * (r + d["uzun"])))
            bas = (int(x + math.cos(a) * r * 0.8), int(y + math.sin(a) * r * 0.8))
            kal = 10 if m == "mizrak" else 16
            cv2.line(img, bas, uc, (25, 25, 25), kal + 8, cv2.LINE_AA)
            cv2.line(img, bas, uc, (225, 225, 235), kal, cv2.LINE_AA)
            if m == "mizrak":
                cv2.circle(img, uc, 14, (40, 40, 200), -1, cv2.LINE_AA)
    if d["ulti"] > 0:
        cv2.circle(img, (x, y), r + 24, (60, 220, 255), 6, cv2.LINE_AA)
    cv2.circle(img, (x, y + 7), r, (25, 25, 25), -1, cv2.LINE_AA)
    cv2.circle(img, (x, y), r, renk, -1, cv2.LINE_AA)
    _portre_koy(img, k, x, y, r)
    cv2.circle(img, (x, y), r, (255, 255, 255) if d["sars"] > 0 else (20, 20, 20), 5, cv2.LINE_AA)
    if d["zehir"]:
        cv2.circle(img, (x, y), r + 8, (190, 70, 170), 3, cv2.LINE_AA)
    if d["yavas"] > 0:
        cv2.circle(img, (x, y), r + 4, (250, 220, 150), 4, cv2.LINE_AA)
    if m == "kalkan":
        cv2.ellipse(img, (x, y), (r + 34, r + 34), 0, math.degrees(d["kalkan"] - k["p"].get("yay", 1.3)),
                    math.degrees(d["kalkan"] + k["p"].get("yay", 1.3)), (235, 235, 235), 12, cv2.LINE_AA)
    if m == "lazer" and d["sarj"]:
        cv2.circle(img, (x, y), r + 14, renk, 5, cv2.LINE_AA)


def _hud(img, dovs, adlar, dil) -> None:
    """Retro dövüş oyunu üst paneli: iki portre, can barları, isimler."""
    import cv2
    for i, (d, ad) in enumerate(zip(dovs, adlar)):
        sag = i == 1
        px = W - 40 - 150 if sag else 40
        cv2.rectangle(img, (px - 6, 300), (px + 156, 462), (20, 20, 20), -1)
        cv2.rectangle(img, (px - 6, 300), (px + 156, 462), (40, 200, 255), 4)
        p = portre(d["k"], 144)
        alfa = p[:, :, 3:4] / 255.0
        zemin = np.full((144, 144, 3), tuple(int(c) for c in d["k"]["renk"]), np.uint8)
        img[309:453, px + 3:px + 147] = (zemin * (1 - alfa) + p[:, :, :3] * alfa).astype(np.uint8)
        bx0 = px + 170 if not sag else 40 + 170
        bx1 = W - 40 - 170 if not sag else px - 14
        if not sag:
            bx1 = W // 2 - 20
        else:
            bx0 = W // 2 + 20
        cv2.rectangle(img, (bx0, 330), (bx1, 380), (20, 20, 20), -1)
        oran = max(0.0, d["can"]) / max(1.0, d["can_max"])
        w = int((bx1 - bx0 - 6) * oran)
        renk = (40, 200, 60) if oran > 0.5 else (40, 200, 230) if oran > 0.25 else (40, 40, 230)
        if sag:
            cv2.rectangle(img, (bx1 - 3 - w, 333), (bx1 - 3, 377), renk, -1)
        else:
            cv2.rectangle(img, (bx0 + 3, 333), (bx0 + 3 + w, 377), renk, -1)
        cv2.rectangle(img, (bx0, 330), (bx1, 380), (240, 240, 240), 3)
        yz = f"{int(math.ceil(d['can']))}"
        g = cv2.getTextSize(yz, cv2.FONT_HERSHEY_DUPLEX, 1.0, 2)[0][0]
        cv2.putText(img, yz, ((bx0 + bx1) // 2 - g // 2, 368), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2,
                    cv2.LINE_AA)
        yet = d["k"].get("yetenek", ("", ""))[0 if dil == "tr" else 1].translate(_ASCII)   # OpenCV Türkçe harf çizemez
        gx = bx1 - cv2.getTextSize(yet, cv2.FONT_HERSHEY_DUPLEX, 0.8, 2)[0][0] if sag else bx0
        cv2.putText(img, yet, (gx, 420), cv2.FONT_HERSHEY_DUPLEX, 0.8, (60, 220, 255), 2, cv2.LINE_AA)


def _ciz(zemin, ulti_zemin, kare, adlar, ulti_aktif: bool, dil: str) -> np.ndarray:
    import cv2
    dovs, mermiler, alanlar, isinlar, minyonlar, yazilar, t = kare
    img = zemin.copy()
    if ulti_aktif:
        img[AY0:AY0 + AS, AX0:AX0 + AS] = ulti_zemin
    for z in alanlar:
        x, y, r = int(z["p"][0]), int(z["p"][1]), int(z["r"])
        if z["tur"] == "mayin":
            cv2.circle(img, (x, y), 16, (30, 30, 30), -1, cv2.LINE_AA)
            cv2.circle(img, (x, y), 6, (40, 40, 230) if int(t * 4) % 2 else (40, 40, 120), -1, cv2.LINE_AA)
        elif z["tur"] in ("bomba", "yildirim"):
            if z["tur"] == "bomba":
                cv2.circle(img, (x, y), 24, (30, 30, 30), -1, cv2.LINE_AA)
                cv2.circle(img, (x + 14, y - 20), 6, (40, 200, 255), -1, cv2.LINE_AA)
            cv2.circle(img, (x, y), r, (40, 40, 230) if z["tur"] == "bomba" else (60, 230, 255), 3, cv2.LINE_AA)
        elif z["tur"] == "patlama_gorsel":
            kat = img.copy()
            if z.get("simsek"):
                pts = [(x + int(np.random.uniform(-25, 25)), y - 400 + j * 80) for j in range(6)]
                for a_, b_ in zip(pts, pts[1:] + [(x, y)]):
                    cv2.line(kat, a_, b_, (120, 255, 255), 10, cv2.LINE_AA)
                cv2.circle(kat, (x, y), int(r * 0.8), (200, 255, 255), -1, cv2.LINE_AA)
            else:
                rr = int(r * (0.4 + 1.2 * min(1.0, z["yas"] / 0.25)))
                cv2.circle(kat, (x, y), rr, (40, 170, 255), -1, cv2.LINE_AA)
                cv2.circle(kat, (x, y), int(rr * 0.6), (90, 230, 255), -1, cv2.LINE_AA)
            a = max(0.0, 0.8 - z["yas"] * 1.7)
            img = cv2.addWeighted(kat, a, img, 1 - a, 0)
        elif z["tur"] == "ates":
            kat = img.copy()
            cv2.circle(kat, (x, y), r, (30, 110, 240), -1, cv2.LINE_AA)
            img = cv2.addWeighted(kat, 0.35, img, 0.65, 0)
        elif z["tur"] == "kara_delik":
            for j in range(6):
                aa = t * 3 + j
                cv2.ellipse(img, (x, y), (int(r * (1 - j / 7)), int(r * (1 - j / 7))), 0, math.degrees(aa),
                            math.degrees(aa) + 250, (120 + j * 20, 30, 90 + j * 20), 4, cv2.LINE_AA)
            cv2.circle(img, (x, y), int(r * 0.25), (0, 0, 0), -1, cv2.LINE_AA)
    for x_ in isinlar:
        a = max(0.0, 1 - x_["yas"] / 0.25)
        kat = img.copy()
        pa, pb = tuple(int(v) for v in x_["a"]), tuple(int(v) for v in x_["b"])
        cv2.line(kat, pa, pb, tuple(int(c) for c in x_["renk"]), int(x_["kalin"]), cv2.LINE_AA)
        cv2.line(kat, pa, pb, (255, 255, 255), max(2, int(x_["kalin"] * 0.4)), cv2.LINE_AA)
        img = cv2.addWeighted(kat, a, img, 1 - a, 0)
    for p, v, tur, r in mermiler:
        n = v / max(1e-6, float(np.linalg.norm(v)))
        x, y = int(p[0]), int(p[1])
        if tur == "ok":
            cv2.line(img, (int(x - n[0] * 46), int(y - n[1] * 46)), (x, y), (40, 70, 110), 6, cv2.LINE_AA)
            cv2.circle(img, (x, y), 6, (210, 210, 210), -1, cv2.LINE_AA)
        elif tur == "buz":
            cv2.circle(img, (x, y), int(r), (250, 220, 150), -1, cv2.LINE_AA)
            cv2.circle(img, (x, y), int(r), (255, 255, 255), 3, cv2.LINE_AA)
        elif tur == "ates":
            cv2.circle(img, (x, y), int(r * 1.3), (20, 60, 200), -1, cv2.LINE_AA)
            cv2.circle(img, (x, y), int(r), (30, 130, 250), -1, cv2.LINE_AA)
            cv2.circle(img, (x, y), int(r * 0.5), (120, 230, 255), -1, cv2.LINE_AA)
        else:
            aa = t * 18
            for j in (0, 1):
                bb = aa + j * math.pi / 2
                cv2.line(img, (int(x - math.cos(bb) * r), int(y - math.sin(bb) * r)),
                         (int(x + math.cos(bb) * r), int(y + math.sin(bb) * r)), (40, 120, 200), 8, cv2.LINE_AA)
    for p, r, sahip in minyonlar:
        renk = tuple(int(c) for c in dovs[sahip]["k"]["renk"])
        cv2.circle(img, (int(p[0]), int(p[1])), int(r), renk, -1, cv2.LINE_AA)
        cv2.circle(img, (int(p[0]), int(p[1])), int(r), (20, 20, 20), 3, cv2.LINE_AA)
    for d in dovs:
        _dovuscu(img, d)
    _hud(img, dovs, adlar, dil)
    for x, y, yazi, t0 in yazilar:
        yas = t - t0
        for kal, renk in ((7, (20, 20, 20)), (2, (60, 230, 255))):
            cv2.putText(img, yazi, (int(x) - 30, int(y - yas * 90)), cv2.FONT_HERSHEY_DUPLEX, 1.4, renk, kal,
                        cv2.LINE_AA)
    return img


def _ses(olaylar, sure: float, konusmalar) -> np.ndarray:
    sr = 48000
    ses = np.zeros(int((sure + 1) * sr), np.float32)

    def ekle(t, dalga, kat=1.0):
        i = int(t * sr)
        if 0 <= i < len(ses):
            ses[i:i + len(dalga)] += dalga[:len(ses) - i] * kat

    g = np.random.default_rng(1)
    tt = np.arange(int(0.12 * sr)) / sr
    vurus = (np.sin(2 * np.pi * 180 * tt) * np.exp(-tt * 35) + 0.3 * g.normal(0, 1, len(tt)) * np.exp(-tt * 60)
             ).astype(np.float32) * 0.35
    cin = (np.sin(2 * np.pi * 2200 * tt) * np.exp(-tt * 40)).astype(np.float32) * 0.2
    tp = np.arange(int(0.6 * sr)) / sr
    patlama = (g.normal(0, 1, len(tp)) * np.exp(-tp * 7)).astype(np.float32) * 0.45
    zap = (np.sin(2 * np.pi * (900 - 600 * tt / 0.12) * tt) * np.exp(-tt * 20)).astype(np.float32) * 0.25
    tu = np.arange(int(1.4 * sr)) / sr
    ulti = ((np.sin(2 * np.pi * 55 * tu) * 0.5 + np.sin(2 * np.pi * 110 * tu) * 0.3)
            * np.minimum(1, tu * 5) * np.exp(-tu * 1.2) * 0.6).astype(np.float32)
    for t, tur, _m, _i in olaylar:
        if tur in ("kilic", "savus"):
            ekle(t, cin)
            ekle(t, vurus, 0.7)
        elif tur == "lazer":
            ekle(t, zap, 1.3)
        elif tur in ("patlama", "simsek"):
            ekle(t, patlama)
        elif tur == "ulti":
            ekle(t, ulti)
        elif tur == "ko":
            ekle(t, patlama, 1.3)
        elif tur not in ("atis", "ani", "isinlan"):
            ekle(t, vurus, 0.8)
    for t, yol in konusmalar:
        try:
            ham = subprocess.run([arac("ffmpeg"), "-v", "error", "-i", str(yol), "-ac", "1", "-ar", str(sr),
                                  "-f", "f32le", "-"], capture_output=True, timeout=30,
                                 creationflags=_PENCERESIZ).stdout
            ekle(t, np.frombuffer(ham, np.float32) * 1.1)
        except Exception as e:  # noqa: BLE001
            log.debug("seslendirme eklenemedi: %r", e)
    ses = np.tanh(ses * 1.2) * 0.9
    return np.stack([ses, ses], axis=1)


# ================================================================ video
METIN = {
    "tr": {"etiket": "ARENA #{n}", "soru": "SENCE KİM KAZANIR?", "kazanan": "KAZANAN: {ad}!",
           "takip": "YORUMA YAZ: KİM KİMLE DÖVÜŞSÜN?", "ani": "ANİ ÖLÜM: HASAR x2", "ulti": "ULTİ: {ad}!",
           "tur": "TUR {i}/{n}", "ses_giris": "{a}, {b}'ya karşı! Sence kim kazanır?", "ses_son": "Kazanan {ad}!",
           "ses_seri": "{a}, üç rakibe karşı! Kaçını yenebilir?",
           "aciklama": "{a} vs {b} ⚔️ Sence kim kazandı? Bir sonraki dövüşü sen seç: yorumlara 'X vs Y' yaz 👇 "
                       "ARENA #{n} #simulation #battle #arena #satisfying",
           "seri_aciklama": "{a} 3 rakibe karşı ⚔️ Kaçını yendi? Bir sonraki dövüşü sen seç: yorumlara 'X vs Y' yaz 👇 "
                            "ARENA #{n} #simulation #battle #arena"},
    "en": {"etiket": "ARENA #{n}", "soru": "WHO WILL WIN?", "kazanan": "WINNER: {ad}!",
           "takip": "COMMENT: WHO SHOULD FIGHT NEXT?", "ani": "SUDDEN DEATH: DAMAGE x2", "ulti": "ULTIMATE: {ad}!",
           "tur": "ROUND {i}/{n}", "ses_giris": "{a} versus {b}! Who will win?", "ses_son": "{ad} wins!",
           "ses_seri": "{a} versus three opponents! How many can it beat?",
           "aciklama": "{a} vs {b} ⚔️ Who won? Pick the next fight: comment 'X vs Y' 👇 ARENA #{n} "
                       "#simulation #battle #arena #satisfying",
           "seri_aciklama": "{a} vs 3 opponents ⚔️ How many did it beat? Pick the next fight: comment 'X vs Y' 👇 "
                            "ARENA #{n} #simulation #battle #arena"},
}


def _ass(yol: Path, dil: str, bolum: int, bolumler: list, sure: float) -> None:
    from .kurgu import _ass_metin, _zaman
    m = METIN[dil]
    s = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "", "[V4+ Styles]",
         "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
         "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
         "MarginR, MarginV, Encoding",
         "Style: VS,Arial Black,80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,5,40,40,0,1",
         "Style: Buyuk,Arial Black,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,2,5,40,40,0,1",
         "Style: Etiket,Arial Black,40,&H00FFFFFF,&H00FFFFFF,&H003C1EE6,&H00000000,-1,0,0,0,100,100,0,0,3,10,0,7,0,0,0,1",
         "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    son = _zaman(sure + 1)
    s.append(f"Dialogue: 2,0:00:00.00,{son},Etiket,,0,0,0,,{{\\pos(40,60)}}{_ass_metin(m['etiket'].format(n=bolum))}")
    s.append(f"Dialogue: 4,0:00:00.20,0:00:03.50,Buyuk,,0,0,0,,{{\\pos(540,1620)\\fad(150,250)}}{_ass_metin(m['soru'])}")
    for bas, bitis, ad_a, ad_b, kaz, olaylar, tur_no, tur_say in bolumler:
        s.append(f"Dialogue: 3,{_zaman(bas)},{_zaman(bitis)},VS,,0,0,0,,{{\\pos(540,215)}}"
                 f"{_ass_metin(ad_a)} {{\\c&H0040D0FF&}}VS{{\\c&H00FFFFFF&}} {_ass_metin(ad_b)}")
        if tur_say > 1:
            s.append(f"Dialogue: 3,{_zaman(bas)},{_zaman(bitis)},Etiket,,0,0,0,,{{\\an9\\pos({W - 40},60)}}"
                     f"{_ass_metin(m['tur'].format(i=tur_no, n=tur_say))}")
        for t, tur, _x, i in olaylar:
            if tur == "ani":
                s.append(f"Dialogue: 5,{_zaman(bas + t)},{_zaman(bas + t + 2.5)},Buyuk,,0,0,0,,{{\\pos(540,1620)"
                         f"\\c&H003C3CFF&\\fscx50\\fscy50\\t(0,180,\\fscx105\\fscy105)}}{_ass_metin(m['ani'])}")
            if tur == "ulti" and i in (0, 1):
                s.append(f"Dialogue: 5,{_zaman(bas + t)},{_zaman(bas + t + 2.2)},Buyuk,,0,0,0,,{{\\pos(540,1620)"
                         f"\\c&H0040D0FF&\\fscx40\\fscy40\\t(0,200,\\fscx110\\fscy110)}}"
                         f"{_ass_metin(m['ulti'].format(ad=(ad_a, ad_b)[i]))}")
        s.append(f"Dialogue: 6,{_zaman(bitis)},{_zaman(bitis + 2.5)},VS,,0,0,0,,{{\\pos(540,215)\\fscx40\\fscy40"
                 f"\\t(0,200,\\fscx110\\fscy110)\\t(200,300,\\fscx100\\fscy100)\\c&H0040D0FF&}}"
                 f"{_ass_metin(m['kazanan'].format(ad=kaz))}")
    s.append(f"Dialogue: 6,{_zaman(max(0, sure - 2.6))},{son},Buyuk,,0,0,0,,{{\\pos(540,1620)\\fad(200,0)"
             f"\\c&H00B45AF0&}}{_ass_metin(m['takip'])}")
    yol.write_text("\n".join(s) + "\n", encoding="utf-8")


def _ad(k: dict, dil: str) -> str:
    return k.get(dil) or k.get("en") or k["id"].upper()


def arena_video(cikti: Path, dil: str, bolum: int, tohum: int | None = None, eslesme: tuple | None = None,
                seri: bool = False) -> dict:
    """1'e 1 (eslesme=(id_a, id_b)) ya da seri=True: ilk karakter arka arkaya 3 rakiple (canı taşınır, +25 iyileşir)."""
    tohum = bolum * 7919 + 17 if tohum is None else tohum
    rnd = np.random.default_rng(tohum)
    kd = kadro()
    ids = list(kd)
    a_id = eslesme[0] if eslesme else str(rnd.choice(ids))
    rakipler = list(eslesme[1:]) if eslesme else []
    if seri:
        havuz = [x for x in ids if x != a_id and x not in rakipler]
        rakipler = (rakipler + [str(x) for x in rnd.choice(havuz, 3, replace=False)])[:3]
    elif not rakipler:
        rakipler = [str(rnd.choice([x for x in ids if x != a_id]))]
    a = kd[a_id]
    tum_kare, bolumler, tum_olay = [], [], []
    t0, can_a, galibiyet = 0.0, None, 0
    for j, b_id in enumerate(rakipler):
        b = kd[b_id]
        kareler, olaylar, kazanan, bitis, canlar = dovus(a, b, tohum + j * 101, True, can_a,
                                                        en_uzun=40.0 if seri else 58.0)
        bolumler.append((t0, t0 + bitis, _ad(a, dil), _ad(b, dil), _ad((a, b)[kazanan], dil), olaylar, j + 1,
                         len(rakipler)))
        tum_kare += kareler
        tum_olay += [(t0 + t, tur, m_, i) for t, tur, m_, i in olaylar]
        t0 += len(kareler) / FPS
        if kazanan != 0:
            break
        galibiyet += 1
        can_a = min(a["can"], canlar[0] + 25)
    sure = len(tum_kare) / FPS
    m = METIN[dil]
    ad_a = _ad(a, dil)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        plan = [(0.3, m["ses_seri"].format(a=ad_a.capitalize()) if seri else
                 m["ses_giris"].format(a=ad_a.capitalize(), b=_ad(kd[rakipler[0]], dil).capitalize()))]
        for _b, bitis, _a, _bb, kaz, *_x in bolumler:
            plan.append((bitis + 0.3, m["ses_son"].format(ad=kaz.capitalize())))
        konusmalar = []
        for i, (t, metin) in enumerate(plan):
            yol = td / f"s{i}.mp3"
            if asyncio.run(_tts(metin, dil, yol)):
                konusmalar.append((t, yol))
        (td / "ses.raw").write_bytes(_ses(tum_olay, sure, konusmalar).astype(np.float32).tobytes())
        _ass(td / "yazi.ass", dil, bolum, bolumler, sure)
        cikti.parent.mkdir(parents=True, exist_ok=True)
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "ses.raw",
             "-vf", "ass=yazi.ass", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
             str(Path(cikti).resolve())],
            stdin=subprocess.PIPE, cwd=str(td), creationflags=_PENCERESIZ)
        zemin, uz = _zemin(), _ulti_zemin()
        for kare in tum_kare:
            dovs = kare[0]
            adlar = (ad_a, _ad(dovs[1]["k"], dil))
            ff.stdin.write(_ciz(zemin, uz, kare, adlar, any(d["ulti"] > 2.6 for d in dovs), dil).tobytes())
        ff.stdin.close()
        if ff.wait(1800) != 0:
            raise RuntimeError("arena videosu kaydedilemedi")
    rakip_adlari = [_ad(kd[x], dil) for x in rakipler]
    ac = (m["seri_aciklama"].format(a=ad_a, n=bolum) if seri else
          m["aciklama"].format(a=ad_a, b=rakip_adlari[0], n=bolum))
    return {"yol": cikti, "aciklama": ac, "adlar": [ad_a] + rakip_adlari, "ids": [a_id] + rakipler,
            "kazanan": bolumler[-1][4], "galibiyet": galibiyet, "seslendirme": len(konusmalar),
            "sure": round(sure, 1), "seri": seri}


# ================================================================ yorumlardan eşleşme
def _sade(x: str) -> str:
    x = x.lower().translate(str.maketrans("çğıöşüâİ", "cgiosuai"))
    return re.sub(r"[^a-z0-9 ]", " ", x)


def istek_bul(yorumlar: list[str]) -> list[tuple[tuple[str, str], int]]:
    """'kaze vs volt', 'TITAN VS HAWK' → [((id_a, id_b), kaç yorum), ...] çoktan aza."""
    from collections import Counter
    kd = kadro()
    adlar = sorted({(_sade(a).strip(), k["id"]) for k in kd.values() for a in (k["id"], k.get("tr", ""), k.get("en", ""))
                    if a}, key=lambda x: -len(x[0]))
    say: Counter = Counter()
    for y in yorumlar:
        parca = re.split(r"\bvs\b|\bversus\b|\bkarsi\b", _sade(y))
        if len(parca) < 2:
            continue
        sol, sag = " " + parca[0].strip()[-40:] + " ", " " + parca[1].strip()[:40] + " "
        a = next((i for ad, i in adlar if f" {ad} " in sol), None)
        b = next((i for ad, i in adlar if f" {ad} " in sag), None)
        if a and b and a != b:
            say[tuple(sorted((a, b)))] += 1
    return say.most_common()


# ================================================================ otomatik denge
def denge_ayarla(tur: int = 5, mac: int = 8, yaz: bool = True, tohum: int = 1) -> dict[str, float]:
    """Her karakterin canını kazanma oranı ~%50 olacak şekilde ayarla. Sonuç arena_denge.json'a yazılır."""
    from .arena_kadro import KADRO
    rnd = np.random.default_rng(tohum)
    can = {k["id"]: float(k.get("can", 100)) for k in KADRO}
    ids = list(can)
    for it in range(tur):
        kaz = {i: [] for i in ids}
        kd = {k["id"]: {**k, "can": can[k["id"]]} for k in KADRO}
        for i in ids:
            for j in range(mac):
                b = str(rnd.choice([x for x in ids if x != i]))
                x, y = (i, b) if j % 2 else (b, i)
                _k, _o, kazanan, _b, _c = dovus(kd[x], kd[y], int(rnd.integers(1_000_000_000)), kayit=False)
                kaz[i].append(1.0 if (x, y)[kazanan] == i else 0.0)
        for i in ids:
            oran = sum(kaz[i]) / len(kaz[i])
            can[i] = float(np.clip(can[i] * (1 + 0.6 * (0.5 - oran)), 40, 320))
        log.info("denge turu %d", it + 1)
    if yaz:
        DENGE_YOL.write_text(json.dumps({k: round(v, 1) for k, v in can.items()}, indent=1), encoding="utf-8")
    return can
