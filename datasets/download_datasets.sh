#!/usr/bin/env bash
# =============================================================================
# download_datasets.sh - Teknofest IKA 2026 Veri Seti Indirme ve Hazırlama
# =============================================================================
# Bu betik, otonom araç (İKA) projesi icin gerekli veri setlerini indirir,
# klasor yapısını olusturur ve veri artırma (augmentation) islemlerini yapar.
#
# Desteklenen veri setleri:
#   - FSOCO (Formula Student Objects in Context) - koni tespiti
#   - Trafik isaretleri (Roboflow uzerinden)
#
# Kullanım:
#   ./download_datasets.sh [SECENEK]
#
# Secenekler:
#   --help, -h          Bu yardım mesajını goster
#   --fsoco             Sadece FSOCO veri setini indir
#   --traffic-signs     Sadece trafik isareti veri setini indir
#   --augment           Veri artırma islemini calistir
#   --clean             Onceki indirmeleri temizle ve sifırdan basla
#   --output-dir DIR    Cikti klasoru (varsayılan: mevcut klasor)
# =============================================================================

set -euo pipefail

# --- Renk Kodları ---
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # Renk sıfırlama

# --- Varsayılan Degiskenler ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${SCRIPT_DIR}"
DOWNLOAD_FSOCO=false
DOWNLOAD_TRAFFIC=false
RUN_AUGMENT=false
CLEAN_FIRST=false
DOWNLOAD_ALL=true

# Roboflow API anahtarı (cevre degiskeninden veya buradan ayarlanır)
ROBOFLOW_API_KEY="${ROBOFLOW_API_KEY:-}"

# FSOCO indirme baglantısı (GitHub releases)
FSOCO_URL="https://github.com/fsoco/fsoco-dataset/releases/download/v2.0/fsoco_bounding_boxes_train.zip"
FSOCO_VAL_URL="https://github.com/fsoco/fsoco-dataset/releases/download/v2.0/fsoco_bounding_boxes_val.zip"

# Roboflow trafik isareti veri seti
ROBOFLOW_WORKSPACE="ika-teknofest"
ROBOFLOW_PROJECT="traffic-signs-detection"
ROBOFLOW_VERSION="1"

# --- Fonksiyonlar ---

