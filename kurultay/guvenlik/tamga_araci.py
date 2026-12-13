# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anahtar sahibinin aracı: ML-DSA-87 anahtar çifti ve imzalı tamga üretir.

Gerekir:  pip install "cryptography>=48"   (imzalama için; sunucu bunu İSTEMEZ)
Özel anahtar yalnız bu araçla, senin makinende, depo DIŞINDA bir yola yazılır (0600).
Depo içine yazma reddedilir. Parola koruması yok: dosyayı şifreli diskte/kasada tut.

    python -m kurultay.guvenlik.tamga_araci anahtar-uret --ozel ~/kurultay-gizli/kurucu.key
    python -m kurultay.guvenlik.tamga_araci tamga-uret   --ozel ~/kurultay-gizli/kurucu.key
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Callable, Optional, Sequence

from .tamga import (ALGORITMA, VARSAYILAN_KALIBRASYON_CUMLESI, VARSAYILAN_MODEL, Tamga,
                    parmak_izi_hesapla, referans_yuvarla, tamga_olustur)

KOK = Path(__file__).resolve().parent.parent.parent
TOHUM_BAYT = 32


class AracHatasi(Exception):
    pass


def _mldsa87():
    try:
        from cryptography.hazmat.primitives.asymmetric import mldsa
        return mldsa.MLDSA87PrivateKey
    except (ImportError, AttributeError):
        raise AracHatasi('imzalama için cryptography>=48 gerekir: pip install "cryptography>=48"') from None


def _depo_disinda_mi(yol: Path) -> bool:
    gercek = yol.expanduser().resolve()
    return KOK != gercek and KOK not in gercek.parents


def anahtar_uret(ozel_yol: str | Path, genel_yol: str | Path) -> None:
    """Özel anahtar (32 bayt tohum, hex) ve genel anahtar (2592 bayt, hex) yazar. Üzerine yazmaz."""
    ozel, genel = Path(ozel_yol).expanduser(), Path(genel_yol).expanduser()
    if not _depo_disinda_mi(ozel):
        raise AracHatasi("özel anahtar depo içine yazılmaz; depo dışında bir yol ver")
    if ozel.exists() or genel.exists():
        raise AracHatasi("hedef dosya zaten var; üzerine yazılmaz")
    Anahtar = _mldsa87()
    k = Anahtar.generate()
    ozel.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(ozel, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(k.private_bytes_raw().hex() + "\n")
    genel.parent.mkdir(parents=True, exist_ok=True)
    genel.write_text(k.public_key().public_bytes_raw().hex() + "\n", encoding="ascii")


def _imzalayici(ozel_yol: Path) -> Callable[[bytes], bytes]:
    Anahtar = _mldsa87()
    try:
        tohum = bytes.fromhex(ozel_yol.expanduser().read_text(encoding="ascii").strip())
        if len(tohum) != TOHUM_BAYT:
            raise ValueError
        k = Anahtar.from_seed_bytes(tohum)
    except (OSError, ValueError):
        raise AracHatasi("özel anahtar okunamadı ya da biçimi geçersiz") from None
    return k.sign


def tamga_uret(ozel_yol: str | Path, cikti_yol: str | Path, gomme_fn: Callable[[str], Sequence[float]],
               model_id: str = VARSAYILAN_MODEL, kalibrasyon: str = VARSAYILAN_KALIBRASYON_CUMLESI) -> Tamga:
    """Aktif gömme modeli kalibrasyon cümlesini gömer; yuvarlanmış vektör referans olur ve imzalanır."""
    imzala = _imzalayici(Path(ozel_yol))
    ref = referans_yuvarla(gomme_fn(kalibrasyon))
    tamga = tamga_olustur(lambda _anahtar, mesaj: imzala(mesaj), b"", model_id, parmak_izi_hesapla(ref), ref)
    cikti = Path(cikti_yol).expanduser()
    cikti.parent.mkdir(parents=True, exist_ok=True)
    cikti.write_text(tamga.to_json(), encoding="utf-8")
    return tamga


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="tamga_araci")
    alt = p.add_subparsers(dest="komut", required=True)
    a = alt.add_parser("anahtar-uret")
    a.add_argument("--ozel", required=True, help="özel anahtar yolu (depo dışında)")
    a.add_argument("--genel", default=str(KOK / "anahtarlar" / "kurucu_genel.pub"))
    t = alt.add_parser("tamga-uret")
    t.add_argument("--ozel", required=True)
    t.add_argument("--cikti", default=str(KOK / "anahtarlar" / "kurucu.tamga"))
    t.add_argument("--model", default=VARSAYILAN_MODEL)
    t.add_argument("--cevrimdisi", action="store_true", help="modeli ağa çıkmadan yükle")
    args = p.parse_args(argv)
    try:
        if args.komut == "anahtar-uret":
            anahtar_uret(args.ozel, args.genel)
            print(f"özel anahtar yazıldı (yalnız sen oku): {args.ozel}\ngenel anahtar yazıldı: {args.genel}")
        else:
            from .bilge import BilgeGomme
            tamga_uret(args.ozel, args.cikti, BilgeGomme(args.model, cevrimdisi=args.cevrimdisi), args.model)
            print(f"tamga yazıldı: {args.cikti} ({ALGORITMA})")
    except Exception as hata:
        print(f"hata: {hata}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
