# IKA 2026 — Kritik Tasarım Raporu (KTR) v0
## Teslim Tarihi: 1 Haziran 2026

> Bu doküman `KTR_SABLONU.md` üzerine inşa edilmiştir; her iki belge eşzamanlı güncellenmelidir. KTR maksimum **25 sayfa** olmalı (mekanik şartname madde 8).

---

## 1. TAKIM BİLGİLERİ

- **Takım Adı**: _________  <!-- MANUEL: doldurulacak -->
- **Üniversite**: _________
- **Takım Lideri**: _________
- **Yazılım Ekibi**: Metehan (lider, ROS2 altyapı/CI), Berkant (FSM/atış), Yasin (Nav2/sim), Hikmet (YOLO/lane/OCR), M.Emin (Teensy/PID), İrem (EKF/kalibrasyon)
- **Elektronik Ekibi**: _________ <!-- MANUEL -->
- **Mekanik Ekibi**: _________ <!-- MANUEL -->

---

## 2. SİSTEM MİMARİSİ

### 2.1 İki Katmanlı Tasarım
- **Üst seviye** (Jetson Orin Nano 8GB, ARM64, 8×A78, **2048 CUDA**): Ubuntu 22.04 + ROS 2 Humble + Docker
- **Alt seviye** (Teensy 4.1, ARM Cortex-M7 600 MHz): C++/PlatformIO, **100 Hz** kontrol döngüsü
- **İletişim**: USB-C seri, **460800 baud**, micro-ROS DDS pub/sub

> Görsel: `docs/diagrams/02_Container_Architecture.png`

### 2.2 9 ROS 2 Paketi

| Paket | Sorumlu | Önemli Node'lar |
|-------|---------|-----------------|
| `ika_perception` | Hikmet | yolo_detector, lane_detector, sign_reader, mock_perception |
| `ika_navigation` | Yasin | gps_waypoint_navigator, Nav2 launch, SLAM |
| `ika_fsm` | Berkant | fsm_node (3 koşu modu hiyerarşik) |
| `ika_control` | M.Emin | teleop_bridge |
| `ika_sensor` | İrem | sensor_health (EKF divergence izleme), kalibrasyon |
| `ika_shooting` | Berkant + Hikmet | shooting_node (PID + 3 deneme retry) |
| `ika_msgs` | Metehan | 6 custom msg (SystemStatus, VehicleState, MotorCommand, ShootCommand, MotorFeedback, SignDetection) |
| `ika_description` | Metehan + Yasin | URDF (TBD), TF zinciri |
| `ika_bringup` | Metehan | robot.launch.py, gazebo_full_test.launch.py |

### 2.3 Donanım Mimarisi (BOM)

| Bileşen | Model | Görev |
|---------|-------|-------|
| Ana bilgisayar | Jetson Orin Nano 8GB | ROS 2, YOLOv8, Nav2, SLAM |
| Mikrodenetleyici | Teensy 4.1 | PID motor, encoder, fren GPIO, BYS nabız |
| LIDAR | RPLIDAR S2 | SLAM, engel (18 m) |
| Ön kamera | IMX335 (USB) | YOLOv8 + şerit |
| Atış nişan kamerası | Arducam IMX477 (CSI) | Pan/tilt PID hedef |
| Arka kamera | RPi Global Shutter (CSI) | Geri görüş, arka engel |
| IMU | BNO085 | Roll/pitch/yaw 100 Hz |
| GPS | ZED-F9P (RTK) | cm hassasiyet 10 Hz, NTRIP |
| Motor sürücü | 2× Cytron SmartDriveDuo-60 | 4×24V/250W DC motor |
| Batarya tahrik | LiFePO4 8S 25.6V 100 Ah | Smart BMS 100A |
| Batarya kontrol | LiPo 4S 14.8V 5000mAh | DC-DC reg → Jetson, Teensy |
| Fren | 24V elektromanyetik (NC) | Fail-safe |
| BYS | Bağımsız MCU + AND kapısı + röle | Donanımsal güvenlik |

> Detay: `docs/diagrams/03_Component_Jetson_ROS2.png`, `04_Component_Teensy_Firmware.png`

---

