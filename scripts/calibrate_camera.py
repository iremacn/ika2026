#!/usr/bin/env python3
"""
Kamera İç (Intrinsic) Kalibrasyon Betiği
=========================================
Teknofest IKA 2026 - İnsansız Kara Aracı

Bu betik, kamera iç parametrelerini (focal length, principal point, distortion)
OpenCV dama tahtası (checkerboard) kalibrasyon yöntemiyle hesaplar.

Çıktılar:
  - camera_info.yaml  : ROS 2 camera_info_manager formatında kalibrasyon dosyası
  - calibration.npz   : NumPy formatında ham kalibrasyon verileri

Kullanım:
  # Kayıtlı görüntülerden kalibrasyon
  python3 calibrate_camera.py --images ./calibration_images/ --board 9x6 --square 0.025

  # Canlı kamera beslemesinden kalibrasyon
  python3 calibrate_camera.py --camera 0 --board 9x6 --square 0.025

  # Yardım
  python3 calibrate_camera.py --help

Gereksinimler:
  pip install opencv-python numpy pyyaml
"""

import argparse
import glob
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

try:
    import yaml
except ImportError:
    print("[HATA] PyYAML kurulu değil. Kurmak için: pip install pyyaml")
    sys.exit(1)


def parse_board_size(board_str: str) -> tuple:
    """Dama tahtası boyutunu ayrıştır (ör: '9x6' -> (9, 6))."""
    try:
        parts = board_str.lower().split("x")
        return (int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        raise argparse.ArgumentTypeError(
            f"Geçersiz dama tahtası boyutu: '{board_str}'. Örnek format: 9x6"
        )


def find_checkerboard_corners(
    image: np.ndarray,
    board_size: tuple,
    refine: bool = True,
) -> tuple:
    """
    Görüntüde dama tahtası köşelerini bul.

    Args:
        image: Giriş görüntüsü (BGR)
        board_size: İç köşe sayısı (sütun, satır)
        refine: Alt piksel doğruluğunda iyileştirme uygula

    Returns:
        (found, corners): Bulundu mu ve köşe koordinatları
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Dama tahtası köşelerini bul
    flags = (
        cv2.CALIB_CB_ADAPTIVE_THRESH
        | cv2.CALIB_CB_FAST_CHECK
        | cv2.CALIB_CB_NORMALIZE_IMAGE
    )
    found, corners = cv2.findChessboardCorners(gray, board_size, flags)

    if found and refine:
        # Alt piksel doğruluğunda köşe iyileştirmesi
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
        corners = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)

    return found, corners, gray


def calibrate_from_images(
    image_dir: str,
    board_size: tuple,
    square_size: float,
    show_corners: bool = False,
) -> dict:
    """
    Kaydedilmiş görüntülerden kamera kalibrasyonu yap.

    Args:
        image_dir: Kalibrasyon görüntülerinin bulunduğu klasör
        board_size: İç köşe sayısı (sütun, satır)
        square_size: Kare kenar uzunluğu (metre cinsinden)
        show_corners: Bulunan köşeleri göster

    Returns:
        Kalibrasyon sonuçları sözlüğü
    """
    # Desteklenen görüntü formatları
    extensions = ["*.jpg", "*.jpeg", "*.png", "*.bmp", "*.tiff"]
    image_files = []
    for ext in extensions:
        image_files.extend(glob.glob(os.path.join(image_dir, ext)))
        image_files.extend(glob.glob(os.path.join(image_dir, ext.upper())))

    image_files = sorted(set(image_files))

    if not image_files:
        print(f"[HATA] '{image_dir}' klasöründe görüntü bulunamadı!")
        sys.exit(1)

    print(f"[BİLGİ] {len(image_files)} görüntü bulundu.")

    # 3B dünya koordinatları (dama tahtası düzlemi üzerinde)
    objp = np.zeros((board_size[0] * board_size[1], 3), np.float32)
    objp[:, :2] = np.mgrid[0 : board_size[0], 0 : board_size[1]].T.reshape(-1, 2)
    objp *= square_size

    obj_points = []  # 3B noktalar (dünya koordinatları)
    img_points = []  # 2B noktalar (görüntü koordinatları)
    image_size = None
    used_images = 0

    for i, img_path in enumerate(image_files):
        img = cv2.imread(img_path)
        if img is None:
            print(f"  [UYARI] Okunamayan görüntü atlanıyor: {img_path}")
            continue

        if image_size is None:
            image_size = (img.shape[1], img.shape[0])  # (genişlik, yükseklik)

        found, corners, gray = find_checkerboard_corners(img, board_size)

        if found:
            obj_points.append(objp)
            img_points.append(corners)
            used_images += 1
            status = "✓ Köşeler bulundu"

            if show_corners:
                vis = img.copy()
                cv2.drawChessboardCorners(vis, board_size, corners, found)
                cv2.imshow("Kalibrasyon Köşeleri", vis)
                cv2.waitKey(500)
        else:
            status = "✗ Köşeler bulunamadı"

        print(f"  [{i + 1}/{len(image_files)}] {os.path.basename(img_path)}: {status}")

    if show_corners:
        cv2.destroyAllWindows()

    if used_images < 10:
        print(
            f"\n[UYARI] Sadece {used_images} görüntü kullanıldı. "
            "Daha iyi sonuç için en az 15-20 görüntü önerilir."
        )

    if used_images < 3:
        print("[HATA] Kalibrasyon için en az 3 geçerli görüntü gerekli!")
        sys.exit(1)

    print(f"\n[BİLGİ] Kalibrasyon hesaplanıyor ({used_images} görüntü ile)...")

    # Kalibrasyon hesapla
    ret, camera_matrix, dist_coeffs, rvecs, tvecs = cv2.calibrateCamera(
        obj_points, img_points, image_size, None, None
    )

    # Yeniden yansıtma (reprojection) hatasını hesapla
    total_error = 0
    for i in range(len(obj_points)):
        projected, _ = cv2.projectPoints(
            obj_points[i], rvecs[i], tvecs[i], camera_matrix, dist_coeffs
        )
        error = cv2.norm(img_points[i], projected, cv2.NORM_L2) / len(projected)
        total_error += error

    mean_error = total_error / len(obj_points)

    return {
        "camera_matrix": camera_matrix,
        "dist_coeffs": dist_coeffs,
        "image_size": image_size,
        "rvecs": rvecs,
        "tvecs": tvecs,
        "rms_error": ret,
        "mean_reproj_error": mean_error,
        "used_images": used_images,
        "total_images": len(image_files),
    }


def calibrate_from_camera(
    camera_id: int,
    board_size: tuple,
    square_size: float,
    num_captures: int = 20,
    save_images: str = None,
) -> dict:
    """
    Canlı kamera beslemesinden kalibrasyon yap.

    Args:
        camera_id: Kamera cihaz ID'si (genellikle 0)
        board_size: İç köşe sayısı
        square_size: Kare kenar uzunluğu (metre)
        num_captures: Yakalanacak görüntü sayısı
        save_images: Görüntüleri kaydetmek için klasör (opsiyonel)
    """
    cap = cv2.VideoCapture(camera_id)
    if not cap.isOpened():
        print(f"[HATA] Kamera {camera_id} açılamadı!")
        sys.exit(1)

    # Kamera çözünürlüğünü ayarla
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    if save_images:
        os.makedirs(save_images, exist_ok=True)

    print("[BİLGİ] Kamera kalibrasyonu başlatıldı.")
    print(f"  Dama tahtası: {board_size[0]}x{board_size[1]}, kare boyutu: {square_size}m")
    print(f"  Hedef yakalama sayısı: {num_captures}")
    print()
    print("  Kontroller:")
    print("    SPACE : Görüntü yakala")
    print("    C     : Otomatik yakalama modu (her 2 saniye)")
    print("    Q/ESC : Çıkış ve kalibrasyon")
    print()

    objp = np.zeros((board_size[0] * board_size[1], 3), np.float32)
    objp[:, :2] = np.mgrid[0 : board_size[0], 0 : board_size[1]].T.reshape(-1, 2)
    objp *= square_size

    obj_points = []
    img_points = []
    image_size = None
    captured = 0
    auto_capture = False
    last_capture_time = 0

    while captured < num_captures:
        ret, frame = cap.read()
        if not ret:
            print("[HATA] Kameradan kare okunamadı!")
            break

        if image_size is None:
            image_size = (frame.shape[1], frame.shape[0])

        display = frame.copy()
        found, corners, gray = find_checkerboard_corners(frame, board_size)

        if found:
            cv2.drawChessboardCorners(display, board_size, corners, found)

        # Durum bilgisi göster
        status = f"Yakalanan: {captured}/{num_captures}"
        if auto_capture:
            status += " [OTOMATİK]"
        color = (0, 255, 0) if found else (0, 0, 255)
        cv2.putText(display, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        if found:
            cv2.putText(
                display,
                "Dama tahtasi bulundu - SPACE ile yakala",
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2,
            )

        cv2.imshow("Kamera Kalibrasyonu", display)

        # Otomatik yakalama
        current_time = time.time()
        should_capture = False

        if auto_capture and found and (current_time - last_capture_time) > 2.0:
            should_capture = True

        key = cv2.waitKey(30) & 0xFF

        if key == ord(" ") and found:
            should_capture = True
        elif key == ord("c"):
            auto_capture = not auto_capture
            mode = "AÇIK" if auto_capture else "KAPALI"
            print(f"  Otomatik yakalama: {mode}")
        elif key == ord("q") or key == 27:
            break

        if should_capture:
            obj_points.append(objp)
            img_points.append(corners)
            captured += 1
            last_capture_time = current_time
            print(f"  [{captured}/{num_captures}] Görüntü yakalandı")

            if save_images:
                img_path = os.path.join(save_images, f"calib_{captured:03d}.jpg")
                cv2.imwrite(img_path, frame)

    cap.release()
    cv2.destroyAllWindows()

    if captured < 3:
        print("[HATA] Kalibrasyon için en az 3 görüntü gerekli!")
        sys.exit(1)

    print(f"\n[BİLGİ] Kalibrasyon hesaplanıyor ({captured} görüntü ile)...")

    ret, camera_matrix, dist_coeffs, rvecs, tvecs = cv2.calibrateCamera(
        obj_points, img_points, image_size, None, None
    )

    total_error = 0
    for i in range(len(obj_points)):
        projected, _ = cv2.projectPoints(
            obj_points[i], rvecs[i], tvecs[i], camera_matrix, dist_coeffs
        )
        error = cv2.norm(img_points[i], projected, cv2.NORM_L2) / len(projected)
        total_error += error
    mean_error = total_error / len(obj_points)

    return {
        "camera_matrix": camera_matrix,
        "dist_coeffs": dist_coeffs,
        "image_size": image_size,
        "rvecs": rvecs,
        "tvecs": tvecs,
        "rms_error": ret,
        "mean_reproj_error": mean_error,
        "used_images": captured,
        "total_images": captured,
    }


def save_ros2_camera_info(result: dict, output_path: str, camera_name: str = "ika_camera"):
    """
    Kalibrasyon sonuçlarını ROS 2 camera_info_manager formatında kaydet.

    Bu format, image_pipeline ve camera_calibration_parsers paketleri
    tarafından doğrudan okunabilir.
    """
    K = result["camera_matrix"]  # 3x3 kamera matrisi
    D = result["dist_coeffs"].flatten()  # Distorsiyon katsayıları
    w, h = result["image_size"]

    # Rektifikasyon matrisi (mono kamera için birim matris)
    R = np.eye(3)

    # Projeksiyon matrisi (3x4)
    P = np.zeros((3, 4))
    P[:3, :3] = K

    # ROS 2 camera_info formatı
    camera_info = {
        "image_width": int(w),
        "image_height": int(h),
        "camera_name": camera_name,
        "camera_matrix": {
            "rows": 3,
            "cols": 3,
            "data": K.flatten().tolist(),
        },
        "distortion_model": "plumb_bob",
        "distortion_coefficients": {
            "rows": 1,
            "cols": len(D),
            "data": D.tolist(),
        },
        "rectification_matrix": {
            "rows": 3,
            "cols": 3,
            "data": R.flatten().tolist(),
        },
        "projection_matrix": {
            "rows": 3,
            "cols": 4,
            "data": P.flatten().tolist(),
        },
    }

    with open(output_path, "w") as f:
        yaml.dump(camera_info, f, default_flow_style=False, sort_keys=False)

    print(f"[BİLGİ] ROS 2 camera_info kaydedildi: {output_path}")


def save_calibration_npz(result: dict, output_path: str):
    """Kalibrasyon verilerini NumPy formatında kaydet."""
    np.savez(
        output_path,
        camera_matrix=result["camera_matrix"],
        dist_coeffs=result["dist_coeffs"],
        image_size=np.array(result["image_size"]),
        rms_error=result["rms_error"],
    )
    print(f"[BİLGİ] NumPy kalibrasyon verisi kaydedildi: {output_path}")


def print_results(result: dict):
    """Kalibrasyon sonuçlarını formatlanmış şekilde yazdır."""
    K = result["camera_matrix"]
    D = result["dist_coeffs"].flatten()
    w, h = result["image_size"]

    print("\n" + "=" * 60)
    print("  KAMERA KALİBRASYON SONUÇLARI")
    print("=" * 60)
    print(f"\n  Görüntü Boyutu  : {w}x{h}")
    print(f"  Kullanılan Görüntü: {result['used_images']}/{result['total_images']}")
    print(f"\n  RMS Hatası       : {result['rms_error']:.4f} piksel")
    print(f"  Ortalama Reproj. : {result['mean_reproj_error']:.4f} piksel")

    print(f"\n  Odak Uzaklığı (fx): {K[0, 0]:.2f} piksel")
    print(f"  Odak Uzaklığı (fy): {K[1, 1]:.2f} piksel")
    print(f"  Ana Nokta (cx)    : {K[0, 2]:.2f} piksel")
    print(f"  Ana Nokta (cy)    : {K[1, 2]:.2f} piksel")

    print(f"\n  Distorsiyon Katsayıları:")
    labels = ["k1", "k2", "p1", "p2", "k3"]
    for i, (label, val) in enumerate(zip(labels, D)):
        print(f"    {label}: {val:.6f}")

    # Kalibrasyon kalitesini değerlendir
    print(f"\n  Kalite Değerlendirmesi:")
    rms = result["rms_error"]
    if rms < 0.5:
        quality = "Mükemmel"
    elif rms < 1.0:
        quality = "İyi"
    elif rms < 2.0:
        quality = "Kabul Edilebilir"
    else:
        quality = "Kötü - Yeniden kalibrasyon önerilir"
    print(f"    {quality} (RMS: {rms:.4f})")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Kamera İç (Intrinsic) Kalibrasyon - Teknofest IKA 2026",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Örnekler:
  # Kayıtlı görüntülerden kalibrasyon (9x6 dama tahtası, 2.5cm kare)
  %(prog)s --images ./calib_images/ --board 9x6 --square 0.025

  # Canlı kamera ile kalibrasyon
  %(prog)s --camera 0 --board 9x6 --square 0.025

  # Sonuçları belirli bir dosyaya kaydet
  %(prog)s --images ./calib_images/ --board 9x6 --square 0.025 --output my_camera.yaml

Dama Tahtası Boyutu:
  --board parametresi iç köşe sayısını belirtir (kare sayısı değil).
  Örneğin, 10x7 kareli bir dama tahtası için: --board 9x6
        """,
    )

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--images",
        type=str,
        help="Kalibrasyon görüntülerinin bulunduğu klasör yolu",
    )
    source.add_argument(
        "--camera",
        type=int,
        help="Kamera cihaz ID'si (ör: 0, 1, 2)",
    )

    parser.add_argument(
        "--board",
        type=str,
        required=True,
        help="Dama tahtası iç köşe sayısı (ör: 9x6)",
    )
    parser.add_argument(
        "--square",
        type=float,
        required=True,
        help="Kare kenar uzunluğu (metre cinsinden, ör: 0.025)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="camera_info.yaml",
        help="Çıktı YAML dosyası (varsayılan: camera_info.yaml)",
    )
    parser.add_argument(
        "--camera-name",
        type=str,
        default="ika_camera",
        help="ROS 2 kamera adı (varsayılan: ika_camera)",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Bulunan köşeleri görsel olarak göster",
    )
    parser.add_argument(
        "--save-images",
        type=str,
        default=None,
        help="Canlı yakalama sırasında görüntüleri kaydetmek için klasör",
    )
    parser.add_argument(
        "--num-captures",
        type=int,
        default=20,
        help="Canlı modda yakalanacak görüntü sayısı (varsayılan: 20)",
    )

    args = parser.parse_args()
    board_size = parse_board_size(args.board)

    print("=" * 60)
    print("  Teknofest IKA 2026 - Kamera Kalibrasyonu")
    print("=" * 60)
    print(f"  Dama tahtası   : {board_size[0]}x{board_size[1]} iç köşe")
    print(f"  Kare boyutu    : {args.square * 1000:.1f} mm ({args.square} m)")
    print(f"  Çıktı dosyası  : {args.output}")
    print("=" * 60)
    print()

    # Kalibrasyon yap
    if args.images:
        result = calibrate_from_images(
            args.images, board_size, args.square, show_corners=args.show
        )
    else:
        result = calibrate_from_camera(
            args.camera,
            board_size,
            args.square,
            num_captures=args.num_captures,
            save_images=args.save_images,
        )

    # Sonuçları yazdır
    print_results(result)

    # Dosyalara kaydet
    output_dir = os.path.dirname(args.output) or "."
    os.makedirs(output_dir, exist_ok=True)

    save_ros2_camera_info(result, args.output, camera_name=args.camera_name)

    npz_path = os.path.splitext(args.output)[0] + ".npz"
    save_calibration_npz(result, npz_path)

    print(f"\n[BİLGİ] Kalibrasyon tamamlandı!")
    print(f"  ROS 2 YAML : {args.output}")
    print(f"  NumPy NPZ  : {npz_path}")


if __name__ == "__main__":
    main()
