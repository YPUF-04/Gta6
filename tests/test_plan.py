import json
from datetime import date, datetime

from klipci.plan import Planlayici, saatler_sec


def test_saatler_her_gun_farkli_ve_yayilmis():
    a = saatler_sec(5, date(2026, 11, 20))
    b = saatler_sec(5, date(2026, 11, 21))
    assert len(a) == 5 and a != b and a == sorted(a)
    assert a[0] < "13:00" and a[-1] >= "17:00"


def test_bugun_gecmis_saat_yok():
    s = saatler_sec(5, date(2026, 11, 20), datetime(2026, 11, 20, 18, 0))
    assert all(x >= "18:05" for x in s)


def _klip(kok, hesap, ad, puan):
    k = kok / "hazir" / hesap / ad
    k.mkdir(parents=True)
    (k / f"{ad}.mp4").write_bytes(b"x")
    (k / "bilgi.json").write_text(json.dumps({"puan": puan, "surum": "t", "sure": 30}))


def test_plan_en_iyileri_secer(tmp_path):
    for i, (y, p) in enumerate([("kai", 9), ("kai", 8.5), ("xqc", 7), ("n3on", 3), ("kai", 2), ("speed", 6)]):
        _klip(tmp_path, "TR", f"20261119_1{i}0000_{y}_TR", p)
    pl = Planlayici(tmp_path)
    g = pl.plan_yap(date(2026, 11, 20), ["TR"], 4)
    secilen = [i["hid"] for i in g["TR"]]
    assert len(secilen) == 4
    assert not any("n3on" in h or "_kai_TR" in h and "140000" in h for h in secilen)
    assert len(pl.stok("TR")) == 2
    # tekrar çağırınca aynı plan kalır
    assert [i["hid"] for i in pl.plan_yap(date(2026, 11, 20), ["TR"], 4)["TR"]] == secilen
    gelen = pl.zamani_gelenler(datetime(2026, 11, 20, 23, 59))
    assert len(gelen) == 4
    pl.paylasildi("TR", secilen[0])
    assert (tmp_path / "paylasildi" / "TR" / secilen[0]).exists()
    assert len(pl.zamani_gelenler(datetime(2026, 11, 20, 23, 59))) == 3


def test_tam_otomatik_en_iyiyi_secer(tmp_path, monkeypatch):
    import json
    from datetime import date, datetime
    from tests.test_komut import _app
    u = _app(tmp_path, monkeypatch)

    def klip(yer, ad, puan):
        k = (u.klasor / yer / ad) if yer == "bekleyen" else (u.klasor / "hazir" / "EN" / ad)
        k.mkdir(parents=True)
        (k / "a.mp4").write_bytes(b"x")
        (k / "bilgi.json").write_text(json.dumps({"puan": puan, "surum": "t", "sure": 30}))
    klip("bekleyen", "20261122_100000_kai_EN", 9.1)      # onaylanmamış ama çok iyi
    klip("hazir", "20261122_100100_xqc_EN", 8.0)         # senin ✅ bastığın (+0.5 = 8.5)
    klip("bekleyen", "20261122_100200_abc_EN", 6.0)      # 7'nin altı: asla
    assert u._en_iyi_aday("EN") == "20261122_100000_kai_EN"
    u._hazira_al("20261122_100000_kai_EN")
    assert (u.klasor / "hazir" / "EN" / "20261122_100000_kai_EN").exists()
    # saatler boş açılır, klip saati gelince seçilir
    g = u.plan.plan_yap(date(2026, 11, 22), ["EN"], 5, datetime(2026, 11, 22, 8, 0), 3, otomatik=True)
    assert len(g["EN"]) == 5 and all(it["hid"] == "" for it in g["EN"])
    u.plan.ata("2026-11-22", "EN", g["EN"][0]["saat"], "20261122_100000_kai_EN")
    assert u.plan.planli_mi("20261122_100000_kai_EN")
    assert u._en_iyi_aday("EN") == "20261122_100100_xqc_EN"   # planlanan tekrar seçilmez


def test_merge_simulasyonu_boss_ve_olaylar():
    from klipci.merge import BOSS, simule
    kareler, olaylar = simule(20, 3)
    assert len(kareler) == 20 * 30
    assert any(tur == "birles" for _, tur, _ in olaylar)
    assert kareler[-1][1] > 0                      # skor arttı
    assert all(0 <= sv <= BOSS for top, _ in kareler for *_x, sv, _y in top)


def test_sekme_buyume_egrisi():
    from klipci.sekme import simule
    _, olaylar = simule(50, 4)
    esik = {v: t for t, tur, v in olaylar if tur == "esik"}
    assert 4 < esik[10] < 14 and 14 < esik[100] < 24 and 25 < esik[1000] < 36
    assert any(tur == "tasti" for _, tur, _ in olaylar)


def test_sarkac_bloklar_yapisir():
    from klipci.sarkac import simule
    kareler, olaylar = simule(20, 1)
    assert kareler[-1][6] > 5 and sum(1 for _, tur, _ in olaylar if tur == "yapisti") == kareler[-1][6]


