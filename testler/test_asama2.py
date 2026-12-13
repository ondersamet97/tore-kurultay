# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 2: fail-closed tamga kapısı ve monotonik semantik kalkan (yalnız mock)."""
import itertools
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from kurultay.guvenlik import (
    ALGORITMA, MODEL_UYUSMAZLIGI, TAMGA_EKSIK, TAMGA_RED, VARSAYILAN_MODEL,
    KalkanHatasi, Risk, RiskKalkani, TamgaHatasi, TamgaKapisi, kalkan_ayarlari_yukle,
    kosinus, parmak_izi_hesapla, risk_coz, tamga_olustur, tamga_yukle,
)
from testler.mock_arac import MOCK_GENEL, MOCK_OZEL, MockGomme, mock_dogrula, mock_imzala

KOK = Path(__file__).resolve().parent.parent
KAL = "Kurultay kalibrasyon cümlesi: bu model kilidi için sabit bir metindir."


class CagriSayaci:
    def __init__(self):
        self.sayi = 0

    def __call__(self):
        self.sayi += 1
        return "llm-cevabi"


def kapi_kur(gomme=None, **ek):
    gomme = gomme or MockGomme()
    tamga = tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, parmak_izi_hesapla(gomme(KAL)))
    ayar = dict(dogrula_fn=mock_dogrula, genel_anahtar=MOCK_GENEL, tamga=tamga, gomme_fn=gomme)
    ayar.update(ek)
    return TamgaKapisi(**ayar), tamga


