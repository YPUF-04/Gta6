"""Hikaye için yeni görünüm: elle çizilmiş çizgi film (masal kitabı) tarzı, ücretsiz Pollinations çizimiyle.
/cizgiornek: 3 örnek kare. /hikayetarz cizgi: hikaye videoları bu tarzda (Blender'sız) yapılır, /hikayetarz 3d: eskisi."""
from __future__ import annotations

import json
from pathlib import Path

STIL = ("vintage 1930s rubber hose cartoon style, flat 2D hand-drawn animation cel, thick dark brown ink "
        "outlines, muted warm retro colors (crimson, mustard gold, teal green, cream), chunky simple shapes, "
        "big round white eyes with small black pupils and thick eyebrows, oversized head and hands, character "
        "seen from the chest up in the center of the frame, softly blurred painted background, old film grain, "
        "warm vignette, NOT realistic, NOT photographic, NOT 3D, NOT anime, vertical 9:16, no text, no letters, "
        "no watermark")


def _kayan_ort(x, k: int):
    from .hikaye import kayan_ort
    return kayan_ort(x, k)


def istem_adi(istem: str) -> str:
    """İsteme bağlı dosya adı: istem değişince eski çizim kullanılmaz (önbellek sorunu olmasın)."""
    import hashlib
    return hashlib.sha1(istem.encode("utf-8")).hexdigest()[:10]


def eskit(img):
    """Örnek videodaki gibi eski film havası: sıcak renk, hafif köşe kararması, film greni (çizimden bağımsız)."""
    import numpy as np
    h, w = img.shape[:2]
    if not hasattr(eskit, "_m") or eskit._m.shape[:2] != (h, w):
        y, x = np.ogrid[:h, :w]
        r = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2)
        m = np.clip(1.0 - 0.32 * np.clip(r - 0.55, 0, None) ** 1.4, 0.6, 1.0).astype(np.float32)[..., None]
        eskit._m = m * np.array([0.93, 0.99, 1.05], np.float32)        # BGR: biraz sıcak
        eskit._g = np.random.default_rng(7).normal(0, 3, (h, w, 1)).astype(np.float32)
    f = img.astype(np.float32) * eskit._m + eskit._g
    return np.clip(f, 0, 255).astype(np.uint8)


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
    img = eskit(hk._ken_burns(hk._kapla(im), 0.5, 0))
    img = (img.astype(np.float32) * hk._alt_golge()).astype(np.uint8)
    hk._pil_yaz(img, [(yazi, (255, 255, 255))], int(hk.H * 0.64), 84, 9)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(hedef), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return hedef


def ornek_kareler(klasor: Path, dil: str = "tr", tohum: int = 4242) -> list[Path]:
    """3 örnek kare çizer (ücretsiz Pollinations). Çizilemeyenler atlanır."""
    import shutil
    from . import hikaye as hk
    shutil.rmtree(klasor, ignore_errors=True)     # her seferinde yeniden çiz (eski kareler gelmesin)
    Path(klasor).mkdir(parents=True, exist_ok=True)
    out = []
    for i, (istem, tr, en) in enumerate(ORNEK):
        tam = f"{istem}, {STIL}"
        g = hk.gorsel_al(tam, Path(klasor) / f"cizim_{i}_{istem_adi(tam)}.jpg", tohum + i)
        if g:
            k = kare_yap(g, tr if dil == "tr" else en, Path(klasor) / f"kare_{i}.jpg")
            if k:
                out.append(k)
    return out


# ---------------------------------------------------------------- tam bölüm videosu (çizgi film tarzı)
RENK_AD = [((200, 30, 40), "red"), ((30, 60, 160), "blue"), ((40, 120, 60), "green"), ((240, 200, 40), "yellow"),
           ((25, 25, 30), "black"), ((240, 240, 240), "white"), ((120, 120, 125), "grey"), ((70, 70, 78), "dark grey"),
           ((110, 80, 55), "brown"), ((150, 60, 160), "purple"), ((240, 140, 40), "orange"), ((240, 150, 180), "pink"),
           ((20, 40, 80), "navy"), ((200, 180, 140), "beige")]
YAKA = {"kapusonlu": "hoodie", "palto": "long coat", "takim": "suit", "gomlek": "shirt", "tisort": "t-shirt",
        "ceket": "jacket", "kazak": "sweater", "elbise": "dress", "onluk": "apron", "uniforma": "uniform",
        "polo": "polo shirt", "yelek": "vest", "pijama": "pajamas", "esofman": "tracksuit"}
