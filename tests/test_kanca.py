"""Hikaye videosu: kanca (en çarpıcı an başa), ağızların sese göre açılması, anlatıcı sahnesinde oyuncu seçimi."""
import numpy as np

from klipci import hikaye, hikaye_kafa as k


def _sahneler():
    return [{"metin": "Bir.", "kisiler": [{"id": "A"}]},
            {"metin": "İki.", "kisiler": [{"id": "A"}]},
            {"metin": "Adam... yaşlı adamdı. Herkes şaşırdı ve kimse bir şey diyemedi o an orada.", "damga": {"metin": "X"},
             "duygu": "sinsi", "sayac": {"metin": "5"}, "kisiler": [{"id": "A"}], "metin_en": "The man... was him. All froze."},
            {"metin": "Son.", "duygu": "sok", "damga": {"metin": "Y"}, "kisiler": [{"id": "A"}]}]


def test_kanca_en_carpici_sahne_basa_ve_kisaltilmis():
    s = _sahneler()
    assert k.kanca_sec(s) == 2              # son sahne (soruya bağlanan) seçilmez
    out = k.kancali(s)
    assert len(out) == len(s) + 1 and out[0]["kanca_mi"] and out[1:] == s
    assert "sayac" not in out[0] and out[0]["kamera"] == "yakin"
    assert out[0]["metin"] == "Adam... yaşlı adamdı."
    assert out[0]["metin_en"].startswith("The man")


def test_yazar_isaretledigi_kanca_onceliklidir_ve_kisa_bolumde_kanca_yok():
    s = _sahneler()
    s[1]["kanca"] = True
    assert k.kanca_sec(s) == 1
    assert k.kancali(s[:2]) == s[:2]


def test_agiz_sesin_kendisine_gore():
    sr = hikaye.SR
    x = np.concatenate([np.sin(np.arange(int(0.5 * sr)) * 0.3) * 0.3, np.zeros(int(0.4 * sr)),
                        np.sin(np.arange(int(0.5 * sr)) * 0.3) * 0.3]).astype(np.float32)
    ar = hikaye.konusma_araliklari(x)
    assert len(ar) == 2 and abs(ar[1][0] - 0.9) < 0.05
    kel = hikaye._tahmini_kelimeler("Bir iki. Üç dört", len(x) / sr, x)
    assert all(not (0.55 < kb < 0.85) for kb, _ke, _k in kel)     # duraklamada kelime başlamaz


def test_anlatici_sahnesinde_adi_gecen_oynar():
    h = {"karakterler": {"KEREM": {"ad_tr": "Kerem"}, "HASAN": {"ad_tr": "Hasan"}}}
    sh = {"metin": "Hasan iki gündür yemedi. Kerem bakıyordu.", "kisiler": [{"id": "KEREM"}, {"id": "HASAN"}]}
    assert k.oyuncu_sec(h, sh) == "HASAN"
