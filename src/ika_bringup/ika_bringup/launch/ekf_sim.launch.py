import os

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    """Sim icin odom-EKF (robot_localization).

    Girdi:  /odom (enkoder) + /imu/data (IMU)
    Cikti:  /odometry/filtered + TF: odom -> base_link
    Config: src/ika_sensor/config/ekf.yaml  (ekf_filter_node_odom bolumu)

    Kullanim (workspace source edilmis olmali):
      source /opt/ros/humble/setup.bash
      source install/setup.bash
      ros2 launch ika_bringup ekf_sim.launch.py

    NOT: use_sim_time=true - Gazebo /clock kullanir, TF zaman damgalari
    uyumlu olsun diye sart. spawn launch'i ayri terminalde calisiyor olmali.
    """
    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    ekf_config = os.path.join(ws_root, "src", "ika_sensor", "config", "ekf.yaml")

    return LaunchDescription(
        [
            Node(
                package="robot_localization",
                executable="ekf_node",
                name="ekf_filter_node_odom",
                output="screen",
                # two_d_mode=True: yer araci, Z olcumu yok -> 3D modda Z kayar.
                # 2D'de Z/roll/pitch sabit, drift biter. (Gercek-arac ekf.yaml
                # 3D kaliyor; burada sadece sim icin override.)
                parameters=[ekf_config, {"use_sim_time": True, "two_d_mode": True}],
            ),
        ]
    )
