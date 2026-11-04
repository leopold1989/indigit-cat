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
- 用同一计费规则离线重算该 run 浏览器目录的全部 JSON：合计 **335.7 MiB**；最大单文件 `assertions.json` 序列化 28,037,267 字节、计费 132,029,024 字节（624,129 节点，低于 2M 节点上限）。计费规则对每字符计 6 字节、每数字计 32 字节，约为序列化字节的 4–6 倍。

## 2. 推断

- 16 MiB 上限低于单个 `assertions.json`（611 个采样的断言）的计费量；该 happy 流程在当前采样规模下必然超限，与运行时长无关。未发现重复计费或无界增长缺陷：计费量与实际写出文件规模一致。
- 并非所有目录 JSON 都走延迟路径，335.7 MiB 为上界估计。

## 3. 修订

| 键 | 原值 | 新值 | 依据 |
|---|---|---|---|
| `fileChargeBytes`（累计计费） | 16 MiB | **1 GiB** | 335.7 MiB 上界的约 3 倍余量 |
| `fileOutputBytes`（单文件序列化） | 64 MiB | **256 MiB** | 最大单文件 28 MB 的约 9 倍余量 |

其余 observer 上限（views、traffic、nodes、depth、count）不变。本机 64 GiB 内存、Node 堆上限 4288 MiB，1 GiB 计费对应的实际克隆内存显著更小。

## 4. 验证与边界

- `node --test workbench/tests/native-observer-capture.test.mjs`：8/8 通过。
- 修订只放宽测试证据捕获的内存/文件上限，不改变任何被测断言、采样数或运行存储预算；超限仍明确失败（NONPASS），不静默丢弃。
- 新 happy 须重新签发 grant/lease，单次、不自动重试。科学状态 `unvalidated`；未经独立复核。
