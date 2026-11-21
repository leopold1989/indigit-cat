if(NOT CLI OR NOT DATA OR NOT WORK OR NOT SCRIPT)
    message(FATAL_ERROR "CLI, DATA, WORK and SCRIPT are required")
endif()
file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")
execute_process(
    COMMAND python3 "${SCRIPT}" "${CLI}" "${DATA}" "${WORK}"
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
if(NOT result EQUAL 0)
    message(FATAL_ERROR "fixed-temperature compat failed exit=${result}\n${output}\n${error}")
endif()
message(STATUS "${output}")
