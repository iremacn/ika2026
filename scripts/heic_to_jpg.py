#!/usr/bin/env python3
"""
HEIC -> JPG donusturucu.

dökümanlar/İka-dataset/ altindaki iPhone HEIC fotograflarini
datasets/raw/ altina JPG olarak donusturur. Roboflow upload
ve YOLOv8 etiketleme icin gerekli.

Kullanim:
    python scripts/heic_to_jpg.py
    python scripts/heic_to_jpg.py --src <kaynak> --dst <hedef> --quality 92

Bagimlilik:
    pip install pillow pillow-heif
"""

import argparse
import sys
from pathlib import Path

DEFAULT_SRC = Path(__file__).resolve().parent.parent / "dökümanlar" / "İka-dataset"
DEFAULT_DST = Path(__file__).resolve().parent.parent / "datasets" / "raw"


def convert_one(src_path: Path, dst_path: Path, quality: int) -> bool:
    from PIL import Image
    try:
        img = Image.open(src_path)
        img = img.convert("RGB")
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(dst_path, "JPEG", quality=quality, optimize=True)
        return True
    except Exception as e:
        print(f"  HATA {src_path.name}: {e}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(description="HEIC -> JPG donusturucu")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC,
                        help=f"Kaynak dizin (varsayilan: {DEFAULT_SRC})")
    parser.add_argument("--dst", type=Path, default=DEFAULT_DST,
                        help=f"Hedef dizin (varsayilan: {DEFAULT_DST})")
    parser.add_argument("--quality", type=int, default=92,
                        help="JPEG kalite 1-100 (varsayilan 92)")
    parser.add_argument("--overwrite", action="store_true",
                        help="Mevcut JPG'leri uzerine yaz")
    args = parser.parse_args()

    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError:
        print("pillow-heif yuklu degil. Once: pip install pillow pillow-heif",
              file=sys.stderr)
        sys.exit(1)

    if not args.src.exists():
        print(f"Kaynak dizin yok: {args.src}", file=sys.stderr)
        sys.exit(1)

    heic_files = sorted(args.src.glob("*.HEIC")) + sorted(args.src.glob("*.heic"))
    if not heic_files:
        print(f"HEIC dosyasi bulunamadi: {args.src}", file=sys.stderr)
        sys.exit(0)

    print(f"Bulunan HEIC: {len(heic_files)}")
    print(f"Hedef: {args.dst}")
    print(f"Kalite: {args.quality}")
    print()

    ok, skip, fail = 0, 0, 0
    for src in heic_files:
        dst = args.dst / (src.stem + ".jpg")
        if dst.exists() and not args.overwrite:
            skip += 1
            continue
        print(f"[{ok+fail+1}/{len(heic_files)}] {src.name}")
        if convert_one(src, dst, args.quality):
            ok += 1
        else:
            fail += 1

    print()
    print(f"Donusturuldu: {ok}, Atlandi: {skip}, Hata: {fail}")


if __name__ == "__main__":
    main()
