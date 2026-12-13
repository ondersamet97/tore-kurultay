# SPDX-License-Identifier: AGPL-3.0-or-later
"""İnsan onay aracı: `python -m kurultay.sunucu.onay <oturum_id> evet|hayir [port]`.

Ajanın erişemediği kanal: sunucu açılırken operatörün terminaline yazılan onay anahtarı
sorulur (ekrana yansımaz, komut satırına ve ortam değişkenine konmaz). Anahtar olmadan
sunucu `/onay` isteğini 403 ile reddeder.
"""
import getpass
import json
import sys
import urllib.error
import urllib.request
from typing import Callable, Optional

from kurultay.saglayicilar.httparaci import yerel_mi

VARSAYILAN_PORT = 4330


def onayla(oturum_id: str, onay: bool, anahtar: str, port: int = VARSAYILAN_PORT,
           acici: Optional[Callable] = None) -> dict:
    url = f"http://127.0.0.1:{port}/onay"
    if not yerel_mi(url):
        raise ValueError("yalnız yerel sunucuya bağlanır")
    acici = acici or urllib.request.urlopen
    r = urllib.request.Request(
        url, data=json.dumps({"oturum_id": oturum_id, "onay": onay}).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Kurultay-Onay": anahtar})
    try:
        with acici(r, timeout=10) as y:  # noqa: S310
            return json.loads(y.read())
    except urllib.error.HTTPError as h:
        return {"hata": f"http_{h.code}"}


def main(argv=None, anahtar_fn: Callable[[str], str] = getpass.getpass) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) not in (2, 3) or a[1] not in ("evet", "hayir"):
        print("kullanım: python -m kurultay.sunucu.onay <oturum_id> evet|hayir [port]", file=sys.stderr)
        return 2
    try:
        port = int(a[2]) if len(a) == 3 else VARSAYILAN_PORT
    except ValueError:
        print("port sayı olmalı", file=sys.stderr)
        return 2
    sonuc = onayla(a[0], a[1] == "evet", anahtar_fn("onay anahtarı (sunucu terminalinde yazıyor): "), port)
    print(json.dumps(sonuc, ensure_ascii=False))
    return 1 if "hata" in sonuc else 0


if __name__ == "__main__":
    raise SystemExit(main())
