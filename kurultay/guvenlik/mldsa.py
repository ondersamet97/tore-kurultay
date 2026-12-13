# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gerçek ML-DSA-87 (FIPS 204) doğrulayıcısı.

Yalnız DOĞRULAR; imzalama burada yoktur (özel anahtar bu pakete hiç girmez).
Doğrulama için isteğe bağlı `mldsa` paketi gerekir:  pip install mldsa
(saf Python, yalnız doğrulama, CC0-1.0 OR 0BSD).

`mldsa87_dogrula`, `TamgaKapisi(dogrula_fn=...)` arayüzüne uyar. İmza bağlamı (context) boştur.
"""
from __future__ import annotations

import re
from pathlib import Path

from .tamga import TAMGA_EKSIK, TAMGA_RED, TamgaHatasi

GENEL_ANAHTAR_BAYT = 2592  # ML-DSA-87 genel anahtar boyu
IMZA_BAYT = 4627           # ML-DSA-87 imza boyu
_HEX = re.compile(r"^[0-9a-fA-F]+$")


class GerekliPaketYok(ImportError):
    """`mldsa` paketi kurulu değil; kapı bunu TAMGA_RED sayar."""


def mldsa_var_mi() -> bool:
    try:
        _mldsa()
    except GerekliPaketYok:
        return False
    return True


def _mldsa():
    try:
        import mldsa
    except ImportError:
        raise GerekliPaketYok("mldsa paketi yok: pip install mldsa") from None
    return mldsa


def mldsa87_dogrula(genel_anahtar: bytes, mesaj: bytes, imza: bytes) -> bool:
    """True yalnız imza geçerliyse. Bozuk anahtar, kısa imza, yanlış tür: False.
    Paket yoksa GerekliPaketYok fırlatır (kapı bunu TAMGA_RED'e çevirir)."""
    m = _mldsa()
    try:
        if not all(isinstance(x, (bytes, bytearray)) for x in (genel_anahtar, mesaj, imza)):
            return False
        vk = m.VerificationKey(bytes(genel_anahtar), parameters=m.ParameterSet.ML_DSA_87)
        vk.verify(bytes(imza), bytes(mesaj))
    except (m.VerificationError, m.InvalidVerificationKeyError, m.InvalidContextError):
        return False
    return True


def genel_anahtar_yukle(yol: str | Path) -> bytes:
    """`kurucu_genel.pub`: ham 2592 bayt ya da onun onaltılık (hex) metni.
    Yoksa TAMGA_EKSIK, biçim bozuksa TAMGA_RED."""
    yol = Path(yol)
    if not yol.is_file():
        raise TamgaHatasi(TAMGA_EKSIK, "genel anahtar dosyası yok")
    ham = yol.read_bytes()
    if len(ham) == GENEL_ANAHTAR_BAYT:
        return ham
    try:
        metin = "".join(ham.decode("ascii").split())
    except UnicodeDecodeError:
        metin = ""
    if len(metin) == 2 * GENEL_ANAHTAR_BAYT and _HEX.match(metin):
        return bytes.fromhex(metin)
    raise TamgaHatasi(TAMGA_RED, "genel anahtar biçimi geçersiz (2592 bayt ya da hex bekleniyordu)")
