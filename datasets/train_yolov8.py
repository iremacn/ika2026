#!/usr/bin/env python3
"""
IKA 2026 - YOLOv8 Egitim Scripti (best-3 ortak modeli, 15 sinif)

Mimari karar: docs/decisions/ADR-004-hikmet-ensemble.md (3-model ensemble).
Bu script ensemble'in best-3 ortak modelini egitir (sign_01..sign_11,
sign_11_end, sign_stop, slider, target = 15 sinif). cone ve barrier AYRI
uzman tek-sinif modeller olarak ayrica egitilir.
Sinif tanimi: datasets/ika_dataset.yaml (otorite kaynak, nc:15)

Kullanim (Google Colab veya lokal NVIDIA GPU):
    python train_yolov8.py --data datasets/ika_dataset.yaml --epochs 100

Mac (Apple Silicon) icin device=mps yavas, Colab T4 onerilir.
TensorRT export Jetson uzerinde: scripts/export_tensorrt.py
"""

import argparse
from pathlib import Path


def train(args):
    from ultralytics import YOLO

    print(f"Model yukleniyor: {args.model}")
    model = YOLO(args.model)

    print(f"Egitim basliyor: {args.epochs} epoch, imgsz={args.imgsz}, batch={args.batch}")
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project="runs/detect",
        name=args.name,
        patience=20,
        save=True,
        save_period=10,
        plots=True,
        # Augmentation (Roboflow'da yapildiysa burada azaltilabilir)
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        degrees=10.0,
        translate=0.1,
        scale=0.5,
        fliplr=0.5,
        mosaic=1.0,
        mixup=0.1,
    )

    best_path = Path(f"runs/detect/{args.name}/weights/best.pt")
    print(f"\nEn iyi model: {best_path}")

    print("\nValidation sonuclari:")
    metrics = model.val()
    print(f"  mAP@0.5     : {metrics.box.map50:.4f}")
    print(f"  mAP@0.5-0.95: {metrics.box.map:.4f}")

    print("\nSinif bazli mAP@0.5 (dusuk olan sinifa veri ekle):")
    for i, name in enumerate(metrics.names.values()):
        per_class_map = metrics.box.maps[i] if i < len(metrics.box.maps) else 0.0
        marker = " <-- DUSUK" if per_class_map < 0.60 else ""
        print(f"  {name:20s}: {per_class_map:.3f}{marker}")

    return best_path


def export_model(model_path: str, formats: list):
    from ultralytics import YOLO

    model = YOLO(model_path)

    for fmt in formats:
        print(f"\n{fmt.upper()} export ediliyor...")
        if fmt == "onnx":
            model.export(format="onnx", imgsz=640, simplify=True)
        elif fmt == "engine":
            # TensorRT — Jetson uzerinde calistirilmali, Mac'te calismaz
            model.export(format="engine", imgsz=640, half=True, device=0)
        print(f"  {fmt} export tamamlandi.")


def main():
    parser = argparse.ArgumentParser(description="IKA 2026 YOLOv8 Egitim (best-3, 15 sinif)")
    parser.add_argument("--model", default="yolov8n.pt",
                        help="Base model (yolov8n.pt nano, Jetson Orin Nano icin onerilir)")
    parser.add_argument("--data", default="datasets/ika_dataset.yaml",
                        help="Dataset YAML (varsayilan ika_dataset.yaml, 15 sinif)")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0",
                        help="GPU device: 0 (CUDA), mps (Apple), cpu")
    parser.add_argument("--name", default="ika_v1",
                        help="Run name (runs/detect/<name>)")
    parser.add_argument("--export", nargs="*", default=[],
                        choices=["onnx", "engine"],
                        help="Egitim sonrasi export formatlari")

    args = parser.parse_args()

    best_path = train(args)

    if args.export:
        export_model(str(best_path), args.export)

    print("\nTamamlandi.")


if __name__ == "__main__":
    main()
