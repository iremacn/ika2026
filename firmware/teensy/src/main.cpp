/*
 * IKA 2026 - Teensy 4.1 Motor Kontrol Firmware
 *
 * Özellikler:
 *   - micro-ROS ile Jetson iletişimi (UART 460800)
 *   - Çift motor PID hız kontrolü (100 Hz)
 *   - Quadrature encoder ISR ile hız ölçümü
 *   - Diferansiyel odometri yayını
 *   - 200ms watchdog (iletişim kesilirse motor dur)
 *   - Elektromanyetik fren kontrolü
 *   - Bağımsız güvenlik katmanı (executor/loop donsa bile çalışır):
 *       IntervalTimer ISR (lazer max-on + iletişim watchdog) + donanım
 *       watchdog (WDT_T4) ile loop hang'inde MCU reset -> güvenli durum
 *
 * Topic'ler:
 *   Subscribe: /motor_cmd (Float32MultiArray) [left_mps, right_mps]
 *   Publish:   /odom (Odometry)
 *   Publish:   /motor_feedback (Float32MultiArray)
 */

#include <Arduino.h>
#include <micro_ros_platformio.h>
#include <rmw_microros/rmw_microros.h>

#include <rcl/rcl.h>
#include <rclc/rclc.h>
#include <rclc/executor.h>

#include <std_msgs/msg/float32_multi_array.h>
#include <std_msgs/msg/bool.h>
#include <std_msgs/msg/float32.h>
#include <nav_msgs/msg/odometry.h>
#include <geometry_msgs/msg/quaternion.h>

#include <Servo.h>
#include <math.h>
#include <Watchdog_t4.h>   // Teensy 4.x donanim watchdog (RTWDOG / WDT1)

#include "config.h"
#include "pid.h"
#include "safety_logic.h"   // saf zamanlama predicate'leri (test edilebilir, DRY)

// --- Bagimsiz guvenlik katmani (executor'dan BAGIMSIZ; bkz. config.h) ---
// safety_timer: donanim kesmesiyle calisan IntervalTimer; loop()/executor
// donsa bile lazer-kesme ve iletisim watchdog'unu zorlar.
// hw_watchdog: loop() HW_WATCHDOG_TIMEOUT_S'den uzun donarsa MCU'yu resetler.
IntervalTimer safety_timer;
WDT_T4<WDT1> hw_watchdog;
void safety_isr();  // ileri bildirim: setup() icinde safety_timer.begin ile kullanilir

// --- micro-ROS ---
rcl_subscription_t motor_cmd_sub;
rcl_subscription_t brake_cmd_sub;
rcl_subscription_t laser_cmd_sub;
rcl_subscription_t pan_cmd_sub;
rcl_subscription_t tilt_cmd_sub;
rcl_publisher_t odom_pub;
rcl_publisher_t feedback_pub;
rcl_timer_t control_timer;
rclc_executor_t executor;
rclc_support_t support;
rcl_allocator_t allocator;
rcl_node_t node;

std_msgs__msg__Float32MultiArray motor_cmd_msg;
std_msgs__msg__Bool brake_cmd_msg;
std_msgs__msg__Bool laser_cmd_msg;
std_msgs__msg__Float32 pan_cmd_msg;
std_msgs__msg__Float32 tilt_cmd_msg;
nav_msgs__msg__Odometry odom_msg;
std_msgs__msg__Float32MultiArray feedback_msg;

// Motor cmd data storage
float motor_cmd_data[2] = {0.0f, 0.0f};
float feedback_data[5] = {0.0f, 0.0f, 0.0f, 0.0f, 0.0f};

// --- Encoder ---
volatile long encoder_left_ticks = 0;
volatile long encoder_right_ticks = 0;
long prev_left_ticks = 0;
long prev_right_ticks = 0;

