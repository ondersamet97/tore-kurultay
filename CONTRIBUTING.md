# Katkı ve çift lisans notu

Katkın için teşekkürler. Kurultay iki lisansla sunulur (bkz. [`COMMERCIAL.md`](COMMERCIAL.md)): **GNU AGPLv3 veya sonrası** ve **ticari lisans**. Ağır bir CLA istemiyoruz; yalnızca şu kısa kural geçerlidir.

## Katkı koşulu

Bir değişiklik (pull request, yama, e-posta ile gönderilen kod) göndererek şunları kabul edersin:

1. Katkı sana aittir ya da göndermeye hakkın vardır.
2. Katkı projenin açık kaynak lisansıyla, **GNU AGPLv3 veya sonrası** altında yayımlanır.
3. Proje bakımcısı katkını, çift lisansın sürdürülebilmesi için **ticari lisansla da** sunabilir. Telif hakkı sende kalır; yalnızca bu ek lisanslama iznini verirsin.

Büyük ya da hukuken hassas katkılarda imzalı ayrı bir anlaşma istenebilir.

## Kurallar

- Testler yeşil olmalı: `python3 -m unittest discover -s testler -t .`
- Python 3.9 ile uyumlu kal (`from __future__ import annotations`; çıplak `X | Y` anotasyonu yok).
- Depoya anahtar, `.tamga`, `.env`, kişisel veri, kişisel yol ya da gerçek çapa metni koyma. `.gitignore` bunları dışlar; yine de kendin kontrol et.
- Ölçüm sayısı iddia ediyorsan, nasıl ölçtüğünü ve neyi kapsamadığını yaz.
- Her Python dosyasının başında `# SPDX-License-Identifier: AGPL-3.0-or-later` satırı olur.

## İletişim

Ticari lisans ve katkı soruları için adres [`COMMERCIAL.md`](COMMERCIAL.md) içinde. Yalnızca Türkçe veya basit İngilizce.

---

**English (short).** By submitting a contribution you confirm that you have the right to submit it, that it is licensed under GNU AGPLv3 or later, and that the maintainer may also offer it under the commercial license (you keep the copyright). No heavy CLA. Please write in Turkish or plain/simple English only.
