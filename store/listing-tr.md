# TasteTwin Letterboxd Scanner

## Kisa aciklama

Letterboxd sosyal agini ve halka acik film puanlarini kullanici istegiyle tarayip yerel TasteTwin'e aktarir.

## Ayrintili aciklama

TasteTwin Letterboxd Scanner, kendi Letterboxd profilinizde gorunen sosyal agi ve secili uyelerin halka acik film puanlarini (`/<username>/films/*`) ayni bilgisayardaki yerel TasteTwin uygulamasina (`http://127.0.0.1:5173`) aktaran yardimci uzantidir.

- Takip ettiklerinizi ve takipcilerinizi sayfalar boyunca tarar.
- Karsilikli takipleri ve geri takip etmeyenleri yerel TasteTwin uygulamasinda analiz etmenizi saglar.
- Istege bagli iki halkali sosyal ag taramasi ve kullanici istegiyle halka acik film puani (`/<username>/films/*`) okumasi yapar.
- Yerel TasteTwin uygulamasindan acilan profil sayfalarinda takip/takipten cikma dugmesini yalnizca vurgular; son tiklama her zaman kullaniciya aittir.
- Son basarili taramanin tarihini, ilerleme durumunu ve hesap sayilarini gosterir.
- Letterboxd sifrenizi veya kimlik dogrulama cerezlerinizi toplamaz; sonuclari yalnizca bu bilgisayardaki TasteTwin uygulamasina aktarir.

Uzanti tek basina uzak sunucu calistirmaz; sosyal ag ve film zevki analizi yerel TasteTwin masaustu uygulamasinda gerceklesir.

## Kategori

Social & Communication

## Ana dil

Turkce

## Gizlilik politikasi

https://github.com/alpalbayrak91-boop/tastetwin/blob/main/PRIVACY.md

## Ana sayfa

https://github.com/alpalbayrak91-boop/tastetwin

## Destek

https://github.com/alpalbayrak91-boop/tastetwin/issues

## v0.6.4 Guncellemesi

- Film puanlari (`ratings`) tarama durumu uzanti acilir penceresi, arka plan servis iscisi ve yerel sunucu (`server.mjs`) arasinda tam esitlendi.
- 80+ Letterboxd sistem yolu ve profil disi alt yol korumasi (`ALLOWED_PROFILE_SUBROUTES`) ile gereksiz yerel el sikisma istekleri onlendi.
- Gizlilik politikasi (`PRIVACY.md`) ve Chrome Web Store beyan metinleri tum yerel uc noktalar (`claim-scan`, `claim-manage`, `relationship-event`) ve `tabs.onUpdated` son tarama esitlemesiyle birebir uyumlu hale getirildi.
