#!/usr/bin/env bash
# IKA 2026 - rosbag2 Oynatma Scripti
#
# Kaydedilmis bag dosyasini oynatir + RViz ile gorsellestirir.
#
# Kullanim:
#   bash scripts/replay_rosbag.sh ika_bag_20260415_1430
set -euo pipefail

BAG_PATH="${1:?Kullanim: $0 <bag_dizini>}"

if [ ! -d "$BAG_PATH" ]; then
    echo "Hata: $BAG_PATH dizini bulunamadi!"
    exit 1
fi

echo "Bag bilgileri:"
ros2 bag info "$BAG_PATH"
echo ""
echo "Oynatma basliyor... (Ctrl+C ile dur)"

ros2 bag play "$BAG_PATH" --clock --rate 1.0
