# IKA 2026 — Denetim Prompt Şablonu v2

> v1 (docs/raporlar/AKV_SAHA_HAZIRLIK_DENETIMI_2026-07-12.md'yi üreten prompt)
> güçlüydü ama checklist-odaklıydı ve sistemik/adversarial boyutları kaçırıyordu.
> Bu v2, o denetimin **kendi eleştirisinden** çıkan eksik boyutları gömer.
> Bir sonraki denetimde bunu kullan; tek koşuda daha keskin sonuç verir.

---

## 0. ORTAM BEYANI (v1'in en büyük kör noktası)

> **Prompt'a MUTLAKA ekle:** "Hangi ortamdasın? ROS 2 / colcon / pio / Docker
> / gerçek araç erişimin var mı? Koşamadığın HER derleme/test için tam nedenini
> ve neyin gerektiğini yaz — 'çalıştıramadım' demek 'geçti' demek değildir."

v1 runtime kanıt istedi ama denetçiye ortam vermedi → her şey "sahada
doğrulanacak"a düştü. Ortamı baştan tanımla.

## 1. GO/NO-GO EŞİĞİ (öznel hüküm bırakma)

Prompt bu tabloyu VERMELİ, denetçi uydurmamalı:
- **HAYIR** = herhangi bir P0-güvenlik açık (e-stop, watchdog-fren, BYS kesme).
- **RİSKLİ** = güvenlik çalışıyor ama hedef zincir (gerçek araç/uçtan uca) hiç
  canlı koşulmadı.
- **EVET** = kritik görevler en az bir kez sahada uçtan uca + kanıtlandı.

## 2. DELTA MOD (aynı denetimi tekrar koşma tuzağı)

> "Son denetim raporu docs/raporlar/ altında ise, sıfırdan değil DELTA yap:
> her bulgunun mevcut HEAD'deki durumunu (AÇIK/DÜZELTİLDİ/DEĞİŞTİ) çıkar,
> aradaki commit'lerin getirdiği YENİ sorunları ekle."

Repo günlük değişiyorsa v1'i tekrar koşmak israf; delta hem hızlı hem tutarlı.

## 3. ÖZ-GÜVEN BEYANI

> "Her bulgu için güven seviyesi (bizzat-doğruladım / araç-analizi /
> varsayım). Raporun sonunda: neyi kontrol ETMEDİN, en zayıf kanıtın, ve
> bulgularını bağımsız çürütme (red-team) sonuçların."

---

## EK DENETİM BOYUTLARI (v1'in 10 bölümünün kaçırdığı)

### 11) ZAMANLAMA / GERÇEK-ZAMAN (WCET) — yazılım denetiminin klasik boşluğu
- 20 Hz FSM, 100 Hz PID, 200 ms watchdog, 50 Hz odom deadline'ları Jetson
  **tam yük altında** (3 TensorRT + Nav2 + SLAM) tutuyor mu? Jitter?
- ROS executor açlığı, callback re-entrancy, öncelik tersine dönmesi.
- Seri hat bant genişliği bütçesi (baud × mesaj boyutu × Hz) — satüre mi?
  (v1'de YK1 böyle bulundu: /odom 50 Hz RELIABLE 460800'ü doldurup watchdog'u
  spurious tetikliyor.)

### 12) FMEA — ARIZA ETKİLEŞİMİ (tek arıza değil, kombinasyon)
- İki bileşen AYNI ANDA bozulursa? (FSM ölür + araç rampada = geri kayma.)
- Fail-safe'lerin kendisi tek-hata-noktası mı? (sensör-kesinti failsafe'i
  sensor_health'e bağlı → sensor_health ölünce failsafe de ölür.)
- Her güvenlik iddiası için: "bu mekanizma nasıl SESSİZCE devre dışı kalır?"

### 13) ROS GRAF GÜVENLİĞİ / ROBUSTLUK
- `/cmd_vel`, `/shoot/trigger`, `/emergency_stop`, `/run_mode` — ağdaki
  herkes yayınlayabilir mi? Kimlik doğrulama? Yarışmada RF parazit/rakip
  düğüm aracı sürebilir/ateşletebilir mi?
- QoS uyumsuzluğu (RELIABLE-pub / BEST_EFFORT-sub) sessiz veri kaybı.

### 14) KAYNAK / TERMAL BÜTÇE
- Jetson 8GB VRAM: 3 model + Nav2 + SLAM eşzamanlı OOM riski.
- Termal throttle → FPS düşüşü → algılama zinciri bozulması.
- Güç/brownout: motor akım tepesinde Jetson reset riski.

### 15) REPRODÜKSİYON / DETERMİNİZM
- AKV binary'si birebir yeniden üretilebilir mi? Model sürümleme (sha256),
  bağımlılık pinleme, "hangi commit + hangi .engine koştu" kanıtı.
- CI'ın test ETMEDİĞİ yollar (v1: firmware CI'da yok, model↔config SKIP).

### 16) DEĞİŞİKLİK YÖNETİMİ / FREEZE (süreç riski)
- Ekip main'e kırmızı CI ile push ediyor mu? (v1: 7 commit kırmızı.)
- Branch protection var mı (CI yeşil olmadan merge engeli)?
- AKV öncesi kod-dondurma planı var mı?

### 17) İNSAN FAKTÖRÜ / OPERATÖR
- Soğuk-açılış, e-stop, arıza-kurtarma runbook'u var mı?
  (bkz. docs/AKV_OPERATOR_RUNBOOK.md)
- Operatör hata yaparsa (yanlış mod, erken start) araç ne yapar?

### 18) TELEMETRİ / KARA-KUTU
- Arıza sonrası post-mortem yapılabilir mi? Log rotasyonu, otomatik rosbag,
  tanı bitleri (batarya, watchdog, reset nedeni).

### 19) KANIT PAKETİ = TESLİMİN KENDİSİ (AKV'ye özel)
- AKV çıktısı VİDEO+rosbag. Pipeline bunu YAKALAYACAK şekilde kurulu mu?
- Video NE göstermeli (zincir + davranış aynı karede)? Kanıt eksik = puan
  yok, kod ne kadar iyi olursa olsun.

### 20) YARIŞMA-KURALI / PUANLAMA ÇAPASI (mühendislik ≠ puan)
- "En çok PUAN kaybettiren ne? DİSKALİFİYE riski ne?" şartname puanlamasına
  bağla. Doğru mühendislik yanlış şeyi optimize edebilir.

### 21) FORMAL FSM
- Ulaşılamaz state, deadlock/livelock, çıkışsız state, çift-tetik.

### 22) RED-TEAM (checklist-dışı)
- "Bu listede OLMAYAN ne aracı uçuruma sürer / diskalifiye eder / yaralar?"
- Adversarial senaryo: en kötü 5 dakika neye benzer?

---

## GERÇEKÇİLİK NOTU

> Hiçbir statik denetim "sahaya çıkabilir miyiz"i cevaplayamaz — o soruyu
> yalnızca aracı çalıştırmak cevaplar. Denetim, riski BULUR ve önceliklendirir;
> ama en değerli iş bir noktadan sonra rapor değil, **Jetson'ı açıp aracı
> koşturmaktır.** Prompt bunu açıkça söylemeli ki denetim, gerçek doğrulamanın
> yerine geçtiği yanılgısı doğmasın.
