import math
import os
from typing import List, Tuple

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from ament_index_python.packages import get_package_share_directory

import yaml


class PurePursuitWaypointFollower(Node):
    def __init__(self):
        super().__init__("waypoint_follower")

        # Parameters
        self.declare_parameter("waypoints_file", "")
        self.declare_parameter("lookahead_distance", 1.0)
        self.declare_parameter("linear_speed", 1.0)

        waypoints_file = (
            self.get_parameter("waypoints_file").get_parameter_value().string_value
        )
        if not waypoints_file:
            pkg_share = get_package_share_directory("ika_bringup")
            waypoints_file = os.path.join(pkg_share, "config", "waypoints.yaml")

        self.get_logger().info(f"Loading waypoints from: {waypoints_file}")
        self.waypoints: List[Tuple[float, float]] = self.load_waypoints(waypoints_file)

        self.lookahead_distance = (
            self.get_parameter("lookahead_distance").get_parameter_value().double_value
        )
        self.linear_speed = (
            self.get_parameter("linear_speed").get_parameter_value().double_value
        )

        self.current_pose = None  # (x, y, yaw)
        self.current_waypoint_index = 0

        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.odom_sub = self.create_subscription(
            Odometry, "/odom", self.odom_callback, 10
        )

        self.control_timer = self.create_timer(0.05, self.control_loop)  # 20 Hz

    def load_waypoints(self, path: str) -> List[Tuple[float, float]]:
        with open(path, "r") as f:
            data = yaml.safe_load(f)
        wps = data.get("waypoints", [])
        return [(float(p[0]), float(p[1])) for p in wps]

    def odom_callback(self, msg: Odometry):
        x = msg.pose.pose.position.x
        y = msg.pose.pose.position.y

        # Yaw from quaternion
        q = msg.pose.pose.orientation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        yaw = math.atan2(siny_cosp, cosy_cosp)

        self.current_pose = (x, y, yaw)

    def find_lookahead_point(self) -> Tuple[float, float]:
        if not self.waypoints:
            return 0.0, 0.0

        x, y, _ = self.current_pose
        lookahead = self.lookahead_distance

        # Search from current waypoint index forward
        for i in range(self.current_waypoint_index, len(self.waypoints)):
            wx, wy = self.waypoints[i]
            dist = math.hypot(wx - x, wy - y)
            if dist >= lookahead:
                self.current_waypoint_index = i
                return wx, wy

        # If all waypoints are behind, hold the last one
        return self.waypoints[-1]

    def control_loop(self):
        if self.current_pose is None or not self.waypoints:
            return

        x, y, yaw = self.current_pose
        target_x, target_y = self.find_lookahead_point()

        # Transform target point to vehicle frame
        dx = target_x - x
        dy = target_y - y
        # Rotate by -yaw
        local_x = math.cos(-yaw) * dx - math.sin(-yaw) * dy
        local_y = math.sin(-yaw) * dx + math.cos(-yaw) * dy

        # Pure pursuit steering (for differential drive, map curvature to angular z)
        lookahead = max(self.lookahead_distance, 0.001)
        curvature = 0.0
        if local_x > 0.0:
            curvature = 2.0 * local_y / (lookahead * lookahead)

        cmd = Twist()
        cmd.linear.x = self.linear_speed
        cmd.angular.z = curvature * self.linear_speed
        self.cmd_pub.publish(cmd)

    @staticmethod
    def main():
        rclpy.init()
        node = PurePursuitWaypointFollower()
        try:
            rclpy.spin(node)
        finally:
            node.destroy_node()
            rclpy.shutdown()


def main():
    PurePursuitWaypointFollower.main()

