import asyncio
from types import SimpleNamespace

from test_komut import _app


class _Kayit:
    def __init__(self, kayip=False):
        self._baslama = 0.0
        self.son_kayip = (10_000.0, 0.5) if kayip else (0.0, 1.0)

    def durum(self):
        return {"son_parca_sn": 5, "parca": 10}


def test_kalite_once_geri_acilir_sonra_yayin_artar(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    u.cfg["ayni_anda_en_fazla_kanal"] = 8
    u.izleyiciler = {str(i): SimpleNamespace(kayit=_Kayit(kayip=True)) for i in range(3)}
    u.etkin_sinir = 3
    asyncio.run(u._saglik_tur(10_100.0))
    assert u._dusuk_kalite is True and u._durum_oku()["ogrenilen_sinir"]["dusuk"] is True
    # kayıplar bitti, yarım saat geçti: önce kalite döner, yayın sayısı aynı kalır
    u.izleyiciler = {str(i): SimpleNamespace(kayit=_Kayit()) for i in range(3)}
    asyncio.run(u._saglik_tur(10_100.0 + 1900))
    assert u._dusuk_kalite is False and u.etkin_sinir == 3
    assert u._durum_oku()["ogrenilen_sinir"]["dusuk"] is False
    asyncio.run(u._saglik_tur(10_100.0 + 2000))          # 30 dk daha dolmadı: artmaz
    assert u.etkin_sinir == 3
    asyncio.run(u._saglik_tur(10_100.0 + 1900 + 1900))   # sonra yavaşça artar
    assert u.etkin_sinir == 5


def test_kalite_tekrar_bozulursa_daha_uzun_bekler(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    u.etkin_sinir = 3
    t = 10_100.0
    u.izleyiciler = {str(i): SimpleNamespace(kayit=_Kayit(kayip=True)) for i in range(3)}
    asyncio.run(u._saglik_tur(t))
    iyi = {str(i): SimpleNamespace(kayit=_Kayit()) for i in range(3)}
    u.izleyiciler = iyi
    asyncio.run(u._saglik_tur(t + 1900))
    assert u._dusuk_kalite is False
    # 10 dk sonra yine kayıp: düşük kaliteye iner, bu sefer 1 saat bekler
    for iz in u.izleyiciler.values():
        iz.kayit.son_kayip = (t + 2400, 0.5)
    asyncio.run(u._saglik_tur(t + 2500))
    assert u._dusuk_kalite is True and u._kalite_geri_n == 1
    u.izleyiciler = {str(i): SimpleNamespace(kayit=_Kayit()) for i in range(3)}
    asyncio.run(u._saglik_tur(t + 2500 + 1900))
    assert u._dusuk_kalite is True
    asyncio.run(u._saglik_tur(t + 2500 + 3700))
    assert u._dusuk_kalite is False
