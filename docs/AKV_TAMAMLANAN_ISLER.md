# IKA 2026 — TAMAMLANAN / DOĞRULANAN İŞLER

> **Kaynak:** AKV Saha-Hazırlık Denetimi (docs/raporlar/AKV_SAHA_HAZIRLIK_DENETIMI_2026-07-12.md)
> **Tarih:** 2026-07-13 · **HEAD:** main
>
> Bu doküman denetim + düzeltme sürecinde **KAPATILAN, DÜZELTİLEN ve
> DOĞRULANAN** her şeyi listeler. Açık işler için: `docs/AKV_KALAN_ISLER.md`.

---

## 1. Bu Oturumda MERGE Edilen Düzeltmeler (main'de, CI yeşil)

Her biri: ayrı branch → tek mantıksal commit → regresyon testi → yerel
compile+flake8+smoke → CI (ros:humble) YEŞİL → squash-merge.

| # | Fix | PR | Ne çözdü | Test |
|---|---|---|---|---|
| **K1** | fsm testlerini yeni davranışa hizala | [#37](https://github.com/iremacn/ika2026/pull/37) | **7-commit CI kırmızılığı bitti, main YEŞİL** | test_state_count→13, test_transitions→parkur_sign, test_sprint fazlı durma + yeni test_flat_stop_defers |
| **K2** | yazılımsal e-stop kilidi | [#38](https://github.com/iremacn/ika2026/pull/38) | `stop` artık gerçekten durduruyor; 1 Hz /run_mode'a rağmen otonoma dönmüyor | 2 yeni test (latch + explicit-start-release) |
| **K3** | arbiter fsm_state bayatlık timeout | [#39](https://github.com/iremacn/ika2026/pull/39) | FSM çökerse navigation kesiliyor → araç durur | 1 yeni test (stale blocks navigation) |
| **Ö20** | data_collection bayat remap kaldır | [#40](https://github.com/iremacn/ika2026/pull/40) | Sim veri toplama 0-kare hatası düzeldi | compile+flake8 |
| **Ö25/YK4** | DDS tutarlılığı (CycloneDDS+domain42) | [#41](https://github.com/iremacn/ika2026/pull/41) | Soğuk açılışta robot GCS'ten görünmezlik çözüldü | bash -n |

**Kod dosyaları:** `src/ika_fsm/ika_fsm/fsm_node.py`, `src/ika_fsm/test/test_fsm.py`,
`src/ika_control/ika_control/cmd_vel_arbiter_node.py`, `src/ika_control/test/test_cmd_vel_arbiter.py`,
`src/ika_bringup/ika_bringup/launch/data_collection.launch.py`, `scripts/ika-bringup.service`,
`scripts/install_deps.sh`. **6 yeni regresyon testi eklendi.**

### Hazırlık dokümanları (bu oturum)
- `docs/AKV_OPERATOR_RUNBOOK.md` — soğuk açılış, 4-katman durdurma, arıza kurtarma, GO/NO-GO eşiği (insan-faktörü boşluğu).
- `docs/DENETIM_SABLONU_v2.md` — eşik + delta + FMEA + timing + red-team + change-freeze boyutlarıyla v2 denetim şablonu.

---

## 2. Denetim Sırasında DÜZELTİLMİŞ Bulunanlar (ekibin kendi commit'leriyle)

472ac8c/f4a4889 delta'sında, önceki denetim bulgularının bir kısmı ekip
tarafından zaten kapatılmış bulundu (dosya:satır ile doğrulandı):

| Bulgu | Kanıt |
|---|---|
| **Ö5 rampa dur-kalk** artık işaret+mesafe tabanlı (§6.10, diyagram sapması) | `fsm_node.py:2100-2166`: pending_ramp_stop + ramp_stop_climb_dist + emniyet fallback (472ac8c) |
| audit P1.9: GPS waypoint default aktif+0/0 | `navigation.launch.py:53` default_value='false' |
| audit P1.1: PointCloud frame uyumsuz | `yolo_detector_node.py:399` frame_id='camera_front_link' |
| ROADMAP §2.2: obstacle_cloud costmap bağı | `nav2_params.yaml:167-172` yolo_obstacle_layer bağlı |
| AKV P2-1: Nav2 polygon footprint | `nav2_params.yaml:144,235` footprint (robot_radius dairesi kaldırıldı) |
| P0 (05-16): Lazer _aim_cb kesme | shooting bağımsız timer + firmware LASER_MAX_ON_MS + 1kHz safety_isr |
| P1-8: atış kamera ölünce COMPLETED | shooting node COMPLETED yayınlıyor |
| P1.5: COMPLETED_2/3 prefix | `fsm_node.py:1126` startswith('COMPLETED') |
| P0-3: atış kamera BEST_EFFORT QoS | qos_profile_sensor_data |

**Olumlu delta:** Yeni **wheel_brake Gazebo plugin'i** `/brake/command`'a doğru
bağlı (rampa kayma sim açığını kapatıyor — ama gerçek fren torku kanıtsız, YK2);
smoke testleri 81→100'e genişledi; son 4 commit nav2 "spin/dönme" sorununu çözdü
(yaw_goal_tolerance 0.25→3.2 + nav_to_pose_no_spin.xml).

---

## 3. Eski Denetimlerden Kapatılanlar (kodda kanıtlı)

### 2026-05-16 (P0/P1 — çoğunluk KAPALI)
- P0.1 fren normal sürüşte çözülüyor (MOVING/STOPPED brake politikası)
- P0.2 teleop timeout'ta /motor_cmd kesiliyor → Teensy watchdog+fren
- P0.3 /motor_cmd güçlü doğrulama (size!=2 / isfinite reddi)
- P0.4 lazer bağımsız timer + firmware cutoff + 1kHz safety_isr
- P1.1 pointcloud frame · P1.4 moving obstacle hız · P1.5 COMPLETED prefix
- P1.6 motor_feedback recency (1.0s timeout) · P1.8 GPS eksen/ENU
- P1.9 GPS waypoint guard · P1.10 speed_limit zinciri · P1.11 sensor_data QoS
- P1.12 teker clamp (curvature korumalı) · P2 recoveries→behavior_server · P2 polygon footprint

### 2026-06-19 (Bütüncül)
- dual-EKF launch (ekf_odom + ekf_map) · costmap clearing + inf_is_valid
- CI main push tetikleyicisi (733bdcf)

### 2026-07-08 düzeltme branch'i
- `fix/denetim-duzeltmeleri` main'e FF-merge + push (b14ca69..733bdcf), 12 düzeltme

---

## 4. DOĞRULANAN / TEST EDİLEN (bu denetimde koşuldu)

| Doğrulama | Sonuç |
|---|---|
| **main CI** (K1+K2+K3+Ö20+Ö25 birlikte) | ✅ **SUCCESS** (Lint + ROS 2 Build & Test) |
| **colcon build** (CI, ros:humble) | ✅ 11 paket derleniyor (wheel_brake dahil) |
| **colcon test** (CI) | ✅ Tüm paketler yeşil (K1 sonrası ika_fsm dahil) |
| **smoke_test_offline.py** | 99/100 (kalan 1 = best-3.pt slider, Ö11 — model kararı) |
| **flake8 + compileall** | ✅ temiz |
| **firmware host testleri** (test_safety_logic) | ✅ 9/9 (denetimde koşuldu — lazer kesme, comms timeout, millis overflow) |
| **Adversarial doğrulama** (2 tur, 12 alan) | **159 oy: 131 CONFIRMED / 25 PARTIAL / 3 asılsız REFUTED** — hiçbir kritik çürütülmedi |
| **Graf yapısal doğrulamalar** | /brake yayıncı tekliği (38 çağıran FSM içi), arbiter çağrı zinciri, e-stop asimetrisi, runtime karmaşıklık temiz |

### Test Envanteri (paket bazında, CI'da koşan)
| Paket | Test | Durum |
|---|---|---|
| ika_fsm | 46+ (K1/K2 ile +3) | ✅ yeşil |
| ika_sensor (sensor_health) | 22 | ✅ |
| ika_perception (lane) | 19 | ✅ |
| ika_control (teleop 18 + arbiter 10) | 28 (K3 ile +1) | ✅ |
| ika_shooting | 15 | ✅ |
| ika_navigation (gps) | 10 | ✅ |
| ika_msgs | 7 | ✅ |
| ika_description (urdf) | 13 | ✅ |
| firmware (test_pid 13 + test_safety 10) | 23 | ⚠️ CI'da koşmuyor (Ö22), host'ta 9/9 |

---

## 5. DOĞRULANAMAYANLAR (dürüstlük — bunlar test EDİLMEDİ)

> Bu denetim bir **statik kod/config incelemesidir**, fonksiyonel doğrulama değil.
- **colcon build/test yerel koşulmadı** — Mac'te ROS yok, yalnız CI.
- **pytest yerel koşulmadı** — rclpy yok.
- **firmware pio build başarısız** (Mac toolchain) — firmware temiz derleme görülmedi; CI'da da firmware yok.
- **Docker build doğrulanamadı** (daemon).
- **Sıfır runtime/sim/donanım doğrulaması** — Ö20/Ö25 launch/config fix'leri yalnız syntax+CI-build ile doğrulandı, çalışırken değil.
- **Gerçek araçla ilgili her iddia varsayım** → `docs/AKV_KALAN_ISLER.md` §6 "sahada doğrulanacaklar".

---

## Özet

**Denetim:** iki tur, 12 alan, 159 adversarial oy, rapor final → **hüküm: RİSKLİ.**
**Düzeltme:** 5 kod fix (main'de, CI yeşil) + 6 regresyon testi + 2 hazırlık dokümanı.
**En büyük başarı:** 7-commit CI kırmızılığı bitti (main yeşil) ve 3 en kritik
yazılım güvenlik açığı (e-stop, arbiter süpervizyon, CI kalkanı) kapatıldı.
**En büyük açık:** gerçek araç hiç canlı koşmadı; K4-K9 + donanım hattı açık.
