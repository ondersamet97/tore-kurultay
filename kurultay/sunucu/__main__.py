# SPDX-License-Identifier: AGPL-3.0-or-later
"""`python -m kurultay.sunucu` — yerel karar kapısını 127.0.0.1'de başlatır."""
import os
import sys
from pathlib import Path

from kurultay.cekirdek import Kurultay
from kurultay.guvenlik import kalkan_ayarlari_yukle
from kurultay.saglayicilar import sec
from kurultay.sunucu.durum_kaydi import DurumKaydi
from kurultay.sunucu.uygulama import Uygulama, sunucu_olustur
from kurultay.uzlastirici import SistemSaati

KOK = Path(__file__).resolve().parent.parent.parent


def kur(ayar: dict, durum_dizini: Path, kalkan=None, kapi=None, http_fn=None) -> Uygulama:
    saglayici = sec(ayar.get("saglayici", {"ad": "mock"}), http_fn=http_fn)
    if ayar.get("guvenlik", {}).get("tamga_zorunlu") and kapi is None:
        raise SystemExit("tamga_zorunlu açık ama tamga kapısı bağlanmadı; sunucu başlatılmadı (fail-closed)")
    kurultay = Kurultay(saglayici, lambda istek: "izin_verildi", kalkan=kalkan, kapi=kapi)
    return Uygulama(kurultay, DurumKaydi(durum_dizini, SistemSaati()))


def main() -> None:
    ayar = kalkan_ayarlari_yukle(KOK / "config")
    uygulama = kur(ayar, Path(os.environ.get("KURULTAY_DURUM", KOK / "durum")))
    s = ayar.get("sunucu", {})
    sunucu = sunucu_olustur(uygulama, s.get("adres", "127.0.0.1"), int(s.get("port", 4330)))
    print(f"kurultay yerel kapı: http://127.0.0.1:{uygulama.port}", file=sys.stderr)
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sunucu.server_close()


if __name__ == "__main__":
    main()