// --- PID ---
PIDController pid_left(PID_KP, PID_KI, PID_KD, PID_MIN_OUTPUT, PID_MAX_OUTPUT);
PIDController pid_right(PID_KP, PID_KI, PID_KD, PID_MIN_OUTPUT, PID_MAX_OUTPUT);

// volatile: bagimsiz safety_isr() ile executor callback'leri/loop arasinda
// paylasilan hedef hizlar (32-bit erisim ARM'de atomiktir).
volatile float target_left_mps = 0.0f;
volatile float target_right_mps = 0.0f;
float actual_left_mps = 0.0f;
float actual_right_mps = 0.0f;

// --- Odometri ---
float odom_x = 0.0f;
float odom_y = 0.0f;
float odom_yaw = 0.0f;

// --- Watchdog --- (volatile: safety_isr() de okur/yazar)
volatile unsigned long last_cmd_time = 0;
volatile bool watchdog_ok = true;

// --- Fren --- (volatile: safety_isr() fren'i zorlayabilir)
volatile bool brake_engaged = false;

// --- Lazer emniyet kilidi --- (volatile: safety_isr() lazeri keser)
volatile bool laser_active = false;
volatile unsigned long laser_on_since_ms = 0;

// ============================================================
// Encoder ISR'ları
// ============================================================
void encoder_left_isr() {
    if (digitalRead(ENCODER_LEFT_B_PIN) == HIGH)
        encoder_left_ticks++;
    else
        encoder_left_ticks--;
}

void encoder_right_isr() {
    if (digitalRead(ENCODER_RIGHT_B_PIN) == HIGH)
        encoder_right_ticks++;
    else
        encoder_right_ticks--;
}

// ============================================================
// Motor sürme
// ============================================================
void drive_motor(int pwm_pin, int dir_pin, float output) {
    if (output >= 0) {
        digitalWrite(dir_pin, HIGH);
        analogWrite(pwm_pin, (int)min(output, 255.0f));
    } else {
        digitalWrite(dir_pin, LOW);
        analogWrite(pwm_pin, (int)min(-output, 255.0f));
    }
}

void stop_motors() {
    analogWrite(MOTOR_LEFT_PWM_PIN, 0);
    analogWrite(MOTOR_RIGHT_PWM_PIN, 0);
}

void set_brake(bool engage) {
    // 24V elektromanyetik fren NC: LOW = fren aktif (default), HIGH = fren cozuldu
    // engage=true -> fren TUTUYOR -> bobinine guc YOK -> pin LOW
    brake_engaged = engage;
    digitalWrite(BRAKE_PIN, engage ? LOW : HIGH);
}

float clamp_motor_cmd(float value) {
    if (value > MOTOR_CMD_MAX_ABS_MPS) return MOTOR_CMD_MAX_ABS_MPS;
    if (value < -MOTOR_CMD_MAX_ABS_MPS) return -MOTOR_CMD_MAX_ABS_MPS;
    return value;
}

void reject_motor_cmd_fail_safe() {
    target_left_mps = 0.0f;
    target_right_mps = 0.0f;
    watchdog_ok = false;
    set_brake(true);
}

void set_laser(bool enable) {
    if (enable) {
        // Sartname: lazer aktifken arac ve yonlendirici hareket edemez.
        target_left_mps = 0.0f;
        target_right_mps = 0.0f;
        stop_motors();
        set_brake(true);
        laser_active = true;
        laser_on_since_ms = millis();
        digitalWrite(LASER_PIN, HIGH);
        return;
    }

    digitalWrite(LASER_PIN, LOW);
    laser_active = false;
    laser_on_since_ms = 0;
}

