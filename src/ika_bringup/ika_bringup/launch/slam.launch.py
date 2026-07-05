import os

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    """Sim icin SLAM (slam_toolbox online async) - harita cikarma.

    Girdi:  /scan (LIDAR) + TF odom->base_link (EKF)
    Cikti:  /map (occupancy grid) + TF map->odom
    Config: src/ika_navigation/config/slam_params.yaml (mode: mapping)

    Kullanim sirasi (3 terminal, hepsinde: source /opt/ros/humble/setup.bash
    && source install/setup.bash):
      1) ros2 launch ika_bringup spawn_ika_car_v2_parkur.launch.py   (Gazebo+arac)
      2) ros2 launch ika_bringup ekf_sim.launch.py                   (odom->base_link)
      3) ros2 launch ika_bringup slam.launch.py                      (bu - harita)

    Sonra araci yavasca parkurda gezdir (cmd_vel), RViz'de haritayi izle,
    bitince kaydet:
      ros2 run nav2_map_server map_saver_cli -f ~/Desktop/ika2026/maps/<isim>

    NOT: use_sim_time=true sart (Gazebo /clock). SLAM'i tekrar baslatmak
    haritayi sifirdan baslatir - ayri parkur icin bu istenen davranistir.
    """
    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    slam_config = os.path.join(
        ws_root, "src", "ika_navigation", "config", "slam_params.yaml"
    )

    return LaunchDescription(
        [
            Node(
                package="slam_toolbox",
                executable="async_slam_toolbox_node",
                name="slam_toolbox",
                output="screen",
                parameters=[slam_config, {"use_sim_time": True}],
            ),
        ]
    )
