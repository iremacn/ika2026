# IKA 2026 — AKV Görev Planı (Araç Kanıt Videosu, 20 Temmuz)

> Bugün **19 Haziran 2026** · AKV teslim **20 Temmuz 2026** → ~**4.5 hafta**.
> KTR sonucu **29 Haziran**. Hedef: yarışma-hazır araç + AKV için uçtan uca
> canlı zincir kanıtı. Kaynaklar: 2026 şartname (`docs/YARISMA_ISABET_RAPORU.md`),
> kod envanteri (`docs/YAZILIM_ENVANTERI.md`), 3 AI raporu kıyası
> (`docs/RAPOR_KIYAS_ANALIZI.md`).

## 0. Öncelik mantığı (puan matematiği)

İki koşu (manuel + tam-otonom) toplanır → her etap puanı pratikte **2×**.
- **Manuel koşu ≈ puanın yarısı** → ELRS manuel sürüş **P0'ın P0'ı**.
- En yüksek getiri: **süre 100p · koni 50p · kayar engel 50p · atış iç-daire 50p**.
- **PAS GEÇİLEMEZ**: hızlanma + (otonom) koni slalom → bunlarda başarısızlık ölümcül.
- 5'er puanlık arazi etapları (su/çakıl/yan eğim/tümsek/dik engel) "sadece güvenli geç".

## 1. Kişi bazlı sorumluluk (CODEOWNERS)

| Kişi | Alan | AKV sorumluluğu |
|---|---|---|
| **Metehan** | Entegrasyon/bringup/CI | Uçtan uca zincir + benchmark/MCAP disiplini + AKV çekim koordinasyonu |
| **Berkant** | FSM + atış | Otonom atış uçtan uca + FSM saha davranışı |
| **Yasin** | Navigation + sim | Nav2 saha tune (footprint/controller) + SLAM + sim provaları |
| **Hikmet** | Perception/AI | TensorRT `.engine` + FPS + YOLO target modeli |
| **M. Emin** | Firmware/motor | **ELRS manuel** + firmware güvenlik HW doğrulama + PID tune |
| **İrem** | Sensor/kalibrasyon | 3 kamera intrinsic + LIDAR-kamera extrinsic + IMU/GPS sürücü |

## 2. P0 — Yarışmayı kurtaran (manuel koşu + temel altyapı)

| # | Görev | Sorumlu | "Bitti" kriteri |
|---|---|---|---|
| P0-1 | **ELRS/CRSF manuel firmware** (Teensy Serial, CRSFforArduino, diferansiyel çıkış) | M.Emin | Kumandayla araç sürülüyor; e-stop + haberleşme-kesilme→fren çalışıyor (osiloskop) |
| P0-2 | **Firmware güvenlik katmanı HW doğrulama** (`docs/FIRMWARE_GUVENLIK_DOGRULAMA.md`) | M.Emin | pio run + osiloskop A/B/C testi geçti (lazer 1.3s, watchdog→fren 200ms, HW reset 1s) |
| P0-3 | **BNO085 IMU + ZED-F9P GPS sürücü node'ları** | İrem | `/imu/data` + `/gps/fix` gerçek Hz yayınlıyor; dual-EKF yakınsıyor (tf2_echo map→odom→base) |
| P0-4 | **3 kamera intrinsic kalibrasyon** (`calibrate_camera.py`, checkerboard) | İrem | 3 kamera için reprojection error < 0.5px; yaml kaydedildi |
| P0-5 | **TensorRT `.engine` üretimi** (FP16, 3 model) + tek-süreç inference | Hikmet | `.engine` üretildi; yolo_detector engine ile yüklüyor |
| P0-6 | **Jetson eşzamanlı kaynak ölçümü** (3 model + Nav2 + SLAM, MAXN) | Metehan+Hikmet | tegrastats ile VRAM<7GB + FPS≥25 kanıtı (OOM yok); yoksa INT8'e geç |

## 3. P1 — Yüksek puanlı etaplar (otonom)

