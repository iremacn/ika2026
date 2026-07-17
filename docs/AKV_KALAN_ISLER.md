# IKA 2026 — AKV Öncesi KALAN İŞLER

> **Kaynak:** AKV Saha-Hazırlık Denetimi (docs/raporlar/AKV_SAHA_HAZIRLIK_DENETIMI_2026-07-12.md)
> **Tarih:** 2026-07-13 · **HEAD:** main (K1/K2/K3/Ö20/Ö25 merge edildi) · **AKV'ye:** 7 gün
>
> Bu doküman denetimde bulunan ve **HENÜZ KAPATILMAMIŞ** işleri listeler.
> Bu oturumda tamamlananlar için: `docs/AKV_TAMAMLANAN_ISLER.md`.

## Özet Sayım

| Kategori | Açık | Not |
|---|---|---|
| KRİTİK (K) | 6/9 | K1/K2/K3 kapandı; K4-K9 açık |
| YENİ KRİTİK (YK) | 4/5 | YK4 (Ö25 ile) kapandı; YK1/YK2/YK3/YK5 açık |
| ÖNEMLİ (Ö) | ~28 | Ö20/Ö25 kapandı |
| İYİLEŞTİRME | ~15 | Yarışma sonrası |
| Takım kararı bekleyen | 5 | Aşağıda ayrı bölüm |

**Neden hepsi yapılmadı (3 engel sınıfı):**
- **[KARAR]** takım kararı gerektirir — tek taraflı uygulanamaz.
- **[ROS]** ROS/sim/launch runtime doğrulaması gerektirir (denetçi makinesinde ROS yok).
- **[DONANIM]** gerçek araç / Jetson / osiloskop gerektirir.

---

## 1. KRİTİK — AKV'yi / araç güvenliğini tehdit eder

### K4 — Gerçek-araç Nav2 arbiter'ı baypas ediyor + map→odom çift yayıncı
- **Nerede:** `src/ika_navigation/launch/navigation.launch.py:85` (tek SetRemap), `src/ika_sensor/launch/sensors.launch.py:113-121` (map-EKF koşulsuz), `src/ika_navigation/config/slam_params.yaml:16`
- **Fix:** `nav2_sim_static.launch.py`'deki iki-SetRemap desenini `navigation.launch.py`'ye taşı; SLAM/AMCL koşusunda `ekf_filter_node_map`'e `publish_tf:=false`.
- **Doğrulama:** Jetson'da `ros2 topic info /cmd_vel -v` (tek yayıncı=arbiter) + `tf2_echo map odom` (tek yayıncı).
- **Engel:** [ROS] — kod yazılabilir ama Jetson canlı doğrulaması şart. **Sahip:** Yasin + İrem · **Efor:** 30dk kod + 2sa TF + Jetson

### K5 — Sprint durma marjı kanıtsız + hız zinciri sim≠gerçek
- **Nerede:** `src/ika_fsm/ika_fsm/fsm_node.py:205-219`, `src/ika_control/config/control_params.yaml:6,13`, `firmware/teensy/include/config.h:105`
- **Fix:** Sprint gerçek hızını KARARLAŞTIR (5.5 mi 3.0 mı); arbiter clamp'ini state-bazlı yap; control_params + teleop + firmware limitini birlikte hizala; durma marjını 30m çizgisine göre hesapla.
- **Engel:** [KARAR]+[DONANIM] — hız hedefi kararı + motor fiziği + saha durma ölçümü. **Sahip:** Yasin + M. Emin + Berkant · **Efor:** yarım gün + saha

### K6 — velocity_smoother yapılandırılmamış (sim hız zinciri belirsiz)
- **Nerede:** `src/ika_navigation/config/nav2_params.yaml` (bölüm yok)
- **Fix:** `velocity_smoother` bölümü ekle (max_velocity etap tavanına); speed_limit_adapter smoother'ı da güncellesin.
- **Doğrulama:** Sim'de `ros2 topic echo /cmd_vel/navigation` ile fiili tavanı ölç.
- **Engel:** [ROS] — sim ölçümü şart. **Sahip:** Yasin · **Efor:** 1sa + sim ölçümü

