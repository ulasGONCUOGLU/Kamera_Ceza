"""Kamerayi kayitli aci ve zoom'a getirir, kalan sapmayi goruntuden olcup duzeltir.

Kameranin bildirdigi PTZ degeri motorun yerini gosterir; direk/montaj kayarsa (orn. gun
icinde isinarak) degismez. Bu yuzden son olcum goruntuden yapilir:
  - duba : refujdeki plastik duba ve ustundeki baklava isaret (asil olcu)
  - levha: goruntunun altindaki oklu yon levhasi (duba gorunmezse yedek, ikisi de
           gorunuyorsa zoom saglamasi)
Alan cizilirkenki yerleri, aci ve zoom ayarlar.db'de kameranin tanimi icinde saklanir
(alan.referans). Ortak sablonlar bulamazsa kurulumda dubanin etrafina kutu cizilir; o
kameraya ozel sablon referans/kameralar/<isim>/ altina kaydedilir.
"""

import logging
import time
from datetime import datetime

import cv2
import numpy as np

from kamera import PROJE_KLASORU, jpg_kaydet, jpg_oku, onvif_baglan

REFERANS = PROJE_KLASORU / "referans"
# dosya, isaret noktasinin sablon icindeki yeri (duba: baklavanin tepesi, levha: sag ust kose)
SABLONLAR = {
    "duba": [("duba_gunes.png", (94, 16)), ("duba_los.png", (90, 14)), ("duba_gece.png", (82, 13)),
             ("duba_kontra.png", (94, 16))],  # son: gunes tam arkadayken siyah siluet
    "levha": [("levha_gunes.png", (283, 25)), ("levha_los.png", (320, 45))],
    "levha_gece": [("levha_gece.png", (265, 36))],  # gunduz yanlis eslesir, yalnizca gece kullanilir
}
SABLON_PAYI = 8            # sablon dosyalarinin kenarindaki fazlalik (kenar hesabi icin)
# 15-17.12 kayitlarinda olculdu: dogru duba cogunlukla 0.53-0.82, yanlis yer en cok 0.36.
ESIK = {"duba": 0.45, "levha": 0.62, "levha_gece": 0.80}
KAMERA_YAZILARI = [(1440, 40, 1855, 90), (40, 995, 360, 1042)]  # goruntuye basili saat ve ad
COZUNURLUK = (1920, 1080)  # sablonlarin alindigi cozunurluk
KUCULTME = 0.5             # arama yari cozunurlukte yapilir (hiz)
TASMA = 160                # isaretin goruntuden tasan kismi icin pay (piksel)
ZOOM_FARK_PX = 40          # duba-levha arasi bundan fazla degistiyse zoom kaymistir

OLCUM_SURESI_SN = 10       # anlik sallanti ortancayla elensin diye
OLCUM_ARALIGI_SN = 0.4
EN_AZ_OLCUM = 5

# Bu kameranin motoru en ince 0.1 derece adim atiyor; bu zoom'da ~75 piksel.
# Motor en yakin adima getirir, kalan fark alan kaydirilarak kapatilir.
PAN_ADIM = 0.1 / 180       # ONVIF pan -1..1 = -180..180 derece
TILT_ADIM = 1 / 550        # ONVIF tilt'in 0.1 derecelik adimi
ZOOM_ADIM = 1 / 128
PX_PAN_ADIM = -75          # bir pan adiminda goruntunun kaymasi (piksel, olcek 1 iken; Ucgen'de olculdu,
                           # baska kameralar icin hizala() kendisi ogrenir: referans px_adim)
PX_TILT_ADIM = 72
YAKIN_ADIM = 5             # kayitli aciya bu kadar yakinsa once oraya donmeye gerek yok
EN_COK_DENEME = 6
DENEME_ADIMI = 2           # yon ogrenilmemisse bir seferde en cok bu kadar adim
OGRENME_EN_AZ_PX = 20      # yon ogrenmek icin gereken en kucuk kayma (olcum gurultusunden buyuk)
PX_ADIM_ARALIK = (15, 400) # makul bir adim/piksel orani; disindakiler yok sayilir
EN_COK_KALAN_PX = 120      # motordan sonra alan en cok bu kadar kaydirilir
EN_COK_ADIM = 25           # kayitli acidan 2.5 derece; daha buyuk sapma elle cozulmeli

log = logging.getLogger("konum")


def gece_mi(kare) -> bool:
    """Kizilotesi gece goruntusu renksizdir."""
    return cv2.cvtColor(cv2.resize(kare, (320, 180)), cv2.COLOR_BGR2HSV)[:, :, 1].mean() < 8


