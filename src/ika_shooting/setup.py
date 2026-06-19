from setuptools import setup
from glob import glob

package_name = "ika_shooting"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.py")),
    ],
    install_requires=[
        "setuptools",
        "opencv-python>=4.5.0",   # cv2 - kirmizi/beyaz hedef tespiti
        "numpy>=1.21.0",
    ],
    zip_safe=True,
    maintainer="berkant",
    maintainer_email="berkant@todo.com",
    description="Shooting system for IKA 2026",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "shooting_node = ika_shooting.shooting_node:main",
        ],
    },
)
