"""Paylaşılan videoların izlenme / beğeni istatistikleri ve bunlara göre öneri.

Her paylaşım kaydedilir; birkaç saatte bir Instagram ve YouTube'dan sayılar çekilir.
Her sabah 2. bota (paylaşım kanalı) günün istatistiği + "bundan sonra bunları paylaşacağız" önerisi gider.
Hangi yayıncının klipleri daha çok izleniyorsa sıradaki paylaşımlarda o öne alınır.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path


def _k(n: float) -> str:
    n = int(n or 0)
    return f"{n / 1_000_000:.1f}M" if n >= 1_000_000 else f"{n / 1000:.1f}K" if n >= 1000 else str(n)


class Performans:
    def __init__(self, yol: Path):
        self.yol = yol
        self._kilit = threading.Lock()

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

    def kaydet(self, hid: str, hesap: str, yayinci: str, kimlikler: dict, deney: dict | None = None,
               konu: str = "") -> None:
        """konu: videonun ne olduğu (açıklamasından): yorumlara videoya uygun cevap yazmak için."""
        with self._kilit:
            d = self._oku()
            r = d.setdefault(hid, {"hesap": hesap, "yayinci": yayinci, "t": time.time(), "sayilar": {}})
            r.setdefault("kimlik", {}).update({k: v for k, v in kimlikler.items() if v})
            if konu and not r.get("konu"):
                r["konu"] = konu[:700]
            if deney:
                r["deney"] = dict(deney)
            self._yaz(d)

    def guncelle(self, cek) -> int:
        """cek(platform, kimlik, hesap) -> {'izlenme', 'begeni', 'yorum', ...} | None. Son 7 günün paylaşımları."""
        d = self._oku()
        n = 0
        for hid, r in d.items():
            yas = time.time() - r.get("t", 0)
            if yas > 7 * 86400:
                continue
            # eski videolar daha seyrek okunur (Meta'nın istek sınırı dolmasın): 1 gün içi her seferinde,
            # 1-3 gün 6 saatte bir, daha eskisi günde bir
            ara = 0 if yas < 86400 else 6 * 3600 if yas < 3 * 86400 else 20 * 3600
            if ara and time.time() - float(r.get("son_cek", 0)) < ara:
                continue
            r["son_cek"] = time.time()
            for plat, kimlik in (r.get("kimlik") or {}).items():
                try:
                    s = cek(plat, kimlik, r.get("hesap", ""))
                except Exception:  # noqa: BLE001
                    s = None
                if s:
                    r["sayilar"][plat] = s
                    n += 1
        with self._kilit:
            guncel = self._oku()
            for hid, r in d.items():
                if hid in guncel:
                    guncel[hid]["sayilar"] = r.get("sayilar", {})
                    if r.get("son_cek"):
                        guncel[hid]["son_cek"] = r["son_cek"]
            self._yaz(guncel)
        return n

    @staticmethod
    def _toplam(r: dict, alan: str) -> int:
        return sum(int((s or {}).get(alan, 0) or 0) for s in (r.get("sayilar") or {}).values())

    def iyi_kotu(self, en_az_saat: float = 24) -> dict[str, str]:
        """Paylaşılalı en az 24 saat olmuş kliplerin izlenmesine göre: en çok izlenen %30 'iyi', en az %30 'kotu'.
        (Hesaplar ayrı değerlendirilir: TR ve EN izleyici sayısı farklı.)"""
        out: dict[str, str] = {}
        d = self._oku()
        for hesap in {r.get("hesap") for r in d.values()}:
            lst = [(self._toplam(r, "izlenme"), hid) for hid, r in d.items()
                   if r.get("hesap") == hesap and r.get("sayilar") and time.time() - r.get("t", 0) >= en_az_saat * 3600
                   and "_merge_" not in hid and "_sekme_" not in hid and "_sarkac_" not in hid]
            if len(lst) < 6:
                continue
            lst.sort()
            k = max(1, int(len(lst) * 0.3))
            for _, hid in lst[:k]:
                out[hid] = "kotu"
            for _, hid in lst[-k:]:
                out[hid] = "iyi"
        return out

    def _goreli(self, en_az_saat: float = 24, gun: float = 21) -> list[tuple[float, dict]]:
        """Her paylaşımın izlenmesi, KENDİ hesabının ortalamasına bölünmüş (TR ve EN karşılaştırılabilsin)."""
        d = [r for r in self._oku().values() if r.get("sayilar") and en_az_saat * 3600 <= time.time() - r.get("t", 0)
             <= gun * 86400]
        ort: dict[str, float] = {}
        for h in {r.get("hesap") for r in d}:
            v = [self._toplam(r, "izlenme") for r in d if r.get("hesap") == h]
            ort[h] = max(1.0, sum(v) / len(v))
        return [(self._toplam(r, "izlenme") / ort[r.get("hesap")], r) for r in d]

    def deney_sonucu(self, anahtar: str) -> dict[str, tuple[float, int]]:
        """A/B testi: {seçenek: (ortalamaya göre izlenme katı, video sayısı)}"""
        grup: dict[str, list[float]] = {}
        for g, r in self._goreli():
            v = (r.get("deney") or {}).get(anahtar)
            if v is not None:
                grup.setdefault(str(v), []).append(g)
        return {k: (sum(v) / len(v), len(v)) for k, v in grup.items()}

    def deney_sec(self, anahtar: str, secenekler: list[str], kesif: float = 0.25, en_az: int = 5,
                  rnd=None) -> str:
        """Hangi seçeneği deneyelim? Az denenmiş seçenek önce denenir; yeterli veri olunca %75 kazanan,
        %25 diğerleri (algoritma ve izleyici değişebilir, test hiç bitmez)."""
        import random
        rnd = rnd or random
        sonuc = self.deney_sonucu(anahtar)
        az = [s for s in secenekler if sonuc.get(s, (0, 0))[1] < en_az]
        if az:
            return rnd.choice(az)
        en_iyi = max(secenekler, key=lambda s: sonuc[s][0])
        if rnd.random() < kesif:
            return rnd.choice([s for s in secenekler if s != en_iyi] or [en_iyi])
        return en_iyi

    def saat_sonucu(self) -> dict[int, tuple[float, int]]:
        """Paylaşım saatine göre (yerel saat) ortalamaya göre izlenme katı."""
        grup: dict[int, list[float]] = {}
        for g, r in self._goreli():
            grup.setdefault(time.localtime(r.get("t", 0)).tm_hour, []).append(g)
        return {h: (sum(v) / len(v), len(v)) for h, v in grup.items()}

    def hesap_ortalamasi(self, hesap: str, gun: float = 7, en_az: int = 5) -> float | None:
        """Hesabın son günlerdeki video başı ortalama izlenmesi (veri azsa None)."""
        v = [self._toplam(r, "izlenme") for r in self._oku().values()
             if r.get("hesap") == hesap and r.get("sayilar") and time.time() - r.get("t", 0) <= gun * 86400]
        return sum(v) / len(v) if len(v) >= en_az else None

    def kamera_carpani(self) -> float:
        """Yayıncı kamerası olan düzenler (yarim/pip/yuz) kamerasız düzene (tweet) göre kaç kat izleniyor?
        (0.8 - 1.5; iki tarafta da en az 5 video yoksa 1)"""
        s = self.deney_sonucu("duzen")
        kam = [(s[k][0], s[k][1]) for k in ("yarim", "pip", "yuz") if k in s]
        n_kam = sum(n for _, n in kam)
        tw, n_tw = s.get("tweet", (0.0, 0))
        if n_kam < 5 or n_tw < 5 or tw <= 0:
            return 1.0
        ort = sum(g * n for g, n in kam) / n_kam
        return max(0.8, min(1.5, ort / tw))

    def yayinci_carpani(self, yayinci: str) -> float:
        """Bu yayıncının klipleri ortalamadan ne kadar çok izleniyor? (0.8 - 1.3, hep çok az izlenen 0.6; veri azsa 1)"""
        d = [r for r in self._oku().values() if r.get("sayilar")]
        if len(d) < 6:
            return 1.0
        genel = sum(self._toplam(r, "izlenme") for r in d) / len(d)
        bu = [self._toplam(r, "izlenme") for r in d if r.get("yayinci") == yayinci]
        if len(bu) < 2 or genel <= 0:
            return 1.0
        oran = (sum(bu) / len(bu)) / genel
        if len(bu) >= 3 and oran < 0.35:     # hep çok az izlenen yayıncı (ör. ort. 15 izlenme): klipleri neredeyse hiç gitmesin
            return 0.6
        return max(0.8, min(1.3, oran))

    def rapor(self, gun_sayisi: int = 7) -> str:
        d = [(hid, r) for hid, r in self._oku().items()
             if time.time() - r.get("t", 0) <= gun_sayisi * 86400 and r.get("sayilar")]
        if not d:
            return "📈 Henüz istatistik yok (paylaşımdan birkaç saat sonra gelir)."
        iz = sum(self._toplam(r, "izlenme") for _, r in d)
        bg = sum(self._toplam(r, "begeni") for _, r in d)
        yr = sum(self._toplam(r, "yorum") for _, r in d)
        satir = [f"📈 Son {gun_sayisi} gün: {len(d)} video · 👁 {_k(iz)} izlenme · ❤️ {_k(bg)} · 💬 {_k(yr)}"]
        for hesap in sorted({r.get("hesap", "") for _, r in d}):
            hd = [r for _, r in d if r.get("hesap") == hesap]
            satir.append(f"   [{hesap}] {len(hd)} video · 👁 {_k(sum(self._toplam(r, 'izlenme') for r in hd))}")
        en_iyi = sorted(d, key=lambda x: -self._toplam(x[1], "izlenme"))[:3]
        satir.append("\n🏆 En çok izlenenler")
        for i, (hid, r) in enumerate(en_iyi, 1):
            satir.append(f"{i}. {r.get('yayinci', '?')} [{r.get('hesap', '')}] — 👁 {_k(self._toplam(r, 'izlenme'))} "
                         f"❤️ {_k(self._toplam(r, 'begeni'))}")
        # yayıncı bazında ortalama → öneri
        yay: dict[str, list[int]] = {}
        for _, r in d:
            yay.setdefault(r.get("yayinci", "?"), []).append(self._toplam(r, "izlenme"))
        ort = {y: sum(v) / len(v) for y, v in yay.items()}
        genel = iz / len(d)
        iyi = [y for y, v in sorted(ort.items(), key=lambda x: -x[1]) if v >= genel * 1.2 and len(yay[y]) >= 2][:3]
        kotu = [y for y, v in sorted(ort.items(), key=lambda x: x[1]) if v <= genel * 0.6 and len(yay[y]) >= 2][:3]
        satir.append("\n🎯 Buna göre bundan sonra")
        if iyi:
            satir.append("✅ Daha çok paylaşacağız: " + ", ".join(f"{y} (ort. {_k(ort[y])})" for y in iyi))
        if kotu:
            satir.append("🔻 Daha az paylaşacağız: " + ", ".join(f"{y} (ort. {_k(ort[y])})" for y in kotu))
        if not iyi and not kotu:
            satir.append("Henüz belirgin fark yok, karışık paylaşmaya devam.")
        adlar = {"duzen": "Düzen", "kanca": "İlk saniye kancası", "dram": "Dramatik geçiş", "arena_sure": "Top videosu süresi",
                 "hikaye_kanca": "Hikaye başı kanca (1 var, 0 yok)"}
        deney = [(a, self.deney_sonucu(a)) for a in adlar]
        deney = [(a, s) for a, s in deney if s]
        if deney:
            satir.append("\n🧪 A/B testleri (1.0 = hesabın ortalaması)")
            for a, s in deney:
                parca = ", ".join(f"{k}: x{v[0]:.2f} ({v[1]} video)" for k, v in sorted(s.items(), key=lambda x: -x[1][0]))
                satir.append(f"• {adlar[a]}: {parca}")
        saat = {h: v for h, v in self.saat_sonucu().items() if v[1] >= 2}
        if len(saat) >= 3:
            iyi_s = sorted(saat.items(), key=lambda x: -x[1][0])[:3]
            satir.append("\n⏰ En iyi giden paylaşım saatleri: "
                         + ", ".join(f"{h:02d}:00 (x{v[0]:.2f})" for h, v in iyi_s))
        return "\n".join(satir)

    # ---------- hesap hesap, platform platform günlük izlenme ----------

    PLATFORM_AD = (("instagram", "📸 Instagram"), ("facebook", "📘 Facebook"), ("threads", "🧵 Threads"),
                   ("youtube", "▶️ YouTube"))

    def platform_toplam(self) -> dict[str, dict[str, int]]:
        """{hesap: {platform: o hesabın o platformdaki bütün videolarının toplam izlenmesi}}"""
        out: dict[str, dict[str, int]] = {}
        for r in self._oku().values():
            h = out.setdefault(r.get("hesap", "?"), {})
            for plat, s in (r.get("sayilar") or {}).items():
                h[plat] = h.get(plat, 0) + int((s or {}).get("izlenme", 0) or 0)
        return out

    def hesap_raporu(self, isimler: dict | None = None, kaydet: bool = False, gun: str = "") -> str:
        """Son rapordan (genelde dün sabah) bu yana her hesabın her platformda aldığı izlenme.
        kaydet=True: bu anın toplamı 'bugünün başlangıcı' olarak saklanır (her sabah bir kez)."""
        isimler = isimler or {}
        gun = gun or time.strftime("%Y-%m-%d")
        yol = self.yol.with_name("istatistik_gun.json")
        try:
            gecmis = json.loads(yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            gecmis = []
        onceki = next((x for x in reversed(gecmis) if x.get("gun") != gun), None)
        simdi = self.platform_toplam()
        ilk = onceki is None
        once = (onceki or {}).get("toplam") or {}
        if ilk:
            baslik = "📊 Şimdiye kadar kaç izlenme aldık (yarından itibaren her sabah 'dün' olarak gelir)"
        else:
            baslik = f"📊 Dün kaç izlenme aldık ({time.strftime('%d.%m', time.localtime(onceki.get('t', 0)))} → bugün)"
        satir = [baslik]
        genel = 0
        hesaplar = [h for h in isimler if h in simdi] + sorted(h for h in simdi if h not in isimler)
        for hesap in hesaplar:
            parca, top = [], 0
            for plat, ad in self.PLATFORM_AD:
                if plat not in simdi[hesap]:
                    continue
                fark = max(0, simdi[hesap][plat] - int((once.get(hesap) or {}).get(plat, 0)))
                top += fark
                parca.append(f"{ad} {_k(fark)}")
            if not parca:
                continue
            genel += top
            satir += ["", f"🔹 {isimler.get(hesap, hesap)} — 👁 {_k(top)}", "   " + " · ".join(parca)]
        if len(satir) == 1:
            return "📊 Henüz izlenme bilgisi yok (videolar paylaşıldıktan birkaç saat sonra gelir)."
        satir += ["", f"TOPLAM: 👁 {_k(genel)}",
                  "ℹ️ TikTok'u bot göremiyor (elle yüklüyorsun), onu TikTok uygulamasından bak."]
        if kaydet:
            gecmis = [x for x in gecmis if x.get("gun") != gun] + [{"gun": gun, "t": time.time(), "toplam": simdi}]
            yol.parent.mkdir(parents=True, exist_ok=True)
            yol.write_text(json.dumps(gecmis[-40:], ensure_ascii=False), encoding="utf-8")
        return "\n".join(satir)
