file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")

function(check expected)
    execute_process(COMMAND "${CLI}" ${ARGN} RESULT_VARIABLE result
        OUTPUT_VARIABLE output ERROR_VARIABLE error)
    if(NOT "${result}" STREQUAL "${expected}")
        message(FATAL_ERROR
            "exit=${result}, expected=${expected}; args=${ARGN}\n${output}\n${error}")
    endif()
endfunction()

set(study "${WORK}/study")
set(report "${WORK}/report.html")
set(bundle "${WORK}/bundle")
set(replay "${WORK}/replayed.html")

check(0 --prototype-study "${STUDY}" --output-dir "${study}")
if(NOT EXISTS "${study}/study.manifest.json")
    message(FATAL_ERROR "prototype study did not publish study.manifest.json")
endif()

check(0 --prototype-report "${study}/study.manifest.json" --report-output "${report}")
check(0 --prototype-bundle "${study}/study.manifest.json" --output-dir "${bundle}")
check(0 --prototype-report "${bundle}/study.manifest.json" --report-output "${replay}")

foreach(path
        "${bundle}/study.manifest.json"
        "${bundle}/study-index.csv"
        "${bundle}/report.html"
        "${bundle}/replay.json")
    if(NOT EXISTS "${path}")
        message(FATAL_ERROR "bundle is missing ${path}")
    endif()
endforeach()

file(SHA256 "${bundle}/report.html" bundledSha)
file(SHA256 "${replay}" replayedSha)
if(NOT bundledSha STREQUAL replayedSha)
    message(FATAL_ERROR "clean report package did not replay to the same report bytes")
endif()

file(READ "${bundle}/study-index.csv" index)
string(REPLACE "\n" ";" rows "${index}")
set(replayedCase FALSE)
foreach(row IN LISTS rows)
    if(row STREQUAL "" OR row STREQUAL
            "case_index,case_id,prototype_config,prototype_csv,prototype_manifest")
        continue()
    endif()
    string(REGEX MATCH "^([0-9]+),([0-9a-f]+),([^,]+),([^,]+),([^,]+)$"
        match "${row}")
    if(NOT match)
        message(FATAL_ERROR "malformed bundled study index row: ${row}")
    endif()
    check(0 --replay "${bundle}/${CMAKE_MATCH_5}")
    set(replayedCase TRUE)
    break()
endforeach()
if(NOT replayedCase)
    message(FATAL_ERROR "bundle contained no replayable prototype case")
endif()
