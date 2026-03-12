#!/usr/bin/env bash
set -euo pipefail

echo "ROS 2 workspace kurulumu (iskelet)."
echo "colcon build/test akışı proje ihtiyaçlarına göre genişletilecek."

if command -v colcon >/dev/null 2>&1; then
  colcon build
else
  echo "colcon bulunamadı. Önce ROS 2 ve colcon kurulumunu tamamlayın."
fi

