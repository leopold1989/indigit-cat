# EXEC-REV-002：Task15 observer 延迟文件计费上限修订

| 字段 | 内容 |
|---|---|
| 版本 / 日期 | v1.0 / 2026-11-04（Asia/Shanghai） |
| 状态 | **已实施**（用户授权：“如果是因为存储限制失败，调高存储限制”；全部决策已委派给 agent） |
| 适用范围 | 仅 `workbench/tests/native-observer-capture.mjs` 的 `DeferredFiles` 测试捕获上限；不改 2 GiB 运行存储、时间预算、断言或 Task20 |
| 触发证据 | Task15 happy 第二次运行（phase `current-candidate-task15-acceptance-20261104T052828Z`，HEAD `68311ca6`） |

## 1. 事实

- 只运行 1 次，未重试；外层 1386.6 s，`timedOut=false`，退出 5 `CHILD_FAILED`，清理确认、owned job 剩余进程 0；lease 已消费。
- Node 错误 `B observer NONPASS: accounted JSON byte bound exceeded`，栈位于 `DeferredFiles.enqueue → cloneAccounted → charge`。
- `deferred-observer-summary.json`：`files.count=21`、`chargeBytes=6,478,922`、`pending=11`、`incomplete` 为该错误；views 85.5 MiB/512 MiB、traffic 约 12.3 MiB/256 MiB、`firstRefusal=null`。因此超限的是 **16 MiB 累计文件计费上限**（`fileChargeBytes`），不是时间、views 或 traffic。
- 失败的具体文件名和完整入队清单未记录。已落盘的大型 JSON（`assertions.json`、`views.json`、`*.view.json`、`traffic-before-reload.json` 等）经核对在 `nativeLive=false` 后或直接经 `writeJson` 写出，不经过 `DeferredFiles`，不能作为入队计费依据。

## 2. 推断与缺口

- 失败与运行时长无关；单次入队文件计费超过剩余 10,298,294 字节即可触发。未发现重复计费或无界增长缺陷，但实际入队规模缺失。
- 失败时尚有 11 个 pending 和未执行的写入，已落盘 JSON **不是**完整成功流程的上界；完整入队清单与峰值内存缺失。

## 3. 修订

| 键 | 原值 | 新值 | 依据 |
|---|---|---|---|
| `fileChargeBytes`（累计计费） | 16 MiB | **1 GiB** | **探索性预算**：入队规模缺失，取值无实测上界依据；仍保留明确超限失败 |
| `fileOutputBytes`（单文件序列化） | 64 MiB | 不变 | 无超限证据 |

其余 observer 上限不变。`charge()` 是逻辑计费，不是 V8 堆上界；flush 前保留全部克隆并先生成完整字符串，内存安全性**未测**（本机 64 GiB 内存、Node 堆上限 4288 MiB）。下一次授权运行若因内存或其他上限失败，按失败如实记录。

## 4. 验证与边界

- `node --test workbench/tests/native-observer-capture.test.mjs`：新增 `DeferredFiles` 超 16 MiB 计费、超限拒绝与失败保持测试后 9/9 通过。
- 复核：`simulation-reviewer`（gpt-6.1-sol/high）APPROVE_WITH_FINDINGS；P2（容量依据混入 `assertions.json`、把失败运行当上界）与 P3（内存未测、缺 `DeferredFiles` 测试）已按本节修正；r5-confirm 残留 P2（候选文件同样绕过延迟路径）已改为探索性预算表述。
- 修订只放宽测试证据捕获的内存/文件上限，不改变任何被测断言、采样数或运行存储预算；超限仍明确失败（NONPASS），不静默丢弃。
- 新 happy 须重新签发 grant/lease，单次、不自动重试。科学状态 `unvalidated`；未经独立复核。

## 5. 第三次运行确认（2026-11-04）

- phase `current-candidate-task15-acceptance-20261104T060054Z`：observer 文件计费达 **17,390,076 字节**（> 16 MiB），新上限下未超限；该运行另因导出请求超时失败，见 EXEC-REV-003。该值仍不是完整成功流程的上界。