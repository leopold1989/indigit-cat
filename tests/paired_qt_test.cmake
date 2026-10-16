# Native two-GL/lifecycle smoke definition. NOT-RUN; requires a graphical desktop.
file(MAKE_DIRECTORY "${WORK}")
set(output "${WORK}/new-native-comparison")
file(REMOVE_RECURSE "${output}")
execute_process(COMMAND "${DESKTOP}" --paired-smoke-dir "${output}"
    RESULT_VARIABLE result TIMEOUT 45)
if(NOT result EQUAL 0 OR NOT EXISTS "${output}/comparison.json" OR NOT EXISTS "${output}/paired-native.png")
    message(FATAL_ERROR "native paired smoke failed: ${result}")
endif()
