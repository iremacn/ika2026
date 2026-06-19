from setuptools import setup
from glob import glob

package_name = "ika_control"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.py")),
        ("share/" + package_name + "/config", glob("config/*.yaml")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="muhammed_emin",
    maintainer_email="memin@todo.com",
    description="Motor control for IKA 2026",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "cmd_vel_arbiter = ika_control.cmd_vel_arbiter_node:main",
            "teleop_bridge = ika_control.teleop_bridge_node:main",
        ],
    },
)