def kenar_yonleri(kare):
    """Her pikselde kenarin yonu. Aydinlik/karanlik yer degistirse de (ters isik) ayni kalir."""
    g = cv2.GaussianBlur(cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY), (0, 0), 1).astype(np.float32)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    guc = gx * gx + gy * gy
    b = 1 / (guc + np.sqrt(guc) * 12 + 1e-3)  # zayif kenarlar az, guclu kenarlar esit sayilir
    return cv2.merge([(gx * gx - gy * gy) * b, 2 * gx * gy * b])


class IsaretBulucu:
    """Dubayi ve oklu levhayi goruntude bulur. olcek: zoom'un sablonlarinkine orani."""

    def __init__(self, olcek: float = 1.0, ozel=None):
        """ozel: (dosya, (x, y)) kameraya ozel duba sablonu; verilirse yalnizca o kullanilir."""
        self._sablon = {}
        o = olcek * KUCULTME
        sablonlar = SABLONLAR
        if ozel:
            sablonlar = {"duba": [(ozel[0], tuple(ozel[1]))], "levha": [], "levha_gece": []}
        for ad, liste in sablonlar.items():
            self._sablon[ad] = []
            for dosya, (tx, ty) in liste:
                s = cv2.resize(jpg_oku(REFERANS / dosya), None, fx=o, fy=o, interpolation=cv2.INTER_AREA)
                p = round(SABLON_PAYI * o)
                f = kenar_yonleri(s)[p:-p, p:-p]
                self._sablon[ad].append((f, float((f * f).sum()), tx * o - p, ty * o - p))

    @staticmethod
    def hazirla(kare):
        """Karenin arama icin hazirlanmis hali; birden cok aramada bir kez hesaplanir."""
        f = kenar_yonleri(cv2.resize(kare, None, fx=KUCULTME, fy=KUCULTME, interpolation=cv2.INTER_AREA))
        for kutu in KAMERA_YAZILARI:
            x1, y1, x2, y2 = (round(v * KUCULTME) for v in kutu)
            f[y1:y2, x1:x2] = 0
        t = round(TASMA * KUCULTME)
        return cv2.copyMakeBorder(f, t, t, t, t, cv2.BORDER_CONSTANT, value=(0, 0))

    def ara(self, hazir, ad):
        """(x, y, puan): isaretin en benzer oldugu yer."""
        en = (0.0, 0.0, 0.0)
        kare_enerji = (hazir * hazir).sum(axis=2)
        for s, enerji, tx, ty in self._sablon[ad]:
            puanlar = cv2.matchTemplate(hazir, s, cv2.TM_CCORR)
            yerel = cv2.boxFilter(kare_enerji, -1, (s.shape[1], s.shape[0]), normalize=False,
                                  anchor=(0, 0))[:puanlar.shape[0], :puanlar.shape[1]]
            # bos bolgeler (duz asfalt) kucuk payda yuzunden yuksek puan almasin
            puanlar /= np.sqrt(enerji * np.maximum(yerel, 0.35 * enerji))
            _, puan, _, (x, y) = cv2.minMaxLoc(puanlar)
            if puan > en[2]:
                en = ((x + tx) / KUCULTME - TASMA, (y + ty) / KUCULTME - TASMA, puan)
        return en

    def bul(self, kare) -> dict:
        """Guvenle bulunan isaretler: {"duba": (x, y), "levha": (x, y)}; bulunmayan yer almaz."""
        if (kare.shape[1], kare.shape[0]) != COZUNURLUK:
            return {}
        hazir, sonuc = self.hazirla(kare), {}
        for ad in ("duba", "levha_gece" if gece_mi(kare) else "levha"):
            x, y, puan = self.ara(hazir, ad)
            if puan >= ESIK[ad]:
                sonuc[ad.split("_")[0]] = (x, y)
        return sonuc


def bulucu_olustur(referans: dict) -> "IsaretBulucu":
    ozel = None
    if referans.get("sablon"):
        ozel = (PROJE_KLASORU / referans["sablon"], referans["sablon_nokta"])
    return IsaretBulucu(referans.get("olcek", 1.0), ozel)


def isaretli_mi(referans: dict) -> bool:
    """Goruntuden aci kontrolu yapilabiliyor mu (duba ya da levha kayitli mi)."""
    return bool(referans and (referans.get("duba") or referans.get("levha")))


def olcek_bul(kare):
    """Zoom'un sablonlarinkine orani; duba hicbir olcekte bulunamazsa None."""
    hazir = IsaretBulucu.hazirla(kare)
    puan, olcek = max((IsaretBulucu(o).ara(hazir, "duba")[2], o) for o in np.arange(0.70, 1.41, 0.02).round(2))
    return float(olcek) if puan >= ESIK["duba"] else None


