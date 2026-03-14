"""
Simple waypoint follower for ika_car.

Waypoints in waypoints.yaml are now specified **directly in the /odom frame**
as (x, y) positions where you want the vehicle to pass/stop in the odometry
coordinate system.
"""

import math
import os
from typing import List, Tuple

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from ament_index_python.packages import get_package_share_directory

import yaml


# --------------- Spawn pose (must match spawn_ika_car.launch.py) ---------------
SPAWN_GX = 29.344196
SPAWN_GY = 21.818209
SPAWN_YAW = -math.pi / 2.0  # facing Gazebo -Y


def gazebo_to_odom(gx: float, gy: float) -> Tuple[float, float]:
    """Convert a Gazebo world (x,y) to odom frame (x,y)."""
    dx = gx - SPAWN_GX
    dy = gy - SPAWN_GY
    cos_a = math.cos(-SPAWN_YAW)
    sin_a = math.sin(-SPAWN_YAW)
    odom_x = cos_a * dx - sin_a * dy
    odom_y = sin_a * dx + cos_a * dy
    return (odom_x, odom_y)


def normalize_angle(angle: float) -> float:
    """Normalize angle to [-pi, pi]."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


class WaypointFollower(Node):
    def __init__(self):
        super().__init__("waypoint_follower")

        # ---------- parameters ----------
        self.declare_parameter("waypoints_file", "")
        self.declare_parameter("linear_speed", 0.8)
        self.declare_parameter("turn_speed", 0.5)
        self.declare_parameter("waypoint_tolerance", 1.0)
        self.declare_parameter("steering_trim", 0.0)

        wf = self.get_parameter("waypoints_file").get_parameter_value().string_value
        if not wf:
            pkg = get_package_share_directory("ika_bringup")
            wf = os.path.join(pkg, "config", "waypoints.yaml")

        self.linear_speed = (
            self.get_parameter("linear_speed").get_parameter_value().double_value
        )
        self.turn_speed = (
            self.get_parameter("turn_speed").get_parameter_value().double_value
        )
        self.tolerance = (
            self.get_parameter("waypoint_tolerance").get_parameter_value().double_value
        )
        self.steering_trim = (
            self.get_parameter("steering_trim").get_parameter_value().double_value
        )

        # threshold for allowing forward motion (turn-in-place for larger errors)
        self.forward_angle_threshold = 0.35  # ~20 degrees

        # yaw hizalama hassasiyeti (radyan)
        self.angle_tolerance = math.radians(5.0)

        # ---------- load waypoints (odom frame) ----------
        self.get_logger().info(f"Loading waypoints (odom frame) from: {wf}")
        self.waypoints: List[Tuple[float, float]] = self._load_yaml(wf)
        for i, (ox, oy) in enumerate(self.waypoints):
            self.get_logger().info(f"  WP[{i}] odom=({ox:.3f},{oy:.3f})")

        # ---------- state ----------
        self.current_x = 0.0
        self.current_y = 0.0
        self.current_yaw = 0.0
        self.odom_received = False
        self.wp_index = 0
        self.tick = 0

        # ---------- ROS ----------
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_subscription(Odometry, "/odom", self._odom_cb, 10)
        self.create_timer(0.1, self._control)  # 10 Hz

        self.get_logger().info(
            f"Waypoint follower ready – {len(self.waypoints)} waypoints, "
            f"speed={self.linear_speed}, tol={self.tolerance}"
        )

    # -----------------------------------------------------------------
    @staticmethod
    def _load_yaml(path: str) -> List[Tuple[float, float]]:
        with open(path) as f:
            data = yaml.safe_load(f)
        return [(float(p[0]), float(p[1])) for p in data.get("waypoints", [])]

    # -----------------------------------------------------------------
    def _odom_cb(self, msg: Odometry):
        self.current_x = msg.pose.pose.position.x
        self.current_y = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.current_yaw = math.atan2(siny, cosy)
        self.odom_received = True

    # -----------------------------------------------------------------
    def _control(self):
        if not self.odom_received or not self.waypoints:
            return

        # finished?
        if self.wp_index >= len(self.waypoints):
            self.cmd_pub.publish(Twist())
            if self.tick % 10 == 0:
                self.get_logger().info("All waypoints reached – stopped.")
            self.tick += 1
            return

        tx, ty = self.waypoints[self.wp_index]
        dx = tx - self.current_x
        dy = ty - self.current_y
        dist = math.hypot(dx, dy)

        # waypoint'e ulaştıysak bir sonrakine geç
        if dist < self.tolerance:
            self.get_logger().info(
                f"✓ Reached WP[{self.wp_index}] (dist={dist:.2f}m)"
            )
            self.wp_index += 1
            self.tick += 1
            return

        target_angle = math.atan2(dy, dx)
        angle_error = normalize_angle(target_angle - self.current_yaw)

        cmd = Twist()
        abs_err = abs(angle_error)

        # Turn-in-place for large heading errors
        if abs_err > self.forward_angle_threshold:
            # Do NOT advance until aligned
            cmd.linear.x = 0.0
            cmd.angular.z = 1.5 * math.copysign(1.0, angle_error) + self.steering_trim
        else:
            # Move forward with proportional angular correction
            cmd.linear.x = 0.8
            cmd.angular.z = 1.5 * angle_error + self.steering_trim

        self.cmd_pub.publish(cmd)

        # log every ~1 s (10 ticks at 10 Hz)
        self.tick += 1
        if self.tick % 10 == 0:
            self.get_logger().info(
                f"WP[{self.wp_index}] "
                f"pos=({self.current_x:.2f},{self.current_y:.2f}) "
                f"yaw={math.degrees(self.current_yaw):.1f}° | "
                f"target=({tx:.2f},{ty:.2f}) "
                f"dist={dist:.2f}m err={math.degrees(angle_error):.1f}° | "
                f"cmd: v={cmd.linear.x:.2f} w={cmd.angular.z:.2f}"
            )


def main():
    rclpy.init()
    node = WaypointFollower()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
