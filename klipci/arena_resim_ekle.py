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


def ekle(kid: str, kaynak: str, belden: bool = True, tek_parca: bool = False, poz: str = "") -> Path:
    from .arena import kadro
    kd = kadro()
    if kid not in kd:
        adlar = {k["ad"].lower(): i for i, k in kd.items()}
        kid = adlar.get(kid.lower(), kid)
    if kid not in kd:
        raise SystemExit(f"'{kid}' diye bir karakter yok. Liste için: python -m klipci.arena_resim_ekle --liste")
    KLASOR.mkdir(exist_ok=True)
    hedef = KLASOR / f"{kid}{'_' + poz if poz else ''}.png"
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


# Resmi (oyun / film tanıtım) görselleri: kaynak adresi, tam boysa belden kesilsin mi, resmin baktığı yön
_R = "https://static.wikia.nocookie.net/marvel-rivals/images/"
_J = "https://static.wikia.nocookie.net/jforce/images/"
_M = "https://static.wikia.nocookie.net/multiversus/images/"
RESMI = {
    "spiderman": (_R + "7/7a/Spider-Man_Default_Costume_LoC_Icon.png/revision/latest", False, "sag"),
    "venom": (_R + "6/61/Venom_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "ironman": (_R + "c/c2/Iron_Man_Default_Costume_LoC_Icon.png/revision/latest", False, "sag"),
    "captainamerica": (_R + "5/5f/Captain_America_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "loki": (_R + "7/75/Loki_Default_Costume_LoC_Icon.png/revision/latest", False, "sag"),
    "wolverine": (_R + "f/f8/Wolverine_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "deadpool": (_R + "3/33/Deadpool_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "drstrange": (_R + "0/07/Doctor_Strange_Default_Costume_LoC_Icon.png/revision/latest", False, "sag"),
    "blackpanther": (_R + "4/48/Black_Panther_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "groot": (_R + "0/0a/Groot_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "hawkeye": (_R + "c/c7/Hawkeye_Default_Costume_LoC_Icon.png/revision/latest", False, "sag"),
    "blackwidow": (_R + "4/4f/Black_Widow_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "scarletwitch": (_R + "e/ef/Scarlet_Witch_Default_Costume_LoC_Icon.png/revision/latest", False, "sag"),
    "cyclops": (_R + "4/4a/Cyclops_Default_Costume_LoC_Icon.png/revision/latest", False, "sol"),
    "hulk": ("https://static.wikia.nocookie.net/vsdebating/images/a/a0/Hulk_MCU.png/revision/latest", True, "on"),
    "thunderhammer": ("https://static.wikia.nocookie.net/versus-compendium/images/1/1a/Thor_stormbreaker.png/revision/latest", True, "sag"),
    "thanos": ("https://static.wikia.nocookie.net/villains/images/b/bc/Thanos_%28Endgame%29.png/revision/latest", True, "sol"),
    "goku": (_J + "a/aa/Goku3.png/revision/latest", True, "sol"),
    "vegeta": (_J + "7/7a/Vegeta1.png/revision/latest", True, "on"),
    "naruto": (_J + "e/ea/Naruto.png/revision/latest", True, "on"),
    "sasuke": (_J + "f/ff/Sasuke.png/revision/latest", True, "sol"),
    "kakashi": (_J + "4/4b/Kakashi.png/revision/latest", True, "sol"),
    "gaara": (_J + "7/7f/Gaara.png/revision/latest", True, "sol"),
    "luffy": (_J + "3/3d/Luffy.png/revision/latest", True, "on"),
    "ichigo": (_J + "3/3e/Ichigo.png/revision/latest", True, "sol"),
    "deku": (_J + "9/92/Deku.png/revision/latest", True, "on"),
    "killua": (_J + "9/95/Killua.png/revision/latest", True, "sol"),
    "frieza": (_J + "0/0f/Freiza1.png/revision/latest", True, "sag"),
    "doombook": (_J + "a/a6/Light.png/revision/latest", True, "on"),
    "batman": (_M + "e/e3/Batman_Portrait_Full.png/revision/latest", True, "on"),
    "superman": (_M + "a/ac/Superman_Portrait_Full.png/revision/latest", True, "on"),
    "joker": (_M + "7/78/Joker3D.png/revision/latest", True, "sag"),
    "harleyquinn": (_M + "4/48/Harley_Quinn_Portrait_Full.png/revision/latest", True, "sag"),
    "wonderwoman": (_M + "0/00/Wonder_Woman_Portrait_Full.png/revision/latest", True, "on"),
    "gojo": ("https://static.wikia.nocookie.net/jujutsu-kaisen/images/e/ef/Satoru_Gojo_%28Anime_2%29.png/revision/latest", True, "on"),
    "tanjiro": ("https://static.wikia.nocookie.net/kimetsu-no-yaiba/images/0/0d/Infinity_Castle_Tanjiro_Full_Body_%28Anime%29.png/revision/latest", True, "sag"),
    "levi": ("https://static.wikia.nocookie.net/p__/images/c/c3/LeviAckerman854FullBodyAnime.png/revision/latest?path-prefix=protagonist", True, "sag"),
}


def resmi_indir(yeniden: bool = False) -> int:
    """Listedeki resmi görselleri indirir (yoksa), yön bilgisini arena_resim/yonler.json'a yazar."""
    import json
    KLASOR.mkdir(exist_ok=True)
    yon_yol = KLASOR / "yonler.json"
    try:
        yonler = json.loads(yon_yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        yonler = {}
    n = 0
    for kid, (url, belden, yon) in RESMI.items():
        yonler[kid] = yon
        if (KLASOR / f"{kid}.png").exists() and not yeniden and kid in yonler and yonler.get(f"_kaynak_{kid}") == url:
            continue
        try:
            ekle(kid, url, belden=belden)
            yonler[f"_kaynak_{kid}"] = url
            n += 1
        except BaseException as e:  # noqa: BLE001
            print(f"  {kid}: indirilemedi ({e!r})")
    yon_yol.write_text(json.dumps(yonler, ensure_ascii=False, indent=1), encoding="utf-8")
    return n


def main(argv: list[str]) -> None:
    if argv and argv[0] == "--resmi":
        print(f"{resmi_indir('--yeniden' in argv)} resmi görsel indirildi.")
        return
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
