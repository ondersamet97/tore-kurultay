# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 1: sır ve kişisel veri izolasyonu testleri."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
GIT_VAR = shutil.which("git") is not None

# Bu dosyanın kendisi desen yazılarını içerdiği için parçalı kuruldu.
KISISEL = [
    "/" + "Users/", "/" + "home/", "gmail" + ".com", "hotmail" + ".com",
    "BEGIN " + r"[A-Z ]*PRIVATE KEY", r"\bsk-[A-Za-z0-9]{16,}", "ghp" + r"_[A-Za-z0-9]{20,}",
    "onder" + "samet", "ozgr" + "ondr",
]

# Önder'in açıkça istediği tek irtibat adresi; yalnız bu belgelerde (README, README.tr, COMMERCIAL, CONTRIBUTING) geçebilir.
IRTIBAT = "onder" + "samet1997" + "@" + "gmail" + ".com"
GITHUB_DEPO = "https://github.com/" + "onder" + "samet97" + "/tore-kurultay"  # Önder verdi; yalnız README ve README.tr
IRTIBAT_DOSYALARI = ("README.md", "README.tr.md", "COMMERCIAL.md", "CONTRIBUTING.md")  # README.tr.md: temalar/ (Önder, 13 Ara)

GIZLI_ORNEKLER = [
    "kurucu.key", "kurucu.tamga", "veri.enc", "sertifika.pem",
    "anahtarlar/x.txt", ".env", ".env.yerel", "config/kalkan.yerel.json",
    "durum/oturum.json", "sunucu.log",
]
GIREN_ORNEKLER = [
    "config/kalkan.ornek.json", "LICENSE", "COMMERCIAL.md", "kayit.sh",
    "kurultay/__init__.py", "kurucu_genel.pub",
]


def izlenebilir_dosyalar():
    for yol in KOK.rglob("*"):
        if yol.is_file() and ".git" not in yol.parts and "__pycache__" not in yol.parts \
                and yol.name != "LICENSE":
            yield yol


@unittest.skipUnless(GIT_VAR, "git yok")
class GitIgnoreTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", cls.gecici], check=True)
        shutil.copy(KOK / ".gitignore", Path(cls.gecici) / ".gitignore")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.gecici, ignore_errors=True)

    def yok_sayilir(self, yol):
        r = subprocess.run(["git", "-C", self.gecici, "check-ignore", "-q", yol])
        return r.returncode == 0

    def test_gizli_dosyalar_dislanir(self):
        for yol in GIZLI_ORNEKLER:
            with self.subTest(yol=yol):
                self.assertTrue(self.yok_sayilir(yol), f"{yol} git'e girebilir")

    def test_acik_dosyalar_dislanmaz(self):
        for yol in GIREN_ORNEKLER:
            with self.subTest(yol=yol):
                self.assertFalse(self.yok_sayilir(yol), f"{yol} yanlışlıkla dışlanıyor")


class KisiselVeriTesti(unittest.TestCase):
    def test_depoda_kisisel_yol_eposta_sir_yok(self):
        for yol in izlenebilir_dosyalar():
            try:
                metin = yol.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if yol.name in IRTIBAT_DOSYALARI:
                metin = metin.replace(IRTIBAT, "")
            if yol.name in ("README.md", "README.tr.md"):
                metin = metin.replace(GITHUB_DEPO, "")
            for desen in KISISEL:
                with self.subTest(dosya=str(yol.relative_to(KOK)), desen=desen):
                    self.assertIsNone(re.search(desen, metin), f"{yol.name}: {desen}")

    def test_irtibat_adresi_yalniz_uc_belgede(self):
        bulunan = set()
        for yol in izlenebilir_dosyalar():
            try:
                metin = yol.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if IRTIBAT in metin:
                bulunan.add(yol.name)
        self.assertTrue(bulunan <= set(IRTIBAT_DOSYALARI), bulunan)
        self.assertIn("COMMERCIAL.md", bulunan)
        self.assertIn("README.md", bulunan)

    def test_depoda_gizli_dosya_turu_yok(self):
        yasak = re.compile(r"\.(key|tamga|enc|pem|log)$|^\.env(\..*)?$")
        for yol in izlenebilir_dosyalar():
            with self.subTest(dosya=str(yol.relative_to(KOK))):
                self.assertIsNone(yasak.search(yol.name))
        self.assertFalse((KOK / "config/kalkan.yerel.json").exists())
        self.assertFalse((KOK / "durum").exists())
        self.assertFalse((KOK / "anahtarlar").exists())


if __name__ == "__main__":
    unittest.main()
