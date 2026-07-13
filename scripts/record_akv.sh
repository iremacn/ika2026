#!/usr/bin/env bash
# IKA 2026 — AKV kanıt kaydı (basit, süresiz). Berkant'ın SSD yaklaşımı.
#
# Yarış/prova boyunca AKV zincir topic'lerini timestamp'li rosbag'e kaydeder.
# Durdurmak için Ctrl+C (bag temiz kapanır). Sonra:
#   python3 scripts/export_evidence.py <bag> /media/.../USB   -> video+flash
#
# Kullanim:
#   bash scripts/record_akv.sh                 # ~/ika_bags/kanit_<zaman>
#   IKA_BAG_DIR=/mnt/ssd bash scripts/record_akv.sh
set -euo pipefail

if ! command -v ros2 >/dev/null 2>&1; then
    echo "Hata: ros2 bulunamadi. Once ROS 2 + workspace source edilmeli." >&2
    exit 1
fi

BAG_DIR="${IKA_BAG_DIR:-$HOME/ika_bags}"
mkdir -p "$BAG_DIR"
OUT="$BAG_DIR/kanit_$(date +%Y%m%d_%H%M%S)"

echo "AKV kaydı -> $OUT   (durdurmak için Ctrl+C)"
exec ros2 bag record -o "$OUT" -- \
    /camera/front/image_raw /camera/aim/image_raw /camera/rear/image_raw \
    /scan /detections /perception/obstacle_cloud \
    /cmd_vel/navigation /cmd_vel/manual /cmd_vel/safety \
    /cmd_vel /motor_cmd /motor_feedback \
    /fsm/state /fsm/current_stage /shoot/status \
    /system_status /autonomy_enable /tf /tf_static
