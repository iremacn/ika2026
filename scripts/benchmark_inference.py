#!/usr/bin/env python3
"""
YOLOv8 Inference Benchmark Betiği
===================================
Teknofest IKA 2026 - İnsansız Kara Aracı

Bu betik, YOLOv8 modellerinin çıkarım (inference) performansını ölçer.
CPU, GPU (CUDA) ve TensorRT backend'lerini karşılaştırmak için kullanılır.

Ölçülen metrikler:
  - Ortalama FPS (kare/saniye)
  - Ortalama gecikme (ms)
  - Minimum/Maksimum gecikme (ms)
  - P95/P99 gecikme (ms)
  - GPU bellek kullanımı (MB)
  - Model boyutu (MB)

Kullanım:
  # PyTorch modeli (.pt)
  python3 benchmark_inference.py --model best.pt --iterations 100

  # ONNX modeli
  python3 benchmark_inference.py --model best.onnx --iterations 200

  # TensorRT engine
  python3 benchmark_inference.py --model best.engine --iterations 500

  # Belirli görüntülerle test
  python3 benchmark_inference.py --model best.pt --images ./test_images/

  # Karşılaştırma modu (birden fazla model)
  python3 benchmark_inference.py --compare best.pt best.onnx best.engine

Gereksinimler:
  pip install ultralytics opencv-python numpy
  # GPU için: pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
"""

import argparse
import gc
import os
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

try:
    from ultralytics import YOLO
except ImportError:
    print("[HATA] ultralytics kurulu değil: pip install ultralytics")
    sys.exit(1)


# --- Sabitler ---
DEFAULT_IMG_WIDTH = 640
DEFAULT_IMG_HEIGHT = 480
WARMUP_ITERATIONS = 10  # Isınma iterasyonu (ölçüm dışı)


def get_gpu_memory_usage() -> dict:
    """
    GPU bellek kullanım bilgisini döndür.
    CUDA mevcut değilse boş sözlük döner.
    """
    try:
        import torch

        if torch.cuda.is_available():
            return {
                "allocated_mb": torch.cuda.memory_allocated() / 1024 / 1024,
                "reserved_mb": torch.cuda.memory_reserved() / 1024 / 1024,
                "max_allocated_mb": torch.cuda.max_memory_allocated() / 1024 / 1024,
                "device_name": torch.cuda.get_device_name(0),
                "device_count": torch.cuda.device_count(),
            }
    except ImportError:
        pass
    return {}


def get_model_size_mb(model_path: str) -> float:
    """Model dosyasının boyutunu MB olarak döndür."""
    if os.path.exists(model_path):
        return os.path.getsize(model_path) / (1024 * 1024)
    return 0.0


def generate_test_images(
    count: int, width: int = DEFAULT_IMG_WIDTH, height: int = DEFAULT_IMG_HEIGHT
) -> list:
    """
    Test için sentetik görüntüler oluştur.
    Farklı sahneler simüle edilir (düz renk yerine gerçekçi gürültü).
    """
    images = []
    for i in range(count):
        # Farklı aydınlatma koşullarını simüle et
        base_brightness = np.random.randint(40, 200)
        img = np.full((height, width, 3), base_brightness, dtype=np.uint8)

        # Gaussian gürültü ekle (gerçekçi kamera gürültüsü)
        noise = np.random.normal(0, 25, (height, width, 3)).astype(np.int16)
        img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

        # Rastgele dikdörtgenler ekle (nesne simülasyonu)
        for _ in range(np.random.randint(2, 8)):
            x1 = np.random.randint(0, width - 50)
            y1 = np.random.randint(0, height - 50)
            x2 = x1 + np.random.randint(20, 100)
            y2 = y1 + np.random.randint(20, 100)
            color = tuple(np.random.randint(0, 255, 3).tolist())
            cv2.rectangle(img, (x1, y1), (x2, y2), color, -1)

        images.append(img)

    return images


