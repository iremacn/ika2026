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
        ros-humble-sensor-msgs-py \
        ros-humble-ament-flake8 \
        ros-humble-ament-pep257 \
        ros-humble-ament-cmake \
        git \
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

# rosdep guncelle (cache layer; src/ degisirse de yine calisir)
RUN rosdep update --rosdistro=humble || true

# Build sirasinda olmasi gereken default sourcing
SHELL ["/bin/bash", "-lc"]
RUN echo "source /opt/ros/humble/setup.bash" >> /root/.bashrc \
    && echo "[ -f /workspace/install/setup.bash ] && source /workspace/install/setup.bash" >> /root/.bashrc

CMD ["bash", "-lc", "source /opt/ros/humble/setup.bash && colcon build --symlink-install && source install/setup.bash && colcon test --return-code-on-test-failure && colcon test-result --verbose"]
