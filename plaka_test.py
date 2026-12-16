"""Bir fotograftaki plakalari bulup okur (deneme betigi).

Kullanim:
    venv\\Scripts\\python.exe plaka_test.py                    # snapshots\\ icindeki en yeni foto
    venv\\Scripts\\python.exe plaka_test.py snapshots\\x.jpg
    venv\\Scripts\\python.exe plaka_test.py --kamera           # kameradan anlik kare

Sonuc cizimli olarak snapshots\\plaka_test_sonuc.jpg dosyasina kaydedilir.
Bu cizimler sadece deneme icindir; ceza fotograflarina islenmez.
"""

import argparse
import sys
import time
from pathlib import Path

import cv2

from kamera import PROJE_KLASORU, KameraHatasi, jpg_kaydet, jpg_oku, kare_al, rtsp_adresi
from plaka import PlakaOkuyucu, gecerli_tr_plaka

SNAPSHOTS = PROJE_KLASORU / "snapshots"
SONUC = SNAPSHOTS / "plaka_test_sonuc.jpg"


def main() -> int:
    arg = argparse.ArgumentParser()
    arg.add_argument("resim", nargs="?", type=Path)
    arg.add_argument("--kamera", action="store_true")
    secenek = arg.parse_args()

    try:
        if secenek.kamera:
            kare = kare_al(rtsp_adresi())
        else:
            yol = secenek.resim or max(SNAPSHOTS.glob("test_*.jpg"), key=lambda p: p.stat().st_mtime)
            print(f"Resim: {yol}")
            kare = jpg_oku(yol)
    except (KameraHatasi, OSError, ValueError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1

    okuyucu = PlakaOkuyucu()
    print(f"Calisma ortami: {okuyucu.saglayicilar[0]}")
    okuyucu.oku(kare)  # ilk calisma model yukleme/isinma, sureye katmiyoruz
    t = time.perf_counter()
    okumalar = okuyucu.oku(kare)
    sure_ms = (time.perf_counter() - t) * 1000

    print(f"{len(okumalar)} plaka bulundu ({sure_ms:.0f} ms):")
    cizim = kare.copy()
    for o in okumalar:
        x1, y1, x2, y2 = o.kutu
        gecerli = gecerli_tr_plaka(o.plaka)
        print(
            f"  {o.plaka or '?':<10} {'gecerli' if gecerli else 'GECERSIZ':<8} okuma {o.guven:.2f} | "
            f"tespit {o.tespit_guveni:.2f} | {x2 - x1}x{y2 - y1} px"
        )
        renk = (0, 255, 0) if gecerli else (0, 0, 255)
        cv2.rectangle(cizim, (x1, y1), (x2, y2), renk, 2)
        cv2.putText(cizim, o.plaka or "?", (x1, y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.9, renk, 2, cv2.LINE_AA)

    jpg_kaydet(cizim, SONUC)
    print(f"Cizimli sonuc -> {SONUC}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
