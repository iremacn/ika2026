#!/usr/bin/env python3
"""
YOLO label klasorundeki sinif dagilimini sayar.

Roboflow export sonrasi (veya manuel etiketleme sonrasi) hangi sinifin
yeterli ornegi var, hangisinin eksik tespit eder. ADR-004 mimari kararina
gore hedef sayilarla karsilastirir.

Kullanim:
    python scripts/audit_classes.py datasets/ika_dataset/labels/train
    python scripts/audit_classes.py datasets/ika_dataset/labels/train --yaml datasets/ika_dataset.yaml
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

# ADR-004 hedef ornek sayilari — best-3 ortak modeli (15 sinif,
# datasets/ika_dataset.yaml nc:15 ile birebir). cone ve barrier AYRI uzman
# tek-sinif modellerdir (kendi label klasorleriyle ayrica denetlenir; bu
# tabloda yok). Esik: yeterli >=100, sinirda 50-99, zayif <50 (dataset
# dengesizlik notu). moving_obstacle ADR-003 ile LIDAR'a tasindi (kamera
# tarafi 'slider' redundant); OCR ADR-004 ile kaldirildi.
TARGET_COUNTS = {
    "sign_01": 120, "sign_02": 120, "sign_03": 120, "sign_04": 120,
    "sign_05": 120, "sign_06": 120, "sign_07": 120, "sign_08": 120,
    "sign_09": 120, "sign_10": 120, "sign_11": 120,  # §6.2 etap girisi tabelalari
    "sign_11_end": 150,   # §6.2 etap 11 bitisi (uzeri kirmizi cizgili) = yaris sonu
    "sign_stop": 150,     # §6.10 rampa stop isareti
    "slider": 120,        # §6.8 kayar engel (kamera redundant; LIDAR primary)
    "target": 150,        # §6.9 A3 atis hedefi
}


def load_class_names(yaml_path: Path) -> dict:
    """YAML'dan sinif id -> isim haritasi cikar."""
    names = {}
    in_names = False
    for line in yaml_path.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("names:"):
            in_names = True
            continue
        if in_names:
            if not stripped or stripped.startswith("#"):
                continue
            if ":" not in stripped:
                break
            try:
                key, val = stripped.split(":", 1)
                names[int(key.strip())] = val.strip().strip("'\"")
            except (ValueError, IndexError):
                break
    return names


def count_classes(labels_dir: Path) -> Counter:
    counts = Counter()
    for txt in labels_dir.rglob("*.txt"):
        for line in txt.read_text().splitlines():
            parts = line.strip().split()
            if not parts:
                continue
            try:
                counts[int(parts[0])] += 1
            except ValueError:
                continue
    return counts


def main():
    parser = argparse.ArgumentParser(description="YOLO sinif dagilim denetimi")
    parser.add_argument("labels_dir", type=Path, help="Label dosyalarinin oldugu klasor")
    parser.add_argument("--yaml", type=Path, default=Path("datasets/ika_dataset.yaml"),
                        help="Dataset YAML (sinif isimleri icin)")
    args = parser.parse_args()

    if not args.labels_dir.exists():
        print(f"HATA: Klasor yok: {args.labels_dir}", file=sys.stderr)
        sys.exit(1)

    names = load_class_names(args.yaml) if args.yaml.exists() else {}
    counts = count_classes(args.labels_dir)

    if not counts:
        print(f"UYARI: {args.labels_dir} altinda etiket bulunamadi.")
        sys.exit(0)

    total = sum(counts.values())
    print(f"\nKaynak: {args.labels_dir}")
    print(f"Toplam etiket: {total}\n")

    print(f"{'ID':>3} {'Sinif':20s} {'Sayi':>6} {'Hedef':>6} {'Durum':>10}")
    print("-" * 55)

    missing = []
    for class_id in sorted(set(list(counts.keys()) + list(names.keys()))):
        name = names.get(class_id, f"<id={class_id}>")
        count = counts.get(class_id, 0)
        target = TARGET_COUNTS.get(name, 0)

        if target == 0:
            status = "?"
        elif count == 0:
            status = "EKSIK"
            missing.append(name)
        elif count < target * 0.5:
            status = "AZ"
            missing.append(name)
        elif count < target:
            status = "YETERSIZ"
        else:
            status = "OK"

        print(f"{class_id:>3} {name:20s} {count:>6} {target:>6} {status:>10}")

    print()
    if missing:
        print("YAPILACAK: Su siniflar icin ek veri toplanmali:")
        for m in missing:
            print(f"  - {m}")
    else:
        print("Tum siniflar minimum hedefin yarisini gectI. Egitime baslayabilirsin.")


if __name__ == "__main__":
    main()
