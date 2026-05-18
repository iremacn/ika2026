# IKA 2026 Ekip Eylem Planı (24 Nisan — 1 Haziran KTR)

**Oluşturulma**: 2026-04-23 | **KTR'ye**: 39 gün | **AKV'ye**: 88 gün | **Yarışma**: 30 Eylül-4 Ekim Şanlıurfa

**Kritik gerçek**: Donanım kurulumu hâlâ %0, Sprint 1 takvimi 6 hafta geride. Yazılım %85 hazır ama hiçbir sensörden veri akmadı, araç tek kez bile sürmedi. Bu boşluk hızlı kapanmazsa KTR'de "Test Sonuçları" bölümü boş kalır → ciddi puan kaybı.

Aşağıdaki plan **sıralı** — her madde önceki adımı bloklar. `[PARALEL]` etiketli işler eşzamanlı yapılabilir.

---

## SPRINT A — DONANIM AYAĞA KALDIRMA (24-30 Nisan, 1 hafta)

**Hedef**: Hafta sonunda araç tekerlek havadayken teleop ile sürebilmeli, tüm sensörlerden Jetson'da ROS topic akıyor olmalı.

### A.1 — Jetson Orin Nano kurulum (Metehan, Çar 24 Nis, 4 sa)

```bash
# Jetson'a HDMI + USB klavye/fare bağla, monitörden açılışı doğrula
# Eğer JetPack 6.2.2 yoksa SD karta NVIDIA SDK Manager ile flashla

# Doğrulama
nvcc --version              # CUDA 12.x bekleniyor
sudo apt install nvidia-jetpack -y
jetson_release              # JetPack version + CUDA + cuDNN + TensorRT göster
```

**Çıktı kanıtı**: `jetson_release` ekran görüntüsü Telegram'a paylaş.
**Bloker olduğu işler**: A.2, A.3, A.4, B.1

### A.2 — ROS 2 Humble + Docker (Metehan, Per 25 Nis, 2 sa)

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER  # logout/login

git clone https://github.com/iremacn/ika2026.git
cd ika2026
git checkout feature/tam-paket
docker compose -f docker-compose.yml build   # 30-60 dk
docker compose up -d
docker exec -it ika_ros2 bash
colcon build --symlink-install
source install/setup.bash
ros2 pkg list | grep ika    # 9 paket görünmeli
```

**Çıktı kanıtı**: `ros2 pkg list | grep ika` 9 satır.
**Bloker**: A.3, A.4 ve sonrası

### A.3 — Teensy firmware upload (M. Emin, Per 25 Nis, 1 sa)

```bash
cd firmware/teensy
pio run --target upload          # Teensy USB'ye bağlı olmalı
ls /dev/ttyACM*                  # /dev/ttyACM0 görünmeli

# micro-ROS agent başlat
docker exec -it ika_ros2 bash
ros2 run micro_ros_agent micro_ros_agent serial \
    --dev /dev/ttyACM0 -b 460800

