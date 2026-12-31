"""Ana program: yayınları bul -> izle -> chat patlayınca kes -> kurgula -> Telegram'a yolla."""
from __future__ import annotations

import asyncio
import os
import random
import re
import itertools
import json
import logging
import shutil
import subprocess
from datetime import date as tarih, datetime as zaman, timedelta
from html import escape
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx

from . import kesif
from .altyazi import Yaziya, kelime_parcala, segment_parcala, tr_buyuk
from .chat import kick_chat, twitch_chat, youtube_chat
from .kayit import _PENCERESIZ, PARCA_SN, Kaydedici, arac, yetim_kayitlari_kapat
from . import plan as planmod
from . import meme, puan, yuz
from . import durum as konsol
from . import SURUM
from .oyun import OYUN, ayarla as oyun_ayarla
from .kurgu import ass_yaz, chat_sec, dikey_video, guvenli_kopya, ses_cikar, tweet_video, video_saglam_mi
from .spike import Spike, SpikeDetector, mesaj_puani, yazi_dili
from .ceviri import cevir as ceviri_yap
from .oyunsesi import bagirma_mi, oyun_aksiyonu, parca_sesi, ses_zirvesi
from .oyunsesi import hareketsiz_oran, oyun_altyazi_anlari, oyun_konusmasi_mi, yuz_tepkisi
from .oyunsesi import karanlik_anlar, karanliktan_kirp
from .telegram import Bot
from .yazar import Yazar, paylasim_metni, platform_metinleri, trend_arastir

log = logging.getLogger("klipci")
# TEST'te üç platformda da çalışan kalite. 1080p60'ta Kick/YouTube kayıtları bozuluyor ve 25 yayında
# bağlantı yetmiyordu; 720p yüz bulma için de yeterli.
YENI_KALITE = "720p,720p60,best"
DUSUK_KALITE = "480p,480p30,540p,360p,720p,best"   # kare kaybı en az yayında bile sürerse


# kapatılıp açılabilen otomatik video türleri (yayın klipleri hariç)
URETIM_TURLERI = {"merge": "MERGE (birleşen toplar)", "sekme": "SEKME / BOUNCE (top)", "sarkac": "SARKAÇ",
                  "meme": "Meme videoları", "duello": "'1 mi 2 mi?' etkileşimli video",
                  "derleme": "Haftanın en iyi 5 anı (pazar)", "arena": "Arena dövüş videoları (ARENA1-5) ve satranç bulmacaları (SATRANC_TR / SATRANC_EN)",
                  "hikaye": "Hikaye dizileri (HIKAYE_TR / HIKAYE_EN hesapları)",
                  "bilgi": "Bilgi videoları ('Neden...?' — hikaye hesaplarına, günde 1)"}


@dataclass
class Is:
    kanal: kesif.Kanal
    spike: Spike
    kaynak: Path
    ofset: float
    sure: float
    chat: list = field(default_factory=list)   # (klibe göre sn, kullanıcı, mesaj)
    buyuk: bool = True                          # büyük yayıncı mı (yüzü kullanılsın mı)
    an: float = 0.0                             # klip içinde chat'in patladığı saniye
    takip: str = ""                             # /sira'da görünen iş kimliği


@dataclass
class Izleyici:
    kanal: kesif.Kanal
    kayit: Kaydedici
    algila: SpikeDetector
    gorevler: list[asyncio.Task] = field(default_factory=list)
    oto: bool = False
    son_yenileme: float = 0.0
    chat_log: deque = field(default_factory=lambda: deque(maxlen=20000))
    bos_baslama: int = 0   # üst üste kaç kez kayıt başladı ama hiç görüntü gelmedi
    ses_gecmis: deque = field(default_factory=lambda: deque(maxlen=600))   # son ~5 dk ses şiddeti (yarım sn)
    son_ses_parca: str = ""


def _ad_anahtar(k: kesif.Kanal) -> str:
    """Platformdan bağımsız yayıncı adı: 'xQc' (kick) == 'xqc' (twitch)."""
    return re.sub(r"[^a-z0-9]", "", (k.gorunen if k.platform == "youtube" else k.ad).lower())


# "neden cevap vermiyorsun", "bana da cevap at", "notice me": bu yorumlar önce cevaplanır
_CEVAP_BEKLIYOR = re.compile(r"cevap\s*(ver|at|yaz|vermiyo|atmıyo|atmiyo|yok)|yanıt\s*(ver|yok)|yanit\s*(ver|yok)|"
                             r"beni\s*(gör|gor|fark)|kimseye\s*cevap|reply\s*(to\s*)?me|notice\s*me|"
                             r"why\s*(don'?t|do\s*not|won'?t)\s*you\s*(reply|answer)|pls\s*reply|please\s*reply",
                             re.I)


class Uygulama:
    def __init__(self, cfg: dict, kok: Path):
        self.cfg, self.kok = cfg, kok
        oyun_ayarla(cfg)
        self.klasor = (kok / cfg.get("klasor", "klipler")).resolve()
        self.durum_yolu = kok / "durum.json"
        durum = self._durum_oku()
        tg = cfg.get("telegram") or {}
        self.bot = Bot(tg.get("bot_token", ""), tg.get("chat_id") or durum.get("chat_id", ""), self._chat_id_kaydet)
        self.bot.on_onay, self.bot.on_sil, self.bot.on_komut = self._onay, self._sil, self._komut
        self.bot.on_buton = self._buton
        self.bot.on_foto = self._foto_geldi
        self.bot.on_belge = self._belge
        self._arka: set = set()
        # İkinci Telegram botu: "paylaşım kanalı" (onayladıkların, paylaşılanlar, TikTok hatırlatması, 10:00 özeti)
        self.bot2: Bot | None = None
        from .performans import Performans
        self.performans = Performans(self.klasor / "istatistik.json")
        from .trend import Trend
        self.trend = Trend(self.kok / "trend.json")
        self._bot2_kur(tg.get("paylasim_bot_token") or durum.get("bot2_token", ""))
        self.yazar = Yazar(cfg.get("anthropic_api_key", ""), cfg.get("claude_model", "claude-opus-5-5"))
        a = cfg.get("altyazi") or {}
        self.yaziya = Yaziya(a.get("whisper_model", "small"), a.get("cihaz", "auto")) if a.get("acik", True) else None
        if self.yaziya is not None:      # Gemini seslendirmesi metni aynen okudu mu? (altyazı modeliyle kontrol)
            from . import hikaye as _hk
            _hk.SES_YAZIYA = self.yaziya.duz_yaz
        from . import hikaye3d       # hikaye videoları 3D (Blender) çizilsin mi, ayarları
        hikaye3d.AYAR.update(etkin=bool(cfg.get("hikaye3d", True)), yol=str(cfg.get("blender_yolu", "") or ""),
                             **{k: int(v) for k, v in (cfg.get("hikaye3d_ayar") or {}).items()
                                if k in ("genislik", "adim", "ornek")})
        hikaye3d.kalite_uygula()     # /blender kalite ile seçilen (varsayılan: yüksek)
        eski = (cfg.get("kanallar") or {}).get("twitch_otomatik_kesif") or {}   # eski ayar dosyası uyumu
        ob = cfg.get("otomatik_bul") or {}
        self.oto_acik = bool(ob.get("acik", eski.get("acik", True)))
        oyun = ob.get("oyun_adi", eski.get("oyun_adi", OYUN.ad))
        dil = ob.get("dil", eski.get("dil", ""))
        self.en_az_izleyici = int(ob.get("en_az_izleyici", eski.get("en_az_izleyici", 300)))
        self.kesifler: dict[str, object] = {}
        # hangi oyunların yayınları otomatik bulunsun: /oyun lol, /oyun gta6 lol, /oyun hepsi (config: oyunlar)
        oyunlar = self._durum_oku().get("oyunlar") or ob.get("oyunlar") or [oyun]
        if ob.get("twitch", True):
            tw = (ob.get("twitch_client_id", eski.get("client_id", "")),
                  ob.get("twitch_client_secret", eski.get("client_secret", "")))
            self.kesifler["twitch"] = kesif.CokluKesif(lambda o: kesif.TwitchKesif(o, tw[0], tw[1], dil), oyunlar)
        if ob.get("kick", True):
            kc = (ob.get("kick_client_id", ""), ob.get("kick_client_secret", ""))
            self.kesifler["kick"] = kesif.CokluKesif(lambda o: kesif.KickKesif(o, kc[0], kc[1], dil), oyunlar)
        if ob.get("youtube", True):
            self.kesifler["youtube"] = kesif.YoutubeKesif(ob.get("youtube_arama", ""))
        self.izleyiciler: dict[str, Izleyici] = {}
        self.kuyruk: asyncio.Queue[Is] = asyncio.Queue()
        self.duraklat = False
        self.sayac = {"klip": 0, "onay": 0, "patlama": 0, "kotada": 0, "kesilemedi": 0, "hata": 0, "isleniyor": 0,
                      "elenen": 0}
        self._son_puanlar: deque[float] = deque(maxlen=40)
        self._son_gecen = time.time()
        self.son_sorun = ""
        self._son_istatistik = 0.0
        self._son_tekrar = 0.0
        self.basladi = time.time()
        self.son_bulunan: list[tuple[kesif.Kanal, int]] = []
        self.son_tarama = 0.0
        self.ogrenci = puan.Ogrenci(self.klasor / "puan_gecmisi.jsonl")
        self.plan = planmod.Planlayici(self.klasor)
        self.plan.carpan = self.performans.yayinci_carpani
        self.plan.kamera = self.performans.kamera_carpani
        try:
            self.yazar.trend = (self.klasor / "trend.txt").read_text(encoding="utf-8")
        except OSError:
            pass
        self._uyandir = asyncio.Event()
        self._gonderiliyor: set[str] = set()
        # Az yayınla başla; kayıtlar akıcıysa saglik_ayari yavaş yavaş /sinir'e kadar artırır
        self.etkin_sinir = int(cfg.get("baslangic_yayin_sayisi", 6))
        # yeniden başlayınca (güncelleme) öğrenilen sınırı unutma: yoksa her açılışta kare kaybı yeniden başlıyor
        try:
            _o = (json.loads(self.durum_yolu.read_text(encoding="utf-8")).get("ogrenilen_sinir") or {})
            # (v178 öncesi öğrenilenler sayılmaz: o kayıplar parça adlandırma hatasındandı, internetten değil)
            if time.time() - float(_o.get("t", 0)) < 24 * 3600 and _o.get("v", 0) >= 178:
                self.etkin_sinir = max(3, min(self.etkin_sinir, int(_o.get("n", self.etkin_sinir))))
                self._dusuk_kalite = bool(_o.get("dusuk"))
        except (OSError, ValueError, TypeError):
            pass
        self.isler: dict[str, dict] = {}   # hazırlanan klipler: /sira
        self.dinamik_kat = float((cfg.get("algilama") or {}).get("kat", 3.0))
        self._spike_gecmisi: list[float] = []
        self._kabul_gecmisi: list[float] = []   # tüm kontrolleri geçip video olan klipler (saatlik kota)
        self._kesim_gecmisi: list[float] = []   # kesilen (incelemeye giren) klipler
        # dilini atladığımız (ör. Arapça) yayınlar — kalıcı
        self._yabanci: set[str] = set(self._durum_oku().get("atlanan_kanallar") or [])
        self._kapali: dict[str, float] = {}   # yakın zamanda kapalı bulunan kanallar

    # ---------- durum ----------
    # durum.json: bağlantı anahtarları, Telegram sohbeti, ayarlar. Aynı anda okunup yazılınca bozulmasın diye:
    # yazma önce geçici dosyaya yapılıp tek hamlede değiştirilir; okuma bozuk görürse tekrar dener, yine olmazsa
    # son sağlam kopyayı kullanır (asla "boş" sanıp üstüne yazmaz); önemli anahtarlar kaybolmaz; günlük yedek tutulur.
    KORUNAN_DURUM = ("chat_id", "bot2_chat", "ig_token", "fb_token", "th_token", "imza", "hesap_kapali",
                     "arena_baslangic", "hikaye_sira", "favori", "uretim_kapali")

    def _durum_oku(self) -> dict:
        import threading
        if not hasattr(self, "_durum_kilit"):
            self._durum_kilit = threading.RLock()
        with self._durum_kilit:
            for deneme in range(5):
                try:
                    d = json.loads(self.durum_yolu.read_text(encoding="utf-8"))
                    if isinstance(d, dict):
                        self._durum_son = dict(d)
                        return d
                except FileNotFoundError:
                    break
                except (OSError, ValueError):
                    time.sleep(0.05 * (deneme + 1))
            if getattr(self, "_durum_son", None) is not None:
                return dict(self._durum_son)
            yedek = self.durum_yolu.with_name(self.durum_yolu.name + ".yedek")
            try:
                d = json.loads(yedek.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    log.warning("durum.json okunamadı, yedekten yüklendi")
                    self._durum_son = dict(d)
                    return d
            except (OSError, ValueError):
                pass
            return {}

    def _bot2_kur(self, token: str) -> None:
        if not token:
            return

        def kaydet(cid: str) -> None:
            d = self._durum_oku()
            d["bot2_chat"] = cid
            self._durum_yaz(d)
        # sadece senin konuşmana cevap versin: ana botla aynı kişi (/start yazan ilk kişi)
        self.bot2 = Bot(token, self._durum_oku().get("bot2_chat", ""), kaydet)
        self.bot2.on_komut = self._komut2
        self.bot2.on_buton = self._buton

    def _paylas_botu(self) -> Bot:
        """Paylaşımla ilgili mesajlar ikinci bota (kuruluysa), yoksa ana bota."""
        return self.bot2 if self.bot2 and self.bot2.chat_id else self.bot

    async def _komut2(self, metin: str) -> str:
        k = metin.split()[0].lower().split("@")[0] if metin.split() else ""
        if k in ("/bugun", "/bugün", "/paylasilanlar", "/paylaşılanlar"):
            return self._paylasim_ozeti(zaman.now().date(), "Bugün")
        if k in ("/izlenme", "/izlenmeler"):
            await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
            return self._hesap_izlenme()
        if k in ("/istatistik", "/performans"):
            await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
            return self.performans.rapor()
        if k in ("/yorumlar", "/yorum"):
            return await asyncio.to_thread(self._yorum_raporu, False)
        if k in ("/dun", "/dün"):
            return self._paylasim_ozeti(zaman.now().date() - timedelta(days=1), "Dün")
        if k in ("/tiktok", "/tt"):
            return await self._tiktok_listesi()
        if k in ("/plan", "/stok", "/paylasim", "/paylaşım"):
            return await self._komut(metin)
        return ("📤 PAYLAŞIM KANALI\nBuraya paylaşılan videolar, TikTok hatırlatmaları ve her sabah 10:00'da özet gelir.\n"
                "/bugun — bugün paylaşılanlar · /dun — dün · /izlenme — her hesap kaç izlenme aldı\n"
                "/istatistik — en çok izlenenler ve öneri · /yorumlar — videolara gelen yorumlar\n"
                "/plan — paylaşım saatleri · /stok")

    META = ("instagram", "facebook", "threads")

    TH_DINLEN_ESIK = 6       # art arda bu kadar Threads videosu 'işleyemedi' derse Threads dinlendirilir

    def _threads_dinleniyor(self) -> float:
        """Threads art arda hep 'UNKNOWN' diyorsa bir süre hiç denenmez: her deneme videoyu geçici adrese yükleyip
        yayın kaydı için gereken interneti yiyor. Kalan saniye (0 = dinlenmiyor)."""
        return max(0.0, float(self._durum_oku().get("th_dinlen", 0)) - time.time())

    def _threads_sonuc(self, basarili: bool, metin: str = "") -> None:
        d = self._durum_oku()
        if basarili:
            if d.get("th_hata") or d.get("th_kat"):
                d["th_hata"], d["th_kat"] = 0, 0
                self._durum_yaz(d)
            return
        if "işleyemedi" not in metin:
            return
        d["th_hata"] = int(d.get("th_hata", 0)) + 1
        if d["th_hata"] >= self.TH_DINLEN_ESIK:
            kat = min(2, int(d.get("th_kat", 0)))
            d["th_dinlen"] = time.time() + 6 * 3600 * (2 ** kat)     # 6, 12, sonra hep 24 saat
            d["th_kat"] = kat + 1
            d["th_hata"] = self.TH_DINLEN_ESIK - 1                    # dinlenme bitince 1 hata daha = yine dinlen
            log.warning("Threads art arda %d video işleyemedi: %d saat denenmeyecek", self.TH_DINLEN_ESIK,
                        6 * 2 ** kat)
        self._durum_yaz(d)

    def _meta_dinleniyor(self) -> bool:
        """Meta '(#4) istek sınırı doldu' dediyse 1 saat istatistik / yorum okuma yok (paylaşımlar öncelikli)."""
        return time.time() < float(self._durum_oku().get("meta_yavas", 0))

    def _meta_sinir_bak(self, metin) -> None:
        m = str(metin).lower()
        if "(#4)" in m or "request limit reached" in m or "(#17)" in m or "(#32)" in m or "(#613)" in m:
            d = self._durum_oku()
            if time.time() >= float(d.get("meta_yavas", 0)):
                d["meta_yavas"] = time.time() + 3600
                self._durum_yaz(d)
                log.warning("Meta istek sınırı doldu: 1 saat istatistik / yorum okunmayacak, paylaşımlar sonra tekrar")

    def _istatistik_cek(self, plat: str, kimlik: str, hesap: str) -> dict | None:
        if plat in self.META and self._meta_dinleniyor():
            return None
        try:
            return self._istatistik_cek_ham(plat, kimlik, hesap)
        except Exception as e:
            self._meta_sinir_bak(e)
            raise

    def _istatistik_cek_ham(self, plat: str, kimlik: str, hesap: str) -> dict | None:
        from . import paylas
        h = next((x for x in self._hesaplar(hepsi=True) if x["ad"] == hesap), {})
        if plat == "instagram" and h.get("instagram_token"):
            return paylas.ig_istatistik(paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{hesap}.json"),
                                        kimlik)
        if plat == "youtube":
            yt = paylas.YouTube(self._yt_istemci(hesap), self.kok / "youtube" / f"{hesap}.json")
            return yt.istatistik(kimlik) if yt.bagli_mi() else None
        # aynı hesabın istemcisini bir saat sakla: Facebook her seferinde sayfa anahtarını tekrar sormasın
        onbellek = self.__dict__.setdefault("_ist_istemci", {})
        anahtar = (plat, hesap)
        ist, t = onbellek.get(anahtar, (None, 0.0))
        if plat == "facebook" and h.get("facebook_token"):
            if ist is None or time.time() - t > 3600:
                ist = paylas.Facebook(h["facebook_token"])
                onbellek[anahtar] = (ist, time.time())
            return paylas.fb_istatistik(ist, kimlik)
        if plat == "threads" and h.get("threads_token"):
            if ist is None or time.time() - t > 3600:
                ist = paylas.Threads(h["threads_token"], self.kok / "threads" / f"{hesap}.json")
                onbellek[anahtar] = (ist, time.time())
            return paylas.th_istatistik(ist, kimlik)
        return None

    def _yorum_cek(self, plat: str, kimlik: str, hesap: str, ob_sure: float = 1800) -> list[dict]:
        """Yorumlar 30 dk akılda tutulur (aynı video arena / hikaye / rapor için tekrar tekrar okunmasın).
        ob_sure: yeni videoda daha kısa (ilk saatlerde gelen yoruma hızlı cevap)."""
        ob = self.__dict__.setdefault("_yorum_ob", {})
        t, y = ob.get((plat, kimlik), (0.0, None))
        if y is not None and time.time() - t < ob_sure:
            return y
        if plat in self.META and self._meta_dinleniyor():
            return y or []
        try:
            y = self._yorum_cek_ham(plat, kimlik, hesap)
        except Exception as e:
            self._meta_sinir_bak(e)
            raise
        ob[(plat, kimlik)] = (time.time(), y)
        return y

    def _yorum_cek_ham(self, plat: str, kimlik: str, hesap: str) -> list[dict]:
        from . import paylas
        h = next((x for x in self._hesaplar(hepsi=True) if x["ad"] == hesap), {})
        onbellek = self.__dict__.setdefault("_ist_istemci", {})
        ist, t = onbellek.get((plat, hesap), (None, 0.0))
        taze = ist is None or time.time() - t > 3600
        if plat == "instagram" and h.get("instagram_token"):
            return paylas.ig_yorumlar(paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{hesap}.json"),
                                      kimlik)
        if plat == "youtube":
            yt = paylas.YouTube(self._yt_istemci(hesap), self.kok / "youtube" / f"{hesap}.json")
            return yt.yorum_detay(kimlik) if yt.bagli_mi() else []
        if plat == "facebook" and h.get("facebook_token"):
            if taze:
                ist = paylas.Facebook(h["facebook_token"])
                onbellek[(plat, hesap)] = (ist, time.time())
            return paylas.fb_yorumlar(ist, kimlik)
        if plat == "threads" and h.get("threads_token"):
            if taze:
                ist = paylas.Threads(h["threads_token"], self.kok / "threads" / f"{hesap}.json")
                onbellek[(plat, hesap)] = (ist, time.time())
            return paylas.th_yorumlar(ist, kimlik)
        return []

    def _yorum_kontrol(self) -> str:
        """/yorumkontrol: her hesabın her platformda SON paylaşılan videosunun yorumları okunabiliyor mu."""
        ikon = {"instagram": "📸 Instagram", "facebook": "📘 Facebook", "threads": "🧵 Threads", "youtube": "▶️ YouTube"}
        kayit = self.performans._oku()
        satir = ["🔎 YORUM OKUMA KONTROLÜ (her hesabın son videosu)"]
        engel = time.time() < float(self._durum_oku().get("meta_engel", 0))
        for h in self._hesaplar(hepsi=True):
            son: dict[str, tuple[float, str]] = {}
            for hid, r in kayit.items():
                if r.get("hesap") != h["ad"]:
                    continue
                for plat, k in (r.get("kimlik") or {}).items():
                    if plat in ikon and k and float(r.get("t", 0)) > son.get(plat, (0.0, ""))[0]:
                        son[plat] = (float(r.get("t", 0)), str(k))
            parca = []
            for plat in ikon:
                if plat not in son:
                    parca.append(f"{ikon[plat]}: — henüz video yok")
                    continue
                if engel and plat != "youtube":
                    parca.append(f"{ikon[plat]}: ⏸ Meta engeli bitince okunur")
                    continue
                try:
                    y_ = self._yorum_cek(plat, son[plat][1], h["ad"])
                    parca.append(f"{ikon[plat]}: ✅ okunuyor ({len(y_)} yorum)")
                except Exception as e:  # noqa: BLE001
                    m = str(e).lower()
                    if "video_silinmis" in m:
                        parca.append(f"{ikon[plat]}: 🗑 son video silinmiş (okuma çalışıyor)")
                    elif plat == "youtube" and ("insufficient" in m or "scope" in m or "permission" in m):
                        parca.append(f"{ikon[plat]}: ❌ okunamadı → /ytanahtar yaz (ücretsiz anahtar, adımları söyler)"
                                     f"  [{str(e)[:160]}]")
                    elif "disabled" in m:
                        parca.append(f"{ikon[plat]}: 💬 videoda yorumlar kapalı")
                    elif "access blocked" in m or "restricted" in m:
                        parca.append(f"{ikon[plat]}: ⏸ Meta engeli")
                    elif "token" in m or "session" in m or "oauth" in m or "expired" in m:
                        parca.append(f"{ikon[plat]}: ❌ bağlantı düşmüş → /bagla {plat}")
                    else:
                        parca.append(f"{ikon[plat]}: ❌ {str(e)[:80]}")
            satir.append(f"\n[{h['ad']}]\n" + "\n".join(parca))
        satir.append("\n✅ olanlarda bot yorumları okuyup kapışma/oylama seçiyor. ❌ olanın yanındaki komutu yaz.")
        return "\n".join(satir)

    def _tum_yorumlar(self, hid: str, hesap: str) -> list[dict]:
        """Bir videonun paylaşıldığı BÜTÜN platformlardaki yorumları (okunamayan platform atlanır)."""
        out: list[dict] = []
        for plat, kimlik in ((self.performans._oku().get(hid) or {}).get("kimlik") or {}).items():
            if plat not in ("instagram", "facebook", "threads", "youtube") or not kimlik:
                continue
            try:
                out += [dict(y, plat=plat) for y in self._yorum_cek(plat, str(kimlik), hesap)]
            except Exception as e:  # noqa: BLE001
                log.debug("yorumlar okunamadı (%s %s): %r", hesap, plat, e)
        return out

    # ------------------------------------------------------------ yorumlara otomatik cevap
    @staticmethod
    def _video_konu(pm: dict, klasor) -> str:
        """Videonun ne olduğu, kısaca: başlık + açıklamanın ilk satırları + (varsa) bot notu."""
        parca = [str(pm.get("youtube_baslik") or ""), str(pm.get("instagram") or "").split("\n#")[0][:220]]
        try:
            bilgi = json.loads((Path(klasor) / "bilgi.json").read_text(encoding="utf-8"))
            parca.append(str(bilgi.get("neden") or ""))
        except (OSError, ValueError, TypeError):
            pass
        return " | ".join(x.strip() for x in parca if x and x.strip())[:700]

    def _yorum_turu(self, h: dict) -> str:
        seri = str(h.get("arena") or "")
        if seri == "hikaye" or h.get("ad", "").startswith("HIKAYE"):
            return "hikaye"
        if seri == "satranc":
            return "satranc"
        if seri:
            return f"arena_{seri}" if seri in ("top", "ozel", "gunluk") else "arena_top"
        return "gta"

    def _yorum_ek_not(self, h: dict) -> str:
        """Cevap yazana hesabın yayın düzeni: 'devamı ne zaman?' sorularına doğru (söz vermeyen) cevap için."""
        if self._yorum_turu(h) != "hikaye":
            return ""
        try:
            n = self._hikaye_n()
            dizi = len((((self._durum_oku().get("hikaye_havuz") or {}).get(h["ad"]) or {}).get("aktif") or {}))
        except Exception:  # noqa: BLE001
            return ""
        if dizi <= 1:
            return (f"Posting schedule: {n} new part(s) a day. If someone asks when the next part comes, say it's "
                    "coming soon (never promise an exact time or date).")
        return (f"Posting schedule: {n} new part(s) a day, rotating between {dizi} series, so one series continues "
                "every few days. If someone asks when the next part comes, say it's coming in the next few days "
                "and to follow so they don't miss it (never promise an exact time or date).")

    SOHBET_EN_FAZLA = 3     # bir yorum dizisinde en çok kaç cevabımız olsun (sonsuz yazışma olmasın)

    @classmethod
    def _yorum_adaylari(cls, lst: list[dict], kendim: set, yapilan: dict) -> list[dict]:
        """Cevap verilecek yorumlar, önem sırasıyla: önce bize cevap yazanlar (sohbetin devamı), sonra soru soran /
        beğeni alan / uzun yazan yorumlar, sonra en yeniler. Kendi yorumlarımız ve cevaplanmışlar çıkar."""
        def bizim(x) -> bool:
            return (str(x.get("kim", "")).lstrip("@").lower() in kendim
                    or yapilan.get(f"{x.get('plat', '')}:{x.get('id')}") == "kendi")
        out = []
        for y in lst:
            plat = y["plat"]
            ana = dict(y, plat=plat)
            if not bizim(ana) and f"{plat}:{y['id']}" not in yapilan:
                out.append(dict(ana, _onem=0))
            yan = [dict(r, plat=plat) for r in y.get("yanitlar") or []]
            bizimkiler = [i for i, r in enumerate(yan) if bizim(r)]
            if not bizimkiler or len(bizimkiler) >= cls.SOHBET_EN_FAZLA:
                continue
            sonraki = [r for r in yan[bizimkiler[-1] + 1:] if not bizim(r)]
            if not sonraki:
                continue
            r = sonraki[-1]                                 # bize yazılan son mesaj
            if f"{plat}:{r['id']}" in yapilan:
                continue
            gecmis = [("SEN" if bizim(x) else str(x.get("kim", "?")), str(x.get("metin", ""))[:200])
                      for x in [ana] + yan if x is not r][-6:]
            out.append(dict(y, id=r["id"], ust_id=y["id"], kim=r.get("kim", ""), metin=r.get("metin", ""),
                            begeni=r.get("begeni", 0), sohbet=gecmis, _onem=1))
        for y in out:     # "neden cevap vermiyorsun" diyen: en önce (görmezden gelinmek en kötüsü)
            if _CEVAP_BEKLIYOR.search(str(y.get("metin", ""))):
                y["_onem"] = max(y["_onem"], 2)
        out.sort(key=lambda y: (-y["_onem"], -(min(int(y.get("begeni") or 0), 20) * 2
                                              + ("?" in str(y.get("metin", ""))) * 6
                                              + (len(str(y.get("metin", ""))) >= 25) * 3), -(y.get("_t") or 0)))
        return out

    def _yorum_cevap_araligi(self) -> float:
        """Son 3 saatte video paylaşıldıysa yorumlara 15 dk'da bir bakılır (ilk saatlerde hızlı cevap videoyu öne
        çıkarır), yoksa 40 dk'da bir."""
        try:
            son = max((float(r.get("t", 0)) for r in self.performans._oku().values()), default=0.0)
        except Exception:  # noqa: BLE001
            son = 0.0
        return 15 * 60 if time.time() - son < 3 * 3600 else 40 * 60

    def _yorum_cevap_tur(self, en_fazla: int = 0) -> dict:
        """Son günlerin videolarına gelen, henüz cevaplanmamış yorumlara yoruma uygun cevap yaz ve gönder.
        Facebook'ta ayrıca yorumu beğenir (Instagram/YouTube/Threads'te yorum beğenmenin API'si yok).
        Hesap başına bir seferde en fazla birkaç cevap (spam gibi görünmesin). {'cevap': n, 'begeni': n, 'hata': {...}}"""
        from . import paylas, yorum_cevap as yc
        from .arena import _zaman_anahtar
        en_fazla = en_fazla or int(self.cfg.get("yorum_cevap_adet", 6))
        yol = self.kok / "yorum_cevaplanan.json"
        try:
            yapilan: dict = json.loads(yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            yapilan = {}
        d = self._durum_oku()
        hata_d: dict = d.get("yorum_cevap_hata") or {}
        ozet = {"cevap": 0, "begeni": 0, "ilk": 0, "hata": {}}
        son_cevaplar: dict = d.get("yorum_son_cevaplar") or {}
        kayit = self.performans._oku()
        hesaplar = {h["ad"]: h for h in self._hesaplar(hepsi=True)}
        adaylar: dict[str, list] = {}
        for hid, r in sorted(kayit.items(), key=lambda x: -x[1].get("t", 0)):
            yas = time.time() - r.get("t", 0)
            if yas > 14 * 86400:     # geç açılan (sonradan izlenmeye başlayan) videoların yorumları da cevapsız kalmasın
                continue
            hesap = r.get("hesap", "")
            if hesap not in hesaplar:
                continue
            video = str(r.get("konu") or r.get("neden") or r.get("yayinci") or "")[:700]
            for plat, kimlik in (r.get("kimlik") or {}).items():
                if plat not in ("instagram", "facebook", "threads", "youtube") or not kimlik:
                    continue
                if self._yorum_bekle(hata_d.get(f"{hesap}:{plat}")):
                    continue       # izin yok: 12 saat, başka hata: 1 saat bu platformu deneme
                if plat in self.META and self._meta_dinleniyor():
                    continue
                try:   # ilk 3 saatteki videonun yorumları 10 dk'da bir taze okunur (erken cevap = daha çok gösterim)
                    yorumlar = self._yorum_cek(plat, str(kimlik), hesap,
                                               600 if yas < 3 * 3600 else 1800 if yas < 5 * 86400 else 3 * 3600)
                except Exception:  # noqa: BLE001
                    continue
                for y in yorumlar:
                    an = f"{plat}:{y.get('id')}"
                    if not y.get("id") or not str(y.get("metin", "")).strip():
                        continue
                    if an in yapilan and not y.get("yanitlar"):
                        continue
                    zt = _zaman_anahtar(y.get("t", ""))
                    if zt and time.time() - zt > 4 * 86400 and not y.get("yanitlar"):
                        continue
                    adaylar.setdefault(hesap, []).append(dict(y, plat=plat, video=video, _t=zt))
        if self.cfg.get("ilk_yorum", True):
            self._ilk_yorumlar(kayit, hesaplar, yapilan, hata_d, ozet)
        self._istek_haberleri(kayit, hesaplar, yapilan, ozet)
        for hesap, lst in adaylar.items():
            h = hesaplar[hesap]
            # önce cevabı en çok değer katacak yorumlar: soru soranlar, beğeni alanlar, uzun yazanlar; sonra en yeniler
            lst.sort(key=lambda y: -y["_t"])
            istemci: dict = {}
            kendim: set = set()
            try:
                if any(y["plat"] == "instagram" for y in lst) and h.get("instagram_token"):
                    istemci["instagram"] = paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{hesap}.json")
                    kendim.add(str(istemci["instagram"].hesap().get("kullanici", "")).lower())
                if any(y["plat"] == "facebook" for y in lst) and h.get("facebook_token"):
                    istemci["facebook"] = paylas.Facebook(h["facebook_token"])
                    istemci["facebook"]._sayfa_bilgi = istemci["facebook"].sayfa()
                    kendim.add(str(istemci["facebook"]._sayfa_bilgi.get("ad", "")).lower())
                if any(y["plat"] == "threads" for y in lst) and h.get("threads_token"):
                    istemci["threads"] = paylas.Threads(h["threads_token"], self.kok / "threads" / f"{hesap}.json")
                    kendim.add(str(istemci["threads"].hesap().get("kullanici", "")).lower())
                if any(y["plat"] == "youtube" for y in lst):
                    istemci["youtube"] = paylas.YouTube(self._yt_istemci(hesap), self.kok / "youtube" / f"{hesap}.json")
            except Exception as e:  # noqa: BLE001
                log.info("yorum cevabı: %s istemcisi kurulamadı: %r", hesap, e)
            lst = self._yorum_adaylari(lst, kendim, yapilan)[:en_fazla]
            lst = [y for y in lst if y["plat"] in istemci]
            if not lst:
                continue
            cevaplar = yc.cevaplar_yaz(lst, self._yorum_turu(h), h.get("dil", "en"), ek=self._yorum_ek_not(h))
            if not cevaplar:
                continue          # yazıcı çalışmadı: sonra tekrar denenir
            kapali: set = set()
            son_c = son_cevaplar.setdefault(hesap, [])
            for y in lst:
                an = f"{y['plat']}:{y['id']}"
                c = cevaplar.get(str(y["id"]))
                if not c:
                    yapilan[an] = "atla"       # spam / hakaret / anlamsız: cevap yok
                    continue
                if c.lower() in son_c:
                    continue                   # aynı cevap yakın zamanda yazıldı: kopyala-yapıştır görünmesin, sonra
                son_c.append(c.lower())
                if y["plat"] in kapali:
                    continue
                ist = istemci[y["plat"]]
                hedef = y.get("ust_id") or y["id"]     # sohbetin devamı: aynı yorum dizisine (ana yoruma) yazılır
                try:
                    if y["plat"] == "instagram":
                        yeni_id = paylas.ig_cevapla(ist, hedef, c)
                    elif y["plat"] == "facebook":
                        yeni_id = paylas.fb_cevapla(ist, hedef, c)
                        try:
                            paylas.fb_begen(ist, y["id"])
                            ozet["begeni"] += 1
                        except Exception:  # noqa: BLE001
                            pass
                    elif y["plat"] == "threads":
                        yeni_id = paylas.th_cevapla(ist, hedef, c)
                    else:
                        yeni_id = ist.yorum_cevapla(hedef, c)
                except Exception as e:  # noqa: BLE001
                    m = str(e)
                    if y["plat"] in self.META:
                        self._meta_sinir_bak(e)
                    log.info("yorum cevabı gönderilemedi (%s %s): %s", hesap, y["plat"], m[:200])
                    hata_d[f"{hesap}:{y['plat']}"] = [time.time(), m[:160]]
                    ozet["hata"][f"{hesap}:{y['plat']}"] = m[:160]
                    kapali.add(y["plat"])
                    continue
                yapilan[an] = time.time()
                if yeni_id:
                    yapilan[f"{y['plat']}:{yeni_id}"] = "kendi"     # sohbette bizim cevabımız olduğu bilinsin
                ozet["cevap"] += 1
                log.info("💬 %s %s yorumuna cevap: %s → %s", hesap, y["plat"], y["metin"][:60], c)
                time.sleep(4)
        if len(yapilan) > 6000:
            yapilan = dict(sorted(yapilan.items(), key=lambda x: x[1] if isinstance(x[1], float) else 0)[-5000:])
        try:
            yol.write_text(json.dumps(yapilan), encoding="utf-8")
        except OSError:
            pass
        d = self._durum_oku()
        d["yorum_cevap_hata"] = hata_d
        d["yorum_son_cevaplar"] = {k: v[-60:] for k, v in son_cevaplar.items()}
        gun = zaman.now().date().isoformat()
        sy = d.setdefault("yorum_cevap_sayac", {})
        if sy.get("gun") != gun:
            sy.clear()
            sy["gun"] = gun
        sy["cevap"] = int(sy.get("cevap", 0)) + ozet["cevap"]
        sy["begeni"] = int(sy.get("begeni", 0)) + ozet["begeni"]
        sy["ilk"] = int(sy.get("ilk", 0)) + ozet["ilk"]
        self._durum_yaz(d)
        return ozet

    ISTEK_HABER = {
        "tr": ["İstediğin kapışma yayında 🔥 Profildeki en yeni videoya bak, tahminin tuttu mu?",
               "Söz verdiğimiz gibi: senin istediğin dövüş yayında ⚔️ En yeni videoda seni de etiketledik!",
               "Senin fikrinle yaptık 🙌 Kapışma yayında, en yeni videoda. Sıradakini de yaz!"],
        "en": ["Your matchup is live 🔥 Check the newest video on the profile, did you call the winner?",
               "As promised: the fight you asked for is up ⚔️ We tagged you in the newest video!",
               "Made it with your idea 🙌 It's live in the newest video. Drop the next one!"],
    }

    def _istek_haberleri(self, kayit: dict, hesaplar: dict, yapilan: dict, ozet: dict) -> None:
        """Yorumda istenen dövüş paylaşılınca isteyenin yorumuna 'istediğin kapışma yayında' cevabı (kişi görüldüğünü
        hisseder, videoyu izler ve paylaşır). Video bir platformda yayınlanınca bir kez; 3 günden eski istek atılır."""
        from . import paylas
        d = self._durum_oku()
        bekleyen: dict = d.get("istek_haber") or {}
        if not bekleyen:
            return
        degisti = False
        for hid, it in list(bekleyen.items()):
            if time.time() - float(it.get("t", 0)) > 3 * 86400:
                bekleyen.pop(hid, None)
                degisti = True
                continue
            if not (kayit.get(hid) or {}).get("kimlik"):
                continue                       # henüz hiçbir yerde yayınlanmadı
            an = f"{it['plat']}:{it['id']}:haber"
            h = hesaplar.get(it.get("hesap"))
            if an in yapilan or not h:
                bekleyen.pop(hid, None)
                degisti = True
                continue
            metin = random.choice(self.ISTEK_HABER["tr" if h.get("dil") == "tr" else "en"])
            try:
                if it["plat"] == "instagram":
                    paylas.ig_cevapla(paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{h['ad']}.json"),
                                      it["id"], metin)
                elif it["plat"] == "facebook":
                    paylas.fb_cevapla(paylas.Facebook(h["facebook_token"]), it["id"], metin)
                elif it["plat"] == "threads":
                    paylas.th_cevapla(paylas.Threads(h["threads_token"], self.kok / "threads" / f"{h['ad']}.json"),
                                      it["id"], metin)
                elif it["plat"] == "youtube":
                    paylas.YouTube(self._yt_istemci(h["ad"]), self.kok / "youtube" / f"{h['ad']}.json").yorum_cevapla(
                        it["id"], metin)
                else:
                    raise ValueError("platform yok")
                yapilan[an] = time.time()
                ozet["cevap"] = ozet.get("cevap", 0) + 1
                log.info("📣 %s: isteyene haber verildi (%s %s)", h["ad"], it["plat"], it.get("kim", ""))
            except Exception as e:  # noqa: BLE001
                log.info("isteyene haber verilemedi (%s %s): %r", h["ad"], it["plat"], e)
                it["deneme"] = int(it.get("deneme", 0)) + 1
                degisti = True
                if it["deneme"] < 3:
                    continue
            bekleyen.pop(hid, None)
            degisti = True
        if degisti:
            d = self._durum_oku()
            d["istek_haber"] = bekleyen
            self._durum_yaz(d)

    def _ilk_yorumlar(self, kayit: dict, hesaplar: dict, yapilan: dict, hata_d: dict, ozet: dict) -> None:
        """Yeni paylaşılan her videonun altına izleyiciyi konuşturan ilk yorum (yorum gelen video daha çok gösterilir).
        Videodan 10 dk - 2 gün sonra, her videoya bir kez. Bizim yorumumuza bot cevap vermez (kendi yorumu)."""
        from . import paylas, yorum_cevap as yc
        istemci: dict = {}
        metin_ob: dict = {}
        istek_kim = self._durum_oku().get("istek_kim") or {}
        n = 0
        for hid, r in sorted(kayit.items(), key=lambda x: -x[1].get("t", 0)):
            yas = time.time() - r.get("t", 0)
            if yas > 2 * 86400 or yas < 600:
                continue
            hesap = r.get("hesap", "")
            h = hesaplar.get(hesap)
            if not h:
                continue
            for plat, kimlik in (r.get("kimlik") or {}).items():
                an = f"ilk:{plat}:{kimlik}"
                if plat not in ("instagram", "facebook", "threads", "youtube") or not kimlik or an in yapilan:
                    continue
                if not re.fullmatch(r"[\w-]{5,}", str(kimlik)):
                    continue          # "paylaşıldı" gibi kimliği bilinmeyen paylaşım
                if self._yorum_bekle(hata_d.get(f"{hesap}:{plat}")):
                    continue
                if plat in self.META and self._meta_dinleniyor():
                    continue
                if hid not in metin_ob:      # aynı videonun bütün platformlarına aynı soru (tek yazdırma)
                    metin_ob[hid] = yc.ilk_yorum(self._yorum_turu(h), h.get("dil", "en"), konu=str(r.get("konu") or ""))
                    kim = str((istek_kim.get(hid) or {}).get("kim") or "")
                    if kim:      # izleyicinin isteğiyle yapılan video: isteyene teşekkür, başkaları da istek yazar
                        metin_ob[hid] = (f"Bu kapışmayı {kim} istedi 🙌 " if h.get("dil") == "tr"
                                         else f"{kim} asked for this one 🙌 ") + metin_ob[hid]
                metin = metin_ob[hid]
                try:
                    ist = istemci.get((hesap, plat))
                    if ist is None:
                        if plat == "instagram" and h.get("instagram_token"):
                            ist = paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{hesap}.json")
                        elif plat == "facebook" and h.get("facebook_token"):
                            ist = paylas.Facebook(h["facebook_token"])
                        elif plat == "threads" and h.get("threads_token"):
                            ist = paylas.Threads(h["threads_token"], self.kok / "threads" / f"{hesap}.json")
                        elif plat == "youtube":
                            ist = paylas.YouTube(self._yt_istemci(hesap), self.kok / "youtube" / f"{hesap}.json")
                        else:
                            continue
                        istemci[(hesap, plat)] = ist
                    if plat == "instagram":
                        yid = paylas.ig_yorum_yaz(ist, str(kimlik), metin)
                    elif plat == "facebook":
                        yid = paylas.fb_yorum_yaz(ist, str(kimlik), metin)
                    elif plat == "threads":
                        yid = paylas.th_cevapla(ist, str(kimlik), metin)
                    else:
                        yid = ist.yorum_yaz(str(kimlik), metin)
                except Exception as e:  # noqa: BLE001
                    if plat in self.META:
                        self._meta_sinir_bak(e)
                    log.info("ilk yorum yazılamadı (%s %s): %s", hesap, plat, str(e)[:200])
                    hata_d[f"{hesap}:{plat}"] = [time.time(), str(e)[:160]]
                    ozet["hata"][f"{hesap}:{plat}"] = str(e)[:160]
                    continue
                yapilan[an] = time.time()
                if yid:
                    yapilan[f"{plat}:{yid}"] = "kendi"     # kendi yorumumuza cevap yazılmasın
                ozet["ilk"] = ozet.get("ilk", 0) + 1
                n += 1
                time.sleep(4)
                if n >= 12:
                    return

    @staticmethod
    def _izin_hatasi(m: str) -> bool:
        m = str(m).lower()
        return any(x in m for x in ("permission", "(#10)", "(#200)", "(#3)", "scope", "insufficient", "403",
                                    "not authorized", "forbidden"))

    def _yorum_bekle(self, hata) -> bool:
        if not hata:
            return False
        sure = 12 * 3600 if self._izin_hatasi(hata[1] if len(hata) > 1 else "") else 3600
        return time.time() - float(hata[0]) < sure

    def _yorum_izin_mesaji(self, hata: dict) -> str:
        """Yorum yazma izni olmayan hesaplar için Yusuf'a TEK mesaj (aynı yer için 3 günde bir), ne yapacağı açıkça."""
        d = self._durum_oku()
        bil = d.setdefault("yorum_izin_bildirim", {})
        yeni = sorted(k for k, v in hata.items() if self._izin_hatasi(v) and time.time() - float(bil.get(k, 0)) > 3 * 86400)
        if not yeni:
            return ""
        for k in yeni:
            bil[k] = time.time()
        self._durum_yaz(d)
        adim = {"youtube": "YouTube: /bagla youtube {h} yaz, gelen bağlantıdan bir kez izin ver (yorum izni de gelir)",
                "instagram": "Instagram: yeni anahtar alırken yorum izinlerini de işaretle, sonra /bagla instagram {h} <anahtar>",
                "facebook": "Facebook: /bagla facebook ile sayfayı yeniden bağla, sayfa izinlerinin hepsine evet de",
                "threads": "Threads: /bagla threads ile yeniden bağla, yanıt yönetme iznine evet de"}
        satir = ["💬 Yorumlara cevap şu yerlere gidemiyor, çünkü bağlantıda yorum izni yok:"]
        for k in yeni:
            hsp, plat = k.split(":", 1)
            satir.append("• " + adim.get(plat, plat + ": yeniden bağla").format(h=hsp))
        satir.append("Diğer yerlerde cevaplar gidiyor; bunlar düzelince oralarda da kendiliğinden başlar.")
        return "\n".join(satir)

    def _yorum_cevap_durum(self) -> str:
        d = self._durum_oku()
        kapali = d.get("yorum_cevap_kapali")
        sy = d.get("yorum_cevap_sayac") or {}
        bugun = sy if sy.get("gun") == zaman.now().date().isoformat() else {}
        satir = [f"💬 Yorumlara otomatik cevap: {'KAPALI ⏸' if kapali else 'AÇIK ✅'}",
                 f"Bugün: {bugun.get('cevap', 0)} cevap, Facebook'ta {bugun.get('begeni', 0)} beğeni, "
                 f"{bugun.get('ilk', 0)} videoya ilk yorum (izleyiciye soru)",
                 "Kalp/beğeni: sadece Facebook'ta (Instagram, YouTube ve Threads yorum beğenmeye izin vermiyor)."]
        hata = {k: v for k, v in (d.get("yorum_cevap_hata") or {}).items() if time.time() - float(v[0]) < 24 * 3600}
        if hata:
            satir.append("\nCevap gidemeyen yerler (son 24 saat):")
            for k, v in sorted(hata.items()):
                m = str(v[1]).lower()
                neden = ("izin yok: /bagla ile yeniden bağlarken yorum yönetme iznini ver"
                         if any(x in m for x in ("permission", "(#10)", "(#200)", "scope", "insufficient", "403"))
                         else str(v[1])[:90])
                satir.append(f"   ⚠️ {k}: {neden}")
        satir.append("\nKapatmak: /yorumcevap kapat · Açmak: /yorumcevap ac · Hemen çalıştır: /yorumcevap simdi")
        return "\n".join(satir)

    def _kendi_yorum_bilgi(self) -> tuple[set, set]:
        """Bizim hesapların adları (Instagram/Threads kullanıcı adı, Facebook sayfa adı) ve botun kendi yazdığı
        yorumların kimlikleri: yorum raporunda 'yeni yorum' diye gösterilmesinler."""
        from . import paylas
        from .profil_bilgi import HESAP_PROFIL
        ad: set = set()
        for p_ in HESAP_PROFIL:
            for k in ("kullanici", "isim"):
                if p_.get(k):
                    ad.add(str(p_[k]).lstrip("@").strip().lower())
        for v in list(getattr(paylas, "_HESAP_OB", {}).values()):
            try:
                if v[1].get("kullanici"):
                    ad.add(str(v[1]["kullanici"]).lstrip("@").strip().lower())
            except Exception:  # noqa: BLE001
                pass
        for ist, _t in list(self.__dict__.get("_ist_istemci", {}).values()):
            b = getattr(ist, "_sayfa_bilgi", None) or {}
            if b.get("ad"):
                ad.add(str(b["ad"]).strip().lower())
        try:
            yapilan = json.loads((self.kok / "yorum_cevaplanan.json").read_text(encoding="utf-8"))
            ids = {k for k, v in yapilan.items() if v == "kendi"}
        except (OSError, ValueError, AttributeError):
            ids = set()
        ad.discard("")
        return ad, ids

    def _yorum_raporu(self, sadece_yeni: bool = True, gun: int = 3) -> str:
        """Son günlerde paylaşılan videolara gelen yorumlar: hangi hesap, hangi video, kim ne yazdı, kaç beğeni.
        sadece_yeni: daha önce bildirilenleri tekrar yazma (otomatik bildirim için). Yorum yoksa ''."""
        from .profil_bilgi import HESAP_PROFIL
        isimler = {p_["hesap"]: p_["isim"] for p_ in HESAP_PROFIL}
        ikon = {"instagram": "📸", "facebook": "📘", "threads": "🧵", "youtube": "▶️"}
        gorulen_yol = self.kok / "yorum_gorulen.json"
        try:
            gorulen = set(json.loads(gorulen_yol.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            gorulen = set()
        kayit = self.performans._oku()
        gruplar: dict = {}
        izinsiz: set = set()
        kendim, bizim_id = self._kendi_yorum_bilgi()
        for hid, r in sorted(kayit.items(), key=lambda x: -x[1].get("t", 0)):
            if time.time() - r.get("t", 0) > gun * 86400:
                continue
            hesap = r.get("hesap", "")
            for plat, kimlik in (r.get("kimlik") or {}).items():
                if not kimlik or plat not in ikon:
                    continue
                try:
                    yorumlar = self._yorum_cek(plat, str(kimlik), hesap)
                except Exception as e:  # noqa: BLE001
                    m = str(e).lower()
                    if any(x in m for x in ("permission", "(#10)", "(#200)", "scope", "not authorized", "403")):
                        izinsiz.add(plat)
                    log.debug("yorumlar alınamadı (%s %s): %r", plat, kimlik, e)
                    continue
                for y in yorumlar:
                    anahtar = f"{plat}:{y['id'] or y['kim'] + y['metin'][:30]}"
                    if not y["metin"] or (sadece_yeni and anahtar in gorulen):
                        continue
                    if (f"{plat}:{y['id']}" in bizim_id
                            or str(y.get("kim", "")).lstrip("@").strip().lower() in kendim):
                        continue          # botun kendi yazdığı yorum (izleyiciye soru / cevap): rapora girmez
                    gorulen.add(anahtar)
                    baslik = str(r.get("yayinci") or planmod.yayinci_adi(hid) or hid)
                    gruplar.setdefault((hesap, baslik), []).append((plat, y))
        try:
            gorulen_yol.write_text(json.dumps(sorted(gorulen)[-5000:]), encoding="utf-8")
        except OSError:
            pass
        if not gruplar:
            if sadece_yeni:
                return ""
            ek = ("\n\n(" + ", ".join(sorted(izinsiz)) + " yorumları okunamadı: bağlantıda yorum okuma izni yok, "
                  "/bagla ile yeniden bağlarken yorum iznini de ver)") if izinsiz else ""
            return f"💬 Son {gun} günde videolara yorum gelmemiş." + ek
        satir = ["💬 YENİ YORUMLAR" if sadece_yeni else f"💬 Son {gun} günün yorumları"]
        toplam = 0
        for (hesap, baslik), lst in gruplar.items():
            lst.sort(key=lambda x: -x[1]["begeni"])
            satir.append(f"\n🔹 {isimler.get(hesap, hesap)} — {baslik}")
            for plat, y in lst[:8]:
                beg = f"  ❤️ {y['begeni']}" if y["begeni"] else ""
                satir.append(f"   {ikon[plat]} {y['kim']}: “{y['metin'][:160]}”{beg}")
                toplam += 1
            if len(lst) > 8:
                satir.append(f"   … ve {len(lst) - 8} yorum daha")
        if izinsiz:
            satir.append("\n(" + ", ".join(sorted(izinsiz)) + " yorumları okunamadı: yorum okuma izni yok)")
        return "\n".join(satir)

    def _hesap_izlenme(self, kaydet: bool = False) -> str:
        """Her hesap, her platform: dün (ya da son rapordan beri) kaç izlenme geldi."""
        from .profil_bilgi import HESAP_PROFIL
        isimler = {p_["hesap"]: p_["isim"] for p_ in HESAP_PROFIL}
        return self.performans.hesap_raporu(isimler, kaydet=kaydet, gun=zaman.now().date().isoformat())

    def _paylasim_ozeti(self, gun, baslik: str) -> str:
        g = self.plan.gun_plani(gun)
        satir = [f"📊 {baslik} ({gun.strftime('%d.%m')}) paylaşılanlar"]
        n = 0
        for hesap, lst in sorted(g.items()):
            for it in lst:
                if it.get("durum") not in ("gonderildi", "paylasildi"):
                    continue
                n += 1
                pf = it.get("sonuclar") or (it.get("platformlar") if isinstance(it.get("platformlar"), dict) else {}) or {}

                def ik(p: str, e: str) -> str:
                    v = str(pf.get(p, ""))
                    return f"{e}{'✅' if v and not v.startswith('HATA') else '⚠️' if v.startswith('HATA') else '⏳'}"
                ekler = "".join(f" {ik(p, e)}" for p, e in (("facebook", "📘"), ("threads", "🧵")) if p in pf)
                satir.append(f"• {it['saat']} {planmod.yayinci_adi(it['hid'])} [{hesap}]  "
                             f"{ik('instagram', '📸')} {ik('youtube', '▶️')} {ik('tiktok', '🎵')}{ekler}")
        if not n:
            satir.append("— henüz yok")
        satir.append("\n📸 Instagram · ▶️ YouTube · 🎵 TikTok · 📘 Facebook · 🧵 Threads\n✅ paylaşıldı · ⏳ bekliyor · ⚠️ olmadı")
        return "\n".join(satir)

    def _chat_id_kaydet(self, cid: str) -> None:
        d = self._durum_oku()
        d["chat_id"] = cid
        self._durum_yaz(d)
        log.info("Telegram bağlandı (chat_id=%s)", cid)

    # ---------- kanal yönetimi ----------
    # ---------- elle eklenenler: config.yaml + Telegram'dan eklenenler (durum.json) ----------
    def _liste(self, platform: str) -> list[str]:
        kn = (self.cfg.get("kanallar") or {}).get(platform) or []
        tg = (self._durum_oku().get("ekli") or {}).get(platform) or []
        cikan = set((self._durum_oku().get("cikarilan") or {}).get(platform) or [])
        out = []
        for a in [str(x).strip() for x in list(kn) + list(tg) if x]:
            a = a if platform == "youtube" else a.lower()
            if a not in out and a not in cikan:
                out.append(a)
        return out

    def _yasaklar(self) -> set[str]:
        kn = (self.cfg.get("kanallar") or {}).get("yasakli") or []
        return {str(y).strip().lower().lstrip("@") for y in list(kn) + (self._durum_oku().get("yasakli") or [])}

    # ---------- hesaplar (TR / EN) ----------
    # arena serileri: ayrı hesaplar. ARENA1-3 İngilizce, ARENA4-5 Türkçe (aynı dövüşler, Türkçe yazı + Türkçe spiker)
    ARENA_HESAP = {"ARENA1": "top", "ARENA2": "ozel", "ARENA3": "gunluk", "ARENA4": "top", "ARENA5": "ozel",
                   "SATRANC_TR": "satranc", "SATRANC_EN": "satranc"}      # satranç bulmacası hesapları (dövüş değil)
    ARENA_DIL = {"ARENA4": "tr", "ARENA5": "tr", "SATRANC_TR": "tr"}
    # hikaye hesapları da "özel hesap" gibi davranır (GTA klibi almaz), seri adı "hikaye"
    HIKAYE_HESAP = {"HIKAYE_TR": "tr", "HIKAYE_EN": "en"}

    def _hesaplar(self, hepsi: bool = False, arena: bool = False) -> list[dict]:
        """GTA hesapları (TR/EN). arena=True: bağlanmış arena hesapları da; hepsi=True: kapalılar ve arena dahil hepsi.
        Arena hesapları GTA klibi ALMAZ; sadece kendi serisinin dövüş videolarını paylaşır."""
        tanim: dict[str, dict] = {}
        for h in ((self.cfg.get("hesaplar") or []) + [{"ad": "TR", "dil": "tr"}, {"ad": "EN", "dil": "en"}]
                  + [{"ad": a, "dil": self.ARENA_DIL.get(a, "en"), "arena": seri} for a, seri in self.ARENA_HESAP.items()]
                  + [{"ad": a, "dil": dl, "arena": "hikaye"} for a, dl in self.HIKAYE_HESAP.items()]):
            ad = str(h.get("ad", "")).upper()
            if ad and ad not in tanim:
                tanim[ad] = {"ad": ad, "dil": h.get("dil", "tr" if ad == "TR" else "en"), "imza": h.get("imza", ""),
                             # Telegram'dan /bagla ile girilen anahtar önce gelir
                             "instagram_token": str((self._durum_oku().get("ig_token") or {}).get(ad, ""))
                             or str(h.get("instagram_token") or "").strip(),
                             "youtube": bool(h.get("youtube", True)),
                             "facebook_token": str((self._durum_oku().get("fb_token") or {}).get(ad, "")),
                             "threads_token": str((self._durum_oku().get("th_token") or {}).get(ad, "")),
                             "arena": h.get("arena") or self.ARENA_HESAP.get(ad, "")
                             or ("hikaye" if ad in self.HIKAYE_HESAP else "")}
        d = self._durum_oku()
        kapali = set(d.get("hesap_kapali") or [])
        imza = d.get("imza") or {}
        out = []
        for ad, h in tanim.items():
            h["imza"] = imza.get(ad, imza.get("*", h["imza"]))
            if h["arena"] and not hepsi:
                bagli = (h["instagram_token"] or h["facebook_token"] or h["threads_token"]
                         or (self.kok / "youtube" / f"{ad}.json").exists())
                if not (arena and bagli):
                    continue
            if hepsi or ad not in kapali:
                out.append(h)
        return out

    def _hedef_hesaplar(self, kaynak_dil: str) -> list[dict]:
        """Türkçe yayın -> Türkçe hesap (Türkçe altyazı). Diğer HER yayın -> İngilizce hesap (İngilizce altyazı;
        yayıncı İngilizce konuşmuyorsa konuşması İngilizceye çevrilir)."""
        hesaplar = self._hesaplar()
        if not self.cfg.get("dil_yonlendirme", True) or len(hesaplar) <= 1:
            return hesaplar
        kaynak_dil = (kaynak_dil or "").lower()[:2]
        uyan = [h for h in hesaplar if h["dil"] == kaynak_dil]
        if uyan:
            return uyan
        en = [h for h in hesaplar if h["dil"] == "en"]
        return en or hesaplar[:1]

    VARSAYILAN_UST = {"tr": "{oyun}'NIN EN İYİ ANLARI", "en": "{oyun} MOMENTS YOU NEED TO SEE"}

    def _sayfa(self, h: dict) -> dict:
        """Tweet tarzı üst kısım: sayfa adı, @kullanıcı, büyük başlık, profil fotoğrafı (Telegram'dan ayarlanır)."""
        d = self._durum_oku().get("sayfa") or {}
        # /ad ya da /isim girilmediyse ekranda isim YOK (uydurma bir sayfa adı yazılmaz)
        ad = (d.get("ad") or {}).get(h["ad"]) or (d.get("ad") or {}).get("*") or \
            (h.get("imza") or "").lstrip("@")
        ust = (d.get("ust") or {}).get(h["ad"]) or (d.get("ust") or {}).get("*") or \
            self.VARSAYILAN_UST.get(h["dil"], self.VARSAYILAN_UST["en"]).format(oyun=OYUN.kisa.upper())
        profil = self.klasor / "profil.jpg"
        return {"ad": ad, "kullanici": h.get("imza") or "", "ust": ust, "tik": bool(d.get("tik", False)),
                "profil": profil.exists() and bool(ad),
                "profil_yol": profil if (profil.exists() and ad) else None}

    def _durum_yaz(self, d: dict) -> None:
        import os
        import threading
        if not hasattr(self, "_durum_kilit"):
            self._durum_kilit = threading.RLock()
        with self._durum_kilit:
            son = getattr(self, "_durum_son", None) or {}
            for k in self.KORUNAN_DURUM:          # önemli bir anahtar yanlışlıkla düşmesin
                if k not in d and k in son:
                    d[k] = son[k]
            metin = json.dumps(d, ensure_ascii=False, indent=1)
            gecici = self.durum_yolu.with_name(self.durum_yolu.name + ".tmp")
            gecici.write_text(metin, encoding="utf-8")
            for deneme in range(10):
                try:
                    os.replace(gecici, self.durum_yolu)      # tek hamlede: yarım dosya hiç görünmez
                    break
                except PermissionError:                     # Windows: o an başka biri okuyor
                    time.sleep(0.05 * (deneme + 1))
            else:
                self.durum_yolu.write_text(metin, encoding="utf-8")
            self._durum_son = dict(d)
            try:   # günde bir yedek
                yedek = self.durum_yolu.with_name(self.durum_yolu.name + ".yedek")
                if (not yedek.exists() or time.time() - yedek.stat().st_mtime > 86400) and d.get("chat_id"):
                    yedek.write_text(metin, encoding="utf-8")
            except OSError:
                pass

    def _adaylar_elle(self) -> list[kesif.Kanal]:
        return [k for k in (kesif.Kanal(p, a) for p in ("twitch", "kick") if self._platform_acik_mi(p)
                            for a in self._liste(p)) if k.anahtar not in self._yabanci]

    def _oto_acik_mi(self) -> bool:
        return bool(self._durum_oku().get("oto", self.oto_acik))

    def _platform_acik_mi(self, ad: str) -> bool:
        return bool((self._durum_oku().get("platform") or {}).get(ad, True))

    def _oyunlar(self) -> list[str]:
        k = self.kesifler.get("twitch") or self.kesifler.get("kick")
        return list(getattr(k, "oyunlar", None) or [OYUN.ad])

    def _oyun_metni(self) -> str:
        o = self._oyunlar()
        return "bütün (oyun fark etmez)" if o == ["*"] else " + ".join(OYUN.kisa if x == OYUN.ad else x for x in o)

    def _oyun_agirliklari(self, gun: int = 3) -> dict[str, dict[str, float]]:
        """Son `gun` günde TR / EN hesabında paylaşılan kliplerin oyunlara göre izlenmesi -> yayın payı.
        Oyunlar birbirine yakınsa (en büyüğü eşit payın 1.5 katından azsa) {} = normal (eşit) dağılım.
        Pay yumuşatılır: yarısı izlenmeden, yarısı eşit (ör. LoL %70 izlendiyse 10 yayının ~6'sı LoL)."""
        oyunlar = [o for o in self._oyunlar() if o != "*"]
        if len(oyunlar) < 2:
            return {}
        ob = self.__dict__.get("_oyun_ag_ob")
        if ob and time.time() - ob[0] < 3600 and ob[1] == oyunlar:
            return ob[2]
        sayi: dict[str, dict[str, int]] = {"tr": {}, "en": {}}
        for hid, r in self.performans._oku().items():
            dil = {"TR": "tr", "EN": "en"}.get(str(r.get("hesap")))
            if not dil or time.time() - float(r.get("t", 0)) > gun * 86400:
                continue
            yer = self._klip_yeri(hid)
            try:
                kat = json.loads((yer[1] / "bilgi.json").read_text(encoding="utf-8")).get("oyun", "") if yer else ""
            except (OSError, ValueError):
                kat = ""
            o = next((o for o in oyunlar if kat and kesif._oyun_esler(o, kat)), None)
            if o:
                sayi[dil][o] = sayi[dil].get(o, 0) + self.performans._toplam(r, "izlenme")
        out: dict[str, dict[str, float]] = {}
        n = len(oyunlar)
        for dil, s_ in sayi.items():
            top = sum(s_.values())
            if top < int(self.cfg.get("oyun_agirlik_en_az_izlenme", 1000)):
                continue   # yeterli veri yok: normal
            pay = {o: s_.get(o, 0) / top for o in oyunlar}
            if max(pay.values()) < 1.5 / n:
                continue   # oyunlar birbirine yakın: normal
            out[dil] = {o: 0.5 * p + 0.5 / n for o, p in pay.items()}
        self._oyun_ag_ob = (time.time(), oyunlar, out)
        if out:
            log.info("🎮 oyun payları (izlenmeye göre): %s", {d: {o: round(p, 2) for o, p in v.items()}
                                                              for d, v in out.items()})
        return out

    def _oyun_pay_metni(self) -> str:
        ag = self._oyun_agirliklari()
        if not ag:
            return ""
        satir = []
        for dil, v in ag.items():
            parca = " · ".join(f"{OYUN.kisa if o == OYUN.ad else o} %{round(p * 100)}"
                               for o, p in sorted(v.items(), key=lambda x: -x[1]))
            satir.append(f"{dil.upper()}: {parca}")
        return "🎮 Yayın payı (en çok izlenen oyuna daha çok yayın):\n" + "\n".join(satir)

    def _oyun_ayarla(self, arg: str) -> str:
        """/oyun lol · /oyun gta6, lol, valorant · /oyun hepsi · /oyun (şu anki)."""
        from .oyun import oyun_coz
        if not arg.strip():
            pay = self._oyun_pay_metni()
            return (f"🎮 Otomatik bulunan yayınlar: {self._oyun_metni()}\n" + (f"{pay}\n" if pay else "") + "\n"
                    "Değiştirmek için:\n/oyun lol\n/oyun gta6, lol, valorant\n/oyun hepsi  (oyun fark etmez, "
                    "en çok izlenenler)\n\nKısa adlar: gta6, gta5 (RP), lol, valo, cs2, mc, fortnite, sohbet, "
                    "pubg, apex, dota, warzone, fc, roblox, tarkov...\n"
                    "💡 Belli bir yayıncıyı her zaman izletmek için (oyun fark etmez): /ekle kick adinross")
        oyunlar = oyun_coz(arg)
        if not oyunlar:
            return "Anlayamadım. Örnek: /oyun lol"
        for k in self.kesifler.values():
            if hasattr(k, "ayarla"):
                k.ayarla(oyunlar)
        d = self._durum_oku()
        d["oyunlar"] = oyunlar
        self._durum_yaz(d)
        self.son_tarama = 0
        self._uyandir.set()
        return (f"✅ Artık otomatik bulunan yayınlar: {self._oyun_metni()}\n"
                "Şu an izlenenler yayın bitene kadar devam eder; yeni yer açıldıkça yeni oyunun yayınları girer.\n"
                "Videoların yazı / etiket / kapağında yayının gerçek oyunu yazar.")

    async def _tara(self, adet: int) -> list[tuple[kesif.Kanal, int]]:
        """Açık platformlarda şu an yayında olan GTA 6 yayınlarını bul (en çok izlenen önce)."""
        secili = {a: k for a, k in self.kesifler.items() if self._platform_acik_mi(a)
                  # YouTube araması GTA 6'ya göre: başka oyun seçildiyse YouTube'da otomatik arama yok
                  and not (a == "youtube" and OYUN.ad not in self._oyunlar())}
        out: list[tuple[kesif.Kanal, int]] = []
        async with httpx.AsyncClient(timeout=25, follow_redirects=True) as c:
            sonuclar = await asyncio.gather(*(k.bul(c, adet) for k in secili.values()), return_exceptions=True)
        sira: dict[str, int] = {}
        for ad, r in zip(secili, sonuclar):
            if isinstance(r, BaseException):
                log.warning("%s yayın bulma hatası: %r%s", ad, r,
                            " — config.yaml'a Twitch anahtarı girersen düzelir" if ad == "twitch" else "")
                continue
            log.info("%s: %d %s yayını bulundu", ad, len(r), self._oyun_metni())
            sira.update({k.anahtar: i for i, (k, _) in enumerate(r)})
            out += r
        if len(self._oyunlar()) > 1:
            # birden fazla oyun: her oyundan sırayla (büyük oyun listeyi tek başına doldurmasın)
            out.sort(key=lambda x: (sira.get(x[0].anahtar, 999), -x[1]))
            # klipleri en çok izlenen oyuna daha çok yayın (TR ve EN hesabı ayrı ayrı); oyunlar yakınsa eşit
            ag = self._oyun_agirliklari()
            if ag:
                tr = [x for x in out if x[0].dil == "tr"]
                diger = [x for x in out if x[0].dil != "tr"]
                tr = kesif.agirlikli_sirala(tr, ag.get("tr") or {}, lambda x: x[0].kategori)
                diger = kesif.agirlikli_sirala(diger, ag.get("en") or {}, lambda x: x[0].kategori)
                out = [x for ikili in itertools.zip_longest(tr, diger) for x in ikili if x is not None]
        else:
            # YouTube Shorts'larda klipleri patlayan yayıncılar öne (izleyici sayısı x 1.5'e kadar)
            out.sort(key=lambda x: -x[1] * (1 + 0.5 * min(1.0, self.trend.yayinci_puani(x[0].ad, x[0].gorunen))))
        self.son_bulunan, self.son_tarama = out, time.time()
        return out

    def _bildirim_acik(self) -> bool:
        d = self._durum_oku()
        return bool(d.get("bildirim", self.cfg.get("bildirimler", False)))

    async def _bildir(self, metin: str) -> None:
        """Kendiliğinden giden bilgi mesajları (açıldı, klip hazırlanıyor, stok raporu...).
        Varsayılan KAPALI: Telegram'a sadece videolar ve senin komutlarının cevapları gelir. /bildirim ac ile açılır."""
        if self._bildirim_acik():
            await self.bot.mesaj(metin)
        else:
            log.info("(Telegram'a yollanmadı, bildirimler kapalı) %s", metin.splitlines()[0][:120])

    def _yabanci_cevir(self) -> bool:
        """Başka dilde konuşan yayıncılar: altyazıyı İngilizceye çevirip kullan (True) ya da hiç alma (False)."""
        return bool(self.cfg.get("yabanci_dil_cevir", True))

    def _atlanan_diller(self) -> set[str]:
        """Hiç izlenmeyecek diller (varsayılan: Arapça)."""
        return {str(d).lower() for d in (self.cfg.get("atlanan_diller") or ["ar"])}

    def _dil_atla(self, dil: str) -> bool:
        dil = (dil or "").lower()[:2]
        if not dil:
            return False
        return dil in self._atlanan_diller() or (not self._yabanci_cevir() and dil not in self._izinli_diller())

    def _yabanciya_ekle(self, anahtar: str) -> None:
        """Bir daha izleme (program kapanıp açılsa da)."""
        self._yabanci.add(anahtar)
        d = self._durum_oku()
        d["atlanan_kanallar"] = sorted(set(d.get("atlanan_kanallar") or []) | {anahtar})[-500:]
        self._durum_yaz(d)

    def _izinli_diller(self) -> set[str]:
        return {str(d).lower() for d in (self.cfg.get("izin_verilen_diller") or [h["dil"] for h in self._hesaplar()])}

    async def _adaylar_oto(self, adet: int) -> list[tuple[kesif.Kanal, int]]:
        bulunan = await self._tara(adet)
        if not self._oto_acik_mi():
            return []
        # sadece hesap açtığın dillerdeki yayınlar (dili bilinmeyenler de alınır)
        diller = self._izinli_diller()
        bulunan = [x for x in bulunan if (not x[0].dil or x[0].dil in diller or not self._dil_atla(x[0].dil))
                   and x[0].dil not in self._atlanan_diller() and x[0].anahtar not in self._yabanci]
        uygun = [x for x in bulunan if x[1] >= self.en_az_izleyici]
        # dil kotası: ör. {tr: 8} -> en az 8 Türkçe yayın listenin başına (Türkçe hesap için malzeme)
        kota = {str(k).lower(): int(v) for k, v in (self.cfg.get("dil_kotasi") or {"tr": 8}).items()}
        once, sonra = [], []
        sayac: dict[str, int] = {}
        for k, izl in uygun:
            if k.dil in kota and sayac.get(k.dil, 0) < kota[k.dil]:
                once.append((k, izl))
                sayac[k.dil] = sayac.get(k.dil, 0) + 1
            else:
                sonra.append((k, izl))
        # Türkçe yayın kotası dolmadıysa küçük Türkçe yayınları da al; ama çok küçük yayın (chat'i 3-5 kişi) olmaz:
        # orada "komik an" sinyali güvenilmez, klipler zayıf çıkıyordu
        kucuk_sinir = int(self.cfg.get("kucuk_yayin_en_az_izleyici", 60))
        for k, izl in bulunan:
            if izl < kucuk_sinir:
                continue
            if k.dil in kota and sayac.get(k.dil, 0) < kota[k.dil] and (k, izl) not in once:
                once.append((k, izl))
                sayac[k.dil] = sayac.get(k.dil, 0) + 1
        return once + sonra

    async def _youtube_elle(self) -> list[kesif.Kanal]:
        hs = self._liste("youtube") if self._platform_acik_mi("youtube") else []
        sonuc = await asyncio.gather(*(asyncio.to_thread(kesif.youtube_kanal_canli, h) for h in hs))
        return [k for k in sonuc if k]

    def _aralik(self) -> float:
        """Kaç saatte bir paylaşım (varsayılan 3). 0 = eski usul günlük adet (/gunluk)."""
        try:
            return float(self._durum_oku().get("aralik", self.cfg.get("paylasim_araligi_saat", 5)))
        except (TypeError, ValueError):
            return 3.0

    # Sabit paylaşım saatleri (Türkiye saati). Araştırma: Reels sabah 08-10, öğle 12-14, akşam 19-21 en iyi;
    # oyun içeriği akşam 18-23 güçlü. EN hesabının izleyicisi ABD: ABD öğle-akşamı = TR 19:00-05:30.
    # Her saatin gideceği platformlar: Instagram günde 3 (en iyi saatler), YouTube 2, Facebook 4, Threads 3,
    # TikTok her saatte (elle). ig=Instagram fb=Facebook yt=YouTube th=Threads
    SABIT_SAATLER = {
        # HER HESAPTA GÜNDE 6 PAYLAŞIM (Türkiye saati). Her video o hesabın BÜTÜN platformlarına gider: Instagram +
        # Facebook + Threads + YouTube (aynı video). YouTube'un ücretsiz kotası Google projesi başına günde ~6 yükleme:
        # her hesabın kendi projesi olsun (client_secret_TR.json, client_secret_EN.json ...).
        "TR": [(s_, "ig fb th yt") for s_ in ("10:00", "14:00", "16:00", "18:30", "20:30", "22:30")],
        # EN: ABD izleyicisi (ABD doğu = Türkiye -8 saat): 15:00=07:00, 18:00=10:00, 20:00=12:00, 23:00=15:00,
        # 02:00=18:00, 04:30=20:30
        "EN": [(s_, "ig fb th yt") for s_ in ("15:00", "18:00", "20:00", "23:00", "02:00", "04:30")],
    }
    KISA = {"ig": "instagram", "fb": "facebook", "yt": "youtube", "th": "threads"}

    def _sabit_saatler(self) -> dict:
        """{hesap: [(HH:MM, [platformlar]), ...]} — /saatler ile görülür, config 'paylasim_saatleri' ile değişir."""
        if not self.cfg.get("sabit_saatler", True):
            return {}
        kaynak = self.cfg.get("paylasim_saatleri") or self.SABIT_SAATLER
        out = {}
        for h, lst in kaynak.items():
            out[str(h).upper()] = [(str(x[0]) if isinstance(x, (list, tuple)) else str(x.get("saat")),
                                    [self.KISA.get(k, k) for k in (x[1] if isinstance(x, (list, tuple))
                                                                   else x.get("platformlar", "")).split()])
                                   for x in lst]
        # arena hesapları: ısınma sınırına göre günde 1-2-3 saat (yeni hesap çok paylaşınca kısıtlanabiliyor)
        for h in self._hesaplar(arena=True):
            if h.get("arena") == "hikaye" and h["ad"] not in out:
                saatler = self._hikaye_saatleri(h["dil"])
                out[h["ad"]] = sorted((x, [self.KISA[k] for k in "ig fb th yt".split()]) for x in saatler)
                continue
            if h.get("arena") and h["ad"] not in out:
                n = self._arena_gunluk_adet(h["ad"])
                # hesaba özel Google projesi (client_secret_ARENA4.json) varsa kendi kotası var: her saatte YouTube'a da
                yt_hep = self._yt_istemci(h["ad"]).name != "client_secret.json"
                liste = self.ARENA_SAATLER.get(h["dil"], self.ARENA_SAATLER["en"])
                out[h["ad"]] = sorted((s, [self.KISA[k] for k in ("ig fb th yt" if yt_hep or s in self.ARENA_YT
                                                                   else "ig fb th").split()])
                                      for s in liste[:n])
        return out

    # Arena saatleri, öncelik sırasıyla (Türkiye saati): 02:00 = ABD doğu akşam 18:00, 20:30 = ABD öğle / TR akşam,
    # 15:00 = ABD sabahı / Avrupa akşamı, 23:00, 05:00, 18:00. Günde en çok 6, aralarında en az 2,5 saat.
    # Her gün AYNI saatlerde 4 paylaşım (Türkiye saati). Türkçe hesaplar Türkiye'nin en aktif saatlerinde,
    # İngilizce hesaplar ABD'nin (doğu) öğle-akşam saatlerinde: 20:00=ABD 12:00, 23:00=15:00, 02:00=18:00, 05:00=21:00
    ARENA_SAATLER = {"tr": ["10:30", "12:30", "15:30", "17:30", "19:30", "22:00"],
                     "en": ["14:30", "17:30", "20:00", "23:00", "02:00", "05:00"]}
    ARENA_YT = set(ARENA_SAATLER["tr"]) | set(ARENA_SAATLER["en"])
    # hikaye hesapları: aynı anda ilerleyen dizi sayısı kadar (6, istenirse 12) saat; her saatte bir dizinin bölümü
    HIKAYE_SAATLER = {"tr": ["10:00", "12:00", "13:00", "14:30", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00",
                             "22:00", "23:00"],
                      "en": ["14:00", "15:30", "17:00", "18:30", "20:00", "21:30", "23:00", "00:30", "02:00", "03:00",
                             "04:00", "05:30"]}

    def _hikaye_n(self) -> int:
        """Hikaye hesabında GÜNLÜK paylaşım sayısı (varsayılan 1: bilgisayar az yorulsun, Yusuf 20.12; /hikayesayi ile
        değişir)."""
        d = self._durum_oku()
        if not d.get("hikaye_azalt_v1"):     # bir kez: önceden /hikayesayi ile 6 yapılmışsa da 1'e iner
            d["hikaye_azalt_v1"] = True
            d["hikaye_n"], d["hikaye_max"] = 1, 3
            self._durum_yaz(d)
        try:
            return max(1, min(12, int(d.get("hikaye_n") or self.cfg.get("hikaye_dizi_sayisi", 1))))
        except (TypeError, ValueError):
            return 1

    def _hikaye_az_mi(self) -> bool:
        """Günde 1-2 PART: sadece öndeki dal, oylamadan sonra çizilir; havuz küçük (Blender az çalışır)."""
        return self._hikaye_n() <= 2

    HIKAYE_OY_BEKLE = 6        # az video modunda: PART paylaşıldıktan kaç saat sonra sıradaki (öndeki dal) çizilir
    HIKAYE_ARA_SAAT = 20       # aynı dizinin iki PART'ı arası en az bu kadar saat (≈1 gün)
    HIKAYE_ARA_YEDEK = 16      # saat boş kalmasın diye en kötü ihtimalle bu kadar

    def _hikaye_max(self) -> int:
        """Aynı anda yaşayan en fazla dizi (varsayılan 9). Günlük paylaşımdan az olamaz."""
        try:
            m = int(self._durum_oku().get("hikaye_max") or self.cfg.get("hikaye_max_dizi", 9))
        except (TypeError, ValueError):
            m = 9
        return max(self._hikaye_n(), min(18, m))

    def _hikaye_son_t(self, a: dict, kayit: dict | None = None) -> float:
        """Dizinin son PART'ının paylaşıldığı an (eski kayıtlarda sadece tarih var: o günün öğleni sayılır)."""
        try:
            if a.get("t"):
                return float(a["t"])
            r = ((kayit if kayit is not None else self.performans._oku()).get(a.get("klip") or "") or {})
            if r.get("t"):
                return float(r["t"])
            return zaman.fromisoformat(str(a.get("tarih")) + "T12:00:00").timestamp()
        except (TypeError, ValueError):
            return 0.0

    def _hikaye_izlenme(self, a: dict, kayit: dict) -> int:
        try:
            return int(self.performans._toplam(kayit.get(a.get("klip") or "") or {}, "izlenme"))
        except Exception:  # noqa: BLE001
            return 0

    def _hikaye_plan_metni(self) -> str:
        """/hikayesayi ve /havuz: hikaye dizilerinin durumu (Telegram'da okunaklı)."""
        from . import hikaye
        from .hikaye_yazar import bolum_no
        n, m = self._hikaye_n(), self._hikaye_max()
        d = self._durum_oku()
        kayit = self.performans._oku()
        bugun = zaman.now().date().isoformat()
        satir = [f"📖 HİKAYE PLANI — günde {n} PART, aynı anda en çok {m} dizi",
                 f"İlk gün {n} yeni dizi (PART 1). Sonraki günler: en uzun bekleyen ve en çok izlenen diziler devam "
                 f"eder, boş kalan yerlere yeni dizi gelir. Aynı dizinin iki PART'ı arası ≈1 gün."]
        for h in [x for x in self._hesaplar(arena=True) if x.get("arena") == "hikaye"]:
            st = (d.get("hikaye_havuz") or {}).get(h["ad"]) or {}
            aktif = st.get("aktif") or {}
            hazir = {(b.get("dizi"), b.get("bolum")) for _, b in self._hikaye_videolari(h["ad"])}
            g = st.get("gun") or {}
            bugun_giden = sum(1 for a in aktif.values() if a.get("tarih") == bugun)
            satir.append(f"\n[{h['ad']}] {len(aktif)}/{m} dizi · bugün {bugun_giden}/{n} PART gitti"
                         + (f" · bugünün yeni dizi kotası {g.get('yeni_kota')}" if g.get("tarih") == bugun else ""))
            if not aktif:
                satir.append("• henüz dizi yok (hazırlanıyor)")
            for hid, a in sorted(aktif.items(), key=lambda x: -len(x[1].get("yol") or [])):
                yol = a.get("yol") or []
                try:
                    ad_ = hikaye.baslik_yaz(str(hikaye.hikaye_oku(hid)["dizi"].get(h["dil"], hid)), h["dil"])
                except (OSError, ValueError, KeyError):
                    ad_ = hid
                if not yol:
                    durum = "🆕 PART 1 " + ("hazır ✅" if (hid, "1") in hazir else "çiziliyor ⏳")
                else:
                    sa = (time.time() - self._hikaye_son_t(a, kayit)) / 3600
                    izl = self._hikaye_izlenme(a, kayit)
                    nx = bolum_no(yol[-1]) + 1
                    hz = sorted(b_ for (h_, b_) in hazir if h_ == hid and bolum_no(b_) == nx)
                    ne_zaman = "az önce" if sa < 1 else f"{sa:.0f} sa önce" if sa < 48 else f"{sa / 24:.0f} gün önce"
                    durum = (f"PART {bolum_no(yol[-1])} · {ne_zaman} · 👁 {izl}"
                             + (f" · sıradaki {'/'.join(hz)} hazır ✅" if hz else f" · PART {nx} hazırlanıyor ⏳"))
                satir.append(f"• {ad_[:40]} — {durum}")
        return "\n".join(satir)

    def _hikaye_gun_kota(self, hesap: str) -> int:
        """Bugün kaç YENİ dizi (PART 1) başlasın. Günün ilk seçiminde bir kez hesaplanıp saklanır:
        ilk gün 6 yeni; sonra 9 dizi dolana kadar (9 - başlamış dizi) yeni, kalan saatler devam PART'ları."""
        bugun = zaman.now().date().isoformat()
        d = self._durum_oku()
        st = d.setdefault("hikaye_havuz", {}).setdefault(hesap, {"aktif": {}, "biten": []})
        g = st.get("gun") or {}
        if g.get("tarih") == bugun:
            return int(g.get("yeni_kota", 0))
        n, m = self._hikaye_n(), self._hikaye_max()
        aktif = st.get("aktif") or {}
        # bugün başlamış olanlar (program gün içinde yeniden açıldıysa) kotadan sayılır, "önceden başlamış" sayılmaz
        once = sum(1 for a in aktif.values() if a.get("yol") and not (len(a["yol"]) == 1 and a.get("tarih") == bugun))
        kota = max(0, min(n, m - once))
        st["gun"] = {"tarih": bugun, "yeni_kota": kota}
        self._durum_yaz(d)
        konsol.yaz(f"📅 {hesap} bugünkü hikaye planı: {kota} yeni dizi (PART 1) + {n - kota} devam PART'ı "
                   f"· {once}/{m} dizi sürüyor")
        return kota

    HIKAYE_TEK_SAAT = {"tr": "20:00", "en": "02:00"}   # günde tek PART: TR akşamı / ABD akşamı (TR 02:00 = ABD 19:00)

    def _hikaye_saatleri(self, dil: str) -> list[str]:
        lst = self.HIKAYE_SAATLER.get(dil, self.HIKAYE_SAATLER["en"])
        n = self._hikaye_n()
        if n == 1:
            return [self.HIKAYE_TEK_SAAT.get(dil, self.HIKAYE_TEK_SAAT["en"])]
        return sorted({lst[round(i * len(lst) / n) % len(lst)] for i in range(n)})

    def _arena_gunluk_adet(self, ad: str) -> int:
        """Yeni hesap ısınması: ilk 7 gün günde 3, sonra 'arena_gunluk' (varsayılan 6, en çok 6).
        Başlangıç günü, hesabın ilk görüldüğü gün olarak kaydedilir."""
        bugun = zaman.now().date()
        d = self._durum_oku()
        bas = (d.get("arena_baslangic") or {}).get(ad)
        if not bas:
            d.setdefault("arena_baslangic", {})[ad] = bugun.isoformat()
            self._durum_yaz(d)
            bas = bugun.isoformat()
        try:
            gun = (bugun - tarih.fromisoformat(bas)).days
        except ValueError:
            gun = 99
        tam = max(1, min(6, int(self.cfg.get("arena_gunluk", 6))))      # her gün sabit 6 video
        if not self.cfg.get("arena_isinma", False):
            return tam
        return min(tam, 3 if gun < 7 else tam)

    def _tam_otomatik(self) -> bool:
        """Saat gelince senin onayını beklemeden en iyi klibi kendisi paylaşsın mı? (varsayılan: evet)"""
        return bool(self._durum_oku().get("tam_otomatik", self.cfg.get("tam_otomatik", True)))

    def _en_iyi_aday(self, hesap: str, neden_dondur: bool = False):
        """Paylaşım saatinde bu hesap için "en güzel olduğuna inandığı" klip. Sadece en yüksek puana bakmaz:
        - kalite puanı (temel),
        - izlenmelerden öğrendiği: bu tarz klipler bu hesapta iyi gidiyor mu (öğrenci modeli),
        - yayıncının bu hesaptaki izlenme geçmişi, senin 😍 / ✅ / 👍 bastıkların,
        - çeşitlilik: aynı yayıncı art arda / gün içinde tekrar tekrar gitmesin (takipçi sıkılmasın),
        - tazelik: yeni anlar eskilerden önce, yayıncının konuştuğu (kancalı) klipler biraz önde.
        En az 'oto_en_dusuk_puan' (varsayılan 7.5) olmalı. O saat için yoksa saat boş geçmesin diye
        'oto_yedek_puan' (varsayılan 6.5) ve üstü en iyi klip gider."""
        if hesap in self.HIKAYE_HESAP and self._hikaye_havuz_acik():
            hid = self._hikaye_sec(hesap)
            if hid:
                return (hid, "hikaye havuzu: dizinin sıradaki bölümü (oylamayla seçilen dal)") if neden_dondur else hid
        adaylar = self._aday_listesi(hesap, float(self.cfg.get("oto_en_dusuk_puan", 7.5)))
        if not adaylar:
            adaylar = self._aday_listesi(hesap, float(self.cfg.get("oto_yedek_puan", 6.5)))
        if not adaylar:
            return ("", "") if neden_dondur else ""
        en = max(adaylar)
        return (en[1], f"{en[0]:.1f} — " + en[2]) if neden_dondur else en[1]

    def _aday_listesi(self, hesap: str, en_az: float, gecersiz: list | None = None) -> list[tuple[float, str, str]]:
        """Bu hesabın paylaşılabilir klipleri ve "ne kadar güzel" puanı. gecersiz listesi verilirse artık hiç
        paylaşılamayacak olanlar (bayat, eski sürüm, kısa, 🗑) oraya eklenir."""
        adaylar: list[tuple[float, str, str]] = []
        gecersiz = gecersiz if gecersiz is not None else []
        # bugün bu hesapta giden yayıncılar (çeşitlilik için)
        bugun = [it for it in (self.plan.gun_plani(datetime.now().date()).get(hesap) or [])
                 if it.get("hid") and it.get("durum") in ("gonderildi", "paylasildi")]
        bugun.sort(key=lambda it: it.get("saat", ""))
        giden = [planmod.yayinci_adi(it["hid"]) for it in bugun]
        yerler = [(k, True) for k in (self.klasor / "hazir" / hesap).glob("*")]
        yerler += [(k, False) for k in self._bekleyen(hesap)]
        kamera_kat = self.performans.kamera_carpani()   # kameralı düzenler kamerasızdan çok izleniyorsa
        for k, onayli in yerler:
            if not k.is_dir() or not list(k.glob("*.mp4")) or self.plan.planli_mi(k.name):
                continue
            try:
                b = json.loads((k / "bilgi.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if time.time() - k.stat().st_mtime > 3 * 86400:   # 3 günden eski anlar bayatlar
                gecersiz.append(k.name)
                continue
            p = float(b.get("puan", 0))
            # eski sürümlerin yaptığı klipler (mor altyazı, yarım/kısa, ara sahne...) artık paylaşılmaz;
            # 15 sn'den kısa klip de yarım gibi durur
            if not b.get("surum") or float(b.get("sure", 99)) < 18:
                gecersiz.append(k.name)
                continue
            if p < en_az and not (self.ogrenci.kayitlar.get(k.name) or {}).get("bayildi"):   # 😍 bastığın hep aday
                continue
            tur_ = str(b.get("tur") or b.get("yayinci") or "")
            if tur_ in URETIM_TURLERI and not self._uretim_acik(tur_):   # /uretim ile kapattığın tür paylaşılmaz
                continue
            if b.get("dizi") and b.get("havuz"):         # hikaye havuzu videoları sadece sırası gelince gider
                continue
            kayit = self.ogrenci.kayitlar.get(k.name) or {}
            karar = kayit.get("karar")
            if karar == "sil":
                gecersiz.append(k.name)
                continue
            yay = planmod.yayinci_adi(k.name)
            notlar = [f"puan {p:.1f}"]
            ol = self.ogrenci.olasilik(b.get("ozellikler") or kayit.get("oz") or {})
            if ol is not None:                                 # izlenmelerden öğrendiği tarz
                ek = round(3.0 * (ol - 0.5), 1)
                p += ek
                if abs(ek) >= 0.3:
                    notlar.append(f"izlenmelerden öğrendiğim {ek:+.1f}")
            if onayli or karar == "onay":
                p += 0.5
            c = self.performans.yayinci_carpani(yay)
            p *= c
            if abs(c - 1) >= 0.05:
                notlar.append(f"{yay} bu hesapta x{c:.2f}")
            if b.get("facecam") and kamera_kat != 1.0:
                p *= kamera_kat
                notlar.append(f"yayıncı kamerası x{kamera_kat:.2f}")
            fav = (self._durum_oku().get("favori") or {}).get(yay, 0)
            p *= min(1.2, 1 + 0.05 * fav)                     # 😍 bastığın yayıncılar öne
            tp = self.trend.yayinci_puani(yay, str(b.get("yayinci") or ""))
            if tp > 0:                                        # Shorts'larda şu an patlayan yayıncı
                p += min(0.6, 0.3 * tp)
                notlar.append(f"trend yayıncı +{min(0.6, 0.3 * tp):.1f}")
            if kayit.get("bayildi"):
                p += 2.0                                      # 😍 bastığın klip ilk gider
                notlar.append("😍")
            # çeşitlilik: aynı yayıncı art arda gitmesin, gün içinde de çok tekrar etmesin
            if giden and giden[-1] == yay:
                p -= 1.5
                notlar.append("az önce de bu yayıncı gitti")
            elif giden.count(yay):
                p -= 0.6 * giden.count(yay)
                notlar.append(f"bugün {giden.count(yay)} kez gitti")
            # tazelik: günde ~0.4 puan eskir
            p -= 0.4 * (time.time() - k.stat().st_mtime) / 86400
            # kanca: yayıncı konuşuyorsa (altyazılı, ilk saniyeden ilgi çeker) biraz önde
            if b.get("transkript"):
                p += 0.3
            adaylar.append((p, k.name, ", ".join(notlar)))
        return adaylar

    # ---------- HİKAYE HAVUZU ----------
    # Günde 6 PART (/hikayesayi), aynı anda en çok 9 dizi. İlk gün 6 yeni dizinin PART 1'i; ertesi gün en çok izlenen
    # 3 dizinin PART 2'si + 3 yeni PART 1; sonra 9 dizi dönüşümlü devam eder (en uzun bekleyen önce). Aynı dizinin iki
    # PART'ı arası ≈1 gün. Önceki PART'ın yorumlarındaki A/B oyları sayılır, kazanan dal paylaşılır. Üretim önce oylamada
    # öndeki dalı çizer, boş kalınca öbürünü (oylar son anda dönerse diye). Diziler 6-12 PART'ta biter.
    def _hikaye_havuz_acik(self) -> bool:
        return bool(self.cfg.get("hikaye_havuz", True))

    def _hikaye_oto_klasor(self) -> Path:
        from . import hikaye
        k = self.klasor / "hikaye_oto"
        if k not in hikaye.OTO_VERI:
            hikaye.OTO_VERI.append(k)
        return k

    def _hikaye_videolari(self, hesap: str) -> list[tuple[Path, dict]]:
        out = []
        for k in list(self._bekleyen(hesap)) + list((self.klasor / "hazir" / hesap).glob("*")):
            try:
                b = json.loads((k / "bilgi.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if b.get("dizi") and b.get("havuz") and list(k.glob("*.mp4")) and not self.plan.planli_mi(k.name):
                out.append((k, b))
        return out

    def _hikaye_yorumlari(self, hesap: str, klip: str) -> list[dict] | None:
        """Önceki PART'ın bütün platformlardaki yorumları (plat eklenmiş). Video silinmişse None."""
        yorumlar: list[dict] = []     # kalpler (yorum beğenisi) de oy sayılır
        for plat, kimlik in ((self.performans._oku().get(klip) or {}).get("kimlik") or {}).items():
            try:
                yorumlar += [dict(y, plat=plat) for y in self._yorum_cek(plat, str(kimlik), hesap)]
            except Exception as e:  # noqa: BLE001
                if "VIDEO_SILINMIS" in str(e):
                    return None
                log.debug("hikaye yorumları okunamadı (%s): %r", plat, e)
        return yorumlar

    def _hikaye_istek_kaydet(self, hesap: str, klip: str, yorumlar: list | None) -> None:
        """Oy olmayan yorumları (izleyicinin ne istediği, ne sevdiği) sakla: yazar yeni bölümde/dizide bunlara bakar."""
        from . import hikaye_yazar as hy
        try:
            ist = hy.istek_sec(yorumlar or [], 20)
            if not ist:
                return
            d = self._durum_oku()
            hid = (d.get("hikaye_klip_dizi") or {}).get(klip, "")
            lst = d.setdefault("hikaye_istek", {}).setdefault(hesap, [])
            var = {(x.get("m"), x.get("klip")) for x in lst}
            for m_, beg in ist:
                if (m_, klip) not in var:
                    lst.append({"m": m_, "begeni": beg, "klip": klip, "hid": hid, "t": time.time()})
            d["hikaye_istek"][hesap] = [x for x in lst if time.time() - x.get("t", 0) < 21 * 86400][-150:]
            self._durum_yaz(d)
        except Exception as e:  # noqa: BLE001
            log.debug("izleyici istekleri kaydedilemedi: %r", e)

    def _hikaye_istekleri(self, hesap: str, hid: str | None = None) -> list[str]:
        """Saklanan izleyici yorumları (en çok beğenilen önce). hid verilirse sadece o dizininkiler."""
        lst = (self._durum_oku().get("hikaye_istek") or {}).get(hesap) or []
        if hid is not None:
            lst = [x for x in lst if x.get("hid") == hid]
        lst = sorted(lst, key=lambda x: -int(x.get("begeni") or 0))
        return [str(x.get("m")) for x in lst[:25]]

    def _hikaye_dizi_izlenmeleri(self, hesap: str, en_az_saat: float = 20) -> dict[str, list[tuple[float, int]]]:
        """{dizi: [(paylaşım anı, izlenme), ...]} bu hesapta; sayıları oturmamış (en_az_saat'ten yeni) PART'lar hariç."""
        d = self._durum_oku()
        kd = d.get("hikaye_klip_dizi") or {}
        kayit = self.performans._oku()
        top: dict[str, list[tuple[float, int]]] = {}
        for klip, hid in kd.items():
            r = kayit.get(klip) or {}
            if r.get("hesap") not in (None, hesap) or not r.get("sayilar") or time.time() - r.get("t", 0) < en_az_saat * 3600:
                continue
            top.setdefault(hid, []).append((float(r.get("t", 0)), int(self.performans._toplam(r, "izlenme"))))
        for v in top.values():
            v.sort()
        return top

    def _hikaye_dizi_basarisi(self, hesap: str) -> tuple[list[str], list[str]]:
        """Bu hesabın dizileri, PART'larının ortalama izlenmesine göre: (en iyi 3 dizi, en kötü 3 dizi);
        her satırda dizinin adı, konusu, konu türü ve PART başına ortalama izlenme (yazar neyin tuttuğunu görsün)."""
        from . import hikaye
        ort = []
        for hid, v in self._hikaye_dizi_izlenmeleri(hesap).items():
            try:
                h_ = hikaye.hikaye_oku(hid)
            except (OSError, ValueError, KeyError):
                continue
            tur_ = f", topic type: {h_['konu_turu']}" if h_.get("konu_turu") else ""
            ort_ = sum(x for _, x in v) / len(v)
            ort.append((ort_, f"{h_['dizi'].get('en', hid)} ({str(h_.get('plan', ''))[:160]}{tur_}) "
                              f"— {ort_:,.0f} views per part over {len(v)} parts"))
        if len(ort) < 3:
            return [], []
        ort.sort()
        k = 3 if len(ort) >= 6 else max(1, len(ort) // 2)
        return [a for _, a in ort[-k:][::-1]], [a for _, a in ort[:k]]

    def _hikaye_tur_basarisi(self, hesap: str) -> list[str]:
        """Konu türlerine göre ortalama izlenme (aile, intikam, gizem...): en az 2 türde veri varsa, çoktan aza."""
        from . import hikaye
        tur: dict[str, list[float]] = {}
        for hid, v in self._hikaye_dizi_izlenmeleri(hesap).items():
            try:
                t = hikaye.hikaye_oku(hid).get("konu_turu")
            except (OSError, ValueError, KeyError):
                continue
            if t:
                tur.setdefault(t, []).append(sum(x for _, x in v) / len(v))
        if len(tur) < 2:
            return []
        sira = sorted(tur.items(), key=lambda x: -sum(x[1]) / len(x[1]))
        return [f"{t}: {sum(v) / len(v):,.0f} views per part ({len(v)} series)" for t, v in sira]

    def _hikaye_part_izlenme(self, hesap: str, hid: str) -> list[int]:
        """Bu dizinin paylaşılmış PART'larının izlenmesi, sırayla (sayıları oturmuş olanlar)."""
        return [x for _, x in (self._hikaye_dizi_izlenmeleri(hesap).get(hid) or [])]

    def _hikaye_onde(self, hesap: str, klip: str) -> str:
        """Üretim için: şu an önde olan şık ('A'/'B', eşitse ''). Yorumlar en çok 2 saatte bir okunur."""
        from . import hikaye
        ob = self.__dict__.setdefault("_oy_onbellek", {})
        v = ob.get((hesap, klip))
        if v and time.time() - v[0] < 2 * 3600:
            return v[1]
        y = self._hikaye_yorumlari(hesap, klip) if klip else []
        self._hikaye_istek_kaydet(hesap, klip, y)
        a, b = hikaye.oy_say(y or [])
        harf = "A" if a > b else "B" if b > a else ""
        ob[(hesap, klip)] = (time.time(), harf)
        return harf

    def _hikaye_oy(self, hesap: str, klip: str) -> tuple[str, str]:
        """Önceki bölümün bütün platformlardaki yorumlarından A/B oyu. Eşitse rastgele."""
        from . import hikaye
        yorumlar = self._hikaye_yorumlari(hesap, klip)
        if yorumlar is None:
            return "SIL", "önceki PART'ın videosu silinmiş"
        self._hikaye_istek_kaydet(hesap, klip, yorumlar)
        a, b = hikaye.oy_say(yorumlar)
        harf = "A" if a > b else "B" if b > a else random.choice("AB")
        self._oy_yorum = None
        self._oy_sonuc = (harf, round(100 * max(a, b) / (a + b)), a + b) if a != b else None
        if a != b:     # kazanan şıkkı seçen, en çok kalp alan yorum: sıradaki PART'ın başında gösterilir
            from . import yorum_karti as yk
            self._oy_yorum = yk.en_iyi_yorum(yorumlar, lambda m_: hikaye.oy_say([m_]) == ((1, 0) if harf == "A"
                                                                                       else (0, 1)))
        return harf, f"oylar A {a} · B {b}" + (" (eşit, kura)" if a == b else "")

    def _hikaye_dizi_birak(self, hesap: str, hid: str, neden: str) -> None:
        """Dizinin son videosu silinmiş vb.: diziyi havuzdan çıkar, yerine yeni dizi başlasın."""
        d = self._durum_oku()
        st = (d.get("hikaye_havuz") or {}).get(hesap) or {}
        if hid in (st.get("aktif") or {}):
            st["aktif"].pop(hid)
            st.setdefault("biten", []).append(hid)
            self._durum_yaz(d)
            konsol.yaz(f"🗑 {hesap}: '{hid}' {neden}, dizi bırakıldı (yerine yeni dizi gelecek)")

    def _oy_raporu(self) -> str:
        """/oylar: hikaye dizilerinin son paylaşılan PART'ına gelen yorumlar okunabiliyor mu, oylar kaç."""
        from . import hikaye
        from .hikaye_yazar import bolum_no
        ikon = {"instagram": "📸", "facebook": "📘", "threads": "🧵", "youtube": "▶️"}
        satir = ["🗳 HİKAYE OYLARI (yorumlar şimdi okundu)"]
        kayit = self.performans._oku()
        for h in [x for x in self._hesaplar(arena=True) if x.get("arena") == "hikaye"]:
            st = ((self._durum_oku().get("hikaye_havuz") or {}).get(h["ad"]) or {}).get("aktif") or {}
            satir.append(f"\n[{h['ad']}]")
            bos = True
            for hid, a in st.items():
                klip, yol = a.get("klip"), a.get("yol") or []
                if not klip or not yol:
                    continue
                bos = False
                try:
                    ad_ = hikaye.baslik_yaz(hikaye.hikaye_oku(hid)["dizi"].get(h["dil"], hid), h["dil"])
                except (OSError, ValueError, KeyError):
                    ad_ = hid
                kimlik = (kayit.get(klip) or {}).get("kimlik") or {}
                tum, parca, silinen = [], [], []
                for plat, k in kimlik.items():
                    if plat not in ikon:
                        continue
                    try:
                        y_ = list(self._yorum_cek(plat, str(k), h["ad"]))
                        tum += y_
                        kalp = sum(int(x.get("begeni") or 0) for x in y_)
                        parca.append(f"{ikon[plat]} {len(y_)} yorum" + (f", {kalp} ❤️" if kalp else ""))
                    except Exception as e:  # noqa: BLE001
                        m = str(e)
                        ml = m.lower()
                        if "video_silinmis" in ml:
                            silinen.append(plat)
                            parca.append(f"{ikon[plat]} 🗑 video silinmiş")
                            continue
                        if plat == "youtube" and ("insufficient" in ml or "scope" in ml or "permission" in ml):
                            parca.append(f"{ikon[plat]} ❌ okunamadı → /ytanahtar yaz  [{m[:160]}]")
                        elif plat == "youtube" and "disabled" in ml:
                            parca.append(f"{ikon[plat]} 💬 bu videoda yorumlar kapalı (YouTube Studio → video → "
                                         "Yorumlar: Açık)")
                        elif "quota" in ml:
                            parca.append(f"{ikon[plat]} ⏳ YouTube günlük okuma kotası doldu, yarın okunur")
                        elif plat != "youtube" and "access blocked" in m.lower():
                            parca.append(f"{ikon[plat]} ⏸ Meta engeli")
                        else:
                            parca.append(f"{ikon[plat]} ❌ okunamadı: {m[:90]}")
                if silinen and set(silinen) >= {p_ for p_ in kimlik if p_ in ikon and kimlik[p_]}:
                    self._hikaye_dizi_birak(h["ad"], hid, "videosu silinmiş")
                    satir.append(f"• {ad_}: 🗑 videosu silinmiş → dizi bırakıldı, yerine yeni dizi başlayacak")
                    continue
                a_, b_ = hikaye.oy_say(tum)
                satir.append(f"• {ad_} PART {bolum_no(yol[-1])}: A {a_} · B {b_}\n   "
                             + (" · ".join(parca) or "paylaşım kaydı yok (henüz bir platforma gitmemiş)"))
            if bos:
                satir.append("• henüz paylaşılmış PART yok")
        satir.append("\nOy = yorum + o yoruma gelen kalpler ('A' yorumu 5 kalp aldıysa A'ya 6 oy).\n"
                     "Sonraki PART paylaşılırken en çok oy alan (A/B) seçilir, eşitse kura.")
        return "\n".join(satir)

    def _hikaye_sec(self, hesap: str) -> str:
        """Paylaşım saati geldi: hangi dizinin hangi PART'ı gitsin.
        - Bugünün yeni dizi kotası (ilk gün 6, sonra 9 diziye tamamlayacak kadar) ile devam PART'ları sırayla karışık.
        - Aynı dizinin iki PART'ı arası en az ~20 saat (saat boş kalacaksa 16).
        - Devam sırası: en uzun bekleyen önce, sonra geride kalan (az PART'lı), sonra son PART'ı en çok izlenen.
        - Seçilen dizinin videosu hazır değilse sıradakine geçilir (saat boş geçmesin)."""
        d = self._durum_oku()
        aktif = (((d.get("hikaye_havuz") or {}).get(hesap) or {}).get("aktif") or {})
        if not aktif:
            return ""
        bugun = zaman.now().date().isoformat()
        simdi = time.time()
        kota = self._hikaye_gun_kota(hesap)
        yeni_b = sum(1 for a in aktif.values() if len(a.get("yol") or []) == 1 and a.get("tarih") == bugun)
        devam_b = sum(1 for a in aktif.values() if len(a.get("yol") or []) > 1 and a.get("tarih") == bugun)
        kayit = self.performans._oku()
        yeniler = [hid for hid, a in aktif.items() if not a.get("yol")]
        devam = []
        for hid, a in aktif.items():
            if not a.get("yol") or a.get("tarih") == bugun:
                continue
            saat = (simdi - self._hikaye_son_t(a, kayit)) / 3600
            if saat < self.HIKAYE_ARA_YEDEK:
                continue
            fazla_gun = int(max(0.0, saat - self.HIKAYE_ARA_SAAT) // 24)
            devam.append((saat < self.HIKAYE_ARA_SAAT, -fazla_gun, len(a["yol"]),
                          -self._hikaye_izlenme(a, kayit), hid))
        devam.sort()
        tam = [x[-1] for x in devam if not x[0]]
        erken = [x[-1] for x in devam if x[0]]
        if yeni_b < kota:
            sira = (yeniler + tam) if (yeni_b <= devam_b or not tam) else (tam + yeniler)
            sira += erken
        else:
            sira = tam + erken + yeniler      # kota doldu; hiç devam yoksa saat boş kalmasın diye yeni dizi
        videolar = self._hikaye_videolari(hesap)
        for hid in sira:
            a = dict(aktif.get(hid) or {})
            k = self._hikaye_bolum_sec(hesap, hid, a, videolar)
            if k:
                return k
        return ""

    def _hikaye_bolum_sec(self, hesap: str, hid: str, a: dict, videolar: list) -> str:
        """Bu dizinin sıradaki PART'ı hazırsa onu seç (dallıysa oylamaya göre), kartları ekle; klip adını döndür."""
        from . import hikaye
        from .hikaye_yazar import bolum_no
        yol = a.get("yol") or []
        n = bolum_no(yol[-1]) + 1 if yol else 1
        adaylar = [(k, b) for k, b in videolar if b.get("dizi") == hid and bolum_no(b.get("bolum", "")) == n]
        if not adaylar:
            return ""
        sec, oy_not = adaylar[0], ""
        # PART 1'de seçim yok (dizi yeni başlıyor): oy, yorum kartı, yüzde gösterilmez
        dalli = any(str(b.get("bolum", ""))[-1:] in ("A", "B") for _, b in adaylar)
        if dalli:
            harf, oy_not = self._hikaye_oy(hesap, a.get("klip", ""))
            if harf == "SIL":       # kullanıcı önceki bölümü silmiş: bu diziyi bırak, sıradakine geç
                for k, _ in adaylar:
                    shutil.rmtree(k, ignore_errors=True)
                self._hikaye_dizi_birak(hesap, hid, oy_not)
                return ""
            uygun = [x for x in adaylar if str(x[1].get("bolum", "")).endswith(harf)]
            if uygun:
                sec = uygun[0]
            elif getattr(self, "_oy_sonuc", None) is None:      # oylar eşit: hazır olan dal gider
                harf = str(sec[1].get("bolum", ""))[-1:]
                oy_not += f", hazır olan {harf} gitti"
            else:      # kazanan dalın videosu henüz çizilmedi: bu dizi sonraki saate kalır, üretim onu çizer
                self.__dict__.setdefault("_oy_onbellek", {})[(hesap, a.get("klip", ""))] = (time.time(), harf)
                konsol.yaz(f"⏳ {hesap}: '{sec[1].get('baslik', hid)}' için {harf} kazandı ({oy_not}) ama videosu "
                           "henüz hazır değil; şimdi çiziliyor, bu saate başka dizi gidiyor")
                return ""
            for k, _ in adaylar:
                if k != sec[0]:
                    shutil.rmtree(k, ignore_errors=True)
            y_ = getattr(self, "_oy_yorum", None)
            sonuc_ = getattr(self, "_oy_sonuc", None)
            mp4_ = next(iter(sec[0].glob("*.mp4")), None)
            dil_ = next((x.get("dil", "tr") for x in self._hesaplar(hepsi=True) if x["ad"] == hesap), "tr")
            if mp4_ and (y_ or sonuc_):
                # üstte "%55 oyla A seçildi" + seçenek, altta o şıkkı seçen en beğenilen yorum (ilk saniyeler)
                from . import yorum_karti as yk
                kartlar = []
                if sonuc_:
                    try:
                        onceki_b = hikaye.hikaye_oku(hid)["bolumler"].get(yol[-1]) or {} if yol else {}
                    except (OSError, ValueError, KeyError):
                        onceki_b = {}
                    k_ = harf.lower() + ("_en" if dil_ != "tr" and onceki_b.get(harf.lower() + "_en") else "")
                    kartlar.append((yk.sonuc_karti(harf, sonuc_[1], str(onceki_b.get(k_, "")), dil_, sonuc_[2]),
                                    0.3, 4.8, "ust"))
                if y_:
                    kartlar.append((yk.kart_ciz(y_.get("kim", "?"), y_.get("metin", ""),
                                                int(y_.get("begeni") or 0), dil_, y_.get("plat", "youtube"),
                                                "secim", harf), 0.9, 5.5, "alt"))
                try:
                    yk.videoya_ekle_cok(mp4_, kartlar)
                except Exception as e:  # noqa: BLE001
                    log.warning("hikaye oy kartı eklenemedi (video kartsız gidiyor): %r", e)
            if (y_ or sonuc_) and mp4_:
                kim_ = ("@" + str(y_.get("kim", "")).lstrip("@").replace(" ", "")) if y_ else ""
                try:
                    pm_ = json.loads((sec[0] / "aciklama.json").read_text(encoding="utf-8"))
                    yz_ = f" (%{sonuc_[1]} oy)" if sonuc_ and dil_ == "tr" else f" ({sonuc_[1]}%)" if sonuc_ else ""
                    ek_ = ((f"\n🗳 Siz seçtiniz: {harf}{yz_}!" + (f" Teşekkürler {kim_} 🙌" if kim_ else ""))
                           if dil_ == "tr" else
                           (f"\n🗳 You chose {harf}{yz_}!" + (f" Thanks {kim_} 🙌" if kim_ else "")))
                    for k_ in ("instagram", "youtube_aciklama"):
                        pm_[k_] = str(pm_.get(k_, "")).replace("\n", ek_ + "\n", 1)
                    pm_["tiktok"] = pm_["instagram"].replace("\n", " ")
                    (sec[0] / "aciklama.json").write_text(json.dumps(pm_, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
                except (OSError, ValueError):
                    pass
        bugun = zaman.now().date().isoformat()
        a.update(yol=yol + [sec[1]["bolum"]], klip=sec[0].name, tarih=bugun, t=time.time())
        d = self._durum_oku()
        kd = d.setdefault("hikaye_klip_dizi", {})        # hangi PART videosu hangi dizinin (dizi başarısı için)
        kd[sec[0].name] = hid
        if len(kd) > 600:
            for k_ in list(kd)[:-600]:
                kd.pop(k_)
        d.setdefault("hikaye_havuz", {}).setdefault(hesap, {"aktif": {}, "biten": []}).setdefault("aktif", {})[hid] = a
        self._durum_yaz(d)
        pn = bolum_no(sec[1]["bolum"])
        konsol.yaz(f"📖 {hesap}: '{sec[1].get('baslik', hid)}' PART {pn} sıraya alındı"
                   + (" — yeni dizi başlıyor" if pn == 1 else f" ({sec[1]['bolum']}, {oy_not})" if oy_not else ""))
        return sec[0].name

    async def _hikaye_uyar(self, anahtar: str, metin: str) -> None:
        d = self._durum_oku()
        # /kontrol için: hikaye videosunun çıkmamasının son nedeni (Telegram uyarısı günde bir kez gitse de)
        d["hikaye_son_sorun"] = {"saat": zaman.now().strftime("%d.%m %H:%M"), "metin": metin.split("\n")[0][:160]}
        self._durum_yaz(d)
        k = f"{zaman.now().date().isoformat()}|{anahtar}"
        if d.get("hikaye_havuz_uyari") == k:
            return
        d["hikaye_havuz_uyari"] = k
        self._durum_yaz(d)
        konsol.yaz("⚠️ " + metin.split("\n")[0])
        try:
            await self.bot.mesaj(metin)
        except Exception:  # noqa: BLE001
            pass

    async def _hikaye_video_yap(self, h: dict, hid: str, anahtar: str) -> bool:
        from . import hikaye
        if time.time() < getattr(self, "_gemini_bekle", 0):      # Gemini sesi bekleniyor (kota)
            return False
        if getattr(self, "_guncelleme_bekliyor", False):         # güncelleme sırada: yeni çizime başlama
            return False
        zd = zaman.now().strftime('%Y%m%d_%H%M%S')
        hid_k, i = f"{zd}_hikaye_{h['ad']}", 1
        while (self.klasor / "bekleyen" / hid_k).exists():
            hid_k, i = f"{zd}{i}_hikaye_{h['ad']}", i + 1
        klasor = self.klasor / "bekleyen" / hid_k
        klasor.mkdir(parents=True, exist_ok=True)
        kal_ = ""
        try:
            from . import hikaye3d
            if hikaye3d.kalite_oku() == "oto":
                kal_ = hikaye3d.oto_kalite(len(self._hikaye_videolari(h["ad"])))
        except Exception:  # noqa: BLE001
            pass
        konsol.yaz(f"🎬 {h['ad']}: hikaye videosu çiziliyor — {hid} PART {anahtar}"
                   + (f" (kalite: {kal_})" if kal_ else ""))
        hikaye.GEMINI_ZORUNLU[0] = bool(self.cfg.get("gemini_zorunlu", True))
        hikaye.GEMINI_KISA_SINIR[0] = int(self.cfg.get("arena_gemini_gunluk", 25))
        # A/B: videonun başında en çarpıcı anı gösteren kanca izlenmeyi artırıyor mu? (izlenmelerden öğrenir)
        kanca_ab = (self.performans.deney_sec("hikaye_kanca", ["1", "0"], en_az=6)
                    if self.cfg.get("ab_test", True) else "1")
        self._cizim_var = getattr(self, "_cizim_var", 0) + 1
        bas_ = time.time()
        self._cizim_su_an = {"hesap": h["ad"], "bolum": anahtar, "bas": bas_}    # /kontrol: ne çiziliyor, kaç dk'dır
        try:
            try:
                sonuc = await asyncio.to_thread(hikaye.bolum_video, hid, anahtar, klasor / f"{hid_k}.mp4", h["dil"],
                                                None, kanca_ab == "1")
            finally:
                self._cizim_var = max(0, self._cizim_var - 1)
                self._cizim_su_an = None
        except hikaye.GeminiSesYok as e:
            shutil.rmtree(klasor, ignore_errors=True)
            self._gemini_bekle = time.time() + 3600          # 1 saat sonra tekrar dene (kota gece sıfırlanır)
            await self._hikaye_uyar("gemini_kota", f"🎙 Gemini sesi şu an alınamıyor ({e}). Videolar Microsoft sesiyle "
                                                   "YAPILMIYOR (ses hep aynı kalsın diye); Gemini açılınca kendiliğinden "
                                                   "devam edecek. Ücretsiz kota genelde gece (TR ~10:00) sıfırlanır.")
            return False
        except Exception as e:  # noqa: BLE001
            log.exception("hikaye videosu yapılamadı (%s %s %s)", h["ad"], hid, anahtar)
            shutil.rmtree(klasor, ignore_errors=True)
            d = self._durum_oku()
            hata = d.setdefault("hikaye_hata", {})
            k_ = f"{h['ad']}|{hid}|{anahtar}"
            hata[k_] = int(hata.get(k_, 0)) + 1
            if hata[k_] >= 3:      # 3 kez olmadı: dizi bırakılır, yerine yenisi gelir (sonsuza kadar denemesin)
                st = (d.get("hikaye_havuz") or {}).get(h["ad"]) or {}
                if hid in (st.get("aktif") or {}):
                    st["aktif"].pop(hid)
                    st.setdefault("biten", []).append(hid)
                konsol.yaz(f"🗑 {h['ad']}: '{hid}' bölüm {anahtar} 3 kez yapılamadı, dizi bırakıldı (yerine yeni dizi gelecek)")
            self._durum_yaz(d)
            await self._hikaye_uyar(f"video_{hid}_{anahtar}", f"⚠️ {h['ad']}: hikaye videosu yapılamadı "
                                                             f"({hid} {anahtar}): {e!r}"[:300])
            return False
        ac_ = hikaye.aciklama(sonuc, h["dil"])
        yt_b = hikaye.yt_baslik(sonuc, h["dil"])
        pm = {"instagram": ac_, "tiktok": ac_.replace("\n", " "), "youtube_baslik": yt_b[:100], "youtube_aciklama": ac_}
        (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
        (klasor / "aciklama.txt").write_text(ac_, encoding="utf-8")
        (klasor / "bilgi.json").write_text(json.dumps({
            "yayinci": "hikaye", "platform": "hikaye", "hesap": h["ad"], "dil": h["dil"], "tur": "hikaye",
            "dizi": hid, "bolum": anahtar, "havuz": True, "baslik": sonuc["baslik"],
            "puan": float(self.cfg.get("hikaye_puan", 8.9)), "surum": SURUM, "sure": float(sonuc.get("sure", 60)),
            "neden": f"hikaye {hid} bölüm {anahtar}", "deney": {"hikaye_kanca": kanca_ab}},
            ensure_ascii=False, indent=1), encoding="utf-8")
        (klasor / ".gonderildi").write_text("havuz")      # her dalı Telegram'a yollama (günde onlarca olur)
        d_ = self._durum_oku()          # çizim süreleri: günde kaç hikaye videosu çıkabileceği buradan görünür
        d_["hikaye_sureler"] = (d_.get("hikaye_sureler") or [])[-9:] + [round((time.time() - bas_) / 60, 1)]
        try:
            from . import hikaye3d as _h3
            sc_ = dict(_h3.SON_CIZIM)
        except Exception:  # noqa: BLE001
            sc_ = {}
        d_["hikaye_asama"] = {"toplam": round((time.time() - bas_) / 60, 1), "cizim": round(sc_.get("sn", 0) / 60, 1),
                              "kare": int(sc_.get("kare", 0)), "cizilen": int(sc_.get("cizilen", 0)),
                              "video_sn": float(sonuc.get("sure", 0) or 0)}
        self._durum_yaz(d_)
        konsol.yaz(f"✅ {h['ad']}: hikaye videosu hazır — {sonuc['baslik']} bölüm {anahtar} ({sonuc.get('sure', 0):.0f} sn)")
        return True

    def _hikaye_agirlik(self, hesaplar: list[str]) -> dict[str, float]:
        """Hikaye hesaplarının izlenmeye göre çizim payı: en çok izlenen 1.0, öteki oranı kadar (en az 0.25).
        Veri azsa hepsi 1.0 (eşit)."""
        ort = {h: self.performans.hesap_ortalamasi(h) for h in hesaplar}
        if len(hesaplar) < 2 or any(v is None for v in ort.values()):
            return {h: 1.0 for h in hesaplar}
        en = max(max(ort.values()), 1.0)
        return {h: max(0.25, v / en) for h, v in ort.items()}

    async def _hikaye_havuz_adim(self) -> bool:
        """Bir iş yapar (yeni dizi kur / bölüm yaz / video çiz). Yapacak iş yoksa False.
        Sıra: 1) yarının PART 1'leri için yeni dizi, 2) PART 1 videoları ve oylamada ÖNDE olan dal,
        3) boş vakitte öbür dal (oylar son anda dönerse hazır olsun). Böylece Blender iki kat az yorulur."""
        from . import hikaye, hikaye_yazar as hy
        oto = self._hikaye_oto_klasor()
        n_gun, m_dizi = self._hikaye_n(), self._hikaye_max()
        hik = [h for h in self._hesaplar(arena=True) if h.get("arena") == "hikaye"]
        agirlik = self._hikaye_agirlik([h["ad"] for h in hik])
        # videosu az olan hesap önce; çok izlenen hesap (ör. HIKAYE_TR) çizimde öne geçer
        hik.sort(key=lambda h: len(self._hikaye_videolari(h["ad"])) / agirlik.get(h["ad"], 1.0))
        bugun = zaman.now().date().isoformat()
        # --- bitmiş / bozuk dizileri temizle, gerekirse yeni dizi kur ---
        for h in hik:
            hesap = h["ad"]
            d = self._durum_oku()
            st = d.setdefault("hikaye_havuz", {}).setdefault(hesap, {"aktif": {}, "biten": []})
            st.setdefault("aktif", {})
            st.setdefault("biten", [])
            degisti = False
            for hid, a in list(st["aktif"].items()):
                if not self._kafa_mi(hid):
                    st["aktif"].pop(hid)
                    st["biten"].append(hid)
                    degisti = True
                    konsol.yaz(f"🗑 {hesap}: '{hid}' eski (resimli) dizi, otomatik havuzdan çıkarıldı")
                    continue
                try:
                    bl = hikaye.hikaye_oku(hid)["bolumler"]
                except (OSError, ValueError, KeyError):
                    st["aktif"].pop(hid)
                    degisti = True
                    continue
                yol = a.get("yol") or []
                if yol and a.get("tarih") != bugun and (
                        (bl.get(yol[-1]) or {}).get("son") or hy.bolum_no(yol[-1]) >= 12):
                    st["aktif"].pop(hid)
                    st["biten"].append(hid)
                    degisti = True
                    konsol.yaz(f"🏁 {hesap}: '{hid}' dizisi bitti ({len(yol)} PART). Yerine yeni dizi başlayacak.")
            if self._hikaye_az_mi() and len(st["aktif"]) > m_dizi:
                # az video modu: en çok izlenen diziler sürer, ötekiler bırakılır (her dizi düzenli devam etsin)
                kayit_ = self.performans._oku()
                sirali = sorted(st["aktif"].items(), key=lambda x: (-self._hikaye_izlenme(x[1], kayit_),
                                                                     -len(x[1].get("yol") or [])))
                for hid, _a in sirali[m_dizi:]:
                    st["aktif"].pop(hid)
                    st["biten"].append(hid)
                    konsol.yaz(f"⏸ {hesap}: '{hid}' dizisi bırakıldı (günde {n_gun} PART modunda en çok izlenen "
                               f"{m_dizi} dizi sürüyor)")
                degisti = True
            if degisti:
                self._durum_yaz(d)
            baslamamis = sum(1 for a in st["aktif"].values() if not a.get("yol"))
            if len(st["aktif"]) >= m_dizi or baslamamis >= n_gun:
                continue
            kullanilan = st["biten"] + list(st["aktif"])
            el = next((x for x in hikaye.hikayeler() if self._kafa_mi(x)
                       and not any(u == f"{x}_{hesap.lower()}" for u in kullanilan)), None)
            try:
                if el:
                    hid = hy.kopyala(oto, el, hesap)
                else:
                    if not hy.acik():
                        await self._hikaye_uyar("anahtar", "📖 Yeni hikaye dizisi yazmak için Gemini anahtarı lazım "
                                                "(ücretsiz). Telegram'a yaz: /sesanahtar <anahtar>")
                        continue
                    basliklar = []
                    for u in kullanilan:
                        try:
                            basliklar.append(hikaye.hikaye_oku(u)["dizi"].get("en", u))
                        except (OSError, ValueError, KeyError):
                            pass
                    konsol.yaz(f"✍️ {hesap}: yeni hikaye dizisi yazılıyor...")
                    iyi_, kotu_ = self._hikaye_dizi_basarisi(hesap)
                    ist_ = self._hikaye_istekleri(hesap)
                    tur_ = self._hikaye_tur_basarisi(hesap)
                    ek_ = [ist_, iyi_, kotu_] if (ist_ or iyi_ or kotu_) else []
                    hid = await asyncio.to_thread(hy.dizi_baslat, oto, hesap, basliklar, *ek_,
                                                  **({"turler": tur_} if tur_ else {}))
            except Exception as e:  # noqa: BLE001
                log.exception("yeni hikaye dizisi kurulamadı")
                await self._hikaye_uyar("dizi", f"📖 {hesap}: yeni hikaye dizisi yazılamadı: {e}"[:300])
                continue
            d = self._durum_oku()
            d.setdefault("hikaye_havuz", {}).setdefault(hesap, {"aktif": {}, "biten": []}).setdefault(
                "aktif", {})[hid] = {"yol": [], "klip": "", "tarih": ""}
            self._durum_yaz(d)
            try:
                ad_ = hikaye.hikaye_oku(hid)["dizi"].get(h["dil"], hid)
            except (OSError, ValueError, KeyError):
                ad_ = hid
            konsol.yaz(f"📖 {hesap}: yeni dizi hazırlandı — {hikaye.baslik_yaz(str(ad_), h['dil'])}  "
                       f"({len(st['aktif']) + 1}/{m_dizi} dizi)")
            return True
        # --- yapılacak bölümler: öncelik sırasıyla ---
        gorevler = []      # (öncelik, PART sayısı, hesap sırası, h, hid, yol, anahtar)
        simdi = time.time()
        kayit = self.performans._oku()
        for sira_, h in enumerate(hik):
            hesap = h["ad"]
            st = ((self._durum_oku().get("hikaye_havuz") or {}).get(hesap) or {})
            videolar = self._hikaye_videolari(hesap)
            az = self._hikaye_az_mi()
            if len(videolar) >= ((n_gun + 1) if az else (2 * m_dizi + n_gun)):   # havuz dolu: bu hesapta üretim durur
                continue
            for hid, a in (st.get("aktif") or {}).items():
                yol = a.get("yol") or []
                try:
                    bl = hikaye.hikaye_oku(hid)["bolumler"]
                except (OSError, ValueError, KeyError):
                    continue
                if not yol:
                    gorevler.append((0, 0, sira_, h, hid, yol, "1"))
                    continue
                n = hy.bolum_no(yol[-1]) + 1
                if str(n) in bl:
                    gorevler.append((1, len(yol), sira_, h, hid, yol, str(n)))
                    continue
                # oylamayı beklemeden İKİ dalı da hemen çiz: o an öndeki önce, sonra öteki. Bölüm ~20 saat sonra
                # paylaşılır; hangisi kazanırsa o hazır bekler (kalite düşürmeden, saat boş kalmadan)
                try:
                    onde = await asyncio.to_thread(self._hikaye_onde, hesap, a.get("klip", ""))
                except Exception:  # noqa: BLE001
                    onde = ""
                ilk = onde or "A"
                if az and simdi - self._hikaye_son_t(a, kayit) < self.HIKAYE_OY_BEKLE * 3600:
                    continue        # az video modu: oylar birikince yalnız kazanan dal çizilir (iki dal çizilmez)
                gorevler.append((1, len(yol), sira_, h, hid, yol, f"{n}{ilk}"))
                if az:
                    continue
                if agirlik.get(hesap, 1.0) >= 0.5:   # az izlenen hesapta yedek dal çizilmez: Blender vakti iyi gidene
                    gorevler.append((2, len(yol), sira_, h, hid, yol, f"{n}{'B' if ilk == 'A' else 'A'}"))
        gorevler.sort(key=lambda g: g[:3])
        hazir = {h["ad"]: {(b.get("dizi"), b.get("bolum")) for _, b in self._hikaye_videolari(h["ad"])} for h in hik}
        denenen = set()
        for _, _, _, h, hid, yol, anahtar in gorevler:
            hesap = h["ad"]
            if (hid, anahtar) in hazir.get(hesap, set()) or (hesap, hid) in denenen:
                continue
            try:
                bl = hikaye.hikaye_oku(hid)["bolumler"]
            except (OSError, ValueError, KeyError):
                continue
            if anahtar not in bl:
                if not hy.acik():
                    await self._hikaye_uyar("anahtar", "📖 Hikayelerin yeni bölümlerini yazmak için Gemini "
                                            "anahtarı lazım (ücretsiz). Telegram'a yaz: /sesanahtar <anahtar>")
                    denenen.add((hesap, hid))
                    continue
                konsol.yaz(f"✍️ {hesap}: {hid} PART {anahtar} yazılıyor...")
                try:
                    ist_ = self._hikaye_istekleri(hesap, hid)
                    izl_ = self._hikaye_part_izlenme(hesap, hid)
                    await asyncio.to_thread(hy.bolum_yaz, oto, hid, yol, anahtar, *([ist_] if ist_ else []),
                                            **({"izlenme": izl_} if izl_ else {}))
                except Exception as e:  # noqa: BLE001
                    log.exception("hikaye bölümü yazılamadı")
                    await self._hikaye_uyar(f"yaz_{hid}", f"📖 {hesap}: {hid} PART {anahtar} yazılamadı: {e}"[:300])
                    denenen.add((hesap, hid))
                    continue
                return True
            if await self._hikaye_video_yap(h, hid, anahtar):
                return True
            denenen.add((hesap, hid))      # bu dizi şimdi olmadı: sıradaki denensin (biri ötekini kilitlemesin)
        return False

    @staticmethod
    def _ses_anahtar_durumu() -> str:
        """Kayıtlı Gemini ses anahtarları (gizli: sadece son 4 harf) ve bugünkü durumları."""
        from . import hikaye
        ks = hikaye.gemini_anahtarlari()
        if not ks:
            return "🔑 Kayıtlı Gemini ses anahtarı yok."
        D = hikaye._GEMINI_DURUM
        gun = hikaye._gemini_gun()
        satir = [f"🔑 Kayıtlı Gemini ses anahtarı: {len(ks)}"]
        for i, a in enumerate(ks, 1):
            biten = sum(1 for m in hikaye.GEMINI_MODELLER if D["biten"].get(f"{a[-8:]}|{m}") == gun)
            if (D.get("kotu") or {}).get(a, 0) > time.time():
                dur = "❌ Google kabul etmedi (anahtar yanlış ya da silinmiş olabilir)"
            elif biten >= len(hikaye.GEMINI_MODELLER):
                dur = "⏳ bugünkü ücretsiz kotası bitti (yarın açılır)"
            elif biten:
                dur = f"✅ çalışıyor ({len(hikaye.GEMINI_MODELLER) - biten} ses modeli daha açık)"
            else:
                dur = "✅ çalışıyor"
            satir.append(f"{i}) …{a[-4:]} — {dur}")
        su_an = hikaye.gemini_anahtari()
        if su_an:
            satir.append(f"Şu an kullanılan: …{su_an[-4:]}")
        k = D.get("kapali")
        if k and k is not True and time.time() < float(k):
            satir.append(f"⏸ Bütün anahtarlar dolu: {int((float(k) - time.time()) // 60) + 1} dk sonra tekrar denenecek")
        sy = hikaye.gemini_sayac()
        satir += ["", "📊 Bugün okunan sesler:",
                  f"• Hikaye: {sy.get('hikaye', 0)}",
                  f"• Arena spikeri: {sy.get('arena', 0)} / {hikaye.GEMINI_KISA_SINIR[0]} (sınır, hikayelere kota kalsın)",
                  f"• Önbellekten (kota harcamadı): {sy.get('onbellek', 0)}",
                  f"• Olmadı (kota/hata): {sy.get('olmadi', 0)}"]
        if D.get("hata"):
            satir.append(f"Son hata: {D['hata'][:120]}")
        satir.append("🔄 Ücretsiz kota her gün Türkiye saatiyle 11:00'de yenilenir.")
        return "\n".join(satir)

    @staticmethod
    def _kafa_mi(hid: str) -> bool:
        """Otomatik havuza sadece kodla çizilen (3D/koca kafa) diziler girer; eski resimli diziler girmez."""
        from . import hikaye
        try:
            return hikaye.hikaye_oku(hid).get("tarz") == "kafa"
        except (OSError, ValueError):
            return False

    async def hikaye_havuz_dongu(self) -> None:
        """Yapacak iş kalmayana kadar hikaye havuzunu doldurur (planci 10 dakikada bir başlatır)."""
        while True:
            try:
                if not await self._hikaye_havuz_adim():
                    return
            except Exception:  # noqa: BLE001
                log.exception("hikaye havuzu hatası")
                return

    def _konsol_ozeti(self) -> str:
        """10 dakikada bir siyah pencereye yazılan tek satırlık özet."""
        bugun = self.plan.gun_plani(zaman.now().date())
        hazir, giden = [], []
        for h in self._hesaplar(arena=True):
            ad = h["ad"]
            n = len([k for k in list(self._bekleyen(ad)) + list((self.klasor / "hazir" / ad).glob("*"))
                     if k.is_dir() and not self.plan.planli_mi(k.name)])
            hazir.append(f"{ad} {n}")
            lst = bugun.get(ad) or []
            if lst:
                giden.append(f"{ad} {sum(1 for x in lst if x.get('durum') in ('gonderildi', 'paylasildi'))}/{len(lst)}")
        isl = self.sayac.get("isleniyor", 0) + self.kuyruk.qsize()
        return (f"📊 👀 {len(self.izleyiciler)} yayın izleniyor · ⚙️ {isl} video hazırlanıyor · "
                f"📦 hazır: {', '.join(hazir) or '-'} · 📤 bugün: {', '.join(giden) or '-'}")

    def _yayin_oyunu(self, kanal) -> dict:
        """Yayının şu anki kategorisi (10 dk önbellek) -> oyun.yayin_oyunu: {"kisa", "etiket", "ana"}."""
        from .oyun import yayin_oyunu
        ob = self.__dict__.setdefault("_kategori_ob", {})
        kat, t = ob.get(kanal.anahtar, ("", 0.0))
        if time.time() - t > 600:
            kat = kesif.kategori_bul(kanal)
            ob[kanal.anahtar] = (kat, time.time())
            if kat:
                log.info("🎮 %s şu an: %s", kanal.anahtar, kat)
        kat = kat or getattr(kanal, "kategori", "")
        return {**yayin_oyunu(kat), "kategori": kat or (OYUN.ad if not getattr(kanal, "kategori", "") else "")}

    def _kalan_saat(self, hesap: str) -> int:
        """Bugün bu hesap için videosu henüz seçilmemiş paylaşım saati sayısı (saati geçmiş ama video beklenenler dahil)."""
        simdi = zaman.now()
        return sum(1 for it in (self.plan.gun_plani(simdi.date()).get(hesap) or [])
                   if it.get("durum") == "bekliyor" and not it.get("hid"))

    ARENA_ISIM = {"ARENA1": "Toplar EN", "ARENA2": "Heroes EN", "ARENA3": "Meslekler EN", "ARENA4": "Toplar TR",
                  "ARENA5": "Kahramanlar TR", "SATRANC_TR": "Satranç TR", "SATRANC_EN": "Satranç EN"}

    def _gunluk_kontrol(self, dun: bool = False) -> str:
        """/kontrol: bugün her hesap her platformda kaç paylaşım yaptı (hedef 6/6), eksikse neden.
        /kontrol dun: dünün tamamı (gece yarısından hemen sonra bugünün planı daha boştur)."""
        bugun = zaman.now().date() - timedelta(days=1 if dun else 0)
        plan = self.plan.gun_plani(bugun)
        su_an = "23:59" if dun else zaman.now().strftime("%H:%M")
        PL = (("instagram", "📸"), ("facebook", "📘"), ("threads", "🧵"), ("youtube", "▶️"))
        satir = [f"✅ GÜNLÜK KONTROL ({bugun.strftime('%d.%m')}, saat {su_an}) — hedef her hesapta 6/6\n"]
        yt_ortak = []
        for h in self._hesaplar(arena=True):
            ad = h["ad"]
            lst = plan.get(ad) or []
            giden = [it for it in lst if it.get("durum") in ("gonderildi", "paylasildi")]
            bos = [it["saat"] for it in lst if it.get("durum") == "bos"]
            bekleyen = [it["saat"] for it in lst if it.get("durum") == "bekliyor" and it.get("saat", "") <= su_an]
            gelecek = sum(1 for it in lst if it.get("durum") == "bekliyor" and it.get("saat", "") > su_an)
            bag = {"instagram": h["instagram_token"], "facebook": h["facebook_token"], "threads": h["threads_token"],
                   "youtube": (self.kok / "youtube" / f"{ad}.json").exists()}
            parca = []
            for p_, ik in PL:
                if not bag[p_]:
                    parca.append(f"{ik} bağlı değil")
                    continue
                ok = sum(1 for it in giden if str((it.get("sonuclar") or {}).get(p_, "")).startswith("http")
                         or str((it.get("sonuclar") or {}).get(p_, "")) in ("paylaşıldı", "paylaşılmıştı"))
                parca.append(f"{ik} {ok}/{len(lst)}")
            satir.append(f"🔹 {self._hesap_adi(ad)}: {len(giden)}/{len(lst)} saat gitti"
                         + (f" · {gelecek} saat sırada" if gelecek else ""))
            satir.append("   " + " · ".join(parca))
            if bos:
                satir.append(f"   ⏭ atlanan saat (video yoktu): {', '.join(bos)}")
            if bekleyen:
                satir.append(f"   ⏳ video bekleniyor: {', '.join(bekleyen)}")
            if ad in self.HIKAYE_HESAP and (bos or bekleyen):
                ss = self._durum_oku().get("hikaye_son_sorun") or {}
                if ss:
                    satir.append(f"   🔍 son hikaye sorunu ({ss.get('saat', '?')}): {ss.get('metin', '')}")
                else:
                    satir.append("   🔍 kayıtlı hikaye hatası yok: çizim sürüyor olabilir (/sesdurum ve /blender'a bak)")
            hatalar = {}
            for it in giden:
                for p_, v in (it.get("sonuclar") or {}).items():
                    if str(v).startswith(("HATA", "SINIR")):
                        hatalar.setdefault(p_, str(v)[:90])
            for p_, v in hatalar.items():
                if p_ == "instagram" and "2207085" in v:
                    continue          # aşağıda saatleriyle ayrıca yazılıyor
                satir.append(f"   ⚠️ {p_}: {v}")
            igg = ((self._durum_oku().get("ig_gunluk") or {}).get(bugun.isoformat()) or {}).get(ad)
            if igg and igg.get("hata"):
                satir.append(f"   📸 Instagram: {len(igg['ok'])} gitti ({', '.join(igg['ok']) or '-'}), "
                             f"{len(igg['hata'])} kez 'işlemedi' ({', '.join(igg['hata'][:6])})"
                             + (f" · 24 saatlik kota {igg['kota']}" if igg.get("kota") else "")
                             + " · kaçanlar 3 saat arayla 2 kez daha denenir")
            if bag["youtube"] and self._yt_istemci(ad).name == "client_secret.json":
                yt_ortak.append(ad)
        if len(yt_ortak) > 1:
            satir += ["", f"▶️ DİKKAT: {len(yt_ortak)} hesap YouTube için AYNI Google projesini kullanıyor "
                          f"({', '.join(yt_ortak)}). Google bir projeye günde ~6 yükleme izin veriyor: hepsinde 6/6 için "
                          "her hesaba ayrı ücretsiz proje gerekir (youtube klasörüne client_secret_HESAP.json)."]
        if time.time() < float(self._durum_oku().get("meta_engel", 0)):
            satir += ["", "⛔ Meta (Instagram/Facebook/Threads) şu an geçici engelli; engel kalkınca kaçanlar tekrar denenir."]
        if any(h.get("arena") == "hikaye" for h in self._hesaplar(arena=True)):
            sur = self._durum_oku().get("hikaye_sureler") or []
            cz = getattr(self, "_cizim_su_an", None)
            hs = ["", "🎬 Hikaye çizimi:"]
            if cz:
                hs.append(f"   şu an {cz['hesap']} PART {cz['bolum']} çiziliyor ({int((time.time() - cz['bas']) // 60)} dk'dır)")
            elif not dun:
                hs.append("   şu an çizim yok" + (" (güncelleme bekliyor)" if getattr(self, "_guncelleme_bekliyor", False)
                                                  else ""))
            if sur:
                ort = sum(sur) / len(sur)
                hs.append(f"   son {len(sur)} video ortalama {ort:.0f} dk sürdü (günde en çok ~{int(24 * 60 // max(ort, 1))} "
                          f"hikaye videosu; 2 hesap x 6 için {12} lazım)")
                a_ = self._durum_oku().get("hikaye_asama") or {}
                if a_.get("toplam"):
                    kalan_ = max(0.0, float(a_["toplam"]) - float(a_.get("cizim", 0)))
                    hs.append(f"   son video ({a_.get('video_sn', 0):.0f} sn): toplam {a_['toplam']:.0f} dk = 3D çizim "
                              f"{a_.get('cizim', 0):.0f} dk ({a_.get('cizilen', 0)}/{a_.get('kare', 0)} kare"
                              + (f", {60 * a_['cizim'] / a_['cizilen']:.1f} sn/kare" if a_.get("cizilen") else "")
                              + f") + ses/yazı/birleştirme {kalan_:.0f} dk")
            else:
                hs.append("   henüz süre kaydı yok (bu sürümden sonra biten ilk videoda görünür)")
            satir += hs
        son = getattr(self, "_planci_son", 0.0)
        if not dun and son and time.time() - son > 5 * 60:
            satir += ["", f"⚠️ Paylaşım döngüsü {int((time.time() - son) // 60)} dakikadır dönmüyor; şu işte takılı: "
                          f"{getattr(self, '_planci_is', '?')}. Bu sürede saati gelen videolar gecikir ya da atlanır."]
        elif not dun and not plan:
            satir += ["", "ℹ️ Bugünün planı henüz kurulmadı (gece yarısından hemen sonra olabilir; 1-2 dk sonra tekrar bak)."]
        tekrar = self._durum_oku().get("tekrar") or []
        if tekrar:
            satir += ["", f"♻️ {len(tekrar)} paylaşım tekrar denenecek (20 dakikada bir)."]
        return "\n".join(satir)

    def _arena_durum(self) -> str:
        """/arena durum: her arena hesabı nereye bağlı, bugün kaç paylaşım gitti, kaç video hazır."""
        bugun = zaman.now().date()
        plan = self.plan.gun_plani(bugun)
        satir = ["⚔️ ARENA DURUMU (bugün)\n"]
        for h in self._hesaplar(hepsi=True):
            if not h.get("arena") or h["arena"] == "hikaye":
                continue
            ad = h["ad"]
            bag = [x for x, v in (("📸", h["instagram_token"]), ("📘", h["facebook_token"]),
                                  ("🧵", h["threads_token"]), ("▶️", (self.kok / "youtube" / f"{ad}.json").exists())) if v]
            lst = plan.get(ad) or []
            giden = sum(1 for it in lst if it.get("durum") in ("gonderildi", "paylasildi"))
            bos = sum(1 for it in lst if it.get("durum") == "bos")
            satir.append(f"{ad} · {self.ARENA_ISIM.get(ad, h['arena'])}\n"
                         f"   bağlı: {' '.join(bag) or '❌ hiçbir yere bağlı değil'}\n"
                         f"   paylaşım: {giden}/{len(lst)} gitti" + (f" · {bos} atlandı" if bos else "")
                         + f" · hazır video: {self._hazir_sayisi(ad)}")
        tekrar = [k for k in (self._durum_oku().get("tekrar") or []) if k.get("hesap", "").startswith("ARENA")]
        if tekrar:
            satir.append(f"\n♻️ tekrar denenecek: {len(tekrar)} paylaşım")
        return "\n".join(satir)

    @staticmethod
    def _gecen_dk(simdi: datetime, it: dict) -> int:
        try:
            hh, mm = map(int, str(it.get("saat", "00:00")).split(":"))
        except ValueError:
            return 0
        return (simdi.hour * 60 + simdi.minute) - (hh * 60 + mm)

    def _saat_bekle(self, simdi: datetime, hesap: str, it: dict) -> bool:
        """Paylaşım saati geldi ama video yok: saati hemen atlama (günde 6/6 olsun). Arena: hemen üret (2 saat);
        hikaye: sıradaki bölümün çizimini hızlandır (4 saat); GTA: yeni klip bekle (3 saat). True = bekle."""
        if hesap in self.ARENA_HESAP:
            return self._arena_saat_bekle(simdi, hesap, it)
        gecen = self._gecen_dk(simdi, it)
        hikaye = hesap in self.HIKAYE_HESAP
        sinir = int(self.cfg.get("hikaye_bekleme_dk" if hikaye else "gta_bekleme_dk", 240 if hikaye else 180))
        if gecen > sinir:
            return False
        anahtar = (hesap, it.get("saat"), simdi.date().isoformat())
        bekleyen = self.__dict__.setdefault("_saat_bekleyen", set())
        if anahtar not in bekleyen:
            bekleyen.add(anahtar)
            ne = "hikaye bölümü çiziliyor" if hikaye else "yeni klip bekleniyor"
            log.info("⏳ %s %s: hazır video yok, %s (en çok %d dk)", hesap, it.get("saat"), ne, sinir)
            konsol.yaz(f"⏳ {hesap} {it.get('saat')}: hazır video yok, {ne}; gelince paylaşılacak")
            if hikaye:
                self._son_hikaye_havuz = 0.0   # havuz döngüsü hemen çalışsın
        return True

    def _arena_saat_bekle(self, simdi: datetime, hesap: str, it: dict) -> bool:
        """Arena hesabının paylaşım saati geldi ama hazır video yok: saati atlamak yerine (günde 6 paylaşım tam
        olsun) hemen video üret, 2 saate kadar bekle. True = beklemeye devam."""
        gecen = self._gecen_dk(simdi, it)
        if gecen > int(self.cfg.get("arena_bekleme_dk", 120)) or not self._uretim_acik("arena"):
            return False
        anahtar = (hesap, it.get("saat"), simdi.date().isoformat())
        bekleyen = self.__dict__.setdefault("_arena_bekleyen", set())
        if anahtar not in bekleyen:
            bekleyen.add(anahtar)
            log.info("⏳ %s %s: hazır video yok, hemen üretiliyor (paylaşım hazır olunca yapılacak)", hesap, it.get("saat"))
            konsol.yaz(f"⏳ {hesap} {it.get('saat')}: hazır video yok, şimdi üretiliyor; hazır olunca paylaşılacak")
        if not (getattr(self, "_arena_gorev", None) and not self._arena_gorev.done()):
            self._arena_gorev = asyncio.create_task(self._arena_tamamla([hesap] + [
                a for a in self._arena_eksik() if a != hesap]))
        return True

    def _havuz_buda(self, hesap: str) -> list[str]:
        """HAZIR VİDEO HAVUZU: bu hesapta (TR / EN) sadece en güzel (bugün kalan paylaşım + 12 yedek) video
        tutulur. Yeni gelen video havuzdakilerden daha iyiyse en kötüsü silinir, daha kötüyse kendisi silinir.
        Gün sonunda elde 12 yedek kalır. 😍 ve ✅ bastıkların, planlanmış ve gönderilmekte olanlar silinmez."""
        if not self.cfg.get("havuz", True):
            return []
        yedek = int(self._durum_oku().get("havuz_yedek") or self.cfg.get("havuz_yedek", 12))
        gecersiz: list[str] = []
        adaylar = sorted(self._aday_listesi(hesap, -99.0, gecersiz), reverse=True)
        sinir = self._kalan_saat(hesap) + yedek
        silinecek = [ad for _, ad, _ in adaylar[sinir:]] + gecersiz
        silinen = []
        for ad in silinecek:
            kayit = self.ogrenci.kayitlar.get(ad) or {}
            if (ad in self._gonderiliyor or self.plan.planli_mi(ad) or kayit.get("bayildi")
                    or (kayit.get("karar") == "onay" and ad not in gecersiz)):
                continue
            yer = self._klip_yeri(ad)
            if not yer or yer[0] not in ("bekleyen", "hazir"):
                continue
            shutil.rmtree(yer[1], ignore_errors=True)
            silinen.append(ad)
        if silinen:
            d = self._durum_oku()
            d.setdefault("havuz_silinen", {})[hesap] = int((d.get("havuz_silinen") or {}).get(hesap, 0)) + len(silinen)
            self._durum_yaz(d)
            log.info("🧺 %s havuzu: %d video tutuldu (en iyi %d), %d daha kötü video silindi",
                     hesap, min(len(adaylar), sinir), sinir, len(silinen))
            konsol.yaz(f"🧺 {hesap}: en iyi {min(len(adaylar), sinir)} video tutuldu, daha kötü {len(silinen)} video silindi")
        return silinen

    async def _ses_dene(self, metin: str = "") -> None:
        """Gemini (anahtar varsa) ve normal ses ile aynı kısa metni okutup Telegram'a gönder."""
        import tempfile
        import numpy as np
        from . import hikaye
        metin = metin or ("Ertesi sabah kapısı çaldı... Karşısında siyah takım elbiseli bir adam duruyordu. "
                          "Kerem'in kalbi deli gibi atıyordu. Bu adam kimdi?")
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            hikaye._GEMINI_DURUM.update(model=None, bicim=None, kapali=False, hata="", dustu=False)
            sonuc = []
            for ad, gemini in (("gemini", True), ("normal", False)):
                if gemini and not hikaye.gemini_anahtari():
                    sonuc.append("Gemini: anahtar yok (/sesanahtar)")
                    continue
                eski, eski_z = hikaye.gemini_anahtari, hikaye.GEMINI_ZORUNLU[0]
                try:
                    if not gemini:   # sadece karşılaştırma için: videolarda Microsoft sesi kullanılmaz
                        hikaye.gemini_anahtari = lambda: ""
                        hikaye.GEMINI_ZORUNLU[0] = False
                    try:
                        x, _ = await asyncio.to_thread(hikaye.seslendir, metin, hikaye.SES["tr"], td, ad, "korku")
                    except hikaye.GeminiSesYok as e:
                        sonuc.append(f"Gemini: ÇALIŞMADI. Sebep: {e}")
                        continue
                finally:
                    hikaye.gemini_anahtari = eski
                    hikaye.GEMINI_ZORUNLU[0] = eski_z
                if gemini and (hikaye._GEMINI_DURUM.get("kapali") or hikaye._GEMINI_DURUM.get("dustu")):
                    sonuc.append("Gemini: ÇALIŞMADI — kota gelince video yapılacak (Microsoft sesi kullanılmaz). Sebep: "
                                 + (hikaye._GEMINI_DURUM.get("hata") or "bilinmiyor"))
                    continue
                yol = td / f"{ad}.mp3"
                raw = td / f"{ad}.raw"
                raw.write_bytes(np.asarray(x, np.float32).tobytes())
                subprocess.run([arac("ffmpeg"), "-y", "-v", "error", "-f", "f32le", "-ar", str(hikaye.SR), "-ac", "1",
                                "-i", str(raw), "-b:a", "128k", str(yol)], creationflags=_PENCERESIZ, timeout=120)
                try:
                    await self.bot.ses_gonder(yol, "🎙 " + ("GEMİNİ sesi (yeni, duygulu)" if gemini else "NORMAL ses (eski)"))
                    sonuc.append(("Gemini (" + str(hikaye._GEMINI_DURUM.get("model")) + ")" if gemini else "Normal")
                                 + ": ✅ gönderildi")
                except Exception as e:  # noqa: BLE001
                    sonuc.append(f"{ad}: gönderilemedi {e!r}"[:120])
        await self.bot.mesaj("Ses denemesi: " + " · ".join(sonuc) + "\nİkisini dinleyip karşılaştır.")

    def _bekleyen(self, hesap: str) -> list:
        """Bu hesaba ait bekleyen klip klasörleri (HIKAYE_TR'nin klipleri TR'ye karışmaz)."""
        return [k for k in (self.klasor / "bekleyen").glob(f"*_{hesap}") if planmod.hid_hesap(k.name) == hesap]

    def _hazira_al(self, kid: str) -> None:
        """Onay beklemeden seçilen klibi paylaşılacaklar klasörüne taşı."""
        yer = self._klip_yeri(kid)
        if yer and yer[0] == "bekleyen":
            hedef = self.klasor / "hazir" / planmod.hid_hesap(kid) / kid
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(yer[1]), str(hedef))

    def _gunluk(self) -> int:
        """Her hesap için günde kaç paylaşım (Telegram /gunluk ile değişir)."""
        sabit = self._sabit_saatler()
        if sabit:
            return max((len(v) for v in sabit.values()), default=10)
        if self._aralik():
            return len(planmod.aralikli_saatler(self._aralik(), tarih(2000, 1, 1)))
        return int(self._durum_oku().get("gunluk") or self.cfg.get("gunluk_paylasim", 10))

    def _hedef_stok(self) -> int:
        return int(self.cfg.get("hedef_stok", max(15, self._gunluk() * 2)))

    def _ust_sinir(self) -> int:
        """Senin istediğin üst sınır (/sinir ya da config.yaml)."""
        return int(self._durum_oku().get("sinir") or self.cfg.get("ayni_anda_en_fazla_kanal", 8))

    def _sinir(self) -> int:
        """Gerçekte uygulanan sınır: bilgisayar kaldıramıyorsa otomatik düşürülür (saglik_ayari)."""
        ust = self._ust_sinir()
        if getattr(self, "_cizim_var", 0):      # 3D hikaye çizilirken bilgisayar yorulur: daha az yayın izle
            ust = min(ust, int(self.cfg.get("cizimde_yayin", 8)))
        return min(ust, self.etkin_sinir) if self.etkin_sinir else ust

    async def _trend_guncelle(self) -> bool:
        """Bağlı bir YouTube hesabının anahtarıyla en çok izlenen GTA 6 Shorts'larını çek."""
        from . import paylas
        for h in self._hesaplar(hepsi=True):
            yt = paylas.YouTube(self._yt_istemci(h["ad"]), self.kok / "youtube" / f"{h['ad']}.json")
            if not yt.bagli_mi():
                continue
            try:
                n = await asyncio.to_thread(lambda: self.trend.guncelle(yt._erisim()))
                log.info("📈 YouTube trendleri güncellendi: %d popüler GTA 6 Shorts incelendi", n)
                return True
            except Exception as e:  # noqa: BLE001
                log.warning("YouTube trendleri alınamadı (%s): %r", h["ad"], e)
        return False

    def _yorum_istekleri(self) -> dict:
        """Son 7 günde YouTube'a yüklediğimiz Shorts'ların yorumlarında hangi yayıncılar isteniyor?"""
        from . import paylas
        yorumlar: list[str] = []
        kayit = self.performans._oku()
        for hid, r in kayit.items():
            vid = (r.get("kimlik") or {}).get("youtube")
            if not vid or time.time() - r.get("t", 0) > 7 * 86400:
                continue
            yt = paylas.YouTube(self._yt_istemci(r.get("hesap", "")), self.kok / "youtube" / f"{r.get('hesap', '')}.json")
            if not yt.bagli_mi():
                continue
            try:
                yorumlar += yt.yorumlar(str(vid))
            except Exception as e:  # noqa: BLE001
                log.debug("yorumlar alınamadı (%s): %r", vid, e)
        if not yorumlar:
            return {}
        adaylar = [k.gorunen or k.ad for k, _ in (self.son_bulunan or [])]
        adaylar += [k.ad for k, _ in (self.son_bulunan or [])]
        adaylar += [str(r.get("yayinci") or "") for r in kayit.values()]
        say = self.trend.yorumlardan_istek(yorumlar, adaylar)
        if say:
            log.info("💬 yorumlarda istenen yayıncılar: %s", say)
        return say

    async def izleyici_klip_dongu(self) -> None:
        """30 dk'da bir: Kick/Twitch'te izleyicilerin son 24 saatte kestiği en çok izlenen GTA 6 klipleri.
        Yeni olanları indirip normal klip gibi işle (bizim edit + bütün filtreler)."""
        from .izleyici_klip import indir, kick_klipleri, twitch_klipleri
        from .kayit import sure_olc
        from .spike import Spike
        await asyncio.sleep(180)
        while True:
            try:
                if self.cfg.get("izleyici_klipleri", True) and not self.duraklat and self.kuyruk.qsize() < 6:
                    await self._izleyici_klip_tara(indir, kick_klipleri, twitch_klipleri, sure_olc, Spike)
            except Exception:  # noqa: BLE001
                log.exception("izleyici klipleri hatası")
            await asyncio.sleep(1800)

    async def _izleyici_klip_tara(self, indir, kick_klipleri, twitch_klipleri, sure_olc, Spike) -> int:
        bulunan = {k.ad.lower(): k for k, _ in (self.son_bulunan or [])}
        kick_kanallar = [k.ad for k, _ in (self.son_bulunan or []) if k.platform == "kick"]
        klipler: list[dict] = []
        async with httpx.AsyncClient(timeout=25, follow_redirects=True) as c:
            isler = []
            for oyun in self._oyunlar():   # seçili her oyunun en çok izlenen izleyici klipleri
                if oyun != "*":
                    isler.append(("twitch", lambda o=oyun: twitch_klipleri(c, o)))
                isler.append(("kick", lambda o=oyun: kick_klipleri(c, o, kick_kanallar)))
            for ad, f in isler:
                if not self._platform_acik_mi(ad):
                    continue
                try:
                    klipler += await f()
                except Exception as e:  # noqa: BLE001
                    log.info("%s izleyici klipleri alınamadı: %r", ad, e)
        d = self._durum_oku()
        gorulen = set(d.get("gorulen_klip") or [])
        yasak = self._yasaklar()
        en_az = {"twitch": int(self.cfg.get("izleyici_klip_en_az_twitch", 300)),
                 "kick": int(self.cfg.get("izleyici_klip_en_az_kick", 100))}
        secilen = []
        for k in sorted(klipler, key=lambda x: -x["izlenme"]):
            anahtar = f"{k['platform']}:{k['id']}"
            if (anahtar in gorulen or k["izlenme"] < en_az.get(k["platform"], 100) or k["sure"] < 12
                    or k["kanal_ad"] in yasak or f"{k['platform']}:{k['kanal_ad']}" in self._yabanci
                    or (k["dil"] and k["dil"] in self._atlanan_diller())):
                continue
            secilen.append(k)
            if len(secilen) >= int(self.cfg.get("izleyici_klip_tur_basi", 3)):
                break
        for k in secilen:
            gorulen.add(f"{k['platform']}:{k['id']}")
        d = self._durum_oku()
        d["gorulen_klip"] = list(gorulen)[-3000:]
        self._durum_yaz(d)
        n = 0
        for k in secilen:
            ad = re.sub(r"[^a-z0-9_]", "", k["kanal_ad"])[:30] or "klip"
            yol = self.klasor / "izleyici_tampon" / f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_{ad}.mp4"
            if not await asyncio.to_thread(indir, k, yol):
                continue
            sure = await asyncio.to_thread(sure_olc, yol) or k["sure"]
            bilinen = bulunan.get(k["kanal_ad"])
            dil = k["dil"] or (bilinen.dil if bilinen else "")
            kanal = kesif.Kanal(k["platform"], k["kanal_ad"], k["kanal_gorunen"], dil=dil,
                                izleyici=bilinen.izleyici if bilinen else 0)
            simdi = time.time()
            tid = f"izl_{k['platform']}_{k['id']}"[:60]
            self._asama(tid, f"⏳ izleyici klibi sırada ({k['izlenme']} izlenme)", kanal)
            log.info("🎞 izleyici klibi alındı: %s (%s, %d izlenme, %.0f sn) — %s", kanal.gorunen, k["platform"],
                     k["izlenme"], sure, k["baslik"][:60])
            await self.kuyruk.put(Is(kanal, Spike(simdi, simdi, float(k["izlenme"]), 1.0, neden="izleyici"),
                                     yol, 0.0, float(sure), [], True, float(sure) * 0.5, tid))
            n += 1
        return n

    async def trend_dongu(self) -> None:
        """12 saatte bir YouTube'daki popüler GTA 6 Shorts'larından öğren (hangi yayıncı/tarz tutuyor)."""
        await asyncio.sleep(90)
        while True:
            try:
                if self.trend.eski_mi(12):
                    await self._trend_guncelle()
                    await asyncio.to_thread(self._yorum_istekleri)
            except Exception:  # noqa: BLE001
                log.exception("trend hatası")
            await asyncio.sleep(1800)

    async def saglik_ayari(self) -> None:
        """Her 2 dk: kayıtların ne kadarı akıyor? Çoğu takılıyorsa izlenen yayın sayısını düşür,
        hepsi akıyorsa yavaşça artır. (Bilgisayar/internet aynı anda kaç yayın kaldırıyorsa o kadar.)"""
        while True:
            await asyncio.sleep(120)
            try:
                await self._saglik_tur()
            except Exception:  # noqa: BLE001
                log.exception("sağlık ayarı hatası")

    async def _saglik_tur(self, simdi: float | None = None) -> None:
        simdi = time.time() if simdi is None else simdi
        olgun = [iz for iz in self.izleyiciler.values()
                 if simdi - getattr(iz.kayit, "_baslama", simdi) > 150]
        if len(olgun) < 3:
            return
        saglikli = 0
        kayipli = 0
        for iz in olgun:
            d = await asyncio.to_thread(iz.kayit.durum)
            # son 10 dk'da klip keserken kare kaybı görüldüyse o kayıt "akıyor" sayılmaz
            zk, oran_k = getattr(iz.kayit, "son_kayip", (0.0, 1.0))
            if simdi - zk < 600 and oran_k < 0.85:
                kayipli += 1
                continue
            if d["son_parca_sn"] is not None and d["son_parca_sn"] < 30 and d["parca"] >= 5:
                saglikli += 1
        oran = saglikli / len(olgun)
        eski = self._sinir()
        kalite_degisti = False
        if oran < 0.7:
            self.etkin_sinir = max(3, min(eski, len(self.izleyiciler)) - 2)
        elif kayipli and self._sinir() > 3:   # kare kaybı var: büyütme, küçült (kayıplı sayısı kadar)
            self.etkin_sinir = max(3, min(eski, len(self.izleyiciler)) - max(2, kayipli * 2))
        if kayipli or oran < 0.7:
            self._kayip_son = simdi
        elif oran >= 0.9 and simdi - getattr(self, "_kayip_son", 0) > 1800:   # son kayıptan 30 dk sonra
            # yüksek kaliteye dönüp hemen yine kayıp olduysa bir dahakine daha uzun bekle (1, 2, 4 saat)
            bekle_ = 1800 * (2 ** min(3, getattr(self, "_kalite_geri_n", 0)))
            if getattr(self, "_dusuk_kalite", False) and simdi - getattr(self, "_kayip_son", 0) <= bekle_:
                pass
            elif getattr(self, "_dusuk_kalite", False):
                # ÖNCE kaliteyi geri aç, sonra yayın ekle: TR/EN klipleri en çok izlenen videolar, 480p klip
                # izlenmeyi düşürür. Daha az yayını yüksek kalitede izlemek, çok yayını bulanık izlemekten iyi.
                self._dusuk_kalite = False
                kalite_degisti = True
                self._kalite_geri_t = simdi
                self._kayip_son = simdi       # kalite dönünce 30 dk daha bekle, sonra yayın ekle
                konsol.yaz("⚙️ Kayıtlar yarım saattir akıcı: yeni kayıtlar yine yüksek kalitede alınacak")
            elif self.etkin_sinir and self.etkin_sinir < self._ust_sinir():
                self.etkin_sinir += 2
        if kayipli and eski <= 3 and not getattr(self, "_dusuk_kalite", False):
            if simdi - getattr(self, "_kalite_geri_t", -1e12) < 7200:
                self._kalite_geri_n = getattr(self, "_kalite_geri_n", 0) + 1
            else:
                self._kalite_geri_n = 0
            self._dusuk_kalite = True     # yeni başlayan kayıtlar daha düşük çözünürlükte
            kalite_degisti = True
            konsol.yaz("⚙️ 3 yayında bile kare kaybı var: yeni kayıtlar daha düşük kalitede (480p) "
                       "alınacak — internet hızı yetmiyor olabilir")
        if self._sinir() != eski or kayipli or kalite_degisti:
            d_ = self._durum_oku()
            d_["ogrenilen_sinir"] = {"n": self.etkin_sinir or self._sinir(), "t": simdi, "v": 178,
                                     "dusuk": bool(getattr(self, "_dusuk_kalite", False))}
            self._durum_yaz(d_)
        if self._sinir() != eski:
            log.info("kayıtların %%%d'i akıyor → aynı anda izlenen yayın: %d → %d", int(oran * 100),
                     eski, self._sinir())
            if self._sinir() < eski:
                try:
                    await self._bildir(f"⚙️ Bilgisayar {eski} yayını aynı anda kaldıramıyor (kayıtların "
                                       f"%{int(oran * 100)}'i akıyor). İzlenen yayın {self._sinir()}'e "
                                       f"düşürüldü; düzelince kendisi artırır.")
                except Exception:  # noqa: BLE001
                    pass

    async def yonetici(self) -> None:
        while True:
            en_fazla = self._sinir()
            try:
                # sınır düşürüldüyse fazlaları bırak (önce otomatik bulunanlar)
                fazla = len(self.izleyiciler) - en_fazla
                if fazla > 0:
                    sirali = sorted(self.izleyiciler.items(),
                                    key=lambda x: (not x[1].oto, x[1].kanal.izleyici))   # önce otomatik + küçük
                    for anahtar, _ in sirali[:fazla]:
                        await self._birak(anahtar)
                        self._kapali.pop(anahtar, None)
                # ölenleri temizle / yeniden başlat
                for anahtar, iz in list(self.izleyiciler.items()):
                    if not iz.kayit.calisiyor_mu():
                        canli = await asyncio.to_thread(kesif.yayinda_mi, iz.kanal)
                        if canli and not self.duraklat:
                            log.info("kayıt yeniden başlatılıyor: %s", anahtar)
                            await self._kayit_yenile(iz)
                        else:
                            log.info("yayın bitti: %s", anahtar)
                            await self._birak(anahtar)
                if not self.duraklat:
                    # (kanal, otomatik mi, canlı olduğu zaten belli mi)
                    adaylar: list[tuple[kesif.Kanal, bool, bool]] = [(k, False, False) for k in self._adaylar_elle()]
                    adaylar += [(k, False, True) for k in await self._youtube_elle()]
                    if len(self.izleyiciler) < en_fazla:
                        adaylar += [(k, True, True) for k, _ in await self._adaylar_oto(en_fazla * 2)]
                    yasak = self._yasaklar()
                    for k, oto, kesin in adaylar:
                        if k.ad.lower() in yasak or k.gorunen.lower() in yasak or k.anahtar in self.izleyiciler:
                            continue
                        # aynı yayıncı aynı yayını hem Twitch'te hem Kick'te açabiliyor: bir kez izle
                        izlenen_adlar = {_ad_anahtar(iz.kanal) for iz in self.izleyiciler.values()}
                        if _ad_anahtar(k) in izlenen_adlar:
                            continue
                        if time.time() - self._kapali.get(k.anahtar, 0) < 300:
                            continue
                        dolu = len(self.izleyiciler) >= en_fazla
                        if dolu and oto:
                            break
                        if not (kesin or await asyncio.to_thread(kesif.yayinda_mi, k)):
                            self._kapali[k.anahtar] = time.time()
                            continue
                        if dolu:   # senin eklediğin yayıncı açıldı: otomatik bulunan birini çıkar, yer aç
                            oto_iz = [a for a, iz in self.izleyiciler.items() if iz.oto]
                            if not oto_iz:
                                continue
                            log.info("yer açılıyor: %s çıkarıldı, %s giriyor", oto_iz[-1], k.anahtar)
                            await self._birak(oto_iz[-1])
                            self._kapali.pop(oto_iz[-1], None)
                        try:   # bir yayında sorun çıkarsa diğerleri yine başlasın
                            await self._baslat(k, oto)
                        except Exception as e:  # noqa: BLE001
                            log.warning("%s izlenemedi (%r), 5 dk sonra tekrar denenecek", k.anahtar, e)
                            self._kapali[k.anahtar] = time.time()
            except Exception:  # noqa: BLE001
                log.exception("yönetici hatası")
            self._uyandir.clear()
            try:   # 90 sn bekle; Telegram'dan /ekle gelirse hemen uyan
                await asyncio.wait_for(self._uyandir.wait(), 90)
            except asyncio.TimeoutError:
                pass

    async def _baslat(self, k: kesif.Kanal, oto: bool) -> None:
        a = self.cfg.get("algilama") or {}
        kl = self.cfg.get("klip") or {}
        det = SpikeDetector(a.get("pencere_sn", 10), a.get("kat", 3.0), a.get("en_az_mesaj", 25),
                            a.get("bekleme_sn", 120), a.get("isinma_sn", 90))
        url = k.url
        if k.platform == "kick":
            bilgi = await asyncio.to_thread(kesif.kick_bilgi, k.ad)
            if not bilgi or not bilgi.get("chatroom_id") or not bilgi.get("canli"):
                self._kapali[k.anahtar] = time.time()
                return
            room = bilgi["chatroom_id"]
            if bilgi.get("playback_url"):
                url = "hls://" + bilgi["playback_url"]   # Kick'in kendi yayın linki (tarayıcı gerekmez)
        kalite = YENI_KALITE if not kl.get("kalite_zorla") else (kl.get("kalite") or YENI_KALITE)
        if getattr(self, "_dusuk_kalite", False) and not kl.get("kalite_zorla"):
            kalite = DUSUK_KALITE     # internet/bilgisayar 3 yayına bile yetişmiyor: daha hafif görüntü
        kayit = Kaydedici(url, self._tampon_kok() / k.anahtar.replace(":", "_"),
                          kalite, int(kl.get("tampon_sn", 240)))
        kayit.baslat()
        iz = Izleyici(k, kayit, det, oto=oto)

        def mesaj_geldi(ts: float, kim: str, metin: str) -> None:
            det.ekle(ts, metin)
            iz.chat_log.append((ts, kim, metin))

        if k.platform == "twitch":
            chat = twitch_chat(k.ad, mesaj_geldi)
        elif k.platform == "kick":
            chat = kick_chat(room, mesaj_geldi, k.ad)
        else:
            chat = youtube_chat(k.ad, mesaj_geldi)
        iz.gorevler = [asyncio.create_task(chat), asyncio.create_task(self._izle(iz))]
        self.izleyiciler[k.anahtar] = iz
        log.info("▶ izleniyor: %s%s", k.anahtar, " (otomatik bulundu)" if oto else "")
        konsol.yaz(f"👀 Yayın izlenmeye başlandı: {k.gorunen or k.ad} ({k.platform})")

    async def _birak(self, anahtar: str) -> None:
        iz = self.izleyiciler.pop(anahtar, None)
        if not iz:
            return
        for g in iz.gorevler:
            g.cancel()
        await asyncio.to_thread(iz.kayit.durdur)
        self._kapali[anahtar] = time.time()
        konsol.yaz(f"⏹ Yayın bırakıldı: {iz.kanal.gorunen or iz.kanal.ad}")

    async def _izle(self, iz: Izleyici) -> None:
        while True:
            await asyncio.sleep(1)
            try:
                if int(time.time()) % 15 == 0:
                    await asyncio.to_thread(iz.kayit.temizle)
                    sinir = time.time() - iz.kayit.tampon
                    while iz.chat_log and iz.chat_log[0][0] < sinir:
                        iz.chat_log.popleft()
                if self.duraklat:
                    continue
                # kayıt koptuysa hemen (en fazla dakikada bir) yeniden başlat: boşluk kısa kalsın, klip kesilebilsin
                if int(time.time()) % 5 == 0 and time.time() - iz.son_yenileme > 60 and (
                        not iz.kayit.calisiyor_mu() or iz.kayit.takildi_mi()):
                    if iz.kayit.calisiyor_mu():
                        log.info("%s kaydı takıldı (yeni parça gelmiyor), yeniden başlatılıyor", iz.kanal.anahtar)
                    iz.son_yenileme = time.time()
                    try:
                        await self._kayit_yenile(iz)
                    except Exception as e:  # noqa: BLE001
                        log.warning("kayıt yeniden başlatılamadı (%s): %r", iz.kanal.anahtar, e)
                # yayın gerçekte başka dilde mi? (ör. dilini "İngilizce" seçmiş Arapça yayın) — chat'ten anla
                if int(time.time()) % 60 == 0 and len(iz.chat_log) >= 40:
                    yd = yazi_dili([m for _, _, m in list(iz.chat_log)[-150:]])
                    if yd and self._dil_atla(yd):
                        log.info("%s aslında %s konuşulan bir yayın (chat'e göre), bırakılıyor", iz.kanal.anahtar, yd)
                        self._yabanciya_ekle(iz.kanal.anahtar)
                        # ayrı görev: _birak bu döngünün kendi görevini de iptal eder
                        asyncio.create_task(self._birak(iz.kanal.anahtar))
                        return
                iz.algila.kat = self.dinamik_kat
                s = iz.algila.kontrol(time.time())
                # chat'e bakmadan da: yayıncı aniden bağırdıysa/çığlık attıysa (en yeni bitmiş kayıt parçasına bak)
                if not s and self.cfg.get("ses_tetik", True) and int(time.time()) % 4 == 0:
                    s = await self._ses_patlamasi(iz)
                if s:
                    self._spike_gecmisi.append(time.time())
                    butce = self._saatlik_butce()
                    son_saat = [t for t in self._kabul_gecmisi if t > time.time() - 3600]
                    # kota sadece gerçekten video olan (tüm kontrolleri geçen) kliplerden düşer; ayrıca bilgisayar
                    # boğulmasın diye saatte en fazla butce*5 kesim denenir
                    kesim = [t for t in self._kesim_gecmisi if t > time.time() - 3600]
                    if (len(son_saat) >= butce or len(kesim) >= butce * 5) and s.kat < self.dinamik_kat * 1.8:
                        self.sayac["kotada"] += 1
                        log.debug("chat patladı ama bu saatin klip kotası dolu (%d), sadece çok güçlü anlar alınıyor: %s",
                                 butce, iz.kanal.anahtar)
                        continue
                    if True:
                        yd = yazi_dili([m for _, _, m in list(iz.chat_log)[-200:]])
                        if yd and self._dil_atla(yd):
                            log.info("%s chat'i %s, bırakılıyor", iz.kanal.anahtar, yd)
                            self._yabanciya_ekle(iz.kanal.anahtar)
                            asyncio.create_task(self._birak(iz.kanal.anahtar))
                            return
                    son = [m for t, _, m in list(iz.chat_log) if t >= time.time() - 12]
                    tepki_o = sum(1 for m in son if mesaj_puani(m)[0] > 1
                                  and mesaj_puani(m)[1] not in ("w", "gg", "?", "??", "???")) / max(1, len(son))
                    klip_n = sum(1 for m in son if mesaj_puani(m)[1] == "clip")
                    if s.neden == "tekrar" and (s.tekrar in ("w", "gg", "f", "1", "2", "l") or s.tekrar.startswith("!")):
                        self.sayac["zayif"] = self.sayac.get("zayif", 0) + 1
                        continue   # herkes "W" / bot komutu yazıyor: an değil
                    if s.neden == "chat" and tepki_o < 0.15 and klip_n < 2:
                        # chat hızlandı ama gülen/şaşıran yok (abone yağmuru, spam, oylama): klip yapma
                        self.sayac["zayif"] = self.sayac.get("zayif", 0) + 1
                        log.info("chat hızlandı ama tepki yok (%s, gülme %%%d), atlandı", iz.kanal.anahtar, int(tepki_o * 100))
                        continue
                    if iz.kayit.durum()["parca"] < 4:
                        log.info("chat patladı ama %s kaydı henüz hazır değil (görüntü gelmiyor), atlandı",
                                 iz.kanal.anahtar)
                        self.sayac["kayitsiz"] = self.sayac.get("kayitsiz", 0) + 1
                        continue
                    log.info("💥 chat patladı: %s (%.0f puan, normalin %.1f katı) %s",
                             iz.kanal.anahtar, s.puan, s.kat, s.kelimeler)
                    self.sayac["patlama"] += 1
                    asyncio.create_task(self._kes(iz, s))

            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001  — bir yayının kontrolü sessizce ölmesin
                log.exception("%s kontrolünde hata (devam ediliyor)", iz.kanal.anahtar)

    async def _ses_patlamasi(self, iz: Izleyici) -> Spike | None:
        try:
            parcalar = iz.kayit.parcalar()
        except Exception:  # noqa: BLE001
            return None
        if len(parcalar) < 2:
            return None
        parca, zaman = parcalar[-2]   # sonuncusu hâlâ yazılıyor
        if str(parca) == iz.son_ses_parca:
            return None
        iz.son_ses_parca = str(parca)
        yeni = await asyncio.to_thread(parca_sesi, parca)
        bagirdi = bagirma_mi(list(iz.ses_gecmis), yeni)
        iz.ses_gecmis.extend(yeni)
        simdi = time.time()
        if not bagirdi or simdi - iz.algila._son_spike < iz.algila.bekleme:
            return None
        iz.algila._son_spike = simdi
        log.info("🔊 %s: yayıncı/oyun aniden çok yükseldi, an inceleniyor", iz.kanal.anahtar)
        # ses görüntüyle aynı saatte; chat saatine çevir ki gecikme hesabı doğru çalışsın
        g = self._gecikme(iz.kanal)
        return Spike(zaman=zaman - g, tetik=simdi - g, puan=0, taban=1, kelimeler=["ses"], neden="ses",
                     ornek_mesajlar=[m for _, _, m in list(iz.chat_log)[-25:]])

    def _saatlik_butce(self) -> int:
        # yayınlar günde ~12 saat yoğun: günlük hedefi saatlere böl
        return max(10, round(int(self.cfg.get("hedef_gunluk_klip", 60)) / 6))

    async def hiz_ayari(self) -> None:
        """Her 20 dk: çok klip çıkıyorsa eşiği yükselt, hiç çıkmıyorsa düşür (günde ~hedef kadar klip)."""
        a = self.cfg.get("algilama") or {}
        alt, ust = float(a.get("en_dusuk_kat", 2.0)), float(a.get("en_yuksek_kat", 8.0))
        while True:
            await asyncio.sleep(1200)
            if not self.izleyiciler or self.duraklat:
                continue
            simdi = time.time()
            self._spike_gecmisi = [t for t in self._spike_gecmisi if t > simdi - 3600]
            self._kabul_gecmisi = [t for t in self._kabul_gecmisi if t > simdi - 6 * 3600]
            self._kesim_gecmisi = [t for t in self._kesim_gecmisi if t > simdi - 3600]
            n, butce = len(self._spike_gecmisi), self._saatlik_butce()
            eski = self.dinamik_kat
            if n > butce * 3:
                self.dinamik_kat = min(ust, self.dinamik_kat + 0.5)
            elif n < butce * 0.5:
                self.dinamik_kat = max(alt, self.dinamik_kat - 0.25)
            if self.dinamik_kat != eski:
                log.info("klip eşiği ayarlandı: normalin %.2f → %.2f katı (son 1 saatte %d patlama, hedef ~%d)",
                         eski, self.dinamik_kat, n, butce)

    async def _kayit_yenile(self, iz: Izleyici) -> None:
        """Kopan kaydı, son dakikaları silmeden yeniden başlat (program donmasın diye ayrı iş parçacığında)."""
        neden = iz.kayit.son_hata()
        if neden:
            log.info("%s kaydı koptu: %s", iz.kanal.anahtar, neden)
        if iz.kanal.platform == "kick":   # imzalı yayın linki yenilenmeli
            b = await asyncio.to_thread(kesif.kick_bilgi, iz.kanal.ad)
            if b and b.get("playback_url"):
                iz.kayit.url = "hls://" + b["playback_url"]
        # hiç görüntü gelmeden koptuysa: başka kalitede dene (bazı yayınlarda 720p akışı bozuk geliyor)
        if iz.kayit.durum()["parca"] < 2:
            iz.bos_baslama += 1
            yedek = {2: "best", 3: "480p,480p30,best", 4: "worst"}.get(iz.bos_baslama)
            if yedek:
                log.info("%s: görüntü gelmiyor, '%s' kalitesiyle deneniyor", iz.kanal.anahtar, yedek)
                iz.kayit.kalite = yedek
        else:
            iz.bos_baslama = 0
        await asyncio.to_thread(iz.kayit.yeniden_baslat)
        iz.son_yenileme = time.time()

    def _tampon_kok(self) -> Path:
        """Yayınların son dakikaları burada tutulur. OneDrive/Masaüstü dışında (Windows geçici klasörü):
        OneDrive her 4 sn'lik parçayı buluta yüklemeye çalışınca internet ve disk tıkanıyor."""
        import tempfile
        ozel = self.cfg.get("tampon_klasoru")
        if ozel:
            return Path(ozel)
        kok = Path(tempfile.gettempdir()) / "klipci_tampon"
        return kok if "onedrive" not in str(kok).lower() else Path("C:/klipci_tampon")

    @staticmethod
    def _kareler(is_: "Is") -> list[bytes]:
        """Patlama anının çevresinden 4 küçük kare (yapay zekâ neye bakıldığını görsün)."""
        an = is_.an if is_.an is not None else is_.sure * 0.6
        out = []
        for d in (-9, -4, 0, 3):
            t = max(0.0, min(is_.sure - 0.5, an + d))
            try:
                r = subprocess.run([arac("ffmpeg"), "-v", "error", "-ss", f"{is_.ofset + t:.2f}", "-i", str(is_.kaynak),
                                    "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "5", "-f", "image2pipe",
                                    "-c:v", "mjpeg", "-"], capture_output=True, timeout=30, creationflags=_PENCERESIZ)
                if r.stdout:
                    out.append(r.stdout)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _hedef_puan(self) -> float:
        """Video olması için gereken en düşük kalite puanı (0-10). Varsayılan 7."""
        v = self._durum_oku().get("kalite", self.cfg.get("hedef_puan", 7))
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = 7.0
        return v if 1 <= v <= 10 else 7.0   # eski /kalite 50 (yüzde) ayarı → 7

    def _secicilik(self) -> float:   # eski ad (durum ekranı için)
        return self._hedef_puan()

    @staticmethod
    def kalite_puani(is_: "Is", ses_tepki: float, yuz_t: float, oyun_ani: bool, duran: float,
                     konustu: bool, aksiyon: float = 0.0, segler: list | None = None) -> tuple[float, str]:
        """Ücretsiz kalite puanı 0-10 ve kısa açıklama. Net komik/şok anlar ~7-9 alır."""
        from .spike import mesaj_puani
        gulme = Uygulama._gulme_orani(is_)
        # "clip" diyen FARKLI kişi sayısı (bir kişinin 10 kez yazması 1 sayılır)
        klip = len({k for t, k, m in is_.chat if is_.an - 3 <= t <= is_.an + 12 and mesaj_puani(m)[1] == "clip"})
        p, neden = 0.0, []
        p += 4.5 * min(1.0, gulme / 0.55)
        if gulme >= 0.3:
            neden.append("izleyiciler gülmekten kırıldı" if gulme >= 0.6 else "izleyiciler güldü")
        p += 1.5 * min(1.0, klip / 4)
        if klip:
            neden.append("izleyiciler klip istedi")
        if is_.spike.neden == "tekrar":
            p += 1.5 * min(1.0, is_.spike.tekrar_oran / 0.6)
            neden.append("herkes aynı şeyi yazdı")
        p += 2.0 * min(1.0, max(0.0, ses_tepki - 3) / 6)
        if ses_tepki >= 8:
            neden.append("yayıncı bağırdı")
        p += 1.5 * min(1.0, max(0.0, yuz_t - 1) / 2)
        if yuz_t >= 2:
            neden.append("yayıncı coştu")
        if oyun_ani:
            p += 1.5
            neden.append("oyun içi an")
        if is_.spike.neden == "chat":
            p += 1.0 * min(1.0, max(0.0, is_.spike.kat - 2) / 8)
        if konustu:
            p += 0.5
        # yayıncının anlatımı: o an heyecanla, hızlı konuşuyor mu? gülüyor mu? (bağırmasa da eğlenceli anlar)
        yakin = [(b, e, t) for b, e, t in (segler or []) if e >= is_.an - 5 and b <= is_.an + 8]
        if yakin:
            kelime = sum(len(t.split()) for _, _, t in yakin)
            hiz = kelime / max(4.0, min(13.0, max(e for _, e, _ in yakin) - min(b for b, _, _ in yakin)))
            if hiz >= 1.8:
                p += 1.2 * min(1.0, (hiz - 1.8) / 1.2 + 0.4)
                neden.append("yayıncı heyecanla anlatıyor")
            metin = " ".join(t for _, _, t in yakin).lower()
            if any(g in metin for g in ("haha", "ahah", "hehe", "jaja", "kahkaha", "güldü", "gülüyor", "laugh",
                                        "(gül", "[gül")):
                p += 1.2
                neden.append("yayıncı güldü")
        # aksiyon öne çıksın: kaza, patlama, kovalamaca (görüntü birden sertleşiyor)
        p += 2.0 * min(1.0, max(0.0, aksiyon - 1.3) / 1.7)
        if aksiyon >= 2.0:
            neden.append("aksiyon")
        p -= 2.0 * duran
        # DÜZGÜN PUAN: yüksek puan için birden fazla BAĞIMSIZ işaret gerekir. Tek bir işaret (sadece chat,
        # sadece ses...) yanıltıcı olabilir: oyunun kendi sesi, chat spam'i, ara sahne vb.
        isaret = sum([gulme >= 0.3 or klip >= 2 or is_.spike.neden == "tekrar",   # izleyiciler
                      ses_tepki >= 6,                                             # yayıncı sesi
                      yuz_t >= 1.6,                                               # yayıncı yüzü
                      bool(yakin) and sum(len(t.split()) for _, _, t in yakin) >= 6,  # yayıncı anlatıyor
                      aksiyon >= 2.0])                                            # oyunda aksiyon
        if isaret <= 1:
            p = min(p, 7.2)
        elif isaret == 2:
            p = min(p, 8.6)
        # yayıncı klipte neredeyse hiç konuşmuyorsa izleyici bağ kuramaz
        if sum(max(0.0, e - b) for b, e, _ in (segler or [])) < 3:
            p -= 0.8
        return round(max(0.0, min(10.0, p)), 1), ", ".join(neden)

    @staticmethod
    def _akilli_aralik(is_: "Is", segler: list, giris_sn: float = 10.0) -> tuple[float, float]:
        """Klibin gerçekten izlenecek kısmı (klip içi saniyeler): (başlangıç, bitiş).
        Bitiş: chat'in gülme/şaşırma tepkisi söndükten ~2 sn sonra (chat zaten olaydan 2-4 sn geç tepki verir).
        Başlangıç: patlamadan ~11 sn önce. İkisi de yayıncının cümlesini ortadan bölmez."""
        from .spike import mesaj_puani
        sade = {"w", "gg", "?", "??", "???", "help"}
        tepki = sorted(t for t, _, m in is_.chat
                       if t >= is_.an - 2 and mesaj_puani(m)[0] > 1 and mesaj_puani(m)[1] not in sade)
        son = is_.sure
        if len(tepki) >= 4:
            # 3 sn'lik pencerelerde tepki yoğunluğu; zirvenin %35'inin altına düştüğü son yer
            yog = [(t, sum(1 for x in tepki if t <= x < t + 3)) for t in tepki]
            zirve = max(n for _, n in yog)
            canli = [t for t, n in yog if n >= max(2, zirve * 0.35)]
            if canli:
                son = canli[-1] + 3 + 2
        son = min(is_.sure, max(son, is_.an + 6))
        bas = max(0.0, is_.an - giris_sn)
        # KANCA: ilk saniyeler boş geçmesin (izleyici ilk 1-2 sn'de kaydırıp geçer). Yayıncı bu klipte konuşuyor
        # ama olaydan önceki girişte sessizse, girişi kısalt: olaydan ~4 sn önce başla.
        if segler and not any(e > bas + 0.5 and b < is_.an - 1 for b, e, _ in segler):
            bas = max(bas, is_.an - 7.0)   # olayın neden olduğu anlaşılsın diye yine de ~7 sn öncesi kalır
        for b, e, _ in segler:   # cümle ortasında kesme
            if b < son < e:
                son = min(is_.sure, e + 0.3) if e - son <= 5 else son
            if b < bas < e and bas - b <= 5:
                bas = max(0.0, b - 0.2)
        # izlenme süresi: kısa ve dolu klipler sonuna kadar izlenir (algoritmanın en önemli sinyali)
        # en fazla ~58 sn: Facebook 60 sn'yi geçen videoyu Reels değil normal GÖNDERİ yapıyor
        # (YouTube Shorts ve Instagram Reels için de en güvenli süre)
        if son - bas > 45:   # kısa ve dolu = sonuna kadar izlenir (Shorts/Reels'in en önemli sinyali)
            son = bas + 45
            for b, e, _ in segler:
                if b < son < e and e - son <= 2:
                    son = e + 0.3
        if son - bas < 22:   # kısa klipte olay anlaşılmıyor: en az ~22 sn (Shorts/Reels'in en iyi aralığı 22-45)
            son = min(is_.sure, bas + 22)
            bas = max(0.0, son - 22)
        # SON KONTROL: yayıncı konuşurken bitmesin. Cümle uzatılamıyorsa (kayıt bitiyor / çok uzun)
        # cümlenin başından önce bitir — yarım kalan cümle "video yarıda bitti" hissi verir.
        for b, e, _ in sorted(segler, reverse=True):
            if b < son - 0.3 < e - 0.6:
                if e + 0.3 <= is_.sure and e - son <= 5 and e + 0.3 - bas <= 58.5:
                    son = e + 0.3
                elif b - 0.15 >= max(bas + 10, is_.an + 3):
                    son = b - 0.15
                break
        return bas, son

    @staticmethod
    def _gulme_orani(is_: "Is") -> float:
        """Gerçek tepki oranı (0-1): (1) mesaj sayısına değil FARKLI KİŞİLERE bakar (bir kişinin spam'i şişirmesin),
        (2) chat'in bu yayındaki NORMAL gülme oranını çıkarır (sürekli 'KEKW' yazan chat'lerde her an komik sayılmasın)."""
        from .spike import mesaj_puani
        sade = {"w", "gg", "?", "??", "???", "help"}

        def oran(lst):
            if not lst:
                return 0.0
            gul = [(k, m) for k, m in lst if mesaj_puani(m)[0] > 1 and mesaj_puani(m)[1] not in sade]
            mesaj = len(gul) / len(lst)
            gulen = len({k for k, _ in gul})
            kisi = gulen / max(1, len({k for k, _ in lst}))
            # en az 4 farklı kişi gülmeli: tek kişinin spam'i "herkes gülüyor" sayılmaz
            return (0.5 * mesaj + 0.5 * kisi) * min(1.0, gulen / 4)
        simdi = [(k, m) for t, k, m in is_.chat if is_.an - 3 <= t <= is_.an + 12]
        once = [(k, m) for t, k, m in is_.chat if t < is_.an - 5]
        g = oran(simdi)
        if len({k for k, _ in once}) >= 8:   # yeterince "normal an" verisi varsa ona göre düzelt
            taban = oran(once) * 0.6
            g = max(0.0, g - taban) / max(0.3, 1 - taban)
        return min(1.0, g)

    @staticmethod
    def _oyun_ani_mi(is_: "Is", ses_tepki: float, oyun_anlari: list) -> bool:
        """Komik olan oyundaki karakter mi? (patlama anında oyunda biri konuşuyor/bağırıyor + ses yükseliyor)"""
        yakin = [v for t, v in oyun_anlari if is_.an - 8 <= t <= is_.an + 4]
        # ara sahne değil: klibin çoğunda oyun altyazısı varsa bu sıradan bir ara sahne/diyalogdur
        genel = sum(v for _, v in oyun_anlari) / len(oyun_anlari) if oyun_anlari else 1.0
        return bool(yakin) and sum(yakin) / len(yakin) >= 0.3 and ses_tepki >= 5 and genel < 0.5

    @staticmethod
    def _bos_an_mi(is_: "Is", ses_tepki: float, oyun_anlari: list, yuz_t: float = 0.0,
                   oyun_ani: bool = False, aksiyon: float = 0.0) -> str:
        """Yapay zekâsız (ücretsiz) 'boş an' kontrolü. Boş string = iyi an."""
        from .spike import mesaj_puani
        yakin = [m for t, _, m in is_.chat if is_.an - 3 <= t <= is_.an + 12]
        # "W", "gg", "?" komiklik göstermez; gülme/şok tepkileri sayılır
        sade = {"w", "gg", "?", "??", "???", "help"}
        gulme = Uygulama._gulme_orani(is_)
        ara_sahne = (sum(v for _, v in oyun_anlari) / len(oyun_anlari)) if oyun_anlari else 0.0
        klip = sum(1 for m in yakin if mesaj_puani(m)[1] == "clip")
        # en az bir güçlü işaret lazım: chat gerçekten gülüyor / "clip" diyor / yayıncı bağırıyor ya da kamerada coşuyor
        # 1) chat gerçekten gülüyor/şaşırıyor ya da "clip" diyor  VE  2) yayıncı da tepki veriyor (bağırma / kamerada coşma)
        #    — chat çok güçlüyse (yarısından fazlası gülüyor) yayıncı sakin kalsa da olur
        # chat güçlü: gülüyor / "clip" diyor / herkes aynı şeyi yazıyor (yayıncı chat'e bir şey sordu vs.)
        chat_guclu = gulme >= 0.3 or klip >= 3 or (is_.spike.neden == "tekrar" and is_.spike.tekrar_oran >= 0.4)
        if is_.spike.neden == "ses":   # yayıncı bağırdı: chat'in biraz da olsa tepki vermesi yeter
            chat_guclu = chat_guclu or gulme >= 0.15
        yayinci_tepki = ses_tepki >= 6 or yuz_t >= 2.0 or gulme >= 0.5
        # ya da komik olan oyundaki karakter (bağıran/çıldıran NPC): yayıncı sakin kalsa da olur
        guclu = chat_guclu and (yayinci_tepki or oyun_ani or aksiyon >= 2.0)
        if not guclu:
            return (f"güzel an işareti yok (chat gülme %{int(gulme * 100)}, 'clip' {klip}, "
                    f"ses +{ses_tepki:.0f} dB, yüz {yuz_t:.1f}x)")
        if ara_sahne >= 0.6 and gulme < 0.5 and not oyun_ani:
            return f"çoğu oyunun ara sahnesi (%{int(ara_sahne * 100)}), chat'te pek gülme yok"
        return ""

    def _kalite_eler(self, skor: float, yz: int | None) -> str:
        """Boş string = geçti. Değilse elenme nedeni."""
        onceki = sorted(self._son_puanlar)
        self._son_puanlar.append(skor)
        if yz is not None and yz <= 3:
            return f"yapay zekâ 'boş an' dedi ({yz}/10)"
        esik = self._hedef_puan()
        # eskiden 3 saat klip geçmeyince eşik 1 puan gevşiyordu: zayıf klipler de giriyordu ("dandik video").
        # Artık gevşemez; saatler arena/hikaye yedekleri ve yüksek puanlı stokla dolar.
        if skor < esik:
            return f"puan {skor:.1f} < {esik:.1f}"
        self._son_gecen = time.time()
        return ""

    def _gecikme(self, k: kesif.Kanal) -> float:
        """Görüntü bize chat'ten kaç sn geç geliyor? Chat anında gelir, video HLS ile 6-12 sn geride kalır.
        Bunu hesaba katmazsak klip olay olmadan biter (komik an videonun sonunda kalır)."""
        g = self.cfg.get("gecikme_sn") or {}
        varsayilan = {"twitch": 6.0, "kick": 10.0, "youtube": 12.0}
        if isinstance(g, (int, float)):
            return float(g)
        return float(g.get(k.platform, varsayilan.get(k.platform, 8.0)))

    def _klip_araligi(self, s: Spike, gecikme: float = 0.0) -> tuple[float, float]:
        """Klibin başı ve sonu: olayın girişi (chat geç tepki verir) + chat'in ilk tepkisi.
        Sabit bir süre yok: chat coşmaya devam ettikçe _kes_ic klibi uzatır, sakinleşince biter."""
        kl = self.cfg.get("klip") or {}
        once, sonra = float(kl.get("once_sn", 18)), float(kl.get("sonra_sn", 8))
        once = min(once, 18.0)   # eski ayar (22) gereksiz uzun giriş yapıyordu
        return s.zaman + gecikme - once, s.tetik + gecikme + sonra

    @staticmethod
    def _chat_sicak_mi(iz: Izleyici) -> bool:
        simdi = time.time()
        try:
            return iz.algila._pencere_puani(simdi) >= max(iz.algila.en_az * 0.6, iz.algila.taban(simdi) * 1.6)
        except Exception:  # noqa: BLE001
            return False

    def _asama(self, tid: str, asama: str | None, kanal: kesif.Kanal | None = None) -> None:
        """Hazırlanan klibin aşamasını güncelle (None = bitti, listeden çıkar)."""
        if asama is None:
            self.isler.pop(tid, None)
            return
        bilgi = self.isler.setdefault(tid, {"t": time.time(), "ad": kanal.gorunen if kanal else tid,
                                            "platform": kanal.platform if kanal else ""})
        bilgi["asama"] = asama

    def _sira_metni(self) -> str:
        if not self.isler:
            return ("🎬 Şu an hazırlanan klip yok.\n"
                    f"Chat patlayınca burada görünür. (Bu oturumda {self.sayac['klip']} klip yapıldı.)")
        satir = [f"🎬 Hazırlanan klipler ({len(self.isler)})\n"]
        for i, b in enumerate(sorted(self.isler.values(), key=lambda x: x["t"]), 1):
            dk = int((time.time() - b["t"]) // 60)
            satir.append(f"{i}. {b['ad']} ({b['platform']}) — {b['asama']} · {dk} dk")
        satir.append("\nGenelde patlamadan 3-5 dk sonra telefonuna gelir.")
        return "\n".join(satir)

    async def _kes(self, iz: Izleyici, s: Spike) -> None:
        tid = f"{iz.kanal.anahtar}@{int(s.tetik)}"
        self._asama(tid, "⏺ kayıt sürüyor (klibin sonu bekleniyor)", iz.kanal)
        try:
            await self._kes_ic(iz, s, tid)
        finally:
            if self.isler.get(tid, {}).get("asama", "").startswith(("⏺", "✂️")):
                self._asama(tid, None)   # kuyruğa giremediyse listeden çıkar

    async def _kes_ic(self, iz: Izleyici, s: Spike, tid: str) -> None:
        g = self._gecikme(iz.kanal)
        bas, bit = self._klip_araligi(s, g)
        en_uzun = max(90.0, float((self.cfg.get("klip") or {}).get("en_uzun_sn", 90)))
        await asyncio.sleep(max(0.0, bit - time.time()))
        # komiklik sürdükçe (chat hâlâ coşuyor) klip uzar; sakinleşince birkaç saniye tepki payı bırakıp biter
        uzadi = False
        while bit - bas + 3 <= en_uzun and self._chat_sicak_mi(iz):
            bit = max(bit + 3, time.time() + g + 3)   # chat şu an coşuyorsa görüntüde bu an g sn sonra
            uzadi = True
            await asyncio.sleep(max(0.0, bit - time.time()))
        if uzadi:
            bit += 3
            await asyncio.sleep(max(0.0, bit - time.time()))
        await asyncio.sleep(PARCA_SN * 2 + 1)
        self._asama(tid, "✂️ kesiliyor")
        kid = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + iz.kanal.ad
        hedef = self.klasor / "_is" / f"{kid}.ts"
        try:
            sonuc = await asyncio.to_thread(iz.kayit.kes, bas, bit, hedef, s.zaman + g)
        except Exception as e:  # noqa: BLE001
            log.warning("kesme başarısız: %s", e)
            self.sayac["kesilemedi"] += 1
            self.son_sorun = f"kesme başarısız: {e}"[:150]
            return
        if not sonuc:
            neden = iz.kayit.son_neden or "bilinmiyor"
            if iz.kanal.anahtar not in self.izleyiciler and "kayıt dosyası yok" in neden:
                log.info("klip iptal (%s): yayın bu arada bırakıldı, kaydı silindi", iz.kanal.anahtar)
                return
            log.warning("klip kesilemedi (%s): %s", iz.kanal.anahtar, neden)
            self.sayac["kesilemedi"] += 1
            self.son_sorun = f"{iz.kanal.gorunen}: {neden}"[:300]
            return
        bas, bit = sonuc[2], sonuc[3]   # kayıtta boşluk varsa klip kısaltılmış olabilir
        self._kesim_gecmisi.append(time.time())
        if self.cfg.get("hazirlaniyor_bildirimi", True):
            try:
                await self._bildir(f"🎬 Klip hazırlanıyor: {iz.kanal.gorunen} ({iz.kanal.platform}) — "
                                     f"chat normalin {s.kat:.1f} katı. 2-3 dk içinde gelir (/sira)")
            except Exception:  # noqa: BLE001
                pass
        # chat'i görüntüyle eşle: viewers'ın t anındaki mesajı, bizim kayıtta t+g anına denk gelir
        chat = [(t + g - bas, k, m) for t, k, m in list(iz.chat_log) if bas <= t + g <= bit]
        esik = int(self.cfg.get("yuz_icin_en_az_izleyici", 2000))
        buyuk = (not iz.oto) or iz.kanal.izleyici >= esik   # senin eklediklerin büyük sayılır
        self._asama(tid, f"⏳ sırada (önünde {self.kuyruk.qsize()} klip)")
        await self.kuyruk.put(Is(iz.kanal, s, sonuc[0], sonuc[1], bit - bas, chat, buyuk, max(0.0, s.zaman + g - bas),
                                 tid))

    # ---------- kurgu işçisi ----------
    async def isci(self) -> None:
        while True:
            is_ = await self.kuyruk.get()
            self.sayac["isleniyor"] += 1
            try:
                await self._isle(is_)
            except Exception as e:  # noqa: BLE001
                log.exception("klip işlenemedi")
                self.sayac["hata"] += 1
                self.son_sorun = f"klip işlenemedi: {e!r}"[:150]
            finally:
                self.sayac["isleniyor"] -= 1
                is_.kaynak.unlink(missing_ok=True)
                self._asama(is_.takip, None)

    async def _isle(self, is_: Is) -> None:
        kid = is_.kaynak.stem

        self._asama(is_.takip, "🔎 inceleniyor: yüz, ses, altyazı")
        # 1) analizler aynı anda: yüz kamerası + aksiyon, ses, konuşma
        alt_not: list[str] = []   # altyazı neden yok / ne oldu (Telegram'da klibin altında yazar)

        async def konusma():
            if not self.yaziya:
                alt_not.append("altyazı ayardan kapalı")
                return None
            if not self.yaziya.hazir:
                # model hazır değilse BEKLEME: klip altyazısız çıksın, sıra tıkanmasın
                alt_not.append(f"altyazı aracı hazır değil ({self.yaziya.durum})")
                return None
            wav = is_.kaynak.with_suffix(".wav")
            try:
                await asyncio.to_thread(ses_cikar, is_.kaynak, is_.ofset, is_.sure, wav)
                ob_ = await asyncio.to_thread(self._yayin_oyunu, is_.kanal)
                return await asyncio.wait_for(asyncio.to_thread(self.yaziya.coz, wav, is_.kanal.dil, True,
                                                                is_.kanal.gorunen, ob_["kisa"]), 240)
            except asyncio.TimeoutError:
                alt_not.append(f"altyazı aracı yetişmedi ({self.yaziya.durum})")
                return None
            except Exception as e:  # noqa: BLE001
                log.warning("altyazı çıkarılamadı (klip altyazısız yapılacak): %r", e)
                alt_not.append(f"altyazı hatası: {e!r}"[:160])
                return None
            finally:
                wav.unlink(missing_ok=True)

        analiz, ses, cozum, oyun_anlari = await asyncio.gather(
            asyncio.to_thread(yuz.analiz_et, is_.kaynak, is_.ofset, is_.sure),
            asyncio.to_thread(puan.ses_ozellikleri, is_.kaynak, is_.ofset, is_.sure),
            konusma(),
            asyncio.to_thread(oyun_altyazi_anlari, is_.kaynak, is_.ofset, is_.sure))
        # meme'ler için oyun görüntüsünün ham hâlini sakla (3 gün)
        try:
            ham = self.klasor / "ham" / f"{kid}.mp4"
            ham.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(subprocess.run, [
                arac("ffmpeg"), "-y", "-v", "error", "-ss", f"{is_.ofset:.2f}", "-t", f"{is_.sure:.2f}",
                "-i", str(is_.kaynak), "-c", "copy", str(ham)], check=True, creationflags=_PENCERESIZ)
        except Exception as e:  # noqa: BLE001
            log.debug("ham saklanamadı: %r", e)
        facecam = analiz.facecam if (self.cfg.get("yuz_kamerasi", True) and is_.buyuk) else None
        if analiz.facecam and not is_.buyuk:
            log.info("küçük yayıncı (%s izleyici): yüzü kullanılmadı", is_.kanal.izleyici)
        segler = cozum.segmentler if cozum else []
        if cozum is None and not alt_not:
            alt_not.append(f"altyazı aracı çalışmadı ({self.yaziya.durum if self.yaziya else 'kapalı'})")
        elif cozum is not None and not segler:
            alt_not.append("yayıncının konuşması duyulmadı")
        # yayıncı aslında hesaplarının dilinde konuşmuyorsa (ör. Arapça) klip yapma
        if (cozum and cozum.guven >= 0.75 and len(segler) >= 2
                and self._dil_atla(cozum.asil_dil or cozum.dil)):
            log.info("klip elendi: yayıncı %s konuşuyor (hesapların: %s) — %s", cozum.dil,
                     ",".join(sorted(self._izinli_diller())), kid)
            self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
            if is_.kanal.platform != "youtube":
                self._yabanciya_ekle(is_.kanal.anahtar)
            return
        kaynak_dil = cozum.dil if cozum else ""
        zoom = float((self.cfg.get("klip") or {}).get("zoom", 1.3))
        ce = self.cfg.get("chat_ekrani") or {}
        # asıl olayın anı: chat 2-5 sn geç tepki verir; sesin zirvesi (bağırma/patlama/çarpma) olayı daha doğru gösterir
        zirve_t, zirve_db = await asyncio.to_thread(ses_zirvesi, is_.kaynak, is_.ofset, is_.sure, is_.an)
        if zirve_db >= 7 and abs(zirve_t - is_.an) > 0.5:
            log.info("🎯 olayın anı sesten bulundu: %.1f sn → %.1f sn (+%.0f dB)", is_.an, zirve_t, zirve_db)
            is_.an = zirve_t
        ses_tepki = await asyncio.to_thread(puan.an_tepkisi, is_.kaynak, is_.ofset, is_.sure, is_.an)
        duran = await asyncio.to_thread(hareketsiz_oran, is_.kaynak, is_.ofset, is_.sure, analiz.facecam)
        yuz_t = await asyncio.to_thread(yuz_tepkisi, is_.kaynak, is_.ofset, is_.sure, analiz.facecam, is_.an)
        # komik olan oyundaki karakter mi, yayıncı mı? (yayıncı coşmuyorsa ve oyunda biri bağırıyorsa: oyun anı)
        oyun_ani = self._oyun_ani_mi(is_, ses_tepki, oyun_anlari) and yuz_t < 2.0
        aksiyon = await asyncio.to_thread(oyun_aksiyonu, is_.kaynak, is_.ofset, is_.sure, analiz.facecam, is_.an)
        kalite, kalite_neden = self.kalite_puani(is_, ses_tepki, yuz_t, oyun_ani, duran, bool(segler), aksiyon,
                                                 segler)
        if duran >= 0.5:   # harita / menü / ayarlar: kimse izlemez
            log.info("klip elendi: oyun ekranı zamanın %%%d'inde duruyor (menü/harita) — %s", int(duran * 100), kid)
            self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
            return
        # yayıncı tepkisiz + sadece oyun (ara sahne / sinematik): izleyici için boş, puan ne olursa olsun atla
        konusma_sn = sum(max(0.0, e - b) for b, e, _ in segler)
        genel_oyun = (sum(1 for _, v in oyun_anlari if v) / len(oyun_anlari)) if oyun_anlari else 0.0
        harici = is_.spike.neden == "izleyici"   # izleyicilerin Kick/Twitch'te kestiği klip (insanlar seçmiş)
        if harici:
            from .izleyici_klip import harici_puan
            hp = harici_puan(int(is_.spike.puan), is_.kanal.platform)
            if hp > kalite:
                kalite = hp
            kalite_neden = ", ".join(x for x in (f"izleyiciler klipledi ({int(is_.spike.puan)} izlenme)",
                                                kalite_neden) if x)
        if (not harici and konusma_sn < 2.0 and yuz_t < 1.8 and ses_tepki < 8 and aksiyon < 2.5
                and self._gulme_orani(is_) < 0.5):
            log.info("klip elendi: yayıncı tepkisiz (konuşma %.0f sn, yüz %.1fx), sadece oyun görüntüsü — %s",
                     konusma_sn, yuz_t, kid)
            self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
            return
        if genel_oyun >= (0.7 if harici else 0.4) and konusma_sn < 4.0 and yuz_t < 2.0:
            log.info("klip elendi: oyunun ara sahnesi (%%%d), yayıncı neredeyse hiç konuşmuyor — %s",
                     int(genel_oyun * 100), kid)
            self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
            return
        # akıllı başlangıç/bitiş: tepki sönünce bitir, cümleyi bölme; boş kuyruk ve uzun giriş kesilir
        kb, ke = self._akilli_aralik(is_, segler)
        if harici:   # klibi izleyici zaten kesmiş: başını koru, sadece 45 sn'yi geçerse olay çevresini al
            kb, ke = 0.0, min(is_.sure, 45.0)
            if is_.an > 38:
                kb = max(0.0, is_.an - 25)
                ke = min(is_.sure, kb + 45)
        # kapkara kısımlar (yükleme ekranı, sahne geçişi) klipte kalmasın; çoğu karanlıksa hiç yapma
        karanlik = await asyncio.to_thread(karanlik_anlar, is_.kaynak, is_.ofset, is_.sure, analiz.facecam)
        if karanlik:
            kb2, ke2 = karanliktan_kirp(karanlik, kb, ke, is_.an)
            if (kb2, ke2) != (kb, ke):
                log.info("kapkara kısım kesildi: %.0f-%.0f → %.0f-%.0f sn", kb, ke, kb2, ke2)
                kb, ke = kb2, ke2
                for b, e, _ in sorted(segler, reverse=True):   # yeni bitişte de cümle bölünmesin
                    if b < ke - 0.3 < e - 0.6 and b - 0.15 > kb + 8:
                        ke = b - 0.15
                        break
            parca = karanlik[int(kb):int(ke)]
            if parca and sum(parca) / len(parca) > 0.3:
                log.info("klip elendi: görüntünün %%%d'i kapkara — %s", int(100 * sum(parca) / len(parca)), kid)
                self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
                return
        if ke - kb < 18:   # 18 sn'den kısa klipte olay anlaşılmıyor / "yarıda kalmış" gibi duruyor
            log.info("klip elendi: kırpınca çok kısa kaldı (%.0f sn) — %s", ke - kb, kid)
            self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
            return
        if kb > 0.5 or ke < is_.sure - 0.5:
            log.info("klip kırpıldı: %.0f sn → %.0f sn (baştan %.0f, sondan %.0f)", is_.sure, ke - kb, kb,
                     is_.sure - ke)
            is_.ofset += kb
            is_.sure = ke - kb
            is_.an -= kb
            is_.chat = [(t - kb, k, m) for t, k, m in is_.chat if kb <= t <= ke]
            segler = [(b - kb, e - kb, t) for b, e, t in segler if e > kb and b < ke]
            if cozum:
                cozum.segmentler = segler
                cozum.kelimeler = [type(w)(w.bas - kb, w.bit - kb, w.metin) for w in cozum.kelimeler
                                   if kb <= w.bas < ke]
                cozum.en_segler = [(b - kb, e - kb, t) for b, e, t in cozum.en_segler if e > kb and b < ke]
            oyun_anlari = [(t - kb, v) for t, v in oyun_anlari if kb <= t <= ke]
        # çıplaklık (GTA 6'da var): paylaşılırsa video kaldırılır, hesap ceza yer → asla paylaşma
        if self.cfg.get("ciplak_filtre", True):
            from .ciplak import ciplak_mi
            var, ne = await asyncio.to_thread(ciplak_mi, is_.kaynak, is_.ofset, is_.sure, is_.chat, segler)
            if var:
                log.info("klip elendi: çıplaklık var — %s — %s", ne, kid)
                self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
                return
        chat_pop = (chat_sec(is_.chat, is_.sure, 1, float(ce.get("sure_sn", 1.8)),
                             en_fazla=int(ce.get("en_fazla_mesaj", 5)), an=is_.an)
                    if ce.get("acik", True) else [])
        en_dusuk = float(self.cfg.get("en_dusuk_puan", 0))

        kareler = await asyncio.to_thread(self._kareler, is_) if self.yazar.client else []
        # yayıncı GTA 6 dışında bir şey oynuyorsa (ya da sohbet yayınıysa) yazılarda doğru ad geçsin
        oyun_b = await asyncio.to_thread(self._yayin_oyunu, is_.kanal)
        uretildi = False
        for h in self._hedef_hesaplar(kaynak_dil or is_.kanal.dil):
            dil, ad = h.get("dil", "tr"), h.get("ad", "TR")
            hid = f"{kid}_{ad}"
            self._asama(is_.takip, f"✍️ yazılar hazırlanıyor ({ad})")
            veri = await asyncio.to_thread(self.yazar.yaz, dil, is_.kanal.gorunen, is_.kanal.platform, segler,
                                           kaynak_dil, is_.spike.ornek_mesajlar, is_.spike.kelimeler, kareler)
            # sadece YAYINCININ konuşması altyazı olur (oyundaki karakterler, ara sahneler, radyo değil)
            sec = veri.get("yayinci_konusmasi")
            if isinstance(sec, list):
                secili = {i for i in sec if isinstance(i, int) and 0 <= i < len(segler)}
            else:   # ücretsiz yol: o an ekranda oyunun kendi altyazısı varsa konuşan oyundaki karakterdir
                secili = {i for i, (b, e, _) in enumerate(segler) if not oyun_konusmasi_mi(b, e, oyun_anlari)}
                if len(secili) < len(segler):
                    log.info("oyundan gelen %d konuşma altyazıya alınmadı", len(segler) - len(secili))
                    alt_not.append(f"{len(segler) - len(secili)}/{len(segler)} konuşma oyundaki karakterlere ait, yazılmadı")
            ceviri = None
            if cozum and segler and kaynak_dil and kaynak_dil != dil and not (
                    veri.get("altyazi") and len(veri["altyazi"]) == len(segler)):
                # ücretsiz çeviri: yayıncının kendi dilinden bu hesabın diline (Arapça -> Türkçe / İngilizce)
                ceviri = await asyncio.to_thread(ceviri_yap, [t for _, _, t in segler], dil, kaynak_dil)
                if ceviri:
                    veri["altyazi"] = ceviri
                    alt_not.append(f"yayıncı {kaynak_dil} konuşuyor → {dil} çevrildi")
                elif dil == "en" and cozum.en_segler:
                    alt_not.append(f"yayıncı {kaynak_dil} konuşuyor → en çevrildi (Whisper)")
                else:
                    alt_not.append(f"{kaynak_dil} → {dil} çeviri yapılamadı (internet?)")
            if (not veri.get("altyazi") and cozum and cozum.en_segler and dil == "en"
                    and kaynak_dil not in ("en", "tr")):
                alt = segment_parcala([x for x in cozum.en_segler if not oyun_konusmasi_mi(x[0], x[1], oyun_anlari)])
            elif veri.get("altyazi") and len(veri["altyazi"]) == len(segler) and kaynak_dil != dil:
                alt = segment_parcala([(b, e, t) for i, ((b, e, _), t) in enumerate(zip(segler, veri["altyazi"]))
                                       if i in secili])
            elif cozum and kaynak_dil != dil and kaynak_dil not in ("tr", "en") and not veri.get("altyazi"):
                alt = []   # çevrilemedi: yabancı dilde altyazı koyma (izleyici anlamaz)
            elif cozum and (kaynak_dil == dil or not veri.get("altyazi")):
                # aynı dil ya da çeviri yok: konuşma kendi dilinde, kelime kelime yazılır
                araliklar = [(segler[i][0] - 0.05, segler[i][1] + 0.05) for i in secili]
                alt = kelime_parcala([k for k in cozum.kelimeler
                                      if any(b <= (k.bas + k.bit) / 2 <= e for b, e in araliklar)])
            else:
                alt = segment_parcala([(b, e, t) for i, ((b, e, _), t) in
                                       enumerate(zip(segler, veri.get("altyazi", []))) if i in secili])
            # altyazı doğal yazımıyla kalır ("Oh my god"), büyük harfe çevrilmez
            if not self.yazar.client:
                # ücretsiz, profesyonel açıklama: yayıncının o anki sözü + anın türü (rastgele kalıp değil)
                from . import aciklama as acmod
                if veri.get("altyazi") and len(veri["altyazi"]) == len(segler) and kaynak_dil != dil:
                    hedef_seg = [(b, e, t) for i, ((b, e, _), t) in enumerate(zip(segler, veri["altyazi"])) if i in secili]
                elif kaynak_dil == dil:
                    hedef_seg = [x for i, x in enumerate(segler) if i in secili]
                elif dil == "en" and cozum and cozum.en_segler:
                    hedef_seg = list(cozum.en_segler)
                else:
                    hedef_seg = []
                tur = acmod.an_turu(self._gulme_orani(is_), aksiyon, ses_tepki, oyun_ani,
                                    is_.spike.neden == "tekrar")
                veri.update(acmod.yaz(dil, is_.kanal.gorunen, is_.kanal.platform, hedef_seg, is_.an, tur, hid,
                                      bool(facecam), oyun_b))

            # 2) puan (senin beğenilerine göre ayarlanır)
            oz = puan.ozellik_cikar(is_.spike.kat, is_.chat, is_.sure, ses, analiz.aksiyon,
                                    sum(len(t.split()) for _, _, t in segler), bool(facecam),
                                    veri.get("puan") if self.yazar.client else None)
            skor_ogr, neden = self.ogrenci.puanla(hid, is_.kanal.gorunen.lower(), oz)
            # ücretsiz kalite puanı (anın kendisi) + senin ✅/🗑 kararlarından öğrenilen zevk
            # izlenme verisi biriktikçe öğrenilen zevkin payı artar (en fazla %50)
            pay = min(0.5, 0.2 + 0.015 * len(self.ogrenci.kararlilar()))
            skor = kalite if not self.ogrenci.w else round((1 - pay) * kalite + pay * skor_ogr, 1)
            ogr = neden if neden.startswith("sevdiğin tarz") else ""
            neden = " · ".join(x for x in (kalite_neden, ogr) if x)
            if oyun_ani:   # oyundaki karakterin şaşkınlığı/çıldırması: bu klipler öne çıksın
                skor = min(10.0, round(skor + 0.5, 1))
            hedef_kok = "bekleyen" if skor >= en_dusuk else "dusuk_puan"
            # sadece iyi anlar video olur: yapay zekâ "boş an" dediyse ya da son kliplerin zayıf yarısındaysa atla
            yz = veri.get("puan") if self.yazar.client else None
            elendi = self._kalite_eler(skor, yz) or (
                "" if (yz is not None or harici) else
                self._bos_an_mi(is_, ses_tepki, oyun_anlari, yuz_t, oyun_ani, aksiyon))
            if elendi:
                log.info("klip elendi (%s): %s — puan %.1f", elendi, hid, skor)
                self.sayac["elenen"] = self.sayac.get("elenen", 0) + 1
                self._asama(is_.takip, None)
                continue

            # 3) video
            klasor = self.klasor / hedef_kok / hid
            klasor.mkdir(parents=True, exist_ok=True)
            ass = klasor / "yazi.ass"
            an = is_.an if self.cfg.get("yakinlasma", True) else None
            # yüz varsa: üstte yüz, altta oyun. Yoksa: tweet tarzı (ayardan "tek" de seçilebilir)
            # yüz varsa: varsayılan "pip" (oyun tam ekran, kamera sol üstte kutu); "yuz" = üstte kamera altta oyun
            # (eski kurulumların config.yaml dosyasında yuzlu_duzen: "pip" yazıyor: yeni tarz için yeni ayar adı)
            duzen = (str(self.cfg.get("yuz_duzeni", "yarim")) if facecam
                     else str(self.cfg.get("yuzsuz_duzen", "tweet")))
            ab = bool(self.cfg.get("ab_test", True))
            deney: dict[str, str] = {}
            if ab and facecam:   # A/B testi: hangi düzen daha çok izleniyor? (izlenmelerden kendisi öğrenir)
                duzen = self.performans.deney_sec("duzen", ["yarim", "pip", "yuz"])
            deney["duzen"] = duzen
            dram = False
            if not veri.get("baslik") and veri.get("kanca_yazi") and duzen != "pov":
                # gerçek söz yoksa ekrana merak uyandıran kanca ("Sonunu bekle 👀"); işe yarıyor mu A/B ile öğrenir
                # kanca HER videoda (kullanıcı isteği): ilk saniyede izleyiciyi tutar
                veri["baslik"] = veri["kanca_yazi"]
            if duzen == "yarim" and not veri.get("baslik"):
                # ortadaki beyaz bant boş kalmasın: gerçek bilgi ("Yayıncı · GTA 6"), uydurma cümle yok
                veri["baslik"] = str(veri.get("aciklama") or " · ".join(
                    x for x in (is_.kanal.gorunen, oyun_b["kisa"]) if x)).strip("“”\"")[:48]
            tepki = None   # "chat koptu" gibi ekrana yazı ASLA basılmaz (kullanıcı istemedi)
            if oyun_ani and not facecam and self.cfg.get("pov_duzeni", True) and oyun_b["ana"]:
                # karakter anı (kamerası olmayan yayın): oyun tam ekran, üstte GTA VI + pembe POV yazısı,
                # yayıncı konuştuysa altyazısı yine altta
                duzen = "pov"
                # ekranda uydurma POV cümlesi yok: sadece yayıncının gerçek sözü (varsa) yazılır
                tepki = None
            mp4 = klasor / f"{hid}.mp4"
            try:
                self._asama(is_.takip, f"🎞 video kurgulanıyor ({ad})")
                if duzen == "tweet":
                    sayfa = self._sayfa(h)
                    if not oyun_b["ana"] and OYUN.kisa.upper() in str(sayfa.get("ust", "")):
                        from .aciklama import tr_ek
                        k_ = oyun_b["kisa"]
                        sayfa["ust"] = ((tr_ek(k_, "in").upper() if k_ else "YAYININ") + " EN İYİ ANLARI"
                                        if dil == "tr" else f"{(k_ or 'STREAM').upper()} MOMENTS YOU NEED TO SEE")
                    ass_yaz(ass, is_.sure, veri.get("baslik", ""), f"🎥 {is_.kanal.kredi}", h.get("imza", ""), alt,
                            [], "tweet", sayfa, tepki)
                    await asyncio.to_thread(tweet_video, is_.kaynak, is_.ofset, is_.sure, mp4, ass,
                                            sayfa.get("profil_yol"), an)
                else:
                    ass_yaz(ass, is_.sure, veri.get("baslik", ""), f"🎥 {is_.kanal.kredi}", h.get("imza", ""), alt,
                            [] if duzen in ("pip", "pov", "yarim") else chat_pop, duzen, None, tepki)
                    # dramatik geçiş (siyah-beyaz + uğursuz ton): sadece ANİ şok/aksiyon anlarında, her videoda değil
                    from . import aciklama as _ac
                    _tur = _ac.an_turu(self._gulme_orani(is_), aksiyon, ses_tepki, oyun_ani,
                                       is_.spike.neden == "tekrar")
                    dram = bool(self.cfg.get("dram_efekt", True) and an is not None and zirve_db >= 10
                                and _tur in ("sok", "aksiyon"))
                    if dram and ab:   # uygun anlarda bile A/B: efektli mi efektsiz mi daha çok izleniyor?
                        dram = self.performans.deney_sec("dram", ["1", "0"]) == "1"
                        deney["dram"] = "1" if dram else "0"
                    if dram:
                        log.info("🎬 dramatik geçiş eklendi (ani %s anı, +%.0f dB): %s", _tur, zirve_db, hid)
                    await asyncio.to_thread(dikey_video, is_.kaynak, is_.ofset, is_.sure, mp4, ass, zoom,
                                            None if duzen == "pov" else facecam,
                                            an, bool(self.cfg.get("ilerleme_cubugu", False)), duzen, dram)
            finally:
                ass.unlink(missing_ok=True)
            if not await asyncio.to_thread(video_saglam_mi, mp4):
                log.warning("çıkan video boş/bozuk, atlandı: %s", hid)
                shutil.rmtree(klasor, ignore_errors=True)
                continue
            # ilk saniye kancası: olay 3. sn'den sonraysa, en çarpıcı an videonun başında bir kez gösterilir
            ek = 0.0
            # ilk saniye kancası HER uygun videoda: en çarpıcı an videonun başında bir kez gösterilir
            kanca_uygun = self.cfg.get("ilk_saniye_kancasi", True) and is_.an >= 2.0 and is_.sure - is_.an >= 1.5
            if kanca_uygun:
                from .kurgu import on_izleme
                ek = await asyncio.to_thread(on_izleme, mp4, is_.an)
            soz = (veri.get("aciklama") or "") if (veri.get("aciklama") or "").startswith("“") else ""
            await asyncio.to_thread(self._kapak, mp4, soz or is_.kanal.gorunen, is_.an + ek, is_.sure + ek,
                                    oyun_b["kisa"], dil)
            metin = paylasim_metni(veri, is_.kanal, dil)
            # en çok izlenen GTA 6 Shorts'larındaki popüler etiket (GTA ile ilgili olan) açıklamaya eklenir
            tr_et = [e for e in self.trend.populer_etiketler(6) if "gta" in e and e not in veri.get("hashtagler", [])
                     ] if oyun_b["ana"] else []
            if tr_et and veri.get("hashtagler"):
                veri["hashtagler"] = veri["hashtagler"][:3] + tr_et[:1] + veri["hashtagler"][3:]
            pm = platform_metinleri(veri, is_.kanal, dil)
            (klasor / "aciklama.txt").write_text(
                f"INSTAGRAM:\n{pm['instagram']}\n\nTIKTOK:\n{pm['tiktok']}\n\n"
                f"YOUTUBE BAŞLIK:\n{pm['youtube_baslik']}\n\nYOUTUBE AÇIKLAMA:\n{pm['youtube_aciklama']}\n",
                encoding="utf-8")
            (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
            sira, toplam = self.ogrenci.sira(hid)
            (klasor / "bilgi.json").write_text(json.dumps({
                "kanal": is_.kanal.anahtar, "yayinci": is_.kanal.gorunen, "platform": is_.kanal.platform,
                "hesap": ad, "dil": dil, "puan": skor, "neden": neden, "ozellikler": oz,
                "surum": SURUM, "sure": round(is_.sure, 1), "an_video": round(is_.an + ek + 0.1, 2), "deney": deney,
                "facecam": bool(facecam), "chat_kat": round(is_.spike.kat, 1), "kelimeler": is_.spike.kelimeler,
                "oyun": oyun_b.get("kategori", ""),
                "transkript": [t for _, _, t in segler],
                "altyazi_notu": "; ".join(dict.fromkeys(alt_not)) or (f"{len(alt)} satır altyazı" if alt else "")}, ensure_ascii=False, indent=1), encoding="utf-8")
            self.sayac["klip"] += 1
            if hedef_kok == "dusuk_puan":
                log.info("düşük puan (%.1f < %.1f), Telegram'a yollanmadı: %s", skor, en_dusuk, hid)
                continue
            if hid in await asyncio.to_thread(self._havuz_buda, ad):
                log.info("🧺 %s havuzdaki videolardan daha kötü, silindi (puan %.1f)", hid, skor)
                continue
            log.info("✅ klip hazır: %s (puan %.1f)", mp4, skor)
            konsol.yaz(f"✅ {ad}: yeni video hazır — {is_.kanal.gorunen}, puan {skor:.1f}")
            if not uretildi:
                uretildi = True
                self._kabul_gecmisi.append(time.time())
            self._asama(is_.takip, "📤 Telegram'a gönderiliyor")
            await self._gonder(klasor)
            self._anlik_paylas_mi(hid, ad, skor)

    def _baslik_metni(self, bilgi: dict, metin: str, hid: str) -> str:
        p = float(bilgi.get("puan", 0) or 0)
        # 10 üzerinden puan + 5 yıldız (yarım yıldızlarla), kısa ve anlaşılır
        dolu = int(round(p / 2 * 2)) / 2
        yildiz = "★" * int(dolu) + ("½" if dolu % 1 else "") + "☆" * (5 - int(dolu + 0.5))
        etiket = "🔥 Çok iyi" if p >= 8.5 else "👍 İyi" if p >= 7 else "· Orta"
        if self._durum_oku().get("sade"):   # /sade: sadece puan (video zaten mesajın kendisi)
            return f"{yildiz}  {p:.1f}/10"
        plat = str(bilgi.get("platform", "")).capitalize()
        ust = (f"{yildiz}  {p:.1f}/10  {etiket}\n"
               f"🎮 {bilgi.get('yayinci', '')}" + (f" · {plat}" if plat and plat.lower() not in ("merge", "sekme", "sarkac") else "")
               + f" · {bilgi.get('hesap', '')}")
        if bilgi.get("neden"):
            ust += f"\n💡 {bilgi['neden']}"
        if bilgi.get("altyazi_notu"):
            ust += f"\n📝 {bilgi['altyazi_notu']}"
        ust += "\n🔎 " + self._arama_etiketleri(bilgi, hid)
        return ust + "\n\n" + metin

    @staticmethod
    def _arama_etiketleri(bilgi: dict, hid: str) -> str:
        """Telegram'da dokununca o yayıncının / hesabın / günün bütün videolarını gösteren etiketler."""
        def tag(x):
            return re.sub(r"[^0-9a-zA-ZçğıöşüÇĞİÖŞÜ_]", "", str(x).replace(" ", "_"))[:30]
        gun = hid[:8] if hid[:8].isdigit() else zaman.now().strftime("%Y%m%d")
        parca = [tag(bilgi.get("yayinci", "")), tag(bilgi.get("hesap", "")), f"g{gun}"]
        return " ".join("#" + p_ for p_ in parca if p_)

    async def _gonder(self, klasor: Path) -> bool:
        """Klibi Telegram'a yolla. Olmazsa klasörde bekler, internet gelince tekrar denenir."""
        isaret = klasor / ".gonderildi"
        if isaret.exists():
            return True
        # aynı klip aynı anda iki kez yollanmasın (ilk gönderim sürerken tekrar deneme döngüsü de görebiliyor)
        if klasor.name in self._gonderiliyor:
            return True
        self._gonderiliyor.add(klasor.name)
        try:
            return await self._gonder_ic(klasor, isaret)
        finally:
            self._gonderiliyor.discard(klasor.name)

    async def _gonder_ic(self, klasor: Path, isaret: Path) -> bool:
        mp4s = list(klasor.glob("*.mp4"))
        if not mp4s or not self.bot.chat_id:
            return False
        try:
            bilgi = json.loads((klasor / "bilgi.json").read_text(encoding="utf-8"))
            metin = json.loads((klasor / "aciklama.json").read_text(encoding="utf-8")).get("instagram", "")
        except (OSError, ValueError):
            bilgi, metin = {}, ""
        try:
            mid = await self.bot.video_gonder(mp4s[0], self._baslik_metni(bilgi, metin, klasor.name), klasor.name,
                                              self._klip_butonlari(klasor.name, bilgi.get("kanal", "")))
        except Exception as e:  # noqa: BLE001
            log.warning("Telegram'a gönderilemedi, sonra tekrar denenecek: %r", e)
            return False
        try:   # Telegram'daki yeri: /bul ile bulup tekrar getirmek için (video diskten silinse de)
            with open(self.klasor / "telegram_dizin.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"hid": klasor.name, "mid": mid, "t": time.time(),
                                    "yayinci": bilgi.get("yayinci", ""), "hesap": bilgi.get("hesap", ""),
                                    "puan": bilgi.get("puan", 0), "neden": str(bilgi.get("neden", ""))[:120]},
                                   ensure_ascii=False) + "\n")
        except (OSError, TypeError):
            pass
        isaret.write_text("1")
        return True

    async def gonderici(self) -> None:
        """İnternet kopunca gönderilemeyen klipleri her dakika tekrar dener."""
        while True:
            await asyncio.sleep(60)
            for k in sorted((self.klasor / "bekleyen").glob("*")):
                if k.is_dir() and not (k / ".gonderildi").exists() and (k / "bilgi.json").exists():
                    if not await self._gonder(k):
                        break

    # ---------- telegram geri bildirim ----------
    def _klip_yeri(self, kid: str) -> tuple[str, Path] | None:
        """Klibin şu an nerede olduğu: bekleyen / hazir / paylasildi / dusuk_puan."""
        hesap = planmod.hid_hesap(kid)
        for yer, yol in (("bekleyen", self.klasor / "bekleyen" / kid),
                         ("hazir", self.klasor / "hazir" / hesap / kid),
                         ("paylasildi", self.klasor / "paylasildi" / hesap / kid),
                         ("dusuk_puan", self.klasor / "dusuk_puan" / kid)):
            if yol.exists() and list(yol.glob("*.mp4")):
                return yer, yol
        return None

    async def _onay(self, kid: str) -> str:
        await asyncio.to_thread(self.ogrenci.karar, kid, "onay")
        yer = self._klip_yeri(kid)
        if not yer:
            raise RuntimeError("bu klibin dosyası artık yok (silinmiş ya da çok eski) — yeni gelen kliplerde dene")
        hesap = planmod.hid_hesap(kid)
        hedef = self.klasor / "hazir" / hesap / kid
        if yer[0] == "paylasildi":
            return "Bu klip zaten paylaşılmış ✅"
        if yer[0] != "hazir":   # zaten sıradaysa taşımaya gerek yok
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(yer[1]), str(hedef))
        self.sayac["onay"] += 1
        n = len(self.plan.stok(hesap))
        return f"✅ Sıraya eklendi ({hesap}). Sırada {n} video var, {self._aralik():g} saatte bir paylaşılıyor."

    async def _sil(self, kid: str) -> None:
        await asyncio.to_thread(self.ogrenci.karar, kid, "sil")
        shutil.rmtree(self.klasor / "bekleyen" / kid, ignore_errors=True)

    YARDIM_BOLUM = {
        "ana": (
            "📋 KOMUTLAR — en çok kullanacakların\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "⭐ HER GÜN BAKILACAKLAR\n"
            "/durum — neler izleniyor, kaç klip çıktı\n"
            "/stok — hesaplarda kaç video hazır\n"
            "/plan — bugünün paylaşım saatleri\n"
            "/bugun — bugün paylaşılanlar\n"
            "/izlenme — dün kaç izlenme geldi\n"
            "/hafta — haftalık rapor (pazar 15:00 kendiliğinden de gelir)\n"
            "/kontrol — bugün her hesap her platformda kaç paylaşım yaptı (6/6), eksikse neden\n"
            "/yorumlar — videolara gelen yorumlar\n"
            "/yorumcevap — yorumlara otomatik cevap: durum, kapat, ac, simdi\n\n"
            "🔧 BİR ŞEY TERS GİDERSE\n"
            "/dene — paylaşım çalışıyor mu? (hiçbir şey yayınlamadan dener)\n"
            "/yorumkontrol — her hesapta yorumlar okunuyor mu\n"
            "/meta_tekrar — Meta engeli bitti: Instagram/Facebook'a tekrar dene\n"
            "/blender — 3D çizim programı kurulu mu\n"
            "/guncelle — yeni sürümü indir ve kur (hikaye çiziliyorsa bitince; hemen: /guncelle simdi)\n\n"
            "📂 DİĞER KOMUTLAR (dokun, açılsın)\n"
            "/info_hesap — hesap bağlama, anahtarlar\n"
            "/info_video — arena, hikaye, meme… video yaptırma\n"
            "/info_yayinci — yayıncı ekle / çıkar / yasakla\n"
            "/info_ayar — paylaşım sayısı, saatler, kalite ayarları\n"
            "/info_program — durdur, temizle, bul, sorun arama\n"
            "/info_hepsi — hepsi tek listede"),
        "hesap": (
            "🔑 HESAPLAR VE ANAHTARLAR\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔗 Bağlama\n"
            "/bagla — Instagram / Facebook / Threads / YouTube bağlama adımları\n"
            "/bagla youtube TR — o hesabın YouTube kanalını bağla (link + kod verir)\n"
            "/paylasim — hangi hesap nereye bağlı\n"
            "/dene — bağlantılar gerçekten çalışıyor mu (yayınlamadan)\n"
            "/meta_tekrar — Meta engeli kalktıysa beklemeyi bitir\n\n"
            "🗝 Ücretsiz anahtarlar\n"
            "/sesanahtar — Gemini ses anahtarları: kaç tane, hangisi çalışıyor\n"
            "/claude — Claude (Pro hesabı) bağlı mı; /claude dene · kapat · ac\n"
            "/sesdurum — ses kotası: bugün kaç ses okundu, hangi anahtar doldu, ne zaman yenilenir\n"
            "/sesanahtar AIza… — yeni ses anahtarı ekle (en fazla 10)\n"
            "/ytanahtar AIza… — YouTube yorumlarını okumak için Google API anahtarı\n\n"
            "💬 Yorumlar ve oylar\n"
            "/yorumkontrol — her hesapta her platformun yorumları okunuyor mu\n"
            "/oylar — hikaye dizilerinde A/B oyları kaç\n"
            "/yorumlar — son yorumlar: kim ne yazdı, kaç kalp\n"
            "/yorumcevap — yorumlara otomatik cevap (durum / kapat / ac / simdi)\n\n"
            "👤 Profil\n"
            "/profiller — her hesabın profil resmi ve açıklama yazıları (/profiller ARENA1)\n"
            "/hesap — TR / EN hesaplarını aç-kapat\n"
            "/isim @kullaniciadi · /ad Adın · /ustyazi BAŞLIK — videolardaki yazılar\n"
            "📷 Profil fotoğrafı: bota fotoğraf at, açıklamasına /profil yaz"),
        "video": (
            "🎬 VİDEO YAPTIRMA\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "(hepsi her gün kendiliğinden de yapılır; bunlar 'şimdi yap' içindir)\n\n"
            "⚔️ Arena (top dövüşleri)\n"
            "/arena ARENA1 — yeni dövüş videosu\n"
            "/arena ARENA2 goku naruto — istediğin iki karakter\n"
            "/arena durum — arena hesapları nereye bağlı, bugün kaç paylaşım gitti\n"
            "💡 Yorumda istenen maç yapılınca, isteyenin yorumu videonun altında görünür\n\n"
            "📖 Hikaye (Sen Karar Ver)\n"
            "/hikaye yeni — rastgele yeni hikaye yaz ve videosunu yap\n"
            "/hikaye yeni HIKAYE_EN — İngilizce hesap için\n"
            "/hikaye HIKAYE_TR dizi 2 — belirli bölümü yap\n"
            "/hikayesayi 6 9 — hikayede günde kaç PART, aynı anda en çok kaç dizi (+ dizilerin durumu)\n"
            "/cizgiornek — yeni çizgi film hikaye tarzından 3 örnek kare çizip gönderir\n"
            "/hikayetarz cizgi | 3d — hikaye videoları çizgi film tarzında mı, 3D (Blender) mi\n"
            "/bilgi HIKAYE_TR konu — 'Neden…?' bilgi videosu\n"
            "/sesdene — hikaye sesini dene\n"
            "/blender kalite yuksek — 3D çizim kalitesi (dusuk/orta/yuksek/ultra)\n\n"
            "🎲 Diğer\n"
            "/meme · /duello · /haftalik — meme, '1 mi 2 mi?', haftanın en iyileri\n"
            "/merge · /sekme · /sarkac — simülasyon videoları\n"
            "/uretim — bu video türlerini aç-kapat\n"
            "/tiktok — TikTok'a elle atmak için günün en iyileri"),
        "yayinci": (
            "🎮 YAYINCILAR\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "/yayinlar — şu an açık yayınlar (dokun: ⭐ sevdim / ⛔ istemiyorum)\n"
            "/oyun lol — otomatik bulunacak oyun (birden çok: /oyun gta6, lol · hepsi: /oyun hepsi)\n"
            "/twitch kaicenat — Twitch yayıncısı ekle, oyun fark etmez, yayın açınca hep izlenir\n"
            "/kick adinross — Kick yayıncısı ekle\n"
            "/youtube @IShowSpeed — YouTube kanalı ekle\n"
            "   ya da direkt yayının linkini at\n"
            "/cikar twitch xqc — listeden çıkar\n"
            "/yasakla xqc · /yasak_kaldir xqc — asla klipleme / yasağı kaldır\n"
            "/liste — eklediklerin ve yasaklılar\n"
            "/platform — Twitch / Kick / YouTube aç-kapat\n"
            "/izleyici — izleyici kliplerini şimdi çek\n"
            "/trend — YouTube'da şu an tutan GTA 6 Shorts'ları"),
        "ayar": (
            "⚙️ AYARLAR\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "📤 Paylaşım\n"
            "/gunluk 10 — her hesapta günde kaç paylaşım\n"
            "/saatler — hangi saatte hangi platforma\n"
            "/aralik 3 — kaç saatte bir\n"
            "/anlik 8.5 — bu puan ve üstü saat beklemeden hemen gitsin\n"
            "/tamotomatik — onayımı beklemeden paylaş (aç/kapat)\n"
            "/ikinci_bot — paylaşım kanalı (2. Telegram botu)\n\n"
            "🎯 Klip seçimi\n"
            "/kalite 7 — video olması için en düşük puan (0-10)\n"
            "/havuz 12 — her hesapta kaç yedek video tutulsun\n"
            "/sinir 25 — aynı anda kaç yayın izlensin\n"
            "/istatistik — neyi sevdiğini ne kadar öğrendim\n\n"
            "💬 Mesajlar\n"
            "/sade — kliplerde sadece video + puan · /detay — her şey\n"
            "/bildirim — bilgi mesajları aç/kapat"),
        "program": (
            "🛠 PROGRAM\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "/guncelle — yeni sürümü indir ve kur (hikaye çiziliyorsa bitince; hemen: /guncelle simdi)\n"
            "/duraklat · /devam — kliplemeyi durdur / başlat\n"
            "/sira — şu an hazırlanan klipler\n"
            "/kayit — her yayının kaydı çalışıyor mu\n"
            "/bul kaicenat — Telegram'a gelmiş eski videoyu bul\n"
            "/temizle — bilgisayardaki eski videoları sil\n"
            "/resim karakter link — arena karakterine resim ekle\n"
            "/blender guncelle — en yeni Blender'ı indir\n"
            "/info — ana liste"),
    }
    YARDIM = YARDIM_BOLUM["ana"]

    async def _komut(self, metin: str) -> str:
        parca = metin.strip().split(maxsplit=1)
        komut = parca[0].lower().split("@")[0] if parca[0].startswith("/") else ""
        arg = parca[1] if len(parca) > 1 else ""
        if not komut:   # komutsuz mesaj: içinde yayın linki varsa ekle
            return await self._ekle(metin) if kesif.kanal_coz(metin) and "." in metin else ""
        if komut.startswith("/info_") or komut in ("/info", "/komutlar", "/yardim", "/yardım", "/help"):
            b_ = (komut.split("_", 1)[1] if komut.startswith("/info_") else arg.strip().lower()) or "ana"
            b_ = {"hesaplar": "hesap", "anahtar": "hesap", "videolar": "video", "yayincilar": "yayinci",
                  "ayarlar": "ayar"}.get(b_, b_)
            if b_ == "hepsi":
                return "\n\n".join(self.YARDIM_BOLUM[k] for k in ("hesap", "video", "ayar"))[:3990]
            return self.YARDIM_BOLUM.get(b_, self.YARDIM)
        if komut in ("/kayit", "/kayıt"):
            if not self.izleyiciler:
                return "Şu an izlenen yayın yok."
            satir = ["📼 Kayıt durumu (her yayın)\n"]
            for iz in list(self.izleyiciler.values())[:30]:
                d = iz.kayit.durum()
                ikon = "🟢" if d["calisiyor"] and d["parca"] >= 2 else "🟡" if d["calisiyor"] else "🔴"
                ek = f"son parça {d['son_parca_sn']} sn önce" if d["son_parca_sn"] is not None else "parça yok"
                if d["ad_saat_farki"] is not None and abs(d["ad_saat_farki"] - (d["son_parca_sn"] or 0)) > 60:
                    ek += f" ⚠️ dosya saati {d['ad_saat_farki']} sn farklı"
                rk = iz.kayit.reklam_sayisi()
                if rk:
                    ek += f", 📺 {rk} reklam"
                satir.append(f"{ikon} {iz.kanal.gorunen} ({iz.kanal.platform}): {d['parca']} parça, {ek}"
                             + (f" — hata: {d['hata'][:80]}" if d["hata"] else ""))
            satir.append("\n🟢 kayıt var · 🟡 çalışıyor ama parça yok · 🔴 kayıt durmuş")
            if self.izleyiciler:
                satir.append(f"Klasör: {next(iter(self.izleyiciler.values())).kayit.klasor.parent}")
            return "\n".join(satir)
        if komut in ("/hikayesayi", "/hikayesayı"):
            d = self._durum_oku()
            sayilar = [int(x) for x in arg.split() if x.isdigit()]
            if sayilar:
                d["hikaye_n"] = max(1, min(12, sayilar[0]))
            if len(sayilar) > 1:
                d["hikaye_max"] = max(1, min(18, sayilar[1]))
            if sayilar:
                self._durum_yaz(d)
            return self._hikaye_plan_metni() + ("\n\nDeğiştirmek için: /hikayesayi 6 9  (günde 6 PART, "
                                                "aynı anda en çok 9 dizi)")
        if komut == "/havuz":
            d = self._durum_oku()
            if arg.strip().isdigit():
                d["havuz_yedek"] = max(0, min(60, int(arg)))
                self._durum_yaz(d)
            yedek = int(d.get("havuz_yedek") or self.cfg.get("havuz_yedek", 12))
            satir = [f"🧺 Hazır video havuzu: her hesapta (bugün kalan paylaşım + {yedek} yedek) en güzel video tutulur.",
                     "Yeni video daha iyiyse havuzdaki en kötüsü silinir, daha kötüyse kendisi silinir."]
            for h in self._hesaplar():
                if not h.get("arena"):
                    n = len(self._aday_listesi(h["ad"], -99.0))
                    satir.append(f"• {h['ad']}: {n} video hazır · bugün {self._kalan_saat(h['ad'])} paylaşım kaldı")
            satir.append("Yedek sayısını değiştirmek için: /havuz 12")
            if self._hikaye_havuz_acik():
                satir.append("\n" + self._hikaye_plan_metni())
            return "\n".join(satir)
        if komut in ("/sira", "/sıra", "/kuyruk"):
            return self._sira_metni()
        if komut == "/durum":
            satir = []
            for k, iz in self.izleyiciler.items():
                satir.append(f"• {iz.kanal.gorunen} ({iz.kanal.platform})" + (" 🤖" if iz.oto else " ⭐"))
            kanal = "\n".join(satir) or "— (şu an açık yayın yok)"
            return (f"{'⏸ DURAKLATILDI' if self.duraklat else '▶ Çalışıyor'}\n"
                    f"İzlenen yayınlar ({len(self.izleyiciler)}/{self._sinir()}"
                    + (f", senin sınırın {self._ust_sinir()} ama bilgisayar şu an bu kadarını kaldırıyor"
                       if self._sinir() < self._ust_sinir() else ", /sinir ile değiştir") + f"):\n{kanal}\n"
                    f"⭐ = senin eklediğin, 🤖 = otomatik bulunan\n\n"
                    f"⏱ {int((time.time() - self.basladi) / 60)} dakikadır açık\n"
                    f"💥 Chat patlaması: {self.sayac['patlama']} (kota dolu diye atlanan: {self.sayac['kotada']})\n"
                    f"🎬 Yapılan klip: {self.sayac['klip']} · zayıf diye elenen: {self.sayac['elenen']} "
                    f"(en az {self._hedef_puan():g}/10 puan gerekiyor, /kalite) · şu an hazırlanan: "
                    f"{self.sayac['isleniyor'] + self.kuyruk.qsize()}\n"
                    f"⚠️ Kesilemeyen: {self.sayac['kesilemedi']} · hata: {self.sayac['hata']}\n"
                    f"✅ Onayladığın: {self.sayac['onay']}\n"
                    + (f"😐 Chat hızlandı ama gülen yok diye atlanan: {self.sayac['zayif']}\n"
                       if self.sayac.get("zayif") else "")
                    + (f"📵 Kaydı hazır olmadığı için atlanan patlama: {self.sayac['kayitsiz']}\n"
                       if self.sayac.get("kayitsiz") else "")
                    + f"Altyazı: {self.yaziya.durum if self.yaziya else 'kapalı'}"
                    + (f"\n{self._cizim_ilerleme()}" if self._cizim_ilerleme() else "")
                    + (f"\nSon sorun: {self.son_sorun}" if self.son_sorun else "")
                    + ("\n\nℹ️ İlk klip genelde 15-30 dk içinde gelir (chat'in gerçekten patlaması lazım)."
                       if self.sayac["klip"] == 0 else ""))
        if komut in ("/yayinlar", "/yayınlar", "/sec", "/seç"):
            await self._yayin_menusu_gonder()
            return ""
        if komut == "/platform":
            await self.bot.butonlu(*self._platform_menusu())
            return ""
        if komut in ("/ikinci_bot", "/paylasim_botu", "/paylaşım_botu"):
            tok = arg.strip()
            if not re.fullmatch(r"\d{6,}:[A-Za-z0-9_\-]{30,}", tok):
                return ("📤 PAYLAŞIM KANALI KURULUMU\n1) Telegram'da @BotFather → /newbot → bir ad ver (ör. Klipçi Paylaşım)\n"
                        "2) Verdiği anahtarı buraya yaz:  /ikinci_bot 123456:ABC...\n3) Yeni bota /start yaz. Hepsi bu!")
            d = self._durum_oku()
            d["bot2_token"] = tok
            d.pop("bot2_chat", None)
            self._durum_yaz(d)
            self._bot2_kur(tok)
            g = asyncio.create_task(self.bot2.dinle())
            self._arka.add(g)
            return "✅ Paylaşım botu kuruldu. Şimdi YENİ bota gidip /start yaz."
        if komut in ("/uretim", "/üretim", "/simulasyon", "/simülasyon"):
            return self._uretim_komutu(arg)
        if komut in ("/tiktok", "/tt"):
            return await self._tiktok_listesi()
        if komut in ("/haftalik", "/haftalık", "/derleme"):
            g = asyncio.create_task(self.derleme_uret())
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "🏅 'Haftanın en iyi 5 anı' videosu hazırlanıyor (2-3 dk), bitince buraya gelecek."
        if komut in ("/duello", "/düello", "/hangisi"):
            g = asyncio.create_task(self.duello_uret())
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "🥊 'Hangisi daha komik? 1 mi 2 mi?' videosu hazırlanıyor (1-2 dk), bitince buraya gelecek."
        if komut in ("/izleyici", "/klipler"):
            from .izleyici_klip import indir, kick_klipleri, twitch_klipleri
            from .kayit import sure_olc
            from .spike import Spike
            n = await self._izleyici_klip_tara(indir, kick_klipleri, twitch_klipleri, sure_olc, Spike)
            return (f"🎞 {n} izleyici klibi indirildi, kurguya girdi (2-3 dk içinde gelir)." if n else
                    "🎞 Şu an yeni, yeterince izlenmiş izleyici klibi yok (30 dk'da bir kendisi tekrar bakıyor).")
        if komut in ("/merge", "/sekme", "/sarkac"):
            g = asyncio.create_task(self.merge_uret([komut.strip("/")]))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "🫧 Video hazırlanıyor (1-2 dk), bitince buraya gelecek."
        if komut in ("/sade", "/detay", "/detayli", "/detaylı"):
            d = self._durum_oku()
            d["sade"] = komut == "/sade"
            self._durum_yaz(d)
            return ("✅ Sade mod: kliplerde sadece video ve puan görünecek. Eski hâline dönmek için /detay"
                    if d["sade"] else "✅ Detaylı mod: puanın yanında yayıncı, neden ve açıklama da görünecek. Sade için /sade")
        if komut in ("/saatler", "/saat"):
            sabit = self._sabit_saatler()
            if not sabit:
                return f"Sabit saatler kapalı; {self._aralik():g} saatte bir paylaşılıyor."
            ikon = {"instagram": "📸", "facebook": "📘", "youtube": "▶️", "threads": "🧵"}
            satir = ["⏰ PAYLAŞIM SAATLERİ (Türkiye saati, her gün aynı)\n"]
            for h, lst in sabit.items():
                satir.append(f"[{h}] {len(lst)} video/gün")
                for saat, pl in lst:
                    satir.append(f"  {saat}  🎵" + "".join(ikon.get(p_, "") for p_ in pl))
                satir.append("")
            satir.append("🎵 TikTok her saatte (paylaşım kanalından elle). EN saatleri ABD izleyicisine göre.\n"
                         "Değiştirmek için config.yaml → paylasim_saatleri")
            return "\n".join(satir)
        if komut in ("/anlik", "/anlık"):
            try:
                n = float(arg.strip().replace(",", "."))
            except ValueError:
                return (f"⚡ Puanı {self._anlik_esik():g} ve üstü olan klipler saat beklemeden HEMEN paylaşılıyor "
                        f"(aynı hesaba en az 45 dk arayla).\nDeğiştirmek için: /anlik 9  ·  kapatmak için: /anlik 11")
            d = self._durum_oku()
            d["anlik_esik"] = n
            self._durum_yaz(d)
            return f"✅ Artık {n:g}+ puanlı klipler hemen paylaşılacak." if n <= 10 else "✅ Anında paylaşım kapatıldı."
        if komut in ("/dene", "/test_paylas", "/deneme"):
            g = asyncio.create_task(self._paylasim_denemesi())
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return ("🧪 Paylaşım denemesi başladı (1-3 dk). Hiçbir şey yayınlanmaz: Instagram'a gerçekten yüklenir ama "
                    "paylaşılmaz, diğerleri bağlantı kontrolü. Sonuç buraya gelecek.")
        if komut in ("/meta_tekrar", "/metatekrar"):
            d = self._durum_oku()
            d.pop("meta_engel", None)
            self._durum_yaz(d)
            self._son_tekrar = 0.0
            return ("✅ Meta engeli bekleme süresi sıfırlandı. Paylaşılamayan videolar birkaç dakika içinde tekrar "
                    f"denenecek ({len(self._durum_oku().get('tekrar') or [])} bekliyor).")
        if komut in ("/tamotomatik", "/tam_otomatik"):
            a = arg.strip().lower()
            if a in ("ac", "aç", "on", "kapat", "off"):
                d = self._durum_oku()
                d["tam_otomatik"] = a in ("ac", "aç", "on")
                self._durum_yaz(d)
            return ("🤖 Tam otomatik: " + ("AÇIK — her paylaşım saatinde en iyi klibi kendim seçip paylaşıyorum "
                                          "(senin ✅ bastıkların öncelikli)" if self._tam_otomatik()
                                          else "KAPALI — sadece senin ✅ bastıkların paylaşılır")
                    + "\n/tamotomatik ac · /tamotomatik kapat")
        if komut == "/aralik" or komut == "/aralık":
            try:
                n = float(arg.strip().replace(",", "."))
            except ValueError:
                return f"Şu an {self._aralik():g} saatte bir paylaşılıyor. Değiştirmek için: /aralik 3"
            if not 0.5 <= n <= 24:
                return "0.5 ile 24 saat arası yaz."
            d = self._durum_oku()
            d["aralik"] = n
            self._durum_yaz(d)
            return f"✅ Artık {n:g} saatte bir paylaşılacak (günde ~{self._gunluk()} video, hesap başına)."
        if komut in ("/bugun", "/bugün", "/paylasilanlar", "/paylaşılanlar"):
            return self._paylasim_ozeti(zaman.now().date(), "Bugün")
        if komut in ("/yorumlar", "/yorum"):
            return await asyncio.to_thread(self._yorum_raporu, False)
        if komut in ("/yorumcevap", "/cevap", "/yorumcevapla"):
            a_ = arg.strip().lower()
            if a_ in ("kapat", "kapa", "dur", "off"):
                d_ = self._durum_oku()
                d_["yorum_cevap_kapali"] = True
                self._durum_yaz(d_)
                return "⏸ Yorumlara otomatik cevap kapandı. Açmak için: /yorumcevap ac"
            if a_ in ("ac", "aç", "on", "baslat", "başlat"):
                d_ = self._durum_oku()
                d_.pop("yorum_cevap_kapali", None)
                self._durum_yaz(d_)
                return "✅ Yorumlara otomatik cevap açık."
            if a_ in ("simdi", "şimdi", "hemen"):
                oz = await asyncio.to_thread(self._yorum_cevap_tur)
                return (f"💬 {oz['cevap']} yoruma cevap yazıldı, Facebook'ta {oz['begeni']} beğeni, "
                        f"{oz['ilk']} videoya ilk yorum.\n\n") + \
                    self._yorum_cevap_durum()
            return self._yorum_cevap_durum()
        if komut in ("/izlenme", "/izlenmeler"):
            await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
            return self._hesap_izlenme()
        if komut == "/performans":
            await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
            return self.performans.rapor()
        if komut in ("/arena",) and arg.strip().lower() in ("durum", "rapor"):
            return self._arena_durum()
        if komut in ("/arena",):    # /arena  ·  /arena ARENA2  ·  /arena ARENA2 goku naruto
            p2 = arg.split()
            hes = p2[0].upper() if p2 and p2[0].upper() in self.ARENA_HESAP else ""   # (hikaye hesapları hariç)
            if hes and self.ARENA_HESAP[hes] == "satranc":
                p2 = p2[:1]                   # satranç: karakter yok, sadece yeni bulmaca videosu
            cift = None
            if hes and len(p2) >= 4:      # /arena ARENA4 fire mirror black hole dice -> 3-4 kişi aynı anda
                from .arena import yorum_isimleri
                kisiler_ = yorum_isimleri(" ".join(p2[1:]).replace(",", " "), self.ARENA_HESAP[hes])
                if len(kisiler_) >= 3:
                    kisiler_ = kisiler_[:4]
                    d_ = self._durum_oku()
                    d_.setdefault("arena_turnuva_kuyruk", {}).setdefault(hes, []).append(
                        {"id": f"elle_{int(time.time())}", "hesap": hes, "kisiler": kisiler_})
                    self._durum_yaz(d_)
                    g = asyncio.create_task(self.arena_uret(hes, 1))
                    self._arka.add(g)
                    g.add_done_callback(self._arka.discard)
                    return (f"⚔️ {len(kisiler_)}'lü kapışma hazırlanıyor ({', '.join(kisiler_)} aynı anda, son kalan kazanır)... "
                            "Bitince buraya gelecek.")
            if hes and len(p2) >= 3:
                from .arena import istek_bul
                bul = istek_bul([" ".join(p2[1:]).replace(",", " ")], self.ARENA_HESAP[hes])
                if not bul:
                    return "Karakterleri bulamadım. Örnek: /arena ARENA2 goku naruto"
                cift = (bul[0][0], bul[0][1])
            if not hes and not any(h.get("arena") for h in self._hesaplar(arena=True)):
                return ("Hiç arena hesabı bağlı değil. Önce bağla: /bagla instagram ARENA1 <anahtar> "
                        "(ARENA1 toplar EN, ARENA2 ünlüler EN, ARENA3 günlük tipler EN, ARENA4 toplar TR, ARENA5 ünlüler TR)")
            g = asyncio.create_task(self.arena_uret(hes, 1, cift))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "⚔️ Arena videosu hazırlanıyor (1-3 dk)... Bitince buraya gelecek."
        if komut in ("/kontrol", "/66", "/altialti"):
            dun = arg.strip().lower() in ("dun", "dün", "-1", "onceki", "önceki")
            return self._gunluk_kontrol(dun)
        if komut in ("/haftalik_rapor", "/hafta", "/haftalikrapor"):
            await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
            return self._haftalik_rapor()
        if komut in ("/oyun", "/oyunlar", "/kategori"):
            return self._oyun_ayarla(arg)
        if komut in ("/bul", "/ara"):
            return await self._bul(arg)
        if komut in ("/temizle", "/disk"):
            if not self._temizligi_baslat(sessiz=False):
                return "🧹 Temizlik zaten çalışıyor, bitince haber vereceğim."
            return ("🧹 Temizlik arka planda başladı (çok dosya varsa birkaç dakika sürebilir). "
                    "Bu sırada her şey normal çalışmaya devam eder; bitince kaç GB açıldığını yazacağım.")
        if komut in ("/hikaye",) and arg.split()[:1] == ["yeni"]:   # /hikaye yeni [HIKAYE_EN]: sıfırdan rastgele dizi
            p2 = arg.split()[1:]
            hes = p2[0].upper() if p2 and p2[0].upper() in self.HIKAYE_HESAP else "HIKAYE_TR"
            g = asyncio.create_task(self.hikaye_yeni(hes))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return ("✍️ İnternetteki en çok izlenen hikayeler araştırılıp yepyeni bir dizi yazılıyor, "
                    "sonra 1. bölümün videosu yapılacak. Bitince buraya gelecek.")
        if komut in ("/hikaye",):    # /hikaye  ·  /hikaye HIKAYE_TR  ·  /hikaye HIKAYE_TR son_yuz_lira 1
            p2 = arg.split()
            hes = p2[0].upper() if p2 and p2[0].upper() in self.HIKAYE_HESAP else ""
            diz = p2[1] if len(p2) > 1 else ""
            bol = p2[2] if len(p2) > 2 else ""
            if hes and not diz and not any(h["ad"] == hes for h in self._hesaplar(arena=True)):
                diz = self._hikaye_dizisi()
                bol = bol or "1"
            g = asyncio.create_task(self.hikaye_uret(hes, diz, bol))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "📖 Hikaye bölümü hazırlanıyor (2-4 dk)... Bitince buraya gelecek."
        if komut in ("/bilgi",):    # /bilgi  ·  /bilgi HIKAYE_TR  ·  /bilgi HIKAYE_TR siper_zikzak
            p2 = arg.split()
            hes = p2[0].upper() if p2 and not p2[0].islower() else ""
            bid = next((x for x in p2 if x.islower()), "")
            g = asyncio.create_task(self.bilgi_uret(hes, bid))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "🤔 Bilgi videosu hazırlanıyor... Bitince buraya gelecek."
        if komut in ("/resim", "/arenaresim"):   # arena karakterine resim ekle: /resim hulk https://...
            p2 = arg.split()
            if len(p2) < 2:
                return ("Kullanım: /resim <karakter> <resim linki>\nÖrnek: /resim hulk https://.../hulk.png\n"
                        "Karakter adları: python -m klipci.arena_resim_ekle --liste")
            try:
                from . import arena_resim_ekle
                yol = await asyncio.to_thread(arena_resim_ekle.ekle, p2[0], p2[1])
                return f"✅ {p2[0]} resmi kaydedildi ({yol.name}). Dövüşlerde artık bu resimle görünecek."
            except SystemExit as e:
                return f"❌ {e}"
            except Exception as e:  # noqa: BLE001
                return f"❌ Resim eklenemedi: {e!r}"
        if komut in ("/trend", "/trendler"):
            if self.trend.eski_mi(1):
                await self._trend_guncelle()
            adlar = list({iz.kanal.gorunen or iz.kanal.ad for iz in self.izleyiciler.values()})
            adlar += [planmod.yayinci_adi(x.name) for x in (self.klasor / "bekleyen").glob("*")][:50]
            return self.trend.ozet(list(dict.fromkeys(adlar)))
        if komut in ("/profiller", "/profil_resimleri"):   # profil resmi + banner + açıklamalar telefona gelsin
            from .profil_bilgi import HESAP_PROFIL, aciklama_html
            klasor = Path(__file__).resolve().parent.parent / "profil_resimleri"
            secim = arg.strip().upper()
            liste = [p_ for p_ in HESAP_PROFIL if not secim or p_["hesap"] == secim]
            if not liste:
                return "Hesap bulunamadı. Örnek: /profiller ARENA1  (hepsi için sadece /profiller)"
            for p_ in liste:
                pr = next(iter(klasor.glob(f"{p_['dosya']}_profil.*")), None)
                kp = next(iter(klasor.glob(f"{p_['dosya']}_kapak.*")), None)
                if pr:
                    await self.bot.foto_gonder(pr, f"🖼 {p_['isim']} — PROFİL RESMİ (Instagram, TikTok, YouTube, Facebook)")
                if kp:   # banner dosya olarak: Telegram fotoğrafı küçültür, YouTube en az 2048 px ister
                    await self.bot.belge_gonder(kp, f"🏞 {p_['isim']} — BANNER / KAPAK (YouTube kanal kapağı, "
                                                    "Facebook kapak fotoğrafı)")
                await self.bot.html(aciklama_html(p_))
            return ("✅ Hepsi gönderildi. Resme basılı tut → Kaydet. Yazılara dokununca kopyalanır, "
                    "hesabın 'Profili düzenle' kısmına yapıştır.")
        if komut in ("/sesdene",):     # hikaye sesini dene: video yapmadan, paylaşmadan, sadece ses dosyası gelir
            g = asyncio.create_task(self._ses_dene(arg.strip()))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return "🎙 Deneme sesi hazırlanıyor (yarım dakika)... Hiçbir hesapta paylaşılmaz, sadece buraya gelir."
        if komut in ("/ytanahtar", "/yt_anahtar"):    # yorum okumak için Google API anahtarı (ücretsiz)
            a = arg.strip().strip('"\'<>`')
            yol = self.kok / "youtube" / "api_anahtar.txt"
            if len(a) < 20:
                return ("YouTube yorumlarını okumak için ücretsiz Google API anahtarı:\n"
                        "console.cloud.google.com → üstten projeni seç (YouTube'u bağladığın proje) → "
                        "API'ler ve Hizmetler → Kimlik Bilgileri → + Kimlik bilgisi oluştur → API anahtarı → kopyala\n"
                        "Sonra buraya:  /ytanahtar ANAHTAR")
            yol.parent.mkdir(parents=True, exist_ok=True)
            eski = [x for x in (yol.read_text(encoding="utf-8").split() if yol.exists() else []) if x != a]
            yol.write_text("\n".join([a] + eski[:4]) + "\n", encoding="utf-8")
            from . import paylas as _p
            _p._YT_IYI_ANAHTAR = ""
            return "✅ YouTube API anahtarı kaydedildi. Kontrol için: /yorumkontrol"
        if komut in ("/yorumkontrol", "/yorum_kontrol"):
            return await asyncio.to_thread(self._yorum_kontrol)
        if komut in ("/oylar", "/oy"):
            return await asyncio.to_thread(self._oy_raporu)
        if komut in ("/hikayetarz", "/hikayetarzı"):
            from . import cizgi
            if arg.strip():
                try:
                    t = cizgi.tarz_yaz(arg)
                except ValueError:
                    return "Seç: /hikayetarz cizgi (elle çizilmiş çizgi film) ya da /hikayetarz 3d (Blender)"
                return ("✅ Hikaye tarzı: " + ("ÇİZGİ FİLM (Blender kullanılmaz, bilgisayar dinlenir). Sonraki "
                                               "hikaye videosundan itibaren." if t == "cizgi" else "3D (Blender)."))
            return (f"Hikaye tarzı: {'ÇİZGİ FİLM' if cizgi.tarz_oku() == 'cizgi' else '3D (Blender)'}\n"
                    "Değiştirmek için: /hikayetarz cizgi  ya da  /hikayetarz 3d")
        if komut in ("/cizgiornek", "/çizgiörnek", "/cizgi"):
            from . import cizgi2d
            klasor = self.kok / "cizgi_ornek"
            try:
                kareler = await asyncio.to_thread(cizgi2d.ornek_kareler, klasor)
            except Exception as e:  # noqa: BLE001
                log.warning("örnek kare çizilemedi: %r", e)
                kareler = []
            if not kareler:
                return "⚠️ Örnek kareler çizilemedi. Biraz sonra tekrar yaz: /cizgiornek"
            for k in kareler:
                try:
                    await self.bot.foto_gonder(k, f"🎨 Yeni hikaye tarzı örneği (sürüm {SURUM})")
                except Exception as e:  # noqa: BLE001
                    log.debug("örnek kare gönderilemedi: %r", e)
            return f"🎨 {len(kareler)} örnek kare gönderildi. Beğendiysen Claude'a yaz, videolara geçirelim."
        if komut in ("/blender", "/3d"):
            from . import hikaye3d
            parca = arg.strip().lower().split()
            if parca[:1] == ["kalite"]:
                if len(parca) < 2:
                    return (f"Şu anki kalite: {hikaye3d.kalite_oku().upper()}\n"
                            "• oto: (önerilen) hep YÜKSEK; A ve B dalları önceden çizilir, saatler boş kalmaz\n"
                            "• dusuk: hızlı, bulanık\n• orta: 720p, daha hızlı\n"
                            "• yuksek: net ve akıcı (ne kadar sürdüğü: /blender yazınca ölçülen hız)\n"
                            "• ultra: en temiz ışık/gölge, çok uzun sürer\nÖrnek: /blender kalite yuksek")
                try:
                    ad = hikaye3d.kalite_uygula(parca[1])
                except ValueError:
                    return "Böyle bir kalite yok. Seç: oto, dusuk, orta, yuksek, ultra"
                return f"✅ Kalite {ad.upper()} yapıldı. Sonraki hikaye videosundan itibaren geçerli.\n" + hikaye3d.durum_metni()
            if parca[:1] in (["guncelle"], ["güncelle"]) or (not hikaye3d.blender_bul() and parca[:1] in (["indir"], ["kur"])):
                ok = await asyncio.to_thread(hikaye3d.blender_indir, None, True)
                return ("✅ Blender indirildi ve kuruldu.\n" + hikaye3d.durum_metni()) if ok else \
                    "❌ Blender indirilemedi. Ayrıntı: logs\\klipci.log"
            return hikaye3d.durum_metni() + ("\n\nHemen indirmek için: /blender indir" if not hikaye3d.blender_bul() else "")
        if komut == "/claude":
            from . import claude_cli
            a = arg.strip().lower()
            if a in ("dene", "test"):
                return await asyncio.to_thread(claude_cli.dene)
            if a in ("kapat", "kapa"):
                claude_cli.ac_kapat(False)
                return "⏸ Claude kapatıldı: hikayeleri ücretsiz Gemini yazacak."
            if a in ("ac", "aç"):
                claude_cli.ac_kapat(True)
                return "▶️ Claude açıldı.\n" + claude_cli.durum()
            return claude_cli.durum()
        if komut in ("/sesdurum", "/seskota", "/kota"):
            return self._ses_anahtar_durumu()
        if komut in ("/sesanahtar",):   # ücretsiz Gemini anahtarı: hikaye seslendirmesi duygulu, oyuncu gibi
            from .hikaye import GEMINI_ANAHTAR_DOSYA
            a = arg.strip().strip('"\'<>`')
            if len(a) < 20:
                return (self._ses_anahtar_durumu() + "\n\n"
                        "Ücretsiz Gemini anahtarı: aistudio.google.com → 'Get API key' → "
                        "'Create API key' → kopyala → buraya yaz:  /sesanahtar anahtar\n"
                        "Birden fazla ekleyebilirsin; kotası biten anahtardan sonrakine geçilir.")
            from .hikaye import gemini_anahtarlari
            if a.lower() in ("sil", "temizle"):
                GEMINI_ANAHTAR_DOSYA.unlink(missing_ok=True)
                return "🗑 Bütün Gemini ses anahtarları silindi."
            ks = gemini_anahtarlari()
            if a in ks:
                return f"Bu anahtar zaten kayıtlı. Toplam {len(ks)} anahtar var."
            ks.append(a)
            GEMINI_ANAHTAR_DOSYA.write_text("\n".join(ks[-10:]) + "\n", encoding="utf-8")
            return (f"✅ Ses anahtarı eklendi. Toplam {len(ks[-10:])} anahtar var: birinin günlük ücretsiz kotası bitince "
                    "sıradakine geçilir, ses hep Gemini kalır.\nBaşka Google hesabından bir anahtar daha eklemek için "
                    "yine /sesanahtar <anahtar> yaz. Hepsini silmek için: /sesanahtar sil")
        if komut in ("/gorselanahtar", "/görselanahtar"):   # ücretsiz Pollinations anahtarı (görsel üretimi için)
            from .arena_resim_uret import ANAHTAR_DOSYA
            a = arg.strip().strip('"\'<>`')
            if len(a) < 10:
                return ("Ücretsiz görsel anahtarı: enter.pollinations.ai → Google ile giriş → 'API key' oluştur → "
                        "kopyala → buraya yaz:  /gorselanahtar anahtar")
            ANAHTAR_DOSYA.write_text(a, encoding="utf-8")
            return "✅ Görsel anahtarı kaydedildi. Karakter ve hikaye görselleri artık sıra beklemeden üretilecek."
        if komut in ("/bagla", "/bağla"):
            return await self._bagla(arg)
        if komut in ("/paylasim", "/paylaşım", "/otomatik"):
            return await asyncio.to_thread(self._paylasim_durumu)
        if komut in ("/bildirim", "/bildirimler"):
            a = arg.strip().lower()
            if a in ("ac", "aç", "on", "acik", "açık"):
                d = self._durum_oku()
                d["bildirim"] = True
                self._durum_yaz(d)
                return "🔔 Bilgi mesajları açıldı (açıldı, klip hazırlanıyor, stok raporu, altyazı durumu...)."
            if a in ("kapat", "kapa", "off", "kapali", "kapalı"):
                d = self._durum_oku()
                d["bildirim"] = False
                self._durum_yaz(d)
                return "🔕 Bilgi mesajları kapandı. Sadece videolar ve komutlarının cevapları gelecek."
            return (f"Bilgi mesajları şu an {'AÇIK 🔔' if self._bildirim_acik() else 'KAPALI 🔕'}.\n"
                    "/bildirim ac — aç · /bildirim kapat — kapat")
        if komut == "/kalite":
            if not arg.strip():
                return (f"Şu an sadece {self._hedef_puan():g}/10 ve üstü puan alan anlar video oluyor.\n"
                        f"Daha seçici: /kalite 8 · Daha çok video: /kalite 6")
            try:
                n = float(arg.strip().replace(",", "."))
            except ValueError:
                return "Sayı yaz: /kalite 7"
            if not 1 <= n <= 10:
                return "1 ile 10 arası bir puan yaz (önerilen 7)."
            d = self._durum_oku()
            d["kalite"] = n
            self._durum_yaz(d)
            return f"✅ Artık sadece {n:g}/10 ve üstü anlar video olacak."
        if komut in ("/sinir", "/sınır"):
            if not arg.strip():
                return (f"Üst sınır: {self._ust_sinir()} yayın. Şu an {self._sinir()} yayına izin var "
                        f"({len(self.izleyiciler)} tanesi açık). Kayıtlar akıcıysa kendisi artırır.\nDeğiştirmek için: /sinir 25")
            try:
                n = int(arg.strip())
            except ValueError:
                return "Sayı yaz: /sinir 25"
            if not 1 <= n <= 100:
                return "1 ile 100 arası bir sayı yaz."
            d = self._durum_oku()
            d["sinir"] = n
            self._durum_yaz(d)
            # hepsini birden açma: şu anki sayıdan devam, kayıtlar akıcıysa {n}'e kadar artar
            self.etkin_sinir = min(n, max(self.etkin_sinir or 6, 3))
            self._uyandir.set()
            not_ = "\n(40'ın üstü güçlü bilgisayar ister; kasarsa düşür.)" if n > 40 else ""
            return (f"✅ Artık aynı anda en fazla {n} yayın izlenecek.\n"
                    f"Şimdi {self.etkin_sinir} ile devam ediyor; kayıtlar akıcıysa birkaç dakikada bir 2 artar.{not_}")
        if komut in ("/ad", "/ustyazi", "/üstyazı", "/ustyazı"):
            parca = arg.split(maxsplit=1)
            if not parca:
                return ("Tweet tarzı videoların üst kısmı:\n/ad GTA 6 Anları — sayfa adı\n"
                        "/ustyazi GÜNÜMÜ GÜZELLEŞTİREN KLİPLER — büyük başlık\n"
                        "(sadece bir hesap için: /ustyazi en GTA 6 CLIPS THAT MADE MY DAY)\n"
                        "Profil fotoğrafı: bota fotoğraf at, açıklamasına /profil yaz.")
            hedef, metin = "*", arg.strip()
            if len(parca) == 2 and parca[0].upper() in {h["ad"] for h in self._hesaplar(hepsi=True)}:
                hedef, metin = parca[0].upper(), parca[1].strip()
            d = self._durum_oku()
            alan = "ad" if komut == "/ad" else "ust"
            sozluk = d.setdefault("sayfa", {}).setdefault(alan, {})
            if hedef == "*":
                sozluk.clear()
            sozluk[hedef] = metin
            self._durum_yaz(d)
            return f"✅ {'Sayfa adı' if alan == 'ad' else 'Üst başlık'}: “{metin}”" + ("" if hedef == "*" else f" ({hedef})")
        if komut in ("/guncelle", "/güncelle"):
            from . import guncelle as g
            var, yerel, uzak = await asyncio.to_thread(g.yeni_var_mi)
            if uzak is None:
                return "GitHub'a ulaşılamadı, sonra tekrar dene."
            if not var and arg.strip() != "zorla":
                return f"✅ En güncel sürüm kurulu ({yerel})."
            hemen = arg.strip().lower() in ("simdi", "şimdi", "zorla", "hemen")
            if getattr(self, "_cizim_var", 0) > 0 and not hemen:
                # hikaye videosu çizilirken yeniden başlarsa saatlerlik çizim boşa gider: bitince güncelle
                if not getattr(self, "_guncelleme_bekliyor", False):
                    self._guncelleme_bekliyor = True
                    self._guncelleme_gorevi = asyncio.get_running_loop().create_task(self._cizim_bitince_guncelle())
                return (f"🎬 Şu an hikaye videosu çiziliyor, yarıda kesilirse emek boşa gider. Bitince yeni sürüm "
                        f"({uzak}) kurulup program kendiliğinden yeniden başlayacak. Hemen kurmak istersen: /guncelle simdi")
            return await self._guncellemeyi_kur(yerel, uzak)
        if komut == "/gunluk":
            if not arg.strip().isdigit():
                return (f"Şu an her hesap için günde {self._gunluk()} paylaşım planlanıyor "
                        f"({len(self._hesaplar())} hesap = günde ~{self._gunluk() * len(self._hesaplar())} video).\n"
                        f"Değiştirmek için: /gunluk 12")
            n = max(1, min(30, int(arg.strip())))
            d = self._durum_oku()
            d["gunluk"] = n
            self._durum_yaz(d)
            return f"✅ Her hesap için günde {n} paylaşım (toplam ~{n * len(self._hesaplar())}). Yarının planından itibaren geçerli."
        if komut == "/meme":
            n = await self.meme_uret(int(arg) if arg.strip().isdigit() else 2)
            return f"🎭 {n} meme yapıldı, onayına geldi." if n else \
                "Meme yapacak oyun görüntüsü yok henüz (önce birkaç klip çıkması lazım)."
        if komut == "/plan":
            return self._plan_metni()
        if komut == "/stok":
            return self._stok_metni()
        if komut == "/hesap":
            await self.bot.butonlu(*self._hesap_menusu())
            return ""
        if komut == "/isim":
            parca = arg.split()
            if not parca:
                return "Örnek: /isim @gta6klipleri   (sadece bir hesap için: /isim en @gta6clips)\nKaldırmak için: /isim sil"
            d = self._durum_oku()
            imza = d.setdefault("imza", {})
            hedef = "*"
            if len(parca) >= 2 and parca[0].upper() in {h["ad"] for h in self._hesaplar(hepsi=True)}:
                hedef, parca = parca[0].upper(), parca[1:]
            yeni = "" if parca[0].lower() in ("sil", "yok", "-") else parca[0]
            if yeni and not yeni.startswith("@"):
                yeni = "@" + yeni
            if hedef == "*":
                imza.clear()
            imza[hedef] = yeni
            self._durum_yaz(d)
            kim = "tüm hesaplar" if hedef == "*" else hedef
            return f"✅ {kim}: videonun altına " + (f"“{yeni}” yazılacak." if yeni else "isim yazılmayacak.")
        if komut in ("/istatistik", "/zevk"):
            return self.ogrenci.ozet()
        if komut in ("/twitch", "/kick", "/youtube", "/yt"):
            if not arg.strip():
                ornek = {"/twitch": "kaicenat", "/kick": "adinross"}.get(komut, "@IShowSpeed")
                return f"Örnek: {komut} {ornek}"
            platform = {"/yt": "youtube"}.get(komut, komut[1:])
            sonuc = []
            for ad in arg.replace(",", " ").split():   # birden çok isim: /twitch kaicenat xqc
                sonuc.append(await self._ekle(f"{platform} {ad}"))
            return "\n".join(sonuc)
        if komut == "/ekle":
            return await self._ekle(arg) if arg else "Örnek: /ekle kick adinross  ya da  /ekle https://twitch.tv/kaicenat"
        if komut in ("/cikar", "/çıkar", "/sil"):
            kc = kesif.kanal_coz(arg)
            if not kc:
                return "Örnek: /cikar twitch xqc"
            platform, ad = kc
            d = self._durum_oku()
            ekli = d.setdefault("ekli", {}).setdefault(platform, [])
            if ad in ekli:
                ekli.remove(ad)
            d.setdefault("cikarilan", {}).setdefault(platform, [])
            if ad not in d["cikarilan"][platform]:
                d["cikarilan"][platform].append(ad)
            self._durum_yaz(d)
            for anahtar, iz in list(self.izleyiciler.items()):
                if iz.kanal.platform == platform and not iz.oto and ad.lower().lstrip("@") in (
                        iz.kanal.ad.lower(), iz.kanal.gorunen.lower()):
                    await self._birak(anahtar)
            return f"🗑 {ad} ({platform}) listeden çıkarıldı. (Otomatik bulunursa yine izlenebilir; hiç istemiyorsan /yasakla {ad.lstrip('@')})"
        if komut == "/yasakla":
            ad = (kesif.kanal_coz(arg) or ("", arg.strip()))[1].lower().lstrip("@")
            if not ad:
                return "Örnek: /yasakla xqc"
            d = self._durum_oku()
            if ad not in d.setdefault("yasakli", []):
                d["yasakli"].append(ad)
            self._durum_yaz(d)
            for anahtar, iz in list(self.izleyiciler.items()):
                if ad in (iz.kanal.ad.lower(), iz.kanal.gorunen.lower()):
                    await self._birak(anahtar)
            return f"⛔ {ad} yasaklandı, bir daha kliplenmeyecek."
        if komut in ("/yasak_kaldir", "/yasakkaldir"):
            ad = arg.strip().lower().lstrip("@")
            d = self._durum_oku()
            if ad in (d.get("yasakli") or []):
                d["yasakli"].remove(ad)
                self._durum_yaz(d)
                return f"✅ {ad} yasağı kaldırıldı."
            return f"{ad} yasaklılarda yok (config.yaml'daki yasaklıları oradan silmen lazım)."
        if komut == "/liste":
            out = []
            for p in ("twitch", "kick", "youtube"):
                lst = self._liste(p)
                out.append(f"{p.capitalize()}: " + (", ".join(lst) if lst else "—"))
            yas = sorted(self._yasaklar())
            out.append("⛔ Yasaklı: " + (", ".join(yas) if yas else "—"))
            out.append(f"\n🤖 Otomatik bulma: {'açık' if self.oto_acik else 'kapalı'} "
                       f"({', '.join(self.kesifler) or '-'}), en az {self.en_az_izleyici} izleyici")
            return "\n".join(out)
        if komut == "/duraklat":
            self.duraklat = True
            for a in list(self.izleyiciler):
                await self._birak(a)
            return "⏸ Duraklatıldı. /devam ile tekrar başlar."
        if komut == "/devam":
            self.duraklat = False
            self._kapali.clear()
            self._uyandir.set()
            return "▶ Devam ediyor, yayınlar aranıyor..."
        return self.YARDIM

    async def _guncellemeyi_kur(self, yerel: str, uzak: str) -> str:
        from . import guncelle as g
        try:   # haber mesajı gitmese de güncelleme yapılsın
            await self.bot.mesaj(f"⬇️ Yeni sürüm indiriliyor: {yerel} → {uzak} ...")
        except Exception as e:  # noqa: BLE001
            log.warning("güncelleme mesajı gönderilemedi: %r", e)
        try:
            n = await asyncio.to_thread(g.guncelle, {"baslat.bat"})
            await asyncio.to_thread(g.paketleri_kur)
        except Exception as e:  # noqa: BLE001
            self._guncelleme_bekliyor = False
            return f"Güncelleme olmadı: {e!r}"
        try:
            await self.bot.mesaj(f"✅ Güncellendi ({n} dosya). Program yeniden başlıyor, 1 dk içinde geri gelir.")
        except Exception as e:  # noqa: BLE001
            log.warning("güncelleme mesajı gönderilemedi: %r", e)
        asyncio.get_running_loop().call_later(2, self._yeniden_baslat)
        return ""

    async def _cizim_bitince_guncelle(self, en_cok_sn: float = 6 * 3600) -> None:
        """/guncelle hikaye çizilirken yazıldıysa: çizim bitince (en çok 6 saat beklenir) güncelle ve yeniden başla.
        Beklerken yeni hikaye çizimine başlanmaz."""
        from . import guncelle as g
        bas = time.time()
        while getattr(self, "_cizim_var", 0) > 0 and time.time() - bas < en_cok_sn:
            await asyncio.sleep(30)
        try:
            var, yerel, uzak = await asyncio.to_thread(g.yeni_var_mi)
            if uzak is None or not var:
                self._guncelleme_bekliyor = False
                return
            cevap = await self._guncellemeyi_kur(yerel, uzak)
            if cevap:
                await self.bot.mesaj(cevap)
        except Exception as e:  # noqa: BLE001
            self._guncelleme_bekliyor = False
            log.warning("bekleyen güncelleme yapılamadı: %r", e)

    def _yeniden_baslat(self) -> None:
        """Kayıtları kapat, 3 koduyla çık: BASLAT.bat bunu görünce programı yeniden açar."""
        import os
        for iz in list(self.izleyiciler.values()):
            try:
                iz.kayit.durdur()
            except Exception:  # noqa: BLE001
                pass
        try:
            (self.kok / "klipci.pid").unlink(missing_ok=True)
        except OSError:
            pass
        os._exit(3)

    POZ_ADLARI = {"": "", "normal": "", "duz": "", "düz": "", "saldiri": "saldiri", "saldırı": "saldiri",
                  "vurus": "saldiri", "hasar": "hasar", "acı": "hasar", "aci": "hasar", "ozel": "ozel", "özel": "ozel"}

    async def _foto_geldi(self, veri: bytes, aciklama: str = "") -> str:
        """Fotoğraf + açıklama: '/profil' ya da '/resim <karakter> [poz]' (Gemini'de yaptığın poz resmi)."""
        p = aciklama.split()
        if p and p[0].lower() in ("/resim", "/poz"):
            if len(p) < 2:
                return "Örnek: fotoğrafın açıklamasına  /resim bodybuilder saldiri  yaz (poz: normal, saldiri, hasar, ozel)"
            poz = self.POZ_ADLARI.get(p[2].lower(), None) if len(p) > 2 else ""
            if poz is None:
                return "Poz adı şunlardan biri olmalı: normal, saldiri, hasar, ozel"
            import tempfile
            from . import arena_resim_ekle
            with tempfile.TemporaryDirectory() as td:
                yol = Path(td) / "foto.jpg"
                yol.write_bytes(veri)
                try:
                    h = await asyncio.to_thread(arena_resim_ekle.ekle, p[1], str(yol), True, False, poz)
                except SystemExit as e:
                    return f"❌ {e}"
            try:   # Gemini'den gelen resimler sağa bakar (istemde öyle istiyoruz): normal pozla yön bilgisini güncelle
                if poz:
                    raise ValueError("poz resmi: yön, normal resimden gelir")
                from .arena_resim_uret import KLASOR
                yy = KLASOR / "yonler.json"
                yonler = json.loads(yy.read_text(encoding="utf-8")) if yy.exists() else {}
                kid = h.stem.split("_")[0] if poz else h.stem
                yonler[kid] = "sag"
                yy.write_text(json.dumps(yonler, ensure_ascii=False, indent=1), encoding="utf-8")
            except (OSError, ValueError):
                pass
            return f"✅ {p[1]} {'(' + poz + ' pozu) ' if poz else ''}kaydedildi: {h.name}. Dövüşlerde artık bu görünecek."
        return await self._profil_kaydet(veri)

    async def _profil_kaydet(self, veri: bytes) -> str:
        """Telegram'dan gelen fotoğrafı tweet tarzı videoların profil resmi yap."""
        hedef = self.klasor / "profil.jpg"
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_bytes(veri)
        return "✅ Profil fotoğrafı kaydedildi. Tweet tarzı videolarda yuvarlak olarak görünecek."

    # ---------- butonlu menüler ----------
    def _platform_menusu(self) -> tuple[str, list]:
        sat = []
        for p, ad in (("twitch", "Twitch"), ("kick", "Kick"), ("youtube", "YouTube")):
            ac = self._platform_acik_mi(p)
            sat.append({"text": f"{'✅' if ac else '❌'} {ad}", "callback_data": f"pl:{p}"})
        oto = self._oto_acik_mi()
        klavye = [sat, [{"text": ("🤖 Otomatik bul: AÇIK" if oto else "⭐ Sadece benim seçtiklerim"),
                         "callback_data": "pl:oto"}]]
        metin = ("📡 Hangi platformlara bakayım?\n"
                 "Dokununca açılır/kapanır.\n\n"
                 f"🤖 Otomatik bul AÇIK: en çok izlenen {self._oyun_metni()} yayınlarını kendim seçerim (+ senin eklediklerin).\n"
                 "⭐ Sadece benim seçtiklerim: sadece /yayinlar'dan ⭐ yaptıklarını izlerim.")
        return metin, klavye

    def _yayin_menusu(self) -> tuple[str, list]:
        izlenen = set(self.izleyiciler)
        yasak = self._yasaklar()
        klavye = []
        for k, izl in self.son_bulunan[:30]:
            ekli = (k.tutamac or k.ad) in self._liste(k.platform)
            yasakli = k.ad.lower() in yasak or k.gorunen.lower() in yasak
            ikon = "⛔" if yasakli else "⭐" if ekli else "👁" if k.anahtar in izlenen else "➕"
            kisa = {"twitch": "TW", "kick": "KICK", "youtube": "YT"}[k.platform]
            izl_s = f"{izl / 1000:.1f}K" if izl >= 1000 else str(izl)
            ad = k.ad if k.platform != "youtube" else (k.tutamac or "@" + k.gorunen.replace(" ", ""))
            klavye.append([
                {"text": f"{ikon} {k.gorunen[:18]} · {kisa} · {izl_s}", "callback_data": f"ek:{k.platform}:{ad}"[:64]},
                {"text": "⛔", "callback_data": f"ya:{k.platform}:{ad}"[:64]},
            ])
        klavye.append([{"text": "🔄 Yenile", "callback_data": "yy:"}, {"text": "📡 Platformlar", "callback_data": "pm:"}])
        ne_zaman = int((time.time() - self.son_tarama) / 60) if self.son_tarama else None
        metin = (f"🎮 Şu an açık {self._oyun_metni()} yayınları ({len(self.son_bulunan)})"
                 + (f" — {ne_zaman} dk önce" if ne_zaman else "") + "\n\n"
                 "Dokun: ⭐ izle listeme ekle (tekrar dokun: çıkar) · ⛔ asla klipleme\n"
                 "👁 = şu an izleniyor · ➕ = izlenmiyor")
        if not self.son_bulunan:
            metin += "\n\n(Hiç yayın bulunamadı — platformlar kapalı olabilir ya da internet sorunu var.)"
        return metin, klavye

    def _hesap_menusu(self) -> tuple[str, list]:
        acik = {h["ad"] for h in self._hesaplar()}
        sat = [{"text": f"{'✅' if h['ad'] in acik else '❌'} {h['ad']} ({h['dil']})", "callback_data": f"hs:{h['ad']}"}
               for h in self._hesaplar(hepsi=True)]
        imzalar = "\n".join(f"{h['ad']}: {h['imza'] or '(yok)'}" for h in self._hesaplar(hepsi=True))
        return (f"👤 Hesaplar — her açık hesap için ayrı dilde video + açıklama üretilir.\n\n"
                f"Videonun altındaki isim:\n{imzalar}\n\nDeğiştirmek için: /isim @kullaniciadi  "
                f"(sadece birine: /isim tr @x)"), [sat]

    async def _yayin_menusu_gonder(self) -> None:
        if time.time() - self.son_tarama > 120:
            try:
                await self._tara(40)
            except Exception as e:  # noqa: BLE001
                log.warning("tarama hatası: %r", e)
        await self.bot.butonlu(*self._yayin_menusu())

    def _hep_izleniyor_mu(self, kanal: str) -> bool:
        platform, _, ad = str(kanal).partition(":")
        return bool(ad) and ad.lower() in [x.lower() for x in self._liste(platform)]

    def _klip_butonlari(self, kid: str, kanal: str) -> list | None:
        """Klip mesajının düğmeleri: her zamankiler + (Twitch/Kick klibiyse) ⭐ Hep izle / ❌ Hep izleme."""
        platform, _, ad = str(kanal).partition(":")
        if platform not in ("twitch", "kick") or not ad:
            return None
        hep = self._hep_izleniyor_mu(kanal)
        return [
            [{"text": "📤 Hemen paylaş", "callback_data": f"hp:{kid}"[:64]},
             {"text": "✅ Sıraya ekle", "callback_data": f"ok:{kid}"[:64]}],
            [{"text": "😍 Bayıldım", "callback_data": f"by:{kid}"[:64]},
             {"text": "👍 Beğendim", "callback_data": f"bg:{kid}"[:64]},
             {"text": "👎", "callback_data": f"sil:{kid}"[:64]}],
            [{"text": f"❌ {ad} hep izlenmesin" if hep else f"⭐ {ad} hep izlensin",
              "callback_data": (f"hk:{platform}:{ad}" if hep else f"hi:{platform}:{ad}")[:64]}],
        ]

    async def _buton(self, data: str) -> tuple:
        tur, _, kalan = data.partition(":")
        if tur in ("hi", "hk"):   # ⭐ bu yayıncıyı hep izle / ❌ artık hep izleme (oyun fark etmez)
            platform, _, ad = kalan.partition(":")
            if tur == "hi":
                cevap = await self._ekle(f"{platform} {ad}")
                yeni = [[{"text": f"❌ {ad} hep izlenmesin", "callback_data": f"hk:{platform}:{ad}"[:64]}]]
            else:
                cevap = await self._komut(f"/cikar {platform} {ad}")
                yeni = [[{"text": f"⭐ {ad} hep izlensin", "callback_data": f"hi:{platform}:{ad}"[:64]}]]
            await self.bot.mesaj(cevap)
            return (cevap, None, yeni)
        if tur == "pl":
            d = self._durum_oku()
            if kalan == "oto":
                d["oto"] = not self._oto_acik_mi()
                cevap = "Otomatik bulma " + ("açıldı 🤖" if d["oto"] else "kapandı — sadece senin seçtiklerin ⭐")
            else:
                d.setdefault("platform", {})[kalan] = not self._platform_acik_mi(kalan)
                cevap = f"{kalan} " + ("açıldı ✅" if d["platform"][kalan] else "kapandı ❌")
                if not d["platform"][kalan]:
                    for a, iz in list(self.izleyiciler.items()):
                        if iz.kanal.platform == kalan:
                            await self._birak(a)
            self._durum_yaz(d)
            self._uyandir.set()
            return (cevap, *self._platform_menusu())
        if tur == "by":   # 😍 bayıldım: en güçlü sinyal — öğren, yayıncıyı öne çıkar, klibi ilk sıraya al
            nedenler = await asyncio.to_thread(self.ogrenci.bayildi, kalan)
            d = self._durum_oku()
            fav = d.setdefault("favori", {})
            y = planmod.yayinci_adi(kalan)
            fav[y] = fav.get(y, 0) + 1
            self._durum_yaz(d)
            if self._klip_yeri(kalan) and (self._klip_yeri(kalan) or ("",))[0] == "bekleyen":
                await self._onay(kalan)
            ne = " + ".join(nedenler) if nedenler else "bu tarz an"
            cevap = (f"😍 Anladım! Bundan sonra böyle videolar öne çıkacak: {ne}"
                     f"{f' · {y} kliplerine öncelik' if y else ''}. Bu klip de ilk paylaşım saatinde gidiyor.")
            await self.bot.mesaj(cevap)
            return (cevap, None, [[{"text": "😍 Bayıldın — öğrenildi", "callback_data": "x:"}]])
        if tur == "bg":   # 👍 beğendim: zevkini öğren, klip yerinde kalsın (sonra paylaşabilirsin)
            await asyncio.to_thread(self.ogrenci.karar, kalan, "onay")
            return ("👍 Not aldım, bu tarzı seviyorsun", None,
                    [[{"text": "📤 Hemen paylaş", "callback_data": f"hp:{kalan}"[:64]},
                      {"text": "✅ Sıraya ekle", "callback_data": f"ok:{kalan}"[:64]}],
                     [{"text": "👍 Beğendin", "callback_data": "x:"}]])
        if tur == "hp":   # 📤 hemen paylaş — hemen cevap ver, yükleme arka planda (bitince sonuç mesajı gelir)
            planda = self.plan.bul(kalan)
            if (self._klip_yeri(kalan) or ("",))[0] == "paylasildi" or (
                    planda and planda[2].get("durum") in ("gonderildi", "paylasildi")):
                return ("Bu klip zaten paylaşılmış ✅", None, [[{"text": "✅ Paylaşıldı", "callback_data": "x:"}]])
            await self._onay(kalan)
            g = asyncio.create_task(self._hemen_paylas(kalan))
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return ("⏳ Paylaşılıyor", None,
                    [[{"text": "⏳ Yükleniyor… bitince sonuç mesajı gelecek", "callback_data": "x:"}]])
        if tur == "tt":   # paylaşım kanalında: TikTok'a da paylaştım
            await asyncio.to_thread(self.plan.platform_isaretle, kalan, "tiktok", "✅")
            return ("🎵 TikTok ✅", None, [[{"text": "🎵 TikTok'a paylaşıldı ✅", "callback_data": "x:"}]])
        if tur in ("pd", "pa"):
            hid = kalan
            hesap = planmod.hid_hesap(hid)
            if tur == "pd":
                await asyncio.to_thread(self.plan.paylasildi, hesap, hid)
                return ("Süper, paylaşıldı olarak işaretlendi ✅", None,
                        [[{"text": "✅ Paylaşıldı", "callback_data": "x:"}]])
            self.plan.isaretle(hid, "atlandi")
            return ("Atlandı ⏭ (stokta kalır)", None, [[{"text": "⏭ Atlandı", "callback_data": "x:"}]])
        if tur == "hs":
            d = self._durum_oku()
            kapali = set(d.get("hesap_kapali") or [])
            kapali ^= {kalan}
            if len(kapali & {h["ad"] for h in self._hesaplar(hepsi=True) if not h["arena"]}) >= \
                    len([h for h in self._hesaplar(hepsi=True) if not h["arena"]]):
                return ("En az bir hesap açık kalmalı", None, None)
            d["hesap_kapali"] = sorted(kapali)
            self._durum_yaz(d)
            return (f"{kalan} " + ("kapandı" if kalan in kapali else "açıldı"), *self._hesap_menusu())
        if tur == "pm":
            return ("", *self._platform_menusu())
        if tur == "yy":
            await self._tara(40)
            return ("Yenilendi 🔄", *self._yayin_menusu())
        if tur in ("ek", "ya"):
            platform, _, ad = kalan.partition(":")
            if tur == "ya":
                cevap = await self._komut(f"/yasakla {ad}")
            elif ad in self._liste(platform):
                cevap = await self._komut(f"/cikar {platform} {ad}")
            else:   # listedeki yayın zaten açık: tekrar kontrol etmeye gerek yok (hızlı)
                cevap = await self._ekle(f"{platform} {ad}", canli_biliniyor=True)
            return (cevap.split("\n")[0][:190], *self._yayin_menusu())
        return ("", None, None)

    async def _ekle(self, metin: str, canli_biliniyor: bool = False) -> str:
        kc = kesif.kanal_coz(metin)
        if not kc:
            return "Anlayamadım. Örnek: /ekle kick adinross  ya da linki at: https://twitch.tv/kaicenat"
        platform, ad = kc
        d = self._durum_oku()
        ekli = d.setdefault("ekli", {}).setdefault(platform, [])
        if ad not in ekli:
            ekli.append(ad)
        cik = (d.get("cikarilan") or {}).get(platform) or []
        if ad in cik:
            cik.remove(ad)
        y = d.get("yasakli") or []
        if ad.lower().lstrip("@") in y:
            y.remove(ad.lower().lstrip("@"))
        self._durum_yaz(d)
        self._kapali.pop(f"{platform}:{ad.lower()}", None)
        canli = None
        if canli_biliniyor:
            canli = True
        elif platform == "kick":
            b = await asyncio.to_thread(kesif.kick_bilgi, ad)
            canli = bool(b and b.get("canli")) if b else None
        elif platform == "twitch":
            canli = await asyncio.to_thread(kesif.yayinda_mi, kesif.Kanal("twitch", ad))
        else:
            canli = bool(await asyncio.to_thread(kesif.youtube_kanal_canli, ad))
        self._uyandir.set()
        durum = ("🔴 şu an yayında, hemen izlemeye başlıyorum" if canli
                 else "⚫ şu an yayında değil, açtığı an izlemeye başlayacağım" if canli is False
                 else "kanal bilgisine ulaşılamadı, yine de listeye ekledim")
        dolu = len(self.izleyiciler) >= self._sinir()
        ek = "\n⚠️ İzleme sınırı dolu; yer açılınca girer (/sinir ile artırabilirsin)." if dolu and canli else ""
        return f"✅ {ad} ({platform}) eklendi — {durum}.{ek}"

    # ---------- günlük paylaşım planı ----------
    async def planci(self) -> None:
        """Her dakika: bugünün planı var mı, saati gelen paylaşım var mı, akşam stok raporu, günlük trend."""
        son_rapor, son_trend, son_meme = "", 0.0, self._durum_oku().get("son_meme", "")
        son_surum_kontrol = 0.0
        while True:
            try:
                simdi = zaman.now()
                self._planci_son, self._planci_is = time.time(), "plan"   # /kontrol: döngü takıldı mı görünsün
                hesaplar = [h["ad"] for h in self._hesaplar(arena=True)]
                adet = self._gunluk()
                self.plan.plan_yap(simdi.date(), hesaplar, adet, simdi, self._aralik(), self._tam_otomatik(),
                                   self._sabit_saatler())
                for hesap, it in self.plan.zamani_gelenler(simdi):
                    if not it.get("hid"):   # tam otomatik: şu an elimizdeki en iyi klibi seç
                        hid, neden = await asyncio.to_thread(self._en_iyi_aday, hesap, True)
                        if hid:
                            log.info("🏆 %s %s için en güzel bulduğum: %s (%s)", it.get("saat"), hesap, hid, neden)
                        if not hid and hesap not in self.ARENA_HESAP and hesap not in self.HIKAYE_HESAP \
                                and self._gecen_dk(simdi, it) >= int(self.cfg.get("gta_yedek_dk", 45)):
                            # GTA: 45 dk içinde iyi klip çıkmadı -> elimizdeki en iyi düzgün klip (saat boş geçmesin)
                            ad_ = self._aday_listesi(hesap, float(self.cfg.get("oto_son_puan", 4.5)))
                            if ad_:
                                en_ = max(ad_)
                                hid = en_[1]
                                log.info("🏆 %s %s: beklenen kalitede klip gelmedi, en iyisi gidiyor: %s (%.1f)",
                                         it.get("saat"), hesap, hid, en_[0])
                        if not hid and hesap not in self.ARENA_HESAP and hesap not in self.HIKAYE_HESAP \
                                and self._gecen_dk(simdi, it) >= int(self.cfg.get("gta_yedek_dk", 45)):
                            # klip hiç yok: bu saate hemen bir top simülasyonu üret (her saat bir kez dener)
                            denenen = self.__dict__.setdefault("_bos_saat_denenen", set())
                            anahtar = (hesap, it.get("saat"), simdi.date().isoformat())
                            if anahtar not in denenen:
                                denenen.add(anahtar)
                                self._bos_saat_doldur(hesap)
                        if not hid and self._saat_bekle(simdi, hesap, it):
                            continue   # video yok: üretiliyor / bekleniyor, saat kaçmasın
                        if not hid:
                            self.plan.ata(simdi.date().isoformat(), hesap, it["saat"], "-", "bos")
                            log.info("⏰ %s %s: paylaşılacak yeterince iyi klip yok, bu saat atlandı", hesap, it["saat"])
                            konsol.yaz(f"⏭ {hesap} {it['saat']}: paylaşılacak hazır video yok, bu saat atlandı")
                            continue
                        self._hazira_al(hid)
                        self.plan.ata(simdi.date().isoformat(), hesap, it["saat"], hid)
                        it = {**it, "hid": hid}
                    # ÖNCE işaretle: arada bir hata olsa bile aynı saat ikinci kez paylaşılmasın
                    self.plan.isaretle(it["hid"], "gonderildi", simdi.date().isoformat())
                    try:
                        self._planci_is = f"{hesap} {it.get('saat')} paylaşımı"
                        await self._paylasim_hatirlat(hesap, it)
                    except Exception:  # noqa: BLE001
                        log.exception("paylaşım sırasında hata (%s %s) — bu saat tekrar denenmeyecek", hesap, it["saat"])
                if simdi.hour >= 10 and self._durum_oku().get("son_ozet") != simdi.date().isoformat():
                    d = self._durum_oku()
                    d["son_ozet"] = simdi.date().isoformat()
                    self._durum_yaz(d)
                    try:
                        await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
                        # ana bota: dünün paylaşım özeti (2. bota sadece TikTok videoları + 15:00 istatistik gider)
                        await self.bot.mesaj(self._paylasim_ozeti(simdi.date() - timedelta(days=1), "Dün")
                                             + "\n\n" + self.performans.rapor())
                    except Exception as e:  # noqa: BLE001
                        log.warning("günlük özet gönderilemedi: %r", e)
                uyari = self._durum_oku().get("yt_uyari") or {}
                if uyari:
                    d = self._durum_oku()
                    d["yt_uyari"] = {}
                    self._durum_yaz(d)
                    for hsp, hata in uyari.items():
                        try:
                            await self.bot.mesaj(
                                f"⚠️ YouTube ({hsp}) bağlantısı düştü, videolar YouTube'a GİTMİYOR.\n"
                                f"Sebep: {hata}\n\nDüzeltmek için:  /bagla youtube {hsp}\n"
                                "Bu her hafta oluyorsa: Google Cloud → 'OAuth izin ekranı' → uygulamayı "
                                "'Test' yerine 'Yayında (In production)' yap (test modunda izin 7 günde biter).")
                        except Exception:  # noqa: BLE001
                            pass
                kota_u = self._durum_oku().get("yt_kota_uyari") or {}
                if kota_u:
                    d = self._durum_oku()
                    d["yt_kota_uyari"] = {}
                    self._durum_yaz(d)
                    for hsp, ne in kota_u.items():
                        log.info("⏸ YouTube (%s) günlük yükleme sınırı doldu (%s) — bağlantı sağlam, yarın devam", hsp, ne)
                if (self.cfg.get("tiktok_gunun_enisi", True) and simdi.strftime("%H:%M") >= str(self.cfg.get("tiktok_saati", "15:00"))
                        and self._durum_oku().get("son_tiktok_gun") != simdi.date().isoformat()):
                    d = self._durum_oku()
                    d["son_tiktok_gun"] = simdi.date().isoformat()
                    self._durum_yaz(d)
                    self._planci_is = "günün TikTok videosu"
                    await self.gunun_tiktok_videosu()
                if time.time() - getattr(self, "_son_konsol", 0) > 10 * 60:
                    self._son_konsol = time.time()
                    try:
                        konsol.yaz(self._konsol_ozeti())
                    except Exception:  # noqa: BLE001
                        log.exception("konsol özeti")
                if time.time() - getattr(self, "_son_havuz", 0) > 15 * 60:
                    self._son_havuz = time.time()
                    for h in self._hesaplar():
                        if not h.get("arena"):
                            await asyncio.to_thread(self._havuz_buda, h["ad"])
                if time.time() - self._son_tekrar > 20 * 60:
                    self._son_tekrar = time.time()
                    self._planci_is = "kaçan paylaşımları tekrar deneme"
                    await self._tekrar_dene()
                if (self.cfg.get("yorum_cevap", True) and not self._durum_oku().get("yorum_cevap_kapali")
                        and time.time() - getattr(self, "_son_cevap", 0) > self._yorum_cevap_araligi()):
                    self._son_cevap = time.time()
                    self._planci_is = "yorumlara cevap"
                    try:
                        oz = await asyncio.to_thread(self._yorum_cevap_tur)
                        if oz["cevap"] or oz.get("ilk"):
                            log.info("💬 %d yoruma cevap, %d videoya ilk yorum (%d beğeni)", oz["cevap"], oz.get("ilk", 0),
                                     oz["begeni"])
                        izin_m = self._yorum_izin_mesaji(oz.get("hata") or {})
                        if izin_m:
                            await self.bot.mesaj(izin_m)
                    except Exception as e:  # noqa: BLE001
                        log.warning("yorum cevapları olmadı: %r", e)
                if self.cfg.get("yorum_bildir", True) and time.time() - getattr(self, "_son_yorum", 0) > 3 * 3600:
                    self._son_yorum = time.time()
                    try:
                        yr = await asyncio.to_thread(self._yorum_raporu, True)
                        if yr:
                            await self.bot.mesaj(yr)
                    except Exception as e:  # noqa: BLE001
                        log.warning("yorum bildirimi olmadı: %r", e)
                if time.time() - self._son_istatistik > 6 * 3600:
                    self._son_istatistik = time.time()
                    n = await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
                    if n:
                        log.info("📈 %d paylaşımın istatistiği güncellendi", n)
                        # izlenmeden öğren: çok izlenen anların özelliklerine benzeyen klipler daha yüksek puan alır
                        ogrenilen = await asyncio.to_thread(self.ogrenci.izlenme_isaretle, self.performans.iyi_kotu())
                        if ogrenilen:
                            log.info("🧠 %d klibin izlenme sonucu öğrenmeye eklendi", ogrenilen)
                if (self.cfg.get("gunluk_merge", True) and simdi.hour >= int(self.cfg.get("merge_saati", 11))
                        and self._durum_oku().get("son_merge") != simdi.date().isoformat()):
                    d = self._durum_oku()
                    d["son_merge"] = simdi.date().isoformat()
                    self._durum_yaz(d)
                    self._planci_is = "günün simülasyon videoları"
                    n = await self.merge_uret()
                    log.info("🫧 günün simülasyon videoları hazır: %d", n)
                if (self.cfg.get("gunluk_duello", True) and self._uretim_acik("duello") and simdi.hour >= int(self.cfg.get("duello_saati", 17))
                        and self._durum_oku().get("son_duello_gun") != simdi.date().isoformat()):
                    d = self._durum_oku()
                    d["son_duello_gun"] = simdi.date().isoformat()
                    self._durum_yaz(d)
                    try:
                        await self.duello_uret()
                    except Exception:  # noqa: BLE001
                        log.exception("düello hatası")
                if (self._uretim_acik("arena")
                        and not (getattr(self, "_arena_gorev", None) and not self._arena_gorev.done())):
                    # eksik tamamlama: her arena hesabında (bugün kalan paylaşım + 3 yedek) kadar hazır video olsun.
                    # Program yeniden başlasa da kaldığı yerden devam eder (eskiden günde bir kez yapıp yarıda kalıyordu)
                    eksik = self._arena_eksik()
                    if eksik:
                        self._arena_gorev = asyncio.create_task(self._arena_tamamla(eksik))
                if (self._uretim_acik("hikaye") and self._hikaye_havuz_acik()
                        and time.time() - getattr(self, "_son_hikaye_havuz", 0) > 10 * 60
                        and not (getattr(self, "_hikaye_gorev", None) and not self._hikaye_gorev.done())
                        and any(h.get("arena") == "hikaye" for h in self._hesaplar(arena=True))):
                    self._son_hikaye_havuz = time.time()
                    self._hikaye_gorev = asyncio.create_task(self.hikaye_havuz_dongu())
                if (self._uretim_acik("hikaye") and not self._hikaye_havuz_acik()
                        and simdi.hour >= int(self.cfg.get("hikaye_saati", 10))
                        and self._durum_oku().get("son_hikaye_gun") != simdi.date().isoformat()
                        and any(h.get("arena") == "hikaye" for h in self._hesaplar(arena=True))):
                    d = self._durum_oku()
                    d["son_hikaye_gun"] = simdi.date().isoformat()
                    self._durum_yaz(d)
                    for _ in range(max(1, min(3, int(self.cfg.get("hikaye_gunluk", 2))))):
                        try:
                            if not await self.hikaye_uret():
                                break
                        except Exception:  # noqa: BLE001
                            log.exception("hikaye hatası")
                            break
                if (self._uretim_acik("bilgi") and simdi.hour >= int(self.cfg.get("bilgi_saati", 14))
                        and self._durum_oku().get("son_bilgi_gun") != simdi.date().isoformat()
                        and any(h.get("arena") in ("hikaye", "bilgi") for h in self._hesaplar(arena=True))):
                    d = self._durum_oku()
                    d["son_bilgi_gun"] = simdi.date().isoformat()
                    self._durum_yaz(d)
                    try:
                        await self.bilgi_uret()
                    except Exception:  # noqa: BLE001
                        log.exception("bilgi videosu hatası")
                hafta = simdi.strftime("%G-%V")
                if (simdi.weekday() == int(self.cfg.get("derleme_gunu", 6)) and simdi.hour >= int(self.cfg.get("derleme_saati", 16))
                        and self._uretim_acik("derleme") and self._durum_oku().get("son_derleme") != hafta):
                    d = self._durum_oku()
                    d["son_derleme"] = hafta
                    self._durum_yaz(d)
                    try:
                        await self.derleme_uret()
                    except Exception:  # noqa: BLE001
                        log.exception("derleme hatası")
                if simdi.hour >= 10 and son_meme != simdi.date().isoformat():
                    son_meme = simdi.date().isoformat()
                    d = self._durum_oku()
                    d["son_meme"] = son_meme
                    self._durum_yaz(d)
                    n = await self.meme_uret()
                    if n:
                        log.info("günün meme'leri hazır: %d", n)
                    for eski in (self.klasor / "ham").glob("*.mp4"):
                        if eski.stat().st_mtime < time.time() - 3 * 86400:
                            eski.unlink(missing_ok=True)
                if time.time() - float(self._durum_oku().get("son_disk_temizlik", 0)) > 6 * 3600:
                    d = self._durum_oku()
                    d["son_disk_temizlik"] = time.time()
                    self._durum_yaz(d)
                    self._temizligi_baslat(sessiz=True)    # arka planda: paylaşımlar hiç beklemez
                if time.time() - son_surum_kontrol > 6 * 3600:
                    son_surum_kontrol = time.time()
                    from . import guncelle as g
                    var, yerel, uzak = await asyncio.to_thread(g.yeni_var_mi)
                    if var and self._durum_oku().get("bildirilen_surum") != uzak:
                        d = self._durum_oku()
                        d["bildirilen_surum"] = uzak
                        self._durum_yaz(d)
                        await self._bildir(f"🆕 Yeni sürüm var ({yerel} → {uzak}). Kurmak için /guncelle yaz.")
                rapor_saat = str(self.cfg.get("stok_rapor_saati", "21:30"))
                if simdi.strftime("%H:%M") >= rapor_saat and son_rapor != simdi.date().isoformat():
                    son_rapor = simdi.date().isoformat()
                    await self._bildir(self._stok_metni(yarin=True))
                if self.yazar.client and time.time() - son_trend > 24 * 3600:
                    son_trend = time.time()
                    try:
                        self.yazar.trend = await asyncio.to_thread(trend_arastir, self.yazar)
                        if self.yazar.trend:
                            (self.klasor / "trend.txt").write_text(self.yazar.trend, encoding="utf-8")
                            log.info("günlük trend araştırması güncellendi")
                    except Exception as e:  # noqa: BLE001
                        log.warning("trend araştırması olmadı: %r", e)
            except Exception:  # noqa: BLE001
                log.exception("plan hatası")
            await asyncio.sleep(60)

    async def merge_uret(self, turler: list[str] | None = None) -> int:
        """Günün simülasyon videoları: "merge" (birleşen toplar) ve "sekme" (her sekme = +1 top).
        Her açık hesap için kendi dilinde, seslendirmeli, seri numaralı. Sıraya yüksek puanla girer."""
        elle = bool(turler)   # /merge /sekme /sarkac ile elle istendiyse kapalı olsa da yapılır
        turler = turler or list(self.cfg.get("gunluk_simulasyonlar") or ["merge", "sekme", "sarkac"])
        if not elle:
            turler = [t for t in turler if self._uretim_acik(t)]
        yapilan = 0
        for tur in turler:
            if tur not in self.SIMULASYONLAR:
                continue
            d = self._durum_oku()
            bolum = int(d.get(f"{tur}_bolum", 0)) + 1
            tur_yapilan = 0
            for h in self._hesaplar():
                if await self._simulasyon_yap(h, tur, bolum):
                    tur_yapilan += 1
            if tur_yapilan:
                d = self._durum_oku()
                d[f"{tur}_bolum"] = bolum
                self._durum_yaz(d)
            yapilan += tur_yapilan
        return yapilan

    SIMULASYONLAR = ("merge", "sekme", "sarkac")

    async def _simulasyon_yap(self, h: dict, tur: str, bolum: int, bos_saat: bool = False) -> bool:
        """Bir hesap için tek simülasyon videosu (merge / sekme / sarkaç) yap, stoğa koy. Başarılıysa True."""
        from . import merge as mg
        from . import sarkac as sr
        from . import sekme as sk
        uret = {"merge": mg.merge_video, "sekme": sk.sekme_video, "sarkac": sr.sarkac_video}.get(tur)
        if not uret:
            return False
        hid = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_{tur}_{h['ad']}"
        klasor = self.klasor / "bekleyen" / hid
        klasor.mkdir(parents=True, exist_ok=True)
        mp4 = klasor / f"{hid}.mp4"
        try:
            r = await asyncio.to_thread(uret, mp4, h["dil"], bolum)
        except Exception as e:  # noqa: BLE001
            log.warning("%s videosu yapılamadı: %r", tur, e)
            shutil.rmtree(klasor, ignore_errors=True)
            return False
        kapak_baslik = {"merge": ("Boss'a kadar izle", "Wait for the boss"),
                        "sekme": ("Kaç topa ulaşacak?", "How many balls?"),
                        "sarkac": ("Kaç blok yapışacak?", "How many will stick?")}[tur][0 if h["dil"] == "tr" else 1]
        ad_ = {"sekme": ("SEKME", "BOUNCE"), "sarkac": ("SARKAÇ", "PENDULUM")}.get(
            tur, ("MERGE", "MERGE"))[0 if h["dil"] == "tr" else 1]
        await asyncio.to_thread(self._kapak, mp4, kapak_baslik, 40.0, 50.0, f"{ad_} #{bolum}", h["dil"])
        ac = r["aciklama"]
        pm = {"instagram": ac, "tiktok": ac, "youtube_baslik": f"{ad_} #{bolum} 😳 #shorts",
              "youtube_aciklama": f"{ac} #shorts"}
        (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
        (klasor / "aciklama.txt").write_text(ac, encoding="utf-8")
        neden = ("boş saat için " if bos_saat else "günlük ") + f"{ad_} #{bolum} (seslendirme: " \
            f"{'var' if r['seslendirme'] else 'yok — internet?'})"
        (klasor / "bilgi.json").write_text(json.dumps({
            "yayinci": tur, "platform": tur, "hesap": h["ad"], "dil": h["dil"],
            "puan": float(self.cfg.get("merge_puan", 8.0)), "surum": SURUM, "sure": 40,
            "neden": neden}, ensure_ascii=False, indent=1), encoding="utf-8")
        await self._gonder(klasor)
        return True

    def _bos_saat_turu(self) -> str | None:
        """Boş saat için hangi simülasyon: açık olanlardan en uzun süredir boş saate gitmemiş olan."""
        acik = [t for t in self.SIMULASYONLAR if self._uretim_acik(t)]
        if not acik:
            return None
        son = self._durum_oku().get("bos_saat_son") or {}
        return min(acik, key=lambda t: float(son.get(t, 0)))

    def _bos_saat_doldur(self, hesap: str) -> bool:
        """GTA hesabında saat geldi, klip yok: o hesap için hemen bir top simülasyonu (merge / sekme / sarkaç)
        üret; hazır olunca aynı saatte paylaşılır. Her hesap günde 6 videoya tamamlansın. True = üretim başladı/sürüyor."""
        if not self.cfg.get("bos_saat_doldur", True):
            return False
        gorevler = self.__dict__.setdefault("_bos_saat_gorev", {})
        g = gorevler.get(hesap)
        if g and not g.done():
            return True
        h = next((x for x in self._hesaplar() if x["ad"] == hesap), None)
        tur = self._bos_saat_turu()
        if not h or not tur:
            return False
        d = self._durum_oku()
        d.setdefault("bos_saat_son", {})[tur] = time.time()
        bolum = int(d.get(f"{tur}_bolum", 0)) + 1
        d[f"{tur}_bolum"] = bolum
        self._durum_yaz(d)

        async def calis():
            try:
                ok = await self._simulasyon_yap(h, tur, bolum, bos_saat=True)
                if ok:
                    konsol.yaz(f"🧩 {hesap}: klip çıkmayan saat için {tur} videosu hazır, paylaşılacak")
            except Exception:  # noqa: BLE001
                log.exception("boş saat videosu (%s %s)", hesap, tur)
        gorevler[hesap] = asyncio.create_task(calis())
        log.info("🧩 %s: klip yok, boş saat için %s videosu üretiliyor", hesap, tur)
        return True

    def _uretim_acik(self, tur: str) -> bool:
        """Simülasyon / meme / düello türü açık mı? (Telegram: /uretim kapat sarkac)"""
        return tur not in set(self._durum_oku().get("uretim_kapali") or [])

    def _uretim_komutu(self, arg: str) -> str:
        p = arg.lower().replace("ç", "c").replace("ü", "u").split()
        d = self._durum_oku()
        kapali = set(d.get("uretim_kapali") or [])
        if len(p) >= 1 and p[0] in ("ac", "aç", "kapat", "kapa"):
            hedef = [x for x in p[1:] if x in URETIM_TURLERI] or (list(URETIM_TURLERI) if not p[1:] or "hepsi" in p
                                                                 else [])
            if not hedef:
                return "Hangisi? Örnek: /uretim kapat sarkac  ·  türler: " + ", ".join(URETIM_TURLERI) + ", hepsi"
            if p[0].startswith("kapa"):
                kapali |= set(hedef)
            else:
                kapali -= set(hedef)
            d["uretim_kapali"] = sorted(kapali)
            self._durum_yaz(d)
        satir = ["🎛 Otomatik videolar (/uretim kapat sarkac · /uretim ac sarkac · /uretim kapat hepsi):"]
        for t, ad in URETIM_TURLERI.items():
            satir.append(f"{'❌ kapalı' if t in kapali else '✅ açık'} — {ad}  ({t})")
        satir.append("\nKapalı türler hem üretilmez hem stoktakiler paylaşılmaz. Yayın klipleri her zaman açık.")
        return "\n".join(satir)

    def _duello_adaylari(self, hesap: str) -> list[tuple[float, Path, dict]]:
        """Son 36 saatte bu hesap için yapılmış en iyi yayın klipleri (her aşamadan), en yüksek puan önce."""
        yerler = list(self._bekleyen(hesap)) + list((self.klasor / "hazir" / hesap).glob("*"))
        yerler += list((self.klasor / "paylasildi" / hesap).glob("*"))
        out = []
        for k in yerler:
            try:
                b = json.loads((k / "bilgi.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            mp4 = next(iter(sorted(k.glob(f"{k.name}.mp4"))), None)
            if (not mp4 or not b.get("surum") or b.get("an_video") is None or b.get("tur") == "duello"
                    or time.time() - k.stat().st_mtime > 36 * 3600):
                continue
            out.append((float(b.get("puan", 0)), mp4, b))
        return sorted(out, key=lambda x: -x[0])

    async def duello_uret(self) -> int:
        """Günlük etkileşimli video: "Hangisi daha komik? 1 mi 2 mi?" — farklı iki yayıncının en iyi anı.
        Dünkü düellonun kazananı (YouTube yorumlarından) açıklamada yazar."""
        from .duello import duello_video, oy_say
        yapilan = 0
        d = self._durum_oku()
        bolum = int(d.get("duello_bolum", 0)) + 1
        for h in self._hesaplar():
            adaylar = self._duello_adaylari(h["ad"])
            secim = []
            for p, mp4, b in adaylar:
                if all(str(b.get("yayinci")) != str(x[2].get("yayinci")) for x in secim):
                    secim.append((p, mp4, b))
                if len(secim) == 2:
                    break
            if len(secim) < 2:
                log.info("düello (%s): yeterince iyi iki farklı klip yok, bugün atlandı", h["ad"])
                continue
            dil = h["dil"]
            # dünün kazananı (yorumlardan)
            kazanan = ""
            onceki = (d.get("son_duello") or {}).get(h["ad"]) or {}
            if onceki.get("hid"):
                try:
                    y_ = await asyncio.to_thread(self._tum_yorumlar, onceki["hid"], h["ad"])
                    bir, iki = oy_say([str(x.get("metin", "")) for x in y_
                                       for _ in range(1 + min(20, max(0, int(x.get("begeni") or 0))))])
                    if bir + iki >= 3 and bir != iki:
                        ad_k = onceki.get("adlar", ["", ""])[0 if bir > iki else 1]
                        kazanan = (f"🏆 Dünün kazananı: {1 if bir > iki else 2} ({ad_k}) — {max(bir, iki)} oy"
                                   if dil == "tr" else
                                   f"🏆 Yesterday's winner: {1 if bir > iki else 2} ({ad_k}) — {max(bir, iki)} votes")
                except Exception as e:  # noqa: BLE001
                    log.debug("düello oyları sayılamadı: %r", e)
            hid = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_duello_{h['ad']}"
            klasor = self.klasor / "bekleyen" / hid
            klasor.mkdir(parents=True, exist_ok=True)
            mp4 = klasor / f"{hid}.mp4"
            adlar = (str(secim[0][2].get("yayinci") or ""), str(secim[1][2].get("yayinci") or ""))
            try:
                await asyncio.to_thread(duello_video, secim[0][1], float(secim[0][2]["an_video"]),
                                        secim[1][1], float(secim[1][2]["an_video"]), mp4, dil, adlar)
            except Exception as e:  # noqa: BLE001
                log.warning("düello videosu yapılamadı: %r", e)
                shutil.rmtree(klasor, ignore_errors=True)
                continue
            await asyncio.to_thread(self._kapak, mp4, "1 mi 2 mi?" if dil == "tr" else "1 or 2?", 2.0, 20.0,
                                    f"#{bolum}", dil)
            if dil == "tr":
                ac = (f"Hangisi daha komik? 1 mi 2 mi? 👇\n1️⃣ {adlar[0]}  2️⃣ {adlar[1]}"
                      + (f"\n\n{kazanan}" if kazanan else "") + "\n\n#gta6 #gtavi #gta6türkiye #oyun")
                yt_b = f"Hangisi daha komik? {adlar[0]} vs {adlar[1]} | GTA 6 #{bolum} #shorts"
            else:
                ac = (f"Which one is funnier? 1 or 2? 👇\n1️⃣ {adlar[0]}  2️⃣ {adlar[1]}"
                      + (f"\n\n{kazanan}" if kazanan else "") + "\n\n#gta6 #gtavi #gaming #gtaclips")
                yt_b = f"Which is funnier? {adlar[0]} vs {adlar[1]} | GTA 6 #{bolum} #shorts"
            pm = {"instagram": ac, "tiktok": ac.replace("\n", " "), "youtube_baslik": yt_b[:100],
                  "youtube_aciklama": f"{ac}\n#shorts"}
            (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
            (klasor / "aciklama.txt").write_text(ac, encoding="utf-8")
            (klasor / "bilgi.json").write_text(json.dumps({
                "yayinci": "duello", "platform": "duello", "hesap": h["ad"], "dil": dil, "tur": "duello",
                "puan": float(self.cfg.get("duello_puan", 8.6)), "surum": SURUM, "sure": 22,
                "neden": f"günlük etkileşimli video #{bolum}: {adlar[0]} vs {adlar[1]}"}, ensure_ascii=False,
                indent=1), encoding="utf-8")
            d = self._durum_oku()
            d.setdefault("son_duello", {})[h["ad"]] = {"hid": hid, "adlar": list(adlar)}
            self._durum_yaz(d)
            yapilan += 1
            log.info("🥊 etkileşimli video hazır (%s): %s vs %s", h["ad"], *adlar)
            await self._gonder(klasor)
        if yapilan:
            d = self._durum_oku()
            d["duello_bolum"] = bolum
            self._durum_yaz(d)
        return yapilan

    # ---------- ARENA (ayrı hesaplar: ARENA1 toplar, ARENA2 ünlüler, ARENA3 meslekler) ----------
    ARENA_ETIKET = {"top": "#weaponballs #ballbattle #satisfying #simulation",
                    "ozel": "#anime #marvel #dc #battle #whowouldwin #simulation",
                    "gunluk": "#funny #battle #meme #whowouldwin #simulation"}
    ARENA_ETIKET_TR = {"top": "#toplar #savaş #simülasyon #keşfet #tatmin",
                       "ozel": "#anime #marvel #dövüş #kimkazanır #keşfet"}

    def _arena_resimleri_hazirla(self) -> None:
        """Resmi görselleri indir (hızlı); ünlü serisinde resmi olmayanları yapay zekâyla üretmeyi ayrı bir iş parçacığında
        başlat (yavaş; videoları bekletmez)."""
        from . import arena_resim_ekle, arena_ciz
        import threading
        if not arena_ciz.RESIM_KULLAN:      # kahramanlar kendi çizimimiz (top kafalar): resim indirme/üretme yok
            return
        try:
            n = arena_resim_ekle.resmi_indir()
            if n:
                log.info("🖼️ arena: %d resmi görsel indirildi", n)
        except Exception as e:  # noqa: BLE001
            log.warning("arena resmi görselleri indirilemedi: %r", e)
        if not getattr(self, "_arena_ai_calisiyor", False):
            self._arena_ai_calisiyor = True
            threading.Thread(target=self._arena_ai_resimleri, daemon=True).start()

    def _arena_ai_resimleri(self) -> None:
        from . import arena_resim_uret
        from .arena import kadro
        try:
            self._arena_ai_uret(arena_resim_uret, kadro)
        finally:
            self._arena_ai_calisiyor = False

    def _arena_ai_uret(self, arena_resim_uret, kadro) -> None:
        # Ücretsiz görsel servisi anahtarsız istekleri çoğu zaman reddediyor (402): anahtar yoksa hiç deneme
        # (ekranı "servis 402" yazılarıyla doldurmasın); /gorselanahtar girilince kendisi başlar
        if not arena_resim_uret.pol_basliklar():
            log.info("arena karakter resimleri: görsel anahtarı yok (/gorselanahtar), resmi görseli olmayanlar çizimle görünür")
            return
        if arena_resim_uret.servis_kapali():
            log.info("arena karakter resimleri: görsel servisinin bugünkü ücretsiz hakkı bitti, yarın denenecek")
            return
        basarisiz = 0
        for kid, k in kadro("ozel").items():
            if arena_resim_uret.servis_kapali():
                log.info("arena karakter resimleri: görsel servisi 402 dedi (bugünkü hak bitti), yarın devam edilecek")
                return
            if not (arena_resim_uret.KLASOR / f"{kid}.png").exists():
                try:
                    if arena_resim_uret.uret_en_iyi(k, 2):
                        basarisiz = 0
                    else:
                        basarisiz += 1
                except Exception as e:  # noqa: BLE001
                    basarisiz += 1
                    log.debug("arena resmi üretilemedi (%s): %r", kid, e)
                if basarisiz >= 3:
                    log.info("arena karakter resimleri: görsel servisi şu an cevap vermiyor, sonra tekrar denenecek")
                    return

    ARENA_VITRIN = {
        "ozel": [("goku", "naruto"), ("batman", "joker"), ("spiderman", "venom"), ("hulk", "thanos"),
                 ("superman", "homelander"), ("gojo", "sukuna"), ("thunderhammer", "loki"), ("ironman", "captainamerica"),
                 ("itachi", "sasuke"), ("wolverine", "deadpool"), ("luffy", "zoro")],
        "top": [("katana", "axe"), ("sword", "bow"), ("giant", "speed"), ("flail", "dagger"), ("spinner", "shield"),
                ("titan", "club"), ("blackhole", "bomb"), ("vampire", "poison"), ("trident", "shuriken"), ("laser", "mirror")],
    }

    # Yusuf'un ilettiği izleyici istekleri (bir kez yapılır; yapılınca durum dosyasına işlenir)
    ARENA_HAZIR_ISTEK = [
        {"id": "yt_4lu_ayni_anda_fire_mirror_blackhole_dice", "hesap": "ARENA4",
         "kisiler": ["fire", "mirror", "blackhole", "dice"]},
    ]

    def _arena_turnuva_istegi(self, hesap: str) -> dict | None:
        """Bu hesap için sırada bekleyen 3-4 kişilik (hep birlikte) kapışma isteği: önce kuyruk (/arena ile elle
        verilen ya da yorumlardan gelen), sonra hazır liste."""
        d = self._durum_oku()
        for it in (d.get("arena_turnuva_kuyruk") or {}).get(hesap, []):
            return it
        yapildi = set(d.get("arena_istek_yapildi") or [])
        return next((it for it in self.ARENA_HAZIR_ISTEK if it["hesap"] == hesap and it["id"] not in yapildi), None)

    def _arena_turnuva_bitti(self, hesap: str, it: dict) -> None:
        d = self._durum_oku()
        kuyruk = (d.get("arena_turnuva_kuyruk") or {}).get(hesap, [])
        if it in kuyruk:
            kuyruk.remove(it)
        d.setdefault("arena_istek_yapildi", []).append(it.get("id", ""))
        for hz in self.ARENA_HAZIR_ISTEK:     # aynı dörtlü yorumdan yapıldıysa hazır listedeki tekrar yapılmasın
            if hz["hesap"] == hesap and sorted(hz["kisiler"]) == sorted(it.get("kisiler") or []):
                d["arena_istek_yapildi"].append(hz["id"])
        d["arena_istek_yapildi"] = d["arena_istek_yapildi"][-100:]
        self._durum_yaz(d)

    def _arena_eslesme(self, h: dict, istekler: list, yapilan: set, rnd: random.Random) -> tuple[str, str, bool]:
        from .arena import kadro
        from .arena_ciz import resim_var
        for a, b, *_ in istekler:
            if (a, b) not in yapilan:
                return a, b, True
        # yeni hesabın ilk videoları: en çok tıklanan, en tanıdık eşleşmeler (ilk izlenim hesabın kaderini belirler)
        for a, b in self.ARENA_VITRIN.get(h["arena"], []):
            if tuple(sorted((a, b))) not in yapilan:
                return a, b, False
        kd = kadro(h["arena"])
        ids = list(kd)
        if h["arena"] == "ozel":       # önce gerçek resmi olan (tanınan) karakterler + bizim özgün savaşçılarımız
            resimli = [i for i in ids if resim_var(kd[i])]
            ozgun = [i for i in ids if kd[i].get("ozgun")]
            if len(resimli) >= 8:
                ids = resimli + ozgun
            if ozgun and resimli and rnd.random() < 0.3:     # arada özgün savaşçı, tanınan biriyle kapışsın
                for _ in range(30):
                    a, b = sorted((rnd.choice(ozgun), rnd.choice(resimli)))
                    if (a, b) not in yapilan:
                        return a, b, False
        yeni = [i for i in ids if kd[i].get("yeni")]
        if yeni and len(ids) > 2 and rnd.random() < 0.25:        # arada yeni eklenen bir savaşçı sahneye çıksın
            for _ in range(30):
                y_ = rnd.choice(yeni)
                a, b = sorted((y_, rnd.choice([i for i in ids if i != y_])))
                if (a, b) not in yapilan:
                    return a, b, False
        # izlenme getiren karakter, yeni ve ilginç bir rakiple (geri kalan videolarda yeni karakterler denenir)
        tut = self._arena_tutan(h["ad"], ids, rnd)
        if tut:
            for _ in range(30):
                a, b = sorted((tut, rnd.choice([i for i in ids if i != tut])))
                if (a, b) not in yapilan:
                    return a, b, False
        for _ in range(60):
            a, b = sorted(rnd.sample(ids, 2))
            if (a, b) not in yapilan:
                return a, b, False
        a, b = sorted(rnd.sample(ids, 2))
        return a, b, False

    def _arena_rekor_isle(self, hesap: str, kazanan: str, kaybedenler: list) -> None:
        """Karakter karnesi (hesap başına): galibiyet, mağlubiyet, art arda galibiyet serisi."""
        if not kazanan:
            return
        d = self._durum_oku()
        rk = d.setdefault("arena_rekor", {}).setdefault(hesap, {})
        w = rk.setdefault(kazanan, {"g": 0, "m": 0, "seri": 0})
        w["g"], w["seri"] = int(w.get("g", 0)) + 1, int(w.get("seri", 0)) + 1
        for x in kaybedenler or []:
            if x and x != kazanan:
                lr = rk.setdefault(x, {"g": 0, "m": 0, "seri": 0})
                lr["m"], lr["seri"] = int(lr.get("m", 0)) + 1, 0
        self._durum_yaz(d)

    def _arena_kar_puan(self, hesap: str) -> dict[str, float]:
        """Bu hesapta karakterlerin izlenme gücü: yer aldığı videoların ortalama izlenmesi / hesabın ortalaması.
        Sayıları oturmuş (20 saatten eski) en az 8 video yoksa boş."""
        ak = self._durum_oku().get("arena_kar") or {}
        kayit = self.performans._oku()
        vid = []
        for hid, kar in ak.items():
            r = kayit.get(hid) or {}
            if r.get("hesap") != hesap or not r.get("sayilar") or time.time() - r.get("t", 0) < 20 * 3600:
                continue
            vid.append((kar, self.performans._toplam(r, "izlenme")))
        if len(vid) < 8:
            return {}
        ort = sum(v for _, v in vid) / len(vid) or 1.0
        top: dict[str, list[float]] = {}
        for kar, v in vid:
            for k in kar:
                top.setdefault(k, []).append(v / ort)
        # az videoda görünen karakter ortalamaya çekilir (tek şanslı video yanıltmasın)
        return {k: (sum(x) + 1.0) / (len(x) + 1) for k, x in top.items()}

    def _arena_tutan(self, hesap: str, ids: list[str], rnd: random.Random, ihtimal: float = 0.6) -> str | None:
        """İzlenme getiren karakterlerden birini seç (ihtimal kadar; geri kalanında None: yeni karakter denensin)."""
        puan = self._arena_kar_puan(hesap)
        iyi = [(k, p) for k, p in puan.items() if k in ids and p > 1.05]
        if not iyi or rnd.random() >= ihtimal:
            return None
        return rnd.choices([k for k, _ in iyi], weights=[p for _, p in iyi])[0]

    def _arena_meydan(self, h: dict, istekler: list, yapilan: set, rnd: random.Random) -> tuple[str, list[str]]:
        """1'e 3 meydan okuma: kahraman (yorumlarda en çok istenen, yoksa rastgele tanınan) + 3 farklı rakip."""
        from .arena import kadro
        from .arena_ciz import resim_var
        kd = kadro(h["arena"])
        ids = list(kd)
        if h["arena"] == "ozel":
            resimli = [i for i in ids if resim_var(kd[i])]
            if len(resimli) >= 8:
                ids = resimli
        kah = None
        for a, b, *_ in istekler:          # izleyicinin sevdiği karakter meydan okusun
            for x in (a, b):
                if x in kd and (f"meydan:{x}", "") not in yapilan:
                    kah = x
                    break
            if kah:
                break
        ozgun = [i for i in kd if kd[i].get("ozgun") and (f"meydan:{i}", "") not in yapilan]
        if not kah and ozgun and rnd.random() < 0.25:   # arada özgün savaşçımız (VULKAR'ın 360 savuruşu 1'e 3'te parlar)
            kah = rnd.choice(ozgun)
        if not kah:
            aday = [i for i in ids if (f"meydan:{i}", "") not in yapilan] or ids
            kah = self._arena_tutan(h["ad"], aday, rnd, 0.7) or rnd.choice(aday)
        rakip = rnd.sample([i for i in ids if i != kah], 3)
        return kah, rakip

    def _arena_engelli_kisiler(self, hesap: str) -> set[str]:
        """İsteği bugün ya da dün videoya dönüşmüş yorumcular: bu kişilerin yeni istekleri bugün yapılmaz."""
        dun = (zaman.now().date() - timedelta(days=1)).isoformat()
        ki = (self._durum_oku().get("arena_isteyen") or {}).get(hesap) or {}
        return {k for k, g in ki.items() if str(g) >= dun}

    def _hazir_sayisi(self, ad: str) -> int:
        return len([k for k in list(self._bekleyen(ad)) + list((self.klasor / "hazir" / ad).glob("*"))
                    if k.is_dir() and list(k.glob("*.mp4")) and not self.plan.planli_mi(k.name)])

    def _arena_eksik(self) -> list[str]:
        """Hazır videosu bugün kalan paylaşımlarına (+ yedek) yetmeyen arena hesapları (en eksik önce).
        Yedek (varsayılan 3): program boş durmasın, bilgisayar kapalı kalsa bile saatler boş geçmesin."""
        out = []
        try:
            yedek = max(1, min(6, int(self.cfg.get("arena_yedek", 3))))
        except (TypeError, ValueError):
            yedek = 3
        for h in self._hesaplar(arena=True):
            if not h.get("arena") or h["arena"] == "hikaye":
                continue
            fark = self._kalan_saat(h["ad"]) + yedek - self._hazir_sayisi(h["ad"])
            if fark <= 0 and self._arena_turnuva_istegi(h["ad"]):
                fark = 1          # izleyici isteği bekliyor: havuz dolu olsa da hemen yapılsın
            if fark > 0:
                out.append((fark, h["ad"]))
        return [ad for _, ad in sorted(out, reverse=True)]

    async def _arena_tamamla(self, hesaplar: list[str]) -> None:
        for ad in hesaplar:
            try:
                n = await self.arena_uret(ad, 1)
                if n:
                    konsol.yaz(f"⚔️ {ad}: arena videosu hazır ({self._hazir_sayisi(ad)} hazır, bugün "
                               f"{self._kalan_saat(ad)} paylaşım kaldı)")
            except Exception:  # noqa: BLE001
                log.exception("arena hatası (%s)", ad)

    SATRANC_ETIKET = {"tr": "#satranç #satrançbulmacası #chess #chesspuzzle #keşfet",
                      "en": "#chess #chesspuzzle #checkmate #chesstok #puzzle"}

    async def satranc_uret(self, h: dict, adet: int = 1) -> int:
        """Satranç bulmacası videosu (SATRANC_TR / SATRANC_EN). Bulmacalar Lichess'in ücretsiz açık arşivinden bir kez
        indirilir (satranc_bulmaca.json); her hesapta aynı bulmaca iki kez yapılmaz."""
        from . import satranc as sat
        dosya = self.kok / "satranc_bulmaca.json"
        d = self._durum_oku()
        if not dosya.exists() and time.time() - float(d.get("satranc_indirme_t") or 0) > 6 * 3600:
            d["satranc_indirme_t"] = time.time()
            self._durum_yaz(d)
            try:
                konsol.yaz("♟️ Satranç bulmaca arşivi indiriliyor (bir kez, birkaç dakika)...")
                n_ = await asyncio.to_thread(sat.bulmacalari_hazirla, dosya)
                konsol.yaz(f"♟️ {n_} satranç bulmacası hazır")
            except Exception as e:  # noqa: BLE001
                log.warning("satranç bulmaca arşivi indirilemedi: %r", e)
                await self.bot.mesaj(f"♟️ Satranç bulmaca arşivi indirilemedi ({type(e).__name__}). "
                                     "6 saat sonra tekrar denenecek; o zamana kadar yedek bulmacalar kullanılır.")
        yapilan = 0
        for j in range(max(1, adet)):
            d = self._durum_oku()
            eski = set((d.get("satranc_yapilan") or {}).get(h["ad"]) or [])
            if not dosya.exists() and all(b["id"] in eski for b in sat.YEDEK):
                log.info("♟️ %s: arşiv yok, yedek bulmacalar bitti; video yapılmadı", h["ad"])
                break
            bm = sat.bulmaca_sec(dosya, eski)
            dil = h.get("dil", "en")
            hid = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_satranc{j}_{h['ad']}"
            klasor = self.klasor / "bekleyen" / hid
            klasor.mkdir(parents=True, exist_ok=True)
            try:
                sonuc = await asyncio.to_thread(sat.video, klasor / f"{hid}.mp4", bm, dil)
            except Exception as e:  # noqa: BLE001
                log.warning("satranç videosu yapılamadı (%s): %r", h["ad"], e)
                shutil.rmtree(klasor, ignore_errors=True)
                d = self._durum_oku()       # bozuk bulmaca tekrar seçilmesin
                d.setdefault("satranc_yapilan", {}).setdefault(h["ad"], []).append(bm["id"])
                self._durum_yaz(d)
                continue
            n = bm["n"]
            bolum = int((d.get("arena_bolum") or {}).get(h["ad"], 0)) + 1
            if dil == "tr":
                ac_ = (f"{n} hamlede mat! ♟️ Görebildin mi? İlk hamleyi yoruma yaz 👇\n"
                       f"Her gün yeni bulmaca için takip et!\n\n#{bolum} {self.SATRANC_ETIKET['tr']} #shorts")
                yt_b = f"{n} Hamlede Mat | Görebilir misin? ♟️ #{bolum} #shorts"
            else:
                ac_ = (f"Mate in {n}! ♟️ Can you see it? Comment the first move 👇\n"
                       f"Follow for a new puzzle every day!\n\n#{bolum} {self.SATRANC_ETIKET['en']} #shorts")
                yt_b = f"Mate in {n} | Can You See It? ♟️ #{bolum} #shorts"
            pm = {"instagram": ac_, "tiktok": ac_.replace("\n", " "), "youtube_baslik": yt_b[:100], "youtube_aciklama": ac_}
            (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
            (klasor / "aciklama.txt").write_text(ac_, encoding="utf-8")
            (klasor / "bilgi.json").write_text(json.dumps({
                "yayinci": "satranc", "platform": "arena", "hesap": h["ad"], "dil": dil, "tur": "arena",
                "puan": float(self.cfg.get("arena_puan", 8.8)), "surum": SURUM, "sure": sonuc["sure"],
                # yorum cevabı yazan bunu görür: doğru cevabı bilsin (video zaten çözümü gösteriyor)
                "neden": f"satranç bulmacası #{bolum}: {n} hamlede mat ({bm.get('puan', '')} puan), tema {sonuc['tema']}, "
                         f"çözüm {sonuc['cozum']}"}, ensure_ascii=False, indent=1), encoding="utf-8")
            d = self._durum_oku()
            d.setdefault("arena_bolum", {})[h["ad"]] = bolum
            sy = d.setdefault("satranc_yapilan", {}).setdefault(h["ad"], [])
            sy.append(bm["id"])
            d["satranc_yapilan"][h["ad"]] = sy[-5000:]
            d.setdefault("arena_son", {}).setdefault(h["ad"], []).append(hid)
            d["arena_son"][h["ad"]] = d["arena_son"][h["ad"]][-20:]
            self._durum_yaz(d)
            yapilan += 1
            log.info("♟️ satranç videosu hazır (%s): %d hamlede mat, %s", h["ad"], n, bm.get("id"))
            await self._gonder(klasor)
        return yapilan

    async def arena_uret(self, hesap: str = "", adet: int = 0, cift: tuple[str, str] | None = None) -> int:
        """Arena hesapları için dövüş videoları: önce yorumlarda istenen eşleşmeler ("goku vs naruto"), yoksa yeni ve
        ilginç eşleşmeler. Meslek serisinde her 3 videodan biri 3'e 3 takım maçı; diğer serilerde her 4 videodan biri
        1'e 3 meydan okuma (bir karakter arka arkaya 3 rakibe karşı)."""
        from . import arena as ar
        from . import arena_ciz as ac
        from .arena_kadro import TAKIM_AD as TAKIM_AD_
        await asyncio.to_thread(self._arena_resimleri_hazirla_bir_kez)
        yapilan_toplam = 0
        # hesap adı verildiyse bağlı olmasa da yapılır (deneme videosu: Telegram'a gelir, hesap bağlanınca paylaşılır)
        kaynak = self._hesaplar(hepsi=True) if hesap else self._hesaplar(arena=True)
        for h in kaynak:
            if not h.get("arena") or (hesap and h["ad"] != hesap.upper()):
                continue
            seri = h["arena"]
            if seri == "hikaye":
                continue
            if seri == "satranc":
                yapilan_toplam += await self.satranc_uret(h, adet or 1)
                continue
            d = self._durum_oku()
            son = (d.get("arena_son") or {}).get(h["ad"], [])
            yapilan = {tuple(x) for x in (d.get("arena_yapilan") or {}).get(h["ad"], [])}
            # bu hesabın son videolarının BÜTÜN platformlardaki yorumları (Instagram, Facebook, Threads, YouTube)
            yorum_d: list[dict] = []          # kimin istediği (videoda yorum kartı + açıklamada etiket)
            rovans: list = []                 # "rövanş!" yazılan 1'e 1 videolar: aynı eşleşme tekrar
            rov_yapildi = set((d.get("arena_rovans_yapildi") or []))
            for hid in son[-8:]:
                yy_ = await asyncio.to_thread(self._tum_yorumlar, hid, h["ad"])
                yorum_d += yy_
                kar_h = (d.get("arena_kar") or {}).get(hid) or []
                if len(kar_h) == 2 and hid not in rov_yapildi:
                    for y_ in yy_:
                        if re.search(r"r[öo]van[sş]|rematch|tekrar d[öo]v[üu][sş]", str(y_.get("metin", "")).lower()):
                            rovans.append((tuple(sorted(kar_h)), hid, y_))
                            break
            # her zaman EN YENİ yoruma bakılır; isteği dün ya da bugün yapılmış kişi atlanır
            # (aynı kişinin isteği iki gün üst üste yapılmaz, bir gün ara verip tekrar bakılır)
            engelli = self._arena_engelli_kisiler(h["ad"])
            istekler = ar.istek_sirala(yorum_d, seri, engelli) if yorum_d else []
            rovans = [r_ for r_ in rovans if ar.kisi_anahtar(r_[2].get("kim", "")) not in engelli][-1:]   # en yenisi
            if rovans:
                istekler = [(rovans[0][0][0], rovans[0][0][1], 1, rovans[0][2])] + istekler
            if not cift and not (self._durum_oku().get("arena_turnuva_kuyruk") or {}).get(h["ad"]):
                # yorumda 3-4 karakter yazılmışsa ("fire, mirror, black hole, dice savaşsın") TAM öyle yapılır.
                # Böyle istekler nadir ve değerli: son 8 video değil, bu hesabın son 7 gündeki bütün videolarına bakılır.
                # Yorumdan gelen istek hazır listedekinden önce gelir (isteyen kişi videoda ve açıklamada etiketlenir)
                cok_yorum = list(yorum_d)
                sinir_t = time.time() - 7 * 86400
                eski_hid = [hid_ for hid_, r_ in sorted(self.performans._oku().items(), key=lambda x: -x[1].get("t", 0))
                            if r_.get("hesap") == h["ad"] and r_.get("t", 0) >= sinir_t and hid_ not in son[-8:]][:45]
                for hid_ in eski_hid:
                    cok_yorum += await asyncio.to_thread(self._tum_yorumlar, hid_, h["ad"])
                d_ = self._durum_oku()
                yapildi_ = set(d_.get("arena_istek_yapildi") or [])
                for kisiler_, _n, y_ in ar.cok_istek_sirala(cok_yorum, seri, engelli):
                    kimlik_ = "yorum_" + "_".join(sorted(kisiler_))
                    if kimlik_ in yapildi_:
                        continue
                    d_.setdefault("arena_turnuva_kuyruk", {}).setdefault(h["ad"], []).append(
                        {"id": kimlik_, "hesap": h["ad"], "kisiler": list(kisiler_),
                         "yorum": {k_: y_.get(k_) for k_ in ("kim", "metin", "begeni", "plat", "t", "id")}})
                    self._durum_yaz(d_)
                    break
            rnd = random.Random()
            for j in range(adet or self._arena_gunluk_adet(h["ad"])):
                d = self._durum_oku()
                bolum = int((d.get("arena_bolum") or {}).get(h["ad"], 0)) + 1
                hid = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_arena{j}_{h['ad']}"   # sonu hesap adı: paylaşım sırası bulur
                klasor = self.klasor / "bekleyen" / hid
                klasor.mkdir(parents=True, exist_ok=True)
                mp4 = klasor / f"{hid}.mp4"
                istekli = False
                meydan = None
                deney_: dict[str, str] = {}
                turnuva = None if cift else self._arena_turnuva_istegi(h["ad"])
                seri_: tuple = ("", 0)
                rovans_bu = False
                try:
                    if turnuva:
                        sonuc = await asyncio.to_thread(ac.kalabalik_video, mp4, turnuva["kisiler"],
                                                        rnd.randrange(10 ** 6), bolum, h.get("dil", "en"))
                        self._arena_turnuva_bitti(h["ad"], turnuva)
                        istekli = True
                        a_ad, b_ad = sonuc["adlar"][0], sonuc["adlar"][1]
                        cift_k = ("kapisma:" + ",".join(turnuva["kisiler"]), "")
                    elif (seri != "gunluk" and bolum % 4 == 2 and not cift and self.cfg.get("arena_meydan", True)):
                        kah, rakip = self._arena_meydan(h, istekler, yapilan, rnd)
                        sonuc = await asyncio.to_thread(ac.meydan_video, mp4, kah, rakip, rnd.randrange(10 ** 6),
                                                        bolum, h.get("dil", "en"))
                        meydan = sonuc
                        a_ad, b_ad = sonuc["adlar"]
                        cift_k = (f"meydan:{kah}", "")
                    elif seri == "gunluk" and bolum % 3 == 0 and not cift:
                        from .arena_kadro import TAKIM_AD
                        kd = ar.kadro("gunluk")
                        takimlar = list(TAKIM_AD)
                        ta, tb = rnd.sample(takimlar, 2)
                        uyeler = lambda t_: rnd.sample([i for i, k in kd.items() if k.get("takim") == t_], 3)
                        sonuc = await asyncio.to_thread(ac.takim_video, mp4, uyeler(ta), uyeler(tb), TAKIM_AD[ta],
                                                        TAKIM_AD[tb], rnd.randrange(10 ** 6), bolum)
                        a_ad, b_ad = TAKIM_AD[ta], TAKIM_AD[tb]
                        cift_k = (ta, tb)
                    else:
                        if rovans and not cift:      # izleyici rövanş istedi: aynı eşleşme bir kez daha
                            (a, b), istekli = rovans[0][0], True
                            d_r = self._durum_oku()
                            d_r.setdefault("arena_rovans_yapildi", []).append(rovans[0][1])
                            d_r["arena_rovans_yapildi"] = d_r["arena_rovans_yapildi"][-200:]
                            self._durum_yaz(d_r)
                            rovans_bu = True
                            rovans = []
                        else:
                            a, b, istekli = (cift[0], cift[1], True) if cift else self._arena_eslesme(h, istekler, yapilan, rnd)
                        # A/B: kısa (~30 sn) mı uzun (~60 sn) mu daha çok izleniyor? izlenmelerden kendisi öğrenir
                        sure_ab = (self.performans.deney_sec("arena_sure", ["uzun", "kisa"])
                                   if self.cfg.get("ab_test", True) else "uzun")
                        deney_["arena_sure"] = sure_ab
                        rek_ = (self._durum_oku().get("arena_rekor") or {}).get(h["ad"], {})
                        rekor_ab = {x: rek_[x] for x in (a, b) if x in rek_}
                        sonuc = await asyncio.to_thread(ac.birebir_video, mp4, a, b, rnd.randrange(10 ** 6), bolum,
                                                        h.get("dil", "en"), sure_ab == "kisa", rekor_ab)
                        for x in (a, b):     # maç öncesi seri: açıklamada "seri devam edecek mi?" (sonucu söylemeden)
                            sr_ = int((rekor_ab.get(x) or {}).get("seri", 0))
                            if sr_ >= 2 and sr_ > seri_[1]:
                                seri_ = (x, sr_)
                        a_ad, b_ad = sonuc["adlar"]
                        cift_k = tuple(sorted((a, b)))
                except Exception as e:  # noqa: BLE001
                    log.warning("arena videosu yapılamadı (%s): %r", h["ad"], e)
                    shutil.rmtree(klasor, ignore_errors=True)
                    continue
                if sonuc.get("kazanan_id"):
                    self._arena_rekor_isle(h["ad"], sonuc["kazanan_id"], sonuc.get("kaybenler") or [sonuc.get("kaybeden_id")])
                if sonuc.get("kapak_sn") is not None:     # Instagram kapağı: ilk (beyaz parlamalı) kare değil, VS ekranı
                    try:
                        (klasor / "kapak.json").write_text(json.dumps({"ms": int(float(sonuc["kapak_sn"]) * 1000)}),
                                                           encoding="utf-8")
                    except OSError:
                        pass
                isteyen = None
                if (istekli and not cift and istekler) or (turnuva and turnuva.get("yorum")):
                    # bu maçı isteyen yorum (seçilen en yeni istek): videonun altına kart, açıklamada etiket
                    from . import yorum_karti as yk
                    isteyen = (turnuva or {}).get("yorum") or next(
                        (x[3] for x in istekler if tuple(sorted(x[:2])) == cift_k), None)
                    if isteyen:
                        kart = yk.kart_ciz(isteyen.get("kim", "?"), isteyen.get("metin", ""),
                                           int(isteyen.get("begeni") or 0), h.get("dil", "en"),
                                           isteyen.get("plat", "youtube"))
                        await asyncio.to_thread(yk.videoya_ekle, mp4, kart)
                kim_ = ("@" + str(isteyen.get("kim", "")).lstrip("@").replace(" ", "")) if isteyen else ""
                if isteyen and isteyen.get("id") and isteyen.get("plat"):
                    # video paylaşılınca isteyenin yorumuna "istediğin dövüş yayında" cevabı yazılır
                    d.setdefault("istek_haber", {})[hid] = {"hesap": h["ad"], "plat": isteyen["plat"],
                                                            "id": str(isteyen["id"]), "kim": isteyen.get("kim", ""),
                                                            "t": time.time()}
                if isteyen and isteyen.get("kim"):
                    # ilk yorumda isteyene teşekkür (haber kaydı yayın anında silinir, bu ayrı tutulur)
                    ik = {k: v for k, v in (d.get("istek_kim") or {}).items()
                          if time.time() - float((v or {}).get("t", 0)) < 3 * 86400}
                    ik[hid] = {"kim": str(isteyen["kim"]).lstrip("@").strip()[:40], "t": time.time()}
                    d["istek_kim"] = ik
                if turnuva:
                    dort = sonuc["adlar"]
                    n_k = len(dort)
                    if h.get("dil") == "tr":
                        dort_b = [ac.baslik_tr(x) for x in dort]
                        ac_ = (f"{n_k} dövüşçü aynı anda, tek kazanan ⚔️ {', '.join(dort_b[:-1])} ve {dort_b[-1]}!\n"
                               f"🔥 Yorumlarda siz istediniz!" + (f" İsteyen: {kim_} 🙌" if kim_ else "") + "\n"
                               f"Sence kim kazandı? Sırada hangi {n_k} kapışsın? Yoruma yaz 👇\n\n"
                               f"#{bolum} {self.ARENA_ETIKET_TR.get(seri, '')} #shorts")
                        yt_b = f"{n_k}'lü Kapışma: {' vs '.join(dort_b)} | Kim Kazanır? ⚔️ #shorts"
                    else:
                        dort_b = [x.title() for x in dort]
                        ac_ = (f"{n_k} fighters at once, only 1 survives ⚔️ {', '.join(dort_b[:-1])} and {dort_b[-1]}!\n"
                               f"🔥 You asked for it in the comments!" + (f" Requested by {kim_} 🙌" if kim_ else "") + "\n"
                               f"Who won? Comment which {n_k} should fight next 👇\n\n"
                               f"#{bolum} {self.ARENA_ETIKET.get(seri, '')} #shorts")
                        yt_b = f"{n_k}-Way Battle: {' vs '.join(dort_b)} | Who Wins? ⚔️ #shorts"
                elif meydan and h.get("dil") == "tr":
                    a_b = ac.baslik_tr(a_ad)
                    ac_ = (f"{a_b} 3 rakibe karşı üst üste ⚔️ Hepsini yenebilir mi? Sonuna kadar izle!\n"
                           f"Sırada kim meydan okusun? Yoruma yaz 👇\n\n#{bolum} {self.ARENA_ETIKET_TR.get(seri, '')} #shorts")
                    yt_b = f"{a_b} 3 Rakibe Karşı | Hepsini Yenebilir mi? ⚔️ #{bolum} #shorts"
                elif meydan:
                    ac_ = (f"Can {a_ad.title()} beat 3 fighters in a row? ⚔️ Watch till the end!\n"
                           f"Comment who should take the challenge next 👇\n\n#{bolum} {self.ARENA_ETIKET.get(seri, '')} #shorts")
                    yt_b = f"{a_ad.title()} vs 3 Fighters In A Row | Can It Win? ⚔️ #{bolum} #shorts"
                elif h.get("dil") == "tr":
                    a_b, b_b = ac.baslik_tr(a_ad), ac.baslik_tr(b_ad)
                    istek_notu = ("\n🔥 Yorumlarda siz istediniz!" + (f" İsteyen: {kim_} 🙌" if kim_ else "")
                                  if istekli else "")
                    if rovans_bu:
                        istek_notu += "\n🔁 RÖVANŞ! Bu sefer kim kazanacak?"
                    if seri_[1] >= 2:
                        sad = ac.baslik_tr(ac.TR_CEVIRI.get(ar.kadro()[seri_[0]]["ad"], ar.kadro()[seri_[0]]["ad"]))
                        istek_notu += f"\n🔥 {sad} {seri_[1]} maçtır yenilmiyor! Seri devam edecek mi?"
                    if "(kıl payı)" in str(sonuc.get("ozet") or "") or "(by a hair)" in str(sonuc.get("ozet") or ""):
                        istek_notu += "\n⏳ Son saniyeye kadar izle, maç kıl payı bitiyor!"     # kazanan söylenmez
                    ac_ = (f"{a_b} vs {b_b} ⚔️ Sence kim kazanır?{istek_notu}\n"
                           f"Sırada kim dövüşsün? Yoruma yaz 👇\n\n#{bolum} {self.ARENA_ETIKET_TR.get(seri, '')} #shorts")
                    yt_b = f"{a_b} vs {b_b} | Kim Kazanır? ⚔️ #{bolum} #shorts"
                else:
                    istek_notu = ("\n🔥 You asked for it in the comments!" + (f" Requested by {kim_} 🙌" if kim_ else "")
                                  if istekli else "")
                    if rovans_bu:
                        istek_notu += "\n🔁 REMATCH! Who wins this time?"
                    if seri_[1] >= 2:
                        istek_notu += (f"\n🔥 {ar.kadro()[seri_[0]]['ad'].title()} is on a {seri_[1]}-win streak! "
                                       f"Will it continue?")
                    if "(kıl payı)" in str(sonuc.get("ozet") or "") or "(by a hair)" in str(sonuc.get("ozet") or ""):
                        istek_notu += "\n⏳ Watch till the last second, it comes down to a hair!"
                    ac_ = (f"{a_ad.title()} vs {b_ad.title()} ⚔️ Who wins?{istek_notu}\n"
                           f"Comment who should fight next 👇\n\n#{bolum} {self.ARENA_ETIKET.get(seri, '')} #shorts")
                    yt_b = f"{a_ad.title()} vs {b_ad.title()} | Who Wins? ⚔️ #{bolum} #shorts"
                ozgun_ad = {x for k_ in ar.kadro().values() if k_.get("ozgun") or k_.get("yeni")
                            for x in (k_["ad"], ac.TR_CEVIRI.get(k_["ad"], ""))}
                if {str(a_ad).upper(), str(b_ad).upper()} & {x.upper() for x in ozgun_ad if x}:   # bizim özgün savaşçımız
                    ac_ = ("🆕 YENİ SAVAŞÇI! " if h.get("dil") == "tr" else "🆕 NEW FIGHTER! ") + ac_
                if sonuc.get("mekan") == "yilbasi":         # karlı yılbaşı arenası: mevsim etiketi
                    ac_ += " #yılbaşı #yeniyıl" if h.get("dil") == "tr" else " #newyear #christmas"
                    yt_b = "🎄 " + yt_b
                pm = {"instagram": ac_, "tiktok": ac_.replace("\n", " "), "youtube_baslik": yt_b[:100],
                      "youtube_aciklama": ac_}
                (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
                (klasor / "aciklama.txt").write_text(ac_, encoding="utf-8")
                (klasor / "bilgi.json").write_text(json.dumps({
                    "yayinci": "arena", "platform": "arena", "hesap": h["ad"], "dil": h.get("dil", "en"), "tur": "arena",
                    "puan": float(self.cfg.get("arena_puan", 8.8)) + (0.5 if turnuva else 0.0), "surum": SURUM,
                    "sure": float(sonuc.get("sure", 40)),
                    "neden": f"arena #{bolum}: {a_ad} vs {b_ad}" + (" (yorum isteği)" if istekli else "")
                             + (f" | {sonuc['ozet']}" if sonuc.get("ozet") else ""),
                    **({"deney": deney_} if deney_ else {})},
                    ensure_ascii=False, indent=1), encoding="utf-8")
                d = self._durum_oku()
                d.setdefault("arena_bolum", {})[h["ad"]] = bolum
                d.setdefault("arena_yapilan", {}).setdefault(h["ad"], []).append(list(cift_k))
                d["arena_yapilan"][h["ad"]] = d["arena_yapilan"][h["ad"]][-300:]
                kar_ = (list(turnuva["kisiler"]) if turnuva else ([kah] + list(rakip)) if meydan
                        else ([] if cift_k[0] in TAKIM_AD_ else [x for x in cift_k if x]))
                if kar_:
                    ak = d.setdefault("arena_kar", {})
                    ak[hid] = kar_
                    for k_ in list(ak)[:-600]:
                        del ak[k_]
                d.setdefault("arena_son", {}).setdefault(h["ad"], []).append(hid)
                d["arena_son"][h["ad"]] = d["arena_son"][h["ad"]][-20:]
                kim_k = ar.kisi_anahtar((isteyen or {}).get("kim", ""))
                if kim_k:
                    bugun = zaman.now().date()
                    ki = d.setdefault("arena_isteyen", {}).setdefault(h["ad"], {})
                    ki[kim_k] = bugun.isoformat()
                    for k_ in [k_ for k_, g_ in ki.items() if g_ < (bugun - timedelta(days=7)).isoformat()]:
                        del ki[k_]
                    engelli.add(kim_k)
                    istekler = [x for x in istekler if ar.kisi_anahtar(x[3].get("kim", "")) not in engelli]
                self._durum_yaz(d)
                yapilan.add(cift_k)
                yapilan_toplam += 1
                log.info("⚔️ arena videosu hazır (%s): %s vs %s, kazanan %s", h["ad"], a_ad, b_ad, sonuc.get("kazanan"))
                await self._gonder(klasor)
        return yapilan_toplam

    def _arena_resimleri_hazirla_bir_kez(self) -> None:
        d = self._durum_oku()
        if d.get("arena_resim_gun") == zaman.now().date().isoformat():
            return
        d["arena_resim_gun"] = zaman.now().date().isoformat()
        self._durum_yaz(d)
        self._arena_resimleri_hazirla()

    async def derleme_uret(self) -> int:
        """Haftalık geri sayım derlemesi: hesabın son 7 günde EN ÇOK İZLENEN 5 klibi (izlenme yoksa puan).
        Uzun Reels (~50 sn) daha çok kişiye ulaşıyor; geri sayım sona kadar izletir."""
        from .duello import derleme_video
        kayit = self.performans._oku()
        yapilan = 0
        d = self._durum_oku()
        bolum = int(d.get("derleme_bolum", 0)) + 1
        for h in self._hesaplar():
            adaylar = []
            for k in (self.klasor / "paylasildi" / h["ad"]).glob("*"):
                try:
                    b = json.loads((k / "bilgi.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                mp4 = k / f"{k.name}.mp4"
                if (not mp4.exists() or b.get("an_video") is None or b.get("tur") in ("duello", "derleme")
                        or time.time() - k.stat().st_mtime > 8 * 86400):
                    continue
                izl = sum(int((v or {}).get("izlenme", 0)) for v in ((kayit.get(k.name) or {}).get("sayilar") or {}).values())
                adaylar.append((izl, float(b.get("puan", 0)), mp4, b))
            adaylar.sort(key=lambda x: (-x[0], -x[1]))
            secim, gorulen = [], set()
            for a in adaylar:                       # önce farklı yayıncılar
                if str(a[3].get("yayinci")) not in gorulen:
                    secim.append(a)
                    gorulen.add(str(a[3].get("yayinci")))
                if len(secim) == 5:
                    break
            for a in adaylar:                       # yetmezse aynı yayıncıdan da
                if len(secim) >= 5:
                    break
                if a not in secim:
                    secim.append(a)
            if len(secim) < 3:
                log.info("haftalık derleme (%s): yeterince paylaşılmış klip yok", h["ad"])
                continue
            secim.sort(key=lambda x: (-x[0], -x[1]))
            hid = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_derleme_{h['ad']}"
            klasor = self.klasor / "bekleyen" / hid
            klasor.mkdir(parents=True, exist_ok=True)
            mp4 = klasor / f"{hid}.mp4"
            try:
                await asyncio.to_thread(derleme_video, [(x[2], float(x[3]["an_video"]), str(x[3].get("yayinci") or ""))
                                                        for x in secim], mp4, h["dil"])
            except Exception as e:  # noqa: BLE001
                log.warning("haftalık derleme yapılamadı: %r", e)
                shutil.rmtree(klasor, ignore_errors=True)
                continue
            n = len(secim)
            adlar = ", ".join(dict.fromkeys(str(x[3].get("yayinci") or "") for x in secim))
            if h["dil"] == "tr":
                kb = f"Haftanın en iyi {n} anı"
                ac = (f"Haftanın en iyi {n} GTA 6 anı 🔥 Sence 1 numara hangisi olmalıydı? 👇\n\n🎮 {adlar}"
                      f"\n\n#gta6 #gtavi #gta6türkiye #oyun")
                yt_b = f"Haftanın En İyi {n} GTA 6 Anı #{bolum} #shorts"
            else:
                kb = f"Top {n} of the week"
                ac = (f"Top {n} GTA 6 moments of the week 🔥 Which one should be #1? 👇\n\n🎮 {adlar}"
                      f"\n\n#gta6 #gtavi #gaming #gtaclips")
                yt_b = f"Top {n} GTA 6 Moments of the Week #{bolum} #shorts"
            await asyncio.to_thread(self._kapak, mp4, kb, 2.0, 40.0, f"#{bolum}", h["dil"])
            pm = {"instagram": ac, "tiktok": ac.replace("\n", " "), "youtube_baslik": yt_b[:100],
                  "youtube_aciklama": f"{ac}\n#shorts"}
            (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
            (klasor / "aciklama.txt").write_text(ac, encoding="utf-8")
            (klasor / "bilgi.json").write_text(json.dumps({
                "yayinci": "derleme", "platform": "derleme", "hesap": h["ad"], "dil": h["dil"], "tur": "derleme",
                "puan": float(self.cfg.get("derleme_puan", 9.0)), "surum": SURUM, "sure": 50,
                "neden": f"haftalık derleme #{bolum}: {adlar}"}, ensure_ascii=False, indent=1), encoding="utf-8")
            yapilan += 1
            log.info("🏅 haftalık derleme hazır (%s): %s", h["ad"], adlar)
            await self._gonder(klasor)
        if yapilan:
            d = self._durum_oku()
            d["derleme_bolum"] = bolum
            self._durum_yaz(d)
        return yapilan

    async def meme_uret(self, adet: int | None = None) -> int:
        """Her açık hesap için meme videosu yap ve onaya yolla. Kaç tane yapıldığını döndürür."""
        if adet is None and not self._uretim_acik("meme"):
            return 0
        adet = int(self.cfg.get("gunluk_meme", 2)) if adet is None else adet
        hamlar = sorted((self.klasor / "ham").glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)[:40]
        if not hamlar or adet <= 0:
            return 0
        d = self._durum_oku()
        kullanilan = set(d.get("kullanilan_meme") or [])
        yapilan = 0
        for h in self._hesaplar():
            metinler = await asyncio.to_thread(meme.meme_metinleri, self.yazar, h["dil"], adet, kullanilan)
            for i, (yazi, aciklama) in enumerate(metinler):
                hid = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_meme{i}_{h['ad']}"
                klasor = self.klasor / "bekleyen" / hid
                klasor.mkdir(parents=True, exist_ok=True)
                mp4 = klasor / f"{hid}.mp4"
                try:
                    await asyncio.to_thread(meme.meme_video, random.choice(hamlar), yazi, mp4, h["imza"])
                except Exception as e:  # noqa: BLE001
                    log.warning("meme yapılamadı: %r", e)
                    shutil.rmtree(klasor, ignore_errors=True)
                    continue
                tek = yazi.replace("\n", " / ")
                tags = f"{OYUN.etiket} #meme"
                pm = {"instagram": f"{aciklama} {tags}".strip(), "tiktok": f"{aciklama} {tags}".strip(),
                      "youtube_baslik": f"{tek[:85]} #shorts", "youtube_aciklama": f"{tek}\n{tags} #shorts"}
                (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
                (klasor / "aciklama.txt").write_text(pm["instagram"], encoding="utf-8")
                (klasor / "bilgi.json").write_text(json.dumps({
                    "yayinci": "meme", "platform": "meme", "hesap": h["ad"], "dil": h["dil"], "puan": 6.0, "surum": SURUM, "sure": 20,
                    "neden": "günlük meme", "meme": yazi}, ensure_ascii=False, indent=1), encoding="utf-8")
                kullanilan.add(yazi)
                yapilan += 1
                await self._gonder(klasor)
        d = self._durum_oku()
        d["kullanilan_meme"] = sorted(kullanilan)[-200:]
        self._durum_yaz(d)
        return yapilan

    # ---------- disk temizliği + Telegram'da bulma ----------
    def _klasor_boyutu(self, yol: Path) -> int:
        top = 0
        for p_ in yol.rglob("*"):
            try:
                if p_.is_file():
                    top += p_.stat().st_size
            except OSError:
                pass
        return top

    def _temizligi_baslat(self, sessiz: bool) -> bool:
        """Disk temizliğini arka planda başlat (aynı anda tek temizlik). Bitince Telegram'a sonuç."""
        if getattr(self, "_temizlik_gorevi", None) and not self._temizlik_gorevi.done():
            return False

        async def calis():
            try:
                sayi, bayt = await asyncio.to_thread(self.disk_temizle)
                if not sessiz or bayt > 1e9:
                    kalan = await asyncio.to_thread(self._klasor_boyutu, self.klasor)
                    await self.bot.mesaj(f"🧹 Temizlik bitti: {sayi} eski dosya/klasör silindi, {bayt / 1e9:.1f} GB yer "
                                         f"açıldı. Klip klasörü şu an {kalan / 1e9:.1f} GB.\n"
                                         "Eski videolar Telegram'da duruyor: /bul ile bulursun.")
            except Exception:  # noqa: BLE001
                log.exception("disk temizliği")
        self._temizlik_gorevi = asyncio.create_task(calis())
        return True

    def disk_temizle(self) -> tuple[int, int]:
        """Videolar zaten Telegram'da duruyor: bilgisayarda sadece son günün videoları kalsın.
        - paylaşılanlar: 'disk_tutma_gun' (varsayılan 1) günden eskilerin VİDEO dosyaları silinir (küçük bilgi
          dosyaları istatistik için kalır); haftalık derleme için hesap başına haftanın en iyi 6 videosu korunur
        - düşük puanlılar, ham, geçici: 1 günden eski her şey
        - bekleyen / sıradakiler: 3 günden eski (zaten paylaşılamaz, bayatladı)
        -> (silinen dosya sayısı, kazanılan bayt)"""
        gun = float(self.cfg.get("disk_tutma_gun", 1))
        simdi = time.time()
        sayi, bayt = 0, 0
        video_uz = {".mp4", ".mov", ".mkv", ".ts", ".webm", ".m4a", ".wav", ".aac", ".mp3", ".jpg", ".png"}

        def sil(p_: Path) -> None:
            nonlocal sayi, bayt
            try:
                if p_.is_dir():
                    b_ = self._klasor_boyutu(p_)
                    shutil.rmtree(p_, ignore_errors=True)
                else:
                    b_ = p_.stat().st_size
                    p_.unlink(missing_ok=True)
                sayi += 1
                bayt += b_
            except OSError:
                pass

        def yas(p_: Path) -> float:
            try:
                return (simdi - p_.stat().st_mtime) / 86400
            except OSError:
                return 0.0
        # paylaşılanlar
        kayit = self.performans._oku()
        for hk in (self.klasor / "paylasildi").glob("*"):
            if not hk.is_dir():
                continue
            hafta = [k for k in hk.glob("*") if k.is_dir() and gun < yas(k) <= 8]
            def izl(k):
                return sum(int((v or {}).get("izlenme", 0)) for v in ((kayit.get(k.name) or {}).get("sayilar") or {}).values())
            koru = {k.name for k in sorted(hafta, key=izl, reverse=True)[: int(self.cfg.get("derleme_koru", 6))]}
            for k in hk.glob("*"):
                if k.is_dir() and yas(k) > gun and k.name not in koru:
                    for f in k.iterdir():
                        if f.suffix.lower() in video_uz:
                            sil(f)
        # geçici / düşük puan / ham
        for alt, sinir in (("dusuk_puan", 1.0), ("ham", 1.0), ("izleyici_tampon", 1.0), ("_is", 1.0),
                           ("bekleyen", 3.0)):
            for k in (self.klasor / alt).glob("*"):
                if yas(k) > max(sinir, gun if alt != "bekleyen" else sinir):
                    sil(k)
        for k in (self.klasor / "hazir").glob("*/*"):
            if yas(k) > 3.0:
                sil(k)
        return sayi, bayt

    async def _bul(self, arg: str) -> str:
        """/bul wtcn  ·  /bul ARENA5  ·  /bul 20261201 — Telegram'a daha önce gelen videoları bulup en alta getirir."""
        q = arg.strip().lower()
        if not q:
            return ("Ne arayayım? Örnek: /bul wtcn  ·  /bul ARENA5  ·  /bul 20261201\n"
                    "İpucu: videoların altındaki #etiketlere dokununca da o yayıncının bütün videoları listelenir.")
        bulunan = []
        try:
            for satir in (self.klasor / "telegram_dizin.jsonl").read_text(encoding="utf-8").splitlines():
                try:
                    x = json.loads(satir)
                except ValueError:
                    continue
                metin = " ".join(str(x.get(k, "")) for k in ("hid", "yayinci", "hesap", "neden")).lower()
                if all(p_ in metin for p_ in q.split()) and x.get("mid"):
                    bulunan.append(x)
        except OSError:
            pass
        if not bulunan:
            return f"'{arg}' ile eşleşen video bulamadım. (Telegram'ın kendi aramasına da yazabilirsin.)"
        bulunan.sort(key=lambda x: -float(x.get("t", 0)))
        for x in bulunan[:5][::-1]:
            try:
                await self.bot.ilet(int(x["mid"]))
            except Exception as e:  # noqa: BLE001
                log.debug("iletilemedi: %r", e)
        return f"🔎 {len(bulunan)} video bulundu, en yeni {min(5, len(bulunan))} tanesi yukarıda."

    # ---------- HİKAYE (HIKAYE_TR / HIKAYE_EN: "Sen Karar Ver" dizileri, yorumlar sonraki bölümü seçer) ----------
    def _hikaye_dizisi(self) -> str:
        from . import hikaye
        d = self._durum_oku()
        sec = d.get("hikaye_dizi") or self.cfg.get("hikaye_dizi")
        if sec in hikaye.hikayeler():
            return sec
        kafa = [x for x in hikaye.hikayeler() if hikaye.hikaye_oku(x).get("tarz") == "kafa"]
        return (kafa or hikaye.hikayeler() or [""])[-1]

    async def hikaye_yeni(self, hesap: str = "HIKAYE_TR") -> int:
        """Gemini ile sıfırdan rastgele yeni bir dizi yaz, 1. bölümünün videosunu yap (Telegram'a gelir)."""
        from . import hikaye_yazar as hy
        if not hy.acik():
            await self.bot.mesaj("📖 Yeni hikaye yazmak için Gemini anahtarı lazım (ücretsiz). Telegram'a yaz: /sesanahtar <anahtar>")
            return 0
        try:
            konsol.yaz(f"✍️ {hesap}: yeni hikaye dizisi yazılıyor...")
            hid = await asyncio.to_thread(hy.dizi_baslat, self._hikaye_oto_klasor(), hesap, [])
        except Exception as e:  # noqa: BLE001
            log.exception("yeni hikaye yazılamadı")
            await self.bot.mesaj(f"❌ Yeni hikaye yazılamadı: {e}"[:300])
            return 0
        konsol.yaz(f"📖 {hesap}: yeni dizi '{hid}' yazıldı, video hazırlanıyor...")
        return await self.hikaye_uret(hesap, hid, "1")

    async def hikaye_uret(self, hesap: str = "", dizi: str = "", bolum: str = "") -> int:
        """Hikaye hesaplarına sıradaki bölüm. Önceki bölümün YouTube yorumlarındaki A/B oyları sayılır, kazanan dal
        yazılmışsa o yapılır. Sıradaki bölüm yazılmamışsa Telegram'a haber verir (Claude'a yazdırırsın)."""
        from . import hikaye, paylas
        yapilan = 0
        kaynak = self._hesaplar(hepsi=True) if hesap else self._hesaplar(arena=True)
        for h in kaynak:
            if h.get("arena") != "hikaye" or (hesap and h["ad"] != hesap.upper()):
                continue
            d = self._durum_oku()
            sira = (d.get("hikaye_sira") or {}).get(h["ad"]) or {}
            hid = dizi or sira.get("hid") or self._hikaye_dizisi()
            if not hid:
                continue
            veri = hikaye.hikaye_oku(hid)
            oy, oy_not = None, ""
            if not bolum and sira.get("hid") == hid and sira.get("bolum"):
                yorumlar: list[str] = []
                try:   # önceki bölümün yorumları (YouTube)
                    yt = paylas.YouTube(self._yt_istemci(h["ad"]), self.kok / "youtube" / f"{h['ad']}.json")
                    vid = ((self.performans._oku().get(sira.get("klip", "")) or {}).get("kimlik") or {}).get("youtube")
                    if vid and yt.bagli_mi():
                        yorumlar = await asyncio.to_thread(lambda: [str(x) for x in yt.yorumlar(str(vid), 200)])
                except Exception as e:  # noqa: BLE001
                    log.debug("hikaye yorumları okunamadı: %r", e)
                a, b = hikaye.oy_say(yorumlar)
                oy = "A" if a >= b else "B"
                oy_not = f"oylar: A {a} · B {b}"
            sonraki = bolum or hikaye.sonraki_bolum(veri, sira.get("bolum") if sira.get("hid") == hid else None, oy)
            if not sonraki:
                n = int(re.match(r"\d+", str(sira.get("bolum", "0"))).group()) + 1
                uyari_k = f"{hid}_{n}"
                if d.get("hikaye_uyari") != uyari_k:
                    d["hikaye_uyari"] = uyari_k
                    self._durum_yaz(d)
                    await self.bot.mesaj(f"📖 {h['ad']}: '{hid}' dizisinin {n}. bölümü henüz yazılmadı ({oy_not or 'oy yok'}, "
                                         f"kazanan: {oy or '-'}).\nBilgisayarındaki Claude'a yaz:  hikaye yaz {hid} {n} {oy or ''}")
                continue
            hid_k = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_hikaye_{h['ad']}"
            klasor = self.klasor / "bekleyen" / hid_k
            klasor.mkdir(parents=True, exist_ok=True)
            hikaye.GEMINI_ZORUNLU[0] = bool(self.cfg.get("gemini_zorunlu", True))
            try:
                sonuc = await asyncio.to_thread(hikaye.bolum_video, hid, sonraki, klasor / f"{hid_k}.mp4", h["dil"])
            except Exception as e:  # noqa: BLE001
                log.warning("hikaye videosu yapılamadı (%s): %r", h["ad"], e)
                shutil.rmtree(klasor, ignore_errors=True)
                if isinstance(e, hikaye.GeminiSesYok):
                    await self.bot.mesaj(f"🎙 {h['ad']}: Gemini sesi şu an alınamıyor ({e}). Ses hep aynı kalsın diye "
                                         "Microsoft sesiyle yapmadım. Gemini kotası açılınca tekrar dene (genelde ertesi gün).")
                    return yapilan
                continue
            ac_ = hikaye.aciklama(sonuc, h["dil"])
            yt_b = hikaye.yt_baslik(sonuc, h["dil"])
            pm = {"instagram": ac_, "tiktok": ac_.replace("\n", " "), "youtube_baslik": yt_b[:100], "youtube_aciklama": ac_}
            (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
            (klasor / "aciklama.txt").write_text(ac_, encoding="utf-8")
            (klasor / "bilgi.json").write_text(json.dumps({
                "yayinci": "hikaye", "platform": "hikaye", "hesap": h["ad"], "dil": h["dil"], "tur": "hikaye",
                "puan": float(self.cfg.get("hikaye_puan", 8.9)), "surum": SURUM, "sure": float(sonuc.get("sure", 60)),
                "neden": f"hikaye {hid} bölüm {sonraki}" + (f" ({oy_not})" if oy_not else "")
                         + (f" | {sonuc['ozet']}" if sonuc.get("ozet") else "")},
                ensure_ascii=False, indent=1), encoding="utf-8")
            d = self._durum_oku()
            d.setdefault("hikaye_sira", {})[h["ad"]] = {"hid": hid, "bolum": sonraki, "klip": hid_k}
            self._durum_yaz(d)
            yapilan += 1
            log.info("📖 hikaye bölümü hazır (%s): %s %s", h["ad"], hid, sonraki)
            await self._gonder(klasor)
        return yapilan

    async def bilgi_uret(self, hesap: str = "", bid: str = "") -> int:
        """'Neden...?' bilgi videosu: bilgi hesapları (arena: bilgi) yoksa hikaye hesaplarına. Her hesapta daha önce
        yapılmamış sıradaki konu seçilir; konular bitince Telegram'a haber verir (Claude'a yeni konu yazdırırsın)."""
        from . import hikaye
        hepsi = self._hesaplar(hepsi=True) if hesap else self._hesaplar(arena=True)
        hedef = [h for h in hepsi if h.get("arena") == "bilgi"] or [h for h in hepsi if h.get("arena") == "hikaye"]
        yapilan = 0
        for h in hedef:
            if hesap and h["ad"] != hesap.upper():
                continue
            d = self._durum_oku()
            eski = set((d.get("bilgi_yapilan") or {}).get(h["ad"]) or [])
            konu = bid or next((x for x in hikaye.bilgiler() if x not in eski), "")
            if not konu:
                if d.get("bilgi_uyari") != str(len(eski)):
                    d["bilgi_uyari"] = str(len(eski))
                    self._durum_yaz(d)
                    await self.bot.mesaj(f"🤔 {h['ad']}: yazılmış bilgi videosu konuları bitti ({len(eski)} tane yapıldı).\n"
                                         "Bilgisayarındaki Claude'a yaz:  bilgi yaz <konu>")
                continue
            hid_k = f"{zaman.now().strftime('%Y%m%d_%H%M%S')}_bilgi_{h['ad']}"
            klasor = self.klasor / "bekleyen" / hid_k
            klasor.mkdir(parents=True, exist_ok=True)
            try:
                sonuc = await asyncio.to_thread(hikaye.bolum_video, konu, "1", klasor / f"{hid_k}.mp4", h["dil"])
            except Exception as e:  # noqa: BLE001
                log.warning("bilgi videosu yapılamadı (%s): %r", h["ad"], e)
                shutil.rmtree(klasor, ignore_errors=True)
                continue
            veri = hikaye.hikaye_oku(konu)
            ac_ = hikaye.bilgi_aciklama(sonuc, veri, h["dil"])
            yt_b = f"{sonuc['baslik'].capitalize()} 🤔 #shorts"
            pm = {"instagram": ac_, "tiktok": ac_.replace("\n", " "), "youtube_baslik": yt_b[:100], "youtube_aciklama": ac_}
            (klasor / "aciklama.json").write_text(json.dumps(pm, ensure_ascii=False, indent=1), encoding="utf-8")
            (klasor / "aciklama.txt").write_text(ac_, encoding="utf-8")
            (klasor / "bilgi.json").write_text(json.dumps({
                "yayinci": "bilgi", "platform": "hikaye", "hesap": h["ad"], "dil": h["dil"], "tur": "bilgi",
                "puan": float(self.cfg.get("hikaye_puan", 8.9)), "surum": SURUM, "sure": float(sonuc.get("sure", 60)),
                "neden": f"bilgi videosu: {konu}"}, ensure_ascii=False, indent=1), encoding="utf-8")
            d = self._durum_oku()
            d.setdefault("bilgi_yapilan", {}).setdefault(h["ad"], []).append(konu)
            self._durum_yaz(d)
            yapilan += 1
            log.info("🤔 bilgi videosu hazır (%s): %s", h["ad"], konu)
            await self._gonder(klasor)
        return yapilan

    BAGLA_YARDIM = (
        "🔗 HESAP BAĞLAMA (ücretsiz)\n\n"
        "📸 INSTAGRAM\n"
        "1) Instagram → Ayarlar → Hesap türü → Profesyonel hesaba geç (İçerik üreticisi)\n"
        "2) developers.facebook.com → Uygulama oluştur → 'Instagram'da içeriği yönet'\n"
        "3) Uygulama rolleri → Instagram Test Kullanıcısı ekle → Instagram'da daveti kabul et\n"
        "4) Instagram → 'Instagram girişi ile API kurulumu' → Erişim anahtarı oluştur → kopyala\n"
        "5) Buraya yaz:  /bagla instagram TR anahtar @kullaniciadi   (mesajın hemen silinir)\n"
        "   (Yeni uygulamalarda 'API setup with Unified login' → yapılandırma oluştur → anahtar oluştur)\n\n"
        "▶️ YOUTUBE\n"
        "1) console.cloud.google.com → Yeni proje → 'YouTube Data API v3' etkinleştir\n"
        "2) OAuth izin ekranı → Harici → Uygulamayı yayınla\n"
        "3) Kimlik bilgileri → OAuth istemci kimliği → 'TV ve Sınırlı Giriş Cihazları' → JSON indir\n"
        "4) O JSON dosyasını buraya gönder (dosya olarak)\n"
        "5) /bagla youtube TR yaz → sana bir kod gelir → telefonda google.com/device'a gir, kodu yaz, izin ver\n\n"
        "📘 FACEBOOK REELS: /bagla facebook  ·  🧵 THREADS: /bagla threads  (adımlar için yaz)\n"
        "Durum: /paylasim")

    async def _bagla(self, arg: str) -> str:
        from . import paylas
        p = arg.split()
        if len(p) < 2:
            return self.BAGLA_YARDIM
        plat, hesap = p[0].lower(), p[1].upper()
        # örnekteki "anahtar" kelimesi yanlışlıkla bırakıldıysa atla (asıl anahtar arkasında)
        while len(p) > 3 and p[2].strip("<>`'\"").lower() in ("anahtar", "token", "key", "anahtarı", "kod"):
            p.pop(2)
        if hesap not in {h["ad"] for h in self._hesaplar(hepsi=True)}:
            return (f"Hesap adı TR, EN, ARENA1-ARENA5, HIKAYE_TR, HIKAYE_EN, SATRANC_TR ya da SATRANC_EN olmalı "
                    f"(yazdığın: {hesap})")
        if plat == "instagram":
            if len(p) < 3:
                return "Anahtarı da yaz:  /bagla instagram TR anahtar"
            ham = p[2].strip().strip('"\'<>`')
            if "…" in ham or "..." in ham:
                return ("⚠️ Anahtar yarım kopyalanmış (içinde '...' var). Meta'da 'Generate token' penceresindeki "
                        "KOPYALA butonunu kullan, yazıyı elle seçme.")
            if not re.fullmatch(r"[A-Za-z0-9_\-]{60,}", ham):
                return (f"⚠️ Bu bir anahtara benzemiyor ({len(ham)} karakter). Anahtar IGAA ya da EAA ile başlayan, "
                        "boşluksuz, 150+ karakterlik bir yazıdır. 'Generate token' penceresindeki kopyala butonunu kullan.")
            token = ham + (f"|{p[3].strip()}" if len(p) > 3 else "")
            try:
                ig = paylas.Instagram(token, self.kok / "instagram" / f"{hesap}.json")
                k = await asyncio.to_thread(ig.hesap)
            except Exception as e:  # noqa: BLE001
                return f"⚠️ Bu anahtar çalışmadı: {e}"[:300]
            if ig.api == paylas.FB_API:
                # Facebook anahtarı (Graph Explorer): süresi 60 gün. Instagram'a bağlı Facebook SAYFASININ anahtarı ise
                # hiç bitmez -> onu sakla (aynı yetkiyle Reels paylaşır)
                try:
                    sayfa_tok = await asyncio.to_thread(paylas.ig_sayfa_anahtari, ham, k["id"])
                    if sayfa_tok:
                        token = f"{sayfa_tok}|{k['id']}"
                except Exception as e:  # noqa: BLE001
                    log.debug("sayfa anahtarı alınamadı: %r", e)
            d = self._durum_oku()
            d.setdefault("ig_token", {})[hesap] = token
            self._durum_yaz(d)
            return f"✅ {hesap} hesabı Instagram'a bağlandı: @{k['kullanici']}\nReels'ler paylaşım saatinde kendiliğinden paylaşılacak."
        if plat in ("facebook", "threads"):
            if len(p) < 3:
                return (f"Anahtarı da yaz:  /bagla {plat} {hesap} anahtar" + ("  [sayfa adı]" if plat == "facebook" else "")
                        + "\nAdımlar için: /bagla")
            tok = p[2].strip().strip('"\'<>`')
            if not re.fullmatch(r"[A-Za-z0-9_\-]{60,}", tok):
                return "⚠️ Bu bir anahtara benzemiyor. Kopyala butonunu kullan, '...' ile biten yarım yazıyı alma."
            ek = " ".join(p[3:]).strip()
            try:
                if plat == "facebook":
                    tam = tok + (f"|{ek}" if ek else "")
                    s_ = await asyncio.to_thread(lambda: paylas.Facebook(tam).sayfa())
                    ad_ = s_["ad"]
                    # kullanıcı anahtarı 60 günde biter; ondan alınan SAYFA anahtarı bitmez -> sayfa anahtarını sakla
                    if s_.get("token") and s_["token"] != tok:
                        tam = s_["token"]
                else:
                    tam = tok
                    k_ = await asyncio.to_thread(
                        lambda: paylas.Threads(tam, self.kok / "threads" / f"{hesap}.json").hesap())
                    ad_ = "@" + k_["kullanici"]
            except Exception as e:  # noqa: BLE001
                return f"⚠️ Bu anahtar çalışmadı: {e}"[:300]
            d = self._durum_oku()
            d.setdefault("fb_token" if plat == "facebook" else "th_token", {})[hesap] = tam
            self._durum_yaz(d)
            return f"✅ {hesap} hesabı {'Facebook' if plat == 'facebook' else 'Threads'}'e bağlandı: {ad_}"
        if plat == "youtube":
            istemci = self._yt_istemci(hesap)
            if not istemci.exists():
                return "Önce Google'dan indirdiğin JSON dosyasını buraya gönder (/bagla yaz, adımlar orada)."
            if os.name == "nt" and "tarayici" in " ".join(p[2:]).lower():
                # Bilgisayarda tarayıcıyla bağla: yorum okuma izni (youtube.force-ssl) SADECE bu yolla alınabiliyor
                # (telefon/kod yöntemi bu izni vermiyor -> "insufficient authentication scopes")
                jeton = self.kok / "youtube" / f"{hesap}.json"

                async def tarayici():
                    try:
                        await asyncio.to_thread(paylas.youtube_bagla, istemci, jeton, 900)
                        yt_ = paylas.YouTube(istemci, jeton)
                        try:
                            await asyncio.to_thread(yt_.yorumlar, "dQw4w9WgXcQ", 1)
                            ek_ = " Yorum okuma izni de tamam ✅"
                        except Exception as e2:  # noqa: BLE001
                            ek_ = f" Ama yorum okunamadı: {e2}"[:200]
                        await self.bot.mesaj(f"✅ {hesap} hesabının YouTube kanalı bağlandı.{ek_}")
                    except Exception as e:  # noqa: BLE001
                        await self.bot.mesaj(f"⚠️ {hesap} YouTube bağlanamadı: {e}"[:300])
                g = asyncio.create_task(tarayici())
                self._arka.add(g)
                g.add_done_callback(self._arka.discard)
                return (f"▶️ {hesap} için YouTube bağlama: BİLGİSAYARDA tarayıcı açıldı.\n"
                        f"1) {hesap} kanalının Google hesabını seç\n"
                        "2) 'Google bu uygulamayı doğrulamadı' derse: Gelişmiş → '...'a git\n"
                        "3) Kanalı seç, çıkan bütün kutucukları işaretle → Devam / İzin ver\n"
                        "4) 'Tamam! Bu pencereyi kapatabilirsin' yazınca kapat. Buraya ✅ gelecek.\n"
                        "(Hata 400 invalid_request çıkarsa: Google dosyan bu yöntemi desteklemiyor, normal /bagla youtube kullan)")
            try:
                cihaz = await asyncio.to_thread(paylas.youtube_cihaz_baslat, istemci)
            except Exception as e:  # noqa: BLE001
                return f"⚠️ {e}"[:400]

            async def bekle():
                try:
                    await asyncio.to_thread(paylas.youtube_cihaz_bekle, istemci, cihaz,
                                            self.kok / "youtube" / f"{hesap}.json")
                    await self.bot.mesaj(f"✅ {hesap} hesabının YouTube kanalı bağlandı. Shorts'lar kendiliğinden yüklenecek.")
                except Exception as e:  # noqa: BLE001
                    await self.bot.mesaj(f"⚠️ YouTube bağlanamadı: {e}"[:300])
            g = asyncio.create_task(bekle())
            self._arka.add(g)
            g.add_done_callback(self._arka.discard)
            return (f"▶️ {hesap} için YouTube bağlama:\n1) Telefonda aç: {cihaz.get('verification_url')}\n"
                    f"2) Bu kodu yaz: {cihaz.get('user_code')}\n3) Kanalını seç → İzin ver\n"
                    "Bitince buraya ✅ mesajı gelecek.")
        return self.BAGLA_YARDIM

    async def _belge(self, icerik: bytes, ad: str, aciklama: str) -> str:
        """Telegram'dan gönderilen dosya: Google'ın YouTube anahtar dosyası (client_secret JSON)."""
        try:
            j = json.loads(icerik.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return "Bu dosyayı tanımadım. YouTube için Google'dan indirdiğin .json dosyasını gönder."
        if not (j.get("installed") or j.get("web")):
            return "Bu JSON Google OAuth dosyası değil (içinde 'installed' yok)."
        hesap = next((h["ad"] for h in self._hesaplar(hepsi=True) if h["ad"] in (aciklama or "").upper().split()), "")
        hedef = self.kok / "youtube" / (f"client_secret_{hesap}.json" if hesap else "client_secret.json")
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_bytes(icerik)
        return (f"✅ Google anahtar dosyası kaydedildi{' (' + hesap + ')' if hesap else ''}.\n"
                + (f"Şimdi yaz:  /bagla youtube {hesap}" if hesap else "Şimdi yaz:  /bagla youtube TR   (EN için /bagla youtube EN)"))

    # ---------- anında paylaşım (çok yüksek puan) ----------
    def _kapak(self, mp4: Path, baslik: str, an: float, sure: float, etiket: str, dil: str) -> None:
        """Kapak resmi (kapak.jpg) + kapak karesinin zamanı (kapak.json). Olmazsa sessizce geç."""
        from .kapak import kapak_basa_ekle, kapak_yap
        try:
            r = kapak_yap(mp4, mp4.parent / "kapak.jpg", baslik, an, sure, etiket, dil)
            if r:
                ms = int(r[1] * 1000)
                # kapak videonun ilk anı olsun: TikTok/Instagram ilk kareyi kapak alır
                if self.cfg.get("kapak_basta", True) and kapak_basa_ekle(mp4, mp4.parent / "kapak.jpg"):
                    ms = 0
                (mp4.parent / "kapak.json").write_text(json.dumps({"ms": ms}), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            log.debug("kapak yapılamadı: %r", e)

    # platform başına günlük paylaşım sınırı (araştırma: Reels günde 1-3, Shorts'ta günün 2.'si sonrası düşer)
    # büyümek için daha sık paylaşım (API'lerin izin verdiği güvenli sınırlar: IG 50/gün, YouTube ~6/gün kota)
    GUNLUK_SINIR = {"instagram": 15, "facebook": 15, "threads": 15, "youtube": 6}

    def _platform_sinir(self, plat: str) -> int:
        ayar = self._durum_oku().get("gunluk_sinir") or self.cfg.get("gunluk_sinir") or {}
        return int(ayar.get(plat, self.GUNLUK_SINIR.get(plat, 3)))

    def _platform_sayi(self, hesap: str, plat: str, artir: bool = False) -> int:
        d = self._durum_oku()
        bugun = tarih.today().isoformat()
        sayac = {k: v for k, v in (d.get("plat_sayac") or {}).items() if k.startswith(bugun)}
        anahtar = f"{bugun}_{hesap}_{plat}"
        if artir:
            sayac[anahtar] = sayac.get(anahtar, 0) + 1
            d["plat_sayac"] = sayac
            self._durum_yaz(d)
        return sayac.get(anahtar, 0)

    def _anlik_esik(self) -> float:
        return float(self._durum_oku().get("anlik_esik", self.cfg.get("anlik_paylasim_puani", 8.5)))

    def _anlik_paylas_mi(self, hid: str, hesap: str, skor: float) -> bool:
        """Puanı çok yüksek (varsayılan 8.5+) klip saati beklemeden hemen paylaşılır.
        Aynı hesaba en az 'anlik_aralik_dk' (45 dk) arayla; arası dolmadıysa normal sıraya kalır (öncelikli)."""
        if not self._tam_otomatik() or skor < self._anlik_esik():
            return False
        sabit = bool(self._sabit_saatler()) and not self.cfg.get("sabit_saatte_anlik", False)
        # HIZ: viral an ilk paylaşanındır. Sabit saat düzeninde bile ÇOK yüksek puanlı klip beklemez;
        # bunun yerine bugünün bir sonraki boş paylaşım saati onun yerine sayılır (günlük sayı değişmez).
        sabit_esik = float(self.cfg.get("sabit_anlik_esik", 9.3))
        if sabit and skor < sabit_esik:
            log.info("⚡ %s puan %.1f: sabit saat düzeni, bir sonraki paylaşım saatinde ilk o gidecek", hid, skor)
            return False
        d = self._durum_oku()
        son = (d.get("son_anlik") or {}).get(hesap, 0)
        aralik = float(self.cfg.get("anlik_aralik_dk", 90 if sabit else 45))
        if time.time() - son < aralik * 60:
            log.info("⚡ %s puan %.1f ama %s hesabına az önce paylaşıldı, sıraya girdi", hid, skor, hesap)
            return False
        d.setdefault("son_anlik", {})[hesap] = time.time()
        self._durum_yaz(d)
        if sabit:
            simdi = zaman.now()
            for it in sorted(self.plan.gun_plani(simdi.date()).get(hesap) or [], key=lambda x: x.get("saat", "")):
                if it.get("durum") == "bekliyor" and not it.get("hid") and it.get("saat", "") > simdi.strftime("%H:%M"):
                    self.plan.ata(simdi.date().isoformat(), hesap, it["saat"], "-", "anlik")
                    log.info("⚡ %s %s saati bu anlık paylaşımın yerine sayıldı", hesap, it["saat"])
                    break
        log.info("⚡ puan %.1f: %s beklemeden HEMEN paylaşılıyor (viral an, hız önemli)", skor, hid)
        g = asyncio.create_task(self._hemen_paylas(hid))
        self._arka.add(g)
        g.add_done_callback(self._arka.discard)
        return True

    # ---------- paylaşılamayanları tekrar dene ----------
    @staticmethod
    def _kimlikler(oto: dict) -> dict:
        """Paylaşım sonucundan her platformdaki video kimliği (istatistik için). Gizli alanları sonuçtan çıkarır."""
        yt = str(oto.get("youtube", ""))
        return {"instagram": oto.pop("_instagram_id", ""), "facebook": oto.pop("_facebook_id", "") or oto.pop("_fb_id", ""),
                "threads": oto.pop("_threads_id", ""),
                "youtube": yt.rsplit("/", 1)[-1] if yt.startswith("http") else ""}

    def _tekrar_ekle(self, hid: str, hesap: str, plat: str) -> None:
        d = self._durum_oku()
        kuyruk = d.setdefault("tekrar", [])
        if not any(k["hid"] == hid and k["plat"] == plat for k in kuyruk):
            kuyruk.append({"hid": hid, "hesap": hesap, "plat": plat, "t": time.time(), "deneme": 0})
            self._durum_yaz(d)

    async def _tekrar_dene(self) -> int:
        """Bir platforma paylaşılamamış klipleri, platform tekrar çalışınca paylaş (en fazla 3 gün içinde, 6 deneme)."""
        d = self._durum_oku()
        kuyruk = [k for k in (d.get("tekrar") or []) if time.time() - k["t"] < 3 * 86400 and k["deneme"] < 6]
        if not kuyruk:
            if d.get("tekrar"):
                d["tekrar"] = []
                self._durum_yaz(d)
            return 0
        meta_engelli = time.time() < float(d.get("meta_engel", 0))
        yt_dolu = {h: (d.get("yt_sayac") or {}).get(f"{tarih.today().isoformat()}_{h}", 0)
                   >= int(self.cfg.get("youtube_gunluk", 6)) for h in {k["hesap"] for k in kuyruk}}
        basarili, kalan, islenen = [], [], 0
        for k in kuyruk:
            if time.time() < float(k.get("sonra", 0)):
                kalan.append(k)
                continue
            if k["plat"] == "threads" and self._threads_dinleniyor() > 0:
                continue   # Threads dinleniyor: bu video için Threads'ten vazgeç (yüklemeler interneti yemesin)
            if islenen >= 8 or (k["plat"] in ("instagram", "facebook", "threads") and meta_engelli) or (
                    k["plat"] == "youtube" and yt_dolu.get(k["hesap"])):
                kalan.append(k)
                continue
            yer = self._klip_yeri(k["hid"])
            if not yer:
                continue   # dosya silinmiş: bırak
            klasor = yer[1]
            mp4 = next(iter(klasor.glob("*.mp4")), None)
            try:
                pm = json.loads((klasor / "aciklama.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pm = {}
            h = next((x for x in self._hesaplar(hepsi=True) if x["ad"] == k["hesap"]), {})
            f = {"instagram": self._ig_paylas, "facebook": self._fb_paylas, "youtube": self._yt_paylas,
                 "threads": self._th_paylas}[k["plat"]]
            islenen += 1
            sonuc = await asyncio.to_thread(f, h, k["hesap"], mp4, pm)
            v = str(sonuc.get(k["plat"], "HATA: bağlı değil"))
            if v.startswith("HATA"):
                k["deneme"] += 1
                if k["plat"] == "instagram" and "2207085" in v and k.get("ig85", 0) < 2:
                    # Instagram işlemedi: hemen değil 3 saat sonra yeniden dene (gün içinde geçebiliyor), en fazla 2 kez
                    k["ig85"] = k.get("ig85", 0) + 1
                    k["sonra"] = time.time() + 3 * 3600
                    kalan.append(k)
                    continue
                if k["plat"] == "instagram" and "2207085" in v:
                    # Instagram bu videoyu işlemiyor: aynısını her yarım saatte bir yüklemek boşa (ve
                    # çok tekrar hesabı riskli gösterebilir); video Facebook/YouTube'da zaten var
                    log.info("Instagram %s videosunu yine işlemedi (2207085): bu video için vazgeçildi", k["hid"])
                    continue
                kalan.append(k)
                if "api access blocked" in v.lower():
                    d2 = self._durum_oku()
                    d2["meta_engel"] = time.time() + 12 * 3600
                    self._durum_yaz(d2)
                    meta_engelli = True
                continue
            self.plan.platform_isaretle(k["hid"], k["plat"], v)
            kimlik = {p_: x for p_, x in self._kimlikler(dict(sonuc)).items() if x and p_ == k["plat"]}
            if kimlik:
                self.performans.kaydet(k["hid"], k["hesap"], planmod.yayinci_adi(k["hid"]), kimlik,
                                       konu=self._video_konu(pm, mp4.parent))
            basarili.append((k, v))
        d = self._durum_oku()
        d["tekrar"] = kalan
        self._durum_yaz(d)
        if basarili:
            ikon = {"instagram": "📸 Instagram", "facebook": "📘 Facebook", "youtube": "▶️ YouTube", "threads": "🧵 Threads"}
            try:
                await self.bot.mesaj("♻️ Daha önce paylaşılamayanlar şimdi paylaşıldı:\n" + "\n".join(
                    f"{ikon[k['plat']]} [{k['hesap']}] {planmod.yayinci_adi(k['hid'])}: ✅ {v}" for k, v in basarili))
            except Exception as e:  # noqa: BLE001
                log.warning("tekrar bildirimi gönderilemedi: %r", e)
        return len(basarili)

    def _deneme_videosu(self) -> Path:
        """3 saniyelik küçük deneme videosu (Instagram kurallarına uygun)."""
        yol = self.klasor / "_is" / "deneme.mp4"
        if not yol.exists():
            yol.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([arac("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=3",
                            "-f", "lavfi", "-i", "sine=f=440:d=3", "-shortest", "-c:v", "libx264", "-profile:v", "high",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart",
                            str(yol)], check=True, creationflags=_PENCERESIZ, timeout=120)
        return yol

    def _paylasim_denemesi_ic(self) -> str:
        from . import paylas
        satir = ["🧪 PAYLAŞIM DENEMESİ (hiçbir şey yayınlanmadı)\n"]
        engel = float(self._durum_oku().get("meta_engel", 0))
        if time.time() < engel:
            satir.append("⏸ Meta engeli beklemesi aktif — deneme yine de yapılıyor\n")
        try:
            video = self._deneme_videosu()
        except Exception as e:  # noqa: BLE001
            return f"Deneme videosu yapılamadı: {e}"
        for h in self._hesaplar(hepsi=True):
            ad = h["ad"]
            s_ = [f"[{ad}]"]
            if h.get("instagram_token"):
                try:
                    ig = paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{ad}.json", bekle=3)
                    k = ig.hesap()
                    s_.append(f"📸 Instagram (@{k['kullanici']}): ✅ {ig.deneme(video)}")
                except Exception as e:  # noqa: BLE001
                    s_.append(f"📸 Instagram: ❌ {e}"[:220])
            else:
                s_.append("📸 Instagram: — bağlı değil")
            if h.get("facebook_token"):
                try:
                    s_.append(f"📘 Facebook: ✅ sayfa erişimi tamam ({paylas.Facebook(h['facebook_token']).sayfa()['ad']})")
                except Exception as e:  # noqa: BLE001
                    s_.append(f"📘 Facebook: ❌ {e}"[:220])
            if h.get("threads_token"):
                try:
                    k = paylas.Threads(h["threads_token"], self.kok / "threads" / f"{ad}.json").hesap()
                    s_.append(f"🧵 Threads: ✅ @{k['kullanici']}")
                except Exception as e:  # noqa: BLE001
                    s_.append(f"🧵 Threads: ❌ {e}"[:220])
            yt = paylas.YouTube(self._yt_istemci(ad), self.kok / "youtube" / f"{ad}.json")
            if yt.bagli_mi():
                try:
                    s_.append(f"▶️ YouTube: ✅ kanal: {yt.kanal()}")
                except Exception as e:  # noqa: BLE001
                    s_.append(f"▶️ YouTube: ❌ {e}"[:220])
            satir.append("\n".join(s_) + "\n")
        if any("access blocked" in x.lower() for x in satir):
            satir.append("⚠️ 'API access blocked' = Meta geliştirici hesabını kilitlemiş. Bilgisayardan "
                         "https://developers.facebook.com/apps/ adresine gir (Telegram önizlemesi 'Page Not Found' der, "
                         "giriş yapınca açılır) · solda 'Kısıtlı' uygulamaya tıkla · 'Required actions' ve "
                         "'Alert Inbox'taki adımı tamamla · kırmızı yazı kalkınca /meta_tekrar yaz.")
        elif not any("❌" in x for x in satir):
            satir.append("🎉 Hepsi çalışıyor!")
            d = self._durum_oku()
            d.pop("meta_engel", None)
            self._durum_yaz(d)
        return "\n".join(satir)

    async def _paylasim_denemesi(self) -> None:
        try:
            sonuc = await asyncio.to_thread(self._paylasim_denemesi_ic)
        except Exception as e:  # noqa: BLE001
            sonuc = f"Deneme yapılamadı: {e!r}"[:300]
        bekleyen = len(self._durum_oku().get("tekrar") or [])
        if "Hepsi çalışıyor" in sonuc and bekleyen:
            sonuc += f"\n♻️ Daha önce paylaşılamayan {bekleyen} paylaşım şimdi tekrar deneniyor."
        await self.bot.mesaj(sonuc)
        if "Hepsi çalışıyor" in sonuc and bekleyen:
            await self._tekrar_dene()

    def _paylasim_durumu(self) -> str:
        from . import paylas
        satir = ["🤖 OTOMATİK PAYLAŞIM\n"]
        for h in self._hesaplar(hepsi=True):
            ad = h["ad"]
            if ad == "ARENA3" and not (h.get("instagram_token") or h.get("facebook_token") or h.get("threads_token")
                                       or (self.kok / "youtube" / f"{ad}.json").exists()):
                continue      # açılmamış yedek hesap: listede kafa karıştırmasın
            if h.get("instagram_token"):
                try:
                    k = paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{ad}.json").hesap()
                    ig = f"✅ bağlı (@{k['kullanici']})"
                except Exception as e:  # noqa: BLE001
                    ig = f"⚠️ anahtar çalışmıyor: {e}"[:150]
            else:
                ig = "❌ bağlı değil (config.yaml → hesaplar → instagram_token)"
            yt = paylas.YouTube(self._yt_istemci(ad), self.kok / "youtube" / f"{ad}.json")
            ytd = (self._yt_test(yt) if yt.bagli_mi() else
                   "❌ bağlı değil (YOUTUBE_BAGLA.bat)" if self._yt_istemci(ad).exists() else
                   "❌ bağlı değil (önce youtube/client_secret.json)")
            if h.get("facebook_token"):
                try:
                    sy = paylas.Facebook(h["facebook_token"]).sayfa()
                    fb = f"✅ bağlı (sayfa: {sy['ad']})"
                except Exception as e:  # noqa: BLE001
                    fb = f"⚠️ çalışmıyor: {e}"[:160]
            else:
                fb = "❌ bağlı değil (/bagla facebook)"
            th = "✅ bağlı" if h.get("threads_token") else "❌ bağlı değil (/bagla threads)"
            satir.append(f"[{ad}]\n📸 Instagram: {ig}\n▶️ YouTube: {ytd}\n📘 Facebook: {fb}\n🧵 Threads: {th}\n"
                         f"🎵 TikTok: elle (paylaşım kanalına gelir)\n")
        satir.append("Bağlı olanlara paylaşım saatinde kendisi yükler. Kurulum: README → OTOMATİK PAYLAŞIM")
        return "\n".join(satir)

    @staticmethod
    def _yt_test(yt) -> str:
        """Bağlantı gerçekten çalışıyor mu? (anahtar dosyası olabilir ama Google izni düşmüş olabilir)"""
        try:
            yt._erisim()
            return "✅ bağlı (çalışıyor)"
        except Exception as e:  # noqa: BLE001
            return f"❌ bağlantı DÜŞMÜŞ ({str(e)[:80]}) → /bagla youtube ile tekrar bağla"

    def _yt_istemci(self, hesap: str = "") -> Path:
        """Hesaba özel (client_secret_TR.json) varsa o — her Google projesinin günlük ~6 yükleme hakkı ayrı."""
        ozel = self.kok / "youtube" / f"client_secret_{hesap}.json"
        return ozel if hesap and ozel.exists() else self.kok / "youtube" / "client_secret.json"

    def _part_metni(self, hesap: str, hid: str, pm: dict) -> dict:
        """PART serisi: aynı yayıncının bu hesapta son 18 saatte paylaşılmış klipleri varsa bu "Part N" olur.
        Takip ettiren format: "Part 1'i gördüm, Part 2'yi de izleyeyim" + "Part N+1 gelsin mi?" sorusu."""
        yay = planmod.yayinci_adi(hid)
        if not yay or yay in ("merge", "sekme", "sarkac", "duello", "hikaye", "bilgi") or "meme" in yay \
                or yay.startswith(("hikaye", "bilgi")):
            return pm     # hikaye/bilgi videoları kendi PART numarasını taşır (dizinin bölümü), saymaya gerek yok
        try:
            kayit = self.performans._oku()
        except Exception:  # noqa: BLE001
            return pm
        onceki = [r for k, r in kayit.items() if k != hid and r.get("hesap") == hesap
                  and planmod.yayinci_adi(k) == yay and time.time() - r.get("t", 0) < 18 * 3600]
        if not onceki:
            return pm
        n = len(onceki) + 1
        from .aciklama import SORU
        dil = next((x.get("dil", "") for x in self._hesaplar(hepsi=True) if x["ad"] == hesap), "")
        sonraki = f"Part {n + 1} gelsin mi? 👇" if dil == "tr" else f"Part {n + 1}? 👇"
        yeni = dict(pm)
        for anahtar in ("instagram", "tiktok", "youtube_aciklama"):
            metin = str(pm.get(anahtar) or "")
            for soru in SORU["tr"] + SORU["en"]:
                metin = metin.replace(soru, sonraki)
            if sonraki not in metin:
                metin = f"{metin}\n\n{sonraki}" if anahtar != "tiktok" else f"{metin} {sonraki}"
            yeni[anahtar] = f"Part {n} 🎬 {metin}"
        yb = str(pm.get("youtube_baslik") or "")
        yeni["youtube_baslik"] = f"Part {n}: {yb}"[:100]
        log.info("🎬 seri: %s %s için Part %d", hesap, yay, n)
        return yeni

    def _otomatik_paylas(self, hesap: str, mp4: Path, pm: dict, izinli: list | None = None) -> dict:
        """Bağlı platformlara AYNI ANDA yükle (Instagram→Threads zinciri, Facebook, YouTube paralel).
        {platform: link ya da 'HATA: ...'}"""
        from concurrent.futures import ThreadPoolExecutor
        h = next((x for x in self._hesaplar(hepsi=True) if x["ad"] == hesap), {})
        pm = self._part_metni(hesap, Path(mp4).parent.name, pm)
        # Meta "API erişimi engellendi" dediyse bir süre Meta platformlarını hiç deneme (durumu kötüleştirmesin)
        engel = float(self._durum_oku().get("meta_engel", 0))
        if time.time() < engel:
            kalan = int((engel - time.time()) / 3600) + 1
            h = {**h, "instagram_token": "", "facebook_token": "", "threads_token": ""}
            log.info("Meta (Instagram/Facebook/Threads) erişimi engelli, ~%d saat daha denenmeyecek", kalan)
        # günlük sınırı dolan platform bugün atlanır (hesabı spam gibi göstermesin; fazla video TikTok'a kalır)
        dolu = {p_: self._platform_sayi(hesap, p_) >= self._platform_sinir(p_)
                for p_ in ("instagram", "facebook", "threads", "youtube")}
        if izinli is not None:   # sabit saat: bu saatte sadece belirlenen platformlar
            dolu = {p_: dolu[p_] or p_ not in izinli for p_ in dolu}
        if dolu["instagram"]:
            h = {**h, "instagram_token": ""}
        if dolu["facebook"]:
            h = {**h, "facebook_token": ""}
        if dolu["threads"]:
            h = {**h, "threads_token": ""}
        if dolu["youtube"]:
            h = {**h, "youtube": False}
        isler = [self._ig_paylas, self._fb_paylas, self._yt_paylas]
        sonuc: dict = {}
        with ThreadPoolExecutor(max_workers=3) as ex:
            for r in ex.map(lambda f: f(h, hesap, mp4, pm), isler):
                sonuc.update(r)
        # Threads videoyu bir adresten alır. Instagram/Facebook olmasa da dener: önce Threads kurallarına uygun
        # kopyanın geçici adresi (Instagram'ın adresi sık sık 'UNKNOWN' hatası veriyor), sonra Instagram, Facebook
        if h.get("threads_token"):
            sonuc.update(self._th_paylas(h, hesap, mp4, pm, sonuc.get("_ig_adres", ""), sonuc.get("_fb_id", "")))
        # "Hikayen" (Story): paylaşılan video Instagram ve Facebook hikayesine de konur (24 saat görünür)
        if (self.cfg.get("story_paylas", False) or self._gunun_storysi_mi(hesap)) and not self._meta_dinleniyor():
            # her videoyu story yapmak Meta'nın istek sınırını dolduruyordu: varsayılan hesap başına günde 1 story,
            # akşamın ilk videosu (takipçiler en çok o saatte bakıyor; yeni Reels ilk saatte izlenince keşfete itilir)
            sonuc.update(self._story_paylas(h, hesap, mp4, sonuc))
        sonuc.pop("_ig_adres", None)
        if sonuc.get("_fb_id"):
            sonuc["_facebook_id"] = sonuc.pop("_fb_id")
        for p_, v in sonuc.items():
            if p_ in self.GUNLUK_SINIR and str(v).startswith("http"):
                self._platform_sayi(hesap, p_, artir=True)
        for p_ in ("instagram", "facebook", "youtube"):
            if dolu[p_] and p_ not in sonuc and (izinli is None or p_ in izinli):
                sonuc[p_] = f"SINIR: bugünkü {p_} sınırı ({self._platform_sinir(p_)}) doldu, hesap korunuyor"
        for v in sonuc.values():
            self._meta_sinir_bak(v)
        if any("api access blocked" in str(v).lower() for v in sonuc.values()):
            d = self._durum_oku()
            d["meta_engel"] = time.time() + 12 * 3600
            self._durum_yaz(d)
            log.warning("Meta API erişimini engelledi: 12 saat Instagram/Facebook/Threads denenmeyecek")
            for p_ in ("instagram", "facebook", "threads"):
                if str(sonuc.get(p_, "")).startswith("HATA") or p_ not in sonuc:
                    if h.get(f"{p_}_token") or p_ in sonuc:
                        sonuc[p_] = ("HATA: Meta uygulamanın erişimini engelledi (API access blocked). 12 saat "
                                     "denenmeyecek — developers.facebook.com'da Klip uygulamasındaki uyarılara bak")
        return sonuc

    def _th_paylas(self, h: dict, hesap: str, mp4: Path, pm: dict, ig_adres: str = "", fb_id: str = "") -> dict:
        from . import paylas
        if not h.get("threads_token"):
            return {}
        kalan_ = self._threads_dinleniyor()
        if kalan_ > 0:
            return {"threads": f"SINIR: Threads art arda videoları işleyemedi, ~{int(kalan_ // 3600) + 1} saat "
                               "denenmiyor (internet kayıtlara kalsın)"}

        def uyumlu_adres() -> str:
            return paylas.gecici_adres(guvenli_kopya(mp4))
        adresler: list = [uyumlu_adres]
        if ig_adres:
            adresler.append(ig_adres)
        if fb_id and h.get("facebook_token"):
            def fb_adres() -> str:
                return paylas.Facebook(h["facebook_token"]).video_adresi(fb_id)
            adresler.append(fb_adres)
        try:
            th = paylas.Threads(h["threads_token"], self.kok / "threads" / f"{hesap}.json", bekle=3)
            link = th.video(adresler, pm.get("instagram", ""))
            log.info("🧵 Threads'e paylaşıldı (%s): %s", hesap, link)
            self._threads_sonuc(True)
            return {"threads": link or "paylaşıldı", "_threads_id": th.son_id}
        except Exception as e:  # noqa: BLE001
            log.warning("Threads paylaşımı olmadı (%s): %r", hesap, e)
            self._threads_sonuc(False, str(e))
            return {"threads": f"HATA: {e}"[:200]}

    def _gunun_storysi_mi(self, hesap: str) -> bool:
        """Hesap başına günde en çok 'story_gunluk' (varsayılan 1) video story'ye de konur, saat 'story_saati'
        (varsayılan 16:00) ve sonrasındaki ilk videoda. Sayaç durum dosyasında: program yeniden başlasa da 1 kalır."""
        n = int(self.cfg.get("story_gunluk", 1))
        simdi = zaman.now()
        if n <= 0 or simdi.strftime("%H:%M") < str(self.cfg.get("story_saati", "16:00")):
            return False
        d = self._durum_oku()
        gun = simdi.date().isoformat()
        say = d.get("story_sayac") or {}
        if say.get("gun") != gun:
            say = {"gun": gun}
        if int(say.get(hesap, 0)) >= n:
            return False
        say[hesap] = int(say.get(hesap, 0)) + 1
        d["story_sayac"] = say
        self._durum_yaz(d)
        return True

    def _story_paylas(self, h: dict, hesap: str, mp4: Path, sonuc: dict) -> dict:
        """Reels'i başarıyla paylaşılan platformlarda videoyu 'Hikayen'e de koy. Olmazsa sadece not düşer."""
        from . import paylas
        from .kurgu import story_kopya
        yapilacak = [p_ for p_ in ("instagram", "facebook")
                     if h.get(f"{p_}_token") and str(sonuc.get(p_, "")).startswith("http")]
        if not yapilacak:
            return {}
        try:
            video = story_kopya(mp4)
        except Exception as e:  # noqa: BLE001
            log.warning("hikaye (story) kopyası yapılamadı: %r", e)
            return {"story": f"HATA: video hazırlanamadı ({e!r})"[:200]}
        olan, hata = [], []
        for p_ in yapilacak:
            try:
                if p_ == "instagram":
                    paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{hesap}.json", bekle=3).story(video)
                else:
                    paylas.Facebook(h["facebook_token"]).story(video)
                olan.append(p_)
                log.info("📲 %s hikayesine (story) kondu (%s)", p_, hesap)
            except Exception as e:  # noqa: BLE001
                hata.append(f"{p_}: {e}"[:140])
                log.warning("%s hikayesi (story) olmadı (%s): %r", p_, hesap, e)
        if hata and not olan:
            return {"story": "HATA: " + " · ".join(hata)}
        return {"story": " + ".join({"instagram": "Instagram", "facebook": "Facebook"}[x] for x in olan)
                + (" (olmayan: " + " · ".join(hata) + ")" if hata else "")}

    @staticmethod
    def _cizim_ilerleme() -> str:
        try:
            from . import hikaye3d
            return hikaye3d.ilerleme_metni()
        except Exception:  # noqa: BLE001
            return ""

    def _ig_paylas(self, h: dict, hesap: str, mp4: Path, pm: dict) -> dict:
        from . import paylas
        if not h.get("instagram_token"):
            return {}
        ig = paylas.Instagram(h["instagram_token"], self.kok / "instagram" / f"{hesap}.json", bekle=3)
        son_hata: Exception | None = None
        for deneme, video in enumerate((mp4, None)):
            try:
                # aynı video bu hesapta zaten var mı? (Instagram hata deyip yine de yayınlayabiliyor: çift olmasın)
                onceki = ig.ayni_var(pm.get("instagram", ""))
                if onceki:
                    log.info("📸 Instagram (%s): bu video zaten paylaşılmış, tekrar atılmadı: %s", hesap, onceki)
                    return {"instagram": onceki, "_instagram_id": ig.son_medya_id, "_ig_adres": ""}
                if video is None:   # ilk deneme reddedildiyse: Instagram'ın kurallarına tam uygun kopya ile tekrar
                    video = guvenli_kopya(mp4)
                    log.info("Instagram videoyu reddetti, uyumlu kopya ile tekrar deneniyor (%s)", hesap)
                try:
                    kapak_ms = json.loads((Path(mp4).parent / "kapak.json").read_text(encoding="utf-8"))["ms"]
                except (OSError, ValueError, KeyError):
                    kapak_ms = None
                link = ig.reels(video, pm.get("instagram", ""), kapak_ms) or "paylaşıldı"
                log.info("📸 Instagram'a paylaşıldı (%s): %s", hesap, link)
                self._ig_gunluk_isle(hesap, True)
                return {"instagram": link, "_instagram_id": ig.son_medya_id, "_ig_adres": ig.son_video_adresi}
            except Exception as e:  # noqa: BLE001
                son_hata = e
                if "token" in str(e).lower() or "permission" in str(e).lower():
                    break   # anahtar sorunu: tekrar denemenin anlamı yok
        log.warning("Instagram paylaşımı olmadı (%s): %r", hesap, son_hata)
        if "2207085" in str(son_hata):
            kota = ig.kota() if ig is not None else ""
            self._ig_gunluk_isle(hesap, False, kota)
            log.info("Instagram 2207085 (%s): 24 saatlik kota %s", hesap, kota or "okunamadı")
            # Instagram yüklenen videoyu işlemedi. Aynı hesap bazen geçip bazen kalıyor, Facebook'a aynı video gidiyor:
            # sayfa bağlantısı değil, Instagram tarafı. Hesabın kısıtlanıp kısıtlanmadığına bakmak en faydalısı.
            return {"instagram": ("HATA: 2207085: Instagram bu videoyu işlemedi (Facebook/YouTube'a gitti). Sık oluyorsa "
                                  "telefonda Instagram > Ayarlar > Hesap durumu'na bak: kısıtlama ya da 'önerilmiyor' "
                                  "uyarısı var mı.")}
        return {"instagram": f"HATA: {son_hata}"[:200]}

    def _ig_gunluk_isle(self, hesap: str, basarili: bool, kota: str = "") -> None:
        """Instagram'da bugün kaç video gitti / kaçı 'işlemedi' (2207085) hatası aldı, saatleriyle ve kotayla.
        /kontrol bunu gösterir: hata hep belli bir sayıdan sonra mı geliyor (günlük sınır) yoksa rastgele mi."""
        try:
            d = self._durum_oku()
            gun = zaman.now().date().isoformat()
            ig = d.setdefault("ig_gunluk", {})
            for g_ in [g_ for g_ in ig if g_ < (zaman.now().date() - timedelta(days=7)).isoformat()]:
                del ig[g_]
            r = ig.setdefault(gun, {}).setdefault(hesap, {"ok": [], "hata": [], "kota": ""})
            r["ok" if basarili else "hata"].append(zaman.now().strftime("%H:%M"))
            if kota:
                r["kota"] = kota
            self._durum_yaz(d)
        except Exception:  # noqa: BLE001
            log.debug("ig günlük kaydı yazılamadı", exc_info=True)

    def _fb_paylas(self, h: dict, hesap: str, mp4: Path, pm: dict) -> dict:
        from . import paylas
        if not h.get("facebook_token"):
            return {}
        try:
            from .kurgu import facebook_kopya
            fb = paylas.Facebook(h["facebook_token"])
            link = fb.reels(facebook_kopya(mp4), pm.get("instagram", ""))
            log.info("📘 Facebook'a paylaşıldı (%s): %s", hesap, link)
            kapak = Path(mp4).parent / "kapak.jpg"
            if kapak.exists() and fb.son_video_id and self.cfg.get("fb_kapak", True):
                import threading   # kapak: Facebook videoyu işledikten sonra kabul eder, arka planda dener
                threading.Thread(target=fb.kapak_koy, args=(str(fb.son_video_id), kapak), daemon=True).start()
            return {"facebook": link, "_fb_id": fb.son_video_id}
        except Exception as e:  # noqa: BLE001
            log.warning("Facebook paylaşımı olmadı (%s): %r", hesap, e)
            return {"facebook": f"HATA: {e}"[:200]}

    def _yt_paylas(self, h: dict, hesap: str, mp4: Path, pm: dict) -> dict:
        from . import paylas
        yt = paylas.YouTube(self._yt_istemci(hesap), self.kok / "youtube" / f"{hesap}.json")
        if not (h.get("youtube", True) and yt.bagli_mi()):
            return {}
        d = self._durum_oku()
        sayac = d.get("yt_sayac") or {}
        anahtar = f"{tarih.today().isoformat()}_{hesap}"
        if sayac.get(anahtar, 0) >= int(self.cfg.get("youtube_gunluk", 6)):
            return {"youtube": "HATA: bugünkü YouTube yükleme hakkı doldu (Google sınırı), elle yükle"}
        try:
            etiket = [t for t in pm.get("youtube_aciklama", "").split() if t.startswith("#")]
            link = yt.yukle(mp4, pm.get("youtube_baslik", ""), pm.get("youtube_aciklama", ""), etiket)
            kapak = Path(mp4).parent / "kapak.jpg"
            if kapak.exists():   # Shorts kapağı: YouTube videoyu işledikten sonra kabul eder, arka planda dener
                import threading
                threading.Thread(target=yt.kapak_koy, args=(link.rsplit("/", 1)[-1], kapak), daemon=True).start()
            d = self._durum_oku()
            sayac = {k: v for k, v in (d.get("yt_sayac") or {}).items() if k.startswith(tarih.today().isoformat())}
            sayac[anahtar] = sayac.get(anahtar, 0) + 1
            d["yt_sayac"] = sayac
            self._durum_yaz(d)
            log.info("▶️ YouTube'a yüklendi (%s): %s", hesap, link)
            return {"youtube": link}
        except Exception as e:  # noqa: BLE001
            log.warning("YouTube yüklemesi olmadı (%s): %r", hesap, e)
            m = str(e).lower()
            kota = any(x in m for x in ("quota", "uploadlimitexceeded", "limit", "ratelimit", "exceeded"))
            baglanti = False
            if not kota and any(x in m for x in ("invalid_grant", "unauthorized", "401", "token has been expired",
                                                 "revoked", "invalid_client")):
                # emin ol: anahtar gerçekten çalışmıyor mu? (çalışıyorsa sorun bağlantı değil)
                try:
                    yt._erisim()
                except Exception as e2:  # noqa: BLE001
                    baglanti = True
                    m = str(e2).lower()
            d = self._durum_oku()
            bugun_n = int((d.get("yt_sayac") or {}).get(anahtar, 0))
            if kota:
                # Google'ın günlük yükleme sınırı: bağlantı sağlam, yarın kendiliğinden devam eder
                d.setdefault("yt_sayac", {})[anahtar] = 99   # bugün tekrar deneme
                d.setdefault("yt_kota_uyari", {})[hesap] = f"bugün {bugun_n} video yüklendi; Google: {str(e)[:120]}"
                self._durum_yaz(d)
            elif baglanti:
                d.setdefault("yt_uyari", {})[hesap] = f"{str(e)[:160]} (bugün {bugun_n} video yüklenmişti)"
                self._durum_yaz(d)
                if "invalid_grant" in m or "revoked" in m or "expired" in m:
                    # en sık sebep: Google Cloud'daki uygulama "Test" durumunda -> bağlantı 7 günde biter
                    return {"youtube": f"HATA: YouTube bağlantısı bitmiş. Google Cloud → OAuth izin ekranı → "
                                       f"'Uygulamayı yayınla', sonra /bagla youtube {hesap}"}
            return {"youtube": f"HATA: {e}"[:200]}

    async def _baglanti_uyar(self, hesap: str, platformlar: list[str], ozel: str = "", anahtar: str = "") -> None:
        """Bağlı olmadığı için atlanan platformları günde bir kez Telegram'a söyle (sessizce atlamasın)."""
        d = self._durum_oku()
        k = f"{zaman.now().date().isoformat()}|{anahtar or hesap}|{','.join(sorted(platformlar))}|{bool(ozel)}"
        bugun = zaman.now().date().isoformat()
        uy = {x: 1 for x in (d.get("baglanti_uyari") or {}) if str(x).startswith(bugun)}   # sadece bugünküler
        if k in uy:
            return
        uy[k] = 1
        d["baglanti_uyari"] = uy
        self._durum_yaz(d)
        nasil = {"facebook": "/bagla facebook", "threads": "/bagla threads", "youtube": f"/bagla youtube {hesap}",
                 "instagram": f"/bagla instagram {hesap}"}
        if ozel:
            konsol.yaz(f"⚠️ {hesap}: {ozel.split('.')[0]}")
            try:
                await self.bot.mesaj(f"⚠️ {hesap}: {ozel}")
            except Exception:  # noqa: BLE001
                pass
            return
        satir = "\n".join(f"• {p_.title()}: {nasil.get(p_, '/bagla')}" for p_ in platformlar)
        konsol.yaz(f"⚠️ {hesap}: {', '.join(p_.title() for p_ in platformlar)} bağlı değil, bu platformlara paylaşılamıyor")
        try:
            await self.bot.mesaj(f"⚠️ {hesap} videoları şu platformlara GİTMİYOR çünkü bağlı değil:\n{satir}\n"
                                 f"Bağlamak için yukarıdaki komutu yaz (adımları bot anlatır). Durumu görmek için: /dene")
        except Exception:  # noqa: BLE001
            pass

    async def _paylasim_hatirlat(self, hesap: str, it: dict) -> bool:
        k = self.klasor / "hazir" / hesap / it["hid"]
        mp4 = next(iter(k.glob("*.mp4")), None) if k.exists() else None
        if not mp4:
            self.plan.isaretle(it["hid"], "kayip")
            return False
        try:
            pm = json.loads((k / "aciklama.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pm = {}
        izinli = it.get("platformlar") if isinstance(it.get("platformlar"), list) else None
        oto = await asyncio.to_thread(self._otomatik_paylas, hesap, mp4, pm, izinli)
        kimlik = self._kimlikler(oto)
        if any(kimlik.values()):
            try:
                deney = json.loads((mp4.parent / "bilgi.json").read_text(encoding="utf-8")).get("deney")
            except (OSError, ValueError):
                deney = None
            self.performans.kaydet(it["hid"], hesap, planmod.yayinci_adi(it["hid"]), kimlik, deney,
                                   konu=self._video_konu(pm, mp4.parent))
        for plat, v in oto.items():
            self.plan.platform_isaretle(it["hid"], plat, v)
            if str(v).startswith("HATA") and plat in ("instagram", "facebook", "youtube", "threads"):
                self._tekrar_ekle(it["hid"], hesap, plat)
        gun_ = self.plan.gun_plani(zaman.now().date()).get(hesap) or []
        yapilan_ = sum(1 for x in gun_ if x.get("durum") in ("gonderildi", "paylasildi"))
        _pad = {"instagram": "Instagram", "facebook": "Facebook", "threads": "Threads", "youtube": "YouTube"}
        ozet_ = " · ".join(f"{_pad[p_]} {'✗' if str(v_).startswith(('HATA', 'SINIR')) else '✓'}"
                           for p_, v_ in oto.items() if p_ in ("instagram", "facebook", "threads", "youtube"))
        bagsiz = [p_ for p_ in (izinli or ["instagram", "facebook", "threads", "youtube"])
                  if p_ in _pad and p_ not in oto
                  and not (p_ != "youtube" and time.time() < float(self._durum_oku().get("meta_engel", 0)))]
        engel_ = float(self._durum_oku().get("meta_engel", 0)) - time.time()
        if engel_ > 0:
            ozet_ = " · ".join(x for x in (ozet_, f"Instagram/Facebook/Threads — Meta geçici engel "
                                                  f"(~{int(engel_ / 3600) + 1} saat sonra tekrar denenecek)") if x)
            # Meta engeli tek uygulama için: bütün hesapları birden etkiler, o yüzden TEK mesaj (her hesaba ayrı değil)
            await self._baglanti_uyar(
                "TÜM HESAPLAR", [], f"Meta (Instagram) 'API erişimi engellendi' dedi. Bu Meta uygulamasının engeli, "
                f"bütün hesapları birlikte etkiliyor. ~{int(engel_ / 3600) + 1} saat Instagram/Facebook/Threads "
                "denenmiyor, sonra kendiliğinden devam eder. Bu sürede videolar YouTube'a gidiyor. Düzeltmek için: "
                "bilgisayardan developers.facebook.com/apps → uygulamanı aç → çıkan uyarıyı/doğrulamayı tamamla, "
                "sonra /meta_tekrar yaz.",
                anahtar=f"meta_engel_{int(float(self._durum_oku().get('meta_engel', 0)))}")
        if bagsiz:
            ozet_ = " · ".join(x for x in (ozet_, " · ".join(f"{_pad[p_]} — bağlı değil" for p_ in bagsiz)) if x)
            await self._baglanti_uyar(hesap, bagsiz)
        konsol.yaz(f"📤 {hesap}: {yapilan_}/{len(gun_)} paylaşıldı — {ozet_ or 'platform bağlı değil'}")
        for p_, v_ in oto.items():
            if str(v_).startswith("HATA"):
                konsol.yaz(f"   ⚠️ {hesap} {p_} hatası: {str(v_)[6:120]} (20 dk sonra tekrar denenecek)")
        durum_satir = []
        for ad_, ikon in (("instagram", "📸 Instagram"), ("facebook", "📘 Facebook"), ("threads", "🧵 Threads"),
                          ("youtube", "▶️ YouTube"), ("story", "📲 Hikayen (story)")):
            if ad_ in oto:
                v_ = str(oto[ad_])
                durum_satir.append(f"{ikon}: " + ("⚠️ " + v_[6:] if v_.startswith("HATA") else
                                                  "⏸ " + v_[7:] if v_.startswith("SINIR") else "✅ paylaşıldı " + v_))
        # paylaşım kanalına SADECE: TikTok'a atmaya değer günün en iyileri + elle yüklenmesi gereken (hata) videolar
        tiktok_mu = self._tiktok_secimi_mi(hesap, it["hid"])
        elle = [p for p in ("instagram", "tiktok", "youtube") if (p == "tiktok" and tiktok_mu) or (
                p != "tiktok" and (izinli is None or p in izinli)
                and (str(oto.get(p, "")).startswith("HATA") or (tiktok_mu and not oto.get(p))))]
        if not elle:
            log.info("📤 %s %s paylaşıldı (paylaşım kanalına gönderilmedi: TikTok'luk değil, hata yok)", hesap, it["hid"])
            return True
        # 2. bota SADECE TikTok'a atılacaklar gider; hata / elle yükleme uyarıları ana bota
        bot = self._paylas_botu() if tiktok_mu else self.bot
        try:
            tt_ust = "🔥 TİKTOK'A AT — günün en iyilerinden\n" if tiktok_mu else ""
            await bot.video_gonder(mp4, tt_ust + f"📤 {hesap} — {it['saat']}  ({planmod.yayinci_adi(it['hid'])})\n"
                                             + ("\n".join(durum_satir) + "\n" if durum_satir else "")
                                             + "Elle yükle: " + ", ".join(
                                                 {"instagram": "Instagram", "tiktok": "TikTok",
                                                  "youtube": "YouTube"}[p] for p in elle), it["hid"],
                                        butonlar=[[{"text": "🎵 TikTok'a paylaştım", "callback_data": f"tt:{it['hid']}"[:64]}],
                                                  [{"text": "✅ Hepsi tamam", "callback_data": f"pd:{it['hid']}"[:64]},
                                                   {"text": "⏭ Atla", "callback_data": f"pa:{it['hid']}"[:64]}]])
            parca = [f"<b>⏰ {escape(hesap)} — {it['saat']}</b>  (metne dokun → kopyalanır)"]
            for baslik, anahtar, plat in (("📸 Instagram", "instagram", "instagram"), ("🎵 TikTok", "tiktok", "tiktok"),
                                          ("▶️ YouTube başlık", "youtube_baslik", "youtube"),
                                          ("▶️ YouTube açıklama", "youtube_aciklama", "youtube")):
                if pm.get(anahtar) and plat in elle:
                    parca.append(f"{baslik}:\n<code>{escape(pm[anahtar])}</code>")
            await bot.html("\n\n".join(parca))
            kapak = k / "kapak.jpg"
            if kapak.exists() and "tiktok" in elle:
                try:
                    await bot.foto_gonder(kapak, "🖼 Kapak — TikTok'a yüklerken: Kapak → Fotoğraf yükle / bu kareyi seç")
                except Exception as e:  # noqa: BLE001
                    log.debug("kapak gönderilemedi: %r", e)
            return True
        except Exception as e:  # noqa: BLE001
            log.warning("paylaşım hatırlatması gönderilemedi: %r", e)
            return False

    def _tiktok_adaylari(self, hesap: str, saat: float = 24) -> list[tuple[float, str, Path]]:
        """Son 24 saatte bu hesap için yapılmış klipler (her aşamadan), en iyi önce: (puan, hid, klasör)."""
        out = []
        yerler = list(self._bekleyen(hesap)) + list((self.klasor / "hazir" / hesap).glob("*"))
        yerler += list((self.klasor / "paylasildi" / hesap).glob("*"))
        for k in yerler:
            try:
                b = json.loads((k / "bilgi.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not b.get("surum") or time.time() - k.stat().st_mtime > saat * 3600 or not list(k.glob("*.mp4")):
                continue
            tur_ = str(b.get("tur") or b.get("yayinci") or "")
            if tur_ in URETIM_TURLERI and not self._uretim_acik(tur_):
                continue
            p = float(b.get("puan", 0)) + (0.5 if (self.ogrenci.kayitlar.get(k.name) or {}).get("bayildi") else 0)
            out.append((p, k.name, k))
        return sorted(out, key=lambda x: -x[0])

    def _tiktok_secimi_mi(self, hesap: str, hid: str) -> bool:
        """Bu video TikTok'a atılacak "günün en iyileri"nden mi? (günde ~tiktok_gunluk tane, varsayılan 4)"""
        if self.cfg.get("tiktok_gunun_enisi", True):    # artık günde 1: o günün EN ÇOK İZLENEN videosu (akşam gelir)
            return False
        n = int(self.cfg.get("tiktok_gunluk", 4))
        ad = self._tiktok_adaylari(hesap)
        esik = ad[n - 1][0] if len(ad) >= n else 0.0
        puan = next((p for p, h, _ in ad if h == hid), 0.0)
        return puan >= max(float(self.cfg.get("tiktok_en_dusuk", 7.8)), esik)

    def _gunun_enisi(self, hesap: str, saat: float = 24) -> tuple[str, int] | None:
        """Son 24 saatte bu hesapta paylaşılan videolardan EN ÇOK İZLENEN (bütün platformların toplamı)."""
        d = self.performans._oku()
        P = self.performans
        # en çok izlenen VE beğenilen: izlenme + beğeni x10 + yorum x20 (beğeni/yorum izlenmeden çok daha değerli)
        bugun0 = zaman.combine(zaman.now().date(), zaman.min.time()).timestamp()

        def sec(icinde):
            out = [(P._toplam(r, "izlenme") + 10 * P._toplam(r, "begeni") + 20 * P._toplam(r, "yorum"),
                    P._toplam(r, "izlenme"), hid) for hid, r in d.items()
                   if r.get("hesap") == hesap and icinde(float(r.get("t", 0)))]
            return [x for x in out if self._klip_yeri(x[2])]
        # ÖNCEKİ GÜNÜN paylaşımları (bir gün boyunca izlenme toplamış olurlar); yoksa son `saat` saat
        lst = sec(lambda t: bugun0 - 86400 <= t < bugun0) or sec(lambda t: time.time() - t <= saat * 3600)
        if not lst:
            return None
        _p, izl, hid = max(lst)
        return hid, izl

    def _hesap_adi(self, ad: str) -> str:
        isim = {**self.ARENA_ISIM, "TR": "GTA TR", "EN": "GTA EN", "HIKAYE_TR": "Hikaye TR", "HIKAYE_EN": "Hikaye EN"}
        return f"{ad} ({isim[ad]})" if ad in isim else ad

    def _haftalik_rapor(self) -> str:
        """Pazar 15:00: son 7 gün — her hesap video / izlenme / beğeni / yorum, geçen haftaya göre büyüme,
        en iyi video, en iyi ve en çok büyüyen hesap, en çok izlenen oyun."""
        P = self.performans
        d = P._oku()
        simdi = time.time()

        def hafta(hesap: str, kac: int) -> list:
            return [(hid, r) for hid, r in d.items() if r.get("hesap") == hesap
                    and kac * 7 * 86400 <= simdi - float(r.get("t", 0)) < (kac + 1) * 7 * 86400]
        satir = [f"📅 HAFTALIK RAPOR ({zaman.fromtimestamp(simdi - 6 * 86400).strftime('%d.%m')} – "
                 f"{zaman.now().strftime('%d.%m')})"]
        ozet = []
        for h in self._hesaplar(arena=True):
            bu, once = hafta(h["ad"], 0), hafta(h["ad"], 1)
            iz = sum(P._toplam(r, "izlenme") for _, r in bu)
            iz0 = sum(P._toplam(r, "izlenme") for _, r in once)
            bg = sum(P._toplam(r, "begeni") for _, r in bu)
            yr = sum(P._toplam(r, "yorum") for _, r in bu)
            buyume = (iz - iz0) / iz0 * 100 if iz0 else None
            en = max(bu, key=lambda x: P._toplam(x[1], "izlenme"), default=None)
            ozet.append((h["ad"], iz, buyume))
            satir += ["", f"🔹 {self._hesap_adi(h['ad'])} — {len(bu)} video",
                      f"   👁 {iz:,} · ❤️ {bg:,} · 💬 {yr:,}".replace(",", ".")
                      + (f" · geçen haftaya göre {'📈 +' if buyume >= 0 else '📉 '}{buyume:.0f}%" if buyume is not None
                         else "")]
            if en and P._toplam(en[1], "izlenme"):
                satir.append(f"   🏆 en iyisi: {planmod.yayinci_adi(en[0])} ({P._toplam(en[1], 'izlenme'):,} izlenme)"
                             .replace(",", "."))
        if ozet:
            en_iyi = max(ozet, key=lambda x: x[1])
            buyuyen = max((x for x in ozet if x[2] is not None), key=lambda x: x[2], default=None)
            satir += ["", f"👑 En çok izlenen hesap: {self._hesap_adi(en_iyi[0])} ({en_iyi[1]:,})".replace(",", ".")]
            if buyuyen and buyuyen[2] > 0:
                satir.append(f"🚀 En çok büyüyen: {self._hesap_adi(buyuyen[0])} (+{buyuyen[2]:.0f}%)")
        pay = self._oyun_pay_metni()
        if pay:
            satir += ["", pay]
        return "\n".join(satir)

    def _gunluk_istatistik(self) -> str:
        """Son 24 saatte paylaşılan videolar: her hesapta kaç video, izlenme, beğeni, yorum ve en iyisi."""
        P = self.performans
        d = P._oku()
        satir = [f"📊 GÜNÜN İSTATİSTİĞİ ({zaman.now().strftime('%d.%m %H:%M')}, son 24 saat)"]
        g_iz = g_bg = g_yr = g_n = 0
        for h in self._hesaplar(arena=True):
            kay = [(hid, r) for hid, r in d.items() if r.get("hesap") == h["ad"]
                   and time.time() - float(r.get("t", 0)) <= 24 * 3600]
            iz = sum(P._toplam(r, "izlenme") for _, r in kay)
            bg = sum(P._toplam(r, "begeni") for _, r in kay)
            yr = sum(P._toplam(r, "yorum") for _, r in kay)
            g_iz, g_bg, g_yr, g_n = g_iz + iz, g_bg + bg, g_yr + yr, g_n + len(kay)
            satir += ["", f"🔹 {self._hesap_adi(h['ad'])} — {len(kay)} video",
                      f"   👁 {iz:,} · ❤️ {bg:,} · 💬 {yr:,}".replace(",", ".")]
        pay = self._oyun_pay_metni()
        if pay:
            satir += ["", pay]
        satir += ["", f"TOPLAM: {g_n} video · 👁 {g_iz:,} · ❤️ {g_bg:,} · 💬 {g_yr:,}".replace(",", "."),
                  "ℹ️ TikTok'u bot göremiyor; onu TikTok uygulamasından bak."]
        return "\n".join(satir)

    async def gunun_tiktok_videosu(self) -> int:
        """Günde 1 kez (tiktok_saati, varsayılan 15:00): 2. bota önce günün istatistiği, sonra her hesabın son 24
        saatte paylaşılan videolarından en çok izlenen + beğenileni gelir — sadece onları TikTok'a atarsın."""
        try:
            await asyncio.to_thread(self.performans.guncelle, self._istatistik_cek)
        except Exception as e:  # noqa: BLE001
            log.warning("istatistik güncellenemedi: %r", e)
        bot = self._paylas_botu()
        try:
            await bot.mesaj(self._gunluk_istatistik())
            await bot.mesaj(self._hesap_izlenme(kaydet=True))
            if zaman.now().weekday() == 6:   # pazar: haftalık rapor
                await bot.mesaj(self._haftalik_rapor())
        except Exception as e:  # noqa: BLE001
            log.warning("günün istatistiği gönderilemedi: %r", e)
        n = 0
        for h in self._hesaplar(arena=True):
            sec = self._gunun_enisi(h["ad"])
            if not sec:
                continue
            hid, izl = sec
            yer = self._klip_yeri(hid)
            k = yer[1]
            mp4 = next(iter(k.glob(f"{k.name}.mp4")), None) or next(iter(k.glob("*.mp4")), None)
            if not mp4:
                continue
            try:
                pm = json.loads((k / "aciklama.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pm = {}
            try:
                await bot.video_gonder(mp4, f"🏆 GÜNÜN EN İYİSİ — {self._hesap_adi(h['ad'])} ({izl:,} izlenme)\n"
                                            "🎵 Bunu TikTok'a at (bu hesaptan bugün sadece bu).".replace(",", "."), hid,
                                       butonlar=[[{"text": "🎵 TikTok'a paylaştım", "callback_data": f"tt:{hid}"[:64]}]])
                if pm.get("tiktok"):
                    await bot.html(f"🎵 TikTok açıklaması (dokun → kopyalanır):\n<code>{escape(pm['tiktok'])}</code>")
                n += 1
                konsol.yaz(f"🏆 {h['ad']}: günün en çok izleneni TikTok için sana gönderildi ({izl} izlenme)")
            except Exception as e:  # noqa: BLE001
                log.warning("günün videosu gönderilemedi: %r", e)
        return n

    async def _tiktok_listesi(self) -> str:
        """/tiktok: her hesap için son 24 saatin en iyi videoları, açıklamasıyla birlikte paylaşım kanalına gelir."""
        n = int(self.cfg.get("tiktok_gunluk", 4))
        bot = self._paylas_botu()
        gonderilen = 0
        for h in self._hesaplar():
            for i, (p, hid, k) in enumerate(self._tiktok_adaylari(h["ad"])[:n], 1):
                mp4 = next(iter(k.glob(f"{k.name}.mp4")), None) or next(iter(k.glob("*.mp4")), None)
                try:
                    pm = json.loads((k / "aciklama.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pm = {}
                try:
                    await bot.video_gonder(mp4, f"🔥 TikTok #{i} — {h['ad']} ({planmod.yayinci_adi(hid)}) · puan {p:.1f}",
                                           hid, butonlar=[[{"text": "🎵 TikTok'a paylaştım",
                                                            "callback_data": f"tt:{hid}"[:64]}]])
                    if pm.get("tiktok"):
                        await bot.html(f"🎵 TikTok açıklaması (dokun → kopyalanır):\n<code>{escape(pm['tiktok'])}</code>")
                    gonderilen += 1
                except Exception as e:  # noqa: BLE001
                    log.warning("tiktok listesi gönderilemedi: %r", e)
        if not gonderilen:
            return "🎵 Son 24 saatte TikTok'a önerilecek video yok."
        saat = "TR: 19:00-22:00 · EN: 01:00-04:00 (Türkiye saati)"
        return (f"🎵 Her hesap için günün en iyi {n} videosu paylaşım kanalına gönderildi ({gonderilen} video).\n"
                f"En iyi TikTok saatleri: {saat}. Günde 3-4 tane yeter; hepsini aynı anda değil, 1-2 saat arayla at.")

    async def _hemen_paylas(self, kid: str) -> str:
        """📤 Hemen paylaş: sırayı beklemeden şimdi Instagram/YouTube'a yükle, TikTok için paylaşım kanalına gönder."""
        hesap = planmod.hid_hesap(kid)
        self._hazira_al(kid)   # klip hâlâ "bekleyen"deyse (anında paylaşım) paylaşılacaklar klasörüne al
        simdi = zaman.now()
        it = {"hid": kid, "saat": simdi.strftime("%H:%M"), "durum": "gonderildi"}
        self.plan.ekle(simdi.date(), hesap, kid, it["saat"], "gonderildi")
        ok = await self._paylasim_hatirlat(hesap, it)
        return "📤 Paylaşılıyor — sonucu paylaşım kanalında göreceksin" if ok else "⚠️ Paylaşılamadı, tekrar dene"

    def _stok_metni(self, yarin: bool = False) -> str:
        hedef_n = self._hedef_stok()
        adet = self._gunluk()
        satir = ["📦 Stok durumu" + (" (yarın için)" if yarin else "")]
        for h in self._hesaplar():
            n = len(self.plan.stok(h["ad"]))
            ikon = "✅" if n >= hedef_n else "⚠️" if n >= adet else "❌"
            satir.append(f"{ikon} {h['ad']}: {n} video hazır (hedef {hedef_n}, günde {adet} paylaşım)")
        if self.cfg.get("havuz", True):
            yedek = int(self._durum_oku().get("havuz_yedek") or self.cfg.get("havuz_yedek", 12))
            sil = self._durum_oku().get("havuz_silinen") or {}
            satir.append(f"\n🧺 Havuz: her hesapta bugün kalan paylaşım + {yedek} yedek en güzel video tutulur, "
                         "daha kötüleri silinir. Şimdiye kadar silinen: "
                         + (", ".join(f"{k} {v}" for k, v in sil.items()) or "yok") + "  (/havuz 12)")
        if any(len(self.plan.stok(h["ad"])) < adet for h in self._hesaplar()):
            satir.append("\nStok az: gelen kliplere ✅ bas, ya da /yayinlar'dan daha çok yayıncı seç.")
        return "\n".join(satir)

    def _plan_metni(self) -> str:
        g = self.plan.gun_plani(tarih.today())
        if not g:
            return "Bugün için plan yok (stok boş olabilir). /stok"
        ikon = {"bekliyor": "🕒", "gonderildi": "📨", "paylasildi": "✅", "atlandi": "⏭", "kayip": "❓"}
        satir = ["📅 Bugünün paylaşım planı"]
        for hesap, lst in g.items():
            satir.append(f"\n{hesap}:")
            for it in lst:
                satir.append(f"{ikon.get(it['durum'], '•')} {it['saat']} — {planmod.yayinci_adi(it['hid'])}")
        satir.append("\n🕒 bekliyor · 📨 sana gönderildi · ✅ paylaştın")
        return "\n".join(satir)

    async def _hazirlik(self) -> None:
        """Arka planda: yüz modeli + altyazı modeli hazırla (ilk klip beklemesin). İnternet yoksa tekrar dener."""
        await asyncio.to_thread(yuz.model_indir)
        if not self.yaziya:
            return

        async def gec_kaldi_mi():
            await asyncio.sleep(600)
            if not self.yaziya.hazir:
                try:
                    await self._bildir("⏳ Altyazı aracı 10 dakikadır hazırlanıyor (model iniyor olabilir). "
                                         "Bu sırada klipler altyazısız gelir.\nDurum: " + self.yaziya.durum)
                except Exception:  # noqa: BLE001
                    pass
        bekci = asyncio.create_task(gec_kaldi_mi())
        uyardi = False
        while not await asyncio.to_thread(self.yaziya.onyukle):
            if not uyardi:
                uyardi = True
                ek = ("\nAltyazı paketi kurulu değil: programı kapatıp GUNCELLE.bat'a çift tıkla."
                      if "faster_whisper" in self.yaziya.durum else "")
                try:
                    await self._bildir("⚠️ Konuşma altyazısı hazırlanamadı, videolar altyazısız gelecek.\n"
                                         f"Neden: {self.yaziya.durum}" + ek)
                except Exception:  # noqa: BLE001
                    pass
            await asyncio.sleep(300)
        bekci.cancel()
        try:
            await self._bildir(f"✅ Altyazı aracı hazır ({self.yaziya.durum}). Klipler artık altyazılı gelecek.")
        except Exception:  # noqa: BLE001
            pass

    # ---------- çalıştır ----------
    async def calistir(self) -> None:
        if not self.bot.token:
            raise SystemExit("config.yaml içinde telegram.bot_token boş! README'deki adımlara bak.")
        (self.klasor / "_is").mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(yetim_kayitlari_kapat, self._tampon_kok())
        n_isci = max(1, int(self.cfg.get("ayni_anda_kurgu", 2)))
        gorevler = [asyncio.create_task(self.bot.dinle()), asyncio.create_task(self.yonetici())]
        if self.bot2:
            gorevler.append(asyncio.create_task(self.bot2.dinle()))
        gorevler += [asyncio.create_task(self.isci()) for _ in range(n_isci)]
        gorevler.append(asyncio.create_task(self.gonderici()))
        gorevler.append(asyncio.create_task(self._hazirlik()))
        gorevler.append(asyncio.create_task(self.planci()))
        gorevler.append(asyncio.create_task(self.hiz_ayari()))
        gorevler.append(asyncio.create_task(self.saglik_ayari()))
        gorevler.append(asyncio.create_task(self.trend_dongu()))
        gorevler.append(asyncio.create_task(self.izleyici_klip_dongu()))
        try:
            await self.bot.komut_menusu()
        except Exception:  # noqa: BLE001
            pass
        try:
            await self._bildir(f"▶ {OYUN.kisa} Klipçi açıldı (sürüm {SURUM}). Yayınlar aranıyor... (/durum)")
        except Exception as e:  # noqa: BLE001
            log.warning("Telegram'a ulaşılamadı: %s", e)
        try:
            await asyncio.gather(*gorevler)
        finally:
            for a in list(self.izleyiciler):
                await self._birak(a)
