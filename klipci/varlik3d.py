"""Gerçek 3D eşyalar (Poly Haven, CC0 — ücretsiz, ticari kullanım serbest).

Mekânlar düz durmasın diye her mekâna koltuk, bitki, ağaç, sandık, varil gibi eşyalar konur. Modeller ilk
kullanımda bir kez indirilir (glTF, 1k doku) ve <proje>/varlik3d/ klasöründe saklanır; sonra internet gerekmez.
İndirme olmazsa (internet yok) sahne yine çizilir, sadece bu eşyalar eksik olur."""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

log = logging.getLogger(__name__)

EN_BUYUK_MB = 40                     # bundan büyük model indirilmez (bilgisayar dolmasın, çizim yavaşlamasın)
KLASOR = Path(__file__).resolve().parent.parent / "varlik3d"
API = "https://api.polyhaven.com/files/{}"
_KILIT = threading.Lock()

# mekân -> [(model, x, y, z, yükseklik_m, dönüş_z_radyan)]. Karakterler y=0'da, x -1.6..1.6 arasında durur;
# iç mekânların arka duvarı y=3'te. Eşyalar karakterlerin arkasına ve yanlarına konur (önlerini kapatmaz).
YERLESIM: dict[str, list[tuple]] = {
    "ofis": [("potted_plant_01", -2.7, 2.3, 0, 1.3, 0), ("modern_arm_chair_01", -3.5, 1.2, 0, 0.95, 0.5),
             ("classic_laptop", -1.6, 1.55, 0.78, 0.25, 3.14), ("office_notepads", -2.3, 1.5, 0.78, 0.05, 0.3),
             ("CoffeeCart_01", 4.0, 2.3, 0, 1.0, 0), ("WetFloorSign_01", 2.6, 0.9, 0, 0.65, 0.6),
             ("potted_plant_02", 1.0, 2.5, 0, 1.0, 0)],
    "ev": [("ArmChair_01", -3.4, 1.3, 0, 1.0, 0.6), ("ClassicConsole_01", 4.1, 2.5, 0, 0.8, 0),
           ("Television_01", 4.1, 2.5, 0.8, 0.55, 0), ("Ottoman_01", -1.9, 1.1, 0, 0.45, 0),
           ("potted_plant_02", -1.3, 2.5, 0, 1.1, 0), ("alarm_clock_01", 4.6, 2.45, 0.8, 0.15, 0)],
    "kafe": [("bar_chair_round_01", -3.6, 1.2, 0, 0.8, 0), ("bar_chair_round_01", -1.9, 1.2, 0, 0.8, 0.4),
             ("CashRegister_01", -1.2, 1.95, 1.15, 0.3, 3.14), ("potted_plant_04", 0.6, 2.5, 0, 0.9, 0),
             ("CoffeeCart_01", 5.2, 2.2, 0, 1.0, 0)],
    "okul": [("SchoolDesk_01", -3.2, 1.1, 0, 0.8, 0), ("SchoolDesk_01", 3.2, 1.1, 0, 0.8, 0),
             ("SchoolChair_01", -3.2, 0.5, 0, 0.85, 3.14), ("potted_plant_01", 5.2, 2.4, 0, 1.2, 0),
             ("book_encyclopedia_set_01", 3.0, 1.1, 0.8, 0.25, 0)],
    "banka": [("potted_plant_02", -3.6, 2.2, 0, 1.3, 0), ("WetFloorSign_01", 3.2, 1.0, 0, 0.65, 0.5),
              ("ArmChair_01", -5.2, 1.4, 0, 1.0, 0.5)],
    "hastane": [("potted_plant_01", -2.7, 2.4, 0, 1.2, 0), ("medical_box", 1.4, 1.8, 0.7, 0.25, 0.3),
                ("WetFloorSign_01", -3.6, 1.0, 0, 0.65, 0.4)],
    "sokak": [("metal_trash_can", 2.6, 1.4, 0, 0.9, 0), ("utility_box_01", -3.0, 2.6, 0, 1.2, 0),
              ("cardboard_box_01", -2.3, 1.5, 0, 0.45, 0.3), ("concrete_road_barrier", 4.6, -1.3, 0, 0.8, 0),
              ("potted_plant_02", 3.4, 2.6, 0.14, 1.1, 0)],
    "otobus": [("metal_trash_can", 4.2, 1.2, 0, 0.9, 0), ("utility_box_01", -4.0, 2.4, 0, 1.2, 0)],
    # ağaçlar bizim çizgi film ağaçları (Poly Haven ağaçları 100 MB - 1 GB, çok ağır)
    "park": [("shrub_03", 4.4, 3.6, 0, 1.2, 0.8), ("shrub_01", -2.2, 2.3, 0, 0.9, 0), ("shrub_02", 2.3, 2.7, 0, 1.0, 0.5),
             ("boulder_01", 3.4, 1.1, 0, 0.6, 0.3), ("wooden_picnic_table", -3.6, 1.4, 0, 0.8, 0.3),
             ("tree_stump_01", 1.6, 3.4, 0, 0.5, 0)],
    "siper": [("wooden_crate_01", -2.4, 1.0, 0, 0.6, 0.3), ("wooden_barrels_01", 2.5, 1.4, 0, 1.0, 0),
              ("ammo_box", 1.9, 0.8, 0, 0.25, 0.4), ("old_military_crate", 3.4, 0.9, 0, 0.5, 0.2),
              ("dead_tree_trunk", -4.0, 4.0, 0, 2.5, 0)],
    "orman": [("shrub_01", -3.2, 2.4, 0, 1.0, 0.2), ("shrub_02", 3.6, 2.9, 0, 1.1, 0.6), ("boulder_01", 2.4, 1.3, 0, 0.7, 0.4),
              ("tree_stump_01", -2.0, 3.6, 0, 0.5, 0.3),
              ("shrub_03", -5.0, 4.5, 0, 1.3, 0)],
    "havaalani": [("concrete_road_barrier", -3.5, 1.5, 0, 0.8, 0.2), ("WetFloorSign_01", 3.0, 1.0, 0, 0.65, 0.4)],
}


