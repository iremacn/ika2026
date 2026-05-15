# datasets

YOLOv8 eğitim verileri ve dataset konfigürasyonu.

## Otorite kaynaklar

- **`docs/decisions/ADR-004-hikmet-ensemble.md`** — güncel otorite: 3 model, 17 sınıf ensemble
- **`ika_dataset.yaml`** — `best-3.pt` için 15 sınıflı tabela/slider/target manifesti
- **`models/README.md`** — `cone_best.pt`, `barrier_best.pt`, `best-3.pt` dosya sözleşmesi ve TensorRT export akışı
- **`docs/decisions/ADR-003-moving-obstacle-lidar-only.md`** — kayar engelde LIDAR primary, kamera `slider` secondary validation
- **`docs/decisions/ADR-001-single-yolo-model.md`** ve **ADR-002** — tarihçe; güncel mimari tarafından superseded

## Klasör yapısı

```
datasets/
├── README.md                  # bu dosya
├── ika_dataset.yaml           # best-3.pt için 15 sınıf manifesti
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
Eksik sınıflar özellikle `sign_05`, `sign_06`, `sign_08`, `sign_09`, `sign_10`, `sign_11` ve `slider` tarafında izlenmeli. `slider` yarış davranışında LIDAR primary olduğu için kamera modeli sadece secondary validation olarak kullanılacak.

- **Public dataset**: `bash datasets/download_datasets.sh --fsoco` (cone)
- **MacBook çekim**: `dökümanlar/.../macbook_veriset_rehber` adımları
- **Kayar engel**: Custom video çek → ffmpeg fps=2 frame extract; LIDAR test bag'i ayrıca kaydet

Hedef sayılar: kritik tabela sınıflarında en az 100+ örnek; zayıf sınıflar için Roboflow auto-augment + saha çekimi.

### Adım 3 — Roboflow upload + etiketleme (Hikmet + 1 yardımcı, ~2 gün)

1. roboflow.com → ücretsiz hesap aç
2. Yeni proje: `ika2026-perception`, Object Detection
3. Tüm JPG'leri yükle (raw + ek çekimler + public)
4. Güncel ADR-004 model ayrımını koru:
   - `cone_best.pt`: `cone`
   - `barrier_best.pt`: `barrier`
   - `best-3.pt`: `sign_01..sign_11`, `sign_11_end`, `sign_stop`, `slider`, `target`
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

mAP@0.5 ortalama ≥ %75 ve kritik sınıflar (`sign_11_end`, `sign_stop`, `target`) ≥ %90 ise **kabul**. Zayıf sınıflar karışıyorsa o sınıfa veri ekle, Adım 3'e dön.

### Adım 8 — TensorRT export (Jetson kurulduğunda, Sprint A sonu)

Jetson Orin Nano üzerinde (Mac'te DEĞİL):
```bash
yolo export model=models/cone_best.pt    format=engine half=True
yolo export model=models/barrier_best.pt format=engine half=True
yolo export model=models/best-3.pt       format=engine half=True
# Çıktı: models/{cone_best,barrier_best,best-3}.engine
```

## Sınıf listesi (güncel — ADR-004)

| Model | Yerel ID | Sınıf | Şartname | Açıklama |
|----|----:|-------|----------|----------|
| `cone_best.pt` | 0 | cone | §6.7, etap 5 | 75±5cm koni, Nav2 obstacle |
| `barrier_best.pt` | 0 | barrier | §6.1 | 80±10cm yol kenarı bariyer |
| `best-3.pt` | 0-10 | sign_01..sign_11 | §6.2 | Etap giriş tabelaları |
| `best-3.pt` | 11 | sign_11_end | §6.2 | Yarış sonu tetikleyicisi |
| `best-3.pt` | 12 | sign_stop | §6.10 | Rampa DUR-KALK tabelası |
| `best-3.pt` | 13 | slider | §6.8 | Kamera secondary; LIDAR primary |
| `best-3.pt` | 14 | target | §6.9 | Atış hedefi |

**Superseded notu:** ADR-001 tek model ve ADR-002 6 sınıf yaklaşımı tarihçedir. Güncel inference hattı `ika_perception/config/perception_params.yaml` içindeki 3 model ensemble'dır.

**Tabela pipeline:** YOLO sınıf adı doğrudan `sign_reader_node` tarafından FSM komutuna çevrilir:
`sign_05 -> parkur_sign:5`, `sign_11_end -> parkur_sign:end`, `sign_stop -> stop`.

**stop_sign özel mantık:** `sign_stop` + IMU pitch/rampa akışı FSM içinde DUR-KALK davranışını tetikler.

**⚠️ GÖRSEL AYIRT ETME**: stage_sign ve stop_sign ikisi de kırmızı yuvarlak. Etiketlemede dikkat:
`sign_NN` = büyük sayı (1-11), `sign_stop` = "stop" yazısı, `sign_11_end` = üzeri çizili 11.
