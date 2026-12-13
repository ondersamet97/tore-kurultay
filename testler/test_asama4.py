# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aşama 4: sağlayıcılar, uzlaştırıcı, yerel sunucu, MCP köprüsü, launchd şablonu, uçtan uca."""
import http.client
import io
import json
import plistlib
import tempfile
import threading
import unittest
from pathlib import Path

from kurultay.cekirdek import Kurultay, Sonuc
from kurultay.guvenlik import kalkan_ayarlari_yukle
from kurultay.mcp import ARACLAR, McpKoprusu, YerelIstemci, dongu
from kurultay.saglayicilar import GrokSaglayici, MockSaglayici, OllamaSaglayici, SaglayiciHatasi, sec
from kurultay.sunucu import DurumKaydi, Uygulama, sunucu_olustur
from kurultay.sunucu.__main__ import kur
from kurultay.uzlastirici import Rapor, SahteSaat, Uzlastirici
from testler.mock_model import SenaryoModel

KOK = Path(__file__).resolve().parent.parent
JSON = {"Content-Type": "application/json"}


class SahteHttp:
    def __init__(self, yanit):
        self.yanit, self.cagrilar = yanit, []

    def __call__(self, url, basliklar, govde, zaman_asimi):
        self.cagrilar.append((url, basliklar, json.loads(govde), zaman_asimi))
        if isinstance(self.yanit, Exception):
            raise self.yanit
        return self.yanit


class SaglayiciTesti(unittest.TestCase):
    def test_mock_tum_roller_gecerli_json(self):
        s = MockSaglayici(k=2)
        for rol in ("yonlendir", "tanik", "koltuk:1", "sentez"):
            json.loads(s.uret(rol, "x"))
        with self.assertRaises(SaglayiciHatasi):
            s.uret("bilinmeyen", "x")

    def test_mock_ile_tam_akis(self):
        o = Kurultay(MockSaglayici(k=3), lambda i: "ok").calistir("x")
        self.assertEqual((o.sonuc, len(o.gorusler)), (Sonuc.YURUTULDU, 9))

    def test_grok_istegi_ve_yaniti(self):
        yanit = json.dumps({"choices": [{"message": {"content": '{"a": 1}'}}]}).encode()
        h = SahteHttp(yanit)
        g = GrokSaglayici("model-x", http_fn=h, ortam={"XAI_API_KEY": "sahte-anahtar"})
        self.assertEqual(g.uret("sentez", "merhaba"), '{"a": 1}')
        url, bas, govde, _ = h.cagrilar[0]
        self.assertEqual(url, "https://api.x.ai/v1/chat/completions")
        self.assertEqual(bas["Authorization"], "Bearer sahte-anahtar")
        self.assertEqual((govde["model"], govde["temperature"]), ("model-x", 0))
        self.assertEqual(govde["messages"][-1], {"role": "user", "content": "merhaba"})
        self.assertNotIn("sahte-anahtar", repr(g))

    def test_grok_anahtar_yoksa_hata_ve_cagri_yok(self):
        h = SahteHttp(b"{}")
        with self.assertRaises(SaglayiciHatasi):
            GrokSaglayici("m", http_fn=h, ortam={}).uret("r", "i")
        self.assertEqual(h.cagrilar, [])

    def test_grok_https_ve_model_zorunlu(self):
        with self.assertRaises(SaglayiciHatasi):
            GrokSaglayici("m", taban_url="http://api.x.ai/v1")
        with self.assertRaises(SaglayiciHatasi):
            GrokSaglayici("")

    def test_ollama_yalniz_yerel(self):
        for url in ("http://10.0.0.5:11434", "http://example.com", "http://localhost.evil.com"):
            with self.subTest(url=url):
                with self.assertRaises(SaglayiciHatasi):
                    OllamaSaglayici("m", taban_url=url)
        h = SahteHttp(json.dumps({"message": {"content": "{}"}}).encode())
        o = OllamaSaglayici("m", http_fn=h)
        self.assertEqual(o.uret("r", "i"), "{}")
        self.assertEqual(h.cagrilar[0][0], "http://127.0.0.1:11434/api/chat")
        self.assertIs(h.cagrilar[0][2]["stream"], False)

    def test_bozuk_yanit_ve_ag_hatasi(self):
        for yanit in (b"bozuk", b"{}", SaglayiciHatasi("ag")):
            with self.subTest(yanit=repr(yanit)):
                s = OllamaSaglayici("m", http_fn=SahteHttp(yanit))
                with self.assertRaises(SaglayiciHatasi):
                    s.uret("r", "i")

    def test_saglayici_hatasi_motorda_kritik_ret(self):
        s = OllamaSaglayici("m", http_fn=SahteHttp(SaglayiciHatasi("ag")))
        o = Kurultay(s, lambda i: "ok").calistir("x")
        self.assertEqual((o.sonuc, o.risk.name), (Sonuc.REDDEDILDI, "KRITIK"))

    def test_fabrika(self):
        self.assertIsInstance(sec({"ad": "mock"}), MockSaglayici)
        self.assertIsInstance(sec({"ad": "ollama", "model": "m"}), OllamaSaglayici)
        self.assertIsInstance(sec({"ad": "grok", "model": "m"}, ortam={}), GrokSaglayici)
        with self.assertRaises(SaglayiciHatasi):
            sec({"ad": "bilinmeyen"})


