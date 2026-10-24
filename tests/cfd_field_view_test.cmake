# Runs the native Qt field-inspection QA harness against frozen fixture artifacts.
# It verifies real import/caching of a pressure surface and load history, the
# invalid-import rejection path, and the written provenance/sample report.
if(NOT DEFINED DESKTOP OR NOT DEFINED WORK)
    message(FATAL_ERROR "DESKTOP and WORK are required")
endif()
file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")

set(FIELD "${WORK}/field.json")
set(INVALID "${WORK}/invalid.json")
set(LOADS "${WORK}/loads.csv")
file(WRITE "${FIELD}" "{\"schema\":\"vehicle.pressure-surface.v1\",\"bodyId\":\"original-fastback\",\"geometryVersion\":\"modular-body-2\",\"coverage\":\"partial_surface\",\"frame\":\"body_display_datum_x_forward_y_left_z_up\",\"lengthUnit\":\"m\",\"pressureUnit\":\"Pa\",\"pressureDefinition\":\"gauge\",\"gaugeReferencePa\":101325,\"normalConvention\":\"solid_outward_winding\",\"provenance\":\"assumed\",\"sourceReference\":\"synthetic analytic patch, not vehicle data\",\"case\":{\"flowXMps\":-20,\"flowYMps\":0,\"recordedTimeS\":0,\"roadGrade\":0},\"applicability\":\"fixed_imported_case_only\",\"momentReferencePointM\":[0,1,0],\"triangles\":[{\"a\":[0,0,1],\"b\":[1,0,1],\"c\":[0,1,1],\"pressurePa\":80},{\"a\":[1,0,1],\"b\":[1,1,1],\"c\":[0,1,1],\"pressurePa\":100},{\"a\":[0,1,1],\"b\":[1,1,1],\"c\":[0,2,1],\"pressurePa\":120}]}")
file(WRITE "${INVALID}" "{}")
file(WRITE "${LOADS}" "time_s,fx_n,fz_n\n0,0,-50\n1,0,-55\n2,0,-52\n")

set(valid "${WORK}/valid")
execute_process(
    COMMAND "${CMAKE_COMMAND}" -E env
        "QT_QPA_PLATFORM=windows"
        "VEHICLE_CFD_QA_FIELD=${FIELD}"
        "VEHICLE_CFD_QA_LOADS=${LOADS}"
        "VEHICLE_CFD_QA_INVALID=${INVALID}"
        "VEHICLE_CFD_QA_FIXTURE=1"
        "${DESKTOP}" --cfd-field-qa-dir "${valid}"
    RESULT_VARIABLE validResult)
if(NOT validResult EQUAL 0)
    message(FATAL_ERROR "field QA valid run failed: ${validResult}")
endif()
if(NOT EXISTS "${valid}/cfd-field-qa.json" OR NOT EXISTS "${valid}/cfd-field.png")
    message(FATAL_ERROR "field QA valid run did not write report/screenshot")
endif()
file(READ "${valid}/cfd-field-qa.json" validJson)
string(JSON passed GET "${validJson}" passed)
string(JSON fixture GET "${validJson}" fixture)
string(JSON solverRun GET "${validJson}" solverRun)
string(JSON wrenchApplied GET "${validJson}" wrenchApplied)
if(NOT passed OR NOT fixture OR solverRun OR wrenchApplied)
    message(FATAL_ERROR "field QA report flags are wrong: ${validJson}")
endif()
string(JSON sampleCount LENGTH "${validJson}" samples)
if(sampleCount LESS 4)
    message(FATAL_ERROR "field QA did not record surface, two faces and load-history samples")
endif()
string(JSON firstKind GET "${validJson}" samples 0 kind)
string(JSON lastFaceKind GET "${validJson}" samples 1 kind)
string(JSON surfaceKind GET "${validJson}" samples 2 kind)
string(JSON loadKind GET "${validJson}" samples 3 kind)
if(NOT firstKind STREQUAL "face" OR NOT lastFaceKind STREQUAL "face" OR
   NOT surfaceKind STREQUAL "surface" OR NOT loadKind STREQUAL "loadHistory")
    message(FATAL_ERROR "unexpected field QA sample kinds")
endif()
string(JSON faceCount GET "${validJson}" samples 2 faceCount)
if(NOT faceCount EQUAL 3)
    message(FATAL_ERROR "field QA did not report the frozen face count")
endif()
string(JSON lastFacePressure GET "${validJson}" samples 1 pressurePa)
if(NOT lastFacePressure EQUAL 120)
    message(FATAL_ERROR "field QA last-face pressure is wrong")
endif()
string(JSON actionCount LENGTH "${validJson}" actions)
if(actionCount LESS 4)
    message(FATAL_ERROR "field QA actions incomplete")
endif()
string(JSON sha256 GET "${validJson}" samples 2 sha256)
string(LENGTH "${sha256}" shaLength)
if(NOT shaLength EQUAL 64 OR NOT sha256 MATCHES "^[0-9a-f]+$")
    message(FATAL_ERROR "surface SHA256 missing or malformed: '${sha256}'")
endif()

set(invalid "${WORK}/invalid-run")
execute_process(
    COMMAND "${CMAKE_COMMAND}" -E env
        "QT_QPA_PLATFORM=windows"
        "VEHICLE_CFD_QA_FIELD=${FIELD}"
        "VEHICLE_CFD_QA_INVALID=${INVALID}"
        "VEHICLE_CFD_QA_FIXTURE=1"
        "${DESKTOP}" --cfd-field-qa-dir "${invalid}"
    RESULT_VARIABLE invalidResult)
if(NOT invalidResult EQUAL 0)
    message(FATAL_ERROR "field QA invalid run failed: ${invalidResult}")
endif()
file(READ "${invalid}/cfd-field-qa.json" invalidJson)
string(JSON rejected GET "${invalidJson}" invalidFieldRejected)
if(NOT rejected)
    message(FATAL_ERROR "invalid surface was not rejected")
endif()
