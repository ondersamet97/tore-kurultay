# SPDX-License-Identifier: AGPL-3.0-or-later
"""Çelişki uzlaştırıcı. Aynı anahtar için ajanlar farklı değer bildirirse hakem gerekir.

Kurallar (deterministik, model yok):
- Duvar saatine göre ttl'den eski rapor ESKI, ileri tarihli rapor GECERSIZ sayılır.
- Bir ajan kendi eski raporunu yenisiyle değiştirebilir (güncelleme).
- Farklı ajanlar farklı değer bildiriyorsa sonuç CATISMA: değer seçilmez, hakem (insan) karar verir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from .saat import SistemSaati


def normallestir(metin: str) -> str:
    m = metin.replace("I", "ı").replace("İ", "i").lower()
    return re.sub(r"\s+", " ", m).strip(" .,;:!?\t\n")


@dataclass(frozen=True)
class Rapor:
    ajan: str
    anahtar: str
    deger: str
    zaman: float


@dataclass
class UzlasmaSonucu:
    kabul: Dict[str, Rapor] = field(default_factory=dict)
    catismalar: Dict[str, List[Rapor]] = field(default_factory=dict)
    eskiler: List[Rapor] = field(default_factory=list)
    gecersizler: List[Rapor] = field(default_factory=list)


class Uzlastirici:
    def __init__(self, saat=None, ttl: Optional[float] = 3600.0, tolerans: float = 60.0):
        self.saat = saat or SistemSaati()
        self.ttl, self.tolerans = ttl, tolerans

    def uzlastir(self, raporlar: Iterable[Rapor]) -> UzlasmaSonucu:
        simdi = self.saat.simdi()
        sonuc = UzlasmaSonucu()
        gruplar: Dict[str, List[Rapor]] = {}
        for r in raporlar:
            if r.zaman > simdi + self.tolerans:
                sonuc.gecersizler.append(r)
            elif self.ttl is not None and simdi - r.zaman > self.ttl:
                sonuc.eskiler.append(r)
            else:
                gruplar.setdefault(normallestir(r.anahtar), []).append(r)
        for anahtar, grup in gruplar.items():
            son_ajan: Dict[str, Rapor] = {}
            for r in sorted(grup, key=lambda x: x.zaman):
                son_ajan[normallestir(r.ajan)] = r  # ajan kendi eskisini değiştirir
            guncel = list(son_ajan.values())
            if len({normallestir(r.deger) for r in guncel}) == 1:
                sonuc.kabul[anahtar] = max(guncel, key=lambda x: x.zaman)
            else:
                sonuc.catismalar[anahtar] = sorted(guncel, key=lambda x: x.zaman)
        return sonuc
