"""Stok + günlük paylaşım planı.

✅ bastığın klipler hesabın stoğuna girer (klipler/hazir/<HESAP>/).
Her gün, her hesap için en yüksek puanlı N klip seçilir ve günün farklı saatlerine dağıtılır
(saatler her gün değişir). Saati gelince Telegram'a gelir: video + Instagram / TikTok / YouTube
açıklamaları. Sen paylaşıp "✅ Paylaştım" basarsın.
"""
from __future__ import annotations

import json
import random
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

# İnsanların en çok baktığı saat aralıkları (Türkiye saati); her gün içlerinden rastgele dakika seçilir
PENCERELER = [(8, 9), (9, 10), (10, 11), (11, 12), (12, 13), (13, 14), (14, 15), (15, 16), (16, 17), (17, 18),
              (18, 19), (19, 20), (20, 21), (21, 22), (22, 23), (23, 24)]


def saatler_sec(adet: int, gun: date, simdi: datetime | None = None, tohum: str = "") -> list[str]:
    """Güne yayılmış, her gün farklı adet kadar saat (HH:MM). Bugünse geçmiş saatleri atla."""
    rnd = random.Random(f"{gun.isoformat()}-{tohum}")
    adet = max(1, min(adet, len(PENCERELER)))
    adim = len(PENCERELER) / adet
    secilen = []
    for i in range(adet):
        a, b = PENCERELER[min(len(PENCERELER) - 1, int(i * adim + rnd.random() * adim))]
        dk = rnd.randint(a * 60, b * 60 - 1)
        secilen.append(dk)
    secilen = sorted(set(secilen))
    if simdi and simdi.date() == gun:
        simdi_dk = simdi.hour * 60 + simdi.minute + 5
        secilen = [d for d in secilen if d >= simdi_dk]
    return [f"{d // 60:02d}:{d % 60:02d}" for d in secilen]


def aralikli_saatler(aralik_saat: float, gun: date, simdi: datetime | None = None, tohum: str = "",
                     bas: int = 9, bit: int = 24) -> list[str]:
    """Her X saatte bir (ör. 3 saat: ~09, ~12, ~15, ~18, ~21), her gün birkaç dakika kayan saatler."""
    rnd = random.Random(f"{gun.isoformat()}-{tohum}-aralik")
    adim = max(30, int(aralik_saat * 60))
    secilen = []
    for d in range(bas * 60, bit * 60, adim):
        secilen.append(min(bit * 60 - 1, max(bas * 60, d + rnd.randint(-15, 15))))
    if simdi and simdi.date() == gun:
        simdi_dk = simdi.hour * 60 + simdi.minute + 5
        secilen = [d for d in secilen if d >= simdi_dk]
    return [f"{d // 60:02d}:{d % 60:02d}" for d in sorted(set(secilen))]


# hesap adında alt çizgi olanlar (HIKAYE_TR): klip adının sonundaki hesabı bulurken önce bunlara bakılır,
# yoksa "..._HIKAYE_TR" yanlışlıkla Gearly "TR" hesabına ait sanılır
ALT_CIZGILI_HESAPLAR = ("HIKAYE_TR", "HIKAYE_EN", "SATRANC_TR", "SATRANC_EN")


def hid_hesap(hid: str) -> str:
    """20261204_124603_hikaye_HIKAYE_TR -> HIKAYE_TR ;  20261119_184652_kaicenat_TR -> TR"""
    for h in ALT_CIZGILI_HESAPLAR:
        if hid.endswith("_" + h):
            return h
    return hid.rsplit("_", 1)[-1]


def yayinci_adi(hid: str) -> str:
    """20261119_184652_kaicenat_TR -> kaicenat"""
    h = hid_hesap(hid)
    return hid.split("_", 2)[-1][: -(len(h) + 1)] if hid.endswith("_" + h) else hid.split("_", 2)[-1].rsplit("_", 1)[0]


