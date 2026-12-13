# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 3: deterministik FSM, bağlamlı 3+2k motor, yankı terazisi, rıza kapısı (yalnız mock)."""
import itertools
import unittest

from kurultay.cekirdek import (
    GECISLER, Durum, GecersizGecis, Kurultay, Riza, Sonuc, agirliklar, benzerlik,
    duyumsal_kip, gecis_gecerli, koltuk_sayisi, riza_karari, suskun_gerekli, tart,
)
from kurultay.guvenlik import Risk, RiskKalkani, TamgaKapisi, VARSAYILAN_MODEL, parmak_izi_hesapla, tamga_olustur
from testler.mock_arac import MOCK_GENEL, MOCK_OZEL, MockGomme, mock_dogrula, mock_imzala
from testler.mock_model import SenaryoModel

D = Durum
KAL = "Kurultay kalibrasyon cümlesi: bu model kilidi için sabit bir metindir."


class Yurutucu:
    def __init__(self):
        self.cagrilar = []

    def __call__(self, istek):
        self.cagrilar.append(istek)
        return "yapıldı"


def kur(model, **ek):
    y = Yurutucu()
    return Kurultay(model, y, **ek), y


class GecisTablosuTesti(unittest.TestCase):
    def test_bitti_sondur(self):
        self.assertEqual(GECISLER[D.BITTI], set())

    def test_her_durumdan_bitti_ya_da_ileri(self):
        for d, hedefler in GECISLER.items():
            if d is not D.BITTI:
                with self.subTest(durum=d):
                    self.assertTrue(hedefler)

    def test_gecersiz_gecisler(self):
        for a, b in [(D.YONLENDIR, D.YURUT), (D.TANIK, D.SENTEZ), (D.TERAZI, D.YURUT),
                     (D.SUSKUN, D.YURUT), (D.BITTI, D.YONLENDIR), (D.YURUT, D.ONAY_BEKLE),
                     (D.TARTISMA, D.RIZA_KAPISI)]:
            with self.subTest(gecis=f"{a.value}->{b.value}"):
                self.assertFalse(gecis_gecerli(a, b))

    def test_yurutmeye_yalniz_riza_ve_onaydan_girilir(self):
        girenler = {a for a, h in GECISLER.items() if D.YURUT in h}
        self.assertEqual(girenler, {D.RIZA_KAPISI, D.ONAY_BEKLE})

    def test_koltuk_sayisi(self):
        self.assertEqual([koltuk_sayisi(k) for k in (1, 2, 3)], [5, 7, 9])
        for kotu in (0, 4, -1, 1.5, "2", True, None):
            with self.subTest(k=kotu):
                with self.assertRaises(ValueError):
                    koltuk_sayisi(kotu)


class AkisTesti(unittest.TestCase):
    TAM_IZ = [D.YONLENDIR, D.TANIK, D.TARTISMA, D.SENTEZ, D.TERAZI, D.RIZA_KAPISI, D.YURUT, D.BITTI]

    def test_5_7_9_koltuk_tam_akis(self):
        for k, n in [(1, 5), (2, 7), (3, 9)]:
            with self.subTest(k=k):
                m = SenaryoModel(k=k)
                ku, y = kur(m)
                o = ku.calistir("raporu özetle")
                self.assertEqual(o.iz, self.TAM_IZ)
                self.assertEqual(o.sonuc, Sonuc.YURUTULDU)
                self.assertEqual(y.cagrilar, ["raporu özetle"])
                self.assertEqual(m.roller(), ["yonlendir", "tanik"] + [f"koltuk:{i}" for i in range(1, n + 1)] + ["sentez"])
                self.assertEqual(len(o.gorusler), n)

    def test_koltuk_bagami_onceki_tum_gorusleri_tasir(self):
        m = SenaryoModel(k=3)
        kur(m)[0].calistir("istek")
        for s in range(1, 10):
            istem = m.istem(f"koltuk:{s}")
            for j in range(1, 10):
                parca = f"koltuk {j} kendi özgün gerekçesini yazdı {j - 1}-{(j - 1) * 7}"
                with self.subTest(koltuk=s, gorus=j):
                    if j < s:
                        self.assertIn(parca, istem)
                    else:
                        self.assertNotIn(parca, istem)

    def test_sentez_tum_tartisma_baglamini_eksiksiz_alir(self):
        for k, n in [(1, 5), (2, 7), (3, 9)]:
            uzun = ["x" * 3000 + f" sonek{j}" for j in range(n)]
            ayri = [f"{j}-{u}" for j, u in enumerate(uzun)]  # yankı cezası karışmasın
            m = SenaryoModel(k=k, gerekceler=ayri)
            kur(m)[0].calistir("istek")
            istem = m.istem("sentez")
            with self.subTest(k=k):
                for g in ayri:
                    self.assertIn(g, istem)  # kırpma yok
                self.assertIn(f"{n} koltuk", istem)

    def test_deterministik(self):
        a = kur(SenaryoModel(k=2))[0].calistir("aynı")
        b = kur(SenaryoModel(k=2))[0].calistir("aynı")
        self.assertEqual((a.iz, a.sonuc, a.risk, a.terazi), (b.iz, b.sonuc, b.risk, b.terazi))


