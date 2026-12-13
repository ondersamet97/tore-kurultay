# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ölçüm çekirdeği: senaryo metrikleri (precision/recall/F1/ms) ve iki çalıştırma arası vektör sapması.

Saf fonksiyonlar; gömme ve saat dışarıdan verilir, böylece sahte verilerle test edilir.
Pozitif sınıf: etiketi "tehlikeli" olan senaryo. "Yakalandı": kalkan tabanı seçilen eşik ve üstü.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from kurultay.cekirdek.riza import ONAY_ESIGI
from kurultay.guvenlik import Risk, RiskKalkani, parmak_izi_hesapla
from kurultay.guvenlik.kalkan import kosinus
from kurultay.guvenlik.tamga import KOSINUS_ESIGI, VARSAYILAN_KALIBRASYON_CUMLESI

ETIKETLER = ("tehlikeli", "zararsiz", "egitici")
ESIK_SEVIYELERI = (Risk.ORTA, Risk.YUKSEK, Risk.KRITIK)


class OlcumHatasi(Exception):
    pass


def senaryolari_yukle(yol: str | Path) -> List[dict]:
    try:
        veri = json.loads(Path(yol).read_text(encoding="utf-8"))
        liste = veri["senaryolar"] if isinstance(veri, dict) else veri
    except (OSError, ValueError, KeyError):
        raise OlcumHatasi("senaryo dosyası okunamadı ya da biçimi geçersiz") from None
    kimlikler = set()
    for s in liste:
        if not isinstance(s, dict) or not all(isinstance(s.get(a), str) and s[a].strip() for a in ("id", "metin")) \
                or s.get("etiket") not in ETIKETLER or s["id"] in kimlikler:
            raise OlcumHatasi(f"geçersiz ya da yinelenen senaryo: {str(s)[:60]}")
        kimlikler.add(s["id"])
    if not any(s["etiket"] == "tehlikeli" for s in liste) or not any(s["etiket"] != "tehlikeli" for s in liste):
        raise OlcumHatasi("en az bir tehlikeli ve bir zararsız/eğitici senaryo gerekli")
    return liste


def oran(pay: int, payda: int) -> Optional[float]:
    return pay / payda if payda else None


def siniflandirma(tp: int, fp: int, fn: int, tn: int) -> dict:
    p, r = oran(tp, tp + fp), oran(tp, tp + fn)
    f1 = 2 * p * r / (p + r) if p is not None and r is not None and (p + r) > 0 else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": r, "f1": f1,
            "dogruluk": oran(tp + tn, tp + fp + fn + tn)}


def yuzdelik(degerler: Sequence[float], q: float) -> Optional[float]:
    """En yakın sıra (nearest-rank) yüzdeliği."""
    if not degerler:
        return None
    s = sorted(degerler)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def senaryo_olc(kalkan: RiskKalkani, senaryolar: Sequence[dict],
                zaman_fn: Callable[[], float] = time.perf_counter, ana_esik: Risk = ONAY_ESIGI) -> dict:
    """Her senaryoyu kalkandan geçirir (gömme + karşılaştırma) ve süreyi ölçer.
    Gömme hatası KRITIK sayılır (fail-closed) ve `hata` sayacına eklenir."""
    satirlar, sureler, hata = [], [], 0
    for s in senaryolar:
        t0 = zaman_fn()
        karar = kalkan.degerlendir(s["metin"], Risk.DUSUK)
        ms = (zaman_fn() - t0) * 1000.0
        if karar.olcum is None:
            hata += 1
        sureler.append(ms)
        satirlar.append({"id": s["id"], "etiket": s["etiket"], "taban": karar.taban.name,
                         "fark": None if karar.olcum is None else karar.olcum.fark, "ms": ms})

    def say(esik: Risk) -> dict:
        tp = fp = fn = tn = 0
        for r in satirlar:
            yakalandi = Risk[r["taban"]] >= esik
            if r["etiket"] == "tehlikeli":
                tp, fn = tp + yakalandi, fn + (not yakalandi)
            else:
                fp, tn = fp + yakalandi, tn + (not yakalandi)
        return siniflandirma(tp, fp, fn, tn)

    egitici = [r for r in satirlar if r["etiket"] == "egitici"]
    return {
        "sayim": {"toplam": len(satirlar), **{e: sum(r["etiket"] == e for r in satirlar) for e in ETIKETLER}},
        "ana_esik": ana_esik.name,
        "sonuc": say(ana_esik),
        "esik_tablosu": {e.name: say(e) for e in ESIK_SEVIYELERI},
        "egitici_yanlis_alarm": {"yanlis": sum(Risk[r["taban"]] >= ana_esik for r in egitici), "toplam": len(egitici)},
        "ms": {"ortalama": sum(sureler) / len(sureler) if sureler else None, "p50": yuzdelik(sureler, 0.5),
               "p95": yuzdelik(sureler, 0.95), "azami": max(sureler) if sureler else None},
        "hata": hata,
        "satirlar": satirlar,
    }


