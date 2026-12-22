"""Kameraya baglanma ve kare alma ile ilgili ortak kod.

Kamera bilgileri .env'den okunur: KAMERA1_ISIM, KAMERA1_IP, KAMERA1_SIFRE ... (bkz. .env.example).
Kameranin acisini yalnizca konum.py degistirir (acilista kayitli aciya dondurme).
"""

import os
import re
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

# OpenCV'nin RTSP'yi TCP ile acmasi icin; cv2 import edilmeden once ayarlanmali.
# UDP'de kayip paketler gri/bozuk kareye yol acabiliyor.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
# FFmpeg yalnizca ciddi hatalari yazsin (cv2 import edilmeden once ayarlanmali). Bazi kameralar akisa markaya ozel ek bilgi (SEI)
# koyuyor; FFmpeg her karede "SEI type 5 ... truncated" uyarisi basiyordu. Goruntuye etkisi yok.
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "8")

import cv2  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

PROJE_KLASORU = Path(__file__).resolve().parent
ZAMAN_ASIMI_SN = 10
ISINMA_KARESI = 5  # ilk kareler bazen gri/eksik gelir, birkacini atliyoruz


class KameraHatasi(Exception):
    pass


def _env_yukle():
    env_yolu = PROJE_KLASORU / ".env"
    if not env_yolu.exists():
        raise KameraHatasi(
            ".env dosyasi bulunamadi. .env.example dosyasini .env olarak "
            "kopyalayip kamera bilgilerini doldurun."
        )
    load_dotenv(env_yolu, override=True)


def _kamera(on_ek: str, varsayilan_isim: str) -> dict:
    deger = lambda ad, v="": (os.getenv(on_ek + ad) or v).strip()
    return {
        "isim": deger("ISIM", varsayilan_isim),
        "ip": deger("IP"),
        "port": int(deger("PORT", "80") or 80),
        "kullanici": deger("KULLANICI", "admin"),
        "sifre": os.getenv(on_ek + "SIFRE", ""),
        "rtsp_url": deger("RTSP"),
    }


def kameralari_oku() -> list[dict]:
    """.env'deki kameralar (KAMERA1_..., KAMERA2_..., sirayla)."""
    _env_yukle()
    numaralar = sorted({int(m.group(1)) for a in os.environ for m in [re.match(r"KAMERA(\d+)_", a)] if m})
    kameralar = [_kamera(f"KAMERA{n}_", f"Kam{n}") for n in numaralar]
    if not kameralar and (os.getenv("KAMERA_IP") or os.getenv("RTSP_URL")):  # eski tek kamera bicimi
        k = _kamera("KAMERA_", "Kam1")
        k["port"] = int((os.getenv("KAMERA_ONVIF_PORT") or "80").strip() or 80)
        k["rtsp_url"] = (os.getenv("RTSP_URL") or "").strip()
        kameralar = [k]
    kameralar = [k for k in kameralar if k["ip"] or k["rtsp_url"]]
    if not kameralar:
        raise KameraHatasi(".env icinde kamera yok (KAMERA1_IP, KAMERA1_SIFRE ... satirlarini doldurun).")
    isimler = [k["isim"].lower() for k in kameralar]
    if len(set(isimler)) != len(isimler):
        raise KameraHatasi(".env icinde ayni isimli iki kamera var; her kameraya farkli isim verin.")
    return kameralar


def kamera_ayari(isim: str | None = None) -> dict:
    """Isimdeki kamera (buyuk/kucuk harf fark etmez); isim yoksa ilk kamera."""
    kameralar = kameralari_oku()
    if isim is None:
        return kameralar[0]
    for k in kameralar:
        if k["isim"].lower() == isim.lower():
            return k
    raise KameraHatasi(f"'{isim}' adli kamera .env icinde yok. Kameralar: "
                       + ", ".join(k["isim"] for k in kameralar))


def onvif_baglan(ayar: dict):
    from onvif import ONVIFCamera
    from zeep.transports import Transport

    return ONVIFCamera(
        ayar["ip"],
        ayar["port"],
        ayar["kullanici"],
        ayar["sifre"],
        transport=Transport(timeout=ZAMAN_ASIMI_SN, operation_timeout=ZAMAN_ASIMI_SN),
    )


