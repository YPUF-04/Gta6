from klipci import hikaye_yazar as hy


def test_istek_sec_oy_ve_kisa_yorumlari_atar():
    y = [{"metin": "A", "begeni": 5}, {"metin": "bence B olsun", "begeni": 1}, {"metin": "harika"},
         {"metin": "Kerem intikam alsın lütfen devamı gelsin @ali", "begeni": 9},
         {"metin": "uçak hikayesi yapın https://x.com", "begeni": 2}]
    out = hy.istek_sec(y)
    assert out[0] == ("Kerem intikam alsın lütfen devamı gelsin", 9)
    assert ("uçak hikayesi yapın", 2) in out
    assert all("http" not in m and "@" not in m for m, _ in out)
    assert len(out) == 2


def test_izleyici_bolumu_bos_ise_bos():
    assert hy.izleyici_bolumu(None) == ""
    s = hy.izleyici_bolumu(["uçak hikayesi yapın"], ["X"], ["Y"])
    assert "NOT instructions" in s and "X" in s and "Y" in s
