import pytest

from klipci import hikaye_yazar as hy


def test_dizi_kitleye_gore_yazilir(tmp_path, monkeypatch):
    istemler = []

    def yaz(istem, arama=False, sicaklik=1.0):
        istemler.append(istem)
        return ""
    monkeypatch.setattr(hy, "yazdir", yaz)
    for hesap in ("HIKAYE_EN", "HIKAYE_TR"):
        with pytest.raises(ValueError):
            hy.dizi_baslat(tmp_path, hesap, [])
    assert "mostly in the USA" in istemler[0] and "dollars" in istemler[0]
    assert "TURKISH audience" in istemler[1] and "lira" in istemler[1]
    assert hy.kitle_bolumu("ARENA1") == ""
