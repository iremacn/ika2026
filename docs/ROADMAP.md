# IKA 2026 — İyileştirme Yol Haritası

> **Arşiv notu (19 Haziran 2026):** Aşağıdaki gövde 16 Mayıs KTR-öncesi
> anlık görüntüsüdür. KTR teslim edilmiştir. Güncel öncelikler, kapanan
> güvenlik açıkları ve AKV kabul kriterleri için
> `PROJE_BUTUNCUL_DENETIM_2026-06-19.md` esas alınır. Güncel şartname finalde
> iki koşu (manuel ve tam otonom) tanımlar; yarı otonom mod ek geliştirme ve
> teşhis kabiliyeti olarak korunur.

Bu dosya repo denetimi, proje geçmişi ve 2026-05-16 entegrasyon temizlik turu sonrası güncel yazılım yol haritasıdır.

**Tarih:** 2026-05-16
**KTR teslimi:** 2026-06-01, 16 gün kaldı
**AKV:** 2026-07-20
**Yarışma:** 2026-09-30 / 2026-10-04, Şanlıurfa

---

## 0. Güncel Durum Özeti

| Hat | Durum | Kanıt / Not |
|---|---|---|
| Jetson + JetPack | ✅ Tamam | Jetson Orin Nano 8GB, JetPack/CUDA/TensorRT hattı hazır |
| Docker + ROS 2 Humble | ✅ Tamam | `docker-compose.yml`, colcon build/test hattı çalışıyor |
| Teensy firmware | ✅ Tamam | micro-ROS, PID, watchdog, fren, BYS, lazer, pan/tilt servo |
| micro-ROS canlı | ✅ Tamam | `/odom`, `/motor_feedback`, `/motor_cmd` zinciri hazır |
| RPLIDAR S2 | ✅ Tamam | `/scan` canlı veri doğrulandı |
| Dataset / YOLO | ✅ Tamam | ADR-004: 3 model, 17 sınıf, TensorRT FP16 |
| Smoke test | ✅ Tamam | `scripts/smoke_test_offline.py` 37/37 |
| Colcon test | ✅ Önceki kanıt | 123/123 Docker/ROS ortamında |
| CI fail-fast | ✅ Tamam | Test maskeleme kaldırıldı |
| URDF / TF | ✅ Minimal hazır | `ika_description/urdf/ika_car.urdf.xacro` eklendi |
| Canlı zincir testi | ⏳ Bekleniyor | Yasin Jetson/sim çıktısı bekleniyor |

**Ana karar:** Romantik geliştirme dönemi bitti; entegrasyon kanıtı dönemi başladı. Yeni özellikten önce `/camera -> /detections -> /fsm/state -> /cmd_vel` zincirinin canlı ölçümü gerekiyor.

---

## 1. P0 — Şu An Bloker

Kod audit'inden çıkan P0 yazılım borçları kapatıldı: frame mismatch,
brake release politikası, teleop watchdog masking, lazer supervisor ve
`/motor_cmd` NaN/invalid fail-safe. Bu başlıkta kalan P0 artık yeni kod
yazmaktan çok canlı entegrasyon kanıtıdır.

### 1.1 Yasin Canlı Zincir Testi

**Sahip:** Yasin
**Bağımlılık:** `main` branch son commit'i çekilmeli
**Amaç:** KTR/AKV için entegre sistem iddiasını sayısal kanıta çevirmek.

Beklenen çıktı:

| Çıktı | Hedef |
|---|---|
| `ros2 bag info` | 60 sn kayıt, kritik topic'ler dolu |
| `rqt_graph` ekran görüntüsü | Kamera -> algı -> FSM -> kontrol topic zinciri görünür |
| `/tf` frame listesi | `base_link`, `laser_link`, kameralar, IMU, GPS frame'leri canlı |
| Topic Hz | Kamera, detections, FSM, cmd_vel ölçümleri |
| End-to-end latency | Hedef <100 ms |
| `tegrastats` | 3 TensorRT model + Nav2 + SLAM eşzamanlı VRAM/FPS |

Test komutu önerisi:

```bash
git pull
# (Güncel: mock_perception kaldırıldı; sim'de algı tamamen GERÇEK YOLO.
#  Tek komutla tam otonom parkur + gerçek YOLO zinciri:
#  autonomous_parkur.launch.py run_fsm:=true run_yolo:=true — bkz.
#  ZINCIR_TEST_PLANI.md. Aşağıdaki tekil spawn yalnız ortam açmak için.)
ros2 launch ika_bringup spawn_ika_car.launch.py

ros2 bag record -o /tmp/zincir_test_60s \
  /camera/front/image_raw /detections /sign/command \
  /fsm/state /cmd_vel /brake/command /shoot/trigger \
  /perception/moving_obstacle/detected /autonomy_enable \
  /motor_feedback /system_status /diagnostics /tf /tf_static
```

Simülasyonda Teensy yoksa FSM artık MOTOR adımında bekler. Sadece sim test için geçici motor feedback publish edilebilir:

```bash
ros2 topic pub -r 10 /motor_feedback std_msgs/msg/Float32MultiArray \
"{data: [0.0, 0.0, 0.0, 0.0, 1.0, 24.0]}"
```

Gerçek araç testinde bu komut kullanılmaz; `/motor_feedback` gerçek Teensy'den gelmelidir.

---

## 2. P1 — KTR'den Önce Kapanması Gereken Yazılım Borçları

### 2.1 KTR Entegrasyon Kanıt Bölümü

