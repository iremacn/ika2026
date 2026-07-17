# IKA 2026 — Claude Code Rehberi

TEKNOFEST 2026 İnsansız Kara Aracı yarışması için geliştirilen ROS 2 Humble + Teensy 4.1 monorepo.

> Güncel durum (5 Temmuz 2026): KTR geçildi (sonuç 29 Haziran). Ana hedef
> AKV (20 Temmuz) ve gerçek araç/saha kanıtıdır. Eski planlardaki KTR geri
> sayımları tarihsel kayıttır.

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
- **Alt (Teensy 4.1)** — C++/PlatformIO, micro-ROS UART. 100 Hz PID motor kontrol, encoder odometri, watchdog, fren GPIO, BYS heartbeat, lazer GPIO, pan/tilt servo.

İletişim: USB-C seri 460800 baud, micro-ROS DDS.

```
9 ROS 2 paketi:
  ika_msgs        custom mesaj tanımları (6 msg; SystemStatus aktif, diğerleri kademeli geçişte)
  ika_sensor      RPLIDAR + 3 kamera + IMU + GPS + EKF + sensor_health
  ika_control     cmd_vel arbiter + teleop_bridge (cmd_vel -> motor_cmd)
  ika_perception  yolo_detector, lane_detector, sign_reader, moving_obstacle_tracker, cone_lidar_marker
  ika_navigation  slam_toolbox + Nav2 + gps_waypoint_navigator
  ika_fsm         resmi MANUEL/TAM_OTONOM + geliştirme YARI_OTONOM; 11 etap
  ika_shooting    pan/tilt PID + 3 deneme retry + lazer GPIO
  ika_description minimal URDF/TF modeli (base, tekerlekler, kamera/LIDAR/IMU/GPS frame'leri)
  ika_bringup     orchestrator launch'lar + waypoint follower + image capture
```

## Kritik Dosyalar

- `firmware/teensy/include/config.h` — pin atamaları, watchdog 200ms, PID katsayıları, BYS 10 Hz
- `firmware/teensy/src/main.cpp` — micro-ROS executor (5 sub + 1 timer), PID 100 Hz, fail-safe (watchdog -> fren), servo/lazer GPIO
- `src/ika_description/urdf/ika_car.urdf.xacro` — gerçek araç için minimal TF modeli
- `src/ika_perception/config/perception_params.yaml` — kamera topic, YOLO ensemble, lane HSV, moving obstacle parametreleri
- `src/ika_navigation/config/nav2_params.yaml` — costmap layers (static + obstacle + yolo + lane + inflation)
- `src/ika_navigation/config/slam_params.yaml` — slam_toolbox online_async
- `src/ika_sensor/config/ekf.yaml` — robot_localization füzyon (odom + IMU + GPS)
- `datasets/ika_dataset.yaml` — ADR-004 17 sınıflı ensemble veri seti: cone/barrier modelleri + sign/slider/target modeli
- `docs/ktr/output/KTR_2026_FINAL_v11_WORD_SAFE.docx` — teslim edilen final KTR
- `docs/PROJE_BUTUNCUL_DENETIM_2026-06-19.md` — güncel bütüncül denetim
- `docs/ZINCIR_TEST_PLANI.md` — sim/Jetson canlı zincir kanıt planı

## Otorite Kaynaklar (drift olursa hangisine güven)

Dökümanlar `docs/` ve yerel arşiv altındaki proje belgelerinde tutulur:

1. **`docs/decisions/ADR-004-hikmet-ensemble.md`** — güncel perception/dataset mimari kararı
2. **Resmi TEKNOFEST şartnamesi** — yarış kuralı için nihai kaynak
3. **Teslim edilen final KTR** — takımın jüriye verdiği tasarım beyanı
4. **`docs/ZINCIR_TEST_PLANI.md`** — AKV için end-to-end kanıt planı
5. **Kod + saha test çıktıları** — bir özelliğin gerçekten çalıştığının kanıtı

Eski 6 sınıflı ADR-002 notları yalnızca tarihsel bağlamdır; yeni geliştirmede ADR-004'e göre hareket et.

## Yarışma Takvimi (Kritik)

| Teslim | Tarih | Durum (2026-07-05) |
|---|---|---|
| TYF | 31 Mart 2026 | Teslim edildi |
| KTR | Teslim edildi | Geçildi (sonuç 29 Haziran) |
| **AKV (Araç Kanıt Videosu)** | **20 Temmuz 2026** | **Ana hedef — canlı zincir + saha testi gerekli** |
| Yarışma | 30 Eylül - 4 Ekim 2026 | Şanlıurfa |

