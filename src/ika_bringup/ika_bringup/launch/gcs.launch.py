"""IKA 2026 — Yer Kontrol İstasyonu (GCS) launch.

Operatör PC'sinde (veya Jetson'da) çalışır; web tabanlı operatör konsolunu
(gcs/index.html) ROS 2'ye bağlar:

  - rosbridge_server (websocket, :9090) — topic pub/sub köprüsü (GCS bunu konuşur)
  - web_video_server (:8080)           — kamera topic'lerini MJPEG akışına çevirir
  - http.server (:8899)                — statik GCS sayfasını servis eder

Kullanım:
  ros2 launch ika_bringup gcs.launch.py
  # sonra tarayıcida:  http://<jetson-ip>:8899/index.html  -> "Bağlan"

Not: rosbridge_suite + web_video_server apt paketleri gerekir
(scripts/install_deps.sh ile kurulur). GCS salt görüntüleme + insan-elinde-yetki
modelidir; §7.7 BYS ile çelişmez, ağ kesintisinde araç fail-safe zincirine düşer.
"""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    gcs_dir = LaunchConfiguration("gcs_dir")
    bridge_port = LaunchConfiguration("bridge_port")
    http_port = LaunchConfiguration("http_port")

    return LaunchDescription([
        DeclareLaunchArgument(
            "gcs_dir",
            default_value=os.path.expanduser("~/ika2026/gcs"),
            description="Statik GCS dosyalarinin (index.html) bulundugu klasor"),
        DeclareLaunchArgument("bridge_port", default_value="9090"),
        DeclareLaunchArgument("http_port", default_value="8899"),

        # 1) rosbridge websocket — GCS <-> ROS 2 topic kopru
        Node(
            package="rosbridge_server",
            executable="rosbridge_websocket",
            name="rosbridge_websocket",
            output="screen",
            parameters=[{"port": bridge_port}],
        ),

        # 2) web_video_server — /camera/*/image_raw -> MJPEG (:8080/stream?topic=...)
        Node(
            package="web_video_server",
            executable="web_video_server",
            name="web_video_server",
            output="screen",
        ),

        # 3) statik GCS sayfasi
        ExecuteProcess(
            cmd=["python3", "-m", "http.server", http_port,
                 "--directory", gcs_dir],
            output="screen",
            name="gcs_http",
        ),
    ])
