from klipci import hikaye_kafa as hk


def test_duz_yazi_tarifli_eski_hikaye_ses_alir():
    h = {"karakterler": {"EMIR": "a 16 year old Turkish boy", "ANNE": "a tired kind Turkish woman in her 40s",
                         "DEDE": "an old man with a cane", "KIZ": "a 7 year old girl"}}
    s = {k: hk.karakter_sesi(h, k)["gemini"] for k in h["karakterler"]}
    assert s["ANNE"] in hk.KADIN_SES
    assert s["EMIR"] in hk.ERKEK_SES
    assert s["DEDE"] == hk.YASLI_SES["erkek"]
    assert s["KIZ"] == hk.COCUK_SES["kadin"]
