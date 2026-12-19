import asyncio
import json

from test_komut import _app


def test_threads_art_arda_hata_dinlenir(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    for _ in range(u.TH_DINLEN_ESIK - 1):
        u._threads_sonuc(False, "Threads videoyu işleyemedi: UNKNOWN")
    assert u._threads_dinleniyor() == 0
    u._threads_sonuc(False, "bağlantı koptu")          # başka hata sayılmaz
    assert u._threads_dinleniyor() == 0
    u._threads_sonuc(False, "Threads videoyu işleyemedi: UNKNOWN")
    assert 5 * 3600 < u._threads_dinleniyor() <= 6 * 3600
    s = u._th_paylas({"threads_token": "x"}, "EN", tmp_path / "a.mp4", {})
    assert s["threads"].startswith("SINIR")
    # süre bitince tek hata yine dinlendirir, bu sefer daha uzun
    d = u._durum_oku(); d["th_dinlen"] = 0; u._durum_yaz(d)
    u._threads_sonuc(False, "Threads videoyu işleyemedi: UNKNOWN")
    assert u._threads_dinleniyor() > 11 * 3600
    # bir başarı sayacı sıfırlar
    d = u._durum_oku(); d["th_dinlen"] = 0; u._durum_yaz(d)
    u._threads_sonuc(True)
    u._threads_sonuc(False, "Threads videoyu işleyemedi: UNKNOWN")
    assert u._threads_dinleniyor() == 0


def test_instagram_2207085_tekrar_sinirli(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    kid = "20261122_200000_kai_EN"
    k = u.klasor / "hazir" / "EN" / kid
    k.mkdir(parents=True)
    (k / "a.mp4").write_bytes(b"x")
    (k / "aciklama.json").write_text(json.dumps({"instagram": "x"}))
    u._tekrar_ekle(kid, "EN", "instagram")
    u._tekrar_ekle(kid, "EN", "threads")
    d = u._durum_oku(); d["th_dinlen"] = 9e12; u._durum_yaz(d)
    cagri = []
    monkeypatch.setattr(u, "_ig_paylas", lambda h, hs, mp4, pm: (cagri.append(1), {"instagram": "HATA: 2207085: işlemedi"})[1])
    monkeypatch.setattr(u, "_th_paylas", lambda *a: (_ for _ in ()).throw(AssertionError("Threads denenmemeli")))
    assert asyncio.run(u._tekrar_dene()) == 0
    # Instagram işlemedi: hemen bırakılmaz, 3 saat arayla en fazla 2 kez daha denenir
    for n in (1, 2):
        t_ = u._durum_oku()["tekrar"]
        assert [x["plat"] for x in t_] == ["instagram"] and t_[0]["ig85"] == n and t_[0]["sonra"] > 0
        assert asyncio.run(u._tekrar_dene()) == 0 and len(cagri) == n        # süresi dolmadan denenmez
        d = u._durum_oku(); d["tekrar"][0]["sonra"] = 0; u._durum_yaz(d)
        assert asyncio.run(u._tekrar_dene()) == 0
    assert cagri == [1, 1, 1] and u._durum_oku()["tekrar"] == []
