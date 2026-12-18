cmake_minimum_required(VERSION 3.25)
project(p3_aero_admission LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT DEFINED VEHICLE_REPO)
    set(VEHICLE_REPO "${CMAKE_CURRENT_LIST_DIR}/../../../..")
endif()
if(NOT DEFINED VEHICLE_CORE_BUILD)
    message(FATAL_ERROR "Set VEHICLE_CORE_BUILD to the out-of-tree build that contains libvehicle_core.a")
endif()

set(VEHICLE_CORE_LIB "${VEHICLE_CORE_BUILD}/libvehicle_core.a")
set(VEHICLE_COMMON_LIB "${VEHICLE_CORE_BUILD}/libvehicle_common.a")
if(NOT EXISTS "${VEHICLE_CORE_LIB}" OR NOT EXISTS "${VEHICLE_COMMON_LIB}")
    message(FATAL_ERROR "vehicle_core archives were not found in ${VEHICLE_CORE_BUILD}")
endif()

add_executable(p3_aero_admission_probe
    admit_probe.cpp
    independent_reference.cpp)
target_include_directories(p3_aero_admission_probe PRIVATE "${VEHICLE_REPO}/include")
target_compile_options(p3_aero_admission_probe PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(p3_aero_admission_probe PRIVATE "${VEHICLE_CORE_LIB}" "${VEHICLE_COMMON_LIB}")
