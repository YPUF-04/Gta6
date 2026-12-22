import subprocess
import asyncio

from klipci import kesif
from klipci.uygulama import Uygulama


def _app(tmp_path, monkeypatch):
    monkeypatch.setattr(kesif, "kick_bilgi", lambda ad: {"canli": True, "chatroom_id": 1})
    monkeypatch.setattr(kesif, "yayinda_mi", lambda k: False)
    monkeypatch.setattr(kesif, "youtube_kanal_canli", lambda h: None)
    cfg = {"telegram": {"bot_token": "x"}, "klasor": str(tmp_path / "k"),
           "kanallar": {"twitch": ["xqc"], "yasakli": ["kotu"]}, "altyazi": {"acik": False}}
    return Uygulama(cfg, tmp_path)


def test_ekle_cikar_yasakla(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    run = lambda m: asyncio.run(u._komut(m))
    assert "eklendi" in run("/ekle kick adinross") and "yayında" in run("/ekle kick adinross")
    assert "eklendi" in run("https://www.twitch.tv/KaiCenat")
    assert "değil" in run("/ekle twitch kaicenat")
    assert u._liste("kick") == ["adinross"]
    assert u._liste("twitch") == ["xqc", "kaicenat"]
    assert "çıkarıldı" in run("/cikar twitch xqc")
    assert u._liste("twitch") == ["kaicenat"]
    assert "yasaklandı" in run("/yasakla adinross")
    assert {"kotu", "adinross"} <= u._yasaklar()
    assert "kaldırıldı" in run("/yasak_kaldir adinross")
    liste = run("/liste")
    assert "kaicenat" in liste and "kotu" in liste
    assert "/info_yayinci" in run("/yardim") and "/twitch" in run("/info_yayinci")
    assert run("selam") == ""
    # kalıcı: yeni uygulama aynı listeyi görür
    assert _app(tmp_path, monkeypatch)._liste("twitch") == ["kaicenat"]


def test_isim_hesap_plan_butonlar(tmp_path, monkeypatch):
    import json
    from datetime import datetime
    u = _app(tmp_path, monkeypatch)
    run = lambda m: asyncio.run(u._komut(m))
    assert [h["ad"] for h in u._hesaplar()] == ["TR", "EN"]
    assert "tüm hesaplar" in run("/isim gta6klipleri")
    assert all(h["imza"] == "@gta6klipleri" for h in u._hesaplar())
    assert "EN" in run("/isim en @gta6clips")
    assert {h["ad"]: h["imza"] for h in u._hesaplar()} == {"TR": "@gta6klipleri", "EN": "@gta6clips"}
    cevap, _, _ = asyncio.run(u._buton("hs:EN"))
    assert "kapandı" in cevap and [h["ad"] for h in u._hesaplar()] == ["TR"]
    cevap, _, _ = asyncio.run(u._buton("hs:TR"))
    assert "En az bir" in cevap
    cevap, _, _ = asyncio.run(u._buton("pl:kick"))
    assert "kapandı" in cevap and not u._platform_acik_mi("kick")
    assert "kapandı" in asyncio.run(u._buton("pl:oto"))[0] and not u._oto_acik_mi()
    # stok + plan + paylaştım
    for i in range(3):
        k = u.klasor / "hazir" / "TR" / f"20261119_10000{i}_kai{i}_TR"
        k.mkdir(parents=True)
        (k / "a.mp4").write_bytes(b"x")
        (k / "bilgi.json").write_text(json.dumps({"puan": 5 + i}))
    assert "TR: 3 video" in run("/stok")
    u.plan.plan_yap(datetime.now().date(), ["TR"], 5, datetime.now().replace(hour=0, minute=0))
    assert "kai" in run("/plan")
    hid = u.plan.gun_plani(datetime.now().date())["TR"][0]["hid"]
    asyncio.run(u._buton(f"pd:{hid}"))
    assert (u.klasor / "paylasildi" / "TR" / hid).exists()


def test_paylasim_hatirlatma(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_tiktok_secimi_mi", lambda *a: True)   # bu testte video kanala gelsin
    giden = []

    async def video(yol, aciklama, kid, butonlar=None):
        giden.append(("video", aciklama, butonlar))

    async def html(metin, butonlar=None):
        giden.append(("html", metin, butonlar))

    u.bot.video_gonder, u.bot.html = video, html
    k = u.klasor / "hazir" / "TR" / "20261119_100000_kai_TR"
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "aciklama.json").write_text(json.dumps({"instagram": "Kai <3 #gta6", "tiktok": "t", "youtube_baslik": "y #shorts",
                                                 "youtube_aciklama": "d"}))
    ok = asyncio.run(u._paylasim_hatirlat("TR", {"hid": k.name, "saat": "14:37"}))
    assert ok and giden[0][0] == "video" and "tt:" in giden[0][2][0][0]["callback_data"]
    assert "pd:" in giden[0][2][1][0]["callback_data"]
    assert "<code>Kai &lt;3 #gta6</code>" in giden[1][1] and "YouTube" in giden[1][1]


def test_sinir(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    run = lambda m: asyncio.run(u._komut(m))
    assert u._ust_sinir() == 8 and u._sinir() == 6      # az yayınla başlar
    assert "30" in run("/sinir 30") and u._ust_sinir() == 30 and u._sinir() == 6
    assert "1 ile 100" in run("/sinir 500")
    assert "Sayı" in run("/sinir çok")
    assert "30" in run("/sinir")
    assert "4" in run("/sinir 4") and u._sinir() == 4


def test_kolay_komutlar_ve_dil_yonlendirme(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    run = lambda m: asyncio.run(u._komut(m))
    out = run("/twitch kaicenat jynxzi")
    assert out.count("eklendi") == 2 and {"kaicenat", "jynxzi"} <= set(u._liste("twitch"))
    assert "eklendi" in run("/kick adinross") and "adinross" in u._liste("kick")
    assert "Örnek" in run("/youtube")
    assert [h["ad"] for h in u._hedef_hesaplar("tr")] == ["TR"]
    assert [h["ad"] for h in u._hedef_hesaplar("en")] == ["EN"]
    assert [h["ad"] for h in u._hedef_hesaplar("es")] == ["EN"]   # yabancı: İngilizce hesaba, İngilizceye çevrilerek
    asyncio.run(u._buton("hs:EN"))
    assert [h["ad"] for h in u._hedef_hesaplar("en")] == ["TR"]   # tek hesap açıksa her şey ona


def test_dil_kotasi(tmp_path, monkeypatch):
    from klipci.kesif import Kanal
    u = _app(tmp_path, monkeypatch)
    bulunan = [(Kanal("twitch", f"en{i}", dil="en"), 50000 - i) for i in range(10)] + \
              [(Kanal("twitch", "tr_buyuk", dil="tr"), 4000), (Kanal("twitch", "tr_kucuk", dil="tr"), 100)]

    async def tara(adet):
        return bulunan
    u._tara = tara
    sira = [k.ad for k, _ in asyncio.run(u._adaylar_oto(20))]
    assert sira[:2] == ["tr_buyuk", "tr_kucuk"] and "en0" in sira


def test_meme_uret(tmp_path, monkeypatch):
    import shutil
    import subprocess
    u = _app(tmp_path, monkeypatch)
    (u.klasor / "ham").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30", "-f", "lavfi",
                    "-i", "sine", "-t", "4", "-c:v", "libx264", "-c:a", "aac", str(u.klasor / "ham" / "a.mp4")],
                   check=True)
    gonderilen = []

    async def gonder(k):
        gonderilen.append(k)
        return True
    u._gonder = gonder
    n = asyncio.run(u.meme_uret(1))
    assert n == 2 and len(gonderilen) == 2   # TR + EN
    assert all(list(k.glob("*.mp4")) and (k / "aciklama.json").exists() for k in gonderilen)
    assert "#gta6 #meme" in (gonderilen[0] / "aciklama.json").read_text()
    shutil.rmtree(u.klasor / "ham")
    assert asyncio.run(u.meme_uret(1)) == 0


def test_dil_filtresi(tmp_path, monkeypatch):
    from klipci.kesif import Kanal
    u = _app(tmp_path, monkeypatch)
    bulunan = [(Kanal("kick", "coringa", dil="pt"), 40000), (Kanal("kick", "xqc", dil="en"), 17000),
               (Kanal("kick", "tepki", dil="tr"), 6500), (Kanal("youtube", "abc", dil=""), 9000),
               (Kanal("kick", "3mr", dil="ar"), 30000)]

    async def tara(adet):
        return bulunan
    u._tara = tara
    # Arapça hiç alınmaz; diğer diller alınır (İngilizce hesaba, İngilizceye çevrilerek)
    assert sorted(k.ad for k, _ in asyncio.run(u._adaylar_oto(20))) == ["abc", "coringa", "tepki", "xqc"]
    u._yabanciya_ekle("kick:coringa")
    assert "coringa" not in [k.ad for k, _ in asyncio.run(u._adaylar_oto(20))]


def test_sayfa_ayarlari(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    run = lambda m: asyncio.run(u._komut(m))
    h = u._hesaplar()[0]
    assert u._sayfa(h)["ust"] == "GTA 6'NIN EN İYİ ANLARI" and not u._sayfa(h)["profil"]
    assert "Sayfa adı" in run("/ad GTA 6 Anları")
    assert "Üst başlık" in run("/ustyazi en GTA 6 CLIPS THAT MADE MY DAY")
    tr, en = u._hesaplar()
    assert u._sayfa(tr)["ad"] == "GTA 6 Anları" and u._sayfa(en)["ust"] == "GTA 6 CLIPS THAT MADE MY DAY"
    assert "kaydedildi" in asyncio.run(u._profil_kaydet(b"\xff\xd8jpeg"))
    assert u._sayfa(tr)["profil"]


def test_klip_suresi(tmp_path, monkeypatch):
    from klipci.spike import Spike
    u = _app(tmp_path, monkeypatch)
    s = Spike(zaman=1000.0, tetik=1010.0, puan=80, taban=10)
    bas, bit = u._klip_araligi(s)
    assert bas == 1000 - 18 and bit == 1010 + 8      # sabit süre yok: olay + ilk tepki
    u.cfg["klip"] = {"once_sn": 22, "hedef_sure_sn": 50}   # eski ayar dosyası
    bas, bit = u._klip_araligi(s)
    assert bit - bas == 36


def test_info(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    m = asyncio.run(u._komut("/info"))
    for k in ("/durum", "/dene", "/guncelle", "/info_hesap", "/info_video", "/info_yayinci", "/info_ayar"):
        assert k in m
    hepsi = m + "".join(asyncio.run(u._komut(f"/info_{b}")) for b in ("hesap", "video", "yayinci", "ayar", "program"))
    for k in ("/twitch", "/kick", "/youtube", "/isim", "/gunluk", "/sesanahtar", "/ytanahtar", "/oylar", "/arena"):
        assert k in hepsi
    for b in ("", "_hesap", "_video", "_yayinci", "_ayar", "_program", "_hepsi"):
        assert len(asyncio.run(u._komut(f"/info{b}"))) < 4000   # Telegram mesaj sınırı


def test_ayni_klip_iki_kez_gitmez(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)
    u.bot.chat_id = "42"
    giden = []

    async def video(yol, aciklama, kid, butonlar=None):
        await asyncio.sleep(0.05)
        giden.append(kid)
    u.bot.video_gonder = video
    k = u.klasor / "bekleyen" / "20261120_120000_kai_EN"
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "bilgi.json").write_text(json.dumps({"puan": 5}))

    async def iki_kez():
        await asyncio.gather(u._gonder(k), u._gonder(k))
    asyncio.run(iki_kez())
    asyncio.run(u._gonder(k))
    assert giden == ["20261120_120000_kai_EN"]


def test_ad_anahtar():
    from klipci.kesif import Kanal
    from klipci.uygulama import _ad_anahtar
    assert _ad_anahtar(Kanal("kick", "xqc", "xQc")) == _ad_anahtar(Kanal("twitch", "xqc"))


def test_sira(tmp_path, monkeypatch):
    from klipci.kesif import Kanal
    from klipci.uygulama import Is
    u = _app(tmp_path, monkeypatch)
    assert "hazırlanan klip yok" in asyncio.run(u._komut("/sira"))
    k = Kanal("twitch", "kaicenat", "KaiCenat")
    u._asama("t1", "⏳ sırada", k)
    m = asyncio.run(u._komut("/sira"))
    assert "KaiCenat (twitch) — ⏳ sırada" in m
    u._asama("t1", None)
    assert "yok" in asyncio.run(u._komut("/sira"))
    i = Is(k, None, tmp_path / "x.mp4", 1.0, 50.0, [], True, 22.0, "t9")
    assert i.an == 22.0 and i.takip == "t9"


def test_kalite_suzgeci(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    run = lambda m: asyncio.run(u._komut(m))
    assert "yapay zekâ" in u._kalite_eler(9.0, 2)
    assert u._kalite_eler(6.5, None) != "" and u._kalite_eler(7.4, None) == ""   # varsayılan en az 7
    assert "8" in run("/kalite 8") and u._kalite_eler(7.4, None) != ""
    assert "1 ile 10" in run("/kalite 50")
    assert "8" in run("/kalite")


def test_kalite_puani():
    from klipci import kesif
    from klipci.spike import Spike
    from klipci.uygulama import Is, Uygulama
    komik = [(20 + i * 0.3, f"u{i}", "KEKW" if i % 4 else "clip it") for i in range(40)]
    s = Spike(0, 0, 80, 10)
    iyi = Is(kesif.Kanal("twitch", "x"), s, None, 0, 30, komik, True, 20.0, "x")
    p, neden = Uygulama.kalite_puani(iyi, 12.0, 2.8, False, 0.0, True)
    assert p >= 7.5 and "gül" in neden
    sakin = Is(kesif.Kanal("twitch", "x"), s, None, 0, 30, [(20 + i, "u", "selam") for i in range(20)], True,
               20.0, "x")
    assert Uygulama.kalite_puani(sakin, 3.0, 1.0, False, 0.0, True)[0] < 4


def test_durum_kanal_listesi(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    m = asyncio.run(u._komut("/durum"))
    assert "{kanal}" not in m and "şu an açık yayın yok" in m


def test_gecikme_klibi_kaydirir(tmp_path, monkeypatch):
    from klipci import kesif
    from klipci.spike import Spike
    u = _app(tmp_path, monkeypatch)
    s = Spike(zaman=1000.0, tetik=1010.0, puan=80, taban=10)
    assert u._gecikme(kesif.Kanal("kick", "x")) == 10
    bas, bit = u._klip_araligi(s, 10)
    assert bas == 1000 - 18 + 10 and bit == 1010 + 8 + 10


def test_bildirimler_varsayilan_kapali(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    giden = []

    async def yakala(m, **k):
        giden.append(m)
    u.bot.mesaj = yakala
    asyncio.run(u._bildir("▶ açıldı"))
    assert giden == []
    assert "açıldı" in asyncio.run(u._komut("/bildirim ac"))
    asyncio.run(u._bildir("▶ açıldı"))
    assert giden == ["▶ açıldı"]
    assert "kapandı" in asyncio.run(u._komut("/bildirim kapat"))



def test_hemen_paylas_begendim_ve_ozet(tmp_path, monkeypatch):
    import json
    from datetime import datetime
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_tiktok_secimi_mi", lambda *a: True)   # bu testte video kanala gelsin
    giden = []

    async def video(yol, aciklama, kid, butonlar=None):
        giden.append(aciklama)

    async def html(metin, butonlar=None):
        pass
    u.bot.video_gonder, u.bot.html = video, html
    kid = "20261121_100000_kai_TR"
    k = u.klasor / "bekleyen" / kid
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "aciklama.json").write_text(json.dumps({"instagram": "x", "tiktok": "t"}))
    cevap, _, klavye = asyncio.run(u._buton(f"bg:{kid}"))
    assert "Not aldım" in cevap and klavye[0][0]["callback_data"].startswith("hp:")
    async def hp():
        c = await u._buton(f"hp:{kid}")
        await asyncio.gather(*list(u._arka))   # arka plandaki yükleme bitsin
        return c
    cevap, _, _ = asyncio.run(hp())
    assert "Paylaşılıyor" in cevap and giden and (u.klasor / "hazir" / "TR" / kid).exists()
    asyncio.run(u._buton(f"tt:{kid}"))
    ozet = u._paylasim_ozeti(datetime.now().date(), "Bugün")
    assert "kai [TR]" in ozet and "🎵✅" in ozet
    assert u._aralik() == 5 and u._gunluk() == 6       # sabit saat düzeni: günde 6
    assert "BotFather" in asyncio.run(u._komut("/ikinci_bot"))



def test_once_sira_sonra_hemen_paylas(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)

    async def video(*a, **k):
        pass

    async def html(*a, **k):
        pass
    u.bot.video_gonder, u.bot.html = video, html
    kid = "20261121_110000_kai_EN"
    k = u.klasor / "bekleyen" / kid
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "aciklama.json").write_text(json.dumps({"instagram": "x"}))
    assert "Sıraya eklendi" in asyncio.run(u._onay(kid))        # önce ✅ sıraya
    async def hp():
        c = await u._buton(f"hp:{kid}")              # sonra 📤 hemen paylaş: bulmalı
        await asyncio.gather(*list(u._arka))
        return c
    cevap, _, _ = asyncio.run(hp())
    assert "Paylaşılıyor" in cevap
    try:
        asyncio.run(u._onay("20261121_000000_yok_EN"))
        assert False
    except RuntimeError as e:
        assert "artık yok" in str(e)


def test_meta_engellenince_bekler(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    cagri = []
    monkeypatch.setattr(u, "_ig_paylas", lambda h, *a: (cagri.append("ig"), {"instagram": "HATA: 400: API access blocked."})[1])
    monkeypatch.setattr(u, "_fb_paylas", lambda h, *a: {"facebook": "HATA: 400: API access blocked."} if h.get("facebook_token") else {})
    monkeypatch.setattr(u, "_yt_paylas", lambda h, *a: {"youtube": "https://youtube.com/shorts/x"})
    s = u._otomatik_paylas("EN", tmp_path / "a.mp4", {})
    assert "engelledi" in s["instagram"] and s["youtube"].startswith("https")
    assert u._durum_oku()["meta_engel"] > 0
    monkeypatch.setattr(u, "_ig_paylas", lambda h, *a: (cagri.append("ig2"), {"instagram": "x"} if h.get("instagram_token") else {})[1])
    s2 = u._otomatik_paylas("EN", tmp_path / "a.mp4", {})
    assert "instagram" not in s2 and s2["youtube"].startswith("https")   # 12 saat Meta denenmez, YouTube devam
    assert "sıfırlandı" in asyncio.run(u._komut("/meta_tekrar"))


def test_paylasilamayan_tekrar_denenir_ve_anlik(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)
    kid = "20261122_200000_kai_EN"
    k = u.klasor / "hazir" / "EN" / kid
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "aciklama.json").write_text(json.dumps({"instagram": "x"}))
    u._tekrar_ekle(kid, "EN", "instagram")
    giden = []

    async def mesaj(m, **kw):
        giden.append(m)
    u.bot.mesaj = mesaj
    monkeypatch.setattr(u, "_ig_paylas", lambda h, hs, mp4, pm: {"instagram": "HATA: 400: API access blocked."})
    assert asyncio.run(u._tekrar_dene()) == 0 and u._durum_oku()["tekrar"][0]["deneme"] == 1
    assert asyncio.run(u._tekrar_dene()) == 0          # Meta engelli: denenmez, bekler
    d = u._durum_oku(); d.pop("meta_engel"); u._durum_yaz(d)
    monkeypatch.setattr(u, "_ig_paylas", lambda h, hs, mp4, pm: {"instagram": "https://instagram.com/reel/x"})
    assert asyncio.run(u._tekrar_dene()) == 1 and not u._durum_oku()["tekrar"]
    assert "♻️" in giden[-1]
    # anlık paylaşım: 8.5+ hemen, 45 dk içinde ikincisi sıraya
    cagri = []

    async def hp(h):
        cagri.append(h)
    u._hemen_paylas = hp
    u.cfg["sabit_saatler"] = False     # anında paylaşım sadece sabit saat düzeni kapalıyken

    async def calis():
        a = u._anlik_paylas_mi("x1_EN", "EN", 9.1)
        b = u._anlik_paylas_mi("x2_EN", "EN", 9.3)
        c = u._anlik_paylas_mi("x3_TR", "TR", 7.9)
        await asyncio.gather(*list(u._arka))
        return a, b, c
    assert asyncio.run(calis()) == (True, False, False) and cagri == ["x1_EN"]


def test_anlik_paylasim_bekleyendeki_klibi_bulur(tmp_path, monkeypatch):
    """8.5+ klip onaysız 'bekleyen'deyken anında paylaşılınca dosya bulunmalı (önceden 'kayıp' sayılıyordu)."""
    import json
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_tiktok_secimi_mi", lambda *a: True)   # bu testte video kanala gelsin
    kid = "20261122_210000_kai_EN"
    k = u.klasor / "bekleyen" / kid
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "aciklama.json").write_text(json.dumps({"instagram": "x", "tiktok": "t"}))
    giden = []

    async def video(yol, aciklama, kid_, butonlar=None):
        giden.append(yol)

    async def html(*a, **kw):
        pass
    u.bot.video_gonder, u.bot.html = video, html
    assert "Paylaşılıyor" in asyncio.run(u._hemen_paylas(kid))
    assert giden and (u.klasor / "hazir" / "EN" / kid).exists()
    assert u.plan.bul(kid)[2]["durum"] == "gonderildi"



def test_gunluk_platform_siniri(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    cagri = []
    monkeypatch.setattr(u, "_ig_paylas", lambda h, *a: (cagri.append(bool(h.get("instagram_token"))),
                                                         {"instagram": "https://instagram.com/reel/x"}
                                                         if h.get("instagram_token") else {})[1])
    monkeypatch.setattr(u, "_fb_paylas", lambda h, *a: {})
    monkeypatch.setattr(u, "_yt_paylas", lambda h, *a: {})
    d = u._durum_oku()
    d["ig_token"] = {"EN": "T"}
    u._durum_yaz(d)
    sonuc = [u._otomatik_paylas("EN", tmp_path / "a.mp4", {}) for _ in range(16)]
    assert cagri == [True] * 15 + [False]               # günde en fazla 15 Instagram
    assert sonuc[15]["instagram"].startswith("SINIR")



def test_sabit_saatler_ve_platformlar(tmp_path, monkeypatch):
    from datetime import date, datetime
    u = _app(tmp_path, monkeypatch)
    sabit = u._sabit_saatler()
    assert len(sabit["TR"]) == 6 and len(sabit["EN"]) == 6      # her hesapta günde 6, hepsi 4 platforma
    ig = sum("instagram" in pl for _, pl in sabit["TR"])
    yt = sum("youtube" in pl for _, pl in sabit["EN"])
    assert ig == 6 and yt == 6
    g = u.plan.plan_yap(date(2026, 11, 23), ["TR", "EN"], 10, datetime(2026, 11, 23, 0, 0), 5, True, sabit)
    assert [i["saat"] for i in g["TR"]][:3] == ["10:00", "14:00", "16:00"]
    assert g["TR"][2]["platformlar"] == ["instagram", "facebook", "threads", "youtube"]
    assert "02:00" in [i["saat"] for i in g["EN"]]
    # bu saatte sadece Facebook: Instagram'a gitmemeli
    cagri = []
    monkeypatch.setattr(u, "_ig_paylas", lambda h, *a: (cagri.append("ig"), {})[1] if h.get("instagram_token") else {})
    monkeypatch.setattr(u, "_fb_paylas", lambda h, *a: {})
    monkeypatch.setattr(u, "_yt_paylas", lambda h, *a: {})
    d = u._durum_oku(); d["ig_token"] = {"TR": "T"}; u._durum_yaz(d)
    u._otomatik_paylas("TR", tmp_path / "a.mp4", {}, ["facebook"])
    assert cagri == []
    assert "TR" in asyncio.run(u._komut("/saatler"))


def test_bayildim_ogrenir_ve_one_alir(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)
    for i, (y, puan) in enumerate((("kai", 7.2), ("xqc", 8.4))):
        kid = f"20261123_10000{i}_{y}_EN"
        k = u.klasor / "bekleyen" / kid
        k.mkdir(parents=True)
        (k / "a.mp4").write_bytes(b"x")
        (k / "bilgi.json").write_text(json.dumps({"puan": puan, "surum": "t", "sure": 30}))
        u.ogrenci.puanla(kid, y, {"chat": 0.9, "tepki": 0.8, "ses": 0.7, "aksiyon": 0.2, "konusma": 0.3, "yuz": 0.0,
                                  "yz": 0.5})
    giden = []

    async def mesaj(m, **k):
        giden.append(m)
    u.bot.mesaj = mesaj
    assert u._en_iyi_aday("EN").endswith("xqc_EN")
    cevap, _, _ = asyncio.run(u._buton("by:20261123_100000_kai_EN"))
    assert "Anladım" in cevap and "coşkusu" in cevap
    assert u._en_iyi_aday("EN").endswith("kai_EN")          # 😍 bastığın ilk gider
    assert u._durum_oku()["favori"]["kai"] == 1
    baslik = u._baslik_metni({"puan": 9.0, "yayinci": "Kai", "platform": "twitch", "hesap": "EN",
                              "neden": "izleyiciler güldü"}, "x", "h")
    assert baslik.startswith("★★★★½") and "🔥 Çok iyi" in baslik


def test_sade_mod(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    b = {"puan": 7.4, "yayinci": "Kai", "platform": "twitch", "hesap": "EN", "neden": "izleyiciler güldü"}
    assert "Kai" in u._baslik_metni(b, "açıklama", "h")
    assert "Sade" in asyncio.run(u._komut("/sade"))
    assert u._baslik_metni(b, "açıklama", "h") == "★★★½☆  7.4/10"
    asyncio.run(u._komut("/detay"))
    assert "Kai" in u._baslik_metni(b, "açıklama", "h")


def test_part_serisi_numarasi(tmp_path, monkeypatch):
    import time
    u = _app(tmp_path, monkeypatch)
    pm = {"instagram": "“Abi bu ne”\nGünün anı\n\nPart 2 gelsin mi? 👇", "tiktok": "x", "youtube_baslik": "Abi | GTA 6",
          "youtube_aciklama": "y"}
    assert u._part_metni("EN", "20261128_100000_eray_EN", pm) == pm           # ilk klip: değişmez
    u.performans.kaydet("20261128_090000_eray_EN", "EN", "eray", {"youtube": "a"})
    u.performans.kaydet("20261128_080000_kai_EN", "EN", "kai", {"youtube": "b"})
    yeni = u._part_metni("EN", "20261128_100000_eray_EN", pm)
    assert yeni["instagram"].startswith("Part 2 🎬") and yeni["youtube_baslik"].startswith("Part 2:")
    assert "Part 3" in yeni["instagram"] and "Part 2 gelsin" not in yeni["instagram"]
    assert time.time()


def test_duello_oy_sayimi_ve_video(tmp_path):
    import subprocess
    from klipci.duello import duello_video, oy_say
    assert oy_say(["1", "1 😂", "ikinci", "2", "bence 1", "First!"]) == (3, 2)
    vs = []
    for i in range(2):
        v = tmp_path / f"k{i}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=540x960:rate=30:d=8",
                        "-f", "lavfi", "-i", "sine=d=8", "-shortest", str(v)], check=True)
        vs.append(v)
    out = duello_video(vs[0], 4, vs[1], 4, tmp_path / "d.mp4", "tr", ("Eray", "Kai"), parca=4, son_sn=1.5)
    from klipci.kayit import sure_olc
    assert 9 <= sure_olc(out) <= 10.5


def test_izleyici_klip_ayiklama():
    from klipci.izleyici_klip import harici_puan, kick_ayikla, twitch_ayikla
    k = kick_ayikla({"clips": [{"id": "clip_1", "title": "LMAO", "clip_url": "https://clips.kick.com/a/playlist.m3u8",
                                "views": 900, "duration": 30, "channel": {"slug": "eray", "username": "Eray"},
                                "category": {"name": "Grand Theft Auto VI"}}, {"id": "x"}]})
    assert len(k) == 1 and k[0]["kanal_ad"] == "eray" and k[0]["izlenme"] == 900
    t = twitch_ayikla({"data": {"game": {"clips": {"edges": [{"node": {
        "slug": "Abc", "title": "t", "viewCount": 5000, "durationSeconds": 28, "language": "en",
        "broadcaster": {"login": "KaiCenat", "displayName": "Kai Cenat"}}}]}}}})
    assert t[0]["kanal_ad"] == "kaicenat" and t[0]["dil"] == "en"
    assert harici_puan(150, "twitch") == 7.2 and harici_puan(150000, "twitch") == 9.5


def test_uretim_kapatma(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)
    assert "✅ açık — SARKAÇ" in u._uretim_komutu("")
    assert "❌ kapalı — SARKAÇ" in u._uretim_komutu("kapat sarkac")
    assert not u._uretim_acik("sarkac") and u._uretim_acik("merge")
    k = u.klasor / "bekleyen" / "20261128_100000_sarkac_EN"
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "bilgi.json").write_text(json.dumps({"puan": 9.9, "yayinci": "sarkac", "surum": "x", "sure": 40}))
    assert u._en_iyi_aday("EN") == ""                 # kapalı tür stoktan da paylaşılmaz
    u._uretim_komutu("kapat hepsi")
    assert not any(u._uretim_acik(t) for t in ("merge", "sekme", "meme", "duello"))
    u._uretim_komutu("ac hepsi")
    assert u._uretim_acik("sarkac")


def test_anlik_sabit_saatte_cok_yuksek_puan(tmp_path, monkeypatch):
    import asyncio
    from datetime import datetime
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_tam_otomatik", lambda: True)
    monkeypatch.setattr(u, "_sabit_saatler", lambda: {"EN": [("23:59", ["instagram"])]})
    cagri = []

    async def sahte(hid):
        cagri.append(hid)
    monkeypatch.setattr(u, "_hemen_paylas", sahte)
    u.plan.plan_yap(datetime.now().date(), ["EN"], 1, datetime.now().replace(hour=0, minute=0), otomatik=True,
                    sabit={"EN": [("23:59", ["instagram"])]})

    async def calis():
        assert not u._anlik_paylas_mi("a_EN", "EN", 8.9)         # sabit düzende 9.3 altı bekler
        assert u._anlik_paylas_mi("b_EN", "EN", 9.5)             # viral: hemen
        await asyncio.sleep(0)
    asyncio.run(calis())
    it = u.plan.gun_plani(datetime.now().date())["EN"][0]
    assert it["durum"] == "anlik"                                # bugünün sonraki saati onun yerine sayıldı


def test_youtube_kota_baglanti_sanilmaz(tmp_path, monkeypatch):
    from klipci import paylas
    u = _app(tmp_path, monkeypatch)

    class Sahte:
        def __init__(self, *a, **k):
            pass

        def bagli_mi(self):
            return True

        def _erisim(self):
            return "tok"

        def yukle(self, *a, **k):
            raise paylas.PaylasimHatasi("403 uploadLimitExceeded: The user has exceeded the number of videos")
    monkeypatch.setattr(paylas, "YouTube", Sahte)
    r = u._yt_paylas({"youtube": True}, "TR", tmp_path / "a.mp4", {})
    d = u._durum_oku()
    assert r["youtube"].startswith("HATA") and not d.get("yt_uyari") and d.get("yt_kota_uyari", {}).get("TR")

    class Dusmus(Sahte):
        def _erisim(self):
            raise paylas.PaylasimHatasi("invalid_grant: Token has been expired or revoked")

        def yukle(self, *a, **k):
            raise paylas.PaylasimHatasi("invalid_grant: Token has been expired or revoked")
    monkeypatch.setattr(paylas, "YouTube", Dusmus)
    d["yt_sayac"] = {}
    u._durum_yaz(d)
    u._yt_paylas({"youtube": True}, "EN", tmp_path / "a.mp4", {})
    assert u._durum_oku().get("yt_uyari", {}).get("EN")


def test_arena_isinma_ve_saatler(tmp_path, monkeypatch):
    import json
    from datetime import date, timedelta
    u = _app(tmp_path, monkeypatch)
    assert "ARENA1" not in u._sabit_saatler()                     # bağlı değilse saat yok
    d = u._durum_oku(); d["ig_token"] = {"ARENA1": "T"}; u._durum_yaz(d)
    sabit = u._sabit_saatler()
    assert [s for s, _ in sabit["ARENA1"]] == ["02:00", "05:00", "14:30", "17:30", "20:00", "23:00"]   # her gün 6
    assert all("youtube" in pl for _, pl in sabit["ARENA1"])
    for gun_once, beklenen in ((3, 6), (8, 6)):
        d = u._durum_oku(); d["arena_baslangic"]["ARENA1"] = (date.today() - timedelta(days=gun_once)).isoformat()
        u._durum_yaz(d)
        assert u._arena_gunluk_adet("ARENA1") == beklenen
    # arena videosu paylaşım sırasında bulunur (adı hesapla biter)
    k = u.klasor / "bekleyen" / "20261201_090000_arena0_ARENA1"
    k.mkdir(parents=True)
    (k / "v.mp4").write_bytes(b"0")
    (k / "bilgi.json").write_text(json.dumps({"puan": 8.8, "surum": "x", "sure": 40, "tur": "arena"}))
    assert u._en_iyi_aday("ARENA1") == k.name
    assert u._en_iyi_aday("EN") != k.name


def test_arena_turkce_hesaplar(tmp_path, monkeypatch):
    from klipci import arena_ciz as ac
    from klipci.arena import istek_bul
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku(); d["ig_token"] = {"ARENA4": "T", "ARENA2": "T"}; u._durum_yaz(d)
    h = {x["ad"]: x for x in u._hesaplar(arena=True)}
    assert h["ARENA4"]["dil"] == "tr" and h["ARENA4"]["arena"] == "top" and h["ARENA2"]["dil"] == "en"
    assert "ARENA4" in u._sabit_saatler()
    ac.DIL = "tr"
    try:
        assert ac._t("WHO WILL WIN?") == "KİM KAZANIR?" and ac._t("SWORD WINS!") == "KILIÇ KAZANDI!"
        assert ac.baslik("SPIDER-MAN") == "Spider-Man" and ac.baslik("SWORD") == "Kılıç"
    finally:
        ac.DIL = "en"
    assert ac._t("WHO WILL WIN?") == "WHO WILL WIN?"
    assert istek_bul(["kılıç vs balta olsun"], "top")[0][:2] == ("axe", "sword")


def test_telegramdan_poz_resmi(tmp_path, monkeypatch):
    import cv2
    import numpy as np
    from klipci import arena_resim_uret as aru
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(aru, "KLASOR", tmp_path / "ar")
    import klipci.arena_resim_ekle as are
    monkeypatch.setattr(are, "KLASOR", tmp_path / "ar")
    im = np.full((400, 300, 3), 128, np.uint8)
    cv2.circle(im, (150, 200), 90, (30, 60, 200), -1)
    ok, buf = cv2.imencode(".jpg", im)
    cevap = asyncio.run(u._foto_geldi(buf.tobytes(), "/resim bodybuilder saldiri"))
    assert "kaydedildi" in cevap and (tmp_path / "ar" / "bodybuilder_saldiri.png").exists()
    assert "olmalı" in asyncio.run(u._foto_geldi(buf.tobytes(), "/resim bodybuilder uçan"))


def test_hikaye_kafa_karakter_ve_sayac():
    import json
    from klipci import hikaye_kafa as hk
    spr = hk.karakter_sprite(json.dumps({"govde": [20, 20, 20], "yaka": "takim", "biyik": True}), "sinsi", "acik", False)
    assert spr.shape == (1300, 900, 4) and spr[:, :, 3].max() == 255
    assert hk._sayac_metni("1.000.000 ₺", 1.0) == "1.000.000 ₺" and hk._sayac_metni("100 ₺", 0.0) == "0 ₺"
    assert hk.arka_plan("ofis").shape == (1920, 1080, 3)


def _alti_mod(u):
    """Eski 'günde 6 PART' modu (varsayılan artık günde 1)."""
    d = u._durum_oku()
    d.update(hikaye_azalt_v1=True, hikaye_n=6, hikaye_max=9)
    u._durum_yaz(d)


def test_hikaye_hesabi_sira_ve_saat(tmp_path, monkeypatch):
    from klipci import hikaye
    u = _app(tmp_path, monkeypatch)
    _alti_mod(u)
    d = u._durum_oku(); d["ig_token"] = {"HIKAYE_TR": "T"}; u._durum_yaz(d)
    h = {x["ad"]: x for x in u._hesaplar(arena=True)}
    assert h["HIKAYE_TR"]["arena"] == "hikaye" and h["HIKAYE_TR"]["dil"] == "tr"
    assert len(u._sabit_saatler()["HIKAYE_TR"]) == 6          # 6 dizi aynı anda: günde 6 bölüm
    yapilan = []

    def sahte(hid, bolum, cikti, dil, *_a, **_k):
        yapilan.append((hid, bolum, dil))
        cikti.write_bytes(b"0")
        return {"yol": cikti, "sure": 60.0, "baslik": "SON 100 LİRA", "bolum": int(str(bolum)[0]), "soru": "?", "a": "x", "b": "y"}
    monkeypatch.setattr(hikaye, "bolum_video", sahte)
    gonder = []

    async def g(k):
        gonder.append(k)
        return True
    monkeypatch.setattr(u, "_gonder", g)
    monkeypatch.setattr(u, "_hikaye_dizisi", lambda: "son_yuz_lira")
    mesaj = []

    async def m(x, *a, **k):
        mesaj.append(x)
    monkeypatch.setattr(u.bot, "mesaj", m)
    assert asyncio.run(u.hikaye_uret()) == 1 and yapilan == [("son_yuz_lira", "1", "tr")]
    assert u._durum_oku()["hikaye_sira"]["HIKAYE_TR"]["bolum"] == "1"
    assert list(gonder[0].glob("*_HIKAYE_TR.mp4")) or gonder[0].name.endswith("HIKAYE_TR")
    assert asyncio.run(u.hikaye_uret()) == 0 and "2. bölümü henüz yazılmadı" in mesaj[0]


def test_seslendirme_isleme():
    import numpy as np
    from klipci import hikaye
    assert hikaye.cumlelere_bol("Para 1.000.000 lira. Ne yapmalı? Bekle...") == ["Para 1.000.000 lira.", "Ne yapmalı?", "Bekle..."]
    x = (np.sin(np.arange(48000) / 48000 * 2 * np.pi * 220) * 0.3).astype(np.float32)
    y = hikaye.ses_guzellestir(x)
    assert len(y) >= len(x) * 0.9 and np.isfinite(y).all()
    z, kirp = hikaye._sessizligi_kirp(np.concatenate([np.zeros(24000, np.float32), x]))
    assert 0.4 < kirp < 0.5


def test_gemini_sesi_ve_yedek(tmp_path, monkeypatch):
    import base64
    import httpx
    import numpy as np
    from klipci import hikaye
    pcm = (np.sin(np.arange(24000) / 24000 * 2 * np.pi * 200) * 8000).astype(np.int16).tobytes()
    istekler = []

    import json as _j

    def sahte_post(url, params=None, json=None, timeout=None):
        istekler.append((url, _j.dumps(json)))
        if "3.8-flash-tts" in url:                       # ilk model: bugünkü kota bitmiş
            return httpx.Response(429, text='{"error": "quotaId GenerateRequestsPerDayPerProjectPerModel"}')
        if "3.8-flash-lite" in url:
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"inlineData": {
                "mimeType": "audio/L16;codec=pcm;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]})
        return httpx.Response(404, text="yok")
    monkeypatch.setattr(httpx, "post", sahte_post)
    monkeypatch.setenv("GEMINI_API_KEY", "x" * 30)
    monkeypatch.setattr(hikaye, "GEMINI_ONBELLEK", tmp_path / "onb")
    hikaye._GEMINI_DURUM.update(model=None, bicim=None, kapali=False, biten={})
    x = hikaye._gemini_cumle("Kapı çaldı.", "korku", None)
    assert x is not None and 40000 < len(x) < 56000 and "tension" in istekler[-1][1]
    assert hikaye._GEMINI_DURUM["model"] == "gemini-3.8-flash-lite-tts"
    assert '"speechMetadata"' in istekler[-1][1]                 # yeni istek biçimi
    n = len(istekler)
    assert hikaye._gemini_cumle("Kapı çaldı.", "korku", None) is not None and len(istekler) == n   # önbellek
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=1", "-ar", "24000", str(wav)], check=True)
    assert 40000 < len(hikaye._gemini_coz(wav.read_bytes())) < 56000
    kel = hikaye._tahmini_kelimeler("Kapı yavaşça çaldı.", 2.0)
    assert [k for _, _, k in kel] == ["Kapı", "yavaşça", "çaldı"] and kel[-1][1] <= 2.0

    def hata(*a, **k):
        return httpx.Response(403, json={"error": "yok"})
    monkeypatch.setattr(httpx, "post", hata)
    hikaye._GEMINI_DURUM.update(model=None, bicim=None, kapali=False, biten={})
    assert hikaye._gemini_cumle("Merhaba.", "normal", None) is None and hikaye._GEMINI_DURUM["kapali"]
    assert "anahtar" in hikaye._GEMINI_DURUM["hata"] and not hikaye.gemini_acik()
    hikaye._GEMINI_DURUM.update(model=None, bicim=None, kapali=False, biten={}, hata="")


def test_disk_temizle_ve_bul(tmp_path, monkeypatch):
    import json
    import os
    import time
    u = _app(tmp_path, monkeypatch)
    eski = time.time() - 2 * 86400

    def klip(yol, yas=eski):
        yol.mkdir(parents=True)
        (yol / "v.mp4").write_bytes(b"0" * 1000)
        (yol / "bilgi.json").write_text("{}")
        for p in (yol, yol / "v.mp4", yol / "bilgi.json"):
            os.utime(p, (yas, yas))
    klip(u.klasor / "paylasildi" / "TR" / "eski1")
    klip(u.klasor / "paylasildi" / "TR" / "yeni1", time.time())
    klip(u.klasor / "dusuk_puan" / "d1")
    klip(u.klasor / "bekleyen" / "b1")                        # 2 gün: bekleyen 3 güne kadar kalır
    monkeypatch.setitem(u.cfg, "derleme_koru", 0)
    sayi, bayt = u.disk_temizle()
    assert not (u.klasor / "paylasildi" / "TR" / "eski1" / "v.mp4").exists()
    assert (u.klasor / "paylasildi" / "TR" / "eski1" / "bilgi.json").exists()       # istatistik kalır
    assert (u.klasor / "paylasildi" / "TR" / "yeni1" / "v.mp4").exists()
    assert not (u.klasor / "dusuk_puan" / "d1").exists() and (u.klasor / "bekleyen" / "b1").exists()
    assert bayt >= 2000
    (u.klasor / "telegram_dizin.jsonl").write_text(
        json.dumps({"hid": "20261201_wtcn_TR", "mid": 77, "t": 1, "yayinci": "wtcn", "hesap": "TR"}) + "\n")
    iletilen = []

    async def ilet(mid):
        iletilen.append(mid)
    monkeypatch.setattr(u.bot, "ilet", ilet)
    assert "1 video" in asyncio.run(u._bul("wtcn")) and iletilen == [77]
    assert "bulamadım" in asyncio.run(u._bul("yokboyle"))
    assert u._arama_etiketleri({"yayinci": "wtcn", "hesap": "TR"}, "20261201_120000_wtcn_TR") == "#wtcn #TR #g20261201"


def test_top_guclenme_sayaci_ve_kanca():
    from klipci import arena as ar
    from klipci import arena_ciz as ac
    k = ar.kadro("top")
    import random
    d = ar.Dovus(k["katana"], k["axe"], random.Random(3))
    for _ in range(600):
        d.adim(1 / 30)
    st = d._stat(d.f[0])
    assert st and st[0] == "DAMAGE" and int(st[1]) >= 3
    assert ac._guclenen(k["katana"]) and not ac._guclenen(k["club"])
    kare = {"f": [{"can": 50, "maxcan": 100}, {"can": 0, "maxcan": 100}]}
    ac.DIL = "tr"
    try:
        m = ac.kanca_metni([(kare, ("A", "B"), "")] * 10, [], (k["katana"], k["club"]), 40.0, 1)
        assert "HER VURUŞTA" in m
    finally:
        ac.DIL = "en"


def test_durum_bozulsa_da_kaybolmaz(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku(); d["chat_id"] = "42"; d["ig_token"] = {"TR": "T"}; u._durum_yaz(d)
    u.durum_yolu.write_text('{"chat_id": "4', encoding="utf-8")      # yarım yazılmış dosya
    d2 = u._durum_oku()
    assert d2.get("chat_id") == "42"                                   # son sağlam kopya
    d2.pop("chat_id"); d2["yeni"] = 1
    u._durum_yaz(d2)                                                   # önemli anahtar düşmez
    import json
    j = json.loads(u.durum_yolu.read_text(encoding="utf-8"))
    assert j["chat_id"] == "42" and j["ig_token"] == {"TR": "T"} and j["yeni"] == 1


def test_hikaye_klibi_gearly_tr_ye_karismaz(tmp_path, monkeypatch):
    import json
    from klipci.plan import hid_hesap
    assert hid_hesap("20261204_124603_hikaye_HIKAYE_TR") == "HIKAYE_TR"
    assert hid_hesap("20261204_124603_kaicenat_TR") == "TR"
    u = _app(tmp_path, monkeypatch)
    k = u.klasor / "bekleyen" / "20261204_124603_hikaye_HIKAYE_TR"
    k.mkdir(parents=True)
    (k / "v.mp4").write_bytes(b"0")
    (k / "bilgi.json").write_text(json.dumps({"puan": 9, "surum": "x", "sure": 60, "tur": "hikaye"}))
    assert u._en_iyi_aday("TR") != k.name
    assert u._en_iyi_aday("HIKAYE_TR") == k.name


def test_ses_dene_paylasmadan_ses_gonderir(tmp_path, monkeypatch):
    import numpy as np
    from klipci import hikaye
    u = _app(tmp_path, monkeypatch)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(hikaye, "GEMINI_ANAHTAR_DOSYA", tmp_path / "yok.txt")
    monkeypatch.setattr(hikaye, "seslendir", lambda *a, **k: (np.zeros(48000, np.float32), []))
    giden, mesaj = [], []

    async def ses(yol, ac=""):
        giden.append((yol.exists(), ac))

    async def m(x, **k):
        mesaj.append(x)
    monkeypatch.setattr(u.bot, "ses_gonder", ses)
    monkeypatch.setattr(u.bot, "mesaj", m)
    asyncio.run(u._ses_dene("Merhaba."))
    assert giden == [(True, "🎙 NORMAL ses (eski)")] and "anahtar yok" in mesaj[0]


def test_profiller_resim_banner_aciklama(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    giden = []

    async def foto(yol, ac=""):
        giden.append(("foto", yol.name))

    async def belge(yol, ac=""):
        giden.append(("belge", yol.name))

    async def html(x, butonlar=None):
        giden.append(("yazi", x))
    monkeypatch.setattr(u.bot, "foto_gonder", foto)
    monkeypatch.setattr(u.bot, "belge_gonder", belge)
    monkeypatch.setattr(u.bot, "html", html)
    cevap = asyncio.run(u._komut("/profiller ARENA4"))
    assert giden[0] == ("foto", "brawlverse_toplar_profil.png")
    assert giden[1] == ("belge", "brawlverse_toplar_kapak.jpg")
    assert "silahlı toplar" in giden[2][1] and "brawlverse.toplar" in giden[2][1] and "Hepsi gönderildi" in cevap
    giden.clear()
    asyncio.run(u._komut("/profiller"))
    assert len([g for g in giden if g[0] == "yazi"]) == 8 and len(giden) == 24


def test_gemini_metne_sadakat():
    from klipci.hikaye import metin_uyumu
    assert not metin_uyumu("naber ahmet", "ah uh ahmet naber")[0]
    assert not metin_uyumu("naber ahmet", "ahmet naber")[0]
    assert metin_uyumu("naber ahmet", "Naber Ahmet.")[0]
    uzun = "Ertesi sabah kapısı çaldı... Karşısında siyah takım elbiseli bir adam duruyordu. Bu adam kimdi?"
    assert metin_uyumu(uzun, "Ertesi sabah kapısı çaldı. Karşısında siyah takım elbiseli bir adam duruyordu. Bu adam kimdi?")[0]
    assert not metin_uyumu(uzun, "Sabah ertesi kapı çaldı. Karşısında bir adam siyah takım duruyordu. Kimdi bu adam?")[0]


def test_gemini_sadakatsizse_tekrar_ister_sonra_birakir(tmp_path, monkeypatch):
    import base64
    import numpy as np
    from klipci import hikaye
    monkeypatch.setattr(hikaye, "gemini_anahtari", lambda: "x" * 30)
    monkeypatch.setattr(hikaye, "gemini_anahtarlari", lambda: ["x" * 30])
    monkeypatch.setattr(hikaye, "GEMINI_ONBELLEK", tmp_path)
    hikaye._GEMINI_DURUM.update(model=None, bicim=None, kapali=False, hata="", biten={}, kotu={})
    istek = []

    class R:
        status_code = 200
        text = ""

        def json(self):
            veri = (np.ones(24000 * 2, np.int16) * 1000).tobytes()
            return {"candidates": [{"content": {"parts": [{"inlineData": {
                "data": base64.b64encode(veri).decode(), "mimeType": "audio/L16;rate=24000"}}]}}]}

    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (istek.append(1), R())[1])
    monkeypatch.setattr(hikaye, "SES_YAZIYA", lambda s: "ah uh ahmet naber")
    monkeypatch.setattr(hikaye, "GEMINI_ZORUNLU", [False])
    assert hikaye._gemini_cumle("naber ahmet", "normal", None) is None
    assert len(istek) == 3                       # 2 kez tekrar istedi
    assert not hikaye._GEMINI_DURUM["kapali"]     # Gemini kapanmadı, sadece bu sahne normal ses
    istek.clear()
    monkeypatch.setattr(hikaye, "SES_YAZIYA", lambda s: "Naber Ahmet")
    assert hikaye._gemini_cumle("naber ahmet", "normal", None) is not None
    assert len(istek) == 1
    monkeypatch.setattr(hikaye, "SES_YAZIYA", None)


def test_hikaye3d_plan_ve_kareler(tmp_path, monkeypatch):
    """3D plan: sahne zamanları, kamera çekimleri (soru kartı dahil), konuşanın ağız aralıkları; kare okuyucu en yakın
    önceki kareyi büyütüp verir. Blender kapalıysa hazir_mi None döner (2D'ye düşülür)."""
    import cv2
    import numpy as np
    from klipci import hikaye3d
    h = {"karakterler": {"A": {"govde": [1, 2, 3]}, "B": {}}}
    b = {"sahneler": [{"yer": "sokak", "kisiler": [{"id": "A"}]},
                      {"yer": "ofis", "kisiler": [{"id": "A"}, {"id": "B"}], "konusan": "B", "nesne": "para"}]}
    kel = [(0.1, 0.4, "bir", 0), (0.5, 0.9, "iki", 0), (3.1, 3.5, "üç", 1)]
    cek = [(0.0, 0, "yakin", 0), (3.0, 1, "genis", 0), (4.0, 1, "yakin", 1)]
    monkeypatch.setitem(hikaye3d.AYAR, "adim", 2)
    monkeypatch.setitem(hikaye3d.AYAR, "genislik", 360)
    p = hikaye3d.plan_yap(h, b, [0.0, 3.0], 6.0, 8.0, cek, kel, 30)
    assert p["sahneler"][0]["agiz"] == {"A": [[0.1, 0.4], [0.5, 0.9]]}
    assert p["sahneler"][1]["agiz"] == {"B": [[3.1, 3.5]]} and p["sahneler"][1]["bit"] == 8.0
    assert p["cekimler"][-1] == {"bas": 6.0, "sahne": 1, "mod": "yakin", "odak": 1}
    assert (p["w"], p["h"], p["kare_sayisi"]) == (360, 640, 240) and p["kareler"][:3] == [0, 2, 4]
    for f in (0, 2):
        cv2.imwrite(str(tmp_path / f"{f:05d}.jpg"), np.full((640, 360, 3), f * 50, np.uint8))
    k = hikaye3d.Kareler(tmp_path, {"kareler": [0, 2]}, 1080, 1920)
    assert k.al(1).shape == (1920, 1080, 3) and k.al(1).mean() < 5 and 70 < k.al(3).mean() < 130
    monkeypatch.setitem(hikaye3d.AYAR, "etkin", False)
    assert hikaye3d.hazir_mi() is None


def test_bilgi_videosu_verisi_ve_altyazi_gruplari():
    """Bilgi konuları ayrı klasörden okunur; altyazı 1-2 kısa kelimelik gruplara bölünür, noktalama grubu bitirir."""
    from klipci import hikaye
    from klipci.hikaye_kafa import _kelime_gruplari
    assert "siper_zikzak" in hikaye.bilgiler()
    h = hikaye.hikaye_oku("siper_zikzak")
    assert h["tur"] == "bilgi" and h["kaynaklar"] and len(h["bolumler"]["1"]["sahneler"]) >= 9
    for sh in h["bolumler"]["1"]["sahneler"]:
        assert sh["metin"] and sh["metin_en"] and all(k["id"] in h["karakterler"] for k in sh["kisiler"])
    g = _kelime_gruplari([(0, .2, "Neden", 0), (.3, .5, "siperler", 0), (.6, .8, "zikzak?", 0), (1, 1.2, "Çünkü", 1)])
    assert [[k for _a, _b, k in x[2]] for x in g] == [["Neden"], ["siperler"], ["zikzak?"], ["Çünkü"]]
    g = _kelime_gruplari([(0, .2, "Bu", 0), (.3, .5, "adam", 0), (.6, .8, "kim", 0), (.9, 1, "olabilir?", 0)])
    assert [[k for _a, _b, k in x[2]] for x in g] == [["Bu", "adam"], ["kim"], ["olabilir?"]]
    a = hikaye.bilgi_aciklama({"baslik": "X?", "soru": "Sence?"}, h, "tr")
    assert "Kaynak:" in a and "#shorts" in a


def test_havuz_en_kotuleri_siler(tmp_path, monkeypatch):
    import json
    u = _app(tmp_path, monkeypatch)
    u.cfg["havuz_yedek"] = 3
    monkeypatch.setattr(u, "_kalan_saat", lambda h: 1)      # bugün 1 paylaşım kaldı -> 1 + 3 = 4 video tutulur
    for i, p in enumerate((6.1, 9.0, 7.5, 8.0, 6.5, 8.8)):
        k = u.klasor / "bekleyen" / f"20261210_10000{i}_y{i}_EN"
        k.mkdir(parents=True)
        (k / "a.mp4").write_bytes(b"x")
        (k / "bilgi.json").write_text(json.dumps({"puan": p, "surum": "t", "sure": 30}))
    eski = u.klasor / "bekleyen" / "20261210_100009_eski_EN"        # eski sürüm: hiç paylaşılamaz
    eski.mkdir(parents=True)
    (eski / "a.mp4").write_bytes(b"x")
    (eski / "bilgi.json").write_text(json.dumps({"puan": 9.5, "sure": 30}))
    silinen = u._havuz_buda("EN")
    kalan = sorted(x.name for x in (u.klasor / "bekleyen").iterdir())
    assert len(kalan) == 4 and "20261210_100009_eski_EN" in silinen
    assert "20261210_100000_y0_EN" in silinen and "20261210_100004_y4_EN" in silinen   # 6.1 ve 6.5 gitti
    assert u._en_iyi_aday("EN").endswith("y1_EN")
    assert "havuz" in asyncio.run(u._komut("/havuz")).lower()


def test_hikaye_havuzu_iki_dal_oylama(tmp_path, monkeypatch):
    import json
    from klipci import hikaye, hikaye_yazar as hy
    u = _app(tmp_path, monkeypatch)
    _alti_mod(u)
    d = u._durum_oku(); d["ig_token"] = {"HIKAYE_TR": "T"}; d["hikaye_n"] = 1; d["hikaye_max"] = 1; u._durum_yaz(d)
    monkeypatch.setattr(u, "_hikaye_az_mi", lambda: False)      # iki dal birden çizilen (çok video) mod
    monkeypatch.setattr(hikaye, "hikayeler", lambda: ["son_yuz_lira"])

    def video(hid, bolum, cikti, dil="tr", gorsel_klasor=None, kanca=True):
        cikti.write_bytes(b"v")
        return {"yol": cikti, "sure": 60, "baslik": "SON 100", "bolum": hy.bolum_no(bolum), "soru": "?", "a": "x", "b": "y"}
    monkeypatch.setattr(hikaye, "bolum_video", video)
    yazilan = []

    def yaz(klasor, hid, yol, anahtar):
        h = hikaye.hikaye_oku(hid)
        h["bolumler"][anahtar] = dict(h["bolumler"]["1"])
        (klasor / f"{hid}.json").write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
        yazilan.append((tuple(yol), anahtar))
    monkeypatch.setattr(hy, "bolum_yaz", yaz)
    monkeypatch.setattr(hy, "acik", lambda: True)
    adim = lambda: asyncio.run(u._hikaye_havuz_adim())
    assert adim()                                              # dizi kuruldu (hesaba özel kopya)
    hid = "son_yuz_lira_hikaye_tr"
    assert hid in u._durum_oku()["hikaye_havuz"]["HIKAYE_TR"]["aktif"]
    assert adim() and len(u._hikaye_videolari("HIKAYE_TR")) == 1   # bölüm 1 çizildi
    assert u._hikaye_videolari("HIKAYE_TR")[0][1]["deney"]["hikaye_kanca"] in ("0", "1")   # kanca A/B kaydı
    assert not adim()                                          # 1. bölüm yayınlanmadan dal yazılmaz
    ilk = u._en_iyi_aday("HIKAYE_TR")
    assert u._hikaye_videolari("HIKAYE_TR")[0][0].name == ilk
    u.plan.ekle(__import__("datetime").date.today(), "HIKAYE_TR", ilk, "10:00", "gonderildi")
    for _ in range(4):        # oylamayı beklemeden iki dal da hemen: 2A yaz, 2A çiz, 2B yaz, 2B çiz
        assert adim()
    assert yazilan == [(("1",), "2A"), (("1",), "2B")]
    assert not adim() and len(u._hikaye_videolari("HIKAYE_TR")) == 2
    assert u._en_iyi_aday("HIKAYE_TR") == ""                   # bugün bu dizinin bölümü zaten gitti
    d = u._durum_oku(); a_ = d["hikaye_havuz"]["HIKAYE_TR"]["aktif"][hid]
    a_["tarih"] = "2000-01-01"; a_["t"] -= 30 * 3600; u._durum_yaz(d)
    monkeypatch.setattr(u, "_hikaye_oy", lambda h, k: ("B", "oylar A 1 · B 5"))
    sec = u._en_iyi_aday("HIKAYE_TR")
    kalan = u._hikaye_videolari("HIKAYE_TR")
    assert len(kalan) == 1 and kalan[0][1]["bolum"] == "2B" and kalan[0][0].name == sec   # A dalı silindi
    assert u._durum_oku()["hikaye_havuz"]["HIKAYE_TR"]["aktif"][hid]["yol"] == ["1", "2B"]
    assert "HİKAYE PLANI" in asyncio.run(u._komut("/havuz"))


def test_hikaye_gunluk_plan_6_yeni_sonra_3_3(tmp_path, monkeypatch):
    """İlk gün 6 yeni PART 1; ertesi gün en çok izlenen 3 dizi PART 2 + 3 yeni; 3. gün 6 PART 2; hep ≥20 saat ara."""
    import datetime as dt
    import json
    from klipci import uygulama as um
    u = _app(tmp_path, monkeypatch)
    _alti_mod(u)
    hesap = "HIKAYE_TR"
    gun = [dt.datetime(2026, 12, 1, 9, 0)]

    class Saat(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return gun[0]
    monkeypatch.setattr(um, "zaman", Saat)
    monkeypatch.setattr(um.time, "time", lambda: gun[0].timestamp())
    izl = {}
    monkeypatch.setattr(u.performans, "_oku", lambda: {k: {"t": 0, "sayilar": {"youtube": {"izlenme": v}}}
                                                       for k, v in izl.items()})
    monkeypatch.setattr(u, "_hikaye_oy", lambda h, k: ("A", "oylar A 2 · B 1"))
    monkeypatch.setattr(um.Uygulama if hasattr(um, "Uygulama") else type(u), "_kafa_mi", staticmethod(lambda h: True),
                        raising=False)
    sayac = [0]

    def yeni_dizi(i):
        d = u._durum_oku()
        d.setdefault("hikaye_havuz", {}).setdefault(hesap, {"aktif": {}, "biten": []})["aktif"][f"d{i}"] = {
            "yol": [], "klip": "", "tarih": ""}
        u._durum_yaz(d)

    def videolar(h):          # her dizinin sıradaki PART'ı hep hazır
        st = u._durum_oku()["hikaye_havuz"][hesap]["aktif"]
        out = []
        for hid, a in st.items():
            n = len(a["yol"]) + 1
            for b in (["1"] if n == 1 else [f"{n}A", f"{n}B"]):
                k = tmp_path / "v" / f"{hid}_{b}"
                k.mkdir(parents=True, exist_ok=True)
                out.append((k, {"dizi": hid, "bolum": b, "baslik": hid}))
        return out
    monkeypatch.setattr(u, "_hikaye_videolari", videolar)
    monkeypatch.setattr(um.shutil, "rmtree", lambda *a, **k: None)
    for i in range(6):
        yeni_dizi(i)
    sayac[0] = 6
    gunluk = []
    for g in range(4):
        giden = []
        for saat in (10, 12, 14, 16, 19, 22):
            gun[0] = dt.datetime(2026, 12, 1 + g, saat, 0)
            st = u._durum_oku()["hikaye_havuz"][hesap]["aktif"]
            onceki = {h: dict(a) for h, a in st.items()}
            k = u._hikaye_sec(hesap)
            assert k, (g, saat)
            hid = k.rsplit("_", 1)[0]
            a = onceki[hid]
            if a.get("t"):
                assert gun[0].timestamp() - a["t"] >= 16 * 3600
            giden.append((hid, len(a["yol"]) + 1))
            izl[k] = 1000 if hid in ("d0", "d2", "d4") else 10
        gunluk.append(giden)
        # gece: üretim yeni dizileri kurar (en çok 9)
        st = u._durum_oku()["hikaye_havuz"][hesap]["aktif"]
        while len(st) < 9 and sum(1 for a in st.values() if not a["yol"]) < 6:
            yeni_dizi(sayac[0]); sayac[0] += 1
            st = u._durum_oku()["hikaye_havuz"][hesap]["aktif"]
    assert sorted(p for _, p in gunluk[0]) == [1] * 6
    assert sorted(p for _, p in gunluk[1]) == [1, 1, 1, 2, 2, 2]
    assert {h for h, p in gunluk[1] if p == 2} == {"d0", "d2", "d4"}        # en çok izlenen 3'ü devam etti
    assert sorted(p for _, p in gunluk[2]) == [2] * 6                         # 3. gün 6 tane PART 2
    assert len({h for h, _ in gunluk[3]}) == 6 and 1 not in [p for _, p in gunluk[3]]
    assert "HİKAYE PLANI" in u._hikaye_plan_metni()


def test_gemini_cok_anahtar_kota_bitince_siradakine_gecer(tmp_path, monkeypatch):
    import base64
    import numpy as np
    from klipci import hikaye
    dosya = tmp_path / "anahtar.txt"
    dosya.write_text("A" * 30 + "\n" + "B" * 30 + "\n", encoding="utf-8")
    monkeypatch.setattr(hikaye, "GEMINI_ANAHTAR_DOSYA", dosya)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(hikaye, "GEMINI_ONBELLEK", tmp_path)
    monkeypatch.setattr(hikaye, "SES_YAZIYA", lambda s: "naber ahmet")
    hikaye._GEMINI_DURUM.update(model=None, bicim=None, kapali=False, hata="", biten={}, kotu={})
    kullanilan = []

    class R:
        def __init__(self, k):
            self.k = k
            self.status_code = 429 if k.startswith("A") else 200
            self.text = "quota exceeded per day" if self.status_code == 429 else ""

        def json(self):
            veri = (np.ones(24000 * 2, np.int16) * 1000).tobytes()
            return {"candidates": [{"content": {"parts": [{"inlineData": {
                "data": base64.b64encode(veri).decode(), "mimeType": "audio/L16;rate=24000"}}]}}]}

    import httpx

    def post(*a, **k):
        kullanilan.append(k["params"]["key"][0])
        return R(k["params"]["key"])
    monkeypatch.setattr(httpx, "post", post)
    x = hikaye._gemini_cumle("naber ahmet", "normal", None)
    assert x is not None and "B" in kullanilan and "A" in kullanilan
    assert hikaye.gemini_anahtari().startswith("B")      # A'nın kotası bitti, artık B


def test_arena_durum_istatistik_ve_saat_bekleme(tmp_path, monkeypatch):
    from datetime import datetime
    u = _app(tmp_path, monkeypatch)
    assert "ARENA DURUMU" in asyncio.run(u._komut("/arena durum"))
    assert "GÜNÜN İSTATİSTİĞİ" in u._gunluk_istatistik()
    # arena: saati gelen ama videosu olmayan paylaşım 2 saat beklenir, sonra atlanır
    cagri = []

    async def tamamla(h):
        cagri.append(h)
    monkeypatch.setattr(u, "_arena_tamamla", tamamla)

    async def dene():
        simdi = datetime(2026, 12, 13, 15, 0)
        assert u._arena_saat_bekle(simdi, "ARENA2", {"saat": "14:30"})
        assert not u._arena_saat_bekle(simdi, "ARENA2", {"saat": "12:30"})
        await asyncio.sleep(0)
    asyncio.run(dene())
    assert cagri and cagri[0][0] == "ARENA2"


def test_gta_disi_yayin_yazilari():
    from klipci import aciklama
    from klipci.oyun import yayin_oyunu
    r = aciklama.yaz("tr", "Elraenn", "kick", [], 5, "npc", "x", oyun=yayin_oyunu("Minecraft"))
    metin = " ".join(str(v) for v in r.values())
    assert "GTA" not in metin and "#minecraft" in r["hashtagler"]
    r = aciklama.yaz("en", "Elraenn", "kick", [], 5, "komik", "x", oyun=yayin_oyunu("Just Chatting"))
    assert "GTA" not in " ".join(str(v) for v in r.values())
    assert "#gta6" in aciklama.yaz("en", "Kai", "twitch", [], 5, "komik", "x")["hashtagler"]


def test_oyun_secimi_ve_coklu_kesif(tmp_path, monkeypatch):
    from klipci import kesif as ks
    u = _app(tmp_path, monkeypatch)
    assert "GTA 6" in asyncio.run(u._komut("/oyun"))
    assert "League of Legends" in asyncio.run(u._komut("/oyun gta6, lol"))
    assert u._oyunlar() == ["Grand Theft Auto VI", "League of Legends"]
    assert _app(tmp_path, monkeypatch)._oyunlar() == ["Grand Theft Auto VI", "League of Legends"]   # kalıcı
    assert "oyun fark etmez" in asyncio.run(u._komut("/oyun hepsi"))

    class Sahte:
        def __init__(self, o):
            self.o = o

        async def bul(self, c, adet):
            n = 5000 if self.o == "LoL" else 100
            return [(ks.Kanal("twitch", f"{self.o}{i}"), n - i) for i in range(3)]
    k = ks.CokluKesif(Sahte, ["GTA", "LoL"])
    r = asyncio.run(k.bul(None, 4))
    assert [x[0].ad for x in r] == ["GTA0", "LoL0", "GTA1", "LoL1"]   # her oyundan sırayla
    assert ks.kick_kategori_slug("Counter-Strike") == "counter-strike-2"
    assert ks._oyun_esler("League of Legends", '{"name": "League of Legends"}')
    assert not ks._oyun_esler("League of Legends", '{"name": "VALORANT"}')
    assert ks._oyun_esler("Grand Theft Auto VI", "GTA 6 RP") and ks._oyun_esler("*", "x")


def test_oyun_payi_ve_hep_izle_dugmesi_haftalik(tmp_path, monkeypatch):
    import json
    import time as _t
    from klipci import kesif as ks
    u = _app(tmp_path, monkeypatch)
    asyncio.run(u._komut("/oyun gta6, lol"))
    # TR hesabında LoL klipleri çok daha fazla izlendi
    kayit = {}
    for i, (oyun, izl) in enumerate([("League of Legends", 9000), ("Grand Theft Auto VI", 1000)]):
        hid = f"2026121{i}_x_TR"
        k = u.klasor / "paylasildi" / "TR" / hid
        k.mkdir(parents=True)
        (k / "bilgi.json").write_text(json.dumps({"oyun": oyun}), encoding="utf-8")
        (k / f"{hid}.mp4").write_bytes(b"x")
        kayit[hid] = {"hesap": "TR", "t": _t.time() - 3600, "sayilar": {"instagram": {"izlenme": izl}}}
    monkeypatch.setattr(u.performans, "_oku", lambda: kayit)
    ag = u._oyun_agirliklari()
    assert ag["tr"]["League of Legends"] > 0.6 and "en" not in ag
    tr = [(ks.Kanal("kick", f"l{i}", dil="tr", kategori="League of Legends"), 10) for i in range(10)] + \
         [(ks.Kanal("kick", f"g{i}", dil="tr", kategori="Grand Theft Auto VI"), 10) for i in range(10)]
    ilk10 = ks.agirlikli_sirala(tr, ag["tr"], lambda x: x[0].kategori)[:10]
    assert sum(1 for x in ilk10 if x[0].kategori == "League of Legends") >= 6
    assert "Yayın payı" in u._gunluk_istatistik() and "HAFTALIK RAPOR" in u._haftalik_rapor()
    # ⭐ hep izle düğmesi
    b = u._klip_butonlari("kid1", "kick:adinross")
    assert b[-1][0]["callback_data"] == "hi:kick:adinross"
    cevap, _m, kl = asyncio.run(u._buton("hi:kick:adinross"))
    assert "adinross" in u._liste("kick") and kl[0][0]["callback_data"] == "hk:kick:adinross"
    asyncio.run(u._buton("hk:kick:adinross"))
    assert "adinross" not in u._liste("kick")
    assert u._klip_butonlari("kid1", "youtube:abc") is None


def test_gta_ve_hikaye_saati_bos_gecmez_kontrol(tmp_path, monkeypatch):
    from datetime import datetime
    u = _app(tmp_path, monkeypatch)
    simdi = datetime(2026, 12, 13, 15, 0)
    assert u._saat_bekle(simdi, "TR", {"saat": "13:30"})            # 90 dk: yeni klip bekleniyor
    assert not u._saat_bekle(simdi, "TR", {"saat": "11:00"})        # 4 saat geçti: atlanır
    assert u._saat_bekle(simdi, "HIKAYE_TR", {"saat": "12:00"})     # hikaye 4 saate kadar bekler
    assert "GÜNLÜK KONTROL" in asyncio.run(u._komut("/kontrol"))


def test_ses_kotasi_sayac_arena_siniri_ve_meta_dinlenme(tmp_path, monkeypatch):
    import time as _t
    import numpy as np
    from klipci import hikaye, arena_ses
    monkeypatch.setattr(hikaye, "GEMINI_ONBELLEK", tmp_path / "ob")
    monkeypatch.setattr(hikaye, "gemini_anahtarlari", lambda: ["A" * 30])
    monkeypatch.setattr(hikaye, "gemini_acik", lambda: True)
    cagri = []

    def tek(c, stil, ses, anahtar, ob):
        cagri.append(c)
        return np.ones(hikaye.SR, np.float32) * 0.1
    monkeypatch.setattr(hikaye, "_gemini_cumle_tek", tek)
    monkeypatch.setattr(hikaye, "GEMINI_KISA_SINIR", [2])
    assert hikaye._gemini_cumle("bir", "normal", None) is not None
    for i in range(4):     # arena: günde en fazla 2 yeni okuma
        hikaye.gemini_dosya(f"spiker {i}", tmp_path / f"s{i}.wav")
    sy = hikaye.gemini_sayac()
    assert sy["hikaye"] == 1 and sy["arena"] == 2 and len(cagri) == 3
    assert hikaye.GEMINI_KAYNAK[0] == "hikaye"
    assert hikaye._gemini_cumle("iki", "normal", None) is not None    # hikaye sınırsız
    # /sesdurum
    from klipci.uygulama import Uygulama
    metin = Uygulama._ses_anahtar_durumu()
    assert "Bugün okunan" in metin and "Arena spikeri: 2 / 2" in metin and "11:00" in metin
    # arena sesi: güzelleştirilmiş miks bozulmadan çıkar
    x = arena_ses.miks([(1.0, "temas", 10, 0), (2.0, "ko", 0, 0)], 4.0, [], 1)
    assert np.isfinite(x).all() and np.abs(x).max() <= 1.0 and np.abs(x[int(2.2 * arena_ses.SR):]).max() > 0.05


def test_meta_istek_siniri_istatistigi_dinlendirir(tmp_path):
    from klipci.uygulama import Uygulama
    u = Uygulama.__new__(Uygulama)
    d = {}
    u._durum_oku = lambda: d
    u._durum_yaz = lambda x: d.update(x)
    cagri = []
    u._istatistik_cek_ham = lambda p, k, h: cagri.append(p) or {"izlenme": 5}
    assert u._istatistik_cek("instagram", "1", "TR") == {"izlenme": 5}
    u._meta_sinir_bak("403: (#4) Application request limit reached")
    assert u._meta_dinleniyor()
    assert u._istatistik_cek("instagram", "1", "TR") is None and u._istatistik_cek("youtube", "1", "TR") == {"izlenme": 5}
    assert cagri == ["instagram", "youtube"]


def test_claude_cli_yoksa_gemini_ve_varsa_once_claude(tmp_path, monkeypatch):
    import json as _json
    from klipci import claude_cli, hikaye_yazar
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(claude_cli, "yol", lambda: "")
    monkeypatch.setattr(hikaye_yazar, "gemini_yaz", lambda *a, **k: "gemini")
    assert hikaye_yazar.yazdir("x") == "gemini"
    assert "bağlı değil" in claude_cli.durum()

    class R:
        returncode = 0
        stdout = _json.dumps({"is_error": False, "result": "claude metni"})
        stderr = ""
    gorulen = {}

    def kos(komut, **k):
        gorulen.update(k)
        gorulen["komut"] = komut
        return R()
    monkeypatch.setattr(claude_cli, "yol", lambda: "/bin/claude")
    monkeypatch.setattr(claude_cli.subprocess, "run", kos)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "gizli")
    claude_cli._DINLEN[0] = 0.0
    assert hikaye_yazar.yazdir("x") == "claude metni"
    assert "ANTHROPIC_API_KEY" not in gorulen["env"]          # abonelik kullanılsın, ücretli API değil
    assert gorulen["input"] == "x" and "-p" in gorulen["komut"]
    # limit dolunca Gemini'ye geçer ve bir süre Claude'a sormaz
    R.stdout = _json.dumps({"is_error": True, "result": "Claude usage limit reached"})
    assert hikaye_yazar.yazdir("x") == "gemini"
    assert not claude_cli.acik()
    claude_cli._DINLEN[0] = 0.0
    claude_cli.ac_kapat(False)
    assert not claude_cli.acik() and "kapalı" in claude_cli.durum()
    claude_cli.ac_kapat(True)
    assert claude_cli.acik()


def test_ekran_yazisi_videonun_dilinde():
    """İngilizce videoda Türkçe damga çıkmaz: çevirisi varsa o, sayıysa para birimsiz sayı, yoksa hiç."""
    from klipci.hikaye_kafa import _ekran_metni
    assert _ekran_metni({"metin": "ERTESİ SABAH", "metin_en": "NEXT MORNING"}, "en") == "NEXT MORNING"
    assert _ekran_metni({"metin": "ERTESİ SABAH"}, "en") is None
    assert _ekran_metni({"metin": "1.000.000 ₺"}, "en") == "1,000,000"
    assert _ekran_metni({"metin": "İFLAS"}, "tr") == "İFLAS" and _ekran_metni(None, "tr") is None


def test_yorum_istegi_ayni_kisi_iki_gun_ust_uste_yok(tmp_path, monkeypatch):
    """Aynı kişinin isteği iki gün üst üste yapılmaz; her zaman en yeni yoruma bakılır."""
    from datetime import date, timedelta
    from klipci import arena as ar
    assert ar.istek_bul(["okla kılıç atsın"], "top")[0][:2] == ("bow", "sword")
    assert ar.istek_bul(["katanayla çekiç"], "top")[0][:2] == ("hammer", "katana")
    assert ar.istek_bul(["okul bitti kılıç"], "top") == []
    yorumlar = [
        {"kim": "muratatar", "metin": "okla kılıç atsın", "begeni": 9, "t": "2026-12-14T10:00:00+0000"},
        {"kim": "@MuratAtar", "metin": "katanayla çekiç", "begeni": 0, "t": "2026-12-15T09:00:00+0000"},
        {"kim": "ayse", "metin": "balta vs kalkan", "begeni": 0, "t": "2026-12-15T08:00:00Z"},
    ]
    # en yeni yorum önce (kalp sayısından önce gelir)
    sira = ar.istek_sirala(yorumlar, "top")
    assert [x[:2] for x in sira] == [("hammer", "katana"), ("axe", "shield"), ("bow", "sword")]
    # dün isteği yapılan kişi bugün atlanır
    sira = ar.istek_sirala(yorumlar, "top", {"muratatar"})
    assert [x[:2] for x in sira] == [("axe", "shield")]
    u = _app(tmp_path, monkeypatch)
    bugun = date.today()
    d = u._durum_oku()
    d["arena_isteyen"] = {"ARENA4": {"muratatar": (bugun - timedelta(days=1)).isoformat(),
                                     "eski": (bugun - timedelta(days=2)).isoformat()}}
    u._durum_yaz(d)
    assert u._arena_engelli_kisiler("ARENA4") == {"muratatar"}     # 2 gün önceki tekrar seçilebilir
    assert u._arena_engelli_kisiler("ARENA1") == set()


def test_guncelle_hikaye_cizilirken_bekler(tmp_path, monkeypatch):
    from klipci import guncelle as g
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(g, "yeni_var_mi", lambda: (True, "1", "2"))
    kurulan = []
    monkeypatch.setattr(g, "guncelle", lambda atla=None: kurulan.append(1) or 3)
    monkeypatch.setattr(g, "paketleri_kur", lambda: None)
    giden = []

    async def mesaj(m, *a, **k):
        giden.append(m)
    u.bot.mesaj = mesaj
    baslat = []
    u._yeniden_baslat = lambda: baslat.append(1)

    async def senaryo():
        u._cizim_var = 1
        cevap = await u._komut("/guncelle")
        assert "çiziliyor" in cevap and "/guncelle simdi" in cevap and not kurulan
        assert u._guncelleme_bekliyor
        u._cizim_var = 0
        await u._cizim_bitince_guncelle(en_cok_sn=0)
        assert kurulan
        await asyncio.sleep(2.2)
        assert baslat
        kurulan.clear()
        u._cizim_var = 1
        assert await u._komut("/guncelle simdi") == "" and kurulan
    asyncio.run(senaryo())


def test_kontrol_hikaye_suresi_cizim_ve_geri_kalan_ayri(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_hesaplar", lambda **k: [{"ad": "HIKAYE_TR", "arena": "hikaye", "dil": "tr", "instagram_token": "",
                                                      "facebook_token": "", "threads_token": ""}])
    d = u._durum_oku()
    d["hikaye_sureler"] = [400.0]
    d["hikaye_asama"] = {"toplam": 400.0, "cizim": 160.0, "kare": 1200, "cizilen": 1200, "video_sn": 40}
    u._durum_yaz(d)
    m = u._gunluk_kontrol()
    assert "3D çizim 160 dk" in m and "8.0 sn/kare" in m and "birleştirme 240 dk" in m


def test_hikaye_gunde_bir_modu_tek_saat_tek_dal_kucuk_havuz(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku()
    d["hikaye_n"] = 6                       # eskiden 6 yapılmış olsa da bir kez 1'e iner
    u._durum_yaz(d)
    assert u._hikaye_n() == 1 and u._hikaye_max() == 3 and u._hikaye_az_mi()
    assert u._hikaye_saatleri("tr") == ["20:00"] and u._hikaye_saatleri("en") == ["02:00"]
    d = u._durum_oku()
    d["hikaye_n"] = 4                       # sonradan /hikayesayi ile değiştirilirse o geçerli
    u._durum_yaz(d)
    assert u._hikaye_n() == 4 and not u._hikaye_az_mi()


def test_hikaye_az_modda_oylamadan_sonra_tek_dal(tmp_path, monkeypatch):
    import json
    import time as _t
    from klipci import hikaye, hikaye_yazar as hy
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku(); d["ig_token"] = {"HIKAYE_TR": "T"}; d["hikaye_max"] = 1; u._durum_yaz(d)
    monkeypatch.setattr(hikaye, "hikayeler", lambda: ["son_yuz_lira"])

    def video(hid, bolum, cikti, dil="tr", gorsel_klasor=None, kanca=True):
        cikti.write_bytes(b"v")
        return {"yol": cikti, "sure": 60, "baslik": "SON 100", "bolum": hy.bolum_no(bolum), "soru": "?", "a": "x", "b": "y"}
    monkeypatch.setattr(hikaye, "bolum_video", video)
    yazilan = []

    def yaz(klasor, hid, yol, anahtar):
        h = hikaye.hikaye_oku(hid)
        h["bolumler"][anahtar] = dict(h["bolumler"]["1"])
        (klasor / f"{hid}.json").write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
        yazilan.append((tuple(yol), anahtar))
    monkeypatch.setattr(hy, "bolum_yaz", yaz)
    monkeypatch.setattr(hy, "acik", lambda: True)
    adim = lambda: asyncio.run(u._hikaye_havuz_adim())
    assert u._hikaye_az_mi()
    assert adim() and adim() and len(u._hikaye_videolari("HIKAYE_TR")) == 1      # dizi + PART 1
    ilk = u._en_iyi_aday("HIKAYE_TR")
    u.plan.ekle(__import__("datetime").date.today(), "HIKAYE_TR", ilk, "10:00", "gonderildi")
    assert not adim()                       # PART 1 az önce gitti: oylar birikmeden sıradaki çizilmez
    hid = "son_yuz_lira_hikaye_tr"
    d = u._durum_oku(); d["hikaye_havuz"]["HIKAYE_TR"]["aktif"][hid]["t"] = _t.time() - 7 * 3600; u._durum_yaz(d)
    assert adim() and adim()                # öndeki dal: yaz + çiz
    assert not adim()                       # öbür dal çizilmez
    assert [a for _, a in yazilan] == ["2A"]
