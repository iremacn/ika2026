from setuptools import setup
from glob import glob

package_name = "ika_bringup"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("ika_bringup/launch/*.py")),
        ("share/" + package_name + "/config", glob("ika_bringup/config/*")),
    ],
    install_requires=["setuptools", "PyYAML", "opencv-python>=4.5.0"],
    zip_safe=True,
    maintainer="yasin",
    maintainer_email="yasin@todo.com",
    description="Bringup launch files and nodes for IKA car Gazebo simulation and data collection.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "waypoint_follower = ika_bringup.waypoint_follower:main",
            "waypoint_recorder = ika_bringup.waypoint_recorder:main",
            "nav2_route_follower = ika_bringup.nav2_route_follower:main",
            "mock_shoot = ika_bringup.mock_shoot:main",
            "phase_bridge = ika_bringup.phase_bridge:main",
            "scan_pitch_gate = ika_bringup.scan_pitch_gate:main",
            "image_capture = ika_bringup.image_capture:main",
            "evidence_recorder = ika_bringup.evidence_recorder:main",
        ],
    },
)
