"""Otomatik paylaşım (ücretsiz, resmi yollar):

- Instagram Reels: Instagram'ın resmi sistemi (Instagram API, Instagram ile giriş). Profesyonel hesap +
  developers.facebook.com'dan alınan anahtar (token) gerekir. Herkese açık paylaşır, günde 50'ye kadar.
- YouTube Shorts: YouTube Data API. Google Cloud'dan indirilen client_secret.json + bir kez tarayıcıdan
  "izin ver". Google incelemesi bitene kadar videolar GİZLİ yüklenir (Google kuralı).
- TikTok: ücretsiz resmi yol yok (onaysız uygulama sadece gizli paylaşabilir) → Telegram'dan elle.
"""
from __future__ import annotations

import json
import logging
import socket
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

log = logging.getLogger("paylas")

IG_API = "https://graph.instagram.com/v21.0"
FB_API = "https://graph.facebook.com/v21.0"   # yeni uygulamalar: "Unified login" (sistem kullanıcısı anahtarı)
IG_YUKLEME = "https://rupload.facebook.com/ig-api-upload/v21.0/{cid}"
YT_YETKI = "https://accounts.google.com/o/oauth2/v2/auth"
YT_JETON = "https://oauth2.googleapis.com/token"
YT_YUKLEME = "https://www.googleapis.com/upload/youtube/v3/videos"
YT_KAPSAM = ("https://www.googleapis.com/auth/youtube.upload "
             "https://www.googleapis.com/auth/youtube.force-ssl")   # yükleme + yorumları okuma (hikaye oylaması)


class PaylasimHatasi(RuntimeError):
    pass


def _json(r: httpx.Response) -> dict:
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code >= 400 or (isinstance(j, dict) and j.get("error")):
        hata = j.get("error") if isinstance(j, dict) else None
        mesaj = (hata.get("message") if isinstance(hata, dict) else hata) or r.text[:200]
        raise PaylasimHatasi(f"{r.status_code}: {mesaj}")
    return j


# ============================ INSTAGRAM ============================

def ig_sayfa_anahtari(kullanici_anahtari: str, ig_id: str, http: httpx.Client | None = None) -> str:
    """Instagram hesabının bağlı olduğu Facebook sayfasının (süresiz) anahtarı; yoksa ''."""
    http = http or httpx.Client(timeout=httpx.Timeout(60, connect=20))
    j = _json(http.get(f"{FB_API}/me/accounts", params={"fields": "access_token,instagram_business_account{id}",
                                                         "limit": 100, "access_token": kullanici_anahtari}))
    for x in j.get("data") or []:
        if str((x.get("instagram_business_account") or {}).get("id", "")) == str(ig_id):
            return x.get("access_token", "")
    return ""


_HESAP_OB: dict = {}   # (tür, anahtar) -> (zaman, hesap bilgisi, api adresi)


