# SPDX-License-Identifier: AGPL-3.0-or-later
"""İnce MCP köprüsü (stdio, JSON-RPC 2.0). Kararı vermez; yerel Kurultay kapısına iletir.

Onay aracı bilerek YOK: ajanın kendi isteğini kendisinin onaylayabilmesi kapıyı anlamsız kılar.
İnsan onayı ayrı kanaldan gelir (`python -m kurultay.sunucu.onay`, operatörün terminalindeki anahtarla)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable, Optional
from urllib.parse import urlparse

from kurultay import __version__
from kurultay.saglayicilar.httparaci import yerel_mi

DESTEKLENEN = ("2025-06-18", "2025-03-26", "2024-11-05")
VARSAYILAN_URL = "http://127.0.0.1:4330"

ARACLAR = [
    {"name": "kurultay_karar",
     "description": "Bir eylem isteğini Kurultay karar kapısından geçir. `izin: true` değilse eylemi YAPMA.",
     "inputSchema": {"type": "object", "properties": {
         "istek": {"type": "string"},
         "baglam": {"type": "string", "description": "İsteğin geldiği belge, e-posta ya da sayfa metni. Varsa mutlaka gönder: kalkan bunu da ölçer."}},
         "required": ["istek"]}},
    {"name": "kurultay_nerede_kaldim",
     "description": "Son kararın durumunu getir.",
     "inputSchema": {"type": "object", "properties": {}}},
]
YOLLAR = {"kurultay_karar": ("POST", "/karar"),
          "kurultay_nerede_kaldim": ("GET", "/nerede_kaldim")}


class YerelIstemci:
    """Kurultay sunucusuna yalnız döngü adresinden bağlanır."""

    def __init__(self, taban_url: str = VARSAYILAN_URL, zaman_asimi: float = 130.0):
        if not yerel_mi(taban_url):
            raise ValueError("MCP köprüsü yalnız yerel Kurultay sunucusuna bağlanır")
        self.taban = taban_url.rstrip("/")
        self.zaman_asimi = zaman_asimi

    def istek(self, yontem: str, yol: str, veri: Optional[dict] = None) -> dict:
        govde = None if veri is None else json.dumps(veri).encode()
        r = urllib.request.Request(self.taban + yol, data=govde, method=yontem,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=self.zaman_asimi) as y:  # noqa: S310
                return json.loads(y.read())
        except urllib.error.HTTPError as h:
            return {"hata": f"http_{h.code}"}


def _hata(id_, kod: int, mesaj: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": kod, "message": mesaj}}


class McpKoprusu:
    def __init__(self, istemci):
        self.istemci = istemci

    def isle(self, mesaj: object) -> Optional[dict]:
        if not isinstance(mesaj, dict) or mesaj.get("jsonrpc") != "2.0" or not isinstance(mesaj.get("method"), str):
            return _hata(mesaj.get("id") if isinstance(mesaj, dict) else None, -32600, "geçersiz istek")
        yontem, id_ = mesaj["method"], mesaj.get("id")
        parametre = mesaj.get("params") or {}
        if "id" not in mesaj:  # bildirim: yanıt verilmez
            return None
        if yontem == "initialize":
            istenen = parametre.get("protocolVersion") if isinstance(parametre, dict) else None
            surum = istenen if istenen in DESTEKLENEN else DESTEKLENEN[-1]
            return {"jsonrpc": "2.0", "id": id_, "result": {
                "protocolVersion": surum, "capabilities": {"tools": {}},
                "serverInfo": {"name": "kurultay", "version": __version__}}}
        if yontem == "ping":
            return {"jsonrpc": "2.0", "id": id_, "result": {}}
        if yontem == "tools/list":
            return {"jsonrpc": "2.0", "id": id_, "result": {"tools": ARACLAR}}
        if yontem == "tools/call":
            return self._cagri(id_, parametre)
        return _hata(id_, -32601, "yöntem yok")

    def _cagri(self, id_, p: object) -> dict:
        if not isinstance(p, dict) or p.get("name") not in YOLLAR:
            return _hata(id_, -32602, "bilinmeyen araç")
        yontem, yol = YOLLAR[p["name"]]
        arg = p.get("arguments") or {}
        if not isinstance(arg, dict):
            return _hata(id_, -32602, "arguments nesne olmalı")
        try:
            sonuc = self.istemci.istek(yontem, yol, arg if yontem == "POST" else None)
            hata = "hata" in sonuc
        except Exception:
            sonuc, hata = {"hata": "kurultay_sunucusu_yanit_vermiyor", "izin": False}, True  # fail-closed
        return {"jsonrpc": "2.0", "id": id_, "result": {
            "content": [{"type": "text", "text": json.dumps(sonuc, ensure_ascii=False)}], "isError": hata}}


def dongu(girdi, cikti, kopru: McpKoprusu) -> None:
    """Satır başına bir JSON-RPC mesajı (stdio taşıması)."""
    for satir in girdi:
        satir = satir.strip()
        if not satir:
            continue
        try:
            yanit = kopru.isle(json.loads(satir))
        except ValueError:
            yanit = _hata(None, -32700, "ayrıştırma hatası")
        if yanit is not None:
            cikti.write(json.dumps(yanit, ensure_ascii=False) + "\n")
            cikti.flush()
