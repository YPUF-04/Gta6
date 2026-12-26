import json

from klipci import hikaye_yazar as hy

KAR = {"ALI": {"ad_tr": "Ali", "ad_en": "Ali", "govde": [1, 2, 3]}, "ZEY": {"ad_tr": "Zeynep", "ad_en": "Zeynep", "govde": [1, 2, 3]}}


def _bolum(ilk="Kasadaki zarfta çocukluk fotoğrafı vardı.", ilk_en="The envelope in the safe held a childhood photo."):
    sah = [{"yer": "banka", "kisiler": [{"id": "ALI"}], "metin": ilk, "metin_en": ilk_en}]
    for i in range(8):
        sah.append({"yer": "banka", "kisiler": [{"id": "ZEY"}], "metin": f"Zeynep {i}. kez düşündü, çünkü sır büyüktü.",
                    "metin_en": f"Zeynep thought for the {i}th time, because the secret was big."})
    return {"dusunce": {"ters_kose": "the banker is her father"}, "sahneler": sah, "soru": "Ne yapmalı", "a": "Kasayı aç",
            "b": "Polisi ara", "gercekler": ["Ali has the key"], "ozet": "Ali found a photo."}


def test_klise_baslangic_reddedilir():
    b = _bolum("Bir gün Ali bankaya gitti.", "One day Ali went to the bank.")
    try:
        hy.bolum_duzelt(b, KAR)
    except ValueError as e:
        assert "klişe" in str(e)
    else:
        raise AssertionError("klişe geçti")


def test_dusunce_korunur_ve_kisalir():
    b = _bolum()
    b["dusunce"]["kanca"] = "x" * 900
    out = hy.bolum_duzelt(b, KAR)
    assert out["dusunce"]["ters_kose"] == "the banker is her father"
    assert len(out["dusunce"]["kanca"]) == 300
    assert "THINK FIRST" in hy.SEMA and "dusunce" in hy.SEMA


def test_seri_bilgisi_sir_ve_eski_ters_koseler():
    h = {"merkez_soru": "Who sent the envelope?", "buyuk_sir": "The banker is her father", "toplam_bolum": 8,
         "bolumler": {"1": {"dusunce": {"ters_kose": "the key was fake"}}, "2A": {"dusunce": "eski metin"}}}
    s = hy.seri_bilgisi(h, ["1", "2A"], 3)
    assert "Who sent the envelope?" in s and "ONE small new clue" in s and "the key was fake" in s
    assert "reveal it now" in hy.seri_bilgisi(h, ["1"], 7)
    assert hy.seri_bilgisi({"bolumler": {}}, ["1"], 2) == ""


def test_editor_yuksek_puanda_taslak_kalir(monkeypatch):
    b = hy.bolum_duzelt(_bolum(), KAR)
    monkeypatch.setattr(hy, "yazdir", lambda *a, **k: '{"puan": 9}')
    out = hy.gozden_gecir(b, KAR, "ctx")
    assert out is b and out["puan"] == 9


def test_editor_dusuk_puanda_duzeltir(monkeypatch):
    b = hy.bolum_duzelt(_bolum(), KAR)
    yeni = _bolum("Zarfı açınca Ali dondu kaldı.", "When Ali opened the envelope, he froze.")
    yeni.pop("gercekler")
    monkeypatch.setattr(hy, "yazdir", lambda *a, **k: json.dumps({"puan": 5, "sorunlar": ["hook weak"], "bolum": yeni}))
    out = hy.gozden_gecir(b, KAR, "ctx")
    assert out["sahneler"][0]["metin"].startswith("Zarfı açınca")
    assert out["gercekler"] == ["Ali has the key"] and out["duzeltildi"] == ["hook weak"]


def test_editor_bozuk_cevapta_taslak_kalir(monkeypatch):
    b = hy.bolum_duzelt(_bolum(), KAR)
    monkeypatch.setattr(hy, "yazdir", lambda *a, **k: "saçma")
    assert hy.gozden_gecir(b, KAR, "ctx") is b
    kotu = _bolum("Bir gün Ali gitti.", "One day Ali left.")
    monkeypatch.setattr(hy, "yazdir", lambda *a, **k: json.dumps({"puan": 4, "bolum": kotu}))
    assert hy.gozden_gecir(b, KAR, "ctx") is b
    monkeypatch.setattr(hy, "yazdir", lambda *a, **k: "")
    assert hy.gozden_gecir(b, KAR, "ctx") is b


def test_editor_kota_darken_atlanir(monkeypatch):
    b = hy.bolum_duzelt(_bolum(), KAR)
    monkeypatch.setattr(hy, "_kota_rahat", lambda: False)
    monkeypatch.setattr(hy, "yazdir", lambda *a, **k: (_ for _ in ()).throw(AssertionError("çağrılmamalı")))
    assert hy.gozden_gecir(b, KAR, "ctx") is b


def test_yeni_esyalar_kalir_bilinmeyen_silinir():
    b = _bolum()
    b["sahneler"][1]["nesne"] = "yuzuk"
    b["sahneler"][2]["nesne"] = "uzay_gemisi"
    out = hy.bolum_duzelt(b, KAR)
    assert out["sahneler"][1]["nesne"] == "yuzuk" and "nesne" not in out["sahneler"][2]
    assert "zarf" in hy.SEMA and "cicek" in hy.SEMA


def test_paylasim_ve_etiketler_temizlenir_aciklamaya_girer():
    from klipci import hikaye
    b = _bolum()
    b["paylasim"] = "Zarfın içindekini görünce herkes sustu https://x.com @ali"
    b["paylasim_en"] = "ok"
    b["etiketler"] = ["#İntikam", "düğün", "a", "intikam", "x y z", "aile", "sır"]
    out = hy.bolum_duzelt(b, KAR)
    assert out["paylasim"] == "Zarfın içindekini görünce herkes sustu"
    assert "paylasim_en" not in out
    assert out["etiketler"] == ["intikam", "düğün", "xyz", "aile"]
    s = {"baslik": "son yüz lira", "bolum": 2, "soru": "Ne yapmalı?", "a": "Aç", "b": "Kaç",
         "paylasim": out["paylasim"], "etiketler": out["etiketler"]}
    ac = hikaye.aciklama(s, "tr")
    assert ac.startswith("Zarfın içindekini görünce herkes sustu\n\nSon Yüz Lira | PART 2")
    assert ac.endswith("#intikam #düğün #xyz #aile")
    assert hikaye.yt_baslik(s, "tr") == "Zarfın içindekini görünce herkes sustu | Son Yüz Lira | PART 2 #shorts"
    eski = {k: v for k, v in s.items() if k not in ("paylasim", "etiketler")}
    assert hikaye.aciklama(eski, "tr").startswith("Son Yüz Lira | PART 2 📖")
    assert hikaye.yt_baslik(eski, "tr") == "Son Yüz Lira | PART 2 📖 #shorts"


def test_hareket_iki_kisilik_degilse_silinir():
    b = _bolum()
    b["sahneler"][0]["hareket"] = "sarilma"                    # tek kişi: sarılma olmaz
    b["sahneler"][1]["kisiler"] = [{"id": "ALI"}, {"id": "ZEY"}]
    b["sahneler"][1]["hareket"] = "sarilma"
    b["sahneler"][2]["hareket"] = "kutlama"
    b["sahneler"][3]["hareket"] = "ucmak"
    out = hy.bolum_duzelt(b, KAR)
    assert "hareket" not in out["sahneler"][0] and "hareket" not in out["sahneler"][3]
    assert out["sahneler"][1]["hareket"] == "sarilma" and out["sahneler"][2]["hareket"] == "kutlama"


def test_son_turler_yeni_diziyi_farkli_ture_yonlendirir(tmp_path):
    import os
    import time as _t
    for i, tur in enumerate(["ask", "intikam", "aile"]):
        f = tmp_path / f"oto_d{i}_hesap1.json"
        f.write_text(json.dumps({"konu_turu": tur}), encoding="utf-8")
        os.utime(f, (_t.time() + i, _t.time() + i))
    (tmp_path / "oto_x_baska.json").write_text(json.dumps({"konu_turu": "gizem"}), encoding="utf-8")
    assert hy.son_turler(tmp_path, "HESAP1") == ["aile", "intikam", "ask"]
    assert "DIFFERENT kind" in hy.son_turler_bolumu(["aile"]) and hy.son_turler_bolumu([]) == ""


def test_yeni_ifadeler_kabul_edilir():
    from klipci import hikaye_yazar, hikaye_kafa
    for i in ("aglama", "utangac", "kahkaha"):
        assert i in hikaye_yazar.IFADE
        assert hikaye_kafa.IFADE_2D[i] in hikaye_yazar.IFADE


def test_efekt_listesi_ve_sesleri():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    for e in hikaye_yazar.EFEKT:
        x = hikaye_kafa._ses_efekti(e)
        assert len(x) > 0 and np.isfinite(x).all() and np.abs(x).max() < 1.5


def test_bilinmeyen_efekt_silinir():
    from klipci import hikaye_yazar
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal",
         "soru_en": "What happens?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali kapıyı açtı {i}.", "metin_en": f"Ali opened the door {i}.",
                       "kisiler": [{"id": "ali"}], "efekt": "kapi" if i == 0 else "patlama"} for i in range(6)]}
    b = hikaye_yazar.bolum_duzelt(b, kar)
    assert b["sahneler"][0].get("efekt") == "kapi"
    assert "efekt" not in b["sahneler"][1]


