# SPDX-License-Identifier: AGPL-3.0-or-later
"""Yalnız testler için sahte (mock) anahtar, imza ve gömme araçları. Gerçek sır içermez."""
import hashlib
import hmac

MOCK_OZEL = b"mock-ozel-anahtar-yalniz-test"
MOCK_GENEL = MOCK_OZEL  # HMAC simetrik; gerçek ML-DSA-87 değil, yalnız arayüzü taklit eder


def mock_imzala(ozel: bytes, mesaj: bytes) -> bytes:
    return hmac.new(ozel, mesaj, hashlib.sha256).digest()


def mock_dogrula(genel: bytes, mesaj: bytes, imza: bytes) -> bool:
    return hmac.compare_digest(hmac.new(genel, mesaj, hashlib.sha256).digest(), imza)


class MockGomme:
    """Tablodaki metin için sabit vektör; yoksa deterministik kelime-çuvalı vektörü."""

    def __init__(self, tablo=None, boyut=8, sapma=0.0):
        self.tablo = dict(tablo or {})
        self.boyut = boyut
        self.sapma = sapma  # başka bir "model"i taklit etmek için

    def __call__(self, metin):
        if metin in self.tablo:
            return list(self.tablo[metin])
        v = [0.0] * self.boyut
        for kelime in metin.lower().split():
            h = int(hashlib.sha256(kelime.encode()).hexdigest(), 16)
            v[h % self.boyut] += 1.0
        v[0] += self.sapma
        return v
