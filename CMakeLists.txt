cmake_minimum_required(VERSION 3.25)
project(DigitalVehicle VERSION 0.1.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
option(VEHICLE_DESKTOP "Build Qt desktop prototype" ON)
option(VEHICLE_INTERNAL_ORIGINAL_BODY "Include internal original display body (not for distribution)" ON)
set(VEHICLE_QT_MIN_VERSION 6.8 CACHE STRING "Minimum Qt version (6.8 for the supported desktop)")
option(VEHICLE_ENABLE_GTEST "Build GoogleTest-based tests (requires tools/thirdparty/gtest-install)" OFF)
option(VEHICLE_ENABLE_DESIGN_STUDY_TESTS "Register the optional Python 3.12.6 design-study test suite" OFF)
option(VEHICLE_INSTALL_DESIGN_STUDY "Install the optional stdlib-only longitudinal design-study tools" OFF)
# Infrastructure and formats do not depend on application or domain models.
add_library(vehicle_common src/common/sha256.cpp src/common/io.cpp)
target_include_directories(vehicle_common PUBLIC include)
add_library(vehicle_prototype_surrogate_admission src/prototype_surrogate_admission.cpp)
target_include_directories(vehicle_prototype_surrogate_admission PUBLIC include)
if(MSVC)
    target_compile_options(vehicle_prototype_surrogate_admission PRIVATE /W4 /utf-8)
else()
    target_compile_options(vehicle_prototype_surrogate_admission PRIVATE
        -Wall -Wextra -Wpedantic)
endif()
add_library(vehicle_prototype_validation_gate src/prototype_validation_gate.cpp)
target_include_directories(vehicle_prototype_validation_gate PUBLIC include)
if(MSVC)
    target_compile_options(vehicle_prototype_validation_gate PRIVATE /W4 /utf-8)
else()
    target_compile_options(vehicle_prototype_validation_gate PRIVATE
        -Wall -Wextra -Wpedantic)
endif()
add_library(vehicle_studio_assembly src/studio_assembly.cpp)
target_include_directories(vehicle_studio_assembly PUBLIC include)
target_link_libraries(vehicle_studio_assembly PUBLIC vehicle_common)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    include/vehicle/studio_assembly.hpp src/studio_assembly.cpp include/vehicle/studio_model.hpp)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/include/vehicle/studio_assembly.hpp" assembly_header_sha)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/src/studio_assembly.cpp" assembly_source_sha)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/include/vehicle/studio_model.hpp" assembly_parameters_sha)
string(SHA256 assembly_input_sha "${assembly_header_sha}:${assembly_source_sha}:${assembly_parameters_sha}")
target_compile_definitions(vehicle_studio_assembly PRIVATE VEHICLE_STUDIO_ASSEMBLY_SHA256="${assembly_input_sha}")
add_library(vehicle_studio_geometry src/studio_geometry.cpp)
target_include_directories(vehicle_studio_geometry PUBLIC include)
target_link_libraries(vehicle_studio_geometry PUBLIC vehicle_common)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    include/vehicle/studio_geometry.hpp src/studio_geometry.cpp include/vehicle/studio_model.hpp)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/include/vehicle/studio_geometry.hpp" studio_header_sha)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/src/studio_geometry.cpp" studio_source_sha)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/include/vehicle/studio_model.hpp" studio_parameters_sha)
string(SHA256 studio_input_sha "${studio_header_sha}:${studio_source_sha}:${studio_parameters_sha}")
target_compile_definitions(vehicle_studio_geometry PRIVATE VEHICLE_STUDIO_SOURCE_SHA256="${studio_input_sha}")
set(studio_display_sources src/studio_display.cpp src/studio_display_audit.cpp src/studio_display_payload.cpp)
add_library(vehicle_studio_display ${studio_display_sources})
target_include_directories(vehicle_studio_display PUBLIC include)
target_link_libraries(vehicle_studio_display PUBLIC vehicle_studio_geometry vehicle_studio_assembly)
set(vehicle_scene_sources src/vehicle_scene.cpp src/scene_fields.cpp src/scene_measured_slice.cpp)
set(display_input_hashes "")
foreach(display_input include/vehicle/studio_display.hpp ${studio_display_sources}
        src/studio_display_internal.hpp src/studio_display_export.cpp
        include/vehicle/display_parts.hpp include/vehicle/studio_model.hpp include/vehicle/studio_geometry.hpp src/studio_geometry.cpp
        include/vehicle/studio_assembly.hpp src/studio_assembly.cpp include/vehicle/neutral_body.hpp
        src/model_studio.cpp ${vehicle_scene_sources} src/scene_measured_slice.hpp src/model_studio.hpp src/vehicle_scene.hpp
        include/vehicle/tunnel_presentation.hpp CMakeLists.txt)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/${display_input}")
    file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${display_input}" display_input_hash)
    string(APPEND display_input_hashes "${display_input}:${display_input_hash};")
endforeach()
string(SHA256 display_input_sha "${display_input_hashes}")
target_compile_definitions(vehicle_studio_display PRIVATE VEHICLE_STUDIO_DISPLAY_SHA256="${display_input_sha}")
add_executable(vehicle_studio_display_export src/studio_display_export.cpp)
target_link_libraries(vehicle_studio_display_export PRIVATE vehicle_studio_display)
add_library(vehicle_json adapters/dynamic/strict_json.cpp)
target_include_directories(vehicle_json PUBLIC adapters/dynamic)
# Measured two-component slice import/tracing is presentation data, not a force model.
add_library(vehicle_mean_flow_import adapters/flow/mean_flow_import.cpp)
target_include_directories(vehicle_mean_flow_import PUBLIC adapters/flow include)
target_link_libraries(vehicle_mean_flow_import PUBLIC vehicle_common PRIVATE vehicle_json)
add_library(vehicle_core src/simulation.cpp src/extended.cpp src/lateral.cpp src/aero.cpp src/tire.cpp src/cycle.cpp src/fuel.cpp src/rwd.cpp src/dynamic_fuel.cpp src/component_vehicle.cpp src/prototype_catalog.cpp src/wheel_contact.cpp src/component_dynamics.cpp src/component_suspension.cpp)
target_sources(vehicle_core PRIVATE src/prototype_assembly.cpp)
target_sources(vehicle_core PRIVATE src/prototype_layout.cpp)
target_sources(vehicle_core PRIVATE src/prototype_constraints.cpp)
target_sources(vehicle_core PRIVATE src/prototype_design_space.cpp)
target_sources(vehicle_core PRIVATE src/prototype_study.cpp)
target_sources(vehicle_core PRIVATE src/prototype_uncertainty.cpp)
target_sources(vehicle_core PRIVATE src/prototype_measurement_plan.cpp)
target_sources(vehicle_core PRIVATE src/prototype_definition.cpp)
target_sources(vehicle_core PRIVATE src/prototype_dynamics.cpp)
target_sources(vehicle_core PRIVATE src/prototype_stage_ports.cpp src/prototype_powertrain.cpp)
target_sources(vehicle_core PRIVATE src/prototype_aero.cpp)
target_sources(vehicle_core PRIVATE src/prototype_electrical.cpp)
target_sources(vehicle_core PRIVATE src/prototype_thermal.cpp)
target_link_libraries(vehicle_core PUBLIC vehicle_common)
target_include_directories(vehicle_core PUBLIC include)
if(MSVC)
    target_compile_options(vehicle_core PRIVATE /W4 /utf-8)
else()
    target_compile_options(vehicle_core PRIVATE -Wall -Wextra -Wpedantic)
endif()
# Adapter: AeroMap text import (standard library only; depends on core, never the reverse).
add_library(vehicle_aero_import adapters/aero/aero_import.cpp)
target_link_libraries(vehicle_aero_import PUBLIC vehicle_core vehicle_common vehicle_json)
target_include_directories(vehicle_aero_import PUBLIC adapters/aero)
# Configuration, recording/replay and orchestration have distinct link boundaries.
add_library(vehicle_dynamic_config adapters/dynamic/dynamic_config.cpp)
target_link_libraries(vehicle_dynamic_config PUBLIC vehicle_core vehicle_json)
add_library(vehicle_prototype_import adapters/prototype/prototype_import.cpp)
target_include_directories(vehicle_prototype_import PUBLIC adapters/prototype)
target_link_libraries(vehicle_prototype_import PUBLIC vehicle_core PRIVATE vehicle_json)
add_library(vehicle_recording src/manifest.cpp src/dynamic_application.cpp src/dynamic_recording.cpp)
target_sources(vehicle_recording PRIVATE src/prototype_application.cpp src/prototype_recording.cpp
    src/prototype_joint_stage.cpp src/prototype_joint_integrator.cpp)
target_link_libraries(vehicle_recording PUBLIC vehicle_common vehicle_aero_import vehicle_dynamic_config)
# Session JSON is an input adapter. Recording and the solver consume typed definitions only.
add_library(vehicle_prototype_session_config
    adapters/prototype/prototype_session_config.cpp
    adapters/prototype/prototype_session_mechanical.cpp
    adapters/prototype/prototype_session_energy.cpp)
target_include_directories(vehicle_prototype_session_config PUBLIC adapters/prototype)
target_link_libraries(vehicle_prototype_session_config PUBLIC vehicle_recording vehicle_json
    PRIVATE vehicle_prototype_import)
# Compatibility entry point for existing CLI/Qt/application users.
add_library(vehicle_application src/experiment_report.cpp src/paired_experiment.cpp src/workbench_session.cpp
    src/prototype_report.cpp)
target_link_libraries(vehicle_application PUBLIC vehicle_recording)
add_library(vehicle_teaching
    src/prototype_teaching.cpp
    src/prototype_teaching_config.cpp
    src/prototype_teaching_lesson.cpp)
target_link_libraries(vehicle_teaching PUBLIC vehicle_application vehicle_prototype_import PRIVATE vehicle_json)
foreach(target vehicle_common vehicle_studio_assembly vehicle_studio_geometry vehicle_studio_display vehicle_json vehicle_mean_flow_import vehicle_dynamic_config vehicle_prototype_import vehicle_prototype_session_config vehicle_recording vehicle_application vehicle_teaching)
    if(MSVC)
        target_compile_options(${target} PRIVATE /W4 /utf-8)
    else()
        target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic)
    endif()
endforeach()
# Adapter: prescribed speed cycle import (standard library only).
add_library(vehicle_cycle_import adapters/cycle/cycle_import.cpp)
target_include_directories(vehicle_cycle_import PUBLIC adapters/cycle)
target_link_libraries(vehicle_cycle_import PUBLIC vehicle_core vehicle_common)
# Adapter: versioned baseline parameters (not wired into dynamics).
add_library(vehicle_baseline_params adapters/params/baseline_params.cpp)
target_include_directories(vehicle_baseline_params PUBLIC adapters/params)
target_link_libraries(vehicle_baseline_params PUBLIC vehicle_common)
add_executable(vehicle_cli src/headless.cpp src/cli/prototype_run.cpp src/cli/prototype_study.cpp)
target_link_libraries(vehicle_cli PRIVATE vehicle_application vehicle_prototype_session_config vehicle_cycle_import)
add_executable(vehicle_workbench_worker src/workbench_worker.cpp)
target_link_libraries(vehicle_workbench_worker PRIVATE vehicle_application vehicle_json)
if(MSVC)
    target_compile_options(vehicle_workbench_worker PRIVATE /W4 /utf-8)
