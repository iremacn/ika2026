#!/usr/bin/env python3
"""cone_lidar_marker — LIDAR konum + YOLO sinif fuzyonu ile koni isaretleyici.

Neden (gercek-arac dayanikligi):
  Monokuler kamera projeksiyonu (yolo_detector _ground_project) koni konumunu
  duz-zemin + yatay-kamera + KALIBRE intrinsic varsayimiyla kestirir. Gercek
  aracta bunlar kirilir (kalibrasyon yapilmadi; hizlanma/frende kamera pitch'i;
  cakil/egim). Sonuc: disk yanlis yere duser.

  Bu dugum konumu OLCEN sensorden (LIDAR) alir: 2B yatay tarama, kalibrasyonsuz,
  pitch/zemine dayanikli dogru MESAFE verir. YOLO yalniz SINIF/BEARING kapisi
  yapar ('bu yondeki LIDAR donusu gercekten koni mi'). Boylece:
     konum  <- LIDAR (cm dogruluk)
     sinif  <- YOLO  (koni vs duvar/tabela)
     footprint <- bilinen taban yaricapi (koninin ince ucunun ALTINDAKI tabani
                  kapatir; §6.7 'kalin taraftan kacinma').

Akis:
  /detections (YOLO) -> koni bbox merkez pikseli -> bearing (camera_info fx,cx)
  /scan (LIDAR)      -> her taze koni bearing'i icin pencere ici EN YAKIN donus
                        grubu (duvar arka planini dislar) -> koni (x,y)
  -> taban yaricapli disk x dusey kolon -> PointCloud2 /perception/cone_cloud
     (Nav2 costmap yolo_obstacle_layer ikinci gozlem kaynagi).

Kayar engel korumasi: kayar_engel_stage (6) etabinda BASTIRILIR (kutu koni
degildir; sliding box'a yanlislikla disk basmayi onler). moving_obstacle_tracker
LIDAR kanalina HIC dokunulmaz — bu ayri, salt-okunur bir tuketicidir.
"""

import math
import struct

import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan, PointCloud2, PointField, CameraInfo
from std_msgs.msg import Header, Int32

try:
    from vision_msgs.msg import Detection2DArray
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False

# YOLO koni sinif adlari (yolo_detector _normalize_class_name kanonu 'cone';
# ham 'duba' de kabul edilir — dayaniklilik).
_CONE_CLASSES = frozenset({"cone", "duba"})


def _wrap_vec(arr):
    """Aci(lar)i [-pi, pi] araligina sar (skaler veya numpy dizisi)."""
    return (arr + math.pi) % (2.0 * math.pi) - math.pi


def _make_disc_offsets(radius, step):
    """Yaricap icinde yatay (x, y) grid ofsetleri — koni taban diski."""
    if radius <= 0.0 or step <= 0.0:
        return [(0.0, 0.0)]
    n = int(radius / step)
    r2 = radius * radius
    offs = [
        (i * step, j * step)
        for i in range(-n, n + 1)
        for j in range(-n, n + 1)
        if (i * step) ** 2 + (j * step) ** 2 <= r2
    ]
    return offs or [(0.0, 0.0)]


def _make_z_levels(depth, step):
    """Tarama duzleminden (0) asagi zemine dogru dusey seviyeler (kolon).

    LIDAR koniyi tarama duzleminde (z=0, lidar_link) gorur; kolon oradan
    zemine (~ -lidar yuksekligi) iner. Costmap 2B'ye indirir; kolon costmap
    yukseklik-bandini ve hafif pitch'i guvene alir.
    """
    if depth <= 0.0 or step <= 0.0:
        return [0.0]
    n = int(depth / step)
    return [round(-k * step, 3) for k in range(n + 1)]


