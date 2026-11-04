# EXEC-REV-009 Task15 harness 进程树内存上限、Node 堆余量与致命错误取证

- 状态：2026-11-04 依据用户授权实施（“如果是因为存储限制失败，调高存储限制”；“我不希望再出现用例时间限制导致超时任务失败……请你看情况调整下”）。
- 前序：[EXEC-REV-008](EXEC-REV-008-task15-export-stage-cdp-and-stall-forensics.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 9 次运行事实

phase `current-candidate-task15-acceptance-20261104T112731Z`，HEAD `94c1a626`，复核记录 R11，只运行 1 次、未重试；lease 已消费。结果 **FAIL**（exit 5）。

- command-04（`node --test` harness）以 134 退出。stderr 记录致命错误 `FATAL ERROR: NewSpace::EnsureCurrentCapacity Allocation failed - JavaScript heap out of memory`，以及该隔离区唯一的一行 GC 记录：`[32164:…] 51 ms: Scavenge 5.9 (7.0) -> 5.4 (8.0) MB … allocation failure`（堆使用量 5.9→5.4 MB，括号内为总堆容量）。该隔离区启动仅 51 ms，堆只有数 MB，不是 harness 长时间运行后堆增长到默认上限的形态。证据目录中找不到 pid 32164 的其他记录，崩溃进程身份未证实。
- harness 没有写出 `error.json` 或 `result.json`，属于进程异常终止，不是断言失败，也不是时限超时。
- 时间线（UTC+8）：extended-ice 第二次运行 cadence 19:28:57–19:54:29（614 次命令 POST）；终态独立读取 19:54:30–19:55:32 重新拉取全部 614 批；19:55:38 崩溃。与第 8 次运行停顿处于同一导出阶段。EXEC-REV-008 的 1800 s 命令时限没有被触及。
- 配置事实：`tools/three_qa.py` 的 `Runner.command` 对每条 Task15 命令（包括 harness）建立一个 Windows Job，设置 `JOB_OBJECT_LIMIT_JOB_MEMORY` 为 2 GiB。这是整棵进程树的提交量合计上限：harness 的 Node、Chromium 全部进程、Qt 客户端、service、proxy 和 native worker 共用这 2 GiB。
- Windows System/Application 日志中没有资源耗尽或 WER 事件。事后测得主机可用物理内存约 38.8 GB，可用提交量 37.5 GB/67.9 GB。Node v24.20.0，默认堆上限约 4288 MB。
- 结论（事实）：不是用例或命令时限导致的失败，也不是磁盘存储上限。
- 推断（未证实）：最可能的原因是进程树的 2 GiB Job 提交量上限被耗尽，因为新启动的小隔离区连 1 MB 级的扩容都失败了，而主机本身内存充足。harness 主隔离区触及 V8 默认堆上限的可能不能排除。

## 2. 修订（仅 Task15 harness 命令的资源上限与诊断）

| 项 | 原行为 | 新行为 |
|---|---|---|
| harness 进程树 Job 内存 | 2 GiB（与所有 Task15 命令相同） | 仅 harness 命令：新冻结键 `harnessJobMemoryBytes` = 32 GiB，进入 grant 的 `runtime`。命令记录写入实际 `jobMemoryBytes`；Job 建立后读回限制标志和数值。其他 Task15 命令仍为 2 GiB；native worker 自身 `jobMemoryBytes` 2 GiB 不变。参考机 64 GB 物理内存，事后可用提交量约 37.5 GB |
| Node 堆上限 | 默认（约 4288 MB） | 仅 Task15：`--max-old-space-size=16384`，小于 32 GiB 的 Job 上限。已离线验证 `node --test` 的测试子进程继承父进程 execArgv |
| 致命错误报告 | 无 | 仅 Task15：`--report-on-fatalerror --report-compact --report-directory=<任务证据目录>`。继承这些参数的 Node 进程在致命错误时**尝试**写出诊断报告；在分配失败条件下报告仍可能写不出 |
| 内存采样 | 无 | harness 每 10 s 以同步追加方式把 `process.memoryUsage()`、`os.freemem()`、`os.totalmem()` 写入 `memory-samples.ndjson`；每个导出阶段开始和结束各补记一次。写入失败被忽略，不影响验收判定；定时器 `unref` 并在 `finally` 清除 |

采样的局限：定时器依赖事件循环，同步 `JSON.parse`、序列化或 GC 期间不会执行，因此会漏掉短时峰值，记录的是“已观测值”，不是峰值保证。采样只覆盖 harness 自身进程；`freemem()` 是主机空闲物理内存，不反映 Job 剩余提交额度。

未改变：用例、监督、solver、全局 CDP 及导出阶段时限；cadence；observer 存储上限；native worker 资源上限；核验与科学状态判定；产品代码。不重试任何阶段，也不重试整次运行。

## 3. 验证与边界

- `node --check` 通过；Node harness 33/33；Python `tests/test_task15_*.py` 71/71（新增 32 GiB Job 登记、读回与越界拒绝测试）。`tests/test_three_qa.py` 在本修订前后结果相同（既有 2 failures、18 errors，与本修订无关）。实际 UI 验收待第 10 次单次运行。
- 若根因是 Job 提交量上限，32 GiB 预计足以让导出完成。若第 10 次运行仍失败，以致命报告（如已写出）、内存采样、stall 采样和 Chrome 日志为依据再行修订；能否定位崩溃进程仍待验证。
- 若届时证实是主机系统提交量上限，下一步是调大页面文件（需管理员权限并重启参考机，执行前告知用户），这一步不在本修订中进行。
