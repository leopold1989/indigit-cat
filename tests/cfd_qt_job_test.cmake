if(NOT DEFINED DESKTOP OR NOT EXISTS "${DESKTOP}" OR NOT DEFINED BINARY_ROOT OR NOT DEFINED PYTHON OR NOT DEFINED SOURCE_DIR)
    message(FATAL_ERROR "DESKTOP (existing exe), BINARY_ROOT, PYTHON and SOURCE_DIR are required")
endif()
string(RANDOM LENGTH 12 ALPHABET 0123456789abcdef run)
set(work "${BINARY_ROOT}/cfd-qt-job-${run}")
file(MAKE_DIRECTORY "${work}" "${work}/valid1" "${work}/valid2")
set(factory "from pathlib import Path\nimport sys\nfrom tools.cfd.tests.test_job_contract import fixture\nfor name in ('valid1','valid2'):\n p=Path(sys.argv[1])/name\n path,value=fixture(p)\n")
execute_process(COMMAND "${PYTHON}" -B -c "${factory}" "${work}"
    WORKING_DIRECTORY "${SOURCE_DIR}"
    RESULT_VARIABLE factoryResult
    OUTPUT_VARIABLE factoryOut
    ERROR_VARIABLE factoryErr
    TIMEOUT 30)
file(WRITE "${work}/factory.stdout.log" "${factoryOut}")
file(WRITE "${work}/factory.stderr.log" "${factoryErr}")
if(NOT factoryResult EQUAL 0)
    message(FATAL_ERROR "CFD job fixture factory failed: ${factoryResult}; see ${work}")
endif()
set(gui "${work}/gui")
foreach(runIndex 1 2)
    set(guiRun "${work}/gui-run${runIndex}")
    execute_process(COMMAND "${CMAKE_COMMAND}" -E env
            "QT_QPA_PLATFORM=windows"
            "VEHICLE_CFD_PYTHON=${PYTHON}"
            "VEHICLE_CFD_SERVICE_DIR=${SOURCE_DIR}"
            "VEHICLE_CFD_QA_JOB=${work}/valid1/job.json"
            "VEHICLE_CFD_QA_JOB2=${work}/valid2/job.json"
            "${DESKTOP}" "--cfd-job-qa-dir" "${guiRun}"
        WORKING_DIRECTORY "${work}"
        RESULT_VARIABLE result
        TIMEOUT 150
        OUTPUT_FILE "${work}/desktop-run${runIndex}.stdout.log"
        ERROR_FILE "${work}/desktop-run${runIndex}.stderr.log")
    file(WRITE "${work}/process-exit-run${runIndex}.txt" "${result}\n")
    message(STATUS "CFD job QA process ${runIndex} artifacts: ${guiRun}")
    if(NOT "${result}" STREQUAL "0" OR NOT EXISTS "${guiRun}/cfd-job.json")
        message(FATAL_ERROR "cfd.qt_job process ${runIndex} failed: exit ${result}; see ${work}")
    endif()
    file(READ "${guiRun}/cfd-job.json" report)
    string(JSON passed GET "${report}" passed)
    string(JSON checkCount LENGTH "${report}" checks)
    string(JSON actionCount LENGTH "${report}" actions)
    if(NOT passed OR checkCount LESS 55 OR actionCount LESS 7)
        message(FATAL_ERROR "cfd.qt_job incomplete evidence (process ${runIndex}): passed=${passed}, checks=${checkCount}, actions=${actionCount}; ${guiRun}")
    endif()
    foreach(name cfd-job-panel.png cfd-job-missing-environment.png cfd-job-panel-after-cancel.png)
        if(NOT EXISTS "${guiRun}/${name}")
            message(FATAL_ERROR "Missing CFD job capture ${name} (process ${runIndex}); ${guiRun}")
        endif()
    endforeach()
    message(STATUS "cfd.qt_job process ${runIndex}: ${checkCount} checks, ${actionCount} delivered replies")
endforeach()
