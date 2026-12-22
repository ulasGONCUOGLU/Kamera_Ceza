"""Kameraya IP uzerinden baglanip tek bir fotograf alir.

Kullanim:
    venv\\Scripts\\python.exe foto_al.py            # ilk kameradan foto al, kaydet, ekranda goster
    venv\\Scripts\\python.exe foto_al.py Kam2       # Kam2'den
    venv\\Scripts\\python.exe foto_al.py --gosterme # sadece kaydet
"""

import argparse
import sys
from datetime import datetime

import kamera  # noqa: F401  -- cv2'den once yuklenmeli (RTSP/FFmpeg ayarlari)
import cv2

from kamera import (
    PROJE_KLASORU,
    KameraHatasi,
    ekrana_sigdir,
    jpg_kaydet,
    kamera_ayari,
    kare_al,
    rtsp_adresi,
)

KAYIT_KLASORU = PROJE_KLASORU / "snapshots"


def main() -> int:
    arg = argparse.ArgumentParser(description="Kameradan tek fotograf al.")
    arg.add_argument("kamera", nargs="?", help=".env'deki kamera ismi (bos: ilk kamera)")
    arg.add_argument("--gosterme", action="store_true", help="Fotografi ekranda acma")
    secenek = arg.parse_args()

    try:
        ayar = kamera_ayari(secenek.kamera)
        kare = kare_al(rtsp_adresi(ayar))
        yol = jpg_kaydet(kare, KAYIT_KLASORU / f"test_{ayar['isim']}_{datetime.now():%Y%m%d_%H%M%S}.jpg")
    except KameraHatasi as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1

    yukseklik, genislik = kare.shape[:2]
    print(f"Basarili: {genislik}x{yukseklik} fotograf kaydedildi -> {yol}")
    if not secenek.gosterme:
        kucuk, _ = ekrana_sigdir(kare)
        cv2.imshow(yol.name, kucuk)
        print("Pencereyi kapatmak icin bir tusa basin.")
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
