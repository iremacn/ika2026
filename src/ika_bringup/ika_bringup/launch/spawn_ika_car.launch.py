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

    # World secimi - launch argumani ile degistirilebilir.
    # Varsayilan: ika_parkur_demo.world (ADR-004 tabela/engel kapsami).
    # Eski legacy: simulation/gazebo/plugins/sliding_obstacle/worlds/sliding_obstacle.world
    default_world = os.path.join(
        ws_root, "simulation", "gazebo", "worlds", "ika_parkur_demo.world"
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
        description="Gazebo world dosyasi (default: ika_parkur_demo.world)",
    )

    gui_arg = DeclareLaunchArgument(
        "gui",
        default_value="true",
        description="gzclient GUI baslat. Wayland kutularinda gzclient segfault verir -> gui:=false ile headless calistir (gzserver + RViz).",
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

    # Robot description from xacro (expand macros so mesh_scale is numeric)
    urdf_xacro = os.path.join(
        ws_root, "simulation", "gazebo", "models", "ika_car", "ika_car.urdf.xacro"
    )

    # Use Command substitution to run xacro and wrap result as a string parameter
    robot_description = ParameterValue(Command(["xacro", " ", urdf_xacro]), value_type=str)

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description}],
    )

    # NOTE: defaults assume the flat DEMO world (ground at z=0).
    # For ika_parkur_full.world the track surface is ~1.10 m up, so pass:
    #   spawn_x:=29.21 spawn_y:=22.31 spawn_z:=1.8   (1.6 to rest exactly)
    # otherwise the car spawns ~1.4 m UNDER the track surface.
    spawn_x = DeclareLaunchArgument("spawn_x", default_value="0.0")
    spawn_y = DeclareLaunchArgument("spawn_y", default_value="0.0")
    spawn_z = DeclareLaunchArgument("spawn_z", default_value="0.2")
    spawn_yaw = DeclareLaunchArgument("spawn_yaw", default_value="0.0")

    spawn_car = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        name="spawn_ika_car",
        output="screen",
        arguments=[
            "-entity", "ika_car",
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
