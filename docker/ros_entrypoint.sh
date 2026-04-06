#!/bin/bash
set -e

source /opt/ros/humble/setup.bash
[ -f /ika_ws/install/setup.bash ] && source /ika_ws/install/setup.bash
export ROS_DOMAIN_ID=42

exec "$@"
