# EXEC-REV-008 Task15 导出阶段独立 CDP 时限与停顿取证

- 状态：2026-11-04 依据用户授权实施（“我不希望再出现用例时间限制导致超时任务失败……请你看情况调整下”；“如果是因为存储限制失败，调高存储限制”）。
- 前序：[EXEC-REV-007](EXEC-REV-007-task15-transport-fault-recovery.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 8 次运行事实

phase `current-candidate-task15-acceptance-20261104T102340Z`，HEAD `8f35629f`，复核记录 R10，只运行 1 次、未重试；lease 已消费。结果 **FAIL**（exit 5）。

- 错误：`deferred export failed at stage probe-timeout: CDP command timeout: Runtime.callFunctionOn`。
- 第二次运行（extended-ice，`run_258e264f…`）的终态导出：independent-read 10:51:00Z，traffic-flush 10:52:02Z（耗时 62 s，前一次导出约 4 s），serialize-meta 和 terminal 正常；capture 0 于 10:52:04Z 完成；capture 1 于 10:52:05Z 开始，此后页面再未响应。10:52:05Z 起 CDP `callFunctionOn` 300 s 超时，随后 `releaseObject` 又等待 300 s。11:02:25Z 失败时，10 s 阶段探针仍无响应。页面停顿至少 620 s。
- 失败时 V8 堆约 318 MB（上限 3586 MiB），主机可用物理内存 41.5 GB，系统日志中无低内存事件。页面目标仍处于连接状态，有 4 个渲染进程；浏览器级 CDP 正常应答。
- `transport-recoveries.json`：无传输故障，EXEC-REV-007 的恢复路径未触发。cadence 已完成。
- 结论（事实）：不是存储上限，也不是堆耗尽。
- 推断（未证实）：capture 阶段本身只序列化一个有界的纯 JSON 视图，页面主线程却长时间不处理 inspector 命令，可能阻塞在 JS 之外，例如 GPU 同步调用或布局。也不能排除停顿最终会恢复。第 7 次运行在同一 extended-ice 阶段出现浏览器网络层失败，可能同源。现有证据（renderer `cpuTime` 极小、仅渲染进程）不足以区分这两种情况。

## 2. 修订（仅 harness）

| 项 | 原行为 | 新行为 |
|---|---|---|
| 导出阶段与分块读取 | `page.evaluate`（`callFunctionOn` + `releaseObject`），各受全局 CDP 300 s 限制，停顿时最长约 600 s | 改用 `Runtime.evaluate`，单命令独立时限 `EXPORT_STAGE_CDP_MS=1800 s`，没有附带的 `releaseObject`；全局 `CDP_COMMAND_MS=300 s` 和其他命令不变 |
| 停顿采样 | 无 | 每个导出命令挂起期间，每 60 s 记录一次浏览器级目标与全部进程类型（含 GPU）的 `cpuTime`，每阶段最多 40 次；不访问页面，结果写入 `export-diagnostics.json`（`stall-sample`） |
| 失败诊断 | 只记录渲染进程 | 记录全部进程类型和 GPU 进程数；另以 10 s 有界探针调用 `SystemInfo.getInfo`，记录 GPU `featureStatus`、设备与 workaround 数量 |
| Chrome 日志 | 无 | 浏览器启动增加 `--enable-logging --v=0`。在删除 profile 前以有界读取把 `chrome_debug.log` 的末尾（≤4 MiB）暂存为 `chrome-debug-tail.log`，最终 PASS 时删除，FAIL 时保留 |

时间预算（情景估算，非严格上界）：只发生一次额外停顿时，耗时为正常约 45 min，加单命令停顿 30 min，再加失败路径的现有探针约 10–20 min，低于用例 10800 s 和监督 11100 s。1800 s 时限针对每条命令分别计算，各阶段和分块之间不共享。若多个阶段都接近 1800 s 后才完成，累计耗时仍可能触及用例总预算。第 9 次运行若因此失败，以 stall 采样衡量实际累计耗时，再另行修订预算。导出阶段采用更宽的单命令时限，是为了让“慢但在推进”的停顿得以完成，而不是在 300 s 时失败。

失败取证：日志尾部采用有界读取，只从文件末尾读取至多 4 MiB。尾部在 `finally` 删除 profile 之前写入输出目录 `chrome-debug-tail.log`，并在最终失败判定之后决定是否保留：最终 PASS 时删除，FAIL 时保留。因此，`finally` 中才发生的失败，或删除 profile 之后逸出的异常，也会留下日志。日志读写错误单独记入 `chrome-debug-log-errors.json`（仅在 FAIL 时写出），不进入资源清理记录，不影响 `cleanup.confirmed` 与验收判定。

未改变：用例、监督、solver 和全局 CDP 预算；cadence；observer 存储上限；核验与科学状态判定；产品代码。不重试任何阶段，也不重试整次运行。

## 3. 验证与边界

- `node --check` 通过；Node harness 33/33；Python `tests/test_task15_*.py` 70/70。
- 在本机 Chrome 上做了离线验证：`Runtime.evaluate` 访问主世界变量、异步结果、无参函数、异常与单命令超时，`SystemInfo` 进程类型（`GPU`）和 GPU 信息，以及 `--enable-logging` 生成 `chrome_debug.log`，均符合预期。实际 UI 验收待第 9 次单次运行。
- 若停顿是永久阻塞，本修订不能使运行通过，只能缩小失败归因（GPU 和进程 CPU 采样、Chrome 日志）。下一次修订须以这些证据为依据。