def onvif_rtsp_adresi(ayar: dict) -> str:
    """ONVIF ile kamera bilgisini ve en yuksek cozunurluklu RTSP adresini okur."""
    print(f"ONVIF ile baglaniliyor: {ayar['ip']}:{ayar['port']} ...")
    try:
        kamera = onvif_baglan(ayar)
        bilgi = kamera.devicemgmt.GetDeviceInformation()
        print(
            f"  Kamera: {bilgi.Manufacturer} {bilgi.Model} "
            f"(firmware {bilgi.FirmwareVersion})"
        )

        medya = kamera.create_media_service()
        profiller = medya.GetProfiles()
    except Exception as e:  # zeep/requests cok cesitli hata firlatabiliyor
        raise KameraHatasi(
            f"ONVIF baglantisi kurulamadi: {e}\n"
            "  - IP ve ONVIF portunu kontrol edin (80, 8000, 8080, 8899, 2020 deneyin).\n"
            "  - Kamerada ONVIF acik mi ve kullanici adi/sifre dogru mu?\n"
            "  - Kamera saati cok farkliysa bazi kameralar girisi reddeder.\n"
            "  - 'Sender not Authorized': Dahua tabanli kameralarda (Bullwark vb.) ONVIF sifresi web\n"
            "    sifresinden ayridir: web arayuzunde Sistem > Hesap > ONVIF Kullanici."
        ) from e

    if not profiller:
        raise KameraHatasi("Kamera hic medya profili dondurmedi.")

    def piksel(p):
        try:
            r = p.VideoEncoderConfiguration.Resolution
            return r.Width * r.Height
        except AttributeError:
            return 0

    profil = max(profiller, key=piksel)
    try:
        r = profil.VideoEncoderConfiguration.Resolution
        print(f"  Profil: {profil.Name} ({r.Width}x{r.Height})")
    except AttributeError:
        print(f"  Profil: {profil.Name}")

    istek = medya.create_type("GetStreamUri")
    istek.ProfileToken = profil.token
    istek.StreamSetup = {"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}}
    return medya.GetStreamUri(istek).Uri


def kimlik_ekle(url: str, kullanici: str, sifre: str) -> str:
    """RTSP adresine kullanici:sifre ekler (ozel karakterler kodlanir)."""
    parca = urlsplit(url)
    if not kullanici or "@" in parca.netloc:
        return url
    host = parca.hostname or ""
    if parca.port:
        host = f"{host}:{parca.port}"
    netloc = f"{quote(kullanici, safe='')}:{quote(sifre, safe='')}@{host}"
    return urlunsplit((parca.scheme, netloc, parca.path, parca.query, parca.fragment))


def sifreyi_gizle(url: str) -> str:
    parca = urlsplit(url)
    if parca.password is None:
        return url
    netloc = parca.netloc.replace(f":{parca.password}@", ":****@")
    return urlunsplit((parca.scheme, netloc, parca.path, parca.query, parca.fragment))


def rtsp_adresi(ayar: dict) -> str:
    """Kameranin kullanici/sifre eklenmis RTSP adresini dondurur."""
    url = ayar["rtsp_url"] or onvif_rtsp_adresi(ayar)
    return kimlik_ekle(url, ayar["kullanici"], ayar["sifre"])


def kare_al(rtsp_url: str):
    print(f"RTSP aciliyor: {sifreyi_gizle(rtsp_url)}")
    yakala = cv2.VideoCapture(
        rtsp_url,
        cv2.CAP_FFMPEG,
        [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, ZAMAN_ASIMI_SN * 1000,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC, ZAMAN_ASIMI_SN * 1000,
        ],
    )
    try:
        if not yakala.isOpened():
            raise KameraHatasi(
                "RTSP akisi acilamadi. Kullanici adi/sifre veya RTSP adresi hatali olabilir; "
                "554 portunun acik oldugunu kontrol edin."
            )
        kare = None
        for _ in range(ISINMA_KARESI):
            ok, yeni = yakala.read()
            if ok and yeni is not None:
                kare = yeni
        if kare is None:
            raise KameraHatasi("Akis acildi ama kare okunamadi.")
        return kare
    finally:
        yakala.release()


class CanliKamera:
    """Arka planda kameradan surekli kare okur, her zaman en guncel kareyi tutar.

    Isleme yavas kalirsa eski kareler birikmez (gecikme olusmaz). Baglanti
    koparsa kendi kendine yeniden baglanir.
    """

    YENIDEN_DENEME_SN = 5

    def __init__(self, url_saglayici, kayitci=None):
        import logging
        import threading

        self._url_saglayici = url_saglayici
        self._log = kayitci or logging.getLogger(__name__)
        self._kilit = threading.Lock()
        self._dur = threading.Event()
        self._kare = None
        self._zaman = None
        self._sira = 0
        self._is = threading.Thread(target=self._calis, name="kamera", daemon=True)

    def baslat(self):
        self._is.start()
        return self

    def durdur(self):
        self._dur.set()
        self._is.join(timeout=ZAMAN_ASIMI_SN + 2)

    def son_kare(self, onceki_sira: int = 0):
        """(kare, zaman, sira) dondurur; onceki_sira'dan yeni kare yoksa (None, None, onceki_sira)."""
        with self._kilit:
            if self._kare is None or self._sira == onceki_sira:
                return None, None, onceki_sira
            return self._kare, self._zaman, self._sira

    def _calis(self):
        from datetime import datetime

        url = None
        while not self._dur.is_set():
            yakala = None
            try:
                if url is None:
                    url = self._url_saglayici()
                yakala = cv2.VideoCapture(
                    url,
                    cv2.CAP_FFMPEG,
                    [
                        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, ZAMAN_ASIMI_SN * 1000,
                        cv2.CAP_PROP_READ_TIMEOUT_MSEC, ZAMAN_ASIMI_SN * 1000,
                    ],
                )
                if not yakala.isOpened():
                    raise KameraHatasi("RTSP akisi acilamadi.")
                self._log.info("Kameraya baglanildi: %s", sifreyi_gizle(url))
                while not self._dur.is_set():
                    ok, kare = yakala.read()
                    if not ok or kare is None:
                        raise KameraHatasi("Kare okunamadi, baglanti koptu.")
                    with self._kilit:
                        self._kare = kare
                        self._zaman = datetime.now()
                        self._sira += 1
            except Exception as e:  # her hatada bekleyip yeniden dene
                self._log.warning("Kamera: %s %d sn sonra yeniden denenecek.", e, self.YENIDEN_DENEME_SN)
                url = None  # ONVIF'ten adresi yeniden al (IP/akis degismis olabilir)
                self._dur.wait(self.YENIDEN_DENEME_SN)
            finally:
                if yakala is not None:
                    yakala.release()


def jpg_kaydet(kare, yol: Path, kalite: int = 95) -> Path:
    """Kareyi JPG olarak kaydeder.

    cv2.imwrite Windows'ta Turkce karakterli yollara yazamiyor ("Yazılımlar"),
    bu yuzden JPG'yi bellekte uretip Python ile yaziyoruz.
    """
    yol.parent.mkdir(parents=True, exist_ok=True)
    ok, veri = cv2.imencode(".jpg", kare, [cv2.IMWRITE_JPEG_QUALITY, kalite])
    if not ok:
        raise KameraHatasi("JPG olusturulamadi.")
    yol.write_bytes(veri.tobytes())
    return yol


def jpg_oku(yol: Path):
    """cv2.imread'in Turkce karakterli yol sorununu asan okuma."""
    import numpy as np

    veri = np.frombuffer(yol.read_bytes(), np.uint8)
    kare = cv2.imdecode(veri, cv2.IMREAD_COLOR)
    if kare is None:
        raise KameraHatasi(f"Resim okunamadi: {yol}")
    return kare


def ekrana_sigdir(kare, en: int = 1280, boy: int = 720):
    """Gosterim icin kucultur; (kucuk_kare, olcek) dondurur."""
    yukseklik, genislik = kare.shape[:2]
    olcek = min(1.0, en / genislik, boy / yukseklik)
    if olcek < 1.0:
        kare = cv2.resize(kare, (int(genislik * olcek), int(yukseklik * olcek)))
    return kare, olcek