| # | Görev | Sorumlu | "Bitti" kriteri |
|---|---|---|---|
| P1-1 | **Koni slalom** (cone YOLO + LIDAR füzyon; sim'de Nav2 footprint ile temassız) | Yasin+Hikmet | **SİM YAPILDI**: gerçek YOLO (cone_best 'Duba'→cone) + `cone_lidar_marker` (LIDAR konum + YOLO sınıf füzyonu) fiziksel konileri costmap'e basar, temassız geçiş. **AÇIK**: gerçek araç saha kanıtı (cone/barrier TP oranı — bkz. AKV_KALAN_ISLER). (opsiyon: cone_path_planner Delaunay) |
| P1-2 | **Kayar engel öngörülü zamanlama** (tracker faz/periyot; "bekle-geç") | Yasin+Berkant | Gazebo slider plugin ile temassız geçiş (50p mantığı kanıtlı) |
| P1-3 | **Otonom atış uçtan uca** (nişan lazer-kapalı kamerayla → kilit → lazer ≥1s → kapat) | Berkant+Hikmet | Sim/saha: hedef tespit → servo kilit → atış; hareket-yasak interlock kanıtı |
| P1-4 | **LIDAR-kamera extrinsic kalibrasyon** | İrem | `/scan` + kamera örtüşüyor; costmap'te yolo/lane cloud doğru konumda |
| P1-5 | **Hızlanma sprint saha tune** (kapalı-döngü, slip yok, 30m+10m durma) | M.Emin+Yasin | Düz çizgide sapmadan 30m; 10m içinde güvenli durma |
| P1-6 | **Rampa %45 + stop 2s** (sign_stop YOLO + IMU pitch + fren kilit) | Berkant | Rampada tam dur + 2s + geri kaymadan devam |

## 4. P2 — Sağlamlaştırma + saha tune

| # | Görev | Sorumlu | "Bitti" kriteri |
|---|---|---|---|
| P2-1 | **Nav2 footprint/controller saha doğrulama** (bu turda polygon footprint eklendi) | Yasin | Gerçek/sim'de dar geçiş + koni temassız; gerekirse RPP+Collision Monitor |
| P2-2 | **GPS waypoint gerçek Şanlıurfa koordinatları** (placeholder kaldır) | İrem+Metehan | Gerçek saha ölçümü `parkur_waypoints.yaml`'a girildi |
| P2-3 | **Benchmark/MCAP disiplini** (her etap: FPS, latency, costmap rate, /scan Hz) | Metehan | Foxglove/rosbag2 ile ölçülmüş metrik tablosu |
| P2-4 | **Su sızdırmazlık + arazi odometri saha validasyonu** | İrem+M.Emin | 40cm su geçişi + engebeli arazide EKF sapması ölçülü |

## 5. Haftalık takvim

- **Hafta 1 (19-25 Haz):** P0-1 ELRS, P0-3 IMU/GPS sürücü, P0-4 kamera kalibrasyon, P0-5 TensorRT engine başlat. *(Manuel koşu hedef: hafta sonu sürülebilir araç.)*
- **Hafta 2 (26 Haz-2 Tem):** P0-2 firmware HW doğrulama, P0-6 Jetson ölçüm, P1-4 LIDAR-kamera kalibrasyon, P1-3 atış başlat. *(29 Haz KTR sonucu.)*
- **Hafta 3 (3-9 Tem):** P1-1 koni, P1-2 kayar engel, P1-5 sprint, P1-6 rampa — saha/sim. P2-1 Nav2 tune.
- **Hafta 4 (10-16 Tem):** **Tam parkur provası** (11 etap uçtan uca) + P2-2 GPS + P2-3 benchmark. Kombinasyon testleri (etaplar arası geçiş).
- **Hafta 5 (17-20 Tem):** **AKV çekim** + yedek çekim + montaj + teslim.

## 6. AKV çekim kanıt listesi

CLAUDE.md'deki en değerli kanıt — **uçtan uca canlı zincir**:
```
/camera → /detections → /sign/command → /fsm/state → /cmd_vel/navigation
        → cmd_vel_arbiter → /cmd_vel → /motor_cmd
```
Çek + kaydet:
- [ ] rosbag (tüm zincir) + `rqt_graph` ekran görüntüsü
- [ ] Her topic Hz + uçtan uca latency tablosu
- [ ] **Manuel koşu** tam parkur (ELRS) — puanın yarısı
- [ ] **Otonom koşu**: koni temassız, kayar engel temassız, rampa stop+2s, **otonom atış**
- [ ] Acil durdurma butonu → tüm motorlar durur (şartname §4.4 zorunlu AKV kanıtı)
- [ ] Lazer interlock: lazer aktifken araç+gimbal hareketsiz
- [ ] 40cm su geçişi (sızdırmazlık)

## 7. Riskler + B planı

| Risk | B planı |
|---|---|
| Jetson 8GB OOM (3 model+Nav2+SLAM) | INT8'e geç; çözünürlük 640→480; tek birleşik model |
| ELRS firmware gecikir | En geç Hafta 2 sonu — manuel koşu olmadan puanın yarısı sıfır |
| Atış iç-daire tutmuyor (servo çözünürlüğü) | Orta/dış halka hedefle (25/15p garanti); dijital servo değerlendir |
| Kalibrasyon saha gecikir | Hafta 1 önceliği — füzyon + atış buna bağlı |
| Otonom atış kararsız | Şartname pas hakkı atışta KULLANMA (-50); manuel koşuda atışı garantiye al |

## 8. Bu turda yazılımdan kapatılanlar (referans)

✅ cmd_vel arbiter, dual-EKF, kamera QoS, costmap clearing, GPS validasyon, atış
deadlock, FSM dinamik engel fail-safe · ✅ §14 temizlik (drift/politika/CI) ·
✅ FSM YARI_OTONOM ayıklama (şartname §1.1) · ✅ firmware executor-bağımsız
güvenlik katmanı (kod + host test 9/9; HW doğrulama M.Emin'de) · ✅ Nav2 polygon
footprint · ✅ ika_description testi.

> Kalan her şey **saha/donanım** — kod ile değil, ekip + gerçek araç + test ile kapanır.
