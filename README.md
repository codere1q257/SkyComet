<p align="center"><img src="skycomet/web/ikon-256.png" width="128" alt="SkyComet"></p>

<h1 align="center">SKYCOMET</h1>
<p align="center"><b>Yaz ya da söyle. Kodu yazar, çalıştırır, doğrular.</b><br>
Windows için kişisel yapay zekâ ajanı. Hazır araç listesiyle kısıtlanmaz: işi Python, PowerShell, Bash, cmd, Node ve diğer dillerde kod yazarak yapar.</p>

---

## Ne yapar

- **Gerçekten yapar.** Yapay zekâ kod bloğu yazar, SkyComet bilgisayarda hemen çalıştırır, çıktıyı geri verir. İş bitip sonuç ölçülene kadar sürer; hata alırsa nedenini okuyup başka yol dener.
- **Her dil.** Python ve PowerShell hep açık oturumdur (değişkenler adımlar arasında kalır). Bash, cmd, Node, TypeScript, Go, Rust, C/C++, Java, Ruby, PHP, Lua, R da çalışır.
- **Bütün bilgisayar.** Dosya oku/yaz/düzenle (otomatik yedek), ara, web'den getir ve ara, ekran görüntüsü, fare ve klavye, pano, pencereler, bildirim, **kayıt defteri** (yazmadan önce sorar ve `.reg` yedeği alır).
- **Tarayıcıdaki Gemini hesabınla çalışır.** API anahtarı gerekmez. Gemini takılırsa GitHub Models (GitHub girişinle) ve isteğe bağlı Gemini API kaldığı yerden sürdürür.
- **Sesli konuşma.** Mikrofona bas ve konuş; yanıtı sesli okur. Canlı konuşma modunda yanıttan sonra yeniden dinler.
- **Uzaktan bağlantı.** Telefondan GitHub üzerinden görev ver: gizli depodaki konuya yorum yaz ya da Actions'tan "SkyComet görev" iş akışını çalıştır.
- **Güvenlik kalkanı.** Silme, kayıt defteri, kurulum, ağ ayarı, dışarı veri gönderme gibi adımlar çalışmadan önce okunur ve sana sorulur. Parolalar Windows DPAPI ile şifreli kasada durur, yapay zekâya gitmez.

## Kurulum

**Hazır paket (önerilen):** [Sürümler](../../releases) sayfasından `SkyComet-x.y.z-windows-x64.zip` indir, aç, `KUR.cmd` çalıştır. Python paketin içinde gelir; ayrıca bir şey kurman gerekmez.

**Kaynak koddan:**

```powershell
git clone https://github.com/codere1q257/SkyComet
cd SkyComet
py -m pip install -r requirements.txt
py -m skycomet
```

İlk açılışta Gemini için Chrome penceresi açılır; Google hesabınla bir kez giriş yap. Comet kullanıyorsan girişin kendiliğinden alınır.

## Kullanım

| Komut | İş |
| --- | --- |
| `skycomet` | Pencereyi açar |
| `skycomet cli` | Terminalde sohbet |
| `skycomet "masaüstümdeki pdf'leri say"` | Tek görev çalıştırır |

Pencerede: `Ctrl K` komut paleti · `Ctrl N` yeni görev · `Ctrl M` mod · `Ctrl Boşluk` mikrofon · `Esc` durdur.

**Modlar:** Sıkı (her adım sorulur) · Normal (riskli adımlar sorulur) · Tam yetki (yalnız ağır adımlar sorulur) · Plan (yalnız okur, plan yapar).

## Mimari

| Yer | İş |
| --- | --- |
| `skycomet/brain.py` | Ajan döngüsü: blokları ayırır, çalıştırır, "yapamam", yapmadan "yaptım", gizlenen hata ve hazır ret cümlelerini yakalar |
| `skycomet/kernel.py` | Eller: hep açık Python/PowerShell oturumları ve tek seferlik diğer diller |
| `skycomet/sky.py` | Python oturumunda hazır `sky` yardımcıları |
| `skycomet/risk.py` | Kodu çalışmadan önce okuyan risk kalkanı |
| `skycomet/llm/` | Gemini (tarayıcı, Playwright), GitHub Models, Gemini API ve motor zinciri |
| `skycomet/server.py` | Yalnız 127.0.0.1; erişim anahtarı, Host/Origin denetimi, CSP |
| `skycomet/remote.py` | GitHub üzerinden uzaktan görev |
| `skycomet/web/` | Arayüz: amblem, yıldız alanı, açılış, ses, komut paleti |

## Güvenlik

[SECURITY.md](SECURITY.md) dosyasına bak. Sunucu dışarıya açılmaz; başka web siteleri SkyComet'e istek gönderemez. Uzaktan bağlantı yalnız senin GitHub hesabının yorumlarını kabul eder ve depo herkese açılırsa kendini kapatır.

## Lisans

MIT