def test_en_guzel_secim_ayni_yayinciyi_art_arda_vermez(tmp_path, monkeypatch):
    """Bugün az önce kai gittiyse, kai'nin biraz daha yüksek puanlı klibi yerine başka yayıncının güzel klibi gider."""
    import json
    from datetime import datetime
    from tests.test_komut import _app
    u = _app(tmp_path, monkeypatch)
    for ad, puan in (("20261122_100000_kai_EN", 8.6), ("20261122_100100_xqc_EN", 8.2)):
        k = u.klasor / "bekleyen" / ad
        k.mkdir(parents=True)
        (k / "a.mp4").write_bytes(b"x")
        (k / "bilgi.json").write_text(json.dumps({"puan": puan, "surum": "t", "sure": 30}))
    assert u._en_iyi_aday("EN") == "20261122_100000_kai_EN"
    gun = datetime.now().date().isoformat()
    u.plan.ekle(datetime.now().date(), "EN", "20261122_090000_kai_EN", "09:00", "gonderildi")
    hid, neden = u._en_iyi_aday("EN", True)
    assert hid == "20261122_100100_xqc_EN" and gun


def test_eski_surum_ve_kisa_klip_secilmez(tmp_path, monkeypatch):
    import json
    from tests.test_komut import _app
    u = _app(tmp_path, monkeypatch)
    for ad, b in (("20261122_100000_eski_EN", {"puan": 9.5}),
                  ("20261122_100100_kisa_EN", {"puan": 9.4, "surum": "x", "sure": 13.9}),
                  ("20261122_100200_iyi_EN", {"puan": 8.0, "surum": "x", "sure": 30})):
        k = u.klasor / "bekleyen" / ad
        k.mkdir(parents=True)
        (k / "a.mp4").write_bytes(b"x")
        (k / "bilgi.json").write_text(json.dumps(b))
    assert u._en_iyi_aday("EN") == "20261122_100200_iyi_EN"


def test_trend_yayinci_puani_ve_etiketler(tmp_path):
    import httpx
    from klipci.trend import Trend

    def cevap(req):
        if req.url.path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}]})
        return httpx.Response(200, json={"items": [
            {"id": "a", "snippet": {"title": "Kai Cenat loses it in GTA 6 #gta6 #kaicenat", "channelTitle": "Clips",
                                    "description": "", "tags": []},
             "statistics": {"viewCount": "2500000"}, "contentDetails": {"duration": "PT34S"}},
            {"id": "b", "snippet": {"title": "cooking video", "channelTitle": "x", "description": ""},
             "statistics": {"viewCount": "9"}, "contentDetails": {"duration": "PT20S"}}]})
    t = Trend(tmp_path / "trend.json")
    assert t.eski_mi()
    n = t.guncelle("tok", sorgular=("GTA 6",), http=httpx.Client(transport=httpx.MockTransport(cevap)))
    assert n == 1 and not t.eski_mi()
    assert t.yayinci_puani("kaicenat", "Kai Cenat") == 1.0
    assert t.yayinci_puani("xqc") == 0.0
    assert "#gta6" in t.populer_etiketler()
    assert "34 sn" in t.ozet(["kaicenat"])
    assert Trend(tmp_path / "trend.json").videolar   # diske yazıldı


def test_yorum_istekleri_puani_artirir(tmp_path):
    from klipci.trend import Trend
    t = Trend(tmp_path / "trend.json")
    say = t.yorumlardan_istek(["Eray yap lütfen", "more ERAY", "kai cenat pls", "güzel"], ["Eray", "Kai Cenat", "xqc"])
    assert say == {"eray": 2, "kai cenat": 1}
    assert t.yayinci_puani("eray") == 1.0
    t.veri["videolar"] = [{"baslik": "x", "kanal": "y", "aciklama": "", "etiket": [], "izlenme": 5, "sure": 30}]
    assert "Yorumlarda istenen" in t.ozet()


def test_aciklamada_etkilesim_sorusu_var():
    from klipci import aciklama
    from klipci.kesif import Kanal
    from klipci.yazar import platform_metinleri
    v = aciklama.yaz("tr", "Eray", "kick", [], 5.0, "komik", "x")
    assert v["soru"] in aciklama.SORU["tr"]
    pm = platform_metinleri(v, Kanal("kick", "eray", "Eray"), "tr")
    assert v["soru"] in pm["instagram"]


