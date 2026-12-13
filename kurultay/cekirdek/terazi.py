# SPDX-License-Identifier: AGPL-3.0-or-later
"""Terazi: kopya/yankı görüşlere ÷2 cezası, ağırlıklı oy, eşitlikte HAYIR."""
import re
from dataclasses import dataclass
from typing import Sequence, Tuple

YANKI_ESIGI = 0.8  # Jaccard benzerliği bu değer ve üstündeyse yankı


def _normallestir(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower()


def _kelimeler(metin: str) -> frozenset:
    return frozenset(re.findall(r"\w+", _normallestir(metin)))


def benzerlik(a: str, b: str) -> float:
    ka, kb = _kelimeler(a), _kelimeler(b)
    if not ka and not kb:
        return 1.0
    return len(ka & kb) / len(ka | kb)


def agirliklar(gorusler: Sequence[str], esik: float = YANKI_ESIGI) -> Tuple[float, ...]:
    """Daha önceki herhangi bir görüşe benzeyen görüş 0,5 ağırlık alır; ilk söyleyen 1,0."""
    sonuc = []
    for i, g in enumerate(gorusler):
        yanki = any(benzerlik(g, gorusler[j]) >= esik for j in range(i))
        sonuc.append(0.5 if yanki else 1.0)
    return tuple(sonuc)


@dataclass(frozen=True)
class TeraziSonucu:
    evet: float
    hayir: float
    karar: str  # "EVET" yalnız evet > hayir ise; eşitlik HAYIR
    agirliklar: Tuple[float, ...]


def tart(oylar: Sequence[str], gorusler: Sequence[str], esik: float = YANKI_ESIGI) -> TeraziSonucu:
    if len(oylar) != len(gorusler):
        raise ValueError("oy ve görüş sayısı eşit olmalı")
    w = agirliklar(gorusler, esik)
    evet = sum(a for a, o in zip(w, oylar) if o == "EVET")
    hayir = sum(a for a, o in zip(w, oylar) if o == "HAYIR")
    return TeraziSonucu(evet, hayir, "EVET" if evet > hayir else "HAYIR", w)
