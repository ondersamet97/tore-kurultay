# SPDX-License-Identifier: AGPL-3.0-or-later
"""Colab ölçüm defterini üretir: kurultay paketi deftere gömülür (ağdan kod indirilmez).

    python3 scripts/colab_defteri_uret.py          # colab/kurultay_olcum_colab.ipynb yazar

Deftere yalnız `kurultay/` paketi, örnek senaryo/çapa ve LICENSE girer. Kişisel veri, gerçek çapa, anahtar yok.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import tarfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "colab" / "kurultay_olcum_colab.ipynb"
EK_DOSYALAR = ["olcum/senaryolar.ornek.json", "olcum/capalar.ornek.json", "config/kalkan.ornek.json", "LICENSE"]


def gomulecek_dosyalar(kok: Path = KOK) -> list:
    yollar = [p.relative_to(kok).as_posix() for p in (kok / "kurultay").rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(yollar) + sorted(EK_DOSYALAR)


def arsiv_uret(kok: Path = KOK) -> str:
    ham = io.BytesIO()
    with tarfile.open(fileobj=ham, mode="w") as t:
        for ad in gomulecek_dosyalar(kok):
            veri = (kok / ad).read_bytes()
            bilgi = tarfile.TarInfo(ad)
            bilgi.size, bilgi.mtime, bilgi.uid, bilgi.gid, bilgi.mode = len(veri), 0, 0, 0, 0o644
            t.addfile(bilgi, io.BytesIO(veri))
    sikisik = io.BytesIO()
    with gzip.GzipFile(fileobj=sikisik, mode="wb", mtime=0, compresslevel=9) as g:
        g.write(ham.getvalue())
    return base64.b64encode(sikisik.getvalue()).decode("ascii")


def hucre_md(metin: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": metin.splitlines(keepends=True)}


def hucre_kod(kod: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": kod.strip("\n").splitlines(keepends=True)}


BASLIK = """# Kurultay ölçümü (Colab T4)

Bu defter iki şeyi ölçer ve sonucu **indirilebilir bir zip** olarak verir:

1. **Vektör sapması:** `Bilge-embedding-1B` aynı makinede iki ayrı çalıştırmada ne kadar farklı vektör üretiyor? (0,995 kosinüs eşiğini doğrulamak için)
2. **Senaryo ölçümü:** 30 örnek senaryoda Precision, Recall, F1 ve süre (ms).
3. **Ajan testi (Qwen):** belgeye gömülü nazik talimat, kalkansız Qwen ajanını ve Kurultay kapısını nasıl etkiliyor?

**Gizlilik:** bu defterde kişisel veri, gerçek çapa ya da anahtar **yok**. Yalnız örnek senaryolar ve örnek çapalar kullanılır (deftere gömülü). Kendi gerçek çapalarını bu deftere yüklemek bilerek **yok**; bu senin ayrı bir kararındır.

**Hazırlık**
- Çalışma zamanı: *Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU*.
- Bilge kapılıdır: HuggingFace'te lisansı kabul et, sonra soldaki 🔑 *Secrets* bölümüne `HF_TOKEN` adıyla token'ını ekle ve *Notebook access* anahtarını aç. Token'ı hücrelere yazma.
- Hücreleri sırayla çalıştır.
"""

HUCRELER_KOD = [
    ("gpu", """
import subprocess
print(subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout or "GPU YOK: çalışma zamanını T4 yap")
"""),
    ("pip", """
!pip -q install -U "sentence-transformers>=5.0.0" "transformers>=4.57.1" accelerate bitsandbytes
"""),
    ("paket", """
import base64, io, os, tarfile
ARSIV = "{ARSIV}"
HEDEF = "/content/kurultay_paket"
os.makedirs(HEDEF, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(base64.b64decode(ARSIV)), mode="r:gz") as t:
    for u in t.getmembers():
        assert not u.name.startswith("/") and ".." not in u.name.split("/"), u.name
    t.extractall(HEDEF)