def load_test_images(
    image_dir: str, width: int = DEFAULT_IMG_WIDTH, height: int = DEFAULT_IMG_HEIGHT
) -> list:
    """Klasörden test görüntülerini yükle."""
    extensions = {".jpg", ".jpeg", ".png", ".bmp", ".tiff"}
    image_files = sorted(
        f
        for f in Path(image_dir).iterdir()
        if f.suffix.lower() in extensions
    )

    if not image_files:
        print(f"[UYARI] '{image_dir}' klasöründe görüntü bulunamadı.")
        return []

    images = []
    for img_path in image_files:
        img = cv2.imread(str(img_path))
        if img is not None:
            img = cv2.resize(img, (width, height))
            images.append(img)

    print(f"[BİLGİ] {len(images)} görüntü yüklendi: {image_dir}")
    return images


def benchmark_model(
    model_path: str,
    images: list,
    iterations: int,
    conf_threshold: float = 0.25,
    img_size: int = 640,
    verbose: bool = False,
) -> dict:
    """
    Tek bir modelin inference performansını ölç.

    Args:
        model_path: Model dosya yolu (.pt, .onnx, .engine)
        images: Test görüntüleri listesi
        iterations: Toplam çıkarım iterasyonu
        conf_threshold: Güven eşiği
        img_size: YOLO giriş boyutu
        verbose: Ayrıntılı çıktı

    Returns:
        Benchmark sonuçları sözlüğü
    """
    ext = os.path.splitext(model_path)[1].lower()
    model_size = get_model_size_mb(model_path)

    print(f"\n{'=' * 55}")
    print(f"  Model: {os.path.basename(model_path)}")
    print(f"  Boyut: {model_size:.1f} MB | Format: {ext}")
    print(f"  İterasyonlar: {iterations} (+ {WARMUP_ITERATIONS} ısınma)")
    print(f"{'=' * 55}")

    # Modeli yükle
    print("[BİLGİ] Model yükleniyor...")
    load_start = time.perf_counter()
    model = YOLO(model_path)
    load_time = (time.perf_counter() - load_start) * 1000
    print(f"[BİLGİ] Model yükleme süresi: {load_time:.1f} ms")

    # GPU bellek durumu (yükleme sonrası)
    gpu_before = get_gpu_memory_usage()

    # Isınma iterasyonları (CPU/GPU önbelleklerini doldur)
    print(f"[BİLGİ] Isınma ({WARMUP_ITERATIONS} iterasyon)...")
    for i in range(WARMUP_ITERATIONS):
        img = images[i % len(images)]
        _ = model(img, imgsz=img_size, conf=conf_threshold, verbose=False)

    # GPU bellek durumu (isınma sonrası)
    gpu_after_warmup = get_gpu_memory_usage()

    # Ana benchmark döngüsü
    print(f"[BİLGİ] Benchmark başlatıldı ({iterations} iterasyon)...")
    latencies = []
    detection_counts = []

    total_start = time.perf_counter()

    for i in range(iterations):
        img = images[i % len(images)]

        # Tek çıkarım süresini ölç
        iter_start = time.perf_counter()
        results = model(img, imgsz=img_size, conf=conf_threshold, verbose=False)
        iter_end = time.perf_counter()

        latency_ms = (iter_end - iter_start) * 1000
        latencies.append(latency_ms)

        # Tespit sayısı
        if results and len(results) > 0:
            n_detections = len(results[0].boxes) if results[0].boxes is not None else 0
            detection_counts.append(n_detections)

        # İlerleme göster
        if verbose and (i + 1) % 50 == 0:
            current_fps = (i + 1) / (time.perf_counter() - total_start)
            print(f"  [{i + 1}/{iterations}] Anlık FPS: {current_fps:.1f}")

    total_time = time.perf_counter() - total_start

    # GPU bellek durumu (benchmark sonrası)
    gpu_after = get_gpu_memory_usage()

    # İstatistikleri hesapla
    latencies_sorted = sorted(latencies)
    avg_latency = statistics.mean(latencies)
    std_latency = statistics.stdev(latencies) if len(latencies) > 1 else 0
    min_latency = min(latencies)
    max_latency = max(latencies)
    median_latency = statistics.median(latencies)
    p95_idx = int(len(latencies_sorted) * 0.95)
    p99_idx = int(len(latencies_sorted) * 0.99)
    p95_latency = latencies_sorted[min(p95_idx, len(latencies_sorted) - 1)]
    p99_latency = latencies_sorted[min(p99_idx, len(latencies_sorted) - 1)]

    avg_fps = 1000.0 / avg_latency if avg_latency > 0 else 0
    throughput_fps = iterations / total_time if total_time > 0 else 0

    result = {
        "model_path": model_path,
        "model_name": os.path.basename(model_path),
        "model_format": ext,
        "model_size_mb": model_size,
        "iterations": iterations,
        "total_time_s": total_time,
        "avg_fps": avg_fps,
        "throughput_fps": throughput_fps,
        "avg_latency_ms": avg_latency,
        "std_latency_ms": std_latency,
        "min_latency_ms": min_latency,
        "max_latency_ms": max_latency,
        "median_latency_ms": median_latency,
        "p95_latency_ms": p95_latency,
        "p99_latency_ms": p99_latency,
        "model_load_time_ms": load_time,
        "avg_detections": statistics.mean(detection_counts) if detection_counts else 0,
        "gpu_info": gpu_after,
        "gpu_memory_allocated_mb": gpu_after.get("allocated_mb", 0),
        "gpu_memory_peak_mb": gpu_after.get("max_allocated_mb", 0),
        "latencies": latencies,
    }

    return result


