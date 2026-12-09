# Instagram & TikTok Video İndirici

**TikTok:** Videolar TikTok'un kendi filigransız kaynağından indirilir (logo ve kapanış ekranı olmadan). Kısa linkler (vm.tiktok.com) desteklenir. Sadece herkese açık videolar.

**Toplu indirme (TikTok):** Hesap linkini yapıştır (tiktok.com/@kullaniciadi). Videolar listelenir; istediklerini ya da "Tümünü seç" ile hepsini seçip "Seçilenleri indir"e bas. Videolar sırayla iner. Tarayıcı "birden fazla dosya indirme" izni isterse "İzin ver" de.

Instagram Reels / gönderi / IGTV linkini yapıştırın; video hangi kalitelerde
yüklendiyse (4K, 2K, 1080p, 720p, 480p, 360p...) hepsi ayrı **İndir** butonu
olarak listelenir. En yüksek kalite en üstte ve "En yüksek" etiketiyle gösterilir.
Ayrıca "Sadece Ses" (M4A) indirme ve çoklu (carousel) gönderi desteği vardır.

## İnternette yayınlama (Render.com — ücretsiz plan)
1. https://github.com adresinde hesap aç, yeni bir repo oluştur ve bu klasördeki
   tüm dosyaları yükle ("Add file → Upload files").
2. https://render.com adresine GitHub hesabınla giriş yap.
3. **New → Blueprint** seç, repoyu göster. `render.yaml` sayesinde ayarlar
   otomatik gelir. **Apply**'a bas.
4. Birkaç dakika sonra `https://instagram-indirici-xxxx.onrender.com` gibi bir
   adres verilir. Site artık herkese açık.

**Çok önemli – çerezler:** Instagram, sunucu (veri merkezi) IP'lerinden gelen
isteklerin çoğunu giriş olmadan engeller. Sitenin düzgün çalışması için:
- Render panelinde servis → **Environment** → `IG_COOKIES` değişkenine
  `cookies.txt` dosyasının içeriğini olduğu gibi yapıştır.
- Bunun için ana hesabını değil, **ayrı bir yedek Instagram hesabı** kullan.
  Çok yoğun kullanımda Instagram bu hesabı geçici kısıtlayabilir.

Diğer ayarlar (isteğe bağlı ortam değişkenleri):
- `RATE_LIMIT` – bir IP'nin dakikada yapabileceği istek sayısı (varsayılan 20)
- `MAX_FILESIZE_MB` – indirilebilecek en büyük dosya (varsayılan 1024)

Render yerine Railway, Fly.io veya kendi VPS'in de olur: `Dockerfile` hazır.
VPS'te: `docker build -t igdl . && docker run -p 80:10000 -e IG_COOKIES="..." igdl`

Ücretsiz Render planında 15 dakika kullanılmayan site uyku moduna geçer, ilk
açılış ~1 dakika sürebilir. Ücretli planda bu olmaz.

## Kendi bilgisayarında çalıştırma
1. Python 3.9+ kurun (https://python.org — kurarken **"Add Python to PATH"** işaretleyin).
2. **Windows:** `baslat.bat` dosyasına çift tıklayın.
   **Mac/Linux:** `./baslat.sh`
3. Tarayıcıda http://127.0.0.1:5000 açılır.

ffmpeg ayrıca kurmanız gerekmez (`imageio-ffmpeg` paketiyle otomatik gelir).

## Giriş isteyen videolar (cookies.txt)
Instagram bazen giriş yapmadan video vermez ("login required" hatası).
Bu durumda:
1. Tarayıcınıza "Get cookies.txt LOCALLY" eklentisini kurun.
2. instagram.com'a giriş yapın, eklentiyle çerezleri dışa aktarın.
3. Dosyayı `cookies.txt` adıyla bu klasöre (app.py'nin yanına) koyun.

## Notlar
- Liste, videonun Instagram'a gerçekte yüklendiği kaliteleri gösterir. Instagram
  çoğu videoyu en fazla 1080p saklar; 4K butonu sadece video gerçekten 4K
  olarak sunuluyorsa çıkar.
- Instagram değişiklik yaptığında indirme bozulursa `baslat.bat` yeniden
  çalıştırıldığında yt-dlp otomatik güncellenir.
- Yalnızca kendi içeriklerinizi veya indirme izniniz olan videoları indirin.
