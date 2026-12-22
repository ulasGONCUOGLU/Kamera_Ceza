"""Ana program: tanimli kameralardan surekli okur, alanin icinde plaka gorurse fotograf kaydeder.

Kayit kurallari:
  - Plakanin TAMAMI o kameranin cokgeninin icinde olmali (kurulum.py ile cizilir).
  - Okunan metin gecerli bir Turk plakasi olmali ve okuma guveni yeterli olmali.
  - Ayni plaka art arda birkac karede ayni okunmali (yanlis okumayi onler).
  - Ayni plaka o gun o kamerada zaten kaydedildiyse tekrar kaydedilmez.
  - Kayit: cezalar/GG.AA.YYYY/KAMERA/PLAKA.jpg; kamera goruntusu oldugu gibi,
    sadece sag altta tarih-saat yazar (bilgisayar saati).

Acilista her kamera kayitli aci ve zoom'a getirilir, kalan sapma duzeltilir (bkz. konum.py).
Acisi dogrulanamayan kamera calistirilmaz, digerleri devam eder. Calisirken aci
kontrol edilmez (kamera ve bilgisayar yorulmasin); kayma gerekirse yeniden baslatilir.

Kullanim:
    venv\\Scripts\\python.exe ceza.py              # calistir (durdurmak icin Ctrl+C)
    venv\\Scripts\\python.exe ceza.py --goster     # canli izleme pencereleriyle (Q ile cikis)
    venv\\Scripts\\python.exe ceza.py --atla Ucgen # bu calistirmada Ucgen'i kullanma
    venv\\Scripts\\python.exe ceza.py --kontrolsuz # aci kontrolu yapmadan baslat
"""

import argparse
import logging
import re
import sys
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import kamera  # noqa: F401  -- cv2'den once yuklenmeli (RTSP/FFmpeg ayarlari)
import cv2
import numpy as np

from alan import Alan
from ayarlar import Ayarlar
from kamera import PROJE_KLASORU, CanliKamera, KameraHatasi, ekrana_sigdir, jpg_kaydet, kameralari_oku, rtsp_adresi
from konum import Ptz, hizala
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


def klasor_adi(isim: str) -> str:
    """Windows'ta klasor adinda olamayan karakterleri degistirir."""
    return re.sub(r'[<>:"/\\|?*]', "_", isim).strip(" .") or "kamera"


def ceza_yolu(klasor: Path, plaka: str, zaman: datetime, kamera: str = "") -> Path:
    gun = klasor / zaman.strftime("%d.%m.%Y")
    return (gun / klasor_adi(kamera) if kamera else gun) / f"{plaka}.jpg"


class CezaKaydedici:
    def __init__(
        self,
        alan: Alan,
        klasor: Path = CEZA_KLASORU,
        onay_sayisi: int = ONAY_SAYISI,
        onay_penceresi_sn: float = ONAY_PENCERESI_SN,
        min_guven: float = MIN_OKUMA_GUVENI,
        kamera: str = "",
        kayitci=None,
    ):
        self.alan = alan
        self.kamera = kamera
        self._log = kayitci or log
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
                self._log.debug("Atlandi %s: %s", o.plaka or "?", neden)
                continue

            yol = ceza_yolu(self.klasor, o.plaka, zaman, self.kamera)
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
            self._log.info("KAYIT %s (okuma guveni %.2f) -> %s", o.plaka, o.guven, yol)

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


class KameraAdi(logging.LoggerAdapter):
    """Log satirlarinin basina kamera ismini ekler."""

    def process(self, msg, kwargs):
        return f"[{self.extra['isim']}] {msg}", kwargs


class Kanal:
    """Bir kameranin calisma durumu: akis, alan ve kayit."""

    def __init__(self, ayar: dict, alan: Alan, cikis: Path):
        self.isim = ayar["isim"]
        self.ayar = ayar
        self.log = KameraAdi(log, {"isim": self.isim})
        self.cizilen_alan = alan
        self.kamera = CanliKamera(lambda: rtsp_adresi(ayar), kayitci=self.log)
        self.kaydedici = CezaKaydedici(alan, cikis, kamera=self.isim, kayitci=self.log)
        self.sira = 0
        self.islenen = 0
        self.kayit = 0

    def hizala(self, kontrolsuz: bool) -> bool:
        """Acilis kontrolu; kamera kullanilamazsa False."""
        if kontrolsuz:
            return True
        referans = self.cizilen_alan.referans
        if not referans:
            self.log.error("Tanimda kamera acisi yok; kurulum.py tanimla %s ile yeniden tanimlayin.", self.isim)
            return False
        onceki_px = referans.get("px_adim")
        try:
            ptz = Ptz(self.ayar) if referans.get("ptz") else None
            fark = hizala(self.kamera, referans, ptz, isim=self.isim, log=self.log)
        except KeyboardInterrupt:
            raise
        except Exception as e:  # ONVIF cok cesitli hata firlatabiliyor
            self.log.error("Kamera acisi kontrol edilemedi: %s", e)
            fark = None
        if fark is None:
            self.log.error("Yanlis ceza yazmamak icin bu kamera calistirilmiyor (kontrolu atlamak icin: --kontrolsuz).")
            return False
        if referans.get("px_adim") != onceki_px:
            db = Ayarlar()
            try:
                db.referans_guncelle(self.isim, self.cizilen_alan)
            finally:
                db.kapat()
        self.kaydedici.alan = self.cizilen_alan.kaydirilmis(*fark)
        return True

    def isle(self, okuyucu, goster: bool) -> bool:
        """Yeni kare varsa isler; islediyse True."""
        kare, zaman, self.sira = self.kamera.son_kare(self.sira)
        if kare is None:
            return False
        okumalar = okuyucu.oku(kare)
        self.kayit += len(self.kaydedici.isle(okumalar, kare, zaman))
        self.islenen += 1
        if goster:
            cv2.imshow(f"{self.isim} (Q: cikis)", izleme_karesi(kare, self.kaydedici.alan, okumalar, self.kaydedici))
        return True


