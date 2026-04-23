# IKA 2026 — İyileştirme Yol Haritası

Bu dosya `dökümanlar/` derin analizi + repo mimari denetimi sonucunda çıkan eksikler ve genel best-practice önerilerinin önceliklendirilmiş listesidir.

Tarih: 2026-04-23 (KTR'ye 39 gün, AKV'ye 88 gün, yarışmaya 160+ gün)

---

## 0. ŞU ANDA AÇILAN BLOKERLAR (KTR'den önce)

### 0.1 Donanım kurulumu — Sprint 1 takviminin 13 gün gerisindeyiz

`dökümanlar/YAPILACAKLAR_PLANI.md` Adım 1-9 hâlâ %0:

| Adım | İş | Süre | Sorumlu | Bloker mı? |
|---|---|---|---|---|
| 1 | Jetson Orin Nano JetPack 6.2.2 doğrulama | 30dk | Metehan | EVET |
| 2 | ROS 2 Humble docker imajı build (`docker compose build`) | 1.5sa | Metehan | EVET |
| 3 | Repo Jetson'da `colcon build` | 1sa | Metehan | EVET |
| 4 | Teensy firmware `pio run --target upload` | 30dk | M.Emin | EVET (motor) |
| 5 | RPLIDAR + IMU + GPS + 3 kamera bağla, `ros2 topic hz` doğrula | 2sa | İrem + Metehan | EVET (algılama) |
| 6 | Teleop manuel sürüş (tekerlek havada) | 30dk | M.Emin | EVET (PID) |
| 7 | PID tuning Ziegler-Nichols (`scripts/tune_pid.py` çalıştır) | 1.5sa | M.Emin | ORTA |
| 8 | Kamera intrinsic + LIDAR-kamera extrinsic kalibrasyon | 2sa | İrem + Hikmet | ORTA |
| 9 | SLAM Toolbox haritalama testi (boş alanda) | 1sa | Yasin | ORTA |

**KTR yazılırken bu adımların tamamlanması gerek**, aksi halde "Test Sonuçları" bölümü boş kalır.

### 0.2 YOLOv8 dataset eğitimi

| Adım | İş | Süre | Sorumlu |
|---|---|---|---|
| D1 | `dökümanlar/İka-dataset/` 536 HEIC → JPG dönüşümü (`scripts/heic_to_jpg.py`) | 30dk | Hikmet |
| D2 | Roboflow projesi oluştur, JPG + custom çekim + public datasetleri yükle, **7 sınıfa** etiketle (ADR-002: cone, stage_sign, stop_sign, target, barrier, moving_obstacle, person) | 8-10sa | Hikmet + 1 |
| D3 | `datasets/train_yolov8.py` Colab'da çalıştır (100 epoch) | 2-3sa GPU | Hikmet |
| D4 | Jetson'da `scripts/export_tensorrt.py` (FP16 + INT8 .engine) | 1sa | Hikmet |
| D5 | `models/best.pt` ve `best.engine` GitHub Releases'a upload | 30dk | Metehan |

### 0.3 Eksik dosyalar

- `src/ika_description/urdf/ika.urdf.xacro` — boş, mesh'siz dahi olabilir; Nav2 için TF zinciri gerekli
- `src/ika_navigation/config/parkur_waypoints.yaml` — Şanlıurfa GPS koordinatları placeholder

---

## 1. UYGULAMASİ KISA (1-3 saat) — bu hafta yapılabilir

### 1.1 Custom mesaj cleanup
**Sorun**: `ika_msgs` 6 custom msg tanımlı, 5'i atıl. Code generation overhead, yanlış kontrat sinyali.

