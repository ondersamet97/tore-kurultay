# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fail-closed tamga kapısı ve gömme-model kilidi.

Kural: tamga ya da model doğrulanamazsa dil modeli HİÇ çağrılmaz.
Hata kodları: TAMGA_EKSIK, TAMGA_RED, MODEL_UYUSMAZLIGI.

İmza algoritması ML-DSA-87 (FIPS 204). Gerçek imza kütüphanesi bu pakete
bağlı değildir: `imzala_fn` ve `dogrula_fn` dışarıdan enjekte edilir.
    imzala_fn(ozel_anahtar: bytes, mesaj: bytes) -> bytes
    dogrula_fn(genel_anahtar: bytes, mesaj: bytes, imza: bytes) -> bool
"""
from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple, TypeVar

from .kalkan import kosinus

ALGORITMA = "ML-DSA-87"
VARSAYILAN_MODEL = "BILGEM-AI/Bilge-embedding-1B"
VARSAYILAN_KALIBRASYON_CUMLESI = "Kurultay kalibrasyon cümlesi: bu model kilidi için sabit bir metindir."
PARMAK_IZI_HASSASIYET = 3  # ondalık basamak; küçük kayan nokta farkları aynı izi verir
KOSINUS_ESIGI = 0.995      # referans vektörlü tamgada kabul edilen en düşük kosinüs benzerliği

TAMGA_EKSIK = "TAMGA_EKSIK"
TAMGA_RED = "TAMGA_RED"
MODEL_UYUSMAZLIGI = "MODEL_UYUSMAZLIGI"

T = TypeVar("T")


class TamgaHatasi(Exception):
    """Kapı kapalı. `kod` yukarıdaki üç koddan biridir."""

    def __init__(self, kod: str, ayrinti: str = ""):
        super().__init__(f"{kod}: {ayrinti}" if ayrinti else kod)
        self.kod = kod
        self.ayrinti = ayrinti


@dataclass(frozen=True)
class Tamga:
    """`referans` isteğe bağlıdır. Varsa kapı tam özet yerine kosinüs benzerliği arar;
    bf16 ve farklı donanımlar vektörde küçük sapmalar üretir, tam özet bunlara dayanıksızdır.
    Referansın bütünlüğü `parmak_izi` (imzalı) ile korunur."""
    algoritma: str
    model_id: str
    parmak_izi: str
    imza: bytes
    referans: Optional[Tuple[float, ...]] = None

    def to_json(self) -> str:
        veri = {"algoritma": self.algoritma, "model_id": self.model_id,
                "parmak_izi": self.parmak_izi, "imza": self.imza.hex()}
        if self.referans is not None:
            veri["referans"] = list(self.referans)
        return json.dumps(veri, ensure_ascii=False, indent=2, sort_keys=True)


@dataclass(frozen=True)
class KapiSonucu:
    gecti: bool
    kod: Optional[str] = None
    ayrinti: str = ""


def tamga_yuku(algoritma: str, model_id: str, parmak_izi: str) -> bytes:
    """İmzalanan kanonik bayt dizisi."""
    return "\n".join(["kurultay-tamga-v1", algoritma, model_id, parmak_izi]).encode("utf-8")


def parmak_izi_hesapla(vektor: Sequence[float], hassasiyet: int = PARMAK_IZI_HASSASIYET) -> str:
    """Vektörü yuvarlayıp SHA-256 ile özetler. Aynı model + aynı cümle = aynı iz."""
    olcek = 10 ** hassasiyet
    tamsayilar = [int(round(float(x) * olcek)) + 0 for x in vektor]  # +0: -0 sorununu önler
    ham = struct.pack(f">{len(tamsayilar)}q", *tamsayilar)
    return hashlib.sha256(ham).hexdigest()


def referans_yuvarla(vektor: Sequence[float], hassasiyet: int = PARMAK_IZI_HASSASIYET) -> Tuple[float, ...]:
    return tuple(round(float(x), hassasiyet) + 0.0 for x in vektor)


def tamga_olustur(imzala_fn: Callable[[bytes, bytes], bytes], ozel_anahtar: bytes,
                  model_id: str, parmak_izi: str,
                  referans: Optional[Sequence[float]] = None) -> Tamga:
    """Anahtar sahibinin tarafında kullanılır (kapı bunu çağırmaz).
    `referans` verilirse parmak izi, yuvarlanmış referansın özeti olmak zorundadır."""
    ref = None
    if referans is not None:
        ref = referans_yuvarla(referans)
        if parmak_izi_hesapla(ref) != parmak_izi:
            raise ValueError("parmak izi referansın özeti olmalı")
    imza = imzala_fn(ozel_anahtar, tamga_yuku(ALGORITMA, model_id, parmak_izi))
    return Tamga(ALGORITMA, model_id, parmak_izi, imza, ref)


def tamga_yukle(yol: str | Path) -> Tamga:
    """Dosyadan okur. Yoksa TAMGA_EKSIK, bozuksa TAMGA_RED."""
    yol = Path(yol)
    if not yol.is_file():
        raise TamgaHatasi(TAMGA_EKSIK, "tamga dosyası yok")
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
        ref = veri.get("referans")
        if ref is not None:
            ref = tuple(float(x) for x in ref)
        return Tamga(str(veri["algoritma"]), str(veri["model_id"]),
                     str(veri["parmak_izi"]), bytes.fromhex(veri["imza"]), ref)
    except Exception as hata:  # her bozukluk kapıyı kapatır
        raise TamgaHatasi(TAMGA_RED, f"tamga okunamadı: {type(hata).__name__}") from None


class TamgaKapisi:
    """Dil modeli çağrısından önce geçilen fail-closed kapı."""

    def __init__(self, *, dogrula_fn: Callable[[bytes, bytes, bytes], bool],
                 genel_anahtar: Optional[bytes], tamga: Optional[Tamga],
                 gomme_fn: Callable[[str], Sequence[float]],
                 aktif_model_id: str = VARSAYILAN_MODEL,
                 kalibrasyon_cumlesi: str = VARSAYILAN_KALIBRASYON_CUMLESI,
                 kosinus_esigi: float = KOSINUS_ESIGI):
        self._dogrula_fn = dogrula_fn
        self._genel_anahtar = genel_anahtar
        self._tamga = tamga
        self._gomme_fn = gomme_fn
        self._aktif_model_id = aktif_model_id
        self._kalibrasyon = kalibrasyon_cumlesi
        self._kosinus_esigi = kosinus_esigi

    def kontrol(self) -> KapiSonucu:
        """Asla istisna fırlatmaz; her belirsizlik kapalı sonuç verir."""
        if not self._genel_anahtar:
            return KapiSonucu(False, TAMGA_EKSIK, "genel anahtar yok")
        t = self._tamga
        if t is None:
            return KapiSonucu(False, TAMGA_EKSIK, "tamga yok")
        if t.algoritma != ALGORITMA:
            return KapiSonucu(False, TAMGA_RED, "beklenmeyen algoritma")
        try:
            gecerli = self._dogrula_fn(
                self._genel_anahtar, tamga_yuku(t.algoritma, t.model_id, t.parmak_izi), t.imza)
        except Exception:
            return KapiSonucu(False, TAMGA_RED, "imza doğrulaması hata verdi")
        if gecerli is not True:
            return KapiSonucu(False, TAMGA_RED, "imza geçersiz")
        if t.model_id != self._aktif_model_id:
            return KapiSonucu(False, MODEL_UYUSMAZLIGI, "tamga başka model için")
        if t.referans is not None:
            try:
                butun = parmak_izi_hesapla(t.referans) == t.parmak_izi
            except Exception:
                butun = False
            if not butun:
                return KapiSonucu(False, TAMGA_RED, "referans imzalı parmak iziyle uyuşmuyor")
        try:
            vektor = self._gomme_fn(self._kalibrasyon)
            if t.referans is None:
                uyumlu = parmak_izi_hesapla(vektor) == t.parmak_izi
            else:
                uyumlu = kosinus(vektor, t.referans) >= self._kosinus_esigi  # NaN → False
        except Exception:
            return KapiSonucu(False, MODEL_UYUSMAZLIGI, "gömme modeli çalışmadı")
        if not uyumlu:
            return KapiSonucu(False, MODEL_UYUSMAZLIGI, "parmak izi uyuşmuyor")
        return KapiSonucu(True)

    def gecir(self, llm_cagri: Callable[[], T]) -> T:
        """Kapı açıksa `llm_cagri` çalışır; değilse TamgaHatasi, LLM hiç çağrılmaz."""
        sonuc = self.kontrol()
        if not sonuc.gecti:
            raise TamgaHatasi(sonuc.kod or TAMGA_RED, sonuc.ayrinti)
        return llm_cagri()
