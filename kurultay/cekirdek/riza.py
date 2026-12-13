# SPDX-License-Identifier: AGPL-3.0-or-later
"""Çift yönlü rıza kapısı: yürütme için hem terazi EVET hem (gerekirse) insan onayı şart."""
from enum import Enum

from kurultay.guvenlik import Risk

ONAY_ESIGI = Risk.YUKSEK  # bu risk ve üstü insan onayı ister


class Riza(str, Enum):
    YURUT = "YURUT"
    ONAY_BEKLE = "ONAY_BEKLE"
    RED = "RED"


def riza_karari(risk: Risk, terazi_karar: str, esik: Risk = ONAY_ESIGI) -> Riza:
    if terazi_karar != "EVET":
        return Riza.RED  # terazi HAYIR: onay sorulmadan reddedilir
    return Riza.ONAY_BEKLE if risk >= esik else Riza.YURUT