## 3. OTONOM NAVİGASYON

### 3.1 SLAM
- **SLAM Toolbox**, online_async modu, /scan → /map (OccupancyGrid)
- Grid çözünürlük: **5 cm** (0.05 m)
- Loop closure: aktif

### 3.2 Nav2
- **Global Planner**: NavFn (Dijkstra)
- **Local Planner**: DWB (Dynamic Window Behavior)
- **Costmap katmanları**: Static + Obstacle + Inflation + YOLOv8 Detection (cone PointCloud2) + Lane Detection (sanal duvar)
- **Recovery**: Spin360, Backup, Wait, Clear Costmap
- **Kinematic kısıt** (mekanik şartname): turning_radius=5 m, corridor=3 m

### 3.3 EKF Sensör Füzyonu
- `robot_localization/ekf_node`: enkoder + BNO085 + ZED-F9P RTK
- TF zinciri: `map → odom → base_link`
- **Divergence detection**: pose_cov > 1.0 m² veya yaw_cov > 0.5 rad² → `/autonomy_enable=false` → otonom mod kapanır

### 3.4 GPS Waypoint Navigator (Yeni)
- `ika_navigation/gps_waypoint_navigator.py`
- /gps/fix → harita koordinatına dönüşüm → Nav2 NavigateToPose action
- Tolerans: 1.5 m (Haversine)
- Otonom başlangıç noktasından ilk waypoint'e RTK ile sürüş

---

## 4. BİLGİSAYAR GÖRÜSÜ

### 4.1 YOLOv8 — 3-Modelli Ensemble (ADR-004)

**Mimari sapma (ADR-001..004 zinciri):** TYF (31 Mart) tek model 9 sınıf vaat etti. Sonra şartname §6 + Şekil-1 ile birebir hizalanma için **ADR-002** (6 sınıf), **ADR-003** (`moving_obstacle` LIDAR-only, 5 sınıf) ve nihayet Hikmet'in eğitim çıktısına göre **ADR-004** (3-modelli ensemble, **17 sınıf**) kabul edildi.

**Modeller:**

| Dosya | Sınıf | Görev |
|---|---|---|
| `models/cone_best.pt` | 1 (`cone`) | §6.7 trafik konisi uzman modeli |
| `models/barrier_best.pt` | 1 (`barrier`) | §6.1 yol kenarı bariyer |
| `models/best-3.pt` | 15 | `sign_01..sign_11`, `sign_11_end`, `sign_stop`, `slider`, `target` |

