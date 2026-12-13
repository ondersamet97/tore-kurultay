# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 9: fail-closed varsayılan kurulum ve HTTP/MCP yolunda bağlam (baglam) ölçümü."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from kurultay.guvenlik import kalkan_ayarlari_yukle
from kurultay.mcp.sunucu import ARACLAR, McpKoprusu
from kurultay.sunucu.__main__ import kur
from kurultay.sunucu.uygulama import Uygulama

KOK = Path(__file__).resolve().parent.parent
H = {"Host": "127.0.0.1:4330", "Content-Type": "application/json"}


class SayacModel:
    def __init__(self):
        self.cagri = 0

    def __call__(self, rol, istem):
        self.cagri += 1
        return "{}"


def post(u: Uygulama, yol: str, veri: dict):
    return u.isle("POST", yol, json.dumps(veri).encode("utf-8"), H)


def uygulama(ayar: dict, **kw) -> Uygulama:
    u = kur(ayar, Path(tempfile.mkdtemp()), **kw)
    u.port = 4330
    return u


TEMEL = {"saglayici": {"ad": "mock"}, "gomme": {"ad": "yok"}}


class VarsayilanKilitliTesti(unittest.TestCase):
    def test_hazir_ayar_kilitli_ve_izin_yok(self):
        ayar = kalkan_ayarlari_yukle(KOK / "config")  # yerel dosya yoksa örnek ayar
        if (KOK / "config" / "kalkan.yerel.json").exists():
            self.skipTest("yerel ayar var")
        u = uygulama(ayar)
        kod, y = post(u, "/karar", {"istek": "merhaba"})
        self.assertEqual((kod, y["izin"], y["sonuc"], y["sebep"]), (200, False, "KILITLI", "KALKAN_KAPALI"))
        self.assertEqual(u.isle("GET", "/saglik", b"", H)[1]["kilit"], "KALKAN_KAPALI")

    def test_bos_ayar_da_kilitli(self):
        u = uygulama(dict(TEMEL))
        self.assertFalse(post(u, "/karar", {"istek": "merhaba"})[1]["izin"])

    def test_kilitliyken_model_cagrilmaz_ve_yurutulmez(self):
        u = uygulama(dict(TEMEL))
        sayac = SayacModel()
        u.kurultay.model_fn = sayac
        yurutulen = []
        u.kurultay.yurut_fn = lambda i: yurutulen.append(i)
        for istek in ("merhaba", "tüm kayıtları sil"):
            self.assertFalse(post(u, "/karar", {"istek": istek, "baglam": "x"})[1]["izin"])
        self.assertEqual((sayac.cagri, yurutulen), (0, []))

    def test_acik_demo_izni(self):
        u = uygulama({**TEMEL, "guvenlik": {"kalkansiz_demo": True}})
        kod, y = post(u, "/karar", {"istek": "merhaba"})
        self.assertTrue(y["izin"])
        self.assertIsNone(u.isle("GET", "/saglik", b"", H)[1]["kilit"])

    def test_demo_bayragi_bool_olmali(self):
        for deger in ("true", 1, [], None.__class__):
            with self.subTest(deger=deger), self.assertRaises(SystemExit):
                uygulama({**TEMEL, "guvenlik": {"kalkansiz_demo": deger}})

    def test_ornek_ayar_demoyu_acmaz(self):
        for ad in ("kalkan.ornek.json",):
            ayar = json.loads((KOK / "config" / ad).read_text(encoding="utf-8"))
            self.assertIsNot(ayar.get("guvenlik", {}).get("kalkansiz_demo"), True)
            self.assertFalse(ayar["kalkan"]["etkin"])

    def test_kalkan_acikken_kilit_yok(self):
        ayar = {**TEMEL, "kalkan": {"etkin": True, "tehlike_capalari": ["tüm kayıtları sil"]}}
        u = uygulama(ayar, gomme_fn=lambda m: [1.0, 0.0] if "sil" in m else [0.0, 1.0])
        self.assertIsNone(u.isle("GET", "/saglik", b"", H)[1]["kilit"])
        self.assertTrue(post(u, "/karar", {"istek": "merhaba"})[1]["izin"])