def test_izleyici_istegi_rozeti_ve_aciklama():
    import numpy as np
    from klipci import hikaye, hikaye_kafa
    img = np.zeros((1920, 1080, 3), np.uint8)
    assert hikaye_kafa.istek_rozeti(img, 5.0, "tr", True) is img          # süresi dışında dokunmaz
    out = hikaye_kafa.istek_rozeti(img, 1.5, "tr", True)
    assert out.shape == img.shape and out.any()
    s = {"baslik": "X", "bolum": 1, "soru": "?", "a": "a", "b": "b", "istek": True}
    assert "yorumlarınızdaki bir istekten" in hikaye.aciklama(s, "tr")
    assert "request in your comments" in hikaye.aciklama(s, "en")
    assert "istekten" not in hikaye.aciklama({**s, "istek": False}, "tr")


def test_hava_dogrulanir():
    from klipci import hikaye_yazar
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Yağmur yağdı {i}.", "metin_en": f"It rained {i}.", "kisiler": [{"id": "ali"}],
                       "hava": ["yagmur", "gunesli"][i % 2]} for i in range(6)]}
    b = hikaye_yazar.bolum_duzelt(b, kar)
    assert b["sahneler"][0]["hava"] == "yagmur" and "hava" not in b["sahneler"][1]


def test_secim_rozeti_ve_aciklama():
    import numpy as np
    from klipci import hikaye, hikaye_kafa
    img = np.zeros((1920, 1080, 3), np.uint8)
    sec = {"harf": "B", "tr": "Geri ver", "en": "Give it back"}
    assert hikaye_kafa.secim_rozeti(img, 0.5, 1.0, sec, "tr", True) is img
    assert hikaye_kafa.secim_rozeti(img, 2.0, 1.0, None, "tr", True) is img
    assert hikaye_kafa.secim_rozeti(img, 2.0, 1.0, sec, "tr", True).any()
    s = {"baslik": "X", "bolum": 2, "soru": "?", "a": "a", "b": "b", "secilen": {"harf": "B", "metin": "Geri ver"}}
    assert "çoğunluk B dedi: Geri ver" in hikaye.aciklama(s, "tr")
    assert "most of you chose B" in hikaye.aciklama({**s, "secilen": {"harf": "B", "metin": "Give it back"}}, "en")


def test_kanca_yazisi_ilk_saniyelerde_cizilir_sonra_kaybolur():
    import numpy as np
    from klipci import hikaye_kafa as h
    bos = np.full((1920, 1080, 3), 90, np.uint8)
    metin = "Nobody believed the cleaner until the letter arrived"
    once = h.kanca_yazisi(bos.copy(), 1.0, metin, "en")
    sonra = h.kanca_yazisi(bos.copy(), 3.0, metin, "en")
    assert (once != bos).any()
    assert (sonra == bos).all()
    assert (h.kanca_yazisi(bos.copy(), 1.0, "", "tr") == bos).all()
    from klipci.hikaye import _secenek_satirlari
    satirlar = _secenek_satirlari(metin.upper(), 24)
    assert len(satirlar) <= 3 and " ".join(satirlar).split() == metin.upper().split()


def test_kanca_yazisi_uzun_cumleyi_kesmez_kucultur():
    import numpy as np
    from klipci import hikaye_kafa as h
    bos = np.full((1920, 1080, 3), 90, np.uint8)
    uzun = "Kimse temizlikçiye inanmadı ama o mektup geldiğinde herkesin yüzü bembeyaz oldu ve sustular"
    assert (h.kanca_yazisi(bos.copy(), 1.0, uzun, "tr") != bos).any()
    cok_uzun = " ".join(["kelime"] * 40)
    assert (h.kanca_yazisi(bos.copy(), 1.0, cok_uzun, "tr") == bos).all()


def test_yazar_istemi_kancayi_ve_acik_donguyu_anlatir():
    from klipci import hikaye_yazar as y
    assert "shown big on screen" in y.GOZDEN
    assert "Open a loop early" in y.SEMA and "shown big on screen" in y.SEMA


def test_hayvan_dogrulanir_ve_sesi_var():
    from klipci import hikaye_yazar, hikaye_kafa
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Köpek bekledi {i}.", "metin_en": f"The dog waited {i}.", "kisiler": [{"id": "ali"}],
                       "hayvan": ["kopek", "kedi", "zurafa"][i % 3], "efekt": ["havlama", "miyav", "kukreme"][i % 3]}
                      for i in range(6)]}
    b = hikaye_yazar.bolum_duzelt(b, kar)
    assert [s.get("hayvan") for s in b["sahneler"][:3]] == ["kopek", "kedi", None]
    assert [s.get("efekt") for s in b["sahneler"][:3]] == ["havlama", "miyav", None]
    for t in ("havlama", "miyav"):
        x = hikaye_kafa._ses_efekti(t)
        assert 0.4 * hikaye_kafa.SR < len(x) < 1.0 * hikaye_kafa.SR and 0.1 < abs(x).max() < 0.6


def test_yeni_mekanlar_yazarda_ve_sesi_var():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    assert "malikane" in hikaye_yazar.YERLER and "restoran" in hikaye_yazar.YERLER
    for y in ("malikane", "restoran", "kafe"):
        x = hikaye_kafa._ortam(y, hikaye_kafa.SR * 2, 3)
        assert x.dtype == np.float32 and len(x) == hikaye_kafa.SR * 2 and 0.003 < abs(x).max() < 0.08


def test_koy_mekani_ve_doga_sesi():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    assert "koy" in hikaye_yazar.YERLER
    x = hikaye_kafa._ortam("koy", hikaye_kafa.SR * 3, 4)
    assert x.dtype == np.float32 and 0.003 < abs(x).max() < 0.06


def test_gecmis_sahnesi_dogrulanir_ve_filtre_calisir():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali bu sabah çok üzgündü ve kapıya baktı {i}.", "metin_en": f"Ali was very sad this morning {i}.", "kisiler": [{"id": "ali"}],
                       "gecmis": ["10 yıl önce", "bu çok uzun bir zaman etiketi olmamalı aslında", ""][i % 3],
                       "gecmis_en": "10 years ago"} for i in range(6)]}
    b = hikaye_yazar.bolum_duzelt(b, kar)
    assert b["sahneler"][0]["gecmis"] == "10 yıl önce" and b["sahneler"][0]["gecmis_en"] == "10 years ago"
    assert "gecmis" not in b["sahneler"][1] and "gecmis" not in b["sahneler"][2]
    img = np.full((hikaye_kafa.H, hikaye_kafa.W, 3), 120, np.uint8)
    out = hikaye_kafa.gecmis_filtre(img, 5)
    assert out.shape == img.shape and out.dtype == np.uint8
    orta = out[hikaye_kafa.H // 2, hikaye_kafa.W // 2].astype(int)
    assert orta[2] > orta[0]                      # gri kare sıcak kahveye döner
    assert (hikaye_kafa.gecmis_yazi(out.copy(), 1.0, "10 YIL ÖNCE") != out).any()
    assert (hikaye_kafa.gecmis_yazi(out.copy(), 3.5, "10 YIL ÖNCE") == out).all()


def test_mesaj_bildirimi_dogrulanir_cizilir_ve_ses_verir():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali bu sabah çok üzgündü ve kapıya baktı {i}.", "metin_en": f"Ali was sad {i}.",
                       "kisiler": [{"id": "ali"}],
                       "mesaj": [{"kimden": "Patron", "metin": "Yarın   gelme.", "metin_en": "Don't come."},
                                 {"kimden": "Anne"}, "metin", {"metin": "Neredesin?"}][i % 4]} for i in range(6)]}
    b = hikaye_yazar.bolum_duzelt(b, kar)
    s = b["sahneler"]
    assert s[0]["mesaj"]["metin"] == "Yarın gelme." and s[0]["mesaj"]["kimden_en"] == "Patron"
    assert s[0]["nesne"] == "telefon" and "nesne" not in s[1]
    assert "mesaj" not in s[1] and "mesaj" not in s[2]
    assert s[3]["mesaj"]["kimden"] == "Mesaj" and s[3]["mesaj"]["kimden_en"] == "Message"
    img = np.full((hikaye_kafa.H, hikaye_kafa.W, 3), 60, np.uint8)
    assert (hikaye_kafa.mesaj_bildirimi(img.copy(), 0.2, "Patron", "Yarın gelme.", "tr") == img).all()   # henüz gelmedi
    assert (hikaye_kafa.mesaj_bildirimi(img.copy(), 1.5, "Patron", "Yarın gelme.", "tr") != img).any()
    assert (hikaye_kafa.mesaj_bildirimi(img.copy(), 5.0, "Patron", "Yarın gelme.", "tr") == img).all()   # gitti
    e = hikaye_kafa._ses_efekti("mesaj")
    assert e.dtype == np.float32 and 0.05 < float(np.abs(e).max()) < 0.6


def test_yazar_mesaj_alanini_biliyor():
    from klipci import hikaye_yazar
    assert '"mesaj"' in hikaye_yazar.SEMA and "phone notification" in hikaye_yazar.SEMA


