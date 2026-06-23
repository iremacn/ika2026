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

    # Gazebo + parkur dunyasi (arac yok)
    spawn_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_dir, "launch", "parkur.launch.py")
        )
    )

    # Veri toplama surusunde FSM yoktur; /cmd_vel'in tek sahibi arbiter'dir.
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

    # NOT: waypoint_follower (araci /gazebo/set_entity_state ile suren sim demo
    # node'u) arac kaldirildigi icin SILINDI. Bu launch arac geri eklenmeden
    # islevsel degildir (image_capture arac kamerasina abone olur).

    # Image capture node.
    # The Gazebo front camera plugin publishes on /camera/front/image_raw
    # (ika_car.urdf.xacro), which is exactly image_capture's default image_topic
    # — so NO remap. The old remap to /front_camera/image_raw pointed at a topic
    # nothing publishes, so capture silently received zero frames.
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
            image_capture,
        ]
    )
