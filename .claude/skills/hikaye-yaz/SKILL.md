---
name: hikaye-yaz
description: "Sen Karar Ver" hikaye dizisi bölümü yaz ve videosunu üret. Kullanıcı "hikaye yaz <konu>" (yeni dizi) ya da "hikaye yaz <dizi> <bölüm> <A|B>" (oylamaya göre devam bölümü) dediğinde, ya da bir sahneyi beğenmeyip değiştirmek istediğinde kullan.
---

# Hikaye yaz → video üret

Bu proje, "koca kafa" tarzı (beyaz yuvarlak kafalı, kodla çizilen karakterler) dizi videoları üretir. Her bölüm A/B
sorusuyla biter; izleyiciler yorumda seçer, bot oyları sayar ve kazanan dalı paylaşır. Senin işin: hikayeyi JSON olarak
yazmak, videoyu üretmek, karelerini kontrol etmek.

## 1. Ne isteniyor?
- **"hikaye yaz <konu>"** → yeni dizi: `klipci/hikaye_veri/<kisa_id>.json` oluştur, 1. bölümü yaz.
- **"hikaye yaz <dizi> <n> <A|B>"** → mevcut dizinin dosyasını aç, `n<A|B>` anahtarıyla (ör. `"2A"`) yeni bölüm ekle.
  Önceki bölümün soru kartında o harfin seçeneği ne idiyse hikaye ondan devam eder. Sadece A ya da B yazılmışsa
  sadece o dalı yaz. İki dal da birkaç bölüm sonra aynı noktada birleşebilir (ör. `"3"` her iki daldan sonra gelir).
- **"şu sahneyi değiştir"** → sadece o sahnenin alanlarını düzenle, videoyu yeniden üret.

## 2. Dosya biçimi (örnek: `klipci/hikaye_veri/son_yuz_lira.json` — önce onu oku)
```json
{
 "id": "kisa_id", "tarz": "kafa",
 "dizi": {"tr": "TÜRKÇE AD", "en": "ENGLISH TITLE"},
 "karakterler": {
  "AD": {"govde": [R,G,B], "yaka": "takim|kapusonlu|palto", "kravat": [R,G,B], "biyik": true,
         "gozluk": "gunes|normal", "kas": "normal|kalin", "sac": "beyaz",
         "ses": {"perde": "-15Hz", "hiz": "-10%"}}
 },
 "yerler": {"bar": "isteğe bağlı: mekânın İngilizce tarifi (insansız)"},
 "bolumler": {
  "1": {
   "sahneler": [
    {"yer": "sokak|ofis|ev|bar|okul|banka|<yeni_yer>", "kamera": "yakin|genis",
     "kisiler": [{"id": "AD", "ifade": "normal|saskin|uzgun|mutlu|sinsi|dusunceli|ciddi|kizgin", "x": 0.3, "olcek": 1.0}],
     "konusan": "AD", "replik": true,
     "duygu": "normal|korku|heyecan|uzgun|sinsi|ofke|merak|sok|fisilti|mutlu",
     "damga": {"metin": "İFLAS", "metin_en": "BROKE", "renk": [B,G,R]},
     "sayac": {"metin": "1.000.000 ₺", "renk": [B,G,R]},
     "nesne": "para|sozlesme|canta|telefon",
     "metin": "Türkçe anlatım ya da replik", "metin_en": "English line"}
   ],
   "soru": "...?", "a": "...", "b": "...", "kapanis": "Yorumlara A ya da B yaz...",
   "soru_en": "...", "a_en": "...", "b_en": "...", "kapanis_en": "..."
  }
 }
}
```
- 3D görünüm (Blender) için ek karakter alanları (hepsi isteğe bağlı): `"sac": "siyah|kahve|sari|kizil|beyaz"`,
  `"sac_tip": "kisa|uzun|topuz"`, `"esarp": [R,G,B]` (başörtüsü), `"sapka": "kep|fotr|kask|baret"` + `"sapka_renk"`,
  `"onluk": [R,G,B]`, `"pantolon": [R,G,B]`, `"yaka": "takim|kapusonlu|palto|duz"`. Renkler R,G,B.
