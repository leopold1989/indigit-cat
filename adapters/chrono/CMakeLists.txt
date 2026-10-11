cmake_minimum_required(VERSION 3.25)
project(vehicle_chrono_adapter LANGUAGES CXX)

# Standalone MSVC project: adapter check for the Chrono multibody backend.
# It is intentionally separate from the MinGW prototype build so that MSVC and
# MinGW binaries never mix. See adapters/chrono/README.md.
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Chrono package components: only "Vehicle" exists (core is always included);
# the model library is exported as the target Chrono::ChronoModels_vehicle.
find_package(Chrono REQUIRED COMPONENTS Vehicle)

add_executable(vehicle_chrono_check
    vehicle_backend.cpp
    vehicle_backend_main.cpp
)
target_link_libraries(vehicle_chrono_check PRIVATE
    Chrono::Chrono_core
    Chrono::Chrono_vehicle
    Chrono::ChronoModels_vehicle
)
if(MSVC)
    target_compile_options(vehicle_chrono_check PRIVATE /W4 /utf-8)
endif()
