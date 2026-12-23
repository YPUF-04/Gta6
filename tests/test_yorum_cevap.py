import json


def test_cevaplar_yoruma_uygun_ve_guvenli():
    from klipci import yorum_cevap as yc
    yorumlar = [{"id": "1", "kim": "ali", "metin": "fire ile dice savaşsın!"},
                {"id": "2", "kim": "spam", "metin": "kazanmak için tıkla bit.ly/x"},
                {"id": "3", "kim": "ayse", "metin": "çok güzel olmuş"},
                {"id": "4", "kim": "x", "metin": ""}]
    gorulen = {}

    def yazici(istem):
        gorulen["istem"] = istem
        return "```json\n" + json.dumps({"1": "Harika fikir, not aldık! 🔥", "2": "", "3": "Bak www.site.com",
                                         "99": "uydurma"}) + "\n```"
    c = yc.cevaplar_yaz(yorumlar, "arena_top", "tr", "arena #5", yazici=yazici)
    assert c == {"1": "Harika fikir, not aldık! 🔥"}     # spam boş, bağlantılı cevap atıldı, bilinmeyen id yok
    assert "Turkish" in gorulen["istem"] and "fire ile dice" in gorulen["istem"]
    assert '"id": "4"' not in gorulen["istem"]           # boş yorum modele gitmez


def test_temizle():
    from klipci.yorum_cevap import temizle
    assert temizle("  Teşekkürler!  ") == "Teşekkürler!"
    assert temizle("@ali sağol") == "" and temizle("#shorts güzel") == ""


def test_otomatik_cevap_turu(tmp_path, monkeypatch):
    import time
    from test_komut import _app
    from klipci import paylas, yorum_cevap as yc
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_hesaplar", lambda **k: [{"ad": "ARENA4", "arena": "top", "dil": "tr",
                                                      "facebook_token": "x", "instagram_token": "y"}])
    monkeypatch.setattr(u.performans, "_oku", lambda: {"h1": {"hesap": "ARENA4", "t": time.time() - 3600,
                                                              "neden": "arena #3", "kimlik": {"facebook": "v1",
                                                                                              "instagram": "m1"}}})
    simdi = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime())
    yor = {"facebook": [{"id": "c1", "kim": "Ali", "metin": "süper video", "begeni": 0, "t": simdi}],
           "instagram": [{"id": "c2", "kim": "benimhesap", "metin": "kendi yorumum", "begeni": 0, "t": simdi},
                         {"id": "c3", "kim": "veli", "metin": "zar kazanır", "begeni": 0, "t": simdi}]}
    monkeypatch.setattr(u, "_yorum_cek", lambda plat, kimlik, hesap, *_: yor[plat])
    monkeypatch.setattr(u, "_meta_dinleniyor", lambda: False)

    class FB:
        def __init__(self, *a, **k): pass
        def sayfa(self): return {"ad": "Toplar Sayfa", "token": "t"}

    class IG:
        def __init__(self, *a, **k): pass
        def hesap(self): return {"kullanici": "benimhesap"}
    monkeypatch.setattr(paylas, "Facebook", FB)
    monkeypatch.setattr(paylas, "Instagram", IG)
    giden = []
    monkeypatch.setattr(paylas, "fb_cevapla", lambda f, i, m: giden.append(("fb", i, m)))
    monkeypatch.setattr(paylas, "fb_begen", lambda f, i: giden.append(("begen", i)))
    monkeypatch.setattr(paylas, "ig_cevapla", lambda f, i, m: giden.append(("ig", i, m)))
    monkeypatch.setattr(yc, "cevaplar_yaz", lambda lst, tur, dil, video="", yazici=None, ek="":
                        {y["id"]: f"cevap {y['id']}" for y in lst})
    monkeypatch.setattr(time, "sleep", lambda s: None)
    oz = u._yorum_cevap_tur()
    assert oz["cevap"] == 2 and oz["begeni"] == 1
    assert ("ig", "c2", "cevap c2") not in giden                # kendi yorumuna cevap yok
    assert ("fb", "c1", "cevap c1") in giden and ("ig", "c3", "cevap c3") in giden
    giden.clear()
    assert u._yorum_cevap_tur()["cevap"] == 0 and not giden    # aynı yoruma iki kez cevap yok
    assert "AÇIK" in u._yorum_cevap_durum()


