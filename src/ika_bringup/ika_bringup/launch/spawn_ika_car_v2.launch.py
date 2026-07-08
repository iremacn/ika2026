import os

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    SetEnvironmentVariable,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    """IKA v2 aracini Gazebo GUI'da acar (surmeye hazir).

    Bu launch ika_bringup'in colcon ile kurulmus olmasina BAGLI DEGILDIR;
    workspace kokunu kendi dosya konumundan bulur. Yani sadece ROS source
    edilmis olmasi yeter:

      source /opt/ros/humble/setup.bash
      ros2 launch <bu-dosyanin-tam-yolu>/spawn_ika_car_v2.launch.py

    Varsayilan dunya: bos dunya (zemin + gunes) - araci izole test icin.
    Parkurda denemek:
      ... spawn_ika_car_v2.launch.py world:=<ws>/simulation/gazebo/worlds/ika_parkur_demo.world

    Surmek (ayri terminal):
      ros2 topic pub /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.5}}" -r 10
    """
    gazebo_ros_dir = get_package_share_directory("gazebo_ros")

    # Workspace koku: bu dosya .../ika2026/src/ika_bringup/ika_bringup/launch/
    # konumunda; 4 ust dizin -> ika2026 (ws_root). realpath ile symlink cozulur.
    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    gazebo_models_dir = os.path.join(ws_root, "simulation", "gazebo", "models")
    gazebo_plugin_dir = os.path.join(ws_root, "install", "lib")

    default_world = "/usr/share/gazebo-11/worlds/empty.world"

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

    # gazebo.launch.py hem gzserver hem gzclient (GUI) baslatir
    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(gazebo_ros_dir, "launch", "gazebo.launch.py")
        ),
        launch_arguments={
            "world": LaunchConfiguration("world"),
            "verbose": "true",
        }.items(),
    )

    urdf_xacro = os.path.join(
        gazebo_models_dir, "ika_car_v2", "ika_car_v2.urdf.xacro"
    )
    robot_description = ParameterValue(
        Command(["xacro", " ", urdf_xacro, " enable_cameras:=", LaunchConfiguration("enable_cameras", default="true")]), value_type=str
    )

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description}],
    )

    # Spawn: en alttaki tekerlek base_link'in ~0.40 m altinda; z=0.45 -> kucuk dusus
    spawn_car = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        name="spawn_ika_car_v2",
        output="screen",
        arguments=[
            "-entity", "ika_car_v2",
            "-topic", "robot_description",
            "-x", LaunchConfiguration("spawn_x"),
            "-y", LaunchConfiguration("spawn_y"),
            "-z", LaunchConfiguration("spawn_z"),
            "-Y", LaunchConfiguration("spawn_yaw"),
        ],
    )

    # URDF LIDAR'i /scan_raw yayinlar (f503d41+); /scan'i BU node uretir.
    # Gate olmadan Nav2/SLAM/tracker /scan'i hic goremez.
    scan_gate = Node(
        package="ika_bringup", executable="scan_pitch_gate",
        name="scan_pitch_gate", output="screen",
        parameters=[{"use_sim_time": True}, {"pitch_threshold_deg": 7.0}],
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("world", default_value=default_world),
            DeclareLaunchArgument("spawn_x", default_value="0.0"),
            DeclareLaunchArgument("spawn_y", default_value="0.0"),
            DeclareLaunchArgument("spawn_z", default_value="0.45"),
            DeclareLaunchArgument("spawn_yaw", default_value="0.0"),
            gazebo_model_path,
            gazebo_plugin_path,
            disable_model_db,
            gazebo,
            robot_state_publisher,
            spawn_car,
            scan_gate,
        ]
    )
