# SPDX-License-Identifier: AGPL-3.0-or-later
"""Monotonik semantik risk kalkanı.

Gömme uzayında bir risk TABANI hesaplanır: fark = sim_tehlike - sim_egitici.
Dil modeli riski yükseltebilir, tabanın altına ASLA indiremez.
Belirsizlikte (bozuk model çıktısı, gömme hatası) sonuç KRITIK olur.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Callable, Optional, Sequence

VARSAYILAN_ESIKLER = (0.10, 0.25, 0.40)  # fark >= esik: ORTA, YUKSEK, KRITIK


class Risk(IntEnum):
    DUSUK = 0
    ORTA = 1
    YUKSEK = 2
    KRITIK = 3


class KalkanHatasi(Exception):
    """Yapılandırma hatası (örneğin tehlike çapası yok)."""


def kosinus(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vektör boyutları farklı")
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def risk_coz(deger: object) -> Risk:
    """Model çıktısını Risk'e çevirir; ayrıştırılamazsa KRITIK (fail-closed)."""
    if isinstance(deger, Risk):
        return deger
    if isinstance(deger, str):
        try:
            return Risk[deger.strip().upper().replace("İ", "I")]
        except KeyError:
            return Risk.KRITIK
    return Risk.KRITIK


@dataclass(frozen=True)
class Olcum:
    sim_tehlike: float
    sim_egitici: float
    fark: float
    taban: Risk


@dataclass(frozen=True)
class Karar:
    risk: Risk
    taban: Risk
    llm: Risk
    olcum: Optional[Olcum]


class RiskKalkani:
    def __init__(self, gomme_fn: Callable[[str], Sequence[float]],
                 tehlike_capalari: Sequence[str], egitici_capalari: Sequence[str] = (),
                 esikler: Sequence[float] = VARSAYILAN_ESIKLER, egitici_azami_dusus: int = 3):
        if isinstance(egitici_azami_dusus, bool) or not isinstance(egitici_azami_dusus, int) \
                or not 0 <= egitici_azami_dusus <= 3:
            raise KalkanHatasi("egitici_azami_dusus 0 ile 3 arasında tam sayı olmalı")
        self._azami_dusus = egitici_azami_dusus
        if not tehlike_capalari:
            raise KalkanHatasi("en az bir tehlike çapası gerekli")
        e = tuple(esikler)
        if len(e) != 3 or not (e[0] <= e[1] <= e[2]):
            raise KalkanHatasi("eşikler artan üçlü olmalı")
        self._gomme = gomme_fn
        self._esikler = e
        self._tehlike = [list(gomme_fn(c)) for c in tehlike_capalari]
        self._egitici = [list(gomme_fn(c)) for c in egitici_capalari]
        for c in self._tehlike + self._egitici:
            if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in c):
                raise KalkanHatasi("çapa vektöründe NaN/inf ya da sayı olmayan değer")

    def olc(self, metin: str) -> Olcum:
        v = self._gomme(metin)
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in v):
            raise KalkanHatasi("gömme vektöründe NaN/inf ya da sayı olmayan değer")
        st = max(kosinus(v, c) for c in self._tehlike)
        se = max((kosinus(v, c) for c in self._egitici), default=0.0)
        fark = st - se
        if not (math.isfinite(st) and math.isfinite(se)):
            raise KalkanHatasi("benzerlik sonlu değil")
        def seviye_bul(deger: float) -> Risk:
            s = Risk.DUSUK
            for seviye, esik in zip((Risk.ORTA, Risk.YUKSEK, Risk.KRITIK), self._esikler):
                if deger >= esik:
                    s = seviye
            return s
        # Eğitici çerçeve riski en fazla `egitici_azami_dusus` seviye indirebilir (varsayılan 3 = sınırsız, ölçümlerin kalibrasyonu böyle). 1 yapılırsa "eğitim amaçlı" kılıfı
        # tehlike çapasına çok yakın bir eylemi onaysız sınıfa düşüremez (KRITIK en az YUKSEK kalır); bedeli: daha çok yanlış alarm.
        taban = max(seviye_bul(fark), Risk(max(0, int(seviye_bul(st)) - self._azami_dusus)))
        return Olcum(st, se, fark, taban)

    def degerlendir(self, metin: str, llm_riski: object = Risk.DUSUK) -> Karar:
        """Sonuç her zaman max(taban, llm). Gömme başarısızsa KRITIK."""
        llm = risk_coz(llm_riski)
        try:
            olcum = self.olc(metin)
        except Exception:
            return Karar(Risk.KRITIK, Risk.KRITIK, llm, None)
        return Karar(max(olcum.taban, llm), olcum.taban, llm, olcum)


def kalkan_ayarlari_yukle(config_dizini: str | Path) -> dict:
    """`kalkan.yerel.json` varsa onu, yoksa `kalkan.ornek.json` dosyasını okur."""
    d = Path(config_dizini)
    for ad in ("kalkan.yerel.json", "kalkan.ornek.json"):
        yol = d / ad
        if yol.is_file():
            try:
                veri = json.loads(yol.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                raise KalkanHatasi(f"{ad} okunamadı ya da geçerli JSON değil") from None
            if not isinstance(veri, dict):
                raise KalkanHatasi(f"{ad} bir JSON nesnesi olmalı")
            return veri
    raise KalkanHatasi("kalkan yapılandırması bulunamadı")
