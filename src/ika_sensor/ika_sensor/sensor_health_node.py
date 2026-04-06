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
from std_msgs.msg import Header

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
            "camera": {
                "topic": "/camera/image_raw",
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

        # 1 Hz check timer
        self.check_interval = 1.0
        self.create_timer(self.check_interval, self._check_health)

        self.get_logger().info("Sensor health monitor started.")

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

        # Genel durum
        summary = DiagnosticStatus()
        summary.name = "ika_sensor/overall"
        summary.hardware_id = "all_sensors"
        if all_ok:
            summary.level = DiagnosticStatus.OK
            summary.message = "All sensors operational"
        else:
            failed = [n for n, c in self.sensors.items() if not c["ok"]]
            summary.level = DiagnosticStatus.ERROR
            summary.message = f"Sensors down: {', '.join(failed)}"
        diag_msg.status.insert(0, summary)

        self.diag_pub.publish(diag_msg)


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
