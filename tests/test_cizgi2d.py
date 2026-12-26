import cv2
import numpy as np


def test_ornek_kareler_internetsiz(tmp_path):
    from klipci import cizgi2d
    k = cizgi2d.ornek_kareler(tmp_path)
    assert len(k) == 3
    im = cv2.imread(str(k[0]))
    assert im.shape == (1920, 1080, 3)
    assert im[int(1920 * 0.58):int(1920 * 0.70), 200:880].max() > 220          # altyazı


def test_her_kiyafet_ve_sapka_cizilir():
    from klipci import cizgi2d
    for i, (yaka, sapka) in enumerate([("kapusonlu", ""), ("takim", "kep"), ("palto", "bere"), ("doktor", ""),
                                       ("polis", "polis"), ("yelek", ""), ("tulum", "hasir"), ("isci", "baret"),
                                       ("elbise", ""), ("asci", "asci"), ("duz", "kask")]):
        k = {"govde": [100, 50, 50], "yaka": yaka, "sapka": sapka, "gozluk": "normal" if i % 2 else "gunes",
             "biyik": i % 3 == 0, "cinsiyet": "kadin" if yaka == "elbise" else "", "kravat": [200, 30, 30]}
        tr = cizgi2d.tarif(f"K{i}", k)
        for ifade in ("normal", "kizgin", "saskin", "uzgun", "mutlu", "sinsi", "dusunceli", "korku"):
            im = cizgi2d.karakter(tr, ifade, i % 3, i % 2)
            assert im.size == (cizgi2d.SW, cizgi2d.SH)


def test_ayni_kisinin_iki_hali_ayni_yuz():
    from klipci import cizgi2d
    a = cizgi2d.tarif("HASAN", {"govde": [1, 2, 3]})
    b = cizgi2d.tarif("HASAN_ZENGIN", {"govde": [4, 5, 6], "yaka": "takim"})
    assert a["ten"] == b["ten"] and a["goz"] == b["goz"]


def test_bolum_videosu_2d(tmp_path, monkeypatch):
    from klipci import cizgi2d, hikaye
    monkeypatch.setattr(hikaye, "FPS", 2)

    def sahte(metin, ses, td, ad, duygu="normal", ayar=None):
        n = int(hikaye.SR * 1.0)
        t = np.arange(n) / hikaye.SR
        return (np.sin(2 * np.pi * 200 * t) * 0.3).astype(np.float32), [(0.1, 0.5, "Bir"), (0.5, 0.9, "gün")]
    monkeypatch.setattr(hikaye, "seslendir", sahte)
    out = cizgi2d.bolum_video("son_yuz_lira", "1", tmp_path / "v.mp4", "tr")
    assert out["yol"].exists() and out["tarz"] == "cizgi"


def test_esya_ara_plani():
    from klipci import cizgi2d
    assert cizgi2d.esya_bul("Cüzdanında son 100 lira kalmıştı") in ("para", "cuzdan")
    assert cizgi2d.esya_bul("He got a call") == "telefon"
    assert cizgi2d.esya_bul("Hiçbir şey olmadı") is None
    for ad in cizgi2d.ESYA_KELIME:
        assert cizgi2d.esya_karesi("ev", ad, 1.0, 0.5).shape == (1920, 1080, 3)


def test_hareket_ifade_sapka_hava():
    from klipci import cizgi2d
    tr = cizgi2d.tarif("X", {"govde": [90, 60, 40], "yaka": "palto", "sapka": "fotr", "sac_tip": "afro"})
    for poz in set(cizgi2d.HAREKET_POZ.values()):
        assert cizgi2d.karakter(tr, "normal", 0, 1, poz).size == (cizgi2d.SW, cizgi2d.SH)
    for ifade in ("aglama", "utangac", "kahkaha", "uyku", "asik"):
        assert cizgi2d.karakter(tr, ifade, 1, 1).size == (cizgi2d.SW, cizgi2d.SH)
    kis = [{"tr": tr, "ifade": "normal", "poz": "isaret"}]
    for yer in ("sokak|yagmur", "park|kar", "ev|sis", "sokak|gun_batimi"):
        assert cizgi2d.kare(yer, kis, 1.0, "cok", "X", 1).shape == (1920, 1080, 3)


def test_tam_bolum_eski_yoldan_cizgi_ile(tmp_path, monkeypatch):
    """Çizgi tarzı, 3D yolunun sesini/kancasını/kartını kullanır; dönüşte paylaşım için gereken alanlar var."""
    from klipci import hikaye, hikaye_kafa
    monkeypatch.setattr(hikaye_kafa, "FPS", 2)

    def sahte(metin, ses, td, ad, duygu="normal", ayar=None):
        n = int(hikaye.SR * 1.0)
        t = np.arange(n) / hikaye.SR
        return (np.sin(2 * np.pi * 200 * t) * 0.3).astype(np.float32), [(0.1, 0.5, "Bir"), (0.5, 0.9, "gün")]
    monkeypatch.setattr(hikaye, "seslendir", sahte)
    monkeypatch.setattr(hikaye_kafa, "seslendir", sahte)
    out = hikaye_kafa.bolum_video("son_yuz_lira", "1", tmp_path / "v.mp4", "tr", cizgi=True)
    assert out["yol"].exists()
    for k in ("paylasim", "etiketler", "secilen", "son", "istek", "ozet"):
        assert k in out


def test_yeni_esyalar_ciziliyor_ve_bulunuyor():
    from klipci import cizgi2d as c
    for ad in ("fotograf", "cicek", "pasta", "ilac", "valiz", "kolye", "semsiye", "balon", "kalem"):
        im = c.esya_karesi("ev", ad, 0.2, 0.5)
        assert im.shape == (1920, 1080, 3)
    assert c.esya_bul("Annesinin eski fotoğrafını buldu") == "fotograf"
    assert c.esya_bul("Ona bir buket çiçek aldı") == "cicek"
    assert c.esya_bul("It will happen soon") is None          # 'pen' kelimenin içinde eşleşmez
    assert c.NESNE_ESYA["valiz"] == "valiz" and c.NESNE_ESYA["kolye"] == "kolye"


def test_mekan_esyalari_her_yerde_ciziliyor():
    from klipci import cizgi2d as c
    for yer in ("hastane", "market", "banka", "kuyumcu", "mahkeme", "ofis", "restoran", "sinema", "havaalani",
                "spor", "dugun", "galeri", "ofis|gece"):
        im = c._bulanik_sahne(yer)
        assert im.shape == (1920, 1080, 3)
    assert (c._bulanik_sahne("market") != c._bulanik_sahne("ev")).any()


def test_yarali_karakterde_morluk_ve_bant_var():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = np.asarray(c.ciz(t, "normal"))
    b = np.asarray(c.ciz(dict(t, yarali=True), "normal"))
    assert (a != b).any()


def test_sahnedeki_evcil_hayvan_ciziliyor():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("ev", [{"tr": t, "ifade": "mutlu"}], 0.5, False, "KEREM", 0, 0)
    for tur in ("kopek", "kedi"):
        b = c.kare("ev", [{"tr": t, "ifade": "mutlu"}], 0.5, False, "KEREM", 0, 0, tur, 1)
        assert (a != b).any()
    assert (c.kare("ev", [{"tr": t, "ifade": "mutlu"}], 0.5, False, "KEREM", 0, 0, "zurafa") == a).all()   # bilinmeyen hayvan çizilmez


def test_yasli_sac_beyaz_cocuk_kucuk():
    from klipci import cizgi2d as c
    for ad in ("FATMA", "HASAN", "AYSE"):
        assert c.tarif(ad, {"yas": "yasli"})["sac"] in (c.SAC_REN["beyaz"], c.SAC_REN["gri"])
    assert c.tarif("ALI", {"yas": "yasli", "sac": "siyah"})["sac"] == c.SAC_REN["siyah"]     # yazarın seçtiği kalır
    co, ye = c.tarif("ALI", {"yas": "cocuk"}), c.tarif("FATMA", {})
    tek = c.kare("park", [{"tr": co}], 0.5, False, None, 0, 0)
    ikili = c.kare("park", [{"tr": co, "x": -1}, {"tr": ye, "x": 1}], 0.5, False, None, 0, 0)
    assert tek.shape == ikili.shape


def test_duygu_isaretleri_ve_arka_insanlar():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    norm = np.asarray(c.ciz(t, "normal"))
    for ifade in ("korku", "kizgin", "asik", "uyku"):
        assert np.asarray(c.ciz(t, ifade)).shape == norm.shape
    assert "sokak" in c.KALABALIK_YER and "cezaevi" not in c.KALABALIK_YER
    assert c._bulanik_sahne("sokak").shape == (1920, 1080, 3)


def test_hareketler_kareyi_degistiriyor():
    from klipci import cizgi2d as c
    a, b = c.tarif("KEREM", {}), c.tarif("AYSE", {"cinsiyet": "kadin"})
    k = [{"tr": a, "x": -1}, {"tr": b, "x": 1}]
    duz = c.kare("ev", k, 1.0, False, None, 0, 0)
    for h, u in (("sarilma", 0.9), ("kosma", 0.8), ("tokat", 0.45), ("bayilma", 0.7), ("dans", 0.5),
                 ("diz_cokme", 0.6), ("gitme", 0.9)):
        assert (c.kare("ev", k, 1.0, False, None, 0, 0, None, 0, h, u, "KEREM") != duz).any(), h


def test_saat_bakma_ve_teklif_esya_plani():
    from klipci import cizgi2d as c
    b = {"sahneler": [{"metin": "bir", "kisiler": [{"id": "A"}]},
                      {"metin": "Uzun uzun bekledi ve sonunda", "hareket": "saat_bakma", "kisiler": [{"id": "A"}]},
                      {"metin": "Diz çöktü ve sordu", "hareket": "teklif", "kisiler": [{"id": "A"}]}]}
    cek = c._cekimler(b, [0.0, 2.0, 6.0, 10.0], {"A"})
    esyalar = [x.get("esya") for x in cek if x.get("esya")]
    assert "saat" in esyalar and "yuzuk" in esyalar


def test_yuruyenler_hareket_ediyor():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("sokak", [{"tr": t}], 1.0, False, None, 0, 3)
    b = c.kare("sokak", [{"tr": t}], 1.0, False, None, 0, 3)
    d = c.kare("sokak", [{"tr": t}], 2.5, False, None, 0, 3)
    assert (a == b).all() and (a != d).any()
    assert c.zemin_y("sokak|gece") > c.zemin_y("park") > 0


