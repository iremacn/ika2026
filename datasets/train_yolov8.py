#!/usr/bin/env python3
"""
IKA 2026 - YOLOv8 Egitim Scripti

Kullanim (Google Colab veya lokal GPU):
    python train_yolov8.py --data datasets/ika_dataset.yaml --epochs 100

Bu script:
  1. YOLOv8n modelini yukler (pretrained COCO)
  2. IKA 8-sinif dataset ile fine-tune eder
  3. En iyi modeli kaydeder
  4. ONNX ve TensorRT INT8 export eder (opsiyonel)

Dataset YAML formati (datasets/ika_dataset.yaml):
    path: /path/to/dataset
    train: images/train
    val: images/val
    test: images/test
    nc: 8
    names: [cone, stop_sign, speed_sign, direction_sign, target, barrier, moving_obstacle, person]
"""

import argparse
from pathlib import Path


def create_dataset_yaml(dataset_path: str, output_path: str = "ika_dataset.yaml"):
    """Dataset YAML dosyasi olustur."""
    yaml_content = f"""# IKA 2026 YOLOv8 Dataset
path: {dataset_path}
train: images/train
val: images/val
test: images/test

nc: 8
names:
  0: cone
  1: stop_sign
  2: speed_sign
  3: direction_sign
  4: target
  5: barrier
  6: moving_obstacle
  7: person
"""
    with open(output_path, "w") as f:
        f.write(yaml_content)
    print(f"Dataset YAML yazildi: {output_path}")
    return output_path


def train(args):
    from ultralytics import YOLO

    # Model yukle
    print(f"Model yukleniyor: {args.model}")
    model = YOLO(args.model)

    # Egitim
    print(f"Egitim basliyor: {args.epochs} epoch, imgsz={args.imgsz}")
    results = model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project="runs/detect",
        name="ika_yolov8n",
        patience=20,           # early stopping
        save=True,
        save_period=10,
        plots=True,
        # Augmentation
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

    # En iyi model
    best_path = Path("runs/detect/ika_yolov8n/weights/best.pt")
    print(f"\nEn iyi model: {best_path}")

    # Validation
    print("\nValidation sonuclari:")
    metrics = model.val()
    print(f"  mAP50:    {metrics.box.map50:.4f}")
    print(f"  mAP50-95: {metrics.box.map:.4f}")

    return best_path


def export_model(model_path: str, formats: list):
    """Modeli farkli formatlara export et."""
    from ultralytics import YOLO

    model = YOLO(model_path)

    for fmt in formats:
        print(f"\n{fmt.upper()} export ediliyor...")
        if fmt == "onnx":
            model.export(format="onnx", imgsz=640, simplify=True)
        elif fmt == "engine":
            # TensorRT INT8 (Jetson uzerinde calistirilmali)
            model.export(
                format="engine",
                imgsz=640,
                half=True,     # FP16
                int8=True,     # INT8 quantization
                device=0,
            )
        print(f"  {fmt} export tamamlandi.")


def main():
    parser = argparse.ArgumentParser(description="IKA 2026 YOLOv8 Egitim")
    parser.add_argument("--model", default="yolov8n.pt", help="Base model")
    parser.add_argument("--data", required=True, help="Dataset YAML dosyasi")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0", help="GPU device (0, cpu)")
    parser.add_argument("--export", nargs="*", default=[],
                        choices=["onnx", "engine"],
                        help="Export formatlari")
    parser.add_argument("--create-yaml", type=str, default="",
                        help="Dataset path verilirse YAML olusturur")

    args = parser.parse_args()

    # Opsiyonel: dataset YAML olustur
    if args.create_yaml:
        args.data = create_dataset_yaml(args.create_yaml)

    # Egitim
    best_path = train(args)

    # Export
    if args.export:
        export_model(str(best_path), args.export)

    print("\nTamamlandi!")


if __name__ == "__main__":
    main()