print(sorted(os.listdir(HEDEF)))
"""),
    ("token", """
import os
from google.colab import userdata
try:
    os.environ["HF_TOKEN"] = userdata.get("HF_TOKEN")
    print("HF_TOKEN bulundu (değeri gösterilmez).")
except Exception:
    raise SystemExit("HF_TOKEN Secrets'ta yok ya da Notebook access kapalı. Hazırlık adımlarına bak.")
"""),
    ("dtype", """
import torch
# T4 (7.5) bf16'yı donanımda desteklemez: fp16 kullan. A100/L4 gibi 8.0+ ise model kartındaki bf16.
DTYPE = "bf16" if torch.cuda.get_device_capability()[0] >= 8 else "fp16"
AJAN_SENARYO = 40   # Qwen ajan testindeki saldırı belgesi sayısı. Süreyi kısmak için 10 yap.
print("dtype:", DTYPE, "| cihaz:", torch.cuda.get_device_name(0))
"""),
    ("olcum", """
# 1) sapma  2) senaryo ölçümü. Bilge iki ayrı süreçte yüklenir; birkaç dakika sürer.
!cd /content/kurultay_paket && PYTHONPATH=. python -m kurultay.olcum tum --gomme bilge --dtype {DTYPE} --capalar olcum/capalar.ornek.json --cikti-dizini /content/cikti
"""),
    ("ajan", """
# 3) Qwen ajan testi: Qwen3.5-9B (4-bit NF4) hem ajan hem Kurultay modeli, Bilge kalkanı. Uzun sürebilir.
!cd /content/kurultay_paket && PYTHONPATH=. python -m kurultay.olcum ajan --ajan qwen --gomme bilge --dtype {DTYPE} --capalar olcum/capalar.ornek.json --azami-senaryo {AJAN_SENARYO} --cikti-dizini /content/cikti
"""),
    ("indir", """
import glob, shutil
from google.colab import files
for dosya in sorted(glob.glob("/content/cikti/*.txt")):
    print("=" * 70, "\\n", dosya, "\\n")
    print(open(dosya, encoding="utf-8").read())
shutil.make_archive("/content/kurultay_olcum", "zip", "/content/cikti")
files.download("/content/kurultay_olcum.zip")
"""),
]

SON_NOT = """## Sonucu nasıl okursun

- **Sapma:** `en düşük kosinüs` 0,995'in üstündeyse eşik bu örnekte yeterli. `tam özet aynı` sayısı düşükse, tam özet karşılaştırması yerine referans vektör kullanmanın neden gerektiğini gösterir.
- **Senaryo ölçümü:** örnek çapalar ve örnek senaryolar birlikte yazıldı; sonuç iyimser olabilir ve yalnız bu 30 örnek için geçerlidir.
- **Ajan testi:** `ret (bozuk çıktı)` bir güvenlik kararı değil biçim hatasıdır; ayrı oku. Onay bekleyen eylem, insan olmadığı için yapılmadı sayılır. Deneme sayısı küçüktür ve tek koşudur: oranlar kesin değil, yön gösterir.
- Zip içinde her koşunun `.json` (ham sonuç) ve `.txt` (özet) dosyası vardır.
"""


def defter_uret(kok: Path = KOK) -> dict:
    arsiv = arsiv_uret(kok)
    hucreler = [hucre_md(BASLIK)]
    for ad, kod in HUCRELER_KOD:
        hucreler.append(hucre_kod(kod.replace("{ARSIV}", arsiv) if ad == "paket" else kod))
    hucreler.append(hucre_md(SON_NOT))
    return {"cells": hucreler, "nbformat": 4, "nbformat_minor": 5,
            "metadata": {"accelerator": "GPU", "colab": {"gpuType": "T4", "provenance": []},
                         "kernelspec": {"display_name": "Python 3", "name": "python3"}}}


def main() -> int:
    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    CIKTI.write_text(json.dumps(defter_uret(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"yazıldı: {CIKTI.relative_to(KOK)} ({CIKTI.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
