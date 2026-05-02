# ADR-004: Hikmet Ensemble — 17 Sınıflı 3-Modelli YOLO + Per-Stage Tabela + Slider Çift-Kayıt

**Durum**: Kabul edildi (2026-05-02)
**Tarih**: 2026-05-02
**Karar veren**: Metehan (takım lideri)
**Bağlam**: Hikmet eğitilmiş `.pt` dosyalarını teslim etti — gerçek sınıf listesi ADR-002/003 planından sapıyor
**Üst-üste**: ADR-001 (tek model felsefesi gevşedi), ADR-002 (6 sınıf → 17), ADR-003 (LIDAR-only → çift kayıt)

## Bağlam

Hikmet 2 Mayıs'ta 3 ayrı eğitilmiş YOLO modeli teslim etti:

| Dosya | Sınıf sayısı | İçerik (modelin gerçek `names` dict'i) |
|---|---|---|
| `models/cone_best.pt` | 1 | `{0: 'Cone'}` |
| `models/barrier_best.pt` | 1 | `{0: 'barrier'}` |
| `models/best-3.pt` | 15 | `sign_01..sign_11`, `sign_11_end`, `sign_stop`, `slider`, `target` |

Bu, ADR-002 (6 sınıf, tek `stage_sign` + OCR) ve ADR-003 (`moving_obstacle` LIDAR-only) planlarından **3 yapısal sapma** içeriyor.

### Sapma 1 — Etap tabelaları: OCR yerine 11 ayrı sınıf

**ADR-002 planı**: Tek `stage_sign` sınıfı + OCR (Tesseract / küçük CNN) ile 1-11 numara okuma.

**Hikmet kararı**: Her etap için ayrı sınıf eğitildi (`sign_01..sign_11`).

**Avantaj**: OCR pipeline gereksiz — YOLO doğrudan etap numarasını sınıflandırır. OCR güvenilmez (uzak mesafe, açı, ışık), bu yaklaşım dataset zorluğunu eğitime taşıyor.

### Sapma 2 — `sign_11_end` (etap bitiş tabelası)

**ADR-002 planı**: Etap bitiş tabelası şartnamede yok (yanlış varsayım).

**Şartname revizyonu**: Şartname §6.2 + Şekil-1 yeniden incelendi. Kuşbakışı parkur görselinde (sayfa 15) "hızlanma bitiş", atış/yan-eğim çıkış tabelaları **üzeri kırmızı çizgili numara** olarak gösterilmiş. Yani şartname mantığı her etap için **2 tabela** öngörüyor: "etap girişi" (düz) + "etap bitişi" (üzeri çizili).

**Hikmet kararı**: Sadece `sign_11_end` ayrı sınıf eğitildi — etap 11 bitişi = **yarış sonu**, en kritik FSM tetikleyici.

### Sapma 3 — `slider` (kayar engel) kamera modelinde

**ADR-003 planı**: `moving_obstacle` YOLO'dan tamamen çıkarıldı, LIDAR-only.

**Hikmet kararı**: `slider` (Türkçe "kayar engel" karşılığı) `best-3.pt`'de eğitildi.

**Karar (a şıkkı)**: ADR-003 LIDAR-only kararı **çift kayıt** olarak gevşetildi. LIDAR primary korunur (`moving_obstacle_tracker.py` Kalman tracker), kamera secondary validation. `slider` `OBSTACLE_CLASSES`'a eklendi → kamera da Nav2 costmap'e nokta yayar.

## Karar

### Mimari: 3-modelli paralel inference

```
/camera/front/image_raw
        │
        ▼
┌──────────────────────────┐
│  yolo_detector_node      │   ← multi-model loader (eksik .pt graceful skip)
│  ──────────────────────  │
│  cone_best.pt   (1 sınıf)│
│  barrier_best.pt (1 sınıf)│
│  best-3.pt      (15 sınıf)│
└──────────────────────────┘
        │
        ├─→ /detections             (Detection2DArray, 17 sınıf birleşik)
        ├─→ /perception/obstacle_cloud (PointCloud2: cone, barrier, slider)
        └─→ /perception/detection_image (viz)
                │
                ▼
        ┌────────────────┐
        │ sign_reader    │  ← /detections dinler, OCR yok
        └────────────────┘
                │
                ▼
        /sign/command (String):
          "parkur_sign:N"   N=1..11
          "parkur_sign:end" (sign_11_end → yarış sonu)
          "stop"            (sign_stop)
                │
                ▼
        ┌────────────────┐
        │   fsm_node     │  ← YARIS_TAMAMLANDI state eklendi
        └────────────────┘
```

### CLASS_NAMES (17 sınıf, sıralama önemli — best-3.pt sırasına bağlı)

```python
# src/ika_perception/ika_perception/yolo_detector_node.py
CLASS_NAMES = [
    "cone", "barrier",
    "sign_01", "sign_02", "sign_03", "sign_04", "sign_05",
    "sign_06", "sign_07", "sign_08", "sign_09", "sign_10",
    "sign_11", "sign_11_end", "sign_stop",
    "slider", "target",
]
OBSTACLE_CLASSES = {"cone", "barrier", "slider"}  # Nav2 costmap'e nokta yayılır
```

### Config (perception_params.yaml)

Her model için `"<path>:<cls1>,<cls2>,..."` string formatı; sıra modelin local id'leri ile birebir.

```yaml
yolo_detector:
  ros__parameters:
    models:
      - "models/cone_best.pt:cone"
      - "models/barrier_best.pt:barrier"
      - "models/best-3.pt:sign_01,sign_02,sign_03,sign_04,sign_05,sign_06,sign_07,sign_08,sign_09,sign_10,sign_11,sign_11_end,sign_stop,slider,target"
```

### FSM yeni state

```python
class State(Enum):
    ...
    YARIS_TAMAMLANDI = auto()  # sign_11_end algılandı — fren kilitli, terminal

# _handle_tabela:
if sign_value == "end":
    self._stop_vehicle()
    self._set_brake(True)
    self._change_state(State.YARIS_TAMAMLANDI)
```

## Gerekçe

| Kriter | ADR-002/003 (eski) | ADR-004 (yeni) |
|---|---|---|
| Etap algılama | YOLO + OCR | YOLO direkt sınıf (daha güvenilir) |
| Yarış sonu tetik | Yok (gözden kaçırılmış) | `sign_11_end` → terminal state |
| moving_obstacle | LIDAR-only | LIDAR primary + kamera redundant |
| Sınıf sayısı | 5 (planlanan) | 17 (gerçek, eğitildi) |
| Eğitim durumu | %0 (model yok) | %100 (3 .pt teslim edildi) |
| KTR savunma | Plan | Çalışan ensemble |

## Sonuçlar

**Pozitif**
- Eğitim tamamlandı, KTR'de "model yok" açığı kapandı
- OCR pipeline silindi — daha az kırılgan
- Yarış sonu tetikleyici şartname Şekil-1'e uyumlu (önceki ADR'lerde gözden kaçmıştı)
- LIDAR + kamera çift kayıt → moving obstacle güvenilirliği artar
- Multi-model loader: eksik .pt graceful skip → kademeli teslim mümkün

