# SPDX-License-Identifier: AGPL-3.0-or-later
"""Yerel karar kapısı: saf istek işleyici + 127.0.0.1'e bağlı HTTP sarmalayıcı.

Uç noktalar: GET /saglik, GET /nerede_kaldim, POST /karar, POST /onay, POST /uzlastir.
`izin: true` yalnız sonuç YURUTULDU ise döner; eylemi çağıran kendisi yapar, sunucu yapmaz.
`/onay` ajanın değil insanın kanalıdır: `X-Kurultay-Onay` başlığında, sunucu açılırken yalnız
operatörün terminaline yazılan tek seferlik anahtarı ister. Anahtar tanımlı değilse `/onay` kapalıdır.
Korumalar: yalnız döngü adresi, Host ve Origin denetimi, JSON zorunlu, gövde sınırı.
"""
from __future__ import annotations

import json
import math
import hmac
import secrets
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple

from kurultay import __version__
from kurultay.cekirdek import Durum, GecersizGecis, Kurultay, Oturum
from kurultay.cekirdek.durumlar import Sonuc
from kurultay.cekirdek.fsm import BAGLAM_TAM_AZAMI, ISTEK_AZAMI
from kurultay.uzlastirici import Rapor, Uzlastirici

VARSAYILAN_ADRES = "127.0.0.1"
VARSAYILAN_PORT = 4330
GOVDE_AZAMI = 65_536
BEKLEYEN_AZAMI = 100


def oturum_ozeti(oturum_id: str, o: Oturum) -> dict:
    return {
        "oturum_id": oturum_id,
        "durum": o.durum.value,
        "sonuc": o.sonuc.value if o.sonuc else None,
        "izin": o.sonuc is Sonuc.YURUTULDU,
        "onay_bekliyor": o.durum is Durum.ONAY_BEKLE,
        "sebep": o.sebep,
        "risk": o.risk.name,
        "k": o.k,
        "iz": [d.value for d in o.iz],
    }


