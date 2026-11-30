"""Arena karakter resimlerini ÜCRETSİZ yapay zekâ ile üret (Pollinations, anahtar gerekmez) -> arena_resim/<id>.png

Kullanım (Windows'ta, programın klasöründe):
    python -m klipci.arena_resim_uret                 # resmi olmayan tüm karakterler
    python -m klipci.arena_resim_uret hulk goku       # sadece bunlar
    python -m klipci.arena_resim_uret --yeniden hulk  # var olanı yeniden üret (beğenmediysen)

Her resim kendimiz için sıfırdan üretilir (kimsenin çizimi alınmaz). Arka plan düz açık gri istenir; program sonra
arka planı silip karakteri keser. Beğenmediğin resmi silip komutu tekrar çalıştır: farklı bir tane üretir.
"""
from __future__ import annotations

import random
import sys
import time
import urllib.parse
from pathlib import Path

import httpx

KLASOR = Path("arena_resim")
STIL = ("full body character standing in a battle pose, facing the viewer, detailed anime illustration, "
        "cel shading, bold clean lines, vivid colors, single character, centered, "
        "plain flat light gray background, no text, no watermark")

# Bazı karakterlerin nasıl görüneceğini netleştiren ek tarifler
TARIF = {
    "hulk": "Hulk, huge muscular green giant with torn purple shorts, angry",
    "thunderhammer": "Thor, god of thunder, blond hair, red cape, silver armor, holding Mjolnir hammer with lightning",
    "ironman": "Iron Man, red and gold high-tech armor, glowing arc reactor, palm repulsor glowing",
    "spiderman": "Spider-Man, red and blue suit with black web pattern, white eyes",
    "venom": "Venom, black symbiote monster, huge white eyes, sharp teeth, long tongue",
    "batman": "Batman, dark gray armored suit, black cape and cowl, bat emblem",
    "superman": "Superman, blue suit, red cape, S emblem on chest, black hair",
    "doombook": "Light Yagami from Death Note, white shirt, holding a black notebook",
    "baldhero": "Saitama One Punch Man, bald, yellow suit, white cape, red gloves",
    "goku": "Goku, orange and blue gi, spiky black hair",
    "naruto": "Naruto Uzumaki, orange jumpsuit, spiky blond hair, headband",
    "odin": "Odin, old one-eyed god king, white beard, winged helmet, spear, two ravens",
    "joker": "The Joker, green hair, purple suit, crazy grin",
    "deadpool": "Deadpool, red suit, black eye patches on mask, two katanas on back",
    "wolverine": "Wolverine, yellow and blue suit, three metal claws from each hand",
    "flash": "The Flash, red suit with lightning bolt emblem, lightning around",
    "loki": "Loki, green and gold armor, golden horned helmet, scepter",
    "aquaman": "Aquaman, long blond hair, beard, orange and green scale armor, trident",
    "cyclops": "Cyclops from X-Men, blue suit, red ruby visor glowing",
}


def _ad(k: dict) -> str:
    return TARIF.get(k["id"]) or k["ad"].title()


def uret(k: dict, yeniden: bool = False, deneme: int = 3) -> Path | None:
    KLASOR.mkdir(exist_ok=True)
    hedef = KLASOR / f"{k['id']}.png"
    if hedef.exists() and not yeniden:
        return hedef
    istem = f"{_ad(k)}, {STIL}"
    for j in range(deneme):
        tohum = random.randint(1, 10 ** 6)
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(istem) +
               f"?width=768&height=1024&nologo=true&seed={tohum}")
        try:
            r = httpx.get(url, timeout=180, follow_redirects=True)
            if r.status_code == 200 and len(r.content) > 20_000:
                gecici = KLASOR / f"{k['id']}.jpg.tmp"
                gecici.write_bytes(r.content)
                _kes_ve_kaydet(gecici, hedef)
                gecici.unlink(missing_ok=True)
                return hedef
            print(f"  {k['id']}: servis {r.status_code} döndü, tekrar deneniyor...")
        except httpx.HTTPError as e:
            print(f"  {k['id']}: bağlantı hatası ({e!r}), tekrar deneniyor...")
        time.sleep(4 + j * 4)
    return None


def _kes_ve_kaydet(kaynak: Path, hedef: Path) -> None:
    """Düz arka planı sil (köşelerden doldurarak), karakteri kırp, şeffaf PNG kaydet."""
    import cv2
    import numpy as np
    bgr = cv2.imread(str(kaynak))
    h, w = bgr.shape[:2]
    maske = np.zeros((h + 2, w + 2), np.uint8)
    for (x, y) in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (0, h // 2), (w - 1, h // 2)):
        cv2.floodFill(bgr.copy(), maske, (x, y), 0, (14, 14, 14), (14, 14, 14),
                      4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8))
    alfa = 255 - maske[1:-1, 1:-1]
    alfa = cv2.morphologyEx(alfa, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    alfa = cv2.GaussianBlur(alfa, (3, 3), 0)
    if (alfa > 0).mean() < 0.08:      # silme başarısız: olduğu gibi kaydet
        alfa[:] = 255
    bgra = np.dstack([bgr, alfa])
    ys, xs = np.where(alfa > 20)
    bgra = bgra[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cv2.imwrite(str(hedef), bgra)


def main(argv: list[str]) -> None:
    from .arena import kadro
    yeniden = "--yeniden" in argv
    secili = [a for a in argv if not a.startswith("--")]
    kd = kadro()
    hedefler = [kd[i] for i in secili if i in kd] if secili else [k for k in kd.values() if not k["gor"].get("top")]
    print(f"{len(hedefler)} karakter için resim üretilecek -> {KLASOR.resolve()}")
    for n, k in enumerate(hedefler, 1):
        p = uret(k, yeniden)
        print(f"[{n}/{len(hedefler)}] {k['ad']}: {'tamam' if p else 'OLMADI (sonra tekrar dene)'}")


if __name__ == "__main__":
    main(sys.argv[1:])