**§6.2 mantığı (Şekil-1'de teyit):** Her etap için **2 tabela** var — "etap girişi" (düz numara) ve "etap bitişi" (üzeri kırmızı çizgili numara). `sign_11_end` = etap 11 bitişi = **yarış sonu tetikleyici** (FSM `YARIS_TAMAMLANDI` state).

**Etap algılama:** OCR yerine **doğrudan sınıflandırma** (`sign_NN`). OCR güvenilmezliği (uzak mesafe + açı + ışık varyasyonunda <%70) eğitime taşındı.

- **YOLOv8n** mimari, **TensorRT FP16 engine** Jetson Orin Nano 8GB (3 model paralel)
- **Ölçülen performans (2026-05-06, Jetson Orin Nano):**
  - `cone_best.engine`: 3.75 ms GPU, **~250 FPS**
  - `barrier_best.engine`: 3.0 ms GPU, **~250 FPS**
  - `best-3.engine` (15 sınıflı): 3.85 ms GPU ortalama (3.7-4.3 ms aralığı, 0.6 ms variance), **258.9 FPS**
  - **Yarış hedefi 30 FPS → 8.6x fazlasıyla aşıldı**
- Hedef mAP: **mAP50 > 85 %** (her model için), Roboflow eğitim raporundan teyit edilecek
- Çıktı: `/detections` (Detection2DArray, 17 sınıf birleşik), `/perception/obstacle_cloud` (PointCloud2 — `cone, barrier, slider`) → Nav2 costmap

**Notlar:**
- ONNX export PyTorch CPU üzerinden yapıldı (PyTorch 2.11+cu130 vs JetPack 6.2 CUDA 12.6 uyumsuzluğu — TensorRT runtime native CUDA ile sorunsuz). Detay: `docs/decisions/ADR-004-hikmet-ensemble.md`
- Yarış öncesi `sudo nvpmodel -m 0 && sudo jetson_clocks` ile maksimum performans modu aktive edilir.

**Slider çift kayıt (ADR-003 revizyonu):** §6.8 kayar engel hem LIDAR tracker hem kamera (`slider`) ile algılanır. LIDAR primary (geometri + hareket bilgisi), kamera secondary (FOV/occlusion redundancy).

### 4.2 Lane Detection
- HSV beyaz/sarı maske → **Canny 75-150** → HoughLinesP → merkez şerit + sanal duvar PointCloud2
- Nav2 costmap'e semi-statik katman

### 4.3 Sign Reader (YOLO-Based, OCR'sız)

**ADR-004 sonrası refactor:** OCR/HSV pipeline tamamen kaldırıldı. Node `/detections` (Detection2DArray) dinler, sınıf adlarını FSM komutuna çevirir.

| YOLO sınıfı | `/sign/command` çıktısı | Anlam |
|---|---|---|
| `sign_01..sign_11` | `parkur_sign:N` | Etap N başladı |
| `sign_11_end` | `parkur_sign:end` | **Yarış sonu** → FSM `YARIS_TAMAMLANDI` |
| `sign_stop` | `stop` | Rampa DUR (§6.10, etap 8/10) |

3 saniye cooldown korundu. `speed_limit` komut tipi YOLO ensemble'da olmadığı için şu an üretilmez (FSM handler ileriye dönük korunuyor).

---

## 5. DURUM MAKİNESİ (FSM) — 3 KOŞU MODU

### 5.1 Top-level State'ler
```
BASLANGIC_KONTROL → BEKLEME_IDLE → ┬→ MANUEL_MOD     (1. Koşu)
                                    ├→ YARI_OTONOM   (2. Koşu, atışta operatör handover)
                                    └→ TAM_OTONOM    (3. Koşu, alt FSM)
                       ↓                              ↓
                  ACIL_DURDURMA (her yerden)    YARIS_TAMAMLANDI
                                                (sign_11_end → terminal,
                                                 fren kilitli, ADR-004)
```

### 5.2 BASLANGIC_KONTROL Alt Akış
SENSOR → MOTOR → BATTERY → CONNECTION → DONE → BEKLEME_IDLE

### 5.3 TAM_OTONOM Alt State'leri
SERIT_TAKIP, ENGEL_ALGILAMA, TABELA_OKUMA, RAMPA_MODU, ATIS_MODU, HIZLANMA

### 5.4 Geçiş Tetikleyicileri
| Tetikleyici | Hedef State |
|-------------|-------------|
| `/run_mode = "manuel"/"yari_otonom"/"tam_otonom"` | İlgili top-level |
| IMU pitch > 15° | RAMPA_MODU |
| `/sign/command` (parkur_sign:N / stop) | TABELA_OKUMA |
| `/sign/command = parkur_sign:end` (sign_11_end) | **YARIS_TAMAMLANDI** (terminal, fren kilitli) |
| YOLO target tespiti (yari_otonom) | HANDOVER_OPERATOR |
| YOLO target (tam_otonom) | ATIS_MODU |
| `/emergency_stop=true` | ACIL_DURDURMA |
| `/operator/handover_done=true` | YARI_OTONOM (devam) |

> Görsel: `docs/diagrams/05_Main_System_FSM.png`

---

## 6. MOTOR KONTROL (Teensy 4.1)

### 6.1 PID
- Frekans: **100 Hz**
- Başlangıç: Kp=0.8, Ki=0.1, Kd=0.05 — parkur testleriyle kalibre
- Encoder: Manyetik, **1440 CPR**, 10 ms ISR

### 6.2 Diferansiyel Kinematik
- Aks genişliği: 0.993 m
- Tekerlek yarıçapı: 0.15 m
- `v_left = vx - (wz·L/2)`, `v_right = vx + (wz·L/2)`

### 6.3 Güvenlik (Yeni)
- **Watchdog 200 ms**: cmd_vel kesilirse PWM=0 + fren aktif + LED uyarı
- **Elektromanyetik fren NC**: boot'ta fren AKTİF, GPIO HIGH ile çözülür (fail-safe)
- **/brake/command subscribe**: FSM'den gelen fren komutuyla anında bağlanır
- **BYS heartbeat 10 Hz**: Pin 11 üzerinden 50ms HIGH/50ms LOW nabız → bağımsız güvenlik devresine

---

## 7. GÜVENLİK SİSTEMİ (BYS)

### 7.1 Donanımsal AND Kapısı
3 sinyal birleşir:
1. **RF heartbeat** (ELRS, 100 ms periyot)
2. **Jetson sağlık nabzı** (Teensy GPIO 10 Hz)
3. **Fiziksel acil stop butonu** (NC, hardwired)

→ Üçü de "1" değilse kontaktör açılır → motor sürücü gücü kesilir → elektromanyetik fren aktif

### 7.2 Yazılımsal Katman
- cmd_vel timeout (200 ms watchdog) → Teensy
- Sensor health monitor → `/diagnostics` + `/autonomy_enable`
- EKF divergence → otonom disable
- Hız limitleri (parkur aşamasına dinamik)

> Görsel: `docs/diagrams/09_Safety_Critical_Logic.png`

---

## 8. ATIŞ SİSTEMİ

- Kamera: **Arducam IMX477** (CSI)
- Hedef tespit: HSV beyaz mask + en büyük kontur (A3 kağıt, 10 m)
- **PID Pan/Tilt**: Kp=0.003, Ki=0.0001, Kd=0.001
- **Tolerans**: ±5 piksel (TYF/Algoritma Listesi)
- **Atış süresi**: 1.0 s lazer GPIO HIGH
- **Retry logic**: **3 deneme** otomatik, attempt timeout 8 s
- Çıktı: `/shoot/status` → `ATTEMPT_N_TRACKING`, `FIRING`, `COMPLETED_K/3`, `FAILED_ALL`

---

## 9. SİMÜLASYON
- **Gazebo Classic** (sim plugin: `sliding_obstacle`)
- 11 etaplı parkur modeli (`teknofest_parkur_u/v`)
- URDF: `ika_car.urdf.xacro` + 4 STL (wheel × 4 + chasis)
- Test launch: `ros2 launch ika_bringup gazebo_full_test.launch.py`

---

## 10. TEST SONUÇLARI <!-- MANUEL: ekiple doldurulacak -->

### 10.1 Birim Testleri (Docker container'da `colcon test` ile doğrulandı)

**Toplam: 123 test, 0 fail, 0 error** (2026-05-02, Docker ROS 2 Humble ARM64).

| Paket | Test Sayısı | Durum |
|-------|-------------|-------|
| ika_perception | 19 (lane detector pipeline) | ✅ 19/19 |
| ika_control | 17 (teleop bridge + watchdog timeout düzeltildi) | ✅ 17/17 |
| ika_fsm | 46 (state enum 14, ATIS shoot_completed kontratı, sign_11_end terminal, BASLANGIC alt-akış 5 step) | ✅ 46/46 |
| ika_sensor | 18 (DiagnosticArray sensor+EKF count, "Issues:" message format) | ✅ 18/18 |
| ika_navigation | (haversine, delta, tolerans) | ✅ geçiyor |
| ika_shooting | 13 (PID, target, retry) | ✅ 13/13 |
| ika_msgs | (msg dosya formatı) | ✅ geçiyor |
| Teensy firmware | 12 (PID C++) | ✅ geçiyor |

**Yapılan eski-test düzeltmeleri (2026-05-02):**
- `ika_fsm` `test_state_count`: 10 → 14 (sub-state'ler dahil + YARIS_TAMAMLANDI)
- `ika_fsm` `test_transitions_to_idle_when_sensors_ok`: 5-adımlı startup alt-akışına uyumlu hale getirildi
- `ika_fsm` `TestAtisModu` yeniden yazıldı — `_handle_atis` artık `shoot_completed` bayrağına bakıyor (shooting_node retry'i kendi içinde halleder, separation of concerns)
- `ika_fsm` `test_command_start_auto`: TAM_OTONOM hiyerarşi (top-level → SERIT_TAKIP) iki adımlı doğrulama
- `ika_sensor` `test_message_has_all_sensors`: hard-coded 6 → `len(sensors)+overall+ekf` dinamik
- `ika_sensor` `test_overall_error_when_sensor_down`: "Sensors down" → "Issues:" mesaj format değişimine uyum
- `ika_control` `test_watchdog_sends_zero_after_timeout`: `Time(nanoseconds=0)` (clock_type uyumsuzluğu) → `now() - Duration(10s)` ile düzeltildi

**Offline smoke test** (`scripts/smoke_test_offline.py`): ROS 2 ortamı olmadan saf-Python ile **26/26** kritik yol doğrulaması — yolo_detector multi-model parsing, sign_reader 13 senaryo, fsm `parkur_sign:end → YARIS_TAMAMLANDI`, config↔best-3.pt names birebir uyum. Mac/Windows üzerinde `python3 scripts/smoke_test_offline.py` ile koşar.

**Docker test ortamı** (`Dockerfile` + `docker-compose.yml`): ROS 2 Humble base + ament + vision_msgs/cv_bridge/rclpy. Mac/Windows üzerinde `./scripts/docker_test.sh` ile `colcon build --symlink-install && colcon test` çalıştırır (GPU yok, YOLO inference için Jetson gerekir).

### 10.2 Simülasyon Testleri
| Test | Sonuç | Tarih |
|------|-------|-------|
| Gazebo şerit takip | _____ | _____ |
| Koni slalomu | _____ | _____ |
| Rampa DUR-KALK | _____ | _____ |
| 11 etap < 15 dk | _____ | _____ |

### 10.3 Saha Testleri
<!-- MANUEL: saha test günleri sonrası doldurulacak -->

---

## 11. RİSK ANALİZİ

| Risk | Olasılık | Etki | Önlem |
|------|----------|------|-------|
| Sensor arızası | Orta | Yüksek | EKF 2/3 sensörle çalışır + sensor_health uyarı |
| GPS RTK sinyal kaybı | Düşük | Orta | SLAM + encoder fallback (EKF kovaryans threshold) |
| YOLOv8 false positive | Orta | Orta | Conf threshold + per-class uzman model (cone, barrier ayrı) |
| 3-modelli ensemble FPS düşük (Jetson Orin Nano 8GB) | Orta | Orta | TensorRT INT8 export (`.engine`), gerekirse cone+barrier tek modelde birleştir |
| `slider` çift kayıt costmap'te tekrar | Düşük | Düşük | Nav2 inflation layer + voxel obstacle_layer tekrarı emer; saha test ile doğrulanacak |
| `sign_NN` 11 ayrı sınıf görsel benzerliği (1↔11, 6↔9 ters) | Orta | Orta | Hikmet dataset Roboflow QA + KTR §5'te confusion matrix raporu |
| **Roboflow dataset sınıf dengesizliği** (sign_05/06: 25-26 örnek, sign_09/10: 34-42, vs sign_11_end: 149) | **Yüksek** | Orta | (1) Roboflow auto-augment ×3, (2) Class balancing oversampling, (3) Az olan sınıflara saha çekim ile +75 örnek, (4) confidence threshold 0.5→0.65 |
| `slider` (kayar engel) YOLO sınıfında **sadece 2 örnek** — kullanılamaz | **Yüksek** | Düşük | ADR-003 kararı LIDAR primary, kamera secondary. LIDAR tracker (DBSCAN+Kalman) zaten birincil algılayıcı, bu dengesizlik **karar gerekçesini doğruluyor**. Sentetik dataset üretimi `scripts/gazebo_synth_dataset.py` ile mümkün. |
| Motor aşırı ısınma | Düşük | Yüksek | Sıcaklık izleme + Cytron akım limiti |
| Yazılım crash | Düşük | Yüksek | Watchdog 200ms + systemd restart on failure |
| micro-ROS bağlantı koparsa | Orta | Yüksek | Teensy local fallback: PWM=0 + fren |
| BYS RF kaybı | Düşük | Çok yüksek | Donanımsal AND → otomatik güç kesme |

---

## 12. ZAMAN ÇİZELGESİ

| Tarih | Çıktı |
|-------|-------|
| 31 Mart 2026 | TYF teslim ✅ <!-- MANUEL: durum teyidi --> |
| 22 Nisan 2026 | H8 — şerit takip otonom (mevcut hedef) |
| 25 Mayıs 2026 | H12 — 11 etap Gazebo+saha < 15 dk |
| **1 Haziran 2026** | **KTR teslim** |
| **20 Temmuz 2026** | **AKV teslim** (2-5 dk video) |
| 30 Eyl - 4 Eki 2026 | TEKNOFEST Şanlıurfa (yarış + sunum) |

---

## 13. EK GELİŞTİRMELER (KTR Sürümünde Yenilik)

Bu KTR sürümünde aşağıdaki yenilikler eklendi:
- **ADR-001..004 karar zinciri** (sınıf listesi 9→6→5→17 evrim, KTR §5'te ana savunma)
- **3-modelli YOLO ensemble** (`cone_best.pt` + `barrier_best.pt` + `best-3.pt`, **17 sınıf**) — Hikmet eğitim teslim
- **Etap tabelası ayrı sınıf** (`sign_01..sign_11`) — OCR yerine doğrudan sınıflandırma, güvenilirlik ↑
- **`sign_11_end` yarış sonu tetikleyici** — şartname §6.2 Şekil-1 "üzeri kırmızı çizgili etap bitişi" mantığına uyum
- **FSM `YARIS_TAMAMLANDI` terminal state** — etap 11 bitişinde fren kilitli, motor sıfır
- **`moving_obstacle` LIDAR tracker** (DBSCAN + Kalman, `moving_obstacle_tracker.py`) + kamera `slider` çift kayıt
- **Multi-model loader graceful skip** — eksik `.pt` dosyaları başlangıçta WARN ile atlanır
- **Offline smoke test** (`scripts/smoke_test_offline.py`) — ROS 2 olmadan 26/26 kritik yol doğrulaması
- **Docker build/test ortamı** (`Dockerfile` + `docker-compose.yml` + `scripts/docker_test.sh`)
- **FSM 3 koşu modu** (MANUEL/YARI_OTONOM/TAM_OTONOM hiyerarşik)
- **BASLANGIC_KONTROL alt akış** (sensor/motor/battery/connection ardışık)
- **Shooting retry** (3 deneme + attempt timeout + COMPLETED/FAILED_ALL status)
- **EKF divergence detection** → otonom mod auto-disable
- **GPS Waypoint Navigator** node (Nav2 action client)
- **3 kamera launch** (USB front + 2 CSI: aim + rear)
- **Teensy /brake/command subscribe** + **BYS heartbeat 10 Hz GPIO**
- **systemd autostart** (jetson boot)
- **HEIC → JPG dataset prep script**

---

## 14. REFERANSLAR

### Mimari Karar Kayıtları (ADR'ler)
- `docs/decisions/ADR-001-single-yolo-model.md` — tek YOLO modeli (artık 3-modelli ensemble'a evrildi, ADR-004)
- `docs/decisions/ADR-002-spec-driven-class-list.md` — 9→6 sınıf şartname sadık (superseded by ADR-004)
- `docs/decisions/ADR-003-moving-obstacle-lidar-only.md` — LIDAR tracker (revised by ADR-004: çift kayıt)
- `docs/decisions/ADR-004-hikmet-ensemble.md` — **mevcut ana karar**, 17 sınıflı 3-modelli ensemble + per-stage tabela + slider çift kayıt + YARIS_TAMAMLANDI

### Dış Kaynaklar
- ROS 2 Humble: https://docs.ros.org/en/humble/
- Nav2: https://navigation.ros.org/
- YOLOv8: https://docs.ultralytics.com/
- SLAM Toolbox: https://github.com/SteveMacenski/slam_toolbox
- robot_localization: https://docs.ros.org/en/humble/p/robot_localization/
- micro-ROS: https://micro.ros.org/
- TEKNOFEST 2026 İKA Şartname (PDF): `dökümanlar/2026_İnsansız_Kara_Aracı_Türkçe_Şartname.pdf`
