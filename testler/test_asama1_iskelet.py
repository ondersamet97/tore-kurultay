# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 1: iskelet, lisans ve kayıt betiği testleri."""
import importlib
import json
import re
import unittest
from pathlib import Path

IRTIBAT = "onder" + "samet1997" + "@" + "gmail" + ".com"
KOK = Path(__file__).resolve().parent.parent
ALT_PAKETLER = ["cekirdek", "guvenlik", "saglayicilar", "uzlastirici", "sunucu", "mcp"]


class IskeletTesti(unittest.TestCase):
    def test_paketler_iceri_aktarilir(self):
        ana = importlib.import_module("kurultay")
        self.assertTrue(ana.__version__.startswith("0.21"))
        for ad in ALT_PAKETLER:
            with self.subTest(paket=ad):
                importlib.import_module(f"kurultay.{ad}")

    def test_gerekli_dosyalar_var(self):
        for ad in ["pyproject.toml", "LICENSE", "COMMERCIAL.md", ".gitignore",
                   "kayit.sh", "README.md", "config/kalkan.ornek.json", "testler"]:
            with self.subTest(dosya=ad):
                self.assertTrue((KOK / ad).exists(), ad)

    def test_pyproject_alanlari(self):
        metin = (KOK / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('name = "tore-kurultay"', metin)  # dağıtım adı; içe aktarma adı kurultay
        self.assertIn("AGPL-3.0-or-later", metin)
        self.assertIn("version = \"0.21.0", metin)

    def test_python_dosyalari_spdx_basligi_tasir(self):
        for yol in list((KOK / "kurultay").rglob("*.py")) + list((KOK / "testler").rglob("*.py")):
            with self.subTest(dosya=str(yol.relative_to(KOK))):
                ilk = yol.read_text(encoding="utf-8").splitlines()[0]
                self.assertEqual(ilk, "# SPDX-License-Identifier: AGPL-3.0-or-later")


class LisansTesti(unittest.TestCase):
    def setUp(self):
        self.lisans = (KOK / "LICENSE").read_text(encoding="utf-8")

    def test_agpl_tam_metin(self):
        self.assertTrue(self.lisans.startswith("GNU AFFERO GENERAL PUBLIC LICENSE"))
        self.assertIn("Version 3, 19 November 2007", self.lisans)
        self.assertIn("13. Remote Network Interaction", self.lisans)
        self.assertIn("END OF TERMS AND CONDITIONS", self.lisans)
        self.assertGreater(len(self.lisans), 30000)

    def test_ticari_lisans_yer_tutucu(self):
        metin = (KOK / "COMMERCIAL.md").read_text(encoding="utf-8")
        self.assertIn("AGPLv3", metin)
        self.assertIn("## İletişim", metin)
        self.assertEqual(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", metin), [IRTIBAT],
                         "yalnız bilinçli irtibat adresi olmalı")


class KayitBetigiTesti(unittest.TestCase):
    def test_push_icermez(self):
        betik = (KOK / "kayit.sh").read_text(encoding="utf-8")
        komutlar = [s for s in betik.splitlines() if not s.lstrip().startswith("#")]
        self.assertFalse(any(re.search(r"\bgit\s+push\b|\bremote\b", s) for s in komutlar))
        self.assertIn("git commit", betik)

    def test_calistirilabilir(self):
        import os
        self.assertTrue(os.access(KOK / "kayit.sh", os.X_OK))


class OrnekYapilandirmaTesti(unittest.TestCase):
    def test_gecerli_json_ve_yerel_adres(self):
        veri = json.loads((KOK / "config/kalkan.ornek.json").read_text(encoding="utf-8"))
        self.assertEqual(veri["sunucu"]["adres"], "127.0.0.1")
        self.assertEqual(veri["sunucu"]["port"], 4330)


if __name__ == "__main__":
    unittest.main()