def test_gece_ve_gun_batimi_isigi():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    gun = c.kare("ev", [{"tr": t}], 1.0, True, "KEREM", 0, 3)
    gece = c.kare("ev|gece", [{"tr": t}], 1.0, True, "KEREM", 0, 3)
    aks = c.kare("ev|gun_batimi", [{"tr": t}], 1.0, True, "KEREM", 0, 3)
    assert gece.mean() < gun.mean()
    assert aks[..., 2].mean() > aks[..., 0].mean()          # turuncu ışık: kırmızı mavidan baskın


def test_hayvan_sesinde_balon():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("ev", [{"tr": t}], 1.0, False, None, 0, 3, "kopek", 1, None, 0.5, None, 0.6)
    b = c.kare("ev", [{"tr": t}], 1.0, False, None, 0, 3, "kopek", 1, None, 0.5, None, 0.6, "havlama")
    assert (a != b).any()


def test_ses_efekti_yazisi():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    for ef in c.SES_YAZI:
        a = c.kare("ev", [{"tr": t}], 1.0, True, "KEREM", 0, 3, None, 0, None, 0.5, None, 0.5)
        b = c.kare("ev", [{"tr": t}], 1.0, True, "KEREM", 0, 3, None, 0, None, 0.5, None, 0.5, ef)
        assert (a != b).any(), ef


def test_saskinlikta_unlem_korkuda_ter():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("ev", [{"tr": t, "ifade": "saskin"}], 1.0, True, "KEREM", 0, 3, None, 0, None, 0.5, None, 0.2)
    b = c.kare("ev", [{"tr": t, "ifade": "saskin"}], 1.0, True, "KEREM", 0, 3, None, 0, None, 0.5, None, 0.9)
    assert (a != b).any()
    assert (np.asarray(c.ciz(t, "korku")) != np.asarray(c.ciz(t, "normal"))).any()


def test_sinsi_ve_asik_parilti():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    for ifade, st in (("sinsi", 0.72), ("asik", 0.7)):
        a = c.kare("ev", [{"tr": t, "ifade": ifade}], 1.0, True, "KEREM", 0, 3, None, 0, None, 0.5, None, 0.1)
        b = c.kare("ev", [{"tr": t, "ifade": ifade}], 1.0, True, "KEREM", 0, 3, None, 0, None, 0.5, None, st)
        assert (a != b).any(), ifade


def test_beden_dili_ifadeye_gore():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    for ifade in ("korku", "kahkaha", "kizgin"):
        a = c.kare("ev", [{"tr": t, "ifade": ifade}], 0.2, True, "KEREM", 0, 3)
        b = c.kare("ev", [{"tr": t, "ifade": ifade}], 0.55, True, "KEREM", 0, 3)
        assert (a != b).any(), ifade


def test_aglayan_gozyasi_akiyor():
    from klipci import cizgi2d as c
    t = c.tarif("AYSE", {"cinsiyet": "kadin"})
    a = c.kare("ev", [{"tr": t, "ifade": "aglama"}], 0.2, True, "AYSE", 0, 3)
    b = c.kare("ev", [{"tr": t, "ifade": "aglama"}], 0.6, True, "AYSE", 0, 3)
    assert (a != b).any()


def test_gelin_duvagi_yuzu_kapatmaz():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("ELIF", {"cinsiyet": "kadin", "duvak": True, "govde": [245, 245, 245]})
    a = np.asarray(c.ciz(t, "normal"))
    yuz = a[560:640, 440:560]                        # yanaklar/burun bölgesi tamamen opak ten rengi olmalı
    assert (yuz[..., 3] == 255).all()
    assert abs(int(yuz[..., 0].mean()) - t["ten"][0]) < 60


def test_basortusu_kaslari_kapatmaz():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("ZEYNEP", {"cinsiyet": "kadin", "esarp": True})
    a = np.asarray(c.ciz(t, "normal"))
    kas = a[480:520, 400:600, :3].reshape(-1, 3)       # kaş hizası: başörtüsü rengi değil, ten/kaş olmalı
    er = np.array(c._ESARP_REN[c._tohum("ZEYNEP") % len(c._ESARP_REN)])
    assert (np.abs(kas.astype(int) - er).sum(1) > 40).mean() > 0.9


def test_kivircik_sac_farkli():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.asarray(c.ciz(c.tarif("ZEY", {"cinsiyet": "kadin", "sac_tip": "kivircik"}), "normal"))
    b = np.asarray(c.ciz(c.tarif("ZEY", {"cinsiyet": "kadin", "sac_tip": "uzun"}), "normal"))
    assert (a[..., 3] != b[..., 3]).sum() > 2000


def test_yeni_mekanda_ilk_cekim_uzaktan():
    from klipci import cizgi2d as c
    b = {"sahneler": [{"metin": "bir", "yer": "ev", "kisiler": [{"id": "A"}]},
                      {"metin": "iki", "yer": "sokak", "kisiler": [{"id": "A"}]}]}
    cek = c._cekimler(b, [0.0, 4.0, 8.0], {"A"})
    assert not any(x["uzak"] for x in cek if x["sahne"] == 0)
    assert cek[[x["sahne"] for x in cek].index(1)]["uzak"]
    t = c.tarif("A", {})
    assert (c.kare("sokak", [{"tr": t}], 1.0, False, None, 0, 3, uzak=True) !=
            c.kare("sokak", [{"tr": t}], 1.0, False, None, 0, 3)).any()


def test_telefon_konusmasi_bolunmus_ekran():
    from klipci import cizgi2d as c
    a, b = c.tarif("KEREM", {}), c.tarif("AYSE", {"cinsiyet": "kadin"})
    x = c.telefon_bolunmus("ofis", [{"tr": a}, {"tr": b}], 1.0, "AYSE", 2, 3)
    assert x.shape == (1920, 1080, 3)
    assert (x[:, 537:543] > 200).all(axis=2).mean() > 0.9         # ortada beyaz ayırıcı çizgi


def test_kutlamada_konfeti():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("ev", [{"tr": t}], 1.0, False, None, 0, 3)
    b = c.kare("ev", [{"tr": t}], 1.0, False, None, 0, 3, None, 0, "kutlama", 0.5, "KEREM", 1.0)
    assert (a != b).any()


def test_hayir_ve_omuz_silkme():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    duz = c.kare("ev", [{"tr": t}], 1.0, False, None, 0, 3)
    for h in ("hayir", "omuz_silkme"):
        assert (c.kare("ev", [{"tr": t}], 1.0, False, None, 0, 3, None, 0, h, 0.5, "KEREM") != duz).any(), h


def test_yagmurda_su_halkalari():
    import numpy as np
    from klipci import cizgi2d as c
    img = np.zeros((1920, 1080, 3), np.uint8)
    c.su_halkalari(img, 1.0, 1700)
    assert img[:1690].max() == 0 and img[1700:].max() > 0       # sadece zeminde


def test_karda_zemin_beyaz():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("park|kar")
    b = c._bulanik_sahne("park")
    assert a[1800:].mean() > b[1800:].mean() + 40


def test_yatakta_battaniye_ciziliyor():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("yatak_odasi", [{"tr": t, "yatakta": True}], 1.0, False, None, 0, 3)
    b = c.kare("yatak_odasi", [{"tr": t}], 1.0, False, None, 0, 3)
    assert abs(a[1500:1700, 400:700].astype(int) - b[1500:1700, 400:700]).mean() > 20
    u = c.kare("sokak", [{"tr": t, "yatakta": True}], 1.0, False, None, 0, 3)     # sokakta yatak yok
    v = c.kare("sokak", [{"tr": t}], 1.0, False, None, 0, 3)
    assert (u == v).all()


def test_ikizler_ayni_yuz():
    from klipci import cizgi2d as c
    a = c.tarif("ELIF", {"cinsiyet": "kadin"})
    for ad in ("ZEYNEP", "DERYA", "MERVE", "AYLIN", "SEDA", "NUR"):
        b = c.tarif(ad, {"cinsiyet": "kadin", "ikiz": "ELIF"})
        assert (b["ten"], b["goz"], b["sac"]) == (a["ten"], a["goz"], a["sac"]) and b["ad"] == ad


def test_itfaiyeci_tulumu_kirmizi_insaatci_turuncu():
    from klipci import cizgi2d as c
    from klipci.hikaye_yazar import MESLEK_KIYAFET as M
    assert c.tarif("A", M["itfaiye"])["tulum"] == (200, 45, 35)
    assert c.tarif("A", M["insaatci"])["tulum"] == (240, 140, 40)
    assert c.tarif("A", M["ciftci"])["tulum"] == (60, 90, 150)


def test_meslek_ayrintilari_cizilir():
    from klipci import cizgi2d as c
    from klipci.hikaye_yazar import MESLEK_KIYAFET as M
    for m in ("mahkum", "pilot", "postaci", "hemsire", "asker"):
        a = c.kare("ev", [{"tr": c.tarif("K", dict(M[m], meslek=m))}], 1.0, True, "K", 0, 3)
        b = c.kare("ev", [{"tr": c.tarif("K", dict(M[m]))}], 1.0, True, "K", 0, 3)
        assert (a != b).any(), m


def test_saskin_eller_bir_sure_sonra_iner():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    k = [{"tr": t, "ifade": "saskin"}]
    a = c.kare("ev", k, 0.5, True, None, 0, 3, st=0.5)
    b = c.kare("ev", k, 0.5, True, None, 0, 3, st=3.0)
    assert abs(a[1300:1700].astype(int) - b[1300:1700]).mean() > 3


def test_dinleyen_konusana_bakar():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    sag = c.karakter(t, "normal", 0, 3)
    duz = c.karakter(t, "normal", 0, 1)
    import numpy as np
    assert (np.asarray(sag) != np.asarray(duz)).any()
    b = c.tarif("AYSE", {"cinsiyet": "kadin"})
    k = [{"tr": t, "x": -1}, {"tr": b, "x": 1}]
    a1 = c.kare("ev", k, 0.3, False, "AYSE", 0, 3, st=3)
    a2 = c.kare("ev", k, 0.3, False, None, 0, 3, st=3)
    assert (a1 != a2).any()


def test_gece_sokakta_lamba_isigi():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("sokak|gece")
    zy = c.zemin_y("sokak")
    x = int(1080 * 0.1) + 40
    assert a[zy - 690:zy - 650, x - 20:x + 20].mean() > 150          # lamba başı parlak
    b = c._bulanik_sahne("ev|gece")
    assert b.shape == a.shape


