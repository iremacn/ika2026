# IKA 2026 — AKV Operatör Runbook

> **Amaç:** AKV günü (ve saha provalarında) aracı yazılım tarafından güvenle
> açan, koşturan, durduran ve arıza anında kurtaran adım-adım prosedür.
> Bu doküman **operatör iş akışı** boşluğunu kapatır (AKV denetimi, insan-faktörü).
>
> **Durum uyarısı (2026-07-13):** Aşağıdaki prosedürler kod/mimari bilgisine
> dayanır; **hiçbiri gerçek araçta canlı doğrulanmadı.** İlk saha provasında
> her adım bizzat test edilip bu doküman güncellenmelidir. `[SAHA-TEST]`
> etiketli maddeler henüz kanıtsızdır.

---

## 0. AKV Günü GO / NO-GO Kriterleri (eşik)

Denetimin nesnel go/no-go eşiği (öznel karar bırakmamak için):

| Durum | Kriter |
|---|---|
| **HAYIR (çıkma)** | Herhangi bir P0-güvenlik açık: yazılımsal e-stop çalışmıyor **VEYA** watchdog→fren saha-doğrulanmadı **VEYA** BYS bağımsız kesme test edilmedi |
| **RİSKLİ** | Güvenlik katmanları çalışıyor ama gerçek-araç zinciri hiç canlı koşulmadı / ELRS manuel yok / IMU-GPS sürücü yok |
| **EVET** | Manuel + otonom zincir en az bir kez uçtan uca sahada koştu, e-stop + watchdog fren canlı doğrulandı, kanıt (rosbag+video) alındı |

> Bugün (2026-07-13) durum: **RİSKLİ** — gerçek araç hiç koşmadı.

---

## 1. Soğuk Açılış (araca elektrik verildiğinde)

**Ön koşul:** Teensy boot'ta fren AKTİF (NC, güvenli). Araç kriko üstünde veya
tekerlek takozlu olmalı (ilk açılışta polarite/kaçış riski — `[SAHA-TEST]`).

1. **Güç sırası:** Kontrol bataryası (14.8V) → Jetson + Teensy açılır. Tahrik
   bataryası (25.6V) **en son**, araç hazır olduğunda ve BYS güvendeyken.