// ============================================================
// micro-ROS callback: /motor_cmd
// ============================================================
void motor_cmd_callback(const void *msgin) {
    const std_msgs__msg__Float32MultiArray *msg =
        (const std_msgs__msg__Float32MultiArray *)msgin;

    if (msg->data.size != 2 || msg->data.data == NULL) {
        reject_motor_cmd_fail_safe();
        return;
    }

    const float left = msg->data.data[0];
    const float right = msg->data.data[1];
    if (!isfinite(left) || !isfinite(right)) {
        reject_motor_cmd_fail_safe();
        return;
    }

    // Sifir komut watchdog'u besleyebilir; lazer acikken hareket komutu ise
    // donanim katmaninda reddedilir ve fren kilitli kalir.
    if (laser_active && (fabsf(left) > 0.001f || fabsf(right) > 0.001f)) {
        reject_motor_cmd_fail_safe();
        return;
    }

    target_left_mps = clamp_motor_cmd(left);
    target_right_mps = clamp_motor_cmd(right);
    last_cmd_time = millis();
    watchdog_ok = true;
}

// ============================================================
// micro-ROS callback: /brake/command
// ============================================================
void brake_cmd_callback(const void *msgin) {
    const std_msgs__msg__Bool *msg = (const std_msgs__msg__Bool *)msgin;
    set_brake(msg->data);
    if (msg->data) {
        // Fren aktif olunca motorlar da hemen sifirlansin
        target_left_mps = 0.0f;
        target_right_mps = 0.0f;
    }
}

// ============================================================
// micro-ROS callback: /shoot/fire_gpio  (shooting_node -> lazer)
// HIGH = lazer ON (1 sn), LOW = OFF. shooting_node atis suresi yonetir.
// ============================================================
void laser_cmd_callback(const void *msgin) {
    const std_msgs__msg__Bool *msg = (const std_msgs__msg__Bool *)msgin;
    set_laser(msg->data);
}

// ============================================================
// Pan/Tilt Servo (Servo.h - donanim PWM, motor PWM ile catismaz)
// ============================================================
Servo pan_servo;
Servo tilt_servo;

static inline float clamp_deg(float deg) {
    if (deg < 0.0f) return 0.0f;
    if (deg > 180.0f) return 180.0f;
    return deg;
}

void pan_cmd_callback(const void *msgin) {
    if (laser_active) return;
    const std_msgs__msg__Float32 *msg = (const std_msgs__msg__Float32 *)msgin;
    pan_servo.write((int)clamp_deg(msg->data));
}

void tilt_cmd_callback(const void *msgin) {
    if (laser_active) return;
    const std_msgs__msg__Float32 *msg = (const std_msgs__msg__Float32 *)msgin;
    tilt_servo.write((int)clamp_deg(msg->data));
}

// ============================================================
// Tick → m/s dönüşümü
// ============================================================
float ticks_to_mps(long delta_ticks, float dt_sec) {
    if (dt_sec <= 0.0f) return 0.0f;
    float revolutions = (float)delta_ticks / (float)ENCODER_CPR;
    float distance = revolutions * WHEEL_CIRCUMFERENCE;
    return distance / dt_sec;
}

// ============================================================
// Quaternion yardımcı (yaw → quaternion)
// ============================================================
void yaw_to_quaternion(float yaw, geometry_msgs__msg__Quaternion *q) {
    q->x = 0.0;
    q->y = 0.0;
    q->z = sin(yaw / 2.0);
    q->w = cos(yaw / 2.0);
}