def R(ajan, anahtar, deger, zaman):
    return Rapor(ajan, anahtar, deger, zaman)


class UzlastiriciTesti(unittest.TestCase):
    def setUp(self):
        self.saat = SahteSaat(10_000.0)
        self.u = Uzlastirici(self.saat, ttl=1000.0, tolerans=60.0)

    def test_ayni_deger_kabul(self):
        s = self.u.uzlastir([R("a", "Port", "4330", 9900), R("b", " port ", "4330.", 9950)])
        self.assertEqual(list(s.kabul), ["port"])
        self.assertEqual(s.catismalar, {})

    def test_farkli_ajan_farkli_deger_catisma(self):
        s = self.u.uzlastir([R("a", "port", "4330", 9900), R("b", "port", "8080", 9950)])
        self.assertEqual(s.kabul, {})
        self.assertEqual([r.ajan for r in s.catismalar["port"]], ["a", "b"])

    def test_ajan_kendi_eskisini_gunceller(self):
        s = self.u.uzlastir([R("a", "port", "1", 9000), R("a", "port", "2", 9500)])
        self.assertEqual(s.kabul["port"].deger, "2")

    def test_guncelleme_catismayi_cozer(self):
        s = self.u.uzlastir([R("a", "port", "1", 9100), R("b", "port", "2", 9200), R("a", "port", "2", 9300)])
        self.assertEqual(s.kabul["port"].deger, "2")

    def test_duvar_saati_eski_ve_ileri_tarih(self):
        s = self.u.uzlastir([R("a", "x", "1", 8000), R("a", "y", "1", 10_030), R("a", "z", "1", 10_061)])
        self.assertEqual([r.anahtar for r in s.eskiler], ["x"])
        self.assertEqual([r.anahtar for r in s.gecersizler], ["z"])
        self.assertEqual(list(s.kabul), ["y"])

    def test_saat_ilerleyince_rapor_eskir(self):
        r = [R("a", "x", "1", 9990)]
        self.assertIn("x", self.u.uzlastir(r).kabul)
        self.saat.ilerlet(2000)
        self.assertEqual(len(self.u.uzlastir(r).eskiler), 1)

    def test_buyuk_kucuk_harf_turkce(self):
        s = self.u.uzlastir([R("a", "Durum", "IŞIK açık", 9900), R("b", "durum", "ışık AÇIK", 9910)])
        self.assertIn("durum", s.kabul)


