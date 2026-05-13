#!/usr/bin/env bash
# IKA 2026 — Docker ile colcon build + test
#
# Kullanim:
#   ./scripts/docker_test.sh                     # tum perception+fsm paketleri
#   ./scripts/docker_test.sh ika_perception      # sadece bir paket
#   ./scripts/docker_test.sh --shell             # interaktif kabuk
#
# Mac/Windows uzerinde Linux ROS 2 Humble olmadan test ortami saglar.
# Docker Desktop kurulu olmali: https://www.docker.com/products/docker-desktop

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if ! command -v docker &>/dev/null; then
    echo "HATA: docker bulunamadi. Docker Desktop kur:" >&2
    echo "  https://www.docker.com/products/docker-desktop" >&2
    exit 1
fi

# Image yoksa build et
if ! docker image inspect ika2026-ros:humble &>/dev/null; then
    echo ">>> Image yok, build ediliyor (~5-10 dk ilk sefer)..."
    docker compose build
fi

# Interaktif kabuk modu
if [[ "${1:-}" == "--shell" ]]; then
    exec docker compose run --rm ros bash
fi

# Paket secimi (default: tum kritik paketler)
PACKAGES="${*:-ika_perception ika_fsm ika_msgs ika_navigation ika_control ika_sensor ika_shooting}"

echo ">>> Build + test: $PACKAGES"
docker compose run --rm ros bash -lc "
    source /opt/ros/humble/setup.bash && \
    colcon build --symlink-install --packages-select $PACKAGES && \
    source install/setup.bash && \
    colcon test --packages-select $PACKAGES --return-code-on-test-failure && \
    colcon test-result --verbose
"

echo ">>> Bitti."
