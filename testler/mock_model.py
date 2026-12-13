# SPDX-License-Identifier: AGPL-3.0-or-later
"""Yalnız testler için senaryolu sahte dil modeli. Çağrıları kaydeder."""
import json


class SenaryoModel:
    def __init__(self, k=1, risk="DUSUK", iddialar=None, oylar=None, gerekceler=None,
                 sentez_onerisi="EVET", ozel=None):
        self.k, self.risk = k, risk
        self.iddialar = [{"metin": "sistem durumu ölçüldü", "dogrulandi": True}] if iddialar is None else iddialar
        self.oylar, self.gerekceler = oylar, gerekceler
        self.sentez_onerisi = sentez_onerisi
        self.ozel = dict(ozel or {})  # rol -> ham çıktı ya da çağrılabilir
        self.cagrilar = []            # (rol, istem)

    def __call__(self, rol, istem):
        self.cagrilar.append((rol, istem))
        if rol in self.ozel:
            o = self.ozel[rol]
            return o(istem) if callable(o) else o
        if rol == "yonlendir":
            return json.dumps({"k": self.k, "risk": self.risk})
        if rol == "tanik":
            return json.dumps({"iddialar": self.iddialar})
        if rol.startswith("koltuk:"):
            i = int(rol.split(":")[1]) - 1
            oy = self.oylar[i] if self.oylar else "EVET"
            g = self.gerekceler[i] if self.gerekceler else f"koltuk {i + 1} kendi özgün gerekçesini yazdı {i}-{i * 7}"
            return json.dumps({"oy": oy, "gerekce": g})
        if rol == "sentez":
            return json.dumps({"sentez": "ortak sonuç", "oneri": self.sentez_onerisi})
        raise AssertionError(f"bilinmeyen rol {rol}")

    def roller(self):
        return [r for r, _ in self.cagrilar]

    def istem(self, rol):
        return next(i for r, i in self.cagrilar if r == rol)
