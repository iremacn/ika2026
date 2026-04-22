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

### 4.1 YOLOv8
- **YOLOv8n**, TensorRT INT8 export
- **4 sınıf** (şartname bazlı): cone, target, parkur_sign, stop_marking
- **NOT**: `moving_obstacle` (kayar engel) LIDAR + Nav2 fusion ile algılanır — YOLO'dan çıkarıldı
- Hedef: **mAP50 > 85 %**, **inference < 33 ms (>30 FPS)**
- Çıktı: `/perception/obstacle_cloud` (PointCloud2) → Nav2 costmap

### 4.2 Lane Detection
- HSV beyaz/sarı maske → **Canny 75-150** → HoughLinesP → merkez şerit + sanal duvar PointCloud2
- Nav2 costmap'e semi-statik katman

### 4.3 Sign Reader (OCR)
- YOLO tabela tespiti → ROI crop → EasyOCR (GPU) veya Tesseract (CPU fallback)
- **Komut tipleri**: `parkur_sign:N` (etap numarası), `stop` (rampa DUR), `speed_limit:K` (PID max_velocity güncelleme)
- 3 saniye cooldown (aynı tabelayı tekrar okumamak için)

---

## 5. DURUM MAKİNESİ (FSM) — 3 KOŞU MODU

### 5.1 Top-level State'ler
```
BASLANGIC_KONTROL → BEKLEME_IDLE → ┬→ MANUEL_MOD     (1. Koşu)
                                    ├→ YARI_OTONOM   (2. Koşu, atışta operatör handover)
                                    └→ TAM_OTONOM    (3. Koşu, alt FSM)
                       ↓
                  ACIL_DURDURMA (her yerden)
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
| `/sign/command` (parkur_sign/stop/speed_limit) | TABELA_OKUMA |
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

### 10.1 Birim Testleri
| Paket | Test Sayısı | Durum |
|-------|-------------|-------|
| ika_perception | 17 (lane detector pipeline) | ✅ geçiyor |
| ika_control | 4 (teleop bridge) | ✅ geçiyor |
| ika_fsm | _____ (test_fsm.py) | _____ |
| ika_sensor | _____ (test_sensor_health.py) | _____ |
| ika_navigation | 10 (haversine, delta, tolerans) | ✅ geçiyor |
| ika_shooting | 13 (PID, target, retry) | ✅ geçiyor |
| ika_msgs | 7 (msg dosya formatı) | ✅ geçiyor |
| Teensy firmware | 12 (PID C++) | ✅ geçiyor |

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
| YOLOv8 false positive | Orta | Orta | Conf threshold + 4-sınıf sadeleştirme |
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
- **FSM 3 koşu modu** (MANUEL/YARI_OTONOM/TAM_OTONOM hiyerarşik)
- **BASLANGIC_KONTROL alt akış** (sensor/motor/battery/connection ardışık)
- **Shooting retry** (3 deneme + attempt timeout + COMPLETED/FAILED_ALL status)
- **OCR speed_limit** komutu (PID max_velocity dinamik güncelleme)
- **EKF divergence detection** → otonom mod auto-disable
- **GPS Waypoint Navigator** node (Nav2 action client)
- **3 kamera launch** (USB front + 2 CSI: aim + rear)
- **Teensy /brake/command subscribe** + **BYS heartbeat 10 Hz GPIO**
- **systemd autostart** (jetson boot)
- **HEIC → JPG dataset prep script**

---

## 14. REFERANSLAR

- ROS 2 Humble: https://docs.ros.org/en/humble/
- Nav2: https://navigation.ros.org/
- YOLOv8: https://docs.ultralytics.com/
- SLAM Toolbox: https://github.com/SteveMacenski/slam_toolbox
- robot_localization: https://docs.ros.org/en/humble/p/robot_localization/
- micro-ROS: https://micro.ros.org/
- TEKNOFEST 2026 İKA Şartname (PDF): `dökümanlar/2026_İnsansız_Kara_Aracı_Türkçe_Şartname.pdf`
