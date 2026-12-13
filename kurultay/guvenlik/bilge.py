# SPDX-License-Identifier: AGPL-3.0-or-later
"""Yerel Bilge-embedding-1B gömme bağlayıcısı.

Metin makineden çıkmaz: model yerelde çalışır. Model dosyaları HuggingFace'ten bir kez
indirilir (model kapılıdır: lisansı kabul et, HF_TOKEN'ı ortam değişkeni olarak ver).
`cevrimdisi=True` ise ağa hiç çıkılmaz (model önceden inmiş olmalı).

İsteğe bağlı bağımlılıklar:  pip install sentence-transformers torch transformers
Yükleme `SentenceTransformer(model, trust_remote_code=True, ...)` ile yapılır; model kartı
özel kod gerektirdiği için bu zorunludur. Ayrıntı için model kartını ve lisansı oku.
"""
from __future__ import annotations

import math
import os
import functools
import threading
from collections import OrderedDict
from typing import Callable, List, Mapping, Optional, Sequence

from .tamga import VARSAYILAN_MODEL

BOYUT = 2048          # model kartına göre; Matryoshka yok, tam boyut kullanılır
ONBELLEK_AZAMI = 256


class BilgeHatasi(Exception):
    """Gömme alınamadı. Kapı MODEL_UYUSMAZLIGI, kalkan KRITIK sayar."""


DTYPE_ADLARI = {"bf16": "bfloat16", "fp16": "float16", "fp32": "float32"}  # model kartı: bf16; T4 gibi eski GPU'larda fp16


def varsayilan_yukleyici(model: str, dtype: str = "bf16", revizyon: Optional[str] = None):
    if dtype not in DTYPE_ADLARI:
        raise BilgeHatasi(f"bilinmeyen dtype: {dtype}")
    try:
        import torch
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise BilgeHatasi("sentence-transformers ve torch kurulu değil") from None
    try:
        # Model kartı özel kod ister (custom_code): trust_remote_code açık. Çalışan kodu sabitlemek için
        # `gomme.revizyon` (commit karması) verilmelidir; verilmezse "main" ne ise o indirilir.
        ek = {"revision": revizyon} if revizyon else {}
        return SentenceTransformer(model, trust_remote_code=True, **ek,
                                   model_kwargs={"dtype": getattr(torch, DTYPE_ADLARI[dtype])})
    except Exception as hata:
        raise BilgeHatasi(f"model yüklenemedi: {type(hata).__name__}") from None


class BilgeGomme:
    """`gomme_fn` arayüzü: metin → 2048 boyutlu, L2 normlu vektör (liste)."""

    def __init__(self, model: str = VARSAYILAN_MODEL, yukleyici: Optional[Callable[[str], object]] = None,
                 cevrimdisi: bool = False, ortam: Optional[dict] = None, boyut: int = BOYUT, dtype: str = "bf16",
                 revizyon: Optional[str] = None):
        self.model_adi = model
        self.dtype = dtype
        self.revizyon = revizyon
        self._yukleyici = yukleyici or functools.partial(varsayilan_yukleyici, dtype=dtype, revizyon=revizyon)
        self._cevrimdisi = cevrimdisi
        self._ortam = os.environ if ortam is None else ortam
        self._boyut = boyut
        self._model = None
        self._kilit = threading.Lock()
        self._onbellek: "OrderedDict[str, List[float]]" = OrderedDict()

    @property
    def cihaz(self) -> str:
        """Model yüklendiyse çalıştığı cihaz (cpu, mps, cuda); ölçüm raporları için."""
        return str(getattr(self._model, "device", "?")) if self._model is not None else "yüklenmedi"

    def _yukle(self):
        if self._model is None:  # tembel yükleme: kurulum ve testler modeli açmaz
            if self._cevrimdisi:
                self._ortam["HF_HUB_OFFLINE"] = "1"
            self._model = self._yukleyici(self.model_adi)
        return self._model

    def __call__(self, metin: str) -> List[float]:
        if not isinstance(metin, str):
            raise BilgeHatasi("metin str olmalı")
        with self._kilit:
            if metin in self._onbellek:
                self._onbellek.move_to_end(metin)
                return list(self._onbellek[metin])
            try:
                ham = self._yukle().encode(metin, normalize_embeddings=True, convert_to_numpy=True)
                vektor = [float(x) for x in (ham.tolist() if hasattr(ham, "tolist") else ham)]
            except BilgeHatasi:
                raise
            except Exception as hata:
                raise BilgeHatasi(f"gömme alınamadı: {type(hata).__name__}") from None
            if len(vektor) != self._boyut or not all(math.isfinite(x) for x in vektor):
                raise BilgeHatasi("gömme boyutu ya da değerleri geçersiz")
            self._onbellek[metin] = vektor
            while len(self._onbellek) > ONBELLEK_AZAMI:
                self._onbellek.popitem(last=False)
            return list(vektor)
