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

    def sahte_birebir(mp4, a, b, tohum, bolum, dil, kisa=False, *_ek):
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
    import json
    bil = [json.loads(p_.read_text(encoding="utf-8")) for p_ in tmp_path.rglob("*ARENA1/bilgi.json")]
    assert sum(1 for b_ in bil if (b_.get("deney") or {}).get("arena_sure") in ("uzun", "kisa")) == 3
    ak = u._durum_oku()["arena_kar"]
    assert len(ak) == 4 and sorted(len(v) for v in ak.values()) == [2, 2, 2, 4]


def test_izlenme_getiren_karakter_one_cikar(tmp_path, monkeypatch):
    import time
    u = _app(tmp_path, monkeypatch)
    simdi = time.time()
    ak, kayit = {}, {}
    for i in range(12):
        hid = f"v{i}"
        ak[hid] = ["sword", "bow"] if i < 4 else ["axe", "mine"]
        kayit[hid] = {"hesap": "ARENA1", "sayilar": {"ig": {"izlenme": 9000 if i < 4 else 1000}}, "t": simdi - 2 * 86400}
    d = u._durum_oku()
    d["arena_kar"] = ak
    u._durum_yaz(d)
    monkeypatch.setattr(u.performans, "_oku", lambda: kayit)
    monkeypatch.setattr(u.performans, "_toplam", lambda r, a: sum(s.get(a, 0) for s in r["sayilar"].values()))
    p = u._arena_kar_puan("ARENA1")
    assert p["sword"] > 1.5 > 1 > p["axe"]
    assert u._arena_kar_puan("ARENA2") == {}
    secilen = [u._arena_tutan("ARENA1", ["sword", "bow", "axe", "mine"], random.Random(i), 1.0) for i in range(20)]
    assert set(secilen) <= {"sword", "bow"}
    h = {"ad": "ARENA1", "arena": "top", "dil": "en"}
    a, b, ist = u._arena_eslesme(h, [], set(u.ARENA_VITRIN.get("top", [])) | {tuple(sorted(x)) for x in u.ARENA_VITRIN.get("top", [])}, random.Random(2))
    assert not ist


def test_rovans_yorumu_ayni_eslesmeyi_bir_kez_yapar(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    cagri = []

    def sahte_birebir(mp4, a, b, tohum, bolum, dil, kisa=False, *_ek):
        cagri.append(tuple(sorted((a, b))))
        mp4.write_bytes(b"x")
        return {"yol": mp4, "kazanan": a, "sure": 40.0, "adlar": (a.upper(), b.upper())}
    monkeypatch.setattr(ac, "birebir_video", sahte_birebir)
    monkeypatch.setattr(u, "_arena_resimleri_hazirla_bir_kez", lambda: None)
    monkeypatch.setattr(u, "_arena_turnuva_istegi", lambda ad: None)
    monkeypatch.setattr(u, "_tum_yorumlar", lambda hid, hesap: (
        [{"kim": "ali", "metin": "Rövanş olsun!!", "t": "2026-12-19T10:00:00Z", "plat": "youtube"}] if hid == "eski1" else []))

    async def gonder(k):
        return None
    u._gonder = gonder
    d = u._durum_oku()
    d["arena_bolum"] = {"ARENA1": 4}          # 5. video: meydan sırası değil
    d["arena_son"] = {"ARENA1": ["eski1"]}
    d["arena_kar"] = {"eski1": ["katana", "axe"]}
    d["arena_yapilan"] = {"ARENA1": [["axe", "katana"]]}
    u._durum_yaz(d)
    asyncio.run(u.arena_uret("ARENA1", 1))
    assert cagri == [("axe", "katana")]
    ac_ = next(tmp_path.rglob("*arena0_ARENA1/aciklama.txt")).read_text(encoding="utf-8")
    assert "REMATCH" in ac_ and "@ali" in ac_
    assert "eski1" in u._durum_oku()["arena_rovans_yapildi"]


def test_ozgun_savascilar_eslesmeye_girer(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    h = {"ad": "ARENA9", "arena": "ozel", "dil": "en"}
    vitrin = {tuple(sorted(x)) for x in u.ARENA_VITRIN.get("ozel", [])}
    from klipci import arena as ar
    ozgun = {i for i, k in ar.kadro("ozel").items() if k.get("ozgun")}
    import klipci.arena_ciz as ac
    monkeypatch.setattr(ac, "resim_var", lambda k: not k.get("ozgun"))   # tanınanların resmi var (kullanıcının bilgisayarında)
    gelen = set()
    for i in range(40):
        a, b, _ = u._arena_eslesme(h, [], vitrin, random.Random(i))
        gelen |= {a, b}
    assert gelen & ozgun


def test_meydan_okumada_ozgun_savasci_cikabilir(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    import klipci.arena_ciz as ac
    monkeypatch.setattr(ac, "resim_var", lambda k: not k.get("ozgun"))
    from klipci import arena as ar
    ozgun = {i for i, k in ar.kadro("ozel").items() if k.get("ozgun")}
    h = {"ad": "ARENA9", "arena": "ozel", "dil": "en"}
    kahlar = {u._arena_meydan(h, [], set(), random.Random(i))[0] for i in range(40)}
    assert kahlar & ozgun


def test_yeni_savascilar_eslesmeye_sik_girer(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    from klipci import arena as ar
    h = {"ad": "ARENA9", "arena": "gunluk", "dil": "en"}
    vitrin = {tuple(sorted(x)) for x in u.ARENA_VITRIN.get("gunluk", [])}
    yeni = {i for i, k in ar.kadro("gunluk").items() if k.get("yeni")}
    assert yeni
    n = 0
    for i in range(60):
        a, b, _ = u._arena_eslesme(h, [], vitrin, random.Random(i))
        n += bool({a, b} & yeni)
    assert n >= 15
