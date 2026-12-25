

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


def test_karakter_kimligi_farkli_yazilsa_da_bulunur():
    from klipci import hikaye_yazar as hy
    kar = {"ALI": {}, "ZEYNEP": {}}
    assert hy._id_bul("Ali", kar) == "ALI"
    assert hy._id_bul("ALİ", kar) == "ALI"
    assert hy._id_bul("zeynep_hanim", kar) == "ZEYNEP"
    assert hy._id_bul("MEHMET", kar) == "MEHMET"
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Yağmur yağdı {i}.", "metin_en": f"It rained {i}.",
                       "kisiler": [{"id": "Zeynep", "ifade": "mutlu"}], "konusan": "zeynep"}
                      for i in range(6)]}
    b = hy.bolum_duzelt(b, kar)
    assert b["sahneler"][0]["kisiler"][0]["id"] == "ZEYNEP"


def test_kamera_efekt_hayvan_duzeltilir():
    from klipci import hikaye_yazar as hy
    kar = {"ALI": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Yağmur yağdı {i}.", "metin_en": f"It rained {i}.", "kisiler": [{"id": "ALI"}],
                       "kamera": "close-up", "efekt": "kapı zili", "hayvan": "köpek"} for i in range(6)]}
    s = hy.bolum_duzelt(b, kar)["sahneler"][0]
    assert s["kamera"] == "yakin" and s["efekt"] == "zil" and s["hayvan"] == "kopek"


def test_sozluklerde_celisen_tekrar_yok():
    """Aynı anahtar iki kez farklı değerle yazılırsa ilki sessizce kaybolur."""
    import ast
    from collections import defaultdict
    from pathlib import Path
    kok = Path(__file__).resolve().parent.parent / "klipci"
    for ad in ("hikaye_yazar.py", "cizgi2d.py", "hikaye_kafa.py", "arena_kadro.py", "arena_ciz.py", "arena.py", "arena_ses.py"):
        for n in ast.walk(ast.parse((kok / ad).read_text(encoding="utf-8"))):
            if isinstance(n, ast.Dict):
                m = defaultdict(set)
                for k, v in zip(n.keys, n.values):
                    if isinstance(k, ast.Constant):
                        m[k.value].add(ast.dump(v))
                assert not [k for k, v in m.items() if len(v) > 1], (ad, n.lineno)
