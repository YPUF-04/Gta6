import numpy as np

from klipci import arena_ses, hikaye


def test_toplar_her_video_farkli_sarki():
    kimlik = {tuple(sorted((k, str(v)) for k, v in arena_ses.sarki_sec(t).items() if k != "motif")) for t in range(40)}
    assert len(kimlik) > 30
    a, b = arena_ses.muzik(12, None, 10, 3), arena_ses.muzik(12, None, 10, 3)
    assert np.allclose(a, b)
    assert not np.allclose(a, arena_ses.muzik(12, None, 10, 4))
    assert 0.15 < float(np.sqrt(np.mean(a ** 2))) < 0.3


def test_hikaye_fonu_farkli_ve_ayni_seviyede():
    secimler = {str(hikaye.muzik_sec(t)) for t in range(30)}
    assert len(secimler) > 20
    x = hikaye._muzik(20, 1)
    assert abs(float(np.sqrt(np.mean(x ** 2))) - 0.056) < 0.005