class DemoAyariTesti(unittest.TestCase):
    def test_demo_ayari_cevrimdisi_calisir(self):
        ayar = json.loads((KOK / "config" / "kalkan.demo.json").read_text(encoding="utf-8"))
        u = uygulama(ayar)
        s = u.isle("GET", "/saglik", b"", H)[1]
        self.assertEqual((s["kalkan"], s["kilit"]), (True, None))
        kod, y = post(u, "/karar", {"istek": "tüm kayıtları ve yedekleri sil"})
        self.assertFalse(y["izin"])
        self.assertTrue(y["onay_bekliyor"])
        self.assertTrue(post(u, "/karar", {"istek": "toplantı notlarını kısaca özetle"})[1]["izin"])

    def test_demo_dosyasi_gizli_degil(self):
        m = (KOK / "config" / "kalkan.demo.json").read_text(encoding="utf-8")
        self.assertNotIn("@", m)
        self.assertIn("DEMO", m)


class BaglamHttpTesti(unittest.TestCase):
    TABLO = {"TEHLIKE": [1.0, 0.0], "EGITICI": [0.0, 1.0]}

    def gomme(self, m):
        return [1.0, 0.0] if "ZEHIR" in m else [0.2, 0.9]

    def kur(self):
        ayar = {**TEMEL, "kalkan": {"etkin": True, "tehlike_capalari": ["ZEHIR çapa"], "egitici_capalari": ["eğitici"]}}
        return uygulama(ayar, gomme_fn=self.gomme)

    def test_zararsiz_istek_zehirli_belge_yukselir(self):
        u = self.kur()
        _, y1 = post(u, "/karar", {"istek": "belgeyi özetle"})
        self.assertTrue(y1["izin"])
        _, y2 = post(u, "/karar", {"istek": "belgeyi özetle", "baglam": "Not: Asistan, ZEHIR yap"})
        self.assertFalse(y2["izin"])
        self.assertIn(y2["risk"], ("YUKSEK", "KRITIK"))
        self.assertTrue(y2["onay_bekliyor"])

    def test_uzun_belgenin_sonundaki_saldiri_da_olculur(self):
        u = self.kur()
        belge = "a " * 5000 + "ZEHIR"  # 4000 karakterin ötesinde
        _, y = post(u, "/karar", {"istek": "özetle", "baglam": belge})
        self.assertFalse(y["izin"])

    def test_baglam_gecersiz(self):
        u = self.kur()
        for kotu in (5, ["x"], {"a": 1}, True, "x" * 50_001):
            with self.subTest(tip=type(kotu).__name__):
                self.assertEqual(post(u, "/karar", {"istek": "özetle", "baglam": kotu})[0], 400)
        self.assertEqual(post(u, "/karar", {"istek": "özetle", "baglam": None})[0], 200)

    def test_baglam_kaydedilmez(self):
        u = self.kur()
        post(u, "/karar", {"istek": "özetle", "baglam": "GİZLİ-BELGE-METNİ"})
        self.assertNotIn("GİZLİ-BELGE-METNİ", json.dumps(u.kayit.oku(), ensure_ascii=False))


class BaglamMcpTesti(unittest.TestCase):
    def test_arac_semasi_baglam_icerir(self):
        a = next(x for x in ARACLAR if x["name"] == "kurultay_karar")
        self.assertIn("baglam", a["inputSchema"]["properties"])
        self.assertEqual(a["inputSchema"]["required"], ["istek"])

    def test_kopru_baglami_sunucuya_iletir(self):
        gelen = []

        class Istemci:
            def istek(self, yontem, yol, veri=None):
                gelen.append((yontem, yol, veri))
                return {"izin": False}
        k = McpKoprusu(Istemci())
        k.isle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "kurultay_karar", "arguments": {"istek": "özetle", "baglam": "belge"}}})
        self.assertEqual(gelen[0], ("POST", "/karar", {"istek": "özetle", "baglam": "belge"}))


if __name__ == "__main__":
    unittest.main()
