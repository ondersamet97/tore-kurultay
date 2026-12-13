# SPDX-License-Identifier: AGPL-3.0-or-later
"""`python -m kurultay.sunucu` — yerel karar kapısını 127.0.0.1'de başlatır.

`guvenlik.tamga_zorunlu: true` iken sunucu yalnız şunlar tamamsa açılır (fail-closed):
ML-DSA-87 doğrulayıcı kurulu, genel anahtar ve tamga dosyaları yerel yollarda, tamga imzası
geçerli, gömme bağlayıcısı tamgadaki modelle uyumlu. Her istekte kapı yeniden denetlenir.
"""
import os
import sys
from pathlib import Path
from typing import Callable, Optional

from kurultay.cekirdek import Kurultay
from kurultay.guvenlik import (VARSAYILAN_MODEL, BilgeGomme, RiskKalkani, TamgaHatasi, TamgaKapisi,
                               genel_anahtar_yukle, kalkan_ayarlari_yukle, mldsa87_dogrula,
                               mldsa_var_mi, tamga_yukle)
from kurultay.guvenlik.kalkan import VARSAYILAN_ESIKLER
from kurultay.saglayicilar import sec
from kurultay.sunucu.durum_kaydi import DurumKaydi
from kurultay.sunucu.uygulama import Uygulama, sunucu_olustur
from kurultay.uzlastirici import SistemSaati

KOK = Path(__file__).resolve().parent.parent.parent


def _yol(deger: str, kok: Path) -> Path:
    p = Path(deger).expanduser()
    return p if p.is_absolute() else kok / p


def kapi_kur(guvenlik: dict, gomme_ayar: dict, kok: Path, gomme_fn: Optional[Callable],
             dogrula_fn: Optional[Callable]) -> TamgaKapisi:
    """Yerel yollardan genel anahtarı ve tamgayı okuyup kapıyı kurar. Eksik her şey SystemExit."""
    if dogrula_fn is None:
        if not mldsa_var_mi():
            raise SystemExit("tamga_zorunlu açık ama mldsa paketi yok: pip install mldsa (sunucu başlatılmadı)")
        dogrula_fn = mldsa87_dogrula
    if gomme_fn is None:
        raise SystemExit('tamga_zorunlu için gömme bağlayıcısı gerekli: "gomme": {"ad": "bilge"} (sunucu başlatılmadı)')
    try:
        genel = genel_anahtar_yukle(_yol(guvenlik.get("genel_anahtar_yolu", "anahtarlar/kurucu_genel.pub"), kok))
        tamga = tamga_yukle(_yol(guvenlik.get("tamga_yolu", "anahtarlar/kurucu.tamga"), kok))
    except TamgaHatasi as h:
        raise SystemExit(f"{h.kod}: {h.ayrinti} (sunucu başlatılmadı)")
    return TamgaKapisi(dogrula_fn=dogrula_fn, genel_anahtar=genel, tamga=tamga, gomme_fn=gomme_fn,
                       aktif_model_id=gomme_ayar.get("model", VARSAYILAN_MODEL))


def kur(ayar: dict, durum_dizini: Path, kalkan=None, kapi=None, http_fn=None, kok: Path = KOK,
        gomme_fn: Optional[Callable] = None, dogrula_fn: Optional[Callable] = None) -> Uygulama:
    saglayici = sec(ayar.get("saglayici", {"ad": "mock"}), http_fn=http_fn)
    guvenlik, gomme_ayar = ayar.get("guvenlik", {}), ayar.get("gomme", {})
    if gomme_fn is None and gomme_ayar.get("ad") == "bilge":
        gomme_fn = BilgeGomme(gomme_ayar.get("model", VARSAYILAN_MODEL),
                              cevrimdisi=bool(gomme_ayar.get("cevrimdisi", False)))
    zorunlu = guvenlik.get("tamga_zorunlu", False)
    if not isinstance(zorunlu, bool):
        raise SystemExit("guvenlik.tamga_zorunlu true ya da false olmalı (sunucu başlatılmadı)")
    if zorunlu and kapi is None:
        kapi = kapi_kur(guvenlik, gomme_ayar, kok, gomme_fn, dogrula_fn)
    if kapi is not None:
        s = kapi.kontrol()
        if not s.gecti:
            raise SystemExit(f"tamga kapısı kapalı: {s.kod} ({s.ayrinti}); sunucu başlatılmadı (fail-closed)")
    kal = ayar.get("kalkan", {})
    if kalkan is None and kal.get("etkin"):
        if gomme_fn is None:
            raise SystemExit("kalkan.etkin için gömme bağlayıcısı gerekli (sunucu başlatılmadı)")
        if not kal.get("tehlike_capalari"):
            raise SystemExit("kalkan.etkin ama tehlike_capalari boş; kendi çapalarını config/kalkan.yerel.json'a yaz")
        kalkan = RiskKalkani(gomme_fn, kal["tehlike_capalari"], kal.get("egitici_capalari", []),
                             kal.get("esikler", VARSAYILAN_ESIKLER))
    kurultay = Kurultay(saglayici, lambda istek: "izin_verildi", kalkan=kalkan, kapi=kapi)
    return Uygulama(kurultay, DurumKaydi(durum_dizini, SistemSaati()))


def main() -> None:
    ayar = kalkan_ayarlari_yukle(KOK / "config")
    uygulama = kur(ayar, Path(os.environ.get("KURULTAY_DURUM", KOK / "durum")))
    s = ayar.get("sunucu", {})
    sunucu = sunucu_olustur(uygulama, s.get("adres", "127.0.0.1"), int(s.get("port", 4330)))
    k = uygulama.kurultay
    print(f"kurultay yerel kapı: http://127.0.0.1:{uygulama.port} "
          f"(tamga: {'açık' if k.kapi else 'yok'}, kalkan: {'açık' if k.kalkan else 'yok'})", file=sys.stderr)
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sunucu.server_close()


if __name__ == "__main__":
    main()
