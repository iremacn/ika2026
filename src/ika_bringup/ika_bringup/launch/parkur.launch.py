"""
IKA 2026 - Parkur dunyasi bringup (ARAC YOK).

Gazebo + parkur dunyasini (teknofest_parkur_u mesh + hareketli kayar engel
sliding_box) acar. ARAC SIMULASYONDAN TAMAMEN KALDIRILDI: bu launch artik
robot_description yayinlamaz, spawn_entity cagirmaz; sahnede yalniz parkur ve
kayar engel bulunur.

Yeni bir arac eklemek istendiginde:
  1. Model dosyasini simulation/gazebo/models/ika_car/ika_car.urdf.xacro'ya koy.
  2. Buraya robot_state_publisher (xacro -> robot_description) + gazebo_ros
     spawn_entity node'u ekle (eski uygulama icin bu dosyanin git gecmisine bak:
     spawn_ika_car.launch.py).
"""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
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

    return LaunchDescription(
        [
            world_arg,
            gui_arg,
            gazebo_model_path,
            gazebo_plugin_path,
            disable_model_db,
            gazebo,
        ]
    )
