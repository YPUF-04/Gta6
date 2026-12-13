"""Kareler + altyazı (1-3 kelime, pop animasyonlu) + ses miksi -> son video (1080x1920)."""
import json
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

sys.path.insert(0, "/home/user/Gta6")
from klipci import arena_ses as A  # noqa: E402

O = sys.argv[1]
Z = json.load(open(f"{O}/zaman.json"))
SURE, FPS, SR = Z["sure"], 30, A.SR
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
SARI = {"war", "sandcastle", "bowling", "pins"}


# ------------------------------------------------------------ ses
def oku(yol):
    with wave.open(yol) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2:
            x = x.reshape(-1, 2).mean(1)
        assert w.getframerate() == SR
    return x


n = int(SURE * SR)
mix = np.zeros(n, np.float32)


def koy(x, t, kazanc):
    i = int(t * SR)
    x = x[: max(0, n - i)]
    mix[i:i + len(x)] += x * kazanc


koy(oku(f"{O}/cavus.wav"), Z["cavus_bas"], 1.0)
koy(oku(f"{O}/asker.wav"), Z["asker_bas"], 1.0)
# uzaktan patlama (alçak geçiren = uzak), düşen toprak, kamera geçişinde whoosh
koy(A._suz(A.sfx("patlama"), 0, 900), 0.0, 0.75)
koy(A._suz(A.sfx("dusus"), 0, 400), 0.02, 0.5)
toprak = A._suz(A._gurultu(1.2, 3), 1500, 7000) * A._zarf(int(1.2 * SR), 0.05, 3.0)
koy(toprak, 0.15, 0.12)
koy(A.sfx("whoosh"), 3.0, 0.22)
koy(A.sfx("yumruk"), 0.62, 0.18)      # "war" vurgusunda yumruk havada
# ortam: rüzgâr + çok uzak top sesleri
t = np.arange(n) / SR
ruzgar = A._suz(A._gurultu(SURE, 9), 80, 900) * (0.6 + 0.4 * np.sin(t * 0.9))
mix += ruzgar / (np.abs(ruzgar).max() + 1e-6) * 0.05
for tt in (2.3, 5.1):
    koy(A._suz(A.sfx("patlama"), 0, 300), tt, 0.18)
mix = A._sinirla(mix, 0.8)
mix = mix / max(1e-6, np.abs(mix).max()) * 0.92
mix[-int(0.25 * SR):] *= np.linspace(1, 0, int(0.25 * SR))
with wave.open(f"{O}/miks.wav", "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())

# ------------------------------------------------------------ altyazı grupları (1-3 kelime)
gruplar = []
for kim in ("cavus", "asker"):
    kel = Z[kim]
    i = 0
    while i < len(kel):
        g = [kel[i]]
        while len(g) < 3 and i + len(g) < len(kel) and len(g[-1][2]) + len(kel[i + len(g)][2]) < 13 \
                and not g[-1][2].endswith((",", ".", "!", "?")) and kel[i + len(g)][0] - g[-1][1] < 0.12:
            g.append(kel[i + len(g)])
        gruplar.append((g[0][0], g[-1][1], g))
        i += len(g)
for k in range(len(gruplar) - 1):            # bir sonraki gruba kadar ekranda kalsın (en çok 0.5 sn boşluk)
    a, b, g = gruplar[k]
    gruplar[k] = (a, min(gruplar[k + 1][0], b + 0.5), g)
a, b, g = gruplar[-1]
gruplar[-1] = (a, min(SURE, b + 0.6), g)


def yazi(img, t):
    for a, b, g in gruplar:
        if a - 0.02 <= t < b:
            break
    else:
        return img
    u = min(1.0, (t - a + 0.02) / 0.12)
    pop = 0.7 + 0.42 * u - 0.12 * max(0.0, (t - a - 0.1) / 0.1 if t - a < 0.2 else 1.0)
    pop = max(0.7, min(1.12, pop))
    boy = int(96 * pop)
    f = ImageFont.truetype(FONT, boy)
    kat = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(kat)
    kelimeler = [w[2].upper().strip(".,!?") for w in g]
    renk = []
    for w in g:
        aktif = w[0] - 0.02 <= t
        temiz = w[2].lower().strip(".,!?'s")
        renk.append((255, 214, 40) if temiz in SARI or w[2].lower().strip(".,!?") in SARI else (255, 255, 255))
        if not aktif:
            renk[-1] = renk[-1] + (150,)
    bosluk = boy * 0.28
    gen = [d.textlength(k, font=f) for k in kelimeler]
    top = sum(gen) + bosluk * (len(gen) - 1)
    x = img.width / 2 - top / 2
    y = img.height * 0.79 - boy / 2
    golge = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dg = ImageDraw.Draw(golge)
    for k, gw, r in zip(kelimeler, gen, renk):
        dg.text((x + 6, y + 9), k, font=f, fill=(0, 0, 0, 150), stroke_width=12, stroke_fill=(0, 0, 0, 150))
        d.text((x, y), k, font=f, fill=r if len(r) == 4 else r + (255,), stroke_width=11, stroke_fill=(14, 10, 8, 255))
        x += gw + bosluk
    golge = golge.filter(ImageFilter.GaussianBlur(7))
    img = Image.alpha_composite(img, golge)
    return Image.alpha_composite(img, kat)


# ------------------------------------------------------------ kareleri işle + kodla
kareler = int(SURE * FPS)
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920",
                       "-r", str(FPS), "-i", "-", "-i", f"{O}/miks.wav", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                       f"{O}/ornek_5sn.mp4"], stdin=subprocess.PIPE)
for f in range(kareler):
    im = Image.open(f"{O}/kare/{f:05d}.png").convert("RGB").resize((1080, 1920), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(2, 60, 2)).convert("RGBA")
    # ince film greni
    gren = (np.random.default_rng(f).normal(0, 4, (1920, 1080, 1))).astype(np.int16)
    arr = np.clip(np.asarray(yazi(im, f / FPS).convert("RGB")).astype(np.int16) + gren, 0, 255).astype(np.uint8)
    ff.stdin.write(arr.tobytes())
ff.stdin.close()
ff.wait()
print("OK", ff.returncode)
