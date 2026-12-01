"""Senin seçtiğin bir resmi karaktere ekle: indirir (ya da bilgisayardaki dosyayı alır), arka planı siler, karakteri
keser, arena_resim/<id>.png olarak kaydeder. Dövüşte o karakter artık bu resimle görünür.

Kullanım (programın klasöründe):
    python -m klipci.arena_resim_ekle hulk https://.../hulk.png
    python -m klipci.arena_resim_ekle venom C:\\Users\\ben\\Downloads\\venom.jpg
    python -m klipci.arena_resim_ekle --liste            # karakter adlarını (id) göster

İpucu: arka planı şeffaf PNG ya da düz renkli arka planlı, belden yukarı, sağa dönük resimler en iyi sonucu verir.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import httpx

from .arena_resim_uret import KLASOR, _kes_ve_kaydet


def _temizle_ve_kirp(im, belden: bool, tek_parca: bool = False):
    """Şeffaf resimde: sadece karakteri tut (logo/yazı gibi ayrı parçaları at), istenirse belden yukarı kırp."""
    import cv2
    import numpy as np
    a = (im[:, :, 3] > 40).astype(np.uint8)
    n, et, ist, _ = cv2.connectedComponentsWithStats(a, 8)
    if n > 1:
        en = int(np.argmax(ist[1:, cv2.CC_STAT_AREA])) + 1
        tut = [en] if tek_parca else [j for j in range(1, n) if ist[j, cv2.CC_STAT_AREA] >= 0.12 * ist[en, cv2.CC_STAT_AREA]]
        maske = np.isin(et, tut)
        im = im.copy()
        im[~maske, 3] = 0
    ys, xs = np.where(im[:, :, 3] > 20)
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    if belden and im.shape[0] / max(1, im.shape[1]) > 1.25:     # tam boy -> belden yukarı
        im = im[: int(im.shape[0] * 0.56)]
        ys, xs = np.where(im[:, :, 3] > 20)
        im = im[:, xs.min():xs.max() + 1]
    return im


def ekle(kid: str, kaynak: str, belden: bool = True, tek_parca: bool = False) -> Path:
    from .arena import kadro
    kd = kadro()
    if kid not in kd:
        adlar = {k["ad"].lower(): i for i, k in kd.items()}
        kid = adlar.get(kid.lower(), kid)
    if kid not in kd:
        raise SystemExit(f"'{kid}' diye bir karakter yok. Liste için: python -m klipci.arena_resim_ekle --liste")
    KLASOR.mkdir(exist_ok=True)
    hedef = KLASOR / f"{kid}.png"
    with tempfile.TemporaryDirectory() as td:
        gecici = Path(td) / "kaynak"
        if kaynak.startswith(("http://", "https://")):
            r = httpx.get(kaynak, timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            gecici.write_bytes(r.content)
        else:
            shutil.copy(kaynak, gecici)
        import cv2
        im = cv2.imread(str(gecici), cv2.IMREAD_UNCHANGED)
        if im is None:
            raise SystemExit("Resim okunamadı (png/jpg/webp olmalı).")
        if not (im.ndim == 3 and im.shape[2] == 4 and (im[:, :, 3] < 250).mean() > 0.05):   # şeffaf değil: arka planı sil
            jpg = Path(td) / "k.png"
            cv2.imwrite(str(jpg), im[:, :, :3] if im.ndim == 3 else im)
            _kes_ve_kaydet(jpg, Path(td) / "kesik.png", logo_kes=False)
            im = cv2.imread(str(Path(td) / "kesik.png"), cv2.IMREAD_UNCHANGED)
        cv2.imwrite(str(hedef), _temizle_ve_kirp(im, belden, tek_parca))
    return hedef


def main(argv: list[str]) -> None:
    if not argv or argv[0] == "--liste":
        from .arena import kadro
        for i, k in kadro().items():
            if not k["gor"].get("top"):
                print(f"{i:16s} {k['ad']}")
        return
    if len(argv) < 2:
        raise SystemExit(__doc__)
    p = ekle(argv[0], argv[1])
    print(f"Tamam: {p} kaydedildi.")


if __name__ == "__main__":
    main(sys.argv[1:])