class Uygulama:
    def __init__(self, kurultay: Kurultay, kayit, uzlastirici: Optional[Uzlastirici] = None,
                 onay_anahtari: Optional[str] = None):
        if onay_anahtari is not None and (not isinstance(onay_anahtari, str) or len(onay_anahtari) < 16):
            raise ValueError("onay_anahtari en az 16 karakterlik metin olmalı")
        self.kurultay, self.kayit = kurultay, kayit
        self._onay_anahtari = onay_anahtari  # bellekte kalır; dosyaya, günlüğe, yanıta yazılmaz
        self.uzlastirici = uzlastirici or Uzlastirici()
        self.port = VARSAYILAN_PORT
        self._bekleyen: "OrderedDict[str, Oturum]" = OrderedDict()

    # --- koruma ---
    def _izinli_host(self, host: Optional[str]) -> bool:
        return host in {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}

    def _izinli_origin(self, origin: Optional[str]) -> bool:
        return origin is None or origin in {f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"}

    def _onay_yetkili(self, gelen: Optional[str]) -> bool:
        """Anahtar tanımlı değilse ya da eşleşmezse onay kapalı (fail-closed)."""
        if not self._onay_anahtari or not isinstance(gelen, str):
            return False
        return hmac.compare_digest(gelen.encode("utf-8"), self._onay_anahtari.encode("utf-8"))

    # --- ana işleyici ---
    def isle(self, yontem: str, yol: str, govde: bytes = b"", basliklar: Optional[dict] = None) -> Tuple[int, dict]:
        b = {k.lower(): v for k, v in (basliklar or {}).items()}
        if not self._izinli_host(b.get("host")):
            return 403, {"hata": "host_reddedildi"}
        if not self._izinli_origin(b.get("origin")):
            return 403, {"hata": "origin_reddedildi"}
        if yontem == "GET":
            if yol == "/saglik":
                kapi = self.kurultay.kapi
                tamga = None
                if kapi is not None:
                    sonuc = kapi.kontrol()
                    tamga = "acik" if sonuc.gecti else sonuc.kod
                return 200, {"durum": "ok", "surum": __version__, "tamga": tamga,
                             "kalkan": self.kurultay.kalkan is not None,
                             "kilit": getattr(self.kurultay, "kilit", None)}
            if yol == "/nerede_kaldim":
                return 200, self.kayit.oku()
            return 404, {"hata": "yok"}
        if yontem != "POST" or yol not in ("/karar", "/onay", "/uzlastir"):
            return (405 if yontem not in ("GET", "POST") else 404), {"hata": "yok"}
        if yol == "/onay" and not self._onay_yetkili(b.get("x-kurultay-onay")):
            return 403, {"hata": "onay_yetkisiz"}
        if not str(b.get("content-type", "")).lower().startswith("application/json"):
            return 415, {"hata": "json_gerekli"}
        if len(govde) > GOVDE_AZAMI:
            return 413, {"hata": "govde_buyuk"}
        try:
            veri = json.loads(govde.decode("utf-8"))
            if not isinstance(veri, dict):
                raise ValueError
        except ValueError:
            return 400, {"hata": "gecersiz_json"}
        try:
            return getattr(self, "_" + yol[1:])(veri)
        except Exception:
            return 500, {"hata": "ic_hata"}  # ayrıntı sızdırılmaz

    def _karar(self, veri: dict) -> Tuple[int, dict]:
        istek = veri.get("istek")
        if not isinstance(istek, str) or not istek.strip() or len(istek) > ISTEK_AZAMI:
            return 400, {"hata": "istek_gecersiz"}
        baglam = veri.get("baglam")  # isteğe bağlı: eylemin geldiği belge/e-posta metni; kalkan bunu da ölçer
        if baglam is not None and (not isinstance(baglam, str) or len(baglam) > BAGLAM_TAM_AZAMI):
            return 400, {"hata": "baglam_gecersiz"}
        o = self.kurultay.calistir(istek, baglam)
        oid = secrets.token_hex(8)
        if o.durum is Durum.ONAY_BEKLE:
            self._bekleyen[oid] = o
            while len(self._bekleyen) > BEKLEYEN_AZAMI:
                self._bekleyen.popitem(last=False)
        self._kaydet(oid, o, istek)
        return 200, oturum_ozeti(oid, o)

    def _onay(self, veri: dict) -> Tuple[int, dict]:
        oid, onay = veri.get("oturum_id"), veri.get("onay")
        if not isinstance(oid, str) or not isinstance(onay, bool):
            return 400, {"hata": "oturum_id_ve_onay_gerekli"}
        o = self._bekleyen.pop(oid, None)
        if o is None:
            return 404, {"hata": "bekleyen_oturum_yok"}
        try:
            o.onay_ver(onay)
        except GecersizGecis:
            return 409, {"hata": "gecersiz_durum"}
        self._kaydet(oid, o, None)
        return 200, oturum_ozeti(oid, o)

    def _uzlastir(self, veri: dict) -> Tuple[int, dict]:
        liste = veri.get("raporlar")
        if not isinstance(liste, list) or len(liste) > 500:
            return 400, {"hata": "raporlar_gecersiz"}
        raporlar = []
        for r in liste:
            try:
                if not all(isinstance(r[a], str) for a in ("ajan", "anahtar", "deger")) \
                        or isinstance(r["zaman"], bool) or not isinstance(r["zaman"], (int, float)) \
                        or not math.isfinite(r["zaman"]):
                    raise TypeError
                raporlar.append(Rapor(r["ajan"], r["anahtar"], r["deger"], float(r["zaman"])))
            except (KeyError, TypeError):
                return 400, {"hata": "rapor_gecersiz"}
        s = self.uzlastirici.uzlastir(raporlar)
        d = lambda r: {"ajan": r.ajan, "anahtar": r.anahtar, "deger": r.deger, "zaman": r.zaman}  # noqa: E731
        return 200, {
            "kabul": {k: d(r) for k, r in s.kabul.items()},
            "catismalar": {k: [d(r) for r in rs] for k, rs in s.catismalar.items()},
            "eskiler": [d(r) for r in s.eskiler],
            "gecersizler": [d(r) for r in s.gecersizler],
        }

    def _kaydet(self, oid: str, o: Oturum, istek: Optional[str]) -> None:
        alan = {"oturum_id": oid, "durum": o.durum.value, "risk": o.risk.name,
                "sonuc": o.sonuc.value if o.sonuc else None}
        if istek is not None:
            alan["son_istek"] = istek
            alan["karar_sayisi"] = self.kayit.oku().get("karar_sayisi", 0) + 1
        self.kayit.yaz(**alan)


def sunucu_olustur(uygulama: Uygulama, adres: str = VARSAYILAN_ADRES, port: int = VARSAYILAN_PORT) -> ThreadingHTTPServer:
    """Yalnız 127.0.0.1'e bağlanır; başka adres ValueError verir."""
    if adres != VARSAYILAN_ADRES:
        raise ValueError("sunucu yalnız 127.0.0.1 adresine bağlanabilir")

    class Isleyici(BaseHTTPRequestHandler):
        def _calistir(self, yontem: str):
            try:
                uzunluk = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                uzunluk = -1
            if uzunluk < 0 or uzunluk > GOVDE_AZAMI:
                kod, yanit = (413, {"hata": "govde_buyuk"})
            else:
                govde = self.rfile.read(uzunluk) if uzunluk else b""
                kod, yanit = uygulama.isle(yontem, self.path, govde, dict(self.headers))
            veri = json.dumps(yanit, ensure_ascii=False).encode("utf-8")
            self.send_response(kod)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(veri)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(veri)

        def do_GET(self):
            self._calistir("GET")

        def do_POST(self):
            self._calistir("POST")

        def log_message(self, *a):  # istek içeriği günlüğe yazılmaz
            pass

    sunucu = ThreadingHTTPServer((adres, port), Isleyici)
    uygulama.port = sunucu.server_address[1]
    return sunucu
