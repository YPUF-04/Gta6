"""Arena karakter resimlerini ÜCRETSİZ yapay zekâ ile üret (Pollinations, anahtar gerekmez) -> arena_resim/<id>.png

Kullanım (Windows'ta, programın klasöründe):
    python -m klipci.arena_resim_uret                 # resmi olmayan tüm karakterler
    python -m klipci.arena_resim_uret hulk goku       # sadece bunlar
    python -m klipci.arena_resim_uret --yeniden hulk  # var olanı yeniden üret (beğenmediysen)
    python -m klipci.arena_resim_uret --pozlar        # ayrıca saldırı/hasar/özel poz resimleri

Her karakter için 3 aday üretilir, en temiz kesilen seçilir. Dövüşte karakter canlandırılır (rakibe döner, atılır,
sarsılır, eğilir, zıplar); poz resimleri varsa onları da kullanır.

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
ANAHTAR_DOSYA = Path("pollinations_anahtar.txt")
KAPALI_DOSYA = Path("pollinations_kapali.txt")   # 402 (ücretsiz hak bitti) gelen gün: o gün bir daha deneme


def _bugun() -> str:
    import datetime
    return datetime.date.today().isoformat()


def servis_kapali() -> bool:
    """Bugün servis 402 (ödeme/sınır) dediyse True: o gün hiç istek atılmaz (ekran '402' yazısıyla dolmasın)."""
    try:
        return KAPALI_DOSYA.read_text(encoding="utf-8").strip() == _bugun()
    except OSError:
        return False


def _servisi_kapat() -> None:
    if not servis_kapali():
        print("  görsel servisi 402 dedi (bugünkü ücretsiz hak bitti): yarına kadar karakter resmi üretilmeyecek")
    try:
        KAPALI_DOSYA.write_text(_bugun(), encoding="utf-8")
    except OSError:
        pass


def pol_basliklar() -> dict:
    """Ücretsiz Pollinations hesabının anahtarı varsa (enter.pollinations.ai, bedava) isteklere eklenir:
    anahtarsız 'herkese açık' sıra çok kalabalıkken bile görsel üretilebilsin. Telegram: /gorselanahtar <anahtar>"""
    import os
    a = os.environ.get("POLLINATIONS_TOKEN", "").strip()
    if not a:
        try:
            a = ANAHTAR_DOSYA.read_text(encoding="utf-8").strip()
        except OSError:
            a = ""
    return {"Authorization": f"Bearer {a}"} if a else {}
STIL = ("waist-up portrait, upper body only, three-quarter view, body and face turned toward the right side of the image, "
        "wearing their classic iconic main movie costume, instantly recognizable, clearly visible eyes, "
        "comic book cartoon illustration, flat bright vivid colors, minimal shading, bold clean black outlines, "
        "single character, centered, isolated on a plain solid flat medium gray background, no text, no watermark")

# Günlük karakterler örnek videolardaki gibi gerçek fotoğraf kesiti (komik "Guy" tarzı)
STIL_FOTO = ("waist-up photo, upper body only, real photograph, funny meme style, three-quarter view facing right, "
             "sharp focus, bright natural colors, single person, centered, isolated on a plain solid flat medium gray background, no text")

# Bazı karakterlerin nasıl görüneceğini netleştiren ek tarifler
TARIF = {
    "hulk": "the Incredible Hulk, bright green skin everywhere, huge muscular male giant, messy black hair, torn purple pants, angry",
    "thunderhammer": "Thor, god of thunder, blond hair, red cape, silver armor, holding Mjolnir hammer with lightning",
    "ironman": "Iron Man, red and gold high-tech armor, glowing arc reactor, palm repulsor glowing",
    "spiderman": "Spider-Man, full red mask covering the entire head with no hair, big white eye lenses, red and blue suit with black web lines, spider emblem",
    "venom": "Venom, glossy black symbiote monster with huge white angular eyes, wide grin full of sharp white teeth, long red tongue, white spider emblem on chest, muscular",
    "batman": "Batman, adult man, gray suit, black cape, black cowl with two pointed bat ears, yellow oval bat emblem on chest",
    "superman": "Superman, blue suit, red cape, S emblem on chest, black hair",
    "homelander": "Homelander from The Boys, slicked blond hair, blue suit with gold eagle emblem on chest, American flag cape, creepy smile",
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
    "trafficguy": "funny traffic police officer man with whistle in mouth, white gloves, raising one hand to stop traffic",
    "priestguy": "old catholic priest man in black cassock with white collar, praying hands",
    "drunkguy": "funny drunk middle-aged balding man in a stained white tank top, holding up a green beer bottle, red nose, silly grin",
    "knightguy": "medieval knight in shining armor with helmet and sword",
    "blacksmithguy": "bearded blacksmith man with leather apron holding a big hammer",
    "ghostguy": "cartoon ghost mascot, a floating white blob-shaped bedsheet ghost with two round black eyes and an open mouth, no person, no face skin",
}


def _ad(k: dict) -> str:
    return TARIF.get(k["id"]) or k["ad"].title()


POZLAR = {"": "confident heroic pose, arms crossed or fists ready",
          "saldiri": "attacking, punching or striking toward the viewer, dynamic action pose",
          "hasar": "getting hit, flinching backwards in pain, hurt expression",
          "ozel": "unleashing their signature special power, glowing energy aura, intense expression"}
# Bazı karakterlere özel ek pozlar (o an oyunda kullanılır: ağ atma, duvara yapışma...)
OZEL_POZ = {"spiderman": {"ag": "shooting web from wrist toward the right, arm extended", "duvar": "crouching, clinging to a wall"},
            "venom": {"ag": "shooting black symbiote tendrils toward the right"}}


def kalite(yol: Path) -> float:
    """Kesilmiş resmin temizliği: dolu ve tek parça karakter, az beyaz leke = yüksek puan."""
    import cv2
    import numpy as np
    x = cv2.imread(str(yol), cv2.IMREAD_UNCHANGED)
    if x is None or x.ndim < 3 or x.shape[2] < 4:
        return 0.0
    a = x[:, :, 3] > 128
    doluluk = float(a.mean())
    hsv = cv2.cvtColor(x[:, :, :3], cv2.COLOR_BGR2HSV)
    beyaz = float(((hsv[:, :, 2] > 200) & (hsv[:, :, 1] < 35) & a).mean()) / max(1e-6, doluluk)
    oran = x.shape[0] / max(1, x.shape[1])
    if doluluk > 0.85:      # arka plan hiç silinememiş
        return 0.1
    return doluluk * (1 - min(1.0, beyaz * 3)) * (1.0 if 0.8 < oran < 2.2 else 0.5)


def uret_en_iyi(k: dict, aday: int = 3, yeniden: bool = False) -> Path | None:
    """Birkaç aday üret, en temiz kesileni karakterin resmi yap."""
    hedef = KLASOR / f"{k['id']}.png"
    if hedef.exists() and not yeniden:
        return hedef
    adaylar = []
    for j in range(aday):
        if servis_kapali():
            break
        p = uret(k, True, poz="", tohum0=random.randint(1, 10 ** 6), ad_ek=f"_aday{j}")
        if p:
            adaylar.append((kalite(p), str(p)))
    if not adaylar:
        return None
    adaylar.sort(reverse=True)
    Path(adaylar[0][1]).replace(hedef)
    for _q, p in adaylar[1:]:
        Path(p).unlink(missing_ok=True)
    return hedef


def uret(k: dict, yeniden: bool = False, deneme: int = 3, poz: str = "", tohum0: int | None = None,
         ad_ek: str = "") -> Path | None:
    """Bir karakterin bir pozunu üret: '' (duruş), 'saldiri', 'hasar', 'ozel'."""
    KLASOR.mkdir(exist_ok=True)
    hedef = KLASOR / (f"{k['id']}_{poz}.png" if poz else f"{k['id']}{ad_ek}.png")
    if hedef.exists() and not yeniden:
        return hedef
    stil = STIL_FOTO if k.get("seri") == "gunluk" else STIL
    istem = f"{_ad(k)}, {POZLAR.get(poz) or OZEL_POZ.get(k['id'], {}).get(poz, '')}, {stil}"
    for j in range(deneme):
        if servis_kapali():
            return None
        tohum = tohum0 if (tohum0 is not None and j == 0) else random.randint(1, 10 ** 6)
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(istem) +
               f"?width=768&height=896&nologo=true&seed={tohum}")
        try:
            r = httpx.get(url, timeout=180, follow_redirects=True, headers=pol_basliklar())
            if r.status_code == 200 and len(r.content) > 20_000:
                gecici = KLASOR / f"{k['id']}.jpg.tmp"
                gecici.write_bytes(r.content)
                _kes_ve_kaydet(gecici, hedef)
                gecici.unlink(missing_ok=True)
                return hedef
            if r.status_code == 402:            # ücretsiz hak bitti: tekrar denemek boşuna, bugünlük bırak
                _servisi_kapat()
                return None
            print(f"  {k['id']}: servis {r.status_code} döndü, tekrar deneniyor...")
            if r.status_code == 429:            # çok sık istek: biraz bekle
                time.sleep(20)
        except httpx.HTTPError as e:
            print(f"  {k['id']}: bağlantı hatası ({e!r}), tekrar deneniyor...")
        time.sleep(4 + j * 4)
    return None


def _kes_ve_kaydet(kaynak: Path, hedef: Path, logo_kes: bool = True) -> None:
    """Arka planı sil (GrabCut): kenarlara bağlı, arka plan rengine yakın bölge 'muhtemel arka plan', ortası 'karakter'.
    Alttaki servis logosu kesilir, en büyük parça (karakter) tutulur, kenar yumuşatılır, kırpılıp şeffaf PNG kaydedilir."""
    import cv2
    import numpy as np
    bgr = cv2.imread(str(kaynak))
    if logo_kes:
        bgr = bgr[: int(bgr.shape[0] * 0.92)]        # alttaki servis logosu şeridi
    h0, w0 = bgr.shape[:2]
    olc = 512 / max(h0, w0)
    kucuk = cv2.resize(bgr, (int(w0 * olc), int(h0 * olc)), interpolation=cv2.INTER_AREA)
    h, w = kucuk.shape[:2]
    # kenarlardan arka plan rengine yakın bölge (sabit aralıklı doldurma)
    dolgu = np.zeros((h + 2, w + 2), np.uint8)
    for (x, y) in [(x, 0) for x in range(0, w, 16)] + [(0, y) for y in range(0, h, 16)] + [(w - 1, y) for y in range(0, h, 16)]:
        if not dolgu[y + 1, x + 1]:
            cv2.floodFill(kucuk.copy(), dolgu, (x, y), 0, (12, 12, 12), (12, 12, 12),
                          8 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8))
    arka = dolgu[1:-1, 1:-1] > 0
    m = np.full((h, w), cv2.GC_PR_FGD, np.uint8)
    m[arka] = cv2.GC_PR_BGD
    m[:3, :] = m[:, :3] = m[:, -3:] = cv2.GC_BGD
    cy0, cy1, cx0, cx1 = int(h * 0.35), int(h * 0.8), int(w * 0.38), int(w * 0.62)
    m[cy0:cy1, cx0:cx1][~arka[cy0:cy1, cx0:cx1]] = cv2.GC_FGD
    bg_m, fg_m = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(kucuk, m, None, bg_m, fg_m, 6, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        pass
    on = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    on = cv2.morphologyEx(on, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, etiket, ist, _ = cv2.connectedComponentsWithStats((on > 0).astype(np.uint8), 8)
    if n > 1:
        buyuk = 1 + int(np.argmax(ist[1:, cv2.CC_STAT_AREA]))
        on = np.where(etiket == buyuk, 255, 0).astype(np.uint8)
    # arka plandan kalan lekeler: saydam bölgeye değen, ARKA PLAN RENGİNE yakın parçaları sil
    kenar_px = np.concatenate([kucuk[0], kucuk[:, 0], kucuk[:, -1]])
    arka_renk = np.median(kenar_px, axis=0)
    uzak = np.linalg.norm(kucuk.astype(np.float32) - arka_renk, axis=2)
    beyazimsi = ((uzak < 30) & (on > 0)).astype(np.uint8)
    n2, et2, _st2, _ = cv2.connectedComponentsWithStats(beyazimsi, 8)
    dis = cv2.dilate((on == 0).astype(np.uint8), np.ones((3, 3), np.uint8))
    for j in range(1, n2):
        bolge = et2 == j
        if (dis[bolge] > 0).any():
            on[bolge] = 0
    on = cv2.resize(on, (w0, h0), interpolation=cv2.INTER_LINEAR)
    if (on > 127).mean() < 0.06:      # silme başarısız: olduğu gibi kaydet
        on[:] = 255
    alfa = cv2.GaussianBlur(on, (5, 5), 0)
    bgra = np.dstack([bgr, alfa])
    ys, xs = np.where(alfa > 40)
    bgra = bgra[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cv2.imwrite(str(hedef), bgra)


def main(argv: list[str]) -> None:
    from .arena import kadro
    yeniden = "--yeniden" in argv
    secili = [a for a in argv if not a.startswith("--")]
    kd = kadro()
    hedefler = [kd[i] for i in secili if i in kd] if secili else [k for k in kd.values() if not k["gor"].get("top")]
    print(f"{len(hedefler)} karakter için resim üretilecek -> {KLASOR.resolve()}")
    pozlar = "--pozlar" in argv      # ayrı poz resimleri (ücretsiz modelde tutarsız olabilir; varsayılan kapalı)
    for n, k in enumerate(hedefler, 1):
        p = uret_en_iyi(k, 3, yeniden)
        print(f"[{n}/{len(hedefler)}] {k['ad']}: {'tamam' if p else 'OLMADI (sonra tekrar dene)'}")
        if pozlar and p:
            for poz in list(POZLAR)[1:] + list(OZEL_POZ.get(k["id"], {})):
                uret(k, yeniden, poz=poz)


if __name__ == "__main__":
    main(sys.argv[1:])


# ---------------- POZ SETİ: aynı karakterin 4 pozu TEK resimde -> yüz/kıyafet her pozda aynı ----------------
SET_POZLAR = ["", "saldiri", "hasar", "ozel"]
SET_TARIF = {"": "standing ready, fists up", "saldiri": "attacking with their weapon or tool toward the right",
             "hasar": "getting hit, flinching in pain", "ozel": "using their special power, glowing"}
# karaktere özel poz anlatımı (videolardaki gibi: sporcu protein içer, halter kaldırır...)
SET_OZEL = {
    "bodybuilder": {"": "flexing biceps proudly", "saldiri": "lifting a heavy barbell overhead",
                    "hasar": "flinching in pain", "ozel": "drinking from a protein shaker bottle"},
}


def poz_seti_istem(k: dict, foto: bool) -> str:
    oz = {**SET_TARIF, **SET_OZEL.get(k["id"], {})}
    pozlar = ", ".join(f"{i + 1}) {oz[p]}" for i, p in enumerate(SET_POZLAR))
    stil = ("realistic photo" if foto else
            "comic book cartoon illustration, flat bright vivid colors, bold clean black outlines")
    return (f"character sheet, the SAME {_ad(k)} shown 4 times side by side in one row, waist-up only, upper body, "
            f"4 different poses: {pozlar}, identical face, hair and outfit in every pose, all facing right, "
            f"{stil}, evenly spaced with gaps, not overlapping, plain flat medium gray background, no text")


def poz_seti_bol(kaynak: Path, n: int = 4) -> list:
    """Yan yana n pozluk resmi parçalara böl: dikey boşluklardan (arka plan sütunları) kes. -> [BGR parça]"""
    import cv2
    import numpy as np
    im = cv2.imread(str(kaynak))
    im = im[: int(im.shape[0] * 0.93)]                       # alttaki servis logosu
    h, w = im.shape[:2]
    kenar = np.concatenate([im[:6].reshape(-1, 3), im[-6:].reshape(-1, 3), im[:, :6].reshape(-1, 3),
                            im[:, -6:].reshape(-1, 3)])
    bg = np.median(kenar, 0)
    dolu = (np.abs(im.astype(np.float32) - bg).sum(2) > 45).mean(0)     # her sütunda karakter oranı
    dolu = np.convolve(dolu, np.ones(9) / 9, "same")
    sinirlar = [0]
    for j in range(1, n):
        beklenen = int(w * j / n)
        a, b = max(0, beklenen - w // (2 * n)), min(w, beklenen + w // (2 * n))
        sinirlar.append(a + int(np.argmin(dolu[a:b])))
    sinirlar.append(w)
    return [im[:, sinirlar[i]:sinirlar[i + 1]] for i in range(n)]


def poz_seti_uret(k: dict, yeniden: bool = False, deneme: int = 6) -> bool:
    """Karakterin 4 poz resmini (düz, saldırı, hasar, özel) tek görselden üret, kes ve kaydet."""
    import tempfile
    import cv2
    if (KLASOR / f"{k['id']}_saldiri.png").exists() and not yeniden:
        return True
    istem = poz_seti_istem(k, k.get("seri") == "gunluk")
    KLASOR.mkdir(exist_ok=True)
    for j in range(deneme):
        if servis_kapali():
            return False
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(istem) +
               f"?width=1600&height=640&nologo=true&seed={random.randint(1, 10 ** 6)}")
        try:
            r = httpx.get(url, timeout=240, follow_redirects=True, headers=pol_basliklar())
        except httpx.HTTPError:
            time.sleep(15)
            continue
        if r.status_code == 402:
            _servisi_kapat()
            return False
        if r.status_code != 200 or len(r.content) < 20_000:
            time.sleep(20 if r.status_code in (429, 503) else 5)
            continue
        with tempfile.TemporaryDirectory() as td:
            ham = Path(td) / "set.jpg"
            ham.write_bytes(r.content)
            parcalar = poz_seti_bol(ham)
            kesikler = []
            for i, p in enumerate(parcalar):
                pj = Path(td) / f"p{i}.png"
                cv2.imwrite(str(pj), p)
                hedef = Path(td) / f"k{i}.png"
                _kes_ve_kaydet(pj, hedef, logo_kes=False)
                kesikler.append(hedef)
            puan = [kalite(x) for x in kesikler]
            if min(puan) < 0.25:                 # bir poz kötü kesildi / karakter ikiye bölündü: yeniden dene
                continue
            for poz, x in zip(SET_POZLAR, kesikler):
                (KLASOR / f"{k['id']}{'_' + poz if poz else ''}.png").write_bytes(x.read_bytes())
        return True
    return False