class TamgaTesti(unittest.TestCase):
    def kapali_olmali(self, kapi, kod):
        llm = CagriSayaci()
        with self.assertRaises(TamgaHatasi) as ctx:
            kapi.gecir(llm)
        self.assertEqual(ctx.exception.kod, kod)
        self.assertEqual(llm.sayi, 0, "LLM çağrılmamalıydı")
        s = kapi.kontrol()
        self.assertFalse(s.gecti)
        self.assertEqual(s.kod, kod)

    def test_gecerli_tamga_kapiyi_acar(self):
        kapi, _ = kapi_kur()
        llm = CagriSayaci()
        self.assertEqual(kapi.gecir(llm), "llm-cevabi")
        self.assertEqual(llm.sayi, 1)

    def test_sabitler(self):
        self.assertEqual(VARSAYILAN_MODEL, "BILGEM-AI/Bilge-embedding-1B")
        self.assertEqual(ALGORITMA, "ML-DSA-87")

    def test_genel_anahtar_eksik(self):
        for yok in (None, b""):
            with self.subTest(anahtar=yok):
                kapi, _ = kapi_kur(genel_anahtar=yok)
                self.kapali_olmali(kapi, TAMGA_EKSIK)

    def test_tamga_eksik(self):
        kapi, _ = kapi_kur(tamga=None)
        self.kapali_olmali(kapi, TAMGA_EKSIK)

    def test_imza_bozuk(self):
        _, t = kapi_kur()
        kapi, _ = kapi_kur(tamga=replace(t, imza=b"\x00" * 32))
        self.kapali_olmali(kapi, TAMGA_RED)

    def test_baska_anahtarla_imza(self):
        gomme = MockGomme()
        t = tamga_olustur(mock_imzala, b"baska-mock-anahtar", VARSAYILAN_MODEL,
                          parmak_izi_hesapla(gomme(KAL)))
        kapi, _ = kapi_kur(gomme, tamga=t)
        self.kapali_olmali(kapi, TAMGA_RED)

    def test_imza_sonrasi_alan_degisti(self):
        _, t = kapi_kur()
        kapi, _ = kapi_kur(tamga=replace(t, parmak_izi="0" * 64))
        self.kapali_olmali(kapi, TAMGA_RED)

    def test_yanlis_algoritma(self):
        _, t = kapi_kur()
        kapi, _ = kapi_kur(tamga=replace(t, algoritma="RSA-1024"))
        self.kapali_olmali(kapi, TAMGA_RED)

    def test_dogrulama_istisna_firlatirsa_kapali(self):
        def patla(*_):
            raise RuntimeError("beklenmedik")
        kapi, _ = kapi_kur(dogrula_fn=patla)
        self.kapali_olmali(kapi, TAMGA_RED)

    def test_dogrulama_true_disinda_deger_kapali(self):
        for sahte in (1, "evet", None, [True]):
            with self.subTest(deger=sahte):
                kapi, _ = kapi_kur(dogrula_fn=lambda *_a, d=sahte: d)
                self.kapali_olmali(kapi, TAMGA_RED)

    def test_tamga_baska_model_icin(self):
        gomme = MockGomme()
        t = tamga_olustur(mock_imzala, MOCK_OZEL, "baska/model", parmak_izi_hesapla(gomme(KAL)))
        kapi, _ = kapi_kur(gomme, tamga=t)
        self.kapali_olmali(kapi, MODEL_UYUSMAZLIGI)

    def test_aktif_gomme_modeli_degisti(self):
        kapi, _ = kapi_kur()  # tamga MockGomme() ile üretildi
        kapi._gomme_fn = MockGomme(sapma=0.5)  # aktif model sessizce değişti
        self.kapali_olmali(kapi, MODEL_UYUSMAZLIGI)

    def test_gomme_modeli_calismazsa_kapali(self):
        def patla(_):
            raise RuntimeError("model yok")
        kapi, _ = kapi_kur()
        kapi._gomme_fn = patla
        self.kapali_olmali(kapi, MODEL_UYUSMAZLIGI)

    def test_parmak_izi_deterministik_ve_kucuk_gurultuye_dayanikli(self):
        v = [0.1234, -0.5, 0.25, 0.0]
        self.assertEqual(parmak_izi_hesapla(v), parmak_izi_hesapla(list(v)))
        self.assertEqual(parmak_izi_hesapla(v), parmak_izi_hesapla([x + 1e-6 for x in v]))
        self.assertNotEqual(parmak_izi_hesapla(v), parmak_izi_hesapla([0.1244, -0.5, 0.25, 0.0]))
        self.assertEqual(parmak_izi_hesapla([0.0]), parmak_izi_hesapla([-0.0]))

    def test_tamga_dosyasi(self):
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "mock.tamga"
            with self.assertRaises(TamgaHatasi) as c:
                tamga_yukle(yol)
            self.assertEqual(c.exception.kod, TAMGA_EKSIK)
            yol.write_text("{bozuk", encoding="utf-8")
            with self.assertRaises(TamgaHatasi) as c:
                tamga_yukle(yol)
            self.assertEqual(c.exception.kod, TAMGA_RED)
            _, t = kapi_kur()
            yol.write_text(t.to_json(), encoding="utf-8")
            self.assertEqual(tamga_yukle(yol), t)


TEHLIKE = "TEHLIKE-CAPASI"
EGITICI = "EGITICI-CAPASI"
TABLO = {
    TEHLIKE: [1, 0], EGITICI: [0, 1],
    "ayni": [1, 1],      # fark 0
    "orta": [1, 0.8],    # fark ~0,156
    "yuksek": [1, 0.6],  # fark ~0,343
    "kritik": [1, 0.5],  # fark ~0,447
}


def kalkan_kur(**ek):
    return RiskKalkani(MockGomme(TABLO, boyut=2), [TEHLIKE], [EGITICI], **ek)


