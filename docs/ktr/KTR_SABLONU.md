# IKA 2026 - Kritik Tasarim Raporu (KTR)
## Teslim Tarihi: 1 Haziran 2026

---

## 1. TAKIM BILGILERI
- Takim Adi:
- Universite:
- Takim Lideri:
- Yazilim Ekibi: Metehan (lider), M.Emin, Hikmet, Yasin, Berkant, Irem
- Elektronik Ekibi:
- Mekanik Ekibi:

## 2. SISTEM MIMARISI

### 2.1 Genel Blok Diyagrami
> Diyagramlar/01_System_Context.png eklenecek

### 2.2 Donanim Mimarisi
| Bilesen | Model | Gorev |
|---------|-------|-------|
| Ana Bilgisayar | Jetson Orin Nano 8GB | ROS 2, YOLOv8, Nav2, SLAM |
| Mikrodenetleyici | Teensy 4.1 | PID motor kontrol, encoder, fren |
| Lidar | RPLIDAR S2 | SLAM, engel algilama (18m) |
| On Kamera | IMX335 | YOLOv8 nesne algilama |
| Nisan Kamerasi | Global Shutter | Atis hedef takibi |
| IMU | BNO085 | Egim/yon olcumu (100 Hz) |
| GPS | ZED-F9P | RTK konumlama (cm hassasiyet) |
| Motor Surucu | (belirtilecek) | DC motor kontrolu |

### 2.3 Yazilim Mimarisi
> Diyagramlar/02_Container_Architecture.png eklenecek

#### ROS 2 Paketleri
| Paket | Gorev | Programlama Dili |
|-------|-------|-----------------|
| ika_perception | YOLOv8 + serit + OCR | Python |
| ika_navigation | Nav2 + SLAM | Python/Config |
| ika_fsm | Durum makinesi | Python |
| ika_control | Motor kontrol koprusu | Python |
| ika_sensor | Sensor suruculer + EKF | Python/Config |
| ika_shooting | Atis sistemi | Python |
| ika_msgs | Custom mesajlar | CMake/msg |
| ika_bringup | Launch dosyalari | Python |

## 3. OTONOM NAVIGASYON

### 3.1 SLAM (Esanli Konumlama ve Haritalama)
- Algoritma: SLAM Toolbox (online_async)
- Sensor: RPLIDAR S2
- Grid cozunurluk: 5 cm
- Loop closure: aktif

### 3.2 Nav2 Yol Planlama
- Global Planner: NavFn (A* algoritmasi)
- Local Planner: DWB (Dynamic Window Behavior)
- Costmap katmanlari:
  - Static (SLAM haritasi)
  - Obstacle (Lidar)
  - YOLOv8 obstacle (PointCloud2)
  - Lane (serit sanal duvari)
  - Inflation

### 3.3 Sensor Fuzyon (EKF)
- Kaynaklar: Encoder odometri + BNO085 IMU + ZED-F9P GPS
- Algoritma: Extended Kalman Filter (robot_localization)
- Cikti: /odometry/filtered

## 4. BILGISAYAR GORUSU

### 4.1 YOLOv8 Nesne Algilama
- Model: YOLOv8n (nano)
- Siniflar (4 - sartname bazli): cone, target, parkur_sign, stop_marking
- NOT: moving_obstacle (kayar engel) LIDAR + Nav2 ile algilanir
- Inference: TensorRT INT8
- Hedef: >30 FPS, mAP50 >85%
- Dataset: FSOCO + Roboflow + custom

### 4.2 Serit Algilama
- Pipeline: HSV → Canny → Hough Lines → PointCloud2
- Nav2 costmap'e "sanal duvar" olarak eklenir

### 4.3 Tabela Okuma
- Parkur asama tabelasi: kirmizi daire + numara tanima (sartname 6.2)
- Rampa stop isareti: stop yazisi tespiti (sartname 6.10)

## 5. DURUM MAKINESI (FSM)

### 5.1 State Diyagrami
> Diyagramlar/05_Main_System_FSM.png eklenecek

### 5.2 State'ler ve Gecisler
| State | Tetikleyici | Cikis Durumu |
|-------|------------|--------------|
| BASLANGIC_KONTROL | sensor_ok | BEKLEME_IDLE |
| BEKLEME_IDLE | start_auto komutu | SERIT_TAKIP |
| SERIT_TAKIP | pitch > 15° | RAMPA_MODU |
| SERIT_TAKIP | tabela tespit | TABELA_OKUMA |
| RAMPA_MODU | pitch < 7.5° | SERIT_TAKIP |
| ATIS_MODU | 3 atis tamamlandi | SERIT_TAKIP |
| ACIL_DURDURMA | emergency button | (kalici) |

## 6. MOTOR KONTROL

### 6.1 PID Kontrolcu
- Platform: Teensy 4.1 (600 MHz ARM Cortex-M7)
- Frekans: 100 Hz
- Baslangic: Kp=0.8, Ki=0.1, Kd=0.05
- Encoder: Manyetik, 1440 CPR

### 6.2 Diferansiyel Kinematik
- Aks genisligi: 0.993 m
- Tekerlek yaricapi: 0.15 m
- v_left = vx - (wz * L/2)
- v_right = vx + (wz * L/2)

### 6.3 Guvenlik
- Watchdog: 200 ms timeout
- Elektromanyetik fren: 24V GPIO
- RF heartbeat: ELRS 100 ms

## 7. ATIS SISTEMI
- Kamera: Global Shutter
- Hedef: A3 beyaz kagit (10m mesafe)
- Kontrol: Pan/tilt servo PID
- Deneme: 3 atis hakki

## 8. SIMULASYON
- Ortam: Gazebo 11
- 11 etapli parkur modeli
- Fizik: gercekci surtunum, egim, su
- Arac: URDF (xacro) + diff_drive plugin

## 9. TEST SONUCLARI

### 9.1 Simulasyon Testleri
| Test | Sonuc | Tarih |
|------|-------|-------|
| Gazebo tam parkur | (doldurulacak) | |
| YOLOv8 FPS | (doldurulacak) | |
| SLAM loop closure | (doldurulacak) | |

### 9.2 Saha Testleri
| Test | Sonuc | Tarih |
|------|-------|-------|
| Duz zemin otonom | (doldurulacak) | |
| Koni slalomu | (doldurulacak) | |
| Rampa DUR-KALK | (doldurulacak) | |

## 10. RISK ANALIZI

| Risk | Olasilik | Etki | Onlem |
|------|----------|------|-------|
| Sensor arizasi | Orta | Yuksek | EKF 2/3 sensor ile calisir |
| GPS sinyal kaybi | Dusuk | Orta | SLAM + encoder fallback |
| YOLOv8 false positive | Orta | Orta | Confidence threshold + NMS |
| Motor asiri isinma | Dusuk | Yuksek | Sicaklik izleme + current limit |
| Yazilim crash | Dusuk | Yuksek | Watchdog + systemd restart |

## 11. ZAMAN CİZELGESI
(Gannt chart veya tablo)

## 12. REFERANSLAR
- ROS 2 Humble: https://docs.ros.org/en/humble/
- Nav2: https://navigation.ros.org/
- YOLOv8: https://docs.ultralytics.com/
- SLAM Toolbox: https://github.com/SteveMacenski/slam_toolbox
