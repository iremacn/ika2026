cmake_minimum_required(VERSION 3.8)
project(ika_msgs)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

# Msg/Srv dosyaları eklendiğinde buraya rosidl_generate_interfaces çağrısı eklenecek.
# Şimdilik iskelet paket.

ament_package()

