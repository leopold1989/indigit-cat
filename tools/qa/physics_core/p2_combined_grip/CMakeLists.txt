cmake_minimum_required(VERSION 3.25)
project(p2_combined_grip LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT VEHICLE_SOURCE_DIR OR NOT VEHICLE_BUILD_DIR)
    message(FATAL_ERROR "Set VEHICLE_SOURCE_DIR and VEHICLE_BUILD_DIR to the unmodified tree and its out-of-tree build.")
endif()

add_executable(p2_combined_grip_probe probe.cpp)
target_include_directories(p2_combined_grip_probe PRIVATE "${VEHICLE_SOURCE_DIR}/include")
target_compile_options(p2_combined_grip_probe PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(p2_combined_grip_probe PRIVATE
    "${VEHICLE_BUILD_DIR}/libvehicle_core.a"
    "${VEHICLE_BUILD_DIR}/libvehicle_common.a")