**Negatif / Risk**
1. **Inference yükü artar**: Frame başına 3 model çağrısı (1 + 1 + 15 sınıflı). Jetson Orin Nano'da FPS ölçümü gerekiyor (hedef 30+ FPS).
   → **Azaltma**: TensorRT INT8 export (hepsi `.engine`'e dönüştürülecek), ya da gerekirse cone+barrier'ı tek modelde birleştirip 2 model yapmak.
2. **17 sınıf KTR savunmasında karmaşık**: 11 ayrı `sign_NN` sınıfı bürokratik.
   → **Azaltma**: KTR §5'te tablo: "11 etap × 'giriş' ayrı sınıf — OCR güvenilmezliğini eğitime taşıdık".
3. **`slider` çift kayıt**: Aynı engel iki kez costmap'e girebilir.
   → **Azaltma**: Nav2 inflation layer + obstacle_layer'ın kendi voxel filtresi tekrarı emer; pratikte sorun değil.
4. **TYF tutarsızlığı katlandı**: TYF 9 sınıf, ADR-002 6, ADR-003 5, ADR-004 17.
   → **Azaltma**: KTR §5 ADR-001..004 zinciri savunma + "iteratif gerçeklik" çerçevesi.

## Alternatifler (reddedildi)

- **Hikmet'in modelini reddet, ADR-002 planına göre yeniden eğit**: 1 hafta + saha çekim → KTR deadline 1 Haziran ile çakışıyor. **Reddedildi**.
- **`sign_NN`'leri tek `stage_sign`'a post-process'te merge et**: FSM yine numara bilmek isteyecek; ekstra mapping katmanı + bilgi kaybı. **Reddedildi**.
- **`slider` çıkışını yok say (b şıkkı)**: Bedava redundancy'yi atmak israf. **Reddedildi**.
- **NanoOWL'u şimdi entegre et**: Jetson 8GB bellek baskısı + Sprint deadline. **Ertelendi** (saha test sonrası).

## Uygulama

| Adım | Dosya | Durum |
|---|---|---|
| 1 | `models/best-3.pt` (Hikmet teslim) | Yapıldı (Desktop/bestler/3lü.pt → kopya) |
| 2 | `src/ika_perception/ika_perception/yolo_detector_node.py` (multi-model) | Yapıldı |
| 3 | `src/ika_perception/config/perception_params.yaml` (3-model config) | Yapıldı |
| 4 | `src/ika_perception/ika_perception/sign_reader_node.py` (OCR sıfırla, /detections dinle) | Yapıldı |
| 5 | `src/ika_fsm/ika_fsm/fsm_node.py` (YARIS_TAMAMLANDI state) | Yapıldı |
| 6 | `src/ika_fsm/test/test_fsm.py` (parkur_sign:end test) | Yapıldı |
| 7 | `datasets/ika_dataset.yaml` (17 sınıf manifest) | Yapıldı |
| 8 | TensorRT INT8 export (Jetson) | **TODO** — Hikmet/Metehan |
| 9 | Saha test (sim + gerçek araç) | **TODO** — Sprint C |
| 10 | KTR §5 ADR-004 referansı | **TODO** — Metehan |

## Bağlı dökümanlar

- `docs/decisions/ADR-001-single-yolo-model.md` — tek model felsefesi (artık gevşedi)
- `docs/decisions/ADR-002-spec-driven-class-list.md` — superseded
- `docs/decisions/ADR-003-moving-obstacle-lidar-only.md` — revised (LIDAR primary korunur, kamera secondary eklendi)
- `models/cone_best.pt`, `models/barrier_best.pt`, `models/best-3.pt` — Hikmet eğitti
- `datasets/ika_dataset.yaml` — best-3.pt için 15 sınıflı manifest
- KTR §5 (Algoritma Tasarımı) — bu ADR ana savunma
