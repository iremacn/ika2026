# IKA 2026 — Simülasyon Test Planı (Gazebo)

> ⚠️ **GÜNCELLİK NOTU (2026-07-05):** Bu plandaki `sim_with_mock.launch.py`,
> `ika_parkur_demo.world`, `simulation/scenarios/*.py` (koni_slalom,
> rampa_dur_kalk, atis_sekansi, fsm_11_etap) ve ramp/cone/tabela/hedef modelleri
> **852bd52 ile silindi**. Mevcut sim: `spawn_ika_car.launch.py` +
> `sliding_obstacle.world` (parkur mesh'i + kayar engel + `ika_car_v2`).
> f03f6fb (2026-06-24) ile araç modeli sensörlü v2 oldu: 360° LIDAR `/scan` +
> 3 kamera `/camera/{front,aim,rear}/image_raw`. Bu doküman, senaryolar yeni
> sim'e port edilene kadar **tarihsel şablon** olarak okunmalı;
> checklist'lerdeki silinen dosya adımları koşturulamaz.

> **Hedef kitle:** Yasin (simülasyon sahibi) + ekip.
> **Amaç:** Gazebo'da neyi, neden, nasıl test edeceğimizi ve hangi makinede
> koşturacağımızı adım adım netleştirmek; AKV (20 Temmuz) için kanıt üretmek.
> İlgili: `docs/YARISMA_ISABET_RAPORU.md` (2026 şartname), `docs/ZINCIR_TEST_PLANI.md`
> (uçtan uca kanıt), `docs/YAZILIM_ENVANTERI.md` (kod haritası).

---

## 0. Önce: Neden simülasyon? Neden Gazebo? (felsefe)

Gerçek araç henüz tam hazır değil; ama otonomi yazılımı (perception → FSM →
Nav2 → kontrol) **şimdi** doğrulanmalı. İşte simülasyon tam burada devreye girer:

**Gazebo gerçek araç performansını KANITLAMAZ — yazılım mantığını ve
entegrasyonu kanıtlar.** Sorduğu soru: *"Gerçek araç olmadan, otonomi zinciri
baştan sona doğru çalışıyor mu?"* Asıl değeri budur.

Neden değerli:
- **Risksiz:** Yanlış FSM geçişi gerçek aracı duvara sürmez; sim'de sadece log.
- **Tekrarlanabilir:** Aynı senaryoyu 100 kez koş, sayısal pass/fail al.
- **Hızlı:** Saha kurulumu olmadan, dakikalar içinde koni/rampa/atış mantığını test et.
- **Erken:** Donanım gelmeden mimariyi (topic grafı, arbiter zinciri) doğrula.
- **AKV kanıtı:** Uçtan uca zincirin rosbag + rqt_graph çıktısını sim'de üret.

---

## 1. Önkoşul: HANGİ MAKİNE? (kritik)

| Makine | Gazebo Classic | Durum |
|---|---|---|
| **x86_64 Ubuntu 22.04 + GPU** | ✅ native + hızlı | **ÖNERİLEN sim makinesi** |
| arm64 (Apple Silicon Mac / Jetson / arm64 Ubuntu VM) | ❌ Classic apt'te YOK | Yalnız gz-sim portu (kısmi) çalışır, yavaş |

**Önemli bulgu:** Gazebo **Classic** arm64'te apt'te yoktur. Ekibin tüm cihazları
arm64 (Mac + Jetson) → **sim için bir x86_64 Linux makine şarttır.** Jetson gerçek
araç içindir, sim için değil. (Detay aşağıda "gz-sim portu".)

---

## 2. Kurulum (x86_64 Ubuntu 22.04 — önerilen yol)

```bash
# 1) ROS 2 Humble (kuruluysa atla)
sudo apt update && sudo apt install -y ros-humble-desktop

# 2) Sim + navigasyon bağımlılıkları
sudo apt install -y \
  ros-humble-gazebo-ros-pkgs ros-humble-navigation2 ros-humble-nav2-bringup \
  ros-humble-slam-toolbox ros-humble-robot-localization ros-humble-xacro \
  ros-humble-vision-msgs ros-humble-cv-bridge python3-colcon-common-extensions

# 3) Repo + build
git clone https://github.com/iremacn/ika2026.git ~/ika2026
cd ~/ika2026
rosdep install --from-paths src --ignore-src -r -y   # eksik bağımlılıklar
colcon build --symlink-install
source install/setup.bash
```

> Not: `sliding_obstacle` plugin (kayar engel) Gazebo **Classic** C++ plugin'idir;
> x86 + gazebo-dev ile derlenir. arm64'te derlenmez.

---

## 3. Çalıştırma — iki yol

### Yol A — Classic full stack (x86, ASIL TEST ORTAMI)
Tüm otonomi yığını: Gazebo + araç + GERÇEK YOLO algı (mock_perception kaldırıldı) + Nav2 + SLAM + FSM + atış (sim'de `mock_shoot` ile simüle).
```bash
cd ~/ika2026 && source install/setup.bash
ros2 launch ika_bringup sim_with_mock.launch.py
# otonom başlatma launch içinde 10sn sonra otomatik (autonomous:=true default)
```
Bu, **uçtan uca zinciri** ve **senaryoları** çalıştıran gerçek ortamdır.

### Yol B — gz-sim portu (arm64 uyumlu, GÖRSEL/KISMİ)
Bu oturumda başlattığımız yeni-Gazebo (Fortress) portu. Şu an **parkur mesh +
sürülebilir araç** (görsel) seviyesinde; sensör/Nav2 köprüsü (ros_gz) henüz YOK.
```bash
sudo apt install -y ros-humble-ros-gz
export IGN_GAZEBO_RESOURCE_PATH=$HOME/ika2026/simulation/gazebo/models
ign gazebo $HOME/ika2026/simulation/gazebo/worlds/ika_parkur_gz.world
# teleop: ign topic -t /cmd_vel -m ignition.msgs.Twist -p "linear:{x:1.0}"
```
> gz portu, arm64'te "parkuru gör + araç sür" sağlar. Tam otonomi testi için
> Yol A (x86 Classic) gerekir; gz'yi full parite'ye taşımak ros_gz bridge +
> sensör/plugin portu ister (gelecek iş).

---

## 4. NE test edilmeli (önem sırasıyla)

### 1) Uçtan uca otonomi zinciri — **EN DEĞERLİSİ (AKV için)**
```
/camera → /detections → /sign/command → /fsm/state → /cmd_vel/* → arbiter
        → /cmd_vel → /motor_cmd
```
- **Test:** Araç başlangıçtan bitişe FSM ile kendi kendine ilerliyor mu? Topic'ler birbirine bağlı mı?
- **Bilgi:** Mimarinin çalıştığının kanıtı — AKV videosunun belkemiği.

### 2) Yüksek puanlı etap mantığı (repodaki 4 senaryo scripti → JSON rapor)
| Senaryo | Test ettiği | Puan |
|---|---|---|
| `koni_slalom.py` | Araç konilere **değmeden** geçiyor mu | **50p** |
| `rampa_dur_kalk.py` | Rampada **dur + ≥2sn** tetikleniyor mu | 15p |
| `atis_sekansi.py` | Hedef tespit → nişan → atış **sekansı** | **50p** |
| `fsm_11_etap.py` | 11 etap **uçtan uca** geçiş | tüm akış |

### 3) Karar/FSM mantığı (kritik geçişler)
- IMU pitch → `RAMPA_MODU`
- Engel algılama → `ENGEL_ALGILAMA` → dur
- Tabela → hız limiti / etap geçişi
- Kayar engel **zamanlama** (bekle-geç)
- **Bilgi:** State makinesinin yanlış/eksik geçişlerini gerçek araç riski olmadan yakalar.

### 4) Nav2 + planlama davranışı
- Dar geçiş/koni'de costmap + **polygon footprint** (yeni eklendi — doğrula)
- Çarpma var mı, takılıyor mu, titriyor mu

---

## 5. Yasin'in ADIM ADIM yapacakları + kontrol listesi

**A. Ortam hazırlığı**
- [ ] x86_64 Ubuntu 22.04 makine (GPU'lu tercih) hazır
- [ ] §2 kurulum yapıldı, `colcon build` hatasız, 9/9 paket
- [ ] `colcon test` → 160/160 yeşil (gerçek ROS testleri)

**B. Sim ayağa kalkıyor mu**
- [ ] `ros2 launch ika_bringup sim_with_mock.launch.py` → Gazebo açıldı, araç spawn oldu
- [ ] `ros2 topic list` → /scan /odom /imu/data /camera/* /fsm/state /cmd_vel görünüyor
- [ ] `ros2 topic hz /scan` ve `/odom` → makul frekans (örn. /scan ~10Hz)
- [ ] `rqt_graph` → node'lar birbirine bağlı (kopuk/yetim topic yok)

**C. Uçtan uca zincir (AKV kanıtı)**
- [ ] FSM `start_auto` sonrası araç hareket ediyor (kendi kendine)
- [ ] `ros2 topic echo /fsm/state` → SERIT_TAKIP → TABELA → RAMPA → ATIS geçişleri görülüyor
- [ ] `/cmd_vel` yalnız **cmd_vel_arbiter**'dan yayınlanıyor (tek yetkili)
- [ ] `ros2 bag record` ile tüm zincir kaydedildi (AKV için)

**D. Senaryolar (yüksek puan)**
- [ ] `python3 simulation/scenarios/koni_slalom.py` → JSON: **0 çarpışma**
- [ ] `python3 simulation/scenarios/rampa_dur_kalk.py` → JSON: **dur+2sn** OK
- [ ] `python3 simulation/scenarios/atis_sekansi.py` → JSON: atış sekansı OK
- [ ] `python3 simulation/scenarios/fsm_11_etap.py` → JSON: tüm etaplar
- [ ] JSON raporlar `simulation/reports/` altında saklandı (kanıt)

**E. Nav2 davranışı**
- [ ] Koni slalom: araç konilere değmeden geçiyor (polygon footprint ile)
- [ ] Dar geçişte takılma/titreme yok

---

## 6. Simülasyonun KANITLAYAMADIKLARI (yine de gerçek araç/saha gerekir)

Sim'e fazla güvenip yanılmamak için — bunlar **yalnız sahada/gerçek donanımda** kanıtlanır:

| Sim YAPAMAZ | Nerede kanıtlanır |
|---|---|
| Gerçek YOLO doğruluğu/FPS | Jetson + gerçek kamera (sim kamerası gerçek görüntü değil) |
| Sensör gürültüsü/drift | Gerçek LIDAR/IMU/GPS (sim temiz) |
| Patinaj/çekiş (çakıl, eğim) | Gerçek zemin (sim fiziği ≠ gerçek) |
| Kalibrasyon (kamera intrinsic, LIDAR-kamera) | Donanım — İrem |
| Jetson VRAM/FPS (3 model+Nav2+SLAM) | Gerçek Jetson |
| micro-ROS UART latency | Gerçek Teensy |
| ELRS manuel sürüş | Gerçek kumanda + firmware |

**Özet:** Sim = **mantık + entegrasyon** kanıtı. Saha = **gerçek dünya
performansı** kanıtı. İkisi farklı, ikisi de gerekli.

---

## 7. Bilinen sim ↔ şartname uyumsuzlukları (DÜZELTİLECEK)

Sim'i koşturmadan önce/sırasında bu uyumsuzlukları düzeltin (şartname `docs/YARISMA_ISABET_RAPORU.md`):

| Bulgu | Sim | Şartname / Doğru | Etki |
|---|---|---|---|
| **Rampa açısı** | **14° (0.2449 rad)** | %45 = **24.5°** | 14° < FSM eşiği 15° → **RAMPA_MODU hiç tetiklenmez!** Önce bunu düzelt |
| Koni boyu | ~35 cm | **75 cm** | LIDAR/YOLO algı yüksekliği |
| Hedef halkalar | r 2/2/12.5 cm | r **3/6/9 cm** | Atış puanlama bölgeleri |
| Etap numaraları | koni=5, engel=6 | kayar engel=5, **koni=6** | World yorumları ters |
| Demo world başlık | "6-sınıf" (ADR-002) | ADR-004 (17 sınıf) | Eski referans |
| Eksik etaplar | su/çakıl/yan eğim/tümsek/dik engel/hızlanma yok | 11 etap | Demo basitleştirilmiş; full parkur için ekle |

> **İlk düzeltme:** `simulation/gazebo/models/ramp/model.sdf` pitch 0.2449 → 0.4276
> rad (%45) **+** rampa konum/yükseklik geometrisini yeniden hesapla. Sonra
> `rampa_dur_kalk.py` anlamlı sonuç verir.

---

## 8. AKV kanıt üretimi (20 Temmuz — en değerli çıktı)

Sim'de üret + kaydet:
```bash
# Uçtan uca zincir kaydı:
ros2 launch ika_bringup sim_with_mock.launch.py enable_rosbag:=true
# Ayrı terminalde frekans/latency:
ros2 topic hz /detections ; ros2 topic hz /cmd_vel ; ros2 topic hz /motor_cmd
rqt_graph   # ekran görüntüsü al
```
AKV için toplanacak kanıt:
- [ ] rosbag (tüm zincir) + `rqt_graph` ekran görüntüsü
- [ ] Her topic Hz + uçtan uca latency tablosu
- [ ] Koni temassız + rampa dur+2sn + atış sekansı (sim videosu)
- [ ] 4 senaryo JSON raporu

---

## 9. "Bitti" kriterleri (sim tarafı yarış-hazır)

- [ ] `colcon build` 9/9 + `colcon test` 160/160 (gerçek ROS)
- [ ] `sim_with_mock` ile araç uçtan uca FSM ile parkuru tamamlıyor
- [ ] 4 senaryo JSON'u **pass**
- [ ] Rampa açısı %45'e düzeltildi + RAMPA_MODU tetikleniyor
- [ ] AKV zincir kanıtı (rosbag + rqt_graph + Hz/latency) çekildi
- [ ] cmd_vel arbiter tek-yetkili doğrulandı

> Bunlar yeşilse: **mimari + entegrasyon sim-kanıtlı.** Geri kalan (algı
> doğruluğu, kalibrasyon, Jetson FPS, patinaj, ELRS) **saha** işidir — bkz.
> `docs/AKV_GOREV_PLANI.md`.
