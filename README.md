# Kamera_Ceza

Bir veya birden çok IP kameranın görüntüsünde plakaları okur. Plakanın **tamamı** o kamera için çizdiğiniz alanın içindeyse o anın fotoğrafını `cezalar\GG.AA.YYYY\KAMERA\PLAKA.jpg` olarak kaydeder. Bütün kameralar tek programda çalışır.

## Kurulum

Gerekenler: Windows, Python 3.12, Git ve bilgisayarla aynı ağda ONVIF destekli IP kamera(lar). NVIDIA ekran kartı önerilir; yoksa program işlemciyle, daha yavaş çalışır.

Komutları **cmd** penceresinde sırayla çalıştırın. İlk ikisinden sonraki bütün komutlar proje klasörünün içinde çalıştırılır.

| # | Komut | Ne işe yarar |
|---|---|---|
| 1 | `git clone https://github.com/ulasGONCUOGLU/Kamera_Ceza.git` | Projeyi bilgisayara indirir |
| 2 | `cd Kamera_Ceza` | Proje klasörüne girer |
| 3 | `py -3.12 -m venv venv` | Projeye özel Python ortamını (`venv` klasörü) oluşturur |
| 4 | `venv\Scripts\python.exe -m pip install -r requirements.txt` | Gerekli kütüphaneleri kurar |
| 5 | `venv\Scripts\python.exe -m pip uninstall -y opencv-python-headless` | Pencere açmayı bozan OpenCV sürümünü kaldırır |
| 6 | `venv\Scripts\python.exe -m pip install --force-reinstall --no-deps opencv-python==5.1.0.95` | Pencere açabilen OpenCV sürümünü yeniden kurar |
| 7 | `copy .env.example .env` | Kamera ayar dosyasını oluşturur |
| 8 | `notepad .env` | Ayar dosyasını açar; her kamera için ismini, IP adresini ve şifresini yazıp kaydedin (aşağıya bakın) |

> 7. adımı yalnızca ilk kurulumda yapın; tekrarlarsanız doldurduğunuz `.env` dosyasının üzerine yazılabilir. `.env` git'e girmez, şifreler bu bilgisayarda kalır.

`.env` içinde her kamera numaralı bir gruptur. Kullanıcı adı boşsa `admin`, port boşsa `80` kabul edilir:

```
KAMERA1_ISIM=Kam1
KAMERA1_IP=10.0.0.10
KAMERA1_KULLANICI=admin
KAMERA1_SIFRE=...

KAMERA2_ISIM=Kam2
KAMERA2_IP=10.0.0.11
KAMERA2_SIFRE=...
```

İsim, kayıt klasörünün adı olur ve kamerayı tanımıyla eşleştirir; sonradan değiştirirseniz o kamerayı yeniden tanımlamanız gerekir.

**Aynı kameranın iki noktası:** Aynı IP ile iki grup yazın (örneğin `Kam1` ve `Kam2`), ikisini ayrı ayrı tanımlayın. İkisi aynı anda açık olamaz; hangisinin çalışacağını `kurulum.py kapat` ve `kurulum.py ac` ile seçin.

Kurulumdan sonra ilk çalıştırma sırası:

1. `foto_al.py Kam1` ile kameraya bağlanıldığını görün.
2. Kamerayı elle istediğiniz açı ve zoom'a getirin; duba görünecek şekilde.
3. `kurulum.py tanimla Kam1` ile alanı çizin ve dubayı onaylayın. Her kamera için tekrarlayın.
4. Bundan sonra yalnızca `ceza.py` çalıştırılır.

## Komutlar

### Günlük kullanım

| Komut | Ne yapar |
|---|---|
| `venv\Scripts\python.exe ceza.py` | **Ana program.** Açık ve tanımlı bütün kameraları kayıtlı açıya getirir, plakaları okur ve kaydeder. Durdurmak için `Ctrl+C` |
| `venv\Scripts\python.exe ceza.py --goster` | Aynısı, her kamera için canlı izleme penceresiyle. Kapatmak için `Q` |
| `venv\Scripts\python.exe ceza.py --atla Kam1` | Bu çalıştırmada Kam1'i kullanmaz; bir sonraki açılışta normale döner. Birden çok kamera için `--atla Kam1,Kam3` |

### Kamera tanımlama ve açma/kapatma

