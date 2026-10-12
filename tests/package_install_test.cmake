# REQ-004 software layout/replay check, not scientific or Windows deployment validation.
file(REMOVE_RECURSE "${PREFIX}")
execute_process(COMMAND "${CMAKE_COMMAND}" --install "${BUILD_DIR}"
    --prefix "${PREFIX}" --config "${CONFIG}"
    RESULT_VARIABLE result OUTPUT_VARIABLE output ERROR_VARIABLE error)
if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR "Install failed (${result}): ${output}${error}")
endif()

set(required "bin/${CLI_NAME}" README.md LICENSES-PENDING.txt VERSION.txt
    examples/sample-cycle.txt)
if(NOT DESKTOP_NAME STREQUAL "")
    list(APPEND required "bin/${DESKTOP_NAME}")
endif()
file(GLOB baseline RELATIVE "${SOURCE_DIR}" "${SOURCE_DIR}/data/baseline/*.params")
file(GLOB_RECURSE aero RELATIVE "${SOURCE_DIR}/adapters/aero/examples"
    LIST_DIRECTORIES false "${SOURCE_DIR}/adapters/aero/examples/*")
file(GLOB_RECURSE beta RELATIVE "${SOURCE_DIR}"
    LIST_DIRECTORIES false "${SOURCE_DIR}/docs/beta/*")
list(APPEND required ${baseline} ${beta})
foreach(path IN LISTS aero)
    list(APPEND required "examples/aero/${path}")
endforeach()
foreach(path IN LISTS required)
    if(NOT EXISTS "${PREFIX}/${path}" OR IS_DIRECTORY "${PREFIX}/${path}")
        message(FATAL_ERROR "Required installed file missing: ${path}")
    endif()
endforeach()
file(READ "${PREFIX}/VERSION.txt" version)
if(NOT version MATCHES "^DigitalVehicle [0-9]+\\.[0-9]+\\.[0-9]+\ngit ([0-9a-f]+|unknown)\n$")
    message(FATAL_ERROR "Invalid installed VERSION.txt: ${version}")
endif()

# Run the installed binary, not the build-tree executable.
set(csv "${PREFIX}/installed-replay.csv")
execute_process(COMMAND "${PREFIX}/bin/${CLI_NAME}" --duration 0.01 --output "${csv}"
    RESULT_VARIABLE result OUTPUT_VARIABLE output ERROR_VARIABLE error)
if(NOT "${result}" STREQUAL "0" OR NOT EXISTS "${csv}" OR NOT EXISTS "${csv}.manifest.json")
    message(FATAL_ERROR "Installed CLI export failed (${result}): ${output}${error}")
endif()
execute_process(COMMAND "${PREFIX}/bin/${CLI_NAME}" --replay "${csv}.manifest.json"
    RESULT_VARIABLE result OUTPUT_VARIABLE output ERROR_VARIABLE error)
if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR "Installed CLI replay failed (${result}): ${output}${error}")
endif()