// ============================================================
// Kontrol döngüsü timer callback (100 Hz)
// ============================================================
void control_timer_callback(rcl_timer_t *timer, int64_t last_call_time) {
    (void)last_call_time;
    if (timer == NULL) return;

    static unsigned long prev_time_us = micros();
    unsigned long now_us = micros();
    float dt = (float)(now_us - prev_time_us) / 1000000.0f;
    prev_time_us = now_us;

    if (dt <= 0.0f || dt > 0.1f) dt = 0.01f;  // sanity check

    // --- Watchdog ---
    // 200 ms boyunca /cmd_vel gelmezse fail-safe:
    //   - PWM sifir
    //   - 24V NC fren AKTIF (mekanik durdurma)
    //   - BYS heartbeat zaten otomatik kesilir (bys_heartbeat_tick watchdog_ok kontrol)
    if (comms_watchdog_tripped(millis(), last_cmd_time, WATCHDOG_TIMEOUT_MS)) {
        if (watchdog_ok) {
            // Sadece ilk fail aninda fren kapat (idempotent, log spam yok)
            set_brake(true);
        }
        watchdog_ok = false;
        target_left_mps = 0.0f;
        target_right_mps = 0.0f;
    }

    // --- Encoder hız hesabı ---
    long left_ticks = encoder_left_ticks;
    long right_ticks = encoder_right_ticks;

    long dl = left_ticks - prev_left_ticks;
    long dr = right_ticks - prev_right_ticks;
    prev_left_ticks = left_ticks;
    prev_right_ticks = right_ticks;

    actual_left_mps = ticks_to_mps(dl, dt);
    actual_right_mps = ticks_to_mps(dr, dt);

    // --- PID ---
    float left_out, right_out;
    if (brake_engaged || (!watchdog_ok && target_left_mps == 0.0f)) {
        left_out = 0.0f;
        right_out = 0.0f;
        pid_left.reset();
        pid_right.reset();
    } else {
        left_out = pid_left.compute(target_left_mps, actual_left_mps, dt);
        right_out = pid_right.compute(target_right_mps, actual_right_mps, dt);
    }

    drive_motor(MOTOR_LEFT_PWM_PIN, MOTOR_LEFT_DIR_PIN, left_out);
    drive_motor(MOTOR_RIGHT_PWM_PIN, MOTOR_RIGHT_DIR_PIN, right_out);

    // --- Odometri hesaplama ---
    float dist_left = (float)dl / (float)ENCODER_CPR * WHEEL_CIRCUMFERENCE;
    float dist_right = (float)dr / (float)ENCODER_CPR * WHEEL_CIRCUMFERENCE;
    float dist_center = (dist_left + dist_right) / 2.0f;
    float d_yaw = (dist_right - dist_left) / WHEEL_SEPARATION;

    odom_yaw += d_yaw;
    odom_x += dist_center * cos(odom_yaw);
    odom_y += dist_center * sin(odom_yaw);

    // --- Odometri yayınla (50 Hz - her 2 tick'te bir) ---
    static int odom_counter = 0;
    odom_counter++;
    if (odom_counter >= (PID_LOOP_HZ / ROS_PUBLISH_HZ)) {
        odom_counter = 0;

        // Odom mesajı
        // ROS sensorlariyla ayni zaman tabani gerekir; boot'tan beri millis()
        // EKF tarafinda eski mesaj olarak dusurulur. Agent senkronu yoksa
        // kontrollu fallback olarak millis kullanilir.
        uint64_t epoch_ns = rmw_uros_epoch_nanos();
        if (epoch_ns > 0) {
            odom_msg.header.stamp.sec = (int32_t)(epoch_ns / 1000000000ULL);
            odom_msg.header.stamp.nanosec = (uint32_t)(epoch_ns % 1000000000ULL);
        } else {
            odom_msg.header.stamp.sec = (int32_t)(millis() / 1000);
            odom_msg.header.stamp.nanosec =
                (uint32_t)((millis() % 1000) * 1000000);
        }
        odom_msg.pose.pose.position.x = odom_x;
        odom_msg.pose.pose.position.y = odom_y;
        odom_msg.pose.pose.position.z = 0.0;
        yaw_to_quaternion(odom_yaw, &odom_msg.pose.pose.orientation);

        float v_linear = (actual_left_mps + actual_right_mps) / 2.0f;
        float v_angular = (actual_right_mps - actual_left_mps) / WHEEL_SEPARATION;
        odom_msg.twist.twist.linear.x = v_linear;
        odom_msg.twist.twist.angular.z = v_angular;

        rcl_publish(&odom_pub, &odom_msg, NULL);

        // Feedback mesajı
        feedback_data[0] = actual_left_mps;
        feedback_data[1] = actual_right_mps;
        feedback_data[2] = (float)left_ticks;
        feedback_data[3] = (float)right_ticks;
        feedback_data[4] = watchdog_ok ? 1.0f : 0.0f;
        feedback_msg.data.data = feedback_data;
        feedback_msg.data.size = 5;
        rcl_publish(&feedback_pub, &feedback_msg, NULL);
    }

    // LED: yanıp söner = OK, sabit = watchdog fail
    digitalWrite(LED_PIN, watchdog_ok ? ((millis() / 500) % 2) : HIGH);
}

