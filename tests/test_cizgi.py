import cv2
import numpy as np


def test_cizgi_ornek_kareler(tmp_path, monkeypatch):
    from klipci import cizgi, hikaye

    def sahte(istem, hedef, tohum, deneme=6):
        assert "hand-drawn cartoon" in istem
        cv2.imwrite(str(hedef), np.full((1365, 768, 3), 120, np.uint8))
        return hedef
    monkeypatch.setattr(hikaye, "gorsel_al", sahte)
    k = cizgi.ornek_kareler(tmp_path)
    assert len(k) == 3
    im = cv2.imread(str(k[0]))
    assert im.shape == (1920, 1080, 3)
    assert im[int(1920 * 0.64), 300:780].max() > 200      # ortada beyaz altyazı var
