cmake_minimum_required(VERSION 3.25)

function(preview file family)
    execute_process(COMMAND "${CLI}" --assembly-preview "${file}"
        RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "Preview failed ${rc}: ${err}")
    endif()
    file(SHA256 "${file}" expected_sha)
    foreach(key schema scientific_validation definition_file_sha256 scenario_source aerodynamics
            powertrain mass_kg time_s speed_mps yaw_rate_rad_s)
        string(JSON ${key} GET "${out}" "${key}")
    endforeach()
    if(NOT schema STREQUAL "assembly-mechanical-preview-1" OR NOT scientific_validation STREQUAL "unvalidated"
            OR NOT definition_file_sha256 STREQUAL expected_sha OR NOT scenario_source STREQUAL "assumed"
            OR NOT aerodynamics STREQUAL "disabled" OR NOT powertrain STREQUAL family OR NOT mass_kg EQUAL 1200
            OR NOT time_s EQUAL 1 OR NOT speed_mps GREATER 8 OR NOT yaw_rate_rad_s GREATER 0)
        message(FATAL_ERROR "Unexpected preview: ${out}")
    endif()
endfunction()

function(reject)
    execute_process(COMMAND "${CLI}" ${ARGN} RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL 2 OR NOT out STREQUAL "" OR err STREQUAL "")
        message(FATAL_ERROR "Expected a configuration diagnostic, got ${rc}: ${out} ${err}")
    endif()
endfunction()

preview("${DATA}/definition-ev.json" electric)
preview("${DATA}/definition-ice.json" combustion)
reject(--assembly-preview)
reject(--assembly-preview "${DATA}/ev-assumed.json")
reject(--assembly-preview "${DATA}/definition-ev.json" --drag-area-m2 1)
reject(--help --assembly-preview "${DATA}/definition-ev.json")
reject(--assembly-preview "${DATA}/definition-ev.json" --assembly-preview "${DATA}/definition-ice.json")