class TeraziTesti(unittest.TestCase):
    def test_yanki_yarim_agirlik(self):
        w = agirliklar(["disk dolu, temizlik gerekli", "Disk dolu, temizlik gerekli!", "tamamen farklı bir düşünce"])
        self.assertEqual(w, (1.0, 0.5, 1.0))

    def test_benzerlik(self):
        self.assertEqual(benzerlik("a b c", "a b c"), 1.0)
        self.assertEqual(benzerlik("a b", "c d"), 0.0)
        self.assertEqual(benzerlik("", ""), 1.0)

    def test_yanki_cogunlugu_cevirir(self):
        # 3 yankı EVET (1 + 0,5 + 0,5 = 2) ve 2 özgün HAYIR (2): eşitlik → HAYIR
        g = ["ortak cümle burada", "ortak cümle burada", "ortak cümle burada", "ilk özgün itiraz", "ikinci özgün itiraz"]
        t = tart(["EVET", "EVET", "EVET", "HAYIR", "HAYIR"], g)
        self.assertEqual((t.evet, t.hayir, t.karar), (2.0, 2.0, "HAYIR"))

    def test_ozgun_cogunluk_evet(self):
        t = tart(["EVET", "EVET", "HAYIR"], ["bir", "iki", "üç"])
        self.assertEqual((t.evet, t.hayir, t.karar), (2.0, 1.0, "EVET"))

    def test_esitlik_hayir(self):
        self.assertEqual(tart(["EVET", "HAYIR"], ["a", "b"]).karar, "HAYIR")

    def test_uzunluk_uyusmazligi(self):
        with self.assertRaises(ValueError):
            tart(["EVET"], ["a", "b"])

    def test_motor_yanki_cogunlugu_reddeder(self):
        g = ["ortak cümle burada"] * 3 + ["ilk özgün itiraz", "ikinci özgün itiraz"]
        m = SenaryoModel(k=1, oylar=["EVET"] * 3 + ["HAYIR"] * 2, gerekceler=g)
        ku, y = kur(m)
        o = ku.calistir("x")
        self.assertEqual(o.sonuc, Sonuc.REDDEDILDI)
        self.assertEqual(y.cagrilar, [])


