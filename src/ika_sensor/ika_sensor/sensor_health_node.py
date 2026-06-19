"""
Sensör sağlığı izleme node'u.

Tüm sensör topic'lerini dinler ve her birinin frekansını izler.
Herhangi bir sensör beklenen frekanstan düşerse uyarı verir.
/diagnostics topic'ine durum yayınlar.
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from sensor_msgs.msg import LaserScan, Image, Imu, NavSatFix
from nav_msgs.msg import Odometry
from std_msgs.msg import Header, Bool, String, Float32MultiArray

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
                qos_profile_sensor_data,
            )

        # Diagnostics publisher
        self.diag_pub = self.create_publisher(DiagnosticArray, "/diagnostics", 10)
        # Otonom mod izin sinyali (tum kritik sistem sagligindan turetilir)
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

        # Teensy motor feedback izle (Float32MultiArray payload v1):
        # [left_mps, right_mps, left_ticks, right_ticks, watchdog_ok]
        # Gelecek firmware revizyonunda 6. alan battery_voltage olabilir.
        self.declare_parameter("motor_feedback_timeout_sec", 1.0)
        self.declare_parameter("battery_min_voltage", 20.0)
        self.declare_parameter("battery_empty_voltage", 20.0)
        self.declare_parameter("battery_full_voltage", 29.4)
        self.motor_feedback_timeout = float(
            self.get_parameter("motor_feedback_timeout_sec").value)
        self.battery_min_voltage = float(
            self.get_parameter("battery_min_voltage").value)
        self.battery_empty_voltage = float(
            self.get_parameter("battery_empty_voltage").value)
        self.battery_full_voltage = float(
            self.get_parameter("battery_full_voltage").value)

        self.last_motor_feedback_time = None
        self.motor_feedback_seen = False
        self.motor_feedback_len = 0
        self.motor_feedback_short_warned = False
        self.motor_watchdog_ok = False
        self.motor_left_mps = 0.0
        self.motor_right_mps = 0.0
        self.motor_left_ticks = 0.0
        self.motor_right_ticks = 0.0
        self.battery_voltage = 0.0
        self.battery_percent = 0.0
        self.create_subscription(
            Float32MultiArray, "/motor_feedback", self._motor_feedback_cb, 10)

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
            Odometry, "/odometry/filtered", self._ekf_cb,
            qos_profile_sensor_data)

        # 1 Hz check timer
        self.check_interval = 1.0
        self.create_timer(self.check_interval, self._check_health)

        self.get_logger().info("Sensor health monitor started.")

    def _motor_feedback_cb(self, msg: Float32MultiArray):
        """Teensy /motor_feedback payload'unu sistem sagligina cevir."""
        data = list(msg.data)
        self.last_motor_feedback_time = time.monotonic()
        self.motor_feedback_seen = True
        self.motor_feedback_len = len(data)

        if len(data) < 5:
            self.motor_watchdog_ok = False
            if not self.motor_feedback_short_warned:
                self.motor_feedback_short_warned = True
                self.get_logger().warn(
                    "/motor_feedback payload kisa: beklenen >=5 alan")
            return

        self.motor_left_mps = float(data[0])
        self.motor_right_mps = float(data[1])
        self.motor_left_ticks = float(data[2])
        self.motor_right_ticks = float(data[3])
        self.motor_watchdog_ok = float(data[4]) >= 0.5

        if len(data) >= 6:
            self.battery_voltage = max(0.0, float(data[5]))
            self.battery_percent = self._estimate_battery_percent(
                self.battery_voltage)

    def _estimate_battery_percent(self, voltage: float) -> float:
        """Basit voltaj tabanli yuzde; saha batarya tipine gore parametre edilir."""
        span = max(0.1, self.battery_full_voltage - self.battery_empty_voltage)
        percent = (voltage - self.battery_empty_voltage) / span * 100.0
        return max(0.0, min(100.0, percent))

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

        sensors_ok = True
        issues = []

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
                sensors_ok = False
                issues.append(name)
            else:
                status.level = DiagnosticStatus.ERROR
                status.message = "No data received"
                cfg["ok"] = False
                sensors_ok = False
                issues.append(name)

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
            sensors_ok = False
            issues.append("ekf")
        else:
            ekf_status.level = DiagnosticStatus.OK
            ekf_status.message = "EKF kovaryans nominal"
        diag_msg.status.append(ekf_status)

        motors_ok = self._motor_feedback_ok(now)
        motor_status = DiagnosticStatus()
        motor_status.name = "ika_sensor/motor_feedback"
        motor_status.hardware_id = "teensy_motor_node"
        motor_status.values = [
            KeyValue(key="topic", value="/motor_feedback"),
            KeyValue(key="payload_len", value=str(self.motor_feedback_len)),
            KeyValue(key="watchdog_ok", value=str(self.motor_watchdog_ok)),
            KeyValue(key="left_mps", value=f"{self.motor_left_mps:.3f}"),
            KeyValue(key="right_mps", value=f"{self.motor_right_mps:.3f}"),
            KeyValue(key="left_ticks", value=f"{self.motor_left_ticks:.0f}"),
            KeyValue(key="right_ticks", value=f"{self.motor_right_ticks:.0f}"),
        ]
        if motors_ok:
            motor_status.level = DiagnosticStatus.OK
            motor_status.message = "Motor feedback OK"
        elif not self.motor_feedback_seen:
            motor_status.level = DiagnosticStatus.ERROR
            motor_status.message = "No /motor_feedback received"
            issues.append("motor_feedback")
        elif self._motor_feedback_stale(now):
            motor_status.level = DiagnosticStatus.ERROR
            motor_status.message = "Motor feedback stale"
            issues.append("motor_feedback")
        else:
            motor_status.level = DiagnosticStatus.ERROR
            motor_status.message = "Motor watchdog not OK"
            issues.append("motor_watchdog")
        diag_msg.status.append(motor_status)

        # Battery durumu uc kategori:
        #   - voltage > 0 ve >= min       -> OK (firmware payload v2 + saglikli)
        #   - voltage > 0 ve < min        -> ERROR (gercek dusuk batarya)
        #   - voltage == 0 (firmware v1)  -> UNKNOWN: BMS donanimi koruyor varsayilir,
        #                                   FSM bloklanmasin diye system_status'a True gider
        battery_published = self.battery_voltage > 0.0
        if battery_published:
            battery_ok = self.battery_voltage >= self.battery_min_voltage
        else:
            # Firmware payload v1 (5 alan): voltage yayinlanmiyor.
            # Donanim BMS'i dusuk voltajda kapatma yapiyor -> yazilim guvenli kabul.
            battery_ok = True

        battery_status = DiagnosticStatus()
        battery_status.name = "ika_sensor/battery"
        battery_status.hardware_id = "battery_pack"
        battery_status.values = [
            KeyValue(key="voltage", value=f"{self.battery_voltage:.2f}"),
            KeyValue(key="percent", value=f"{self.battery_percent:.1f}"),
            KeyValue(key="min_voltage", value=f"{self.battery_min_voltage:.2f}"),
            KeyValue(key="source", value="/motor_feedback[5]"),
            KeyValue(key="published", value=str(battery_published)),
        ]
        if not battery_published:
            battery_status.level = DiagnosticStatus.WARN
            battery_status.message = (
                "Battery voltage not published by firmware (BMS donanim koruyor)")
            # Issue listesine eklenmiyor - FSM bloklayici sayilmiyor.
        elif battery_ok:
            battery_status.level = DiagnosticStatus.OK
            battery_status.message = "Battery voltage OK"
        else:
            battery_status.level = DiagnosticStatus.ERROR
            battery_status.message = "Battery voltage below threshold"
            issues.append("battery")
        diag_msg.status.append(battery_status)

        system_ok = sensors_ok and motors_ok and battery_ok
        autonomy_allowed = system_ok and not self.emergency_active

        autonomy_msg = Bool()
        autonomy_msg.data = autonomy_allowed
        self.autonomy_pub.publish(autonomy_msg)

        # Genel durum
        summary = DiagnosticStatus()
        summary.name = "ika_sensor/overall"
        summary.hardware_id = "system_health"
        if system_ok:
            summary.level = DiagnosticStatus.OK
            summary.message = "System health nominal"
        else:
            summary.level = DiagnosticStatus.ERROR
            summary.message = f"Issues: {', '.join(issues)}"
        diag_msg.status.insert(0, summary)

        self.diag_pub.publish(diag_msg)

        # Konsolide SystemStatus yayini (Foxglove/GCS dashboard icin)
        if self.status_pub is not None:
            sys_msg = SystemStatus()
            sys_msg.header.stamp = self.get_clock().now().to_msg()
            sys_msg.header.frame_id = "base_link"
            sys_msg.sensors_ok = sensors_ok
            sys_msg.battery_ok = battery_ok
            sys_msg.motors_ok = motors_ok
            sys_msg.emergency_stop = self.emergency_active
            sys_msg.autonomous_mode = autonomy_allowed
            sys_msg.battery_voltage = self.battery_voltage
            sys_msg.battery_percent = self.battery_percent
            sys_msg.fsm_state = self.last_fsm_state
            sys_msg.jetson_temp_c = 0.0     # /sys/class/thermal okunmali
            sys_msg.motor_temp_c = 0.0
            self.status_pub.publish(sys_msg)

    def _motor_feedback_stale(self, now: float) -> bool:
        if self.last_motor_feedback_time is None:
            return True
        return (now - self.last_motor_feedback_time) > self.motor_feedback_timeout

    def _motor_feedback_ok(self, now: float) -> bool:
        if self._motor_feedback_stale(now):
            return False
        return self.motor_feedback_len >= 5 and self.motor_watchdog_ok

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
