"""Hangi oyunun klipleri yapılıyor? (config.yaml -> oyun:)  İleride başka oyuna geçmek için tek yer.

Örnek başka oyun:
  oyun:
    ad: "Minecraft"            # Twitch/Kick'teki kategori adı
    kisa: "Minecraft"          # yazılarda geçen kısa ad
    arama: "Minecraft"         # YouTube canlı arama kelimesi
    etiket: "#minecraft"
    eslesme: "minecraft"       # yayın başlığında/kategoride aranacak (regex)
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Oyun:
    ad: str = "Grand Theft Auto VI"
    kisa: str = "GTA 6"
    arama: str = "GTA 6"
    etiket: str = "#gta6"
    eslesme: str = r"gta\s*-?\s*(6|vi)\b|grand theft auto\s*(6|vi)\b"

    @property
    def regex(self) -> re.Pattern:
        return re.compile(self.eslesme, re.I)


OYUN = Oyun()


def ayarla(cfg: dict) -> Oyun:
    o = cfg.get("oyun") or {}
    OYUN.ad = o.get("ad", OYUN.ad)
    OYUN.kisa = o.get("kisa", OYUN.kisa)
    OYUN.arama = o.get("arama", OYUN.kisa if "kisa" in o else OYUN.arama)
    OYUN.etiket = o.get("etiket", OYUN.etiket)
    if "eslesme" in o:
        OYUN.eslesme = o["eslesme"]
    elif "ad" in o:   # oyun değiştiyse adından basit bir eşleşme üret
        kelimeler = {re.escape(x.lower()) for x in (OYUN.ad, OYUN.kisa) if x}
        OYUN.eslesme = "|".join(sorted(kelimeler))
    return OYUN


SOHBET = ("just chatting", "irl", "talk shows", "podcast", "music", "asmr", "art", "pools", "sohbet", "special events")


def yayin_oyunu(kategori: str) -> dict:
    """Yayının kategorisine göre yazılarda geçecek ad ve etiket. Kategori bilinmiyorsa ya da GTA 6 ise eski hâli.
    {"kisa": "Minecraft" | "" (sohbet yayını), "etiket": "#minecraft", "ana": True (asıl oyun mu)}"""
    k = " ".join(str(kategori or "").split())
    if not k or OYUN.regex.search(k):
        return {"kisa": OYUN.kisa, "etiket": OYUN.etiket, "ana": True}
    if k.lower() in SOHBET:
        return {"kisa": "", "etiket": "#streamclips", "ana": False}
    kisa = k if len(k) <= 26 else k[:26].rsplit(" ", 1)[0]
    etiket = "#" + re.sub(r"[^\w]", "", kisa.lower())
    return {"kisa": kisa, "etiket": etiket if len(etiket) > 2 else "#gaming", "ana": False}


# /oyun komutunda kısa adlar -> Twitch'teki tam kategori adı ("*" = oyun fark etmez, en çok izlenen bütün yayınlar)
TAKMA_AD = {
    "hepsi": "*", "all": "*", "*": "*", "herşey": "*", "hersey": "*",
    "gta6": "Grand Theft Auto VI", "gta 6": "Grand Theft Auto VI", "gtavi": "Grand Theft Auto VI",
    "gta": "Grand Theft Auto VI", "gta5": "Grand Theft Auto V", "gta 5": "Grand Theft Auto V",
    "gtarp": "Grand Theft Auto V", "gta rp": "Grand Theft Auto V",
    "lol": "League of Legends", "league": "League of Legends", "league of legends": "League of Legends",
    "valo": "VALORANT", "valorant": "VALORANT", "cs": "Counter-Strike", "cs2": "Counter-Strike",
    "csgo": "Counter-Strike", "counter strike": "Counter-Strike", "counter-strike": "Counter-Strike",
    "mc": "Minecraft", "minecraft": "Minecraft", "fortnite": "Fortnite", "fn": "Fortnite",
    "sohbet": "Just Chatting", "just chatting": "Just Chatting", "chat": "Just Chatting", "irl": "IRL",
    "pubg": "PUBG: BATTLEGROUNDS", "apex": "Apex Legends", "rust": "Rust", "dota": "Dota 2", "dota2": "Dota 2",
    "warzone": "Call of Duty: Warzone", "cod": "Call of Duty: Warzone", "fifa": "EA Sports FC 26",
    "fc": "EA Sports FC 26", "eafc": "EA Sports FC 26", "roblox": "Roblox", "slots": "Slots & Casino",
    "kumar": "Slots & Casino", "tft": "Teamfight Tactics", "overwatch": "Overwatch 2", "ow": "Overwatch 2",
    "rocket league": "Rocket League", "rl": "Rocket League", "marvel rivals": "Marvel Rivals",
    "deadlock": "Deadlock", "tarkov": "Escape from Tarkov", "metin2": "Metin2", "metin": "Metin2",
}
# Kick'te kategori adresi Twitch adından farklı olanlar
KICK_SLUG = {"Counter-Strike": "counter-strike-2", "PUBG: BATTLEGROUNDS": "pubg-battlegrounds",
             "Slots & Casino": "slots", "Call of Duty: Warzone": "call-of-duty-warzone", "IRL": "irl"}


def oyun_coz(metin: str) -> list[str]:
    """'/oyun gta6, lol valorant' -> ['Grand Theft Auto VI', 'League of Legends', 'VALORANT']. Bilinmeyen ad
    olduğu gibi (baş harfleri büyük) alınır. 'hepsi' -> ['*']."""
    metin = " ".join(str(metin or "").replace("+", ",").split())
    out: list[str] = []
    parcalar = [p.strip() for p in metin.split(",")] if "," in metin else []
    if not parcalar:   # virgül yoksa: önce bütün metin bilinen bir ad mı, değilse kelime kelime
        tam = TAKMA_AD.get(metin.lower())
        parcalar = [metin] if (tam or " " not in metin) else (
            metin.split() if all(w.lower() in TAKMA_AD for w in metin.split()) else [metin])
    for p in parcalar:
        if not p:
            continue
        ad = TAKMA_AD.get(p.lower()) or (p if any(c.isupper() for c in p) else p.title())
        if ad == "*":
            return ["*"]
        if ad not in out:
            out.append(ad)
    return out