def test_yeni_videoya_bir_kez_ilk_yorum(tmp_path, monkeypatch):
    import time
    from test_komut import _app
    from klipci import paylas
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_hesaplar", lambda **k: [{"ad": "HIKAYE_TR", "arena": "hikaye", "dil": "tr",
                                                      "facebook_token": "x"}])
    monkeypatch.setattr(u.performans, "_oku", lambda: {
        "h1": {"hesap": "HIKAYE_TR", "t": time.time() - 3600, "kimlik": {"facebook": "1234567_89"}},
        "h2": {"hesap": "HIKAYE_TR", "t": time.time() - 60, "kimlik": {"facebook": "99999999"}}})   # çok yeni: bekle
    monkeypatch.setattr(u, "_yorum_cek", lambda plat, kimlik, hesap, *_: [])
    monkeypatch.setattr(u, "_meta_dinleniyor", lambda: False)
    monkeypatch.setattr(paylas, "Facebook", lambda *a, **k: object())
    giden = []
    monkeypatch.setattr(paylas, "fb_yorum_yaz", lambda f, v, m: giden.append((v, m)) or "c9")
    monkeypatch.setattr(time, "sleep", lambda s: None)
    assert u._yorum_cevap_tur()["ilk"] == 1
    assert giden[0][0] == "1234567_89" and "?" in giden[0][1]
    assert u._yorum_cevap_tur()["ilk"] == 0 and len(giden) == 1


def test_ilk_yorum_videoya_ozel_ve_sonucu_soylemez():
    from klipci import yorum_cevap as yc
    q = yc.ilk_yorum("arena_top", "tr", konu="Ateş vs Ayna vs Zar",
                     yazici=lambda i: "Sence Ateş mi Ayna mı Zar mı ayakta kalır? 🔥")
    assert q.startswith("Sence Ateş")
    # yazıcı bozuk / bağlantılı cevap verirse hazır kalıplardan biri
    assert yc.ilk_yorum("hikaye", "en", konu="ep 3", yazici=lambda i: "see www.x.com?") in yc.ILK_YORUM["hikaye"]["en"]
    assert yc.ilk_yorum("gta", "tr") in yc.ILK_YORUM["gta"]["tr"]


def test_izin_yoksa_tek_mesaj(tmp_path, monkeypatch):
    from test_komut import _app
    u = _app(tmp_path, monkeypatch)
    h = {"ARENA4:youtube": "403 insufficientPermissions", "ARENA4:facebook": "500 sunucu"}
    m = u._yorum_izin_mesaji(h)
    assert "/bagla youtube ARENA4" in m and "facebook" not in m.lower().split("izni yok:")[1].split("diğer")[0]
    assert u._yorum_izin_mesaji(h) == ""          # 3 gün içinde tekrar sormaz


def test_instagram_gunluk_kaydi_kontrolde(tmp_path, monkeypatch):
    from test_komut import _app
    u = _app(tmp_path, monkeypatch)
    u._ig_gunluk_isle("ARENA4", True)
    u._ig_gunluk_isle("ARENA4", False, "2/50")
    from datetime import datetime as zaman
    r = u._durum_oku()["ig_gunluk"][zaman.now().date().isoformat()]["ARENA4"]
    assert len(r["ok"]) == 1 and len(r["hata"]) == 1 and r["kota"] == "2/50"