else()
    target_compile_options(vehicle_workbench_worker PRIVATE -Wall -Wextra -Wpedantic)
endif()
add_executable(vehicle_data_checksum src/data_checksum.cpp)
target_link_libraries(vehicle_data_checksum PRIVATE vehicle_common)
add_executable(vehicle_geometry_export src/geometry_export.cpp)
target_include_directories(vehicle_geometry_export PRIVATE include)
target_link_libraries(vehicle_geometry_export PRIVATE vehicle_studio_geometry vehicle_studio_assembly)
# Bind the executable to the actual master/source bytes at configuration.
set(VEHICLE_GEOMETRY_HASH_INPUT "")
foreach(path include/vehicle/display_geometry.hpp include/vehicle/neutral_body.hpp src/geometry_export.cpp)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/${path}")
    file(SHA256 "${CMAKE_SOURCE_DIR}/${path}" sourceHash)
    string(APPEND VEHICLE_GEOMETRY_HASH_INPUT "${sourceHash}")
endforeach()
string(SHA256 VEHICLE_GEOMETRY_SOURCE_FINGERPRINT "${VEHICLE_GEOMETRY_HASH_INPUT}")
target_compile_definitions(vehicle_geometry_export PRIVATE
    VEHICLE_GEOMETRY_SOURCE_FINGERPRINT="${VEHICLE_GEOMETRY_SOURCE_FINGERPRINT}")
if(MINGW)
    target_link_options(vehicle_cli PRIVATE -municode)