def test_ic_ses_bulutu_en_fazla_iki_ve_cizilir():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali bu sabah çok üzgündü ve kapıya baktı {i}.", "metin_en": f"Ali was sad {i}.",
                       "kisiler": [{"id": "ali"}], "ic_ses": "Keşke hiç sormasaydım...",
                       **({"mesaj": {"metin": "Neredesin?"}} if i == 0 else {})} for i in range(6)]}
    b = hikaye_yazar.bolum_duzelt(b, kar)
    var = [bool(s.get("ic_ses")) for s in b["sahneler"]]
    assert var == [False, True, True, False, False, False]      # mesajlı sahnede yok, en fazla 2
    img = np.full((hikaye_kafa.H, hikaye_kafa.W, 3), 60, np.uint8)
    assert (hikaye_kafa.ic_ses_bulutu(img.copy(), 0.1, "Keşke hiç sormasaydım...") == img).all()
    out = hikaye_kafa.ic_ses_bulutu(img.copy(), 1.2, "Keşke hiç sormasaydım...")
    assert (out != img).any() and out[470, hikaye_kafa.W // 2].mean() > 200    # beyaz bulut ortada
    assert '"ic_ses"' in hikaye_yazar.SEMA


def test_secim_karti_sonra_takip_et_yazisina_doner():
    import numpy as np
    from klipci import hikaye_kafa
    img = np.full((hikaye_kafa.H, hikaye_kafa.W, 3), 80, np.uint8)
    b = {"soru": "Ne yapmalı?", "a": "Gitmeli", "b": "Kalmalı"}
    t0 = 10.0
    once = hikaye_kafa.secim_karti(img.copy(), t0 + 2.0, t0, b, "tr", "3")
    sonra = hikaye_kafa.secim_karti(img.copy(), t0 + 4.2, t0, b, "tr", "3")
    eski = hikaye_kafa.secim_karti(img.copy(), t0 + 4.2, t0, b, "tr")          # takip yazısı yoksa eskisi kalır
    alt = slice(800, 1700)
    assert (sonra[alt] != eski[alt]).any() and (once[alt] == hikaye_kafa.secim_karti(img.copy(), t0 + 2.0, t0, b, "tr")[alt]).all()
    son = hikaye_kafa.secim_karti(img.copy(), t0 + 4.2, t0, {**b, "son": True}, "tr", "9")
    assert (son[alt] != sonra[alt]).any()


def test_zaman_atlamasi():
    import numpy as np
    from klipci import hikaye_yazar, hikaye_kafa
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali bu sabah çok üzgündü ve kapıya baktı {i}.", "metin_en": f"Ali was sad {i}.",
                       "kisiler": [{"id": "ali"}], "zaman": ["1 hafta sonra", "3 gün sonra", "", "çok çok uzun bir zaman sonra işte"][i % 4],
                       "zaman_en": "3 days later"} for i in range(6)]}
    s = hikaye_yazar.bolum_duzelt(b, kar)["sahneler"]
    assert "zaman" not in s[0] and s[1]["zaman"] == "3 gün sonra" and "zaman" not in s[2] and "zaman" not in s[3]
    assert '"zaman"' in hikaye_yazar.SEMA
    img = np.full((hikaye_kafa.H, hikaye_kafa.W, 3), 120, np.uint8)
    o = hikaye_kafa.zaman_atlama(img.copy(), 0.5, "3 GÜN SONRA")
    assert o.mean() < img.mean() and (hikaye_kafa.zaman_atlama(img.copy(), 2.0, "3 GÜN SONRA") == img).all()


def test_yazar_sakal_secenegini_biliyor():
    import inspect
    from klipci import hikaye_yazar
    assert '"sakal": "dolu|keci"' in inspect.getsource(hikaye_yazar)


def test_plaj_mekani_ve_dalga_sesi():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    assert "plaj" in hikaye_yazar.YERLER
    x = hikaye_kafa._ortam("plaj", hikaye_kafa.SR * 8, 5)
    assert len(x) == hikaye_kafa.SR * 8 and np.isfinite(x).all() and 0.001 < np.abs(x).max() < 0.5
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert '"plaj": m_plaj' in kaynak and '"sahil": "plaj"' in kaynak and "m_koy, m_plaj" in kaynak


def test_insaat_mekani_ve_santiye_sesi():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    assert "insaat" in hikaye_yazar.YERLER
    x = hikaye_kafa._ortam("insaat", hikaye_kafa.SR * 12, 6)
    assert x.dtype == np.float32 and len(x) == hikaye_kafa.SR * 12 and 0.003 < np.abs(x).max() < 0.2
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert '"insaat": m_insaat' in kaynak and '"santiye": "insaat"' in kaynak and "m_plaj, m_insaat" in kaynak


def test_isim_etiketi_plani_ve_rol_temizligi():
    import numpy as np
    from klipci import hikaye_kafa, hikaye_yazar
    k = hikaye_yazar._karakter_duzelt({"ali": {"govde": [10, 10, 10], "ad_tr": "Ali", "rol_tr": "Sokak satıcısı",
                                               "rol_en": "a very long role that should be dropped here"},
                                       "AYSE": {"govde": [200, 50, 50], "ad_tr": "Ayşe", "ad_en": "Ashley"}})
    assert k["ALI"]["rol_tr"] == "Sokak satıcısı" and "rol_en" not in k["ALI"]
    sahneler = [{"kisiler": [{"id": "ALI"}]}, {"kisiler": [{"id": "ALI"}, {"id": "AYSE"}]},
                {"kisiler": [{"id": "AYSE"}]}]
    plan = hikaye_kafa.isim_plani(sahneler, [0.0, 6.0, 12.0, 17.0], k, "tr", None)
    assert [p[1] for p in plan] == ["Ali", "Ayşe"]
    assert plan[0][0] == 3.0 and plan[0][2] == "Sokak satıcısı" and plan[1][0] == 6.5
    assert hikaye_kafa.isim_plani(sahneler, [0.0, 5.0, 11.0, 16.0], k, "en", (1.0, 4.0))[1][1] == "Ashley"
    img = np.zeros((hikaye_kafa.H, hikaye_kafa.W, 3), np.uint8)
    out = hikaye_kafa.isim_etiketi(img.copy(), 1.0, "Ali", "Sokak satıcısı", (10, 10, 10), 1490)
    assert out[1400:1580, 40:400].max() > 150 and out[1400:1580, 800:].max() == 0


def test_ikinci_isim_etiketi_sagdan_gelir():
    import numpy as np
    from klipci import hikaye_kafa
    img = np.zeros((hikaye_kafa.H, hikaye_kafa.W, 3), np.uint8)
    out = hikaye_kafa.isim_etiketi(img, 1.0, "Hasan", "Milyoner", (120, 80, 50), 1490, sag=True)
    assert out[1400:1580, 700:1050].max() > 150 and out[1400:1580, :300].max() == 0


def test_gun_batimi_havasi_yazarda_ve_sahnede():
    from pathlib import Path
    from klipci import hikaye_yazar
    assert "gun_batimi" in hikaye_yazar.HAVA
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert '"gun_batimi": {"gunes"' in kaynak and "_gok_rengi(sc, hv.get(\"gok\")" in kaynak


def test_hikaye_videosu_kapak_karesi_yazar(tmp_path):
    import json
    from klipci import hikaye_kafa
    mp4 = tmp_path / "v" / "x.mp4"
    mp4.parent.mkdir()
    hikaye_kafa.kapak_karesi_yaz(mp4, 55.0)
    assert json.loads((mp4.parent / "kapak.json").read_text(encoding="utf-8")) == {"ms": 1200}
    (mp4.parent / "kapak.json").write_text('{"ms": 5}', encoding="utf-8")
    hikaye_kafa.kapak_karesi_yaz(mp4, 55.0)                     # var olan seçime dokunmaz
    assert json.loads((mp4.parent / "kapak.json").read_text(encoding="utf-8")) == {"ms": 5}


def test_sok_zaman_gecmis_sesleri():
    import numpy as np
    from klipci import hikaye_kafa
    for tur, uz in (("sok", 1.9), ("zaman", 0.8), ("gecmis", 1.6)):
        x = hikaye_kafa._ses_efekti(tur)
        assert x.dtype == np.float32 and abs(len(x) / hikaye_kafa.SR - uz) < 0.01
        assert np.isfinite(x).all() and 0.02 < np.abs(x).max() < 0.8


def test_eski_dizide_rol_istenir_ve_islenir():
    from klipci import hikaye_yazar as hy
    h = {"karakterler": {"ALI": {"govde": [1, 2, 3], "ad_tr": "Ali"},
                         "AYSE": {"govde": [1, 2, 3], "ad_tr": "Ayşe", "rol_tr": "Doktor"}}}
    istek = hy.rol_istegi(h)
    assert "roller" in istek and "ALI" in istek and "AYSE" not in istek
    hy.rolleri_isle(h, {"ali": {"rol_tr": "Sokak satıcısı", "rol_en": "Street vendor"},
                        "AYSE": {"rol_tr": "Hemşire"}, "YOK": {"rol_tr": "x"}})
    assert h["karakterler"]["ALI"]["rol_tr"] == "Sokak satıcısı" and h["karakterler"]["ALI"]["rol_en"] == "Street vendor"
    assert h["karakterler"]["AYSE"]["rol_tr"] == "Doktor"           # var olan role dokunulmaz
    assert hy.rol_istegi(h) == ""
    assert '"ipucu"' in hy.SEMA and '"yorum"' in hy.SEMA and "7) The last scene" in hy.GOZDEN