def kanallari_hazirla(secenek, db: Ayarlar) -> list[Kanal]:
    atla = {a.strip().lower() for a in ",".join(secenek.atla).split(",") if a.strip()}
    kanallar, adresler, bilinen = [], {}, set()
    for ayar in kameralari_oku():
        isim = ayar["isim"]
        bilinen.add(isim.lower())
        if isim.lower() in atla:
            log.info("[%s] Bu calistirmada atlandi (--atla).", isim)
            continue
        if not db.aktif_mi(isim):
            log.info("[%s] Kapali (acmak icin: kurulum.py ac %s).", isim, isim)
            continue
        alan = db.alan(isim)
        if alan is None:
            log.warning("[%s] Tanimli degil; once kurulum.py tanimla %s calistirin.", isim, isim)
            continue
        adres = (ayar["ip"], ayar["port"]) if ayar["ip"] else ayar["rtsp_url"]
        if adres in adresler:
            log.error("[%s] %s ile ayni kamera; ikisi birden acik olamaz. %s kullanilmiyor "
                      "(birini kapatin: kurulum.py kapat %s).", isim, adresler[adres], isim, isim)
            continue
        adresler[adres] = isim
        kanallar.append(Kanal(ayar, alan, secenek.cikis))
    for a in atla - bilinen:
        log.warning("--atla %s: bu isimde kamera yok.", a)
    return kanallar


def main() -> int:
    arg = argparse.ArgumentParser(description="Alandaki plakalari kaydet.")
    arg.add_argument("--goster", action="store_true", help="Canli izleme pencereleri ac")
    arg.add_argument("--atla", action="append", default=[], metavar="KAMERA",
                     help="Bu calistirmada kullanilmayacak kamera (virgulle birden fazla: Kam1,Kam2)")
    arg.add_argument("--cikis", type=Path, default=CEZA_KLASORU, help="Kayit klasoru (varsayilan cezalar)")
    arg.add_argument("--ayrinti", action="store_true", help="Atlanan plakalari da logla")
    arg.add_argument("--kontrolsuz", action="store_true", help="Acilistaki kamera acisi kontrolunu atla")
    secenek = arg.parse_args()

    log_ayarla(secenek.ayrinti)
    db = Ayarlar()
    try:
        kanallar = kanallari_hazirla(secenek, db)
    except KameraHatasi as e:
        log.error("%s", e)
        return 1
    finally:
        db.kapat()
    if not kanallar:
        log.error("Calisacak kamera yok. Durum icin: kurulum.py")
        return 1

    okuyucu = PlakaOkuyucu()
    log.info("Plaka okuyucu hazir (%s). Kameralar: %s. Kayit: %s", okuyucu.saglayicilar[0],
             ", ".join(k.isim for k in kanallar), secenek.cikis)

    for k in kanallar:
        k.kamera.baslat()
    try:
        hazir = []
        for k in kanallar:
            if k.hizala(secenek.kontrolsuz):
                hazir.append(k)
            else:
                k.kamera.durdur()
        kanallar = hazir
    except KeyboardInterrupt:
        for k in kanallar:
            k.kamera.durdur()
        return 1
    if not kanallar:
        log.error("Hicbir kameranin acisi dogrulanamadi; program durduruluyor.")
        return 1

    son_durum = time.monotonic()
    try:
        while True:
            yeni = False
            for k in kanallar:
                yeni |= k.isle(okuyucu, secenek.goster)
            if not yeni:
                time.sleep(0.005)

            if time.monotonic() - son_durum >= 60:
                gecen = time.monotonic() - son_durum
                log.info("Durum: %s", " | ".join(f"{k.isim} {k.islenen / gecen:.1f} kare/sn, {k.kayit} kayit"
                                                 for k in kanallar))
                son_durum = time.monotonic()
                for k in kanallar:
                    k.islenen = 0

            if secenek.goster and cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                break
    except KeyboardInterrupt:
        pass
    finally:
        log.info("Durduruluyor... Bu oturumda %s.", ", ".join(f"{k.isim}: {k.kayit} kayit" for k in kanallar))
        for k in kanallar:
            k.kamera.durdur()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
