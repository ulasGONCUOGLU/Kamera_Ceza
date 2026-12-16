"""Plaka tespiti/okuma (fast-alpr) ve Turk plaka formati dogrulamasi."""

import re
from dataclasses import dataclass

TESPIT_MODELI = "yolo-v9-s-608-license-plate-end2end"
OCR_MODELI = "cct-s-v2-global-model"

# Turk plakasi: il kodu 01-81, ardindan
#   1 harf + 4-5 rakam   (34 A 1234)
#   2 harf + 3-4 rakam   (34 AB 123)
#   3 harf + 2-3 rakam   (34 ABC 12)
_TR_PLAKA = re.compile(
    r"^(0[1-9]|[1-7][0-9]|8[01])"
    r"(?:[A-Z]\d{4,5}|[A-Z]{2}\d{3,4}|[A-Z]{3}\d{2,3})$"
)


def temizle(metin: str) -> str:
    """OCR ciktisindaki bosluk, tire, dolgu karakterlerini atar; buyuk harfe cevirir."""
    return re.sub(r"[^A-Z0-9]", "", (metin or "").upper())


def gecerli_tr_plaka(metin: str) -> bool:
    return bool(_TR_PLAKA.match(metin))


@dataclass
class Okuma:
    plaka: str          # temizlenmis metin
    guven: float        # OCR ortalama guveni (0-1)
    tespit_guveni: float
    kutu: tuple         # (x1, y1, x2, y2)


def saglayicilar():
    """Varsa NVIDIA GPU (CUDA), yoksa CPU."""
    import onnxruntime as ort

    try:
        ort.preload_dlls()  # pip ile gelen CUDA/cuDNN DLL'lerini yukler
    except Exception:
        pass
    if "CUDAExecutionProvider" in ort.get_available_providers():
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


class PlakaOkuyucu:
    def __init__(self):
        from fast_alpr import ALPR

        self.saglayicilar = saglayicilar()
        self._alpr = ALPR(
            detector_model=TESPIT_MODELI,
            detector_providers=self.saglayicilar,
            ocr_model=OCR_MODELI,
            ocr_providers=self.saglayicilar,
        )

    def oku(self, kare) -> list[Okuma]:
        sonuc = []
        for s in self._alpr.predict(kare):
            k = s.detection.bounding_box
            metin, guven = "", 0.0
            if s.ocr is not None:
                metin = temizle(s.ocr.text)
                g = s.ocr.confidence
                if isinstance(g, (list, tuple)):
                    g = sum(g) / len(g) if g else 0.0
                guven = float(g)
            sonuc.append(Okuma(metin, guven, float(s.detection.confidence), (k.x1, k.y1, k.x2, k.y2)))
        return sonuc
