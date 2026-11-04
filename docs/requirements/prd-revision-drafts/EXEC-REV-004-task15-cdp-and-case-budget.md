# EXEC-REV-004 Task15 CDP 命令时限与用例/solver 预算

- 状态：2026-11-04 依据用户授权实施（“我不希望再出现用例时间限制导致超时任务失败，当前项目工程比较复杂，请你看情况调整下”；“由你判断……”）。
- 前序：[EXEC-REV-001](EXEC-REV-001-task15-happy-runtime-budget.md)、[EXEC-REV-002](EXEC-REV-002-task15-observer-file-capture-bound.md)、[EXEC-REV-003](EXEC-REV-003-task15-export-request-timeout.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 4 次运行事实

phase `current-candidate-task15-acceptance-20261104T064541Z`，HEAD `146ebeba`，只运行 1 次、未重试。

- 外层约 1563 s（14:45:54 → 15:12:15），`timedOut=false`，退出 5 `CHILD_FAILED`，清理确认，lease 已消费。
- EXEC-REV-003 生效：1018 个断言通过，导出 context/create/分页读取成功。
- 失败：`error.json` 为 `CDP command timeout: Runtime.callFunctionOn`。位置在 extended-ice cadence 运行（reset → generation select → cancel）之后，对终态调用 `readViewB` → `flushDeferred(true)`。该单次 `page.evaluate` 同时执行独立原生读取、流量冲刷（drain 10 s）并返回已捕获视图；`deferred-observer-summary` 显示 `viewChargeBytes` 约 228 MB。测试 `connectPipe({commandTimeoutMs:20000})` 的 20 s 上限被超过（omowright 默认 30 s）。
- 时间分布：仅 extended-ice 一个样本即约 14:46:57 → 15:11:54（约 1500 s；611 次 cadence 观测，代理 623 POST / 632 GET，约 2.2 s/步）。样本共 6 个（extended-ice、extended-ev、legacy-ice、legacy-ev、dynamic-bsfc、dynamic-rate），剩余 5 个未执行。
- 推断：即使 CDP 不超时，3600 s 用例预算也很可能不足；cadence 原生作业已存活约 1450 s，而 `solverWallS=1800` 按含暂停时间的墙钟计（`tools/workbench_service/application.py` `run_deadline`），余量很小。

## 2. 修订

| 项 | 位置 | 原值 | 新值 |
|---|---|---|---|
| CDP 单命令上限 | `native-ui-integration.browser.test.mjs` `connectPipe` | 20 s | **300 s**（`CDP_COMMAND_MS`） |
| `until` 默认等待 | 同上 | 20 s | **120 s**（`UNTIL_DEFAULT_MS`；“actual dynamic Completed” 改用默认） |
| 用例预算 `outerCaseSeconds` | `tools/three_qa.py`、JS `TASK15_FROZEN_RUNTIME` | 3600 s | **10800 s** |
| Node 内测 | `native-ui-integration.browser.test.mjs` | 3570 s | **10770 s** |
| supervisor `OUTER_CAP_S` | `tools/task15_launch.py` | 3900 s | **11100 s**（启动前须剩余 ≥11130 s；4 h 检查点窗口仍可容纳，签发后须尽快启动） |
| solver 墙钟 `solverWallSeconds` / 注册 `solverWallS` | Python/JS 冻结运行时、shipping 检查 | 1800 s | **3600 s** |
| `interactive-1` profile | `workbench-api-v1.schema.json` `x-resourceProfiles` | batch 1800 / solver 1800 | **batch 3600 / solver 3600** |
| `Resources.solverWallS` 最大值 | 同上 `$defs` | 1800 | **3600**（`batchWallS` 最大值本已为 7200） |
| 签发器 | 执行根 `.omo/evidence/three-qt-full/task15-issuance/issue_task15_run.py`（不入库） | 仅改 solver；窗口 3 h | 同步把注册条目 `batchWallS` 提至 ≥ solver，满足 `solverWallS ≤ batchWallS` 合约；签发窗口 3 h → 4 h（= 冻结上限 `TASK15_MAX_WINDOW_S`） |

不变：内存 2 GiB、cleanup 30 s、cancel grace 5 s、admission 10 s、仿真时长 ≤600 s、CFD profile、`verification-1`、Task14 600 s、全部完整性断言。

`interactive-1` 上界提高对所有 interactive 请求生效（上界，不是默认值）；这是产品 API 合约变化，记录于此。

## 3. 验证与边界

- `tests.test_task15_python_entrypoint`、`tests.test_task15_launch`：52 通过。
- 复核（gpt-6.1-sol，APPROVE_WITH_FINDINGS）P3：Python shipping 准入缺少 `solverWallS ≤ batchWallS`，可能在消费 lease 后才被 JS 拒绝。已在 `tools/three_qa.py` 增加该检查并补测试。
- `tests.workbench_service.test_contracts`：40 通过 / 1 失败（`test_schema_subset_when_all_definitions_are_closed_and_resolved`，修改前基线同样失败，与本修订无关）。
- `workbench/tests/task15-tool-binding.test.mjs`：20 通过。`native-ui-integration.browser.test.mjs` `node --check` 通过；实际 UI 验收待下一次单次运行。
- `service-proxy-export-deadline.test.mjs` 未改动、本轮 NOT-RUN。
- 时限均为探索性上限，不是实测上界；剩余 5 个样本总耗时未知，cadence 只在 extended-ice 执行，10800 s 为该样本约 1500 s 的 7 倍余量，并受 4 h 检查点窗口约束。超过时仍明确失败，不静默成功。
- 新 happy 须重新签发 grant/lease，单次、不自动重试。