print_banner() {
    echo -e "${CYAN}"
    echo "╔═══════════════════════════════════════════════════════════════╗"
    echo "║         Teknofest IKA 2026 - Veri Seti Indirme Araci        ║"
    echo "║                   Insansız Kara Araci                       ║"
    echo "╚═══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

show_help() {
    print_banner
    echo "Kullanım: $(basename "$0") [SECENEK]"
    echo ""
    echo "Bu betik, IKA projesi icin gerekli veri setlerini indirir ve hazırlar."
    echo ""
    echo "Secenekler:"
    echo "  --help, -h          Bu yardım mesajını goster"
    echo "  --fsoco             Sadece FSOCO (koni) veri setini indir"
    echo "  --traffic-signs     Sadece trafik isareti veri setini indir"
    echo "  --augment           Indirdikten sonra veri artırma islemini calistir"
    echo "  --clean             Onceki indirmeleri temizle ve sifırdan basla"
    echo "  --output-dir DIR    Cikti klasoru (varsayılan: ${OUTPUT_DIR})"
    echo ""
    echo "Cevre Degiskenleri:"
    echo "  ROBOFLOW_API_KEY    Roboflow API anahtarı (trafik isaretleri icin gerekli)"
    echo ""
    echo "Ornekler:"
    echo "  $(basename "$0")                          # Tum veri setlerini indir"
    echo "  $(basename "$0") --fsoco                  # Sadece FSOCO indir"
    echo "  $(basename "$0") --traffic-signs --augment # Trafik isaretleri + artırma"
    echo "  $(basename "$0") --clean --augment        # Temizle, indir, artır"
    echo ""
    echo "Not: Roboflow veri seti icin API anahtarı gereklidir."
    echo "     https://app.roboflow.com adresinden ucretsiz hesap olusturabilirsiniz."
}

log_info() {
    echo -e "${GREEN}[BİLGİ]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[UYARI]${NC} $1"
}

log_error() {
    echo -e "${RED}[HATA]${NC} $1"
}

log_step() {
    echo -e "${BLUE}[ADIM]${NC} $1"
}

# Gerekli araclarin kurulu olup olmadıgını kontrol et
check_dependencies() {
    log_step "Bagimlilıklar kontrol ediliyor..."

    local missing=()

    if ! command -v wget &>/dev/null && ! command -v curl &>/dev/null; then
        missing+=("wget veya curl")
    fi

    if ! command -v unzip &>/dev/null; then
        missing+=("unzip")
    fi

    if ! command -v python3 &>/dev/null; then
        missing+=("python3")
    fi

    if [ ${#missing[@]} -gt 0 ]; then
        log_error "Eksik bagimlilıklar: ${missing[*]}"
        log_error "Lutfen bu araclari kurun ve tekrar deneyin."
        exit 1
    fi

    log_info "Tum bagimlilıklar mevcut."
}

# Dosya indirme fonksiyonu (wget veya curl kullanır)
download_file() {
    local url="$1"
    local output="$2"

    if command -v wget &>/dev/null; then
        wget -q --show-progress -O "$output" "$url"
    elif command -v curl &>/dev/null; then
        curl -L --progress-bar -o "$output" "$url"
    else
        log_error "wget veya curl bulunamadı!"
        exit 1
    fi
}

# Klasor yapısını olustur
create_directory_structure() {
    log_step "Klasor yapısı olusturuluyor..."

    local dirs=(
        "${OUTPUT_DIR}/images/train"
        "${OUTPUT_DIR}/images/val"
        "${OUTPUT_DIR}/images/test"
        "${OUTPUT_DIR}/labels/train"
        "${OUTPUT_DIR}/labels/val"
        "${OUTPUT_DIR}/labels/test"
        "${OUTPUT_DIR}/raw"
        "${OUTPUT_DIR}/augmented"
    )

    for dir in "${dirs[@]}"; do
        mkdir -p "$dir"
    done

    log_info "Klasor yapısı olusturuldu:"
    echo "  ${OUTPUT_DIR}/"
    echo "  ├── images/"
    echo "  │   ├── train/"
    echo "  │   ├── val/"
    echo "  │   └── test/"
    echo "  ├── labels/"
    echo "  │   ├── train/"
    echo "  │   └── val/"
    echo "  │   └── test/"
    echo "  ├── raw/"
    echo "  └── augmented/"
}

# FSOCO veri setini indir
download_fsoco() {
    log_step "FSOCO koni veri seti indiriliyor..."
    echo ""
    log_info "FSOCO (Formula Student Objects in Context) veri seti"
    log_info "Icerik: Koni tespiti icin etiketli goruntular"
    log_info "Sınıflar: blue_cone, yellow_cone, orange_cone, large_orange_cone"
    echo ""

    local raw_dir="${OUTPUT_DIR}/raw/fsoco"
    mkdir -p "$raw_dir"

    # Egitim setini indir
    log_info "Egitim seti indiriliyor..."
    if [ -f "${raw_dir}/fsoco_train.zip" ]; then
        log_warn "Egitim seti zaten indirilmis, atlanıyor."
    else
        if download_file "$FSOCO_URL" "${raw_dir}/fsoco_train.zip" 2>/dev/null; then
            log_info "Egitim seti indirildi."
        else
            log_warn "FSOCO indirilemedi. Bu normal olabilir - URL gecersiz olabilir."
            log_warn "Manuel indirme icin: https://github.com/fsoco/fsoco-dataset"
            log_info "Ornek veri seti ile devam ediliyor..."
            create_sample_fsoco_data
            return 0
        fi
    fi

    # Dogrulama setini indir
    log_info "Dogrulama seti indiriliyor..."
    if [ -f "${raw_dir}/fsoco_val.zip" ]; then
        log_warn "Dogrulama seti zaten indirilmis, atlanıyor."
    else
        download_file "$FSOCO_VAL_URL" "${raw_dir}/fsoco_val.zip" 2>/dev/null || true
    fi

    # Zip dosyalarini ac
    if [ -f "${raw_dir}/fsoco_train.zip" ]; then
        log_info "Dosyalar aciliyor..."
        unzip -q -o "${raw_dir}/fsoco_train.zip" -d "${raw_dir}/train" 2>/dev/null || true
        unzip -q -o "${raw_dir}/fsoco_val.zip" -d "${raw_dir}/val" 2>/dev/null || true

        # Goruntuler ve etiketleri dogru klasorlere kopyala
        log_info "Dosyalar YOLO formatına duzenleniyor..."
        find "${raw_dir}/train" -name "*.jpg" -o -name "*.png" 2>/dev/null | \
            while read -r img; do
                cp "$img" "${OUTPUT_DIR}/images/train/" 2>/dev/null || true
            done
        find "${raw_dir}/train" -name "*.txt" 2>/dev/null | \
            while read -r lbl; do
                cp "$lbl" "${OUTPUT_DIR}/labels/train/" 2>/dev/null || true
            done
        find "${raw_dir}/val" -name "*.jpg" -o -name "*.png" 2>/dev/null | \
            while read -r img; do
                cp "$img" "${OUTPUT_DIR}/images/val/" 2>/dev/null || true
            done
        find "${raw_dir}/val" -name "*.txt" 2>/dev/null | \
            while read -r lbl; do
                cp "$lbl" "${OUTPUT_DIR}/labels/val/" 2>/dev/null || true
            done
    fi

    log_info "FSOCO veri seti hazır."
}

# FSOCO indirilemezse ornek veri olustur
create_sample_fsoco_data() {
    log_info "Ornek FSOCO verisi olusturuluyor (gercek veri icin manuel indirme gerekli)..."

    # Ornek YOLO etiket dosyaları olustur (sınıf x_center y_center width height)
    # 0: blue_cone, 1: yellow_cone, 2: orange_cone, 3: large_orange_cone
    for i in $(seq 1 5); do
        # Bos goruntu yerine placeholder dosya
        touch "${OUTPUT_DIR}/images/train/sample_${i}.jpg"
        echo "0 0.5 0.5 0.1 0.2" > "${OUTPUT_DIR}/labels/train/sample_${i}.txt"
    done

    for i in $(seq 1 2); do
        touch "${OUTPUT_DIR}/images/val/sample_val_${i}.jpg"
        echo "1 0.3 0.6 0.08 0.15" > "${OUTPUT_DIR}/labels/val/sample_val_${i}.txt"
    done

    log_warn "Ornek veriler olusturuldu. Gercek egitim icin FSOCO veri setini indirin:"
    log_warn "  https://github.com/fsoco/fsoco-dataset"
}

# Trafik isareti veri setini Roboflow uzerinden indir
download_traffic_signs() {
    log_step "Trafik isareti veri seti indiriliyor (Roboflow)..."
    echo ""

    # API anahtarı kontrolu
    if [ -z "$ROBOFLOW_API_KEY" ]; then
        log_error "Roboflow API anahtarı ayarlanmamis!"
        echo ""
        echo -e "${YELLOW}Roboflow API anahtarı almak icin:${NC}"
        echo "  1. https://app.roboflow.com adresine gidin"
        echo "  2. Ucretsiz hesap olusturun"
        echo "  3. Settings > API Key bolumunden anahtarınızı kopyalayın"
        echo "  4. Cevre degiskeni olarak ayarlayın:"
        echo ""
        echo -e "     ${CYAN}export ROBOFLOW_API_KEY=\"sizin_api_anahtarınız\"${NC}"
        echo ""
        echo "  5. Bu betigi tekrar calistirin:"
        echo ""
        echo -e "     ${CYAN}./download_datasets.sh --traffic-signs${NC}"
        echo ""
        log_warn "Trafik isareti indirme atlanıyor."
        return 0
    fi

    log_info "Roboflow API anahtarı bulundu."
    log_info "Proje: ${ROBOFLOW_WORKSPACE}/${ROBOFLOW_PROJECT} v${ROBOFLOW_VERSION}"

    # Roboflow Python SDK ile indir
    python3 - <<'PYEOF'
import sys
import os

output_dir = os.environ.get("OUTPUT_DIR", ".")
api_key = os.environ.get("ROBOFLOW_API_KEY", "")

try:
    from roboflow import Roboflow

    rf = Roboflow(api_key=api_key)
    project = rf.workspace(os.environ.get("ROBOFLOW_WORKSPACE", "ika-teknofest")).project(
        os.environ.get("ROBOFLOW_PROJECT", "traffic-signs-detection")
    )
    version = project.version(int(os.environ.get("ROBOFLOW_VERSION", "1")))

    # YOLOv8 formatında indir
    dataset = version.download("yolov8", location=os.path.join(output_dir, "raw", "traffic_signs"))
    print(f"[BİLGİ] Trafik isareti veri seti indirildi: {dataset.location}")

    # Dosyaları hedef klasorlere kopyala
    import shutil
    for split in ["train", "valid", "test"]:
        src_img = os.path.join(dataset.location, split, "images")
        src_lbl = os.path.join(dataset.location, split, "labels")

        dst_split = "val" if split == "valid" else split
        dst_img = os.path.join(output_dir, "images", dst_split)
        dst_lbl = os.path.join(output_dir, "labels", dst_split)

        if os.path.exists(src_img):
            for f in os.listdir(src_img):
                shutil.copy2(os.path.join(src_img, f), dst_img)
        if os.path.exists(src_lbl):
            for f in os.listdir(src_lbl):
                shutil.copy2(os.path.join(src_lbl, f), dst_lbl)

    print("[BİLGİ] Trafik isareti dosyaları duzenlendi.")

except ImportError:
    print("[UYARI] roboflow paketi kurulu degil. Kurmak icin:")
    print("        pip install roboflow")
    sys.exit(1)
except Exception as e:
    print(f"[HATA] Roboflow indirme basarisiz: {e}")
    print("[UYARI] Proje/workspace adını kontrol edin veya Roboflow'da yeni proje olusturun.")
    sys.exit(1)
PYEOF

    if [ $? -eq 0 ]; then
        log_info "Trafik isareti veri seti hazır."
    else
        log_warn "Trafik isareti indirme basarisiz oldu."
    fi
}

# Veri artırma (augmentation) islemi
run_augmentation() {
    log_step "Veri artırma (augmentation) islemi baslatılıyor..."

    # Albumentations ile veri artırma
    python3 - <<'PYEOF'
"""
Veri Artırma (Augmentation) Betigi
Albumentations kutuphanesi kullanarak egitim verilerini cogaltır.
Teknofest IKA 2026 icin optimize edilmis artırma stratejileri.
"""
import sys
import os
import glob

output_dir = os.environ.get("OUTPUT_DIR", ".")
train_img_dir = os.path.join(output_dir, "images", "train")
train_lbl_dir = os.path.join(output_dir, "labels", "train")
aug_img_dir = os.path.join(output_dir, "augmented", "images")
aug_lbl_dir = os.path.join(output_dir, "augmented", "labels")

os.makedirs(aug_img_dir, exist_ok=True)
os.makedirs(aug_lbl_dir, exist_ok=True)

try:
    import albumentations as A
    import cv2
    import numpy as np

    # IKA yarışması icin optimize edilmis artırma pipeline'ı
    # - Hava kosulları simülasyonu (yagmur, sis)
    # - Aydinlatma degisimleri (gunduz/gece)
    # - Kamera titresimi (arac hareketi)
    transform = A.Compose([
        # Geometrik donusumler
        A.HorizontalFlip(p=0.5),
        A.ShiftScaleRotate(
            shift_limit=0.1,
            scale_limit=0.15,
            rotate_limit=10,
            border_mode=cv2.BORDER_CONSTANT,
            p=0.5
        ),
        A.Perspective(scale=(0.02, 0.05), p=0.3),

        # Renk ve parlaklık degisimleri
        A.OneOf([
            A.RandomBrightnessContrast(
                brightness_limit=0.3,
                contrast_limit=0.3,
                p=1.0
            ),
            A.HueSaturationValue(
                hue_shift_limit=10,
                sat_shift_limit=30,
                val_shift_limit=30,
                p=1.0
            ),
        ], p=0.7),

        # Hava kosulları simülasyonu
        A.OneOf([
            A.RandomRain(
                slant_lower=-10, slant_upper=10,
                drop_length=15, drop_width=1,
                drop_color=(200, 200, 200),
                blur_value=3, brightness_coefficient=0.8,
                p=1.0
            ),
            A.RandomFog(
                fog_coef_lower=0.1,
                fog_coef_upper=0.3,
                alpha_coef=0.1,
                p=1.0
            ),
            A.RandomSunFlare(
                src_radius=100,
                p=1.0
            ),
        ], p=0.3),

        # Gurultu ve bulanıklık
        A.OneOf([
            A.GaussNoise(var_limit=(10.0, 50.0), p=1.0),
            A.MotionBlur(blur_limit=5, p=1.0),
            A.GaussianBlur(blur_limit=(3, 5), p=1.0),
        ], p=0.3),

    ], bbox_params=A.BboxParams(
        format='yolo',
        min_visibility=0.3,
        label_fields=['class_labels']
    ))

    # Egitim goruntuleri uzerinde artırma uygula
    images = glob.glob(os.path.join(train_img_dir, "*.jpg")) + \
             glob.glob(os.path.join(train_img_dir, "*.png"))

    if not images:
        print("[UYARI] Egitim klasorunde goruntu bulunamadı. Artırma atlanıyor.")
        sys.exit(0)

    augmented_count = 0
    augmentations_per_image = 3  # Her goruntu icin 3 artırılmis kopya

    for img_path in images:
        img = cv2.imread(img_path)
        if img is None:
            continue

        # Etiket dosyasını oku
        base_name = os.path.splitext(os.path.basename(img_path))[0]
        lbl_path = os.path.join(train_lbl_dir, f"{base_name}.txt")

        bboxes = []
        class_labels = []

        if os.path.exists(lbl_path):
            with open(lbl_path, 'r') as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) == 5:
                        cls = int(parts[0])
                        bbox = [float(x) for x in parts[1:5]]
                        # YOLO formatı: x_center, y_center, width, height (0-1 arası)
                        if all(0 <= v <= 1 for v in bbox):
                            class_labels.append(cls)
                            bboxes.append(bbox)

        # Her goruntu icin birden fazla artırılmis versiyon olustur
        for aug_idx in range(augmentations_per_image):
            try:
                transformed = transform(
                    image=img,
                    bboxes=bboxes,
                    class_labels=class_labels
                )

                aug_img = transformed['image']
                aug_bboxes = transformed['bboxes']
                aug_classes = transformed['class_labels']

                # Artırılmis goruntu ve etiketi kaydet
                aug_name = f"{base_name}_aug{aug_idx}"
                cv2.imwrite(os.path.join(aug_img_dir, f"{aug_name}.jpg"), aug_img)

                with open(os.path.join(aug_lbl_dir, f"{aug_name}.txt"), 'w') as f:
                    for cls, bbox in zip(aug_classes, aug_bboxes):
                        f.write(f"{cls} {bbox[0]:.6f} {bbox[1]:.6f} {bbox[2]:.6f} {bbox[3]:.6f}\n")

                augmented_count += 1

            except Exception as e:
                print(f"[UYARI] Artırma hatası ({base_name}, idx={aug_idx}): {e}")
                continue

    print(f"[BİLGİ] Veri artırma tamamlandı: {augmented_count} yeni goruntu olusturuldu.")
    print(f"[BİLGİ] Artırılmis veriler: {aug_img_dir}")

except ImportError as e:
    print(f"[UYARI] Gerekli paket eksik: {e}")
    print("[UYARI] Kurmak icin: pip install albumentations opencv-python")
    sys.exit(1)
except Exception as e:
    print(f"[HATA] Veri artırma basarisiz: {e}")
    sys.exit(1)
PYEOF

    if [ $? -eq 0 ]; then
        log_info "Veri artırma tamamlandı."

        # Artırılmis verileri egitim setine kopyala
        if [ -d "${OUTPUT_DIR}/augmented/images" ] && \
           [ "$(ls -A "${OUTPUT_DIR}/augmented/images" 2>/dev/null)" ]; then
            log_info "Artırılmis veriler egitim setine ekleniyor..."
            cp "${OUTPUT_DIR}/augmented/images/"* "${OUTPUT_DIR}/images/train/" 2>/dev/null || true
            cp "${OUTPUT_DIR}/augmented/labels/"* "${OUTPUT_DIR}/labels/train/" 2>/dev/null || true
            log_info "Artırılmis veriler egitim setine eklendi."
        fi
    else
        log_warn "Veri artırma basarisiz oldu."
    fi
}

# Veri seti istatistiklerini goster
show_statistics() {
    log_step "Veri seti istatistikleri:"
    echo ""

    for split in train val test; do
        img_count=$(find "${OUTPUT_DIR}/images/${split}" -type f \( -name "*.jpg" -o -name "*.png" \) 2>/dev/null | wc -l | tr -d ' ')
        lbl_count=$(find "${OUTPUT_DIR}/labels/${split}" -type f -name "*.txt" 2>/dev/null | wc -l | tr -d ' ')
        echo -e "  ${CYAN}${split}:${NC} ${img_count} goruntu, ${lbl_count} etiket dosyası"
    done

    echo ""

    # Toplam boyut
    total_size=$(du -sh "${OUTPUT_DIR}" 2>/dev/null | cut -f1)
    echo -e "  ${CYAN}Toplam boyut:${NC} ${total_size}"
    echo ""
}

# Onceki indirmeleri temizle
clean_downloads() {
    log_step "Onceki indirmeler temizleniyor..."

    rm -rf "${OUTPUT_DIR}/raw"
    rm -rf "${OUTPUT_DIR}/augmented"
    rm -rf "${OUTPUT_DIR}/images/train/"*
    rm -rf "${OUTPUT_DIR}/images/val/"*
    rm -rf "${OUTPUT_DIR}/images/test/"*
    rm -rf "${OUTPUT_DIR}/labels/train/"*
    rm -rf "${OUTPUT_DIR}/labels/val/"*
    rm -rf "${OUTPUT_DIR}/labels/test/"*

    log_info "Temizlik tamamlandı."
}

# --- Ana Program ---

# Komut satırı argümanlarını isle
while [[ $# -gt 0 ]]; do
    case "$1" in
        --help|-h)
            show_help
            exit 0
            ;;
        --fsoco)
            DOWNLOAD_FSOCO=true
            DOWNLOAD_ALL=false
            shift
            ;;
        --traffic-signs)
            DOWNLOAD_TRAFFIC=true
            DOWNLOAD_ALL=false
            shift
            ;;
        --augment)
            RUN_AUGMENT=true
            shift
            ;;
        --clean)
            CLEAN_FIRST=true
            shift
            ;;
        --output-dir)
            if [ -n "${2:-}" ]; then
                OUTPUT_DIR="$2"
                shift 2
            else
                log_error "--output-dir icin klasor yolu belirtilmedi."
                exit 1
            fi
            ;;
        *)
            log_error "Bilinmeyen secenek: $1"
            echo "Yardım icin: $(basename "$0") --help"
            exit 1
            ;;
    esac
done

# Tum islemleri indir (hicbir ozel flag verilmediyse)
if $DOWNLOAD_ALL; then
    DOWNLOAD_FSOCO=true
    DOWNLOAD_TRAFFIC=true
fi

# Export environment for Python subscripts
export OUTPUT_DIR
export ROBOFLOW_API_KEY
export ROBOFLOW_WORKSPACE
export ROBOFLOW_PROJECT
export ROBOFLOW_VERSION

# Ana akis
print_banner
check_dependencies

if $CLEAN_FIRST; then
    clean_downloads
fi

create_directory_structure
echo ""

if $DOWNLOAD_FSOCO; then
    download_fsoco
    echo ""
fi

if $DOWNLOAD_TRAFFIC; then
    download_traffic_signs
    echo ""
fi

if $RUN_AUGMENT; then
    run_augmentation
    echo ""
fi

show_statistics

log_info "Islem tamamlandı!"
echo ""
echo -e "${YELLOW}Sonraki adımlar:${NC}"
echo "  1. Veri setini kontrol edin: ls -la ${OUTPUT_DIR}/images/train/"
echo "  2. YOLO egitimini baslatin: python3 train_yolov8.py"
echo "  3. Daha fazla veri icin Roboflow'dan aktarım yapın"
echo ""
