from klipci import uygulama as u
from klipci.arena import kadro


class _F:
    ARENA_HAZIR_ISTEK = u.Uygulama.ARENA_HAZIR_ISTEK

    def __init__(self):
        self.st = {}

    def _durum_oku(self):
        import copy
        return copy.deepcopy(self.st)

    def _durum_yaz(self, d):
        self.st = d


def test_hazir_istek_bir_kez_yapilir():
    f = _F()
    it = u.Uygulama._arena_turnuva_istegi(f, "ARENA4")
    assert it and it["kisiler"] == ["fire", "mirror", "blackhole", "dice"]
    assert all(k in kadro("top") for k in it["kisiler"])
    assert u.Uygulama._arena_turnuva_istegi(f, "ARENA1") is None
    u.Uygulama._arena_turnuva_bitti(f, "ARENA4", it)
    assert u.Uygulama._arena_turnuva_istegi(f, "ARENA4") is None


def test_elle_kuyruk_once_gelir():
    f = _F()
    elle = {"id": "elle_1", "hesap": "ARENA1", "kisiler": ["fire", "dice", "mirror", "blackhole"]}
    f.st = {"arena_turnuva_kuyruk": {"ARENA1": [elle]}}
    assert u.Uygulama._arena_turnuva_istegi(f, "ARENA1") == elle
    u.Uygulama._arena_turnuva_bitti(f, "ARENA1", elle)
    assert u.Uygulama._arena_turnuva_istegi(f, "ARENA1") is None