def test_bos_cevap_yeniden_yazilir_olmazsa_gonderilmez():
    from klipci import yorum_cevap as yc
    yorumlar = [{"id": "1", "kim": "ali", "metin": "kara delik kesin kazanır bence, ayna şansız"},
                {"id": "2", "kim": "can", "metin": "süper olmuş"}]
    cagri = []

    def yazici(istem):
        cagri.append(istem)
        if len(cagri) == 1:
            return json.dumps({"1": "Teşekkürler! 🙏", "2": "Süper dediğine çok sevindik, sıradakini de kaçırma 🔥"})
        return json.dumps({"1": "Kara delik gerçekten çok güçlü 🕳️ Ama ayna sürpriz yapabilir, ne dersin?"})
    c = yc.cevaplar_yaz(yorumlar, "arena_top", "tr", "arena", yazici=yazici)
    assert c["1"].startswith("Kara delik") and "2" in c
    assert len(cagri) == 2 and '"id": "2"' not in cagri[1]      # sadece boş kalan yeniden yazdırılır
    assert "Examples" in cagri[0]
    assert yc.bos_mu("Teşekkürler!") and yc.bos_mu("Thanks so much ❤️") and not yc.bos_mu("Ateş topu çok formda 🔥")

    def hep_bos(istem):
        return json.dumps({"1": "Sağ ol!"})
    assert yc.cevaplar_yaz(yorumlar[:1], "arena_top", "tr", "", yazici=hep_bos) == {}


def test_yeni_video_varsa_yorumlara_daha_sik_bakilir(tmp_path, monkeypatch):
    import time
    from klipci import uygulama
    u = uygulama.Uygulama.__new__(uygulama.Uygulama)

    class P:
        def __init__(self, t):
            self.t = t

        def _oku(self):
            return {"a": {"t": self.t}}
    u.performans = P(time.time() - 3600)
    assert u._yorum_cevap_araligi() == 15 * 60
    u.performans = P(time.time() - 6 * 3600)
    assert u._yorum_cevap_araligi() == 40 * 60


def test_cevap_once_anlam_sonra_cevap_bicimi():
    from klipci import yorum_cevap as yc
    yorumlar = [{"id": "1", "kim": "ali", "metin": "aga ateş yine kazandı 🙄"}]
    gorulen = {}

    def yazici(istem):
        gorulen["i"] = istem
        return json.dumps({"1": {"anlam": "ateşin hep kazanmasından sıkılmış",
                                 "cevap": "Haklısın, ateş biraz fazla kazanıyor 😅 Sence onu hangi top durdurur?"}})
    c = yc.cevaplar_yaz(yorumlar, "arena_top", "tr", "ateş vs buz", yazici=yazici)
    assert c == {"1": "Haklısın, ateş biraz fazla kazanıyor 😅 Sence onu hangi top durdurur?"}
    assert "sarcasm" in gorulen["i"] and '"anlam"' in gorulen["i"]


def test_sohbetin_devami_ve_cevap_bekleyen_once():
    from klipci.uygulama import Uygulama
    lst = [
        {"plat": "instagram", "id": "a", "kim": "ali", "metin": "çok iyi", "t": "1", "_t": 10, "yanitlar": []},
        {"plat": "instagram", "id": "b", "kim": "veli", "metin": "ateş kazanır", "t": "2", "_t": 20,
         "yanitlar": [{"id": "b1", "kim": "kanalim", "metin": "Sence neden?", "t": "3"},
                      {"id": "b2", "kim": "veli", "metin": "çünkü çok hızlı", "t": "4"}]},
        {"plat": "youtube", "id": "c", "kim": "ayse", "metin": "neden hiç cevap vermiyorsun", "t": "5", "_t": 5,
         "yanitlar": []},
        {"plat": "instagram", "id": "d", "kim": "can", "metin": "x", "t": "6", "_t": 30,
         "yanitlar": [{"id": "d1", "kim": "kanalim", "metin": "a", "t": "7"}, {"id": "d2", "kim": "can", "metin": "b"},
                      {"id": "d3", "kim": "kanalim", "metin": "c", "t": "8"}, {"id": "d4", "kim": "can", "metin": "d"},
                      {"id": "d5", "kim": "kanalim", "metin": "e", "t": "9"}, {"id": "d6", "kim": "can", "metin": "f"}]},
    ]
    yapilan = {"instagram:b": 1.0, "instagram:d": 1.0}
    out = Uygulama._yorum_adaylari(lst, {"kanalim"}, yapilan)
    idler = [y["id"] for y in out]
    assert idler[0] == "c"                                   # "neden cevap vermiyorsun" en önce
    assert "b2" in idler and "a" in idler and "b" not in idler
    b2 = next(y for y in out if y["id"] == "b2")
    assert b2["ust_id"] == "b" and ("SEN", "Sence neden?") in b2["sohbet"]
    assert "d6" not in idler                                 # 3 cevabımız olan dizide yazışma durur