2. **Jetson otomatik kalkış:** `jetson_autostart.sh install` ile kurulmuş
   `ika-robot.service` (systemd) `robot.launch.py`'yi başlatır.
   - Kontrol: `systemctl status ika-robot`
   - Log: `journalctl -u ika-robot -f`
   - ⚠️ **İKİ servis dosyası var** (`ika-robot` = jetson_autostart, ve
     `scripts/ika-bringup.service`). **Yalnız birini enable edin.** DDS
     tutarlılığı için ROS_DOMAIN_ID=42 + CycloneDDS her ikisinde de olmalı
     (PR #41 ile `ika-bringup.service`'e eklendi).
3. **Seri hat:** micro-ROS agent `/dev/ttyACM0`'da Teensy'ye bağlanır.
   - Kontrol: `ls -l /dev/serial/by-id` — **yalnız Teensy ACM olmalı**
     (ZED-F9P USB takılırsa ACM çakışması → agent yanlış cihaza bağlanır).
   - ⚠️ Cihaz yolu hardcoded; Teensy başka numara alırsa agent bağlanmaz.
4. **Sağlık kontrolü:** Yeni terminalde (aynı DOMAIN_ID=42 + CycloneDDS):
   ```
   ros2 node list          # fsm, arbiter, yolo, sensor_health... görünmeli
   ros2 topic hz /fsm/state # ~20 Hz olmalı
   ros2 topic hz /motor_feedback  # ~50 Hz
   ros2 topic echo /system_status --once
   ```
   - **Node'lar görünmüyorsa:** DOMAIN_ID / RMW uyuşmazlığı (bkz. §1.2).

### 1.2 "Node'ları göremiyorum" (en olası soğuk-açılış arızası)
- `echo $ROS_DOMAIN_ID` → **42 olmalı**. `echo $RMW_IMPLEMENTATION` →
  **rmw_cyclonedds_cpp olmalı**. İkisi de servis + terminalde AYNI olmazsa
  düğümler birbirini görmez. (`source ~/.bashrc` sonrası yeni terminal.)

---

## 2. Koşu Öncesi Kontrol Listesi (her koşudan önce)

- [ ] `git rev-parse --short HEAD` — sahada koşan commit'i **not al** (kanıt).
- [ ] Kullanılan model dosyası doğrulaması: `python3 -c "from ultralytics import YOLO; print(YOLO('models/best-3.engine').names)"` — sınıf listesi config ile eşleşmeli (Ö11 sürüm karmaşası riski).
- [ ] `ros2 topic hz /scan /camera/front/image_raw /imu/data /gps/fix` — hepsi veri akıtıyor mu? `/imu/data` ve `/gps/fix` gerçek araçta **yayıncısı yok** (K8) → otonom startup sensör-check GEÇMEZ.
- [ ] `ros2 topic info /cmd_vel --verbose` — **tek yayıncı `cmd_vel_arbiter` olmalı** (K4: gerçek nav zincirinde arbiter baypas riski).
- [ ] `ros2 run tf2_ros tf2_echo map odom` — **tek yayıncı** olmalı (K4: map→odom çift yayıncı riski).
- [ ] rosbag kaydı: `record_chain_test.sh` çıktı klasörü **boş/benzersiz** olmalı (Ö-rosbag: sabit `-o ika_recording` ikinci koşuda "already exists").

---

## 3. Koşu Modları

### 3.1 Manuel koşu (AKV puanının ~yarısı)
> ⚠️ **KRİTİK BOŞLUK (K7):** ELRS/CRSF alıcı firmware'de YOK. Manuel koşu için
> geçici çözüm gerekir: kablolu joystick / `teleop_twist_keyboard` →
> `/cmd_vel/manual`. AKV öncesi P0.
- Mod seç: `ros2 topic pub --once /run_mode std_msgs/String '{data: manuel}'`
- Sürüş: `/cmd_vel/manual`'e komut (teleop). Arbiter yalnız MANUEL_MOD'da
  manuel kaynağı geçirir.

### 3.2 Otonom koşu
- `ros2 topic pub -r 1 /run_mode std_msgs/String '{data: tam_otonom}'` (1 Hz)
- `ros2 topic pub -r 1 /autonomy_enable std_msgs/Bool '{data: true}'` (1 Hz)
- Başlat: `ros2 topic pub --once /fsm/command std_msgs/String '{data: start_auto}'`

---

## 4. DURDURMA — 4 katman (en hızlıdan en son çareye)

| # | Yöntem | Nasıl | Etki |
|---|---|---|---|
| 1 | **Fiziksel BYS butonu** | Araç üstü acil buton | Donanım güç kesme (en güvenli) — `[SAHA-TEST]` bağımsız kesme |
| 2 | **RF heartbeat kesme** | Kumandayı kapat/uzaklaş | BYS AND-gate açılır → güç kesilir — `[SAHA-TEST]` |
| 3 | **Yazılımsal stop** | `ros2 topic pub --once /fsm/command std_msgs/String '{data: stop}'` | FSM kilitlenir (K2 fix), araç durur. Re-start için `start_auto` gerekir |
| 4 | **Watchdog (pasif)** | USB çek / komut akışını kes | 200 ms sonra Teensy fren — `[SAHA-TEST]` |

> **NOT (K2 fix, PR #38):** `stop` artık kalıcı kilitler; 1 Hz `/run_mode`
> yayını devam etse bile araç otonoma dönmez. Kilit yalnız açık `start_*`
> komutuyla açılır.
>
> **`/emergency_stop` topic'i:** repoda yayıncısı YOK (K2). Yazılımsal e-stop
> için `stop` komutunu kullanın; `emergency_stop`'a güvenmeyin.

---

## 5. Arıza Kurtarma Senaryoları

| Belirti | Olası neden | Yapılacak |
|---|---|---|
| Araç durdu, komut yanıtsız | Watchdog fren "yapışkan" (Ö6) — geçici kesinti sonrası fren kalıcı | `ros2 topic pub --once /brake/command std_msgs/Bool '{data: false}'`; düzelmezse yeniden başlat |
| Node çöktü, stack "yarım" | **respawn YOK (Ö26)** — çöken düğüm ölü kalır, launch ayakta | `journalctl -u ika-robot` ile çökeni bul; `systemctl restart ika-robot` (tüm stack) |
| FSM öldü ama araç sürüyordu | — | K3 fix (PR #39): arbiter 1 s sonra navigation'ı keser → araç durur. `systemctl restart` |
| Rampada geri kayma | Gerçek NC fren torku yetersiz (YK2 — sim'de wheel_brake maskeliyor) | Fiziksel takoz; fren mekaniği kontrol — `[SAHA-TEST]` |
| Perception yayın yok, etap ilerlemiyor | Model yolu / CWD (Ö14) veya model dosyası eksik | `journalctl` "Model dosyasi yok" WARN'ı ara; doğru dizinden başlat |
| micro-ROS agent koptu, geri gelmiyor | Reconnect mantığı yok (Ö8) | **Teensy'yi güç-çevrimi yap** (yazılım reconnect etmez) |

---

## 6. AKV Kanıt Yakalama (video + rosbag)

AKV çıktısı bu — her başarılı koşuda:
1. `bash scripts/record_chain_test.sh` (rosbag + rqt_graph). ⚠️ Çıktı adını
   benzersiz yap (Ö-rosbag isim bug'ı).
2. Kayıt edilecek zincir: `/camera/front/image_raw → /detections → /sign/command → /fsm/state → /cmd_vel/navigation → /cmd_vel → /motor_cmd`.
3. Hz + latency: `ros2 topic hz` çıktılarını `docs/kanitlar/<tarih>/hz_log.txt`'ye.
4. Jetson yük: `tegrastats > docs/kanitlar/<tarih>/tegrastats.log` (VRAM/sıcaklık).
5. Video: yukarıdaki zincir + aracın parkur davranışı aynı karede.

---

## 7. Açık P0'lar (AKV'den önce operatörün bilmesi gerekenler)

1. **ELRS manuel sürüş yok** (K7) → geçici teleop planı şart.
2. **IMU/GPS sürücü yok** (K8) → otonom startup sensör-check geçmez, rampa
   pitch + dual-EKF çalışmaz.
3. **Gerçek araç zinciri hiç koşulmadı** → ilk koşuda K4/K6/K8 + hız
   tutarsızlığı aynı anda çıkabilir. İlk deneme DÜŞÜK HIZDA, kriko/takoz ile.
4. **Watchdog→fren, BYS bağımsızlık, lazer 1.3 s kesme** osiloskop/saha ile
   doğrulanmadı (FIRMWARE_GUVENLIK_DOGRULAMA.md donanım tablosu boş).

*Bu runbook AKV denetimi (docs/raporlar/AKV_SAHA_HAZIRLIK_DENETIMI_2026-07-12.md)
bulgularına dayanır. İlk saha provasında `[SAHA-TEST]` maddeleri doğrulanıp
güncellenmelidir.*
