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


def test_yorumdaki_dort_isim_yazildigi_sirayla():
    from klipci import arena as ar
    y = "Sonraki videoda 4 tane kişi savaşsın 1. fire 2. Mirror 3. Black hole 4. dice"
    assert ar.yorum_isimleri(y, "top") == ["fire", "mirror", "blackhole", "dice"]
    assert ar.yorum_isimleri("ateş ayna kara delik ve zar", "top") == ["fire", "mirror", "blackhole", "dice"]
    # 3+ isimli yorum ikili istek sayılmaz (yanlışlıkla ilk ikisinin 1'e 1'i yapılmasın)
    assert ar.istek_bul([y], "top") == []
    cok = ar.cok_istek_sirala([{"kim": "huseyin", "metin": y, "t": "2026-12-18T10:00:00Z"}], "top")
    assert cok and cok[0][0] == ("fire", "mirror", "blackhole", "dice")


def test_dort_kisi_ayni_anda_son_kalan_kazanir():
    from klipci import arena as ar
    kd = ar.kadro()
    ks = [kd[x] for x in ("fire", "mirror", "blackhole", "dice")]
    _k, olay, z, bitis, canlar = ar.dovus(ks[0], ks[1], 3, False, en_uzun=60, ekler=ks[2:])
    elenen = [i for _t, tur, _d, i in olay if tur == "elendi"]
    assert len(elenen) == 3 and z not in elenen and sorted(elenen + [z]) == [0, 1, 2, 3]
    assert 10 < bitis < 70


def test_karakter_karnesi_ve_seri(tmp_path, monkeypatch):
    from test_komut import _app
    u = _app(tmp_path, monkeypatch)
    for _ in range(3):
        u._arena_rekor_isle("ARENA4", "katana", ["axe"])
    rk = u._durum_oku()["arena_rekor"]["ARENA4"]
    assert rk["katana"] == {"g": 3, "m": 0, "seri": 3} and rk["axe"]["m"] == 3
    u._arena_rekor_isle("ARENA4", "fire", ["katana", "mirror", "dice"])     # 4'lü kapışma: seri biter
    rk = u._durum_oku()["arena_rekor"]["ARENA4"]
    assert rk["katana"]["seri"] == 0 and rk["katana"]["m"] == 1 and rk["fire"]["seri"] == 1
    from klipci import arena_ciz as ac
    ac.REKOR = {"katana": {"g": 3, "m": 0, "seri": 3}, "axe": {"g": 2, "m": 3, "seri": 0}}
    try:
        assert "3" in ac._rekor_yazi("katana") and ac._rekor_yazi("axe") and ac._rekor_yazi("yok") == ""
    finally:
        ac.REKOR = {}


def test_yorumdaki_yazim_hatali_adlar_da_bulunur():
    from klipci import arena as ar
    assert ar.yorum_isimleri("1. fire 2. miror 3. blakhole 4. dice", "top") == ["fire", "mirror", "blackhole", "dice"]
    assert ar.yorum_isimleri("karadelik vs katna", "top") == ["blackhole", "katana"]
    assert ar.yorum_isimleri("super video please make the next fight", "top") == []
    assert ar.yorum_isimleri("bu karakter çok iyi water", "gunluk") == []


def test_cani_varken_birden_olmez():
    """Aynı anda gelen çok vuruş 0.4 sn'de canın %22'sinden fazlasını götürmez (canı varken öldü görünmesin)."""
    from klipci import arena as ar
    kd = ar.kadro()
    ids = sorted(kd)[:8]
    ks = [kd[x] for x in ids[:4]]
    kar, ol, z, b, c = ar.dovus(ks[0], ks[1], 77, True, en_uzun=60, kuyruk=0.5, ekler=ks[2:])
    for t, tur, _d, i in ol:
        if tur == "elendi":
            k = kar[max(0, int(t * ar.FPS) - 15)]["f"][i]
            assert k["can"] / k["maxcan"] <= 0.45
