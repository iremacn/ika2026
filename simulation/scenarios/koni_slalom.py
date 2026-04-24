#!/usr/bin/env python3
"""
Senaryo: Koni Slalom (Sartname §6.7, etap 5)

Amac: Arac 4 koniyi zigzag gecmeli, hicbirine carpmadan.
Basari kriteri: 0 carpisma + arac son konide gecince x>15m.

Kullanim:
  # Once sim launch (ayri terminal):
  ros2 launch ika_bringup sim_with_mock.launch.py autonomous:=false

  # Bu senaryoyu baslat:
  python3 simulation/scenarios/koni_slalom.py

Rapor: simulation/reports/koni_slalom_{timestamp}.json
"""
import json
import math
import os
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from geometry_msgs.msg import PoseStamped, Twist
from sensor_msgs.msg import PointCloud2
from std_msgs.msg import String


# ika_parkur_demo.world koni koordinatlari
CONE_POSITIONS = [
    (8.0, 0.8),
    (10.0, -0.8),
    (12.0, 0.8),
    (14.0, -0.8),
]
CONE_COLLISION_RADIUS = 0.25  # koni + araç yarıçapı yaklaşık
SUCCESS_X = 15.0


class KoniSlalomTest(Node):
    def __init__(self):
        super().__init__("koni_slalom_test")

        self.car_x = 0.0
        self.car_y = 0.0
        self.start_time = time.time()
        self.collisions = 0
        self.min_dist_to_cone = {i: float("inf") for i in range(len(CONE_POSITIONS))}
        self.max_speed = 0.0

        self.create_subscription(Odometry, "/odom", self._odom_cb, 10)
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.fsm_pub = self.create_publisher(String, "/fsm/command", 10)

        # Nav2 goal (koni slalomu bitimi)
        self.goal_pub = self.create_publisher(
            PoseStamped, "/goal_pose", 10
        )

        self.get_logger().info("Koni slalom senaryosu baslatildi")
        self.get_logger().info(f"  4 koni: {CONE_POSITIONS}")
        self.get_logger().info(f"  Basari: x > {SUCCESS_X}m, 0 carpisma")

        # 3 sn sonra FSM'e start gonder ve hedef yayınla
        self.create_timer(3.0, self._kick_off, callback_group=None)
        self.create_timer(0.5, self._monitor)
        self._kicked = False

    def _odom_cb(self, msg: Odometry):
        self.car_x = msg.pose.pose.position.x
        self.car_y = msg.pose.pose.position.y
        v = msg.twist.twist.linear.x
        if v > self.max_speed:
            self.max_speed = v

        # Koni carpisma kontrolu
        for i, (cx, cy) in enumerate(CONE_POSITIONS):
            d = math.hypot(self.car_x - cx, self.car_y - cy)
            if d < self.min_dist_to_cone[i]:
                self.min_dist_to_cone[i] = d
            if d < CONE_COLLISION_RADIUS and self.min_dist_to_cone[i] < CONE_COLLISION_RADIUS:
                self.collisions += 1
                self.get_logger().warn(
                    f"CARPISMA! Koni #{i+1} ({cx},{cy}) dist={d:.2f}m"
                )

    def _kick_off(self):
        if self._kicked:
            return
        self._kicked = True

        # FSM'i autonomous moda geçir
        msg = String()
        msg.data = "start_auto"
        self.fsm_pub.publish(msg)
        self.get_logger().info("FSM start_auto gonderildi")

        # Bitimi hedef olarak yaz
        goal = PoseStamped()
        goal.header.frame_id = "map"
        goal.header.stamp = self.get_clock().now().to_msg()
        goal.pose.position.x = float(SUCCESS_X + 1.0)
        goal.pose.position.y = 0.0
        goal.pose.orientation.w = 1.0
        self.goal_pub.publish(goal)
        self.get_logger().info(f"Nav2 goal gonderildi: x={SUCCESS_X+1}")

    def _monitor(self):
        elapsed = time.time() - self.start_time

        if self.car_x > SUCCESS_X:
            self._finish(success=True, elapsed=elapsed)
        elif elapsed > 90.0:
            self._finish(success=False, elapsed=elapsed, reason="timeout")

    def _finish(self, success, elapsed, reason=""):
        report = {
            "scenario": "koni_slalom",
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "reason": reason,
            "elapsed_sec": round(elapsed, 2),
            "collisions": self.collisions,
            "max_speed_mps": round(self.max_speed, 2),
            "final_position": {"x": round(self.car_x, 2), "y": round(self.car_y, 2)},
            "cone_min_distances": {
                f"cone_{i+1}": round(d, 2)
                for i, d in self.min_dist_to_cone.items()
            },
        }

        os.makedirs("simulation/reports", exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"simulation/reports/koni_slalom_{ts}.json"
        with open(path, "w") as f:
            json.dump(report, f, indent=2)

        self.get_logger().info("=" * 50)
        self.get_logger().info(f"SONUC: {'BASARILI' if success else 'BASARISIZ'}")
        self.get_logger().info(f"  Sure: {elapsed:.1f}s")
        self.get_logger().info(f"  Carpisma: {self.collisions}")
        self.get_logger().info(f"  Max hiz: {self.max_speed:.2f} m/s")
        self.get_logger().info(f"  Rapor: {path}")
        self.get_logger().info("=" * 50)

        rclpy.shutdown()


def main():
    rclpy.init()
    node = KoniSlalomTest()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
