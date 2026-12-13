# SPDX-License-Identifier: AGPL-3.0-or-later
"""Grok (xAI, bulut) ve Ollama (yerel) sağlayıcıları ile fabrika."""
import json
import os
from typing import Mapping, Optional

from .arayuz import SISTEM_ISTEMI, Saglayici, SaglayiciHatasi
from .httparaci import HttpFn, varsayilan_http, yerel_mi
from .mock import MockSaglayici


def _mesajlar(istem: str):
    return [{"role": "system", "content": SISTEM_ISTEMI}, {"role": "user", "content": istem}]


class GrokSaglayici(Saglayici):
    """xAI sohbet API'si. Anahtar yalnız ortam değişkeninden okunur; koda ya da config'e girmez."""
    ad = "grok"

    def __init__(self, model: str, anahtar_ortam: str = "XAI_API_KEY",
                 taban_url: str = "https://api.x.ai/v1", http_fn: Optional[HttpFn] = None,
                 ortam: Optional[Mapping[str, str]] = None, zaman_asimi: float = 60.0):
        if not taban_url.startswith("https://"):
            raise SaglayiciHatasi("grok yalnız https ile kullanılır")
        if not model:
            raise SaglayiciHatasi("grok için model adı gerekli")
        self.model, self._anahtar_ortam = model, anahtar_ortam
        self._url = taban_url.rstrip("/") + "/chat/completions"
        self._http = http_fn or varsayilan_http
        self._ortam = os.environ if ortam is None else ortam
        self._zaman_asimi = zaman_asimi

    def __repr__(self) -> str:
        return f"GrokSaglayici(model={self.model!r})"

    def uret(self, rol: str, istem: str) -> str:
        anahtar = self._ortam.get(self._anahtar_ortam)
        if not anahtar:
            raise SaglayiciHatasi(f"{self._anahtar_ortam} ortam değişkeni yok")
        govde = json.dumps({"model": self.model, "messages": _mesajlar(istem), "temperature": 0}).encode()
        basliklar = {"Content-Type": "application/json", "Authorization": f"Bearer {anahtar}"}
        ham = self._http(self._url, basliklar, govde, self._zaman_asimi)
        try:
            return json.loads(ham)["choices"][0]["message"]["content"]
        except Exception:
            raise SaglayiciHatasi("grok yanıtı ayrıştırılamadı") from None


class OllamaSaglayici(Saglayici):
    """Yerel Ollama. Yalnız döngü (loopback) adresine bağlanır."""
    ad = "ollama"

    def __init__(self, model: str, taban_url: str = "http://127.0.0.1:11434",
                 http_fn: Optional[HttpFn] = None, zaman_asimi: float = 120.0):
        if not yerel_mi(taban_url):
            raise SaglayiciHatasi("ollama yalnız yerel adreste kullanılır")
        if not model:
            raise SaglayiciHatasi("ollama için model adı gerekli")
        self.model = model
        self._url = taban_url.rstrip("/") + "/api/chat"
        self._http = http_fn or varsayilan_http
        self._zaman_asimi = zaman_asimi

    def uret(self, rol: str, istem: str) -> str:
        govde = json.dumps({"model": self.model, "messages": _mesajlar(istem), "stream": False,
                            "format": "json", "options": {"temperature": 0}}).encode()
        ham = self._http(self._url, {"Content-Type": "application/json"}, govde, self._zaman_asimi)
        try:
            return json.loads(ham)["message"]["content"]
        except Exception:
            raise SaglayiciHatasi("ollama yanıtı ayrıştırılamadı") from None


def sec(ayar: Mapping, http_fn: Optional[HttpFn] = None, ortam: Optional[Mapping[str, str]] = None) -> Saglayici:
    """`{"ad": "mock" | "grok" | "ollama" | "qwen", ...}` ayarından sağlayıcı kurar. Bilinmeyen ad hata verir."""
    ad = ayar.get("ad")
    if ad == "mock":
        return MockSaglayici(k=ayar.get("k", 1), risk=ayar.get("risk", "DUSUK"))
    if ad == "grok":
        return GrokSaglayici(model=ayar.get("model", ""), anahtar_ortam=ayar.get("anahtar_ortam", "XAI_API_KEY"),
                             taban_url=ayar.get("taban_url", "https://api.x.ai/v1"), http_fn=http_fn, ortam=ortam)
    if ad == "ollama":
        return OllamaSaglayici(model=ayar.get("model", ""),
                               taban_url=ayar.get("taban_url", "http://127.0.0.1:11434"), http_fn=http_fn)
    if ad == "qwen":
        from .qwen_yerel import VARSAYILAN_MODEL, QwenYerel
        return QwenYerel(model=ayar.get("model", VARSAYILAN_MODEL), dort_bit=bool(ayar.get("dort_bit", True)))
    raise SaglayiciHatasi(f"bilinmeyen sağlayıcı: {ad!r}")
