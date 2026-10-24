# Freezes a versioned six-axis map through the real Qt path, exports the stage
# record, then proves the current CLI replay is explicitly typed unsupported
# (G-PORTS/DES-038 handoff missing). This is NOT a complete map replay pass.
if(NOT DESKTOP OR NOT CLI OR NOT MAP OR NOT WORK)
    message(FATAL_ERROR "DESKTOP, CLI, MAP and WORK are required")
endif()
file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")
set(qa "${WORK}/qa")
execute_process(
    COMMAND "${CMAKE_COMMAND}" -E env
        "QT_QPA_PLATFORM=windows"
        "VEHICLE_CFD_QA_MAP=${MAP}"
        "${DESKTOP}" --cfd-map-qa-dir "${qa}"
    RESULT_VARIABLE qaResult)
if(NOT qaResult EQUAL 0)
    message(FATAL_ERROR "map QA failed: ${qaResult}")
endif()
if(NOT EXISTS "${qa}/cfd-map-qa.json" OR NOT EXISTS "${qa}/stage-record.json" OR
   NOT EXISTS "${qa}/cfd-map.png")
    message(FATAL_ERROR "map QA did not write report/record/screenshot")
endif()
file(READ "${qa}/cfd-map-qa.json" reportJson)
string(JSON passed GET "${reportJson}" passed)
string(JSON replayState GET "${reportJson}" completeMapReplay)
string(JSON policy GET "${reportJson}" map policy)
string(JSON eligible GET "${reportJson}" map mapEligible)
string(JSON axesCount LENGTH "${reportJson}" map axes)
string(JSON sourceSha GET "${reportJson}" map sourceSha256)
string(LENGTH "${sourceSha}" sourceShaLength)
if(NOT passed)
    message(FATAL_ERROR "map QA report did not pass")
endif()
if(NOT replayState STREQUAL "NOT-RUN")
    message(FATAL_ERROR "complete map replay must be NOT-RUN")
endif()
if(NOT policy STREQUAL "exploratory")
    message(FATAL_ERROR "fixture map policy must be exploratory")
endif()
if(eligible)
    message(FATAL_ERROR "fixture map must not be eligible")
endif()
if(NOT axesCount EQUAL 6)
    message(FATAL_ERROR "stage map must freeze six axes")
endif()
if(NOT sourceShaLength EQUAL 64)
    message(FATAL_ERROR "stage map source SHA256 missing")
endif()
execute_process(
    COMMAND "${CLI}" --replay "${qa}/stage-record.json"
    RESULT_VARIABLE replayResult
    OUTPUT_VARIABLE replayOut
    ERROR_VARIABLE replayErr)
if(replayResult EQUAL 0)
    message(FATAL_ERROR "stage replay unexpectedly passed without a complete consumer")
endif()
string(CONCAT replayText "${replayOut}" "${replayErr}")
if(NOT replayText MATCHES "Stage AeroMap")
    message(FATAL_ERROR "stage replay did not report the typed unsupported boundary: ${replayText}")
endif()
