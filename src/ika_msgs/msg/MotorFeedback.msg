# Teensy'den gelen motor geri bildirim
std_msgs/Header header

float32 left_speed_mps    # Sol motor gerçek hız (m/s)
float32 right_speed_mps   # Sağ motor gerçek hız (m/s)

int32 left_encoder_ticks  # Sol encoder toplam tick
int32 right_encoder_ticks # Sağ encoder toplam tick

float32 battery_voltage   # Batarya gerilimi (V)
bool brake_engaged        # Fren durumu
bool watchdog_ok          # Watchdog sağlıklı mı
