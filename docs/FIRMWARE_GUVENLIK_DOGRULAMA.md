# Firmware Güvenlik Katmanı — Doğrulama Prosedürü (P0-6 / P0-7)

> Sahibi: **M. Emin** (firmware). Bu doküman, Claude'un yazdığı executor-bağımsız
> güvenlik katmanının (commit `baa5e06`) Teensy 4.1 üzerinde **donanım**
> doğrulamasını adım adım tarif eder. Yazılım mantığı host'ta test edildi;
> aşağıdaki adımlar gerçek donanımda **senin** yapman gerekenlerdir.

## Ne eklendi (özet)

Sorun: watchdog (`control_timer_callback`) ve lazer-kesme (`laser_safety_tick`)
micro-ROS executor / `loop()` içinde çalışır. Bunlar **donarsa** (agent kopması,
transport bloklaması, deadlock) hiçbiri tetiklenmez → kaçak araç / lazer sürekli
açık. Şartname §7.8 zaten "güvenlik alt sistemi ana kontrolden **AYRI**" ister.

Eklenen iki bağımsız katman (`firmware/teensy/src/main.cpp` + `config.h` +
`include/safety_logic.h`):

1. **IntervalTimer ISR** (`safety_isr`, `SAFETY_TIMER_HZ`=1 kHz): donanım
   kesmesiyle çalışır; `loop()`/executor dursa bile lazer max-on kesme +
   iletişim watchdog'unu zorlar (motor 0 + 24V NC fren AKTİF).
2. **Donanım watchdog** (`WDT_T4<WDT1>`, `HW_WATCHDOG_TIMEOUT_S`=1.0 s): `loop()`
   bu süreden uzun donarsa MCU resetlenir → `setup()` güvenli duruma döner.

## Yazılım tarafı — TAMAM (host'ta doğrulandı)

- ✅ Güvenlik zamanlama mantığı saf fonksiyonlara çıkarıldı (`safety_logic.h`):
  `laser_cutoff_due()`, `comms_watchdog_tripped()`. DRY (4 tekrar → 2 fonksiyon).
- ✅ Host testi **9/9 geçti** (sınır değerleri + **millis() overflow** dahil):
  ```bash
  cd firmware/teensy
  g++ -std=c++11 -Wall -Wextra -Iinclude -o /tmp/test_safety test/test_safety_logic.cpp && /tmp/test_safety
  ```

## Donanım tarafı — SENİN YAPMAN GEREKENLER

### 1. Derleme (en kritik ilk adım)
```bash
cd firmware/teensy
pio run
```
Kontrol et:
- [ ] `#include <Watchdog_t4.h>` çözülüyor (Teensyduino çekirdeğinde gelir).
- [ ] `WDT_T4<WDT1>`, `WDT_timings_t`, `IntervalTimer` derleme hatası vermiyor.
- [ ] `digitalWriteFast(LASER_PIN/BRAKE_PIN, ...)` — pinler derleme-zamanı
      sabiti (sorun çıkmamalı; çıkarsa pin'i `const` yap).

### 2. IntervalTimer ↔ Servo.h kaynak çakışması (RİSK)
Teensy 4'te hem `Servo` hem `IntervalTimer` donanım zamanlayıcı (PIT) kullanır.
4 PIT kanalı var; Servo 1 + safety_timer 1 = sorun olmamalı, ama **doğrula**:
- [ ] Firmware yüklendikten sonra pan/tilt servolar hâlâ doğru hareket ediyor.
- [ ] Aynı anda safety_isr çalışırken (lazer testinde) servo titremesi yok.
- Çakışma çıkarsa: safety_timer'ı farklı bir mekanizmaya al (ör. `Timer1`/FlexPWM
      tabanlı periyodik kesme) veya Servo'yu PWM'e taşı.

### 3. Osiloskop testleri (güvenlik garantisi)

**Test A — Lazer max-on kesme (loop hang altında):**
1. Geçici test kodu: `loop()` başına `if (test_hang) while(1){}` ekle, lazeri aç.
2. Osiloskopu LASER_PIN'e (pin 12) bağla.
- [ ] Lazer HIGH süresi **1.30 s ± tolerans** sonra LOW oluyor — `loop()` donmuş
      olsa bile (ISR bağımsız çalıştığı için).

**Test B — İletişim watchdog → fren (loop hang altında):**
1. `/motor_cmd` gönderimini durdur (veya agent'ı kes).
2. Osiloskopu BRAKE_PIN'e (pin 10) bağla.
- [ ] Son komuttan **~200 ms** sonra BRAKE_PIN LOW (fren AKTİF) oluyor.
- [ ] Motor PWM (pin 2/4) 0'a düşüyor.

**Test C — Donanım watchdog → MCU reset (tam hang):**
1. `loop()` içine kalıcı `while(1){}` koy (HW watchdog beslenmez).
2. LED (pin 13) veya boot davranışını izle.
- [ ] **~1.0 s** sonra MCU resetleniyor; `setup()` baştan çalışıyor (fren AKTİF,
      lazer OFF, motor dur, BYS LOW).

### 4. Tunable doğrulama (spurious reset olmamalı)
- [ ] Normal çalışmada (agent bağlı, sürüş) **hiç** HW watchdog reset'i olmuyor.
      Olursa `HW_WATCHDOG_TIMEOUT_S` artır (config.h; 1.0 → 2.0 dene).
- [ ] `SAFETY_TIMER_HZ`=1 kHz CPU yükü kabul edilebilir (ISR çok kısa).

## Sonuç kaydı
| Test | Beklenen | Ölçülen | Tarih/Kişi |
|---|---|---|---|
| Derleme | hatasız | | |
| IntervalTimer↔Servo | çakışma yok | | |
| A: Lazer kesme | 1.3 s | | |
| B: Watchdog→fren | 200 ms | | |
| C: HW watchdog reset | 1.0 s | | |
| Spurious reset | yok | | |

Tümü ✅ olunca bu güvenlik katmanı yarış-hazır sayılır.
