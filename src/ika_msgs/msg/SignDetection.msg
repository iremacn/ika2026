# Tabela algılama sonucu
std_msgs/Header header

string sign_type         # "stop", "speed_limit", "direction"
string sign_value        # "DUR", "20", "sol", "sag"
float32 confidence       # 0.0-1.0
int32 bbox_x             # Bounding box sol üst x
int32 bbox_y             # Bounding box sol üst y
int32 bbox_w             # Genişlik
int32 bbox_h             # Yükseklik
