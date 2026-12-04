"""Hesapların profil bilgileri: /profiller komutu resim + banner + açıklamaları Telegram'a gönderir.
Resimler: profil_resimleri/<dosya>_profil.png ve <dosya>_kapak.jpg"""
from __future__ import annotations

HESAP_PROFIL = [
    {"hesap": "ARENA1", "dosya": "brawlverse_balls", "isim": "Brawlverse Balls", "kullanici": "brawlverse.balls",
     "instagram": "⚔️ Weapon balls battle to the end\n🎯 New fight every day\n👇 Comment who should fight next",
     "tiktok": "⚔️ Weapon balls fight to the end · Comment the next battle 👇",
     "youtube": "Weapon balls battle it out in the arena: swords, axes, lasers, bombs, black holes and more.\n"
                "Every fight is a real simulation, so anything can happen. New battles every day.\n"
                "Comment which two balls should fight next and we'll make it happen!",
     "facebook": "Weapon ball battles every day. Comment who should fight next!"},
    {"hesap": "ARENA4", "dosya": "brawlverse_toplar", "isim": "Brawlverse Toplar", "kullanici": "brawlverse.toplar",
     "instagram": "⚔️ Silahlı toplar son nefese kadar kapışıyor\n🎯 Her gün yeni dövüş\n👇 Sıradaki maçı yorumlarda sen seç",
     "tiktok": "⚔️ Silahlı toplar kapışıyor · Sıradaki maçı yoruma yaz 👇",
     "youtube": "Kılıç, balta, lazer, bomba, kara delik… Silahlı toplar arenada kapışıyor.\n"
                "Her dövüş gerçek bir simülasyon: sonucu kimse bilmiyor. Her gün yeni maç.\n"
                "Hangi iki top dövüşsün? Yorumlara yaz, en çok istenen maçı yapıyoruz!",
     "facebook": "Her gün silahlı top dövüşleri. Sıradaki maçı yorumlarda sen seç!"},
    {"hesap": "ARENA2", "dosya": "brawlverse_heroes", "isim": "Brawlverse Heroes", "kullanici": "brawlverse.heroes",
     "instagram": "🔥 Legends face off: anime, heroes & gods\n⚡ Who would win? Daily battles\n👇 Pick the next fight in the comments",
     "tiktok": "🔥 Who would win? Daily legend battles · Pick the next fight 👇",
     "youtube": "Who would win? Anime fighters, superheroes and mythological gods battle in the arena,\n"
                "each with their own signature powers. New battles every day.\n"
                "Comment the matchup you want to see and the most requested fight comes next!",
     "facebook": "Who would win? Daily legend battles. Comment your dream matchup!"},
    {"hesap": "ARENA5", "dosya": "brawlverse_kahramanlar", "isim": "Brawlverse Kahramanlar",
     "kullanici": "brawlverse.kahramanlar",
     "instagram": "🔥 Efsaneler karşı karşıya: anime, kahramanlar, tanrılar\n⚡ Kim kazanır? Her gün yeni dövüş\n"
                  "👇 Kimi kimle dövüştürelim? Yoruma yaz",
     "tiktok": "🔥 Kim kazanır? Her gün efsane dövüşler · Yoruma yaz 👇",
     "youtube": "Kim kazanır? Anime karakterleri, süper kahramanlar ve mitoloji tanrıları kendi özel güçleriyle kapışıyor.\n"
                "Her gün yeni dövüş.\n"
                "Görmek istediğin eşleşmeyi yorumlara yaz, en çok istenen maç sıradaki video olsun!",
     "facebook": "Kim kazanır? Her gün efsane dövüşler. Hayalindeki maçı yoruma yaz!"},
    {"hesap": "HIKAYE_TR", "dosya": "sen_karar_ver", "isim": "Sen Karar Ver", "kullanici": "senkarariver.hikaye",
     "instagram": "📖 Bu hikayeyi yorumlar yazıyor\n🅰️🅱️ Her bölüm sonunda sen seç\n👇 Çoğunluk ne derse o olur",
     "tiktok": "📖 Hikayeyi yorumlar yazıyor · A mı B mi? Sen seç 👇",
     "youtube": "Hikayenin devamına SEN karar veriyorsun.\n"
                "Her bölüm bir seçimle biter: A mı, B mi? Yorumlara yaz; çoğunluk ne derse sonraki bölüm öyle olur.\n"
                "Duygusal, şaşırtan, sınıf atlatan hikayeler. Yeni bölümler her gün.",
     "facebook": "Hikayenin devamını yorumlar seçiyor. Her bölüm sonunda A mı B mi?"},
    {"hesap": "HIKAYE_EN", "dosya": "you_decide", "isim": "You Decide", "kullanici": "yourdecide.storie",
     "instagram": "📖 The comments write this story\n🅰️🅱️ You choose at the end of every episode\n👇 Majority wins",
     "tiktok": "📖 The comments write this story · A or B? You decide 👇",
     "youtube": "YOU decide what happens next.\n"
                "Every episode ends with a choice: A or B? Comment your pick; the majority decides the next episode.\n"
                "Emotional, shocking, underdog stories. New episodes every day.",
     "facebook": "The comments write this story. A or B at the end of every episode."},
    {"hesap": "TR", "dosya": "gearly_tr", "isim": "Gearly TR", "kullanici": "gearly.tr",
     "instagram": "🎮 GTA 6'nın en komik ve en çılgın anları\n📺 Yayıncıların en iyi tepkileri her gün\n"
                  "👇 Takip et, hiçbirini kaçırma",
     "tiktok": "🎮 GTA 6'nın en komik anları · Her gün yeni klip 👇",
     "youtube": "GTA 6 yayınlarından en komik, en çılgın ve en şaşırtıcı anlar.\n"
                "Yayıncıların en iyi tepkileri, altyazılı ve kısa. Her gün yeni klipler.\n"
                "Takip et, hiçbir anı kaçırma!",
     "facebook": "GTA 6'nın en komik ve en çılgın anları, her gün yeni klip."},
    {"hesap": "EN", "dosya": "gearly_en", "isim": "Gearly EN", "kullanici": "gearlyen",
     "instagram": "🎮 The funniest & wildest GTA 6 moments\n📺 Best streamer reactions every day\n"
                  "👇 Follow so you don't miss one",
     "tiktok": "🎮 The funniest GTA 6 moments · New clips every day 👇",
     "youtube": "The funniest, wildest and most shocking moments from GTA 6 streams.\n"
                "The best streamer reactions, short and subtitled. New clips every day.\n"
                "Subscribe so you never miss a moment!",
     "facebook": "The funniest and wildest GTA 6 moments, new clips every day."},
]


def aciklama_html(p: dict) -> str:
    """Telegram HTML mesajı: her metin <code> içinde, telefonda dokununca kopyalanır."""
    from html import escape as e
    satir = [f"📝 <b>{e(p['isim'])}</b> ({e(p['hesap'])}) — kullanıcı adı: <code>{e(p['kullanici'])}</code>",
             "", "<b>İsim</b> (her platformda):", f"<code>{e(p['isim'])}</code>"]
    for ad, baslik in (("instagram", "📸 Instagram açıklaması (Threads da aynısı)"), ("tiktok", "🎵 TikTok açıklaması"),
                       ("youtube", "▶️ YouTube kanal açıklaması"), ("facebook", "📘 Facebook sayfası 'Hakkında'")):
        satir += ["", f"<b>{baslik}:</b>", f"<code>{e(p[ad])}</code>"]
    return "\n".join(satir)
