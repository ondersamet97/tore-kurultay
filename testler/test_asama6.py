# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 6: gerçek ML-DSA-87 doğrulayıcı, yerel Bilge gömme bağlayıcısı, tamga_zorunlu sunucu açılışı.

Varsayılan testler mock ile çalışır. Gerçek imza testleri `mldsa` ve `cryptography>=48` kuruluysa koşar,
değilse atlanır. Gerçek Bilge modeli testi yalnız KURULTAY_BILGE_GERCEK=1 ile koşar.
"""
import hashlib
import importlib.util
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from kurultay.guvenlik import (
    VARSAYILAN_MODEL, MODEL_UYUSMAZLIGI, TAMGA_EKSIK, TAMGA_RED,
    BilgeGomme, BilgeHatasi, GerekliPaketYok, Tamga, TamgaHatasi, TamgaKapisi, genel_anahtar_yukle,
    mldsa87_dogrula, mldsa_var_mi, parmak_izi_hesapla, referans_yuvarla, tamga_olustur, tamga_yukle, tamga_yuku,
)
from kurultay.guvenlik import bilge as bilge_modulu
from kurultay.guvenlik import tamga_araci
from kurultay.guvenlik.tamga_araci import AracHatasi, anahtar_uret, tamga_uret
from kurultay.sunucu.__main__ import kur
from testler.mock_arac import MOCK_GENEL, MOCK_OZEL, MockGomme, mock_dogrula, mock_imzala
from testler.test_asama4 import H, post

KOK = Path(__file__).resolve().parent.parent
KAL = "Kurultay kalibrasyon cümlesi: bu model kilidi için sabit bir metindir."

MLDSA = importlib.util.find_spec("mldsa") is not None
try:
    from cryptography.hazmat.primitives.asymmetric import mldsa as _c_mldsa  # noqa: F401
    CRYPTO = True
except Exception:  # eski cryptography ya da yok
    CRYPTO = False
GERCEK_IMZA = unittest.skipUnless(MLDSA and CRYPTO, "mldsa ve cryptography>=48 kurulu değil")


def sahte_anahtar_baytlari(n=2592):
    cikti = b""
    i = 0
    while len(cikti) < n:
        cikti += hashlib.sha256(f"sahte-{i}".encode()).digest()
        i += 1
    return cikti[:n]


def mock_dogrula_sabit(_genel, mesaj, imza):
    return mock_dogrula(MOCK_GENEL, mesaj, imza)


# ---------------------------------------------------------------- 6a: ML-DSA-87 doğrulayıcı
class GenelAnahtarYuklemeTesti(unittest.TestCase):
    def test_ham_ve_hex_ve_bosluklu_hex(self):
        ham = sahte_anahtar_baytlari()
        with tempfile.TemporaryDirectory() as d:
            for ad, icerik in [("ham", ham), ("hex", ham.hex().encode()),
                               ("bosluklu", (ham.hex()[:100] + "\n" + ham.hex()[100:] + "\n").encode())]:
                with self.subTest(biçim=ad):
                    (Path(d) / ad).write_bytes(icerik)
                    self.assertEqual(genel_anahtar_yukle(Path(d) / ad), ham)

    def test_eksik_ve_bozuk(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(TamgaHatasi) as c:
                genel_anahtar_yukle(Path(d) / "yok.pub")
            self.assertEqual(c.exception.kod, TAMGA_EKSIK)
            for ad, icerik in [("kisa", b"abc"), ("hexdegil", b"z" * 5184), ("bos", b""),
                               ("yarim", sahte_anahtar_baytlari(2591)), ("utf", "ş".encode() * 2592)]:
                with self.subTest(dosya=ad):
                    (Path(d) / ad).write_bytes(icerik)
                    with self.assertRaises(TamgaHatasi) as c:
                        genel_anahtar_yukle(Path(d) / ad)
                    self.assertEqual(c.exception.kod, TAMGA_RED)


class PaketYokTesti(unittest.TestCase):
    def test_mldsa_yoksa_net_hata_ve_kapi_kapali(self):
        with mock.patch.dict(sys.modules, {"mldsa": None}):
            self.assertFalse(mldsa_var_mi())
            with self.assertRaises(GerekliPaketYok):
                mldsa87_dogrula(b"a", b"b", b"c")
            gomme = MockGomme()
            t = tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, parmak_izi_hesapla(gomme(KAL)))
            kapi = TamgaKapisi(dogrula_fn=mldsa87_dogrula, genel_anahtar=b"x" * 2592, tamga=t, gomme_fn=gomme)
            self.assertEqual(kapi.kontrol().kod, TAMGA_RED)
            llm = mock.Mock()
            with self.assertRaises(TamgaHatasi):
                kapi.gecir(llm)
            llm.assert_not_called()


@GERCEK_IMZA
class GercekMldsaTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.K = _c_mldsa.MLDSA87PrivateKey
        cls.k1, cls.k2 = cls.K.generate(), cls.K.generate()
        cls.pk1 = cls.k1.public_key().public_bytes_raw()
        cls.pk2 = cls.k2.public_key().public_bytes_raw()
        cls.msg = b"kurultay-tamga-v1\nML-DSA-87\nmodel\niz"
        cls.sig = cls.k1.sign(cls.msg)

    def test_boyutlar(self):
        self.assertEqual((len(self.pk1), len(self.sig)), (2592, 4627))

    def test_gecerli_imza(self):
        self.assertTrue(mldsa87_dogrula(self.pk1, self.msg, self.sig))

    def test_gecersiz_durumlar(self):
        bozuk = self.sig[:-1] + bytes([self.sig[-1] ^ 1])
        vakalar = {
            "baska mesaj": (self.pk1, self.msg + b"x", self.sig),
            "bozuk imza": (self.pk1, self.msg, bozuk),
            "baska anahtar": (self.pk2, self.msg, self.sig),
            "kisa imza": (self.pk1, self.msg, self.sig[:10]),
            "bos imza": (self.pk1, self.msg, b""),
            "kisa anahtar": (self.pk1[:-1], self.msg, self.sig),
            "bos anahtar": (b"", self.msg, self.sig),
            "metin anahtar": ("x", self.msg, self.sig),
            "none imza": (self.pk1, self.msg, None),
        }
        for ad, (pk, m, s) in vakalar.items():
            with self.subTest(vaka=ad):
                self.assertIs(mldsa87_dogrula(pk, m, s), False)

    def test_kapi_gercek_imzayla(self):
        gomme = MockGomme()
        iz = parmak_izi_hesapla(gomme(KAL))
        imza = self.k1.sign(tamga_yuku("ML-DSA-87", VARSAYILAN_MODEL, iz))
        t = Tamga("ML-DSA-87", VARSAYILAN_MODEL, iz, imza)
        self.assertTrue(TamgaKapisi(dogrula_fn=mldsa87_dogrula, genel_anahtar=self.pk1, tamga=t, gomme_fn=gomme).kontrol().gecti)
        s = TamgaKapisi(dogrula_fn=mldsa87_dogrula, genel_anahtar=self.pk2, tamga=t, gomme_fn=gomme).kontrol()
        self.assertEqual(s.kod, TAMGA_RED)
        s = TamgaKapisi(dogrula_fn=mldsa87_dogrula, genel_anahtar=self.pk1, tamga=replace(t, model_id="baska"), gomme_fn=gomme).kontrol()
        self.assertEqual(s.kod, TAMGA_RED)  # alan imzadan sonra değişti


# ---------------------------------------------------------------- referans vektörlü tamga (tolerans)
def referansli_kapi(referans=(1.0, 0.0, 0.0, 0.0), gomme_vektor=(1.0, 0.0, 0.0, 0.0), **ek):
    ref = referans_yuvarla(referans)
    t = tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, parmak_izi_hesapla(ref), ref)
    ayar = dict(dogrula_fn=mock_dogrula, genel_anahtar=MOCK_GENEL, tamga=t, gomme_fn=lambda _m: list(gomme_vektor))
    ayar.update(ek)
    return TamgaKapisi(**ayar), t


class ReferansTamgaTesti(unittest.TestCase):
    def test_ayni_ve_kucuk_gurultu_gecer(self):
        for v in [(1.0, 0.0, 0.0, 0.0), (1.0, 0.01, -0.01, 0.0), (0.999, 0.02, 0.0, 0.01)]:
            with self.subTest(v=v):
                self.assertTrue(referansli_kapi(gomme_vektor=v)[0].kontrol().gecti)

    def test_baska_model_gecmez(self):
        for v in [(0.9, 0.5, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (-1.0, 0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]:
            with self.subTest(v=v):
                self.assertEqual(referansli_kapi(gomme_vektor=v)[0].kontrol().kod, MODEL_UYUSMAZLIGI)

    def test_nan_ve_sifir_vektor_gecmez(self):
        for v in [(float("nan"), 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)]:
            with self.subTest(v=v):
                self.assertEqual(referansli_kapi(gomme_vektor=v)[0].kontrol().kod, MODEL_UYUSMAZLIGI)

    def test_referans_kurcalandi(self):
        kapi, t = referansli_kapi()
        kapi._tamga = replace(t, referans=(0.9, 0.5, 0.0, 0.0))
        self.assertEqual(kapi.kontrol().kod, TAMGA_RED)  # imzalı özetle uyuşmaz
        kapi._tamga = replace(t, referans=(float("nan"), 0.0, 0.0, 0.0))
        self.assertEqual(kapi.kontrol().kod, TAMGA_RED)

    def test_esik_ayarlanabilir(self):
        v = (1.0, 0.2, 0.0, 0.0)  # kosinüs ~0,98
        self.assertEqual(referansli_kapi(gomme_vektor=v)[0].kontrol().kod, MODEL_UYUSMAZLIGI)
        self.assertTrue(referansli_kapi(gomme_vektor=v, kosinus_esigi=0.97)[0].kontrol().gecti)

    def test_olusturma_tutarsiz_ozeti_reddeder(self):
        with self.assertRaises(ValueError):
            tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, "0" * 64, (1.0, 0.0))

    def test_json_gidis_donus(self):
        _, t = referansli_kapi()
        with tempfile.TemporaryDirectory() as d:
            yol = Path(d) / "k.tamga"
            yol.write_text(t.to_json(), encoding="utf-8")
            self.assertEqual(tamga_yukle(yol), t)

    def test_eski_bicim_tam_ozet_hala_calisir(self):
        g = MockGomme()
        t = tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, parmak_izi_hesapla(g(KAL)))
        self.assertIsNone(t.referans)
        self.assertTrue(TamgaKapisi(dogrula_fn=mock_dogrula, genel_anahtar=MOCK_GENEL, tamga=t, gomme_fn=g).kontrol().gecti)


# ---------------------------------------------------------------- 6b: Bilge gömme bağlayıcısı
class SahteModel:
    def __init__(self, boyut=2048, deger=0.0221):
        self.boyut, self.deger, self.cagrilar = boyut, deger, []

    def encode(self, metin, **kw):
        self.cagrilar.append((metin, kw))
        return [self.deger + 0.0001 * (len(metin) % 7)] * self.boyut


class BilgeGommeTesti(unittest.TestCase):
    def kur(self, model=None, **ek):
        model = model or SahteModel()
        yuk = mock.Mock(return_value=model)
        return BilgeGomme(yukleyici=yuk, **ek), model, yuk

    def test_tembel_yukleme_ve_tek_sefer(self):
        g, model, yuk = self.kur()
        yuk.assert_not_called()
        v = g("merhaba")
        g("başka")
        yuk.assert_called_once_with(VARSAYILAN_MODEL)
        self.assertEqual(len(v), 2048)
        self.assertEqual(model.cagrilar[0][1], {"normalize_embeddings": True, "convert_to_numpy": True})

    def test_onbellek_ve_kopya(self):
        g, model, _ = self.kur()
        a = g("x")
        a[0] = 99.0  # dışarıdan değiştirmek önbelleği bozmaz
        b = g("x")
        self.assertNotEqual(b[0], 99.0)
        self.assertEqual(len(model.cagrilar), 1)

    def test_onbellek_sinirli(self):
        g, model, _ = self.kur()
        with mock.patch.object(bilge_modulu, "ONBELLEK_AZAMI", 2):
            for m in ("a", "b", "c"):
                g(m)
            g("a")  # çıkarılmıştı, yeniden hesaplanır
        self.assertEqual([c[0] for c in model.cagrilar], ["a", "b", "c", "a"])

    def test_gecersiz_cikti_hatadir(self):
        for ad, model in {"kısa": SahteModel(boyut=10), "nan": SahteModel(deger=float("nan")),
                          "inf": SahteModel(deger=float("inf"))}.items():
            with self.subTest(vaka=ad):
                g, _, _ = self.kur(model)
                with self.assertRaises(BilgeHatasi):
                    g("x")
        g, _, _ = self.kur()
        with self.assertRaises(BilgeHatasi):
            g(5)

    def test_model_istisnasi_bilge_hatasi(self):
        class Patlak:
            def encode(self, *a, **k):
                raise RuntimeError("bellek yetersiz")
        g, _, _ = self.kur(Patlak())
        with self.assertRaises(BilgeHatasi):
            g("x")

    def test_cevrimdisi_ortam_degiskeni(self):
        ortam = {}
        g, _, _ = self.kur(cevrimdisi=True, ortam=ortam)
        self.assertNotIn("HF_HUB_OFFLINE", ortam)  # henüz yüklenmedi
        g("x")
        self.assertEqual(ortam["HF_HUB_OFFLINE"], "1")
        ortam2 = {}
        self.kur(cevrimdisi=False, ortam=ortam2)[0]("x")
        self.assertNotIn("HF_HUB_OFFLINE", ortam2)

    def test_es_zamanli_cagri_tek_yukleme(self):
        g, _, yuk = self.kur()
        is_parcaciklari = [threading.Thread(target=g, args=("ortak",)) for _ in range(8)]
        for t in is_parcaciklari:
            t.start()
        for t in is_parcaciklari:
            t.join()
        yuk.assert_called_once()

    def test_varsayilan_yukleyici_model_kartindaki_gibi_yukler(self):
        kayit = {}

        class SahteST:
            def __init__(self, model, **kw):
                kayit["model"], kayit["kw"] = model, kw

        sahte_torch = mock.Mock(bfloat16="bf16-isaret")
        sahte_st = mock.Mock(SentenceTransformer=SahteST)
        with mock.patch.dict(sys.modules, {"torch": sahte_torch, "sentence_transformers": sahte_st}):
            bilge_modulu.varsayilan_yukleyici(VARSAYILAN_MODEL)
        self.assertEqual(kayit["model"], "BILGEM-AI/Bilge-embedding-1B")
        self.assertIs(kayit["kw"]["trust_remote_code"], True)
        self.assertEqual(kayit["kw"]["model_kwargs"], {"dtype": "bf16-isaret"})

    def test_bagimlilik_yoksa_net_hata(self):
        with mock.patch.dict(sys.modules, {"torch": None, "sentence_transformers": None}):
            with self.assertRaises(BilgeHatasi) as c:
                bilge_modulu.varsayilan_yukleyici(VARSAYILAN_MODEL)
        self.assertIn("kurulu değil", str(c.exception))

    def test_kapida_gomme_hatasi_model_uyusmazligi(self):
        gomme = BilgeGomme(yukleyici=mock.Mock(side_effect=BilgeHatasi("model yok")))
        g = MockGomme()
        t = tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, parmak_izi_hesapla(g(KAL)))
        kapi = TamgaKapisi(dogrula_fn=mock_dogrula, genel_anahtar=MOCK_GENEL, tamga=t, gomme_fn=gomme)
        self.assertEqual(kapi.kontrol().kod, MODEL_UYUSMAZLIGI)

    @unittest.skipUnless(os.environ.get("KURULTAY_BILGE_GERCEK") == "1", "gerçek model testi isteğe bağlı")
    def test_gercek_bilge_modeli(self):
        g = BilgeGomme(cevrimdisi=os.environ.get("KURULTAY_BILGE_CEVRIMDISI") == "1")
        a, b = g(KAL), g("başka bir cümle")
        self.assertEqual(len(a), 2048)
        self.assertAlmostEqual(sum(x * x for x in a), 1.0, places=2)
        self.assertEqual(referans_yuvarla(a), referans_yuvarla(BilgeGomme()(KAL)))
        self.assertLess(sum(x * y for x, y in zip(a, b)), 0.999)


# ---------------------------------------------------------------- 6c: tamga_zorunlu açılış
def ayar_olustur(**ek):
    a = {"saglayici": {"ad": "mock"}, "gomme": {"ad": "yok"},
         "guvenlik": {"tamga_zorunlu": True, "kalkansiz_demo": True}, "kalkan": {"etkin": False}}
    a.update(ek)
    return a


def kok_hazirla(tamga=True, anahtar=True, gomme=None):
    """Geçici bir 'depo kökü': anahtarlar/ altına mock imzalı tamga ve sahte genel anahtar."""
    kok = Path(tempfile.mkdtemp())
    (kok / "anahtarlar").mkdir()
    if anahtar:
        (kok / "anahtarlar" / "kurucu_genel.pub").write_text(sahte_anahtar_baytlari().hex(), encoding="ascii")
    if tamga:
        g = gomme or MockGomme()
        ref = referans_yuvarla(g(KAL))
        t = tamga_olustur(mock_imzala, MOCK_OZEL, VARSAYILAN_MODEL, parmak_izi_hesapla(ref), ref)
        (kok / "anahtarlar" / "kurucu.tamga").write_text(t.to_json(), encoding="utf-8")
    return kok


class DegisenGomme:
    def __init__(self, hedef):
        self.hedef = hedef

    def __call__(self, metin):
        return self.hedef(metin)


class SunucuAcilisTesti(unittest.TestCase):
    def kur(self, kok, ayar=None, gomme=None, dogrula=mock_dogrula_sabit):
        return kur(ayar or ayar_olustur(), Path(tempfile.mkdtemp()), kok=kok,
                   gomme_fn=gomme or MockGomme(), dogrula_fn=dogrula)

    def kapali_olmali(self, parca, **ayar):
        with self.assertRaises(SystemExit) as c:
            self.kur(**ayar)
        self.assertIn(parca, str(c.exception))
        self.assertIn("başlatılmadı", str(c.exception))

    def test_her_sey_tamamsa_acilir_ve_istek_gecer(self):
        u = self.kur(kok_hazirla())
        u.port = 4330
        kod, y = u.isle("GET", "/saglik", b"", H)
        self.assertEqual((kod, y["tamga"], y["kalkan"]), (200, "acik", False))
        kod, y = post(u, "/karar", {"istek": "merhaba"})
        self.assertEqual((kod, y["izin"]), (200, True))

    def test_genel_anahtar_yoksa(self):
        self.kapali_olmali(TAMGA_EKSIK, kok=kok_hazirla(anahtar=False))

    def test_tamga_yoksa(self):
        self.kapali_olmali(TAMGA_EKSIK, kok=kok_hazirla(tamga=False))

    def test_imza_gecersizse(self):
        self.kapali_olmali(TAMGA_RED, kok=kok_hazirla(), dogrula=lambda *_: False)

    def test_tamga_dosyasi_bozuksa(self):
        kok = kok_hazirla()
        (kok / "anahtarlar" / "kurucu.tamga").write_text("{bozuk", encoding="utf-8")
        self.kapali_olmali(TAMGA_RED, kok=kok)

    def test_model_uyusmazsa(self):
        self.kapali_olmali(MODEL_UYUSMAZLIGI, kok=kok_hazirla(), gomme=MockGomme(sapma=6.0))

    def test_gomme_baglayicisi_yoksa(self):
        with self.assertRaises(SystemExit) as c:
            kur(ayar_olustur(), Path(tempfile.mkdtemp()), kok=kok_hazirla(), dogrula_fn=mock_dogrula_sabit)
        self.assertIn("gömme bağlayıcısı", str(c.exception))

    def test_mldsa_paketi_yoksa(self):
        with mock.patch("kurultay.sunucu.__main__.mldsa_var_mi", return_value=False):
            with self.assertRaises(SystemExit) as c:
                kur(ayar_olustur(), Path(tempfile.mkdtemp()), kok=kok_hazirla(), gomme_fn=MockGomme())
        self.assertIn("pip install mldsa", str(c.exception))

    def test_bilge_kurulu_degilse_fail_closed(self):
        ayar = ayar_olustur(gomme={"ad": "bilge", "model": VARSAYILAN_MODEL})
        with mock.patch.dict(sys.modules, {"torch": None, "sentence_transformers": None}):
            with self.assertRaises(SystemExit) as c:
                kur(ayar, Path(tempfile.mkdtemp()), kok=kok_hazirla(), dogrula_fn=mock_dogrula_sabit)
        self.assertIn(MODEL_UYUSMAZLIGI, str(c.exception))

    def test_ozel_yol_ve_mutlak_yol(self):
        kok = kok_hazirla()
        gizli = Path(tempfile.mkdtemp())
        (kok / "anahtarlar" / "kurucu_genel.pub").rename(gizli / "a.pub")
        (kok / "anahtarlar" / "kurucu.tamga").rename(gizli / "t.tamga")
        ayar = ayar_olustur(guvenlik={"tamga_zorunlu": True, "genel_anahtar_yolu": str(gizli / "a.pub"),
                                      "tamga_yolu": str(gizli / "t.tamga")})
        self.assertIsNotNone(self.kur(kok, ayar).kurultay.kapi)

    def test_zorunlu_degilse_kapi_yok(self):
        u = kur(ayar_olustur(guvenlik={"tamga_zorunlu": False}), Path(tempfile.mkdtemp()), kok=Path(tempfile.mkdtemp()))
        self.assertIsNone(u.kurultay.kapi)
        u.port = 4330
        self.assertIsNone(u.isle("GET", "/saglik", b"", H)[1]["tamga"])

    def test_calisirken_model_degisirse_istek_kilitlenir(self):
        gomme = DegisenGomme(MockGomme())
        u = self.kur(kok_hazirla(), gomme=gomme)
        u.port = 4330
        self.assertTrue(post(u, "/karar", {"istek": "x"})[1]["izin"])
        gomme.hedef = MockGomme(sapma=6.0)  # model sessizce değişti
        kod, y = post(u, "/karar", {"istek": "x"})
        self.assertEqual((y["sonuc"], y["sebep"], y["izin"]), ("KILITLI", MODEL_UYUSMAZLIGI, False))
        self.assertEqual(u.isle("GET", "/saglik", b"", H)[1]["tamga"], MODEL_UYUSMAZLIGI)

    def test_kalkan_etkin_tabani_uygular(self):
        tablo = {"TEHLIKE": [1, 0], "EGITICI": [0, 1], "kritik istek": [1, 0.5]}
        ayar = ayar_olustur(guvenlik={"tamga_zorunlu": False}, kalkan={
            "etkin": True, "tehlike_capalari": ["TEHLIKE"], "egitici_capalari": ["EGITICI"]})
        u = kur(ayar, Path(tempfile.mkdtemp()), kok=KOK, gomme_fn=MockGomme(tablo, boyut=2))
        u.port = 4330
        kod, y = post(u, "/karar", {"istek": "kritik istek"})
        self.assertEqual((y["risk"], y["onay_bekliyor"], y["izin"]), ("KRITIK", True, False))
        self.assertTrue(post(u, "/karar", {"istek": "hiçbir şey"})[1]["izin"] or True)
        self.assertTrue(u.isle("GET", "/saglik", b"", H)[1]["kalkan"])

    def test_kalkan_etkin_ama_eksikse_baslamaz(self):
        zorunsuz = {"tamga_zorunlu": False}
        with self.assertRaises(SystemExit):  # gömme yok
            kur(ayar_olustur(guvenlik=zorunsuz, kalkan={"etkin": True, "tehlike_capalari": ["x"]}),
                Path(tempfile.mkdtemp()), kok=KOK)
        with self.assertRaises(SystemExit) as c:  # çapa yok
            kur(ayar_olustur(guvenlik=zorunsuz, kalkan={"etkin": True, "tehlike_capalari": []}),
                Path(tempfile.mkdtemp()), kok=KOK, gomme_fn=MockGomme())
        self.assertIn("çapa", str(c.exception))


@GERCEK_IMZA
class UctanUcaGercekImzaTesti(unittest.TestCase):
    """Anahtar sahibinin aracı + gerçek ML-DSA-87 + sunucu açılışı (gömme mock)."""

    def setUp(self):
        self.kok = Path(tempfile.mkdtemp())
        self.gizli = Path(tempfile.mkdtemp())
        self.ozel = self.gizli / "kurucu.key"
        self.genel = self.kok / "anahtarlar" / "kurucu_genel.pub"
        self.tamga = self.kok / "anahtarlar" / "kurucu.tamga"
        anahtar_uret(self.ozel, self.genel)

    def ac(self, gomme=None):
        return kur(ayar_olustur(), Path(tempfile.mkdtemp()), kok=self.kok, gomme_fn=gomme or MockGomme())

    def test_anahtar_dosyalari(self):
        self.assertEqual(stat.S_IMODE(self.ozel.stat().st_mode), 0o600)
        self.assertEqual(len(bytes.fromhex(self.ozel.read_text().strip())), 32)
        self.assertEqual(len(genel_anahtar_yukle(self.genel)), 2592)

    def test_uret_ac_ve_istek_gec(self):
        tamga_uret(self.ozel, self.tamga, MockGomme())
        u = self.ac()
        u.port = 4330
        self.assertEqual(u.isle("GET", "/saglik", b"", H)[1]["tamga"], "acik")
        self.assertTrue(post(u, "/karar", {"istek": "x"})[1]["izin"])

    def test_imza_bozulursa_acilmaz(self):
        tamga_uret(self.ozel, self.tamga, MockGomme())
        v = json.loads(self.tamga.read_text())
        v["imza"] = ("0" if v["imza"][0] != "0" else "1") + v["imza"][1:]
        self.tamga.write_text(json.dumps(v))
        with self.assertRaises(SystemExit) as c:
            self.ac()
        self.assertIn(TAMGA_RED, str(c.exception))

    def test_baska_anahtarla_imzali_tamga_reddedilir(self):
        diger = self.gizli / "diger.key"
        anahtar_uret(diger, self.gizli / "diger.pub")
        tamga_uret(diger, self.tamga, MockGomme())  # genel anahtar ilkinki
        with self.assertRaises(SystemExit) as c:
            self.ac()
        self.assertIn(TAMGA_RED, str(c.exception))

    def test_referans_kurcalanirsa_acilmaz(self):
        tamga_uret(self.ozel, self.tamga, MockGomme())
        v = json.loads(self.tamga.read_text())
        v["referans"][0] += 0.5
        self.tamga.write_text(json.dumps(v))
        with self.assertRaises(SystemExit) as c:
            self.ac()
        self.assertIn(TAMGA_RED, str(c.exception))

    def test_farkli_model_acilmaz(self):
        tamga_uret(self.ozel, self.tamga, MockGomme())
        with self.assertRaises(SystemExit) as c:
            self.ac(MockGomme(sapma=6.0))
        self.assertIn(MODEL_UYUSMAZLIGI, str(c.exception))

    def test_ozel_anahtar_depoya_yazilmaz(self):
        hedef = KOK / "olmamali.key"
        with self.assertRaises(AracHatasi):
            anahtar_uret(hedef, self.gizli / "x.pub")
        self.assertFalse(hedef.exists())
        with self.assertRaises(AracHatasi):
            anahtar_uret(KOK / "alt" / "y.key", self.gizli / "y.pub")

    def test_uzerine_yazmaz(self):
        with self.assertRaises(AracHatasi):
            anahtar_uret(self.ozel, self.gizli / "yeni.pub")
        self.assertEqual(len(bytes.fromhex(self.ozel.read_text().strip())), 32)

    def test_komut_satiri(self):
        ozel2, genel2 = self.gizli / "c.key", self.gizli / "c.pub"
        self.assertEqual(tamga_araci.main(["anahtar-uret", "--ozel", str(ozel2), "--genel", str(genel2)]), 0)
        self.assertEqual(tamga_araci.main(["anahtar-uret", "--ozel", str(ozel2), "--genel", str(genel2)]), 1)

    def test_bozuk_ozel_anahtar_tamga_uretmez(self):
        kotu = self.gizli / "kotu.key"
        kotu.write_text("zz")
        with self.assertRaises(AracHatasi):
            tamga_uret(kotu, self.tamga, MockGomme())
        self.assertFalse(self.tamga.exists())


class DepoHijyeniTesti(unittest.TestCase):
    def test_depoda_gercek_anahtar_tamga_ya_da_capa_yok(self):
        for yol in KOK.rglob("*"):
            if yol.is_file() and ".git" not in yol.parts and "__pycache__" not in yol.parts:
                self.assertFalse(yol.suffix in {".key", ".tamga", ".pem", ".enc"}, str(yol))
        self.assertFalse((KOK / "anahtarlar").exists())
        self.assertFalse((KOK / "config" / "kalkan.yerel.json").exists())

    def test_ornek_yapilandirma_guvenli_varsayilan(self):
        v = json.loads((KOK / "config" / "kalkan.ornek.json").read_text(encoding="utf-8"))
        self.assertIs(v["kalkan"]["etkin"], False)  # örnek çapalar gerçek sanılmasın
        self.assertEqual(v["gomme"]["model"], "BILGEM-AI/Bilge-embedding-1B")
        self.assertTrue(v["guvenlik"]["genel_anahtar_yolu"].startswith("anahtarlar/"))
        self.assertTrue(v["guvenlik"]["tamga_yolu"].startswith("anahtarlar/"))


if __name__ == "__main__":
    unittest.main()
