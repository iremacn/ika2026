import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from ament_index_python.packages import get_package_share_directory

from launch_ros.actions import Node


def generate_launch_description():
    pkg_dir = get_package_share_directory("ika_bringup")
    control_dir = get_package_share_directory("ika_control")
    enable_image_capture = LaunchConfiguration("enable_image_capture")
    output_dir = LaunchConfiguration("output_dir")

    # Include spawn + Gazebo launch
    spawn_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_dir, "launch", "spawn_ika_car.launch.py")
        )
    )

    # Veri toplama surusunde FSM yoktur. Yine de /cmd_vel'in tek sahibi
    # arbiter'dir; waypoint kaynagi acik bir opt-in ile secilir.
    control_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(control_dir, "launch", "control.launch.py")
        ),
        launch_arguments={
            "use_sim_time": "true",
            "enable_motor_bridge": "false",
            "allow_manual_without_fsm": "false",
            "allow_navigation_without_fsm": "true",
        }.items(),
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
    # image_capture varsayilan olarak /camera/front/image_raw dinler; ika_car_v2
    # (f03f6fb) bu topic'i dogrudan yayinlar -> remap GEREKSIZ. Eski
    # /front_camera/image_raw remap'i (silinmis topic) 0 kare kaydediyordu.
    image_capture = Node(
        package="ika_bringup",
        executable="image_capture",
        name="image_capture",
        output="screen",
        parameters=[
            {
                "max_images": 4000,
                "output_dir": output_dir,
            }
        ],
        condition=IfCondition(enable_image_capture),
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "enable_image_capture", default_value="true"),
            DeclareLaunchArgument(
                "output_dir", default_value="/tmp/ika_dataset",
                description="JPG ve labels.csv cikis klasoru"),
            spawn_launch,
            control_launch,
            waypoint_follower,
            image_capture,
        ]
    )
