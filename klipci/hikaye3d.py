"""Hikaye videolarının 3D görüntüsü: Blender'ı bulur (yoksa ücretsiz sürümünü bir kez indirir), sahne planını
hazırlar ve kareleri arka planda çizdirir. Çizim klipci/blender_sahne.py içinde, Blender'ın kendi Python'unda yapılır.

Blender bulunamaz ya da çizim hata verirse hikaye_kafa eski 2D çizime döner, video yine çıkar.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from .kayit import _PENCERESIZ

log = logging.getLogger(__name__)

KOK = Path(__file__).resolve().parent.parent
BETIK = Path(__file__).resolve().parent / "blender_sahne.py"
YEREL = KOK / "blender"
SURUM_KLASORU = "https://download.blender.org/release/Blender4.2/"     # uzun destekli (LTS) sürüm
# daha yeni uzun destekli sürümler önce denenir (EEVEE daha güzel ışık/gölge); bulunamazsa 4.2
SURUMLER = ("4.5", "4.2")

AYAR = {
    "etkin": True,        # config: "hikaye3d": false -> eski 2D çizim
    "genislik": 720,      # çizim çözünürlüğü (sonra 1080x1920'ye büyütülür)
    "adim": 1,            # her kareyi çiz (30 kare/sn, akıcı); 2 = yarısı (hızlı ama kasık görünür)
    "ornek": 16,          # yumuşatma örneği (fazlası daha temiz, daha yavaş)
    "yol": "",            # config: "blender_yolu": elle kurulmuş blender.exe
    "zaman_asimi": 6 * 3600,
}
# /blender kalite <ad>: çizim kalitesi. Yüksek = daha net, akıcı, temiz ama daha uzun sürer
KALITELER = {
    "dusuk": {"genislik": 540, "adim": 1, "ornek": 8},
    "orta": {"genislik": 720, "adim": 1, "ornek": 16},
    "yuksek": {"genislik": 1080, "adim": 1, "ornek": 12},     # 24/16/12 tam çözünürlükte aynı görünüyor (16'ya göre ort. fark 0.35/255), 12 16'dan ~%22 hızlı
    "ultra": {"genislik": 1080, "adim": 1, "ornek": 64},
}
KALITE_DOSYA = KOK / "blender_kalite.txt"


def kalite_oku() -> str:
    try:
        ad = KALITE_DOSYA.read_text(encoding="utf-8").strip()
    except OSError:
        ad = ""
    return ad if ad in KALITELER or ad == "oto" else "oto"


def oto_kalite(hazir: int) -> str:
    """'oto' kalitede hep YÜKSEK: kalite asla düşmez. Paylaşım saatleri, A ve B dalları önceden çizilen
    25-30 videoluk havuzla dolar (hazır sayısı sadece bilgi için)."""
    ad = "yuksek"
    AYAR.update(KALITELER[ad])
    return ad


def kalite_uygula(ad: str | None = None) -> str:
    """Kaliteyi seç (ad verilirse kaydet) ve AYAR'a uygula. Seçilen adı döndürür."""
    if ad is not None:
        ad = {"düşük": "dusuk", "yüksek": "yuksek", "en": "ultra", "max": "ultra"}.get(ad, ad)
        if ad not in KALITELER and ad != "oto":
            raise ValueError(ad)
        KALITE_DOSYA.write_text(ad, encoding="utf-8")
    ad = kalite_oku()
    AYAR.update(KALITELER["yuksek" if ad == "oto" else ad])
    return ad
_INDIRME_DENENDI = False
# Windows: Blender "normalin altı" öncelikle çalışsın -> yayın kayıtları (ffmpeg) işlemciyi önce alır, kare kaybı olmaz
_DUSUK_ONCELIK = 0x00004000 if os.name == "nt" else 0


