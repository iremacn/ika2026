/*
 * IKA 2026 - Teensy Guvenlik Zamanlama Mantigi (saf, donanimsiz)
 *
 * NEDEN ayri header: Bu zamanlama kararlari (lazer max-on kesme, iletisim
 * watchdog) firmware'in EN kritik guvenlik mantigidir. Donanim cagrilarindan
 * (digitalWrite/analogWrite) ayrildiklarinda:
 *   1) DRY  : ayni `(millis() - X) >= Y` karsilastirmasi tek yerde toplanir
 *             (eski hali: control_timer + laser_safety_tick + safety_isr'de
 *             tekrar tekrar yaziliydi).
 *   2) TEST : host'ta (g++) enjekte edilmis zaman ile dogrulanabilir;
 *             test/test_safety_logic.cpp millis() overflow dahil siniri test eder.
 *
 * KRITIK: tum zaman degerleri `unsigned long` (millis() ile ayni tip).
 * Cikarma unsigned wraparound'a dayaniklidir: (now - past) ~49.7 gunde bir
 * tasan millis() icin bile dogru gecen sureyi verir.
 */
#ifndef IKA_SAFETY_LOGIC_H
#define IKA_SAFETY_LOGIC_H

// Lazer maksimum-acik suresi doldu mu? (goz + sartname §6.10 guvenligi)
// active=false ise asla kesme gerekmez.
inline bool laser_cutoff_due(bool laser_active,
                             unsigned long now_ms,
                             unsigned long on_since_ms,
                             unsigned long max_on_ms) {
    if (!laser_active) {
        return false;
    }
    return (now_ms - on_since_ms) >= max_on_ms;
}

// Iletisim watchdog tetiklendi mi? (timeout_ms boyunca komut yoksa kacak-arac
// korumasi). Esik kesin asildiginda true (> , control_timer ile ayni semantik).
inline bool comms_watchdog_tripped(unsigned long now_ms,
                                   unsigned long last_cmd_ms,
                                   unsigned long timeout_ms) {
    return (now_ms - last_cmd_ms) > timeout_ms;
}

#endif  // IKA_SAFETY_LOGIC_H
