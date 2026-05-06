#!/usr/bin/env python3
"""
YOLO best-3.pt sentetik tabela tanıma testi.

Şartname §6.2 spec'ine uygun tabela üretir (60 cm dış çap, kırmızı çember,
Arial Black numara), modelden geçirir, doğru sınıfa karar veriyor mu raporlar.

13 senaryo:
  sign_01..sign_11 (etap girişi)
  sign_11_end      (üzeri kırmızı çizgili 11 = yarış sonu)
  sign_stop        (kırmızı yuvarlak içinde "stop")
"""

import os
import sys
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(REPO, "models/best-3.pt")
OUTPUT_DIR = "/tmp/ika_sign_test"
os.makedirs(OUTPUT_DIR, exist_ok=True)


def find_bold_font():
    """Arial Black benzeri kalın font bul (Mac/Linux)."""
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def make_stage_sign(text, image_size=640, with_strikethrough=False):
    """Şartname §6.2 sadık etap tabelası üret.

    Beyaz arka plan üstüne kırmızı kalın çember + içinde siyah Arial Black
    numara. Tabela etrafında bağlam (gri zemin = yol) ekle.
    """
    img = Image.new("RGB", (image_size, image_size), (180, 180, 180))  # gri yol
    draw = ImageDraw.Draw(img)

    # Tabela yerleşimi: ortada, ekranın 60%'ı kadar
    cx, cy = image_size // 2, image_size // 2
    radius_outer = int(image_size * 0.30)
    radius_inner = int(radius_outer * 0.85)

    # Kırmızı dış halka
    draw.ellipse(
        (cx - radius_outer, cy - radius_outer,
         cx + radius_outer, cy + radius_outer),
        fill=(220, 30, 30),
    )
    # Beyaz iç daire
    draw.ellipse(
        (cx - radius_inner, cy - radius_inner,
         cx + radius_inner, cy + radius_inner),
        fill=(250, 250, 250),
    )

    # Numara/yazı
    font_path = find_bold_font()
    if font_path:
        font_size = int(radius_inner * 1.1)
        font = ImageFont.truetype(font_path, font_size)
    else:
        font = ImageFont.load_default()

    # Metin boyutunu ölç (PIL versiyon farkı için fallback)
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        offset_y = bbox[1]
    except AttributeError:
        tw, th = draw.textsize(text, font=font)
        offset_y = 0

    draw.text((cx - tw // 2, cy - th // 2 - offset_y), text,
              fill=(20, 20, 20), font=font)

    # Bitiş tabelası: üzeri kalın kırmızı çizgi (sol-üst ↘ sağ-alt)
    if with_strikethrough:
        line_w = int(radius_outer * 0.18)
        draw.line(
            (cx - radius_outer * 0.85, cy - radius_outer * 0.85,
             cx + radius_outer * 0.85, cy + radius_outer * 0.85),
            fill=(220, 30, 30), width=line_w,
        )

    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def make_stop_sign(image_size=640):
    """Kırmızı yuvarlak + 'STOP' yazısı (§6.10)."""
    img = Image.new("RGB", (image_size, image_size), (180, 180, 180))
    draw = ImageDraw.Draw(img)
    cx, cy = image_size // 2, image_size // 2
    r = int(image_size * 0.30)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(220, 30, 30))

    font_path = find_bold_font()
    font_size = int(r * 0.55)
    font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default()
    text = "STOP"
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        offset_y = bbox[1]
    except AttributeError:
        tw, th = draw.textsize(text, font=font)
        offset_y = 0
    draw.text((cx - tw // 2, cy - th // 2 - offset_y), text,
              fill=(255, 255, 255), font=font)

    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def main():
    if not os.path.exists(MODEL_PATH):
        print(f"HATA: model yok: {MODEL_PATH}", file=sys.stderr)
        sys.exit(1)

    # Senaryolar: (üretim_metni, beklenen_sınıf, fonksiyon, kwargs)
    scenarios = []
    for n in range(1, 12):
        scenarios.append(
            (str(n), f"sign_{n:02d}", make_stage_sign, {"text": str(n)})
        )
    scenarios.append(("11_end", "sign_11_end", make_stage_sign,
                      {"text": "11", "with_strikethrough": True}))
    scenarios.append(("stop", "sign_stop", make_stop_sign, {}))

    print(f"Model: {MODEL_PATH}")
    print(f"Test görüntüleri: {OUTPUT_DIR}")
    print(f"Toplam senaryo: {len(scenarios)}\n")

    from ultralytics import YOLO
    model = YOLO(MODEL_PATH)
    print(f"Model sınıf isimleri: {len(model.names)} sınıf yüklendi\n")

    print(f"{'Beklenen':<14} {'Tahmin (top-1)':<18} {'Skor':<8} {'Sonuç'}")
    print("-" * 60)

    correct = 0
    total = len(scenarios)
    detailed = []

    for label, expected, fn, kwargs in scenarios:
        img = fn(**kwargs)
        out_path = os.path.join(OUTPUT_DIR, f"sign_{label}.png")
        cv2.imwrite(out_path, img)

        results = model.predict(img, conf=0.05, verbose=False, imgsz=640)
        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            top_class, top_score = "(tespit yok)", 0.0
            ok = False
        else:
            # En yüksek confidence'a sahip detection
            scores = boxes.conf.cpu().numpy()
            best = int(scores.argmax())
            cls_id = int(boxes.cls[best].item())
            top_class = model.names[cls_id]
            top_score = float(scores[best])
            ok = top_class == expected

        marker = "OK" if ok else "FAIL"
        print(f"{expected:<14} {top_class:<18} {top_score:>6.2f}   {marker}")
        detailed.append((expected, top_class, top_score, ok, out_path))
        if ok:
            correct += 1

    print("-" * 60)
    print(f"\nSonuç: {correct}/{total} doğru tahmin ({correct*100//total}%)")
    print(f"\nÜretilen görüntüler:")
    for _, _, _, _, p in detailed:
        print(f"  {p}")

    return 0 if correct == total else 1


if __name__ == "__main__":
    sys.exit(main())
