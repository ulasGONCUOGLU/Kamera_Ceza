"""Kameralarin tanimi: alan cizme, aci/zoom ve duba referansi, acma/kapatma.

Kamera adresi ve sifresi .env'de (KAMERA1_ISIM, KAMERA1_IP, KAMERA1_SIFRE ...).
Tanimlar ayarlar.db'ye yazilir. Sonrasinda yalnizca ceza.py calistirilir.

Kullanim:
    venv\\Scripts\\python.exe kurulum.py                # kameralar ve durumlari
    venv\\Scripts\\python.exe kurulum.py tanimla Kam1   # alani ciz, aci ve dubayi kaydet
    venv\\Scripts\\python.exe kurulum.py kapat Kam1     # ceza.py bu kamerayi kullanmasin
    venv\\Scripts\\python.exe kurulum.py ac Kam1        # tekrar kullansin

Tanimlamada once kamerayi elle istediginiz aci ve zoom'a getirin.
"""

import argparse
import sys

import kamera  # noqa: F401  -- cv2'den once yuklenmeli (RTSP/FFmpeg ayarlari)
import cv2
import numpy as np

from alan import Alan
from ayarlar import Ayarlar
from kamera import PROJE_KLASORU, KameraHatasi, ekrana_sigdir, jpg_kaydet, kameralari_oku, kamera_ayari, kare_al, rtsp_adresi
from konum import ESIK, SABLON_PAYI, IsaretBulucu, Ptz, olcek_bul, sapma

PENCERE = "Kurulum"
YARDIM = "Sol tik: nokta | Sag tik/Z: geri al | C: temizle | Enter: devam | Esc: iptal"
OZEL_SABLONLAR = PROJE_KLASORU / "referans" / "kameralar"