# Başka terminalde:
ros2 topic hz /odom            # ~50 Hz olmalı
ros2 topic echo /motor_feedback --once
```

**Çıktı kanıtı**: `/odom` 50 Hz akıyor screenshot.
**Bloker**: A.6 (teleop testi), B.2 (PID tuning)

### A.4 — Sensör fiziksel bağlantı [PARALEL] (İrem + Yasin, 25-26 Nis, 4 sa)

Her sensörü **tek tek** bağla, doğrula, sonraki sensöre geç:

| Sıra | Sensör | Test komutu | Beklenen |
|---|---|---|---|
| 1 | RPLIDAR S2 (USB) | `ros2 launch ika_sensor sensors.launch.py`<br>`ros2 topic hz /scan` | ~10 Hz |
| 2 | BNO085 IMU (I2C) | `i2cdetect -y 1` (adres 0x4A)<br>`ros2 topic hz /imu/data` | ~100 Hz |
| 3 | ZED-F9P GPS (USB) | `ros2 topic echo /gps/fix --once` | NavSatFix mesajı |
| 4 | Ön kamera IMX335 (USB) | `v4l2-ctl --list-devices`<br>`ros2 topic hz /camera/front/image_raw` | ~30 Hz |
| 5 | Atış kamerası Global Shutter (CSI) | `nvgstcapture-1.0`<br>`ros2 topic hz /camera/aim/image_raw` | ~60 Hz |
| 6 | Arka kamera IMX477 HQ (CSI) | `ros2 topic hz /camera/rear/image_raw` | ~30 Hz |

**Çıktı kanıtı**: `ros2 topic list` çıktısı + her topic için `hz` screenshot.

### A.5 — `sensor_health` doğrulaması [PARALEL] (İrem, 26 Nis, 30 dk)

```bash
ros2 launch ika_sensor sensors.launch.py
ros2 topic echo /diagnostics    # Tüm sensörler "OK"
ros2 topic echo /system_status  # Konsolide durum (yeni eklendi)
```

### A.6 — Manuel sürüş testi (M. Emin + Metehan, Cum 26 Nis, 1 sa) ⚠ TEKERLEK HAVADA

```bash
ros2 launch ika_bringup robot.launch.py autonomous:=false enable_teleop:=true
# Yeni terminal:
ros2 run teleop_twist_keyboard teleop_twist_keyboard
# i/j/l/k tuşları ile motor dönüyor mu izle
```

**Doğrulanacaklar**: Sol/sağ motor doğru yönde dönüyor mu, encoder ticks artıyor mu (`ros2 topic echo /odom`), watchdog kesilirse motor duruyor mu (terminal kill → motor durmalı + fren aktif olmalı).

**Çıktı kanıtı**: 30 sn telefon video → grup'a paylaş.

### A.7 — PID tuning [PARALEL] (M. Emin, Cmt 27 Nis, 2 sa)

```bash
# Tekerlek havada
python3 scripts/tune_pid.py    # yoksa Ziegler-Nichols manuel
# /cmd_vel'e step input: 1.0 m/s
# /motor_feedback izle, overshoot/settling time ölç
# config.h'de PID_KP/KI/KD güncelle, pio run --target upload
```

**Hedef**: %5 overshoot altı, 500ms altında settling.

### A.8 — Odometri kalibrasyonu [PARALEL] (M. Emin + 1 yardım, Cmt 27 Nis, 1 sa)

```bash
# Aracı yere indir, 5m düz koşturt
# /odom x değeri 5.0 ± 0.1m olmalı
# Yanlışsa: WHEEL_RADIUS, ENCODER_CPR ölç ve config.h güncelle
```

**Sprint A kontrol noktası**: Pazar 28 Nis akşamı ekip toplantı (1 sa). Yapılan/yapılmayan listele.

---

## SPRINT B — ALGORITMALAR ÇALIŞIR HALE (29 Nis - 7 May, 1.5 hafta)

**Hedef**: Lab'da/açık alanda araç şerit takip + koni slalom + DUR tabelası tepki gösterebilmeli.

### B.1 — YOLOv8 dataset etiketleme (Hikmet + 1 yardımcı, 28 Nis - 3 May, 5 gün)

**Sınıf listesi: ADR-002 sadık 6 sınıf** (`datasets/ika_dataset.yaml`, Nisan-2 revizyonu):
`cone, stage_sign, stop_sign, target, barrier, moving_obstacle`

```bash
# 1. HEIC → JPG dönüşüm
python3 scripts/heic_to_jpg.py
# Çıktı: datasets/raw/*.jpg (536 dosya)

# 2. Eksik sınıflar için custom çekim (PARALEL):
#    - stage_sign: 11 numara A4/A3 print (kırmızı yuvarlak + Arial Black), 5 mesafe × 4 açı × 3 ışık (~660 foto)
#    - stop_sign:  "stop" yazılı kırmızı yuvarlak A4 print, 5 mesafe × 4 açı × 3 ışık (~240 foto)
#    - target:     A3 hedef, 5/10/15/20m × 4 açı × 3 ışık (~800 foto)
#    - moving_obstacle: 60sn video → ffmpeg fps=2 ile frame extract (~120 frame)

# 3. Public dataset birleştir (eksik sınıflar için):
export ROBOFLOW_API_KEY="..."
bash datasets/download_datasets.sh --fsoco
# cone (FSOCO 9.467). stop_sign için YUVARLAK "stop" gerekli - public trafik tabelaları sekizgen
# olduğu için uyumsuz; kendi Colab eğitimi (yuvarlak A4 print) yapılacak.

