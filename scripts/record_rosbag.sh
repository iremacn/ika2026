#!/usr/bin/env bash
# IKA 2026 - rosbag2 Kayit Scripti
#
# TYF sec.8.1: Tum ROS 2 topic'leri NVMe SSD /data/bags/ dizinine kaydedilir.
#
# Kullanim:
#   bash scripts/record_rosbag.sh              # Varsayilan kayit (data/bags/)
#   bash scripts/record_rosbag.sh test_01      # Isimli kayit
#   bash scripts/record_rosbag.sh --sim        # Simulasyon zamani
set -euo pipefail

# TYF sec.8.1: NVMe SSD /data/bags/ - lokal gelistirmede ./data/bags/ fallback
BAG_ROOT="${IKA_BAG_DIR:-/data/bags}"
if [[ ! -d "$(dirname "$BAG_ROOT")" ]] || [[ ! -w "$(dirname "$BAG_ROOT")" ]]; then
    BAG_ROOT="./data/bags"
fi
mkdir -p "$BAG_ROOT"

NAME="${1:-ika_bag_$(date +%Y%m%d_%H%M%S)}"
SIM_FLAG=""

if [[ "${1:-}" == "--sim" ]] || [[ "${2:-}" == "--sim" ]]; then
    SIM_FLAG="--use-sim-time"
    NAME="${2:-ika_sim_$(date +%Y%m%d_%H%M%S)}"
fi

OUT_DIR="$BAG_ROOT/$NAME"
echo "Kayit baslatiyor: $OUT_DIR"
echo "Durdurmak icin Ctrl+C"
echo ""

# Topic listesi: TYF sec.8.1 kapsamli kayit (tum sensor + control + diagnostics)
ros2 bag record $SIM_FLAG -o "$OUT_DIR" \
    /scan \
    /camera/front/image_raw /camera/front/camera_info \
    /camera/aim/image_raw   /camera/aim/camera_info \
    /camera/rear/image_raw  /camera/rear/camera_info \
    /imu/data \
    /gps/fix \
    /odom \
    /odometry/filtered \
    /cmd_vel \
    /motor_cmd \
    /motor_feedback \
    /brake/command \
    /detections \
    /perception/obstacle_cloud \
    /perception/obstacle_points \
    /perception/detection_image \
    /lane/pointcloud \
    /sign/command \
    /fsm/state \
    /run_mode \
    /shoot/status \
    /shoot/trigger \
    /shoot/fire_gpio \
    /autonomy_enable \
    /emergency_stop \
    /diagnostics \
    /tf \
    /tf_static \
    /map
