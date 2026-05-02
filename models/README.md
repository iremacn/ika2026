# IKA 2026 — YOLOv8 Model Dosyaları

Bu klasör eğitilmiş YOLO ağırlıklarını içerir. Model dosyaları **takım içi**
dağıtılır; repo'ya commit'lenmez (`*.pt` `.gitignore`'da, public surface
olmamalı — rakip TEKNOFEST takımları için sızıntı riski).

## Beklenen dosyalar (ADR-004)

| Dosya | Boyut | Sınıf | İçerik |
|---|---|---|---|
| `cone_best.pt` | ~6 MB | 1 | `Cone` (model iç adı, config tarafında `cone`'a eşlenir) |
| `barrier_best.pt` | ~6 MB | 1 | `barrier` |
| `best-3.pt` | ~6 MB | 15 | `sign_01..sign_11`, `sign_11_end`, `sign_stop`, `slider`, `target` |

## Dağıtım — Takım Içi (paylaşma kanalı)

Modeller **WhatsApp / Google Drive** ile takım üyelerine ulaştırılır.
Public GitHub Release **kullanılmaz** (yarış öncesi sızıntı riski).

> **Drive klasör linki:** _(Metehan ekleyecek — paylaşım sonrası)_
> **WhatsApp grup notu:** _(en son sürüm bilgisi)_

## Dosyaları yerine koy

```bash
# 3 .pt dosyasını models/ klasörüne yerleştir
ls models/
# Beklenen: cone_best.pt, barrier_best.pt, best-3.pt
```

## Doğrulama (kurulum sonrası)

```bash
python3 -c "
from ultralytics import YOLO
for p in ['models/cone_best.pt', 'models/barrier_best.pt', 'models/best-3.pt']:
    print(p, '->', YOLO(p).names)
"
```

Beklenen çıktı:
```
models/cone_best.pt    -> {0: 'Cone'}
models/barrier_best.pt -> {0: 'barrier'}
models/best-3.pt       -> {0: 'sign_01', ..., 14: 'target'}  # 15 sınıf
```

## TensorRT Dönüşüm (Jetson Orin Nano üzerinde, hız için)

```bash
yolo export model=models/cone_best.pt    format=engine half=True
yolo export model=models/barrier_best.pt format=engine half=True
yolo export model=models/best-3.pt       format=engine half=True
```

Sonra `src/ika_perception/config/perception_params.yaml`'da `.pt` →
`.engine` değiştir (multi-model loader otomatik tanır).

## Bağlı dökümanlar

- `docs/decisions/ADR-004-hikmet-ensemble.md` — 17 sınıflı ensemble mimari kararı
- `src/ika_perception/config/perception_params.yaml` — model→sınıf mapping
- `datasets/ika_dataset.yaml` — 15 sınıf manifest (best-3.pt için)
