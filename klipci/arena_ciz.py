"""ARENA çizim + video: karakter görselleri (sevimli büyük kafalar / renkli toplar), silahlar, efektler, üst panel,
POWER UP / TIME STOP / WINNER yazıları, ses, video birleştirme, katalog resimleri."""
from __future__ import annotations

import asyncio
import logging
import math
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import arena as ar
from .kayit import _PENCERESIZ, arac
from .merge import FPS, H, W, _tts

log = logging.getLogger("arena")
AX0, AY0, AS = ar.AX0, ar.AY0, ar.AS

TEN = [(200, 225, 250), (160, 200, 240), (120, 165, 220), (90, 130, 185), (55, 85, 130), (170, 120, 60),
       (150, 150, 150), (50, 60, 200), (205, 225, 230)]   # BGR (5: mavi orman, 6: taş, 7: ejder kırmızı, 8: sargı)


# ================================================================ yazı (PIL ile güzel kalın font)
@lru_cache(maxsize=16)
def _font(boy: int):
    from PIL import ImageFont
    for ad in ("ariblk.ttf", "Arial Black.ttf", "C:/Windows/Fonts/ariblk.ttf", "arialbd.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            continue
    return ImageFont.load_default()


# ---------- dil: aynı videolar Türkçe hesaplar için Türkçe yazı + Türkçe spikerle ----------
DIL = "en"
TR_CEVIRI = {
    # ekran yazıları
    "WHO WILL WIN?": "KİM KAZANIR?", "WHO WINS THIS?": "BUNU KİM KAZANIR?", "WHO SHOULD FIGHT NEXT? COMMENT BELOW!":
    "SIRADA KİM DÖVÜŞSÜN? YORUMA YAZ!", "WHO SHOULD FIGHT NEXT?": "SIRADA KİM DÖVÜŞSÜN?",
    "WRITE IT IN THE COMMENTS": "YORUMLARA YAZ", "WHO WINS? VOTE IN THE COMMENTS": "SENCE KİM KAZANIR? YORUMA YAZ", "OR": "YA DA", "POWER UP!": "GÜÇLENDİ!", "TIME STOP!": "ZAMAN DURDU!",
    "SUDDEN DEATH: DMG x2": "ANİ ÖLÜM: HASAR x2", "DAMAGE x3!": "HASAR x3!", "NAME WRITTEN!": "İSMİ YAZILDI!", "COPIED!": "KOPYALANDI!",
    "THUNDER STRIKE!": "GÖKTEN YILDIRIM!", "BATMOBILE!": "BATMOBİL!", "FORGED!": "DÖVÜLDÜ!", "CRIT!": "KRİTİK!",
    "HUMAN FORM: x1.6 DMG": "İNSAN HALİ: x1.6 HASAR", "PUNCH BOX": "YUMRUK KUTUSU", "FART BOMB": "OSURUK BOMBASI",
    "HARLEY TIME": "HARLEY ZAMANI", "LAUGHING GAS": "GÜLME GAZI", "CAKE BOMB": "PASTA BOMBASI", "CARD STORM": "KART FIRTINASI",
    "LUCKY BOX": "ŞANS KUTUSU", "K.O.!": "NAKAVT!",
    # genel yetenek adları
    "CHARGE ATTACK": "HÜCUM", "LEAP SMASH": "ZIPLAYIP EZ", "THUNDER FROM THE SKY": "GÖKTEN YILDIRIM",
    "GRAB & THROW": "TUT VE FIRLAT", "DOMAIN EXPANSION": "ALAN GENİŞLETME", "BACK FROM THE DEAD": "ÖLÜMDEN DÖNDÜ",
    "SUIT OFF": "ZIRH ÇIKTI", "NEW ARMOR": "YENİ ZIRH", "HOLY PRAYER": "KUTSAL DUA", "SUPER VORTEX": "SÜPER GİRDAP",
    "ILLUSION CLONES": "İLLÜZYON KOPYALARI", "OPTIC BLAST": "GÖZ IŞINI", "WEB WALL": "AĞ DUVARI",
    "SYMBIOTE SWING": "SİMBİYOT SALINIŞI", "TONGUE LASH": "DİL KAMÇISI", "RAVEN DIVE": "KARGA DALIŞI",
    "GRAPPLE HOOK": "KANCA", "EMBER BLADES": "KOR BIÇAKLAR", "FROST AXE": "BUZ BALTASI", "AXE RECALL": "BALTA GERİ DÖNÜYOR",
    "EMBER FORM": "KOR HALİ", "CHAIN STORM": "ZİNCİR FIRTINASI", "STARRY NIGHT": "YILDIZLI GECE", "STARRY NIGHT!": "YILDIZLI GECE!",
    "DESERT STORM": "ÇÖL FIRTINASI", "DESERT STORM!": "ÇÖL FIRTINASI!", "CHAIN STORM!": "ZİNCİR FIRTINASI!",
    "CHAIN SPIN!": "ZİNCİR GİRDABI!", "CHAIN HOOK": "ZİNCİRLİ KANCA", "GOTCHA!": "YAKALADIM!", "TAXI RUSH": "TAKSİ GELİYOR",
    "CARGO VAN": "KARGO ARABASI", "SEAGULLS": "MARTILAR", "DIVE IN": "DALIŞ", "SLIDE TACKLE": "KAYARAK MÜDAHALE", "LUNGE": "HAMLE", "FLYING KICK": "UÇAN TEKME", "KICKFLIP": "KAYKAY ATAĞI", "BOLT DASH": "ŞİMŞEK ATILIŞI", "BLADE DASH": "KILIÇ ATILIŞI", "THUNDER DASH": "GÖK GÜRÜLTÜSÜ", "CHASE": "KOVALAMACA", "POUNCE": "SIÇRAYIŞ",
    "HAMMER DROP": "ÇEKİÇ DARBESİ", "AXE QUAKE": "BALTA DEPREMİ", "EARTHQUAKE": "DEPREM", "SUMO SLAM": "SUMO OTURUŞU", "TIMBER!": "AĞAÇ DEVRİLİYOR!", "BLAST JUMP": "PATLAMALI ZIPLAMA", "SLASH": "KESİK", "IAIDO": "TEK ÇEKİŞ", "LIFTOFF": "ATEŞLE!", "IMPACT": "ÇARPIŞMA", "DELIVERY": "SİPARİŞ GELDİ", "FRESH BREAD": "TAZE EKMEK", "SHRINK & THROW": "KÜÇÜLT VE FIRLAT", "CHAIN THROW": "ZİNCİRLE FIRLAT", "TITAN THROW": "DEV FIRLATIŞ", "BENCH PRESS": "BENCH PRESS", "HANDCUFFS": "KELEPÇE", "EVENT HORIZON": "OLAY UFKU", "LIGHT SPEED": "IŞIK HIZI", "CAMOUFLAGE": "KAMUFLAJ", "SHADOW STEP": "GÖLGE ADIMI", "BLINK": "GÖZ AÇIP KAPAYINCA", "LAG SPIKE": "LAG", "CLONE SWAP": "KLON DEĞİŞİMİ", "STARDUST": "YILDIZ TOZU", "ROPE ARROW": "İPLİ OK", "JETPACK": "JETPACK", "FROST BREATH": "BUZ NEFESİ", "SHADOW CLONES": "GÖLGE KLONLAR", "BAT SWARM": "YARASA SÜRÜSÜ", "DEFIBRILLATOR": "ŞOK CİHAZI", "WHIP GRAB": "KAMÇIYLA YAKALA", "TOWEL GRAB": "HAVLUYLA YAKALA",
    "TENTACLE GRAB": "DOKUNAÇLA YAKALA", "CLAW GRAB": "PENÇEYLE YAKALA", "UPPERCUT": "APERKAT", "BURN!": "YAN!", "FROZEN!": "DONDU!", "RETURN!": "GERİ DÖN!", "SUMMON": "ÇAĞIR", "LAY TRACKS": "RAY DÖŞE", "TRAIN INCOMING": "TREN GELİYOR",
    "TIME STOP": "ZAMANI DURDUR", "NAME WRITTEN": "İSMİ YAZILDI", "TELEPORT": "IŞINLAN", "ENERGY BEAM": "ENERJİ IŞINI",
    "FREEZE BREATH": "DONDURAN NEFES", "BEGGING...": "YALVARIYOR...", "FORGE UP": "SİLAH DÖV",
    "SUMMON CLONES": "KOPYA ÇAĞIR", "COPY POWER": "GÜÇ KOPYALA", "ROLL THE DICE": "ZAR AT", "GRAB & SLAM": "TUT VE ÇARP",
    "LASER EYES": "LAZER GÖZLER", "SHIELD THROW": "KALKAN FIRLAT", "SHIELD CHARGE": "KALKANLA HÜCUM",
    "CALL A CAR": "ARABA ÇAĞIR", "WHISTLE STOP": "DÜDÜKLE DURDUR", "DOLPHIN CALL": "YUNUS ÇAĞIR",
    "SEA BEAST": "DENİZ CANAVARI", "SHARK ATTACK": "KÖPEKBALIĞI", "WEB SHOT": "AĞ AT", "MICRO MISSILES": "MİNİ FÜZELER",
    "MELEE": "YAKIN DÖVÜŞ", "RANGED": "UZAKTAN", "AREA BLAST": "ALAN PATLAMASI", "SHIELD": "KALKAN",
    # canlı güç sayacı
    "DAMAGE": "HASAR", "LENGTH": "UZUNLUK", "SPIN": "HIZ", "ARROWS": "OK", "SIZE": "BOY",
    # top adları
    "WHIP": "KIRBAÇ", "CANNON": "GÜLLE", "COMET": "GÖKTAŞI", "PORCUPINE": "KİRPİ", "CHAKRAM": "ÇAKRAM", "BATS": "YARASA",
    "ROCKET": "ROKET", "STORM": "FIRTINA",
    "KATANA": "KATANA", "RAPIER": "EPE", "FLAIL": "GÜRZ", "CLUB": "SOPA", "TRIDENT": "ÜÇ DİŞLİ", "SHURIKEN": "SHURİKEN",
    "SPINNER": "FIRFIR", "TITAN": "DEV TOP", "SPLITTER": "BÖLÜNEN", "SWORD": "KILIÇ", "DAGGER": "HANÇER", "SPEAR": "MIZRAK", "SCYTHE": "TIRPAN", "AXE": "BALTA", "HAMMER": "ÇEKİÇ",
    "BOW": "YAY", "CROSSBOW": "ARBALET", "PISTOL": "TABANCA", "SNIPER": "KESKİN NİŞANCI", "LASER": "LAZER",
    "LIGHTNING": "YILDIRIM", "BOMB": "BOMBA", "MINE": "MAYIN", "GRENADE": "EL BOMBASI", "FIRE": "ATEŞ", "ICE": "BUZ",
    "POISON": "ZEHİR", "ACID": "ASİT", "MAGNET": "MIKNATIS", "BLACK HOLE": "KARA DELİK", "MIRROR": "AYNA",
    "CLONE": "KLON", "BEE": "ARI", "GIANT": "DEV", "SPEED": "HIZ", "VAMPIRE": "VAMPİR", "THORNS": "DİKEN",
    "SPIKES": "ÇİVİ", "CONDUCTOR": "MAKİNİST", "BUILDER": "İNŞAATÇI", "DICE": "ZAR", "SHRINK": "KÜÇÜLTÜCÜ",
    "TIME": "ZAMAN", "BOOMERANG": "BUMERANG", "YO-YO": "YOYO", "HEALER": "ŞİFACI", "SHOTGUN": "POMPALI",
    # bazı karakter adları
    "TIME KEEPER": "ZAMAN BEKÇİSİ", "MONKEY KING": "MAYMUN KRAL", "FOREST HUNTER": "ORMAN AVCISI",
    "THE CONDUCTOR": "MAKİNİST", "NINJA": "NİNJA", "VIKING": "VİKİNG", "PIRATE": "KORSAN", "DRAGON": "EJDERHA",
    "MUMMY": "MUMYA", "WEREWOLF": "KURT ADAM", "ALCHEMIST": "SİMYACI", "PHOENIX": "ANKA KUŞU", "ICE QUEEN": "BUZ KRALİÇESİ",
    "STORM WITCH": "FIRTINA CADISI", "LUCKY GAMBLER": "ŞANSLI KUMARBAZ", "SHRINK RAY": "KÜÇÜLTME IŞINI",
    "MIRROR MAGE": "AYNA BÜYÜCÜSÜ", "KING ARTHUR": "KRAL ARTHUR", "JOAN OF ARC": "JEANNE D'ARC",
    # günlük meslekler (Türkçe videoda İngilizce kalmasın)
    "GOLFER": "GOLFÇÜ", "COWBOY": "KOVBOY", "SOLDIER": "ASKER", "BOXER": "BOKSÖR", "TENNIS PLAYER": "TENİSÇİ",
    "FOOTBALLER": "FUTBOLCU", "BASKETBALLER": "BASKETBOLCU", "BATTER": "BEYZBOLCU", "CHEF": "AŞÇI",
    "FIREFIGHTER": "İTFAİYECİ", "DOCTOR": "DOKTOR", "CONSTRUCTION WORKER": "İNŞAAT İŞÇİSİ", "FARMER": "ÇİFTÇİ",
    "FISHERMAN": "BALIKÇI", "POLICE OFFICER": "POLİS", "MECHANIC": "TAMİRCİ", "GARDENER": "BAHÇIVAN",
    "ELECTRICIAN": "ELEKTRİKÇİ", "PAINTER": "BOYACI", "DJ": "DJ", "SKATER": "KAYKAYCI", "BARBER": "BERBER",
    "MAILMAN": "POSTACI", "PIZZA GUY": "PİZZACI", "SCIENTIST": "BİLİM İNSANI", "ASTRONAUT": "ASTRONOT",
    "LUMBERJACK": "ODUNCU", "PLUMBER": "TESİSATÇI", "WAITER": "GARSON", "TEACHER": "ÖĞRETMEN", "GAMER": "OYUNCU", "BAKER": "FIRINCI", "NURSE": "HEMŞİRE", "TAXI DRIVER": "TAKSİCİ", "SIMIT SELLER": "SİMİTÇİ", "TEA SELLER": "ÇAYCI", "SNOWBALL": "KARTOPU", "MAGMA": "MAGMA", "HOOK": "KANCA", "ANCHOR": "ÇAPA", "RICOCHET": "SEKEN TOP", "GHOST": "HAYALET", "SPLIT!": "BÖLÜNDÜ!", "DONER MASTER": "DÖNERCİ", "ICE CREAM MAN": "DONDURMACI", "BALLOON SELLER": "BALONCU", "GREENGROCER": "MANAV", "SLIME": "BALÇIK", "PHOTOGRAPHER": "FOTOĞRAFÇI", "PINBALL": "LANGIRT", "LIFEGUARD": "CANKURTARAN", "PING PONG": "MASA TENİSÇİSİ", "RALLY": "RALLİ", "SERVE!": "SERVİS!", "SMASH!": "SMAÇ!", "HEDGEHOG": "KİRPİ", "SPIKE ROLL": "DİKENLİ YUVARLANMA", "ROLL!": "YUVARLAN!", "SPIKED!": "DİKEN BATTI!", "INVERT MAGE": "TERS BÜYÜCÜ", "UPSIDE DOWN": "BAŞ AŞAĞI", "REVERSED!": "TERS DÖNDÜ!", "LAUNDRY": "ÇAMAŞIRCI", "WET SHEET": "ISLAK ÇARŞAF", "SPIN CYCLE!": "SIKMA!", "WHERE AM I?": "NEREDEYİM?", "MINIGOLF": "MİNİ GOLF", "PUTT PUTT": "GOLF VURUŞU", "PUTT!": "TIK!", "HOLE IN ONE!": "TEK VURUŞTA DELİK!", "CARTOGRAPHER": "HARİTACI", "MAP FOLD": "HARİTA KATLAMA", "FOLDED!": "KATLANDI!", "SCALES": "TERAZİ", "JUST SCALES": "ADALET TERAZİSİ", "BALANCE!": "DENGE!", "WEIGH IN!": "TARTILDI!", "DETECTIVE": "DEDEKTİF", "CLUE HUNT": "İPUCU AVI", "CLUE!": "İPUCU!", "CASE CLOSED!": "DAVA KAPANDI!", "CHAMELEON": "BUKALEMUN", "COLOR SHIFT": "RENK DEĞİŞİMİ", "RED RAGE!": "KIRMIZI ÖFKE!", "BLUE SCALES!": "MAVİ PULLAR!", "GREEN REST!": "YEŞİL DİNLENME!", "SPRING": "YAY TOPU", "TRIPLE BOUNCE": "ÜÇLÜ SEKME", "BOING!": "BOİNG!", "GOALKEEPER": "KALECİ", "FLYING SAVE": "UÇAN KURTARIŞ", "SAVE!": "KURTARDI!", "DIVE!": "PLONJON!", "PUNCH!": "YUMRUK!", "ACCOUNTANT": "MUHASEBECİ", "TAX BILL": "VERGİ FATURASI", "TAX!": "VERGİ!", "BROOM": "SÜPÜRGE", "BIG SWEEP": "BÜYÜK SÜPÜRÜŞ", "SWEEP!": "SÜPÜRDÜ!", "CLEANED!": "TERTEMİZ!", "BANNER KNIGHT": "SANCAKTAR", "WAR BANNER": "SAVAŞ SANCAĞI", "RALLY!": "TOPLAN!", "WEIGHTLIFTER": "HALTERCİ", "BARBELL SLAM": "HALTER ÇARPMA", "SLAM!": "GÜM!", "WINDUP": "KURMALI TOP", "WIND UP": "KUR VE BIRAK", "ZOOM!": "VIIIN!", "SPEED THIEF": "HIZ HIRSIZI", "SPEED STEAL": "HIZ ÇALMA", "SPEED STOLEN!": "HIZI ÇALINDI!", "FENCER": "ESKRİMCİ", "EN GARDE": "SAVUNMA DURUŞU", "PARRY!": "KARŞILADI!", "TOUCHE!": "TUŞE!", "POPCORN": "PATLAMIŞ MISIR", "HOT KERNELS": "SICAK TANELER", "TIGHTROPE": "İP CAMBAZI", "TRIP WIRE": "TÖKEZLETEN İP", "TRIPPED!": "TÖKEZLEDİ!", "TRAFFIC COP": "TRAFİK POLİSİ", "RED LIGHT": "KIRMIZI IŞIK", "RED LIGHT!": "KIRMIZIDA GEÇTİN!", "MATRYOSHKA": "MATRUŞKA", "NESTED SHELLS": "İÇ İÇE KABUKLAR", "SHELL POP!": "KABUK AÇILDI!", "BOULDER TITAN": "KAYA DEVİ", "ROLLING BOULDER": "YUVARLANAN KAYA", "CRUSH!": "EZDİ!", "HYPNOTIST": "HİPNOZCU", "SLEEPWALK": "UYURGEZER", "SLEEPY...": "UYKUN GELİYOR...", "KALEIDOSCOPE": "KALEYDOSKOP", "DIZZY MIRRORS": "BAŞ DÖNDÜREN AYNALAR", "DIZZY!": "BAŞI DÖNDÜ!", "HOURGLASS": "KUM SAATİ BEKÇİSİ", "SAND RECALL": "KUM GERİ ÇAĞRISI", "TIME'S UP!": "SÜRE DOLDU!", "PHARMACIST": "ECZACI", "PILL MIX": "HAP KARIŞIMI", "ZZZ...": "HIRR...", "MOONBALL": "AY TOPU", "MOON PHASES": "AY EVRELERİ", "NEW MOON!": "YENİ AY!", "HALF MOON": "YARIM AY", "FULL MOON!": "DOLUNAY!", "ROOT DRUID": "KÖK DRUİDİ", "GRASPING ROOTS": "SARAN KÖKLER", "JUDGE": "HAKİM", "COURT CIRCLE": "KÜRSÜ ÇEMBERİ", "ORDER!": "SÜKUNET!", "BANG!": "TAK!", "GIFTBOX": "SÜRPRİZ KUTUSU", "SURPRISE BOXES": "SÜRPRİZ KUTULARI", "SURPRISE!": "SÜRPRİZ!", "BEACON": "FENER MUHAFIZI", "SWEEPING LIGHT": "DÖNEN IŞIK", "BLINDED!": "GÖZÜ KAMAŞTI!", "SURFER": "SÖRFÇÜ", "BIG WAVE": "DEV DALGA", "WIPEOUT!": "ÇAKILDI!", "CUEBALL": "BİLARDO TOPU", "CUE STRIKE": "İSTEKA VURUŞU", "BANK SHOT!": "BANDA VURDU!", "BALLOON JESTER": "BALON SOYTARISI", "BALLOON LIFT": "BALONLA UÇUŞ", "UP UP AWAY!": "UÇ UÇ UÇ!", "GLASSBLOWER": "CAMCI", "GLASS DOME": "CAM FANUS", "PUZZLE": "YAPBOZ", "PUZZLE LOCK": "YAPBOZ KİLİDİ", "PUZZLED!": "KENETLENDİ!", "MISSED!": "KAÇTI!", "CHESS KNIGHT": "AT ŞÖVALYESİ", "L-LEAP": "L SIÇRAYIŞI", "CHECK!": "ŞAH!", "POSTMAN": "POSTACI", "SPECIAL DELIVERY": "ÖZEL TESLİMAT", "STAMPED!": "DAMGALANDI!", "DELIVERED!": "TESLİM EDİLDİ!", "SNOWGLOBE": "KAR KÜRESİ", "SNOW DOME": "KAR KUBBESİ", "SNOWMAN!": "KARDAN ADAM!", "MAGNET LORD": "MIKNATIS LORDU", "POLARITY": "KUTUP DEĞİŞİMİ", "CRASH!": "GÜM!", "CLOCKMAKER": "SAATÇİ", "HEAVY TIME": "AĞIR ZAMAN", "TICK!": "TİK!", "DONG!": "DONG!", "MUSICBOX": "MÜZİK KUTUSU", "DANCE!": "DANS ET!", "DANCING NOTES": "DANS NOTALARI", "SAND KING": "KUM SULTANI", "SAND TWISTER": "KUM HORTUMU", "POTTER": "ÇÖMLEKÇİ", "CLAY POTS": "ÇÖMLEK ATIŞI", "CAMPFIRE": "KAMP ATEŞİ", "COZY FIRE": "SICAK OCAK", "PORTAL MAGE": "KAPI BÜYÜCÜSÜ", "WARPED!": "IŞINLANDI!", "TWIN PORTALS": "İKİZ KAPILAR", "ARCHAEOLOGIST": "ARKEOLOG", "MUMMY!": "MUMYA!", "TREASURE!": "HAZİNE!", "OLD TNT!": "ESKİ DİNAMİT!", "DIG UP": "KAZI", "SHADOWBALL": "GÖLGE TOP", "SHIVER!": "ÜRPERDİ!", "SHADOW TRAIL": "GÖLGE İZİ", "STAR WEAVER": "YILDIZ DOKUYUCU", "CONSTELLATION!": "TAKIMYILDIZ!", "STARBURN!": "YILDIZ YANIĞI!", "STAR TRIANGLE": "YILDIZ ÜÇGENİ", "MIME": "PANDOMİMCİ", "INVISIBLE BOX": "GÖRÜNMEZ KUTU", "YARN": "YÜN YUMAĞI", "TANGLED!": "DOLANDI!", "WOOL TRAIL": "YÜN İPLİK", "EARTH WARDEN": "TOPRAK MUHAFIZI", "UPLIFT!": "HAVAYA!", "STONE PILLARS": "TAŞ SÜTUNLAR", "BARISTA": "BARİSTA", "CAFFEINE!": "KAFEİN!", "HOT COFFEE": "SICAK KAHVE", "ESPRESSO RUSH": "ESPRESSO GÜCÜ", "SPONGE": "SÜNGER", "SQUEEZE!": "SIKTI!", "SOAK UP": "EMME", "BLADE DANCER": "KILIÇ DANSÇISI", "BLADE WALTZ": "KILIÇ VALSİ", "WEATHERMAN": "HAVA DURUMU", "RAIN!": "YAĞMUR!", "HEATWAVE!": "SICAK DALGASI!", "STORM WIND!": "FIRTINA!", "BLIZZARD!": "TİPİ!", "FORECAST": "HAVA RAPORU", "SUNFLOWER": "AYÇİÇEĞİ", "SQUASH!": "EZİLDİ!", "SEED TURRETS": "ÇEKİRDEK ÇİÇEKLERİ", "TIDE CALLER": "GELGİT ÇAĞIRICI", "SPLASH!": "ŞLAAP!", "TIDAL WAVE": "DEV DALGA", "FIREWORKER": "HAVAİ FİŞEKÇİ", "FIREWORKS": "HAVAİ FİŞEK", "SPARKLER": "MAYTAP", "PIGGY": "KUMBARA", "CHA-CHING!": "ŞANGIR ŞUNGUR!", "STOLEN!": "KAPTI!", "COIN RUSH": "PARA YAĞMURU", "TRAP MASTER": "TUZAKÇI", "SLICE!": "BİÇTİ!", "TRAPPED!": "KAPANA KISILDI!", "PENDULUM": "SARKAÇ", "BEAR TRAPS": "KAPANLAR", "JUGGLER": "HOKKABAZ", "PIN TOSS": "LOBUT ATIŞI", "BONK!": "BONK!", "ORIGAMI": "ORİGAMİ", "BLOCK!": "ENGELLEDİ!", "PAPER CRANES": "KÂĞIT TURNALAR", "RUNE SEER": "RÜN KÂHİNİ", "MARKED!": "MÜHÜRLENDİ!", "RUNE BURST!": "RÜN PATLADI!", "DOOM RUNE": "KADER RÜNÜ", "KITE FLYER": "UÇURTMACI", "SWOOP!": "DALIŞ!", "SNAP!": "ŞAK!", "KITE DIVE": "UÇURTMA DALIŞI", "LENS": "BÜYÜTEÇ", "SIZZLE!": "CIZZZ!", "SUN FOCUS": "GÜNEŞ ODAĞI", "JAILER": "ZİNDANCI", "LOCKED UP!": "KAFESE KAPANDI!", "CLANG!": "DANG!", "IRON CAGE": "DEMİR KAFES", "DOG WALKER": "KÖPEK GEZDİRİCİ", "WALKIES!": "GEZMEYE!", "LEASH": "TASMA", "DOG PACK": "KÖPEK SÜRÜSÜ", "PAINTBALL": "BOYA TOPU", "PAINT TRAIL": "BOYA İZİ", "SPLAT!": "ŞLAP!", "SOUL BINDER": "RUH BAĞLAYICI", "SOUL BOUND!": "RUHLAR BAĞLANDI!", "SOUL CHAIN": "RUH ZİNCİRİ", "LIFEBUOY": "CAN SİMİDİ", "RINK": "BUZ PİSTİ", "ICE TRAIL": "BUZ İZİ", "WHOA!": "KAYDI!", "WEAVER QUEEN": "AĞ KRALİÇESİ", "SPIDERLINGS": "YAVRU ÖRÜMCEKLER", "WEB TRAP": "AĞ TUZAĞI", "BALLERINA": "BALERİN", "PIROUETTE": "PİRUET", "GRAND JETE": "BÜYÜK SIÇRAYIŞ", "GUM": "SAKIZ", "STICKY GUM": "YAPIŞKAN SAKIZ", "STUCK!": "YAPIŞTI!", "DOMINO MASTER": "DOMİNO USTASI", "DOMINO RUN": "DOMİNO DİZİSİ", "PORTER": "HAMAL", "WARDROBE THROW": "DOLAP FIRLATMA", "YOYO SNAP": "YOYO ATIŞI", "MINER": "MADENCİ", "DYNAMITE": "DİNAMİT", "CANDLE KEEPER": "MUM USTASI", "CANDLE TRAPS": "MUM TUZAKLARI", "HOT WAX!": "SICAK MUM!", "SPIN TOP": "TOPAÇ", "FULL SPIN": "TAM DÖNÜŞ", "GARBAGE COLLECTOR": "ÇÖPÇÜ", "TRASH BAG": "ÇÖP TORBASI", "BIN LID": "ÇÖP KAPAĞI", "WIND GIANT": "RÜZGÂR DEVİ", "GALE BLOW": "FIRTINA NEFESİ", "FROG": "KURBAĞA", "FROG HOP": "KURBAĞA SIÇRAYIŞI", "STICKY TONGUE": "YAPIŞKAN DİL", "CHESTNUT SELLER": "KESTANECİ", "HOT CHESTNUTS": "KÖZ KESTANE", "GRAVITY MASTER": "YERÇEKİMİ USTASI", "GRAVITY FLIP": "YERÇEKİMİ DÖNDÜ", "REWIND": "GERİ SARMA", "TIME REWIND": "ZAMANI GERİ SAR", "REFEREE": "HAKEM", "YELLOW CARD": "SARI KART", "DARKBALL": "KARANLIK TOP", "LIGHTS OUT": "IŞIKLAR SÖNÜYOR", "ACROBAT": "AKROBAT", "TRAMPOLINES": "TRAMBOLİNLER", "GUITARIST": "GİTARİST", "POWER CHORD": "POWER AKOR", "MUSIC NOTES": "NOTA YAĞMURU", "SHELLBALL": "KABUK TOP", "SHELL SPIN": "KABUK DÖNÜŞÜ", "BELL RINGER": "ÇAN USTASI", "GIANT BELL": "DEV ÇAN", "YOGA TEACHER": "YOGA HOCASI", "MEDITATION": "MEDİTASYON", "PUFFBALL": "ŞİŞEN TOP", "PUFF UP": "ŞİŞ VE PATLA", "PUPPETEER": "KUKLACI", "PUPPET STRINGS": "KUKLA İPLERİ", "DISCOBALL": "DİSKO TOPU", "DISCO LIGHTS": "DİSKO IŞIKLARI", "DENTIST": "DİŞÇİ", "NUMBING SHOT": "UYUŞTURUCU İĞNE", "LASERGRID": "LAZER ÇİT", "LASER FENCE": "LAZER ÇİT", "LIBRARIAN": "KÜTÜPHANECİ", "SILENCE": "SUSTURMA", "SHHH!": "ŞŞŞŞT!", "FLYING BOOKS": "UÇAN KİTAPLAR", "HOT POTATO": "SICAK PATATES", "HOT POTATO!": "SICAK PATATES!", "PASS!": "PAS!", "BOWLER": "BOWLİNGCİ", "STRIKE BALL": "BOWLİNG TOPU", "PIN TRAP": "LOBUT TUZAĞI", "RAINCLOUD": "YAĞMUR BULUTU", "PERSONAL RAIN": "KİŞİYE ÖZEL YAĞMUR", "PILOT": "PİLOT", "AIR STRIKE": "HAVA SALDIRISI", "PAPER PLANES": "KAĞIT UÇAKLAR", "ECHO": "YANKI", "CARPENTER": "MARANGOZ", "SAW BLADE": "TESTERE", "NAIL GUN": "ÇİVİ TABANCASI", "MOLE": "KÖSTEBEK", "BURROW": "YERALTI SALDIRISI", "POP!": "HOP!", "FLORIST": "ÇİÇEKÇİ", "FLOWERPOT DROP": "SAKSI DÜŞÜR", "THORNY ROSE": "DİKENLİ GÜL", "GLASS": "CAM", "SHATTER!": "PARAMPARÇA!", "IVY": "SARMAŞIK", "ROOTED!": "SARILDI!", "VINE TRAP": "SARMAŞIK TUZAĞI", "WATCHMAN": "BEKÇİ", "WHISTLE": "DÜDÜK", "PRRRT!": "DÜÜÜT!", "BUBBLE": "KÖPÜK", "BUBBLE TRAP": "KÖPÜK HAPSİ", "SHEPHERD": "ÇOBAN", "SHEEP STAMPEDE": "KOYUN SÜRÜSÜ", "BUMPERS": "TAMPONLAR", "RINGMASTER": "SİRK MÜDÜRÜ", "STONE BREAKER": "TAŞ KIRAN", "EARTH SPLIT": "YER YARIĞI", "QUAKE JUMP": "SARSINTI SIÇRAYIŞI", "WAR DRUMMER": "SAVAŞ DAVULCUSU", "WAR DRUM": "SAVAŞ DAVULU", "DRUM SOLO": "DAVUL SOLOSU", "DUM!": "DÜM!", "MECHA GUARD": "ROBOT MUHAFIZ", "TWIN ROCKETS": "ÇİFT ROKET", "LASER EYE": "LAZER GÖZ", "ENERGY SHIELD": "ENERJİ KALKANI", "SPORE WITCH": "MANTAR CADISI", "SPORE CLOUD": "SPOR BULUTU", "MUSHROOM MINES": "MANTAR TUZAĞI", "MUSHROOM SOUP": "MANTAR ÇORBASI", "EAGLE WARRIOR": "KARTAL SAVAŞÇI", "EAGLE DIVE": "KARTAL PİKESİ", "FEATHER STORM": "TÜY FIRTINASI", "WHIP CRACK": "KAMÇI", "JUGGLING BALLS": "JONGLÖR TOPLARI", "TA-DA!": "TA-DAA!", "MAGIC SWAP": "SİHİRLİ YER DEĞİŞTİRME", "CAMERA FLASH": "FLAŞ", "FLASH!": "FLAŞ!", "SAY CHEESE!": "GÜLÜMSE!", "TETHER": "ZİNCİRLİ", "CHAIN BIND": "ZİNCİRLE BAĞLA", "CHAINED!": "BAĞLANDI!", "TAILOR": "TERZİ", "NEEDLE AND THREAD": "İĞNE İPLİK", "SWAPPER": "YER DEĞİŞTİREN", "SWAP": "YER DEĞİŞTİR", "SWAP!": "YER DEĞİŞTİ!", "SLIP!": "KAYDI!", "BALLOONS": "BALONLAR", "TEASE": "DONDURMA ŞAKASI", "CHAINWARDEN": "ZİNCİR BEKÇİSİ", "STARFALL": "YILDIZ YAĞDIRAN", "SANDSTORM": "KUM FIRTINASI", "SAND VORTEX": "KUM GİRDABI", "FISH HOOK": "OLTA ATIŞI", "CAUGHT ONE!": "VURGUN!", "BASS DROP": "BAS DÜŞTÜ", "MAGNETIC FIELD": "MANYETİK ALAN",
    "TORNADO": "HORTUM", "SOUL PULL": "RUH ÇEKİMİ", "LIVE WIRE": "CANLI KABLO",
    "EMBER FORM!": "KOR HALİ!", "EMBER STORM!": "KOR FIRTINASI!",
    "MAGICIAN": "SİHİRBAZ", "HUNTER": "AVCI", "MARKSMAN": "NİŞANCI", "BODYBUILDER": "VÜCUT GELİŞTİRİCİ",
    "KARATE MASTER": "KARATECİ", "SUMO": "SUMOCU", "CLOWN": "PALYAÇO", "JANITOR": "HADEMELİ",
    "TRAFFIC CONDUCTOR GUY": "TRAFİK POLİSİ", "PRIEST GUY": "RAHİP", "DRUNK GUY": "SARHOŞ", "KNIGHT GUY": "ŞÖVALYE",
    "BLACKSMITH GUY": "DEMİRCİ", "GHOST GUY": "HAYALET", "BEEKEEPER": "ARICI",
    # Türkçede yerleşik adı olan mitolojik/tarihî karakterler
    "DRACULA": "DRAKULA", "POSEIDON": "POSEYDON", "ATHENA": "ATENA", "APOLLO": "APOLLON",
    "CERBERUS": "KERBEROS", "GILGAMESH": "GILGAMIŞ", "BIGFOOT": "KOCA AYAK",
    "SPARTAN": "SPARTALI", "PHARAOH": "FİRAVUN", "MINOTAUR": "MİNOTOR", "SAMURAI": "SAMURAY", "CYCLOPS": "KİKLOP",
    "HERCULES": "HERKÜL", "ACHILLES": "AŞİL", "FRANKENSTEIN": "FRANKENŞTAYN",      # süper kahramanlar İngilizce kalır
    # konuşma balonları
    "OUCH!": "AY!", "ARGH!": "OF!", "OOF!": "UF!", "HEY!": "HEY!", "NOT AGAIN!": "YİNE Mİ!",
}
_TR_KALIP = [(r"^(.*) WINS!$", r"\1 KAZANDI!"), (r"^BATTLE #(\d+)$", r"DÖVÜŞ #\1"), (r"^(.*): ULTIMATE!$", r"\1: ULTİ!"),
             (r"^(.*):$", r"\1:"), (r"^DMG \+(\d+)%$", r"HASAR +\1%")]


def _t(metin: str) -> str:
    """Türkçe modda ekran yazısını çevir (bilinmeyen özel adlar olduğu gibi kalır)."""
    if DIL != "tr":
        return metin
    if metin in TR_CEVIRI:
        return TR_CEVIRI[metin]
    import re
    for kalip, yeni in _TR_KALIP:
        m = re.match(kalip, metin)
        if m:
            ic = m.group(1)
            return re.sub(kalip, yeni, metin).replace(ic, TR_CEVIRI.get(ic, ic), 1) if not ic.isdigit() else \
                re.sub(kalip, yeni, metin)
    return metin


def ad_cevir(ad: str) -> str:
    return TR_CEVIRI.get(ad, ad) if DIL == "tr" else ad


def yazi(metin: str, boy: int, renk=(255, 255, 255), kenar=6, kenar_renk=(0, 0, 0)) -> np.ndarray:
    return _yazi_ic(_t(metin), boy, renk, kenar, kenar_renk)


@lru_cache(maxsize=4096)
def _yazi_ic(metin: str, boy: int, renk=(255, 255, 255), kenar=6, kenar_renk=(0, 0, 0)) -> np.ndarray:
    """BGRA yazı resmi (kenarlı)."""
    from PIL import Image, ImageDraw
    f = _font(boy)
    x0, y0, x1, y1 = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), metin, font=f, stroke_width=kenar)
    im = Image.new("RGBA", (x1 - x0 + 4, y1 - y0 + 4), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((-x0 + 2, -y0 + 2), metin, font=f, fill=tuple(renk[::-1]) + (255,), stroke_width=kenar,
                            stroke_fill=tuple(kenar_renk[::-1]) + (255,))
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


def koy(img, bgra, x, y, olcek=1.0, alfa=1.0, hiza="orta") -> None:
    import cv2
    if olcek != 1.0:
        bgra = cv2.resize(bgra, (max(1, int(bgra.shape[1] * olcek)), max(1, int(bgra.shape[0] * olcek))))
    h, w = bgra.shape[:2]
    x0 = int(x - w / 2) if hiza == "orta" else int(x) if hiza == "sol" else int(x - w)
    y0 = int(y - h / 2)
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(img.shape[1], x0 + w), min(img.shape[0], y0 + h)
    if ax0 >= ax1 or ay0 >= ay1:
        return
    p = bgra[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
    if img.dtype == np.uint8 and p.dtype == np.uint8 and img.ndim == 3 and img.shape[2] == 3:
        a = p[:, :, 3].astype(np.float32) * np.float32(alfa / 255.0)
        img[ay0:ay1, ax0:ax1] = cv2.blendLinear(np.ascontiguousarray(img[ay0:ay1, ax0:ax1]),
                                                np.ascontiguousarray(p[:, :, :3]), 1 - a, a)   # ~3 kat hızlı
        return
    a = p[:, :, 3:4].astype(np.float32) / 255.0 * alfa
    bolge = img[ay0:ay1, ax0:ax1].astype(np.float32)
    img[ay0:ay1, ax0:ax1] = (bolge * (1 - a) + p[:, :, :3] * a).astype(img.dtype)


# ================================================================ karakter görseli
def _koyu(c, k=0.6):
    return tuple(int(v * k) for v in c)


def _acik(c, k=0.45):
    return tuple(int(v + (255 - v) * k) for v in c)


def _golge_yuz(img, c, R) -> None:
    """Çizgi film gölgesi: yüzün sağ altında yumuşak hilal gölge (düz/yapay görünmesin)."""
    x0, y0, x1, y1 = max(0, c[0] - R), max(0, c[1] - R), min(img.shape[1], c[0] + R + 1), min(img.shape[0], c[1] + R + 1)
    if x0 >= x1 or y0 >= y1 or R < 4:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d0 = np.hypot(xx - c[0], yy - c[1])
    d1 = np.hypot(xx - (c[0] - 0.3 * R), yy - (c[1] - 0.34 * R))
    m = np.clip((R + 0.5 - d0), 0, 1) * np.clip((d1 - 1.02 * R) / (0.12 * R), 0, 1)
    bol = img[y0:y1, x0:x1].astype(np.float32)
    img[y0:y1, x0:x1] = (bol * (1 - 0.22 * m[..., None])).astype(np.uint8)


def karakter_ciz(img, k: dict, x: int, y: int, r: int, evre: int = 0, goz_kapali: bool = False, bakis=(0.0, 0.0),
                 sars: bool = False, kizgin: bool = False, ifade: str = "") -> None:
    import cv2
    LA = cv2.LINE_AA
    g = k.get("gor", {})
    ev = (k.get("evreler") or [{}])[min(evre, max(0, len(k.get("evreler") or [{}]) - 1))] if k.get("evreler") else {}
    if g.get("top"):   # ---------- parlak 3B top
        c = tuple(int(v) for v in k["renk"])
        cv2.ellipse(img, (x + int(r * 0.12), y + int(r * 0.88)), (int(r * 0.8), int(r * 0.26)), 0, 0, 360, (26, 22, 20), -1, LA)
        koy(img, _top_sprite(_acik(c, 0.5) if sars else c, int(r)), x, y)
        if k["id"] == "frog" and r >= 14:           # kurbağa top: tepede iki pörtlek göz, açık karın
            cv2.ellipse(img, (x, y + int(r * 0.45)), (int(r * 0.55), int(r * 0.35)), 0, 0, 360, (150, 230, 200), -1, LA)
            for s_ in (-1, 1):
                gx_, gy_ = x + s_ * int(r * 0.42), y - int(r * 0.78)
                cv2.circle(img, (gx_, gy_), int(r * 0.3), (20, 25, 20), -1, LA)
                cv2.circle(img, (gx_, gy_), int(r * 0.27), c, -1, LA)
                cv2.circle(img, (gx_, gy_), int(r * 0.18), (250, 250, 250), -1, LA)
                cv2.circle(img, (gx_ + s_ * 2, gy_ + 2), int(r * 0.1), (20, 20, 20), -1, LA)
        if k["id"] == "discoball" and r >= 14:      # disko topu: ayna karolar
            ad_ = max(4, int(r * 0.24))
            n_ = r // ad_
            for gy in range(-n_ * ad_, n_ * ad_ + 1, ad_):
                for gx in range(-n_ * ad_, n_ * ad_ + 1, ad_):
                    if (abs(gx) + ad_ / 2) ** 2 + (abs(gy) + ad_ / 2) ** 2 > (r * 0.92) ** 2:
                        continue
                    p_ = (gx * 7 + gy * 13) % 5
                    ton = (150, 175, 200, 225, 250)[p_]
                    cv2.rectangle(img, (x + gx - ad_ // 2 + 1, y + gy - ad_ // 2 + 1), (x + gx + ad_ // 2 - 1, y + gy + ad_ // 2 - 1), (ton, ton, ton + 5 if ton < 250 else 255), -1)
            cv2.line(img, (x - int(r * 0.5), y - int(r * 0.5)), (x - int(r * 0.2), y - int(r * 0.2)), (255, 255, 255), max(2, r // 14), LA)
        ikon = IKON.get(k["id"], "")
        if r >= 14:
            top_yuz(img, x, y, r, goz_kapali, bakis, sars, kizgin, ifade, agiz=not ikon)
            if ikon:
                ikon_ciz(img, ikon, x, y + int(r * 0.42), int(r * 0.42))
        else:
            ikon_ciz(img, ikon, x, y, r)
        return
    ten = tuple(int(v) for v in g["ten_renk"]) if g.get("ten_renk") else TEN[g.get("ten", 1) % len(TEN)]
    sac = tuple(int(v) for v in (ev.get("sac") or g.get("sac") or (40, 40, 40)))
    sr = tuple(int(v) for v in g.get("sapka_renk", (60, 60, 60)))
    s = r / 50.0

    def P(dx, dy):
        return (int(x + dx * s), int(y + dy * s))

    def daire(dx, dy, rr, c, t=-1):
        cv2.circle(img, P(dx, dy), max(1, int(rr * s)), c, t, LA)

    def elips(dx, dy, ax, ay, c, aci=0, t=-1, a0=0, a1=360):
        cv2.ellipse(img, P(dx, dy), (max(1, int(ax * s)), max(1, int(ay * s))), aci, a0, a1, c, t, LA)

    def poly(pts, c, t=-1):
        arr = np.array([P(a, b) for a, b in pts], np.int32)
        if t < 0:
            cv2.fillPoly(img, [arr], c, LA)
        else:
            cv2.polylines(img, [arr], True, c, t, LA)
    kafa = g.get("kafa")
    tip = g.get("sac_tip", "kisa")
    # gölge + arka saç / pelerin
    daire(0, 8, 50, (20, 20, 20))
    if g.get("pelerin"):
        poly([(-55, -10), (0, -60), (55, -10), (48, 40), (-48, 40)], (30, 20, 100))
    if tip in ("uzun", "orgu", "yilan", "kapuson") and not kafa:
        elips(0, 5, 54, 52, (30, 30, 30) if tip == "kapuson" else sac)
    if tip == "afro":
        daire(0, -18, 50, sac)
    # kafa
    if kafa == "boga":
        poly([(-46, -30), (-70, -55), (-52, -22)], (220, 230, 240))
        poly([(46, -30), (70, -55), (52, -22)], (220, 230, 240))
    if kafa in ("cakal", "kurt"):
        poly([(-40, -25), (-34, -72), (-12, -40)], (30, 30, 30) if kafa == "cakal" else (90, 90, 100))
        poly([(40, -25), (34, -72), (12, -40)], (30, 30, 30) if kafa == "cakal" else (90, 90, 100))
    if kafa == "ejder":
        poly([(-30, -38), (-44, -78), (-14, -45)], (60, 200, 240))
        poly([(30, -38), (44, -78), (14, -45)], (60, 200, 240))
    if kafa == "kus":
        poly([(-10, -45), (0, -85), (10, -45)], (40, 200, 255))
        poly([(-25, -42), (-30, -75), (-5, -45)], (30, 130, 250))
    if kafa == "robot":                     # robot: tepede anten, ucunda yanıp sönen kırmızı ışık
        cv2.line(img, P(0, -50), P(0, -82), (60, 60, 70), max(2, int(5 * s)), LA)
        daire(0, -86, 9, (40, 40, 230))
        for dx in (-54, 54):
            elips(dx, 0, 10, 18, (120, 125, 135))
    yuz = {"cakal": (35, 35, 35), "boga": (40, 70, 110), "ahtapot": (150, 60, 150), "tas": (130, 130, 130),
           "ejder": (40, 40, 190), "mumya": (200, 220, 225), "kurt": (100, 100, 110), "kus": (30, 110, 240), "robot": (175, 180, 190)}.get(kafa, ten)
    daire(0, 0, 54, (22, 22, 22))
    daire(0, 0, 50, yuz)
    elips(-8, -12, 34, 30, _acik(yuz, 0.12))
    _golge_yuz(img, P(0, 0), int(50 * s))
    elips(-20, -26, 12, 7, _acik(yuz, 0.45), aci=-30)
    if kafa == "ahtapot":
        for dx in (-36, -12, 12, 36):
            elips(dx, 46, 10, 18, yuz)
    if kafa == "tas":
        cv2.line(img, P(-20, -40), P(-5, -10), (90, 90, 90), max(1, int(3 * s)), LA)
        cv2.line(img, P(25, 10), P(40, 30), (90, 90, 90), max(1, int(3 * s)), LA)
    if kafa == "mumya":
        for dy in (-30, -12, 6, 24):
            cv2.line(img, P(-48, dy), P(48, dy + 8), (160, 180, 185), max(1, int(4 * s)), LA)
    if kafa in ("cakal", "kurt", "boga"):
        elips(0, 22, 22, 16, _acik(yuz, 0.25) if kafa != "cakal" else (60, 60, 60))
        daire(0, 14, 6, (20, 20, 20))
    if kafa == "ejder":
        elips(0, 22, 26, 15, (60, 60, 220))
        daire(-8, 18, 3, (20, 20, 20))
        daire(8, 18, 3, (20, 20, 20))
    if kafa == "kus":
        poly([(-10, 10), (10, 10), (0, 30)], (40, 190, 250))
    if g.get("bant"):               # gözlerin üstünden geçen savaş boyası bandı
        cv2.rectangle(img, tuple(P(-50, -22)), tuple(P(50, -8)), g["bant"], -1, LA)
    if g.get("catlak"):             # kor hali: yüzde parlayan turuncu çatlaklar
        for (a_, b_) in (((-30, -30), (-14, -8)), ((-14, -8), (-26, 18)), ((24, -34), (12, -4)), ((12, -4), (30, 22)),
                         ((-4, 26), (6, 44))):
            cv2.line(img, P(*a_), P(*b_), (40, 160, 255), max(1, int(5 * s)), LA)
            cv2.line(img, P(*a_), P(*b_), (150, 230, 255), max(1, int(2 * s)), LA)
    if g.get("boya"):
        for dx in (-30, 30):
            cv2.line(img, P(dx - 8, -5), P(dx + 8, 5), (230, 200, 120), max(1, int(4 * s)), LA)
    # saç
    if not kafa:
        if tip == "diken":
            poly([(-48, -10), (-55, -45), (-30, -35), (-25, -70), (-5, -45), (8, -80), (20, -45), (40, -68), (38, -35),
                  (58, -40), (48, -8), (30, -30), (-30, -30)], sac)
        elif tip in ("kisa", "duz", "dagnik", "geri"):
            elips(0, -28, 48, 26, sac, a0=180, a1=360)
            poly([(-48, -24), (48, -24), (40, -14), (-40, -14)], sac)
            if tip == "dagnik":
                for dx in (-30, -10, 10, 30):
                    poly([(dx - 8, -48), (dx, -62), (dx + 8, -48)], sac)
        elif tip in ("uzun", "orgu"):
            elips(0, -26, 50, 28, sac, a0=180, a1=360)
            poly([(-50, -24), (50, -24), (44, -10), (-44, -10)], sac)
            if tip == "orgu":
                for j in range(4):
                    daire(52, 10 + j * 14, 8, sac)
        elif tip == "at":
            elips(0, -28, 48, 26, sac, a0=180, a1=360)
            elips(52, -10, 12, 26, sac, aci=-20)
        elif tip in ("topuz",):
            elips(0, -28, 48, 26, sac, a0=180, a1=360)
            daire(0, -58, 16, sac)
        elif tip == "kivircik":
            for dx, dy in ((-36, -30), (-18, -42), (0, -46), (18, -42), (36, -30), (-44, -12), (44, -12)):
                daire(dx, dy, 14, sac)
        elif tip == "afro":
            pass
        elif tip == "yilan":
            for j, dx in enumerate((-44, -24, 0, 24, 44)):
                pts = np.array([P(dx + math.sin(q / 2 + j) * 6, -40 - q * 4) for q in range(8)], np.int32)
                cv2.polylines(img, [pts], False, sac, max(2, int(7 * s)), LA)
                daire(dx + math.sin(3.5 + j) * 6, -72, 6, sac)
        elif tip == "alev":
            poly([(-40, -20), (-30, -70), (-12, -40), (0, -90), (14, -42), (32, -72), (42, -20)], sac)
            poly([(-22, -30), (-8, -60), (0, -38), (10, -64), (22, -30)], (60, 230, 255))
        elif tip == "kapuson":
            elips(0, -6, 56, 56, (30, 30, 30), a0=180, a1=360)
            poly([(-56, -6), (-50, 30), (-44, -6)], (30, 30, 30))
            poly([(56, -6), (50, 30), (44, -6)], (30, 30, 30))
    # gözler
    tek = g.get("tek_goz")
    gr = tuple(int(v) for v in g.get("goz_renk", (40, 40, 40)))
    bx, by = bakis
    gozler = [(0, -2)] if tek else [(-18, -2), (18, -2)]
    for gx, gy in gozler:
        if g.get("maske") in ("ninja", "kamuflaj", "ari") or g.get("kask_cam"):
            continue
        rr = 17 if tek else 13
        if goz_kapali:
            cv2.line(img, P(gx - rr + 3, gy), P(gx + rr - 3, gy), (30, 30, 30), max(2, int(3 * s)), LA)
            continue
        if g.get("goz") == "nokta":
            daire(gx, gy, 4, (20, 20, 20))
            continue
        elips(gx, gy, rr, rr + 2, (255, 255, 255))
        daire(gx + bx * 4, gy + by * 4, rr * 0.55, gr)
        daire(gx + bx * 4, gy + by * 4, rr * 0.28, (10, 10, 10))
        daire(gx + bx * 4 - 3, gy + by * 4 - 4, rr * 0.18, (255, 255, 255))
        if g.get("goz_far"):
            elips(gx, gy, rr + 3, rr + 4, (30, 30, 30), t=max(1, int(3 * s)))
    # kaşlar
    if not kafa and g.get("goz") != "nokta" and not g.get("maske"):
        e = 8 if kizgin else 0
        cv2.line(img, P(-30, -22 + e * 0.2), P(-8, -18 + e), (30, 30, 30), max(2, int(5 * s)), LA)
        cv2.line(img, P(30, -22 + e * 0.2), P(8, -18 + e), (30, 30, 30), max(2, int(5 * s)), LA)
    # ağız
    agiz = g.get("agiz", "kizgin" if kizgin else "gulumse")
    if not g.get("maske") and not g.get("maske_cerrah") and kafa not in ("cakal", "kurt", "boga", "ejder", "kus"):
        if agiz == "dis":
            elips(0, 22, 14, 8, (40, 30, 120), a0=0, a1=180)
            poly([(-8, 22), (-5, 31), (-2, 22)], (255, 255, 255))
            poly([(2, 22), (5, 31), (8, 22)], (255, 255, 255))
        elif agiz == "duz":
            cv2.line(img, P(-8, 24), P(8, 24), (30, 30, 30), max(2, int(3 * s)), LA)
        elif agiz == "sirit":
            elips(0, 18, 18, 12, (30, 30, 30), a0=10, a1=170, t=max(2, int(4 * s)))
        elif agiz == "kizgin":
            elips(0, 30, 14, 8, (40, 30, 100), a0=180, a1=360)
        else:
            elips(0, 20, 13, 9, (40, 40, 140), a0=0, a1=180)
    # yüz aksesuarları
    if g.get("sakal"):
        elips(0, 30, 40, 22, sac, a0=0, a1=180)
        elips(0, 22, 14, 6, yuz)
    if g.get("biyik"):
        elips(-9, 13, 12, 5, sac)
        elips(9, 13, 12, 5, sac)
    if g.get("gozluk"):
        for gx in (-18, 18):
            daire(gx, -2, 15, (30, 30, 30), max(2, int(3 * s)))
        cv2.line(img, P(-3, -2), P(3, -2), (30, 30, 30), max(2, int(3 * s)), LA)
    if g.get("goz_bandi"):
        daire(-18, -2, 14, (20, 20, 20))
        cv2.line(img, P(-48, -26), P(48, 10), (20, 20, 20), max(2, int(3 * s)), LA)
    if g.get("yara"):
        cv2.line(img, P(20, -30), P(32, 4), (60, 60, 160), max(2, int(3 * s)), LA)
    if g.get("civata"):
        for dx in (-52, 52):
            elips(dx, 10, 7, 5, (150, 150, 150))
    if g.get("burun"):
        poly([(-4, 2), (14, 12), (-2, 14)], _koyu(ten, 0.8))
    if g.get("burun_kirmizi"):
        daire(0, 10, 9, (40, 40, 230))
    if g.get("maske") == "ninja":
        elips(0, 8, 50, 44, sr, a0=0, a1=180)
        poly([(-50, -14), (50, -14), (50, 6), (-50, 6)], sr)
        for gx in (-18, 18):
            elips(gx, -4, 11, 6, (255, 255, 255))
            daire(gx, -4, 4, (20, 20, 20))
    if g.get("maske") == "kamuflaj":
        daire(0, 0, 50, (50, 90, 60))
        for dx, dy in ((-20, -20), (15, 10), (-10, 25), (25, -25)):
            elips(dx, dy, 12, 7, (40, 60, 40))
        for gx in (-18, 18):
            elips(gx, -2, 10, 6, (255, 255, 255))
            daire(gx, -2, 4, (20, 20, 20))
    if g.get("maske") == "ari":
        daire(0, 0, 52, (240, 240, 240))
        poly([(-30, -20), (30, -20), (30, 25), (-30, 25)], (60, 60, 60))
        for gy in (-10, 0, 10, 20):
            cv2.line(img, P(-30, gy), P(30, gy), (30, 30, 30), 1, LA)
    if g.get("maske_cerrah"):
        poly([(-30, 8), (30, 8), (26, 34), (-26, 34)], (220, 200, 150))
    if g.get("kask_cam"):
        daire(0, 0, 56, (235, 235, 235))
        elips(0, 2, 40, 32, (60, 40, 30))
        elips(-12, -8, 12, 7, (200, 160, 120))
    if g.get("kulaklik"):
        elips(0, -10, 56, 50, (40, 40, 40), a0=180, a1=360, t=max(2, int(7 * s)))
        for dx in (-54, 54):
            elips(dx, 0, 10, 16, (60, 60, 200))
    if g.get("papyon"):
        poly([(-16, 52), (0, 58), (-16, 64)], (20, 20, 20))
        poly([(16, 52), (0, 58), (16, 64)], (20, 20, 20))
    if g.get("zirh"):
        elips(0, 56, 40, 12, (180, 180, 190))
    if g.get("kulak") in ("elf", "ogre"):
        uz = 34 if g["kulak"] == "elf" else 16
        for sg in (-1, 1):
            poly([(sg * 44, -10), (sg * (50 + uz), -24 if g["kulak"] == "elf" else -4), (sg * 46, 14)], ten)
            poly([(sg * 46, -4), (sg * (48 + uz * 0.6), -16 if g["kulak"] == "elf" else -2), (sg * 46, 8)], _koyu(ten, 0.85))
    if g.get("kulak") == "maymun":
        for dx in (-52, 52):
            daire(dx, 0, 12, ten)
            daire(dx, 0, 6, _koyu(ten, 0.8))
    # şapkalar
    sapka = g.get("sapka")
    if sapka in ("kep", "kep_ters", "siperlik", "polis"):
        elips(0, -30, 48, 26, sr, a0=180, a1=360)
        poly([(-48, -30), (48, -30), (48, -24), (-48, -24)], sr)
        if sapka == "kep_ters":
            elips(-40, -30, 26, 8, sr)
        else:
            elips(30, -26, 30, 9, _koyu(sr, 0.8))
        if sapka == "siperlik":
            elips(0, -42, 48, 12, ten)
        if sapka == "polis":
            daire(0, -40, 7, (40, 200, 230))
    elif sapka == "kovboy":
        elips(0, -32, 72, 14, sr)
        elips(0, -46, 36, 24, sr, a0=180, a1=360)
        poly([(-36, -46), (36, -46), (36, -34), (-36, -34)], sr)
        poly([(-36, -38), (36, -38), (36, -34), (-36, -34)], (30, 30, 30))
    elif sapka in ("asker", "itfaiye", "baret", "boks", "sparta", "kask_kanat", "boynuz"):
        elips(0, -18, 54, 40, sr, a0=180, a1=360)
        poly([(-54, -18), (54, -18), (56, -10), (-56, -10)], _koyu(sr, 0.85))
        if sapka == "sparta":
            poly([(-6, -58), (6, -58), (40, -90), (-40, -90)], (40, 40, 200))
            poly([(-54, -18), (-44, 30), (-32, 30), (-32, -10)], sr)
            poly([(54, -18), (44, 30), (32, 30), (32, -10)], sr)
        if sapka == "kask_kanat":
            poly([(-50, -30), (-80, -60), (-60, -20)], (240, 240, 240))
            poly([(50, -30), (80, -60), (60, -20)], (240, 240, 240))
        if sapka == "boynuz":
            poly([(-48, -26), (-78, -64), (-60, -24)], (220, 230, 240))
            poly([(48, -26), (78, -64), (60, -24)], (220, 230, 240))
        if sapka == "itfaiye":
            poly([(-10, -60), (10, -60), (8, -40), (-8, -40)], (40, 200, 240))
        if sapka == "boks":
            poly([(-56, -10), (-48, 30), (-38, 30), (-40, -10)], sr)
            poly([(56, -10), (48, 30), (38, 30), (40, -10)], sr)
    elif sapka == "fes":                    # fes: kırmızı kesik koni, siyah püskül
        poly([(-30, -36), (30, -36), (24, -78), (-24, -78)], sr)
        poly([(-30, -36), (30, -36), (30, -30), (-30, -30)], _koyu(sr, 0.7))
        cv2.line(img, P(0, -78), P(22, -60), (20, 20, 20), max(2, int(5 * s)), LA)
        daire(24, -56, 6, (20, 20, 20))
    elif sapka in ("bant", "tac_band"):
        poly([(-50, -26), (50, -26), (50, -16), (-50, -16)], sr)
        if sapka == "bant":
            poly([(48, -22), (70, -10), (66, -2), (46, -16)], sr)
    elif sapka == "asci":
        poly([(-30, -30), (30, -30), (30, -50), (-30, -50)], sr)
        for dx in (-22, 0, 22):
            daire(dx, -62, 18, sr)
    elif sapka in ("hasir", "avci", "fotr", "robin"):
        elips(0, -30, 64 if sapka == "hasir" else 54, 12, sr)
        elips(0, -40, 36, 22, sr, a0=180, a1=360)
        poly([(-36, -40), (36, -40), (36, -30), (-36, -30)], sr)
        if sapka == "robin":
            poly([(20, -50), (60, -80), (30, -44)], (40, 40, 220))
        if sapka == "fotr":
            poly([(-36, -36), (36, -36), (36, -32), (-36, -32)], (40, 40, 200))
    elif sapka == "bere":
        elips(0, -24, 50, 36, sr, a0=180, a1=360)
        daire(0, -62, 10, _acik(sr, 0.4))
    elif sapka in ("buyucu", "cadi"):
        elips(0, -30, 62 if sapka == "cadi" else 50, 12, sr)
        poly([(-36, -32), (36, -32), (10, -110), (30, -120)], sr)
        if sapka == "buyucu":
            daire(5, -70, 6, (80, 230, 255))
    elif sapka == "silindir":
        elips(0, -32, 50, 10, sr)
        poly([(-30, -32), (30, -32), (30, -90), (-30, -90)], sr)
        poly([(-30, -42), (30, -42), (30, -36), (-30, -36)], (40, 40, 200))
    elif sapka == "korsan":
        poly([(-64, -30), (64, -30), (40, -70), (0, -56), (-40, -70)], sr)
        daire(0, -46, 8, (240, 240, 240))
    elif sapka == "nemes":
        poly([(-50, -30), (50, -30), (62, 40), (40, 40), (40, -12), (-40, -12), (-40, 40), (-62, 40)], sr)
        for dy in (-20, -4, 12, 28):
            cv2.line(img, P(-58, dy), P(-42, dy), (60, 60, 60), max(1, int(3 * s)), LA)
            cv2.line(img, P(42, dy), P(58, dy), (60, 60, 60), max(1, int(3 * s)), LA)
        poly([(-10, -42), (10, -42), (0, -60)], (40, 190, 240))
    elif sapka == "kondukt":
        poly([(-44, -30), (44, -30), (40, -60), (-40, -60)], sr)
        elips(26, -26, 28, 8, (30, 30, 30))
        daire(0, -46, 6, (40, 200, 240))
    elif sapka in ("tac",):
        poly([(-40, -34), (40, -34), (44, -70), (22, -50), (0, -78), (-22, -50), (-44, -70)], sr)
    elif sapka == "defne":
        for j in range(7):
            a = math.pi * (0.95 + j * 0.18)
            elips(math.cos(a) * 48, -12 + math.sin(a) * 40, 10, 5, sr, aci=math.degrees(a) + 90)
    elif sapka == "aslan":
        elips(0, -28, 58, 34, sr, a0=180, a1=360)
        for dx in (-30, 30):
            daire(dx, -56, 10, sr)
    if g.get("yuz"):
        _yuz_maske(img, g["yuz"], g, P, daire, elips, poly, s, kizgin)
    # yüz karartma (sarsılınca beyaz parlama)
    if sars:
        kat = img.copy()
        cv2.circle(kat, (x, y), r, (255, 255, 255), -1, LA)
        cv2.addWeighted(kat, 0.35, img, 0.65, 0, dst=img)


# ================================================================ tam boy karakter (kafa + kostümlü gövde)
# Hitbox hâlâ yuvarlak; ama karakter top gibi değil: kostümü, pelerini, kolları, bacakları olan küçük bir kahraman.
# (govde, alt, kol, pelerin, amblem)  renkler BGR; kol=None -> ten rengi
GOVDE = {
    "superman": ((180, 70, 30), (180, 70, 30), (180, 70, 30), (40, 40, 210), "S"),
    "spiderman": ((40, 40, 210), (170, 70, 30), (40, 40, 210), None, "orumcek"),
    "batman": ((90, 85, 85), (40, 38, 40), (90, 85, 85), (35, 32, 36), "yarasa"),
    "ironman": ((40, 40, 190), (40, 40, 190), (40, 40, 190), None, "reaktor"),
    "captainamerica": ((150, 70, 30), (150, 70, 30), (150, 70, 30), None, "yildiz"),
    "hulk": ((70, 160, 70), (120, 40, 110), None, None, "kas"),
    "thunderhammer": ((60, 60, 70), (40, 40, 45), (60, 60, 70), (40, 40, 200), "zirh"),
    "thanos": ((40, 150, 200), (120, 70, 110), None, None, "zirh"),
    "venom": ((30, 25, 28), (30, 25, 28), (30, 25, 28), None, "orumcek_b"),
    "deadpool": ((40, 30, 190), (40, 30, 190), (40, 30, 190), None, "kemer"),
    "wolverine": ((40, 190, 240), (150, 70, 30), None, None, "kemer"),
    "flash": ((40, 40, 220), (40, 40, 220), (40, 40, 220), None, "simsek"),
    "joker": ((120, 50, 120), (120, 50, 120), (120, 50, 120), None, "kravat"),
    "loki": ((60, 120, 40), (30, 30, 30), (60, 120, 40), (40, 110, 40), "zirh"),
    "aquaman": ((50, 140, 230), (60, 120, 40), None, None, "pul"),
    "cyclops": ((150, 70, 40), (150, 70, 40), (150, 70, 40), None, "x"),
    "odin": ((70, 70, 80), (50, 50, 60), (70, 70, 80), (40, 40, 140), "zirh"),
    "goku": ((40, 140, 245), (40, 140, 245), None, None, "kemer"),
    "vegeta": ((150, 70, 30), (150, 70, 30), (240, 240, 240), None, "zirh"),
    "naruto": ((40, 140, 245), (40, 140, 245), (40, 140, 245), None, "kemer"),
    "darthvader": ((30, 30, 30), (30, 30, 30), (30, 30, 30), (25, 25, 25), "panel"),
    "harrypotter": ((40, 35, 35), (40, 35, 35), (40, 35, 35), (40, 35, 35), "kravat"),
}


def _govde_renk(k):
    g = k.get("gor", {})
    if k["id"] in GOVDE:
        return GOVDE[k["id"]]
    c = tuple(int(v) for v in k["renk"])
    pel = (30, 20, 100) if g.get("pelerin") else None
    return (c, _koyu(c, 0.6), None if g.get("kas") else c, pel, None)


def _kapsul(img, a, b, r, renk, kenar=(20, 20, 20)):
    import cv2
    LA = cv2.LINE_AA
    a, b = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
    cv2.line(img, a, b, kenar, int(r * 2 + 5), LA)
    cv2.line(img, a, b, renk, int(r * 2), LA)
    cv2.circle(img, b, int(r + 2), kenar, -1, LA)
    cv2.circle(img, b, int(r), renk, -1, LA)


def tam_karakter_ciz(img, k, x, y, r, evre=0, goz_kapali=False, bakis=(0.0, 0.0), sars=False, kizgin=False,
                     t=0.0, yon=(1.0, 0.0), hedef=None, hareket=1.0, vahsi=False) -> None:
    """Hitbox r yarıçaplı daire; içine sığan tam boy kahraman: pelerin, bacaklar (koşar), gövde+amblem, kollar, büyük kafa."""
    import cv2
    LA = cv2.LINE_AA
    g = k.get("gor", {})
    if g.get("top"):
        karakter_ciz(img, k, x, y, r, evre, goz_kapali, bakis, sars, kizgin)
        return
    gov, alt, kol, pel, amb = _govde_renk(k)
    ten = tuple(int(v) for v in g["ten_renk"]) if g.get("ten_renk") else TEN[g.get("ten", 1) % len(TEN)]
    kol = kol or ten
    s = r / 60.0
    kas = 1.25 if g.get("kas") else 1.0
    yx = 1.0 if yon[0] >= 0 else -1.0     # baktığı yön (sağ/sol)
    adim = math.sin(t * 16) * hareket
    gx, gy = x, y + int(16 * s)            # gövde merkezi
    # yer gölgesi (hitbox)
    cv2.ellipse(img, (x, y + int(r * 0.9)), (int(r * 0.85), int(r * 0.24)), 0, 0, 360, (22, 19, 18), -1, LA)
    # pelerin (harekete göre dalgalanır)
    if pel:
        dal = math.sin(t * 9) * 6 * s
        pts = np.array([(gx - 22 * s * kas, gy - 20 * s), (gx + 22 * s * kas, gy - 20 * s),
                        (gx + 34 * s * kas - yx * 14 * s + dal, gy + 46 * s), (gx - 34 * s * kas - yx * 14 * s - dal, gy + 46 * s)], np.int32)
        cv2.fillPoly(img, [pts], (20, 20, 20), LA)
        pts2 = np.array([(p[0], p[1] - 3) for p in pts], np.int32)
        cv2.fillPoly(img, [pts2], pel, LA)
    # bacaklar (koşma)
    for sg, faz in ((-1, adim), (1, -adim)):
        a = (gx + sg * 10 * s * kas, gy + 18 * s)
        b = (gx + sg * 12 * s * kas + faz * 9 * s, gy + 42 * s)
        _kapsul(img, a, b, 8 * s * kas, alt)
    # gövde
    gw, gh = 25 * s * kas, 26 * s
    govde = np.array([(gx - gw, gy - gh), (gx + gw, gy - gh), (gx + gw * 0.78, gy + gh), (gx - gw * 0.78, gy + gh)], np.int32)
    cv2.fillPoly(img, [govde], (20, 20, 20), LA)
    ic = np.array([(gx - gw + 3, gy - gh + 3), (gx + gw - 3, gy - gh + 3), (gx + gw * 0.78 - 3, gy + gh - 2),
                   (gx - gw * 0.78 + 3, gy + gh - 2)], np.int32)
    cv2.fillPoly(img, [ic], gov, LA)
    cv2.fillPoly(img, [np.array([(gx + gw * 0.2, gy - gh + 4), (gx + gw - 4, gy - gh + 4), (gx + gw * 0.76 - 4, gy + gh - 3),
                                 (gx + gw * 0.3, gy + gh - 3)], np.int32)], _koyu(gov, 0.82), LA)   # gölge yarısı
    _amblem(img, amb, gx, gy, s, gov, t)
    # kollar: arka kol sallanır, ön kol rakibe uzanır
    om_y = gy - gh + 6 * s
    for sg in (-1, 1):
        om = (gx + sg * (gw + 2 * s), om_y)
        if hedef is not None and sg == yx:
            hv = np.array(hedef, float) - np.array(om, float)
            hv = hv / max(1e-6, float(np.linalg.norm(hv)))
            el = (om[0] + hv[0] * 26 * s, om[1] + hv[1] * 26 * s)
        else:
            el = (om[0] + sg * 6 * s, om[1] + 22 * s - adim * sg * 6 * s)
        _kapsul(img, om, el, 7 * s * kas, kol)
        cv2.circle(img, (int(el[0]), int(el[1])), int(8 * s * kas), ten if kol != ten else _acik(ten, 0.1), -1, LA)
    # kafa (gövdenin üstünde, büyük)
    kr = int(r * 0.6)
    kk = k if not g.get("pelerin") else {**k, "gor": {**g, "pelerin": False}}
    karakter_ciz(img, kk, x, y - int(32 * s), kr, evre, goz_kapali, bakis, sars, kizgin)
    if vahsi:   # kan çanağı gözler
        for sg in (-1, 1):
            cv2.circle(img, (x + int(sg * kr * 0.36), y - int(32 * s) - int(kr * 0.05)), max(2, int(kr * 0.16)), (30, 30, 230), -1, LA)


def _amblem(img, amb, x, y, s, gov, t):
    import cv2
    LA = cv2.LINE_AA
    if not amb:
        return
    if amb == "S":
        pts = np.array([(x - 14 * s, y - 14 * s), (x + 14 * s, y - 14 * s), (x + 18 * s, y - 6 * s), (x, y + 16 * s), (x - 18 * s, y - 6 * s)],
                       np.int32)
        cv2.fillPoly(img, [pts], (40, 220, 250), LA)
        cv2.polylines(img, [pts], True, (40, 40, 210), 2, LA)
        koy(img, yazi("S", int(20 * s) + 6, (40, 40, 210), 0), x, y - 2 * s)
    elif amb in ("orumcek", "orumcek_b"):
        c = (25, 25, 25) if amb == "orumcek" else (240, 240, 240)
        cv2.ellipse(img, (int(x), int(y - 4 * s)), (int(5 * s), int(8 * s)), 0, 0, 360, c, -1, LA)
        for sg in (-1, 1):
            for j in range(4):
                a = (x + sg * 3 * s, y - 6 * s + j * 3 * s)
                b = (x + sg * 16 * s, y - 16 * s + j * 8 * s)
                cv2.line(img, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), c, max(1, int(2 * s)), LA)
    elif amb == "yarasa":
        cv2.ellipse(img, (int(x), int(y - 4 * s)), (int(18 * s), int(10 * s)), 0, 0, 360, (40, 220, 250), -1, LA)
        pts = np.array([(x - 15 * s, y - 4 * s), (x - 6 * s, y - 9 * s), (x - 2 * s, y - 12 * s), (x + 2 * s, y - 12 * s), (x + 6 * s, y - 9 * s),
                        (x + 15 * s, y - 4 * s), (x + 4 * s, y), (x, y + 3 * s), (x - 4 * s, y)], np.int32)
        cv2.fillPoly(img, [pts], (25, 25, 25), LA)
    elif amb == "reaktor":
        cv2.circle(img, (int(x), int(y - 6 * s)), int(9 * s), (255, 240, 200), -1, LA)
        cv2.circle(img, (int(x), int(y - 6 * s)), int(9 * s), (120, 120, 120), 2, LA)
        cv2.circle(img, (int(x), int(y - 6 * s)), int(4 * s), (255, 255, 255), -1, LA)
    elif amb == "yildiz":
        pts = [(x + math.cos(-math.pi / 2 + j * 4 * math.pi / 5) * 13 * s, y - 4 * s + math.sin(-math.pi / 2 + j * 4 * math.pi / 5) * 13 * s)
               for j in range(5)]
        cv2.circle(img, (int(x), int(y - 4 * s)), int(15 * s), (240, 240, 240), -1, LA)
        cv2.fillPoly(img, [np.array(pts, np.int32)], (150, 70, 30), LA)
        for j in range(3):
            cv2.line(img, (int(x - 20 * s), int(y + 8 * s + j * 5 * s)), (int(x + 20 * s), int(y + 8 * s + j * 5 * s)),
                     (40, 40, 200) if j % 2 == 0 else (240, 240, 240), max(1, int(3 * s)), LA)
    elif amb == "simsek":
        cv2.circle(img, (int(x), int(y - 4 * s)), int(13 * s), (245, 245, 245), -1, LA)
        pts = np.array([(x + 4 * s, y - 16 * s), (x - 7 * s, y - 2 * s), (x, y - 2 * s), (x - 4 * s, y + 9 * s), (x + 7 * s, y - 6 * s), (x, y - 6 * s)],
                       np.int32)
        cv2.fillPoly(img, [pts], (40, 210, 250), LA)
    elif amb == "kas":
        for sg in (-1, 1):
            cv2.ellipse(img, (int(x + sg * 9 * s), int(y - 8 * s)), (int(9 * s), int(6 * s)), 0, 0, 180, _koyu(gov, 0.7), 2, LA)
        for j in range(3):
            cv2.line(img, (int(x - 6 * s), int(y + j * 6 * s)), (int(x + 6 * s), int(y + j * 6 * s)), _koyu(gov, 0.7), 2, LA)
    elif amb == "zirh":
        cv2.rectangle(img, (int(x - 16 * s), int(y - 18 * s)), (int(x + 16 * s), int(y + 4 * s)), _acik(gov, 0.35), 2, LA)
        cv2.circle(img, (int(x), int(y - 7 * s)), int(5 * s), (40, 200, 240), -1, LA)
    elif amb == "kemer":
        cv2.rectangle(img, (int(x - 22 * s), int(y + 12 * s)), (int(x + 22 * s), int(y + 18 * s)), (30, 30, 30), -1)
        cv2.rectangle(img, (int(x - 5 * s), int(y + 11 * s)), (int(x + 5 * s), int(y + 19 * s)), (40, 200, 240), -1)
    elif amb == "kravat":
        pts = np.array([(x - 4 * s, y - 20 * s), (x + 4 * s, y - 20 * s), (x + 6 * s, y + 8 * s), (x, y + 14 * s), (x - 6 * s, y + 8 * s)], np.int32)
        cv2.fillPoly(img, [pts], (60, 170, 60), LA)
    elif amb == "pul":
        for j in range(3):
            for i in range(-2, 3):
                cv2.ellipse(img, (int(x + i * 8 * s), int(y - 12 * s + j * 9 * s)), (int(5 * s), int(4 * s)), 0, 0, 180,
                            _koyu(gov, 0.7), 1, LA)
    elif amb == "x":
        cv2.circle(img, (int(x), int(y - 4 * s)), int(12 * s), (40, 200, 240), -1, LA)
        cv2.line(img, (int(x - 7 * s), int(y - 11 * s)), (int(x + 7 * s), int(y + 3 * s)), (25, 25, 25), max(2, int(4 * s)), LA)
        cv2.line(img, (int(x + 7 * s), int(y - 11 * s)), (int(x - 7 * s), int(y + 3 * s)), (25, 25, 25), max(2, int(4 * s)), LA)
    elif amb == "panel":
        cv2.rectangle(img, (int(x - 10 * s), int(y - 12 * s)), (int(x + 10 * s), int(y + 2 * s)), (90, 90, 90), -1)
        for j, c in enumerate(((40, 40, 220), (60, 200, 60), (220, 120, 40))):
            cv2.circle(img, (int(x - 5 * s + j * 5 * s), int(y - 5 * s)), max(1, int(2 * s)), c, -1, LA)


def _yuz_maske(img, tur, g, P, daire, elips, poly, s, kizgin) -> None:
    """Tam yüz maskeleri / kaskları (zırhlı kahraman, örümcek, yarasa, kaptan, iskelet ateş, siyah simbiyot...)."""
    import cv2
    LA = cv2.LINE_AA
    K = (22, 22, 22)
    kal = max(2, int(3 * s))
    ana = tuple(int(v) for v in g.get("yuz_renk", (40, 40, 200)))

    def goz_cift(c, w=12, h=6, dy=-6, egim=10):
        for sg in (-1, 1):
            poly([(sg * 30, dy - h), (sg * 8, dy - h + egim * 0.3), (sg * 8, dy + h), (sg * 30, dy + h - egim * 0.4)], c)
    if tur == "demir":   # zırhlı kahraman: kırmızı kask + altın yüz plakası
        daire(0, 0, 50, ana)
        elips(-12, -18, 26, 16, _acik(ana, 0.3))
        poly([(-34, -22), (34, -22), (32, 24), (14, 44), (-14, 44), (-32, 24)], (40, 190, 235))
        poly([(-34, -22), (34, -22), (32, 24), (14, 44), (-14, 44), (-32, 24)], K, kal)
        goz_cift((255, 250, 210), dy=-6)
        cv2.line(img, P(-12, 28), P(12, 28), K, kal, LA)
    elif tur == "orumcek":
        daire(0, 0, 50, ana)
        for j in range(8):
            a = j * math.pi / 4
            cv2.line(img, P(0, 4), P(math.cos(a) * 50, 4 + math.sin(a) * 50), (25, 25, 60), max(1, int(2 * s)), LA)
        for rr in (16, 30, 44):
            cv2.circle(img, P(0, 4), max(2, int(rr * s)), (25, 25, 60), max(1, int(2 * s)), LA)
        for sg in (-1, 1):
            pts = [(sg * 6, -14), (sg * 34, -24), (sg * 38, -4), (sg * 22, 10)]
            poly(pts, (245, 245, 245))
            poly(pts, K, kal + 1)
    elif tur == "yarasa":   # kara pelerinli yarasa kahraman: üst yarı kukuleta + kulaklar
        poly([(-46, -24), (-40, -70), (-24, -40), (24, -40), (40, -70), (46, -24)], ana)
        elips(0, -4, 51, 40, ana, a0=180, a1=360)
        poly([(-51, -6), (51, -6), (40, 14), (-40, 14)], ana)
        goz_cift((245, 245, 245), h=4, dy=-4)
        cv2.line(img, P(-10, 30), P(10, 28), K, kal, LA)
    elif tur == "kaptan":   # mavi kask, beyaz A, kanatlar
        elips(0, -6, 51, 44, ana, a0=180, a1=360)
        poly([(-51, -8), (51, -8), (44, 12), (-44, 12)], ana)
        for sg in (-1, 1):
            poly([(sg * 44, -20), (sg * 62, -34), (sg * 58, -16), (sg * 64, -10), (sg * 46, -6)], (245, 245, 245))
        poly([(-9, -26), (0, -46), (9, -26), (5, -26), (0, -36), (-5, -26)], (245, 245, 245))
        goz_cift((245, 245, 245), h=5, dy=-1, egim=0)
        for sg in (-1, 1):
            daire(sg * 17, 0, 5, (60, 40, 30))
    elif tur == "flash":   # kırmızı başlık, açık çene, yanlarda sarı şimşek
        elips(0, -2, 51, 46, ana, a0=180, a1=360)
        poly([(-51, -4), (51, -4), (40, 12), (-40, 12)], ana)
        for sg in (-1, 1):
            poly([(sg * 44, -30), (sg * 66, -40), (sg * 54, -24), (sg * 70, -22), (sg * 48, -10)], (40, 210, 250))
        goz_cift((245, 245, 245), h=5, dy=-2, egim=6)
    elif tur == "karinca":   # kırmızı kask, gümüş ağızlık, iki anten, büyük gözlük
        daire(0, 0, 50, ana)
        poly([(-30, 14), (30, 14), (22, 44), (-22, 44)], (190, 190, 200))
        for dx in (-12, 0, 12):
            cv2.line(img, P(dx, 18), P(dx, 40), K, max(1, int(2 * s)), LA)
        for sg in (-1, 1):
            cv2.line(img, P(sg * 20, -42), P(sg * 34, -80), K, kal, LA)
            daire(sg * 34, -80, 5, ana)
            daire(sg * 18, -8, 15, K)
            daire(sg * 18, -8, 11, (120, 120, 230))
            daire(sg * 14, -12, 4, (255, 255, 255))
    elif tur == "deadpool":
        daire(0, 0, 50, ana)
        for sg in (-1, 1):
            elips(sg * 20, -6, 18, 16, K)
            elips(sg * 20, -6, 8, 5, (245, 245, 245))
    elif tur == "kurukafa":   # alevli kafatası
        for j, dx in enumerate((-40, -20, 0, 20, 40)):
            poly([(dx - 14, -30), (dx, -80 - 10 * (j % 2)), (dx + 14, -30)], (40, 140, 255))
            poly([(dx - 7, -32), (dx, -60), (dx + 7, -32)], (120, 230, 255))
        daire(0, -4, 46, (235, 235, 240))
        poly([(-30, 20), (30, 20), (24, 46), (-24, 46)], (235, 235, 240))
        for sg in (-1, 1):
            elips(sg * 18, -6, 13, 15, K)
            daire(sg * 18, -6, 4, (40, 140, 255))
        poly([(-5, 8), (5, 8), (0, 18)], K)
        for dx in (-16, -6, 4, 14):
            cv2.line(img, P(dx, 26), P(dx, 40), K, max(1, int(2 * s)), LA)
    elif tur == "simbiyot":   # siyah simbiyot: dev beyaz gözler + sivri dişli sırıtış
        daire(0, 0, 50, (30, 25, 25))
        elips(-12, -18, 26, 14, (70, 60, 60))
        for sg in (-1, 1):
            poly([(sg * 6, -10), (sg * 42, -34), (sg * 40, -6), (sg * 18, 6)], (245, 245, 245))
        poly([(-34, 14), (34, 14), (24, 36), (-24, 36)], (245, 245, 245))
        for dx in range(-30, 31, 10):
            poly([(dx - 5, 14), (dx + 5, 14), (dx, 25)], (30, 25, 25))
            poly([(dx - 5, 36), (dx + 5, 36), (dx, 26)], (30, 25, 25))
    elif tur == "mando":   # kask, T vizör (renk verilmezse gümüş)
        km = tuple(int(v) for v in g.get("yuz_renk", (185, 185, 195)))
        daire(0, 0, 50, km)
        elips(-12, -18, 26, 16, _acik(km, 0.4))
        poly([(-36, -14), (36, -14), (36, -2), (8, -2), (8, 34), (-8, 34), (-8, -2), (-36, -2)], K)
    elif tur == "ninja_maske":   # alt yüz maskesi (gözler açık)
        poly([(-50, 4), (50, 4), (40, 34), (0, 50), (-40, 34)], ana)
    elif tur == "goz_bandi_siyah":   # gözleri kapatan siyah bant
        poly([(-50, -16), (50, -16), (50, 4), (-50, 4)], K)
    elif tur == "tilki":   # turuncu tilki maskesi çizgileri (yüzde bıyık çizgileri)
        for sg in (-1, 1):
            for dy in (6, 14, 22):
                cv2.line(img, P(sg * 22, dy), P(sg * 40, dy - 2), K, max(1, int(2 * s)), LA)
    elif tur == "kral_kas":   # mor dev yüz (çene çizgileri)
        for dx in (-14, -5, 5, 14):
            cv2.line(img, P(dx, 26), P(dx, 42), _koyu(ana, 0.5), max(1, int(3 * s)), LA)
    if kizgin and tur in ("demir", "kaptan"):
        pass


IKON = {"snowball": "kar", "slime": "damla", "swapper": "parilti", "tether": "kanca", "pinball": "hiz", "bubble": "damla", "ivy": "diken", "glass": "parilti", "echo": "hiz", "discoball": "parilti", "puffball": "bomba", "shellball": "hiz", "darkball": "hayalet", "spintop": "hiz", "rink": "kar", "hedgehog": "diken", "minigolf": "hiz", "scales": "parilti", "spring": "hiz", "broom": "hiz", "windup": "hiz", "popcorn": "bomba", "matryoshka": "klon", "kaleidoscope": "parilti", "moonball": "hayalet", "giftbox": "parilti", "cueball": "hiz", "puzzle": "klon", "snowglobe": "kar", "musicbox": "parilti", "campfire": "alev", "shadowball": "hayalet", "yarn": "kanca", "sponge": "damla", "sunflower": "diken", "piggy": "parilti", "origami": "parilti", "lens": "parilti", "paintball": "damla", "rewind": "saat", "lasergrid": "simsek", "hotpotato": "bomba", "raincloud": "damla", "mole": "diken", "magma": "alev", "anchor": "capa", "hook": "kanca", "ricochet": "hiz", "ghost": "hayalet", "splitter": "klon", "lightning": "simsek", "bomb": "bomba", "mine": "mayin", "grenade": "bomba", "fire": "alev", "ice": "kar",
        "poison": "kafatasi", "acid": "damla", "magnet": "miknatis", "blackhole": "girdap", "shield": "kalkan",
        "mirror": "ayna", "clone": "klon", "bee": "ari", "giant": "yukari", "speed": "hiz", "vampire": "kalp",
        "thorns": "diken", "spikes": "diken", "conductor": "ray", "builder": "tugla", "teleport": "parilti", "dice": "zar",
        "shrink": "asagi", "time": "saat", "healer": "arti", "laser": "goz", "sniper": "hedef", "pistol": "hedef",
        "shotgun": "hedef", "hammer": "yumruk", "boomerang": "v", "yoyo": "yoyo"}


def top_yuz(img, x, y, r, goz_kapali=False, bakis=(0.0, 0.0), sars=False, kizgin=False, ifade="", agiz=True) -> None:
    """Topa azıcık kişilik: iki iri göz (gidiş yönüne bakar, göz kırpar), kızınca kaşlar çatılır,
    darbe yiyince gözler > < olur, kazanınca ^ ^ güler."""
    import cv2
    LA = cv2.LINE_AA
    K = (25, 22, 22)
    kal = max(2, int(r * 0.07))
    bx, by = float(bakis[0]), float(bakis[1])
    n = math.hypot(bx, by)
    if n > 1e-6:
        bx, by = bx / n, by / n
    gy = int(y - r * 0.12)
    for sg in (-1, 1):
        gx = int(x + sg * r * 0.3)
        rx, ry = int(r * 0.19), int(r * 0.24)
        if ifade == "mutlu":                       # ^ ^
            cv2.ellipse(img, (gx, gy + ry // 3), (rx, ry), 0, 200, 340, K, kal + 1, LA)
        elif sars:                                 # > <
            d = int(r * 0.15)
            cv2.polylines(img, [np.array([(gx - sg * d, gy - d), (gx + sg * d, gy), (gx - sg * d, gy + d)], np.int32)],
                          False, K, kal + 1, LA)
        elif goz_kapali:
            cv2.ellipse(img, (gx, gy), (rx, ry // 3), 0, 0, 180, K, kal, LA)
        else:
            cv2.ellipse(img, (gx, gy), (rx, ry), 0, 0, 360, (255, 255, 255), -1, LA)
            cv2.ellipse(img, (gx, gy), (rx, ry), 0, 0, 360, K, kal, LA)
            px, py = int(gx + bx * rx * 0.42), int(gy + by * ry * 0.38)
            cv2.circle(img, (px, py), max(2, int(r * 0.105)), K, -1, LA)
            cv2.circle(img, (px - int(r * 0.04), py - int(r * 0.05)), max(1, int(r * 0.035)), (255, 255, 255), -1, LA)
        if kizgin and ifade != "mutlu":            # çatık kaş
            cv2.line(img, (int(gx - sg * r * 0.22), int(gy - r * 0.36)), (int(gx + sg * r * 0.16), int(gy - r * 0.24)),
                     K, kal + 2, LA)
    if not agiz:
        return
    my = int(y + r * 0.36)
    if ifade == "mutlu":
        cv2.ellipse(img, (x, my - int(r * 0.06)), (int(r * 0.26), int(r * 0.2)), 0, 0, 180, K, -1, LA)
        cv2.ellipse(img, (x, my + int(r * 0.06)), (int(r * 0.12), int(r * 0.06)), 0, 0, 360, (90, 90, 230), -1, LA)
    elif sars:
        cv2.ellipse(img, (x, my), (int(r * 0.1), int(r * 0.13)), 0, 0, 360, K, -1, LA)
    elif kizgin:
        cv2.line(img, (int(x - r * 0.14), my), (int(x + r * 0.14), my - int(r * 0.03)), K, kal, LA)
    else:
        cv2.ellipse(img, (x, my - int(r * 0.06)), (int(r * 0.13), int(r * 0.08)), 0, 15, 165, K, kal, LA)


def ikon_ciz(img, ad, x, y, r) -> None:
    """Topun üstünde yeteneğini anlatan beyaz simge."""
    import cv2
    if not ad:
        return
    LA = cv2.LINE_AA
    s = r / 60.0
    B = (255, 255, 255)
    K = (30, 30, 30)
    kal = max(2, int(5 * s))

    def P(dx, dy):
        return (int(x + dx * s), int(y + dy * s))

    def poly(pts, c=B):
        arr = np.array([P(a, b) for a, b in pts], np.int32)
        cv2.fillPoly(img, [arr], K, LA)
        cv2.polylines(img, [arr], True, K, kal + 3, LA)
        cv2.fillPoly(img, [arr], c, LA)
    if ad == "simsek":
        poly([(-6, -30), (14, -30), (2, -4), (16, -4), (-12, 32), (-2, 4), (-16, 4)], (80, 240, 255))
    elif ad in ("bomba", "mayin"):
        cv2.circle(img, P(0, 4), int(20 * s), K, -1, LA)
        cv2.line(img, P(10, -12), P(18, -24), (80, 200, 255), kal, LA)
    elif ad == "alev":
        poly([(-16, 20), (-18, -2), (-6, -12), (-4, -30), (10, -10), (16, -18), (18, 6), (8, 22)], (60, 200, 255))
    elif ad == "kar":
        for a in range(3):
            aa = a * math.pi / 3
            cv2.line(img, P(-24 * math.cos(aa), -24 * math.sin(aa)), P(24 * math.cos(aa), 24 * math.sin(aa)), B, kal, LA)
    elif ad == "capa":
        for kk_, c_ in ((kal + 4, K), (kal, B)):
            cv2.line(img, P(0, -26), P(0, 22), c_, kk_, LA)
            cv2.line(img, P(-12, -14), P(12, -14), c_, kk_, LA)
            cv2.ellipse(img, P(0, 6), (int(20 * s), int(16 * s)), 0, 10, 170, c_, kk_, LA)
        cv2.circle(img, P(0, -30), int(6 * s), B, kal, LA)
    elif ad == "hayalet":
        poly([(-18, 24), (-18, -6), (-12, -20), (0, -26), (12, -20), (18, -6), (18, 24), (10, 16), (4, 24), (-4, 16),
              (-10, 24)])
        cv2.circle(img, P(-7, -6), max(2, int(4 * s)), K, -1, LA)
        cv2.circle(img, P(7, -6), max(2, int(4 * s)), K, -1, LA)
    elif ad == "kanca":
        for kk_, c_ in ((kal + 4, K), (kal, B)):
            cv2.line(img, P(4, -28), P(4, 10), c_, kk_, LA)
            cv2.ellipse(img, P(-6, 10), (int(10 * s), int(12 * s)), 0, 0, 180, c_, kk_, LA)
        cv2.circle(img, P(4, -30), int(5 * s), B, kal, LA)
    elif ad == "kafatasi":
        cv2.circle(img, P(0, -4), int(18 * s), B, -1, LA)
        cv2.rectangle(img, P(-10, 8), P(10, 20), B, -1)
        cv2.circle(img, P(-7, -4), int(5 * s), K, -1, LA)
        cv2.circle(img, P(7, -4), int(5 * s), K, -1, LA)
    elif ad == "damla":
        poly([(0, -26), (14, 6), (0, 20), (-14, 6)], (120, 255, 160))
    elif ad == "miknatis":
        cv2.ellipse(img, P(0, 2), (int(18 * s), int(18 * s)), 0, 0, 180, B, kal * 2, LA)
        cv2.line(img, P(-18, 2), P(-18, -18), (60, 60, 230), kal * 2, LA)
        cv2.line(img, P(18, 2), P(18, -18), (230, 120, 60), kal * 2, LA)
    elif ad == "girdap":
        for j in range(3):
            cv2.ellipse(img, P(0, 0), (int((24 - j * 7) * s), int((24 - j * 7) * s)), j * 70, 0, 260, B, kal, LA)
    elif ad == "kalkan":
        poly([(-18, -22), (18, -22), (16, 6), (0, 24), (-16, 6)])
    elif ad == "ayna":
        cv2.ellipse(img, P(0, 0), (int(16 * s), int(24 * s)), 0, 0, 360, B, kal, LA)
        cv2.line(img, P(-6, -10), P(4, 0), B, kal, LA)
    elif ad == "klon":
        cv2.circle(img, P(-10, 0), int(12 * s), B, kal, LA)
        cv2.circle(img, P(10, 0), int(12 * s), B, kal, LA)
    elif ad == "ari":
        cv2.ellipse(img, P(0, 4), (int(18 * s), int(13 * s)), 0, 0, 360, (40, 210, 250), -1, LA)
        cv2.line(img, P(-4, -8), P(-4, 16), K, kal, LA)
        cv2.line(img, P(6, -8), P(6, 16), K, kal, LA)
    elif ad in ("yukari", "asagi"):
        sg = -1 if ad == "yukari" else 1
        poly([(0, 26 * sg), (18, 4 * sg), (7, 4 * sg), (7, -22 * sg), (-7, -22 * sg), (-7, 4 * sg), (-18, 4 * sg)])
    elif ad == "hiz":
        for dx in (-12, 6):
            cv2.polylines(img, [np.array([P(dx, -16), P(dx + 12, 0), P(dx, 16)], np.int32)], False, B, kal + 1, LA)
    elif ad == "kalp":
        cv2.circle(img, P(-8, -6), int(10 * s), (80, 80, 255), -1, LA)
        cv2.circle(img, P(8, -6), int(10 * s), (80, 80, 255), -1, LA)
        cv2.fillPoly(img, [np.array([P(-17, -2), P(17, -2), P(0, 20)], np.int32)], (80, 80, 255), LA)
    elif ad == "diken":
        pts = [(math.cos(j * math.pi / 5) * (24 if j % 2 == 0 else 10), math.sin(j * math.pi / 5) * (24 if j % 2 == 0 else 10))
               for j in range(10)]
        poly(pts)
    elif ad == "ray":   # önden lokomotif
        cv2.rectangle(img, P(-30, -32), P(30, 26), B, -1, LA)
        cv2.rectangle(img, P(-20, -24), P(20, -4), K, -1, LA)
        cv2.circle(img, P(0, 12), max(2, int(8 * s)), K, -1, LA)
        poly([(-36, 26), (36, 26), (44, 42), (-44, 42)])
        cv2.rectangle(img, P(-10, -46), P(10, -32), B, -1, LA)
    elif ad == "tugla":
        cv2.rectangle(img, P(-20, -14), P(20, 14), B, kal, LA)
        cv2.line(img, P(-20, 0), P(20, 0), B, kal, LA)
        cv2.line(img, P(0, -14), P(0, 0), B, kal, LA)
    elif ad == "parilti":
        poly([(0, -26), (6, -6), (26, 0), (6, 6), (0, 26), (-6, 6), (-26, 0), (-6, -6)])
    elif ad == "zar":
        cv2.rectangle(img, P(-18, -18), P(18, 18), B, -1)
        for dx, dy in ((-9, -9), (9, 9), (0, 0)):
            cv2.circle(img, P(dx, dy), max(2, int(4 * s)), K, -1, LA)
    elif ad == "saat":
        cv2.circle(img, P(0, 0), int(22 * s), B, kal, LA)
        cv2.line(img, P(0, 0), P(0, -14), B, kal, LA)
        cv2.line(img, P(0, 0), P(10, 4), B, kal, LA)
    elif ad == "arti":
        cv2.rectangle(img, P(-6, -20), P(6, 20), B, -1)
        cv2.rectangle(img, P(-20, -6), P(20, 6), B, -1)
    elif ad == "goz":
        cv2.ellipse(img, P(0, 0), (int(22 * s), int(12 * s)), 0, 0, 360, B, -1, LA)
        cv2.circle(img, P(0, 0), int(8 * s), (200, 60, 200), -1, LA)
    elif ad == "hedef":
        cv2.circle(img, P(0, 0), int(18 * s), B, kal, LA)
        cv2.line(img, P(-26, 0), P(26, 0), B, kal, LA)
        cv2.line(img, P(0, -26), P(0, 26), B, kal, LA)
    elif ad == "yumruk":
        cv2.rectangle(img, P(-16, -12), P(16, 14), B, -1)
        for dx in (-10, 0, 10):
            cv2.line(img, P(dx, -12), P(dx, 2), K, max(1, kal // 2), LA)
    elif ad == "v":
        cv2.polylines(img, [np.array([P(-20, -10), P(0, 14), P(20, -10)], np.int32)], False, B, kal + 3, LA)
    elif ad == "yoyo":
        cv2.circle(img, P(0, 4), int(16 * s), B, -1, LA)
        cv2.line(img, P(0, 4), P(0, -26), B, kal, LA)


# ================================================================ silahlar / mermiler / alanlar
def silah_ciz(img, sekil, bas, uc, kalin, renk) -> None:
    import cv2
    LA = cv2.LINE_AA
    bas, uc = (int(bas[0]), int(bas[1])), (int(uc[0]), int(uc[1]))
    yon = np.array(uc, float) - np.array(bas, float)
    uz = float(np.linalg.norm(yon)) or 1.0
    n = yon / uz
    dik = np.array([-n[1], n[0]])

    def nokta(t, d=0.0):
        p = np.array(bas, float) + n * uz * t + dik * d
        return (int(p[0]), int(p[1]))
    if sekil in ("kilic", "katana", "bicak"):
        kal = 9 if sekil == "katana" else 14
        cv2.line(img, nokta(0.18), uc, (30, 30, 30), kal + 7, LA)
        cv2.line(img, nokta(0.18), uc, (235, 235, 240), kal, LA)
        cv2.line(img, nokta(0.2), nokta(0.95), (255, 255, 255), max(2, kal // 4), LA)
        cv2.line(img, nokta(0.16, -18), nokta(0.16, 18), (40, 120, 200), 9, LA)
        cv2.line(img, bas, nokta(0.15), (40, 60, 90), 9, LA)
    elif sekil in ("mizrak", "dirgen", "asa", "sopa", "olta", "paspas", "boru", "golf", "beyzbol"):
        rk = {"mizrak": (40, 80, 130), "dirgen": (40, 90, 140), "asa": (40, 190, 240), "sopa": (40, 160, 230),
              "olta": (60, 60, 60), "paspas": (60, 120, 170), "boru": (150, 150, 150), "golf": (190, 190, 190),
              "beyzbol": (80, 160, 210)}[sekil]
        kal = {"olta": 4, "golf": 6, "beyzbol": 14, "boru": 14}.get(sekil, 10)
        cv2.line(img, bas, uc, (25, 25, 25), kal + 6, LA)
        cv2.line(img, bas, uc, rk, kal, LA)
        if sekil == "mizrak":
            cv2.fillPoly(img, [np.array([nokta(1.0, -14), nokta(1.16), nokta(1.0, 14)], np.int32)], (220, 220, 230), LA)
        elif sekil == "dirgen":
            for d in (-14, 0, 14):
                cv2.line(img, nokta(1.0, d), nokta(1.14, d), (200, 200, 210), 5, LA)
            cv2.line(img, nokta(1.0, -14), nokta(1.0, 14), (200, 200, 210), 5, LA)
        elif sekil == "sopa":
            cv2.line(img, nokta(0.0), nokta(0.08), (40, 40, 200), kal + 2, LA)
            cv2.line(img, nokta(0.92), uc, (40, 40, 200), kal + 2, LA)
        elif sekil == "asa":
            cv2.circle(img, uc, 14, (40, 190, 240), 5, LA)
        elif sekil == "olta":
            cv2.circle(img, uc, 8, (200, 200, 200), 3, LA)
        elif sekil == "paspas":
            cv2.ellipse(img, uc, (26, 12), math.degrees(math.atan2(n[1], n[0])) + 90, 0, 360, (200, 220, 230), -1, LA)
        elif sekil == "golf":
            cv2.line(img, uc, nokta(1.0, 22), (220, 220, 220), 10, LA)
    elif sekil == "kazma":               # madenci kazması: tahta sap, ucunda iki yana sivri demir
        cv2.line(img, bas, nokta(0.9), (25, 25, 25), 14, LA)
        cv2.line(img, bas, nokta(0.9), (60, 110, 160), 9, LA)
        pts_ = np.array([nokta(0.84, -38), nokta(0.95, -16), nokta(0.97, 0), nokta(0.95, 16), nokta(0.84, 38),
                         nokta(0.9, 14), nokta(0.9, -14)], np.int32)
        cv2.fillPoly(img, [pts_], (150, 150, 160), LA)
        cv2.polylines(img, [pts_], True, (30, 30, 35), 3, LA)
    elif sekil == "tava":                # kestane tavası: uzun siyah sap, delikli yuvarlak tava, içinde kestaneler
        cv2.line(img, bas, nokta(0.62), (20, 20, 25), 12, LA)
        cv2.line(img, bas, nokta(0.12), (40, 80, 140), 14, LA)
        c_ = nokta(0.82)
        rr_ = max(22, int(uz * 0.2))
        cv2.circle(img, c_, rr_ + 4, (20, 20, 25), -1, LA)
        cv2.circle(img, c_, rr_, (60, 60, 70), -1, LA)
        for k_ in range(5):
            a_ = k_ * 1.257
            q_ = (int(c_[0] + math.cos(a_) * rr_ * 0.5), int(c_[1] + math.sin(a_) * rr_ * 0.5))
            cv2.circle(img, q_, max(4, rr_ // 4), (40, 70, 120), -1, LA)
    elif sekil == "gitar":               # elektro gitar: uzun sap, perdeler, kırmızı gövde, beyaz koruma
        cv2.line(img, bas, nokta(0.62), (30, 30, 30), 14, LA)
        cv2.line(img, bas, nokta(0.62), (60, 100, 150), 9, LA)
        for k_ in range(5):
            cv2.line(img, nokta(0.12 + k_ * 0.1, -5), nokta(0.12 + k_ * 0.1, 5), (200, 200, 205), 2, LA)
        cv2.rectangle(img, (bas[0] - 9, bas[1] - 9), (bas[0] + 9, bas[1] + 9), (30, 30, 30), -1)
        a_ = math.degrees(math.atan2(n[1], n[0]))
        cv2.ellipse(img, nokta(0.76, -8), (30, 24), a_, 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, nokta(0.9, 6), (26, 22), a_, 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, nokta(0.76, -8), (26, 20), a_, 0, 360, (50, 50, 210), -1, LA)
        cv2.ellipse(img, nokta(0.9, 6), (22, 18), a_, 0, 360, (50, 50, 210), -1, LA)
        cv2.ellipse(img, nokta(0.82, 4), (12, 8), a_, 0, 360, (240, 240, 240), -1, LA)
    elif sekil == "matkap":              # dişçi matkabı: beyaz gövde, ucunda dönen gümüş frez
        cv2.line(img, bas, nokta(0.8), (30, 30, 30), 20, LA)
        cv2.line(img, bas, nokta(0.8), (240, 240, 240), 14, LA)
        cv2.line(img, nokta(0.1), nokta(0.3), (200, 160, 90), 14, LA)
        cv2.line(img, nokta(0.8), uc, (190, 195, 205), 6, LA)
        for k_ in range(3):
            cv2.line(img, nokta(0.86 + k_ * 0.05, -7), nokta(0.88 + k_ * 0.05, 7), (90, 90, 100), 2, LA)
    elif sekil == "tirpan":
        cv2.line(img, bas, uc, (40, 60, 90), 10, LA)
        pts = np.array([nokta(1.0), nokta(0.9, 30), nokta(0.72, 52), nokta(0.86, 22)], np.int32)
        cv2.fillPoly(img, [pts], (210, 210, 220), LA)
    elif sekil == "balta":
        cv2.line(img, bas, uc, (40, 80, 130), 12, LA)
        cv2.ellipse(img, nokta(0.88), (30, 22), math.degrees(math.atan2(n[1], n[0])), 0, 180, (200, 200, 210), -1, LA)
        cv2.ellipse(img, nokta(0.88), (30, 22), math.degrees(math.atan2(n[1], n[0])), 0, 180, (40, 40, 40), 3, LA)
    elif sekil == "dokunac":
        for j in range(8):
            t0, t1 = j / 8, (j + 1) / 8
            cv2.line(img, nokta(t0, math.sin(j) * 8), nokta(t1, math.sin(j + 1) * 8), renk, max(4, int(22 * (1 - t0))), LA)
    elif sekil == "isin_kilic":   # parlayan ışın kılıcı
        sap = nokta(0.22)
        cv2.line(img, sap, uc, _acik(renk, 0.2), 20, LA)
        cv2.line(img, sap, uc, _acik(renk, 0.55), 12, LA)
        cv2.line(img, sap, uc, (255, 255, 255), 5, LA)
        cv2.line(img, bas, sap, (30, 30, 30), 14, LA)
        cv2.line(img, bas, sap, (170, 170, 180), 9, LA)
    elif sekil == "lastik":   # uzayan lastik kol + yumruk
        cv2.line(img, bas, uc, (30, 30, 30), 18, LA)
        cv2.line(img, bas, uc, (160, 200, 240), 12, LA)
        cv2.circle(img, uc, 18, (30, 30, 30), -1, LA)
        cv2.circle(img, uc, 15, (160, 200, 240), -1, LA)
    elif sekil == "cekic":
        cv2.line(img, bas, uc, (30, 30, 30), 16, LA)
        cv2.line(img, bas, uc, (50, 90, 140), 11, LA)
        a, b_ = np.array(nokta(1.0, -28)), np.array(nokta(1.0, 28))
        a2, b2 = np.array(nokta(0.8, -28)), np.array(nokta(0.8, 28))
        pts = np.array([a, b_, b2, a2], np.int32)
        cv2.fillPoly(img, [pts], (150, 150, 160), LA)
        cv2.polylines(img, [pts], True, (30, 30, 30), 3, LA)
    elif sekil == "makas":
        for d in (-6, 6):
            cv2.line(img, nokta(0.15, d), nokta(1.0, d * 0.3), (220, 220, 225), 8, LA)
        cv2.circle(img, nokta(0.1, -10), 10, (40, 40, 200), 4, LA)
        cv2.circle(img, nokta(0.1, 10), 10, (40, 40, 200), 4, LA)
    else:
        cv2.line(img, bas, uc, (30, 30, 30), kalin + 6, LA)
        cv2.line(img, bas, uc, renk, kalin, LA)


def mermi_ciz(img, p, v, sekil, r, renk, t) -> None:
    import cv2
    LA = cv2.LINE_AA
    x, y = int(p[0]), int(p[1])
    n = v / max(1e-6, float(np.linalg.norm(v)))
    r = int(r)
    renk = tuple(int(c) for c in renk)

    def kuyruk(uz, kal, c):
        cv2.line(img, (int(x - n[0] * uz), int(y - n[1] * uz)), (x, y), c, kal, LA)
    if sekil == "balcik":        # yapışkan balçık damlası: arkasında ince damlalar
        for k_ in (1, 2):
            cv2.circle(img, (int(x - n[0] * 14 * k_), int(y - n[1] * 14 * k_)), max(2, r // 2 - k_ * 2), (60, 170, 90), -1, LA)
        cv2.circle(img, (x, y), r + 2, (30, 90, 40), -1, LA)
        cv2.circle(img, (x, y), r, (80, 200, 110), -1, LA)
        cv2.circle(img, (x - r // 3, y - r // 3), max(2, r // 4), (200, 255, 210), -1, LA)
        return
    if sekil == "ok":
        kuyruk(46, 6, (40, 70, 110))
        cv2.fillPoly(img, [np.array([(x + int(n[0] * 12), y + int(n[1] * 12)), (x - int(n[1] * 8), y + int(n[0] * 8)),
                                     (x + int(n[1] * 8), y - int(n[0] * 8))], np.int32)], (210, 210, 220), LA)
    elif sekil == "kursun":
        kuyruk(26, 4, (90, 200, 250))
        cv2.circle(img, (x, y), max(4, r - 2), (60, 200, 255), -1, LA)
    elif sekil in ("bicak", "tebesir", "sargi", "siringa"):
        c = {"bicak": (225, 225, 230), "tebesir": (245, 245, 245), "sargi": (210, 225, 230), "siringa": (240, 220, 200)}[sekil]
        cv2.line(img, (int(x - n[0] * 22), int(y - n[1] * 22)), (int(x + n[0] * 12), int(y + n[1] * 12)), (30, 30, 30), 10, LA)
        cv2.line(img, (int(x - n[0] * 22), int(y - n[1] * 22)), (int(x + n[0] * 12), int(y + n[1] * 12)), c, 6, LA)
    elif sekil in ("shuriken", "yildiz"):
        a = t * 20
        pts = []
        for j in range(8):
            rr = r * 1.6 if j % 2 == 0 else r * 0.6
            pts.append((int(x + math.cos(a + j * math.pi / 4) * rr), int(y + math.sin(a + j * math.pi / 4) * rr)))
        cv2.fillPoly(img, [np.array(pts, np.int32)], (200, 200, 200) if sekil == "shuriken" else (60, 220, 255), LA)
    elif sekil in ("bumerang", "cekic", "anahtar", "pizza"):
        a = t * 16
        if sekil == "pizza":
            pts = [(int(x + math.cos(a + j * 2.09) * r * 1.3), int(y + math.sin(a + j * 2.09) * r * 1.3)) for j in range(3)]
            cv2.fillPoly(img, [np.array(pts, np.int32)], (60, 190, 240), LA)
            cv2.circle(img, (x, y), 4, (40, 40, 200), -1, LA)
        else:
            c = {"bumerang": (40, 120, 200), "cekic": (160, 160, 170), "anahtar": (170, 170, 180)}[sekil]
            for j in (0, 1):
                b = a + j * math.pi / 2
                cv2.line(img, (int(x - math.cos(b) * r), int(y - math.sin(b) * r)),
                         (int(x + math.cos(b) * r), int(y + math.sin(b) * r)), c, 9, LA)
    elif sekil == "para":
        cv2.circle(img, (x, y), r + 4, (30, 150, 200), -1, LA)
        cv2.circle(img, (x, y), r + 2, (50, 210, 250), -1, LA)
    elif sekil in ("ates", "ruh"):
        c1, c2 = ((20, 60, 200), (120, 230, 255)) if sekil == "ates" else ((200, 200, 120), (255, 255, 220))
        kuyruk(r * 2, r, c1)
        cv2.circle(img, (x, y), r, c1, -1, LA)
        cv2.circle(img, (x, y), int(r * 0.55), c2, -1, LA)
    elif sekil == "buz":
        cv2.circle(img, (x, y), r, (250, 220, 150), -1, LA)
        cv2.circle(img, (x, y), r, (255, 255, 255), 3, LA)
    elif sekil == "bomba":
        cv2.circle(img, (x, y), r + 4, (30, 30, 30), -1, LA)
        cv2.circle(img, (x + r, y - r), 4, (40, 200, 255), -1, LA)
    elif sekil in ("golf", "tenis", "futbol", "basket", "beyzbol_top", "tabak", "top", "pasta", "boya_top", "su", "kart",
                   "kagit", "ses", "sok"):
        c = {"golf": (245, 245, 245), "tenis": (60, 230, 200), "futbol": (245, 245, 245), "basket": (40, 120, 230),
             "beyzbol_top": (240, 240, 240), "tabak": (245, 245, 245), "pasta": (200, 170, 250), "su": (230, 160, 60),
             "kart": (245, 245, 245), "kagit": (250, 250, 250), "sok": (60, 240, 255)}.get(sekil, renk)
        if sekil == "ses":
            cv2.ellipse(img, (x, y), (r + 8, r + 8), math.degrees(math.atan2(n[1], n[0])), -60, 60, renk, 5, LA)
            return
        if sekil in ("kart", "kagit"):
            cv2.rectangle(img, (x - 9, y - 12), (x + 9, y + 12), c, -1)
            cv2.rectangle(img, (x - 9, y - 12), (x + 9, y + 12), (30, 30, 30), 2)
            return
        cv2.circle(img, (x, y), r + 2, (30, 30, 30), -1, LA)
        cv2.circle(img, (x, y), r, c, -1, LA)
        if sekil == "futbol":
            cv2.circle(img, (x, y), max(2, r // 3), (30, 30, 30), -1, LA)
        if sekil == "basket":
            cv2.line(img, (x - r, y), (x + r, y), (30, 30, 30), 2, LA)
            cv2.line(img, (x, y - r), (x, y + r), (30, 30, 30), 2, LA)
    elif sekil == "mjolnir":   # Thor'un çekici: dönen kare baş, deri sargılı sap, etrafında kıvılcım şimşek
        a = t * 14
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c0 = np.array([x, y], float)
        bas = np.array([c0 + u * 6 + v * 24, c0 + u * 6 - v * 24, c0 + u * 30 - v * 24, c0 + u * 30 + v * 24], np.int32)
        cv2.line(img, tuple(c0.astype(int)), tuple((c0 - u * 34).astype(int)), (20, 20, 20), 12, LA)
        cv2.line(img, tuple(c0.astype(int)), tuple((c0 - u * 34).astype(int)), (40, 70, 120), 8, LA)
        for k_ in range(3):
            q = c0 - u * (8 + k_ * 9)
            cv2.line(img, tuple((q - v * 5).astype(int)), tuple((q + v * 5).astype(int)), (25, 45, 80), 2, LA)
        cv2.fillPoly(img, [bas], (165, 165, 175), LA)
        ic = np.array([c0 + u * 10 + v * 18, c0 + u * 10 - v * 18, c0 + u * 26 - v * 18, c0 + u * 26 + v * 18], np.int32)
        cv2.fillPoly(img, [ic], (205, 205, 215), LA)
        cv2.polylines(img, [bas], True, (25, 25, 30), 3, LA)
        rnd = np.random.default_rng(int(t * 60))
        for _ in range(3):
            q = c0 + u * 18
            pts = [q]
            aci = rnd.uniform(0, 2 * math.pi)
            for j in range(4):
                q = q + np.array([math.cos(aci + rnd.uniform(-0.8, 0.8)), math.sin(aci + rnd.uniform(-0.8, 0.8))]) * 14
                pts.append(q)
            cv2.polylines(img, [np.array(pts, np.int32)], False, (255, 230, 150), 2, LA)
    elif sekil == "batarang":   # yarasa şurikeni (dönen yarasa kanadı)
        a = t * 18
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c0 = np.array([x, y], float)
        pts = np.array([c0 - u * 26, c0 - u * 14 + v * 7, c0 - u * 6 + v * 3, c0 + v * 9, c0 + u * 6 + v * 3, c0 + u * 14 + v * 7,
                        c0 + u * 26, c0 + u * 10 - v * 5, c0 - v * 2, c0 - u * 10 - v * 5], np.int32)
        cv2.fillPoly(img, [pts], (35, 35, 40) if renk[2] < 200 else (40, 40, 200), LA)
        cv2.polylines(img, [pts], True, (150, 150, 160), 2, LA)
        if renk[2] >= 200:
            cv2.circle(img, (x, y), 4, (60, 220, 255) if int(t * 10) % 2 else (40, 40, 255), -1, LA)
    elif sekil == "mizrak_atis":   # fırlatılan mızrak (Gungnir): uçuş yönünde uzun sap + parlak uç
        a = math.atan2(n[1], n[0])
        u = np.array([math.cos(a), math.sin(a)])
        v = np.array([-u[1], u[0]])
        c0 = np.array([x, y], float)
        cv2.line(img, tuple((c0 - u * 60).astype(int)), tuple((c0 + u * 20).astype(int)), (20, 20, 20), 9, LA)
        cv2.line(img, tuple((c0 - u * 60).astype(int)), tuple((c0 + u * 20).astype(int)), (60, 110, 160), 5, LA)
        uc = np.array([c0 + u * 44, c0 + u * 18 + v * 9, c0 + u * 18 - v * 9], np.int32)
        cv2.fillPoly(img, [uc], (120, 230, 255), LA)
        kuyruk(70, 6, (120, 230, 255))
    elif sekil == "fincan":      # kâğıt kahve bardağı: beyaz gövde, kahverengi kılıf, kapak; dönerek uçar, arkasında kahve damlaları
        a_ = t * 10 + x * 0.02
        u_, v2_ = np.array([math.cos(a_), math.sin(a_)]), np.array([-math.sin(a_), math.cos(a_)])
        c0 = np.array([x, y], float)
        govde = np.array([c0 - u_ * 20 - v2_ * 13, c0 - u_ * 20 + v2_ * 13, c0 + u_ * 18 + v2_ * 10, c0 + u_ * 18 - v2_ * 10], np.int32)
        cv2.fillPoly(img, [govde], (245, 245, 245), LA)
        kilif = np.array([c0 - u_ * 6 - v2_ * 12, c0 - u_ * 6 + v2_ * 12, c0 + u_ * 8 + v2_ * 11, c0 + u_ * 8 - v2_ * 11], np.int32)
        cv2.fillPoly(img, [kilif], (60, 100, 150), LA)
        cv2.polylines(img, [govde], True, (30, 30, 35), 3, LA)
        cv2.line(img, tuple((c0 - u_ * 22 - v2_ * 15).astype(int)), tuple((c0 - u_ * 22 + v2_ * 15).astype(int)), (30, 30, 35), 5, LA)
        for j_ in range(3):
            q_ = c0 - n * (24 + j_ * 14)
            cv2.circle(img, (int(q_[0]), int(q_[1])), 4 - j_, (40, 70, 110), -1, LA)
    elif sekil == "kirik":       # çömlek kırığı: dönen kiremit rengi üçgen parça
        a_ = t * 14 + x * 0.03
        pts_ = np.array([(x + math.cos(a_ + q * 2.1) * (r + 4) * (1.0 if q else 1.4), y + math.sin(a_ + q * 2.1) * (r + 4) * (1.0 if q else 1.4))
                         for q in range(3)], np.int32)
        cv2.fillPoly(img, [pts_], (60, 110, 190), LA)
        cv2.polylines(img, [pts_], True, (25, 40, 70), 2, LA)
    elif sekil == "cekirdek":    # ayçiçeği çekirdeği: uçuş yönünde uzun damla, siyah üstünde beyaz çizgiler
        aci_ = math.degrees(math.atan2(n[1], n[0]))
        cv2.ellipse(img, (x, y), (16, 9), aci_, 0, 360, (20, 20, 25), -1, LA)
        cv2.ellipse(img, (x, y), (13, 6), aci_, 0, 360, (45, 45, 50), -1, LA)
        for s_ in (-1, 1):
            cv2.ellipse(img, (x, y), (11, 3 + s_ * 0), aci_ + s_ * 8, 0, 180 if s_ > 0 else 360, (235, 235, 235), 1, LA)
    elif sekil == "kestane":     # közlenmiş kestane: kahverengi parlak kabuk, açık renk dip, üstünde tüten buhar
        cv2.circle(img, (x, y), r + 4, (25, 30, 40), -1, LA)
        cv2.circle(img, (x, y), r + 1, (40, 70, 120), -1, LA)
        cv2.ellipse(img, (x, y + r // 2), (r, r // 2), 0, 0, 180, (150, 190, 220), -1, LA)
        cv2.line(img, (x - r // 2, y - r // 2), (x + r // 3, y - r // 4), (20, 30, 50), 3, LA)
        cv2.circle(img, (x - r // 3, y - r // 3), max(2, r // 4), (140, 170, 220), -1, LA)
        for j_ in (-1, 1):
            hy_ = int(5 * math.sin(t * 9 + j_))
            cv2.line(img, (x + j_ * 6, y - r - 4), (x + j_ * 6 + hy_, y - r - 20), (225, 225, 225), 2, LA)
    elif sekil == "cop_torbasi":  # siyah çöp torbası: bağlı ağız, parlak plastik, dönerek uçar
        a_ = t * 8 + x * 0.02
        pts_ = np.array([(x + math.cos(a_ + q * 1.0472) * (r + 6) * (1.0 if q % 2 else 0.85),
                          y + math.sin(a_ + q * 1.0472) * (r + 6) * (1.0 if q % 2 else 0.85)) for q in range(6)], np.int32)
        cv2.fillPoly(img, [pts_], (35, 35, 40), LA)
        cv2.polylines(img, [pts_], True, (15, 15, 15), 3, LA)
        uc_ = (int(x + math.cos(a_) * (r + 10)), int(y + math.sin(a_) * (r + 10)))
        cv2.circle(img, uc_, 6, (60, 180, 230), -1, LA)
        cv2.line(img, (x - r // 3, y - r // 3), (x, y - r // 2), (110, 110, 120), 3, LA)
    elif sekil == "nota":        # uçan müzik notası: siyah dolu baş, sap ve bayrak, hafif sallanır
        sal = int(6 * math.sin(t * 14 + x * 0.05))
        cv2.ellipse(img, (x, y + sal), (12, 9), -25, 0, 360, (25, 25, 30), -1, LA)
        cv2.line(img, (x + 10, y + sal - 2), (x + 10, y + sal - 38), (25, 25, 30), 4, LA)
        cv2.line(img, (x + 10, y + sal - 38), (x + 24, y + sal - 24), (25, 25, 30), 5, LA)
        cv2.ellipse(img, (x - 3, y + sal - 3), (4, 2), -25, 0, 360, (230, 230, 240), -1, LA)
    elif sekil == "kitap":       # fırlatılan kitap: açık kapaklı, kanat çırpar gibi
        a = math.degrees(math.atan2(n[1], n[0]))
        ac_ = 20 + 25 * abs(math.sin(t * 18))
        for sg in (-1, 1):
            q = (int(x + math.cos(math.radians(a + 90 * sg)) * 8), int(y + math.sin(math.radians(a + 90 * sg)) * 8))
            cv2.ellipse(img, q, (16, 10), a + sg * ac_, 0, 360, (40, 50, 150), -1, LA)
            cv2.ellipse(img, q, (13, 7), a + sg * ac_, 0, 360, (240, 240, 235), -1, LA)
        cv2.circle(img, (x, y), 4, (30, 30, 90), -1, LA)
    elif sekil == "bowling":     # bowling topu: koyu, parlak, dönen üç parmak deliği
        cv2.circle(img, (x, y), r + 3, (20, 20, 25), -1, LA)
        cv2.circle(img, (x, y), r, (120, 40, 60), -1, LA)
        a0 = t * 12
        for j_ in range(3):
            aa = a0 + j_ * 0.5
            cv2.circle(img, (int(x + math.cos(aa) * r * 0.45), int(y + math.sin(aa) * r * 0.45)), max(2, r // 6), (20, 15, 20), -1, LA)
        cv2.circle(img, (x - r // 3, y - r // 3), max(2, r // 5), (220, 200, 220), -1, LA)
    elif sekil == "ucak_kagit":   # kağıt uçak: beyaz üçgen kanatlar, ortada kat izi
        a = math.atan2(n[1], n[0])
        u_ = np.array([math.cos(a), math.sin(a)])
        v_ = np.array([-u_[1], u_[0]])
        c0 = np.array([x, y], float)
        pts = np.array([c0 + u_ * 22, c0 - u_ * 16 + v_ * 16, c0 - u_ * 8, c0 - u_ * 16 - v_ * 16], np.int32)
        cv2.fillPoly(img, [pts], (250, 250, 250), LA)
        cv2.polylines(img, [pts], True, (80, 80, 90), 2, LA)
        cv2.line(img, tuple((c0 + u_ * 22).astype(int)), tuple((c0 - u_ * 8).astype(int)), (150, 150, 160), 2, LA)
    elif sekil == "testere":     # dairesel testere: dönen gümüş disk, sivri dişler, ortada delik
        a0 = t * 25
        pts = []
        for j in range(24):
            aa = a0 + j * math.pi / 12
            rr = (r + 6) if j % 2 == 0 else (r - 2)
            pts.append((int(x + math.cos(aa) * rr), int(y + math.sin(aa) * rr)))
        cv2.fillPoly(img, [np.array(pts, np.int32)], (200, 205, 210), LA)
        cv2.polylines(img, [np.array(pts, np.int32)], True, (60, 60, 70), 2, LA)
        cv2.circle(img, (x, y), max(3, r // 3), (60, 60, 70), -1, LA)
        cv2.line(img, (int(x + math.cos(a0) * r * 0.7), int(y + math.sin(a0) * r * 0.7)),
                 (int(x - math.cos(a0) * r * 0.7), int(y - math.sin(a0) * r * 0.7)), (240, 240, 245), 2, LA)
    elif sekil == "civi":        # çivi: ince gri gövde, düz başlık
        cv2.line(img, (int(x - n[0] * 22), int(y - n[1] * 22)), (int(x + n[0] * 14), int(y + n[1] * 14)), (40, 40, 45), 7, LA)
        cv2.line(img, (int(x - n[0] * 22), int(y - n[1] * 22)), (int(x + n[0] * 14), int(y + n[1] * 14)), (175, 180, 190), 3, LA)
        cv2.line(img, (int(x - n[0] * 22 - n[1] * 8), int(y - n[1] * 22 + n[0] * 8)),
                 (int(x - n[0] * 22 + n[1] * 8), int(y - n[1] * 22 - n[0] * 8)), (60, 60, 70), 5, LA)
    elif sekil == "gul":         # dikenli gül: kırmızı tomurcuk, yeşil saplı, dönerek uçar
        a = math.atan2(n[1], n[0])
        u = np.array([math.cos(a), math.sin(a)])
        cv2.line(img, (int(x - u[0] * 34), int(y - u[1] * 34)), (x, y), (40, 120, 40), 5, LA)
        for k_ in (-18, -26):
            q = (int(x + u[0] * k_ - u[1] * 6), int(y + u[1] * k_ + u[0] * 6))
            cv2.circle(img, q, 3, (40, 90, 40), -1, LA)
        cv2.circle(img, (x, y), 12, (30, 30, 150), -1, LA)
        cv2.circle(img, (x, y), 9, (60, 50, 220), -1, LA)
        cv2.ellipse(img, (x, y), (6, 4), math.degrees(t * 6), 0, 300, (30, 30, 150), 2, LA)
    elif sekil == "cam":         # cam kırığı: sivri, açık mavi, parlak kenarlı üçgen
        a = math.atan2(n[1], n[0])
        pts = np.array([(x + math.cos(a) * 32, y + math.sin(a) * 32), (x + math.cos(a + 2.5) * 17, y + math.sin(a + 2.5) * 17),
                        (x + math.cos(a - 2.3) * 20, y + math.sin(a - 2.3) * 20)], np.int32)
        cv2.fillPoly(img, [pts], (245, 225, 190), LA)
        cv2.polylines(img, [pts], True, (150, 110, 70), 3, LA)
    elif sekil == "tohum":      # sarmaşık tohumu: kahverengi tane, ucunda yeşil filiz
        a_ = math.degrees(math.atan2(n[1], n[0]))
        cv2.ellipse(img, (x, y), (r + 3, r // 2 + 3), a_, 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y), (r + 1, r // 2 + 1), a_, 0, 360, (50, 100, 150), -1, LA)
        cv2.ellipse(img, (int(x - n[0] * r), int(y - n[1] * r)), (r // 2 + 2, r // 4 + 2), a_ + 40, 0, 360, (70, 190, 80), -1, LA)
    elif sekil == "kopuk":      # sabun köpüğü baloncuğu: yarı saydam, parlak
        kat = img.copy()
        cv2.circle(kat, (x, y), r + 6, (250, 225, 205), -1, LA)
        img[:] = cv2.addWeighted(kat, 0.5, img, 0.5, 0)
        cv2.circle(img, (x, y), r + 6, (255, 240, 220), 5, LA)
        cv2.ellipse(img, (x, y), (r + 2, r + 2), 0, 200, 260, (210, 160, 255), 3, LA)
        cv2.circle(img, (x - r // 3, y - r // 3), max(2, r // 4), (255, 255, 255), -1, LA)
    elif sekil == "tuy":        # kartal tüyü: uçuş yönünde uzun, kahverengi-beyaz, ortasında sap
        a_ = math.degrees(math.atan2(n[1], n[0]))
        cv2.ellipse(img, (x, y), (r * 2 + 4, r // 2 + 4), a_, 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y), (r * 2 + 1, r // 2 + 1), a_, 0, 360, (70, 110, 150), -1, LA)
        cv2.ellipse(img, (int(x + n[0] * r), int(y + n[1] * r)), (r, r // 2), a_, 0, 360, (240, 240, 245), -1, LA)
        cv2.line(img, (int(x - n[0] * r * 2.6), int(y - n[1] * r * 2.6)), (int(x + n[0] * r * 2), int(y + n[1] * r * 2)),
                 (230, 230, 235), 2, LA)
    elif sekil == "jonglor":  # jonglör topu: kırmızı-sarı-mavi dilimli, dönen
        a0 = int(math.degrees(t * 9)) + (x * 7) % 360
        for j_, c_ in enumerate(((50, 50, 230), (40, 210, 250), (220, 120, 40))):
            cv2.ellipse(img, (x, y), (r + 4, r + 4), 0, a0 + j_ * 120, a0 + j_ * 120 + 120, c_, -1, LA)
        cv2.circle(img, (x, y), r + 4, (30, 30, 30), 3, LA)
        cv2.circle(img, (x - r // 3, y - r // 3), max(2, r // 4), (255, 255, 255), -1, LA)
    elif sekil == "dikis":  # dikiş iğnesi: ince gümüş iğne, arkasında renkli iplik
        cv2.line(img, (int(x - n[0] * 70), int(y - n[1] * 70)), (int(x - n[0] * 16), int(y - n[1] * 16)), (60, 40, 200), 5, LA)
        cv2.line(img, (int(x - n[0] * 22), int(y - n[1] * 22)), (int(x + n[0] * 26), int(y + n[1] * 26)), (30, 30, 30), 10, LA)
        cv2.line(img, (int(x - n[0] * 22), int(y - n[1] * 22)), (int(x + n[0] * 26), int(y + n[1] * 26)), (215, 220, 225), 5, LA)
        cv2.circle(img, (int(x - n[0] * 16), int(y - n[1] * 16)), 3, (30, 30, 30), -1, LA)
    elif sekil == "igne":   # şırınga: uçuş yönünde beyaz gövde, pembe ilaç, ince iğne
        a = math.atan2(n[1], n[0])
        u = np.array([math.cos(a), math.sin(a)])
        v = np.array([-u[1], u[0]])
        c0 = np.array([x, y], float)
        govde = np.array([c0 - u * 16 + v * 5, c0 - u * 16 - v * 5, c0 + u * 8 - v * 5, c0 + u * 8 + v * 5], np.int32)
        cv2.fillPoly(img, [govde], (245, 245, 245), LA)
        ilac = np.array([c0 - u * 4 + v * 4, c0 - u * 4 - v * 4, c0 + u * 7 - v * 4, c0 + u * 7 + v * 4], np.int32)
        cv2.fillPoly(img, [ilac], (190, 120, 250), LA)
        cv2.polylines(img, [govde], True, (40, 40, 40), 2, LA)
        cv2.line(img, tuple((c0 + u * 8).astype(int)), tuple((c0 + u * 24).astype(int)), (210, 210, 210), 2, LA)
        cv2.line(img, tuple((c0 - u * 16 + v * 8).astype(int)), tuple((c0 - u * 16 - v * 8).astype(int)), (40, 40, 40), 3, LA)
    elif sekil == "kartopu":   # kartopu: beyaz top, gölgeli alt, uçuşan kar tozu
        kuyruk(r * 2, max(2, r // 2), (245, 245, 250))
        cv2.circle(img, (x, y), r + 2, (120, 110, 100), -1, LA)
        cv2.circle(img, (x, y), r, (250, 248, 245), -1, LA)
        cv2.circle(img, (x + r // 4, y + r // 4), max(2, r // 2), (225, 215, 205), -1, LA)
        cv2.circle(img, (x - r // 3, y - r // 3), max(1, r // 4), (255, 255, 255), -1, LA)
    elif sekil == "cay":    # ince belli çay bardağı: kırmızı çay, beyaz köpük çizgisi
        a = t * 10
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c0 = np.array([x, y], float)
        pts = np.array([c0 - u * 13 - v * 8, c0 - u * 13 + v * 8, c0 - u * 1 + v * 4, c0 + u * 13 + v * 7,
                        c0 + u * 13 - v * 7, c0 - u * 1 - v * 4], np.int32)
        cv2.fillPoly(img, [pts], (30, 60, 170), LA)
        cv2.polylines(img, [pts], True, (235, 235, 240), 2, LA)
        cv2.line(img, tuple((c0 - u * 10 - v * 7).astype(int)), tuple((c0 - u * 10 + v * 7).astype(int)),
                 (220, 230, 245), 2, LA)
    elif sekil == "simit":  # dönen simit: kızarmış halka, susamlar
        cv2.circle(img, (x, y), 15, (30, 30, 30), 9, LA)
        cv2.circle(img, (x, y), 15, (60, 120, 200), 6, LA)
        rnd = np.random.default_rng(7)
        for k_ in range(8):
            a = t * 9 + k_ * math.pi / 4 + rnd.uniform(-0.2, 0.2)
            cv2.circle(img, (int(x + 15 * math.cos(a)), int(y + 15 * math.sin(a))), 1, (200, 235, 250), -1, LA)
    elif sekil == "domates":    # domates: kırmızı, parlak, yeşil sapı
        cv2.circle(img, (x, y), 15, (30, 30, 30), -1, LA)
        cv2.circle(img, (x, y), 13, (40, 50, 220), -1, LA)
        cv2.circle(img, (x - 4, y - 5), 4, (170, 170, 255), -1, LA)
        for aci in range(0, 360, 72):
            a_ = math.radians(aci + t * 200)
            cv2.line(img, (x, y - 11), (int(x + math.cos(a_) * 7), int(y - 11 + math.sin(a_) * 4)), (50, 160, 60), 3, LA)
    elif sekil == "dondurma":   # külah dondurma: bisküvi külah, üstünde iki top (pembe, beyaz)
        a = t * 10
        ca_, sa_ = math.cos(a), math.sin(a)

        def Q(u_, w_):
            return (int(x + ca_ * u_ - sa_ * w_), int(y + sa_ * u_ + ca_ * w_))
        kul = np.array([Q(-4, -12), Q(-4, 12), Q(28, 0)], np.int32)
        cv2.fillPoly(img, [kul], (60, 150, 215), LA)
        cv2.polylines(img, [kul], True, (30, 60, 100), 2, LA)
        cv2.circle(img, Q(-12, -6), 11, (200, 170, 245), -1, LA)
        cv2.circle(img, Q(-12, 7), 11, (245, 245, 250), -1, LA)
        cv2.circle(img, Q(-12, -6), 11, (30, 30, 30), 2, LA)
        cv2.circle(img, Q(-12, 7), 11, (30, 30, 30), 2, LA)
    elif sekil == "durum":  # dönen dürüm: açık bej lavaş rulo, ucundan marul ve et görünür
        a = t * 14
        u = np.array([math.cos(a), math.sin(a)])
        cv2.ellipse(img, (x, y), (28, 13), math.degrees(a), 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y), (26, 11), math.degrees(a), 0, 360, (170, 215, 240), -1, LA)
        uc = (int(x + u[0] * 22), int(y + u[1] * 22))
        cv2.circle(img, uc, 9, (60, 180, 80), -1, LA)
        cv2.circle(img, uc, 5, (50, 90, 160), -1, LA)
        for k_ in (-1, 1):
            q = (int(x - u[0] * 8 * k_), int(y - u[1] * 8 * k_))
            cv2.circle(img, q, 3, (120, 170, 210), -1, LA)
    elif sekil == "ekmek":  # dönen somun ekmek: kahverengi uzun gövde, üstte çizikler
        a = t * 12
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c0 = np.array([x, y], float)
        cv2.ellipse(img, (x, y), (26, 12), math.degrees(a), 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y), (24, 10), math.degrees(a), 0, 360, (70, 150, 215), -1, LA)
        for k_ in (-1, 0, 1):
            q = c0 + u * (k_ * 10)
            cv2.line(img, tuple((q - v * 6 + u * 3).astype(int)), tuple((q + v * 6 - u * 3).astype(int)),
                     (150, 215, 245), 2, LA)
    elif sekil == "sise":   # dönen yeşil bira şişesi
        a = t * 16
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c0 = np.array([x, y], float)
        govde = np.array([c0 - u * 16 + v * 7, c0 + u * 6 + v * 7, c0 + u * 12 + v * 3, c0 + u * 22 + v * 3,
                          c0 + u * 22 - v * 3, c0 + u * 12 - v * 3, c0 + u * 6 - v * 7, c0 - u * 16 - v * 7], np.int32)
        cv2.fillPoly(img, [govde], (40, 120, 40), LA)
        cv2.polylines(img, [govde], True, (20, 50, 20), 2, LA)
        cv2.line(img, tuple((c0 - u * 10 + v * 3).astype(int)), tuple((c0 + u * 4 + v * 3).astype(int)), (150, 230, 150), 2, LA)
    elif sekil == "ag":   # örümcek ağı
        for j in range(6):
            a = j * math.pi / 3 + t * 2
            cv2.line(img, (x, y), (int(x + math.cos(a) * (r + 8)), int(y + math.sin(a) * (r + 8))), (240, 240, 240), 2, LA)
        cv2.circle(img, (x, y), int(r * 0.6), (240, 240, 240), 2, LA)
        cv2.circle(img, (x, y), r + 6, (240, 240, 240), 2, LA)
    elif sekil == "disk":   # yıldızlı yuvarlak kalkan
        for rr, c in ((r + 10, (40, 40, 200)), (r + 4, (240, 240, 240)), (r - 2, (40, 40, 200)), (r - 8, (170, 80, 30))):
            cv2.circle(img, (x, y), max(2, rr), c, -1, LA)
        pts = [(x + int(math.cos(-math.pi / 2 + j * 4 * math.pi / 5) * (r - 9)),
                y + int(math.sin(-math.pi / 2 + j * 4 * math.pi / 5) * (r - 9))) for j in range(5)]
        cv2.fillPoly(img, [np.array(pts, np.int32)], (245, 245, 245), LA)
    elif sekil == "enerji":   # parlayan enerji topu (ki / kamehameha / rasengan)
        kuyruk(r * 3, r, renk)
        for rr, al in ((r + 10, 0.25), (r + 4, 0.5)):
            cv2.circle(img, (x, y), rr, _acik(renk, 0.3), 2, LA)
        cv2.circle(img, (x, y), r, renk, -1, LA)
        cv2.circle(img, (x, y), max(2, int(r * 0.55)), (255, 255, 255), -1, LA)
    elif sekil == "roket":
        a = math.atan2(n[1], n[0])
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c0 = np.array([x, y], float)
        pts = np.array([c0 + u * 20, c0 + u * 8 + v * 7, c0 - u * 16 + v * 7, c0 - u * 16 - v * 7, c0 + u * 8 - v * 7], np.int32)
        cv2.fillPoly(img, [pts], (200, 200, 210), LA)
        cv2.polylines(img, [pts], True, (30, 30, 30), 2, LA)
        cv2.circle(img, tuple((c0 - u * 22).astype(int)), 7, (40, 160, 255), -1, LA)
    elif sekil == "pence":   # üç pençe çizgisi
        a = math.atan2(n[1], n[0])
        v = np.array([-math.sin(a), math.cos(a)])
        u = np.array([math.cos(a), math.sin(a)])
        for d_ in (-9, 0, 9):
            q0, q1 = np.array([x, y]) + v * d_ - u * 14, np.array([x, y]) + v * d_ + u * 14
            cv2.line(img, tuple(q0.astype(int)), tuple(q1.astype(int)), (230, 230, 240), 4, LA)
    else:
        cv2.circle(img, (x, y), r, renk, -1, LA)


SEKIL_RENK = {"yildirim": (60, 230, 255), "bomba": (40, 40, 230), "gulle": (40, 40, 40), "lanet": (200, 60, 200),
              "kazan": (60, 200, 60), "iksir": (200, 80, 200), "buz_patla": (255, 220, 150), "paket": (60, 120, 190),
              "kitap": (60, 60, 160), "meteor": (40, 100, 240)}


def alan_ciz(img, z, t) -> np.ndarray:
    import cv2
    LA = cv2.LINE_AA
    x, y, r = int(z["p"][0]), int(z["p"][1]), int(z["r"])
    sk, tur = z["sekil"], z["tur"]
    if tur == "cit" and z.get("b") is not None:   # lazer çit: iki metal direk, aralarında titreşen kırmızı ışın
        bx, by = int(z["b"][0]), int(z["b"][1])
        kal_ = 10 + int(4 * math.sin(t * 40))
        img = _isin_ciz(img, (x, y), (bx, by), (40, 40, 255), kal_)
        for q in ((x, y), (bx, by)):
            cv2.circle(img, q, 22, (30, 30, 35), -1, LA)
            cv2.circle(img, q, 18, (150, 155, 165), -1, LA)
            cv2.circle(img, q, 8, (60, 60, 255), -1, LA)
        return img
    if tur == "takip":       # takip eden yağmur bulutu: yerde ıslak gölge, üstte gri bulut, düşen damlalar, ara sıra şimşek
        img = _halka(img, (x, y), r, (150, 110, 60), -1, 0.25)
        bx, by = x, y - 150
        for j in range(12):
            dx = (j * 37 + int(t * 300)) % (2 * r) - r
            dy = (j * 53 + int(t * 900)) % 140
            cv2.line(img, (bx + dx, by + 20 + dy), (bx + dx - 4, by + 36 + dy), (230, 190, 120), 3, LA)
        for dx, dy, rr in ((-50, 0, 42), (0, -18, 52), (50, 0, 42), (-25, 16, 40), (25, 16, 40)):
            cv2.circle(img, (bx + dx, by + dy + 5), rr, (90, 90, 100), -1, LA)
        for dx, dy, rr in ((-50, 0, 38), (0, -18, 48), (50, 0, 38), (-25, 16, 36), (25, 16, 36)):
            cv2.circle(img, (bx + dx, by + dy), rr, (175, 175, 185), -1, LA)
        if int(t * 3 + x) % 7 == 0:
            cv2.polylines(img, [np.array([(bx, by + 30), (bx - 12, by + 70), (bx + 6, by + 70), (bx - 8, by + 120)], np.int32)],
                          False, (120, 240, 255), 4, LA)
        return img
    if tur == "sakiz":       # yere yapışmış pembe sakız lekesi: düzensiz kenarlı, parlak
        u_ = min(1.0, z.get("yas", 0) / 0.2)
        pts_ = np.array([(x + math.cos(q * 0.785) * r * u_ * (0.8 + 0.25 * ((q * 7 + x) % 3) / 2),
                          y + math.sin(q * 0.785) * r * u_ * 0.7 * (0.8 + 0.25 * ((q * 5 + y) % 3) / 2)) for q in range(8)], np.int32)
        cv2.fillPoly(img, [pts_], (190, 130, 245), LA)
        cv2.polylines(img, [pts_], True, (140, 80, 200), 3, LA)
        cv2.ellipse(img, (x - int(r * 0.25), y - int(r * 0.15)), (int(r * 0.2 * u_) + 1, int(r * 0.1 * u_) + 1), 0, 0, 360, (240, 220, 255), -1, LA)
        return img
    if tur == "trambolin":   # trambolin: siyah esnek yüzey, mavi yaylı çerçeve, ayaklar; zıplatınca çöker
        vur = max(0.0, 1 - (t - z.get("vur_t", -9.0)) / 0.3)
        for a_ in (0.8, 2.35, 3.9, 5.5):
            cv2.line(img, (x + int(math.cos(a_) * r), y + int(math.sin(a_) * r * 0.55)),
                     (x + int(math.cos(a_) * r), y + int(math.sin(a_) * r * 0.55) + 16), (60, 60, 70), 5, LA)
        cv2.ellipse(img, (x, y), (r + 8, int(r * 0.55) + 6), 0, 0, 360, (200, 120, 40), -1, LA)
        cv2.ellipse(img, (x, y + int(6 * vur)), (r - 4, int(r * 0.5 - 4 * vur)), 0, 0, 360, (30, 30, 35), -1, LA)
        for k_ in range(10):
            a_ = k_ * 0.628
            cv2.line(img, (x + int(math.cos(a_) * (r - 4)), y + int(math.sin(a_) * (r * 0.5 - 4))),
                     (x + int(math.cos(a_) * (r + 6)), y + int(math.sin(a_) * (r * 0.55 + 4))), (230, 230, 235), 2, LA)
        cv2.ellipse(img, (x, y), (r + 8, int(r * 0.55) + 6), 0, 0, 360, (20, 20, 25), 3, LA)
        return img
    if tur == "tampon":      # langırt tamponu: kırmızı halka, beyaz kapak; vurulunca parlar ve şişer
        vur = max(0.0, 1 - (t - z.get("vur_t", -9.0)) / 0.25)
        rr = int(r * (1 + 0.25 * vur))
        img = _halka(img, (x, y), rr + 14, (60, 220, 255), -1, 0.25 + 0.5 * vur)
        cv2.circle(img, (x, y + 6), rr, (20, 20, 30), -1, LA)
        cv2.circle(img, (x, y), rr, (50, 50, 220), -1, LA)
        cv2.circle(img, (x, y), int(rr * 0.62), (245, 245, 250), -1, LA)
        cv2.circle(img, (x, y), int(rr * 0.25), (50, 200, 250) if vur > 0 else (60, 60, 230), -1, LA)
        cv2.circle(img, (x, y), rr, (20, 20, 30), 4, LA)
        return img
    if tur == "tuzak":       # Joker'in yumruk kutusu (kurulu)
        cv2.rectangle(img, (x - 24, y - 24), (x + 24, y + 24), (120, 50, 130), -1)
        cv2.rectangle(img, (x - 24, y - 24), (x + 24, y + 24), (60, 200, 60), 3)
        koy(img, yazi("?", 30, (60, 230, 60), 3), x, y)
        return img
    if tur == "patlama" and sk == "yumruk_kutu":    # yaylı boks eldiveni fırlar
        u = min(1.0, z["yas"] / 0.15)
        cv2.rectangle(img, (x - 24, y - 24), (x + 24, y + 24), (120, 50, 130), -1)
        for j in range(5):
            cv2.line(img, (x - 8 + (j % 2) * 16, y - 24 - j * int(12 * u)), (x + 8 - (j % 2) * 16, y - 24 - (j + 1) * int(12 * u)),
                     (200, 200, 210), 3, LA)
        cv2.circle(img, (x, y - 24 - int(70 * u)), 26, (40, 40, 210), -1, LA)
        cv2.circle(img, (x, y - 24 - int(70 * u)), 26, (20, 20, 20), 3, LA)
        return img
    if tur == "sureli" and sk == "kahve":        # dökülen sıcak kahve: kahverengi birikinti, kenarında köpük, üstünde tüten buhar
        sol_ = max(0.0, min(1.0, z.get("sure", 1.0) / 0.6))
        img = _halka(img, (x, y), r * 0.85, (40, 70, 110), -1, 0.75 * sol_)
        img = _halka(img, (x, y), r * 0.85, (150, 190, 220), 4, 0.6 * sol_)
        for j in range(3):
            yk = (t * 1.2 + j / 3) % 1.0
            img = _halka(img, (x - 25 + j * 25 + int(6 * math.sin(t * 4 + j)), y - int(50 * yk)), 8 + int(8 * yk), (235, 235, 240), -1,
                         0.45 * (1 - yk) * sol_)
        return img
    if tur == "sureli" and sk == "boya":         # boya lekesi: sahibinin renginde düzensiz leke + sıçramış damlalar
        rn = tuple(int(c_) for c_ in (z.get("renk") or (60, 160, 240)))
        sol_ = max(0.0, min(1.0, z.get("sure", 1.0) / 0.8))
        tohum = int(z.get("ad") or 0)
        rg = np.random.default_rng(tohum)
        kat = np.zeros_like(img)
        cv2.circle(kat, (x, y), int(r * 0.8), rn, -1, LA)
        for _ in range(6):
            a_, u_ = rg.uniform(0, 6.28), rg.uniform(0.5, 1.0)
            cv2.circle(kat, (x + int(math.cos(a_) * r * u_), y + int(math.sin(a_) * r * u_ * 0.8)), int(r * rg.uniform(0.2, 0.38)), rn, -1, LA)
        m_ = kat.any(axis=2)
        img[m_] = (img[m_] * (1 - 0.7 * sol_) + kat[m_] * 0.7 * sol_).astype(img.dtype)
        return img
    if tur == "sureli" and sk == "buz_iz":       # buz pisti izi: açık mavi parlak buz lekesi, üstünde kayma çizikleri
        sol_ = max(0.0, min(1.0, z.get("sure", 1.0) / 0.6))
        img = _halka(img, (x, y), r, (250, 235, 200), -1, 0.65 * sol_)
        cv2.line(img, (x - r // 2, y - r // 4), (x + r // 3, y - r // 3), (255, 255, 255), 2, LA)
        cv2.line(img, (x - r // 3, y + r // 4), (x + r // 2, y + r // 6), (255, 250, 240), 2, LA)
        return img
    if tur == "sureli" and sk == "sarmasik":     # rakibi saran sarmaşık: yerden çıkan kıvrık yeşil dallar
        u_ = min(1.0, z.get("yas", 0) / 0.2)
        for j in range(6):
            a0 = j * 60 + 20
            pts = []
            for q in range(9):
                aa = math.radians(a0 + q * 22)
                rr = (r + 26) * (1.15 - q * 0.04) * u_
                pts.append((int(x + math.cos(aa) * rr), int(y + math.sin(aa) * rr * 0.9)))
            cv2.polylines(img, [np.array(pts, np.int32)], False, (20, 60, 20), 12, LA)
            cv2.polylines(img, [np.array(pts, np.int32)], False, (60, 170, 70), 7, LA)
            cv2.ellipse(img, pts[-1], (12, 7), a0, 0, 360, (80, 200, 90), -1, LA)
        return img
    if tur == "mayin" and sk == "kapan":        # ayı kapanı: yerde açık duran dişli demir çene, ortada basma plakası
        for s_ in (-1, 1):
            cv2.ellipse(img, (x, y), (40, 26), 0, 180 if s_ < 0 else 0, 360 if s_ < 0 else 180, (25, 25, 30), 8, LA)
            cv2.ellipse(img, (x, y), (40, 26), 0, 180 if s_ < 0 else 0, 360 if s_ < 0 else 180, (150, 150, 160), 4, LA)
            for j_ in range(7):
                a_ = math.radians((180 if s_ < 0 else 0) + 15 + j_ * 25)
                bx_, by_ = x + math.cos(a_) * 40, y + math.sin(a_) * 26
                cv2.line(img, (int(bx_), int(by_)), (int(x + math.cos(a_) * 28), int(y + math.sin(a_) * 17)), (190, 190, 200), 3, LA)
        cv2.circle(img, (x, y), 11, (40, 110, 170), -1, LA)
        cv2.circle(img, (x, y), 11, (25, 25, 30), 2, LA)
        return img
    if tur == "mayin" and sk == "agtuzak":      # yerde örümcek ağı tuzağı: ince ışıltılı ağ, ortasında bekleyen örümcek
        for q in range(8):
            a_ = q * math.pi / 4
            cv2.line(img, (x, y), (int(x + math.cos(a_) * 42), int(y + math.sin(a_) * 34)), (235, 235, 240), 2, LA)
        for rr_ in (14, 26, 38):
            pts_ = np.array([(x + math.cos(q * math.pi / 4) * rr_, y + math.sin(q * math.pi / 4) * rr_ * 0.8) for q in range(8)], np.int32)
            cv2.polylines(img, [pts_], True, (225, 225, 235), 2, LA)
        cv2.circle(img, (x, y), 6, (50, 20, 60), -1, LA)
        return img
    if tur == "mayin" and sk == "mum":          # kurulu mum: krem gövde, titreyen alev, etrafında sıcak ışık
        img = _halka(img, (x, y - 30), 34 + 4 * math.sin(t * 9 + x), (120, 220, 255), -1, 0.25)
        cv2.rectangle(img, (x - 10, y - 26), (x + 10, y + 14), (30, 30, 30), -1)
        cv2.rectangle(img, (x - 8, y - 24), (x + 8, y + 12), (200, 235, 245), -1)
        cv2.ellipse(img, (x, y + 14), (14, 6), 0, 0, 360, (190, 225, 240), -1, LA)
        fy = y - 34 + int(2 * math.sin(t * 13 + x))
        cv2.ellipse(img, (x, fy), (6, 11), 0, 0, 360, (40, 140, 255), -1, LA)
        cv2.ellipse(img, (x, fy + 3), (3, 6), 0, 0, 360, (150, 240, 255), -1, LA)
        return img
    if tur == "sureli" and sk == "mum_eriyik":   # eriyen mum birikintisi: krem renkli yapışkan göl, kenarında küçük alevler
        u_ = min(1.0, z.get("yas", 0) / 0.3)
        img = _halka(img, (x, y), r * u_, (190, 225, 240), -1, 0.75)
        cv2.ellipse(img, (x, y), (int(r * u_), int(r * u_ * 0.9)), 0, 0, 360, (130, 170, 200), 3, LA)
        for j in range(4):
            a_ = j * 1.57 + 0.4
            q_ = (int(x + math.cos(a_) * r * 0.6), int(y + math.sin(a_) * r * 0.55))
            cv2.ellipse(img, q_, (5, 10 + int(3 * math.sin(t * 12 + j))), 0, 0, 360, (40, 150, 255), -1, LA)
        return img
    if tur == "mayin" and sk == "lobut":        # bowling lobutu: beyaz gövde, iki kırmızı şerit (yukarıdan, hafif eğik)
        cv2.ellipse(img, (x, y + 18), (16, 7), 0, 0, 360, (40, 40, 40), -1, LA)
        cv2.ellipse(img, (x, y + 4), (15, 20), 0, 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y + 4), (13, 18), 0, 0, 360, (245, 245, 245), -1, LA)
        cv2.ellipse(img, (x, y - 18), (9, 10), 0, 0, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y - 18), (7, 8), 0, 0, 360, (245, 245, 245), -1, LA)
        cv2.line(img, (x - 8, y - 9), (x + 8, y - 9), (40, 40, 220), 3, LA)
        cv2.line(img, (x - 9, y - 4), (x + 9, y - 4), (40, 40, 220), 3, LA)
        return img
    if tur == "mayin" and sk == "sarmasik":     # kurulu sarmaşık tohumu: toprak öbeği ve filiz
        cv2.ellipse(img, (x, y + 6), (24, 12), 0, 0, 360, (40, 70, 110), -1, LA)
        cv2.line(img, (x, y + 4), (x, y - 16), (50, 150, 60), 4, LA)
        cv2.ellipse(img, (x - 8, y - 16), (9, 5), -30, 0, 360, (70, 190, 80), -1, LA)
        cv2.ellipse(img, (x + 8, y - 20), (9, 5), 30, 0, 360, (70, 190, 80), -1, LA)
        return img
    if tur == "sureli" and sk == "spor":         # mantar sporu bulutu: mor-yeşil, içinde uçuşan parlak sporlar
        _bulut_ciz(img, x, y, r, (150, 90, 160), t, x * 3 + y, None)
        for j in range(7):
            a_ = t * 1.5 + j * 0.9
            cv2.circle(img, (int(x + math.cos(a_) * r * 0.6), int(y + math.sin(a_ * 1.3) * r * 0.5)), 4, (170, 255, 200), -1, LA)
        return img
    if tur == "mayin" and sk == "mantar":       # kurulu mantar: kırmızı benekli şapka, beyaz sap
        cv2.rectangle(img, (x - 8, y - 4), (x + 8, y + 16), (230, 235, 240), -1)
        cv2.ellipse(img, (x, y - 4), (26, 20), 0, 180, 360, (30, 30, 30), -1, LA)
        cv2.ellipse(img, (x, y - 4), (23, 17), 0, 180, 360, (40, 40, 210), -1, LA)
        for dx, dy in ((-10, -12), (6, -16), (14, -8)):
            cv2.circle(img, (x + dx, y + dy), 4, (245, 245, 245), -1, LA)
        return img
    if tur == "sureli" and sk in ("gaz", "kahkaha"):
        _bulut_ciz(img, x, y, r, (70, 190, 90) if sk == "gaz" else (170, 80, 170), t, x * 3 + y,
                   None if sk == "gaz" else "HA")
        return img
    if sk == "domain" and tur == "sureli":      # alan genişletme: arena karakterin rengine bürünür, desen döner
        renk = tuple(int(v) for v in (z.get("renk") or (120, 30, 90)))
        a_ = min(0.45, z["yas"] * 2) * (1 if z.get("sure", 1) > 0.4 else max(0.0, z.get("sure", 0) / 0.4))
        bol = img[AY0:AY0 + AS, AX0:AX0 + AS]
        kat = np.full_like(bol, renk)
        for j in range(8):
            aa = t * 0.8 + j * math.pi / 4
            cv2.line(kat, (AS // 2, AS // 2), (int(AS / 2 + math.cos(aa) * AS), int(AS / 2 + math.sin(aa) * AS)), _acik(renk, 0.4), 10, LA)
        for rr in range(60, AS, 120):
            cv2.circle(kat, (AS // 2, AS // 2), int(rr + (t * 90) % 120), _acik(renk, 0.25), 4, LA)
        img[AY0:AY0 + AS, AX0:AX0 + AS] = cv2.addWeighted(kat, a_, bol, 1 - a_, 0)
        return img
    if sk == "kutsal":       # gökten kutsal ışık sütunu
        if tur == "gecikmeli":
            cv2.circle(img, (x, y), r, (120, 230, 255), 3, LA)
            return img
        if tur == "patlama":
            a_ = max(0.0, 1 - z["yas"] / 0.45)
            img = _isin_ciz(img, (x, AY0 - 200), (x, y), (140, 240, 255), 70, a_)
            return _halka(img, (x, y), r * (0.5 + z["yas"] * 2), (200, 250, 255), 10, a_)
    if tur == "gecikmeli" and sk == "pasta":     # pasta bombası: mumlu pasta, fitil
        cv2.circle(img, (x, y), r, (200, 170, 250), 3, LA)
        cv2.ellipse(img, (x, y + 8), (30, 12), 0, 0, 360, (150, 120, 230), -1, LA)
        cv2.rectangle(img, (x - 30, y - 14), (x + 30, y + 8), (200, 180, 250), -1)
        cv2.ellipse(img, (x, y - 14), (30, 12), 0, 0, 360, (245, 240, 255), -1, LA)
        cv2.line(img, (x, y - 14), (x, y - 36), (240, 240, 240), 4, LA)
        cv2.circle(img, (x, y - 40), 6, (40, 180, 255) if int(t * 10) % 2 else (40, 60, 255), -1, LA)
        return img
    if tur == "mayin" and sk == "muz":            # muz kabuğu: sarı, üç yaprak, kahverengi uç
        for aci in (-50, 0, 50):
            a_ = math.radians(aci - 90)
            q = (int(x + math.cos(a_) * 20), int(y + math.sin(a_) * 20))
            cv2.ellipse(img, q, (9, 20), aci, 0, 360, (30, 30, 30), -1, LA)
            cv2.ellipse(img, q, (7, 18), aci, 0, 360, (60, 220, 250), -1, LA)
        cv2.circle(img, (x, y + 4), 8, (40, 90, 140), -1, LA)
        return img
    if tur == "mayin":
        cv2.circle(img, (x, y), 16, (30, 30, 30), -1, LA)
        cv2.circle(img, (x, y), 6, (40, 40, 230) if int(t * 4) % 2 else (40, 40, 110), -1, LA)
    elif tur == "gecikmeli":
        c = SEKIL_RENK.get(sk, (40, 40, 230))
        if sk not in ("yarik", "domino"):
            cv2.circle(img, (x, y), r, c, 3, LA)
        if sk == "meteor":              # göktaşı: gökten çapraz düşen alevli kaya, yerde büyüyen gölge
            u = max(0.0, min(1.0, z.get("gecikme", 0) / 1.0))
            img = _halka(img, (x, y), r * (0.35 + 0.5 * (1 - u)), (30, 30, 30), -1, 0.25 + 0.25 * (1 - u))
            mx, my = x + 380 * u, y - 900 * u
            yv = np.array([380.0, -900.0]) / 977.0
            for j in range(7, 0, -1):     # alev kuyruğu
                q = (mx + yv[0] * j * 26, my + yv[1] * j * 26)
                img = _halka(img, q, 30 - j * 2.5, (40, 120 + j * 12, 255), -1, 0.55 - j * 0.06)
            cv2.circle(img, (int(mx), int(my)), 30, (60, 170, 255), -1, LA)
            cv2.circle(img, (int(mx), int(my)), 24, (40, 60, 90), -1, LA)
            for (ox, oy, rr_) in ((-8, -6, 6), (7, 5, 5), (4, -10, 4)):
                cv2.circle(img, (int(mx) + ox, int(my) + oy), rr_, (25, 35, 55), -1, LA)
            return img
        if sk == "yarik":               # yer yarığı: zikzak çatlak, kenarında kalkan toz
            u = max(0.0, min(1.0, 1 - z.get("gecikme", 0) / 0.4))
            rnd_ = np.random.default_rng(x * 7 + y)
            pts = [(x - r, y)]
            for k_ in range(1, 6):
                pts.append((int(x - r + k_ * r * 2 / 5), int(y + rnd_.uniform(-14, 14))))
            cv2.polylines(img, [np.array(pts, np.int32)], False, (40, 50, 70), int(4 + 6 * u), LA)
            img = _halka(img, (x, y), r * 0.6, (90, 120, 150), -1, 0.25 * u)
            return img
        if sk == "yanki":               # yankı: içe doğru daralan, titreşen ses halkaları
            u = max(0.0, min(1.0, z.get("gecikme", 0) / 0.5))
            for k_ in range(3):
                img = _halka(img, (x, y), r * (0.4 + u * 1.2) + k_ * 18, (230, 160, 250), 4, 0.6 * (1 - u * 0.5))
            return img
        if sk == "domino":              # dizilmiş domino taşı: yön boyunca dikili, sırası gelince devrilmeye başlar
            b_ = z.get("b")
            yx_, yy_ = (float(b_[0]), float(b_[1])) if b_ is not None else (1.0, 0.0)
            u = max(0.0, min(1.0, 1 - z.get("gecikme", 0) / 0.15))
            boy_ = 16 + 48 * u                                                     # devrildikçe yukarıdan uzun görünür
            aci_ = math.degrees(math.atan2(yy_, yx_))
            kutu = cv2.boxPoints(((x + yx_ * boy_ / 2, y + yy_ * boy_ / 2), (boy_, 70), aci_)).astype(np.int32)
            cv2.fillPoly(img, [kutu + 5], (30, 30, 30), LA)
            cv2.fillPoly(img, [kutu], (245, 245, 240), LA)
            cv2.polylines(img, [kutu], True, (20, 20, 20), 4, LA)
            return img
        if sk == "sutun":               # taş sütun yükselecek: yerde genişleyen çatlaklar, titreyen toz
            G = 0.9
            u = max(0.0, min(1.0, 1 - z.get("gecikme", 0) / G))
            img = _halka(img, (x, y), r * (0.4 + 0.5 * u), (60, 90, 120), -1, 0.25 + 0.3 * u)
            for k_ in range(6):
                a_ = k_ * 1.047 + 0.3
                cv2.line(img, (x, y), (int(x + math.cos(a_) * r * u), int(y + math.sin(a_) * r * u * 0.8)), (30, 45, 60), 4, LA)
            for k_ in range(5):
                dx_ = int(math.sin(t * 40 + k_) * 4)
                cv2.circle(img, (x + int(math.cos(k_ * 1.3) * r * 0.5) + dx_, y + int(math.sin(k_ * 1.3) * r * 0.4)), 6, (120, 150, 180), -1, LA)
            return img
        if sk == "fisek":               # havai fişek roketi: atıldığı yerden yükselip hedefe süzülür, arkasında kıvılcım izi
            G = float(z.get("ad") or 1.0)
            u = max(0.0, min(1.0, 1 - z.get("gecikme", 0) / max(0.05, G)))
            b_ = z.get("b")
            bx, by = (float(b_[0]), float(b_[1])) if b_ is not None else (x, y)
            img = _halka(img, (x, y), r * (0.3 + 0.5 * u), (60, 60, 230), 3, 0.3 + 0.4 * u)
            for k_ in range(8):                                                    # kıvılcım izi
                uu = max(0.0, u - k_ * 0.03)
                qx_ = bx + (x - bx) * uu
                qy_ = by + (y - by) * uu - math.sin(math.pi * uu) * 260
                cv2.circle(img, (int(qx_ + 6 * math.sin(t * 40 + k_)), int(qy_)), max(2, 8 - k_), (80, 200, 255), -1, LA)
            px_ = bx + (x - bx) * u
            py_ = by + (y - by) * u - math.sin(math.pi * u) * 260
            a_ = math.atan2((y - by) - math.cos(math.pi * u) * math.pi * 260, (x - bx) + 1e-6)
            ux_, uy_ = math.cos(a_), math.sin(a_)
            cv2.line(img, (int(px_ - ux_ * 26), int(py_ - uy_ * 26)), (int(px_ + ux_ * 18), int(py_ + uy_ * 18)), (25, 25, 30), 16, LA)
            cv2.line(img, (int(px_ - ux_ * 24), int(py_ - uy_ * 24)), (int(px_ + ux_ * 16), int(py_ + uy_ * 16)), (60, 60, 220), 11, LA)
            cv2.circle(img, (int(px_ + ux_ * 20), int(py_ + uy_ * 20)), 7, (245, 245, 250), -1, LA)
            return img
        if sk == "comlek":              # çömlek: atıldığı yerden kavisle uçan kiremit rengi testi, hedefte büyüyen gölge
            G = float(z.get("ad") or 0.85)
            u = max(0.0, min(1.0, 1 - z.get("gecikme", 0) / max(0.05, G)))
            b_ = z.get("b")
            bx, by = (float(b_[0]), float(b_[1])) if b_ is not None else (x, y)
            px_ = int(bx + (x - bx) * u)
            py_ = int(by + (y - by) * u - math.sin(math.pi * u) * 300)
            img = _halka(img, (x, y), 18 + 26 * u, (30, 30, 30), -1, 0.15 + 0.3 * u)
            a_ = u * 540
            govde = cv2.ellipse2Poly((px_, py_ + 6), (30, 34), int(a_), 0, 360, 20)
            cv2.fillPoly(img, [govde], (60, 110, 190), LA)
            cv2.polylines(img, [govde], True, (25, 40, 70), 3, LA)
            ux_, uy_ = math.cos(math.radians(a_ - 90)), math.sin(math.radians(a_ - 90))
            cv2.line(img, (int(px_ + ux_ * 30), int(py_ + 6 + uy_ * 30)), (int(px_ + ux_ * 46), int(py_ + 6 + uy_ * 46)), (25, 40, 70), 16, LA)
            cv2.line(img, (int(px_ + ux_ * 30), int(py_ + 6 + uy_ * 30)), (int(px_ + ux_ * 46), int(py_ + 6 + uy_ * 46)), (70, 125, 200), 11, LA)
            cv2.ellipse(img, (px_, py_ + 6), (24, 8), int(a_), 0, 360, (240, 240, 245), 2, LA)          # beyaz desen şeridi
            return img
        if sk == "lobut":               # hokkabaz lobutu: atıldığı yerden kavis çizerek döne döne uçar, hedefte büyüyen gölge
            G = float(z.get("ad") or 0.9)
            u = max(0.0, min(1.0, 1 - z.get("gecikme", 0) / max(0.05, G)))
            b_ = z.get("b")
            bx, by = (float(b_[0]), float(b_[1])) if b_ is not None else (x, y)
            px_ = bx + (x - bx) * u
            py_ = by + (y - by) * u - math.sin(math.pi * u) * 320
            img = _halka(img, (x, y), 18 + 22 * u, (30, 30, 30), -1, 0.15 + 0.3 * u)
            a_ = u * 900
            ux_, uy_ = math.cos(math.radians(a_)), math.sin(math.radians(a_))
            for w_, rn_ in ((11, (25, 25, 30)), (8, (245, 245, 245))):
                cv2.line(img, (int(px_ - ux_ * 30), int(py_ - uy_ * 30)), (int(px_ + ux_ * 20), int(py_ + uy_ * 20)), rn_, w_ * 2, LA)
            cv2.circle(img, (int(px_ - ux_ * 30), int(py_ - uy_ * 30)), 16, (25, 25, 30), -1, LA)
            cv2.circle(img, (int(px_ - ux_ * 30), int(py_ - uy_ * 30)), 13, (245, 245, 245), -1, LA)
            cv2.line(img, (int(px_ - ux_ * 12 - uy_ * 9), int(py_ - uy_ * 12 + ux_ * 9)),
                     (int(px_ - ux_ * 12 + uy_ * 9), int(py_ - uy_ * 12 - ux_ * 9)), (50, 50, 220), 5, LA)   # kırmızı bant
            return img
        if sk == "dolap":               # hamalın fırlattığı tahta dolap: havadan dönerek iner, yerde büyüyen gölge
            u = max(0.0, min(1.0, z.get("gecikme", 0) / 1.0))
            img = _halka(img, (x, y), r * (0.35 + 0.55 * (1 - u)), (30, 30, 30), -1, 0.2 + 0.3 * (1 - u))
            my = int(y - 700 * u)
            a_ = u * 220
            kutu = cv2.boxPoints(((x, my), (90, 130), a_)).astype(np.int32)
            cv2.fillPoly(img, [kutu], (40, 85, 140), LA)
            cv2.polylines(img, [kutu], True, (20, 40, 70), 5, LA)
            ic_ = cv2.boxPoints(((x, my), (70, 110), a_)).astype(np.int32)
            cv2.polylines(img, [ic_], True, (30, 65, 110), 3, LA)
            cv2.circle(img, (int(x + math.cos(math.radians(a_)) * 10), int(my + math.sin(math.radians(a_)) * 10)), 5, (80, 200, 240), -1, LA)
            return img
        if sk == "dinamit":             # yere atılan dinamit lokumu: kırmızı çubuklar, kısalan fitil, kıvılcım
            u = max(0.0, min(1.0, z.get("gecikme", 0) / 1.1))
            img = _halka(img, (x, y), r * (0.5 + 0.5 * (1 - u)), (40, 40, 220), 3, 0.5 + 0.4 * math.sin(t * 20))
            for dx in (-14, 0, 14):
                cv2.rectangle(img, (x + dx - 7, y - 22), (x + dx + 7, y + 22), (25, 25, 30), -1)
                cv2.rectangle(img, (x + dx - 5, y - 20), (x + dx + 5, y + 20), (50, 50, 210), -1)
            cv2.line(img, (x - 22, y), (x + 22, y), (60, 150, 230), 4, LA)
            fl = int(10 + 30 * u)
            uc_ = (x + 6, y - 22 - fl)
            cv2.line(img, (x, y - 22), uc_, (50, 60, 70), 3, LA)
            for j_ in range(5):
                a_ = t * 30 + j_ * 1.26
                cv2.line(img, uc_, (int(uc_[0] + math.cos(a_) * 10), int(uc_[1] + math.sin(a_) * 10)), (90, 220, 255), 2, LA)
            return img
        if sk == "can":                 # tepeden düşen dev pirinç çan: yerde büyüyen gölge, inen çan
            u = max(0.0, min(1.0, z.get("gecikme", 0) / 0.9))
            img = _halka(img, (x, y), r * (0.3 + 0.6 * (1 - u)), (30, 30, 30), -1, 0.2 + 0.3 * (1 - u))
            my = int(y - 900 * u)
            pts = np.array([(x - 22, my - 60), (x + 22, my - 60), (x + 34, my - 10), (x + 62, my + 40), (x - 62, my + 40),
                            (x - 34, my - 10)], np.int32)
            cv2.fillPoly(img, [pts], (40, 160, 215), LA)
            cv2.polylines(img, [pts], True, (20, 70, 110), 4, LA)
            cv2.ellipse(img, (x, my - 64), (16, 14), 0, 180, 360, (20, 70, 110), 6, LA)
            cv2.line(img, (x - 58, my + 26), (x + 58, my + 26), (30, 110, 170), 5, LA)
            cv2.circle(img, (x, my + 48), 10, (20, 70, 110), -1, LA)
            cv2.line(img, (x - 14, my - 50), (x - 30, my + 20), (150, 230, 255), 5, LA)
            return img
        if sk == "saksi":               # balkondan düşen saksı: yukarıdan inen toprak saksı + çiçek, yerde büyüyen gölge
            u = max(0.0, min(1.0, z.get("gecikme", 0) / 0.9))
            img = _halka(img, (x, y), r * (0.3 + 0.5 * (1 - u)), (30, 30, 30), -1, 0.2 + 0.3 * (1 - u))
            my = int(y - 800 * u)
            pts = np.array([(x - 26, my - 20), (x + 26, my - 20), (x + 18, my + 22), (x - 18, my + 22)], np.int32)
            cv2.fillPoly(img, [pts], (50, 100, 190), LA)
            cv2.polylines(img, [pts], True, (30, 40, 70), 3, LA)
            cv2.rectangle(img, (x - 30, my - 26), (x + 30, my - 18), (60, 120, 210), -1)
            cv2.line(img, (x, my - 26), (x, my - 50), (60, 150, 60), 4, LA)
            for k_, c_ in enumerate(((80, 80, 230), (200, 120, 230), (60, 200, 250))):
                cv2.circle(img, (x - 14 + k_ * 14, my - 54 - (k_ % 2) * 6), 8, c_, -1, LA)
            return img
        if sk in ("bomba", "gulle", "paket", "kazan", "iksir", "kitap"):
            ic = {"bomba": (30, 30, 30), "gulle": (40, 40, 40), "paket": (60, 120, 190), "kazan": (40, 40, 40),
                  "iksir": (200, 80, 200), "kitap": (60, 60, 160)}[sk]
            if sk in ("paket", "kitap"):
                cv2.rectangle(img, (x - 18, y - 14), (x + 18, y + 14), ic, -1)
            else:
                cv2.circle(img, (x, y), 22, ic, -1, LA)
    elif tur == "patlama":
        kat = img.copy()
        if sk == "yildirim":
            return _simsek_ciz(img, x, y, z["yas"], x * 7 + y, 1.0 + (r - 100) / 200)
        if sk == "domino":  # devrilmiş domino taşı: yere yatmış, üstünde iki gözlü noktalar
            b_ = z.get("b")
            yx_, yy_ = (float(b_[0]), float(b_[1])) if b_ is not None else (1.0, 0.0)
            aci_ = math.degrees(math.atan2(yy_, yx_))
            cx_, cy_ = x + yx_ * 32, y + yy_ * 32
            kutu = cv2.boxPoints(((cx_, cy_), (64, 70), aci_)).astype(np.int32)
            cv2.fillPoly(img, [kutu], (245, 245, 240), LA)
            cv2.polylines(img, [kutu], True, (20, 20, 20), 4, LA)
            cv2.line(img, (int(cx_ - yy_ * 30), int(cy_ + yx_ * 30)), (int(cx_ + yy_ * 30), int(cy_ - yx_ * 30)), (20, 20, 20), 3, LA)
            for q_ in (-1, 1):
                for w_ in (-1, 1):
                    cv2.circle(img, (int(cx_ + yx_ * q_ * 15 + yy_ * w_ * 15), int(cy_ + yy_ * q_ * 15 - yx_ * w_ * 15)), 5, (20, 20, 20), -1, LA)
            if z["yas"] < 0.2:
                img = _halka(img, (x, y), r * (0.5 + z["yas"] * 3), (220, 220, 220), 5, 0.7 * (1 - z["yas"] / 0.2))
            return img
        if sk == "fisek":  # havai fişek patladı: rengârenk yıldız kıvılcımları her yöne saçılır, aşağı süzülür
            u = min(1.0, z["yas"] / 0.55)
            renkler_ = ((60, 60, 240), (60, 220, 255), (240, 120, 60), (120, 240, 120), (230, 90, 220))
            for k_ in range(18):
                a_ = k_ * 0.349 + x * 0.01
                d_ = r * (0.2 + 1.0 * u)
                qx_, qy_ = x + math.cos(a_) * d_, y + math.sin(a_) * d_ + 60 * u * u
                rn_ = renkler_[k_ % 5]
                cv2.line(img, (int(x + math.cos(a_) * d_ * 0.6), int(y + math.sin(a_) * d_ * 0.6 + 40 * u * u)), (int(qx_), int(qy_)),
                         rn_, 4, LA)
                cv2.circle(img, (int(qx_), int(qy_)), max(2, int(8 * (1 - u))), (255, 255, 255), -1, LA)
            if z["yas"] < 0.12:
                img = _halka(img, (x, y), r * 0.5, (255, 255, 255), -1, 0.6)
            return img
        if sk == "sutun":  # taş sütun yerden fırlar, sonra geri gömülür
            u = min(1.0, z["yas"] / 0.6)
            boy_ = int(150 * math.sin(math.pi * min(1.0, u * 1.3)))
            w_ = int(r * 0.55)
            cv2.ellipse(img, (x, y), (w_ + 10, int(w_ * 0.45) + 6), 0, 0, 360, (40, 55, 70), -1, LA)
            if boy_ > 4:
                cv2.rectangle(img, (x - w_, y - boy_), (x + w_, y), (25, 30, 40), -1)
                cv2.rectangle(img, (x - w_ + 5, y - boy_ + 5), (x + w_ - 5, y), (110, 130, 150), -1)
                cv2.ellipse(img, (x, y - boy_), (w_, int(w_ * 0.4)), 0, 0, 360, (150, 170, 190), -1, LA)
                cv2.ellipse(img, (x, y - boy_), (w_, int(w_ * 0.4)), 0, 0, 360, (25, 30, 40), 4, LA)
                for k_ in range(3):
                    yy_ = y - boy_ + 20 + k_ * max(1, boy_ // 4)
                    cv2.line(img, (x - w_ + 10, yy_), (x - w_ + 30 + k_ * 10, yy_ + 10), (60, 75, 90), 3, LA)
            return img
        if sk == "su_dalga":  # sünger sıkıldı: dışa yayılan mavi su halkası, saçılan damlalar
            u = min(1.0, z["yas"] / 0.45)
            img = _halka(img, (x, y), r * (0.25 + 0.75 * u), (230, 170, 80), 14, 0.7 * (1 - u))
            img = _halka(img, (x, y), r * (0.15 + 0.6 * u), (250, 220, 170), 6, 0.6 * (1 - u))
            for k_ in range(14):
                a_ = k_ * 0.449 + x * 0.01
                d_ = r * (0.2 + 0.85 * u)
                cv2.circle(img, (int(x + math.cos(a_) * d_), int(y + math.sin(a_) * d_ + 30 * u * u)), max(3, int(10 * (1 - u))), (240, 190, 110), -1, LA)
            return img
        if sk == "comlek":  # çömlek kırıldı: kiremit tozu bulutu
            u = min(1.0, z["yas"] / 0.4)
            img = _halka(img, (x, y), r * (0.3 + 0.6 * u), (80, 130, 200), -1, 0.35 * (1 - u))
            return img
        if sk == "lobut":  # lobut çarptı: küçük yıldız patlaması
            u = min(1.0, z["yas"] / 0.3)
            for k_ in range(6):
                a_ = k_ * 1.047 + 0.3
                cv2.line(img, (int(x + math.cos(a_) * 20 * u), int(y + math.sin(a_) * 20 * u)),
                         (int(x + math.cos(a_) * 60 * u), int(y + math.sin(a_) * 60 * u)), (90, 230, 255), 5, LA)
            return img
        if sk == "dolap":  # dolap yere çakıldı: tahta parçaları saçılır, toz halkası
            u = min(1.0, z["yas"] / 0.45)
            img = _halka(img, (x, y), r * (0.5 + u * 0.8), (170, 190, 210), 10, 0.7 * (1 - u))
            for k_ in range(7):
                a_ = k_ * 0.9 + x * 0.01
                q_ = (int(x + math.cos(a_) * r * u), int(y + math.sin(a_) * r * u * 0.8))
                cv2.rectangle(img, (q_[0] - 14, q_[1] - 5), (q_[0] + 14, q_[1] + 5), (40, 85, 140), -1)
            return img
        if sk == "can":    # çan yere indi: altın ses halkaları
            u = min(1.0, z["yas"] / 0.45)
            for k_ in range(3):
                img = _halka(img, (x, y), r * (0.4 + u * 1.1) + k_ * 22, (60, 200, 250), 6, 0.8 * (1 - u))
            return img
        if sk == "yarik":  # yarıktan fışkıran kayalar
            u = min(1.0, z["yas"] / 0.4)
            for k_ in range(5):
                a_ = k_ * 1.25 + x * 0.01
                h_ = int(60 * math.sin(math.pi * u))
                q = (int(x + math.cos(a_) * r * 0.5), int(y + math.sin(a_) * r * 0.3) - h_)
                cv2.circle(img, q, 16 - k_, (60, 80, 110), -1, LA)
                cv2.circle(img, q, 16 - k_, (30, 40, 55), 3, LA)
            img = _halka(img, (x, y), r * (0.4 + 0.8 * u), (120, 150, 180), 10 * (1 - u) + 2, 0.8 * (1 - u))
            return img
        if sk == "inis":   # yere çakılma: genişleyen şok halkası + toz
            u = min(1.0, z["yas"] / 0.4)
            img = _halka(img, (x, y), r * (0.3 + 0.9 * u), (200, 220, 230), 18 * (1 - u) + 2, 0.9 * (1 - u))
            img = _halka(img, (x, y), r * (0.2 + 0.6 * u), (120, 140, 150), -1, 0.35 * (1 - u))
            _kivilcim(img, (x, y), z["yas"] * 0.8, x + y, (150, 170, 180), 18, 600)
            return img
        else:
            c = SEKIL_RENK.get(sk, (40, 170, 255))
            if sk in ("bomba", "mayin", "gulle", "paket", "meteor"):
                c = (40, 170, 255)
            rr = int(r * (0.4 + 1.2 * min(1.0, z["yas"] / 0.25)))
            cv2.circle(kat, (x, y), rr, c, -1, LA)
            cv2.circle(kat, (x, y), int(rr * 0.6), _acik(c, 0.5), -1, LA)
        a = max(0.0, 0.85 - z["yas"] * 1.8)
        img = cv2.addWeighted(kat, a, img, 1 - a, 0)
    elif tur == "sureli":
        if sk in ("kara_delik", "girdap_kum", "hortum", "elektrik", "ses_dalga", "ruh"):
            renkler = {"kara_delik": lambda j: (130 + j * 20, 30, 90 + j * 20),
                       "girdap_kum": lambda j: (60 + j * 12, 140 + j * 12, 190 + j * 8),
                       "hortum": lambda j: (190 + j * 10, 190 + j * 10, 185 + j * 10),
                       "elektrik": lambda j: (255, 200 + j * 8, 60 + j * 20),
                       "ses_dalga": lambda j: (220, 60 + j * 20, 200),
                       "ruh": lambda j: (200 + j * 8, 230, 160 + j * 12)}[sk]
            for j in range(6):
                aa = t * (5 if sk == "hortum" else 3) + j
                cv2.ellipse(img, (x, y), (int(r * (1 - j / 7)), int(r * (1 - j / 7))), 0, math.degrees(aa),
                            math.degrees(aa) + 250, renkler(j), 4, LA)
            if sk == "kara_delik":
                cv2.circle(img, (x, y), int(r * 0.25), (0, 0, 0), -1, LA)
            elif sk == "elektrik":
                _kivilcim(img, (x, y), (t * 4) % 0.3, int(t * 50) + x, (255, 230, 120), 8, int(r * 2))
            else:
                img = _halka(img, (x, y), r * 0.25, renkler(3), -1, 0.5)
        else:
            c = {"ates": (30, 110, 240), "asit": (60, 220, 120), "zehir": (190, 70, 170), "kum": (120, 190, 220),
                 "su": (230, 170, 80), "boya": (200, 120, 250), "cay": (30, 60, 160),
                 "kar": (250, 248, 240), "bal": (40, 180, 240), "balcik": (80, 200, 110)}.get(sk, (30, 110, 240))
            kat = img.copy()
            cv2.circle(kat, (x, y), r, c, -1, LA)
            img = cv2.addWeighted(kat, 0.33, img, 0.67, 0)
    return img


def _kafes_ciz(img, g_):
    """Demir kafes: yukarıdan iner, dikey parmaklıklar, üst-alt kalın çerçeve, köşede kilit (dövüşçülerin ÜSTÜNE çizilir)."""
    import cv2
    LA = cv2.LINE_AA
    kx, ky, R = int(g_["hp"][0]), int(g_["hp"][1]), int(g_["r"])
    in_ = int((1 - g_["u"]) * 260)
    ust, alt = ky - R - in_, ky + R - in_
    for q_ in range(-R, R + 1, R // 4):
        cv2.line(img, (kx + q_, ust), (kx + q_, alt), (25, 25, 30), 9, LA)
        cv2.line(img, (kx + q_, ust), (kx + q_, alt), (150, 150, 160), 4, LA)
    for yy_ in (ust, alt):
        cv2.rectangle(img, (kx - R - 8, yy_ - 9), (kx + R + 8, yy_ + 9), (25, 25, 30), -1, LA)
        cv2.rectangle(img, (kx - R - 5, yy_ - 6), (kx + R + 5, yy_ + 6), (110, 110, 120), -1, LA)
    cv2.rectangle(img, (kx + R - 20, ky - in_ - 12), (kx + R + 12, ky - in_ + 18), (40, 170, 220), -1, LA)    # kilit
    cv2.circle(img, (kx + R - 4, ky - in_ - 12), 11, (40, 170, 220), 4, LA)


def _kok_sar_ciz(img, g_, t):
    """Kök druidinin kökleri rakibin gövdesine dolanır: yerden çıkan kıvrık kökler, uçlarında yapraklar (rakibin ÜSTÜNE)."""
    import cv2
    LA = cv2.LINE_AA
    ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
    for q_ in range(3):
        yy_ = oy_ + or_ // 2 - q_ * (or_ // 2)
        gen_ = int(or_ * (1.05 - 0.12 * q_)) + 8
        cv2.ellipse(img, (ox_, yy_), (gen_, int(or_ * 0.32)), (q_ - 1) * 12, 10, 170, (25, 40, 55), 16, LA)
        cv2.ellipse(img, (ox_, yy_), (gen_, int(or_ * 0.32)), (q_ - 1) * 12, 10, 170, (40, 90, 130), 9, LA)
    for s_ in (-1, 1):
        cv2.line(img, (ox_ + s_ * (or_ + 6), oy_ + or_), (ox_ + s_ * (or_ - 6), oy_ - or_ // 2), (25, 40, 55), 14, LA)
        cv2.line(img, (ox_ + s_ * (or_ + 6), oy_ + or_), (ox_ + s_ * (or_ - 6), oy_ - or_ // 2), (40, 90, 130), 8, LA)
        cv2.ellipse(img, (ox_ + s_ * (or_ - 6), oy_ - or_ // 2 - 12), (18, 9), s_ * 40, 0, 360, (70, 170, 80), -1, LA)


def _carsaf_ciz(img, g_, t):
    """Çamaşırcının çarşafı: rakibin üstüne örtülen beyaz, dalgalı etekli ıslak çarşaf, iki göz deliği, damlayan su."""
    import cv2
    LA = cv2.LINE_AA
    ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
    pts_ = [(ox_ - or_ - 14, oy_ + or_ - 4)]
    for q_ in range(9):
        a_ = math.pi + math.pi * q_ / 8
        pts_.append((int(ox_ + math.cos(a_) * (or_ + 12)), int(oy_ - 6 + math.sin(a_) * (or_ + 18))))
    pts_.append((ox_ + or_ + 14, oy_ + or_ - 4))
    for q_ in range(7):                                                                     # dalgalı etek
        x_ = ox_ + or_ + 14 - q_ * (2 * or_ + 28) / 6
        pts_.append((int(x_), int(oy_ + or_ + 12 + 12 * math.sin(q_ * 1.7 + t * 9))))
    p_ = np.array(pts_, np.int32)
    cv2.fillPoly(img, [p_], (245, 245, 250), LA)
    cv2.polylines(img, [p_], True, (90, 100, 120), 5, LA)
    for s_ in (-1, 1):
        cv2.ellipse(img, (ox_ + s_ * or_ // 3, oy_ - or_ // 4), (9, 13), 0, 0, 360, (40, 40, 50), -1, LA)
    for q_ in range(3):                                                                     # damlalar
        yy_ = oy_ + or_ + 20 + int(((t * 2 + q_ * 0.33) % 1.0) * 60)
        cv2.circle(img, (ox_ - or_ // 2 + q_ * or_ // 2, yy_), 6, (230, 180, 90), -1, LA)


def _balon_bag_ciz(img, g_, h_, t):
    """Balon soytarısının bağladığı renkli balonlar: ipler rakibe iner; rakip havalanınca balonlar büyür, onunla yükselir."""
    import cv2
    LA = cv2.LINE_AA
    ox_, oy_, or_ = int(h_["p"][0]), int(h_["p"][1]), int(h_["r"])
    if h_.get("hava", 0) > 0:
        u = 1 - h_["hava"] / max(1e-6, h_.get("hava_top", 1.0))
        oy_ -= int(math.sin(math.pi * u) * 220)
        or_ = int(or_ * (1 + 0.45 * math.sin(math.pi * u)))
    ucan_ = float(g_["ucan"]) > 0
    n_ = 3 if ucan_ else int(g_["n"])
    for q_ in range(n_):
        rn_ = ((60, 60, 230), (40, 200, 250), (230, 120, 60))[q_ % 3]
        sal_ = math.sin(t * 4 + q_ * 2) * 10
        bx_ = ox_ + (q_ - 1) * 50 + int(sal_)
        by_ = oy_ - or_ - (120 if ucan_ else 90) - (q_ % 2) * 24
        br_ = 36 if ucan_ else 28
        cv2.line(img, (ox_ + (q_ - 1) * 10, oy_ - or_ + 6), (bx_, by_ + int(br_ * 1.2)), (60, 60, 60), 3, LA)
        cv2.ellipse(img, (bx_, by_), (br_ + 3, int(br_ * 1.2) + 3), 0, 0, 360, (30, 30, 40), -1, LA)
        cv2.ellipse(img, (bx_, by_), (br_, int(br_ * 1.2)), 0, 0, 360, rn_, -1, LA)
        cv2.ellipse(img, (bx_ - br_ // 3, by_ - br_ // 2), (br_ // 4, br_ // 3), -30, 0, 360, (255, 255, 255), -1, LA)
        cv2.fillPoly(img, [np.array([(bx_ - 7, by_ + int(br_ * 1.2) + 7), (bx_ + 7, by_ + int(br_ * 1.2) + 7),
                                     (bx_, by_ + int(br_ * 1.2) - 2)], np.int32)], rn_, LA)


def _turna_ciz(img, x, y, aci, t, boy=1.0):
    """Kâğıt turna: beyaz katlı gövde, çırpan iki üçgen kanat, sivri baş ve kuyruk, ince katlama çizgileri."""
    import cv2
    LA = cv2.LINE_AA
    ux, uy = math.cos(aci), math.sin(aci)
    nx, ny = -uy, ux
    s = 40 * boy
    kan = 0.55 + 0.45 * math.sin(t * 14 + x * 0.01)

    def P(a, b):
        return (int(x + ux * a * s + nx * b * s), int(y + uy * a * s + ny * b * s))
    for yon in (1, -1):
        kanat = np.array([P(0.3, 0), P(-0.4, 0), P(-0.1, yon * 1.3 * kan)], np.int32)
        cv2.fillPoly(img, [kanat], (235, 235, 240) if yon > 0 else (215, 215, 225), LA)
        cv2.polylines(img, [kanat], True, (60, 60, 70), 3, LA)
    govde = np.array([P(1.2, -0.05), P(0.3, -0.18), P(-0.6, 0), P(-1.2, -0.25), P(-0.7, 0.12), P(0.3, 0.18)], np.int32)
    cv2.fillPoly(img, [govde], (250, 250, 252), LA)
    cv2.polylines(img, [govde], True, (60, 60, 70), 3, LA)
    cv2.line(img, P(0.9, -0.05), P(-0.9, 0), (180, 180, 190), 2, LA)


def minyon_ciz(img, p, r, renk, sekil, t) -> None:
    import cv2
    LA = cv2.LINE_AA
    x, y, r = int(p[0]), int(p[1]), int(r)
    if sekil == "turna":           # saldıran kâğıt turna
        _turna_ciz(img, x, y, t * 0.0 + (x * 0.013 + y * 0.007), t, 1.1)
        return
    if sekil == "kaya":            # dev yuvarlanan kaya: gri gövde, dönen çatlak çizgileri, yosun lekeleri, altında toz
        don_ = t * 5.0 + x * 0.01
        cv2.ellipse(img, (x, y + r - 6), (r, r // 4), 0, 0, 360, (150, 160, 170), -1, LA)                  # toz
        cv2.circle(img, (x, y), r + 5, (30, 30, 35), -1, LA)
        cv2.circle(img, (x, y), r, (120, 125, 130), -1, LA)
        cv2.circle(img, (x - r // 4, y - r // 4), int(r * 0.55), (150, 155, 160), -1, LA)
        for q_ in range(3):
            a_ = don_ + q_ * 2.1
            p1 = (int(x + math.cos(a_) * r * 0.15), int(y + math.sin(a_) * r * 0.15))
            p2 = (int(x + math.cos(a_ + 0.4) * r * 0.6), int(y + math.sin(a_ + 0.4) * r * 0.6))
            p3 = (int(x + math.cos(a_ + 0.1) * r * 0.92), int(y + math.sin(a_ + 0.1) * r * 0.92))
            cv2.polylines(img, [np.array([p1, p2, p3], np.int32)], False, (60, 60, 65), 4, LA)
        for q_ in range(2):
            a_ = don_ * 0.7 + q_ * 3.0
            cv2.circle(img, (int(x + math.cos(a_) * r * 0.55), int(y + math.sin(a_) * r * 0.55)), r // 6, (80, 140, 90), -1, LA)
        return
    if sekil == "nota":            # uçan müzik notası: renkli yuvarlak baş, sap ve bayrak, hafifçe sallanır
        renk_ = ((200, 60, 230), (60, 200, 250), (250, 130, 60))[(x // 37) % 3]
        sal_ = int(5 * math.sin(t * 9 + x * 0.05))
        cv2.ellipse(img, (x, y + sal_), (r + 3, int(r * 0.75) + 3), -20, 0, 360, (25, 25, 30), -1, LA)
        cv2.ellipse(img, (x, y + sal_), (r, int(r * 0.75)), -20, 0, 360, renk_, -1, LA)
        cv2.line(img, (x + r - 2, y + sal_), (x + r - 2, y + sal_ - 3 * r), (25, 25, 30), 7, LA)
        cv2.line(img, (x + r - 2, y + sal_), (x + r - 2, y + sal_ - 3 * r), renk_, 4, LA)
        cv2.line(img, (x + r - 2, y + sal_ - 3 * r), (x + 2 * r + 4, y + sal_ - 2 * r), renk_, 5, LA)
        return
    if sekil == "mumya":           # mumya: sargılı bej gövde, kollar önde uzanmış, yanan iki göz, sallanarak yürür
        sal_ = int(5 * math.sin(t * 8 + x))
        for s_ in (-1, 1):
            cv2.line(img, (x + s_ * r // 2, y - r // 4), (x + s_ * r // 2 + r, y - r // 4 + sal_), (25, 25, 30), 9, LA)
            cv2.line(img, (x + s_ * r // 2, y - r // 4), (x + s_ * r // 2 + r, y - r // 4 + sal_), (190, 215, 225), 6, LA)
        cv2.ellipse(img, (x, y), (int(r * 0.75) + 2, r + 2), 0, 0, 360, (25, 25, 30), -1, LA)
        cv2.ellipse(img, (x, y), (int(r * 0.75), r), 0, 0, 360, (200, 225, 235), -1, LA)
        for q_ in range(5):
            yy_ = y - r + 6 + q_ * (2 * r - 12) // 4
            cv2.line(img, (x - int(r * 0.7), yy_ + 4), (x + int(r * 0.7), yy_ - 4), (150, 175, 190), 2, LA)
        for s_ in (-1, 1):
            cv2.circle(img, (x + s_ * r // 4, y - r // 2), 4, (40, 220, 250), -1, LA)
        return
    if sekil == "kopek":           # köpek: kahverengi gövde, sarkık kulaklar, sallanan kuyruk, koşarken zıplar
        zip_ = int(abs(math.sin(t * 16 + x)) * 4)
        y -= zip_
        kah, koyu = (50, 100, 160), (30, 60, 100)
        for dx in (-r // 2, r // 2):
            cv2.line(img, (x + dx, y + r // 3), (x + dx + int(4 * math.sin(t * 18 + dx)), y + r), koyu, 5, LA)    # bacaklar
        kuy = math.sin(t * 25 + x) * 0.6
        cv2.line(img, (x - r, y - 2), (x - r - int(r * 0.7 * math.cos(kuy)), y - int(r * 0.7) - int(6 * math.sin(kuy))), kah, 5, LA)
        cv2.ellipse(img, (x, y), (r, int(r * 0.6)), 0, 0, 360, (20, 20, 25), -1, LA)
        cv2.ellipse(img, (x, y), (r - 2, int(r * 0.6) - 2), 0, 0, 360, kah, -1, LA)
        hx = x + int(r * 0.85)
        cv2.circle(img, (hx, y - r // 2), int(r * 0.55) + 2, (20, 20, 25), -1, LA)
        cv2.circle(img, (hx, y - r // 2), int(r * 0.55), kah, -1, LA)
        cv2.ellipse(img, (hx - r // 4, y - r // 3), (r // 5, r // 3), 15, 0, 360, koyu, -1, LA)          # sarkık kulak
        cv2.circle(img, (hx + r // 2, y - r // 2), 3, (20, 20, 25), -1, LA)                              # burun
        cv2.circle(img, (hx + r // 6, y - int(r * 0.7)), 2, (20, 20, 25), -1, LA)                         # göz
        cv2.line(img, (x + r // 3, y - int(r * 0.35)), (hx - r // 4, y - int(r * 0.1)), (40, 40, 210), 3, LA)  # kırmızı tasma
        return
    if sekil == "orumcek":         # yavru örümcek: mor-siyah gövde, sekiz ince kıpır kıpır bacak, kırmızı gözler
        for s_ in (-1, 1):
            for j_ in range(4):
                a_ = math.radians(-60 + j_ * 40) + 0.25 * math.sin(t * 20 + j_ + x)
                dx_ = int(math.cos(a_) * r * 1.6) * s_
                dy_ = int(math.sin(a_) * r * 1.2)
                cv2.line(img, (x, y), (x + dx_ // 2, y + dy_ - r // 2), (30, 20, 35), 3, LA)
                cv2.line(img, (x + dx_ // 2, y + dy_ - r // 2), (x + dx_, y + dy_ + r // 3), (30, 20, 35), 3, LA)
        cv2.ellipse(img, (x, y + 3), (r, int(r * 0.85)), 0, 0, 360, (60, 25, 70), -1, LA)
        cv2.circle(img, (x, y - r // 2), r // 2 + 2, (40, 20, 45), -1, LA)
        for s_ in (-1, 1):
            cv2.circle(img, (x + s_ * (r // 4), y - r // 2 - 1), 2, (40, 40, 240), -1, LA)
        return
    if sekil == "koyun":           # koyun: kabarık beyaz yün, siyah yüz ve bacaklar, koşarken zıplar
        r = int(r * 1.35)
        zip_ = int(abs(math.sin(t * 14 + x)) * 5)
        y -= zip_
        for dx in (-r // 2, r // 2):
            cv2.line(img, (x + dx, y + r // 2), (x + dx, y + r + 6), (30, 30, 30), 5, LA)
        for a_ in range(0, 360, 45):
            cv2.circle(img, (int(x + math.cos(math.radians(a_)) * r * 0.55), int(y + math.sin(math.radians(a_)) * r * 0.45)),
                       r // 2 + 2, (40, 40, 45), -1, LA)
        for a_ in range(0, 360, 45):
            cv2.circle(img, (int(x + math.cos(math.radians(a_)) * r * 0.55), int(y + math.sin(math.radians(a_)) * r * 0.45)),
                       r // 2, (245, 245, 240), -1, LA)
        cv2.circle(img, (x, y), r // 2 + 2, (245, 245, 240), -1, LA)
        cv2.ellipse(img, (x - r, y - 2), (r // 2, int(r * 0.4)), 0, 0, 360, (40, 40, 45), -1, LA)
        cv2.circle(img, (x - r - 4, y - 5), 2, (255, 255, 255), -1, LA)
        return
    if sekil == "ari":
        cv2.ellipse(img, (x, y), (r + 3, r), 0, 0, 360, (40, 210, 250), -1, LA)
        cv2.line(img, (x - 3, y - r), (x - 3, y + r), (20, 20, 20), 3, LA)
        cv2.ellipse(img, (x, y - r), (r, r // 2), 0, 0, 360, (240, 240, 240), -1, LA)
    elif sekil == "yarasa":
        k = int(abs(math.sin(t * 20)) * r)
        cv2.fillPoly(img, [np.array([(x, y), (x - r * 2, y - k), (x - r, y + 4)], np.int32)], (30, 20, 30), LA)
        cv2.fillPoly(img, [np.array([(x, y), (x + r * 2, y - k), (x + r, y + 4)], np.int32)], (30, 20, 30), LA)
        cv2.circle(img, (x, y), r // 2 + 2, (40, 30, 40), -1, LA)
    elif sekil == "marti":   # martı: beyaz gövde, gri çırpan kanatlar, sarı gaga
        k = int(math.sin(t * 16 + x * 0.05) * r * 0.9)
        for dx in (-1, 1):
            cv2.fillPoly(img, [np.array([(x, y), (x + dx * r * 2, y - k), (x + dx * int(r * 1.3), y + 3)], np.int32)],
                         (175, 170, 165), LA)
            cv2.line(img, (x + dx * int(r * 1.7), y - int(k * 0.85)), (x + dx * r * 2, y - k), (40, 40, 40), 3, LA)
        cv2.ellipse(img, (x, y), (r, int(r * 0.7)), 0, 0, 360, (250, 250, 250), -1, LA)
        cv2.circle(img, (x + r // 2, y - 3), 2, (20, 20, 20), -1, LA)
        cv2.fillPoly(img, [np.array([(x + r, y - 2), (x + r + 9, y), (x + r, y + 4)], np.int32)], (40, 200, 250), LA)
    elif sekil in ("tavuk", "guvercin"):
        cv2.circle(img, (x, y), r, (245, 245, 245), -1, LA)
        cv2.circle(img, (x, y), r, (30, 30, 30), 2, LA)
        if sekil == "tavuk":
            cv2.circle(img, (x, y - r), r // 3, (40, 40, 220), -1, LA)
        cv2.fillPoly(img, [np.array([(x + r, y), (x + r + 8, y + 3), (x + r, y + 6)], np.int32)], (40, 190, 250), LA)
    elif sekil.startswith("balon"):          # balon (renk_i varsa rengârenk)
        if ":" in sekil:
            renk = [(60, 60, 230), (230, 150, 40), (60, 200, 250), (90, 190, 80), (200, 90, 200)][int(sekil.split(":")[1]) % 5]
        cv2.ellipse(img, (x, y), (r, int(r * 1.2)), 0, 0, 360, renk, -1, LA)
        cv2.ellipse(img, (x - r // 3, y - r // 2), (max(2, r // 5), max(3, r // 3)), -20, 0, 360, (255, 255, 255), -1, LA)
        cv2.line(img, (x, y + int(r * 1.2)), (x + 3, y + int(r * 2)), (60, 60, 60), 2, LA)
    elif sekil == "golge":   # gölge asker: mor-siyah, parlayan gözler
        cv2.circle(img, (x, y), r + 4, (90, 30, 60), -1, LA)
        cv2.circle(img, (x, y), r, (35, 20, 30), -1, LA)
        for dx in (-r // 3, r // 3):
            cv2.circle(img, (x + dx, y - 2), max(2, r // 6), (255, 160, 90), -1, LA)
    elif sekil == "kurt":
        cv2.circle(img, (x, y), r, (200, 200, 210), -1, LA)
        for dx in (-1, 1):
            cv2.fillPoly(img, [np.array([(x + dx * r // 2, y - r + 4), (x + dx * r, y - r - 8), (x + dx * r, y - r // 3)], np.int32)],
                         (200, 200, 210), LA)
        cv2.circle(img, (x, y), r, (20, 20, 20), 2, LA)
    elif sekil == "mumya":
        cv2.circle(img, (x, y), r, (205, 225, 230), -1, LA)
        cv2.line(img, (x - r, y - 3), (x + r, y + 3), (150, 170, 175), 3, LA)
    else:
        cv2.circle(img, (x, y), r, renk, -1, LA)
        cv2.circle(img, (x, y), r, (20, 20, 20), 3, LA)


# ================================================================ elde tutulan silah (rakibe doğrultur)
_TUFEKCI = {"soldier", "marksman", "hunter"}


def elde_turu(k: dict) -> str:
    if k.get("elde"):
        return k["elde"]
    if k.get("gor", {}).get("top"):
        return ""
    for s in k.get("saldiri", []):
        if s["t"] != "mermi":
            continue
        sk = s.get("sekil", "")
        if sk == "kursun":
            return "tufek" if k["id"] in _TUFEKCI else "tabanca"
        return {"ok": "yay", "su": "hortum", "siringa": "siringa", "buz": "asa", "ruh": "asa", "yildiz": "asa",
                "sok": "tabanca", "lazer": "lazer", "web": "bilek"}.get(sk, "")
    return ""


def elde_ciz(img, tur, merkez, yon, r, tepme=0.0, renk=(200, 200, 200)) -> None:
    """Karakterin elindeki silah: rakibe doğru bakar, ateş edince geri teper ve namlu alevi çıkar."""
    import cv2
    if not tur:
        return
    LA = cv2.LINE_AA
    n = np.array(yon, float)
    n = n / max(1e-6, float(np.linalg.norm(n)))
    d = np.array([-n[1], n[0]])
    if n[0] < 0:
        d = -d   # silah ters dönmesin (kabza hep aşağıda)
    s = r / 60.0 * 1.3
    tab = np.array(merkez, float) + n * (r * 0.92 - tepme * 16 * s) + d * r * 0.35

    def P(u, v):
        q = tab + n * u * s + d * v * s
        return (int(q[0]), int(q[1]))

    def kutu(u0, u1, v0, v1, c):
        pts = np.array([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)], np.int32)
        cv2.fillPoly(img, [pts], c, LA)
        cv2.polylines(img, [pts], True, (20, 20, 20), max(2, int(3 * s)), LA)
    namlu = None
    if tur == "tabanca":
        kutu(-4, 44, -9, 4, (70, 70, 78))
        kutu(-4, 10, 4, 26, (40, 70, 110))
        namlu = 46
    elif tur == "tufek":
        kutu(-34, -4, -6, 10, (40, 80, 130))
        kutu(-6, 70, -8, 4, (60, 60, 66))
        kutu(10, 30, 4, 18, (50, 50, 55))
        namlu = 72
    elif tur == "yay":
        c = (40, 90, 150)
        q = [P(4, -46), P(22, -20), P(26, 0), P(22, 20), P(4, 46)]
        cv2.polylines(img, [np.array(q, np.int32)], False, (20, 20, 20), max(4, int(10 * s)), LA)
        cv2.polylines(img, [np.array(q, np.int32)], False, c, max(3, int(7 * s)), LA)
        cek = 8 - 18 * tepme
        cv2.line(img, P(4, -46), P(cek, 0), (230, 230, 230), 2, LA)
        cv2.line(img, P(cek, 0), P(4, 46), (230, 230, 230), 2, LA)
    elif tur == "hortum":
        kutu(-4, 40, -7, 7, (40, 40, 200))
        kutu(36, 48, -10, 10, (150, 150, 160))
        namlu = 50
    elif tur == "siringa":
        kutu(0, 40, -7, 7, (235, 230, 220))
        cv2.line(img, P(40, 0), P(58, 0), (200, 200, 200), max(2, int(3 * s)), LA)
    elif tur == "asa":
        cv2.line(img, P(-30, 20), P(40, -10), (20, 20, 20), max(5, int(12 * s)), LA)
        cv2.line(img, P(-30, 20), P(40, -10), (50, 90, 140), max(3, int(8 * s)), LA)
        cv2.circle(img, P(44, -12), max(4, int(11 * s)), renk, -1, LA)
        cv2.circle(img, P(41, -15), max(2, int(4 * s)), (255, 255, 255), -1, LA)
    elif tur == "lazer":   # avuçtan ışın (zırhlı eldiven)
        cv2.circle(img, P(8, 0), max(5, int(16 * s)), (40, 40, 190), -1, LA)
        cv2.circle(img, P(8, 0), max(5, int(16 * s)), (20, 20, 20), max(2, int(3 * s)), LA)
        cv2.circle(img, P(14, 0), max(3, int(8 * s)), (255, 250, 220), -1, LA)
    elif tur == "bilek":   # bilekten ağ
        cv2.circle(img, P(6, 0), max(5, int(14 * s)), (40, 40, 200), -1, LA)
        cv2.circle(img, P(6, 0), max(5, int(14 * s)), (20, 20, 20), max(2, int(3 * s)), LA)
    if namlu and tepme > 0.4:   # namlu alevi
        a = P(namlu, -3)
        pts = np.array([a, P(namlu + 30, -16), P(namlu + 22, -3), P(namlu + 38, 6), a], np.int32)
        cv2.fillPoly(img, [pts], (80, 220, 255), LA)


# ================================================================ sahne
TEMA = "parlak"       # "parlak": örnek videolardaki gibi parlak mavi zemin + kalın siyah çerçeve; "klasik": taş/ahşap
GOSTER_KAT = 10       # ekranda canlar ve hasarlar 10 katı gösterilir (1000 HP gibi büyük, heyecanlı sayılar)
MAVI = (208, 143, 30)


def _yuvarlak_maske(h: int, w: int, x0: int, y0: int, x1: int, y1: int, yc: int) -> np.ndarray:
    """Yumuşak kenarlı yuvarlak köşeli dikdörtgen maskesi (0..1, float)."""
    import cv2
    k = 3
    m = np.zeros((h * k, w * k), np.uint8)
    X0, Y0, X1, Y1, R = x0 * k, y0 * k, x1 * k, y1 * k, yc * k
    cv2.rectangle(m, (X0 + R, Y0), (X1 - R, Y1), 255, -1)
    cv2.rectangle(m, (X0, Y0 + R), (X1, Y1 - R), 255, -1)
    for cx, cy in ((X0 + R, Y0 + R), (X1 - R, Y0 + R), (X0 + R, Y1 - R), (X1 - R, Y1 - R)):
        cv2.circle(m, (cx, cy), R, 255, -1)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


# Her videoda farklı bir arena teması (tohuma göre): dış arka plan, zemin, kenar rengi ve süsler.
# Renkler BGR. Zemin karakterlerden ayrışsın diye orta tonlarda; kenar rengi duvar kırılınca da kullanılır.
ARENA_TEMALARI = {
    "okyanus": dict(ust=(92, 52, 22), alt=(150, 92, 34), orta=(226, 160, 46), dis=(196, 128, 28),
                    kenar=(245, 238, 230), desen="nokta", sus="kabarcik"),
    "gunbatimi": dict(ust=(110, 40, 70), alt=(70, 120, 235), orta=(170, 128, 200), dis=(140, 98, 170),
                      kenar=(190, 225, 255), desen="cizgi", sus="gunes"),
    "orman": dict(ust=(40, 70, 30), alt=(60, 110, 55), orta=(70, 170, 95), dis=(52, 138, 72),
                  kenar=(170, 215, 235), desen="cim", sus="yaprak"),
    "uzay": dict(ust=(40, 14, 16), alt=(70, 26, 42), orta=(92, 40, 64), dis=(66, 26, 44),
                 kenar=(255, 230, 120), desen="izgara", sus="yildiz"),
    "lav": dict(ust=(18, 16, 28), alt=(20, 30, 90), orta=(66, 62, 70), dis=(44, 42, 50),
                kenar=(60, 150, 255), desen="tas", sus="kor"),
    "buz": dict(ust=(200, 150, 110), alt=(240, 215, 185), orta=(250, 236, 215), dis=(232, 210, 180),
                kenar=(255, 255, 255), desen="buz", sus="kar"),
    "ring": dict(ust=(24, 20, 22), alt=(50, 40, 42), orta=(180, 205, 222), dis=(150, 176, 196),
                 kenar=(50, 50, 220), desen="kanvas", sus="isik"),
}
ARKA = "ring"         # şu anki videonun mekanı (arena_mekan: video başında tohuma göre seçilir)


def tema_sec(tohum: int) -> str:
    from . import arena_mekan
    return arena_mekan.sec(tohum)


def _sus_ciz(img: np.ndarray, sus: str, rnd) -> np.ndarray:
    """Arena dışındaki süsler (sade ama boş değil): kabarcık, yıldız, kor, kar, yaprak, güneş, spot ışığı."""
    import cv2
    LA = cv2.LINE_AA
    kat = np.zeros_like(img)
    if sus == "yildiz":
        for _ in range(260):
            x, y = int(rnd.uniform(0, W)), int(rnd.uniform(0, H))
            r = rnd.choice([1, 1, 1, 2, 2, 3])
            cv2.circle(kat, (x, y), int(r), (255, 255, 255), -1, LA)
        neb = np.zeros_like(img)
        for _ in range(5):       # bulutsu (çok yumuşak renk lekeleri)
            x, y = int(rnd.uniform(0, W)), int(rnd.uniform(0, H))
            c = [(200, 80, 160), (220, 120, 60), (160, 60, 200)][int(rnd.integers(0, 3))]
            cv2.circle(neb, (x, y), int(rnd.uniform(160, 300)), c, -1, LA)
        bul = cv2.GaussianBlur(kat, (0, 0), 0.8)
        neb = cv2.GaussianBlur(neb, (0, 0), 130)
        return np.clip(img.astype(np.float32) + bul * 0.8 + neb * 0.45, 0, 255)
    if sus in ("kabarcik", "kar", "kor"):
        n = {"kabarcik": 40, "kar": 140, "kor": 90}[sus]
        for _ in range(n):
            x, y = int(rnd.uniform(0, W)), int(rnd.uniform(0, H))
            if sus == "kabarcik":
                r = int(rnd.uniform(8, 46))
                cv2.circle(kat, (x, y), r, (255, 230, 200), 2, LA)
                cv2.circle(kat, (x - r // 3, y - r // 3), max(2, r // 5), (255, 255, 255), -1, LA)
            elif sus == "kar":
                cv2.circle(kat, (x, y), int(rnd.uniform(2, 7)), (255, 255, 255), -1, LA)
            else:
                y = int(H - abs(rnd.normal(0, H * 0.35)))
                cv2.circle(kat, (x, y), int(rnd.uniform(2, 6)), (40, 140, 255), -1, LA)
        kat = cv2.GaussianBlur(kat, (0, 0), 1.2 if sus != "kor" else 2.5)
        guc = {"kabarcik": 0.35, "kar": 0.75, "kor": 1.4}[sus]
        out = img.astype(np.float32) + kat * guc
        if sus == "kor":     # alttan turuncu sıcaklık
            yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None] ** 3
            out = out + yy * np.array([0, 40, 120], np.float32)
        return np.clip(out, 0, 255)
    if sus == "yaprak":
        for _ in range(26):
            x, y = int(rnd.uniform(0, W)), int(rnd.uniform(0, H))
            if AX0 - 40 < x < AX0 + AS + 40 and AY0 - 40 < y < AY0 + AS + 40:
                continue
            c = [(60, 160, 90), (40, 130, 200), (50, 190, 230)][int(rnd.integers(0, 3))]
            cv2.ellipse(kat, (x, y), (int(rnd.uniform(14, 26)), int(rnd.uniform(6, 10))), float(rnd.uniform(0, 180)),
                        0, 360, c, -1, LA)
        return np.clip(img.astype(np.float32) * (1 - (kat.max(axis=2, keepdims=True) > 0) * 0.5) + kat * 0.5, 0, 255)
    if sus == "gunes":
        cv2.circle(kat, (W // 2, int(AY0 * 0.62)), 210, (120, 200, 255), -1, LA)
        kat = cv2.GaussianBlur(kat, (0, 0), 50)
        return np.clip(img.astype(np.float32) + kat * 0.55, 0, 255)
    if sus == "isik":     # ring: yukarıdan iki spot ışığı
        for x in (W * 0.22, W * 0.78):
            pts = np.array([(int(x) - 30, 0), (int(x) + 30, 0), (int(W / 2 + (x - W / 2) * 0.2) + 330, AY0 + AS),
                            (int(W / 2 + (x - W / 2) * 0.2) - 330, AY0 + AS)], np.int32)
            cv2.fillPoly(kat, [pts], (200, 230, 255), LA)
        kat = cv2.GaussianBlur(kat, (0, 0), 40)
        return np.clip(img.astype(np.float32) + kat * 0.22, 0, 255)
    return img.astype(np.float32)


def _desen(zem: np.ndarray, desen: str, xv, yv, x0, y0, rnd) -> np.ndarray:
    """Arena zemini deseni (hafif; göz yormasın)."""
    import cv2
    lx, ly = xv - x0, yv - y0
    if desen == "nokta":
        m = ((lx % 60 < 4) & (ly % 60 < 4)).astype(np.float32)
        return zem + m[..., None] * 14
    if desen == "cizgi":        # yumuşak çapraz şeritler
        m = (np.sin((lx + ly) / 38.0) > 0.6).astype(np.float32)
        return zem + m[..., None] * 9
    if desen == "cim":          # biçilmiş çim: açık/koyu şeritler + ince doku
        m = ((ly // 90) % 2).astype(np.float32)
        doku = cv2.GaussianBlur(rnd.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 1.0)
        return zem + m[..., None] * 16 + doku[..., None] * 5
    if desen == "izgara":       # neon ızgara
        m = ((lx % 90 < 2) | (ly % 90 < 2)).astype(np.float32)
        m = cv2.GaussianBlur(m, (0, 0), 1.5)
        return zem + m[..., None] * np.array([140, 70, 120], np.float32) * 0.6
    if desen == "tas":          # koyu taş plakalar + parlayan lav çatlakları
        t = 150
        m = ((lx % t < 4) | (ly % t < 4)).astype(np.float32)
        parla = cv2.GaussianBlur(m, (0, 0), 5)
        return zem * (1 - m[..., None] * 0.6) + parla[..., None] * np.array([20, 90, 255], np.float32) * 0.55
    if desen == "buz":          # ince buz çatlakları
        kat = np.zeros((H, W), np.uint8)
        for _ in range(14):
            p = np.array([rnd.uniform(x0, x0 + AS), rnd.uniform(y0, y0 + AS)])
            for _ in range(4):
                q = p + rnd.uniform(-120, 120, 2)
                cv2.line(kat, tuple(p.astype(int)), tuple(q.astype(int)), 255, 2, cv2.LINE_AA)
                p = q
        return zem - kat[..., None].astype(np.float32) / 255 * 22
    if desen == "kanvas":       # ring kanvası: ortada büyük daire logo izi
        m = np.abs(np.hypot(lx - AS / 2, ly - AS / 2) - AS * 0.22) < 5
        return zem - m[..., None].astype(np.float32) * 26
    return zem


@lru_cache(maxsize=8)
def _parlak_zemin(tema: str = "okyanus") -> np.ndarray:
    """Temaya göre: yumuşak renk geçişli arka plan + süsler, ortada yuvarlak köşeli desenli arena, renkli kenar,
    altında yumuşak gölge."""
    import cv2
    T = ARENA_TEMALARI.get(tema) or ARENA_TEMALARI["okyanus"]
    rnd = np.random.default_rng(abs(hash(tema)) % 1000)
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    ust, alt = np.array(T["ust"], np.float32), np.array(T["alt"], np.float32)
    img = (ust + (alt - ust) * yy) * np.ones((1, W, 1), np.float32)
    img = _sus_ciz(np.clip(img, 0, 255).astype(np.uint8), T["sus"], rnd)
    x0, y0, x1, y1, rc = AX0, AY0, AX0 + AS, AY0 + AS, 34
    gol = _yuvarlak_maske(H, W, x0 - 6, y0 + 12, x1 + 6, y1 + 26, rc)
    gol = cv2.GaussianBlur(gol, (0, 0), 20)[..., None]
    img = img * (1 - 0.5 * gol)
    kenar_c = np.array(T["kenar"], np.float32)
    kenar = _yuvarlak_maske(H, W, x0 - 10, y0 - 10, x1 + 10, y1 + 10, rc + 10)[..., None]
    img = img * (1 - kenar) + kenar_c * kenar
    ic = _yuvarlak_maske(H, W, x0, y0, x1, y1, rc)[..., None]
    yv, xv = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.hypot((xv - (x0 + x1) / 2) / AS, (yv - (y0 + y1) / 2) / AS)
    orta, dis = np.array(T["orta"], np.float32), np.array(T["dis"], np.float32)
    zem = orta + (dis - orta) * np.clip(d / 0.7, 0, 1)[..., None]
    zem = _desen(zem, T["desen"], xv, yv, x0, y0, rnd)
    # kenara yakın iç gölge (derinlik)
    ic_gol = cv2.GaussianBlur(1 - _yuvarlak_maske(H, W, x0 + 6, y0 + 6, x1 - 6, y1 - 6, rc), (0, 0), 10)[..., None]
    zem = zem * (1 - 0.22 * ic_gol)
    img = img * (1 - ic) + zem * ic
    return np.clip(img, 0, 255).astype(np.uint8)


@lru_cache(maxsize=4)
def zemin(tema: str = "lacivert") -> np.ndarray:
    """Arena zemini (seriye göre): ozel = taş döşeme, gunluk = ahşap parke, top = pürüzsüz zemin. Metal çerçeve."""
    import cv2
    yy = np.linspace(0, 1, H)[:, None, None]
    ust, alt = np.array([46, 28, 20], np.float32), np.array([70, 36, 28], np.float32)
    img = np.broadcast_to(ust + (alt - ust) * yy, (H, W, 3)).astype(np.uint8).copy()
    rnd = np.random.default_rng(7)
    y, x = np.mgrid[0:AS, 0:AS].astype(np.float32)
    m = np.clip(np.hypot(x - AS / 2, y - AS / 2) / (AS * 0.72), 0, 1)[..., None]
    gurultu = cv2.GaussianBlur(rnd.normal(0, 1, (AS, AS)).astype(np.float32), (0, 0), 6)[..., None]
    ince = cv2.GaussianBlur(rnd.normal(0, 1, (AS, AS)).astype(np.float32), (0, 0), 1.2)[..., None]
    if tema == "ozel":      # taş döşeme
        orta, kenar = np.array([70, 66, 64], np.float32), np.array([40, 37, 36], np.float32)
        ic = orta + (kenar - orta) * m ** 1.4 + gurultu * 18 + ince * 4
        t = 112
        for ty in range(0, AS, t):
            kay = (t // 2) if (ty // t) % 2 else 0
            for tx in range(-kay, AS, t):
                ic[ty:ty + t, max(0, tx):max(0, tx + t)] += rnd.uniform(-7, 7)
        ic = np.clip(ic, 0, 255).astype(np.uint8)
        for ty in range(0, AS, t):
            cv2.line(ic, (0, ty), (AS, ty), (24, 22, 22), 3)
            kay = (t // 2) if (ty // t) % 2 else 0
            for tx in range(-kay, AS, t):
                cv2.line(ic, (tx, ty), (tx, ty + t), (24, 22, 22), 3)
    elif tema == "gunluk":  # ahşap parke
        orta, kenar = np.array([60, 88, 120], np.float32), np.array([34, 50, 70], np.float32)
        damar = np.sin((y / 7.0) + gurultu[..., 0] * 3.0)[..., None]
        ic = orta + (kenar - orta) * m ** 1.4 + damar * 7 + ince * 3
        t = 75
        for ty in range(0, AS, t):
            ic[ty:ty + t] += rnd.uniform(-10, 10)
        ic = np.clip(ic, 0, 255).astype(np.uint8)
        for j, ty in enumerate(range(0, AS, t)):
            cv2.line(ic, (0, ty), (AS, ty), (22, 32, 44), 2)
            for tx in range(int(rnd.uniform(0, 300)), AS, 300):
                cv2.line(ic, (tx, ty), (tx, ty + t), (22, 32, 44), 2)
    else:                   # pürüzsüz zemin + çok hafif ızgara
        orta, kenar = np.array([64, 52, 46], np.float32), np.array([38, 30, 27], np.float32)
        ic = np.clip(orta + (kenar - orta) * m ** 1.6 + gurultu * 6, 0, 255).astype(np.uint8)
        izg = ic.copy()
        for j in range(0, AS, 90):
            cv2.line(izg, (j, 0), (j, AS), (255, 255, 255), 2)
            cv2.line(izg, (0, j), (AS, j), (255, 255, 255), 2)
        ic = cv2.addWeighted(izg, 0.035, ic, 0.965, 0)
    img[AY0:AY0 + AS, AX0:AX0 + AS] = ic
    # iç kenar gölgesi (derinlik)
    kat = img.copy()
    cv2.rectangle(kat, (AX0, AY0), (AX0 + AS, AY0 + AS), (0, 0, 0), 26)
    img = cv2.addWeighted(kat, 0.35, img, 0.65, 0)
    # metal çerçeve + köşe perçinleri
    cv2.rectangle(img, (AX0 - 16, AY0 - 16), (AX0 + AS + 16, AY0 + AS + 16), (70, 66, 64), 20, cv2.LINE_AA)
    cv2.rectangle(img, (AX0 - 7, AY0 - 7), (AX0 + AS + 7, AY0 + AS + 7), (225, 225, 230), 4, cv2.LINE_AA)
    cv2.rectangle(img, (AX0 - 25, AY0 - 25), (AX0 + AS + 25, AY0 + AS + 25), (30, 28, 28), 3, cv2.LINE_AA)
    for cx in (AX0 - 16, AX0 + AS + 16):
        for cy in (AY0 - 16, AY0 + AS + 16):
            cv2.circle(img, (cx, cy), 13, (120, 118, 120), -1, cv2.LINE_AA)
            cv2.circle(img, (cx - 3, cy - 3), 4, (220, 220, 225), -1, cv2.LINE_AA)
    return img


@lru_cache(maxsize=256)
def _top_sprite(renk: tuple, r: int) -> np.ndarray:
    """Parlak 3B top (BGRA): canlı renk, sol üstten ışık, alt sağda yansıma, kalın koyu çizgi, renkli dış parıltı."""
    n = 2 * r + 20
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) - (r + 10)
    d = np.hypot(x, y) / r
    c = np.array(renk, np.float32)
    lum = 0.114 * c[0] + 0.587 * c[1] + 0.299 * c[2]
    if lum < 95:   # koyu renkler çamurlu görünmesin: canlandır
        c = c + (255 - c) * (95 - lum) / 255 * 1.4
    lx, ly = (x + r * 0.38) / r, (y + r * 0.42) / r
    isik = np.clip(1.2 - 0.7 * np.hypot(lx, ly), 0.45, 1.2)[..., None]
    renkli = np.clip(c * isik + np.clip(isik - 1.0, 0, None) * 255 * 1.4, 0, 255)
    kenar_koyu = np.clip((d - 0.8) / 0.2, 0, 1)[..., None] * 0.3
    renkli = renkli * (1 - kenar_koyu)
    # alt sağdaki yansıma şeridi
    yans = (np.clip(1 - np.abs(d - 0.84) / 0.07, 0, 1) * np.clip((x + y) / (r * 1.1), 0, 1))[..., None]
    renkli = renkli * (1 - yans * 0.5) + np.clip(c + 120, 0, 255) * yans * 0.5
    spec = np.exp(-(((x + r * 0.36) / (r * 0.24)) ** 2 + ((y + r * 0.44) / (r * 0.14)) ** 2))[..., None]
    renkli = renkli * (1 - spec * 0.9) + 255 * spec * 0.9
    cizgi = max(3, r // 12)
    out = np.zeros((n, n, 4), np.float32)
    ic = d * r <= r
    out[..., :3] = np.where((d * r > r - cizgi)[..., None], 20, renkli)
    # dış parıltı (topun kendi renginde, zeminden ayrılsın)
    dis = np.clip(1 - (d * r - r) / 9, 0, 1) * (d * r > r)
    out[..., :3] = np.where(ic[..., None], out[..., :3], np.clip(c * 1.1 + 40, 0, 255))
    out[..., 3] = np.where(ic, np.clip((r + 0.5 - d * r), 0, 1) * 255, dis * 120)
    return out.astype(np.uint8)


def _bolge(pts, pay):
    """Noktaları kapsayan kırpılmış bölge (x0, y0, x1, y1) ya da None."""
    xs = [float(q[0]) for q in pts]
    ys = [float(q[1]) for q in pts]
    x0, y0 = max(0, int(min(xs) - pay)), max(0, int(min(ys) - pay))
    x1, y1 = min(W, int(max(xs) + pay)), min(H, int(max(ys) + pay))
    return (x0, y0, x1, y1) if x0 < x1 and y0 < y1 else None


def _kuyruk_ciz(img, iz, r, renk):
    """Hızlı giden topun arkasında yumuşak, incelen, parlayan kuyruk (kuyruklu yıldız gibi)."""
    import cv2
    if len(iz) < 3:
        return img
    yol = [np.array(q, float) for q in iz]
    if float(np.linalg.norm(yol[-1] - yol[0])) < r * 0.9:     # yavaşken iz yok (sade)
        return img
    b = _bolge(yol, r + 30)
    if b is None:
        return img
    x0, y0, x1, y1 = b
    kat = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
    maske = np.zeros((y1 - y0, x1 - x0), np.uint8)
    n = len(yol)
    acik = _acik(renk, 0.2)
    for j in range(n - 1):
        for k_ in range(4):          # noktalar arasını doldur: kesiksiz şerit
            u = (j + k_ / 4) / (n - 1)
            q = yol[j] + (yol[j + 1] - yol[j]) * (k_ / 4)
            rr = max(2, int(r * (0.25 + 0.7 * u)))
            o = (int(q[0]) - x0, int(q[1]) - y0)
            cv2.circle(kat, o, rr, acik, -1, cv2.LINE_AA)
            cv2.circle(maske, o, rr, int(255 * (0.15 + 0.6 * u)), -1, cv2.LINE_AA)
    kat = cv2.GaussianBlur(kat, (0, 0), 4)
    a = cv2.GaussianBlur(maske, (0, 0), 5).astype(np.float32) * np.float32(0.9 / 255)
    img[y0:y1, x0:x1] = cv2.blendLinear(np.ascontiguousarray(img[y0:y1, x0:x1]), kat, 1 - a, a)
    return img


def _parilti(img, a, b, renk, kalin, guc=0.6):
    """Silahın arkasında topun renginde yumuşak parıltı."""
    import cv2
    bl = _bolge([a, b], kalin * 2 + 20)
    if bl is None:
        return
    x0, y0, x1, y1 = bl
    m = np.zeros((y1 - y0, x1 - x0), np.uint8)
    cv2.line(m, (int(a[0]) - x0, int(a[1]) - y0), (int(b[0]) - x0, int(b[1]) - y0), 255, int(kalin), cv2.LINE_AA)
    sig = kalin * 0.45
    h_, w_ = m.shape
    f = 4 if sig > 6 and min(h_, w_) >= 32 else 1          # geniş yumuşak parıltı: küçükte bulanıklaştır (çok hızlı)
    if f > 1:
        k_ = cv2.resize(m, (max(1, w_ // f), max(1, h_ // f)), interpolation=cv2.INTER_AREA)
        k_ = cv2.GaussianBlur(k_, (0, 0), sig / f)
        m = cv2.resize(k_, (w_, h_), interpolation=cv2.INTER_LINEAR)
    else:
        m = cv2.GaussianBlur(m, (0, 0), sig)
    a = m.astype(np.float32) * np.float32(guc / 255)
    renk_k = np.empty((h_, w_, 3), np.uint8)
    renk_k[:] = _acik(renk, 0.4)
    img[y0:y1, x0:x1] = cv2.blendLinear(np.ascontiguousarray(img[y0:y1, x0:x1]), renk_k, 1 - a, a)


def _halka(img, p, r, renk, kalin, alfa):
    import cv2
    if alfa <= 0.02 or r <= 1:
        return img
    pay = abs(kalin) + 2
    x0, y0 = int(p[0] - r - pay), int(p[1] - r - pay)
    x1, y1 = int(p[0] + r + pay), int(p[1] + r + pay)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x0 >= x1 or y0 >= y1:
        return img
    bol = img[y0:y1, x0:x1]
    kat = bol.copy()
    cv2.circle(kat, (int(p[0]) - x0, int(p[1]) - y0), int(r), renk, -1 if kalin < 0 else max(1, int(kalin)), cv2.LINE_AA)
    img[y0:y1, x0:x1] = cv2.addWeighted(kat, alfa, bol, 1 - alfa, 0)
    return img


def _kivilcim(img, p, yas, tohum, renk=(120, 240, 255), adet=10, hiz=520):
    """Vuruş kıvılcımları: merkezden dağılan kısa parlak çizgiler."""
    import cv2
    rnd = np.random.default_rng(tohum)
    for _ in range(adet):
        a = rnd.uniform(0, 2 * math.pi)
        v = hiz * rnd.uniform(0.5, 1.1)
        d0, d1 = v * yas, v * yas + 26 * (1 - yas / 0.35)
        u = np.array([math.cos(a), math.sin(a)])
        q0, q1 = (np.array(p) + u * d0).astype(int), (np.array(p) + u * d1).astype(int)
        cv2.line(img, tuple(q0), tuple(q1), renk, max(2, int(6 * (1 - yas / 0.35))), cv2.LINE_AA)


def _yumusat(yol, n=3):
    """Ray yolunu yumuşat (köşeli olmasın): birkaç tur Chaikin."""
    pts = [np.array(q, float) for q in yol]
    for _ in range(n):
        if len(pts) < 3:
            break
        yeni = [pts[0]]
        for a_, b_ in zip(pts, pts[1:]):
            yeni += [a_ * 0.75 + b_ * 0.25, a_ * 0.25 + b_ * 0.75]
        yeni.append(pts[-1])
        pts = yeni
    return pts


def _ray_ciz(img, yol, yas=9.0, renk=(200, 200, 200)):
    """Gerçek demiryolu: ahşap traversler + iki çelik ray, yolu takip eder. Yeni döşenen ray parlar."""
    import cv2
    LA = cv2.LINE_AA
    pts = _yumusat(yol)
    if len(pts) < 2:
        return
    biriken = 0.0
    sol, sag = [], []
    for j in range(len(pts)):
        a_ = pts[max(0, j - 1)]
        b_ = pts[min(len(pts) - 1, j + 1)]
        t_ = b_ - a_
        n = t_ / max(1e-6, float(np.linalg.norm(t_)))
        d = np.array([-n[1], n[0]])
        sol.append(pts[j] + d * 13)
        sag.append(pts[j] - d * 13)
        if j > 0:
            biriken += float(np.linalg.norm(pts[j] - pts[j - 1]))
        if j == 0 or biriken >= 24:
            biriken = 0.0
            cv2.line(img, tuple((pts[j] - d * 22).astype(int)), tuple((pts[j] + d * 22).astype(int)), (25, 45, 70), 10, LA)
            cv2.line(img, tuple((pts[j] - d * 21).astype(int)), tuple((pts[j] + d * 21).astype(int)), (45, 80, 115), 6, LA)
    for kenar in (sol, sag):
        arr = np.array(kenar, np.int32)
        cv2.polylines(img, [arr], False, (60, 60, 70), 7, LA)
        cv2.polylines(img, [arr], False, (200, 200, 210), 3, LA)
    if yas < 0.5:   # yeni döşendi: parıltı
        a = 1 - yas / 0.5
        for kenar in (sol, sag):
            cv2.polylines(img, [np.array(kenar, np.int32)], False, (int(120 + 135 * (1 - a)), 240, 255), max(1, int(7 * a)), LA)


def _ag_ciz(img, a, b, kaynak, yas, kalan, renk):
    """Örümcek ağı şeridi: duvardan duvara ip; uçlarda ağ yelpazesi; atılırken kaynaktan uzar."""
    import cv2
    LA = cv2.LINE_AA
    a, b, kaynak = np.array(a, float), np.array(b, float), np.array(kaynak, float)
    renk = tuple(int(v) for v in renk)
    if yas < 0.2:
        u = yas / 0.2
        for q in (kaynak + (a - kaynak) * u, kaynak + (b - kaynak) * u):
            cv2.line(img, tuple(kaynak.astype(int)), tuple(q.astype(int)), renk, 3, LA)
        return
    alfa = max(0.0, min(1.0, kalan / 0.8))
    c = tuple(int(v * alfa + 50 * (1 - alfa)) for v in renk)
    cv2.line(img, tuple(a.astype(int)), tuple(b.astype(int)), (30, 30, 30), 7, LA)
    cv2.line(img, tuple(a.astype(int)), tuple(b.astype(int)), c, 3, LA)
    L = float(np.linalg.norm(b - a))
    n = (b - a) / max(1e-6, L)
    d = np.array([-n[1], n[0]])
    for q in np.arange(50, L - 50, 75):
        m = a + n * q
        cv2.line(img, tuple((m - d * 6 - n * 5).astype(int)), tuple((m + d * 6 + n * 5).astype(int)), c, 1, LA)
    for uc in (a, b):     # duvara yapışmış ağ lekesi (yuvarlak ağ topağı)
        rnd = np.random.default_rng(int(uc[0] * 3 + uc[1]))
        for j in range(8):
            aci = j * math.pi / 4 + rnd.uniform(-0.2, 0.2)
            q = uc + np.array([math.cos(aci), math.sin(aci)]) * rnd.uniform(14, 24)
            cv2.line(img, tuple(uc.astype(int)), tuple(q.astype(int)), c, 2, LA)
        for rr in (8, 15):
            cv2.circle(img, tuple(uc.astype(int)), rr, c, 1, LA)
        cv2.circle(img, tuple(uc.astype(int)), 4, c, -1, LA)


def _dalga_ciz(img, x_, t):
    import cv2
    LA = cv2.LINE_AA
    u = x_["yas"] / max(0.05, x_.get("omur", 0.9))
    if u >= 1:
        return img
    gor = min(1.0, x_["yas"] / 0.06) * (1 - max(0.0, (u - 0.6) / 0.4))      # hızlı açılır, sonda söner
    pa, pb = np.array(x_["a"], float), np.array(x_["b"], float)
    k = x_["kalin"] * (0.85 + 0.15 * math.sin(t * 40))                           # titreşen kalınlık
    renk = tuple(int(c) for c in x_["renk"])
    hale = np.zeros_like(img)
    cv2.line(hale, tuple(pa.astype(int)), tuple(pb.astype(int)), renk, int(k * 1.6), LA)
    cv2.circle(hale, tuple(pb.astype(int)), int(k * 1.1), renk, -1, LA)
    hale = cv2.GaussianBlur(hale, (0, 0), 26)
    img = cv2.add(img, (hale.astype(np.float32) * 0.9 * gor).astype(np.uint8))
    kat = img.copy()
    cv2.line(kat, tuple(pa.astype(int)), tuple(pb.astype(int)), _acik(renk, 0.35), int(k), LA)
    cv2.line(kat, tuple(pa.astype(int)), tuple(pb.astype(int)), (255, 255, 255), max(4, int(k * 0.45)), LA)
    cv2.circle(kat, tuple(pa.astype(int)), int(k * 0.75), (255, 255, 255), -1, LA)          # çıkış küresi
    cv2.circle(kat, tuple(pb.astype(int)), int(k * (0.7 + 0.3 * math.sin(t * 25))), (255, 255, 255), -1, LA)
    rnd = np.random.default_rng(int(t * 60))
    yon = (pb - pa) / max(1e-6, float(np.linalg.norm(pb - pa)))
    dik = np.array([-yon[1], yon[0]])
    for _ in range(14):                          # kenarlardan saçılan kıvılcımlar
        q = pa + (pb - pa) * rnd.uniform(0, 1) + dik * rnd.choice([-1, 1]) * k * rnd.uniform(0.5, 0.9)
        cv2.line(kat, tuple(q.astype(int)), tuple((q + yon * rnd.uniform(30, 90)).astype(int)), (255, 255, 255), 3, LA)
    return cv2.addWeighted(kat, gor, img, 1 - gor, 0)


def _leke_ciz(img, lk, t):
    """Zemindeki kalıcı izler: çatlak (iniş), yanık (patlama/yıldırım). Yavaşça solar."""
    import cv2
    yas = t - lk["t"]
    if yas < 0 or yas > 9:
        return img
    a = 0.6 * min(1.0, (9 - yas) / 3)
    x, y, r = int(lk["p"][0]), int(lk["p"][1]), int(lk["r"])
    x0, y0, x1, y1 = max(AX0, x - r - 10), max(AY0, y - r - 10), min(AX0 + AS, x + r + 10), min(AY0 + AS, y + r + 10)
    if x0 >= x1 or y0 >= y1:
        return img
    c0 = (x - x0, y - y0)
    if lk["tur"] == "catlak":
        a *= 0.8
    M, renk_k = _leke_katman(lk["tur"] == "catlak", int(lk["tohum"]), r, x1 - x0, y1 - y0, c0[0], c0[1])
    aM = M * np.float32(a)                                  # iz katmanı önbellekten: her karede yeniden çizilmez
    img[y0:y1, x0:x1] = cv2.blendLinear(np.ascontiguousarray(img[y0:y1, x0:x1]), renk_k, 1 - aM, aM)
    return img


@lru_cache(maxsize=256)
def _leke_katman(catlak: bool, tohum: int, r: int, w: int, h: int, cx: int, cy: int):
    """İzin örtü maskesi ve rengi: çatlak = ince, zemine yakın renkte örümcek çizgiler; yanık = yumuşak koyu iz."""
    import cv2
    LA = cv2.LINE_AA
    m = np.zeros((h, w), np.uint8)
    rnd = np.random.default_rng(tohum)
    if catlak:          # ince, zemine yakın renkte çatlaklar (örümcek gibi kara leke değil)
        for _ in range(7):
            aci = rnd.uniform(0, 2 * math.pi)
            q = np.array((cx, cy), float) + np.array([math.cos(aci), math.sin(aci)]) * r * 0.12
            for j in range(3):
                aci += rnd.uniform(-0.45, 0.45)
                nq = q + np.array([math.cos(aci), math.sin(aci)]) * r * rnd.uniform(0.15, 0.24)
                cv2.line(m, tuple(q.astype(int)), tuple(nq.astype(int)), 255, max(1, 3 - j), LA)
                q = nq
        cv2.ellipse(m, (cx, cy), (int(r * 0.22), int(r * 0.16)), 0, 0, 360, 255, -1, LA)
        renk = np.empty((h, w, 3), np.uint8)
        renk[:] = (27, 24, 22)
        return m.astype(np.float32) / 255, renk
    yy_, xx_ = np.mgrid[0:h, 0:w].astype(np.float32)          # yanık: zemini koyulaştırır
    k = np.clip(1 - np.hypot(xx_ - cx, yy_ - cy) / max(1, r * 0.75), 0, 1) ** 1.5
    return (0.6 * k).astype(np.float32), np.zeros((h, w, 3), np.uint8)


def _simsek_ciz(img, x, y, yas, tohum, kalin=1.0):
    """Gökten inen yıldırım: zikzak ana kol + dallar, beyaz çekirdek + mavi hale, yere vuruş parlaması."""
    import cv2
    LA = cv2.LINE_AA
    if yas > 0.34:
        return img
    rnd = np.random.default_rng(tohum + int(yas * 30))
    ust = np.array([x + rnd.uniform(-150, 150), AY0 - 320], float)
    hedef = np.array([x, y], float)
    n = 12
    pts = [ust]
    for j in range(1, n):
        u = j / n
        q = ust + (hedef - ust) * u
        q[0] += rnd.uniform(-44, 44) * (1 - u * 0.6)
        pts.append(q)
    pts.append(hedef)
    kollar = [pts]
    for _ in range(3):
        k0 = int(rnd.integers(2, n - 2))
        q = pts[k0].copy()
        dal = [q]
        for j in range(4):
            q = q + np.array([rnd.uniform(-70, 70), rnd.uniform(25, 70)])
            dal.append(q)
        kollar.append(dal)
    a = 1.0 if yas < 0.12 else max(0.0, 1 - (yas - 0.12) / 0.22)
    kat = img.copy()
    for j, kol in enumerate(kollar):
        arr = np.array(kol, np.int32)
        w = kalin * (1.0 if j == 0 else 0.45)
        cv2.polylines(kat, [arr], False, (255, 160, 80), max(2, int(28 * w)), LA)
        cv2.polylines(kat, [arr], False, (255, 225, 170), max(2, int(12 * w)), LA)
        cv2.polylines(kat, [arr], False, (255, 255, 255), max(1, int(5 * w)), LA)
    for j, rr in enumerate((60, 38, 18)):
        cv2.circle(kat, (x, y), int(rr * kalin), ((255, 170, 90), (255, 225, 170), (255, 255, 255))[j], -1, LA)
    img = cv2.addWeighted(kat, 0.8 * a, img, 1 - 0.8 * a, 0)
    if yas < 0.2:
        _kivilcim(img, (x, y), yas, x + y, (255, 230, 170), 12, 700)
    return img


def _pow_ciz(img, p, yas, yazi_, tohum):
    """Çizgi roman vuruş patlaması: sarı yıldız, kırmızı kenar, POW yazısı."""
    import cv2
    LA = cv2.LINE_AA
    if yas > 0.45:
        return
    rnd = np.random.default_rng(tohum)
    olcek = min(1.0, 0.3 + yas * 8) * (1 if yas < 0.3 else max(0.05, 1 - (yas - 0.3) / 0.15))
    R = 74 * olcek
    pts = []
    for j in range(14):
        aci = j * 2 * math.pi / 14 + rnd.uniform(-0.1, 0.1)
        rr = R * (1.0 if j % 2 == 0 else 0.55) * rnd.uniform(0.85, 1.15)
        pts.append((int(p[0] + math.cos(aci) * rr), int(p[1] - 50 + math.sin(aci) * rr * 0.8)))
    arr = np.array(pts, np.int32)
    cv2.fillPoly(img, [arr], (40, 220, 255), LA)
    cv2.polylines(img, [arr], True, (30, 30, 210), 4, LA)
    koy(img, yazi(yazi_, 38, (40, 40, 220), 5, (255, 255, 255)), p[0], p[1] - 50, olcek * 1.05)


def _karga_ciz(img, p, t, dalis):
    import cv2
    LA = cv2.LINE_AA
    x, y = int(p[0]), int(p[1])
    if dalis:   # dalış: arkasında hız çizgileri
        for j in range(3):
            cv2.circle(img, (x - 14 * (j + 1), y), 10 - 3 * j, (60, 50, 60), -1, LA)
    k = math.sin(t * 22 + x * 0.05) * 18
    for sg in (-1, 1):
        pts = np.array([(x, y), (x + sg * 44, y - 14 - int(k)), (x + sg * 58, y + 2 - int(k * 0.5)), (x + sg * 18, y + 10)], np.int32)
        cv2.fillPoly(img, [pts], (28, 22, 28), LA)
        cv2.polylines(img, [pts], True, (70, 60, 75), 1, LA)
    cv2.ellipse(img, (x, y + 2), (20, 12), 0, 0, 360, (38, 30, 36), -1, LA)
    cv2.circle(img, (x + 15, y - 5), 10, (38, 30, 36), -1, LA)
    cv2.fillPoly(img, [np.array([(x + 22, y - 8), (x + 38, y - 4), (x + 22, y - 1)], np.int32)], (40, 180, 230), LA)
    cv2.circle(img, (x + 18, y - 8), 3, (60, 60, 255) if dalis else (60, 220, 255), -1, LA)


def _kor_kilic_ciz(img, x, y, aci, r):
    """Kor hali kılıcı: mavi parlayan geniş ağızlı uzun kılıç, altın kabza."""
    import cv2
    LA = cv2.LINE_AA
    ca, sa = math.cos(aci), math.sin(aci)

    def P(u, w):
        return [int(x + ca * u - sa * w), int(y + sa * u + ca * w)]
    bas = r * 0.9
    uz = r * 3.2
    agiz = np.array([P(bas + 20, -16), P(bas + uz * 0.85, -20), P(bas + uz, 0), P(bas + uz * 0.85, 20), P(bas + 20, 16)], np.int32)
    kat = img.copy()
    cv2.fillPoly(kat, [agiz], (255, 200, 90), LA)
    cv2.polylines(kat, [agiz], True, (255, 160, 40), 26, LA)
    img[:] = cv2.addWeighted(kat, 0.35, img, 0.65, 0)
    cv2.fillPoly(img, [agiz], (255, 225, 150), LA)
    cv2.polylines(img, [agiz], True, (200, 120, 30), 4, LA)
    cv2.line(img, tuple(P(bas + 26, 0)), tuple(P(bas + uz * 0.9, 0)), (255, 250, 230), 4, LA)
    cv2.line(img, tuple(P(bas + 14, -30)), tuple(P(bas + 14, 30)), (40, 170, 220), 10, LA)    # balçak
    cv2.line(img, tuple(P(bas - 18, 0)), tuple(P(bas + 14, 0)), (40, 70, 110), 12, LA)       # kabza
    cv2.circle(img, tuple(P(bas - 22, 0)), 9, (40, 170, 220), -1, LA)


def _capa_ciz(img, x, y, aci):
    """Gemi çapası: halka, gövde, enine çubuk ve iki kıvrık kol."""
    import cv2
    LA = cv2.LINE_AA
    ca, sa = math.cos(aci), math.sin(aci)

    def P(u, w):
        return (int(x + ca * w - sa * u), int(y + sa * w + ca * u))
    gri, koyu = (150, 150, 160), (40, 40, 45)
    for kal_, c_ in ((14, koyu), (8, gri)):
        cv2.line(img, P(-44, 0), P(40, 0), c_, kal_, LA)
        cv2.line(img, P(-26, -24), P(-26, 24), c_, kal_, LA)
        cv2.ellipse(img, P(18, 0), (40, 30), math.degrees(aci), 10, 170, c_, kal_, LA)
    cv2.circle(img, P(-56, 0), 12, koyu, 5, LA)
    for sg in (-1, 1):
        cv2.circle(img, P(26, sg * 40), 7, gri, -1, LA)


def _balta_ciz(img, x, y, aci, b=1.0):
    """Buz mavisi çift ağızlı balta (sap + yarım ay ağız), dönerek çizilir."""
    import cv2
    LA = cv2.LINE_AA
    ca, sa = math.cos(aci), math.sin(aci)

    def P(u, w):
        u, w = u * b, w * b
        return [int(x + ca * u - sa * w), int(y + sa * u + ca * w)]
    cv2.line(img, tuple(P(-40, 0)), tuple(P(40, 0)), (40, 70, 110), 9, LA)
    cv2.line(img, tuple(P(-40, 0)), tuple(P(40, 0)), (70, 120, 170), 4, LA)
    agiz = np.array([P(18, -6), P(10, -34), P(30, -40), P(46, -30), P(40, -6)], np.int32)
    agiz2 = np.array([P(18, 6), P(10, 30), P(28, 36), P(42, 26), P(40, 6)], np.int32)
    for a_ in (agiz, agiz2):
        cv2.fillPoly(img, [a_], (250, 220, 170), LA)
        cv2.polylines(img, [a_], True, (150, 90, 40), 3, LA)
    cv2.circle(img, tuple(P(-40, 0)), 6, (80, 200, 240), -1, LA)


def _taksi_ciz(img, p, v, t, kargo=False):
    """Sarı taksi: yandan görünüş, damda TAXI tabelası, dama şeridi, tekerlekler, korna çizgileri."""
    import cv2
    LA = cv2.LINE_AA
    x, y = int(p[0]), int(p[1])
    yon = 1 if v >= 0 else -1
    for j in range(4):                                           # egzoz dumanı
        img = _halka(img, (x - yon * (100 + j * 24), y + 22), 10 + j * 4, (160, 160, 165), -1, 0.3 - j * 0.06)
    gov = np.array([(x - 95, y + 30), (x - 95, y - 4), (x - 55, y - 10), (x - 30, y - 42), (x + 40, y - 42),
                    (x + 62, y - 10), (x + 95, y - 4), (x + 95, y + 30)], np.int32)
    if yon < 0:
        gov[:, 0] = 2 * x - gov[:, 0]
    cv2.fillPoly(img, [gov], (45, 95, 150) if kargo else (30, 200, 250), LA)
    cv2.polylines(img, [gov], True, (20, 40, 60), 3, LA)
    for k in range(0 if kargo else 10):                           # dama şeridi
        cv2.rectangle(img, (x - 90 + k * 18, y + 6), (x - 81 + k * 18, y + 14), (20, 20, 20) if k % 2 else (245, 245, 245), -1)
    cv2.fillPoly(img, [np.array([(x - 24, y - 36), (x + 34, y - 36), (x + 50, y - 12), (x - 44, y - 12)], np.int32)],
                 (230, 200, 160), LA)                                                    # camlar
    cv2.line(img, (x + 4, y - 36), (x + 4, y - 12), (20, 40, 60), 3, LA)
    if kargo:                                                                            # kargo kutuları
        for j, (bx_, by_) in enumerate(((-80, -30), (-60, -50), (-40, -30))):
            cv2.rectangle(img, (x + bx_ * yon, y + by_), (x + (bx_ + 22) * yon, y + by_ + 20), (80, 150, 210), -1)
            cv2.rectangle(img, (x + bx_ * yon, y + by_), (x + (bx_ + 22) * yon, y + by_ + 20), (30, 60, 90), 2)
    else:
        cv2.rectangle(img, (x - 22, y - 62), (x + 30, y - 42), (40, 40, 40), -1)        # TAXI tabelası
        cv2.putText(img, "TAXI", (x - 19, y - 47), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 220, 255), 2, LA)
    for u in (-58, 58):
        cv2.circle(img, (x + u, y + 32), 17, (25, 25, 25), -1, LA)
        cv2.circle(img, (x + u, y + 32), 7, (170, 170, 175), -1, LA)
    cv2.circle(img, (x + yon * 90, y + 2), 7, (255, 240, 180), -1, LA)                  # far
    if int(t * 6) % 2 == 0:                                                              # korna
        for k in range(3):
            cv2.line(img, (x + yon * (110 + k * 6), y - 20 + k * 14), (x + yon * (132 + k * 6), y - 30 + k * 20),
                     (40, 40, 40), 3, LA)
    return img


def _araba_ciz(img, p, v, t):
    """Yarasa arabası drift atıyor: uzun siyah gövde, kanatçıklar, farlar, arkadan alev ve lastik dumanı."""
    import cv2
    LA = cv2.LINE_AA
    v = np.array(v, float)
    v = v / max(1e-6, float(np.linalg.norm(v)))
    aci = math.atan2(v[1], v[0]) + 0.5
    n = np.array([math.cos(aci), math.sin(aci)])
    d = np.array([-n[1], n[0]])
    p = np.array(p, float)

    def P(u, w):
        q = p + n * u + d * w
        return [int(q[0]), int(q[1])]
    for j in range(5):
        q = p - v * (70 + j * 26)
        img = _halka(img, q, 14 + j * 5, (150, 150, 155), -1, 0.32 - j * 0.05)
    gov = np.array([P(-80, -30), P(50, -34), P(86, -14), P(86, 14), P(50, 34), P(-80, 30), P(-94, 0)], np.int32)
    for sg in (-1, 1):
        cv2.fillPoly(img, [np.array([P(-56, sg * 28), P(-100, sg * 56), P(-82, sg * 24)], np.int32)], (34, 30, 36), LA)
        for u in (-50, 42):
            cv2.rectangle(img, tuple(P(u - 14, sg * 40)), tuple(P(u + 14, sg * 28)), (12, 12, 12), -1)
    cv2.fillPoly(img, [gov], (34, 30, 36), LA)
    cv2.polylines(img, [gov], True, (110, 110, 120), 3, LA)
    for sg in (-1, 1):
        cv2.circle(img, tuple(P(82, sg * 16)), 7, (255, 230, 150), -1, LA)
    cv2.fillPoly(img, [np.array([P(-8, -17), P(32, -12), P(32, 12), P(-8, 17)], np.int32)], (110, 80, 50), LA)
    fl = int(30 + 14 * math.sin(t * 40))
    cv2.fillPoly(img, [np.array([P(-92, -11), P(-92 - fl, 0), P(-92, 11)], np.int32)], (40, 150, 255), LA)
    cv2.fillPoly(img, [np.array([P(-92, -5), P(-92 - fl // 2, 0), P(-92, 5)], np.int32)], (200, 240, 255), LA)
    return img


def _dokunac_ciz(img, a, b, t, renk_ana, renk_parla, kalin=14):
    """Kıvrılan dokunaç / ağ ipi: a'dan b'ye dalgalı kalın çizgi."""
    import cv2
    LA = cv2.LINE_AA
    a, b = np.array(a, float), np.array(b, float)
    L = float(np.linalg.norm(b - a))
    if L < 1:
        return
    n = (b - a) / L
    d = np.array([-n[1], n[0]])
    pts = []
    for j in range(17):
        u = j / 16
        q = a + (b - a) * u + d * math.sin(u * math.pi * 3 + t * 25) * 16 * math.sin(u * math.pi)
        pts.append(q)
    arr = np.array(pts, np.int32)
    cv2.polylines(img, [arr], False, (10, 10, 10), kalin + 6, LA)
    cv2.polylines(img, [arr], False, renk_ana, kalin, LA)
    cv2.polylines(img, [arr], False, renk_parla, max(2, kalin // 4), LA)


def _tren_ciz(img, p, yon, renk):
    """Yönüne dönmüş lokomotif: gövde, kabin, baca, ön far."""
    import cv2
    LA = cv2.LINE_AA
    n = np.array(yon, float)
    n = n / max(1e-6, float(np.linalg.norm(n)))
    d = np.array([-n[1], n[0]])
    p = np.array(p, float)

    def P(u, v):
        q = p + n * u + d * v
        return [int(q[0]), int(q[1])]
    govde = np.array([P(-46, -26), P(30, -26), P(46, -14), P(46, 14), P(30, 26), P(-46, 26)], np.int32)
    cv2.fillPoly(img, [govde], renk, LA)
    cv2.polylines(img, [govde], True, (20, 20, 20), 4, LA)
    kabin = np.array([P(-46, -22), P(-14, -22), P(-14, 22), P(-46, 22)], np.int32)
    cv2.fillPoly(img, [kabin], _koyu(renk, 0.6), LA)
    cv2.circle(img, tuple(P(10, 0)), 11, (40, 40, 40), -1, LA)
    cv2.circle(img, tuple(P(10, 0)), 6, (90, 90, 90), -1, LA)
    cv2.circle(img, tuple(P(44, 0)), 8, (150, 240, 255), -1, LA)
    for u in (-30, 0, 26):
        for v in (-29, 29):
            cv2.circle(img, tuple(P(u, v)), 6, (30, 30, 30), -1, LA)


def _dovuscu_ciz(img, k, x, y, r, evre, goz_kapali, bakis, sars, kizgin, sx=1.0, sy=1.0) -> None:
    """Karakteri çiz; sx/sy != 1 ise ezilip esneyerek (siyah+beyaz zeminde çizip saydamlığı çıkarır)."""
    import cv2
    if abs(sx - 1) < 0.02 and abs(sy - 1) < 0.02:
        karakter_ciz(img, k, x, y, r, evre, goz_kapali, bakis, sars, kizgin)
        return
    n = int(r * 3.4)
    c = n // 2
    siyah = np.zeros((n, n, 3), np.uint8)
    beyaz = np.full((n, n, 3), 255, np.uint8)
    karakter_ciz(siyah, k, c, c, r, evre, goz_kapali, bakis, sars, kizgin)
    karakter_ciz(beyaz, k, c, c, r, evre, goz_kapali, bakis, sars, kizgin)
    alfa = 1.0 - (beyaz.astype(np.float32) - siyah.astype(np.float32)).mean(axis=2) / 255.0
    renk = siyah.astype(np.float32) / np.maximum(alfa[..., None], 1e-3)
    bgra = np.dstack([np.clip(renk, 0, 255), alfa * 255]).astype(np.uint8)
    bgra = cv2.resize(bgra, (max(2, int(n * sx)), max(2, int(n * sy))), interpolation=cv2.INTER_LINEAR)
    koy(img, bgra, x, y)


def _yumruklar_ciz(img, p, r, hedef, yas_vurus, renk) -> None:
    """Hulk tarzı dev yumruklar: kafanın iki yanında; vurunca biri rakibe doğru fırlar."""
    import cv2
    LA = cv2.LINE_AA
    p = np.array(p, float)
    y = np.array(hedef, float) - p
    n = y / max(1e-6, float(np.linalg.norm(y)))
    d = np.array([-n[1], n[0]])
    uzan = math.sin(math.pi * min(1.0, yas_vurus / 0.18)) if 0 <= yas_vurus < 0.18 else 0.0
    for j, sg in enumerate((-1, 1)):
        ileri = r * (0.55 + (1.1 * uzan if j == 0 else 0.0))
        q = p + n * ileri + d * sg * r * 0.85
        rr = int(r * 0.42)
        cv2.circle(img, (int(q[0]), int(q[1])), rr + 4, (20, 20, 20), -1, LA)
        cv2.circle(img, (int(q[0]), int(q[1])), rr, renk, -1, LA)
        for k in (-1, 0, 1):   # parmak boğumları
            b = q + n * rr * 0.55 + d * k * rr * 0.4
            cv2.circle(img, (int(b[0]), int(b[1])), max(2, rr // 4), _koyu(renk, 0.75), 2, LA)


def _isin_ciz(img, a, b, renk, kalin, alfa=1.0):
    """Parlak ışın: geniş renkli hale + beyaz çekirdek."""
    import cv2
    LA = cv2.LINE_AA
    a, b = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
    x0, y0 = max(0, min(a[0], b[0]) - kalin * 2), max(0, min(a[1], b[1]) - kalin * 2)
    x1, y1 = min(W, max(a[0], b[0]) + kalin * 2), min(H, max(a[1], b[1]) + kalin * 2)
    if x0 >= x1 or y0 >= y1:
        return img
    bol = img[y0:y1, x0:x1]
    kat = bol.copy()
    aa, bb = (a[0] - x0, a[1] - y0), (b[0] - x0, b[1] - y0)
    cv2.line(kat, aa, bb, renk, int(kalin * 1.8), LA)
    cv2.line(kat, aa, bb, _acik(renk, 0.5), int(kalin * 0.9), LA)
    cv2.line(kat, aa, bb, (255, 255, 255), max(2, int(kalin * 0.35)), LA)
    img[y0:y1, x0:x1] = cv2.addWeighted(kat, 0.85 * alfa, bol, 1 - 0.85 * alfa, 0)
    return img


def _duvar_ucu(p, aci):
    """p'den aci yönünde arena duvarına kadar olan nokta."""
    u = np.array([math.cos(aci), math.sin(aci)])
    if ar.YUVARLAK:
        return np.array(p, float) + u * ar.cember_kesis(p, u)
    ts = []
    for k in (0, 1):
        if abs(u[k]) > 1e-6:
            for sinir in ((AX0, AX0 + AS) if k == 0 else (AY0, AY0 + AS)):
                tt = (sinir - p[k]) / u[k]
                if tt > 0:
                    ts.append(tt)
    return np.array(p, float) + u * (min(ts) if ts else 0)


def _bulut_ciz(img, x, y, r, renk, t, tohum, yazi_=None):
    """Puf puf gaz bulutu (osuruk bombası / kahkaha gazı)."""
    import cv2
    LA = cv2.LINE_AA
    x0, y0, x1, y1 = max(0, x - r - 30), max(0, y - r - 30), min(W, x + r + 30), min(H, y + r + 30)
    bol = img[y0:y1, x0:x1]
    kat = bol.copy()
    rnd = np.random.default_rng(tohum)
    for j in range(11):
        aci = rnd.uniform(0, 2 * math.pi) + t * 0.6 * (1 if j % 2 else -1)
        uz = rnd.uniform(0, r * 0.65)
        rr = int(rnd.uniform(0.35, 0.55) * r * (1 + 0.06 * math.sin(t * 4 + j)))
        cv2.circle(kat, (int(x - x0 + math.cos(aci) * uz), int(y - y0 + math.sin(aci) * uz)), rr, renk, -1, LA)
    img[y0:y1, x0:x1] = cv2.addWeighted(kat, 0.45, bol, 0.55, 0)
    if yazi_:
        for j in range(2):
            koy(img, yazi(yazi_, 26, _acik(renk, 0.5), 3), x - 40 + j * 70, y - 20 + j * 30 + 8 * math.sin(t * 6 + j))


def _yunus_ciz(img, p, v, t, t0):
    """Dev yunus: sudan sıçrayarak geçer (gövde, yüzgeç, kuyruk, gözler); arkasında su sıçraması."""
    import cv2
    LA = cv2.LINE_AA
    yon = 1 if v > 0 else -1
    x, y = float(p[0]), float(p[1])
    ziplama = math.sin((t - t0) * 9) * 28
    y -= abs(ziplama)
    egim = math.cos((t - t0) * 9) * 0.25 * yon

    def P(u, w):     # 1.45 kat büyük, yuvarlak burunlu (köpekbalığı değil, yunus)
        u, w = u * 1.45, w * 1.45
        ca, sa = math.cos(egim), math.sin(egim)
        return [int(x + (u * yon) * ca - w * sa), int(y + (u * yon) * sa + w * ca)]
    for j in range(6):
        sx = x - yon * (90 + j * 30)
        cv2.circle(img, (int(sx), int(float(p[1]) + 30 + math.sin(j) * 8)), 14 - j * 2, (230, 200, 150), -1, LA)
    gov = np.array([P(110, -6), P(80, -26), P(20, -36), P(-50, -28), P(-100, -10), P(-112, 0), P(-100, 8), P(-40, 26),
                    P(40, 26), P(90, 14), P(122, 6)], np.int32)
    cv2.fillPoly(img, [gov], (30, 30, 30), LA)
    ic = np.array([P(108, -4), P(80, -22), P(20, -31), P(-50, -24), P(-98, -8), P(-108, 0), P(-98, 5), P(-40, 21),
                   P(40, 21), P(88, 11), P(118, 5)], np.int32)
    cv2.fillPoly(img, [ic], (170, 140, 110), LA)
    cv2.fillPoly(img, [np.array([P(-30, 8), P(40, 10), P(90, 8), P(40, 20), P(-30, 18)], np.int32)], (225, 215, 205), LA)
    cv2.fillPoly(img, [np.array([P(0, -32), P(-26, -64), P(-30, -30)], np.int32)], (150, 120, 95), LA)
    cv2.fillPoly(img, [np.array([P(-106, 0), P(-140, -28), P(-128, 0), P(-140, 28)], np.int32)], (150, 120, 95), LA)
    cv2.fillPoly(img, [np.array([P(110, -4), P(140, 2), P(138, 8), P(112, 8)], np.int32)], (170, 140, 110), LA)   # burun
    cv2.polylines(img, [np.array([P(98, 6), P(120, 7), P(138, 5)], np.int32)], False, (40, 40, 40), 2, LA)       # gülümseme
    cv2.circle(img, tuple(P(84, -8)), 6, (20, 20, 20), -1, LA)
    cv2.circle(img, tuple(P(85, -9)), 2, (255, 255, 255), -1, LA)


def _kutu_ciz(img, x, y, t, secim, t_sec, bek=9.0):
    """Joker'in şans kutusu: 3B küp. Seçimden önceki 0.9 sn hızla döner, yavaşlar, durur; seçilen yüz parlayıp büyür."""
    import cv2
    LA = cv2.LINE_AA
    yas = t - t_sec
    SEMBOL = {"kutu": "!", "osuruk": "Z", "harley": "H", "kahkaha": "HA", "pasta": "C", "kart": "J"}
    if bek < 0.9:                     # dönüyor: hız yavaş yavaş azalır
        u = 1 - bek / 0.9
        aci = (1 - (1 - u) ** 3) * 6 * math.pi + t * 0.5
        olcek = 1.0 + 0.25 * u
        yuz_yazi = "?"
    elif 0 <= yas < 1.0 and secim:    # sonuç: seçilen yüz öne döner, büyür
        aci = 0.0
        olcek = 1.0 + 0.5 * max(0.0, 1 - yas / 0.25) + 0.15
        yuz_yazi = SEMBOL.get(secim, "?")
    else:                             # beklerken hafif sallanır
        aci = math.sin(t * 2) * 0.35
        olcek = 1.0
        yuz_yazi = "?"
    R = 24 * olcek
    # küpün 4 yan yüzü (y eksenine göre dönüş), görünen yüzleri arkadan öne sırala
    yuzler = []
    for j in range(4):
        a0, a1 = aci + j * math.pi / 2 - math.pi / 4, aci + j * math.pi / 2 + math.pi / 4
        x0, x1 = math.sin(a0) * R * 1.41, math.sin(a1) * R * 1.41
        z = (math.cos(a0) + math.cos(a1)) / 2
        if x1 > x0:     # öne bakan yüz
            yuzler.append((z, j, x0, x1))
    yuzler.sort()
    for z, j, x0, x1 in yuzler:
        golge = 0.55 + 0.45 * max(0.0, z)
        renk = tuple(int(c * golge) for c in ((150, 60, 160) if j % 2 == 0 else (60, 180, 80)))
        pts = np.array([(x + x0, y - R), (x + x1, y - R), (x + x1, y + R), (x + x0, y + R)], np.int32)
        cv2.fillPoly(img, [pts], renk, LA)
        cv2.polylines(img, [pts], True, (20, 20, 20), 3, LA)
        gen = x1 - x0
        if gen > R * 0.8:
            koy(img, yazi(yuz_yazi if z > 0.6 else "?", int(30 * olcek), (255, 255, 255), 4), x + (x0 + x1) / 2, y,
                min(1.0, gen / (R * 2)))
    # üst kapak
    ust = np.array([(x - R * 1.0, y - R), (x + R * 1.0, y - R), (x + R * 0.8, y - R * 1.35), (x - R * 0.8, y - R * 1.35)], np.int32)
    cv2.fillPoly(img, [ust], (120, 80, 140), LA)
    cv2.polylines(img, [ust], True, (20, 20, 20), 2, LA)
    if 0 <= yas < 0.5 and secim:
        img[:] = _halka(img, (x, y), 30 + yas * 160, (60, 230, 120), 6, 1 - yas / 0.5)


def _can_arti(img, x, y, can, maxcan, olcek=1.0) -> None:
    """Kafanın üstünde beyaz ARTI (+): yatay kolda can sayısı; can azaldıkça artı yukarıdan kırmızıyla dolar."""
    import cv2
    o = olcek
    dw, dh = int(22 * o), int(70 * o)       # dikey kol
    yw, yh = int(78 * o), int(26 * o)       # yatay kol
    x0, y0 = int(x - dw / 2), int(y - dh * 0.62)
    kalan = max(0.0, min(1.0, can / max(1.0, maxcan)))
    for (ax, ay, bx, by) in ((x0, y0, x0 + dw, y0 + dh), (int(x - yw / 2), int(y - yh / 2), int(x + yw / 2), int(y + yh / 2))):
        cv2.rectangle(img, (ax - 3, ay - 3), (bx + 3, by + 3), (15, 15, 15), -1)
    cv2.rectangle(img, (x0, y0), (x0 + dw, y0 + dh), (250, 250, 250), -1)
    cv2.rectangle(img, (int(x - yw / 2), int(y - yh / 2)), (int(x + yw / 2), int(y + yh / 2)), (250, 250, 250), -1)
    kirmizi = int(dh * (1 - kalan))
    if kirmizi > 0:      # kaybedilen can: yukarıdan kırmızı
        cv2.rectangle(img, (x0, y0), (x0 + dw, y0 + kirmizi), (30, 30, 215), -1)
        ust_yatay = int(y - yh / 2)
        if y0 + kirmizi > ust_yatay:
            cv2.rectangle(img, (int(x - yw / 2), ust_yatay), (int(x + yw / 2), min(int(y + yh / 2), y0 + kirmizi)), (30, 30, 215), -1)
    koy(img, yazi(str(int(math.ceil(max(0.0, can) * GOSTER_KAT))), int(22 * o), (20, 20, 20), 0), x, y)


def _gocuk_ciz(img, g_, t) -> None:
    """Duvar darbesi: kenar, temanın kenar renginde yumuşakça dışarı göçer (kalın siyah çizgi yok), üstünde birkaç ince
    çatlak; çarpma anında kısa beyaz parlama halkası ve kenar renginde dönen küçük kırıntılar."""
    import cv2
    LA = cv2.LINE_AA
    yas = t - g_["t"]
    if yas < 0:
        return
    T = ARENA_TEMALARI.get(ARKA) or ARENA_TEMALARI["okyanus"]
    kenar_c = tuple(int(v) for v in T["kenar"])
    koyu = tuple(int(v * 0.55) for v in T["kenar"])
    rnd = np.random.default_rng(int(g_["t"] * 1000) + int(g_["p"][0]) * 7)
    genis = rnd.uniform(55, 100)
    derin = min(34.0, g_["derin"] * rnd.uniform(1.0, 1.8)) * min(1.0, yas / 0.08)
    kay = rnd.uniform(-0.3, 0.3)
    kenar = g_["kenar"]
    p = np.array(g_["p"], float)
    ic = {0: np.array([1.0, 0]), 1: np.array([-1.0, 0]), 2: np.array([0, 1.0]), 3: np.array([0, -1.0])}[kenar]
    dis = -ic
    boy = np.array([0, 1.0]) if kenar in (0, 1) else np.array([1.0, 0])
    q_ic = (p + ic * 30).astype(int)
    zemin_renk = tuple(int(v) for v in img[min(H - 1, max(0, q_ic[1])), min(W - 1, max(0, q_ic[0]))])
    egri, duz = [], []
    for u in np.linspace(-1.25, 1.25, 31):
        q = p + boy * u * genis
        ag = max(0.0, math.cos(min(1.0, abs(u - kay) / 1.25) * math.pi / 2)) ** 2
        egri.append(q + dis * derin * ag)
        duz.append(q + ic * 2)
    cv2.fillPoly(img, [np.array(duz + egri[::-1], np.int32)], zemin_renk, LA)
    dis_egri = [q + dis * 10 for q in egri]
    cv2.fillPoly(img, [np.array(egri + dis_egri[::-1], np.int32)], kenar_c, LA)   # göçen kenar (aynı kalınlık)
    for _ in range(3):           # ince çatlaklar (kenar renginin koyusu)
        a = p + dis * (derin + 4) + boy * rnd.uniform(-genis * 0.4, genis * 0.4)
        b = a + dis * rnd.uniform(6, 14) + boy * rnd.uniform(-14, 14)
        cv2.line(img, tuple(a.astype(int)), tuple(b.astype(int)), koyu, 2, LA)
    if yas < 0.3:                # çarpma parlaması
        u = yas / 0.3
        img_ = _halka(img, p + dis * derin * 0.5, 20 + 70 * u, (255, 255, 255), 5, 0.7 * (1 - u))
        if img_ is not img:
            img[:] = img_
    if yas < 0.8:                # kenar renginde dönen kırıntılar
        for j in range(7):
            hiz = rnd.uniform(220, 520)
            aci = rnd.uniform(-1.0, 1.0)
            yonv = dis * math.cos(aci) + boy * math.sin(aci)
            q = p + yonv * hiz * yas + np.array([0, 1.0]) * 600 * yas * yas
            b_ = rnd.uniform(4, 9) * (1 - yas / 0.8)
            a0 = rnd.uniform(0, 6.28) + yas * 14
            pts = np.array([(q[0] + math.cos(a0 + k_ * 2.1) * b_, q[1] + math.sin(a0 + k_ * 2.1) * b_) for k_ in range(3)],
                           np.int32)
            cv2.fillPoly(img, [pts], kenar_c, LA)


REPLIK = {
    "goku": ["KAMEHAMEHA!", "I'm getting excited!"], "vegeta": ["KAKAROT!", "Final Flash!"], "naruto": ["Believe it!", "Rasengan!"],
    "sasuke": ["Chidori!", "You're annoying."], "luffy": ["Gomu Gomu no...!", "I'll be King of the Pirates!"],
    "spiderman": ["Thwip!", "Your friendly neighborhood Spider-Man!"], "venom": ["We are Venom!", "Tasty..."],
    "hulk": ["HULK SMASH!", "RAAAGH!"], "thunderhammer": ["For Asgard!", "Bring me Thanos!"], "batman": ["I'm Batman.", "Where is he?!"],
    "joker": ["Why so serious?", "HA HA HA!"], "harleyquinn": ["Hiya, puddin'!", "Batter up!"], "ironman": ["I am Iron Man.", "Jarvis!"],
    "deadpool": ["Maximum effort!", "Hi, mom!"], "superman": ["Up, up and away!", "Stand down."], "homelander": ["I can do whatever I want!", "Smile."],
    "captainamerica": ["I can do this all day.", "Avengers, assemble!"], "loki": ["I am burdened with glorious purpose.", "Kneel!"],
    "thanos": ["I am inevitable.", "Perfectly balanced."], "drstrange": ["Dormammu, I've come to bargain!", "By the Vishanti!"],
    "wolverine": ["Bub.", "SNIKT!"], "groot": ["I am Groot.", "I AM GROOT!"], "blackpanther": ["Wakanda forever!"],
    "baldhero": ["OK.", "Serious punch."], "doombook": ["I'll take a potato chip... and EAT IT!", "Just as planned."],
    "gojo": ["Throughout heaven and earth, I alone am the honored one."], "sukuna": ["Know your place, fool."],
    "allmight": ["I AM HERE!", "PLUS ULTRA!"], "deku": ["SMASH!", "Plus Ultra!"], "ichigo": ["Bankai!", "Getsuga Tensho!"],
    "zoro": ["Nothing happened.", "Three sword style!"], "darthvader": ["I am your father.", "I find your lack of faith disturbing."],
    "yoda": ["Do or do not, there is no try."], "kratos": ["BOY!", "Spartan rage!"], "gandalf": ["YOU SHALL NOT PASS!"],
    "shrek": ["Get out of my swamp!"], "johnwick": ["Yeah, I'm thinking I'm back."], "flash": ["Run, Barry, run!"],
    "aquaman": ["My man!"], "cyclops": ["Optic blast!"], "frieza": ["Ho ho ho!"], "killua": ["Godspeed!"], "kakashi": ["Chidori!"],
    "gaara": ["Sand coffin!"], "trafficguy": ["STOP! *whistle*"], "priestguy": ["Amen!"], "drunkguy": ["*hic* Cheers!"],
    "ghostguy": ["BOO!"], "knightguy": ["For honor!"], "blacksmithguy": ["CLANG!"],
}
TEPKI = ["OUCH!", "ARGH!", "OOF!", "HEY!", "NOT AGAIN!"]


def _balon_ciz(img, x, y, metin, yas) -> None:
    """Konuşma balonu: beyaz yuvarlak kutu + kuyruk, içinde siyah yazı; hafif zıplayarak açılır."""
    import cv2
    LA = cv2.LINE_AA
    if yas > 1.5:
        return
    olcek = min(1.0, 0.4 + yas * 6) * (1.0 if yas < 1.2 else max(0.0, 1 - (yas - 1.2) / 0.3))
    if olcek <= 0.05:
        return
    yz = yazi(metin, 30, (20, 20, 20), 0)
    w, h = int(yz.shape[1] * olcek) + 34, int(yz.shape[0] * olcek) + 22
    w = min(w, 520)
    x0, y0 = int(x - w / 2), int(y - h - 26)
    x0 = max(10, min(W - w - 10, x0))
    cv2.rectangle(img, (x0 - 3, y0 - 3), (x0 + w + 3, y0 + h + 3), (20, 20, 20), -1)
    cv2.rectangle(img, (x0, y0), (x0 + w, y0 + h), (255, 255, 255), -1)
    kuyruk = np.array([(x - 12, y0 + h), (x + 10, y0 + h), (x - 4, y - 6)], np.int32)
    cv2.fillPoly(img, [kuyruk], (255, 255, 255), LA)
    cv2.polylines(img, [kuyruk], False, (20, 20, 20), 3, LA)
    koy(img, yz, x0 + w / 2, y0 + h / 2, olcek * min(1.0, (520 - 34) / max(1, yz.shape[1])))


def _sahne(kare, adlar, seri, tema="lacivert", ust=None, ek=None) -> np.ndarray:
    import cv2
    LA = cv2.LINE_AA
    ek = ek or {}
    t = kare["t"]
    from . import arena_mekan
    if TEMA == "parlak":
        img = arena_mekan.arka_plan(ARKA).copy()
        arena_mekan.canli(img, ARKA, t)
    else:
        img = zemin(seri if seri in ("ozel", "gunluk") else "top").copy()
    for lk in kare.get("leke", []):
        img = _leke_ciz(img, lk, t)
    if TEMA == "parlak":
        arena_mekan.sinir_ciz(img, ARKA, t, kare.get("gocuk", []))
    else:
        for g_ in kare.get("gocuk", []):
            _gocuk_ciz(img, g_, t)
    for i_r, iz in enumerate(kare.get("ray_iz", [])):     # döşenmekte olan yol: kesik kesik kılavuz çizgi
        for j, (a_, b_) in enumerate(zip(iz, iz[1:])):
            if j % 2 == 0:
                cv2.line(img, (int(a_[0]), int(a_[1])), (int(b_[0]), int(b_[1])), (120, 160, 200), 3, LA)
    for rr in kare["ray"]:
        for yol, t0 in rr:
            _ray_ciz(img, yol, t - t0)
    for a_, b_, kay, t0, son, renk in kare.get("ag", []):
        _ag_ciz(img, a_, b_, kay, t - t0, son - t, renk)
    for p, kenar, boy, renk in kare["diken"]:
        x, y = int(p[0]), int(p[1])
        ic = {0: (0, 1), 1: (0, -1), 2: (1, 0), 3: (-1, 0)}[kenar]
        dik = (ic[1], ic[0])
        pts = np.array([(x - dik[0] * 14, y - dik[1] * 14), (x + ic[0] * boy, y + ic[1] * boy),
                        (x + dik[0] * 14, y + dik[1] * 14)], np.int32)
        cv2.fillPoly(img, [pts], tuple(int(c) for c in renk), LA)
        cv2.polylines(img, [pts], True, (20, 20, 20), 2, LA)
    # hareket izi (hızlı giden topların arkasında soluk kuyruk)
    for i, iz in enumerate(ek.get("iz", [])):
        if i >= len(kare["f"]) or len(iz) < 2 or kare["f"][i].get("elendi"):
            continue
        f = kare["f"][i]
        c = tuple(int(v) for v in f["k"]["renk"])
        r = f["r"] * (0.6 if f["kucuk"] > 0 else 1.0)
        if f.get("kos", 0) > 0 and not f["k"].get("gor", {}).get("top"):
            continue   # dash: arkasında iz/kopya yok (gereksiz kalabalık yapıyordu)
        img = _kuyruk_ciz(img, iz, r, c)
        if f["k"].get("gor", {}).get("simsek_iz") and len(iz) > 2:   # Flash: arkasında sarı şimşek
            rnd_ = np.random.default_rng(int(t * 30))
            for kol in range(2):
                pts = [np.array(q, float) + rnd_.uniform(-14, 14, 2) for q in iz]
                cv2.polylines(img, [np.array(pts, np.int32)], False, (40, 220, 255), 5 - kol * 2, LA)
                cv2.polylines(img, [np.array(pts, np.int32)], False, (220, 255, 255), 2, LA)
    for e in kare["engel"]:
        p, r, renk = e
        x0, y0 = int(p[0] - r), int(p[1] - r)
        cv2.rectangle(img, (x0, y0), (x0 + 2 * int(r), y0 + 2 * int(r)), tuple(int(c) for c in renk), -1)
        for j in range(4):
            cv2.line(img, (x0, y0 + j * int(r / 2)), (x0 + 2 * int(r), y0 + j * int(r / 2)), (30, 60, 90), 2)
        cv2.rectangle(img, (x0, y0), (x0 + 2 * int(r), y0 + 2 * int(r)), (30, 30, 30), 3)
    for z in kare["alan"]:
        img = alan_ciz(img, z, t)
    for j_t, (p, sahip) in enumerate(kare["tren"]):
        yon = (ek.get("tren_yon") or {}).get(j_t, (1.0, 0.0))
        _tren_ciz(img, p, yon, tuple(int(c) for c in kare["f"][sahip]["k"]["renk"]))
    for x_ in kare["isin"]:
        if x_.get("dalga"):          # dev enerji dalgası (Kamehameha): parlayan hale + titreyen beyaz çekirdek
            img = _dalga_ciz(img, x_, t)
            continue
        a = max(0.0, 1 - x_["yas"] / 0.25)
        kat = img.copy()
        pa, pb = tuple(int(v) for v in x_["a"]), tuple(int(v) for v in x_["b"])
        cv2.line(kat, pa, pb, tuple(int(c) for c in x_["renk"]), int(x_["kalin"]), LA)
        cv2.line(kat, pa, pb, (255, 255, 255), max(2, int(x_["kalin"] * 0.4)), LA)
        img = cv2.addWeighted(kat, a, img, 1 - a, 0)
    for p, v, sk, r, renk in kare["mermi"]:
        mermi_ciz(img, p, v, sk, r, renk, t)
    for p_, t0 in kare.get("asinma", []):      # lazerle aşınmış duvar: kızgın, oyulmuş iz
        a_ = max(0.0, 1 - (t - t0) / 8)
        img = _halka(img, p_, 26, (30, 60, 140), -1, 0.7 * a_ + 0.2)
        img = _halka(img, p_, 16, (60, 140, 255), -1, 0.8 * a_)
    for p, sahip, dalis in kare.get("karga", []):
        _karga_ciz(img, p, t, dalis)
    for p, r, sahip, sk, hp in kare["minyon"]:
        if sk == "klon" and hp is not None:     # gerçek gölge klon: tam boy, hafif saydam, kendi can barı
            kk = kare["f"][sahip]["k"]
            kat = img.copy()
            if not resim_karakter_ciz(kat, kk, int(p[0]), int(p[1]), int(r), yon_x=kare["f"][kare["f"][sahip].get("hedef_i", 1 - sahip)]["p"][0] - p[0]
                                      if len(kare["f"]) > 1 else 1.0):
                karakter_ciz(kat, kk, int(p[0]), int(p[1]), int(r * 1.5), kare["f"][sahip]["evre"])
            img = cv2.addWeighted(kat, 0.82, img, 0.18, 0)
            bw = int(r * 1.6)
            bx, by = int(p[0] - bw / 2), int(p[1] - r - 34)
            cv2.rectangle(img, (bx, by), (bx + bw, by + 12), (25, 25, 25), -1)
            cv2.rectangle(img, (bx, by), (bx + int(bw * max(0.0, hp)), by + 12), (60, 210, 90), -1)
            cv2.rectangle(img, (bx, by), (bx + bw, by + 12), (255, 255, 255), 2)
            continue
        if sk == "klon":   # klonlar sahibinin küçük kopyası (Naruto gölge klonu, Maymun Kral...)
            kk = kare["f"][sahip]["k"]
            if not resim_karakter_ciz(img, kk, int(p[0]), int(p[1]), int(r * 0.95), yon_x=kare["f"][kare["f"][sahip].get("hedef_i", 1 - sahip)]["p"][0] - p[0]
                                      if len(kare["f"]) > 1 else 1.0):
                karakter_ciz(img, kk, int(p[0]), int(p[1]), int(r * 1.5), kare["f"][sahip]["evre"])
        else:
            minyon_ciz(img, p, r, kare["f"][sahip]["k"]["renk"], sk, t)
    # dövüşçüler + silahları
    for i, f in enumerate(kare["f"]):
        k = f["k"]
        if f.get("form2", 0) > 0 and k.get("gor2"):        # ikinci hal: başka görünüş
            k = {**k, "gor": k["gor2"]}
        if f.get("elendi"):      # kalabalık dövüşte elendi: kısa bir "puf" halkası, sonra arenadan çıkar
            yas_e = t - f.get("elim_t", -9)
            if yas_e < 0.5:
                img = _halka(img, (int(f["p"][0]), int(f["p"][1])), int(f["r"] * (1 + 2.2 * yas_e)),
                             tuple(int(v) for v in k["renk"]), max(2, int(14 * (1 - yas_e / 0.5))), 0.9 * (1 - yas_e / 0.5))
            continue
        if f.get("donus_k"):     # Loki varyantı / Iron Man insan formu / siyah zırh
            k = {**k, "gor": f["donus_k"]["gor"]}
        x, y = int(f["p"][0]), int(f["p"][1])
        r = int(f["r"] * (0.6 if f["kucuk"] > 0 else 1.0))
        o_ = kare["f"][f.get("hedef_i", 1 - i)] if len(kare["f"]) > 1 and (i < 2 or "hedef_i" in f) else None
        if f.get("harley", 0) > 0:     # Joker + Harley el ele dönüyor
            hp = (x + math.cos(f["harley_aci"]) * (r + 60), y + math.sin(f["harley_aci"]) * (r + 60))
            cv2.line(img, (x, y), (int(hp[0]), int(hp[1])), (30, 30, 30), 9, LA)
            cv2.line(img, (x, y), (int(hp[0]), int(hp[1])), (200, 200, 240), 5, LA)
            hk = {"id": "harleyquinn", "ad": "HARLEY QUINN", "renk": (180, 80, 230),
                  "gor": {"ten": 0, "sac": (60, 200, 240), "sac_tip": "orgu", "agiz": "sirit"}}
            if not resim_karakter_ciz(img, hk, int(hp[0]), int(hp[1]), int(r * 1.0), yon_x=x - hp[0]):
                karakter_ciz(img, hk, int(hp[0]), int(hp[1]), int(r * 0.7))
        if f.get("gokte", 0) > 0 and f.get("kazi_a") is not None and f.get("hava_b") is not None:   # köstebek yerin altında
            ka, kb = np.array(f["kazi_a"], float), np.array(f["hava_b"], float)
            u_ = 1 - f["gokte"] / 0.9
            u_ = max(0.0, min(1.0, u_))
            for q_ in np.linspace(0, u_, 8):                     # arkasında kabarmış toprak izi
                p_ = ka + (kb - ka) * q_
                cv2.circle(img, (int(p_[0]), int(p_[1])), 16, (50, 80, 110), -1, LA)
            p_ = ka + (kb - ka) * u_
            cv2.ellipse(img, (int(p_[0]), int(p_[1])), (int(r * 0.9), int(r * 0.6)), 0, 180, 360, (40, 70, 105), -1, LA)
            cv2.ellipse(img, (int(p_[0]), int(p_[1])), (int(r * 0.9), int(r * 0.6)), 0, 180, 360, (25, 40, 60), 4, LA)
            for j_ in range(4):
                a_ = t * 20 + j_ * 1.6
                cv2.circle(img, (int(p_[0] + math.cos(a_) * r * 0.7), int(p_[1] - abs(math.sin(a_)) * r * 0.7)), 6,
                           (60, 95, 130), -1, LA)
            continue
        if f.get("gokte", 0) > 0:    # göğe uçtu: yerinde yukarı ışık izi, iniş yerinde hedef işareti
            if f["gokte"] > 0.75:
                img = _halka(img, (x, y), r, (255, 240, 200), -1, (f["gokte"] - 0.75) * 2)
                cv2.line(img, (x, y), (x, AY0 - 200), (255, 240, 200), int(30 * (f["gokte"] - 0.75) * 3) + 2, LA)
            if f.get("hava_b") is not None and f["gokte"] < 0.8:
                hb = (int(f["hava_b"][0]), int(f["hava_b"][1]))
                nab = 0.5 + 0.5 * math.sin(t * 30)
                cv2.circle(img, hb, int(r + 30 + 20 * nab), (60, 60, 255), 4, LA)
                cv2.circle(img, hb, int(r * 0.6), (60, 60, 255), 2, LA)
                cv2.line(img, (hb[0] - r, hb[1]), (hb[0] + r, hb[1]), (60, 60, 255), 2, LA)
                cv2.line(img, (hb[0], hb[1] - r), (hb[0], hb[1] + r), (60, 60, 255), 2, LA)
            continue
        if f.get("araba", 0) > 0 and f.get("dur", 0) <= 0:     # Batman arabasında drift
            img = _araba_ciz(img, (x, y), f["v"], t)
            pass
            continue
        if f.get("bag", 0) > 0 and o_ is not None:      # tutunma dokunacı / ağı
            koyu_ = k["renk"][0] < 80 and k["renk"][1] < 80
            _dokunac_ciz(img, (x, y), o_["p"], t, (25, 22, 28) if koyu_ else (240, 240, 240),
                         (120, 60, 140) if koyu_ else (255, 255, 255), 12 if koyu_ else 5)
        yukseklik = 0
        olcek_h = 1.0
        if f.get("hava", 0) > 0:      # zıplıyor: yerde gölge, karakter yukarıda ve büyük
            u = 1 - f["hava"] / max(1e-6, f["hava_top"])
            yukseklik = int(math.sin(math.pi * u) * 220)
            olcek_h = 1 + 0.45 * math.sin(math.pi * u)
            cv2.ellipse(img, (x, y + r // 2), (int(r * (1.1 - 0.4 * math.sin(math.pi * u))), int(r * 0.35)), 0, 0, 360,
                        (18, 16, 15), -1, LA)
            y -= yukseklik
            r = int(r * olcek_h)
        x += int(np.random.uniform(-5, 5)) if f["sars"] > 0 else 0
        yy = y + int(math.sin(t * 6 + i) * 2)
        if f.get("dur", 0) > 0:     # durdu: rün çemberi / araba çağırma
            for j in range(2):
                aa = t * (3 if j == 0 else -2)
                cv2.ellipse(img, (x, yy), (r + 26 + j * 14, r + 26 + j * 14), math.degrees(aa), 0, 300,
                            _acik(tuple(int(v) for v in k["renk"]), 0.5), 3, LA)
            for j in range(6):
                aa = t * 3 + j * math.pi / 3
                qx, qy = x + math.cos(aa) * (r + 33), yy + math.sin(aa) * (r + 33)
                rn = np.array([(qx, qy - 9), (qx + 6, qy), (qx, qy + 9), (qx - 6, qy)], np.int32)
                cv2.fillPoly(img, [rn], (120, 230, 255), LA)
                cv2.line(img, (int(qx), int(qy - 9)), (int(qx), int(qy + 9)), (40, 90, 140), 1, LA)
        if f.get("dokunulmaz", 0) > 0:
            img = _halka(img, (x, yy), r + 12, (255, 255, 255), 4, 0.5 + 0.3 * math.sin(t * 30))
        for s, st in zip(f["saldiri"], f["durum"]):
            if s["t"] == "bicak":
                n = s.get("adet", 1)
                for j in range(n):
                    a = st["aci"] + j * 2 * math.pi / n
                    uc = (x + math.cos(a) * (r + st["uzun"]), yy + math.sin(a) * (r + st["uzun"]))
                    bas = (x + math.cos(a) * r * 0.7, yy + math.sin(a) * r * 0.7)
                    _parilti(img, bas, uc, tuple(int(c) for c in k["renk"]), 36, 0.7)
                    silah_ciz(img, s.get("sekil", "kilic"), bas, uc, 14, tuple(int(c) for c in s.get("renk_kilic", k["renk"])))
            elif s["t"] == "kalkan" and s.get("gorsel") == "cop_kapak":    # çöpçü: elinde tuttuğu yuvarlak metal çöp kutusu kapağı
                a_ = st["aci"]
                cx_, cy_ = int(x + math.cos(a_) * (r + 30)), int(yy + math.sin(a_) * (r + 30))
                cv2.circle(img, (cx_, cy_), 42, (30, 30, 30), -1, LA)
                cv2.circle(img, (cx_, cy_), 38, (150, 155, 160), -1, LA)
                for q_ in (14, 26):
                    cv2.circle(img, (cx_, cy_), q_, (120, 125, 130), 3, LA)
                cv2.ellipse(img, (cx_, cy_), (14, 7), math.degrees(a_) + 90, 0, 360, (60, 60, 65), -1, LA)
            elif s["t"] == "kalkan":
                cv2.ellipse(img, (x, yy), (r + 34, r + 34), 0, math.degrees(st["aci"] - s.get("yay", 1.3)),
                            math.degrees(st["aci"] + s.get("yay", 1.3)), (240, 240, 240), 12, LA)
        ev = (k.get("evreler") or [])
        aura = ev[f["evre"]].get("aura") if ev and f["evre"] < len(ev) else None
        if aura or f["ulti"] > 0:
            c = tuple(int(v) for v in (aura or (60, 220, 255)))
            for j in range(3):
                img = _halka(img, (x, yy), r + 10 + j * 9 + math.sin(t * 12) * 4, c, -1, 0.16)
        goz_kapali = (f["goz"] % 3.3) < 0.12
        bakis = tuple(f["v"]) if f["donuk"] <= 0 else (0.0, 0.0)
        yumruk = k.get("gor", {}).get("yumruk")
        if yumruk and o_ is not None and not resim_var(k):
            _yumruklar_ciz(img, (x, yy), r, o_["p"], t - f.get("yumruk_t", -9), tuple(int(v) for v in yumruk))
        ez = max(0.0, 1 - (t - f.get("carp_t", -9)) / 0.16)
        sx, sy = 1.0, 1.0
        if ez > 0:      # duvara çarpınca ezilip esner
            if f.get("carp_eksen", 0) == 0:
                sx, sy = 1 - 0.28 * ez, 1 + 0.18 * ez
            else:
                sx, sy = 1 + 0.18 * ez, 1 - 0.28 * ez
        poz, ileri = "", (0.0, 0.0)
        if f.get("poz") and t - f.get("poz_t", -9) < 0.45 and _resim_yolu(k, f["poz"]) != _resim_yolu(k):
            poz = f["poz"]          # o ana özel poz resmi varsa (ağ atma, duvara yapışma...)
        elif f["sars"] > 0:
            poz = "hasar"
        elif t - f.get("atis_t", -9) < 0.25 or t - f.get("yumruk_t", -9) < 0.25:
            poz = "saldiri"
        elif f["ulti"] > 0 or t - f.get("evre_t", -9) < 0.8 or f.get("dur", 0) > 0 or f.get("hava", 0) > 0 or \
                any(st.get("gor") and st["gor"].get("tur") != "kutu" for st in f["durum"]):
            poz = "ozel"
        hedef_x = (o_["p"][0] - x) if o_ is not None else f["v"][0]
        if t - f.get("yumruk_t", -9) < 0.15 and o_ is not None:       # vuruşta rakibe doğru atılır
            yv = np.array(o_["p"], float) - np.array([x, yy], float)
            ileri = tuple(yv / max(1e-6, float(np.linalg.norm(yv))) * 18 * math.sin(math.pi * (t - f["yumruk_t"]) / 0.15))
        if f["sars"] > 0 and o_ is not None:                          # darbe yiyince geri sarsılır
            yv = np.array([x, yy], float) - np.array(o_["p"], float)
            ileri = tuple(yv / max(1e-6, float(np.linalg.norm(yv))) * 14 * f["sars"] / 0.2)
        egim = float(np.clip(f["v"][0] * 9 * (1.6 if f.get("kos", 0) > 0 else 1.0), -16, 16)) + \
            (math.sin(t * 40) * 6 if f["sars"] > 0 else 0.0)
        # canlılık: nefes alma, saldırıda büyüme, koşarken zıplama
        nefes = 0.035 * math.sin(t * 5 + i * 1.7)
        pop = 1.0
        for t_ in (f.get("atis_t", -9), f.get("yumruk_t", -9)):
            if 0 <= t - t_ < 0.18:
                pop = max(pop, 1 + 0.14 * math.sin(math.pi * (t - t_) / 0.18))
        hop = abs(math.sin(t * 9 + i)) * 8 if f.get("kos", 0) > 0 or float(np.linalg.norm(f["v"])) > 0.5 else 0
        # aksiyon anları farklı görünsün: atışta öne eğilip fırlatır, özel yetenekte parlar, kutu çevirirken zıplar
        parilti = None
        yas_at = min(t - f.get("atis_t", -9), t - f.get("yumruk_t", -9) if t - f.get("yumruk_t", -9) >= 0 else 9)
        vurus_u = 0.0
        if 0 <= yas_at < 0.3 and o_ is not None:
            u_ = math.sin(math.pi * yas_at / 0.3)
            vurus_u = u_
            yon_s = 1 if hedef_x >= 0 else -1
            egim += -yon_s * 26 * u_                     # rakibe doğru öne eğil
            yv = np.array(o_["p"], float) - np.array([x, yy], float)
            yv = yv / max(1e-6, float(np.linalg.norm(yv)))
            ileri = (ileri[0] + yv[0] * 26 * u_, ileri[1] + yv[1] * 26 * u_)
            kol = (x + int(yv[0] * r * 1.2), yy + int(yv[1] * r * 1.2) - int(r * 0.4))
            cv2.ellipse(img, kol, (int(r * 0.9), int(r * 0.5)), math.degrees(math.atan2(yv[1], yv[0])), -70 * u_, 70 * u_,
                        (255, 255, 255), max(2, int(6 * u_)), LA)    # fırlatma kavisi
        ozel_an = poz == "ozel" or f.get("dur", 0) > 0 or any(st.get("gor") and st["gor"].get("tur") in ("goz_lazer", "optik", "nefes", "hucum", "ofke")
                                                               for st in f["durum"])
        kutu_bek = next((st["gor"].get("bek", 9) for st in f["durum"] if st.get("gor") and st["gor"].get("tur") == "kutu"), 9)
        if ozel_an or f["ulti"] > 0:
            parilti = (tuple(int(v) for v in _acik(tuple(int(c) for c in k["renk"]), 0.35)), 0.55 + 0.35 * math.sin(t * 18))
        if kutu_bek < 0.9:                                # kutuyu çeviriyor: kollarını kaldırıp zıplar
            hop += abs(math.sin(t * 14)) * 22
            egim += math.sin(t * 20) * 7
            parilti = ((60, 220, 120), 0.6)
        if vurus_u > 0.05 and resim_var(k) and o_ is not None:      # vuruş: arkada hız izi bırakan silik kopyalar
            yv = np.array(o_["p"], float) - np.array([x, yy], float)
            yv = yv / max(1e-6, float(np.linalg.norm(yv)))
            for j, a_ in ((2, 0.18), (1, 0.32)):
                kopya = img.copy()
                resim_karakter_ciz(kopya, k, x - int(yv[0] * 34 * j), yy - int(hop) - int(yv[1] * 34 * j), r, False,
                                   yon_x=hedef_x, egim=egim * 0.6, sx=sx * 1.1, sy=sy * 0.95)
                img = cv2.addWeighted(kopya, a_ * vurus_u, img, 1 - a_ * vurus_u, 0)
            for j in range(5):       # hız çizgileri
                ofs = (j - 2) * r * 0.35
                dk = np.array([-yv[1], yv[0]])
                a0 = np.array([x, yy], float) - yv * r * (1.6 + 0.3 * j) + dk * ofs
                a1 = a0 - yv * r * 0.9 * vurus_u
                cv2.line(img, tuple(a0.astype(int)), tuple(a1.astype(int)), (255, 255, 255), 3, LA)
        resimli = resim_karakter_ciz(img, k, x, yy - int(hop), r, f["sars"] > 0.12, poz=poz, yon_x=hedef_x, egim=egim,
                                     sx=sx * (1 - nefes * 0.5) * pop * (1 + 0.22 * vurus_u),
                                     sy=sy * (1 + nefes) * pop * (1 - 0.08 * vurus_u), ileri=ileri, parilti=parilti)
        resim_ust = _SON_UST if resimli else None
        if not resimli:
            _dovuscu_ciz(img, k, x, yy, r, f["evre"], goz_kapali, bakis, f["sars"] > 0,
                         f["can"] < 0.4 * f.get("maxcan", 100) or f["ulti"] > 0, sx, sy)
        et = elde_turu(k) if not resimli else ""
        if et and len(kare["f"]) > 1:
            o = kare["f"][f.get("hedef_i", 1 - i)] if (i < 2 or "hedef_i" in f) else kare["f"][0]
            yon = (o["p"][0] - x, o["p"][1] - yy)
            yas_a = t - f.get("atis_t", -9)
            elde_ciz(img, et, (x, yy), yon, r, max(0.0, 1 - yas_a / 0.15), tuple(int(c) for c in k["renk"]))
        for st in f["durum"]:
            g_ = st.get("gor")
            if not g_:
                continue
            if g_["tur"] == "goz_lazer":
                gozler = [(x + sg * r * 0.3, yy - r * 0.15) for sg in (-1, 1)]
                if g_["faz"] == "sarj":
                    for q in gozler:
                        img = _halka(img, q, 10, (60, 60, 255), -1, 0.8)
                    uc = _duvar_ucu((x, yy), g_["aci"])
                    cv2.line(img, (x, yy), (int(uc[0]), int(uc[1])), (60, 60, 200), 1, LA)
                else:
                    for q in gozler:
                        img = _isin_ciz(img, q, _duvar_ucu(q, g_["aci"]), (40, 40, 255), 10)
                    uc = _duvar_ucu((x, yy), g_["aci"])
                    _kivilcim(img, uc, (t * 7) % 0.3, int(t * 100), (120, 160, 255), 8, 300)
            elif g_["tur"] == "nefes":
                rnd_ = np.random.default_rng(int(t * 60) + i)
                for _ in range(26):
                    u = rnd_.uniform(0.1, 1.0)
                    a_ = g_["aci"] + rnd_.uniform(-0.36, 0.36) * u
                    q = (x + math.cos(a_) * 400 * u, yy + math.sin(a_) * 400 * u)
                    img = _halka(img, q, 6 + 22 * u, (255, 235, 200), -1, 0.35 * (1 - u * 0.5))
                    cv2.circle(img, (int(q[0]), int(q[1])), 2, (255, 255, 255), -1, LA)
            elif g_["tur"] == "optik":
                uc = g_.get("uc") if g_.get("uc") is not None else _duvar_ucu((x, yy), g_["aci"])
                img = _isin_ciz(img, (x, yy - r * 0.15), uc, (60, 40, 230), 22)
                _kivilcim(img, uc, (t * 7) % 0.3, int(t * 100), (60, 120, 255), 12, 420)
            elif g_["tur"] == "yercekimi":     # yerçekimi döndü: arenada o yöne akan mor ok şeritleri, ustanın etrafında halka
                from .arena import AX0 as _ax0, AY0 as _ay0, AS as _as
                yx_, yy_ = g_["yon"]
                kat = img.copy()
                for j_ in range(5):
                    for q_ in range(4):
                        u_ = ((t - g_["t0"]) * 1.6 + q_ / 4) % 1.0
                        if yx_ == 0:
                            px_ = _ax0 + (j_ + 0.5) * _as / 5
                            py_ = _ay0 + (u_ if yy_ > 0 else 1 - u_) * _as
                        else:
                            py_ = _ay0 + (j_ + 0.5) * _as / 5
                            px_ = _ax0 + (u_ if yx_ > 0 else 1 - u_) * _as
                        uc_ = (int(px_ + yx_ * 40), int(py_ + yy_ * 40))
                        sol_ = (int(px_ - yy_ * 26), int(py_ + yx_ * 26))
                        sag_ = (int(px_ + yy_ * 26), int(py_ - yx_ * 26))
                        cv2.fillPoly(kat, [np.array([uc_, sol_, sag_], np.int32)], (220, 90, 170), LA)
                img = cv2.addWeighted(kat, 0.35, img, 0.65, 0)
                img = _halka(img, (x, yy), r + 22 + 6 * math.sin(t * 10), (230, 110, 190), 5, 0.8)
            elif g_["tur"] == "ufle":     # rüzgâr devi üflüyor: önüne açılan koni boyunca akan beyaz rüzgâr çizgileri
                yx_, yy_ = g_["yon"]
                a0_ = math.atan2(yy_, yx_)
                kat = img.copy()
                for j_ in range(14):
                    aa = a0_ + ((j_ * 0.37) % 1.0 - 0.5) * 2 * g_["aci"] * 0.9
                    u_ = (t * 2.2 + j_ * 0.13) % 1.0
                    r0 = r + 20 + u_ * (g_["menzil"] - r)
                    p0 = (int(x + math.cos(aa) * r0), int(yy + math.sin(aa) * r0))
                    p1 = (int(x + math.cos(aa) * (r0 + 90)), int(yy + math.sin(aa) * (r0 + 90)))
                    cv2.line(kat, p0, p1, (170, 130, 90), 10, LA)
                    cv2.line(kat, p0, p1, (255, 235, 200), 5, LA)
                    cv2.ellipse(kat, p1, (12, 12), math.degrees(aa), -90, 160, (170, 130, 90), 3, LA)
                img = cv2.addWeighted(kat, 0.75, img, 0.25, 0)
                for s_ in (-1, 1):                                    # şişmiş yanaklar
                    cv2.circle(img, (x + s_ * int(r * 0.55), yy + int(r * 0.2)), int(r * 0.28), (170, 170, 240), -1, LA)
            elif g_["tur"] == "piruet":     # balerin piruet: belde açılmış pembe tütü, etrafında dönen zarif çizgiler ve yıldızlar
                cv2.ellipse(img, (x, yy + int(r * 0.9)), (int(r * 1.35), int(r * 0.32)), 0, 0, 360, (200, 170, 245), -1, LA)
                for q_ in range(10):
                    a_ = g_["aci"] * 0.2 + q_ * 0.628
                    cv2.line(img, (x, yy + int(r * 0.9)), (int(x + math.cos(a_) * r * 1.3), int(yy + r * 0.9 + math.sin(a_) * r * 0.3)),
                             (170, 130, 230), 2, LA)
                cv2.ellipse(img, (x, yy + int(r * 0.9)), (int(r * 1.35), int(r * 0.32)), 0, 0, 360, (150, 110, 210), 3, LA)
                for q_ in range(3):
                    a_ = g_["aci"] + q_ * 2.094
                    cv2.ellipse(img, (x, yy), (r + 30, int((r + 30) * 0.6)), 0, math.degrees(a_), math.degrees(a_) + 50, (230, 200, 255), 4, LA)
                    sx_, sy_ = int(x + math.cos(a_) * (r + 30)), int(yy + math.sin(a_) * (r + 30) * 0.6)
                    cv2.drawMarker(img, (sx_, sy_), (180, 255, 255), cv2.MARKER_STAR, 16, 2, LA)
            elif g_["tur"] == "sakiz_balon":     # ağzında şişip patlayan pembe sakız balonu
                u_ = g_["u"]
                if u_ < 0.85:
                    rb = int(r * 0.15 + r * 0.6 * (u_ / 0.85))
                    kat = img.copy()
                    cv2.circle(kat, (x, yy + int(r * 0.45)), rb, (200, 150, 250), -1, LA)
                    img = cv2.addWeighted(kat, 0.8, img, 0.2, 0)
                    cv2.circle(img, (x, yy + int(r * 0.45)), rb, (150, 90, 210), 3, LA)
                    cv2.ellipse(img, (x - rb // 3, yy + int(r * 0.45) - rb // 3), (max(2, rb // 5), max(1, rb // 8)), -30, 0, 360, (250, 240, 255), -1, LA)
            elif g_["tur"] == "yoyo":      # yoyo: topun ağzından uzanan ip, ucunda dönen iki kapaklı yoyo
                px_, py_ = int(g_["p"][0]), int(g_["p"][1])
                cv2.line(img, (x, yy), (px_, py_), (40, 40, 40), 4, LA)
                cv2.line(img, (x, yy), (px_, py_), (235, 235, 240), 2, LA)
                cv2.circle(img, (px_, py_), 26, (25, 25, 30), -1, LA)
                cv2.circle(img, (px_, py_), 23, tuple(int(v) for v in k["renk"]), -1, LA)
                for j_ in range(3):
                    a_ = g_["aci"] + j_ * 2.094
                    cv2.line(img, (px_, py_), (int(px_ + math.cos(a_) * 20), int(py_ + math.sin(a_) * 20)), (255, 255, 255), 3, LA)
                cv2.circle(img, (px_, py_), 6, (40, 40, 45), -1, LA)
            elif g_["tur"] == "topac":     # topaç: topun üstünde dönen renkli sarmal çizgiler, hızlandıkça bulanık halka + toz
                sp_ = g_["spin"]
                for j_ in range(4):
                    a_ = g_["aci"] + j_ * math.pi / 2
                    ren_ = [(60, 60, 230), (60, 200, 250), (80, 200, 80), (230, 120, 60)][j_]
                    cv2.ellipse(img, (x, yy), (int(r * 0.8), int(r * 0.8)), math.degrees(a_), 0, 55, ren_, max(3, int(r * 0.16)), LA)
                cv2.circle(img, (x, yy), max(4, int(r * 0.14)), (40, 40, 45), -1, LA)
                if sp_ > 0.4:
                    img = _halka(img, (x, yy), r + 8, (255, 255, 255), 4, 0.6 * (sp_ - 0.4))
                    for j_ in range(3):
                        a_ = -g_["aci"] * 0.5 + j_ * 2.1
                        q_ = (int(x + math.cos(a_) * (r + 18)), int(yy + r * 0.8 + math.sin(a_) * 8))
                        cv2.circle(img, q_, int(4 + 6 * sp_), (190, 200, 210), -1, LA)
            elif g_["tur"] == "kabuk":     # kabuğuna çekildi: yeşil kaplumbağa kabuğu desenli, dönen top + hız çizgileri
                cv2.circle(img, (x, yy), r + 4, (40, 110, 60), -1, LA)
                for j in range(6):
                    a_ = g_["aci"] + j * math.pi / 3
                    px_, py_ = x + math.cos(a_) * r * 0.62, yy + math.sin(a_) * r * 0.62
                    pts_ = np.array([(px_ + math.cos(a_ + q * math.pi / 3) * r * 0.3, py_ + math.sin(a_ + q * math.pi / 3) * r * 0.3)
                                     for q in range(6)], np.int32)
                    cv2.fillPoly(img, [pts_], (70, 160, 100), LA)
                    cv2.polylines(img, [pts_], True, (30, 70, 40), 3, LA)
                cen = np.array([(x + math.cos(g_["aci"] + q * math.pi / 3) * r * 0.32, yy + math.sin(g_["aci"] + q * math.pi / 3) * r * 0.32)
                                for q in range(6)], np.int32)
                cv2.fillPoly(img, [cen], (90, 180, 120), LA)
                cv2.polylines(img, [cen], True, (30, 70, 40), 3, LA)
                cv2.circle(img, (x, yy), r + 4, (25, 60, 35), 4, LA)
            elif g_["tur"] == "meditasyon":     # yoga: altında mor mat, dışa yayılan yumuşak lavanta halkaları
                cv2.ellipse(img, (x, yy + int(r * 0.85)), (int(r * 1.5), int(r * 0.42)), 0, 0, 360, (170, 90, 150), -1, LA)
                for j in range(3):
                    u_ = (g_["u"] + j / 3) % 1.0
                    img = _halka(img, (x, yy), r + 10 + u_ * (g_["menzil"] - r), (235, 190, 215), 6, 0.65 * (1 - u_))
            elif g_["tur"] == "hucum":     # güç topluyor: içe çekilen parlak halkalar + titreme
                u = g_.get("u", 0)
                c = tuple(int(v) for v in _acik(tuple(int(v) for v in k["renk"]), 0.4))
                for j in range(3):
                    rr = r + 60 * (1 - ((u * 2 + j / 3) % 1))
                    img = _halka(img, (x, yy), rr, c, 5, 0.7)
                img = _halka(img, (x, yy), r + 8, (255, 255, 255), -1, 0.25 * u)
            elif g_["tur"] == "muhur":     # el mühürü: dönen duman halkaları + "puf" bulutları
                u = g_.get("u", 0)
                c = tuple(int(v) for v in _acik(tuple(int(v) for v in k["renk"]), 0.5))
                for j in range(6):
                    aci = t * 5 + j * 1.047
                    q = (int(x + math.cos(aci) * (r + 30)), int(yy + math.sin(aci) * (r + 30)))
                    img = _halka(img, q, 16 + 18 * u, (235, 235, 235), -1, 0.55)
                img = _halka(img, (x, yy), r + 20 + 40 * u, c, 6, 0.8)
            elif g_["tur"] == "zincir":    # kor bıçaklar: zincir + yanan bıçak uçları, arkada alev izi
                for uc in g_["uclar"]:
                    ux, uy = int(uc[0]), int(uc[1])
                    n_ = 9
                    for j in range(n_):                                # zincir halkaları
                        q = (x + (ux - x) * (j + 0.5) / n_, yy + (uy - yy) * (j + 0.5) / n_)
                        cv2.ellipse(img, (int(q[0]), int(q[1])), (12, 7), math.degrees(math.atan2(uy - yy, ux - x)) + 90 * (j % 2),
                                    0, 360, (60, 70, 80), 5, LA)
                    img = _halka(img, (ux, uy), 60, (40, 120, 255), -1, 0.4)
                    a_ = math.atan2(uy - yy, ux - x)
                    dk = (math.cos(a_ + 1.57), math.sin(a_ + 1.57))
                    bic = np.array([(ux + math.cos(a_) * 80, uy + math.sin(a_) * 80), (ux + dk[0] * 22, uy + dk[1] * 22),
                                    (ux - math.cos(a_) * 18, uy - math.sin(a_) * 18), (ux - dk[0] * 22, uy - dk[1] * 22)], np.int32)
                    cv2.fillPoly(img, [bic], (60, 160, 255), LA)
                    cv2.polylines(img, [bic], True, (20, 40, 120), 4, LA)
                    _kivilcim(img, (ux, uy), (t * 5) % 0.3, int(t * 90) + ux, (60, 170, 255), 6, 260)
            elif g_["tur"] == "balta":     # buz baltası: dönerek uçar, saplanınca etrafı buz tutar
                bx, by = int(g_["p"][0]), int(g_["p"][1])
                capa_ = g_.get("sekil") == "capa"
                if capa_:                                      # çapa: zincirle bağlı, saplandığı yer ağırlaşır (gri halka)
                    cv2.line(img, (x, yy), (bx, by), (40, 40, 40), 8, LA)
                    cv2.line(img, (x, yy), (bx, by), (150, 150, 160), 3, LA)
                    if g_["faz"] == "sapli":
                        img = _halka(img, (bx, by), g_["r"], (120, 110, 100), -1, 0.25)
                    _capa_ciz(img, bx, by, 0.0 if g_["faz"] == "sapli" else g_["a"])
                elif g_["faz"] == "sapli":
                    img = _halka(img, (bx, by), g_["r"], (255, 230, 190), -1, 0.28)
                    img = _halka(img, (bx, by), g_["r"], (255, 245, 220), 4, 0.7)
                    for j in range(6):
                        a_ = j * 1.047 + 0.3
                        cv2.line(img, (bx, by), (bx + int(math.cos(a_) * g_["r"] * 0.8), by + int(math.sin(a_) * g_["r"] * 0.8)),
                                 (255, 250, 235), 2, LA)
                if not capa_ and g_["faz"] != "sapli":
                    cv2.line(img, (x, yy), (bx, by), (255, 240, 200), 1, LA) if g_["faz"] == "don" else None
                if not capa_:
                    _balta_ciz(img, bx, by, 0.0 if g_["faz"] == "sapli" else g_["a"], 1.6)
            elif g_["tur"] == "ofke":      # KOR HALİ: alev halesi; sonunda 360 derece savuruş halkası
                zincir_ = g_.get("stil") == "zincir"
                for j in range(3):
                    hc = (120 + j * 30, 140 + j * 30, 90) if zincir_ else (30, 90 + j * 50, 255)
                    img = _halka(img, (x, yy), r + 14 + j * 10 + 5 * math.sin(t * 22 + j), hc, 5, 0.55)
                if g_["faz"] == "don":
                    kil_a = g_["u"] * 2 * math.pi * 1.25
                else:
                    hx_ = (o_["p"][0] - x, o_["p"][1] - yy) if o_ is not None else (1.0, 0.0)
                    kil_a = math.atan2(hx_[1], hx_[0]) + math.sin(t * 24) * 0.9
                if zincir_:                                    # zincir fırtınası: dönen iki zincir, uçlarında kanca
                    for k_ in (0.0, math.pi):
                        ua = kil_a + k_
                        ux, uy = int(x + math.cos(ua) * r * 3.0), int(yy + math.sin(ua) * r * 3.0)
                        cv2.line(img, (x, yy), (ux, uy), (30, 30, 30), 12, LA)
                        cv2.line(img, (x, yy), (ux, uy), (170, 180, 190), 5, LA)
                        cv2.circle(img, (ux, uy), 16, (200, 210, 220), -1, LA)
                        cv2.circle(img, (ux, uy), 16, (60, 60, 70), 4, LA)
                else:
                    _kor_kilic_ciz(img, x, yy, kil_a, r)
                if g_["faz"] == "don":
                    u = g_["u"]
                    rr = int(60 + 230 * u)
                    for j in range(4):
                        a0 = math.degrees(t * 30) + j * 90
                        cv2.ellipse(img, (x, yy), (rr, rr), 0, a0, a0 + 70, (170, 190, 120) if zincir_ else (40, 150, 255), 10, LA)
                    img = _halka(img, (x, yy), rr, (200, 220, 160) if zincir_ else (80, 200, 255), 4, 0.8 * (1 - u))
            elif g_["tur"] == "disko":     # disko topu: dönen renkli ışık hüzmeleri
                renk_ = [(60, 60, 255), (60, 220, 255), (80, 230, 80), (240, 120, 60), (230, 80, 220), (255, 255, 255)]
                for j_ in range(g_["adet"]):
                    a_ = g_["aci"] + j_ * 2 * math.pi / g_["adet"]
                    uc_ = (x + math.cos(a_) * g_["boy"], yy + math.sin(a_) * g_["boy"])
                    img = _isin_ciz(img, (x, yy), uc_, renk_[(j_ + int(t * 4)) % len(renk_)], 14, 0.8)
            elif g_["tur"] == "patates":   # sıcak patates: taşıyanın tepesinde tıkırdayan bomba, kalan saniye
                j_ = g_.get("j", 0)
                if j_ < len(kare["f"]):
                    q = kare["f"][j_]["p"]
                    qx, qy = int(q[0]), int(q[1] - kare["f"][j_]["r"] - 70)
                    hz = 6 + 14 * max(0.0, 1 - g_["kalan"] / 3.0)
                    sis = 1.0 + 0.12 * abs(math.sin(t * hz))
                    rb = int(36 * sis)
                    cv2.circle(img, (qx, qy), rb + 3, (20, 20, 20), -1, LA)
                    cv2.circle(img, (qx, qy), rb, (50, 50, 60), -1, LA)
                    cv2.circle(img, (qx - rb // 3, qy - rb // 3), max(2, rb // 4), (200, 200, 210), -1, LA)
                    cv2.line(img, (qx + rb // 2, qy - rb + 4), (qx + rb, qy - rb - 14), (110, 160, 200), 4, LA)
                    if int(t * hz) % 2:
                        cv2.circle(img, (qx + rb, qy - rb - 16), 7, (60, 200, 255), -1, LA)
                    koy(img, yazi(str(max(0, math.ceil(g_["kalan"]))), 30, (60, 60, 255) if g_["kalan"] < 1.5 else (255, 255, 255), 4),
                        qx, qy)
            elif g_["tur"] == "kukla":     # kuklacı: yukarı kalkmış elinden rakibe uzanan ince ipler + tahta haç
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                ux, uy = x, yy - 95
                cv2.line(img, (ux - 34, uy), (ux + 34, uy), (40, 70, 110), 9, LA)
                cv2.line(img, (ux, uy - 22), (ux, uy + 22), (40, 70, 110), 9, LA)
                for (dx_, dy_), (ex_, ey_) in zip(((-34, 0), (34, 0), (0, 22)), ((-26, -20), (26, -20), (0, -34))):
                    cv2.line(img, (ux + dx_, uy + dy_), (hx + ex_, hy + ey_), (60, 60, 70), 5, LA)
                    cv2.line(img, (ux + dx_, uy + dy_), (hx + ex_, hy + ey_), (240, 240, 245), 3, LA)
            elif g_["tur"] == "tasma" and k.get("id") == "dogwalker":    # köpek gezdirici: kırmızı uzun tasma ipi
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                ort = ((x + hx) // 2, (yy + hy) // 2 + 18)
                cv2.polylines(img, [np.array([(x, yy), ort, (hx, hy)], np.int32)], False, (20, 20, 30), 7, LA)
                cv2.polylines(img, [np.array([(x, yy), ort, (hx, hy)], np.int32)], False, (50, 50, 220), 4, LA)
                cv2.ellipse(img, (hx, hy), (34, 34), 0, 0, 360, (50, 50, 220), 5, LA)        # boyun tasması
                cv2.circle(img, (hx, hy + 34), 6, (60, 200, 240), -1, LA)                      # künye
            elif g_["tur"] == "tasma":     # zincir: halka halka, gerildikçe kızaran
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                uz_ = max(1.0, math.hypot(hx - x, hy - yy))
                adet = max(2, int(uz_ / 26))
                for j_ in range(adet + 1):
                    u_ = j_ / adet
                    cx_, cy_ = int(x + (hx - x) * u_), int(yy + (hy - yy) * u_)
                    a_ = math.degrees(math.atan2(hy - yy, hx - x)) + (90 if j_ % 2 else 0)
                    cv2.ellipse(img, (cx_, cy_), (13, 8), a_, 0, 360, (40, 40, 45), 7, LA)
                    cv2.ellipse(img, (cx_, cy_), (13, 8), a_, 0, 360, (175, 180, 190), 3, LA)
                cv2.circle(img, (hx, hy), 18, (40, 40, 45), 5, LA)
            elif g_["tur"] == "kanca" and k.get("id") == "tailor":     # terzi: kırmızı iplik, ucunda iğne
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                cv2.line(img, (x, yy), (hx, hy), (60, 40, 200), 6, LA)
                a_ = math.atan2(hy - yy, hx - x)
                ux, uy = int(hx + math.cos(a_) * 44), int(hy + math.sin(a_) * 44)
                cv2.line(img, (hx, hy), (ux, uy), (30, 30, 30), 12, LA)
                cv2.line(img, (hx, hy), (ux, uy), (215, 220, 225), 6, LA)
            elif g_["tur"] == "hortum":        # kum hortumu: yerde dönen toz halkası, yukarı genişleyen spiral huni, savrulan kum taneleri
                px_, py_, R_ = int(g_["P"][0]), int(g_["P"][1]), int(g_["R"])
                sol_ = min(1.0, float(g_["kalan"]) / 0.4)
                img = _halka(img, (px_, py_), R_, (110, 170, 210), -1, 0.22 * sol_)
                for q_ in range(9):
                    yk_ = q_ / 8
                    gen_ = int((R_ * 0.35 + R_ * 0.75 * yk_) * sol_) + 1
                    cy_ = py_ - int(260 * yk_)
                    a0_ = (t * 600 + q_ * 40) % 360
                    cv2.ellipse(img, (px_ + int(12 * math.sin(t * 3 + yk_ * 4)), cy_), (gen_, max(2, gen_ // 4)), 0, a0_, a0_ + 260,
                                (70, 130, 185), 9, LA)
                for q_ in range(10):
                    a_ = t * 8 + q_ * 0.63
                    rr_ = R_ * (0.4 + 0.6 * ((q_ * 0.37 + t) % 1.0))
                    cv2.circle(img, (int(px_ + math.cos(a_) * rr_), int(py_ - 80 * ((q_ * 0.21 + t * 0.7) % 1.0) + math.sin(a_) * rr_ * 0.4)), 4,
                               (90, 150, 200), -1, LA)
            elif g_["tur"] == "saat":          # dev duvar saati: krem kadran, 12 çentik, dönen yelkovan ve akrep, kalan süre halkası
                px_, py_, R_ = int(g_["P"][0]), int(g_["P"][1]), int(g_["r"])
                oran_ = float(g_["oran"])
                img = _halka(img, (px_, py_), R_, (200, 235, 245), -1, 0.30)
                img = _halka(img, (px_, py_), R_, (40, 90, 140), 8, 0.85)
                cv2.ellipse(img, (px_, py_), (R_ - 14, R_ - 14), -90, 0, 360 * oran_, (60, 170, 230), 6, LA)
                for q_ in range(12):
                    a_ = q_ * math.pi / 6
                    i1, i2 = R_ - 22, R_ - (40 if q_ % 3 == 0 else 32)
                    cv2.line(img, (px_ + int(math.cos(a_) * i1), py_ + int(math.sin(a_) * i1)),
                             (px_ + int(math.cos(a_) * i2), py_ + int(math.sin(a_) * i2)), (40, 60, 80), 6 if q_ % 3 == 0 else 3, LA)
                ay_ = -math.pi / 2 + oran_ * 2 * math.pi
                yl_ = -math.pi / 2 + t * 6.0
                cv2.line(img, (px_, py_), (px_ + int(math.cos(ay_) * R_ * 0.45), py_ + int(math.sin(ay_) * R_ * 0.45)), (30, 40, 60), 10, LA)
                cv2.line(img, (px_, py_), (px_ + int(math.cos(yl_) * R_ * 0.72), py_ + int(math.sin(yl_) * R_ * 0.72)), (50, 60, 200), 5, LA)
                cv2.circle(img, (px_, py_), 10, (40, 160, 220), -1, LA)
            elif g_["tur"] == "kutup":         # manyetik alan: kutba göre mavi (içe akan) ya da kırmızı (dışa akan) dalgalı halkalar
                R_ = int(g_["R"])
                it_ = int(g_["faz"]) == 1
                rn_ = (70, 70, 235) if it_ else (235, 150, 60)
                sol_ = min(1.0, float(g_["kalan"]) / 0.4)
                img = _halka(img, (int(x), int(yy)), R_, rn_, -1, 0.10 * sol_)
                img = _halka(img, (int(x), int(yy)), R_, rn_, 4, 0.7 * sol_)
                for q_ in range(3):
                    f_ = (t * 1.4 + q_ / 3) % 1.0
                    rr_ = int(R_ * (f_ if it_ else 1 - f_))
                    if rr_ > r + 6:
                        img = _halka(img, (int(x), int(yy)), rr_, rn_, 3, 0.6 * sol_ * (1 - abs(f_ - 0.5)))
                for q_ in range(8):
                    a_ = q_ * math.pi / 4 + t * 0.8
                    b1, b2 = (R_ - 40, R_ - 10) if not it_ else (R_ - 10, R_ - 40)
                    p1 = (int(x + math.cos(a_) * b1), int(yy + math.sin(a_) * b1))
                    p2 = (int(x + math.cos(a_) * b2), int(yy + math.sin(a_) * b2))
                    cv2.arrowedLine(img, p2, p1, rn_, 4, LA, tipLength=0.5)
            elif g_["tur"] == "kure":          # kar küresi: cam kubbe, parlama yayı, içeride lapa lapa kar; kardan adam anı
                kal_ = float(g_["kalan"])
                if kal_ > 0:
                    px_, py_, R_ = int(g_["P"][0]), int(g_["P"][1]), int(g_["R"])
                    sol_ = min(1.0, kal_ / 0.4)
                    img = _halka(img, (px_, py_), R_, (250, 235, 215), -1, 0.22 * sol_)
                    img = _halka(img, (px_, py_), R_, (250, 220, 190), 6, 0.9 * sol_)
                    cv2.ellipse(img, (px_, py_), (R_ - 24, R_ - 24), 0, 200, 250, (255, 255, 255), 8, LA)
                    for q_ in range(26):
                        sx_ = ((q_ * 0.61803) % 1.0) * 2 - 1
                        sy_ = ((q_ * 0.377 + t * (0.25 + (q_ % 4) * 0.06)) % 1.0) * 2 - 1
                        if sx_ * sx_ + sy_ * sy_ < 0.85:
                            cv2.circle(img, (px_ + int(sx_ * R_ + 6 * math.sin(t * 2 + q_)), py_ + int(sy_ * R_)), 6 + q_ % 3, (255, 255, 255), -1, LA)
                    for k_ in range(int(g_["kat"])):                        # biriken kar katları: rakibin üstünde beyaz yaylar
                        ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                        cv2.ellipse(img, (ox_, oy_ - or_ + 6 - k_ * 10), (int(or_ * 0.8), 14), 0, 180, 360, (255, 255, 255), -1, LA)
                if float(g_["kardan"]) > 0:                                  # kardan adam: rakibin üstüne iki kar topu, havuç burun, dal kollar
                    ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                    cv2.circle(img, (ox_, oy_ + 8), or_ + 10, (40, 40, 50), -1, LA)
                    cv2.circle(img, (ox_, oy_ + 8), or_ + 6, (255, 255, 255), -1, LA)
                    cv2.circle(img, (ox_, oy_ - or_), int(or_ * 0.7) + 4, (40, 40, 50), -1, LA)
                    cv2.circle(img, (ox_, oy_ - or_), int(or_ * 0.7), (255, 255, 255), -1, LA)
                    for dx_ in (-10, 10):
                        cv2.circle(img, (ox_ + dx_, oy_ - or_ - 8), 5, (30, 30, 30), -1, LA)
                    cv2.fillPoly(img, [np.array([(ox_, oy_ - or_ + 2), (ox_, oy_ - or_ + 12), (ox_ + 30, oy_ - or_ + 8)], np.int32)], (40, 130, 250), LA)
                    for s_ in (-1, 1):
                        cv2.line(img, (ox_ + s_ * (or_ + 2), oy_ + 2), (ox_ + s_ * (or_ + 40), oy_ - 26), (40, 70, 110), 6, LA)
            elif g_["tur"] == "damga":         # postacı: elde dev pul damgası, rakibin üstünde dolan pul kutucukları, paketlenme anı
                ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                if g_["hamle"]:                                             # koşarken önünde havaya kalkmış damga
                    cv2.rectangle(img, (int(x) - 26, int(yy) - r - 70), (int(x) + 26, int(yy) - r - 40), (40, 50, 160), -1, LA)
                    cv2.line(img, (int(x), int(yy) - r - 70), (int(x), int(yy) - r - 100), (60, 80, 120), 10, LA)
                    cv2.circle(img, (int(x), int(yy) - r - 104), 12, (60, 80, 120), -1, LA)
                for q_ in range(3):                                         # üç pul yeri
                    px_ = ox_ - 34 + q_ * 34
                    py_ = oy_ - or_ - 34
                    dolu_ = q_ < int(g_["pul"])
                    cv2.rectangle(img, (px_ - 13, py_ - 16), (px_ + 13, py_ + 16), (255, 255, 255) if dolu_ else (200, 200, 200), -1, LA)
                    cv2.rectangle(img, (px_ - 13, py_ - 16), (px_ + 13, py_ + 16), (40, 50, 160) if dolu_ else (150, 150, 150), 3, LA)
                    if dolu_:
                        cv2.circle(img, (px_, py_), 7, (40, 50, 200), -1, LA)
                pk_ = float(g_["paket"])
                if pk_ > 0:                                                 # rakip karton kutuda: bant, "FRAGILE" yerine ok işareti
                    s_ = or_ + 14
                    cv2.rectangle(img, (ox_ - s_, oy_ - s_), (ox_ + s_, oy_ + s_), (70, 140, 200), -1, LA)
                    cv2.rectangle(img, (ox_ - s_, oy_ - s_), (ox_ + s_, oy_ + s_), (40, 80, 120), 5, LA)
                    cv2.line(img, (ox_ - s_, oy_), (ox_ + s_, oy_), (150, 210, 240), 14, LA)
                    cv2.arrowedLine(img, (ox_ + s_ // 2, oy_ + s_ - 10), (ox_ + s_ // 2, oy_ + 18), (40, 60, 90), 5, LA, tipLength=0.4)
                    if pk_ > 0.6:                                           # eski yerinde hızla uçan zarf izi
                        ax_, ay_ = int(g_["A"][0]), int(g_["A"][1])
                        cv2.rectangle(img, (ax_ - 30, ay_ - 20), (ax_ + 30, ay_ + 20), (250, 250, 250), -1, LA)
                        cv2.line(img, (ax_ - 30, ay_ - 20), (ax_, ay_ + 4), (120, 120, 120), 3, LA)
                        cv2.line(img, (ax_ + 30, ay_ - 20), (ax_, ay_ + 4), (120, 120, 120), 3, LA)
            elif g_["tur"] == "l_atla":        # at şövalyesi: L biçimli kesik iz, iniş karesinde satranç tahtası deseni
                gec_ = t - float(g_["t0"])
                sure_ = float(g_["sure"])
                if 0 <= gec_ < sure_ + 0.3:
                    sol_ = 1.0 if gec_ < sure_ else max(0.0, 1 - (gec_ - sure_) / 0.3)
                    A_, B_, C_ = (np.array(g_[k], float) for k in ("A", "B", "C"))
                    bx_, by_ = int(B_[0]), int(B_[1])
                    for q_ in range(4 if gec_ < sure_ else 0):           # iniş karesi: 2x2 siyah-beyaz (inince yalnız çerçeve kalır)
                        ix_, iy_ = q_ % 2, q_ // 2
                        x0_, y0_ = bx_ - 60 + ix_ * 60, by_ - 60 + iy_ * 60
                        rn_ = (240, 240, 240) if (ix_ + iy_) % 2 == 0 else (40, 40, 40)
                        ov_ = img.copy()
                        cv2.rectangle(ov_, (x0_, y0_), (x0_ + 60, y0_ + 60), rn_, -1)
                        img = cv2.addWeighted(ov_, 0.55 * sol_, img, 1 - 0.55 * sol_, 0)
                    cv2.rectangle(img, (bx_ - 60, by_ - 60), (bx_ + 60, by_ + 60), (60, 180, 240), 4, LA)
                    for P0, P1 in ((A_, C_), (C_, B_)):                    # kesik L izi
                        uz_ = float(np.linalg.norm(P1 - P0)) or 1.0
                        for k_ in range(int(uz_ // 34)):
                            a0 = P0 + (P1 - P0) * (k_ * 34 / uz_)
                            a1 = P0 + (P1 - P0) * min(1.0, (k_ * 34 + 18) / uz_)
                            cv2.line(img, (int(a0[0]), int(a0[1])), (int(a1[0]), int(a1[1])), (60, 180, 240), 7, LA)
                    cv2.circle(img, (int(C_[0]), int(C_[1])), 10, (60, 180, 240), -1, LA)
            elif g_["tur"] == "yapboz":        # dört renkli yapboz parçası: kare gövde, dışa çıkıntı ve içe girinti
                renkler_ = ((60, 80, 230), (60, 200, 90), (230, 160, 40), (40, 200, 240))
                for q_, (px_, py_) in enumerate(g_["parca"]):
                    px_, py_ = int(px_), int(py_)
                    s_ = 44
                    rn_ = renkler_[q_ % 4]
                    a_ = q_ * math.pi / 2
                    dis_ = (int(math.cos(a_ + math.pi / 2) * s_), int(math.sin(a_ + math.pi / 2) * s_))   # merkeze bakan yan
                    cv2.rectangle(img, (px_ - s_ - 3, py_ - s_ - 3), (px_ + s_ + 3, py_ + s_ + 3), (30, 30, 40), -1, LA)
                    cv2.rectangle(img, (px_ - s_, py_ - s_), (px_ + s_, py_ + s_), rn_, -1, LA)
                    cv2.circle(img, (px_ + dis_[0], py_ + dis_[1]), 19, (30, 30, 40), -1, LA)            # çıkıntı (merkeze doğru)
                    cv2.circle(img, (px_ + dis_[0], py_ + dis_[1]), 16, rn_, -1, LA)
                    yan_ = (int(math.cos(a_) * s_), int(math.sin(a_) * s_))
                    cv2.circle(img, (px_ + yan_[0], py_ + yan_[1]), 12, (30, 30, 40), -1, LA)            # girinti
                    cv2.circle(img, (px_ + yan_[0], py_ + yan_[1]), 9, (200, 215, 225), -1, LA)
                    cv2.line(img, (px_ - s_ + 8, py_ - s_ + 10), (px_ - 6, py_ - s_ + 10), _acik(rn_, 0.5), 4, LA)
            elif g_["tur"] == "fanus":         # cam fanus: renk renk parlayan şeffaf küre, parlama yayları, yıprandıkça çatlaklar
                u_ = float(g_["u"])
                R_ = int((r + 52) * max(0.15, u_))
                can_ = float(g_["can"])
                img = _halka(img, (int(x), int(yy)), R_, (245, 225, 170), -1, 0.30)
                img = _halka(img, (int(x), int(yy)), R_, (90, 70, 40), 11, 0.55)
                img = _halka(img, (int(x), int(yy)), R_, (255, 240, 200), 6, 0.95)
                cv2.ellipse(img, (int(x), int(yy)), (R_ - 14, R_ - 14), 0, 205, 255, (255, 255, 255), 7, LA)
                cv2.ellipse(img, (int(x), int(yy)), (R_ - 14, R_ - 14), 0, 25, 45, (200, 240, 255), 5, LA)
                if u_ < 1.0:                                                # üfleme borusu
                    cv2.line(img, (int(x) + r - 10, int(yy) + 10), (int(x) + r + 50, int(yy) + 40), (60, 90, 120), 9, LA)
                for q_ in range(int((1 - can_) * 6 + 0.5)):                # çatlaklar
                    a_ = q_ * 1.7 + 0.4
                    p1 = (int(x + math.cos(a_) * R_), int(yy + math.sin(a_) * R_))
                    p2 = (int(x + math.cos(a_ + 0.15) * (R_ - 30)), int(yy + math.sin(a_ + 0.15) * (R_ - 30)))
                    p3 = (int(x + math.cos(a_ - 0.1) * (R_ - 50)), int(yy + math.sin(a_ - 0.1) * (R_ - 50)))
                    cv2.polylines(img, [np.array([p1, p2, p3], np.int32)], False, (255, 255, 255), 3, LA)
            elif g_["tur"] == "balon_bag":     # balonlar dövüşçülerin üstüne ayrı geçişte çizilir (_balon_ciz)
                pass
            elif g_["tur"] == "isteka":        # bilardo: rakibe uzanan kesik nişan çizgisi, arkada geri çekilen ahşap isteka
                yx_, yy_ = float(g_["Y"][0]), float(g_["Y"][1])
                u_ = float(g_["u"])
                if not g_["atis"]:
                    hx_, hy_ = g_["H"]
                    uz_ = math.hypot(hx_ - x, hy_ - yy)
                    for k_ in range(int(uz_ // 40)):
                        a0 = (int(x + yx_ * (r + 10 + k_ * 40)), int(yy + yy_ * (r + 10 + k_ * 40)))
                        a1 = (int(x + yx_ * (r + 30 + k_ * 40)), int(yy + yy_ * (r + 30 + k_ * 40)))
                        cv2.line(img, a0, a1, (255, 255, 255), 4, LA)
                    cv2.circle(img, (int(hx_), int(hy_)), 22, (255, 255, 255), 3, LA)
                    geri_ = r + 20 + int(70 * u_)
                else:
                    geri_ = r + 6
                boy_ = 330.0                                                # isteka arena duvarını geçmesin
                for c_, p_, lo_, hi_ in ((-yx_, x, AX0, AX0 + AS), (-yy_, yy, AY0, AY0 + AS)):
                    if c_ > 1e-6:
                        boy_ = min(boy_, (hi_ - 8 - p_) / c_ - geri_)
                    elif c_ < -1e-6:
                        boy_ = min(boy_, (lo_ + 8 - p_) / c_ - geri_)
                if boy_ < 50:                                               # duvara dayalıyken isteka çizilmez
                    continue
                b0 = (int(x - yx_ * geri_), int(yy - yy_ * geri_))
                b1 = (int(x - yx_ * (geri_ + boy_)), int(yy - yy_ * (geri_ + boy_)))
                cv2.line(img, b0, b1, (25, 30, 40), 20, LA)
                cv2.line(img, b0, b1, (70, 140, 200), 14, LA)
                ort_ = (int(x - yx_ * (geri_ + boy_ * 0.58)), int(yy - yy_ * (geri_ + boy_ * 0.58)))
                cv2.line(img, ort_, b1, (40, 70, 120), 16, LA)                                   # kabza
                cv2.line(img, b0, (int(x - yx_ * (geri_ + 14)), int(yy - yy_ * (geri_ + 14))), (240, 240, 240), 14, LA)   # beyaz uç
                cv2.line(img, b0, (int(x - yx_ * (geri_ + 5)), int(yy - yy_ * (geri_ + 5))), (200, 120, 60), 14, LA)     # tebeşir
            elif g_["tur"] == "sorf":          # sörf: altında tahta, arkasında kıvrılan mavi dalga, önünde beyaz köpük
                yx_, yy_ = float(g_["Y"][0]), float(g_["Y"][1])
                nx_, ny_ = -yy_, yx_
                for q_ in range(5):                                         # arkada kıvrılan dalga katmanları
                    g2_ = r + 30 + q_ * 32
                    cx_, cy_ = int(x - yx_ * g2_), int(yy - yy_ * g2_)
                    gen_ = int(r * 1.7 - q_ * 14)
                    p1 = (int(cx_ + nx_ * gen_), int(cy_ + ny_ * gen_))
                    p2 = (int(cx_ - nx_ * gen_), int(cy_ - ny_ * gen_))
                    cv2.line(img, p1, p2, ((200, 140, 40), (220, 170, 60), (235, 195, 90), (245, 215, 140), (250, 235, 200))[q_], 26 - q_ * 3, LA)
                for q_ in range(7):                                         # önde köpük
                    a_ = (q_ - 3) * 0.32
                    fx_ = x + int((yx_ * math.cos(a_) - yy_ * math.sin(a_)) * (r + 22))
                    fy_ = yy + int((yy_ * math.cos(a_) + yx_ * math.sin(a_)) * (r + 22))
                    cv2.circle(img, (fx_, fy_), 12 + int(4 * math.sin(t * 12 + q_)), (255, 255, 250), -1, LA)
                b1 = (int(x + yx_ * (r + 14)), int(yy + yy_ * (r + 14)))       # sörf tahtası
                b2 = (int(x - yx_ * (r + 14)), int(yy - yy_ * (r + 14)))
                cv2.line(img, b1, b2, (30, 40, 60), 30, LA)
                cv2.line(img, b1, b2, (60, 200, 250), 24, LA)
                cv2.line(img, b1, b2, (60, 60, 230), 5, LA)
            elif g_["tur"] == "fener_kule":    # fener kulesi: kırmızı-beyaz halkalı kule, dönen sarı ışık hüzmesi
                px_, py_ = int(g_["P"][0]), int(g_["P"][1])
                a_, L_ = float(g_["a"]), float(g_["L"])
                sol_ = min(1.0, float(g_["kalan"]) / 0.4)
                def _kes(aa_, LL_):                                         # ışın arena duvarında biter (skor tabelasına taşmasın)
                    cx_, cy_ = math.cos(aa_), math.sin(aa_)
                    m_ = LL_
                    if cx_ > 1e-6:
                        m_ = min(m_, (AX0 + AS - px_) / cx_)
                    elif cx_ < -1e-6:
                        m_ = min(m_, (AX0 - px_) / cx_)
                    if cy_ > 1e-6:
                        m_ = min(m_, (AY0 + AS - py_) / cy_)
                    elif cy_ < -1e-6:
                        m_ = min(m_, (AY0 - py_) / cy_)
                    return (int(px_ + cx_ * m_), int(py_ + cy_ * m_))
                uc1, uc2 = _kes(a_ - 0.13, L_), _kes(a_ + 0.13, L_)
                ov_ = img.copy()
                cv2.fillPoly(ov_, [np.array([(px_, py_), uc1, uc2], np.int32)], (140, 245, 255), LA)
                img = cv2.addWeighted(ov_, 0.42 * sol_, img, 1 - 0.42 * sol_, 0)
                ov_ = img.copy()
                uc3, uc4 = _kes(a_ - 0.05, L_), _kes(a_ + 0.05, L_)
                cv2.fillPoly(ov_, [np.array([(px_, py_), uc3, uc4], np.int32)], (220, 255, 255), LA)
                img = cv2.addWeighted(ov_, 0.5 * sol_, img, 1 - 0.5 * sol_, 0)
                for q_, rr_ in enumerate((58, 46, 34)):                      # kule: iç içe kırmızı-beyaz halkalar
                    cv2.circle(img, (px_, py_), rr_ + 4, (30, 30, 40), -1, LA)
                    cv2.circle(img, (px_, py_), rr_, (50, 50, 220) if q_ % 2 == 0 else (245, 245, 245), -1, LA)
                cv2.circle(img, (px_, py_), 20, (120, 240, 255), -1, LA)        # lamba
                cv2.circle(img, (px_, py_), 20, (30, 30, 40), 3, LA)
            elif g_["tur"] == "surpriz":       # sürpriz kutuları: kurdeleli renkli hediye kutuları; açılınca yaylı kafa, konfeti ya da kömür
                for q_, (px_, py_) in enumerate(g_["kutular"]):
                    px_, py_ = int(px_), int(py_)
                    zip_ = int(4 * abs(math.sin(t * 5 + q_)))
                    rn_ = ((200, 80, 220), (60, 160, 240), (80, 200, 120))[q_ % 3]
                    cv2.rectangle(img, (px_ - 50, py_ - 46 - zip_), (px_ + 50, py_ + 48 - zip_), (30, 30, 40), -1, LA)
                    cv2.rectangle(img, (px_ - 45, py_ - 41 - zip_), (px_ + 45, py_ + 43 - zip_), rn_, -1, LA)
                    cv2.line(img, (px_, py_ - 41 - zip_), (px_, py_ + 43 - zip_), (60, 220, 250), 14, LA)
                    cv2.line(img, (px_ - 45, py_ - zip_), (px_ + 45, py_ - zip_), (60, 220, 250), 14, LA)
                    for s_ in (-1, 1):
                        cv2.ellipse(img, (px_ + s_ * 20, py_ - 52 - zip_), (22, 13), s_ * 25, 0, 360, (60, 220, 250), -1, LA)
                    cv2.putText(img, "?", (px_ + 12, py_ + 36 - zip_), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 3, LA)
                for (px_, py_), yas_, tur_ in g_["acilan"]:
                    px_, py_ = int(px_), int(py_)
                    cv2.rectangle(img, (px_ - 32, py_ - 10), (px_ + 32, py_ + 30), (120, 90, 200), -1, LA)        # açık kutu
                    if tur_ == "yay":                                            # yaylı palyaço kafası
                        boy_ = int(110 * min(1.0, yas_ / 0.15))
                        for z_ in range(6):
                            yy_ = py_ - 10 - z_ * boy_ // 6
                            cv2.line(img, (px_ - 14, yy_), (px_ + 14, yy_ - boy_ // 12), (180, 180, 190), 5, LA)
                        cv2.circle(img, (px_, py_ - 10 - boy_), 26, (250, 245, 240), -1, LA)
                        cv2.circle(img, (px_, py_ - 6 - boy_), 8, (40, 40, 220), -1, LA)
                        cv2.circle(img, (px_ - 9, py_ - 18 - boy_), 4, (30, 30, 30), -1, LA)
                        cv2.circle(img, (px_ + 9, py_ - 18 - boy_), 4, (30, 30, 30), -1, LA)
                    elif tur_ == "konfeti":
                        for z_ in range(18):
                            a_ = z_ * 0.35
                            uz_ = 30 + 160 * yas_
                            cv2.rectangle(img, (int(px_ + math.cos(a_) * uz_), int(py_ - 20 + math.sin(a_) * uz_ * 0.7 - 60 * yas_)),
                                          (int(px_ + math.cos(a_) * uz_) + 10, int(py_ - 20 + math.sin(a_) * uz_ * 0.7 - 60 * yas_) + 6),
                                          ((60, 60, 230), (60, 220, 250), (230, 120, 60), (90, 200, 90))[z_ % 4], -1)
                    else:
                        for z_ in range(5):
                            cv2.circle(img, (px_ - 24 + z_ * 12, py_ - 18 - (z_ % 2) * 8), 11, (35, 35, 40), -1, LA)
            elif g_["tur"] == "tokmak":        # kürsü çemberi: tahta korkuluk dikmeleri, içte hafif kırmızı halı; hakimin üstünde tokmak
                px_, py_, R_ = int(g_["P"][0]), int(g_["P"][1]), int(g_["R"])
                sol_ = min(1.0, float(g_["kalan"]) / 0.3)
                img = _halka(img, (px_, py_), R_, (60, 60, 150), -1, 0.18 * sol_)
                img = _halka(img, (px_, py_), R_, (30, 50, 80), 16, 0.9 * sol_)
                img = _halka(img, (px_, py_), R_, (60, 110, 170), 9, 0.95 * sol_)
                for q_ in range(16):                                        # korkuluk dikmeleri
                    a_ = q_ * math.pi / 8
                    cv2.circle(img, (int(px_ + math.cos(a_) * R_), int(py_ + math.sin(a_) * R_)), 10, (40, 80, 130), -1, LA)
                cv2.ellipse(img, (px_, py_), (R_ - 24, R_ - 24), -90, 0, 360 * (1 - float(g_["u"])), (60, 200, 250), 5, LA)
                vur_ = max(0.0, math.sin(t * 9)) if float(g_["u"]) < 0.12 else 0.0     # hakimin başı üstünde tokmak
                gx_, gy_ = int(x), int(yy - r - 60)
                a_ = -0.6 + 0.9 * vur_
                ux_, uy_ = math.cos(a_), math.sin(a_)
                cv2.line(img, (gx_ - int(ux_ * 10), gy_ - int(uy_ * 10)), (gx_ + int(ux_ * 70), gy_ + int(uy_ * 70)), (40, 80, 130), 10, LA)
                hx_, hy_ = gx_ + int(ux_ * 70), gy_ + int(uy_ * 70)
                cv2.line(img, (hx_ - int(uy_ * 26), hy_ + int(ux_ * 26)), (hx_ + int(uy_ * 26), hy_ - int(ux_ * 26)), (30, 60, 100), 24, LA)
            elif g_["tur"] == "kok":           # kökler: yerde kıvrılan kahverengi iz, yaprakçıklar; sarınca rakibin çevresinde kök halkaları
                iz_ = g_["iz"]
                for q_ in range(1, len(iz_)):
                    a0, a1 = iz_[q_ - 1], iz_[q_]
                    sal_ = int(8 * math.sin(q_ * 0.9))
                    cv2.line(img, (int(a0[0]), int(a0[1]) + sal_), (int(a1[0]), int(a1[1]) - sal_), (30, 50, 70), 16, LA)
                    cv2.line(img, (int(a0[0]), int(a0[1]) + sal_), (int(a1[0]), int(a1[1]) - sal_), (40, 85, 120), 10, LA)
                    if q_ % 4 == 0:
                        cv2.ellipse(img, (int(a1[0]) + 14, int(a1[1]) - 10), (14, 7), 35, 0, 360, (70, 170, 80), -1, LA)
                ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                if g_["bagli"]:
                    pass                                                    # sarılan kökler rakibin üstüne ayrı geçişte çizilir
                else:                                                       # ilerleyen kök ucu: toprak fışkırması
                    for q_ in range(5):
                        cv2.circle(img, (ox_ - 20 + q_ * 10, oy_ - 10 - (q_ % 2) * 12), 8, (40, 80, 110), -1, LA)
            elif g_["tur"] == "ay":            # ay evreleri: yeni ay koyu halka ve yıldızlar, yarım ay yarım parlak hilal, dolunay geniş ışık
                ev_ = int(g_["evre"])
                if ev_ == 0:
                    img = _halka(img, (int(x), int(yy)), r + 30, (40, 20, 30), -1, 0.45)
                    for q_ in range(6):
                        a_ = q_ * 1.05 + t * 0.6
                        cv2.circle(img, (int(x + math.cos(a_) * (r + 44)), int(yy + math.sin(a_) * (r + 44))), 4, (240, 240, 255), -1, LA)
                elif ev_ == 1:
                    cv2.ellipse(img, (int(x), int(yy)), (r + 24, r + 24), -90, 0, 180, (200, 235, 250), 10, LA)
                else:
                    img = _halka(img, (int(x), int(yy)), int(g_["R"]), (200, 235, 250), -1, 0.10)
                    img = _halka(img, (int(x), int(yy)), r + 40, (200, 240, 255), -1, 0.45)
                    img = _halka(img, (int(x), int(yy)), r + 40, (230, 250, 255), 6, 0.9)
                    for q_ in range(10):
                        a_ = q_ * 0.63 - t * 0.8
                        cv2.line(img, (int(x + math.cos(a_) * (r + 50)), int(yy + math.sin(a_) * (r + 50))),
                                 (int(x + math.cos(a_) * (r + 80)), int(yy + math.sin(a_) * (r + 80))), (210, 245, 255), 5, LA)
            elif g_["tur"] == "hap":           # eczacı: başının üstünde yutulan renkli kapsül; yeşil hapta mor uyku tozu bulutu
                if g_.get("P") is not None and float(g_["uyku"]) > 0:
                    px_, py_, R_ = int(g_["P"][0]), int(g_["P"][1]), int(g_["R"])
                    sol_ = min(1.0, float(g_["uyku"]) / 0.4)
                    for q_ in range(7):
                        a_ = q_ * 0.9 + t * 0.7
                        img = _halka(img, (int(px_ + math.cos(a_) * R_ * 0.45), int(py_ + math.sin(a_) * R_ * 0.35)), int(R_ * 0.55),
                                     (200, 150, 190), -1, 0.16 * sol_)
                    for q_ in range(3):
                        yk_ = (t * 0.7 + q_ / 3) % 1.0
                        cv2.putText(img, "z", (px_ - 30 + q_ * 30, py_ - 20 - int(yk_ * 90)), cv2.FONT_HERSHEY_SIMPLEX,
                                    0.9 + q_ * 0.3, (250, 230, 250), 3, LA)
                if int(g_["renk"]) >= 0 and float(g_["son"]) > 0:
                    rn_ = ((60, 60, 230), (230, 140, 50), (80, 200, 90))[int(g_["renk"])]
                    u_ = 1 - float(g_["son"]) / 0.6
                    hx_, hy_ = int(x), int(yy - r - 30 - 50 * (1 - u_))
                    cv2.ellipse(img, (hx_, hy_), (32, 16), 30, 0, 360, (30, 30, 40), -1, LA)
                    cv2.ellipse(img, (hx_, hy_), (28, 12), 30, 90, 270, rn_, -1, LA)
                    cv2.ellipse(img, (hx_, hy_), (28, 12), 30, -90, 90, (245, 245, 245), -1, LA)
            elif g_["tur"] == "kum_saati":     # kum saati: damgalanan yerde dev kum saati (kum üstten alta akar), rakibin ardında kum izi
                ax_, ay_ = int(g_["A"][0]), int(g_["A"][1])
                u_ = float(g_["u"])
                iz_ = g_["iz"]
                for q_ in range(1, len(iz_)):                                # rakibin kaçtığı yol: altın kum noktaları
                    a0 = iz_[q_]
                    cv2.circle(img, (int(a0[0]), int(a0[1])), 6 + (q_ % 2) * 3, (90, 190, 230), -1, LA)
                w_, h_ = 44, 70
                cv2.rectangle(img, (ax_ - w_ - 6, ay_ - h_ - 14), (ax_ + w_ + 6, ay_ - h_ - 2), (40, 70, 110), -1, LA)   # üst kapak
                cv2.rectangle(img, (ax_ - w_ - 6, ay_ + h_ + 2), (ax_ + w_ + 6, ay_ + h_ + 14), (40, 70, 110), -1, LA)   # alt kapak
                cam_ = np.array([(ax_ - w_, ay_ - h_), (ax_ + w_, ay_ - h_), (ax_ + 6, ay_), (ax_ + w_, ay_ + h_), (ax_ - w_, ay_ + h_), (ax_ - 6, ay_)], np.int32)
                cv2.fillPoly(img, [cam_], (245, 235, 215), LA)
                ust_ = int(h_ * (1 - u_))                                      # üst hazne boşalır
                if ust_ > 4:
                    cv2.fillPoly(img, [np.array([(ax_ - int(w_ * ust_ / h_), ay_ - ust_), (ax_ + int(w_ * ust_ / h_), ay_ - ust_), (ax_, ay_)], np.int32)],
                                 (80, 180, 230), LA)
                alt_ = int(h_ * u_)                                           # alt hazne dolar
                if alt_ > 4:
                    cv2.fillPoly(img, [np.array([(ax_ - w_, ay_ + h_), (ax_ + w_, ay_ + h_), (ax_ + int(w_ * (1 - alt_ / h_)) + 4, ay_ + h_ - alt_),
                                                 (ax_ - int(w_ * (1 - alt_ / h_)) - 4, ay_ + h_ - alt_)], np.int32)], (80, 180, 230), LA)
                cv2.line(img, (ax_, ay_), (ax_, ay_ + h_ - alt_), (80, 180, 230), 3, LA)
                cv2.polylines(img, [cam_], True, (40, 70, 110), 4, LA)
            elif g_["tur"] == "kaleydo":       # kaleydoskop: rakibin çevresinde dönen renkli üçgen ayna parçaları, başının üstünde sarmal
                ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                sol_ = min(1.0, float(g_["kalan"]) / 0.3)
                renkler_ = ((230, 80, 200), (60, 200, 250), (80, 220, 120), (250, 160, 60), (90, 90, 240), (240, 240, 80))
                for q_ in range(12):
                    a_ = q_ * math.pi / 6 + t * 2.4
                    R1, R2 = or_ + 30, or_ + 80
                    p1 = (int(ox_ + math.cos(a_) * R1), int(oy_ + math.sin(a_) * R1))
                    p2 = (int(ox_ + math.cos(a_ + 0.26) * R2), int(oy_ + math.sin(a_ + 0.26) * R2))
                    p3 = (int(ox_ + math.cos(a_ - 0.26) * R2), int(oy_ + math.sin(a_ - 0.26) * R2))
                    ov_ = img.copy()
                    cv2.fillPoly(ov_, [np.array([p1, p2, p3], np.int32)], renkler_[q_ % 6], LA)
                    img = cv2.addWeighted(ov_, 0.75 * sol_, img, 1 - 0.75 * sol_, 0)
                    cv2.polylines(img, [np.array([p1, p2, p3], np.int32)], True, (255, 255, 255), 2, LA)
            elif g_["tur"] == "hipnoz":        # hipnoz: hipnozcunun elinden sallanan cep saati, rakibe uzanan sarmal dalgalar
                ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                sal_ = math.sin(t * 6) * 0.6
                ux_, uy_ = int(x + math.sin(sal_) * (r + 70)), int(yy + math.cos(sal_) * (r + 70))
                cv2.line(img, (int(x), int(yy) + r // 2), (ux_, uy_), (60, 170, 220), 4, LA)                       # zincir
                cv2.circle(img, (ux_, uy_), 26, (40, 120, 190), -1, LA)                                              # saat
                cv2.circle(img, (ux_, uy_), 20, (240, 245, 250), -1, LA)
                cv2.line(img, (ux_, uy_), (ux_, uy_ - 13), (30, 30, 30), 3, LA)
                cv2.line(img, (ux_, uy_), (ux_ + 9, uy_), (30, 30, 30), 3, LA)
                for q_ in range(3):                                                                                   # sarmal dalgalar
                    f_ = (t * 1.5 + q_ / 3) % 1.0
                    cx_, cy_ = int(ux_ + (ox_ - ux_) * f_), int(uy_ + (oy_ - uy_) * f_)
                    cv2.circle(img, (cx_, cy_), int(10 + 16 * f_), (200, 90, 200), 3, LA)
            elif g_["tur"] == "matrus":        # matruşka: çevresinde kalan kabuk sayısı kadar boyalı halka; açılınca iki kabuk yarısı fırlar
                kalan_ = int(g_["n"]) - int(g_["kat"])
                for q_ in range(kalan_):
                    cv2.circle(img, (int(x), int(yy)), r + 10 + q_ * 12, (40, 40, 200) if q_ % 2 == 0 else (60, 200, 240), 5, LA)
                ac_ = float(g_["acil"])
                if ac_ > 0:
                    u_ = 1 - ac_ / 0.7
                    for s_ in (-1, 1):
                        cx_, cy_ = int(x + s_ * (r * 0.4 + 260 * u_)), int(yy - 120 * u_ + 200 * u_ * u_)
                        cv2.ellipse(img, (cx_, cy_), (r, int(r * 1.15)), s_ * (30 + 300 * u_), 90 if s_ < 0 else 270, 270 if s_ < 0 else 450,
                                    (30, 30, 40), 10, LA)
                        cv2.ellipse(img, (cx_, cy_), (r - 4, int(r * 1.15) - 4), s_ * (30 + 300 * u_), 90 if s_ < 0 else 270, 270 if s_ < 0 else 450,
                                    (40, 40, 200), -1, LA)
                        cv2.circle(img, (cx_, cy_ - r // 3), r // 4, (60, 200, 240), -1, LA)
            elif g_["tur"] == "isik":          # trafik polisi: başının üstünde üç gözlü lamba; rakibin çevresinde yanan rengin halkası
                ren_ = int(g_["renk"])
                renkler_ = ((80, 200, 60), (40, 200, 250), (50, 50, 230))
                lx_, ly_ = int(x), int(yy - r - 95)
                cv2.line(img, (lx_, ly_ + 60), (lx_, int(yy) - r + 4), (60, 60, 60), 8, LA)
                cv2.rectangle(img, (lx_ - 26, ly_ - 64), (lx_ + 26, ly_ + 64), (30, 30, 35), -1, LA)
                for q_ in range(3):
                    cy_ = ly_ - 40 + q_ * 40
                    yanan_ = (2 - q_) == ren_
                    cv2.circle(img, (lx_, cy_), 16, renkler_[2 - q_] if yanan_ else (70, 70, 75), -1, LA)
                    if yanan_:
                        img = _halka(img, (lx_, cy_), 28, renkler_[2 - q_], -1, 0.35)
                ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                img = _halka(img, (ox_, oy_), or_ + 22, renkler_[ren_], 7, 0.85 if ren_ == 2 else 0.45)
            elif g_["tur"] == "cambaz":        # cambaz ipi: iki uçta direk, hafifçe sarkan çizgili gergin ip
                ax_, ay_ = int(g_["A"][0]), int(g_["A"][1])
                bx_, by_ = int(g_["B"][0]), int(g_["B"][1])
                for px_, py_ in ((ax_, ay_), (bx_, by_)):
                    cv2.circle(img, (px_, py_), 22, (30, 30, 40), -1, LA)
                    cv2.circle(img, (px_, py_), 17, (60, 110, 170), -1, LA)
                dik_ = ax_ == bx_
                pts_ = []
                for q_ in range(31):
                    u_ = q_ / 30
                    sark_ = math.sin(math.pi * u_) * (14 + 6 * math.sin(t * 5))
                    pts_.append((int(ax_ + (bx_ - ax_) * u_ + (sark_ if dik_ else 0)), int(ay_ + (by_ - ay_) * u_ + (0 if dik_ else sark_))))
                cv2.polylines(img, [np.array(pts_, np.int32)], False, (30, 30, 40), 12, LA)
                cv2.polylines(img, [np.array(pts_, np.int32)], False, (120, 200, 240), 7, LA)
                for q_ in range(0, 31, 3):
                    cv2.circle(img, pts_[q_], 4, (40, 60, 200), -1, LA)
            elif g_["tur"] == "misir":         # patlamış mısır: ısınınca kızaran hale, yerde sarı taneler, patlayanlar beyaz pofuduk mısır
                if float(g_["isin"]) > 0:
                    img = _halka(img, (int(x), int(yy)), r + 22 + int(6 * math.sin(t * 30)), (40, 90, 240), 8, 0.8)
                for px_, py_ in g_["taneler"]:
                    px_, py_ = int(px_), int(py_)
                    cv2.ellipse(img, (px_, py_), (24, 17), 30, 0, 360, (30, 40, 60), -1, LA)
                    cv2.ellipse(img, (px_, py_), (20, 13), 30, 0, 360, (60, 200, 250), -1, LA)
                    cv2.circle(img, (px_ - 5, py_ - 3), 5, (180, 240, 255), -1, LA)
                for px_, py_, yas_ in g_["patlayan"]:
                    px_, py_ = int(px_), int(py_ - 40 * yas_)
                    for q_, (dx_, dy_) in enumerate(((-20, 0), (20, 0), (0, -20), (0, 14), (-14, -14))):
                        cv2.circle(img, (px_ + dx_, py_ + dy_), 22, (40, 40, 50), -1, LA)
                    for q_, (dx_, dy_) in enumerate(((-20, 0), (20, 0), (0, -20), (0, 14), (-14, -14))):
                        cv2.circle(img, (px_ + dx_, py_ + dy_), 18, (230, 245, 250), -1, LA)
                    cv2.circle(img, (px_ + 6, py_ + 6), 8, (60, 200, 250), -1, LA)
            elif g_["tur"] == "eskrim":        # eskrim: savunmada çaprazlanmış ince kılıç ve yarım kalkan halkası; hamlede uzun kılıç; karşılıkta kıvılcım
                yx_, yy_ = float(g_["Y"][0]), float(g_["Y"][1])
                nrm_ = math.hypot(yx_, yy_) or 1.0
                yx_, yy_ = yx_ / nrm_, yy_ / nrm_
                faz_ = int(g_["faz"])
                if faz_ == 0:
                    a_ = math.atan2(yy_, yx_)
                    cv2.ellipse(img, (int(x), int(yy)), (r + 26, r + 26), math.degrees(a_), -70, 70, (240, 230, 200), 7, LA)
                    b0 = (int(x + yx_ * r * 0.5 - yy_ * r * 0.9), int(yy + yy_ * r * 0.5 + yx_ * r * 0.9))
                    b1 = (int(x + yx_ * (r + 60) + yy_ * r * 0.6), int(yy + yy_ * (r + 60) - yx_ * r * 0.6))
                    cv2.line(img, b0, b1, (30, 30, 40), 9, LA)
                    cv2.line(img, b0, b1, (230, 230, 240), 5, LA)
                    cv2.circle(img, b0, 11, (60, 170, 220), -1, LA)
                elif faz_ == 1:
                    b0 = (int(x + yx_ * r * 0.7), int(yy + yy_ * r * 0.7))
                    b1 = (int(x + yx_ * (r + 150)), int(yy + yy_ * (r + 150)))
                    cv2.line(img, b0, b1, (30, 30, 40), 9, LA)
                    cv2.line(img, b0, b1, (235, 235, 245), 5, LA)
                    cv2.circle(img, b0, 12, (60, 170, 220), -1, LA)
                    for q_ in (-1, 0, 1):
                        cv2.line(img, (int(x - yx_ * (r + 20) + yy_ * q_ * 22), int(yy - yy_ * (r + 20) - yx_ * q_ * 22)),
                                 (int(x - yx_ * (r + 80) + yy_ * q_ * 22), int(yy - yy_ * (r + 80) - yx_ * q_ * 22)), (220, 220, 220), 4, LA)
                else:
                    px_, py_ = int(x + yx_ * (r + 30)), int(yy + yy_ * (r + 30))
                    for q_ in range(8):
                        a_ = q_ * math.pi / 4
                        cv2.line(img, (px_, py_), (int(px_ + math.cos(a_) * 44), int(py_ + math.sin(a_) * 44)), (120, 240, 255), 5, LA)
                    cv2.circle(img, (px_, py_), 12, (255, 255, 255), -1, LA)
            elif g_["tur"] == "hiz_cal":       # hız hırsızı: rakipten hırsıza akan mavi enerji; çalınan yığın kadar hırsızın arkasında şimşek çizgisi
                ox_, oy_ = int(g_["O"][0]), int(g_["O"][1])
                if float(g_["cek"]) > 0:
                    for q_ in range(6):
                        f_ = (t * 3 + q_ / 6) % 1.0
                        px_, py_ = int(ox_ + (x - ox_) * f_), int(oy_ + (yy - oy_) * f_ + 14 * math.sin(f_ * 12 + t * 20))
                        cv2.circle(img, (px_, py_), 10, (255, 200, 80), -1, LA)
                    cv2.line(img, (ox_, oy_), (int(x), int(yy)), (255, 220, 120), 3, LA)
                for q_ in range(int(g_["yigin"])):
                    a_ = q_ * 1.57 + t * 6
                    p1 = (int(x + math.cos(a_) * (r + 14)), int(yy + math.sin(a_) * (r + 14)))
                    p2 = (int(x + math.cos(a_ + 0.3) * (r + 34)), int(yy + math.sin(a_ + 0.3) * (r + 34)))
                    p3 = (int(x + math.cos(a_ + 0.5) * (r + 22)), int(yy + math.sin(a_ + 0.5) * (r + 22)))
                    cv2.polylines(img, [np.array([p1, p2, p3], np.int32)], False, (255, 230, 120), 5, LA)
            elif g_["tur"] == "kurma":         # kurmalı oyuncak: sırtında dönen kelebek anahtar; kurulurken titreme, koşarken toz ve hız çizgileri
                faz_ = int(g_["faz"])
                don_ = t * (14 if faz_ == 0 else 3)
                kx_, ky_ = int(x), int(yy - r - 20)
                cv2.line(img, (kx_, int(yy) - r + 6), (kx_, ky_), (60, 60, 70), 10, LA)
                gen_ = abs(math.cos(don_))
                for s_ in (-1, 1):
                    cv2.ellipse(img, (kx_ + int(s_ * 26 * gen_), ky_ - 8), (max(3, int(24 * gen_)), 16), 0, 0, 360, (40, 40, 50), -1, LA)
                    cv2.ellipse(img, (kx_ + int(s_ * 26 * gen_), ky_ - 8), (max(2, int(19 * gen_)), 12), 0, 0, 360, (60, 190, 240), -1, LA)
                if faz_ == 0:
                    for q_ in range(int(float(g_["u"]) * 6)):
                        cv2.putText(img, "tik", (int(x) + r + 6, int(yy) - r + q_ * 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 50), 2, LA)
                    img = _halka(img, (int(x), int(yy)), r + 8 + int(4 * math.sin(t * 50)), (60, 190, 240), 3, 0.7)
                else:
                    for q_ in range(4):
                        a_ = q_ * 1.57 + t * 9
                        cv2.circle(img, (int(x - math.cos(a_) * (r + 20)), int(yy + r * 0.6 + math.sin(a_) * 10)), 9, (190, 200, 210), -1, LA)
            elif g_["tur"] == "halter":        # halterci: başının üstüne yükselen halter (çubuk + iki yanda kalın plakalar); çarpışta yere inmiş halter
                u_ = float(g_["u"])
                if float(g_["carp"]) > 0:
                    hy_ = int(yy) + r // 2
                else:
                    hy_ = int(yy) - int(r * 0.2 + (r + 50) * u_)
                    if u_ > 0:
                        img = _halka(img, (int(x), int(yy)), r + 12, (60, 200, 250), 5, 0.6 * u_)
                cv2.line(img, (int(x) - r - 70, hy_), (int(x) + r + 70, hy_), (30, 30, 40), 14, LA)
                cv2.line(img, (int(x) - r - 70, hy_), (int(x) + r + 70, hy_), (190, 190, 200), 8, LA)
                for s_ in (-1, 1):
                    for q_, (gen_, boy_) in enumerate(((22, 70), (16, 52))):
                        px_ = int(x) + s_ * (r + 40 + q_ * 24)
                        cv2.rectangle(img, (px_ - gen_ // 2 - 3, hy_ - boy_ // 2 - 3), (px_ + gen_ // 2 + 3, hy_ + boy_ // 2 + 3), (30, 30, 40), -1, LA)
                        cv2.rectangle(img, (px_ - gen_ // 2, hy_ - boy_ // 2), (px_ + gen_ // 2, hy_ + boy_ // 2), (50, 50, 200) if q_ == 0 else (60, 60, 60), -1, LA)
            elif g_["tur"] == "sancak":        # sancak: alan halkası, ahşap direk, dalgalanan kırlangıç kuyruklu bayrak, tepede altın top
                px_, py_, R_ = int(g_["P"][0]), int(g_["P"][1]), int(g_["R"])
                sol_ = min(1.0, float(g_["kalan"]) / 0.4)
                img = _halka(img, (px_, py_), R_, (60, 60, 200), -1, 0.10 * sol_)
                img = _halka(img, (px_, py_), R_, (60, 200, 250) if g_["ic"] else (60, 60, 200), 6, 0.8 * sol_)
                ust_ = py_ - 230
                cv2.line(img, (px_, py_), (px_, ust_), (30, 30, 40), 14, LA)
                cv2.line(img, (px_, py_), (px_, ust_), (60, 100, 150), 9, LA)
                pts_ = []
                for q_ in range(11):
                    u_ = q_ / 10
                    pts_.append((int(px_ + 8 + u_ * 150), int(ust_ + 10 + 12 * math.sin(t * 6 - u_ * 5))))
                alt_ = [(xq, yq + 90) for xq, yq in pts_[::-1]]
                ucx_, ucy_ = pts_[-1][0] - 40, pts_[-1][1] + 45
                bay_ = np.array(pts_ + [(ucx_, ucy_)] + alt_, np.int32)
                cv2.fillPoly(img, [bay_], (50, 50, 200), LA)
                cv2.polylines(img, [bay_], True, (30, 30, 40), 4, LA)
                cv2.circle(img, (px_ + 70, ust_ + 55), 20, (60, 200, 250), -1, LA)                         # amblem
                cv2.circle(img, (px_, ust_ - 6), 12, (60, 200, 250), -1, LA)
            elif g_["tur"] == "supur":         # süpürge: yarım daire savuran saplı süpürge, arkasında kahverengi toz bulutu yayı
                yx_, yy_ = float(g_["Y"][0]), float(g_["Y"][1])
                u_ = float(g_["u"])
                a0_ = math.atan2(yy_, yx_)
                a_ = a0_ - 1.1 + 2.2 * u_
                for q_ in range(5):                                         # toz bulutu
                    aq_ = a0_ - 1.1 + 2.2 * u_ * q_ / 4
                    img = _halka(img, (int(x + math.cos(aq_) * (r + 130)), int(yy + math.sin(aq_) * (r + 130))), 40, (150, 170, 190), -1, 0.35 * (1 - u_ * 0.5))
                ex_, ey_ = int(x + math.cos(a_) * (r + 10)), int(yy + math.sin(a_) * (r + 10))
                ux_, uy_ = int(x + math.cos(a_) * (r + 170)), int(yy + math.sin(a_) * (r + 170))
                cv2.line(img, (ex_, ey_), (ux_, uy_), (30, 40, 60), 12, LA)
                cv2.line(img, (ex_, ey_), (ux_, uy_), (60, 110, 170), 7, LA)
                nx_, ny_ = -math.sin(a_), math.cos(a_)
                fir_ = np.array([(ux_ + nx_ * 34, uy_ + ny_ * 34), (ux_ - nx_ * 34, uy_ - ny_ * 34),
                                 (ux_ + math.cos(a_) * 70 - nx_ * 50, uy_ + math.sin(a_) * 70 - ny_ * 50),
                                 (ux_ + math.cos(a_) * 70 + nx_ * 50, uy_ + math.sin(a_) * 70 + ny_ * 50)], np.int32)
                cv2.fillPoly(img, [fir_], (80, 180, 220), LA)
                cv2.polylines(img, [fir_], True, (30, 40, 60), 4, LA)
            elif g_["tur"] == "vergi":         # muhasebeci: başının üstünde tuşları yanıp sönen hesap makinesi; tahsilatta rakibe uçan fatura
                hx_, hy_ = int(x) + r + 20, int(yy) - r - 30
                cv2.rectangle(img, (hx_ - 32, hy_ - 44), (hx_ + 32, hy_ + 44), (30, 30, 40), -1, LA)
                cv2.rectangle(img, (hx_ - 26, hy_ - 38), (hx_ + 26, hy_ - 14), (150, 220, 180), -1, LA)        # ekran
                for q_ in range(9):
                    bx_, by_ = hx_ - 18 + (q_ % 3) * 18, hy_ - 2 + (q_ // 3) * 15
                    yan_ = int(t * 8 + q_ * 3) % 7 == 0
                    cv2.rectangle(img, (bx_ - 6, by_ - 5), (bx_ + 6, by_ + 5), (60, 200, 250) if yan_ else (200, 200, 205), -1)
                fis_ = float(g_["fis"])
                if fis_ > 0:
                    u_ = 1 - fis_ / 0.8
                    ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                    fx_, fy_ = int(hx_ + (ox_ - hx_) * min(1.0, u_ * 2)), int(hy_ + (oy_ - or_ - 40 - hy_) * min(1.0, u_ * 2))
                    cv2.rectangle(img, (fx_ - 34, fy_ - 44), (fx_ + 34, fy_ + 44), (40, 40, 50), -1, LA)
                    cv2.rectangle(img, (fx_ - 30, fy_ - 40), (fx_ + 30, fy_ + 40), (245, 245, 240), -1, LA)
                    for q_ in range(4):
                        cv2.line(img, (fx_ - 22, fy_ - 26 + q_ * 14), (fx_ + 22, fy_ - 26 + q_ * 14), (150, 150, 155), 3)
                    cv2.putText(img, "%", (fx_ - 12, fy_ + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (40, 40, 200), 3, LA)
            elif g_["tur"] == "kaleci":        # kaleci: uçtuğu yönde iki kocaman turuncu-beyaz eldiven, arkasında hız çizgileri
                yx_, yy_ = float(g_["Y"][0]), float(g_["Y"][1])
                nx_, ny_ = -yy_, yx_
                for q_ in range(3):
                    bx_, by_ = x - yx_ * (r + 30 + q_ * 30), yy - yy_ * (r + 30 + q_ * 30)
                    cv2.line(img, (int(bx_ + nx_ * (q_ - 1) * 30), int(by_ + ny_ * (q_ - 1) * 30)),
                             (int(bx_ - yx_ * 50 + nx_ * (q_ - 1) * 30), int(by_ - yy_ * 50 + ny_ * (q_ - 1) * 30)), (230, 230, 240), 6, LA)
                for s_ in (-1, 1):
                    gx_, gy_ = int(x + yx_ * (r + 34) + nx_ * s_ * 38), int(yy + yy_ * (r + 34) + ny_ * s_ * 38)
                    cv2.circle(img, (gx_, gy_), 34, (30, 30, 40), -1, LA)
                    cv2.circle(img, (gx_, gy_), 29, (40, 140, 250), -1, LA)
                    cv2.circle(img, (gx_, gy_), 14, (245, 245, 245), -1, LA)
            elif g_["tur"] == "yay":           # yay topu: altında gri helezon yay; sıkışırken yay kısalır, top titrer
                sik_ = float(g_["sik"])
                boy_ = int(95 * (1 - 0.5 * sik_))
                y0_ = int(yy) + r - 6
                pts_ = []
                for q_ in range(13):
                    pts_.append((int(x) + (34 if q_ % 2 else -34), y0_ + int(boy_ * q_ / 12)))
                cv2.polylines(img, [np.array(pts_, np.int32)], False, (40, 40, 50), 14, LA)
                cv2.polylines(img, [np.array(pts_, np.int32)], False, (180, 185, 195), 8, LA)
                cv2.ellipse(img, (int(x), y0_ + boy_ + 6), (50, 12), 0, 0, 360, (90, 90, 100), -1, LA)
            elif g_["tur"] == "bukalemun":     # bukalemun: o anki rengin halkası ve pul benekleri; renk değişince pembe dil şaklar
                rk_ = ((60, 60, 230), (230, 140, 50), (70, 190, 70))[int(g_["renk"])]
                img = _halka(img, (int(x), int(yy)), r + 26, rk_, 10, 0.75)
                for q_ in range(8):
                    a_ = q_ * 0.785 + t * 0.6
                    cv2.circle(img, (int(x + math.cos(a_) * (r + 26)), int(yy + math.sin(a_) * (r + 26))), 9, rk_, -1, LA)
                if g_.get("O") is not None and float(g_["dil"]) > 0:
                    ox_, oy_ = int(g_["O"][0]), int(g_["O"][1])
                    cv2.line(img, (int(x), int(yy)), (ox_, oy_), (40, 30, 60), 16, LA)
                    cv2.line(img, (int(x), int(yy)), (ox_, oy_), (170, 120, 240), 10, LA)
                    cv2.circle(img, (ox_, oy_), 18, (170, 120, 240), -1, LA)
            elif g_["tur"] == "dedektif":      # dedektif: yerde koyu ayak izleri, elinde büyüteç, başının üstünde ipucu yıldızları; kelepçe
                for q_, (px_, py_) in enumerate(g_["izler"]):
                    for s_ in (-1, 1):
                        ax_, ay_ = int(px_ + s_ * 16), int(py_ + s_ * 10)
                        cv2.ellipse(img, (ax_, ay_), (12, 20), 0, 0, 360, (60, 70, 90), -1, LA)
                        cv2.circle(img, (ax_, ay_ - 26), 7, (60, 70, 90), -1, LA)
                bx_, by_ = int(x) + r + 10, int(yy) + 10
                cv2.line(img, (bx_, by_), (bx_ + 40, by_ + 40), (60, 40, 30), 10, LA)
                cv2.circle(img, (bx_ - 10, by_ - 10), 30, (40, 40, 50), 7, LA)
                img = _halka(img, (bx_ - 10, by_ - 10), 24, (240, 230, 200), -1, 0.4)
                for q_ in range(int(g_["ipucu"])):
                    cv2.drawMarker(img, (int(x) - 40 + q_ * 40, int(yy) - r - 40), (40, 210, 250), cv2.MARKER_STAR, 34, 6, LA)
                if g_.get("K") is not None:
                    kx_, ky_ = int(g_["K"][0]), int(g_["K"][1])
                    for s_ in (-1, 1):
                        cv2.circle(img, (kx_ + s_ * 30, ky_ + 20), 22, (40, 40, 50), 9, LA)
                        cv2.circle(img, (kx_ + s_ * 30, ky_ + 20), 22, (200, 205, 215), 5, LA)
                    cv2.line(img, (kx_ - 8, ky_ + 20), (kx_ + 8, ky_ + 20), (200, 205, 215), 6, LA)
            elif g_["tur"] == "terazi":        # terazi topu: başının üstünde altın terazi, ağır basan kefe aşağı iner; tartınca rakibe altın ışık
                eg_ = float(g_["egim"])
                tx_, ty_ = int(x), int(yy) - r - 60
                cv2.line(img, (tx_, ty_ + 40), (tx_, ty_ - 20), (40, 40, 50), 12, LA)
                cv2.line(img, (tx_, ty_ + 40), (tx_, ty_ - 20), (60, 190, 230), 7, LA)
                kol_ = 70
                lx_, ly_ = tx_ - kol_, ty_ - 20 - int(eg_ * 18)
                rx_, ry_ = tx_ + kol_, ty_ - 20 + int(eg_ * 18)
                cv2.line(img, (lx_, ly_), (rx_, ry_), (40, 40, 50), 10, LA)
                cv2.line(img, (lx_, ly_), (rx_, ry_), (60, 190, 230), 6, LA)
                for px_, py_ in ((lx_, ly_), (rx_, ry_)):
                    cv2.line(img, (px_, py_), (px_ - 20, py_ + 34), (60, 190, 230), 3, LA)
                    cv2.line(img, (px_, py_), (px_ + 20, py_ + 34), (60, 190, 230), 3, LA)
                    cv2.ellipse(img, (px_, py_ + 36), (28, 10), 0, 0, 180, (40, 40, 50), -1, LA)
                    cv2.ellipse(img, (px_, py_ + 34), (24, 7), 0, 0, 180, (60, 190, 230), -1, LA)
                if float(g_["tart"]) > 0:
                    ox_, oy_ = int(g_["O"][0]), int(g_["O"][1])
                    img = _halka(img, (ox_, oy_), 80, (60, 210, 250), 10, 0.8 * float(g_["tart"]) / 0.6)
            elif g_["tur"] == "harita":        # haritacı: arenanın ortasından geçen kesik katlama çizgisi, eski yerden yeni yere noktalı yay, pusula iğnesi
                u_ = float(g_["kat"]) / 0.7
                ax_, ay_ = int(g_["A"][0]), int(g_["A"][1])
                bx_, by_ = int(g_["B"][0]), int(g_["B"][1])
                mx_, my_ = (ax_ + bx_) // 2, (ay_ + by_) // 2
                nx_, ny_ = -(by_ - ay_), (bx_ - ax_)
                nn_ = max(1.0, math.hypot(nx_, ny_))
                for q_ in range(-6, 7):                                                     # katlama çizgisi
                    p0_ = (int(mx_ + nx_ / nn_ * q_ * 70), int(my_ + ny_ / nn_ * q_ * 70))
                    p1_ = (int(mx_ + nx_ / nn_ * (q_ * 70 + 40)), int(my_ + ny_ / nn_ * (q_ * 70 + 40)))
                    cv2.line(img, p0_, p1_, (90, 160, 200), 8, LA)
                for q_ in range(1, 12):                                                     # noktalı yol
                    w_ = q_ / 12
                    px_ = ax_ + (bx_ - ax_) * w_ + nx_ / nn_ * 160 * math.sin(math.pi * w_)
                    py_ = ay_ + (by_ - ay_) * w_ + ny_ / nn_ * 160 * math.sin(math.pi * w_)
                    cv2.circle(img, (int(px_), int(py_)), 8, (40, 60, 180), -1, LA)
                cv2.line(img, (bx_ - 30, by_ - 30), (bx_ + 30, by_ + 30), (40, 40, 200), 10, LA)   # X işareti
                cv2.line(img, (bx_ - 30, by_ + 30), (bx_ + 30, by_ - 30), (40, 40, 200), 10, LA)
                img = _halka(img, (bx_, by_), int(60 + 60 * (1 - u_)), (90, 160, 200), 8, 0.8 * u_)
            elif g_["tur"] == "delik":         # mini golf: yerde çimen yuvarlak, siyah delik, kırmızı bayrak; savrulan rakibin önünde noktalı çizgi
                hx_, hy_ = int(g_["H"][0]), int(g_["H"][1])
                cv2.ellipse(img, (hx_, hy_), (110, 70), 0, 0, 360, (90, 170, 80), -1, LA)
                cv2.ellipse(img, (hx_, hy_), (110, 70), 0, 0, 360, (40, 90, 40), 5, LA)
                cv2.ellipse(img, (hx_, hy_), (40, 24), 0, 0, 360, (20, 20, 25), -1, LA)
                cv2.line(img, (hx_ + 6, hy_), (hx_ + 6, hy_ - 150), (40, 40, 50), 8, LA)
                cv2.line(img, (hx_ + 6, hy_), (hx_ + 6, hy_ - 150), (240, 240, 240), 4, LA)
                cv2.fillPoly(img, [np.array([(hx_ + 8, hy_ - 150), (hx_ + 78, hy_ - 125), (hx_ + 8, hy_ - 100)], np.int32)], (60, 60, 230), LA)
                if float(g_["vurus"]) > 0:
                    ox_, oy_ = float(g_["O"][0]), float(g_["O"][1])
                    for q_ in range(1, 8):
                        w_ = q_ / 8
                        cv2.circle(img, (int(ox_ + (hx_ - ox_) * w_), int(oy_ + (hy_ - oy_) * w_)), 6, (250, 250, 250), -1, LA)
                if float(g_["icinde"]) > 0 and g_.get("D") is not None:          # düştüğü eski delik: toprak halkası ve altın parıltı
                    dx_, dy_ = int(g_["D"][0]), int(g_["D"][1])
                    cv2.ellipse(img, (dx_, dy_), (60, 36), 0, 0, 360, (20, 20, 25), -1, LA)
                    img = _halka(img, (dx_, dy_), 90, (60, 220, 250), 10, 0.9)
            elif g_["tur"] == "ters":          # ters büyücü: rakibin başının üstünde dönen mor ters ok, büyücüden rakibe mor kıvılcımlar
                ox_, oy_, or_ = int(g_["O"][0]), int(g_["O"][1]), int(g_["Or"])
                cx_, cy_ = ox_, oy_ - or_ - 70
                a_ = t * 5.0
                for s_ in (0, math.pi):
                    ux_, uy_ = math.cos(a_ + s_), math.sin(a_ + s_)
                    uc_ = (int(cx_ + ux_ * 45), int(cy_ + uy_ * 45))
                    cv2.arrowedLine(img, (int(cx_ - ux_ * 10), int(cy_ - uy_ * 10)), uc_, (40, 20, 50), 14, LA, tipLength=0.5)
                    cv2.arrowedLine(img, (int(cx_ - ux_ * 10), int(cy_ - uy_ * 10)), uc_, (230, 90, 200), 8, LA, tipLength=0.5)
                img = _halka(img, (cx_, cy_), 52, (230, 90, 200), 5, 0.7)
                for q_ in range(5):
                    w_ = ((t * 1.6 + q_ / 5) % 1.0)
                    cv2.circle(img, (int(x + (ox_ - x) * w_), int(yy + (oy_ - yy) * w_ - 40 * math.sin(math.pi * w_))), 7, (240, 140, 230), -1, LA)
            elif g_["tur"] == "kirpi":         # kirpi topu: çevresinde kahverengi dikenler; kabarınca uzar, yuvarlanırken döner
                kb_ = float(g_["kabar"])
                boy_ = 22 + 34 * kb_
                don_ = t * 9 if float(g_["yuvar"]) > 0 else 0.0
                for q_ in range(16):
                    a_ = q_ * math.pi / 8 + don_
                    ic_ = (int(x + math.cos(a_) * (r - 4)), int(yy + math.sin(a_) * (r - 4)))
                    dis_ = (int(x + math.cos(a_) * (r + boy_)), int(yy + math.sin(a_) * (r + boy_)))
                    a1_, a2_ = a_ - 0.16, a_ + 0.16
                    tri_ = np.array([(x + math.cos(a1_) * (r - 4), yy + math.sin(a1_) * (r - 4)), dis_,
                                     (x + math.cos(a2_) * (r - 4), yy + math.sin(a2_) * (r - 4))], np.int32)
                    cv2.fillPoly(img, [tri_], (40, 70, 110), LA)
                    cv2.polylines(img, [tri_], True, (20, 30, 50), 3, LA)
                    cv2.line(img, ic_, dis_, (170, 200, 230), 2, LA)
            elif g_["tur"] == "pingpong":      # masa tenisçisi: elde kırmızı raket, iki oyuncu arasında kavisle gidip gelen beyaz top ve izi
                cv2.ellipse(img, (int(x) + r + 18, int(yy) - 10), (30, 36), 20, 0, 360, (40, 40, 50), -1, LA)
                cv2.ellipse(img, (int(x) + r + 18, int(yy) - 10), (25, 31), 20, 0, 360, (50, 50, 220), -1, LA)
                cv2.line(img, (int(x) + r + 8, int(yy) + 22), (int(x) + r - 2, int(yy) + 52), (60, 120, 170), 10, LA)
                ax_, ay_ = g_["A"]
                bx_, by_ = g_["B"]
                for q_ in range(6):
                    u_ = max(0.0, float(g_["u"]) - q_ * 0.05)
                    px_ = ax_ + (bx_ - ax_) * u_
                    py_ = ay_ + (by_ - ay_) * u_ - 140 * math.sin(math.pi * u_)
                    if q_ == 0:
                        cv2.circle(img, (int(px_), int(py_)), 27, (40, 40, 50), -1, LA)
                        cv2.circle(img, (int(px_), int(py_)), 23, (250, 250, 250), -1, LA)
                        cv2.circle(img, (int(px_) - 7, int(py_) - 7), 7, (255, 255, 255), -1, LA)
                    else:
                        cv2.circle(img, (int(px_), int(py_)), 18 - 2 * q_, (200, 220, 240), -1, LA)
                if int(g_["n"]) >= 2:
                    koy(img, yazi(str(int(g_["n"])) + "x", 30, (60, 220, 250), 5), x, yy - r - 70)
            elif g_["tur"] == "ocak":          # kamp ateşi: sıcak turuncu halka, çapraz kütükler, titreyen alev, yükselen kıvılcımlar
                px_, py_ = int(g_["P"][0]), int(g_["P"][1])
                sol_ = min(1.0, float(g_["kalan"]) / 0.5)
                img = _halka(img, (px_, py_), int(g_["halka"]), (60, 150, 250), -1, 0.12 * sol_)
                img = _halka(img, (px_, py_), int(g_["halka"]), (60, 150, 250), 3, 0.5 * sol_)
                for a_ in (25, -25):
                    ux_, uy_ = math.cos(math.radians(a_)) * 45, math.sin(math.radians(a_)) * 18
                    cv2.line(img, (int(px_ - ux_), int(py_ + 10 - uy_)), (int(px_ + ux_), int(py_ + 10 + uy_)), (25, 35, 50), 18, LA)
                    cv2.line(img, (int(px_ - ux_), int(py_ + 10 - uy_)), (int(px_ + ux_), int(py_ + 10 + uy_)), (50, 90, 140), 12, LA)
                boy_ = int((50 + 10 * math.sin(t * 13)) * sol_) + 1
                alev = np.array([(px_ - 28, py_ + 5), (px_ - 12, py_ - boy_ * 0.6), (px_, py_ - boy_), (px_ + 14, py_ - boy_ * 0.55), (px_ + 28, py_ + 5)], np.int32)
                cv2.fillPoly(img, [alev], (40, 130, 250), LA)
                ic_ = np.array([(px_ - 14, py_ + 5), (px_, py_ - boy_ * 0.6), (px_ + 14, py_ + 5)], np.int32)
                cv2.fillPoly(img, [ic_], (110, 220, 255), LA)
                for q_ in range(4):
                    yk_ = (t * 1.3 + q_ / 4) % 1.0
                    cv2.circle(img, (px_ + int(14 * math.sin(t * 5 + q_ * 2)), py_ - boy_ - int(70 * yk_)), max(1, int(4 * (1 - yk_))), (80, 200, 255), -1, LA)
            elif g_["tur"] == "portal":        # iki kapı: dönen mavi ve turuncu girdaplı halkalar, kapanırken küçülür
                kal_ = float(g_["kalan"])
                olc = min(1.0, kal_ / 0.3)
                for (px_, py_), rn_, rn2_ in ((g_["A"], (250, 150, 40), (255, 220, 150)), (g_["B"], (40, 140, 250), (150, 210, 255))):
                    px_, py_ = int(px_), int(py_)
                    rx_, ry_ = int(48 * olc) + 1, int(64 * olc) + 1
                    img = _halka(img, (px_, py_), rx_ + 14, rn_, -1, 0.25)
                    cv2.ellipse(img, (px_, py_), (rx_, ry_), 0, 0, 360, (20, 10, 30), -1, LA)
                    for q_ in range(3):
                        a0_ = (t * 300 + q_ * 120) % 360
                        cv2.ellipse(img, (px_, py_), (int(rx_ * (0.3 + 0.25 * q_)), int(ry_ * (0.3 + 0.25 * q_))), 0, a0_, a0_ + 200, rn2_, 3, LA)
                    cv2.ellipse(img, (px_, py_), (rx_, ry_), 0, 0, 360, rn_, 7, LA)
            elif g_["tur"] == "kazi_bul":      # kazı: elinde kürek, önünde büyüyen toprak yığını, savrulan toprak
                u_ = float(g_["u"])
                kx_, ky_ = x + r + 10, yy + r // 2
                cv2.ellipse(img, (kx_, ky_), (int(20 + 30 * u_), int(10 + 14 * u_)), 0, 180, 360, (40, 80, 120), -1, LA)
                for q_ in range(4):
                    a_ = -math.pi / 2 + (q_ - 1.5) * 0.5
                    dd_ = 20 + 60 * ((u_ * 3 + q_ / 4) % 1.0)
                    cv2.circle(img, (int(kx_ + math.cos(a_) * dd_), int(ky_ + math.sin(a_) * dd_)), 6, (50, 90, 130), -1, LA)
                kaz_a = math.radians(-60 + 50 * math.sin(t * 18))
                cv2.line(img, (x + r // 2, yy), (int(x + r // 2 + math.cos(kaz_a) * 60), int(yy + math.sin(kaz_a) * 60)), (60, 100, 140), 7, LA)
                cv2.ellipse(img, (int(x + r // 2 + math.cos(kaz_a) * 66), int(yy + math.sin(kaz_a) * 66)), (13, 9), math.degrees(kaz_a), 0, 360,
                            (160, 160, 170), -1, LA)
            elif g_["tur"] == "golge_iz":      # gölge: topu geriden izleyen yarı saydam karanlık küre, mor parlayan gözler, dumanlı kenar
                gx_, gy_, gr_ = int(g_["hp"][0]), int(g_["hp"][1]), int(g_["r"])
                img = _halka(img, (gx_, gy_), gr_ + 10, (60, 20, 50), -1, 0.25)
                img = _halka(img, (gx_, gy_), gr_, (30, 15, 30), -1, 0.65)
                for q_ in range(6):
                    a_ = q_ * 1.047 + t * 2
                    img = _halka(img, (gx_ + int(math.cos(a_) * gr_ * 0.95), gy_ + int(math.sin(a_) * gr_ * 0.95)), 10, (40, 20, 40), -1, 0.4)
                for s_ in (-1, 1):
                    cv2.ellipse(img, (gx_ + s_ * gr_ // 3, gy_ - gr_ // 6), (gr_ // 6, gr_ // 10), 0, 0, 360, (240, 120, 230), -1, LA)
            elif g_["tur"] == "takimyildiz":   # takımyıldız: yere çakılan parlak yıldızlar, aralarında ışık çizgileri; çöküşte üçgen parlar
                yz_ = [(int(p_[0]), int(p_[1])) for p_ in g_["y"]]
                cok_ = float(g_["cok"])
                if len(yz_) >= 2:
                    kat = img.copy()
                    for q_ in range(len(yz_) - (0 if len(yz_) == 3 else 1)):
                        a1_, b1_ = yz_[q_], yz_[(q_ + 1) % len(yz_)]
                        cv2.line(kat, a1_, b1_, (150, 230, 255), 10 if cok_ > 0 else 4, LA)
                    if len(yz_) == 3 and cok_ > 0:
                        cv2.fillPoly(kat, [np.array(yz_, np.int32)], (140, 220, 255), LA)
                    img = cv2.addWeighted(kat, 0.55 if cok_ <= 0 else 0.4 + 0.5 * (cok_ / 0.5), img,
                                          0.45 if cok_ <= 0 else 0.6 - 0.5 * (cok_ / 0.5), 0)
                for sx_, sy_ in yz_:
                    img = _halka(img, (sx_, sy_), 30, (190, 240, 255), -1, 0.35 + 0.15 * math.sin(t * 8 + sx_))
                    pts_ = [(sx_ + (32 if j_ % 2 == 0 else 13) * math.cos(j_ * math.pi / 5 - math.pi / 2 + t),
                             sy_ + (32 if j_ % 2 == 0 else 13) * math.sin(j_ * math.pi / 5 - math.pi / 2 + t)) for j_ in range(10)]
                    cv2.fillPoly(img, [np.array(pts_, np.int32)], (120, 230, 255), LA)
                    cv2.polylines(img, [np.array(pts_, np.int32)], True, (40, 120, 200), 2, LA)
            elif g_["tur"] == "gkutu":         # görünmez kutu: neredeyse saydam, çarpınca parlayan cam kenarlar; pandomimci elleriyle yoklar
                R_, f_ = int(g_["R"]), float(g_["f"])
                img = _halka(img, (x, yy), 1, (255, 255, 255), -1, 0.0)
                kat = img.copy()
                cv2.rectangle(kat, (x - R_, yy - R_), (x + R_, yy + R_), (255, 245, 235), 6, LA)
                img = cv2.addWeighted(kat, 0.2 + 0.7 * f_, img, 0.8 - 0.7 * f_, 0)
                for cx_, cy_ in ((x - R_, yy - R_), (x + R_, yy - R_), (x - R_, yy + R_), (x + R_, yy + R_)):
                    cv2.circle(img, (cx_, cy_), 6, (255, 255, 255), -1, LA)
                for s_ in (-1, 1):                                   # beyaz eldivenli eller kutunun duvarını yoklar
                    hx_ = x + s_ * int(R_ * 0.55)
                    hy_ = yy - int(R_ * 0.25) + int(6 * math.sin(t * 6 + s_))
                    cv2.circle(img, (hx_, hy_), 15, (30, 30, 30), -1, LA)
                    cv2.circle(img, (hx_, hy_), 12, (250, 250, 250), -1, LA)
            elif g_["tur"] == "yumak":         # yün ipliği: topun arkasından uzanan kalın, hafif dalgalı pembe iplik; eskidikçe solar
                ip_ = g_["ip"]
                om_ = float(g_["om"])
                for q_ in range(len(ip_) - 1):
                    x0_, y0_, y0s = ip_[q_]
                    x1_, y1_, _ = ip_[q_ + 1]
                    sol_ = max(0.0, 1 - y0s / om_)
                    if sol_ <= 0.05:
                        continue
                    ox_, oy_ = int(3 * math.sin(q_ * 1.7)), int(3 * math.cos(q_ * 1.3))
                    cv2.line(img, (int(x0_) + ox_, int(y0_) + oy_), (int(x1_) + ox_, int(y1_) + oy_), (60, 40, 110), 9, LA)
                    cv2.line(img, (int(x0_) + ox_, int(y0_) + oy_), (int(x1_) + ox_, int(y1_) + oy_),
                             (int(180 + 50 * sol_), int(120 + 30 * sol_), 240), 5, LA)
                for q_ in range(5):                                  # yumağın sargı çizgileri
                    a_ = q_ * 0.63 + t * 4
                    cv2.ellipse(img, (x, yy), (int(r * 0.85), int(r * 0.35)), math.degrees(a_), 0, 360, (150, 90, 200), 2, LA)
            elif g_["tur"] == "kafein":        # kafein patlaması: titreme çizgileri ve küçük şimşekler
                for q_ in range(6):
                    a_ = q_ * 1.047 + t * 3
                    px_, py_ = x + math.cos(a_) * (r + 14), yy + math.sin(a_) * (r + 14)
                    cv2.line(img, (int(px_), int(py_)), (int(px_ + math.cos(a_) * 12 + 5 * math.sin(t * 50)), int(py_ + math.sin(a_) * 12)),
                             (60, 220, 255), 3, LA)
            elif g_["tur"] == "sunger":        # sünger: gövdede delikler, içinden yükselen su seviyesi, dolunca damlar
                u_ = float(g_["u"])
                for q_ in range(7):
                    a_ = q_ * 0.9 + 0.4
                    dd_ = r * (0.35 + 0.25 * (q_ % 3) / 2)
                    cv2.ellipse(img, (int(x + math.cos(a_) * dd_), int(yy + math.sin(a_) * dd_)), (7 + q_ % 3 * 2, 5 + q_ % 2 * 2), q_ * 25, 0, 360,
                                (60, 150, 190), -1, LA)
                if u_ > 0.02:
                    kat = img.copy()
                    sev_ = int(yy + r - 2 * r * u_)
                    cv2.circle(kat, (x, yy), r - 3, (230, 160, 70), -1, LA)
                    kat[:max(0, sev_)] = img[:max(0, sev_)]
                    img = cv2.addWeighted(kat, 0.45, img, 0.55, 0)
                if u_ > 0.7:
                    dy_ = int(((t * 2.5) % 1.0) * 40)
                    cv2.circle(img, (x + r // 3, yy + r + dy_), 7, (230, 170, 80), -1, LA)
            elif g_["tur"] == "bicak_halka":   # dans eden hilal kılıçlar: genişleyip daralan halka, arkada parlak iz
                R_, a0_, n_ = float(g_["R"]), float(g_["a0"]), int(g_["n"])
                img = _halka(img, (x, yy), R_, (255, 220, 200), 3, 0.35)
                for q_ in range(n_):
                    a_ = a0_ + q_ * 2 * math.pi / n_
                    bx_, by_ = x + math.cos(a_) * R_, yy + math.sin(a_) * R_
                    for iz_ in range(1, 4):
                        ai_ = a_ - iz_ * 0.12
                        img = _halka(img, (x + math.cos(ai_) * R_, yy + math.sin(ai_) * R_), 10 - iz_ * 2, (255, 230, 210), -1, 0.4 - iz_ * 0.1)
                    yon_ = a_ + math.pi / 2
                    pts_ = [(bx_ + math.cos(yon_) * 52 * math.cos(q) + math.cos(a_) * 26 * math.sin(q),
                             by_ + math.sin(yon_) * 52 * math.cos(q) + math.sin(a_) * 26 * math.sin(q)) for q in np.linspace(0, math.pi, 10)]
                    pts_ += [(bx_ + math.cos(yon_) * 44 * math.cos(q) + math.cos(a_) * 8 * math.sin(q),
                              by_ + math.sin(yon_) * 44 * math.cos(q) + math.sin(a_) * 8 * math.sin(q)) for q in np.linspace(math.pi, 0, 10)]
                    pp_ = np.array(pts_, np.int32)
                    cv2.fillPoly(img, [pp_], (235, 235, 245), LA)
                    cv2.polylines(img, [pp_], True, (40, 40, 50), 3, LA)
            elif g_["tur"] == "hava_d":        # hava durumu: arenaya yayılan hava (yağmur çizgileri, güneş, rüzgâr çizgileri, kar), başının üstünde simge
                h_, u_ = g_["h"], float(g_["u"])
                gir = min(1.0, u_ / 0.12, (1 - u_) / 0.12)
                rs_ = np.random.default_rng(5)
                if h_ == "yagmur":
                    kat = img.copy()
                    cv2.rectangle(kat, (int(AX0), int(AY0)), (int(AX0 + AS), int(AY0 + AS)), (120, 90, 70), -1)
                    img = cv2.addWeighted(kat, 0.15 * gir, img, 1 - 0.15 * gir, 0)
                    for q_ in range(40):
                        px_ = AX0 + rs_.uniform(0, AS)
                        py_ = AY0 + ((rs_.uniform(0, 1) + t * 2.2) % 1.0) * AS
                        cv2.line(img, (int(px_), int(py_)), (int(px_ - 8), int(py_ + 30)), (230, 190, 150), 3, LA)
                elif h_ == "gunes":
                    kat = img.copy()
                    cv2.rectangle(kat, (int(AX0), int(AY0)), (int(AX0 + AS), int(AY0 + AS)), (60, 170, 255), -1)
                    img = cv2.addWeighted(kat, 0.14 * gir, img, 1 - 0.14 * gir, 0)
                elif h_ == "ruzgar":
                    wx_, wy_ = g_["yon"]
                    for q_ in range(18):
                        f_ = (rs_.uniform(0, 1) + t * 1.6) % 1.0
                        bx_ = AX0 + rs_.uniform(0, AS)
                        by_ = AY0 + rs_.uniform(0, AS)
                        cx_, cy_ = bx_ + wx_ * (f_ - 0.5) * AS * 0.6, by_ + wy_ * (f_ - 0.5) * AS * 0.6
                        cv2.line(img, (int(cx_), int(cy_)), (int(cx_ + wx_ * 70), int(cy_ + wy_ * 70)), (60, 60, 70), 6, LA)
                        cv2.line(img, (int(cx_), int(cy_)), (int(cx_ + wx_ * 70), int(cy_ + wy_ * 70)), (235, 235, 240), 3, LA)
                elif h_ == "kar":
                    for q_ in range(36):
                        px_ = AX0 + ((rs_.uniform(0, 1) + 0.04 * math.sin(t * 2 + q_)) % 1.0) * AS
                        py_ = AY0 + ((rs_.uniform(0, 1) + t * 0.5) % 1.0) * AS
                        cv2.circle(img, (int(px_), int(py_)), 6, (60, 60, 70), -1, LA)
                        cv2.circle(img, (int(px_), int(py_)), 5, (255, 255, 255), -1, LA)
                ix_, iy_ = x, yy - r - 48                                       # başının üstünde hava simgesi
                if h_ == "gunes":
                    for q_ in range(8):
                        a_ = q_ * 0.785 + t
                        cv2.line(img, (int(ix_ + math.cos(a_) * 24), int(iy_ + math.sin(a_) * 24)),
                                 (int(ix_ + math.cos(a_) * 34), int(iy_ + math.sin(a_) * 34)), (40, 200, 255), 4, LA)
                    cv2.circle(img, (ix_, iy_), 18, (60, 215, 255), -1, LA)
                else:
                    for dx_, rr_ in ((-14, 14), (6, 18), (22, 12)):
                        cv2.circle(img, (ix_ + dx_, iy_), rr_ + 2, (60, 60, 70), -1, LA)
                    for dx_, rr_ in ((-14, 14), (6, 18), (22, 12)):
                        cv2.circle(img, (ix_ + dx_, iy_), rr_, (235, 235, 240) if h_ != "yagmur" else (150, 140, 130), -1, LA)
            elif g_["tur"] == "aycicek":       # ayçiçekleri: yeşil sap ve yapraklar, sarı taç yapraklar, başı rakibe dönük kahve göbek
                hx_, hy_ = g_["h"]
                for kx_, ky_, om_ in g_["k"]:
                    kx_, ky_ = int(kx_), int(ky_)
                    boy_ = min(1.0, (7.0 - om_) / 0.4) if om_ > 6.6 else 1.0
                    bx_, by_ = kx_, int(ky_ - 70 * boy_)
                    cv2.line(img, (kx_, ky_ + 10), (bx_, by_), (40, 110, 50), 10, LA)
                    for s_ in (-1, 1):
                        cv2.ellipse(img, (kx_ + s_ * 19, ky_ - 20), (21, 9), s_ * 30, 0, 360, (50, 140, 60), -1, LA)
                    a0_ = math.atan2(hy_ - by_, hx_ - bx_)
                    cx_, cy_ = int(bx_ + math.cos(a0_) * 4), int(by_ + math.sin(a0_) * 4)
                    for q_ in range(12):
                        a_ = q_ * math.pi / 6 + t * 0.5
                        cv2.ellipse(img, (int(cx_ + math.cos(a_) * 34 * boy_), int(cy_ + math.sin(a_) * 34 * boy_)), (int(18 * boy_) + 1, int(9 * boy_) + 1),
                                    math.degrees(a_), 0, 360, (30, 200, 250), -1, LA)
                    cv2.circle(img, (cx_, cy_), int(24 * boy_) + 1, (30, 60, 90), -1, LA)
                    cv2.circle(img, (cx_, cy_), int(24 * boy_) + 1, (20, 30, 40), 3, LA)
            elif g_["tur"] == "gelgit":        # dev dalga: arenayı boydan boya kesen mavi su duvarı, önünde beyaz köpük kıvrımı
                on_, yon_ = float(g_["on"]), int(g_["yon"])
                kat = img.copy()
                gen_ = 130
                ileri_ = 1 if yon_ in (0, 2) else -1
                if yon_ in (0, 1):
                    x0_, x1_ = int(min(on_, on_ - ileri_ * gen_)), int(max(on_, on_ - ileri_ * gen_))
                    cv2.rectangle(kat, (x0_, int(AY0)), (x1_, int(AY0 + AS)), (190, 120, 40), -1)
                    img = cv2.addWeighted(kat, 0.55, img, 0.45, 0)
                    for q_ in range(int(AY0), int(AY0 + AS), 34):
                        cv2.ellipse(img, (int(on_), q_ + 17), (16, 18), 0, -90 * ileri_ + 90, -90 * ileri_ + 270, (250, 245, 240), 6, LA)
                else:
                    y0_, y1_ = int(min(on_, on_ - ileri_ * gen_)), int(max(on_, on_ - ileri_ * gen_))
                    cv2.rectangle(kat, (int(AX0), y0_), (int(AX0 + AS), y1_), (190, 120, 40), -1)
                    img = cv2.addWeighted(kat, 0.55, img, 0.45, 0)
                    for q_ in range(int(AX0), int(AX0 + AS), 34):
                        cv2.ellipse(img, (q_ + 17, int(on_)), (18, 16), 0, ileri_ * 90 - 90 + 180, ileri_ * 90 + 90 + 180, (250, 245, 240), 6, LA)
            elif g_["tur"] == "kumbara":       # kumbara: yerde parlayan altın paralar + başının üstünde dolan para sayacı
                for p_ in g_["para"]:
                    px_, py_ = int(p_[0]), int(p_[1] + 4 * math.sin(t * 5 + p_[0]))
                    w_ = max(4, int(18 * abs(math.cos(t * 4 + p_[1]))))
                    cv2.ellipse(img, (px_, py_), (w_ + 3, 21), 0, 0, 360, (20, 60, 90), -1, LA)
                    cv2.ellipse(img, (px_, py_), (w_, 18), 0, 0, 360, (40, 200, 250), -1, LA)
                    cv2.ellipse(img, (px_, py_), (max(2, w_ - 7), 11), 0, 0, 360, (90, 230, 255), 2, LA)
                n_, D_ = int(g_["kasa"]), int(g_["dolu"])
                for q_ in range(D_):
                    qx_ = x - (D_ - 1) * 11 + q_ * 22
                    cv2.circle(img, (qx_, yy - r - 26), 9, (20, 60, 90), -1, LA)
                    cv2.circle(img, (qx_, yy - r - 26), 7, (40, 200, 250) if q_ < n_ else (90, 90, 95), -1, LA)
            elif g_["tur"] == "sarkac":        # dev sarkaç: tepeden inen zincir, ucunda hilal biçimli bıçak
                ax_, ay_ = int(g_["a"][0]), int(g_["a"][1])
                bx_, by_ = int(g_["b"][0]), int(g_["b"][1])
                cv2.line(img, (ax_, ay_), (bx_, by_), (25, 25, 30), 9, LA)
                cv2.line(img, (ax_, ay_), (bx_, by_), (150, 150, 160), 4, LA)
                a_ = math.atan2(by_ - ay_, bx_ - ax_)
                ux_, uy_ = math.cos(a_), math.sin(a_)
                cx_, cy_ = bx_ + ux_ * 10, by_ + uy_ * 10
                pts_ = [(cx_ + ux_ * 58 * math.sin(q) + (-uy_) * 105 * math.cos(q), cy_ + uy_ * 58 * math.sin(q) + ux_ * 105 * math.cos(q))
                        for q in np.linspace(0, math.pi, 14)]
                pts_ += [(cx_ + ux_ * 16 * math.sin(q) + (-uy_) * 84 * math.cos(q), cy_ + uy_ * 16 * math.sin(q) + ux_ * 84 * math.cos(q))
                         for q in np.linspace(math.pi, 0, 14)]
                pp_ = np.array(pts_, np.int32)
                cv2.fillPoly(img, [pp_], (200, 200, 210), LA)
                cv2.polylines(img, [pp_], True, (25, 25, 30), 4, LA)
                if g_.get("son", 9) > 0.2:
                    img = _halka(img, (int(cx_ + ux_ * 30), int(cy_ + uy_ * 30)), 70, (255, 255, 255), 3, 0.25)
            elif g_["tur"] == "hokkabaz":      # hokkabaz: başının üstünde dönen üç renkli top
                for q_ in range(3):
                    a_ = t * 7 + q_ * 2.094
                    bx_ = x + math.cos(a_) * r * 0.7
                    by_ = yy - r - 30 - abs(math.sin(a_)) * 45
                    cv2.circle(img, (int(bx_), int(by_)), 13, (25, 25, 30), -1, LA)
                    cv2.circle(img, (int(bx_), int(by_)), 10, ((50, 50, 220), (60, 200, 250), (220, 120, 40))[q_], -1, LA)
            elif g_["tur"] == "turna":         # origami: topun çevresinde dönen kâğıt turnalar
                n_ = int(g_["n"])
                for q_ in range(n_):
                    a_ = t * g_["w"] + q_ * 2 * math.pi / max(1, n_)
                    _turna_ciz(img, x + math.cos(a_) * g_["R"], yy + math.sin(a_) * g_["R"], a_ + math.pi / 2, t, 0.9)
            elif g_["tur"] == "rune":          # rün mührü: rakibin altında dönen çift halka, içinde rün çizgileri, dolan geri sayım yayı
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                u_ = float(g_["u"])
                rr_ = 92
                rn_ = (255, 200, 90) if u_ < 0.75 else (90, 170, 255)
                img = _halka(img, (hx, hy), rr_ + 10, rn_, -1, 0.3 + 0.25 * u_)
                cv2.circle(img, (hx, hy), rr_, rn_, 6, LA)
                cv2.circle(img, (hx, hy), rr_ - 16, rn_, 3, LA)
                for q_ in range(6):
                    a_ = t * 1.8 + q_ * math.pi / 3
                    px_, py_ = hx + math.cos(a_) * (rr_ - 7), hy + math.sin(a_) * (rr_ - 7)
                    cv2.line(img, (int(px_ - 5), int(py_ - 6)), (int(px_ + 5), int(py_ + 6)), rn_, 2, LA)
                    cv2.line(img, (int(px_ + 5), int(py_ - 6)), (int(px_), int(py_)), rn_, 2, LA)
                cv2.ellipse(img, (hx, hy), (rr_ + 18, rr_ + 18), -90, 0, int(360 * u_), (255, 255, 255), 5, LA)
            elif g_["tur"] == "ucurtma":       # uçurtma: sallanan ince ip, renkli eşkenar dörtgen gövde, fiyonklu kuyruk
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                ort = ((x + hx) // 2 + int(14 * math.sin(t * 3)), (yy + hy) // 2 + 22)
                cv2.polylines(img, [np.array([(x, yy), ort, (hx, hy)], np.int32)], False, (240, 240, 245), 2, LA)
                a_ = math.atan2(hy - yy, hx - x)
                ux, uy = math.cos(a_), math.sin(a_)
                nx_, ny_ = -uy, ux
                ust = (hx + ux * 60, hy + uy * 60)
                alt = (hx - ux * 40, hy - uy * 40)
                sol_ = (hx + nx_ * 40, hy + ny_ * 40)
                sag_ = (hx - nx_ * 40, hy - ny_ * 40)
                renk_ = (40, 60, 230) if not g_.get("dal") else (30, 30, 255)
                for q_, rn_ in enumerate((renk_, (40, 200, 250))):
                    p3 = [ust, sol_ if q_ == 0 else sag_, alt]
                    cv2.fillPoly(img, [np.array(p3, np.int32)], rn_, LA)
                cv2.polylines(img, [np.array([ust, sol_, alt, sag_], np.int32)], True, (25, 25, 30), 3, LA)
                cv2.line(img, (int(ust[0]), int(ust[1])), (int(alt[0]), int(alt[1])), (25, 25, 30), 2, LA)
                kx_, ky_ = alt
                for q_ in range(4):                                       # kuyruk ve fiyonklar
                    nx2 = kx_ - ux * 22 + nx_ * 10 * math.sin(t * 8 + q_)
                    ny2 = ky_ - uy * 22 + ny_ * 10 * math.sin(t * 8 + q_)
                    cv2.line(img, (int(kx_), int(ky_)), (int(nx2), int(ny2)), (25, 25, 30), 2, LA)
                    cv2.ellipse(img, (int(nx2), int(ny2)), (7, 4), math.degrees(a_) + 90, 0, 360,
                                ((60, 200, 60), (40, 60, 230), (40, 200, 250), (200, 80, 40))[q_], -1, LA)
                    kx_, ky_ = nx2, ny2
            elif g_["tur"] == "odak":          # büyüteç ışını: topun önünde mercek, rakibe uzanan sarı ışık konisi, ısındıkça kızaran nokta + duman
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                isi = float(g_["isi"])
                aci_ = math.atan2(hy - yy, hx - x)
                lx, ly = int(x + math.cos(aci_) * (r + 26)), int(yy + math.sin(aci_) * (r + 26))
                nx_, ny_ = -math.sin(aci_), math.cos(aci_)
                kon = np.array([(lx + nx_ * 30, ly + ny_ * 30), (lx - nx_ * 30, ly - ny_ * 30), (hx, hy)], np.int32)
                kat = img.copy()
                cv2.fillPoly(kat, [kon], (120, 240, 255), LA)
                img = cv2.addWeighted(kat, 0.5 + 0.3 * isi, img, 0.5 - 0.3 * isi, 0)
                cv2.ellipse(img, (lx, ly), (24, 9), math.degrees(aci_) + 90, 0, 360, (240, 230, 200), -1, LA)    # mercek
                cv2.ellipse(img, (lx, ly), (24, 9), math.degrees(aci_) + 90, 0, 360, (40, 40, 45), 4, LA)
                rk_ = (int(120 * (1 - isi)), int(200 - 120 * isi), 255)
                img = _halka(img, (hx, hy), 10 + int(14 * isi), rk_, -1, 0.85)
                if isi > 0.5:
                    for q_ in range(3):
                        yk = (t * 1.5 + q_ / 3) % 1.0
                        img = _halka(img, (hx + int(8 * math.sin(t * 5 + q_)), hy - int(60 * yk)), 8 + int(10 * yk), (150, 150, 155), -1,
                                     0.45 * (1 - yk))
            elif g_["tur"] == "kafes":         # kafes sonra, dövüşçülerin üstüne çizilir (içerideki parmaklık arkasında görünsün)
                pass
            elif g_["tur"] == "ruh_bag":       # ruh zinciri: iki top arasında dalgalanan mor halkalı zincir
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                n_ = max(4, int(math.hypot(hx - x, hy - yy) / 26))
                for q_ in range(n_ + 1):
                    f_ = q_ / n_
                    sx = x + (hx - x) * f_ + math.sin(f_ * 9 + q_) * 6
                    sy = yy + (hy - yy) * f_ + math.cos(f_ * 7 + q_) * 6
                    cv2.ellipse(img, (int(sx), int(sy)), (11, 6), math.degrees(math.atan2(hy - yy, hx - x)) + (90 if q_ % 2 else 0),
                                0, 360, (200, 60, 170), 4, LA)
                    cv2.ellipse(img, (int(sx), int(sy)), (11, 6), math.degrees(math.atan2(hy - yy, hx - x)) + (90 if q_ % 2 else 0),
                                0, 360, (255, 170, 240), 1, LA)
                img = _halka(img, (hx, hy), 48, (220, 90, 200), 3, 0.7)
            elif g_["tur"] == "kanca" and k.get("id") == "lifeguard":     # cankurtaran simidi: kalın ip, ucunda kırmızı-beyaz simit
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                cv2.line(img, (x, yy), (hx, hy), (60, 90, 120), 6, LA)
                cv2.line(img, (x, yy), (hx, hy), (170, 210, 230), 3, LA)
                for q_ in range(4):
                    cv2.ellipse(img, (hx, hy), (30, 30), 0, q_ * 90, q_ * 90 + 90, (40, 40, 220) if q_ % 2 == 0 else (245, 245, 245), 14, LA)
                cv2.circle(img, (hx, hy), 37, (30, 30, 30), 2, LA)
                cv2.circle(img, (hx, hy), 23, (30, 30, 30), 2, LA)
            elif g_["tur"] == "kanca" and k.get("id") == "fisherman":     # olta: ince misina, şamandıra, iğne
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                cv2.line(img, (x, yy), (hx, hy), (240, 240, 240), 3, LA)
                mx_, my_ = (x + hx) // 2, (yy + hy) // 2
                cv2.circle(img, (mx_, my_), 13, (245, 245, 245), -1, LA)
                cv2.ellipse(img, (mx_, my_), (13, 13), 0, 180, 360, (40, 40, 220), -1, LA)
                cv2.circle(img, (mx_, my_), 13, (30, 30, 30), 2, LA)
                cv2.ellipse(img, (hx, hy + 10), (12, 14), 0, 0, 200, (200, 200, 210), 5, LA)
            elif g_["tur"] == "kanca":     # zincirli kanca
                hx, hy = int(g_["hp"][0]), int(g_["hp"][1])
                cv2.line(img, (x, yy), (hx, hy), (30, 30, 30), 12, LA)
                cv2.line(img, (x, yy), (hx, hy), (150, 160, 170), 5, LA)
                a_ = math.atan2(hy - yy, hx - x)
                for sg in (-1, 1):
                    q = (hx + math.cos(a_ + sg * 2.4) * 48, hy + math.sin(a_ + sg * 2.4) * 48)
                    cv2.line(img, (hx, hy), (int(q[0]), int(q[1])), (60, 60, 70), 13, LA)
                    cv2.line(img, (hx, hy), (int(q[0]), int(q[1])), (200, 210, 220), 6, LA)
                cv2.circle(img, (hx, hy), 16, (200, 210, 220), -1, LA)
                cv2.circle(img, (hx, hy), 16, (60, 60, 70), 4, LA)
            elif g_["tur"] == "kutu":
                ust_k = (resim_ust if resimli and resim_ust is not None else yy - r) - 40
                _kutu_ciz(img, x, int(ust_k), t, g_.get("secim"), g_.get("t", -9), g_.get("bek", 9.0))
        if f.get("insan", 0) > 0:
            koy(img, yazi("HUMAN FORM: x1.6 DMG", 26, (80, 80, 255), 4), x, yy - r - 50)
        if f.get("sus", 0) > 0:         # susturuldu: başının üstünde çarpı atılmış konuşma balonu
            bx_, by_ = x + int(r * 0.8), yy - r - 40
            cv2.ellipse(img, (bx_, by_), (34, 24), 0, 0, 360, (250, 250, 250), -1, LA)
            cv2.ellipse(img, (bx_, by_), (34, 24), 0, 0, 360, (30, 30, 30), 3, LA)
            cv2.fillPoly(img, [np.array([(bx_ - 14, by_ + 18), (bx_ - 24, by_ + 38), (bx_ - 2, by_ + 22)], np.int32)],
                         (250, 250, 250), LA)
            for sg in (-1, 1):
                cv2.line(img, (bx_ - 16, by_ - 12 * sg), (bx_ + 16, by_ + 12 * sg), (40, 40, 220), 5, LA)
        if f.get("kabarcik", 0) > 0:   # köpük baloncuğunun içinde: titreyen yarı saydam kabarcık, gökkuşağı parıltısı
            rb = int(r * (1.45 + 0.05 * math.sin(t * 18)))
            img = _halka(img, (x, yy), rb, (250, 220, 200), -1, 0.28)
            img = _halka(img, (x, yy), rb, (255, 235, 210), 5, 0.9)
            cv2.ellipse(img, (x, yy), (rb - 8, rb - 8), 0, 200, 250, (200, 150, 255), 4, LA)
            cv2.ellipse(img, (x - rb // 3, yy - rb // 3), (rb // 5, rb // 8), -40, 0, 360, (255, 255, 255), -1, LA)
        if f.get("yanma", 0) > 0:      # yanıyor: üstünde küçük alevler
            for j in range(5):
                fx_ = x + int((j - 2) * r * 0.35)
                h_ = r * (0.5 + 0.3 * math.sin(t * 25 + j * 1.7))
                cv2.fillPoly(img, [np.array([(fx_ - 10, yy - r * 0.2), (fx_ + 10, yy - r * 0.2), (fx_, yy - r * 0.2 - h_)],
                                            np.int32)], (30, 120, 255), LA)
                cv2.fillPoly(img, [np.array([(fx_ - 5, yy - r * 0.25), (fx_ + 5, yy - r * 0.25),
                                             (fx_, yy - r * 0.25 - h_ * 0.55)], np.int32)], (90, 220, 255), LA)
        if f.get("kanama", 0) > 0:     # kan damlaları
            rnd_ = np.random.default_rng(int(t * 8) + i * 7)
            for _ in range(4):
                q = (x + rnd_.uniform(-r, r), yy + rnd_.uniform(-r * 0.5, r) + (t * 120) % 30)
                cv2.ellipse(img, (int(q[0]), int(q[1])), (4, 7), 0, 0, 360, (30, 30, 200), -1, LA)
        if f.get("vahsi"):              # vahşi: kırmızı öfke halesi
            img = _halka(img, (x, yy), r + 16 + 4 * math.sin(t * 20), (30, 30, 220), 6, 0.6)
        if f.get("versiyon", 1) == 2:
            img = _halka(img, (x, yy), r + 12, (40, 30, 220), 5, 0.6)
            koy(img, yazi("2.0", 24, (60, 60, 255), 4), x + r, yy - r)
        if f.get("girdap", 0) > 0:      # dönerek çekiş: spiral çizgiler + rakibe çekim çizgileri
            for j in range(5):
                a_ = t * 14 + j * 2 * math.pi / 5
                cv2.ellipse(img, (x, yy), (r + 30 + j * 8, r + 30 + j * 8), math.degrees(a_), 0, 70, (255, 230, 200), 4, LA)
            if o_ is not None:
                for j in range(3):
                    ofs = (j - 1) * 18
                    cv2.line(img, (int(o_["p"][0]) + ofs, int(o_["p"][1])), (x + ofs // 2, yy), (230, 210, 180), 2, LA)
        if f["zehir"]:
            cv2.circle(img, (x, yy), r + 6, (190, 70, 170), 3, LA)
        if f["yavas"] > 0:
            cv2.circle(img, (x, yy), r + 4, (250, 220, 150), 4, LA)
        if f["donuk"] > 0 and kare["zaman"] <= 0:
            kat = img.copy()
            cv2.circle(kat, (x, yy), r + 4, (230, 210, 170), -1, LA)
            img = cv2.addWeighted(kat, 0.45, img, 0.55, 0)
        for s, st in zip(f["saldiri"], f["durum"]):
            if s["t"] == "defter" and st["sayac"] is not None:
                koy(img, yazi(f"{st['sayac']:.1f}", 40, (60, 60, 255), 6), x, yy - r - 40)
            if s["t"] == "isin" and st["hedef"]:
                cv2.circle(img, (x, yy), r + 14, tuple(int(c) for c in s.get("renk", k["renk"])), 5, LA)
        # can (top içinde, karakterin altında hap)
        for (bi, bmetin, byas) in ek.get("balon", []):     # konuşma balonu (karakterin başının üstünde)
            if bi == i:
                ust_b = (resim_ust if resimli and resim_ust is not None else yy - r)
                _balon_ciz(img, x, int(ust_b) - 6, bmetin, byas)
    for y_ in kare.get("yunus", []):
        p_, v_, t0 = y_[0], y_[1], y_[2]
        if len(y_) > 3 and y_[3] == "araba":
            img = _araba_ciz(img, p_, (v_, 0.0), t)
        elif len(y_) > 3 and y_[3] in ("taksi", "kargo"):
            img = _taksi_ciz(img, p_, v_, t, kargo=y_[3] == "kargo")
        else:
            _yunus_ciz(img, p_, v_, t, t0)
    # karanlık top: ışıklar söner, sadece toplar loş görünür; karanlık topun gözleri parlar
    for f_ in kare["f"]:
        g_k = next((st_["gor"] for st_ in f_.get("durum", []) if st_.get("gor") and st_["gor"].get("tur") == "karanlik"), None)
        if g_k and not f_.get("elendi"):
            u_ = max(0.0, min(1.0, g_k.get("u", 1.0)))
            mask = np.full(img.shape[:2], 0.82 * u_, np.float32)
            for o_ in kare["f"]:
                if not o_.get("elendi"):
                    cv2.circle(mask, (int(o_["p"][0]), int(o_["p"][1])), int(o_["r"] * 1.5), 0.35 * u_, -1, LA)
            from .arena import AY0 as _ay0, AS as _as
            mask[: max(0, _ay0 - 70)] = 0
            mask[_ay0 + _as + 70:] = 0
            mask = cv2.GaussianBlur(mask, (0, 0), 25)
            img = (img.astype(np.float32) * (1 - mask[..., None]) + np.array([30, 10, 15], np.float32) * mask[..., None]).astype(np.uint8)
            gx, gy, gr = int(f_["p"][0]), int(f_["p"][1]), int(f_["r"])
            for s_ in (-1, 1):
                img = _halka(img, (gx + s_ * int(gr * 0.32), gy - int(gr * 0.12)), gr * 0.22, (80, 80, 255), -1, 0.5 * u_)
                cv2.ellipse(img, (gx + s_ * int(gr * 0.32), gy - int(gr * 0.12)), (int(gr * 0.13), int(gr * 0.09)), 0, 0, 360,
                            (120, 140, 255), -1, LA)
            break
    for f_ in kare["f"]:                                       # zindancı kafesi: içerideki topun önünde
        for st_ in f_.get("durum", []):
            if st_.get("gor") and st_["gor"].get("tur") == "kafes":
                _kafes_ciz(img, st_["gor"])
            elif st_.get("gor") and st_["gor"].get("tur") == "kok" and st_["gor"].get("bagli"):   # kök druidi: rakibe sarılan kökler
                _kok_sar_ciz(img, st_["gor"], t)
            elif st_.get("gor") and st_["gor"].get("tur") == "carsaf":           # çamaşırcının çarşafı rakibin üstünde
                _carsaf_ciz(img, st_["gor"], t)
            elif st_.get("gor") and st_["gor"].get("tur") == "balon_bag":       # balon soytarısının balonları rakibin üstünde
                ox_, oy_ = st_["gor"]["O"]
                hedef_ = min((g for g in kare["f"] if g is not f_), key=lambda g: (g["p"][0] - ox_) ** 2 + (g["p"][1] - oy_) ** 2, default=None)
                if hedef_ is not None:
                    _balon_bag_ciz(img, st_["gor"], hedef_, t)
    # kısa efektler: POW!, dil darbesi, ışınlanma, kanca
    for x_ in kare.get("fx", []):
        yas = t - x_["t"]
        if x_["tur"] == "yazi" and yas < 1.1:
            koy(img, yazi(x_["yazi"], 34, (60, 230, 120), 5), x_["p"][0], x_["p"][1] - 120 - yas * 50,
                min(1.0, 0.5 + yas * 5), alfa=min(1.0, (1.1 - yas) / 0.3))
        if x_["tur"] == "pow":
            pass   # sade: "POW! / KA-POW!" çizgi roman yazıları kapalı
        elif x_["tur"] == "dil" and yas < 0.3 and x_["i"] < len(kare["f"]) and len(kare["f"]) > 1:
            a_ = kare["f"][x_["i"]]["p"]
            b_ = kare["f"][kare["f"][x_["i"]].get("hedef_i", 1 - x_["i"])]["p"]
            u = math.sin(math.pi * yas / 0.3)
            uc = np.array(a_) + (np.array(b_) - np.array(a_)) * u
            kid_ = kare["f"][x_["i"]]["k"].get("id", "")
            dr1, dr2, kal_ = {"whip": ((30, 60, 110), (60, 110, 170), 9), "barber": ((220, 220, 225), (250, 250, 250), 14),
                              "bats": ((40, 30, 40), (90, 80, 95), 10), "kraken": ((120, 50, 140), (190, 130, 210), 18),
                              "chainwarden": ((60, 60, 70), (170, 180, 190), 10),
                              "icecream": ((120, 120, 130), (215, 215, 225), 8),
                              "ringmaster": ((20, 20, 25), (70, 60, 50), 8),
                              "frog": ((90, 60, 200), (150, 130, 240), 12)}.get(kid_, ((90, 60, 200), (170, 150, 255), 16))
            _dokunac_ciz(img, a_, uc, t, dr1, dr2, kal_)
            cv2.circle(img, (int(uc[0]), int(uc[1])), 14, dr1, -1, LA)
        elif x_["tur"] == "ucak" and yas < x_.get("sure", 1.4):    # alçak uçan uçak (yukarıdan): gövde, kanatlar, gölge
            u = yas / x_.get("sure", 1.4)
            a_, b_ = np.array(x_["a"], float), np.array(x_["b"], float)
            p_ = a_ + (b_ - a_) * u
            d_ = (b_ - a_) / max(1e-6, float(np.linalg.norm(b_ - a_)))
            nrm = np.array([-d_[1], d_[0]])
            def P_(f, g, o=(0, 0)):
                q = p_ + d_ * f + nrm * g + np.array(o)
                return (int(q[0]), int(q[1]))
            img = _halka(img, P_(0, 0, (40, 70)), 70, (20, 20, 20), -1, 0.25)            # yerdeki gölge
            rr = tuple(int(c) for c in x_.get("renk", (200, 200, 210)))
            cv2.fillPoly(img, [np.array([P_(-80, 0), P_(-60, -14), P_(90, -10), P_(110, 0), P_(90, 10), P_(-60, 14)], np.int32)],
                         (210, 215, 220), LA)
            cv2.fillPoly(img, [np.array([P_(-10, 0), P_(-40, -110), P_(-10, -110), P_(40, 0), P_(-10, 110), P_(-40, 110)], np.int32)],
                         rr, LA)
            cv2.fillPoly(img, [np.array([P_(-80, 0), P_(-95, -40), P_(-70, -40), P_(-55, 0), P_(-70, 40), P_(-95, 40)], np.int32)],
                         rr, LA)
            cv2.circle(img, P_(80, 0), 8, (90, 60, 40), -1, LA)
        elif x_["tur"] == "balon_pat" and yas < 0.5:   # şişen top patladı: pembe şok halkası + saçılan lastik parçaları
            px_, py_ = int(x_["p"][0]), int(x_["p"][1])
            cv2.circle(img, (px_, py_), int(60 + yas * 520), (200, 150, 240), max(2, int(16 * (1 - yas / 0.5))), LA)
            for j_ in range(10):
                a_ = j_ * 0.628 + 0.3
                q_ = (int(px_ + math.cos(a_) * (40 + yas * 420)), int(py_ + math.sin(a_) * (40 + yas * 420)))
                cv2.ellipse(img, q_, (12, 6), math.degrees(a_) + yas * 600, 0, 360, (200, 150, 240), -1, LA)
        elif x_["tur"] == "kart" and yas < 1.0:    # hakem kartı: rakibin başının üstünde havaya kalkan sarı/kırmızı kart
            px_, py_ = int(x_["p"][0]), int(x_["p"][1]) - 120 - int(min(yas, 0.2) * 150)
            ren_ = (40, 40, 220) if x_.get("kirmizi") else (40, 210, 250)
            a_ = -12 + 24 * min(1.0, yas / 0.15)
            pts_ = cv2.boxPoints(((px_, py_), (64, 90), a_)).astype(np.int32)
            cv2.fillPoly(img, [pts_ + 4], (30, 30, 30), LA)
            cv2.fillPoly(img, [pts_], ren_, LA)
            cv2.polylines(img, [pts_], True, (25, 25, 25), 4, LA)
            if yas < 0.25:
                img = _halka(img, (px_, py_), 70 + yas * 240, (255, 255, 255), 5, 0.7 * (1 - yas / 0.25))
        elif x_["tur"] == "akor" and yas < 0.6:    # power-akor: mor-pembe şok halkaları, aralarında uçuşan notalar
            for k_ in range(3):
                u_ = yas / 0.6 - k_ * 0.2
                if 0 < u_ < 1:
                    img = _halka(img, x_["p"], 50 + u_ * x_.get("r", 360), (220, 80, 230), 12 * (1 - u_) + 3, 0.85 * (1 - u_))
            for k_ in range(6):
                a_ = k_ * 1.047 + 0.4
                q_ = (int(x_["p"][0] + math.cos(a_) * (60 + yas * 400)), int(x_["p"][1] + math.sin(a_) * (60 + yas * 400)))
                cv2.ellipse(img, q_, (10, 7), -25, 0, 360, (30, 30, 35), -1, LA)
                cv2.line(img, (q_[0] + 8, q_[1]), (q_[0] + 8, q_[1] - 28), (30, 30, 35), 3, LA)
        elif x_["tur"] == "davul" and yas < 0.6:    # savaş davulu: kalın turuncu şok halkaları, yer titrer
            for k_ in range(2):
                u_ = yas / 0.6 - k_ * 0.25
                if 0 < u_ < 1:
                    img = _halka(img, x_["p"], 50 + u_ * x_.get("r", 360), (40, 140, 255), 16 * (1 - u_) + 3, 0.9 * (1 - u_))
            img = _halka(img, x_["p"], 60, (40, 140, 255), -1, max(0.0, 0.5 - yas))
        elif x_["tur"] == "duduk" and yas < 0.6:    # bekçi düdüğü: dışa yayılan ses halkaları
            for k_ in range(3):
                u_ = yas / 0.6 - k_ * 0.18
                if 0 < u_ < 1:
                    img = _halka(img, x_["p"], 40 + u_ * x_.get("r", 360), (60, 220, 255), 9 * (1 - u_) + 2, 0.85 * (1 - u_))
        elif x_["tur"] == "flas" and yas < 0.35:     # fotoğraf flaşı: kısa beyaz parlama + ışın halkası
            a = 1 - yas / 0.35
            beyaz = np.full_like(img, 255)
            img = cv2.addWeighted(beyaz, 0.55 * a, img, 1 - 0.55 * a, 0)
            img = _halka(img, x_["p"], 30 + yas * x_.get("r", 380) * 2.5, (255, 255, 255), 14 * a + 1, 0.9 * a)
        elif x_["tur"] == "geri_sar" and yas < 0.6:    # zaman geri sarıldı: eski yollar boyunca mavi hayalet izi, saat halkası
            a = 1 - yas / 0.6
            iz_ = x_.get("iz", [])
            for j_, q in enumerate(iz_):
                img = _halka(img, (q[0], q[1]), 40, (255, 200, 120), -1, 0.35 * a * (j_ + 1) / max(1, len(iz_)))
            for q, rr in ((x_["a"], 70 + yas * 120), (x_["b"], 120 - yas * 80)):
                img = _halka(img, q, rr, (255, 210, 140), 6, 0.85 * a)
            bx_, by_ = int(x_["b"][0]), int(x_["b"][1])
            for k_ in range(12):
                aa = k_ * math.pi / 6
                cv2.line(img, (int(bx_ + math.cos(aa) * 92), int(by_ + math.sin(aa) * 92)),
                         (int(bx_ + math.cos(aa) * 104), int(by_ + math.sin(aa) * 104)), (255, 230, 180), 4, LA)
            aa = -yas * 25
            cv2.line(img, (bx_, by_), (int(bx_ + math.cos(aa) * 80), int(by_ + math.sin(aa) * 80)), (255, 240, 210), 5, LA)
        elif x_["tur"] == "isinlan" and yas < 0.45:
            for q, gec in ((x_["a"], 0.0), (x_["b"], 0.0)):
                a = 1 - yas / 0.45
                img = _halka(img, q, 40 + yas * 260, tuple(int(v) for v in _acik(tuple(int(c) for c in x_["renk"]), 0.6)),
                             10 * a + 1, 0.9 * a)
                cv2.line(img, (int(q[0]), int(q[1]) + 40), (int(q[0]), int(q[1]) - 160), (255, 250, 230), max(1, int(20 * a)), LA)
        elif x_["tur"] == "kanca" and yas < 0.4 and x_["i"] < len(kare["f"]):
            a_ = kare["f"][x_["i"]]["p"]
            cv2.line(img, (int(a_[0]), int(a_[1])), (int(x_["b"][0]), int(x_["b"][1])), (30, 30, 30), 5, LA)
            cv2.line(img, (int(a_[0]), int(a_[1])), (int(x_["b"][0]), int(x_["b"][1])), (170, 170, 180), 2, LA)
            cv2.circle(img, (int(x_["b"][0]), int(x_["b"][1])), 10, (150, 150, 160), -1, LA)
    # örs: vurunca altında örs + kıvılcım
    for i, f in enumerate(kare["f"]):
        yas = t - f.get("ors_t", -9)
        if 0 <= yas < 0.6:
            x, y = int(f["p"][0]), int(f["p"][1]) + int(f["r"]) + 8
            pts = np.array([(x - 46, y), (x + 46, y), (x + 30, y + 16), (x + 18, y + 16), (x + 24, y + 34), (x - 24, y + 34),
                            (x - 18, y + 16), (x - 30, y + 16)], np.int32)
            cv2.fillPoly(img, [pts], (70, 70, 80), LA)
            cv2.polylines(img, [pts], True, (20, 20, 20), 3, LA)
            if yas < 0.35:
                _kivilcim(img, (x, y), yas, int(f.get("ors_t", 0) * 100) + i, (80, 200, 255), 14, 600)
                img = _halka(img, (x, y), 20 + yas * 420, (80, 200, 255), 8 * (1 - yas / 0.35) + 1, 0.8)
    # güç açılınca / ULTIMATE: genişleyen parlak halka + ışın patlaması
    for yas, tur, i in ek.get("etki", []):
        if i not in (0, 1) or i >= len(kare["f"]):
            continue
        f = kare["f"][i]
        ev = f["k"].get("evreler") or []
        c = tuple(int(v) for v in ((ev[f["evre"]].get("aura") if ev and f["evre"] < len(ev) else None) or (60, 220, 255)))
        p = (int(f["p"][0]), int(f["p"][1]))
        if tur in ("evre", "ulti"):
            for j in range(2):
                yy_ = yas - j * 0.12
                if 0 <= yy_ < 0.6:
                    img = _halka(img, p, f["r"] + yy_ * 520, c, 14 * (1 - yy_ / 0.6) + 2, 0.85 * (1 - yy_ / 0.6))
            if yas < 0.4:
                _kivilcim(img, p, yas * 0.8, int(yas * 0) + i * 31 + int(t), c, 16, 700)
    # vuruş kıvılcımları (her hasar sayısında)
    for x, y, yz, t0, ozel in kare["yazi"]:
        yas = t - t0
        if 0 <= yas < 0.3 and ozel != "iyi":
            try:
                buyuk = abs(float(yz)) >= 12
            except ValueError:
                continue
            _kivilcim(img, (x, y + 30), yas, int(t0 * 1000) % 100000, (120, 240, 255), 14 if buyuk else 8, 640 if buyuk else 460)
            img = _halka(img, (x, y + 30), 12 + yas * 300, (255, 255, 255), 6 * (1 - yas / 0.3) + 1, 0.7)
    # ULTIMATE: arena çerçevesi o karakterin renginde parlar (arka plan değişmez)
    for f in kare["f"]:
        if f["ulti"] > 0:
            ev = f["k"].get("evreler") or []
            c = tuple(int(v) for v in ((ev[f["evre"]].get("aura") if ev and f["evre"] < len(ev) else None) or f["k"]["renk"]))
            nab = 0.5 + 0.5 * math.sin(t * 10)
            cv2.rectangle(img, (AX0 - 5, AY0 - 5), (AX0 + AS + 5, AY0 + AS + 5), c, int(8 + 6 * nab), LA)
            break
    # zaman durdu: arena gri (durduranlar renkli)
    if kare["zaman"] > 0:
        bolge = img[AY0:AY0 + AS, AX0:AX0 + AS]
        gri = cv2.cvtColor(cv2.cvtColor(bolge, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        gri = cv2.addWeighted(gri, 0.85, np.full_like(gri, (120, 90, 60)), 0.15, 0)
        maske = np.zeros((AS, AS), np.uint8)
        for f in kare["f"]:
            if f["donuk"] <= 0:
                cv2.circle(maske, (int(f["p"][0]) - AX0, int(f["p"][1]) - AY0), int(f["r"]) + 40, 255, -1)
        gri[maske > 0] = bolge[maske > 0]
        img[AY0:AY0 + AS, AX0:AX0 + AS] = gri
    for x, y, yz, t0, ozel in kare["yazi"]:
        yas = t - t0
        renk = (90, 255, 90) if ozel == "iyi" else (40, 220, 255) if ozel else (60, 60, 255)
        boy_ = 54 if ozel is True else 42
        try:
            sayi = float(yz)
            gos = max(1, int(round(abs(sayi) * GOSTER_KAT)))
            yz = f"{'+' if sayi > 0 else '-'}{gos}"
            boy_ += min(24, gos // 8)            # büyük vuruş, büyük sayı
        except ValueError:
            pass
        # elastik "pop": küçükten fırlar, büyüyüp yerine oturur, sonra süzülüp kaybolur
        if yas < 0.09:
            pop = 0.4 + 1.3 * yas / 0.09
        elif yas < 0.25:
            pop = 1.7 - 0.7 * (yas - 0.09) / 0.16
        else:
            pop = 1.0
        egri = 1 - (1 - min(1.0, yas / 0.7)) ** 2
        koy(img, yazi(yz, boy_, renk, 7), x + math.sin(t0 * 37) * 18 * egri, y - egri * 90, pop,
            alfa=1.0 if yas < 0.6 else max(0.0, 1 - (yas - 0.6) / 0.3))
        if ozel is True and yas < 0.7:       # kritik vuruş
            koy(img, yazi("CRIT!", 34, (40, 230, 255), 6), x, y - 48 - yas * 80, 1.0 + max(0.0, 0.3 - yas))
    sars = ek.get("sars", 0.0)
    if sars > 0:
        rnd = np.random.default_rng(int(t * 1000))
        dx, dy = (rnd.uniform(-1, 1, 2) * 14 * sars).astype(int)
        bol = img[AY0 - 12:AY0 + AS + 12, AX0 - 12:AX0 + AS + 12]
        img[AY0 - 12:AY0 + AS + 12, AX0 - 12:AX0 + AS + 12] = np.roll(bol, (dy, dx), (0, 1))
    flas = ek.get("flas", 0.0)
    if flas > 0:
        bol = img[AY0:AY0 + AS, AX0:AX0 + AS]
        img[AY0:AY0 + AS, AX0:AX0 + AS] = cv2.addWeighted(bol, 1 - flas, np.full_like(bol, 255), flas, 0)
    if len(kare["f"]) > 2:
        _ust_panel_cok(img, kare, adlar, ek)
    else:
        _ust_panel(img, kare, adlar, seri, ust, ek)
    return img


ETIKET = {"pingpong": "RALLY", "kirpi": "SPIKE ROLL", "ters": "UPSIDE DOWN", "carsaf": "WET SHEET", "delik": "PUTT PUTT", "harita": "MAP FOLD", "terazi": "JUST SCALES", "dedektif": "CLUE HUNT", "bukalemun": "COLOR SHIFT", "yay": "TRIPLE BOUNCE", "kaleci": "FLYING SAVE", "vergi": "TAX BILL", "supur": "BIG SWEEP", "sancak": "WAR BANNER", "halter": "BARBELL SLAM", "kurma": "WIND UP", "hiz_cal": "SPEED STEAL", "eskrim": "EN GARDE", "misir": "HOT KERNELS", "cambaz": "TRIP WIRE", "isik": "RED LIGHT", "matrus": "NESTED SHELLS", "hipnoz": "SLEEPWALK", "kaleydo": "DIZZY MIRRORS", "kum_saati": "SAND RECALL", "hap": "PILL MIX", "ay_evre": "MOON PHASES", "kok": "GRASPING ROOTS", "tokmak": "COURT CIRCLE", "surpriz": "SURPRISE BOXES", "fener_kule": "SWEEPING LIGHT", "sorf": "BIG WAVE", "isteka": "CUE STRIKE", "balon_bag": "BALLOON LIFT", "fanus": "GLASS DOME", "yapboz": "PUZZLE LOCK", "l_atla": "L-LEAP", "damga": "SPECIAL DELIVERY", "kure": "SNOW DOME", "kutup": "POLARITY", "saat": "HEAVY TIME", "turna": "PAPER CRANES", "hortum": "SAND TWISTER", "ocak": "COZY FIRE", "portal": "TWIN PORTALS", "kazi_bul": "DIG UP", "golge_iz": "SHADOW TRAIL", "takimyildiz": "STAR TRIANGLE", "gorunmez_kutu": "INVISIBLE BOX", "yumak": "WOOL TRAIL", "kafein": "ESPRESSO RUSH", "sik": "SOAK UP", "bicak_halka": "BLADE WALTZ", "hava_durumu": "FORECAST", "aycicek": "SEED TURRETS", "gelgit": "TIDAL WAVE", "kumbara": "COIN RUSH", "sarkac": "PENDULUM", "hokkabaz": "JUGGLE", "rune": "DOOM RUNE", "ucurtma": "KITE DIVE", "odak": "SUN FOCUS", "kafes": "IRON CAGE", "ruh_bag": "SOUL CHAIN", "yoyo": "YOYO SNAP", "topac": "FULL SPIN", "ufle": "GALE BLOW", "yercekimi": "GRAVITY FLIP", "geri_sar": "TIME REWIND", "kart": "YELLOW CARD", "karanlik": "LIGHTS OUT", "trambolin": "TRAMPOLINES", "kabuk": "SHELL SPIN", "meditasyon": "MEDITATION", "sisir": "PUFF UP", "kukla": "PUPPET STRINGS", "disko": "DISCO LIGHTS", "lazer_cit": "LASER FENCE", "sustur": "SILENCE", "yarik": "EARTH SPLIT", "patates": "HOT POTATO", "bulut_cagir": "PERSONAL RAIN", "hava_saldiri": "AIR STRIKE", "kazi": "BURROW", "tampon": "BUMPERS", "flas": "CAMERA FLASH", "tasma": "CHAIN BIND", "yer_degis": "SWAP", "ag_duvar": "WEB SLINGER", "salin": "SYMBIOTE", "sicra": "LEAP SMASH", "karga": "RAVENS", "kanca": "GRAPPLE",
          "gok_inis": "THUNDER STRIKE", "bekle_isinlan": "BLINK", "dil": "TONGUE", "araba": "BATMOBILE", "bicak": "MELEE", "mermi": "RANGED", "ray": "RAILS + TRAIN", "alan": "AREA BLAST", "temas": "CONTACT",
          "iz": "TRAIL", "isin": "BEAM", "cekim": "GRAVITY", "miknatis": "MAGNET", "kalkan": "SHIELD", "klon": "SUMMONER",
          "diken_duvar": "WALL SPIKES", "zaman": "TIME STOP", "isinlan": "TELEPORT", "iyiles": "HEALER", "kopya": "COPYCAT",
          "zar": "RANDOM POWER", "duvar": "BUILDER", "mayin": "MINES", "defter": "DOOM COUNTDOWN",
          "zincir_bicak": "EMBER BLADES", "balta_at": "FROST AXE", "ofke_formu": "EMBER FORM", "kanca_cek": "CHAIN HOOK"}


@lru_cache(maxsize=64)
def _portre(kid: str, boyut: int = 150, form2: bool = False) -> np.ndarray:
    """Panel için yuvarlak portre (BGRA): resmi varsa yüz bölgesi, yoksa çizim kafa."""
    import cv2
    from .arena import kadro
    k = kadro().get(kid)
    if form2 and k and k.get("gor2"):            # ikinci hal portresi
        k = {**k, "gor": k["gor2"]}
    tuval = np.zeros((boyut, boyut, 3), np.uint8)
    c = tuple(int(v) for v in k["renk"]) if k else (120, 120, 120)
    yy, xx = np.mgrid[0:boyut, 0:boyut].astype(np.float32)
    m = np.clip(np.hypot(xx - boyut / 2, yy - boyut / 2) / (boyut / 2), 0, 1)[..., None]
    tuval[:] = (np.array(_acik(c, 0.35), np.float32) * (1 - m) + np.array(_koyu(c, 0.5), np.float32) * m).astype(np.uint8)
    yol = _resim_yolu(k) if k else None
    if yol is not None and _resim_yukle(str(yol)) is not None:
        im = _resim_yukle(str(yol))
        h, w = im.shape[:2]
        kare_ = min(w, int(h * 0.62))
        x0 = max(0, (w - kare_) // 2)
        yuz = im[0:kare_, x0:x0 + kare_]
        yuz = cv2.resize(yuz, (int(boyut * 1.05), int(boyut * 1.05)), interpolation=cv2.INTER_AREA)
        d = (yuz.shape[0] - boyut) // 2
        yuz = yuz[d:d + boyut, d:d + boyut]
        if _resim_yonu(k, yol) == "sol":
            yuz = yuz[:, ::-1]
        a = yuz[:, :, 3:4].astype(np.float32) / 255
        tuval = (yuz[:, :, :3] * a + tuval * (1 - a)).astype(np.uint8)
    elif k:
        karakter_ciz(tuval, k, boyut // 2, boyut // 2 + 8, int(boyut * 0.4))
    alfa = (np.clip(boyut / 2 - np.hypot(xx - boyut / 2, yy - boyut / 2), 0, 1) * 255).astype(np.uint8)
    return np.dstack([tuval, alfa])


def _can_renk(oran):
    """Can barı rengi: yeşil -> sarı -> turuncu -> kırmızı."""
    duraklar = [(0.0, (80, 80, 235)), (0.3, (70, 160, 250)), (0.6, (90, 210, 245)), (1.0, (120, 215, 95))]
    for (o0, c0), (o1, c1) in zip(duraklar, duraklar[1:]):
        if oran <= o1:
            u = (oran - o0) / max(1e-6, o1 - o0)
            return tuple(int(c0[j] + (c1[j] - c0[j]) * u) for j in range(3))
    return duraklar[-1][1]


@lru_cache(maxsize=16)
def _hap_geo(w: int, h: int, yuk: int, pad: int, K: int):
    yy, xx = np.mgrid[0:h * K, 0:w * K].astype(np.float32)
    r = yuk / 2 * K
    cx0, cx1, cy = (pad * K + r), (w * K - pad * K - r), h * K / 2

    def hap(ekle=0.0):
        dx = np.maximum(0, np.maximum(cx0 - xx, xx - cx1))
        return np.clip(r + ekle - np.sqrt(dx ** 2 + (yy - cy) ** 2) + 0.5, 0, 1)
    return xx, yy, hap(pad * K * 0.75), hap(), r, cy


@lru_cache(maxsize=384)
def _hap_katman(w: int, h: int, yuk: int, pad: int, sol: bool, renk: tuple, oran_q: int, iz_q: int):
    """Can barının tek katmanı (2x çizilip küçültülür): A = saydamlık, P = önceden çarpılmış renk.
    Sonuç = zemin * (1 - A) + P. Oranlar 1/1000 adımlı: aynı can değerinde önbellekten gelir."""
    import cv2
    K = 2
    xx, yy, dis, ic, r, cy = _hap_geo(w, h, yuk, pad, K)
    oran, iz_oran = oran_q / 1000, iz_q / 1000
    A = dis * 0.55                                                       # koyu yarı saydam zemin
    P = np.array([20, 16, 14], np.float32) * A[..., None]
    sol_x, sag_x = pad * K, w * K - pad * K

    def dilim(a, b):
        lo, hi = (sol_x + (sag_x - sol_x) * a, sol_x + (sag_x - sol_x) * b) if sol else \
                 (sag_x - (sag_x - sol_x) * b, sag_x - (sag_x - sol_x) * a)
        return ((xx >= lo) & (xx <= hi)).astype(np.float32) * ic

    def ekle(A, P, m, renk_):
        return A + m - A * m, P * (1 - m[..., None]) + np.array(renk_, np.float32) * m[..., None]
    if iz_oran > oran:
        A, P = ekle(A, P, dilim(oran, iz_oran) * 0.85, (240, 240, 245))
    if oran > 0:
        m = dilim(0, oran)
        A, P = ekle(A, P, m, renk)
        A, P = ekle(A, P, m * (yy < cy - r * 0.15) * 0.22, (255, 255, 255))   # üstte hafif parlaklık
    A = cv2.resize(A, (w, h), interpolation=cv2.INTER_AREA)
    P = cv2.resize(P, (w, h), interpolation=cv2.INTER_AREA)
    return 1 - A, P


def _hap_bar(img, x0, y0, x1, y1, oran, iz_oran, renk, sol) -> None:
    """Yuvarlak uçlu can barı: koyu yarı saydam zemin, yumuşak renkli dolgu, hafif parlak üst şerit,
    yeni yenen hasar beyaz iz olarak kalır. 2x çizilip küçültülür (kenarlar pürüzsüz); katman önbellekten."""
    pad = 4
    bx0, by0, bx1, by1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    roi = img[by0:by1, bx0:bx1]
    h, w = roi.shape[:2]
    oran_q = int(round(min(1.0, max(0.0, oran)) * 1000))
    iz_q = int(round(min(1.0, max(0.0, iz_oran)) * 1000))
    kalan, P = _hap_katman(w, h, y1 - y0, pad, bool(sol), tuple(int(v) for v in renk), oran_q, iz_q)
    img[by0:by1, bx0:bx1] = np.clip(roi * kalan[..., None] + P, 0, 255).astype(np.uint8)


YETENEK_SERIDI = False   # barların altında kayan yetenek adı (kalabalık yapıyordu, kapalı)
KONUSMA_BALONU = False   # karakterlerin üstündeki konuşma balonları (kalabalık yapıyordu, kapalı)


def _yuvarlak_kutu_ciz(img, x0, y0, x1, y1, r, renk, kalin=-1, alfa=1.0) -> None:
    """Yuvarlak köşeli kutu (dolu ya da çerçeve); alfa < 1 ise yarı saydam."""
    import cv2
    LA = cv2.LINE_AA
    if alfa < 1:                       # yarı saydam: yalnız kutunun bölgesini kopyala ve karıştır (tüm kare değil)
        pay = max(3, kalin) + 2
        bx0, by0 = max(0, x0 - pay), max(0, y0 - pay)
        bx1, by1 = min(img.shape[1], x1 + pay + 1), min(img.shape[0], y1 + pay + 1)
        if bx0 >= bx1 or by0 >= by1:
            return
        alt = img[by0:by1, bx0:bx1]
        ust = np.ascontiguousarray(alt)
        _yuvarlak_kutu_ciz(ust, x0 - bx0, y0 - by0, x1 - bx0, y1 - by0, r, renk, kalin, 1.0)
        img[by0:by1, bx0:bx1] = cv2.addWeighted(ust, alfa, alt, 1 - alfa, 0)
        return
    hedef = img
    if kalin < 0:
        cv2.rectangle(hedef, (x0 + r, y0), (x1 - r, y1), renk, -1, LA)
        cv2.rectangle(hedef, (x0, y0 + r), (x1, y1 - r), renk, -1, LA)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            cv2.circle(hedef, (cx, cy), r, renk, -1, LA)
    else:
        for a, b in (((x0 + r, y0), (x1 - r, y0)), ((x0 + r, y1), (x1 - r, y1)), ((x0, y0 + r), (x0, y1 - r)),
                     ((x1, y0 + r), (x1, y1 - r))):
            cv2.line(hedef, a, b, renk, kalin, LA)
        for (cx, cy), bas in (((x0 + r, y0 + r), 180), ((x1 - r, y0 + r), 270), ((x1 - r, y1 - r), 0), ((x0 + r, y1 - r), 90)):
            cv2.ellipse(hedef, (cx, cy), (r, r), 0, bas, bas + 90, renk, kalin, LA)


def _siradaki_bandi(img, to) -> None:
    """Maç sonu çağrısı: kırmızı-turuncu yuvarlak hap, iki satır (büyük soru + küçük çağrı), nabız ve zıplayan ok."""
    import cv2
    LA = cv2.LINE_AA
    nab = 0.5 + 0.5 * math.sin(to * 7)
    ust_y = yazi("WHO SHOULD FIGHT NEXT?", 58, (255, 255, 255), 8, (30, 20, 60))
    alt_y = yazi("WRITE IT IN THE COMMENTS", 38, (40, 225, 255), 6, (30, 20, 60))
    bw = max(ust_y.shape[1], alt_y.shape[1]) + 90
    bw = min(bw, W - 40)
    bh = 150
    x0, y0 = W // 2 - bw // 2, 1480     # Instagram alt yazısının üstünde kalsın
    by0, by1 = y0 - 16, y0 + bh + 17                    # parıltı yalnız bandın içinde: tüm kareyi kopyalama
    kat = img[by0:by1].copy()
    _yuvarlak_kutu_ciz(kat, x0 - 10, y0 - 10 - by0, x0 + bw + 10, y0 + bh + 10 - by0, 60, (60, 60, 255))
    img[by0:by1] = cv2.addWeighted(kat, 0.25 + 0.25 * nab, img[by0:by1], 0.75 - 0.25 * nab, 0)
    _yuvarlak_kutu_ciz(img, x0, y0 + 6, x0 + bw, y0 + bh + 6, 54, (20, 15, 60))                     # gölge
    _yuvarlak_kutu_ciz(img, x0, y0, x0 + bw, y0 + bh, 54, (50, 40, 215))
    _yuvarlak_kutu_ciz(img, x0 + 6, y0 + 6, x0 + bw - 6, y0 + bh // 2, 48, (80, 80, 245), -1, 0.5)   # üst parlaklık
    _yuvarlak_kutu_ciz(img, x0, y0, x0 + bw, y0 + bh, 54, (255, 255, 255), 5)
    olc = min(1.0, (bw - 60) / max(1, ust_y.shape[1]))
    koy(img, ust_y, W / 2, y0 + 52, olc * (1 + 0.03 * nab))
    koy(img, alt_y, W / 2, y0 + 112, min(1.0, (bw - 60) / max(1, alt_y.shape[1])))
    oy = y0 + bh + 22 + int(abs(math.sin(to * 6)) * 16)
    pts = np.array([(W // 2 - 30, oy), (W // 2 + 30, oy), (W // 2, oy + 34)], np.int32)
    cv2.fillPoly(img, [pts + np.array([0, 4])], (20, 15, 15), LA)
    cv2.fillPoly(img, [pts], (255, 255, 255), LA)


def _anket_seridi(img, to, adlar, renkler, alfa=1.0) -> None:
    """Maç boyunca altta küçük anket: "KİM KAZANIR? YORUMA YAZ" + iki oyuncunun renkli hapı (yorum getirir)."""
    import cv2
    if alfa <= 0.02:
        return
    tam = alfa >= 0.999
    kat = img if tam else img.copy()          # tam görünürken doğrudan çiz: kare kopyası ve karıştırma yok
    bas_y = yazi("WHO WINS? VOTE IN THE COMMENTS", 34, (255, 255, 255), 5, (20, 20, 30))
    # Instagram'ın alt yazı/kullanıcı adı alanının ÜSTÜNDE kalsın (en alttaki ~250 px görünmez)
    koy(kat, bas_y, W / 2, 1618, min(1.0, (W - 80) / max(1, bas_y.shape[1])))
    hy0, hy1 = 1648, 1726
    for i in (0, 1):
        c = tuple(int(v) for v in renkler[i])
        nab = 0.5 + 0.5 * math.sin(to * 5 + i * math.pi)
        x0, x1 = (60, W // 2 - 70) if i == 0 else (W // 2 + 70, W - 60)
        _yuvarlak_kutu_ciz(kat, x0, hy0 + 5, x1, hy1 + 5, 39, (15, 12, 12))
        _yuvarlak_kutu_ciz(kat, x0, hy0, x1, hy1, 39, _koyu(c, 0.75))
        _yuvarlak_kutu_ciz(kat, x0 + 18, hy0 + 6, x1 - 18, (hy0 + hy1) // 2, 16, _acik(c, 0.3), -1, 0.4)   # parlak üst şerit
        _yuvarlak_kutu_ciz(kat, x0, hy0, x1, hy1, 39, (255, 255, 255), 3 + int(2 * nab))
        ad_y = yazi(adlar[i], 44, (255, 255, 255), 6, (20, 20, 30))
        koy(kat, ad_y, (x0 + x1) / 2, (hy0 + hy1) / 2, min(1.0, (x1 - x0 - 40) / max(1, ad_y.shape[1])))
    cv2.circle(kat, (W // 2, (hy0 + hy1) // 2), 46, (20, 20, 30), -1, cv2.LINE_AA)
    cv2.circle(kat, (W // 2, (hy0 + hy1) // 2), 46, (60, 200, 255), 4, cv2.LINE_AA)
    ya = yazi("OR", 30, (60, 200, 255), 4, (20, 20, 30))
    koy(kat, ya, W / 2, (hy0 + hy1) / 2, min(1.0, 74 / max(1, ya.shape[1])))
    if not tam:
        y0_, y1_ = 1560, 1780                 # şerit yalnız bu bantta: tüm kareyi karıştırma
        img[y0_:y1_] = cv2.addWeighted(kat[y0_:y1_], alfa, img[y0_:y1_], 1 - alfa, 0)


def _anket_seridi_cok(img, to, adlar, renkler, elendi, alfa=1.0) -> None:
    """3-4 kişilik kapışmada altta anket: "KİM KAZANIR? YORUMA YAZ" + 2x2 renkli isim hapları; elenenin hapı
    sönük ve üstü çizik (izleyici kendi tahminini takip etsin, yorum yazsın)."""
    import cv2
    if alfa <= 0.02:
        return
    tam = alfa >= 0.999
    kat = img if tam else img.copy()
    bas_y = yazi("WHO WINS? VOTE IN THE COMMENTS", 32, (255, 255, 255), 5, (20, 20, 30))
    koy(kat, bas_y, W / 2, 1582, min(1.0, (W - 80) / max(1, bas_y.shape[1])))
    n = len(adlar)
    for i in range(n):
        sat, sut = divmod(i, 2)
        tek_son = n % 2 == 1 and i == n - 1        # 3 kişide sonuncusu ortada
        if tek_son:
            x0, x1 = W // 2 - 230, W // 2 + 230
        else:
            x0, x1 = (60, W // 2 - 20) if sut == 0 else (W // 2 + 20, W - 60)
        y0 = 1610 + sat * 72
        y1 = y0 + 60
        c = tuple(int(v) for v in renkler[i])
        dus = bool(elendi[i]) if i < len(elendi) else False
        if dus:
            c = (90, 90, 90)
        nab = 0.0 if dus else 0.5 + 0.5 * math.sin(to * 5 + i * 1.7)
        _yuvarlak_kutu_ciz(kat, x0, y0 + 4, x1, y1 + 4, 30, (15, 12, 12))
        _yuvarlak_kutu_ciz(kat, x0, y0, x1, y1, 30, _koyu(c, 0.75))
        if not dus:
            _yuvarlak_kutu_ciz(kat, x0 + 14, y0 + 5, x1 - 14, (y0 + y1) // 2, 12, _acik(c, 0.3), -1, 0.4)
        _yuvarlak_kutu_ciz(kat, x0, y0, x1, y1, 30, (255, 255, 255) if not dus else (150, 150, 150), 2 + int(2 * nab))
        ad_y = yazi(adlar[i], 36, (255, 255, 255) if not dus else (170, 170, 170), 5, (20, 20, 30))
        koy(kat, ad_y, (x0 + x1) / 2, (y0 + y1) / 2, min(1.0, (x1 - x0 - 36) / max(1, ad_y.shape[1])))
        if dus:
            cv2.line(kat, (x0 + 24, (y0 + y1) // 2), (x1 - 24, (y0 + y1) // 2), (40, 40, 230), 6, cv2.LINE_AA)
    if not tam:
        y0_, y1_ = 1540, 1790
        img[y0_:y1_] = cv2.addWeighted(kat[y0_:y1_], alfa, img[y0_:y1_], 1 - alfa, 0)


@lru_cache(maxsize=32)
def _kart_dolgu(pts_t: tuple, renk_dis: tuple, renk_ic: tuple, sol: bool, alfa: float):
    import cv2
    pts = np.array(pts_t, np.int32).reshape(-1, 2)
    x0, y0 = pts[:, 0].min(), pts[:, 1].min()
    x1, y1 = pts[:, 0].max(), pts[:, 1].max()
    w, h = x1 - x0, y1 - y0
    u = np.linspace(0, 1, w, dtype=np.float32)
    if not sol:
        u = u[::-1]
    u = u ** 1.3
    grad = (np.array(renk_dis, np.float32)[None, :] * (1 - u[:, None]) + np.array(renk_ic, np.float32)[None, :] * u[:, None])
    grad = np.repeat(grad[None], h, axis=0)
    dikey = np.linspace(1.12, 0.82, h, dtype=np.float32)[:, None, None]       # üstten hafif aydınlık
    grad = np.clip(grad * dikey, 0, 255).astype(np.uint8)
    m = np.zeros((h, w), np.uint8)
    cv2.fillPoly(m, [pts - np.array([x0, y0])], 255, cv2.LINE_AA)
    return grad, (m.astype(np.float32) / 255 * alfa)


def _kart_ciz(img, pts, renk_dis, renk_ic, sol, alfa=0.9) -> None:
    """Eğik kenarlı oyuncu kartı: portre tarafında oyuncunun koyu rengi, ortaya doğru lacivert-siyaha geçer."""
    import cv2
    LA = cv2.LINE_AA
    x0, y0 = pts[:, 0].min(), pts[:, 1].min()
    x1, y1 = pts[:, 0].max(), pts[:, 1].max()
    grad, a = _kart_dolgu(tuple(int(v) for v in pts.ravel()), tuple(int(v) for v in renk_dis),
                          tuple(int(v) for v in renk_ic), bool(sol), round(float(alfa), 3))   # her karede aynı
    ix0, iy0, ix1, iy1 = max(0, x0), max(0, y0), min(img.shape[1], x1), min(img.shape[0], y1)   # ekrandan taşarsa kırp
    if ix0 < ix1 and iy0 < iy1:
        sl = (slice(iy0 - y0, iy1 - y0), slice(ix0 - x0, ix1 - x0))
        aa = np.ascontiguousarray(a[sl])
        img[iy0:iy1, ix0:ix1] = cv2.blendLinear(np.ascontiguousarray(img[iy0:iy1, ix0:ix1]),
                                                np.ascontiguousarray(grad[sl]), 1 - aa, aa)
    cv2.polylines(img, [pts], True, (20, 16, 14), 4, LA)
    cv2.polylines(img, [pts + np.array([0, 0])], True, _acik(renk_dis, 0.55), 2, LA)


def _yildiz(merkez, r_dis, r_ic, n, aci0=0.0):
    cx, cy = merkez
    pts = []
    for j in range(n * 2):
        r = r_dis if j % 2 == 0 else r_ic
        a = aci0 + j * math.pi / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return np.array(pts, np.int32)


def _ust_panel(img, kare, adlar, seri, ust, ek=None) -> None:
    """Dövüş oyunu paneli: iki eğik oyuncu kartı (renk geçişli), taşan büyük portreler, kalın bölmeli can barı,
    isim, değişen güç rozeti ve ortada parlayan yıldızlı VS amblemi."""
    import cv2
    LA = cv2.LINE_AA
    ek = ek or {}
    f0, f1 = kare["f"][0], kare["f"][1]
    t = kare["t"]
    Y = 300
    orta = W // 2
    for i, f in enumerate((f0, f1)):
        k = f["k"]
        c = tuple(int(v) for v in k["renk"])
        sol = i == 0
        sg = -1 if sol else 1
        # kart
        if sol:
            pts = np.array([(24, 222), (orta - 46, 222), (orta - 82, 382), (24, 382)], np.int32)
        else:
            pts = np.array([(orta + 46, 222), (W - 24, 222), (W - 24, 382), (orta + 82, 382)], np.int32)
        sars_k = f["sars"] > 0.1
        _kart_ciz(img, pts, _koyu(c, 0.55) if not sars_k else (40, 40, 160), (36, 24, 20), sol, 0.9)
        # portre: karttan taşar, oyuncu renginde parlayan halka
        px = 116 if sol else W - 116
        sarsil = int(np.random.uniform(-5, 5)) if sars_k else 0
        img[:] = _halka(img, (px, Y), 100, _acik(c, 0.3), -1, 0.35)
        cv2.circle(img, (px, Y), 94, (18, 15, 15), -1, LA)
        cv2.circle(img, (px, Y), 88, _acik(c, 0.15), -1, LA)
        koy(img, _portre(k["id"], 172, f.get("form2", 0) > 0), px + sarsil, Y)
        if sars_k:
            img[:] = _halka(img, (px, Y), 86, (60, 60, 255), -1, 0.35)
        cv2.circle(img, (px, Y), 88, (255, 255, 255), 6, LA)
        cv2.circle(img, (px, Y), 94, (18, 15, 15), 3, LA)
        # can barı: kalın, yuvarlak uçlu, %10'luk bölmeli
        x0, x1 = (226, orta - 92) if sol else (orta + 92, W - 226)
        y0, y1 = Y - 22, Y + 22
        oran = max(0.0, f["can"]) / max(1.0, f.get("maxcan", 100))
        iz = (ek.get("can_iz") or [None, None])[i]
        iz_oran = max(oran, (iz / max(1.0, f.get("maxcan", 100))) if iz is not None else oran)
        _hap_bar(img, x0, y0, x1, y1, oran, iz_oran, _can_renk(oran), sol)
        dolu = (x1 - x0) * oran                    # bölme çizgileri sadece dolu kısımda, sayının üstünde değil
        for j in range(1, 10):
            d_ = (x1 - x0) * j / 10
            if d_ >= dolu - 4 or d_ < 92:
                continue
            bx = int(x0 + d_) if sol else int(x1 - d_)
            cv2.line(img, (bx, y0 + 8), (bx, y1 - 8), _koyu(_can_renk(oran), 0.45), 2, LA)
        if 0 < oran < 0.25:      # can azaldı: bar kırmızı nabız gibi atar
            nab = 0.5 + 0.5 * math.sin(t * 11)
            kat = img.copy()
            hh = (y1 - y0) // 2 + 8
            for yk in (y0 - 8, y1 + 8):
                cv2.line(kat, (x0 - 8 + hh, yk), (x1 + 8 - hh, yk), (40, 40, 255), 5, LA)
            cv2.ellipse(kat, (x0 - 8 + hh, (y0 + y1) // 2), (hh, hh), 0, 90, 270, (40, 40, 255), 5, LA)
            cv2.ellipse(kat, (x1 + 8 - hh, (y0 + y1) // 2), (hh, hh), 0, -90, 90, (40, 40, 255), 5, LA)
            by0, by1 = max(0, y0 - 20), y1 + 20          # nabız çizgisi yalnız barın bandında: tüm kareyi karıştırma
            img[by0:by1] = cv2.addWeighted(kat[by0:by1], 0.35 + 0.55 * nab, img[by0:by1], 0.65 - 0.55 * nab, 0)
        can_y = yazi(f"{int(math.ceil(max(0.0, f['can']) * GOSTER_KAT))}", 32, (255, 255, 255), 6)
        koy(img, can_y, (x0 + 24) if sol else (x1 - 24), (y0 + y1) / 2, 0.95, hiza="sol" if sol else "sag")
        # isim
        ad_y = yazi(adlar[i], 46, (255, 255, 255), 7, (20, 15, 15))
        olc = min(1.0, (x1 - x0) / max(1, ad_y.shape[1]))
        koy(img, ad_y, (x0 + 4) if sol else (x1 - 4), y0 - 34, olc, hiza="sol" if sol else "sag")
        # değişen bilgi (dönüşüm adı / büyüyen güç sayacı): renkli küçük hap rozet
        ev = k.get("evreler") or []
        alt = ev[f["evre"]]["ad"] if ev and f["evre"] > 0 else ""
        if f.get("stat"):
            alt = f"{_t(f['stat'][0])} {f['stat'][1]}"
        if alt:
            hy = yazi(alt, 26, (255, 255, 255), 5, (20, 15, 15))
            en_fazla = (x1 - x0) - 10
            if hy.shape[1] + 30 > en_fazla:
                hy = cv2.resize(hy, (en_fazla - 30, max(1, int(hy.shape[0] * (en_fazla - 30) / hy.shape[1]))))
            hw, hh_ = hy.shape[1] + 30, 38
            hx0 = (x0 + 2) if sol else (x1 - 2 - hw)
            hy0 = y1 + 10
            _yuvarlak_kutu_ciz(img, hx0, hy0, hx0 + hw, hy0 + hh_, hh_ // 2, _koyu(c, 0.35))
            _yuvarlak_kutu_ciz(img, hx0, hy0, hx0 + hw, hy0 + hh_, hh_ // 2, _acik(c, 0.45), 2)
            koy(img, hy, hx0 + hw / 2, hy0 + hh_ / 2)
    # VS amblemi: dönen altın yıldız + koyu daire + beyaz VS; biri vurulunca büyür
    vur = max(f0["sars"], f1["sars"])
    b_ = 1 + 0.18 * min(1.0, vur / 0.2)
    m = (orta, Y - 2)
    cv2.fillPoly(img, [_yildiz((m[0], m[1] + 4), 70 * b_, 50 * b_, 10, t * 0.8)], (15, 12, 12), LA)
    cv2.fillPoly(img, [_yildiz(m, 68 * b_, 48 * b_, 10, t * 0.8)], (30, 190, 255), LA)
    cv2.circle(img, m, int(44 * b_), (20, 16, 30), -1, LA)
    cv2.circle(img, m, int(44 * b_), (255, 255, 255), 3, LA)
    koy(img, yazi("VS", 44, (255, 255, 255), 7, (40, 30, 200)), m[0], m[1], b_)


def _ust_panel_cok(img, kare, adlar, ek=None) -> None:
    """3-4 kişilik kapışma paneli: 2x2 kart (portre, isim, can barı). Elenen kart kararır, üstüne ELENDİ damgası."""
    import cv2
    LA = cv2.LINE_AA
    ek = ek or {}
    t = kare["t"]
    n = len(kare["f"])
    for i, f in enumerate(kare["f"][:4]):
        k = f["k"]
        c = tuple(int(v) for v in k["renk"])
        sol = i % 2 == 0
        sat = i // 2
        y0, y1 = 206 + sat * 98, 206 + sat * 98 + 86
        x0, x1 = (24, W // 2 - 10) if sol else (W // 2 + 10, W - 24)
        if n == 3 and i == 2:          # 3 kişide alttaki tek kart ortada
            x0, x1 = W // 4 + 7, W * 3 // 4 - 7
        elendi = bool(f.get("elendi"))
        sars_k = f["sars"] > 0.1 and not elendi
        pts = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], np.int32)
        _kart_ciz(img, pts, (60, 60, 60) if elendi else (_koyu(c, 0.55) if not sars_k else (40, 40, 160)),
                  (36, 24, 20), True, 0.9)
        px, py = x0 + 46, (y0 + y1) // 2
        cv2.circle(img, (px, py), 40, (18, 15, 15), -1, LA)
        cv2.circle(img, (px, py), 36, _acik(c, 0.15), -1, LA)
        por = _portre(k["id"], 68)
        if elendi:
            g = cv2.cvtColor(por[:, :, :3], cv2.COLOR_BGR2GRAY)
            por = por.copy()
            por[:, :, :3] = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        koy(img, por, px + (int(np.random.uniform(-3, 3)) if sars_k else 0), py)
        cv2.circle(img, (px, py), 36, (255, 255, 255), 4, LA)
        bx0, bx1 = px + 52, x1 - 14
        by0, by1 = py + 2, py + 30
        oran = 0.0 if elendi else max(0.0, f["can"]) / max(1.0, f.get("maxcan", 100))
        iz = (ek.get("can_iz") or [None] * 4)[i] if i < len(ek.get("can_iz") or []) else None
        iz_oran = max(oran, (iz / max(1.0, f.get("maxcan", 100))) if (iz is not None and not elendi) else oran)
        _hap_bar(img, bx0, by0, bx1, by1, oran, iz_oran, _can_renk(oran), True)
        if not elendi:
            koy(img, yazi(f"{int(math.ceil(max(0.0, f['can']) * GOSTER_KAT))}", 22, (255, 255, 255), 5),
                bx0 + 14, (by0 + by1) / 2, 0.95, hiza="sol")
        ad_y = yazi(adlar[i] if i < len(adlar) else k["ad"], 30, (170, 170, 170) if elendi else (255, 255, 255), 6,
                    (20, 15, 15))
        koy(img, ad_y, bx0 + 2, py - 18, min(1.0, (bx1 - bx0) / max(1, ad_y.shape[1])), hiza="sol")
        if elendi:
            dm = yazi(_L("OUT", "ELENDİ"), 26, (60, 60, 255), 5, (255, 255, 255))
            yas = t - f.get("elim_t", -9)
            olc = 1.0 + max(0.0, 0.4 - yas) * 1.5
            koy(img, dm, (bx0 + bx1) / 2, (by0 + by1) / 2, olc)


# ================================================================ büyük yazılar (olaylardan)
def _olay_yazilari(olaylar, adlar, sure, ks=None):
    """[(baş, bitiş, metin, renk, y)]"""
    out = [(0.2, 3.2, "WHO WILL WIN?", (255, 255, 255), 1640)]
    for t, tur, deger, i in olaylar:
        if tur == "evre" and i in (0, 1):
            ev = (ks[i].get("evreler") or []) if ks else []
            ad = ev[deger]["ad"] if deger < len(ev) else ""
            out.append((t, t + 1.8, f"POWER UP!|{ad}" if ad else "POWER UP!", (60, 220, 255), 1600))
        elif tur == "zaman":
            out.append((t, t + 1.6, "TIME STOP!", (255, 240, 200), 1640))
        elif tur == "ulti" and i in (0, 1):
            out.append((t, t + 1.8, f"{adlar[i]}: ULTIMATE!", (60, 220, 255), 1640))
        elif tur == "ani":
            out.append((t, t + 2.2, "SUDDEN DEATH: DMG x2", (60, 60, 255), 1640))
        elif tur == "ani3":
            out.append((t, t + 1.8, "DAMAGE x3!", (40, 40, 255), 1640))
        elif tur == "defter":
            out.append((t, t + 1.2, "NAME WRITTEN!", (60, 60, 255), 1640))
        elif tur == "kopya":
            out.append((t, t + 1.4, "COPIED!", (255, 255, 200), 1640))
        elif tur == "gok" and i in (0, 1):
            out.append((t, t + 2.0, f"{adlar[i]}:|THUNDER STRIKE!", (255, 230, 150), 1600))
        elif tur == "araba" and i in (0, 1):
            out.append((t, t + 2.0, "BATMOBILE!", (60, 220, 255), 1640))
        elif tur == "ors" and i in (0, 1):
            out.append((t, t + 1.0, f"FORGED!|DMG +{int(20 * (1 + sum(1 for x in olaylar if x[1] == 'ors' and x[3] == i and x[0] < t)))}%",
                        (80, 200, 255), 1600))
    return out


def _ses(olaylar, sure, konusmalar, sekmeler=None, kutlama=None, dusus=None) -> np.ndarray:
    """Efektler + dövüş müziği + seslendirme (arena_ses). Stereo float32."""
    from . import arena_ses
    sesler = []
    for t, yol in konusmalar:
        try:
            ham = subprocess.run([arac("ffmpeg"), "-v", "error", "-i", str(yol), "-ac", "1", "-ar", str(arena_ses.SR),
                                  "-f", "f32le", "-"], capture_output=True, timeout=30, creationflags=_PENCERESIZ).stdout
            from .hikaye import ses_guzellestir   # dolgun, net spiker sesi
            sesler.append((t, ses_guzellestir(np.frombuffer(ham, np.float32).copy(), arena_ses.SR)))
        except Exception as e:  # noqa: BLE001
            log.debug("seslendirme eklenemedi: %r", e)
    import os
    tohum = int.from_bytes(os.urandom(4), "little") % 1_000_000   # her video farklı şarkı (sarki_sec)
    ses = arena_ses.miks(olaylar, sure, sesler, tohum=tohum, sekmeler=sekmeler, kutlama=kutlama, dusus=dusus)
    return np.stack([ses, ses], axis=1)


def _ses_eski(olaylar, sure, konusmalar) -> np.ndarray:
    sr = 48000
    ses = np.zeros(int((sure + 1) * sr), np.float32)

    def ekle(t, dalga, kat=1.0):
        i = int(t * sr)
        if 0 <= i < len(ses):
            ses[i:i + len(dalga)] += dalga[:len(ses) - i] * kat
    g = np.random.default_rng(1)
    tt = np.arange(int(0.12 * sr)) / sr
    vurus = ((np.sin(2 * np.pi * 180 * tt) * np.exp(-tt * 35) + 0.3 * g.normal(0, 1, len(tt)) * np.exp(-tt * 60)) * 0.35).astype(np.float32)
    cin = (np.sin(2 * np.pi * 2200 * tt) * np.exp(-tt * 40) * 0.2).astype(np.float32)
    tp = np.arange(int(0.6 * sr)) / sr
    patlama = (g.normal(0, 1, len(tp)) * np.exp(-tp * 7) * 0.45).astype(np.float32)
    zap = (np.sin(2 * np.pi * (900 - 600 * tt / 0.12) * tt) * np.exp(-tt * 20) * 0.25).astype(np.float32)
    tu = np.arange(int(1.2 * sr)) / sr
    guc = (np.sin(2 * np.pi * (200 + 500 * tu) * tu) * np.minimum(1, tu * 6) * np.exp(-tu * 2) * 0.3).astype(np.float32)
    dur = (np.sin(2 * np.pi * 70 * tu) * np.exp(-tu * 1.5) * 0.5).astype(np.float32)
    for t, tur, _m, _i in olaylar:
        if tur in ("bicak", "savus"):
            ekle(t, cin)
            ekle(t, vurus, 0.7)
        elif tur == "isin":
            ekle(t, zap, 1.3)
        elif tur in ("patlama", "simsek", "ko", "defter", "tren"):
            ekle(t, patlama, 1.3 if tur == "ko" else 1.0)
        elif tur in ("evre", "ulti"):
            ekle(t, guc)
        elif tur == "zaman":
            ekle(t, dur)
        elif tur not in ("atis", "ani", "ani3", "isinlan", "zar", "kopya"):
            ekle(t, vurus, 0.8)
    for t, yol in konusmalar:
        try:
            ham = subprocess.run([arac("ffmpeg"), "-v", "error", "-i", str(yol), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                                 capture_output=True, timeout=30, creationflags=_PENCERESIZ).stdout
            ekle(t, np.frombuffer(ham, np.float32) * 1.1)
        except Exception as e:  # noqa: BLE001
            log.debug("seslendirme eklenemedi: %r", e)
    ses = np.tanh(ses * 1.2) * 0.9
    return np.stack([ses, ses], axis=1)


# ================================================================ video
GIRIS_SURE = 1.6

# Yetenek adları (panelde, kullanıldığı an görünür): önce karaktere özel, yoksa genel ad
YETENEK_GENEL = {"hucum": "CHARGE ATTACK", "sicra": "LEAP SMASH", "gok": "THUNDER FROM THE SKY", "tut": "GRAB & THROW",
                 "alan_genis": "DOMAIN EXPANSION", "araba": "BATMOBILE", "dirilis": "BACK FROM THE DEAD", "zirh_cikar": "SUIT OFF",
                 "zirh_giy": "NEW ARMOR", "dua": "HOLY PRAYER", "girdap": "SUPER VORTEX", "son_oyun": "ILLUSION CLONES",
                 "optik": "OPTIC BLAST", "ag": "WEB WALL", "salin": "SYMBIOTE SWING", "dil": "TONGUE LASH", "karga": "RAVEN DIVE",
                 "kanca": "GRAPPLE HOOK", "yunus": "SUMMON", "ray": "LAY TRACKS", "tren": "TRAIN INCOMING", "zaman": "TIME STOP",
                 "defter": "NAME WRITTEN", "isinlan": "TELEPORT", "isin": "ENERGY BEAM", "nefes": "FREEZE BREATH", "yalvar": "BEGGING...",
                 "ors": "FORGE UP", "klon:cagir": "SUMMON CLONES", "kopya": "COPY POWER", "zar": "ROLL THE DICE"}
YETENEK_OZEL = {
    "goku": {"isin": "KI BEAM", "hucum": "INSTANT TRANSMISSION", "atis:enerji": "KI BLAST",
             "dalga_sarj": "KA-ME-HA-ME...", "dalga": "HAAAAA!!"},
    "vegeta": {"isin": "FINAL FLASH", "hucum": "GALICK RUSH", "atis:enerji": "KI BARRAGE"},
    "naruto": {"atis:enerji": "RASENGAN", "muhur": "SHADOW CLONE JUTSU!", "hucum": "NINE TAILS RUSH"},
    "sasuke": {"isin": "CHIDORI"}, "kakashi": {"isin": "RAIKIRI", "kopya": "SHARINGAN COPY"},
    "itachi": {"zaman": "TSUKUYOMI", "atis:ates": "FIREBALL JUTSU", "klon:cagir": "CROW CLONES"},
    "luffy": {"hucum": "GUM-GUM BAZOOKA"}, "zoro": {"hucum": "ONI GIRI"},
    "gojo": {"isin": "HOLLOW PURPLE", "alan_genis": "UNLIMITED VOID"}, "sukuna": {"alan_genis": "MALEVOLENT SHRINE", "atis:pence": "DISMANTLE"},
    "ichigo": {"atis:enerji": "GETSUGA TENSHO", "hucum": "BANKAI"}, "thunderhammer": {"atis:mjolnir": "MJOLNIR THROW", "gok": "GOD OF THUNDER"},
    "superman": {"isin": "HEAT VISION", "nefes": "FREEZE BREATH", "girdap": "SUPER VORTEX"},
    "homelander": {"isin": "LASER EYES", "tut": "GRAB & SLAM"}, "ironman": {"isin": "UNIBEAM", "atis:roket": "MICRO MISSILES",
                                                                          "atis:enerji": "REPULSOR"},
    "spiderman": {"ag": "WEB WALL", "atis:ag": "WEB SHOT"}, "venom": {"salin": "SYMBIOTE SWING", "dil": "TONGUE LASH"},
    "hulk": {"sicra": "HULK LEAP", "temas": "HULK SMASH"}, "batman": {"atis:batarang": "BATARANG", "kanca": "GRAPPLE HOOK"},
    "captainamerica": {"atis:disk": "SHIELD THROW", "hucum": "SHIELD CHARGE"}, "drstrange": {"zaman": "EYE OF AGAMOTTO", "isinlan": "PORTAL"},
    "darthvader": {"tut": "FORCE CHOKE"}, "yoda": {"tut": "FORCE PUSH"}, "harrypotter": {"tut": "WINGARDIUM LEVIOSA",
                                                                                      "atis:enerji": "STUPEFY"},
    "scarletwitch": {"tut": "CHAOS MAGIC", "alan_genis": "HEX"}, "wonderwoman": {"tut": "LASSO OF TRUTH"},
    "allmight": {"hucum": "UNITED STATES OF SMASH"}, "deku": {"hucum": "DETROIT SMASH"}, "kratos": {"atis:bumerang": "LEVIATHAN AXE"},
    "odin": {"karga": "HUGIN & MUNIN", "atis:mizrak_atis": "GUNGNIR"}, "trafficguy": {"yunus": "CALL A CAR", "zaman": "WHISTLE STOP"},
    "aquaman": {"yunus": "DOLPHIN CALL"}, "poseidon": {"yunus": "SEA BEAST"}, "pirate": {"yunus": "SHARK ATTACK"},
    "spartan": {"hucum": "THIS IS SPARTA"}, "doombook": {"defter": "DEATH NOTE"}, "timekeeper": {"zaman": "TIME STOP"},
    "dio": {"zaman": "ZA WARUDO"}, "jotaro": {"zaman": "STAR PLATINUM: THE WORLD"},
    "vulkar": {"atis:zincir": "EMBER BLADES", "atis:balta": "FROST AXE", "atis:bumerang": "AXE RECALL",
               "hucum": "EMBER FORM", "dalga": "EMBER STORM"},
    "chainwarden": {"atis:kanca": "CHAIN HOOK", "dil": "GOTCHA!", "hucum": "CHAIN STORM"},
    "whip": {"dil": "WHIP GRAB"}, "icecream": {"dil": "TEASE"}, "balloon": {"klon:cagir": "BALLOONS"}, "barber": {"dil": "TOWEL GRAB"}, "kraken": {"dil": "TENTACLE GRAB"},
    "bats": {"dil": "CLAW GRAB"}, "conductor": {"hucum": "CHOO CHOO!"}, "boxer": {"hucum": "UPPERCUT"},
    "hammer": {"sicra": "HAMMER DROP"},
    "axe": {"sicra": "AXE QUAKE"},
    "giant": {"sicra": "EARTHQUAKE"},
    "sumo": {"sicra": "SUMO SLAM"},
    "lumberjack": {"sicra": "TIMBER!"},
    "grenade": {"sicra": "BLAST JUMP"},
    "sword": {"hucum": "SLASH"},
    "katana": {"hucum": "IAIDO"},
    "rocket": {"hucum": "LIFTOFF"},
    "comet": {"hucum": "IMPACT"},
    "pizza": {"hucum": "DELIVERY"},
    "baker": {"hucum": "FRESH BREAD"},
    "shrink": {"tut": "SHRINK & THROW"},
    "flail": {"tut": "CHAIN THROW"},
    "titan": {"tut": "TITAN THROW"},
    "bodybuilder": {"tut": "BENCH PRESS"},
    "police": {"zaman": "HANDCUFFS"},
    "blackhole": {"zaman": "EVENT HORIZON", "cekim": "BLACK HOLE"},
    "laser": {"isinlan": "LIGHT SPEED"},
    "sniper": {"isinlan": "CAMOUFLAGE"},
    "dagger": {"isinlan": "SHADOW STEP"},
    "speed": {"isinlan": "BLINK"},
    "gamer": {"isinlan": "LAG SPIKE"},
    "clone": {"isinlan": "CLONE SWAP"},
    "starfall": {"isinlan": "STARDUST", "alan_genis": "STARRY NIGHT"},
    "bow": {"kanca": "ROPE ARROW"},
    "mandalorian": {"kanca": "JETPACK"},
    "ice": {"nefes": "FROST BREATH"},
    "shuriken": {"klon:cagir": "SHADOW CLONES"},
    "vampire": {"klon:cagir": "BAT SWARM"},
    "nurse": {"isin": "DEFIBRILLATOR"},
    "sandstorm": {"cekim": "SAND VORTEX", "alan_genis": "DESERT STORM"}, "tailor": {"atis:kanca": "NEEDLE AND THREAD"}, "shepherd": {"klon:cagir": "SHEEP STAMPEDE"}, "watchman": {"flas": "WHISTLE"}, "dentist": {"atis:igne": "NUMBING SHOT"}, "lifeguard": {"atis:kanca": "LIFEBUOY", "kanca_cek": "LIFEBUOY", "flas": "WHISTLE"}, "rink": {"iz": "ICE TRAIL"}, "musicbox": {"klon": "DANCING NOTES"}, "bouldertitan": {"klon": "ROLLING BOULDER"}, "potter": {"alan": "CLAY POTS"}, "earthwarden": {"alan": "STONE PILLARS"}, "barista": {"atis:fincan": "HOT COFFEE"}, "fireworker": {"alan": "FIREWORKS", "iz": "SPARKLER"}, "trapmaster": {"mayin": "BEAR TRAPS"}, "juggler": {"alan": "PIN TOSS"}, "dogwalker": {"klon": "DOG PACK", "tasma": "LEASH"}, "paintball": {"iz": "PAINT TRAIL"}, "weaverqueen": {"klon:cagir": "SPIDERLINGS", "mayin": "WEB TRAP"}, "ballerina": {"piruet": "PIROUETTE", "sicra": "GRAND JETE"}, "gum": {"sakiz": "STICKY GUM"}, "dominomaster": {"dizi": "DOMINO RUN"}, "porter": {"alan": "WARDROBE THROW"}, "miner": {"alan": "DYNAMITE"}, "candlekeeper": {"mayin": "CANDLE TRAPS"}, "garbageman": {"atis:cop_torbasi": "TRASH BAG", "kalkan": "BIN LID"}, "frog": {"sicra": "FROG HOP", "dil": "STICKY TONGUE"}, "chestnut": {"atis:kestane": "HOT CHESTNUTS"}, "guitarist": {"flas": "POWER CHORD", "atis:nota": "MUSIC NOTES"}, "bellringer": {"alan": "GIANT BELL"}, "librarian": {"atis:kitap": "FLYING BOOKS"}, "bowler": {"atis:bowling": "STRIKE BALL", "mayin": "PIN TRAP"}, "pilotguy": {"atis:ucak_kagit": "PAPER PLANES"}, "carpenter": {"atis:testere": "SAW BLADE", "atis:civi": "NAIL GUN"}, "florist": {"alan": "FLOWERPOT DROP", "atis:gul": "THORNY ROSE"}, "ivy": {"mayin": "VINE TRAP"}, "bubble": {"atis:kopuk": "BUBBLE TRAP"}, "eaglewarrior": {"sicra": "EAGLE DIVE", "atis:tuy": "FEATHER STORM", "cekim": "WIND VORTEX"}, "wardrummer": {"flas": "WAR DRUM", "cekim": "DRUM SOLO"}, "stonebreaker": {"yarik": "EARTH SPLIT", "sicra": "QUAKE JUMP"}, "mechaguard": {"atis:roket": "TWIN ROCKETS", "goz_lazer": "LASER EYE", "kalkan": "ENERGY SHIELD"}, "sporewitch": {"iz": "SPORE CLOUD", "mayin": "MUSHROOM MINES", "iyiles": "MUSHROOM SOUP"}, "ringmaster": {"dil": "WHIP CRACK", "atis:jonglor": "JUGGLING BALLS", "yer_degis": "MAGIC SWAP"}, "fisherman": {"atis:kanca": "FISH HOOK", "dil": "CAUGHT ONE!"}, "dj": {"cekim": "BASS DROP"}, "tesla": {"cekim": "MAGNETIC FIELD"},
    "storm": {"cekim": "TORNADO"}, "stormwitch": {"cekim": "WIND VORTEX"}, "scythe": {"cekim": "SOUL PULL"},
    "electrician": {"cekim": "LIVE WIRE"},
    "pistol": {"kacis": "DIVE IN"},
    "footballer": {"kacis": "SLIDE TACKLE"},
    "rapier": {"kacis": "LUNGE"},
    "karate": {"kacis": "FLYING KICK"},
    "skater": {"kacis": "KICKFLIP"},
    "lightning": {"kacis": "BOLT DASH"},
    "mikasa": {"kacis": "BLADE DASH"},
    "raijin": {"kacis": "THUNDER DASH"},
    "mine": {"kacis": "CHASE"},
    "werewolf": {"kacis": "POUNCE"},
    "taxi": {"yunus": "TAXI RUSH"}, "mailman": {"yunus": "CARGO VAN"}, "simit": {"klon:cagir": "SEAGULLS"},
}
SPIKER_SES = "en-US-AndrewMultilingualNeural"      # doğal, sıcak spiker sesi (abartısız)
SPIKER_SES_TR = "tr-TR-AhmetNeural"                 # Türkçe hesaplar için doğal erkek spiker


def baslik(ad: str) -> str:
    """Spikere okunacak ad: 'KILIÇ' -> 'Kılıç', 'SPIDER-MAN' -> 'Spider-Man' (Türkçe I/İ doğru)."""
    ad = ad_cevir(ad)
    return baslik_tr(ad) if DIL == "tr" else ad.title()


def baslik_tr(ad: str) -> str:
    """Türkçe başlık yazımı (dil ayarından bağımsız). Türkçe ad değilse (Spider-Man) İngilizce yazımı kalır."""
    if ad not in TR_CEVIRI.values() and not any(c in ad for c in "ÇĞİÖŞÜçğıöşü"):
        return ad.title()
    kucuk = ad.replace("I", "ı").replace("İ", "i").lower()
    return " ".join(w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:] for w in kucuk.split(" "))


def _L(en: str, tr: str) -> str:
    return tr if DIL == "tr" else en


async def _spiker_tts(metin: str, yol: Path, deneme: int = 4) -> bool:
    """Heyecanlı dövüş spikeri sesi: SADECE Gemini. Gemini yoksa / kota bittiyse o cümle sessiz geçer
    (config "gemini_zorunlu": false ise eski Microsoft sesi)."""
    from .hikaye import GEMINI_ZORUNLU, gemini_dosya
    # bitiş çağrısı ("Sırada kim dövüşsün? Yoruma yaz!") bağırılmaz: sıcak, samimi sunucu sesi
    duygu = "kapanis" if metin.endswith(("Yoruma yaz!", "Comment below!")) else "spiker"
    if await asyncio.to_thread(gemini_dosya, metin, yol, duygu, "Fenrir", DIL):
        return True
    if GEMINI_ZORUNLU[0]:
        log.info("spiker cümlesi Gemini ile okunamadı, sessiz geçildi: %s", metin[:40])
        return False
    from .hikaye import YEDEK_SES
    ana = SPIKER_SES_TR if DIL == "tr" else SPIKER_SES
    sesler = [ana] + [x for x in YEDEK_SES.get(ana[:5], []) if x != ana]
    for i in range(deneme):
        if await _spiker_tts_tek(metin, yol, son=i == deneme - 1, ses=sesler[min(i // 2, len(sesler) - 1)]):
            return True
        await asyncio.sleep(1.5 * (i + 1))
    return False


async def _spiker_tts_tek(metin: str, yol: Path, son: bool = True, ses: str = "") -> bool:
    try:
        import os
        import edge_tts
        vekil = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
        heyecan = metin.endswith("!")
        await edge_tts.Communicate(metin, ses or (SPIKER_SES_TR if DIL == "tr" else SPIKER_SES), rate="+8%" if heyecan else "+2%", pitch="+0Hz",
                                   volume="+10%" if heyecan else "+0%", proxy=vekil).save(str(yol))
        return yol.exists() and yol.stat().st_size > 1000
    except Exception as e:  # noqa: BLE001
        (log.warning if son else log.debug)("spiker seslendirmesi yapılamadı: %r", e)
        return False


def _mac_anlari(kareler, olaylar, bitis) -> list:
    """Maçın kendi anları (özel olay olmasa da anlatılsın): biri ilk kez %25 canın altına düşer, dibe düşen öne
    geçer (geri dönüş), tek vuruşta canın %15'i gider."""
    ek = []
    try:
        maxcan = [max(1.0, float(x["maxcan"])) for x in kareler[0]["f"][:2]]
        dusuk = [False, False]
        dip = [1.0, 1.0]
        geri_dendi = False
        for n in range(0, min(len(kareler), int(bitis * FPS)), 3):
            f = kareler[n]["f"]
            o = [max(0.0, float(f[i]["can"])) / maxcan[i] for i in (0, 1)]
            t = n / FPS
            for i in (0, 1):
                dip[i] = min(dip[i], o[i])
                if not dusuk[i] and o[i] < 0.25 and t > 8 and o[1 - i] > o[i] + 0.15:
                    dusuk[i] = True
                    ek.append((t, "_dusuk", 0, i))
                if not geri_dendi and dip[i] < 0.3 and o[i] > o[1 - i] + 0.08 and o[i] > dip[i] + 0.15:
                    geri_dendi = True
                    ek.append((t, "_geri", 0, i))
        vurus = [(float(deger) / maxcan[i], t, i) for t, tur, deger, i in olaylar
                 if t < bitis - 1 and i in (0, 1) and tur not in ("atis", "evre", "joker", "duvar")
                 and isinstance(deger, (int, float)) and not isinstance(deger, bool)]
        if vurus:
            oran, t, i = max(vurus)                     # maçın en büyük tek vuruşu (yeterince büyükse)
            if oran >= 0.06:
                ek.append((t, "_buyuk", 0, i))
    except (KeyError, IndexError, TypeError, ValueError):
        return []
    return ek


def _spiker_plani(olaylar, adlar, ks, bitis, kazanan_ad, kareler=None) -> list[tuple[float, str]]:
    """Spiker anlatımı: önemli anlarda kısa, heyecanlı cümleler (aralarında en az 2.4 sn)."""
    satirlar = []
    def ad(i):
        return baslik(adlar[i]) if i in (0, 1) else ""
    duvar_dendi = False
    if kareler:
        olaylar = sorted(list(olaylar) + _mac_anlari(kareler, olaylar, bitis), key=lambda o: o[0])
    for t, tur, deger, i in olaylar:
        if t >= bitis:
            break
        cumle = None
        if tur == "evre" and i in (0, 1) and ks:
            ev = ks[i].get("evreler") or []
            if 0 < deger < len(ev):
                # evre adları İngilizce ("GOD OF THUNDER"): Türkçe videoda okunmaz, Türkçe cümle söylenir
                cumle = _L(f"{ev[deger]['ad'].title()}!", f"{ad(i)} son formuna geçti!") if deger == len(ev) - 1 \
                    else _L(f"{ad(i)} powers up!", f"{ad(i)} güçleniyor!")
        elif tur == "ulti" and i in (0, 1):
            cumle = _L(f"{ad(i)} goes ultimate!", f"{ad(i)} son gücünü kullanıyor!")
        elif tur == "gok":
            cumle = _L("Thunder strike from the sky!", "Gökten yıldırım!")
        elif tur == "araba":
            cumle = _L("Here comes the Batmobile!", "Batmobil geliyor!")
        elif tur == "dirilis":
            cumle = _L(f"{ad(i)} is back from the dead!", f"{ad(i)} ölümden döndü!")
        elif tur == "zirh_cikar":
            cumle = _L("The suit is off! He is vulnerable!", "Zırh çıktı! Artık savunmasız!")
        elif tur == "zirh_giy":
            cumle = _L("Suit up! The black armor!", "Kara zırhı giydi!")
        elif tur == "son_oyun":
            cumle = _L("Which one is the real Loki?", "Hangisi gerçek Loki?")
        elif tur == "girdap":
            cumle = _L("Super punch incoming!", "Süper yumruk geliyor!")
        elif tur == "zaman":
            cumle = _L("Time stop!", "Zaman durdu!")
        elif tur == "yunus":
            cumle = _L("Dolphin attack!", "Yunus saldırısı!")
        elif tur == "ani":
            cumle = _L("Sudden death! Double damage!", "Ani ölüm! Hasar iki katı!")
        elif tur == "ani3":
            cumle = _L("Triple damage now!", "Hasar artık üç katı!")
        elif tur == "dalga":
            cumle = _L("Kamehameha!", "Kamehameha!")
        elif tur == "yalvar":
            cumle = _L("He is begging for mercy!", "Merhamet için yalvarıyor!")
        elif tur == "_dusuk":
            cumle = _L(f"{ad(i)} is in big trouble!", f"{ad(i)} büyük tehlikede!")
        elif tur == "_geri":
            cumle = _L(f"What a comeback by {ad(i)}!", f"{ad(i)} inanılmaz geri dönüyor!")
        elif tur == "_buyuk":
            cumle = _L("Massive hit!", "Müthiş bir darbe!")
        if cumle and sum(1 for _t, c_ in satirlar if c_ == cumle) >= 1 and tur not in ("ani", "ani3"):
            cumle = None                       # aynı cümle bir maçta bir kez ("Yunus saldırısı!" x5 olmasın)
        if cumle and (not satirlar or t - satirlar[-1][0] > 4.0):
            satirlar.append((t + 0.1, cumle))
    mekan = MEKAN_SOZ.get(ARKA)
    if mekan and bitis > 12 and not any(t_ < 4.5 for t_, _c in satirlar):
        satirlar.insert(0, (0.8, _L(*mekan)))          # özel mekânlarda maç başında spiker yeri anar
    satirlar.append((bitis + 0.25, _L(f"K.O.! {baslik(kazanan_ad)} wins!", f"Nakavt! {baslik(kazanan_ad)} kazandı!")))
    satirlar.append((bitis + 2.0, _L("Who should fight next? Comment below!", "Sırada kim dövüşsün? Yoruma yaz!")))
    return satirlar


MEKAN_SOZ = {"yilbasi": ("A New Year's battle on the ice!", "Buz pistinde yılbaşı kapışması!"),
             "yanardag": ("They fight inside a volcano!", "Yanardağın içinde kapışıyorlar!"),
             "uzay": ("A fight in outer space!", "Uzayda kapışma!"),
             "sualti": ("An underwater battle!", "Su altında savaş!"),
             "mars": ("A battle on Mars!", "Mars'ta savaş!"),
             "buzgolu": ("On the frozen lake!", "Donmuş gölün üstünde!"),
             "gemi": ("On a pirate ship!", "Korsan gemisinde kapışma!"),
             "piramit": ("Battle at the pyramids!", "Piramitlerin dibinde savaş!"),
             "kale": ("A castle battle!", "Kale savaşı başladı!"),
             "bulut": ("Above the clouds!", "Bulutların üstünde kapışma!"),
             "lunapark": ("A fight at the fair!", "Lunaparkta kapışma!"),
             "satranc": ("On a giant chess board!", "Dev satranç tahtasında!"),
             "pazar": ("A brawl at the street market!", "Semt pazarında kavga çıktı!"),
             "ciftlik": ("A showdown on the farm!", "Çiftlikte hesaplaşma!"),
             "hokey": ("A fight on the hockey rink!", "Hokey pistinde kapışma!"),
             "laboratuvar": ("Chaos in the lab!", "Laboratuvar karıştı!"),
             "mutfak": ("A kitchen battle!", "Mutfakta savaş var!"),
             "kutuphane": ("Quiet please... a library fight!", "Sessiz olun... kütüphanede kavga!"),
             "dojo": ("A duel in the dojo!", "Dojoda düello!"),
             "sirk": ("Ladies and gentlemen... the circus fight!", "Sayın seyirciler... sirkte kapışma!"),
             "bowling": ("Strike! A fight on the bowling lane!", "Bowling pistinde kapışma!")}


def _zaman_esle(n_sim: int, olaylar, bitis, ko_kurban_p=None, giris=GIRIS_SURE):
    """Vuruş donması (hit-stop) ve nakavt ağır çekimi için kare tekrar sayıları + simülasyon zamanını video zamanına
    çeviren fonksiyon."""
    tekrar = np.ones(n_sim, int)
    for t, tur, deger, i in olaylar:
        if isinstance(deger, (int, float)) and not isinstance(deger, bool) and deger >= 11 and \
                tur not in ("atis", "evre", "joker", "duvar") and t < (bitis or 1e9) - 0.6:
            n = int(t * FPS)
            if 0 <= n < n_sim:
                tekrar[n] = min(4, tekrar[n] + 3)
    if bitis is not None:
        for n in range(max(0, int((bitis - 0.55) * FPS)), min(n_sim, int((bitis + 0.45) * FPS))):
            tekrar[n] = max(tekrar[n], 3)
    kum = np.concatenate([[0], np.cumsum(tekrar)])

    def esle(t):
        x = t * FPS
        n = int(min(max(0, x), n_sim - 1))
        return giris + (kum[n] + (x - n) * tekrar[n]) / FPS
    return tekrar, esle, giris + kum[-1] / FPS


def _yakinlas(img, merkez, olcek):
    """Kamera yakınlaşması: sadece arena bölgesi büyütülür (üst panel sabit)."""
    import cv2
    if olcek <= 1.005:
        return img
    # bütün alt bölge büyür (üst panel sabit): kutu kenarı görünmez
    x0, y0, x1, y1 = 0, 430, W, H
    w, h = x1 - x0, y1 - y0
    cw, ch = w / olcek, h / olcek
    cx = min(max(merkez[0], x0 + cw / 2), x1 - cw / 2)
    cy = min(max(merkez[1], y0 + ch / 2), y1 - ch / 2)
    kes = img[int(cy - ch / 2):int(cy + ch / 2), int(cx - cw / 2):int(cx + cw / 2)]
    img[y0:y1, x0:x1] = cv2.resize(kes, (w, h), interpolation=cv2.INTER_LINEAR)
    return img


@lru_cache(maxsize=1)
def _kirmizi_kenar() -> np.ndarray:
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.minimum(np.minimum(x, W - 1 - x) / 160, np.minimum(y, H - 1 - y) / 160)
    return np.clip(1 - d, 0, 1)[..., None] ** 2


VS_SURE = 1.6        # VS girişi süresi (sn)
VS_AN = {"gel_a": 0.06, "gel_b": 0.16, "carp": 0.40}     # VS ekranındaki olayların anları (u, 0..1)


@lru_cache(maxsize=16)
def _vs_zemin(ca: tuple, cb: tuple) -> np.ndarray:
    """VS ekranı zemini: çapraz ikiye bölünmüş, iki oyuncunun renginde koyu geçiş + merkezden çıkan hız çizgileri."""
    import cv2
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    # çapraz sınır: üstte sağa, altta sola yatık
    sinir = W / 2 + (H / 2 - y) * 0.2
    sag = np.clip((x - sinir) / 3 + 0.5, 0, 1)[..., None]
    d = np.hypot((x - W / 2) / W, (y - H / 2) / H)
    isik = np.clip(1.05 - d * 1.1, 0.25, 1.0)[..., None]
    a = np.array(_koyu(ca, 0.55), np.float32)[None, None]
    bb = np.array(_koyu(cb, 0.55), np.float32)[None, None]
    img = (a * (1 - sag) + bb * sag) * isik
    # hız çizgileri
    ac = np.arctan2(y - H / 2, x - W / 2)
    serit = (np.sin(ac * 46) > 0.82).astype(np.float32) * np.clip(d * 2.2 - 0.25, 0, 1)
    img = img + serit[..., None] * 38
    img = np.clip(img, 0, 255).astype(np.uint8)
    # sınırda parlak çizgi
    p0, p1 = (int(W / 2 + H / 2 * 0.2), 0), (int(W / 2 - H / 2 * 0.2), H)
    kat = img.copy()
    cv2.line(kat, p0, p1, (255, 255, 255), 26, cv2.LINE_AA)
    kat = cv2.GaussianBlur(kat, (0, 0), 14)
    img = cv2.addWeighted(img, 0.55, kat, 0.45, 0)
    cv2.line(img, p0, p1, (250, 250, 255), 7, cv2.LINE_AA)
    return img


def _vs_renk(renk) -> tuple:
    """VS ekranında kullanılacak renk: çok koyu karakterler (Batman gibi) simsiyah kalmasın, mor-lacivert tona açılır."""
    c = tuple(int(v) for v in renk)
    if 0.3 * c[2] + 0.59 * c[1] + 0.11 * c[0] < 70:
        c = tuple(int(0.45 * a + 0.55 * b) for a, b in zip(c, (150, 55, 85)))
    return c


REKOR: dict = {}      # bu hesapta karakterlerin karnesi: {id: {"seri": art arda galibiyet, "g": galibiyet, "m": mağlubiyet}}


def _rekor_yazi(kid: str) -> str:
    r = REKOR.get(kid) or {}
    seri, g, m = int(r.get("seri", 0)), int(r.get("g", 0)), int(r.get("m", 0))
    if seri >= 2:
        return _L(f"{seri} WIN STREAK", f"{seri} GALİBİYET SERİSİ")
    if g + m >= 3:
        return _L(f"RECORD {g}W-{m}L", f"KARNE {g}G-{m}M")
    return ""


def _giris_karesi(taban, ks, adlar, u):
    """Dövüş oyunu tarzı VS ekranı: ekran iki oyuncunun renginde çapraz bölünür, toplar iki yandan taşarak kayar,
    isim kartları gelir, ortaya VS amblemi gümleyerek çarpar (beyaz parlama, sarsıntı, kıvılcım), altta 'KİM KAZANIR?'."""
    import cv2
    ca, cb = (_vs_renk(k["renk"]) for k in ks[:2])
    img = _vs_zemin(ca, cb).copy()
    if u < 0.07:            # açılış: fragmandan beyaz parlamayla geçiş
        img = cv2.addWeighted(img, u / 0.07, np.full_like(img, 255), 1 - u / 0.07, 0)
    carp = VS_AN["carp"]
    sars = 0
    if carp <= u < carp + 0.12:
        sars = int(26 * (1 - (u - carp) / 0.12) * (1 if int(u * 200) % 2 else -1))
    yer = [(W / 2 - 200, H / 2 - 380), (W / 2 + 200, H / 2 + 340)]
    for j, (k, ad) in enumerate(zip(ks, adlar)):
        sg = -1 if j == 0 else 1
        bas = VS_AN["gel_a"] if j == 0 else VS_AN["gel_b"]
        v = _sicra_u(min(1.0, max(0.0, (u - bas) / 0.2)))
        if v <= 0:
            continue
        hx, hy = yer[j]
        x = int(hx + sg * (1 - v) * 900) + sars
        y = int(hy + (1 - v) * sg * 120)
        nefes = 1 + 0.025 * math.sin(u * 14 + j * 2)
        r = int(175 * nefes)
        c = _vs_renk(k["renk"])
        img = _halka(img, (x, y), r * 1.32, _acik(c, 0.4), -1, 0.22 * v)
        ciz = False
        yol = _resim_yolu(k)
        if yol is not None and _resim_yukle(str(yol)) is not None:
            spr = _resim_boyutlu(str(yol), 560, False)
            koy(img, spr if sg < 0 else spr[:, ::-1], x, y)
            ciz = True
        if not ciz:
            karakter_ciz(img, k, x, y, r)
        # isim kartı (eğik), toptan biraz sonra
        kv = _sicra_u(min(1.0, max(0.0, (u - bas - 0.1) / 0.18)))
        if kv > 0:
            ky = int(y - r - 95) if j == 0 else int(y + r + 95)     # A kartı topun üstünde, B altında
            kx = int(hx - sg * (1 - kv) * 700) + sars
            gen, yuk, egik = 430, 104, 34
            pts = np.array([[kx - gen // 2 + egik, ky - yuk // 2], [kx + gen // 2 + egik, ky - yuk // 2],
                            [kx + gen // 2 - egik, ky + yuk // 2], [kx - gen // 2 - egik, ky + yuk // 2]], np.int32)
            _kart_ciz(img, pts, _koyu(c, 0.9), (28, 20, 18), sg < 0, 0.95)
            ya = yazi(ad, 74, (255, 255, 255), 8, _koyu(c, 0.35))
            koy(img, ya, kx, ky, min(1.0, (gen - 90) / max(1, ya.shape[1])))
            rz = _rekor_yazi(k.get("id", ""))
            if rz:     # galibiyet serisi / karne rozeti: izleyici "seri bozulacak mı?" diye izler
                ates = int(REKOR.get(k.get("id", ""), {}).get("seri", 0)) >= 2
                ry = yazi(rz, 40, (40, 220, 255) if ates else (255, 255, 255), 6, (20, 15, 15))
                bw, bh = ry.shape[1] + 44, 58
                by = ky + yuk // 2 + 40
                _yuvarlak_kutu_ciz(img, kx - bw // 2, by - bh // 2, kx + bw // 2, by + bh // 2, bh // 2,
                                   (20, 40, 160) if ates else (40, 32, 28))
                _yuvarlak_kutu_ciz(img, kx - bw // 2, by - bh // 2, kx + bw // 2, by + bh // 2, bh // 2,
                                   (40, 220, 255) if ates else (200, 200, 200), 3)
                koy(img, ry, kx, by)
    # VS amblemi: büyükten küçülerek çarpar, arkasında dönen altın yıldız
    if u >= carp:
        w_ = (u - carp) / 0.09
        olc = 1.0 + 2.2 * max(0.0, 1 - w_) ** 2 if w_ < 1 else 1.0 + 0.04 * math.sin((u - carp) * 30)
        m = (int(W / 2 + sars), int(H / 2 - 20))
        yil = _yildiz(m, int(195 * olc), int(124 * olc), 10, u * 3)
        kat = img.copy()
        cv2.fillPoly(kat, [yil], (40, 200, 255), cv2.LINE_AA)
        img = cv2.addWeighted(kat, 0.9, img, 0.1, 0)
        cv2.polylines(img, [yil], True, (20, 60, 120), 5, cv2.LINE_AA)
        cv2.circle(img, m, int(120 * olc), (30, 22, 20), -1, cv2.LINE_AA)
        cv2.circle(img, m, int(120 * olc), (255, 255, 255), 6, cv2.LINE_AA)
        koy(img, yazi("VS", 156, (255, 255, 255), 11, (40, 30, 200)), m[0], m[1], olc)
        yas = u - carp
        if yas < 0.35 * 0.6:
            _kivilcim(img, m, yas / 0.6, 91, (120, 235, 255), 18, 900)
            img = _halka(img, m, 110 + 700 * yas / 0.2, (255, 255, 255), 10, max(0.0, 0.8 - yas * 4))
        if yas < 0.07:     # beyaz parlama
            img = cv2.addWeighted(img, 1 - 0.55 * (1 - yas / 0.07), np.full_like(img, 255), 0.55 * (1 - yas / 0.07), 0)
    if u > 0.55:
        al = min(1.0, (u - 0.55) * 5)
        nab = 1 + 0.05 * math.sin(u * 22)
        koy(img, yazi("WHO WILL WIN?", 76, (60, 230, 255), 9), W / 2, 165, nab, alfa=al)
    return img


def _sicra_u(u):
    """Taşarak oturan giriş (ease-out-back)."""
    u = max(0.0, min(1.0, u)) - 1
    return 1 + 2.4 * u ** 3 + 1.4 * u ** 2


def _guclenen(k: dict) -> bool:
    return any(sv.get(x) for sv in (k.get("saldiri") or []) for x in ("hasar_artis", "buyu", "donme_artis", "artis"))


def kanca_cok(n: int, tohum: int) -> str:
    """3-4'lü kapışmanın ilk saniye kancası (sonucu söylemeden)."""
    secenek = [_L(f"{n} ENTER, ONLY 1 LEAVES", f"{n} KİŞİ GİRDİ, 1 KİŞİ ÇIKTI"),
               _L("NOBODY EXPECTED THIS WINNER", "BU KAZANANI KİMSE BEKLEMİYORDU"),
               _L("WATCH WHO GOES OUT FIRST", "İLK KİM ELENECEK? İZLE"),
               _L(f"{n} FIGHTERS. NO TEAMS. NO MERCY.", f"{n} DÖVÜŞÇÜ. TAKIM YOK. ACIMA YOK.")]
    return secenek[tohum % len(secenek)]


def kanca_metni(kareler_ve_ctx, olaylar, ks, bitis, kurban) -> str:
    """İlk saniyenin kancası: maçın GERÇEK olayına göre (sonucu söylemeden) merak uyandıran tek cümle.
    Uyan bütün cümleler puanlanır; en iyilerden biri seçilir (hep aynı cümle çıkmasın)."""
    aday: list[tuple[int, str]] = []
    try:
        kaz = 1 - kurban if kurban in (0, 1) else None
        n_bit = min(len(kareler_ve_ctx) - 1, int(bitis * FPS)) if bitis else len(kareler_ve_ctx) - 1
        oranlar = []
        for kare, _a, _u in kareler_ve_ctx[: n_bit + 1: 3]:
            f = kare["f"]
            oranlar.append([max(0.0, x["can"]) / max(1.0, x["maxcan"]) for x in f[:2]])
        maxcan = max(1.0, max(float(x["maxcan"]) for x in kareler_ve_ctx[0][0]["f"][:2]))
        en_buyuk = max((float(d_) / maxcan for t_, tur, d_, i_ in olaylar if tur not in ("atis", "evre", "joker", "duvar")
                        and isinstance(d_, (int, float)) and not isinstance(d_, bool)), default=0)
        adlar = [k["ad"] for k in (ks or [])][:2]
        if kaz is not None and oranlar:
            en_dusuk = min(o[kaz] for o in oranlar)
            son = oranlar[-1][kaz]
            if en_dusuk < 0.2 and son > en_dusuk + 0.1:
                aday += [(100, _L("THIS COMEBACK IS INSANE", "BU GERİ DÖNÜŞ ÇILGINCA")),
                         (95, _L("IT LOOKED OVER... IT WASN'T", "BİTTİ SANDIK... BİTMEMİŞ"))]
            if son < 0.1:
                aday += [(90, _L("IT CAME DOWN TO THE LAST HIT", "SON VURUŞA KADAR GİTTİ")),
                         (88, _L("DECIDED BY 1 HIT", "TEK VURUŞLA BİTTİ"))]
        turler = {tur for _t, tur, _d, _i in olaylar}
        if "dirilis" in turler:
            aday.append((85, _L("DEATH IS NOT THE END HERE", "BURADA ÖLMEK SON DEĞİL")))
        evre_kim = [i_ for _t, tur, _d, i_ in olaylar if tur == "evre" and i_ in (0, 1)]
        if evre_kim and len(adlar) == 2:
            ad = adlar[evre_kim[-1]]
            aday.append((72, _L(f"WAIT FOR {ad}'S FINAL FORM", f"{ad_cevir(ad)} SON FORMUNU BEKLE")))
        guc = [k for k in (ks or []) if _guclenen(k)]
        if guc:
            ad = guc[0]["ad"]
            aday.append((65, _L(f"{ad} GETS STRONGER EVERY HIT", f"{ad_cevir(ad)} HER VURUŞTA GÜÇLENİYOR")))
        if en_buyuk >= 0.25:
            yuzde = int(min(99, en_buyuk * 100))
            aday.append((65, _L(f"ONE HIT = {yuzde}% HP", f"TEK VURUŞ = CANIN %{yuzde}'İ")))
        if bitis and bitis < 28:
            aday.append((60, _L(f"OVER IN {int(bitis)} SECONDS", f"{int(bitis)} SANİYEDE BİTTİ")))
        if len(ks or []) == 2:
            c0, c1 = float(ks[0].get("can", 100)), float(ks[1].get("can", 100))
            if max(c0, c1) >= 1.4 * min(c0, c1):
                az = adlar[0] if c0 < c1 else adlar[1]
                kat = max(c0, c1) / min(c0, c1)
                aday.append((55, _L(f"{az} HAS {kat:.1f}X LESS HP", f"{ad_cevir(az)} {kat:.1f} KAT AZ CANLI")))
    except Exception:  # noqa: BLE001
        pass
    aday += [(10, _L("BET IN THE COMMENTS NOW", "BAHSİNİ ŞİMDİ YORUMA YAZ")),
             (10, _L("PICK A SIDE BEFORE IT STARTS", "BAŞLAMADAN TARAFINI SEÇ")),
             (10, _L("WATCH UNTIL THE END", "SONUNA KADAR İZLE"))]
    en_iyi = max(p_ for p_, _m in aday)
    secim = [m for p_, m in aday if p_ >= en_iyi - 12]
    tohum = sum(ord(c) for c in "".join(k.get("ad", "") for k in (ks or []))) + int((bitis or 0) * 10)
    return secim[tohum % len(secim)]


def _kazanan_karesi(img, k, ad, u):
    """Maç sonu kutlaması: arena kararır, arkada dönen ışık hüzmeleri, kazanan top ortada zıplayarak büyür,
    tepesine taç iner, konfeti yağar, altında dev "X KAZANDI!" yazısı."""
    import cv2
    LA = cv2.LINE_AA
    y0 = 430
    c = tuple(int(v) for v in k["renk"])
    gir = min(1.0, u / 0.35)
    bol = img[y0:H].astype(np.float32)
    bol *= 1 - 0.55 * gir
    img[y0:H] = bol.astype(np.uint8)
    cx, cy = W // 2, 1010
    # dönen ışık hüzmeleri
    kat = img.copy()
    n = 14
    for j in range(n):
        a0 = u * 0.6 + j * 2 * math.pi / n
        a1 = a0 + math.pi / n * 0.55
        R = 1400
        pts = np.array([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)),
                        (cx + R * math.cos(a1), cy + R * math.sin(a1))], np.int32)
        cv2.fillPoly(kat, [pts], _acik(c, 0.55), LA)
    kat[:y0] = img[:y0]
    img[:] = cv2.addWeighted(kat, 0.22 * gir, img, 1 - 0.22 * gir, 0)
    img[:] = _halka(img, (cx, cy), 230 + 12 * math.sin(u * 5), _acik(c, 0.4), -1, 0.25 * gir)
    # top: elastik büyüme + zıplama
    v = min(1.0, u / 0.45)
    elast = 1 + 0.35 * math.sin(v * math.pi * 2.2) * (1 - v) if v < 1 else 1.0
    zip_ = abs(math.sin(u * 4.2)) * 34 if u > 0.45 else 0.0
    r = int(160 * min(1.0, v * 1.4) * elast)
    if r > 4:
        karakter_ciz(img, k, cx, int(cy - zip_), r, ifade="mutlu")
        # taç
        if u > 0.35:
            d = min(1.0, (u - 0.35) / 0.25)
            ty = int(cy - zip_ - r - 52 - (1 - d) * 260)
            tw = 190
            pts = np.array([(cx - tw // 2, ty + 60), (cx - tw // 2, ty), (cx - tw // 4, ty + 34), (cx, ty - 14),
                            (cx + tw // 4, ty + 34), (cx + tw // 2, ty), (cx + tw // 2, ty + 60)], np.int32)
            cv2.fillPoly(img, [pts], (30, 30, 30), LA)
            cv2.fillPoly(img, [pts + np.array([0, -4])], (40, 200, 255), LA)
            cv2.polylines(img, [pts + np.array([0, -4])], True, (20, 20, 20), 5, LA)
            for qx in (cx - tw // 4, cx, cx + tw // 4):
                cv2.circle(img, (qx, ty + 40), 9, (80, 60, 230), -1, LA)
    # konfeti (her video aynı tohumla: titremez)
    rnd = np.random.default_rng(7)
    renkler = [(60, 60, 235), (40, 210, 255), (240, 160, 40), (90, 220, 90), (230, 90, 200), (255, 255, 255)]
    for j in range(90):
        bx = rnd.uniform(0, W)
        hiz = rnd.uniform(260, 520)
        bas = rnd.uniform(-0.9, 0.0)
        if u < bas:
            continue
        yy = y0 + 10 + ((u - bas) * hiz) % (H - y0 + 20)     # ekranın altına inen konfeti tepeden yine yağar
        xx = bx + math.sin(u * rnd.uniform(2, 4) + j) * 30
        aci = u * rnd.uniform(3, 8) + j
        en, boy = rnd.uniform(10, 18), rnd.uniform(5, 9) * abs(math.cos(aci * 1.3)) + 2
        kb = np.array([(-en, -boy), (en, -boy), (en, boy), (-en, boy)])
        R_ = np.array([[math.cos(aci), -math.sin(aci)], [math.sin(aci), math.cos(aci)]])
        pts = (kb @ R_.T + np.array([xx, yy])).astype(np.int32)
        cv2.fillPoly(img, [pts], renkler[j % len(renkler)], LA)
    # yazı
    if u > 0.2:
        w_ = min(1.0, (u - 0.2) / 0.2)
        olc = (0.3 + 0.9 * w_) if w_ < 1 else 1.0 + 0.04 * math.sin(u * 8)
        yz = yazi(f"{ad} WINS!", 112, (40, 215, 255), 12)
        olc *= min(1.0, (W - 60) / max(1, yz.shape[1]))
        koy(img, yz, W / 2, 1330, olc)
    return img


def _yaz_video(cikti: Path, kareler_ve_ctx, olaylar, yazilar, sure, konusma_plani, seri, ks=None, bitis=None,
               kurban=None, kazanan_i=None) -> None:
    """kareler_ve_ctx: [(kare, adlar, ust)]. kazanan_i: 3-4'lü kapışmada kazananın sırası (kutlama ekranı). ks verilirse başta VS girişi; bitis verilirse nakavtta ağır çekim + yakınlaşma."""
    import cv2
    n_sim = len(kareler_ve_ctx)
    teaser = 1.0 if (bitis is not None and (ks or kazanan_i is not None)) else 0.0  # ilk saniye: en çılgın an
    giris = (teaser + VS_SURE) if ks else teaser
    tekrar, esle, sure_out = _zaman_esle(n_sim, olaylar, bitis, giris=giris)
    olay_v = [(esle(t), tur, d, i) for t, tur, d, i in olaylar]
    if teaser:
        olay_v = [(0.05, "simsek", 0, -1), (0.55, "inis", 0, -1)] + olay_v
    if ks:     # VS ekranı sesleri: iki karakterin kayarak gelişi + amblemin çarpması
        olay_v = [(teaser + VS_AN["gel_a"] * VS_SURE, "vs_gel", 0, -1), (teaser + VS_AN["gel_b"] * VS_SURE, "vs_gel", 0, -1),
                  (teaser + VS_AN["carp"] * VS_SURE - 0.02, "vs_carp", 0, -1)] + olay_v
    kutla = bool(ks) and bitis is not None and kurban is not None and kurban in (0, 1)
    kutla_cok = not ks and bitis is not None and kazanan_i is not None
    if kutla:      # küçük "X WINS!" yerine büyük kutlama ekranı çiziliyor
        yazilar = [y for y in yazilar if not str(y[2]).endswith("WINS!")]
    if kutla_cok:
        yazilar = [y for y in yazilar if not str(y[2]).endswith(("WINS!", "KAZANDI!"))]
        kutla = True
    yazilar_v = [(esle(b), esle(min(e, sure)) + (e - min(e, sure)), m, c, y) for b, e, m, c, y in yazilar]
    plan_v = [((teaser + 0.1) if t < 0.5 else esle(t), m) for t, m in konusma_plani]
    # vuruş donma anları: hangi kare, kim vuruldu (yakınlaşma merkezi için)
    donma = {}
    for t, tur, deger, i in olaylar:
        n = int(t * FPS)
        if 0 <= n < n_sim and tekrar[n] > 1 and i in (0, 1):
            donma[n] = i
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        konusmalar = []
        for i, (t, metin) in enumerate(plan_v):
            yol = td / f"s{i}.wav"
            if asyncio.run(_spiker_tts(metin, yol)):
                konusmalar.append((t, yol))
        sekmeler = []          # topların duvardan sekme anları (ses için), sadece birebir maçlarda
        if ks:
            gorulen = set()
            for kare_, _a, _u in kareler_ve_ctx:
                for i_, f_ in enumerate(kare_["f"][:2]):
                    ct = float(f_.get("carp_t", -9.0))
                    if ct >= 0 and (i_, round(ct, 4)) not in gorulen:
                        gorulen.add((i_, round(ct, 4)))
                        sekmeler.append(esle(ct))
        kutlama_t = (esle(bitis) + 1.25) if kutla else None
        (td / "ses.raw").write_bytes(_ses(olay_v, sure_out, konusmalar, sekmeler, kutlama_t, giris if ks else None).astype(np.float32).tobytes())
        cikti.parent.mkdir(parents=True, exist_ok=True)
        ff = subprocess.Popen(
            [arac("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", str(td / "ses.raw"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(Path(cikti).resolve())],
            stdin=subprocess.PIPE, creationflags=_PENCERESIZ)
        from collections import deque
        izler: list[deque] = [deque(maxlen=10) for _ in range(4)]
        onceki_ad, onceki_tren = None, []
        etkili = [(t_, tur, i) for t_, tur, _d, i in olaylar if tur in ("evre", "ulti", "ko", "defter", "tren", "patlama", "duvar",
                                                                       "inis", "simsek")]
        cikis_n = 0
        if teaser:   # FRAGMAN: maçın EN ÇARPICI anı (sonucu belli etmeden) ağır çekim + yakınlaşma
            OZEL_AN = {"gok": 40, "alan_genis": 40, "girdap": 35, "ulti": 30, "araba": 30, "dirilis": 30, "tut": 28,
                       "sicra": 25, "hucum": 25, "zaman": 22, "son_oyun": 22, "yunus": 22, "evre": 18}
            aday = []
            for t_, tur, d_, i_ in olaylar:
                if t_ > bitis - 1.5 or t_ < 1.0:
                    continue
                puan_ = OZEL_AN.get(tur, 0)
                if isinstance(d_, (int, float)) and not isinstance(d_, bool) and tur not in ("atis", "evre"):
                    puan_ = max(puan_, float(d_) * 2)
                if puan_:
                    if ks:
                        aday.append((puan_, t_, i_ if tur in OZEL_AN else 1 - i_ if i_ in (0, 1) else -1))
                    else:       # 3-4'lü: vurulana odaklan (kimin vurduğu belli değil)
                        aday.append((puan_, t_, i_ if isinstance(i_, int) and i_ >= 0 else -1))
            t_an, odak = (max(aday)[1], max(aday)[2]) if aday else (bitis * 0.5, -1)
            if ks:
                kanca = kanca_metni(kareler_ve_ctx, olaylar, ks, bitis, kurban)
            else:
                kanca = kanca_cok(len(kareler_ve_ctx[0][0]["f"]), len(olaylar))
            n0 = max(0, int((t_an - 0.25) * FPS))
            for j in range(int(teaser * FPS)):
                n_ = min(n_sim - 1, n0 + j // 2)
                kare_, adlar_, ust_ = kareler_ve_ctx[n_]
                img = _sahne(kare_, adlar_, seri, ust=ust_)
                if 0 <= odak < len(kare_["f"]) and (ks or odak < 4):
                    img = _yakinlas(img, kare_["f"][odak]["p"], 1.2 + 0.15 * j / (teaser * FPS))
                kat = img.copy()                       # kancanın arkasına koyu şerit: her arka planda okunur
                cv2.rectangle(kat, (0, AY0 + 10), (W, AY0 + 205), (25, 15, 10), -1)
                img = cv2.addWeighted(kat, 0.6, img, 0.4, 0)
                ky = yazi(kanca, 76, (40, 230, 255), 10)
                koy(img, ky, W / 2, AY0 + 70, min(1.0, (W - 60) / max(1, ky.shape[1])) * (1.0 + 0.05 * math.sin(j * 0.8)))
                koy(img, yazi("WHO WINS THIS?", 52, (255, 255, 255), 8), W / 2, AY0 + 160)
                if j < 4:
                    img = cv2.addWeighted(img, 0.6, np.full_like(img, 255), 0.4, 0)
                ff.stdin.write(img.tobytes())
                cikis_n += 1
        if ks:      # VS girişi
            taban = _sahne(kareler_ve_ctx[0][0], kareler_ve_ctx[0][1], seri, ust=kareler_ve_ctx[0][2])
            vs_sure = giris - teaser
            for j in range(int(vs_sure * FPS)):
                u = j / (vs_sure * FPS)
                img = _giris_karesi(taban, ks, kareler_ve_ctx[0][1], u)
                if u > 0.9:          # dövüşe geçiş: hızlı yakınlaşarak kararma yerine sahneye açılır
                    a = (u - 0.9) / 0.1
                    img = cv2.addWeighted(img, 1 - a, taban, a, 0)
                ff.stdin.write(img.tobytes())
                cikis_n += 1
        kirmizi = _kirmizi_kenar()
        onceki_ad_iz, son_dusus, onceki_can = None, [-9.0] * 4, [1e9] * 4
        # konuşma balonları: önemli anlarda karakterin repliği, büyük darbede tepki (aynı karakter en sık 3.5 sn'de bir)
        balonlar, son_b = [], {}
        rnd_b = np.random.default_rng(len(olaylar))
        ks_ = ks or ()
        for t_, tur, d_, i_ in olaylar:
            if i_ not in (0, 1) or (bitis is not None and t_ > bitis):
                continue
            metin = None
            if tur in ("evre", "ulti", "hucum", "sicra", "gok", "tut", "alan_genis", "araba", "dirilis", "zirh_giy", "joker", "dua",
                       "girdap", "son_oyun", "optik") and ks_:
                rep_ = REPLIK.get(ks_[i_]["id"])
                if rep_:
                    metin = rep_[int(rnd_b.integers(0, len(rep_)))]
            elif isinstance(d_, (int, float)) and not isinstance(d_, bool) and d_ >= 10 and tur not in ("atis", "evre"):
                i_ = i_       # vurulan konuşur
                metin = TEPKI[int(rnd_b.integers(0, len(TEPKI)))]
            if metin and t_ - son_b.get(i_, -9) > 3.5:
                son_b[i_] = t_
                balonlar.append((t_, i_, metin))
        # yetenek adı şeritleri
        yetenekler, son_y = [], {}
        for t_, tur, d_, i_ in olaylar:
            if i_ not in (0, 1) or not ks_ or (bitis is not None and t_ > bitis):
                continue
            kid = ks_[i_]["id"]
            anahtar = f"atis:{d_}" if tur == "atis" else (f"klon:{d_}" if tur == "klon" and d_ == "cagir" else tur)
            ad_ = YETENEK_OZEL.get(kid, {}).get(anahtar) or (None if anahtar.startswith("atis") or tur == "temas"
                                                             else YETENEK_GENEL.get(anahtar))
            if tur == "joker":
                ad_ = {"kutu": "PUNCH BOX", "osuruk": "FART BOMB", "harley": "HARLEY TIME", "kahkaha": "LAUGHING GAS",
                       "pasta": "CAKE BOMB", "kart": "CARD STORM"}.get(d_, "LUCKY BOX")
            ara = 7.0 if anahtar.startswith("atis") else 2.5        # sık atışlar her seferinde yazılmasın
            if ad_ and t_ - son_y.get((i_, ad_), -9) > ara and t_ - son_y.get(i_, -9) > 0.8:
                son_y[(i_, ad_)] = son_y[i_] = t_
                yetenekler.append((t_, i_, ad_))
        can_iz = [None] * 4
        if ks_:
            balonlar.append((0.05, 0, (REPLIK.get(ks_[0]["id"]) or ["Let's go!"])[0]))
            balonlar.append((0.9, 1, (REPLIK.get(ks_[1]["id"]) or ["Bring it on!"])[0]))
        for n, (kare, adlar, ust) in enumerate(kareler_ve_ctx):
            t = n / FPS
            if adlar != onceki_ad:   # yeni dövüş (takım maçı): izleri sıfırla
                for q in izler:
                    q.clear()
                onceki_ad = adlar
            for i, f in enumerate(kare["f"][:4]):
                izler[i].append((float(f["p"][0]), float(f["p"][1])))
            tren_yon = {}
            for j, (p, _s) in enumerate(kare["tren"]):
                if j < len(onceki_tren):
                    v = np.array(p, float) - np.array(onceki_tren[j], float)
                    if float(np.linalg.norm(v)) > 0.5:
                        tren_yon[j] = (float(v[0]), float(v[1]))
            onceki_tren = [np.array(p, float) for p, _s in kare["tren"]]
            yakin = [(t - t_, tur, i) for t_, tur, i in etkili if 0 <= t - t_ < 0.7]
            sars, flas = 0.0, 0.0
            for yas, tur, _i in yakin:
                if tur in ("ko", "defter", "tren", "patlama", "ulti", "duvar", "inis", "simsek"):
                    sars = max(sars, max(0.0, 1 - yas / 0.35))
                if tur in ("ko", "ulti", "defter"):
                    flas = max(flas, 0.45 * max(0.0, 1 - yas / 0.18))
            for x, y, yz, t0, ozel in kare["yazi"]:
                try:
                    if abs(float(yz)) >= 15 and 0 <= kare["t"] - t0 < 0.2:
                        sars = max(sars, 0.6 * (1 - (kare["t"] - t0) / 0.2))
                except ValueError:
                    pass
            ek = {"iz": [list(q) for q in izler], "etki": [(y_, tr_, i_) for y_, tr_, i_ in yakin if tr_ in ("evre", "ulti")],
                  "tren_yon": tren_yon, "sars": sars, "flas": flas,
                  "balon": [(bi, bm, t - bt) for bt, bi, bm in balonlar if 0 <= t - bt < 1.5] if KONUSMA_BALONU else [],
                  "yetenek": [(bi, bm, t - bt) for bt, bi, bm in yetenekler if 0 <= t - bt < 1.5]}
            for i_c, f_c in enumerate(kare["f"][:4]):      # can barındaki beyaz hasar izi yavaşça erir
                if can_iz[i_c] is None or adlar != onceki_ad_iz:
                    can_iz[i_c] = f_c["can"]
                elif can_iz[i_c] > f_c["can"]:
                    can_iz[i_c] = max(f_c["can"], can_iz[i_c] - (0.0 if t - son_dusus[i_c] < 0.45 else 40.0 / FPS))
                else:
                    can_iz[i_c] = f_c["can"]
                if f_c["can"] < onceki_can[i_c] - 0.01:
                    son_dusus[i_c] = t
                onceki_can[i_c] = f_c["can"]
            onceki_ad_iz = adlar
            ek["can_iz"] = list(can_iz)
            img0 = _sahne(kare, adlar, seri, ust=ust, ek=ek)
            for r_ in range(int(tekrar[n])):
                img = img0.copy()
                to = cikis_n / FPS
                # kamera: nakavtta kaybedene doğru ağır çekim yakınlaşma; büyük vuruşta kısa "punch"
                if bitis is not None and kurban is not None and bitis - 0.55 <= t <= bitis + 1.2 and kurban < len(kare["f"]):
                    u = min(1.0, max(0.0, (t - (bitis - 0.55)) / 0.5))
                    img = _yakinlas(img, kare["f"][kurban]["p"], 1 + 0.32 * (u * u * (3 - 2 * u)))
                elif n in donma and donma[n] < len(kare["f"]):
                    img = _yakinlas(img, kare["f"][donma[n]]["p"], 1.06 - 0.015 * r_)
                # canı azalanın tarafında kırmızı kenar nabzı
                dusuk = any(f["can"] < 0.25 * f.get("maxcan", 100) for f in kare["f"][:2])
                if False and dusuk and (bitis is None or t < bitis):   # kırmızı kenar kapalı (sade görüntü)
                    a = 0.18 + 0.12 * math.sin(to * 9)
                    img = (img.astype(np.float32) * (1 - kirmizi * a) + np.array([30, 30, 200], np.float32) * kirmizi * a).astype(np.uint8)
                if kutla_cok and to - esle(bitis) >= 1.25 and kazanan_i < len(kare["f"]):
                    img = _kazanan_karesi(img, kare["f"][kazanan_i]["k"], adlar[kazanan_i], to - esle(bitis) - 1.25)
                elif kutla and to - esle(bitis) >= 1.25:
                    img = _kazanan_karesi(img, ks[1 - kurban], adlar[1 - kurban], to - esle(bitis) - 1.25)
                aktif = [x for x in yazilar_v if x[0] <= to < x[1]]
                if aktif:   # üst üste binmesin: sadece EN YENİ olay yazısı
                    b, e, metin, renk, y = max(enumerate(aktif), key=lambda z: (z[1][0], z[0]))[1]
                    yas = to - b
                    olcek = min(1.0, 0.4 + yas * 5) if yas < 0.15 else 1.0 + 0.04 * math.sin(yas * 10)
                    alfa = min(1.0, (e - to) / 0.25)
                    satirlar = metin.split("|")
                    y = y + 80          # alttaki yorum bandının altına
                    koy(img, yazi(satirlar[0], 62, renk, 8), W / 2, y, olcek, alfa=alfa)
                    for k_, alt in enumerate(satirlar[1:]):
                        koy(img, yazi(alt, 46, (255, 255, 255), 7), W / 2, y + 80 + k_ * 62, olcek * 0.95, alfa=alfa)
                # altta: "sıradaki kim kapışsın? yoruma yaz" bandı (maç bitince büyür, ok zıplar)
                son_mu = bitis is not None and to > esle(bitis) + 1.3
                if son_mu:   # sade: bu bant maç boyunca değil, sadece sonda
                    _siradaki_bandi(img, to)
                elif ks and len(kare["f"]) >= 2 and to > 3.4 and not aktif:
                    # maç boyunca altta küçük "kim kazanır" anketi (olay yazısı çıkınca yer açar)
                    kalan = (esle(bitis) - to) if bitis is not None else 9.0
                    a_ = min(1.0, (to - 3.4) / 0.4, max(0.0, kalan / 0.4))
                    _anket_seridi(img, to, adlar, [kare["f"][0]["k"]["renk"], kare["f"][1]["k"]["renk"]], a_)
                elif not ks and len(kare["f"]) >= 3 and to > 3.4 and not aktif:
                    # 3-4 kişilik kapışmada da anket (elenen sönük, üstü çizik)
                    kalan = (esle(bitis) - to) if bitis is not None else 9.0
                    a_ = min(1.0, (to - 3.4) / 0.4, max(0.0, kalan / 0.4))
                    _anket_seridi_cok(img, to, adlar, [f_["k"]["renk"] for f_ in kare["f"]],
                                      [f_.get("elendi") for f_ in kare["f"]], a_)
                if bitis is not None and 0 <= to - esle(bitis) < 1.6:      # dev K.O. yazısı
                    yk = to - esle(bitis)
                    koy(img, yazi("K.O.!", 190, (40, 40, 230), 14, (255, 255, 255)), W / 2, AY0 + AS / 2,
                        max(1.0, 2.2 - yk * 6), alfa=min(1.0, (1.6 - yk) / 0.3))
                ff.stdin.write(img.tobytes())
                cikis_n += 1
        ff.stdin.close()
        if ff.wait(1800) != 0:
            raise RuntimeError("arena videosu kaydedilemedi")


# karakterin "kendi sahası": bu karakter 1v1'de dövüşürse videoların yarısında burada dövüşür
EV_MEKAN = {"ringmaster": "sirk", "greengrocer": "pazar", "chef": "mutfak", "karate": "dojo", "ninja": "dojo",
            "samurai": "dojo", "farmer": "ciftlik", "shepherd": "ciftlik", "eaglewarrior": "bulut", "shellball": "plaj", "guitarist": "kulup", "pingpong": "tenis", "hedgehog": "orman", "invertmage": "uzay", "laundry": "meydan", "minigolf": "bahce", "cartographer": "kutuphane", "scales": "pazar", "detective": "gecesehir", "chameleon": "orman", "spring": "lunapark", "goalkeeper": "futbol", "accountant": "ofis", "broom": "kutuphane", "bannerknight": "kale", "weightlifter": "ring", "windup": "lunapark", "speedthief": "otoyol", "fencer": "dojo", "popcorn": "lunapark", "tightrope": "sirk", "trafficcop": "otoyol", "matryoshka": "kale", "bouldertitan": "yanardag", "hypnotist": "sirk", "kaleidoscope": "lunapark", "hourglass": "col", "pharmacist": "laboratuvar", "moonball": "uzay", "rootdruid": "orman", "judge": "kutuphane", "giftbox": "yilbasi", "beacon": "plaj", "surfer": "plaj", "cueball": "kulup", "balloonjester": "lunapark", "glassblower": "laboratuvar", "puzzle": "kutuphane", "chessknight": "satranc", "postman": "meydan", "snowglobe": "yilbasi", "magnetlord": "laboratuvar", "clockmaker": "kutuphane", "musicbox": "kulup", "sandking": "col", "potter": "pazar", "campfire": "orman", "portalmage": "uzay", "archaeologist": "piramit", "shadowball": "gecesehir", "starweaver": "uzay", "mime": "sirk", "yarn": "kutuphane", "earthwarden": "piramit", "barista": "kafe", "sponge": "havuz", "bladedancer": "dojo", "weatherman": "bulut", "sunflower": "bahce", "tidecaller": "sualti", "fireworker": "yilbasi", "piggy": "pazar", "trapmaster": "piramit", "juggler": "sirk", "origami": "dojo", "runeseer": "piramit", "kiteflyer": "plaj", "lens": "col", "jailer": "kale", "dogwalker": "bahce", "paintball": "lunapark", "soulbinder": "kale", "lifeguard": "plaj", "rink": "buzgolu", "weaverqueen": "orman", "ballerina": "kulup", "gum": "seker", "dominomaster": "satranc", "porter": "pazar", "yoyo": "lunapark", "miner": "yanardag", "candlekeeper": "kale", "spintop": "seker", "garbageman": "otopark", "windgiant": "bulut", "frog": "bahce", "chestnut": "meydan", "gravitymaster": "uzay", "rewind": "uzay", "referee": "futbol", "darkball": "gecesehir", "acrobat": "sirk", "bellringer": "kale", "puffball": "sirk", "yogi": "plaj", "puppeteer": "sirk", "discoball": "kulup", "dentist": "laboratuvar", "lasergrid": "uzay", "librarian": "kutuphane", "stonebreaker": "piramit", "hotpotato": "mutfak", "wardrummer": "kale", "bowler": "bowling", "raincloud": "bulut", "echo": "kulup", "pilotguy": "otoyol", "carpenter": "otopark", "mechaguard": "laboratuvar", "mole": "ciftlik", "florist": "bahce", "slime": "sualti", "glass": "buzgolu", "pinball": "lunapark", "tether": "kale", "magma": "yanardag", "sporewitch": "orman", "ivy": "bahce", "watchman": "meydan", "bubble": "havuz", "photographer": "gecesehir",
            "icecream": "plaj", "tailor": "ofis", "starfall": "uzay", "sandstorm": "col", "scientist": "laboratuvar", "astronaut": "uzay", "pirate": "gemi",
            "footballer": "futbol", "basketball": "basket", "tennis": "tenis", "pharaoh": "piramit", "anubis": "piramit",
            "mummy": "piramit", "kingarthur": "kale", "aquaman": "sualti", "kraken": "sualti", "poseidon": "sualti"}


def _mekan_kur(tohum: int, ids=()) -> None:
    """Bu videonun mekanını seç; yuvarlak mekanda (yanardağ, meydan) fizik de yuvarlak olur."""
    global ARKA
    from . import arena_mekan
    ARKA = tema_sec(tohum)
    ev = [EV_MEKAN[i] for i in ids if i in EV_MEKAN and EV_MEKAN[i] in arena_mekan.MEKANLAR]
    if ev and ARKA != "yilbasi" and (int(tohum) // 7) % 2 == 0:
        ARKA = ev[int(tohum) % len(ev)]
    ar.YUVARLAK = arena_mekan.yuvarlak_mu(ARKA)


def birebir_video(cikti: Path, a_id: str, b_id: str, tohum: int, bolum: int = 1, dil: str = "en",
                  kisa: bool = False, rekor: dict | None = None) -> dict:
    """kisa=True: ~25-40 sn'lik daha hızlı maç (izlenme A/B testi: kısa video sonuna kadar izlenir mi?).
    rekor: karakterlerin bu hesaptaki karnesi (VS ekranında seri rozeti, seri bitince/uzayınca yazı)."""
    global DIL, REKOR
    DIL = dil
    REKOR = dict(rekor or {})
    _mekan_kur(tohum, (a_id, b_id))
    eski_kat = ar.HASAR_KAT
    if kisa:
        ar.HASAR_KAT = eski_kat * 1.35
    try:
        r_ = _birebir_video(cikti, a_id, b_id, tohum, bolum, kisa)
        if isinstance(r_, dict):
            r_.setdefault("mekan", ARKA)
        return r_
    finally:
        DIL = "en"
        REKOR = {}
        ar.YUVARLAK = False
        ar.HASAR_KAT = eski_kat


def _birebir_video(cikti: Path, a_id: str, b_id: str, tohum: int, bolum: int = 1, kisa: bool = False) -> dict:
    kd = ar.kadro()
    a, b = kd[a_id], kd[b_id]
    seri = a["seri"]
    uzun_, kisa_ = (40.0, 18.0) if kisa else (66.0, 30.0)
    tohum = ar.yakin_tohum(a, b, tohum, en_uzun=uzun_, en_kisa=kisa_)   # hep yakın biten kapışma
    kareler, olaylar, kazanan, bitis, _c = ar.dovus(a, b, tohum, en_uzun=uzun_)
    adlar = (a["ad"], b["ad"])
    sure = len(kareler) / FPS
    yazilar = _olay_yazilari(olaylar, adlar, sure, (a, b))
    kaz = adlar[kazanan]
    yazilar = [y for y in yazilar if y[2] != "WHO WILL WIN?"]     # giriş ekranında zaten yazıyor
    yazilar += [(bitis + 1.4, sure + 1, f"{kaz} WINS!", (60, 220, 255), 1640)]
    ids = (a_id, b_id)
    eski_seri = int((REKOR.get(ids[1 - kazanan]) or {}).get("seri", 0))
    yeni_seri = int((REKOR.get(ids[kazanan]) or {}).get("seri", 0)) + 1
    if eski_seri >= 2:          # kaybedenin serisi bitti
        yazilar.append((bitis + 0.15, bitis + 1.35, _L(f"{eski_seri}-WIN STREAK OVER!", f"{eski_seri} MAÇLIK SERİ BİTTİ!"),
                        (80, 80, 255), 1500))
    elif yeni_seri >= 3:
        yazilar.append((bitis + 0.15, bitis + 1.35, _L(f"{yeni_seri} WINS IN A ROW!", f"ÜST ÜSTE {yeni_seri}. GALİBİYET!"),
                        (40, 220, 255), 1500))
    plan = _spiker_plani(olaylar, adlar, (a, b), bitis, kaz, kareler)   # spiker sadece önemli anlarda konuşur
    _yaz_video(cikti, [(k, adlar, f"BATTLE #{bolum}") for k in kareler], olaylar, yazilar, sure, plan, seri,
               ks=(a, b), bitis=bitis, kurban=1 - kazanan)
    return {"yol": cikti, "kazanan": ad_cevir(kaz), "kazanan_id": ids[kazanan], "kaybeden_id": ids[1 - kazanan],
            "sure": round(sure, 1), "adlar": tuple(ad_cevir(x) for x in adlar),
            "ozet": mac_ozeti(kareler, olaylar, adlar, kazanan, bitis),
            # Instagram kapağı: VS ekranı oturduktan sonraki an ("KİM KAZANIR?" + iki karakter). İlk kare beyaz
            # parlamalı olduğu için kapak olarak soluk görünüyordu
            "kapak_sn": 1.0 + VS_SURE * 0.75,
            "aciklama": f"{a['ad']} vs {b['ad']} ⚔️ Who won? Comment who should fight next 👇 #{bolum} "
                        f"#simulation #battle #satisfying #ballbattle"}


def takim_video(cikti: Path, takim_a: list[str], takim_b: list[str], ad_a: str, ad_b: str, tohum: int, bolum: int = 1,
                dil: str = "en") -> dict:
    global DIL
    DIL = dil
    _mekan_kur(tohum)
    try:
        return _takim_video_kat(cikti, takim_a, takim_b, ad_a, ad_b, tohum, bolum)
    finally:
        DIL = "en"
        ar.YUVARLAK = False


def _takim_video_kat(cikti: Path, takim_a: list[str], takim_b: list[str], ad_a: str, ad_b: str, tohum: int,
                     bolum: int = 1) -> dict:
    """3'e 3 takım dövüşü: kazanan kalan canıyla (+15) devam eder, kaybedenin yerine takımdaki sıradaki girer."""
    kd = ar.kadro()
    eski_kat = ar.HASAR_KAT
    ar.HASAR_KAT = eski_kat * 1.45   # takım dövüşünde her maç kısa olsun (video ~60-85 sn)
    try:
        return _takim_video(cikti, takim_a, takim_b, ad_a, ad_b, tohum, bolum, kd)
    finally:
        ar.HASAR_KAT = eski_kat


def _takim_video(cikti, takim_a, takim_b, ad_a, ad_b, tohum, bolum, kd, meydan: bool = False) -> dict:
    """Sıralı dövüş: kazanan kalan canıyla (+15) devam eder, kaybedenin yerine takımdaki sıradaki girer.
    meydan=True: tek karakter (takim_a) arka arkaya 3 rakibe karşı ("hepsini yenebilir mi?")."""
    sira_a, sira_b = list(takim_a), list(takim_b)
    n_b = len(sira_b)
    can_a = can_b = None
    if meydan:
        kah = baslik(kd[sira_a[0]]["ad"])
        tum, olay_top, yazilar, plan = [], [], [], [(0.3, _L(f"Can {kah} beat {n_b} fighters in a row?",
                                                              f"{kah} {n_b} rakibi üst üste yenebilir mi?"))]
    else:
        n_a = len(sira_a)
        sayi = {2: ("Two", "İkiye", "iki"), 3: ("Three", "Üçe", "üç"), 4: ("Four", "Dörde", "dört"), 5: ("Five", "Beşe", "beş")}
        en_a, tr_a, _ = sayi.get(n_a, (str(n_a), f"{n_a}'e", ""))
        en_b, _, tr_b = sayi.get(n_b, (str(n_b), "", str(n_b)))
        tum, olay_top, yazilar, plan = [], [], [], [(0.3, _L(f"{ad_a.title()} versus {ad_b.title()}! {en_a} on {en_b.lower()}!",
                                                              f"{baslik(ad_a)} ile {baslik(ad_b)} karşı karşıya! "
                                                              f"{tr_a} {tr_b}!"))]
    t0 = 0.0
    j = 0
    while sira_a and sira_b:
        a, b = kd[sira_a[0]], kd[sira_b[0]]
        # meydan okumada kahraman ilk iki maçı mümkünse kıl payı alır: son maç gerçek final olur (izleyici sonuna kadar kalır)
        th = ar.yakin_tohum(a, b, tohum + j * 97, 16 if meydan else 10, can_a, can_b, en_uzun=22.0, en_kisa=10.0,
                            kazan=0 if (meydan and j < n_b - 1) else None)
        kareler, olaylar, kazanan, bitis, canlar = ar.dovus(a, b, th, True, can_a, can_b, en_uzun=22.0, kuyruk=2.4)
        adlar = (a["ad"], b["ad"])
        ust = (_L(f"FIGHT {j + 1}/{n_b}", f"MAÇ {j + 1}/{n_b}") if meydan
               else f"{ad_a} {len(sira_a)}  vs  {len(sira_b)} {ad_b}")
        tum += [(k, adlar, ust) for k in kareler]
        olay_top += [(t0 + t, tur, d, i) for t, tur, d, i in olaylar]
        yazilar += [(t0 + b_, t0 + e_, m, c, y) for b_, e_, m, c, y in _olay_yazilari(olaylar, adlar, 0, (a, b))
                    if m != "WHO WILL WIN?"]
        yazilar.append((t0 + bitis + 0.1, t0 + bitis + 2.2, f"{adlar[kazanan]} WINS!", (60, 220, 255), 1600))
        plan.append((t0 + bitis + 0.3, _L(f"{baslik(adlar[kazanan])} wins!", f"{baslik(adlar[kazanan])} kazandı!")))
        if kazanan == 0:
            sira_b.pop(0)
            can_a, can_b = min(float(a.get("can", 100)), canlar[0] + 15), None
        else:
            sira_a.pop(0)
            can_b, can_a = min(float(b.get("can", 100)), canlar[1] + 15), None
        t0 += len(kareler) / FPS
        j += 1
    son = len(tum) / FPS
    tum += [tum[-1]] * int(2.8 * FPS)    # sonda biraz bekle: "sırada kim?" cümlesi kesilmesin
    sure = len(tum) / FPS
    if meydan:
        kah_ad = kd[takim_a[0]]["ad"]
        yendi = n_b - len(sira_b)
        kazanan_takim = kah_ad if sira_a else kd[sira_b[0]]["ad"]
        kah_tr = ad_cevir(kah_ad)
        yazilar = [(0.2, 3.2, _L(f"1 vs {n_b}|CAN {kah_ad} WIN?", f"1'E {n_b}|{kah_tr} YENEBİLİR Mİ?"),
                    (255, 255, 255), 1640)] + yazilar
        if sira_a:
            yazilar.append((son - 2.2, sure + 1, _L(f"{kah_ad}|BEAT ALL {n_b}!", f"{kah_tr}|HEPSİNİ YENDİ!"),
                            (60, 220, 255), 1600))
            plan.append((son - 2.0, _L(f"{baslik(kah_ad)} beat all {n_b}!", f"{baslik(kah_ad)} hepsini yendi!")))
        else:
            yazilar.append((son - 2.2, sure + 1, _L(f"{kah_ad}|WON {yendi} OF {n_b}", f"{kah_tr}|{yendi}/{n_b} GALİBİYET"),
                            (60, 220, 255), 1600))
            plan.append((son - 2.0, _L(f"{baslik(kah_ad)} won {yendi} of {n_b}.",
                                       f"{baslik(kah_ad)} {n_b} maçın {yendi} tanesini kazandı.")))
        plan.append((son + 0.2, _L("Who should take on the challenge next? Comment below!",
                                   "Sırada kim meydan okusun? Yoruma yaz!")))
        _yaz_video(cikti, tum, olay_top, yazilar, sure, plan, kd[takim_a[0]].get("seri", "top"))
        return {"yol": cikti, "kazanan": kazanan_takim, "yendi": yendi, "rakip": n_b, "sure": round(sure, 1),
                "adlar": (kah_tr, f"{n_b} RIVALS")}
    kazanan_takim = ad_a if sira_a else ad_b
    yazilar = [(0.2, 3.2, "3v3 BATTLE: WHO WINS?", (255, 255, 255), 1640)] + yazilar
    yazilar.append((son - 2.2, sure + 1, f"{kazanan_takim} WIN!", (60, 220, 255), 1600))
    plan.append((son - 2.0, _L(f"{kazanan_takim.title()} win!", f"{kazanan_takim.title()} kazandı!")))
    plan.append((son + 0.2, _L("Which teams should fight next? Comment below!", "Sırada hangi takımlar dövüşsün? Yoruma yaz!")))
    _yaz_video(cikti, tum, olay_top, yazilar, sure, plan, "gunluk")
    return {"yol": cikti, "kazanan": kazanan_takim, "sure": round(sure, 1),
            "aciklama": f"{ad_a} vs {ad_b} — 3v3 BATTLE ⚔️ Which team won? Pick the next teams in the comments 👇 #{bolum} "
                        f"#simulation #battle #3v3"}


def meydan_video(cikti: Path, kahraman: str, rakipler: list[str], tohum: int, bolum: int = 1, dil: str = "en") -> dict:
    """Meydan okuma: tek karakter arka arkaya 3 rakiple dövüşür (her maç sonrası kalan canı +15)."""
    global DIL
    DIL = dil
    _mekan_kur(tohum)
    kd = ar.kadro()
    eski_kat = ar.HASAR_KAT
    ar.HASAR_KAT = eski_kat * 1.45   # her maç kısa olsun (video ~60-100 sn)
    try:
        r_ = _takim_video(cikti, [kahraman], list(rakipler), "", "", tohum, bolum, kd, meydan=True)
        if isinstance(r_, dict):
            r_.setdefault("mekan", ARKA)
        return r_
    finally:
        ar.HASAR_KAT = eski_kat
        DIL = "en"
        ar.YUVARLAK = False


def turnuva_video(cikti: Path, kisiler: list[str], tohum: int, bolum: int = 1, dil: str = "en") -> dict:
    """4 kişilik turnuva (yorumlarda "4 kişi savaşsın" isteği): 2 yarı final, sonra final. Her maç taze canla başlar;
    finale kalanlar ilk 2 maçın kazananları. Video ~55-80 sn."""
    global DIL
    DIL = dil
    _mekan_kur(tohum)
    kd = ar.kadro()
    eski_kat = ar.HASAR_KAT
    ar.HASAR_KAT = eski_kat * 1.45   # her maç kısa olsun
    try:
        r_ = _turnuva_video(cikti, list(kisiler)[:4], tohum, bolum, kd)
        if isinstance(r_, dict):
            r_.setdefault("mekan", ARKA)
        return r_
    finally:
        ar.HASAR_KAT = eski_kat
        DIL = "en"
        ar.YUVARLAK = False


def _turnuva_video(cikti, kisiler, tohum, bolum, kd) -> dict:
    if len(kisiler) != 4:
        raise ValueError("turnuva için 4 karakter lazım")
    adlar4 = [kd[k]["ad"] for k in kisiler]
    tr4 = [ad_cevir(x) for x in adlar4]
    tum, olay_top, yazilar = [], [], []
    plan = [(0.3, _L(f"Four fighters, one winner! {', '.join(baslik(x) for x in adlar4[:3])} and {baslik(adlar4[3])}!",
                     f"Dört dövüşçü, tek kazanan! {', '.join(baslik(x) for x in adlar4[:3])} ve {baslik(adlar4[3])}!"))]
    if ARKA in MEKAN_SOZ:
        plan.append((6.5, _L(*MEKAN_SOZ[ARKA])))           # özel mekânı spiker ansın (giriş cümlesinden sonra)
    maclar = [(0, 1, _L("SEMI-FINAL 1", "YARI FİNAL 1")), (2, 3, _L("SEMI-FINAL 2", "YARI FİNAL 2")), None]
    finalist = []
    t0 = 0.0
    for j, m in enumerate(maclar):
        if m is None:
            m = (finalist[0], finalist[1], _L("FINAL", "FİNAL"))
        ia, ib, ust = m
        a, b = kd[kisiler[ia]], kd[kisiler[ib]]
        son_mac = j == 2
        th = ar.yakin_tohum(a, b, tohum + j * 97, 12, en_uzun=24.0 if son_mac else 20.0, en_kisa=10.0)
        kareler, olaylar, kazanan, bitis, _c = ar.dovus(a, b, th, True, en_uzun=24.0 if son_mac else 20.0,
                                                        kuyruk=3.0 if son_mac else 2.2)
        adlar = (a["ad"], b["ad"])
        tum += [(k, adlar, ust) for k in kareler]
        olay_top += [(t0 + t, tur, d, i) for t, tur, d, i in olaylar]
        yazilar.append((t0 + 0.1, t0 + 1.8, ust, (255, 255, 255), 1640))
        yazilar += [(t0 + b_, t0 + e_, mm, c, y) for b_, e_, mm, c, y in _olay_yazilari(olaylar, adlar, 0, (a, b))
                    if mm != "WHO WILL WIN?"]
        kaz_i = ia if kazanan == 0 else ib
        finalist.append(kaz_i)
        if son_mac:
            yazilar.append((t0 + bitis + 0.1, t0 + bitis + 9, _L(f"{adlar[kazanan]}|CHAMPION!", f"{tr4[kaz_i]}|ŞAMPİYON!"),
                            (60, 220, 255), 1600))
            plan.append((t0 + bitis + 0.3, _L(f"{baslik(adlar[kazanan])} is the champion!",
                                              f"{baslik(adlar[kazanan])} şampiyon!")))
        else:
            yazilar.append((t0 + bitis + 0.1, t0 + bitis + 2.0, _L(f"{adlar[kazanan]} TO THE FINAL!",
                                                                    f"{tr4[kaz_i]} FİNALDE!"), (60, 220, 255), 1600))
            plan.append((t0 + bitis + 0.3, _L(f"{baslik(adlar[kazanan])} goes to the final!",
                                              f"{baslik(adlar[kazanan])} finalde!")))
        t0 += len(kareler) / FPS
    son = len(tum) / FPS
    tum += [tum[-1]] * int(2.8 * FPS)
    sure = len(tum) / FPS
    yazilar = [(0.2, 3.2, _L("4 FIGHTERS|1 WINNER", "4 DÖVÜŞÇÜ|TEK KAZANAN"), (255, 255, 255), 1640)] + yazilar
    plan.append((son + 0.2, _L("Which four should fight next? Comment below!", "Sırada hangi dördü dövüşsün? Yoruma yaz!")))
    _yaz_video(cikti, tum, olay_top, yazilar, sure, plan, kd[kisiler[0]].get("seri", "top"))
    sampiyon = finalist[2]
    return {"yol": cikti, "kazanan": tr4[sampiyon], "sure": round(sure, 1), "adlar": tuple(tr4)}


def kalabalik_video(cikti: Path, kisiler: list[str], tohum: int, bolum: int = 1, dil: str = "en") -> dict:
    """3-4 karakter AYNI ANDA aynı arenada (herkes herkese): elenen arenadan çıkar, son kalan kazanır.
    Yorumlarda "4 kişi savaşsın: fire, mirror, black hole, dice" gibi istekler tam yazıldığı gibi yapılır."""
    global DIL
    DIL = dil
    _mekan_kur(tohum)
    try:
        r_ = _kalabalik_video(cikti, list(kisiler)[:4], tohum, bolum)
        if isinstance(r_, dict):
            r_.setdefault("mekan", ARKA)
        return r_
    finally:
        DIL = "en"
        ar.YUVARLAK = False


def kalabalik_tohum(ks: list, tohum: int, deneme: int = 16, en_uzun: float = 60.0) -> int:
    """Seyirlik kapışma seç: 30-58 sn sürsün, elenmeler aynı anda olmasın (aralarında nefes), son ikisi çekişmeli bitsin."""
    en_iyi, puan_en = tohum, 1e9
    sure_doldu, j = True, 0
    while j < deneme or (sure_doldu and j < deneme * 5):     # hepsi süreye kaldıysa aramayı uzat
        t = tohum + j * 7919
        j += 1
        _k, olay, z, bitis, canlar = ar.dovus(ks[0], ks[1], t, False, en_uzun=en_uzun, ekler=ks[2:])
        doldu = bitis >= en_uzun + 5.9
        elim = sorted(t_ for t_, tur, _d, _i in olay if tur == "elendi")
        puan = max(0.0, canlar[z]) / max(1.0, float(ks[z].get("can", 100))) * 100
        if bitis < 30:
            puan += 40 + (30 - bitis) * 3
        if bitis > en_uzun - 2:
            puan += 30
        for x, y in zip(elim, elim[1:]):
            if y - x < 3.0:
                puan += 15
        if elim and elim[0] < 12:
            puan += 20          # ilk eleme çok erken olmasın
        if doldu:
            puan += 300         # nakavtsız biten kapışma en son çare
        if puan < puan_en:
            en_iyi, puan_en, sure_doldu = t, puan, doldu
        if puan_en <= 8:
            break
    return en_iyi


def _kalabalik_video(cikti, kisiler, tohum, bolum) -> dict:
    if not 3 <= len(kisiler) <= 4 or len(set(kisiler)) != len(kisiler):
        raise ValueError("hep birlikte kapışma için 3-4 farklı karakter lazım")
    kd = ar.kadro()
    ks = [kd[k] for k in kisiler]
    n = len(ks)
    seri = ks[0].get("seri", "top")
    tohum = kalabalik_tohum(ks, tohum)
    kareler, olaylar, kazanan, bitis, _c = ar.dovus(ks[0], ks[1], tohum, True, en_uzun=60.0, kuyruk=4.5, ekler=ks[2:])
    adlar = tuple(k["ad"] for k in ks)
    tr = [ad_cevir(x) for x in adlar]
    ekran = adlar if DIL == "en" else tuple(tr)
    sure = len(kareler) / FPS
    elim = [(t_, i_) for t_, tur, _d, i_ in olaylar if tur == "elendi"]
    yazilar = [(0.2, 3.4, _L(f"{n} FIGHTERS|1 WINNER", f"{n} DÖVÜŞÇÜ|TEK KAZANAN"), (255, 255, 255), 1640)]
    plan = [(0.3, _L(f"{n} fighters at once! Only one survives!", f"{n} dövüşçü aynı anda! Sadece biri ayakta kalacak!"))]
    if ARKA in MEKAN_SOZ and (not elim or elim[0][0] > 6.5):
        plan.append((3.6, _L(*MEKAN_SOZ[ARKA])))           # özel mekânı spiker de ansın
    for j, (t_, i_) in enumerate(elim):
        kalan = n - j - 1
        if kalan >= 1:      # son elenme zaten NAKAVT anı: üstüne "X ELENDİ!" binmesin; kutlamadan önce kalksın
            yazilar.append((t_ + 0.05, min(t_ + 1.9, bitis + 0.2), _L(f"{adlar[i_]} IS OUT!", f"{tr[i_]} ELENDİ!"),
                            (80, 80, 255), 1600))
        if kalan >= 2:
            plan.append((t_ + 0.2, _L(f"{baslik(adlar[i_])} is out!", f"{baslik(adlar[i_])} elendi!")))
            if kalan == 2 and t_ + 3.0 < bitis:     # final çok yakınsa "son iki" yazısı KO'ya taşmasın
                yazilar.append((t_ + 2.0, min(t_ + 3.6, bitis), _L("FINAL TWO!", "SON İKİ!"), (60, 220, 255), 1600))
                plan.append((t_ + 1.6, _L("Final two!", "Son iki kişi kaldı!")))
    yazilar.append((bitis + 1.2, sure + 1, _L(f"{adlar[kazanan]} WINS!", f"{tr[kazanan]} KAZANDI!"), (60, 220, 255), 1640))
    plan.append((bitis + 0.5, _L(f"{baslik(adlar[kazanan])} wins!", f"{baslik(adlar[kazanan])} kazandı!")))
    plan.append((bitis + 2.6, _L(f"Which {n} should fight next? Comment below!",
                                  f"Sırada hangi {n} dövüşçü kapışsın? Yoruma yaz!")))
    # elenmeler ekranda patlama gibi hissettirsin (ses + kısa sarsıntı)
    olay_v = list(olaylar) + [(t_, "patlama", 0, i_) for t_, i_ in elim]
    olay_v.sort(key=lambda x: x[0])
    kurban = elim[-1][1] if elim else None
    ust = _L(f"{n}-WAY BATTLE #{bolum}", f"{n}'LÜ KAPIŞMA #{bolum}")
    _yaz_video(cikti, [(k, ekran, ust) for k in kareler], olay_v, yazilar, sure, plan, seri, bitis=bitis, kurban=kurban,
               kazanan_i=kazanan)
    return {"yol": cikti, "kazanan": tr[kazanan], "sure": round(sure, 1), "adlar": tuple(tr),
            "kapak_sn": 0.6,       # fragmanın kanca yazılı anı ("4 KİŞİ GİRDİ, 1 KİŞİ ÇIKTI")
            "ozet": (mac_ozeti(kareler, olaylar, adlar, kazanan, bitis)
                     or _L(f"Result: {adlar[kazanan]} won.", f"Sonuç: {tr[kazanan]} kazandı."))
            + _L(" Out in order: ", " Elenme sırası: ")
            + ", ".join((tr if DIL == "tr" else adlar)[i_] for _t, i_ in elim) + ".",
            "elenme": [tr[i_] for _t, i_ in elim], "kazanan_id": kisiler[kazanan],
            "kaybenler": [kisiler[i_] for _t, i_ in elim]}


_OZET_OLAY = {"evre": ("transformed", "dönüştü"), "ulti": ("used its ultimate", "süper gücünü kullandı"),
              "dirilis": ("came back to life", "dirildi"), "zaman": ("stopped time", "zamanı durdurdu"),
              "klon": ("made clones", "klon yaptı"), "girdap": ("opened a black hole", "kara delik açtı")}


def mac_ozeti(kareler, olaylar, adlar, kazanan, bitis) -> str:
    """Maçın kısa özeti (yorum cevapları videoda gerçekten ne olduğunu bilsin): kim kazandı, ne kadar canla, öne
    çıkan anlar. Örn. 'Sonuç: FIRE kazandı, canının %8'i kaldı (kıl payı). Öne çıkan: MIRROR dönüştü.'"""
    try:
        n = min(len(kareler) - 1, max(0, int((bitis or 0) * FPS)))
        f = kareler[n]["f"][kazanan]
        oran = max(0.0, float(f["can"])) / max(1.0, float(f.get("maxcan", 100)))
        yuzde = int(round(oran * 100))
        kaz = ad_cevir(adlar[kazanan]) if DIL == "tr" else adlar[kazanan]
        durum = (_L("by a hair", "kıl payı") if oran < 0.12 else _L("comfortably", "rahat") if oran > 0.6 else "")
        parca = [_L(f"Result: {kaz} won with {yuzde}% HP left", f"Sonuç: {kaz} kazandı, canının %{yuzde}'i kaldı")
                 + (f" ({durum})" if durum else "") + "."]
        anlar = []
        for _t, tur, _d, i in olaylar:
            if tur in _OZET_OLAY and isinstance(i, int) and 0 <= i < len(adlar):
                ad = ad_cevir(adlar[i]) if DIL == "tr" else adlar[i]
                m = f"{ad} {_OZET_OLAY[tur][1 if DIL == 'tr' else 0]}"
                if m not in anlar:
                    anlar.append(m)
        if anlar:
            parca.append(_L("Highlights: ", "Öne çıkan: ") + ", ".join(anlar[:3]) + ".")
        return " ".join(parca)
    except Exception:  # noqa: BLE001
        return ""


def katalog_resmi(k: dict, boyut: int = 240, evre: int | None = None) -> np.ndarray:
    """Karakterin tek resmi (BGR, koyu zemin): kafası/topu + ana silahı."""
    import cv2
    img = np.full((boyut, boyut, 3), (48, 30, 24), np.uint8)
    r = int(boyut * 0.24)
    x, y = boyut // 2, int(boyut * 0.55)
    ev = len(k.get("evreler") or []) - 1 if evre is None else evre
    for s in k.get("saldiri", []):
        if s["t"] == "bicak":
            for j in range(s.get("adet", 1)):
                a = -0.8 + j * 2 * math.pi / s.get("adet", 1)
                uz = min(s.get("uzun", 100), 110) * boyut / 260
                silah_ciz(img, s.get("sekil", "kilic"), (x + math.cos(a) * r * 0.7, y + math.sin(a) * r * 0.7),
                          (x + math.cos(a) * (r + uz), y + math.sin(a) * (r + uz)), 10, tuple(int(c) for c in k["renk"]))
        if s["t"] == "kalkan":
            cv2.ellipse(img, (x, y), (r + 18, r + 18), 0, -60, 60, (240, 240, 240), 8, cv2.LINE_AA)
    evreler = k.get("evreler") or []
    if evreler and evreler[max(0, ev)].get("aura"):
        kat = img.copy()
        cv2.circle(kat, (x, y), r + 14, tuple(int(v) for v in evreler[ev]["aura"]), -1, cv2.LINE_AA)
        img = cv2.addWeighted(kat, 0.3, img, 0.7, 0)
    karakter_ciz(img, k, x, y, r, max(0, ev), False, (0.3, 0.2), False, False)
    for s in k.get("saldiri", []):
        if s["t"] == "mermi":
            mermi_ciz(img, np.array([x + r + 30.0, y - r * 0.2]), np.array([1.0, -0.2]), s.get("sekil", "top"),
                      min(14, s.get("boy", 9)), tuple(int(c) for c in s.get("renk", k["renk"])), 0.3)
            break
    return img


def portre_top_ciz(img, k, x, y, r, evre=0, goz_kapali=False, bakis=(0.0, 0.0), sars=False, kizgin=False, t=0.0) -> None:
    """Karakterin portresi yuvarlak madalyonun içinde: arkada kostüm renginde parlak zemin, kalın renkli çerçeve,
    üstte cam parlaması. Hitbox = bu daire."""
    import cv2
    LA = cv2.LINE_AA
    if k.get("gor", {}).get("top"):
        karakter_ciz(img, k, x, y, r, evre, goz_kapali, bakis, sars, kizgin)
        return
    gov = _govde_renk(k)[0]
    n = 2 * r + 24
    c = n // 2
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    d = np.hypot(xx - c, yy - c)
    # zemin: kostüm renginde radyal parıltı
    zem = np.array(gov, np.float32)
    m = np.clip(d / r, 0, 1)[..., None]
    patch = (np.clip(_acik(gov, 0.35), 0, 255) * (1 - m) + zem * 0.55 * m).astype(np.float32)
    patch = np.clip(patch, 0, 255).astype(np.uint8)
    # portre (kafa çemberi doldursun; şapka/saç taşarsa kırpılır)
    karakter_ciz(patch, {**k, "gor": {**k.get("gor", {}), "pelerin": False}}, c, c + int(r * 0.12), int(r * 0.78), evre,
                 goz_kapali, bakis, sars, kizgin)
    # cam parlaması
    par = np.clip(1 - np.hypot((xx - (c - r * 0.35)) / (r * 0.55), (yy - (c - r * 0.55)) / (r * 0.28)), 0, 1)[..., None]
    patch = np.clip(patch.astype(np.float32) + par * 70, 0, 255).astype(np.uint8)
    alfa = np.clip(r + 0.5 - d, 0, 1)
    bgra = np.dstack([patch, (alfa * 255).astype(np.uint8)])
    koy(img, bgra, x, y)
    # çerçeve: koyu dış hat + renkli kalın halka + ince parlak iç hat
    cv2.circle(img, (x, y), r + 4, (18, 18, 18), 6, LA)
    cv2.circle(img, (x, y), r, _acik(gov, 0.15), max(4, r // 9), LA)
    cv2.circle(img, (x, y), r - max(4, r // 9) // 2 - 1, _acik(gov, 0.6), 1, LA)


# ================================================================ gerçek karakter resimleri (arena_resim klasörü)
# Kullanıcı "arena_resim/<id>.png" (ya da karakter adıyla: "hulk.png", "iron man.jpg") koyarsa o resim kullanılır:
# arka planı şeffaf PNG en iyisi; değilse köşelerdeki düz arka plan otomatik silinir. Resim yoksa kendi çizimimiz.
_SON_UST = None
RESIM_KLASORLERI = [Path("arena_resim"), Path(__file__).resolve().parent.parent / "arena_resim"]


def _resim_yolu(k: dict, poz: str = "") -> Path | None:
    """Karakter resmi; poz verilirse önce '<id>_<poz>.png' (saldiri / hasar / ozel), yoksa düz resim."""
    if not RESIM_KULLAN:
        return None
    if (k.get("gor") or {}).get("top"):
        # toplar hep kendi çizimiyle: gözlü, ifadeli parlak top (eski üretilmiş resim varsa bile o kullanılmaz,
        # yoksa bazı toplarda göz/ifade çıkmıyordu)
        return None
    adlar = [k["id"], k["ad"].lower(), k["ad"].lower().replace(" ", ""), k["ad"].lower().replace(" ", "_"),
             k["ad"].lower().replace("-", "")]
    for kl in RESIM_KLASORLERI:
        if not kl.is_dir():
            continue
        for ek in ([f"_{poz}"] if poz else []) + [""]:
            for ad in adlar:
                for uz in (".png", ".webp", ".jpg", ".jpeg"):
                    p = kl / f"{ad}{ek}{uz}"
                    if p.exists():
                        return p
    return None


@lru_cache(maxsize=256)
def _resim_yukle(yol: str) -> np.ndarray | None:
    """Resmi BGRA olarak yükle; şeffaflık yoksa kenardan düz arka planı sil; boşlukları kırp."""
    import cv2
    im = cv2.imread(yol, cv2.IMREAD_UNCHANGED)
    if im is None:
        return None
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA)
    if im.shape[2] == 3:
        bgr = im
        h, w = bgr.shape[:2]
        maske = np.zeros((h + 2, w + 2), np.uint8)
        for (x, y) in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
            cv2.floodFill(bgr.copy(), maske, (x, y), 0, (22, 22, 22), (22, 22, 22),
                          4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8))
        alfa = 255 - maske[1:-1, 1:-1]
        if (alfa > 0).mean() < 0.15:     # karakter de silindiyse silme
            alfa[:] = 255
        alfa = cv2.GaussianBlur(alfa, (3, 3), 0)
        im = np.dstack([bgr, alfa])
    ys, xs = np.where(im[:, :, 3] > 20)
    if len(xs) == 0:
        return None
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return im


@lru_cache(maxsize=8)
def _yonler(klasor: str) -> dict:
    import json
    try:
        return json.loads((Path(klasor) / "yonler.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _resim_yonu(k: dict, yol: Path) -> str:
    """Resmin baktığı yön: 'sag', 'sol' ya da 'on' (karşıya). arena_resim/yonler.json'dan; yoksa 'on' (hiç çevrilmez)."""
    return _yonler(str(yol.parent)).get(k["id"], "on")


RESIM_KULLAN = False    # False: kahramanlar kendi çizimimiz (yuvarlak top kafalar); fotoğraf/AI resimleri kullanılmaz


def resim_var(k: dict) -> bool:
    p = _resim_yolu(k)
    return p is not None and _resim_yukle(str(p)) is not None


@lru_cache(maxsize=512)
def _resim_boyutlu(yol: str, yukseklik: int, beyaz: bool) -> np.ndarray:
    import cv2
    im = _resim_yukle(yol)
    h, w = im.shape[:2]
    olcek = yukseklik / h
    if w * olcek > yukseklik * 1.3:   # çok geniş resimler taşmasın
        olcek = yukseklik * 1.3 / w
    out = cv2.resize(im, (max(2, int(w * olcek)), max(2, int(h * olcek))), interpolation=cv2.INTER_AREA)
    # koyu zeminde kaybolmasın: ince açık renkli dış hat
    a = out[:, :, 3]
    pay = 4
    out = cv2.copyMakeBorder(out, pay, pay, pay, pay, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    a = out[:, :, 3]
    hat = cv2.dilate((a > 60).astype(np.uint8) * 255, np.ones((5, 5), np.uint8))
    hat = cv2.GaussianBlur(hat, (3, 3), 0)
    alt = np.zeros_like(out)
    alt[:, :, :3] = (235, 235, 240)
    alt[:, :, 3] = (hat * 0.85).astype(np.uint8)
    af = a.astype(np.float32)[..., None] / 255
    out = np.dstack([(out[:, :, :3] * af + alt[:, :, :3] * (1 - af)).astype(np.uint8),
                     np.maximum(a, alt[:, :, 3])])
    if beyaz:   # vurulunca kısa kırmızımsı parlama
        out = out.copy()
        out[:, :, :3] = np.clip(out[:, :, :3].astype(np.float32) * 0.75 + np.array([40, 40, 110]), 0, 255).astype(np.uint8)
    return out


def resim_karakter_ciz(img, k, x, y, r, sars=False, can=None, maxcan=100.0, poz="", yon_x=1.0, egim=0.0,
                       sx=1.0, sy=1.0, ileri=(0.0, 0.0), parilti=None) -> bool:
    """Gerçek karakter resmi (örnek videolardaki gibi): hitbox dairesinin üstünde dikilen kesik görsel.
    Poz (saldırı / hasar / özel) resmi varsa onu kullanır; ayrıca rakibe döner, harekete göre eğilir, vurunca öne atılır,
    darbe yiyince geri sarsılır, duvara çarpınca ezilir. Resim yoksa False döner."""
    import cv2
    yol = _resim_yolu(k, poz)
    if yol is None or _resim_yukle(str(yol)) is None:
        return False
    yuk = int(r * 4.3)
    spr = _resim_boyutlu(str(yol), yuk, bool(sars))
    yonu = _resim_yonu(k, yol)
    if (yonu == "sag" and yon_x < 0) or (yonu == "sol" and yon_x > 0):    # hep rakibine baksın
        spr = spr[:, ::-1]
    if yonu == "on" and abs(yon_x) > 1:     # karşıya bakan resim: rakibe doğru hafif döndür (yakın taraf büyük)
        h_, w_ = spr.shape[:2]
        k_ = 0.10
        if yon_x > 0:      # rakip sağda: sağ kenar uzun, sol kenar kısa
            hedef = np.float32([[0, h_ * k_ / 2], [w_, 0], [w_, h_], [0, h_ * (1 - k_ / 2)]])
        else:
            hedef = np.float32([[0, 0], [w_, h_ * k_ / 2], [w_, h_ * (1 - k_ / 2)], [0, h_]])
        M_ = cv2.getPerspectiveTransform(np.float32([[0, 0], [w_, 0], [w_, h_], [0, h_]]), hedef)
        spr = cv2.warpPerspective(spr, M_, (w_, h_), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        spr = cv2.resize(spr, (max(2, int(w_ * 0.93)), h_))
    if parilti is not None:     # özel an: karakterin çevresinde renkli parıltı
        a_ = spr[:, :, 3]
        pay = 14
        spr = cv2.copyMakeBorder(spr, pay, pay, pay, pay, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        a_ = spr[:, :, 3]
        hale = cv2.GaussianBlur(cv2.dilate((a_ > 60).astype(np.uint8) * 255, np.ones((11, 11), np.uint8)), (15, 15), 0)
        katman = np.zeros_like(spr)
        katman[:, :, :3] = parilti[0]
        katman[:, :, 3] = (hale * parilti[1]).astype(np.uint8)
        af = a_.astype(np.float32)[..., None] / 255
        spr = np.dstack([(spr[:, :, :3] * af + katman[:, :, :3] * (1 - af)).astype(np.uint8), np.maximum(a_, katman[:, :, 3])])
    if abs(sx - 1) > 0.02 or abs(sy - 1) > 0.02:
        spr = cv2.resize(spr, (max(2, int(spr.shape[1] * sx)), max(2, int(spr.shape[0] * sy))))
    if abs(egim) > 0.5:
        h, w = spr.shape[:2]
        pay = int(max(h, w) * 0.25)
        spr = cv2.copyMakeBorder(spr, pay, pay, pay, pay, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        M = cv2.getRotationMatrix2D((spr.shape[1] / 2, spr.shape[0] / 2 + h * 0.3), egim, 1.0)
        spr = cv2.warpAffine(spr, M, (spr.shape[1], spr.shape[0]), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        dy = -pay
    else:
        dy = 0
    x += int(ileri[0])
    y += int(ileri[1])
    cv2.ellipse(img, (x, y + int(r * 0.85)), (int(r * 0.9), int(r * 0.22)), 0, 0, 360, (22, 19, 18), -1, cv2.LINE_AA)
    alt = y + int(r * 0.85) + (-dy if dy else 0)      # ayakların yeri (döndürmede eklenen boşluk kadar aşağı)
    koy(img, spr, x, alt - spr.shape[0] // 2)
    global _SON_UST
    _SON_UST = alt - spr.shape[0] - (2 * dy if dy else 0)
    if can is not None:   # örnekteki gibi kırmızı can kutusu
        bw, bh = int(r * 2.3), 38
        x0, y0 = x - bw // 2, y + int(r * 0.95)
        cv2.rectangle(img, (x0 - 2, y0 - 2), (x0 + bw + 2, y0 + bh + 2), (20, 20, 20), -1)
        cv2.rectangle(img, (x0, y0), (x0 + bw, y0 + bh), (240, 240, 240), -1)
        w = int(bw * max(0.0, can) / max(1.0, maxcan))
        cv2.rectangle(img, (x0, y0), (x0 + w, y0 + bh), (30, 30, 220), -1)
        koy(img, yazi(f"{int(math.ceil(max(0.0, can)))}", 30, (20, 20, 20), 0), x, y0 + bh // 2)
    return True
