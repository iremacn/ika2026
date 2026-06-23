import os

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    OpaqueFunction,
    SetEnvironmentVariable,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.parameter_descriptions import ParameterValue

from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


# ---------------------------------------------------------------------------
# Per-world spawn defaults: (x, y, z, yaw_rad). Applied only when the matching
# spawn_* launch arg is left empty ("auto"); an explicit CLI value still wins.
#
# Main parkur: sliding_obstacle.world includes teknofest_parkur_u at pose
# "0 0 1 +pi/2", so its drivable surface ends up at world z~1.0-1.1 and the
# track occupies X[-2.5,31.3] Y[-7.2,46.2]. Spawning at a flat default (0,0,0.2)
# drops the car ~0.8 m BELOW that surface (and yaw=0 faces across the lane), so
# it tunnels into the mesh and gets ejected.
#
# Start pose (x, y, yaw) matched to the "Construction Cone" start marker read
# from the Gazebo GUI: (29.344389, 21.313248, yaw -1.622705). The cone sits ON
# the surface at z=1.100002; the CAR base must spawn higher so its wheels rest
# on that surface: a wheel joint z=-0.30 with radius=0.15 puts the wheel bottom
# at (base_z - 0.45), so base_z = 1.1 + 0.45 = 1.55; use 1.6 for a tiny settle.
# ---------------------------------------------------------------------------
_WORLD_SPAWN_DEFAULTS = {
    "sliding_obstacle.world": (29.344389, 21.313248, 1.6, -1.622705),
}
# Unknown world -> flat-ground assumption (wheels rest on z=0).
_FALLBACK_SPAWN = (0.0, 0.0, 0.45, 0.0)


def _make_spawn_node(context, *args, **kwargs):
    """Resolve spawn pose at launch time from the chosen world, then spawn.

    Empty spawn_* args fall back to the per-world default; any explicit value
    (e.g. spawn_z:=1.6) overrides it.
    """
    world_path = LaunchConfiguration("world").perform(context)
    world_name = os.path.basename(world_path)
    dx, dy, dz, dyaw = _WORLD_SPAWN_DEFAULTS.get(world_name, _FALLBACK_SPAWN)

    def _resolve(arg_name, default_val):
        val = LaunchConfiguration(arg_name).perform(context).strip()
        return val if val else repr(default_val)

    x = _resolve("spawn_x", dx)
    y = _resolve("spawn_y", dy)
    z = _resolve("spawn_z", dz)
    yaw = _resolve("spawn_yaw", dyaw)

    spawn_car = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        name="spawn_ika_car",
        output="screen",
        arguments=[
            "-entity", "ika_car",
            "-topic", "robot_description",
            "-x", x,
            "-y", y,
            "-z", z,
            "-R", "0.0",
            "-P", "0.0",
            "-Y", yaw,
        ],
    )
    return [spawn_car]


def generate_launch_description():
    pkg_dir = get_package_share_directory("ika_bringup")
    gazebo_ros_dir = get_package_share_directory("gazebo_ros")

    # Workspace root (install/../.. → workspace root)
    ws_root = os.path.abspath(os.path.join(pkg_dir, "..", "..", "..", ".."))
    gazebo_models_dir = os.path.join(ws_root, "simulation", "gazebo", "models")
    gazebo_plugin_dir = os.path.join(ws_root, "install", "lib")

    # World secimi - launch argumani ile degistirilebilir.
    # Varsayilan (ana parkur): sliding_obstacle.world
    #   = teknofest_parkur_u mesh + hareketli kayar engel (sliding_box plugin).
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

    # Spawn pose is world-aware: leave spawn_* empty to get the correct default
    # for the chosen world (see _WORLD_SPAWN_DEFAULTS), or override explicitly,
    # e.g.  spawn_x:=29.21 spawn_y:=22.31 spawn_z:=1.8 spawn_yaw:=-1.5708
    spawn_x = DeclareLaunchArgument("spawn_x", default_value="")
    spawn_y = DeclareLaunchArgument("spawn_y", default_value="")
    spawn_z = DeclareLaunchArgument("spawn_z", default_value="")
    spawn_yaw = DeclareLaunchArgument("spawn_yaw", default_value="")

    spawn_car = OpaqueFunction(function=_make_spawn_node)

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