def sapma(isaretler: dict, referans: dict):
    """Goruntunun referansa gore kaymasi (dx, dy); isaret yoksa None. Once duba, yoksa levha."""
    for ad in ("duba", "levha"):
        if ad in isaretler and referans.get(ad):
            return isaretler[ad][0] - referans[ad][0], isaretler[ad][1] - referans[ad][1]
    return None


def ortanca_sapma(bulunanlar: list, referans: dict, log=log):
    """Birkac karenin ortanca sapmasi; yeterli olcum yoksa None. Zoom kaymissa uyarir."""
    sapmalar = [s for s in (sapma(b, referans) for b in bulunanlar) if s is not None]
    if len(sapmalar) < EN_AZ_OLCUM:
        return None
    ikisi = [b["levha"][1] - b["duba"][1] for b in bulunanlar if len(b) == 2]
    if len(ikisi) >= EN_AZ_OLCUM and referans.get("duba") and referans.get("levha"):
        fark = float(np.median(ikisi)) - (referans["levha"][1] - referans["duba"][1])
        if abs(fark) > ZOOM_FARK_PX:
            log.warning("Duba ile levha arasi %+.0f piksel degismis; zoom kaymis olabilir.", fark)
    dx, dy = np.median(np.array(sapmalar, float), axis=0)
    return float(dx), float(dy)


def sapma_olc(kamera, bulucu: IsaretBulucu, referans: dict, log=log):
    """Birkac saniyelik karelerden (dx, dy); olculemezse None."""
    baslangic = datetime.now()
    bitis = time.monotonic() + 30  # kamera baglanana kadar bekle
    bulunanlar, sira, basladi = [], 0, False
    while time.monotonic() < bitis:
        kare, zaman, sira = kamera.son_kare(sira)
        if kare is None or zaman < baslangic:
            time.sleep(0.02)
            continue
        if not basladi:
            basladi, bitis = True, time.monotonic() + OLCUM_SURESI_SN
        bulunanlar.append(bulucu.bul(kare))
        time.sleep(OLCUM_ARALIGI_SN)
    return ortanca_sapma(bulunanlar, referans, log)


class Ptz:
    """Kameranin acisi ve zoom'u, motor adimi cinsinden: (pan, tilt, zoom)."""

    def __init__(self, ayar: dict):
        kamera = onvif_baglan(ayar)
        self._token = kamera.create_media_service().GetProfiles()[0].token
        self._ptz = kamera.create_ptz_service()

    def konum(self) -> tuple[int, int, int]:
        p = self._ptz.GetStatus({"ProfileToken": self._token}).Position
        return round(p.PanTilt.x / PAN_ADIM), round(p.PanTilt.y / TILT_ADIM), round(p.Zoom.x / ZOOM_ADIM)

    def git(self, pan: int, tilt: int, zoom: int):
        """Verilen konuma doner, durmasini ve goruntunun oturmasini bekler."""
        # Kamera pan'i sifira dogru, tilt'i yukari yuvarliyor; yarim adim pay
        # birakinca istenen adima oturuyor.
        x = (pan + (0.5 if pan >= 0 else -0.5)) * PAN_ADIM
        y = (tilt - 0.5) * TILT_ADIM
        self._ptz.AbsoluteMove({
            "ProfileToken": self._token,
            "Position": {"PanTilt": {"x": round(x, 6), "y": round(y, 6)}, "Zoom": {"x": zoom * ZOOM_ADIM}},
        })
        son = time.monotonic() + 20
        time.sleep(1)
        while time.monotonic() < son:
            durum = self._ptz.GetStatus({"ProfileToken": self._token}).MoveStatus
            if durum is None or (durum.PanTilt == "IDLE" and durum.Zoom in (None, "IDLE")):
                break
            time.sleep(0.3)
        time.sleep(3)  # netleme ve RTSP gecikmesi


def kare_sakla(kamera, isim="", log=log):
    """Olculemeyince nedenini sonradan inceleyebilmek icin son kareyi saklar."""
    kare, _, _ = kamera.son_kare()
    if kare is not None:
        ad = f"duba_yok_{isim + '_' if isim else ''}{datetime.now():%Y%m%d_%H%M%S}.jpg"
        yol = jpg_kaydet(kare, PROJE_KLASORU / "snapshots" / ad)
        log.error("Inceleme icin kare saklandi: %s", yol)