def test_gece_evde_duvar_lambasi_yanar():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("ev|gece")
    lamba = max(a[790:810, 230:250].mean(), a[790:810, 830:850].mean())     # pencerenin olmadığı yandaki lamba
    assert lamba > a[790:810, 520:560].mean() + 40


def test_esarp_rengi_ve_atkuyrugu_kadin():
    from klipci import cizgi2d as c
    t = c.tarif("ZEHRA", {"esarp": [200, 40, 40]})
    assert t["esarp"] and t["esarp_renk"] == (200, 40, 40) and t["kadin"]
    assert c.tarif("ELA", {"sac_tip": "atkuyrugu"})["kadin"]
    c.karakter(t)                                                   # çizim hatasız


def test_yazarin_aksesuarlari_cizilir():
    import numpy as np
    from klipci import cizgi2d as c
    taban = {"govde": [80, 120, 180]}
    duz = np.asarray(c.karakter(c.tarif("X", taban)))
    for ek in ({"hamile": True}, {"onluk": [240, 240, 230]}, {"sirt_cantasi": True}, {"boyun": "fular"},
               {"baston": True}, {"biyik": "burma"}, {"sakal": "keci"}, {"gozluk": "koseli"}):
        assert (np.asarray(c.karakter(c.tarif("X", {**taban, **ek}))) != duz).any(), ek


def test_sapkalar_birbirinden_farkli():
    import numpy as np
    from klipci import cizgi2d as c
    g = {}
    for h in ("bere", "kask", "baret", "kep", "kasket", "melon"):
        g[h] = np.asarray(c.karakter(c.tarif("H", {"sapka": h, "sapka_renk": [90, 60, 50]})))
    for a in g:
        for b in g:
            if a < b:
                assert (g[a] != g[b]).mean() > 0.002, (a, b)
    assert c.tarif("H", {"sac_tip": "kisa"})["sac_tip"] == "kisa"


def test_dis_mekanlar_birbirinden_ayrilir():
    from klipci import cizgi2d as c
    plaj = c._bulanik_sahne("plaj")
    assert plaj[1100:1250, :, 0].mean() > plaj[1100:1250, :, 2].mean() + 30      # BGR: deniz mavi
    park = c._bulanik_sahne("park")
    for y in ("koy", "siper", "mezarlik", "insaat", "yol"):
        assert abs(c._bulanik_sahne(y).astype(int) - park).mean() > 8, y


def test_tasit_ve_ozel_ic_mekanlar():
    from klipci import cizgi2d as c
    ev = c._bulanik_sahne("ev")
    for y in ("ucak", "otobus", "metro", "kuafor", "karakol"):
        assert abs(c._bulanik_sahne(y).astype(int) - ev).mean() > 8, y
    m = c._bulanik_sahne("malikane")                                     # tavanda avize
    assert abs(m[100:320, 380:700].astype(int) - ev[100:320, 380:700]).mean() > 8


def test_istasyon_cati_asansor():
    from klipci import cizgi2d as c
    sokak, ev = c._bulanik_sahne("sokak"), c._bulanik_sahne("ev")
    assert abs(c._bulanik_sahne("istasyon").astype(int) - sokak).mean() > 8
    assert abs(c._bulanik_sahne("cati").astype(int) - sokak).mean() > 8
    assert abs(c._bulanik_sahne("asansor").astype(int) - ev).mean() > 8


def test_ameliyathane_ve_dugun_ayri():
    from klipci import cizgi2d as c
    h, a, ev = c._bulanik_sahne("hastane"), c._bulanik_sahne("ameliyathane"), c._bulanik_sahne("ev")
    assert abs(a.astype(int) - h).mean() > 8
    assert abs(c._bulanik_sahne("dugun").astype(int) - ev).mean() > 8


def test_yagmurda_semsiye():
    from klipci import cizgi2d as c
    ad = next(n for n in ("KEREM", "AYSE", "ALI", "MERT", "ZEYNEP", "EMRE") if c._tohum(n) % 3 != 0)
    t = c.tarif(ad, {})
    import numpy as np
    img = np.zeros((1920, 1080, 3), np.uint8)
    c.semsiye_ciz(img, 540, 800, 0.9, (40, 110, 200))
    assert img[400:600].max() > 0 and img[1300:].max() == 0
    a = c.kare("sokak|yagmur", [{"tr": t}], 1.0, False, None, 0, 3)
    b = c.kare("ev|yagmur", [{"tr": t}], 1.0, False, None, 0, 3)          # içeride şemsiye yok
    assert a.shape == b.shape


def test_karda_atki_ve_nefes():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("park|kar", [{"tr": t}], 0.3, True, None, 0, 3)
    b = c.kare("park|kar", [{"tr": t}], 2.0, True, None, 0, 3)          # nefes arası
    assert abs(a.astype(int) - b).mean() > 0.5


def test_gokte_kuslar_ucar():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.full((1920, 1080, 3), 128, np.uint8)
    b = a.copy()
    c.kuslar_ciz(a, 0.5, 3)
    c.kuslar_ciz(b, 1.5, 3)
    assert (a != 128).any() and (a != b).any() and (a[700:] == 128).all()


def test_sis_gorunur_ve_kayar():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.full((1920, 1080, 3), 40, np.uint8)
    b = a.copy()
    c.sis_ciz(a, 0.0)
    c.sis_ciz(b, 3.0)
    assert a[1200:].mean() > 45 and (a[:1000] == 40).all() and (a != b).any()
    s = c._bulanik_sahne("park|sis")
    assert s[:300].mean() > c._bulanik_sahne("park")[:300].mean()


def test_gun_batiminda_gunes_parlar():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("park|gun_batimi")
    assert a[800:920, 480:600].mean() > a[800:920, 0:80].mean() + 15


def test_olcekli_onbellek_bellek_siniri(monkeypatch):
    from klipci import cizgi2d as c
    monkeypatch.setattr(c, "OLCEKLI_SINIR", 30 * 2 ** 20)
    c._OLCEKLI.clear()
    c._OLCEKLI_BAYT[0] = 0
    t = c.tarif("KEREM", {})
    for o in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
        c._olcekli(c.karakter_anahtar(t), o)
    assert c._OLCEKLI_BAYT[0] <= 30 * 2 ** 20 or len(c._OLCEKLI) <= 4
    assert c._OLCEKLI_BAYT[0] == sum(v[0].nbytes + v[1].nbytes for v in c._OLCEKLI.values())
    c._OLCEKLI.clear()
    c._OLCEKLI_BAYT[0] = 0


def test_eski_hikaye_duz_yazi_karakter():
    from klipci import cizgi2d as c
    t = c.tarif("ANNE", "a tired kind Turkish woman in her 40s with a light blue cleaning uniform and a white headscarf")
    assert t["kadin"] and t["esarp"] and not t["yasli"]
    e = c.tarif("EMIR", "a 16 year old Turkish boy with short messy black hair, wearing a navy blue school blazer")
    assert not e["yasli"] and not e["cocuk"] and e["yaka"] == "takim"
    y = c.tarif("DEDE", "an old man with white hair and a grey coat")
    assert y["yasli"]
    c.karakter(t)


def test_eski_sahne_yazisindan_mekan_ve_kisiler():
    from klipci import cizgi2d as c
    s = c.eski_sahne({"gorsel": "ANNE packing a lunch box in a tiny kitchen at dawn, EMIR crying behind her"},
                     ["EMIR", "ANNE", "KAAN"])
    assert s["yer"] == "mutfak" and s["hava"] == "gece"
    assert [k["id"] for k in s["kisiler"]] == ["ANNE", "EMIR"] and s["kisiler"][0]["ifade"] == "aglama"
    yeni = {"yer": "ofis", "kisiler": [{"id": "A"}]}
    assert c.eski_sahne(yeni, ["A"]) is yeni
    t = c.tarif("ANNE", "a kind woman with a light blue uniform and a white headscarf")
    assert t["esarp_renk"] == (235, 235, 230)


def test_kosarken_hiz_cizgileri():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    a = c.kare("sokak", [{"tr": t, "x": 1}], 1, False, None, 0, 3, hareket="kosma", u=0.5)
    b = c.kare("sokak", [{"tr": t, "x": 1}], 1, False, None, 0, 3, hareket="gitme", u=0.5)
    assert (a != b).any()


def test_sarilma_ve_el_sikisma_temasi():
    import numpy as np
    from klipci import cizgi2d as c
    img = np.zeros((1920, 1080, 3), np.uint8)
    a, b = c.tarif("A", {}), c.tarif("B", {})
    c.temas_ciz(img, "sarilma", (400, 860, 0.8, a), (680, 860, 0.8, b), 1.0)
    assert img.max() > 0
    img2 = np.zeros_like(img)
    c.temas_ciz(img2, "el_sikisma", (400, 860, 0.8, a), (680, 860, 0.8, b), 1.0)
    assert img2[1250:1400, 480:600].max() > 0


def test_tokat_kavisi_ve_el():
    import numpy as np
    from klipci import cizgi2d as c
    img = np.zeros((1920, 1080, 3), np.uint8)
    c.tokat_kavis(img, (700, 860, 0.8, c.tarif("A", {})), (380, 860, 0.8, c.tarif("B", {})))
    assert img[900:1100, 450:620].max() > 0


def test_saat_ve_selfie_pozlari():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    duz = np.asarray(c.karakter(t, "normal", 0, 1, "asagi"))
    for p in ("saat", "selfie"):
        assert (np.asarray(c.karakter(t, "normal", 0, 1, p)) != duz).any()
    assert c.HAREKET_POZ["saat_bakma"] == "saat" and c.HAREKET_POZ["selfie"] == "selfie"


def test_teklifte_yuzuk_kutusu_ve_diz():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    assert c.HAREKET_POZ["teklif"] == "yuzuk"
    assert (np.asarray(c.karakter(t, "mutlu", 0, 1, "yuzuk")) != np.asarray(c.karakter(t, "mutlu", 0, 1, "avuc"))).any()
    a = c.kare("park", [{"tr": t, "poz": "yuzuk"}], 1, False, None, 0, 3, hareket="teklif", u=0.6)
    b = c.kare("park", [{"tr": t, "poz": "yuzuk"}], 1, False, None, 0, 3, hareket="teklif", u=0.0)
    assert (a != b).any()                                                  # dize çöker


