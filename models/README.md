# IKA 2026 - YOLOv8 Modelleri

Bu klasor egitilenYOLOv8 model dosyalarini icerir.
Model dosyalari buyuk oldugu icin Git'e **eklenmez**, GitHub Releases ile paylasılır.

## Model Yukleme (Jetson veya baska bilgisayar)

```bash
# En son modeli indir
gh release download --repo iremacn/ika2026 --pattern "*.pt" --dir models/

# Belirli versiyon
gh release download v0.1.0-model --repo iremacn/ika2026 --dir models/
```

## Model Yukle (egitim sonrasi)

```bash
# best.pt'yi GitHub Release olarak yukle
gh release create v0.1.0-model models/best.pt \
  --repo iremacn/ika2026 \
  --title "YOLOv8 v1 - ilk egitim" \
  --notes "mAP50: XX%, 8 sinif, 100 epoch"
```

## Dosyalar

| Dosya | Aciklama |
|-------|----------|
| `best.pt` | En iyi YOLOv8 modeli (egitim sonrasi) |
| `best.onnx` | ONNX export (platform bagimsiz) |
| `best.engine` | TensorRT engine (Jetson'a ozel, orada olusturulur) |

## TensorRT Donusum (Jetson uzerinde)

```bash
python3 scripts/export_tensorrt.py --model models/best.pt --half
```