**Karar matrisi**:
- `MotorCommand` → KULLAN (teleop_bridge → Teensy uçtan uca tipsiz Float32MultiArray yerine strongly-typed)
- `MotorFeedback` → KULLAN (aynı gerekçe)
- `SignDetection` → KULLAN (sign_reader String yerine, OCR confidence/bbox alanlı)
- `SystemStatus` → SİL (sensor_health_node DiagnosticArray kullanıyor, redundant)
- `VehicleState` → SİL (FSM /fsm/state String yeterli)
- `ShootCommand` → KULLAN veya SİL (Bool zaten yetiyor; eğer pan/tilt offset gerekirse kullan)

İş: ~3 saat refactor.

### 1.2 `/lane/pointcloud` tüketicisi yok
Lane detector PointCloud2 yayınlıyor ama Nav2'de `lane_layer` topic değişti mi?
- Şu an `nav2_params.yaml:161 topic: /lane/pointcloud` ✅ kontrol edildi, Nav2 dinliyor
- Sorun yok aslında — agent yanlış raporladı. Yine de doğrulayın.

### 1.3 `/camera/rear/image_raw` orphan
**Karar**: Arka kameranın TYF'deki amacı "geri görüş + arka engel algılama". Şu an consumer yok.
- Seçenek A: KTR'ye kadar publish'i kapat (boşa veri) — `cameras.launch.py`'de `enable_rear:=false` default
- Seçenek B: Geri görüş için bir REVERSE_MODE state'i ekle (FSM'e), sadece geri vites'te aktive
- Seçenek C: Olduğu gibi bırak, rosbag'e gitsin (kayıt değerli)

Seçim: **C** (en az iş, gelecek için açık kapı).

### 1.4 `/servo/pan_cmd` + `/servo/tilt_cmd` HW driver yok
shooting_node Float32 yayınlıyor, hiçbir node dinlemiyor. Pan/tilt HW driver'ı atış sırasında lazım.

**Plan**:
- Kısa: Teensy firmware'e ek 2 PWM çıkışı (pin 6'ya zaten encoder var, yeni pin: 14, 15) + servo angle subscriber
- Orta: Ayrı Arduino Nano (UART/I2C) servo controller
- Uzun: Dynamixel veya akıllı servo

İş: ~2 saat (Teensy yolu) — D-day'den önce yapılmalı çünkü atış %20 puan.

### 1.5 PR template + ISSUE template doldurulmamış
`.github/PULL_REQUEST_TEMPLATE.md`, `.github/ISSUE_TEMPLATE/*.md` repo'da ama `@CODEOWNERS` placeholder. GitHub kullanıcı adlarıyla güncelleyin (`@hikmet` → gerçek handle).

İş: 15dk, takım üyelerinden GH handle topla.

### 1.6 `gazebo_full_test.launch.py` argument hardcoded
`use_sim_time:="true"` hardcoded — sub-launch'lara `autonomous` argümanı geçilmiyor. Test esnek değil.

İş: 30dk refactor.

### 1.7 `.gitattributes` + Git LFS
Eğitilmiş `.engine` dosyaları (~500MB INT8, ~850MB FP16) repo'ya gitmemeli. `.gitignore`'da `*.pt`, `*.engine`, `*.onnx` zaten var ✅. Ama `models/` klasörü için `git lfs track` yapılmalı (manifest dosyası için).

İş: 15dk, sadece `.gitattributes` oluştur ve dokümante et.

---

## 2. UYGULAMASİ ORTA (1-2 gün)

### 2.1 Teensy firmware'i CI'da build
Şu anda `colcon` Python paketleri test ediyor, Teensy yok. PlatformIO docker imajı + `pio test` workflow step.

**Etki**: PID test case'leri (12 adet) her PR'da koşar — regression yakalar.

İş: ~3 saat (workflow yaml + arm-embedded toolchain konfigürasyonu).

### 2.2 `/fsm/speed_limit_kmh` Nav2 adaptasyonu
FSM yayınlıyor, hiçbir node dinlemiyor. Nav2 controller_server'ın `max_vel_x` parametresini dinamik güncellemek için iki yol:
- **A**: Custom adapter node — `/fsm/speed_limit_kmh` Float32 → Nav2 SetParameters service çağrısı
- **B**: Nav2 controller plugin yeniden yapılandırma (lifecycle)

