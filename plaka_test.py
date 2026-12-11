"""fast-alpr ile bir fotograftaki plakalari bulup okur (deneme betigi).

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

SNAPSHOTS = PROJE_KLASORU / "snapshots"
SONUC = SNAPSHOTS / "plaka_test_sonuc.jpg"

TESPIT_MODELI = "yolo-v9-s-608-license-plate-end2end"
OCR_MODELI = "cct-s-v2-global-model"


def saglayicilar():
    """Varsa NVIDIA GPU (CUDA), yoksa CPU."""
    import onnxruntime as ort

    try:
        ort.preload_dlls()  # pip ile gelen CUDA/cuDNN DLL'lerini yukler
    except (AttributeError, Exception):
        pass
    mevcut = ort.get_available_providers()
    if "CUDAExecutionProvider" in mevcut:
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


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

    from fast_alpr import ALPR

    prov = saglayicilar()
    print(f"Calisma ortami: {prov[0]}")
    alpr = ALPR(
        detector_model=TESPIT_MODELI,
        detector_providers=prov,
        ocr_model=OCR_MODELI,
        ocr_providers=prov,
    )

    alpr.predict(kare)  # ilk calisma model yukleme/isinma, sureye katmiyoruz
    t = time.perf_counter()
    sonuclar = alpr.predict(kare)
    sure_ms = (time.perf_counter() - t) * 1000

    print(f"{len(sonuclar)} plaka bulundu ({sure_ms:.0f} ms):")
    cizim = kare.copy()
    for s in sonuclar:
        k = s.detection.bounding_box
        metin = s.ocr.text if s.ocr else "?"
        guven = s.ocr.confidence if s.ocr else 0
        if isinstance(guven, (list, tuple)):
            guven = sum(guven) / len(guven) if guven else 0
        print(
            f"  {metin:<10} okuma guveni {float(guven):.2f} | tespit guveni "
            f"{s.detection.confidence:.2f} | kutu ({k.x1},{k.y1})-({k.x2},{k.y2}) "
            f"{k.x2 - k.x1}x{k.y2 - k.y1} px"
        )
        cv2.rectangle(cizim, (k.x1, k.y1), (k.x2, k.y2), (0, 255, 0), 2)
        cv2.putText(cizim, metin, (k.x1, k.y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2, cv2.LINE_AA)

    jpg_kaydet(cizim, SONUC)
    print(f"Cizimli sonuc -> {SONUC}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
