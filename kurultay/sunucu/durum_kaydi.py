# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kalıcı "nerede kaldım" kaydı. Yerel dosya, atomik yazım. `durum/` git'e girmez."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

SURUM = 1
ISTEK_AZAMI = 500


class DurumKaydi:
    def __init__(self, dizin: str | Path, saat=None):
        self.dosya = Path(dizin) / "nerede_kaldim.json"
        self._saat = saat

    def _simdi(self) -> Optional[float]:
        return self._saat.simdi() if self._saat else None

    def oku(self) -> dict:
        bos = {"surum": SURUM, "son_istek": None, "durum": None, "sonuc": None,
               "risk": None, "oturum_id": None, "zaman": None, "karar_sayisi": 0}
        if not self.dosya.is_file():
            return bos
        try:
            veri = json.loads(self.dosya.read_text(encoding="utf-8"))
            if not isinstance(veri, dict):
                raise ValueError
        except Exception:
            return {**bos, "bozuk": True}  # bozuk dosya sunucuyu düşürmez
        return {**bos, **veri}

    def yaz(self, **alan) -> dict:
        veri = self.oku()
        veri.pop("bozuk", None)
        veri.update(alan)
        if isinstance(veri.get("son_istek"), str):
            veri["son_istek"] = veri["son_istek"][:ISTEK_AZAMI]
        veri["zaman"] = self._simdi()
        self.dosya.parent.mkdir(parents=True, exist_ok=True)
        fd, gecici = tempfile.mkstemp(dir=self.dosya.parent, prefix=".nk-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(veri, f, ensure_ascii=False, indent=2, sort_keys=True)
            os.chmod(gecici, 0o600)
            os.replace(gecici, self.dosya)
        finally:
            if os.path.exists(gecici):
                os.unlink(gecici)
        return veri
