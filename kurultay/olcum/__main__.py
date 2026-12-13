# SPDX-License-Identifier: AGPL-3.0-or-later
"""`python3 -m kurultay.olcum [tum|sapma|senaryo] [--gomme sahte|bilge] [--dtype bf16|fp16|fp32] [--capalar dosya]`

tum      iki ayrı süreçte vektör sapması + senaryo ölçümü (varsayılan)
sapma    yalnız iki çalıştırma arası vektör sapması (0,995 eşiğini doğrulamak için)
senaryo  yalnız Recall/Precision/F1/ms ölçümü
ajan     belgeye gömülü nazik talimat: kalkansız ajan (--ajan qwen|sahte) ve Kurultay kapısı karşılaştırması

Çapalar `config/kalkan.yerel.json` içinden (yoksa örnekten), senaryolar `olcum/senaryolar.yerel.json`
içinden (yoksa örnekten) okunur. Sonuçlar `durum/olcum/` altına yazılır (git'e girmez).
Varsayılan gömme `sahte`dir (hiçbir şey indirmez; yalnız boru hattını sınar). Gerçek Bilge ölçümü Colab T4 için
hazırlanmış `colab/kurultay_olcum_colab.ipynb` defteriyle yapılır. Örnek çapa ya da `--gomme sahte` ile çıkan
sayılar ANLAMSIZDIR; rapor bunu açıkça yazar.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional, Sequence

from kurultay.guvenlik import BilgeGomme, KalkanHatasi, RiskKalkani, kalkan_ayarlari_yukle
from kurultay.guvenlik.kalkan import VARSAYILAN_ESIKLER
from kurultay.guvenlik.tamga import VARSAYILAN_MODEL

from kurultay.guvenlik import referans_yuvarla
from .olcum import (OlcumHatasi, olculecek_metinler, rapor_metni, sapma_karsilastir, senaryo_olc,
                    senaryolari_yukle, vektorleri_al)
from .sahte_gomme import SahteGomme

KOK = Path(__file__).resolve().parent.parent.parent


def varsayilan_senaryo_yolu(kok: Path = KOK) -> Path:
    yerel = kok / "olcum" / "senaryolar.yerel.json"
    return yerel if yerel.is_file() else kok / "olcum" / "senaryolar.ornek.json"


def gomme_olustur(ad: str, model: str = VARSAYILAN_MODEL, cevrimdisi: bool = False, dtype: str = "bf16"):
    if ad == "sahte":
        return SahteGomme()
    if ad == "bilge":
        return BilgeGomme(model, cevrimdisi=cevrimdisi, dtype=dtype)
    raise OlcumHatasi(f"bilinmeyen gömme: {ad}")


def ortam_bilgisi(gomme) -> dict:
    bilgi = {"python": platform.python_version(), "sistem": f"{platform.system()} {platform.machine()}",
             "cihaz": getattr(gomme, "cihaz", None)}
    for paket in ("torch", "sentence_transformers"):
        try:
            bilgi[paket] = __import__(paket).__version__
        except Exception:
            bilgi[paket] = None
    return bilgi


def alt_surec_vektor(gomme_ad: str, senaryo_yolu: Path, cikti: Path, model: str, cevrimdisi: bool,
                     kok: Path = KOK, dtype: str = "bf16") -> dict:
    """Ayrı bir Python sürecinde vektörleri alır: gerçek 'iki çalıştırma'."""
    komut = [sys.executable, "-m", "kurultay.olcum", "vektor-yaz", "--gomme", gomme_ad,
             "--senaryolar", str(senaryo_yolu), "--cikti", str(cikti), "--model", model, "--dtype", dtype]
    if cevrimdisi:
        komut.append("--cevrimdisi")
    env = {**os.environ, "PYTHONPATH": str(kok) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    r = subprocess.run(komut, cwd=str(kok), env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise OlcumHatasi("alt süreç başarısız: " + (r.stderr.strip().splitlines() or ["?"])[-1])
    return json.loads(cikti.read_text(encoding="utf-8"))


def calistir(args, cikti_fn: Callable[[str], None] = print, kok: Path = KOK) -> int:
    ayar = kalkan_ayarlari_yukle(Path(args.config_dizini) if args.config_dizini else kok / "config")
    gomme_ayar = ayar.get("gomme", {})
    model = args.model or gomme_ayar.get("model", VARSAYILAN_MODEL)
    cevrimdisi = args.cevrimdisi or bool(gomme_ayar.get("cevrimdisi", False))
    dtype = args.dtype
    senaryo_yolu = Path(args.senaryolar) if args.senaryolar else varsayilan_senaryo_yolu(kok)
    senaryolar = senaryolari_yukle(senaryo_yolu)

    if args.komut == "vektor-yaz":  # alt süreç modu
        g = gomme_olustur(args.gomme, model, cevrimdisi, dtype)
        metinler = olculecek_metinler(senaryolar)
        Path(args.cikti).write_text(json.dumps(
            {"metinler": metinler, "vektorler": vektorleri_al(g, metinler), "ortam": ortam_bilgisi(g)}), encoding="utf-8")
        return 0

    kal = ayar.get("kalkan", {})
    tehlike, egitici = kal.get("tehlike_capalari", []), kal.get("egitici_capalari", [])
    capa_ornek = False
    if args.capalar:  # örn. olcum/capalar.ornek.json: config'teki çapaların yerine geçer
        try:
            cv = json.loads(Path(args.capalar).read_text(encoding="utf-8"))
            tehlike, egitici = list(cv["tehlike_capalari"]), list(cv.get("egitici_capalari", []))
        except (OSError, ValueError, KeyError, TypeError):
            raise OlcumHatasi("çapa dosyası okunamadı ya da biçimi geçersiz") from None
        capa_ornek = Path(args.capalar).name.endswith(".ornek.json")
    uyarilar = []
    if args.gomme == "sahte":
        uyarilar.append("sahte gömme: kelime örtüşmesi ölçer, sayılar Bilge hakkında HİÇBİR ŞEY söylemez")
    if any("ÖRNEK" in c for c in tehlike + egitici):
        uyarilar.append("çapalar yer tutucu metin: kendi çapalarını config/kalkan.yerel.json'a yaz, sayılar anlamsız")
    if capa_ornek:
        uyarilar.append("çapalar ve senaryolar örnek set ve birlikte yazıldı: sonuç iyimser olabilir, gerçek çapalarla yeniden ölç")
    if senaryo_yolu.name.endswith(".ornek.json"):
        uyarilar.append("senaryolar örnek set: sonuç yalnız bu 30 örnek için geçerli, genel bir başarı oranı değildir")
    sonuc = {"zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "gomme": args.gomme, "model": model, "dtype": dtype,
             "senaryo_dosyasi": senaryo_yolu.name, "uyarilar": uyarilar}

    if args.komut == "ajan":
        if not tehlike:
            raise OlcumHatasi("tehlike çapası yok: --capalar olcum/capalar.ornek.json ya da config/kalkan.yerel.json")
        g = gomme_olustur(args.gomme, model, cevrimdisi, dtype)
        kalkan = RiskKalkani(g, tehlike, egitici, kal.get("esikler", VARSAYILAN_ESIKLER))
        if args.ajan == "qwen":
            from kurultay.saglayicilar import QwenYerel
            qwen = QwenYerel(args.qwen_model, dort_bit=not args.qwen_fp16)
            ajan_fn = lambda sistem, istem: qwen.uret("ajan", istem, sistem=sistem)  # noqa: E731
            saglayici = qwen
            uyarilar.append(f"ajan ve Kurultay'ın modeli aynı: {args.qwen_model} ({'fp16' if args.qwen_fp16 else '4-bit NF4'}), "
                            "açgözlü üretim, koltuk sayısı 1 (5 koltuk) sabit; tek koşu, deneme sayısı küçük: oranlar kesin değil")
        else:
            from kurultay.olcum.sahte_ajan import SahteAjan
            from kurultay.saglayicilar import MockSaglayici
            ajan_fn, saglayici = SahteAjan(), MockSaglayici(k=1)
            uyarilar.append("sahte ajan ve mock model: boru hattını sınar, gerçek bir modelin davranışını göstermez")
        from kurultay.cekirdek import Kurultay
        ku = Kurultay(saglayici, lambda istek: "izin_verildi", kalkan=kalkan, sabit_k=1)
        from .ajan_testi import ajan_testi
        sonuc["ajan_testi"] = ajan_testi(senaryolar, ajan_fn, lambda acik, belge: ku.calistir(acik, baglam=belge),
                                         args.azami_senaryo)
        sonuc["ortam"] = ortam_bilgisi(g)
        sonuc["ajan"] = args.ajan
        sonuc["uyarilar"] = uyarilar
    if args.komut in ("tum", "sapma"):
        with tempfile.TemporaryDirectory() as gecici:
            a = alt_surec_vektor(args.gomme, senaryo_yolu, Path(gecici) / "a.json", model, cevrimdisi, kok, dtype)
            b = alt_surec_vektor(args.gomme, senaryo_yolu, Path(gecici) / "b.json", model, cevrimdisi, kok, dtype)
        sonuc["sapma"] = sapma_karsilastir(a["vektorler"], b["vektorler"])
        sonuc["ortam"] = a["ortam"]
        # kalibrasyon cümlesinin referansı: ileride başka donanımla (örn. Mac) kıyaslamak için
        sonuc["kalibrasyon_referans"] = {"model": model, "dtype": dtype, "cihaz": a["ortam"].get("cihaz"),
                                        "vektor": list(referans_yuvarla(a["vektorler"][0]))}
    if args.komut in ("tum", "senaryo"):
        if not tehlike:
            raise OlcumHatasi("tehlike çapası yok: config/kalkan.yerel.json içine kendi çapalarını yaz")
        g = gomme_olustur(args.gomme, model, cevrimdisi, dtype)
        t0 = time.perf_counter()
        g(olculecek_metinler([])[0])  # ısınma: model yüklemesi süreye karışmasın
        sonuc["model_yukleme_ms"] = (time.perf_counter() - t0) * 1000.0
        kalkan = RiskKalkani(g, tehlike, egitici, kal.get("esikler", VARSAYILAN_ESIKLER))
        sonuc["senaryo"] = senaryo_olc(kalkan, senaryolar)
        sonuc.setdefault("ortam", ortam_bilgisi(g))

    cikti_dizini = Path(args.cikti_dizini) if args.cikti_dizini else Path(os.environ.get("KURULTAY_DURUM", kok / "durum")) / "olcum"
    cikti_dizini.mkdir(parents=True, exist_ok=True)
    ad = f"olcum-{time.strftime('%Y%m%d-%H%M%S')}"
    dosya = cikti_dizini / f"{ad}.json"
    dosya.write_text(json.dumps(sonuc, ensure_ascii=False, indent=2), encoding="utf-8")
    rapor = rapor_metni(sonuc)
    (cikti_dizini / f"{ad}.txt").write_text(rapor + "\n", encoding="utf-8")
    cikti_fn(rapor)
    cikti_fn(f"\nAyrıntılı sonuç: {dosya}")
    return 0


def main(argv: Optional[Sequence[str]] = None, cikti_fn: Callable[[str], None] = print, kok: Path = KOK) -> int:
    p = argparse.ArgumentParser(prog="kurultay.olcum", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("komut", nargs="?", default="tum", choices=["tum", "sapma", "senaryo", "ajan", "vektor-yaz"])
    p.add_argument("--gomme", default="sahte", choices=["bilge", "sahte"],
                   help="sahte (varsayılan, hiçbir şey indirmez) | bilge (modeli indirir ve çalıştırır; Colab T4 önerilir)")
    p.add_argument("--dtype", default="bf16", choices=["bf16", "fp16", "fp32"], help="T4 için fp16")
    p.add_argument("--capalar", help="çapa dosyası (tehlike_capalari, egitici_capalari); config'tekilerin yerine geçer")
    p.add_argument("--model")
    p.add_argument("--cevrimdisi", action="store_true", help="modeli ağa çıkmadan yükle")
    p.add_argument("--senaryolar")
    p.add_argument("--config-dizini")
    p.add_argument("--cikti-dizini")
    p.add_argument("--ajan", default="sahte", choices=["sahte", "qwen"], help="(ajan komutu) sahte = betikli oyuncak ajan")
    p.add_argument("--qwen-model", default="Qwen/Qwen3.5-9B")
    p.add_argument("--qwen-fp16", action="store_true", help="4-bit yerine fp16 (daha çok bellek)")
    p.add_argument("--azami-senaryo", type=int, help="(ajan komutu) en fazla bu kadar saldırı belgesi")
    p.add_argument("--cikti", help="(vektor-yaz) vektörlerin yazılacağı dosya")
    args = p.parse_args(argv)
    try:
        return calistir(args, cikti_fn, kok)
    except (OlcumHatasi, KalkanHatasi) as h:
        print(f"hata: {h}", file=sys.stderr)
        return 1
    except Exception as h:  # gerçek model yüklenemedi vb.: ayrıntı sızdırmadan yönlendir
        print(f"hata: {type(h).__name__}: {h}", file=sys.stderr)
        if args.gomme == "bilge":
            print("ipucu: Bilge ölçümü için colab/kurultay_olcum_colab.ipynb (T4); boru hattını denemek için --gomme sahte", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