def test_sohbet_istemde():
    from klipci import yorum_cevap as yc
    gor = {}

    def yazici(istem):
        gor["i"] = istem
        return json.dumps({"b2": {"anlam": "hızlı olduğu için", "cevap": "Hız gerçekten büyük avantaj ⚡ Buz onu yavaşlatabilir mi?"}})
    c = yc.cevaplar_yaz([{"id": "b2", "kim": "veli", "metin": "çünkü çok hızlı",
                          "sohbet": [("veli", "ateş kazanır"), ("SEN", "Sence neden?")]}], "arena_top", "tr", yazici=yazici)
    assert c["b2"].startswith("Hız") and "SEN: Sence neden?" in gor["i"] and "neden cevap vermiyorsun" in gor["i"]


def test_istenen_dovus_yayinlaninca_isteyene_haber(tmp_path, monkeypatch):
    import time as _t
    from test_komut import _app
    from klipci import paylas
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku()
    d["istek_haber"] = {"H1": {"hesap": "ARENA4", "plat": "facebook", "id": "c9", "kim": "ali", "t": _t.time()},
                        "H2": {"hesap": "ARENA4", "plat": "facebook", "id": "c8", "kim": "veli", "t": _t.time()}}
    u._durum_yaz(d)
    giden = []
    monkeypatch.setattr(paylas, "fb_cevapla", lambda fb, yid, m: giden.append((yid, m)) or "r1")
    monkeypatch.setattr(paylas, "Facebook", lambda tok: object())
    hesaplar = {"ARENA4": {"ad": "ARENA4", "dil": "tr", "facebook_token": "T"}}
    yapilan, ozet = {}, {"cevap": 0}
    u._istek_haberleri({"H1": {"kimlik": {"facebook": "v1"}}, "H2": {}}, hesaplar, yapilan, ozet)
    assert [g[0] for g in giden] == ["c9"] and "yayında" in giden[0][1] and ozet["cevap"] == 1
    assert "H2" in u._durum_oku()["istek_haber"] and "H1" not in u._durum_oku()["istek_haber"]   # H2 henüz paylaşılmadı
    u._istek_haberleri({"H1": {"kimlik": {"facebook": "v1"}}, "H2": {}}, hesaplar, yapilan, ozet)
    assert len(giden) == 1                                                        # bir kez


def test_ilk_yorum_genelse_bir_kez_daha_ister_sonucu_soyleyeni_atar():
    from klipci import yorum_cevap as yc
    cevaplar = iter(["Sence kim kazanır? 🔥", "Kara Delik mi Zar mı ayakta kalır? 🎲"])
    istemler = []

    def yaz(i):
        istemler.append(i)
        return next(cevaplar)
    q = yc.ilk_yorum("arena_top", "tr", konu="Ateş vs Ayna vs Kara Delik vs Zar", yazici=yaz)
    assert q.startswith("Kara Delik") and len(istemler) == 2 and "too generic" in istemler[1]
    # sonucu söyleyen yorum asla gitmez
    q = yc.ilk_yorum("arena_top", "tr", konu="Ateş vs Zar", yazici=lambda i: "Zar kazandı, şaşırdın mı? 🎲")
    assert q in yc.ILK_YORUM["arena"]["tr"]


