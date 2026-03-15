import os

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from ament_index_python.packages import get_package_share_directory

from launch_ros.actions import Node


def generate_launch_description():
    pkg_dir = get_package_share_directory("ika_bringup")

    # Include spawn + Gazebo launch
    spawn_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_dir, "launch", "spawn_ika_car.launch.py")
        )
    )

    # Waypoint follower node
    waypoints_file = os.path.join(pkg_dir, "config", "waypoints.yaml")
    waypoint_follower = Node(
        package="ika_bringup",
        executable="waypoint_follower",
        name="waypoint_follower",
        output="screen",
        parameters=[
            {
                "waypoints_file": waypoints_file,
                "lookahead_distance": 1.0,
                "linear_speed": 0.5,
                # Positive trim = hafif sola, negatif = hafif sağa dönüş
                "steering_trim": -0.01,
                # [opsiyonel] Belirli bir waypoint'te bekleme:
                # - pause_waypoint_index: bekleme yapılacak waypoint index'i (0-bazlı)
                # - pause_duration: bekleme süresi (saniye)
                #
                # Örneğin mevcut listede [5, -9.5] waypoint'i 10. sırada ise (0-bazlı index 9),
                # aşağıdaki iki parametre ile 5 saniye bekleyip sonra devam eder:
                "pause_waypoint_index": 10,
                "pause_duration": 20.0,
            }
        ],
    )

    # Image capture node
    # Default output_dir is ~/Desktop/ika2026/datasets; allow override if desired
    # Gazebo camera plugin often publishes as /front_camera/image_raw; remap so we get images
    image_capture = Node(
        package="ika_bringup",
        executable="image_capture",
        name="image_capture",
        output="screen",
        parameters=[
            {
                "max_images": 4000,
            }
        ],
        remappings=[
            ("/camera/image_raw", "/front_camera/image_raw"),
        ],
    )

    return LaunchDescription(
        [
            spawn_launch,
            waypoint_follower,
            # image_capture,  # Fotoğraf çekmeyi kapatmak için bu satırı yorumda bırakın
        ]
    )

