# Sistem genel durum mesajı
std_msgs/Header header

# Durum bayrakları
bool sensors_ok          # Tüm sensörler aktif mi
bool battery_ok          # Batarya seviyesi yeterli mi
bool motors_ok           # Motor sürücüleri çalışıyor mu
bool emergency_stop      # Acil durdurma aktif mi
bool autonomous_mode     # Otonom mod aktif mi

# Batarya bilgileri
float32 battery_voltage  # Volt
float32 battery_percent  # 0-100

# Aktif FSM durumu
string fsm_state         # Örn: "SERIT_TAKIP", "RAMPA_MODU", vb.

# Sistem sıcaklıkları
float32 jetson_temp_c    # Jetson CPU sıcaklığı
float32 motor_temp_c     # Motor sürücü sıcaklığı
