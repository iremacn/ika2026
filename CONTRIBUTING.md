# IKA 2026 - Gelistirme Rehberi

## Hizli Baslangic

```bash
# 1. Repo'yu clone et
git clone https://github.com/iremacn/ika2026.git
cd ika2026

# 2. Bagimlilik kur (Ubuntu 22.04)
bash scripts/install_deps.sh

# 3. Workspace build et
bash scripts/setup_workspace.sh

# 4. Source
source install/setup.bash
```

## Branch Stratejisi

```
main     ← stabil, dogrudan push YASAK
develop  ← aktif gelistirme
feature/* ← yeni ozellik (develop'dan ac)
hotfix/*  ← acil duzeltme (main'den ac)
```

### Yeni Ozellik Eklemek
```bash
git checkout develop
git pull
git checkout -b feature/benim-ozelligim
# ... kod yaz ...
git add <dosyalar>
git commit -m "[paket] kisa aciklama"
git push -u origin feature/benim-ozelligim
# GitHub'da PR ac → develop'a
```

## Commit Mesaj Formati

```
[paket] kisa aciklama (max 72 karakter)

Ornekler:
  [perception] YOLOv8 koni tespiti node eklendi
  [firmware] PID kazanimlari guncellendi (Kp=1.2)
  [navigation] SLAM loop closure parametresi ayarlandi
  [fsm] RAMPA_MODU DUR-KALK suresi 3 saniyeye cikti
  [bringup] robot.launch.py shooting module eklendi
```

## Test

```bash
# Tum testler
colcon test

# Tek paket
colcon test --packages-select ika_fsm

# Lint
flake8 --max-line-length=120 .
```

## Launch Komutlari

```bash
# Gazebo simulasyonu (parkur mesh'i + kayar engel + arac)
ros2 launch ika_bringup spawn_ika_car.launch.py

# Gercek arac (tam otonom)
ros2 launch ika_bringup robot.launch.py

# Manuel mod (teleop)
ros2 launch ika_bringup robot.launch.py autonomous:=false enable_teleop:=true

# Sadece sensorler
ros2 launch ika_sensor sensors.launch.py

# Sadece navigasyon
ros2 launch ika_navigation navigation.launch.py

# RViz gorselleştirme
rviz2 -d ika_bringup/ika_bringup/config/rviz_config.rviz
```

## Yararli Komutlar

```bash
# Topic listesi
ros2 topic list

# Topic frekansi
ros2 topic hz /scan

# FSM durumu
ros2 topic echo /fsm/state

# Manuel FSM komutu
ros2 topic pub --once /fsm/command std_msgs/msg/String "{data: 'start_auto'}"

# rosbag kayit
bash scripts/record_rosbag.sh test_01

# Sistem monitoru
python3 scripts/monitor_system.py
```

## Sorumluluk Alanlari

| Kisi | Paket | Label |
|------|-------|-------|
| Metehan | ika_bringup, infra, CI/CD | `metehan` |
| M.Emin | ika_control, firmware | `memin` |
| Hikmet | ika_perception, datasets | `hikmet` |
| Yasin | ika_navigation, simulation | `yasin` |
| Berkant | ika_fsm, ika_shooting | `berkant` |
| Irem | ika_sensor, kalibrasyon | `irem` |

GitHub'da kendi label'inla filtrele: `label:hikmet`
