#!/usr/bin/env python3
"""
IKA 2026 - Sistem Monitoru

Gercek zamanli olarak tum sistemin durumunu izler:
  - ROS 2 topic frekanslari
  - CPU/GPU sicakligi (Jetson)
  - RAM ve disk kullanimi
  - FSM durumu
  - Sensor sagligi

Kullanim:
  python3 scripts/monitor_system.py
  veya ROS 2 node olarak:
  ros2 run ika_bringup system_monitor (eklenecek)
"""

import subprocess
import time
import os


def get_topic_hz(topic, duration=2):
    """Topic frekansini ol (Hz)."""
    try:
        result = subprocess.run(
            ["ros2", "topic", "hz", topic, "--window", "10"],
            capture_output=True, text=True, timeout=duration + 1
        )
        for line in result.stdout.split("\n"):
            if "average rate" in line:
                return float(line.split(":")[1].strip().split()[0])
    except Exception:
        pass
    return 0.0


def get_jetson_stats():
    """Jetson sicaklik ve GPU bilgileri."""
    stats = {}
    try:
        # CPU sicakligi
        temp_files = [
            "/sys/devices/virtual/thermal/thermal_zone0/temp",
            "/sys/class/thermal/thermal_zone0/temp",
        ]
        for tf in temp_files:
            if os.path.exists(tf):
                with open(tf) as f:
                    stats["cpu_temp"] = int(f.read().strip()) / 1000.0
                break

        # GPU sicakligi (Jetson)
        gpu_temp = "/sys/devices/virtual/thermal/thermal_zone1/temp"
        if os.path.exists(gpu_temp):
            with open(gpu_temp) as f:
                stats["gpu_temp"] = int(f.read().strip()) / 1000.0

        # RAM
        with open("/proc/meminfo") as f:
            lines = f.readlines()
            for line in lines:
                if "MemTotal" in line:
                    stats["ram_total_mb"] = int(line.split()[1]) / 1024
                elif "MemAvailable" in line:
                    stats["ram_avail_mb"] = int(line.split()[1]) / 1024
    except Exception:
        pass
    return stats


def get_ros_topics():
    """Aktif ROS 2 topic listesi."""
    try:
        result = subprocess.run(
            ["ros2", "topic", "list"],
            capture_output=True, text=True, timeout=5
        )
        return result.stdout.strip().split("\n")
    except Exception:
        return []


def get_fsm_state():
    """FSM durumunu oku."""
    try:
        result = subprocess.run(
            ["ros2", "topic", "echo", "/fsm/state", "--once", "--no-arr"],
            capture_output=True, text=True, timeout=3
        )
        for line in result.stdout.split("\n"):
            if "data:" in line:
                return line.split("data:")[1].strip().strip("'\"")
    except Exception:
        pass
    return "UNKNOWN"


def main():
    print("=" * 60)
    print("  IKA 2026 - Sistem Monitoru")
    print("=" * 60)

    # Kritik topic'ler
    critical_topics = {
        "/scan": ("Lidar", 10.0),
        "/camera/front/image_raw": ("On Kamera", 25.0),
        "/camera/aim/image_raw": ("Atis Kamerasi", 25.0),
        "/camera/rear/image_raw": ("Arka Kamera", 25.0),
        "/imu/data": ("IMU", 80.0),
        "/odom": ("Odometri", 40.0),
        "/cmd_vel": ("Motor Cmd", 5.0),
        "/fsm/state": ("FSM", 15.0),
    }

    try:
        while True:
            os.system("clear" if os.name == "posix" else "cls")

            print("=" * 60)
            print(f"  IKA 2026 Sistem Monitoru - {time.strftime('%H:%M:%S')}")
            print("=" * 60)

            # Jetson stats
            stats = get_jetson_stats()
            if stats:
                cpu_t = stats.get("cpu_temp", "?")
                gpu_t = stats.get("gpu_temp", "?")
                ram_used = stats.get("ram_total_mb", 0) - stats.get("ram_avail_mb", 0)
                ram_total = stats.get("ram_total_mb", 0)
                print(f"\n  CPU: {cpu_t}°C | GPU: {gpu_t}°C | "
                      f"RAM: {ram_used:.0f}/{ram_total:.0f} MB")

            # FSM
            fsm = get_fsm_state()
            print(f"\n  FSM State: [{fsm}]")

            # Topic'ler
            print(f"\n  {'Topic':<30} {'Durum':<10} {'Beklenen':<10}")
            print("  " + "-" * 50)

            active_topics = get_ros_topics()
            for topic, (name, expected_hz) in critical_topics.items():
                if topic in active_topics:
                    status = "AKTIF"
                    color = "\033[92m"  # yesil
                else:
                    status = "YOK"
                    color = "\033[91m"  # kirmizi
                reset = "\033[0m"
                print(f"  {name:<30} {color}{status:<10}{reset} {expected_hz:.0f} Hz")

            # Aktif topic sayisi
            print(f"\n  Toplam aktif topic: {len(active_topics)}")

            print("\n  [Ctrl+C ile cik]")
            time.sleep(3)

    except KeyboardInterrupt:
        print("\nMonitor kapatildi.")


if __name__ == "__main__":
    main()