def hizala(kamera, referans, ptz, bulucu=None, isim="", log=log):
    """Kamerayi kayitli aci ve zoom'a, sonra dubayi referanstaki yerine getirir.

    Motorla kapatilamayan (dx, dy) piksel farkini dondurur; alan bu kadar
    kaydirilmalidir. Aci dogrulanamazsa None.
    """
    olcek = referans.get("olcek", 1.0)
    bulucu = bulucu or bulucu_olustur(referans)
    kayitli = tuple(referans["ptz"]) if referans.get("ptz") else None
    if kayitli and ptz:
        simdi = ptz.konum()
        log.info("Kamera acisi kontrol ediliyor... Kayitli (pan, tilt, zoom): %s, simdiki: %s", kayitli, simdi)
        if simdi[2] != kayitli[2] or max(abs(simdi[0] - kayitli[0]), abs(simdi[1] - kayitli[1])) > YAKIN_ADIM:
            log.info("Kamera kayitli aci ve zoom'a donduruluyor.")
            ptz.git(*kayitli)
            simdi = ptz.konum()
            if simdi[2] != kayitli[2]:
                log.error("Kamera kayitli zoom'a gelmedi (istenen %d, simdiki %d).", kayitli[2], simdi[2])
                return None
    if not isaretli_mi(referans):
        log.warning("Bu kamerada duba/levha tanimli degil; aci goruntuden dogrulanamiyor.")
        return 0.0, 0.0

    # Bir motor adiminda goruntunun kac piksel kaydigi kameradan kameraya degisir (montaj
    # yonu, zoom). Kayitli degilse varsayilanla kucuk bir deneme adimi atilir, sonucuna
    # bakilarak yon ve buyukluk ogrenilir ve tanima kaydedilir.
    kayitli_px = referans.get("px_adim") or [None, None]  # ogrenilmemis eksen None
    ogrenildi = [bool(kayitli_px[0]), bool(kayitli_px[1])]
    px = [kayitli_px[0] or PX_PAN_ADIM * olcek, kayitli_px[1] or PX_TILT_ADIM * olcek]
    onceki = None   # son hareketten onceki (dx, dy, pan, tilt)
    oynatildi = False
    for deneme in range(EN_COK_DENEME + 1):
        olcum = sapma_olc(kamera, bulucu, referans, log)
        if olcum is None:
            log.error("Ne duba ne de oklu levha goruntude bulunabildi; kamera acisi dogrulanamadi.")
            kare_sakla(kamera, isim, log)
            if oynatildi:
                log.info("Kamera kayitli aciya geri donduruluyor.")
                ptz.git(*kayitli)
            return None
        dx, dy = olcum
        if onceki:
            pan, tilt, _ = ptz.konum()
            for i, (d_px, d_adim) in enumerate(((dx - onceki[0], pan - onceki[2]), (dy - onceki[1], tilt - onceki[3]))):
                if d_adim and abs(d_px) >= OGRENME_EN_AZ_PX and PX_ADIM_ARALIK[0] <= abs(d_px / d_adim) <= PX_ADIM_ARALIK[1]:
                    if not ogrenildi[i] and d_px / d_adim * px[i] < 0:
                        log.info("Bu kamerada %s yonu ters; duzeltildi.", ("pan", "tilt")[i])
                    px[i] = d_px / d_adim
                    ogrenildi[i] = True
        adimlar = [round(-dx / px[0]), round(-dy / px[1])]
        for i in range(2):
            if not ogrenildi[i]:  # yon bilinmiyor: once kucuk deneme adimi
                adimlar[i] = max(-DENEME_ADIMI, min(DENEME_ADIMI, adimlar[i]))
        pan_adim, tilt_adim = adimlar
        if (pan_adim, tilt_adim) == (0, 0) or deneme == EN_COK_DENEME or not (kayitli and ptz):
            break

        pan, tilt, zoom = ptz.konum()
        yeni = pan + pan_adim, tilt + tilt_adim, zoom
        if max(abs(yeni[0] - kayitli[0]), abs(yeni[1] - kayitli[1])) > EN_COK_ADIM:
            log.error("Sapma cok buyuk; kamera otomatik duzeltilmedi.")
            if oynatildi:
                ptz.git(*kayitli)
            return None
        log.info("Sapma: yatay %+.0f, dikey %+.0f piksel. Kamera donduruluyor: pan %+.1f, tilt %+.1f derece.",
                 dx, dy, pan_adim / 10, tilt_adim / 10)
        onceki = dx, dy, pan, tilt
        ptz.git(*yeni)
        oynatildi = True

    if any(ogrenildi):
        eski = referans.get("px_adim")
        referans["px_adim"] = [round(px[i], 1) if ogrenildi[i] else None for i in range(2)]
        if referans["px_adim"] != eski:
            log.info("Bir motor adiminda kayma (pan, tilt): %s piksel; tanima kaydedildi.", referans["px_adim"])
    if max(abs(dx), abs(dy)) > EN_COK_KALAN_PX:
        log.error("Kamera acisi duzeltilemedi (kalan: yatay %+.0f, dikey %+.0f piksel).", dx, dy)
        return None
    log.info("Kamera acisi dogru. Kalan fark: yatay %+.0f, dikey %+.0f piksel (alan buna gore kaydirilir).", dx, dy)
    return dx, dy
