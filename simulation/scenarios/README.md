# Simülasyon Senaryoları

Gazebo + ROS 2 ortamında izole senaryo testleri. Her senaryo tek bir davranışı doğrular (koni slalom, rampa dur-kalk, atış sekansı, FSM 11-etap).

## Ön koşul

```bash
# Workspace build
cd ika2026
colcon build --symlink-install
source install/setup.bash

# Gazebo model path env
export GAZEBO_MODEL_PATH="$PWD/simulation/gazebo/models:$GAZEBO_MODEL_PATH"
```

## Senaryolar

| Script | Amaç | Süre | Başarı kriteri |
|---|---|---|---|
| `koni_slalom.py` | Araç 4 koniyi zigzag geçmeli, hiçbirine çarpmamalı | ~60 sn | 0 çarpışma, bitiş noktasına ulaş |
| `rampa_dur_kalk.py` | Rampa girişi stop_sign → 2sn dur → çık | ~90 sn | 2sn dur tespiti, IMU pitch>15° doğrulama |
| `atis_sekansi.py` | Target tespit → pan/tilt PID → laser trigger | ~30 sn | Target bbox merkezi, 3 deneme içinde hit |
| `fsm_11_etap.py` | Tam parkur FSM akışı | ~5 dk | 11 etap geçişi, süre <5dk |

## Çalıştırma

```bash
# Önce simülasyon launch
ros2 launch ika_bringup sim_with_mock.launch.py autonomous:=false &

# Senaryo başlat (ayrı terminal)
python3 simulation/scenarios/koni_slalom.py
```

## Raporlama

Her senaryo JSON rapor üretir: `simulation/reports/{senaryo}_{timestamp}.json`.
Rapor içeriği: başlangıç/bitiş zamanı, çarpışma sayısı, tamamlanan etaplar, ortalama hız, max FPS.

KTR §8 saha testi bölümü bu raporlara referans verir.