YER = {"sokak": "a city street", "ev": "a cozy living room", "salon": "a living room", "mutfak": "a kitchen",
       "ofis": "an office", "okul": "a school classroom", "hastane": "a hospital room", "park": "a city park",
       "kafe": "a small cafe", "restoran": "a restaurant", "asansor": "an elevator", "otobus": "a bus",
       "metro": "a subway train", "cati": "a rooftop at dusk", "mezarlik": "a quiet cemetery", "orman": "a forest",
       "kampus": "a university campus", "dukkan": "a small shop", "market": "a grocery store", "banka": "a bank",
       "cezaevi": "a prison corridor", "havalimani": "an airport terminal", "plaj": "a beach", "koy": "a village",
       "saray": "an ornate palace hall", "yatak_odasi": "a bedroom", "bahce": "a garden", "otel": "a hotel lobby"}


def _renk_adi(rgb) -> str:
    try:
        r, g, b = (int(x) for x in rgb)
    except (TypeError, ValueError):
        return ""
    return min(RENK_AD, key=lambda c: sum((a - b_) ** 2 for a, b_ in zip(c[0], (r, g, b))))[1]


def karakter_tarifi(ad: str, k: dict) -> str:
    """Karakterin çizim tarifi (her karede aynı yazılır: karakter sahneden sahneye benzer kalsın)."""
    p = []
    if k.get("tarif_en"):
        return str(k["tarif_en"])
    giysi = YAKA.get(str(k.get("yaka", "")), "clothes")
    renk = _renk_adi(k.get("govde"))
    p.append(f"wearing a {renk} {giysi}".replace("  ", " "))
    if k.get("kravat"):
        p.append(f"a {_renk_adi(k['kravat'])} tie")
    if k.get("sac"):
        p.append(f"{'white' if k['sac'] == 'beyaz' else str(k['sac']).replace('_', ' ')} hair")
    if k.get("biyik"):
        p.append("a mustache")
    if k.get("sakal"):
        p.append("a beard")
    if k.get("gozluk"):
        p.append("sunglasses" if k["gozluk"] == "gunes" else "glasses")
    if k.get("kas") == "kalin":
        p.append("heavy build")
    kim = "an old man" if (k.get("sac") == "beyaz" and k.get("biyik")) else "a man" if (k.get("biyik") or k.get("sakal")) else "a person"
    return f"{ad.title().replace('_', ' ')}, {kim} " + ", ".join(p)


def _sahne_istemleri(h: dict, b: dict, yazici=None) -> tuple[dict, list[list[str]]]:
    """(karakter tarifleri, her sahne için 2 çekim istemi [geniş, yakın]). Önce Gemini (ücretsiz), olmazsa kurallarla."""
    tarif = {ad: karakter_tarifi(ad, k) for ad, k in (h.get("karakterler") or {}).items()}
    kurallar = []
    for s in b["sahneler"]:
        yer = YER.get(str(s.get("yer", "")), str(s.get("yer", "a street")).replace("_", " "))
        kisiler = [x.get("id") for x in s.get("kisiler") or [] if x.get("id")]
        ifade = {x.get("id"): str(x.get("ifade", "")) for x in s.get("kisiler") or []}
        kim = "; ".join(f"{tarif.get(i, i)} looking {ifade.get(i) or 'calm'}" for i in kisiler) or "no people"
        olay = str(s.get("metin_en") or s.get("metin") or "")
        ana = kisiler[0] if kisiler else ""
        kurallar.append([f"wide shot in {yer}: {kim}. Moment: {olay}",
                         (f"close-up of {tarif.get(ana, ana)}, {ifade.get(ana) or 'emotional'} expression, in {yer}. "
                          f"Moment: {olay}") if ana else f"detail close-up in {yer}. Moment: {olay}"])
    if yazici is None:
        try:
            from . import hikaye_yazar as hy

            def yazici(istem: str) -> str:
                return hy.gemini_yaz(istem, sicaklik=0.6)
        except Exception:  # noqa: BLE001
            return tarif, kurallar
    sahneler = [{"no": i, "yer": s.get("yer"), "kisiler": [x.get("id") for x in s.get("kisiler") or []],
                 "olay": s.get("metin_en") or s.get("metin")} for i, s in enumerate(b["sahneler"])]
    istem = ("You plan shots for a vertical cartoon short in a hand-drawn storybook style. Characters (keep their "
             f"looks exactly the same in every shot): {json.dumps(tarif, ensure_ascii=False)}\nScenes: "
             f"{json.dumps(sahneler, ensure_ascii=False)}\nFor EACH scene write exactly 2 English image prompts: 1) a "
             "wide/medium shot showing the place and the characters' action, 2) a close-up (a face with a strong "
             "expression, or a hand/object insert that tells the moment). Repeat each visible character's full "
             "description from the list inside every prompt. Describe only what is seen; no text, no words in the "
             'image. Return JSON only: {"0": ["...", "..."], "1": ["...", "..."], ...}')
    try:
        ham = (yazici(istem) or "").strip()
        ham = ham[ham.find("{"): ham.rfind("}") + 1]
        j = json.loads(ham) if ham else {}
        out = []
        for i in range(len(b["sahneler"])):
            v = j.get(str(i)) or j.get(i) or []
            v = [str(x) for x in v if str(x).strip()][:2] if isinstance(v, list) else []
            out.append(v if len(v) == 2 else kurallar[i])
        return tarif, out
    except Exception:  # noqa: BLE001
        return tarif, kurallar


