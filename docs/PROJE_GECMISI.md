# İKA 2026 — Proje Geçmişi (Sıfırdan Bugüne)

> **Güncellik notu (19 Haziran 2026):** Bu belge ağırlıkla KTR öncesi
> tarihsel anlık görüntüleri içerir. KTR teslim edilmiştir; sonuç tarihi
> takımın güncel bilgisine göre 29 Haziran'dır. Güncel teknik gerçek ve AKV
> yol haritası için `PROJE_BUTUNCUL_DENETIM_2026-06-19.md` kullanılır. Eski
> “üç yarış koşusu” ifadeleri, yazılımın ek yarı otonom geliştirme modunu da
> sayan eski tasarımı anlatır; güncel final formatı iki koşudur.

**Doküman tarihi:** 2026-05-13
**Branch:** `main` (commit `0ae67d2` itibariyle)
**Yazılım ekibi:** Metehan, Berkant, Yasin, Hikmet, M. Emin, İrem

---

## 📑 İçindekiler

1. [Proje Bilgisi ve Hedefler](#1-proje-bilgisi-ve-hedefler)
2. [Yarışma Şartnamesi Özeti](#2-yarışma-şartnamesi-özeti)
3. [Donanım Mimarisi](#3-donanım-mimarisi)
4. [Yazılım Mimarisi](#4-yazılım-mimarisi)
5. [Kronolojik Geliştirme Tarihi](#5-kronolojik-geliştirme-tarihi)
6. [Mimari Karar Kayıtları (ADR'ler)](#6-mimari-karar-kayıtları-adrler)
7. [Dataset ve YOLO Eğitim Hikayesi](#7-dataset-ve-yolo-eğitim-hikayesi)
8. [Test Stratejisi ve Sonuçlar](#8-test-stratejisi-ve-sonuçlar)
9. [KTR Hazırlık Süreci](#9-ktr-hazırlık-süreci)
10. [Donanım Entegrasyonu (2026-05-09 → 2026-05-13)](#10-donanım-entegrasyonu-2026-05-09--2026-05-13)
11. [Bilinen Sorunlar ve Çözümler](#11-bilinen-sorunlar-ve-çözümler)
12. [Şu Anki Durum](#12-şu-anki-durum)
13. [Kalan Görevler](#13-kalan-görevler)
14. [Önemli Belgeler ve Bağlantılar](#14-önemli-belgeler-ve-bağlantılar)

---

## 1. Proje Bilgisi ve Hedefler

**TEKNOFEST 2026 İnsansız Kara Aracı (İKA) Yarışması.**

Bir araç tasarlanıp üretilecek ki **otonom olarak 11 etaplı parkuru 15 dakikadan kısa sürede** geçsin. Etaplarda: trafik konileri slalomu, rampa DUR-KALK, yan eğim %20, dik eğim %45, su geçişi 40 cm, taşlı/çakıllı yol, kayar engel, hızlanma parkuru ve atış hedefi vurma.

### Kritik Tarihler

| Teslim | Tarih | Durum (2026-05-13) |
|---|---|---|
| **TYF** (Teknik Yeterlik Formu) | 31 Mart 2026 | ✅ Teslim edildi |
| **KTR** (Kritik Tasarım Raporu) | 1 Haziran 2026 | ⏳ 19 gün — yazılım kısmı %100, mekanik+elektronik bekliyor |
| **AKV** (Araç Kanıt Videosu) | 20 Temmuz 2026 | ⏳ 68 gün — donanım+saha test gerekli |
| **TEKNOFEST Yarışma** | 30 Eylül - 4 Ekim 2026 | ⏳ 140 gün (Şanlıurfa) |

### Yazılım Ekibi (6 kişi)

| İsim | Rol | Sorumluluk |
|---|---|---|
| **Metehan Ulusoy** | Yazılım Lideri / Sistem Entegrasyonu | ROS 2 + CI/CD altyapısı, ika_msgs, Docker, FSM çatısı, KTR/TYF doküman, takım koordinasyonu |
| **Berkant** | FSM + Atış + Parkur Mantığı | ika_fsm hiyerarşik 14 state, ika_shooting Pan/Tilt PID, parkur etap algoritmaları |
| **Yasin** | Navigation + Sim + Jetson | ika_navigation Nav2 + SLAM, GPS Waypoint Navigator, Gazebo URDF/SDF, Jetson kurulumu |
| **Hikmet** | Görüntü İşleme + AI | ika_perception YOLOv8 ensemble (17 sınıf), Roboflow dataset, lane detection, TensorRT |
| **M. Emin** | Gömülü Sistem + Motor Kontrol | Teensy 4.1 firmware (PlatformIO + C++), 100 Hz PID, encoder, watchdog |
| **İrem Acan** | Sensor Füzyon + Kalibrasyon | ika_sensor robot_localization EKF, sensor health monitor, kalibrasyon scriptleri |

---

## 2. Yarışma Şartnamesi Özeti

### Parkur (11 Etap)

| Etap | Görev | Şartname §| Tetik |
|---|---|---|---|
| 1-11 | Aşama tabelaları (60 cm Arial Black) | §6.2 | YOLO `sign_NN` |
| **5** | Trafik konileri slalom | §6.7 | YOLO `cone` + Nav2 |
| **6** | Kayar engel (1m, ±20 cm/s) | §6.8 | LIDAR DBSCAN+Kalman |
| **8** | Dik eğim + 'STOP' tabela + atış | §6.10 | IMU pitch>15° |
| **9** | Atış hedefi (A3 boyut, 10 m) | §6.9 | YOLO `target` + Pan/Tilt PID |
| **11** | Hızlanma parkuru (30 m) | §6.11 | FSM `HIZLANMA` state |

### Süre Limiti: 15 Dakika

- 15 dakika içinde tamamlanamazsa "Koşu Tamamlanma Süresi" puanı alınmaz
- Her koşu için lazer işaretleyici ile 1 atış zorunlu (10 m, ≤1.5 cm nokta çapı)

### 3 Koşu Modu

| Mod | Açıklama |
|---|---|
| 1. Koşu MANUEL | Operatör ELRS RC ile sürer |
| 2. Koşu YARI_OTONOM | Otonom seyir + atışta operatöre devir (handover) |
| 3. Koşu TAM_OTONOM | Tam otonom — 11 etap parkur |

---

## 3. Donanım Mimarisi

### İki Katmanlı Tasarım

```
[Üst Katman — Jetson Orin Nano 8GB]
   - Ubuntu 22.04 + JetPack 6.2 + CUDA 12.6 + TensorRT 10.3
   - ROS 2 Humble (Docker + native)
   - YOLOv8 ensemble (TensorRT FP16, 258.9 FPS)
   - Nav2 + SLAM Toolbox + EKF (robot_localization)
   - FSM (14 state, 3 koşu modu)

       ↕ USB-C Serial 460800 baud (micro-ROS DDS)

[Alt Katman — Teensy 4.1, 600 MHz ARM Cortex-M7]
   - C++/PlatformIO firmware
   - 100 Hz PID motor kontrol
   - Encoder ISR (1440 CPR quadrature)
   - Watchdog 200 ms (cmd_vel kesilirse fren)
   - BYS heartbeat 10 Hz
   - Lazer GPIO + Pan/Tilt servo
```

### Sensör Envanteri (BOM)

| Bileşen | Model | Bağlantı | Frekans | Durum (2026-05-13) |
|---|---|---|---|---|
| Ana Bilgisayar | Jetson Orin Nano 8GB | — | — | ✅ Çalışıyor |
| MCU | Teensy 4.1 (MIMXRT1062) | USB-C → Jetson | 100 Hz | ✅ Firmware aktif |
| LIDAR | RPLIDAR S2 (18m) | USB CP210x | 10 Hz | ✅ /scan akıyor |
| Ön Kamera | IMX335 (USB) | USB-A → Jetson | 30 FPS | ❌ Bekleniyor |
| Atış Kamerası | RPi Global Shutter Camera (IMX296, 1.6MP 1456×1088) + 16mm Telephoto CS lens | CSI → Jetson | 60 FPS | ✅ Atölyede |
| Arka Kamera | Arducam IMX477 HQ + 6mm CS (CSI) | CSI → Jetson | 30 FPS | ❌ Bekleniyor |
| IMU | BNO085 (9-DOF) | I2C → Teensy | 100 Hz | ❌ Bekleniyor |
| GPS | u-blox ZED-F9P (RTK) | USB → Jetson | 10 Hz | ❌ Bekleniyor |
| Encoder | Manyetik quadrature 1440 CPR | GPIO → Teensy | event-driven | ❌ Bekleniyor |
| Motor Sürücü | 2× Cytron SmartDriveDuo-60 | PWM/DIR → Teensy | — | ❌ Bekleniyor |
| Motor | 4× DC 24V/250W | Cytron M1A/M2A | — | ❌ Bekleniyor |
| Fren | 24V Elektromanyetik (NC) | GPIO pin 10 → Teensy | event-driven | ❌ Bekleniyor |
| RC Alıcı | ELRS + Radio Master TX16S Mark II | UART → Teensy | 100 Hz | ❌ Bekleniyor |
| Tahrik Bataryası | LiFePO4 8S 25.6V 100Ah + Smart BMS 100A | — | — | ❌ Bekleniyor |
| Kontrol Bataryası | LiPo 4S 14.8V 5000mAh | — | — | ❌ Bekleniyor |
| Wi-Fi (operatör) | Ubiquiti Loco M5 (5GHz, 10 km) | — | 150 Mbps | ❌ Bekleniyor |

### Pin Atamaları (Teensy 4.1)

| Sinyal | Pin | Açıklama |
|---|---|---|
| Sol motor PWM/DIR | 2 / 3 | Cytron M1A |
| Sağ motor PWM/DIR | 4 / 5 | Cytron M2A |
| Sol/Sağ encoder A/B | 6-9 | Quadrature, 1440 CPR |
| Fren rölesi | 10 | 24V NC, fail-safe |
| BYS heartbeat | 11 | 10 Hz, donanımsal AND kapısı |
| Lazer GPIO | 12 | Atış sinyali (1.0 s HIGH) |
| Servo Pan/Tilt | 14 / 15 | Atış mekanizması |
| IMU I2C SDA/SCL | 18 / 19 | BNO085 100 Hz |
| ELRS UART RX/TX | 0 / 1 | RC alıcı, 100 ms heartbeat |

---

## 4. Yazılım Mimarisi

### 9 ROS 2 Paketi (Monorepo)

| Paket | Sahip | İçerik | Dil |
|---|---|---|---|
| `ika_perception` | Hikmet | yolo_detector (multi-model 17 sınıf), lane_detector, sign_reader, moving_obstacle_tracker, mock_perception | Python |
| `ika_navigation` | Yasin | Nav2 launch + SLAM Toolbox config + GPS Waypoint Navigator + Speed Limit Adapter | Python + YAML |
| `ika_fsm` | Berkant | fsm_node — 14 state hiyerarşik (3 koşu modu) | Python |
| `ika_control` | M. Emin | teleop_bridge (cmd_vel → motor_cmd) + watchdog | Python |
| `ika_sensor` | İrem | sensor_health (DiagnosticArray, EKF divergence) + kalibrasyon | Python |
| `ika_shooting` | Berkant + Hikmet | shooting_node (Pan/Tilt PID + 3 deneme retry) | Python |
| `ika_msgs` | Metehan | 6 custom mesaj (SystemStatus, VehicleState, MotorCommand, ShootCommand, MotorFeedback, SignDetection) | CMake |
| `ika_description` | Metehan + Yasin | URDF (xacro) + STL meshes | URDF |
| `ika_bringup` | Metehan | robot.launch.py, gazebo_full_test.launch.py | Python |

### FSM (14 State Hiyerarşik)

```
Top-Level:
├── BASLANGIC_KONTROL (sensor/motor/battery/connection check)
├── BEKLEME_IDLE (mod seçimi bekleme)
├── MANUEL_MOD (1. koşu — ELRS)
├── YARI_OTONOM (2. koşu)
│   └── HANDOVER_OPERATOR (atış için operatör devri)
├── TAM_OTONOM (3. koşu)
│   ├── SERIT_TAKIP
│   ├── ENGEL_ALGILAMA
│   ├── TABELA_OKUMA
│   ├── RAMPA_MODU (DUR-KALK)
│   ├── ATIS_MODU
│   └── HIZLANMA
├── ACIL_DURDURMA (her yerden, fren kilitli)
└── YARIS_TAMAMLANDI (sign_11_end → terminal, fren kilitli)
```

### Topic Akışı (Yüksek Seviye)

```
[SENSÖRLER] → [ALGI] → [KARAR (FSM)] → [PLANLAMA (Nav2)] → [KONTROL] → [AKTÜATÖR]

/scan (RPLIDAR)        → moving_obstacle_tracker → /perception/moving_obstacle
/camera/front/image    → yolo_detector (TensorRT) → /detections (Detection2DArray)
                       → lane_detector             → /perception/lane_cloud
/imu/data + /odom + /gps → robot_localization EKF → /odometry/filtered

[FSM] /detections + /sign/command + /imu pitch + /run_mode + /emergency_stop
   ↓
[FSM çıktısı] /fsm/state, /fsm/speed_limit_kmh, /shoot/trigger, /brake/command, /cmd_vel

/cmd_vel → teleop_bridge → /motor_cmd → micro-ROS → Teensy PID 100 Hz → motor PWM
```

---

## 5. Kronolojik Geliştirme Tarihi

### Faz 0 — Temel Altyapı (Mart-Nisan 2026)

```
0725658  [github] CODEOWNERS + PR template + ISSUE template
4a3327f  [faz0] Tüm Faz 0 altyapısı: sensörler, firmware, CI/CD, Docker, kontrol
f2fb5af  [faz0] Tüm Faz 0 altyapısı (#31)
```

**Çıktılar:**
- 9 ROS 2 paketi iskeleti
- GitHub workflows (build.yml — flake8 + colcon build)
- CODEOWNERS (her ekip üyesi paket sahibi)
- Docker konteynır altyapısı
- İlk Teensy firmware (PID + encoder + watchdog)

### Faz 1 — Modül Geliştirme

```
f74b37b  [faz1] Tüm Faz 1 modülleri: perception, navigation, FSM, shooting
8569e0c  [Faz 1] (#32) — review sonrası squash merge
```

**Çıktılar:**
- ika_perception: YOLOv8n + lane_detector + sign_reader (OCR-based, ilk versiyon)
- ika_navigation: Nav2 + SLAM Toolbox config
- ika_fsm: İlk FSM iskeleti (10 state)
- ika_shooting: Pan/Tilt PID kontrolü

### Faz 2 — Tam Entegrasyon

```
d4b86bc  [faz2] Tam entegrasyon: robot.launch.py + gazebo_full_test.launch.py
9f75f2a  [faz2] (#33)
```

**Çıktılar:**
- robot.launch.py — gerçek araç tam bringup
- gazebo_full_test.launch.py — sim parkur testi
- 9 ROS 2 paketi koordineli launch

### Ek Araçlar (Mart-Nisan)

```
947b0a0  [extra] Araçlar, konfigürasyon, dokümantasyon, test altyapısı
9e93f0b  [test+tools] Unit testler, dataset script, kalibrasyon araci
d8c0695  [Extra] (#34)
fa81deb  [test] Teensy PID C++ unit test (12 test, framework-free)
74c5ec8  [tools] Lidar-kamera kalibrasyon, inference benchmark, PID tuning
4758331  [models] GitHub Releases model yönetim altyapısı
```

**Çıktılar:**
- Teensy PID 12 unit test (PlatformIO)
- Kalibrasyon scriptleri (lidar-kamera extrinsic)
- Inference benchmark scripti
- GitHub Releases model yönetimi

### CI/CD Düzeltme

```
e7196b0, c4d10c5, e475454, a3c742f, ec02ea9, f561fef
```

**Çıktılar:**
- flake8 lint hataları temizlik
- workflow_dispatch trigger
- urdf/meshes .gitkeep

### Algı Mimarisi Evrimi (Nisan)

```
484c9ef  [sim] LIDAR + mock perception + launch güncellemesi
2c88cc4  [perception] YOLO sınıflarını şartname bazlı 5 sınıfa düşür
da18af2  [perception] moving_obstacle YOLO'dan çıkarıldı, LIDAR+Nav2 ile algılanacak
9da5d34  [bringup] Kök ika_bringup -> src/ ikiliği çözüldü
```

**Önemli karar:** `moving_obstacle` YOLO sınıfından çıkarıldı, LIDAR'a verildi (ADR-003).

### FSM Hiyerarşik Refactor (Nisan)

```
3f6fb11  [fsm+shooting] 3 koşu modu hiyerarşik FSM + atış 3-deneme retry
28632c3  [firmware] BYS heartbeat + NC fren fail-safe + lazer GPIO
ac3e5d8  [shooting] package.xml + setup.py opencv-python bağımlılığı
```

**Çıktılar:**
- FSM 3 koşu modu (MANUEL/YARI_OTONOM/TAM_OTONOM)
- BYS heartbeat 10 Hz (donanımsal AND kapısı)
- NC fren fail-safe (boot'ta fren AKTİF)
- Lazer GPIO entegrasyonu

### Yan Geliştirmeler (Nisan)

```
741dfbc  [perception] YOLO 9 sınıfa geri dönüş + Detection2DArray + topic naming
e3ff7a1  [sensor] EKF kovaryans guard + 3 kamera launch + autonomy_enable
498f598  [navigation] GPS waypoint navigator + launch entegrasyonu
e505a28  [scripts] rosbag2 3-kamera + heic_to_jpg + systemd autostart
f5315dc  [test] ika_msgs ve ika_shooting test paketleri
```

**Çıktılar:**
- EKF divergence detection (`pose_cov > 1.0` veya `yaw_cov > 0.5` → /autonomy_enable=false)
- 3 kamera launch (front USB + aim CSI + rear CSI)
- GPS waypoint navigator (Nav2 action client)
- rosbag2 kayıt scriptleri

### Dokümantasyon (Nisan)

```
18ebf6c  [docs] 9 sistem diyagramı PNG + PlantUML/Mermaid kaynaklar
cde2ba9  [docs] KTR v0 taslağı (1 Haziran teslim için iskelet)
15ed010  [docs] CLAUDE.md + ROADMAP + ika_bringup README
2286851  [chore] dökümanlar/ yerel arşiv klasörünü ignore et
f18067c  [chore] .gitattributes — Git LFS filtreleri
72a9aeb  [bringup] gazebo_full_test launch arg'ları parametrik
1052001  [firmware] Pan/Tilt servo HW driver (Servo.h)
```

**Çıktılar:**
- 9 sistem diyagramı (PlantUML + Mermaid)
- KTR v0 taslağı (iskelet)
- CLAUDE.md (proje rehberi)
- .gitattributes (LFS filtre)

### Sprint A-E Eylem Planı (24 Nisan)

```
d9fb9c5  [docs] Ekip eylem planı 24 Nis - 1 Haz (Sprint A-E)
```

5 sprint'lik 39 günlük plan: yazılım çatısı → algı → donanım → saha test → KTR yazımı.

### Diğer Geliştirmeler (Nisan-Mayıs)

```
9c5314a  [navigation] Speed limit adapter — FSM /fsm/speed_limit_kmh -> Nav2
5c32e39  [sensor] SystemStatus konsolide yayını
1164e51  [perception] Sınıf listesi 9→7 (şartname §6 + Şekil-1 sadık) + YOLO eğitim altyapısı
6592cb5  [perception] Sınıf listesi 7→6 (person çıkarıldı) — ADR-002 Nisan-2 revizyonu
1914015  [simulation] 7 katman altyapı — URDF + 6 SDF model + demo world + senaryolar
```

**Önemli kararlar:**
- Sınıf listesi 9 → 6 (ADR-002 revizyonları)
- Speed limit adapter (TYF §4.3 vaadi)
- Gazebo 7 katman simülasyon altyapısı

### Bu Session'ın Çalışmaları (2026-04-23 → 2026-05-13)

#### Hikmet Ensemble + ADR-004 + Jetson Kurulum

```
5379b87  [perception+fsm] Hikmet 17-sınıflı ensemble (ADR-004) + LIDAR tracker (ADR-003)
8cec047  [docs] models/README — takım-içi dağıtım talimatı
b05f5cb  [docs] models/README — Drive placeholder kaldırıldı
1098b9d  [test] Offline smoke test scripti — ROS 2 ortamı gerekmez
b3e5b85  [infra] Docker test ortamı — Mac/Windows için colcon build/test
52d9f0d  [docs] KTR v0 — ADR-004 ensemble entegrasyonu
a86e9f3  [test] 9 mevcut test failure düzeltildi — 123/123 yeşil
470ec25  [test] YOLO best-3.pt sentetik tabela tanıma testi
92f182b  [test] best-3.pt gerçek HEIC fotoğraflarla doğrulama scripti
585fa51  [docs] KTR §11 — Roboflow dataset sınıf dengesizliği risk satırı
4b267e0  [perception] Config: .pt → .engine (TensorRT FP16, 258.9 FPS)
03ebf52  [docs] KTR §4.1 — Jetson TensorRT FP16 gerçek FPS rakamları
2e9865a  [docs] KTR v1 resmi şablon — TEKNOFEST DOCX yapısına bağlı
9b3b9aa  [chore] .gitignore — docs/ktr/output/
0b4dd8a  [docs] KTR v1 — yazılım ekibi kapsamına netleştirildi
755d79b  [docs] KTR resmi şablon doldurma scripti + 5 yazılım figürü
bb06269  [firmware] Teensy platformio.ini — distro=humble (kilted bug fix)
1b01260  [firmware] Teensy platformio.ini — upload_protocol=teensy-cli (headless)
4120b14  [lint] flake8 hatalarını düzelt (PR #35 CI yeşil olsun)
0ae67d2  Tam paket v2: ADR-004 ensemble + Jetson TensorRT 258 FPS + 123/123 test (#35)
```

**Çıktılar:**
- ADR-004 — Hikmet 17-sınıflı YOLO ensemble entegrasyonu
- Docker test ortamı (Mac/Windows ARM64)
- Offline smoke test (26/26 saf-Python doğrulama)
- 9 test failure düzeltildi → **123/123 colcon test yeşil**
- KTR resmi DOCX şablonu doldurma (8 bölüm + 9 görsel)
- TensorRT FP16 engine (258.9 FPS, 162x hızlanma)
- micro_ros_platformio kilted bug çözümü
- Teensy firmware Jetson'a yüklendi
- RPLIDAR S2 entegrasyonu
- **PR #35 main'e merge edildi** (commit `0ae67d2`)

---

## 6. Mimari Karar Kayıtları (ADR'ler)

`docs/decisions/` altında 4 ADR — tüm önemli yazılım kararlarının iz kaydı:

### ADR-001 — Tek YOLO Modeli (İlk Strateji)

**Karar:** Tek bir YOLOv8n modeli kullan, tüm sınıfları aynı checkpoint'te eğit.

**Gerekçe:** Basit yönetim, tek inference run.

**Sonradan:** ADR-004 ile **3-modelli ensemble**'a evrildi (Hikmet'in eğitim çıktısına uydurma).

### ADR-002 — Şartname Sadık Sınıf Listesi

**Karar (iki revizyon, aynı gün):**
- İlk: 9 sınıf (TYF) → 7 sınıf (speed_sign, direction_sign, ramp_sign çıkarıldı, şartnamede yok)
- Sonra: 7 → 6 sınıf (person çıkarıldı, §7.8 emniyet hardware yeterli)

**Gerekçe:** Şartname §6 nesne envanterine birebir uyum.

**Sonradan:** ADR-003 (5 sınıf) ve ADR-004 (17 sınıf) ile devam etti.

### ADR-003 — moving_obstacle LIDAR-Only

**Karar:** `moving_obstacle` (§6.8 kayar engel) YOLO sınıfından çıkarıldı, LIDAR DBSCAN+Kalman tracker'a verildi.

**Gerekçe:**
- ±20 cm/s hareket bilgisi tek karede çıkarılamaz (motion blur sıfır)
- 1m levha barrier'dan görsel olarak ayırt edilemez
- Şartname geometrisi LIDAR'a ideal (10 Hz/0.225° resolution)
- Dataset toplama maliyeti elimine

**Sonradan:** ADR-004 ile **kamera redundant validation** eklendi (slider sınıfı, çift kayıt).

### ADR-004 — Hikmet 17-Sınıflı Ensemble (Mevcut Master)

**Karar:** 3 paralel YOLO modeli + 17 sınıf:

| Dosya | Sınıf | İçerik |
|---|---|---|
| `cone_best.pt` | 1 | Cone (uzman) |
| `barrier_best.pt` | 1 | Barrier (uzman) |
| `best-3.pt` | 15 | sign_01..sign_11, sign_11_end, sign_stop, slider, target |

**Önemli:**
- Etap tabelaları **OCR yerine doğrudan sınıflandırma** (sign_NN ayrı sınıf)
- `sign_11_end` (üzeri kırmızı çizgili 11) = **yarış sonu tetikleyici** (FSM YARIS_TAMAMLANDI state)
- `slider` çift kayıt (LIDAR primary + kamera secondary)

**Performans:** Jetson TensorRT FP16 → **258.9 FPS** (yarış hedefi 30 FPS, 8.6x üstü).

---

## 7. Dataset ve YOLO Eğitim Hikayesi

### Roboflow Workspace (Yasin)

- **iKA project** — 751 görüntü, 16 sınıf
- Hikmet eğitti (2 Mayıs 2026 teslim)

### Sınıf Dağılımı (kritik analiz)

| Durum | Sınıflar | Örnek |
|---|---|---|
| ✅ Yeterli (≥100) | sign_03 (110), sign_11_end (149), target (109) | YOLO referans 100+/sınıf |
| ⚠️ Sınırda (50-99) | sign_01 (78), sign_02 (81), sign_07 (58), sign_stop (55) | Kabul edilebilir |
| 🚨 Zayıf (25-49) | sign_04 (49), sign_05 (25), sign_06 (26), sign_08 (36), sign_09 (34), sign_10 (42), sign_11 (42) | Sahada karışma riski |
| 💀 Kullanımsız | slider (2), steep (0) | YOLO'da işe yaramaz |

### Doğruluk Testleri

| Test | Sonuç |
|---|---|
| Sentetik tabela testi (PIL ile çizilen) | 6-7/13 doğru (%46-53) — distribution mismatch |
| **Gerçek HEIC fotoğraflar** | **30/30 doğru tespit, ~%92 confidence** |
| Kritik tetikleyiciler | sign_11_end %96, sign_stop %99, sign_11 %97 |

### Bilinen Eksikler

1. **Sınıf dengesizliği** — sign_05/06 zayıf, gerçek dünyada karışabilir
2. **`sign_NN_end` 10 sınıf eksik** (sign_01_end..sign_10_end yok, sadece sign_11_end var)
3. **Slider 2 örnek** — pratik olarak kullanılamaz, ADR-003 LIDAR primary kararı haklı

### Dataset v2 Erteleme Kararı (2026-05-13)

`best-3-v2.pt` eğitimi **saha test sonrasına ertelendi**. v1 yarış-hazır, sahada gerçek sorun çıkarsa v2'ye geçilecek. Detay: `docs/decisions/` ve memory.

---

## 8. Test Stratejisi ve Sonuçlar

### 3 Seviyeli Test Piramidi

```
                    [SİSTEM TESTLERİ]
              (saha — donanım gelince)
        ────────────────────────────────────
            [ENTEGRASYON TESTLERİ]
       (Docker + Gazebo simülasyon)
   ────────────────────────────────────────────
              [BİRİM TESTLERİ]
       (123/123 ✅ + Smoke 26/26 ✅)
```

### Birim Test Sonuçları (2026-05-06)

**Toplam: 123 test, 0 fail, 0 error** (Docker ROS 2 Humble ARM64'te doğrulandı)

| Paket | Test Sayısı |
|---|---|
| ika_perception | 19 (lane detector pipeline) |
| ika_control | 17 (teleop bridge + watchdog) |
| ika_fsm | 46 (state enum, transitions, sign_11_end terminal) |
| ika_sensor | 18 (DiagnosticArray, EKF divergence) |
| ika_navigation | 9 (haversine, GPS waypoint) |
| ika_shooting | 13 (PID, target, retry) |
| ika_msgs | 9 (msg dosya formatı) |
| Teensy firmware | 12 (PID C++ unit test) |

### Offline Smoke Test (`scripts/smoke_test_offline.py`)

**26/26 geçti** — ROS 2 ortamı gerektirmez, Mac/Windows üzerinde saf-Python doğrulama:
- yolo_detector multi-model parsing + CLASS_NAMES 17 sınıf
- sign_reader 13 senaryo (sign_NN, sign_11_end, sign_stop, range out)
- FSM `parkur_sign:end → YARIS_TAMAMLANDI`
- Config↔best-3.pt names birebir uyum

### Inference Performans (Jetson Orin Nano TensorRT FP16)

| Model | Sınıf | GPU Time | Throughput |
|---|---|---|---|
| cone_best.engine | 1 | 3.75 ms | ~250 FPS |
| barrier_best.engine | 1 | 3.0 ms | ~250 FPS |
| **best-3.engine** (kritik) | 15 | **3.85 ms** | **258.9 FPS** |

**Yarış hedefi 30 FPS → 8.6x aşıldı.** CPU mode (1.6 FPS) → TensorRT FP16 = **162x hızlanma**.

### Docker Test Ortamı

`Dockerfile` + `docker-compose.yml` + `scripts/docker_test.sh` — Mac/Windows üzerinde colcon build/test (GPU yok, sadece kod doğrulama). ROS 2 Humble base + ament + vision_msgs + cv_bridge + rclpy.

---

## 9. KTR Hazırlık Süreci

### KTR v0 (Taslak — Nisan)

`docs/ktr/KTR_v0.md` — kendi formatımızda teknik özet, başlangıç iskeletti.

### KTR v1 Resmi (Mayıs)

**Resmi TEKNOFEST DOCX şablonuna** birebir uyumlu yeni sürüm:

`docs/ktr/KTR_v1_resmi.md` (markdown) → `docs/ktr/output/KTR_2026_TEKNOFEST_yazilim_dolu.docx` (3.84 MB, 9 görsel gömülü).

### Yazılım Ekibi Kapsamı (KTR'de %100 Dolu)

| Bölüm | Puan | Durum |
|---|---|---|
| §1 Takım Organizasyonu | — | ✅ Yazılım ekibi 6 kişi tam, takım bilgileri MANUEL |
| §2 Proje Mevcut Durum Kıyaslaması | 5 | ✅ TYF→KTR yazılım sapmaları + ADR zinciri |
| §3.1 Mekanik | 18 | 🛠️ Mekanik ekibe |
| §3.2 Elektronik | 18 | ⚡ Elektronik ekibe |
| §3.3 Yazılım/Algoritma/Haberleşme | 18 | ✅ TAM (9 paket, 11 etap algoritma, atış, micro-ROS) |
| §4 Test | 10 | ✅ TAM (123/123, 26/26, 258.9 FPS, 30/30 HEIC) |
| §5 Güvenlik (yazılımsal) | 10 | ✅ TAM (watchdog, EKF, sensor health, otonom disable) |
| §6 Öğrenilmiş Dersler | 5 | ✅ TAM (ADR evrimi, PyTorch CUDA, dataset, test borcu) |
| §7 Zaman/Risk (yazılım) | 5 | ✅ TAM |
| §8 Kaynakça | 5 | ✅ TAM (22 referans + ADR'ler) |

### KTR Görselleri (5 Yazılım Figürü)

- `fig1_fps_comparison.png` — CPU 1.6 FPS vs TensorRT 258.9 FPS
- `fig2_test_pyramid.png` — 3 seviyeli test piramidi
- `fig3_dataset_balance.png` — Roboflow sınıf dağılımı
- `fig4_ensemble_architecture.png` — 17-sınıflı ensemble + LIDAR tracker
- `fig5_topic_flow.png` — ROS 2 topic akış mimarisi

### Otomatik DOCX Üretim

`docs/ktr/fill_official_template.py` — python-docx ile resmi şablonu insert eder. Yeniden üretmek:
```bash
python3 docs/ktr/figures/generate_figures.py
python3 docs/ktr/fill_official_template.py
```

---

## 10. Donanım Entegrasyonu (2026-05-09 → 2026-05-13)

### Donanım Geliş Sırası

| Tarih | Bileşen | Aksiyon |
|---|---|---|
| 2026-05-02 | Jetson Orin Nano | Ubuntu + JetPack 6 + CUDA hazır |
| 2026-05-06 | Jetson ROS 2 Humble + repo + colcon build | Yasin tamamladı |
| 2026-05-06 | Modeller (3 .pt) Jetson'a HTTP server | Mac → Jetson transfer |
| 2026-05-06 | TensorRT FP16 engine (3 model) | trtexec ile build, 258.9 FPS |
| 2026-05-09 | Teensy 4.1 + RPLIDAR S2 | Yasin'e teslim |
| 2026-05-13 | Teensy firmware yüklendi | PlatformIO + teensy_loader_cli |
| 2026-05-13 | Docker micro-ROS Agent + 9 topic | /odom, /motor_feedback, /cmd_vel, ... |
| 2026-05-13 | RPLIDAR S2 /scan akıyor | rplidar_ros driver, 10 Hz, 18m |
| 2026-05-13 | PR #35 main'e merge edildi | commit 0ae67d2 |

### Jetson Adım 0-9 İlerleme

| Adım | İçerik | Durum |
|---|---|---|
| 0 | Ubuntu + JetPack 6.2 | ✅ |
| 1 | CUDA 12.6 + TensorRT 10.3 | ✅ |
| 2 | ROS 2 Humble + 12 paket | ✅ |
| 3 | Repo clone + colcon build | ✅ |
| 4 | **Teensy firmware + micro-ROS Agent** | ✅ (2026-05-13) |
| 5 | **RPLIDAR (kameralar/IMU/GPS hala yok)** | 🔄 Kısmen (1/5) |
| 6 | Manuel sürüş | ❌ Donanım bekliyor |
| 7 | PID kalibrasyon | ❌ Donanım bekliyor |
| 8 | Sensor kalibrasyon | ❌ Donanım bekliyor |
| 9 | SLAM + Nav2 saha test | ❌ Donanım bekliyor |

### Donanım Envanteri (Şu An)

```
✅ Jetson Orin Nano 8GB + NVMe SSD 1TB
✅ Teensy 4.1 (firmware aktif, 9 ROS 2 topic)
✅ RPLIDAR S2 (USB CP210x, /scan 10 Hz, 18m)
✅ Global Shutter atış kamerası (lens var)
❌ IMX335 ön kamera, IMX477 arka kamera
❌ BNO085 IMU
❌ ZED-F9P GPS
❌ Cytron motor sürücü + 4× DC motor
❌ 24V Elektromanyetik fren
❌ ELRS RC + Radio Master TX16S
❌ LiFePO4 + LiPo + BMS
```

**3/11 büyük donanım çalışıyor, 8 parça bekleniyor.**

---

## 11. Bilinen Sorunlar ve Çözümler

### 1. micro_ros_platformio kilted bug (2026-05-13 ÇÖZÜLDÜ)

**Sorun:** `firmware/teensy/` PlatformIO build adımı `rmw_test_fixture` CMake fail.

**Sebep:** `micro_ros_platformio` master Mayıs 2025'te default distro'yu **kilted**'a çevirdi. Kilted'da `rmw_test_fixture` paketi var, humble'da yok.

**Çözüm:** `platformio.ini`'ye `board_microros_distro = humble` ekle (commit `bb06269`). GitHub Issue #188.

### 2. PyTorch CUDA 13 vs Jetson CUDA 12.6 Uyumsuzluğu

**Sorun:** `pip install torch` PyPI'dan CUDA 13 indirir, JetPack 6.2 (CUDA 12.6) ile uyumsuz → CPU fallback (1.6 FPS).

**Çözüm:** TensorRT runtime PyTorch CUDA bypass eder. ONNX export PyTorch CPU + `trtexec --fp16` native CUDA → 258.9 FPS.

### 3. Teensy Headless Upload (teensy-gui DISPLAY hatası)

**Sorun:** Default `upload_protocol = teensy-gui` GUI gerek, Jetson headless'ta DISPLAY yok.

**Çözüm:** `platformio.ini`'ye `upload_protocol = teensy-cli` (commit `1b01260`). `teensy_loader_cli` headless çalışır.

### 4. ROS 2 Sourced Build Çakışması

**Sorun:** `~/.bashrc`'de `source /opt/ros/humble/setup.bash` aktifken micro_ros build CMake `rosidl_typesupport_cpp` çakışması.

**Çözüm:** Build sırasında `unset AMENT_PREFIX_PATH` veya `env -i` ile temiz shell. ROS 2 normal kullanım için bashrc satırı geri açılır.

### 5. Roboflow Dataset Sınıf Dengesizliği

**Sorun:** sign_05/06 sadece 25-26 örnek, sign_11_end 149 → bias.

**Etki:** Sentetik testte az veri sınıflar baskın sınıflara karışıyor. Gerçek HEIC test'te %100 doğru.

**Karar:** Saha test sonrasına ertelendi (2026-05-13). v1 yarış-hazır.

### 6. sign_NN_end 10 Sınıf Eksik

**Sorun:** Şartname Şekil-1'de her etap için "giriş + bitiş" tabelası var. Hikmet sadece sign_11_end eğitti, diğer 10 yok.

**Etki:** Sahada "üzeri çizili 9" tabelası → barrier veya sign_08 yanılır.

**Hafifletme:** sign_11_end (yarış sonu) doğru çalışıyor. Diğer etap bitişleri kritik bilgi taşımıyor (bir sonraki etap girişi nasılsa geliyor).

### 7. 9 Test Failure (2026-05-06 ÇÖZÜLDÜ)

Mevcut test borcu (FSM state count, ATIS_MODU, watchdog clock_type, sensor count, message format) Docker ortamında ortaya çıkınca tek tek düzeltildi → **123/123 yeşil**. Detay: commit `a86e9f3`.

---

## 12. Şu Anki Durum

```
Yazılım Altyapı:        ████████████████████ 100% ✅
Birim Testler:          ████████████████████ 123/123 ✅
KTR Yazılım Bölümleri:  ████████████████████ 100% ✅
KTR Mekanik+Elektronik: ░░░░░░░░░░░░░░░░░░░░   0% (ekiplerine devredildi)
Donanım (3/11):         █████░░░░░░░░░░░░░░░  27% 🟡
Saha Test:              ░░░░░░░░░░░░░░░░░░░░   0% (donanım bekliyor)

KTR Genel İlerleme:     ████████████░░░░░░░░  60% (yazılım+test+emniyet hazır, mekanik+elek bekleniyor)
Yarış Sayacı:           ████░░░░░░░░░░░░░░░░  140 gün (30 Eylül)
```

### Performans Rakamları

| Metrik | Değer |
|---|---|
| YOLO best-3.engine FPS | **258.9** (Jetson TensorRT FP16) |
| YOLO en hızlı (cone) | ~250 FPS |
| GPU compute time | 3.85 ms ortalama |
| Yarış hedefi | 30 FPS → **8.6x aşıldı** |
| HEIC fotoğraf doğruluk | 30/30 (~%92 güven) |
| RPLIDAR S2 | 10 Hz, 3247 nokta/scan, 18m |
| Smoke test | 26/26 |
| Birim test | 123/123 |

### Repo İstatistikleri

```
Branch:              main (commit 0ae67d2)
Toplam commit:       60+
ROS 2 paketleri:     9
Custom mesajlar:     6 (ika_msgs)
ADR'ler:             4 (ADR-001..004)
Test scriptleri:     6 (smoke, sentetik, HEIC, docker, sign reader, FSM)
Dokümantasyon:       KTR v0 + KTR v1 resmi DOCX + 9 sistem diyagramı + bu doküman
```

---

## 13. Kalan Görevler

### 🔴 KTR İçin (1 Haziran, 19 gün) — Diğer Ekiplerin Sorumluluğu

| # | İş | Sahip |
|---|---|---|
| 1 | **§1 takım bilgileri** (takım adı, üniversite, lider, danışman) | Sen |
| 2 | **§3.1 Mekanik** (komponent hesap, malzeme, üretim, fiziksel, platform) | Mekanik ekip (18 puan) |
| 3 | **§3.2 Elektronik** (şematik, PCB, BOM, EMC) | Elektronik ekip (18 puan) |
| 4 | **§7.2 Bütçe** (TYF vs KTR karşılaştırma) | Tüm ekipler |
| 5 | **3D render görseli** (Fusion/SolidWorks → PNG) | Mekanik |
| 6 | **KTR DOCX final review + TEKNOFEST yükle** | Sen + takım |

### 🟡 Yazılım Ekibi İçin (Bu Hafta - 2 Hafta)

| # | İş | Sahip | Not |
|---|---|---|---|
| 1 | **PR #35 merge** | ✅ TAMAMLANDI (commit 0ae67d2) | — |
| 2 | Roboflow auto-augment (sign_05/06 dengesizliği) | Hikmet | 1 sa, ertelendi |
| 3 | sign_NN_end 10 yeni sınıf | Hikmet+Yasin | 1-2 gün, ertelendi |
| 4 | best-3-v2.pt eğitim | Hikmet | 3-4 sa, 3'e bağlı |
| 5 | TensorRT v2 engine | Yasin | 30 dk, 4'e bağlı |
| 6 | Gazebo full pipeline sim test | Yasin | 1-2 sa |

### 🟠 Donanım Geldiğinde (Yazılım Entegrasyonu)

| # | Donanım | Yazılım İşi | Süre |
|---|---|---|---|
| 1 | IMX335 ön kamera | image_pipeline + YOLO inference | 1 sa |
| 2 | Global Shutter atış kamerası | CSI + atış PID kalibrasyon | 2 sa |
| 3 | IMX477 arka kamera | CSI + geri görüş | 1 sa |
| 4 | BNO085 IMU | I2C → Teensy → micro-ROS + EKF | 2 sa |
| 5 | ZED-F9P GPS | USB + RTK NTRIP setup | 3 sa |
| 6 | Cytron + 4× motor | Teensy GPIO + encoder kalibrasyon | 2 sa |
| 7 | 24V Fren | Teensy pin 10 fail-safe | 30 dk |
| 8 | ELRS RC | teleop_bridge + manuel mod | 2 sa |

### 🟣 Saha Testleri (Donanım + Araç Hazır)

| # | İş | Süre |
|---|---|---|
| 1 | Manuel sürüş (araç havada, ELRS) | 1-2 sa |
| 2 | PID kalibrasyon (Ziegler-Nichols) | 2-3 sa |
| 3 | Kamera intrinsic + LIDAR-kamera extrinsic | 1 sa/kamera + 2 sa |
| 4 | EKF kovaryans tuning | 2-3 sa |
| 5 | SLAM Toolbox saha haritalama | 2-3 sa |
| 6 | Nav2 saha testi (waypoint navigation) | 1 gün |
| 7 | **11 etap parkur denemesi < 15 dk** | 2-3 gün |

### 🔵 AKV ve Yarış

| Tarih | İş |
|---|---|
| 20 Temmuz 2026 | AKV video çekimi (2-5 dk demo, parkur sergileme) + TEKNOFEST yükleme |
| 30 Eyl - 4 Eki 2026 | TEKNOFEST yarışma (Şanlıurfa) — 3 koşu (Manuel, Yarı-otonom, Tam-otonom) |

---

## 14. Önemli Belgeler ve Bağlantılar

### Repo

- **GitHub:** https://github.com/iremacn/ika2026
- **Branch:** main (commit 0ae67d2)
- **PR #35** (tam paket): https://github.com/iremacn/ika2026/pull/35 (MERGED)

### Ana Belgeler

| Dosya | İçerik |
|---|---|
| `CLAUDE.md` | Proje rehberi (kim ne yapıyor, mimari özet) |
| `README.md` | Proje açıklaması |
| `docs/ROADMAP.md` | Yol haritası |
| `docs/PROJE_GECMISI.md` | **Bu doküman** |
| `docs/EKIP_PLANI_2026-04-23.md` | Sprint A-E planı |

### KTR Dosyaları

| Dosya | İçerik |
|---|---|
| `docs/ktr/KTR_v0.md` | Teknik özet (taslak) |
| `docs/ktr/KTR_v1_resmi.md` | TEKNOFEST resmi şablon yapısında markdown |
| `docs/ktr/output/KTR_2026_TEKNOFEST_yazilim_dolu.docx` | **Final DOCX (3.84 MB, 9 görsel gömülü)** |
| `docs/ktr/figures/` | 5 yazılım figürü |
| `docs/ktr/fill_official_template.py` | DOCX otomatik üretim |

### ADR'ler

| Dosya | Karar |
|---|---|
| `docs/decisions/ADR-001-single-yolo-model.md` | Tek model (artık ensemble) |
| `docs/decisions/ADR-002-spec-driven-class-list.md` | 6 sınıf (superseded) |
| `docs/decisions/ADR-003-moving-obstacle-lidar-only.md` | LIDAR primary (revised) |
| `docs/decisions/ADR-004-hikmet-ensemble.md` | **Mevcut master** — 17 sınıf 3-model |

### Test Scriptleri

| Dosya | Amaç |
|---|---|
| `scripts/smoke_test_offline.py` | ROS 2 ortamı gerekmez, 26/26 saf-Python |
| `scripts/test_yolo_real_photos.py` | HEIC fotoğraf testi (30/30) |
| `scripts/test_yolo_sign_recognition.py` | Sentetik tabela testi |
| `scripts/docker_test.sh` | Docker ile colcon build/test |
| `scripts/calibrate_camera.py` | Kamera intrinsic kalibrasyon |
| `scripts/calibrate_lidar_camera.py` | LIDAR-kamera extrinsic |
| `scripts/benchmark_inference.py` | YOLO FPS ölçümü |
| `scripts/tune_pid.py` | PID parametre ayarı |

### Modeller

| Dosya | İçerik | Durum |
|---|---|---|
| `models/cone_best.pt` | 1 sınıf, 6 MB | ✅ Mac + Jetson |
| `models/barrier_best.pt` | 1 sınıf, 6 MB | ✅ Mac + Jetson |
| `models/best-3.pt` | 15 sınıf, 6 MB | ✅ Mac + Jetson |
| `models/best-3.engine` | TensorRT FP16, 258.9 FPS | ✅ Jetson |

### Diyagramlar (`docs/diagrams/`)

| # | Diyagram |
|---|---|
| 01 | System Context |
| 02 | Container Architecture (Jetson + Teensy) |
| 03 | Component Jetson ROS 2 (9 paket) |
| 04 | Component Teensy Firmware |
| 05 | Main System FSM (14 state) |
| 06 | Algorithm Autonomous Shooting |
| 07 | Algorithm Ramp StopGo |
| 08 | Sequence Startup |
| 09 | Safety Critical Logic (BYS) |

### Donanım Belgeleri

- `dökümanlar/2026_İnsansız_Kara_Aracı_Türkçe_Şartname.pdf` — TEKNOFEST resmi şartname
- `dökümanlar/İka_Donanim_BOM.xlsx` — donanım malzeme listesi
- `dökümanlar/İKA-2/Mekanik ve Tasarım/` — 6 CAD render
- `dökümanlar/İKA-2/Elektronik/diagramlar/` — güç ve kontrol şemaları

---

## 📌 Sonuç

İKA 2026 projesi, **TYF tesliminden bugüne (43 gün)** çok büyük bir mesafe kat etti:

1. ✅ Yazılım altyapısı %100 hazır (123/123 test, 9 ROS 2 paketi)
2. ✅ YOLO ensemble + LIDAR tracker entegre (Jetson 258.9 FPS)
3. ✅ Teensy firmware Jetson'da çalışıyor (micro-ROS Agent + 9 topic)
4. ✅ RPLIDAR S2 entegre (/scan 10 Hz)
5. ✅ KTR yazılım kısmı %100 dolu (TEKNOFEST resmi şablon DOCX)
6. ✅ PR #35 main'e merge edildi (commit `0ae67d2`)

**Kalan büyük iş:** Donanım siparişlerinin gelmesi + saha test + 11 etap parkur denemesi.

**Yarış hedefi 30 Eylül 2026 — 140 gün.**

---

*Doküman 2026-05-13 tarihinde otomatik üretildi. Yeni gelişmelerle güncellenebilir.*

🤖 Generated with [Claude Code](https://claude.com/claude-code)
