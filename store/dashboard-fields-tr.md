# Chrome Web Store alanlari (v0.6.4)

## Ayrintili aciklama

TasteTwin Letterboxd Scanner, kendi Letterboxd profilinizde gorunen takip/takipci agini ve secili uyelerin halka acik film puanlarini (`/<username>/films/*`) kullanici veya yerel TasteTwin uygulamasi istegiyle tarar ve yalnizca ayni bilgisayarda calisan TasteTwin masaustu uygulamasina (`http://127.0.0.1:5173`) aktarir. Karsilikli takipleri, geri takip etmeyenleri, istege bagli iki halkali sosyal agi ve zevk uyumunu yerel olarak analiz etmeye yardim eder. Son basarili taramanin tarihini ve hesap sayilarini gosterir. Letterboxd sifresini veya kimlik dogrulama cerezlerini toplamaz.

## Tek amac

Kullanicinin acilir pencereden veya ayni bilgisayardaki yerel TasteTwin uygulamasindan baslattigi Letterboxd takip/takipci agi taramasini, halka acik film puanlari (`/<username>/films/*`) okumasini ve kullanici onayli takip dugmesi vurgulama kilavuzunu yurutup sonucu yerel TasteTwin uygulamasina aktarmak.

## activeTab gerekcesi

Kullanici acilir penceredeki `Takip + baglantili agi tara`, `Kaldigi yerden devam et` veya `Taramayi iptal et` dugmesine bastiginda yalnizca o anda acik olan Letterboxd profil sekmesine komut gondermek icin kullanilir.

## Ana makine izni gerekcesi

`https://letterboxd.com/*` izni, kullanicinin veya yerel uygulamanin baslattigi takip/takipci sayfalarini ve uyelerin halka acik film puanlari sayfalarini (`/<username>/films/*`) okumak ve profil sayfasindaki yerel takip dugmesini vurgulamak icin kullanilir. `http://127.0.0.1:5173/*` izni, tarama sonuclarini, ilerleme/kontrol noktalarini ve bekleyen yerel uygulama isteklerini (`claim-scan`, `claim-manage`, `relationship-event`, `film-ratings`) yalnizca ayni bilgisayardaki TasteTwin uygulamasina aktarmak ve `http://127.0.0.1:5173/` sekmesi yuklendiginde (`chrome.tabs.onUpdated`) onbellekteki son taramayi esitlemek icin kullanilir.

## storage gerekcesi

Son basarili taramanin kullanici adi, tarihi, takip/takipci sayilari, tarama gecmisi ozeti ve devam eden taramanin ilerlemesi `chrome.storage.local` icinde saklanir; popup kapanip yeniden acildiginda veya yerel uygulama yeniden basladiginda durum korunur.

## Uzak kod kullanimi

Uzaktan kod calistirilmaz. Tum JavaScript ve CSS dosyalari uzanti paketinin icindedir (`default-src 'self'; script-src 'self'; object-src 'self'; style-src 'self'; connect-src 'self' http://127.0.0.1:5173; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`). Ag istekleri yalnizca Letterboxd sayfalarini okumak ve JSON sonucunu yerel TasteTwin uygulamasina (`http://127.0.0.1:5173`) aktarmak icindir.

## Veri kullanimi

- Kimligi belirleyebilecek bilgiler: Evet; yalnizca Letterboxd kullanici adlari ve halka acik gorunen adlar.
- Web sitesi icerigi: Evet; takip/takipci listeleri, halka acik gorunen adlar, halka acik profil gorseli adresleri (avatarUrl) ve `/<username>/films/*` sayfalarindaki halka acik film basliklari, kisa adlari (slug), yillari, yildiz puanlari ve begeni isaretleri.
- Web gecmisi: Hayir.
- Kimlik dogrulama bilgileri: Hayir; sifre ve cerezler okunmaz veya aktarilmaz.
- Konum, finans, saglik, iletisim veya reklam verisi: Hayir.
- Veriler satilmaz, reklam icin kullanilmaz ve ucuncu taraflarla paylasilmaz.

## Form secimleri

- Dil: Turkce
- Kategori: Social & Communication
- Gizlilik politikasi: https://github.com/alpalbayrak91-boop/tastetwin/blob/main/PRIVACY.md
- Ana sayfa: https://github.com/alpalbayrak91-boop/tastetwin
- Destek: https://github.com/alpalbayrak91-boop/tastetwin/issues
- Sinirli Kullanim sertifikasi: Isaretle
- Dagitim: Herkese acik, ucretsiz, tum bolgeler

## Film puanlari ve yerel uygulama eslesmesi (v0.6.4)

- Kullanici uzanti acilir penceresinden veya yerel TasteTwin uygulamasindan (`http://127.0.0.1:5173`) acikca baslattiginda, uyelerin halka acik film puanlari (`/<username>/films/*`) okunur ve yalnizca ayni bilgisayardaki TasteTwin uygulamasina aktarilir.
- Yerel uygulama tarafindan olusturulan bekleyen tarama (`claim-scan`) veya takip/takipten cikma dugmesi vurgulama (`claim-manage` / `relationship-event`) istekleri yalnizca gecerli Letterboxd profil alt yollarinda (`/<username>/`, `/<username>/following/*`, `/<username>/followers/*`, `/<username>/films/*`) kontrol edilir; `/film/*`, `/search/*`, `/settings/*`, `/watchlist/*` gibi 80+ sistem yolunda ve `/<username>/film/*`, `/<username>/list/*` gibi alt sayfalarda hicbir ag istegi yapilmaz. Uzanti takip/takipten cikma dugmesine asla otomatik tiklamaz; son onay her zaman kullanicinin kendi tiklamasiyla gerceklesir.
