

def test_yer_duzelt_es_anlamli_mekanlar():
    from klipci.hikaye_yazar import yer_duzelt
    assert yer_duzelt("sahil") == "plaj"
    assert yer_duzelt("Müze") == "galeri"
    assert yer_duzelt("hapishane hücresi") == "cezaevi"
    assert yer_duzelt("okul") == "okul"
    assert yer_duzelt("kütüphane") == "kutuphane"
    assert yer_duzelt("uzay gemisi") == "ev"
    assert yer_duzelt(None) == "ev"


def test_hava_duzelt():
    from klipci.hikaye_yazar import hava_duzelt
    assert hava_duzelt("akşam") == "gun_batimi"
    assert hava_duzelt("Yağmurlu") == "yagmur"
    assert hava_duzelt("gun batimi") == "gun_batimi"
    assert hava_duzelt("gece") == "gece"
    assert hava_duzelt("güneşli") == ""
    assert hava_duzelt(None) == ""
