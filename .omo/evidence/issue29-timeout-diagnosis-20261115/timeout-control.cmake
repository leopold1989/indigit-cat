add_test(timeout_cleanup_probe "/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/cmake" "-E" "sleep" "3")
set_tests_properties(timeout_cleanup_probe PROPERTIES TIMEOUT 1)
