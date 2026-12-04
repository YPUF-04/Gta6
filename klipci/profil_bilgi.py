"""Hesapların profil bilgileri: /profiller komutu resim + banner + açıklamaları Telegram'a gönderir.
Resimler: profil_resimleri/<dosya>_profil.png ve <dosya>_kapak.jpg"""
from __future__ import annotations

HESAP_PROFIL = [{'hesap': 'ARENA1',
  'dosya': 'brawlverse_balls',
  'isim': 'Brawlverse Balls',
  'kullanici': 'brawlverse.balls',
  'instagram': 'weapon balls fight till one is left 🗡️\n'
               'a new fight every day\n'
               'drop the next matchup in the comments 👇',
  'tiktok': 'weapon balls fight till one is left 🗡️ new fight every day',
  'youtube': 'Two balls, two weapons, one winner. Every fight is a real physics simulation, so nobody knows how it '
             'ends — not even us.\n'
             'New fight every day. Tell us in the comments which two should fight next.',
  'facebook': 'Weapon ball fights every day. Tell us who fights next.'},
 {'hesap': 'ARENA4',
  'dosya': 'brawlverse_toplar',
  'isim': 'Brawlverse Toplar',
  'kullanici': 'brawlverse.toplar',
  'instagram': 'silahlı toplar, tek kalan kazanır 🗡️\nher gün yeni maç\nsıradaki maçı yoruma yaz 👇',
  'tiktok': 'silahlı toplar, tek kalan kazanır 🗡️ her gün yeni maç',
  'youtube': 'İki top, iki silah, tek kazanan. Her dövüş gerçek bir fizik simülasyonu; nasıl biteceğini biz de '
             'bilmiyoruz.\n'
             'Her gün yeni maç. Sıradaki maçta kimler dövüşsün, yorumlara yaz.',
  'facebook': 'Her gün silahlı top dövüşleri. Sıradaki maçı sen seç.'},
 {'hesap': 'ARENA2',
  'dosya': 'brawlverse_heroes',
  'isim': 'Brawlverse Heroes',
  'kullanici': 'brawlverse.heroes',
  'instagram': 'who would actually win? 🤔\nanime, heroes & gods, one fight a day\ndrop your matchup 👇',
  'tiktok': 'who would actually win? 🤔 one legendary fight a day',
  'youtube': 'Anime fighters, superheroes and gods settle it in the arena, each with their own powers.\n'
             'One fight every day. Comment the matchup you want to see next.',
  'facebook': 'Who would actually win? One legendary fight a day.'},
 {'hesap': 'ARENA5',
  'dosya': 'brawlverse_kahramanlar',
  'isim': 'Brawlverse Kahramanlar',
  'kullanici': 'brawlverse.kahramanlar',
  'instagram': 'kim gerçekten kazanır? 🤔\nanime, kahramanlar, tanrılar, her gün bir maç\neşleşmeni yoruma yaz 👇',
  'tiktok': 'kim gerçekten kazanır? 🤔 her gün bir efsane maç',
  'youtube': 'Anime karakterleri, süper kahramanlar ve tanrılar kendi güçleriyle arenada kapışıyor.\n'
             'Her gün bir maç. Görmek istediğin eşleşmeyi yorumlara yaz.',
  'facebook': 'Kim gerçekten kazanır? Her gün bir efsane maç.'},
 {'hesap': 'HIKAYE_TR',
  'dosya': 'sen_karar_ver',
  'isim': 'Sen Karar Ver',
  'kullanici': 'senkarariver.hikaye',
  'instagram': 'bu hikayeyi yorumlar yazıyor 📖\nher bölüm sonunda A mı B mi, sen seç\nçoğunluk ne derse o olur',
  'tiktok': 'bu hikayeyi yorumlar yazıyor 📖 A mı B mi, sen seç',
  'youtube': 'Her bölüm bir seçimle biter: A mı, B mi? Yorumlara yaz, çoğunluk ne derse sonraki bölüm öyle devam '
             'eder.\n'
             'Yeni bölümler her gün.',
  'facebook': 'Bu hikayeyi yorumlar yazıyor. Her bölüm sonunda A mı B mi?'},
 {'hesap': 'HIKAYE_EN',
  'dosya': 'you_decide',
  'isim': 'You Decide',
  'kullanici': 'yourdecide.storie',
  'instagram': 'the comments write this story 📖\nevery episode ends with A or B\nmajority wins',
  'tiktok': 'the comments write this story 📖 A or B, you pick',
  'youtube': 'Every episode ends with a choice: A or B? Comment your pick, and the majority decides what happens '
             'next.\n'
             'New episodes every day.',
  'facebook': 'The comments write this story. Every episode ends with A or B.'},
 {'hesap': 'TR',
  'dosya': 'gearly_tr',
  'isim': 'Gearly TR',
  'kullanici': 'gearly.tr',
  'instagram': "gta 6'nın en komik anları 😂\nyayıncıların tepkileri, her gün",
  'tiktok': "gta 6'nın en komik anları 😂 her gün yeni klip",
  'youtube': 'GTA 6 yayınlarından en komik ve en çılgın anlar, yayıncıların tepkileriyle.\n'
             'Kısa, altyazılı, her gün yeni.',
  'facebook': "GTA 6'nın en komik anları, her gün yeni klip."},
 {'hesap': 'EN',
  'dosya': 'gearly_en',
  'isim': 'Gearly EN',
  'kullanici': 'gearlyen',
  'instagram': 'the funniest gta 6 moments 😂\nstreamer reactions, every day',
  'tiktok': 'the funniest gta 6 moments 😂 new clips every day',
  'youtube': "The funniest and wildest moments from GTA 6 streams, with the streamers' reactions.\n"
             'Short, subtitled, new every day.',
  'facebook': 'The funniest GTA 6 moments, new clips every day.'}]


def aciklama_html(p: dict) -> str:
    """Telegram HTML mesajı: her metin <code> içinde, telefonda dokununca kopyalanır."""
    from html import escape as e
    satir = [f"📝 <b>{e(p['isim'])}</b> ({e(p['hesap'])}) — kullanıcı adı: <code>{e(p['kullanici'])}</code>",
             "", "<b>İsim</b> (her platformda):", f"<code>{e(p['isim'])}</code>"]
    for ad, baslik in (("instagram", "📸 Instagram açıklaması (Threads da aynısı)"), ("tiktok", "🎵 TikTok açıklaması"),
                       ("youtube", "▶️ YouTube kanal açıklaması"), ("facebook", "📘 Facebook sayfası 'Hakkında'")):
        satir += ["", f"<b>{baslik}:</b>", f"<code>{e(p[ad])}</code>"]
    return "\n".join(satir)
