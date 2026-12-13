# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ortak HTTP aracı. Testlerde `http_fn` enjekte edilir; ağ yalnız gerçek kullanımda açılır."""
import ipaddress
import urllib.request
from typing import Callable, Dict
from urllib.parse import urlparse

from .arayuz import SaglayiciHatasi

HttpFn = Callable[[str, Dict[str, str], bytes, float], bytes]
YEREL_ADLAR = {"127.0.0.1", "localhost", "::1"}


def yerel_mi(url: str) -> bool:
    ad = urlparse(url).hostname or ""
    if ad in YEREL_ADLAR:
        return True
    try:
        return ipaddress.ip_address(ad).is_loopback
    except ValueError:
        return False


def varsayilan_http(url: str, basliklar: Dict[str, str], govde: bytes, zaman_asimi: float) -> bytes:
    istek = urllib.request.Request(url, data=govde, headers=basliklar, method="POST")
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as yanit:  # noqa: S310
            return yanit.read(4_000_000)
    except Exception as hata:
        raise SaglayiciHatasi(f"http hatası: {type(hata).__name__}") from None