def blender_bul() -> list[str] | None:
    """Blender'ı çalıştıracak komutun başı. Önce ayardaki yol, sonra proje içi, PATH, Program Files."""
    if os.environ.get("BLENDER_PY"):            # geliştirme: bpy modülü kurulu bir Python
        return [os.environ["BLENDER_PY"]]
    adaylar = [AYAR.get("yol") or ""]
    exe = "blender.exe" if os.name == "nt" else "blender"
    adaylar += sorted(glob.glob(str(YEREL / "*" / exe)), reverse=True) + [str(YEREL / exe)]
    adaylar.append(shutil.which("blender") or "")
    if os.name == "nt":
        for kok in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
            if kok:
                adaylar += sorted(glob.glob(os.path.join(kok, "Blender Foundation", "Blender*", "blender.exe")),
                                  reverse=True)
    for a in adaylar:
        if a and Path(a).is_file():
            return [a, "-b", "--factory-startup", "--python"]
    return None


def blender_indir(bildir=None, zorla: bool = False) -> bool:
    """Blender'ın taşınabilir (kurulumsuz) Windows sürümünü proje içindeki blender/ klasörüne indir. Ücretsiz."""
    global _INDIRME_DENENDI
    if os.name != "nt" or (_INDIRME_DENENDI and not zorla):
        return False
    _INDIRME_DENENDI = True
    import requests
    try:
        klasor, ad = "", ""
        for sur in SURUMLER:
            klasor = f"https://download.blender.org/release/Blender{sur}/"
            try:
                liste = requests.get(klasor, timeout=30).text
            except Exception:  # noqa: BLE001
                continue
            surumler = sorted({int(m) for m in re.findall(rf"blender-{re.escape(sur)}\.(\d+)-windows-x64\.zip", liste)})
            if surumler:
                ad = f"blender-{sur}.{surumler[-1]}-windows-x64.zip"
                break
        if not ad:
            log.warning("Blender indirme listesi okunamadı")
            return False
        YEREL.mkdir(exist_ok=True)
        zp = YEREL / ad
        log.info("Blender indiriliyor (yaklaşık 350 MB, bir kez): %s", ad)
        if bildir:
            bildir("🎬 3D hikaye için Blender indiriliyor (ücretsiz, ~350 MB, bir kez)...")
        with requests.get(klasor + ad, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(zp.with_suffix(".parca"), "wb") as fh:
                for parca in r.iter_content(1 << 20):
                    fh.write(parca)
        zp.with_suffix(".parca").replace(zp)
        with zipfile.ZipFile(zp) as z:
            z.extractall(YEREL)
        zp.unlink(missing_ok=True)
        log.info("Blender hazır")
        return blender_bul() is not None
    except Exception as e:  # noqa: BLE001
        log.warning("Blender indirilemedi: %r", e)
        return False


def hazir_mi(bildir=None) -> list[str] | None:
    if not AYAR.get("etkin", True):
        return None
    k = blender_bul()
    if k is None:
        try:
            from . import durum
            durum.yaz("🎬 Blender yok: 3D hikaye için indiriliyor (ücretsiz, ~350 MB, bir kez)...")
        except Exception:  # noqa: BLE001
            pass
        if blender_indir(bildir):
            k = blender_bul()
        try:
            from . import durum
            durum.yaz("✅ Blender kuruldu, hikayeler 3D çizilecek" if k else
                      "⚠️ Blender indirilemedi, hikayeler 2D çiziliyor (Telegram'da /blender yaz)")
        except Exception:  # noqa: BLE001
            pass
    return k


def hiz_metni() -> str:
    """Ölçülen çizim hızı: ~40 saniyelik bölüm (30 kare/sn) kaç dakika sürer, günde kaç bölüm çıkar."""
    h = cizim_hizi()
    if not h.get("sn_kare"):
        return "Çizim hızı: henüz ölçülmedi (ilk 3D videodan sonra burada yazar)\n"
    dk = h["sn_kare"] * 40 * 30 / 60
    return (f"Ölçülen hız: {h['sn_kare']:.2f} sn/kare ({h.get('genislik')} piksel) → 40 saniyelik bölüm ≈ {dk:.0f} dk, "
            f"günde ≈ {int(24 * 60 / max(1, dk))} bölüm\n"
            + (f"Ekran kartı: {h['kart']}" + (" ⚠️ tümleşik grafik, çok yavaş" if tumlesik_mi(h["kart"]) else "") + "\n"
               if h.get("kart") else ""))


def durum_metni() -> str:
    """Telegram /blender: Blender kurulu mu, nerede, 3D açık mı."""
    if not AYAR.get("etkin", True):
        return "🎬 3D hikaye KAPALI (config: hikaye3d: false). Hikayeler 2D çiziliyor."
    k = blender_bul()
    if k:
        yol = k[0]
        sur = re.search(r"(\d\.\d+)", str(Path(yol).parent.name) + " " + yol)
        return (f"✅ Blender kurulu{' (sürüm ' + sur.group(1) + ')' if sur else ''}, hikayeler 3D çiziliyor.\nYer: {yol}\n"
                f"Kalite: {kalite_oku().upper()} — {AYAR.get('genislik')} piksel, "
                f"{'her kare' if int(AYAR.get('adim', 1)) == 1 else 'her ' + str(AYAR.get('adim')) + ' karede bir'}, "
                f"yumuşatma {AYAR.get('ornek')}\n" + hiz_metni() +
                "Değiştirmek için: /blender kalite dusuk | orta | yuksek | ultra\n"
                "En yeni Blender'ı indirmek için: /blender guncelle")
    return ("❌ Blender bulunamadı: hikayeler eski 2D çizimle yapılıyor.\n"
            "Bot bir sonraki hikaye videosunda kendisi indirmeyi dener (~350 MB). Olmazsa: blender.org/download "
            "adresinden Blender 4.5 LTS'yi kur, bot Program Files içinde kendisi bulur.")


JEST_SOZ = {
    "gogus": {"ben", "benim", "bana", "beni", "bende", "i", "me", "my", "mine", "i'm"},
    "isaret": {"sen", "sana", "seni", "senin", "sizi", "siz", "you", "your", "you're", "o", "onu", "him", "her", "they"},
    "sayma": {"para", "lira", "milyon", "bin", "dolar", "money", "million", "thousand", "dollars", "₺", "$"},
    "hayir": {"hayır", "asla", "yok", "değil", "olmaz", "no", "never", "not", "nothing"},
    "evet": {"evet", "tamam", "peki", "yes", "okay", "sure"},
    "omuz": {"kimse", "neden", "nasıl", "belki", "nobody", "why", "how", "maybe"},
}


def jest_ipuclari(kel: list) -> list:
    """Söylenen sözlere göre el-kol hareketi ipuçları: [[zaman, jest], ...] (her jest en az 1,2 sn sürer)."""
    out: list = []
    for kb, _ke, k in kel:
        ham = str(k).lower()
        w = ham.strip(".,!?…;:\"'()")
        jest = next((j for j, soz in JEST_SOZ.items() if w in soz), None)
        if ham.endswith("?"):
            jest = jest or "omuz"
        elif ham.endswith("!"):
            jest = "vurgu"
        if jest and (not out or kb - out[-1][0] > 1.2):
            out.append([round(kb, 3), jest])
    return out


def plan_yap(h: dict, b: dict, sahne_bas: list, kart_bas: float, sure: float, cekimler: list, kelimeler: list,
             fps: int) -> dict:
    """hikaye_kafa'nın zamanlamasından Blender planı: sahneler, kamera çekimleri, kimin ağzı ne zaman açık."""
    son = len(b["sahneler"]) - 1
    sahneler = []
    for i, sh in enumerate(b["sahneler"]):
        bas = sahne_bas[i]
        bit = sahne_bas[i + 1] if i < son else sure
        kisiler = sh.get("kisiler", [])
        konusan = sh.get("konusan") or (kisiler[0]["id"] if len(kisiler) == 1 else None)
        agiz = {}
        kel_i = [(kb, ke, k) for kb, ke, k, j in kelimeler if j == i]
        if konusan:
            agiz[konusan] = [[kb, ke] for kb, ke, _k in kel_i]
        # anlatıcı okurken de biri oynasın: adı geçen (yoksa ilk) karakter anlatılanı beden diliyle gösterir
        oyuncu = konusan
        if not oyuncu and kisiler:
            metin = " ".join(k for _a, _b, k in kel_i).lower()
            kar = h.get("karakterler") or {}

            def _adlar(kid):
                t = kar.get(kid) or {}
                return [x.lower() for x in (kid.split("_")[0], t.get("ad_tr"), t.get("ad_en")) if x]
            oyuncu = next((k["id"] for k in kisiler if any(a in metin for a in _adlar(k["id"]))), kisiler[0]["id"])
        anlatim = {} if konusan or not oyuncu else {oyuncu: [[kb, ke] for kb, ke, _k in kel_i]}
        sahneler.append({"yer": sh.get("yer", "sokak"), "bas": bas, "bit": bit, "kisiler": kisiler,
                         "konusan": konusan, "nesne": sh.get("nesne"), "agiz": agiz, "anlatim": anlatim,
                         "duygu": sh.get("duygu", "normal"), "hareket": sh.get("hareket"), "hava": sh.get("hava"),
                         "hayvan": sh.get("hayvan"),
                         "jestler": {oyuncu: jest_ipuclari(kel_i)} if oyuncu else {}})
    cek = [{"bas": c[0], "sahne": c[1], "mod": c[2], "odak": c[3]} for c in cekimler]
    if cek:     # soru kartında son sahnenin yakını
        cek.append({"bas": kart_bas, "sahne": son, "mod": "yakin", "odak": cek[-1]["odak"]})
    gen = int(AYAR.get("genislik", 720)) // 2 * 2
    n = int(sure * fps)
    adim = max(1, int(AYAR.get("adim", 1)))
    return {"w": gen, "h": int(gen * 16 / 9) // 2 * 2, "fps": fps, "ornek": int(AYAR.get("ornek", 16)),
            "gorunum": AYAR.get("gorunum", "sinema"),
            "karakterler": h["karakterler"], "sahneler": sahneler, "cekimler": cek,
            "kare_sayisi": n, "kareler": list(range(0, n, adim))}


def gpu_tercihi(exe: str) -> None:
    """Windows'ta Blender'ı güçlü ekran kartıyla (NVIDIA) çalıştır: dizüstünde Windows çoğu zaman tümleşik
    (Intel/AMD) grafiği seçer, çizim kat kat yavaşlar. Ayarlar > Ekran > Grafik > 'Yüksek performans' ile aynı ayar."""
    if os.name != "nt" or not exe.lower().endswith("blender.exe"):
        return
    try:
        import winreg
        yol = r"Software\Microsoft\DirectX\UserGpuPreferences"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, yol) as k:
            try:
                if "GpuPreference=2" in winreg.QueryValueEx(k, exe)[0]:
                    return
            except OSError:
                pass
            winreg.SetValueEx(k, exe, 0, winreg.REG_SZ, "GpuPreference=2;")
            log.info("Blender için yüksek performanslı ekran kartı seçildi")
    except Exception as e:  # noqa: BLE001
        log.debug("GPU tercihi yazılamadı: %r", e)


