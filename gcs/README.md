# IKA 2026 — Yer Kontrol İstasyonu (GCS)

Web tabanlı operatör konsolu. Aracı yarışma sırasında bir bilgisayardan
**izlemek** (telemetri + kamera) ve gerekince **manuel kontrol / acil durdurma**
için kullanılır. KTR §3.3.4 "Kullanıcı Konsolu Arayüzü"nün somut karşılığı.

> **Neden bu tasarım:** Tek dosya (`index.html`), harici bağımlılık yok —
> rosbridge protokolünü konuşan mini bir vanilla-JS istemci içerir. Offline
> robot ağında (Loco M5 5 GHz Wi-Fi köprüsü) sorunsuz çalışır. rosbridge
> bağlı değilken **DEMO modu** ile canlı görünür (kurulum/sunum için).

![GCS ekran görüntüsü — docs/kanitlar/ altına AKV çekiminden eklenecek](../docs/diagrams/gcs_screenshot.png)

## Çalıştırma

```bash
# Jetson'da (veya operatör PC'sinde):
ros2 launch ika_bringup gcs.launch.py

# Operatör tarayıcısında:
#   http://<jetson-ip>:8899/index.html   ->  host'u <jetson-ip>:9090 yapıp "Bağlan"
```

Bağımlılıklar (`scripts/install_deps.sh` ile kurulur):
`ros-humble-rosbridge-suite`, `ros-humble-web-video-server`.

## Paneller (KTR detaylandırması)

| Panel | Veri kaynağı (topic) | Gösterim |
|---|---|---|
| **FSM Durumu** | `/fsm/state` (std_msgs/String) | Büyük renk-kodlu rozet (yeşil=sürüş, kırmızı=dur, amber=bekleme) |
| **Sistem Sağlığı** | `/system_status` (ika_msgs/SystemStatus), `/autonomy_enable`, `/motor_feedback[4]` | Batarya %, BYS heartbeat, sensör sağlığı, otonomi izni, watchdog LED'leri |
| **Kamera** | `/camera/{front,aim,rear}/image_raw` (web_video_server MJPEG) | 3 sekmeli canlı görüntü |
| **Telemetri** | `/cmd_vel` (Twist), `/motor_feedback` (Float32MultiArray) | Anlık v/ω komutu + sol/sağ teker hızı |
| **Acil Durdurma** | `/fsm/command` = `stop` | Büyük kırmızı buton (yazılımsal e-stop, K2 latch mantığı) |
| **Mod / Komut** | `/fsm/command` (start_auto/start_manual/start_sprint/stop) | Mod seçim butonları |
| **Manuel Sürüş** | `/cmd_vel/manual` (Twist) | Ekran D-pad + klavye (WASD); arbiter yalnız MANUEL_MOD'da geçirir |
| **Olay Kaydı** | tüm komut/olaylar | Zaman damgalı log akışı |

## Mimari

```
Operatör PC (tarayıcı) ──ws──> rosbridge_websocket(:9090) ──> ROS 2 topic'ler
                       ──http─> web_video_server(:8080) ──> /camera/* MJPEG
                       ──http─> http.server(:8899) ──> index.html (statik)
        └── Wi-Fi köprüsü: Ubiquiti Loco M5, 5 GHz ──┘
```

## Güvenlik modeli
- GCS **salt görüntüleme + insan-elinde-yetki**; §7.7 BYS ile çelişmez.
- Manuel sürüş komutu yalnız FSM MANUEL_MOD'dayken arbiter'dan geçer.
- Ağ kesintisinde araç **fail-safe zincirine** düşer (teleop_bridge timeout →
  Teensy 200 ms watchdog → fren); operatör müdahalesi gerekmeden güvenli durur.
- **Not:** GCS'ten manuel *sürüş* için ELRS/CRSF gerçek entegrasyonu ayrı açık
  iş (denetim K7). Yazılımsal acil durdurma (`stop`) çalışır (K2).

## Kanıt kaydı → hakeme teslim (flash)

AKV videolarını hakeme teslim etme akışı (K9 kanıt paketi):

1. **Kayıt (operatör, GCS'ten):** GCS'teki **KANIT KAYDI · KAYIT BAŞLAT** butonuna
   bas → `/gcs/record`=true → `evidence_recorder` node'u AKV zincirini
   **timestamp'li** rosbag'e kaydeder (SSD'ye, `bag_dir`). Buton kayıt sürerken
   kırmızı yanıp söner. Yarış bitince tekrar bas → durur (bag temiz kapanır).
   > Alternatif (Berkant): `bash scripts/record_akv.sh` ile de kaydedilebilir.

2. **Export (yarış sonrası, flasha):**
   ```bash
   python3 scripts/export_evidence.py ~/ika_bags/kanit_<zaman> /media/ika/USB
   ```
   Üretir: her kamera için `.mp4` video + `etap_timeline.txt` (hakem "lazım olan
   yeri" videoda saniyesinden bulur) + `manifest.txt` (topic/Hz/süre) + ham
   `rosbag/`. USB'yi çıkarıp **doğrudan hakeme** verilir.

## AKV / KTR için yapılacaklar
- [ ] `gcs.launch.py`'yi Jetson'da çalıştırıp gerçek topic'lerle test et
- [ ] Layout ekran görüntüsünü `docs/diagrams/gcs_screenshot.png` olarak ekle (KTR'ye)
- [ ] `ika_msgs/SystemStatus` alan adlarını GCS'teki beklentilerle doğrula
- [ ] web_video_server ile 3 kamera akışını teyit et