class ConeLidarMarker(Node):
    def __init__(self):
        super().__init__("cone_lidar_marker")

        self.declare_parameter("scan_topic", "/scan")
        self.declare_parameter("detections_topic", "/detections")
        self.declare_parameter("camera_info_topic", "/camera/front/camera_info")
        self.declare_parameter("cloud_topic", "/perception/cone_cloud")
        self.declare_parameter("frame_id", "lidar_link")
        self.declare_parameter("min_range_m", 0.3)
        self.declare_parameter("max_range_m", 8.0)
        # YOLO bearing penceresi: koninin acisal genisligi + extrinsic pay.
        self.declare_parameter("bearing_window_rad", 0.10)   # ~5.7 deg
        # Pencere ici EN YAKIN donus grubu: koniyi arka plan duvarindan ayirir.
        self.declare_parameter("near_group_m", 0.40)
        # Kamera-LIDAR yaw extrinsic'i (montaj); sim'de ~0. Gercekte kaba
        # olcum yeter (pencere toleransi yutar).
        self.declare_parameter("camera_yaw_offset_rad", 0.0)
        # YOLO koni bearing tazelik penceresi. CPU'da YOLO ~1 Hz olabilir;
        # 0.5 s cok kisaydi -> bearing frame'ler arasi bayatlayip cone_cloud
        # kesikli yayinlaniyor, costmap koni isareti TITRIYOR (arac koni onunde
        # duraksiyordu). 2.0 s: bearing frame'ler arasi taze kalir, cone_cloud
        # her scan'de (10 Hz) surekli yayinlanir -> kararli isaret. Gercek
        # aracta (30+ FPS) anlik YOLO dusmesine tolerans; bearing yoksa zaten
        # LIDAR donusu de olmaz, sahte isaret uretmez.
        self.declare_parameter("detection_timeout_s", 2.0)
        # Taban diski + dusey kolon.
        self.declare_parameter("cone_base_radius_m", 0.20)
        self.declare_parameter("cone_disc_step_m", 0.05)
        self.declare_parameter("lidar_ground_height_m", 0.635)  # kolon derinligi
        self.declare_parameter("cone_z_step_m", 0.20)
        # Kayar engel korumasi: bu etapta koni isaretleme BASTIRILIR.
        self.declare_parameter("kayar_engel_stage", 6)
        self.declare_parameter("stage_topic", "/fsm/current_stage")

        self.scan_topic = self.get_parameter("scan_topic").value
        self.min_range = float(self.get_parameter("min_range_m").value)
        self.max_range = float(self.get_parameter("max_range_m").value)
        self.bearing_window = float(
            self.get_parameter("bearing_window_rad").value)
        self.near_group = float(self.get_parameter("near_group_m").value)
        self.cam_yaw_offset = float(
            self.get_parameter("camera_yaw_offset_rad").value)
        self.det_timeout = float(self.get_parameter("detection_timeout_s").value)
        self.frame_id = self.get_parameter("frame_id").value
        self.cloud_topic = self.get_parameter("cloud_topic").value
        self.kayar_engel_stage = int(
            self.get_parameter("kayar_engel_stage").value)

        self._disc = _make_disc_offsets(
            float(self.get_parameter("cone_base_radius_m").value),
            float(self.get_parameter("cone_disc_step_m").value))
        self._z_levels = _make_z_levels(
            float(self.get_parameter("lidar_ground_height_m").value),
            float(self.get_parameter("cone_z_step_m").value))

        # camera_info gelene kadar bearing hesaplanamaz.
        self._cam_fx = None
        self._cam_cx = None
        # Son goruen koni bearing'leri: [(bearing_rad, stamp_s), ...]
        self._cone_bearings = []
        self.current_stage = None

        self.cloud_pub = self.create_publisher(PointCloud2, self.cloud_topic, 5)
        self.create_subscription(
            LaserScan, self.scan_topic, self.on_scan, qos_profile_sensor_data)
        self.create_subscription(
            CameraInfo, self.get_parameter("camera_info_topic").value,
            self._caminfo_cb, 10)
        self.create_subscription(
            Int32, self.get_parameter("stage_topic").value, self._stage_cb, 10)
        if _HAS_VISION_MSGS:
            self.create_subscription(
                Detection2DArray,
                self.get_parameter("detections_topic").value,
                self._detections_cb, 10)
        else:
            self.get_logger().warn(
                "vision_msgs yok — YOLO koni kapisi devre disi, dugum bosta "
                "kalir (LIDAR tek basina koni/duvar ayirt edemez).")

        self.get_logger().info(
            f"cone_lidar_marker hazir | scan={self.scan_topic} -> "
            f"{self.cloud_topic} | disk={len(self._disc)}n x "
            f"{len(self._z_levels)} seviye | bearing pencere="
            f"{math.degrees(self.bearing_window):.1f} deg")

    # ------------------------------------------------------------------ #
    def _caminfo_cb(self, msg: CameraInfo):
        if len(msg.k) >= 9 and msg.k[0] > 0.0:
            first = self._cam_fx is None
            self._cam_fx = float(msg.k[0])
            self._cam_cx = float(msg.k[2])
            if first:
                self.get_logger().info(
                    f"camera_info alindi: fx={self._cam_fx:.1f} "
                    f"cx={self._cam_cx:.1f} -> koni bearing kapisi AKTIF")

    def _stage_cb(self, msg: Int32):
        self.current_stage = int(msg.data)

    def _detections_cb(self, msg):
        """YOLO koni tespitlerini bearing listesine cevir (piksel -> aci)."""
        if self._cam_fx is None:
            return
        stamp = self.get_clock().now().nanoseconds * 1e-9
        for det in msg.detections:
            cls = None
            for res in det.results:
                cls = res.hypothesis.class_id
                break
            if cls not in _CONE_CLASSES:
                continue
            u = float(det.bbox.center.position.x)
            # Optik saga (+); base/lidar frame'inde sag = negatif bearing.
            bearing = self.cam_yaw_offset - math.atan2(
                u - self._cam_cx, self._cam_fx)
            self._cone_bearings.append((bearing, stamp))

    def _fresh_bearings(self, now_s):
        self._cone_bearings = [
            (b, t) for (b, t) in self._cone_bearings
            if now_s - t <= self.det_timeout]
        return [b for (b, _) in self._cone_bearings]

    # ------------------------------------------------------------------ #
    def on_scan(self, msg: LaserScan):
        # Kayar engel etabinda koni isaretleme BASTIRILIR (kutu koni degil).
        if (self.current_stage is not None
                and self.current_stage == self.kayar_engel_stage):
            return
        now_s = self.get_clock().now().nanoseconds * 1e-9
        bearings = self._fresh_bearings(now_s)
        if not bearings:
            return

        ranges = np.asarray(msg.ranges, dtype=np.float32)
        angles = msg.angle_min + np.arange(len(ranges)) * msg.angle_increment
        valid = (
            np.isfinite(ranges)
            & (ranges >= self.min_range)
            & (ranges <= self.max_range))
        if not np.any(valid):
            return
        r = ranges[valid]
        a = angles[valid]

        points = []      # (x, y) koni merkezleri (lidar_link)
        for beta in bearings:
            drel = np.abs(_wrap_vec(a - beta))
            in_win = drel <= self.bearing_window
            if not np.any(in_win):
                continue          # LIDAR bu yonde koniyi gormedi -> atla
            rw = r[in_win]
            aw = a[in_win]
            # Pencere ici EN YAKIN donus grubu (arka plan duvarini disla).
            rmin = float(rw.min())
            near = rw <= rmin + self.near_group
            rn = rw[near]
            an = aw[near]
            cx = float(np.mean(rn * np.cos(an)))
            cy = float(np.mean(rn * np.sin(an)))
            points.append((cx, cy))

        if not points:
            return
        self.cloud_pub.publish(self._make_cloud(points, msg.header.stamp))

    def _make_cloud(self, centers, stamp):
        pts = []
        for cx, cy in centers:
            for ddx, ddy in self._disc:
                for zc in self._z_levels:
                    pts.append((cx + ddx, cy + ddy, zc))

        msg = PointCloud2()
        msg.header = Header()
        msg.header.stamp = stamp
        msg.header.frame_id = self.frame_id
        msg.height = 1
        msg.width = len(pts)
        msg.fields = [
            PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
            PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
            PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
        ]
        msg.is_bigendian = False
        msg.point_step = 12
        msg.row_step = msg.point_step * len(pts)
        msg.is_dense = True
        buf = bytearray()
        for x, y, z in pts:
            buf += struct.pack("fff", x, y, z)
        msg.data = bytes(buf)
        return msg


def main(args=None):
    rclpy.init(args=args)
    node = ConeLidarMarker()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
