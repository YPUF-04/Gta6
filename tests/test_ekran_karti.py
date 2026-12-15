from klipci import hikaye3d


def test_tumlesik_mi():
    assert not hikaye3d.tumlesik_mi("NVIDIA GeForce RTX 4060 Laptop GPU/PCIe/SSE2 | NVIDIA Corporation")
    assert hikaye3d.tumlesik_mi("Intel(R) UHD Graphics | Intel")
    assert hikaye3d.tumlesik_mi("Intel(R) Iris(R) Xe Graphics | Intel")
    assert hikaye3d.tumlesik_mi("AMD Radeon(TM) Graphics | ATI Technologies Inc.")
    assert not hikaye3d.tumlesik_mi("AMD Radeon RX 6600 | ATI Technologies Inc.")
    assert hikaye3d.tumlesik_mi("llvmpipe (LLVM 20.1.2, 256 bits) | Mesa")
    assert not hikaye3d.tumlesik_mi("bilinmiyor")
    assert not hikaye3d.tumlesik_mi("")


def test_kart_bildir_bir_kez_uyarir(caplog):
    hikaye3d.KART.update(ad="", uyarildi=False)
    with caplog.at_level("INFO"):
        hikaye3d.kart_bildir("Intel(R) UHD Graphics | Intel")
        hikaye3d.kart_bildir("Intel(R) UHD Graphics | Intel")
    uyarilar = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(uyarilar) == 1 and "Yüksek performans" in uyarilar[0].getMessage()
    assert hikaye3d.KART["ad"].startswith("Intel")
    hikaye3d.KART.update(ad="", uyarildi=False)
