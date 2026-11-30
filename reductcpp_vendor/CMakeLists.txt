cmake_minimum_required(VERSION 3.16)
project(reductcpp_vendor)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_vendor_package REQUIRED)

ament_vendor(reductcpp_vendor
  VCS_URL https://github.com/reductstore/reduct-cpp.git
  # reduct-cpp v1.21.2; the ROS package version is independent of the SDK version.
  VCS_VERSION f8817cc43e5d553da77df32a8c7405eb8e0b5b2d
  CMAKE_ARGS
    -DREDUCT_CPP_USE_FETCHCONTENT=OFF
    -DREDUCT_CPP_ENABLE_TESTS=OFF
  PATCHES
    patches/0001-system-dependencies.patch
    patches/0002-installed-targets.patch
    patches/0003-httplib-compatibility.patch
)

install(FILES LICENSE DESTINATION share/${PROJECT_NAME})

ament_package()
