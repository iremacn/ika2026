#!/usr/bin/env python3
"""
LiDAR-Kamera Dış (Extrinsic) Kalibrasyon Betiği
=================================================
Teknofest IKA 2026 - İnsansız Kara Aracı

Bu betik, LiDAR ve kamera arasındaki dönüşümü (extrinsic calibration)
hesaplar. İki yöntem desteklenir:
  1. Manuel eşleme: Kullanıcı, görüntü ve nokta bulutunda karşılık gelen
     noktaları seçer.
  2. ArUco marker tespiti: Otomatik olarak ArUco marker'ları tespit eder
     ve eşleme yapar.

Çıktılar:
  - lidar_camera_extrinsic.yaml : TF2 static transform parametreleri
  - Konsol çıktısı: ROS 2 static_transform_publisher komutu

Kullanım:
  # Manuel eşleme ile kalibrasyon
  python3 calibrate_lidar_camera.py --mode manual \\
      --image image.png --pointcloud cloud.pcd \\
      --camera-info camera_info.yaml

  # ArUco marker ile kalibrasyon
  python3 calibrate_lidar_camera.py --mode aruco \\
      --image image.png --pointcloud cloud.pcd \\
      --camera-info camera_info.yaml --marker-size 0.15

  # Doğrulama (mevcut kalibrasyonu test et)
  python3 calibrate_lidar_camera.py --verify \\
      --image image.png --pointcloud cloud.pcd \\
      --camera-info camera_info.yaml --extrinsic lidar_camera_extrinsic.yaml

Gereksinimler:
  pip install opencv-python numpy pyyaml open3d opencv-contrib-python
"""

import argparse
import math
import os
import sys
from typing import List, Optional, Tuple

import cv2
import numpy as np

try:
    import yaml
except ImportError:
    print("[HATA] PyYAML kurulu değil: pip install pyyaml")
    sys.exit(1)


# --- Yardımcı Fonksiyonlar ---


