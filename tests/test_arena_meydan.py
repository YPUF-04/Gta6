import asyncio
import random

from klipci import arena_ciz as ac
from tests.test_komut import _app


def test_takim_video_imzasi_tutarli(monkeypatch):
    # eskiden takim_video aynı adlı iki fonksiyondan yanlışına gidip her seferinde hata veriyordu
    alinan = {}
    monkeypatch.setattr(ac, "_takim_video", lambda *a, **k: alinan.update(n=len(a), k=k) or {"sure": 1})
    ac._takim_video_kat("x.mp4", ["a"], ["b"], "A", "B", 1, 1)
    assert alinan["n"] == 8


def test_meydan_secimi(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    h = {"ad": "ARENA1", "arena": "top", "dil": "en"}
    kah, rakip = u._arena_meydan(h, [("sword", "bow", 1, {})], set(), random.Random(1))
    assert kah == "sword" and len(rakip) == 3 and kah not in rakip and len(set(rakip)) == 3
    kah2, _ = u._arena_meydan(h, [("sword", "bow", 1, {})], {("meydan:sword", "")}, random.Random(1))
    assert kah2 == "bow"


def test_arena_uret_her_4_videoda_meydan(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    cagri = []

    def sahte_meydan(mp4, kah, rakip, tohum, bolum, dil):
        cagri.append(("meydan", kah, tuple(rakip)))
        mp4.write_bytes(b"x")
        return {"yol": mp4, "kazanan": kah, "sure": 50.0, "adlar": ("KATANA", "3 RIVALS")}

    def sahte_birebir(mp4, a, b, tohum, bolum, dil):
        cagri.append(("birebir", a, b))
        mp4.write_bytes(b"x")
        return {"yol": mp4, "kazanan": a, "sure": 40.0, "adlar": (a.upper(), b.upper())}
    monkeypatch.setattr(ac, "meydan_video", sahte_meydan)
    monkeypatch.setattr(ac, "birebir_video", sahte_birebir)
    monkeypatch.setattr(u, "_arena_resimleri_hazirla_bir_kez", lambda: None)

    async def gonder(k):
        return None
    u._gonder = gonder
    d = u._durum_oku()
    d["arena_bolum"] = {"ARENA1": 0}
    u._durum_yaz(d)
    asyncio.run(u.arena_uret("ARENA1", 4))
    turler = [c[0] for c in cagri]
    assert turler == ["birebir", "meydan", "birebir", "birebir"]
    ac_ = next((tmp_path).rglob("*arena1_ARENA1/aciklama.txt")).read_text(encoding="utf-8")
    assert "3 fighters in a row" in ac_
