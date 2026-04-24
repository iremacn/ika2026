#!/usr/bin/env python3
"""
Senaryo: Rampa Dur-Kalk (Sartname §6.10, etap 8 ve 10)

Amac: Rampa uzerindeki stop_sign tespit edilince arac tam dursun,
      en az 2 sn beklesin, sonra harekete devam etsin.

Cift tetik dogrulama (ADR-002):
  1. YOLO stop_sign tespit (mock_perception /sign/command "stop")
  2. IMU pitch > 15° (rampa girisi)
  3. Odom mesafesi beklenen durak noktasi ±1m
  → 3 kaynaktan >=2 onay = DUR

Basari kriteri:
  - Stop algilandiktan sonra v < 0.05 m/s, en az 2.0 sn
  - 2sn sonrasi v > 0.1 m/s (harekete devam)
  - Rampa platosu gecildi (x > 30m)

Kullanim:
  ros2 launch ika_bringup sim_with_mock.launch.py autonomous:=false
  python3 simulation/scenarios/rampa_dur_kalk.py
"""
import json
import math
import os
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from sensor_msgs.msg import Imu
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String


EXPECTED_STOP_X = 25.5   # ika_parkur_demo.world stop_sign konumu
RAMP_EXIT_X = 35.0       # rampa platosu + inis sonu
MIN_STOP_DURATION = 2.0  # sartname §6.10
MIN_STOP_SPEED = 0.05    # m/s - durma esigi
MIN_MOVE_SPEED = 0.1     # m/s - tekrar hareket esigi
PITCH_THRESHOLD_DEG = 15.0


class RampaDurKalkTest(Node):
    def __init__(self):
        super().__init__("rampa_dur_kalk_test")

        self.car_x = 0.0
        self.car_v = 0.0
        self.imu_pitch_deg = 0.0
        self.start_time = time.time()

        # Durum izleme
        self.stop_sign_detected = False
        self.stop_sign_time = None
        self.stop_start_time = None
        self.stop_end_time = None
        self.actual_stop_duration = 0.0
        self.max_pitch_deg = 0.0
        self.dual_trigger_count = 0  # YOLO + IMU + odom uyanik olan sayisi

        self.create_subscription(Odometry, "/odom", self._odom_cb, 10)
        self.create_subscription(Imu, "/imu/data", self._imu_cb, 10)
        self.create_subscription(String, "/sign/command", self._sign_cb, 10)

        self.fsm_pub = self.create_publisher(String, "/fsm/command", 10)
        self.goal_pub = self.create_publisher(PoseStamped, "/goal_pose", 10)

        self.get_logger().info("Rampa dur-kalk senaryosu baslatildi")
        self.get_logger().info(f"  Beklenen stop: x={EXPECTED_STOP_X}m")
        self.get_logger().info(f"  Min dur suresi: {MIN_STOP_DURATION}s")
        self.get_logger().info(f"  IMU pitch esigi: {PITCH_THRESHOLD_DEG}°")

        self.create_timer(3.0, self._kick_off)
        self.create_timer(0.2, self._monitor)
        self._kicked = False

    def _odom_cb(self, msg: Odometry):
        self.car_x = msg.pose.pose.position.x
        self.car_v = math.hypot(
            msg.twist.twist.linear.x, msg.twist.twist.linear.y
        )

    def _imu_cb(self, msg: Imu):
        # Quaternion -> pitch
        q = msg.orientation
        sinp = 2.0 * (q.w * q.y - q.z * q.x)
        sinp = max(-1.0, min(1.0, sinp))
        pitch = math.degrees(math.asin(sinp))
        self.imu_pitch_deg = pitch
        if abs(pitch) > abs(self.max_pitch_deg):
            self.max_pitch_deg = pitch

    def _sign_cb(self, msg: String):
        if msg.data == "stop" and not self.stop_sign_detected:
            self.stop_sign_detected = True
            self.stop_sign_time = time.time()
            self.get_logger().info(
                f"stop_sign tespit edildi @ x={self.car_x:.1f}m"
            )

    def _kick_off(self):
        if self._kicked:
            return
        self._kicked = True

        msg = String()
        msg.data = "start_auto"
        self.fsm_pub.publish(msg)

        goal = PoseStamped()
        goal.header.frame_id = "map"
        goal.header.stamp = self.get_clock().now().to_msg()
        goal.pose.position.x = RAMP_EXIT_X + 2.0
        goal.pose.position.y = 0.0
        goal.pose.orientation.w = 1.0
        self.goal_pub.publish(goal)
        self.get_logger().info(f"Nav2 goal: x={RAMP_EXIT_X+2}")

    def _monitor(self):
        elapsed = time.time() - self.start_time

        # Cift tetik sayici
        trig_yolo = self.stop_sign_detected
        trig_imu = abs(self.imu_pitch_deg) > PITCH_THRESHOLD_DEG
        trig_odom = abs(self.car_x - EXPECTED_STOP_X) < 1.0
        self.dual_trigger_count = max(
            self.dual_trigger_count,
            sum([trig_yolo, trig_imu, trig_odom])
        )

        # Durma tespiti
        if self.stop_sign_detected and self.car_v < MIN_STOP_SPEED:
            if self.stop_start_time is None:
                self.stop_start_time = time.time()
                self.get_logger().info("Arac durdu — stopwatch basladi")

        # Tekrar hareket tespiti
        if self.stop_start_time and self.stop_end_time is None and self.car_v > MIN_MOVE_SPEED:
            self.stop_end_time = time.time()
            self.actual_stop_duration = self.stop_end_time - self.stop_start_time
            self.get_logger().info(
                f"Arac tekrar hareket — dur suresi: {self.actual_stop_duration:.2f}s"
            )

        # Rampa cikisi
        if self.car_x > RAMP_EXIT_X:
            self._finish(elapsed)
        elif elapsed > 120.0:
            self._finish(elapsed, reason="timeout")

    def _finish(self, elapsed, reason=""):
        success = (
            self.stop_sign_detected
            and self.actual_stop_duration >= MIN_STOP_DURATION
            and self.car_x > RAMP_EXIT_X
            and reason != "timeout"
        )

        report = {
            "scenario": "rampa_dur_kalk",
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "reason": reason,
            "elapsed_sec": round(elapsed, 2),
            "stop_sign_detected": self.stop_sign_detected,
            "stop_duration_sec": round(self.actual_stop_duration, 2),
            "min_required_sec": MIN_STOP_DURATION,
            "max_pitch_deg": round(self.max_pitch_deg, 2),
            "pitch_threshold_deg": PITCH_THRESHOLD_DEG,
            "dual_trigger_max": self.dual_trigger_count,
            "final_x": round(self.car_x, 2),
        }

        os.makedirs("simulation/reports", exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"simulation/reports/rampa_dur_kalk_{ts}.json"
        with open(path, "w") as f:
            json.dump(report, f, indent=2)

        self.get_logger().info("=" * 50)
        self.get_logger().info(f"SONUC: {'BASARILI' if success else 'BASARISIZ'}")
        self.get_logger().info(f"  stop_sign: {self.stop_sign_detected}")
        self.get_logger().info(f"  Dur suresi: {self.actual_stop_duration:.2f}s (>= {MIN_STOP_DURATION})")
        self.get_logger().info(f"  Max pitch: {self.max_pitch_deg:.2f}°")
        self.get_logger().info(f"  Cift tetik max: {self.dual_trigger_count}/3")
        self.get_logger().info(f"  Rapor: {path}")
        self.get_logger().info("=" * 50)

        rclpy.shutdown()


def main():
    rclpy.init()
    node = RampaDurKalkTest()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
