cmake_minimum_required(VERSION 3.16)
project(rosbag2_storage_reductstore)

if(NOT CMAKE_CXX_STANDARD)
  set(CMAKE_CXX_STANDARD 20)
endif()
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(pluginlib REQUIRED)
find_package(rcutils REQUIRED)
find_package(reductcpp_vendor REQUIRED)
find_package(reductcpp REQUIRED)
find_package(rosbag2_storage REQUIRED)
find_package(yaml_cpp_vendor REQUIRED)
find_package(yaml-cpp REQUIRED)

if(rosbag2_storage_VERSION VERSION_LESS "0.18")
  set(ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API 1)
  find_package(ament_index_cpp REQUIRED)
endif()

configure_file(
  include/rosbag2_storage_reductstore/compatibility.hpp.in
  generated/rosbag2_storage_reductstore/compatibility.hpp)

add_library(${PROJECT_NAME} SHARED
  src/config.cpp
  src/reductstore_storage.cpp
)
target_include_directories(${PROJECT_NAME} PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}/generated>
  $<INSTALL_INTERFACE:include>
)
target_compile_features(${PROJECT_NAME} PUBLIC cxx_std_20)
target_link_libraries(${PROJECT_NAME} PUBLIC
  pluginlib::pluginlib
  rcutils::rcutils
  reductcpp::reductcpp
  rosbag2_storage::rosbag2_storage
  yaml-cpp
)
if(ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API)
  target_sources(${PROJECT_NAME} PRIVATE src/compat/message_definition_cache.cpp)
  target_link_libraries(${PROJECT_NAME} PRIVATE ament_index_cpp::ament_index_cpp)
endif()
pluginlib_export_plugin_description_file(rosbag2_storage plugin_description.xml)
ament_python_install_package(rosbag2_storage_reductstore_cli PACKAGE_DIR python/rosbag2_storage_reductstore_cli)

install(DIRECTORY include/ DESTINATION include PATTERN "*.in" EXCLUDE)
install(DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/generated/ DESTINATION include)
install(DIRECTORY config/ DESTINATION share/${PROJECT_NAME}/config)
install(FILES LICENSE LICENSE.apache2 DESTINATION share/${PROJECT_NAME})
install(TARGETS ${PROJECT_NAME}
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
)

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)
  find_package(ament_cmake_test REQUIRED)
  find_package(ament_lint_auto REQUIRED)
  # Jazzy is the formatting baseline; Humble's older Uncrustify disagrees with it.
  if(ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API)
    list(APPEND AMENT_LINT_AUTO_EXCLUDE ament_cmake_uncrustify)
  endif()
  ament_lint_auto_find_test_dependencies()

  ament_add_gtest(test_config test/test_config.cpp)
  target_link_libraries(test_config ${PROJECT_NAME})

  ament_add_gtest(test_storage test/test_storage.cpp)
  target_link_libraries(test_storage ${PROJECT_NAME})

  if(ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API)
    ament_add_gtest(test_message_definition_cache
      test/test_message_definition_cache.cpp src/compat/message_definition_cache.cpp)
    target_include_directories(test_message_definition_cache PRIVATE src)
    target_link_libraries(test_message_definition_cache
      ament_index_cpp::ament_index_cpp rcutils::rcutils)
  endif()

  ament_add_gtest(test_plugin test/test_plugin.cpp)
  target_link_libraries(test_plugin pluginlib::pluginlib rosbag2_storage::rosbag2_storage)

  ament_add_test(test_remote_cli
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test/test_remote_cli.py
    APPEND_ENV "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/python"
    GENERATE_RESULT_FOR_RETURN_CODE_ZERO)

  ament_add_test(test_installation
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test/test_installation.py
    GENERATE_RESULT_FOR_RETURN_CODE_ZERO)
endif()

ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)
ament_export_include_directories(include)
ament_export_libraries(${PROJECT_NAME})
ament_export_dependencies(pluginlib rcutils reductcpp_vendor reductcpp rosbag2_storage
  yaml_cpp_vendor yaml-cpp)
ament_package()
