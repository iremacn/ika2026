# IKA 2026 Zincir Test Plani

Bu testin amaci KTR icin "entegre yazilim zinciri calisiyor" iddiasini kanitlamaktir.

## Sahiplik

- Testi Jetson uzerinde Yasin kosturur.
- Metehan cikan bag, `bag_info.txt`, rqt_graph ekran goruntusu ve notlari KTR kanit klasorune ekler.

## On Hazirlik

```bash
cd ~/ika2026
git pull
source /opt/ros/humble/setup.bash
source install/setup.bash
python3 scripts/smoke_test_offline.py
```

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

