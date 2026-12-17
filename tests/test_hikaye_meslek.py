from klipci.hikaye_yazar import _karakter_duzelt


def test_meslek_giydirir_ama_yazar_kazanir():
    kar = _karakter_duzelt({
        "a": {"meslek": "İtfaiye", "ad_tr": "Can"},
        "b": {"meslek": "bride", "govde": [200, 10, 10]},
        "c": {"meslek": "uzayli"},
        "d": {"meslek": "nurse", "cinsiyet": "erkek"},
    })
    assert kar["A"]["yaka"] == "isci" and kar["A"]["sapka"] == "baret" and kar["A"]["meslek"] == "itfaiye"
    assert kar["B"]["govde"] == [200, 10, 10] and kar["B"]["yaka"] == "elbise" and kar["B"]["cinsiyet"] == "kadin"
    assert "meslek" not in kar["C"] and kar["C"]["govde"] == [70, 90, 140]
    assert kar["D"]["cinsiyet"] == "erkek" and kar["D"]["yaka"] == "doktor"


def test_rolden_meslek_tahmini():
    kar = _karakter_duzelt({
        "a": {"rol_tr": "Hemşire Ayşe"},
        "b": {"rol_tr": "Kerem'in gelini"},
        "c": {"rol_tr": "Gelin"},
        "d": {"rol_en": "Police officer", "yaka": "palto"},
    })
    assert kar["A"]["meslek"] == "hemsire" and kar["A"]["yaka"] == "doktor"
    assert "meslek" not in kar["B"] and "meslek" not in kar["C"]
    assert kar["D"]["yaka"] == "palto" and "meslek" not in kar["D"]


def test_ikiz_gorunus_kopyalanir():
    kar = _karakter_duzelt({
        "ali": {"govde": [10, 20, 30], "sac": "kizil", "biyik": "kalin", "ad_tr": "Ali"},
        "veli": {"ikiz": "Ali", "ad_tr": "Veli", "gozluk": "normal"},
        "can": {"ikiz": "yok"},
    })
    assert kar["VELI"]["govde"] == [10, 20, 30] and kar["VELI"]["sac"] == "kizil" and kar["VELI"]["biyik"] == "kalin"
    assert kar["VELI"]["ad_tr"] == "Veli" and kar["VELI"]["gozluk"] == "normal" and kar["VELI"]["ikiz"] == "ALI"
    assert "ikiz" not in kar["CAN"] and "_kendi" not in kar["VELI"]


def test_bebek_nesnesi_var():
    from klipci import hikaye_yazar, hikaye_kafa
    assert "bebek" in hikaye_yazar.NESNELER and "semsiye" in hikaye_yazar.NESNELER
    assert hikaye_kafa._nesne("semsiye")[:, :, 3].max() == 255
    a = hikaye_kafa._nesne("bebek")
    assert a.shape[2] == 4 and a[:, :, 3].max() == 255


def test_hamile_yalniz_kadinda():
    kar = _karakter_duzelt({"a": {"cinsiyet": "kadin", "hamile": True}, "b": {"cinsiyet": "erkek", "hamile": True},
                            "c": {"cinsiyet": "kadin", "hamile": "evet"}})
    assert kar["A"]["hamile"] is True and "hamile" not in kar["B"] and "hamile" not in kar["C"]


def test_baston_yalniz_true():
    kar = _karakter_duzelt({"a": {"yas": "yasli", "baston": True}, "b": {"baston": "var"}})
    assert kar["A"]["baston"] is True and "baston" not in kar["B"]


def test_hirsiz_ciftci_postaci():
    kar = _karakter_duzelt({
        "a": {"rol_tr": "Hırsız"},
        "b": {"meslek": "farmer"},
        "c": {"rol_en": "the postman"},
    })
    assert kar["A"]["meslek"] == "hirsiz" and kar["A"]["yaka"] == "kapusonlu"
    assert kar["B"]["meslek"] == "ciftci" and kar["B"]["yaka"] == "tulum" and kar["B"]["sapka"] == "hasir"
    assert kar["C"]["meslek"] == "postaci" and kar["C"]["sapka"] == "kep"


def test_mahkum_turuncu_tulum():
    kar = _karakter_duzelt({"a": {"rol_tr": "Mahkûm Kemal"}, "b": {"meslek": "prisoner"}})
    assert kar["A"]["meslek"] == "mahkum" and kar["A"]["yaka"] == "tulum"
    assert kar["B"]["tulum_renk"] == [230, 110, 35]


def test_valiz_nesnesi():
    from klipci import hikaye_yazar, hikaye_kafa
    assert "valiz" in hikaye_yazar.NESNELER
    a = hikaye_kafa._nesne("valiz")
    assert a[:, :, 3].max() == 255 and a[-10:, :, 3].max() == 255   # tekerlekler resmin içinde


def test_sirt_cantasi_yalniz_true():
    kar = _karakter_duzelt({"a": {"sirt_cantasi": True, "yas": "cocuk"}, "b": {"sirt_cantasi": "evet"}})
    assert kar["A"]["sirt_cantasi"] is True and "sirt_cantasi" not in kar["B"]