def ciz(kare, noktalar, olcek=1.0, yardim=YARDIM):
    """Cokgeni kare uzerine cizer (kopya uzerinde). noktalar orijinal cozunurlukte."""
    tuval = kare.copy()
    pts = np.array([(round(x * olcek), round(y * olcek)) for x, y in noktalar], np.int32)
    if len(pts) >= 3:
        dolgu = tuval.copy()
        cv2.fillPoly(dolgu, [pts], (0, 200, 255))
        cv2.addWeighted(dolgu, 0.25, tuval, 0.75, 0, tuval)
    if len(pts) >= 2:
        cv2.polylines(tuval, [pts], len(pts) >= 3, (0, 200, 255), 2, cv2.LINE_AA)
    for i, (x, y) in enumerate(pts):
        cv2.circle(tuval, (int(x), int(y)), 5, (0, 0, 255) if i == 0 else (0, 255, 0), -1, cv2.LINE_AA)
    if yardim:
        cv2.rectangle(tuval, (0, 0), (tuval.shape[1], 28), (0, 0, 0), -1)
        cv2.putText(tuval, yardim, (8, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return tuval


def pencere_acik() -> bool:
    try:
        return cv2.getWindowProperty(PENCERE, cv2.WND_PROP_VISIBLE) >= 1
    except cv2.error:
        return False


def alan_ciz(kare, noktalar):
    """Fareyle cokgen cizdirir; iptal edilirse None."""
    yukseklik, genislik = kare.shape[:2]
    kucuk, olcek = ekrana_sigdir(kare)

    def fare(olay, x, y, _bayrak, _param):
        if olay == cv2.EVENT_LBUTTONDOWN:
            noktalar.append((min(genislik - 1, max(0, round(x / olcek))), min(yukseklik - 1, max(0, round(y / olcek)))))
        elif olay == cv2.EVENT_RBUTTONDOWN and noktalar:
            noktalar.pop()

    cv2.namedWindow(PENCERE, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(PENCERE, fare)
    print("1/2 Alani cizin.", YARDIM)
    while True:
        cv2.imshow(PENCERE, ciz(kucuk, noktalar, olcek, f"{YARDIM}  [{len(noktalar)} nokta]"))
        tus = cv2.waitKey(30) & 0xFF
        if not pencere_acik() or tus in (27, ord("q"), ord("Q")):
            return None
        if tus in (ord("z"), ord("Z"), 8) and noktalar:
            noktalar.pop()
        elif tus in (ord("c"), ord("C")):
            noktalar.clear()
        elif tus in (13, 10, 32):
            if len(noktalar) >= 3:
                cv2.setMouseCallback(PENCERE, lambda *a: None)
                return noktalar
            print("En az 3 nokta gerekli.")


def isaret_goster(kare, isaretler, mesaj):
    """Bulunan isaretleri gosterir; basilan tus (kucuk harf) ya da Enter/Esc."""
    kucuk, olcek = ekrana_sigdir(kare)
    for ad, (x, y) in isaretler.items():
        p = (round(x * olcek), round(y * olcek))
        cv2.circle(kucuk, p, 14, (0, 255, 0), 3, cv2.LINE_AA)
        cv2.putText(kucuk, ad, (p[0] + 18, p[1] + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA)
    kucuk = ciz(kucuk, [], 1.0, mesaj)
    while True:
        cv2.imshow(PENCERE, kucuk)
        tus = cv2.waitKey(30) & 0xFF
        if not pencere_acik():
            return 27
        if tus in (13, 10, 32, 27):
            return tus
        if tus != 255:
            return chr(tus).lower()


def ozel_sablon(kare, isim):
    """Kullanici dubanin etrafina kutu cizer; sablon kaydedilir. (referans parcasi) ya da None."""
    kucuk, olcek = ekrana_sigdir(kare)
    print("Dubanin (sabit isaretin) etrafina fareyle kutu cizin, Enter ile onaylayin. Vazgecmek icin C.")
    x, y, w, h = cv2.selectROI(PENCERE, kucuk, showCrosshair=False)
    if w < 10 or h < 10:
        return None
    x1, y1 = round(x / olcek), round(y / olcek)
    x2, y2 = round((x + w) / olcek), round((y + h) / olcek)
    p = SABLON_PAYI
    genis = cv2.copyMakeBorder(kare, p, p, p, p, cv2.BORDER_REPLICATE)
    parca = genis[y1:y2 + 2 * p, x1:x2 + 2 * p]
    yol = OZEL_SABLONLAR / isim / "duba.png"
    yol.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".png", parca)[1].tofile(str(yol))
    nokta = [(x2 - x1) // 2 + p, (y2 - y1) // 2 + p]
    bulucu = IsaretBulucu(1.0, (yol, nokta))
    bx, by, puan = bulucu.ara(bulucu.hazirla(kare), "duba")
    if puan < ESIK["duba"] or abs(bx - (x1 + x2) / 2) > 10 or abs(by - (y1 + y2) / 2) > 10:
        print("UYARI: Kutudaki bolge yeterince belirgin degil; daha belirgin bir isaret secin.")
        return None
    return {"olcek": 1.0, "sablon": yol.relative_to(PROJE_KLASORU).as_posix(), "sablon_nokta": nokta,
            "duba": [round(bx), round(by)]}


def referans_al(kare, isim):
    """Duba/levhanin karedeki yeri. Kullanici isaretsiz secerse {}; iptal ederse None."""
    olcek = olcek_bul(kare)
    if olcek is not None:
        isaretler = IsaretBulucu(olcek).bul(kare)
        if "duba" in isaretler:
            tus = isaret_goster(kare, isaretler, "2/2 Duba dogru bulundu mu?  Enter: evet | K: kendim kutu cizeyim "
                                                 "| S: isaretsiz kaydet | Esc: iptal")
            if tus in (13, 10, 32):
                return {"olcek": olcek, **{ad: [round(v) for v in n] for ad, n in isaretler.items()}}
            if tus == 27:
                return None
            if tus == "s":
                return {}
    while True:
        tus = isaret_goster(kare, {}, "2/2 Duba bulunamadi.  K: etrafina kutu cizeyim | S: isaretsiz kaydet | Esc: iptal")
        if tus == 27:
            return None
        if tus == "s":
            return {}
        if tus == "k":
            parca = ozel_sablon(kare, isim)
            if parca:
                return parca


def tanimla(ayar, db: Ayarlar) -> int:
    isim = ayar["isim"]
    try:
        try:
            ptz = Ptz(ayar).konum()
        except Exception as e:  # PTZ'siz kamera ya da ONVIF hatasi
            print(f"UYARI: Kameranin acisi okunamadi ({e}); acilista kamera dondurulmeyecek.")
            ptz = None
        kare = kare_al(rtsp_adresi(ayar))
    except KameraHatasi as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1

    yukseklik, genislik = kare.shape[:2]
    noktalar = []
    eski = db.alan(isim)
    eski_ref = (eski.referans or {}) if eski else {}
    if eski:
        simdi = IsaretBulucu(eski_ref.get("olcek", 1.0)).bul(kare) if eski_ref.get("duba") and not eski_ref.get("sablon") else {}
        eski = eski.kaydirilmis(*(sapma(simdi, eski_ref) or (0, 0)))  # kamera kaydiysa alani da kaydir
        noktalar = [tuple(map(int, p)) for p in eski.olcekli_noktalar(genislik, yukseklik)]
        print(f"Mevcut alan yuklendi ({len(noktalar)} nokta). C ile temizleyip bastan cizebilirsiniz.")

    try:
        if alan_ciz(kare, noktalar) is None:
            print("Iptal edildi; tanim degismedi.")
            return 1
        referans = referans_al(kare, isim)
    finally:
        cv2.destroyAllWindows()
    if referans is None:
        print("Iptal edildi; tanim degismedi.")
        return 1
    referans["ptz"] = list(ptz) if ptz else None
    if ptz and eski_ref.get("px_adim") and eski_ref.get("ptz") and eski_ref["ptz"][2] == ptz[2]:
        referans["px_adim"] = eski_ref["px_adim"]  # ceza.py'nin ogrendigi motor yonu; zoom ayni oldukca gecerli

    db.alan_kaydet(isim, Alan(noktalar, (genislik, yukseklik), referans))
    onizleme = jpg_kaydet(ciz(kare, noktalar, 1.0, None), PROJE_KLASORU / "snapshots" / f"alan_{isim}.jpg")
    print(f"{isim} kaydedildi: {len(noktalar)} noktali alan, aci/zoom {referans['ptz']}, "
          + ("duba ile aci kontrolu." if referans.get("duba") or referans.get("levha")
             else "ISARETSIZ (aci goruntuden dogrulanamaz)."))
    print(f"Onizleme -> {onizleme}")
    return 0


def listele(db: Ayarlar) -> int:
    kameralar = kameralari_oku()
    g = max([len("Kamera")] + [len(k["isim"]) for k in kameralar]) + 2
    print(f"{'Kamera':<{g}}{'IP':<18}{'Durum':<10}Tanim")
    for k in kameralar:
        alan = db.alan(k["isim"])
        tanim = "YOK - kurulum.py tanimla " + k["isim"]
        if alan:
            ref = alan.referans or {}
            tanim = f"{db.guncelleme(k['isim'])}, {'duba' if ref.get('duba') else 'isaretsiz'}"
        print(f"{k['isim']:<{g}}{k['ip'] or k['rtsp_url']:<18}{'acik' if db.aktif_mi(k['isim']) else 'KAPALI':<10}{tanim}")
    return 0


def main() -> int:
    arg = argparse.ArgumentParser(description="Kamera tanimlari.")
    arg.add_argument("islem", nargs="?", choices=["tanimla", "kapat", "ac"], help="Bos birakilirsa kameralari listeler")
    arg.add_argument("kamera", nargs="?", help=".env'deki kamera ismi (orn. Kam1)")
    secenek = arg.parse_args()

    db = Ayarlar()
    try:
        if secenek.islem is None:
            return listele(db)
        if not secenek.kamera:
            print("Kamera ismini yazin, orn: kurulum.py tanimla Kam1", file=sys.stderr)
            return 1
        ayar = kamera_ayari(secenek.kamera)
        if secenek.islem == "tanimla":
            return tanimla(ayar, db)
        db.aktif_yap(ayar["isim"], secenek.islem == "ac")
        print(f"{ayar['isim']} {'acildi' if secenek.islem == 'ac' else 'kapatildi'}. ceza.py bir sonraki acilista buna gore calisir.")
        return 0
    except KameraHatasi as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1
    finally:
        db.kapat()


if __name__ == "__main__":
    sys.exit(main())
