"""Yarıda kalan 3D çizim kaldığı yerden devam eder (program yeniden başlayınca saatlik iş kaybolmaz)."""
import json
import sys
from pathlib import Path

from klipci import hikaye3d

JPG = b"\xff\xd8" + b"x" * 3000 + b"\xff\xd9"

SAHTE_BLENDER = r'''
import json, os, sys
pj, klasor = sys.argv[-2], sys.argv[-1]
plan = json.load(open(pj, encoding="utf-8"))
with open(os.path.join(klasor, "gorulen.json"), "w") as fh:
    json.dump({"devam": plan.get("devam"), "var": sorted(os.listdir(klasor))}, fh)
for f in plan["kareler"]:
    yol = os.path.join(klasor, "%05d.jpg" % f)
    if not (plan.get("devam") and os.path.exists(yol)):
        open(yol, "wb").write(b"\xff\xd8" + b"y" * 3000 + b"\xff\xd9")
'''


def test_yarim_cizim_devam_eder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    betik = tmp_path / "sahte.py"
    betik.write_text(SAHTE_BLENDER, encoding="utf-8")
    monkeypatch.setattr(hikaye3d, "BETIK", betik)
    monkeypatch.setitem(hikaye3d.AYAR, "esyalar", False)
    plan = {"w": 8, "h": 16, "fps": 30, "kareler": [0, 1, 2], "sahneler": []}
    k = hikaye3d.onbellek_klasoru(plan)
    assert k == hikaye3d.onbellek_klasoru(dict(plan))          # aynı plan aynı klasör
    assert k != hikaye3d.onbellek_klasoru({**plan, "w": 10})    # farklı plan farklı klasör
    k.mkdir(parents=True)
    (k / "00000.jpg").write_bytes(JPG)                 # sağlam kare: kalır
    (k / "00001.jpg").write_bytes(b"\xff\xd8yarim")     # yarıda kesilmiş: silinip yeniden çizilir
    assert hikaye3d.ciz(plan, k, [sys.executable])
    gor = json.loads((k / "gorulen.json").read_text())
    assert gor["devam"] is True
    assert "00001.jpg" not in gor["var"]
    assert (k / "00000.jpg").read_bytes() == JPG
    assert all(hikaye3d.saglam_jpg(k / f"{f:05d}.jpg") for f in (0, 1, 2))


def test_eski_onbellek_temizlenir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for i in range(5):
        (hikaye3d.ONBELLEK / f"d{i}").mkdir(parents=True)
    tut = hikaye3d.ONBELLEK / "d0"
    hikaye3d.onbellek_temizle(tut, en_cok=2)
    kalan = {p.name for p in hikaye3d.ONBELLEK.iterdir()}
    assert "d0" in kalan and len(kalan) == 3


def test_sessiz_takilan_blender_durdurulur(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    betik = tmp_path / "takilan.py"
    betik.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setattr(hikaye3d, "BETIK", betik)
    monkeypatch.setitem(hikaye3d.AYAR, "esyalar", False)
    monkeypatch.setitem(hikaye3d.AYAR, "sessiz_sinir", 1)
    import time
    bas = time.time()
    assert hikaye3d.ciz({"w": 8, "h": 16, "fps": 30, "kareler": [0]}, tmp_path / "k", [sys.executable]) is False
    assert time.time() - bas < 30


def test_ilerleme_metni():
    import time
    hikaye3d.ILERLEME.clear()
    assert hikaye3d.ilerleme_metni() == ""
    hikaye3d.ILERLEME.update(yapilan=300, toplam=900, bas=time.time() - 3600, ilk=0)
    m = hikaye3d.ilerleme_metni()
    assert "300/900" in m and "%33" in m and "2 sa 0 dk" in m
    hikaye3d.ILERLEME.clear()
