# ADR-003: moving_obstacle YOLO Sınıfı Değil, LIDAR Tracking + Foundation Model Doğrulaması

> **REVİZE EDİLDİ — 2026-05-02**: ADR-004 ile gevşetildi (a şıkkı: çift kayıt).
> Hikmet'in eğittiği `best-3.pt` modelinde `slider` (= moving_obstacle Türkçe karşılığı) **var**. Çıkarmadık — kamera redundant validation olarak kullanılıyor.
> - **LIDAR primary** kararı korunur (`moving_obstacle_tracker.py` Kalman + DBSCAN).
> - **Kamera secondary**: `slider` YOLO sınıfı `OBSTACLE_CLASSES`'a eklendi, Nav2 costmap'e ek kayıt yayar (LIDAR tracker çıktısıyla birlikte).
> - Gerekçe: Bedava güvenilirlik artışı — LIDAR FOV dışı / occlusion durumunda kamera doğrulama; her iki sensör aynı anda fail ederse zaten emniyet zinciri devreye girer.
>
> NanoOWL ikincil katmanı bu revizyonda **opsiyonel** kalır (Jetson 8GB bellek baskısı için aktivasyon koşullu).

**Durum**: Revised by ADR-004 (2026-05-02). Orijinal kabul: 2026-04-29.
**Tarih**: 2026-04-29
**Karar veren**: Metehan (takım lideri)
**Bağlam**: Sprint B — moving_obstacle dataset toplama planlaması
**Üst-üste**: ADR-001 (tek YOLO modeli), ADR-002 (6 sınıf — bu ADR ile **5 sınıfa** düşer)

## Bağlam

ADR-002 sınıf listesinde `moving_obstacle` (§6.8 kayar engel: 1m genişlik, ±20 cm/s yatay hareket) YOLO sınıfı olarak tanımlandı. Sprint B dataset toplama hazırlığında 4 kritik fiziksel/mimari problem ortaya çıktı:

1. **Hareket bilgisi tek kareden çıkarılamaz**. 30 FPS kamerada ±20 cm/s hız iki kare arası ~0.7 cm yer değiştirme demek. Motion blur sıfır, "bu obje hareketli" bilgisi tek görüntüden çıkarılamaz — temporal/füzyon zorunlu.
2. **Görsel olarak `barrier`'dan ayırt edilemez**. Şartname §6.8 sadece "1m genişlik" diyor; geometri detayı yok. Mock-up kontrplak levha = `barrier` ile aynı görüntü. YOLO sınıflandırması yapay bir ayrım üretir.
3. **Şartname geometrisi LIDAR için ideal**: 1m levha @ 5m mesafe RPLIDAR S2 360°/0.225° resolution'da ~50 nokta. ±20 cm/s velocity 2 LaserScan frame'de (10 Hz) tespit edilir.
4. **Dataset toplama maliyeti yüksek**: kontrplak imalat + saha foto çekim (240) + video frame extract (150) + Roboflow etiketleme (1500 augmented) + Colab eğitim = 1 hafta + fiziksel iş.

## Karar

`moving_obstacle` **YOLO sınıfı olmaktan çıkarılır**. Algılaması 3 katmanlı sensor füzyonu ile yapılır:

### Birincil: LIDAR Cluster + Kalman Tracking
- RPLIDAR S2 LaserScan → DBSCAN cluster → Kalman tracker → velocity vector
- Filtre: `0.1 m/s < |velocity| < 0.5 m/s` AND `0.8m < cluster_width < 1.2m` → moving_obstacle teyit
- Hazır referans: [`harmony-eu/obstacle_detector_2`](https://github.com/harmony-eu/obstacle_detector_2)
- Çıktı topic: `/perception/moving_obstacle` (geometry_msgs/PoseStamped + velocity)

### İkincil (opsiyonel): Foundation Model Zero-Shot
- NanoOWL (NVIDIA, OWL-ViT TensorRT) — text prompt "moving panel"
- ROS 2 paketi: [`NVIDIA-AI-IOT/ROS2-NanoOWL`](https://github.com/NVIDIA-AI-IOT/ROS2-NanoOWL)
- Sadece FSM Aşama 6'da aktive (bellek baskısı yönetimi — Orin Nano 8GB)
- Görev: LIDAR teyidini görsel ile çapraz doğrulama

### Sigorta: Gazebo Sentetik Dataset
- `simulation/gazebo/models/sliding_box/` zaten mevcut
- Ground-truth bbox publisher plugin + `scripts/gazebo_synth_dataset.py` ile 1000 frame otomatik annotation export
- Hazır beklesin — gerekirse YOLO 6. sınıf'a geri dönüş kolay

```yaml
# datasets/ika_dataset.yaml — 5 sınıfa düşüyor (moving_obstacle çıkıyor)
nc: 5
names:
  0: cone              # §6.7
  1: stage_sign        # §6.2
  2: stop_sign         # §6.10
  3: target            # §6.9
  4: barrier           # §6.1
# moving_obstacle (§6.8) — LIDAR + Kalman tracker (ADR-003)
```

## Gerekçe

| Kriter | YOLO sınıfı (Yol A) | LIDAR tracking (Yol B, **kabul**) |
|---|---|---|
| Şartname geometrisi uyumu | Düşük (görsel ayırt edilemez) | **Yüksek** (1m yatay LIDAR'a ideal) |
| Hareket bilgisi | Dolaylı (frame-to-frame YOLO+ByteTrack) | **Doğrudan** (Kalman velocity vector) |
| Dataset maliyeti | Yüksek (1 hafta + fiziksel imal) | **Sıfır** |
| Jetson Orin Nano FPS | YOLO 60 FPS (4 sınıf eklenince zorlanır) | LIDAR 10 Hz native, **CPU yükü minimal** |
| KTR'de savunma | "moving_obstacle eğittik, mAP %85" | "Sensor füzyonu — geometri+hareket beraber" |

## Sonuçlar

**Pozitif**
- Dataset toplama maliyeti elimine (kontrplak imal 0, foto 0, etiket 0)
- Hareket bilgisi LIDAR velocity'den **doğrudan** — tek karede algılanır
- Şartname geometrisi (1m + ±20 cm/s) LIDAR için ideal
- ADR-002 felsefesi (sınıf inflation yerine sensor füzyonu) ile tutarlı — `person` çıkarma argümanının aynısı
- KTR §3 (algılama) + §7 (sensor füzyonu) bölümlerinde güçlü savunma
- Jetson 8GB bellek baskısı azalır (5 sınıflı YOLO + opsiyonel NanoOWL Aşama-6)

**Negatif / Risk**
1. **TYF tutarsızlığı**: TYF + ADR-002 6 sınıf vaat ediyordu, şimdi 5 (YOLO için).
   → **Azaltma**: KTR §5'te ADR-003 referansı + tablo: "moving_obstacle YOLO yerine LIDAR; gerekçe geometri uyumu + hareket bilgisi". ADR-002'deki person argümanının kardeşi.
2. **Görsel sınıflandırma yok**: Şartname "obje türü" sorduğunda bbox cevabı YOLO'dan değil LIDAR'dan gelir.
   → **Azaltma**: NanoOWL ikincil — Aşama 6'da text prompt "sliding panel" çift teyit.
3. **LIDAR tracker bug riski**: Yeni node, saha test'siz.
   → **Azaltma**: `harmony-eu/obstacle_detector_2` battle-tested ROS 2 paketi vendor edilir; saha test Sprint C (8-15 May).
4. **Kayar engel görünmediğinde** (örn. yokuş ardından): LIDAR FOV dışında.
   → **Azaltma**: Şartname §6.8 etap 6'da statik konum, FSM zaten beklediği konumdan haberdar.

## Alternatifler (reddedildi)

- **Yol A: Klasik YOLO eğitimi** — 1 hafta + fiziksel imal + sınıf görsel olarak `barrier`'dan ayırt edilemiyor. Reddedildi.
- **Yol 2: Public dataset + transfer learning** — Sınıf eşleşmiyor, "moving" bilgisi public dataset'lerde annotated değil. Reddedildi.
- **Yol 3: Saf foundation model (NanoOWL primary)** — Orin Nano 8GB'da 5 sınıflı YOLO ile paralel çalışınca FPS marjinal (15-25). Birincil değil ikincil olur. Reddedildi.
- **Yol 4: Saf LIDAR (NanoOWL'siz)** — Görsel teyit yok, KTR §3 (algılama) bölümü zayıf görünür. Yol 5 (hibrit) tercih edildi.

## Uygulama

| Adım | Dosya | Sahip |
|---|---|---|
| 1 | `src/ika_perception/ika_perception/moving_obstacle_tracker.py` (yeni node) | Yasin + İrem |
| 2 | `src/ika_perception/setup.py` entry point | Metehan |
| 3 | `src/ika_perception/launch/perception.launch.py` node ekle | Metehan |
| 4 | `src/ika_perception/config/perception_params.yaml` parametreler | Metehan |
| 5 | `datasets/ika_dataset.yaml` 6→5 sınıf | Hikmet |
| 6 | `scripts/gazebo_synth_dataset.py` (sigorta dataset) | Yasin |
| 7 | KTR §3 + §5 + §7 ADR-003 referansı | Metehan + Yasin |
| 8 | Saha test (Sprint C, 13 May) | Yasin + Hikmet |

## Bağlı dökümanlar

- `docs/decisions/ADR-001-single-yolo-model.md` — tek model
- `docs/decisions/ADR-002-spec-driven-class-list.md` — 6 → 5 sınıfa revize (bu ADR ile)
- `datasets/ika_dataset.yaml` — 5 sınıfa düşürülecek
- `src/ika_perception/ika_perception/moving_obstacle_tracker.py` — yeni node
- `simulation/gazebo/models/sliding_box/` — Gazebo sentetik kaynağı
- KTR §3, §5, §7 — algılama + algoritma + sensor füzyonu bölümleri
- Şartname §6.8 — kayar engel tanımı
