from setuptools import setup
from glob import glob

package_name = "ika_navigation"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.py")),
        ("share/" + package_name + "/config", glob("config/*.yaml")),
        ("share/" + package_name + "/config/behavior_trees",
         glob("config/behavior_trees/*.xml")),
        ("share/" + package_name + "/maps", glob("maps/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="yasin",
    maintainer_email="yasin@todo.com",
    description="Navigation for IKA 2026",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "gps_waypoint_navigator = ika_navigation.gps_waypoint_navigator:main",
            "speed_limit_adapter = ika_navigation.speed_limit_adapter:main",
        ]
    },
)