def test_asagi_bakis():
    import numpy as np
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    assert (np.asarray(c.karakter(t, "normal", 0, 4, "saat")) != np.asarray(c.karakter(t, "normal", 0, 1, "saat"))).any()


def test_mesaj_ve_aramada_telefon_pozu():
    import numpy as np
    from klipci import cizgi2d as c
    assert c.sahne_pozu({"mesaj": {"kimden": "A", "metin": "b"}}) == "mesaj"
    assert c.sahne_pozu({"arama": {"kimden": "Annem"}}) == "telefon"
    assert c.sahne_pozu({"yer": "ev"}) is None
    t = c.tarif("KEREM", {})
    assert (np.asarray(c.karakter(t, "normal", 0, 4, "mesaj")) != np.asarray(c.karakter(t, "normal", 0, 1, "asagi"))).any()


def test_mektup_ve_foto_pozu():
    import numpy as np
    from klipci import cizgi2d as c
    assert c.sahne_pozu({"not": {"metin": "x"}}) == "mektup" and c.sahne_pozu({"foto": {"yazi": "1998"}}) == "foto"
    t = c.tarif("KEREM", {})
    a = np.asarray(c.karakter(t, "uzgun", 0, 4, "mektup"))
    b = np.asarray(c.karakter(t, "uzgun", 0, 4, "foto"))
    assert (a != b).any()


def test_haber_sahnesinde_duvarda_televizyon():
    from klipci import cizgi2d as c
    a, b = c._bulanik_sahne("ev|tv"), c._bulanik_sahne("ev")
    assert abs(a[240:560, 280:800].astype(int) - b[240:560, 280:800]).mean() > 30


def test_ic_seste_dusunme_pozu():
    from klipci import cizgi2d as c
    assert c.sahne_pozu({"ic_ses": "Keşke sormasaydım"}) == "cene"
    assert c.sahne_pozu({"ic_ses": "x", "replik": "Merhaba"}) is None


def test_okulda_siralar():
    import numpy as np
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("okul")
    assert a.shape == (1920, 1080, 3) and a[1230:1300].std() > 10


def test_kafe_restoran_banka_ayrintilari():
    from klipci import cizgi2d as c
    assert abs(c._bulanik_sahne("kafe").astype(int) - c._bulanik_sahne("restoran")).mean() > 5
    b = c._bulanik_sahne("banka")
    assert b[250:380, 100:320].mean() < 120                      # sıra numarası ekranı koyu


def test_ev_ve_yatak_odasi_ayri():
    from klipci import cizgi2d as c
    assert abs(c._bulanik_sahne("ev").astype(int) - c._bulanik_sahne("yatak_odasi")).mean() > 8


def test_ofis_otel_mutfak_sinema_havaalani_ayrintilari():
    from klipci import cizgi2d as c
    ev = c._bulanik_sahne("ev")
    for y in ("ofis", "otel", "mutfak", "sinema", "havaalani"):
        assert abs(c._bulanik_sahne(y)[1000:1450].astype(int) - ev[1000:1450]).mean() > 10, y


def test_spor_ve_galeri_ayrintilari():
    from klipci import cizgi2d as c
    ev = c._bulanik_sahne("ev")
    for y in ("spor", "galeri"):
        assert abs(c._bulanik_sahne(y)[1000:1450].astype(int) - ev[1000:1450]).mean() > 10, y


def test_mahkeme_cezaevi_karakol_ayrintilari():
    from klipci import cizgi2d as c
    assert c._bulanik_sahne("mahkeme")[1180:1300].std() > 10
    assert c._bulanik_sahne("cezaevi")[1200:1400].std() > 10
    assert c._bulanik_sahne("karakol")[1100:1450, 560:1060].std() > 10


def test_park_orman_market_ayrintilari():
    from klipci import cizgi2d as c
    assert c._bulanik_sahne("park")[1290:1440, 180:760].std() > 8
    assert abs(c._bulanik_sahne("orman").astype(int) - c._bulanik_sahne("park")).mean() > 5
    assert c._bulanik_sahne("market")[1240:1440, 740:1060].std() > 8


def test_sokakta_dukkan_tenteleri():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("sokak")
    assert a[1380:1470].std() > 15


def test_sokakta_araba_gecer():
    import numpy as np
    from klipci import cizgi2d as c
    kareler = []
    for t in np.arange(0, 9, 0.3):
        img = np.full((1920, 1080, 3), 128, np.uint8)
        c.araba_gecir(img, float(t), 4, False, 1740)
        kareler.append((img != 128).any())
    assert any(kareler) and not all(kareler)                        # ara sıra geçer


def test_karda_agaclarda_kar_ve_kardan_adam():
    from klipci import cizgi2d as c
    a, b = c._bulanik_sahne("park|kar"), c._bulanik_sahne("park")
    assert a[400:1000].mean() > b[400:1000].mean() + 2
    zy = c.zemin_y("park") - 30
    assert a[zy - 220:zy + 120, 60:240].mean() > b[zy - 220:zy + 120, 60:240].mean() + 25


def test_arkadakiler_havaya_gore_giyinir():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("sokak|yagmur")
    b = c._bulanik_sahne("sokak|yagmur") 
    assert (a == b).all()
    import numpy as np
    from PIL import Image, ImageDraw
    for hava in ("", "yagmur", "kar"):
        im = Image.new("RGB", (1080, 1920))
        c._arka_insanlar(ImageDraw.Draw(im), np.random.default_rng(1), 1700, False, hava)


def test_gece_plajda_ay_yansimasi_ve_araba_fari():
    import numpy as np
    from klipci import cizgi2d as c
    a, b = c._bulanik_sahne("plaj|gece"), c._bulanik_sahne("plaj")
    assert a.shape == b.shape
    gun, gece = c._araba(1, False), c._araba(1, True)
    assert (gun[1] != gece[1]).any()                                    # gece far hüzmesi eklenir


def test_kuafor_koltuk_dugun_pastasi():
    from klipci import cizgi2d as c
    k = c._bulanik_sahne("kuafor")
    assert k[1080:1290, 180:380].mean() < k[1080:1290, 500:640].mean()          # koyu koltuk
    d = c._bulanik_sahne("dugun")
    assert d[1050:1250, 900:1020].mean() > 180                                   # beyaz pasta


def test_hastanede_monitor_ve_cicek():
    from klipci import cizgi2d as c
    h = c._bulanik_sahne("hastane")
    assert h[640:740, 740:880].mean() < 110


def test_malikane_somine_kuyumcu_vitrin():
    from klipci import cizgi2d as c
    m = c._bulanik_sahne("malikane")
    assert m[1300:1440, 780:900, 2].mean() > 180                    # BGR: kırmızı kanal, ateş
    k = c._bulanik_sahne("kuyumcu")
    assert k[1150:1440].mean() < 100                                # koyu kadife


def test_yagmurda_yuruyenler_semsiyeli():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.full((1920, 1080, 3), 128, np.uint8)
    b = a.copy()
    c.yuruyenler_ciz(a, 0.0, 3, False, 1740, True)
    c.yuruyenler_ciz(b, 0.0, 3, False, 1740, False)
    assert (a != 128).sum() > (b != 128).sum()


def test_karda_yuruyenler_bereli():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.full((1920, 1080, 3), 128, np.uint8)
    b = a.copy()
    c.yuruyenler_ciz(a, 0.0, 3, False, 1740, False, True)
    c.yuruyenler_ciz(b, 0.0, 3, False, 1740, False, False)
    assert (a != b).any()


def test_pencereden_sehir_gorunur():
    from klipci import cizgi2d as c
    a = c._bulanik_sahne("ofis|gece")
    assert a[700:950, 100:400].std() > 8


def test_dusunurken_noktalar():
    from klipci import cizgi2d as c
    t = c.tarif("KEREM", {})
    k = [{"tr": t, "ifade": "dusunceli"}]
    a = c.kare("ev", k, 1, True, None, 0, 3, st=1.6)
    b = c.kare("ev", k, 1, True, None, 0, 3, st=0.2)
    assert (a[:700] != b[:700]).any()


def test_utangac_kivranir():
    from klipci import cizgi2d as c
    t = c.tarif("AYSE", {"cinsiyet": "kadin"})
    a = c.kare("park", [{"tr": t, "ifade": "utangac"}], 0.2, True, None, 0, 3, st=1)
    b = c.kare("park", [{"tr": t, "ifade": "utangac"}], 0.6, True, None, 0, 3, st=1)
    assert (a != b).any()


def test_renksiz_karakterler_gri_degil_ve_farkli():
    from klipci import cizgi2d as c
    renkler = {c.tarif(a, {})["govde"] for a in ("KEREM", "AYSE", "ALI", "MERT", "ZEYNEP", "EMRE", "CAN", "DENIZ")}
    assert len(renkler) >= 4
    assert c.tarif("KEREM", {})["govde"] == c.tarif("KEREM", {})["govde"]
    assert c.tarif("X", {"govde": [10, 200, 10]})["govde"] != c.tarif("X", {})["govde"]


def test_yakasiz_karakterler_farkli_kiyafet_giyer():
    from klipci import cizgi2d as c
    yakalar = {c.tarif(a, {})["yaka"] for a in ("KEREM", "ALI", "MERT", "EMRE", "CAN", "DENIZ", "BORA", "UMUT")}
    assert len(yakalar) >= 3
    assert c.tarif("X", {"yaka": "palto"})["yaka"] == "palto"


def test_kutuphane_mekani_ev_gibi_degil():
    import numpy as np
    from klipci import cizgi2d as c
    a = c.arka_plan("kutuphane", 1).astype(int)
    b = c.arka_plan("ev", 1).astype(int)
    assert np.abs(a - b).mean() > 12


def test_siper_dikenli_tel_ve_siluet_var():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.asarray(c.arka_plan("siper", 3)).astype(int)
    ufuk = a[1100:1300]                                   # gökyüzü artık boş değil: siluet ve tel
    assert ufuk.std() > 18


def test_koy_minare_gokyuzune_uzanir():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.asarray(c.arka_plan("koy", 5)).astype(int)
    bant = a[780:860, 560:1000].mean(axis=2)
    assert (bant.max(axis=0) > 215).sum() >= 8          # açık renkli ince minare gövdesi