| Komut | Ne yapar |
|---|---|
| `venv\Scripts\python.exe kurulum.py` | `.env`'deki kameraları, açık/kapalı durumlarını ve tanımlı olup olmadıklarını listeler |
| `venv\Scripts\python.exe kurulum.py tanimla Kam1` | Kam1'in alanını çizdirir, dubayı bulup onaylatır, kameranın o anki açısını ve zoom'unu kaydeder. Kamerayı elle değiştirdiyseniz yeniden çalıştırın; eski alan yüklenir |
| `venv\Scripts\python.exe kurulum.py kapat Kam1` | Kam1 kalıcı olarak kapanır; `ceza.py` onu açılana kadar kullanmaz |
| `venv\Scripts\python.exe kurulum.py ac Kam1` | Kam1'i yeniden açar |

Tanımlama iki adımdır. Önce alan çizilir, sonra duba onaylanır. Program dubayı kendisi bulamazsa, sabit bir işaretin etrafına fareyle kutu çizmenizi ister. O kameraya özel resim `referans\kameralar\` altına kaydedilir. Kamerada sabit bir işaret yoksa `S` ile işaretsiz kaydedilir; o zaman açılışta kamera kayıtlı açıya döner ama açı görüntüden doğrulanamaz.

Çizim penceresindeki tuşlar:

| Tuş | İşlev |
|---|---|
| Sol tık | Nokta ekler |
| Sağ tık / `Z` | Son noktayı siler |
| `C` | Hepsini temizler |
| `Enter` / boşluk | Alanı onaylar, duba adımına geçer (en az 3 nokta) |
| `Esc` / `Q` | Kaydetmeden çıkar |

Duba adımında: `Enter` doğru bulundu, `K` kendim kutu çizeyim, `S` işaretsiz kaydet, `Esc` iptal.

### Deneme ve sorun arama

| Komut | Ne yapar |
|---|---|
| `venv\Scripts\python.exe foto_al.py Kam1` | Kam1'den tek fotoğraf alır, `snapshots` klasörüne kaydeder ve gösterir. İsim yazılmazsa ilk kamera |
| `venv\Scripts\python.exe foto_al.py --gosterme` | Aynısı, fotoğrafı ekranda açmadan |
| `venv\Scripts\python.exe plaka_test.py` | `foto_al.py` ile alınmış son fotoğraftaki plakaları okur |
| `venv\Scripts\python.exe plaka_test.py --kamera Kam1` | Kam1'in anlık görüntüsündeki plakaları okur |
| `venv\Scripts\python.exe plaka_test.py snapshots\foto.jpg` | Verdiğiniz fotoğraftaki plakaları okur |
| `venv\Scripts\python.exe ceza.py --ayrinti` | Atlanan plakaları ve nedenini de yazar |
| `venv\Scripts\python.exe ceza.py --kontrolsuz` | Kamera açısını kontrol etmeden başlar. Kamera kaymışsa alan yanlış yere denk gelir, **yanlış kayıt yazılabilir** |
| `venv\Scripts\python.exe ceza.py --cikis D:\Kayitlar` | Kayıtları `cezalar` yerine başka klasöre yazar |

`ceza.py` seçenekleri birlikte kullanılabilir, örneğin `ceza.py --goster --ayrinti`.

## Kayıt kuralları

- Plakanın tamamı alanın içinde olmalı; kenara değen plaka sayılmaz.
- Okunan metin Türk plakası biçiminde, okuma güveni en az 0,80 olmalı.
- Aynı plaka 3 saniye içinde en az 2 karede aynı okunmalı.
- Aynı plaka aynı gün aynı kamerada ikinci kez kaydedilmez. Farklı kamerada görülürse o kameranın klasörüne ayrıca kaydedilir.
- Fotoğrafa alan veya plaka çizimi eklenmez; yalnızca sağ alta bilgisayarın tarih ve saati yazılır.

Bir plaka yanlış okunabilir; kayıtları kullanmadan önce fotoğrafla karşılaştırın.

## Kamera açısı

- **Açılışta:** Her kamera tanımındaki açı ve zoom'a döner, kalan sapma plastik dubaya bakılarak düzeltilir. Ucgen'de duba görünmezse alttaki oklu levha kullanılır. Açısı doğrulanamayan kamera çalıştırılmaz; diğerleri devam eder.
- **Kameraya göre yön:** Kameralar farklı takıldığı için motorun hangi yöne ve ne kadar döndürüleceği her kamerada farklıdır. Program bir kamerayı ilk düzeltişinde önce küçük bir adım atar, görüntünün nereye kaydığına bakıp yönü öğrenir ve tanımına kaydeder; sonraki açılışlarda doğrudan doğru yöne döner. Düzeltme sırasında duba kadrajdan çıkarsa kamera kayıtlı açısına geri döndürülür.
- **Çalışırken:** Açı kontrol edilmez; kamera ve bilgisayar gereksiz yere yorulmaz. Gün içinde direk kayabilir; alan belirgin kaydıysa programı yeniden başlatın, açılışta düzeltilir.
- Duba değişirse ya da kamera başka yere takılırsa `kurulum.py tanimla` ile yeniden tanımlayın.

## Dosyalar

| Dosya / klasör | İçeriği |
|---|---|
| `cezalar\` | Kaydedilen fotoğraflar, gün ve kamera klasörlerinde |
| `logs\` | Günlük program kayıtları |
| `snapshots\` | Deneme fotoğrafları ve açı doğrulanamadığında saklanan kareler |
| `ayarlar.db` | Kamera tanımları: çizilen alan, açı, zoom, duba yeri, açık/kapalı (SQLite) |
| `referans\` | Duba ve levhanın tanınması için örnek resimler; `kameralar\` altında kameraya özel olanlar |
| `.env` | Kamera isimleri, adresleri ve şifreleri |

`cezalar`, `logs`, `snapshots`, `.env`, `ayarlar.db` ve `referans\kameralar` git'e girmez. `ayarlar.db` git'te olmadığı için ara sıra yedekleyin; kaybolursa kameraları yeniden tanımlamanız gerekir.

## Sık karşılaşılan sorunlar

| Sorun | Çözüm |
|---|---|
| "Ne duba ne de oklu levha goruntude bulunabildi" | `snapshots` içindeki en yeni `duba_yok_...jpg` dosyasına bakın. Önünde araç varsa tekrar başlatın; kamera dönmüşse elle ayarlayıp `kurulum.py tanimla KAMERA` çalıştırın |
| "Tanimli degil; once kurulum.py tanimla ..." | O kamerayı `kurulum.py tanimla KAMERA` ile tanımlayın |
| "... ile ayni kamera; ikisi birden acik olamaz" | Aynı IP'li iki tanımdan birini `kurulum.py kapat KAMERA` ile kapatın |
| "Calisacak kamera yok" | `kurulum.py` ile durumlara bakın; kapalı olanı `kurulum.py ac KAMERA` ile açın |
| "ONVIF baglantisi kurulamadi: Sender not Authorized" | Şifre web'de doğru olsa bile ONVIF şifresi ayrı olabilir (Dahua tabanlı kameralar, örn. Bullwark). Web arayüzünde Sistem > Hesap > **ONVIF Kullanıcı** sekmesinde admin şifresini web şifresiyle aynı yapın. Çok sayıda hatalı deneme kamerayı bir süre kilitleyebilir |
| Pencere açılmıyor (`imshow` hatası) | Kurulumun 5. ve 6. adımlarını tekrarlayın |
| Program yavaş | Açılışta "Plaka okuyucu hazir" satırına bakın. `CUDAExecutionProvider` yazmıyorsa ekran kartı kullanılmıyordur; NVIDIA sürücüsünü güncelleyin |
| Kurulumda `CERTIFICATE_VERIFY_FAILED` | Aşağıdaki komutları çalıştırıp kurulumu aynı cmd penceresinde tekrarlayın |

Sertifika hatası, ağdaki bir güvenlik cihazı araya girdiğinde çıkar. Şu komutlar Windows'un güvendiği sertifikaları Python'a da tanıtır:

```bat
venv\Scripts\python.exe -c "import ssl,pip._vendor.certifi as c;open(r'%TEMP%\sertifika.pem','w').write('\n'.join([ssl.DER_cert_to_PEM_cert(d) for s in ('ROOT','CA') for d,e,t in ssl.enum_certificates(s) if e=='x509_asn']+[open(c.where(),encoding='ascii').read()]))"
set PIP_CERT=%TEMP%\sertifika.pem
set SSL_CERT_FILE=%TEMP%\sertifika.pem
set REQUESTS_CA_BUNDLE=%TEMP%\sertifika.pem
```