// ============================================================
// Setup
// ============================================================
void setup() {
    // Pin modları
    pinMode(MOTOR_LEFT_PWM_PIN, OUTPUT);
    pinMode(MOTOR_LEFT_DIR_PIN, OUTPUT);
    pinMode(MOTOR_RIGHT_PWM_PIN, OUTPUT);
    pinMode(MOTOR_RIGHT_DIR_PIN, OUTPUT);
    pinMode(BRAKE_PIN, OUTPUT);
    pinMode(BYS_HEARTBEAT_PIN, OUTPUT);
    pinMode(LASER_PIN, OUTPUT);
    pinMode(LED_PIN, OUTPUT);
    // Servolar Servo.h ile attach edilir (PWM ayri)
    pan_servo.attach(SERVO_PAN_PIN, SERVO_MIN_US, SERVO_MAX_US);
    tilt_servo.attach(SERVO_TILT_PIN, SERVO_MIN_US, SERVO_MAX_US);
    pinMode(ENCODER_LEFT_A_PIN, INPUT_PULLUP);
    pinMode(ENCODER_LEFT_B_PIN, INPUT_PULLUP);
    pinMode(ENCODER_RIGHT_A_PIN, INPUT_PULLUP);
    pinMode(ENCODER_RIGHT_B_PIN, INPUT_PULLUP);

    // Boot'ta guvenli durum: motor durmus, fren AKTIF, BYS LOW, lazer OFF, servolar 90 deg
    stop_motors();
    set_brake(true);
    digitalWrite(BYS_HEARTBEAT_PIN, LOW);
    digitalWrite(LASER_PIN, LOW);
    pan_servo.write((int)SERVO_NEUTRAL_DEG);
    tilt_servo.write((int)SERVO_NEUTRAL_DEG);

    // Encoder interrupt
    attachInterrupt(digitalPinToInterrupt(ENCODER_LEFT_A_PIN),
                    encoder_left_isr, RISING);
    attachInterrupt(digitalPinToInterrupt(ENCODER_RIGHT_A_PIN),
                    encoder_right_isr, RISING);

    // PWM frekansı (Teensy 4.1)
    analogWriteFrequency(MOTOR_LEFT_PWM_PIN, 20000);
    analogWriteFrequency(MOTOR_RIGHT_PWM_PIN, 20000);
    analogWriteResolution(8);

    // --- micro-ROS ---
    Serial.begin(MICROROS_BAUD);
    set_microros_serial_transports(Serial);
    delay(2000);

    allocator = rcl_get_default_allocator();
    rclc_support_init(&support, 0, NULL, &allocator);

    // Agent saati ile epoch senkronu: /odom, IMU ve GPS mesajlarinin EKF'de
    // ayni zaman tabaninda birlesebilmesi icin.
    rmw_uros_sync_session(1000);

    rclc_node_init_default(&node, "teensy_motor_node", "", &support);

    // Subscriber: /motor_cmd
    rclc_subscription_init_default(
        &motor_cmd_sub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, Float32MultiArray),
        "/motor_cmd");

    // Subscriber: /brake/command
    rclc_subscription_init_default(
        &brake_cmd_sub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, Bool),
        "/brake/command");

    // Subscriber: /shoot/fire_gpio (shooting_node lazer kontrolu)
    rclc_subscription_init_default(
        &laser_cmd_sub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, Bool),
        "/shoot/fire_gpio");

    // Subscriber: /servo/pan_cmd, /servo/tilt_cmd (shooting_node pan/tilt PID)
    rclc_subscription_init_default(
        &pan_cmd_sub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, Float32),
        "/servo/pan_cmd");
    rclc_subscription_init_default(
        &tilt_cmd_sub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, Float32),
        "/servo/tilt_cmd");

    // Publisher: /odom
    rclc_publisher_init_default(
        &odom_pub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(nav_msgs, msg, Odometry),
        "/odom");

    // Publisher: /motor_feedback
    rclc_publisher_init_default(
        &feedback_pub, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, Float32MultiArray),
        "/motor_feedback");

    // Timer: PID kontrol döngüsü (100 Hz = 10ms)
    rclc_timer_init_default(
        &control_timer, &support,
        RCL_MS_TO_NS(1000 / PID_LOOP_HZ),
        control_timer_callback);

    // Executor (6 handle: 5 sub + 1 timer)
    rclc_executor_init(&executor, &support.context, 6, &allocator);
    rclc_executor_add_subscription(
        &executor, &motor_cmd_sub, &motor_cmd_msg,
        &motor_cmd_callback, ON_NEW_DATA);
    rclc_executor_add_subscription(
        &executor, &brake_cmd_sub, &brake_cmd_msg,
        &brake_cmd_callback, ON_NEW_DATA);
    rclc_executor_add_subscription(
        &executor, &laser_cmd_sub, &laser_cmd_msg,
        &laser_cmd_callback, ON_NEW_DATA);
    rclc_executor_add_subscription(
        &executor, &pan_cmd_sub, &pan_cmd_msg,
        &pan_cmd_callback, ON_NEW_DATA);
    rclc_executor_add_subscription(
        &executor, &tilt_cmd_sub, &tilt_cmd_msg,
        &tilt_cmd_callback, ON_NEW_DATA);
    rclc_executor_add_timer(&executor, &control_timer);

    // motor_cmd mesaj belleği
    motor_cmd_msg.data.data = motor_cmd_data;
    motor_cmd_msg.data.size = 0;
    motor_cmd_msg.data.capacity = 2;

    // feedback mesaj belleği
    feedback_msg.data.data = feedback_data;
    feedback_msg.data.size = 5;
    feedback_msg.data.capacity = 5;

    // odom frame id'leri
    static char odom_frame[] = "odom";
    static char base_frame[] = "base_link";
    odom_msg.header.frame_id.data = odom_frame;
    odom_msg.header.frame_id.size = strlen(odom_frame);
    odom_msg.header.frame_id.capacity = sizeof(odom_frame);
    odom_msg.child_frame_id.data = base_frame;
    odom_msg.child_frame_id.size = strlen(base_frame);
    odom_msg.child_frame_id.capacity = sizeof(base_frame);

    last_cmd_time = millis();
    digitalWrite(LED_PIN, HIGH);

    // --- Bagimsiz guvenlik katmanlarini BASLAT (setup sonu) ---
    // setup() icindeki uzun bloklar (delay(2000), rmw_uros_sync_session)
    // BITTIKTEN sonra baslatilir; aksi halde donanim watchdog'u kurulum
    // sirasinda spurious reset atardi.
    //
    // 1) IntervalTimer: executor/loop donsa bile lazer-kesme + iletisim
    //    watchdog'unu zorlar (bkz. safety_isr).
    safety_timer.begin(safety_isr, SAFETY_TIMER_US);

    // 2) Donanim watchdog: loop() HW_WATCHDOG_TIMEOUT_S'den uzun donarsa
    //    Teensy resetlenir -> setup() bastan calisip guvenli duruma doner.
    WDT_timings_t wdt_config;
    wdt_config.timeout = HW_WATCHDOG_TIMEOUT_S;
    hw_watchdog.begin(wdt_config);
}