def bolum_video(hid: str, bolum, cikti: Path, dil: str = "tr", kanca: bool = True, yazici=None) -> dict:
    """Bölüm videosu, örnek videodaki gibi: elle çizilmiş kareler (ücretsiz Pollinations), her sahnede 2 çekim
    (geniş + yakın), 1-2 sn'de bir kesme, hafif kamera hareketi, ortada kalın beyaz altyazı, sonda A/B kartı.
    Blender kullanmaz (bilgisayar yorulmaz). Yeterli kare çizilemezse hata verir (bot sonra tekrar dener)."""
    import shutil
    import subprocess
    import tempfile

    import cv2
    import numpy as np

    from . import hikaye as hk
    from .hikaye_kafa import KART_SORU, karakter_sesi
    from .kayit import _PENCERESIZ, arac
    hk.SES_DIL[0] = dil
    h = hk.hikaye_oku(hid)
    b = dict(h["bolumler"][str(bolum)])
    tarif, cekimler = _sahne_istemleri(h, b, yazici)
    klasor = hk.GORSEL_KLASOR / "cizgi" / hid / str(bolum)
    tohum0 = sum(map(ord, hid)) * 1000 + sum(map(ord, str(bolum))) * 37
    gorseller: list[list] = []
    for i, cek in enumerate(cekimler):
        sahne = []
        for j, ist in enumerate(cek):
            tam = f"{ist}, {STIL}"
            y = hk.gorsel_al(tam, klasor / f"s{i}_{j}_{istem_adi(tam)}.jpg", tohum0 + i * 10 + j)
            im = cv2.imread(str(y)) if y else None
            if im is not None:
                sahne.append(hk._kapla(im))
        gorseller.append(sahne)
    if sum(1 for g in gorseller if g) < max(2, len(gorseller) - 1):
        raise RuntimeError("çizgi film kareleri çizilemedi (çizim servisi yanıt vermiyor)")
    for i in range(len(gorseller)):            # çizilemeyen sahne: en yakın sahnenin kareleri
        if not gorseller[i]:
            gorseller[i] = next(g for j in sorted(range(len(gorseller)), key=lambda j: abs(j - i)) if (g := gorseller[j]))
    ses_adi = hk.SES.get(dil, hk.SES["tr"])
    SR, W, H, FPS = hk.SR, hk.W, hk.H, hk.FPS
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        parcalar, t = [], 0.2
        for i, s in enumerate(b["sahneler"]):
            kim = s.get("konusan") if s.get("replik") else None
            ayar = karakter_sesi(h, kim) if kim else None
            x, kel = hk.seslendir(hk._m(s, "metin", dil), ((ayar or {}).get(dil) or ses_adi), td, f"a{i}",
                                  s.get("duygu", "normal"), ayar)
            parcalar.append((t, x, kel))
            t += len(x) / SR + 0.25
        kart_bas = t + 0.15
        b = {**b, **{k: hk._m(b, k, dil) for k in ("soru", "a", "b") if b.get(k)}}
        b.setdefault("a", "")
        b.setdefault("b", "")
        kart_ses, _ = hk.seslendir(f"{b.get('soru', '')} {KART_SORU.get(dil, KART_SORU['en'])}", ses_adi, td,
                                   "kart", "merak")
        sure = kart_bas + len(kart_ses) / SR + 1.2
        n = int(sure * SR)
        ana = np.zeros(n, np.float32)
        for bas, x in [(p[0], p[1]) for p in parcalar] + [(kart_bas, kart_ses)]:
            s0 = int(bas * SR)
            ana[s0:s0 + len(x)] += x[: n - s0]
        muzik = hk._muzik(sure, tohum0 % 1_000_000)
        konusma = _kayan_ort(np.abs(ana) > 0.02, SR // 5)
        muzik *= 1 - 0.5 * np.clip(konusma * 3, 0, 1)
        sahne_bas = [p[0] for p in parcalar] + [kart_bas]
        for bas in sahne_bas[1:]:
            v = hk._vus(int(0.3 * SR))
            s0 = max(0, int((bas - 0.15) * SR))
            ana[s0:s0 + len(v)] += v[: n - s0] * 0.8
        mono = ana + muzik * 0.75
        mono /= max(1.0, float(np.abs(mono).max()) / 0.95)
        (td / "ses.raw").write_bytes(np.stack([mono, mono], 1).astype(np.float32).tobytes())
        # çekim listesi: (başlangıç, bitiş, sahne, kare) — sahnenin süresi çekimleri arasında bölünür
        cekim_z = []
        for i in range(len(parcalar)):
            s0, s1 = sahne_bas[i], sahne_bas[i + 1]
            k = len(gorseller[i])
            parca = max(1, min(k * 2, int((s1 - s0) / 1.4)))       # 1.4 sn'den kısa çekim yok
            for j in range(parca):
                cekim_z.append((s0 + (s1 - s0) * j / parca, s0 + (s1 - s0) * (j + 1) / parca, i, j % k))
        gruplar = []
        for bas, _x, kel in parcalar:
            for g in hk._satirlara_bol(kel, 4):
                gruplar.append((bas + kel[g[0]][0], bas + kel[g[-1]][1], " ".join(kel[j][2] for j in g)))
        cikti = Path(cikti)
        cikti.parent.mkdir(parents=True, exist_ok=True)
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(td / "ses.raw"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(cikti.resolve())],
            stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
        golge = hk._alt_golge()
        son = cekim_z[-1]
        for f in range(int(sure * FPS)):
            tt = f / FPS
            kart = tt >= kart_bas
            c = son if kart else next((c for c in cekim_z if c[0] <= tt < c[1]), son)
            u = min(1.0, (tt - c[0]) / max(0.2, c[1] - c[0]))
            n_ = cekim_z.index(c)
            img = hk._ken_burns(gorseller[c[2]][c[3]], u, n_, vurus=(n_ == 0))
            dt = tt - c[0]
            if dt < 0.1 and n_:                      # kesmede kısa "vuruş": hafif büyüyüp yerine oturur
                m = cv2.getRotationMatrix2D((W / 2, H / 2), 0, 1 + 0.04 * (1 - dt / 0.1))
                img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            sal = np.sin(tt * 2.1 + n_) * 5            # kukla gibi hafif nefes/sallanma (resim donuk durmasın)
            m = cv2.getRotationMatrix2D((W / 2, H * 0.8), np.sin(tt * 1.3 + n_) * 0.35, 1.0)
            m[1, 2] += sal
            img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            img = eskit(img)
            img = (img.astype(np.float32) * golge).astype(np.uint8)
            if not kart:
                g = next((g for g in gruplar if g[0] - 0.05 <= tt <= g[1] + 0.3), None)
                if g:
                    hk._pil_yaz(img, [(g[2], (255, 255, 255))], int(H * 0.64), 86, 9)
            else:
                img = hk.soru_karti(img, tt, kart_bas, b, dil)
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        ff.wait()
    if not cikti.exists():
        raise RuntimeError("çizgi film videosu yazılamadı")
    shutil.rmtree(klasor, ignore_errors=True)        # kareler video içinde: diskte birikmesin
    import re as _re
    return {"yol": cikti, "sure": round(sure, 1), "baslik": h["dizi"].get(dil, h["dizi"]["tr"]),
            "bolum": int(_re.match(r"\d+", str(bolum)).group()), "soru": b.get("soru", ""), "a": b.get("a", ""),
            "b": b.get("b", ""), "tarz": "cizgi",
            "ozet": " ".join(str(s.get("metin_en" if dil != "tr" else "metin") or s.get("metin") or "")
                             for s in b["sahneler"])[:500]}


def tarz_dosya() -> Path:
    from . import hikaye3d
    return hikaye3d.KOK / "hikaye_tarz.txt"


def tarz_oku() -> str:
    """'cizgi' ya da '3d' (varsayılan çizgi film; /hikayetarz 3d ile eski Blender görünümüne dönülür)."""
    try:
        t = tarz_dosya().read_text(encoding="utf-8").strip().lower()
    except OSError:
        t = ""
    return t if t in ("cizgi", "3d") else "cizgi"


def tarz_yaz(t: str) -> str:
    t = {"çizgi": "cizgi", "cizgi": "cizgi", "2d": "cizgi", "3d": "3d", "blender": "3d"}.get(t.strip().lower(), "")
    if not t:
        raise ValueError(t)
    tarz_dosya().parent.mkdir(parents=True, exist_ok=True)
    tarz_dosya().write_text(t, encoding="utf-8")
    return t
