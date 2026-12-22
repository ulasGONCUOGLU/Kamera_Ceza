"""Kamera tanimlari: ayarlar.db (SQLite). Git'e gitmez.

Kamera adresi ve sifresi .env'de durur; burada isimle eslesen tanim tutulur:
cizilen alan, kayitli aci/zoom, duba/levhanin goruntudeki yeri ve acik/kapali durumu.
Tanimlar kurulum.py ile yapilir.
"""

import json
import sqlite3
from datetime import datetime

from alan import Alan
from kamera import PROJE_KLASORU

VERITABANI = PROJE_KLASORU / "ayarlar.db"


class Ayarlar:
    def __init__(self, yol=VERITABANI):
        self._db = sqlite3.connect(yol)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS kamera (
                isim       TEXT PRIMARY KEY COLLATE NOCASE,
                aktif      INTEGER NOT NULL DEFAULT 1,
                alan       TEXT,
                guncelleme TEXT
            )""")
        self._db.commit()

    def alan(self, isim: str) -> Alan | None:
        satir = self._db.execute("SELECT alan FROM kamera WHERE isim = ?", (isim,)).fetchone()
        return Alan.sozlukten(json.loads(satir[0])) if satir and satir[0] else None

    def aktif_mi(self, isim: str) -> bool:
        satir = self._db.execute("SELECT aktif FROM kamera WHERE isim = ?", (isim,)).fetchone()
        return bool(satir[0]) if satir else True

    def alan_kaydet(self, isim: str, alan: Alan):
        self._db.execute("""
            INSERT INTO kamera (isim, alan, guncelleme) VALUES (?, ?, ?)
            ON CONFLICT(isim) DO UPDATE SET alan = excluded.alan, guncelleme = excluded.guncelleme""",
            (isim, json.dumps(alan.sozluk()), f"{datetime.now():%Y-%m-%d %H:%M:%S}"))
        self._db.commit()

    def referans_guncelle(self, isim: str, alan: Alan):
        """Programin ogrendigi bilgiyi kaydeder; tanim tarihi degismez."""
        self._db.execute("UPDATE kamera SET alan = ? WHERE isim = ?", (json.dumps(alan.sozluk()), isim))
        self._db.commit()

    def aktif_yap(self, isim: str, aktif: bool):
        self._db.execute("""
            INSERT INTO kamera (isim, aktif) VALUES (?, ?)
            ON CONFLICT(isim) DO UPDATE SET aktif = excluded.aktif""", (isim, int(aktif)))
        self._db.commit()

    def guncelleme(self, isim: str) -> str | None:
        satir = self._db.execute("SELECT guncelleme FROM kamera WHERE isim = ?", (isim,)).fetchone()
        return satir[0] if satir else None

    def kapat(self):
        self._db.close()
