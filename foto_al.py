"""Kameraya IP uzerinden baglanip tek bir fotograf alir.

Kameranin hicbir ayari degistirilmez; ONVIF yalnizca bilgi okumak
(marka/model ve RTSP adresi) icin kullanilir.

Kullanim:
    venv\\Scripts\\python.exe foto_al.py            # foto al, kaydet, ekranda goster
    venv\\Scripts\\python.exe foto_al.py --gosterme # sadece kaydet
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

# OpenCV'nin RTSP'yi TCP ile acmasi icin; cv2 import edilmeden once ayarlanmali.
# UDP'de kayip paketler gri/bozuk kareye yol acabiliyor.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

PROJE_KLASORU = Path(__file__).resolve().parent
KAYIT_KLASORU = PROJE_KLASORU / "snapshots"
ZAMAN_ASIMI_SN = 10
ISINMA_KARESI = 5  # ilk kareler bazen gri/eksik gelir, birkacini atliyoruz


class KameraHatasi(Exception):
    pass


def ayarlari_oku() -> dict:
    env_yolu = PROJE_KLASORU / ".env"
    if not env_yolu.exists():
        raise KameraHatasi(
            ".env dosyasi bulunamadi. .env.example dosyasini .env olarak "
            "kopyalayip IP, kullanici adi ve sifreyi doldurun."
        )
    load_dotenv(env_yolu)
    ayar = {
        "ip": os.getenv("KAMERA_IP", "").strip(),
        "port": int(os.getenv("KAMERA_ONVIF_PORT", "80").strip() or 80),
        "kullanici": os.getenv("KAMERA_KULLANICI", "").strip(),
        "sifre": os.getenv("KAMERA_SIFRE", ""),
        "rtsp_url": os.getenv("RTSP_URL", "").strip(),
    }
    if not ayar["ip"] and not ayar["rtsp_url"]:
        raise KameraHatasi(".env icinde KAMERA_IP bos.")
    return ayar


def onvif_rtsp_adresi(ayar: dict) -> str:
    """ONVIF ile kamera bilgisini ve en yuksek cozunurluklu RTSP adresini okur."""
    from onvif import ONVIFCamera
    from zeep.transports import Transport

    print(f"ONVIF ile baglaniliyor: {ayar['ip']}:{ayar['port']} ...")
    try:
        kamera = ONVIFCamera(
            ayar["ip"],
            ayar["port"],
            ayar["kullanici"],
            ayar["sifre"],
            transport=Transport(timeout=ZAMAN_ASIMI_SN, operation_timeout=ZAMAN_ASIMI_SN),
        )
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
            "  - Kamera saati cok farkliysa bazi kameralar girisi reddeder."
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


def kaydet(kare) -> Path:
    KAYIT_KLASORU.mkdir(exist_ok=True)
    yol = KAYIT_KLASORU / f"test_{datetime.now():%Y%m%d_%H%M%S}.jpg"
    # cv2.imwrite Windows'ta Turkce karakterli yollara yazamiyor ("Yazılımlar"),
    # bu yuzden JPG'yi bellekte uretip Python ile yaziyoruz.
    ok, veri = cv2.imencode(".jpg", kare, [cv2.IMWRITE_JPEG_QUALITY, 95])
    if not ok:
        raise KameraHatasi("JPG olusturulamadi.")
    yol.write_bytes(veri.tobytes())
    return yol


def goster(kare, baslik: str) -> None:
    yukseklik, genislik = kare.shape[:2]
    olcek = min(1.0, 1280 / genislik, 720 / yukseklik)
    if olcek < 1.0:
        kare = cv2.resize(kare, (int(genislik * olcek), int(yukseklik * olcek)))
    cv2.imshow(baslik, kare)
    print("Pencereyi kapatmak icin bir tusa basin.")
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def main() -> int:
    arg = argparse.ArgumentParser(description="Kameradan tek fotograf al.")
    arg.add_argument("--gosterme", action="store_true", help="Fotografi ekranda acma")
    secenek = arg.parse_args()

    try:
        ayar = ayarlari_oku()
        url = ayar["rtsp_url"] or onvif_rtsp_adresi(ayar)
        url = kimlik_ekle(url, ayar["kullanici"], ayar["sifre"])
        kare = kare_al(url)
        yol = kaydet(kare)
    except KameraHatasi as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1

    yukseklik, genislik = kare.shape[:2]
    print(f"Basarili: {genislik}x{yukseklik} fotograf kaydedildi -> {yol}")
    if not secenek.gosterme:
        goster(kare, yol.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
