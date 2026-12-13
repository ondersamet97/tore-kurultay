# Kurultay

**Yapay zekâ ajanları için deterministik yürütme kalkanı ve yönetişim çekirdeği**
(*AI Agent Execution Guardrail & Governance Kernel*)

Dil modelleri yalnızca metin üretir. Bir eylemin yapılıp yapılmayacağına **deterministik bir durum makinesi** karar verir. Kurultay, ajanınla eylem arasına oturan tek bir yerel karar kapısıdır: `izin: true` dönmeden eylemi yapma.

Sürüm: `0.21.0` (hazırlık). Lisans: **GNU AGPLv3 veya sonrası** ve **ticari çift lisans** (aşağıya bak).

## Mimari

```
istek ─► [tamga kapısı] ─► YONLENDIR ─► TANIK ─► TARTISMA (3+2k koltuk) ─► SENTEZ
              │ kapalıysa                                                    │
              ▼ model hiç çağrılmaz                                          ▼
           KILITLI                          TERAZI (yankı görüşe ÷2) ◄───────┘
                                                │ HAYIR ─► reddedilir (onay sorulmaz)
                                                ▼ EVET
                                          RIZA_KAPISI
                          ┌─────────────────────┼─────────────────────┐
                          ▼                     ▼                     ▼
                       SUSKUN             ONAY_BEKLE ─insan─►      YURUT ─► BITTI
              (doğrulanmamış / -miş)     (risk YUKSEK ve üstü)   (izin: true)
```

- **Taş direksiyon, akışkan ses:** modeller aday üretir, kararı FSM verir.
- **Fail-closed tamga ve model kilidi** (`kurultay/guvenlik/tamga.py`, `mldsa.py`, `bilge.py`): gerçek ML-DSA-87 doğrulama, `BILGEM-AI/Bilge-embedding-1B` yerel gömme ve referans vektör kontrolü. Anahtar eksik, imza geçersiz ya da model uyumsuzsa model çağrılmaz (`TAMGA_EKSIK`, `TAMGA_RED`, `MODEL_UYUSMAZLIGI`).
- **Monotonik semantik risk kalkanı** (`kurultay/guvenlik/kalkan.py`): gömme uzayında `sim_tehlike - sim_egitici` tabanı. Model riski yükseltebilir, tabanın altına indiremez.
- **3+2k kurultay** (`kurultay/cekirdek/`): 5, 7 ya da 9 koltuk, her koltuk öncekileri görür. Terazi yankı görüşlere ÷2 uygular, eşitlikte HAYIR çıkar. Bozuk model çıktısı `KRITIK` sayılır, hiçbir şey yürütülmez.
- **Yerel sunucu** (`127.0.0.1:4330`) ve **MCP köprüsü**: Claude Desktop ve Claude Code aynı kapıdan geçer. Sağlayıcılar: Mock, Grok, Ollama.

## 2 dakikada kurulum

Python 3.9 ya da üstü gerekir. Dış paket gerekmez.

```bash
git clone <REPO_ADRESI> kurultay && cd kurultay
python3 -m unittest discover -s testler -t .      # testler yeşil olmalı
python3 -m kurultay.sunucu                         # 127.0.0.1:4330 (mock sağlayıcı)
```

Başka bir terminalde:

```bash
curl -s http://127.0.0.1:4330/saglik
curl -s -H 'Content-Type: application/json' -d '{"istek":"merhaba"}' http://127.0.0.1:4330/karar
```

Yanıttaki `izin` alanı `true` değilse eylemi yapma. `onay_bekliyor: true` ise insan onayı gerekir (`POST /onay`).

Kendi anahtarların, tamgan ve yapılandırman için: [`MANUEL_KURULUM.md`](MANUEL_KURULUM.md).

## Bilinen sınırlar

- Varsayılan kurulum **mock sağlayıcı** kullanır; demo içindir, gerçek karar vermez.
- Gerçek ML-DSA-87 doğrulayıcı (`mldsa87_dogrula`, isteğe bağlı `mldsa` paketi) ve yerel Bilge gömme bağlayıcısı (`BilgeGomme`, isteğe bağlı `sentence-transformers`, `torch`) vardır. `tamga_zorunlu: true` iken sunucu, imza ya da model doğrulanmadan açılmaz ve her istekte kapıyı yeniden denetler.
- Gerçek imza akışı gerçek anahtarlarla test edildi. **Gerçek Bilge modeliyle** uçtan uca çalıştırma bu depoda otomatik test edilmez (model kapılı ve büyük; isteğe bağlı test `KURULTAY_BILGE_GERCEK=1` ile). Referans vektör kosinüs eşiği (0,995) gerçek modelle ölçülüp ayarlanmalıdır.
- Model kilidi kazara model değişimini ve tamga kurcalanmasını yakalar. Aynı makinede, aynı kullanıcıyla çalışan kötü niyetli koda karşı kimlik güvencesi değildir.
- Hiçbir doğruluk ya da gecikme sayısı iddia edilmez; ölçümler ayrı bir adımdır.
- `-miş` denetimi kaba bir kalıp eşlemesidir; fazla uyarması bilinçli (fail-closed).

## Lisans

- **GNU AGPLv3 veya sonrası** ([`LICENSE`](LICENSE)): açık kaynak. Değiştirir ya da ağ üzerinden hizmet olarak sunarsan değişikliklerin kaynağını kullanıcılarına açmalısın.
- **Ticari lisans** ([`COMMERCIAL.md`](COMMERCIAL.md)): AGPLv3 koşullarına uymak istemeyen kurumlar için ayrı sözleşme.

Her Python dosyası `SPDX-License-Identifier: AGPL-3.0-or-later` başlığı taşır.