### K7 — ELRS/CRSF manuel sürüş firmware'de yok ⚠️ EN KRİTİK TAKVİM RİSKİ
- **Nerede:** `firmware/teensy/src/main.cpp` (RC girişi yok), `docs/AKV_GOREV_PLANI.md:88`
- **Fix:** CRSFforArduino ile Teensy Serial alıcı + kanal eşleme + failsafe→fren. Ara çözüm: geçici kablolu/joystick teleop → `/cmd_vel/manual`.
- **Engel:** [DONANIM] — RF alıcı + saha. **AKV puanının ~yarısı manuel koşu.** Plan P0-1 son tarihi (2 Temmuz) 11 gün aşıldı. **Sahip:** M. Emin · **Efor:** 3-5 gün

### K8 — Gerçek araç IMU/GPS sürücü node'ları yok
- **Nerede:** `src/ika_sensor/ika_sensor/` (yalnız sensor_health_node.py), `src/ika_sensor/launch/sensors.launch.py`, `ekf.yaml:48,107`
- **Fix:** BNO085 (bno08x) + ZED-F9P (ublox_gps/nmea_navsat) sürücülerini sensors.launch.py'ye ekle; `/imu/data`+`/gps/fix` Hz kanıtı + tf2_echo yakınsaması.
- **Engel:** [DONANIM] — IMU'suz otonom startup sensör-check geçmez, rampa pitch + dual-EKF çalışmaz. **Sahip:** İrem · **Efor:** 2-3 gün

### K9 — AKV kanıt paketi 7/8 boş (AKV'nin çıktısı bu!)
- **Nerede:** `docs/kanitlar/` (yalnız tf frames PDF), `docs/ZINCIR_TEST_PLANI.md`
- **Fix:** Her sim/Jetson provasında `record_chain_test.sh` ile rosbag + hz_log + rqt_graph + tegrastats üret; `docs/kanitlar/<tarih>/` altına arşivle. (Runbook §6.)
- **Engel:** [ROS]+[DONANIM] — gerçek koşu gerektirir. **Sahip:** Metehan + Yasin · **Efor:** prova başına yarım gün

---

## 2. YENİ KRİTİK (472ac8c delta'sında bulundu)

### YK1 — /odom 50 Hz RELIABLE 460800 seri hattını satüre ediyor → spurious watchdog fren
- **Nerede:** `firmware/teensy/src/main.cpp:347-387` (odom+feedback 50 Hz, kovaryans=0), `config.h:139-140`
- **Fix:** `ROS_PUBLISH_HZ` ~20'ye indir; /odom için BEST_EFFORT QoS; kovaryans diyagonaline sabit koy.
- **Doğrulama:** `ros2 topic bw /odom` + motor_cmd gidiş-dönüş gecikmesi ölçümü.
- **Engel:** [DONANIM] — firmware config + seri hat ölçümü. **Sahip:** M. Emin + İrem · **Efor:** config + saha

### YK2 — Sim rampa "başarısı" fiziksel fren kanıtı değil (wheel_brake maskeliyor)
- **Nerede:** `simulation/gazebo/plugins/wheel_brake/src/wheel_brake_plugin.cpp:101-125` (koşulsuz kilit)
- **Fix:** Gerçek %45 rampada NC fren tutma torkunu ölç; yetersizse mekanik/fren revizyonu.
- **Engel:** [DONANIM] — gerçek eğim testi. **Sahip:** Yasin + M. Emin · **Efor:** saha

### YK3 — İniş rampasında Nav2 direksiyonu devre dışı (sabit 1.0 m/s + angular.z=0)
- **Nerede:** `src/ika_fsm/ika_fsm/fsm_node.py` _handle_rampa iniş dalı (~2100-2166)
- **Fix:** İnişte /route eksenine P-yaw düzeltmesi ekle (kayar engel hizalamasındaki mantığı yeniden kullan).
- **Engel:** [ROS]+[DONANIM] — kod + sim/saha doğrulaması. **Sahip:** Berkant + M. Emin · **Efor:** yarım gün + saha

### YK5 — Kritik düğümlerde respawn yok + micro-ROS soğuk-açılış yarışı (= Ö26)
- **Nerede:** tüm launch (respawn yok), `src/ika_control/launch/control.launch.py:64` (`/dev/ttyACM0` hardcoded)
- **Fix:** Kritik düğümlere `respawn=true` + `on_exit`; agent'a `DeclareLaunchArgument('device')` + udev by-id kuralı + device-wait.
- **Engel:** [ROS] — launch runtime doğrulaması + hangi düğümler kararı. **Sahip:** Metehan + M. Emin · **Efor:** 1-2sa

