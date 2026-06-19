# IKA 2026 — Yarışma İsabet ve Doğrulama Raporu

> Kaynak: **2026 resmi İKA şartnamesi** (`dökümanlar/2026_İnsansız_Kara_Aracı_Türkçe_Şartname_Onarıldı_ObswR.pdf`) PDF'ten otoriter çıkarım + gerçek kod çapraz-kontrolü. Tarih: 2026-06-19.
> Yöntem notu: Şartname çıkarımı çok-agentli workflow ile yapıldı; çapraz-kontrol bölümleri (etap/model/2025/clean-code/entegrasyon) oturum limiti nedeniyle ana döngüde elle, hedefli kod okumalarıyla üretildi. Her madde somut kanıtlıdır.

## 0. Yönetici Özeti

- **PDF gerçekten 2026** (kapak "2026", "bu sene **ikinci kez**", takvim 30 Eylül–4 Ekim 2026 Şanlıurfa). Kodda/configde/firmware'de **2025 kalıntısı YOK** (tarama temiz).
- **Parkur etaplarının software-ilgili olanları kodda karşılanıyor**: hızlanma, kayar engel, koni, tabela, rampa+stop, atış, bitiş. Mekanik etaplar (su/çakıl/yan eğim/tümsek/dik engel) software gerektirmez (sürüş devam eder).
- **3 model (cone/barrier/best-3) doğru entegre**: ensemble yükleme + `.engine→.pt` fallback + graceful skip + sınıf eşlemesi şartname nesneleriyle tam.
- **En kritik bulgu**: FSM'deki **YARI_OTONOM / HANDOVER_OPERATOR (atışı operatöre devret)** 2026 şartnamesine AYKIRI — 2. koşu **tam-otonom + OTONOM ATIŞ**; yarı-otonom/operatöre devir yoktur. Yarışma yolundan çıkarılmalı.
- **Bu oturumda yaptığım güvenlik düzeltmeleri şartname-dayanaklı** (firmware bağımsız güvenlik katmanı = §7.8 "güvenlik alt sistem bağımsızlığı"; NC fren = §7.5; lazer interlock = §6.10/atış kuralları).

---

## 1. 2026 Parkur — Otoriter Etap Listesi (şartnameden)

| # | Etap | Görev | Ölçü/Kural | Puan |
|---|---|---|---|---|
| 0 | **Hızlanma Parkuru** | 0'dan 30 m ivmeli yarış | 30 m + 10 m durma; **PAS GEÇİLEMEZ** | sıralama, max 25 |
| 1 | **Su Geçişi + Yağmur** | 40 cm su + yağmurlama | sızdırmazlık | 10 |
| 2 | **Çakıllı/Taşlı Yol** | max 5 cm taş zemin | — | 5 |
| 3 | **Yan Eğim** | %20 yan eğimde ilerleme | teker-yol teması sürekli | 5 |
| 4 | **Tümsek (Engebeli)** | trapez tümsekler | 5 cm yük, 20 cm taban; hatalı çıkış -5 | 5 |
| 5 | **Kayar Engel** | 1 m genişlik, 20 cm/s git-gel, **temassız** | 1 adet | **50** |
| 6 | **Koni Slalom** | konilere değmeden | 40×40 cm taban, 75 cm yük; temas -5; **otonomda PAS GEÇİLEMEZ** | **50** |
| 7 | **Dik Engel** | 15 cm dik blok çık/in | gövde koruma | 5 |
| 8 | **Dik Eğim Çıkış + Stop** | %45 (24.5°) çıkış; stop noktasında **tam dur +≥2 s** | stop yapmayan puan alamaz | 15 (her ikisi) / 10 |
| 9 | **Atış Bölgesi** | min **10 m** A3 hedefe lazerle temsili atış | nişan lazer KAPALI/kameralarla; atışta lazer ≥1 s; lazer aktifken **hareket yasak** | 50/25/15 + otonom tespit 10; hareket -10 |
| 10 | **Dik Eğim İniş + Stop** | %45 iniş; stop +≥2 s | 8 ile birlikte değerlendirilir | (8 ile) |
| — | **Bitiş** | satranç bayrağı; süre puanı | koşu ≤ **15 dk** | süre max 100 |

**Atış detayı:** A3, eş merkezli 3 daire (çap iç **6 cm** / orta **12 cm** / dış **18 cm**), siyah zemin kırmızı çember; iç 50 / orta 25 / dış 15 puan; max 3 deneme, en iyisi geçerli; min 10 m'de lazer nokta çapı ≤1.5 cm.

**Koşu modları:** (1) **Manuel** uzaktan-kontrollü, (2) **Tam-Otonom** (otonom sürüş + **otonom atış**). Final = 2 koşu toplamı. **Yarı-otonom yoktur.**

**Güvenlik (şartname §7.8/§4.4):** acil durdurma butonu; haberleşme kesilince **ACİL DURMA**; güvenlik alt sistemi elektronik+yazılım olarak ana kontrolden **AYRI** tutulmalı. *(Not: şartnamede "BYS" terimi geçmez; takımın "BYS"si bu bağımsızlık ilkesinin uygulama adıdır.)*

