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
YUVARLAK = False                       # True: arena yuvarlak (yanardağ): kenar = AS/2 yarıçaplı çember
MERKEZ = np.array([AX0 + AS / 2, AY0 + AS / 2])


def cember_kesis(q, u) -> float:
    """q'dan u (birim) yönünde yuvarlak arenanın kenarına uzaklık."""
    w = np.asarray(q, float) - MERKEZ
    b = float(np.dot(w, u))
    c = float(np.dot(w, w)) - (AS / 2) ** 2
    return max(0.0, -b + math.sqrt(max(0.0, b * b - c)))


def _kenar_no(n) -> int:
    """Çember normaline en yakın kare kenarı (0 sol, 1 sağ, 2 üst, 3 alt) — çizim/diken yönü için."""
    if abs(n[0]) >= abs(n[1]):
        return 0 if n[0] < 0 else 1
    return 2 if n[1] < 0 else 3
R0 = 60
HIZ = 520.0
HASAR_KAT = 0.52                        # dövüşler ~35-60 sn sürsün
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
ANI_KOVALA = 1.6       # ani ölümde rakibe dönme hızı (rad/sn), 6 sn'de bu değere çıkar
PENCERE_HASAR = 0.22   # 0.4 sn'de en çok bu kadar can gider (ani "canı varken öldü" kopmaları olmasın)
FFA_CAN = 1.0     # Yusuf: 4'lü kapışma 60-80 sn de olabilir (369'daki %70 geri alındı)


