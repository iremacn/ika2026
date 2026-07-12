import os

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    SetEnvironmentVariable,
    TimerAction,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    """IKA v2 aracini TEKNOFEST parkurunda (sliding_obstacle.world) acar.

    Bu launch ika_bringup'in colcon ile kurulmus olmasina bagli degildir;
    workspace kokunu kendi dosya konumundan bulur:

      source /opt/ros/humble/setup.bash
      ros2 launch <bu-dosyanin-tam-yolu>/spawn_ika_car_v2_parkur.launch.py

    Surmek (ayri terminal):
      ros2 topic pub /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.5}}" -r 10

    Spawn noktasi parkurun baslangici icin ayarli. Araba havada/gomulu
    kaliyorsa spawn_z'yi degistir:
      ... spawn_ika_car_v2_parkur.launch.py spawn_z:=2.0
    """
    gazebo_ros_dir = get_package_share_directory("gazebo_ros")

    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    gazebo_models_dir = os.path.join(ws_root, "simulation", "gazebo", "models")
    # Hareketli engel (libsliding_obstacle_plugin.so) + tekerlek freni
    # (libwheel_brake_plugin.so) plugin'leri buraya kurulur.
    gazebo_plugin_dirs = [
        os.path.join(ws_root, "install", "sliding_obstacle", "lib"),
        os.path.join(ws_root, "install", "wheel_brake", "lib"),
        os.path.join(ws_root, "install", "lib"),
    ]

    # Parkuru iceren world (teknofest_parkur_u + hareketli engel)
    parkur_world = os.path.join(
        ws_root, "simulation", "gazebo", "plugins",
        "sliding_obstacle", "worlds", "sliding_obstacle.world",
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
            gazebo_plugin_dirs + [os.environ.get("GAZEBO_PLUGIN_PATH", "")]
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
        parameters=[{"robot_description": robot_description, "use_sim_time": True}],
    )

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

    # LIDAR ham cikisi /scan_raw -> IMU pitch filtresi -> /scan. Arac egilince
    # (dik engel/rampa) zemin-halka artefaktini bastirir. /scan'i BU node urettigi
    # icin daima calismali; spawn ile birlikte baslar.
    scan_gate = Node(
        package="ika_bringup", executable="scan_pitch_gate",
        name="scan_pitch_gate", output="screen",
        parameters=[{"use_sim_time": True}, {"pitch_threshold_deg": 7.0}],
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("world", default_value=parkur_world),
            # ANA PARKUR baslangic noktasi (kullanici ile dogrulanmis sabit konum)
            DeclareLaunchArgument("spawn_x", default_value="29.602416"),
            DeclareLaunchArgument("spawn_y", default_value="21.749291"),
            DeclareLaunchArgument("spawn_z", default_value="1.494895"),
            DeclareLaunchArgument("spawn_yaw", default_value="-1.577"),
            gazebo_model_path,
            gazebo_plugin_path,
            disable_model_db,
            gazebo,
            robot_state_publisher,
            # Gazebo agir mesh'leri yuklemeden spawn edilirse eklentiler
            # (LIDAR/odom/kamera) bozuk baslar -> 12 sn bekle, sonra spawn et.
            TimerAction(period=12.0, actions=[spawn_car, scan_gate]),
        ]
    )