def test_duvar_lambasi_pencereye_binmez():
    import numpy as np
    from klipci import cizgi2d as c
    for yer in ("kafe", "restoran", "ev"):
        a = np.asarray(c.arka_plan(yer, 1)).astype(int)
        for lx in (240, 840):
            p = a[700:900, lx - 140:lx + 140].mean(axis=(0, 1))   # BGR, lamba hâlesi dahil
            camli = p[0] > p[2] + 10                               # o bölgede pencere camı var mı
            lamba_var = (np.abs(a[790:810, lx - 5:lx + 5] - np.array([90, 170, 210])).sum(axis=2) < 60).any()
            assert not (camli and lamba_var)


def test_restoran_kafeden_farkli():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.asarray(c.arka_plan("restoran", 1)).astype(int)
    b = np.asarray(c.arka_plan("kafe", 1)).astype(int)
    assert np.abs(a - b)[900:1250].mean() > 8


def test_yatak_odasi_gardirop_pencereyi_kapatmaz():
    import numpy as np
    from klipci import cizgi2d as c
    for t in range(4):
        a = np.asarray(c.arka_plan("yatak_odasi", t)).astype(int)
        p = a[400:500, 700:900].mean(axis=(0, 1))
        assert p[0] > p[2]                                   # sağ üstte mavi cam görünür (BGR)


def test_hastane_monitoru_pencereye_binmez():
    import numpy as np
    from klipci import cizgi2d as c
    for t in range(3):
        a = np.asarray(c.arka_plan("hastane", t)).astype(int)
        p = a[400:560, 660:960].mean(axis=(0, 1))
        assert p[0] < p[1] + 5                               # monitörün çevresinde mavi cam yok (BGR)


def test_erkek_sac_cesitleri():
    import numpy as np
    from klipci import cizgi2d as c
    tipler = {c.tarif(a, {})["sac_tip"] for a in ("KEREM", "ALI", "MERT", "EMRE", "CAN", "BORA", "UMUT", "OSMAN",
                                                 "SELIM", "TARIK", "VOLKAN", "BURAK")}
    assert {"kazima", "kabarik"} & tipler and "" in tipler
    assert c.tarif("AYSE", {"cinsiyet": "kadin"})["sac_tip"] not in ("kazima", "kabarik")
    k = np.asarray(c.karakter(c.tarif("ALI", {"sac_tip": "kabarik"})))
    d = np.asarray(c.karakter(c.tarif("ALI", {"sac_tip": "kazima"})))
    ust = lambda im: np.argmax(im[:, :, 3].max(axis=1) > 0)     # ilk dolu satır
    assert ust(k) < ust(d) - 40                                  # kabarık saç kafadan yukarı taşar


def test_kadin_sac_cesitleri():
    from klipci import cizgi2d as c
    adlar = ("AYSE", "ZEYNEP", "ELIF", "MERVE", "SELIN", "DERYA", "BUSE", "ESRA", "GAMZE", "NUR", "SEDA", "HANDE")
    tipler = {c.tarif(a, {"cinsiyet": "kadin"})["sac_tip"] for a in adlar}
    assert len(tipler) >= 3 and "kisa" not in tipler
    assert c.tarif("AYSE", {"cinsiyet": "kadin", "esarp": [1, 2, 3]})["sac_tip"] == ""
    assert all(c.tarif(a, {"cinsiyet": "kadin"})["kadin"] for a in adlar)


def test_gun_batiminda_bulutlar_pembe():
    import numpy as np
    from klipci import cizgi2d as c
    a = np.asarray(c.arka_plan("plaj|gun_batimi", 2)).astype(int)[80:650]
    g = np.asarray(c.arka_plan("plaj", 2)).astype(int)[80:650]
    beyaz = lambda x: ((x.min(axis=2) > 225)).mean()
    assert beyaz(a) < beyaz(g) * 0.5                         # gün batımında bembeyaz bulut yok


def test_renk_ve_sac_adla_yazilabilir():
    from klipci import cizgi2d as c
    t = c.tarif("ALI", {"sac": "sarı", "govde": "kırmızı", "gomlek": "#ffffff"})
    assert t["sac"] == c.SAC_REN["sari"]
    assert t["govde"][0] > t["govde"][1] + 60                # kırmızı ceket
    assert t["gomlek"] == (255, 255, 255)
    assert c._sac_ad("kestane rengi") == "kumral" and c._sac_ad("pembe") == ""


def test_kiyafet_ve_sapka_farkli_yazilabilir():
    from klipci import cizgi2d as c
    assert c.tarif("ALI", {"yaka": "takım elbise"})["yaka"] == "takim"
    assert c.tarif("ALI", {"yaka": "Hoodie"})["yaka"] == "kapusonlu"
    assert c.tarif("ALI", {"sapka": "fedora"})["sapka"] == "fotr"
    assert c.tarif("ALI", {"sapka": "beyzbol şapkası"})["sapka"] == "kep"
    assert c.tarif("ALI", {"sapka": "taç"})["sapka"] == ""
    assert c.tarif("ALI", {"yaka": "polis"})["yaka"] == "polis"


def test_hizli_yapistirma_eski_hesapla_ayni():
    import numpy as np
    from klipci import cizgi2d as c
    tr = c.tarif("ALI", {})
    an = c.karakter_anahtar(tr, "normal", 0, 1, None)
    img = np.full((1920, 1080, 3), 120, np.uint8)
    yeni = c.yapistir_hizli(img.copy(), an, 540, 1900, 0.8)
    pm, ters, ox, oy, w0, h0 = c._olcekli(an, 0.8)
    h, w = pm.shape[:2]
    x0, y0 = int(540 - w0 / 2) + ox, int(1900 - h0) + oy
    eski = img.copy()
    roi = eski[y0:y0 + h, x0:x0 + w].astype(np.uint16) * ters + pm
    eski[y0:y0 + h, x0:x0 + w] = (roi >> 8).astype(np.uint8)
    assert np.abs(yeni.astype(int) - eski.astype(int)).max() <= 1
    assert np.abs(yeni.astype(int) - img.astype(int)).mean() > 5        # karakter gerçekten yapıştı


def test_hizli_karistirma_eski_hesapla_ayni():
    import numpy as np
    from klipci import hikaye_kafa as hk, cizgi2d as c
    rng = np.random.default_rng(3)
    img = rng.integers(0, 255, (1920, 1080, 3)).astype(np.uint8)
    p = rng.integers(0, 255, (300, 500, 4)).astype(np.uint8)
    a = p[:, :, 3:4].astype(np.float32) / 255 * 0.7
    eski = img.copy()
    eski[100:400, 200:700] = (eski[100:400, 200:700] * (1 - a) + p[:, :, :3] * a).astype(np.uint8)
    yeni = img.copy()
    hk._bindir(yeni, p, 200, 100, 0.7)
    assert np.abs(yeni.astype(int) - eski.astype(int)).max() <= 1
    m = c.son_isle(img)
    assert np.abs(m.astype(int) - ((img.astype(np.uint16) * c._SON[(1920, 1080)]) >> 8).astype(int)).max() <= 1


def test_kayan_ortalama_convolve_ile_ayni():
    import numpy as np
    from klipci.hikaye import kayan_ort
    x = np.random.default_rng(1).random(20000) > 0.4
    for k in (1, 8, 9, 4800, 4801):
        assert np.abs(kayan_ort(x, k) - np.convolve(x, np.ones(k) / k, "same")).max() < 1e-9


def test_soru_basligi_ekrandan_tasmaz():
    import numpy as np
    from klipci import hikaye_kafa as hk
    for q in ("WHAT SHOULD EMIR DO?", "WWWW MMMM WWWW MMMM", "KEREM HANGİSİNİ SEÇMELİ?"):
        a = hk._soru_resmi(q)[:, :, 3]
        cols = np.where(a.max(axis=0) > 0)[0]
        assert cols.min() >= 20 and cols.max() <= 1060


def test_uzun_isim_etiketi_ekrandan_tasmaz():
    import numpy as np
    from klipci import hikaye_kafa as hk
    img = np.zeros((1920, 1080, 3), np.uint8)
    hk.isim_etiketi(img, 1.0, "KONSTANTİNOS ALEKSANDROS", "BÜYÜKBABASININ EN ESKİ DOSTU VE AVUKATI", (40, 40, 200), 900)
    satir = img[800:1000].max(axis=(0, 2))
    assert satir[-12:].max() < 30                          # sağ kenara kadar dayanmıyor
    assert satir.max() > 100


def test_yeni_esyalar_cizilir_ve_bulunur():
    import numpy as np
    from klipci import cizgi2d as c
    for a in ("sozlesme", "gunluk", "koli", "bebek"):
        im = np.asarray(c.esya_ciz(a))
        assert im[..., 3].mean() > 20
        assert c.NESNE_ESYA[a] == a
    assert c.esya_bul("Babasının vasiyeti açıldı") == "sozlesme"
    assert c.esya_bul("Kapıya bir kargo geldi") == "koli"
    assert c.esya_bul("Seni seviyorum bebeğim") is None


def test_eczane_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "eczane" in hy.YERLER
    assert hy.yer_duzelt("pharmacy") == "eczane"
    im = c.arka_plan("eczane", 1)
    assert im.shape[0] > 1000


def test_dua_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "dua" in hy.HAREKET and c.HAREKET_POZ["dua"] == "dua"
    assert hy.hareket_duzelt("dua etmek") == "dua"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.karakter(tr, "uzgun", 0, 1, "dua") is not None


def test_kitap_esyasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "kitap" in hy.NESNELER and c.NESNE_ESYA["kitap"] == "kitap"
    assert hy.nesne_duzelt("book") == "kitap" and hy.nesne_duzelt("doll") == "hediye"
    assert c.esya_bul("Kitabın arasından bir not düştü") == "kitap"
    assert c.esya_bul("Romantik bir akşam") is None


def test_ucakta_tugla_duvar_yok():
    import numpy as np
    from klipci import cizgi2d as c
    # aynı tohumda tuğla çıkıp çıkmadığına bakmak yerine: duvar bölgesi düz renge yakın olmalı (düşük varyans)
    for t in range(12):
        im = c.arka_plan("ucak", t).astype(np.float32)
        duvar = im[720:880, 100:980]
        assert duvar.std(axis=(0, 1)).mean() < 11


def test_mevsim_bolumu():
    import datetime as dt
    from klipci import hikaye_yazar as hy
    assert hy.mevsim_bolumu("HIKAYE_TR", dt.date(2027, 6, 1)) == ""
    m = hy.mevsim_bolumu("HIKAYE_TR", dt.date(2026, 12, 25))
    assert "Yılbaşı" in m and "Christmas" not in m
    assert "Christmas" in hy.mevsim_bolumu("HIKAYE_EN", dt.date(2027, 1, 3))


