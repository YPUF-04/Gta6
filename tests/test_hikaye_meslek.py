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