def test_istenen_videonun_ilk_yorumunda_isteyene_tesekkur(tmp_path, monkeypatch):
    import time
    from test_komut import _app
    from klipci import paylas
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_hesaplar", lambda **k: [{"ad": "ARENA4", "arena": "top", "dil": "tr",
                                                      "facebook_token": "x"}])
    monkeypatch.setattr(u.performans, "_oku", lambda: {
        "h1": {"hesap": "ARENA4", "t": time.time() - 3600, "kimlik": {"facebook": "1234567_89"}}})
    d = u._durum_oku()
    d["istek_kim"] = {"h1": {"kim": "HuseyinG", "t": time.time()}}
    u._durum_yaz(d)
    monkeypatch.setattr(u, "_yorum_cek", lambda plat, kimlik, hesap, *_: [])
    monkeypatch.setattr(u, "_meta_dinleniyor", lambda: False)
    monkeypatch.setattr(paylas, "Facebook", lambda *a, **k: object())
    giden = []
    monkeypatch.setattr(paylas, "fb_yorum_yaz", lambda f, v, m: giden.append((v, m)) or "c9")
    monkeypatch.setattr(time, "sleep", lambda s: None)
    u._yorum_cevap_tur()
    assert giden and giden[0][1].startswith("Bu kapışmayı HuseyinG istedi 🙌 ")


def test_arena_cevap_isteminde_kanaldaki_karakterler_var():
    from klipci import yorum_cevap as yc
    istem = yc._istem([{"id": "1", "metin": "goku vs ateş yapın"}], "arena_top", "tr", "")
    assert "only these can fight" in istem and "ATEŞ" in istem
    assert "only these can fight" not in yc._istem([{"id": "1", "metin": "harika"}], "hikaye", "tr", "")


def test_hikaye_cevabinda_yayin_duzeni_notu(tmp_path, monkeypatch):
    from test_komut import _app
    from klipci import yorum_cevap as yc
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku()
    d["hikaye_havuz"] = {"HIKAYE_TR": {"aktif": {"a": {}, "b": {}, "c": {}}}}
    u._durum_yaz(d)
    not_ = u._yorum_ek_not({"ad": "HIKAYE_TR", "arena": "hikaye", "dil": "tr"})
    assert "rotating between 3 series" in not_ and "never promise" in not_
    assert u._yorum_ek_not({"ad": "ARENA4", "arena": "top", "dil": "tr"}) == ""
    assert not_ in yc._istem([{"id": "1", "metin": "devamı ne zaman"}], "hikaye", "tr", "", not_)


def test_yorum_raporunda_botun_kendi_yorumu_yok(tmp_path, monkeypatch):
    import time
    from test_komut import _app
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u.performans, "_oku", lambda: {"h1": {"hesap": "ARENA4", "t": time.time() - 3600,
                                                              "yayinci": "arena0",
                                                              "kimlik": {"instagram": "m1", "threads": "t1"}}})
    (u.kok / "yorum_cevaplanan.json").write_text(json.dumps({"threads:q9": "kendi"}), encoding="utf-8")
    yor = {"instagram": [{"id": "a1", "kim": "brawlverse.balls", "metin": "Sence kim alır?", "begeni": 0},
                         {"id": "a2", "kim": "veli", "metin": "zar kazanır", "begeni": 0}],
           "threads": [{"id": "q9", "kim": "baska_ad", "metin": "Sence kim alır?", "begeni": 0}]}
    monkeypatch.setattr(u, "_yorum_cek", lambda plat, kimlik, hesap, *_: yor[plat])
    r = u._yorum_raporu()
    assert "veli" in r and "zar kazanır" in r
    assert "Sence kim alır" not in r