class Dovus:
    def _ani_kat(self) -> float:
        """Ani ölüm: hasar x2, uzadıkça x3 (maç süreye kalmasın)."""
        return 2.0 if self.t - self.ani_t < 9 else 3.0

    def __init__(self, a: dict, b: dict, rnd: random.Random, can_a=None, can_b=None, kayit=True, ani_t=44.0, ekler=None):
        self.rnd, self.kayit, self.ani_t = rnd, kayit, ani_t
        self.gorsel = random.Random(7)   # sadece görsel rastgelelik: kayıtlı/kayıtsız simülasyon AYNI sonucu versin
        self.f = [self._yeni(a, 0.27, 0.3, can_a), self._yeni(b, 0.73, 0.7, can_b)]
        for j, k in enumerate(ekler or []):     # herkes aynı anda (3-4 kişilik kapışma): diğer köşelerden girer
            fx, fy = ((0.73, 0.3), (0.27, 0.7), (0.5, 0.14), (0.5, 0.86))[j]
            self.f.append(self._yeni(k, fx, fy, None))
        self.ffa = len(self.f) > 2
        if self.ffa:     # kalabalıkta herkesin canı %70: maç reels süresine (30-45 sn) sığsın
            for d in self.f:
                d["can"] *= FFA_CAN
                d["maxcan"] *= FFA_CAN
        for j, d in enumerate(self.f):
            d["elendi"], d["elim_t"], d["hedef_i"], d["hedef_t"] = False, -9.0, (1 - j if j < 2 else 0), -9.0
        self.mermi, self.alan, self.isin, self.minyon = [], [], [], []
        self.diken, self.engel, self.tren = [], [], []
        self.ray = [[] for _ in self.f]          # her sahibin rayları: [{"yol": [noktalar], "t": doğduğu an}]
        self.ag = []                 # örümcek ağı şeritleri (duvardan duvara)
        self.fx = []                 # kısa görsel olaylar (POW!, dil darbesi, ışınlanma parlaması...)
        self.leke = []               # zemindeki kalıcı izler (çatlak, yanık)
        self.asinma = []             # lazerin aşındırdığı duvar noktaları (çarpana hasar verir)
        self.yunus = []              # Aquaman'in çağırdığı dev yunuslar
        self.gocuk = []              # ağır darbeyle duvara çarpınca duvarda kalan göçükler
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
             "durum": [], "vur": 0.0, "kacis": 0.0, "kopyaladi": False, "goz": 0.0, "guc": 1.0, "ors_t": -9.0, "atis_t": -9.0,
             "hava": 0.0, "hava_top": 1.0, "hava_a": None, "hava_b": None, "gokte": 0.0, "inis_s": None,
             "bag": 0.0, "dur": 0.0, "kos": 0.0, "duvar_n": 0, "yumruk_t": -9.0, "araba": 0.0, "araba_oldu": False,
             "dokunulmaz": 0.0, "gok_oldu": False, "isinlan_t": -9.0, "carp_t": -9.0, "carp_eksen": 0,
             "ogren_n": 0, "kanama": 0.0, "kanama_k": 0, "kanama_t": 0.0, "vahsi": False, "girdap": 0.0, "girdap_oldu": False,
             "harley": 0.0, "harley_aci": 0.0, "harley_bek": 0.0, "donus": 0.0, "donus_k": None, "asil_saldiri": None,
             "son_oyun": False, "dirildi": False, "versiyon": 1, "insan": 0.0, "zirh_oldu": False, "zirh2": None,
             "poz": "", "poz_t": -9.0, "tut": 0.0, "tutan": -1, "firlat_hasar": 0.0, "yalvar": 0.0, "yalvar_oldu": False,
             "yanma": 0.0, "yanma_t": 0.0, "yanma_k": 0, "form2": 0.0, "kabarcik": 0.0, "sus": 0.0}
        for s in d["saldiri"]:
            d["durum"].append({"bek": s.get("ilk", self.rnd.uniform(0.4, 1.2)), "aci": self.rnd.uniform(0, 6.28),
                               "uzun": float(s.get("uzun", 0)), "sayi": float(s.get("sayi", 1)),
                               "sarjor": s.get("sarjor", 0), "sayac": None, "hedef": None, "vur": 0.0})
        return d

    # ---------------------------------------------------- çok kişilik (herkes herkese) hedefleme
    def _canli(self) -> list[int]:
        return [j for j, d in enumerate(self.f) if not d["elendi"]]

    def _yakin(self, p, haric: int) -> int:
        """p noktasına en yakın, elenmemiş, haric dışındaki dövüşçü. 1'e 1'de hep karşı taraf."""
        if not self.ffa:
            return 1 - haric
        en, en_d = haric, 1e18
        for j, d in enumerate(self.f):
            if j == haric or d["elendi"]:
                continue
            dd = float(np.sum((d["p"] - p) ** 2))
            if dd < en_d:
                en, en_d = j, dd
        return en

    def _rk(self, i: int) -> int:
        """i'nin şu anki rakibi (1'e 1'de karşı taraf; kalabalıkta seçtiği hedef)."""
        if not self.ffa:
            return 1 - i
        h = self.f[i]["hedef_i"]
        if h == i or self.f[h]["elendi"]:
            h = self._yakin(self.f[i]["p"], i)
            self.f[i]["hedef_i"] = h
        return h

    def _hedef_guncelle(self) -> None:
        olen = {j for j, d in enumerate(self.f) if d["elendi"]}
        if olen:      # elenenin arenada kalan kara delik, mermi, klon, ray vb. şeyleri de kaybolur
            for ad in ("mermi", "alan", "minyon", "tren", "ag", "yunus", "diken", "asinma", "isin"):
                liste = getattr(self, ad)
                if any(isinstance(x, dict) and x.get("sahip") in olen for x in liste):
                    setattr(self, ad, [x for x in liste if not (isinstance(x, dict) and x.get("sahip") in olen)])
            for j in olen:
                if j < len(self.ray):
                    self.ray[j] = []
        for i, d in enumerate(self.f):
            if d["elendi"]:
                continue
            h = d["hedef_i"]
            if h == i or self.f[h]["elendi"] or self.t - d["hedef_t"] > 2.0:
                yeni = self._yakin(d["p"], i)
                if h != i and not self.f[h]["elendi"] and yeni != h and \
                        np.linalg.norm(self.f[yeni]["p"] - d["p"]) > 0.75 * np.linalg.norm(self.f[h]["p"] - d["p"]):
                    yeni = h      # yeni aday belirgin şekilde yakın değilse hedef değiştirme (sürekli dönüp durmasın)
                d["hedef_i"], d["hedef_t"] = yeni, self.t

    def _ciftler(self) -> list[tuple[int, int]]:
        if not self.ffa:
            return [(0, 1)]
        c = self._canli()
        return [(c[x], c[y]) for x in range(len(c)) for y in range(x + 1, len(c))]

    # ---------------------------------------------------- hasar / evre
    def carpan(self, d) -> float:
        ev = d["k"].get("evreler") or []
        m = ev[d["evre"]].get("carpan", 1.0) if ev else 1.0
        if d["ulti"] > 0:
            m *= 1.6
        m *= d.get("guc", 1.0)
        pas = d["k"].get("pasif", {})
        if pas.get("direnis") and d["can"] < 0.3 * d["maxcan"]:
            m *= 1.5
        if pas.get("ofke") and d["can"] < 0.35 * d["maxcan"]:
            m *= 1 + pas["ofke"]
        return m

    def hasar(self, i, miktar, tur, kaynak=None) -> float:
        if self.kazanan is not None or miktar <= 0:
            return 0.0
        d = self.f[i]
        if d["elendi"]:
            return 0.0
        if self._havada(d) or d["dokunulmaz"] > 0:
            return 0.0
        pas_d = d["k"].get("pasif", {})
        if d.get("parry", 0) > 0 and kaynak is not None and kaynak != i:   # eskrimci savunma duruşunda: darbeyi kılıcıyla karşılar
            d["parry"], d["parry_karsi"] = 0.0, kaynak
            return 0.0
        if d.get("ay_evre") == 0 and kaynak is not None and self.rnd.random() < 0.5:   # ay topu yeni ayda: karanlıkta görünmez, darbe ıskalar
            if self.kayit:
                self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, "MISS", self.t, "iyi"])
            return 0.0
        if pas_d.get("kacinma") and kaynak is not None and self.rnd.random() < pas_d["kacinma"]:   # Flash: çok hızlı, ıskalar
            if self.kayit:
                self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, "MISS", self.t, "iyi"])
            return 0.0
        s = self.f[kaynak] if kaynak is not None else None
        m = miktar * HASAR_KAT * (self._ani_kat() if self.ani else 1)
        if s is not None:
            m *= self.carpan(s)
            if s.get("ay_evre") == 2:          # ay topu dolunayda: vuruşları güçlenir
                m *= 1.6
            sp_ = s["k"].get("pasif", {})
            krit = sp_.get("kritik", 0) + min(0.45, s["ogren_n"] * sp_.get("ogren", 0))   # Superman: zayıf noktayı ÖĞRENİR
            s["ogren_n"] += 1 if sp_.get("ogren") else 0
            if self.rnd.random() < krit:
                m *= 2
                tur += "!"
        pas = d["k"].get("pasif", {})
        m = m * (1 - pas.get("zirh", 0)) / max(0.3, d["k"].get("dayan", 1.0))
        if d.get("bukalemun_mavi", 0) > 0:  # bukalemun mavi renkteyken pullar sertleşir
            m *= 0.55
        if d.get("kirpi_diken", 0) > 0:     # kirpi top top olmuşken: dikenler darbeyi yarıya indirir, vurana da batar
            m *= 0.5
            if kaynak is not None and kaynak != i and tur != "diken" and self.t - d.get("diken_t", -9.0) > 0.25:
                d["diken_t"] = self.t
                self.hasar(kaynak, 2.5, "diken", i)
        if d.get("halter_zirh", 0) > 0:     # halterci ağırlığı kaldırırken kaskatı: darbelerin yarısı işlemez
            m *= 0.5
        if d.get("cam_kalkan", 0) > 0:     # camcı: üflediği cam fanus darbeyi önce kendisi yer
            emil_ = min(m, d["cam_kalkan"])
            d["cam_kalkan"] -= emil_
            m -= emil_
            if d["cam_kalkan"] <= 0:
                d["cam_kirildi"] = True
            if m <= 0:
                return 0.0
        if pas.get("direnis") and d["can"] < 0.3 * d["maxcan"]:
            m *= 0.6
        if pas.get("sunger"):          # sünger: darbenin bir kısmını emer, içinde biriktirir
            d["emilen"] = d.get("emilen", 0.0) + m * pas["sunger"]
            m *= 1 - pas["sunger"]
        if d["insan"] > 0:     # zırhsız insan formu: daha çok hasar alır
            m *= 1.6
        m = min(m, 0.35 * d["maxcan"])      # tek vuruş canın %35'inden fazla götürmesin (absürt sayılar olmasın)
        # Yusuf: "canı varken öldü" görünmesin: aynı anda gelen çok vuruş (patlama + mermi + ışın) 0.4 sn içinde
        # canın en çok %22'sini götürür; can barı her zaman göz önünde azalarak biter
        if self.t - d.get("pen_t", -9.0) > 0.4:
            d["pen_t"], d["pen_h"] = self.t, 0.0
        m = min(m, max(0.0, PENCERE_HASAR * d["maxcan"] - d.get("pen_h", 0.0)))
        d["pen_h"] = d.get("pen_h", 0.0) + m
        m = round(m, 1)
        if m <= 0:
            return 0.0
        d["can"] = max(0.0, d["can"] - m)
        d["sars"] = 0.2
        if m >= 7:
            d["savrul_t"] = self.t
        if self.kayit:
            onceki = next((y for y in reversed(self.yazi) if self.t - y[3] < 0.25 and y[4] != "iyi"
                           and abs(y[1] - (d["p"][1] - d["r"] - 14)) < 70 and abs(y[0] - d["p"][0]) < 80
                           and str(y[2]).startswith("-")), None)
            if onceki is not None:      # aynı anda gelen vuruşlar tek sayıda toplanır (üst üste binmesin)
                try:
                    onceki[2] = f"-{round(float(onceki[2][1:]) + m, 1):g}"
                    onceki[3] = self.t
                    onceki[4] = onceki[4] or tur.endswith("!")
                except ValueError:
                    onceki = None
            if onceki is None:
                self.yazi.append([d["p"][0] + self.gorsel.uniform(-35, 35), d["p"][1] - d["r"] - 14, f"-{m:g}", self.t,
                                  tur.endswith("!")])
        self.olay.append((self.t, tur.rstrip("!"), m, i))
        if s is not None:
            s["verilen"] += m
            sp = s["k"].get("pasif", {})
            if sp.get("vampir"):
                s["can"] = min(s["maxcan"], s["can"] + m * sp["vampir"])
            if s["vahsi"]:      # Wolverine vahşi: vurduğundan can çalar
                s["can"] = min(s["maxcan"], s["can"] + m * 0.4)
            ev = s["k"].get("evreler") or []
            while s["evre"] + 1 < len(ev) and s["verilen"] >= ev[s["evre"] + 1]["esik"]:
                s["evre"] += 1
                s["evre_t"] = self.t
                self.olay.append((self.t, "evre", s["evre"], kaynak))
        if s is not None and s["k"].get("pasif", {}).get("yanki") and not tur.startswith("alan_yanki"):
            # yankı topu: her vuruşu yarım saniye sonra aynı yerde yankılanır (yarı güçte)
            self.alan.append({"p": d["p"].copy(), "r": 70, "gecikme": 0.5, "hasar": miktar * s["k"]["pasif"]["yanki"],
                              "sahip": kaynak, "tur": "gecikmeli", "sekil": "yanki", "etki": "", "yas": 0.0})
        if d.get("ruhbag_t", -9.0) > self.t and not tur.startswith("ruhbag"):   # ruh bağı: aldığı hasarın bir kısmı rakibe geçer
            oi_ = self._rk(i)
            if not self.f[oi_]["elendi"]:
                self.hasar(oi_, round(m * d.get("ruhbag_oran", 0.5), 1), "ruhbag", i)
        if pas.get("diken") and s is not None and not tur.startswith("diken"):
            self.hasar(kaynak, round(m * pas["diken"], 1), "diken", i)
        if pas.get("kirilgan") and m >= 3 and self.t - d.get("cam_t", -9.0) > pas.get("kirilgan_bek", 1.2):
            d["cam_t"] = self.t                  # cam top: vurulunca etrafa keskin cam kırıkları saçar
            a0 = self.rnd.uniform(0, 2 * math.pi)
            for j in range(pas["kirilgan"]):
                a_ = a0 + j * 2 * math.pi / pas["kirilgan"]
                self.mermi.append({"p": d["p"].copy(), "v": np.array([math.cos(a_), math.sin(a_)]) * 1150, "r": 10,
                                   "hasar": pas.get("cam_hasar", 3), "sahip": i, "sekil": "cam", "etki": "", "geri": False,
                                   "sekme": 0, "omur": 0.0, "renk": d["k"]["renk"], "kaynak": {}, "s": {}})
            self.olay.append((self.t, "kirilma", 0, i))
            if self.kayit:
                self._fx("yazi", p=d["p"].copy(), yazi="SHATTER!")
        if pas.get("kacis") and d["kacis"] <= 0 and d["can"] > 0:   # ışınlanma değil: yana hızlı atılma
            d["kacis"] = 3.0
            if s is not None:
                y = self._yon(s["p"], d["p"])
                sg = 1 if self.rnd.random() < 0.5 else -1
                d["v"] = np.array([-y[1] * sg, y[0] * sg]) * 0.8 + y * 0.2
                d["v"] = d["v"] / max(1e-6, float(np.linalg.norm(d["v"])))
            d["kos"] = 0.45
            self.olay.append((self.t, "kacis", 0, i))
        zd = next((x for x in d["saldiri"] if x["t"] == "zirh_degis"), None)
        if zd and not d["zirh_oldu"] and 0 < d["can"] < zd.get("esik", 0.5) * d["maxcan"]:   # Iron Man: zırh değiştirir
            d["zirh_oldu"] = True
            d["dur"] = d["insan"] = zd.get("sure", 1.4)
            d["zirh2"] = zd
            d["donus_k"] = {"ad": "TONY STARK", "gor": zd["insan_gor"]}
            d["donus"] = 0.0
            self.olay.append((self.t, "zirh_cikar", 0, i))
        if not d["ulti_oldu"] and 0 < d["can"] < 0.3 * d["maxcan"]:
            d["ulti_oldu"] = True
            if d["k"].get("ulti"):
                d["ulti"] = 4.0
                self.olay.append((self.t, "ulti", 0, i))
            if any(x["t"] == "yalvar" for x in d["saldiri"]) and not d["yalvar_oldu"]:    # Homelander: yalvarır...
                d["yalvar_oldu"], d["yalvar"] = True, 1.6
                d["dur"], d["dokunulmaz"] = 1.6, 1.6
                self._fx("yazi", p=d["p"].copy(), yazi="PLEASE... I'M SORRY!", i=i)
                self.olay.append((self.t, "yalvar", 0, i))
            if any(x["t"] == "girdap" for x in d["saldiri"]) and not d["girdap_oldu"]:   # Superman: ortaya dönerek çeker
                d["girdap_oldu"], d["girdap"] = True, 1.8
                self.olay.append((self.t, "girdap", 0, i))
            if any(x["t"] == "son_oyun" for x in d["saldiri"]) and not d["son_oyun"]:     # Loki: 6'lı klon oyunu
                d["son_oyun"] = True
                self._loki_son_oyun(i)
            araba = next((x for x in d["saldiri"] if x["t"] == "araba"), None)
            if araba and not d["araba_oldu"]:     # Batman: 1 sn durur (hasar almaz), arabasını çağırır
                d["araba_oldu"] = True
                d["dur"], d["dokunulmaz"] = 1.0, 1.0 + araba.get("sure", 3.5)
                d["araba"] = 1.0 + araba.get("sure", 3.5)
                self.olay.append((self.t, "araba", 0, i))
        if d["can"] <= 0 and self.kazanan is None and d["k"].get("dirilis") and not d["dirildi"]:   # Deadpool: 1 kez dirilir
            dr = d["k"]["dirilis"]
            d["dirildi"], d["versiyon"] = True, 2
            d["can"] = d["maxcan"] * dr.get("can_oran", 0.7)
            d["saldiri"] = [dict(x) for x in dr["saldiri"]]
            d["durum"] = [self._st(x) for x in d["saldiri"]]
            d["dokunulmaz"] = 1.2
            self.olay.append((self.t, "dirilis", 0, i))
            self._fx("pow", p=d["p"].copy(), yazi="2.0!")
            return m
        if d["can"] <= 0 and self.kazanan is None and self.ffa:     # kalabalık: elenir, son kalan kazanır
            d["elendi"], d["elim_t"] = True, self.t
            d["tut"], d["bag"] = 0.0, 0.0
            self.olay.append((self.t, "elendi", 0, i))
            canli = self._canli()
            if len(canli) == 1:
                self.kazanan, self.bitis = canli[0], self.t
                self.olay.append((self.t, "ko", 0, canli[0]))
            return m
        if d["can"] <= 0 and self.kazanan is None:
            self.kazanan, self.bitis = self._rk(i), self.t
            self.olay.append((self.t, "ko", 0, self._rk(i)))
        return m

    # ---------------------------------------------------- yardımcılar
    @staticmethod
    def _havada(d) -> bool:
        return d["hava"] > 0 or d["gokte"] > 0

    def _fx(self, tur, **kw):
        if self.kayit:
            self.fx.append({"tur": tur, "t": self.t, **kw})

    def _leke(self, p, tur, r=80):
        if self.kayit:
            self.leke.append({"p": np.array(p, float), "tur": tur, "r": r, "t": self.t, "tohum": self.gorsel.randrange(10 ** 6)})
            self.leke = self.leke[-24:]

    def _duvar_kesis(self, q, aci):
        """q noktasından geçen, aci yönündeki doğrunun arena kenarlarını kestiği iki nokta."""
        u = np.array([math.cos(aci), math.sin(aci)])
        ts = []
        for k in (0, 1):
            if abs(u[k]) > 1e-6:
                for sinir in ((AX0, AX0 + AS) if k == 0 else (AY0, AY0 + AS)):
                    ts.append((sinir - q[k]) / u[k])
        on = min((t for t in ts if t > 0), default=0.0)      # nokta tam kenardaysa bir taraf boş kalabilir
        arka = max((t for t in ts if t < 0), default=0.0)
        if YUVARLAK:
            on, arka = cember_kesis(q, u), -cember_kesis(q, -u)
        return self._kirp(q + u * arka, 1), self._kirp(q + u * on, 1)

    def _inis(self, i):
        """Zıplama / gökten iniş: yere çarpar, şok dalgası + çatlak."""
        d, o = self.f[i], self.f[self._rk(i)]
        s = d["inis_s"] or {}
        if s.get("t") == "trambolin":    # trambolinden fırlatılan: yere küt diye düşer
            d["inis_s"] = None
            self.hasar(i, s.get("hasar", 9), "dusus", s.get("sahip"))
            d["donuk"] = max(d["donuk"], 0.35)
            self.olay.append((self.t, "inis", 0, i))
            return
        r = s.get("r", 170)
        self._leke(d["p"], "catlak", r)
        self.alan.append({"p": d["p"].copy(), "r": r, "hasar": 0, "sahip": i, "tur": "patlama", "sekil": "inis", "yas": 0.0})
        if float(np.linalg.norm(o["p"] - d["p"])) < r + o["r"]:
            self.hasar(self._rk(i), s.get("hasar", 12), "inis", i)
            o["v"] = self._yon(d["p"], o["p"])
            o["kos"] = 0.3
        self.olay.append((self.t, "inis", 0, i))
        if s.get("t") == "l_atla" and float(np.linalg.norm(o["p"] - d["p"])) < r + o["r"]:   # at şövalyesi: tam üstüne indi
            o["donuk"] = max(o["donuk"], s.get("sersem", 0.4))
            self._fx("pow", p=o["p"].copy(), yazi="CHECK!")
            self.olay.append((self.t, "sah", 0, i))
        if s.get("t") == "kazi":         # köstebek: toprak fışkırır, rakip havaya savrulur
            self._leke(d["p"], "catlak", r * 0.8)
            if float(np.linalg.norm(o["p"] - d["p"])) < r + o["r"]:
                o["donuk"] = max(o["donuk"], 0.4)
            self._fx("yazi", p=d["p"].copy(), yazi="POP!")
        if s.get("t") == "gok_inis":     # Thor: iner inmez gökten 3-5 yıldırım
            n = s.get("adet", 4)
            for j in range(n):
                hedef = (o["p"] + o["v"] * o["hiz"] * 0.3) if j == 0 else self._rastgele_nokta(80)
                self.alan.append({"p": self._kirp(hedef, 40), "r": s.get("r_simsek", 105), "gecikme": 0.25 + j * 0.3,
                                  "hasar": s.get("hasar_simsek", 7), "sahip": i, "tur": "gecikmeli", "sekil": "yildirim",
                                  "etki": "", "yas": 0.0})

    def _st(self, s):
        return {"bek": s.get("ilk", self.rnd.uniform(0.4, 1.2)), "aci": self.rnd.uniform(0, 6.28), "uzun": float(s.get("uzun", 0)),
                "sayi": float(s.get("sayi", 1)), "sarjor": s.get("sarjor", 0), "sayac": None, "hedef": None, "vur": 0.0}

    def _loki_son_oyun(self, i):
        d = self.f[i]
        m = np.array([AX0 + AS / 2, AY0 + AS / 2])
        baslangic = self.rnd.uniform(0, 2 * math.pi)
        noktalar = [m + np.array([math.cos(baslangic + j * math.pi / 3), math.sin(baslangic + j * math.pi / 3)]) * 300
                    for j in range(6)]
        kendi = self.rnd.randrange(6)
        eski = d["p"].copy()
        d["p"] = noktalar[kendi].copy()
        self._fx("isinlan", a=eski, b=d["p"].copy(), renk=d["k"]["renk"])
        for j, q in enumerate(noktalar):
            if j == kendi:
                continue
            a = self.rnd.uniform(0, 6.28)
            self.minyon.append({"p": q.copy(), "v": np.array([math.cos(a), math.sin(a)]) * 650, "r": d["r"] * 0.55,
                                "hasar": 4, "sahip": i, "bek": 0.3, "can": 3, "sekil": "klon", "omur": 4.5})
            self._fx("isinlan", a=m.copy(), b=q.copy(), renk=d["k"]["renk"])
        self.olay.append((self.t, "son_oyun", 0, i))

    def _yon(self, a, b):
        v = b - a
        return v / max(1e-6, float(np.linalg.norm(v)))

    @staticmethod
    def _seg(a, b, c, r) -> bool:
        ab = b - a
        t = float(np.clip(np.dot(c - a, ab) / max(1e-6, float(np.dot(ab, ab))), 0, 1))
        return float(np.linalg.norm(a + ab * t - c)) <= r

    def _rastgele_nokta(self, pay=40):
        if YUVARLAK:
            a, u = self.rnd.uniform(0, 2 * math.pi), math.sqrt(self.rnd.uniform(0, 1))
            return MERKEZ + np.array([math.cos(a), math.sin(a)]) * u * (AS / 2 - pay)
        return np.array([self.rnd.uniform(AX0 + pay, AX0 + AS - pay), self.rnd.uniform(AY0 + pay, AY0 + AS - pay)])

    def _kirp(self, p, pay=25):
        if YUVARLAK:
            w = np.asarray(p, float) - MERKEZ
            uz = float(np.linalg.norm(w))
            return MERKEZ + w * min(1.0, (AS / 2 - pay) / max(uz, 1e-6))
        return np.clip(p, (AX0 + pay, AY0 + pay), (AX0 + AS - pay, AY0 + AS - pay))

    # ---------------------------------------------------- adım
    def adim(self, dt: float) -> None:
        self.t += dt
        if not self.ani and self.t >= self.ani_t:
            self.ani = True
            self.olay.append((self.t, "ani", 0, -1))
        if self.ani and not getattr(self, "_ani3", False) and self.t - self.ani_t >= 9 and self.kazanan is None:
            self._ani3 = True
            self.olay.append((self.t, "ani3", 0, -1))
        self.zaman_dur = max(0.0, self.zaman_dur - dt)
        if self.kazanan is not None:
            return
        if self.ffa:
            self._hedef_guncelle()
        f = self.f
        for i, d in enumerate(f):
            if d["elendi"]:
                continue
            o = f[self._rk(i)]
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
                    self.hasar(i, 0.8 * d["zehir"], "zehir", self._rk(i))
            if d["yanma"] > 0:      # yanma (kor bıçaklar): her 0.5 sn hasar
                d["yanma"] -= dt
                d["yanma_t"] -= dt
                if d["yanma_t"] <= 0:
                    d["yanma_t"] = 0.5
                    self.hasar(i, 1.2, "yanma", d["yanma_k"])
            d["form2"] = max(0.0, d["form2"] - dt)
            d["kabarcik"] = max(0.0, d["kabarcik"] - dt)
            d["sus"] = max(0.0, d["sus"] - dt)
            if d["kanama"] > 0:     # kanama: her 0.5 sn hasar
                d["kanama"] -= dt
                d["kanama_t"] -= dt
                if d["kanama_t"] <= 0:
                    d["kanama_t"] = 0.5
                    self.hasar(i, 1.3, "kanama", d["kanama_k"])
            d["vahsi"] = bool(d["k"].get("pasif", {}).get("vahsi")) and d["can"] < 0.25 * d["maxcan"]
            if d["donus"] > 0:      # Loki dönüşümü bitti mi
                d["donus"] -= dt
                if d["donus"] <= 0 and d["asil_saldiri"] is not None:
                    d["saldiri"], d["durum"] = d["asil_saldiri"]
                    d["asil_saldiri"], d["donus_k"] = None, None
                    self.olay.append((self.t, "donus_bitti", 0, i))
            if d["yalvar"] > 0:
                d["yalvar"] -= dt
                if d["yalvar"] <= 0:   # ...sonra öfkeyle güçlenir
                    d["guc"] *= 1.7
                    d["hiz"] *= 1.25
                    self._fx("pow", p=d["p"].copy(), yazi="I CAN DO WHATEVER I WANT!")
                    self.olay.append((self.t, "ulti", 0, i))
                    d["ulti"] = 5.0
            if d["tutan"] >= 0:    # tutulmuş: tutanın önünde taşınır
                tu = self.f[d["tutan"]]
                if tu["tut"] > 0:
                    d["p"] = tu["p"] + self._yon(tu["p"], d["p"]) * (tu["r"] + d["r"] * 0.7)
                    continue
                d["tutan"] = -1
            if d["insan"] > 0:     # insan formu bitti: yeni (siyah) zırhı giyer
                d["insan"] -= dt
                if d["insan"] <= 0 and d["zirh2"]:
                    zd = d["zirh2"]
                    d["saldiri"] = [dict(x) for x in zd["saldiri"]]
                    d["durum"] = [self._st(x) | {"bek": 0.3} for x in d["saldiri"]]
                    d["donus_k"] = {"ad": zd.get("ad", "MARK II"), "gor": zd["gor"]}
                    d["dokunulmaz"] = 0.6
                    self._fx("pow", p=d["p"].copy(), yazi=zd.get("ad", "SUIT UP!"))
                    self.olay.append((self.t, "zirh_giy", 0, i))
            if d["donuk"] > 0:     # zaman durdu / dondu: hareket ve saldırı yok
                continue
            for k in ("dur", "kos", "bag", "dokunulmaz"):
                d[k] = max(0.0, d[k] - dt)
            if d["tut"] > 0:
                d["tut"] = max(0.0, d["tut"] - dt)
                if d["tut"] <= 0 and o["tutan"] == i:      # duvara fırlat!
                    duvarlar = [(o["p"][0] - AX0, np.array([-1.0, 0])), (AX0 + AS - o["p"][0], np.array([1.0, 0])),
                                (o["p"][1] - AY0, np.array([0, -1.0])), (AY0 + AS - o["p"][1], np.array([0, 1.0]))]
                    yon = min(duvarlar, key=lambda z: z[0])[1]
                    o["tutan"] = -1
                    o["v"] = yon + np.array([self.rnd.uniform(-0.2, 0.2), self.rnd.uniform(-0.2, 0.2)])
                    o["v"] /= float(np.linalg.norm(o["v"]))
                    o["kos"], o["savrul_t"] = 0.8, self.t
                    o["firlat_hasar"] = d.get("firlat_hasar_s", 9)
                    self.olay.append((self.t, "firlat", 0, i))
            if d["hava"] > 0:      # zıplıyor: parabolik uçuş, çarpışma yok
                d["hava"] = max(0.0, d["hava"] - dt)
                u = 1 - d["hava"] / d["hava_top"]
                if d.get("hava_c") is not None:     # L biçiminde sıçrayış: önce uzun kol, sonra kısa kol
                    d["p"] = (d["hava_a"] + (d["hava_c"] - d["hava_a"]) * (u / 0.62)) if u < 0.62 else \
                        (d["hava_c"] + (d["hava_b"] - d["hava_c"]) * ((u - 0.62) / 0.38))
                else:
                    d["p"] = d["hava_a"] + (d["hava_b"] - d["hava_a"]) * u
                if d["hava"] <= 0:
                    d["hava_c"] = None
                    self._inis(i)
                continue
            if d["gokte"] > 0:     # gökyüzünde (görünmez), sonra hedefe iner
                d["gokte"] = max(0.0, d["gokte"] - dt)
                if d["gokte"] <= 0:
                    d["p"] = d["hava_b"].copy()
                    self._inis(i)
                continue
            if d["girdap"] > 0:    # Superman: ortaya hızla döner, rakibi ortaya çeker; sonunda ortadakine dev yumruk
                d["girdap"] = max(0.0, d["girdap"] - dt)
                merkez = np.array([AX0 + AS / 2, AY0 + AS / 2])
                d["p"] = d["p"] + (merkez - d["p"]) * min(1.0, 6 * dt)
                if not self._havada(o):
                    fark = merkez - o["p"]
                    uz = float(np.linalg.norm(fark))
                    teget = np.array([-fark[1], fark[0]]) / max(uz, 1e-6)
                    o["p"] = self._kirp(o["p"] + (fark / max(uz, 1e-6) * min(uz, 520 * dt)) + teget * 260 * dt, o["r"])
                if d["girdap"] <= 0:
                    if float(np.linalg.norm(o["p"] - d["p"])) < 260:
                        self.hasar(self._rk(i), 15, "temas", i)
                        self._fx("pow", p=o["p"].copy(), yazi="SUPER PUNCH!")
                        o["v"] = self._yon(d["p"], o["p"])
                        o["kos"] = 0.4
                    self.olay.append((self.t, "inis", 0, i))
                continue
            if d["harley"] > 0:    # Joker + Harley el ele dönüyor
                d["harley"] = max(0.0, d["harley"] - dt)
                d["harley_aci"] += 7.0 * dt
                d["harley_bek"] = max(0.0, d["harley_bek"] - dt)
                hp = d["p"] + np.array([math.cos(d["harley_aci"]), math.sin(d["harley_aci"])]) * (d["r"] + 60)
                if d["harley_bek"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - hp)) < o["r"] + 40:
                    d["harley_bek"] = 0.5
                    self.hasar(self._rk(i), 6, "temas", i)
                    o["v"] = self._yon(hp, o["p"])
                    o["kos"] = 0.3
                    self._fx("pow", p=o["p"].copy(), yazi="HA HA!")
            if d["araba"] > 0:     # Batman arabası: ortaya gelir, drift atar
                d["araba"] = max(0.0, d["araba"] - dt)
                if d["dur"] <= 0:
                    merkez = np.array([AX0 + AS / 2, AY0 + AS / 2])
                    fark = d["p"] - merkez
                    uz = float(np.linalg.norm(fark))
                    teget = np.array([-fark[1], fark[0]]) / max(uz, 1e-6)
                    hedef_v = teget * 1.0 + (-fark / max(uz, 1e-6)) * (uz - 210) / 160
                    d["v"] = hedef_v / max(1e-6, float(np.linalg.norm(hedef_v)))
                    d["p"] = self._kirp(d["p"] + d["v"] * 820 * dt, d["r"])
                    if float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 30 and d["vur"] <= 0:
                        d["vur"] = 0.4
                        araba = next((x for x in d["saldiri"] if x["t"] == "araba"), {})
                        self.hasar(self._rk(i), araba.get("hasar", 7), "araba", i)
                        o["v"] = self._yon(d["p"], o["p"])
                        o["kos"] = 0.35
                        self._fx("pow", p=o["p"].copy(), yazi="CRASH!")
                continue
            if d["dur"] > 0:
                continue
            if d["k"].get("pasif", {}).get("sarhos"):     # sarhoş: yalpalayarak yürür
                a_ = math.atan2(d["v"][1], d["v"][0]) + math.sin(self.t * 3.1 + i) * 2.2 * dt
                d["v"] = np.array([math.cos(a_), math.sin(a_)])
            if d.get("bas_don", 0) > 0:                  # başı dönüyor (kaleydoskop): yönünü şaşırıp fır dönerek sendeler
                d["bas_don"] = max(0.0, d["bas_don"] - dt)
                a_ = math.atan2(d["v"][1], d["v"][0]) + (4.5 + 3.0 * math.sin(self.t * 4.0 + i)) * dt
                d["v"] = np.array([math.cos(a_), math.sin(a_)])
            if d.get("hipnoz", 0) > 0:                   # hipnoz: uyurgezer gibi hipnozcunun dönen asasına doğru yürür
                d["hipnoz"] = max(0.0, d["hipnoz"] - dt)
                hip_ = self.f[d.get("hipnoz_i", self._rk(i))]
                d["v"] = self._yon(d["p"], hip_["p"])
            if d.get("ters", 0) > 0:                     # ters büyü: her şey tersine döner, rakibine gideceğine ondan kaçar
                d["ters"] = max(0.0, d["ters"] - dt)
                d["v"] = -self._yon(d["p"], o["p"])
            kov = d["k"].get("kovala", 0.0) if d.get("bas_don", 0) <= 0 and d.get("hipnoz", 0) <= 0 and d.get("ters", 0) <= 0 else 0.0
            if self.ani:        # ani ölümde toplar birbirine yönelir: maç süreye kalmasın, nakavtla bitsin
                kov = max(kov, ANI_KOVALA * min(1.0, (self.t - self.ani_t) / 6.0))
            if kov:
                hd = o["p"] - d["p"]
                ha, va = math.atan2(hd[1], hd[0]), math.atan2(d["v"][1], d["v"][0])
                fa = (ha - va + math.pi) % (2 * math.pi) - math.pi
                va += max(-1.0, min(1.0, fa)) * kov * dt
                d["v"] = np.array([math.cos(va), math.sin(va)])
            hiz = d["hiz"] * (0.45 if d["yavas"] > 0 else 1.0) * (1.2 if d["ulti"] > 0 else 1.0) * (2.6 if d["kos"] > 0 else 1.0)
            if d["k"].get("pasif", {}).get("boya_hiz") and any(z.get("sekil") == "boya" and z["sahip"] == i
                                                               and float(np.linalg.norm(z["p"] - d["p"])) < z["r"] for z in self.alan):
                hiz *= d["k"]["pasif"]["boya_hiz"]          # kendi boyasının üstünde kayar gibi hızlanır
            if d["bag"] > 0:       # ağ/dokunaçla rakibe tutunmuş: etrafında savrulur (parkur kayışı)
                fark = o["p"] - d["p"]
                uz = float(np.linalg.norm(fark))
                n_ = fark / max(uz, 1e-6)
                teget = np.array([-n_[1], n_[0]]) * d.get("bag_yon", 1)
                d["v"] = teget * 0.75 + n_ * 0.45
                d["v"] = d["v"] / max(1e-6, float(np.linalg.norm(d["v"])))
                hiz *= 2.1
            d["p"] = d["p"] + d["v"] * hiz * dt
            r = d["r"] * (0.6 if d["kucuk"] > 0 else 1.0)
            for k in (0, 1):
                lo, hi = (AX0 if k == 0 else AY0) + r, (AX0 if k == 0 else AY0) + AS - r
                if (d["p"][k] < lo or d["p"][k] > hi) and d["k"].get("pasif", {}).get("hayalet") and not YUVARLAK \
                        and d["kos"] <= 0:          # hayalet: duvardan geçip karşı duvardan çıkar
                    once = d["p"].copy()
                    d["p"][k] = hi - 2 if d["p"][k] < lo else lo + 2
                    d["isinlan_t"] = self.t
                    if self.kayit:
                        self._fx("isinlan", a=once, b=d["p"].copy(), renk=d["k"]["renk"])
                    continue
                if d["p"][k] < lo or d["p"][k] > hi:
                    d["p"][k] = min(max(d["p"][k], lo), hi)
                    d["v"][k] *= -1
                    a = math.atan2(d["v"][1], d["v"][0]) + self.rnd.uniform(-0.12, 0.12)
                    d["v"] = np.array([math.cos(a), math.sin(a)])
                    d["duvar_n"] += 1
                    if d["k"].get("pasif", {}).get("sekme_hiz"):      # seken top: her duvarda hızlanır
                        d["hiz"] = min(HIZ * 2.4, d["hiz"] * (1 + d["k"]["pasif"]["sekme_hiz"]))
                    d["carp_t"], d["carp_eksen"] = self.t, k
                    d["poz"], d["poz_t"] = "duvar", self.t
                    if d["firlat_hasar"] > 0:
                        hs_, d["firlat_hasar"] = d["firlat_hasar"], 0.0
                        self._fx("pow", p=d["p"].copy(), yazi="SLAM!")
                        self.hasar(i, hs_, "temas", self._rk(i))
                    if self.t - d.get("savrul_t", -9) < 0.6 and self.t - d.get("son_gocuk", -9) > 0.5:   # ağır darbeyle savruldu
                        d["son_gocuk"] = self.t
                        kenar = (0 if d["p"][0] <= lo + 1 else 1) if k == 0 else (2 if d["p"][1] <= lo + 1 else 3)
                        duvar_p = d["p"].copy()
                        duvar_p[k] = (AX0 if k == 0 else AY0) + (0 if kenar in (0, 2) else AS)
                        self.gocuk.append({"p": duvar_p, "kenar": kenar, "t": self.t, "derin": 10 + 8 * min(1.0, d["kos"] / 0.4)})
                        self.gocuk = self.gocuk[-12:]
                        self.olay.append((self.t, "duvar", 0, i))
                    self._duvar_diken(i)
            if YUVARLAK:
                w_ = d["p"] - MERKEZ
                uz_ = float(np.linalg.norm(w_))
                if uz_ > AS / 2 - r:
                    n_ = w_ / max(uz_, 1e-6)
                    d["p"] = MERKEZ + n_ * (AS / 2 - r)
                    if float(np.dot(d["v"], n_)) > 0:
                        d["v"] = d["v"] - 2 * float(np.dot(d["v"], n_)) * n_
                    a = math.atan2(d["v"][1], d["v"][0]) + self.rnd.uniform(-0.12, 0.12)
                    d["v"] = np.array([math.cos(a), math.sin(a)])
                    d["duvar_n"] += 1
                    if d["k"].get("pasif", {}).get("sekme_hiz"):      # seken top: her duvarda hızlanır
                        d["hiz"] = min(HIZ * 2.4, d["hiz"] * (1 + d["k"]["pasif"]["sekme_hiz"]))
                    d["carp_t"], d["carp_eksen"] = self.t, 0 if abs(n_[0]) > abs(n_[1]) else 1
                    d["poz"], d["poz_t"] = "duvar", self.t
                    if d["firlat_hasar"] > 0:
                        hs_, d["firlat_hasar"] = d["firlat_hasar"], 0.0
                        self._fx("pow", p=d["p"].copy(), yazi="SLAM!")
                        self.hasar(i, hs_, "temas", self._rk(i))
                    if self.t - d.get("savrul_t", -9) < 0.6 and self.t - d.get("son_gocuk", -9) > 0.5:
                        d["son_gocuk"] = self.t
                        self.gocuk.append({"p": MERKEZ + n_ * AS / 2, "kenar": _kenar_no(n_), "n": n_.copy(), "t": self.t,
                                           "derin": 10 + 8 * min(1.0, d["kos"] / 0.4)})
                        self.gocuk = self.gocuk[-12:]
                        self.olay.append((self.t, "duvar", 0, i))
                    self._duvar_diken(i)
            for e in self.engel:          # inşaatçının blokları
                fark = d["p"] - e["p"]
                uz = float(np.linalg.norm(fark))
                if uz < r + e["r"]:
                    n = fark / max(uz, 1e-6)
                    d["p"] = e["p"] + n * (r + e["r"])
                    d["v"] = d["v"] - 2 * np.dot(d["v"], n) * n
        for ia, ib in self._ciftler():
            a, b = f[ia], f[ib]
            if a["elendi"] or b["elendi"]:
                continue
            fark = b["p"] - a["p"]
            uz = float(np.linalg.norm(fark))
            if uz < a["r"] + b["r"] and not (self._havada(a) or self._havada(b) or a["araba"] > 0 or b["araba"] > 0):
                n = fark / max(uz, 1e-6)
                if a["donuk"] <= 0:
                    a["v"] = a["v"] - 2 * np.dot(a["v"], n) * n
                if b["donuk"] <= 0:
                    b["v"] = b["v"] - 2 * np.dot(b["v"], -n) * -n
                ic = (a["r"] + b["r"] - uz) / 2
                a["p"], b["p"] = a["p"] - n * ic, b["p"] + n * ic
                self._temas(ia, ib)
                self._temas(ib, ia)
        for i in range(len(f)):
            d = f[i]
            if d["elendi"]:
                continue
            if self.kazanan is not None or d["donuk"] > 0 or self._havada(d) or d["araba"] > 0 or d["girdap"] > 0:
                continue
            for s, st in zip(d["saldiri"], d["durum"]):
                st["bek"] -= dt
                st["vur"] = max(0.0, st["vur"] - dt)
                if d["sus"] > 0 and s["t"] not in ("temas", "bicak") and st.get("tasiyan") is None:
                    continue                 # susturuldu: yalnız yakın dövüş (yetenekler kilitli)
                getattr(self, "_s_" + s["t"], lambda *_: None)(i, s, st, dt)
        self._mermiler(dt)
        self._alanlar(dt)
        self._minyonlar(dt)
        self._trenler(dt)
        self._aglar(dt)
        self._yunuslar(dt)
        self.engel = [e for e in self.engel if self.t < e["son"]]
        if self.kayit:
            self.fx = [x for x in self.fx if self.t - x["t"] < 1.5]
        self.isin = [x for x in self.isin if self.t - x["t"] < x.get("omur", 0.25)]
        if self.kayit:
            self.yazi = [y for y in self.yazi if self.t - y[3] < 0.9]

    def _duvar_diken(self, i):
        """Duvara çarpan rakip, oradaki dikenlere / lazerle aşınmış duvara değerse hasar alır."""
        d = self.f[i]
        for a_ in self.asinma:
            if a_["sahip"] != i and float(np.linalg.norm(d["p"] - a_["p"])) < d["r"] + 45:
                self.hasar(i, 3, "asinma", a_["sahip"])
                break
        for dk in self.diken:
            if dk["sahip"] != i and float(np.linalg.norm(d["p"] - dk["p"])) < d["r"] + dk["boy"] + 10:
                self.hasar(i, dk["hasar"], "diken", dk["sahip"])
                return

    def _temas(self, i, oi=None):
        oi = self._rk(i) if oi is None else oi
        s, o = self.f[i], self.f[oi]
        if s["vur"] > 0 or s["donuk"] > 0:
            return
        for sv in s["saldiri"]:
            if sv["t"] != "temas":
                continue
            s["vur"] = sv.get("bek", 0.45)
            hs = sv.get("hasar", 5) * (s["r"] / (R0 * s["k"].get("boy", 1.0)) if sv.get("buyu") else 1.0)
            if sv.get("hiz_carpan"):           # hızlandıkça sert vurur, çarpınca hızı sıfırlanır
                taban = HIZ * s["k"].get("hiz", 1.0)
                hs *= max(1.0, s["hiz"] / taban)
                s["hiz"] = taban
            vurdu = self.hasar(oi, round(hs, 1), sv.get("ad", "temas"), i)
            s["yumruk_t"] = self.t
            if sv.get("pow"):   # sade: her sert vuruşta POW!/BAM! yazısı yok, sadece karaktere özel olanlar
                self._fx("pow", p=(s["p"] + o["p"]) / 2, yazi=sv["pow"])
            if sv.get("buyu"):
                s["r"] = min(R0 * 2.4, s["r"] + sv["buyu"])
            if sv.get("hizlan"):
                s["hiz"] = min(HIZ * 2.3, s["hiz"] * (1 + sv["hizlan"]))
            if sv.get("emme"):
                s["can"] = min(s["maxcan"], s["can"] + hs * sv["emme"])
            if sv.get("zehir"):
                o["zehir"] = min(sv.get("zehir_en", 4), o["zehir"] + sv["zehir"])
            if sv.get("yak"):            # değdiğini tutuşturur (birkaç saniye yanar)
                o["yanma"], o["yanma_k"] = max(o["yanma"], sv["yak"]), i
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
        d, o = self.f[i], self.f[self._rk(i)]
        st["aci"] += ((3.0 + st["uzun"] / 220) * s.get("donme", 1.0) * (1 + st.get("isabet", 0) * s.get("donme_artis", 0))
                      * dt * (1.3 if d["ulti"] > 0 else 1.0))
        if st["vur"] > 0:
            return
        n = s.get("adet", 1)
        for j in range(n):
            a = st["aci"] + j * 2 * math.pi / n
            uc = d["p"] + np.array([math.cos(a), math.sin(a)]) * (d["r"] + st["uzun"] + (60 if d["vahsi"] else 0))
            if self._seg(d["p"], uc, o["p"], o["r"] * (0.6 if o["kucuk"] > 0 else 1)) and not self._havada(o):
                if s.get("kanama"):
                    o["kanama"], o["kanama_k"] = max(o["kanama"], 3.0), i
                st["vur"] = s.get("bek", 0.45)
                if s.get("buyu"):
                    st["uzun"] = min(s.get("en_uzun", 420), st["uzun"] + s["buyu"])
                # her isabette güçlenme (hasar +X / dönüş hızı): ekranda canlı sayaç olarak görünür
                self.hasar(self._rk(i), s.get("hasar", 8) + st.get("isabet", 0) * s.get("hasar_artis", 0), "bicak", i)
                st["isabet"] = st.get("isabet", 0) + 1
                if s.get("emme"):
                    d["can"] = min(d["maxcan"], d["can"] + s["hasar"] * s["emme"])
                if s.get("yavas"):
                    o["yavas"] = s["yavas"]
                o["v"] = self._yon(d["p"], o["p"])
                return

    def _s_mermi(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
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
        self.olay.append((self.t, "atis", s.get("sekil", "top"), i))

    def _s_alan(self, i, s, st, dt):
        o = self.f[self._rk(i)]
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
                if self.ani:    # ani ölümde rakibin gideceği yere düşer (gecikmeli vuruş hep boşa gitmesin)
                    p = p + o["v"] * o["hiz"] * s.get("gecikme", 0.9) * 0.35
            self.alan.append({"p": self._kirp(p), "r": s.get("r", 150), "gecikme": s.get("gecikme", 0.9),
                              "hasar": s.get("hasar", 10), "sahip": i, "tur": "gecikmeli",
                              "sekil": s.get("sekil", "bomba"), "etki": s.get("etki", ""), "yas": 0.0})
            if s.get("sekil") in ("lobut", "fisek", "comlek"):          # hokkabaz lobutu / havai fişek / çömlek: atıldığı yer (havada kavis çizerek uçar)
                self.alan[-1]["b"] = self.f[i]["p"].copy()
                self.alan[-1]["ad"] = str(s.get("gecikme", 0.9))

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
        if s.get("sekil") == "boya":                # boya topu: lekeler kendi renginde, her biri biraz farklı şekil
            self.alan[-1]["renk"] = d["k"]["renk"]
            self.alan[-1]["ad"] = str(self.rnd.randint(0, 9999))

    def _s_isin(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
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
                    self.hasar(self._rk(i), s.get("hasar", 14), "isin", i)
                    if s.get("etki") == "dondur":
                        o["donuk"] = max(o["donuk"], 1.0)
                self.olay.append((self.t, "isin", 0, i))
                st["hedef"] = None

    def _s_dalga(self, i, s, st, dt):
        """Son çare dev ışın (Kamehameha): can 'esik'in altına inince bir kez. 'sarj' sn güç toplar (yerinde durur,
        'KAMEHAME...'), sonra o anki hedefe kalın dalga: isabet ederse büyük hasar + rakibi duvara fırlatır.
        Rakip toplama sırasında kaçarsa ıskalar (şans). Geçtiği yer yanar, çarptığı duvar göçer."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st.get("faz") == "topla":
            st["fz"] -= dt
            d["dur"] = max(d["dur"], 0.05)
            d["poz"], d["poz_t"] = "ozel", self.t
            st["gor"] = {"tur": "hucum", "u": 1 - st["fz"] / s.get("sarj", 1.3)}
            if st["fz"] <= 0:
                st["faz"], st["gor"] = "bitti", None
                d["dur"] = 0.0
                yon = self._yon(d["p"], st["hedef"])
                # arena kenarına kadar
                uz = 3000.0
                for k in (0, 1):
                    if abs(yon[k]) > 1e-6:
                        sinir = (AX0 if k == 0 else AY0) + (AS if yon[k] > 0 else 0)
                        uz = min(uz, (sinir - d["p"][k]) / yon[k])
                if YUVARLAK:
                    uz = cember_kesis(d["p"], yon)
                uc = d["p"] + yon * max(0.0, uz)
                kalin = s.get("kalin", 170)
                self.isin.append({"a": d["p"].copy(), "b": uc, "t": self.t, "renk": s.get("renk", d["k"]["renk"]),
                                  "kalin": kalin, "omur": 0.9, "dalga": True})
                for j in range(1, 6):          # geçtiği yer yanar
                    self._leke(d["p"] + (uc - d["p"]) * j / 6, "yanik", int(kalin * 0.45))
                kenar = int(np.argmin([abs(uc[0] - AX0), abs(uc[0] - AX0 - AS), abs(uc[1] - AY0), abs(uc[1] - AY0 - AS)]))
                g_ = {"p": uc.copy(), "kenar": kenar, "t": self.t, "derin": 30}
                if YUVARLAK:
                    n_ = (uc - MERKEZ) / max(1e-6, float(np.linalg.norm(uc - MERKEZ)))
                    g_.update(kenar=_kenar_no(n_), n=n_)
                self.gocuk.append(g_)
                self.gocuk = self.gocuk[-12:]
                if self._seg(d["p"], uc, o["p"], o["r"] + kalin / 2) and not self._havada(o):
                    self.hasar(self._rk(i), s.get("hasar", 30), "isin", i)
                    o["v"] = yon.copy()
                    o["kos"], o["savrul_t"] = 0.6, self.t
                    self._fx("pow", p=o["p"].copy(), yazi="BOOM!")
                else:
                    self._fx("pow", p=uc.copy(), yazi="MISS!")
                self.olay.append((self.t, "dalga", 0, i))
            return
        if st.get("faz") or d["can"] > d["maxcan"] * s.get("esik", 0.35) or self._havada(o):
            return
        st["faz"], st["fz"], st["hedef"] = "topla", s.get("sarj", 1.3), o["p"].copy()
        self.olay.append((self.t, "dalga_sarj", 0, i))

    def _s_cekim(self, i, s, st, dt):
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.0)
        self.alan.append({"p": self._rastgele_nokta(200), "r": s.get("r", 220), "hasar": s.get("hasar", 3), "sahip": i,
                          "tur": "sureli", "sure": s.get("sure", 2.5), "tik": 0.0, "sekil": s.get("sekil", "kara_delik"),
                          "etki": "cek", "yas": 0.0})
        self.olay.append((self.t, "cekim", 0, i))

    def _s_miknatis(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        o["v"] = o["v"] - self._yon(d["p"], o["p"]) * s.get("guc", 1.0) * dt * 1.5
        o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))

    def _s_kalkan(self, i, s, st, dt):
        st["aci"] += s.get("donme", 2.5) * dt

    def _s_klon(self, i, s, st, dt):
        d = self.f[i]
        if s.get("tam"):                       # gerçek gölge klon: 1 sn mühür, sonra canlı (öldürülebilir) tam boy klon
            if st.get("muhur", 0) > 0:
                st["muhur"] -= dt
                d["dur"] = max(d["dur"], 0.05)
                d["poz"], d["poz_t"] = "ozel", self.t
                st["gor"] = {"tur": "muhur", "u": 1 - st["muhur"] / s.get("hazirlik", 1.0)}
                if st["muhur"] <= 0:
                    st["gor"] = None
                    d["dur"] = 0.0
                    for j in range(s.get("adet", 1)):
                        a = self.rnd.uniform(0, 6.28)
                        q = self._kirp(d["p"] + np.array([math.cos(a), math.sin(a)]) * (d["r"] * 2.2), d["r"])
                        self.minyon.append({"p": q, "v": np.array([math.cos(a), math.sin(a)]), "r": d["r"] * 0.92,
                                            "hasar": s.get("hasar", 5), "sahip": i, "bek": 0.4, "can": 1, "sekil": "klon",
                                            "tam": True, "hp": float(s.get("klon_can", 10)),
                                            "maxhp": float(s.get("klon_can", 10)), "vur_bek": 0.0})
                        self._fx("isinlan", a=d["p"].copy(), b=q.copy(), renk=d["k"]["renk"])
                        self._fx("pow", p=q.copy(), yazi=s.get("yazi", "POOF!"))
                    self.olay.append((self.t, "klon", "tam", i))     # (yazı zaten mühürde çıktı)
                return
            if s.get("esik") and (d["can"] > s["esik"] * d["maxcan"] or st.get("bolundu")):
                return                         # bölünen: yalnız canı yarıya inince, bir kez
            if st["bek"] > 0 or sum(1 for m in self.minyon if m["sahip"] == i) >= s.get("en_fazla", 2):
                return
            st["bolundu"] = True
            st["bek"] = s.get("bek", 6.0)
            st["muhur"] = s.get("hazirlik", 1.0)
            self.olay.append((self.t, "muhur", 0, i))
            return
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        if sum(1 for m in self.minyon if m["sahip"] == i) < s.get("en_fazla", 3):
            self.olay.append((self.t, "klon", "cagir", i) if s.get("sekil") != "kaya" else (self.t, "kaya_it", 0, i))
            a = self.rnd.uniform(0, 6.28)
            if s.get("nisan"):                     # rakibe nişanlı (kaya devi kayayı rakibe doğru iter)
                o_ = self.f[self._rk(i)]
                a = math.atan2(o_["p"][1] - d["p"][1], o_["p"][0] - d["p"][0]) + self.rnd.uniform(-0.12, 0.12)
            self.minyon.append({"p": d["p"].copy(), "v": np.array([math.cos(a), math.sin(a)]) * s.get("hiz", 620),
                                "r": s.get("boy", 20), "hasar": s.get("hasar", 4), "sahip": i, "bek": 0.0,
                                "can": s.get("can", 3), "sekil": s.get("sekil", "klon"), "renk_i": self.rnd.randrange(5)})

    def _s_diken_duvar(self, i, s, st, dt):
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 2.0)
        kenar = self.rnd.randrange(4)
        u = self.rnd.uniform(60, AS - 60)
        p = [(AX0 + u, AY0), (AX0 + u, AY0 + AS), (AX0, AY0 + u), (AX0 + AS, AY0 + u)][kenar]
        if YUVARLAK:
            a = self.rnd.uniform(0, 2 * math.pi)
            n_ = np.array([math.cos(a), math.sin(a)])
            p, kenar = tuple(MERKEZ + n_ * AS / 2), _kenar_no(n_)
        self.diken.append({"p": np.array(p, float), "kenar": kenar, "boy": s.get("boy", 34), "hasar": s.get("hasar", 6),
                           "sahip": i, "renk": s.get("renk", self.f[i]["k"]["renk"])})
        self.diken = self.diken[-40:]

    def _s_ray(self, i, s, st, dt):
        """Kondüktör: geçtiği yolu kaydeder; duvara çarpınca o yol RAY olur. Tren o rayların üstünden geçer."""
        d = self.f[i]
        st.setdefault("iz", [d["p"].copy()])
        st.setdefault("dn", d["duvar_n"])
        if float(np.linalg.norm(d["p"] - st["iz"][-1])) >= 22:
            st["iz"].append(d["p"].copy())
        if d["duvar_n"] != st["dn"]:
            st["dn"] = d["duvar_n"]
            yol = st["iz"] + [d["p"].copy()]
            uzun = sum(float(np.linalg.norm(b_ - a_)) for a_, b_ in zip(yol, yol[1:]))
            if len(yol) >= 4 and uzun > 220:
                self.ray[i].append({"yol": yol, "t": self.t})
                self.ray[i] = self.ray[i][-s.get("en_fazla", 3):]
                self.olay.append((self.t, "ray", 0, i))
                o = self.f[self._rk(i)]     # rakip yeni rayın yakınındaysa tren hemen gelir
                if min(float(np.linalg.norm(o["p"] - q)) for q in yol) < 260:
                    st["tren"] = min(st.get("tren", 9.0), 0.4)
            st["iz"] = [d["p"].copy()]
        st.setdefault("tren", s.get("tren_bek", 4.5))
        st["tren"] -= dt
        if st["tren"] <= 0 and self.ray[i]:
            st["tren"] = s.get("tren_bek", 4.5)
            o = self.f[self._rk(i)]
            # rakibe en yakın rayı seç
            ray = min(self.ray[i], key=lambda r: min(float(np.linalg.norm(o["p"] - q)) for q in r["yol"]))
            yol = [q.copy() for q in ray["yol"]]
            if self.rnd.random() < 0.5:
                yol.reverse()
            self.tren.append({"yol": yol, "k": 0, "p": yol[0].copy(), "sahip": i, "hasar": s.get("hasar", 14),
                              "vurdu": False})
            self.olay.append((self.t, "tren", 0, i))

    def _s_yer_degis(self, i, s, st, dt):
        """Yer değiştirme: rakiple bir anda yer değiştirir; rakip şaşırıp kısa süre sersemler, yanına bir darbe yer."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or self._havada(o) or self._havada(d) or o["tutan"] >= 0 or d["tutan"] >= 0 or d["tut"] > 0:
            return
        if float(np.linalg.norm(o["p"] - d["p"])) < s.get("en_az", 220):
            return
        st["bek"] = s.get("bek", 3.5)
        a_, b_ = d["p"].copy(), o["p"].copy()
        d["p"], o["p"] = self._kirp(b_, d["r"]), self._kirp(a_, o["r"])
        d["isinlan_t"] = self.t
        self._fx("isinlan", a=a_, b=d["p"].copy(), renk=d["k"]["renk"])
        self._fx("isinlan", a=b_, b=o["p"].copy(), renk=o["k"]["renk"])
        o["donuk"] = max(o["donuk"], s.get("sersem", 0.45))
        self.hasar(self._rk(i), s.get("hasar", 4), "temas", i)
        self._fx("pow", p=o["p"].copy(), yazi=s.get("yazi", "SWAP!"))
        self.olay.append((self.t, "isinlan", 0, i))

    def _s_tasma(self, i, s, st, dt):
        """Zincirle bağlama: rakibe zincir takar; birkaç saniye rakip zincirin boyundan uzağa kaçamaz,
        zincir gerildikçe geri çekilir ve her yarım saniyede az hasar alır."""
        d = self.f[i]
        if st.get("faz") == "bagli":
            j = st["hedef_i"]
            o = self.f[j]
            st["sure"] -= dt
            if st["sure"] <= 0 or o.get("elendi") or self._havada(o) or o["tutan"] >= 0:
                st["faz"], st["gor"] = None, None
                st["bek"] = s.get("bek", 4.5)
                return
            y = o["p"] - d["p"]
            uz = float(np.linalg.norm(y))
            L = s.get("boy", 230)
            if uz > L:
                n_ = y / max(uz, 1e-6)
                o["p"] = self._kirp(d["p"] + n_ * L, o["r"])
                if float(np.dot(o["v"], n_)) > 0:
                    o["v"] = o["v"] - 2 * float(np.dot(o["v"], n_)) * n_
            st["tik"] -= dt
            if st["tik"] <= 0:
                st["tik"] = 0.5
                self.hasar(j, s.get("hasar", 1.5), "temas", i)
            st["gor"] = {"tur": "tasma", "hp": o["p"].copy(), "u": st["sure"] / s.get("sure", 3.5)}
            return
        if st["bek"] > 0:
            return
        j = self._rk(i)
        o = self.f[j]
        if self._havada(o) or o["tutan"] >= 0 or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 450):
            return
        st.update(faz="bagli", hedef_i=j, sure=s.get("sure", 3.5), tik=0.5)
        self._fx("pow", p=o["p"].copy(), yazi=s.get("yazi", "CHAINED!"))
        self.olay.append((self.t, "kanca", 0, i))

    def _s_flas(self, i, s, st, dt):
        """Fotoğraf flaşı: rakip yakındaysa bir an her yer beyazlar; menzildeki rakip gözü kamaşıp sersemler."""
        d = self.f[i]
        if st["bek"] > 0:
            return
        j = self._rk(i)
        o = self.f[j]
        if self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 380):
            return
        st["bek"] = s.get("bek", 3.4)
        self._fx(s.get("gorsel", "flas"), p=d["p"].copy(), r=s.get("menzil", 380))
        o["donuk"] = max(o["donuk"], s.get("sersem", 0.8))
        self.hasar(j, s.get("hasar", 3), "temas", i)
        self._fx("yazi", p=o["p"].copy(), yazi=s.get("yazi", "FLASH!"))
        self.olay.append((self.t, s.get("gorsel", "flas"), 0, i))

    def _s_tampon(self, i, s, st, dt):
        """Langırt tamponları: arenaya yuvarlak tamponlar kurar; rakip değince tampon onu hızla geri fırlatır."""
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 5.0)
        eski = [z for z in self.alan if z["tur"] == "tampon" and z["sahip"] == i]
        for z in eski[: max(0, len(eski) + s.get("adet", 2) - s.get("en_fazla", 4))]:
            z["sure"] = 0.0
        for _ in range(s.get("adet", 2)):
            self.alan.append({"p": self._rastgele_nokta(120), "r": s.get("r", 46), "hasar": s.get("hasar", 4), "sahip": i,
                              "tur": "tampon", "sekil": "tampon", "sure": s.get("sure", 9.0), "tik": 0.0, "yas": 0.0,
                              "vur_t": -9.0})
        self.olay.append((self.t, "kacis", 0, i))

    def _s_trambolin(self, i, s, st, dt):
        """Akrobat: arenaya trambolinler kurar; üstüne basan rakip havaya fırlar, rastgele bir yere düşüp hasar alır."""
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.5)
        o = self.f[self._rk(i)]
        eski = [z for z in self.alan if z["tur"] == "trambolin" and z["sahip"] == i]
        for z in eski[: max(0, len(eski) + 1 - s.get("en_fazla", 3))]:
            z["sure"] = 0.0
        p = o["p"] + o["v"] * o["hiz"] * self.rnd.uniform(0.3, 0.7)
        self.alan.append({"p": self._kirp(p, 70), "r": s.get("r", 52), "hasar": s.get("hasar", 9), "sahip": i,
                          "tur": "trambolin", "sekil": "trambolin", "sure": s.get("sure", 7.0), "tik": 0.0, "yas": 0.0,
                          "vur_t": -9.0, "ucus": s.get("ucus", 0.9)})
        self.olay.append((self.t, "trambolin_kur", 0, i))

    def _s_kazi(self, i, s, st, dt):
        """Köstebek: yerin altına dalar (görünmez, vurulamaz), toprak tümseği rakibin altına ilerler,
        tam altından fırlayıp vurur ve rakibi havaya savurur."""
        d = self.f[i]
        if st["bek"] > 0:
            return
        j = self._rk(i)
        o = self.f[j]
        if self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) < s.get("en_az", 200):
            return
        st["bek"] = s.get("bek", 4.0)
        d["gokte"] = s.get("sure", 0.9)
        d["kazi_a"] = d["p"].copy()
        d["hava_b"] = self._kirp(o["p"] + o["v"] * o["hiz"] * s.get("sure", 0.9) * 0.5, d["r"])
        d["inis_s"] = {"r": s.get("r", 120), "hasar": s.get("hasar", 10), "t": "kazi"}
        self.olay.append((self.t, "kazi", 0, i))

    def _s_hava_saldiri(self, i, s, st, dt):
        """Hava saldırısı: arenanın bir ucundan öbür ucuna alçak uçan uçak geçer, rakibin üstünden
        bir sıra bomba bırakır (bombalar uçağın geçişine göre sırayla patlar)."""
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 6.0)
        o = self.f[self._rk(i)]
        hedef = o["p"] + o["v"] * o["hiz"] * 0.4
        aci = self.rnd.uniform(0, math.pi)
        yon = np.array([math.cos(aci), math.sin(aci)])
        a_, b_ = hedef - yon * 1400, hedef + yon * 1400
        sure = s.get("sure", 1.4)
        self._fx("ucak", a=a_, b=b_, sure=sure, renk=self.f[i]["k"]["renk"])
        n = s.get("adet", 5)
        for j in range(n):
            u = 0.5 + (j - (n - 1) / 2) * s.get("aralik", 0.07)
            p_ = a_ + (b_ - a_) * u
            self.alan.append({"p": self._kirp(p_, 40), "r": s.get("r", 95), "gecikme": sure * u + 0.25,
                              "hasar": s.get("hasar", 6), "sahip": i, "tur": "gecikmeli", "sekil": "bomba", "etki": "",
                              "yas": 0.0})
        self.olay.append((self.t, "ucak", 0, i))

    def _s_bulut_cagir(self, i, s, st, dt):
        """Rakibin üstüne peşini bırakmayan küçük yağmur bulutu çağırır."""
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 5.0)
        o = self.f[self._rk(i)]
        self.alan.append({"p": o["p"] + np.array([self.rnd.uniform(-200, 200), -260.0]), "r": s.get("r", 90),
                          "hasar": s.get("hasar", 2.5), "sahip": i, "tur": "takip", "sekil": s.get("sekil", "yagmur_bulut"),
                          "sure": s.get("sure", 4.0), "tik": 0.3, "hiz": s.get("hiz", 260), "yas": 0.0})
        self.olay.append((self.t, "bulut", 0, i))

    def _s_patates(self, i, s, st, dt):
        """Sıcak patates: rakibe tıkırdayan bomba yapıştırır; bomba değince karşıya geçer, süre dolunca
        kimdeyse onda patlar."""
        if st.get("tasiyan") is not None:
            j = st["tasiyan"]
            st["kalan"] -= dt
            st["devir"] = max(0.0, st.get("devir", 0.0) - dt)
            tas = self.f[j]
            if st["devir"] <= 0:
                for k_, o_ in enumerate(self.f):
                    if k_ != j and not o_.get("elendi") and not self._havada(o_) \
                            and float(np.linalg.norm(o_["p"] - tas["p"])) < o_["r"] + tas["r"] + 12:
                        st["tasiyan"], st["devir"] = k_, 0.5
                        self._fx("yazi", p=o_["p"].copy(), yazi="PASS!")
                        self.olay.append((self.t, "kacis", 0, i))
                        break
            j = st["tasiyan"]
            st["gor"] = {"tur": "patates", "j": j, "kalan": st["kalan"]}
            sn = math.ceil(st["kalan"] * 2)
            if sn != st.get("son_sn") and st["kalan"] > 0:     # her yarım saniyede "tik" (sona doğru hızlanır gibi duyulur)
                st["son_sn"] = sn
                self.olay.append((self.t, "tiktak", 0, i))
            if st["kalan"] <= 0 or self.f[j].get("elendi"):
                p_ = self.f[j]["p"].copy()
                if not self.f[j].get("elendi"):
                    self.hasar(j, s.get("hasar", 16), "patlama", i if j != i else None)
                self.alan.append({"p": p_, "r": 150, "gecikme": 0.0, "hasar": 0, "sahip": i, "tur": "gecikmeli",
                                  "sekil": "bomba", "etki": "", "yas": 0.0})
                st["tasiyan"], st["gor"] = None, None
                st["bek"] = s.get("bek", 4.0)
            return
        if st["bek"] > 0:
            return
        j = self._rk(i)
        o = self.f[j]
        if self._havada(o) or float(np.linalg.norm(o["p"] - self.f[i]["p"])) > s.get("menzil", 500):
            return
        st.update(tasiyan=j, kalan=s.get("sure", 3.0), devir=0.6)
        self._fx("yazi", p=o["p"].copy(), yazi="HOT POTATO!")
        self.olay.append((self.t, "atis", "bomba", i))

    def _s_yarik(self, i, s, st, dt):
        """Yer yarığı: yere vurur, rakibe doğru sırayla açılan bir yarık ilerler; yarıktan kaya fışkırır."""
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.0)
        d, o = self.f[i], self.f[self._rk(i)]
        yon = self._yon(d["p"], o["p"])
        n = s.get("adet", 7)
        for k_ in range(1, n + 1):
            p_ = d["p"] + yon * k_ * s.get("aralik", 95)
            self.alan.append({"p": self._kirp(p_, 30), "r": s.get("r", 75), "gecikme": s.get("adim", 0.12) * k_ + 0.15,
                              "hasar": s.get("hasar", 5), "sahip": i, "tur": "gecikmeli", "sekil": s.get("sekil", "yarik"),
                              "etki": "", "yas": 0.0, "b": yon.copy()})
        d["poz"], d["poz_t"] = "ozel", self.t
        self.olay.append((self.t, "inis" if s.get("sekil", "yarik") == "yarik" else "dizi", 0, i))

    def _s_sustur(self, i, s, st, dt):
        """Kütüphaneci: "ŞŞŞŞT!" der; yakınındaki rakip bir süre hiçbir yetenek kullanamaz, yalnız yakın dövüşür."""
        if st["bek"] > 0:
            return
        j = self._rk(i)
        o = self.f[j]
        if self._havada(o) or float(np.linalg.norm(o["p"] - self.f[i]["p"])) > s.get("menzil", 420):
            return
        st["bek"] = s.get("bek", 4.5)
        o["sus"] = max(o["sus"], s.get("sure", 1.8))
        self.hasar(j, s.get("hasar", 2), "temas", i)
        self._fx("yazi", p=o["p"].copy(), yazi="SHHH!")
        self.olay.append((self.t, "sustur", 0, i))

    def _s_kart(self, i, s, st, dt):
        """Hakem: düdük çalıp kart gösterir. Sarı kart rakibi yavaşlatır; üçüncü kart kırmızı: rakip bir süre yetenek
        kullanamaz ve bir an olduğu yerde kalır."""
        if st["bek"] > 0:
            return
        j = self._rk(i)
        o = self.f[j]
        if self._havada(o) or float(np.linalg.norm(o["p"] - self.f[i]["p"])) > s.get("menzil", 480):
            return
        st["bek"] = s.get("bek", 3.0)
        st["n"] = st.get("n", 0) + 1
        kirmizi = st["n"] % 3 == 0
        if kirmizi:
            o["sus"] = max(o["sus"], s.get("sus", 2.2))
            o["donuk"] = max(o["donuk"], 0.5)
            self.hasar(j, s.get("hasar_k", 7), "temas", i)
        else:
            o["yavas"] = max(o["yavas"], 1.5)
            self.hasar(j, s.get("hasar", 3), "temas", i)
        self._fx("kart", p=o["p"].copy(), kirmizi=kirmizi)
        self.olay.append((self.t, "kart", 0, i))

    def _s_lazer_cit(self, i, s, st, dt):
        """Lazer çit: rakibin önünü kesen iki direk diker, aralarında yakıcı lazer ışını gerilir."""
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.5)
        o = self.f[self._rk(i)]
        hedef = o["p"] + o["v"] * o["hiz"] * 0.5
        aci = math.atan2(o["v"][1], o["v"][0]) + math.pi / 2
        y_ = np.array([math.cos(aci), math.sin(aci)]) * s.get("boy", 260)
        self.alan.append({"p": self._kirp(hedef - y_, 40), "b": self._kirp(hedef + y_, 40), "r": 30, "hasar": s.get("hasar", 3),
                          "sahip": i, "tur": "cit", "sekil": "lazer_cit", "sure": s.get("sure", 3.5), "tik": 0.0, "yas": 0.0})
        self.olay.append((self.t, "isin", 0, i))

    def _s_disko(self, i, s, st, dt):
        """Disko topu: yerinde dönüp etrafına dönen renkli ışık hüzmeleri saçar; hüzmeye yakalanan yanar."""
        d = self.f[i]
        if st.get("disko", 0) > 0:
            st["disko"] -= dt
            st["aci"] = st.get("aci", 0.0) + dt * s.get("donme", 2.2)
            n = s.get("adet", 4)
            uz = s.get("boy", 520)
            st["tik"] = st.get("tik", 0.0) - dt
            for k_, o in enumerate(self.f):
                if k_ == i or o.get("elendi") or self._havada(o) or st["tik"] > 0:
                    continue
                fark = o["p"] - d["p"]
                mes = float(np.linalg.norm(fark))
                if mes > uz + o["r"]:
                    continue
                for j in range(n):
                    a_ = st["aci"] + j * 2 * math.pi / n
                    u_ = np.array([math.cos(a_), math.sin(a_)])
                    ilerde = float(np.dot(fark, u_))
                    if ilerde > 0 and abs(float(u_[0] * fark[1] - u_[1] * fark[0])) < o["r"] + 10:
                        self.hasar(k_, s.get("hasar", 3), "isin", i)
                        st["tik"] = 0.3
                        break
            st["gor"] = {"tur": "disko", "aci": st["aci"], "adet": n, "boy": uz} if st["disko"] > 0 else None
            if st["disko"] <= 0:
                st["bek"] = s.get("bek", 5.0)
            return
        if st["bek"] > 0:
            return
        st["disko"], st["tik"] = s.get("sure", 2.6), 0.0
        self.olay.append((self.t, "disko", 0, i))

    def _s_kukla(self, i, s, st, dt):
        """Kuklacı: rakibe görünmez iplerini bağlar, birkaç kez oradan oraya savurur (her savruluşta hasar)."""
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kukla", 0) > 0:
            st["kukla"] -= dt
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0 and not o.get("elendi") and not self._havada(o):
                st["tik"] = s.get("aralik", 0.5)
                a_ = self.rnd.uniform(0, 2 * math.pi)
                o["v"] = np.array([math.cos(a_), math.sin(a_)])
                o["hiz"] = max(o["hiz"], HIZ * 1.6)
                self.hasar(oi, s.get("hasar", 4), "kukla", i)
                self.olay.append((self.t, "kukla", 0, i))
            st["gor"] = {"tur": "kukla", "hp": o["p"].copy()} if st["kukla"] > 0 and not o.get("elendi") else None
            if st["kukla"] <= 0:
                st["bek"], st["gor"] = s.get("bek", 4.5), None
            return
        if st["bek"] > 0:
            return
        st["kukla"], st["tik"] = s.get("sure", 2.4), 0.3

    def _s_sisir(self, i, s, st, dt):
        """Şişen top: balon gibi şişip kocaman olur, en büyük hâlinde PAT! diye patlayıp yakındakileri savurur."""
        d = self.f[i]
        if st.get("sis", 0) > 0:
            st["sis"] -= dt
            hedef = st["r0"] * s.get("kat", 1.9)
            d["r"] = min(hedef, d["r"] + (hedef - st["r0"]) * dt / s.get("sure", 1.6))
            if st["sis"] <= 0:
                for k_, o in enumerate(self.f):
                    if k_ == i or o.get("elendi") or self._havada(o):
                        continue
                    fark = o["p"] - d["p"]
                    if float(np.linalg.norm(fark)) < d["r"] + o["r"] + s.get("menzil", 150):
                        self.hasar(k_, s.get("hasar", 16), "patlama", i)
                        o["v"] = self._yon(d["p"], o["p"])
                        o["hiz"] = max(o["hiz"], HIZ * 2.0)
                self._fx("balon_pat", p=d["p"].copy())
                self.olay.append((self.t, "pat", 0, i))
                d["r"], st["bek"] = st["r0"], s.get("bek", 3.5)
            return
        if st["bek"] > 0:
            return
        st["sis"], st["r0"] = s.get("sure", 1.6), d["r"]
        self.olay.append((self.t, "sisir", 0, i))

    def _s_meditasyon(self, i, s, st, dt):
        """Yoga hocası: yere oturup meditasyon yapar; canı dolar, yaydığı sakin dalgalar yakındakileri yavaşlatıp yorar."""
        d = self.f[i]
        if st.get("med", 0) > 0:
            st["med"] -= dt
            d["dur"] = max(d["dur"], 0.05)
            d["poz"], d["poz_t"] = "ozel", self.t
            d["can"] = min(d["maxcan"], d["can"] + s.get("iyiles", 4.0) * dt)
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0:
                st["tik"] = s.get("aralik", 0.6)
                for k_, o in enumerate(self.f):
                    if k_ == i or o.get("elendi") or self._havada(o):
                        continue
                    if float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 300) + o["r"]:
                        o["yavas"] = max(o["yavas"], 0.8)
                        self.hasar(k_, s.get("hasar", 3), "dalga", i)
            st["gor"] = {"tur": "meditasyon", "u": (self.t * 1.4) % 1.0, "menzil": s.get("menzil", 300)} if st["med"] > 0 else None
            if st["med"] <= 0:
                st["bek"], d["dur"] = s.get("bek", 5.0), 0.0
            return
        if st["bek"] > 0:
            return
        st["med"], st["tik"] = s.get("sure", 2.5), 0.2
        self.olay.append((self.t, "meditasyon", 0, i))

    def _s_ucurtma(self, i, s, st, dt):
        """Uçurtmacı: uzun ipli uçurtma etrafında süzülür; ipe takılan rakip kesilir, uçurtmanın kendisi çarpınca daha sert vurur.
        Ara ara ipi kısaltıp uçurtmayı rakibin üstüne dalışa geçirir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["aci"] = st.get("aci", self.rnd.uniform(0, 6.28)) + s.get("donme", 1.3) * dt
        boy = s.get("boy", 260) * (1 + 0.12 * math.sin(self.t * 2.3))
        if st.get("dalis", 0) > 0:                       # dalış: uçurtma rakibe doğru iner
            st["dalis"] -= dt
            hedef = o["p"]
        else:
            yon_ = np.array([math.cos(st["aci"]), math.sin(st["aci"])])
            hedef = d["p"] + yon_ * boy
            if float(np.linalg.norm(self._kirp(hedef.copy(), 30) - hedef)) > 40:     # duvar dışına taşacaksa karşı tarafta uçsun
                hedef = d["p"] - yon_ * boy
        uc = np.array(st.get("uc", hedef.tolist()))
        uc = uc + (hedef - uc) * min(1.0, dt * (9 if st.get("dalis", 0) > 0 else 5))
        uc = self._kirp(uc, 20)
        st["uc"] = uc.tolist()
        st["vur"] = st.get("vur", 0.0) - dt
        if st["vur"] <= 0 and not self._havada(o):
            if float(np.linalg.norm(o["p"] - uc)) < o["r"] + 30:
                st["vur"] = 0.5
                self.hasar(oi, s.get("hasar", 5), "temas", i)
                self._fx("pow", p=o["p"].copy(), yazi="SWOOP!")
                st["dalis"] = 0
            elif self._seg(d["p"], uc, o["p"], o["r"] + 4):
                st["vur"] = 0.45
                self.hasar(oi, s.get("ip_hasar", 2.5), "temas", i)
                self._fx("yazi", p=o["p"].copy(), yazi="SNAP!")
        st["bek_d"] = st.get("bek_d", s.get("dalis_bek", 4.0)) - dt
        if st["bek_d"] <= 0 and float(np.linalg.norm(o["p"] - d["p"])) < s.get("boy", 260) * 1.8:
            st["bek_d"], st["dalis"] = s.get("dalis_bek", 4.0), 0.7
            self.olay.append((self.t, "ucurtma", 0, i))
        st["gor"] = {"tur": "ucurtma", "hp": st["uc"], "dal": st.get("dalis", 0) > 0}

    def _s_pingpong(self, i, s, st, dt):
        """Masa tenisçisi: rakiple pinpon rallisine girer. Top ikisi arasında gidip gelir, her vuruşta hızlanır; rakip
        topu kaçırınca (ralli uzadıkça kaçırması kolaylaşır) SMAÇ yer, ralli ne kadar uzunsa o kadar acıtır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("ralli") is not None:
            ra = st["ralli"]
            if self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650) * 1.3:
                st["ralli"], st["gor"], st["bek"] = None, None, s.get("bek", 2.5)
                return
            ra["u"] += dt / max(0.18, s.get("sure", 0.45) * (0.88 ** ra["n"]))
            if ra["u"] >= 1.0:
                ra["u"] = 0.0
                if ra["yon"] == 1:                       # top rakibe vardı
                    if self.rnd.random() < s.get("kacir", 0.15) + 0.12 * ra["n"]:
                        self.hasar(oi, s.get("hasar", 4) + s.get("artis", 1.5) * ra["n"], "pingpong", i)
                        self._fx("pow", p=o["p"].copy(), yazi="SMASH!")
                        self.olay.append((self.t, "smac", ra["n"], i))
                        st["ralli"], st["gor"], st["bek"] = None, None, s.get("bek", 2.5)
                        return
                    self.olay.append((self.t, "pinpon", ra["n"], i))
                ra["yon"] *= -1
                if ra["yon"] == 1:
                    ra["n"] += 1
            a_, b_ = (d["p"], o["p"]) if ra["yon"] == 1 else (o["p"], d["p"])
            st["gor"] = {"tur": "pingpong", "A": a_.tolist(), "B": b_.tolist(), "u": ra["u"], "n": ra["n"]}
            return
        st["gor"] = None
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["ralli"] = {"u": 0.0, "yon": 1, "n": 0}
        self._fx("yazi", p=d["p"].copy(), yazi="SERVE!")
        self.olay.append((self.t, "pinpon", 0, i))

    def _s_kirpi(self, i, s, st, dt):
        """Kirpi topu: önce dikenlerini kabartıp top olur (dikenliyken darbeler yarıya iner, vurana diken batar), sonra
        dikenli bir teker gibi rakibe yuvarlanır; çarptığı rakibi delip savurur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kabar", 0) > 0:
            st["kabar"] = max(0.0, st["kabar"] - dt)
            d["kirpi_diken"] = 1.0
            d["kos"] = max(d["kos"], 0.05)
            d["v"] = d["v"] * 0.0
            st["gor"] = {"tur": "kirpi", "kabar": 1.0, "yuvar": 0.0}
            if st["kabar"] <= 0:
                st["yuvar"], st["vurdu"] = s.get("yuvar", 0.9), False
                st["Y"] = self._yon(d["p"], o["p"]).tolist()
                self._fx("yazi", p=d["p"].copy(), yazi="ROLL!")
            return
        if st.get("yuvar", 0) > 0:
            st["yuvar"] = max(0.0, st["yuvar"] - dt)
            d["kirpi_diken"] = 1.0
            d["v"] = np.asarray(st["Y"], float)
            d["kos"] = max(d["kos"], 0.1)
            st["gor"] = {"tur": "kirpi", "kabar": 1.0, "yuvar": 1.0}
            if not st["vurdu"] and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 12:
                st["vurdu"] = True
                self.hasar(oi, s.get("hasar", 7), "kirpi", i)
                o["v"] = np.asarray(st["Y"], float)
                o["kos"] = max(o["kos"], s.get("savur", 0.4))
                self._fx("pow", p=o["p"].copy(), yazi="SPIKED!")
            if st["yuvar"] <= 0:
                d["kirpi_diken"] = 0.0
                st["bek"] = s.get("bek", 2.6)
            return
        d["kirpi_diken"] = 0.0
        st["gor"] = {"tur": "kirpi", "kabar": 0.0, "yuvar": 0.0}
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["kabar"] = s.get("kabarma", 0.6)
        self.olay.append((self.t, "kirpi", 0, i))

    def _s_ters(self, i, s, st, dt):
        """Ters büyücü: asasını çevirip rakibin dünyasını baş aşağı eder. Ters dönen rakip ileri gideceğine geri geri
        kaçar; büyücü bu arada peşine düşüp vurur. Rakibin üstünde dönen ters ok işareti büyünün sürdüğünü gösterir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["gor"] = {"tur": "ters", "O": o["p"].tolist(), "Or": o["r"], "kalan": o.get("ters", 0.0)} if o.get("ters", 0) > 0 else None
        if o.get("ters", 0) > 0:
            d["v"] = self._yon(d["p"], o["p"])          # kaçan rakibin peşinden koşar
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 550):
            return
        st["bek"] = s.get("bek", 4.0)
        o["ters"] = s.get("sure", 1.8)
        self.hasar(oi, s.get("hasar", 4), "ters", i)
        self._fx("pow", p=o["p"].copy(), yazi="REVERSED!")
        self.olay.append((self.t, "ters", 0, i))

    def _s_carsaf(self, i, s, st, dt):
        """Çamaşırcı: ıslak çarşafı rakibin üstüne fırlatır. Çarşafın altında kalan rakip önünü göremez, sağa sola
        sendeler; çarşaf düşerken çamaşırcı onu sıkıp çevirir (SIKMA!) ve rakip fır dönerek hasar yer."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("sarili", 0) > 0:
            st["sarili"] = max(0.0, st["sarili"] - dt)
            st["gor"] = {"tur": "carsaf", "O": o["p"].tolist(), "Or": o["r"], "kalan": st["sarili"]}
            if st["sarili"] <= 0:
                self.hasar(oi, s.get("hasar", 7), "carsaf", i)
                self._fx("pow", p=o["p"].copy(), yazi="SPIN CYCLE!")
                self.olay.append((self.t, "carsaf_sik", 0, i))
                st["gor"], st["bek"] = None, s.get("bek", 3.0)
            return
        st["gor"] = None
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 450):
            return
        st["sarili"] = s.get("sure", 1.6)
        o["bas_don"] = max(o.get("bas_don", 0.0), st["sarili"])
        self._fx("yazi", p=o["p"].copy(), yazi="WHERE AM I?")
        self.olay.append((self.t, "carsaf", 0, i))

    def _s_delik(self, i, s, st, dt):
        """Mini golf topu: arenaya bayraklı bir golf deliği açar. Rakibe çarptığında onu deliğe doğru savurur; rakip
        deliğe yuvarlanırsa içine düşer, bir an kaybolur ve fırlayıp çıkarken sert hasar yer. Delik sonra başka yere taşınır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("H") is None:
            st["H"] = self._rastgele_nokta(140).tolist()
        H = np.asarray(st["H"], float)
        st["icinde"] = max(0.0, st.get("icinde", 0.0) - dt)
        if o["kos"] > 0 and st.get("vurus", 0) > 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - H)) < s.get("delik_r", 70):
            st["vurus"], st["icinde"] = 0.0, s.get("sure", 0.8)
            o["p"] = H.copy()
            o["v"] = o["v"] * 0.0
            o["kos"] = 0.0
            o["donuk"] = max(o["donuk"], st["icinde"])
            self.hasar(oi, s.get("hasar", 11), "delik", i)
            st["D"] = H.tolist()
            self._fx("pow", p=H.copy(), yazi="HOLE IN ONE!")
            self.olay.append((self.t, "delik", 0, i))
            st["H"] = self._rastgele_nokta(140).tolist()
        st["vurus"] = max(0.0, st.get("vurus", 0.0) - dt)
        if st["bek"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 30:
            st["bek"], st["vurus"] = s.get("bek", 1.4), 0.7
            self.hasar(oi, s.get("carp", 3), "golf_carp", i)
            o["v"] = self._yon(o["p"], np.asarray(st["H"], float))
            o["kos"] = max(o["kos"], s.get("savur", 0.6))
            self._fx("yazi", p=o["p"].copy(), yazi="PUTT!")
            self.olay.append((self.t, "golf_vur", 0, i))
        st["gor"] = {"tur": "delik", "H": st["H"], "icinde": st["icinde"], "O": o["p"].tolist(), "vurus": st["vurus"], "D": st.get("D")}

    def _s_harita(self, i, s, st, dt):
        """Haritacı: arenayı kocaman bir harita gibi ortadan katlar. Rakip katlanan kâğıtla birlikte arenanın tam karşı
        ucuna fırlar, başı döner; tam düştüğü yere haritacının pusula iğnesi saplanır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["kat"] = max(0.0, st.get("kat", 0.0) - dt)
        st["gor"] = {"tur": "harita", "kat": st["kat"], "A": st.get("A"), "B": st.get("B")} if st["kat"] > 0 else None
        if st["bek"] > 0 or self._havada(o) or o["bag"] > 0 or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 300):
            return
        B = self._kirp(2 * np.asarray(MERKEZ, float) - o["p"], o["r"] + 10)
        if float(np.linalg.norm(B - o["p"])) < s.get("en_az", 250):
            return
        st["bek"], st["kat"] = s.get("bek", 3.5), 0.7
        st["A"], st["B"] = o["p"].tolist(), B.tolist()
        o["p"] = B.copy()
        o["v"] = o["v"] * 0.0
        o["bas_don"] = max(o.get("bas_don", 0.0), s.get("sersem", 0.6))
        self.hasar(oi, s.get("hasar", 7), "harita", i)
        self._fx("pow", p=B.copy(), yazi="FOLDED!")
        self.olay.append((self.t, "harita", 0, i))

    def _s_terazi(self, i, s, st, dt):
        """Terazi topu: başının üstündeki altın teraziyi tartar. Rakibin canı kendisinden fazlaysa kefe rakibe ağır basar
        ve aradaki farkın bir kısmı rakipten kesilir; geride olan terazi topu en çok o zaman acıtır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["tart"] = max(0.0, st.get("tart", 0.0) - dt)
        egim_ = float(np.clip((o["can"] - d["can"]) / max(1.0, d["maxcan"]) * 3, -1, 1))
        st["gor"] = {"tur": "terazi", "egim": egim_, "tart": st["tart"], "O": o["p"].tolist()}
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["bek"], st["tart"] = s.get("bek", 3.2), 0.6
        fark_ = (o["can"] - d["can"]) / HASAR_KAT
        m_ = min(s.get("en_cok", 14), max(s.get("en_az", 3), fark_ * s.get("oran", 0.3)))
        self.hasar(oi, m_, "terazi", i)
        self._fx("pow", p=o["p"].copy(), yazi="BALANCE!" if fark_ > 0 else "WEIGH IN!")
        self.olay.append((self.t, "terazi", 0, i))

    def _s_dedektif(self, i, s, st, dt):
        """Dedektif: rakibin arkasında bıraktığı ayak izlerini büyüteçle takip eder. Her izi toplayınca bir ipucu bulur;
        üç ipucu birikince dava çözülür: kelepçeyi takar, rakip bir süre kıpırdayamaz ve sert bir ceza yer."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        iz = st.setdefault("izler", [])
        st["iz_t"] = st.get("iz_t", 0.0) - dt
        if st["iz_t"] <= 0 and not self._havada(o) and len(iz) < s.get("en_cok", 4):
            st["iz_t"] = s.get("iz_ara", 0.9)
            iz.append(o["p"].tolist())
        st["kelepce"] = max(0.0, st.get("kelepce", 0.0) - dt)
        if iz and st["kelepce"] <= 0 and d["bag"] <= 0:
            en_ = min(iz, key=lambda q: float(np.linalg.norm(np.asarray(q) - d["p"])))
            if float(np.linalg.norm(np.asarray(en_) - d["p"])) < d["r"] + 50:
                iz.remove(en_)
                st["ipucu"] = st.get("ipucu", 0) + 1
                self._fx("yazi", p=d["p"].copy(), yazi="CLUE!")
                self.olay.append((self.t, "ipucu", st["ipucu"], i))
            else:
                d["v"] = self._yon(d["p"], np.asarray(en_, float))
        if st.get("ipucu", 0) >= s.get("gerek", 3) and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 500):
            st["ipucu"], st["kelepce"] = 0, s.get("sure", 1.2)
            st["K"] = o["p"].tolist()
            o["donuk"] = max(o["donuk"], s.get("sure", 1.2))
            self.hasar(oi, s.get("hasar", 14), "dedektif", i)
            self._fx("pow", p=o["p"].copy(), yazi="CASE CLOSED!")
            self.olay.append((self.t, "kelepce", 0, i))
        st["gor"] = {"tur": "dedektif", "izler": [list(q) for q in iz], "ipucu": st.get("ipucu", 0), "kelepce": st["kelepce"],
                     "K": o["p"].tolist() if st["kelepce"] > 0 else None}

    def _s_bukalemun(self, i, s, st, dt):
        """Bukalemun: üç renk arasında döner. KIRMIZI: öfkelenir, vuruşları çok sert. MAVİ: pulları sertleşir, darbeleri
        yarıya indirir. YEŞİL: yaprakların arasında dinlenip yaralarını sarar. Her renk değişiminde dilini şak diye fırlatır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["renk_t"] = st.get("renk_t", 0.0) - dt
        if st["renk_t"] <= 0:
            st["renk"] = (st.get("renk", -1) + 1) % 3
            st["renk_t"] = s.get("sure", 3.0)
            st["dil"] = 0.3
            if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("dil_r", 320):
                self.hasar(oi, s.get("dil_h", 4), "bukalemun_dil", i)
                st["dil_O"] = o["p"].tolist()
            else:
                st["dil_O"] = None
            self._fx("yazi", p=d["p"].copy(), yazi=("RED RAGE!", "BLUE SCALES!", "GREEN REST!")[st["renk"]])
            self.olay.append((self.t, "bukalemun", st["renk"], i))
        st["dil"] = max(0.0, st.get("dil", 0.0) - dt)
        r_ = st["renk"]
        guc_ = s.get("guc", 1.5) if r_ == 0 else 1.0
        d["guc"] = d.get("guc", 1.0) / st.get("gf", 1.0) * guc_
        st["gf"] = guc_
        d["bukalemun_mavi"] = 1.0 if r_ == 1 else 0.0
        if r_ == 2:
            d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 6) * HASAR_KAT * dt)
        st["gor"] = {"tur": "bukalemun", "renk": r_, "dil": st["dil"], "O": st.get("dil_O")}

    def _s_yay(self, i, s, st, dt):
        """Yay topu: kocaman bir yayın üstüne oturur, sıkışıp sıkışıp BOİNG diye rakibin üstüne fırlar. Yere indikçe
        yeniden zıplar: üst üste üç sekme, her inişte yer sarsılır ama her sekme biraz daha alçak ve zayıf olur."""
        d = self.f[i]
        o = self.f[self._rk(i)]
        if self._havada(d):
            st["gor"] = {"tur": "yay", "sik": 0.0}
            return
        if st.get("sik", 0) > 0:                         # sıkışıyor
            st["sik"] = max(0.0, st["sik"] - dt)
            d["kos"] = max(d["kos"], 0.05)
            d["v"] = d["v"] * 0.0
            st["gor"] = {"tur": "yay", "sik": 1 - st["sik"] / s.get("sikis", 0.5)}
            if st["sik"] > 0:
                return
            st["sekme"] = 0
        elif 0 < st.get("sekme", 3) < 3:                 # indi: sıradaki sekme hemen
            pass
        else:
            st["gor"] = {"tur": "yay", "sik": 0.0}
            if st["bek"] > 0 or d["bag"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 700):
                return
            st["sik"], st["bek"] = s.get("sikis", 0.5), s.get("bek", 3.2)
            self.olay.append((self.t, "yay_kur", 0, i))
            return
        k_ = st["sekme"]
        st["sekme"] = k_ + 1
        hedef = self._kirp(o["p"] + o["v"] * o["hiz"] * 0.3, d["r"])
        sure_ = s.get("sure", 0.6) * (1 - 0.2 * k_)
        d["hava"] = d["hava_top"] = sure_
        d["hava_a"], d["hava_b"], d["hava_c"] = d["p"].copy(), hedef, None
        d["inis_s"] = {"r": s.get("r", 150) * (1 - 0.2 * k_), "hasar": s.get("hasar", 8) * (1 - 0.3 * k_), "t": "yay"}
        self._fx("yazi", p=d["p"].copy(), yazi="BOING!")
        self.olay.append((self.t, "yay", 0, i))

    def _s_kaleci(self, i, s, st, dt):
        """Kaleci: kocaman eldivenleriyle rakibe doğru plonjon yapar. Uçarken yolundaki mermileri havada yakalayıp tutar,
        rakibe yetişirse eldivenle yumruklayıp uzağa savurur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("dal", 0) > 0:
            st["dal"] = max(0.0, st["dal"] - dt)
            Y = np.asarray(st["Y"], float)
            d["v"] = Y.copy()
            d["kos"] = max(d["kos"], 0.05)
            d["p"] = d["p"] + Y * s.get("hiz", 900) * dt
            once_ = len(self.mermi)
            self.mermi = [m for m in self.mermi if m["sahip"] == i or float(np.linalg.norm(np.asarray(m["p"], float) - d["p"])) > d["r"] + 90]
            if len(self.mermi) < once_:
                self._fx("yazi", p=d["p"].copy(), yazi="SAVE!")
                self.olay.append((self.t, "kaleci_tut", 0, i))
            if not st.get("vurdu") and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 40:
                st["vurdu"] = True
                self.hasar(oi, s.get("hasar", 8), "kaleci", i)
                o["v"] = Y.copy()
                o["kos"] = max(o["kos"], s.get("savur", 0.45))
                self._fx("pow", p=o["p"].copy(), yazi="PUNCH!")
            st["gor"] = {"tur": "kaleci", "Y": st["Y"], "u": 1 - st["dal"] / s.get("sure", 0.35)}
            return
        st["gor"] = None
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 380):
            return
        st["bek"], st["dal"], st["vurdu"] = s.get("bek", 2.0), s.get("sure", 0.35), False
        st["Y"] = self._yon(d["p"], o["p"]).tolist()
        self._fx("yazi", p=d["p"].copy(), yazi="DIVE!")
        self.olay.append((self.t, "kaleci", 0, i))

    def _s_vergi(self, i, s, st, dt):
        """Muhasebeci: hesap makinesini tıkırdatır, rakibine vergi faturası keser: rakip o anki canının bir yüzdesini öder.
        Canı çok olan çok öder; muhasebeci her tahsilatta biraz da kendine pay ayırır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["fis"] = max(0.0, st.get("fis", 0.0) - dt)
        st["gor"] = {"tur": "vergi", "fis": st["fis"], "O": o["p"].tolist(), "Or": o["r"], "tik": st["bek"]}
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["bek"], st["fis"] = s.get("bek", 3.0), 0.8
        ode = o["can"] * s.get("oran", 0.1) / HASAR_KAT
        alinan = self.hasar(oi, max(1.0, ode), "vergi", i)
        d["can"] = min(d["maxcan"], d["can"] + (alinan or 0) * s.get("pay", 0.3))
        self._fx("pow", p=o["p"].copy(), yazi="TAX!")
        self.olay.append((self.t, "vergi", 0, i))

    def _s_supur(self, i, s, st, dt):
        """Süpürge topu: önündeki yarım daireyi kocaman bir süpürgeyle tek hamlede süpürür. Süpürülen rakip toz bulutuyla
        savrulur; rakibin yere bıraktığı tuzaklar, alanlar ve havadaki mermileri de çöp gibi süpürülüp yok olur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["supur"] = max(0.0, st.get("supur", 0.0) - dt)
        st["gor"] = {"tur": "supur", "Y": st.get("Y", [1.0, 0.0]), "u": 1 - st["supur"] / 0.4} if st["supur"] > 0 else None
        if st["bek"] > 0 or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 300):
            return
        st["bek"], st["supur"] = s.get("bek", 2.4), 0.4
        Y = self._yon(d["p"], o["p"])
        st["Y"] = Y.tolist()
        R = s.get("r", 260)

        def onunde(p_):
            f_ = np.asarray(p_, float) - d["p"]
            uz_ = float(np.linalg.norm(f_))
            return uz_ < R and (uz_ < 1e-6 or float(np.dot(f_ / uz_, Y)) > 0.35)
        if not self._havada(o) and onunde(o["p"]):
            self.hasar(oi, s.get("hasar", 4), "supur", i)
            o["v"] = Y.copy()
            o["kos"] = max(o["kos"], s.get("savur", 0.5))
            self._fx("pow", p=o["p"].copy(), yazi="SWEEP!")
        once_ = len(self.mermi) + len(self.alan)
        self.mermi = [m for m in self.mermi if m["sahip"] == i or not onunde(m["p"])]
        self.alan = [z for z in self.alan if z.get("sahip") == i or not onunde(z["p"])]
        if len(self.mermi) + len(self.alan) < once_:
            self._fx("yazi", p=d["p"] + Y * 120, yazi="CLEANED!")
        self.olay.append((self.t, "supur", 0, i))

    def _s_sancak(self, i, s, st, dt):
        """Sancaktar: dev savaş sancağını yere saplar. Sancağın gölgesinde dururken vuruşları güçlenir;
        sancağın alanına giren rakibin dizleri ağırlaşır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        guc_ = 1.0
        if st.get("dikili", 0) > 0:
            st["dikili"] -= dt
            P = np.array(st["P"])
            R = s.get("r", 210)
            if float(np.linalg.norm(d["p"] - P)) < R:
                guc_ = s.get("guc", 1.4)
                st["tik"] = st.get("tik", 0.0) - dt
                if st["tik"] <= 0:
                    st["tik"] = 0.5
                    d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 1.0))
            if not self._havada(o) and float(np.linalg.norm(o["p"] - P)) < R:
                o["yavas"] = max(o["yavas"], 0.2)
            st["gor"] = {"tur": "sancak", "P": st["P"], "R": R, "kalan": st["dikili"], "ic": guc_ > 1.0}
            if st["dikili"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.5)
        elif st["bek"] <= 0:
            st["dikili"], st["P"] = s.get("sure", 6.0), self._kirp(d["p"].copy(), 60).tolist()
            self._fx("pow", p=d["p"].copy(), yazi="RALLY!")
            self.olay.append((self.t, "sancak", 0, i))
        d["guc"] = d.get("guc", 1.0) / st.get("gf", 1.0) * guc_          # önceki çarpanı geri al, yenisini uygula
        st["gf"] = guc_

    def _s_halter(self, i, s, st, dt):
        """Halterci: dev halteri başının üstüne kaldırır; kaldırırken kaskatı kesilir, gelen darbelerin yarısını hissetmez.
        Sonra halteri yere GÜM diye çarpar: yer çatlar, yakındaki rakip savrulup bir an sersemler."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kaldir", 0) > 0:
            st["kaldir"] -= dt
            d["halter_zirh"] = st["kaldir"]
            d["v"] = d["v"] * 0.0 + self._yon(d["p"], o["p"]) * 0.05
            st["gor"] = {"tur": "halter", "u": 1 - st["kaldir"] / s.get("sure", 0.9), "carp": 0.0}
            if st["kaldir"] <= 0:
                d["halter_zirh"] = 0.0
                R = s.get("r", 230)
                self._leke(d["p"], "catlak", R * 0.8)
                self.alan.append({"p": d["p"].copy(), "r": R, "hasar": 0, "sahip": i, "tur": "patlama", "sekil": "inis", "yas": 0.0})
                if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < R + o["r"]:
                    self.hasar(oi, s.get("hasar", 9), "halter", i)
                    o["v"] = self._yon(d["p"], o["p"])
                    o["kos"] = max(o["kos"], 0.35)
                    o["donuk"] = max(o["donuk"], s.get("sersem", 0.4))
                self._fx("pow", p=d["p"].copy(), yazi="SLAM!")
                self.olay.append((self.t, "halter_carp", 0, i))
                st["bek"], st["carp_t"] = s.get("bek", 2.2), self.t
            return
        st["gor"] = {"tur": "halter", "u": 0.0, "carp": max(0.0, 0.4 - (self.t - st.get("carp_t", -9)))} if self.t - st.get("carp_t", -9) < 0.4 else None
        if st["bek"] > 0 or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 380):
            return
        st["kaldir"] = s.get("sure", 0.9)
        self.olay.append((self.t, "halter_kaldir", 0, i))

    def _s_kurma(self, i, s, st, dt):
        """Kurmalı oyuncak top: sırtındaki anahtar tık tık kurulur, top yerinde titrer. Kurgu bitince deli gibi fırlar:
        zikzak çizerek koşar, çarptığı rakibi savurur; zemberek boşalınca yeniden kurulmaya başlar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kur", 0) > 0:
            st["kur"] -= dt
            d["v"] = d["v"] * 0.0 + self._yon(d["p"], o["p"]) * 0.05
            st["gor"] = {"tur": "kurma", "faz": 0, "u": 1 - st["kur"] / s.get("kurma", 0.9)}
            if st["kur"] <= 0:
                st["kos"], st["zik"] = s.get("sure", 2.0), 0.0
                self.olay.append((self.t, "kurma_bosal", 0, i))
            return
        if st.get("kos", 0) > 0:
            st["kos"] -= dt
            st["zik"] -= dt
            if st["zik"] <= 0:
                st["zik"] = s.get("zik", 0.3)
                a_ = math.atan2(o["p"][1] - d["p"][1], o["p"][0] - d["p"][0]) + self.rnd.uniform(-0.7, 0.7)
                d["v"] = np.array([math.cos(a_), math.sin(a_)])
            d["kos"] = max(d["kos"], 0.1)
            st["vur_bek"] = st.get("vur_bek", 0.0) - dt
            if not self._havada(o) and st["vur_bek"] <= 0 and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 8:
                st["vur_bek"] = 0.45
                self.hasar(oi, s.get("hasar", 5), "kurma", i)
                o["v"] = self._yon(d["p"], o["p"])
                o["kos"] = max(o["kos"], 0.3)
                self._fx("pow", p=o["p"].copy(), yazi="ZOOM!")
                self.olay.append((self.t, "kurma_carp", 0, i))
            st["gor"] = {"tur": "kurma", "faz": 1, "u": st["kos"] / s.get("sure", 2.0)}
            if st["kos"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 1.0)
            return
        if st["bek"] > 0:
            return
        st["kur"] = s.get("kurma", 0.9)
        self.olay.append((self.t, "kurma", 0, i))

    def _s_hiz_cal(self, i, s, st, dt):
        """Hız hırsızı: rakibine mavi bir enerji kancası atar, onun hızından bir parça çalıp kendine ekler. Çaldıkça rakip
        ağırlaşır, hırsız şimşek gibi olur; çalınan hız birkaç saniyede sahibine geri döner."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        yigin = st.get("yigin", 0)
        st["sonum"] = st.get("sonum", 0.0) - dt
        if yigin > 0 and st["sonum"] <= 0:                              # çalınan hız yavaşça geri döner
            yigin -= 1
            st["sonum"] = s.get("donus", 3.0)
        st["cek"] = max(0.0, st.get("cek", 0.0) - dt)
        if st["bek"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 420):
            st["bek"] = s.get("bek", 1.4)
            yigin = min(s.get("en_cok", 4), yigin + 1)
            st["sonum"], st["cek"] = s.get("donus", 3.0), 0.4
            self.hasar(oi, s.get("hasar", 2), "hiz_cal", i)
            self._fx("yazi", p=o["p"].copy(), yazi="SPEED STOLEN!")
            self.olay.append((self.t, "hiz_cal", 0, i))
        if st.get("fo_i", oi) != oi:                                    # hedef değişti (kalabalık maç): eski rakibin hızını geri ver
            eski_ = self.f[st["fo_i"]]
            eski_["hiz"] = eski_["hiz"] / st.get("fo", 1.0)
            st["fo"] = 1.0
        st["fo_i"] = oi
        fo_ = 1 - s.get("cal", 0.12) * yigin                            # önceki çarpanı geri al, yenisini uygula
        fd_ = 1 + s.get("kazan", 0.1) * yigin
        o["hiz"] = o["hiz"] / st.get("fo", 1.0) * fo_
        d["hiz"] = d["hiz"] / st.get("fd", 1.0) * fd_
        st["fo"], st["fd"], st["yigin"] = fo_, fd_, yigin
        st["gor"] = {"tur": "hiz_cal", "yigin": yigin, "cek": st["cek"], "O": o["p"].tolist()} if (yigin or st["cek"] > 0) else None

    def _s_eskrim(self, i, s, st, dt):
        """Eskrimci: önce savunma duruşu alır; o sırada gelen ilk darbeyi kılıcıyla karşılar (PARRY!) ve anında karşılık verir.
        Savunma boşa giderse ileri atılıp dümdüz bir hamle yapar (TOUCHE!)."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if d.get("parry_karsi") is not None:                              # darbe karşılandı: karşı saldırı
            d["parry_karsi"] = None
            st["durus"] = 0.0
            self.hasar(oi, s.get("karsi", 9), "eskrim", i)
            o["v"] = self._yon(d["p"], o["p"])
            o["kos"] = max(o["kos"], 0.35)
            o["donuk"] = max(o["donuk"], 0.3)
            self._fx("pow", p=o["p"].copy(), yazi="PARRY!")
            self.olay.append((self.t, "eskrim_parry", 0, i))
            st["gor"], st["bek"] = {"tur": "eskrim", "faz": 2, "Y": self._yon(d["p"], o["p"]).tolist(), "t0": self.t}, s.get("bek", 1.6)
            return
        if st.get("durus", 0) > 0:
            st["durus"] -= dt
            d["v"] = d["v"] * 0.0 + self._yon(d["p"], o["p"]) * 0.05
            st["gor"] = {"tur": "eskrim", "faz": 0, "Y": self._yon(d["p"], o["p"]).tolist(), "t0": self.t}
            if st["durus"] <= 0:                                          # kimse saldırmadı: hamle
                d["parry"] = 0.0
                Y = self._yon(d["p"], o["p"])
                d["v"], d["kos"] = Y, max(d["kos"], 0.3)
                st["hamle"] = 0.3
                self.olay.append((self.t, "eskrim_hamle", 0, i))
            return
        if st.get("hamle", 0) > 0:
            st["hamle"] -= dt
            st["gor"] = {"tur": "eskrim", "faz": 1, "Y": d["v"].tolist(), "t0": self.t}
            if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 70:
                st["hamle"] = 0.0
                self.hasar(oi, s.get("hamle_h", 6), "eskrim", i)
                self._fx("yazi", p=o["p"].copy(), yazi="TOUCHE!")
                self.olay.append((self.t, "eskrim_vur", 0, i))
            if st["hamle"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 1.6)
            return
        if st.get("gor") and st["gor"].get("faz") == 2 and self.t - st["gor"]["t0"] > 0.4:
            st["gor"] = None
        if st["bek"] > 0 or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 420):
            return
        st["durus"] = s.get("durus", 0.9)
        d["parry"] = s.get("durus", 0.9)
        self.olay.append((self.t, "eskrim_durus", 0, i))

    def _s_misir(self, i, s, st, dt):
        """Patlamış mısır topu: ısınıp kızarır, sonra etrafına mısır taneleri saçar. Yere düşen taneye basan rakibin
        ayağının altında tane PAT diye patlar: rakip havaya sıçrayıp küt diye düşer."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        taneler = [t_ for t_ in st.get("taneler", []) if self.t - t_[2] < s.get("omur", 6.0)]
        patlayan = [p_ for p_ in st.get("patlayan", []) if self.t - p_[2] < 0.6]
        kalan = []
        for t_ in taneler:
            if not self._havada(o) and float(np.linalg.norm(o["p"] - np.array(t_[:2]))) < o["r"] + 22:
                ucus_ = s.get("ucus", 0.45)
                o["hava"] = o["hava_top"] = ucus_
                o["hava_a"] = o["p"].copy()
                o["hava_b"] = self._kirp(o["p"] + self._yon(np.array(t_[:2]), o["p"]) * 90, o["r"])
                o["inis_s"] = {"t": "trambolin", "hasar": s.get("hasar", 4), "sahip": i, "r": 0}
                patlayan.append([t_[0], t_[1], self.t])
                self._fx("yazi", p=o["p"].copy(), yazi="POP!")
                self.olay.append((self.t, "misir_pat", 0, i))
            else:
                kalan.append(t_)
        st["taneler"], st["patlayan"] = kalan, patlayan
        isin_ = max(0.0, st.get("isin", 0.0))
        if isin_ > 0:
            st["isin"] = isin_ - dt
            if st["isin"] <= 0:
                for q_ in range(s.get("adet", 6)):
                    a_ = q_ * 2 * math.pi / s.get("adet", 6) + self.rnd.uniform(-0.3, 0.3)
                    P = self._kirp(d["p"] + np.array([math.cos(a_), math.sin(a_)]) * self.rnd.uniform(120, s.get("menzil", 300)), 30)
                    st["taneler"].append([float(P[0]), float(P[1]), self.t])
                self.olay.append((self.t, "misir_sac", 0, i))
                st["bek"] = s.get("bek", 2.6)
        st["gor"] = {"tur": "misir", "taneler": [t_[:2] for t_ in st["taneler"]], "patlayan": [(p_[0], p_[1], self.t - p_[2]) for p_ in patlayan],
                     "isin": max(0.0, st.get("isin", 0.0))}
        if st["bek"] > 0 or isin_ > 0 or len(st["taneler"]) > s.get("en_fazla", 8):
            return
        st["isin"] = s.get("isinma", 0.8)

    def _s_cambaz(self, i, s, st, dt):
        """İp cambazı: arenanın bir ucundan öbürüne, rakibin tam önünden geçen gergin bir ip çeker. İpe takılan rakip tökezleyip
        yüzüstü kapaklanır; cambaz ise ipin üstünde dengede koşar, ipe değdikçe hızlanır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("ip", 0) > 0:
            st["ip"] -= dt
            A, B = np.array(st["A"]), np.array(st["B"])
            st["tak_bek"] = st.get("tak_bek", 0.0) - dt
            if not self._havada(o) and self._seg(A, B, o["p"], o["r"] * 0.7) and st["tak_bek"] <= 0:
                st["tak_bek"] = s.get("aralik", 1.0)
                self.hasar(oi, s.get("hasar", 5), "ip", i)
                o["donuk"] = max(o["donuk"], s.get("don", 0.5))
                self._fx("pow", p=o["p"].copy(), yazi="TRIPPED!")
                self.olay.append((self.t, "cambaz_takil", 0, i))
            if self._seg(A, B, d["p"], d["r"] * 0.7):
                d["kos"] = max(d["kos"], 0.15)
            st["gor"] = {"tur": "cambaz", "A": st["A"], "B": st["B"], "kalan": st["ip"]}
            if st["ip"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.0)
            return
        if st["bek"] > 0:
            return
        on_ = o["p"] + o["v"] * min(1.0, o["hiz"] / 300) * s.get("on", 70)
        if abs(o["v"][0]) > abs(o["v"][1]):                               # rakip yatay gidiyorsa ip dikey gerilir
            A, B = np.array([on_[0], AY0 + 20]), np.array([on_[0], AY0 + AS - 20])
        else:
            A, B = np.array([AX0 + 20, on_[1]]), np.array([AX0 + AS - 20, on_[1]])
        st["ip"], st["A"], st["B"] = s.get("sure", 3.5), A.tolist(), B.tolist()
        self.olay.append((self.t, "cambaz", 0, i))

    def _s_isik(self, i, s, st, dt):
        """Trafik polisi: düdüğünü öttürür, başının üstündeki trafik lambası yeşil, sarı, kırmızı döner. Sarıda rakip
        yavaşlar; kırmızıda kıpırdayan rakip düdük yer, ceza alır ve bir an durdurulur."""
        oi = self._rk(i)
        o = self.f[oi]
        st["lamba_t"] = st.get("lamba_t", 0.0) + dt
        yesil, sari, kirmizi = s.get("yesil", 1.6), s.get("sari", 0.6), s.get("kirmizi", 1.4)
        u_ = st["lamba_t"] % (yesil + sari + kirmizi)
        renk = 0 if u_ < yesil else (1 if u_ < yesil + sari else 2)
        if renk != st.get("renk"):
            st["renk"] = renk
            if renk == 2:
                self.olay.append((self.t, "isik_kirmizi", 0, i))
        onceki = np.array(st.get("onceki", o["p"].tolist()))
        hiz_ = float(np.linalg.norm(o["p"] - onceki)) / max(dt, 1e-6)
        st["onceki"] = o["p"].tolist()
        st["ceza_bek"] = st.get("ceza_bek", 0.0) - dt
        if renk == 1 and not self._havada(o):
            o["yavas"] = max(o["yavas"], 0.15)
        if renk == 2 and not self._havada(o) and hiz_ > s.get("esik", 120) and st["ceza_bek"] <= 0:
            st["ceza_bek"] = s.get("ceza_ara", 0.7)
            self.hasar(oi, s.get("hasar", 5), "trafik", i)
            o["donuk"] = max(o["donuk"], s.get("dur", 0.35))
            self._fx("pow", p=o["p"].copy(), yazi="RED LIGHT!")
            self.olay.append((self.t, "isik_ceza", 0, i))
        st["gor"] = {"tur": "isik", "renk": renk, "O": o["p"].tolist(), "Or": o["r"]}

    def _s_matrus(self, i, s, st, dt):
        """Matruşka topu: iç içe bebeklerden oluşur. Canı her eşiğin altına inince dış kabuğu PAT! diye ikiye açılır:
        kabuk parçaları çevresindekini savurup yaralar, içinden çıkan daha küçük bebek bir an dokunulmaz ve daha hızlıdır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        esikler = s.get("esikler", (0.66, 0.33))
        kat = st.get("kat", 0)
        st["acil"] = max(0.0, st.get("acil", 0.0) - dt)
        if kat < len(esikler) and d["can"] < esikler[kat] * d["maxcan"]:
            st["kat"] = kat + 1
            st["acil"] = 0.7
            d["dokunulmaz"] = max(d["dokunulmaz"], s.get("koru", 0.6))
            d["hiz"] *= s.get("hizlan", 1.15)
            if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("r", 230) + o["r"]:
                self.hasar(oi, s.get("hasar", 7), "kabuk", i)
                o["v"] = self._yon(d["p"], o["p"])
                o["kos"] = max(o["kos"], 0.35)
            self._fx("pow", p=d["p"].copy(), yazi="SHELL POP!")
            self.olay.append((self.t, "matrus_ac", 0, i))
        st["gor"] = {"tur": "matrus", "kat": st.get("kat", 0), "n": len(esikler), "acil": st["acil"]}

    def _s_hipnoz(self, i, s, st, dt):
        """Hipnozcu: cep saatini sallar, rakibin gözlerinde sarmallar döner. Hipnoz olan rakip uyurgezer gibi kendi isteğiyle
        hipnozcuya doğru yürür, tam dönen asasının önüne gelir; bir vuruş alınca kendine gelir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if o.get("hipnoz", 0) > 0:
            st["gor"] = {"tur": "hipnoz", "O": o["p"].tolist(), "Or": o["r"], "kalan": o["hipnoz"]}
            if float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 20:     # dibine geldi: uyanır
                o["hipnoz"] = 0.0
                self.hasar(oi, s.get("uyan_h", 6), "hipnoz", i)
                self._fx("pow", p=o["p"].copy(), yazi="SNAP!")
                self.olay.append((self.t, "hipnoz_uyan", 0, i))
            return
        if st.get("gor"):
            st["gor"], st["bek"] = None, s.get("bek", 3.0)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 600):
            return
        o["hipnoz"], o["hipnoz_i"] = s.get("sure", 1.8), i
        st["gor"] = {"tur": "hipnoz", "O": o["p"].tolist(), "Or": o["r"], "kalan": o["hipnoz"]}
        self._fx("yazi", p=o["p"].copy(), yazi="SLEEPY...")
        self.olay.append((self.t, "hipnoz", 0, i))

    def _s_kaleydo(self, i, s, st, dt):
        """Kaleydoskop topu: rakibin çevresinde dönen renkli ayna parçalarından bir kaleydoskop açar. İçine bakan rakibin
        başı döner: yönünü şaşırır, fır dönerek sendeler ve her parıltıda biraz can kaybeder."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("donus", 0) > 0:
            st["donus"] -= dt
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0:
                st["tik"] = s.get("aralik", 0.7)
                if not self._havada(o):
                    self.hasar(oi, s.get("hasar", 2), "kaleydo", i)
            st["gor"] = {"tur": "kaleydo", "O": o["p"].tolist(), "Or": o["r"], "kalan": st["donus"]}
            if st["donus"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.4)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 560):
            return
        st["donus"] = s.get("sure", 2.4)
        o["bas_don"] = max(o.get("bas_don", 0.0), s.get("sure", 2.4))
        self._fx("yazi", p=o["p"].copy(), yazi="DIZZY!")
        self.olay.append((self.t, "kaleydo", 0, i))

    def _s_kum_saati(self, i, s, st, dt):
        """Kum saati bekçisi: rakibin olduğu yere bir kum saati diker ve rakibi damgalar. Kumlar akarken rakip nereye kaçarsa
        kaçsın, son tane düşünce zaman onu geri çeker: rakip damgalandığı yere ışınlanır, ne kadar uzağa kaçtıysa o kadar acır."""
        oi = self._rk(i)
        o = self.f[oi]
        d = self.f[i]
        if st.get("akis", 0) > 0:
            st["akis"] -= dt
            st["iz_t"] = st.get("iz_t", 0.0) - dt
            if st["iz_t"] <= 0:
                st["iz_t"] = 0.12
                st["iz"] = (st["iz"] + [o["p"].tolist()])[-24:]
            A = np.array(st["A"])
            st["gor"] = {"tur": "kum_saati", "A": st["A"], "iz": st["iz"], "u": 1 - st["akis"] / s.get("sure", 2.2), "O": o["p"].tolist(), "Or": o["r"]}
            if st["akis"] <= 0:
                if not self._havada(o):
                    uz = float(np.linalg.norm(o["p"] - A))
                    self._fx("isinlan", a=o["p"].copy(), b=A.copy(), renk=(80, 190, 230))
                    o["p"] = self._kirp(A.copy(), o["r"])
                    self.hasar(oi, min(s.get("en_cok", 14), s.get("taban", 3) + uz / s.get("bolen", 45)), "zaman", i)
                    o["donuk"] = max(o["donuk"], s.get("sersem", 0.35))
                    self._fx("pow", p=o["p"].copy(), yazi="TIME'S UP!")
                    self.olay.append((self.t, "kum_geri", 0, i))
                st["gor"], st["bek"] = None, s.get("bek", 2.2)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 700):
            return
        st["akis"], st["A"], st["iz"], st["iz_t"] = s.get("sure", 2.2), o["p"].tolist(), [o["p"].tolist()], 0.12
        self.olay.append((self.t, "kum_saati", 0, i))

    def _s_hap(self, i, s, st, dt):
        """Eczacı: sırayla renkli haplarını yutar. Kırmızı hap canını tazeler, mavi hap onu fırtına gibi koşturur, yeşil
        hap ise rakibin ayağının dibine uyku tozu bulutu yapar: içinde kalan rakip esner, ağırlaşır ve bir an uyuklar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["son"] = max(0.0, st.get("son", 0.0) - dt)
        if st.get("uyku", 0) > 0:
            st["uyku"] -= dt
            P = np.array(st["P"])
            st["tik"] = st.get("tik", 0.0) - dt
            if not self._havada(o) and float(np.linalg.norm(o["p"] - P)) < s.get("r", 150) + o["r"] * 0.5:
                o["yavas"] = max(o["yavas"], 0.3)
                if st["tik"] <= 0:
                    st["tik"] = 1.0
                    self.hasar(oi, s.get("uyku_h", 2), "uyku", i)
                    o["donuk"] = max(o["donuk"], 0.35)
                    self._fx("yazi", p=o["p"].copy(), yazi="ZZZ...")
                    self.olay.append((self.t, "hap_uyku", 0, i))
        st["gor"] = {"tur": "hap", "renk": st.get("renk", -1), "son": st["son"],
                     "P": st.get("P"), "uyku": max(0.0, st.get("uyku", 0)), "R": s.get("r", 150)}
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 1.8)
        st["renk"] = st.get("sira", 0) % 3
        st["sira"] = st.get("sira", 0) + 1
        st["son"] = 0.6
        if st["renk"] == 0:
            d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 4))
            if self.kayit:
                self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, f"+{s.get('iyi', 4):g}", self.t, "iyi"])
            self.olay.append((self.t, "hap_kirmizi", 0, i))
        elif st["renk"] == 1:
            d["v"] = self._yon(d["p"], o["p"])
            d["kos"] = max(d["kos"], s.get("kos", 0.7))
            self.olay.append((self.t, "hap_mavi", 0, i))
        else:
            st["uyku"], st["P"], st["tik"] = s.get("uyku_sure", 3.0), self._kirp(o["p"].copy(), 60).tolist(), 0.4
            self.olay.append((self.t, "hap_yesil", 0, i))

    def _s_ay_evre(self, i, s, st, dt):
        """Ay topu: evreleri döner. Yeni ayda karanlığa karışır, gelen darbelerin yarısı ıskalar; yarım ayda sakindir;
        dolunayda parlar, rakibi kendine çeker ve vuruşları güçlenir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["ay_t"] = st.get("ay_t", 0.0) + dt
        evre = int(st["ay_t"] / s.get("sure", 2.5)) % 3
        if evre != d.get("ay_evre"):
            d["ay_evre"] = evre
            self._fx("yazi", p=d["p"].copy(), yazi=("NEW MOON!", "HALF MOON", "FULL MOON!")[evre])
            self.olay.append((self.t, ("ay_yeni", "ay_yarim", "ay_dolun")[evre], 0, i))
        if evre == 2 and not self._havada(o):
            uz = float(np.linalg.norm(o["p"] - d["p"]))
            if d["r"] + o["r"] + 20 < uz < s.get("cekim_r", 380):
                o["p"] = self._kirp(o["p"] + self._yon(o["p"], d["p"]) * s.get("cek", 170) * dt, o["r"])
        st["gor"] = {"tur": "ay", "evre": evre, "u": (st["ay_t"] % s.get("sure", 2.5)) / s.get("sure", 2.5), "R": s.get("cekim_r", 380)}

    def _s_kok(self, i, s, st, dt):
        """Kök druidi: asasını yere vurur, topraktan fışkıran kökler yerin altından rakibe doğru ilerler. Kök yetişirse rakibin
        ayaklarına dolanır: rakip bir süre yerinden kıpırdayamaz (yine de vurabilir), kökler sıktıkça can kaybeder."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("bagli", 0) > 0:                                       # kökler sarmış: rakip yerine çakılı
            st["bagli"] -= dt
            if not self._havada(o):
                o["p"] = np.array(st["O"])
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0:
                st["tik"] = s.get("aralik", 0.4)
                self.hasar(oi, s.get("hasar", 2), "kok", i)
            st["gor"] = {"tur": "kok", "iz": st["iz"], "bagli": True, "O": st["O"], "Or": o["r"], "kalan": st["bagli"]}
            if st["bagli"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.4)
            return
        if st.get("ilerle", 0) > 0:                                      # kökler yerin altından ilerliyor
            st["ilerle"] -= dt
            H = np.array(st["H"])
            H = H + self._yon(H, o["p"]) * s.get("hiz", 620) * dt
            st["H"] = self._kirp(H, 30).tolist()
            st["iz"] = (st["iz"] + [st["H"]])[-40:]
            if not self._havada(o) and float(np.linalg.norm(o["p"] - H)) < o["r"] + 30:
                st["ilerle"], st["bagli"], st["O"] = 0.0, s.get("sure", 1.5), o["p"].tolist()
                self._fx("yazi", p=o["p"].copy(), yazi="ROOTED!")
                self.olay.append((self.t, "kok_sar", 0, i))
            elif st["ilerle"] <= 0:
                st["bek"] = s.get("bek", 2.4) * 0.6
            st["gor"] = {"tur": "kok", "iz": st["iz"], "bagli": False, "O": st["H"], "Or": o["r"], "kalan": 1.0}
            if st["ilerle"] <= 0 and st.get("bagli", 0) <= 0:
                st["gor"] = None
            return
        if st["bek"] > 0:
            return
        st["ilerle"], st["H"], st["iz"] = s.get("menzil_t", 1.3), d["p"].tolist(), [d["p"].tolist()]
        self.olay.append((self.t, "kok", 0, i))

    def _s_tokmak(self, i, s, st, dt):
        """Hakim: tokmağını vurur, rakibin çevresine tahta korkuluklu bir kürsü çemberi kurulur. Rakip karar bitene kadar
        çemberde kalmak zorundadır; dışarı adım atarsa ORDER! diye geri çekilir ve ceza yer."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("dava", 0) > 0:
            st["dava"] -= dt
            P = np.array(st["P"])
            R = s.get("r", 170)
            st["ceza_bek"] = st.get("ceza_bek", 0.0) - dt
            if not self._havada(o) and float(np.linalg.norm(o["p"] - P)) > R - o["r"] * 0.3:
                o["p"] = self._kirp(P + self._yon(P, o["p"]) * R * 0.35, o["r"])     # dışarı çıkamaz: hep geri çekilir
                if st["ceza_bek"] <= 0:
                    st["ceza_bek"] = s.get("ceza_ara", 0.9)
                    self.hasar(oi, s.get("ceza", 6), "hakim", i)
                    o["donuk"] = max(o["donuk"], 0.25)
                    self._fx("pow", p=o["p"].copy(), yazi="ORDER!")
                    self.olay.append((self.t, "tokmak_ceza", 0, i))
            st["gor"] = {"tur": "tokmak", "P": st["P"], "R": R, "kalan": st["dava"], "u": 1 - st["dava"] / s.get("sure", 3.5)}
            if st["dava"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.8)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["dava"], st["P"] = s.get("sure", 3.5), self._kirp(o["p"].copy(), s.get("r", 170) * 0.5).tolist()
        self._fx("pow", p=d["p"].copy(), yazi="BANG!")
        self.olay.append((self.t, "tokmak", 0, i))

    def _s_surpriz(self, i, s, st, dt):
        """Sürpriz kutusu topu: rakibin yoluna kurdeleli hediye kutuları bırakır. Kutuya değen rakip ne çıkacağını bilmez:
        yaylı palyaço kafası yumruk atar, konfeti gözünü kapar ya da kömür ayağına dolanıp yavaşlatır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        kut = [k_ for k_ in st.get("kutular", []) if self.t - k_["t"] < s.get("omur", 7.0)]
        acilan = [a_ for a_ in st.get("acilan", []) if self.t - a_["t"] < 0.7]
        kalan = []
        for k_ in kut:
            if not self._havada(o) and float(np.linalg.norm(o["p"] - np.array(k_["p"]))) < o["r"] + 36:
                tur_ = self.rnd.choice(("yay", "konfeti", "komur"))
                if tur_ == "yay":
                    self.hasar(oi, s.get("yay_h", 8), "surpriz", i)
                    o["v"] = self._yon(np.array(k_["p"]), o["p"])
                    o["kos"] = max(o["kos"], 0.4)
                elif tur_ == "konfeti":
                    self.hasar(oi, s.get("konfeti_h", 3), "surpriz", i)
                    o["donuk"] = max(o["donuk"], 0.55)
                else:
                    self.hasar(oi, s.get("komur_h", 4), "surpriz", i)
                    o["yavas"] = max(o["yavas"], 1.6)
                self._fx("pow", p=o["p"].copy(), yazi="SURPRISE!")
                acilan.append({"p": k_["p"], "t": self.t, "tur": tur_})
                self.olay.append((self.t, "surpriz_" + tur_, 0, i))
            else:
                kalan.append(k_)
        st["kutular"], st["acilan"] = kalan, acilan
        st["gor"] = {"tur": "surpriz", "kutular": [k_["p"] for k_ in kalan],
                     "acilan": [(a_["p"], self.t - a_["t"], a_["tur"]) for a_ in acilan]} if (kalan or acilan) else None
        if st["bek"] > 0 or len(kalan) >= s.get("en_fazla", 3):
            return
        st["bek"] = s.get("bek", 1.5)
        on_ = o["p"] + o["v"] * min(1.0, o["hiz"] / 300) * s.get("on", 160)
        P = self._kirp(on_ + np.array([self.rnd.uniform(-40, 40), self.rnd.uniform(-40, 40)]), 50)
        st["kutular"].append({"p": P.tolist(), "t": self.t})
        self.olay.append((self.t, "surpriz_birak", 0, i))

    def _s_fener_kule(self, i, s, st, dt):
        """Fener muhafızı: olduğu yere çizgili bir fener kulesi diker; tepesindeki güçlü ışık arenayı dönerek tarar. Işığa
        yakalanan rakibin gözü kamaşır: yavaşlar, ışık her değdiğinde biraz yanar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kule", 0) > 0:
            st["kule"] -= dt
            st["aci_f"] = st.get("aci_f", 0.0) + s.get("donus", 2.0) * dt
            P = np.array(st["P"])
            Y = np.array([math.cos(st["aci_f"]), math.sin(st["aci_f"])])
            L = s.get("boy", 760)
            st["isik_bek"] = st.get("isik_bek", 0.0) - dt
            if not self._havada(o) and self._seg(P, P + Y * L, o["p"], o["r"] + 30) and st["isik_bek"] <= 0:
                st["isik_bek"] = s.get("aralik", 0.55)
                self.hasar(oi, s.get("hasar", 3), "isik", i)
                o["yavas"] = max(o["yavas"], s.get("yavas", 0.8))
                o["donuk"] = max(o["donuk"], 0.15)
                self._fx("yazi", p=o["p"].copy(), yazi="BLINDED!")
                self.olay.append((self.t, "fener_kamas", 0, i))
            st["gor"] = {"tur": "fener_kule", "P": st["P"], "a": st["aci_f"], "L": L, "kalan": st["kule"]}
            if st["kule"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.5)
            return
        if st["bek"] > 0:
            return
        st["kule"], st["P"] = s.get("sure", 5.5), self._kirp(d["p"].copy(), 70).tolist()
        st["aci_f"] = math.atan2(o["p"][1] - d["p"][1], o["p"][0] - d["p"][0]) - 1.2
        self.olay.append((self.t, "fener_kur", 0, i))

    def _s_sorf(self, i, s, st, dt):
        """Sörfçü: arkasından kabaran dalgaya tahtasıyla biner, dümdüz süzülür. Dalganın önüne yakalanan rakip köpükle birlikte
        sürüklenir, duvara gelince WIPEOUT! diye çarpılır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("sorf", 0) > 0:
            st["sorf"] -= dt
            Y = np.array(st["Y"])
            d["v"] = Y.copy()
            hedef = d["p"] + Y * s.get("hiz", 820) * dt
            yeni = self._kirp(hedef, d["r"])
            duvar_ = float(np.linalg.norm(yeni - hedef)) > 1.0
            d["p"] = yeni
            if not st.get("tasi") and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 40:
                st["tasi"] = True
                self.olay.append((self.t, "sorf_kap", 0, i))
            if st.get("tasi"):
                hedef_o = d["p"] + Y * (d["r"] + o["r"] + 6)
                yeni_o = self._kirp(hedef_o, o["r"])
                duvar_ = duvar_ or float(np.linalg.norm(yeni_o - hedef_o)) > 1.0
                o["p"] = yeni_o
            st["gor"] = {"tur": "sorf", "Y": st["Y"], "kalan": st["sorf"]}
            if duvar_ or st["sorf"] <= 0:
                if st.get("tasi"):
                    self.hasar(oi, s.get("hasar", 12), "dalga", i)
                    o["donuk"] = max(o["donuk"], s.get("don", 0.5))
                    self._fx("pow", p=o["p"].copy(), yazi="WIPEOUT!")
                    self.olay.append((self.t, "sorf_carp", 0, i))
                st["sorf"], st["tasi"], st["gor"], st["bek"] = 0.0, False, None, s.get("bek", 2.6)
            return
        if st["bek"] > 0:
            return
        st["Y"] = self._yon(d["p"], o["p"]).tolist()
        st["sorf"], st["tasi"] = s.get("sure", 1.4), False
        self.olay.append((self.t, "sorf", 0, i))

    def _s_isteka(self, i, s, st, dt):
        """Bilardo topu: arkasında beliren istekayla nişan alır, kesik çizgi rakibe uzanır; isteka vurunca top ok gibi fırlar,
        çarptığı rakibi bilardo topu gibi karşı duvara savurur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("nisan", 0) > 0:                                      # nişan: top yerinde durur, isteka geri çekilir
            st["nisan"] -= dt
            d["v"] = d["v"] * 0.0 + self._yon(d["p"], o["p"]) * 0.05
            st["Y"] = self._yon(d["p"], o["p"]).tolist()
            st["gor"] = {"tur": "isteka", "Y": st["Y"], "u": 1 - st["nisan"] / s.get("nisan", 0.6), "atis": False, "H": o["p"].tolist()}
            if st["nisan"] <= 0:
                st["atis"] = s.get("atis", 0.55)
                d["v"] = np.array(st["Y"])
                d["kos"] = max(d["kos"], st["atis"])
                self.olay.append((self.t, "isteka_vur", 0, i))
            return
        if st.get("atis", 0) > 0:
            st["atis"] -= dt
            st["gor"] = {"tur": "isteka", "Y": st["Y"], "u": 1.0, "atis": True, "H": o["p"].tolist()}
            if not self._havada(o) and float(np.linalg.norm(d["p"] - o["p"])) < d["r"] + o["r"] + 10:
                self.hasar(oi, s.get("hasar", 9), "bilardo", i)
                o["v"] = self._yon(d["p"], o["p"])
                o["kos"] = max(o["kos"], s.get("savur", 0.5))
                d["v"] = -np.array(st["Y"])
                st["atis"] = 0.0
                self._fx("pow", p=o["p"].copy(), yazi="BANK SHOT!")
                self.olay.append((self.t, "bilardo_carp", 0, i))
            if st["atis"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.0)
            return
        if st["bek"] > 0:
            return
        st["nisan"] = s.get("nisan", 0.6)
        self.olay.append((self.t, "isteka_nisan", 0, i))

    def _s_balon_bag(self, i, s, st, dt):
        """Balon soytarısı: rakibine birer birer uçan balon bağlar. Üçüncü balon bağlanınca rakip havalanıp süzülür, savunmasız
        kalır; balonlar POP! diye patlayınca yere küt diye düşer."""
        oi = self._rk(i)
        o = self.f[oi]
        d = self.f[i]
        st["ucan"] = max(0.0, st.get("ucan", 0.0) - dt)
        if st["ucan"] <= 0 and st.get("bal", 0) >= 3 and not self._havada(o):
            st["bal"] = 0
        if st["bek"] <= 0 and st["ucan"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 330):
            st["bek"] = s.get("bek", 1.3)
            st["bal"] = st.get("bal", 0) + 1
            self.hasar(oi, s.get("hasar", 2), "balon", i)
            self._fx("isinlan", a=d["p"].copy(), b=o["p"].copy(), renk=(80, 80, 240))
            self.olay.append((self.t, "balon_bag", 0, i))
            if st["bal"] >= 3:
                ucus_ = s.get("ucus", 1.4)
                st["ucan"] = ucus_
                a_ = self.rnd.uniform(0, 2 * math.pi)
                o["hava"] = o["hava_top"] = ucus_
                o["hava_a"] = o["p"].copy()
                o["hava_b"] = self._kirp(o["p"] + np.array([math.cos(a_), math.sin(a_)]) * self.rnd.uniform(200, 340), o["r"])
                o["inis_s"] = {"t": "trambolin", "hasar": s.get("dusus", 10), "sahip": i, "r": 0}
                self._fx("yazi", p=o["p"].copy(), yazi="UP UP AWAY!")
                self.olay.append((self.t, "balon_uc", 0, i))
        st["gor"] = {"tur": "balon_bag", "n": st.get("bal", 0), "ucan": st["ucan"], "O": o["p"].tolist(), "Or": o["r"]} \
            if st.get("bal", 0) > 0 else None

    def _s_fanus(self, i, s, st, dt):
        """Camcı: borusuyla kendine parlak bir cam fanus üfler; fanus gelen darbeleri yutar. Fanus kırılınca ya da süresi
        dolunca tuzla buz olur, keskin cam kırıkları her yöne saçılır."""
        d = self.f[i]
        if st.get("ufle", 0) > 0:                                        # üfleme: fanus büyür
            st["ufle"] -= dt
            st["gor"] = {"tur": "fanus", "u": 1 - st["ufle"] / s.get("ufle", 0.7), "can": 1.0, "r": d["r"]}
            if st["ufle"] <= 0:
                d["cam_kalkan"], d["cam_kirildi"] = s.get("kalkan", 6.0), False
                st["fanus"] = s.get("sure", 5.0)
                self.olay.append((self.t, "fanus_hazir", 0, i))
            return
        if st.get("fanus", 0) > 0:
            st["fanus"] -= dt
            if d.get("cam_kirildi") or st["fanus"] <= 0:
                d["cam_kalkan"], d["cam_kirildi"], st["fanus"] = 0.0, False, 0.0
                n_ = s.get("kirik", 8)
                for q_ in range(n_):
                    a_ = q_ * 2 * math.pi / n_ + self.rnd.uniform(-0.15, 0.15)
                    self.mermi.append({"p": d["p"] + np.array([math.cos(a_), math.sin(a_)]) * (d["r"] + 30),
                                       "v": np.array([math.cos(a_), math.sin(a_)]) * 780, "r": 10, "hasar": s.get("kirik_h", 3),
                                       "sahip": i, "sekil": "kirik", "etki": "", "geri": False, "sekme": 0, "omur": 4.5,
                                       "renk": (230, 220, 170), "kaynak": {}, "s": {}})
                self._fx("pow", p=d["p"].copy(), yazi="SHATTER!")
                self.olay.append((self.t, "fanus_kir", 0, i))
                st["gor"], st["bek"] = None, s.get("bek", 2.0)
                return
            st["gor"] = {"tur": "fanus", "u": 1.0, "can": d["cam_kalkan"] / s.get("kalkan", 6.0), "r": d["r"]}
            return
        if st["bek"] > 0:
            return
        st["ufle"] = s.get("ufle", 0.7)
        self.olay.append((self.t, "fanus", 0, i))

    def _s_yapboz(self, i, s, st, dt):
        """Yapboz topu: dört yapboz parçası fırlatır; parçalar rakibin dört yanına dizilir, sonra ortada birleşip kenetlenir.
        Rakip kaçamazsa parçaların arasında sıkışır, hasar alıp bir an kıpırdayamaz."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("yb", 0) > 0:
            st["yb"] -= dt
            top_ = s.get("dizil", 0.9) + s.get("birles", 0.45)
            gec_ = top_ - st["yb"]
            M = st.get("M", o["p"].tolist())
            if gec_ < s.get("dizil", 0.9):                                  # rakibin etrafına diziliş: merkez rakibi izler
                st["M"] = M = (np.array(M) + (o["p"] - np.array(M)) * min(1.0, 8 * dt)).tolist()
                u_ = gec_ / s.get("dizil", 0.9)
                uz_ = s.get("acik", 210)
                st["parca"] = [self._kirp(np.array(st["bas"]) + (np.array(M) + np.array(v_) * uz_ - np.array(st["bas"])) * u_, 40).tolist()
                               for v_ in ((0, -1), (1, 0), (0, 1), (-1, 0))]
            else:                                                          # kenetlenme
                st["M"] = M = (np.array(M) + (o["p"] - np.array(M)) * min(1.0, 3 * dt)).tolist()   # kenetlenirken de biraz izler
                u_ = min(1.0, (gec_ - s.get("dizil", 0.9)) / s.get("birles", 0.45))
                uz_ = s.get("acik", 210) * (1 - u_) + 34 * u_
                st["parca"] = [self._kirp(np.array(M) + np.array(v_) * uz_, 40).tolist() for v_ in ((0, -1), (1, 0), (0, 1), (-1, 0))]
            if st["yb"] <= 0:
                if not self._havada(o) and float(np.linalg.norm(o["p"] - np.array(M))) < s.get("yakala", 70):
                    self.hasar(oi, s.get("hasar", 12), "yapboz", i)
                    o["donuk"] = max(o["donuk"], s.get("don", 0.6))
                    self._fx("pow", p=o["p"].copy(), yazi="PUZZLED!")
                    self.olay.append((self.t, "yapboz_tam", 0, i))
                else:
                    self._fx("yazi", p=np.array(M), yazi="MISSED!")
                st["gor"], st["bek"] = None, s.get("bek", 2.4)
                return
            st["gor"] = {"tur": "yapboz", "parca": st["parca"], "u": gec_ / top_}
            return
        if st["bek"] > 0:
            return
        st["yb"] = s.get("dizil", 0.9) + s.get("birles", 0.45)
        st["bas"], st["M"] = d["p"].tolist(), o["p"].tolist()
        st["parca"] = [d["p"].tolist()] * 4
        self.olay.append((self.t, "yapboz", 0, i))

    def _s_l_atla(self, i, s, st, dt):
        """At şövalyesi: satranç atı gibi hep L çizerek sıçrar; rakibin varacağı kareye en yakın L hamlesini seçer, iner inmez
        yer sarsılır, tam üstüne indiğinde rakip sersemler (ŞAH!)."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or d["bag"] > 0:
            return
        u_ = s.get("kare", 130)
        hedef = o["p"] + o["v"] * o["hiz"] * s.get("sure", 0.5) * 0.7
        secenek = []
        for a_, b_ in ((2, 1), (2, -1), (-2, 1), (-2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2)):
            B = d["p"] + np.array([a_, b_], float) * u_
            if not np.allclose(self._kirp(B, d["r"]), B):
                continue
            C = d["p"] + (np.array([a_, 0.0]) if abs(a_) == 2 else np.array([0.0, b_])) * u_
            secenek.append((float(np.linalg.norm(B - hedef)), B, C))
        if not secenek:
            return
        _, B, C = min(secenek, key=lambda z: z[0])
        st["bek"] = s.get("bek", 1.1)
        d["hava"] = d["hava_top"] = s.get("sure", 0.5)
        d["hava_a"], d["hava_b"], d["hava_c"] = d["p"].copy(), B, C
        d["inis_s"] = s
        st["gor"] = {"tur": "l_atla", "A": d["p"].tolist(), "B": B.tolist(), "C": C.tolist(), "t0": self.t, "sure": s.get("sure", 0.5)}
        self.olay.append((self.t, "l_atla", 0, i))

    def _s_damga(self, i, s, st, dt):
        """Postacı: rakibe koşup kocaman pul damgasını basar. Üç pul dolunca rakip kutuya paketlenir, arenanın en uzak köşesine
        postalanır; kutudan sersemlemiş çıkar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["paket"] = max(0.0, st.get("paket", 0.0) - dt)
        if st.get("hamle", 0) > 0:
            st["hamle"] -= dt
            d["v"] = self._yon(d["p"], o["p"])
            if not self._havada(o) and float(np.linalg.norm(d["p"] - o["p"])) < d["r"] + o["r"] + 20:
                st["hamle"], st["bek"] = 0.0, s.get("bek", 1.6)
                st["pul"] = st.get("pul", 0) + 1
                self.hasar(oi, s.get("hasar", 4), "damga", i)
                self._fx("yazi", p=o["p"].copy(), yazi="STAMPED!")
                self.olay.append((self.t, "damga", 0, i))
                if st["pul"] >= 3:
                    st["pul"], st["paket"] = 0, 0.9
                    koseler = [np.array([AX0 + 90, AY0 + 90]), np.array([AX0 + AS - 90, AY0 + 90]),
                               np.array([AX0 + 90, AY0 + AS - 90]), np.array([AX0 + AS - 90, AY0 + AS - 90])]
                    hedef = max(koseler, key=lambda q: float(np.linalg.norm(q - d["p"])))
                    st["A"] = o["p"].tolist()
                    self._fx("isinlan", a=o["p"].copy(), b=hedef.copy(), renk=(60, 120, 200))
                    o["p"] = self._kirp(hedef, o["r"])
                    o["donuk"] = max(o["donuk"], s.get("sersem", 0.9))
                    self.hasar(oi, s.get("paket_h", 8), "damga", i)
                    self._fx("pow", p=o["p"].copy(), yazi="DELIVERED!")
                    self.olay.append((self.t, "paketle", 0, i))
            elif st["hamle"] <= 0:
                st["bek"] = s.get("bek", 1.6) * 0.6
        st["gor"] = {"tur": "damga", "pul": st.get("pul", 0), "paket": st["paket"], "O": o["p"].tolist(), "Or": o["r"],
                     "A": st.get("A", o["p"].tolist()), "hamle": st.get("hamle", 0) > 0}
        if st.get("hamle", 0) > 0 or st["bek"] > 0:
            return
        if float(np.linalg.norm(d["p"] - o["p"])) < s.get("menzil", 520):
            st["hamle"] = 0.55
            d["v"] = self._yon(d["p"], o["p"])
            d["kos"] = max(d["kos"], 0.55)

    def _s_kure(self, i, s, st, dt):
        """Kar küresi topu: kendini sallar, rakibin üstüne cam bir kar küresi kapanır. İçeride kar yağar, rakip yavaşlar ve
        her saniye üstünde kar birikir; üç kat olunca bir anlığına kardan adama döner, donup hasar alır."""
        oi = self._rk(i)
        o = self.f[oi]
        st["kardan"] = max(0.0, st.get("kardan", 0.0) - dt)
        if st.get("kur", 0) > 0:
            st["kur"] -= dt
            P = np.array(st["P"])
            R = s.get("r", 220)
            ic_ = not self._havada(o) and float(np.linalg.norm(o["p"] - P)) < R
            if ic_:
                o["yavas"] = max(o["yavas"], 0.2)
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0:
                st["tik"] = 0.8
                if ic_:
                    st["kat"] = st.get("kat", 0) + 1
                    self.hasar(oi, s.get("hasar", 2), "kar", i)
                    if st["kat"] >= 3:
                        st["kat"], st["kardan"] = 0, s.get("don", 1.0)
                        self.hasar(oi, s.get("kardan_h", 9), "kar", i)
                        o["donuk"] = max(o["donuk"], s.get("don", 1.0))
                        self._fx("pow", p=o["p"].copy(), yazi="SNOWMAN!")
                        self.olay.append((self.t, "kardan_adam", 0, i))
            if st["kur"] <= 0:
                st["bek"] = s.get("bek", 2.5)          # biriken kar katları bir sonraki küreye kalır
        if st.get("kur", 0) > 0 or st["kardan"] > 0:
            st["gor"] = {"tur": "kure", "P": st.get("P", o["p"].tolist()), "R": s.get("r", 220), "kalan": max(0.0, st.get("kur", 0)),
                         "kat": st.get("kat", 0), "kardan": st["kardan"], "O": o["p"].tolist(), "Or": o["r"]}
        else:
            st["gor"] = None
        if st.get("kur", 0) > 0 or st["bek"] > 0:
            return
        st["kur"], st["tik"] = s.get("sure", 4.5), 0.8
        st["P"] = self._kirp(o["p"].copy(), s.get("r", 220) * 0.6).tolist()
        self.olay.append((self.t, "kure", 0, i))

    def _s_kutup(self, i, s, st, dt):
        """Mıknatıs lordu: etrafına bir manyetik alan açar, alanın kutbu her saniye değişir. Mavi (çek) anında rakip ona doğru
        sürüklenir, tam çekicinin önüne; kırmızı (it) anında geri fırlatılır, duvara çarparsa CRASH! diye ağır hasar alır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("alan", 0) > 0:
            st["alan"] -= dt
            R = s.get("r", 280)
            faz = int((s.get("sure", 5.0) - st["alan"]) / s.get("degis", 1.2)) % 2       # 0 = çek, 1 = it
            if faz != st.get("faz", -1):
                st["faz"] = faz
                self.olay.append((self.t, "kutup_it" if faz else "kutup_cek", 0, i))
            uz = float(np.linalg.norm(o["p"] - d["p"]))
            st["carp"] = st.get("carp", 0.0) - dt
            if uz < R + o["r"] and not self._havada(o):
                yon = self._yon(o["p"], d["p"])
                if faz == 0:
                    if uz > d["r"] + o["r"] + 30:
                        o["p"] = self._kirp(o["p"] + yon * s.get("cek", 230) * dt, o["r"])
                else:
                    hedef = o["p"] - yon * s.get("it", 420) * dt
                    yeni = self._kirp(hedef, o["r"])
                    if float(np.linalg.norm(yeni - hedef)) > 1.0 and st["carp"] <= 0:    # duvara yapıştı
                        st["carp"] = 1.0
                        self.hasar(oi, s.get("carpma", 10), "carpma", i)
                        o["donuk"] = max(o["donuk"], 0.35)
                        self._fx("pow", p=o["p"].copy(), yazi="CRASH!")
                        self.olay.append((self.t, "kutup_carp", 0, i))
                    o["p"] = yeni
            st["gor"] = {"tur": "kutup", "R": R, "faz": faz, "kalan": st["alan"]}
            if st["alan"] <= 0:
                st["gor"], st["bek"], st["faz"] = None, s.get("bek", 2.5), -1
            return
        if st["bek"] > 0:
            return
        st["alan"] = s.get("sure", 5.0)
        self.olay.append((self.t, "kutup", 0, i))

    def _s_hortum(self, i, s, st, dt):
        """Kum sultanı: yavaşça rakibin peşine düşen bir kum hortumu çağırır; hortumun içine giren rakip ortasına çekilip
        döndürülür, kum yer ve yavaşlar."""
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("hor", 0) > 0:
            st["hor"] -= dt
            P = np.array(st["P"])
            P = P + self._yon(P, o["p"]) * s.get("hiz", 150) * dt
            P = self._kirp(P, 60)
            st["P"] = P.tolist()
            fark = o["p"] - P
            uz = float(np.linalg.norm(fark))
            R = s.get("r", 110)
            if uz < R + o["r"] and not self._havada(o):
                teg = np.array([-fark[1], fark[0]]) / max(uz, 1e-6)
                o["p"] = self._kirp(o["p"] - fark / max(uz, 1e-6) * 160 * dt + teg * 260 * dt, o["r"])
                o["yavas"] = max(o["yavas"], 0.4)
                st["tik"] = st.get("tik", 0.0) - dt
                if st["tik"] <= 0:
                    st["tik"] = 0.3
                    self.hasar(oi, s.get("hasar", 2), "temas", i)
            st["gor"] = {"tur": "hortum", "P": st["P"], "R": R, "kalan": st["hor"]}
            if st["hor"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 3.0)
            return
        if st["bek"] > 0:
            return
        st["hor"], st["P"] = s.get("sure", 4.5), self.f[i]["p"].tolist()
        self.olay.append((self.t, "hortum", 0, i))

    def _s_ocak(self, i, s, st, dt):
        """Kamp ateşi topu: bir kamp ateşi yakar; ateşin sıcak halkasında dururken iyileşir, rakip ateşin içine girerse yanar.
        Ateş bir süre sonra söner, sonra yenisini yakar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("yan", 0) > 0:
            st["yan"] -= dt
            P = np.array(st["P"])
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0:
                st["tik"] = 0.5
                if float(np.linalg.norm(d["p"] - P)) < s.get("halka", 170):
                    d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 1.5))
                if not self._havada(o) and float(np.linalg.norm(o["p"] - P)) < o["r"] + s.get("ates_r", 55):
                    self.hasar(oi, s.get("yanma", 4), "yanma", i)
            st["gor"] = {"tur": "ocak", "P": st["P"], "halka": s.get("halka", 170), "kalan": st["yan"]}
            if st["yan"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 2.0)
            return
        if st["bek"] > 0:
            return
        st["yan"], st["P"] = s.get("sure", 7.0), d["p"].tolist()
        self.olay.append((self.t, "ocak", 0, i))

    def _s_saat(self, i, s, st, dt):
        """Saatçi: rakibin ayağının altına kocaman bir duvar saati kurar. Saatin içinde zaman ağırlaşır: rakip yavaşlar,
        her tik-takta biraz can kaybeder. Akrep tam turu bitirince saat DONG! diye çalar, içeride kalanı dışarı savurur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kur", 0) > 0:
            st["kur"] -= dt
            P = np.array(st["P"])
            ic_ = not self._havada(o) and float(np.linalg.norm(o["p"] - P)) < s.get("r", 150)
            if ic_:
                o["yavas"] = max(o["yavas"], 0.2)
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0:
                st["tik"] = 1.0
                if ic_:
                    self.hasar(oi, s.get("hasar", 2), "saat", i)
                    o["donuk"] = max(o["donuk"], s.get("dur", 0.3))          # her tikte zaman bir an durur
                    self._fx("yazi", p=o["p"].copy(), yazi="TICK!")
            if st["kur"] <= 0:
                if ic_:
                    self.hasar(oi, s.get("dong", 9), "saat", i)
                    o["v"] = self._yon(P, o["p"])
                    o["kos"] = 0.35
                    self._fx("pow", p=o["p"].copy(), yazi="DONG!")
                self.olay.append((self.t, "saat_dong", 0, i))
                st["gor"], st["bek"] = None, s.get("bek", 2.5)
                return
            st["gor"] = {"tur": "saat", "P": st["P"], "r": s.get("r", 150), "oran": 1 - st["kur"] / s.get("sure", 5.0)}
            return
        if st["bek"] > 0:
            return
        st["kur"], st["tik"] = s.get("sure", 5.0), 1.0
        st["P"] = self._kirp(o["p"].copy(), s.get("r", 150) * 0.6).tolist()
        self.olay.append((self.t, "saat", 0, i))

    def _s_portal(self, i, s, st, dt):
        """Kapı büyücüsü: biri rakibin yolunda, öbürü kendi önünde iki kapı açar. Mavi kapıya giren rakip turuncu kapıdan
        sersemlemiş çıkar, tam büyücünün önüne düşer."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("acik", 0) > 0:
            st["acik"] -= dt
            st["B"] = self._kirp(d["p"] + self._yon(d["p"], o["p"]) * (d["r"] + 80), 50).tolist()   # turuncu kapı büyücünün önünde gezer
            A, B = np.array(st["A"]), np.array(st["B"])
            st["isin_bek"] = st.get("isin_bek", 0.0) - dt
            if st["isin_bek"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - A)) < o["r"] + 40:
                st["isin_bek"] = 1.0
                self._fx("isinlan", a=o["p"].copy(), b=B.copy(), renk=(250, 160, 60))
                o["p"] = self._kirp(B.copy(), o["r"])
                o["donuk"] = max(o["donuk"], s.get("sersem", 0.45))
                self.hasar(oi, s.get("hasar", 6), "temas", i)
                self._fx("pow", p=o["p"].copy(), yazi="WARPED!")
                self.olay.append((self.t, "portal_gec", 0, i))
            st["gor"] = {"tur": "portal", "A": st["A"], "B": st["B"], "kalan": st["acik"]}
            if st["acik"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 3.0)
            return
        if st["bek"] > 0 or self._havada(o):
            return
        if float(np.linalg.norm(o["p"] - d["p"])) < 300:          # çok yakınsa kapıya gerek yok
            return
        A = self._kirp(o["p"] + o["v"] * 160, 50)                  # rakibin gideceği yere
        B = self._kirp(d["p"] + self._yon(d["p"], o["p"]) * (d["r"] + 70), 50)
        st["A"], st["B"], st["acik"] = A.tolist(), B.tolist(), s.get("sure", 3.5)
        self.olay.append((self.t, "portal", 0, i))

    def _s_kazi_bul(self, i, s, st, dt):
        """Arkeolog: ara ara durup yeri kazar; topraktan rastgele bir şey çıkar: canlanan mumya (rakibe yürür),
        altın hazine (iyileştirir) ya da eski dinamit sandığı (rakibin yanında patlar)."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kaz", 0) > 0:
            st["kaz"] -= dt
            d["dur"] = max(d["dur"], 0.05)
            st["gor"] = {"tur": "kazi_bul", "u": 1 - st["kaz"] / s.get("sure", 0.6)}
            if st["kaz"] <= 0:
                st["gor"] = None
                d["dur"] = 0.0
                sec = self.rnd.random()
                if sec < 0.45 and sum(1 for m in self.minyon if m["sahip"] == i) < 2:
                    self.minyon.append({"p": d["p"].copy(), "v": self._yon(d["p"], o["p"]) * 420, "r": 32, "hasar": s.get("mumya", 5),
                                        "sahip": i, "bek": 0.0, "can": 2, "sekil": "mumya", "renk_i": 0})
                    self._fx("pow", p=d["p"].copy(), yazi="MUMMY!")
                    self.olay.append((self.t, "kazi_mumya", 0, i))
                elif sec < 0.75:
                    d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 8))
                    self._fx("yazi", p=d["p"].copy(), yazi="TREASURE!")
                    self.olay.append((self.t, "para_al", 0, i))
                else:
                    self.alan.append({"p": self._kirp(o["p"].copy()), "r": 120, "gecikme": 1.1, "hasar": s.get("patlama", 10), "sahip": i,
                                      "tur": "gecikmeli", "sekil": "dinamit", "etki": "", "yas": 0.0})
                    self._fx("yazi", p=d["p"].copy(), yazi="OLD TNT!")
                    self.olay.append((self.t, "kazi_tnt", 0, i))
                st["bek"] = s.get("bek", 2.8)
            return
        if st["bek"] > 0:
            return
        st["kaz"] = s.get("sure", 0.6)
        self.olay.append((self.t, "kazi", 0, i))

    def _s_golge_iz(self, i, s, st, dt):
        """Gölge topu: bir buçuk saniye geriden aynı yolu izleyen karanlık bir gölgesi vardır; gölgeye değen rakip
        ürperip yara alır ve bir an yavaşlar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        gec = st.setdefault("gecmis", [])
        gec.append((self.t, float(d["p"][0]), float(d["p"][1])))
        gecikme = s.get("gecikme", 1.5)
        while len(gec) > 2 and self.t - gec[1][0] > gecikme:
            gec.pop(0)
        if self.t - gec[0][0] < gecikme * 0.9:
            st["gor"] = None
            return
        gp = np.array(gec[0][1:])
        st["vur"] = st.get("vur", 0.0) - dt
        if st["vur"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - gp)) < o["r"] + d["r"] * 0.9:
            st["vur"] = 0.5
            self.hasar(oi, s.get("hasar", 4), "temas", i)
            o["yavas"] = max(o["yavas"], 0.6)
            self._fx("yazi", p=o["p"].copy(), yazi="SHIVER!")
            self.olay.append((self.t, "golge_vur", 0, i))
        st["gor"] = {"tur": "golge_iz", "hp": gp.tolist(), "r": d["r"]}

    def _s_takimyildiz(self, i, s, st, dt):
        """Yıldız dokuyucu: rakibin çevresine sırayla üç yıldız çakar; üçüncüsü düşünce yıldızlar ışıkla birbirine bağlanır.
        Rakip üçgenin içindeyse takımyıldız çöker (büyük vuruş + sersemleme), kenara değiyorsa daha az yanar."""
        oi = self._rk(i)
        o = self.f[oi]
        yz = st.setdefault("yildiz", [])
        if st.get("cok", 0) > 0:                                   # çöküş parlaması
            st["cok"] -= dt
            st["gor"] = {"tur": "takimyildiz", "y": yz, "cok": st["cok"]}
            if st["cok"] <= 0:
                yz.clear()
                st["gor"] = None
            return
        st["gor"] = {"tur": "takimyildiz", "y": yz, "cok": 0} if yz else None
        if st["bek"] > 0:
            return
        st["bek"] = s.get("aralik", 1.0)
        a_ = self.rnd.uniform(0, 2 * math.pi) if not yz else math.atan2(yz[0][1] - o["p"][1], yz[0][0] - o["p"][0]) + 2.1 * len(yz)
        p_ = self._kirp(o["p"] + np.array([math.cos(a_), math.sin(a_)]) * s.get("uzak", 170), 30)
        yz.append([float(p_[0]), float(p_[1])])
        self.olay.append((self.t, "yildiz_cak", 0, i))
        if len(yz) < 3:
            return
        A, B, C = (np.array(q) for q in yz)

        def _isr(p1, p2, p3):
            return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
        P = o["p"]
        d1, d2, d3 = _isr(P, A, B), _isr(P, B, C), _isr(P, C, A)
        ic = not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))
        st["cok"], st["bek"] = 0.5, s.get("bek", 3.0)
        self.olay.append((self.t, "takimyildiz", 0, i))
        if self._havada(o):
            return
        if ic:
            self.hasar(oi, s.get("hasar", 14), "patlama", i)
            o["donuk"] = max(o["donuk"], s.get("sersem", 0.6))
            self._fx("pow", p=o["p"].copy(), yazi="CONSTELLATION!")
        elif any(self._seg(a1, b1, P, o["r"] + 10) for a1, b1 in ((A, B), (B, C), (C, A))):
            self.hasar(oi, s.get("kenar", 6), "patlama", i)
            self._fx("yazi", p=o["p"].copy(), yazi="STARBURN!")

    def _s_gorunmez_kutu(self, i, s, st, dt):
        """Pandomimci: etrafına görünmez bir kutu kurar; kutunun duvarına çarpan rakip geri seker ve sersemler.
        Çarpınca duvar bir an belirir. Kutu sahibiyle birlikte gezer."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kutu", 0) > 0:
            st["kutu"] -= dt
            R = s.get("r", 150)
            fark = o["p"] - d["p"]
            ax_ = max(abs(fark[0]), abs(fark[1]))                 # kare kutu: en büyük eksen
            if ax_ < R + o["r"] and not self._havada(o):
                eks = 0 if abs(fark[0]) >= abs(fark[1]) else 1
                isaret = 1 if fark[eks] >= 0 else -1
                o["p"][eks] = d["p"][eks] + isaret * (R + o["r"] + 2)
                o["p"] = self._kirp(o["p"], o["r"])
                o["v"][eks] = isaret * abs(o["v"][eks]) + isaret * 0.3
                o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))
                if self.t - st.get("cat_t", -9.0) > 0.4:
                    st["cat_t"] = self.t
                    self.hasar(oi, s.get("hasar", 3), "temas", i)
                    o["donuk"] = max(o["donuk"], 0.25)
                    self._fx("yazi", p=o["p"].copy(), yazi="BONK!")
                    self.olay.append((self.t, "kutu_cat", 0, i))
            st["gor"] = {"tur": "gkutu", "R": R, "f": max(0.0, 1 - (self.t - st.get("cat_t", -9.0)) / 0.5)}
            if st["kutu"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 4.0)
            return
        if st["bek"] > 0:
            return
        st["kutu"] = s.get("sure", 3.0)
        self.olay.append((self.t, "kutu", 0, i))

    def _s_yumak(self, i, s, st, dt):
        """Yün yumağı: yuvarlandıkça arkasında uzun bir yün ipliği çözülür; ipliğe takılan rakip dolanıp yavaşlar ve az yara alır.
        Eski iplik zamanla kopup kaybolur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        ip = st.setdefault("ip", [])
        st["ara"] = st.get("ara", 0.0) - dt
        if st["ara"] <= 0:
            st["ara"] = 0.08
            ip.append([float(d["p"][0]), float(d["p"][1]), self.t])
        while ip and self.t - ip[0][2] > s.get("omur", 4.0):
            ip.pop(0)
        st["tik"] = st.get("tik", 0.0) - dt
        if st["tik"] <= 0 and not self._havada(o) and len(ip) > 4:
            for q in range(len(ip) - 4):                          # topun hemen arkasındaki birkaç parça hariç
                a_, b_ = np.array(ip[q][:2]), np.array(ip[q + 1][:2])
                if self._seg(a_, b_, o["p"], o["r"] + 6):
                    st["tik"] = 0.6
                    o["yavas"] = max(o["yavas"], 0.9)
                    self.hasar(oi, s.get("hasar", 2), "temas", i)
                    self._fx("yazi", p=o["p"].copy(), yazi="TANGLED!")
                    self.olay.append((self.t, "dolan", 0, i))
                    break
        st["gor"] = {"tur": "yumak", "ip": [(p_[0], p_[1], self.t - p_[2]) for p_ in ip], "om": s.get("omur", 4.0)}

    def _s_kafein(self, i, s, st, dt):
        """Barista: ara ara bir yudum espresso içer; kafein patlamasıyla bir süre çok hızlanır ve titrer."""
        d = self.f[i]
        if st.get("kaf", 0) > 0:
            st["kaf"] -= dt
            d["hiz"] = HIZ * d["k"].get("hiz", 1.0) * s.get("kat", 1.7)
            st["gor"] = {"tur": "kafein"}
            if st["kaf"] <= 0:
                d["hiz"] = HIZ * d["k"].get("hiz", 1.0)
                st["gor"], st["bek"] = None, s.get("bek", 5.0)
            return
        if st["bek"] > 0:
            return
        st["kaf"] = s.get("sure", 2.2)
        self._fx("yazi", p=d["p"].copy(), yazi="CAFFEINE!")
        self.olay.append((self.t, "kafein", 0, i))

    def _s_sik(self, i, s, st, dt):
        """Sünger topu: emdiği darbeleri su olarak içinde biriktirir; dolunca kendini sıkıp çevresine su dalgası fışkırtır
        (biriken kadar vurur, rakibi iter)."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        dolu = s.get("dolu", 30)
        st["gor"] = {"tur": "sunger", "u": min(1.0, d.get("emilen", 0.0) / dolu)}
        if d.get("emilen", 0.0) < dolu:
            return
        guc = d["emilen"]
        d["emilen"] = 0.0
        self._fx("pow", p=d["p"].copy(), yazi="SQUEEZE!")
        self.olay.append((self.t, "sik", 0, i))
        st["dalga_t"] = self.t
        if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 320):
            self.hasar(oi, round(guc * s.get("oran", 0.8), 1), "patlama", i)
            o["v"] = self._yon(d["p"], o["p"])
            o["kos"] = 0.45
        self.alan.append({"p": d["p"].copy(), "r": s.get("menzil", 320), "gecikme": 0.0, "hasar": 0, "sahip": i,
                          "tur": "gecikmeli", "sekil": "su_dalga", "etki": "", "yas": 0.0})

    def _s_bicak_halka(self, i, s, st, dt):
        """Kılıç dansçısı: dönen hilal kılıçlardan bir halka açar; halka dışa doğru genişleyip geri toplanır,
        değdiği rakibi keser. Dans ederken kendisi daha hızlı döner."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("dans", 0) > 0:
            st["dans"] -= dt
            u = 1 - st["dans"] / s.get("sure", 1.8)
            R = d["r"] + 20 + s.get("acil", 270) * math.sin(math.pi * u)
            n = s.get("adet", 6)
            a0 = self.t * s.get("donme", 6.0)
            st["vur"] = st.get("vur", 0.0) - dt
            if st["vur"] <= 0 and not self._havada(o):
                for q in range(n):
                    bp = d["p"] + np.array([math.cos(a0 + q * 2 * math.pi / n), math.sin(a0 + q * 2 * math.pi / n)]) * R
                    if float(np.linalg.norm(o["p"] - bp)) < o["r"] + 30:
                        st["vur"] = 0.35
                        self.hasar(oi, s.get("hasar", 5), "bicak", i)
                        break
            st["gor"] = {"tur": "bicak_halka", "R": R, "a0": a0, "n": n}
            if st["dans"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 4.0)
            return
        if st["bek"] > 0 or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 420):
            return
        st["dans"] = s.get("sure", 1.8)
        self.olay.append((self.t, "bicak_dans", 0, i))

    def _s_hava_durumu(self, i, s, st, dt):
        """Hava durumu sunucusu: arenanın havasını sırayla değiştirir. Yağmur rakibi yavaşlatır, güneş yakar,
        rüzgâr savurur, kar bir an dondurur. Sunucu her havada rahat (etkilenmez)."""
        oi = self._rk(i)
        o = self.f[oi]
        sira = ("yagmur", "gunes", "ruzgar", "kar")
        if st.get("kalan", 0) > 0:
            st["kalan"] -= dt
            h = st["hava"]
            if not self._havada(o):
                if h == "yagmur":
                    o["yavas"] = max(o["yavas"], 0.2)
                elif h == "gunes":
                    st["tik"] = st.get("tik", 0.0) - dt
                    if st["tik"] <= 0:
                        st["tik"] = 0.5
                        self.hasar(oi, s.get("yanma", 1.5), "yanma", i)
                elif h == "ruzgar":
                    o["p"] = self._kirp(o["p"] + np.array(st["yon"]) * s.get("itme", 140) * dt, o["r"])
            st["gor"] = {"tur": "hava_d", "h": h, "u": 1 - st["kalan"] / s.get("sure", 3.0), "yon": st.get("yon", [1, 0])}
            if st["kalan"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 1.0)
            return
        if st["bek"] > 0:
            return
        st["sira"] = (st.get("sira", -1) + 1) % 4
        st["hava"], st["kalan"] = sira[st["sira"]], s.get("sure", 3.0)
        a_ = self.rnd.uniform(0, 2 * math.pi)
        st["yon"] = [math.cos(a_), math.sin(a_)]
        if st["hava"] == "kar" and not self._havada(o):
            o["donuk"] = max(o["donuk"], s.get("don", 0.6))
            o["yavas"] = max(o["yavas"], 1.5)
        self._fx("yazi", p=o["p"].copy(), yazi={"yagmur": "RAIN!", "gunes": "HEATWAVE!", "ruzgar": "STORM WIND!", "kar": "BLIZZARD!"}[st["hava"]])
        self.olay.append((self.t, "hava_" + st["hava"], 0, i))

    def _s_aycicek(self, i, s, st, dt):
        """Ayçiçeği topu: geçtiği yere ayçiçeği diker; çiçekler başlarını rakibe çevirip çekirdek tükürür.
        Rakip bir çiçeğin üstüne basarsa çiçek ezilir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        kul = st.setdefault("kule", [])
        for q in list(kul):
            q["omur"] -= dt
            qp = np.array(q["p"])
            if q["omur"] <= 0:
                kul.remove(q)
                continue
            if not self._havada(o) and float(np.linalg.norm(o["p"] - qp)) < o["r"] + 26:
                kul.remove(q)
                self._fx("yazi", p=qp.copy(), yazi="SQUASH!")
                self.olay.append((self.t, "kirilma", 0, i))
                continue
            q["ates"] -= dt
            if q["ates"] <= 0 and not self._havada(o):
                q["ates"] = s.get("aralik", 1.1)
                self.mermi.append({"p": qp.copy(), "v": self._yon(qp, o["p"]) * 900, "r": 9, "hasar": s.get("hasar", 3),
                                   "sahip": i, "sekil": "cekirdek", "etki": "", "geri": False, "sekme": 0, "omur": 0.0,
                                   "renk": (40, 50, 60), "kaynak": st, "s": s})
                self.olay.append((self.t, "atis", "cekirdek", i))
        if st["bek"] <= 0 and len(kul) < s.get("en_fazla", 3):
            st["bek"] = s.get("bek", 2.2)
            kul.append({"p": d["p"].tolist(), "omur": s.get("omur", 7.0), "ates": 0.6})
            self.olay.append((self.t, "dik", 0, i))
        st["gor"] = {"tur": "aycicek", "k": [(q["p"][0], q["p"][1], q["omur"]) for q in kul], "h": o["p"].tolist()}

    def _s_gelgit(self, i, s, st, dt):
        """Gelgit çağırıcı: arenanın bir yanından öbür yanına dev bir dalga yürütür; dalga rakibi önüne katıp sürükler,
        duvara çarptırınca sert vurur. Sahibi dalganın içinden geçer."""
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("dal", 0) > 0:
            st["dal"] -= dt
            u = 1 - st["dal"] / s.get("sure", 1.5)
            yon = st["yon"]                                            # 0: soldan sağa, 1: sağdan sola, 2: yukarıdan, 3: aşağıdan
            on = (AX0 + AS * u) if yon == 0 else (AX0 + AS * (1 - u)) if yon == 1 else (AY0 + AS * u) if yon == 2 else (AY0 + AS * (1 - u))
            eks = 0 if yon in (0, 1) else 1
            ileri = 1 if yon in (0, 2) else -1
            fark = (o["p"][eks] - on) * ileri
            if -90 < fark < 40 and not self._havada(o):           # dalganın önünde: sürüklenir
                o["p"][eks] = on + 40 * ileri
                o["p"] = self._kirp(o["p"], o["r"])
                st["tik"] = st.get("tik", 0.0) - dt
                if st["tik"] <= 0:
                    st["tik"] = 0.3
                    self.hasar(oi, s.get("hasar", 2), "temas", i)
                st["tasidi"] = True
            st["gor"] = {"tur": "gelgit", "on": on, "yon": yon}
            if st["dal"] <= 0:
                if st.get("tasidi"):
                    self.hasar(oi, s.get("carpma", 10), "temas", i)
                    self._fx("pow", p=o["p"].copy(), yazi="SPLASH!")
                    o["donuk"] = max(o["donuk"], 0.5)
                st["gor"], st["bek"], st["tasidi"] = None, s.get("bek", 6.0), False
            return
        if st["bek"] > 0:
            return
        merkez = np.array([AX0 + AS / 2, AY0 + AS / 2])
        f_ = o["p"] - merkez
        if abs(f_[0]) > abs(f_[1]):
            st["yon"] = 0 if f_[0] > 0 else 1                       # rakibin olduğu duvara doğru sürükle
        else:
            st["yon"] = 2 if f_[1] > 0 else 3
        st["dal"], st["tik"] = s.get("sure", 1.5), 0.0
        self.olay.append((self.t, "gelgit", 0, i))

    def _s_kumbara(self, i, s, st, dt):
        """Kumbara topu: arenaya ara ara altın paralar düşer; kumbara topladıkça biraz iyileşir, rakip ezerse para yok olur.
        Kumbara dolunca (5 para) şangırdayarak patlar: yakındaki rakibe para yağmuru."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        para = st.setdefault("para", [])
        st["dus"] = st.get("dus", 0.0) - dt
        if st["dus"] <= 0 and len(para) < s.get("en_fazla", 4):
            st["dus"] = s.get("aralik", 1.3)
            para.append(self._rastgele_nokta(70).tolist())
        for p_ in list(para):
            pp = np.array(p_)
            if float(np.linalg.norm(d["p"] - pp)) < d["r"] + 22:
                para.remove(p_)
                st["kasa"] = st.get("kasa", 0) + 1
                d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 3))
                self.olay.append((self.t, "para_al", 0, i))
            elif float(np.linalg.norm(o["p"] - pp)) < o["r"] + 22:
                para.remove(p_)
                self._fx("yazi", p=pp.copy(), yazi="STOLEN!")
        if st.get("kasa", 0) >= s.get("dolu", 5):
            st["kasa"] = 0
            self._fx("pow", p=d["p"].copy(), yazi="CHA-CHING!")
            self.olay.append((self.t, "kumbara", 0, i))
            if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 280):
                self.hasar(oi, s.get("hasar", 14), "patlama", i)
                o["v"] = self._yon(d["p"], o["p"])
                o["kos"] = 0.35
        st["gor"] = {"tur": "kumbara", "para": [list(map(float, p_)) for p_ in para], "kasa": st.get("kasa", 0),
                     "dolu": s.get("dolu", 5)}

    def _s_sarkac(self, i, s, st, dt):
        """Tuzakçı: arenanın tepesinden dev bir sarkaç bıçağı salar; bıçak birkaç saniye bir uçtan öbür uca savrulur,
        yoluna çıkanı biçip savurur (sahibine dokunmaz)."""
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("sar", 0) > 0:
            st["sar"] -= dt
            st["faz"] = st.get("faz", 0.0) + dt
            anc = np.array([AX0 + AS / 2, AY0 - AS * 0.1])
            L = AS * s.get("boy", 0.82)
            th = s.get("acik", 1.0) * math.sin(st["faz"] * s.get("hiz", 2.2))
            uc = anc + np.array([math.sin(th), math.cos(th)]) * L
            st["vur"] = st.get("vur", 0.0) - dt
            if st["vur"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - uc)) < o["r"] + 55:
                st["vur"] = 0.6
                self.hasar(oi, s.get("hasar", 8), "temas", i)
                yon_ = 1 if math.cos(st["faz"] * s.get("hiz", 2.2)) > 0 else -1
                o["v"] = np.array([yon_ * math.cos(th), -yon_ * math.sin(th)])
                o["kos"] = 0.4
                self._fx("pow", p=o["p"].copy(), yazi="SLICE!")
                self.olay.append((self.t, "sarkac_vur", 0, i))
            st["gor"] = {"tur": "sarkac", "a": anc.tolist(), "b": uc.tolist(), "son": st["sar"]}
            if st["sar"] <= 0:
                st["gor"], st["bek"] = None, s.get("bek", 6.0)
            return
        if st["bek"] > 0:
            return
        st["sar"], st["faz"] = s.get("sure", 4.5), self.rnd.uniform(0, 3)
        self.olay.append((self.t, "sarkac", 0, i))

    def _s_hokkabaz(self, i, s, st, dt):
        """Hokkabaz: başının üstünde sürekli üç top çevirir; ara ara elindekini hızla rakibe fırlatıp sersemletir."""
        d = self.f[i]
        st["gor"] = {"tur": "hokkabaz"}
        o = self.f[self._rk(i)]
        if st["bek"] > 0 or self._havada(o):
            return
        if float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 300):
            st["bek"] = s.get("bek", 3.5)
            self.mermi.append({"p": d["p"].copy(), "v": self._yon(d["p"], o["p"]) * 1300, "r": 14, "hasar": s.get("hasar", 4),
                               "sahip": i, "sekil": "top", "etki": "dondur", "geri": False, "sekme": 0, "omur": 0.0,
                               "renk": (60, 200, 250), "kaynak": st, "s": s})
            self.olay.append((self.t, "atis", "top", i))

    def _s_turna(self, i, s, st, dt):
        """Origami topu: etrafında kâğıt turnalar döner; turnalar ona gelen mermileri yakalayıp yok eder (turna da yırtılır).
        Ara ara bir turna rakibe süzülerek saldırır; boşalan yer zamanla yeniden katlanır."""
        d = self.f[i]
        n = st.setdefault("n", s.get("adet", 4))
        st["kat"] = st.get("kat", 0.0) + dt
        if n < s.get("adet", 4) and st["kat"] > s.get("katla", 1.6):
            st["kat"], st["n"] = 0.0, n + 1
            n += 1
        R = d["r"] + s.get("uzak", 55)
        w = s.get("donme", 2.2)
        konum = [d["p"] + np.array([math.cos(self.t * w + q * 2 * math.pi / max(1, n)),
                                    math.sin(self.t * w + q * 2 * math.pi / max(1, n))]) * R for q in range(n)]
        for m in list(self.mermi):
            if m["sahip"] == i or not konum:
                continue
            for q, p_ in enumerate(konum):
                if float(np.linalg.norm(m["p"] - p_)) < m["r"] + 18:
                    self.mermi = [x_ for x_ in self.mermi if x_ is not m]
                    konum.pop(q)
                    st["n"] = len(konum)
                    self._fx("yazi", p=p_.copy(), yazi="BLOCK!")
                    self.olay.append((self.t, "turna_kalkan", 0, i))
                    break
        o = self.f[self._rk(i)]
        if st["bek"] <= 0 and konum and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 600):
            st["bek"] = s.get("bek", 2.4)
            p_ = konum.pop()
            st["n"] = len(konum)
            self.minyon.append({"p": p_.copy(), "v": self._yon(p_, o["p"]) * s.get("hiz", 820), "r": 16,
                                "hasar": s.get("hasar", 5), "sahip": i, "bek": 0.0, "can": 1, "sekil": "turna", "renk_i": 0})
            self.olay.append((self.t, "turna", 0, i))
        st["gor"] = {"tur": "turna", "n": st["n"], "R": R, "w": w}

    def _s_rune(self, i, s, st, dt):
        """Rün kâhini: rakibin üstüne parlayan bir rün mührü basar; mühür dururken rakibin kaybettiği canın bir kısmı
        mühür patlayınca bir kez daha işler (iyi saldırıyla birleşince büyük patlama)."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("mur", 0) > 0:
            st["mur"] -= dt
            st["gor"] = {"tur": "rune", "hp": o["p"].tolist(), "u": 1 - st["mur"] / s.get("sure", 3.2)}
            if st["mur"] <= 0 or o["elendi"]:
                kayip = max(0.0, st["can0"] - o["can"])
                ek = min(s.get("en_cok", 40), s.get("hasar", 6) + kayip * s.get("oran", 0.5))
                if not o["elendi"]:
                    self.hasar(oi, round(ek, 1), "patlama", i)
                    self._fx("pow", p=o["p"].copy(), yazi="RUNE BURST!")
                    self.olay.append((self.t, "rune_pat", 0, i))
                st["gor"], st["mur"] = None, 0
                st["bek"] = s.get("bek", 5.0)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["mur"], st["can0"] = s.get("sure", 3.2), float(o["can"])
        self._fx("yazi", p=o["p"].copy(), yazi="MARKED!")
        self.olay.append((self.t, "rune", 0, i))

    def _s_odak(self, i, s, st, dt):
        """Büyüteç topu: güneş ışığını rakibe odaklar; ışın rakibin üstünde kaldıkça ısınır, her tikte daha çok yakar.
        Rakip menzilden kaçınca ışın kopar, ısı sıfırlanır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        uz = float(np.linalg.norm(o["p"] - d["p"]))
        if st["bek"] > 0 or self._havada(o) or uz > s.get("menzil", 430):
            if st.get("isi", 0) > 0 and st["bek"] <= 0:
                st["bek"] = s.get("bek", 1.2)        # ışın koptu: lens soğur
            st["isi"], st["gor"] = 0, None
            return
        st["tik"] = st.get("tik", 0.0) - dt
        if st["tik"] <= 0:
            st["tik"] = s.get("aralik", 0.35)
            st["isi"] = min(s.get("en_cok", 8), st.get("isi", 0) + 1)
            self.hasar(oi, round(s.get("hasar", 0.6) * st["isi"], 1), "yanma", i)
            if st["isi"] == s.get("en_cok", 8):
                self._fx("yazi", p=o["p"].copy(), yazi="SIZZLE!")
        st["gor"] = {"tur": "odak", "hp": o["p"].tolist(), "isi": st.get("isi", 0) / s.get("en_cok", 8)}

    def _s_kafes(self, i, s, st, dt):
        """Zindancı: rakibin üstüne demir kafes indirir; kafes dururken rakip içinden çıkamaz, parmaklıklara çarptıkça hasar alır.
        Zindancı kafese dışarıdan zincir sallar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kaf", 0) > 0:
            st["kaf"] -= dt
            mer = np.array(st["mer"])
            R = s.get("r", 120) - o["r"]
            fark = o["p"] - mer
            uz = float(np.linalg.norm(fark))
            if uz > R and not self._havada(o):
                n_ = fark / max(uz, 1e-6)
                o["p"] = mer + n_ * R
                if float(np.dot(o["v"], n_)) > 0:
                    o["v"] = o["v"] - 2 * float(np.dot(o["v"], n_)) * n_
                if self.t - st.get("cat_t", -9.0) > 0.45:
                    st["cat_t"] = self.t
                    self.hasar(oi, s.get("hasar", 3), "temas", i)
                    self._fx("yazi", p=o["p"].copy(), yazi="CLANG!")
                    self.olay.append((self.t, "kafes_cat", 0, i))
            st["gor"] = {"tur": "kafes", "hp": st["mer"], "r": s.get("r", 120),
                         "u": min(1.0, (s.get("sure", 3.0) - st["kaf"]) / 0.25), "son": st["kaf"]}
            if st["kaf"] <= 0:
                st["gor"] = None
                st["bek"] = s.get("bek", 6.0)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 700):
            return
        mer = self._kirp(o["p"].copy(), s.get("r", 120))
        st["kaf"], st["mer"] = s.get("sure", 3.0), mer.tolist()
        self._fx("pow", p=o["p"].copy(), yazi="LOCKED UP!")
        self.olay.append((self.t, "kafes", 0, i))

    def _s_ruh_bag(self, i, s, st, dt):
        """Ruh bağlayıcı: rakibe mor bir ruh zinciri bağlar; zincir dururken kendisine gelen her vuruşun yarısı rakibe de işler."""
        d = self.f[i]
        o = self.f[self._rk(i)]
        if d.get("ruhbag_t", -9.0) > self.t:
            st["gor"] = {"tur": "ruh_bag", "hp": o["p"].tolist(), "u": (d["ruhbag_t"] - self.t) / s.get("sure", 4.0)}
            return
        st["gor"] = None
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650):
            return
        st["bek"] = s.get("bek", 7.0)
        d["ruhbag_t"], d["ruhbag_oran"] = self.t + s.get("sure", 4.0), s.get("oran", 0.5)
        self._fx("pow", p=o["p"].copy(), yazi="SOUL BOUND!")
        self.olay.append((self.t, "ruh_bag", 0, i))

    def _s_karanlik(self, i, s, st, dt):
        """Karanlık top: ışıkları söndürür; rakip karanlıkta yolunu şaşırıp sağa sola savrulur, kendisi görüp hızla saldırır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kar", 0) > 0:
            st["kar"] -= dt
            st["tik"] = st.get("tik", 0.0) - dt
            if st["tik"] <= 0 and not self._havada(o):
                st["tik"] = s.get("aralik", 0.45)
                a_ = self.rnd.uniform(0, 2 * math.pi)
                o["v"] = np.array([math.cos(a_), math.sin(a_)])        # karanlıkta yön şaşırır
            d["v"] = self._yon(d["p"], o["p"]) * 0.3 + d["v"] * 0.7
            d["v"] = d["v"] / max(1e-6, float(np.linalg.norm(d["v"])))
            d["hiz"] = max(d["hiz"], HIZ * s.get("hiz", 1.5))
            st["gor"] = {"tur": "karanlik", "u": min(1.0, (s.get("sure", 2.8) - st["kar"]) / 0.3, st["kar"] / 0.3)} if st["kar"] > 0 else None
            if st["kar"] <= 0:
                st["bek"], d["hiz"] = s.get("bek", 5.0), HIZ * d["k"].get("hiz", 1.0)
            return
        if st["bek"] > 0:
            return
        st["kar"], st["tik"] = s.get("sure", 2.8), 0.0
        self.olay.append((self.t, "karanlik", 0, i))

    def _s_geri_sar(self, i, s, st, dt):
        """Geri sarma topu: son birkaç saniyesini hatırlar; kısa sürede çok can kaybedince zamanı geri sarar,
        o anki yerine ve canına (bir kısmına) döner."""
        d = self.f[i]
        g = st.setdefault("gecmis", [])
        g.append((self.t, d["p"].copy(), d["can"]))
        sure = s.get("sure", 2.5)
        while g and g[0][0] < self.t - sure:
            g.pop(0)
        if st["bek"] > 0 or not g or d.get("elendi") or self._havada(d):
            return
        t0, p0, c0 = g[0]
        if c0 - d["can"] < s.get("esik", 0.16) * d["maxcan"] or self.t - t0 < sure * 0.8:
            return
        geri = (c0 - d["can"]) * s.get("oran", 0.7)
        self._fx("geri_sar", a=d["p"].copy(), b=p0.copy(), iz=[q[1].copy() for q in g[::6]])
        d["p"] = p0.copy()
        d["can"] = min(d["maxcan"], d["can"] + geri)
        if self.kayit:
            self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, f"+{round(geri):g}", self.t, "iyi"])
        st["bek"] = s.get("bek", 7.0)
        g.clear()
        self.olay.append((self.t, "geri_sar", 0, i))

    def _s_yercekimi(self, i, s, st, dt):
        """Yerçekimi ustası: yerçekimini rakibin en yakın duvarına çevirir; rakip o yöne düşer, duvara yapışıp ezilir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("yc", 0) > 0:
            st["yc"] -= dt
            st["tik"] = st.get("tik", 0.0) - dt
            yon = np.array(st["yon"])
            if not self._havada(o):
                o["v"] = o["v"] * 0.2 + yon
                o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))
                o["hiz"] = max(o["hiz"], HIZ * s.get("hiz", 1.9))
                duvar = (o["p"][0] - AX0 < o["r"] + 12 and yon[0] < 0) or (AX0 + AS - o["p"][0] < o["r"] + 12 and yon[0] > 0) or \
                        (o["p"][1] - AY0 < o["r"] + 12 and yon[1] < 0) or (AY0 + AS - o["p"][1] < o["r"] + 12 and yon[1] > 0)
                if duvar and st["tik"] <= 0:
                    st["tik"] = 0.5
                    self.hasar(oi, s.get("hasar", 4), "ezilme", i)
            st["gor"] = {"tur": "yercekimi", "yon": st["yon"], "t0": st["t0"]} if st["yc"] > 0 else None
            if st["yc"] <= 0:
                st["bek"], o["hiz"] = s.get("bek", 5.0), HIZ * o["k"].get("hiz", 1.0)
            return
        if st["bek"] > 0 or self._havada(o):
            return
        mes = {(-1.0, 0.0): o["p"][0] - AX0, (1.0, 0.0): AX0 + AS - o["p"][0], (0.0, -1.0): o["p"][1] - AY0, (0.0, 1.0): AY0 + AS - o["p"][1]}
        st["yon"] = list(min(mes, key=mes.get))
        st["yc"], st["tik"], st["t0"] = s.get("sure", 2.2), 0.3, self.t
        self.olay.append((self.t, "yercekimi", 0, i))

    def _s_ufle(self, i, s, st, dt):
        """Rüzgâr devi: yanaklarını şişirip önüne dev bir rüzgâr üfler; koninin içindeki rakip geriye savrulur, duvara yapışır."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("uf", 0) > 0:
            st["uf"] -= dt
            d["dur"] = max(d["dur"], 0.05)
            st["tik"] = st.get("tik", 0.0) - dt
            yon = np.array(st["yon"])
            fark = o["p"] - d["p"]
            mes = float(np.linalg.norm(fark))
            if not self._havada(o) and mes < s.get("menzil", 650) and float(np.dot(fark, yon)) > mes * math.cos(s.get("aci", 0.55)):
                o["v"] = o["v"] * 0.15 + yon
                o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))
                o["hiz"] = max(o["hiz"], HIZ * s.get("guc", 2.0))
                if st["tik"] <= 0:
                    st["tik"] = 0.35
                    self.hasar(oi, s.get("hasar", 3), "ruzgar", i)
            st["gor"] = {"tur": "ufle", "yon": st["yon"], "aci": s.get("aci", 0.55), "menzil": s.get("menzil", 650)} if st["uf"] > 0 else None
            if st["uf"] <= 0:
                st["bek"], d["dur"] = s.get("bek", 4.5), 0.0
                o["hiz"] = HIZ * o["k"].get("hiz", 1.0)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 650) * 0.9:
            return
        st["yon"] = list(self._yon(d["p"], o["p"]))
        st["uf"], st["tik"] = s.get("sure", 1.6), 0.0
        self.olay.append((self.t, "ufle", 0, i))

    def _s_topac(self, i, s, st, dt):
        """Topaç: durmadan döner, döndükçe hızlanır ve sertleşir; çarptığı an tüm dönüşünü vuruşa verip yavaşlar."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        st["spin"] = min(1.0, st.get("spin", 0.0) + dt * s.get("artis", 0.22))
        st["vur"] = st.get("vur", 0.0) - dt
        st["don"] = st.get("don", 0.0) + dt * (4 + 22 * st["spin"])
        d["hiz"] = max(d["hiz"], HIZ * d["k"].get("hiz", 1.0) * (1 + 0.6 * st["spin"]))
        if st["vur"] <= 0 and not o.get("elendi") and not self._havada(o) and not self._havada(d) and \
                float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 6:
            self.hasar(oi, s.get("hasar", 8) * (0.4 + 1.6 * st["spin"]), "topac", i)
            o["v"] = self._yon(d["p"], o["p"])
            o["kos"] = max(o["kos"], 0.25 + 0.3 * st["spin"])
            if st["spin"] > 0.7:
                self.olay.append((self.t, "topac", 0, i))
            st["spin"], st["vur"] = 0.15, 0.6
            d["hiz"] = HIZ * d["k"].get("hiz", 1.0)
        st["gor"] = {"tur": "topac", "aci": st["don"], "spin": st["spin"]}

    def _s_yoyo(self, i, s, st, dt):
        """Yoyo top: ipe bağlı yoyosunu rakibe fırlatıp geri çeker; yoyo giderken de dönerken de vurabilir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("yo", -1) >= 0:
            st["yo"] += dt / s.get("sure", 0.8)
            if st["yo"] >= 1:
                st["yo"], st["gor"], st["bek"] = -1, None, s.get("bek", 1.5)
                return
            yon = np.array(st["yon"])
            L = s.get("boy", 430) * math.sin(math.pi * st["yo"])
            p_ = d["p"] + yon * L
            if st["vurdu"] < 2 and not self._havada(o) and float(np.linalg.norm(o["p"] - p_)) < o["r"] + 20 and \
                    (st["vurdu"] == 0 or (st["yo"] > 0.5 and st.get("donus") is None)):
                self.hasar(oi, s.get("hasar", 6), "yoyo", i)
                o["v"] = self._yon(p_, o["p"])
                st["vurdu"] += 1
                if st["yo"] > 0.5:
                    st["donus"] = True
            st["gor"] = {"tur": "yoyo", "p": p_.copy(), "aci": self.t * 25}
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > s.get("boy", 430) + o["r"]:
            return
        st["yon"] = list(self._yon(d["p"], o["p"] + o["v"] * o["hiz"] * 0.15))
        st["yo"], st["vurdu"], st["donus"] = 0.0, 0, None
        self.olay.append((self.t, "yoyo", 0, i))

    def _s_sakiz(self, i, s, st, dt):
        """Sakız top: balon şişirip patlatır; geçtiği yerlere yapış yapış sakız bırakır, basan rakip bir an yapışıp kalır."""
        d = self.f[i]
        st["dam"] = st.get("dam", 0.0) - dt
        st["balon"] = (st.get("balon", 0.0) + dt) % s.get("balon_ara", 3.0)
        st["gor"] = {"tur": "sakiz_balon", "u": st["balon"] / s.get("balon_ara", 3.0)}
        if st["dam"] > 0 or self._havada(d):
            return
        st["dam"] = s.get("aralik", 0.45)
        eski = [z for z in self.alan if z["tur"] == "sakiz" and z["sahip"] == i]
        for z in eski[: max(0, len(eski) + 1 - s.get("en_fazla", 7))]:
            z["sure"] = 0.0
        self.alan.append({"p": d["p"].copy(), "r": s.get("r", 42), "hasar": s.get("hasar", 4), "sahip": i, "tur": "sakiz",
                          "sekil": "sakiz", "sure": s.get("sure", 5.0), "tik": 0.6, "yas": 0.0})

    def _s_piruet(self, i, s, st, dt):
        """Balerin: rakip yaklaşınca parmak ucunda piruet atar; dönerken zarifçe kaçar ve etrafındakine tekme savurur."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("pir", 0) > 0:
            st["pir"] -= dt
            st["tik"] = st.get("tik", 0.0) - dt
            if st["pir"] > s.get("sure", 1.1) - 0.35:
                d["dokunulmaz"] = max(d["dokunulmaz"], 0.05)
            if st["tik"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + s.get("menzil", 70):
                st["tik"] = 0.3
                self.hasar(oi, s.get("hasar", 4), "tekme", i)
                o["v"] = self._yon(d["p"], o["p"])
                o["kos"] = max(o["kos"], 0.25)
            st["gor"] = {"tur": "piruet", "aci": self.t * 18} if st["pir"] > 0 else None
            if st["pir"] <= 0:
                st["bek"] = s.get("bek", 3.2)
            return
        if st["bek"] > 0 or self._havada(o) or float(np.linalg.norm(o["p"] - d["p"])) > d["r"] + o["r"] + s.get("tetik", 160):
            return
        st["pir"], st["tik"] = s.get("sure", 1.1), 0.0
        self.olay.append((self.t, "piruet", 0, i))

    def _s_kabuk(self, i, s, st, dt):
        """Kabuk top: kabuğuna çekilir (hasar almaz), fırıl fırıl dönerek rakibe dalar; çarpınca sert vurup sektirir."""
        d = self.f[i]
        oi = self._rk(i)
        o = self.f[oi]
        if st.get("kab", 0) > 0:
            st["kab"] -= dt
            st["vur"] = st.get("vur", 0.0) - dt
            d["dokunulmaz"] = max(d["dokunulmaz"], 0.05)
            d["v"] = self._yon(d["p"], o["p"]) * 0.35 + d["v"] * 0.65
            d["v"] = d["v"] / max(1e-6, float(np.linalg.norm(d["v"])))
            d["hiz"] = max(d["hiz"], HIZ * s.get("hiz", 2.2))
            if st["vur"] <= 0 and not o.get("elendi") and not self._havada(o) and \
                    float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 6:
                self.hasar(oi, s.get("hasar", 12), "kabuk", i)
                o["v"] = self._yon(d["p"], o["p"])
                d["v"] = -d["v"]
                st["vur"], st["kab"] = 0.5, min(st["kab"], 0.25)     # tek sert çarpma, sonra kabuktan çıkar
                self.olay.append((self.t, "temas", 9, i))
            st["gor"] = {"tur": "kabuk", "aci": self.t * 14} if st["kab"] > 0 else None
            if st["kab"] <= 0:
                st["bek"], d["hiz"] = s.get("bek", 4.0), HIZ * d["k"].get("hiz", 1.0)
            return
        if st["bek"] > 0:
            return
        st["kab"], st["vur"] = s.get("sure", 2.2), 0.0
        self.olay.append((self.t, "kabuk", 0, i))

    def _arenada(self, p, pay=40):
        p = np.array(p, float)
        if YUVARLAK:
            fark = p - MERKEZ
            uz = float(np.linalg.norm(fark))
            sin_ = AS / 2 - pay
            return MERKEZ + fark / max(uz, 1e-6) * min(uz, sin_)
        return np.array([np.clip(p[0], AX0 + pay, AX0 + AS - pay), np.clip(p[1], AY0 + pay, AY0 + AS - pay)])

    # ---------- VULKAR: zincirli kor bıçaklar (uzaktan yelpaze gibi savrulur, yakar)
    def _s_zincir_bicak(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        if st.get("akt", 0) > 0:
            st["akt"] -= dt
            sure = s.get("sure", 0.42)
            u = min(1.0, 1 - st["akt"] / sure)
            a = st["a0"] + (u - 0.5) * 2 * s.get("yay", 0.75) * st["yon"]
            boy = s.get("menzil", 420) * math.sin(math.pi * min(1.0, u * 1.1))
            uclar = []
            for k_ in (-1, 1):
                ak = a + k_ * 0.17
                uclar.append((d["p"] + np.array([math.cos(ak), math.sin(ak)]) * (d["r"] + boy)).tolist())
            st["gor"] = {"tur": "zincir", "uclar": uclar, "u": u}
            if not st.get("vurdu") and not self._havada(o):
                for uc in uclar:
                    if self._seg(d["p"], np.array(uc), o["p"], o["r"] + 8):
                        st["vurdu"] = True
                        self.hasar(self._rk(i), s.get("hasar", 7), "bicak", i)
                        o["yanma"], o["yanma_k"] = max(o["yanma"], s.get("yak", 2.5)), i
                        o["v"] = self._yon(d["p"], o["p"])
                        self._fx("pow", p=o["p"].copy(), yazi="BURN!")
                        break
            if st["akt"] <= 0:
                st["gor"] = None
            return
        if st["bek"] > 0 or d["form2"] > 0:
            return
        if float(np.linalg.norm(o["p"] - d["p"])) > s.get("menzil", 420) + d["r"] + o["r"] + 30:
            return
        st["bek"] = s.get("bek", 1.4)
        st["akt"] = s.get("sure", 0.42)
        hd = o["p"] - d["p"]
        st["a0"] = math.atan2(hd[1], hd[0])
        st["yon"] = 1 if self.rnd.random() < 0.5 else -1
        st["vurdu"] = False
        d["atis_t"] = self.t
        self.olay.append((self.t, "atis", "zincir", i))

    # ---------- VULKAR: buz baltası (atılır, düştüğü yere saplanır, etrafı donar, geri çağrılır)
    def _s_balta_at(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        faz = st.get("faz")
        if faz == "uc":
            bp, hedef = np.array(st["bp"]), np.array(st["hedef"])
            fark = hedef - bp
            uz = float(np.linalg.norm(fark))
            adim = s.get("hiz", 1300) * dt
            if not st["vurdu"] and not self._havada(o) and float(np.linalg.norm(o["p"] - bp)) < o["r"] + 28:
                st["vurdu"] = True
                self.hasar(self._rk(i), s.get("hasar", 8), "balta", i)
                o["donuk"] = max(o["donuk"], s.get("dondur", 0.5))
                o["yavas"] = max(o["yavas"], 2.0)
                self._fx("pow", p=o["p"].copy(), yazi="FROZEN!")
            if uz <= adim:
                bp = hedef
                st["faz"], st["fz"] = "sapli", s.get("kal", 2.6)
                self.olay.append((self.t, "patlama", 0, i))
            else:
                bp = bp + fark / uz * adim
            st["bp"] = bp.tolist()
            st["don"] = st.get("don", 0.0) + dt * 20
        elif faz == "sapli":
            st["fz"] -= dt
            bp = np.array(st["bp"])
            st["tik"] = st.get("tik", 0.0) - dt
            if float(np.linalg.norm(o["p"] - bp)) < s.get("r", 130) + o["r"] and not self._havada(o):
                o["yavas"] = max(o["yavas"], 0.6)
                if st["tik"] <= 0:
                    st["tik"] = 0.5
                    self.hasar(self._rk(i), s.get("buz_hasar", 1.0), "alan_buz", i)
            if st["fz"] <= 0:
                st["faz"], st["vurdu"] = "don", False
                self.olay.append((self.t, "atis", "bumerang", i))
        elif faz == "don":
            bp = np.array(st["bp"])
            fark = d["p"] - bp
            uz = float(np.linalg.norm(fark))
            adim = s.get("hiz", 1300) * 1.3 * dt
            yeni = d["p"].copy() if uz <= adim else bp + fark / uz * adim
            if not st["vurdu"] and not self._havada(o) and self._seg(bp, yeni, o["p"], o["r"] + 24):
                st["vurdu"] = True
                self.hasar(self._rk(i), s.get("geri_hasar", 7), "balta", i)
                o["donuk"] = max(o["donuk"], 0.3)
                self._fx("pow", p=o["p"].copy(), yazi="RETURN!")
            st["bp"] = yeni.tolist()
            st["don"] = st.get("don", 0.0) - dt * 22
            if uz <= adim:
                st["faz"], st["bek"] = None, s.get("bek", 3.2)
                d["yumruk_t"] = self.t
        if st.get("faz"):
            st["gor"] = {"tur": "balta", "p": list(st["bp"]), "faz": st["faz"], "a": st.get("don", 0.0),
                         "r": s.get("r", 130), "fz": st.get("fz", 0.0), "sekil": s.get("sekil", "balta")}
            return
        st["gor"] = None
        if st["bek"] > 0 or d["form2"] > 0:
            return
        hedef = self._arenada(o["p"] + o["v"] * o["hiz"] * self.rnd.uniform(0.15, 0.4))
        st.update(faz="uc", bp=d["p"].tolist(), hedef=hedef.tolist(), vurdu=False, don=0.0)
        d["atis_t"] = self.t
        self.olay.append((self.t, "atis", "balta", i))

    # ---------- VULKAR: KOR HALİ (ikinci form: art arda vuruş, sonunda 360 derece savuruş)
    def _s_ofke_formu(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        if st.get("akt", 0) > 0:
            st["akt"] -= dt
            d["form2"] = max(d["form2"], st["akt"])
            uz = float(np.linalg.norm(o["p"] - d["p"]))
            sona = s.get("donme", 0.6)
            if st["akt"] > sona:
                st["gor"] = {"tur": "ofke", "faz": "seri", "u": 0.0, "stil": s.get("stil", "kor")}
                if uz > d["r"] + o["r"] + 30:
                    d["v"] = self._yon(d["p"], o["p"])
                    d["kos"] = max(d["kos"], 0.12)
                st["tik"] = st.get("tik", 0.0) - dt
                if st["tik"] <= 0 and uz < d["r"] + o["r"] + 90 and not self._havada(o):
                    st["tik"] = s.get("aralik", 0.24)
                    self.hasar(self._rk(i), s.get("hasar", 3), "bicak", i)
                    d["yumruk_t"] = self.t
                    o["v"] = self._yon(d["p"], o["p"])
            else:
                st["gor"] = {"tur": "ofke", "faz": "don", "u": 1 - st["akt"] / sona, "stil": s.get("stil", "kor")}
                d["dur"] = max(d["dur"], 0.05)
                if not st.get("dondu"):
                    st["dondu"] = True
                    self.olay.append((self.t, "dalga", 0, i))
                    for j in range(len(self.f)):
                        if j == i or self.f[j]["elendi"] or self._havada(self.f[j]):
                            continue
                        q = self.f[j]
                        if float(np.linalg.norm(q["p"] - d["p"])) < s.get("r", 270) + q["r"]:
                            self.hasar(j, s.get("son", 12), "bicak", i)
                            q["v"] = self._yon(d["p"], q["p"])
                            q["kos"], q["savrul_t"] = 0.5, self.t
                    self._fx("pow", p=d["p"].copy(), yazi=s.get("son_yazi", "EMBER STORM!"))
            if st["akt"] <= 0:
                st["gor"], d["form2"], d["dur"] = None, 0.0, 0.0
            return
        ilk = not st.get("oldu") and d["can"] < s.get("esik", 0.55) * d["maxcan"]
        if not ilk and (not st.get("oldu") or st["bek"] > 0):
            return
        st["oldu"], st["dondu"], st["tik"] = True, False, 0.0
        st["akt"] = s.get("sure", 3.0)
        st["bek"] = s.get("bek", 10.0) + st["akt"]
        d["form2"] = st["akt"]
        d["evre_t"] = self.t
        self.olay.append((self.t, "hucum", 0, i))
        self._fx("yazi", p=d["p"].copy(), yazi=s.get("yazi", "EMBER FORM!"))

    # ---------- ZİNCİR BEKÇİSİ: kanca atar, takılanı durdurur, kendine çeker ve vurur
    def _s_kanca_cek(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        faz = st.get("faz")
        if faz == "git":
            st["fz"] -= dt
            hp = np.array(st["hp"]) + np.array(st["hv"]) * dt
            st["hp"] = hp.tolist()
            if not self._havada(o) and float(np.linalg.norm(o["p"] - hp)) < o["r"] + 20:
                st["faz"], st["fz"], st["kim"] = "cek", s.get("cek_sure", 0.4), self._rk(i)
                o["donuk"] = max(o["donuk"], s.get("dondur", 0.55) + s.get("cek_sure", 0.4))
                self._fx("pow", p=o["p"].copy(), yazi="GOTCHA!")
                self.olay.append((self.t, "dil", 0, i))
            elif st["fz"] <= 0 or float(np.linalg.norm(hp - d["p"])) > s.get("menzil", 520):
                st["faz"], st["fz"] = "geri", 0.25
        elif faz == "cek":
            st["fz"] -= dt
            q = self.f[st["kim"]]
            hedef = d["p"] + self._yon(d["p"], q["p"]) * (d["r"] + q["r"] + 6)
            q["p"] = q["p"] + (hedef - q["p"]) * min(1.0, dt * 10)
            st["hp"] = q["p"].tolist()
            if st["fz"] <= 0:
                self.hasar(st["kim"], s.get("hasar", 10), "temas", i)
                q["donuk"] = 0.0
                q["v"] = self._yon(d["p"], q["p"])
                q["kos"], q["savrul_t"] = 0.45, self.t
                d["yumruk_t"] = self.t
                self._fx("pow", p=q["p"].copy(), yazi="SMASH!")
                st["faz"], st["fz"] = None, 0.0
        elif faz == "geri":
            st["fz"] -= dt
            hp = np.array(st["hp"])
            st["hp"] = (hp + (d["p"] - hp) * min(1.0, dt * 12)).tolist()
            if st["fz"] <= 0:
                st["faz"] = None
        if st.get("faz"):
            st["gor"] = {"tur": "kanca", "hp": list(st["hp"]), "faz": st["faz"]}
            return
        st["gor"] = None
        if st["bek"] > 0 or self._havada(o):
            return
        uz = float(np.linalg.norm(o["p"] - d["p"]))
        if uz > s.get("menzil", 520) or uz < d["r"] + o["r"] + 40:
            return
        st["bek"] = s.get("bek", 3.5)
        yon = self._yon(d["p"], o["p"] + o["v"] * o["hiz"] * 0.12)
        st.update(faz="git", fz=0.5, hp=d["p"].tolist(), hv=(yon * s.get("hiz", 1500)).tolist())
        d["atis_t"] = self.t
        self.olay.append((self.t, "atis", "kanca", i))

    # ---------- genel: HÜCUM (güç topla -> ok gibi atıl -> dev darbe)
    def _s_hucum(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        if st.get("faz") == "topla":
            st["fz"] -= dt
            d["dur"] = max(d["dur"], 0.05)
            st["gor"] = {"tur": "hucum", "u": 1 - st["fz"] / s.get("topla", 0.45)}
            if st["fz"] <= 0:
                st["faz"], st["gor"] = "kos", None
                d["dur"] = 0.0
                d["v"] = self._yon(d["p"], o["p"])
                d["kos"] = s.get("sure", 0.45)
                st["fz"] = s.get("sure", 0.45)
                self.olay.append((self.t, "hucum", 0, i))
            return
        if st.get("faz") == "kos":
            st["fz"] -= dt
            if not self._havada(o) and float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + 12:
                self.hasar(self._rk(i), s.get("hasar", 12), "temas", i)
                o["v"] = self._yon(d["p"], o["p"])
                o["kos"], o["savrul_t"] = 0.45, self.t
                self._fx("pow", p=o["p"].copy(), yazi=s.get("yazi", "SMASH!"))
                st["faz"] = None
                d["kos"] = 0.0
            elif st["fz"] <= 0:
                st["faz"] = None
            return
        if st["bek"] > 0 or self._havada(o):
            return
        st["bek"] = s.get("bek", 4.0)
        st["faz"], st["fz"] = "topla", s.get("topla", 0.45)

    # ---------- genel: ALAN GENİŞLETME (domain: bir kez, son evrede tüm arena)
    def _s_alan_genis(self, i, s, st, dt):
        d = self.f[i]
        ev = d["k"].get("evreler") or []
        if st.get("oldu") or (ev and d["evre"] < len(ev) - 1) or (not ev and d["can"] > 0.4 * d["maxcan"]):
            return
        st["oldu"] = True
        self.alan.append({"p": np.array([AX0 + AS / 2, AY0 + AS / 2]), "r": AS, "hasar": s.get("hasar", 2.5), "sahip": i,
                          "tur": "sureli", "sure": s.get("sure", 4.0), "tik": 0.0, "sekil": "domain",
                          "etki": "yavas", "yas": 0.0, "renk": s.get("renk", (120, 30, 90)), "ad": s.get("ad", "DOMAIN EXPANSION")})
        self._fx("yazi", p=d["p"].copy(), yazi=s.get("ad", "DOMAIN EXPANSION") + "!", i=i)
        self.olay.append((self.t, "alan_genis", 0, i))

    # ---------- Priest Guy
    def _s_dua(self, i, s, st, dt):
        """Durur, dua eder: kendini iyileştirir ve rakibin üstüne gökten kutsal ışık iner."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.5)
        d["dur"] = s.get("sure", 0.7)
        d["poz"], d["poz_t"] = "ozel", self.t
        d["can"] = min(d["maxcan"], d["can"] + s.get("iyi", 6))
        if self.kayit:
            self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, f"+{s.get('iyi', 6):g}", self.t, "iyi"])
        self.alan.append({"p": self._kirp(o["p"] + o["v"] * o["hiz"] * 0.4, 60), "r": 110, "gecikme": 0.6,
                          "hasar": s.get("hasar", 9), "sahip": i, "tur": "gecikmeli", "sekil": "kutsal", "etki": "", "yas": 0.0})
        self._fx("yazi", p=d["p"].copy(), yazi="AMEN!", i=i)
        self.olay.append((self.t, "dua", 0, i))

    # ---------- Homelander
    def _s_tut_firlat(self, i, s, st, dt):
        """Rakibi yakalar, havada tutar, sonra en yakın duvara fırlatır (duvar göçer, ağır hasar)."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or d["tut"] > 0 or self._havada(o) or o["tutan"] >= 0 or d["tutan"] >= 0 or o["tut"] > 0:
            return          # tutulan biri tutamaz: ikisi aynı anda birbirini yakalarsa sonsuza kadar havada kalıyordu
        if float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + s.get("menzil", 60):
            st["bek"] = s.get("bek", 5.0)
            d["tut"], o["tutan"] = s.get("sure", 0.6), i
            d["firlat_hasar_s"] = s.get("hasar", 9)
            self._fx("yazi", p=d["p"].copy(), yazi="GOTCHA!", i=i)
            self.olay.append((self.t, "tut", 0, i))

    # ---------- Superman
    def _s_goz_lazer(self, i, s, st, dt):
        """Gözlerden lazer: kısa nişan, sonra rakibin üstünden SÜPÜREREK geçer (her zaman tutmaz)."""
        d, o = self.f[i], self.f[self._rk(i)]
        faz = st.get("faz")
        if faz is None:
            if st["bek"] > 0:
                return
            hd = o["p"] + o["v"] * o["hiz"] * 0.3 - d["p"]
            st["a0"] = math.atan2(hd[1], hd[0]) + self.rnd.uniform(-0.35, 0.35)
            st["yon"] = 1 if self.rnd.random() < 0.5 else -1
            st["faz"], st["fz"] = "sarj", s.get("sarj", 0.3)
            st["gor"] = {"tur": "goz_lazer", "faz": "sarj", "aci": st["a0"]}
            return
        st["fz"] -= dt
        if faz == "sarj":
            st["gor"] = {"tur": "goz_lazer", "faz": "sarj", "aci": st["a0"]}
            if st["fz"] <= 0:
                st["faz"], st["fz"], st["tik"] = "tara", s.get("sure", 0.55), 0.0
                self.olay.append((self.t, "isin", 0, i))
            return
        u = 1 - st["fz"] / s.get("sure", 0.55)
        aci = st["a0"] + st["yon"] * (-0.4 + 0.8 * u)
        st["gor"] = {"tur": "goz_lazer", "faz": "tara", "aci": aci}
        st["tik"] = st.get("tik", 0) - dt
        _a, uc = self._duvar_kesis(d["p"], aci)
        uc = d["p"] + (uc - d["p"]) if float(np.dot(uc - d["p"], [math.cos(aci), math.sin(aci)])) > 0 else _a
        if st["tik"] <= 0 and not self._havada(o) and self._seg(d["p"], uc, o["p"], o["r"] * 0.7):
            st["tik"] = 0.12
            self.hasar(self._rk(i), s.get("hasar", 4), "isin", i)
        st["iz_t"] = st.get("iz_t", 0) - dt
        if st["iz_t"] <= 0:          # lazer duvarda küçük yanık göçükler bırakır
            st["iz_t"] = 0.12
            self._leke(uc, "yanik", 26)
            if self.rnd.random() < 0.35 and (not self.asinma or float(np.linalg.norm(self.asinma[-1]["p"] - uc)) > 60):
                self.asinma.append({"p": uc.copy(), "t": self.t, "sahip": i})
                self.asinma = self.asinma[-30:]
        if st["fz"] <= 0:
            st["faz"], st["gor"], st["bek"] = None, None, s.get("bek", 2.4)

    def _s_buz_nefes(self, i, s, st, dt):
        """Buz nefesi: öne doğru koni; içindeki yavaşlar ve üşür."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st.get("akt", 0) > 0:
            st["akt"] -= dt
            st["tik"] = st.get("tik", 0) - dt
            st["gor"] = {"tur": "nefes", "aci": st["aci_n"], "yas": s.get("sure", 0.9) - st["akt"]}
            fark = o["p"] - d["p"]
            uz = float(np.linalg.norm(fark))
            fa = abs((math.atan2(fark[1], fark[0]) - st["aci_n"] + math.pi) % (2 * math.pi) - math.pi)
            if uz < s.get("menzil", 400) and fa < 0.38 and st["tik"] <= 0 and not self._havada(o):
                st["tik"] = 0.3
                o["yavas"] = max(o["yavas"], 1.5)
                self.hasar(self._rk(i), s.get("hasar", 1.5), "nefes", i)
            if st["akt"] <= 0:
                st["gor"] = None
            return
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.5)
        st["akt"] = s.get("sure", 0.9)
        hd = o["p"] - d["p"]
        st["aci_n"] = math.atan2(hd[1], hd[0])
        self.olay.append((self.t, "nefes", 0, i))

    # ---------- Cyclops
    def _s_optik(self, i, s, st, dt):
        """Sabit durur; rakibin ARKASINDAN başlayıp onu takip eden kalın optik ışın. Duvarı aşındırır."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st.get("akt", 0) > 0:
            st["akt"] -= dt
            d["dur"] = max(d["dur"], 0.05)
            hd = o["p"] - d["p"]
            hedef = math.atan2(hd[1], hd[0])
            fa = (hedef - st["aci_o"] + math.pi) % (2 * math.pi) - math.pi
            st["aci_o"] += max(-1.0, min(1.0, fa / max(1e-6, abs(fa)))) * min(abs(fa), s.get("donus", 1.7) * dt)
            _a, uc = self._duvar_kesis(d["p"], st["aci_o"])
            st["gor"] = {"tur": "optik", "aci": st["aci_o"], "uc": uc}
            st["tik"] = st.get("tik", 0) - dt
            if st["tik"] <= 0:
                st["tik"] = 0.18
                if not self._havada(o) and self._seg(d["p"], uc, o["p"], o["r"] * 0.8):
                    self.hasar(self._rk(i), s.get("hasar", 3), "isin", i)
                if not self.asinma or float(np.linalg.norm(self.asinma[-1]["p"] - uc)) > 50:
                    self.asinma.append({"p": uc.copy(), "t": self.t, "sahip": i})
                    self.asinma = self.asinma[-30:]
            if st["akt"] <= 0:
                st["gor"], d["dur"] = None, 0.0
            return
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 4.8)
        st["akt"] = s.get("sure", 1.7)
        hd = o["p"] - d["p"]
        st["aci_o"] = math.atan2(hd[1], hd[0]) + (0.9 if self.rnd.random() < 0.5 else -0.9)   # arkasından başlar
        self.olay.append((self.t, "optik", 0, i))

    # ---------- Wolverine
    def _s_atil(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or self._havada(o):
            return
        if float(np.linalg.norm(o["p"] - d["p"])) < s.get("menzil", 330) + (120 if d["vahsi"] else 0):
            st["bek"] = s.get("bek", 2.0) * (0.6 if d["vahsi"] else 1.0)
            d["v"] = self._yon(d["p"], o["p"])
            d["kos"] = 0.35
            self.olay.append((self.t, "kacis", 0, i))

    # ---------- Joker
    JOKER_HAVUZ = ("kutu", "osuruk", "harley", "kahkaha", "pasta", "kart")
    JOKER_AD = {"kutu": "PUNCH BOX!", "osuruk": "FART BOMB!", "harley": "HARLEY!", "kahkaha": "LAUGHING GAS!",
                "pasta": "CAKE BOMB!", "kart": "CARD STORM!"}

    def _s_sans_kutusu(self, i, s, st, dt):
        """Başının üstünde dönen şans kutusu: 6 numaradan biri (aynısı arka arkaya gelmez)."""
        d, o = self.f[i], self.f[self._rk(i)]
        st.setdefault("gor", {"tur": "kutu", "secim": None, "t": -9.0})
        st["gor"] = {**st["gor"], "bek": st["bek"]}
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        secim = self.rnd.choice([x for x in self.JOKER_HAVUZ if x != st.get("son")])
        st["son"] = secim
        st["gor"] = {"tur": "kutu", "secim": secim, "t": self.t, "bek": s.get("bek", 3.0)}
        tahmin = self._kirp(o["p"] + o["v"] * o["hiz"] * 0.6, 60)
        if secim == "kutu":
            self.alan.append({"p": tahmin, "r": 95, "hasar": 9, "sahip": i, "tur": "tuzak", "sekil": "yumruk_kutu",
                              "sure": 7.0, "yas": 0.0})
        elif secim == "osuruk":
            self.alan.append({"p": d["p"].copy(), "r": 160, "hasar": 1.5, "sahip": i, "tur": "sureli", "sure": 3.5, "tik": 0.0,
                              "sekil": "gaz", "etki": "zehir", "yas": 0.0})
        elif secim == "harley":
            d["harley"], d["harley_aci"] = 3.0, 0.0
        elif secim == "kahkaha":
            self.alan.append({"p": o["p"].copy(), "r": 175, "hasar": 1.0, "sahip": i, "tur": "sureli", "sure": 3.0, "tik": 0.0,
                              "sekil": "kahkaha", "etki": "yavas", "yas": 0.0})
        elif secim == "pasta":
            self.alan.append({"p": tahmin, "r": 125, "gecikme": 0.9, "hasar": 10, "sahip": i, "tur": "gecikmeli",
                              "sekil": "pasta", "etki": "", "yas": 0.0})
        else:
            kart = {"t": "mermi", "hasar": 4, "sekil": "kart", "hiz": 1200, "sayi": 5, "acilim": 0.22}
            self._s_mermi(i, kart, self._st(kart) | {"bek": 0.0}, dt)
        self._fx("yazi", p=d["p"].copy(), yazi=self.JOKER_AD[secim], i=i)
        self.olay.append((self.t, "joker", secim, i))

    # ---------- Loki
    def _s_donus(self, i, s, st, dt):
        """Kısa süreliğine bir LOKI VARYANTINA dönüşür (en fazla 2 kez)."""
        d = self.f[i]
        st.setdefault("kalan", s.get("adet", 2))
        if st["bek"] > 0 or st["kalan"] <= 0 or d["donus"] > 0:
            return
        st["bek"] = s.get("bek", 6.0)
        if self.rnd.random() > 0.6:
            return
        st["kalan"] -= 1
        var = self.rnd.choice(s["varyantlar"])
        d["asil_saldiri"] = (d["saldiri"], d["durum"])
        d["saldiri"] = [dict(x) for x in var["saldiri"]]
        d["durum"] = [self._st(x) | {"bek": 0.2} for x in d["saldiri"]]
        d["donus"], d["donus_k"] = s.get("sure", 3.2), var
        self._fx("isinlan", a=d["p"].copy(), b=d["p"].copy(), renk=d["k"]["renk"])
        self._fx("yazi", p=d["p"].copy(), yazi=var["ad"] + "!", i=i)
        self.olay.append((self.t, "donus", 0, i))

    # ---------- Aquaman
    def _s_yunus(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        dusuk = d["can"] < 0.5 * d["maxcan"] and not st.get("dusuk_oldu")
        if st["bek"] > 0 and not dusuk:
            return
        if dusuk:
            st["dusuk_oldu"] = True
        st["bek"] = s.get("bek", 6.5)
        sol = self.rnd.random() < 0.5
        y = float(np.clip(o["p"][1] + self.rnd.uniform(-40, 40), AY0 + 90, AY0 + AS - 90))
        self.yunus.append({"p": np.array([AX0 - 150.0 if sol else AX0 + AS + 150.0, y]), "v": (950.0 if sol else -950.0) *
                           s.get("hiz", 1.0), "sahip": i, "vurdu": False, "hasar": s.get("hasar", 11), "t": self.t,
                           "arac": s.get("arac", "yunus")})
        self.olay.append((self.t, "yunus", 0, i))

    def _yunuslar(self, dt):
        kalan = []
        for y in self.yunus:
            y["p"][0] += y["v"] * dt
            o = self.f[self._yakin(y["p"], y["sahip"])]
            if not y["vurdu"] and not self._havada(o) and abs(o["p"][0] - y["p"][0]) < o["r"] + 90 and \
                    abs(o["p"][1] - y["p"][1]) < o["r"] + 45:
                y["vurdu"] = True
                self.hasar(self._yakin(y["p"], y["sahip"]), y["hasar"], "yunus", y["sahip"])
                o["v"] = np.array([1.0 if y["v"] > 0 else -1.0, self.rnd.uniform(-0.4, 0.4)])
                o["v"] /= float(np.linalg.norm(o["v"]))
                o["kos"] = 0.4
                self._fx("pow", p=o["p"].copy(), yazi="SPLASH!" if y.get("arac", "yunus") == "yunus" else "BEEP BEEP!")
            if AX0 - 300 < y["p"][0] < AX0 + AS + 300:
                kalan.append(y)
        self.yunus = kalan

    def _s_ag_duvar(self, i, s, st, dt):
        """Örümcek ağı: duvardan duvara ağ şeridi atar. Rakip içinden geçerse takılır: az hasar + yavaşlar."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 2.2)
        q = self._kirp(o["p"] + o["v"] * o["hiz"] * 0.35, 60)
        aci = self.rnd.uniform(0, math.pi)
        a, b = self._duvar_kesis(q, aci)
        self.ag.append({"a": a, "b": b, "kaynak": d["p"].copy(), "sahip": i, "t": self.t, "son": self.t + s.get("sure", 7.0),
                        "hasar": s.get("hasar", 2), "tik": 0.0, "renk": s.get("renk", (245, 245, 245))})
        benim = [x for x in self.ag if x["sahip"] == i]
        if len(benim) > s.get("en_fazla", 4):
            self.ag.remove(benim[0])
        d["poz"], d["poz_t"] = "ag", self.t
        self.olay.append((self.t, "ag", 0, i))

    def _aglar(self, dt):
        kalan = []
        for w in self.ag:
            if self.t >= w["son"]:
                continue
            w["tik"] = max(0.0, w["tik"] - dt)
            o = self.f[self._rk(w["sahip"])]
            if w["tik"] <= 0 and self.t - w["t"] > 0.2 and not self._havada(o) and \
                    self._seg(w["a"], w["b"], o["p"], o["r"] * 0.8):
                w["tik"] = 1.0
                o["yavas"] = max(o["yavas"], 1.1)
                self.hasar(self._rk(w["sahip"]), w["hasar"], "ag_takil", w["sahip"])
                self.olay.append((self.t, "ag_takil", 0, self._rk(w["sahip"])))
            kalan.append(w)
        self.ag = kalan

    def _s_salin(self, i, s, st, dt):
        """Venom: rakibe dokunaç/ağ atar, ona tutunup etrafında kayar; rakibi başka yöne savurur, biraz çeker."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or d["bag"] > 0 or self._havada(o):
            return
        y = o["p"] - d["p"]
        uz = float(np.linalg.norm(y))
        if uz > s.get("menzil", 750):
            return
        st["bek"] = s.get("bek", 2.6)
        d["bag"] = s.get("sure", 0.55)
        d["bag_yon"] = 1 if self.rnd.random() < 0.5 else -1
        n_ = y / max(uz, 1e-6)
        sg = -d["bag_yon"]
        o["v"] = np.array([-n_[1] * sg, n_[0] * sg]) * 0.85 - n_ * 0.15
        o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))
        o["p"] = self._kirp(o["p"] - n_ * s.get("cek", 45), o["r"])
        o["kos"] = 0.3
        self.hasar(self._rk(i), s.get("hasar", 6), "salin", i)
        d["poz"], d["poz_t"] = "ag", self.t
        self.olay.append((self.t, "salin", 0, i))

    def _s_dil(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or self._havada(o):
            return
        if float(np.linalg.norm(o["p"] - d["p"])) < d["r"] + o["r"] + s.get("menzil", 160):
            st["bek"] = s.get("bek", 1.4)
            self.hasar(self._rk(i), s.get("hasar", 5), "dil", i)
            if s.get("emme") and d["can"] < d["maxcan"] * s.get("emme_esik", 0.5):
                # canı azaldıysa dille rakipten biraz can çeker
                al = s.get("hasar", 5) * s["emme"]
                d["can"] = min(d["maxcan"], d["can"] + al)
                if self.kayit:
                    self.yazi.append([d["p"][0], d["p"][1] - d["r"] - 14, f"+{al:g}", self.t, "iyi"])
            o["p"] = self._kirp(o["p"] + self._yon(o["p"], d["p"]) * s.get("cek", 40), o["r"])   # dil rakibi çeker
            self._fx("dil", i=i)
            self.olay.append((self.t, "dil", 0, i))

    def _s_sicra(self, i, s, st, dt):
        """Hulk: rakibin gideceği yere ZIPLAR, yere çakılır: şok dalgası + çatlak."""
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0 or d["bag"] > 0:
            return
        st["bek"] = s.get("bek", 4.2)
        d["hava"] = d["hava_top"] = s.get("sure", 0.8)
        d["hava_a"] = d["p"].copy()
        d["hava_b"] = self._kirp(o["p"] + o["v"] * o["hiz"] * s.get("sure", 0.8) * 0.8, d["r"])
        d["inis_s"] = s
        self.olay.append((self.t, "sicra", 0, i))

    def _s_gok_inis(self, i, s, st, dt):
        """Thor: son evreye gelince BİR KEZ göğe uçar, haritanın rastgele bir yerine yıldırımla iner + 3-5 yıldırım."""
        d = self.f[i]
        ev = d["k"].get("evreler") or []
        if d["gok_oldu"] or not ev or d["evre"] < len(ev) - 1:
            return
        d["gok_oldu"] = True
        d["gokte"] = s.get("sure", 1.1)
        d["hava_b"] = self._rastgele_nokta(120)
        d["inis_s"] = s
        self.olay.append((self.t, "gok", 0, i))

    def _s_karga(self, i, s, st, dt):
        """Odin: etrafında dönen kargalar; dokunduğuna vurur, arada biri rakibe dalar."""
        d, o = self.f[i], self.f[self._rk(i)]
        if "kargalar" not in st:
            st["kargalar"] = [{"aci": j * 2 * math.pi / s.get("adet", 3), "p": d["p"].copy(), "dalis": 0.0, "bek": 0.0}
                              for j in range(s.get("adet", 3))]
        if st["bek"] <= 0:
            st["bek"] = s.get("bek", 2.2)
            bos = [k for k in st["kargalar"] if k["dalis"] <= 0]
            if bos:
                self.rnd.choice(bos)["dalis"] = 1.1
                self.olay.append((self.t, "karga", 0, i))
        for k in st["kargalar"]:
            k["bek"] = max(0.0, k["bek"] - dt)
            if k["dalis"] > 0:
                k["dalis"] -= dt
                y = o["p"] - k["p"]
                k["p"] = k["p"] + y / max(1e-6, float(np.linalg.norm(y))) * min(float(np.linalg.norm(y)), 1000 * dt)
            else:
                k["aci"] += 3.2 * dt
                hedef = d["p"] + np.array([math.cos(k["aci"]), math.sin(k["aci"])]) * s.get("r", 115)
                k["p"] = k["p"] + (hedef - k["p"]) * min(1.0, 9 * dt)
            if k["bek"] <= 0 and not self._havada(o) and float(np.linalg.norm(o["p"] - k["p"])) < o["r"] + 16:
                k["bek"] = 0.6
                carpan = 1.8 if k["dalis"] > 0 else 1.0
                k["dalis"] = 0.0
                self.hasar(self._rk(i), s.get("hasar", 3) * carpan, "karga", i)

    def _s_bekle_isinlan(self, i, s, st, dt):
        """0.5 sn durur (rün çemberi), sonra başka bir yere ışınlanır."""
        d = self.f[i]
        if st.get("faz") == "bekle":
            if d["dur"] <= 0:
                eski = d["p"].copy()
                d["p"] = self._rastgele_nokta(100)
                d["isinlan_t"] = self.t
                self._fx("isinlan", a=eski, b=d["p"].copy(), renk=d["k"]["renk"])
                self.olay.append((self.t, "isinlan", 0, i))
                st["faz"] = None
                st["bek"] = s.get("bek", 3.5)
            return
        if st["bek"] <= 0:
            st["faz"] = "bekle"
            d["dur"] = s.get("bekle", 0.5)

    def _s_kanca(self, i, s, st, dt):
        """Batman: duvara kanca atar, hızla oraya çekilir."""
        d = self.f[i]
        if st["bek"] > 0 or d["bag"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        aci = self.rnd.uniform(0, 2 * math.pi)
        _a, b = self._duvar_kesis(d["p"], aci)
        d["v"] = self._yon(d["p"], b)
        d["kos"] = 0.5
        self._fx("kanca", i=i, b=b)
        self.olay.append((self.t, "kanca", 0, i))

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
        o = self.f[self._rk(i)]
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
            self.hasar(self._rk(i), s.get("hasar", 30), "defter", i)
            self.olay.append((self.t, "defter", 0, i))

    def _s_isinlan(self, i, s, st, dt):
        d, o = self.f[i], self.f[self._rk(i)]
        if st["bek"] > 0:
            return
        st["bek"] = s.get("bek", 3.0)
        a = self.rnd.uniform(0, 6.28)
        d["p"] = self._kirp(o["p"] + np.array([math.cos(a), math.sin(a)]) * (d["r"] + o["r"] + 5), d["r"])
        self.hasar(self._rk(i), s.get("hasar", 8), "isinlan", i)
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
        d, o = self.f[i], self.f[self._rk(i)]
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
            if mm["s"].get("yonel") and not mm["geri"]:   # hafifçe rakibe yönelen mermi (batarang)
                hedef = self.f[self._yakin(mm["p"], mm["sahip"])]["p"] - mm["p"]
                hiz_ = float(np.linalg.norm(mm["v"]))
                yeni = mm["v"] / max(1e-6, hiz_) + hedef / max(1e-6, float(np.linalg.norm(hedef))) * mm["s"]["yonel"] * dt
                mm["v"] = yeni / max(1e-6, float(np.linalg.norm(yeni))) * hiz_
            mm["p"] = mm["p"] + mm["v"] * dt
            o = self.f[self._yakin(mm["p"], mm["sahip"])]
            if self._havada(o):
                if AX0 < mm["p"][0] < AX0 + AS and AY0 < mm["p"][1] < AY0 + AS:
                    kalan.append(mm)
                continue
            # kalkan yansıtır
            yansidi = False
            for sv, st in zip(o["saldiri"], o["durum"]):
                if sv["t"] == "kalkan" and float(np.linalg.norm(mm["p"] - o["p"])) < o["r"] + 45:
                    a = math.atan2(mm["p"][1] - o["p"][1], mm["p"][0] - o["p"][0])
                    if abs((a - st["aci"] + math.pi) % (2 * math.pi) - math.pi) < sv.get("yay", 1.3):
                        mm["sahip"], mm["v"], mm["geri"] = self._yakin(mm["p"], mm["sahip"]), -mm["v"], False
                        self.olay.append((self.t, "savus", 0, mm["sahip"]))
                        yansidi = True
                if sv["t"] == "bicak" and sv.get("savus", True) and mm["sekil"] not in ("ates", "lazer"):
                    for j in range(sv.get("adet", 1)):
                        a = st["aci"] + j * 2 * math.pi / sv.get("adet", 1)
                        uc = o["p"] + np.array([math.cos(a), math.sin(a)]) * (o["r"] + st["uzun"])
                        if self._seg(o["p"], uc, mm["p"], mm["r"] + 6):
                            mm["omur"] = 99
                            self.olay.append((self.t, "savus", 0, self._yakin(mm["p"], mm["sahip"])))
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
                elif e == "kabarcik":         # köpük baloncuğu: içine hapseder, rakip bir süre kıpırdayamaz
                    o["kabarcik"] = mm["s"].get("hapis", 1.1)
                    o["donuk"] = max(o["donuk"], mm["s"].get("hapis", 1.1))
                elif e == "itme":
                    o["v"] = mm["v"] / max(1e-6, float(np.linalg.norm(mm["v"])))
                    o["p"] = o["p"] + o["v"] * 40
                elif e == "ates":
                    self.alan.append({"p": mm["p"].copy(), "r": 110, "hasar": 2, "sahip": mm["sahip"], "tur": "sureli",
                                      "sure": 2.0, "tik": 0.0, "sekil": "ates", "etki": "", "yas": 0.0})
                elif e == "kahve":           # sıcak kahve: yere sıçrar, kaynar birikinti bırakır (basan yanar ve yavaşlar)
                    self.alan.append({"p": mm["p"].copy(), "r": 95, "hasar": 1.5, "sahip": mm["sahip"], "tur": "sureli",
                                      "sure": 2.5, "tik": 0.0, "sekil": "kahve", "etki": "yavas", "yas": 0.0})
                elif e == "patla":
                    self.alan.append({"p": mm["p"].copy(), "r": 130, "gecikme": 0.0, "hasar": 0, "sahip": mm["sahip"],
                                      "tur": "gecikmeli", "sekil": "bomba", "etki": "", "yas": 0.0})
                self.hasar(self._yakin(mm["p"], mm["sahip"]), mm["hasar"], "mermi_" + mm["sekil"], mm["sahip"])
                if mm["geri"]:
                    mm["omur"] = max(mm["omur"], 0.56)
                    kalan.append(mm)
                continue
            ic = AX0 < mm["p"][0] < AX0 + AS and AY0 < mm["p"][1] < AY0 + AS
            if YUVARLAK:
                ic = float(np.linalg.norm(mm["p"] - MERKEZ)) < AS / 2
            if not ic and not mm["geri"]:
                if mm["sekme"] > 0:
                    mm["sekme"] -= 1
                    if YUVARLAK:
                        n_ = (mm["p"] - MERKEZ) / max(1e-6, float(np.linalg.norm(mm["p"] - MERKEZ)))
                        mm["v"] = mm["v"] - 2 * float(np.dot(mm["v"], n_)) * n_
                    else:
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
            o = self.f[self._yakin(z["p"], z["sahip"])]
            mes = float(np.linalg.norm(o["p"] - z["p"]))
            z["yas"] += dt
            if z["tur"] == "mayin":
                z["kur"] -= dt
                if z["kur"] <= 0 and mes < o["r"] + 30 and z.get("sekil") in ("muz", "sarmasik", "agtuzak", "kapan") and not self._havada(o):
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "temas", z["sahip"])   # muz kabuğu: kayar
                    sarm = z.get("sekil") in ("sarmasik", "agtuzak", "kapan")                      # sarmaşık / ağ / kapan: bağlar
                    o["donuk"] = max(o["donuk"], 0.75 if sarm else 0.7)
                    o["sars"] = max(o["sars"], 0.4)
                    self._fx("yazi" if sarm else "pow", p=o["p"].copy(),
                             yazi=({"agtuzak": "STUCK!", "kapan": "TRAPPED!"}.get(z.get("sekil"), "ROOTED!")) if sarm else "SLIP!")
                    if z.get("sekil") == "sarmasik":
                        self.alan.append({"p": o["p"].copy(), "r": o["r"], "hasar": 0, "sahip": z["sahip"], "tur": "sureli",
                                          "sure": 0.75, "tik": 9.0, "sekil": "sarmasik", "etki": "", "yas": 0.0})
                    self.olay.append((self.t, "kacis", 0, z["sahip"]))
                    continue
                if z["kur"] <= 0 and mes < o["r"] + 30 and z.get("sekil") == "mum" and not self._havada(o):
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "alan_ates", z["sahip"])   # mum: yakar,
                    o["yanma"], o["yanma_k"] = max(o["yanma"], 1.5), z["sahip"]                       # eriyen mumda yavaşlar
                    self.alan.append({"p": z["p"].copy(), "r": 85, "hasar": 1, "sahip": z["sahip"], "tur": "sureli",
                                      "sure": 3.0, "tik": 0.0, "sekil": "mum_eriyik", "etki": "yavas", "yas": 0.0})
                    self._fx("yazi", p=o["p"].copy(), yazi="HOT WAX!")
                    self.olay.append((self.t, "mum", 0, z["sahip"]))
                    continue
                if z["kur"] <= 0 and mes < o["r"] + 30:
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "mayin", z["sahip"])
                    kalan.append({**z, "tur": "patlama", "yas": 0.0})
                    self.olay.append((self.t, "patlama", 0, z["sahip"]))
                    continue
                kalan.append(z)
            elif z["tur"] == "cit":      # lazer çit: iki direk arasında ışın; geçen yanar
                z["sure"] -= dt
                if z["sure"] <= 0:
                    continue
                a_, b_ = z["p"], z["b"]
                ab = b_ - a_
                u_ = float(np.clip(np.dot(o["p"] - a_, ab) / max(1e-6, float(np.dot(ab, ab))), 0, 1))
                yak_ = float(np.linalg.norm(o["p"] - (a_ + ab * u_)))
                z["tik"] -= dt
                if yak_ < o["r"] + 8 and z["tik"] <= 0 and not self._havada(o):
                    z["tik"] = 0.35
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "isin", z["sahip"])
                kalan.append(z)
            elif z["tur"] == "takip":    # rakibi takip eden yağmur bulutu: üstünde durdukça ıslatır, yavaşlatır
                z["sure"] -= dt
                if z["sure"] <= 0:
                    continue
                fark = o["p"] - z["p"]
                uz = float(np.linalg.norm(fark))
                z["p"] = z["p"] + fark / max(uz, 1e-6) * min(uz, z.get("hiz", 260) * dt)
                z["tik"] -= dt
                if mes < z["r"] + o["r"] * 0.5 and z["tik"] <= 0:
                    z["tik"] = 0.5
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "alan_" + z["sekil"], z["sahip"])
                    o["yavas"] = max(o["yavas"], 0.6)
                kalan.append(z)
            elif z["tur"] == "sakiz":     # yere yapışmış sakız: basan rakip bir an yapışır, sakız uzayıp kopar
                z["sure"] -= dt
                z["tik"] -= dt
                if z["sure"] <= 0:
                    continue
                if mes < z["r"] + o["r"] * 0.5 and z["tik"] <= 0 and not self._havada(o):
                    o["donuk"] = max(o["donuk"], 0.6)
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "temas", z["sahip"])
                    self._fx("yazi", p=o["p"].copy(), yazi="STUCK!")
                    self.olay.append((self.t, "sakiz", 0, z["sahip"]))
                    continue
                kalan.append(z)
            elif z["tur"] == "trambolin":   # akrobat trambolini: basan rakip havaya fırlar, başka yere düşer
                z["sure"] -= dt
                z["tik"] -= dt
                if z["sure"] <= 0:
                    continue
                oi_ = self._yakin(z["p"], z["sahip"])
                if mes < z["r"] + o["r"] * 0.6 and z["tik"] <= 0 and not self._havada(o) and o["dur"] <= 0:
                    z["tik"], z["vur_t"] = 0.8, self.t
                    a_ = self.rnd.uniform(0, 2 * math.pi)
                    o["hava"] = o["hava_top"] = z["ucus"]
                    o["hava_a"] = o["p"].copy()
                    o["hava_b"] = self._kirp(o["p"] + np.array([math.cos(a_), math.sin(a_)]) * self.rnd.uniform(220, 360), o["r"])
                    o["inis_s"] = {"t": "trambolin", "hasar": z["hasar"], "sahip": z["sahip"], "r": 0}
                    self._fx("yazi", p=o["p"].copy(), yazi="BOING!")
                    self.olay.append((self.t, "trambolin", 0, z["sahip"]))
                kalan.append(z)
            elif z["tur"] == "tampon":   # langırt tamponu: değen rakip hızla geri seker
                z["sure"] -= dt
                z["tik"] -= dt
                if z["sure"] <= 0:
                    continue
                if mes < z["r"] + o["r"] and z["tik"] <= 0 and not self._havada(o):
                    z["tik"], z["vur_t"] = 0.4, self.t
                    n_ = self._yon(z["p"], o["p"])
                    o["v"] = n_
                    o["p"] = self._kirp(z["p"] + n_ * (z["r"] + o["r"] + 2), o["r"])
                    o["kos"] = max(o["kos"], 0.45)
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "temas", z["sahip"])
                    self._fx("yazi", p=o["p"].copy(), yazi="BOING!")
                kalan.append(z)
            elif z["tur"] == "tuzak":    # Joker'in yumruk kutusu: rakip yaklaşınca yaylı eldiven fırlar
                z["sure"] -= dt
                if mes < z["r"] + o["r"] and not self._havada(o):
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "temas", z["sahip"])
                    o["v"] = self._yon(z["p"], o["p"])
                    o["kos"] = 0.35
                    self._fx("pow", p=o["p"].copy(), yazi="BOING!")
                    kalan.append({**z, "tur": "patlama", "yas": 0.0})
                    self.olay.append((self.t, "temas", 9, z["sahip"]))
                elif z["sure"] > 0:
                    kalan.append(z)
            elif z["tur"] == "patlama":
                if z["yas"] < 0.45:
                    kalan.append(z)
            elif z["tur"] == "gecikmeli":
                z["gecikme"] -= dt
                if z["gecikme"] <= 0:
                    if mes < z["r"] + o["r"] and z["hasar"]:
                        self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "alan_" + z["sekil"], z["sahip"])
                        if z.get("etki") == "dondur":
                            o["donuk"] = max(o["donuk"], 1.2)
                        if z.get("etki") == "firlat" and not self._havada(o):     # taş sütun: rakibi havaya fırlatır
                            a_ = self.rnd.uniform(0, 2 * math.pi)
                            o["hava"] = o["hava_top"] = 0.85
                            o["hava_a"] = o["p"].copy()
                            o["hava_b"] = self._kirp(o["p"] + np.array([math.cos(a_), math.sin(a_)]) * self.rnd.uniform(160, 280), o["r"])
                            o["inis_s"] = {"t": "trambolin", "hasar": 5, "sahip": z["sahip"], "r": 0}
                            self._fx("pow", p=o["p"].copy(), yazi="UPLIFT!")
                        if z.get("etki") == "yavas":
                            o["yavas"] = 2.0
                    self.olay.append((self.t, {"yildirim": "simsek", "can": "can_cal", "dolap": "dolap", "domino": "domino", "lobut": "lobut", "fisek": "fisek", "su_dalga": "sik_su", "sutun": "sutun", "comlek": "kirilma"}.get(z["sekil"], "patlama"), 0, z["sahip"]))
                    if z["sekil"] == "comlek":       # çömlek kırıldı: keskin parçalar her yöne saçılır
                        for q_ in range(6):
                            a_ = q_ * math.pi / 3 + self.rnd.uniform(-0.2, 0.2)
                            self.mermi.append({"p": z["p"].copy(), "v": np.array([math.cos(a_), math.sin(a_)]) * 760, "r": 10,
                                               "hasar": 3, "sahip": z["sahip"], "sekil": "kirik", "etki": "", "geri": False, "sekme": 0,
                                               "omur": 4.4, "renk": (60, 110, 190), "kaynak": {}, "s": {}})
                    if z["sekil"] not in ("can", "dolap", "domino", "lobut", "su_dalga", "sutun", "comlek"):
                        self._leke(z["p"], "yanik", z["r"] * (0.7 if z["sekil"] == "yildirim" else 0.9))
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
                    self.hasar(self._yakin(z["p"], z["sahip"]), z["hasar"], "alan_" + z["sekil"], z["sahip"])
                    if z.get("etki") == "yavas":
                        o["yavas"] = 1.0
                    if z.get("etki") == "kay" and o["kos"] <= 0:     # buz izi: kayıp kontrolsüz savrulur
                        o["kos"] = 0.45
                        self._fx("yazi", p=o["p"].copy(), yazi="WHOA!")
                    if z.get("etki") == "zehir":
                        o["zehir"] = min(4, o["zehir"] + 1)
                if z.get("etki") == "cek" and mes < z["r"] * 2.2:
                    o["v"] = o["v"] + (z["p"] - o["p"]) / max(1.0, mes) * 3.0 * dt
                    o["v"] = o["v"] / max(1e-6, float(np.linalg.norm(o["v"])))
                kalan.append(z)
        self.alan = kalan

    def _klon_hasar(self, mn, miktar):
        mn["hp"] -= miktar
        if self.kayit:
            self.yazi.append([mn["p"][0], mn["p"][1] - mn["r"] - 14, f"-{miktar * 10:.0f}", self.t, "hasar"])

    def _minyonlar(self, dt):
        kalan = []
        for mn in self.minyon:
            if "omur" in mn:
                mn["omur"] -= dt
                if mn["omur"] <= 0:
                    self._fx("isinlan", a=mn["p"].copy(), b=mn["p"].copy(), renk=self.f[mn["sahip"]]["k"]["renk"])
                    continue
            if mn.get("tam"):                    # gerçek klon: rakibi kovalar, vurulabilir, canı biterse "puf" diye kaybolur
                o = self.f[self._yakin(mn["p"], mn["sahip"])]
                hedef = self._yon(mn["p"], o["p"])
                yeni = mn["v"] + hedef * 2.5 * dt
                mn["v"] = yeni / max(1e-6, float(np.linalg.norm(yeni)))
                mn["p"] = self._kirp(mn["p"] + mn["v"] * HIZ * 0.85 * dt, mn["r"])
                mn["bek"] -= dt
                mn["vur_bek"] -= dt
                if mn["bek"] <= 0 and float(np.linalg.norm(mn["p"] - o["p"])) < o["r"] + mn["r"] and not self._havada(o):
                    mn["bek"] = 0.7
                    self.hasar(self._yakin(mn["p"], mn["sahip"]), mn["hasar"], "klon", mn["sahip"])
                    mn["v"] = -hedef
                    self._klon_hasar(mn, 1.0)
                if mn["vur_bek"] <= 0:          # rakibin dönen silahı klona değerse
                    for sv, st in zip(o["saldiri"], o["durum"]):
                        if sv["t"] != "bicak":
                            continue
                        for j in range(sv.get("adet", 1)):
                            a = st["aci"] + j * 2 * math.pi / sv.get("adet", 1)
                            uc = o["p"] + np.array([math.cos(a), math.sin(a)]) * (o["r"] + st["uzun"])
                            if self._seg(o["p"], uc, mn["p"], mn["r"]):
                                self._klon_hasar(mn, sv.get("hasar", 8) * 0.8)
                                mn["vur_bek"] = 0.35
                for mm in self.mermi:            # rakibin mermileri
                    if mm["sahip"] != mn["sahip"] and mm["omur"] < 50 and \
                            float(np.linalg.norm(mm["p"] - mn["p"])) < mn["r"] + mm["r"]:
                        mm["omur"] = 99
                        self._klon_hasar(mn, mm["s"].get("hasar", 5))
                if mn["hp"] > 0:
                    kalan.append(mn)
                else:
                    self._fx("pow", p=mn["p"].copy(), yazi="POOF!")
                    self._leke(mn["p"], "duman", 60)
                    self.olay.append((self.t, "klon_ol", 0, mn["sahip"]))
                continue
            if mn["sekil"] == "nota":            # müzik notası: rakibin peşinden süzülür
                o_ = self.f[self._yakin(mn["p"], mn["sahip"])]
                hz_ = float(np.linalg.norm(mn["v"])) or 500.0
                yeni_ = mn["v"] / hz_ + self._yon(mn["p"], o_["p"]) * 3.0 * dt
                mn["v"] = yeni_ / max(1e-6, float(np.linalg.norm(yeni_))) * hz_
            mn["p"] = mn["p"] + mn["v"] * dt
            mn["bek"] -= dt
            for k in (0, 1):
                lo, hi = (AX0 if k == 0 else AY0) + mn["r"], (AX0 if k == 0 else AY0) + AS - mn["r"]
                if mn["p"][k] < lo or mn["p"][k] > hi:
                    mn["p"][k] = min(max(mn["p"][k], lo), hi)
                    mn["v"][k] *= -1
            if YUVARLAK and float(np.linalg.norm(mn["p"] - MERKEZ)) > AS / 2 - mn["r"]:
                n_ = (mn["p"] - MERKEZ) / max(1e-6, float(np.linalg.norm(mn["p"] - MERKEZ)))
                mn["p"] = MERKEZ + n_ * (AS / 2 - mn["r"])
                if float(np.dot(mn["v"], n_)) > 0:
                    mn["v"] = mn["v"] - 2 * float(np.dot(mn["v"], n_)) * n_
            o = self.f[self._yakin(mn["p"], mn["sahip"])]
            if mn["bek"] <= 0 and float(np.linalg.norm(mn["p"] - o["p"])) < o["r"] + mn["r"]:
                mn["bek"], mn["can"], mn["v"] = 0.6, mn["can"] - 1, -mn["v"]
                self.hasar(self._yakin(mn["p"], mn["sahip"]), mn["hasar"], "klon", mn["sahip"])
                if mn["sekil"] == "kaya" and not self._havada(o):     # dev kaya: ezip geçer, rakibi savurur
                    o["v"] = self._yon(mn["p"], o["p"])
                    o["kos"] = max(o["kos"], 0.35)
                    o["donuk"] = max(o["donuk"], 0.25)
                    self._fx("pow", p=o["p"].copy(), yazi="CRUSH!")
                    self.olay.append((self.t, "kaya_ez", 0, mn["sahip"]))
                if mn["sekil"] == "nota" and not self._havada(o):     # nota değince rakip bir an dans etmeden duramaz
                    o["donuk"] = max(o["donuk"], 0.6)
                    self._fx("yazi", p=o["p"].copy(), yazi="DANCE!")
                    self.olay.append((self.t, "dans_et", 0, mn["sahip"]))
            if mn["can"] > 0:
                kalan.append(mn)
        self.minyon = kalan

    def _trenler(self, dt):
        kalan = []
        for tr in self.tren:
            yol = tr["yol"]
            adim = 1300 * dt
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
            o = self.f[self._yakin(tr["p"], tr["sahip"])]
            if not tr["vurdu"] and not self._havada(o) and float(np.linalg.norm(o["p"] - tr["p"])) < o["r"] + 55:
                tr["vurdu"] = True
                self.hasar(self._yakin(tr["p"], tr["sahip"]), tr["hasar"], "tren", tr["sahip"])
            if tr["k"] < len(yol) - 1:
                kalan.append(tr)
        self.tren = kalan

    def _stat(self, d) -> tuple[str, str] | None:
        """Her vuruşta büyüyen güç (ekranda canlı sayaç): ('DAMAGE', '12'), ('LENGTH', '240'), ('ARROWS', 'x3')..."""
        for sv, st in zip(d["saldiri"], d["durum"]):
            t, n = sv.get("t"), st.get("isabet", 0)
            if t == "bicak" and sv.get("hasar_artis"):
                return "DAMAGE", f"{sv.get('hasar', 8) + n * sv['hasar_artis']:.0f}"
            if t == "bicak" and sv.get("buyu"):
                return "LENGTH", f"{st['uzun']:.0f}"
            if t == "bicak" and sv.get("donme_artis"):
                return "SPIN", f"x{1 + n * sv['donme_artis']:.1f}"
            if t == "mermi" and sv.get("artis"):
                return "ARROWS", f"x{int(st.get('sayi', 1))}"
            if t == "temas" and sv.get("buyu"):
                return "SIZE", f"x{d['r'] / (R0 * d['k'].get('boy', 1.0)):.1f}"
            if t == "temas" and sv.get("hiz_carpan"):
                return "SPEED", f"x{d['hiz'] / (HIZ * d['k'].get('hiz', 1.0)):.1f}"
        return None

    def durum(self):
        return {"f": [{"k": d["k"], "elendi": d["elendi"], "elim_t": d["elim_t"], "hedef_i": d["hedef_i"],
                       "p": d["p"].copy(), "v": d["v"].copy(), "r": d["r"], "can": d["can"],
                       "maxcan": d["maxcan"], "sars": d["sars"], "ulti": d["ulti"], "zehir": d["zehir"], "yavas": d["yavas"], "donuk": d["donuk"],
                       "kucuk": d["kucuk"], "evre": d["evre"], "evre_t": d["evre_t"], "goz": d["goz"],
                       "ors_t": d["ors_t"], "atis_t": d["atis_t"], "hava": d["hava"], "hava_top": d["hava_top"],
                       "gokte": d["gokte"], "hava_b": None if d["hava_b"] is None else d["hava_b"].copy(),
                "kazi_a": None if d.get("kazi_a") is None or (d["inis_s"] or {}).get("t") != "kazi" else d["kazi_a"].copy(),
                       "bag": d["bag"], "dur": d["dur"], "kos": d["kos"], "yumruk_t": d["yumruk_t"], "araba": d["araba"],
                       "dokunulmaz": d["dokunulmaz"], "isinlan_t": d["isinlan_t"], "carp_t": d["carp_t"],
                       "carp_eksen": d["carp_eksen"], "kanama": d["kanama"], "vahsi": d["vahsi"], "yanma": d["yanma"], "form2": d["form2"], "kabarcik": d["kabarcik"], "sus": d["sus"], "girdap": d["girdap"],
                       "harley": d["harley"], "harley_aci": d["harley_aci"], "donus_k": d["donus_k"], "versiyon": d["versiyon"], "insan": d["insan"],
                       "poz": d["poz"], "poz_t": d["poz_t"], "tut": d["tut"], "tutan": d["tutan"], "yalvar": d["yalvar"],
                       "carpan": self.carpan(d), "saldiri": d["saldiri"], "stat": self._stat(d),
                       "durum": [{"aci": st["aci"], "uzun": st["uzun"], "hedef": st["hedef"] is not None,
                                  "sayac": st["sayac"], "gor": st.get("gor")} for st in d["durum"]]} for j, d in enumerate(self.f)],
                "mermi": [(m["p"].copy(), m["v"].copy(), m["sekil"], m["r"], m["renk"]) for m in self.mermi],
                "alan": [dict(p=z["p"].copy(), r=z["r"], tur=z["tur"], sekil=z.get("sekil", ""), yas=z["yas"],
                              gecikme=z.get("gecikme", 0), renk=z.get("renk"), sure=z.get("sure", 0), ad=z.get("ad", ""),
                              vur_t=z.get("vur_t", -9.0), b=None if z.get("b") is None else z["b"].copy())
                         for z in self.alan],
                "isin": [dict(a=x["a"], b=x["b"], renk=x["renk"], kalin=x["kalin"], yas=self.t - x["t"], omur=x.get("omur", 0.25),
                              dalga=x.get("dalga", False)) for x in self.isin],
                "minyon": [(m["p"].copy(), m["r"], m["sahip"], m["sekil"] + (f":{m['renk_i']}" if m["sekil"] == "balon" else ""),
                            (m["hp"] / m["maxhp"]) if m.get("tam") else None)
                           for m in self.minyon],
                "diken": [(dk["p"].copy(), dk["kenar"], dk["boy"], dk["renk"]) for dk in self.diken],
                "ray": [[(r["yol"], r["t"]) for r in rr] for rr in self.ray],
                "ray_iz": [next((list(st.get("iz", [])) for sv, st in zip(d["saldiri"], d["durum"]) if sv["t"] == "ray"), [])
                           for d in self.f],
                "ag": [(w["a"], w["b"], w["kaynak"], w["t"], w["son"], w["renk"]) for w in self.ag],
                "fx": [dict(x) for x in self.fx], "leke": [dict(x) for x in self.leke],
                "asinma": [(a_["p"].copy(), a_["t"]) for a_ in self.asinma],
                "gocuk": [dict(g_) for g_ in self.gocuk],
                "yunus": [(y["p"].copy(), y["v"], y["t"], y.get("arac", "yunus")) for y in self.yunus],
                "karga": [(k["p"].copy(), j, k["dalis"] > 0) for j, d in enumerate(self.f)
                          for sv, st in zip(d["saldiri"], d["durum"]) for k in st.get("kargalar", [])],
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


def dovus(a, b, tohum, kayit=True, can_a=None, can_b=None, en_uzun=66.0, kuyruk=5.2, ekler=None):
    """kuyruk: nakavttan sonra kaç saniye daha kayıt (kazanan yazısı + "sırada kim dövüşsün?" cümlesi sığsın)."""
    rnd = random.Random(tohum)
    d = Dovus(a, b, rnd, can_a, can_b, kayit, ani_t=en_uzun - 14, ekler=ekler)
    kareler = []
    while True:
        d.adim(1 / FPS / 2)
        d.adim(1 / FPS / 2)
        if kayit:
            kareler.append(d.durum())
        if d.kazanan is None and d.t >= en_uzun + 6:
            if d.ffa:
                d.kazanan = max(d._canli(), key=lambda j: d.f[j]["can"] / d.f[j]["maxcan"])
            else:
                d.kazanan = 0 if d.f[0]["can"] / d.f[0]["maxcan"] >= d.f[1]["can"] / d.f[1]["maxcan"] else 1
            d.bitis = d.t
            d.olay.append((d.t, "ko", 0, d.kazanan))
        if d.kazanan is not None and (not kayit or d.t - d.bitis >= kuyruk):
            break
    return kareler, d.olay, d.kazanan, d.bitis, [x["can"] for x in d.f]


def yakin_tohum(a, b, tohum, deneme: int = 24, can_a=None, can_b=None, en_uzun=66.0, en_kisa=30.0,
                kazan: int | None = None) -> int:
    """Kapışması YAKIN biten tohumu seç: kazananın kalan canı en az olan (ölümüne dövüş, son saniyeye kadar heyecan).
    Çok kısa biten ya da süreye kalan maçlar cezalı. kazan verilirse o tarafın kazandığı tohumlar öne alınır."""
    en_iyi, puan_en = tohum, 1e9
    sure_doldu = True
    j = 0
    while j < deneme or (sure_doldu and j < deneme * 5):    # en iyisi bile süreye kaldıysa aramayı uzat
        t = tohum + j * 7919
        j += 1
        _k, _o, z, bitis, canlar = dovus(a, b, t, False, can_a, can_b, en_uzun)
        puan = max(0.0, canlar[z]) + (1000 if kazan is not None and z != kazan else 0)
        doldu = bitis >= en_uzun + 5.9                         # nakavt yok, süre bitti: hakem kararı
        if bitis < en_kisa:
            puan += 40 + (en_kisa - bitis) * 3
        if bitis > en_uzun:
            puan += 25 + (bitis - en_uzun) * 6     # süreye kalan maç (70+ sn) izleyiciyi yarıda kaybettirir
        if doldu:
            puan += 300                            # gerçek nakavtla biten her maç süreye kalandan iyidir
        if puan < puan_en:
            en_iyi, puan_en, sure_doldu = t, puan, doldu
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
        if mac <= 0:            # herkes herkesle (her turda taraflar değişir): rastgele eşleşmeden çok daha az gürültü
            for n, (x, y) in enumerate((a_, b_) for a_ in ids for b_ in ids if a_ < b_):
                if (n + it) % 2:
                    x, y = y, x
                isler.append((x, x, y, {**kd[x], "dayan": dayan[x]}, {**kd[y], "dayan": dayan[y]}, rnd.randrange(10 ** 9)))
        else:
            for i in ids:
                for j in range(mac):
                    b = rnd.choice([x for x in ids if x != i])
                    x, y = (i, b) if j % 2 else (b, i)
                    isler.append((i, x, y, {**kd[x], "dayan": dayan[x]}, {**kd[y], "dayan": dayan[y]},
                                  rnd.randrange(10 ** 9)))
        sonuc = (havuz.map(_denge_mac, isler, chunksize=8) if havuz else map(_denge_mac, isler))
        for (i, x, y, *_), z in zip(isler, sonuc):
            if mac <= 0:
                kaz[x].append(1.0 if z == 0 else 0.0)
                kaz[y].append(1.0 if z == 1 else 0.0)
            else:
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


# ================================================================ yorumlardan eşleşme isteği
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", s.translate(_ASCII).lower()).strip()


def _zaman_anahtar(t: str) -> float:
    """Yorum zamanı (Instagram "2026-12-14T10:00:00+0000", YouTube "...Z", Facebook ISO) -> sıralama için saniye.
    Okunamazsa 0 (en eski sayılır)."""
    from datetime import datetime, timezone
    t = str(t or "").strip()
    if not t:
        return 0.0
    t = t.replace("Z", "+00:00")
    t = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", t)
    try:
        z = datetime.fromisoformat(t)
    except ValueError:
        return 0.0
    if z.tzinfo is None:
        z = z.replace(tzinfo=timezone.utc)
    return z.timestamp()


def kisi_anahtar(kim: str) -> str:
    """Yorum yazanın adı, karşılaştırma için (@, boşluk, büyük harf farkı yok). Bilinmiyorsa ''."""
    k = re.sub(r"\s+", "", str(kim or "")).lstrip("@").lower()
    return "" if k in ("", "?") else k


def istek_sirala(yorumlar: list[dict], seri: str, engelli: set[str] | None = None) -> list[tuple[str, str, int, dict]]:
    """Yorumlardaki dövüş istekleri, KİMİN yazdığına bakarak: [(id_a, id_b, kaç kişi istedi, isteyen yorum)].
    En yeni yorum önce gelir (eşitse çok kalp alan). engelli: isteği yakın zamanda yapılmış kişiler; onların
    yorumları atlanır (aynı kişinin isteği iki gün üst üste yapılmaz)."""
    engelli = engelli or set()
    adaylar: dict[tuple[str, str], dict] = {}
    kisiler: dict[tuple[str, str], set] = {}
    for y in yorumlar:
        bul = istek_bul([str(y.get("metin", ""))], seri)
        if not bul:
            continue
        cift = (bul[0][0], bul[0][1])
        kim = kisi_anahtar(y.get("kim", ""))
        kisiler.setdefault(cift, set()).add(kim or str(y.get("id") or id(y)))
        if kim and kim in engelli:
            continue
        sira = (_zaman_anahtar(y.get("t", "")), int(y.get("begeni") or 0))
        eski = adaylar.get(cift)
        if eski is None or sira > (_zaman_anahtar(eski.get("t", "")), int(eski.get("begeni") or 0)):
            adaylar[cift] = y
    out = [(a, b, len(kisiler[(a, b)]), y) for (a, b), y in adaylar.items()]
    out.sort(key=lambda x: (_zaman_anahtar(x[3].get("t", "")), int(x[3].get("begeni") or 0)), reverse=True)
    return out


def cok_istek_sirala(yorumlar: list[dict], seri: str, engelli: set[str] | None = None) -> list[tuple[tuple, int, dict]]:
    """3-4 karakterin hep birlikte dövüşmesini isteyen yorumlar: [(karakterler yazıldığı sırayla, kaç kişi istedi,
    isteyen yorum)], en yeni yorum önce. 4'ten fazla ad yazılmışsa ilk 4'ü alınır."""
    engelli = engelli or set()
    adlar = _ad_listesi(seri)
    adaylar: dict[frozenset, dict] = {}
    sira_: dict[frozenset, tuple] = {}
    kisiler: dict[frozenset, set] = {}
    for y in yorumlar:
        bul = yorum_isimleri(str(y.get("metin", "")), seri, adlar)[:4]
        if len(bul) < 3:
            continue
        an = frozenset(bul)
        kim = kisi_anahtar(y.get("kim", ""))
        kisiler.setdefault(an, set()).add(kim or str(y.get("id") or id(y)))
        if kim and kim in engelli:
            continue
        sira = (_zaman_anahtar(y.get("t", "")), int(y.get("begeni") or 0))
        eski = adaylar.get(an)
        if eski is None or sira > (_zaman_anahtar(eski.get("t", "")), int(eski.get("begeni") or 0)):
            adaylar[an], sira_[an] = y, tuple(bul)
    out = [(sira_[an], len(kisiler[an]), y) for an, y in adaylar.items()]
    out.sort(key=lambda x: (_zaman_anahtar(x[2].get("t", "")), int(x[2].get("begeni") or 0)), reverse=True)
    return out


# isim + Türkçe ek (yorumlarda "okla kılıç", "katanayla çekiç" diye yazılıyor); kısa adlarda sadece birkaç ek
_TR_EKLER = {"la", "le", "yla", "yle", "a", "e", "ya", "ye", "i", "u", "yi", "yu", "in", "un", "nin", "nun", "yin",
             "yun", "da", "de", "ta", "te", "dan", "den", "tan", "ten", "nda", "nde", "lar", "ler", "si", "su"}
_KISA_EKLER = {"la", "le", "lar", "ler", "un", "a"}
# yorumcuların kullandığı başka adlar (yay için "ok" yazıyorlar)
_TAKMA_AD = {"bow": ("ok", "okcu", "okçu", "ok yay"), "crossbow": ("arbalet",),
             # yorumlarda Türkçe yazılan süper kahraman adları (ekranda İngilizce kalır, istek yine tanınsın)
             "spiderman": ("örümcek adam", "örümcekadam", "spayderman", "spiderman"), "ironman": ("demir adam",),
             "captainamerica": ("kaptan amerika", "captain amerika"), "blackwidow": ("kara dul",),
             "blackpanther": ("kara panter",), "antman": ("karınca adam",), "ghostrider": ("hayalet sürücü",),
             "drstrange": ("doktor strange", "dr strange"), "wonderwoman": ("harika kadın",),
             "superman": ("süpermen", "supermen"), "batman": ("betmen", "yarasa adam"),
             "thunderhammer": ("thor",), "darthvader": ("dart vader",), "kingkong": ("kral kong",),
             "scarletwitch": ("kızıl cadı",), "taxi": ("taksi", "taxi"), "tea": ("çay", "çaycı abi"),
             "simit": ("simit",), "baker": ("ekmekçi",), "nurse": ("hemşire hanım",),
             "snowball": ("kar topu", "kartopu"), "ice": ("buz",), "doner": ("dönerci", "döner ustası"), "icecream": ("dondurmacı", "maraş dondurmacısı"), "balloon": ("baloncu",), "greengrocer": ("manav", "manavcı"), "slime": ("balçık", "balcik", "sümük"), "swapper": ("yer değiştiren", "takasçı"), "tailor": ("terzi",), "tether": ("zincirli", "bağlayıcı"), "photographer": ("fotoğrafçı", "fotografci"), "ringmaster": ("sirk müdürü", "sirkçi", "sirk"), "pinball": ("langırt", "langirt", "tampon"), "shepherd": ("çoban", "coban"), "eaglewarrior": ("kartal savaşçı", "kartal"), "bubble": ("köpük", "kopuk", "baloncuk"), "watchman": ("bekçi", "bekci", "mahalle bekçisi"), "ivy": ("sarmaşık", "sarmasik"), "sporewitch": ("mantar cadısı", "mantar cadisi", "mantarcı"), "glass": ("cam", "cam top"), "florist": ("çiçekçi", "cicekci"), "mole": ("köstebek", "kostebek"), "carpenter": ("marangoz",), "mechaguard": ("robot muhafız", "robot muhafiz", "robot"), "echo": ("yankı", "yanki"), "pilotguy": ("pilot",), "raincloud": ("yağmur bulutu", "bulut"), "wardrummer": ("savaş davulcusu", "davulcu"), "bowler": ("bowlingci", "bovlingci"), "hotpotato": ("sıcak patates", "sicak patates", "patates"), "stonebreaker": ("taş kıran", "tas kiran", "taşkıran"), "librarian": ("kütüphaneci", "kutuphaneci"), "lasergrid": ("lazer çit", "lazer cit", "lazer"), "dentist": ("dişçi", "disci", "diş doktoru"), "discoball": ("disko topu", "disko"), "puffball": ("şişen top", "sisen top", "balon top"), "shellball": ("kabuk top", "kaplumbağa top", "kaplumbaga top"), "guitarist": ("gitarist", "gitarcı", "gitarci", "rockçı"), "acrobat": ("akrobat", "cambaz"), "darkball": ("karanlık top", "karanlik top", "gölge top"), "referee": ("hakem",), "chestnut": ("kestaneci", "kestane"), "garbageman": ("çöpçü", "copcu", "temizlik işçisi"), "frog": ("kurbağa", "kurbaga", "kurbağa top"), "spintop": ("topaç", "topac", "fırıldak"), "yoyo": ("yoyo", "yo-yo", "yoyo top"), "candlekeeper": ("mum ustası", "mum ustasi", "mumcu"), "porter": ("hamal",), "gum": ("sakız", "sakiz", "sakız top", "ciklet"), "ballerina": ("balerin", "bale"), "weaverqueen": ("ağ kraliçesi", "ag kralicesi", "örümcek kraliçe"), "rink": ("buz pisti", "patenci top", "buz pateni"), "lifeguard": ("cankurtaran",), "pingpong": ("masa tenisçisi", "masa tenisci", "pinponcu"), "hedgehog": ("kirpi", "kirpi topu"), "invertmage": ("ters büyücü", "ters buyucu", "tersine büyücü"), "laundry": ("çamaşırcı", "camasirci", "çamaşır"), "minigolf": ("mini golf", "minigolf", "golf topu"), "cartographer": ("haritacı", "haritaci", "kartograf"), "scales": ("terazi", "terazi topu"), "detective": ("dedektif", "hafiye"), "chameleon": ("bukalemun",), "spring": ("yay", "yay topu", "zıp zıp"), "goalkeeper": ("kaleci", "kaleci eldiveni"), "accountant": ("muhasebeci", "vergi memuru"), "broom": ("süpürge", "supurge", "süpürge topu"), "bannerknight": ("sancaktar", "bayraktar"), "weightlifter": ("halterci", "halter"), "windup": ("kurmalı top", "kurmali top", "kurmalı oyuncak"), "speedthief": ("hız hırsızı", "hiz hirsizi"), "fencer": ("eskrimci", "kılıç ustası"), "popcorn": ("patlamış mısır", "patlamis misir", "mısır topu"), "tightrope": ("ip cambazı", "ip cambazi", "cambaz"), "trafficcop": ("trafik polisi", "trafikçi", "trafikci"), "matryoshka": ("matruşka", "matruska", "iç içe bebek"), "bouldertitan": ("kaya devi", "kaya titanı", "kaya titani"), "hypnotist": ("hipnozcu", "hipnotizmacı", "hipnotizmaci"), "kaleidoscope": ("kaleydoskop", "kaleydoskop topu"), "hourglass": ("kum saati bekçisi", "kum saati bekcisi", "kum saatçi"), "pharmacist": ("eczacı", "eczaci"), "moonball": ("ay topu", "dolunay topu"), "rootdruid": ("kök druidi", "kok druidi", "druid"), "judge": ("hakim", "yargıç", "yargic"), "giftbox": ("sürpriz kutusu", "surpriz kutusu", "hediye kutusu"), "beacon": ("fener muhafızı", "fener muhafizi", "deniz feneri"), "surfer": ("sörfçü", "sorfcu", "dalga sörfçüsü"), "cueball": ("bilardo topu", "isteka topu"), "balloonjester": ("balon soytarısı", "balon soytarisi", "baloncu soytarı"), "glassblower": ("camcı", "camci", "cam üfleyici"), "puzzle": ("yapboz", "puzzle topu"), "chessknight": ("at şövalyesi", "at sovalyesi", "satranç atı"), "postman": ("postacı", "postaci", "kargocu"), "snowglobe": ("kar küresi", "kar kuresi"), "magnetlord": ("mıknatıs lordu", "miknatis lordu", "mıknatısçı"), "clockmaker": ("saatçi", "saatci", "saat ustası"), "musicbox": ("müzik kutusu", "muzik kutusu", "çalgı kutusu"), "sandking": ("kum sultanı", "kum sultani", "çöl kralı"), "potter": ("çömlekçi", "comlekci", "çömlek"), "campfire": ("kamp ateşi", "kamp atesi", "ocak top"), "portalmage": ("kapı büyücüsü", "kapi buyucusu", "portal"), "archaeologist": ("arkeolog", "kazıcı", "hazine avcısı"), "shadowball": ("gölge top", "golge top", "gölge"), "starweaver": ("yıldız dokuyucu", "yildiz dokuyucu", "takımyıldız"), "mime": ("pandomimci", "pandomim", "mim"), "yarn": ("yün yumağı", "yun yumagi", "yumak"), "earthwarden": ("toprak muhafızı", "toprak muhafizi", "taş muhafız"), "barista": ("barista", "kahveci"), "sponge": ("sünger", "sunger", "sünger top"), "bladedancer": ("kılıç dansçısı", "kilic danscisi", "bıçak dansçısı"), "weatherman": ("hava durumu", "hava durumu sunucusu", "meteoroloji"), "sunflower": ("ayçiçeği", "aycicegi", "ayçiçek top"), "tidecaller": ("gelgit çağırıcı", "gelgit cagirici", "dalga ustası", "gelgit"), "fireworker": ("havai fişekçi", "havai fisekci", "fişekçi"), "piggy": ("kumbara", "kumbara top", "domuzcuk"), "trapmaster": ("tuzakçı", "tuzakci", "sarkaç", "sarkac"), "juggler": ("hokkabaz", "jonglör", "jonglor"), "origami": ("origami", "kâğıt turna", "kagit turna"), "runeseer": ("rün kâhini", "run kahini", "rün", "kahin"), "kiteflyer": ("uçurtmacı", "ucurtmaci", "uçurtma"), "lens": ("büyüteç", "buyutec", "büyüteç top", "mercek"), "jailer": ("zindancı", "zindanci", "gardiyan"), "dogwalker": ("köpek gezdirici", "kopek gezdirici", "köpekçi"), "paintball": ("boya topu", "boyaci top", "ressam top"), "soulbinder": ("ruh bağlayıcı", "ruh baglayici", "ruh zinciri"), "dominomaster": ("domino ustası", "domino ustasi", "domino"), "miner": ("madenci", "maden işçisi"), "windgiant": ("rüzgar devi", "ruzgar devi", "rüzgâr devi"), "rewind": ("geri sarma", "geri sarma topu", "geri sar"), "gravitymaster": ("yerçekimi ustası", "yercekimi ustasi", "yerçekimi"), "yogi": ("yoga hocası", "yoga hocasi", "yogacı", "yoga"), "bellringer": ("çan ustası", "can ustasi", "çancı", "canci"), "puppeteer": ("kuklacı", "kuklaci", "kukla ustası"),
             "vulkar": ("vulkar", "vulkan"), "chainwarden": ("zincir bekçisi", "zincir"),
             "starfall": ("yıldız yağdıran", "starfall"), "sandstorm": ("kum fırtınası", "sandstorm"),
             "ghost": ("hayalet", "ghost"), "splitter": ("bölünen",), "ricochet": ("seken top", "seken"),
             "anchor": ("çapa",), "hook": ("kanca",), "magma": ("magma", "lav")}


def _ad_listesi(seri: str) -> list[tuple[str, str]]:
    """[(normalize ad, id)] uzundan kısaya: yorumda geçen karakter adlarını bulmak için."""
    kd = kadro(seri)
    adlar = []
    for kid, k in kd.items():
        from .arena_ciz import TR_CEVIRI
        tr = TR_CEVIRI.get(k["ad"], k["ad"])
        takma = _TAKMA_AD.get(kid, ())
        for ad in {k["ad"], kid, k["ad"].replace("-", " "), k["ad"].replace(" ", ""), tr, tr.replace(" ", ""), *takma}:
            n = _norm(ad)
            if len(n) >= 3 or (len(n) == 2 and (ad == tr or ad in takma)):     # "ok" gibi kısa Türkçe adlar da
                adlar.append((n, kid))
    adlar.sort(key=lambda x: -len(x[0]))
    return adlar


def yorum_isimleri(metin: str, seri: str, adlar: list[tuple[str, str]] | None = None) -> list[str]:
    """Bir yorumda adı geçen karakterler, yorumda YAZILDIĞI SIRAYLA ("1. fire 2. mirror 3. black hole 4. dice")."""
    adlar = adlar if adlar is not None else _ad_listesi(seri)
    m = " " + _norm(metin) + " "
    bulunan: list[tuple[int, str]] = []
    for n, kid in adlar:
        if any(kid == b for _x, b in bulunan):
            continue
        if f" {n} " in m:
            bulunan.append((m.find(f" {n} "), kid))
            m = m.replace(f" {n} ", " " + "_" * len(n) + " ", 1)       # yer tutucu: sonraki adların sırası kaymasın
        elif " " not in n:
            # Türkçe ekli hâli: "okla kılıç", "katanayla çekiç", "baltanın"
            ekler = _KISA_EKLER if len(n) <= 2 else _TR_EKLER
            for kel in m.split():
                if kel.startswith(n) and kel[len(n):] in ekler:
                    bulunan.append((m.find(f" {kel} "), kid))
                    m = m.replace(f" {kel} ", " " + "_" * len(kel) + " ", 1)
                    break
    # yazım hatası: "miror", "blakhole", "karadelk", "katna" (bulunamayan uzun kelimelere en yakın tek kelimelik ad)
    tek = {}
    for n, kid in adlar:
        if " " not in n and len(n) >= 5:
            tek.setdefault(n, kid)
    if tek:
        import difflib
        alinan = {b for _x, b in bulunan}
        for kel in m.split():
            if len(kel) < 5 or kel.startswith("_") or kel in _YAKIN_DEGIL:
                continue
            yakin = difflib.get_close_matches(kel, list(tek), n=1, cutoff=0.84)
            if yakin and tek[yakin[0]] not in alinan:
                alinan.add(tek[yakin[0]])
                bulunan.append((m.find(f" {kel} "), tek[yakin[0]]))
                m = m.replace(f" {kel} ", " " + "_" * len(kel) + " ", 1)
    return [kid for _x, kid in sorted(bulunan)]


# yazım hatası eşleşmesinde karakter adına benzeyen ama karakter olmayan sık kelimeler
_YAKIN_DEGIL = {"fight", "fighter", "fights", "fighting", "battle", "nasil", "neden", "video", "videos", "videoyu",
                "kazanir", "kazandi", "please", "lutfen", "sonra", "sonraki", "should", "would", "could", "about",
                "there", "where", "their", "great", "games", "power", "super", "harika", "guzel", "olsun", "yapin",
                "water", "karakter", "karakterler", "karakteri"}


def istek_bul(yorumlar: list[str], seri: str) -> list[tuple[str, str, int]]:
    """Yorumlarda geçen "X vs Y" / "X ile Y" isteklerini bul: [(id_a, id_b, kaç kişi istedi)] çoktan aza.
    3-4 karakter yazılan yorumlar burada sayılmaz: onlar hep birlikte kapışma isteği (cok_istek_sirala)."""
    adlar = _ad_listesi(seri)
    sayac: dict[tuple[str, str], int] = {}
    for y in yorumlar:
        bulunan = yorum_isimleri(y, seri, adlar)
        if len(bulunan) == 2:
            cift = tuple(sorted(bulunan[:2]))
            sayac[cift] = sayac.get(cift, 0) + 1
    return sorted(((a, b, n) for (a, b), n in sayac.items()), key=lambda x: -x[2])
