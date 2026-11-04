# EXEC-REV-003：Task15 导出请求超时与导出核验耗时修订

| 字段 | 内容 |
|---|---|
| 版本 / 日期 | v1.0 / 2026-11-04（Asia/Shanghai） |
| 状态 | **已实施**（用户授权：“我不希望再出现用例时间限制导致超时任务失败，当前项目工程比较复杂，请你看情况调整下”；全部决策已委派给 agent） |
| 适用范围 | 导出请求整条链路的时限（浏览器 `NativeClient`、Node 代理、Python 作业 actor 等待）；浏览器验收中导出两步的等待；`recording_v2/wire.py` 解码有限性检查的等价快速路径。不改 3600 s 用例预算、存储上限、断言、导出核验内容或 Task20 |
| 触发证据 | Task15 happy 第三次运行（phase `current-candidate-task15-acceptance-20261104T060054Z`，HEAD `8927f0be`） |

## 1. 事实

- 只运行 1 次，未重试；约 1396 s，`timedOut=false`，退出 5 `CHILD_FAILED`，清理确认；lease 已消费。observer 文件计费 17,390,076 字节，证实旧 16 MiB 上限会再次失败、EXEC-REV-002 生效。
- 失败位置：浏览器测试 `downloadExport('extended-ice-paused')` 等待导出 context；UI 状态 `error`，文本 `UnknownOutcome · TimeoutError: signal timed out`。原始代理 `index.ndjson` 共 2062 条，无任何 `/exports` 响应，即本次首次导出 context 请求未在客户端时限内返回。
- 客户端所有原生请求共用固定 `AbortSignal.timeout(15000)`（`workbench/src/native-client.ts`）。
- 服务端 `PublicExports.context` 依次执行 `recorded_admission`（遍历全部 original 批次并解码 manifest/NB）、`Records.verify_native_export`、`ledger.verify_public`（又一次全量 `originals()` 及公私批次比对），耗时随录制长度线性增长。
- 对第三次运行遗留 store 的副本（613 批次，P 17.3 MB、S 53.3 MB，3962 文件 372 MB）离线计时：旧代码 `recorded_admission` 21.69 s、`verify_public` 4.81 s，单项已超过 15 s。剖析热点为 `wire.finite` 递归检查（8.56 M 次调用，约 9 s）。
- 加入快速路径后同一副本：`recorded_admission` 5.73 s、`verify_public` 4.85 s、provenance 1.59 s；context 合计仍约 11 s 以上，仍接近 15 s 且随录制增长。剩余开销分散在 JSON 编解码、`closed()`、`origin()` 中的 `mkdir` 等。

## 2. 推断

- 第三次失败由客户端 15 s 时限短于服务端 O(录制长度) 导出核验造成，已确认存在超时瓶颈；服务端在中止后的实际结果未记录，尚不能排除其他导出错误。
- 仅优化服务端不足以消除时间限制风险；`createExport` 在 context 之外还要写 worker manifest 并发布，更重。

## 3. 修订

导出链路上共有三处固定 15 s 时限，须一起调整，否则较长的客户端时限仍会被下层截断（复核 P1）：

| 层 | 位置 | 原值 | 新值 |
|---|---|---|---|
| Python 作业 actor 等待 | `tools/workbench_service/application.py` `invoke()` | 全部 15 s | `export`/`exportRead`/`exportRecover`/`exportContext` **300 s**（`EXPORT_CALL_SECONDS`）；其余仍 15 s（`CALL_SECONDS`） |
| Node 代理上游及响应 socket | `workbench/server.mjs` `proxy()` | 上游 15 s；socket 空闲 15 s | `/api/v1/runs/{id}/exports[/{exportId}\|/reconcile]` 上游 **305 s**、响应 socket 310 s；其余路由不变 |
| 浏览器客户端 | `workbench/src/native-client.ts` | 全部 15 s | 导出 context/create/read **310 s**（`EXPORT_REQUEST_TIMEOUT_MS`）；其余 15 s（`NATIVE_REQUEST_TIMEOUT_MS`） |
| 浏览器验收等待 | `workbench/tests/native-ui-integration.browser.test.mjs` | 20 s | context **330 s**；create 至 `complete` **900 s**（覆盖 310 s create 及其后的分页读取，复核 P2） |
| `wire.decode` 有限性检查 | `recording_v2/wire.py` | 每次递归 `finite()` | 先用 C 级 `json.dumps(allow_nan=False)` + 迭代深度检查证明可接受；否则仍调用原 `finite()` 决定拒绝与字段 |

各层逐级递增（300 < 305 < 310 < 330），使下层的明确错误先于上层超时返回。时限均为**探索性上限**，不是实测上界；超过时仍明确失败（503/502/`UnknownOutcome`），不静默成功。轮询只在 `queued`/`running` 时进行，导出在 `paused` 后执行，因此 actor 串行处理导出期间不会使轮询超时；这一点依据源码（`workbench/src/main.ts` 刷新条件），未单独测试。

## 4. 验证与边界

- `tests.workbench_service.recording_v2.test_wire`：新增 19 例与递归参考实现的等价测试（深度 64/65 边界、NaN、Infinity、1e999、键/值孤立代理项、代理对、-0、混合顺序），通过。
- `tests.workbench_service.test_application_call_budget`：导出四个操作等待超过普通预算后成功，`status`/`command`/`artifact` 仍按普通预算超时；通过（时限经 mock 缩短）。
- `workbench/tests/service-proxy-export-deadline.test.mjs`：实际 `server.mjs` 对 17 s 慢上游，导出路由返回 200 且内容完整，普通路由仍在约 15 s 失败；通过。对旧 `server.mjs` 反向对照失败，证明测试有效。
- `node --test workbench/tests/native-export.test.ts workbench/tests/native-client.test.ts`：修改前后均为 34 通过 / 8 失败，失败项相同（需实际原生进程的环境用例），无新增失败。
- 未削弱任何完整性核验；`origin()` 的 `mkdir` 与重复 `originals()` 未改动。
- 三次导出的等待上限合计可达约 3690 s，名义上超过 3570 s Node 内测预算；正常情况下实际耗时远低于上限，但完整阶段计时缺失，**是否在 3600 s 用例预算内完成待下一次运行验证**。
- 新 happy 须重新签发 grant/lease，单次、不自动重试。科学状态 `unvalidated`；未经独立复核。
## 5. 第 4 次运行结果

导出链路成功（context/create/分页读取通过）。后续在 extended-ice 终态读取处因测试 CDP 命令 20 s 上限失败，非导出问题；见 [EXEC-REV-004](EXEC-REV-004-task15-cdp-and-case-budget.md)。