---

## 3. ÖNEMLİ — AKV öncesi düzeltilmeli (sahibe göre)

### Berkant (FSM / atış)
- **Ö1** Tek-frame YOLO flicker → aynı hedefe 4.+ atış (`fsm_node.py:1070-1072`). [ROS] *1-2sa*
- **Ö2** ATIS_MODU'da etap kilidi yok → yanlış yerde atış (`fsm_node.py:1493-1494`). [ROS] *1sa*
- **Ö3** Disarm anında ROS lazeri kapatmıyor (`shooting_node.py:125-127`). [ROS] *30dk*
- **Ö5** Rampa dur-kalk çıkış eşiği 7.5° vs diyagram 5° (kalan sapma; durma kısmı düzeldi). [KARAR] *2sa*
- **Ö6** Watchdog geçici tetiklenince fren yapışkan, koşu ortasında bırakılmıyor (`main.cpp:609`, `fsm_node.py`). [ROS] *2sa*

### M. Emin (kontrol / firmware / seri)
- **Ö4** Firmware lazer 1.3s cutoff retriggerable (`main.cpp:172-173`). [DONANIM] *30dk+test*
- **Ö7** `tune_pid.py` mesaj tipleri firmware ile uyumsuz (Float64/Twist vs Float32MultiArray) → PID tuning aracı çalışmaz (`tune_pid.py:137-147`). [ROS] *2sa*
- **Ö8** micro-ROS agent reconnect state-machine yok (`main.cpp:433-445`). [DONANIM] *1gün*
- **Ö10** Motor/encoder polarite (invert) parametreleri yok (2026-05-16 P1.13). [DONANIM] *3sa+tezgah*

### Hikmet (algılama / model)
- **Ö11** best-3.pt sürüm/sınıf-index driftı: repo 14 sınıf, dosya 15 sınıf → `.engine` names okunamazsa target tespiti bozulur. [KARAR] *1sa* — bkz. Takım Kararları
- **Ö12** Sınıf listesi tek-kanon değil (ADR-004/dataset/node 15 ↔ config/launch 14). [KARAR] *1sa*
- **Ö13** Kalibrasyon tüketicisi yok; sign_reader sim focal 293px'e düşüyor (`cameras.launch.py`, `sign_reader_node.py:89`). [DONANIM] *1gün*
- **Ö14** Model yolları relative → yanlış CWD'den perception sessizce ölü (`yolo_detector_node.py:230-244`). [ROS] *30dk*
- **Ö15** lane_detector gerçek zincirde ilk kez sahada; kalibrasyonsuz sanal duvar (`lane_detector_node.py:127-133`). [DONANIM] *2sa*

### Yasin (navigasyon / sim)
- **Ö16** moving_obstacle_tracker + LIDAR konumu sim↔gerçek kayması (sim 0.38/0.24, URDF 0.0/0.40) (`perception.launch.py:44-48`). [DONANIM] *1sa+ölçüm*
- ~~**Ö17** fsm_from_yolo modunda obstacle_cloud çift yayıncı~~ → **GEÇERSİZ (2026-07-16)**: mock_perception kaldırıldı ve `_yolo` gözlem-kanalı/`fsm_from_yolo` ayrımı silindi; gerçek YOLO tek algı kaynağı olarak canonical topic'lere yayınlar (çift yayıncı yok).
- **Ö18** nav2_route_follower geç-yanıt yarışı + makineye-özel fallback yol (`nav2_route_follower.py:156-242`). [ROS] *1sa*

### İrem (sensör / EKF)
- **Ö19** Gerçek EKF two_d_mode:false ama Z ölçümü yok → 3D'de Z kayar (`ekf.yaml:27,86`). [KARAR]+[DONANIM] *30dk+drift*

### Metehan (bringup / CI / doküman)
- **Ö22** Güvenlik-kritik firmware testleri CI'da hiç koşmuyor (`build.yml` pio adımı yok). [ROS] *2sa* — native env + test gerekir
- **Ö23** Kritik zincirde testsiz halkalar: yolo/sign_reader/moving_obstacle/tüm ika_bringup; launch_testing yok. [ROS] *1gün*
- **Rosbag sabit `-o ika_recording`** → ikinci boot "already exists" (`robot.launch.py:173`). [ROS] *15dk*
- **monitor_system.py** sahada yanıltıcı (Hz/disk/süreç izlemiyor). [ROS] *2sa*
- **CODEOWNERS 3 placeholder handle** (@hikmet/@berkant/@muhammedemin) → reviewer routing kırık. [KARAR] *15dk*
- **Branch protection** (kırmızı-CI-main engeli) → **repo sahibi (iremacn) kurmalı.** [KARAR]