def print_results(result: dict):
    """Tek model benchmark sonuçlarını formatlanmış yazdır."""
    print(f"\n{'─' * 55}")
    print(f"  BENCHMARK SONUÇLARI: {result['model_name']}")
    print(f"{'─' * 55}")
    print(f"  Model Formatı      : {result['model_format']}")
    print(f"  Model Boyutu       : {result['model_size_mb']:.1f} MB")
    print(f"  Yükleme Süresi     : {result['model_load_time_ms']:.1f} ms")
    print(f"")
    print(f"  Ortalama FPS       : {result['avg_fps']:.1f}")
    print(f"  Throughput FPS     : {result['throughput_fps']:.1f}")
    print(f"")
    print(f"  Gecikme (Latency):")
    print(f"    Ortalama         : {result['avg_latency_ms']:.2f} ms")
    print(f"    Std Sapma        : {result['std_latency_ms']:.2f} ms")
    print(f"    Minimum          : {result['min_latency_ms']:.2f} ms")
    print(f"    Maksimum         : {result['max_latency_ms']:.2f} ms")
    print(f"    Medyan           : {result['median_latency_ms']:.2f} ms")
    print(f"    P95              : {result['p95_latency_ms']:.2f} ms")
    print(f"    P99              : {result['p99_latency_ms']:.2f} ms")
    print(f"")
    print(f"  Ort. Tespit Sayısı : {result['avg_detections']:.1f}")

    if result["gpu_info"]:
        print(f"")
        print(f"  GPU Bilgisi:")
        print(f"    Cihaz            : {result['gpu_info'].get('device_name', 'N/A')}")
        print(f"    Ayrılan Bellek   : {result['gpu_memory_allocated_mb']:.1f} MB")
        print(f"    Tepe Bellek      : {result['gpu_memory_peak_mb']:.1f} MB")
    else:
        print(f"\n  GPU: Kullanılmıyor (CPU modu)")

    print(f"{'─' * 55}")


def print_comparison_table(results: list):
    """Birden fazla modelin karşılaştırma tablosunu yazdır."""
    print(f"\n{'=' * 80}")
    print(f"  MODEL KARŞILAŞTIRMA TABLOSU")
    print(f"{'=' * 80}")

    # Tablo başlıkları
    header = f"{'Model':<25} {'Format':<8} {'Boyut':>8} {'FPS':>8} {'Ort.ms':>8} {'P95ms':>8} {'GPU MB':>8}"
    print(f"  {header}")
    print(f"  {'─' * len(header)}")

    for r in results:
        name = r["model_name"][:24]
        fmt = r["model_format"]
        size = f"{r['model_size_mb']:.1f}"
        fps = f"{r['avg_fps']:.1f}"
        avg_lat = f"{r['avg_latency_ms']:.2f}"
        p95_lat = f"{r['p95_latency_ms']:.2f}"
        gpu_mem = f"{r['gpu_memory_allocated_mb']:.1f}" if r["gpu_info"] else "N/A"

        print(f"  {name:<25} {fmt:<8} {size:>8} {fps:>8} {avg_lat:>8} {p95_lat:>8} {gpu_mem:>8}")

    print(f"  {'─' * len(header)}")

    # En iyi modeli belirle
    best = min(results, key=lambda x: x["avg_latency_ms"])
    print(f"\n  En Hızlı Model: {best['model_name']} ({best['avg_fps']:.1f} FPS)")

    # Gerçek zamanlı (30+ FPS) kontrolü
    realtime_models = [r for r in results if r["avg_fps"] >= 30]
    if realtime_models:
        print(f"  Gerçek Zamanlı (>30 FPS): {', '.join(r['model_name'] for r in realtime_models)}")
    else:
        print(f"  [UYARI] Hiçbir model gerçek zamanlı (>30 FPS) performansa ulaşamadı!")
    print(f"{'=' * 80}")