**Araç:** boy 1.2–2.0 m, en 0.75–1.2 m; dönüş yarıçapı 5 m / 3 m koridor; %45 tırmanma; **fren NC** (normalde kapalı, tahrik verilince açılır).

---

## 2. Etap Kapsam Matrisi (şartname → kod)

| Şartname etabı | Kod karşılığı | Durum |
|---|---|---|
| 0 Hızlanma | FSM `HIZLANMA` (sprint_distance 30 m, sprint_max_speed, stop_hold 2 s) | ✅ var |
| 1 Su geçişi | (mekanik/sızdırmazlık) — software sürüşe devam | ➖ software gerektirmez |
| 2 Çakıl | (mekanik/traksiyon) — `SERIT_TAKIP` | ➖ software gerektirmez |
| 3 Yan eğim %20 | (mekanik) — sürüş devam | ➖ software gerektirmez |
| 4 Tümsek | (mekanik) — sürüş devam | ➖ software gerektirmez |
| 5 **Kayar engel** | `ENGEL_ALGILAMA` + `moving_obstacle_tracker` (LIDAR DBSCAN+α-β) + `slider` YOLO sınıfı | ✅ var (kanıt saha) |
| 6 **Koni slalom** | `ENGEL_ALGILAMA` + `cone` uzman modeli | ✅ var |
| 7 Dik engel 15 cm | (mekanik) — sürüş devam | ➖ software gerektirmez |
| 8/10 **Rampa %45 + Stop** | `RAMPA_MODU` (ramp_pitch_threshold, ramp_stop_duration 2 s) + `sign_stop` | ✅ var |
| 9 **Atış** | `ATIS_MODU` + `shooting_node` (3 deneme, lazer 1 s, interlock) | ✅ var (kanıt saha) |
| Tabela girişleri | `TABELA_OKUMA` + `sign_01..11` | ✅ var |
| Bitiş | `YARIS_TAMAMLANDI` (`sign_11_end`) | ✅ var |

**Bulgu:** Software-ilgili her etap kodda karşılanıyor. Mekanik etaplar yazılım gerektirmez; ancak **çakıl/yan-eğim/tümsek için hız uyarlaması (yavaşlama)** gelecekte iyileştirme olabilir (şu an genel sürüş hızıyla geçilir).

---

## 3. Dataset / Model Entegrasyonu

**Modeller mevcut** (`models/`): `cone_best.pt`, `barrier_best.pt`, `best-3.pt` (üçü de 6.2 MB).

| Kontrol | Durum | Kanıt |
|---|---|---|
| 3 model ensemble yükleniyor | ✅ | `yolo_detector_node.py:_load_models` 3 spec yükler |
| `.engine→.pt` fallback | ✅ | `_fallback_model_path` (config `.engine` ister, dosya `.pt` → otomatik düşer) |
| Eksik model graceful skip | ✅ | yükleme döngüsünde uyarı + atlama |
| Sınıf eşlemesi (id_map) | ✅ | `model.names`'ten kurulur (config sıra hatasına bağımlı değil) |
| Şartname nesne kapsamı | ✅ | cone, barrier, sign_01..11, sign_11_end, sign_stop, slider, target = 15+2 → tüm görünür nesneler |
| Atış hedefi | ✅ | `best-3` `target` + `shooting_node` HSV kırmızı geometri (şartname: kırmızı çember A3) |

**Not:** `.engine` (TensorRT) dosyaları henüz yok → Jetson'da export gerekir; o zamana dek `.pt` fallback ile çalışır (Mac/dev'de doğru davranış). Gerçek FPS/latency Jetson kanıtı bekliyor.

---

## 4. 2026 vs 2025 Kaynak Güvenilirliği

- ✅ Şartname PDF **2026** (kanıt: kapak, "ikinci kez", takvim 2026).
- ✅ `src/`, `datasets/`, `firmware/` taramasında **2025 kural/puan/parkur kalıntısı YOK**.
- ✅ Sınıf mimarisi **ADR-004** (15-sınıf best-3 + cone + barrier) — eski ADR-002 6-sınıf izleri bu oturumda temizlendi (audit_classes, train docstring).
- ℹ️ `dökümanlar/İKA-2/Mekanik`'te "Teknofest 2025 örnek*.png" görselleri var ama bunlar **mekanik ekip referans görselleri**, koda girmiyor.

**Sonuç:** Yazılım tarafı 2026'ya dayanıyor; 2025 sızıntısı tespit edilmedi.

---

## 5. Clean Code Değerlendirmesi (ana-döngü incelemesi)

> Not: ayrılmış clean-code agent'ı oturum limitiyle düştü; bu değerlendirme doğrudan dosya okumalarına dayanır.

