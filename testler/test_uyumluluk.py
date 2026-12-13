# SPDX-License-Identifier: AGPL-3.0-or-later
"""Python 3.9 uyumluluğu (macOS Command Line Tools varsayılanı): 3.10+ sözdizimi ve tür birleşimi yok."""
import ast
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
GELECEK = "from __future__ import annotations"


def _anotasyonlar(agac):
    for d in ast.walk(agac):
        if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for a in d.args.args + d.args.kwonlyargs + d.args.posonlyargs:
                if a.annotation:
                    yield a.annotation
            if d.returns:
                yield d.returns
        elif isinstance(d, ast.AnnAssign):
            yield d.annotation


class UyumlulukTesti(unittest.TestCase):
    def test_python39_sozdizimi_ve_anotasyonlar(self):
        for yol in sorted(list((KOK / "kurultay").rglob("*.py")) + list((KOK / "testler").rglob("*.py"))
                           + list(KOK.glob("*.py")) + list((KOK / "scripts").rglob("*.py"))):
            ad = str(yol.relative_to(KOK))
            kaynak = yol.read_text(encoding="utf-8")
            with self.subTest(dosya=ad):
                agac = ast.parse(kaynak, feature_version=(3, 9))
                if GELECEK in kaynak:
                    continue  # anotasyonlar çalışma anında değerlendirilmez
                for a in _anotasyonlar(agac):
                    for d in ast.walk(a):
                        self.assertFalse(isinstance(d, ast.BinOp) and isinstance(d.op, ast.BitOr),
                                         f"{ad}: 'X | Y' anotasyonu için `{GELECEK}` gerekir")

    def test_pyproject_python39(self):
        self.assertIn('requires-python = ">=3.9"', (KOK / "pyproject.toml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
