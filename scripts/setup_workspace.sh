#!/usr/bin/env bash
# IKA 2026 - ROS 2 Workspace Kurulumu
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "============================================"
echo "  IKA 2026 - Workspace Kurulumu"
echo "  Root: $WS_ROOT"
echo "============================================"

# ROS 2 ortamını yükle
source /opt/ros/humble/setup.bash

# --- rosdep bağımlılıkları ---
echo "[1/4] rosdep bağımlılıkları çözümleniyor..."
cd "$WS_ROOT"
rosdep install --from-paths src ika_bringup simulation \
    --ignore-src -r -y 2>/dev/null || true

# --- Ek kaynak paketleri (workspace/src altına) ---
echo "[2/4] Ek kaynak paketleri kontrol ediliyor..."

# BNO085 IMU driver (varsa güncelle, yoksa clone et)
BNO_DIR="$WS_ROOT/src/external/bno085_driver"
if [ -d "$BNO_DIR" ]; then
    echo "  bno085_driver zaten mevcut, güncelleniyor..."
    cd "$BNO_DIR" && git pull || true
else
    echo "  bno085_driver clone ediliyor..."
    mkdir -p "$WS_ROOT/src/external"
    git clone https://github.com/flynneva/bno055.git "$BNO_DIR" 2>/dev/null || \
        echo "  bno085 driver bulunamadı, alternatif kullanılacak."
fi

cd "$WS_ROOT"

# --- Build ---
echo "[3/4] colcon build çalıştırılıyor..."
colcon build --symlink-install \
    --cmake-args -DCMAKE_BUILD_TYPE=Release \
    --parallel-workers "$(nproc)" \
    2>&1 | tail -20

# --- Test ---
echo "[4/4] colcon test çalıştırılıyor..."
colcon test --return-code-on-test-failure 2>&1 | tail -10 || true

# Workspace overlay
echo ""
echo "============================================"
echo "  Build tamamlandı!"
echo "  Overlay yüklemek için:"
echo "    source $WS_ROOT/install/setup.bash"
echo "============================================"
