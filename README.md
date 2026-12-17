# Kamera_Ceza

IP kameradan gelen görüntüde plakaları okur. Plakanın **tamamı** çizdiğiniz alanın içindeyse o anın fotoğrafını `cezalar\GG.AA.YYYY\PLAKA.jpg` olarak kaydeder.

## Kurulum

Gerekenler: Windows, Python 3.12, Git ve bilgisayarla aynı ağda ONVIF destekli bir IP kamera. NVIDIA ekran kartı önerilir; yoksa program işlemciyle, daha yavaş çalışır.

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
| 8 | `notepad .env` | Ayar dosyasını açar; kameranın IP adresini, kullanıcı adını ve şifresini yazıp kaydedin |

> 7. adımı yalnızca ilk kurulumda yapın; tekrarlarsanız doldurduğunuz `.env` dosyasının üzerine yazılabilir. `.env` git'e girmez, şifre bu bilgisayarda kalır.

Kurulumdan sonra ilk çalıştırma sırası:

1. `foto_al.py` ile kameraya bağlanıldığını görün.
2. Kamerayı, plastik duba üstte ve oklu levha altta görünecek şekilde ayarlayın.
3. `alan_ciz.py` ile alanı çizin.
4. `ceza.py` ile programı başlatın.

## Komutlar

### Günlük kullanım

| Komut | Ne yapar |
|---|---|
| `venv\Scripts\python.exe ceza.py` | **Ana program.** Kamerayı kayıtlı açıya getirir, plakaları okur ve kaydeder. Durdurmak için `Ctrl+C` |
| `venv\Scripts\python.exe ceza.py --goster` | Aynısı, canlı izleme penceresiyle. Kapatmak için `Q` |

### Ayar

| Komut | Ne yapar |
|---|---|
| `venv\Scripts\python.exe alan_ciz.py` | Alanı fareyle çizdirir. Kaydederken kameranın o anki açısını ve zoom'unu da saklar. Kamerayı elle değiştirdiyseniz yeniden çalıştırın |
| `venv\Scripts\python.exe alan_ciz.py --resim snapshots\foto.jpg` | Alanı kayıtlı bir fotoğraf üzerinde çizdirir. Kamera açısı saklanmaz; bu alanla `ceza.py` yalnızca `--kontrolsuz` ile başlar |

Çizim penceresindeki tuşlar:

| Tuş | İşlev |
|---|---|
| Sol tık | Nokta ekler |
| Sağ tık / `Z` | Son noktayı siler |
| `C` | Hepsini temizler |
| `Enter` / boşluk | Kaydeder ve çıkar (en az 3 nokta) |
| `Esc` / `Q` | Kaydetmeden çıkar |

### Deneme ve sorun arama

| Komut | Ne yapar |
|---|---|
| `venv\Scripts\python.exe foto_al.py` | Kameradan tek fotoğraf alır, `snapshots` klasörüne kaydeder ve gösterir |
| `venv\Scripts\python.exe foto_al.py --gosterme` | Aynısı, fotoğrafı ekranda açmadan |
| `venv\Scripts\python.exe plaka_test.py` | `foto_al.py` ile alınmış son fotoğraftaki plakaları okur |
| `venv\Scripts\python.exe plaka_test.py --kamera` | Kameranın anlık görüntüsündeki plakaları okur |
| `venv\Scripts\python.exe plaka_test.py snapshots\foto.jpg` | Verdiğiniz fotoğraftaki plakaları okur |
| `venv\Scripts\python.exe ceza.py --ayrinti` | Atlanan plakaları ve nedenini de yazar |
| `venv\Scripts\python.exe ceza.py --kontrolsuz` | Kamera açısını kontrol etmeden başlar. Kamera kaymışsa alan yanlış yere denk gelir, **yanlış kayıt yazılabilir** |
| `venv\Scripts\python.exe ceza.py --alan baska.json` | `alan.json` yerine başka bir alan dosyası kullanır |
| `venv\Scripts\python.exe ceza.py --cikis D:\Kayitlar` | Kayıtları `cezalar` yerine başka klasöre yazar |

`ceza.py` seçenekleri birlikte kullanılabilir, örneğin `ceza.py --goster --ayrinti`.

## Kayıt kuralları

- Plakanın tamamı alanın içinde olmalı; kenara değen plaka sayılmaz.
- Okunan metin Türk plakası biçiminde, okuma güveni en az 0,80 olmalı.
- Aynı plaka 3 saniye içinde en az 2 karede aynı okunmalı.
- Aynı plaka aynı gün ikinci kez kaydedilmez.
- Fotoğrafa alan veya plaka çizimi eklenmez; yalnızca sağ alta bilgisayarın tarih ve saati yazılır.

Bir plaka yanlış okunabilir; kayıtları kullanmadan önce fotoğrafla karşılaştırın.

## Kamera açısı

- **Açılışta:** Kamera `alan.json` içindeki açı ve zoom'a döner, kalan sapma plastik dubaya bakılarak düzeltilir. Duba görünmezse alttaki oklu levha kullanılır. Açı doğrulanamazsa program başlamaz.
- **Çalışırken:** Saatte bir sapma ölçülür. Kamera oynatılmaz, yalnızca alan kaydırılır. Duba ve levha üst üste 3 ölçümde bulunamazsa ya da sapma 350 pikseli geçerse kayıt durur ve log'a yazılır.
- Duba veya levha değişirse ya da kamera başka yere takılırsa `referans` klasöründeki resimler de yenilenmelidir.

## Dosyalar

| Dosya / klasör | İçeriği |
|---|---|
| `cezalar\` | Kaydedilen fotoğraflar, gün gün |
| `logs\` | Günlük program kayıtları |
| `snapshots\` | Deneme fotoğrafları ve açı doğrulanamadığında saklanan kareler |
| `alan.json` | Çizilen alan, kamera açısı ve zoom |
| `referans\` | Duba ve levhanın tanınması için örnek resimler |
| `.env` | Kamera adresi ve şifresi |

`cezalar`, `logs`, `snapshots` ve `.env` git'e girmez.

## Sık karşılaşılan sorunlar

| Sorun | Çözüm |
|---|---|
| "Ne duba ne de oklu levha goruntude bulunabildi" | `snapshots` içindeki en yeni `duba_yok_...jpg` dosyasına bakın. Önünde araç varsa tekrar başlatın; kamera dönmüşse elle ayarlayıp `alan_ciz.py` çalıştırın |
| "Alan dosyasinda kamera acisi kayitli degil" | `alan_ciz.py` çalıştırıp `Enter` ile kaydedin |
| "Alan dosyasi yok" | `alan_ciz.py` ile alanı çizin |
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
