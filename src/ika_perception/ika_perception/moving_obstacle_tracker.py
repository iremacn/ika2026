#!/usr/bin/env python3
"""moving_obstacle_tracker — ADR-003 LIDAR tabanlı kayar engel algılayıcı.

Şartname §6.8: 1m genişlik, ±20 cm/s yatay git-gel hareket, Aşama 6'da yolu keser.

Pipeline:
    LaserScan (RPLIDAR S2, 10 Hz)
      → kartezyen dönüşüm + range filtresi
      → DBSCAN cluster
      → cluster genişlik filtresi (0.8m..1.2m)
      → Kalman tracker (cluster centroid + velocity)
      → velocity filtresi (0.1 m/s..0.5 m/s)
      → /perception/moving_obstacle (PoseStamped + TwistStamped)
      → /perception/moving_obstacle/marker (RViz görsel)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import rclpy
from geometry_msgs.msg import PoseStamped, TwistStamped, Vector3
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool
from visualization_msgs.msg import Marker

try:
    from sklearn.cluster import DBSCAN
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


@dataclass
class Track:
    """Tek bir cluster'ın zamansal takip durumu (sabit hızlı Kalman)."""
    track_id: int
    x: float          # m
    y: float          # m
    vx: float = 0.0   # m/s
    vy: float = 0.0   # m/s
    width: float = 0.0
    last_update: float = 0.0
    age: int = 0
    missed: int = 0
    history: list[tuple[float, float, float]] = field(default_factory=list)


