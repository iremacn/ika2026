#!/usr/bin/env bash
# IKA 2026 - Bağımlılık Kurulum Scripti
# Tüm yazılım ekibi bu scripti Ubuntu 22.04 üzerinde çalıştırmalı.
set -euo pipefail

echo "============================================"
echo "  IKA 2026 - Bağımlılık Kurulumu"
echo "============================================"

# --- ROS 2 Humble ---
if ! command -v ros2 &>/dev/null; then
    echo "[1/6] ROS 2 Humble kuruluyor..."
    sudo apt-get update && sudo apt-get install -y software-properties-common curl
    sudo curl -sSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key \
        -o /usr/share/keyrings/ros-archive-keyring.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] \
        http://packages.ros.org/ros2/ubuntu $(. /etc/os-release && echo $UBUNTU_CODENAME) main" \
        | sudo tee /etc/apt/sources.list.d/ros2.list > /dev/null
    sudo apt-get update
    sudo apt-get install -y ros-humble-desktop
else
    echo "[1/6] ROS 2 Humble zaten kurulu."
fi

# --- Colcon & rosdep ---
echo "[2/6] Colcon ve rosdep kuruluyor..."
sudo apt-get install -y \
    python3-colcon-common-extensions \
    python3-rosdep \
    python3-vcstool \
    python3-pip

if [ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]; then
    sudo rosdep init || true
fi
rosdep update --rosdistro=humble

# --- ROS 2 Paketleri (Nav2, SLAM, robot_localization, micro-ROS) ---
echo "[3/6] ROS 2 ek paketleri kuruluyor..."
sudo apt-get install -y \
    ros-humble-rmw-cyclonedds-cpp \
    ros-humble-rosbridge-suite \
    ros-humble-web-video-server \
    ros-humble-navigation2 \
    ros-humble-nav2-bringup \
    ros-humble-slam-toolbox \
    ros-humble-robot-localization \
    ros-humble-gazebo-ros-pkgs \
    ros-humble-gazebo-ros2-control \
    ros-humble-xacro \
    ros-humble-robot-state-publisher \
    ros-humble-joint-state-publisher \
    ros-humble-tf2-ros \
    ros-humble-tf2-tools \
    ros-humble-cv-bridge \
    ros-humble-image-transport \
    ros-humble-diagnostic-updater \
    ros-humble-teleop-twist-keyboard \
    ros-humble-teleop-twist-joy \
    ros-humble-joy \
    ros-humble-rplidar-ros \
    ros-humble-nmea-navsat-driver \
    ros-humble-imu-filter-madgwick

# micro-ROS agent
echo "[4/6] micro-ROS agent kuruluyor..."
sudo snap install micro-ros-agent 2>/dev/null || {
    echo "  snap ile kurulamadı, pip ile deneniyor..."
    pip3 install micro-ros-agent 2>/dev/null || echo "  micro-ROS agent sonra kurulacak."
}

# --- Python Bağımlılıkları ---
echo "[5/6] Python paketleri kuruluyor..."
pip3 install --user \
    ultralytics \
    opencv-python-headless \
    numpy \
    pyyaml \
    transforms3d \
    pyserial \
    flake8

# --- Sensör Sürücüleri (kaynak kodu gerektirenler) ---
echo "[6/6] Ek sensör sürücüleri kontrol ediliyor..."
# BNO085 IMU driver (henüz apt'de yok, kaynak koddan derlenecek)
echo "  BNO085 IMU sürücüsü workspace'e clone edilecek (setup_workspace.sh ile)."
# v4l2_camera
sudo apt-get install -y ros-humble-v4l2-camera 2>/dev/null || echo "  v4l2_camera apt'de yok, kaynak koddan derlenecek."

# --- Bash ortam ayarları ---
BASHRC="$HOME/.bashrc"
if ! grep -q "source /opt/ros/humble/setup.bash" "$BASHRC"; then
    echo "" >> "$BASHRC"
    echo "# ROS 2 Humble" >> "$BASHRC"
    echo "source /opt/ros/humble/setup.bash" >> "$BASHRC"
    echo "export ROS_DOMAIN_ID=42" >> "$BASHRC"
    # RMW tutarliligi (YK4/O25): servisler (jetson_autostart, ika-bringup)
    # CycloneDDS kullaniyor; manuel terminaller de ayni olmali, yoksa varsayilan
    # FastRTPS'e dusup servis dugumlerini goremez.
    echo "export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp" >> "$BASHRC"
    echo "  .bashrc güncellendi (ROS 2 + DOMAIN_ID=42 + CycloneDDS)"
fi

echo ""
echo "============================================"
echo "  Kurulum tamamlandı!"
echo "  Yeni terminal açın veya: source ~/.bashrc"
echo "============================================"
