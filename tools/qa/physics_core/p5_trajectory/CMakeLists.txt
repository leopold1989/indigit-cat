cmake_minimum_required(VERSION 3.25)
project(p5_trajectory LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(VEHICLE_SOURCE_DIR "" CACHE PATH "Unmodified indigit-cat source root")
set(VEHICLE_BUILD_DIR "" CACHE PATH "Out-of-tree build that already contains libvehicle_core.a")

if(NOT VEHICLE_SOURCE_DIR OR NOT VEHICLE_BUILD_DIR)
    message(FATAL_ERROR "Set VEHICLE_SOURCE_DIR and VEHICLE_BUILD_DIR")
endif()

add_executable(p5_trajectory_probe src/probe.cpp)
target_include_directories(p5_trajectory_probe PRIVATE "${VEHICLE_SOURCE_DIR}/include")
target_link_libraries(p5_trajectory_probe PRIVATE
    "${VEHICLE_BUILD_DIR}/libvehicle_core.a"
    "${VEHICLE_BUILD_DIR}/libvehicle_common.a")
target_compile_options(p5_trajectory_probe PRIVATE -Wall -Wextra -Wpedantic)
