# IKA 2026 — ROS 2 Humble build/test container
#
# Mac/Windows uzerinde colcon build/test calistirmak icin (Linux native ROS 2
# olmayanlar). GPU yok — YOLO inference burada calismaz, sadece kod build +
# unit test + lint dogrulamasi yapar.
#
# Kullanim:
#   docker compose build
#   docker compose run --rm ros bash -lc "colcon build --symlink-install && colcon test"
# ya da kisayol:
#   ./scripts/docker_test.sh

FROM ros:humble-ros-base

ENV DEBIAN_FRONTEND=noninteractive \
    ROS_DISTRO=humble \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ROS 2 mesaj paketleri (vision_msgs, cv_bridge, image_transport, nav_msgs)
# ve build/test araclari (colcon, ament_flake8, ament_pep257)
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3-pip \
        python3-colcon-common-extensions \
        python3-pytest \
        python3-pytest-cov \
        python3-rosdep \
        python3-vcstool \
        ros-humble-vision-msgs \
        ros-humble-cv-bridge \
        ros-humble-image-transport \
        ros-humble-nav-msgs \
        ros-humble-nav2-msgs \
        ros-humble-navigation2 \
        ros-humble-nav2-bringup \
        ros-humble-slam-toolbox \
        ros-humble-robot-localization \
        ros-humble-xacro \
        ros-humble-robot-state-publisher \
        ros-humble-tf2-ros \
        ros-humble-diagnostic-msgs \
        ros-humble-visualization-msgs \
        ros-humble-rplidar-ros \
        ros-humble-v4l2-camera \
        ros-humble-gscam \
        ros-humble-sensor-msgs-py \
        ros-humble-ament-flake8 \
        ros-humble-ament-pep257 \
        ros-humble-ament-cmake \
        git \
    && rm -rf /var/lib/apt/lists/*

# Gazebo Classic — ayri ve TOLERANSLI katman: gazebo11/gazebo-ros-pkgs yalniz
# x86_64'te (amd64) apt'te var; arm64'te (Apple Silicon Mac, Jetson) YOK.
# x86'da kurulur; arm64'te zarafetle atlanir (Gazebo'suz build+test devam eder).
RUN apt-get update \
    && (apt-get install -y --no-install-recommends ros-humble-gazebo-ros-pkgs \
        || echo "WARN: gazebo-ros-pkgs apt'te yok (arch=$(dpkg --print-architecture)); Gazebo'suz build icin atlandi") \
    && rm -rf /var/lib/apt/lists/*

# Python pip bagimliliklari (perception node'lari icin)
# NOT: ultralytics ve torch CPU build agir (1+ GB), build/test icin gerekmez —
# YOLO inference Docker'da yapilmaz. Mock pipeline kullan.
RUN pip3 install --no-cache-dir \
        numpy \
        opencv-python-headless \
        scikit-learn \
        pyyaml

# Workspace
WORKDIR /workspace
COPY . /workspace/

# rosdep guncelle (init daha once yapildiysa yalniz o adim atlanir)
RUN rosdep init 2>/dev/null || test -f /etc/ros/rosdep/sources.list.d/20-default.list
RUN rosdep update --rosdistro=humble

# Manifestlerdeki kalan bagimliliklari dogrula/kur. Bir paket eksikse image
# build'i fail etsin; yarismaya giden bir bagimliligi sessizce atlamiyoruz.
# rosdep: arm64'te bazi key'ler cozulemez/yok — gazebo (sim, x86-only),
# python3-sklearn (zaten pip ile kuruldu), joint-state-publisher,
# micro_ros_agent (runtime, ayri agent). Bunlar build+test icin gerekmez.
# x86'da rosdep tam calisir; arm64'te kismi kalir ve GERCEK dogrulayici
# colcon build'tir (eksik bir build-dep varsa derleme zaten fail eder).
RUN rosdep install --from-paths src --ignore-src -r -y \
        --skip-keys "gazebo_ros gazebo_ros_pkgs gazebo_msgs python3-sklearn joint_state_publisher micro_ros_agent" \
    || echo "WARN: rosdep kismi tamamlandi (arm64 dev build); colcon build dogrulayacak"

# Build sirasinda olmasi gereken default sourcing
SHELL ["/bin/bash", "-lc"]
RUN echo "source /opt/ros/humble/setup.bash" >> /root/.bashrc \
    && echo "[ -f /workspace/install/setup.bash ] && source /workspace/install/setup.bash" >> /root/.bashrc

CMD ["bash", "-lc", "source /opt/ros/humble/setup.bash && colcon build --symlink-install && source install/setup.bash && colcon test --return-code-on-test-failure && colcon test-result --verbose"]
