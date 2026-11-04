# EXEC-REV-005 Task15 大型 CDP 结果分块传输

- 状态：2026-11-04 依据用户授权实施（“由你判断……”；“我不希望再出现用例时间限制导致超时任务失败……请你看情况调整下”）。
- 前序：[EXEC-REV-004](EXEC-REV-004-task15-cdp-and-case-budget.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 5 次运行事实

phase `current-candidate-task15-acceptance-20261104T073234Z`，HEAD `aadc746c`，只运行 1 次、未重试；lease 已消费，清理确认。结果 **FAIL**，非用例超时。

- 失败位置与第 4 次相同：extended-ice cadence（reset → generation select → cancel）后，终态 `flushDeferred(true)` 的单次 `page.evaluate` 超过新 CDP 上限 300 s（`CDP command timeout: Runtime.callFunctionOn`）。随后 `live-failure-proof` 的 `Runtime.evaluate` 亦超时（排在积压之后）。1018 个断言通过；`viewChargeBytes` 228,653,339。
- 代理 `index.ndjson` 与响应文件时间：15:58:45 cancel 后，15:58:47–15:59:51 重新读取 `batch_1..batch_614`，响应约 22.3 MB；其后无网络流量。推断：独立原生读取已完成，页面随即构造一个包含约 616 条 shipping 记录、v2/v3 完整视图及终态视图的单个 `returnByValue` 结果。
- 事实：测试使用的 omowright `PipeCdpClient` 每收到一个数据块都执行 `Buffer.concat([buffer,chunk])` 并从头 `indexOf(0)`，单条超大 CDP 消息为 O(n²)。
- 实测（同一 omowright pipe + 真实 Chrome，本会话 `files/cdpbench/bench.mjs`）：

| 结果大小 | 单次 `returnByValue` | 4 MiB 分块 |
|---|---|---|
| 16 MB | 1.6 s | 0.6 s |
| 32 MB | 4.5 s | 1.1 s |
| 64 MB | 13.6 s | 2.3 s |
| 128 MB | 44 s | 4.7 s |
| 256 MB | 179.9 s | 9.4 s |

- 不确定：未能测得第 5 次结果的实际字节数（shipping 模式关闭阶段计时）。超线性传输已证实，但不能证明它是 >300 s 阻塞的唯一原因；页面堆压力或其他页内工作未排除。

## 2. 修订（仅测试 harness `workbench/tests/native-ui-integration.browser.test.mjs`）

| 项 | 原行为 | 新行为 |
|---|---|---|
| deferred 导出 `flushDeferred` | 单次 `page.evaluate` 返回完整对象 | 页内 `JSON.stringify` 一次，写入 `window.nativeQaTransfer`，仅返回长度；再以 ≤4 Mi 字符分片（不拆分代理对）逐次读取并 `JSON.parse` |
| deferred 模式 `fullTraffic` | 单次返回 `nativeQaTraffic` | 同上分块 |
| 失败标注 | 仅 CDP 超时文本 | 页内记录阶段（`independent-read` / `traffic-flush` / `serialize` / `transfer`）；失败后以 ≤10 s 探针读取阶段并加入错误信息，不重试导出 |

分块读取遇长度非法、空片或总长不符即失败；成功后删除页内缓冲，失败时以 ≤10 s 有界清理且保留原始错误（复核 P2 修正）。数据内容、断言、限额、CDP 300 s、用例 10800 s 及其他预算不变。

## 3. 验证与边界

- `node --check` 通过；`task15-tool-binding` 20/20；`tests.test_task15_python_entrypoint`、`tests.test_task15_launch` 52/52。实际 UI 验收待第 6 次单次运行。
- 复核（gpt-6.1-sol/high，静态只读）：APPROVE_WITH_FINDINGS，P2 清理可覆盖原始错误，已修正。
- 若第 6 次仍失败，错误信息中的阶段用于下一次诊断；不得据此自动重试。
