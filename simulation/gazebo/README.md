# simulation/gazebo

Gazebo simülasyonu: dünya, modeller ve kayar-engel plugin'i.

> 852bd52 (2026-06-23) notu: eski demo dünyası (`ika_parkur_demo.world`), etap
> modelleri (cone/ramp/stage_sign/stop_sign/target/barrier) ve
> `simulation/scenarios/` senaryoları silindi; yerine çalışan re-zero sim
> temeli geldi. Etap ögeleri bu temele kademeli taşınacak.
>
> f03f6fb (2026-06-24) notu: eski `ika_car` modeli silindi; yerine sensörlü
> `ika_car_v2` geldi (360° LIDAR → `/scan`, 3 kamera →
> `/camera/{front,aim,rear}/image_raw` — gerçek araç topic adlandırmasıyla
> uyumlu, skid-steer sürüş `/cmd_vel` → `/odom`).

## İçerik

| Yol | İçerik |
|---|---|
| `models/ika_car_v2/` | Araç modeli v2 (xacro + STL mesh'ler; skid-steer + LIDAR + 3 kamera plugin'leri) |
| `models/teknofest_parkur_u/` | Parkur zemini (OBJ mesh) |
| `models/sliding_box/` | Kayar engel kutusu |
| `plugins/sliding_obstacle/` | C++ ModelPlugin (üçgen-dalga hareket) + launch + world |
| `plugins/sliding_obstacle/worlds/sliding_obstacle.world` | Tek mevcut dünya: parkur mesh + kayar engel |

## Önkoşullar

- ROS 2 Humble + Gazebo Classic (`gazebo_ros` paketleri)
- Plugin build'i workspace build'ine dahil:

```bash
colcon build --symlink-install   # sliding_obstacle plugin'i de derlenir
source install/setup.bash
```

## Çalıştırma

```bash
# Önerilen: parkur dünyası + ika_car_v2 birlikte (GAZEBO_*_PATH'i launch ayarlar)
ros2 launch ika_bringup spawn_ika_car.launch.py

# Eşdeğer alternatif (aynı world + aynı araç)
ros2 launch ika_bringup spawn_ika_car_v2_parkur.launch.py

# ika_car_v2'yi boş dünyada aç (world:=<path> ile dünya seçilebilir)
ros2 launch ika_bringup spawn_ika_car_v2.launch.py

# Yalnız dünya + kayar engel (araçsız)
ros2 launch sliding_obstacle sliding_obstacle.launch.py
```

Kayar engel parametreleri (mesafe/hız/eksen) world dosyasındaki plugin
SDF bloğundan ayarlanır (`distance`, `speed`, `axis`).