def save_results_csv(results: list, output_path: str):
    """Sonuçları CSV dosyasına kaydet."""
    import csv

    fieldnames = [
        "model_name",
        "model_format",
        "model_size_mb",
        "iterations",
        "avg_fps",
        "throughput_fps",
        "avg_latency_ms",
        "std_latency_ms",
        "min_latency_ms",
        "max_latency_ms",
        "median_latency_ms",
        "p95_latency_ms",
        "p99_latency_ms",
        "model_load_time_ms",
        "avg_detections",
        "gpu_memory_allocated_mb",
        "gpu_memory_peak_mb",
    ]

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for r in results:
            writer.writerow(r)

    print(f"[BİLGİ] Sonuçlar CSV olarak kaydedildi: {output_path}")


def plot_latency_histogram(results: list, output_path: str = None):
    """Gecikme dağılımını histogram olarak çiz."""
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("[UYARI] matplotlib kurulu değil, histogram atlanıyor.")
        return

    fig, axes = plt.subplots(1, len(results), figsize=(6 * len(results), 4))
    if len(results) == 1:
        axes = [axes]

    for ax, result in zip(axes, results):
        latencies = result["latencies"]
        ax.hist(latencies, bins=50, alpha=0.75, edgecolor="black", linewidth=0.5)
        ax.axvline(
            result["avg_latency_ms"],
            color="red",
            linestyle="--",
            label=f"Ort: {result['avg_latency_ms']:.1f}ms",
        )
        ax.axvline(
            result["p95_latency_ms"],
            color="orange",
            linestyle="--",
            label=f"P95: {result['p95_latency_ms']:.1f}ms",
        )
        ax.set_xlabel("Gecikme (ms)")
        ax.set_ylabel("Frekans")
        ax.set_title(result["model_name"])
        ax.legend()

    plt.suptitle("Teknofest IKA 2026 - Inference Gecikme Dagilimi", fontsize=14)
    plt.tight_layout()

    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        print(f"[BİLGİ] Histogram kaydedildi: {output_path}")
    else:
        plt.show()


