#!/usr/bin/env bash
# IKA 2026 - Model Surum Kayit Scripti (TAKIM-ICI, public release YOK)
#
# POLITIKA (models/README.md + proje kurali): YOLO agirliklari rakip TEKNOFEST
# takimlarina sizmamasi icin ASLA public GitHub Release ile paylasilmaz.
# Modeller takim-ici ozel kanal (sifreli paylasim/USB) ile dagitilir; repo'da
# yalniz .gitignore'lu models/ klasorunde tutulur.
#
# Bu script model YUKLEMEZ; yalnizca yerel surum kaydi (manifest) tutar:
# sha256 + boyut + tarih + not. Boylece takim hangi agirligin hangi surum
# oldugunu sizinti riski olmadan dogrulayabilir.
#
# Kullanim:
#   bash scripts/upload_model.sh models/best-3.pt "best-3 v2, mAP50: 91%"
set -euo pipefail

MODEL_FILE="${1:?Kullanim: $0 <model_dosyasi> [aciklama]}"
NOTE="${2:-Model surum kaydi}"
MANIFEST="models/MANIFEST.md"

if [ ! -f "$MODEL_FILE" ]; then
    echo "Hata: $MODEL_FILE bulunamadi!"
    exit 1
fi

# Cross-platform sha256 (Linux: sha256sum, macOS: shasum -a 256)
if command -v sha256sum >/dev/null 2>&1; then
    SHA=$(sha256sum "$MODEL_FILE" | awk '{print $1}')
elif command -v shasum >/dev/null 2>&1; then
    SHA=$(shasum -a 256 "$MODEL_FILE" | awk '{print $1}')
else
    echo "Hata: sha256sum/shasum bulunamadi!"
    exit 1
fi

FILE_SIZE=$(du -h "$MODEL_FILE" | cut -f1)
DATE=$(date +%d.%m.%Y\ %H:%M)
BASENAME=$(basename "$MODEL_FILE")

# Manifest yoksa basligi olustur
if [ ! -f "$MANIFEST" ]; then
    cat > "$MANIFEST" <<'HDR'
# IKA 2026 — Model Surum Manifesti (takim-ici)

Modeller public paylasilmaz; bu tablo yalniz surum/dogrulama kaydidir.
Agirlik dosyalari .gitignore'da; ozel kanalla dagitilir.

| Tarih | Dosya | Boyut | SHA256 (kisa) | Not |
|---|---|---|---|---|
HDR
fi

echo "| $DATE | $BASENAME | $FILE_SIZE | ${SHA:0:12} | $NOTE |" >> "$MANIFEST"

echo "Model surum kaydi eklendi (public release YAPILMADI):"
echo "  Dosya : $BASENAME ($FILE_SIZE)"
echo "  SHA256: $SHA"
echo "  Kayit : $MANIFEST"
echo ""
echo "Takim-ici dagitim: ozel kanal (sifreli paylasim/USB). Public release yasak."
