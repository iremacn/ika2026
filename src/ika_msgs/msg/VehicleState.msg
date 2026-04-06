# Araç durum özeti (FSM ve diğer node'lar için)
std_msgs/Header header

# Pozisyon ve yönelim
float64 x               # metre
float64 y               # metre
float64 yaw             # radyan

# Hız
float32 linear_speed    # m/s
float32 angular_speed   # rad/s

# IMU verileri
float32 pitch           # radyan (rampa tespiti için)
float32 roll            # radyan (yan eğim tespiti için)

# GPS
float64 latitude
float64 longitude
uint8 gps_fix_type      # 0=no fix, 1=single, 2=float, 3=RTK fix
