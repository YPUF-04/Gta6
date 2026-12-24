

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
