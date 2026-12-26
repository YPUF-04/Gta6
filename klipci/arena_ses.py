"""ARENA sesleri: her yeteneğe uygun ses efektleri (yıldırım gürlemesi, ağ fırlatma, tren düdüğü, yumruk, çelik
çınlaması, kuzgun...) + arkada kendi ürettiğimiz (telifsiz) heyecanlı dövüş müziği.

Hepsi numpy ile sentezlenir: dışarıdan ses dosyası yok, telif riski yok.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

SR = 48000


# ================================================================ temel araçlar

def _kayan_ort(x, k: int):
    from .hikaye import kayan_ort       # uzun pencerede np.convolve'dan yüzlerce kat hızlı, sonuç aynı
    return kayan_ort(x, k)


def _t(sure: float) -> np.ndarray:
    return np.arange(int(sure * SR)) / SR


def _gurultu(sure: float, tohum: int = 0) -> np.ndarray:
    return np.random.default_rng(tohum).normal(0, 1, int(sure * SR)).astype(np.float32)


def _suz(x: np.ndarray, alt: float = 0.0, ust: float = 20000.0) -> np.ndarray:
    """FFT ile bant geçiren süzgeç (alt-üst Hz arası kalır)."""
    if len(x) == 0:
        return x
    f = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    m = ((fr >= alt) & (fr <= ust)).astype(np.float32)
    return np.fft.irfft(f * m, len(x)).astype(np.float32)


def _zarf(n: int, atak: float = 0.002, bozulma: float = 8.0) -> np.ndarray:
    t = np.arange(n) / SR
    return (np.minimum(1.0, t / max(atak, 1e-4)) * np.exp(-t * bozulma)).astype(np.float32)


def _norm(x: np.ndarray, tepe: float = 0.9) -> np.ndarray:
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return (x / m * tepe).astype(np.float32) if m > 0 else x.astype(np.float32)


def _chirp(f0: float, f1: float, sure: float) -> np.ndarray:
    t = _t(sure)
    f = f0 + (f1 - f0) * t / sure
    return np.sin(2 * np.pi * np.cumsum(f) / SR).astype(np.float32)


# ================================================================ ses efektleri
@lru_cache(maxsize=None)
def sfx(ad: str) -> np.ndarray:
    if ad == "yumruk":       # tok yumruk: alt gümleme + gövde + "şak" + kısa tık
        t = _t(0.3)
        alt = np.sin(2 * np.pi * np.cumsum(48 + 70 * np.exp(-t * 40)) / SR) * np.exp(-t * 14)
        g = np.sin(2 * np.pi * (110 - 50 * t / 0.3) * t) * np.exp(-t * 22) * 0.7
        c = _suz(_gurultu(0.3, 1), 900, 5000) * np.exp(-t * 55) * 0.55
        tik = _suz(_gurultu(0.3, 31), 4000, 12000) * np.exp(-t * 400) * 0.5
        return _norm(np.tanh((alt + g + c + tik) * 1.6), 0.85)
    if ad == "kalabalik":    # seyirci coşkusu (nakavtta): birçok sesin karışımı gibi dalgalanan gürültü
        t = _t(2.6)
        x = np.zeros(len(t), np.float32)
        for k, (a, u) in enumerate(((300, 900), (700, 1800), (1500, 3500))):
            lfo = 1 + 0.35 * np.sin(2 * np.pi * (3.1 + k * 1.7) * t + k)
            x += _suz(_gurultu(2.6, 40 + k), a, u) * lfo
        x *= np.minimum(1, t / 0.25) * np.exp(-np.maximum(0, t - 1.2) * 1.8)
        return _norm(x, 0.5)
    if ad == "on_whoosh":    # büyük darbeden hemen önce yükselen hava sesi
        t = _t(0.3)
        x = _suz(_gurultu(0.3, 41), 300, 4000) * (t / 0.3) ** 2.5
        return _norm(x, 0.45)
    if ad == "dusus":        # nakavtta derin "boom" düşüşü
        t = _t(1.4)
        x = np.sin(2 * np.pi * np.cumsum(80 * np.exp(-t * 2.2) + 28) / SR) * np.exp(-t * 2.2)
        return _norm(np.tanh(x * 1.5), 0.9)
    if ad == "smash":        # dev darbe
        t = _t(0.7)
        g = np.sin(2 * np.pi * (60 - 25 * t / 0.7) * t) * np.exp(-t * 6)
        n = _suz(_gurultu(0.7, 2), 40, 900) * np.exp(-t * 7)
        return _norm(np.tanh((g * 1.2 + n * 0.7) * 2), 0.95)
    if ad == "kilic":        # kılıç darbesi: kısa savurma "şuuu" + tok çarpma + metal "çınggg" (zil gibi uzamaz)
        t = _t(0.55)
        on = 0.07                                       # önce savurma sesi, sonra çarpma
        sav = _suz(_gurultu(0.55, 3), 700, 6000) * np.clip(t / on, 0, 1) ** 2 * (t < on)
        tc = np.maximum(0.0, t - on)
        aktif = (t >= on).astype(np.float32)
        # metal çubuk titreşimi: uyumsuz kısmi sesler (1 : 2.76 : 5.40 : 8.93) -> gerçek çelik tınısı
        cin = sum(np.sin(2 * np.pi * 620 * k * tc) * np.exp(-tc * d) * a
                  for k, d, a in ((1.0, 9, 1.0), (2.76, 13, 0.7), (5.40, 19, 0.45), (8.93, 26, 0.3)))
        tok = np.sin(2 * np.pi * (140 - 60 * np.minimum(tc, 0.1) / 0.1) * tc) * np.exp(-tc * 30) * 1.2
        sak = _suz(_gurultu(0.55, 33), 2500, 11000) * np.exp(-tc * 120) * 0.9
        x = sav * 0.5 + (cin * 0.55 + tok + sak) * aktif
        return _norm(np.tanh(x * 1.3), 0.75)
    if ad == "yay":          # yay "tıngg": gerilen kirişin bırakılışı (Karplus-Strong) + havada vınlama
        sure = 0.5
        n = int(sure * SR)
        per = int(SR / 98)
        rng = np.random.default_rng(34)
        tampon = rng.uniform(-1, 1, per)
        out = np.zeros(n, np.float32)
        for j in range(n):
            k = j % per
            out[j] = tampon[k]
            tampon[k] = 0.5 * (tampon[k] + tampon[(k + 1) % per]) * 0.996
        t = _t(sure)
        vin = _suz(_gurultu(sure, 35), 1500, 7000) * np.exp(-((t - 0.09) / 0.05) ** 2) * 0.5
        return _norm(np.tanh((out * np.exp(-t * 6) + vin) * 1.4), 0.6)
    if ad == "ok_saplan":    # ok saplanması: tahta "tak" + titreşen sap
        t = _t(0.35)
        tak = _suz(_gurultu(0.35, 36), 600, 4000) * np.exp(-t * 90)
        gov = np.sin(2 * np.pi * (180 - 60 * t / 0.35) * t) * np.exp(-t * 28)
        tit = np.sin(2 * np.pi * 95 * t) * np.exp(-t * 14) * (1 + 0.5 * np.sin(2 * np.pi * 38 * t)) * 0.4
        return _norm(np.tanh((tak * 1.2 + gov + tit) * 1.5), 0.7)
    if ad == "sek":          # top duvardan sekiyor: yumuşak, tatlı "bonk"
        t = _t(0.18)
        f = 210 * np.exp(-t * 6) + 120
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 30)
        x += _suz(_gurultu(0.18, 37), 1500, 6000) * np.exp(-t * 300) * 0.3
        return _norm(x, 0.5)
    if ad == "fanfar":       # kazanan ekranı: kısa, parlak zafer melodisi (do-mi-sol-DO + akor)
        sure = 1.6
        t = _t(sure)
        x = np.zeros(len(t), np.float32)
        notalar = ((72, 0.0, 0.14), (76, 0.12, 0.14), (79, 0.24, 0.14), (84, 0.36, 1.2))
        for m, bas, uz in notalar:
            f = _nota(m)
            tt = np.maximum(0.0, t - bas)
            zr = (t >= bas) * np.minimum(1, tt / 0.01) * np.exp(-np.maximum(0, tt - uz * 0.5) * (6 if uz < 0.5 else 2.2))
            ton = sum(np.sin(2 * np.pi * f * h * tt) / h for h in (1, 2, 3, 4, 5)) * (1 + 0.004 * np.sin(2 * np.pi * 6 * tt))
            x += ton * zr
        akor_t = np.maximum(0.0, t - 0.36)
        akor = sum(np.sin(2 * np.pi * _nota(m) * akor_t) for m in (60, 64, 67)) * (t >= 0.36) * np.exp(-akor_t * 2.2) * 0.35
        parilti = sum(np.sin(2 * np.pi * _nota(m) * akor_t) for m in (96, 100, 103)) * (t >= 0.36) * np.exp(-akor_t * 5) * 0.08
        return _norm(np.tanh((x + akor + parilti) * 0.8), 0.55)
    if ad == "silah":        # silah atışı
        t = _t(0.35)
        x = _suz(_gurultu(0.35, 4), 400, 7000) * np.exp(-t * 30) + np.sin(2 * np.pi * 70 * t) * np.exp(-t * 25)
        return _norm(np.tanh(x * 3), 0.75)
    if ad == "patlama":
        t = _t(1.3)
        n = _suz(_gurultu(1.3, 5), 30, 1500) * np.exp(-t * 3.2)
        g = np.sin(2 * np.pi * (55 - 20 * t / 1.3) * t) * np.exp(-t * 4)
        return _norm(np.tanh((n + g) * 2.2), 0.95)
    if ad == "yildirim":     # çatlama + gürleme
        t = _t(2.2)
        catla = _suz(_gurultu(2.2, 6), 1500, 12000) * np.exp(-t * 25)
        gurle = _suz(_gurultu(2.2, 7), 20, 220) * np.exp(-t * 1.6) * (1 + 0.6 * np.sin(2 * np.pi * 3 * t))
        return _norm(np.tanh(catla * 1.6 + gurle * 2.5), 0.95)
    if ad == "ag":           # "thwip" ağ fırlatma
        t = _t(0.22)
        x = _chirp(2600, 900, 0.22) * 0.4 + _suz(_gurultu(0.22, 8), 2000, 8000) * 0.6
        return _norm(x * _zarf(len(t), 0.004, 14), 0.55)
    if ad == "ag_takil":     # yapışkan ağa takılma
        t = _t(0.3)
        x = _suz(_gurultu(0.3, 9), 300, 1500) * np.exp(-t * 10) * (1 + np.sin(2 * np.pi * 30 * t))
        return _norm(x, 0.5)
    if ad == "dokunac":      # ıslak kamçı (Venom)
        t = _t(0.35)
        x = _chirp(400, 90, 0.35) * 0.6 + _suz(_gurultu(0.35, 10), 200, 2500) * 0.6
        return _norm(np.tanh(x * _zarf(len(t), 0.01, 7) * 2), 0.7)
    if ad == "hiss":         # Venom tıslaması / dil
        t = _t(0.4)
        return _norm(_suz(_gurultu(0.4, 11), 2500, 9000) * _zarf(len(t), 0.05, 5), 0.35)
    if ad == "sustur":       # "şşşşşt!": yumuşak başlayıp kesilen tiz hışırtı
        t = _t(0.85)
        x = _suz(_gurultu(0.85, 17), 2200, 7000) * np.minimum(1, t / 0.12) * np.minimum(1, (0.85 - t) / 0.1)
        return _norm(x, 0.5)
    if ad == "tiktak":       # bomba saati: kuru, tiz "tık"
        t = _t(0.08)
        x = np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 90) + _suz(_gurultu(0.08, 33), 3000, 9000) * np.exp(-t * 200) * 0.5
        return _norm(x, 0.45)
    if ad == "davul":        # savaş davulu: derin "DÜM" + deri titreşimi
        t = _t(0.7)
        dum = np.sin(2 * np.pi * np.cumsum(70 + 60 * np.exp(-t * 18)) / SR) * np.exp(-t * 6)
        deri = _suz(_gurultu(0.7, 41), 150, 900) * np.exp(-t * 25) * 0.4
        return _norm(np.tanh((dum + deri) * 1.5), 0.85)
    if ad == "bulut":        # bulut çağırma: uzaktan gök gürültüsü + başlayan sağanak hışırtısı
        t = _t(1.5)
        gok = _suz(_gurultu(1.5, 51), 25, 160) * np.exp(-t * 2.5) * 1.2
        yag = _suz(_gurultu(1.5, 52), 1500, 7000) * np.minimum(1, t / 0.4) * np.minimum(1, (1.5 - t) / 0.3) * 0.35
        return _norm(gok + yag, 0.6)
    if ad == "ucak":         # alçak geçen pervaneli uçak: yaklaşıp uzaklaşan motor uğultusu (doppler)
        t = _t(1.6)
        f = 95 * (1.15 - 0.3 * t / 1.6)
        mot = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.4 + _suz(_gurultu(1.6, 71), 80, 900)
        return _norm(mot * np.sin(np.pi * t / 1.6) ** 1.5, 0.6)
    if ad == "kazi":         # köstebek: yerin altında ilerleyen boğuk gürleme + toprak hışırtısı
        t = _t(0.9)
        gur = _suz(_gurultu(0.9, 61), 30, 200) * (0.6 + 0.4 * np.sin(2 * np.pi * 9 * t))
        his = _suz(_gurultu(0.9, 62), 600, 2500) * 0.25
        return _norm((gur + his) * np.sin(np.pi * t / 0.9) ** 0.7, 0.7)
    if ad == "kirilma":      # cam kırılması: keskin çatırtı + dökülen kırıkların tiz şıngırtısı
        t = _t(0.9)
        crack = _suz(_gurultu(0.9, 91), 2500, 12000) * np.exp(-t * 30)
        sing = np.zeros(len(t), np.float32)
        rng = np.random.default_rng(93)
        for _ in range(14):
            t0 = rng.uniform(0.02, 0.6)
            f = rng.uniform(3500, 8000)
            sing += np.sin(2 * np.pi * f * (t - t0)) * np.exp(-np.maximum(0, t - t0) * 45) * (t > t0) * rng.uniform(0.2, 0.5)
        return _norm(crack + sing, 0.75)
    if ad == "can_cal":      # dev pirinç çan: güçlü vuruş + uzun, uyumsuz tınlayan "DONNNG"
        t = _t(1.8)
        zarf = np.minimum(1, t / 0.004) * np.exp(-t * 1.6)
        x = sum(a_ * np.sin(2 * np.pi * f_ * t) for f_, a_ in ((180, 1.0), (180 * 2.38, 0.55), (180 * 3.97, 0.3), (180 * 5.4, 0.15)))
        vur = _suz(_gurultu(1.8, 91), 300, 3000) * np.exp(-t * 40) * 0.6
        return _norm(x * zarf * (1 + 0.2 * np.sin(2 * np.pi * 3 * t)) + vur, 0.75)
    if ad == "domino":       # tahta domino taşı devrilip yere vurur: kısa kuru "tak"
        t = _t(0.12)
        x = _suz(_gurultu(0.12, 101), 900, 4000) * np.exp(-t * 70) + np.sin(2 * np.pi * 700 * t) * np.exp(-t * 60) * 0.5
        return _norm(x, 0.45)
    if ad == "ruzgar":       # dev üfleme: yükselip alçalan uğuldayan rüzgâr
        t = _t(1.6)
        x = _suz(_gurultu(1.6, 99), 150, 1800) * (np.minimum(1, t / 0.2) * np.minimum(1, (1.6 - t) / 0.4)) * (0.8 + 0.2 * np.sin(2 * np.pi * 3 * t))
        return _norm(x, 0.6)
    if ad == "geri_sar":     # geri sarılan bant: hızla geri dönen cızırtılı, inip çıkan "vıııv" + saat tıkırtıları
        t = _t(0.9)
        f = 900 - 600 * (t / 0.9) + 120 * np.sin(2 * np.pi * 18 * t)
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.6 + _suz(_gurultu(0.9, 97), 1500, 6000) * 0.25
        tik = np.zeros_like(t)
        for k_ in np.arange(0.0, 0.9, 0.09):
            a0 = int(k_ * SR); tik[a0:a0 + 200] += np.exp(-np.arange(min(200, len(t) - a0)) / 30.0)
        return _norm((x + tik * 0.8) * np.minimum(1, t / 0.02) * np.minimum(1, (0.9 - t) / 0.1), 0.65)
    if ad == "karanlik":     # ışıklar söner: sigorta "klak" + inen elektrik vınlaması + alçak uğultu
        t = _t(1.4)
        klak = _suz(_gurultu(1.4, 95), 800, 5000) * np.exp(-t * 90) * 0.8
        vin = np.sin(2 * np.pi * np.cumsum(120 * np.exp(-t * 2.5) + 40) / SR) * np.exp(-t * 2.0) * 0.6
        ugul = _suz(_gurultu(1.4, 96), 30, 160) * np.minimum(1, t / 0.3) * np.exp(-t * 1.2) * 0.5
        return _norm(klak + vin + ugul, 0.7)
    if ad == "boing":        # trambolin / yay: aşağıdan yukarı kayan titrek "boyoyoyng"
        t = _t(0.6)
        f = 180 + 520 * (t / 0.6) ** 0.6
        x = np.sin(2 * np.pi * np.cumsum(f * (1 + 0.08 * np.sin(2 * np.pi * 26 * t))) / SR)
        return _norm(x * np.minimum(1, t / 0.01) * np.exp(-t * 3.5), 0.6)
    if ad == "akor":         # distorsiyonlu elektro gitar power-akoru (E5): kırpılmış, kalın, uzayan
        t = _t(1.2)
        x = sum(np.sin(2 * np.pi * f_ * t * (1 + 0.003 * np.sin(2 * np.pi * 5 * t))) for f_ in (82.4, 123.5, 164.8, 247.0))
        x = np.tanh(x * 4.0) * np.minimum(1, t / 0.008) * np.exp(-t * 1.5)
        return _norm(x + _suz(_gurultu(1.2, 93), 1500, 6000) * np.exp(-t * 30) * 0.3, 0.7)
    if ad == "cansu":        # meditasyon: yumuşak tibet çanağı tınısı (uzun, dalgalanan)
        t = _t(1.6)
        zarf = np.minimum(1, t / 0.01) * np.exp(-t * 1.8)
        x = sum(a_ * np.sin(2 * np.pi * f_ * t) for f_, a_ in ((262, 1.0), (524 * 1.01, 0.45), (786 * 1.02, 0.2)))
        return _norm(x * zarf * (1 + 0.25 * np.sin(2 * np.pi * 4 * t)), 0.5)
    if ad == "duduk":        # bekçi düdüğü: titreşen tiz "prrrrt"
        t = _t(0.7)
        f = 2900 + 120 * np.sign(np.sin(2 * np.pi * 32 * t))
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.minimum(1, t / 0.02) * np.minimum(1, (0.7 - t) / 0.08)
        return _norm(x + _suz(_gurultu(0.7, 81), 2500, 6000) * 0.15, 0.6)
    if ad == "flas":         # fotoğraf makinesi: deklanşör "çık-çak" + flaşın yükselen şarj vınlaması
        t = _t(0.55)
        dek = _suz(_gurultu(0.55, 77), 2000, 9000) * (np.exp(-t * 300) + np.exp(-np.maximum(0, t - 0.06) * 260) * (t > 0.06))
        vin = np.sin(2 * np.pi * np.cumsum(2500 + 5000 * t / 0.55) / SR) * np.exp(-np.maximum(0, t - 0.1) * 6) * 0.15 * (t > 0.1)
        return _norm(dek + vin, 0.7)
    if ad == "whoosh":       # zıplama / hızlı hareket
        t = _t(0.6)
        x = _suz(_gurultu(0.6, 12), 150, 2500) * np.sin(np.pi * t / 0.6) ** 2
        return _norm(x, 0.6)
    if ad == "tren":         # düdük (iki ton) + çuf çuf
        t = _t(1.6)
        dudu = (np.sign(np.sin(2 * np.pi * 311 * t)) + np.sign(np.sin(2 * np.pi * 370 * t))) * 0.25
        dudu = _suz(dudu.astype(np.float32), 200, 2500) * np.minimum(1, t / 0.05) * (t < 0.8) * np.exp(-np.maximum(0, t - 0.6) * 10)
        cuf = _suz(_gurultu(1.6, 13), 200, 3000) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 7 * t))) * np.exp(-t * 1.2) * 0.4
        return _norm(dudu + cuf, 0.75)
    if ad == "ray":          # ray döşeme: metal tıkırtısı
        t = _t(0.25)
        x = sum(np.sin(2 * np.pi * f * t) for f in (1500, 2300)) * np.exp(-t * 25)
        return _norm(x, 0.35)
    if ad == "karga":        # kuzgun gaklaması (FM)
        t = _t(0.32)
        mod = np.sin(2 * np.pi * 180 * t) * 600
        x = np.sin(2 * np.pi * (750 - 300 * t / 0.32) * t + mod / 180) * _zarf(len(t), 0.01, 6)
        return _norm(np.tanh(x * 2) + _suz(_gurultu(0.32, 14), 1500, 4000) * 0.2 * _zarf(len(t), 0.01, 6), 0.45)
    if ad == "isinlan":      # ışınlanma: yükselen parıltı
        t = _t(0.45)
        x = _chirp(300, 2400, 0.45) * _zarf(len(t), 0.02, 4) + np.sin(2 * np.pi * 3000 * t) * 0.2 * np.exp(-t * 8)
        return _norm(x, 0.45)
    if ad == "lazer":
        t = _t(0.3)
        return _norm(_chirp(2200, 250, 0.3) * _zarf(len(t), 0.002, 9), 0.5)
    if ad == "guc":          # POWER UP: yükselen süper
        t = _t(1.3)
        x = (_chirp(150, 900, 1.3) + 0.5 * _chirp(300, 1800, 1.3)) * np.minimum(1, t * 3) * np.exp(-np.maximum(0, t - 1.0) * 8)
        x *= 1 + 0.4 * np.sin(2 * np.pi * 14 * t)
        return _norm(x, 0.5)
    if ad == "zaman":        # zaman durdu: derin "vuuum" + saat tik
        t = _t(1.5)
        x = np.sin(2 * np.pi * (180 - 130 * t / 1.5) * t) * np.exp(-t * 1.5)
        x += sum(np.sin(2 * np.pi * 2400 * t) * np.exp(-(t - k * 0.3) ** 2 * 4000) for k in range(5)) * 0.3
        return _norm(x, 0.7)
    if ad == "araba":        # motor kükremesi + lastik
        t = _t(2.0)
        f = 70 + 60 * np.minimum(1, t / 0.6)
        motor = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)).astype(np.float32)
        motor = _suz(motor, 40, 1200) * 0.5 * np.minimum(1, t * 4) * np.exp(-np.maximum(0, t - 1.6) * 6)
        lastik = _suz(_gurultu(2.0, 15), 2000, 6000) * 0.25 * np.clip((t - 0.5) * 3, 0, 1) * np.exp(-np.maximum(0, t - 1.6) * 6)
        return _norm(motor + lastik, 0.75)
    if ad == "ko":           # nakavt: dev darbe + yankı
        b = sfx("smash")
        kuyruk = _suz(_gurultu(2.0, 16), 40, 3000) * np.exp(-_t(2.0) * 2.5) * 0.12
        x = np.zeros(len(kuyruk), np.float32)
        x[:len(b)] += b
        return _norm(x + kuyruk, 0.95)
    if ad == "fisek":        # havai fişek: tiz ıslıkla yükselir, "güm" patlar, ardından çıtır çıtır kıvılcım
        t = _t(1.1)
        f0 = 1800 + 900 * np.clip(t / 0.35, 0, 1)
        isik = np.sin(2 * np.pi * np.cumsum(f0) / SR) * (t < 0.35) * 0.15
        gum = np.random.default_rng(5).standard_normal(len(t)) * np.exp(-np.clip(t - 0.35, 0, None) * 9) * (t >= 0.35) * 0.5
        citir = np.random.default_rng(6).standard_normal(len(t)) * (np.random.default_rng(7).random(len(t)) > 0.985) * (t > 0.45) * 0.6
        return isik + gum + citir
    if ad == "para":         # para toplama: iki kısa, parlak metal "çiling"
        t = _t(0.35)
        x = np.zeros_like(t)
        for bas, f in ((0.0, 1975.5), (0.07, 2637.0)):
            tt = np.clip(t - bas, 0, None)
            x += (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 2.76 * tt)) * np.exp(-tt * 18) * (t >= bas)
        return x * 0.25
    if ad == "zil":          # dövüş başlangıç gongu
        t = _t(1.8)
        x = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d in ((220, 1.5), (331, 2), (447, 2.5), (662, 3)))
        return _norm(x, 0.6)
    if ad == "vs_gel":       # VS ekranında karakterin kayarak gelişi: hızlı hava sesi
        t = _t(0.42)
        x = _suz(_gurultu(0.42, 61), 500, 6000) * np.sin(np.pi * np.clip(t / 0.42, 0, 1)) ** 1.5
        x += _chirp(300, 900, 0.42) * 0.15 * np.sin(np.pi * np.clip(t / 0.42, 0, 1))
        return _norm(x, 0.5)
    if ad == "vs_carp":      # VS amblemi çarpar: derin gümleme + metal çınlama + kısa patlama
        t = _t(1.6)
        alt = np.sin(2 * np.pi * np.cumsum(30 + 90 * np.exp(-t * 14)) / SR) * np.exp(-t * 2.8)
        metal = sum(np.sin(2 * np.pi * 523 * k * t) * np.exp(-t * (3 + k)) / k for k in (1, 2.41, 3.98, 5.7)) * 0.35
        pat = _suz(_gurultu(1.6, 62), 200, 9000) * np.exp(-t * 9) * 0.6
        return _norm(np.tanh((alt * 1.2 + metal + pat) * 1.3), 0.95)
    if ad == "atis_hafif":   # top / enerji atışı
        t = _t(0.18)
        return _norm(_chirp(900, 300, 0.18) * _zarf(len(t), 0.002, 18), 0.35)
    return np.zeros(1, np.float32)


def _varyant(x: np.ndarray, k: int) -> np.ndarray:
    """Aynı efekt her seferinde birebir aynı duyulmasın: küçük perde/hız farkı (± ~1.5 yarım ton)."""
    if k % 4 == 0 or len(x) < 16:
        return x
    oran = 2 ** ((-1.5, 0.8, 1.6, -0.7)[k % 4] / 12)
    yeni = np.arange(0, len(x) - 1, oran)
    return np.interp(yeni, np.arange(len(x)), x).astype(np.float32)


@lru_cache(maxsize=4)
def _yanki_ir(uzun: float = 0.7) -> np.ndarray:
    """Kısa salon yankısı (kapalı arena hissi): sönen gürültü, tizleri kısılmış."""
    t = _t(uzun)
    ir = _suz(_gurultu(uzun, 77), 80, 5000) * np.exp(-t * 6.5)
    ir[: int(0.012 * SR)] = 0.0             # ilk yansıma ~12 ms sonra
    return (ir / (np.sqrt(np.sum(ir ** 2)) + 1e-9)).astype(np.float32)


def _yanki(x: np.ndarray, oran: float = 0.22) -> np.ndarray:
    if len(x) == 0 or not np.any(x):
        return x
    ir = _yanki_ir()
    n = len(x) + len(ir) - 1
    L = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, L) * np.fft.rfft(ir, L), L)[: len(x)]
    return (x + y.astype(np.float32) * oran).astype(np.float32)


def _sinirla(x: np.ndarray, esik: float = 0.7) -> np.ndarray:
    """Yumuşak sıkıştırıcı + sınırlayıcı: patlamalar kulak tırmalamaz, sessiz yerler kaybolmaz."""
    k = int(0.01 * SR)
    zarf = np.sqrt(np.maximum(0.0, _kayan_ort(x.astype(np.float32) ** 2, k))).astype(np.float32) + 1e-9
    kazanc = np.where(zarf > esik, (esik + (zarf - esik) * 0.35) / zarf, 1.0)
    # kazanç ani değişmesin (pompalama olmasın)
    kk = int(0.03 * SR)
    kazanc = _kayan_ort(kazanc, kk)
    y = x * kazanc
    return (np.tanh(y * 1.05) * 0.95).astype(np.float32)


# olay türü → ses
_OLAY_SES = {"bicak": "kilic", "savus": "kilic", "temas": "yumruk", "isin": "lazer", "patlama": "patlama", "simsek": "yildirim",
             "alan_yildirim": None, "ko": "ko", "defter": "patlama", "tren": "tren", "ray": "ray", "evre": "guc",
             "ulti": "guc", "zaman": "zaman", "ag": "ag", "ag_takil": "ag_takil", "salin": "dokunac", "dil": "hiss",
             "sicra": "whoosh", "inis": "smash", "gok": "whoosh", "karga": "karga", "isinlan": "isinlan", "kanca": "whoosh", "ruh_bag": "karanlik", "pinpon": "tiktak", "smac": "smash", "kirpi": "hiss", "ters": "geri_sar", "carsaf": "whoosh", "carsaf_sik": "ruzgar", "golf_vur": "vs_carp", "delik": "fanfar", "harita": "isinlan", "terazi": "zil", "ipucu": "zil", "kelepce": "kilic", "bukalemun": "dokunac", "yay": "boing", "yay_kur": "tiktak", "kaleci": "whoosh", "kaleci_tut": "yumruk", "vergi": "para", "supur": "whoosh", "sancak": "fanfar", "halter_kaldir": "guc", "halter_carp": "smash", "kurma": "tiktak", "kurma_bosal": "whoosh", "kurma_carp": "boing", "hiz_cal": "lazer", "eskrim_durus": "kilic", "eskrim_parry": "kilic", "eskrim_hamle": "whoosh", "eskrim_vur": "kilic", "misir_sac": "whoosh", "misir_pat": "boing", "cambaz": "whoosh", "cambaz_takil": "dusus", "isik_kirmizi": "duduk", "isik_ceza": "duduk", "matrus_ac": "patlama", "kaya_it": "smash", "kaya_ez": "smash", "hipnoz": "karanlik", "hipnoz_uyan": "zil", "kaleydo": "isinlan", "kum_saati": "tiktak", "kum_geri": "geri_sar", "hap_kirmizi": "cansu", "hap_mavi": "guc", "hap_yesil": "bulut", "hap_uyku": "hiss", "ay_yeni": "karanlik", "ay_dolun": "guc", "kok": "kazi", "kok_sar": "ag_takil", "tokmak": "yumruk", "tokmak_ceza": "zil", "surpriz_birak": "boing", "surpriz_yay": "boing", "surpriz_konfeti": "fanfar", "surpriz_komur": "smash", "fener_kur": "smash", "fener_kamas": "flas", "sorf": "ruzgar", "sorf_kap": "whoosh", "sorf_carp": "smash", "isteka_nisan": "whoosh", "isteka_vur": "yumruk", "bilardo_carp": "smash", "balon_bag": "boing", "balon_uc": "whoosh", "fanus": "ruzgar", "fanus_hazir": "isinlan", "fanus_kir": "kirilma", "yapboz": "whoosh", "yapboz_tam": "smash", "l_atla": "whoosh", "sah": "zil", "damga": "yumruk", "paketle": "isinlan", "kure": "kirilma", "kardan_adam": "boing", "kutup": "lazer", "kutup_cek": "whoosh", "kutup_it": "ruzgar", "kutup_carp": "smash", "saat": "isinlan", "saat_dong": "zil", "dans_et": "akor", "hortum": "ruzgar", "ocak": "hiss", "portal": "isinlan", "portal_gec": "isinlan", "kazi_mumya": "hiss", "kazi_tnt": "hiss", "golge_vur": "hiss", "yildiz_cak": "isinlan", "takimyildiz": "lazer", "kutu": "isinlan", "kutu_cat": "boing", "dolan": "ag_takil", "sutun": "smash", "kafein": "guc", "sik": "whoosh", "sik_su": "bulut", "bicak_dans": "whoosh", "hava_yagmur": "bulut", "hava_gunes": "hiss", "hava_ruzgar": "ruzgar", "hava_kar": "ruzgar", "dik": "kazi", "gelgit": "ruzgar", "fisek": "fisek", "para_al": "para", "kumbara": "patlama", "sarkac": "whoosh", "sarkac_vur": "kilic", "lobut": "yumruk", "turna": "whoosh", "turna_kalkan": "kirilma", "rune": "isinlan", "rune_pat": "patlama", "ucurtma": "ruzgar", "kafes": "smash", "kafes_cat": "kilic",
             "kacis": "whoosh", "araba": "araba", "duvar": "smash", "hucum": "whoosh", "alan_genis": "zaman", "tut": "dokunac", "firlat": "whoosh",
             "yalvar": "zaman", "dua": "guc", "vs_gel": "vs_gel", "vs_carp": "vs_carp", "yunus": "whoosh", "girdap": "whoosh",
             "optik": "lazer", "dalga": "patlama", "dalga_sarj": "guc", "muhur": "isinlan", "klon_ol": "isinlan", "nefes": "whoosh", "dirilis": "guc", "donus": "isinlan", "son_oyun": "isinlan", "joker": "isinlan", "ors": "kilic", "mermi_kursun": None,
             "balta": "kilic", "yanma": None, "cekim": "whoosh", "flas": "flas", "duduk": "duduk", "kirilma": "kirilma", "kazi": "kazi", "ucak": "ucak", "bulut": "bulut", "davul": "davul", "tiktak": "tiktak", "sustur": "sustur", "disko": "lazer", "kukla": "whoosh", "pat": "patlama", "sisir": "whoosh", "meditasyon": "cansu", "can_cal": "can_cal", "kabuk": "whoosh", "akor": "akor", "trambolin": "boing", "trambolin_kur": "whoosh", "karanlik": "karanlik", "kart": "duduk", "geri_sar": "geri_sar", "yercekimi": "karanlik", "ufle": "ruzgar", "topac": "whoosh", "mum": "hiss", "yoyo": "whoosh", "dolap": "smash", "domino": "domino", "dizi": "whoosh", "sakiz": "boing", "piruet": "whoosh"}
_ATIS_SES = {"kursun": "silah", "ag": "ag", "batarang": "whoosh", "mjolnir": "whoosh", "roket": "silah", "ok": "yay",
             "enerji": "lazer", "mizrak_atis": "whoosh", "zincir": "kilic", "balta": "whoosh", "kanca": "whoosh", "civi": "silah", "testere": "whoosh"}
# mermi isabet sesi (yoksa yumruk)
_MERMI_SES = {"ok": "ok_saplan"}


# ================================================================ müzik (telifsiz, kendi sentezimiz)
def _nota(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


@lru_cache(maxsize=8)
def _davul(ad: str) -> np.ndarray:
    if ad == "kick":
        t = _t(0.35)
        return (np.sin(2 * np.pi * np.cumsum(45 + 110 * np.exp(-t * 30)) / SR) * np.exp(-t * 9)).astype(np.float32)
    if ad == "snare":
        t = _t(0.25)
        return (_suz(_gurultu(0.25, 21), 1200, 8000) * np.exp(-t * 18) * 0.7 +
                np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25) * 0.5).astype(np.float32)
    if ad == "hat":
        t = _t(0.06)
        return (_suz(_gurultu(0.06, 22), 7000, 16000) * np.exp(-t * 70) * 0.35).astype(np.float32)
    if ad == "tom":
        t = _t(0.35)
        return (np.sin(2 * np.pi * (140 - 50 * t) * t) * np.exp(-t * 9) * 0.7).astype(np.float32)
    if ad == "crash":
        t = _t(1.6)
        return (_suz(_gurultu(1.6, 23), 4000, 16000) * np.exp(-t * 2.5) * 0.35).astype(np.float32)
    return np.zeros(1, np.float32)


# Her video farklı bir şarkı: tempo, ton, akor yürüyüşü, davul ritmi, bas, enstrüman ve melodi tohuma göre seçilir.
_YURUYUS = [  # (kök yarım ton, minör mü) — dört ölçü
    [(0, 1), (8, 0), (3, 0), (10, 0)], [(0, 1), (5, 1), (10, 0), (3, 0)], [(0, 1), (10, 0), (8, 0), (10, 0)],
    [(0, 1), (7, 1), (8, 0), (5, 1)], [(0, 1), (3, 0), (10, 0), (5, 1)], [(0, 1), (8, 0), (5, 1), (7, 0)],
    [(0, 0), (7, 0), (9, 1), (5, 0)], [(0, 0), (5, 0), (7, 0), (5, 0)], [(9, 1), (5, 0), (0, 0), (7, 0)],
    [(0, 0), (9, 1), (5, 0), (7, 0)],
]
_RITIM = ("rock", "dans", "trap", "kirik", "dortlu")
_CALGI = ("pluck", "zil", "org", "lead", "testere")
_BAS = ("sekizlik", "ters", "oktav", "uzun")


def sarki_sec(tohum: int) -> dict:
    """Şarkının kimliği (tohuma göre): aynı tohum aynı şarkı, farklı tohum büyük ihtimalle bambaşka şarkı."""
    rnd = np.random.default_rng(tohum)
    ritim = _RITIM[int(rnd.integers(len(_RITIM)))]
    bpm = int(rnd.choice([84, 88, 92]) if ritim == "trap" else rnd.choice([118, 124, 128, 132, 138, 144, 150, 158]))
    yur = _YURUYUS[int(rnd.integers(len(_YURUYUS)))]
    olcek = [0, 2, 3, 5, 7, 8, 10] if yur[0][1] else [0, 2, 4, 5, 7, 9, 11]
    # 2 ölçülük melodi: ölçekte küçük adımlarla gezen, akılda kalan motif (8'lik ızgara; -1 = sus / uzat)
    motif, d = [], int(rnd.choice([0, 2, 4]))
    ritm = [1, 0, 1, 1, 0, 1, 1, 0] if rnd.random() < 0.5 else [1, 0, 0, 1, 0, 0, 1, 0]
    for k in range(16):
        if not ritm[k % 8] or (k % 8 == 7 and rnd.random() < 0.5):
            motif.append(-1)
            continue
        d = int(np.clip(d + rnd.choice([-2, -1, -1, 0, 1, 1, 2, 3]), 0, 9))
        motif.append(d)
    motif[-2], motif[-1] = (0 if yur[0][1] else 0), -1           # cümle kökte biter
    return {"bpm": bpm, "ton": int(rnd.integers(-5, 6)), "yur": yur, "olcek": olcek, "ritim": ritim,
            "calgi": _CALGI[int(rnd.integers(len(_CALGI)))], "bas": _BAS[int(rnd.integers(len(_BAS)))],
            "arp": [int(v) for v in rnd.permutation(4)] if rnd.random() < 0.5 else [0, 1, 2, 3],
            "motif": motif, "melodi_bas": int(rnd.choice([2, 4])), "kick_ton": float(rnd.uniform(42, 54)),
            "pompa": bool(ritim in ("dans", "trap") or rnd.random() < 0.5)}


def _sentez(calgi: str, f: float, sure: float) -> np.ndarray:
    tt = _t(sure)
    w = 2 * np.pi * f * tt
    if calgi == "testere":       # yumuşatılmış testere (süper-testere benzeri, iki ses hafif akort farkıyla)
        x = sum((np.sin(w * k) + np.sin(w * k * 1.006)) / k for k in range(1, 6)) * 0.26
        x *= np.minimum(1, tt / 0.01) * np.exp(-tt * 3.5)
    elif calgi == "pluck":
        x = (np.sin(w) + 0.5 * np.sin(2 * w) + 0.22 * np.sin(3 * w)) * 0.55 * np.exp(-tt * 9)
    elif calgi == "zil":         # FM çan
        x = np.sin(w + 1.8 * np.exp(-tt * 5) * np.sin(3.5 * w)) * 0.6 * np.exp(-tt * 4.5)
    elif calgi == "lead":        # titreşimli (vibrato) yumuşak lead
        vib = 1 + 0.006 * np.sin(2 * np.pi * 5.5 * tt) * np.minimum(1, tt / 0.15)
        ph = 2 * np.pi * np.cumsum(f * vib) / SR
        x = (np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)) * 0.5
        x *= np.minimum(1, tt / 0.02) * np.exp(-tt * 1.8)
    else:                        # org
        x = (np.sin(w) + 0.6 * np.sin(2 * w) + 0.3 * np.sin(4 * w)) * 0.4 * np.minimum(1, tt / 0.02) * np.exp(-tt * 2.5)
    return x.astype(np.float32)


@lru_cache(maxsize=64)
def _kick(ton: float, uzun: float = 0.35) -> np.ndarray:
    t = _t(uzun)
    gov = np.sin(2 * np.pi * np.cumsum(ton + 120 * np.exp(-t * 32)) / SR) * np.exp(-t * 9 / (uzun / 0.35))
    tik = _suz(_gurultu(uzun, 41), 2000, 9000) * np.exp(-t * 300) * 0.25
    return np.tanh((gov + tik) * 1.4).astype(np.float32)


@lru_cache(maxsize=16)
def _sup_akor(notalar: tuple, sure: float) -> np.ndarray:
    """Dolgun akor pad'i: her nota üç hafif akortsuz testere, yumuşak süzgeç, yavaş giriş."""
    tt = _t(sure)
    x = np.zeros(len(tt), np.float32)
    for m in notalar:
        f = _nota(m)
        for dt in (-0.004, 0.0, 0.005):
            ph = 2 * np.pi * f * (1 + dt) * tt
            x += (np.sin(ph) + 0.45 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)).astype(np.float32)
    x = _suz(x, 80, 2600) / (len(notalar) * 3)
    return (x * np.minimum(1, tt / 0.25) * np.minimum(1, (sure - tt) / 0.2)).astype(np.float32)


