# Teensy'ye gönderilen motor komutu
std_msgs/Header header

float32 left_speed_mps   # Sol motor hedef hız (m/s)
float32 right_speed_mps  # Sağ motor hedef hız (m/s)

bool brake_engage        # Elektromanyetik fren aktif et
bool high_torque_mode    # Rampa yüksek tork modu