def _indir_bir(mid: str) -> Path | None:
    import httpx
    hedef = KLASOR / mid
    isaret = hedef / ".tamam"
    if isaret.exists():
        bul = sorted(hedef.glob("*.gltf"))
        return bul[0] if bul else None
    try:
        with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": "klipci-3d"}) as c:
            dosyalar = c.get(API.format(mid)).json()
            g = ((dosyalar.get("gltf") or {}).get("1k") or {}).get("gltf") or {}
            if not g.get("url"):
                return None
            boy = int(g.get("size") or 0) + sum(int(x.get("size") or 0) for x in (g.get("include") or {}).values())
            if boy > EN_BUYUK_MB * 1_000_000:
                log.info("3D eşya çok büyük, atlandı (%s: %d MB)", mid, boy // 1_000_000)
                return None
            hedef.mkdir(parents=True, exist_ok=True)
            gltf = hedef / Path(g["url"]).name
            gltf.write_bytes(c.get(g["url"]).content)
            for yol, bilgi in (g.get("include") or {}).items():
                p = (hedef / yol).resolve()
                if hedef.resolve() not in p.parents:      # klasör dışına yazma
                    continue
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(c.get(bilgi["url"]).content)
        isaret.write_text("1")
        return gltf
    except Exception as e:  # noqa: BLE001
        log.info("3D eşya indirilemedi (%s): %r", mid, e)
        return None


def hazirla(yerler: list[str]) -> dict:
    """Bu mekânlarda kullanılan modelleri indir (önbellekte yoksa). Döner: {model: gltf_yolu}."""
    out: dict[str, str] = {}
    modeller = []
    for y in yerler:
        for m in YERLESIM.get(y, []):
            if m[0] not in modeller:
                modeller.append(m[0])
    with _KILIT:
        for mid in modeller:
            p = _indir_bir(mid)
            if p:
                out[mid] = str(p)
    return out


def mekan_adi(yer: str, benzer: dict) -> str:
    yer = (yer or "sokak").lower()
    if yer in YERLESIM:
        return yer
    return next((v for k, v in benzer.items() if k in yer), yer)


if __name__ == "__main__":          # elle: python -m klipci.varlik3d  -> bütün eşyaları indir
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(hazirla(list(YERLESIM)), indent=1))
