# IKA 2026 — Claude Code Rehber

TEKNOFEST 2026 İnsansız Kara Aracı yarışması için geliştirilen ROS 2 Humble + Teensy 4.1 monorepo.

## Projeyi Kim Geliştiriyor

| İsim | Rol | Paketler |
|---|---|---|
| Metehan | Takım lideri / sistem entegrasyon | ika_bringup, CI/CD, ika_msgs |
| Berkant | FSM + parkur + atış | ika_fsm, ika_shooting (yarı) |
| Yasin | Navigation + simülasyon | ika_navigation, gazebo |
| Hikmet | Görüntü işleme + AI | ika_perception (YOLO/lane/sign) |
| M. Emin | Gömülü sistem + motor | firmware/teensy, ika_control |
| İrem | Sensor füzyon + kalibrasyon | ika_sensor (EKF, kalibrasyon) |

İletişim Türkçe. Branch sahipleri `.github/CODEOWNERS` içinde.

## Mimari Özet

İki katmanlı:
- **Üst (Jetson Orin Nano 8GB)** — Ubuntu 22.04 + ROS 2 Humble + Docker. Perception (YOLOv8 + TensorRT), navigation (SLAM + Nav2), FSM, atış kontrol.
- **Alt (Teensy 4.1)** — C++/PlatformIO, micro-ROS UART. 100 Hz PID motor kontrol, encoder odometri, watchdog, fren GPIO, BYS heartbeat, lazer GPIO.

İletişim: USB-C seri 460800 baud, micro-ROS DDS.

```
9 ROS 2 paketi:
  ika_msgs        custom mesaj tanımları (6 msg, çoğu şu an atıl - bkz. ROADMAP)
  ika_sensor      RPLIDAR + 3 kamera + IMU + GPS + EKF + sensor_health
  ika_control     teleop_bridge (cmd_vel → motor_cmd Float32MultiArray)
  ika_perception  yolo_detector, lane_detector, sign_reader, mock_perception
  ika_navigation  slam_toolbox + Nav2 + gps_waypoint_navigator
  ika_fsm         3 koşu modu (MANUEL/YARI_OTONOM/TAM_OTONOM) + 11 etap
  ika_shooting    pan/tilt PID + 3 deneme retry + lazer GPIO
  ika_description URDF (HENÜZ EKSİK - .gitkeep)
  ika_bringup     orchestrator launch'lar + waypoint follower + image capture
```

## Kritik Dosyalar

- `firmware/teensy/include/config.h` — pin atamaları, watchdog 200ms, PID katsayıları, BYS 10 Hz
- `firmware/teensy/src/main.cpp` — micro-ROS executor (4 handle), PID 100 Hz, fail-safe (watchdog→fren)
- `src/ika_perception/config/perception_params.yaml` — kamera topic, YOLO confidence, lane HSV
- `src/ika_navigation/config/nav2_params.yaml` — costmap layers (static + obstacle + yolo + lane + inflation)
- `src/ika_navigation/config/slam_params.yaml` — slam_toolbox online_async
- `src/ika_sensor/config/ekf.yaml` — robot_localization füzyon (odom + IMU + GPS)
- `datasets/ika_dataset.yaml` — YOLOv8 6 sınıf, **şartname §6 + Şekil-1 sadık** (cone, stage_sign, stop_sign, target, barrier, moving_obstacle). Karar: `docs/decisions/ADR-002-spec-driven-class-list.md`. Eski 9-sınıflı listeden speed/direction/ramp_sign çıkarıldı (şartnamede yok), stage_sign eklendi (§6.2 zorunlu), person çıkarıldı (§6 envanterinde yok, §7.8 hardware güvenlik yeterli).
- `docs/ktr/KTR_v0.md` — KTR raporu taslağı (1 Haziran teslim)

## Otorite Kaynaklar (drift olursa hangisine güven)