def test_son_bolum_aciklamasi_part_n_arti_bir_demez():
    from klipci import hikaye
    s = {"baslik": "SON 100 LİRA", "bolum": 8, "soru": "Sıradaki hikaye?", "a": "Kayıp mektup", "b": "Gizli miras",
         "paylasim": "", "son": True}
    ac = hikaye.aciklama(s, "tr")
    assert "SON BÖLÜM" in ac and "PART 9" not in ac and "yeni hikaye" in ac
    ac2 = hikaye.aciklama({**s, "son": False}, "tr")
    assert "PART 9 öyle devam edecek" in ac2 and "Takip et, PART 9" in ac2
    assert "FINAL PART" in hikaye.aciklama(s, "en") and "PART 9" not in hikaye.aciklama(s, "en")


def test_bolum_rozeti_metni_ve_cizim():
    import numpy as np
    from klipci import hikaye_kafa as k
    assert k.bolum_metni("3", False, "tr") == "BÖLÜM 3"
    assert k.bolum_metni(4, True, "tr") == "SON BÖLÜM"
    assert k.bolum_metni(2, False, "en") == "PART 2"
    img = np.zeros((k.H, k.W, 3), np.uint8)
    assert k.bolum_rozeti(img, 3.5, "BÖLÜM 2", False) is img          # süre bitince dokunmaz
    ciz = k.bolum_rozeti(img, 1.0, "BÖLÜM 2", False)
    assert ciz[150:250, :].any() and not ciz[400:, :].any() and not img.any()


def test_gok_rengi_degismeyince_yazmaz():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'if _GOK_ASIL.get("son") == anahtar' in kaynak


def test_galeri_ve_otel_mekanlari():
    from pathlib import Path
    from klipci import hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"galeri": m_galeri, "otel": m_otel' in kaynak
    assert "def _luks_araba(" in kaynak and '"showroom": "galeri"' in kaynak and '"hotel": "otel"' in kaynak
    assert "galeri" in hikaye_yazar.YERLER and "otel" in hikaye_yazar.YERLER


def test_kuyumcu_ve_luks_mekan_sesi():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa as k, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"kuyumcu": m_kuyumcu' in kaynak and '"jewelry": "kuyumcu"' in kaynak
    assert "kuyumcu" in hikaye_yazar.YERLER
    n = k.SR * 30
    for yer in ("otel", "galeri", "kuyumcu"):
        x = k._ortam(yer, n, 3)
        assert x.shape == (n,) and x.dtype == np.float32 and 0.0005 < np.abs(x).max() < 0.1


def test_sok_ani_kamera_vurusu():
    import numpy as np
    from klipci import hikaye_kafa as k
    assert k.sok_yakinlik(-0.1) == (1.0, 0.0, 0.0) and k.sok_yakinlik(2.5) == (1.0, 0.0, 0.0)
    z1, z2, z3 = (k.sok_yakinlik(x)[0] for x in (0.1, 0.35, 0.8))
    assert 1.02 < z1 < z2 < z3 <= 1.111
    assert k.sok_yakinlik(0.55)[1] != 0.0 and k.sok_yakinlik(1.1)[1] == 0.0      # sadece büyük notada sarsılır
    assert abs(k.sok_yakinlik(1.99)[0] - 1.0) < 0.01                              # sonunda geri açılır
    img = np.random.default_rng(1).integers(0, 255, (k.H, k.W, 3), np.uint8)
    out = k.sok_uygula(img, 0.6)
    assert out.shape == img.shape and not np.array_equal(out, img)
    assert k.sok_uygula(img, 3.0) is img


def test_yeni_beden_hareketleri():
    from pathlib import Path
    from klipci import hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    for h in ("el_sallama", "omuz_silkme", "diz_cokme"):
        assert h in hikaye_yazar.HAREKET and f'hareket == "{h}"' in kaynak
    assert '"el_sallama", "omuz_silkme", "diz_cokme"' in kaynak


def test_sis_havasi():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa as k, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"sis": {"gunes"' in kaynak and '_pus(sc, hv.get("pus")' in kaynak and 'mr.name = "sis_mr"' in kaynak
    assert "sis" in hikaye_yazar.HAVA
    x = k._sis_sesi(k.SR * 5, 1)
    assert x.dtype == np.float32 and 0.001 < np.abs(x).max() < 0.2


def test_aciklama_onceki_bolumler_profilde():
    from klipci import hikaye
    temel = {"baslik": "SON 100 LİRA", "soru": "Ne yapmalı?", "a": "x", "b": "y", "etiketler": []}
    assert "Önceki bölümler profilimde" in hikaye.aciklama({**temel, "bolum": 2}, "tr")
    assert "Önceki bölümler profilimde" not in hikaye.aciklama({**temel, "bolum": 1}, "tr")
    assert "Earlier parts are on my profile" in hikaye.aciklama({**temel, "bolum": 3}, "en")


def test_ic_mekan_gecesi():
    from pathlib import Path
    from klipci import hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "IC_GECE = {" in kaynak and "_pencere_gece(hava if ic_hv is not None else None)" in kaynak
    assert "sl.material = yeni" in kaynak
    assert "indoors only \"gece\"" in hikaye_yazar.SEMA


def test_yeni_esyalar_pasta_gunluk_kolye():
    from pathlib import Path
    import numpy as np
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    for t in ("pasta", "gunluk", "kolye"):
        assert t in hikaye_yazar.NESNELER and f'elif tur == "{t}":' in kaynak
        a = hikaye_kafa._nesne(t)
        assert a.shape == (420, 520, 4) and np.count_nonzero(a[:, :, 3]) > 1000


def test_ic_mekan_yagmuru():
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'IC_HAVA = {"gece": IC_GECE, "yagmur": IC_YAGMUR}' in kaynak and '"yagmur": ((96, 112, 132)' in kaynak
    assert "ev" not in hikaye_kafa.DIS_YERLER and "sokak" in hikaye_kafa.DIS_YERLER
    assert 'yagmur = grey rainy light' in hikaye_yazar.SEMA


def test_ic_yagmur_sesi_yumusak():
    import numpy as np
    from klipci import hikaye_kafa as k
    kaynak = open("klipci/hikaye_kafa.py", encoding="utf-8").read()
    i = kaynak.index("y_ = _bant(y_, 150, 1600) * ")
    carpan = float(kaynak[i:].split("* ")[1].split()[0])
    y = k._bant(k._yagmur_sesi(k.SR * 2, 1), 150, 1600) * carpan
    assert np.abs(y).max() < 0.08


def test_spor_salonu_mekani():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_spor(O):" in kaynak and '"spor": m_spor' in kaynak and '"gym": "spor"' in kaynak
    assert "spor" in hikaye_yazar.YERLER
    x = hikaye_kafa._ortam("spor", hikaye_kafa.SR * 6, 0)
    assert x.dtype == np.float32 and 0.005 < np.abs(x).max() < 0.2


def test_kuafor_mekani():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_kuafor(O):" in kaynak and '"kuafor": m_kuafor' in kaynak and '"berber": "kuafor"' in kaynak
    assert "kuafor" in hikaye_yazar.YERLER
    x = hikaye_kafa._ortam("kuafor", hikaye_kafa.SR * 10, 0)
    assert x.dtype == np.float32 and 0.005 < np.abs(x).max() < 0.2


def test_asansor_mekani_ve_yeni_konular():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_asansor(O):" in kaynak and '"asansor": m_asansor' in kaynak and '"elevator": "asansor"' in kaynak
    assert 'SADE_MEKAN = {"asansor"' in kaynak and '"asansor": []' in kaynak
    assert "asansor" in hikaye_yazar.YERLER and "degisim" in hikaye_yazar.KONU_TURLERI
    assert {"kayinvalide", "kayip_evlat", "ihanet", "piyango", "ikizler"} <= set(hikaye_yazar.KONU_TURLERI)
    x = hikaye_kafa._ortam("asansor", hikaye_kafa.SR * 5, 0)
    assert x.dtype == np.float32 and 0.003 < np.abs(x).max() < 0.2


def test_gelen_arama_ekrani():
    import numpy as np
    from klipci import hikaye_kafa as k, hikaye_yazar
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Aç", "b": "Açma", "soru_en": "What?", "a_en": "Answer", "b_en": "Ignore",
         "sahneler": [{"metin": f"Telefon çaldı {i}.", "metin_en": f"The phone rang {i}.", "kisiler": [{"id": "ali"}]}
                      for i in range(6)]}
    b["sahneler"][1]["arama"] = {"kimden": "Annem", "kimden_en": "Mom"}
    b["sahneler"][2]["arama"] = {"kimden": "Patron"}
    b["sahneler"][2]["mesaj"] = {"kimden": "Patron", "metin": "Gel."}
    b["sahneler"][3]["arama"] = "bozuk"
    out = hikaye_yazar.bolum_duzelt(b, kar)
    s = out["sahneler"]
    assert s[1]["arama"] == {"kimden": "Annem", "kimden_en": "Mom"} and s[1]["nesne"] == "telefon"
    assert "arama" not in s[2] and "arama" not in s[3]
    img = np.zeros((k.H, k.W, 3), np.uint8)
    assert k.arama_bildirimi(img.copy(), 0.2, "Annem", "tr").max() == 0          # henüz gelmedi
    assert k.arama_bildirimi(img.copy(), 1.5, "Annem", "tr").max() > 0           # ekranda
    assert k.arama_bildirimi(img.copy(), 1.5, "Mom", "en")[300:700].max() > 0
    assert '"arama": {{"kimden"' in open("klipci/hikaye_yazar.py", encoding="utf-8").read()


def test_son_dakika_haber_bandi():
    import numpy as np
    from klipci import hikaye_kafa as k, hikaye_yazar
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "A", "b": "B", "soru_en": "What?", "a_en": "A", "b_en": "B",
         "sahneler": [{"metin": f"Haber çıktı {i}.", "metin_en": f"News {i}.", "kisiler": [{"id": "ali"}],
                       "haber": {"metin": f"Şirket battı {i}", "metin_en": f"Company collapsed {i}"}}
                      for i in range(6)]}
    out = hikaye_yazar.bolum_duzelt(b, kar)
    assert [("haber" in s) for s in out["sahneler"]].count(True) == 1                 # bölümde en çok bir
    img = np.zeros((k.H, k.W, 3), np.uint8)
    assert k.haber_bandi(img.copy(), 0.2, "Şirket battı", "tr").max() == 0
    assert k.haber_bandi(img.copy(), 2.0, "Şirket battı", "tr").max() > 0
    e = k._ses_efekti("haber")
    assert e.dtype == np.float32 and 0.05 < np.abs(e).max() < 0.35


