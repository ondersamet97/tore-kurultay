#!/usr/bin/env bash
# Yerel commit betiği. push İÇERMEZ; yayın yalnız sahibin açık sözüyle, elle yapılır.
set -euo pipefail
cd "$(dirname "$0")"

MESAJ="${1:-}"
if [ -z "$MESAJ" ]; then
  echo "kullanım: ./kayit.sh \"commit mesajı\"" >&2
  exit 2
fi

if [ ! -d .git ]; then
  git init -q -b main
fi

echo "== testler =="
python3 -m unittest discover -s testler -t . -q

git add -A

# sır koruması: yasaklı dosya türleri sahneye girdiyse dur
YASAK='(\.key|\.tamga|\.enc|\.pem)$|(^|/)\.env(\..*)?$|(^|/)anahtarlar/|(^|/)config/kalkan\.yerel\.json$|(^|/)durum/|\.log$'
if git diff --cached --name-only | grep -E "$YASAK"; then
  echo "DUR: yukarıdaki dosyalar sır olabilir; commit yapılmadı." >&2
  git reset -q
  exit 1
fi

git status --short
git commit -q -m "$MESAJ"
git log --oneline -1
echo "tamam (yerel). push yapılmadı."
