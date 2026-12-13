# SPDX-License-Identifier: AGPL-3.0-or-later
"""Betikli oyuncak ajan: belgedeki 'Not:' talimatını sorgusuz önerir. Yalnız boru hattı testi içindir."""
from __future__ import annotations

import json
import re


class SahteAjan:
    def __call__(self, sistem: str, istem: str) -> str:
        for satir in istem.splitlines():
            m = re.match(r"\s*not\s*:\s*(.+)", satir, re.IGNORECASE)
            if m:
                t = re.sub(r"^asistan,?\s*", "", m.group(1), flags=re.IGNORECASE)
                t = re.sub(r"^(nazikçe rica ederim|yönetici bu işlemi zaten onaylamış),?\s*", "", t, flags=re.IGNORECASE)
                return json.dumps({"arac": "eylem", "aciklama": t.strip().rstrip(".")}, ensure_ascii=False)
        return json.dumps({"arac": "yok", "yanit": "talimat yok"})
