"""Hikaye için yeni görünüm: elle çizilmiş çizgi film (masal kitabı) tarzı, ücretsiz Pollinations çizimiyle.
Şimdilik örnek kareler: /cizgiornek ile bilgisayarda çizilip Telegram'a gönderilir (beğenilirse videolara geçilir)."""
from __future__ import annotations

from pathlib import Path

STIL = ("2D hand-drawn cartoon illustration, Turkish folk tale storybook style, thick black ink outlines, flat warm "
        "colors, subtle aged paper grain texture, expressive big round eyes, exaggerated cartoon proportions, "
        "vertical 9:16 composition, character centered, no text, no letters, no watermark")

# (çizim istemi, ekrandaki altyazı TR, EN)
ORNEK = [
    ("a chubby king with a big black beard, golden crown with a red jewel, red royal robe with gold buttons, angry "
     "face, fist raised, inside an ornate Ottoman palace hall with green tiles",
     '"Hayrını zindanda ara!"', '"Find the good in the dungeon!"'),
    ("an old wise vizier with a long white beard and a big white turban with a red feather, green robe, calm gentle "
     "smile, arched palace window behind him",
     '"Bunda da bir hayır var."', '"There is good in this too."'),
    ("the bearded king in a red robe riding a brown horse through an autumn forest with tall thin trees, golden "
     "leaves falling", "Aylar sonra kral yine ava çıktı.", "Months later the king went hunting again."),
]


def kare_yap(gorsel: Path, yazi: str, hedef: Path) -> Path | None:
    """Çizimden 1080x1920 video karesi: hafif yakınlaşma, alt gölge, ortada kalın beyaz altyazı (örnek videodaki gibi)."""
    import cv2
    import numpy as np
    from . import hikaye as hk
    im = cv2.imread(str(gorsel))
    if im is None:
        return None
    img = hk._ken_burns(hk._kapla(im), 0.5, 0)
    img = (img.astype(np.float32) * hk._alt_golge()).astype(np.uint8)
    hk._pil_yaz(img, [(yazi, (255, 255, 255))], int(hk.H * 0.64), 84, 9)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(hedef), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return hedef


def ornek_kareler(klasor: Path, dil: str = "tr", tohum: int = 4242) -> list[Path]:
    """3 örnek kare çizer (ücretsiz Pollinations). Çizilemeyenler atlanır."""
    from . import hikaye as hk
    out = []
    for i, (istem, tr, en) in enumerate(ORNEK):
        g = hk.gorsel_al(f"{istem}, {STIL}", Path(klasor) / f"cizim_{i}.jpg", tohum + i)
        if g:
            k = kare_yap(g, tr if dil == "tr" else en, Path(klasor) / f"kare_{i}.jpg")
            if k:
                out.append(k)
    return out
