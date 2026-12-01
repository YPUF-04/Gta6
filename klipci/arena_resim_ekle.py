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


def ekle(kid: str, kaynak: str) -> Path:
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
        if im.ndim == 3 and im.shape[2] == 4 and (im[:, :, 3] < 250).mean() > 0.05:   # zaten şeffaf: sadece kırp
            import numpy as np
            ys, xs = np.where(im[:, :, 3] > 20)
            cv2.imwrite(str(hedef), im[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
        else:
            jpg = Path(td) / "k.png"
            cv2.imwrite(str(jpg), im[:, :, :3] if im.ndim == 3 else im)
            _kes_ve_kaydet(jpg, hedef, logo_kes=False)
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