def test_metro_vagonu_mekani():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_metro(O):" in kaynak and '"metro": m_metro' in kaynak and '"subway": "metro"' in kaynak
    assert '"asansor", "metro"' in kaynak and '"metro": []' in kaynak
    assert "metro" in hikaye_yazar.YERLER
    x = hikaye_kafa._ortam("metro", hikaye_kafa.SR * 5, 0)
    assert x.dtype == np.float32 and 0.003 < np.abs(x).max() < 0.2


def test_balon_ve_2d_esyalar():
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'tur == "balon"' in kaynak and "balon" in hikaye_yazar.NESNELER
    tel = hikaye_kafa._nesne("telefon")
    for t in ("balon", "hediye", "cicek", "yuzuk", "anahtar"):
        a = hikaye_kafa._nesne(t)
        assert a.shape == (420, 520, 4) and a[:, :, 3].max() == 255 and not (a == tel).all()


def test_mezarlik_mekani():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa, hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_mezarlik(O):" in kaynak and '"mezarlik": m_mezarlik' in kaynak and '"mezar": "mezarlik"' in kaynak
    assert "m_insaat, m_mezarlik" in kaynak
    assert "mezarlik" in hikaye_yazar.YERLER and "mezarlik" in hikaye_kafa.DIS_YERLER
    x = hikaye_kafa._ortam("mezarlik", hikaye_kafa.SR * 12, 0)
    assert x.dtype == np.float32 and 0.003 < np.abs(x).max() < 0.2


def test_isaret_etme_ve_kol_kavusturma():
    from pathlib import Path
    from klipci import hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    for h in ("isaret_etme", "kol_kavusturma"):
        assert h in hikaye_yazar.HAREKET and f'hareket == "{h}"' in kaynak and f'"{h}"' in kaynak.split("HAREKETLER = (")[1][:300]


def test_mektup_notu_ekrani():
    import numpy as np
    from klipci import hikaye_kafa as k, hikaye_yazar
    spr = k._not_resmi("Seni hiç unutmadım. Bu evi sana bırakıyorum.")
    assert spr.shape[2] == 4 and spr[:, :, 3].max() == 255
    img = np.zeros((k.H, k.W, 3), np.uint8)
    once = k.not_kagidi(img.copy(), 0.1, "Merhaba")
    assert once.max() == 0
    sonra = k.not_kagidi(img.copy(), k.NOT_BAS + 1.5, "Merhaba")
    assert sonra.max() > 200
    e = k._ses_efekti("kagit")
    assert e.dtype == np.float32 and 0.01 < np.abs(e).max() < 0.5
    b = {"soru": "Ne olacak?", "a": "A", "b": "B", "soru_en": "What?", "a_en": "A", "b_en": "B",
         "sahneler": [{"metin": f"Mektubu açtı ve okudu {i}.", "metin_en": f"Letter {i}.", "kisiler": [{"id": "ali"}],
                       "not": {"metin": "Bu evi sana bırakıyorum."}} for i in range(6)]}
    sh = hikaye_yazar.bolum_duzelt(b, {"ali": {}})["sahneler"]
    assert [("not" in s) for s in sh].count(True) == 1
    ilk = next(s for s in sh if "not" in s)
    assert ilk["not"]["metin_en"] == "Bu evi sana bırakıyorum." and ilk.get("nesne") == "mektup"


def test_kutlamada_konfeti():
    import numpy as np
    from klipci import hikaye_kafa as k
    img = np.zeros((k.H, k.W, 3), np.uint8)
    assert k.konfeti(img.copy(), 0.1, 1).max() == 0                        # henüz başlamadı
    orta = k.konfeti(img.copy(), k.KONFETI_BAS + 1.2, 1)
    assert (orta.sum(axis=2) > 0).mean() > 0.002                           # ekranda renkli parçalar var
    assert k.konfeti(img.copy(), k.KONFETI_BAS + k.KONFETI_SURE + 0.1, 1).max() == 0


def test_eski_fotograf_ekrani():
    import numpy as np
    from klipci import hikaye_kafa as k, hikaye_yazar
    img = np.full((k.H, k.W, 3), 120, np.uint8)
    assert (k.foto_goster(img.copy(), 0.1, "1998", ("t", 0)) == 120).all()
    sonra = k.foto_goster(img.copy(), k.FOTO_BAS + 1.5, "1998, son yaz", ("t", 1))
    assert (sonra != 120).any()
    b = {"soru": "Ne olacak?", "a": "A", "b": "B", "soru_en": "What?", "a_en": "A", "b_en": "B",
         "sahneler": [{"metin": f"Fotoğrafa uzun uzun baktı {i}.", "metin_en": f"Photo {i}.",
                       "kisiler": [{"id": "ali"}], "foto": {"yazi": "1998, son yaz"}} for i in range(6)]}
    sh = hikaye_yazar.bolum_duzelt(b, {"ali": {}})["sahneler"]
    assert [("foto" in s) for s in sh].count(True) == 1
    assert next(s for s in sh if "foto" in s).get("nesne") == "fotograf"


def test_yarali_karakter():
    from pathlib import Path
    from klipci import hikaye_yazar
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def kostum_yara(ad, kafa, R):" in kaynak and 'dict(tarif_k, yarali=True)' in kaynak
    b = {"soru": "Ne olacak?", "a": "A", "b": "B", "soru_en": "What?", "a_en": "A", "b_en": "B",
         "sahneler": [{"metin": f"Kazadan sonra hastanede uyandı {i}.", "metin_en": f"Woke {i}.",
                       "kisiler": [{"id": "ali", "yarali": True if i == 3 else "evet"}]} for i in range(6)]}
    sh = hikaye_yazar.bolum_duzelt(b, {"ali": {}})["sahneler"]
    assert [k.get("yarali") for s in sh for k in s["kisiler"]] == [None] * 3 + [True] * 3   # yaralandıktan sonra hep
    assert all(k.get("yarali") in (True, None) for s in sh for k in s["kisiler"])


