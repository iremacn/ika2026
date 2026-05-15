# IKA 2026 Zincir Test Plani

Bu testin amaci KTR icin "entegre yazilim zinciri calisiyor" iddiasini kanitlamaktir.

## Sahiplik

- Testi Jetson uzerinde Yasin kosturur.
- Metehan cikan bag, `bag_info.txt`, rqt_graph ekran goruntusu ve notlari KTR kanit klasorune ekler.

## On Hazirlik

Minimum commit: **cbb83e0** (P1 entegrasyon: URDF + /motor_feedback + sensor_health).

```bash
cd ~/ika2026
git pull
git log -1 --oneline   # cbb83e0 veya daha yeni olmali
source /opt/ros/humble/setup.bash
colcon build --symlink-install
source install/setup.bash
python3 scripts/smoke_test_offline.py   # 33/33 bekleniyor
```

## Onemli Davranis Degisikligi (cbb83e0 sonrasi)

FSM `BASLANGIC_KONTROL` artik MOTOR adiminda gercek `/motor_feedback`
watchdog_ok bayragini bekler. Daha onceki sahte `True` davranisi kaldirildi.

- **Gercek arac:** Teensy bagliysa `/motor_feedback` 50 Hz akar, FSM
  `BEKLEME_IDLE`'a gecer. Akmiyorsa Teensy/USB/firmware sorununa bak.
- **Simulasyon:** Teensy yok, FSM MOTOR adiminda *bilerek* takilir.
  Aciktan once ayri terminalde sahte feedback yayini ac:

  ```bash
  # Sim icin sahte motor_feedback (10 Hz, watchdog_ok=1, voltaj=24V)
  ros2 topic pub -r 10 /motor_feedback std_msgs/msg/Float32MultiArray \
      "{data: [0.0, 0.0, 0.0, 0.0, 1.0, 24.0]}"
  ```

  **Bu komut sadece simulasyonda kullanilir. Gercek arac testinde
  asla calistirilmaz** — gercek Teensy /motor_feedback'i ezer ve
  watchdog/fren guvenligini bypass eder.

## Terminal 1: Sistemi Baslat

Simulasyon icin:

```bash
ros2 launch ika_bringup sim_with_yolo.launch.py
```

Gercek Jetson/robot bringup icin:

```bash
ros2 launch ika_bringup robot.launch.py autonomous:=true enable_shooting:=true
```

## Terminal 2: Kanit Kaydi

Simulasyon:

```bash
bash scripts/record_chain_test.sh --sim 60 zincir_sim_01
```

Gercek Jetson/robot:

```bash
bash scripts/record_chain_test.sh 60 zincir_jetson_01
```

Script su topic zincirini kaydeder:

```text
/camera/front/image_raw -> /detections -> /sign/command -> /fsm/state
/detections -> /fsm/state -> /cmd_vel | /brake/command | /shoot/trigger
/perception/moving_obstacle/detected -> /fsm/state
/autonomy_enable -> /fsm/state
```

## Terminal 3: Ekran Kaniti

```bash
rqt_graph
python3 scripts/monitor_system.py
```

Alinacak kanitlar:

- `ros2 bag info` cikti dosyasi: `bag_info.txt`
- `rqt_graph` ekran goruntusu
- `monitor_system.py` ekran goruntusu
- Jetson icin 60 saniyelik `tegrastats` notu

## Kabul Kriterleri

- Bag icinde tum zincir topic'leri gorunmeli.
- `/detections`, `/sign/command`, `/fsm/state`, `/cmd_vel` ayni kayitta bulunmali.
- `/camera/front/image_raw` ve `/detections` birlikte varken `/fsm/state` aktif kalmali.
- Jetson testinde 3 model + Nav2 + SLAM birlikte calisirken bellek hatasi olmamali.
- KTR'de izole `258.9 FPS` iddiasi, bu testten sonra "entegre calisma altinda olculen FPS/VRAM" notuyla ayrilmali.

## Bag'e Eklenen Yeni Topic'ler (a37961e+ sonrasi)

- `/brake/command` — fren ac/kapa zaman cizelgesi (audit P0.1 brake policy kaniti)
- `/motor_feedback` — Teensy watchdog_ok + hizlar (audit P0.2 watchdog kaniti)
- `/shoot/fire_gpio` — lazer ac/kapa cizelgesi (audit P0.4 lazer supervisor kaniti)
- `/diagnostics` — sensor_health DiagnosticArray (motor/battery/EKF status)
- `/system_status` — FSM startup BATTERY/CONNECTION kaynak teyidi

Bunlar olmadan KTR'de "fren acma politikasi", "watchdog davranisi" ve
"lazer fail-safe" iddialarini canli kanitla destekleyemeyiz.

## Cikti Geldiginde Once Bakilacaklar (failure mode checklist)

Bu bes nokta P2 sirasini belirler. Hangisi kirilirsa o oncelik 1 olur.

1. **`/tf` zinciri saglam mi?**
   ```bash
   ros2 run tf2_tools view_frames    # frames.pdf cikarir
   ros2 topic echo /tf_static --once
   ```
   Bekliyoruz: `base_footprint` (varsa) -> `base_link` -> `laser_link`,
   `camera_front_link`, `camera_aim_link`, `camera_rear_link`, `imu_link`,
   `gps_link`, 4 tekerlek. Eksik link varsa URDF revize.

2. **`/detections` gercekten akiyor mu?**
   ```bash
   ros2 topic hz /detections
   ros2 topic echo /detections --once | head -50
   ```
   Yoksa: `.engine` yuklenememis olabilir (yolo_detector_node log'una bak),
   ya da kamera topic'i yok.

3. **FSM state degisiyor mu?**
   ```bash
   ros2 topic echo /fsm/state
   ```
   `BASLANGIC_KONTROL` -> `BEKLEME_IDLE` gecisi olmaliydi. Olmuyorsa:
   - sim'deyse: sahte `/motor_feedback` yayini acik mi?
   - gercek arac: Teensy `/motor_feedback` Hz'i nedir? watchdog_ok=1 mi?

4. **`/cmd_vel` cikiyor mu?**
   ```bash
   ros2 topic hz /cmd_vel
   ```
   FSM otonom moda gectiyse `/cmd_vel` 5+ Hz olmali. Yoksa controller/Nav2
   tarafi acilmamis demektir.

5. **Nav2 costmap `/perception/obstacle_cloud` bekleyip bos mu kaliyor?**
   ```bash
   ros2 topic hz /perception/obstacle_cloud
   ros2 topic info /perception/obstacle_cloud
   ```
   yolo_detector publish ediyor olmali (engel sinifi tespit ettiginde).
   Subscriber sayisi: nav2 obstacle_layer. Yoksa costmap karar veremez.

## Cikti Paketi (Yasin -> Metehan)

Yasin sunlari zip'leyip yollar:

```
zincir_test_<tarih>/
├── zincir_jetson_01/        # bag dizini + bag_info.txt
├── frames.pdf               # /tf zincir gorseli
├── topics.txt               # ros2 topic list -t
├── nodes.txt                # ros2 node list
├── hz_log.txt               # her topic'in 30s ortalamasi
├── tegrastats.log           # 60s VRAM + sicaklik
├── rqt_graph.png            # opsiyonel (X11 varsa)
└── notlar.md                # gozlem + hata mesajlari
```