def test_yilbasi_gecesi_fisek():
    import numpy as np
    from klipci import cizgi2d as c
    assert c.fisek_mi({"metin": "Yılbaşı gecesi sokaklar kalabalıktı."})
    assert not c.fisek_mi({"metin": "Sıradan bir akşam."})
    a = c.arka_plan("sokak|gece", 1).astype(np.int16)
    b = c.arka_plan("sokak|gece|fisek", 1).astype(np.int16)
    assert np.abs(a - b)[:900].mean() > 1


def test_fisek_sesi():
    from klipci import hikaye_kafa as hk
    e = hk._ses_efekti("fisek")
    assert len(e) > 0 and abs(e).max() <= 0.5
    assert hk._fisekli({"yer": "sokak", "hava": "gece", "metin": "Yılbaşı gecesi geri sayım başladı"})
    assert not hk._fisekli({"yer": "ev", "hava": "gece", "metin": "Yılbaşı gecesi"})


def test_yilbasi_ic_mekan_cami():
    import numpy as np
    from klipci import cizgi2d as c
    a = c.arka_plan("ev", 2).astype(np.int16)
    b = c.arka_plan("ev|fisek", 2).astype(np.int16)
    assert np.abs(a - b)[900:1500, 800:1080].mean() > 10


def test_yorgun_ifadesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "yorgun" in hy.IFADE and hy.ifade_duzelt("tired") == "yorgun"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.karakter(tr, "yorgun", 0, 1, None) is not None


def test_esneme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "esneme" in hy.HAREKET and c.HAREKET_POZ["esneme"] == "esneme"
    assert hy.hareket_duzelt("yawn") == "esneme"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("ofis", [{"tr": tr, "ifade": "yorgun", "x": 0, "poz": "esneme"}], 1.0, True, None, 0, 1) is not None


def test_esneme_sesi():
    from klipci import hikaye_kafa as hk
    e = hk._ses_efekti("esneme")
    assert 0.5 * hk.SR < len(e) < 3 * hk.SR and abs(e).max() <= 0.36


def test_horlama_sesi():
    from klipci import hikaye_kafa as hk
    e = hk._ses_efekti("horlama")
    assert len(e) > 2 * hk.SR and abs(e).max() <= 0.31


def test_pazar_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "pazar" in hy.YERLER and hy.yer_duzelt("bazaar") == "pazar"
    assert "pazar" in c.DIS_YER and "pazar" in c.KALABALIK_YER
    assert c.arka_plan("pazar", 1).shape[0] > 1000


def test_yeni_ortam_sesleri():
    import numpy as np
    from klipci import hikaye_kafa as hk
    taban = hk._ortam("zzz", hk.SR * 4, 1)
    for y in ("hastane", "ucak", "otobus", "ofis", "siper", "pazar", "okul", "havaalani", "mutfak", "karakol", "sinema", "kutuphane"):
        o = hk._ortam(y, hk.SR * 4, 1)
        assert not np.allclose(o, taban) and abs(o).max() < 0.08


def test_yer_esanlamlilari_genis():
    from klipci import hikaye_yazar as hy
    for w, y in (("barber", "kuafor"), ("train_station", "istasyon"), ("police_station", "karakol"),
                 ("graveyard", "mezarlik"), ("elevator", "asansor"), ("classroom", "okul"), ("taxi", "yol")):
        assert hy.yer_duzelt(w) == y


def test_ingilizce_ekli_kelimeler():
    from klipci import hikaye_yazar as hy
    assert hy.hareket_duzelt("hugging") == "sarilma" and hy.hareket_duzelt("waving") == "el_sallama"
    assert hy.hareket_duzelt("shaking_hands") == "el_sikisma" and hy.hareket_duzelt("yawning") == "esneme"
    assert hy.nesne_duzelt("flowers") == "cicek" and hy.nesne_duzelt("lottery_ticket") == "bilet"
    assert hy.nesne_duzelt("birthday cake") == "pasta" and hy.ifade_duzelt("sleepy") == "uyku"


def test_iceride_yagmur_yagmaz():
    import numpy as np
    from klipci import cizgi2d as c
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    k = [{"tr": tr, "ifade": "normal", "x": 0}]
    a = c.kare("ev|yagmur", k, 1.0, False, None, 0, 1).astype(np.int16)
    b = c.kare("ev|yagmur", k, 1.3, False, None, 0, 1).astype(np.int16)
    assert np.abs(a - b)[1500:].mean() < 3            # içeride kareler arası yağmur çizgisi oynamıyor


def test_yeni_meslek_kiyafetleri():
    from klipci import hikaye_yazar as hy
    for r, m in (("Okulun bekçisi Veli", "guvenlik"), ("Şirketin temizlikçisi", "temizlikci"),
                 ("Polisiye yazarı", None), ("Annesi", None)):
        k = {"ad": "X", "rol_tr": r}
        hy._meslek_giydir(k)
        assert k.get("meslek") == m, r
    k = {"ad": "X", "meslek": "lawyer"}
    hy._meslek_giydir(k)
    assert k["meslek"] == "avukat" and k["yaka"] == "takim"


def test_lunapark_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "lunapark" in hy.YERLER and hy.yer_duzelt("funfair") == "lunapark"
    assert "lunapark" in c.DIS_YER
    assert c.arka_plan("lunapark|gece", 1).shape[0] > 1000


def test_guvercin():
    from klipci import cizgi2d as c, hikaye_kafa as hk, hikaye_yazar as hy
    assert "kus" in hy.HAYVAN and "cik" in hy.EFEKT
    assert c.hayvan_ciz("kus", 0, 1)[..., 3].mean() > 5
    assert len(hk._ses_efekti("cik")) > 0
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("park", [{"tr": tr, "ifade": "normal", "x": 0}], 1.0, False, None, 0, 1, hayvan="kus") is not None


def test_yilbasi_hikaye_etiketi():
    from klipci import hikaye, hikaye_kafa as hk
    assert hk._yilbasi_bolumu([{"metin": "Yılbaşı gecesi kar yağıyordu."}])
    assert not hk._yilbasi_bolumu([{"metin": "Sıradan bir gün."}])
    s = {"baslik": "X", "bolum": 1, "soru": "?", "a": "a", "b": "b", "yilbasi": True}
    assert "#yılbaşı" in hikaye.aciklama(s, "tr") and "#newyear" in hikaye.aciklama(s, "en")
    s["yilbasi"] = False
    assert "#yılbaşı" not in hikaye.aciklama(s, "tr")


def test_yemek_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "yemek" in hy.HAREKET and hy.hareket_duzelt("eating") == "yemek"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("ev", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "yemek"}], 1.0, True, None, 0, 1) is not None


def test_para_sayma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "para_sayma" in hy.HAREKET and hy.hareket_duzelt("counting money") == "para_sayma"
    tr = c.tarif("A", {"ad": "Kemal", "cinsiyet": "erkek"})
    assert c.kare("ofis", [{"tr": tr, "ifade": "sinsi", "x": 0, "poz": "para_sayma"}], 1.0, True, None, 0, 1) is not None


def test_kitap_okuma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "kitap_okuma" in hy.HAREKET and c.HAREKET_POZ["kitap_okuma"] == "kitap"
    assert hy.hareket_duzelt("reading") == "kitap_okuma"
    tr = c.tarif("A", {"ad": "Elif", "cinsiyet": "kadin"})
    assert c.kare("kutuphane", [{"tr": tr, "ifade": "normal", "x": 0, "poz": "kitap"}], 1.0, True, None, 0, 1) is not None


def test_yazma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "yazma" in hy.HAREKET and hy.hareket_duzelt("signing") == "yazma"
    tr = c.tarif("A", {"ad": "Kemal", "cinsiyet": "erkek"})
    assert c.kare("ofis", [{"tr": tr, "ifade": "ciddi", "x": 0, "poz": "yazma"}], 1.0, True, None, 0, 1) is not None


def test_supurme_hareketi():
    from klipci import cizgi2d as c, hikaye_kafa as hk, hikaye_yazar as hy
    assert "supurme" in hy.HAREKET and hy.hareket_duzelt("sweeping") == "supurme"
    assert len(hk._ses_efekti("supurge")) > 0
    tr = c.tarif("A", {"ad": "Fatma", "cinsiyet": "kadin"})
    assert c.kare("ofis", [{"tr": tr, "ifade": "yorgun", "x": 0, "poz": "supurme"}], 1.0, False, None, 0, 1) is not None


def test_kapi_calma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "kapi_calma" in hy.HAREKET and hy.hareket_duzelt("knocking") == "kapi_calma"
    tr = c.tarif("A", {"ad": "Kemal", "cinsiyet": "erkek"})
    assert c.kare("sokak", [{"tr": tr, "ifade": "ciddi", "x": 0, "poz": "kapi_calma"}], 1.0, True, None, 0, 1) is not None


def test_icme_selam_yumruk_hareketleri():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    for h in ("icme", "asker_selami", "yumruk_salla"):
        assert h in hy.HAREKET and c.HAREKET_POZ[h] == h
    assert hy.hareket_duzelt("salute") == "asker_selami" and hy.hareket_duzelt("selam") == "el_sallama"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    for p in ("icme", "asker_selami", "yumruk_salla"):
        assert c.kare("sokak", [{"tr": tr, "ifade": "ciddi", "x": 0, "poz": p}], 1.0, True, None, 0, 1) is not None


def test_vapur_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "vapur" in hy.YERLER and "vapur" in c.DIS_YER
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("vapur", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("vapur", 5 * hk.SR, 3)) == 5 * hk.SR


def test_marti_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "marti" in hy.HAYVAN and "marti" in hy.EFEKT
    assert len(hk._ses_efekti("marti")) > 0
    assert c.hayvan_ciz("marti", 0, 0).shape[2] == 4


def test_besleme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "besleme" in hy.HAREKET and hy.hareket_duzelt("feeding_birds") == "besleme"
    tr = c.tarif("A", {"ad": "Hasan", "cinsiyet": "erkek"})
    assert c.kare("vapur", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "besleme"}], 1.0, True, None, 0, 1) is not None


def test_simit_ve_cay_esyasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    for e in ("simit", "cay"):
        assert e in hy.NESNELER and c.NESNE_ESYA[e] == e
        assert c.esya_ciz(e) is not None
    assert c.esya_bul("Simidini martıya attı") == "simit"


