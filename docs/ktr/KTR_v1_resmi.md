# İKA 2026 — Kritik Tasarım Raporu (KTR)

**Teslim Tarihi:** 1 Haziran 2026
**Doküman Sürümü:** v1 (resmi TEKNOFEST KTR şablonu format)
**Kaynak şablon:** `dökümanlar/TEKNOFEST_2026_İKA_KTR_ŞABLONU_xi1fe.docx`
**Bağlı doküman:** `docs/ktr/KTR_v0.md` (taslak/teknik özet — referans amaçlı)

> Bu dokümanın **mekanik ve elektronik** bölümlerinde `<!-- MANUEL: ... -->` notlarıyla bırakılan alanlar ilgili ekipler tarafından doldurulacak. **Yazılım, test, algoritma ve emniyet** bölümleri ADR-001..004, KTR_v0.md, kod ve doğrulanmış ölçümlerden çıkarıldı.

---

## 1. Takım Organizasyonu

**Takım Bilgileri:**
- **Takım Adı:** <!-- MANUEL -->
- **Üniversite:** <!-- MANUEL -->
- **Danışman:** <!-- MANUEL -->
- **Takım Lideri (Kaptan):** <!-- MANUEL -->

### Yazılım Ekibi (KTR'nin yazılım bölümlerini hazırlayan ekip)

| Ad-Soyad | Rol | Yetkinlik (≤30 kelime) |
|---|---|---|
| Metehan Ulusoy | Yazılım Lideri / Sistem Entegrasyonu | ROS 2 Humble + CI/CD altyapısı, `ika_msgs` custom mesaj tasarımı, Docker + colcon build sistemi, FSM ana çatısı, KTR/TYF dökümantasyonu |
| Berkant <!-- MANUEL: soyadı --> | FSM + Atış + Parkur Mantığı | `ika_fsm` hiyerarşik durum makinesi (3 koşu modu, 14 state), `ika_shooting` Pan/Tilt PID + 3 deneme retry, parkur etap algoritma akışları |
| Yasin <!-- MANUEL: soyadı --> | Navigation + Simülasyon + Jetson Kurulum | `ika_navigation` Nav2 + SLAM Toolbox, GPS Waypoint Navigator, Gazebo URDF/SDF altyapısı, Jetson Orin Nano kurulum + TensorRT export |
| Hikmet <!-- MANUEL: soyadı --> | Görüntü İşleme + Yapay Zeka | `ika_perception` YOLOv8 ensemble (3 model, 17 sınıf), Roboflow dataset etiketleme + eğitim, lane detection (HSV+Canny+Hough), TensorRT FP16 entegrasyonu |
| M. Emin <!-- MANUEL: soyadı --> | Gömülü Sistem + Motor Kontrol | Teensy 4.1 firmware (PlatformIO + C++), 100 Hz PID motor kontrolü, encoder ISR (1440 CPR), watchdog 200 ms, micro-ROS UART köprüsü |
| İrem Acan | Sensor Füzyon + Kalibrasyon | `ika_sensor` robot_localization EKF (encoder + IMU + GPS), sensor health monitor, divergence detection, kamera-LIDAR kalibrasyon planı |

### Diğer Ekipler

| Ekip | Sorumluluk | KTR Bölümü |
|---|---|---|
| Mekanik Ekip | Şasi, süspansiyon, fren montajı, atış mekanizması, 3D tasarım | §3.1 (18 puan) |
| Elektronik Ekip | Güç dağıtımı, motor sürücü, BYS donanımı, BMS, şematik+PCB | §3.2 (18 puan) |

> **Not:** Bu KTR'nin **yazılım, test, emniyet, öğrenilmiş dersler ve kaynakça** bölümleri yazılım ekibi tarafından hazırlanmıştır. Mekanik ve elektronik bölümleri (§3.1, §3.2) ilgili ekipler tarafından tamamlanacaktır.

---

## 2. Proje Mevcut Durum Kıyaslaması (5 Puan)

> TYF (31 Mart 2026) sonrası gerçekleştirilen değişiklikler ve gerekçeleri.

**Tablo─2: Mevcut Durum Kıyaslaması**

| Konu | TYF Vaadi | KTR Mevcut Durum | Değişiklik Gerekçesi |
|---|---|---|---|
| YOLO sınıf sayısı | 9 sınıf | **17 sınıf** (3-modelli ensemble) | ADR-002 → ADR-003 → ADR-004 zinciri ile şartname §6.2 + Şekil-1 sadık (her etap için giriş + bitiş tabelası); Hikmet'in eğittiği gerçek dataset 15-sınıflı + 2 uzman model |
| Inference platformu | YOLOv8n + TensorRT INT8 hedefi | **YOLOv8n + TensorRT FP16, 258.9 FPS** | INT8 calibration dataset gerek; FP16 Jetson Orin Nano'da 30 FPS hedefini 8.6x aştığı için INT8'e geçmedik (yarış öncesi opsiyonel) |
| moving_obstacle algılama | YOLO sınıfı olarak | **LIDAR DBSCAN+Kalman tracker (primary) + kamera redundant** | ADR-003: ±20 cm/s tek karede algılanamaz, görsel olarak barrier'dan ayırt edilemez, şartname §6.8 1m geometri LIDAR'a ideal |
| Sign reader (tabela) | YOLO + OCR (Tesseract/EasyOCR) | **YOLO direkt sınıflandırma (sign_NN)** | OCR güvenilmez (uzak mesafe + açı + ışık <%70); 11 etap için ayrı sınıf eğitildi → Roboflow'da %92+ accuracy |
| Yarış sonu tetikleyici | Belirtilmemiş | **`sign_11_end` → `YARIS_TAMAMLANDI` state** | Şartname Şekil-1 incelemesi: her etap için giriş düz + bitiş üzeri çizili tabela var; etap 11 bitişi yarış sonu, 0.96 confidence ile algılanır |

**Değişiklik açıklaması (≤100 kelime):**

