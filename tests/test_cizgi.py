import cv2
import numpy as np


def test_cizgi_ornek_kareler(tmp_path, monkeypatch):
    from klipci import cizgi, hikaye

    def sahte(istem, hedef, tohum, deneme=6):
        assert "rubber hose cartoon" in istem
        cv2.imwrite(str(hedef), np.full((1365, 768, 3), 120, np.uint8))
        return hedef
    monkeypatch.setattr(hikaye, "gorsel_al", sahte)
    k = cizgi.ornek_kareler(tmp_path)
    assert len(k) == 3
    im = cv2.imread(str(k[0]))
    assert im.shape == (1920, 1080, 3)
    assert im[int(1920 * 0.64), 300:780].max() > 200      # ortada beyaz altyazı var


def test_cizgi_bolum_videosu(tmp_path, monkeypatch):
    import json
    from klipci import cizgi, hikaye, hikaye3d
    monkeypatch.setattr(hikaye3d, "KOK", tmp_path)
    monkeypatch.setattr(hikaye, "GORSEL_KLASOR", tmp_path / "g")
    istemler = []

    def sahte_gorsel(istem, hedef, tohum, deneme=6):
        istemler.append(istem)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(hedef), np.full((1365, 768, 3), 60 + len(istemler) * 20 % 180, np.uint8))
        return hedef
    monkeypatch.setattr(hikaye, "gorsel_al", sahte_gorsel)
    monkeypatch.setattr(hikaye, "seslendir", lambda metin, ses, td, ad, duygu="normal", ayar=None: (
        np.zeros(int(hikaye.SR * 1.6), np.float32), [(0.1, 0.5, "Bir"), (0.5, 0.9, "gün"), (0.9, 1.4, "kral.")]))
    h = hikaye.hikaye_oku("son_yuz_lira")
    yaz = lambda i: json.dumps({str(k): ["wide KEREM street", "close KEREM face"] for k in range(len(h["bolumler"]["1"]["sahneler"]))})
    out = cizgi.bolum_video("son_yuz_lira", "1", tmp_path / "v.mp4", "tr", yazici=yaz)
    assert out["yol"].exists() and out["tarz"] == "cizgi" and out["sure"] > 3
    assert all("rubber hose cartoon" in i for i in istemler) and any("wide KEREM" in i for i in istemler)
    assert cizgi.tarz_oku() == "cizgi"
    assert cizgi.tarz_yaz("çizgi") == "cizgi" and cizgi.tarz_oku() == "cizgi"


def test_karakter_tarifi_alanlardan():
    from klipci import cizgi
    t = cizgi.karakter_tarifi("HASAN", {"govde": [110, 80, 55], "yaka": "palto", "biyik": True, "sac": "beyaz"})
    assert "brown long coat" in t and "white hair" in t and "old man" in t


def test_ornek_kareler_eski_cizimi_kullanmaz(tmp_path, monkeypatch):
    from klipci import cizgi, hikaye
    (tmp_path / "o").mkdir()
    (tmp_path / "o" / "cizim_0.jpg").write_bytes(b"eski")
    cagri = []

    def sahte(istem, hedef, tohum, deneme=6):
        cagri.append(hedef.name)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(hedef), np.full((1365, 768, 3), 120, np.uint8))
        return hedef
    monkeypatch.setattr(hikaye, "gorsel_al", sahte)
    out = cizgi.ornek_kareler(tmp_path / "o")
    assert len(out) == 3 and len(cagri) == 3 and not (tmp_path / "o" / "cizim_0.jpg").exists()
