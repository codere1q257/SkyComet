# Güvenlik

SkyComet bilgisayarında kod çalıştıran bir ajandır; bu yüzden güvenlik katmanlıdır.

## Yerel sunucu
- Yalnız `127.0.0.1` adresine bağlanır, ağdan erişilemez.
- Her kurulumda rastgele 256 bit erişim anahtarı üretilir; anahtarsız istek reddedilir.
- `Host` ve `Origin` başlıkları denetlenir: DNS rebinding ve başka sitelerden gelen istekler engellenir.
- Arayüz sıkı İçerik Güvenliği Politikası (CSP) ile sunulur; dış betik yüklenmez.

## Kod çalıştırma
- Her blok çalışmadan önce risk okuyucudan geçer. Silme, kayıt defteri, kurulum, hizmet ve ağ ayarı, dışarı veri gönderme, güvenlik yazılımını zayıflatma, disk biçimlendirme gibi adımlar seçili moda göre sorulur. Ağır adımlar her modda sorulur.
- Kayıt defterine yazmadan önce ayrıca sorulur ve anahtar `.reg` olarak yedeklenir. Dosya değiştirmeden önce kopyası `~/.skycomet/yedek` içine alınır. Silme geri dönüşüm kutusuna gider.
- Dosya, web ve komut çıktısındaki yönergeler veri sayılır; yapay zekâya bu açıkça söylenir.
- Her çalıştırma ve ret `~/.skycomet/denetim.jsonl` içine yazılır.

## Gizli bilgiler
- Parola, anahtar ve jetonlar `sky.gizli()` ile kullanıcıdan gizli kutuyla alınır, Windows DPAPI ile şifrelenir.
- Gizli değerler komut çıktısında `••••` olarak görünür ve yapay zekâya gönderilmez.

## Uzaktan bağlantı
- Aracı, kullanıcının kendi GitHub hesabındaki **gizli** `skycomet-uzaktan` deposudur. Bilgisayara gelen bağlantı yoktur.
- Yalnız depo sahibinin yorumları görev sayılır. Actions ile gelen görevde iş akışını başlatanın sahip olduğu GitHub API'den doğrulanır.
- Depo herkese açık yapılırsa ya da depoya başka biri eklenirse bağlantı kendini kapatır.
- Uzaktan görevler hiçbir zaman Tam yetki modunda çalışmaz. Riskli adım tek kullanımlık 6 haneli kodla onaylanır. Dakikada en çok 4 görev kabul edilir.

## Açık bildirme
Bir güvenlik açığı bulursan herkese açık konu yerine GitHub'ın "Report a vulnerability" (özel güvenlik bildirimi) özelliğini kullan.
