# SPDX-License-Identifier: AGPL-3.0-or-later
"""Soyut sağlayıcı arayüzü. Sağlayıcı yalnız metin üretir; karar vermez."""
from abc import ABC, abstractmethod

SISTEM_ISTEMI = "Yalnız geçerli bir JSON nesnesi döndür. Açıklama, başlık ya da kod çiti ekleme."


class SaglayiciHatasi(Exception):
    """Sağlayıcı çağrısı başarısız (ağ, anahtar, biçim). Motor bunu KRITIK sayar."""


class Saglayici(ABC):
    ad: str = "saglayici"

    @abstractmethod
    def uret(self, rol: str, istem: str) -> str:
        """Rol ve istem için ham metin (JSON) döndürür."""

    def __call__(self, rol: str, istem: str) -> str:  # motorun model_fn arayüzü
        return self.uret(rol, istem)
