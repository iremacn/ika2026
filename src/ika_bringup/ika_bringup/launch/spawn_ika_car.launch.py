import os

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command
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

    # Use the existing Gazebo world that already includes teknofest_parkur_u
    # and the sliding obstacle:
    #   simulation/gazebo/plugins/sliding_obstacle/worlds/sliding_obstacle.world
    world_file = os.path.join(
        ws_root,
        "simulation",
        "gazebo",
        "plugins",
        "sliding_obstacle",
        "worlds",
        "sliding_obstacle.world",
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

    # wheel_brake plugin'i (libwheel_brake_plugin.so) install/wheel_brake/lib'e
    # kurulur -> onu da GAZEBO_PLUGIN_PATH'e ekle (rampada fren = kayma onleme).
    wheel_brake_plugin_dir = os.path.join(
        ws_root, "install", "wheel_brake", "lib")
    gazebo_plugin_path = SetEnvironmentVariable(
        name="GAZEBO_PLUGIN_PATH",
        value=":".join(
            [
                gazebo_plugin_dir,
                wheel_brake_plugin_dir,
                os.environ.get("GAZEBO_PLUGIN_PATH", ""),
            ]
        ),
    )

    disable_model_db = SetEnvironmentVariable(
        name="GAZEBO_MODEL_DATABASE_URI",
        value="",
    )

    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(gazebo_ros_dir, "launch", "gazebo.launch.py")
        ),
        launch_arguments={"world": world_file, "verbose": "true"}.items(),
    )

    # Robot description from xacro (v2 arac modeli)
    urdf_xacro = os.path.join(
        ws_root, "simulation", "gazebo", "models", "ika_car_v2", "ika_car_v2.urdf.xacro"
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

    spawn_car = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        name="spawn_ika_car",
        output="screen",
        arguments=[
            "-entity",
            "ika_car_v2",
            "-topic",
            "robot_description",
            "-x",
            "29.275480",
            "-y",
            "18.876616",
            "-z",
            "1.880074",
            "-R",
            "-0.000031",
            "-P",
            "0.027901",
            "-Y",
            "-1.530030",
        ],
    )

    # URDF LIDAR'i /scan_raw yayinlar (f503d41+); /scan'i BU node uretir.
    # Gate olmadan Nav2/SLAM/tracker /scan'i hic goremez.
    scan_gate = Node(
        package="ika_bringup",
        executable="scan_pitch_gate",
        name="scan_pitch_gate",
        output="screen",
        parameters=[{"use_sim_time": True}, {"pitch_threshold_deg": 7.0}],
    )

    return LaunchDescription(
        [
            gazebo_model_path,
            gazebo_plugin_path,
            disable_model_db,
            gazebo,
            robot_state_publisher,
            spawn_car,
            scan_gate,
        ]
    )
