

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


def test_hareket_duzelt():
    from klipci.hikaye_yazar import hareket_duzelt
    assert hareket_duzelt("sarılmak") == "sarilma"
    assert hareket_duzelt("kucaklama") == "sarilma"
    assert hareket_duzelt("alkışlama") == "alkis"
    assert hareket_duzelt("tokat atma") == "tokat"
    assert hareket_duzelt("gitmek") == "gitme"
    assert hareket_duzelt("el sallamak") == "el_sallama"
    assert hareket_duzelt("uçmak") == ""


def test_nesne_duzelt():
    from klipci.hikaye_yazar import nesne_duzelt
    assert nesne_duzelt("cüzdan") == "para"
    assert nesne_duzelt("Buket") == "cicek"
    assert nesne_duzelt("bavul") == "valiz"
    assert nesne_duzelt("mektuplar") == "mektup"
    assert nesne_duzelt("kılıç") == ""


def test_ifade_ve_duygu_duzelt():
    from klipci.hikaye_yazar import ifade_duzelt, duygu_duzelt
    assert ifade_duzelt("sinirli") == "kizgin"
    assert ifade_duzelt("Ağlayan") == "aglama"
    assert ifade_duzelt("şaşırmış") == "saskin"
    assert ifade_duzelt("kizginlik") == "kizgin"
    assert ifade_duzelt("xyz") == "normal"
    assert duygu_duzelt("gerilim") == "korku"
    assert duygu_duzelt("heyecanli") == "heyecan"
    assert duygu_duzelt(None) == "normal"
