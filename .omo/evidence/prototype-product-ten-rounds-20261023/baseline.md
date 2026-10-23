# Current baseline build receipt

Date: 2026-10-23. Source64b096ecff7ff7f79b0549c781a0a4fd67de9eb5; tree a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13. No C++ source edits during configure/build/test. Plan-only eb65117 was committed afterward and does not relabel this baseline.

SDK C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools reused read-only; explicit CMake3.31.6, Ninja1.11.1.git.kitware.jobserver-1, MinGW13.1.0, Qt6.8.3 and clang-format23.1.3. No installation or V: remap. Native build-runner profile failed because DeepSeek V4 Flash is unsupported by this account; root ran the same commands directly. This is not cross-family verification.

Configure: cmake -S . -B build/ten-rounds-baseline -G Ninja -DCMAKE_BUILD_TYPE=Debug with explicit CMAKE_CXX_COMPILER, CMAKE_MAKE_PROGRAM, CMAKE_PREFIX_PATH, CLANG_FORMAT_EXE, CLANG_TIDY_EXE pointing to that SDK, VEHICLE_DESKTOP=ON. Scoped SDK MinGW/Qt PATH and GCC_EXEC_PREFIX. Exit0; optional WrapVulkanHeaders not found, configuration completed.

Build: pinned cmake --build build/ten-rounds-baseline --parallel 4. Exit0,113/113 build actions, no compiler error output.

Tests: pinned ctest --test-dir build/ten-rounds-baseline --output-on-failure --parallel 4. Exit0,266/266 passed,0 failed,67.81seconds. Native Qt label15tests. This is actual current baseline execution, not imported historical counts or a scientific acceptance result.

Format: pinned cmake --build build/ten-rounds-baseline --target format-check. Exit0.

vehicle_cli.exe SHA256 a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d.
vehicle_desktop.exe SHA256 fecff94de3fc1f107674d35d9ebca14f5eb51828fd431cbf5b16bb3ac3620596.

Raw stdout/stderr/exit/timedOut are preserved in adjacent baseline*.json. CMakeCache and CTest/Temporary/LastTest.log remain in owned ignored build directory. Existing CTest GUI checks are not a new product report visual QA. Real-data calibration, scientific validation and cross-family independent review remain unverified.

Cleanup observation: Windows Get-CimInstance Win32_Process filtered by executable path under this exact build root returned no processes, exit0 after tests. No owned service/port was started; SDK was read-only and build artifacts intentionally retained. Temp root remains owned by active ten-round execution, not declared cleaned.