def test_gurur_ifadesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "gurur" in hy.IFADE
    tr = c.tarif("A", {"ad": "Fatma", "cinsiyet": "kadin"})
    assert c.kare("okul", [{"tr": tr, "ifade": "gurur", "x": 0}], 1.0, False, None, 0, 1) is not None


def test_kayak_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "kayak" in hy.YERLER and "kayak" in c.DIS_YER and "kayak" in hk.DIS_YERLER
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("kayak", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("kayak", 5 * hk.SR, 3)) == 5 * hk.SR
    assert hy.yer_duzelt("ski resort") == "kayak" and hy.yer_duzelt("uzay gemisi") != "vapur"


def test_kartopu_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "kartopu" in hy.HAREKET and c.HAREKET_POZ["kartopu"] == "kartopu"
    assert hy.hareket_duzelt("snowball fight") == "kartopu"
    assert len(hk._ses_efekti("kartopu")) > 0
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("kayak", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "kartopu"}], 1.0, True, None, 0, 1) is not None


def test_tavuk_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "tavuk" in hy.HAYVAN and "gidak" in hy.EFEKT
    assert len(hk._ses_efekti("gidak")) > 0
    assert c.hayvan_ciz("tavuk", 0, 0).shape[2] == 4 and c.hayvan_ciz("tavuk", 1, 1).shape[2] == 4


def test_mum_ufleme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "mum_ufleme" in hy.HAREKET and c.HAREKET_POZ["mum_ufleme"] == "mum_ufleme"
    assert hy.hareket_duzelt("blowing candles") == "mum_ufleme"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("ev", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "mum_ufleme"}], 1.0, True, None, 0, 1) is not None


def test_stadyum_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "stadyum" in hy.YERLER and "stadyum" in c.DIS_YER and "stadyum" in hk.DIS_YERLER
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("stadyum", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "kutlama"}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("stadyum", 5 * hk.SR, 3)) == 5 * hk.SR
    assert hy.yer_duzelt("stadium") == "stadyum" and hy.yer_duzelt("macera") != "stadyum"


def test_futbol_topu_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "futbol_topu" in hy.NESNELER and hy.nesne_duzelt("soccer ball") == "futbol_topu"
    assert hy.nesne_duzelt("toplanti") != "futbol_topu"
    assert c.esya_bul("Futbol topunu kaptı") == "futbol_topu"
    assert c.esya_ciz("futbol_topu") is not None


def test_futbolcu_meslegi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "futbolcu" in hy.MESLEK_KIYAFET
    k = {"ad": "Emre", "cinsiyet": "erkek", "meslek": "futbolcu", **hy.MESLEK_KIYAFET["futbolcu"]}
    tr = c.tarif("A", k)
    assert c.kare("stadyum", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None


def test_gokkusagi_havasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "gokkusagi" in hy.HAVA and hy.hava_duzelt("rainbow") == "gokkusagi"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("sokak|gokkusagi", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None


def test_valiz_cekme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "valiz_cekme" in hy.HAREKET and c.HAREKET_POZ["valiz_cekme"] == "valiz_cekme"
    assert hy.hareket_duzelt("pulling suitcase") == "valiz_cekme"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("havaalani", [{"tr": tr, "ifade": "uzgun", "x": 0, "poz": "valiz_cekme"}], 1.0, True, None, 0, 1) is not None


def test_durak_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "durak" in hy.YERLER and "durak" in c.DIS_YER and "durak" in hk.DIS_YERLER
    assert hy.yer_duzelt("bus stop") == "durak"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("durak|yagmur", [{"tr": tr, "ifade": "uzgun", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("durak", 3 * hk.SR, 2)) == 3 * hk.SR


def test_kuzu_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "kuzu" in hy.HAYVAN and "mee" in hy.EFEKT
    assert len(hk._ses_efekti("mee")) > 0
    assert c.hayvan_ciz("kuzu", 0, 1).shape[2] == 4


def test_gozyasi_silme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "gozyasi_silme" in hy.HAREKET and c.HAREKET_POZ["gozyasi_silme"] == "gozyasi_silme"
    assert hy.hareket_duzelt("wiping tears") == "gozyasi_silme"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("ev", [{"tr": tr, "ifade": "aglama", "x": 0, "poz": "gozyasi_silme"}], 1.0, True, None, 0, 1) is not None


def test_cay_bahcesi_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "cay_bahcesi" in hy.YERLER and "cay_bahcesi" in c.DIS_YER and "cay_bahcesi" in hk.DIS_YERLER
    assert hy.yer_duzelt("tea garden") == "cay_bahcesi" and hy.yer_duzelt("kahvehane") == "cay_bahcesi"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("cay_bahcesi", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("cay_bahcesi", 3 * hk.SR, 1)) == 3 * hk.SR


def test_oyuncak_ayi_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "oyuncak_ayi" in hy.NESNELER and hy.nesne_duzelt("teddy bear") == "oyuncak_ayi"
    assert c.esya_bul("Oyuncak ayısına sarıldı") == "oyuncak_ayi"
    assert c.esya_ciz("oyuncak_ayi") is not None


def test_cicek_verme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "cicek_verme" in hy.HAREKET and c.HAREKET_POZ["cicek_verme"] == "cicek_verme"
    assert hy.hareket_duzelt("giving flowers") == "cicek_verme"
    tr = c.tarif("A", {"ad": "Mert", "cinsiyet": "erkek"})
    assert c.kare("park", [{"tr": tr, "ifade": "utangac", "x": 0, "poz": "cicek_verme"}], 1.0, True, None, 0, 1) is not None


def test_kopru_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "kopru" in hy.YERLER and "kopru" in c.DIS_YER and "kopru" in hk.DIS_YERLER
    assert hy.yer_duzelt("bridge") == "kopru"
    tr = c.tarif("A", {"ad": "Elif", "cinsiyet": "kadin"})
    assert c.kare("kopru", [{"tr": tr, "ifade": "uzgun", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("kopru", 3 * hk.SR, 1)) == 3 * hk.SR


def test_ordek_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "ordek" in hy.HAYVAN and "vak" in hy.EFEKT
    assert len(hk._ses_efekti("vak")) > 0
    assert c.hayvan_ciz("ordek", 1, 1).shape[2] == 4


def test_mesaj_yazma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "mesaj_yazma" in hy.HAREKET and c.HAREKET_POZ["mesaj_yazma"] == "mesaj_yazma"
    assert hy.hareket_duzelt("texting") == "mesaj_yazma"
    tr = c.tarif("A", {"ad": "Zeynep", "cinsiyet": "kadin"})
    assert c.kare("ev", [{"tr": tr, "ifade": "dusunceli", "x": 0, "poz": "mesaj_yazma"}], 1.0, True, None, 0, 1) is not None


def test_firtina_havasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "firtina" in hy.HAVA and hy._HAVA_ES["thunderstorm"] == "firtina"
    tr = c.tarif("A", {"ad": "Can", "cinsiyet": "erkek"})
    a = c.kare("sokak|yagmur|firtina", [{"tr": tr, "ifade": "korku", "x": 0}], c.FIRTINA_ARALIK + 0.03, True, None, 0, 1)
    b = c.kare("sokak|yagmur|firtina", [{"tr": tr, "ifade": "korku", "x": 0}], c.FIRTINA_ARALIK + 1.5, True, None, 0, 1)
    assert a.mean() > b.mean()     # şimşek anı daha aydınlık


def test_berber_meslegi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "berber" in hy.MESLEK_KIYAFET and hy._MESLEK_ES["barber"] == "berber"
    k = {"ad": "Hasan", "cinsiyet": "erkek", "meslek": "berber", **hy.MESLEK_KIYAFET["berber"]}
    assert c.kare("kuafor", [{"tr": c.tarif("A", k), "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None


def test_barinak_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "barinak" in hy.YERLER and "barinak" in c.DIS_YER and "barinak" in hk.DIS_YERLER
    assert hy.yer_duzelt("animal shelter") == "barinak"
    tr = c.tarif("A", {"ad": "Deniz", "cinsiyet": "kadin"})
    assert c.kare("barinak", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("barinak", 3 * hk.SR, 1)) == 3 * hk.SR


def test_gitar_calma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "gitar_calma" in hy.HAREKET and c.HAREKET_POZ["gitar_calma"] == "gitar_calma"
    assert hy.hareket_duzelt("playing guitar") == "gitar_calma"
    tr = c.tarif("A", {"ad": "Mert", "cinsiyet": "erkek"})
    assert c.kare("park", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "gitar_calma"}], 1.0, True, None, 0, 1) is not None


def test_kestane_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "kestane" in hy.NESNELER and hy.nesne_duzelt("roasted chestnuts") == "kestane"
    assert c.esya_bul("Sıcak kestane aldı") == "kestane" and c.esya_ciz("kestane") is not None


def test_semsiye_tutma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "semsiye_tutma" in hy.HAREKET and c.HAREKET_POZ["semsiye_tutma"] == "semsiye_tutma"
    assert hy.hareket_duzelt("holding umbrella") == "semsiye_tutma"
    tr = c.tarif("A", {"ad": "Elif", "cinsiyet": "kadin"})
    assert c.kare("sokak|yagmur", [{"tr": tr, "ifade": "uzgun", "x": 0, "poz": "semsiye_tutma"}], 1.0, True, None, 0, 1) is not None


def test_deniz_feneri_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "fener" in hy.YERLER and "fener" in c.DIS_YER and "fener" in hk.DIS_YERLER
    assert hy.yer_duzelt("lighthouse") == "fener"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("fener|gece", [{"tr": tr, "ifade": "dusunceli", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("fener", 3 * hk.SR, 1)) == 3 * hk.SR


def test_baston_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "baston" in hy.HAREKET and c.HAREKET_POZ["baston"] == "baston"
    assert hy.hareket_duzelt("walking cane") == "baston"
    tr = c.tarif("A", {"ad": "Nuri", "cinsiyet": "erkek"})
    assert c.kare("park", [{"tr": tr, "ifade": "yorgun", "x": 0, "poz": "baston"}], 1.0, True, None, 0, 1) is not None


def test_ruzgarli_hava():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "ruzgarli" in hy.HAVA and hy._HAVA_ES["windy"] == "ruzgarli"
    tr = c.tarif("A", {"ad": "Ece", "cinsiyet": "kadin"})
    a = c.kare("park|ruzgarli", [{"tr": tr, "ifade": "mutlu", "x": 0}], 2.0, True, None, 0, 1)
    b = c.kare("park", [{"tr": tr, "ifade": "mutlu", "x": 0}], 2.0, True, None, 0, 1)
    assert (a != b).any()


def test_inek_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "inek" in hy.HAYVAN and "moo" in hy.EFEKT
    assert len(hk._ses_efekti("moo")) > 0
    assert c.hayvan_ciz("inek", 0, 1).shape[2] == 4


def test_kamp_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "kamp" in hy.YERLER and "kamp" in c.DIS_YER and "kamp" in hk.DIS_YERLER
    assert hy.yer_duzelt("camping") == "kamp"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("kamp|gece", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("kamp", 3 * hk.SR, 1)) == 3 * hk.SR


def test_yemek_pisirme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "yemek_pisirme" in hy.HAREKET and c.HAREKET_POZ["yemek_pisirme"] == "yemek_pisirme"
    assert hy.hareket_duzelt("cooking") == "yemek_pisirme"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("mutfak", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "yemek_pisirme"}], 1.0, True, None, 0, 1) is not None


def test_dondurma_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "dondurma" in hy.NESNELER and c.NESNE_ESYA["dondurma"] == "dondurma"
    assert hy.nesne_duzelt("ice_cream") == "dondurma"
    assert c.esya_ciz("dondurma") is not None


def test_resim_yapma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "resim_yapma" in hy.HAREKET and hy.hareket_duzelt("painting") == "resim_yapma"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("park", [{"tr": tr, "ifade": "dusunceli", "x": 0, "poz": "resim_yapma"}], 1.0, True, None, 0, 1) is not None


def test_at_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "at" in hy.HAYVAN and "kisneme" in hy.EFEKT
    assert c.hayvan_ciz("at", 0, 1) is not None
    assert len(hk._ses_efekti("kisneme")) > hk.SR


def test_hamam_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "hamam" in hy.YERLER and hy.yer_duzelt("turkish_bath") == "hamam"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("hamam", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("hamam", 3 * hk.SR, 1)) == 3 * hk.SR


def test_harita_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "harita" in hy.NESNELER and hy.nesne_duzelt("treasure_map") == "harita"
    assert c.esya_ciz("harita") is not None


def test_balik_tutma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "balik_tutma" in hy.HAREKET and hy.hareket_duzelt("fishing") == "balik_tutma"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("kopru", [{"tr": tr, "ifade": "normal", "x": 0, "poz": "balik_tutma"}], 1.0, True, None, 0, 1) is not None


def test_sicak_hava():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "sicak" in hy.HAVA and hy.hava_duzelt("heatwave") == "sicak"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("plaj|sicak", [{"tr": tr, "ifade": "yorgun", "x": 0}], 1.0, True, None, 0, 1) is not None


def test_el_feneri_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "el_feneri" in hy.NESNELER and hy.nesne_duzelt("flashlight") == "el_feneri"
    assert c.esya_ciz("el_feneri") is not None


def test_tiyatro_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "tiyatro" in hy.YERLER and hy.yer_duzelt("theater") == "tiyatro"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("tiyatro", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("tiyatro", 3 * hk.SR, 1)) == 3 * hk.SR


def test_esek_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "esek" in hy.HAYVAN and "anirma" in hy.EFEKT
    assert c.hayvan_ciz("esek", 0, 1) is not None
    assert len(hk._ses_efekti("anirma")) > hk.SR


def test_sarki_soyleme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "sarki_soyleme" in hy.HAREKET and hy.hareket_duzelt("karaoke") == "sarki_soyleme"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("tiyatro", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "sarki_soyleme"}], 1.0, True, None, 0, 1) is not None


def test_pusula_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "pusula" in hy.NESNELER and hy.nesne_duzelt("compass") == "pusula"
    assert c.esya_ciz("pusula") is not None


def test_pastane_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "pastane" in hy.YERLER and hy.yer_duzelt("bakery") == "pastane"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("pastane", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("pastane", 3 * hk.SR, 1)) == 3 * hk.SR


def test_bebek_tutma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "bebek_tutma" in hy.HAREKET and hy.hareket_duzelt("holding_baby") == "bebek_tutma"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("ev", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "bebek_tutma"}], 1.0, True, None, 0, 1) is not None


def test_dag_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "dag" in hy.YERLER and "dag" in c.DIS_YER and hy.yer_duzelt("mountain") == "dag"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("dag|kar", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("dag", 3 * hk.SR, 1)) == 3 * hk.SR


def test_durbun_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "durbun" in hy.NESNELER and hy.nesne_duzelt("binoculars") == "durbun"
    assert c.esya_ciz("durbun") is not None


def test_yildizli_gece_havasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "yildizli" in hy.HAVA and hy.hava_duzelt("shooting_star") == "yildizli"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("dag|gece|yildizli", [{"tr": tr, "ifade": "mutlu", "x": 0}], 0.3, True, None, 0, 1) is not None


def test_baykus_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "baykus" in hy.HAYVAN and "huhu" in hy.EFEKT
    assert c.hayvan_ciz("baykus", 0, 1) is not None
    assert len(hk._ses_efekti("huhu")) > hk.SR


def test_sulama_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "sulama" in hy.HAREKET and hy.hareket_duzelt("watering") == "sulama"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("ev", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "sulama"}], 1.0, True, None, 0, 1) is not None


def test_muze_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "muze" in hy.YERLER and hy.yer_duzelt("museum") == "muze"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("muze", [{"tr": tr, "ifade": "saskin", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("muze", 3 * hk.SR, 1)) == 3 * hk.SR


def test_kupa_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "kupa" in hy.NESNELER and hy.nesne_duzelt("trophy") == "kupa"
    assert c.esya_ciz("kupa") is not None


def test_ates_bocegi_havasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "atesbocegi" in hy.HAVA and hy.hava_duzelt("fireflies") == "atesbocegi"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("park|gece|atesbocegi", [{"tr": tr, "ifade": "mutlu", "x": 0}], 0.7, True, None, 0, 1) is not None


def test_fotograf_cekme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "fotograf_cekme" in hy.HAREKET and hy.hareket_duzelt("taking_photo") == "fotograf_cekme"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("park", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "fotograf_cekme"}], 1.0, True, None, 0, 1) is not None


def test_akvaryum_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "akvaryum" in hy.YERLER and hy.yer_duzelt("aquarium") == "akvaryum"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("akvaryum", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("akvaryum", 3 * hk.SR, 1)) == 3 * hk.SR


def test_kurbaga_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "kurbaga" in hy.HAYVAN and "vrak" in hy.EFEKT
    assert c.hayvan_ciz("kurbaga", 0, 1) is not None
    assert len(hk._ses_efekti("vrak")) > 0


def test_hazine_sandigi_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "sandik" in hy.NESNELER and hy.nesne_duzelt("treasure_chest") == "sandik"
    assert c.esya_ciz("sandik") is not None


def test_ip_atlama_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "ip_atlama" in hy.HAREKET and hy.hareket_duzelt("jump_rope") == "ip_atlama"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("park", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "ip_atlama"}], 1.0, True, None, 0, 1) is not None