// ============================================================
// BYS heartbeat: 10 Hz (50ms HIGH, 50ms LOW) -> bagimsiz guvenlik devresi
// AND kapisi: bu nabiz + RF heartbeat -> kontaktor kapali tutulur
// Watchdog dustugunde nabiz kesilir -> BYS kontaktoru acar -> guc kesilir
// ============================================================
void bys_heartbeat_tick() {
    static unsigned long last_toggle = 0;
    static bool state = false;
    const unsigned long half_period_ms = 1000UL / (BYS_HEARTBEAT_HZ * 2);

    // Watchdog basarisizsa nabiz at degil, sabit LOW -> BYS guc keser
    if (!watchdog_ok) {
        digitalWrite(BYS_HEARTBEAT_PIN, LOW);
        return;
    }

    if ((millis() - last_toggle) >= half_period_ms) {
        state = !state;
        digitalWrite(BYS_HEARTBEAT_PIN, state ? HIGH : LOW);
        last_toggle = millis();
    }
}

void laser_safety_tick() {
    if (laser_cutoff_due(laser_active, millis(), laser_on_since_ms,
                         LASER_MAX_ON_MS)) {
        set_laser(false);
    }
}

// ============================================================
// Bagimsiz guvenlik ISR'i (IntervalTimer, SAFETY_TIMER_HZ)
// ------------------------------------------------------------
// NEDEN: laser_safety_tick() ve control_timer watchdog'u micro-ROS
// executor'i / loop() icinde calisir. Bunlar DONARSA (agent kopmasi,
// transport bloklamasi, deadlock) hicbiri tetiklenmez -> lazer surekli
// acik veya kacak arac. Bu ISR donanim kesmesiyle calisir; loop()/executor
// dursa bile calismaya devam eder.
//
// KURAL (ISR guvenligi): kisa tut, blocking yok, Serial/micro-ROS cagrisi
// yok. Yalnizca GUVENLI-TARAF aksiyonlari zorlar (lazer kapat, motor sifir,
// fren AKTIF) -> ana yol ile yarisi zararsizdir (her zaman guvenli tarafa).
// digitalWriteFast sabit pin gerektirir; LASER_PIN/BRAKE_PIN derleme-zamani
// sabitidir.
// ============================================================
void safety_isr() {
    const unsigned long now = millis();

    // 1) Lazer maksimum-acik kesme (goz + sartname guvenligi).
    if (laser_cutoff_due(laser_active, now, laser_on_since_ms, LASER_MAX_ON_MS)) {
        digitalWriteFast(LASER_PIN, LOW);
        laser_active = false;
        laser_on_since_ms = 0;
    }

    // 2) Iletisim watchdog'u (kacak arac korumasi). control_timer_callback
    //    ile ayni esik; fark: bu ISR executor donsa bile calisir. Yalniz ilk
    //    fail aninda donanimi zorla (idempotent; brake "yapiskan", acik komut
    //    /brake/command(false) ile birakilir).
    if (comms_watchdog_tripped(now, last_cmd_time, WATCHDOG_TIMEOUT_MS)) {
        if (watchdog_ok) {
            analogWrite(MOTOR_LEFT_PWM_PIN, 0);
            analogWrite(MOTOR_RIGHT_PWM_PIN, 0);
            digitalWriteFast(BRAKE_PIN, LOW);   // 24V NC fren AKTIF (fail-safe)
            brake_engaged = true;
        }
        watchdog_ok = false;
        target_left_mps = 0.0f;
        target_right_mps = 0.0f;
    }
}

// ============================================================
// Loop
// ============================================================
void loop() {
    rclc_executor_spin_some(&executor, RCL_MS_TO_NS(1));
    bys_heartbeat_tick();
    laser_safety_tick();
    // Donanim watchdog'unu besle: loop saglikliysa reset yok; loop DONARSA
    // beslenmez -> Teensy resetlenir -> setup() guvenli duruma doner.
    hw_watchdog.feed();
}