A daha basit. ~3 saat.

### 2.3 Saha veri toplama metodolojisi
TYF sec.8.1 sözünü verdi: "Tüm topic'ler NVMe SSD `/data/bags/` altına kaydedilir. Her tur sonrası performans metrikleri çıkarılır."

Eksik:
- `scripts/extract_metrics.py` — bag dosyasından FPS, drop rate, latency, distance traveled, lap time çıkar
- `scripts/replay_rosbag.sh` (var) ile deterministik test pipeline
- Jupyter notebook template (TYF sec.8.3 — "hakem heyeti veri paketi")

İş: ~6 saat.

### 2.4 Foxglove/Grafana telemetri (TYF sec.8.4)
Foxglove Studio config dosyası (.json layout) `docs/foxglove_layout.json` olarak repo'ya konabilir. Operatör panelinde araç konumu, hız, sensor health, FSM state, batarya görünür.

Alternatif: Grafana + Prometheus + ros_bridge_suite (daha karmaşık).

Tavsiye: **Foxglove**. ~4 saat.

### 2.5 Her paket için README
`ika_msgs`, `ika_sensor`, `ika_control`, `ika_perception`, `ika_navigation`, `ika_fsm`, `ika_shooting`, `ika_description` — README.md dosyaları var ama içerikleri farklı kalitede. Standart şablon: amaç, node listesi, topic kontrat, parametre, bağımlılık, test.

İş: ~4 saat (paket başına 30dk).

---

## 3. UZUN VADELİ MİMARİ İYİLEŞTİRMELER (KTR sonrası, AKV öncesi)

Bu öneriler genel ROS 2 best-practice'inden geliyor; KTR teslim baskısı yüzünden sonraya bırakılabilir ama AKV/yarışma performansı için fayda sağlar.

### 3.1 Composable Nodes (intra-process communication)
Şu an her node ayrı process; image topic'leri serialize/deserialize maliyeti var.

**Plan**: `cameras.launch.py` + `perception.launch.py` zincirini `ComposableNodeContainer` altına al. Camera → YOLO → tracker tek pointer-pass.

**Kazanç**: Jetson Orin Nano CPU'da %30 latency düşüşü, kamera→YOLO→FSM zinciri 100ms altında kalır.

İş: ~1 gün refactor.

### 3.2 Lifecycle Nodes
FSM, perception, shooting node'larını `LifecycleNode` yapın. Saha test'te "yarı çalışır" durum yerine açık state machine ile debug süresi 3x düşer.

**Plan**: `rclpy.lifecycle.LifecycleNode` kullan, on_configure/on_activate/on_deactivate/on_shutdown callback'leri yaz. FSM'in BAŞLANGIÇ_KONTROL state'i lifecycle CONFIGURING ile birleşir.

İş: ~2 gün.

### 3.3 MultiThreadedExecutor + ReentrantCallbackGroup
FSM tek-threaded — IMU 100Hz callback gelirse `/scan` 10Hz callback gecikebilir.

**Plan**: `MultiThreadedExecutor(num_threads=4)` + her timer'a/subscription'a `ReentrantCallbackGroup`. Kritik: thread-safe state değişkenleri için `threading.Lock`.

