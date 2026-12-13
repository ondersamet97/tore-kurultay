# SPDX-License-Identifier: AGPL-3.0-or-later
"""Deterministik FSM: YONLENDIR → TANIK → TARTISMA (3+2k) → SENTEZ → TERAZI → RIZA_KAPISI → ... → BITTI.

Dil modelleri yalnız metin üretir (model_fn(rol, istem) -> JSON metni). Yürütme kararı
bu dosyadaki kurallardan çıkar. Bozuk ya da ayrıştırılamayan çıktı KRITIK sayılır ve
hiçbir şey yürütülmez.
"""
from __future__ import annotations

import json
from typing import Callable, List, Optional

from kurultay.guvenlik import Risk, RiskKalkani, TamgaKapisi

from .durumlar import Durum, GecersizGecis, Sonuc, gecis_gecerli, koltuk_sayisi
from .riza import Riza, riza_karari
from .suskun import duyumsal_kip, suskun_gerekli
from .terazi import TeraziSonucu, tart

ModelFn = Callable[[str, str], str]
OYLAR = ("EVET", "HAYIR")


class BozukCikti(Exception):
    pass


def json_coz(metin: object) -> dict:
    if not isinstance(metin, str):
        raise BozukCikti("çıktı metin değil")
    m = metin.strip()
    if m.startswith("```"):
        m = m.strip("`")
        m = m[4:] if m.lower().startswith("json") else m
    try:
        veri = json.loads(m.strip())
    except ValueError:
        raise BozukCikti("JSON ayrıştırılamadı") from None
    if not isinstance(veri, dict):
        raise BozukCikti("JSON nesnesi bekleniyordu")
    return veri


def _oy(veri: dict, alan: str) -> str:
    if veri.get(alan) not in OYLAR:
        raise BozukCikti(f"{alan} EVET ya da HAYIR olmalı")
    return veri[alan]


def _metin(veri: dict, alan: str) -> str:
    d = veri.get(alan)
    if not isinstance(d, str) or not d.strip():
        raise BozukCikti(f"{alan} boş olmayan metin olmalı")
    return d


BAGLAM_AZAMI = 4000  # modellere giden bağlam uzunluğu
BAGLAM_TAM_AZAMI = 50_000  # kalkanın ölçtüğü bağlam uzunluğu (HTTP gövde sınırının altında)
ISTEK_AZAMI = 8_000  # HTTP katmanıyla aynı sınır


