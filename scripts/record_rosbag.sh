#!/usr/bin/env bash
# IKA 2026 - rosbag2 Kayit Scripti
#
# Tum kritik topic'leri kaydeder. Test/debug icin kullanilir.
#
# Kullanim:
#   bash scripts/record_rosbag.sh              # Varsayilan kayit
#   bash scripts/record_rosbag.sh test_01      # Isimli kayit
#   bash scripts/record_rosbag.sh --sim        # Simulasyon zamani
set -euo pipefail

NAME="${1:-ika_bag_$(date +%Y%m%d_%H%M%S)}"
SIM_FLAG=""

if [[ "${1:-}" == "--sim" ]] || [[ "${2:-}" == "--sim" ]]; then
    SIM_FLAG="--use-sim-time"
    NAME="${2:-ika_sim_$(date +%Y%m%d_%H%M%S)}"
fi

echo "Kayit baslatiyor: $NAME"
echo "Durdurmak icin Ctrl+C"
echo ""

ros2 bag record $SIM_FLAG -o "$NAME" \
    /scan \
    /camera/image_raw \
    /imu/data \
    /gps/fix \
    /odom \
    /odometry/filtered \
    /cmd_vel \
    /motor_cmd \
    /motor_feedback \
    /perception/obstacle_cloud \
    /perception/detection_image \
    /lane/pointcloud \
    /sign/command \
    /fsm/state \
    /shoot/status \
    /diagnostics \
    /tf \
    /tf_static \
    /map
