"""RViz 'Publish Point' tiklamalarini bir waypoint YAML dosyasina kaydeder.

Amac: kullanici parkur rotasini RViz'de GORSEL olarak tiklayarak tanimlasin;
her tiklama /clicked_point (geometry_msgs/PointStamped) olarak gelir ve hemen
YAML'a yazilir (cokme olsa bile noktalar kaybolmaz).

Kaydedilen YAML sonra nav2_route_follower ile Nav2 FollowWaypoints action'ina
gonderilir. Sadece (x, y) kaydedilir; yon (yaw) follower'da ardisik noktalardan
otomatik hesaplanir.

Kullanim:
  ros2 run ika_bringup waypoint_recorder --ros-args -p out_file:=<yol>.yaml
Sonra RViz'de ust cubuktaki 'Publish Point' aracini sec ve rotayi sirayla
tikla. Her tiklama terminalde ve dosyada gorunur. Bitince Ctrl+C.
"""

import os

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PointStamped

import yaml


class WaypointRecorder(Node):
    def __init__(self):
        super().__init__("waypoint_recorder")

        self.declare_parameter("out_file", "")
        self.declare_parameter("parkur", "")
        self.declare_parameter("frame_id", "map")

        out = self.get_parameter("out_file").get_parameter_value().string_value
        parkur = self.get_parameter("parkur").get_parameter_value().string_value
        if not out:
            # parkur verildiyse maps/waypoints_<parkur>.yaml; yoksa ana_parkur.
            name = parkur if parkur else "ana"
            out = os.path.expanduser(
                f"~/Desktop/ika2026/maps/waypoints_{name}_parkur.yaml"
            )
        self.out_file = os.path.expanduser(out)
        self.frame_id = (
            self.get_parameter("frame_id").get_parameter_value().string_value
        )

        self.waypoints = []
        # Varsa mevcut dosyadan devam et (uzerine ekleme yerine sifirdan
        # baslamak istersen dosyayi once sil).
        if os.path.exists(self.out_file):
            try:
                with open(self.out_file) as f:
                    data = yaml.safe_load(f) or {}
                for wp in data.get("waypoints", []):
                    self.waypoints.append((float(wp["x"]), float(wp["y"])))
                if self.waypoints:
                    self.get_logger().info(
                        f"Mevcut {len(self.waypoints)} waypoint yuklendi "
                        f"(uzerine eklenecek): {self.out_file}"
                    )
            except Exception as exc:  # noqa: BLE001
                self.get_logger().warn(f"Mevcut dosya okunamadi: {exc}")

        self.create_subscription(
            PointStamped, "/clicked_point", self._on_click, 10
        )

        self.get_logger().info(
            "Waypoint recorder hazir. RViz'de 'Publish Point' ile rotayi "
            f"sirayla tikla. Cikti: {self.out_file}"
        )

    def _on_click(self, msg: PointStamped):
        x = float(msg.point.x)
        y = float(msg.point.y)
        self.waypoints.append((x, y))
        idx = len(self.waypoints) - 1
        self.get_logger().info(
            f"WP[{idx}] eklendi: ({x:.3f}, {y:.3f})  [frame={msg.header.frame_id}]"
        )
        self._save()

    def _save(self):
        os.makedirs(os.path.dirname(self.out_file), exist_ok=True)
        data = {
            "frame_id": self.frame_id,
            "waypoints": [{"x": round(x, 3), "y": round(y, 3)}
                          for x, y in self.waypoints],
        }
        tmp = self.out_file + ".tmp"
        with open(tmp, "w") as f:
            yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)
        os.replace(tmp, self.out_file)


def main():
    rclpy.init()
    node = WaypointRecorder()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.get_logger().info(
            f"Toplam {len(node.waypoints)} waypoint kaydedildi: {node.out_file}"
        )
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