def load_camera_info(yaml_path: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    ROS 2 camera_info YAML dosyasından kamera matrisini ve distorsiyon
    katsayılarını oku.
    """
    with open(yaml_path, "r") as f:
        data = yaml.safe_load(f)

    K = np.array(data["camera_matrix"]["data"]).reshape(3, 3)
    D = np.array(data["distortion_coefficients"]["data"])

    return K, D


def load_point_cloud(pcd_path: str) -> np.ndarray:
    """
    Nokta bulutunu yükle. PCD, PLY ve NumPy formatlarını destekler.
    Yoğunluk (intensity) bilgisi varsa ayrıca döndürür.
    """
    ext = os.path.splitext(pcd_path)[1].lower()

    if ext in [".npy", ".npz"]:
        # NumPy formatı
        data = np.load(pcd_path)
        if ext == ".npz":
            # İlk anahtarı al
            key = list(data.keys())[0]
            points = data[key]
        else:
            points = data
        return points[:, :3] if points.shape[1] >= 3 else points

    try:
        import open3d as o3d
    except ImportError:
        print("[HATA] open3d kurulu değil: pip install open3d")
        sys.exit(1)

    if ext in [".pcd", ".ply"]:
        pcd = o3d.io.read_point_cloud(pcd_path)
        return np.asarray(pcd.points)
    elif ext == ".bin":
        # KITTI formatı (float32, x y z intensity)
        points = np.fromfile(pcd_path, dtype=np.float32).reshape(-1, 4)
        return points[:, :3]
    else:
        print(f"[HATA] Desteklenmeyen nokta bulutu formatı: {ext}")
        sys.exit(1)


def rotation_matrix_to_euler(R: np.ndarray) -> Tuple[float, float, float]:
    """
    3x3 rotasyon matrisinden Euler açılarını (roll, pitch, yaw) hesapla.
    Konvansiyon: XYZ (dış eksen sırası)
    """
    sy = math.sqrt(R[0, 0] ** 2 + R[1, 0] ** 2)

    singular = sy < 1e-6

    if not singular:
        roll = math.atan2(R[2, 1], R[2, 2])
        pitch = math.atan2(-R[2, 0], sy)
        yaw = math.atan2(R[1, 0], R[0, 0])
    else:
        roll = math.atan2(-R[1, 2], R[1, 1])
        pitch = math.atan2(-R[2, 0], sy)
        yaw = 0

    return roll, pitch, yaw


def euler_to_quaternion(
    roll: float, pitch: float, yaw: float
) -> Tuple[float, float, float, float]:
    """Euler açılarından quaternion'a dönüştür (x, y, z, w)."""
    cr = math.cos(roll / 2)
    sr = math.sin(roll / 2)
    cp = math.cos(pitch / 2)
    sp = math.sin(pitch / 2)
    cy = math.cos(yaw / 2)
    sy = math.sin(yaw / 2)

    qx = sr * cp * cy - cr * sp * sy
    qy = cr * sp * cy + sr * cp * sy
    qz = cr * cp * sy - sr * sp * cy
    qw = cr * cp * cy + sr * sp * sy

    return qx, qy, qz, qw


# --- Manuel Kalibrasyon ---


class ManualCalibrator:
    """
    Manuel nokta eşleme ile LiDAR-kamera kalibrasyonu.

    Kullanıcı, görüntüde ve nokta bulutu projeksiyon görüntüsünde
    karşılık gelen noktaları seçer. En az 6 nokta çifti gereklidir.
    """

    def __init__(self, image: np.ndarray, points_3d: np.ndarray, K: np.ndarray, D: np.ndarray):
        self.image = image.copy()
        self.points_3d = points_3d
        self.K = K
        self.D = D

        self.image_points: List[Tuple[int, int]] = []
        self.world_points: List[np.ndarray] = []

        # BEV (kuş bakışı) görüntüsü parametreleri
        self.bev_scale = 50  # piksel/metre
        self.bev_offset_x = 400  # BEV görüntü merkez ofseti
        self.bev_offset_y = 600

    def _create_bev_image(self) -> np.ndarray:
        """Nokta bulutundan kuş bakışı görüntüsü oluştur."""
        bev = np.zeros((800, 800, 3), dtype=np.uint8)

        for pt in self.points_3d:
            x, y, z = pt
            # Sadece makul aralıktaki noktaları göster
            if abs(x) < 8 and 0 < y < 12 and -2 < z < 3:
                px = int(x * self.bev_scale + self.bev_offset_x)
                py = int(-y * self.bev_scale + self.bev_offset_y)
                if 0 <= px < 800 and 0 <= py < 800:
                    # Yüksekliğe göre renk ver
                    color_val = int(np.clip((z + 2) * 50, 0, 255))
                    bev[py, px] = (color_val, 255 - color_val, 128)

        return bev

    def _on_image_click(self, event, x, y, flags, param):
        """Görüntüde tıklama olayını işle."""
        if event == cv2.EVENT_LBUTTONDOWN:
            self.image_points.append((x, y))
            cv2.circle(self.image, (x, y), 5, (0, 0, 255), -1)
            cv2.putText(
                self.image,
                str(len(self.image_points)),
                (x + 10, y - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2,
            )
            cv2.imshow("Goruntu - Nokta Sec", self.image)
            print(f"  Görüntü noktası {len(self.image_points)}: ({x}, {y})")

    def _on_bev_click(self, event, x, y, flags, param):
        """BEV görüntüsünde tıklama olayını işle."""
        if event == cv2.EVENT_LBUTTONDOWN:
            # Piksel koordinatlarını dünya koordinatlarına çevir
            world_x = (x - self.bev_offset_x) / self.bev_scale
            world_y = -(y - self.bev_offset_y) / self.bev_scale

            # En yakın 3B noktayı bul
            dists = np.sqrt(
                (self.points_3d[:, 0] - world_x) ** 2
                + (self.points_3d[:, 1] - world_y) ** 2
            )
            nearest_idx = np.argmin(dists)
            nearest_pt = self.points_3d[nearest_idx]

            self.world_points.append(nearest_pt)

            bev = param
            cv2.circle(bev, (x, y), 5, (0, 255, 0), -1)
            cv2.putText(
                bev,
                str(len(self.world_points)),
                (x + 10, y - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2,
            )
            cv2.imshow("LiDAR BEV - Nokta Sec", bev)
            print(
                f"  3B nokta {len(self.world_points)}: "
                f"({nearest_pt[0]:.3f}, {nearest_pt[1]:.3f}, {nearest_pt[2]:.3f})"
            )

    def calibrate(self) -> Tuple[np.ndarray, np.ndarray]:
        """
        Manuel eşleme ile kalibrasyonu başlat.

        Returns:
            (rvec, tvec): Rotasyon ve öteleme vektörleri
        """
        print("\n[BİLGİ] Manuel kalibrasyon başlatıldı.")
        print("  1. Önce GÖRÜNTÜ penceresinde noktaları seçin (sol tık)")
        print("  2. Sonra LiDAR BEV penceresinde aynı noktaları seçin")
        print("  3. En az 6 eşleşme yapın")
        print("  4. 'Q' tuşuna basarak kalibrasyonu tamamlayın")
        print()

        bev = self._create_bev_image()

        cv2.namedWindow("Goruntu - Nokta Sec")
        cv2.namedWindow("LiDAR BEV - Nokta Sec")
        cv2.setMouseCallback("Goruntu - Nokta Sec", self._on_image_click)
        cv2.setMouseCallback("LiDAR BEV - Nokta Sec", self._on_bev_click, bev)

        cv2.imshow("Goruntu - Nokta Sec", self.image)
        cv2.imshow("LiDAR BEV - Nokta Sec", bev)

        while True:
            key = cv2.waitKey(100) & 0xFF
            if key == ord("q") or key == 27:
                break

        cv2.destroyAllWindows()

        # Eşleşme sayısını kontrol et
        n_pairs = min(len(self.image_points), len(self.world_points))
        if n_pairs < 4:
            print(f"[HATA] En az 4 eşleşme gerekli (mevcut: {n_pairs})")
            sys.exit(1)

        if n_pairs < 6:
            print(f"[UYARI] {n_pairs} eşleşme bulundu. 6+ eşleşme daha iyi sonuç verir.")

        # PnP ile dönüşümü hesapla
        obj_pts = np.array(self.world_points[:n_pairs], dtype=np.float64)
        img_pts = np.array(self.image_points[:n_pairs], dtype=np.float64).reshape(-1, 1, 2)

        success, rvec, tvec, inliers = cv2.solvePnPRansac(
            obj_pts, img_pts, self.K, self.D
        )

        if not success:
            print("[HATA] PnP çözümü başarısız oldu!")
            sys.exit(1)

        print(f"\n[BİLGİ] PnP çözümü bulundu (inlier: {len(inliers)}/{n_pairs})")

        return rvec, tvec


# --- ArUco Marker Kalibrasyonu ---


class ArucoCalibrator:
    """
    ArUco marker'lar kullanarak LiDAR-kamera kalibrasyonu.

    Bilinen boyuttaki ArUco marker'lar ortama yerleştirilir.
    Kamera görüntüsünde marker'lar tespit edilir, nokta bulutunda
    marker düzlemine uyan noktalar bulunur.
    """

    def __init__(
        self,
        image: np.ndarray,
        points_3d: np.ndarray,
        K: np.ndarray,
        D: np.ndarray,
        marker_size: float = 0.15,
        dictionary: int = cv2.aruco.DICT_4X4_50,
    ):
        self.image = image
        self.points_3d = points_3d
        self.K = K
        self.D = D
        self.marker_size = marker_size
        self.dictionary = cv2.aruco.getPredefinedDictionary(dictionary)
        self.detector_params = cv2.aruco.DetectorParameters()

    def detect_markers(self) -> Tuple[list, list, list]:
        """Görüntüde ArUco marker'ları tespit et."""
        gray = cv2.cvtColor(self.image, cv2.COLOR_BGR2GRAY)

        detector = cv2.aruco.ArucoDetector(self.dictionary, self.detector_params)
        corners, ids, rejected = detector.detectMarkers(gray)

        if ids is None or len(ids) == 0:
            print("[UYARI] Görüntüde ArUco marker bulunamadı!")
            return [], [], []

        print(f"[BİLGİ] {len(ids)} ArUco marker tespit edildi: {ids.flatten().tolist()}")

        return corners, ids, rejected

    def estimate_marker_poses(
        self, corners: list, ids: list
    ) -> Tuple[np.ndarray, np.ndarray]:
        """ArUco marker pozisyonlarını hesapla."""
        all_obj_pts = []
        all_img_pts = []

        # Her marker için 3B köşe noktaları
        half = self.marker_size / 2
        marker_corners_3d = np.array(
            [
                [-half, half, 0],
                [half, half, 0],
                [half, -half, 0],
                [-half, -half, 0],
            ],
            dtype=np.float64,
        )

        for i, marker_corners in enumerate(corners):
            # Marker köşeleri (2B)
            img_pts = marker_corners.reshape(4, 2)

            # SolvePnP ile marker pozunu hesapla
            success, rvec, tvec = cv2.solvePnP(
                marker_corners_3d,
                img_pts,
                self.K,
                self.D,
                flags=cv2.SOLVEPNP_IPPE_SQUARE,
            )

            if success:
                # Marker merkez noktasını 3B uzaya yansıt
                R, _ = cv2.Rodrigues(rvec)
                center_3d = tvec.flatten()

                all_obj_pts.append(center_3d)
                all_img_pts.append(np.mean(img_pts, axis=0))

                marker_id = ids[i][0] if ids[i].ndim > 0 else ids[i]
                print(
                    f"  Marker {marker_id}: konum=({center_3d[0]:.3f}, "
                    f"{center_3d[1]:.3f}, {center_3d[2]:.3f}) m"
                )

        return np.array(all_obj_pts), np.array(all_img_pts)

    def find_lidar_correspondences(
        self, marker_positions_cam: np.ndarray
    ) -> np.ndarray:
        """
        Kamera koordinatlarındaki marker pozisyonlarına karşılık gelen
        LiDAR noktalarını bul. Reflektans veya geometrik özellikler kullanır.
        """
        lidar_correspondences = []

        for cam_pos in marker_positions_cam:
            # Marker'ın kameraya göre konumu biliniyor. LiDAR nokta bulutunda
            # bu konuma yakın noktaları ara (basit yakınlık araması).
            # Not: Bu, kaba bir ilk tahmin sağlar. Daha iyi sonuç için
            # ICP ile iyileştirme yapılabilir.
            dists = np.linalg.norm(self.points_3d - cam_pos, axis=1)
            nearest_idx = np.argmin(dists)
            lidar_correspondences.append(self.points_3d[nearest_idx])

        return np.array(lidar_correspondences)

    def calibrate(self) -> Tuple[np.ndarray, np.ndarray]:
        """
        ArUco marker'lar ile kalibrasyonu gerçekleştir.

        Returns:
            (rvec, tvec): LiDAR -> Kamera dönüşüm vektörleri
        """
        print("\n[BİLGİ] ArUco marker kalibrasyonu başlatıldı.")
        print(f"  Marker boyutu: {self.marker_size * 100:.1f} cm")

        corners, ids, _ = self.detect_markers()

        if len(corners) < 3:
            print("[HATA] En az 3 marker gerekli! Daha fazla marker yerleştirin.")
            sys.exit(1)

        # Marker pozisyonlarını hesapla (kamera koordinatlarında)
        marker_positions_cam, marker_pixels = self.estimate_marker_poses(corners, ids)

        # LiDAR'da karşılık gelen noktaları bul
        print("\n[BİLGİ] LiDAR eşleşmeleri aranıyor...")
        lidar_points = self.find_lidar_correspondences(marker_positions_cam)

        # Rigid body dönüşümünü hesapla (SVD yöntemi)
        # LiDAR -> Kamera dönüşümü
        centroid_lidar = np.mean(lidar_points, axis=0)
        centroid_cam = np.mean(marker_positions_cam, axis=0)

        H = (lidar_points - centroid_lidar).T @ (marker_positions_cam - centroid_cam)
        U, S, Vt = np.linalg.svd(H)

        R = Vt.T @ U.T

        # Yansıma kontrolü (determinant -1 ise düzelt)
        if np.linalg.det(R) < 0:
            Vt[-1, :] *= -1
            R = Vt.T @ U.T

        t = centroid_cam - R @ centroid_lidar

        rvec, _ = cv2.Rodrigues(R)
        tvec = t.reshape(3, 1)

        # Hata hesapla
        transformed = (R @ lidar_points.T).T + t
        errors = np.linalg.norm(transformed - marker_positions_cam, axis=1)
        print(f"\n[BİLGİ] Ortalama dönüşüm hatası: {np.mean(errors):.4f} m")
        print(f"  Maksimum hata: {np.max(errors):.4f} m")

        return rvec, tvec


# --- Kaydetme ve Çıktı ---


def save_extrinsic_yaml(
    rvec: np.ndarray,
    tvec: np.ndarray,
    output_path: str,
    parent_frame: str = "lidar_link",
    child_frame: str = "camera_link",
):
    """
    Dış kalibrasyon sonuçlarını YAML dosyasına kaydet.
    TF2 static_transform_publisher formatında.
    """
    R, _ = cv2.Rodrigues(rvec)
    roll, pitch, yaw = rotation_matrix_to_euler(R)
    qx, qy, qz, qw = euler_to_quaternion(roll, pitch, yaw)
    tx, ty, tz = tvec.flatten()

    extrinsic_data = {
        "extrinsic_calibration": {
            "parent_frame": parent_frame,
            "child_frame": child_frame,
            "translation": {
                "x": float(tx),
                "y": float(ty),
                "z": float(tz),
            },
            "rotation_euler_rad": {
                "roll": float(roll),
                "pitch": float(pitch),
                "yaw": float(yaw),
            },
            "rotation_euler_deg": {
                "roll": float(math.degrees(roll)),
                "pitch": float(math.degrees(pitch)),
                "yaw": float(math.degrees(yaw)),
            },
            "rotation_quaternion": {
                "x": float(qx),
                "y": float(qy),
                "z": float(qz),
                "w": float(qw),
            },
            "rotation_matrix": R.tolist(),
            "translation_vector": tvec.flatten().tolist(),
        }
    }

    with open(output_path, "w") as f:
        yaml.dump(extrinsic_data, f, default_flow_style=False, sort_keys=False)

    print(f"[BİLGİ] Dış kalibrasyon kaydedildi: {output_path}")


def print_results(rvec: np.ndarray, tvec: np.ndarray, parent: str, child: str):
    """Kalibrasyon sonuçlarını yazdır."""
    R, _ = cv2.Rodrigues(rvec)
    roll, pitch, yaw = rotation_matrix_to_euler(R)
    qx, qy, qz, qw = euler_to_quaternion(roll, pitch, yaw)
    tx, ty, tz = tvec.flatten()

    print("\n" + "=" * 65)
    print("  LiDAR-KAMERA DIŞ KALİBRASYON SONUÇLARI")
    print("=" * 65)
    print(f"\n  Dönüşüm: {parent} -> {child}")
    print(f"\n  Öteleme (translation):")
    print(f"    x: {tx:.6f} m")
    print(f"    y: {ty:.6f} m")
    print(f"    z: {tz:.6f} m")
    print(f"\n  Euler Açıları (radyan):")
    print(f"    roll  : {roll:.6f}")
    print(f"    pitch : {pitch:.6f}")
    print(f"    yaw   : {yaw:.6f}")
    print(f"\n  Euler Açıları (derece):")
    print(f"    roll  : {math.degrees(roll):.4f}°")
    print(f"    pitch : {math.degrees(pitch):.4f}°")
    print(f"    yaw   : {math.degrees(yaw):.4f}°")
    print(f"\n  Quaternion (x, y, z, w):")
    print(f"    ({qx:.6f}, {qy:.6f}, {qz:.6f}, {qw:.6f})")

    # ROS 2 static_transform_publisher komutu
    print(f"\n  ROS 2 Static Transform Publisher komutu:")
    print(f"  ros2 run tf2_ros static_transform_publisher \\")
    print(f"    --x {tx:.6f} --y {ty:.6f} --z {tz:.6f} \\")
    print(f"    --roll {roll:.6f} --pitch {pitch:.6f} --yaw {yaw:.6f} \\")
    print(f"    --frame-id {parent} --child-frame-id {child}")

    # Launch dosyası için
    print(f"\n  ROS 2 Launch dosyası için (Python):")
    print(f"  Node(")
    print(f"      package='tf2_ros',")
    print(f"      executable='static_transform_publisher',")
    print(f"      arguments=[")
    print(f"          '--x', '{tx:.6f}', '--y', '{ty:.6f}', '--z', '{tz:.6f}',")
    print(f"          '--roll', '{roll:.6f}', '--pitch', '{pitch:.6f}', '--yaw', '{yaw:.6f}',")
    print(f"          '--frame-id', '{parent}', '--child-frame-id', '{child}'")
    print(f"      ]")
    print(f"  )")
    print("=" * 65)


def verify_calibration(
    image: np.ndarray,
    points_3d: np.ndarray,
    K: np.ndarray,
    D: np.ndarray,
    extrinsic_path: str,
):
    """Mevcut kalibrasyonu görselleştirerek doğrula."""
    with open(extrinsic_path, "r") as f:
        data = yaml.safe_load(f)

    cal = data["extrinsic_calibration"]
    R = np.array(cal["rotation_matrix"])
    t = np.array(cal["translation_vector"])

    # LiDAR noktalarını kamera koordinatlarına dönüştür
    cam_pts = (R @ points_3d.T).T + t

    # Kamera önündeki noktaları filtrele (z > 0)
    mask = cam_pts[:, 2] > 0.1
    cam_pts = cam_pts[mask]

    # Görüntüye yansıt
    fx, fy = K[0, 0], K[1, 1]
    cx, cy = K[0, 2], K[1, 2]

    vis = image.copy()
    h, w = vis.shape[:2]

    for pt in cam_pts:
        u = int(fx * pt[0] / pt[2] + cx)
        v = int(fy * pt[1] / pt[2] + cy)

        if 0 <= u < w and 0 <= v < h:
            # Derinliğe göre renk (yakın=kırmızı, uzak=mavi)
            depth = pt[2]
            max_depth = 30.0
            ratio = min(depth / max_depth, 1.0)
            color = (int(255 * (1 - ratio)), 0, int(255 * ratio))
            cv2.circle(vis, (u, v), 2, color, -1)

    cv2.imshow("LiDAR-Kamera Dogrulama (Q ile kapat)", vis)
    print("[BİLGİ] Doğrulama görüntüsü gösteriliyor. 'Q' ile kapatın.")
    while True:
        if cv2.waitKey(100) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(
        description="LiDAR-Kamera Dış (Extrinsic) Kalibrasyon - Teknofest IKA 2026",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Örnekler:
  # Manuel eşleme
  %(prog)s --mode manual --image img.png --pointcloud cloud.pcd --camera-info cam.yaml

  # ArUco marker
  %(prog)s --mode aruco --image img.png --pointcloud cloud.pcd --camera-info cam.yaml --marker-size 0.15

  # Doğrulama
  %(prog)s --verify --image img.png --pointcloud cloud.pcd --camera-info cam.yaml --extrinsic calib.yaml

Notlar:
  - Manuel modda en az 6 nokta eşleşmesi önerilir
  - ArUco modda en az 3 marker gereklidir
  - Marker boyutu metre cinsinden verilmelidir
        """,
    )

    parser.add_argument(
        "--mode",
        choices=["manual", "aruco"],
        default="manual",
        help="Kalibrasyon yöntemi (varsayılan: manual)",
    )
    parser.add_argument(
        "--image",
        type=str,
        required=True,
        help="Kamera görüntüsü dosya yolu",
    )
    parser.add_argument(
        "--pointcloud",
        type=str,
        required=True,
        help="Nokta bulutu dosya yolu (.pcd, .ply, .bin, .npy)",
    )
    parser.add_argument(
        "--camera-info",
        type=str,
        required=True,
        help="ROS 2 camera_info YAML dosyası",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="lidar_camera_extrinsic.yaml",
        help="Çıktı YAML dosyası (varsayılan: lidar_camera_extrinsic.yaml)",
    )
    parser.add_argument(
        "--parent-frame",
        type=str,
        default="lidar_link",
        help="TF2 üst frame (varsayılan: lidar_link)",
    )
    parser.add_argument(
        "--child-frame",
        type=str,
        default="camera_link",
        help="TF2 alt frame (varsayılan: camera_link)",
    )
    parser.add_argument(
        "--marker-size",
        type=float,
        default=0.15,
        help="ArUco marker kenar uzunluğu (metre, varsayılan: 0.15)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Mevcut kalibrasyonu doğrula (--extrinsic ile kullanın)",
    )
    parser.add_argument(
        "--extrinsic",
        type=str,
        help="Doğrulama için mevcut dış kalibrasyon YAML dosyası",
    )

    args = parser.parse_args()

    # Dosya kontrolü
    if not os.path.exists(args.image):
        print(f"[HATA] Görüntü dosyası bulunamadı: {args.image}")
        sys.exit(1)
    if not os.path.exists(args.pointcloud):
        print(f"[HATA] Nokta bulutu dosyası bulunamadı: {args.pointcloud}")
        sys.exit(1)
    if not os.path.exists(args.camera_info):
        print(f"[HATA] Kamera bilgi dosyası bulunamadı: {args.camera_info}")
        sys.exit(1)

    print("=" * 65)
    print("  Teknofest IKA 2026 - LiDAR-Kamera Dış Kalibrasyon")
    print("=" * 65)

    # Verileri yükle
    print("\n[BİLGİ] Veriler yükleniyor...")
    image = cv2.imread(args.image)
    points_3d = load_point_cloud(args.pointcloud)
    K, D = load_camera_info(args.camera_info)

    print(f"  Görüntü boyutu : {image.shape[1]}x{image.shape[0]}")
    print(f"  Nokta sayısı   : {len(points_3d)}")

    # Doğrulama modu
    if args.verify:
        if not args.extrinsic or not os.path.exists(args.extrinsic):
            print("[HATA] --verify için --extrinsic dosyası gerekli!")
            sys.exit(1)
        verify_calibration(image, points_3d, K, D, args.extrinsic)
        return

    # Kalibrasyon
    if args.mode == "manual":
        calibrator = ManualCalibrator(image, points_3d, K, D)
    else:
        calibrator = ArucoCalibrator(
            image, points_3d, K, D, marker_size=args.marker_size
        )

    rvec, tvec = calibrator.calibrate()

    # Sonuçları yazdır ve kaydet
    print_results(rvec, tvec, args.parent_frame, args.child_frame)
    save_extrinsic_yaml(
        rvec, tvec, args.output, args.parent_frame, args.child_frame
    )

    print(f"\n[BİLGİ] Kalibrasyon tamamlandı!")
    print(f"  Çıktı dosyası: {args.output}")
    print(f"\n  Doğrulamak için:")
    print(
        f"  python3 {sys.argv[0]} --verify --image {args.image} "
        f"--pointcloud {args.pointcloud} --camera-info {args.camera_info} "
        f"--extrinsic {args.output}"
    )


if __name__ == "__main__":
    main()
