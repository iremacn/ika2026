import os
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_dir = get_package_share_directory('sliding_obstacle')
    gazebo_ros_dir = get_package_share_directory('gazebo_ros')

    world_file = os.path.join(pkg_dir, 'worlds', 'sliding_obstacle.world')
    plugin_dir = os.path.join(pkg_dir, '..', '..', 'lib')  # install/lib

    # Workspace kök dizini (install/../.. → workspace root)
    ws_root = os.path.abspath(os.path.join(pkg_dir, '..', '..', '..', '..'))
    gazebo_models_dir = os.path.join(ws_root, 'simulation', 'gazebo', 'models')

    # ── Ortam değişkenlerini ayarla ──
    gazebo_model_path = SetEnvironmentVariable(
        name='GAZEBO_MODEL_PATH',
        value=[
            gazebo_models_dir,
            ':',
            '/usr/share/gazebo-11/models',
            ':',
            os.environ.get('GAZEBO_MODEL_PATH', '')
        ]
    )

    gazebo_plugin_path = SetEnvironmentVariable(
        name='GAZEBO_PLUGIN_PATH',
        value=[
            plugin_dir,
            ':',
            os.environ.get('GAZEBO_PLUGIN_PATH', '')
        ]
    )

    # Online model veritabanını devre dışı bırak (indirme takılmasını önler)
    disable_model_db = SetEnvironmentVariable(
        name='GAZEBO_MODEL_DATABASE_URI',
        value=''
    )

    # ── Gazebo sunucusu + istemcisi ──
    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(gazebo_ros_dir, 'launch', 'gazebo.launch.py')
        ),
        launch_arguments={
            'world': world_file,
            'verbose': 'true',
        }.items()
    )

    return LaunchDescription([
        gazebo_model_path,
        gazebo_plugin_path,
        disable_model_db,
        gazebo,
    ])