def sirala_karisik(kl: list[Path]) -> list[Path]:
    """Aynı yayıncı art arda gelmeyecek şekilde sırala (mümkünse)."""
    kalan, out = list(kl), []
    while kalan:
        i = next((j for j, k in enumerate(kalan) if not out or yayinci_adi(k.name) != yayinci_adi(out[-1].name)), 0)
        out.append(kalan.pop(i))
    return out


class Planlayici:
    def __init__(self, klasor: Path):
        self.klasor = klasor
        self.yol = klasor / "plan.json"
        self.carpan = None   # yayıncı -> çarpan (istatistiklere göre)
        self.kamera = None   # () -> kameralı kliplerin çarpanı (A/B düzen sonucuna göre)

    # ---------- dosya ----------
    def _oku(self) -> dict:
        try:
            return json.loads(self.yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _yaz(self, d: dict) -> None:
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.yol.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.yol)

    # ---------- stok ----------
    def stok(self, hesap: str) -> list[tuple[Path, float]]:
        """Hesabın planlanmamış, paylaşılmamış klipleri (puana göre)."""
        planli = {it["hid"] for gun in self._oku().values() for lst in gun.values() for it in lst}
        out = []
        kamera_kat = self.kamera() if self.kamera else 1.0
        for k in (self.klasor / "hazir" / hesap).glob("*"):
            if k.is_dir() and k.name not in planli and list(k.glob("*.mp4")):
                try:
                    bilgi = json.loads((k / "bilgi.json").read_text(encoding="utf-8"))
                    p = float(bilgi.get("puan", 0))
                except (OSError, ValueError, AttributeError):
                    bilgi, p = {}, 0.0
                if self.carpan:   # çok izlenen yayıncıların klipleri öne
                    p *= self.carpan(yayinci_adi(k.name))
                if kamera_kat != 1.0 and isinstance(bilgi, dict) and bilgi.get("facecam"):
                    p *= kamera_kat   # kameralı düzenler daha çok izleniyorsa kameralı klipler öne
                out.append((k, p))
        out.sort(key=lambda x: -x[1])
        return out

    # ---------- plan ----------
    def plan_yap(self, gun: date, hesaplar: list[str], adet: int, simdi: datetime | None = None,
                 aralik_saat: float = 0, otomatik: bool = False, sabit: dict | None = None) -> dict:
        d = self._oku()
        g = d.setdefault(gun.isoformat(), {})
        if otomatik and sabit:
            # SABİT SAATLER: her gün aynı saatler, her saatin hangi platformlara gideceği belli
            su_an = simdi.strftime("%H:%M") if simdi and simdi.date() == gun else ""
            for h in hesaplar:
                yeni = {saat for saat, _p in sabit.get(h, [])}
                # saat düzeni değiştiyse (ör. günde 15 -> 6): artık listede olmayan, henüz gitmemiş boş saatler silinir
                mevcut = [i for i in g.get(h, []) if i["saat"] in yeni or i.get("hid") or i.get("durum") != "bekliyor"]
                g[h] = mevcut
                dolu = {i["saat"] for i in mevcut}
                for saat, platformlar in sabit.get(h, []):
                    if saat not in dolu and (not su_an or saat >= su_an):
                        mevcut.append({"hid": "", "saat": saat, "durum": "bekliyor", "platformlar": list(platformlar)})
                g[h] = sorted(mevcut, key=lambda i: i["saat"])
            self._yaz(d)
            return g
        if otomatik and aralik_saat:
            # tam otomatik: saatler şimdiden belli, HANGİ klibin gideceği saati gelince seçilir (o anki en iyisi)
            for h in hesaplar:
                mevcut = g.setdefault(h, [])
                dolu = {i["saat"] for i in mevcut}
                for s in aralikli_saatler(aralik_saat, gun, simdi, h):
                    if s not in dolu:
                        mevcut.append({"hid": "", "saat": s, "durum": "bekliyor"})
                g[h] = sorted(mevcut, key=lambda i: i["saat"])
            self._yaz(d)
            return g
        for h in hesaplar:
            mevcut = g.get(h, [])
            eksik = adet - len(mevcut)
            if eksik <= 0:
                continue
            tum = aralikli_saatler(aralik_saat, gun, simdi, h) if aralik_saat else saatler_sec(adet, gun, simdi, h)
            saatler = [s for s in tum if s not in {i["saat"] for i in mevcut}][:eksik]
            stok = self.stok(h)
            # puana göre seç ama aynı yayıncıdan günde en fazla yarısı olsun; aynı yayıncı arka arkaya gelmesin
            sinir = max(1, (adet + 1) // 2)
            sayac: dict[str, int] = {}
            secilen = []
            for k, _ in stok:
                y = yayinci_adi(k.name)
                if sayac.get(y, 0) < sinir:
                    secilen.append(k)
                    sayac[y] = sayac.get(y, 0) + 1
                if len(secilen) >= len(saatler):
                    break
            secilen = sirala_karisik(secilen)
            for saat, k in zip(saatler, secilen):
                mevcut.append({"hid": k.name, "saat": saat, "durum": "bekliyor"})
            g[h] = sorted(mevcut, key=lambda i: i["saat"])
        # 7 günden eski planları temizle
        for eski in [k for k in d if k < (gun - timedelta(days=7)).isoformat()]:
            del d[eski]
        self._yaz(d)
        return g

    def zamani_gelenler(self, simdi: datetime) -> list[tuple[str, dict]]:
        g = self._oku().get(simdi.date().isoformat(), {})
        su_an = simdi.strftime("%H:%M")
        return [(h, it) for h, lst in g.items() for it in lst if it["durum"] == "bekliyor" and it["saat"] <= su_an]

    def isaretle(self, hid: str, durum: str, gun: str | None = None) -> bool:
        d = self._oku()
        for g_ad, g in d.items():
            if gun and g_ad != gun:
                continue
            for lst in g.values():
                for it in lst:
                    if it["hid"] == hid:
                        it["durum"] = durum
                        self._yaz(d)
                        return True
        return False

    def ekle(self, gun: date, hesap: str, hid: str, saat: str, durum: str) -> None:
        """'Hemen paylaş' gibi plan dışı paylaşımlar da kayda girsin (stoktan düşsün, özete girsin)."""
        d = self._oku()
        lst = d.setdefault(gun.isoformat(), {}).setdefault(hesap, [])
        if not any(i["hid"] == hid for i in lst):
            lst.append({"hid": hid, "saat": saat, "durum": durum})
            lst.sort(key=lambda i: i["saat"])
            self._yaz(d)

    def ata(self, gun: str, hesap: str, saat: str, hid: str, durum: str | None = None) -> None:
        """Boş bir saate klip ata (tam otomatik modda saati gelince)."""
        d = self._oku()
        for it in d.get(gun, {}).get(hesap, []):
            if it["saat"] == saat and not it.get("hid"):
                it["hid"] = hid
                if durum:
                    it["durum"] = durum
                self._yaz(d)
                return

    def planli_mi(self, hid: str) -> bool:
        return any(it.get("hid") == hid for g in self._oku().values() for lst in g.values() for it in lst)

    def platform_isaretle(self, hid: str, platform: str, deger: str) -> None:
        d = self._oku()
        for g in d.values():
            for lst in g.values():
                for it in lst:
                    if it["hid"] == hid:
                        sonuc = it.get("sonuclar")
                        if not isinstance(sonuc, dict):
                            sonuc = it["sonuclar"] = {}
                        sonuc[platform] = deger
                        self._yaz(d)
                        return

    def bul(self, hid: str) -> tuple[str, str, dict] | None:
        for g_ad, g in self._oku().items():
            for hesap, lst in g.items():
                for it in lst:
                    if it["hid"] == hid:
                        return g_ad, hesap, it
        return None

    def paylasildi(self, hesap: str, hid: str) -> None:
        self.isaretle(hid, "paylasildi")
        kaynak = self.klasor / "hazir" / hesap / hid
        if kaynak.exists():
            hedef = self.klasor / "paylasildi" / hesap / hid
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(kaynak), str(hedef))

    def gun_plani(self, gun: date) -> dict:
        return self._oku().get(gun.isoformat(), {})
