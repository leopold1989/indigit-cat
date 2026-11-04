# EXEC-REV-007 Task15 读取传输故障的有界只读恢复

- 状态：2026-11-04 依据用户授权实施（“由你判断……”；“我不希望再出现用例时间限制导致超时任务失败……请你看情况调整下”）。
- 前序：[EXEC-REV-006](EXEC-REV-006-task15-staged-export-and-diagnostics.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 7 次运行事实

phase `current-candidate-task15-acceptance-20261104T095720Z`，HEAD `abf1ac09`，复核记录 R9，只运行 1 次、未重试；lease 已消费。结果 **FAIL**（exit 5），非用例超时，非存储上限。

- 错误：`actual serial GUI step 118: {"busy":"false","step":119}`，位于 extended-ice cadence 的逐步等待。
- 失败快照：运行控制状态 `paused · 结果未知 / 保留已确认边界`，诊断 `TypeError: Failed to fetch`；命令按钮全部禁用，仅“只读刷新”可用。
- 原生服务已提交 step 120；随后的 run GET（`batch_121`）在浏览器网络层失败：不在代理原始索引，也不在 observer 流量中。代理与服务进程均存活。
- 代理原始索引 581 条 / 18.7 MB，单条最大 77,864 B，远低于 4096 条 / 256 MiB / 1 MiB 预算；不是存储上限。
- 产品按设计失败关闭：POST 不重试，结果未知，等待用户只读刷新。但按钮点击处理只吞掉 `NativeError`，网络 `TypeError` 已在界面显示后又成为未处理 rejection。

推断（未证实）：一次瞬时回环连接/套接字事件，可能与产品代理 `maxConnections=32`、`Connection: close` 及 5 s/15 s 超时有关。本次证据不足以确定根因，因此不修改代理限制。

## 2. 修订

| 项 | 原行为 | 新行为 |
|---|---|---|
| 产品 `native-client.ts` | 传输层 `TypeError` 原样抛出 | 原样抛出（rejection 身份不变）；另以 `WeakSet` 标记，`isTransportFailure()` 只对传输层抛出的对象为真 |
| 产品 `ui/run-controls.ts` | 点击处理对非 `NativeError` 再抛出 | 已经 `fail()` 显示的传输失败不再成为未处理 rejection；其他错误仍抛出；不重试、不改变“结果未知”与只读刷新流程 |
| harness 传输 | 失败请求不留记录 | 浏览器级 `TypeError` 记入 `nativeQaTransportFaults`（≤64，超出标记溢出） |
| harness cadence | 只等待 step+1 | 若出现新传输故障：仅 GET 可恢复（POST 故障判失败）；须显示“结果未知”；总次数 ≤3；点击产品“只读刷新”，等待 step+1 且不再“结果未知” |
| harness 终验 | 记录数须等于代理索引 | 页面重载前不得有任何传输故障；重载后所有传输故障必须属于已恢复的 cadence 读取；故障请求不得有已交付记录；从索引中排除其 id 后照常逐字节核验；写 `transport-recoveries.json`，摘要增加 `transportRecoveries` |

未改变：用例 10800 s、监督 11100 s、CDP 300 s 及其他预算；cadence 步数与间隔；导出、核验与科学状态判定；不对 POST、导出或其他阶段的传输失败做恢复。恢复动作是产品已有的用户操作，不是 harness 隐式重试。

## 3. 验证与边界

- 复核（gpt-6.1-sol/high，静态只读）：REQUEST_CHANGES，P2（重载清空故障记录致漏报）与 P3（失败路径无诊断文件）均已修正；复审 APPROVE（无新增 P0–P3）。
- `tsc` 通过；`npm test` 417 项中 37 项失败，与改动前基线逐项一致（本工作树环境既有失败），`native-lifecycle` 73/73（新增 `isTransportFailure` 断言）；`node --check` 通过；Node harness 33/33；Python `tests/test_task15_*.py` 70/70。实际 UI 验收待第 8 次单次运行。
- 运行失败时，`transport-recoveries.json` 尽力写出（`incomplete:true`），含已尝试的恢复与当前页面故障记录（≤10 s 探针），仅辅助研判，页面无响应时可能缺失页面部分；超过 3 次或 POST 故障仍判失败，不自动重试整次运行。
