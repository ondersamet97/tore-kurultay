# Manuel kurulum: anahtar, tamga ve yerel yapılandırma

Bu dosyalar **sana özeldir** ve depoya **girmez** (`.gitignore` dışlar). Kendin üretir, kendin yerleştirirsin.

| Dosya | Nereye | Ne |
|---|---|---|
| `kurucu.key` | **depo dışı**, örn. `~/kurultay-gizli/kurucu.key` | ML-DSA-87 **özel** anahtar (32 bayt tohum, hex). Depoya yazılmaz |
| `kurucu_genel.pub` | `anahtarlar/kurucu_genel.pub` | ML-DSA-87 **genel** anahtar (2592 bayt; hex ya da ham) |
| `kurucu.tamga` | `anahtarlar/kurucu.tamga` | Modelin imzalı tamgası (JSON) |
| `kalkan.yerel.json` | `config/kalkan.yerel.json` | Çapaların, eşiklerin, sağlayıcı seçimin |

`anahtarlar/` klasörü, `*.key`, `*.tamga`, `*.enc`, `*.pem`, `.env*` git'e girmez.

## Paketler (hepsi isteğe bağlı, ihtiyacına göre)

```bash
pip3 install mldsa                                  # sunucuda imza doğrulama (saf Python, yalnız doğrulama)
pip3 install "cryptography>=48"                     # yalnız anahtar ve tamga ÜRETİRKEN
pip3 install sentence-transformers torch transformers   # yerel Bilge-embedding-1B
```

## 1. Anahtar çifti

```bash
python3 -m kurultay.guvenlik.tamga_araci anahtar-uret --ozel ~/kurultay-gizli/kurucu.key
```

Özel anahtar `0600` izinle ve **depo dışına** yazılır (depo içi yol reddedilir, var olan dosyanın üzerine yazılmaz). Genel anahtar `anahtarlar/kurucu_genel.pub` olur. Özel anahtarı parola korumalı bir kasada ya da şifreli diskte tut: araç dosyayı şifrelemez. Sunucu özel anahtara hiç dokunmaz.

## 2. Bilge modeli (isteğe bağlı: Mac'e indirmek zorunda değilsin)

Bilge'yi Mac'ine indirmek istemiyorsan `tamga_zorunlu: false` ve `kalkan.etkin: false` bırak; sunucu yine çalışır, ama kalkansız kapı kilitli kalır (`KALKAN_KAPALI`, `izin: false`). Kalkansız denemek için `guvenlik.kalkansiz_demo: true` yaz (yalnız demo) ya da `config/kalkan.demo.json` kopyala. Bilge ölçümleri için Colab defterini kullan (`colab/kurultay_olcum_colab.ipynb`). Model kilidi ve gömme tabanlı kalkan, gömme modelini çalıştıran makinede çalışır: Bilge'yi Mac'te çalıştırmazsan bu iki koruma Mac'te kapalı kalır.

`BILGEM-AI/Bilge-embedding-1B` kapılı bir modeldir: HuggingFace'te lisansı kabul et, sonra anahtarı **ortam değişkeni** olarak ver (`export HF_TOKEN=...`; dosyaya yazma). Model yerelde çalışır, metinlerin makineden çıkmaz. Model bir kez inince `"cevrimdisi": true` ile ağa hiç çıkmadan çalıştırabilirsin. Model kartı özel kod gerektirdiği için yükleme `trust_remote_code=True` ile yapılır; lisansı ve kodu kendin gözden geçir.

## 3. Tamga

```bash
python3 -m kurultay.guvenlik.tamga_araci tamga-uret --ozel ~/kurultay-gizli/kurucu.key
```

Araç, modeli yükleyip sabit kalibrasyon cümlesini gömer, yuvarlanmış vektörü referans yapar ve imzalar. `anahtarlar/kurucu.tamga` şu alanları taşır: `algoritma` (`ML-DSA-87`), `model_id`, `parmak_izi` (referansın özeti, imzalı), `imza` (hex), `referans` (vektör). Kapı imzayı, referansın bütünlüğünü ve canlı modelin referansa kosinüs benzerliğini (≥ 0,995) denetler. Dosya yoksa `TAMGA_EKSIK`, imza ya da referans bozuksa `TAMGA_RED`, model uyuşmazsa `MODEL_UYUSMAZLIGI` döner; model çağrılmaz. Tamgayı üretirken ve sunucuyu çalıştırırken aynı model ve aynı kurulumu kullan.

## 4. Yerel yapılandırma

```bash
cp config/kalkan.ornek.json config/kalkan.yerel.json
```

`kalkan.yerel.json` içinde kendi değerlerini yaz:

```json
"gomme":    { "ad": "bilge", "model": "BILGEM-AI/Bilge-embedding-1B", "cevrimdisi": false },
"guvenlik": { "tamga_zorunlu": true },
"kalkan":   { "etkin": true, "tehlike_capalari": ["<kendi cümlen>"], "egitici_capalari": ["<kendi cümlen>"] }
```

Örnekteki çapalar sahtedir; `kalkan.etkin` örnekte bilerek `false`. `etkin: true` iken çapa listesi boşsa sunucu açılmaz. Yollar `anahtarlar/...` için depo köküne görelidir, mutlak yol da verebilirsin (`genel_anahtar_yolu`, `tamga_yolu`).

Sağlayıcı örnekleri:

```json
"saglayici": { "ad": "ollama", "model": "<yerel-model-adi>" }
"saglayici": { "ad": "grok",   "model": "<model-adi>" }
```

Grok anahtarını **config'e yazma**, ortam değişkeni ver: `export XAI_API_KEY=...`. Ollama yalnız yerel adreste çalışır.

## 5. Sunucuyu aç

```bash
python3 -m kurultay.sunucu
curl -s http://127.0.0.1:4330/saglik     # "tamga": "acik" görmelisin
```

`tamga_zorunlu: true` iken şunlardan biri eksikse sunucu **açılmaz**: `mldsa` paketi, genel anahtar, tamga, geçerli imza, uyumlu gömme modeli. Açıldıktan sonra da her istek kapıdan geçer; model sessizce değişirse sonuç `KILITLI` olur.

## 6. Arka plan servisi (isteğe bağlı, macOS)

`config/launchd/dev.kurultay.yerel.plist.ornek` yalnız şablondur. `/MUTLAK/YOL/...` yer tutucularını kendi yollarınla değiştir, `.ornek` uzantısını at, `~/Library/LaunchAgents/` altına kopyala ve kendin yükle. Kurultay bunu senin yerine yüklemez. Servis `HF_TOKEN` gibi ortam değişkenlerini kendi `EnvironmentVariables` bloğundan alır; token'ı depodaki şablona yazma.

## 7. Claude Desktop / Claude Code (MCP)

`config/claude_mcp.ornek.json` içindeki `mcpServers.kurultay` bloğunu, yolu kendi klasörünle değiştirerek Claude yapılandırmana ekle. Önce yerel sunucu çalışmalı.

## Denetim listesi

- `git status` çıktısında `anahtarlar/`, `*.key`, `*.tamga`, `.env*`, `config/kalkan.yerel.json`, `durum/` görünmemeli.
- Özel anahtar depo dışında ve `0600` olmalı.
- API anahtarları ve `HF_TOKEN` yalnız ortam değişkeninde olmalı.
