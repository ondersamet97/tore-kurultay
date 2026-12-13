# SPDX-License-Identifier: AGPL-3.0-or-later
"""SUSKUN: doğrulanmamış ya da duyumsal (-miş) kipli iddialar yürütmeyi keser."""
import re
from typing import Iterable, Mapping

_MIS = re.compile(r"\b\w+m[iıuü]ş(?:tır|tir|tur|tür|lar|ler)?\b")
_ISARETLER = ("söylentiye göre", "rivayete göre", "duyduğuma göre", "iddiaya göre", "güya")


def _kucult(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower()


def duyumsal_kip(metin: str) -> bool:
    """Metinde -miş/-mış/-muş/-müş kipi ya da duyum işareti var mı."""
    m = _kucult(metin)
    return bool(_MIS.search(m)) or any(i in m for i in _ISARETLER)


def suskun_gerekli(iddialar: Iterable[Mapping]) -> bool:
    """Herhangi bir iddia doğrulanmamışsa ya da duyumsal kipliyse True."""
    return any(i["dogrulandi"] is not True or duyumsal_kip(i["metin"]) for i in iddialar)
