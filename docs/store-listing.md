# Play Console Store Listing - Taslak

## Uygulama adı
Ucuz - Fiyat Karşılaştırma

## Kısa açıklama (max 80 karakter)
Market ve yemek fiyatlarını tek ekrandan karşılaştır, en ucuzu bul.

## Uzun açıklama (max 4000 karakter)
Ucuz, aynı ürün veya yemeği farklı market ve yemek platformlarında arayıp
fiyatları tek ekranda karşılaştırmanı sağlar.

Özellikler:
- Trendyol ve Migros üzerinde aynı anda arama
- Şehir bazlı sonuçlar
- Fiyat, indirim, stok durumuna veya (izin verirseniz) konumunuza en yakına göre sıralama
- Tek dokunuşla ilgili platformun ürün sayfasını açma

Ucuz, hesap oluşturmanı gerektirmez, ad/e-posta gibi kişisel bilgi istemez.
Ücretsizdir, reklamlarla desteklenir. Sadece aradığın ürünü yaz, en uygun
fiyatı gör.

## Kategori
Alışveriş (Shopping)

## İletişim e-postası
huns84@hotmail.com

## Gizlilik politikası URL
https://taucher32.github.io/ucuz/privacy-policy.html

## Content rating anketi - beklenen cevaplar
- Şiddet / cinsel içerik / küfür: Yok
- Kullanıcı tarafından oluşturulan içerik: Yok
- Reklam: Var (Google AdMob, banner + geçiş)

## Uygulama içeriği beyanları (App content)
- "Uygulamanızda reklam var mı?": **Evet**
- "Reklam kimliği (Advertising ID) kullanıyor mu?": **Evet**, amaç: Reklam veya
  pazarlama, Analiz, Dolandırıcılık önleme
  (`google_mobile_ads` AD_ID iznini manifest'e otomatik ekliyor)
- Hedef kitle: 18+ (veya 13+). Çocuklara yönelik SEÇME: AdMob kişiselleştirilmiş
  reklam + çocuk hedef kitlesi Families politikasına takılır.
- Hesap/kayıt: Gerekmiyor

## Veri Güvenliği (Data Safety) formu - sayfa sayfa cevaplar

**Uygulamanız veri topluyor veya paylaşıyor mu?**
Evet

**Tüm kullanıcı verileri aktarım sırasında şifreleniyor mu?**
Evet (HTTPS)

**Kullanıcılar veri silinmesini talep edebilir mi?**
Hayır (hesap/kayıt olmadığı için eşleştirilebilir kullanıcı verisi saklanmıyor;
bu seçeneği "Uygulanamaz" veya "Hayır" olarak işaretle)

### Veri türü: Konum
- Yaklaşık konum: **Evet topluyor**
  - Toplanma amacı: Uygulama işlevselliği ("yakınıma göre sırala")
  - Paylaşılıyor mu: Hayır
  - İsteğe bağlı mı: Evet (kullanıcı özelliği açmazsa hiç istenmez)
  - Şifrelenerek mi aktarılıyor: Evet
  - Kullanıcı silme talep edebilir mi: Hayır (sunucuda saklanmıyor, anlık kullanılıp atılıyor)
- Tam konum: Hayır toplanmıyor

### Veri türü: Uygulama etkinliği
- Uygulama içi arama geçmişi: **Evet topluyor** (arama sorgusu + şehir adı)
  - Toplanma amacı: Uygulama işlevselliği (fiyat karşılaştırma sonucu üretmek)
  - Paylaşılıyor mu: Hayır (yalnızca ilgili market/yemek platformuna arama
    amacıyla iletiliyor, bu "paylaşım" değil "işlevsel aktarım" sayılır)
  - İsteğe bağlı mı: Hayır (aramanın çalışması için gerekli)
  - Şifrelenerek mi aktarılıyor: Evet

### AdMob SDK kaynaklı veriler (Google'ın Play data disclosure sayfasına göre)
SDK bu verileri otomatik toplar ve Google ile **paylaşır**. Hepsi için:
Toplanıyor: Evet, Paylaşılıyor: Evet, İsteğe bağlı: Hayır, Şifreli: Evet (TLS),
Amaç: Reklam veya pazarlama, Analiz, Dolandırıcılık önleme/güvenlik.

- **Konum > Yaklaşık konum**: Evet (IP adresinden tahmin) — yukarıdaki konum
  maddesine "paylaşılıyor: Evet, amaç: reklam" ekle
- **Uygulama etkinliği > Uygulama etkileşimleri**: Evet (reklam gösterim/tıklama)
- **Uygulama bilgisi ve performansı > Kilitlenme günlükleri, Teşhis**: Evet
- **Cihaz veya diğer kimlikler**: Evet (Advertising ID, App set ID)

Kaynak: https://developers.google.com/admob/android/privacy/play-data-disclosure

### Diğer tüm veri türleri (kişisel bilgiler, finansal bilgiler, fotoğraf/video,
ses, dosyalar, takvim, kişiler, sağlık, mesajlar): **Hayır toplanmıyor**
(Firebase/Crashlytics/Analytics yok, hesap sistemi yok.)

## Gerekli görseller (Play Console)
- App icon: 512x512 -> `docs/store_assets/icon-512.png` (kırmızı zemin + beyaz U)
- Feature graphic: 1024x500 -> `docs/store_assets/feature-graphic.png`
- Telefon ekran görüntüleri: `docs/store_assets/screenshot-*.png`

## Release
`cd yemek_mobil_flutter && flutter build appbundle --release --dart-define-from-file=supabase.json`
`supabase.json` gitignore'da: `{"SUPABASE_URL":"...","SUPABASE_ANON_KEY":"<publishable key>"}`.
Asla service_role key koyma.
Çıktı: `build/app/outputs/bundle/release/app-release.aab`
Her yüklemede `pubspec.yaml` içindeki `version: x.y.z+N` -> N artırılmalı.