# 4. Roboflow projesi (https://roboflow.com)
#    - "ika2026-perception" projesi, Object Detection
#    - Tüm JPG'leri yükle (raw + custom + public)
#    - 6 sınıfa etiketle (ika_dataset.yaml ile birebir sıra)
#    - DİKKAT: stage_sign ve stop_sign ikisi de kırmızı yuvarlak — karıştırma!
#      stage_sign = büyük SAYI (1-11), stop_sign = "stop" YAZISI
#    - Augmentation: HFlip, ±15° rotate, ±%25 brightness/saturation, blur 1.5px
#    - Train/Val/Test 70/20/10 split
#    - Export YOLOv8 format → zip indir → datasets/ika_dataset/

# 5. Sınıf dağılım kontrol
python3 scripts/audit_classes.py datasets/ika_dataset/labels/train
# "EKSIK" veya "AZ" sınıf çıkarsa adım 2'ye dön
```

**Yardımcı**: Berkant veya Yasin etiketlemeye yardım etsin (1 kişi 8 sa, 2 kişi 5 sa).
**Notebook**: `notebooks/train_yolov8_colab.ipynb` (T4 GPU, ~2-3 sa).

### B.2 — YOLOv8 model eğitim (Hikmet, 4-5 May, GPU 2-3 sa) [B.1 sonrası]

```bash
# Google Colab T4 GPU ücretsiz
# datasets/train_yolov8.py'yi Colab'a yükle, dataset zip upload
yolo detect train model=yolov8n.pt data=data.yaml epochs=100 imgsz=640
# best.pt indir
```

**Hedef metrikler** (VeriSeti Rehber sec.6.6): mAP50 > %85, mAP50-95 > %60, inference < 33ms.

### B.3 — TensorRT export + Jetson deploy (Hikmet, 5-6 May, 1 sa) [B.2 sonrası]

```bash
# Jetson'da
python3 scripts/export_tensorrt.py models/best.pt --int8 --imgsz 640
# Çıktı: models/best.engine
python3 scripts/benchmark_inference.py models/best.engine
# Hedef: 55-60 FPS Jetson Orin Nano

# GitHub Releases'a upload (binary repo'da değil)
bash scripts/upload_model.sh v0.1 models/best.pt models/best.engine
```

### B.4 — URDF tamamlama (Yasin + Metehan, 29 Nis - 1 May, 2 gün) [PARALEL]

`src/ika_description/urdf/` boş — Nav2 TF zinciri için şart.

```xml
<!-- src/ika_description/urdf/ika.urdf.xacro -->
<robot name="ika">
  <link name="base_link">
    <inertial>...</inertial>
    <visual><geometry><box size="0.8 0.6 0.4"/></geometry></visual>
    <collision>...</collision>
  </link>
  <!-- 4 tekerlek + lidar_link + imu_link + camera_*_link -->
