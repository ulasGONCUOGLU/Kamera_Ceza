"""Ana program: kameradan surekli okur, alanin icinde plaka gorurse fotograf kaydeder.

Kayit kurallari:
  - Plakanin TAMAMI alan.json'daki cokgenin icinde olmali.
  - Okunan metin gecerli bir Turk plakasi olmali ve okuma guveni yeterli olmali.
  - Ayni plaka art arda birkac karede ayni okunmali (yanlis okumayi onler).
  - Ayni plaka o gun zaten kaydedildiyse tekrar kaydedilmez.
  - Kayit: cezalar/GG.AA.YYYY/PLAKA.jpg; kamera goruntusu oldugu gibi,
    sadece sag altta tarih-saat yazar (bilgisayar saati).

Acilista kamera kayitli aci ve zoom'a getirilir, kalan sapma duzeltilir (bkz. konum.py).
Aci dogrulanamazsa program baslamaz. Calisirken saatte bir yeniden olculur; kamera
oynatilmaz, yalnizca alan kaydirilir.

Kullanim:
    venv\\Scripts\\python.exe ceza.py            # calistir (durdurmak icin Ctrl+C)
    venv\\Scripts\\python.exe ceza.py --goster   # canli izleme penceresiyle (Q ile cikis)
    venv\\Scripts\\python.exe ceza.py --kontrolsuz # aci kontrolu yapmadan baslat
"""

import argparse
import logging
import sys
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from alan import ALAN_DOSYASI, Alan
from kamera import PROJE_KLASORU, CanliKamera, ekrana_sigdir, jpg_kaydet
from konum import SapmaTakibi, hizala
from plaka import Okuma, PlakaOkuyucu, gecerli_tr_plaka

CEZA_KLASORU = PROJE_KLASORU / "cezalar"
LOG_KLASORU = PROJE_KLASORU / "logs"

ONAY_SAYISI = 2        # ayni plaka kac karede okunursa kaydedilsin
ONAY_PENCERESI_SN = 3  # bu okumalar kac saniye icinde olmali
MIN_OKUMA_GUVENI = 0.80

log = logging.getLogger("ceza")


def tarih_saat_yaz(kare, zaman: datetime):
    """Karenin kopyasina sag alt koseye tarih-saat yazar (siyah kenarli beyaz yazi)."""
    cikti = kare.copy()
    yukseklik, genislik = cikti.shape[:2]
    metin = zaman.strftime("%d.%m.%Y %H:%M:%S")
    olcek = yukseklik / 1080
    font, boyut = cv2.FONT_HERSHEY_SIMPLEX, 1.1 * olcek
    kalinlik = max(1, round(2 * olcek))
    (w, h), taban = cv2.getTextSize(metin, font, boyut, kalinlik)
    bosluk = round(20 * olcek)
    konum = (genislik - w - bosluk, yukseklik - bosluk - taban)
    cv2.putText(cikti, metin, konum, font, boyut, (0, 0, 0), kalinlik + max(2, round(3 * olcek)), cv2.LINE_AA)
    cv2.putText(cikti, metin, konum, font, boyut, (255, 255, 255), kalinlik, cv2.LINE_AA)
    return cikti


def ceza_yolu(klasor: Path, plaka: str, zaman: datetime) -> Path:
    return klasor / zaman.strftime("%d.%m.%Y") / f"{plaka}.jpg"


class CezaKaydedici:
    def __init__(
        self,
        alan: Alan,
        klasor: Path = CEZA_KLASORU,
        onay_sayisi: int = ONAY_SAYISI,
        onay_penceresi_sn: float = ONAY_PENCERESI_SN,
        min_guven: float = MIN_OKUMA_GUVENI,
    ):
        self.alan = alan
        self.klasor = klasor
        self.onay_sayisi = onay_sayisi
        self.onay_penceresi_sn = onay_penceresi_sn
        self.min_guven = min_guven
        self._gorulme = defaultdict(deque)  # plaka -> alanda okundugu zamanlar

    def uygun_mu(self, o: Okuma, genislik: int, yukseklik: int) -> tuple[bool, str]:
        if not gecerli_tr_plaka(o.plaka):
            return False, "gecersiz format"
        if o.guven < self.min_guven:
            return False, f"dusuk okuma guveni {o.guven:.2f}"
        if not self.alan.kutu_tamamen_icinde(o.kutu, genislik, yukseklik):
            return False, "alan disinda"
        return True, ""

    def isle(self, okumalar: list[Okuma], kare, zaman: datetime) -> list[Path]:
        yukseklik, genislik = kare.shape[:2]
        simdi = zaman.timestamp()
        kaydedilenler = []

        for o in okumalar:
            uygun, neden = self.uygun_mu(o, genislik, yukseklik)
            if not uygun:
                log.debug("Atlandi %s: %s", o.plaka or "?", neden)
                continue

            yol = ceza_yolu(self.klasor, o.plaka, zaman)
            if yol.exists():
                continue  # bugun zaten kaydedildi

            zamanlar = self._gorulme[o.plaka]
            zamanlar.append(simdi)
            while zamanlar and simdi - zamanlar[0] > self.onay_penceresi_sn:
                zamanlar.popleft()
            if len(zamanlar) < self.onay_sayisi:
                continue

            jpg_kaydet(tarih_saat_yaz(kare, zaman), yol)
            del self._gorulme[o.plaka]
            kaydedilenler.append(yol)
            log.info("KAYIT %s (okuma guveni %.2f) -> %s", o.plaka, o.guven, yol)

        # uzun suredir gorulmeyen adaylari unut
        for plaka in [p for p, z in self._gorulme.items() if not z or simdi - z[-1] > self.onay_penceresi_sn]:
            del self._gorulme[plaka]
        return kaydedilenler


