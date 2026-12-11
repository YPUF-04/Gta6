---
name: bilgi-yaz
description: "Neden...?" bilgi videosu yaz (3D, kodla çizilen karakterler). Kullanıcı "bilgi yaz <konu>" dediğinde ya da yeni bilgi videosu konuları istediğinde kullan. Bilgiler doğrulanmış olmalı.
---

# Bilgi videosu yaz → video üret

Bilgi videoları "Neden siperler zikzaktı?" gibi merak uyandıran, **doğru** bilgiler anlatan ~80-90 saniyelik 3D
videolardır. Biçim hikaye ile aynı (bkz. `.claude/skills/hikaye-yaz/SKILL.md`), farkları:

- Dosya: `klipci/bilgi_veri/<kisa_id>.json`, tek bölüm (`"bolumler": {"1": {...}}`).
- Üst alanlar: `"tur": "bilgi"`, `"tarz": "kafa"`, `"dizi": {"tr": "SORU BAŞLIĞI?", "en": "..."}`,
  `"kaynaklar": [url...]`, `"kaynak_adlari": [ad...]` (açıklamada "Kaynak:" olarak yazılır).
- Sonda A/B yok: `"soru"` (yorumlara yazdıracak açık uçlu soru) + `"kapanis"` ("Yorumlara yaz...").
- Örnek: `klipci/bilgi_veri/siper_zikzak.json` — önce onu oku.

## Doğruluk (en önemli kural)
1. Her iddiayı yazmadan önce internette **en az iki güvenilir kaynakla** kontrol et (müze, ansiklopedi, üniversite,
   resmi kurum, bilimsel makale). Sosyal medya gönderisi kaynak değildir.
2. Emin olmadığın sayı, tarih, isim kullanma; "yaklaşık", "yüzlerce" gibi güvenli ifadeler seç.
3. Kontrol ettiğin kaynakların adreslerini `kaynaklar` alanına yaz. Açmadığın kaynağı yazma.
4. Efsane / yanlış bilinen bir şeyi anlatıyorsan bunu açıkça söyle ("aslında...").

## Yazım
- İlk sahne = soru (kanca), ilk 3 saniyede merak. 10-12 sahne, her sahnede 1-2 kısa cümle, toplam ~80 sn.
- 2-3 sebep say ("İlk sebep... İkinci sebep..."), her birinde somut bir görüntü (damga/sayaç).
- Karakterler o dönemin kıyafetiyle: `sapka` (pilot, brodie, kask, kep, fotr, silindir), `atki`, `biyik`, `gozluk`;
  ifadeler: sinsi (kendinden emin, yarı kapalı göz), mutlu, saskin, korku, kizgin...
- **ANA KARAKTER YOK.** Tek bir kahraman / sunucu / sabit anlatıcı karakter kurma. Kadro geniş olsun (3-6 kişi); her sahnede o anı yaşayan kişiler görünsün, sahneden sahneye farklı karakterler öne çıksın. Hiçbir karakter her sahnede olmasın; olayı anlatıcının sesi (karakter değil) bağlar.
- 3D mekânlar: sokak, ofis, ev, kafe, okul, banka, park, hastane, siper, havaalani, ameliyathane, otobus.
- Türkçe ve İngilizce metin birlikte (`metin_en`, `soru_en`, `kapanis_en`).

## Üret ve kontrol et
```bash
python -c "from klipci import hikaye; print(hikaye.bolum_video('<id>', '1', 'cikti.mp4', 'tr'))"
```
Kareleri çıkarıp bak (ffmpeg `-ss <sn> -frames:v 1`). Bot her gün (bilgi_saati, varsayılan 14) sıradaki yapılmamış
konuyu hikaye hesaplarına paylaşır; hemen yaptırmak için Telegram'da `/bilgi HIKAYE_TR <id>`.
