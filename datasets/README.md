# datasets

YOLOv8 eğitim verileri ve dataset konfigürasyonu.

## Otorite kaynaklar

- **`ika_dataset.yaml`** — 6 sınıf tanımı (ADR-002 Nisan-2 revizyonu: 9→7→6, şartname §6 sadık)
- **`docs/decisions/ADR-001-single-yolo-model.md`** — Tek model neden seçildi
- **`docs/decisions/ADR-002-spec-driven-class-list.md`** — Sınıf listesi otoritesi (6 sınıf)
- **`dökümanlar/İKA-2/Yazılım Algoritma/Dokümanlar/IKA_VeriSeti_Rehber.pdf`** — Eski rehber (9 sınıf öneriyordu, ADR-002 ile değiştirildi)

## Klasör yapısı

```
datasets/
├── README.md                  # bu dosya
├── ika_dataset.yaml           # 6 sınıf tanımı (otorite, ADR-002)
├── train_yolov8.py            # eğitim scripti (lokal NVIDIA GPU veya Colab)
├── download_datasets.sh       # public dataset indirici (FSOCO + traffic signs)
├── raw/                       # dönüştürülmüş JPG (HEIC -> JPG sonucu, .gitignore)
└── ika_dataset/               # Roboflow export (.gitignore)
    ├── data.yaml
    ├── train/{images,labels}
    ├── valid/{images,labels}
    └── test/{images,labels}
```

**Kural**: Ham veriler (`raw/`, `ika_dataset/`) Git'e konmaz — Google Drive veya Roboflow'da tutulur.

## Pipeline (sırayla)

### Adım 1 — HEIC → JPG (Mac, ~5 dk)

```bash
pip install pillow pillow-heif
python scripts/heic_to_jpg.py
# Çıktı: datasets/raw/*.jpg (536 dosya bekleniyor)
```

### Adım 2 — Sınıf envanteri (Hikmet, ~1-2 sa)

`datasets/raw/` altındaki fotoğrafları gözden geçir, hangi sınıfın yetersiz olduğunu çıkar.
Eksik sınıflar (`barrier`, `moving_obstacle` kesin; `stage_sign` 1-11 numara kapsama, `target` mesafe varyasyonu) için:

- **Public dataset**: `bash datasets/download_datasets.sh --fsoco` (cone)
- **MacBook çekim**: `dökümanlar/.../macbook_veriset_rehber` adımları
- **moving_obstacle**: Custom video çek → ffmpeg fps=2 frame extract

Hedef sayılar: ADR-002 §"Sınıf Hedef Örnek Sayıları".

### Adım 3 — Roboflow upload + etiketleme (Hikmet + 1 yardımcı, ~2 gün)

1. roboflow.com → ücretsiz hesap aç
2. Yeni proje: `ika2026-perception`, Object Detection
3. Tüm JPG'leri yükle (raw + ek çekimler + public)
4. 6 sınıfı **ika_dataset.yaml ile birebir aynı sırada** tanımla (0=cone, 1=stage_sign, 2=stop_sign, 3=target, 4=barrier, 5=moving_obstacle)
5. Bbox çiz (W=yeni, 1-6=sınıf, Enter=kaydet)

**Etiket kalite kuralı**: bbox 3-5 piksel marjla nesneye otursun, kapalı nesne (>%50) etiketleme.

### Adım 4 — Augmentation + Export (Roboflow UI, ~30 dk)

Generate sayfasında:
- Resize 640×640 (Stretch)
- Augment: HFlip, Rotation ±15°, Brightness ±25%, Saturation ±25%, Blur 1.5px
- Split: 70/20/10 (train/valid/test)
- Export → **YOLOv8** format → ZIP indir → `datasets/ika_dataset/` altına aç

### Adım 5 — Sınıf dağılımı kontrol (Mac)

```bash
python scripts/audit_classes.py datasets/ika_dataset/labels/train
# "EKSIK" veya "AZ" sınıf çıkarsa Adım 2'ye dön
```

### Adım 6 — Eğitim (Colab, ~2-3 sa)

`notebooks/train_yolov8_colab.ipynb` aç, T4 GPU runtime seç, hücreleri sırayla çalıştır.

Lokal NVIDIA GPU varsa:
```bash
python datasets/train_yolov8.py --data datasets/ika_dataset/data.yaml --epochs 100
```

Mac (Apple Silicon) **eğitim için kullanma** — MPS yavaş, T4 4× hızlı.

### Adım 7 — Mac'te test

```bash
mv ~/Downloads/best.pt models/
python -c "from ultralytics import YOLO; YOLO('models/best.pt')('datasets/raw/IMG_9323.jpg')[0].show()"
```

mAP@0.5 ortalama ≥ %75 ve her sınıf ≥ %60 ise **kabul**. Aşağıysa o sınıfa veri ekle, Adım 3'e dön.

### Adım 8 — TensorRT export (Jetson kurulduğunda, Sprint A sonu)

Jetson Orin Nano üzerinde (Mac'te DEĞİL):
```bash
python scripts/export_tensorrt.py --weights models/best.pt
# Çıktı: models/best.engine — ROS perception node bunu kullanır
```

## Sınıf listesi (referans — ADR-002, şartname §6 + Şekil-1 sadık)

| ID | Sınıf | Hedef örnek | Şartname | Açıklama |
|----|-------|-------------|----------|----------|
| 0 | cone | 600+ | §6.7, etap 5 | 75±5cm, kırmızı-beyaz/turuncu-beyaz |
| 1 | stage_sign | **800+** | §6.2, etap 1-11 | 60cm dış çap, Arial Black numara, **OCR ile sayı okunur** |
| 2 | stop_sign | **400+** | §6.10, etap 8 & 10 | Kırmızı yuvarlak, "stop" yazılı, rampa girişinde |
| 3 | target | 800+ | §6.9, etap 9 | A3 beyaz/kırmızı, min 10m, atış hedefi |
| 4 | barrier | 200+ | §6.1, her yer | 80±10cm, kırmızı-beyaz yol kenarı |
| 5 | moving_obstacle | 400+ | §6.8, etap 6 | 1m genişlik, ±20 cm/s git-gel |

**Çıkarılan sınıflar** (şartnamede yok, gerekçe ADR-002):
- `speed_sign`, `direction_sign`, `ramp_sign` — şartnamede ve Şekil-1'de görünmüyor
- `person` — §6 nesne envanterinde yok; §6.13+6.15 parkur izolasyonu + §7.8 hardware güvenlik donanımı (acil buton, BYS) yeterli; LIDAR <1m fren + watchdog fail-safe emniyeti sağlıyor

**stage_sign özel pipeline**: YOLO bbox → crop → OCR (Tesseract veya küçük CNN) →
`/fsm/current_stage` (1-11). Implementation: `src/ika_perception/sign_reader.py`.

**stop_sign özel mantık**: Etap 8 ve 10 içindeyken çift tetik — YOLO stop_sign + IMU pitch>15° +
odom mesafe; 2 kaynak onayla DUR-KALK (src/ika_fsm/state_machine.py).

**⚠️ GÖRSEL AYIRT ETME**: stage_sign ve stop_sign ikisi de kırmızı yuvarlak. Etiketlemede dikkat:
stage_sign = büyük sayı (1-11), stop_sign = "stop" yazısı.