KART: dict = {"ad": "", "uyarildi": False}     # Blender'ın çizdiği ekran kartı (ilk karede öğrenilir)


def tumlesik_mi(ad: str) -> bool:
    """Ekran kartı adı tümleşik (işlemcideki) grafik ya da yazılım çizimi mi? NVIDIA/ayrık kart değilse True."""
    a = (ad or "").lower()
    if not a or "bilinmiyor" in a or "nvidia" in a or "geforce" in a or "rtx" in a:
        return False
    if any(x in a for x in ("llvmpipe", "softpipe", "microsoft basic", "swiftshader", "software")):
        return True
    if "intel" in a:
        return "arc a" not in a          # Intel Arc A-serisi ayrık kart
    if "radeon" in a or "amd" in a:
        return not re.search(r"\brx\s?\d", a)      # RX 6600 vb. ayrık, "Radeon(TM) Graphics" tümleşik
    return False


def kart_bildir(ad: str) -> None:
    """Blender'ın bildirdiği ekran kartını kaydet; tümleşik grafikse bir kez uyar (çizim kat kat yavaşlar)."""
    ad = " ".join((ad or "").split())[:120]
    KART["ad"] = ad
    if tumlesik_mi(ad):
        if not KART["uyarildi"]:
            KART["uyarildi"] = True
            log.warning("Hikaye çizimi güçlü ekran kartında değil, tümleşik grafikte yapılıyor (%s): çok yavaş olur. "
                        "Windows Ayarlar > Sistem > Ekran > Grafik'te blender.exe için 'Yüksek performans' seç, "
                        "NVIDIA Denetim Masası'nda da 'Yüksek performanslı NVIDIA işlemci' seçili olsun ve "
                        "dizüstü şarja takılı kalsın", ad)
    else:
        log.info("3D çizim ekran kartı: %s", ad)