AKV için en değerli kanıt: `/camera -> /detections -> /sign/command ->
/fsm/state -> /cmd_vel/navigation -> cmd_vel_arbiter -> /cmd_vel ->
/motor_cmd` zincirinin rosbag, Hz, latency ve `rqt_graph` çıktısı.

## Build & Run

```bash
# Lokal makine (Mac/Linux)
git clone ... && cd ika2026
colcon build --symlink-install
source install/setup.bash

# Build/test container'ı (saha bringup imajı DEĞİL; models/ ve simulation/
# mount edilmez, CMD build+test koşar)
docker compose -f docker-compose.yml up

# Tam araç bringup
ros2 launch ika_bringup robot.launch.py autonomous:=true

# Gazebo simülasyonu (parkur mesh'i + kayar engel + ika_car_v2)
ros2 launch ika_bringup spawn_ika_car.launch.py

# Tam otonom parkur sim'i (spawn + EKF + Nav2 + rota + FSM + GERÇEK YOLO algı)
ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=ana run_route:=true run_fsm:=true run_yolo:=true

# Simülasyondan eğitim verisi toplama
ros2 launch ika_bringup data_collection.launch.py
```

> Sim notu (güncel 2026-07-17): eski sim_with_mock/sim_with_yolo/
> gazebo_full_test launch'ları, ika_parkur_demo.world ve simulation/scenarios/
> senaryoları silindi. f03f6fb (2026-06-24) ile araç modeli sensörlü ika_car_v2
> oldu: 360° LIDAR ve 3 kamera `/camera/{front,aim,rear}/image_raw` (gerçek
> araç topic adlandırmasıyla uyumlu). Dünyaya su geçişi + çakıl yol fiziği +
> 8 FİZİKSEL koni eklendi; etap tabelaları ve atış hedefi ana parkur MESH'ine
> GÖMÜLÜ fiziksel objelerdir. LIDAR sim'de `/scan_raw` yayınlar; `/scan`'i
> scan_pitch_gate üretir (IMU pitch filtresi, spawn launch'ları başlatır).
>
> ALGI TAMAMEN GERÇEK YOLO (2026-07-16): mock_perception + mock_objects_*.yaml
> KALDIRILDI. `autonomous_parkur.launch.py run_fsm:=true run_yolo:=true` →
> yolo_detector + sign_reader (tabela/hedef) + cone_lidar_marker (koni, LIDAR
> konum + YOLO sınıf füzyonu) FSM'i ve Nav2 costmap'i DOĞRUDAN besler. Araç
> parkuru GERÇEK YOLO ile tamamlar: koni + tabela + hedef gerçek YOLO ile
> tespit edilir; kayar engel LIDAR moving_obstacle_tracker ile geçilir. `run_fsm`
> artık `run_yolo` gerektirir (tek algı kaynağı gerçek YOLO). Yalnız ATIŞ
> `mock_shoot` ile simüle edilir (sim'de gerçek atış donanımı yok). `fsm_from_yolo`
> argümanı kullanımdan kaldırıldı (komut uyumu için kabul edilir, no-op).
> Sim = ENTEGRASYON + parkur akışı kanıtı; algı DOĞRULUĞU (domain farkı) ve
> gerçek-araç saha kanıtı (kalibrasyon, TensorRT FPS/VRAM, gerçek tabela/koni/
> hedef TP, atış donanımı) hâlâ AÇIKTIR.

Detaylı adımlar: proje planı ve zincir test dokümanları.

## Bilinen Sınırlamalar (KTR'de açıklanmalı)

- Gerçek araçta 3 kamera intrinsic ve LIDAR-kamera extrinsic kalibrasyonu yapılmadı
- Jetson üzerinde 3 TensorRT model + Nav2 + SLAM eşzamanlı VRAM/FPS kanıtı bekleniyor
- PID kazançları saha-tune edilmedi
- Şanlıurfa parkur GPS waypoint koordinatları placeholder
- Atışta ön kamera YOLO ile kaba hedef tetikler; nişan kamerası kırmızı hedef
  geometrisiyle hassas merkezler. Vuruş doğrulama sensörü yoktur
- `/motor_feedback` mevcut firmware'de hız/tick/watchdog yayınlıyor; batarya voltajı henüz firmware payload'ında yok
- Custom msg'lerin 5/6'sı üretimde kullanılmıyor; KTR'de “tam tip güvenli mesaj mimarisi” iddiası kurulmaz
- ELRS/CRSF alıcı entegrasyonu firmware'de yok; manuel koşu saha öncesi P0'dır
- Tek sim dünyası sliding_obstacle.world (teknofest_parkur_u mesh'i + kayar
  engel + su geçişi + çakıl yol + ika_car_v2 + 8 FİZİKSEL koni). Etap tabelaları
  ve atış hedefi ana parkur MESH'ine gömülü fiziksel objelerdir; gerçek YOLO
  bunları tespit eder ve araç parkuru gerçek YOLO ile tamamlar (koni + tabela +
  hedef). Yalnız ATIŞ sim'de `mock_shoot` ile simüle edilir (gerçek atış
  donanımı yok). Sim = entegrasyon + parkur akışı kanıtı; algı DOĞRULUĞU (sim
  texture ≠ gerçek foto domain farkı) sim'de ölçülmez ve gerçek-araç saha
  kanıtı (3 kamera/LIDAR kalibrasyonu, Jetson TensorRT eşzamanlı FPS/VRAM,
  gerçek tabela/koni/hedef TP oranı, atış donanımı) hâlâ AÇIKTIR
- KTR'deki custom RViz paneli, otomatik kamera çözünürlük düşürme ve dört
  bağımsız encoder iddiaları mevcut kod/donanım sözleşmesiyle doğrulanmamıştır
- Gazebo Classic 11 arm64'te hiçbir apt deposunda yok (Ubuntu ve OSRF yalnız
  amd64 derliyor; Classic Ocak 2025'te EOL). Sonuç: Apple Silicon Mac
  VM'lerinde ve Jetson'da Classic sim apt ile kurulamaz; sliding_obstacle
  plugin'i arm64'te derlenmez (`colcon build --packages-skip sliding_obstacle`).
  Classic sim x86 Linux'ta koşulur; arm64 için gz-sim (Fortress) alternatifi
  değerlendiriliyor

## Git Stratejisi

- `main`: stabil entegrasyon branch'i; yarışa yakın dönemde herkes testten önce `git pull` çeker
- `feature/*`: büyük işler için branch + PR + squash merge
- Commit mesajı: kısa Türkçe açıklama, mümkünse paket/alan adıyla
- Kullanıcıya ait untracked/doküman dosyaları seçmeden `git add -A` kullanma; commit'e sadece ilgili değişiklikleri stage et

## Test

```bash
# Offline smoke ve statik kontroller
python3 scripts/smoke_test_offline.py
python3 -m compileall -q src scripts datasets
python3 -m flake8 --max-line-length=120 --extend-ignore=E501,W503 --exclude=build,install,log,__pycache__ .

# ROS ortamında
colcon test --packages-select ika_fsm ika_perception ika_shooting ika_sensor ika_control ika_msgs ika_navigation
colcon test-result --verbose

# Teensy firmware (PlatformIO)
cd firmware/teensy && pio test
```

CI: `.github/workflows/build.yml` PR'da fail-fast çalışır; test maskeleme (`|| true`) kullanılmaz.

## Geliştirme Notları

- **Topic adlandırma**: 3 kamera = `/camera/{front,aim,rear}/image_raw`. Tek `/camera/image_raw` kullanma.
- **YOLO sınıfları**: ADR-004 ensemble. Cone/barrier ayrı modeller; sign_01..sign_11, sign_11_end, sign_stop, slider, target ortak model.
- **Model fallback**: `.engine` yoksa aynı isimli `.pt` dosyasına düşülür; Mac/dev makinede TensorRT zorunlu değildir.
- **FSM perception bağı**: `/detections`, `/autonomy_enable`, `/perception/moving_obstacle/detected` tüketilir. `vision_msgs` yoksa node graceful degradation yapar.
- **moving_obstacle**: LIDAR tracker birincil, YOLO slider/engel sınıfları destekleyici sinyal.
- **Fren mantığı**: 24V NC (LOW=fren aktif, HIGH=fren çözüldü, fail-safe). Watchdog fail'de Teensy fren'i otomatik aktive eder.
- **Hız komutu sahipliği**: Nav2 `/cmd_vel/navigation`, manuel kaynak
  `/cmd_vel/manual`, FSM `/cmd_vel/safety` yayınlar. Yalnız
  `cmd_vel_arbiter` nihai `/cmd_vel` topic'ini yayınlar.
- **Lazer interlock**: lazer açıkken Teensy motor ve pan/tilt hareketini
  donanım-yakını katmanda reddeder; 1.3 saniyede zorunlu kapanır.
- **BYS**: Donanımsal AND gate — RF heartbeat + Jetson health (10 Hz GPIO pin 11) + fiziksel buton.
- **micro-ROS executor**: Yeni subscriber/timer eklerken executor handle sayısını ve statik mesaj kapasitesini birlikte güncelle.

## Daha Fazlası

- `docs/diagrams/` — sistem diyagramları
- `docs/ktr/` — KTR taslakları ve şablonlar
- `docs/ZINCIR_TEST_PLANI.md` — canlı entegrasyon kanıt akışı
- `docs/SIM_YOLO_ZINCIR_PLANI.md` — sim'de YOLO: 3 seviyeli entegrasyon planı
