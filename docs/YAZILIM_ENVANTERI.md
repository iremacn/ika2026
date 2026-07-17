# IKA 2026 — Yazılım Ekibi Tam Teknik Envanter

> TEKNOFEST 2026 İnsansız Kara Aracı — ROS 2 Humble (Jetson Orin Nano) + Teensy 4.1 (micro-ROS) iki katmanlı monorepo.
> Bu doküman 7 paralel envanter raporunun (Platform/Araç-Dil-Kütüphane, Algı+Sensör, FSM+Atış+Kontrol, Nav+Bringup+Msgs+Desc, Firmware, Entegrasyon Haritası, Araç/Veri/Sim/CICD) tek sıralı, katman katman sentezidir.

**Durum etiketleri:** `çalışıyor` (kod + test yeşil) · `kısmi` (kod var, bağımlılık/koşullu degradation veya eksik yol) · `kanıt-bekliyor` (kod var ama çalıştığına dair kanıt/uyum yok) · `saha-bekliyor` (gerçek donanım/ROS ortamı/saha testi gerekir).

---

## 0. Özet Tablosu — Diller, Araçlar, Platformlar

### 0.1 Diller

| Dil | Kullanım | Konum | Durum |
|---|---|---|---|
| Python 3.10 | 7 ament_python ROS node paketi + scripts/*.py + datasets/*.py | `.github/workflows/build.yml`, `src/*/setup.py`, `scripts/` | çalışıyor |
| C++ (Arduino) | Teensy 4.1 firmware (`main.cpp` + `pid.h` + `config.h`) | `firmware/teensy/` | çalışıyor |
| C++17 (Gazebo) | sliding_obstacle ModelPlugin, `-Wall -Wextra -Wpedantic` | `simulation/gazebo/plugins/sliding_obstacle/` | çalışıyor |
| YAML | config (ekf/nav2/slam/perception), dataset, CI workflow, docker-compose | `src/*/config/`, `datasets/`, `.github/` | çalışıyor |
| XML / xacro | package.xml (10 paket, format 3), URDF/xacro, RViz config | `src/*/package.xml`, `src/ika_description/urdf/` | çalışıyor |
| Bash | kurulum, rosbag, docker, autostart scriptleri | `scripts/*.sh`, `docker/ros_entrypoint.sh` | çalışıyor |
| CMake (≥3.8) | ament_cmake paketler (ika_msgs rosidl, ika_description, sliding_obstacle) | `src/ika_msgs/`, `src/ika_description/` | çalışıyor |

### 0.2 Kütüphaneler / Framework'ler

| Kütüphane | Sürüm (kurulu / pin) | Rol | Durum |
|---|---|---|---|
| rclpy | ROS 2 Humble | Python node client lib (18 dosyada import) | çalışıyor |
| rclc / rclcpp + micro_ros_platformio | humble pinli (Issue #188) | Firmware + Gazebo plugin micro-ROS / ROS client | çalışıyor |
| ultralytics (YOLOv8) | 8.4.41 / `>=8.0.0` | 3-model ensemble inference | çalışıyor |
| OpenCV (opencv-python) + cv_bridge | 4.13.0 / `>=4.5.0` | lane/sign/shooting/kalibrasyon görüntü | çalışıyor |
| numpy | 2.2.6 / `>=1.21.0` | matris/kalibrasyon/benchmark | çalışıyor |
| scikit-learn (DBSCAN) | 1.8.0 / `>=1.0` (setup.py'de **duplike** satır) | moving_obstacle LIDAR cluster | çalışıyor |
| robot_localization | Humble | dual-EKF (odom+IMU+GPS) | kısmi |
| Nav2 / navigation2 + nav2_bringup | Humble | planner+controller+costmap+BT | saha-bekliyor |
| slam_toolbox | Humble | online_async SLAM | saha-bekliyor |
| tf2 (tf2_ros, tf2_geometry_msgs) | Humble | TF dönüşümleri | çalışıyor |
| vision_msgs | Humble | Detection2DArray (koşullu import) | kısmi |
| PyTorch (torch) | lazy import (try/except) | ultralytics .pt inference altyapısı; CPU Docker'da **kasten yok** | kısmi |
| TensorRT (.engine) | Jetson | ultralytics export; `.pt` fallback | saha-bekliyor |
| ONNX / onnxruntime-gpu | Jetson | export ara format | kısmi |
| Servo.h (Arduino) | Teensy | pan/tilt donanım PWM | çalışıyor |
| transforms3d / pyserial / smach | pip | quaternion / seri / (smach kullanılmıyor) | kısmi |
| matplotlib / PIL+pillow_heif | lazy / dev | benchmark/tune grafikleri, HEIC→JPG | kısmi |
| Standart ROS msg | std/sensor/geometry/nav/nav2/diagnostic/visualization_msgs | tüm node'lar | çalışıyor |

### 0.3 Araçlar (build / test / lint / kayıt / görsel)

| Araç | Rol | Durum |
|---|---|---|
| colcon | build/test orkestrasyonu (`--symlink-install`) | çalışıyor |
| pytest (+ pytest-cov) | 7 ROS paketi unit test | çalışıyor |
| flake8 + ament_flake8/pep257/copyright | `--max-line-length=120 --extend-ignore=E501,W503` | çalışıyor |
| compileall | offline statik sentaks (`-q src scripts datasets`) | çalışıyor |
| **clang-format** | CI job adında geçer ama config dosyası **YOK** | kanıt-bekliyor |
| git + GitHub Actions | CI: lint job + build-test job | çalışıyor |
| rosdep / vcstool | bağımlılık çözümü | çalışıyor |
| PlatformIO (pio) | Teensy build/upload/test | çalışıyor |
| Roboflow | dataset indirme | kısmi |
| Gazebo Classic / RViz2 / rqt_graph / rosbag2 | sim / görsel / KTR kanıt | çalışıyor (rqt saha-bekliyor) |
| Foxglove / GCS dashboard | sadece yorum referansı, aktif entegrasyon yok | kanıt-bekliyor |

### 0.4 Platformlar

| Platform | Tanım | Durum |
|---|---|---|
| ROS 2 Humble | dağıtım (her ortam jammy/humble) | çalışıyor |
| Jetson Orin Nano (L4T r36.2.0) | üst katman, `dustynv/ros:humble-...l4t-r36.2.0`, NVIDIA runtime | saha-bekliyor |
| Teensy 4.1 | alt katman MCU, 600 MHz, micro-ROS UART | çalışıyor |
| Ubuntu 22.04 (jammy) | ROS 2 OS | çalışıyor |
| macOS (geliştirme) | yerel dev; Docker `ros:humble-ros-base`, GPU yok, YOLO mock | çalışıyor |
| Docker (2 imaj) | CPU build/test (`ika2026-ros:humble`) + Jetson L4T (`ika-2026/jetson:dev`) | çalışıyor / saha-bekliyor |

### 0.5 Donanım Arayüzleri

- **micro-ROS UART serial 460800 baud** (Teensy↔Jetson, board_microros_distro=humble) — çalışıyor
- **USB cihazları**: Teensy `/dev/ttyACM0`, RPLIDAR `/dev/ttyUSB0`, kamera `/dev/video0` — saha-bekliyor
- **GPIO**: motor PWM/DIR, fren (NC), lazer, BYS heartbeat, pan/tilt servo, encoder — çalışıyor (kod), saha-bekliyor (donanım)
- **ELRS / CRSF**: yalnızca docs/ROADMAP'te; firmware'de **kod YOK** — saha-bekliyor

---

## 1. Donanım-Yazılım Platform Katmanı

**İki katman:**
- **Üst (Jetson Orin Nano 8GB)**: Ubuntu 22.04 + ROS 2 Humble + Docker. Perception (YOLOv8 + TensorRT), Nav2 + SLAM, FSM, atış. `ROS_DOMAIN_ID=42`.
- **Alt (Teensy 4.1)**: C++/PlatformIO, micro-ROS UART. 100 Hz PID, encoder odom, watchdog, fren/lazer/servo GPIO, BYS heartbeat.

**ROS 2 paket sayımı:** 9 `src` paketi (`ika_msgs, ika_sensor, ika_control, ika_perception, ika_navigation, ika_fsm, ika_shooting, ika_description, ika_bringup`) + 1 Gazebo plugin paketi (`sliding_obstacle`).

**Build türleri:** 7 ament_python + 3 ament_cmake (`ika_msgs`, `ika_description`, `sliding_obstacle`).

**RMW / DDS:** docker-compose `rmw_fastrtps_cpp`; Jetson systemd `rmw_cyclonedds_cpp`; micro-ROS DDS UART. `ROS_DOMAIN_ID=42` her ortamda. — çalışıyor

**Önemli sınırlama (CLAUDE.md):** Custom msg'lerin 5/6'sı üretimde kullanılmıyor; gerçek araçta kamera/LIDAR kalibrasyonu yapılmadı; Jetson eşzamanlı VRAM/FPS kanıtı bekliyor.

---

## 2. Firmware Katmanı (Teensy 4.1) — `firmware/teensy/`

Tek dosya `src/main.cpp` (558 satır) + `include/config.h` + `include/pid.h` + `test/test_pid.cpp` + `platformio.ini`.

### 2.1 Platform / Build

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `env:teensy41` | platform=teensy, board=teensy41, framework=arduino, f_cpu=600000000L | `platformio.ini:8-12` | çalışıyor |
| upload_protocol | `teensy-cli` (headless Jetson, DISPLAY yok), monitor 460800 | `platformio.ini:23,29` | çalışıyor |
| micro_ros_platformio | `board_microros_distro=humble` (master Mayıs 2025 default'u kilted'e çevirdi → rmw_test_fixture build fail, Issue #188), transport=serial | `platformio.ini:14-26` | çalışıyor |
| build_flags | tüm pinleri + sabitleri `-D` override + `-D MICRO_ROS_TRANSPORT_ARDUINO_SERIAL` | `platformio.ini:31-46` | çalışıyor |

### 2.2 micro-ROS init + executor

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| Node init | `teensy_motor_node` (default allocator → support_init → node_init_default) | `main.cpp:423-430` | çalışıyor |
| Epoch senkronu | `rmw_uros_sync_session(1000)`; odom stamp'i `rmw_uros_epoch_nanos()`, yoksa `millis()` fallback (EKF zaman tabanı) | `main.cpp:342-350,426-428` | çalışıyor |
| rclc executor | **6 handle** = 5 sub + 1 timer; `spin_some(1ms)` | `main.cpp:479-495,555` | çalışıyor |
| Statik bellek | motor_cmd_data[2] cap=2; feedback_data[5] cap=5; odom frame_id static char (heap yok) | `main.cpp:498-515,60-62` | çalışıyor |
| serial transport | `Serial.begin(460800)` + `set_microros_serial_transports(Serial)` + delay(2000) | `main.cpp:419-421` | kanıt-bekliyor |

### 2.3 Subscriber'lar (Jetson → Teensy)

| Topic | Tip | Callback / etki | Konum | Durum |
|---|---|---|---|---|
| `/motor_cmd` | Float32MultiArray[2] | `motor_cmd_callback` [left_mps, right_mps] | `main.cpp:433-436,171-198` | çalışıyor |
| `/brake/command` | Bool | `set_brake(data)`; true → target=0 | `main.cpp:439-442,203-211` | çalışıyor |
| `/shoot/fire_gpio` | Bool | `set_laser(data)` | `main.cpp:445-448,217-220` | çalışıyor |
| `/servo/pan_cmd` | Float32 | lazer aktifse yutulur, değilse `pan_servo.write(clamp 0..180)` | `main.cpp:451-454,234-238` | çalışıyor |
| `/servo/tilt_cmd` | Float32 | aynı interlock + `tilt_servo.write` | `main.cpp:455-458,240-244` | çalışıyor |

### 2.4 Publisher'lar (Teensy → Jetson)

| Topic | Tip | Detay | Konum | Durum |
|---|---|---|---|---|
| `/odom` | nav_msgs/Odometry | 50 Hz, frame=odom child=base_link, pose+twist. **Sadece topic; TF'i odom-EKF yayınlar** | `main.cpp:461-464,332-361` | çalışıyor |
| `/motor_feedback` | Float32MultiArray[5] | [L_mps, R_mps, L_ticks, R_ticks, watchdog_ok] 50 Hz. **battery_voltage payload'da YOK** | `main.cpp:467-470,363-371` | çalışıyor |

### 2.5 Kontrol döngüsü + PID

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| control_timer 100 Hz | `RCL_MS_TO_NS(1000/PID_LOOP_HZ)`, PID_LOOP_HZ=100 → 10ms | `main.cpp:473-476,495` | çalışıyor |
| `PIDController` | P + I (anti-windup clamp i_max) + D (dt≤0→0); çıkış clamp. KP=0.8 KI=0.1 KD=0.05, çıkış [-255,255] | `pid.h:8-52`, `config.h:82-86` | çalışıyor |
| pid_left / pid_right | iki instance; brake veya watchdog-fail+target0 → çıkış 0 + reset | `main.cpp:71-72,307-317` | çalışıyor |
| `drive_motor()` | output≥0 → DIR HIGH + analogWrite; <0 → DIR LOW + |output|. 8-bit | `main.cpp:115-123` | çalışıyor |
| PWM 20 kHz / 8-bit | `analogWriteFrequency(...,20000)` + `analogWriteResolution(8)` | `main.cpp:413-416` | çalışıyor |
| `stop_motors()` | her iki PWM=0 (boot/lazer/fail-safe) | `main.cpp:125-128` | çalışıyor |
| dt sanity | dt≤0 veya >0.1 → 0.01'e zorla | `main.cpp:273-278` | çalışıyor |

### 2.6 Odometri + encoder

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| Encoder ISR (L/R) | B pini HIGH→tick++ değilse-- (quadrature yön), `attachInterrupt(...RISING)`, volatile | `main.cpp:98-110,408-411` | çalışıyor |
| `ticks_to_mps()` | rev=Δticks/CPR(1440); dist=rev*2π*0.15; /dt | `main.cpp:249-254` | çalışıyor |
| Diferansiyel odom | d_yaw=(R−L)/**0.993** (wheel_separation HARDCODE, config.h'de yok), x+=center·cos(yaw), y+=center·sin(yaw) | `main.cpp:322-330,356-357` | kanıt-bekliyor |
| `yaw_to_quaternion()` | z=sin(yaw/2), w=cos(yaw/2) | `main.cpp:259-264` | çalışıyor |
| ROS_PUBLISH_HZ=50 | her 2 PID tick'inde yayın (counter≥PID_LOOP_HZ/ROS_PUBLISH_HZ) | `config.h:113`, `main.cpp:335` | çalışıyor |

### 2.7 Güvenlik (watchdog / fren / lazer / BYS)

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| Watchdog 200ms | `millis()-last_cmd_time > 200` → ilk fail'de set_brake(true) idempotent + watchdog_ok=false + target=0 | `main.cpp:280-293`, `config.h:107-109` | çalışıyor |
| `set_brake()` NC fren | 24V NC: engage=true → LOW → fren TUTAR (fail-safe); false → HIGH → çözülür | `main.cpp:130-135`, `config.h:39-43` | çalışıyor |
| `clamp_motor_cmd()` | ±MOTOR_CMD_MAX_ABS_MPS=4.0 m/s fiziksel sınır | `main.cpp:137-141`, `config.h:97-99` | çalışıyor |
| motor_cmd validasyon | size≠2/NULL/NaN/Inf reddi; lazer aktifken |hareket|>0.001 reddi → `reject_motor_cmd_fail_safe()` (target0 + watchdog_ok=false + fren) | `main.cpp:171-198,143-148` | çalışıyor |
| `set_laser()` interlock | enable → target0 + stop_motors + set_brake(true) + LASER HIGH + since=millis(); şartname: lazerde araç+yönlendirici hareket edemez | `main.cpp:150-166` | çalışıyor |
| `laser_safety_tick()` | active & since≥LASER_MAX_ON_MS(1300) → set_laser(false) | `main.cpp:544-549`, `config.h:57-59` | çalışıyor |
| pan/tilt hareket kilidi | callback başında `if(laser_active) return` | `main.cpp:235,241` | çalışıyor |
| `bys_heartbeat_tick()` 10 Hz | 50ms HIGH/50ms LOW kare dalga; watchdog_ok=false → sabit LOW → BYS AND kapısı kontaktörü açar | `main.cpp:526-542`, `config.h:47-50` | çalışıyor |
| `clamp_deg()` | servo 0-180 clamp | `main.cpp:228-232` | çalışıyor |
| `setup()` güvenli boot | pinMode + servo attach + encoder pullup/RISING; boot: stop_motors + brake(true) + heartbeat LOW + laser LOW + servo 90° | `main.cpp:381-519` | çalışıyor |
| LED durum | watchdog_ok → 500ms blink; fail → sabit HIGH | `main.cpp:374-375` | çalışıyor |
| `loop()` | sadece `spin_some(1ms)` + `bys_heartbeat_tick()` + `laser_safety_tick()` | `main.cpp:554-558` | çalışıyor |
| pan/tilt servo (MG996R) | attach(pin,500,2500), 50 Hz, neutral 90°; boot'ta 90° | `main.cpp:225-226,392-393`, `config.h:61-74` | çalışıyor |

### 2.8 GPIO Pin Atamaları (`config.h` + `platformio.ini`)

| Pin | İşlev | Konum |
|---|---|---|
| 2 / 3 | Sol motor PWM / DIR | `config.h:12-17` |
| 4 / 5 | Sağ motor PWM / DIR | `config.h:18-23` |
| 6 / 7 | Sol encoder A (interrupt) / B (yön), INPUT_PULLUP | `config.h:26-31` |
| 8 / 9 | Sağ encoder A / B | `config.h:32-37` |
| 10 | Fren (24V NC, LOW=aktif) | `config.h:41-43` |
| 11 | BYS heartbeat (10 Hz) | `config.h:47-50` |
| 12 | Lazer (HIGH=ON, MAX_ON=1300ms) | `config.h:54-59` |
| 13 | Durum LED (onboard) | `config.h:77-79` |
| 14 / 15 | Servo pan / tilt | `config.h:61-70` |

**Sabitler:** ENCODER_CPR=1440, WHEEL_RADIUS=0.15m, MOTOR_CMD_MAX_ABS_MPS=4.0, PID_LOOP_HZ=100, WATCHDOG_TIMEOUT_MS=200, ROS_PUBLISH_HZ=50, MICROROS_BAUD=460800.

### 2.9 Firmware Test

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `test_pid.cpp` | Self-contained runner (Unity yok), ASSERT_TRUE/NEAR + RUN_TEST. 12 test: P response/scaling, integral windup/accum, derivative/zero-dt, reset, output clamp pos/neg/bounds, asymmetric. Host: `g++ -std=c++11`; PIO: `pio test -e native` | `firmware/teensy/test/test_pid.cpp:1-314` | çalışıyor |

---

## 3. Sensör Katmanı (`ika_sensor`)

**Kritik bulgu:** `ika_sensor/ika_sensor/` altında **tek kodlanan node = `sensor_health_node.py`**. RPLIDAR, 3 kamera, dual-EKF, navsat_transform **harici ROS paketleri** olup yalnız launch+yaml ile yapılandırılır. BNO085 IMU ve ZED-F9P GPS sürücü node'ları hiçbir pakette **kodlanmamış** (yalnız topic adları tüketilir).

### 3.1 sensor_health_node

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `SensorHealthNode` | 7 sensör frekans takibi: lidar(/scan 10/min5), camera_front/aim/rear(30/min10), imu(100/min50), gps(10/min1), odom(50/min20). 1Hz timer Hz sayar: ≥min OK, <min&<5s WARN, yok ERROR | `src/ika_sensor/ika_sensor/sensor_health_node.py` | çalışıyor |
| Ek izleme | EKF kovaryans (cov[0],cov[7] pose; cov[35] yaw; eşik 1.0/0.5 → divergence → otonom disable); motor_feedback (<5 alan WARN, watchdog≥0.5); batarya (alan[5]; yoksa BMS varsayımı → WARN ama bloklamaz; empty=20V full=29.4V) | aynı | çalışıyor |
| DiagnosticArray + autonomy gate | her cycle overall + 7 sensör + ekf + motor + battery = **N+4 status**; `/autonomy_enable = sensors_ok & motors_ok & battery_ok & !emergency` | `:237-406` | çalışıyor |
| `test_sensor_health.py` | 5 sınıf: FrequencyCalc, StatusTransitions, DiagnosticFormat(N+4), SensorCallback, MotorFeedback (batarya eksik WARN) | `src/ika_sensor/test/test_sensor_health.py` | çalışıyor |

**SUB:** `/scan`, `/camera/{front,aim,rear}/image_raw`, `/imu/data`, `/gps/fix`, `/odom`, `/fsm/state`, `/emergency_stop`, `/motor_feedback`, `/odometry/filtered`.
**PUB:** `/diagnostics` (DiagnosticArray), `/autonomy_enable` (Bool→FSM), `/system_status` (SystemStatus, yoksa atlanır).

### 3.2 Config'ler

| Config | Detay | Konum | Durum |
|---|---|---|---|
| `ekf.yaml` — DUAL-EKF | **P0-2 fix**: (1) `ekf_filter_node_odom` (world=odom, encoder+IMU, GPS YOK → sıçramasız odom→base_link); (2) `ekf_filter_node_map` (encoder+IMU+GPS → map→odom). 50Hz, two_d_mode=false (3D rampa), imu0 gravity removal, 15-bool config | `src/ika_sensor/config/ekf.yaml` | kısmi |
| `navsat_transform.yaml` | freq=10, magnetic_declination=0.0698 (~4° TR), zero_altitude=true, broadcast_utm=true, use_odometry_yaw=false → `/gps/odom` YALNIZ map-EKF'e | `src/ika_sensor/config/navsat_transform.yaml` | kısmi |
| `rplidar.yaml` | RPLIDAR S2: /dev/ttyUSB0, baud=1000000, frame=laser_link, scan_mode='Sensitivity' | `src/ika_sensor/config/rplidar.yaml` | saha-bekliyor |

### 3.3 Launch'lar

| Launch | Detay | Konum | Durum |
|---|---|---|---|
| `sensors.launch.py` | orchestrator: rplidar_ros + cameras include + 2 EKF + navsat + sensor_health + static TF (base→laser 0,0,0.40; base→gps -0.20,0,0.45). publish_static_tf arg | `src/ika_sensor/launch/sensors.launch.py` | kısmi |
| `cameras.launch.py` | front: v4l2_camera USB IMX335 1280x720 → `/camera/front/image_raw`; aim: gscam CSI IMX296 Global Shutter 1456x1088@60; rear: gscam CSI IMX477 1920x1080@30. use_csi=false dev'de sadece front | `src/ika_sensor/launch/cameras.launch.py` | kısmi |

### 3.4 Kalibrasyon — **SCRIPT YOK** (önemli eksik)

Grep ile `calibr|extrinsic|intrinsic|charuco|checkerboard` → `ika_sensor`/`ika_perception` içinde **hiç eşleşme yok**. CLAUDE.md ile tutarlı: 3 kamera intrinsic + LIDAR-kamera extrinsic kalibrasyonu yapılmadı. Static TF değerleri placeholder ölçüm. (Kalibrasyon araç scriptleri `scripts/` altında var — §13.1.) — **saha-bekliyor**

---

## 4. Algı Katmanı (`ika_perception`)

5 node + 2 config + dataset/model referansı. ADR-003 (moving_obstacle LIDAR-only) + ADR-004 (17 sınıf ensemble) aktif.

### 4.1 Node'lar

| Node | Detay | SUB → PUB | Konum | Durum |
|---|---|---|---|---|
| `yolo_detector_node` | YOLOv8 multi-model: 3 model her frame `predict(imgsz=640)`, tek Detection2DArray'de birleşir. conf=0.5. **id_map modelin gerçek `model.names` sırasından** (config'e kör güvenmez, P1-3); uyumsuzlukta hata loglar. OBSTACLE_CLASSES için pinhole derinlik (depth=obstacle_depth·100/bbox_w, 1-15m) → PointCloud2. vision_msgs yoksa graceful degradation | `/camera/front/image_raw` (**BEST_EFFORT zorunlu P0-3**) → `/detections`, `/perception/detection_image`, `/perception/obstacle_cloud` + `/perception/obstacle_points` | `yolo_detector_node.py` | kısmi |
| `lane_detector_node` | Saf OpenCV: ROI alt yarı → HSV inRange (beyaz [0,0,180]-[180,50,255]) → Canny → HoughLinesP(rho1,θπ/180,thr50,minLen50,maxGap100) → çizgi uçları 3D sanal duvar → PointCloud2. config canny_low=75 override | `/camera/front/image_raw` → `/lane/pointcloud`, `/lane/debug_image` | `lane_detector_node.py` | çalışıyor |
| `sign_reader_node` | **OCR YOK** — YOLO sınıf adı→FSM komutu. conf=0.6, cooldown=3.0s. Regex `^sign_(\d{2})$` (1≤n≤11)→`parkur_sign:N`; sign_stop→stop; sign_11_end→`parkur_sign:end`. vision_msgs yoksa ERROR devre dışı | `/detections` → `/sign/command` (String) | `sign_reader_node.py` | çalışıyor |
| `moving_obstacle_tracker` | **ADR-003 LIDAR-only**: LaserScan → kartezyen (0.5-12m) → DBSCAN(eps0.20,min4) → genişlik filtre (0.8-1.2m §6.8) → alpha-beta tracker (kalman_alpha0.6) → hız filtre (0.10-0.50 m/s). **P1-1 fix**: hız predict ÖNCESİ gerçek poza göre ölçülür. age≥3 teyit, max_missed=5 prune. sklearn yoksa numpy O(n²) fallback | `/scan` (BEST_EFFORT) → `/perception/moving_obstacle` (Pose), `.../velocity` (Twist), `.../detected` (Bool), `.../marker` | `moving_obstacle_tracker.py` | çalışıyor |
| `cone_lidar_marker_node` | **Gerçek-araç dayanıklı koni kaçınma** (ADR-004): YOLO koni bbox → bearing; o bearingdeki LIDAR dönüşlerinin en yakın grubu → koni (x,y) LIDAR'dan (kalibrasyonsuz, pitch/zemin dayanıklı). Taban diski × dikey kolon → cone_cloud. Kayar engel etabında (stage=6) bastırılır | `/scan` + `/detections` + camera_info + `/fsm/current_stage` → `/perception/cone_cloud` | `cone_lidar_marker_node.py` | çalışıyor |
| ~~`mock_perception_node`~~ | **KALDIRILDI (2026-07-16)**: sim'de algı tamamen gerçek YOLO'ya devredildi. Etap tabelaları/atış hedefi mesh'e gömülü fiziksel objeler; koni + tabela + hedef gerçek YOLO ile tespit edilir (yalnız atış `mock_shoot` ile simüle) | — | (silindi) | kaldırıldı |

### 4.2 Config + Veri + Model

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `perception_params.yaml` | 4 node param: yolo (3 .engine, conf0.5, device'0', obstacle_depth5.0), lane (HSV/canny75-150/hough/roi0.5/wall3.0), sign (conf0.6), tracker (range0.5-12, DBSCAN0.20/4, width0.8-1.2, speed0.10-0.50, alpha0.6) | `src/ika_perception/config/perception_params.yaml` | çalışıyor |
| ~~`mock_objects_*.yaml`~~ | **KALDIRILDI (2026-07-16)**: mock_perception ile birlikte silindi (5 dosya). Etap/atış tetikleri artık gerçek YOLO → sign_reader zincirinden | (silindi) | kaldırıldı |
| `cone_best.pt / barrier_best.pt / best-3.pt` | 3 YOLOv8 ağırlık (`models/`, ~6.2MB, .gitignore). cone(1:**'Duba'** → yolo_detector `duba→cone` eşler), barrier(1:'barrier'; dosya yoksa o model atlanır), best-3(15 sınıf). **.engine YOK → .pt fallback** | `models/` | çalışıyor |
| `ika_dataset.yaml` | nc=15, 0:sign_01..14:target (sıra KORUNMALI = model.names). Otorite ADR-004 | `datasets/ika_dataset.yaml` | çalışıyor |
| `perception_params` çıktı haritası | FSM'e: /detections, moving_obstacle/detected, autonomy_enable, mock/target. Nav2'ye: obstacle_cloud (yolo layer), lane/pointcloud (lane layer), /scan | — | kısmi |

### 4.3 Test

| Test | Detay | Konum | Durum |
|---|---|---|---|
| `test_lane_detector.py` | 4-5 sınıf (HSV, Canny, Hough, PointCloud2, FullPipeline), sentetik numpy, ROS-spin'siz | `src/ika_perception/test/test_lane_detector.py` | çalışıyor |

**Kurulu sürümler:** ultralytics 8.4.41, sklearn 1.8.0, opencv 4.13.0, numpy 2.2.6. (setup.py'de scikit-learn **duplike** listelenmiş.)

---

## 5. Karar Katmanı (`ika_fsm`) — 14 state, 3 koşu modu, 20 Hz

`FSMNode` (`fsm_node.py`): 16+ parametre, 12 sub + 6 pub, 20 Hz `_fsm_loop` + startup timer. Tüm paket `version=0.1.0`, ament_python. **FSM nihai `/cmd_vel`'i ASLA yazmaz — yalnız `/cmd_vel/safety` override.**

### 5.1 State enum (14) ve setler

- **7 top-level**: BASLANGIC_KONTROL, BEKLEME_IDLE, MANUEL_MOD, YARI_OTONOM, TAM_OTONOM, ACIL_DURDURMA, YARIS_TAMAMLANDI
- **6 TAM_OTONOM substate**: SERIT_TAKIP, ENGEL_ALGILAMA, TABELA_OKUMA, RAMPA_MODU, ATIS_MODU, HIZLANMA
- **1 YARI_OTONOM substate**: HANDOVER_OPERATOR (`test_fsm.py` `len(State)==14` doğrular) — `fsm_node.py:52-71` — çalışıyor

| Set | İçerik | Konum |
|---|---|---|
| MOVING_STATES (brake False) | MANUEL, YARI_OTONOM, TAM_OTONOM, SERIT_TAKIP, HIZLANMA, TABELA_OKUMA | `:98-105` |
| STOPPED_STATES (brake True) | BASLANGIC, BEKLEME_IDLE, ACIL, YARIS_TAMAMLANDI, ATIS_MODU, HANDOVER. (RAMPA/ENGEL dinamik) | `:106-113` |
| AUTONOMOUS_STATES | {YARI_OTONOM, TAM_OTONOM} + iki substate seti | `:75-85` |
| StartupCheck enum | SENSOR→MOTOR→BATTERY→CONNECTION→DONE | `:116-123` |

### 5.2 Koşu modları (3)

`run_mode` string. `/run_mode` (kumanda A/B/C) veya `/fsm/command` (start_manual/yari/auto). manuel=ELRS tam operatör; yari_otonom=otonom seyir + atışta operatöre devir; tam_otonom=resmi otonom alt-FSM. — `:184,390-428` — çalışıyor

### 5.3 Handler'lar

| Handler | Detay | Konum | Durum |
|---|---|---|---|
| `_handle_baslangic` | `_advance_startup`: SENSOR(IMU)→MOTOR(watchdog idx4 + 1s recency)→BATTERY(system_status+battery_ok)→CONNECTION(/system_status 2s heartbeat=Jetson canlı)→DONE→IDLE. timeout 10s → ACIL | `:586-588,449-503` | saha-bekliyor |
| `_handle_idle` | `_stop_vehicle` + run_mode'a göre geçiş (otonom autonomy_enabled koşuluyla) | `:590-601` | çalışıyor |
| `_handle_manuel` | no-op; cmd_vel ELRS→teleop_bridge'den, arbiter MANUAL_STATES geçirir | `:603-605` | çalışıyor |
| `_handle_yari_otonom` | öncelik: pitch→RAMPA, sign→TABELA, obstacle→ENGEL, target&!completed→HANDOVER. default Nav2 serit | `:607-624` | çalışıyor |
| `_handle_tam_otonom` | hemen SERIT_TAKIP | `:626-628` | çalışıyor |
| `_handle_handover` | stop+brake; `/operator/handover_done` bekle; timeout 30s → IDLE (P1-7) | `:630-641` | çalışıyor |
| `_handle_serit_takip` | default Nav2; pitch→RAMPA, sign→TABELA, target&!completed→ATIS, obstacle→ENGEL | `:643-659` | çalışıyor |
| `_handle_engel` | **P0-4**: obstacle yoksa SERIT'e dön; moving_obstacle (slider §6.8) → FSM aktif `_stop_vehicle` (Nav2'ye güvenmez); statik (cone/barrier) Nav2 costmap'e bırak | `:661-677` | çalışıyor |
| `_handle_tabela` | sign parse: stop→dur+fren+2s→SERIT; parkur_sign:end→YARIS_TAMAMLANDI; parkur_sign:N→log+SERIT; speed_limit:kmh→1-80 doğrula+`/fsm/speed_limit_kmh` | `:679-732` | çalışıyor |
| `_handle_rampa` | %45 DUR-KALK: pitch<thresh·0.5→fren aç+SERIT; aksi 2s sonra ortada DUR+fren; ramp_stop_duration 2s `_stop_vehicle` tekrar; bitince devam | `:734-771` | çalışıyor |
| `_handle_atis` | giriş <0.2s tek `/shoot/trigger=True` (idempotent); shoot_completed→SERIT; timeout 30s → `/shoot/trigger=False` abort+SERIT (P1-8). retry shooting_node'da | `:773-805` | çalışıyor |
| `_handle_hizlanma` | 30m sprint: start_pos kaydet+fren aç; `linear.x=min(sprint_max, accel·t)` açık döngü → `/cmd_vel/safety`; dist≥30 veya 20s → dur+fren; 2s sonra IDLE | `:807-847` | saha-bekliyor |
| `_handle_acil` | stop + brake(True), motorsuz | `:849-852` | çalışıyor |
| `_handle_yaris_tamamlandi` | terminal (sign_11_end), stop+brake, çıkış yok | `:854-857` | çalışıyor |

### 5.4 Fail-safe + callback'ler

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `_fsm_loop` | (1) emergency & ≠ACIL → ACIL; (2) !autonomy & state∈AUTONOMOUS → ACIL; (3) `/fsm/state` yayın; (4) dispatch; `_change_state` MOVING→brake False / STOPPED→True | `:547-581` | çalışıyor |
| `_imu_cb` | quaternion→roll/pitch (clamp asin); sensors_ok=True | `:300-310` | çalışıyor |
| `_detections_cb` | score≥thresh; target→ATIS/HANDOVER bayrak, obstacle_classes→yolo_obstacle; target yoksa completed reset | `:360-383` | kısmi |
| `_sign_cb` | parkur_sign:N (1-11) → current_stage + `/fsm/current_stage` Int32; rakamsız değer stage'i bozmaz | `:318-330` | çalışıyor |

### 5.5 Publisher (6) / Subscriber (12)

**PUB:** `/fsm/state` (String), `/fsm/current_stage` (Int32), `/cmd_vel/safety` (Twist override), `/brake/command` (Bool), `/shoot/trigger` (Bool), `/fsm/speed_limit_kmh` (Float32) — `:269-282` — çalışıyor
**SUB:** `/imu/data`, `/odometry/filtered`, `/sign/command`, `/emergency_stop`, `/fsm/command`, `/run_mode`, `/shoot/status`, `/autonomy_enable`, `/perception/moving_obstacle/detected`, `/motor_feedback`, `/system_status`(ops), `/detections`(ops), `/operator/handover_done` — `:222-267` — kısmi

### 5.6 Parametreler (gerçek değerler)

ramp_pitch_threshold_deg=15.0, ramp_stop_duration_sec=2.0, shoot_max_attempts=3, startup_check_timeout_sec=10.0, detection_confidence_threshold=0.5, target_class='target', obstacle_classes=[cone,barrier,slider], sprint_distance_m=30.0, sprint_max_speed_mps=3.0, sprint_acceleration_mps2=1.5, sprint_timeout_sec=20.0, sprint_stop_hold_sec=2.0, handover_timeout_sec=30.0, atis_timeout_sec=30.0, motor_feedback_timeout_sec=1.0, system_status_timeout_sec=2.0, startup_checks_enabled=True. — `fsm_node.py:132-243`, `launch/fsm.launch.py` — çalışıyor

### 5.7 Test

`test_fsm.py`: 33 test — State enum 14, init=BASLANGIC, baslangic→idle, serit→rampa(pitch±)/tabela, rampa dur-kalk, atis enter/exit/completed, acil override (parametrize), tabela stop/parkur/end/speed/unknown, start_auto startup bypass edemez, sprint odom yok/30m, IMU quaternion. — `src/ika_fsm/test/test_fsm.py` — çalışıyor

---

## 6. Atış Katmanı (`ika_shooting`) — PID + 3 deneme + lazer supervisor

`ShootingNode` (`shooting_node.py`, node='shooting_node', version=0.1.0): 9 param, `/shoot/trigger` + aim kamera (BEST_EFFORT) sub, 4 pub, 20 Hz `_fire_supervisor`.

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| Pan/tilt PID | error_x/y=t−c; adj=kp·err+ki·Σ+kd·Δ; angle=clamp(0,180,90−adj). → `/servo/pan_cmd`, `/servo/tilt_cmd` | `:196-226` | saha-bekliyor |
| 3 deneme retry | `_trigger_cb` idempotent (armed); `_begin_attempt` count++; err<center_tol→lock→`_fire`; `_end_fire` success++; `_end_attempt`: attempt<max→sonraki, yoksa armed=False + COMPLETED_n/m veya FAILED_ALL | `:123-283` | saha-bekliyor |
| **Lazer supervisor (kamera-bağımsız, 20Hz)** | firing & elapsed≥laser_duration+0.2s → zorla `_end_fire(False)` (lazer HIGH kalmaz, **P0 fix**); !locked & attempt_elapsed>timeout → `_end_attempt(False)` (kamera ölü→FSM kilitlenmesin) | `:95-122` | çalışıyor |
| `_aim_cb` | armed? firing? → laser_duration sonra end_fire; bgr8; target=`_detect_target`; None→SEARCHING; aksi PID+merkez→lock+fire veya TRACKING | `:160-239` | saha-bekliyor |
| `_fire / _end_fire` | fire: `/shoot/fire_gpio=True` + FIRING; end_fire: =False + success→++ + end_attempt | `:244-263` | saha-bekliyor |
| `target_detector.detect_red_target_center` | Saf fn: BGR→HSV, 2 kırmızı aralık (low[0,80,50]-[12,255,255], high[165..]-[180..]) bitwise_or; MORPH_CLOSE+OPEN 5x5; contour area≥min, aspect 0.5-2.0, circularity≥0.35; skor=area·circ max centroid. Beyaz zemin tek başına yetersiz | `target_detector.py:7-61` | çalışıyor |

**PUB/SUB:** Sub `/shoot/trigger`, `/camera/aim/image_raw` (BEST_EFFORT P0-3); Pub `/servo/pan_cmd`, `/servo/tilt_cmd`, `/shoot/fire_gpio`, `/shoot/status`. — saha-bekliyor

**Parametreler:** aim_camera_topic=/camera/aim/image_raw, target_center_tolerance_px=5 (±5px), servo_kp=0.003, servo_ki=0.0001, servo_kd=0.001, laser_duration_sec=1.0, max_attempts=3, attempt_timeout_sec=8.0, minimum_target_area_px=100.0.

**Test:** `test_shooting.py` — PID (zero/pos/neg/clamp), target (kırmızı/centroid 320/240/düz beyaz None/karanlık None/küçük gürültü None), retry (attempt 1→3, fail retry, 3 başarı, COMPLETED/FAILED_ALL). — çalışıyor

---

## 7. Kontrol Katmanı (`ika_control`) — arbiter + teleop_bridge

### 7.1 cmd_vel_arbiter (tek yetkili `/cmd_vel` yayıncı)

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `CmdVelArbiterNode` | 3 Twist sub + `/fsm/state` + `/emergency_stop`; 20 Hz `_publish_selected` | `cmd_vel_arbiter_node.py:28-75` | çalışıyor |
| `_select_command` | (1) emergency veya STOPPED_STATES → 0; (2) taze safety → safety (safety>nav); (3) MANUEL → taze /cmd_vel/manual yoksa 0; (4) fsm_state varsa → taze /cmd_vel/navigation; (5) fsm yoksa → allow_*_without_fsm flag (default false→0) | `:99-117` | çalışıyor |
| Setler | STOPPED_STATES={BASLANGIC, BEKLEME_IDLE, HANDOVER, ATIS, ACIL, YARIS_TAMAMLANDI}; MANUAL_STATES={MANUEL_MOD} | `:17-25` | çalışıyor |
| Tazelik+sanitize | NaN/Inf reddi; now−stamp>0.25s→None (bayat→0); clamp ±3.0 lin / ±2.0 ang; time.monotonic | `:77-129` | çalışıyor |

### 7.2 teleop_bridge (cmd_vel → Teensy)

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `TeleopBridgeNode` | `/cmd_vel` → `/motor_cmd` Float32MultiArray[L,R]; 20 Hz watchdog | `teleop_bridge_node.py:24-61` | saha-bekliyor |
| Kinematik + curvature clamp | vL=vx−wz·L/2, vR=vx+wz·L/2 (L=0.993). **P1.12**: max(|vL|,|vR|)>max_lin → orantılı küçült (eğriyi koru) | `:63-104` | çalışıyor |
| Watchdog (yayın KESME) | NaN/Inf reddi + last_cmd_time **güncellenmez**; elapsed>0.5s → `/motor_cmd` yayını DURUR (eskiden [0,0]→sağlıklı sayılıyordu, **P0 fix**); Teensy 200ms HW watchdog → fren | `:106-123` | çalışıyor |

**Parametreler (`control_params.yaml`):** teleop_bridge: wheel_separation=0.993, wheel_radius=0.15, max_linear=3.0, max_angular=2.0, cmd_timeout=0.5. arbiter: command_timeout=0.25, max_linear=3.0, max_angular=2.0, allow_manual_without_fsm=false, allow_navigation_without_fsm=false.

**Launch:** `control.launch.py` — arbiter + teleop_bridge (enable_motor_bridge koşulu) + micro_ros_agent (serial /dev/ttyACM0 460800).

**Test:** `test_cmd_vel_arbiter.py` (9) + `test_teleop_bridge.py` (kinematik, clamp, watchdog, param doğrulama). — çalışıyor

---

## 8. Navigasyon Katmanı (`ika_navigation`) — Nav2 + SLAM + GPS

### 8.1 Nav2 config (`nav2_params.yaml`)

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| bt_navigator | global_frame=map, base=base_link, odom_topic=/odometry/filtered, 13 plugin_lib | `:5-25` | çalışıyor |
| controller DWB | 20Hz, max_vel_x=2.0, max_vel_theta=1.5, acc_lim_x=2.5, vx/vtheta_samples=20, sim_time=1.7; SimpleProgress/GoalChecker (xy_tol0.5, yaw_tol0.25); 7 critic | `:27-92` | saha-bekliyor |
| planner GridBased | NavfnPlanner, freq=5.0, tolerance=0.5, use_astar=true, allow_unknown=true | `:94-102` | saha-bekliyor |
| behavior_server | spin + backup + wait | `:104-112` | saha-bekliyor |
| local_costmap | rolling 6x6m, res0.05, robot_radius0.55, 10Hz, frame=odom. Layers: obstacle(/scan raytrace10m), **yolo_obstacle**(/perception/obstacle_cloud, clearing P0-13), **lane**(/lane/pointcloud, max_h0.5, clearing), inflation(scale3.0, radius0.8) | `:114-180` | saha-bekliyor |
| global_costmap | frame=map, radius0.55, res0.05, track_unknown, 2Hz. Layers: static, obstacle(/scan), inflation(radius1.0). **yolo/lane global'de YOK** | `:182-212` | saha-bekliyor |

### 8.2 SLAM (`slam_params.yaml`)

async online; odom_frame=odom, map_frame=map, base=base_link, scan=/scan, mode=mapping. res0.05, max_laser_range=18.0 (RPLIDAR S2), map_update_interval=2.0, transform_publish_period=0.02, loop closing açık, scan_buffer=10, stack=40MB. — `:4-63` — saha-bekliyor

### 8.3 Node'lar

| Node | Detay | Konum | Durum |
|---|---|---|---|
| `geo_utils.gps_delta_to_enu_m()` | Pure fn: north_y=Δlat·111000, east_x=Δlon·111000·cos(lat). Düzlem yaklaşımı (kısa mesafe) | `geo_utils.py:6-25` | çalışıyor |
| `GpsWaypointNavigator` | NavSatFix→Nav2 NavigateToPose. Sub /gps/fix (status<0 & NaN/Inf reddi P1-10), /gps/odom, /gps_waypoint/start. Pub /gps_waypoint/reached. haversine (R=6371000) reach. **0/0 placeholder dispatch reddi P1.9**. auto_start=False default | `gps_waypoint_navigator.py:36-209` | saha-bekliyor |
| `SpeedLimitAdapter` | `/fsm/speed_limit_kmh`→m/s→SetParameters `controller_server` FollowPath.max_vel_x. default_max_vel=3.0 | `speed_limit_adapter.py:28-101` | saha-bekliyor |

### 8.4 Launch + paket

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `navigation.launch.py` | SLAM+Nav2. slam_mode=true(mapping)/false(localization+map). **SetRemap /cmd_vel→/cmd_vel/navigation** + nav2_bringup include. gps_waypoint (IfCondition, default kapalı), speed_limit_adapter (her zaman) | `:42-121` | çalışıyor |
| setup.py/package.xml | ament_python; entry: gps_waypoint_navigator, speed_limit_adapter. maps/ glob ama dizin yok. maintainer=yasin | — | çalışıyor |

**Test:** `test_gps_waypoint.py` — TestHaversine (zero/1km/symmetric/950km), TestDeltaToMapApprox, TestGoalToleranceLogic (strict <). `conftest.py` rclpy_init fixture. — çalışıyor

---

## 9. Mesaj + Model (`ika_msgs`, `ika_description`)

### 9.1 ika_msgs — 6 custom msg (5/6 üretimde KULLANILMIYOR)

| Msg | Alanlar (özet) | Konum | Durum |
|---|---|---|---|
| `SystemStatus` (**AKTİF**) | sensors/battery/motors_ok, emergency_stop, autonomous_mode, battery_voltage/percent, fsm_state, jetson/motor_temp_c | `msg/SystemStatus.msg` | çalışıyor |
| `MotorCommand` | left/right_speed_mps, brake_engage, high_torque_mode | `msg/MotorCommand.msg` | kanıt-bekliyor |
| `MotorFeedback` | L/R speed, L/R ticks, battery_voltage, brake_engaged, watchdog_ok (firmware'de battery YOK) | `msg/MotorFeedback.msg` | kanıt-bekliyor |
| `ShootCommand` | fire, attempt_number, target_pixel_x/y, target_locked | `msg/ShootCommand.msg` | kanıt-bekliyor |
| `SignDetection` | sign_type, sign_value, confidence, bbox_x/y/w/h | `msg/SignDetection.msg` | kanıt-bekliyor |
| `VehicleState` | x/y/yaw, linear/angular_speed, pitch/roll, lat/lon, gps_fix_type | `msg/VehicleState.msg` | kanıt-bekliyor |

**CMakeLists/package.xml:** ament_cmake + rosidl, 6 msg, DEPENDS std/geometry/sensor_msgs. **srv yok** (README bahseder ama dosya yok). maintainer=metehan.
**Test:** `test_msg_files.py` — 6 msg varlığı, sözdizimi regex, SystemStatus/VehicleState/MotorCommand alan kontrolü. — çalışıyor

### 9.2 ika_description — minimal gerçek-araç TF

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `ika_car.urdf.xacro` | base_link box 1.40x0.82x0.22 m, 35kg; 4 teker continuous (r=0.15); frame'ler: camera_front(0.30,0,0.30), camera_rear(yaw=π), aim_pan_link (revolute ±1.5708), camera_aim (tilt ±0.5236), laser(0,0,0.40), imu(0,0,0.30), gps(-0.20,0,0.45). **diff_drive plugin YOK** (sim xacro'da) | `urdf/ika_car.urdf.xacro` | çalışıyor |
| `sensor_transforms.yaml` | 6 sensör [x,y,z,r,p,yaw] referans. **URDF origin'leriyle birebir AYNI değil** (z farklı) — kalibrasyon referansı | `config/sensor_transforms.yaml` | kanıt-bekliyor |
| `description.launch.py` | robot_state_publisher (xacro) + joint_state_publisher | `launch/description.launch.py` | çalışıyor |
| CMakeLists/package.xml | ament_cmake; depends xacro/robot_state_publisher/joint_state_publisher. meshes/urdf .gitkeep boş. maintainer=irem | — | çalışıyor |

---

## 10. Orchestration (`ika_bringup`) — 6 launch + 2 node

### 10.1 Launch'lar

| Launch | Detay | Konum | Durum |
|---|---|---|---|
| `robot.launch.py` (ana) | Tam araç tek komut. Args: autonomous=true, enable_teleop=false, enable_rosbag=false, enable_shooting=true. Sıra: description → sensors(real,static_tf=false) → control → perception → navigation → fsm → shooting → teleop_twist_keyboard (→/cmd_vel/manual) → rosbag ~30 topic | `launch/robot.launch.py:44-192` | saha-bekliyor |
| `sim_with_mock.launch.py` | Gazebo+mock zinciri | — | **silindi (852bd52)** |
| `sim_with_yolo.launch.py` | Gazebo+gerçek YOLO zinciri | — | **silindi (852bd52)** |
| `gazebo_full_test.launch.py` | 11 etap tam test | — | **silindi (852bd52)** |
| `data_collection.launch.py` | waypoint sürüşü + dataset. waypoint_follower + image_capture(max4000). FSM yok | `launch/data_collection.launch.py:13-98` | çalışıyor |
| `spawn_ika_car.launch.py` | Gazebo spawn; GAZEBO_*_PATH set; default world **sliding_obstacle.world**; robot_state_publisher (ika_car_v2 xacro) + spawn_entity | `launch/spawn_ika_car.launch.py` | çalışıyor |
| `spawn_ika_car_v2.launch.py` | ika_car_v2'yi boş dünyada spawn eder; `world:=` arg ile dünya seçilir (f03f6fb, 2026-06-24) | `launch/spawn_ika_car_v2.launch.py` | çalışıyor |
| `spawn_ika_car_v2_parkur.launch.py` | `spawn_ika_car.launch.py` ile eşdeğer: sliding_obstacle.world + ika_car_v2 (f03f6fb) | `launch/spawn_ika_car_v2_parkur.launch.py` | çalışıyor |

### 10.2 Node'lar + veri

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `WaypointFollower` | Gazebo model_states tabanlı (Nav2 değil). Sub /gazebo/model_states, Pub /cmd_vel/navigation, SetEntityState teleport. 10Hz, turn-in-place 0.35rad, steering_trim | `waypoint_follower.py:31-396` | çalışıyor |
| `ImageCaptureNode` | Dataset. Sub image+/cmd_vel; cv2.imwrite frame_NNNN.jpg + labels.csv(filename,steering); max sonra shutdown | `image_capture.py:16-133` | çalışıyor |
| `waypoints.yaml` | odom (x,y) 20 waypoint, teleport_after_indices=[17] | `config/waypoints.yaml` | çalışıyor |
| `parkur_waypoints.yaml` | WGS84 13 etap, Şanlıurfa ~37.16/38.79 **PLACEHOLDER**. Hiçbir node yüklemiyor (gps_waypoint param okur) | `config/parkur_waypoints.yaml` | saha-bekliyor |
| setup.py/package.xml | ament_python; entry waypoint_follower, image_capture; 6 ika_* + gazebo + cv_bridge depend | — | çalışıyor |

---

## 11. Entegrasyon Haritası — Topic Grafı + TF + Uçtan Uca Zincir

### 11.1 cmd_vel akış sözleşmesi

```
FSM /cmd_vel/safety (override: HIZLANMA, ENGEL stop, RAMPA dur, ACIL)
Nav2 /cmd_vel/navigation (SetRemap; waypoint_follower de yazar)
teleop /cmd_vel/manual
        └──────────────┬──────────────┘
                cmd_vel_arbiter (TEK yetkili, öncelik+güvenlik)
                       │ /cmd_vel  (clamp ±3.0/±2.0, NaN/Inf reddi)
                  teleop_bridge (diferansiyel kinematik, L=0.993)
                       │ /motor_cmd Float32MultiArray[L,R]
                  Teensy PID 100Hz → motor
```

### 11.2 Topic envanteri (önemli)

| Topic | Tip | PUB → SUB | Durum |
|---|---|---|---|
| `/cmd_vel/navigation` | Twist | Nav2 controller (remap), waypoint_follower → arbiter | çalışıyor |
| `/cmd_vel/manual` | Twist | teleop_twist_keyboard (remap) → arbiter | çalışıyor |
| `/cmd_vel/safety` | Twist | fsm_node → arbiter (safety>nav, timeout 0.25s) | çalışıyor |
| `/cmd_vel` | Twist | **sadece arbiter** → teleop_bridge | çalışıyor |
| `/motor_cmd` | Float32MultiArray[2] | teleop_bridge → Teensy. timeout 0.5s → yayın KESİLİR | çalışıyor |
| `/motor_feedback` | Float32MultiArray[5] | Teensy → sensor_health, fsm. battery 6. alan YOK | çalışıyor |
| `/odom` | Odometry | Teensy → 2 EKF, sensor_health. (TF'i EKF yayınlar) | çalışıyor |
| `/odometry/filtered` | Odometry | odom-EKF → fsm, sensor_health (kovaryans). odom→base_link TF | çalışıyor |
| `/odometry/filtered/global` | Odometry | map-EKF → navsat_transform | çalışıyor |
| `/gps/fix` | NavSatFix | ZED-F9P (harici) → navsat, gps_waypoint, sensor_health | saha-bekliyor |
| `/gps/odom` | Odometry | navsat → map-EKF (odom-EKF GPS görmez), gps_waypoint | saha-bekliyor |
| `/imu/data` | Imu | BNO085 (harici) → 2 EKF, navsat, fsm, sensor_health | saha-bekliyor |
| `/scan` | LaserScan | rplidar_node → moving_obstacle_tracker (BEST_EFFORT), slam_toolbox | saha-bekliyor |
| `/camera/front/image_raw` | Image | v4l2/gscam → yolo, lane, sensor_health. **BEST_EFFORT zorunlu P0-3** | saha-bekliyor |
| `/camera/aim/image_raw` | Image | gscam → shooting (BEST_EFFORT) | kısmi |
| `/camera/rear/image_raw` | Image | gscam → sensor_health (sadece izleme) | kısmi |
| `/detections` | Detection2DArray | yolo / mock → sign_reader, fsm. vision_msgs yoksa degradation | saha-bekliyor |
| `/sign/command` | String | sign_reader / mock → fsm | çalışıyor |
| `/perception/moving_obstacle/detected` | Bool | tracker → fsm (+ Pose/Twist/Marker yan topikler) | saha-bekliyor |
| `/perception/obstacle_cloud` + `/perception/obstacle_points` | PointCloud2 | yolo / mock → Nav2 yolo layer | kısmi |
| `/lane/pointcloud` + `/lane/debug_image` | PointCloud2/Image | lane → Nav2 lane layer | kısmi |
| `/fsm/state` | String | fsm → arbiter, sensor_health. KTR zincir son halka | çalışıyor |
| `/fsm/current_stage` | Int32 | fsm → (dashboard, repo'da sub yok) | çalışıyor |
| `/fsm/speed_limit_kmh` | Float32 | fsm → speed_limit_adapter | çalışıyor |
| `/brake/command` | Bool | fsm → Teensy | çalışıyor |
| `/shoot/trigger` | Bool | fsm → shooting | çalışıyor |
| `/shoot/status` | String | shooting → fsm | çalışıyor |
| `/servo/pan_cmd` + `/servo/tilt_cmd` | Float32 | shooting → Teensy | çalışıyor |
| `/shoot/fire_gpio` | Bool | shooting → Teensy (HW MAX_ON 1300ms) | çalışıyor |
| `/autonomy_enable` | Bool | sensor_health → fsm | çalışıyor |
| `/system_status` | SystemStatus | sensor_health → fsm (battery + connection recency) | çalışıyor |
| `/diagnostics` | DiagnosticArray | sensor_health → (rqt/foxglove, repo'da sub yok) | çalışıyor |
| `/emergency_stop` | Bool | **DIŞARIDAN (operatör/GCS/BYS), repo'da PUB yok** → arbiter, fsm, sensor_health | kanıt-bekliyor |
| `/run_mode` + `/fsm/command` + `/operator/handover_done` | String/Bool | **DIŞARIDAN GCS/operatör, repo'da PUB yok** → fsm | kanıt-bekliyor |
| `/gps_waypoint/start` + `/reached` | Bool | start dışarıdan → gps_waypoint → reached → GCS/FSM | saha-bekliyor |
| ~~`/mock/target_detected`~~ | Bool | mock_perception ile KALDIRILDI (2026-07-16); atış hedefi artık gerçek YOLO `/detections` 'target' sınıfından | kaldırıldı |

**KRİTİK:** Birçok giriş topiği (`/run_mode`, `/emergency_stop`, `/fsm/command`, `/operator/handover_done`, `/gps_waypoint/start`) repo içinde **hiçbir node tarafından yayınlanmıyor** — dışarıdan (GCS/operatör/BYS) beklenir.

### 11.3 TF ağacı (dual-EKF)

```
map ──(map-EKF, GPS global)──> odom ──(odom-EKF, encoder+IMU sıçramasız)──> base_link
                                                                                ├─ laser_link (static z=0.40)
                                                                                ├─ gps_link (static -0.20,0,0.45)
                                                                                └─ camera/wheel frame'leri (robot_state_publisher)
```
**KRİTİK:** odom→base_link TF'ini **odom-EKF yayınlar, Teensy değil** (Teensy sadece `/odom` mesajı). **P0-2 fix:** GPS'i tek-EKF'e sokmak TF sıçratır → dual-EKF. — saha-bekliyor

### 11.4 Jetson↔Teensy köprüsü

micro-ROS serial 460800 (humble pin, Issue #188). Executor 6 handle = 5 sub + 1 timer. Teensy SUB: /motor_cmd, /brake/command, /shoot/fire_gpio, /servo/pan_cmd, /servo/tilt_cmd. PUB: /odom, /motor_feedback (50Hz). **Yeni sub/timer eklerken executor handle sayısı + statik mesaj kapasitesi birlikte güncellenmeli.** — çalışıyor

### 11.5 BYS donanımsal AND gate

3 girişli HW AND: (1) Teensy 10Hz heartbeat (pin 11; watchdog_ok=false → sabit LOW → kontaktör açar), (2) RF heartbeat, (3) fiziksel buton. Üçü HIGH ise güç var. Watchdog 200ms timeout'ta Teensy motor=0 + fren + heartbeat keser. **Yazılım değil donanım katmanı.** — kanıt-bekliyor

### 11.6 Uçtan uca zincir (KTR kanıt hattı)

```
/camera/front/image_raw → yolo_detector → /detections → sign_reader → /sign/command
  → fsm_node → /fsm/state + /cmd_vel/safety → cmd_vel_arbiter → /cmd_vel
  → teleop_bridge → /motor_cmd → Teensy PID → motor
Paralel: /scan → moving_obstacle_tracker → /perception/moving_obstacle/detected → FSM
Planlama: Nav2 → /cmd_vel/navigation → arbiter
```
KTR'de istenen: rosbag + Hz + latency + rqt_graph kanıtı. (`docs/ZINCIR_TEST_PLANI.md`) — kanıt-bekliyor

### 11.7 Katman ayrımı

ALGI (yolo/sign/lane/tracker/mock/target_detector + ham sensör + EKF + sensor_health) → KARAR (fsm_node) → PLANLAMA (Nav2/SLAM/gps_waypoint/speed_limit_adapter/waypoint_follower) → KONTROL (arbiter + teleop_bridge) → AKTUATOR (Teensy).

---

## 12. Simülasyon + Veri + Modeller

### 12.1 Gazebo simülasyonu

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `ika_parkur_demo.world` | 11-etap basitleştirilmiş demo dünyası | — | **silindi (852bd52)** |
| `sliding_obstacle.world` | gazebo_ros_state plugin, teknofest_parkur_u OBJ mesh, sliding_box; araç ROS'tan spawn. **Tek mevcut world** | `.../plugins/sliding_obstacle/worlds/` | çalışıyor |
| `sliding_obstacle_plugin.cpp` | C++ ModelPlugin triangle-wave; SDF distance3.0/speed0.2/axis; period=2·dist/speed, SetWorldPose. §6.8 kayar engel | `.../sliding_obstacle/src/sliding_obstacle_plugin.cpp` | saha-bekliyor |
| sliding_obstacle CMakeLists+launch+package.xml | ament_cmake SHARED lib; launch GAZEBO_*_PATH set + gazebo.launch.py | `.../sliding_obstacle/` | saha-bekliyor |
| 3 Gazebo modeli | ika_car_v2 (xacro + STL; eski ika_car f03f6fb ile silindi), sliding_box, teknofest_parkur_u (OBJ). Etap modelleri (barrier/cone/ramp/stage_sign/stop_sign/target) 852bd52 ile silindi | `simulation/gazebo/models/` | çalışıyor |
| ika_car_v2 sürüş + sensör plugin'leri | skid_steer_drive (`libgazebo_ros_diff_drive.so`, 2 teker çifti, /cmd_vel→/odom+tf, 50Hz) + 360° LIDAR ray (`/scan`, 10Hz, 12m) + 3 kamera (`/camera/{front,aim,rear}/image_raw`). IMU/GPS plugin'i YOK | `.../models/ika_car_v2/ika_car_v2.urdf.xacro` | çalışıyor |

### 12.2 Senaryo testleri (JSON rapor üretir)

> **852bd52 notu:** 4 senaryo scripti (`koni_slalom.py`, `rampa_dur_kalk.py`,
> `atis_sekansi.py`, `fsm_11_etap.py`) simülasyon değişiminde silindi; JSON
> senaryo scriptleri henüz yeniden port edilmedi. **2026-07-16:** ancak canlı
> uçtan uca zincir `autonomous_parkur.launch.py run_fsm:=true run_yolo:=true`
> ile koşuyor — gerçek YOLO (koni + tabela + hedef) parkuru tamamlıyor, kayar
> engel LIDAR ile geçiliyor (atış `mock_shoot` ile simüle). Kanıt biçimi JSON
> değil rosbag/log/rqt_graph.

### 12.3 Veri hattı

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| 536 HEIC ham fotoğraf | iPhone HEIC, eğitim ham verisi. heic_to_jpg → datasets/raw. test_yolo_real_photos doğrudan okur | `dokumanlar/Ika-dataset/*.HEIC` | çalışıyor |
| 3 ensemble .pt model | cone_best (6.2MB, Cone, Apr8), barrier_best (6.2MB, barrier, Apr29), best-3 (6.2MB, 15 sınıf, May2). Gerçek YOLO weights, **git-lfs DEĞİL**, .gitignore (sızıntı riski) | `models/{cone_best,barrier_best,best-3}.pt` | çalışıyor |
| `ika_dataset.yaml` | nc=15, 0-10 sign_01..11, 11 sign_11_end, 12 sign_stop, 13 slider, 14 target. Otorite ADR-004 | `datasets/ika_dataset.yaml` | çalışıyor |
| `train_yolov8.py` | yolov8n.pt base, epochs100, augmentation, val mAP per-class, --export. **docstring '9 sınıf' der ama yaml 15 (drift)** | `datasets/train_yolov8.py` | saha-bekliyor |
| `download_datasets.sh` | 665 satır: FSOCO (cone) + Roboflow trafik işaretleri (ROBOFLOW_API_KEY gerekli) | `datasets/download_datasets.sh` | kanıt-bekliyor |
| `labels.csv` (BOŞ) + raw/ika_dataset YOK | labels.csv 0 satır; datasets/raw ve datasets/ika_dataset diskte yok (.gitignore). 8-adım pipeline ara çıktıları repo'da yok | `datasets/` | kısmi |

---

## 13. CI/CD + Docker + Deploy + Test

### 13.1 Scriptler (16 Python + 6 shell + systemd)

| Script | Detay | Konum | Durum |
|---|---|---|---|
| `calibrate_camera.py` | OpenCV checkerboard intrinsic; canlı/kayıtlı; RMS hata; ROS camera_info YAML + .npz | `scripts/calibrate_camera.py` | kanıt-bekliyor |
| `calibrate_lidar_camera.py` | extrinsic 3 mod (manuel PnP / ArUco / doğrulama), open3d PCD; TF2 static YAML | `scripts/calibrate_lidar_camera.py` | kanıt-bekliyor |
| `export_tensorrt.py` | .pt → .engine/ONNX (FP16/INT8, workspace4GB); Jetson'da çalışmalı | `scripts/export_tensorrt.py` | saha-bekliyor |
| `benchmark_inference.py` | inference perf (FPS/latency P95/P99, GPU mem), --compare/--save-plot, 30 FPS eşiği | `scripts/benchmark_inference.py` | kanıt-bekliyor |
| `monitor_system.py` | ros2 CLI ile 8 topic AKTİF/Hz + Jetson termal/RAM + FSM state, 3s refresh | `scripts/monitor_system.py` | kanıt-bekliyor |
| `tune_pid.py` | PID step-response node; /motor_cmd step → /motor_feedback; overshoot/rise/settling; CSV+plot | `scripts/tune_pid.py` | saha-bekliyor |
| `gazebo_synth_dataset.py` | ADR-003 sigortası: Gazebo sliding_box → otomatik bbox YOLO label (1000 frame@2Hz) | `scripts/gazebo_synth_dataset.py` | saha-bekliyor |
| `heic_to_jpg.py` | HEIC→JPG (pillow-heif), 536 foto, Mac'te çalışır | `scripts/heic_to_jpg.py` | çalışıyor |
| `audit_classes.py` | YOLO label sınıf dağılım denetçisi. **eski ADR-002 6-sınıf hedefleri kullanır (drift)** | `scripts/audit_classes.py` | çalışıyor |
| `smoke_test_offline.py` | Saf-Python (ROS stub'lanır): yolo _parse_model_spec/fallback/17 sınıf, sign 13 senaryo, FSM 14 state, config↔model best-3.pt names birebir | `scripts/smoke_test_offline.py` | çalışıyor |
| `test_yolo_real_photos.py` | best-3.pt 20 rastgele HEIC inference (GT yok, manuel) | `scripts/test_yolo_real_photos.py` | kanıt-bekliyor |
| `test_yolo_sign_recognition.py` | PIL sentetik tabela 13 senaryo, top-1 doğruluk | `scripts/test_yolo_sign_recognition.py` | kanıt-bekliyor |
| `record_chain_test.sh` | KTR zincir 20 topic rosbag + bag_info | `scripts/record_chain_test.sh` | saha-bekliyor |
| `record_rosbag.sh` | TYF 8.1 kapsamlı ~30 topic, NVMe /data/bags | `scripts/record_rosbag.sh` | saha-bekliyor |
| `replay_rosbag.sh` | bag info + play --clock --rate (RViz) | `scripts/replay_rosbag.sh` | saha-bekliyor |
| `setup_workspace.sh` | rosdep + bno055 IMU driver clone + colcon build/test | `scripts/setup_workspace.sh` | saha-bekliyor |
| `install_deps.sh` | Ubuntu 22.04 6 adım: ROS Humble + ~18 paket + micro-ros-agent + pip; .bashrc ROS_DOMAIN_ID=42 | `scripts/install_deps.sh` | saha-bekliyor |
| `jetson_autostart.sh` | systemd ika-robot.service (cyclonedds, robot.launch.py enable_rosbag) | `scripts/jetson_autostart.sh` | saha-bekliyor |
| `ika-bringup.service` | alternatif statik systemd unit (rosbag yok) | `scripts/ika-bringup.service` | saha-bekliyor |
| `upload_model.sh` | gh release create. **Repo HARDCODED `iremacn/ika2026`; models/README 'public release KULLANILMAZ' ile ÇELİŞİYOR** | `scripts/upload_model.sh` | kanıt-bekliyor |
| `docker_test.sh` | Mac/Win Docker colcon build+test (7 paket); CLAUDE.md önerilen test yolu | `scripts/docker_test.sh` | çalışıyor |

**Mac'te doğrudan çalışan:** smoke_test_offline, heic_to_jpg, 2 YOLO test, docker_test. Kalanlar gerçek donanım/ROS/Jetson gerektirir.

### 13.2 CI / GitHub yapılandırması

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `build.yml` | 2 job: (1) lint ubuntu-22.04 flake8; (2) build-test container ros:humble-ros-base-jammy + apt ros-humble + pip + rosdep + colcon build/test --return-code-on-test-failure. Tetik: workflow_dispatch + PR(develop,main) + push(develop). **Test maskeleme YOK** | `.github/workflows/build.yml` | çalışıyor |
| CODEOWNERS | * → @metehanulusoy; paket bazlı çapraz denetim. **handle'lar placeholder uyarısı** | `.github/CODEOWNERS` | kısmi |
| PR + Issue şablonları | PULL_REQUEST_TEMPLATE.md (Türkçe checklist) + bug/feature | `.github/` | çalışıyor |

### 13.3 Docker

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| `Dockerfile` (CPU) | FROM ros:humble-ros-base (x86, GPU yok); ~25 ros paketi + pip numpy/opencv-headless/sklearn. **torch/ultralytics KASITLI YOK (mock)** | `Dockerfile` | çalışıyor |
| `docker-compose.yml` (kök) | ros servisi, host net, ROS_DOMAIN_ID=42, fastrtps; src rw bind | `docker-compose.yml` | çalışıyor |
| `Dockerfile.jetson` | FROM dustynv/ros:humble-...l4t-r36.2.0 (CUDA/TensorRT); ~22 ros + pip ultralytics/onnxruntime-gpu; NVIDIA runtime | `docker/Dockerfile.jetson` | saha-bekliyor |
| `docker/docker-compose.yml` (Jetson) | runtime nvidia + GPU reservations, privileged, devices ttyACM0/ttyUSB0/video0 | `docker/docker-compose.yml` | saha-bekliyor |
| `ros_entrypoint.sh` | source ROS + install + ROS_DOMAIN_ID=42 | `docker/ros_entrypoint.sh` | çalışıyor |

### 13.4 Test katmanı

| Birim | Detay | Konum | Durum |
|---|---|---|---|
| 7 ROS paketi colcon test | ika_control(2), ika_fsm, ika_msgs, ika_navigation, ika_perception, ika_sensor, ika_shooting. **ika_description'da test YOK** | `src/ika_*/test/` | çalışıyor |
| `test_pid.cpp` | Teensy firmware PID unit (pio test) | `firmware/teensy/test/test_pid.cpp` | saha-bekliyor |
| `smoke_test_offline.py` | Mac offline saf-Python smoke | `scripts/smoke_test_offline.py` | çalışıyor |

---

## 14. İyileştirme Sıra Listesi (Checklist)

> "Baştan başla, katman katman iyileştir" akışı için sıralı. Her madde mevcut durum → hedef.

### 14.0 Çapraz / Temizlik (önce)
- [x] `setup.py` (ika_perception) **scikit-learn duplike** satırı temizlendi. (commit 1b16200)
- [x] CI `build.yml` lint job adı → "flake8"; clang-format iddiası kaldırıldı, gerçek kurulum §14.2/14.13'e işaretlendi. (1b16200)
- [x] `audit_classes.py` ADR-004 best-3 15-sınıf hedefine güncellendi (cone/barrier ayrı uzman model notu). (1b16200)
- [x] `train_yolov8.py` docstring → "best-3 15 sınıf / ADR-004 ensemble". (1b16200)
- [x] `upload_model.sh` public GitHub Release kaldırıldı → takım-içi sha256 manifest; hardcoded repo silindi (politika: model paylaşma yok). (1b16200)
- [ ] `sensor_transforms.yaml` ile URDF origin'leri (z farkı) hizala; kalibrasyon sonrası tek kaynak belirle. — **kalibrasyon verisi gerektirir (saha, §14.3)**

### 14.1 Platform / Build
- [ ] Jetson eşzamanlı VRAM/FPS kanıtı (3 TensorRT + Nav2 + SLAM) — saha.
- [ ] macOS dev'de YOLO mock dışı yol netleştir (Docker GPU yok dokümante edildi).

### 14.2 Firmware (Teensy)
- [x] wheel_separation **0.993 hardcode** → `config.h` `WHEEL_SEPARATION` (DRY; iki yer tek kaynağa). (commit baa5e06+)
- [x] **P0-6/P0-7 executor-bağımsız güvenlik katmanı** eklendi: IntervalTimer ISR (lazer max-on + iletişim watchdog) + WDT_T4 donanım watchdog (loop hang→reset). **Kod yazıldı; M.Emin pio run + osiloskop doğrulaması bekliyor.** (baa5e06)
- [ ] `/motor_feedback` payload'a **battery_voltage** ekle (6. alan) — ADC pin + voltaj bölücü donanımı gerektirir (saha).
- [ ] Gerçek donanımda Hz/latency/watchdog→fren kanıtı (serial transport "kanıt-bekliyor").
- [ ] Diferansiyel odom doğruluğu saha ölçümüyle doğrula (kanıt-bekliyor).
- [ ] `pio test` firmware'i gerçek board'da koştur (şu an saha-bekliyor).

### 14.3 Sensör (ika_sensor)
- [ ] **Kamera intrinsic kalibrasyon** (scripts/calibrate_camera.py ile, 3 kamera) — saha.
- [ ] **LIDAR-kamera extrinsic kalibrasyon** (calibrate_lidar_camera.py) — saha.
- [ ] BNO085 IMU + ZED-F9P GPS sürücü node'larını entegre et (şu an kodlanmamış, harici beklenir).
- [ ] RPLIDAR S2 gerçek `/scan` Hz doğrula.
- [ ] dual-EKF gerçek veriyle yakınsama + TF sıçramasızlık kanıtı (kısmi).

### 14.4 Algı (ika_perception)
- [ ] `.engine` üret (Jetson TensorRT export) + `.pt` fallback yerine engine ile FPS kanıtı.
- [ ] yolo_detector gerçek kamera ile `/detections` Hz + latency (kısmi → saha).
- [ ] moving_obstacle_tracker gerçek LIDAR cluster doğrulaması.
- [ ] obstacle_cloud / lane pointcloud Nav2 costmap'te görünürlük kanıtı (kısmi).
- [ ] sign_reader düşük kontrast/üzeri-çizili tabela davranışı (dataset eksik sign_NN_end).

### 14.5 Karar (ika_fsm)
- [ ] BASLANGIC_KONTROL startup zincirini gerçek IMU/motor_feedback/system_status ile koştur (saha).
- [ ] HIZLANMA 30m sprint gerçek odom ile doğrula (saha).
- [ ] `_detections_cb` gerçek YOLO bayrak akışı (kısmi).
- [ ] paket `version=0.1.0` → sürüm politikası.

### 14.6 Atış (ika_shooting)
- [ ] pan/tilt PID gerçek servo ile tune (saha).
- [ ] 3 deneme retry + lazer interlock saha kanıtı.
- [ ] Düşük kontrastta HSV target → YOLO target'a geçiş (CLAUDE.md sınırlama).

### 14.7 Kontrol (ika_control)
- [ ] teleop_bridge gerçek Teensy ile `/motor_cmd` + watchdog→fren kanıtı (saha).
- [ ] arbiter öncelik mantığı (zaten test yeşil) — saha gözlemiyle teyit.

### 14.8 Navigasyon (ika_navigation)
- [ ] Nav2 stack gerçek/sim'de uçtan uca plan+takip kanıtı (saha).
- [ ] SLAM gerçek `/scan` ile harita + map→odom TF.
- [ ] GPS waypoint: Şanlıurfa **gerçek koordinatları** ölç (placeholder 0/0 + 37.16/38.79).
- [ ] speed_limit_adapter SetParameters gerçek controller ile doğrula.

### 14.9 Mesaj + Model
- [x] 5 kullanılmayan custom msg: **silinmedi (kasıtlı roadmap)**; ika_msgs/README'ye dürüst durum tablosu (1 aktif SystemStatus + 5 roadmap, geçiş planı). "Tip-güvenli mimari" iddiası kurulmadığı not edildi. (commit sonraki)
- [x] ika_description **testi eklendi** (13 test, ROS gerektirmez + CMake/package.xml wiring).
- [x] README'deki srv referansı kaldırıldı ("msg / srv" → "msg").

### 14.10 Orchestration (ika_bringup)
- [ ] robot.launch.py gerçek araçta tam bringup (saha).
- [ ] parkur_waypoints.yaml placeholder GPS → saha ölçümü.
- [ ] labels.csv + datasets/raw pipeline ara çıktılarını üret (kısmi).

### 14.11 Entegrasyon
- [ ] **KTR zincir kanıtı**: rosbag + Hz + latency + rqt_graph (`/camera → ... → /cmd_vel`).
- [ ] Dış giriş topikleri (`/emergency_stop`, `/run_mode`, `/fsm/command`, `/operator/handover_done`, `/gps_waypoint/start`) için GCS/operatör publisher'ı (repo'da yok).
- [ ] BYS donanımsal AND gate gerçek kontaktör kanıtı.
- [ ] TF ağacı (dual-EKF) gerçek veriyle `tf2_echo` kanıtı.

### 14.12 Simülasyon + Veri
- [ ] 4 senaryo (koni/rampa/atış/11-etap) JSON raporlarını üret (saha-bekliyor → sim'de koştur).
- [ ] gazebo_synth_dataset ADR-003 sigortası gerekirse aktif et.
- [ ] dataset eksik sınıflar (sign_01_end..sign_10_end) — saha test sonrası v2.

### 14.13 CI/CD + Test
- [~] CODEOWNERS: 3 gerçek handle git'ten doğrulandı (@metehanulusoy, @iremacn, @yasinenis). Kalan @hikmet/@berkant/@muhammedemin commit atmadıkları için **placeholder** (kullanıcıdan gerçek handle bekleniyor). (baa5e06)
- [ ] Kalibrasyon/benchmark/monitor/tune scriptlerini gerçek ortamda koştur (kanıt-bekliyor → saha).
- [ ] Jetson Docker imajını NVIDIA runtime ile build + cihaz erişimi doğrula.

---

*Bu envanter, kodun gerçek dosyalarından çıkarılmış somut kalemlerden oluşur. Otorite kaynaklar drift'te: ADR-004 (perception/dataset), ZINCIR_TEST_PLANI (kanıt), resmi TEKNOFEST şartnamesi (kural).*
