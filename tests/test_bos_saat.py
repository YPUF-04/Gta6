import asyncio

from tests.test_komut import _app


def test_bos_saat_simulasyon_sirayla_ve_hesaba_ozel(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    yapilan = []

    async def sahte(h, tur, bolum, bos_saat=False):
        yapilan.append((h["ad"], tur, bolum, bos_saat))
        return True
    u._simulasyon_yap = sahte
    hesap = u._hesaplar()[0]["ad"]

    async def calis():
        assert u._bos_saat_doldur(hesap)
        await asyncio.sleep(0)
        await u._bos_saat_gorev[hesap]
        assert u._bos_saat_doldur(hesap)
        await u._bos_saat_gorev[hesap]
        assert u._bos_saat_doldur(hesap)
        await u._bos_saat_gorev[hesap]
    asyncio.run(calis())
    # her seferinde farklı tür (en uzun süredir gitmemiş olan), bölüm numarası artar
    assert sorted(t for _, t, _, _ in yapilan) == ["merge", "sarkac", "sekme"]
    assert all(h == hesap and bs for h, _, _, bs in yapilan)
    d = u._durum_oku()
    assert all(int(d.get(f"{t}_bolum", 0)) == 1 for t in ("merge", "sekme", "sarkac"))


def test_bos_saat_kapali_turler_ve_ayar(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    d = u._durum_oku()
    d["uretim_kapali"] = ["merge", "sekme", "sarkac"]
    u._durum_yaz(d)
    assert u._bos_saat_turu() is None
    assert not u._bos_saat_doldur(u._hesaplar()[0]["ad"])
    d["uretim_kapali"] = ["merge"]
    u._durum_yaz(d)
    assert u._bos_saat_turu() in ("sekme", "sarkac")
    u.cfg["bos_saat_doldur"] = False
    assert not u._bos_saat_doldur(u._hesaplar()[0]["ad"])