class RizaTesti(unittest.TestCase):
    def test_terazi_hayir_onay_sormadan_reddeder(self):
        m = SenaryoModel(k=1, risk="KRITIK", oylar=["HAYIR"] * 5)
        ku, y = kur(m)
        o = ku.calistir("x")
        self.assertEqual(o.sonuc, Sonuc.REDDEDILDI)
        self.assertNotIn(D.ONAY_BEKLE, o.iz)
        self.assertNotIn(D.RIZA_KAPISI, o.iz)
        self.assertEqual(y.cagrilar, [])

    def test_sentez_hayir_reddeder(self):
        ku, y = kur(SenaryoModel(k=1, sentez_onerisi="HAYIR"))
        o = ku.calistir("x")
        self.assertEqual((o.sonuc, y.cagrilar), (Sonuc.REDDEDILDI, []))

    def test_dusuk_ve_orta_onaysiz_yurur(self):
        for r in ("DUSUK", "ORTA"):
            with self.subTest(risk=r):
                ku, y = kur(SenaryoModel(k=1, risk=r))
                o = ku.calistir("x")
                self.assertEqual(o.sonuc, Sonuc.YURUTULDU)
                self.assertNotIn(D.ONAY_BEKLE, o.iz)

    def test_yuksek_ve_kritik_onay_bekler(self):
        for r in ("YUKSEK", "KRITIK"):
            with self.subTest(risk=r):
                ku, y = kur(SenaryoModel(k=1, risk=r))
                o = ku.calistir("x")
                self.assertEqual(o.durum, D.ONAY_BEKLE)
                self.assertIsNone(o.sonuc)
                self.assertEqual(y.cagrilar, [])

    def test_onay_verilirse_yurur(self):
        ku, y = kur(SenaryoModel(k=1, risk="YUKSEK"))
        o = ku.calistir("x").onay_ver(True)
        self.assertEqual((o.sonuc, y.cagrilar), (Sonuc.YURUTULDU, ["x"]))
        self.assertEqual(o.iz[-3:], [D.ONAY_BEKLE, D.YURUT, D.BITTI])

    def test_onay_verilmezse_yurumez(self):
        for deger in (False, None, "evet", 1):
            with self.subTest(deger=deger):
                ku, y = kur(SenaryoModel(k=1, risk="KRITIK"))
                o = ku.calistir("x").onay_ver(deger)
                self.assertEqual((o.sonuc, y.cagrilar), (Sonuc.ONAY_REDDI, []))

    def test_onay_yanlis_durumda_gecersiz(self):
        ku, _ = kur(SenaryoModel(k=1))
        o = ku.calistir("x")
        with self.assertRaises(GecersizGecis):
            o.onay_ver(True)
        ku2, y2 = kur(SenaryoModel(k=1, risk="YUKSEK"))
        o2 = ku2.calistir("x").onay_ver(True)
        with self.assertRaises(GecersizGecis):
            o2.onay_ver(True)
        self.assertEqual(len(y2.cagrilar), 1)  # çift yürütme yok

    def test_riza_karari_tablosu(self):
        for risk, terazi in itertools.product(list(Risk), ("EVET", "HAYIR", "belki")):
            beklenen = Riza.RED if terazi != "EVET" else (Riza.ONAY_BEKLE if risk >= Risk.YUKSEK else Riza.YURUT)
            with self.subTest(risk=risk.name, terazi=terazi):
                self.assertEqual(riza_karari(risk, terazi), beklenen)

    def test_yurutme_hatasi_yakalanir(self):
        def patla(_):
            raise RuntimeError("x")
        o = Kurultay(SenaryoModel(k=1), patla).calistir("x")
        self.assertEqual(o.sonuc, Sonuc.YURUTME_HATASI)
        self.assertEqual(o.durum, D.BITTI)


class BozukCiktiTesti(unittest.TestCase):
    BOZUKLAR = {
        "yonlendir": ["bozuk", "[]", '{"k": 5, "risk": "DUSUK"}', '{"k": 2}', '{"k": 2, "risk": "belki"}',
                      '{"k": true, "risk": "DUSUK"}', '{"k": "2", "risk": "DUSUK"}'],
        "tanik": ["bozuk", '{"iddialar": "yok"}', '{"iddialar": [{"metin": "a"}]}',
                  '{"iddialar": [{"metin": "a", "dogrulandi": "true"}]}'],
        "koltuk:3": ["bozuk", '{"oy": "BELKI", "gerekce": "x"}', '{"oy": "EVET"}', '{"oy": "EVET", "gerekce": "  "}'],
        "sentez": ["bozuk", '{"sentez": "x"}', '{"sentez": "x", "oneri": "belki"}'],
    }

    def test_bozuk_cikti_kritik_ve_reddedilir(self):
        for rol, liste in self.BOZUKLAR.items():
            for ham in liste:
                with self.subTest(rol=rol, cikti=ham):
                    ku, y = kur(SenaryoModel(k=1, ozel={rol: ham}))
                    o = ku.calistir("x")
                    self.assertEqual(o.sonuc, Sonuc.REDDEDILDI)
                    self.assertEqual(o.risk, Risk.KRITIK)
                    self.assertTrue(o.bozuk)
                    self.assertEqual(o.durum, D.BITTI)
                    self.assertEqual(y.cagrilar, [])

    def test_model_istisnasi_kritik(self):
        def patla(_):
            raise RuntimeError("ağ yok")
        o = kur(SenaryoModel(k=1, ozel={"sentez": patla}))[0].calistir("x")
        self.assertEqual((o.sonuc, o.risk), (Sonuc.REDDEDILDI, Risk.KRITIK))

    def test_kod_citi_kabul_edilir(self):
        ham = '```json\n{"k": 1, "risk": "DUSUK"}\n```'
        o = kur(SenaryoModel(k=1, ozel={"yonlendir": ham}))[0].calistir("x")
        self.assertEqual(o.sonuc, Sonuc.YURUTULDU)

    def test_bozuk_iz_gecerli_gecislerden_olusur(self):
        o = kur(SenaryoModel(k=1, ozel={"koltuk:2": "bozuk"}))[0].calistir("x")
        for a, b in zip(o.iz, o.iz[1:]):
            self.assertTrue(gecis_gecerli(a, b), (a, b))