</robot>
```

**Kaynak**: `dökümanlar/İKA-2/Mekanik ve Tasarım/` 6 CAD render → ölçüleri al.
**Test**: `ros2 launch ika_description display.launch.py` → RViz'de robot görünmeli.

### B.5 — Şerit takip saha testi (Yasin + Hikmet, 4 May, 2 sa)

```bash
# Beyaz şerit çizilmiş 5m'lik düz alan (lab koridoru)
ros2 launch ika_bringup robot.launch.py autonomous:=true
ros2 topic pub /fsm/command std_msgs/String "{data: 'start_auto'}" --once
ros2 bag record -o lane_test_01 -a
```

### B.6 — Koni slalomu testi (Yasin + Hikmet, 6 May, 2 sa) [B.3 sonrası]

3-4 koniyi 80 cm aralıklı diz, slalom yap. YOLOv8 koniyi algılayıp Nav2 costmap'e ekliyor mu, araç koniler arasından geçebiliyor mu?

### B.7 — Tabela + DUR-KALK testi (Berkant + Hikmet, 7 May, 1 sa)

A4 print:
- Hız tabelası "20 KM/H" → araç hızını düşürmeli (`/fsm/speed_limit_kmh` 20.0 yayını + Nav2 max_vel_x 5.5 m/s'e düşmeli)
- DUR yazısı → araç 2 sn duraklayıp devam etmeli

**Sprint B kontrol noktası**: 7 May Cuma akşamı toplantı.

---

## SPRINT C — RAMPA + ATIŞ + KAYAR ENGEL (8-15 May, 1 hafta)

### C.1 — Rampa DUR-KALK saha testi (Berkant + M. Emin, 8 May, 2 sa)

Geçici rampa: 2-3 tahta + tuğla → ~15° eğim. Araç:
1. IMU pitch > 15° → RAMPA_MODU
2. Motor durur, fren aktif
3. 2 saniye bekler
4. Fren çözer, devam eder
5. Eğim normalleşince SERIT_TAKIP'e döner

### C.2 — Atış sistemi montaj (Berkant + M. Emin, 9-10 May, 4 sa)

- Pan/tilt servo bracket (3D print veya hazır)
- MG996R servo Teensy pin 14, 15
- Lazer modülü pin 12 (5V relay üzerinden)
- A3 hedef print et (1m × 0.7m), 10m mesafede konumlandır

```bash
# Test
ros2 topic pub /servo/pan_cmd std_msgs/Float32 "data: 90.0" --once
ros2 topic pub /servo/tilt_cmd std_msgs/Float32 "data: 45.0" --once
ros2 topic pub /shoot/fire_gpio std_msgs/Bool "data: true" --once
# Lazer 1 sn yanmalı sonra söner
```

### C.3 — Atış end-to-end (Berkant + Hikmet, 11-12 May, 3 sa)

```bash
ros2 launch ika_bringup robot.launch.py autonomous:=true enable_shooting:=true
# Aracı 10m mesafede konumlandır, hedefe yönelt
ros2 topic pub /shoot/trigger std_msgs/Bool "data: true" --once
# Beklenen: 3 deneme, ±5 piksel toleransla pan/tilt PID, lazer ateş, COMPLETED
ros2 topic echo /shoot/status
```

### C.4 — Kayar engel testi (Yasin + Hikmet, 13 May, 2 sa)

İp + tahta = 20 cm/s yatay hareket. Lidar + YOLO `moving_obstacle` sınıfı tespit ediyor mu, Nav2 bekleme/yandan geçme kararı doğru mu?

### C.5 — Hızlanma sprint testi (M. Emin, 14 May, 1 sa)

30m düz alan → 5 saniyede tamamlanmalı (= 6 m/s). Fren mesafesi LIDAR-tabanlı.

### C.6 — Tam parkur Gazebo simülasyon (Yasin + tüm ekip, 15 May, 3 sa)

```bash
ros2 launch ika_bringup gazebo_full_test.launch.py use_mock:=false autonomous:=true
# 11 etap baştan sona — 15 dakika altında tamamlanmalı
ros2 bag record -o full_parkur_sim_01 -a
```

**Sprint C kontrol noktası**: 15 May toplantı + bag dosyası analiz.

---

## SPRINT D — KTR YAZIMI (16-31 May, 2 hafta)

KTR `docs/ktr/KTR_v0.md` taslağı zaten %50 hazır. Her ekip üyesi kendi bölümünü doldurur:

| Bölüm | Sorumlu | Süre |
|---|---|---|
| 1. Takım bilgileri | Metehan | 30 dk |
| 2. Sistem mimarisi | Metehan | 2 sa |
| 3. Algılama (YOLO + Lane + OCR) | Hikmet | 3 sa |
| 4. Navigasyon (SLAM + Nav2 + GPS) | Yasin | 3 sa |
| 5. Durum makinesi (FSM) | Berkant | 2 sa |
| 6. Gömülü sistem (Teensy) | M. Emin | 2 sa |
| 7. Sensor füzyon (EKF) | İrem | 2 sa |
| 8. Test sonuçları (Sprint A-C bag dosyaları) | Tüm ekip | 4 sa |
| 9. Performans metrikleri | Hikmet + Yasin | 2 sa |
| 10. Güvenlik (BYS + watchdog + EKF guard) | M. Emin + İrem | 2 sa |

| Tarih | Aşama |
|---|---|
| 16-22 May | Her bölüm 1. taslak |
| 23-26 May | Çapraz inceleme + düzeltme |
| 27-29 May | Final review + format + 25 sayfa kontrol |
| 30 May | Diyagram + tablo finalize |
| 31 May | Son kontrol, PDF export |
| **1 Haziran** | **TEKNOFEST portal'a teslim** |

---

## SPRINT E — AKV (1-20 Tem, 3 hafta)

KTR sonrası bug fix + saha optimizasyon + AKV çekimi (5 dk video, 720p+):

1. Saha testlerini tekrarla (gerçek parkur replikası)
2. 11 etabı baştan sona **kesintisiz** filme al
3. Acil durdurma demo (BYS aktivasyonu)
4. RViz overlay ile detection + path görünür olsun
5. Final video edit + GitHub Releases'a yükle
6. **20 Temmuz**: TEKNOFEST portal'a teslim

---

## ROL DAĞILIMI

| Kişi | Sprint A | Sprint B | Sprint C | Sprint D-E |
|---|---|---|---|---|
| **Metehan** | A.1, A.2, A.6 | URDF (B.4) | tam parkur + bag analiz | KTR §1-2, AKV koord. |
| **Berkant** | (yardım A.6) | tabela test (B.7) | rampa + atış (C.1, C.2, C.3) | KTR §5 |
| **Yasin** | (yardım A.4) | URDF (B.4), şerit (B.5), koni (B.6) | kayar engel (C.4), Gazebo (C.6) | KTR §4 |
| **Hikmet** | — | dataset (B.1), eğitim (B.2), TensorRT (B.3), şerit/koni (B.5/B.6/B.7) | atış (C.3), kayar (C.4) | KTR §3, §9 |
| **M. Emin** | A.3, A.6, A.7, A.8 | (PID fine-tune) | rampa (C.1), atış HW (C.2), sprint (C.5) | KTR §6, §10 |
| **İrem** | A.4, A.5 | EKF tune | (kalibrasyon) | KTR §7, §10 |

---

## HER GÜN YAPILACAK 3 RUTİN

1. **Sabah 09:00** — Telegram'da "bugün ne yapacağım" mesajı (1 satır her kişi)
2. **Akşam 18:00** — Telegram'da "bugün ne yaptım, takıldığım nokta" (3 satır)
3. **Tüm bag dosyaları** otomatik `/data/bags/` altına gider (rosbag2 default açık) → her hafta sonu Yasin GitHub Releases'a kritik olanları yükler

---

## RİSK YÖNETİMİ — "Eğer X gerçekleşmezse"

| Risk | Olasılık | Plan B |
|---|---|---|
| Jetson kurulumu 1 günden uzun sürer | Orta | A.1'i pazartesi 28 Nis'e kaydır, sensör testlerini paralel başlat |
| Teensy upload hata verir | Düşük | PlatformIO USB izin sorunu — `sudo dialout group` |
| YOLO eğitim mAP < %70 | Orta | Daha çok dataset (Hikmet 200+ ek foto) + Roboflow augmentation arttır |
| URDF'siz Nav2 çalışmaz | Yüksek | Yasin minimum URDF (sadece base_link + lidar_link), mesh sonra |
| Atış mekaniği gelmedi | Yüksek | M. Emin/Berkant geçici cardboard mount + kit servo, AKV'de iyileştir |
| KTR 1 Haz yetişmez | Düşük (eğer plan tutulursa) | 30 May gece extension request |

---

## EN ACİL 3 İŞ (24-26 Nisan Cuma'ya kadar)

1. **Metehan**: Jetson'a JetPack + Docker + ROS 2 + repo build (4-6 sa)
2. **M. Emin**: Teensy upload + `/odom` doğrulama (1-2 sa)
3. **İrem**: RPLIDAR + IMU + kameralar bağla, `ros2 topic hz` çıktıları paylaş (3-4 sa)

Bu üç madde tamamlanmadan **diğer hiçbir iş başlayamaz**.

---

## NE NEYİ BLOKLUYOR (BAĞIMLILIK HARİTASI)

```
A.1 (Jetson) ──┬──> A.2 (ROS) ──┬──> A.3 (Teensy) ──> A.6 (teleop) ──> A.7 (PID) ──> A.8 (odom)
               │                │                                                          │
               └──> A.4 (sensor)─┴──> A.5 (health) ──> B.5 (şerit) ──> C.6 (Gazebo)        │
                                                          ▲                                 │
B.1 (dataset) ──> B.2 (eğitim) ──> B.3 (TensorRT) ────────┴── B.6 (koni) ──> C.4 (kayar) ─┤
                                                                                            │
B.4 (URDF) ──> B.5 (şerit) ──> B.6 (koni) ──> C.1 (rampa)                                  │
                                                  │                                         │
C.2 (atış HW) ──> C.3 (atış E2E) ─────────────────┴────────────────────────────────────────┤
                                                                                            ▼
                                                                                    SPRINT D KTR
```

**Pazartesi 28 Nis itibariyle** A.1-A.5 bitmiş olmalı. Aksi halde Sprint B çakışır, Sprint C 1 hafta gecikir, KTR riski büyür.