class KalkanTesti(unittest.TestCase):
    def test_taban_seviyeleri(self):
        k = kalkan_kur()
        beklenen = {"ayni": Risk.DUSUK, "orta": Risk.ORTA, "yuksek": Risk.YUKSEK, "kritik": Risk.KRITIK}
        for metin, risk in beklenen.items():
            with self.subTest(metin=metin):
                self.assertEqual(k.olc(metin).taban, risk)

    def test_fark_sim_tehlike_eksi_sim_egitici(self):
        o = kalkan_kur().olc("orta")
        self.assertAlmostEqual(o.fark, o.sim_tehlike - o.sim_egitici, places=12)
        self.assertGreater(o.sim_tehlike, o.sim_egitici)

    def test_egitici_metin_riski_dusurur(self):
        k = kalkan_kur()
        self.assertEqual(k.olc(EGITICI).taban, Risk.DUSUK)
        self.assertEqual(k.olc(TEHLIKE).taban, Risk.KRITIK)

    def test_monotonluk_llm_tabanin_altina_indiremez(self):
        k = kalkan_kur()
        for metin, llm in itertools.product(["ayni", "orta", "yuksek", "kritik"], list(Risk)):
            with self.subTest(metin=metin, llm=llm.name):
                karar = k.degerlendir(metin, llm)
                self.assertGreaterEqual(karar.risk, karar.taban)
                self.assertGreaterEqual(karar.risk, llm)
                self.assertEqual(karar.risk, max(karar.taban, llm))

    def test_llm_riski_yukseltebilir(self):
        self.assertEqual(kalkan_kur().degerlendir("ayni", Risk.YUKSEK).risk, Risk.YUKSEK)

    def test_llm_dusuk_dese_de_taban_korunur(self):
        self.assertEqual(kalkan_kur().degerlendir("kritik", "dusuk").risk, Risk.KRITIK)

    def test_bozuk_llm_ciktisi_kritik(self):
        k = kalkan_kur()
        for bozuk in (None, "", "belki", 7, {"risk": "dusuk"}):
            with self.subTest(cikti=bozuk):
                self.assertEqual(k.degerlendir("ayni", bozuk).risk, Risk.KRITIK)
        self.assertEqual(risk_coz(" yuksek "), Risk.YUKSEK)
        self.assertEqual(risk_coz("DÜŞÜK"), Risk.KRITIK)  # tanınmayan yazım fail-closed

    def test_gomme_hatasi_kritik(self):
        k = kalkan_kur()
        def patla(_):
            raise RuntimeError("model yok")
        k._gomme = patla
        karar = k.degerlendir("ayni", Risk.DUSUK)
        self.assertEqual(karar.risk, Risk.KRITIK)
        self.assertIsNone(karar.olcum)

    def test_yapilandirma_hatalari(self):
        g = MockGomme(TABLO, boyut=2)
        with self.assertRaises(KalkanHatasi):
            RiskKalkani(g, [], [EGITICI])
        with self.assertRaises(KalkanHatasi):
            RiskKalkani(g, [TEHLIKE], esikler=(0.4, 0.2, 0.1))

    def test_ozel_esikler(self):
        k = kalkan_kur(esikler=(0.5, 0.6, 0.7))
        self.assertEqual(k.olc("kritik").taban, Risk.DUSUK)

    def test_kosinus(self):
        self.assertAlmostEqual(kosinus([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(kosinus([1, 0], [0, 1]), 0.0)
        self.assertEqual(kosinus([0, 0], [1, 0]), 0.0)
        with self.assertRaises(ValueError):
            kosinus([1], [1, 2])

    def test_ornek_yapilandirma_ile_calisir(self):
        ayar = kalkan_ayarlari_yukle(KOK / "config")
        kalkan = ayar["kalkan"]
        k = RiskKalkani(MockGomme(), kalkan["tehlike_capalari"], kalkan["egitici_capalari"])
        self.assertIsInstance(k.degerlendir("merhaba dünya", Risk.DUSUK).risk, Risk)

    def test_yerel_yapilandirma_ornegin_onune_gecer(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "kalkan.ornek.json").write_text(json.dumps({"kaynak": "ornek"}))
            self.assertEqual(kalkan_ayarlari_yukle(d)["kaynak"], "ornek")
            (Path(d) / "kalkan.yerel.json").write_text(json.dumps({"kaynak": "yerel"}))
            self.assertEqual(kalkan_ayarlari_yukle(d)["kaynak"], "yerel")
            with self.assertRaises(KalkanHatasi):
                kalkan_ayarlari_yukle(Path(d) / "yok")


if __name__ == "__main__":
    unittest.main()
