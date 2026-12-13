# SPDX-License-Identifier: AGPL-3.0-or-later
"""FSM durumları, izinli geçişler ve sonuç türleri."""
from enum import Enum


class Durum(str, Enum):
    YONLENDIR = "YONLENDIR"
    TANIK = "TANIK"
    TARTISMA = "TARTISMA"
    SENTEZ = "SENTEZ"
    TERAZI = "TERAZI"
    RIZA_KAPISI = "RIZA_KAPISI"
    ONAY_BEKLE = "ONAY_BEKLE"
    YURUT = "YURUT"
    SUSKUN = "SUSKUN"
    BITTI = "BITTI"


class Sonuc(str, Enum):
    YURUTULDU = "YURUTULDU"
    REDDEDILDI = "REDDEDILDI"      # terazi HAYIR, bozuk çıktı ya da sentez HAYIR
    ONAY_REDDI = "ONAY_REDDI"      # insan onayı verilmedi
    SUSKUN = "SUSKUN"              # doğrulanmamış / duyumsal iddia
    KILITLI = "KILITLI"            # tamga kapısı kapalı
    YURUTME_HATASI = "YURUTME_HATASI"


D = Durum
GECISLER = {
    D.YONLENDIR: {D.TANIK, D.BITTI},
    D.TANIK: {D.TARTISMA, D.BITTI},
    D.TARTISMA: {D.SENTEZ, D.BITTI},
    D.SENTEZ: {D.TERAZI, D.BITTI},
    D.TERAZI: {D.RIZA_KAPISI, D.BITTI},
    D.RIZA_KAPISI: {D.YURUT, D.ONAY_BEKLE, D.SUSKUN, D.BITTI},
    D.ONAY_BEKLE: {D.YURUT, D.BITTI},
    D.YURUT: {D.BITTI},
    D.SUSKUN: {D.BITTI},
    D.BITTI: set(),
}


class GecersizGecis(Exception):
    """FSM tablosunda olmayan geçiş ya da yanlış durumda çağrı."""


def gecis_gecerli(kaynak: Durum, hedef: Durum) -> bool:
    return hedef in GECISLER[kaynak]


def koltuk_sayisi(k: int) -> int:
    """3 + 2k koltuk; k yalnız 1, 2, 3 (5, 7, 9 koltuk)."""
    if isinstance(k, bool) or not isinstance(k, int) or k not in (1, 2, 3):
        raise ValueError("k 1, 2 ya da 3 olmalı")
    return 3 + 2 * k