endif()
if(VEHICLE_DESKTOP)
    find_package(Qt6 6.8.3 EXACT REQUIRED COMPONENTS Widgets OpenGLWidgets Qml Quick QuickWidgets)
    find_package(OpenGL REQUIRED)
    if(APPLE AND TARGET WrapOpenGL::WrapOpenGL)
        # Qt 6.8.3 still requests AGL. The default Command Line Tools SDK removed
        # that framework, and the installed Qt binaries do not reference AGL
        # symbols. Keep the default SDK: the older MacOSX15.4 SDK has AGL but
        # its libc++ has no floating-point std::from_chars.
        get_target_property(_vehicle_opengl_libs WrapOpenGL::WrapOpenGL INTERFACE_LINK_LIBRARIES)
        if(_vehicle_opengl_libs)
            set(_vehicle_opengl_filtered)
            foreach(_vehicle_opengl_lib IN LISTS _vehicle_opengl_libs)
                if(_vehicle_opengl_lib MATCHES "(^|[ /])AGL(\\.framework)?$"
                        OR _vehicle_opengl_lib STREQUAL "-framework AGL")
                    continue()
                endif()
                list(APPEND _vehicle_opengl_filtered "${_vehicle_opengl_lib}")
            endforeach()
            set_property(TARGET WrapOpenGL::WrapOpenGL
                PROPERTY INTERFACE_LINK_LIBRARIES "${_vehicle_opengl_filtered}")
        endif()
    endif()
    add_library(vehicle_ui_font_resources OBJECT)
    target_link_libraries(vehicle_ui_font_resources PRIVATE Qt6::Core)
    qt_add_resources(vehicle_ui_font_resources vehicle_ui_font
        PREFIX "/fonts"
        BASE "${CMAKE_CURRENT_SOURCE_DIR}/assets/fonts"
        FILES assets/fonts/SourceHanSansSC-VF.ttf assets/fonts/LICENSE.txt)
    # Optional CFD presentation adapter: no Python or solver needed to build it.
    add_library(vehicle_cfd_job_client src/cfd_job_client.cpp src/cfd_job_client.hpp)
    set_target_properties(vehicle_cfd_job_client PROPERTIES AUTOMOC ON)
    target_include_directories(vehicle_cfd_job_client PUBLIC src)
    target_link_libraries(vehicle_cfd_job_client PUBLIC Qt6::Core PRIVATE vehicle_json)
    add_library(vehicle_card_panel_bridge src/card_panel_bridge.cpp src/card_panel_bridge.hpp)
    set_target_properties(vehicle_card_panel_bridge PROPERTIES AUTOMOC ON)
    target_include_directories(vehicle_card_panel_bridge PUBLIC src)
    target_link_libraries(vehicle_card_panel_bridge PUBLIC Qt6::Widgets)
    add_library(vehicle_prototype_desktop
        src/desktop_prototype.cpp
        src/desktop_prototype_editor.cpp
        src/desktop_prototype_comparison.cpp
        src/desktop_prototype_teaching.cpp)
    target_include_directories(vehicle_prototype_desktop PUBLIC src)
    target_compile_definitions(vehicle_prototype_desktop PRIVATE
        VEHICLE_PROTOTYPE_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype")
    target_link_libraries(vehicle_prototype_desktop PUBLIC Qt6::Widgets
        PRIVATE vehicle_teaching vehicle_prototype_import)
    add_executable(vehicle_desktop WIN32 src/desktop.cpp src/desktop_prototype_qa.cpp src/model_studio.cpp src/card_panel_host.cpp src/paired_window.cpp ${vehicle_scene_sources} src/pressure_surface_import.cpp)
    target_link_libraries(vehicle_desktop PRIVATE vehicle_application vehicle_mean_flow_import vehicle_baseline_params vehicle_cfd_job_client vehicle_card_panel_bridge vehicle_prototype_desktop vehicle_ui_font_resources Qt6::Widgets Qt6::OpenGLWidgets Qt6::Qml Qt6::Quick Qt6::QuickWidgets OpenGL::GL)
    qt_add_resources(vehicle_desktop vehicle_card_panel
        PREFIX "/"
        FILES
            qml/CardPanel.qml
            qml/Card.qml
            qml/TinySlider.qml
            qml/ToggleRow.qml
            qml/ActionButton.qml
            qml/TelemetryChart.qml
            qml/PartCard.qml)
    target_compile_definitions(vehicle_desktop PRIVATE
        VEHICLE_INTERNAL_ORIGINAL_BODY=$<BOOL:${VEHICLE_INTERNAL_ORIGINAL_BODY}>
        VEHICLE_BASELINE_DIR="${CMAKE_CURRENT_SOURCE_DIR}/data/baseline")
    add_executable(vehicle_body_preview EXCLUDE_FROM_ALL tools/body_geometry/qt_preview.cpp ${vehicle_scene_sources} src/model_studio.cpp src/pressure_surface_import.cpp)
    target_include_directories(vehicle_body_preview PRIVATE src)
    target_link_libraries(vehicle_body_preview PRIVATE vehicle_application vehicle_mean_flow_import Qt6::Widgets Qt6::OpenGLWidgets OpenGL::GL)
    target_compile_definitions(vehicle_body_preview PRIVATE VEHICLE_INTERNAL_ORIGINAL_BODY=$<BOOL:${VEHICLE_INTERNAL_ORIGINAL_BODY}>)
    if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
        # The registered MinGW Debug workflow is also the interactive demo.
        # Optimize only presentation: keep -g and assertions, retain strict
        # floating-point rules, and leave all solver compilation flags intact.
        # This source property also applies to the native rendering tests.
        set_property(SOURCE ${vehicle_scene_sources} APPEND PROPERTY
            COMPILE_OPTIONS "$<$<CONFIG:Debug>:-O2>")
    endif()
    if(MSVC)
        target_compile_options(vehicle_desktop PRIVATE /utf-8)
    endif()
endif()

# Portable beta layout. Documentation may be supplied after configuration.
set(VEHICLE_DESIGN_STUDY_MODULES
    __init__ __main__ build_receipt bundle bundle_archive bundle_inventory bundle_replay bundle_rights
    bundle_types bundle_verify cli comparison comparison_types csv_headers definition definition_parts
    errors execution execution_evidence integrity json_input metrics native_contracts parameters paths
    planning process record_io record_types records replay replay_ledger replay_output replay_types
    report report_analysis report_data report_primitives report_render report_sections report_snapshot
    report_style result_types schema sensitivity sensitivity_definition sensitivity_ranking
    sensitivity_response sensitivity_schema sensitivity_types target_types targets templates)
set(VEHICLE_DESIGN_STUDY_FILES README.md DESIGN.md
    examples/legacy-ice.json examples/legacy-ev.json examples/extended-ice.json examples/extended-ev.json
    examples/workflow-ice.json examples/workflow-ev.json)
foreach(module IN LISTS VEHICLE_DESIGN_STUDY_MODULES)
    list(APPEND VEHICLE_DESIGN_STUDY_FILES "${module}.py")
endforeach()
if(VEHICLE_INSTALL_DESIGN_STUDY)
    foreach(path IN LISTS VEHICLE_DESIGN_STUDY_FILES)
        get_filename_component(directory "${path}" DIRECTORY)
        install(FILES "tools/design_study/${path}"
            DESTINATION "share/vehicle/tools/design_study/${directory}" COMPONENT design_study)
    endforeach()
endif()
install(TARGETS vehicle_cli vehicle_workbench_worker RUNTIME DESTINATION bin)
if(MINGW AND NOT VEHICLE_DESKTOP)
    # The headless Windows package has no windeployqt step. Use the runtime
    # belonging to the selected supported x64 POSIX/SEH compiler, not PATH.
    get_filename_component(VEHICLE_MINGW_BIN_DIR "${CMAKE_CXX_COMPILER}" DIRECTORY)
    foreach(runtime libgcc_s_seh-1.dll libstdc++-6.dll libwinpthread-1.dll)
        unset(VEHICLE_MINGW_RUNTIME)
        find_file(VEHICLE_MINGW_RUNTIME NAMES "${runtime}"
            PATHS "${VEHICLE_MINGW_BIN_DIR}" NO_DEFAULT_PATH NO_CACHE REQUIRED)
        install(FILES "${VEHICLE_MINGW_RUNTIME}" DESTINATION bin)
    endforeach()
endif()
if(VEHICLE_DESKTOP)
    install(TARGETS vehicle_desktop RUNTIME DESTINATION bin)
    install(FILES assets/fonts/LICENSE.txt assets/fonts/README.md
        DESTINATION share/licenses/indigit-cat/SourceHanSans)
    if(WIN32)
        get_target_property(VEHICLE_QMAKE_EXE Qt6::qmake IMPORTED_LOCATION)
        get_filename_component(VEHICLE_QT_BIN_DIR "${VEHICLE_QMAKE_EXE}" DIRECTORY)
        find_program(VEHICLE_WINDEPLOYQT_EXE NAMES windeployqt
            HINTS "${VEHICLE_QT_BIN_DIR}" NO_DEFAULT_PATH)
        if(VEHICLE_WINDEPLOYQT_EXE)
            set(VEHICLE_DEPLOY_CODE [[
                execute_process(
                    COMMAND "@VEHICLE_WINDEPLOYQT_EXE@" --compiler-runtime --no-translations --qmldir "@CMAKE_CURRENT_SOURCE_DIR@/qml"
                        "$ENV{DESTDIR}${CMAKE_INSTALL_PREFIX}/bin/$<TARGET_FILE_NAME:vehicle_desktop>"
                    RESULT_VARIABLE deploy_result)
                if(NOT "${deploy_result}" STREQUAL "0")
                    message(FATAL_ERROR "windeployqt failed: ${deploy_result}; beta package is incomplete")
                endif()
            ]])
            string(CONFIGURE "${VEHICLE_DEPLOY_CODE}" VEHICLE_DEPLOY_CODE @ONLY)
            install(CODE "${VEHICLE_DEPLOY_CODE}")
        else()
            message(WARNING "windeployqt was not found next to Qt qmake (${VEHICLE_QT_BIN_DIR}). Qt runtime deployment is unavailable; the Windows beta package will be incomplete.")
        endif()
    endif()
endif()
install(DIRECTORY data/baseline DESTINATION data FILES_MATCHING PATTERN "*.params")
install(DIRECTORY adapters/aero/examples/ DESTINATION examples/aero FILES_MATCHING PATTERN "*.aeromap")
install(FILES tests/data/sample-cycle.txt DESTINATION examples)
install(FILES docs/beta/README.md docs/beta/QUICKSTART.md docs/beta/LAB-01-ice-vs-ev.md
    docs/beta/BETA_AGREEMENT.md docs/beta/FEEDBACK_FORM.md DESTINATION docs/beta OPTIONAL)
install(FILES docs/beta/README.md DESTINATION . RENAME README-BETA.md OPTIONAL)
install(FILES LICENSES-PENDING.txt DESTINATION .)
execute_process(COMMAND git rev-parse --short HEAD
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
    RESULT_VARIABLE VEHICLE_GIT_RESULT OUTPUT_VARIABLE VEHICLE_GIT_HASH
    OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
if(NOT "${VEHICLE_GIT_RESULT}" STREQUAL "0" OR VEHICLE_GIT_HASH STREQUAL "")
    set(VEHICLE_GIT_HASH "unknown")
endif()
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/VERSION.txt"
    "DigitalVehicle ${PROJECT_VERSION}\ngit ${VEHICLE_GIT_HASH}\n")
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/VERSION.txt" DESTINATION .)
set(CPACK_GENERATOR ZIP)
find_program(VEHICLE_MAKENSIS_EXE NAMES makensis)
if(VEHICLE_MAKENSIS_EXE)
    list(APPEND CPACK_GENERATOR NSIS)
    set(CPACK_NSIS_EXECUTABLE "${VEHICLE_MAKENSIS_EXE}")
endif()
set(CPACK_PACKAGE_FILE_NAME "DigitalVehicle-${PROJECT_VERSION}-${CMAKE_SYSTEM_NAME}")
if(VEHICLE_INTERNAL_ORIGINAL_BODY)
    string(APPEND CPACK_PACKAGE_FILE_NAME "-INTERNAL-not-for-distribution")
endif()
include(CPack)
include(CTest)
# The actual desktop worker can run without widgets or an event loop.
if(VEHICLE_DESKTOP OR BUILD_TESTING)
    find_package(Threads REQUIRED)
    add_library(vehicle_desktop_session STATIC src/desktop_simulation_session.cpp)
    target_link_libraries(vehicle_desktop_session PUBLIC vehicle_recording Threads::Threads)
    if(MSVC)
        target_compile_options(vehicle_desktop_session PRIVATE /W4 /utf-8)
    else()
        target_compile_options(vehicle_desktop_session PRIVATE -Wall -Wextra -Wpedantic)
    endif()
endif()
option(VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS "Register stdlib Python native worker subprocess tests" OFF)
if(VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS)
    if(NOT BUILD_TESTING)
        message(FATAL_ERROR "VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS requires BUILD_TESTING=ON")
    endif()
    find_package(Python3 3.12.6 EXACT REQUIRED COMPONENTS Interpreter)
    add_test(NAME workbench.worker COMMAND "${CMAKE_COMMAND}" -E env
        "PYTHONNOUSERSITE=1" "PYTHONDONTWRITEBYTECODE=1"
        "VEHICLE_WORKER_BINARY=$<TARGET_FILE:vehicle_workbench_worker>"
        "VEHICLE_CLI_BINARY=$<TARGET_FILE:vehicle_cli>"
        "VEHICLE_WORKER_EVIDENCE=${CMAKE_CURRENT_BINARY_DIR}/workbench-worker-artifacts"
        "${Python3_EXECUTABLE}" -X utf8 -B -m unittest tests.workbench_worker_test -v)
    set_tests_properties(workbench.worker PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 120)
endif()
if(VEHICLE_DESKTOP)
    target_link_libraries(vehicle_desktop PRIVATE vehicle_desktop_session)
    target_compile_definitions(vehicle_desktop PRIVATE
        VEHICLE_DESKTOP_NATIVE_QA=$<BOOL:${BUILD_TESTING}>)
endif()
if(BUILD_TESTING)
    add_executable(vehicle_studio_display_tests tests/studio_display_tests.cpp)
    target_link_libraries(vehicle_studio_display_tests PRIVATE vehicle_studio_display)
    add_test(NAME studio.display COMMAND vehicle_studio_display_tests "studio-display-qa" "${CMAKE_CURRENT_SOURCE_DIR}")
    add_executable(vehicle_studio_geometry_tests tests/studio_geometry_tests.cpp)
    target_link_libraries(vehicle_studio_geometry_tests PRIVATE vehicle_studio_geometry)
    add_test(NAME studio.geometry COMMAND vehicle_studio_geometry_tests "studio-geometry-qa")
    add_executable(vehicle_studio_model_tests tests/studio_model_tests.cpp)
    target_include_directories(vehicle_studio_model_tests PRIVATE include)
    target_link_libraries(vehicle_studio_model_tests PRIVATE vehicle_studio_assembly)
    add_test(NAME scene.studio_model COMMAND vehicle_studio_model_tests)
    add_executable(vehicle_studio_assembly_tests tests/studio_assembly_tests.cpp)
    target_link_libraries(vehicle_studio_assembly_tests PRIVATE vehicle_studio_assembly vehicle_studio_display)
    add_test(NAME studio.assembly COMMAND vehicle_studio_assembly_tests "studio-assembly-qa")
    add_executable(vehicle_studio_material_hotspot_tests tests/studio_material_hotspot_tests.cpp)
    target_link_libraries(vehicle_studio_material_hotspot_tests PRIVATE vehicle_studio_display)
    add_test(NAME studio.material_hotspot COMMAND vehicle_studio_material_hotspot_tests)
    if(VEHICLE_DESKTOP AND WIN32)
        add_test(NAME desktop.model_studio COMMAND vehicle_desktop --model-studio-qa-dir "${CMAKE_CURRENT_BINARY_DIR}/model-studio-qa")
        set_tests_properties(desktop.model_studio PROPERTIES LABELS "native-qt" TIMEOUT 90)
    endif()
    add_executable(vehicle_display_parts_tests tests/display_parts_tests.cpp)
    target_include_directories(vehicle_display_parts_tests PRIVATE include)
    add_test(NAME scene.display_parts COMMAND vehicle_display_parts_tests)
    add_executable(vehicle_direct_rate_tests tests/direct_rate_tests.cpp)
    target_link_libraries(vehicle_direct_rate_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_direct_rate_tests PRIVATE VEHICLE_DYNAMIC_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data")
    foreach(name oracle config_replay atomicity stage_quadrature)
        add_test(NAME direct_rate.${name} COMMAND vehicle_direct_rate_tests ${name})
    endforeach()
    add_executable(vehicle_component_dynamics_tests tests/component_dynamics_tests.cpp)
    target_link_libraries(vehicle_component_dynamics_tests PRIVATE vehicle_core)
    foreach(name straight_oracle small_slip_limit yaw_moment closed_energy refinement domain_exit rejected_stage_atomicity nonfinite_force)
        add_test(NAME component_dynamics.${name} COMMAND vehicle_component_dynamics_tests ${name})
    endforeach()
    add_executable(vehicle_component_suspension_tests tests/component_suspension_tests.cpp)
    add_executable(vehicle_prototype_powertrain_tests tests/prototype_powertrain_tests.cpp)
    target_link_libraries(vehicle_prototype_powertrain_tests PRIVATE vehicle_core)
    foreach(name shaft_balance outside_map map_oracles stage_derivatives ownership_atomicity integration_refinement prescribed_retention)
        add_test(NAME prototype_powertrain.${name} COMMAND vehicle_prototype_powertrain_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_aero_tests tests/prototype_aero_tests.cpp)
    target_link_libraries(vehicle_prototype_aero_tests PRIVATE vehicle_core)
    foreach(name wrench_transform reject_unconverged)
        add_test(NAME prototype_aero.${name} COMMAND vehicle_prototype_aero_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_electrical_tests tests/prototype_electrical_tests.cpp)
    target_link_libraries(vehicle_prototype_electrical_tests PRIVATE vehicle_core)
    foreach(name energy_cycle reject_infeasible reject_unmapped_negative_dc)
        add_test(NAME prototype_electrical.${name} COMMAND vehicle_prototype_electrical_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_thermal_tests tests/prototype_thermal_tests.cpp)
    target_link_libraries(vehicle_prototype_thermal_tests PRIVATE vehicle_core)
    foreach(name continuous_limit rollback)
        add_test(NAME prototype_thermal.${name} COMMAND vehicle_prototype_thermal_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_session_config_tests tests/prototype_session_config_tests.cpp)
    target_link_libraries(vehicle_prototype_session_config_tests PRIVATE vehicle_prototype_session_config)
    target_compile_definitions(vehicle_prototype_session_config_tests PRIVATE
        VEHICLE_PROTOTYPE_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype")
    foreach(name loaded_mechanical embedded_joint reject_frozen)
        add_test(NAME prototype_session_config.${name} COMMAND vehicle_prototype_session_config_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_session_tests tests/prototype_session_tests.cpp tests/prototype_joint_tests.cpp)
    target_link_libraries(vehicle_prototype_session_tests PRIVATE vehicle_recording vehicle_prototype_import)
    target_compile_definitions(vehicle_prototype_session_tests PRIVATE
        VEHICLE_PROTOTYPE_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype")
    foreach(name run_replay cancel_atomic joint_quadrature joint_auxiliary_rejection joint_late_mechanical_rollback joint_stage_limits joint_snapshot_compatibility)
        add_test(NAME prototype_session.${name} COMMAND vehicle_prototype_session_tests ${name})
    endforeach()
    add_test(NAME prototype_recording.write_failure COMMAND vehicle_prototype_session_tests write_failure)
    add_executable(vehicle_prototype_drive_tests tests/prototype_drive_tests.cpp)
    target_link_libraries(vehicle_prototype_drive_tests PRIVATE vehicle_core)
    target_compile_definitions(vehicle_prototype_drive_tests PRIVATE TASK13_EVIDENCE_DIR="${CMAKE_CURRENT_BINARY_DIR}/Testing/Task13")
    foreach(name general_static rotated_carrier prescribed_work coupled_pitch rejected_stage invalid_inputs)
        add_test(NAME prototype_drive.${name} COMMAND vehicle_prototype_drive_tests ${name})
    endforeach()
    target_link_libraries(vehicle_component_suspension_tests PRIVATE vehicle_core)
    # Stage-A diagnostics: the failure record names the source HEAD it was built from.
    target_compile_definitions(vehicle_component_suspension_tests PRIVATE VEHICLE_SOURCE_HEAD=${VEHICLE_GIT_HASH})
    foreach(name momentum_cancellation static_load_oracle ownership_oracle static_equilibrium accel_brake left_right single_bump coupled_energy refinement lift_rejected travel_limit angle_domain double_transfer_guard atomic_failure)
        add_test(NAME suspension.${name} COMMAND vehicle_component_suspension_tests ${name})
    endforeach()
    set_tests_properties(suspension.refinement PROPERTIES COST 1000)
    set_tests_properties(prototype_drive.coupled_pitch PROPERTIES COST 900)
    set_tests_properties(suspension.coupled_energy PROPERTIES COST 800)
    set_tests_properties(suspension.static_equilibrium PROPERTIES COST 700)
    add_executable(vehicle_wheel_contact_tests tests/wheel_contact_tests.cpp)
    target_link_libraries(vehicle_wheel_contact_tests PRIVATE vehicle_core)
    foreach(name general_provider four_wheel_frame combined_slip standstill speed_transition reverse_rejected nonpositive_load out_of_domain missing_coefficients)
        add_test(NAME wheel_contact.${name} COMMAND vehicle_wheel_contact_tests ${name})
    endforeach()
    add_executable(vehicle_component_tests tests/component_vehicle_tests.cpp)
    target_link_libraries(vehicle_component_tests PRIVATE vehicle_core vehicle_common)
    foreach(name geometry mass_partition provenance immutable_config inconsistent_geometry invalid_inertia missing_parameter unknown_source)
        add_test(NAME component.${name} COMMAND vehicle_component_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_catalog_tests tests/prototype_catalog_tests.cpp)
    add_executable(vehicle_prototype_import_tests tests/prototype_import_tests.cpp)
    target_link_libraries(vehicle_prototype_import_tests PRIVATE vehicle_prototype_import vehicle_json)
    target_compile_definitions(vehicle_prototype_import_tests PRIVATE
        VEHICLE_PROTOTYPE_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype")
    foreach(name roundtrip reject_malformed)
        add_test(NAME prototype_import.${name} COMMAND vehicle_prototype_import_tests ${name})
    endforeach()
    target_link_libraries(vehicle_prototype_catalog_tests PRIVATE vehicle_core)
    foreach(name roundtrip reject_invalid)
        add_test(NAME prototype_catalog.${name} COMMAND vehicle_prototype_catalog_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_constraints_tests tests/prototype_constraints_tests.cpp)
    add_executable(vehicle_prototype_space_tests tests/prototype_space_tests.cpp)
    target_link_libraries(vehicle_prototype_space_tests PRIVATE vehicle_core)
    foreach(name deterministic reject_derived)
        add_test(NAME prototype_space.${name} COMMAND vehicle_prototype_space_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_study_tests tests/prototype_study_tests.cpp)
    target_link_libraries(vehicle_prototype_study_tests PRIVATE vehicle_core)
    add_test(NAME prototype_study.budget_cancel_resume
        COMMAND vehicle_prototype_study_tests budget_cancel_resume)
    add_executable(vehicle_prototype_teaching_tests tests/prototype_teaching_tests.cpp)
    target_link_libraries(vehicle_prototype_teaching_tests PRIVATE vehicle_teaching vehicle_json)
    target_compile_definitions(vehicle_prototype_teaching_tests PRIVATE
        VEHICLE_PROTOTYPE_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype")
    foreach(name mass_position drive_ratio tire_grip cooling_limited)
        add_test(NAME prototype_teaching.${name} COMMAND vehicle_prototype_teaching_tests ${name}
            "${CMAKE_CURRENT_BINARY_DIR}/prototype-teaching-${name}")
    endforeach()
    foreach(lesson mass-position drive-ratio tire-grip)
        add_test(NAME prototype_teaching.${lesson}.cli_replay COMMAND "${CMAKE_COMMAND}"
            "-DTEACHING_TESTS=$<TARGET_FILE:vehicle_prototype_teaching_tests>"
            "-DCLI=$<TARGET_FILE:vehicle_cli>"
            "-DLESSON=${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype/teaching-${lesson}.json"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/prototype-teaching-cli-${lesson}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/prototype_teaching_cli_test.cmake")
    endforeach()
    add_executable(vehicle_prototype_search_tests tests/prototype_search_tests.cpp)
    target_link_libraries(vehicle_prototype_search_tests PRIVATE vehicle_core)
    foreach(name known_front all_infeasible)
        add_test(NAME prototype_search.${name}
            COMMAND vehicle_prototype_search_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_uncertainty_tests tests/prototype_uncertainty_tests.cpp)
    target_link_libraries(vehicle_prototype_uncertainty_tests PRIVATE vehicle_core)
    foreach(name ranking_flip correlated_sources)
        add_test(NAME prototype_uncertainty.${name}
            COMMAND vehicle_prototype_uncertainty_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_measurement_tests tests/prototype_measurement_tests.cpp)
    target_link_libraries(vehicle_prototype_measurement_tests PRIVATE vehicle_core)
    foreach(name traceable_priority no_evidence)
        add_test(NAME prototype_measurement.${name}
            COMMAND vehicle_prototype_measurement_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_report_tests tests/prototype_report_tests.cpp)
    target_link_libraries(vehicle_prototype_report_tests PRIVATE vehicle_application)
    add_test(NAME prototype_report.tamper_and_escape
        COMMAND vehicle_prototype_report_tests tamper_and_escape)
    add_test(NAME prototype_report.cli_replay COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>"
        "-DSTUDY=${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype/study-small.json"
        "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/prototype-report-cli"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/prototype_report_cli_test.cmake")
    target_link_libraries(vehicle_prototype_constraints_tests PRIVATE vehicle_core)
    foreach(name analytic_bounds unknown_required target_states invalid_inputs)
        add_test(NAME prototype_constraints.${name} COMMAND vehicle_prototype_constraints_tests ${name})
    endforeach()
    # These tests link infrastructure alone, enforcing the module boundary.
    add_executable(vehicle_prototype_assembly_tests tests/prototype_assembly_tests.cpp)
    add_executable(vehicle_prototype_layout_tests tests/prototype_layout_tests.cpp)
    target_link_libraries(vehicle_prototype_layout_tests PRIVATE vehicle_core)
    foreach(name placement invalid_frame boundaries distances sloped_ground unknown overlap conservative overflow identity)
        add_test(NAME prototype_layout.${name} COMMAND vehicle_prototype_layout_tests ${name})
    endforeach()
    target_link_libraries(vehicle_prototype_assembly_tests PRIVATE vehicle_core)
    foreach(name worked_values offset_rotated reject_duplicate reject_inputs legacy_roundtrip legacy_rejections rotor_partition nested_ownership mount_transform_nested mount_transform_moved_battery mount_transform_unavailable)
        add_test(NAME prototype_assembly.${name} COMMAND vehicle_prototype_assembly_tests ${name})
    endforeach()
    add_executable(vehicle_common_tests tests/common_tests.cpp)
    target_link_libraries(vehicle_common_tests PRIVATE vehicle_common)
    foreach(name hash bounds files scratch foreign_content)
        add_test(NAME common.${name} COMMAND vehicle_common_tests ${name})
    endforeach()
    add_executable(vehicle_prototype_surrogate_admission_tests
        tests/prototype_surrogate_admission_tests.cpp)
    target_link_libraries(vehicle_prototype_surrogate_admission_tests PRIVATE
        vehicle_prototype_surrogate_admission)
    add_test(NAME prototype_surrogate.reject_unadmitted
        COMMAND vehicle_prototype_surrogate_admission_tests reject_unadmitted)
    add_executable(vehicle_prototype_validation_gate_tests
        tests/prototype_validation_gate_tests.cpp)
    target_link_libraries(vehicle_prototype_validation_gate_tests PRIVATE
        vehicle_prototype_validation_gate)
    foreach(name reject_fake_holdout retain_over_threshold missing_holdout_blocked)
        add_test(NAME prototype_validation.${name}
            COMMAND vehicle_prototype_validation_gate_tests ${name})
    endforeach()
    add_executable(vehicle_aero_allocation_tests tests/aero_allocation_tests.cpp)
    target_link_libraries(vehicle_aero_allocation_tests PRIVATE vehicle_aero_import)
    target_compile_definitions(vehicle_aero_allocation_tests PRIVATE
        VEHICLE_AERO_EXAMPLE="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-demo.aeromap")
    add_test(NAME hardening.aero_allocation COMMAND vehicle_aero_allocation_tests)
    add_executable(vehicle_engineering_hardening_tests tests/engineering_hardening_tests.cpp)
    target_link_libraries(vehicle_engineering_hardening_tests PRIVATE vehicle_application)
    foreach(name integers integer_rejection scratch_ownership input_limits csv_nul replay_preflight)
        add_test(NAME hardening.${name} COMMAND vehicle_engineering_hardening_tests ${name})
    endforeach()
    add_executable(vehicle_paired_tests tests/paired_experiment_tests.cpp)
    target_link_libraries(vehicle_paired_tests PRIVATE vehicle_application)
    if(MSVC)
        target_compile_options(vehicle_paired_tests PRIVATE /utf-8)
    endif()
    foreach(name equality swap invalid atomicity lifecycle limits bundle)
        add_test(NAME paired.${name} COMMAND vehicle_paired_tests ${name})
    endforeach()
    add_test(NAME paired.cli COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/paired-cli"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/paired_cli_test.cmake")
    add_executable(vehicle_experiment_report_tests tests/experiment_report_tests.cpp)
    target_link_libraries(vehicle_experiment_report_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_experiment_report_tests PRIVATE
        VEHICLE_PLANAR_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap")
    if(MSVC)
        target_compile_options(vehicle_experiment_report_tests PRIVATE /utf-8)
    endif()
    foreach(name single schemas comparison statuses degenerate extremes missing_metadata escaping identity malformed paths limits output)
        add_test(NAME report.${name} COMMAND vehicle_experiment_report_tests ${name})
    endforeach()
    add_test(NAME report.cli COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>"
        "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/experiment-report-cli"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/experiment_report_cli_test.cmake")
    add_test(NAME data.checksums COMMAND vehicle_data_checksum --root "${CMAKE_CURRENT_SOURCE_DIR}")
    foreach(mode tamper missing malformed)
        add_test(NAME data.${mode} COMMAND "${CMAKE_COMMAND}"
            "-DCHECKSUM=$<TARGET_FILE:vehicle_data_checksum>"
            "-DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/data-checksum-${mode}"
            "-DMODE=${mode}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/data_checksum_test.cmake")
    endforeach()
    add_test(NAME data.traversal COMMAND "${CMAKE_COMMAND}"
        "-DCHECKSUM=$<TARGET_FILE:vehicle_data_checksum>"
        "-DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}"
        "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/data-checksum-traversal"
        "-DMODE=traversal"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/data_checksum_test.cmake")
    add_executable(vehicle_tire_tests tests/tire_tests.cpp)
    target_link_libraries(vehicle_tire_tests PRIVATE vehicle_core)
    foreach(name analytic invalid_inputs provenance golden combined_slip combined_denominator pac02_smoke)
        add_test(NAME tire.${name} COMMAND vehicle_tire_tests ${name})
    endforeach()
    # Candidate only; run manually with a NEW directory under the authorized evidence attempt.
    add_executable(vehicle_native_recording_format_tests tests/native_recording_format_tests.cpp)
    target_link_libraries(vehicle_native_recording_format_tests PRIVATE vehicle_application vehicle_json)
    target_compile_definitions(vehicle_native_recording_format_tests PRIVATE
        VEHICLE_SOURCE_ROOT="${CMAKE_CURRENT_SOURCE_DIR}"
        VEHICLE_PLANAR_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap")
    if(MSVC)
        target_compile_options(vehicle_native_recording_format_tests PRIVATE /utf-8)
    endif()
    add_executable(vehicle_workbench_session_tests tests/workbench_session_tests.cpp)
    target_link_libraries(vehicle_workbench_session_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_workbench_session_tests PRIVATE
        VEHICLE_DYNAMIC_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data")
    add_test(NAME workbench.session COMMAND vehicle_workbench_session_tests
        "${CMAKE_CURRENT_BINARY_DIR}/workbench-session-artifacts")
    set_tests_properties(workbench.session PROPERTIES TIMEOUT 60)
    add_executable(vehicle_desktop_session_tests tests/desktop_simulation_session_tests.cpp)
    target_include_directories(vehicle_desktop_session_tests PRIVATE src)
    target_link_libraries(vehicle_desktop_session_tests PRIVATE vehicle_desktop_session)
    foreach(name legacy extended dynamic faults queue in_flight capacity shutdown invalid_reset)
        add_test(NAME desktop_session.${name} COMMAND vehicle_desktop_session_tests ${name}
            "${CMAKE_CURRENT_SOURCE_DIR}/tests/data/dynamic-d1.json")
    endforeach()
    add_executable(vehicle_dynamic_session_tests tests/dynamic_session_tests.cpp)
    target_link_libraries(vehicle_dynamic_session_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_dynamic_session_tests PRIVATE
        VEHICLE_DYNAMIC_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data")
    foreach(name lifecycle mixed_d1 mixed_d2 frozen_reset capacity allocation_failure solver_failure entry_compat file_failure)
        add_test(NAME dynamic_session.${name} COMMAND vehicle_dynamic_session_tests ${name})
    endforeach()
    add_executable(vehicle_dynamic_production_tests tests/dynamic_production_tests.cpp)
    target_link_libraries(vehicle_dynamic_production_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_dynamic_production_tests PRIVATE
        VEHICLE_DYNAMIC_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data"
        VEHICLE_BASELINE_FILE="${CMAKE_CURRENT_SOURCE_DIR}/data/baseline/bmw-330i-sedan-rwd-2024-us.params")
    foreach(name required_fields strict_json provenance_units canonical_optional uint64_exact domain_maps)
        add_test(NAME dynamic_config.${name} COMMAND vehicle_dynamic_production_tests ${name})
    endforeach()
    foreach(name schema_ports replay_tamper frozen_input string_encoding io_failures path_ownership)
        add_test(NAME dynamic_recording.${name} COMMAND vehicle_dynamic_production_tests ${name})
    endforeach()
    foreach(name strict unicode replay)
        add_test(NAME dynamic_cli.${name} COMMAND "${CMAKE_COMMAND}"
            "-DCLI=$<TARGET_FILE:vehicle_cli>" "-DDATA=${CMAKE_CURRENT_SOURCE_DIR}/tests/data"
            "-DBASELINE=${CMAKE_CURRENT_SOURCE_DIR}/data/baseline/bmw-330i-sedan-rwd-2024-us.params"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/dynamic-cli-${name}" "-DSELECTOR=${name}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/dynamic_cli_test.cmake")
    endforeach()
    foreach(name happy unknown_field existing_output old_manifest replay_dispatch ev_assumed
                 mechanical_only mechanical_electrical mechanical_thermal mechanical_electrical_thermal
                 joint_missing_field joint_wrong_type joint_unknown_field joint_illegal_soc
                 joint_illegal_temperature joint_nonpositive_tolerance joint_missing_dc_port
                 joint_empty_torque_time definition_hash source_hash wrong_units)
        add_test(NAME prototype_cli.${name} COMMAND "${CMAKE_COMMAND}"
            "-DCLI=$<TARGET_FILE:vehicle_cli>" "-DDATA=${CMAKE_CURRENT_SOURCE_DIR}/tests/data"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/prototype-cli-${name}" "-DSELECTOR=${name}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/prototype_cli_test.cmake")
    endforeach()
    add_test(NAME prototype_study.matches_single_runs COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>"
        "-DSTUDY=${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype/study-small.json"
        "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/prototype-study-matches-single-runs"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/prototype_study_cli_test.cmake")
    foreach(name identity_oracle study_replay rejected_step_atomicity
                 late_mechanical_failure late_electrical_failure late_thermal_failure
                 tamper_and_existing_output)
        add_test(NAME prototype_joint_cli.${name} COMMAND "${CMAKE_COMMAND}"
            "-DCLI=$<TARGET_FILE:vehicle_cli>"
            "-DDATA=${CMAKE_CURRENT_SOURCE_DIR}/tests/data"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/prototype-joint-cli-${name}"
            "-DSELECTOR=${name}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/prototype_joint_cli_test.cmake")
        set_tests_properties(prototype_joint_cli.${name} PROPERTIES TIMEOUT 180)
    endforeach()
    add_executable(vehicle_dynamic_fuel_tests tests/dynamic_fuel_tests.cpp)
    target_link_libraries(vehicle_dynamic_fuel_tests PRIVATE vehicle_application)
    foreach(name initial_oracle dynamic_trace stage_quadrature bsfc_nodes_edges strict_domain_sources backdrive_dfco
                 late_atomicity rejection_no_double_fuel negative_quadrature memory_compatibility bound_refinement
                 tiny_terminal unrepresentable_inventory retry_exhaustion)
        add_test(NAME dynamic_fuel.${name} COMMAND vehicle_dynamic_fuel_tests ${name})
    endforeach()
    add_executable(vehicle_rwd_tests tests/rwd_tests.cpp)
    target_link_libraries(vehicle_rwd_tests PRIVATE vehicle_core)
    foreach(name drive_authorities backdrive_authorities slip_capability strict_configuration strict_query
                 numeric_extremes loss_resolution metadata_policy source_freeze bridge_oracle
                 bridge_zero_idle bridge_dfco_unavailable bridge_strict_domain held_atomicity)
        add_test(NAME rwd.${name} COMMAND vehicle_rwd_tests ${name})
    endforeach()
    add_executable(vehicle_fuel_tests tests/fuel_tests.cpp)
    target_link_libraries(vehicle_fuel_tests PRIVATE vehicle_core)
    foreach(name hand_oracle bilinear strict_domain idle dfco unavailable metadata invalid_input
                 held_atomicity candidate_identity failure_atomicity initialization)
        add_test(NAME fuel.${name} COMMAND vehicle_fuel_tests ${name})
    endforeach()
    add_executable(vehicle_tests tests/simulation_tests.cpp)
    target_link_libraries(vehicle_tests PRIVATE vehicle_core)
    foreach(name constant_speed constant_acceleration coasting_energy braking tailwind
                 convergence determinism invalid_config lifecycle finite_end_power
                 traction_budget powertrain_models failure_atomicity)
        add_test(NAME physics.${name} COMMAND vehicle_tests ${name})
    endforeach()
    add_test(NAME cli.native_arguments COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/cli-native-arguments"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cli_native_arguments.cmake")
    add_test(NAME cli.export COMMAND vehicle_cli --duration 0.1 --output "${CMAKE_CURRENT_BINARY_DIR}/test-results.csv")
    add_test(NAME cli.reject-invalid COMMAND vehicle_cli --duration nan)
    add_test(NAME cli.unicode-export COMMAND vehicle_cli --duration 0.01 --output "${CMAKE_CURRENT_BINARY_DIR}/中文记录.csv")
    add_test(NAME cli.write-failure COMMAND vehicle_cli --duration 0.01 --output "${CMAKE_CURRENT_BINARY_DIR}/missing-output-directory/result.csv")
    set_tests_properties(cli.reject-invalid PROPERTIES WILL_FAIL TRUE)
    set_tests_properties(cli.write-failure PROPERTIES WILL_FAIL TRUE)
    add_executable(vehicle_extended_tests tests/extended_tests.cpp)
    target_link_libraries(vehicle_extended_tests PRIVATE vehicle_core)
    foreach(name launch_slip thermal_cooling engine_warmup shift_boost environment energy convergence
                 endpoint_ay endpoint_ay_symmetry endpoint_ay_refinement tiny_terminal step_exhaustion
                 nonpositive_axle zero_contact load_failure_atomicity cg_aero_loads contact_moment_balance load_solver_reject lifecycle_invalid determinism braking_rest load_transfer lateral_turn lateral_load_transfer ev)
        add_test(NAME extended.${name} COMMAND vehicle_extended_tests extended.${name})
    endforeach()
    add_test(NAME cli.extended-export COMMAND vehicle_cli --model extended --powertrain combustion --duration 0.1
        --output "${CMAKE_CURRENT_BINARY_DIR}/extended-results.csv")
    add_executable(vehicle_lateral_tests tests/lateral_tests.cpp)
    target_link_libraries(vehicle_lateral_tests PRIVATE vehicle_core)
    foreach(name steady_gain_understeer neutral_steer steady_radius stability_boundary
                 convergence_order invalid_input nonfinite_state stage_overflow endpoint_overflow
                 radius_nonfinite_steer gradient_invalid_parameters analytic_overflow
                 singular_steady_state analytic_reference external_equilibrium)
        add_test(NAME lateral.${name} COMMAND vehicle_lateral_tests ${name})
    endforeach()
    add_executable(vehicle_aero_tests tests/aero_tests.cpp)
    target_link_libraries(vehicle_aero_tests PRIVATE vehicle_aero_import)
    target_compile_definitions(vehicle_aero_tests PRIVATE
        VEHICLE_AERO_EXAMPLE="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-demo.aeromap")
    foreach(name import_reject_missing_units frame_conversion_equivalence out_of_domain unsupported_attitude stage_parse stage_reject stage_lookup)
        add_test(NAME aero.${name} COMMAND vehicle_aero_tests aero.${name})
    endforeach()
    add_executable(vehicle_aeromap_integration_tests tests/aeromap_integration_tests.cpp)
    add_executable(vehicle_aeromap_manifest_tests tests/aeromap_manifest_tests.cpp)
    foreach(target vehicle_aeromap_integration_tests vehicle_aeromap_manifest_tests)
        target_link_libraries(${target} PRIVATE vehicle_application)
        target_compile_definitions(${target} PRIVATE
            VEHICLE_PLANAR_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap"
            VEHICLE_STAGE_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-stage.aeromap.json"
            VEHICLE_STAGE_APPROVED_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-stage-approved.aeromap.json"
            VEHICLE_SIX_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-demo.aeromap")
    endforeach()
    foreach(name a1_analytic a2_domain a3_ownership a4_default_preservation a5_atomicity
                 a9_zero_air a10_unsupported split_convergence applied_vs_sampled)
        add_test(NAME aeromap_integration.${name} COMMAND vehicle_aeromap_integration_tests ${name})
    endforeach()
    foreach(name a6_replay a7_tamper a11_records a12_unvalidated a13_stage_freeze a14_stage_format_conflict a15_stage_cli_unsupported a16_stage_replay_unsupported a17_stage_approved_policy)
        add_test(NAME aeromap_manifest.${name} COMMAND vehicle_aeromap_manifest_tests ${name})
    endforeach()
    add_test(NAME cli.aeromap-a8-config COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>"
        "-DMAP=${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap"
        "-DSIX=${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-demo.aeromap"
        "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/aeromap-cli"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/aeromap_cli_test.cmake")
    add_executable(vehicle_cycle_tests tests/cycle_tests.cpp)
    target_link_libraries(vehicle_cycle_tests PRIVATE vehicle_cycle_import)
    target_compile_definitions(vehicle_cycle_tests PRIVATE
        VEHICLE_CYCLE_SAMPLE="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/sample-cycle.txt")
    foreach(name constant_speed_analytic inertia_only_trapezoid power_sign_change_analytic import_rejects)
        add_test(NAME cycle.${name} COMMAND vehicle_cycle_tests cycle.${name})
    endforeach()
    add_test(NAME cli.cycle-energy COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>"
        "-DSAMPLE=${CMAKE_CURRENT_SOURCE_DIR}/tests/data/sample-cycle.txt"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cycle_cli_test.cmake")
    add_executable(vehicle_params_tests tests/params_tests.cpp)
    target_link_libraries(vehicle_params_tests PRIVATE vehicle_baseline_params)
    target_compile_definitions(vehicle_params_tests PRIVATE
        VEHICLE_BASELINE_DIR="${CMAKE_CURRENT_SOURCE_DIR}/data/baseline")
    foreach(name baseline_files_valid reject_missing_provenance missing_not_defaulted)
        add_test(NAME params.${name} COMMAND vehicle_params_tests params.${name})
    endforeach()
    add_executable(vehicle_scene_geometry_tests tests/scene_geometry_tests.cpp)
    target_include_directories(vehicle_scene_geometry_tests PRIVATE include)
    add_test(NAME scene.airflow_envelope_determinism COMMAND vehicle_scene_geometry_tests)
    add_executable(vehicle_tunnel_geometry_tests tests/tunnel_geometry_tests.cpp)
    target_include_directories(vehicle_tunnel_geometry_tests PRIVATE include)
    add_test(NAME scene.tunnel_rounded_geometry COMMAND vehicle_tunnel_geometry_tests)
    add_executable(vehicle_tunnel_presentation_tests tests/tunnel_presentation_tests.cpp)
    target_include_directories(vehicle_tunnel_presentation_tests PRIVATE include)
    add_test(NAME scene.tunnel_presentation COMMAND vehicle_tunnel_presentation_tests)
    add_executable(vehicle_mean_flow_tests tests/mean_flow_tests.cpp)
    target_link_libraries(vehicle_mean_flow_tests PRIVATE vehicle_mean_flow_import vehicle_json)
    add_test(NAME flow.mean_field COMMAND vehicle_mean_flow_tests)
    add_executable(vehicle_scene_measured_slice_tests tests/scene_measured_slice_tests.cpp src/scene_measured_slice.cpp)
    target_include_directories(vehicle_scene_measured_slice_tests PRIVATE src)
    target_link_libraries(vehicle_scene_measured_slice_tests PRIVATE vehicle_mean_flow_import)
    add_test(NAME scene.measured_slice COMMAND vehicle_scene_measured_slice_tests)
    add_executable(vehicle_body_geometry_tests tests/body_geometry_tests.cpp)
    target_include_directories(vehicle_body_geometry_tests PRIVATE include)
    target_link_libraries(vehicle_body_geometry_tests PRIVATE vehicle_studio_geometry vehicle_studio_assembly)
    add_test(NAME scene.body_master_patches COMMAND vehicle_body_geometry_tests)
    add_executable(smoke_geometry_tests tests/smoke_geometry_tests.cpp)
    target_include_directories(smoke_geometry_tests PRIVATE include)
    add_test(NAME scene.smoke_phase COMMAND smoke_geometry_tests phase)
    add_test(NAME scene.smoke_bounds COMMAND smoke_geometry_tests bounds)
    add_executable(smoke_generation_tests tests/smoke_generation_tests.cpp)
    target_include_directories(smoke_generation_tests PRIVATE include)
    add_test(NAME scene.smoke_geometry COMMAND smoke_generation_tests geometry)
    add_test(NAME scene.smoke_cache COMMAND smoke_generation_tests cache)
    if(WIN32)
        add_test(NAME qa.wind_smoke_evidence COMMAND powershell.exe -NoProfile -ExecutionPolicy Bypass
            -File "${CMAKE_CURRENT_SOURCE_DIR}/tests/wind_smoke_evidence_tests.ps1"
            -Work "${CMAKE_CURRENT_BINARY_DIR}/wind-smoke-evidence-fixtures")
    endif()
    add_executable(vehicle_scientific_colormap_tests tests/scientific_colormap_tests.cpp)
    target_include_directories(vehicle_scientific_colormap_tests PRIVATE include)
    foreach(name range constant invalid extreme)
        add_test(NAME pressure.colormap_${name} COMMAND vehicle_scientific_colormap_tests ${name})
    endforeach()
    add_executable(vehicle_pressure_surface_tests tests/pressure_surface_tests.cpp)
    target_include_directories(vehicle_pressure_surface_tests PRIVATE include)
    add_test(NAME pressure.local_surface_integral COMMAND vehicle_pressure_surface_tests)
    if(VEHICLE_DESKTOP)
        set(VEHICLE_CFD_TEST_PYTHON "" CACHE FILEPATH "Explicit Python interpreter for optional real CFD CLI client tests")
        set(VEHICLE_CFD_TEST_EVIDENCE "${CMAKE_CURRENT_BINARY_DIR}/cfd-qt-client" CACHE PATH "Owned CFD client test evidence directory")
        if(VEHICLE_CFD_TEST_PYTHON)
            if(NOT IS_ABSOLUTE "${VEHICLE_CFD_TEST_PYTHON}" OR NOT EXISTS "${VEHICLE_CFD_TEST_PYTHON}")
                message(FATAL_ERROR "VEHICLE_CFD_TEST_PYTHON must name an existing absolute interpreter path")
            endif()
            add_executable(vehicle_cfd_job_client_tests tests/cfd_job_client_tests.cpp)
            target_link_libraries(vehicle_cfd_job_client_tests PRIVATE vehicle_cfd_job_client)
            add_test(NAME cfd.qt_client COMMAND vehicle_cfd_job_client_tests
                "${VEHICLE_CFD_TEST_PYTHON}" "${CMAKE_CURRENT_SOURCE_DIR}" "${VEHICLE_CFD_TEST_EVIDENCE}")
            set_tests_properties(cfd.qt_client PROPERTIES LABELS "qt-core;real-cli;software-only" TIMEOUT 90)
            add_test(NAME cfd.qt_job COMMAND "${CMAKE_COMMAND}"
                "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
                "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
                "-DPYTHON=${VEHICLE_CFD_TEST_PYTHON}"
                "-DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cfd_qt_job_test.cmake")
            set_tests_properties(cfd.qt_job PROPERTIES LABELS "native-qt;real-cli;software-only" TIMEOUT 360)
            if(WIN32)
                set_tests_properties(cfd.qt_job PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
            else()
                set_tests_properties(cfd.qt_job PROPERTIES DISABLED TRUE)
            endif()
        endif()
        add_test(NAME cfd.qt_fields COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/cfd-field-qa"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cfd_field_view_test.cmake")
        set_tests_properties(cfd.qt_fields PROPERTIES LABELS "native-qt;software-only" TIMEOUT 180)
        if(WIN32)
            set_tests_properties(cfd.qt_fields PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(cfd.qt_fields PROPERTIES DISABLED TRUE)
        endif()
        add_test(NAME cfd.qt_map_replay COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
            "-DCLI=$<TARGET_FILE:vehicle_cli>"
            "-DMAP=${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-stage.aeromap.json"
            "-DMAP_APPROVED=${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-stage-approved.aeromap.json"
            "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/cfd-map-replay-qa"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cfd_qt_map_replay_test.cmake")
        set_tests_properties(cfd.qt_map_replay PROPERTIES LABELS "native-qt;software-only" TIMEOUT 180)
        if(WIN32)
            set_tests_properties(cfd.qt_map_replay PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(cfd.qt_map_replay PROPERTIES DISABLED TRUE)
        endif()
        add_executable(vehicle_desktop_workbench_tests tests/desktop_workbench_tests.cpp)
        target_include_directories(vehicle_desktop_workbench_tests PRIVATE src include)
        target_link_libraries(vehicle_desktop_workbench_tests PRIVATE Qt6::Widgets vehicle_ui_font_resources)
        if(MSVC)
            target_compile_options(vehicle_desktop_workbench_tests PRIVATE /utf-8)
        endif()
        add_test(NAME desktop.workbench COMMAND vehicle_desktop_workbench_tests)
        set_tests_properties(desktop.workbench PROPERTIES LABELS "qt-widgets" TIMEOUT 30)
        if(WIN32)
            set_tests_properties(desktop.workbench PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(desktop.workbench PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
        endif()
        find_package(Qt6 6.8.3 EXACT REQUIRED COMPONENTS Test)
        target_link_libraries(vehicle_desktop PRIVATE Qt6::Test)
        target_compile_definitions(vehicle_desktop PRIVATE
            VEHICLE_CARD_QA_DYNAMIC_CONFIG="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/dynamic-d1.json")
        add_executable(vehicle_prototype_desktop_tests tests/prototype_desktop_tests.cpp)
        target_link_libraries(vehicle_prototype_desktop_tests PRIVATE
            vehicle_prototype_desktop vehicle_prototype_import)
        target_compile_definitions(vehicle_prototype_desktop_tests PRIVATE
            VEHICLE_PROTOTYPE_DATA="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/prototype")
        foreach(name component_layout snapshot_compare teaching_flow)
            add_test(NAME prototype_desktop.${name}
                COMMAND vehicle_prototype_desktop_tests ${name})
            set_tests_properties(prototype_desktop.${name} PROPERTIES
                LABELS "qt-widgets;prototype" TIMEOUT 30)
            if(WIN32)
                set_tests_properties(prototype_desktop.${name} PROPERTIES
                    ENVIRONMENT "QT_QPA_PLATFORM=windows")
            else()
                set_tests_properties(prototype_desktop.${name} PROPERTIES
                    ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
            endif()
        endforeach()
        add_executable(vehicle_card_ui_native_tests tests/card_ui_native_tests.cpp src/card_panel_host.cpp)
        set_target_properties(vehicle_card_ui_native_tests PROPERTIES AUTOMOC ON)
        target_include_directories(vehicle_card_ui_native_tests PRIVATE src)
        target_link_libraries(vehicle_card_ui_native_tests PRIVATE Qt6::Core Qt6::Test)
        add_test(NAME desktop.card_ui_cli COMMAND vehicle_card_ui_native_tests)
        set_tests_properties(desktop.card_ui_cli PROPERTIES LABELS "qt-core;qa-contract" TIMEOUT 30)
        foreach(mode cards fallback dpi125 dpi150)
            set(scale 1)
            set(qa_mode cards)
            set(suffix "")
            if(mode STREQUAL fallback)
                set(qa_mode fallback)
                set(suffix _fallback)
            elseif(mode STREQUAL dpi125)
                set(scale 1.25)
                set(suffix _dpi125)
            elseif(mode STREQUAL dpi150)
                set(scale 1.5)
                set(suffix _dpi150)
            endif()
            add_test(NAME desktop.card_ui${suffix} COMMAND "${CMAKE_COMMAND}"
                "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
                "-DDYNAMIC_CONFIG=${CMAKE_CURRENT_SOURCE_DIR}/tests/data/dynamic-d1.json"
                "-DMODE=${qa_mode}" "-DSCALE=${scale}"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_card_ui_test.cmake")
        endforeach()
        add_test(NAME desktop.explode_parts COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_explode_test.cmake")
        set(card_native_tests desktop.card_ui desktop.card_ui_fallback desktop.card_ui_dpi125 desktop.card_ui_dpi150 desktop.explode_parts)
        add_executable(vehicle_display_part_scene_tests tests/display_part_scene_tests.cpp ${vehicle_scene_sources} src/pressure_surface_import.cpp src/model_studio.cpp)
        target_include_directories(vehicle_display_part_scene_tests PRIVATE src)
        target_link_libraries(vehicle_display_part_scene_tests PRIVATE vehicle_application vehicle_mean_flow_import Qt6::Widgets Qt6::OpenGLWidgets Qt6::Test OpenGL::GL)
        target_compile_definitions(vehicle_display_part_scene_tests PRIVATE VEHICLE_INTERNAL_ORIGINAL_BODY=$<BOOL:${VEHICLE_INTERNAL_ORIGINAL_BODY}>)
        if(MSVC)
            target_compile_options(vehicle_display_part_scene_tests PRIVATE /utf-8)
        endif()
        add_test(NAME scene.display_part_scene COMMAND "${CMAKE_COMMAND}"
            "-DSCENE_TEST=$<TARGET_FILE:vehicle_display_part_scene_tests>" "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/display_part_scene_test.cmake")
        list(APPEND card_native_tests scene.display_part_scene)
        set_tests_properties(${card_native_tests} PROPERTIES LABELS "native-qt;req052" TIMEOUT 180 RUN_SERIAL TRUE)
        if(WIN32)
            set_tests_properties(${card_native_tests} PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(${card_native_tests} PROPERTIES DISABLED TRUE)
        endif()
        add_executable(vehicle_card_panel_bridge_tests tests/card_panel_bridge_tests.cpp)
        set_target_properties(vehicle_card_panel_bridge_tests PROPERTIES AUTOMOC ON)
        target_include_directories(vehicle_card_panel_bridge_tests PRIVATE include)
        target_link_libraries(vehicle_card_panel_bridge_tests PRIVATE vehicle_card_panel_bridge Qt6::Test)
        if(MSVC)
            target_compile_options(vehicle_card_panel_bridge_tests PRIVATE /utf-8)
        endif()
        add_test(NAME desktop.card_bridge COMMAND vehicle_card_panel_bridge_tests)
        set_tests_properties(desktop.card_bridge PROPERTIES LABELS "qt-widgets" TIMEOUT 30)
        if(WIN32)
            set_tests_properties(desktop.card_bridge PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(desktop.card_bridge PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
        endif()
        add_test(NAME scene.smoke_qt_shader COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/tunnel-qt"
            "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/tunnel_qt_test.cmake")
        set_tests_properties(scene.smoke_qt_shader PROPERTIES LABELS "native-qt" TIMEOUT 25)
        add_test(NAME scene.smoke_qt_depth COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/tunnel-qt"
            -DMODE=depth "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/tunnel_qt_test.cmake")
        set_tests_properties(scene.smoke_qt_depth PROPERTIES LABELS "native-qt" TIMEOUT 150)
        add_test(NAME scene.smoke_qt_presentation COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/tunnel-qt"
            -DMODE=presentation "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/tunnel_qt_test.cmake")
        set_tests_properties(scene.smoke_qt_presentation PROPERTIES LABELS "native-qt" TIMEOUT 150)
        foreach(pair "matrix;600" "lifecycle;240" "paired;120" "fallback;120" "timing;60" "hud;60" "turbine;60")
            list(GET pair 0 mode)
            list(GET pair 1 limit)
            add_test(NAME scene.smoke_qt_${mode} COMMAND "${CMAKE_COMMAND}"
                "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/tunnel-qt"
                "-DMODE=${mode}" "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/tunnel_qt_test.cmake")
            set_tests_properties(scene.smoke_qt_${mode} PROPERTIES LABELS "native-qt" TIMEOUT ${limit})
        endforeach()
        if(WIN32)
            set_tests_properties(scene.smoke_qt_shader PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
            set_tests_properties(scene.smoke_qt_depth PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
            set_tests_properties(scene.smoke_qt_presentation PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
            set_tests_properties(scene.smoke_qt_matrix scene.smoke_qt_lifecycle scene.smoke_qt_paired scene.smoke_qt_turbine
                scene.smoke_qt_fallback scene.smoke_qt_timing scene.smoke_qt_hud PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        endif()
        add_test(NAME paired.qt_native COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/paired-qt"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/paired_qt_test.cmake")
        set_tests_properties(paired.qt_native PROPERTIES LABELS "native-qt" TIMEOUT 50)
        if(WIN32)
            set_tests_properties(paired.qt_native PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(paired.qt_native PROPERTIES DISABLED TRUE)
        endif()
        add_executable(vehicle_pressure_import_tests tests/pressure_import_tests.cpp tests/camera_input_tests.cpp src/pressure_surface_import.cpp ${vehicle_scene_sources} src/model_studio.cpp)
        target_include_directories(vehicle_pressure_import_tests PRIVATE src)
        target_link_libraries(vehicle_pressure_import_tests PRIVATE vehicle_application vehicle_mean_flow_import Qt6::Widgets Qt6::OpenGLWidgets OpenGL::GL)
        target_compile_definitions(vehicle_pressure_import_tests PRIVATE VEHICLE_INTERNAL_ORIGINAL_BODY=$<BOOL:${VEHICLE_INTERNAL_ORIGINAL_BODY}>)
        if(MSVC)
            target_compile_options(vehicle_pressure_import_tests PRIVATE /utf-8)
        endif()
        add_test(NAME pressure.qt_import_transaction COMMAND vehicle_pressure_import_tests)
        add_test(NAME scene.camera_keyboard COMMAND vehicle_pressure_import_tests camera)
        add_test(NAME desktop.ui_layout COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
            "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_ui_test.cmake")
        foreach(window_scale IN ITEMS 1 1.25 1.5)
            string(REPLACE "." "_" scale_suffix "${window_scale}")
            set(window_fit_test "desktop.window_fit_${scale_suffix}")
            add_test(NAME ${window_fit_test} COMMAND "${CMAKE_COMMAND}"
                "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>" "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
                "-DSCALE=${window_scale}" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_window_fit_test.cmake")
            set_tests_properties(${window_fit_test} PROPERTIES LABELS "native-qt;geometry-only" TIMEOUT 60
                SKIP_REGULAR_EXPRESSION "WINDOW_FIT_LIMITED_ENVIRONMENT")
            if(WIN32)
                set_tests_properties(${window_fit_test} PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
            else()
                set_tests_properties(${window_fit_test} PROPERTIES DISABLED TRUE)
            endif()
        endforeach()
        add_test(NAME desktop.workbench_native COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
            "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_workbench_test.cmake")
        set_tests_properties(desktop.workbench_native PROPERTIES LABELS "native-qt" TIMEOUT 70)
        if(WIN32)
            set_tests_properties(desktop.workbench_native PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(desktop.workbench_native PROPERTIES DISABLED TRUE)
        endif()
        set_tests_properties(desktop.ui_layout PROPERTIES LABELS "native-qt" TIMEOUT 210
            SKIP_REGULAR_EXPRESSION "REQ-040_LIMITED_ENVIRONMENT")
        if(WIN32)
            set_tests_properties(desktop.ui_layout PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(desktop.ui_layout PROPERTIES DISABLED TRUE)
        endif()
        add_test(NAME desktop.inspection_qa COMMAND "${CMAKE_COMMAND}"
            "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
            "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_inspection_test.cmake")
        set_tests_properties(desktop.inspection_qa PROPERTIES LABELS "native-qt" TIMEOUT 70)
        if(WIN32)
            set_tests_properties(desktop.inspection_qa PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(desktop.inspection_qa PROPERTIES DISABLED TRUE)
        endif()
        set_tests_properties(scene.camera_keyboard PROPERTIES LABELS "native-qt" TIMEOUT 30)
        foreach(dpi IN ITEMS 125 150)
            if(dpi EQUAL 125)
                set(uiScale 1.25)
            else()
                set(uiScale 1.5)
            endif()
            add_test(NAME desktop.ui_layout_dpi${dpi} COMMAND "${CMAKE_COMMAND}"
                "-DDESKTOP=$<TARGET_FILE:vehicle_desktop>"
                "-DBINARY_ROOT=${CMAKE_CURRENT_BINARY_DIR}" "-DSCALE=${uiScale}"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/desktop_ui_test.cmake")
            set_tests_properties(desktop.ui_layout_dpi${dpi} PROPERTIES LABELS "native-qt" TIMEOUT 210
                SKIP_REGULAR_EXPRESSION "REQ-040_LIMITED_ENVIRONMENT")
            if(WIN32)
                set_tests_properties(desktop.ui_layout_dpi${dpi} PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
            else()
                set_tests_properties(desktop.ui_layout_dpi${dpi} PROPERTIES DISABLED TRUE)
            endif()
        endforeach()
        if(WIN32)
            set_tests_properties(scene.camera_keyboard PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(scene.camera_keyboard PROPERTIES DISABLED TRUE)
        endif()
        if(WIN32)
            set_tests_properties(pressure.qt_import_transaction PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=windows")
        else()
            set_tests_properties(pressure.qt_import_transaction PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
        endif()
    endif()
    add_executable(vehicle_grade_tests tests/grade_tests.cpp)
    target_link_libraries(vehicle_grade_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_grade_tests PRIVATE
        VEHICLE_PLANAR_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap")
    foreach(name geometry downhill uphill_stop invalid extended recording)
        add_test(NAME physics.grade_${name} COMMAND vehicle_grade_tests ${name})
    endforeach()
    add_executable(vehicle_manifest_tests tests/manifest_tests.cpp)
    target_link_libraries(vehicle_manifest_tests PRIVATE vehicle_application)
    foreach(name manifest_roundtrip replay_determinism write_failure_explicit)
        add_test(NAME cli.${name} COMMAND vehicle_manifest_tests cli.${name})
    endforeach()
    add_executable(vehicle_model_identity_tests tests/model_identity_tests.cpp)
    target_link_libraries(vehicle_model_identity_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_model_identity_tests PRIVATE
        VEHICLE_IDENTITY_FIXTURES="${CMAKE_CURRENT_SOURCE_DIR}/tests/data/model-identity/c939731")
    foreach(name unsupported_version mixed_contract unchanged_legacy)
        add_test(NAME identity.${name} COMMAND vehicle_model_identity_tests ${name})
    endforeach()
    add_executable(vehicle_partial_replay_tests tests/partial_replay_tests.cpp)
    target_link_libraries(vehicle_partial_replay_tests PRIVATE vehicle_application)
    target_compile_definitions(vehicle_partial_replay_tests PRIVATE
        VEHICLE_PLANAR_MAP="${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap")
    foreach(name stop_zero partial_prefix hot_ice_shifts braking_rest_replay lateral_crosswind_replay
                 clipped_terminal_replay tiny_terminal_replay old_manifest_replay unreachable_steps frozen_precision audit_scheduling
                 mapped_partial_replay mapped_old_manifest_replay)
        add_test(NAME cli.${name} COMMAND vehicle_partial_replay_tests ${name})
    endforeach()
    add_test(NAME cli.merge_cross_regression COMMAND "${CMAKE_COMMAND}"
        "-DCLI=$<TARGET_FILE:vehicle_cli>"
        "-DDATA=${CMAKE_CURRENT_SOURCE_DIR}/tests/data"
        "-DMAP=${CMAKE_CURRENT_SOURCE_DIR}/adapters/aero/examples/assumed-planar.aeromap"
        "-DWORK=${CMAKE_CURRENT_BINARY_DIR}/merge-cross-regression"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/merge_cross_regression_test.cmake")
    # End-to-end CLI replay of the manifest written by cli.export.
    add_test(NAME cli.replay-export COMMAND vehicle_cli --replay "${CMAKE_CURRENT_BINARY_DIR}/test-results.csv.manifest.json")
    set_tests_properties(cli.export PROPERTIES FIXTURES_SETUP cli_export)
    set_tests_properties(cli.replay-export PROPERTIES FIXTURES_REQUIRED cli_export)
    add_test(NAME package.install_layout COMMAND "${CMAKE_COMMAND}"
        "-DINTERNAL_ORIGINAL_BODY=${VEHICLE_INTERNAL_ORIGINAL_BODY}"
        "-DBUILD_DIR=${CMAKE_CURRENT_BINARY_DIR}"
        "-DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}"
        "-DPREFIX=${CMAKE_CURRENT_BINARY_DIR}/install-layout"
        "-DCONFIG=$<CONFIG>"
        "-DCLI_NAME=$<TARGET_FILE_NAME:vehicle_cli>"
        "-DSTUDY_INSTALL=${VEHICLE_INSTALL_DESIGN_STUDY}"
        "-DSTUDY_FILES=${VEHICLE_DESIGN_STUDY_FILES}"
        "-DDESKTOP_NAME=$<IF:$<BOOL:${VEHICLE_DESKTOP}>,vehicle_desktop${CMAKE_EXECUTABLE_SUFFIX},>"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/package_install_test.cmake")
endif()
if(VEHICLE_ENABLE_DESIGN_STUDY_TESTS)
    if(NOT BUILD_TESTING)
        message(FATAL_ERROR "VEHICLE_ENABLE_DESIGN_STUDY_TESTS requires BUILD_TESTING=ON")
    endif()
    find_package(Python3 3.12.6 EXACT REQUIRED COMPONENTS Interpreter)
    add_test(NAME design_study.python COMMAND "${CMAKE_COMMAND}" -E env
        "PYTHONDONTWRITEBYTECODE=1" "PYTHONIOENCODING=utf-8"
        "VEHICLE_STUDY_CMAKE=${CMAKE_COMMAND}"
        "VEHICLE_STUDY_CMAKE_CXX_COMPILER=${CMAKE_CXX_COMPILER}"
        "VEHICLE_STUDY_CMAKE_MAKE_PROGRAM=${CMAKE_MAKE_PROGRAM}"
        "${Python3_EXECUTABLE}" -m unittest discover -s tests/design_study -v)
    set_tests_properties(design_study.python PROPERTIES
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 300)
endif()
if(BUILD_TESTING AND VEHICLE_ENABLE_GTEST)
    find_package(GTest CONFIG REQUIRED)
    add_executable(vehicle_gtest tests/gtest_demo.cpp)
    target_link_libraries(vehicle_gtest PRIVATE vehicle_core GTest::gtest_main)
    add_test(NAME gtest.demo COMMAND vehicle_gtest)
endif()

if(BUILD_TESTING)
    # Keep the solver cases and their assertions intact. Serialize the expensive
    # integrations even when a caller selects parallel CTest execution.
    set(vehicle_long_tests
        prototype_drive.coupled_pitch
        prototype_powertrain.integration_refinement
        suspension.static_equilibrium
        suspension.accel_brake
        suspension.left_right
        suspension.coupled_energy
        suspension.refinement)
    get_property(vehicle_tests DIRECTORY PROPERTY TESTS)
    foreach(vehicle_test IN LISTS vehicle_tests)
        if(vehicle_test IN_LIST vehicle_long_tests)
            set_property(TEST "${vehicle_test}" APPEND PROPERTY LABELS long)
        else()
            set_property(TEST "${vehicle_test}" APPEND PROPERTY LABELS fast)
        endif()
    endforeach()
    set_tests_properties(${vehicle_long_tests} PROPERTIES RUN_SERIAL TRUE TIMEOUT 3600)
    set_tests_properties(prototype_drive.coupled_pitch suspension.refinement PROPERTIES TIMEOUT 7200)
    set_property(TEST prototype_drive.coupled_pitch APPEND PROPERTY ENVIRONMENT TASK13_QA_CHANNEL=ctest)
endif()

# Optional code-quality targets. Never part of the default build; run explicitly, e.g.
#   cmake --build --preset windows-mingw-debug --target format-check
# The tree is fully formatted (clang-format 18.1.3); format-check must exit 0. Other major versions may differ.
find_program(CLANG_FORMAT_EXE NAMES clang-format HINTS "${CMAKE_SOURCE_DIR}/tools/llvm/bin")
find_program(CLANG_TIDY_EXE NAMES clang-tidy HINTS "${CMAKE_SOURCE_DIR}/tools/llvm/bin")
file(GLOB_RECURSE VEHICLE_QUALITY_SOURCES CONFIGURE_DEPENDS
    "${CMAKE_SOURCE_DIR}/src/*.cpp" "${CMAKE_SOURCE_DIR}/src/*.hpp"
    "${CMAKE_SOURCE_DIR}/include/*.hpp" "${CMAKE_SOURCE_DIR}/tests/*.cpp"
    "${CMAKE_SOURCE_DIR}/adapters/aero/*.cpp" "${CMAKE_SOURCE_DIR}/adapters/aero/*.hpp"
    "${CMAKE_SOURCE_DIR}/adapters/params/*.cpp" "${CMAKE_SOURCE_DIR}/adapters/params/*.hpp"
    "${CMAKE_SOURCE_DIR}/adapters/cycle/*.cpp" "${CMAKE_SOURCE_DIR}/adapters/cycle/*.hpp"
    "${CMAKE_SOURCE_DIR}/adapters/flow/*.cpp" "${CMAKE_SOURCE_DIR}/adapters/flow/*.hpp"
    "${CMAKE_SOURCE_DIR}/adapters/dynamic/*.cpp" "${CMAKE_SOURCE_DIR}/adapters/dynamic/*.hpp"
    "${CMAKE_SOURCE_DIR}/adapters/prototype/*.cpp" "${CMAKE_SOURCE_DIR}/adapters/prototype/*.hpp")
if(CLANG_FORMAT_EXE)
    add_custom_target(format-check
        COMMAND "${CLANG_FORMAT_EXE}" --dry-run --Werror ${VEHICLE_QUALITY_SOURCES}
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        COMMENT "clang-format --dry-run (read-only)")
endif()
if(CLANG_TIDY_EXE)
    add_custom_target(lint
        COMMAND "${CLANG_TIDY_EXE}" ${VEHICLE_QUALITY_SOURCES} --
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        COMMENT "clang-tidy on tracked sources")
endif()

# All native consumers of model_studio.cpp use the same indexed Float64 master.
foreach(studio_consumer vehicle_desktop vehicle_body_preview vehicle_display_part_scene_tests vehicle_pressure_import_tests vehicle_studio_model_tests)
    if(TARGET ${studio_consumer})
        target_link_libraries(${studio_consumer} PRIVATE vehicle_studio_geometry vehicle_studio_assembly vehicle_studio_display)
    endif()
endforeach()
