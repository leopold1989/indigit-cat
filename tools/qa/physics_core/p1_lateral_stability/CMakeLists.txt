cmake_minimum_required(VERSION 3.25)
project(p1_lateral_stability LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT MSVC)
    add_compile_options(-Wall -Wextra -Wpedantic)
endif()

add_executable(p1_lateral_reference src/reference_main.cpp)
target_include_directories(p1_lateral_reference PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)

set(VEHICLE_INCLUDE "" CACHE PATH "Unmodified vehicle include directory")
set(VEHICLE_CORE_LIB "" CACHE FILEPATH "Baseline libvehicle_core.a")
set(VEHICLE_COMMON_LIB "" CACHE FILEPATH "Baseline libvehicle_common.a")

add_executable(p1_lateral_probe src/probe_main.cpp)
target_include_directories(p1_lateral_probe PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${VEHICLE_INCLUDE})
target_link_libraries(p1_lateral_probe PRIVATE ${VEHICLE_CORE_LIB} ${VEHICLE_COMMON_LIB})