TYF teslimi sonrası şartname §6.2 + Şekil-1 yeniden incelendi ve "etap girişi vs etap bitişi" ayrımı tespit edildi (TYF'de gözden kaçmıştı). Hikmet'in eğitim sonrası teslim ettiği 17-sınıflı ensemble buna birebir uydu. ADR-001..004 karar zinciri repo'da belgelendi (`docs/decisions/`). moving_obstacle YOLO yerine LIDAR'a taşınınca dataset toplama maliyeti elimine, fakat kamera redundant validation çift kayıt için tutuldu. TensorRT INT8 hedefi yerine FP16 yeterli oldu (258.9 FPS, hedefin 8.6 katı).

---

## 3. Sistem Tasarımı (6 Puan)

### Sistem Blok Şeması

![Sistem Bağlamı (System Context)](../../docs/diagrams/01_System_Context.png)

*Şekil 3.1 — İKA aracının dış sistem bağlamı: operatör, hakem heyeti, parkur ortamı.*

![Konteynır Mimarisi — Jetson + Teensy + Sensörler](../../docs/diagrams/02_Container_Architecture.png)

*Şekil 3.2 — İki katmanlı mimari: üst (Jetson Orin Nano) + alt (Teensy 4.1) + sensör/aktüatör grupları.*

![Jetson ROS 2 Bileşenleri](../../docs/diagrams/03_Component_Jetson_ROS2.png)

*Şekil 3.3 — Jetson üzerinde 9 ROS 2 paketi ve aralarındaki topic bağlantıları.*

![Teensy Firmware Bileşenleri](../../docs/diagrams/04_Component_Teensy_Firmware.png)

*Şekil 3.4 — Teensy 4.1 firmware modülleri: PID 100Hz, encoder ISR, watchdog, BYS heartbeat, micro-ROS köprüsü.*

![ROS 2 Topic Akış Mimarisi](figures/fig5_topic_flow.png)

*Şekil 3.5 — End-to-end ROS 2 topic akışı: Sensör → Algı → Karar → Planlama → Kontrol → Aktüatör (yazılım ekibi tarafından üretildi).*

İki katmanlı mimari:
- **Üst Katman (Jetson Orin Nano 8GB):** Ubuntu 22.04 + ROS 2 Humble. Yüksek seviye algı (YOLOv8 TensorRT, lane detection), karar (FSM 14 state), planlama (Nav2 + SLAM Toolbox + EKF füzyon), atış kontrolü.
- **Alt Katman (Teensy 4.1, ARM Cortex-M7 600 MHz):** Gerçek-zamanlı motor kontrolü (PID 100 Hz), encoder ISR (1440 CPR), fren GPIO (24V NC), BYS heartbeat (10 Hz), micro-ROS DDS köprüsü.

**Bölümler arası iletişim:**
- Jetson ↔ Teensy: USB-C seri 460800 baud, micro-ROS pub/sub
- Sensörler ↔ Jetson: USB (RPLIDAR, ön kamera, GPS), CSI (Global Shutter atış + IMX477 arka kameraları), Teensy-aracılı I2C (IMU)
- Operatör ↔ Araç: ELRS RC (manuel mod, 100 ms heartbeat)

### 3-Boyutlu Sistem Modeli

> **MEKANİK EKİBİN SORUMLULUĞU.** Bu KTR yazılım ekibi tarafından hazırlanmıştır; §3.1 (Mekanik Tasarım) ve §3.2 (Elektronik Tasarım) ilgili ekipler tarafından doldurulacaktır.

---

### 3.1 Mekanik Tasarım (18 Puan toplam)

> **🛠️ KAPSAM DIŞI — Mekanik Ekip tarafından doldurulacak.**
> Bu KTR yazılım ekibi (Metehan, Berkant, Yasin, Hikmet, M. Emin, İrem) tarafından hazırlanmıştır. §3.1 alt başlıkları (3.1.1-3.1.5: komponent hesapları, malzemeler, üretim yöntemleri, fiziksel özellikler, platform mühendislik hesaplamaları) mekanik ekibin sorumluluğundadır.

**Yazılım için referans değerler** (mekanik ekiple koordinasyon notları):
- Aks genişliği: **0.993 m** (`teleop_bridge` diferansiyel kinematikte kullanılan)
- Tekerlek yarıçapı: **0.15 m** (odometri hesabında)
- Dönüş yarıçapı hedefi: **≤5 m** (şartname sınırı; Nav2/DWB parametreleri saha testinde doğrulanacak)
- IMU pitch eşik değeri: **15°** (`fsm_node` rampa algılama, mekanik şartname §6.10 ile uyumlu)
- Fren tipi: **24V elektromanyetik NC** (`/brake/command=True` = fren aktif/LOW, `False` = fren çöz/HIGH; güç kesilirse mekanik fail-safe)

---

### 3.2 Elektronik Tasarım (18 Puan)

> **⚡ KAPSAM DIŞI — Elektronik Ekip tarafından doldurulacak.**
> Şematikler (KiCAD), PCB tasarımı, güç dağıtımı şeması, kablajlama, EMC önlemleri, akım/sigorta hesapları, BMS konfigürasyonu elektronik ekibin sorumluluğundadır.

**Yazılım-elektronik arayüz pinleri** (`firmware/teensy/include/config.h` — Teensy 4.1 GPIO atamaları, elektronik ekip referans için):

| Sinyal | Teensy Pin | Açıklama |
|---|---|---|
| Sol motor PWM / DIR | 2 / 3 | Cytron SmartDriveDuo M1A |
| Sağ motor PWM / DIR | 4 / 5 | Cytron SmartDriveDuo M2A |
| Sol/Sağ encoder A/B | 6-9 | Quadrature, 1440 CPR |
| Fren rölesi | 10 | 24V NC, fail-safe |
| BYS heartbeat | 11 | 10 Hz, donanımsal AND kapısı |
| Lazer GPIO | 12 | Atış sinyali (1.0s HIGH) |
| Servo Pan / Tilt | 14 / 15 | Atış mekanizması |
| IMU I2C SDA/SCL | 18 / 19 | BNO085 100 Hz |
| ELRS UART RX/TX | 0 / 1 | RC alıcı, 100 ms heartbeat |

---

### 3.3 Yazılım Geliştirme, Algoritma Tasarımı ve Haberleşme (18 Puan)

#### 3.3.1 Yazılım Mimarisi

**9 ROS 2 Paketi:**

| Paket | Sorumlu | İçerik | Dil |
|---|---|---|---|
| `ika_perception` | Hikmet | yolo_detector (multi-model 17 sınıf), lane_detector (HSV+Canny+Hough), sign_reader (YOLO-based), moving_obstacle_tracker (LIDAR DBSCAN+Kalman) | Python |
| `ika_navigation` | Yasin | Nav2 launch, SLAM Toolbox config, GPS Waypoint Navigator, Speed Limit Adapter | Python + YAML |
| `ika_fsm` | Berkant | fsm_node (3 koşu modu × 14 state hiyerarşik) | Python |
| `ika_control` | M. Emin | teleop_bridge (cmd_vel → motor_cmd), watchdog | Python |
| `ika_sensor` | İrem | sensor_health (DiagnosticArray, EKF divergence), kalibrasyon scriptleri | Python |
| `ika_shooting` | Berkant + Hikmet | shooting_node (Pan/Tilt PID, 3 deneme retry) | Python |
| `ika_msgs` | Metehan | 6 custom mesaj (SystemStatus, VehicleState, MotorCommand, ShootCommand, MotorFeedback, SignDetection) | CMake |
| `ika_description` | Metehan + Yasin | URDF (xacro) + 4 STL mesh + diff_drive plugin | URDF |
| `ika_bringup` | Metehan | robot.launch.py, gazebo_full_test.launch.py, image capture | Python |

**Programlama Dilleri ve Araçlar:**
- **Python 3.10** (ROS 2 node'lar, üst seviye mantık) — geniş ekosistem (ultralytics, opencv, scikit-learn), hızlı geliştirme
- **C++** (Teensy firmware, gerçek-zamanlı PID, encoder ISR) — düşük gecikme + watchdog determinizmi
- **YAML** (Nav2/EKF/perception parametreleri) — kod değişikliği gerektirmeden runtime ayar
- **PlatformIO** (Teensy build sistemi) — multi-board destek + library management
- **Roboflow** (YOLO dataset etiketleme + augmentation) — workflow + cloud training
- **TensorRT 10.3** (Jetson Orin Nano FP16 inference) — native CUDA 12.6 runtime, PyTorch CUDA 13 uyumsuzluğunu bypass

#### 3.3.2 Otonomi Algoritma Akış Mimarisi

![3-Modelli Ensemble Mimarisi (ADR-004)](figures/fig4_ensemble_architecture.png)

*Şekil 3.6 — ADR-004 Hikmet 17-sınıflı YOLO ensemble + ADR-003 LIDAR moving_obstacle tracker (çift kayıt). 3 paralel model `cone_best.engine` (1 sınıf) + `barrier_best.engine` (1 sınıf) + `best-3.engine` (15 sınıf) → birleşik `/detections` topic. Slider sınıfı kamera secondary validation.*

![FSM Hiyerarşik Durum Makinesi](../../docs/diagrams/05_Main_System_FSM.png)

*Şekil 3.7 — Ana FSM: 3 koşu modu (MANUEL/YARI_OTONOM/TAM_OTONOM) + 14 state. `YARIS_TAMAMLANDI` terminal state (sign_11_end tetikleyici) eklendi.*

![Atış Algoritması Akış Şeması](../../docs/diagrams/06_Algo_Autonomous_Shooting.png)

*Şekil 3.8 — Otonom atış: target tespit → Pan/Tilt PID (±5 px tolerans) → 3 deneme retry → COMPLETED_K/3 veya FAILED_ALL.*

![Rampa DUR-KALK Algoritması](../../docs/diagrams/07_Algo_Ramp_StopGo.png)

*Şekil 3.9 — §6.10 dik eğim DUR-KALK akışı: IMU pitch>15° → RAMPA_MODU → 2s fren → kalk-devam.*

![Sistem Açılış Sıralaması](../../docs/diagrams/08_Sequence_Startup.png)

*Şekil 3.10 — BASLANGIC_KONTROL alt-akışı: SENSOR → MOTOR → BATTERY → CONNECTION → DONE → BEKLEME_IDLE.*

**Üst seviye veri akışı (ROS 2 topic'leri):**

```
[Sensörler] → [Algı] → [Karar (FSM)] → [Planlama (Nav2)] → [Kontrol] → [Aktüatörler]

/scan (LaserScan)        → moving_obstacle_tracker → /perception/moving_obstacle (PoseStamped)
/camera/front/image_raw  → yolo_detector (TensorRT)  → /detections (Detection2DArray)
                         → lane_detector             → /lane/pointcloud (PointCloud2)
/detections              → sign_reader               → /sign/command (String)
/imu/data + /odom + /gps → robot_localization (EKF)  → /odometry/filtered

[FSM] /sign/command + /imu pitch + /detections + /run_mode + /emergency_stop
   ↓
[FSM çıktısı] /fsm/state, /fsm/speed_limit_kmh, /shoot/trigger, /brake/command, /cmd_vel

/cmd_vel → teleop_bridge → /motor_cmd → micro-ROS → Teensy PID 100 Hz → motor PWM
```

#### 3.3.3 Parkur Etap Bazlı Algoritma Çözümleri

| Etap | Şartname | Algoritma | İlgili Sensörler |
|---|---|---|---|
| **Aşama Tabelaları** (§6.2) | 11 etap × giriş+bitiş tabelası, 60 cm Arial Black | YOLO ensemble (`sign_01..sign_11, sign_11_end`) → `/sign/command` → FSM `parkur_sign:N` veya `parkur_sign:end` (yarış sonu) | Ön kamera IMX335 |
| **Trafik Konileri** (§6.7) | Slalom, ±10 cm tolerans | YOLO `cone` sınıfı → PointCloud2 → Nav2 obstacle layer → DWB local planner kaçınma | Ön kamera + LIDAR |
| **Dik Engel** (§6.6) | 15 cm yükseklik | URDF temas modeli + IMU pitch teyit → Teensy PID full torque | IMU + encoder |
| **Taşlı/Çakıllı Yol** (§6.4) | 5 cm taş | EKF kovaryans esnekliği (slip için yumuşatılmış güven) | IMU + encoder |
| **Yan Eğim** (§6.5) | %20 | IMU roll izleme, kritik açıda hız limiti | IMU |
| **Hızlanma Parkuru** (§6.11) | 30 m sıfırdan ivme | FSM `HIZLANMA` state, `/cmd_vel` max linear (3 m/s), 10 sn timeout | Encoder odometri |
| **Su Geçişi + Yağmurlama** (§6.3) | 40 cm su + üst yağmurlama | Kamera/lidar yüksek montaj + IP korumalı muhafaza donanım sorumluluğunda; yazılım tarafında su damlası/yansıma riskine karşı manual exposure/focus, sensor_health kamera Hz izleme ve gerekirse su geçişi confidence artırımı uygulanır | Ön/arka/atış kamera + LIDAR |
| **Engebeli Arazi** (§6.9) | Tümsekler, 5 cm | EKF gevşek kovaryans + Nav2 inflation azaltma | IMU + LIDAR |
| **Dik Eğim + Atış** (§6.10) | %45 eğim, 'STOP' tabelası, A3 hedef 10 m | IMU pitch>15° → `RAMPA_MODU` (DUR-KALK 2 sn fren). Atış: `sign_stop` → dur. Atış bölgesi → YOLO `target` → `ATIS_MODU` Pan/Tilt PID + 3 deneme | IMU + ön kamera + atış kamerası |
| **Kayar Engel** (§6.8) | 1m levha, ±20 cm/s | LIDAR DBSCAN cluster + Kalman tracker (primary) + YOLO `slider` (secondary) → Nav2 dinamik obstacle layer | LIDAR + ön kamera |

#### 3.3.4 Kullanıcı Konsolu Arayüzü

> **MANUEL:** Operatör konsolu (RViz2 + custom GUI?) detayları doldurulacak.
> Mevcut: ROS 2 RViz2 + ELRS RC (manuel sürüş + acil durdurma).

#### 3.3.5 Atış Kontrol Yazılımı

- **Hedef Tespit:** YOLO `target` sınıfı (A3 beyaz/kırmızı konsantrik) — best-3.engine, 109 örnekli sınıf, 0.94+ confidence
- **Hedefe Yönlenme:** Atış kamerası (Raspberry Pi Global Shutter Camera = Sony IMX296, 1.6MP 1456×1088 @ 60 FPS, CSI bağlantı) + 16mm Telephoto CS lens (yaklaşık 18° yatay / 22° diyagonal FOV) — uzak A3 hedef için seçildi, ~10 m mesafede A3 kağıt yaklaşık 140-190 px yatay görünür. Global shutter rolling-shutter geometrik bozulmasını önler; kısa pozlama ile motion blur azaltılır → Pan/Tilt servo PID (Kp=0.003, Ki=0.0001, Kd=0.001), ±5 piksel tolerans
- **Lazer İşaretleme:** GPIO pin 12, 1.0 s HIGH atış sinyali, 10 m mesafede ≤1.5 cm nokta çapı
- **Retry Logic:** 3 deneme otomatik (`shoot_count` / `shoot_max_attempts`), her deneme timeout 8 s, sonuç durumları: `ATTEMPT_N_TRACKING`, `FIRING`, `COMPLETED_K/3`, `FAILED_ALL`
- **FSM entegrasyonu:** `target_detected` → `ATIS_MODU` → `shoot_completed=True` (shooting_node sinyal) → `SERIT_TAKIP`

#### 3.3.6 Haberleşme Mimarisi

| Bağlantı | Protokol | Frekans | Veri |
|---|---|---|---|
| Jetson ↔ Teensy | micro-ROS DDS over USB serial 460800 baud | 100 Hz (motor) + 10 Hz (sensör) | `/motor_cmd`, `/odom`, `/imu/data`, `/brake/command` |
| Sensör → Jetson | Doğrudan USB/CSI/I2C | 10-60 Hz | LaserScan, Image, NavSatFix |
| RC alıcı → Teensy | UART (ELRS) | 100 Hz heartbeat | Manuel sürüş cmd_vel + acil durdurma |
| Operatör konsol → Araç | ROS 2 DDS (FastRTPS) | event-driven | `/run_mode`, `/operator/handover_done`, `/emergency_stop` |
| BYS donanımsal AND | GPIO (Teensy pin 11 + RF heartbeat + buton) | 10 Hz | Tek tellik kontaktör tetiklemesi |

**Failsafe akışı:**
1. cmd_vel kesilirse Teensy watchdog 200 ms → PWM=0 + fren AKTİF
2. ELRS RF kaybı → BYS donanımsal AND açık → kontaktör keser → güç kesilir → fren mekanik aktif
3. Acil durdurma butonu → BYS donanımsal AND açık → aynı yol
4. EKF divergence (`pose_cov > 1.0` veya `yaw_cov > 0.5`) → `/autonomy_enable=false` → FSM otonom mod kapanır

---

## 4. Test (10 Puan)

### 4.1 Test Stratejisi

3 seviyeli test piramidi:
1. **Birim Testleri** (pytest + colcon test) — saf-Python mantık, ROS bağımsız smoke test, Teensy C++ unit test
2. **Entegrasyon Testleri** (Docker + Gazebo) — colcon build/test, ROS topic akışı, Gazebo full pipeline
3. **Sistem Testleri** (gerçek araç) — saha testi, parkur denemeleri

### 4.2 Test Sonuçları (2026-05-16 itibariyle)

#### Birim Testleri — **123/123 geçti, 0 fail, 0 error**

| Paket | Test | Durum |
|---|---|---|
| ika_perception | 19 (lane detector pipeline) | ✅ |
| ika_control | 17 (teleop bridge + watchdog) | ✅ |
| ika_fsm | 46 (state enum, FSM transitions, sign_11_end terminal) | ✅ |
| ika_sensor | 18 (DiagnosticArray, EKF divergence) | ✅ |
| ika_navigation | 9 (haversine, GPS waypoint) | ✅ |
| ika_shooting | 13 (PID, target tracking, retry) | ✅ |
| ika_msgs | 9 (msg dosya formatı) | ✅ |
| Teensy firmware | 12 (PID C++ unit test) | ✅ |

**Doğrulama ortamı:** Docker ROS 2 Humble ARM64 container (`Dockerfile` + `docker-compose.yml`).

#### Offline Smoke Test — **37/37 geçti**

`scripts/smoke_test_offline.py` (ROS 2 ortamı gerektirmez, Mac/Windows üzerinde saf-Python):
- yolo_detector multi-model parsing + CLASS_NAMES 17 sınıf
- `.engine` dosyası yoksa aynı isimli `.pt` modele fallback
- `OBSTACLE_CLASSES = {cone, barrier, slider}` ayrımı
- sign_reader 13 senaryo (sign_NN, sign_11_end, sign_stop, range out)
- FSM `parkur_sign:end → YARIS_TAMAMLANDI` + State enum (14 state)
- FSM `/detections` target/slider tetikleyicileri
- FSM `/autonomy_enable=false → ACIL_DURDURMA` güvenli duruş tetikleyicisi
- FSM BATTERY/CONNECTION startup adımları `/system_status` kaynağıyla
- Motor feedback recency ve shooting `COMPLETED_K/3` status formatı
- Config↔best-3.pt names birebir uyum

#### Inference Performans Testi — Jetson Orin Nano TensorRT FP16

| Model | Sınıf | GPU Compute | Throughput |
|---|---|---|---|
| `cone_best.engine` | 1 | 3.75 ms | **~250 FPS** |
| `barrier_best.engine` | 1 | 3.0 ms | **~250 FPS** |
| **`best-3.engine`** (kritik, 15 sınıflı) | 15 | **3.85 ms ortalama** (variance 0.6 ms) | **258.9 FPS** |

**Yarış hedefi 30 FPS → 8.6x aşıldı.** CPU mode (1.6 FPS) ile karşılaştırıldığında **162x hızlanma**.

#### YOLO Doğruluk Testleri

- **Gerçek HEIC fotoğraf testi** (`scripts/test_yolo_real_photos.py`): 30/30 tespit oranı, ortalama 0.92 confidence, kritik tetikleyiciler tutarlı (sign_stop 0.99, sign_11_end 0.96-0.98)
- **Sentetik tabela testi** (`scripts/test_yolo_sign_recognition.py`): 6-7/13 doğru tahmin (%46-53) — distribution mismatch (PIL ile çizilen tabela vs gerçek dünya foto), eğitim dağılımının dışı

#### Canlı Zincir Entegrasyon Testi — Yasin Çıktısı Bekleniyor

Bu tablo, Jetson/sim üzerinde koşulacak 60 saniyelik zincir testinden sonra doldurulacaktır. Amaç, KTR'deki entegre sistem iddiasını gerçek topic Hz, latency, TF ve VRAM ölçümleriyle desteklemektir.

| Alan | Değer | Hedef / Not |
|---|---|---|
| Test tarihi | ___ | Yasin test çıktısı |
| Commit | `___` | En az `3f478ee` veya üstü |
| Donanım | Jetson Orin Nano 8GB + Teensy 4.1 + RPLIDAR S2 | Simülasyon ise ayrıca belirtilecek |
| Süre | 60 sn | rosbag kayıt |
| Bag adı | `zincir_jetson_01` | `ros2 bag info` eklenecek |
| `/camera/front/image_raw` Hz | ___ Hz | Hedef ≥ 25 Hz |
| `/detections` Hz | ___ Hz | Hedef ≥ 20 Hz |
| `/sign/command` Hz / event | ___ | Tabela senaryosuna göre |
| `/fsm/state` Hz | ___ Hz | FSM 20 Hz loop |
| `/cmd_vel` Hz | ___ Hz | Navigation/FSM komutu |
| `/tf` / `/tf_static` | PASS / FAIL | `base_link`, kamera, LIDAR, IMU, GPS frame'leri |
| End-to-end gecikme | ___ ms | Hedef < 100 ms |
| VRAM | ___ MB / 8192 MB | Hedef < 6000 MB |
| Jetson sıcaklık | ___ °C | Thermal throttle yok |
| Sonuç | PASS / FAIL | Eksik topic/TF varsa FAIL |

Kritik topic zinciri:

```text
/camera/front/image_raw
  -> yolo_detector
  -> /detections
  -> sign_reader / FSM
  -> /sign/command + /fsm/state
  -> /cmd_vel + /brake/command + /shoot/trigger
  -> /motor_feedback + /shoot/fire_gpio + /diagnostics + /system_status
```

#### Test Takvimi (KTR sonrası planlanan)

| Test | Tahmini Tarih | Bağımlılık |
|---|---|---|
| Gazebo/Jetson canlı zincir testi | 2026-05-16/17 | Yasin `git pull` + sim/Jetson ortamı |
| Sensor tek tek bağlantı | Donanım teslimi sonrası 1. hafta | RPLIDAR, kameralar, IMU, GPS |
| Teensy firmware + manuel sürüş | Donanım + 2. hafta | Motor sürücü + ELRS |
| PID kalibrasyon (Ziegler-Nichols) | 3. hafta | Saha test alanı |
| Sensor kalibrasyonu (intrinsic + extrinsic) | 3. hafta | Kalibrasyon paneli + checkerboard |
| 11 etap < 15 dk parkur | 2026-06-25 | Tüm sistem |
| AKV video çekimi | 2026-07-15 | Tam parkur işlevsel |

### 4.3 Test Ekipmanları

- **Docker** — Mac/Windows üzerinde build/test (GPU yok, sadece kod doğrulama)
- **Gazebo Classic** — sim parkur (`simulation/gazebo/`)
- **Jetson Orin Nano** — gerçek hedef platform (TensorRT FP16 doğrulandı)
- **PlatformIO** — Teensy unit test
- **RViz2 + rqt** — runtime görselleştirme
- **rosbag2** — saha test kaydı (`*.mcap`)
- **Roboflow** — dataset eğitim/değerlendirme

---

## 5. Güvenlik ve Emniyet (10 Puan)

### 5.1 Donanımsal Güvenlik Katmanı

#### Batarya Yönetim Sistemi (BMS)
- **LiFePO4 8S 25.6V 100Ah:** Smart BMS 100A — aşırı akım, aşırı şarj, derin deşarj, sıcaklık koruması
- **LiPo 4S 14.8V 5Ah:** Hücre dengeleme + over-discharge cutoff
- Sigorta: <!-- MANUEL: değer/konum -->

#### Acil Durdurma
- **Fiziksel buton (NC, hardwired):** kontrol panelinde, kolay erişilebilir konumda; basıldığında tahrik gücünü doğrudan keser
- **ELRS RF heartbeat:** 100 ms periyot; iletişim kesilirse otomatik fren
- **Yazılımsal `/emergency_stop` topic:** FSM her döngüde kontrol eder (öncelik), `ACIL_DURDURMA` state'e zorlar

#### Bağımsız Yönetim Sistemi (BYS) — Donanımsal AND Kapısı

3 sinyal birleşir:
1. **RF heartbeat** (ELRS, 100 ms periyot)
2. **Jetson sağlık nabzı** (Teensy GPIO pin 11, 10 Hz, 50 ms HIGH / 50 ms LOW)
3. **Fiziksel acil stop butonu** (NC, hardwired)

→ Üçü de "1" değilse kontaktör açılır → motor sürücü gücü kesilir → elektromanyetik fren mekanik aktive olur.

> **Görsel:** `docs/diagrams/09_Safety_Critical_Logic.png`

#### Elektromanyetik Fren (NC, Fail-Safe)
- **24V GPIO kontrollü** — boot'ta fren AKTİF (pin LOW), sürüş için açıkça açılır (HIGH)
- Güç kesilirse fren mekanik olarak aktive olur (yay mekanizması)
- `/brake/command` Bool topic ile FSM'den anında devreye sokulur (rampa stop, atış, yarış sonu)

#### Kablo Yalıtımı ve EMC
> **MANUEL:** Tahrik bataryası (yüksek akım) ve sinyal kabloları arasında fiziksel ayrım, ekranlama, ferrit halkalar, vb.

### 5.2 Yazılımsal Güvenlik Katmanı

#### Watchdog (Teensy 200 ms)
- `/motor_cmd` 200 ms boyunca yenilenmezse → PWM=0 + fren aktif + LED uyarı
- Üst seviye `/cmd_vel` kesilirse `teleop_bridge` `/motor_cmd` yayınını durdurur; Teensy watchdog yolu devreye girer
- `firmware/teensy/src/main.cpp` control timer döngüsünde watchdog kontrolü yapılır

#### EKF Divergence Detection
- `robot_localization/ekf_node` → `/odometry/filtered` `pose.covariance`
- `pose_cov > 1.0 m²` veya `yaw_cov > 0.5 rad²` → `sensor_health` node `/autonomy_enable=false` yayınlar
- FSM otomatik olarak `BEKLEME_IDLE`'a düşer

#### Sensor Health Monitor
- `ika_sensor/sensor_health_node.py` her 1 sn DiagnosticArray yayınlar
- 7 sensör + EKF + motor_feedback + battery + overall = 11 status (LIDAR, 3 kamera, IMU, GPS, odom, EKF, motor, batarya, overall)
- frequency_hz ölçümü, min_hz altında ise sensor down işaretlenir
- `/motor_feedback` watchdog/stale kontrolü gerçek Teensy verisinden yapılır
- Batarya voltajı firmware payload'ında yoksa `battery_voltage_missing` uyarısı verilir; payload v2 için `/motor_feedback[5]` hazırdır
- `/diagnostics` topic — TEKNOFEST izleme arayüzü ile uyumlu

#### Hız Limiti (FSM-Driven Dynamic)
- TYF §4.3 madde 11 vaadi: hız tabelasından komut alınır (şu an YOLO ensemble'da yok, gelecek için altyapı korundu)
- FSM `/fsm/speed_limit_kmh` Float32 yayınlar → Nav2 `Speed Limit Adapter` consume eder

#### Otonom Mod Disable Tetikleyicileri
1. EKF divergence
2. ELRS RF kaybı (manuel mod aktif olur)
3. Acil buton
4. `/autonomy_enable=false`
5. BYS donanımsal AND kapısı

### 5.3 Yazılımsal Donanım Ayrımı (Şartname Gereği)

- **Yarış kontrol mantığı (FSM, Nav2, YOLO)** Jetson üzerinde
- **Emniyet işlevleri (BYS, fren GPIO, watchdog)** Teensy üzerinde + bağımsız donanım katmanı
- İki sistem ayrı işlemcide → bir tarafın çökmesi diğeri etkilemiyor (Jetson çökerse Teensy hala fren komutunu uygulayabilir)

---

## 6. Öğrenilmiş Dersler (5 Puan)

### 6.1 Mimari Kararların Evrimi (ADR-001..004)

YOLO sınıf listesi 4 kez revize edildi: 9 → 6 → 5 → 17. Her sapma ADR'ye bağlandı (`docs/decisions/`):
- **ADR-001** (tek model felsefesi) → ADR-004'te 3-modelli ensemble'a evrildi (Hikmet'in eğitim çıktısına uydurma)
- **ADR-002** (6 sınıf, şartname §6 sadık) → person sınıfı çıkarıldı (donanım emniyet yeterli), sonra moving_obstacle çıkarıldı
- **ADR-003** (LIDAR-only moving_obstacle) → ADR-004'te kamera redundant validation eklendi (Hikmet `slider` eğitti)
- **ADR-004** (mevcut master, 17 sınıf 3 model)

**Ders:** Şartname Şekil-1'i sadece metin extraction ile okumamak — gerçek görsel inceleme şart. `sign_11_end` (üzeri çizili 11) tabelasını fark etmemiz takım üyesinin saha bilgisi sayesinde oldu.

### 6.2 PyTorch CUDA 13 vs Jetson CUDA 12.6 Uyumsuzluğu

`pip install torch` PyPI'dan otomatik CUDA 13 sürümü indirir, JetPack 6.2 (CUDA 12.6) ile uyumsuz → PyTorch GPU başlatamaz → CPU fallback (1.6 FPS, kullanılamaz).

**Çözüm:** TensorRT runtime PyTorch CUDA bağımlılığını bypass eder. ONNX export PyTorch CPU üzerinden, sonra `trtexec --fp16` native CUDA 12.6 ile engine build → 258.9 FPS.

**Ders:** Jetson PyTorch için NVIDIA'nın özel wheel'i (`pypi.jetson-ai-lab.dev/jp6/cu126`) önceden kurulmalı, ya da TensorRT pipeline'ı doğrudan tercih edilmeli (zaten yarış için gerekli).

### 6.3 Dataset Sınıf Dengesizliği

Roboflow workspace'inde 16 sınıf var ama dağılım dengesiz:
- ✅ Yeterli (>100 örnek): sign_03 (110), sign_11_end (149), target (109)
- 🚨 Zayıf (25-50): sign_05 (25), sign_06 (26), sign_09 (34), sign_08 (36)
- 💀 Kullanımsız: slider (2), steep (0)

Sentetik testte az veri olan sınıflar baskın sınıflara (sign_02 81 örnek, sign_11_end 149 örnek) bias yapıyor → klasik **imbalanced dataset** problemi.

**Ders:** Roboflow auto-augment + class balancing checkbox ile öncelikle az olan sınıfları çoğalt, sonra saha çekim ile gerçek varyasyon ekle. ADR-003'in `slider` LIDAR-primary kararı 2 örnekli dataset gerçeğiyle haklı çıktı.

### 6.4 Test Borcu Yönetimi

Önceki commit'lerden gelen 9 test failure (FSM state count, ATIS_MODU shoot_count, watchdog clock_type vb.) Docker ortamında ortaya çıkınca tek tek düzeltildi → 123/123 yeşil.

**Ders:** CI sistemi sürekli çalışmalı (`.github/workflows/build.yml` mevcut, her PR'da). Test borcu birikirse jüri sunumunda "tüm testler geçiyor" iddiası savunulamaz.

### 6.5 Donanım-Yazılım Senkronizasyonu

Yazılım (Adım 1-3) Jetson'da 1 günde tamamlandı (ROS 2 + repo + colcon build + 37/37 smoke). Donanım (Adım 4-9) sensör teslimi beklendiği için durdu. **Yazılım+donanım hat ayrı yürütülmeliydi** — TYF planında bu söz vardı ama dataset hattı (Hikmet) yazılım hattıyla aynı zamanda olgunlaştı, donanım gecikmesi sadece test/saha tarafını etkiledi.

---

## 7. Zaman, Bütçe ve Risk Planlaması (5 Puan)

### 7.1 Zaman Çizelgesi

```
TYF Teslim ────────────────── 31 Mart 2026 ✅
KTR Teslim ────────────────── 1 Haziran 2026 (16 gün kaldı)
AKV Teslim ────────────────── 20 Temmuz 2026
TEKNOFEST Yarışma ─────────── 30 Eylül - 4 Ekim 2026 (Şanlıurfa)
```

**Detaylı sprint planı** (`docs/EKIP_PLANI_2026-04-23.md`):

| Sprint | Tarih | Hedef | Durum |
|---|---|---|---|
| A — Yazılım Çatısı | 24 Nis-1 May | ROS 2 paketleri, Nav2/SLAM/EKF/FSM iskelet | ✅ |
| B — Algı Olgunlaştırma | 1-15 May | YOLO ensemble + LIDAR tracker + sign_reader | ✅ |
| C — Donanım Bütünleme | 15-25 May | Sensör bağlantı + Teensy + manuel sürüş | ⏸️ Donanım bekleniyor |
| D — Saha Test | 25 May-1 Haz | 11 etap parkur < 15 dk + AKV ön çekim | ⏸️ |
| E — KTR Yazımı | 25 May-1 Haz | KTR final teslim | ⏳ Şu an |

### 7.2 Bütçe Planlaması

> **MANUEL:** TYF'deki ön bütçe ile KTR mevcut bütçenin karşılaştırması (mekanik/elektronik ekipler doldurulacak).
> Mevcut donanım BOM detayı: `dökümanlar/İka_Donanim_BOM.xlsx` <!-- MANUEL: gerçek dosya adı -->

**Yazılım tarafı bütçesi:**
- ROS 2 Humble + Nav2 + SLAM Toolbox: $0 (açık kaynak)
- Roboflow eğitim: $0 (free tier 10K görüntü) veya $20/ay (yarışma süresi)
- TensorRT 10.3, CUDA 12.6: $0 (Jetson JetPack içinde)
- Docker Desktop: $0 (kişisel kullanım)
- GitHub: $0 (private repo, takım hesabı)

### 7.3 Risk Planlaması

**Yazılım Riskleri (KTR §11 detay):**

| Risk | Olasılık | Etki | Önlem |
|---|---|---|---|
| Sensor arızası | Orta | Yüksek | EKF 2/3 sensörle çalışır + sensor_health uyarı |
| GPS RTK kaybı | Düşük | Orta | SLAM + encoder fallback (EKF kovaryans threshold) |
| YOLO false positive | Orta | Orta | Per-class uzman model (cone, barrier ayrı) + confidence threshold |
| 3-model ensemble FPS | Orta | Düşük (zaten 258 FPS) | TensorRT INT8 fallback hazır (FP16 yeterli oldu) |
| **Roboflow dataset sınıf dengesizliği** | **Yüksek** | Orta | Auto-augment + class balancing + saha çekim |
| `sign_NN_end` 10 sınıf eksik | Orta | Düşük | Etap girişleri zaten algılanıyor, "önceki etap bittiği" çıkarımı yapılır |
| `slider` 2 örnek (kullanılamaz) | Yüksek | Düşük | LIDAR primary, kamera secondary — ADR-003 haklı çıkardı |
| micro-ROS bağlantı kopması | Orta | Yüksek | Teensy local fallback PWM=0 + fren |
| BYS RF kaybı | Düşük | Çok yüksek | Donanımsal AND → otomatik güç kesme |
| Su geçişi + yağmurlama (§6.3, 40 cm + üst sprey) kamera/sensör algısını bozması | Yüksek | Yüksek | Ön/arka/atış kameraları şeffaf akrilik pencereli IP65 muhafaza (5-10° aşağı eğimli pencere + üst yağmur siperliği), USB konnektörler kutu içinde + kablo rakoru + drip loop, pencereye hidrofobik kaplama (Rain-X benzeri), kutu içine silica gel (buğu önleme), atış kamerası için ek PTC heater opsiyonu (buğu = hedef kaybı), saha öncesi hortum/sprey testi, manual exposure/focus kalibrasyonu, su geçişinde YOLO confidence 0.5→0.65 (yansıma false positive azaltır); §7.3 ve §7.7 gereği elektronik kompartıman + bağlantılar sızdırmaz |

**Mekanik/Elektronik Riskleri:** <!-- MANUEL: ekipler doldurulacak -->

---

## 8. Kaynakça (5 Puan)

### Kullanılan Yazılım Çerçeveleri

1. **ROS 2 Humble** — Open Robotics Foundation. https://docs.ros.org/en/humble/ (erişim 2026-05-06)
2. **Nav2** — Macenski, S., et al. (2020). "The Marathon 2: A Navigation System". *IROS 2020*. https://navigation.ros.org/
3. **SLAM Toolbox** — Macenski, S., & Jambrecic, I. (2021). "SLAM Toolbox: SLAM for the dynamic world". *Journal of Open Source Software*, 6(61), 2783. https://github.com/SteveMacenski/slam_toolbox
4. **robot_localization** — Moore, T., & Stouch, D. (2014). "A Generalized Extended Kalman Filter Implementation for the Robot Operating System". *IAS-13*. https://docs.ros.org/en/humble/p/robot_localization/
5. **YOLOv8 (Ultralytics)** — Jocher, G., et al. (2023). https://docs.ultralytics.com/
6. **TensorRT** — NVIDIA Corporation. *TensorRT Developer Guide*, v10.3. https://docs.nvidia.com/deeplearning/tensorrt/
7. **micro-ROS** — eProsima + Bosch + IndraStretch. https://micro.ros.org/
8. **OpenCV** — Bradski, G. (2000). "The OpenCV Library". *Dr. Dobb's Journal*. https://opencv.org/

### Algoritma Referansları

9. **DBSCAN** — Ester, M., Kriegel, H.-P., Sander, J., & Xu, X. (1996). "A density-based algorithm for discovering clusters". *KDD-96*.
10. **Kalman Filter (EKF)** — Welch, G., & Bishop, G. (2006). "An Introduction to the Kalman Filter". UNC Chapel Hill Technical Report TR 95-041.
11. **DWB Local Planner** — Lu, D. V., Hershberger, D., & Smart, W. D. (2014). "Layered costmaps for context-sensitive navigation". *IROS 2014*.

### Yarışma Şartnamesi ve TEKNOFEST Kaynakları

12. **TEKNOFEST 2026 İnsansız Kara Aracı Yarışması Şartnamesi** (Türkçe), TEKNOFEST. `dökümanlar/2026_İnsansız_Kara_Aracı_Türkçe_Şartname.pdf`
13. **TEKNOFEST KTR Şablonu** (DOCX). `dökümanlar/TEKNOFEST_2026_İKA_KTR_ŞABLONU_xi1fe.docx`

### Donanım Veri Sayfaları

14. **Jetson Orin Nano** — NVIDIA. https://developer.nvidia.com/embedded/jetson-orin-nano-developer-kit
15. **Teensy 4.1** — PJRC. https://www.pjrc.com/store/teensy41.html
16. **RPLIDAR S2** — Slamtec. https://www.slamtec.ai/product/slamtec-rplidar-s2/
17. **BNO085 IMU** — Bosch Sensortec / Hillcrest Labs. https://www.ceva-dsp.com/product/bno085/
18. **u-blox ZED-F9P** — u-blox AG. https://www.u-blox.com/en/product/zed-f9p-module

### Mimari Karar Kayıtları (İç Dökümanlar)

19. `docs/decisions/ADR-001-single-yolo-model.md` — Tek model kararı (artık ensemble'a evrildi)
20. `docs/decisions/ADR-002-spec-driven-class-list.md` — 9→6 sınıf şartname sadık (superseded)
21. `docs/decisions/ADR-003-moving-obstacle-lidar-only.md` — LIDAR primary kararı (revised)
22. `docs/decisions/ADR-004-hikmet-ensemble.md` — **Mevcut master karar**: 17 sınıf 3-model ensemble + per-stage tabela + slider çift kayıt + YARIS_TAMAMLANDI

---

## 🎯 Yazılım Ekibi Kapsamı — Bu KTR'de Hazırladıklarımız

| Bölüm | Durum |
|---|---|
| **§1 Takım** — Yazılım ekibi 6 kişi tam, takım bilgileri MANUEL | ✅ |
| **§2 Mevcut Durum Kıyaslaması** — Yazılım sapmaları (TYF→KTR) gerekçeli | ✅ |
| **§3.1 Mekanik** | 🛠️ Mekanik ekibe |
| **§3.2 Elektronik** | ⚡ Elektronik ekibe |
| **§3.3 Yazılım/Algoritma/Haberleşme** — 9 paket, 11 etap algoritma, atış PID, micro-ROS, failsafe akışı | ✅ TAM |
| **§4 Test** — 123/123 birim test, 37/37 smoke, 258.9 FPS, 30/30 HEIC, canlı zincir iskeleti | ✅ TAM / zincir çıktısı bekliyor |
| **§5 Güvenlik** — Yazılımsal katman (watchdog, EKF divergence, sensor health, otonom disable). Donanımsal kısım kısa referansla anılmış | ✅ |
| **§6 Öğrenilmiş Dersler** — ADR evrimi, PyTorch CUDA, dataset, test borcu | ✅ |
| **§7 Zaman/Bütçe/Risk** — Yazılım sprint takvimi + risk tablosu. Bütçe MANUEL | ✅ Yazılım kısmı |
| **§8 Kaynakça** — 22 referans (akademik + iç ADR) | ✅ |

🤖 _Resmi TEKNOFEST KTR şablonu (`dökümanlar/TEKNOFEST_2026_İKA_KTR_ŞABLONU_xi1fe.docx`) yapısına uyumlu hazırlandı; canlı zincir ölçümleri geldiğinde §4 test kanıtları sayısal olarak tamamlanacak (2026-05-16)._
