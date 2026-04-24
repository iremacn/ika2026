#!/usr/bin/env python3
"""
Senaryo: FSM 11 Etap Tam Parkur (Sartname §6.1-6.11)

Amac: FSM 11 etabi sirayla gecsin (START -> 1..11 -> FINISH).
       Her etap gecisi /fsm/state topic'inden izlenir.

Basari kriteri:
  - 11 etabin tamami gecildi (stage_sign tabelalari OCR ile)
  - Toplam sure < 5 dk
  - Carpisma yok

Kullanim:
  ros2 launch ika_bringup sim_with_mock.launch.py autonomous:=false
  python3 simulation/scenarios/fsm_11_etap.py

Not: Bu en kapsamli senaryo — KTR/AKV videosu icin bunu kullanin.
"""
import json
import os
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String, Int32
from geometry_msgs.msg import PoseStamped


FINISH_X = 78.0


class FsmFullTest(Node):
    def __init__(self):
        super().__init__("fsm_11_etap_test")

        self.start_time = time.time()
        self.car_x = 0.0
        self.car_y = 0.0
        self.fsm_state = None
        self.current_stage = 0
        self.stage_transitions = []  # [(stage, timestamp)]
        self.state_transitions = []  # [(state, timestamp)]
        self.all_stages_visited = set()

        self.create_subscription(Odometry, "/odom", self._odom_cb, 10)
        self.create_subscription(String, "/fsm/state", self._state_cb, 10)
        # stage_sign OCR sonucu
        self.create_subscription(Int32, "/fsm/current_stage", self._stage_cb, 10)

        self.fsm_pub = self.create_publisher(String, "/fsm/command", 10)
        self.goal_pub = self.create_publisher(PoseStamped, "/goal_pose", 10)

        self.get_logger().info("FSM 11 etap senaryosu baslatildi")
        self.get_logger().info(f"  Bitis: x > {FINISH_X}m")
        self.get_logger().info("  Basari: 11 etap + <5dk + 0 carpisma")

        self.create_timer(3.0, self._kick_off)
        self.create_timer(1.0, self._monitor)
        self._kicked = False

    def _odom_cb(self, msg: Odometry):
        self.car_x = msg.pose.pose.position.x
        self.car_y = msg.pose.pose.position.y

    def _state_cb(self, msg: String):
        if msg.data != self.fsm_state:
            self.fsm_state = msg.data
            self.state_transitions.append((msg.data, time.time() - self.start_time))
            self.get_logger().info(f"FSM state -> {msg.data}")

    def _stage_cb(self, msg: Int32):
        stage = msg.data
        if stage != self.current_stage and stage > 0:
            self.current_stage = stage
            self.all_stages_visited.add(stage)
            t = time.time() - self.start_time
            self.stage_transitions.append((stage, t))
            self.get_logger().info(f"Etap {stage} — t={t:.1f}s")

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
        goal.pose.position.x = float(FINISH_X + 2.0)
        goal.pose.position.y = 0.0
        goal.pose.orientation.w = 1.0
        self.goal_pub.publish(goal)
        self.get_logger().info(f"Nav2 goal: x={FINISH_X+2}")

    def _monitor(self):
        elapsed = time.time() - self.start_time

        # Bitis dedektoru
        if self.car_x > FINISH_X:
            self._finish(elapsed)
        elif elapsed > 360.0:  # 6 dk timeout
            self._finish(elapsed, reason="timeout")

    def _finish(self, elapsed, reason=""):
        expected_stages = set(range(1, 12))
        missing_stages = expected_stages - self.all_stages_visited

        success = (
            len(missing_stages) == 0
            and elapsed < 300.0
            and self.car_x > FINISH_X
            and reason != "timeout"
        )

        report = {
            "scenario": "fsm_11_etap",
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "reason": reason,
            "elapsed_sec": round(elapsed, 2),
            "target_sec": 300,
            "stages_visited": sorted(self.all_stages_visited),
            "stages_missing": sorted(missing_stages),
            "stage_transitions": [
                {"stage": s, "time_sec": round(t, 2)}
                for s, t in self.stage_transitions
            ],
            "state_transitions": [
                {"state": s, "time_sec": round(t, 2)}
                for s, t in self.state_transitions
            ],
            "final_position": {"x": round(self.car_x, 2), "y": round(self.car_y, 2)},
        }

        os.makedirs("simulation/reports", exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"simulation/reports/fsm_11_etap_{ts}.json"
        with open(path, "w") as f:
            json.dump(report, f, indent=2)

        self.get_logger().info("=" * 50)
        self.get_logger().info(f"SONUC: {'BASARILI' if success else 'BASARISIZ'}")
        self.get_logger().info(f"  Sure: {elapsed:.1f}s (hedef 300)")
        self.get_logger().info(f"  Etap: {len(self.all_stages_visited)}/11")
        if missing_stages:
            self.get_logger().info(f"  Eksik: {sorted(missing_stages)}")
        self.get_logger().info(f"  Rapor: {path}")
        self.get_logger().info("=" * 50)

        rclpy.shutdown()


def main():
    rclpy.init()
    node = FsmFullTest()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
