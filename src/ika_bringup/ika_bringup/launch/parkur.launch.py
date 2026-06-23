"""
IKA 2026 - Parkur + ika_car2 bringup.

Gazebo + parkur dunyasi (teknofest_parkur_u mesh + hareketli kayar engel
sliding_box) + ika_car2 araci. Arac, baslangic cone'unda spawn olur:
  x=29.344389, y=21.313248, yaw=-1.622705 ; base z=1.6 (tekerlekler ~1.1 yuzeye
  oturur: teker alti = base_z - 0.45).

Arac modeli: simulation/gazebo/models/ika_car2/ika_car2.urdf.xacro
  (silindir tekerlekler + cift diff-drive + 3 kamera + LIDAR + IMU + GPS).
Spawn pozu spawn_x/y/z/yaw argumanlari ile override edilebilir.
"""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_dir = get_package_share_directory("ika_bringup")
    gazebo_ros_dir = get_package_share_directory("gazebo_ros")

    # Workspace root (install/../.. → workspace root)
    ws_root = os.path.abspath(os.path.join(pkg_dir, "..", "..", "..", ".."))
    gazebo_models_dir = os.path.join(ws_root, "simulation", "gazebo", "models")
    gazebo_plugin_dir = os.path.join(ws_root, "install", "lib")

    # Ana parkur: sliding_obstacle.world (teknofest_parkur_u mesh + hareketli engel).
    default_world = os.path.join(
        ws_root, "simulation", "gazebo", "plugins", "sliding_obstacle",
        "worlds", "sliding_obstacle.world"
    )

    # ika_car2 model (xacro genisletilerek robot_description yapilir).
    urdf_xacro = os.path.join(
        ws_root, "simulation", "gazebo", "models", "ika_car2", "ika_car2.urdf.xacro"
    )

    gazebo_model_path = SetEnvironmentVariable(
        name="GAZEBO_MODEL_PATH",
        value=":".join(
            [
                gazebo_models_dir,
                "/usr/share/gazebo-11/models",
                os.environ.get("GAZEBO_MODEL_PATH", ""),
            ]
        ),
    )

    # sliding_box plugini (libsliding_obstacle_plugin.so) install/lib'ten yuklenir.
    gazebo_plugin_path = SetEnvironmentVariable(
        name="GAZEBO_PLUGIN_PATH",
        value=":".join(
            [
                gazebo_plugin_dir,
                os.environ.get("GAZEBO_PLUGIN_PATH", ""),
            ]
        ),
    )

    disable_model_db = SetEnvironmentVariable(
        name="GAZEBO_MODEL_DATABASE_URI",
        value="",
    )

    world_arg = DeclareLaunchArgument(
        "world",
        default_value=default_world,
        description="Gazebo world dosyasi (default: sliding_obstacle.world)",
    )

    gui_arg = DeclareLaunchArgument(
        "gui",
        default_value="true",
        description="gzclient GUI baslat. Wayland'da gzclient segfault verir -> gui:=false ile headless.",
    )

    # Baslangic cone pozu (GUI'den okunan Construction Cone). z=1.6 -> tekerlekler
    # ~1.1 yuzeye oturur (teker alti = base_z - 0.45).
    spawn_x = DeclareLaunchArgument("spawn_x", default_value="29.344389")
    spawn_y = DeclareLaunchArgument("spawn_y", default_value="21.313248")
    spawn_z = DeclareLaunchArgument("spawn_z", default_value="1.6")
    spawn_yaw = DeclareLaunchArgument("spawn_yaw", default_value="-1.622705")

    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(gazebo_ros_dir, "launch", "gazebo.launch.py")
        ),
        launch_arguments={
            "world": LaunchConfiguration("world"),
            "verbose": "true",
            "gui": LaunchConfiguration("gui"),
        }.items(),
    )

    robot_description = ParameterValue(Command(["xacro", " ", urdf_xacro]), value_type=str)

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description}],
    )

    spawn_car = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        name="spawn_ika_car2",
        output="screen",
        arguments=[
            "-entity", "ika_car2",
            "-topic", "robot_description",
            "-x", LaunchConfiguration("spawn_x"),
            "-y", LaunchConfiguration("spawn_y"),
            "-z", LaunchConfiguration("spawn_z"),
            "-R", "0.0",
            "-P", "0.0",
            "-Y", LaunchConfiguration("spawn_yaw"),
        ],
    )

    return LaunchDescription(
        [
            world_arg,
            gui_arg,
            spawn_x,
            spawn_y,
            spawn_z,
            spawn_yaw,
            gazebo_model_path,
            gazebo_plugin_path,
            disable_model_db,
            gazebo,
            robot_state_publisher,
            spawn_car,
        ]
    )
