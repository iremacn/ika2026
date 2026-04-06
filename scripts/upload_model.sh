#!/usr/bin/env bash
# IKA 2026 - Model Upload Scripti
#
# best.pt egitildikten sonra bu scripti calistirin:
#   bash scripts/upload_model.sh models/best.pt "ilk egitim, mAP50: 87%"
#
# Versiyon otomatik artar (v0.1.0-model, v0.2.0-model, ...)
set -euo pipefail

MODEL_FILE="${1:?Kullanim: $0 <model_dosyasi> [aciklama]}"
NOTE="${2:-Model yuklendi}"
REPO="iremacn/ika2026"

if [ ! -f "$MODEL_FILE" ]; then
    echo "Hata: $MODEL_FILE bulunamadi!"
    exit 1
fi

# Mevcut model versiyonlarini kontrol et
LATEST=$(gh release list --repo $REPO --limit 20 2>/dev/null | grep "model" | head -1 | awk '{print $1}' || echo "")

if [ -z "$LATEST" ]; then
    VERSION="v0.1.0-model"
else
    # Versiyon numarasini artir
    MINOR=$(echo "$LATEST" | grep -oP '0\.\K[0-9]+' | head -1 || echo "0")
    NEXT=$((MINOR + 1))
    VERSION="v0.${NEXT}.0-model"
fi

FILE_SIZE=$(du -h "$MODEL_FILE" | cut -f1)
echo "Model: $MODEL_FILE ($FILE_SIZE)"
echo "Versiyon: $VERSION"
echo "Repo: $REPO"
echo ""

gh release create "$VERSION" "$MODEL_FILE" \
    --repo "$REPO" \
    --title "YOLOv8 $VERSION" \
    --notes "$(cat <<EOF
## Model Bilgileri
- Dosya: $(basename $MODEL_FILE)
- Boyut: $FILE_SIZE
- Tarih: $(date +%d.%m.%Y)
- Not: $NOTE

## Kullanim
\`\`\`bash
gh release download $VERSION --repo $REPO --dir models/
\`\`\`
EOF
)"

echo ""
echo "Yuklendi: $VERSION"
echo "Indirmek icin: gh release download $VERSION --repo $REPO --dir models/"