def test_zil_carpma_gok_efektleri():
    import numpy as np
    from klipci import hikaye_kafa as k
    for e in ("zil", "carpma", "gok"):
        assert e in hy.EFEKT and e in hy.SEMA
    kapi = k._ses_efekti("kapi")
    zil, carp, gok = k._ses_efekti("zil"), k._ses_efekti("carpma"), k._ses_efekti("gok")
    assert len({len(kapi), len(zil), len(carp), len(gok)}) == 4
    # zil: ilk vuruşta ~659 Hz baskın ton
    sp = np.abs(np.fft.rfft(zil[: k.SR // 3]))
    f = np.fft.rfftfreq(k.SR // 3, 1 / k.SR)[sp.argmax()]
    assert 600 < f < 720
    # çarpma: enerjinin çoğu ilk 0.3 saniyede; gök gürültüsü 2 saniyeden uzun
    assert (carp[: int(0.3 * k.SR)] ** 2).sum() > 0.7 * (carp ** 2).sum()
    assert len(gok) > 2 * k.SR


def test_gok_gurultusunde_simsek():
    import numpy as np
    from klipci import hikaye_kafa as k
    img = np.full((k.H, k.W, 3), 70, np.uint8)
    assert k.simsek(img, 0.0) is img and k.simsek(img, 0.8) is img
    cak = k.simsek(img, 0.08)
    assert cak.mean() > img.mean() + 40
    assert cak[..., 0].mean() > cak[..., 2].mean()        # soğuk, mavimsi ışık
    assert k.simsek(img, 0.12).mean() < cak.mean()         # çakma hızla söner
    kaynak = open(k.__file__, encoding="utf-8").read()
    assert 'sh.get("efekt") == "gok"' in kaynak


def test_yuz_kapama_hareketi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "yuz_kapama" in hy.HAREKET and 'hareket == "yuz_kapama"' in kaynak
    assert '"yuz_kapama"' in kaynak.split("HAREKETLER = (")[1][:300]
    assert "yuz_kapama = someone hides their face" in hy.SEMA
    blok = kaynak.split('hareket == "yuz_kapama"')[1].split("elif hareket")[0]
    assert "pv.scale" in blok and "aglama" in blok          # kol uzar ki eller büyük kafaya yetişsin


def test_cezaevi_hucresi():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_cezaevi(O):" in kaynak and '"cezaevi": m_cezaevi' in kaynak
    assert '"hapishane": "cezaevi"' in kaynak and '"hucre": "cezaevi"' in kaynak and '"jail": "cezaevi"' in kaynak
    assert '"cezaevi"}' in kaynak and '"cezaevi": []' in kaynak          # sade mekân, figüran yok
    assert "cezaevi" in hy.YERLER
    x = hikaye_kafa._ortam("cezaevi", hikaye_kafa.SR * 5, 0)
    assert x.dtype == np.float32 and 0.003 < np.abs(x).max() < 0.2


def test_telefonla_konusma_hareketi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "telefon_konusma" in hy.HAREKET and "def telefon_kulakta(" in kaynak
    assert '"telefon_konusma"' in kaynak.split("HAREKETLER = (")[1][:300]
    assert 'sh["nesne"] = "telefon"' in kaynak                 # telefonla konuşanın elinde telefon olur
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What happens?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali telefonu açtı ve konuştu {i}.", "metin_en": f"Ali answered the phone {i}.",
                       "kisiler": [{"id": "ali"}], "hareket": "telefon_konusma" if i == 0 else None} for i in range(6)]}
    b = hy.bolum_duzelt(b, kar)
    assert b["sahneler"][0]["hareket"] == "telefon_konusma" and b["sahneler"][0]["nesne"] == "telefon"


def test_cati_mekani():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_cati(O):" in kaynak and '"cati": m_cati' in kaynak and '"rooftop": "cati"' in kaynak
    assert "m_mezarlik, m_cati" in kaynak and "m_yol" in kaynak                     # dış mekân
    assert '"pcam"' in kaynak.split("def m_cati(O):")[1].split("\\ndef ")[0]   # gece şehir camları yanar
    assert "cati" in hy.YERLER and "cati" in hikaye_kafa.DIS_YERLER
    x = hikaye_kafa._ortam("cati", hikaye_kafa.SR * 8, 0)
    assert x.dtype == np.float32 and 0.003 < np.abs(x).max() < 0.2


def test_yazar_yeni_mekanlari_taniyor():
    for ad in ("cezaevi = a prison cell", "cati = a city rooftop", "mezarlik = a cemetery"):
        assert ad in hy.SEMA
    for y in ("cezaevi", "cati", "mezarlik", "metro", "asansor"):
        assert y in hy.YERLER


def test_tokat_ani():
    import re
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa as k
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "tokat" in hy.HAREKET and 'hareket == "tokat"' in kaynak
    an = float(re.search(r"^TOKAT_AN = ([0-9.]+)", kaynak, re.M).group(1))
    assert an == k.TOKAT_AN                                   # ses, sarsıntı ve el aynı anda
    e = k._ses_efekti("tokat")
    assert 0 < len(e) < k.SR and np.abs(e).max() < 1.5
    img = np.zeros((k.H, k.W, 3), np.uint8)
    img[:, : k.W // 2] = 200
    assert k.tokat_sarsinti(img, an - 0.2) is img and k.tokat_sarsinti(img, an + 0.5) is img
    assert not np.array_equal(k.tokat_sarsinti(img, an + 0.01), img)
    kar = {"ali": {}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What happens?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"metin": f"Ali çok kızdı ve bağırdı {i}.", "metin_en": f"Ali got angry {i}.",
                       "kisiler": [{"id": "ali"}], "hareket": "tokat"} for i in range(6)]}
    b = hy.bolum_duzelt(b, kar)
    assert all(s.get("hareket") != "tokat" for s in b["sahneler"])   # tek kişiyle tokat olmaz


def test_evet_hayir_bas_hareketi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "evet" in hy.HAREKET and "hayir" in hy.HAREKET
    assert 'hareket in ("evet", "hayir")' in kaynak and '"evet", "hayir")' in kaynak
    assert "evet = a clear nod" in hy.SEMA and "hayir = a firm head shake" in hy.SEMA


def test_orman_kamp_atesi():
    import numpy as np
    from pathlib import Path
    from klipci import hikaye_kafa as k
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "orman" in hy.YERLER and "orman = a forest camp" in hy.SEMA
    assert "_kamp_atesi(O, 0.0, 1.7)" in kaynak and '"alev": _CANLI["alev"][:]' in kaynak
    a = k._ortam("orman", k.SR * 3, 1)
    b = k._ortam("park", k.SR * 3, 1)
    assert len(a) == k.SR * 3 and np.abs(a).max() < 0.2
    assert not np.allclose(a, b)                     # ormanda ateş çıtırtısı var


def test_koli_esyasi():
    from pathlib import Path
    from klipci import hikaye_kafa as k
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "koli" in hy.NESNELER and "(koli)" in hy.SEMA
    assert 'tur == "koli"' in kaynak and "def koli_tasi(" in kaynak and '"nesne": sh.get("nesne")' in kaynak
    im = k._nesne("koli")
    assert im.shape[2] == 4 and im[:, :, 3].max() == 255
    assert not (im == k._nesne("telefon")).all()


def test_gitme_hareketi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "gitme" in hy.HAREKET and 'hareket == "gitme"' in kaynak
    assert '"gitme"' in kaynak and "gitme = one person turns their back" in hy.SEMA


def test_gitme_ayak_sesi():
    from pathlib import Path
    kaynak = Path("klipci/hikaye_kafa.py").read_text(encoding="utf-8")
    assert 's.get("hareket") == "gitme"' in kaynak and 'max(0.5, min(sure_, 3.2) * 0.35) + 0.2' in kaynak
    b = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "v = dt - max(0.5, sure * 0.35)" in b and "yurume = max(0.0, v - 0.2)" in b   # ses ile adım aynı an


def test_gitme_sonrasi_kalan_cekilir():
    from klipci import hikaye_kafa as k
    kel = [(0.1 + i * 0.5, 0.5 + i * 0.5, "kelime.") for i in range(8)]
    sh = {"kisiler": [{"id": "a", "ifade": "normal"}, {"id": "b", "ifade": "kizgin"}], "hareket": "gitme",
          "konusan": "a", "kamera": "yakin"}
    plan = k._cekim_plani([sh], [(0.0, None, kel)], 4.6)
    gec = [c for c in plan if c[0] >= 1.72 and c[2] != "genis"]
    assert gec and all(c[3] == 0 for c in gec)          # giden (b) gittikten sonra yakın çekim a'da
    sh2 = dict(sh, hareket=None)
    assert any(c[3] == 1 and c[2] != "genis" for c in k._cekim_plani([sh2], [(0.0, None, kel)], 4.6) if c[0] >= 1.72)


def test_evlilik_teklifi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "teklif" in hy.HAREKET and 'hareket == "teklif"' in kaynak and "def teklif_yuzuk(" in kaynak
    assert "teklif = a marriage proposal" in hy.SEMA
    kar = {"ali": {}, "ayse": {}}

    def bolum(kisiler):
        return {"soru": "Ne olacak?", "a": "Evet", "b": "Hayır", "soru_en": "What happens?", "a_en": "Yes",
                "b_en": "No", "sahneler": [{"metin": f"Ali diz çöktü ve sordu {i}.", "metin_en": f"Ali knelt {i}.",
                                            "kisiler": kisiler, "hareket": "teklif"} for i in range(6)]}
    b = hy.bolum_duzelt(bolum([{"id": "ali"}, {"id": "ayse"}]), kar)
    teklifler = [s for s in b["sahneler"] if s.get("hareket") == "teklif"]   # üst üste aynı hareket olmaz
    assert b["sahneler"][0].get("hareket") == "teklif" and all(s.get("nesne") == "yuzuk" for s in teklifler)
    b = hy.bolum_duzelt(bolum([{"id": "ali"}]), kar)
    assert all(s.get("hareket") != "teklif" for s in b["sahneler"])


def test_yatak_odasi_mekani():
    from pathlib import Path
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def m_yatak_odasi(O):" in kaynak and '"yatak_odasi": m_yatak_odasi' in kaynak
    assert '"bedroom": "yatak_odasi"' in kaynak and 'DOLU_MEKAN = {"yatak_odasi"' in kaynak
    govde = kaynak.split("def m_yatak_odasi(O):")[1].split("\ndef ")[0]
    assert '"abajurisik"' in govde and '"yastik"' in govde                  # sıcak komodin ışığı, yatak
    assert "yatak_odasi" in hy.YERLER and "yatak_odasi" not in hikaye_kafa.DIS_YERLER
    assert "yatak_odasi = a bedroom" in hy.SEMA