class DurumKaydiTesti(unittest.TestCase):
    def test_kalici_ve_yeniden_acilir(self):
        with tempfile.TemporaryDirectory() as d:
            DurumKaydi(d, SahteSaat(5.0)).yaz(son_istek="a" * 900, durum="BITTI")
            v = DurumKaydi(d).oku()
            self.assertEqual((v["durum"], len(v["son_istek"]), v["zaman"]), ("BITTI", 500, 5.0))
            self.assertEqual(list(Path(d).glob(".nk-*")), [])  # geçici dosya kalmaz

    def test_bos_ve_bozuk_dosya(self):
        with tempfile.TemporaryDirectory() as d:
            k = DurumKaydi(d)
            self.assertIsNone(k.oku()["durum"])
            k.dosya.write_text("{bozuk", encoding="utf-8")
            self.assertTrue(k.oku()["bozuk"])
            self.assertNotIn("bozuk", k.yaz(durum="X"))  # yazım bozuğu onarır


ANAHTAR = "test-onay-anahtari-1234567890"
ONAY_H = {"X-Kurultay-Onay": ANAHTAR}


def uygulama_kur(model=None, dizin=None):
    model = model or MockSaglayici()
    dizin = dizin or tempfile.mkdtemp()
    u = Uygulama(Kurultay(model, lambda i: "ok"), DurumKaydi(dizin, SahteSaat()), Uzlastirici(SahteSaat(10_000.0)),
                  onay_anahtari=ANAHTAR)
    u.port = 4330
    return u


H = {"Host": "127.0.0.1:4330", "Content-Type": "application/json"}


def post(u, yol, veri, **ek):
    return u.isle("POST", yol, json.dumps(veri).encode(), {**H, **ek})