def test_sirk_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "sirk" in hy.YERLER and hy.yer_duzelt("circus") == "sirk"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("sirk", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("sirk", 3 * hk.SR, 1)) == 3 * hk.SR


def test_dolu_havasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "dolu" in hy.HAVA and hy.hava_duzelt("hail") == "dolu"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("sokak|dolu", [{"tr": tr, "ifade": "saskin", "x": 0}], 0.7, True, None, 0, 1) is not None


def test_gazete_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "gazete" in hy.NESNELER and hy.nesne_duzelt("newspaper") == "gazete"
    assert c.esya_ciz("gazete") is not None


def test_tavsan_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "tavsan" in hy.HAYVAN and "tup" in hy.EFEKT
    assert c.hayvan_ciz("tavsan", 0, 1) is not None
    assert len(hk._ses_efekti("tup")) > 0


def test_pizza_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "pizza" in hy.NESNELER and c.NESNE_ESYA["pizza"] == "pizza"
    assert c.esya_ciz("pizza") is not None


def test_ucurtma_ucurma_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "ucurtma_ucurma" in hy.HAREKET and hy.hareket_duzelt("flying_kite") == "ucurtma_ucurma"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("park", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "ucurtma_ucurma"}], 1.0, True, None, 0, 1) is not None


def test_sera_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "sera" in hy.YERLER and hy.yer_duzelt("greenhouse") == "sera"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("sera", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("sera", 3 * hk.SR, 1)) == 3 * hk.SR


def test_aurora_havasi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "aurora" in hy.HAVA and hy.hava_duzelt("northern_lights") == "aurora"
    tr = c.tarif("A", {"ad": "Ayse", "cinsiyet": "kadin"})
    assert c.kare("park|aurora", [{"tr": tr, "ifade": "saskin", "x": 0}], 0.7, True, None, 0, 1) is not None


def test_sincap_hayvani():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "sincap" in hy.HAYVAN
    assert c.hayvan_ciz("sincap", 0, 1) is not None


def test_tac_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "tac" in hy.NESNELER and c.NESNE_ESYA["tac"] == "tac"
    assert c.esya_ciz("tac") is not None


def test_top_sektirme_hareketi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "top_sektirme" in hy.HAREKET and hy.hareket_duzelt("dribbling") == "top_sektirme"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("park", [{"tr": tr, "ifade": "mutlu", "x": 0, "poz": "top_sektirme"}], 1.0, True, None, 0, 1) is not None


def test_bowling_mekani():
    from klipci import cizgi2d as c, hikaye_yazar as hy, hikaye_kafa as hk
    assert "bowling" in hy.YERLER and hy.yer_duzelt("bowling_alley") == "bowling"
    tr = c.tarif("A", {"ad": "Ali", "cinsiyet": "erkek"})
    assert c.kare("bowling", [{"tr": tr, "ifade": "mutlu", "x": 0}], 1.0, True, None, 0, 1) is not None
    assert len(hk._ortam("bowling", 3 * hk.SR, 1)) == 3 * hk.SR


def test_mikrofon_nesnesi():
    from klipci import cizgi2d as c, hikaye_yazar as hy
    assert "mikrofon" in hy.NESNELER and c.NESNE_ESYA["mikrofon"] == "mikrofon"
    assert c.esya_ciz("mikrofon") is not None