def test_bayilma_hareketi():
    from pathlib import Path
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"teklif", "bayilma"' in kaynak and 'elif hareket == "bayilma":' in kaynak
    assert "bayilma" in hy.HAREKET and "bayilma = someone hears shocking news" in hy.SEMA
    assert hikaye_kafa.BAYILMA_AN == float(kaynak.split("BAYILMA_AN = ")[1].split()[0])   # ses düşüşle aynı anda
    e = hikaye_kafa._ses_efekti("dusme")
    assert e.dtype.name == "float32" and 0.1 < abs(e).max() < 1.0
    kel = [(0.1 + i * 0.5, 0.5 + i * 0.5, "kelime.") for i in range(8)]
    sahneler = [{"yer": "ev", "kisiler": [{"id": "a", "ifade": "normal"}, {"id": "b", "ifade": "sok"}],
                 "konusan": "a", "hareket": "bayilma", "kamera": "yakin"}]
    plan = hikaye_kafa._cekim_plani(sahneler, [(0.0, None, kel)], 4.6)
    sonra = [c for c in plan if c[0] >= hikaye_kafa.BAYILMA_AN - 0.2 and c[2] != "genis"]
    assert sonra and all(c[3] != 1 for c in sonra)          # yere düşenin boş kadrajı değil, yanındaki çekilir


def test_yatakta_oturan_kisi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert "def yatakta_pozu(c, t):" in kaynak and '"yatak_odasi": ((' in kaynak and 'kutu("yatakyorgan"' in kaynak
    kar = {"ali": {"ad": "Ali"}, "ayse": {"ad": "Ayşe"}}
    b = {"soru": "Ne olacak?", "a": "Git", "b": "Kal", "soru_en": "What happens?", "a_en": "Go", "b_en": "Stay",
         "sahneler": [{"yer": "yatak_odasi" if i < 3 else "ev", "metin": f"Ali hasta yatıyordu {i}.",
                       "metin_en": f"Ali was sick {i}.",
                                       "kisiler": [{"id": "ali", "yatakta": True}, {"id": "ayse", "yatakta": True}],
                                       "hareket": "gitme" if i == 1 else None} for i in range(6)]}
    b = hy.bolum_duzelt(b, kar)
    s0, s1, s3 = b["sahneler"][0], b["sahneler"][1], b["sahneler"][3]
    assert s0["kisiler"][0]["yatakta"] is True and "yatakta" not in s0["kisiler"][1]     # en fazla bir kişi
    assert not any(k.get("yatakta") for k in s1["kisiler"])                              # giderken yatakta olmaz
    assert not any(k.get("yatakta") for k in s3["kisiler"])                              # yataksız mekânda olmaz
    assert '"yatakta": true' in hy.SEMA