class MovingObstacleTracker(Node):
    def __init__(self) -> None:
        super().__init__("moving_obstacle_tracker")

        # --- Parametreler (ADR-003 default'ları) -----------------------------
        self.declare_parameter("scan_topic", "/scan")
        self.declare_parameter("min_range_m", 0.5)
        self.declare_parameter("max_range_m", 12.0)
        self.declare_parameter("dbscan_eps_m", 0.20)
        self.declare_parameter("dbscan_min_samples", 4)
        self.declare_parameter("min_width_m", 0.8)
        self.declare_parameter("max_width_m", 1.2)
        self.declare_parameter("min_speed_mps", 0.10)
        self.declare_parameter("max_speed_mps", 0.50)
        self.declare_parameter("track_max_distance_m", 0.6)
        self.declare_parameter("track_max_missed", 5)
        self.declare_parameter("kalman_alpha", 0.6)
        self.declare_parameter("publish_marker", True)
        self.declare_parameter("frame_id", "base_link")

        self.scan_topic = self.get_parameter("scan_topic").value
        self.min_range = self.get_parameter("min_range_m").value
        self.max_range = self.get_parameter("max_range_m").value
        self.eps = self.get_parameter("dbscan_eps_m").value
        self.min_samples = self.get_parameter("dbscan_min_samples").value
        self.min_width = self.get_parameter("min_width_m").value
        self.max_width = self.get_parameter("max_width_m").value
        self.min_speed = self.get_parameter("min_speed_mps").value
        self.max_speed = self.get_parameter("max_speed_mps").value
        self.assoc_dist = self.get_parameter("track_max_distance_m").value
        self.max_missed = self.get_parameter("track_max_missed").value
        self.alpha = self.get_parameter("kalman_alpha").value
        self.publish_marker = self.get_parameter("publish_marker").value
        self.frame_id = self.get_parameter("frame_id").value

        # --- Durum ----------------------------------------------------------
        self.tracks: dict[int, Track] = {}
        self.next_track_id = 0
        self.prev_stamp: float | None = None

        # --- ROS arayüzü ----------------------------------------------------
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(LaserScan, self.scan_topic, self.on_scan, qos)
        self.pub_pose = self.create_publisher(
            PoseStamped, "/perception/moving_obstacle", 10
        )
        self.pub_twist = self.create_publisher(
            TwistStamped, "/perception/moving_obstacle/velocity", 10
        )
        self.pub_detected = self.create_publisher(
            Bool, "/perception/moving_obstacle/detected", 10
        )
        if self.publish_marker:
            self.pub_marker = self.create_publisher(
                Marker, "/perception/moving_obstacle/marker", 10
            )

        if not HAS_SKLEARN:
            self.get_logger().warn(
                "sklearn yok — saf-numpy fallback DBSCAN kullanılacak (yavaş)"
            )

        self.get_logger().info(
            f"moving_obstacle_tracker hazır | scan={self.scan_topic} "
            f"width={self.min_width:.1f}-{self.max_width:.1f}m "
            f"speed={self.min_speed:.2f}-{self.max_speed:.2f}m/s"
        )

    # ----------------------------------------------------------------------
    # Ana callback
    # ----------------------------------------------------------------------
    def on_scan(self, msg: LaserScan) -> None:
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        dt = (stamp - self.prev_stamp) if self.prev_stamp else 0.1
        self.prev_stamp = stamp

        points = self._scan_to_xy(msg)
        if len(points) < self.min_samples:
            self._publish_not_detected(msg.header)
            return

        clusters = self._dbscan(points)
        candidates = self._extract_candidates(clusters, points)
        self._update_tracks(candidates, dt, stamp)
        self._prune_tracks()

        moving = self._select_moving_track()
        if moving is None:
            self._publish_not_detected(msg.header)
            return

        self._publish_detected(moving, msg.header)

    # ----------------------------------------------------------------------
    # Scan → kartezyen
    # ----------------------------------------------------------------------
    def _scan_to_xy(self, msg: LaserScan) -> np.ndarray:
        ranges = np.asarray(msg.ranges, dtype=np.float32)
        angles = msg.angle_min + np.arange(len(ranges)) * msg.angle_increment
        valid = (
            np.isfinite(ranges)
            & (ranges >= self.min_range)
            & (ranges <= self.max_range)
        )
        x = ranges[valid] * np.cos(angles[valid])
        y = ranges[valid] * np.sin(angles[valid])
        return np.column_stack([x, y])

    # ----------------------------------------------------------------------
    # Cluster
    # ----------------------------------------------------------------------
    def _dbscan(self, points: np.ndarray) -> np.ndarray:
        if HAS_SKLEARN:
            db = DBSCAN(eps=self.eps, min_samples=self.min_samples).fit(points)
            return db.labels_
        return self._dbscan_fallback(points)

    def _dbscan_fallback(self, points: np.ndarray) -> np.ndarray:
        n = len(points)
        labels = -np.ones(n, dtype=np.int32)
        cluster_id = 0
        eps_sq = self.eps * self.eps
        for i in range(n):
            if labels[i] != -1:
                continue
            d = np.sum((points - points[i]) ** 2, axis=1)
            neighbors = np.where(d < eps_sq)[0]
            if len(neighbors) < self.min_samples:
                continue
            labels[neighbors] = cluster_id
            cluster_id += 1
        return labels

    def _extract_candidates(
        self, labels: np.ndarray, points: np.ndarray
    ) -> list[tuple[float, float, float]]:
        candidates: list[tuple[float, float, float]] = []
        for cid in set(labels.tolist()):
            if cid == -1:
                continue
            mask = labels == cid
            cluster = points[mask]
            if len(cluster) < self.min_samples:
                continue
            cx, cy = float(cluster[:, 0].mean()), float(cluster[:, 1].mean())
            width = float(
                np.linalg.norm(cluster.max(axis=0) - cluster.min(axis=0))
            )
            if not (self.min_width <= width <= self.max_width):
                continue
            candidates.append((cx, cy, width))
        return candidates

    # ----------------------------------------------------------------------
    # Tracking (sabit hızlı, alpha-beta yumuşatmalı)
    # ----------------------------------------------------------------------
    def _update_tracks(
        self,
        candidates: list[tuple[float, float, float]],
        dt: float,
        stamp: float,
    ) -> None:
        if dt <= 0:
            return

        # P1-1: Hiz, predict ONCESI gercek pozisyona gore olculmeli. Eski kod
        # predict sonrasi (tr.x += tr.vx*dt) tr.x'e gore vx_meas hesapliyordu;
        # bu, gercek hizi degil predict residual'ini olcer ve sabit-hizli
        # harekette vx'i sistematik DUSUK tahmin eder. Sartname §6.8 kayar engel
        # penceresi (0.10-0.50 m/s) dar oldugundan slider 'hareketsiz' sanilip
        # kacirilabilirdi. prev_pos ile gercek yer degistirme uzerinden olcuyoruz.
        prev_pos = {tid: (tr.x, tr.y) for tid, tr in self.tracks.items()}

        for tr in self.tracks.values():
            tr.x += tr.vx * dt
            tr.y += tr.vy * dt
            tr.missed += 1

        used = set()
        for cx, cy, width in candidates:
            best_id, best_d = None, self.assoc_dist
            for tid, tr in self.tracks.items():
                if tid in used:
                    continue
                d = math.hypot(tr.x - cx, tr.y - cy)
                if d < best_d:
                    best_d, best_id = d, tid

            if best_id is not None:
                tr = self.tracks[best_id]
                # Hiz olcumu predict ONCESI pozisyona gore (P1-1).
                px, py = prev_pos[best_id]
                vx_meas = (cx - px) / dt
                vy_meas = (cy - py) / dt
                tr.vx = self.alpha * tr.vx + (1 - self.alpha) * vx_meas
                tr.vy = self.alpha * tr.vy + (1 - self.alpha) * vy_meas
                tr.x, tr.y = cx, cy
                tr.width = width
                tr.last_update = stamp
                tr.age += 1
                tr.missed = 0
                tr.history.append((stamp, cx, cy))
                if len(tr.history) > 30:
                    tr.history.pop(0)
                used.add(best_id)
            else:
                tid = self.next_track_id
                self.next_track_id += 1
                self.tracks[tid] = Track(
                    track_id=tid, x=cx, y=cy, width=width, last_update=stamp,
                    history=[(stamp, cx, cy)],
                )

    def _prune_tracks(self) -> None:
        dead = [tid for tid, tr in self.tracks.items() if tr.missed > self.max_missed]
        for tid in dead:
            del self.tracks[tid]

    # ----------------------------------------------------------------------
    # Moving teyidi
    # ----------------------------------------------------------------------
    def _select_moving_track(self) -> Track | None:
        best: tuple[float, Track] | None = None
        for tr in self.tracks.values():
            if tr.age < 3:
                continue
            speed = math.hypot(tr.vx, tr.vy)
            if not (self.min_speed <= speed <= self.max_speed):
                continue
            if best is None or speed > best[0]:
                best = (speed, tr)
        return best[1] if best else None

    # ----------------------------------------------------------------------
    # Yayın
    # ----------------------------------------------------------------------
    def _publish_detected(self, tr: Track, header) -> None:
        pose = PoseStamped()
        pose.header.stamp = header.stamp
        pose.header.frame_id = self.frame_id
        pose.pose.position.x = tr.x
        pose.pose.position.y = tr.y
        pose.pose.position.z = 0.0
        pose.pose.orientation.w = 1.0
        self.pub_pose.publish(pose)

        twist = TwistStamped()
        twist.header = pose.header
        twist.twist.linear = Vector3(x=tr.vx, y=tr.vy, z=0.0)
        self.pub_twist.publish(twist)

        self.pub_detected.publish(Bool(data=True))

        if self.publish_marker:
            self._publish_marker(tr, header)

    def _publish_not_detected(self, header) -> None:
        self.pub_detected.publish(Bool(data=False))

    def _publish_marker(self, tr: Track, header) -> None:
        m = Marker()
        m.header.stamp = header.stamp
        m.header.frame_id = self.frame_id
        m.ns = "moving_obstacle"
        m.id = tr.track_id
        m.type = Marker.CUBE
        m.action = Marker.ADD
        m.pose.position.x = tr.x
        m.pose.position.y = tr.y
        m.pose.position.z = 0.5
        m.pose.orientation.w = 1.0
        m.scale.x = max(tr.width, 0.5)
        m.scale.y = 0.2
        m.scale.z = 1.0
        m.color.r, m.color.g, m.color.b, m.color.a = 1.0, 0.4, 0.0, 0.8
        m.lifetime.sec = 1
        self.pub_marker.publish(m)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = MovingObstacleTracker()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