Dökümanlar `dökümanlar/` altında **yerel arşiv** (gitignore'da, push edilmez):

1. **`İKA-2/Yazılım Algoritma/Dokümanlar/IKA_Algoritma_Listesi.pdf`** — sayısal parametreler için tek doğru kaynak
2. **`İKA-2/Yazılım Algoritma/Dokümanlar/IKA_TYF_Yazilim_Taslak.pdf`** — TYF'de teslim edilmiş yazılım vaadi (19 sayfa, 31 Mart teslim)
3. **`İKA-2/Yazılım Algoritma/Dokümanlar/IKA_VeriSeti_Rehber.pdf`** — YOLOv8 dataset (eski 9 sınıf önerisi; ADR-002 ile şartname §6 + Şekil-1 sadık 6 sınıfa indirildi — 9→7→6, person §7.8 hardware güvenlik ile karşılandı)
4. **`İKA-2/Yazılım Algoritma/Dokümanlar/IKA_Yazilim_v3.pdf`** — faz/ekip planı
5. **`2026_İnsansız_Kara_Aracı_Türkçe_Şartname_Onarıldı_ObswR.pdf`** — TEKNOFEST resmi şartname
6. **`YAPILACAKLAR_PLANI.md`** — 810 satır resmi yol haritası (donanım kurulum sıralaması)

Drift haritası ve uyumsuzluk tespitleri: `~/.claude/projects/.../memory/project_docx_vs_code_drift.md`.

## Yarışma Takvimi (Kritik)

| Teslim | Tarih | Durum (2026-04-23) |
|---|---|---|
| TYF | 31 Mart 2026 | Teslim edildi |
| **KTR** | **1 Haziran 2026** | **39 gün kaldı, taslak (`docs/ktr/KTR_v0.md`) %50** |
| AKV (Araç Kanıt Videosu) | 20 Temmuz 2026 | Saha testi gerekli, hazır değil |
| Yarışma | 30 Eylül - 4 Ekim 2026 | Şanlıurfa |

**13 gün geride** olduğumuz için (`YAPILACAKLAR_PLANI` Sprint 1 takvimi) donanım kurulumu (Jetson + Teensy upload + sensör bağlantı) bloker.

## Build & Run

```bash
# Lokal makine (Mac/Linux)
git clone ... && cd ika2026
colcon build --symlink-install
source install/setup.bash

# Jetson Orin Nano (saha)
docker compose -f docker-compose.yml up

# Tam araç bringup
ros2 launch ika_bringup robot.launch.py autonomous:=true

# Gazebo simülasyon
ros2 launch ika_bringup gazebo_full_test.launch.py use_mock:=true
```

Detaylı adımlar: `dökümanlar/YAPILACAKLAR_PLANI.md` (Adım 1-9).

## Bilinen Sınırlamalar (KTR'de açıklanmalı)

- `src/ika_description/urdf/` boş — Nav2 TF zinciri için URDF gerekli
- `models/best.pt` yok — YOLOv8 dataset (536 HEIC fotoğraf) etiketlenmemiş, model eğitilmemiş
- Sensör fiziksel testi yapılmadı (`ros2 topic hz` doğrulaması yok)
- Kamera intrinsic + LIDAR-kamera extrinsic kalibrasyon yok
- PID kazançları (P=0.8, I=0.1, D=0.05) tahmin, saha-tune edilmedi
- Şanlıurfa parkur GPS waypoint koordinatları placeholder
- Custom msg'lerin 5/6'sı atıl (Float32MultiArray/String/Bool kullanılıyor)
- `/shoot/servo/pan_cmd`, `/servo/tilt_cmd` için HW servo driver entegre değil

Bu maddeler `docs/ROADMAP.md` (eklenecek) altında önceliklenir.

## Git Stratejisi

- `main`: stabil release branch — direct push yok
- `develop`: aktif geliştirme
- `feature/*`: branch + PR + squash merge (PR template: `.github/PULL_REQUEST_TEMPLATE.md`)
- Commit mesajı: `[paket] Türkçe açıklama` (max 72 char), bkz. son commit'ler

`feature/tam-paket` şu anda aktif çalışılan branch.

## Test

```bash
colcon test --packages-select ika_fsm ika_perception ika_shooting ika_sensor ika_control ika_msgs ika_navigation
colcon test-result --verbose

# Teensy firmware (PlatformIO)
cd firmware/teensy && pio test  # 12 PID test case
```

CI: `.github/workflows/build.yml` her PR'da flake8 + colcon build/test koşturuyor (Teensy firmware CI'da değil — backlog).

## Geliştirme Notları

- **Topic adlandırma**: 3 kamera = `/camera/{front,aim,rear}/image_raw`. Tek `/camera/image_raw` kullanma.
- **YOLO sınıfları**: **6** (ADR-002 Nisan-2 revizyonu, şartname §6 + Şekil-1 sadık). Eski 9-sınıflı plandan `speed_sign`, `direction_sign`, `ramp_sign` çıkarıldı (şartnamede yok), sonra `person` da çıkarıldı (§6 envanterinde yok, §7.8 hardware güvenlik donanımı zaten mevcut). `stage_sign` (§6.2, 60cm yuvarlak numaralı tabela, OCR ile 1-11) ve `stop_sign` (§6.10, etap 8/10 rampa girişinde "stop" yazılı kırmızı yuvarlak — Şekil-1'de teyit) korundu. TYF tutarsızlığı KTR §5'te savunulur.
- **moving_obstacle**: Hem YOLO sınıfı hem LIDAR füzyonu — PDF'lerin ortak gereği.
- **Fren mantığı**: 24V NC (LOW=fren aktif, HIGH=fren çözüldü, fail-safe). Watchdog fail'de Teensy fren'i otomatik aktive eder.
- **BYS**: Donanımsal AND gate — RF heartbeat + Jetson health (10 Hz GPIO pin 11) + fiziksel buton. Teensy `bys_heartbeat_tick` 50ms HIGH/50ms LOW.
- **micro-ROS executor**: 4 handle (motor_cmd + brake_cmd + laser_cmd + control_timer). Yeni sub eklerken `rclc_executor_init` argümanını artır.

## Daha Fazlası

- `docs/diagrams/` — 9 sistem diyagramı (PlantUML/Mermaid kaynaklarıyla)
- `docs/ktr/KTR_SABLONU.md` — KTR şablon (her ekip üyesi kendi bölümünü doldurur)
- `dökümanlar/YAPILACAKLAR_PLANI.md` — günlük adım adım geliştirme rehberi