def izleme_karesi(kare, alan: Alan, okumalar, kaydedici: CezaKaydedici):
    """Sadece --goster penceresi icin cizim; kaydedilen fotograflara islenmez."""
    kucuk, olcek = ekrana_sigdir(kare)
    yukseklik, genislik = kare.shape[:2]
    pts = (alan.olcekli_noktalar(genislik, yukseklik) * olcek).astype(np.int32)
    cv2.polylines(kucuk, [pts], True, (0, 200, 255), 2, cv2.LINE_AA)
    for o in okumalar:
        uygun, _ = kaydedici.uygun_mu(o, genislik, yukseklik)
        renk = (0, 255, 0) if uygun else (0, 0, 255)
        x1, y1, x2, y2 = (round(v * olcek) for v in o.kutu)
        cv2.rectangle(kucuk, (x1, y1), (x2, y2), renk, 2)
        cv2.putText(kucuk, o.plaka or "?", (x1, y1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, renk, 2, cv2.LINE_AA)
    return kucuk


def log_ayarla(ayrinti: bool):
    LOG_KLASORU.mkdir(exist_ok=True)
    bicim = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    dosya = logging.FileHandler(LOG_KLASORU / f"ceza_{datetime.now():%Y-%m-%d}.log", encoding="utf-8")
    ekran = logging.StreamHandler()
    for h in (dosya, ekran):
        h.setFormatter(bicim)
    kok = logging.getLogger()
    kok.setLevel(logging.DEBUG if ayrinti else logging.INFO)
    kok.addHandler(dosya)
    kok.addHandler(ekran)
    for gurultulu in ("zeep", "urllib3", "open_image_models", "fast_plate_ocr", "fast_alpr"):
        logging.getLogger(gurultulu).setLevel(logging.WARNING)


def main() -> int:
    arg = argparse.ArgumentParser(description="Alandaki plakalari kaydet.")
    arg.add_argument("--goster", action="store_true", help="Canli izleme penceresi ac")
    arg.add_argument("--alan", type=Path, default=ALAN_DOSYASI, help="Alan dosyasi (varsayilan alan.json)")
    arg.add_argument("--cikis", type=Path, default=CEZA_KLASORU, help="Kayit klasoru (varsayilan cezalar)")
    arg.add_argument("--ayrinti", action="store_true", help="Atlanan plakalari da logla")
    arg.add_argument("--kontrolsuz", action="store_true", help="Acilistaki kamera acisi kontrolunu atla")
    secenek = arg.parse_args()

    log_ayarla(secenek.ayrinti)

    if not secenek.alan.exists():
        log.error("Alan dosyasi yok: %s. Once alan_ciz.py ile alani cizin.", secenek.alan)
        return 1
    alan = Alan.yukle(secenek.alan)

    okuyucu = PlakaOkuyucu()
    log.info("Plaka okuyucu hazir (%s). Alan: %d nokta. Kayit: %s",
             okuyucu.saglayicilar[0], len(alan.noktalar), secenek.cikis)

    kamera = CanliKamera(kayitci=log).baslat()
    cizilen_alan, takip = alan, None
    if not secenek.kontrolsuz:
        try:
            fark = hizala(kamera, alan.referans) if alan.referans else None
            if not alan.referans:
                log.error("Alan dosyasinda kamera acisi kayitli degil; alan_ciz.py ile alani yeniden kaydedin.")
        except KeyboardInterrupt:
            fark = None
        except Exception as e:  # ONVIF cok cesitli hata firlatabiliyor
            log.error("Kamera acisi kontrol edilemedi: %s", e)
            fark = None
        if fark is None:
            log.error("Yanlis ceza yazmamak icin program baslatilmadi. Kamerayi kontrol edin "
                      "(kontrolu atlamak icin: --kontrolsuz).")
            kamera.durdur()
            return 1
        takip = SapmaTakibi(alan.referans, fark)
        alan = alan.kaydirilmis(*fark)
    kaydedici = CezaKaydedici(alan, secenek.cikis)

    sira, islenen, toplam_kayit = 0, 0, 0
    son_durum = time.monotonic()
    try:
        while True:
            kare, zaman, sira = kamera.son_kare(sira)
            if kare is None:
                time.sleep(0.01)
                continue

            if takip and takip.isle(kare):
                kaydedici.alan = cizilen_alan.kaydirilmis(*takip.fark)

            okumalar = okuyucu.oku(kare)
            if takip is None or takip.guvenli:
                toplam_kayit += len(kaydedici.isle(okumalar, kare, zaman))
            islenen += 1

            if time.monotonic() - son_durum >= 60:
                gecen = time.monotonic() - son_durum
                log.info("Durum: %.1f kare/sn isleniyor, bu oturumda %d kayit.", islenen / gecen, toplam_kayit)
                son_durum, islenen = time.monotonic(), 0

            if secenek.goster:
                cv2.imshow("Kamera_Ceza (Q: cikis)", izleme_karesi(kare, kaydedici.alan, okumalar, kaydedici))
                if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        log.info("Durduruluyor... Bu oturumda %d kayit.", toplam_kayit)
        kamera.durdur()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
