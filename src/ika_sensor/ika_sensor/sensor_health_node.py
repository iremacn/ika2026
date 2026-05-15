"""
Sensör sağlığı izleme node'u.

Tüm sensör topic'lerini dinler ve her birinin frekansını izler.
Herhangi bir sensör beklenen frekanstan düşerse uyarı verir.
/diagnostics topic'ine durum yayınlar.
"""

import rclpy
from rclpy.node import Node
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from sensor_msgs.msg import LaserScan, Image, Imu, NavSatFix
from nav_msgs.msg import Odometry
from std_msgs.msg import Header, Bool, String

try:
    from ika_msgs.msg import SystemStatus
    _HAS_SYSTEM_STATUS = True
except ImportError:
    _HAS_SYSTEM_STATUS = False

import time


class SensorHealthNode(Node):
    """Sensör frekans ve sağlık izleme."""

    def __init__(self):
        super().__init__("sensor_health")

        # Beklenen frekanslar (Hz) ve tolerans
        self.sensors = {
            "lidar": {
                "topic": "/scan",
                "msg_type": LaserScan,
                "expected_hz": 10.0,
                "min_hz": 5.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
            "camera_front": {
                "topic": "/camera/front/image_raw",
                "msg_type": Image,
                "expected_hz": 30.0,
                "min_hz": 10.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
            "camera_aim": {
                "topic": "/camera/aim/image_raw",
                "msg_type": Image,
                "expected_hz": 30.0,
                "min_hz": 10.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
            "camera_rear": {
                "topic": "/camera/rear/image_raw",
                "msg_type": Image,
                "expected_hz": 30.0,
                "min_hz": 10.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
            "imu": {
                "topic": "/imu/data",
                "msg_type": Imu,
                "expected_hz": 100.0,
                "min_hz": 50.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
            "gps": {
                "topic": "/gps/fix",
                "msg_type": NavSatFix,
                "expected_hz": 10.0,
                "min_hz": 1.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
            "odom": {
                "topic": "/odom",
                "msg_type": Odometry,
                "expected_hz": 50.0,
                "min_hz": 20.0,
                "last_time": None,
                "count": 0,
                "ok": False,
            },
        }

        # Subscriber'lar
        for name, cfg in self.sensors.items():
            self.create_subscription(
                cfg["msg_type"],
                cfg["topic"],
                lambda msg, n=name: self._sensor_cb(n),
                10,
            )

        # Diagnostics publisher
        self.diag_pub = self.create_publisher(DiagnosticArray, "/diagnostics", 10)
        # Otonom mod disable sinyali (EKF divergence durumunda)
        self.autonomy_pub = self.create_publisher(Bool, "/autonomy_enable", 10)
        # Konsolide sistem durumu (Foxglove/GCS dashboard icin)
        if _HAS_SYSTEM_STATUS:
            self.status_pub = self.create_publisher(
                SystemStatus, "/system_status", 10)
        else:
            self.status_pub = None
            self.get_logger().warn(
                "ika_msgs SystemStatus bulunamadi - /system_status yayini atlandi")

        # FSM state izle (SystemStatus.fsm_state alani icin)
        self.last_fsm_state = ""
        self.create_subscription(
            String, "/fsm/state", self._fsm_state_cb, 10)
        # Acil durdurma izle
        self.emergency_active = False
        self.create_subscription(
            Bool, "/emergency_stop", self._emergency_cb, 10)

        # EKF kovaryans izleme
        self.declare_parameter("ekf_pose_cov_threshold", 1.0)  # m^2
        self.declare_parameter("ekf_yaw_cov_threshold", 0.5)   # rad^2
        self.ekf_pose_thresh = self.get_parameter(
            "ekf_pose_cov_threshold").value
        self.ekf_yaw_thresh = self.get_parameter(
            "ekf_yaw_cov_threshold").value
        self.ekf_diverged = False
        self.last_ekf_pose_cov = 0.0
        self.last_ekf_yaw_cov = 0.0
        self.create_subscription(
            Odometry, "/odometry/filtered", self._ekf_cb, 10)

        # 1 Hz check timer
        self.check_interval = 1.0
        self.create_timer(self.check_interval, self._check_health)

        self.get_logger().info("Sensor health monitor started.")

    def _ekf_cb(self, msg: Odometry):
        """EKF kovaryans izle - divergence durumunda otonom mod disable."""
        # 6x6 kovaryans matrisi: [x, y, z, roll, pitch, yaw]
        cov = msg.pose.covariance
        self.last_ekf_pose_cov = max(cov[0], cov[7])  # x, y diyagonali
        self.last_ekf_yaw_cov = cov[35]               # yaw diyagonali

        diverged = (self.last_ekf_pose_cov > self.ekf_pose_thresh
                    or self.last_ekf_yaw_cov > self.ekf_yaw_thresh)

        if diverged != self.ekf_diverged:
            self.ekf_diverged = diverged
            msg = Bool()
            msg.data = not diverged
            self.autonomy_pub.publish(msg)
            if diverged:
                self.get_logger().warn(
                    f"EKF DIVERGENCE: pose_cov={self.last_ekf_pose_cov:.3f}, "
                    f"yaw_cov={self.last_ekf_yaw_cov:.3f} - otonom DISABLE")
            else:
                self.get_logger().info("EKF kovaryans normal - otonom ENABLE")

    def _sensor_cb(self, sensor_name: str):
        """Sensör mesajı alındığında sayacı artır."""
        sensor = self.sensors[sensor_name]
        sensor["count"] += 1
        sensor["last_time"] = time.monotonic()

    def _check_health(self):
        """Her saniye sensör frekanslarını kontrol et."""
        now = time.monotonic()
        diag_msg = DiagnosticArray()
        diag_msg.header = Header()
        diag_msg.header.stamp = self.get_clock().now().to_msg()

        all_ok = True

        for name, cfg in self.sensors.items():
            hz = cfg["count"] / self.check_interval
            cfg["count"] = 0  # reset

            status = DiagnosticStatus()
            status.name = f"ika_sensor/{name}"
            status.hardware_id = name

            status.values = [
                KeyValue(key="frequency_hz", value=f"{hz:.1f}"),
                KeyValue(key="expected_hz", value=f"{cfg['expected_hz']:.1f}"),
                KeyValue(key="min_hz", value=f"{cfg['min_hz']:.1f}"),
                KeyValue(key="topic", value=cfg["topic"]),
            ]

            if hz >= cfg["min_hz"]:
                status.level = DiagnosticStatus.OK
                status.message = f"OK ({hz:.1f} Hz)"
                cfg["ok"] = True
            elif cfg["last_time"] is not None and (now - cfg["last_time"]) < 5.0:
                status.level = DiagnosticStatus.WARN
                status.message = f"Low frequency ({hz:.1f} Hz, min {cfg['min_hz']})"
                cfg["ok"] = True
                all_ok = False
            else:
                status.level = DiagnosticStatus.ERROR
                status.message = "No data received"
                cfg["ok"] = False
                all_ok = False

            diag_msg.status.append(status)

        # EKF kovaryans status
        ekf_status = DiagnosticStatus()
        ekf_status.name = "ika_sensor/ekf"
        ekf_status.hardware_id = "robot_localization"
        ekf_status.values = [
            KeyValue(key="pose_cov_xy", value=f"{self.last_ekf_pose_cov:.4f}"),
            KeyValue(key="yaw_cov", value=f"{self.last_ekf_yaw_cov:.4f}"),
            KeyValue(key="pose_threshold",
                     value=f"{self.ekf_pose_thresh:.4f}"),
            KeyValue(key="yaw_threshold",
                     value=f"{self.ekf_yaw_thresh:.4f}"),
        ]
        if self.ekf_diverged:
            ekf_status.level = DiagnosticStatus.ERROR
            ekf_status.message = "EKF DIVERGED - otonom mod disabled"
            all_ok = False
        else:
            ekf_status.level = DiagnosticStatus.OK
            ekf_status.message = "EKF kovaryans nominal"
        diag_msg.status.append(ekf_status)

        # Genel durum
        summary = DiagnosticStatus()
        summary.name = "ika_sensor/overall"
        summary.hardware_id = "all_sensors"
        if all_ok:
            summary.level = DiagnosticStatus.OK
            summary.message = "All sensors operational"
        else:
            failed = [n for n, c in self.sensors.items() if not c["ok"]]
            if self.ekf_diverged:
                failed.append("ekf")
            summary.level = DiagnosticStatus.ERROR
            summary.message = f"Issues: {', '.join(failed)}"
        diag_msg.status.insert(0, summary)

        self.diag_pub.publish(diag_msg)

        # Konsolide SystemStatus yayini (Foxglove/GCS dashboard icin)
        if self.status_pub is not None:
            sys_msg = SystemStatus()
            sys_msg.header.stamp = self.get_clock().now().to_msg()
            sys_msg.header.frame_id = "base_link"
            sys_msg.sensors_ok = all_ok
            # Battery / motor status'leri Teensy /motor_feedback'ten gelmeli
            # (henuz subscribe edilmedi, default true) - TODO ROADMAP
            sys_msg.battery_ok = True
            sys_msg.motors_ok = True
            sys_msg.emergency_stop = self.emergency_active
            sys_msg.autonomous_mode = not self.ekf_diverged
            sys_msg.battery_voltage = 0.0   # Teensy /motor_feedback bekleniyor
            sys_msg.battery_percent = 0.0
            sys_msg.fsm_state = self.last_fsm_state
            sys_msg.jetson_temp_c = 0.0     # /sys/class/thermal okunmali
            sys_msg.motor_temp_c = 0.0
            self.status_pub.publish(sys_msg)

    def _fsm_state_cb(self, msg: String):
        self.last_fsm_state = msg.data

    def _emergency_cb(self, msg: Bool):
        self.emergency_active = msg.data


def main(args=None):
    rclpy.init(args=args)
    node = SensorHealthNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
