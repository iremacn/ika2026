"""IMU-kapili LIDAR tarama filtresi (pitch artefaktlarini bastirir).

Sorun: 2B LIDAR araca sabit monteli. Arac dik engel/rampada EGILINCE (pitch)
tarama duzlemi de egilir; asagi bakan isinlar ZEMINE carpar ve arac etrafinda
sahte bir "halka" olusur. Bu halka Nav2 costmap'ine engel olarak isaretlenir
(controller duraksar) ve moving_obstacle_tracker'a yakin kume gibi gorunur
(FSM durabilir).

Cozum: /imu/data'dan pitch hesapla. |pitch| esigi asarsa LIDAR guvenilmez ->
taramayi BASTIR (tum menzilleri +inf = "donus yok" yap) -> costmap temizler,
tracker nokta gormez. Pitch kucukken taramayi oldugu gibi gecir.

Akis: gazebo LIDAR -> /scan_raw ; bu node -> /scan (Nav2/SLAM/tracker kullanir).

Kullanim:
  ros2 run ika_bringup scan_pitch_gate --ros-args -p pitch_threshold_deg:=7.0
"""

import math

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from sensor_msgs.msg import LaserScan, Imu


class ScanPitchGate(Node):
    def __init__(self):
        super().__init__("scan_pitch_gate")
        self.declare_parameter("pitch_threshold_deg", 7.0)
        self.declare_parameter("in_topic", "/scan_raw")
        self.declare_parameter("out_topic", "/scan")
        self.declare_parameter("imu_topic", "/imu/data")

        self.pitch_thresh = math.radians(
            float(self.get_parameter("pitch_threshold_deg").value))
        in_topic = self.get_parameter("in_topic").value
        out_topic = self.get_parameter("out_topic").value
        imu_topic = self.get_parameter("imu_topic").value

        self.pitch = 0.0

        # LIDAR sensor QoS: BEST_EFFORT
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.pub = self.create_publisher(LaserScan, out_topic, qos)
        self.create_subscription(LaserScan, in_topic, self._scan_cb, qos)
        self.create_subscription(Imu, imu_topic, self._imu_cb, 20)

        self._suppressing = False
        self.get_logger().info(
            f"scan_pitch_gate: {in_topic} -> {out_topic} | "
            f"|pitch|>{math.degrees(self.pitch_thresh):.0f} deg -> tarama bastirilir"
        )

    def _imu_cb(self, msg: Imu):
        q = msg.orientation
        # pitch (y ekseni) quaternion'dan
        sinp = 2.0 * (q.w * q.y - q.z * q.x)
        sinp = max(-1.0, min(1.0, sinp))
        self.pitch = math.asin(sinp)

    def _scan_cb(self, msg: LaserScan):
        if abs(self.pitch) > self.pitch_thresh:
            # Egik: taramayi bastir (tum menziller "donus yok" = +inf).
            # obstacle_layer raytrace ile temizler, tracker nokta gormez.
            out = LaserScan()
            out.header = msg.header
            out.angle_min = msg.angle_min
            out.angle_max = msg.angle_max
            out.angle_increment = msg.angle_increment
            out.time_increment = msg.time_increment
            out.scan_time = msg.scan_time
            out.range_min = msg.range_min
            out.range_max = msg.range_max
            out.ranges = [float("inf")] * len(msg.ranges)
            out.intensities = []
            self.pub.publish(out)
            if not self._suppressing:
                self._suppressing = True
                self.get_logger().info(
                    f"pitch={math.degrees(self.pitch):.1f} deg -> tarama BASTIRILDI"
                )
        else:
            # Duz: taramayi oldugu gibi gecir
            self.pub.publish(msg)
            if self._suppressing:
                self._suppressing = False
                self.get_logger().info("pitch normal -> tarama gecisi acildi")


def main():
    rclpy.init()
    node = ScanPitchGate()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
