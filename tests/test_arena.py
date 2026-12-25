

def test_denge_herkes_herkesle(tmp_path, monkeypatch):
    import json
    from klipci import arena as ar
    yol = tmp_path / "d.json"
    monkeypatch.setattr(ar, "DENGE_YOL", yol)
    goren = []

    def sahte(is_):
        goren.append((is_[1], is_[2]))
        return 0 if is_[1] == "sword" else 1          # sword hep kazanır
    monkeypatch.setattr(ar, "_denge_mac", sahte)
    d = ar.denge_ayarla("top", tur=1, mac=0, paralel=False)
    n = len(ar.kadro("top"))
    assert len(goren) == n * (n - 1) // 2
    assert d["sword"] < 1.0 and json.loads(yol.read_text())["sword"] == round(d["sword"], 3)


def test_yakin_tohum_sureye_kalani_secmez(monkeypatch):
    from klipci import arena as ar
    cagri = []

    def sahte(a, b, t, kayit, ca, cb, en_uzun):
        cagri.append(t)
        n = len(cagri)
        if n < 30:                                      # ilk 29 tohum hep süreye kalır
            return None, [], 0, en_uzun + 6.0, [5.0, 40.0]
        return None, [], 0, 50.0, [60.0, 0.0]          # sonra nakavtla biten maç
    monkeypatch.setattr(ar, "dovus", sahte)
    t = ar.yakin_tohum({}, {}, 1, deneme=24)
    assert t == 1 + 29 * 7919 and len(cagri) <= 72


def test_kalabalik_tohum_sureye_kalani_secmez(monkeypatch):
    from klipci import arena as ar, arena_ciz as ac
    cagri = []

    def sahte(a, b, t, kayit, en_uzun=60.0, ekler=()):
        cagri.append(t)
        if len(cagri) < 20:
            return None, [], 0, en_uzun + 6.0, [5.0, 40.0, 0.0]
        return None, [(14.0, "elendi", 0, 2), (30.0, "elendi", 0, 1)], 0, 45.0, [3.0, 0.0, 0.0]
    monkeypatch.setattr(ar, "dovus", sahte)
    ks = [{"can": 100}, {"can": 100}, {"can": 100}]
    assert ac.kalabalik_tohum(ks, 1) == 1 + 19 * 7919