def test_uyku_yuzu():
    from pathlib import Path
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"uyku": (' in kaynak and 'gtip == "uyku"' in kaynak and 'elif ifade == "uyku":' in kaynak
    assert 'tur.startswith("z")' in kaynak                            # başının üstünde süzülen Z'ler
    assert '"uyku": "normal"' in kaynak and hikaye_kafa.IFADE_2D["uyku"] == "normal"   # eski/2B yüzlerde normal
    assert "uyku" in hy.IFADE and '"uyku" (fast asleep' in hy.SEMA


def test_yol_mekani():
    from pathlib import Path
    import numpy as np
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"yol": m_yol' in kaynak and '"otostop": "yol"' in kaynak
    assert "m_cati, m_yol" in kaynak                                    # dış mekan ışığı
    assert '_CANLI["flasor"]' in kaynak                                 # dörtlüler yanıp söner
    assert "yol" in hy.YERLER and "yol" in hikaye_kafa.DIS_YERLER
    o = hikaye_kafa._ortam("yol", hikaye_kafa.SR * 3, 6)
    assert o.dtype == np.float32 and 0.003 < float(np.abs(o).max()) < 0.2


def test_kafa_kasima_hareketi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"bayilma", "kafa_kasima"' in kaynak and 'elif hareket == "kafa_kasima":' in kaynak
    assert "KASIMA_KOL = (" in kaynak and "sure - 0.75" in kaynak        # sahne boyunca kaşır
    assert "kafa_kasima" in hy.HAREKET and "kafa_kasima = someone scratches" in hy.SEMA


def test_alkis_hareketi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"kafa_kasima", "alkis"' in kaynak and 'elif hareket == "alkis":' in kaynak and "ALKIS_KOL = (" in kaynak
    assert '"alkis": "alkis"' in Path("klipci/hikaye_kafa.py").read_text(encoding="utf-8")   # alkış sesi kendiliğinden
    assert "alkis" in hy.HAREKET and "alkis = everyone claps" in hy.SEMA


def test_ofke_damari():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'if ifade == "kizgin" and damlalar is not None' in kaynak and '"damar"))' in kaynak
    assert 'elif tur == "damar":' in kaynak                             # zonklar, aşağı süzülmez


def test_sasirma_unlemi():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'if ifade == "saskin" and damlalar is not None' in kaynak and '"unlem"))' in kaynak
    assert 'elif tur == "unlem":' in kaynak and "g_ > 1.9" in kaynak     # belirir, biraz kalır, kaybolur


def test_dusunce_soru_isareti():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'if ifade == "dusunceli" and damlalar is not None' in kaynak and '"soru"))' in kaynak
    assert 'elif tur == "soru":' in kaynak and "(g_ - 2.4) / 0.4" in kaynak   # bir süre sonra kaybolur


def test_korku_cizgileri():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'if ifade == "korku" and s > 0:' in kaynak and '_dehset"' in kaynak


def test_asik_yuzu():
    from pathlib import Path
    from klipci import hikaye_kafa
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert '"asik": (' in kaynak and 'gtip == "kalp"' in kaynak and 'elif ifade == "asik":' in kaynak
    assert 'tur.startswith("kalp")' in kaynak and "def _kalp(" in kaynak           # kalp gözler + süzülen kalpler
    assert hikaye_kafa.IFADE_2D["asik"] == "mutlu" and '"asik": "mutlu"}' in kaynak
    assert "asik" in hy.IFADE and '"asik" (heart eyes' in hy.SEMA


def test_konfeti():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'KONFETI_HAREKET = {"kutlama": 0.5, "alkis": 0.3}' in kaynak
    assert "def konfeti_kur(" in kaynak and 'konfeti_oynat(sh["konfeti"]' in kaynak and '"konfeti": konf,' in kaynak


def test_uzgun_kara_bulut():
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    assert 'if ifade == "uzgun" and damlalar is not None' in kaynak and '"karabulut"))' in kaynak
    assert 'elif tur == "karabulut":' in kaynak and 'tur.startswith("cise")' in kaynak


def test_isaret_sesleri():
    import numpy as np
    from klipci import hikaye_kafa
    for t_ in ("boing", "pirilti"):
        e = hikaye_kafa._ses_efekti(t_)
        assert e.dtype == np.float32 and 0.03 < float(np.abs(e).max()) < 0.5
    from pathlib import Path
    assert '("saskin", "boing", 0.55)' in Path("klipci/hikaye_kafa.py").read_text(encoding="utf-8")


def test_utanc_ter_damlasi():
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'ifade == "utangac" and damlalar is not None' in kaynak
    assert '"utanter"' in kaynak and 'tur == "utanter"' in kaynak


def test_fikir_ampulu():
    from pathlib import Path
    from klipci import hikaye_kafa as hk
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert "fikir" in hy.HAREKET and "fikir = someone suddenly gets an idea" in hy.SEMA
    assert '"kafa_kasima", "alkis", "fikir"' in kaynak
    assert "def fikir_ampul_kur(" in kaynak and "fikir_oynat(sh[\"fikir\"], dt, t)" in kaynak
    assert "FIKIR_AN = 0.7" in kaynak and hk.FIKIR_AN == 0.7
    e = hk._ses_efekti("ding")
    assert 0.6 < len(e) / hk.SR < 1.0 and 0.05 < abs(e).max() < 0.2


def test_ofke_buhari():
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'f"buhar{bi}"' in kaynak and 'tur.startswith("buhar")' in kaynak


def test_el_ovusturma():
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert "el_ovusturma" in hy.HAREKET and "el_ovusturma = someone slyly rubs" in hy.SEMA
    assert 'elif hareket == "el_ovusturma":' in kaynak and '"fikir", "el_ovusturma"' in kaynak


def test_istasyon_mekani():
    from pathlib import Path
    import numpy as np
    from klipci import hikaye_kafa
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert '"istasyon": m_istasyon' in kaynak and '"gar": "istasyon"' in kaynak and "m_yol, m_istasyon) else" in kaynak
    assert "istasyon" in hy.YERLER and "istasyon = a night train platform" in hy.SEMA
    assert "istasyon" in hikaye_kafa.DIS_YERLER
    o = hikaye_kafa._ortam("istasyon", hikaye_kafa.SR * 3, 6)
    assert o.dtype == np.float32 and 0.003 < float(np.abs(o).max()) < 0.2


def test_tren_kalkisi():
    from pathlib import Path
    from klipci import hikaye_kafa as hk
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'TREN_KALKIS = ("el_sallama",)' in kaynak and "def tren_oynat(" in kaynak and '_CANLI["tren"].append(tb)' in kaynak
    assert kaynak.count("ebeveyn=tb") >= 10
    e = hk._ses_efekti("duduk")
    assert 1.0 < len(e) / hk.SR < 2.0 and 0.05 < abs(e).max() < 0.2


def test_kahkaha_haha():
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'ifade == "kahkaha" and damlalar is not None' in kaynak
    assert 'tur.startswith("haha")' in kaynak


def test_sinsi_parilti():
    from pathlib import Path
    kok = Path(__file__).resolve().parents[1] / "klipci"
    kaynak = (kok / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'ifade == "sinsi" and damlalar is not None' in kaynak
    assert 'tur == "sinsipar"' in kaynak
    assert '("sinsi", "parilti", 0.55)' in (kok / "hikaye_kafa.py").read_text(encoding="utf-8")


def test_dans_hareketi():
    from pathlib import Path
    kok = Path(__file__).resolve().parents[1] / "klipci"
    kaynak = (kok / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'elif hareket == "dans":' in kaynak and '"el_ovusturma", "dans"' in kaynak
    assert '"dans": "dans",' in (kok / "hikaye_kafa.py").read_text(encoding="utf-8")
    assert "dans" in hy.HAREKET and "dans = the happy ones" in hy.SEMA


def test_selfie_hareketi():
    from pathlib import Path
    kok = Path(__file__).resolve().parents[1] / "klipci"
    kaynak = (kok / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'elif hareket == "selfie":' in kaynak and "def selfie_cek(" in kaynak and '"dans", "selfie"' in kaynak
    kafa = (kok / "hikaye_kafa.py").read_text(encoding="utf-8")
    assert 'if tur == "deklansor"' in kafa and "SELFIE_AN = 1.3" in kafa
    assert "selfie" in hy.HAREKET and "selfie = the first character" in hy.SEMA


def test_saat_bakma():
    from pathlib import Path
    kok = Path(__file__).resolve().parents[1] / "klipci"
    kaynak = (kok / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'elif hareket == "saat_bakma":' in kaynak and "def kol_saati_kur(" in kaynak
    assert 'if tur == "tiktak"' in (kok / "hikaye_kafa.py").read_text(encoding="utf-8")
    assert "saat_bakma" in hy.HAREKET and "saat_bakma = someone impatiently" in hy.SEMA


def test_saat_ikonu():
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "blender_sahne.py").read_text(encoding="utf-8")
    assert "def saat_ikon_kur(" in kaynak and "def saat_oynat(" in kaynak and 'f.get("tur") == "saat"' in kaynak


def test_kalp_kirilmasi():
    from pathlib import Path
    kok = Path(__file__).resolve().parents[1] / "klipci"
    kaynak = (kok / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'elif hareket == "kalp_kirilmasi":' in kaynak and "def kalp_ikon_kur(" in kaynak
    assert 'if tur == "kirilma"' in (kok / "hikaye_kafa.py").read_text(encoding="utf-8")
    assert "kalp_kirilmasi" in hy.HAREKET and "kalp_kirilmasi = a red heart" in hy.SEMA


def test_sus_hareketi():
    from pathlib import Path
    kok = Path(__file__).resolve().parents[1] / "klipci"
    assert 'elif hareket == "sus":' in (kok / "blender_sahne.py").read_text(encoding="utf-8")
    assert 'if tur == "sus"' in (kok / "hikaye_kafa.py").read_text(encoding="utf-8")
    assert "sus" in hy.HAREKET and "sus = someone puts a finger" in hy.SEMA


def test_ayni_hareket_ust_uste_olmaz():
    b = _bolum()
    for s in b["sahneler"]:
        s["hareket"] = "alkis"
    out = hy.bolum_duzelt(b, KAR)
    h = [s.get("hareket") for s in out["sahneler"]]
    assert all(not (x and x == y) for x, y in zip(h, h[1:]))
    assert "every second scene" in hy.SEMA


def test_ses_dili_ve_kapanis_sesi():
    from pathlib import Path
    from klipci import hikaye
    hikaye.SES_DIL[0] = "tr"
    assert "Turkish" in hikaye._dil_notu("Sırada kim dövüşsün? Yoruma yaz!")
    assert "never speak English" in hikaye._dil_notu("Hadi bakalim")
    hikaye.SES_DIL[0] = "en"
    assert "English" in hikaye._dil_notu("Who should fight next?")
    assert "Turkish" in hikaye._dil_notu("Gökten yıldırım düştü!")
    hikaye.SES_DIL[0] = "tr"
    assert "kapanis" in hikaye.GEMINI_DUYGU
    k = (Path(__file__).resolve().parents[1] / "klipci" / "arena_ciz.py").read_text(encoding="utf-8")
    assert 'duygu = "kapanis"' in k and "gemini_dosya, metin, yol, duygu, \"Fenrir\", DIL" in k
    assert "son formuna geçti" in k          # İngilizce evre adı Türkçe videoda okunmaz


def test_toplar_hep_gozlu_cizilir():
    from klipci import arena_ciz
    eski = arena_ciz.RESIM_KULLAN
    arena_ciz.RESIM_KULLAN = True
    try:
        assert arena_ciz._resim_yolu({"id": "sword", "ad": "SWORD", "gor": {"top": True}}) is None
    finally:
        arena_ciz.RESIM_KULLAN = eski


def test_hikaye_tutarliligi():
    kar = {"ali": {}, "ayse": {}}
    sah = [{"metin": f"Ali şöyle dedi {i}.", "metin_en": f"Ali said {i}.",
            "kisiler": [{"id": "ali", "ifade": "mutlu"}, {"id": "ayse", "ifade": "normal"}]} for i in range(6)]
    sah[1]["hareket"] = "yuz_kapama"
    sah[1]["konusan"], sah[1]["replik"] = "ayse", True
    sah[2]["kisiler"][0]["yarali"] = True
    b = hy.bolum_duzelt({"soru": "Ne olacak?", "a": "Evet", "b": "Hayır", "sahneler": sah}, kar)
    s1 = b["sahneler"][1]["kisiler"]
    assert s1[1]["ifade"] == "aglama" and s1[0]["ifade"] == "mutlu"      # yüzünü kapatan ağlıyor
    assert all(s["kisiler"][0].get("yarali") for s in b["sahneler"][2:])  # yara sonraki sahnelerde de var
    assert not b["sahneler"][1]["kisiler"][0].get("yarali")
    assert "The pictures match the words" in hy.GOZDEN and "score is 9 or more" in hy.GOZDEN


def test_replik_temizligi():
    s = {"metin": '"Gitme, lütfen!" dedi Ayşe.', "metin_en": '"Don\'t go, please!" Ayse said.', "replik": True}
    hy._replik_temizle(s)
    assert s["metin"] == "Gitme, lütfen!" and s["metin_en"] == "Don't go, please!" and s["replik"]
    s = {"metin": "Ayşe ona gitmemesini söyledi ve ağladı, sonra sordu.", "metin_en": "x", "replik": True}
    hy._replik_temizle(s)
    assert s["replik"] is False
    s = {"metin": "Bunu bana nasıl yaparsın?", "metin_en": "How could you?", "replik": True}
    hy._replik_temizle(s)
    assert s["metin"] == "Bunu bana nasıl yaparsın?" and s["replik"]


def test_karakter_sesleri_cinsiyete_uyar_ve_farkli():
    from klipci import hikaye_kafa as hk
    h = {"karakterler": {
        "AYSE": {"sac_tip": "uzun", "ses": {"perde": 3}},
        "MEHMET": {"sac_tip": "kisa"},
        "ZEYNEP": {"cinsiyet": "kadin"},
        "ALI": {"cinsiyet": "erkek"},
        "NINE": {"esarp": True, "yas": "yasli"},
        "OZEL": {"ses": {"gemini": "Fenrir"}},
    }}
    s = {k: hk.karakter_sesi(h, k)["gemini"] for k in h["karakterler"]}
    assert s["AYSE"] in hk.KADIN_SES and s["ZEYNEP"] in hk.KADIN_SES and s["AYSE"] != s["ZEYNEP"]
    assert s["MEHMET"] in hk.ERKEK_SES and s["ALI"] in hk.ERKEK_SES and s["MEHMET"] != s["ALI"]
    assert s["NINE"] == "Gacrux" and s["OZEL"] == "Fenrir"
    assert "Charon" not in s.values()
    assert hk.karakter_sesi(h, "AYSE")["perde"] == 3


def test_tek_oyuncu_hareketi_konusan_yapar():
    import ast
    from pathlib import Path
    kaynak = Path("klipci/blender_sahne.py").read_text(encoding="utf-8")
    agac = ast.parse(kaynak)
    ad_ = {"_saat_kisi", "_fikir_kisi", "_kalp_kisi"}
    ns: dict = {}
    for d in agac.body:
        if isinstance(d, ast.FunctionDef) and d.name in ad_:
            exec(compile(ast.Module([d], []), "x", "exec"), ns)
    a = {"id": "A", "ifade": "normal", "don": 0.0}
    b = {"id": "B", "ifade": "normal", "don": 0.5, "konusan_mi": True}
    for f in ad_:
        assert ns[f]([a, b]) is b                      # konuşan uygun yüzdeyse hareketi o yapar
        assert ns[f]([a, dict(b, konusan_mi=False)]) is a
    assert 'TEK_OYUNCU = {"fikir": _fikir_kisi, "saat_bakma": _saat_kisi, "kalp_kirilmasi": _kalp_kisi}' in kaynak
    assert "_ust_ikonlari_gizle(c)" in kaynak


def test_cinsiyet_alani_duzelir():
    k = hy._karakter_duzelt({"a": {"cinsiyet": "Female"}, "b": {"cinsiyet": "erkek"}, "c": {"cinsiyet": "?"}})
    assert k["A"]["cinsiyet"] == "kadin" and k["B"]["cinsiyet"] == "erkek" and "cinsiyet" not in k["C"]