def test_ab_testi_kazanani_secer(tmp_path):
    import random
    import time
    from klipci.performans import Performans
    p = Performans(tmp_path / "ist.json")
    d = {}
    for i in range(12):
        duzen = "yarim" if i % 2 else "pip"
        izl = 1000 if duzen == "yarim" else 200
        d[f"20261120_10{i:02d}00_x_EN"] = {"hesap": "EN", "yayinci": "x", "t": time.time() - 3 * 86400,
                                           "sayilar": {"youtube": {"izlenme": izl}}, "deney": {"duzen": duzen},
                                           "kimlik": {"youtube": str(i)}}
    p._yaz(d)
    s = p.deney_sonucu("duzen")
    assert s["yarim"][0] > s["pip"][0] and s["yarim"][1] == 6
    rnd = random.Random(1)
    # "yuz" hiç denenmedi: önce o denenir
    assert p.deney_sec("duzen", ["yarim", "pip", "yuz"], rnd=rnd) == "yuz"
    secimler = [p.deney_sec("duzen", ["yarim", "pip"], rnd=rnd) for _ in range(200)]
    assert 0.65 < secimler.count("yarim") / 200 < 0.85        # çoğunlukla kazanan, biraz keşif
    assert "A/B testleri" in p.rapor(30)


def test_kamerali_klipler_one_alinir(tmp_path):
    import time
    from klipci.performans import Performans
    p = Performans(tmp_path / "ist.json")
    assert p.kamera_carpani() == 1.0          # veri yok: etkisiz
    d = {}
    for i in range(12):
        duzen = "yarim" if i % 2 else "tweet"
        izl = 1000 if duzen == "yarim" else 400
        d[f"20261120_10{i:02d}00_x_TR"] = {"hesap": "TR", "yayinci": "x", "t": time.time() - 3 * 86400,
                                           "sayilar": {"youtube": {"izlenme": izl}}, "deney": {"duzen": duzen},
                                           "kimlik": {"youtube": str(i)}}
    p._yaz(d)
    assert p.kamera_carpani() == 1.5          # 2.5 kat ama üst sınır 1.5
    for ad, puan, kam in [("20261119_100000_a_TR", 8, False), ("20261119_110000_b_TR", 6, True)]:
        _klip(tmp_path, "TR", ad, puan)
        b = tmp_path / "hazir" / "TR" / ad / "bilgi.json"
        v = json.loads(b.read_text()); v["facecam"] = kam; b.write_text(json.dumps(v))
    pl = Planlayici(tmp_path)
    assert pl.stok("TR")[0][0].name.startswith("20261119_100000")   # kamera çarpanı yokken puan kazanır
    pl.kamera = p.kamera_carpani
    s = pl.stok("TR")
    assert s[0][0].name.startswith("20261119_110000") and s[0][1] == 9.0


def test_hikaye_cizim_payi_izlenmeye_gore(tmp_path, monkeypatch):
    import time
    from test_komut import _app
    u = _app(tmp_path, monkeypatch)
    assert u._hikaye_agirlik(["HIKAYE_TR", "HIKAYE_EN"]) == {"HIKAYE_TR": 1.0, "HIKAYE_EN": 1.0}   # veri yok: eşit
    d = {}
    for i in range(10):
        hes = "HIKAYE_TR" if i % 2 else "HIKAYE_EN"
        d[f"h{i}"] = {"hesap": hes, "yayinci": "hikaye", "t": time.time() - 86400,
                      "sayilar": {"instagram": {"izlenme": 550 if hes == "HIKAYE_TR" else 100}}}
    u.performans._yaz(d)
    a = u._hikaye_agirlik(["HIKAYE_TR", "HIKAYE_EN"])
    assert a["HIKAYE_TR"] == 1.0 and a["HIKAYE_EN"] == 0.25      # 100/550 ama en az 0.25


def test_arena_yedekli_uretir(tmp_path, monkeypatch):
    from test_komut import _app
    u = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(u, "_hesaplar", lambda **k: [{"ad": "ARENA4", "arena": "top"}])
    monkeypatch.setattr(u, "_kalan_saat", lambda ad: 0)
    monkeypatch.setattr(u, "_hazir_sayisi", lambda ad: 2)
    assert u._arena_eksik() == ["ARENA4"]          # bugünkü saatler dolu ama 3 yedek yok: üretmeye devam
    monkeypatch.setattr(u, "_hazir_sayisi", lambda ad: 3)
    monkeypatch.setattr(u, "_arena_turnuva_istegi", lambda ad: None)   # bekleyen izleyici isteği yok
    assert u._arena_eksik() == []
    monkeypatch.setattr(u, "_arena_turnuva_istegi", lambda ad: {"id": "x", "kisiler": ["fire", "mirror", "blackhole", "dice"]})
    assert u._arena_eksik() == ["ARENA4"]          # izleyici isteği bekliyor: havuz dolu olsa da üret


def test_hep_az_izlenen_yayinci_cok_geride(tmp_path):
    import time
    from klipci.performans import Performans
    p = Performans(tmp_path / "ist.json")
    d = {}
    for i in range(9):
        y = "zayif" if i < 3 else "iyi"
        d[f"h{i}"] = {"hesap": "TR", "yayinci": y, "t": time.time() - 86400,
                      "sayilar": {"instagram": {"izlenme": 15 if y == "zayif" else 900}}}
    p._yaz(d)
    assert p.yayinci_carpani("zayif") == 0.6 and p.yayinci_carpani("iyi") == 1.3