def main():
    parser = argparse.ArgumentParser(
        description="YOLOv8 Inference Benchmark - Teknofest IKA 2026",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Örnekler:
  # Tek model benchmark
  %(prog)s --model best.pt --iterations 100

  # Belirli görüntülerle test
  %(prog)s --model best.pt --images ./test_images/ --iterations 200

  # Birden fazla model karşılaştırma
  %(prog)s --compare best.pt best.onnx best.engine --iterations 100

  # Sonuçları kaydet
  %(prog)s --model best.pt --iterations 100 --output-csv results.csv --save-plot

Desteklenen Formatlar:
  .pt      : PyTorch (CPU/GPU)
  .onnx    : ONNX Runtime (CPU/GPU)
  .engine  : TensorRT (GPU)
  .tflite  : TensorFlow Lite (CPU)
        """,
    )

    model_group = parser.add_mutually_exclusive_group(required=True)
    model_group.add_argument(
        "--model", type=str, help="Model dosya yolu (.pt, .onnx, .engine)"
    )
    model_group.add_argument(
        "--compare",
        nargs="+",
        type=str,
        help="Karşılaştırılacak model dosyaları",
    )

    parser.add_argument(
        "--iterations",
        "-n",
        type=int,
        default=100,
        help="Çıkarım iterasyonu sayısı (varsayılan: 100)",
    )
    parser.add_argument(
        "--images",
        type=str,
        default=None,
        help="Test görüntülerinin bulunduğu klasör",
    )
    parser.add_argument(
        "--img-size",
        type=int,
        default=640,
        help="YOLO giriş boyutu (varsayılan: 640)",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=DEFAULT_IMG_WIDTH,
        help=f"Test görüntüsü genişliği (varsayılan: {DEFAULT_IMG_WIDTH})",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=DEFAULT_IMG_HEIGHT,
        help=f"Test görüntüsü yüksekliği (varsayılan: {DEFAULT_IMG_HEIGHT})",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=0.25,
        help="Güven eşiği (varsayılan: 0.25)",
    )
    parser.add_argument(
        "--output-csv",
        type=str,
        default=None,
        help="Sonuçları CSV dosyasına kaydet",
    )
    parser.add_argument(
        "--save-plot",
        action="store_true",
        help="Gecikme histogramını kaydet",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Ayrıntılı çıktı",
    )

    args = parser.parse_args()

    print("=" * 55)
    print("  Teknofest IKA 2026 - YOLOv8 Inference Benchmark")
    print("=" * 55)

    # Test görüntülerini hazırla
    if args.images:
        images = load_test_images(args.images, args.width, args.height)
        if not images:
            print("[BİLGİ] Sentetik görüntüler oluşturuluyor...")
            images = generate_test_images(20, args.width, args.height)
    else:
        print(f"[BİLGİ] {args.width}x{args.height} sentetik görüntüler oluşturuluyor...")
        images = generate_test_images(20, args.width, args.height)

    # GPU bilgisi
    gpu_info = get_gpu_memory_usage()
    if gpu_info:
        print(f"[BİLGİ] GPU: {gpu_info.get('device_name', 'N/A')}")
    else:
        print("[BİLGİ] GPU bulunamadı - CPU modunda çalışılacak")

    # Model listesi
    model_paths = [args.model] if args.model else args.compare

    # Model dosyalarının varlığını kontrol et
    for mp in model_paths:
        if not os.path.exists(mp):
            print(f"[HATA] Model dosyası bulunamadı: {mp}")
            sys.exit(1)

    # Benchmark çalıştır
    all_results = []
    for model_path in model_paths:
        result = benchmark_model(
            model_path=model_path,
            images=images,
            iterations=args.iterations,
            conf_threshold=args.conf,
            img_size=args.img_size,
            verbose=args.verbose,
        )
        print_results(result)
        all_results.append(result)

        # GPU belleğini temizle
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.reset_peak_memory_stats()
        except ImportError:
            pass

    # Karşılaştırma tablosu
    if len(all_results) > 1:
        print_comparison_table(all_results)

    # CSV çıktısı
    if args.output_csv:
        save_results_csv(all_results, args.output_csv)

    # Histogram
    if args.save_plot:
        plot_path = args.output_csv.replace(".csv", "_latency.png") if args.output_csv else "benchmark_latency.png"
        plot_latency_histogram(all_results, plot_path)

    # IKA yarışması için öneriler
    print(f"\n{'=' * 55}")
    print("  IKA YARIŞMASI İÇİN ÖNERİLER")
    print(f"{'=' * 55}")

    best = min(all_results, key=lambda x: x["avg_latency_ms"])
    fps = best["avg_fps"]

    if fps >= 30:
        print(f"  Model {best['model_name']} gerçek zamanlı çalışabilir ({fps:.0f} FPS).")
    elif fps >= 15:
        print(f"  Model {best['model_name']} düşük FPS'de çalışıyor ({fps:.0f} FPS).")
        print("  Öneriler:")
        print("    - TensorRT export deneyin: yolo export model=best.pt format=engine")
        print("    - Daha küçük model deneyin (YOLOv8n veya YOLOv8s)")
        print("    - Giriş boyutunu düşürün (--img-size 416)")
    else:
        print(f"  [UYARI] Model çok yavaş ({fps:.0f} FPS)!")
        print("  Öneriler:")
        print("    - GPU kullanımını kontrol edin")
        print("    - TensorRT veya ONNX formatına geçin")
        print("    - YOLOv8n (nano) modeli deneyin")
        print("    - INT8 quantization uygulayın")

    print(f"{'=' * 55}\n")


if __name__ == "__main__":
    main()
