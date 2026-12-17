"""Denetim alani (cokgen): kaydetme, yukleme ve "plaka tamamen icinde mi" kontrolu."""

import json
import math
from pathlib import Path

import cv2
import numpy as np

from kamera import PROJE_KLASORU

ALAN_DOSYASI = PROJE_KLASORU / "alan.json"


class Alan:
    """Kamera cozunurlugunde tanimli bir cokgen.

    Noktalar, alanin cizildigi cozunurlukle birlikte saklanir; kamera farkli
    cozunurlukte kare verirse noktalar orantili olarak olceklenir.
    """

    def __init__(self, noktalar, cozunurluk, referans=None):
        if len(noktalar) < 3:
            raise ValueError("Cokgen icin en az 3 nokta gerekli.")
        self.noktalar = [(int(x), int(y)) for x, y in noktalar]
        self.cozunurluk = (int(cozunurluk[0]), int(cozunurluk[1]))  # (genislik, yukseklik)
        # alan cizilirken dubanin/levhanin yeri, kameranin acisi ve zoom'u (bkz. konum.py)
        self.referans = referans
        self._maske = None
        self._maske_boyutu = None

    # --- dosya ---------------------------------------------------------------
    def kaydet(self, yol: Path = ALAN_DOSYASI) -> Path:
        veri = {"cozunurluk": list(self.cozunurluk), "noktalar": [list(n) for n in self.noktalar]}
        if self.referans:
            veri["referans"] = self.referans
        yol.write_text(json.dumps(veri, indent=2), encoding="utf-8")
        return yol

    @classmethod
    def yukle(cls, yol: Path = ALAN_DOSYASI) -> "Alan":
        veri = json.loads(yol.read_text(encoding="utf-8"))
        return cls(veri["noktalar"], veri["cozunurluk"], veri.get("referans"))

    def kaydirilmis(self, dx: float, dy: float) -> "Alan":
        """Kamera sapmasi kadar kaydirilmis kopya; dosyadaki alan degismez."""
        return Alan([(round(x + dx), round(y + dy)) for x, y in self.noktalar], self.cozunurluk)

    # --- geometri ------------------------------------------------------------
    def olcekli_noktalar(self, genislik: int, yukseklik: int) -> np.ndarray:
        sx = genislik / self.cozunurluk[0]
        sy = yukseklik / self.cozunurluk[1]
        return np.array([(round(x * sx), round(y * sy)) for x, y in self.noktalar], np.int32)

    def maske(self, genislik: int, yukseklik: int) -> np.ndarray:
        """Alan icindeki pikseller 1, disindakiler 0. Boyut basina bir kez hesaplanir."""
        if self._maske is None or self._maske_boyutu != (genislik, yukseklik):
            m = np.zeros((yukseklik, genislik), np.uint8)
            cv2.fillPoly(m, [self.olcekli_noktalar(genislik, yukseklik)], 1)
            self._maske = m
            self._maske_boyutu = (genislik, yukseklik)
        return self._maske

    def kutu_tamamen_icinde(self, kutu, genislik: int, yukseklik: int) -> bool:
        """(x1, y1, x2, y2) kutusunun TAMAMI alanin icindeyse True.

        Kutunun tek bir pikseli bile disarida kalirsa False. Bu yuzden plakanin
        sadece ucu alana degdiginde sayilmaz. Kontrol yalnizca kutunun
        kapladigi kucuk bolgede yapildigi icin hizlidir.
        """
        x1, y1, x2, y2 = kutu
        x1, y1 = math.floor(x1), math.floor(y1)
        x2, y2 = math.ceil(x2), math.ceil(y2)
        if x1 < 0 or y1 < 0 or x2 > genislik or y2 > yukseklik or x2 <= x1 or y2 <= y1:
            return False
        return bool(self.maske(genislik, yukseklik)[y1:y2, x1:x2].all())