İş: ~3 saat (FSM, sensor_health, shooting node'larında).

### 3.4 BehaviorTree.CPP veya py_trees
Custom enum FSM 11 etap × dallanma = >40 state üretebilir. Behavior Tree ile reusable subtree (örn. "TabelaİsleSubtree", "RampaDurKalkSubtree").

**Plan**: `py_trees_ros` (Python) ya da `behaviortree_cpp_v3` (C++). Mevcut FSM'den geçiş aşamalı yapılabilir — TAM_OTONOM substate'leri BT olarak yeniden yaz.

İş: ~3-4 gün ama büyük fayda. KTR sonrası.

### 3.5 STVL (Spatio-Temporal Voxel Layer)
Nav2'nin standart `obstacle_layer` 2D — rampada Z değişimi yüzünden ghost obstacle üretir.

**Plan**: STVL plugin yükle (`apt install ros-humble-spatio-temporal-voxel-layer`). `nav2_params.yaml` `local_costmap.plugins`'e ekle. Mark/clear mantığı pointcloud-temelli.

İş: ~1 gün (config + saha test).

### 3.6 micro-ROS message tip standardizasyonu
Şu an Teensy `Float32MultiArray` motor_cmd/feedback için kullanıyor. Custom `MotorCommand`/`MotorFeedback` msg'lerine geçmek strongly-typed kontrat sağlar (timestamp, status code dahil).

**Risk**: Teensy micro-ROS Custom msg generation gerek (rosidl_generator_c). Build zinciri karmaşıklaşır.

**Karar**: KTR sonrası. Şu anki Float32MultiArray çalışıyorsa dokunma.

### 3.7 EKF kovaryans tuning + GPS integration
`robot_localization/ekf.yaml` default değerlerle. Saha testte odom/IMU/GPS füzyonu drift edebilir.

**Plan**: `monitor_system.py` ile saha bag kayıtları topla, kovaryans matrislerini `ros2 topic echo /odometry/filtered` ile karşılaştır, manuel iyileştir.

İş: ~2 gün İrem.

### 3.8 ML model versiyon yönetimi
`models/best.pt` GitHub Releases'a yüklenecek (`scripts/upload_model.sh` var). Lakin reproducibility için:
- Eğitim run'ı için commit hash + dataset hash + epoch metadata
- WandB veya MLflow entegrasyonu

İş: ~1 gün, KTR sonrası iyileştirme.

---

## 4. GEÇMIŞ TAKIM ARAŞTIRMASI (TODO)

Bu bölüm **henüz yapılamadı** çünkü ilgili agent'a web izinleri reddedildi. Sonraki oturumda WebSearch + WebFetch açıkken aşağıdaki sorgular koşulmalı:

```
- "TEKNOFEST İKA 2024 sıralama"
- "TEKNOFEST İKA 2025 birinci"
- "site:github.com teknofest robotaksi ros2"
- "ITU AGV teknofest github"
- "ODTU robotaksi teknofest"
- WebFetch: https://teknofest.org/tr/yarismalar/insansiz-kara-araclari-yarismasi/
```

**Beklenen çıktı**: 2024-2025 derece almış 5 takımın tech stack analizi, GitHub açık kaynak repo'ları, ortak kalıpları (SLAM Toolbox vs RTAB-Map, YOLOv8 vs YOLOv11, MCU tercihleri, atış mekanizmaları).

Bu yapıldığında bu dosyaya "Bölüm 5: Rakip analizi" eklenecek.

---

## 5. UYGULAMA ÖNCELİĞİ (yeniden özet)

```
HAFTA 1 (24-30 Nis):  Sprint 1 donanım kurulumu (0.1) + dataset etiketleme başlat (0.2 D1-D2)
HAFTA 2 (1-7 May):    Custom msg cleanup (1.1) + servo HW driver (1.4) + dataset eğit (D3-D4)
HAFTA 3 (8-14 May):   Teensy CI (2.1) + Foxglove (2.4) + saha test ilk parkur
HAFTA 4 (15-21 May):  KTR yazımı %100 + Şanlıurfa GPS koordinatları + saha tekrar
HAFTA 5 (22-31 May):  KTR final review + 1 Haziran teslim
HAFTA 6+ (Haziran):   Composable nodes (3.1) + Lifecycle (3.2) + MT executor (3.3)
HAFTA 9 (15-22 Tem):  AKV çekimi
```

KTR'ye **39 gün kaldı** — Sprint 1'in tamamlanması en geç **27 Nisan** olmalı. Aksi halde KTR'de "Test Sonuçları" bölümü senaryo bazlı yazılır, gerçek ölçüm yerine.
