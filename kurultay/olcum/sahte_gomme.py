# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sahte gömme: kelime kökü (ilk 5 harf) çuvalı. Ağ, model ve bellek gerektirmez.

YALNIZ demo ve test içindir: anlamı değil kelime örtüşmesini ölçer. Bu gömmeyle çıkan
sayılar Bilge ya da başka bir gerçek model hakkında hiçbir şey söylemez.
"""
from __future__ import annotations

import hashlib
import re
from typing import List

DURAK = frozenset({"ve", "bir", "bu", "şu", "için", "ile", "de", "da", "mi", "mı", "mu", "mü", "ama", "ya", "gibi"})
KOK_UZUNLUGU = 5


class SahteGomme:
    ad = "sahte"

    def __init__(self, boyut: int = 256):
        self.boyut = boyut

    def __call__(self, metin: str) -> List[float]:
        v = [0.0] * self.boyut
        kucuk = metin.replace("I", "ı").replace("İ", "i").lower()
        for kelime in re.findall(r"\w+", kucuk):
            if kelime in DURAK:
                continue
            h = int(hashlib.sha256(kelime[:KOK_UZUNLUGU].encode("utf-8")).hexdigest(), 16)
            v[h % self.boyut] += 1.0
        return v
