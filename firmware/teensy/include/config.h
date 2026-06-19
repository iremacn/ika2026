/*
 * IKA 2026 - Teensy 4.1 Firmware Konfigürasyonu
 *
 * Pin atamaları, PID parametreleri ve fiziksel sabitler.
 * platformio.ini'deki build_flags ile override edilebilir.
 */

#ifndef IKA_CONFIG_H
#define IKA_CONFIG_H

// --- Motor PWM Pinleri ---
#ifndef MOTOR_LEFT_PWM_PIN
#define MOTOR_LEFT_PWM_PIN  2
#endif
#ifndef MOTOR_LEFT_DIR_PIN
#define MOTOR_LEFT_DIR_PIN  3
#endif
#ifndef MOTOR_RIGHT_PWM_PIN
#define MOTOR_RIGHT_PWM_PIN 4
#endif
#ifndef MOTOR_RIGHT_DIR_PIN
#define MOTOR_RIGHT_DIR_PIN 5
#endif

// --- Encoder Pinleri ---
#ifndef ENCODER_LEFT_A_PIN
#define ENCODER_LEFT_A_PIN  6
#endif
#ifndef ENCODER_LEFT_B_PIN
#define ENCODER_LEFT_B_PIN  7
#endif
#ifndef ENCODER_RIGHT_A_PIN
#define ENCODER_RIGHT_A_PIN 8
#endif
#ifndef ENCODER_RIGHT_B_PIN
#define ENCODER_RIGHT_B_PIN 9
#endif

// --- Fren (24V elektromanyetik, NC: tahrik verildiginde acilir) ---
// LOW = fren aktif (default, fail-safe), HIGH = fren cozuldu
#ifndef BRAKE_PIN
#define BRAKE_PIN 10
#endif

// --- BYS Saglik Sinyali (Jetson sagligini Bagimsiz Guvenlik Birimi'ne bildir) ---
// 10 Hz nabiz: 50ms HIGH, 50ms LOW. BYS donanimsal AND kapisi izler.
#ifndef BYS_HEARTBEAT_PIN
#define BYS_HEARTBEAT_PIN 11
#endif
#define BYS_HEARTBEAT_HZ 10

// --- Lazer / Atis GPIO (shooting_node -> /shoot/fire_gpio Bool) ---
// HIGH = lazer ON (1 sn atis), LOW = OFF.
#ifndef LASER_PIN
#define LASER_PIN 12
#endif
#ifndef LASER_MAX_ON_MS
#define LASER_MAX_ON_MS 1300
#endif

// --- Pan/Tilt Servo (shooting_node /servo/pan_cmd, /servo/tilt_cmd Float32) ---
// MG996R servo, PWM 50 Hz, pulse 500-2500us.
// Teensy 4.1 PWM-able pin'ler: 0-15, 18-19, 22-25, 28-29, 33, 36-37
//   pin 14, 15 LPWM kullanilabilir (UART2 RX/TX paylasim, micro-ROS UART0/Serial).
#ifndef SERVO_PAN_PIN
#define SERVO_PAN_PIN 14
#endif
#ifndef SERVO_TILT_PIN
#define SERVO_TILT_PIN 15
#endif
#define SERVO_PWM_HZ 50
#define SERVO_MIN_US 500       // 0 derece
#define SERVO_MAX_US 2500      // 180 derece
#define SERVO_NEUTRAL_DEG 90.0f // boot/idle pozisyonu

// --- LED ---
#ifndef LED_PIN
#define LED_PIN 13
#endif

// --- PID Parametreleri ---
#define PID_KP  0.8f
#define PID_KI  0.1f
#define PID_KD  0.05f
#define PID_MAX_OUTPUT 255.0f
#define PID_MIN_OUTPUT -255.0f

// --- Fiziksel Sabitler ---
#ifndef ENCODER_CPR
#define ENCODER_CPR 1440        // Encoder Counts Per Revolution
#endif
#ifndef WHEEL_RADIUS
#define WHEEL_RADIUS 0.15f      // metre
#endif
#define WHEEL_CIRCUMFERENCE (2.0f * 3.14159265f * WHEEL_RADIUS)

// Sol-sag teker iz genisligi (metre). Diferansiyel odometride yaw ve angular
// hiz hesabinda kullanilir. Tek kaynak (onceden main.cpp'de iki yerde 0.993
// hardcode'du - DRY ihlali). Saha kalibrasyonunda guncelle.
#ifndef WHEEL_SEPARATION
#define WHEEL_SEPARATION 0.993f
#endif

#ifndef MOTOR_CMD_MAX_ABS_MPS
#define MOTOR_CMD_MAX_ABS_MPS 4.0f  // /motor_cmd fiziksel guvenlik siniri
#endif

// --- Zamanlama ---
#ifndef PID_LOOP_HZ
#define PID_LOOP_HZ 100
#endif
#define PID_LOOP_US (1000000 / PID_LOOP_HZ)

#ifndef WATCHDOG_TIMEOUT_MS
#define WATCHDOG_TIMEOUT_MS 200
#endif

// --- Bagimsiz guvenlik katmani (executor'dan BAGIMSIZ fail-safe) ---
// Neden: watchdog ve lazer-kesme normalde executor timer'i / loop() icinde
// calisir. micro-ROS executor veya loop() DONARSA (agent kopmasi, transport
// bloklamasi, deadlock) bu kontroller hic calismaz -> kacak arac / lazer
// surekli acik. Asagidaki iki katman donanim kesmesi/saatine dayanir:
//   1) IntervalTimer ISR  -> lazer max-on + iletisim watchdog'u garanti eder
//   2) Donanim watchdog    -> loop() tamamen donarsa MCU'yu resetler
#ifndef SAFETY_TIMER_HZ
#define SAFETY_TIMER_HZ 1000           // 1 kHz bagimsiz guvenlik ISR'i (1 ms)
#endif
#define SAFETY_TIMER_US (1000000 / SAFETY_TIMER_HZ)

// Donanim watchdog timeout (saniye). loop() bu sureden uzun donarsa Teensy
// resetlenir -> setup() guvenli duruma doner (motor dur, fren AKTIF, lazer
// OFF, BYS LOW). Iletisim watchdog'undan (200 ms) bilerek BUYUK: bu yalniz
// TAM hang'i yakalar; normal loop iterasyonu << 1 s.
#ifndef HW_WATCHDOG_TIMEOUT_S
#define HW_WATCHDOG_TIMEOUT_S 1.0f
#endif

// --- micro-ROS ---
#define MICROROS_BAUD 460800
#define ROS_PUBLISH_HZ 50      // Odometri yayınlama frekansı

#endif // IKA_CONFIG_H
