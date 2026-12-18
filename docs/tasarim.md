# SkyComet — Tasarım notu (2026-12-18)

## Amaç
Comet'in (OpenGenoX 3.3.4) daha güçlü, Python tabanlı yeni hali. Kullanıcı yazar ya da söyler; SkyComet
Python, PowerShell, Bash, cmd, Node ve başka dillerde kodu kendisi yazar, çalıştırır, hatayı düzeltir,
sonucu ölçüp doğrulayana kadar durmaz. Hazır araç listesiyle kısıtlanmaz.

## Seçilen yol
- Beyin: kullanıcının tarayıcıdaki Gemini hesabı (gemini.google.com), Playwright ile gerçek Chrome profili.
  Comet'in çerezle iç adrese istek atma yolu (kopmanın nedeni) kullanılmaz.
- Yedekler: Ollama (yerel), isteğe bağlı Gemini API anahtarı. Biri takılırsa sıradaki kaldığı yerden sürer.
- Hız: Gemini sohbeti açık kalır; her adımda yalnız yeni çıktı gönderilir (Comet tüm geçmişi yolluyordu).
- Eller: hep açık Python ve PowerShell oturumları + tek seferlik bash/cmd/node/diğer diller.
  Python'da hazır `sky` kitaplığı: dosya oku/yaz/düzenle (otomatik yedek), bul, ara, web getir/ara,
  ekran görüntüsü, fare/klavye, pano, kayıt defteri (yazma onaylı), gizli kasa, onay, soru.
- Güvenlik: risk okuyucu (Comet'ten genişletildi: kayıt defteri, winreg, bash rm -rf ...), modlar
  sıkı / normal / tam / plan. Silme, kayıt defteri, kurulum, gönderme sorulur.
- Arayüz: aiohttp + WebSocket, karanlık uzay teması, açılış animasyonu, parçacıklı SkyComet karakteri,
  canlı kod/çıktı kartları, onay kartları, komut paleti, sesli konuşma (Chrome ses tanıma + sesli okuma).
- CLI: `skycomet` — aynı sunucuya bağlanır, animasyonlu renkli terminal.
- Dağıtım: gömülü Python'lu zip + kur.ps1; GitHub'da ayrı depo (codere1q257/SkyComet).

## Comet'ten alınanlar
Modlar, risk onayı, gizli kasa (DPAPI), kullanıcı notları (hafıza), gerçek klasör yolları (OneDrive),
değiştirmeden önce yedek, sohbet geçmişi, ekran görüntüsü ekleme, denetim kaydı, model zinciri,
yarım bırakma / "yapamam" / yapmadan "yaptım" yakalama, CLI komutları (/yeni /model /mod /klasor /ekran ...).

## Comet'te düzeltilenler
1. Çerezli iç API → gerçek tarayıcı oturumu + sağlık testi + kendini onarma.
2. Her adımda 60 bin karakter geçmiş → durumlu sohbet, yalnız yeni çıktı.
3. Python yoksa "winget ile kur" → Python paketle birlikte gelir.
4. Yalnız 2 dil → her dil; yalnız 3 blok sınırı → 6.
5. Tek dev dosya → modüller ve testler.
