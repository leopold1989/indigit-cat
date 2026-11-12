if(NOT DEFINED TEACHING_TESTS OR NOT DEFINED CLI OR NOT DEFINED LESSON OR NOT DEFINED WORK)
    message(FATAL_ERROR "teaching CLI test requires TEACHING_TESTS, CLI, LESSON, and WORK")
endif()

cmake_path(GET LESSON STEM lesson_stem)
string(REGEX REPLACE "^teaching-" "" lesson_id "${lesson_stem}")
file(REMOVE_RECURSE "${WORK}")

execute_process(
    COMMAND "${TEACHING_TESTS}" prepare_cli "${lesson_id}" "${WORK}"
    RESULT_VARIABLE prepare_exit
    OUTPUT_VARIABLE prepare_stdout
    ERROR_VARIABLE prepare_stderr)
if(NOT prepare_exit EQUAL 0)
    message(FATAL_ERROR "teaching prepare failed (${prepare_exit}): ${prepare_stdout}${prepare_stderr}")
endif()

file(GLOB configs RELATIVE "${WORK}" "${WORK}/*/teaching-*.config.json")
list(SORT configs)
if(NOT configs OR NOT "${configs}" MATCHES ";")
    message(FATAL_ERROR "teaching prepare did not produce exactly two configs: ${configs}")
endif()

set(rows 0)
foreach(config IN LISTS configs)
    cmake_path(GET config PARENT_PATH variant_dir)
    set(csv "${WORK}/${variant_dir}/result.csv")
    execute_process(
        COMMAND "${CLI}" --model prototype --prototype-config "${WORK}/${config}" --output "${csv}"
        RESULT_VARIABLE solve_exit
        OUTPUT_VARIABLE solve_stdout
        ERROR_VARIABLE solve_stderr)
    if(NOT solve_exit EQUAL 0)
        message(FATAL_ERROR "teaching native solve failed for ${config} (${solve_exit}): ${solve_stdout}${solve_stderr}")
    endif()
    execute_process(
        COMMAND "${CLI}" --replay "${csv}.manifest.json"
        RESULT_VARIABLE replay_exit
        OUTPUT_VARIABLE replay_stdout
        ERROR_VARIABLE replay_stderr)
    if(NOT replay_exit EQUAL 0)
        message(FATAL_ERROR "teaching native replay failed for ${config} (${replay_exit}): ${replay_stdout}${replay_stderr}")
    endif()
    math(EXPR rows "${rows} + 1")
endforeach()

execute_process(
    COMMAND "${TEACHING_TESTS}" verify_cli "${lesson_id}"
    RESULT_VARIABLE verify_exit
    OUTPUT_VARIABLE verify_stdout
    ERROR_VARIABLE verify_stderr)
if(NOT verify_exit EQUAL 0)
    message(FATAL_ERROR "teaching verification failed (${verify_exit}): ${verify_stdout}${verify_stderr}")
endif()

message(STATUS "teaching native replay: lesson=${lesson_id}; variants=${rows}; scientific_acceptance=EXCLUDED")