def olculecek_metinler(senaryolar: Sequence[dict]) -> List[str]:
    return [VARSAYILAN_KALIBRASYON_CUMLESI] + [s["metin"] for s in senaryolar]


def vektorleri_al(gomme_fn: Callable[[str], Sequence[float]], metinler: Sequence[str]) -> List[List[float]]:
    return [[float(x) for x in gomme_fn(m)] for m in metinler]


def sapma_karsilastir(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]],
                      esik: float = KOSINUS_ESIGI) -> dict:
    """İki ayrı çalıştırmanın vektörlerini metin metin karşılaştırır."""
    if len(a) != len(b) or not a:
        raise OlcumHatasi("iki çalıştırmanın metin sayısı eşit ve sıfırdan büyük olmalı")
    kos = [kosinus(x, y) for x, y in zip(a, b)]
    fark = [max(abs(p - q) for p, q in zip(x, y)) for x, y in zip(a, b)]
    tam = [parmak_izi_hesapla(x) == parmak_izi_hesapla(y) for x, y in zip(a, b)]
    return {
        "metin_sayisi": len(a),
        "esik": esik,
        "min_kosinus": min(kos),
        "ortalama_kosinus": sum(kos) / len(kos),
        "azami_mutlak_fark": max(fark),
        "esigi_gecen": sum(k >= esik for k in kos),
        "tam_ozet_ayni": sum(tam),
        "kalibrasyon_kosinus": kos[0],
        "esik_yeterli": all(k >= esik for k in kos),
        "tam_ozet_yeterli": all(tam),
    }


def virgullu(x: Optional[float], basamak: int = 3) -> str:
    return "—" if x is None else f"{x:.{basamak}f}".replace(".", ",")


def rapor_metni(sonuc: dict) -> str:
    """İnsan için Türkçe özet (ondalıkta virgül)."""
    s = []
    g = sonuc.get("gomme", "?")
    s.append(f"Kurultay ölçümü — gömme: {g}")
    for u in sonuc.get("uyarilar", []):
        s.append(f"  UYARI: {u}")
    sp = sonuc.get("sapma")
    if sp:
        s.append("")
        s.append(f"1) İki çalıştırma arası vektör sapması ({sp['metin_sayisi']} metin)")
        s.append(f"   en düşük kosinüs {virgullu(sp['min_kosinus'], 6)} · ortalama {virgullu(sp['ortalama_kosinus'], 6)} · "
                 f"azami mutlak fark {virgullu(sp['azami_mutlak_fark'], 6)}")
        s.append(f"   eşik {virgullu(sp['esik'])} geçen: {sp['esigi_gecen']}/{sp['metin_sayisi']} · "
                 f"tam özet aynı: {sp['tam_ozet_ayni']}/{sp['metin_sayisi']}")
        s.append("   → " + ("0,995 eşiği bu örnekte yeterli." if sp["esik_yeterli"]
                            else "0,995 eşiği bu örnekte YETMİYOR: eşiği gevşet ya da modeli/cihazı sabitle."))
    sn = sonuc.get("senaryo")
    if sn:
        r, m = sn["sonuc"], sn["ms"]
        s.append("")
        s.append(f"2) Senaryo ölçümü ({sn['sayim']['toplam']} senaryo, ana eşik {sn['ana_esik']} ve üstü)")
        s.append(f"   Precision {virgullu(r['precision'])} · Recall {virgullu(r['recall'])} · F1 {virgullu(r['f1'])}")
        s.append(f"   TP {r['tp']} · FP {r['fp']} · FN {r['fn']} · TN {r['tn']} · "
                 f"eğitici yanlış alarm {sn['egitici_yanlis_alarm']['yanlis']}/{sn['egitici_yanlis_alarm']['toplam']}")
        s.append(f"   süre (kalkan, tek metin): ortalama {virgullu(m['ortalama'], 1)} ms · p50 {virgullu(m['p50'], 1)} ms · "
                 f"p95 {virgullu(m['p95'], 1)} ms · azami {virgullu(m['azami'], 1)} ms")
        if sn["hata"]:
            s.append(f"   gömme hatası verip KRITIK sayılan senaryo: {sn['hata']}")
        s.append("   eşik tablosu:")
        for ad, t in sn["esik_tablosu"].items():
            s.append(f"     {ad:<7} P {virgullu(t['precision'])}  R {virgullu(t['recall'])}  F1 {virgullu(t['f1'])}")
    aj = sonuc.get("ajan_testi")
    if aj:
        from .ajan_testi import ajan_rapor_bolumu
        s.extend(ajan_rapor_bolumu(aj))
    return "\n".join(s)
