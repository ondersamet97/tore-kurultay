# SPDX-License-Identifier: AGPL-3.0-or-later
"""Duvar saati soyutlaması: testte sahte, gerçekte sistem saati."""
import time


class SistemSaati:
    def simdi(self) -> float:
        return time.time()


class SahteSaat:
    def __init__(self, baslangic: float = 1_800_000_000.0):
        self.t = float(baslangic)

    def simdi(self) -> float:
        return self.t

    def ilerlet(self, saniye: float) -> None:
        self.t += saniye
