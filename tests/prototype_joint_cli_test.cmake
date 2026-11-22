if(NOT DEFINED CLI OR NOT DEFINED DATA OR NOT DEFINED WORK OR NOT DEFINED SELECTOR)
    message(FATAL_ERROR "prototype joint CLI test requires CLI, DATA, WORK, and SELECTOR")
endif()
file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")
execute_process(
    COMMAND python3 "${DATA}/prototype/joint-oracle.py"
        --cli "${CLI}"
        --data "${DATA}/prototype"
        --work "${WORK}"
        --selector "${SELECTOR}"
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
if(NOT result EQUAL 0)
    message(FATAL_ERROR "prototype_joint_cli.${SELECTOR} failed (${result})\n${output}\n${error}")
endif()
