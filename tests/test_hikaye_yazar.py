

def test_yer_duzelt_es_anlamli_mekanlar():
    from klipci.hikaye_yazar import yer_duzelt
    assert yer_duzelt("sahil") == "plaj"
    assert yer_duzelt("Müze") == "galeri"
    assert yer_duzelt("hapishane hücresi") == "cezaevi"
    assert yer_duzelt("okul") == "okul"
    assert yer_duzelt("kütüphane") == "kutuphane"
    assert yer_duzelt("uzay gemisi") == "ev"
    assert yer_duzelt(None) == "ev"
