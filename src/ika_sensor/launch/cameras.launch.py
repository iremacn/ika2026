"""
3 Kamera Launch Dosyasi - IKA 2026

Dokuman: TYF Yazilim Taslagi sec. 3.1, Donanim Mimarisi
  - On Kamera (genis aci): IMX335, USB, /camera/front/image_raw -> Serit + YOLO
  - Atis Nisan Kamerasi:   RPi Global Shutter Camera (IMX296, 1.6MP) +
                           16mm Telephoto CS lens, CSI, /camera/aim/image_raw
  - Arka Kamera:            Arducam IMX477 HQ + 6mm CS, CSI, /camera/rear/image_raw

CSI kameralar Jetson'da gscam (nvarguscamerasrc) ile baslatilir.
USB kameralar v4l2_camera ile.

Cihaz indeksleri sisteme gore degisebilir - override:
    ros2 launch ika_sensor cameras.launch.py front_device:=/dev/video1 \\
                                              aim_csi_id:=2 rear_csi_id:=0
Listeleme:
    v4l2-ctl --list-devices
    nvgstcapture-1.0 --prev-res=4
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _v4l2_node(name: str, ns: str, device: str, frame_id: str,
               width: int = 1280, height: int = 720,
               pixel_format: str = "YUYV", use_sim_time: str = "false"):
    """v4l2 USB kamera node tanimi."""
    return Node(
        package="v4l2_camera",
        executable="v4l2_camera_node",
        name=name,
        output="screen",
        parameters=[{
            "video_device": device,
            "image_size": [width, height],
            "pixel_format": pixel_format,
            "camera_frame_id": frame_id,
            "use_sim_time": use_sim_time.lower() == "true",
        }],
        remappings=[
            ("image_raw", f"/camera/{ns}/image_raw"),
            ("camera_info", f"/camera/{ns}/camera_info"),
        ],
    )


def _gscam_node(name: str, ns: str, sensor_id: int, frame_id: str,
                width: int, height: int, fps: int,
                use_sim_time: str = "false"):
    """Jetson CSI kamera (gscam + nvarguscamerasrc)."""
    pipeline = (
        f"nvarguscamerasrc sensor-id={sensor_id} ! "
        f"video/x-raw(memory:NVMM), width={width}, height={height}, "
        f"framerate={fps}/1, format=NV12 ! "
        "nvvidconv flip-method=0 ! "
        "video/x-raw, format=BGRx ! videoconvert ! "
        "video/x-raw, format=BGR ! appsink"
    )
    return Node(
        package="gscam",
        executable="gscam_node",
        name=name,
        output="screen",
        parameters=[{
            "gscam_config": pipeline,
            "frame_id": frame_id,
            "sync_sink": False,
            "use_sim_time": use_sim_time.lower() == "true",
        }],
        remappings=[
            ("camera/image_raw", f"/camera/{ns}/image_raw"),
            ("camera/camera_info", f"/camera/{ns}/camera_info"),
        ],
    )


def _launch_setup(context, *args, **kwargs):
    """OpaqueFunction: launch arg'larini runtime'da cozer."""
    front_device = LaunchConfiguration("front_device").perform(context)
    aim_csi_id = int(LaunchConfiguration("aim_csi_id").perform(context))
    rear_csi_id = int(LaunchConfiguration("rear_csi_id").perform(context))
    use_csi = LaunchConfiguration("use_csi").perform(context).lower() == "true"
    use_sim_time = LaunchConfiguration("use_sim_time").perform(context)
    publish_static_tf = LaunchConfiguration("publish_static_tf")

    nodes = [
        # --- ON KAMERA (USB - IMX335 genis aci) ---
        _v4l2_node(
            name="camera_front", ns="front",
            device=front_device,
            frame_id="camera_front_link",
            width=1280, height=720,
            use_sim_time=use_sim_time,
        ),

        # --- Static TF: base_link -> kamera frame'leri ---
        Node(package="tf2_ros", executable="static_transform_publisher",
             name="base_to_cam_front",
             arguments=["0.30", "0.0", "0.40", "0", "0", "0",
                        "base_link", "camera_front_link"],
             condition=IfCondition(publish_static_tf)),
        Node(package="tf2_ros", executable="static_transform_publisher",
             name="base_to_cam_aim",
             arguments=["0.25", "0.0", "0.50", "0", "0", "0",
                        "base_link", "camera_aim_link"],
             condition=IfCondition(publish_static_tf)),
        Node(package="tf2_ros", executable="static_transform_publisher",
             name="base_to_cam_rear",
             arguments=["-0.30", "0.0", "0.40", "0", "0", "3.14159",
                        "base_link", "camera_rear_link"],
             condition=IfCondition(publish_static_tf)),
    ]

    if use_csi:
        # --- ATIS NISAN KAMERASI (CSI - Global Shutter / RPi GS) ---
        nodes.append(_gscam_node(
            name="camera_aim", ns="aim",
            sensor_id=aim_csi_id,
            frame_id="camera_aim_link",
            width=1456, height=1088, fps=60,
            use_sim_time=use_sim_time,
        ))
        # --- ARKA KAMERA (CSI - Arducam IMX477 HQ) ---
        nodes.append(_gscam_node(
            name="camera_rear", ns="rear",
            sensor_id=rear_csi_id,
            frame_id="camera_rear_link",
            width=1920, height=1080, fps=30,
            use_sim_time=use_sim_time,
        ))

    return nodes


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            "use_sim_time", default_value="false",
            description="Sim time (Gazebo) kullanilsin mi"),
        DeclareLaunchArgument(
            "publish_static_tf", default_value="true",
            description="URDF yoksa kamera statik TF'lerini yayinla"),
        DeclareLaunchArgument(
            "front_device", default_value="/dev/video0",
            description="On kamera USB cihazi (IMX335)"),
        DeclareLaunchArgument(
            "aim_csi_id", default_value="0",
            description="Atis nisan kamerasi CSI sensor ID (Global Shutter)"),
        DeclareLaunchArgument(
            "rear_csi_id", default_value="1",
            description="Arka kamera CSI sensor ID (Arducam IMX477 HQ)"),
        DeclareLaunchArgument(
            "use_csi", default_value="true",
            description="CSI kameralari baslat (Jetson icin true, dev makinede false)"),

        OpaqueFunction(function=_launch_setup),
    ])
