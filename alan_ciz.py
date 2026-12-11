"""Kamera goruntusu uzerinde denetim alanini (cokgen) fareyle cizip alan.json'a kaydeder.

Kullanim:
    venv\\Scripts\\python.exe alan_ciz.py                       # kameradan anlik kare ile
    venv\\Scripts\\python.exe alan_ciz.py --resim snapshots\\x.jpg # kayitli bir fotograf ile

Kontroller:
    Sol tik         nokta ekle
    Sag tik / Z     son noktayi sil
    C               hepsini temizle
    Enter / Bosluk  kaydet ve cik (en az 3 nokta)
    Esc / Q         kaydetmeden cik

Cizgiler sadece bu pencerede gorunur; kaydedilen ceza fotograflarina islenmez.
"""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

from alan import ALAN_DOSYASI, Alan
from kamera import PROJE_KLASORU, KameraHatasi, ekrana_sigdir, jpg_kaydet, jpg_oku, kare_al, rtsp_adresi

PENCERE = "Alan ciz"
ONIZLEME = PROJE_KLASORU / "snapshots" / "alan_onizleme.jpg"
YARDIM = "Sol tik: nokta | Sag tik/Z: geri al | C: temizle | Enter: kaydet | Esc: iptal"


def ciz(kare, noktalar, olcek=1.0, yardim=True):
    """Cokgeni kare uzerine cizer (kopya uzerinde). noktalar orijinal cozunurlukte."""
    tuval = kare.copy()
    pts = np.array([(round(x * olcek), round(y * olcek)) for x, y in noktalar], np.int32)
    kalinlik = 2
    if len(pts) >= 3:
        dolgu = tuval.copy()
        cv2.fillPoly(dolgu, [pts], (0, 200, 255))
        cv2.addWeighted(dolgu, 0.25, tuval, 0.75, 0, tuval)
    if len(pts) >= 2:
        cv2.polylines(tuval, [pts], len(pts) >= 3, (0, 200, 255), kalinlik, cv2.LINE_AA)
    for i, (x, y) in enumerate(pts):
        cv2.circle(tuval, (int(x), int(y)), 5, (0, 0, 255) if i == 0 else (0, 255, 0), -1, cv2.LINE_AA)
    if yardim:
        metin = f"{YARDIM}  [{len(noktalar)} nokta]"
        cv2.rectangle(tuval, (0, 0), (tuval.shape[1], 28), (0, 0, 0), -1)
        cv2.putText(tuval, metin, (8, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return tuval


def pencere_acik() -> bool:
    try:
        return cv2.getWindowProperty(PENCERE, cv2.WND_PROP_VISIBLE) >= 1
    except cv2.error:
        return False


def main() -> int:
    arg = argparse.ArgumentParser(description="Denetim alanini ciz.")
    arg.add_argument("--resim", type=Path, help="Kamera yerine bu fotograf uzerinde ciz")
    secenek = arg.parse_args()

    try:
        kare = jpg_oku(secenek.resim) if secenek.resim else kare_al(rtsp_adresi())
    except (KameraHatasi, OSError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1

    yukseklik, genislik = kare.shape[:2]
    kucuk, olcek = ekrana_sigdir(kare)

    noktalar = []
    if ALAN_DOSYASI.exists():
        eski = Alan.yukle()
        noktalar = [tuple(map(int, p)) for p in eski.olcekli_noktalar(genislik, yukseklik)]
        print(f"Mevcut alan yuklendi ({len(noktalar)} nokta). C ile temizleyip bastan cizebilirsiniz.")

    def fare(olay, x, y, _bayrak, _param):
        if olay == cv2.EVENT_LBUTTONDOWN:
            ox = min(genislik - 1, max(0, round(x / olcek)))
            oy = min(yukseklik - 1, max(0, round(y / olcek)))
            noktalar.append((ox, oy))
        elif olay == cv2.EVENT_RBUTTONDOWN and noktalar:
            noktalar.pop()

    cv2.namedWindow(PENCERE, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(PENCERE, fare)
    print(YARDIM)

    kaydedildi = False
    while True:
        cv2.imshow(PENCERE, ciz(kucuk, noktalar, olcek))
        tus = cv2.waitKey(30) & 0xFF
        if not pencere_acik() or tus in (27, ord("q"), ord("Q")):
            break
        if tus in (ord("z"), ord("Z"), 8) and noktalar:
            noktalar.pop()
        elif tus in (ord("c"), ord("C")):
            noktalar.clear()
        elif tus in (13, 10, 32):
            if len(noktalar) < 3:
                print("En az 3 nokta gerekli.")
                continue
            yol = Alan(noktalar, (genislik, yukseklik)).kaydet()
            jpg_kaydet(ciz(kare, noktalar, 1.0, yardim=False), ONIZLEME)
            print(f"Alan kaydedildi ({len(noktalar)} nokta, {genislik}x{yukseklik}) -> {yol}")
            print(f"Onizleme -> {ONIZLEME}")
            kaydedildi = True
            break

    cv2.destroyAllWindows()
    if not kaydedildi:
        print("Kaydedilmeden cikildi; alan.json degismedi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
