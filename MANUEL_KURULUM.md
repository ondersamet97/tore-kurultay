# Manuel kurulum: anahtar, tamga ve yerel yapılandırma

Bu üç dosya **sana özeldir** ve depoya **girmez** (`.gitignore` dışlar). Kendin oluşturur, kendin yerleştirirsin.

| Dosya | Nereye | Ne |
|---|---|---|
| `kurucu_genel.pub` | `anahtarlar/kurucu_genel.pub` | ML-DSA-87 **genel** anahtarın (doğrulama için) |
| `kurucu.tamga` | `anahtarlar/kurucu.tamga` | Modelin ve parmak izinin imzalı tamgası (JSON) |
| `kalkan.yerel.json` | `config/kalkan.yerel.json` | Çapaların, eşiklerin, sağlayıcı seçimin |

Klasör köküne göre: `anahtarlar/` yoksa oluştur (`mkdir anahtarlar`). Bu klasör ve `*.key`, `*.tamga`, `*.enc`, `*.pem`, `.env*` dosyaları git'e girmez.

## 1. Özel anahtar

Özel anahtarı (`kurucu.key`) **bu depoda tutma**. Parola korumalı olarak depo dışında sakla. Kurultay yalnız genel anahtarı okur; imzalama sahibin tarafında yapılır (`tamga_olustur`, `kurultay/guvenlik/tamga.py`).

## 2. Tamga

`kurucu.tamga` şu alanları taşıyan JSON dosyasıdır:

```json
{
  "algoritma": "ML-DSA-87",
  "model_id": "BILGEM-AI/Bilge-embedding-1B",
  "parmak_izi": "<kalibrasyon cümlesinin vektör parmak izi, 64 hex>",
  "imza": "<ML-DSA-87 imzası, hex>"
}
```

İmzalanan bayt dizisi `tamga_yuku(...)` ile üretilir. Dosya yoksa `TAMGA_EKSIK`, imza geçersizse `TAMGA_RED`, model ya da parmak izi uyuşmazsa `MODEL_UYUSMAZLIGI` döner ve model çağrılmaz.

## 3. Yerel yapılandırma

```bash
cp config/kalkan.ornek.json config/kalkan.yerel.json
```

Sonra kendi tehlike ve eğitici çapa cümlelerini, eşiklerini ve sağlayıcını yaz. `kalkan.yerel.json` varsa örnek dosyanın yerine o okunur.

Sağlayıcı örnekleri (`config/kalkan.yerel.json` içinde):

```json
"saglayici": { "ad": "ollama", "model": "<yerel-model-adi>" }
"saglayici": { "ad": "grok",   "model": "<model-adi>" }
```

Grok anahtarını **config'e yazma**, ortam değişkeni olarak ver: `export XAI_API_KEY=...`. Ollama yalnız yerel adreste çalışır.

## 4. Arka plan servisi (isteğe bağlı, macOS)

`config/launchd/dev.kurultay.yerel.plist.ornek` yalnız şablondur. Kullanmak için `/MUTLAK/YOL/...` yer tutucularını kendi yollarınla değiştir, `.ornek` uzantısını at, `~/Library/LaunchAgents/` altına kopyala ve kendin yükle. Kurultay bunu senin yerine yüklemez.

## 5. Claude Desktop / Claude Code (MCP)

`config/claude_mcp.ornek.json` içindeki `mcpServers.kurultay` bloğunu, yolu kendi klasörünle değiştirerek Claude yapılandırmana ekle. Önce yerel sunucu çalışmalı (`python3 -m kurultay.sunucu`).

## Denetim listesi

- `git status` çıktısında `anahtarlar/`, `*.key`, `*.tamga`, `.env*`, `config/kalkan.yerel.json`, `durum/` görünmemeli.
- Ortam değişkeni dışında hiçbir yerde API anahtarı olmamalı.