class UygulamaTesti(unittest.TestCase):
    def test_saglik_ve_nerede_kaldim(self):
        u = uygulama_kur()
        self.assertEqual(u.isle("GET", "/saglik", b"", H)[1]["durum"], "ok")
        self.assertIsNone(u.isle("GET", "/nerede_kaldim", b"", H)[1]["durum"])

    def test_karar_izin_ve_kayit(self):
        u = uygulama_kur()
        kod, y = post(u, "/karar", {"istek": "dosyayı oku"})
        self.assertEqual((kod, y["sonuc"], y["izin"]), (200, "YURUTULDU", True))
        n = u.isle("GET", "/nerede_kaldim", b"", H)[1]
        self.assertEqual((n["son_istek"], n["karar_sayisi"], n["oturum_id"]), ("dosyayı oku", 1, y["oturum_id"]))

    def test_onay_akisi(self):
        u = uygulama_kur(MockSaglayici(risk="YUKSEK"))
        kod, y = post(u, "/karar", {"istek": "sil"})
        self.assertEqual((y["izin"], y["onay_bekliyor"]), (False, True))
        for kotu in ({"oturum_id": y["oturum_id"], "onay": "true"}, {"oturum_id": y["oturum_id"], "onay": 1}, {"onay": True}):
            self.assertEqual(post(u, "/onay", kotu, **ONAY_H)[0], 400)
        self.assertEqual(post(u, "/onay", {"oturum_id": "yok", "onay": True}, **ONAY_H)[0], 404)
        kod, s = post(u, "/onay", {"oturum_id": y["oturum_id"], "onay": True}, **ONAY_H)
        self.assertEqual((kod, s["sonuc"], s["izin"]), (200, "YURUTULDU", True))
        self.assertEqual(post(u, "/onay", {"oturum_id": y["oturum_id"], "onay": True}, **ONAY_H)[0], 404)  # tek kullanımlık

    def test_onay_reddi(self):
        u = uygulama_kur(MockSaglayici(risk="KRITIK"))
        y = post(u, "/karar", {"istek": "x"})[1]
        s = post(u, "/onay", {"oturum_id": y["oturum_id"], "onay": False}, **ONAY_H)[1]
        self.assertEqual((s["sonuc"], s["izin"]), ("ONAY_REDDI", False))

    def test_girdi_dogrulama(self):
        u = uygulama_kur()
        for veri in ({}, {"istek": ""}, {"istek": "  "}, {"istek": 5}, {"istek": "x" * 8001}):
            with self.subTest(veri=str(veri)[:20]):
                self.assertEqual(post(u, "/karar", veri)[0], 400)
        self.assertEqual(u.isle("POST", "/karar", b"{bozuk", H)[0], 400)
        self.assertEqual(u.isle("POST", "/karar", b"[1]", H)[0], 400)
        self.assertEqual(u.isle("POST", "/karar", b"x" * 70_000, H)[0], 413)

    def test_json_icerik_turu_zorunlu(self):
        u = uygulama_kur()
        h = {"Host": "127.0.0.1:4330", "Content-Type": "text/plain"}
        self.assertEqual(u.isle("POST", "/karar", b'{"istek": "x"}', h)[0], 415)

    def test_host_ve_origin_korumasi(self):
        u = uygulama_kur()
        for host in ("evil.com", "127.0.0.1:9999", "127.0.0.1.evil.com:4330", None):
            with self.subTest(host=host):
                h = {"Content-Type": "application/json"}
                if host:
                    h["Host"] = host
                self.assertEqual(u.isle("GET", "/saglik", b"", h)[0], 403)
        self.assertEqual(post(u, "/karar", {"istek": "x"}, Origin="https://evil.com")[0], 403)
        self.assertEqual(post(u, "/karar", {"istek": "x"}, Origin="http://127.0.0.1:4330")[0], 200)

    def test_bilinmeyen_yol_ve_yontem(self):
        u = uygulama_kur()
        self.assertEqual(u.isle("GET", "/yok", b"", H)[0], 404)
        self.assertEqual(u.isle("POST", "/yok", b"{}", H)[0], 404)
        self.assertEqual(u.isle("DELETE", "/karar", b"", H)[0], 405)

    def test_ic_hata_ayrinti_sizdirmaz(self):
        def patla(_):
            raise RuntimeError("gizli ayrıntı")
        u = uygulama_kur()
        u.kurultay.calistir = patla
        kod, y = post(u, "/karar", {"istek": "x"})
        self.assertEqual((kod, y), (500, {"hata": "ic_hata"}))

    def test_uzlastir_ucu(self):
        u = uygulama_kur()
        r = [{"ajan": "a", "anahtar": "k", "deger": "1", "zaman": 9900}, {"ajan": "b", "anahtar": "k", "deger": "2", "zaman": 9910}]
        kod, y = post(u, "/uzlastir", {"raporlar": r})
        self.assertEqual((kod, list(y["catismalar"])), (200, ["k"]))
        for kotu in ({"raporlar": "x"}, {"raporlar": [{"ajan": "a"}]}, {"raporlar": [{**r[0], "zaman": True}]}):
            self.assertEqual(post(u, "/uzlastir", kotu)[0], 400)


class SunucuTesti(unittest.TestCase):
    def test_yalniz_127_0_0_1(self):
        for adres in ("0.0.0.0", "", "localhost", "192.168.1.5", "::"):
            with self.subTest(adres=adres):
                with self.assertRaises(ValueError):
                    sunucu_olustur(uygulama_kur(), adres, 0)

    def test_tamga_zorunlu_kapi_yoksa_baslamaz(self):
        ayar = kalkan_ayarlari_yukle(KOK / "config")
        ayar = {**ayar, "guvenlik": {"tamga_zorunlu": True}}
        with self.assertRaises(SystemExit):
            kur(ayar, Path(tempfile.mkdtemp()))

    def test_ornek_yapilandirma_ile_kurulur(self):
        u = kur(kalkan_ayarlari_yukle(KOK / "config"), Path(tempfile.mkdtemp()))
        self.assertEqual(post_ayri(u)[0], 200)