**Güçlü yönler (kullanıcının prensipleriyle):**
- **Anlamlı isimler**: `moving_obstacle_tracker`, `cmd_vel_arbiter`, `_fallback_model_path`, `safety_isr`, `WHEEL_SEPARATION` — niyet açık.
- **"Neden" yorumları**: P0-/P1- etiketli kararlar, fail-safe gerekçeleri, `volatile` açıklaması, NC fren mantığı — kodun *neden* öyle olduğunu anlatıyor.
- **DRY**: bu oturumda `wheel_separation` iki hardcode → tek `WHEEL_SEPARATION` sabiti; scikit-learn duplike temizlendi.
- **Sabitler/config**: firmware `config.h`, ROS `params.yaml` — sihirli sayılar büyük ölçüde merkezi.
- **Graceful degradation**: `vision_msgs` yoksa, `.engine` yoksa, kamera ölürse bağımsız timeout — test edilebilir, savunmacı.

**İyileştirme alanları:**
- **SRP**: `fsm_node.py` çok büyük (14 state + 13 handler tek dosya); state-handler'lar modüllere bölünebilir.
- **Ölü kod**: `YARI_OTONOM` + `HANDOVER_OPERATOR` (bkz. §2/§7) — şartname dışı, kafa karıştırır, ayıklanmalı.
- **firmware main.cpp** ~640 satır — encoder/odom/safety/microros ayrı çeviri birimlerine bölünebilir.
- **Test edilebilirlik**: saf-fonksiyon testleri var (GPS/atış/arbiter/URDF); FSM/perception node testleri ROS gerektirdiği için CI/Jetson'a bağlı.

**Genel:** kod okunabilir, yorumlu, savunmacı; ana borç SRP (büyük dosyalar) ve şartname-dışı ölü kod.

---

## 6. Entegrasyon Sağlığı (özet)

- **cmd_vel zinciri tek-yetkili**: Nav2 `/cmd_vel/navigation` + manuel `/cmd_vel/manual` + FSM `/cmd_vel/safety` → **yalnız `cmd_vel_arbiter`** `/cmd_vel` yayınlar → `/motor_cmd`. ✅
- **Uçtan uca**: `/camera → /detections → /sign/command → /fsm/state → /cmd_vel/* → arbiter → /cmd_vel → /motor_cmd`. ✅ (canlı rosbag/Hz/latency kanıtı AKV'de gerekli)
- **Jetson↔Teensy**: micro-ROS UART 460800; `/motor_cmd`, `/brake/command`, `/shoot/fire_gpio`, `/servo/*` → Teensy; `/odom`, `/motor_feedback` → Jetson. ✅
- Detaylı topic grafı: `docs/YAZILIM_ENVANTERI.md` §11.

---

## 7. Bu Oturumdaki Değişikliklerin İsabet Değerlendirmesi

Kullanıcı sorusu: *"yaptığın düzeltmeler doğru ve güvenilir kaynağa göre mi?"* — Evet; şartname dayanağıyla:

| Değişiklik | Şartname/kaynak dayanağı | İsabet |
|---|---|---|
| Firmware **executor-bağımsız güvenlik katmanı** (P0-7) | §7.8 "güvenlik alt sistemi ana kontrolden AYRI"; §7.8 "haberleşme kesilince ACİL DURMA" | ✅ doğrudan şartname |
| **Lazer max-on kesme** (P0-6) | §6.10/atış: lazer ≥1 s, aktifken hareket yasak (-10) | ✅ doğrudan şartname |
| **NC fren** doğrulaması (LOW=fren) | §7.5 "frenler normalde kapalı, tahrik verilince açılır" | ✅ doğrudan şartname |
| **dual-EKF, costmap clearing, QoS, atış deadlock** | standart ROS doğruluğu (şartnameye aykırı değil) | ✅ teknik sağlam |
| **audit/train ADR-004 15-sınıf** | ADR-004 + `ika_dataset.yaml` nc:15 + şartname tabelaları | ✅ otorite-uyumlu |
| **upload_model public release kaldırma** | proje politikası (rakip sızıntı) | ✅ politika-uyumlu |

**Tek dikkat:** Tüm güvenlik-kritik firmware kodu **Mac'te derlenemedi** — M.Emin Teensy'de `pio run` + osiloskopla doğrulamalı (commit `baa5e06`).

---

## 8. Öncelikli Aksiyonlar

**P0 (yarışma-kritik):**
1. **YARI_OTONOM/HANDOVER ölü kodu** yarışma yolundan çıkar (şartname: otonom koşu = otonom atış). — *yazılım, yapılabilir*
2. Firmware güvenlik katmanı **HW doğrulaması** (M.Emin: pio run + osiloskop). — *donanım*
3. **Otonom atış** uçtan uca sim/saha kanıtı (Run 2 zorunlu). — *saha*

**P1:**
4. Jetson `.engine` export + eşzamanlı FPS/VRAM kanıtı. — *saha*
5. Kalibrasyon (3 kamera intrinsic + LIDAR-kamera extrinsic). — *saha (İrem)*
6. Şanlıurfa GPS waypoint gerçek koordinatları. — *saha*
7. `fsm_node.py` SRP refactor (state-handler bölme). — *yazılım, opsiyonel*

**Doğrulama (AKV):** uçtan uca rosbag + Hz + latency + rqt_graph; rampa stop+2 s; kayar engel temassız; atış 3 deneme + interlock.