class Instagram:
    """Instagram Reels'e doğrudan bilgisayardan yükler (video herkese açık bir adrese konmadan)."""

    def __init__(self, token: str, kayit: Path, http: httpx.Client | None = None, bekle: float = 5.0):
        # "anahtar|instagram_hesap_id" biçimi de olur (Unified login'de hesap no'su gerekebilir)
        token, _, self.ig_id = (token or "").strip().partition("|")
        self.api = IG_API
        self.son_video_adresi = ""
        self.son_medya_id = ""
        self.kayit = kayit
        self.http = http or httpx.Client(timeout=httpx.Timeout(120, connect=20, write=900))
        self.bekle = bekle
        d = self._oku()
        # config'teki anahtar değiştiyse yenisini kullan; değişmediyse daha önce yenilenmiş olanı
        if token and d.get("ilk") != token:
            d = {"ilk": token, "token": token, "t": time.time()}
            self._yaz(d)
        self.token = d.get("token") or token

    def _oku(self) -> dict:
        try:
            return json.loads(self.kayit.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _yaz(self, d: dict) -> None:
        self.kayit.parent.mkdir(parents=True, exist_ok=True)
        self.kayit.write_text(json.dumps(d), encoding="utf-8")

    def tazele(self) -> None:
        """Uzun süreli anahtar 60 gün geçerli; haftada bir yenilenir ki hiç bitmesin."""
        d = self._oku()
        if self.api == FB_API or str(self.token).startswith("EAA") or time.time() - float(d.get("t", 0)) < 7 * 86400:
            return   # Facebook (EAA…) / Unified login anahtarı: Instagram'ın yenileme adresi kabul etmez, gerek de yok
        try:
            j = _json(self.http.get("https://graph.instagram.com/refresh_access_token",
                                    params={"grant_type": "ig_refresh_token", "access_token": self.token}))
            if j.get("access_token"):
                self.token = j["access_token"]
                d.update(token=self.token, t=time.time())
                self._yaz(d)
                log.info("Instagram anahtarı yenilendi")
        except Exception as e:  # noqa: BLE001
            log.warning("Instagram anahtarı yenilenemedi: %r", e)

    def hesap(self) -> dict:
        """Anahtarın türünü anla ve Instagram hesap numarasını bul. 6 saat akılda tutulur (Meta'nın istek sınırı
        dolmasın: eskiden her paylaşım / istatistik / yorum okumada yeniden soruluyordu)."""
        ob = _HESAP_OB.get(("ig", self.token, self.ig_id))
        if ob and time.time() - ob[0] < 6 * 3600:
            self.api = ob[2]
            return dict(ob[1])
        sonuc = self._hesap_bul()
        _HESAP_OB[("ig", self.token, self.ig_id)] = (time.time(), dict(sonuc), self.api)
        return sonuc

    def _hesap_bul(self) -> dict:
        secici = self.ig_id.lstrip("@").lower()
        if self.ig_id and self.ig_id.isdigit():   # hesap numarası verildiyse doğrudan
            for api in (FB_API, IG_API):
                try:
                    j = _json(self.http.get(f"{api}/{self.ig_id}", params={"fields": "id,username",
                                                                           "access_token": self.token}))
                    self.api = api
                    return {"id": str(j.get("id") or self.ig_id), "kullanici": j.get("username", "")}
                except PaylasimHatasi:
                    continue
        hata: Exception | None = None
        # Instagram girişi anahtarı (IGAA...): sürümlü/sürümsüz adres, parametre ya da başlıkla dene
        for adres, baslik, ek in ((f"{IG_API}/me", {}, {"access_token": self.token}),
                                  ("https://graph.instagram.com/me", {}, {"access_token": self.token}),
                                  (f"{IG_API}/me", {"Authorization": f"Bearer {self.token}"}, {})):
            try:
                j = _json(self.http.get(adres, params={"fields": "user_id,username", **ek}, headers=baslik))
                self.api = IG_API
                return {"id": str(j.get("user_id") or j.get("id")), "kullanici": j.get("username", "")}
            except PaylasimHatasi as e:
                hata = e
        # yeni yöntem: Unified login (Facebook anahtarı) — Instagram hesabını bağlı varlıklardan bul
        self.api = FB_API
        denemeler = [("me/accounts", {"fields": "instagram_business_account{id,username}"}),
                     ("me/businesses", {"fields": "instagram_business_accounts{id,username},"
                                                  "owned_instagram_accounts{id,username}"})]
        bulunan: dict[str, str] = {}
        for yol, p in denemeler:
            try:
                j = _json(self.http.get(f"{FB_API}/{yol}", params={**p, "access_token": self.token}))
            except PaylasimHatasi as e:
                hata = e
                continue
            for x in j.get("data") or []:
                for alan in ("instagram_business_account", "instagram_business_accounts", "owned_instagram_accounts"):
                    v = x.get(alan)
                    adaylar = (v.get("data") if isinstance(v, dict) and "data" in v else [v]) if v else []
                    for ig in adaylar:
                        if ig and ig.get("id"):
                            bulunan[str(ig["id"])] = ig.get("username", "")
        if secici:   # kullanıcı adı verildiyse o hesap (TR videosu EN hesabına gitmesin)
            for i, k in bulunan.items():
                if k.lower() == secici:
                    return {"id": i, "kullanici": k}
            if bulunan:
                raise PaylasimHatasi(f"@{secici} bu anahtarla bulunamadı. Bulunanlar: "
                                     + ", ".join("@" + k for k in bulunan.values()))
        elif len(bulunan) == 1:
            i, k = next(iter(bulunan.items()))
            return {"id": i, "kullanici": k}
        elif len(bulunan) > 1:
            raise PaylasimHatasi("Bu anahtar birden fazla Instagram hesabını görüyor ("
                                 + ", ".join("@" + k for k in bulunan.values())
                                 + "). Hangisi olduğunu yaz: /bagla instagram TR anahtar @kullaniciadi")
        raise PaylasimHatasi(f"Instagram hesabı bulunamadı ({hata}) — anahtar '{self.token[:4]}…' ile başlıyor, "
                             f"{len(self.token)} karakter")

    def deneme(self, mp4: Path) -> str:
        """Gerçek deneme ama YAYINLAMADAN: Reels kabı oluştur, videoyu yükle, Instagram işlesin. Kap 24 saatte
        kendiliğinden silinir; hesabında hiçbir şey görünmez."""
        uid = self.hesap()["id"]
        api = self.api
        j = _json(self.http.post(f"{api}/{uid}/media", data={
            "media_type": "REELS", "upload_type": "resumable", "caption": "deneme", "access_token": self.token}))
        cid = j["id"]
        veri = Path(mp4).read_bytes()
        _json(self.http.post(j.get("uri") or IG_YUKLEME.format(cid=cid), content=veri, headers={
            "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(veri))}))
        for _ in range(60):
            d = _json(self.http.get(f"{api}/{cid}", params={"fields": "status_code,status", "access_token": self.token}))
            if d.get("status_code") == "FINISHED":
                return "yükleme + işleme tamam (yayınlanmadı)"
            if d.get("status_code") in ("ERROR", "EXPIRED"):
                raise PaylasimHatasi(f"Instagram videoyu işleyemedi: {d.get('status') or d.get('status_code')}")
            time.sleep(self.bekle)
        raise PaylasimHatasi("Instagram videoyu 5 dakikada işleyemedi")

    def reels(self, mp4: Path, aciklama: str, kapak_ms: int | None = None) -> str:
        """Reels paylaş, gönderinin linkini döndür. kapak_ms: kapak olarak kullanılacak karenin zamanı (ms)."""
        veri_ = {"media_type": "REELS", "upload_type": "resumable", "caption": aciklama[:2200],
                 "share_to_feed": "true", "access_token": self.token}
        if kapak_ms is not None:
            veri_["thumb_offset"] = str(int(max(0, kapak_ms)))
        mid = self._video_yayinla(mp4, veri_)
        self.son_medya_id = str(mid)
        try:
            j = _json(self.http.get(f"{self.api}/{mid}", params={"fields": "permalink,media_url",
                                                                  "access_token": self.token}))
            self.son_video_adresi = j.get("media_url", "")   # Threads bu adresten videoyu alır
            return j.get("permalink", "")
        except Exception:  # noqa: BLE001
            return ""

    def story(self, mp4: Path) -> str:
        """Videoyu 'Hikayen'e (Story, 24 saat) de koy. En fazla 60 sn: uzun video önceden kısaltılmalı."""
        veri_ = {"media_type": "STORIES", "upload_type": "resumable", "access_token": self.token}
        return str(self._video_yayinla(mp4, veri_))

    def _video_yayinla(self, mp4: Path, veri_: dict) -> str:
        """Kap oluştur -> videoyu yükle -> Instagram işlesin -> yayınla. Yayınlanan medyanın kimliği."""
        self.tazele()
        uid = self.hesap()["id"]
        api = self.api
        j = _json(self.http.post(f"{api}/{uid}/media", data=veri_))
        cid = j["id"]
        adres = j.get("uri") or IG_YUKLEME.format(cid=cid)
        veri = Path(mp4).read_bytes()
        try:
            _json(self.http.post(adres, content=veri, headers={
                "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(veri))}))
        except PaylasimHatasi as e:
            if "ProcessingFailed" not in str(e):
                raise
            # Instagram'ın dosya yükleme servisi bazen dosyayı reddediyor: önce yeni bir kapla bir kez daha yükle,
            # olmazsa videoyu geçici bir adrese koyup Instagram'ın oradan kendisinin çekmesini iste
            log.info("Instagram dosya yüklemesini reddetti, yeni yüklemeyle tekrar deneniyor")
            time.sleep(self.bekle)
            try:
                j = _json(self.http.post(f"{api}/{uid}/media", data=veri_))
                cid = j["id"]
                _json(self.http.post(j.get("uri") or IG_YUKLEME.format(cid=cid), content=veri, headers={
                    "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(veri))}))
            except PaylasimHatasi as e2:
                if "ProcessingFailed" not in str(e2):
                    raise
                log.info("Instagram yüklemeyi yine reddetti, video adresten verilerek deneniyor")
                v2 = {k: v for k, v in veri_.items() if k != "upload_type"}
                v2["video_url"] = gecici_adres(Path(mp4))
                cid = _json(self.http.post(f"{api}/{uid}/media", data=v2))["id"]
        # Instagram videoyu işlerken bekle (genelde 20-60 sn)
        time.sleep(self.bekle * 3)   # işleme en az ~15 sn sürer: boşuna sorma (Meta'nın istek sınırı dolmasın)
        for i in range(120):
            d = _json(self.http.get(f"{api}/{cid}", params={"fields": "status_code,status",
                                                                "access_token": self.token}))
            durum = d.get("status_code")
            if durum == "FINISHED":
                break
            if durum in ("ERROR", "EXPIRED"):
                raise PaylasimHatasi(f"Instagram videoyu işleyemedi: {d.get('status') or durum}")
            time.sleep(min(15.0, self.bekle * (1 + i // 3)))   # gittikçe seyrek sor
        else:
            raise PaylasimHatasi("Instagram videoyu 10 dakikada işleyemedi")
        son: Exception | None = None
        bas = time.time()
        for deneme in range(3):     # yayınlama adımı ara sıra 'Fatal/2207085' veriyor: biraz bekleyip tekrar
            try:
                return _json(self.http.post(f"{api}/{uid}/media_publish",
                                            data={"creation_id": cid, "access_token": self.token}))["id"]
            except Exception as e:  # noqa: BLE001
                son = e
                # Instagram bazen hata döndürüp videoyu YİNE DE yayınlıyor: tekrar denemeden önce mutlaka bak,
                # yoksa aynı video 2-3 kez paylaşılıyor
                time.sleep(self.bekle * 3)
                mid = self._yayinlandi_mi(uid, cid, bas)
                if mid:
                    log.info("Instagram hata dedi ama video yayınlanmış (%s): tekrar paylaşılmadı", str(e)[:80])
                    return mid
                if not isinstance(e, PaylasimHatasi) or not any(
                        x in str(e) for x in ("2207085", "Fatal", "2207027", "not ready")):
                    raise
                log.info("Instagram yayınlama adımı olmadı (%s), %s", str(e)[:120],
                         "biraz sonra tekrar" if deneme < 2 else "vazgeçildi")
                time.sleep(self.bekle * 6 * (deneme + 1))
                mid = self._yayinlandi_mi(uid, cid, bas)
                if mid:
                    return mid
        raise son or PaylasimHatasi("Instagram yayınlanamadı")

    def kota(self) -> str:
        """Instagram'ın 24 saatlik paylaşım kotası: 'kullanılan/toplam' (okunamazsa '')."""
        try:
            uid = self.hesap()["id"]
            j = _json(self.http.get(f"{self.api}/{uid}/content_publishing_limit",
                                    params={"fields": "config,quota_usage", "access_token": self.token}))
            v = (j.get("data") or [{}])[0]
            return f"{int(v.get('quota_usage', 0))}/{int((v.get('config') or {}).get('quota_total', 0)) or '?'}"
        except Exception:  # noqa: BLE001
            return ""

    def ayni_var(self, aciklama: str, saat: float = 72) -> str:
        """Bu hesapta son `saat` içinde AYNI açıklamayla paylaşılmış video var mı? (varsa adresi / kimliği)
        Hata verip aslında yayınlanmış paylaşımları ikinci kez atmamak için."""
        hedef = " ".join((aciklama or "").split())[:300]
        if len(hedef) < 15:
            return ""
        try:
            uid = self.hesap()["id"]
            j = _json(self.http.get(f"{self.api}/{uid}/media", params={
                "fields": "id,caption,timestamp,permalink", "limit": 25, "access_token": self.token}))
        except Exception as e:  # noqa: BLE001
            log.debug("Instagram son paylaşımlar okunamadı: %r", e)
            return ""
        from datetime import datetime
        for m in j.get("data") or []:
            try:
                yas = time.time() - datetime.strptime(str(m.get("timestamp", "")), "%Y-%m-%dT%H:%M:%S%z").timestamp()
            except ValueError:
                yas = 0.0
            if yas > saat * 3600:
                continue
            if " ".join(str(m.get("caption") or "").split())[:300] == hedef:
                self.son_medya_id = str(m.get("id") or "")
                return str(m.get("permalink") or "") or "paylaşılmıştı"
        return ""

    def _yayinlandi_mi(self, uid: str, cid: str, bas: float) -> str:
        """Kap yayınlandıysa yayınlanan medyanın kimliği (yoksa "")."""
        try:
            d = _json(self.http.get(f"{self.api}/{cid}", params={"fields": "status_code",
                                                                    "access_token": self.token}))
            if d.get("status_code") != "PUBLISHED":
                return ""
        except Exception:  # noqa: BLE001
            return ""
        try:   # en yeni medyayı bul (kimliği istatistik için lazım)
            j = _json(self.http.get(f"{self.api}/{uid}/media", params={"fields": "id,timestamp", "limit": 3,
                                                                         "access_token": self.token}))
            for m in j.get("data") or []:
                return str(m.get("id") or "") or "yayinlandi"
        except Exception:  # noqa: BLE001
            pass
        return "yayinlandi"


def ig_istatistik(ig: "Instagram", medya_id: str) -> dict:
    """Bir Reels'in izlenme/beğeni/yorum/paylaşım/kaydetme sayıları."""
    ig.hesap()   # anahtar türüne göre doğru adresi seç
    for metrikler in ("views,likes,comments,shares,saved,reach", "plays,likes,comments,shares,saved,reach",
                      "likes,comments,reach"):
        try:
            j = _json(ig.http.get(f"{ig.api}/{medya_id}/insights", params={"metric": metrikler,
                                                                         "access_token": ig.token}))
        except PaylasimHatasi:
            continue
        s: dict = {}
        for m in j.get("data") or []:
            v = (m.get("total_value") or {}).get("value")
            if v is None and m.get("values"):
                v = m["values"][0].get("value")
            s[m.get("name")] = int(v or 0)
        return {"izlenme": s.get("views") or s.get("plays") or s.get("reach", 0), "begeni": s.get("likes", 0),
                "yorum": s.get("comments", 0), "paylasim": s.get("shares", 0), "kaydetme": s.get("saved", 0)}
    return {}


def _yorum(kim, metin, begeni=0, t="", kimlik="") -> dict:
    return {"kim": str(kim or "?"), "metin": str(metin or "").strip(), "begeni": int(begeni or 0), "t": str(t or ""),
            "id": str(kimlik or "")}


def _yanitli(y: dict, yanitlar) -> dict:
    """Yorumun altındaki cevaplar (sohbet): [{kim, metin, t, id}], eskiden yeniye."""
    y["yanitlar"] = sorted((r for r in yanitlar if r.get("id") and r.get("metin")), key=lambda r: r.get("t", ""))
    return y


def ig_yorumlar(ig: "Instagram", medya_id: str, adet: int = 50) -> list[dict]:
    """Bir Reels'in yorumları: kim, ne yazdı, kaç beğeni (+ altındaki cevaplar: sohbeti sürdürmek için)."""
    ig.hesap()
    try:
        j = _json(ig.http.get(f"{ig.api}/{medya_id}/comments", params={
            "fields": "id,text,username,like_count,timestamp,replies{id,text,username,timestamp,like_count}",
            "limit": adet, "access_token": ig.token}))
    except PaylasimHatasi:      # cevaplar alanı okunamazsa düz yorumlar
        j = _json(ig.http.get(f"{ig.api}/{medya_id}/comments", params={
            "fields": "id,text,username,like_count,timestamp", "limit": adet, "access_token": ig.token}))
    return [_yanitli(_yorum(x.get("username"), x.get("text"), x.get("like_count"), x.get("timestamp"), x.get("id")),
                     [_yorum(r.get("username"), r.get("text"), r.get("like_count"), r.get("timestamp"), r.get("id"))
                      for r in (x.get("replies") or {}).get("data") or []])
            for x in j.get("data") or []]


def fb_yorumlar(fb: "Facebook", video_id: str, adet: int = 50) -> list[dict]:
    if not getattr(fb, "_sayfa_bilgi", None):
        fb._sayfa_bilgi = fb.sayfa()
    tok = fb._sayfa_bilgi["token"]
    try:
        j = _json(fb.http.get(f"{FB_API}/{video_id}/comments", params={
            "fields": "id,message,from,like_count,created_time,comments{id,message,from,created_time,like_count}",
            "limit": adet, "order": "reverse_chronological", "access_token": tok}))
    except PaylasimHatasi:
        j = _json(fb.http.get(f"{FB_API}/{video_id}/comments", params={
            "fields": "id,message,from,like_count,created_time", "limit": adet, "order": "reverse_chronological",
            "access_token": tok}))
    return [_yanitli(_yorum((x.get("from") or {}).get("name", "biri"), x.get("message"), x.get("like_count"),
                            x.get("created_time"), x.get("id")),
                     [_yorum((r.get("from") or {}).get("name", "biri"), r.get("message"), r.get("like_count"),
                             r.get("created_time"), r.get("id")) for r in (x.get("comments") or {}).get("data") or []])
            for x in j.get("data") or []]


def th_yorumlar(th: "Threads", medya_id: str, adet: int = 50) -> list[dict]:
    j = _json(th.http.get(f"{TH_API}/{medya_id}/replies", params={
        "fields": "id,text,username,timestamp", "limit": adet, "access_token": th.token}))
    return [_yorum(x.get("username"), x.get("text"), 0, x.get("timestamp"), x.get("id")) for x in j.get("data") or []]


# ---------------------------------------------------------------- yorumlara cevap / beğeni (otomatik cevaplayıcı)
def ig_cevapla(ig: "Instagram", yorum_id: str, metin: str) -> str:
    """Instagram yorumuna cevap (yorum yönetme izni gerekir). Yorum beğenmenin API'si yok."""
    ig.hesap()
    return str(_json(ig.http.post(f"{ig.api}/{yorum_id}/replies",
                                  data={"message": metin[:2000], "access_token": ig.token})).get("id", ""))


def fb_cevapla(fb: "Facebook", yorum_id: str, metin: str) -> str:
    if not getattr(fb, "_sayfa_bilgi", None):
        fb._sayfa_bilgi = fb.sayfa()
    return str(_json(fb.http.post(f"{FB_API}/{yorum_id}/comments",
                                  data={"message": metin[:2000], "access_token": fb._sayfa_bilgi["token"]})).get("id", ""))


def fb_begen(fb: "Facebook", yorum_id: str) -> None:
    """Sayfa olarak yoruma beğeni (kalp yerine Facebook'ta beğeni var)."""
    if not getattr(fb, "_sayfa_bilgi", None):
        fb._sayfa_bilgi = fb.sayfa()
    _json(fb.http.post(f"{FB_API}/{yorum_id}/likes", data={"access_token": fb._sayfa_bilgi["token"]}))


def th_cevapla(th: "Threads", yorum_id: str, metin: str) -> str:
    """Threads yanıtına cevap: yazı gönderisi oluştur (reply_to_id) ve yayınla. Beğenmenin API'si yok."""
    th.tazele()
    uid = th.hesap()["id"]
    cid = _json(th.http.post(f"{TH_API}/{uid}/threads", data={
        "media_type": "TEXT", "text": metin[:500], "reply_to_id": yorum_id, "access_token": th.token}))["id"]
    time.sleep(3)
    return str(_json(th.http.post(f"{TH_API}/{uid}/threads_publish",
                                  data={"creation_id": cid, "access_token": th.token})).get("id", ""))


def ig_yorum_yaz(ig: "Instagram", medya_id: str, metin: str) -> str:
    """Kendi Reels'imizin altına yorum (izleyiciyi konuşturan ilk yorum)."""
    ig.hesap()
    return str(_json(ig.http.post(f"{ig.api}/{medya_id}/comments",
                                  data={"message": metin[:2000], "access_token": ig.token})).get("id", ""))


def fb_yorum_yaz(fb: "Facebook", video_id: str, metin: str) -> str:
    if not getattr(fb, "_sayfa_bilgi", None):
        fb._sayfa_bilgi = fb.sayfa()
    return str(_json(fb.http.post(f"{FB_API}/{video_id}/comments",
                                  data={"message": metin[:2000], "access_token": fb._sayfa_bilgi["token"]})).get("id", ""))


def _metrik_degeri(m: dict) -> int:
    v = (m.get("total_value") or {}).get("value")
    if v is None and m.get("values"):
        v = m["values"][0].get("value")
    if isinstance(v, dict):          # ör. tepki türlerine göre beğeni: {"like": 3, "love": 1}
        v = sum(int(x or 0) for x in v.values())
    return int(v or 0)


def fb_istatistik(fb: "Facebook", video_id: str) -> dict:
    """Facebook videosunun (Reels ya da normal video) izlenme ve beğeni sayısı."""
    if not getattr(fb, "_sayfa_bilgi", None):
        fb._sayfa_bilgi = fb.sayfa()
    tok = fb._sayfa_bilgi["token"]
    izlenme = None
    for metrik in ("fb_reels_total_plays", "blue_reels_play_count", "total_video_views"):
        try:
            j = _json(fb.http.get(f"{FB_API}/{video_id}/video_insights",
                                  params={"metric": metrik, "access_token": tok}))
        except PaylasimHatasi:
            continue
        veri = j.get("data") or []
        if veri:
            izlenme = _metrik_degeri(veri[0])
            break
    if izlenme is None:
        return {}
    begeni = 0
    try:
        j = _json(fb.http.get(f"{FB_API}/{video_id}/video_insights",
                              params={"metric": "post_video_likes_by_reaction_type", "access_token": tok}))
        begeni = sum(_metrik_degeri(m) for m in j.get("data") or [])
    except PaylasimHatasi:
        pass
    return {"izlenme": izlenme, "begeni": begeni}


def th_istatistik(th: "Threads", medya_id: str) -> dict:
    """Threads gönderisinin izlenme / beğeni / yanıt sayısı."""
    for metrikler in ("views,likes,replies,reposts", "views"):
        try:
            j = _json(th.http.get(f"{TH_API}/{medya_id}/insights",
                                  params={"metric": metrikler, "access_token": th.token}))
        except PaylasimHatasi:
            continue
        s = {m.get("name"): _metrik_degeri(m) for m in j.get("data") or []}
        return {"izlenme": s.get("views", 0), "begeni": s.get("likes", 0), "yorum": s.get("replies", 0),
                "paylasim": s.get("reposts", 0)}
    return {}


# ============================ FACEBOOK REELS ============================

class Facebook:
    """Facebook sayfasına Reels (doğrudan bilgisayardan yükleme). Sayfa anahtarı ya da uzun süreli kullanıcı
    anahtarı (program sayfa anahtarını kendisi alır; uzun süreli kullanıcı anahtarından alınan sayfa anahtarı bitmez)."""

    def __init__(self, token: str, http: httpx.Client | None = None, bekle: float = 5.0):
        token, _, self.sayfa_secici = (token or "").strip().partition("|")
        self.token = token
        self.http = http or httpx.Client(timeout=httpx.Timeout(300, connect=20))
        self.bekle = bekle
        self.son_video_id = ""

    def sayfa(self) -> dict:
        """{'id', 'ad', 'token'} — hangi sayfaya paylaşılacak."""
        secici = self.sayfa_secici.lstrip("@").lower()
        try:
            j = _json(self.http.get(f"{FB_API}/me/accounts", params={"fields": "id,name,access_token",
                                                                     "access_token": self.token}))
            sayfalar = j.get("data") or []
        except PaylasimHatasi:
            sayfalar = None
        if sayfalar is None or not sayfalar:
            # verilen anahtar zaten bir SAYFA anahtarı olabilir
            j = _json(self.http.get(f"{FB_API}/me", params={"fields": "id,name", "access_token": self.token}))
            return {"id": str(j["id"]), "ad": j.get("name", ""), "token": self.token}
        if secici:
            for x in sayfalar:
                if secici in (str(x.get("id")), str(x.get("name", "")).lower()):
                    return {"id": str(x["id"]), "ad": x.get("name", ""), "token": x["access_token"]}
            raise PaylasimHatasi("sayfa bulunamadı. Senin sayfaların: " + ", ".join(x.get("name", "") for x in sayfalar))
        if len(sayfalar) > 1:
            raise PaylasimHatasi("birden fazla sayfan var, hangisi olduğunu yaz: "
                                 + ", ".join(x.get("name", "") for x in sayfalar))
        x = sayfalar[0]
        return {"id": str(x["id"]), "ad": x.get("name", ""), "token": x["access_token"]}

    def reels(self, mp4: Path, aciklama: str) -> str:
        s = self.sayfa()
        pid, tok = s["id"], s["token"]
        j = _json(self.http.post(f"{FB_API}/{pid}/video_reels", data={"upload_phase": "start", "access_token": tok}))
        vid = j["video_id"]
        adres = j.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{vid}"
        veri = Path(mp4).read_bytes()
        _json(self.http.post(adres, content=veri, headers={"Authorization": f"OAuth {tok}", "offset": "0",
                                                           "file_size": str(len(veri))}))
        _json(self.http.post(f"{FB_API}/{pid}/video_reels", data={
            "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
            "description": aciklama[:2200], "access_token": tok}))
        self.son_video_id = vid
        # Facebook Reels mi yaptı, normal gönderi mi? (kalıcı adresinde /reel/ var mı)
        for _ in range(6):
            try:
                pj = _json(self.http.get(f"{FB_API}/{vid}", params={"fields": "permalink_url",
                                                                     "access_token": tok}))
                kalici = str(pj.get("permalink_url") or "")
            except PaylasimHatasi:
                kalici = ""
            if kalici:
                if "/reel" not in kalici:
                    log.warning("Facebook bu videoyu Reels yerine normal gönderi olarak yayınladı: %s", kalici)
                    return ("https://www.facebook.com" + kalici) if kalici.startswith("/") else kalici
                break
            time.sleep(self.bekle)
        return f"https://www.facebook.com/reel/{vid}"

    def kapak_koy(self, video_id: str, jpg: Path, deneme: int = 4, bekle: float = 30.0) -> bool:
        """Reels kapağı (sayfa videosuna özel kapak, is_preferred). Video işlenince kabul edilir: birkaç kez dener.
        İzin yoksa (hata 200/10) sessizce vazgeçer."""
        try:
            veri = Path(jpg).read_bytes()
        except OSError:
            return False
        if not veri or len(veri) > 10 * 1024 * 1024:
            return False
        tok = self.sayfa()["token"]
        for i in range(deneme):
            try:
                r = self.http.post(f"{FB_API}/{video_id}/thumbnails",
                                   data={"is_preferred": "true", "access_token": tok},
                                   files={"source": ("kapak.jpg", veri, "image/jpeg")})
                j = r.json() if r.content else {}
                if r.status_code < 300 and (j.get("success") or j.get("id")):
                    return True
                kod = (j.get("error") or {}).get("code")
                if kod in (10, 200, 190):
                    log.info("Facebook kapak izni yok (%s), video kapaksız kaldı, sorun yok.", kod)
                    return False
            except Exception as e:  # noqa: BLE001
                log.debug("fb kapak denemesi: %r", e)
            time.sleep(bekle * (1 + i))
        return False

    def story(self, mp4: Path) -> str:
        """Videoyu sayfanın 'Hikayen' kısmına da koy (24 saat). En fazla 60 sn."""
        s = self.sayfa()
        pid, tok = s["id"], s["token"]
        j = _json(self.http.post(f"{FB_API}/{pid}/video_stories", data={"upload_phase": "start", "access_token": tok}))
        vid = j["video_id"]
        adres = j.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{vid}"
        veri = Path(mp4).read_bytes()
        _json(self.http.post(adres, content=veri, headers={"Authorization": f"OAuth {tok}", "offset": "0",
                                                           "file_size": str(len(veri))}))
        j = _json(self.http.post(f"{FB_API}/{pid}/video_stories", data={
            "upload_phase": "finish", "video_id": vid, "access_token": tok}))
        return str(j.get("post_id") or vid)

    def video_adresi(self, vid: str) -> str:
        """Yüklenen Facebook videosunun doğrudan mp4 adresi (Threads için yedek kaynak)."""
        s = self.sayfa()
        for _ in range(12):
            j = _json(self.http.get(f"{FB_API}/{vid}", params={"fields": "source", "access_token": s["token"]}))
            if j.get("source"):
                return j["source"]
            time.sleep(self.bekle)
        return ""


# ============================ THREADS ============================

TH_API = "https://graph.threads.net/v1.0"


class Threads:
    """Threads'e video gönderisi. Threads videoyu bir internet adresinden alır: Instagram'a yüklenen
    Reels'in adresini kullanırız (bilgisayarını internete açmaya gerek yok)."""

    def __init__(self, token: str, kayit: Path, http: httpx.Client | None = None, bekle: float = 5.0):
        self.kayit = kayit
        self.son_id = ""
        self.http = http or httpx.Client(timeout=httpx.Timeout(120, connect=20))
        self.bekle = bekle
        try:
            d = json.loads(kayit.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        if token and d.get("ilk") != token:
            d = {"ilk": token, "token": token, "t": time.time()}
            kayit.parent.mkdir(parents=True, exist_ok=True)
            kayit.write_text(json.dumps(d), encoding="utf-8")
        self.token = d.get("token") or token
        self._d = d

    def tazele(self) -> None:
        if time.time() - float(self._d.get("t", 0)) < 7 * 86400:
            return
        try:
            j = _json(self.http.get("https://graph.threads.net/refresh_access_token",
                                    params={"grant_type": "th_refresh_token", "access_token": self.token}))
            if j.get("access_token"):
                self.token = j["access_token"]
                self._d.update(token=self.token, t=time.time())
                self.kayit.write_text(json.dumps(self._d), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            log.warning("Threads anahtarı yenilenemedi: %r", e)

    def hesap(self) -> dict:
        ob = _HESAP_OB.get(("th", self.token))
        if ob and time.time() - ob[0] < 6 * 3600:
            return dict(ob[1])
        j = _json(self.http.get(f"{TH_API}/me", params={"fields": "id,username", "access_token": self.token}))
        _HESAP_OB[("th", self.token)] = (time.time(), {"id": str(j["id"]), "kullanici": j.get("username", "")}, "")
        return {"id": str(j["id"]), "kullanici": j.get("username", "")}

    def video(self, video_adresi, metin: str) -> str:
        """video_adresi: tek adres ya da sırayla denenecek adres listesi."""
        adresler = [a for a in ([video_adresi] if isinstance(video_adresi, str) else list(video_adresi)) if a]
        if not adresler:
            raise PaylasimHatasi("Threads için video adresi yok (önce Instagram/Facebook'a paylaşılmalı)")
        self.tazele()
        uid = self.hesap()["id"]
        son_hata: Exception | None = None
        for adres in adresler:
            if callable(adres):        # geçici kopya: sadece önceki adresler olmazsa yüklenir
                try:
                    adres = adres()
                except Exception as e:  # noqa: BLE001
                    log.info("Threads için geçici kopya yüklenemedi: %r", e)
                    continue
                if not adres:
                    continue
            for deneme in range(2):
                try:
                    return self._video_tek(uid, adres, metin)
                except PaylasimHatasi as e:
                    son_hata = e
                    log.info("Threads denemesi olmadı (%s), tekrar/başka kaynak deneniyor", e)
                    if "işleyemedi" in str(e) or "limit" in str(e).lower():
                        break   # bu adres işlenemiyor (UNKNOWN): aynısını tekrar deneme, sıradaki kaynağa geç
                    time.sleep(self.bekle * 4 if deneme == 0 else 0)
        raise son_hata or PaylasimHatasi("Threads paylaşılamadı")

    def _video_tek(self, uid: str, video_adresi: str, metin: str) -> str:
        cid = _json(self.http.post(f"{TH_API}/{uid}/threads", data={
            "media_type": "VIDEO", "video_url": video_adresi, "text": metin[:500], "access_token": self.token}))["id"]
        time.sleep(self.bekle * 3)
        for i in range(120):
            d = _json(self.http.get(f"{TH_API}/{cid}", params={"fields": "status,error_message",
                                                               "access_token": self.token}))
            if d.get("status") == "FINISHED":
                break
            if d.get("status") in ("ERROR", "EXPIRED"):
                raise PaylasimHatasi(f"Threads videoyu işleyemedi: {d.get('error_message') or d.get('status')}")
            time.sleep(min(15.0, self.bekle * (1 + i // 3)))
        try:
            mid = _json(self.http.post(f"{TH_API}/{uid}/threads_publish",
                                       data={"creation_id": cid, "access_token": self.token}))["id"]
        except Exception:
            # hata dese bile yayınlanmış olabilir: öyleyse tekrar deneme (yoksa aynı gönderi 2 kez çıkar)
            time.sleep(self.bekle * 2)
            try:
                d = _json(self.http.get(f"{TH_API}/{cid}", params={"fields": "status", "access_token": self.token}))
            except Exception:  # noqa: BLE001
                d = {}
            if d.get("status") != "PUBLISHED":
                raise
            log.info("Threads hata dedi ama gönderi yayınlanmış: tekrar atılmadı")
            self.son_id = ""
            return "paylaşıldı"
        self.son_id = str(mid)
        try:
            return _json(self.http.get(f"{TH_API}/{mid}", params={"fields": "permalink",
                                                                  "access_token": self.token})).get("permalink", "")
        except Exception:  # noqa: BLE001
            return "paylaşıldı"


def gecici_adres(mp4: Path, sure: str = "24h") -> str:
    """Videoyu ücretsiz geçici dosya servisine (litterbox, 24 saat sonra kendiliğinden silinir) yükleyip doğrudan
    indirme adresini döndürür. Threads videoyu bir adresten çektiği için, Instagram/Facebook adresi işe yaramazsa."""
    hatalar = []
    try:
        with open(mp4, "rb") as f:
            r = httpx.post("https://litterbox.catbox.moe/resources/internals/api.php",
                           data={"reqtype": "fileupload", "time": sure},
                           files={"fileToUpload": (Path(mp4).name, f, "video/mp4")}, timeout=httpx.Timeout(600, connect=30))
        adres = r.text.strip()
        if r.status_code == 200 and adres.startswith("http"):
            return adres
        hatalar.append(f"litterbox {r.status_code}")
    except httpx.HTTPError as e:
        hatalar.append(f"litterbox {e!r}"[:80])
    try:   # yedek: tmpfiles.org (60 dk tutar; Threads o sürede çeker)
        with open(mp4, "rb") as f:
            r = httpx.post("https://tmpfiles.org/api/v1/upload", files={"file": (Path(mp4).name, f, "video/mp4")},
                           timeout=httpx.Timeout(600, connect=30))
        u = ((r.json() or {}).get("data") or {}).get("url", "") if r.status_code == 200 else ""
        if u.startswith("http"):
            return u.replace("tmpfiles.org/", "tmpfiles.org/dl/", 1).replace("http://", "https://", 1)
        hatalar.append(f"tmpfiles {r.status_code}")
    except (httpx.HTTPError, ValueError) as e:
        hatalar.append(f"tmpfiles {e!r}"[:80])
    try:   # 2. yedek: uguu.se (3 saat tutar)
        with open(mp4, "rb") as f:
            r = httpx.post("https://uguu.se/upload", files={"files[]": (Path(mp4).name, f, "video/mp4")},
                           timeout=httpx.Timeout(600, connect=30))
        u = (((r.json() or {}).get("files") or [{}])[0] or {}).get("url", "") if r.status_code == 200 else ""
        if u.startswith("http"):
            return u
        hatalar.append(f"uguu {r.status_code}")
    except (httpx.HTTPError, ValueError, IndexError, AttributeError) as e:
        hatalar.append(f"uguu {e!r}"[:80])
    raise PaylasimHatasi("geçici dosya servisi: " + "; ".join(hatalar))


# ============================ YOUTUBE ============================

def _istemci(yol: Path) -> tuple[str, str]:
    j = json.loads(Path(yol).read_text(encoding="utf-8"))
    k = j.get("installed") or j.get("web") or {}
    if not k.get("client_id"):
        raise PaylasimHatasi("client_secret.json içinde client_id yok (Google Cloud'dan 'Masaüstü uygulaması' seç)")
    return k["client_id"], k["client_secret"]


def youtube_bagla(istemci_json: Path, jeton_yolu: Path, sure: float = 0) -> str:
    """Bir kerelik: tarayıcı açılır, YouTube kanalını seçip 'İzin ver' dersin. Yenileme anahtarı kaydedilir."""
    cid, sec = _istemci(istemci_json)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    donus = f"http://127.0.0.1:{port}"
    url = YT_YETKI + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": donus, "response_type": "code", "scope": YT_KAPSAM,
        "access_type": "offline", "prompt": "consent select_account"})
    gelen: dict = {}

    class Yakala(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            gelen.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Tamam! Bu pencereyi kapatabilirsin.</h2>".encode())

        def log_message(self, *a):
            pass

    sunucu = HTTPServer(("127.0.0.1", port), Yakala)
    print("Tarayıcı açılıyor. YouTube kanalını seç ve 'İzin ver' de...\nAçılmazsa bu adresi kopyala:\n" + url)
    webbrowser.open(url)
    if sure:
        sunucu.timeout = 2
    bitis = time.time() + sure if sure else None
    while "code" not in gelen and "error" not in gelen:
        sunucu.handle_request()
        if bitis and time.time() > bitis:
            sunucu.server_close()
            raise PaylasimHatasi("15 dakika içinde izin verilmedi, /bagla youtube ile tekrar dene")
    sunucu.server_close()
    if "error" in gelen:
        raise PaylasimHatasi(f"izin verilmedi: {gelen['error']}")
    j = _json(httpx.post(YT_JETON, data={"code": gelen["code"], "client_id": cid, "client_secret": sec,
                                         "redirect_uri": donus, "grant_type": "authorization_code"}, timeout=30))
    if not j.get("refresh_token"):
        raise PaylasimHatasi("Google yenileme anahtarı vermedi, tekrar dene")
    jeton_yolu.parent.mkdir(parents=True, exist_ok=True)
    jeton_yolu.write_text(json.dumps({"refresh_token": j["refresh_token"]}), encoding="utf-8")
    return "bağlandı"


_YT_IYI_ANAHTAR = ""


def _yt_anahtarlari_varsayilan() -> list[str]:
    """Yorum okumak için Google API anahtarları: /ytanahtar ile eklenen, yoksa Gemini ses anahtarları
    (aynı Google projesinde YouTube Data API açıksa onlar da çalışır)."""
    out: list[str] = []
    try:
        yol = Path(__file__).resolve().parent.parent / "youtube" / "api_anahtar.txt"
        out += [x.strip() for x in yol.read_text(encoding="utf-8").split() if len(x.strip()) >= 20]
    except OSError:
        pass
    try:
        from .hikaye import gemini_anahtarlari
        out += [a for a in gemini_anahtarlari() if a not in out]
    except Exception:  # noqa: BLE001
        pass
    return out


YT_ANAHTARLAR = _yt_anahtarlari_varsayilan


class YouTube:
    def __init__(self, istemci_json: Path, jeton_yolu: Path, http: httpx.Client | None = None):
        self.istemci_json, self.jeton_yolu = Path(istemci_json), Path(jeton_yolu)
        self.http = http or httpx.Client(timeout=httpx.Timeout(300, connect=20))

    def bagli_mi(self) -> bool:
        return self.istemci_json.exists() and self.jeton_yolu.exists()

    def _erisim(self) -> str:
        cid, sec = _istemci(self.istemci_json)
        yenile = json.loads(self.jeton_yolu.read_text(encoding="utf-8"))["refresh_token"]
        return _json(self.http.post(YT_JETON, data={"client_id": cid, "client_secret": sec,
                                                    "refresh_token": yenile, "grant_type": "refresh_token"}))[
            "access_token"]

    def yukle(self, mp4: Path, baslik: str, aciklama: str, etiketler: list[str] | None = None) -> str:
        """Shorts olarak yükle, video linkini döndür."""
        erisim = self._erisim()
        veri = Path(mp4).read_bytes()
        govde = {"snippet": {"title": baslik[:100] or "GTA 6 #shorts", "description": aciklama[:4900],
                             "tags": [t.lstrip("#") for t in (etiketler or [])][:15], "categoryId": "20"},
                 "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        r = self.http.post(YT_YUKLEME, params={"uploadType": "resumable", "part": "snippet,status"}, json=govde,
                           headers={"Authorization": f"Bearer {erisim}", "X-Upload-Content-Type": "video/mp4",
                                    "X-Upload-Content-Length": str(len(veri))})
        _json(r) if r.status_code >= 400 else None
        adres = r.headers.get("location") or r.headers.get("Location")
        if not adres:
            raise PaylasimHatasi("YouTube yükleme adresi vermedi")
        j = _json(self.http.put(adres, content=veri, headers={"Authorization": f"Bearer {erisim}",
                                                              "Content-Type": "video/mp4"}))
        return f"https://youtube.com/shorts/{j['id']}"

    def kapak_koy(self, video_id: str, jpg: Path, deneme: int = 6, bekle: float = 40.0) -> bool:
        """Shorts kapağı (YouTube video işlendikten sonra kabul eder: birkaç kez dener)."""
        isaret = self.jeton_yolu.with_suffix(".kapak_yok")
        try:
            if time.time() - isaret.stat().st_mtime < 7 * 86400:
                return False       # bu kanal kapak kabul etmiyor (doğrulanmamış): haftada bir tekrar denenir
        except OSError:
            pass
        veri = Path(jpg).read_bytes()
        for i in range(deneme):
            try:
                r = self.http.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                                   params={"videoId": video_id, "uploadType": "media"}, content=veri,
                                   headers={"Authorization": f"Bearer {self._erisim()}", "Content-Type": "image/jpeg"})
                if r.status_code < 300:
                    return True
                if r.status_code == 403:   # kanal doğrulanmamış (telefon doğrulaması gerekir) ya da yetki yok
                    log.warning("YouTube kapak kabul edilmedi (%s kanalı doğrulanmamış). Video kapaksız gitti, sorun yok. "
                                "Özel kapak istersen: youtube.com/verify (telefonla 1 dk). 7 gün tekrar sorulmaz.",
                                self.jeton_yolu.stem)
                    try:
                        isaret.write_text("403", encoding="utf-8")
                    except OSError:
                        pass
                    return False
            except Exception as e:  # noqa: BLE001
                log.debug("kapak denemesi: %r", e)
            time.sleep(bekle * (1 + i))
        return False

    def kanal(self) -> str:
        j = _json(self.http.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                                headers={"Authorization": f"Bearer {self._erisim()}"}))
        it = (j.get("items") or [{}])[0]
        return (it.get("snippet") or {}).get("title", "") or "bağlı"

    def _yorum_istek(self, params: dict) -> dict:
        """Yorumlar: önce kanal izniyle; izin yetmezse (telefon koduyla bağlananlar 'insufficient scopes' alır)
        herkese açık yorumları API anahtarıyla oku (yorum okumak için kanal izni gerekmez)."""
        url = "https://www.googleapis.com/youtube/v3/commentThreads"
        try:
            return _json(self.http.get(url, params=params, headers={"Authorization": f"Bearer {self._erisim()}"}))
        except PaylasimHatasi as e:
            if "insufficient" not in str(e).lower() and "scope" not in str(e).lower():
                raise
            ilk = e
        global _YT_IYI_ANAHTAR
        adaylar = ([_YT_IYI_ANAHTAR] if _YT_IYI_ANAHTAR else []) + [a for a in YT_ANAHTARLAR() if a != _YT_IYI_ANAHTAR]
        son = ilk
        for a in adaylar:
            try:
                j = _json(self.http.get(url, params={**params, "key": a}))
                _YT_IYI_ANAHTAR = a
                return j
            except PaylasimHatasi as e:
                son = e
                m = str(e).lower()
                if ("disabled" in m and "comment" in m) or "could not be found" in m or m.startswith("404"):
                    raise PaylasimHatasi(f"VIDEO_SILINMIS: {e}" if "disabled" not in m else str(e)) from e
        raise PaylasimHatasi(f"{ilk} (API anahtarıyla da okunamadı: {str(son)[:120]})")

    def yorumlar(self, video_id: str, adet: int = 50) -> list[str]:
        j = self._yorum_istek({"part": "snippet", "videoId": video_id, "maxResults": adet,
                               "textFormat": "plainText", "order": "relevance"})
        return [((x.get("snippet") or {}).get("topLevelComment") or {}).get("snippet", {}).get("textDisplay", "")
                for x in j.get("items") or []]

    def yorum_detay(self, video_id: str, adet: int = 50) -> list[dict]:
        j = self._yorum_istek({"part": "snippet,replies", "videoId": video_id, "maxResults": adet,
                               "textFormat": "plainText", "order": "time"})
        out = []
        for x in j.get("items") or []:
            sn = ((x.get("snippet") or {}).get("topLevelComment") or {}).get("snippet", {})
            yan = [_yorum((r.get("snippet") or {}).get("authorDisplayName"), (r.get("snippet") or {}).get("textDisplay"),
                          (r.get("snippet") or {}).get("likeCount"), (r.get("snippet") or {}).get("publishedAt"),
                          r.get("id")) for r in (x.get("replies") or {}).get("comments") or []]
            out.append(_yanitli(_yorum(sn.get("authorDisplayName"), sn.get("textDisplay"), sn.get("likeCount"),
                                       sn.get("publishedAt"), x.get("id")), yan))
        return out

    def yorum_yaz(self, video_id: str, metin: str) -> str:
        """Kendi videomuza kanal olarak yorum (ilk yorum)."""
        j = _json(self.http.post("https://www.googleapis.com/youtube/v3/commentThreads", params={"part": "snippet"},
                                 json={"snippet": {"videoId": video_id,
                                                   "topLevelComment": {"snippet": {"textOriginal": metin[:2000]}}}},
                                 headers={"Authorization": f"Bearer {self._erisim()}"}))
        return str(j.get("id", ""))

    def yorum_cevapla(self, yorum_id: str, metin: str) -> str:
        """YouTube yorumuna kanal olarak cevap (kanal izni gerekir; kalp atmanın API'si yok)."""
        j = _json(self.http.post("https://www.googleapis.com/youtube/v3/comments", params={"part": "snippet"},
                                 json={"snippet": {"parentId": yorum_id, "textOriginal": metin[:2000]}},
                                 headers={"Authorization": f"Bearer {self._erisim()}"}))
        return str(j.get("id", ""))

    def istatistik(self, video_id: str) -> dict:
        j = _json(self.http.get("https://www.googleapis.com/youtube/v3/videos",
                                params={"part": "statistics", "id": video_id},
                                headers={"Authorization": f"Bearer {self._erisim()}"}))
        st = ((j.get("items") or [{}])[0]).get("statistics") or {}
        return {"izlenme": int(st.get("viewCount", 0)), "begeni": int(st.get("likeCount", 0)),
                "yorum": int(st.get("commentCount", 0))}


# ---- Telegram'dan bağlama: Google "cihaz kodu" yöntemi (telefonda google.com/device'a kodu yazarsın) ----
YT_CIHAZ = "https://oauth2.googleapis.com/device/code"
YT_CIHAZ_KAPSAM = "https://www.googleapis.com/auth/youtube"   # cihaz yönteminde izinli YouTube izni


def youtube_cihaz_baslat(istemci_json: Path, http: httpx.Client | None = None) -> dict:
    cid, _ = _istemci(istemci_json)
    h = http or httpx.Client(timeout=30)
    r = h.post(YT_CIHAZ, data={"client_id": cid, "scope": YT_CIHAZ_KAPSAM})
    if r.status_code >= 400:
        hata = r.json().get("error", "") if r.headers.get("content-type", "").startswith("application/json") else ""
        if hata in ("invalid_client", "unauthorized_client"):
            raise PaylasimHatasi("Bu Google anahtar dosyası 'TV ve Sınırlı Giriş Cihazları' türünde değil. "
                                 "Google Cloud'da o türde yeni bir OAuth istemcisi oluşturup JSON'unu gönder.")
        _json(r)
    return r.json()


def youtube_cihaz_bekle(istemci_json: Path, cihaz: dict, jeton_yolu: Path, http: httpx.Client | None = None,
                        uyku=time.sleep) -> str:
    """Kullanıcı telefonda kodu girip izin verene kadar bekler (en fazla kodun süresi kadar)."""
    cid, sec = _istemci(istemci_json)
    h = http or httpx.Client(timeout=30)
    aralik = int(cihaz.get("interval", 5))
    bitis = time.time() + int(cihaz.get("expires_in", 1800))
    while time.time() < bitis:
        uyku(aralik)
        r = h.post(YT_JETON, data={"client_id": cid, "client_secret": sec, "device_code": cihaz["device_code"],
                                   "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        j = r.json()
        if j.get("refresh_token"):
            jeton_yolu.parent.mkdir(parents=True, exist_ok=True)
            jeton_yolu.write_text(json.dumps({"refresh_token": j["refresh_token"]}), encoding="utf-8")
            return "bağlandı"
        hata = j.get("error")
        if hata == "slow_down":
            aralik += 5
        elif hata not in ("authorization_pending", None):
            raise PaylasimHatasi(f"izin verilmedi: {hata}")
    raise PaylasimHatasi("kod süresi doldu, /bagla youtube ile tekrar dene")
