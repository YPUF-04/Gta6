import time

from klipci import hikaye_yazar as hy
from tests.test_komut import _app


def test_izlenme_bolumu_dusus_ve_artis():
    assert hy.izlenme_bolumu(None) == ""
    d = hy.izlenme_bolumu([12000, 5000])
    assert "PART 1: 12,000" in d and "DROPPING" in d
    a = hy.izlenme_bolumu([3000, 9000])
    assert "GROWING" in a
    assert "DROPPING" not in hy.izlenme_bolumu([5000])


def test_izleyici_bolumu_tur_listesi():
    m = hy.izleyici_bolumu(None, None, None, ["gizem: 9,000 views per part (2 series)"])
    assert "TOPIC TYPES" in m and "gizem" in m


def _veri(u, monkeypatch, hesap):
    simdi = time.time()
    # 4 dizi, her biri 2 PART; d3'ün son PART'ı çok yeni (sayılmaz)
    kd, kayit, bilgi = {}, {}, {}
    izl = {"d1": [10000, 8000], "d2": [2000, 1000], "d3": [5000, 99], "d4": [8000, 8000]}
    tur = {"d1": "gizem", "d2": "aile", "d3": "gizem", "d4": "intikam"}
    for hid, v in izl.items():
        bilgi[hid] = {"dizi": {"en": hid.upper()}, "plan": "p", "konu_turu": tur[hid]}
        for i, x in enumerate(v):
            k = f"{hid}_{i}"
            kd[k] = hid
            yas = 3600 if (hid == "d3" and i == 1) else 3 * 86400 - i * 3600
            kayit[k] = {"hesap": hesap, "sayilar": {"ig": {"izlenme": x}}, "t": simdi - yas}
    d = u._durum_oku()
    d["hikaye_klip_dizi"] = kd
    u._durum_yaz(d)
    monkeypatch.setattr(u.performans, "_oku", lambda: kayit)
    monkeypatch.setattr(u.performans, "_toplam", lambda r, a: sum(s.get(a, 0) for s in r["sayilar"].values()))
    from klipci import hikaye
    monkeypatch.setattr(hikaye, "hikaye_oku", lambda hid: bilgi[hid])


def test_dizi_ve_tur_basarisi(tmp_path, monkeypatch):
    u = _app(tmp_path, monkeypatch)
    hesap = "HIKAYE_TR"
    _veri(u, monkeypatch, hesap)
    iyi, kotu = u._hikaye_dizi_basarisi(hesap)
    assert iyi[0].startswith("D1") and "topic type: gizem" in iyi[0] and "9,000 views per part" in iyi[0]
    assert kotu[0].startswith("D2")
    tur = u._hikaye_tur_basarisi(hesap)
    assert tur[0].startswith("intikam") and tur[-1].startswith("aile")
    # yeni PART sayılmaz, sıra paylaşım sırası
    assert u._hikaye_part_izlenme(hesap, "d3") == [5000]
    assert u._hikaye_part_izlenme(hesap, "d1") == [10000, 8000]
    assert u._hikaye_part_izlenme("BASKA", "d1") == []
