from setuptools import setup

package_name = "ika_bringup"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", [
            "ika_bringup/launch/spawn_ika_car.launch.py",
            "ika_bringup/launch/data_collection.launch.py",
            "ika_bringup/launch/robot.launch.py",
            "ika_bringup/launch/gazebo_full_test.launch.py",
        ]),
        ("share/" + package_name + "/config", ["ika_bringup/config/waypoints.yaml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="yasin",
    maintainer_email="yasin@todo.com",
    description="Bringup launch files and nodes for IKA car Gazebo simulation and data collection.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "waypoint_follower = ika_bringup.waypoint_follower:main",
            "image_capture = ika_bringup.image_capture:main",
        ],
    },
)