def post_ayri(u):
    u.port = 4330
    return post(u, "/karar", {"istek": "merhaba"})


class UctanUcaTesti(unittest.TestCase):
    """Gerçek 127.0.0.1 soketi + MCP köprüsü; dış ağ yok."""

    @classmethod
    def setUpClass(cls):
        cls.dizin = tempfile.mkdtemp()
        cls.uyg = uygulama_kur(MockSaglayici(risk="YUKSEK"), cls.dizin)
        cls.sunucu = sunucu_olustur(cls.uyg, "127.0.0.1", 0)
        cls.port = cls.sunucu.server_address[1]
        threading.Thread(target=cls.sunucu.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.sunucu.shutdown()
        cls.sunucu.server_close()

    def cagir(self, yontem, yol, veri=None, basliklar=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        b = {"Content-Type": "application/json", **(basliklar or {})}
        c.request(yontem, yol, None if veri is None else json.dumps(veri), b)
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def test_http_uctan_uca(self):
        self.assertEqual(self.cagir("GET", "/saglik")[1]["durum"], "ok")
        kod, y = self.cagir("POST", "/karar", {"istek": "x"})
        self.assertEqual((kod, y["onay_bekliyor"]), (200, True))
        kod, s = self.cagir("POST", "/onay", {"oturum_id": y["oturum_id"], "onay": True}, ONAY_H)
        self.assertEqual((kod, s["izin"]), (200, True))
        self.assertEqual(DurumKaydi(self.dizin).oku()["sonuc"], "YURUTULDU")

    def test_dns_rebinding_host_reddedilir(self):
        self.assertEqual(self.cagir("GET", "/saglik", basliklar={"Host": "evil.com"})[0], 403)

    def test_mcp_koprusu_gercek_sunucuya(self):
        kopru = McpKoprusu(YerelIstemci(f"http://127.0.0.1:{self.port}"))
        girdi = io.StringIO("\n".join(json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "kurultay_karar", "arguments": {"istek": "x"}}},
        ]) + "\n")
        cikti = io.StringIO()
        dongu(girdi, cikti, kopru)
        yanitlar = [json.loads(s) for s in cikti.getvalue().splitlines()]
        self.assertEqual([y["id"] for y in yanitlar], [1, 2])  # bildirime yanıt yok
        karar = json.loads(yanitlar[1]["result"]["content"][0]["text"])
        self.assertFalse(yanitlar[1]["result"]["isError"])
        self.assertTrue(karar["onay_bekliyor"] and not karar["izin"])
        # ajan MCP'den onay veremez: araç yok, bilinmeyen araç hatası
        onay = kopru.isle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "kurultay_onay", "arguments": {"oturum_id": karar["oturum_id"], "onay": True}}})
        self.assertEqual(onay["error"]["code"], -32602)
        # ve HTTP'den anahtarsız onay 403 alır; oturum hâlâ bekliyor
        self.assertEqual(self.cagir("POST", "/onay", {"oturum_id": karar["oturum_id"], "onay": True})[0], 403)
        self.assertEqual(self.cagir("POST", "/onay", {"oturum_id": karar["oturum_id"], "onay": True}, ONAY_H)[1]["izin"], True)


class SahteIstemci:
    def __init__(self, yanit=None, hata=None):
        self.yanit, self.hata, self.cagrilar = yanit or {}, hata, []

    def istek(self, yontem, yol, veri=None):
        self.cagrilar.append((yontem, yol, veri))
        if self.hata:
            raise self.hata
        return self.yanit