HIZ_DOSYA = Path("hikaye_gorsel") / "cizim_hizi.json"
ONBELLEK = Path("hikaye_gorsel") / "cizim_onbellek"
SON_CIZIM: dict = {}     # son başarılı 3D çizim: {"sn", "kare", "cizilen"} (videonun toplam süresinden ayrı görünsün)
ILERLEME: dict = {}      # şu an çizilen bölüm: {"yapilan", "toplam", "bas", "ilk"} (/durum ve siyah pencere)


def _sure_yazi(sn: float) -> str:
    dk = max(1, int(sn // 60))
    return f"{dk // 60} sa {dk % 60} dk" if dk >= 60 else f"{dk} dk"


def ilerleme_metni() -> str:
    """'🎬 Hikaye çiziliyor: 240/900 kare (%26), kalan yaklaşık 2 sa 10 dk' (çizim yoksa boş)."""
    d = dict(ILERLEME)
    if not d or not d.get("toplam"):
        return ""
    yap, top = int(d.get("yapilan", 0)), int(d["toplam"])
    yeni = yap - int(d.get("ilk", 0))
    gecen = time.time() - float(d.get("bas", time.time()))
    metin = f"🎬 Hikaye çiziliyor: {yap}/{top} kare (%{100 * yap // max(1, top)})"
    if yeni >= 10 and gecen > 60:
        metin += f", kalan yaklaşık {_sure_yazi((top - yap) * gecen / yeni)}"
    return metin


def onbellek_klasoru(plan: dict) -> Path:
    """Bu planın kareleri için kalıcı klasör. Program yeniden başlarsa (güncelleme, çökme, bilgisayar kapanması)
    aynı bölüm aynı planla tekrar çizilirken önceden çizilmiş kareler atlanır: saatlerce süren çizim baştan başlamaz.
    Anahtar plan + program sürümü: yeni sürümde eski kareler karışmaz."""
    import hashlib
    try:
        from . import SURUM
    except Exception:  # noqa: BLE001
        SURUM = ""
    veri = json.dumps({k: v for k, v in plan.items() if k not in ("varliklar", "yerlesim", "devam")},
                      sort_keys=True, ensure_ascii=False, default=str) + "|" + str(SURUM)
    klasor = ONBELLEK / hashlib.sha1(veri.encode("utf-8")).hexdigest()[:16]
    onbellek_temizle(klasor)
    return klasor


def onbellek_temizle(tut: Path | None = None, en_cok: int = 2, gun: float = 3.0) -> None:
    """Eski yarım çizimleri sil: en yeni birkaçı kalır, birkaç günden eskiler gider (disk dolmasın)."""
    try:
        if not ONBELLEK.is_dir():
            return
        digerleri = sorted((d for d in ONBELLEK.iterdir() if d.is_dir() and (tut is None or d.resolve() != Path(tut).resolve())),
                           key=lambda d: d.stat().st_mtime, reverse=True)
        simdi = time.time()
        for i, d in enumerate(digerleri):
            if i >= en_cok or simdi - d.stat().st_mtime > gun * 86400:
                shutil.rmtree(d, ignore_errors=True)
    except Exception as e:  # noqa: BLE001
        log.debug("çizim önbelleği temizlenemedi: %r", e)


def saglam_jpg(yol: Path) -> bool:
    """Kare dosyası tam yazılmış mı (yarıda kesilen çizim bozuk dosya bırakabilir)."""
    try:
        if yol.stat().st_size < 2000:
            return False
        with open(yol, "rb") as fh:
            if fh.read(2) != b"\xff\xd8":
                return False
            fh.seek(-2, os.SEEK_END)
            return fh.read(2) == b"\xff\xd9"
    except OSError:
        return False


def cizim_hizi() -> dict:
    """Son çizimlerin ölçülen hızı: {'sn_kare': .., 'genislik': .., 'ornek': .., 'zaman': ..} (yoksa {})."""
    try:
        return json.loads(HIZ_DOSYA.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def ciz(plan: dict, klasor: Path, komut: list[str] | None = None) -> bool:
    """Kareleri klasor/00000.jpg ... olarak çizdir. Başarılıysa True."""
    komut = komut or blender_bul()
    if not komut:
        return False
    gpu_tercihi(komut[0])
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    if AYAR.get("esyalar", True) and "varliklar" not in plan:   # mekânlara gerçek 3D eşyalar (ilk sefer indirilir)
        try:
            from . import varlik3d
            plan["varliklar"] = varlik3d.hazirla(list(varlik3d.YERLESIM))
            plan["yerlesim"] = varlik3d.YERLESIM
        except Exception as e:  # noqa: BLE001
            log.info("3D eşyalar hazırlanamadı (eşyasız devam): %r", e)
    SON_CIZIM.clear()
    hazir = 0
    for f in plan["kareler"]:          # yarıda kalmış çizim: sağlam kareler kalır, bozuk olan silinir
        yol = klasor / f"{f:05d}.jpg"
        if yol.exists():
            if saglam_jpg(yol):
                hazir += 1
            else:
                yol.unlink(missing_ok=True)
    plan["devam"] = hazir > 0
    if hazir:
        log.info("3D çizim kaldığı yerden devam ediyor: %d/%d kare önceden çizilmişti", hazir, len(plan["kareler"]))
    pj = klasor / "plan.json"
    pj.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    tam = komut + [str(BETIK), "--", str(pj), str(klasor)] if len(komut) > 1 else komut + [str(BETIK), str(pj), str(klasor)]
    bas = time.time()
    log.info("3D çizim başladı: %d kare (%dx%d)", len(plan["kareler"]), plan["w"], plan["h"])
    son_satirlar: list[str] = []
    try:
        p = subprocess.Popen(tam, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                             errors="replace", creationflags=_PENCERESIZ | _DUSUK_ONCELIK)
        son_ses = [time.time()]
        donmus = [False]

        def _bekci():      # Blender hiç yazı yazmadan takılırsa (sürücü donması vb.) bölüm sonsuza kadar beklemesin
            while p.poll() is None:
                time.sleep(5)
                if time.time() - son_ses[0] > float(AYAR.get("sessiz_sinir", 2400)):
                    donmus[0] = True
                    try:
                        p.kill()
                    except Exception:  # noqa: BLE001
                        pass
                    return
        import threading
        threading.Thread(target=_bekci, daemon=True).start()
        ILERLEME.clear()
        ILERLEME.update(yapilan=hazir, toplam=len(plan["kareler"]), bas=time.time(), ilk=hazir)
        konsol_son = [time.time()]
        for satir in p.stdout:
            son_ses[0] = time.time()
            satir = satir.rstrip()
            if satir.startswith("ILERLEME"):
                log.info("3D çizim %s", satir[9:])
                m = re.match(r"ILERLEME (\d+)/(\d+)", satir)
                if m:
                    ILERLEME["yapilan"] = int(m.group(1))
                    if int(m.group(1)) <= hazir + 1:       # atlanan hazır kareler: süre yeni çizilenlerden ölçülsün
                        ILERLEME["bas"] = time.time()
                if time.time() - konsol_son[0] > 900:      # siyah pencerede 15 dakikada bir: bot durdu sanılmasın
                    konsol_son[0] = time.time()
                    try:
                        from . import durum
                        durum.yaz(ilerleme_metni())
                    except Exception:  # noqa: BLE001
                        pass
            elif satir.startswith("EKRAN_KARTI"):
                kart_bildir(satir[11:].strip())
            elif satir and not satir.startswith(("Fra:", "Saved:", " Time:")):
                son_satirlar = (son_satirlar + [satir])[-15:]
            if time.time() - bas > max(AYAR.get("zaman_asimi", 10800), 15 * len(plan["kareler"])):   # uzun bölüm kesilmesin
                p.kill()
                log.warning("3D çizim çok uzun sürdü, durduruldu")
                return False
        p.wait()
        ILERLEME.clear()
        if donmus[0]:
            log.warning("3D çizim %d dakikadır ilerlemiyordu, durduruldu (sonra kaldığı yerden devam eder)",
                        int(float(AYAR.get("sessiz_sinir", 2400)) // 60))
            return False
    except Exception as e:  # noqa: BLE001
        ILERLEME.clear()
        log.warning("Blender çalıştırılamadı: %r", e)
        return False
    eksik = [f for f in plan["kareler"] if not (klasor / f"{f:05d}.jpg").exists()]
    if p.returncode != 0 or eksik:
        log.warning("3D çizim başarısız (kod %s, eksik %d kare): %s", p.returncode, len(eksik), " | ".join(son_satirlar[-6:]))
        return False
    sure = time.time() - bas
    cizilen = max(1, len(plan["kareler"]) - hazir)          # kaldığı yerden devamda yalnız yeni çizilenler sayılır
    SON_CIZIM.update(sn=round(sure, 1), kare=len(plan["kareler"]), cizilen=cizilen)    # /kontrol: süre nereye gidiyor
    log.info("3D çizim bitti: %.0f sn (%.2f sn/kare)", sure, sure / cizilen)
    if cizilen < 30:
        return True             # çok az kare: hız ölçümü yanıltır, eski ölçüm kalsın
    try:      # ölçülen hız: /blender durumunda ve günlük video kapasitesi hesabında kullanılır
        HIZ_DOSYA.parent.mkdir(parents=True, exist_ok=True)
        HIZ_DOSYA.write_text(json.dumps({"sn_kare": round(sure / cizilen, 3), "genislik": plan["w"], "kart": KART["ad"],
                                         "ornek": plan.get("ornek"), "kare": cizilen,
                                         "zaman": int(time.time())}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return True


_LUT = None


def renk_ayari(img):
    """Sinema tadında renk: hafif S eğrisi (kontrast), daha canlı renk, gölgeler hafif soğuk, ışıklar sıcak."""
    import cv2
    import numpy as np
    global _LUT
    if _LUT is None:
        x = np.arange(256, dtype=np.float32) / 255.0
        s = x + 0.45 * (x - 0.5) * (1 - np.abs(2 * x - 1))      # S eğrisi (sinema kontrastı)
        s = np.clip(s, 0, 1)
        tablo = []
        for kanal, sicak in ((0, -0.04), (1, -0.005), (2, 0.045)):    # B, G, R: gölge soğuk, ışık sıcak
            t = np.clip(s + sicak * x - (sicak * 0.5) * (1 - x), 0, 1)
            tablo.append((t * 255).astype(np.uint8))
        _LUT = np.stack(tablo, 1).reshape(256, 1, 3)
    img = cv2.LUT(img, _LUT)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hsv[:, :, 1] = cv2.convertScaleAbs(hsv[:, :, 1], alpha=float(AYAR.get("doygunluk", 0.95)))   # film: biraz sönük
    img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    v = AYAR.get("vinyet", 0.28)                     # kenarlar hafif karanlık: göz ortaya gider
    if v:
        h, w = img.shape[:2]
        anahtar = (h, w, v)
        if _VINYET.get("k") != anahtar:
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / np.sqrt(2)
            _VINYET["k"], _VINYET["m"] = anahtar, (1 - v * np.clip(r, 0, 1) ** 2.2)[..., None]
        img = (img.astype(np.float32) * _VINYET["m"]).astype(np.uint8)
    return img


_VINYET: dict = {}


_EGRI = None


def sinema_rengi(img):
    """Sinema karesine son dokunuş: hafif S eğrisi (daha canlı kontrast, beyazlar temiz), doygunluk ve
    lambalarda/parlak yerlerde yumuşak ışıma. Ucuz: kare başına birkaç cv2 işlemi."""
    import cv2
    import numpy as np
    global _EGRI
    if _EGRI is None:
        x = np.arange(256, dtype=np.float32) / 255
        s_ = x * x * (3 - 2 * x)
        e = np.clip((0.72 * x + 0.28 * s_) * 1.05 - 0.01, 0, 1)
        g = np.clip((x - 0.04) / 0.3, 0, 1)
        g = g * g * (3 - 2 * g)
        y = (1 - g) * x * 1.04 + g * e          # koyular ezilmesin (siyah takımın kıvrımları seçilsin)
        _EGRI = (y * 255).astype(np.uint8)
    h, w = img.shape[:2]
    kucuk = cv2.resize(img, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    lum = cv2.cvtColor(kucuk, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    maske = np.clip((lum - 0.7) / 0.3, 0, 1)[:, :, None]
    isima = cv2.GaussianBlur(kucuk.astype(np.float32) * maske, (0, 0), max(2.0, w / 160))
    isima = cv2.resize(isima, (w, h), interpolation=cv2.INTER_LINEAR)
    out = cv2.LUT(img, _EGRI)
    hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (1.18 - 0.1 * hsv[:, :, 1] / 255), 0, 255)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
    out = out + 0.45 * isima * (1 - out / 340)
    return np.clip(out, 0, 255).astype(np.uint8)


class Kareler:
    """Çizilmiş karelerden istenen zamandakini (W x H boyutunda) verir; atlanan kareler için en yakın öncekini."""

    def __init__(self, klasor: Path, plan: dict, W: int, H: int):
        self.klasor, self.W, self.H = Path(klasor), W, H
        self.liste = plan["kareler"]
        self.sinema = plan.get("gorunum") == "sinema"      # sinema: renk ve karartma Blender'da yapıldı
        self._son = (-1, None)

    def al(self, f: int):
        import bisect
        import cv2
        i = max(0, bisect.bisect_right(self.liste, f) - 1)
        k = self.liste[i]
        if self._son[0] != k:
            img = cv2.imread(str(self.klasor / f"{k:05d}.jpg"))
            if img.shape[1] != self.W:
                img = cv2.resize(img, (self.W, self.H), interpolation=cv2.INTER_CUBIC)
            self._son = (k, sinema_rengi(img) if self.sinema else renk_ayari(img))
        return self._son[1].copy()


if __name__ == "__main__":
    print(blender_bul() or "Blender bulunamadı", file=sys.stderr)
