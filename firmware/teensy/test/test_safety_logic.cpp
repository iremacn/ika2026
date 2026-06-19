/*
 * Unit tests for safety timing logic (firmware/teensy/include/safety_logic.h)
 *
 * Self-contained test runner using simple assert macros.
 * No external test framework required -- runs on host or Teensy.
 *
 * Build (host):
 *   g++ -std=c++11 -Iinclude -o /tmp/test_safety test/test_safety_logic.cpp && /tmp/test_safety
 *
 * Build (PlatformIO native):
 *   pio test -e native
 *
 * Kapsam: lazer max-on kesme + iletisim watchdog zamanlama kararlari,
 * sinir degerleri ve millis() unsigned overflow (wraparound) davranisi.
 * NOT: bu testler SAF MANTIGI dogrular; donanim (digitalWrite/IntervalTimer/
 * WDT_T4) davranisi M.Emin tarafindan Teensy + osiloskopta dogrulanir
 * (bkz. docs/FIRMWARE_GUVENLIK_DOGRULAMA.md).
 */

#include <cstdio>

#include "safety_logic.h"

// ------------------------------------------------------------------ //
// Minimal test framework
// ------------------------------------------------------------------ //
static int tests_run = 0;
static int tests_passed = 0;
static int tests_failed = 0;

#define ASSERT_TRUE(expr)                                                      \
    do {                                                                       \
        if (!(expr)) {                                                         \
            printf("  FAIL: %s (line %d)\n", #expr, __LINE__);                 \
            return false;                                                      \
        }                                                                      \
    } while (0)

#define ASSERT_FALSE(expr) ASSERT_TRUE(!(expr))

#define RUN_TEST(test_func)                                                    \
    do {                                                                       \
        tests_run++;                                                           \
        printf("  [%s] ", #test_func);                                         \
        if (test_func()) {                                                     \
            tests_passed++;                                                    \
            printf("PASS\n");                                                  \
        } else {                                                               \
            tests_failed++;                                                    \
        }                                                                      \
    } while (0)

// LASER_MAX_ON_MS / WATCHDOG_TIMEOUT_MS testlerde sabit (config.h'den bagimsiz).
static const unsigned long MAX_ON = 1300;     // firmware default
static const unsigned long WD = 200;          // firmware default

// ------------------------------------------------------------------ //
// Lazer max-on kesme
// ------------------------------------------------------------------ //
bool test_laser_inactive_never_cuts() {
    // active=false ise sure ne olursa olsun kesme yok
    ASSERT_FALSE(laser_cutoff_due(false, 100000, 0, MAX_ON));
    return true;
}

bool test_laser_before_threshold() {
    // 1299 ms < 1300 -> henuz kesme yok
    ASSERT_FALSE(laser_cutoff_due(true, 1000 + 1299, 1000, MAX_ON));
    return true;
}

bool test_laser_at_threshold() {
    // tam 1300 ms -> kesme (>=)
    ASSERT_TRUE(laser_cutoff_due(true, 1000 + 1300, 1000, MAX_ON));
    return true;
}

bool test_laser_after_threshold() {
    ASSERT_TRUE(laser_cutoff_due(true, 1000 + 5000, 1000, MAX_ON));
    return true;
}

bool test_laser_overflow_wraparound() {
    // on_since yakin tasma noktasinda; now tastiktan sonra.
    // gecen sure = now - on_since (unsigned) = 1300 -> kesme.
    unsigned long on_since = 0xFFFFFFFFUL - 100;  // tasmaya 100 ms kala basladi
    unsigned long now = on_since + 1300;          // unsigned tasar
    ASSERT_TRUE(laser_cutoff_due(true, now, on_since, MAX_ON));
    // 1299 ms gecmisken kesme YOK (tasmaya ragmen dogru)
    ASSERT_FALSE(laser_cutoff_due(true, on_since + 1299, on_since, MAX_ON));
    return true;
}

// ------------------------------------------------------------------ //
// Iletisim watchdog
// ------------------------------------------------------------------ //
bool test_comms_fresh_ok() {
    // 199 ms < 200 -> tetiklenmez (kesin asim semantik: >)
    ASSERT_FALSE(comms_watchdog_tripped(1000 + 199, 1000, WD));
    return true;
}

bool test_comms_at_threshold_not_yet() {
    // tam 200 ms -> henuz tetiklenmez (> degil ==)
    ASSERT_FALSE(comms_watchdog_tripped(1000 + 200, 1000, WD));
    return true;
}

bool test_comms_past_threshold() {
    // 201 ms -> tetiklenir
    ASSERT_TRUE(comms_watchdog_tripped(1000 + 201, 1000, WD));
    return true;
}

bool test_comms_overflow_wraparound() {
    unsigned long last = 0xFFFFFFFFUL - 50;   // tasmaya 50 ms kala komut geldi
    unsigned long now = last + 201;           // unsigned tasar, 201 ms gecti
    ASSERT_TRUE(comms_watchdog_tripped(now, last, WD));
    ASSERT_FALSE(comms_watchdog_tripped(last + 200, last, WD));
    return true;
}

// ------------------------------------------------------------------ //
// Main
// ------------------------------------------------------------------ //
int main() {
    printf("=== IKA Safety Logic Unit Tests ===\n\n");

    printf("[Lazer max-on kesme]\n");
    RUN_TEST(test_laser_inactive_never_cuts);
    RUN_TEST(test_laser_before_threshold);
    RUN_TEST(test_laser_at_threshold);
    RUN_TEST(test_laser_after_threshold);
    RUN_TEST(test_laser_overflow_wraparound);

    printf("\n[Iletisim watchdog]\n");
    RUN_TEST(test_comms_fresh_ok);
    RUN_TEST(test_comms_at_threshold_not_yet);
    RUN_TEST(test_comms_past_threshold);
    RUN_TEST(test_comms_overflow_wraparound);

    printf("\n=== Results: %d/%d passed, %d failed ===\n",
           tests_passed, tests_run, tests_failed);

    return tests_failed > 0 ? 1 : 0;
}
