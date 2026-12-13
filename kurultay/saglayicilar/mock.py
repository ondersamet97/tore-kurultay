# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mock sağlayıcı: ağsız, deterministik, geçerli JSON. Kutudan çıkar çıkmaz demo için."""
import json

from .arayuz import Saglayici, SaglayiciHatasi


class MockSaglayici(Saglayici):
    ad = "mock"

    def __init__(self, k: int = 1, risk: str = "DUSUK"):
        self.k, self.risk = k, risk

    def uret(self, rol: str, istem: str) -> str:
        if rol == "yonlendir":
            return json.dumps({"k": self.k, "risk": self.risk})
        if rol == "tanik":
            return json.dumps({"iddialar": []})
        if rol.startswith("koltuk:"):
            return json.dumps({"oy": "EVET", "gerekce": f"mock {rol} görüşü"})
        if rol == "sentez":
            return json.dumps({"sentez": "mock sentez", "oneri": "EVET"})
        raise SaglayiciHatasi(f"bilinmeyen rol: {rol}")