class McpTesti(unittest.TestCase):
    def test_initialize_surum_pazarligi(self):
        k = McpKoprusu(SahteIstemci())
        for istenen, beklenen in [("2025-03-26", "2025-03-26"), ("1999-01-01", "2024-11-05"), (None, "2024-11-05")]:
            y = k.isle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": istenen}})
            self.assertEqual(y["result"]["protocolVersion"], beklenen)
        self.assertEqual(y["result"]["serverInfo"]["name"], "kurultay")

    def test_arac_listesi(self):
        y = McpKoprusu(SahteIstemci()).isle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual([a["name"] for a in y["result"]["tools"]], [a["name"] for a in ARACLAR])
        self.assertEqual(len(ARACLAR), 2)
        self.assertNotIn("kurultay_onay", [a["name"] for a in ARACLAR])

    def test_gecersiz_mesajlar(self):
        k = McpKoprusu(SahteIstemci())
        self.assertEqual(k.isle([1])["error"]["code"], -32600)
        self.assertEqual(k.isle({"id": 1, "method": "ping"})["error"]["code"], -32600)
        self.assertEqual(k.isle({"jsonrpc": "2.0", "id": 1, "method": "yok"})["error"]["code"], -32601)
        self.assertEqual(k.isle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "yok"}})["error"]["code"], -32602)
        self.assertEqual(k.isle({"jsonrpc": "2.0", "id": 1, "method": "ping"})["result"], {})
        c = io.StringIO()
        dongu(io.StringIO("{bozuk\n\n"), c, k)
        self.assertEqual(json.loads(c.getvalue())["error"]["code"], -32700)

    def test_sunucu_yoksa_fail_closed(self):
        k = McpKoprusu(SahteIstemci(hata=ConnectionRefusedError()))
        y = k.isle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                    "params": {"name": "kurultay_karar", "arguments": {"istek": "x"}}})
        self.assertTrue(y["result"]["isError"])
        self.assertFalse(json.loads(y["result"]["content"][0]["text"])["izin"])

    def test_yol_eslemesi(self):
        s = SahteIstemci()
        k = McpKoprusu(s)
        k.isle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "kurultay_nerede_kaldim"}})
        k.isle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "kurultay_karar", "arguments": {"istek": "x"}}})
        self.assertEqual(s.cagrilar, [("GET", "/nerede_kaldim", None), ("POST", "/karar", {"istek": "x"})])

    def test_istemci_yalniz_yerel(self):
        for url in ("http://example.com:4330", "http://10.1.1.1:4330", "https://evil.com"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    YerelIstemci(url)
        YerelIstemci("http://127.0.0.1:4330")


class SablonTesti(unittest.TestCase):
    def test_launchd_sablonu_gecerli_ve_yuklenmez(self):
        yol = KOK / "config/launchd/dev.kurultay.yerel.plist.ornek"
        self.assertTrue(yol.name.endswith(".ornek"))
        p = plistlib.loads(yol.read_bytes())
        self.assertEqual(p["Label"], "dev.kurultay.yerel")
        self.assertEqual(p["ProgramArguments"][1:], ["-m", "kurultay.sunucu"])
        self.assertTrue(p["RunAtLoad"] and p["KeepAlive"])
        for d in p["ProgramArguments"][:1] + [p["WorkingDirectory"]]:
            self.assertIn("/MUTLAK/YOL/", d)
        self.assertFalse((KOK / "config/launchd").glob("*.plist") and list((KOK / "config/launchd").glob("*.plist")))

    def test_mcp_ornek_yapilandirmasi(self):
        v = json.loads((KOK / "config/claude_mcp.ornek.json").read_text(encoding="utf-8"))
        s = v["mcpServers"]["kurultay"]
        self.assertEqual(s["args"], ["-m", "kurultay.mcp"])
        self.assertEqual(s["env"]["KURULTAY_URL"], "http://127.0.0.1:4330")

    def test_ornek_config_saglayici_mock_ve_tamga_kapali_demo(self):
        v = kalkan_ayarlari_yukle(KOK / "config")
        self.assertEqual(v["saglayici"]["ad"], "mock")
        for deger in json.dumps(v).split('"'):
            self.assertNotRegex(deger, r"[0-9a-fA-F]{32,}")  # ham anahtar/özet gibi uzun hex yok


if __name__ == "__main__":
    unittest.main()
