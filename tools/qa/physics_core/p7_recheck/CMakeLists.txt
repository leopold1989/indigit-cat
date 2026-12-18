cmake_minimum_required(VERSION 3.20)
project(p7_recheck LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT VEHICLE_ROOT OR NOT VEHICLE_BUILD)
    message(FATAL_ERROR "VEHICLE_ROOT and VEHICLE_BUILD are required")
endif()
add_executable(p7_recheck_probe src/probe.cpp)
target_include_directories(p7_recheck_probe PRIVATE "${VEHICLE_ROOT}/include")
target_compile_options(p7_recheck_probe PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(p7_recheck_probe PRIVATE
    "${VEHICLE_BUILD}/libvehicle_core.a"
    "${VEHICLE_BUILD}/libvehicle_common.a")
