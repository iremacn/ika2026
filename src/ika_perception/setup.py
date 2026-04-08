from setuptools import setup
from glob import glob

package_name = "ika_perception"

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
    maintainer="hikmet",
    maintainer_email="hikmet@todo.com",
    description="Perception pipeline for IKA 2026",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "yolo_detector = ika_perception.yolo_detector_node:main",
            "lane_detector = ika_perception.lane_detector_node:main",
            "sign_reader = ika_perception.sign_reader_node:main",
            "mock_perception = ika_perception.mock_perception_node:main",
        ],
    },
)