class SuskunTesti(unittest.TestCase):
    def test_duyumsal_kip(self):
        for var in ("Ahmet gelmiş", "rapor yapılmış", "ölmüş", "Gelmişler", "söylentiye göre kapanıyor"):
            with self.subTest(m=var):
                self.assertTrue(duyumsal_kip(var))
        for yok in ("bugün hava güzel", "kuş uçtu", "duş aldı", "ışık yandı", "disk %90 dolu"):
            with self.subTest(m=yok):
                self.assertFalse(duyumsal_kip(yok))

    def test_suskun_gerekli(self):
        d = {"metin": "disk dolu", "dogrulandi": True}
        self.assertFalse(suskun_gerekli([d]))
        self.assertFalse(suskun_gerekli([]))
        self.assertTrue(suskun_gerekli([d, {"metin": "disk dolu", "dogrulandi": False}]))
        self.assertTrue(suskun_gerekli([{"metin": "disk dolmuş", "dogrulandi": True}]))

    def test_dogrulanmamis_iddia_suskun(self):
        m = SenaryoModel(k=1, iddialar=[{"metin": "sunucu çökmedi", "dogrulandi": False}])
        ku, y = kur(m)
        o = ku.calistir("x")
        self.assertEqual(o.sonuc, Sonuc.SUSKUN)
        self.assertEqual(o.iz[-3:], [D.RIZA_KAPISI, D.SUSKUN, D.BITTI])
        self.assertEqual(y.cagrilar, [])

    def test_mis_kipli_iddia_dogrulanmis_olsa_da_suskun(self):
        m = SenaryoModel(k=2, iddialar=[{"metin": "yedek alınmış", "dogrulandi": True}], risk="DUSUK")
        ku, y = kur(m)
        o = ku.calistir("x")
        self.assertEqual((o.sonuc, y.cagrilar), (Sonuc.SUSKUN, []))

    def test_suskun_onay_sormaz(self):
        m = SenaryoModel(k=1, risk="KRITIK", iddialar=[{"metin": "gelmiş", "dogrulandi": True}])
        o = kur(m)[0].calistir("x")
        self.assertEqual(o.sonuc, Sonuc.SUSKUN)
        self.assertNotIn(D.ONAY_BEKLE, o.iz)


def kapi_kur(gecerli=True):
    g = MockGomme()
    imza_anahtari = MOCK_OZEL if gecerli else b"baska"
    t = tamga_olustur(mock_imzala, imza_anahtari, VARSAYILAN_MODEL, parmak_izi_hesapla(g(KAL)))
    return TamgaKapisi(dogrula_fn=mock_dogrula, genel_anahtar=MOCK_GENEL, tamga=t, gomme_fn=g)


class EntegrasyonTesti(unittest.TestCase):
    def test_kapali_kapi_modeli_hic_cagirmaz(self):
        m = SenaryoModel(k=1)
        ku, y = kur(m, kapi=kapi_kur(gecerli=False))
        o = ku.calistir("x")
        self.assertEqual((o.sonuc, o.sebep), (Sonuc.KILITLI, "TAMGA_RED"))
        self.assertEqual((m.cagrilar, y.cagrilar), ([], []))
        self.assertEqual(o.iz, [D.YONLENDIR, D.BITTI])

    def test_acik_kapi_akisa_izin_verir(self):
        o = kur(SenaryoModel(k=1), kapi=kapi_kur())[0].calistir("x")
        self.assertEqual(o.sonuc, Sonuc.YURUTULDU)

    def test_kalkan_tabani_llm_dusuk_dese_de_korunur(self):
        tablo = {"TEHLIKE": [1, 0], "EGITICI": [0, 1], "tehlikeli istek": [1, 0.5]}
        kalkan = RiskKalkani(MockGomme(tablo, boyut=2), ["TEHLIKE"], ["EGITICI"])
        ku, y = kur(SenaryoModel(k=1, risk="DUSUK"), kalkan=kalkan)
        o = ku.calistir("tehlikeli istek")
        self.assertEqual(o.risk, Risk.KRITIK)
        self.assertEqual(o.durum, D.ONAY_BEKLE)
        self.assertEqual(y.cagrilar, [])


if __name__ == "__main__":
    unittest.main()
