#!/usr/bin/env bash
# IKA 2026 - End-to-end topic zinciri kanit kaydi
#
# Kullanim:
#   bash scripts/record_chain_test.sh
#   bash scripts/record_chain_test.sh 60 yasin_jetson_chain_01
#   bash scripts/record_chain_test.sh --sim 60 sim_chain_01
set -euo pipefail

SIM_FLAG=""
if [[ "${1:-}" == "--sim" ]]; then
    SIM_FLAG="--use-sim-time"
    shift
fi

DURATION_SEC="${1:-60}"
NAME="${2:-zincir_test_$(date +%Y%m%d_%H%M%S)}"
BAG_ROOT="${IKA_CHAIN_BAG_DIR:-/tmp}"
OUT_DIR="$BAG_ROOT/$NAME"

if ! command -v ros2 >/dev/null 2>&1; then
    echo "Hata: ros2 komutu bulunamadi. Once ROS 2 ve workspace overlay source edilmeli."
    exit 1
fi

mkdir -p "$BAG_ROOT"

TOPICS=(
    /camera/front/image_raw
    /detections
    /sign/command
    /fsm/state
    /fsm/current_stage
    /cmd_vel/navigation
    /cmd_vel/manual
    /cmd_vel/safety
    /cmd_vel
    /brake/command
    /shoot/trigger
    /shoot/fire_gpio
    /motor_feedback
    /perception/moving_obstacle/detected
    /autonomy_enable
    /perception/obstacle_cloud
    /diagnostics
    /system_status
    /tf
    /tf_static
)

echo "IKA 2026 zincir testi kaydi"
echo "  Cikis:   $OUT_DIR"
echo "  Sure:    ${DURATION_SEC}s"
echo "  Sim:     ${SIM_FLAG:-false}"
echo ""
echo "Kaydedilecek topic'ler:"
printf '  %s\n' "${TOPICS[@]}"
echo ""

ros2 bag record $SIM_FLAG -o "$OUT_DIR" "${TOPICS[@]}" &
REC_PID=$!

cleanup() {
    if kill -0 "$REC_PID" >/dev/null 2>&1; then
        kill -INT "$REC_PID" >/dev/null 2>&1 || true
        wait "$REC_PID" || true
    fi
}
trap cleanup INT TERM EXIT

sleep "$DURATION_SEC"
cleanup
trap - INT TERM EXIT

echo ""
echo "Bag kaydi tamamlandi."
ros2 bag info "$OUT_DIR" | tee "$OUT_DIR/bag_info.txt"