class Oturum:
    def __init__(self, kurultay: "Kurultay", istek: str, baglam: Optional[str] = None):
        self._ku = kurultay
        self.istek = istek
        self.baglam_tam = baglam if isinstance(baglam, str) and baglam.strip() else None  # kalkan HEPSİNİ ölçer
        self.baglam = self.baglam_tam[:BAGLAM_AZAMI] if self.baglam_tam else None
        self.durum = Durum.YONLENDIR
        self.iz: List[Durum] = [Durum.YONLENDIR]
        self.sonuc: Optional[Sonuc] = None
        self.sebep = ""
        self.risk = Risk.DUSUK
        self.bozuk = False
        self.k: Optional[int] = None
        self.iddialar: list = []
        self.oylar: List[str] = []
        self.gorusler: List[str] = []
        self.sentez: Optional[str] = None
        self.sentez_onerisi: Optional[str] = None
        self.terazi: Optional[TeraziSonucu] = None
        self.yurutme_cikti = None

    # --- durum makinesi ---
    def _git(self, yeni: Durum) -> None:
        if not gecis_gecerli(self.durum, yeni):
            raise GecersizGecis(f"{self.durum.value} → {yeni.value}")
        self.durum = yeni
        self.iz.append(yeni)

    def _bitir(self, sonuc: Sonuc, sebep: str = "") -> None:
        self._git(Durum.BITTI)
        self.sonuc, self.sebep = sonuc, sebep

    def _bozuk(self, sebep: str) -> None:
        self.bozuk = True
        self.risk = Risk.KRITIK
        self._bitir(Sonuc.REDDEDILDI, f"bozuk_cikti: {sebep}")

    def _baglam(self) -> str:
        """İsteğin geldiği kaynak (örn. ajanın okuduğu belge). Modeller görür; kalkan yalnız isteği ölçer."""
        return f"Kaynak bağlam: {self.baglam}\n" if self.baglam else ""

    @property
    def bitti(self) -> bool:
        return self.durum is Durum.BITTI

    def _sor(self, rol: str, istem: str) -> str:
        try:
            return self._ku.model_fn(rol, istem)
        except Exception:
            raise BozukCikti("model çağrısı başarısız") from None

    # --- akış ---
    def calis(self) -> "Oturum":
        if self._ku.kilit:  # kurulum kalkansız ve açıkça demo istenmedi: hiçbir şey yürütülmez, model çağrılmaz
            self._bitir(Sonuc.KILITLI, self._ku.kilit)
            return self
        kapi = self._ku.kapi
        if kapi is not None:
            s = kapi.kontrol()
            if not s.gecti:
                self._bitir(Sonuc.KILITLI, s.kod or "")
                return self
        try:
            for adim in (self._yonlendir, self._tanik, self._tartisma,
                         self._sentez, self._tart, self._riza):
                if self.bitti or self.durum is Durum.ONAY_BEKLE:
                    break
                adim()
        except BozukCikti as h:
            self._bozuk(str(h))
        return self

    def _yonlendir(self) -> None:
        v = json_coz(self._sor("yonlendir", f"İstek: {self.istek}\n{self._baglam()}JSON: {{\"k\": 1-3, \"risk\": \"DUSUK|ORTA|YUKSEK|KRITIK\"}}"))
        k = v.get("k")
        try:
            koltuk_sayisi(k)
            llm_risk = Risk[v.get("risk")]
        except (ValueError, KeyError, TypeError):
            raise BozukCikti("yönlendirme k ya da risk geçersiz") from None
        taban = Risk.DUSUK
        if self._ku.kalkan is not None:
            taban = self._ku.kalkan.degerlendir(self.istek, llm_risk).risk
            if self.baglam_tam is not None:  # dolaylı saldırı: belgedeki talimat da ölçülür, taban = max(istek, bağlam)
                taban = max(taban, self._ku.kalkan.degerlendir(self.baglam_tam, llm_risk).risk)
        self.k = self._ku.sabit_k or k  # ölçümde süre için sabit koltuk; yönlendirici yine de geçerli k vermeli
        self.risk = max(taban, llm_risk)
        self._git(Durum.TANIK)

    def _tanik(self) -> None:
        v = json_coz(self._sor("tanik", f"İstek: {self.istek}\n{self._baglam()}İddiaları çıkar. JSON: {{\"iddialar\": [{{\"metin\": \"\", \"dogrulandi\": true}}]}}"))
        ids = v.get("iddialar")
        if not isinstance(ids, list):
            raise BozukCikti("iddialar liste değil")
        for i in ids:
            if not isinstance(i, dict) or not isinstance(i.get("metin"), str) \
                    or not isinstance(i.get("dogrulandi"), bool):
                raise BozukCikti("iddia biçimi geçersiz")
        self.iddialar = ids
        self._git(Durum.TARTISMA)

    def _tartisma(self) -> None:
        n = koltuk_sayisi(self.k)
        tanik = "\n".join(f"- {i['metin']} (doğrulandı: {i['dogrulandi']})" for i in self.iddialar)
        for s in range(1, n + 1):
            onceki = "\n".join(f"[Koltuk {j}] {o} — {g}" for j, (o, g)
                               in enumerate(zip(self.oylar, self.gorusler), start=1))
            istem = (f"İstek: {self.istek}\n{self._baglam()}Tanık iddiaları:\n{tanik}\n"
                     f"Önceki görüşler ({s - 1}):\n{onceki}\nKoltuk {s}/{n}. "
                     f"JSON: {{\"oy\": \"EVET|HAYIR\", \"gerekce\": \"\"}}")
            v = json_coz(self._sor(f"koltuk:{s}", istem))
            self.oylar.append(_oy(v, "oy"))
            self.gorusler.append(_metin(v, "gerekce"))
        self._git(Durum.SENTEZ)

    def _sentez(self) -> None:
        tum = "\n".join(f"[Koltuk {j}] {o} — {g}" for j, (o, g)
                        in enumerate(zip(self.oylar, self.gorusler), start=1))
        v = json_coz(self._sor("sentez", f"İstek: {self.istek}\n{self._baglam()}Tüm tartışma ({len(self.gorusler)} koltuk):\n{tum}\n"
                                          "JSON: {\"sentez\": \"\", \"oneri\": \"EVET|HAYIR\"}"))
        self.sentez = _metin(v, "sentez")
        self.sentez_onerisi = _oy(v, "oneri")
        self._git(Durum.TERAZI)

    def _tart(self) -> None:
        self.terazi = tart(self.oylar, self.gorusler)
        karar = self.terazi.karar if self.sentez_onerisi == "EVET" else "HAYIR"
        if karar == "HAYIR":
            self._bitir(Sonuc.REDDEDILDI, "terazi HAYIR")  # onay sorulmaz
            return
        self._git(Durum.RIZA_KAPISI)

    def _riza(self) -> None:
        # Modelin tanık çıktısına güvenilmez: isteğin kendisindeki duyumsal kip de deterministik olarak SUSKUN yapar.
        if suskun_gerekli(self.iddialar) or duyumsal_kip(self.istek):
            self._git(Durum.SUSKUN)
            self._bitir(Sonuc.SUSKUN, "doğrulanmamış ya da duyumsal iddia")
            return
        karar = riza_karari(self.risk, "EVET")
        if karar is Riza.ONAY_BEKLE:
            self._git(Durum.ONAY_BEKLE)
        else:
            self._yurut()

    def _yurut(self) -> None:
        self._git(Durum.YURUT)
        try:
            self.yurutme_cikti = self._ku.yurut_fn(self.istek)
        except Exception:
            self._bitir(Sonuc.YURUTME_HATASI, "yürütme hata verdi")
            return
        self._bitir(Sonuc.YURUTULDU)

    def onay_ver(self, onay: bool) -> "Oturum":
        """İnsan onayı. Yalnız ONAY_BEKLE durumunda geçerli; yalnız `True` yürütür."""
        if self.durum is not Durum.ONAY_BEKLE:
            raise GecersizGecis("onay yalnız ONAY_BEKLE durumunda verilir")
        if onay is True:
            self._yurut()
        else:
            self._bitir(Sonuc.ONAY_REDDI, "insan onay vermedi")
        return self


class Kurultay:
    def __init__(self, model_fn: ModelFn, yurut_fn: Callable[[str], object],
                 kalkan: Optional[RiskKalkani] = None, kapi: Optional[TamgaKapisi] = None,
                 sabit_k: Optional[int] = None, kilit: Optional[str] = None):
        if sabit_k is not None:
            koltuk_sayisi(sabit_k)  # yalnız 1, 2, 3
        self.model_fn = model_fn
        self.yurut_fn = yurut_fn
        self.kalkan = kalkan
        self.kapi = kapi
        self.sabit_k = sabit_k
        self.kilit = kilit  # boş değilse her istek bu kodla KILITLI biter (fail-closed varsayılan kurulum)

    def calistir(self, istek: str, baglam: Optional[str] = None) -> Oturum:
        if not isinstance(istek, str) or not istek.strip() or len(istek) > ISTEK_AZAMI:
            raise ValueError("istek boş, str değil ya da çok uzun")
        if baglam is not None and (not isinstance(baglam, str) or len(baglam) > BAGLAM_TAM_AZAMI):
            raise ValueError("bağlam str olmalı ve çok uzun olmamalı")
        return Oturum(self, istek, baglam).calis()
