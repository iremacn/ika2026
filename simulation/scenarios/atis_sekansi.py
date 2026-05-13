#!/usr/bin/env python3
"""
Senaryo: Atis Sekansi (Sartname §6.9, etap 9)

Amac: Target tespit edildiğinde aim kamera target bbox merkezine
      yönelsin, pan/tilt PID ile hizalansın, 3 deneme icinde atis yap.

Basari kriteri:
  - target tespit edildi (mock /mock/target_detected = True)
  - /shoot/status "success" veya "fired" mesaji geldi
  - 3 deneme icinde

Kullanim:
  ros2 launch ika_bringup sim_with_mock.launch.py autonomous:=false
  python3 simulation/scenarios/atis_sekansi.py
"""
import json
import os
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool
from geometry_msgs.msg import PoseStamped


TARGET_POSITION_X = 52.0
APPROACH_X = 42.0        # atis bolgesi baslangici


class AtisTest(Node):
    def __init__(self):
        super().__init__("atis_sekansi_test")

        self.start_time = time.time()
        self.target_detected = False
        self.target_detect_time = None
        self.shoot_attempts = 0
        self.shoot_success = False
        self.shoot_status_history = []

        self.create_subscription(Bool, "/mock/target_detected", self._target_cb, 10)
        self.create_subscription(String, "/shoot/status", self._status_cb, 10)

        self.fsm_pub = self.create_publisher(String, "/fsm/command", 10)
        self.shoot_trigger_pub = self.create_publisher(
            String, "/shoot/trigger", 10
        )
        self.goal_pub = self.create_publisher(PoseStamped, "/goal_pose", 10)

        self.get_logger().info("Atis sekansi senaryosu baslatildi")
        self.get_logger().info(f"  Target: x={TARGET_POSITION_X}m")
        self.get_logger().info(f"  Yaklasim: x={APPROACH_X}m")

        self.create_timer(3.0, self._kick_off)
        self.create_timer(0.5, self._monitor)
        self._kicked = False

    def _target_cb(self, msg: Bool):
        if msg.data and not self.target_detected:
            self.target_detected = True
            self.target_detect_time = time.time()
            self.get_logger().info("Target tespit edildi!")

            # Atis modu tetikle
            trig = String()
            trig.data = "start_shoot"
            self.shoot_trigger_pub.publish(trig)
            self.shoot_attempts += 1

    def _status_cb(self, msg: String):
        self.shoot_status_history.append(msg.data)
        self.get_logger().info(f"/shoot/status: {msg.data}")

        if msg.data in ("success", "fired", "hit"):
            self.shoot_success = True
        elif msg.data in ("missed", "timeout") and self.shoot_attempts < 3:
            # Tekrar dene
            self.get_logger().info(f"Deneme {self.shoot_attempts}/3 basarisiz, tekrar")
            trig = String()
            trig.data = "start_shoot"
            self.shoot_trigger_pub.publish(trig)
            self.shoot_attempts += 1

    def _kick_off(self):
        if self._kicked:
            return
        self._kicked = True

        msg = String()
        msg.data = "start_auto"
        self.fsm_pub.publish(msg)

        # Atis bolgesine git
        goal = PoseStamped()
        goal.header.frame_id = "map"
        goal.header.stamp = self.get_clock().now().to_msg()
        goal.pose.position.x = float(APPROACH_X)
        goal.pose.position.y = 0.0
        goal.pose.orientation.w = 1.0
        self.goal_pub.publish(goal)
        self.get_logger().info(f"Nav2 goal: x={APPROACH_X} (atis yaklasimi)")

    def _monitor(self):
        elapsed = time.time() - self.start_time

        if self.shoot_success:
            self._finish(success=True, elapsed=elapsed)
        elif self.shoot_attempts >= 3 and not self.shoot_success:
            self._finish(success=False, elapsed=elapsed, reason="3 deneme basarisiz")
        elif elapsed > 60.0:
            self._finish(success=False, elapsed=elapsed, reason="timeout")

    def _finish(self, success, elapsed, reason=""):
        report = {
            "scenario": "atis_sekansi",
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "reason": reason,
            "elapsed_sec": round(elapsed, 2),
            "target_detected": self.target_detected,
            "detection_latency_sec": (
                round(self.target_detect_time - self.start_time, 2)
                if self.target_detect_time
                else None
            ),
            "shoot_attempts": self.shoot_attempts,
            "max_attempts_allowed": 3,
            "status_history": self.shoot_status_history,
        }

        os.makedirs("simulation/reports", exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"simulation/reports/atis_sekansi_{ts}.json"
        with open(path, "w") as f:
            json.dump(report, f, indent=2)

        self.get_logger().info("=" * 50)
        self.get_logger().info(f"SONUC: {'BASARILI' if success else 'BASARISIZ'}")
        self.get_logger().info(f"  Target: {self.target_detected}")
        self.get_logger().info(f"  Denemeler: {self.shoot_attempts}/3")
        self.get_logger().info(f"  Basari: {self.shoot_success}")
        self.get_logger().info(f"  Rapor: {path}")
        self.get_logger().info("=" * 50)

        rclpy.shutdown()


def main():
    rclpy.init()
    node = AtisTest()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