- 3D'de hazır mekânlar: `sokak, ofis, ev, kafe (bar), okul (sinif), banka, park, hastane`. Benzer adlar en yakınına
  eşlenir (ör. `mutfak` → ev, `restoran` → kafe); bilinmeyen ad ev olur.
- `replik: true` → satırı karakter **kendi sesiyle** söyler (karakterin `ses` ayarı). Yoksa anlatıcı okur.
- `duygu` seslendirmenin tonunu belirler (korku: hızlı, gergin + kalp atışı; üzgün: yavaş, alçak).
- Aynı kişinin kıyafeti değişecekse ayrı karakter tanımla (ör. `HASAN` ve `HASAN_ZENGIN`).
- Yeni bir mekân adı kullanırsan `yerler` içine İngilizce tarifini yaz; resmi bir kez üretilir.

## 3. Yazım kuralları (izlenme için şart)
1. **İlk sahne = en çarpıcı an** (ilk 3 saniye kimse kaydırmasın): bölümün sonucunu değil, merak uyandıran şoku göster.
2. 9-10 sahne, her sahnede **1-2 kısa cümle**. Hikaye kısmı ~52 saniye, sonra 3-4 saniyelik "ne seçelim" kartı
   (toplam ~56 sn). Anlatıcı sadece soruyu sorar; A ve B ekranda yazar, okunmaz (uzun kartta izleyen kaydırıp gidiyor). Dizi 6-12 bölüm sürer (hikayeye göre); son bölüme `"son": true` yaz.
3. Somut sayılar ve eşyalar (para, sözleşme, çanta) kullan; her 2-3 sahnede bir `damga` ya da `sayac`.
   Damganın İngilizcesini `metin_en` ile yaz: İngilizce videoda çevirisi olmayan damga hiç gösterilmez.
4. Duygu değişsin: merak → üzüntü → sürpriz → gerilim. Her bölümde en az bir ters köşe.
5. Son sahne gerilimin en yüksek yeri; sonra soru: **iki seçenek de cazip** olsun (ikisi de mantıklı, bedeli farklı).
5b. **ANA KARAKTER YOK.** Tek bir kahraman / sunucu / sabit anlatıcı karakter kurma. Kadro geniş olsun (3-6 kişi); her sahnede o anı yaşayan kişiler görünsün, sahneden sahneye farklı karakterler öne çıksın. Hiçbir karakter her sahnede olmasın; olayı anlatıcının sesi (karakter değil) bağlar.
6. Gerçek kişi, marka, siyaset, şiddet detayı yok. Aile dostu dram / para / sınıf atlama / ahlaki seçim.
7. Türkçe ve İngilizce metinler ikisi de yazılsın (`metin_en`, `soru_en` ...).

## 4. Videoyu üret ve kontrol et
```bash
python -m klipci.hikaye_kafa <id> <bolum> tr cikti_tr.mp4
python -m klipci.hikaye_kafa <id> <bolum> en cikti_en.mp4
```
Sonra birkaç kare çıkarıp bak (ffmpeg ile `-ss <saniye> -frames:v 1`): yazılar taşıyor mu, kişiler üst üste mi,
damga yüzü kapatıyor mu. Sorun varsa JSON'u düzelt, tekrar üret. Videoları kullanıcıya göster.

## 5. Paylaşım
Bot (Telegram) her gün hikaye hesaplarına sıradaki bölümü kendisi yapar ve paylaşır. Hemen yaptırmak için
Telegram'da: `/hikaye HIKAYE_TR <id> <bolum>`. Diziyi değiştirmek için durum dosyasında `hikaye_dizi` ya da
config'te `"hikaye_dizi": "<id>"`.
