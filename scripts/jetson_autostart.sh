#!/usr/bin/env bash
# IKA 2026 - Jetson Otomatik Baslatma Kurulum Scripti
#
# Bu script Jetson acildiginda IKA yazilimini otomatik baslatir.
# Kullanim:
#   sudo bash scripts/jetson_autostart.sh install   # Kur
#   sudo bash scripts/jetson_autostart.sh remove     # Kaldir
#   sudo bash scripts/jetson_autostart.sh status     # Durum
set -euo pipefail

SERVICE_NAME="ika-robot"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
IKA_WS="${IKA_WS:-/home/ika/ika2026}"

create_service() {
    cat > "$SERVICE_FILE" << HEREDOC
[Unit]
Description=IKA 2026 Otonom Arac Yazilimi
After=network.target
Wants=network.target

[Service]
Type=simple
User=ika
Group=ika
WorkingDirectory=${IKA_WS}
Environment="ROS_DOMAIN_ID=42"
Environment="RMW_IMPLEMENTATION=rmw_cyclonedds_cpp"

# ROS 2 + workspace source
ExecStartPre=/bin/bash -c "source /opt/ros/humble/setup.bash"
ExecStart=/bin/bash -c "source /opt/ros/humble/setup.bash && source ${IKA_WS}/install/setup.bash && ros2 launch ika_bringup robot.launch.py enable_rosbag:=true"

# Graceful shutdown
ExecStop=/bin/bash -c "source /opt/ros/humble/setup.bash && ros2 topic pub --once /fsm/command std_msgs/msg/String '{data: stop}'"
TimeoutStopSec=10
KillMode=mixed
KillSignal=SIGINT

# Restart
Restart=on-failure
RestartSec=5

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=ika-robot

[Install]
WantedBy=multi-user.target
HEREDOC
    echo "Service dosyasi olusturuldu: $SERVICE_FILE"
}

install_service() {
    echo "IKA robot servisi kuruluyor..."
    create_service
    systemctl daemon-reload
    systemctl enable "$SERVICE_NAME"
    echo ""
    echo "Kurulum tamamlandi!"
    echo "  Baslatmak: sudo systemctl start $SERVICE_NAME"
    echo "  Durdurmak: sudo systemctl stop $SERVICE_NAME"
    echo "  Log:       journalctl -u $SERVICE_NAME -f"
}

remove_service() {
    echo "IKA robot servisi kaldiriliyor..."
    systemctl stop "$SERVICE_NAME" 2>/dev/null || true
    systemctl disable "$SERVICE_NAME" 2>/dev/null || true
    rm -f "$SERVICE_FILE"
    systemctl daemon-reload
    echo "Kaldirildi."
}

show_status() {
    systemctl status "$SERVICE_NAME" 2>/dev/null || echo "Servis kurulu degil."
}

case "${1:-help}" in
    install) install_service ;;
    remove)  remove_service ;;
    status)  show_status ;;
    *)
        echo "Kullanim: sudo $0 {install|remove|status}"
        echo "  install - Jetson acilista IKA'yi otomatik baslat"
        echo "  remove  - Otomatik baslatmayi kaldir"
        echo "  status  - Servis durumunu goster"
        ;;
esac
