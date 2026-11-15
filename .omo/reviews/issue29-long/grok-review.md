证据准确性：**APPROVE**。这只批准本轮失败记录写得属实，不批准测试门，也不构成科学验收。

**test_gate=FAILED。science=EXCLUDED。** 5 通过 / 2 超时，不能写成七项通过，也不能关闭 #29。

置信度：高（结果表、退出码、身份、清单）。两项叙述没有落在证据包里，见限制。

## 七行（独立解析，非采信执行者）

执行顺序以 `long.log` 为准；JUnit 按注册顺序，时间用 XML 精度。`long.log` 摘要四舍五入到 2 位，与 XML 不矛盾。

| 测试 | 结果 | 秒 | 依据 |
|---|---|---:|---|
| suspension.refinement | TIMEOUT | 7200.02 | `long.log:60`；`long.xml:88-89` |
| prototype_drive.coupled_pitch | TIMEOUT | 7200.02 | `long.log:70`；`long.xml:19-20` |
| suspension.coupled_energy | PASSED | 918.391 | `long.log:101` 显示 918.39；`long.xml:75` |
| suspension.static_equilibrium | PASSED | 643.761 | `long.log:125` 显示 643.76；`long.xml:26` |
| prototype_powertrain.integration_refinement | PASSED | 1066.47 | `long.log:134`；`long.xml:11` |
| suspension.accel_brake | PASSED | 127.998 | `long.log:171` 显示 128.00；`long.xml:42` |
| suspension.left_right | PASSED | 118.471 | `long.log:196` 显示 118.47；`long.xml:60` |

合计：`long.log:203` 为 `Total Test time (real) = 17275.18 sec`。进程时间 `long.log:200-201` 为 `17275.13 sec*proc`，是 2 位显示之和。XML 套件 `time="17275"` 是整数截断，不是另一套结果。`long.log:198`：`71% tests passed, 2 tests failed out of 7`。`long.log:205-207` 只列出上述两项 Timeout。

`LastTest.log` 与构建目录 `Testing/Temporary/LastTest.log` 哈希相同（`2fb020e7…`）。它把超时记为 `Test Failed.`（`:53`、`:68`），五项为 `Test Passed.`（`:107`、`:139`、`:156`、`:201`、`:234`）。`long.log` 与 `LastTest.log` 框架不同，结论相同。

子进程数字 wait 状态两边都没有。`results.json` 写 `process_exit_code: null` 是对的。不补 0 或 124。

## 退出码、时间、身份

- `ctest-exit-code.txt` 恰为 `8\n`。日志有 `Errors while running CTest`（`long.log:208`），与 CTest 的 TEST_ERRORS（0x08）一致。这是捕获值，本次未重跑 CTest。`results.json` 里两个 8 是同一捕获，不是两次独立测量。
- 开始 `2026-11-15T04:00:36Z`，结束 `2026-11-15T08:48:32Z`，墙钟 17276 秒。`LastTest.log` 首行 `Start testing: Nov 14 20:00 PST`，与 UTC 开始时刻一致。结束时刻比 17275.18 秒测试时间晚约 0.8 秒，符合外壳收尾。
- 审查工作树与证据工作树 HEAD 都是 `e31c22d8b5375b0972279c73999f667b195ee36f`。审查树干净。证据树仅 `?? build-format-macos/`，与 `post-run-identity.json` 一致。该提交不是 `origin/main` 的祖先。未查询 GitHub 上 PR #38 的 draft 标记。
- 三个二进制现算 SHA-256 与 `identity.json` / `post-run-identity.json` 相同。二进制 mtime 为 `2026-11-14T11:18Z`，早于开跑。`identity.json` 状态为 `PREPARED`，开跑时写入，之后哈希未变。
- `artifact-manifest.json` 所列 18 个文件重算哈希全部相符。清单本身未列入，合理。
- 原 CMake（两棵树 `CMakeLists.txt:1131-1132`）：七项 `RUN_SERIAL TRUE TIMEOUT 3600`，仅 `coupled_pitch` 与 `suspension.refinement` 改为 7200。`registered-tests.json` 与日志中的 computed timeout 一致。`CMakeCache.txt`：`Release`，`VEHICLE_DESKTOP=OFF`。
- 预检日志为 `ninja: no work to do.` / `exit=0`。未重跑构建；旧二进制 mtime 支持“开跑前已无增量编译”。

## 轨迹与警告

`Testing/Task13/ctest` 正好 10 个文件，合计 78441972 字节约 78.4 MB，清单哈希全中，无遗漏文件。源码 `tests/prototype_drive_tests.cpp:447-487` 先写 mode-1/2/4，再写 drive-1/2/4，每项应有 501 个样本。drive-1 与三个 mode CSV 为 502 行且以换行结束。drive-2.csv 179 行，末尾截在 `0.3000`，无换行；drive-2-steps.csv 末尾截在 `1.77`。drive-4 不存在。未完成，不是通过。`coupled_pitch` 的捕获 stdout 为空，不能据此宣称物理断言已判。

`long.log:59` 与 `:69` 各有一次 `sh: /bin/ps: Operation not permitted`，紧挨超时汇总。`LastTest.log` 没有这两行。这不能证明超时原因。

## 限制（非否决）

- IndexError 只出现在 `RESULTS.md:24`，证据目录和其他 `.omo` 记录里没有 traceback。不能独立证实，也没有看到它重启了 CTest。
- “超时后旧 suspension PID 已退出”只在 `RESULTS.md:22`，包内没有 ps 记录。不发明该检查。
- `results.json` 把失败标签写成 `<failure message="Timeout" />`，实际 XML 是 `<failure message="Timeout"/>`（`long.xml:20`、`:89`）。状态没错，引文多了一个空格。
- ctest 路径是 `/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin/ctest` 3.31.6，不在本工作树内。`command.txt` 用 `<run_dir>` 占位，真实 argv 在 `invocation.json`，文中已说明。

未改代码、未重跑、未合并、未放宽门槛。git-master 已按只读 STATUS 使用。remove-ai-slops / programming 未加载：本次没有代码 diff 可审。
