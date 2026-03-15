"""
Simple waypoint follower for ika_car using Gazebo model states.

The node subscribes to `/gazebo/model_states` and looks up the pose of
`ika_car` in the model list. The first received pose is used as an offset
so that the local (0, 0) corresponds to the spawn position of the vehicle.
Waypoints in `waypoints.yaml` remain as simple (x, y) pairs in this local
frame.
"""

import math
import os
from typing import List, Tuple

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import Twist, Pose, Point, Quaternion
from gazebo_msgs.msg import ModelStates, EntityState
from gazebo_msgs.srv import SetEntityState
from ament_index_python.packages import get_package_share_directory

import yaml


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
        # waypoint reach sonrasında bekleme için opsiyonel parametreler
        # - pause_waypoint_index: durulacak waypoint index'i (0-bazlı). -1 ise kapalı.
        # - pause_duration: saniye cinsinden bekleme süresi.
        self.declare_parameter("pause_waypoint_index", -1)
        self.declare_parameter("pause_duration", 0.0)
        # Gazebo'da ışınlanma için servis (world'de namespace /gazebo ise /gazebo/set_entity_state)
        self.declare_parameter("set_entity_state_service", "/gazebo/set_entity_state")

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

        self.pause_wp_index = (
            self.get_parameter("pause_waypoint_index")
            .get_parameter_value()
            .integer_value
        )
        self.pause_duration = (
            self.get_parameter("pause_duration").get_parameter_value().double_value
        )
        self.set_entity_state_service = (
            self.get_parameter("set_entity_state_service")
            .get_parameter_value()
            .string_value
        )

        # threshold for allowing forward motion (turn-in-place for larger errors)
        self.forward_angle_threshold = 0.35  # ~20 degrees

        # yaw hizalama hassasiyeti (radyan)
        self.angle_tolerance = math.radians(5.0)

        # ---------- load waypoints (local body frame) ----------
        self.get_logger().info(f"Loading waypoints (local frame) from: {wf}")
        self.waypoints, self.teleport_after_indices = self._load_yaml(wf)
        for i, (ox, oy) in enumerate(self.waypoints):
            self.get_logger().info(f"  WP[{i}] odom=({ox:.3f},{oy:.3f})")
        if self.teleport_after_indices:
            self.get_logger().info(
                f"Teleport after reaching WP indices: {self.teleport_after_indices}"
            )

        # ---------- state ----------
        self.current_x = 0.0
        self.current_y = 0.0
        self.current_z = 0.0  # world frame; teleport'ta yükseklik korunur
        self.current_yaw = 0.0

        # first pose offset so that (0,0) matches initial ika_car position
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.offset_yaw = 0.0
        self.offset_initialized = False

        self.pose_received = False
        self.wp_index = 0
        self.tick = 0

        # aktif bekleme süreci için durum
        self.paused = False
        self.pause_until = 0.0

        # ---------- ROS ----------
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_subscription(
            ModelStates, "/gazebo/model_states", self._model_states_cb, 10
        )
        self._set_entity_state_client = self.create_client(
            SetEntityState, self.set_entity_state_service
        )
        self.create_timer(0.1, self._control)  # 10 Hz

        self.get_logger().info(
            f"Waypoint follower ready – {len(self.waypoints)} waypoints, "
            f"speed={self.linear_speed}, tol={self.tolerance}"
        )

    # -----------------------------------------------------------------
    @staticmethod
    def _load_yaml(path: str) -> tuple:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        waypoints = [
            (float(p[0]), float(p[1])) for p in data.get("waypoints", [])
        ]
        teleport_after = list(data.get("teleport_after_indices", []))
        return (waypoints, teleport_after)

    # -----------------------------------------------------------------
    def _local_to_world(self, lx: float, ly: float) -> Tuple[float, float]:
        """Convert local (odom) frame to Gazebo world frame."""
        wx = self.offset_x + math.cos(self.offset_yaw) * lx - math.sin(
            self.offset_yaw
        ) * ly
        wy = self.offset_y + math.sin(self.offset_yaw) * lx + math.cos(
            self.offset_yaw
        ) * ly
        return (wx, wy)

    # -----------------------------------------------------------------
    def _yaw_to_quaternion(self, yaw: float) -> Quaternion:
        q = Quaternion()
        q.x = 0.0
        q.y = 0.0
        q.z = math.sin(yaw / 2.0)
        q.w = math.cos(yaw / 2.0)
        return q

    # -----------------------------------------------------------------
    def _teleport_to(self, local_xy: Tuple[float, float]) -> bool:
        """Set ika_car pose in Gazebo to the given local (odom) position."""
        if not self._set_entity_state_client.wait_for_service(timeout_sec=2.0):
            self.get_logger().warn(
                f"SetEntityState service not available: {self.set_entity_state_service}"
            )
            return False

        lx, ly = local_xy
        wx, wy = self._local_to_world(lx, ly)
        self.get_logger().info(
            f"Teleporting: local=({lx:.2f},{ly:.2f}) -> world=({wx:.2f},{wy:.2f})"
        )

        # Yaw: face the next waypoint (wp_index+2) if any
        if self.wp_index + 2 < len(self.waypoints):
            nnx, nny = self.waypoints[self.wp_index + 2]
            yaw_local = math.atan2(nny - ly, nnx - lx)
            world_yaw = self.offset_yaw + yaw_local
        else:
            world_yaw = self.current_yaw + self.offset_yaw

        state = EntityState()
        state.name = "ika_car"
        state.reference_frame = "world"
        state.pose.position.x = float(wx)
        state.pose.position.y = float(wy)
        state.pose.position.z = float(self.current_z)  # mevcut yüksekliği koru (örn. 1 m parkur)
        state.pose.orientation = self._yaw_to_quaternion(world_yaw)
        state.twist.linear.x = 0.0
        state.twist.linear.y = 0.0
        state.twist.linear.z = 0.0
        state.twist.angular.x = 0.0
        state.twist.angular.y = 0.0
        state.twist.angular.z = 0.0

        req = SetEntityState.Request()
        req.state = state

        future = self._set_entity_state_client.call_async(req)
        rclpy.spin_until_future_complete(self, future, timeout_sec=3.0)
        if not future.done():
            self.get_logger().warn("SetEntityState call timed out.")
            return False
        result = future.result()
        ok = result.success if result else False
        if not ok:
            self.get_logger().warn(
                f"SetEntityState failed (success={getattr(result, 'success', None)})"
            )
        return ok

    # -----------------------------------------------------------------
    def _model_states_cb(self, msg: ModelStates):
        try:
            idx = msg.name.index("ika_car")
        except ValueError:
            # ika_car henüz spawn olmamış olabilir
            return

        pose = msg.pose[idx]
        x = pose.position.x
        y = pose.position.y
        z = pose.position.z
        self.current_z = z
        q = pose.orientation

        # yaw (world frame) from quaternion
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        yaw_world = math.atan2(siny, cosy)

        # initial offset (ilk pozisyonu (0,0) yap)
        if not self.offset_initialized:
            self.offset_x = x
            self.offset_y = y
            self.offset_yaw = yaw_world
            self.offset_initialized = True
            self.get_logger().info(
                "Initial pose offset set to "
                f"pos=({self.offset_x:.3f}, {self.offset_y:.3f}), "
                f"yaw={math.degrees(self.offset_yaw):.1f}°"
            )

        # position relative to first pose in world frame
        dx_world = x - self.offset_x
        dy_world = y - self.offset_y

        # rotate into body frame at spawn:
        # x_body: ileri, y_body: sol
        cos_a = math.cos(-self.offset_yaw)
        sin_a = math.sin(-self.offset_yaw)
        self.current_x = cos_a * dx_world - sin_a * dy_world
        self.current_y = sin_a * dx_world + cos_a * dy_world

        # yaw relative to initial heading
        self.current_yaw = normalize_angle(yaw_world - self.offset_yaw)

        self.pose_received = True

    # -----------------------------------------------------------------
    def _control(self):
        if not self.pose_received or not self.offset_initialized or not self.waypoints:
            return

        now_sec = self.get_clock().now().nanoseconds / 1e9

        # eğer belirli bir waypoint'te bekleme modundaysak
        if self.paused:
            if now_sec < self.pause_until:
                # beklerken aracı durdur
                self.cmd_pub.publish(Twist())
                if self.tick % 10 == 0:
                    remaining = self.pause_until - now_sec
                    self.get_logger().info(
                        f"Waiting at WP[{self.wp_index}] "
                        f"for {remaining:.1f} more seconds..."
                    )
                self.tick += 1
                return
            # bekleme süresi doldu, bir sonrakine geç
            self.paused = False
            self.wp_index += 1
            self.tick += 1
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
            # önce her durumda log yaz
            self.get_logger().info(
                f"✓ Reached WP[{self.wp_index}] (dist={dist:.2f}m)"
            )

            # ışınlanma: bu indexten sonra araç bir sonraki waypoint'e teleport edilir
            if (
                self.wp_index in self.teleport_after_indices
                and self.wp_index + 1 < len(self.waypoints)
            ):
                next_wp = self.waypoints[self.wp_index + 1]
                teleport_ok = self._teleport_to(next_wp)
                if teleport_ok:
                    self.get_logger().info(
                        f"Teleported to WP[{self.wp_index + 1}] "
                        f"({next_wp[0]:.2f}, {next_wp[1]:.2f}), continuing."
                    )
                    # Eski model_states'e güvenmemek için konumu hemen güncelle
                    self.current_x, self.current_y = next_wp[0], next_wp[1]
                else:
                    self.get_logger().warn(
                        "Teleport failed, skipping to next waypoint anyway."
                    )
                # Her durumda hedefi atla: bir sonraki waypoint'e (örn. [0,-29.5]) git,
                # böylece araç [21,-29.5]'e geri dönmez
                self.wp_index += 2
                self.tick += 1
                return

            # eğer bu waypoint'te bekleme tanımlıysa ve pozitif süre verilmişse
            if (
                self.pause_wp_index >= 0
                and self.pause_duration > 0.0
                and self.wp_index == self.pause_wp_index
            ):
                self.paused = True
                self.pause_until = now_sec + self.pause_duration
                self.get_logger().info(
                    f"Pausing at WP[{self.wp_index}] for "
                    f"{self.pause_duration:.1f} seconds."
                )
                # aracı durdur, bir sonraki kontrol turunda bekleme mantığı çalışacak
                self.cmd_pub.publish(Twist())
                self.tick += 1
                return

            # aksi halde klasik bir sonraki waypoint'e geç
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
