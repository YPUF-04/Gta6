import csv
import io
import json

import pytest

chess = pytest.importorskip("chess")
from klipci import satranc as s  # noqa: E402
from klipci import plan as planmod  # noqa: E402
from klipci import yorum_cevap as yc  # noqa: E402

ALAN = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity", "NbPlays", "Themes", "GameUrl", "OpeningTags"]
# arşiv biçimi: FEN rakibin hamlesinden önceki konum, ilk hamle rakibin
IYI = {"PuzzleId": "abc12", "FEN": "3r2k1/4Rppp/8/6q1/8/5B2/4QPPP/6K1 b - - 0 1", "Moves": "g5g4 e7e8 d8e8 e2e8",
       "Rating": "1500", "RatingDeviation": "75", "Popularity": "95", "NbPlays": "1000",
       "Themes": "backRankMate mateIn2 short", "GameUrl": "", "OpeningTags": ""}


def _csv(satirlar):
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=ALAN)
    w.writeheader()
    for r in satirlar:
        w.writerow(r)
    return f.getvalue()


def test_satir_isle_iyi():
    bm = s.satir_isle(IYI)
    assert bm and bm["n"] == 2 and bm["tema"] == "backRankMate" and bm["cozum"] == ["e7e8", "d8e8", "e2e8"]
    assert chess.Board(bm["fen"]).turn == chess.WHITE
    assert s.dogrula(bm["fen"], bm["cozum"])


@pytest.mark.parametrize("deg", [{"Rating": "2500"}, {"Popularity": "40"}, {"Themes": "fork short"},
                                 {"Moves": "g5g4 e7e8 d8e8 e2e7"}, {"FEN": "3r2k1/4Rppp/8/6q1/8/5B2/4QPPP/6K1 w - - 0 1"}])
def test_satir_isle_red(deg):
    assert s.satir_isle({**IYI, **deg}) is None


def test_arsivden_oku_ve_sec(tmp_path):
    liste = s.arsivden_oku(io.StringIO(_csv([IYI, {**IYI, "PuzzleId": "x", "Rating": "3000"}])), adet=10)
    assert [b["id"] for b in liste] == ["abc12"]
    dosya = tmp_path / "b.json"
    dosya.write_text(json.dumps(liste), encoding="utf-8")
    assert s.bulmaca_sec(dosya, set())["id"] == "abc12"
    assert s.bulmaca_sec(dosya, {"abc12"})["id"].startswith("yedek")      # bitti: yedeklere geçer


def test_arsiv_indirme_zstd(tmp_path, monkeypatch):
    zstandard = pytest.importorskip("zstandard")
    ham = zstandard.ZstdCompressor().compress(_csv([IYI]).encode("utf-8"))
    import httpx

    class Yanit:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_bytes(self, n):
            for i in range(0, len(ham), 7):
                yield ham[i:i + 7]
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: Yanit())
    dosya = tmp_path / "satranc_bulmaca.json"
    assert s.bulmacalari_hazirla(dosya) == 1
    assert json.loads(dosya.read_text(encoding="utf-8"))[0]["id"] == "abc12"
    assert s.bulmacalari_hazirla(dosya) == 1          # ikinci kez indirmez


def test_yedekler_dogru():
    for b in s.YEDEK:
        assert s.dogrula(b["fen"], b["cozum"]) and len(b["cozum"]) == 2 * b["n"] - 1


def test_cozum_san_tr():
    b = s.YEDEK[0]
    assert s.cozum_san(b["fen"], b["cozum"], "tr") == "1. Ah6+ Şh8 2. Vg8+ Kxg8 3. Af7#"
    assert s.cozum_san(b["fen"], b["cozum"], "en") == "1. Nh6+ Kh8 2. Qg8+ Rxg8 3. Nf7#"


def test_tema_ve_hesap():
    assert s.tema_yazi("smotheredMate", "tr")[0] == "BOĞULMUŞ MAT"
    assert s.tema_yazi("yokboyle", "en")[0] == "CHECKMATE!"
    assert planmod.hid_hesap("20261231_101010_satranc0_SATRANC_TR") == "SATRANC_TR"


def test_yorum_grubu():
    assert yc._grup("satranc") == "satranc"
    soru = yc.ilk_yorum("satranc", "tr", konu="satranç bulmacası: çözüm 1. Ah6+")
    assert soru in yc.ILK_YORUM["satranc"]["tr"]
    assert "chess" in yc._istem([{"id": "1", "metin": "nh6"}], "satranc", "en", "mate in 2")


def test_uygulama_satranc_uret(tmp_path, monkeypatch):
    import asyncio
    from tests.test_komut import _app
    u = _app(tmp_path, monkeypatch)
    assert u.ARENA_HESAP["SATRANC_TR"] == "satranc"
    h = next(x for x in u._hesaplar(hepsi=True) if x["ad"] == "SATRANC_TR")
    assert h["dil"] == "tr" and u._yorum_turu(h) == "satranc"
    # arşiv hazır gibi: tek bulmacalık liste
    (u.kok / "satranc_bulmaca.json").write_text(json.dumps([s.satir_isle(IYI)]), encoding="utf-8")

    def sahte_video(cikis, bm, dil):
        cikis.write_bytes(b"x")
        return {"sure": 27.0, "tema": "BACK RANK MATE", "cozum": s.cozum_san(bm["fen"], bm["cozum"], dil)}
    monkeypatch.setattr(s, "video", sahte_video)
    gonderilen = []

    async def gonder(k):
        gonderilen.append(k)
        return True
    u._gonder = gonder
    assert asyncio.run(u.arena_uret("SATRANC_TR", 1)) == 1
    k = gonderilen[0]
    assert planmod.hid_hesap(k.name) == "SATRANC_TR"
    ac = json.loads((k / "aciklama.json").read_text(encoding="utf-8"))
    assert ac["instagram"].startswith("2 hamlede mat") and "Re8" not in ac["instagram"]     # çözüm açıklamada yok
    assert "Ke8+" in json.loads((k / "bilgi.json").read_text(encoding="utf-8"))["neden"]   # yorum cevabı bilsin
    assert u._durum_oku()["satranc_yapilan"]["SATRANC_TR"] == ["abc12"]
