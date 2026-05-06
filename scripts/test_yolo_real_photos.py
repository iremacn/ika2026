#!/usr/bin/env python3
"""
YOLO best-3.pt — gerçek HEIC fotoğraflarla test.

dökümanlar/İka-dataset/ altındaki 536 HEIC fotoğraftan rastgele örneklem
alıp her biri üzerinde inference koşturur. Tespit edilen sınıfları + skorları
raporlar (ground truth yok — etiketsiz, manuel inspection için).

Kullanım:
  python3 scripts/test_yolo_real_photos.py [N=20]
"""

import os
import sys
import random
import shutil

import cv2
import numpy as np
from pillow_heif import register_heif_opener
from PIL import Image

register_heif_opener()

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(REPO, "models/best-3.pt")
DATASET_DIR = os.path.join(REPO, "dökümanlar/İka-dataset")
OUTPUT_DIR = "/tmp/ika_real_test"


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20

    if not os.path.exists(MODEL_PATH):
        print(f"HATA: model yok: {MODEL_PATH}", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(DATASET_DIR):
        print(f"HATA: dataset yok: {DATASET_DIR}", file=sys.stderr)
        sys.exit(1)

    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR)

    heic_files = sorted([
        f for f in os.listdir(DATASET_DIR)
        if f.lower().endswith(".heic")
    ])
    print(f"Toplam HEIC: {len(heic_files)}, örneklem: {n}\n")

    random.seed(42)
    samples = random.sample(heic_files, min(n, len(heic_files)))

    from ultralytics import YOLO
    model = YOLO(MODEL_PATH)

    # Kategori sayaçları
    detection_counts = {}
    no_detection = 0
    summary = []

    print(f"{'Dosya':<18} {'Tespitler (sınıf:skor)':<60}")
    print("-" * 80)

    for fname in samples:
        path = os.path.join(DATASET_DIR, fname)
        img_pil = Image.open(path).convert("RGB")
        img = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)

        # YOLO 640'a resize eder, biz orijinali tutalım ama predict 640 yapsın
        results = model.predict(img, conf=0.25, verbose=False, imgsz=640)
        boxes = results[0].boxes

        if boxes is None or len(boxes) == 0:
            no_detection += 1
            print(f"{fname:<18} (tespit yok)")
            summary.append((fname, []))
            continue

        dets = []
        scores = boxes.conf.cpu().numpy()
        cls_ids = boxes.cls.cpu().numpy().astype(int)
        for cid, score in zip(cls_ids, scores):
            cname = model.names[cid]
            dets.append((cname, float(score)))
            detection_counts[cname] = detection_counts.get(cname, 0) + 1

        # Ekrana en yüksek skorlu 3 tanesi
        dets_sorted = sorted(dets, key=lambda x: -x[1])[:3]
        det_str = ", ".join(f"{c}:{s:.2f}" for c, s in dets_sorted)
        print(f"{fname:<18} {det_str}")
        summary.append((fname, dets))

        # Görselleştirilmiş sonucu kaydet
        viz = results[0].plot()
        out_path = os.path.join(OUTPUT_DIR, f"out_{fname.replace('.HEIC', '.jpg')}")
        cv2.imwrite(out_path, viz)

    print("-" * 80)
    print(f"\nÖzet:")
    print(f"  Toplam test edilen: {len(samples)}")
    print(f"  Hiç tespit yok:    {no_detection} ({no_detection*100//len(samples)}%)")
    print(f"  En az 1 tespit:    {len(samples)-no_detection}")

    print(f"\nSınıf bazlı tespit sayıları:")
    if detection_counts:
        for cname in sorted(detection_counts.keys(),
                            key=lambda c: -detection_counts[c]):
            print(f"  {cname:<18} {detection_counts[cname]} kez")
    else:
        print("  (hiçbir sınıf tespit edilmedi)")

    print(f"\nGörselleştirilmiş çıktılar: {OUTPUT_DIR}/")
    print("Manuel inceleme için aç ve gerçek tabela vs tahmin doğru mu bak.")


if __name__ == "__main__":
    main()
