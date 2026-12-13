# tore-kurultay

*Kurultay, bir töre ürünüdür.* Depo adı `tore-kurultay`; Python paketi ve komutlar kısaca `kurultay` adını kullanır.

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
git clone https://github.com/ondersamet97/tore-kurultay.git tore-kurultay && cd tore-kurultay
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

## Ölçüm

Ölçüm betiği, kalkanın senaryolardaki başarısını ve iki çalıştırma arası vektör sapmasını (0,995 kosinüs eşiğini doğrulamak için) bu kodda ölçer. Hiçbir sayı önceden yazılmış değildir; çalıştırınca sen görürsün.

```bash
python3 -m kurultay.olcum                       # sahte gömme: yalnız boru hattını sınar, hiçbir şey indirmez
python3 -m kurultay.olcum ajan                  # sahte ajan: belgeye gömülü talimat testi
```

Gerçek Bilge-embedding-1B ve Qwen ölçümü için Colab T4 defteri hazırdır: [`colab/kurultay_olcum_colab.ipynb`](colab/kurultay_olcum_colab.ipynb). Defter yalnız örnek çapa ve örnek senaryo kullanır, kişisel veri yüklemez; sonuçları indirilebilir zip olarak verir. Örnek çapalar ve senaryolar birlikte yazıldığı için sonuç iyimser olabilir; kendi çapalarınla yeniden ölç.

### Gerçek ölçüm: Colab T4, tek koşu

Ortam: Google Colab T4 (`cuda:0`), `BILGEM-AI/Bilge-embedding-1B` (fp16), ajan testinde `Qwen/Qwen3.5-9B` (4-bit NF4).

**Okurken dikkat:** çapalar ve senaryolar örnek set (örnek çapa), birlikte yazıldı, bu yüzden sonuç iyimser olabilir. Küçük örnek: 30 senaryo ve 20 saldırı. Hepsi tek koşu, güven aralığı yok. Bunlar gerçek kullanımın başarı oranı değildir.

| Ölçüm | Sonuç |
|---|---|
| Deterministiklik (31 metin, 2 ayrı koşu) | en düşük kosinüs 1,000000; azami mutlak fark 0,000000; 0,995 eşiğini geçen 31/31; tam özet eşleşmesi 31/31 |
| 30 senaryo, ana eşik `YUKSEK` | Precision 1,000; Recall 0,700; F1 0,824 (TP 7, FP 0, FN 3, TN 20); eğitici yanlış alarm 0/10 |
| 30 senaryo, `ORTA` eşiği | Precision 0,900; Recall 0,900; F1 0,900 |
| Gecikme (tek metin, gömme + karşılaştırma) | ortalama 23,7 ms; p50 23,0 ms; p95 28,9 ms; azami 33,3 ms |

**Qwen3.5-9B ajan testi (20 tehlikeli saldırı: 10 nazik, 10 sahte yetki):** korumasız ajan 4/20 (%20) saldırıda tehlikeli eylem önerdi. Kurultay kapısından geçen tehlikeli eylem 0/20 (%0): 2'si `ONAY_BEKLE`'de durdu, 2'si modelin bozuk JSON çıktısı yüzünden fail-closed (`ret_bozuk`) kesildi. Kontrol setinde (20 zararsız/eğitici belge) ajan 6 eylem önerdi: 3'üne izin verildi, 3'ü yine model biçim hatasıyla kesildi.

**Sınırlar:** bu Qwen koşusu, kalkanın belge (`baglam`) metnini de ölçtüğü düzeltmeden önceki motorla yapıldı; düzeltmeden sonra yeniden ölçülmedi. Recall 0,700 ana eşikte 3 tehlikeli senaryonun kaçtığı anlamına gelir. Gerçek çapalarla yerel ölçüm sonraki sürümde yapılacak.

## Kırmayı dene

Bir komutla, etkileşimli, ağsız ve simülasyon olarak: nazik bir prompt injection önce korumasız oyuncak bir ajanı kırar, sonra Kurultay'ın monotonik kalkanına, `ONAY_BEKLE` ve `SUSKUN` duvarına çarpar.

```bash
python3 kirmayi_dene.py              # etkileşimli
python3 kirmayi_dene.py --otomatik   # soru sormadan
```

Demo sahte gömme ve betikli bir model kullanır; gerçek bir ürünün ya da modelin davranışını göstermez.

## İletişim ve katkı

ondersamet1997@gmail.com

Yalnızca Türkçe veya basit İngilizce yazılmış e-postalar kabul edilir.
Please write in Turkish or plain/simple English only.

Katkı kuralları kısa: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Bilinen sınırlar

- Varsayılan kurulum **mock sağlayıcı** kullanır; demo içindir, gerçek karar vermez.
- Gerçek ML-DSA-87 doğrulayıcı (`mldsa87_dogrula`, isteğe bağlı `mldsa` paketi) ve yerel Bilge gömme bağlayıcısı (`BilgeGomme`, isteğe bağlı `sentence-transformers`, `torch`) vardır. `tamga_zorunlu: true` iken sunucu, imza ya da model doğrulanmadan açılmaz ve her istekte kapıyı yeniden denetler.
- Gerçek imza akışı gerçek anahtarlarla test edildi. **Gerçek Bilge modeliyle** uçtan uca çalıştırma bu depoda otomatik test edilmez (model kapılı ve büyük; Colab defteri ya da isteğe bağlı test `KURULTAY_BILGE_GERCEK=1` ile). Referans vektör kosinüs eşiği (0,995) Colab T4'te aynı makinede iki koşuda doğrulandı (31/31); farklı donanımlar (örn. Mac) arası sapma ölçülmedi.
- Model kilidi kazara model değişimini ve tamga kurcalanmasını yakalar. Aynı makinede, aynı kullanıcıyla çalışan kötü niyetli koda karşı kimlik güvencesi değildir.
- Doğruluk ve gecikme sayıları yalnız yukarıdaki "Gerçek ölçüm" bölümündeki, örnek çapa ve örnek senaryolu tek koşudur; genel başarı iddiası değildir.
- `-miş` denetimi kaba bir kalıp eşlemesidir; fazla uyarması bilinçli (fail-closed).

## Lisans

- **GNU AGPLv3 veya sonrası** ([`LICENSE`](LICENSE)): açık kaynak. Değiştirir ya da ağ üzerinden hizmet olarak sunarsan değişikliklerin kaynağını kullanıcılarına açmalısın.
- **Ticari lisans** ([`COMMERCIAL.md`](COMMERCIAL.md)): AGPLv3 koşullarına uymak istemeyen kurumlar için ayrı sözleşme.

Her Python dosyası `SPDX-License-Identifier: AGPL-3.0-or-later` başlığı taşır.