**Sahip:** Metehan
**Durum:** İskelet hazırlanıyor, Yasin çıktısı bekleniyor.

Yasin'den gelen bag/Hz/latency/VRAM değerleri `docs/ktr/KTR_v1_resmi.md` test bölümüne işlenecek. Bu bölüm tamamlanmadan KTR'deki "entegre sistem" iddiası zayıf kalır.

### 2.2 `/perception/obstacle_cloud` Nav2 Bağı

**Sahip:** Hikmet + Yasin
**Risk:** YOLO obstacle output'u Nav2 costmap layer tarafından gerçekten tüketilmiyorsa koni/barrier algısı planlamaya etki etmez.

Kontrol listesi:

- `yolo_detector` gerçekten `/perception/obstacle_cloud` yayınlıyor mu?
- `nav2_params.yaml` costmap layer doğru topic'i dinliyor mu?
- Sim/bag replay'de obstacle cloud geldiğinde local costmap işaretleniyor mu?

### 2.3 Batarya Voltaj Payload v2

**Sahip:** M. Emin
**Durum:** `sensor_health` payload v2'ye hazır, firmware henüz voltaj yayınlamıyor.

Mevcut `/motor_feedback` payload:

```text
[left_mps, right_mps, left_ticks, right_ticks, watchdog_ok]
```

Önerilen v2:

```text
[left_mps, right_mps, left_ticks, right_ticks, watchdog_ok, battery_voltage]
```

`sensor_health` index 5'i otomatik okuyacak şekilde hazır. Firmware tarafı BMS/ADC kaynağı netleşince eklenecek.

### 2.4 KTR Doküman Finalizasyonu

**Sahip:** Metehan + mekanik + elektronik
**Durum:** Yazılım kısmı güçlü, mekanik/elektronik içerik hâlâ dış ekiplerden bekleniyor.

Kısa liste:

- Takım bilgileri / danışman / kurum alanları
- Mekanik hesaplar ve 3D render
- Elektronik şema, BOM, EMC/kablo güvenliği
- Bütçe karşılaştırması
- Final DOCX export ve görsel kontrol

---

## 3. P2 — Donanım Gelmeden Yapılabilir

| İş | Sahip | Not |
|---|---|---|
| GPS waypoint planı | Berkant + Yasin | Şanlıurfa koordinatları yarışa yakın netleşecek; format şimdiden temizlenebilir |
| Foxglove layout | İrem + Metehan | `/diagnostics`, `/system_status`, `/fsm/state`, `/tf`, kamera görüntüleri |
| Bag metrik script'i | Metehan | Hz, drop rate, latency, VRAM notlarını tek rapora çevirir |
| Paket README standardı | Tüm yazılım ekibi | Node listesi, topic kontrat, parametre, test komutu |
| PR/Issue template gerçek GH handle | Metehan | CODEOWNERS ile uyumlu hale getir |

---

## 4. P3 — Donanım Sonrası Zorunlu

| İş | Sahip | Bağımlılık |
|---|---|---|
| Kamera intrinsic kalibrasyonu | Hikmet | 3 kamera fiziksel |
| LIDAR-kamera extrinsic kalibrasyonu | İrem | LIDAR + ön kamera |
| EKF tune | İrem | IMU + GPS + odom canlı bag |
| PID saha-tune | M. Emin | Motor + encoder + araç yükü |
| Manuel sürüş doğrulama | M. Emin + Metehan | ELRS + motor sürücü |
| Nav2 costmap saha parametreleri | Yasin | URDF + LIDAR + kameralar |
| 11 etap parkur provası | Tüm ekip | Saha/parkur + güvenlik ekibi |

---

## 5. Bilinçli Ertelemeler

| İş | Neden Erteli |
|---|---|
| Dataset v2 / `best-3-v2.pt` | v1 yarış-hazır; saha hatası çıkarsa yapılacak |
| `shooting_node` HSV -> YOLO target | A3 hedef kontrastı sahada düşükse geçilecek |
| Custom msg'lerin tamamına geçiş | Float32MultiArray şu an çalışıyor; micro-ROS custom msg üretimi riski yüksek |
| Composable nodes | KTR sonrası latency optimizasyonu |
| Lifecycle nodes | AKV öncesi güvenilirlik iyileştirmesi |
| STVL voxel layer | Rampa/engebeli arazi saha gözleminden sonra |

---

## 6. Başarı Kriterleri

### KTR için

- 37/37 smoke test kanıtı
- 123/123 colcon test kanıtı
- TensorRT model performans kanıtı
- 60 sn canlı zincir rosbag
- `/tf` frame ağacı ve `rqt_graph`
- Entegrasyon riskleri açık ve dürüst şekilde yazılmış

### AKV için

- Araç 11 etap zincirini en az 2 kez arka arkaya tamamlar
- Manuel, yarı otonom ve tam otonom modlar ayrı ayrı gösterilir
- Atış sistemi en az 3 denemede tekrar edilebilir sonuç verir
- Acil stop, watchdog, fren ve BYS fail-safe gösterilir
- Bag kayıtları replay edilebilir ve metrik çıkarılabilir

### Yarışma için

- 15 dakika altında tam parkur
- Kamera/LIDAR/GPS/IMU kalibrasyonları tekrar edilebilir
- Jetson sıcaklık/VRAM limiti altında kalır
- Saha testinden sonra KTR'deki iddialar ile gerçek davranış arasında çelişki kalmaz
