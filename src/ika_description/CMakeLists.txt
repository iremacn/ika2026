cmake_minimum_required(VERSION 3.8)
project(ika_description)

find_package(ament_cmake REQUIRED)

install(DIRECTORY urdf config launch meshes
  DESTINATION share/${PROJECT_NAME}
)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  # URDF/xacro yapisal dogrulama (ROS gerektirmez; saf XML).
  ament_add_pytest_test(test_urdf_structure test/test_urdf_structure.py
    TIMEOUT 60
  )
endif()

ament_package()