---

## 4. TAKIM KARARI BEKLEYEN (kod yazmadan önce karar şart)

| Karar | Seçenekler | Sahip |
|---|---|---|
| **Model: 14 mi 15 sınıf?** (Ö11/Ö12/Ö24) | (a) config'e slider geri ekle / (b) 14-sınıf modeli deploy et — ADR-003 kararı | Hikmet |
| **Sprint gerçek hız** (K5) | 5.5 m/s (control/firmware limit yükselt) mi, 3.0 m/s (FSM param düşür) mi | Yasin + M. Emin |
| **STAGE_SPEED etap-4/7** | Etap-4 tümsek mi dik engel mi (şartname/saha tabela dizilimi) | Berkant + Yasin |
| **EKF 2D/3D** (Ö19) | Gerçek araç two_d_mode true mu false mu (rampa pitch vs Z drift) | İrem |
| **CODEOWNERS handle'ları** | @hikmet/@berkant/@muhammedemin gerçek GitHub kullanıcı adları | Metehan |

---

## 5. İYİLEŞTİRME (yarışma sonrası)
Servo PID anti-windup; FSM ölü atış parametreleri; micro-ROS rclc dönüş kontrolü (RCCHECK); tracker ego-hareket telafisi; lane IPM; GPS FromLL doğrulaması; export_tensorrt bayat örnek; audit_classes çalışmıyor + labels.csv 0 bayt; ultralytics AGPL notu; 20MB chasis.stl plain blob; YAZILIM_ENVANTERI sayaç driftleri; CLAUDE.md bayat notlar; simulation/gazebo/README wheel_brake eksik; arm64 skip komutu (wheel_brake ekle).

---

## 6. SAHADA DOĞRULANACAKLAR (AKV provası kontrol listesi)

**Güvenlik/firmware (M. Emin):**
- [ ] Osiloskop: lazer 1.3s kesme, watchdog→fren ≤200ms, HW watchdog ~1.0s reset
- [ ] BYS bağımsızlık: RF/Jetson/Teensy/buton ayrı ayrı kesme
- [ ] Watchdog fren %45 eğimde tutuyor mu (NC tork)
- [ ] Motor/encoder polarite krikoda kabul testi
- [ ] micro-ROS agent restart sonrası oturum geri geliyor mu

**Sensör/nav (İrem/Yasin):**
- [ ] 3 kamera intrinsic + LIDAR-kamera extrinsic (reprojection <0.5px)
- [ ] IMU sürücü QoS uyumu (/imu/data RELIABLE)
- [ ] tf2_echo map→odom tek yayıncı; dual-EKF yakınsama
- [ ] Gerçek LIDAR montaj ofseti → URDF + tracker eşitle
- [ ] scan_pitch_gate gerçek araçta açılmalı mı
- [ ] Sim'de /cmd_vel/navigation hız tavanı ölçümü (K6)

**Parkur/hız (Yasin/Berkant):**
- [ ] 30m hızlanma + 10m durma gerçek ölçüm
- [ ] Sprint azami hız + 11_end sonrası durma mesafesi
- [ ] STAGE_SPEED etap-4 tabela eşleşmesi
- [ ] Rampa %45 çıkış/iniş 2'şer sn duruş + geri kaymadan kalkış
- [ ] Şanlıurfa GPS waypoint koordinatları (hâlâ placeholder)
- [ ] cone/barrier gerçek TP oranı (kendi fotoğrafları)

**Jetson/model (Hikmet/Metehan):**
- [ ] 3 TensorRT .engine + Nav2+SLAM eşzamanlı VRAM/FPS/sıcaklık (tegrastats)
- [ ] Jetson best-3 SHA256 = beyan edilen model mi
- [ ] FSM 20 Hz döngüsü tam yük altında 0.05s tutuyor mu
- [ ] Docker imaj build (Jetson hedefiyle tutarlı)

---

*Bu liste denetim raporundaki (docs/raporlar/AKV_SAHA_HAZIRLIK_DENETIMI_2026-07-12.md)
açık bulguların operasyonel özetidir. Öncelik sırası için rapor §7'ye bakın.*
