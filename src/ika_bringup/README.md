# ika_bringup

IKA 2026 araç-seviyesi launch orkestrasyonu, GCS yardımcı node'ları ve waypoint config.

## Sorumlu

Metehan (paket sahibi) — `CODEOWNERS` referansı.

## İçerik

| Bileşen | Tür | Görev |
|---|---|---|
| `launch/robot.launch.py` | launch | Gerçek araç bringup — sensor + control + perception + nav + fsm + shooting |
| `launch/gazebo_full_test.launch.py` | launch | Gazebo simülasyonu + tam stack |
| `launch/spawn_ika_car.launch.py` | launch | Sadece Gazebo'da aracı spawn et (URDF) |
| `launch/data_collection.launch.py` | launch | Gazebo waypoint sürüşü + etiketli kamera veri toplama |
| `waypoint_follower` | node | `waypoints.yaml` ile Gazebo hız komutu üretir |
| `image_capture` | node | Kameralardan periyodik JPG yakalar (dataset için) |
| `config/waypoints.yaml` | config | Parkur GPS waypoint listesi (Şanlıurfa koordinatları gerekli) |

## Kullanım

### Gerçek araç (Jetson)
```bash
ros2 launch ika_bringup robot.launch.py \
    autonomous:=true enable_shooting:=true enable_rosbag:=true
```

### Gazebo tam test
```bash
ros2 launch ika_bringup gazebo_full_test.launch.py use_mock:=false
```
`use_mock:=true` mock perception ile çalıştırır (YOLO modeli yokken test için).

### Gazebo veri toplama
```bash
ros2 launch ika_bringup data_collection.launch.py \
    output_dir:=$PWD/datasets/raw
# Ön kamera JPG'leri ve steering etiketleri yazılır.
```

Gerçek araçta çoklu sensör rosbag kaydı için `robot.launch.py`
`enable_rosbag:=true` ile başlatılır.

### Waypoint takibi
```bash
ros2 run ika_bringup waypoint_follower \
    --ros-args -p waypoint_file:=$(ros2 pkg prefix ika_bringup)/share/ika_bringup/config/waypoints.yaml
```

### Kamera kayıt (dataset)
```bash
ros2 run ika_bringup image_capture \
    --ros-args -p output_dir:=./datasets/raw -p capture_hz:=2.0
```

## Launch argümanları (`robot.launch.py`)

| Arg | Default | Açıklama |
|---|---|---|
| `use_sim_time` | `false` | Gazebo'da `true` |
| `autonomous` | `true` | `false` ise sadece manuel mod |
| `enable_shooting` | `false` | Atış node'unu başlatır |
| `enable_teleop` | `false` | xterm + teleop_twist_keyboard açar |
| `enable_rosbag` | `false` | `data/bags/` altına otomatik kayıt |

## Bağımlılıklar
- ika_sensor, ika_control, ika_perception, ika_navigation, ika_fsm, ika_shooting (zincirleme include)
- micro_ros_agent (Teensy ↔ Jetson seri köprüsü)
- nav2_bringup, slam_toolbox, robot_localization

## Troubleshooting

**Teensy bulunamıyor**: `ls /dev/ttyACM*` ile cihazı kontrol et. `control.launch.py` içinde `device:=/dev/ttyACM1` override.

**Kamera açılmıyor**: `v4l2-ctl --list-devices` (USB) veya `nvgstcapture-1.0` (CSI) ile cihazı doğrula. `cameras.launch.py` içinde `front_device:=/dev/video2` override.

**RPLIDAR S2 timeout**: USB izinleri için `sudo usermod -aG dialout $USER` + reboot.

**Nav2 başlamıyor**: `ros2 launch ika_navigation navigation.launch.py` tek başına çalıştırıp log incele; map → odom TF zinciri kontrol.

**Atış servoları cevap vermiyor**: Teensy `/shoot/fire_gpio`,
`/servo/pan_cmd` ve `/servo/tilt_cmd` topic'lerini doğrudan tüketir. `LASER_PIN=12`,
pan/tilt pinleri ve ayrı servo beslemesi kontrol edilmelidir.
