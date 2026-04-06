#!/usr/bin/env python3
"""
IKA 2026 - YOLOv8 → TensorRT Export Scripti

Jetson Orin Nano uzerinde calistirilmali!
(TensorRT engine platform-spesifiktir)

Kullanim:
  # FP16 (hizli, iyi dogruluk)
  python3 scripts/export_tensorrt.py --model models/ika_yolov8n.pt --half

  # INT8 (en hizli, quantization gerekir)
  python3 scripts/export_tensorrt.py --model models/ika_yolov8n.pt --int8

  # Sadece ONNX
  python3 scripts/export_tensorrt.py --model models/ika_yolov8n.pt --format onnx
"""

import argparse
import time


def export(args):
    from ultralytics import YOLO

    print(f"Model yukleniyor: {args.model}")
    model = YOLO(args.model)

    if args.format == "onnx":
        print("ONNX export...")
        path = model.export(format="onnx", imgsz=args.imgsz, simplify=True)
        print(f"ONNX kaydedildi: {path}")

    elif args.format == "engine":
        print(f"TensorRT export (half={args.half}, int8={args.int8})...")
        start = time.time()
        path = model.export(
            format="engine",
            imgsz=args.imgsz,
            half=args.half,
            int8=args.int8,
            device=0,
            workspace=4,  # GB
        )
        elapsed = time.time() - start
        print(f"TensorRT kaydedildi: {path} ({elapsed:.1f} sn)")

    # Benchmark
    print("\nBenchmark basliyor...")
    results = model.benchmark(
        data="datasets/ika_dataset.yaml",
        imgsz=args.imgsz,
        half=args.half,
    )
    print(results)


def main():
    parser = argparse.ArgumentParser(description="YOLOv8 TensorRT Export")
    parser.add_argument("--model", required=True, help="YOLOv8 .pt dosyasi")
    parser.add_argument("--format", default="engine", choices=["onnx", "engine"])
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--half", action="store_true", help="FP16 quantization")
    parser.add_argument("--int8", action="store_true", help="INT8 quantization")
    args = parser.parse_args()

    if args.format == "engine" and not args.half and not args.int8:
        args.half = True  # varsayilan FP16
        print("Not: FP16 varsayilan olarak aktif.")

    export(args)


if __name__ == "__main__":
    main()
