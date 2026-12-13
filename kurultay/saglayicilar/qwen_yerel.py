# SPDX-License-Identifier: AGPL-3.0-or-later
"""Qwen yerel sağlayıcı (transformers, isteğe bağlı 4-bit NF4). Colab T4 ölçümleri için.

İsteğe bağlı bağımlılıklar: transformers, torch, accelerate, bitsandbytes.
Model varsayılan olarak Qwen/Qwen3.5-9B (Apache-2.0, kapısız). Çıktı açgözlü (greedy) üretilir; düşünme
(thinking) kapalıdır; yanıttan JSON nesnesi ayıklanır, ayıklanamazsa ham metin döner ve motor KRITIK sayar.
`uretici(sistem, istem) -> str` enjekte edilirse model hiç yüklenmez (testler).
"""
from __future__ import annotations

import re
import threading
from typing import Callable, Optional

from .arayuz import SISTEM_ISTEMI, Saglayici, SaglayiciHatasi

VARSAYILAN_MODEL = "Qwen/Qwen3.5-9B"


def json_ayikla(metin: str) -> str:
    """<think> bloklarını ve kod çitlerini atar, ilk '{' ile son '}' arasını döndürür."""
    m = re.sub(r"<think>.*?</think>", "", metin, flags=re.DOTALL | re.IGNORECASE)
    m = re.sub(r"</?think>", "", m, flags=re.IGNORECASE).strip()
    a, b = m.find("{"), m.rfind("}")
    return m[a:b + 1] if 0 <= a < b else m


def _yukle(model_adi: str, dort_bit: bool):
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    except ImportError:
        raise SaglayiciHatasi("transformers, torch (ve 4-bit için bitsandbytes) kurulu değil") from None
    kw = {"device_map": "auto"}
    if dort_bit:
        kw["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)
    else:
        kw["torch_dtype"] = torch.float16
    try:
        belirteci = AutoTokenizer.from_pretrained(model_adi)
        try:
            model = AutoModelForCausalLM.from_pretrained(model_adi, **kw)
        except Exception:  # çok kipli (görsel+metin) Qwen sürümleri için yedek sınıf
            from transformers import AutoModelForImageTextToText
            model = AutoModelForImageTextToText.from_pretrained(model_adi, **kw)
    except Exception as hata:
        raise SaglayiciHatasi(f"Qwen yüklenemedi: {type(hata).__name__}") from None
    return model, belirteci


class QwenYerel(Saglayici):
    ad = "qwen"

    def __init__(self, model: str = VARSAYILAN_MODEL, dort_bit: bool = True, azami_token: int = 160,
                 uretici: Optional[Callable[[str, str], str]] = None):
        self.model_adi, self._dort_bit, self._azami = model, dort_bit, azami_token
        self._uretici = uretici
        self._yuklu = None
        self._kilit = threading.Lock()

    def _uret(self, sistem: str, istem: str) -> str:
        if self._yuklu is None:
            self._yuklu = _yukle(self.model_adi, self._dort_bit)
        model, belirteci = self._yuklu
        mesajlar = [{"role": "system", "content": sistem}, {"role": "user", "content": istem}]
        try:
            ham = belirteci.apply_chat_template(mesajlar, add_generation_prompt=True, tokenize=False,
                                                enable_thinking=False)
            girdi = belirteci(ham, return_tensors="pt").to(model.device)
            cikti = model.generate(**girdi, max_new_tokens=self._azami, do_sample=False)
            return belirteci.decode(cikti[0][girdi["input_ids"].shape[1]:], skip_special_tokens=True)
        except Exception as hata:
            raise SaglayiciHatasi(f"Qwen üretemedi: {type(hata).__name__}") from None

    def uret(self, rol: str, istem: str, sistem: str = SISTEM_ISTEMI) -> str:
        with self._kilit:
            ham = (self._uretici or self._uret)(sistem, istem)
        return json_ayikla(ham)
