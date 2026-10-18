# Native two-GL/lifecycle smoke; retain every invocation, including failures.
file(MAKE_DIRECTORY "${WORK}")
string(RANDOM LENGTH 12 ALPHABET 0123456789abcdef run)
set(output "${WORK}/native-comparison-${run}")
execute_process(COMMAND "${DESKTOP}" --paired-smoke-dir "${output}"
    RESULT_VARIABLE result TIMEOUT 45
    OUTPUT_FILE "${WORK}/paired-${run}-stdout.log"
    ERROR_FILE "${WORK}/paired-${run}-stderr.log")
file(WRITE "${WORK}/paired-${run}-exit.txt" "${result}\n")
message(STATUS "Native paired artifacts: ${output}")
if(NOT result EQUAL 0 OR NOT EXISTS "${output}/comparison.json" OR NOT EXISTS "${output}/paired-native.png")
    message(FATAL_ERROR "native paired smoke failed: ${result}")
endif()
