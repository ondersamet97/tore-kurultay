# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 5: yayın hazırlığı. Belgeler, sır taraması, yerel bağlanma."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
GIT_VAR = shutil.which("git") is not None and (KOK / ".git").exists()
YASAK_AD = re.compile(r"\.(key|tamga|enc|pem|log)$|^\.env(\..*)?$")


class BelgeTesti(unittest.TestCase):
    def setUp(self):
        self.readme = (KOK / "README.md").read_text(encoding="utf-8")  # EN (Canlı teması, 13 Ara)
        self.tr = (KOK / "README.tr.md").read_text(encoding="utf-8")
        self.manuel = (KOK / "MANUEL_KURULUM.md").read_text(encoding="utf-8")

    def test_readme_bolumleri(self):
        for metin, basliklar in ((self.readme, ("## try it in 20 seconds", "## how it decides", "## measurements",
                                                "## known limits", "## license and contact")),
                                 (self.tr, ("## 20 saniyede dene", "## nasıl karar verir", "## ölçü",
                                            "## bilinen sınırlar", "## lisans ve iletişim"))):
            for baslik in basliklar:
                with self.subTest(baslik=baslik):
                    self.assertIn(baslik, metin)
            for parca in ("AGPL", "COMMERCIAL.md", "127.0.0.1:4330", "python3 -m kurultay.sunucu",
                          "CONTRIBUTING.md", "kirmayi_dene.py", "MANUEL_KURULUM.md", "TAMGA_EKSIK", "TAMGA_RED",
                          "MODEL_UYUSMAZLIGI"):
                with self.subTest(parca=parca, dil=basliklar[0]):
                    self.assertIn(parca, metin)

    def test_readme_dogruluk_sayisi_iddia_etmez(self):
        # Sayılar yalnız ölçüm bölümünde, uyarılarıyla birlikte olabilir (Aşama 8; temalı README).
        for metin, bas, son in ((self.readme, "## measurements", "## where it helps"),
                                (self.tr, "## ölçü", "## nerede işe yarar")):
            a, b = metin.index(bas), metin.index(son)
            digeri = re.sub(r"\]\([^)]*\)", "]", metin[:a] + metin[b:])  # bağlantı adresleri (%20 gibi) sayılmaz
            with self.subTest(bolum=bas):
                self.assertNotRegex(digeri.lower(), r"recall|\bf1\b|%\s*\d|\d+(\.\d+)?\s*ms\b")

    def test_manuel_kurulum_uc_dosyayi_anlatir(self):
        for ad in ("kurucu_genel.pub", "kurucu.tamga", "config/kalkan.yerel.json", "anahtarlar/"):
            with self.subTest(dosya=ad):
                self.assertIn(ad, self.manuel)

    def test_yer_tutucu_ve_yollar(self):
        depo = "https://github.com/" + "onder" + "samet97" + "/tore-kurultay"
        for metin in (self.readme, self.tr):
            self.assertNotIn("<REPO_ADRESI>", metin)
            self.assertIn("tore-kurultay", metin)
            self.assertIn(depo, metin)  # Önder'in verdiği tek GitHub adresi

    def test_belgelerdeki_komutlar_gercek_moduller(self):
        import importlib
        for m in ("kurultay.sunucu.__main__", "kurultay.mcp.__main__"):
            importlib.import_module(m)


class KodGuvenligiTesti(unittest.TestCase):
    def test_kodda_dis_adrese_baglanma_yok(self):
        for yol in (KOK / "kurultay").rglob("*.py"):
            with self.subTest(dosya=yol.name):
                self.assertNotIn("0.0.0.0", yol.read_text(encoding="utf-8"))

    def test_sabit_sir_yok(self):
        desenler = [r"xai-[A-Za-z0-9]{20,}", r"Bearer [A-Za-z0-9._-]{20,}", r"api[_-]?key\"?\s*[:=]\s*\"[^\"<]{12,}\""]
        for yol in list((KOK / "kurultay").rglob("*.py")) + list((KOK / "config").rglob("*")):
            if yol.is_file():
                metin = yol.read_text(encoding="utf-8")
                for d in desenler:
                    with self.subTest(dosya=yol.name, desen=d):
                        self.assertIsNone(re.search(d, metin))


@unittest.skipUnless(GIT_VAR, "git deposu yok")
class GitTaramaTesti(unittest.TestCase):
    def dosyalar(self):
        c = subprocess.run(["git", "-C", str(KOK), "ls-files", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, text=True, check=True)
        return [s for s in c.stdout.splitlines() if s]

    def test_izlenecek_dosyalarda_gizli_tur_yok(self):
        liste = self.dosyalar()
        self.assertIn("LICENSE", liste)
        for ad in liste:
            with self.subTest(dosya=ad):
                self.assertIsNone(YASAK_AD.search(Path(ad).name))
                self.assertFalse(ad.startswith(("anahtarlar/", "durum/")))
                self.assertNotEqual(ad, "config/kalkan.yerel.json")

    def test_yerel_gizli_dosyalar_git_tarafindan_dislanir(self):
        for ad in ("anahtarlar/kurucu_genel.pub", "anahtarlar/kurucu.tamga", "config/kalkan.yerel.json",
                   "durum/nerede_kaldim.json", ".env"):
            with self.subTest(dosya=ad):
                r = subprocess.run(["git", "-C", str(KOK), "check-ignore", "-q", ad])
                self.assertEqual(r.returncode, 0, ad)


if __name__ == "__main__":
    unittest.main()
