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
    # NOT: ultralytics + opencv-python install_requires'tan CIKARILDI (runtime
    # import ediliyor, sistemde kurulu). Sebebi: kurulu opencv-python kendi
    # metadata'sinda numpy>=2 istiyor; sistemde numpy 1.26.4 var. pkg_resources
    # entry-point yuklerken (ros2 run) TUM ika_perception baglantilarini dogrular
    # ve bu transitif catisma HER node'u (opencv kullanmayan tracker dahil)
    # ContextualVersionConflict ile cokertiyordu. Bunlari listeden cikarmak
    # dogrulamayi atlatir; cv2/ultralytics yine calisma aninda import edilir.
    install_requires=[
        "setuptools",
        "numpy>=1.21.0",
        "PyYAML>=5.4",
        # DBSCAN - moving_obstacle_tracker (ADR-003). 0.23+ yeterli; sistemde
        # 0.23.2 kurulu, >=1.0.0 sarti da ayni sekilde cokertiyordu.
        "scikit-learn>=0.23",
    ],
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
            "moving_obstacle_tracker = ika_perception.moving_obstacle_tracker:main",
            "cone_lidar_marker = ika_perception.cone_lidar_marker_node:main",
        ],
    },
)