def muzik(sure: float, yogun: list[tuple[float, float]] | None = None, bitis: float | None = None, tohum: int = 0,
          dusus: float | None = None) -> np.ndarray:
    """Heyecanlı dövüş müziği; her tohum ayrı şarkı (sarki_sec). dusus: dövüşün başladığı an; ondan önce sadece
    gerilim yükselen giriş (pad + arpej + yükselen hışırtı + davul atışması), dusus'ta crash ile asıl şarkı girer.
    yogun: [(baş, son)] aralıklarında ekstra katman (ulti, ani ölüm). bitis: nakavtta zafer akoruyla biter."""
    s = sarki_sec(tohum)
    vuru = 60 / s["bpm"]
    n = int((sure + 2) * SR)
    davul = np.zeros(n, np.float32)
    basb = np.zeros(n, np.float32)
    mel = np.zeros(n, np.float32)
    ton, yur, ritim = 57 + s["ton"], s["yur"], s["ritim"]
    pompa = np.ones(n, np.float32)

    def ekle(buf, t0, x, kat=1.0):
        i = int(t0 * SR)
        if 0 <= i < n:
            m = min(len(x), n - i)
            buf[i:i + m] += x[:m] * kat
    son = bitis if bitis is not None else sure
    giris = dusus if dusus is not None else 4 * vuru
    giris = max(0.0, min(giris, son))
    b0 = -int(math.ceil(giris / vuru))           # vuruş ızgarası, düşüş anı tam vuruşa denk gelir
    kick = _kick(s["kick_ton"], 0.6 if ritim == "trap" else 0.35)
    pompa_e = (1 - 0.55 * np.exp(-_t(vuru) * 9)).astype(np.float32)
    b = b0
    while True:
        t0 = giris + b * vuru
        if t0 >= son:
            break
        bb = b - b0
        olcu_no = b // 4
        kok, minor = yur[olcu_no % 4]
        kok += ton
        yog = any(a_ <= t0 < e_ for a_, e_ in (yogun or []))
        v = b % 4
        asil = t0 >= giris - 1e-6
        if asil:
            vk = False
            if ritim == "rock":
                vk = v in (0, 2)
                if v == 2 and olcu_no % 2:
                    ekle(davul, t0 + vuru / 2, kick, 0.6)
                if v in (1, 3):
                    ekle(davul, t0, _davul("snare"), 0.6)
                hat_n = 2
            elif ritim == "dans":
                vk = True
                if v in (1, 3):
                    ekle(davul, t0, _davul("snare"), 0.45)
                ekle(davul, t0 + vuru / 2, _davul("hat"), 0.9)
                hat_n = 1
            elif ritim == "trap":
                vk = v == 0 or (v == 2 and b % 8 == 2)
                if v == 1 and olcu_no % 2:
                    ekle(davul, t0 + vuru * 0.75, kick, 0.9)
                if v == 2:
                    ekle(davul, t0, _davul("snare"), 0.7)
                hat_n = 6 if (yog or v == 3) else 4
            elif ritim == "kirik":
                vk = v == 0
                if v == 1:
                    ekle(davul, t0 + vuru / 2, kick, 0.75)
                if v in (1, 3):
                    ekle(davul, t0, _davul("snare"), 0.6)
                if v == 3:
                    ekle(davul, t0 + vuru * 0.75, _davul("snare"), 0.2)
                hat_n = 4
            else:   # dortlu: tom ağırlıklı, savaş davulu
                vk = True
                ekle(davul, t0 + vuru / 2, _davul("tom"), 0.55 if v % 2 else 0.3)
                if v == 3:
                    ekle(davul, t0, _davul("snare"), 0.55)
                hat_n = 2
            if vk:
                ekle(davul, t0, kick, 0.95)
                i0 = int(t0 * SR)
                m_ = min(len(pompa_e), n - i0)
                if m_ > 0 and s["pompa"]:
                    pompa[i0:i0 + m_] = np.minimum(pompa[i0:i0 + m_], pompa_e[:m_])
            hat_n = max(hat_n, 4) if yog else hat_n
            for k in range(hat_n):
                ekle(davul, t0 + k * vuru / hat_n, _davul("hat"), 0.45 if k % 2 == 0 else 0.3)
            if yog and b % 2 == 1:
                ekle(davul, t0 + vuru / 2, _davul("tom"), 0.5)
            if b % 16 == 0:
                ekle(davul, t0, _davul("crash"), 0.5)
            # bas
            f = _nota(kok - 24)
            stil = s["bas"] if ritim != "trap" else "uzun"
            if stil == "uzun":
                if v in (0, 2):
                    tt = _t(vuru * 2)
                    bs = np.sin(2 * np.pi * f * tt) * 0.8 + np.sin(4 * np.pi * f * tt) * 0.15
                    ekle(basb, t0, (np.tanh(bs * 1.5) * np.exp(-tt * 1.2)).astype(np.float32), 0.34)
            else:
                adim = [(0, 1), (0.5, 1)] if stil == "sekizlik" else [(0.5, 1)] if stil == "ters" else [(0, 1), (0.5, 2)]
                for k, carp in adim:
                    tt = _t(vuru / 2)
                    fq = f * carp
                    bs = (np.tanh(np.sin(2 * np.pi * fq * tt) * 2.2) * 0.55 + np.sin(2 * np.pi * fq * 2 * tt) * 0.2)
                    bs = _suz(bs.astype(np.float32), 30, 1200) * np.exp(-tt * 5)
                    ekle(basb, t0 + k * vuru, bs, 0.3)
        else:
            # giriş: son ölçüde hızlanan trampet atışması
            kalan = (giris - t0) / vuru
            if kalan <= 4:
                adet = 2 if kalan > 2 else 4
                for k in range(adet):
                    ekle(davul, t0 + k * vuru / adet, _davul("snare"), 0.18 + 0.3 * (1 - kalan / 4))
        akor = [kok, kok + (3 if minor else 4), kok + 7, kok + 12]
        # pad: dolgun akor (ölçü başında)
        if v == 0 or b == b0:
            uz = vuru * (4 - v)
            ekle(mel, t0, _sup_akor(tuple(m - 12 for m in akor[:3]), round(uz, 3)), 0.16 if asil else 0.22)
        # arpej (16'lık)
        for k in range(4):
            fq = _nota(akor[s["arp"][(b * 4 + k) % 4]] + (12 if yog else 0))
            arp = _suz(_sentez(s["calgi"] if s["calgi"] != "lead" else "pluck", fq, vuru / 4), 150, 6000)
            ekle(mel, t0 + k * vuru / 4, arp, 0.06 if asil else 0.03 + 0.03 * max(0.0, t0) / max(giris, 0.1))
        # melodi: düşüşten birkaç ölçü sonra 2 ölçülük motif (8 ölçüde bir 4 ölçü çalar, 4 ölçü dinlenir)
        if asil and (b - 0) // 4 >= s["melodi_bas"] and ((b // 4) // 4) % 2 == 0:
            for k in range(2):
                d = s["motif"][(olcu_no % 2) * 8 + v * 2 + k]
                if d < 0:
                    continue
                ol = s["olcek"]
                m = ton + 12 + ol[d % 7] + 12 * (d // 7)
                ekle(mel, t0 + k * vuru / 2, _suz(_sentez(s["calgi"], _nota(m), vuru * 1.2), 180, 7000), 0.1)
        b += 1
    # giriş boyunca yükselen hışırtı (riser), düşüşte crash
    if giris > 0.2:
        tt = _t(giris)
        riser = _suz(_gurultu(giris, 24 + tohum % 50), 400, 7000) * (tt / giris) ** 2.5 * 0.3
        ekle(davul, 0.0, riser.astype(np.float32))
        ekle(davul, giris, _davul("crash"), 0.7)
    # melodik katmanlar: yankı + davula göre nefes alma (pompa)
    mel = _yanki(mel, 0.35) * pompa
    out = davul + basb * pompa ** 0.5 + mel
    if bitis is not None:   # nakavt: crash + zafer akoru (şarkının tonunda, majör)
        ekle(out, bitis, _davul("crash"), 0.9)
        ekle(out, bitis, kick, 1.0)
        tt = _t(2.2)
        zafer = _sup_akor((ton, ton + 4, ton + 7, ton + 12), 2.2) * np.exp(-tt * 1.0) * 1.6
        ekle(out, bitis + 0.15, zafer.astype(np.float32), 0.5)
    out = out[:int((sure + 1) * SR)]
    r = float(np.sqrt(np.mean(out ** 2))) if len(out) else 0.0
    if r > 1e-6:                       # her şarkı aynı yükseklikte (eski müzik kadar), tepeler yumuşakça kırpılır
        out = np.tanh(out * (0.23 / r) / 1.3) * 1.3
    return out.astype(np.float32)


def miks(olaylar, sure: float, konusmalar: list[tuple[float, np.ndarray]], tohum: int = 0,
         sekmeler: list[float] | None = None, kutlama: float | None = None, dusus: float | None = None) -> np.ndarray:
    """Tüm sesleri birleştir: müzik (alçak) + efektler + seslendirme (müzik konuşmada kısılır)."""
    n = int((sure + 1) * SR)
    efekt = np.zeros(n, np.float32)
    son_cal: dict[str, float] = {}
    sayac: dict[str, int] = {}
    buyuk = ("smash", "patlama", "ko", "yildirim")

    def ekle(buf, t, x, kat=1.0):
        i = int(t * SR)
        if 0 <= i < n:
            m = min(len(x), n - i)
            buf[i:i + m] += x[:m] * kat
    yogun, bitis = [], None
    for t, tur, deger, _i in olaylar:
        if tur in ("ulti", "ani", "gok", "zaman"):
            yogun.append((t, t + (6.0 if tur != "ani" else sure)))
        if tur == "ko" and bitis is None:
            bitis = t
        if tur == "atis":
            ad = _ATIS_SES.get(str(deger), "atis_hafif")
        elif tur.startswith("mermi_") or tur.startswith("alan_") or tur in ("klon", "karga_vur", "dil"):
            ad = _MERMI_SES.get(tur[6:], "yumruk") if tur.startswith("mermi_") else _OLAY_SES.get(tur)
        else:
            ad = _OLAY_SES.get(tur, "yumruk" if tur not in ("ani", "ani3", "zar", "kopya", "evre", "zehir", "diken", "iyi") else None)
        if tur == "temas" and isinstance(deger, (int, float)) and deger >= 9:
            ad = "smash"
        if not ad:
            continue
        # aynı ses çok sık üst üste binmesin
        if t - son_cal.get(ad, -9) < (0.06 if ad in ("silah", "atis_hafif", "yumruk") else 0.12):
            continue
        son_cal[ad] = t
        kat = {"atis_hafif": 0.5, "silah": 0.55, "yumruk": 0.7, "ray": 0.5, "karga": 0.6}.get(ad, 0.85)
        if tur == "temas" and isinstance(deger, (int, float)):
            kat *= float(np.clip(0.75 + deger / 20, 0.75, 1.15))   # güçlü vuruş daha gür
        sayac[ad] = sayac.get(ad, 0) + 1
        x = _varyant(sfx(ad), sayac[ad] + tohum)
        if ad in buyuk and t > 0.3:
            ekle(efekt, t - 0.28, sfx("on_whoosh"), 0.6)
        ekle(efekt, t, x, kat)
        if ad == "ko":
            ekle(efekt, t, sfx("dusus"), 0.7)
            ekle(efekt, t + 0.15, sfx("kalabalik"), 0.55)
    son_sek = -9.0
    for j, t in enumerate(sorted(sekmeler or [])):     # duvardan sekme: alçak sesli, tatlı "bonk"
        if t - son_sek < 0.09 or (bitis is not None and t > bitis):
            continue
        son_sek = t
        ekle(efekt, t, _varyant(sfx("sek"), j + tohum), 0.32)
    if kutlama is not None:
        ekle(efekt, kutlama, sfx("fanfar"), 0.75)
    ekle(efekt, 0.05, sfx("zil"), 0.7)
    efekt = _yanki(efekt)
    # hafif seyirci uğultusu (arena dolu hissi), konuşmayı bastırmayacak kadar alçak
    tt = np.arange(n) / SR
    ugultu = _suz(np.random.default_rng(tohum + 5).normal(0, 1, n).astype(np.float32), 250, 1600)
    ugultu *= (0.6 + 0.4 * np.sin(2 * np.pi * 0.13 * tt + tohum)).astype(np.float32)
    ugultu = _norm(ugultu, 0.05)
    muz = muzik(sure, yogun, bitis, tohum, dusus)[:n]
    if len(muz) < n:
        muz = np.pad(muz, (0, n - len(muz)))
    ses = np.zeros(n, np.float32)
    for t, x in konusmalar:
        ekle(ses, t, x, 1.1)
    # konuşmada müziği kıs (ducking)
    zarf = np.abs(ses)
    k = int(0.25 * SR)
    if zarf.any():
        zarf = _kayan_ort(zarf, k).astype(np.float32)
        duck = 1 - np.clip(zarf * 6, 0, 0.65)
    else:
        duck = 1.0
    toplam = muz * 0.42 * duck + efekt * 0.9 + ugultu * duck + ses
    return _sinirla(toplam)
