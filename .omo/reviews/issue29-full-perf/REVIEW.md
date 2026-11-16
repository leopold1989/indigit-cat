# Issue #29 当前候选全量 CTest 与六次正式性能：独立工程/证据复核

- codeQualityStatus: CLEAR
- recommendation: APPROVE
- reportPath: /private/tmp/issue29-full-perf-grok-review.md
- blockers: none
- terminal: APPROVE

这是一次跨家族工程证据复核，不是科学验收，也不是第二道科学门。批准范围只覆盖下面写明的本机 headless 数值门。不关闭 #29 / Task 34，不合入 main，不批准 0.1% 温度门，不改变任何冻结门槛。

## 身份与检出

- 复核检出：`/Users/wuray/.codex/worktrees/issue29-full-perf-grok-review/project`
- HEAD：`de2f41ba3d2feff9e07e88fbc35ee48bf1376dda`（detached，`git status --short` 为空）
- 父提交 / 被测候选：`9e66cdb7800cb3cb16fe9a4b5c013d28d5413b6d`
- 本提交：`docs(evidence): verify current macOS full suite and six formal performance runs`（2026-11-16 03:06:06 -0800）
- 分支关系：`codex/issue-29-geometry-reuse` 含此提交；`main`（`1cc5f424c83f3482f4f49930e4e960621ab37845`）是 HEAD 的祖先，HEAD 不是 main 的祖先。未合入 main。
- 可见模型：本会话系统身份为 Grok 4.6。任务书指定 Grok/high。证据与本会话都没有独立 runtime receipt 写明 effort 或会话号，故不另造 effort 证书或 session id。
- ulw-loop：`omo-agent-toolkit ulw-loop status --json` 无计划。按任务书，唯一写入是本文件。

## 技能视角

已读取并按判据使用：

- `remove-ai-slops`：`/Users/wuray/.codex/plugins/cache/sisyphuslabs/omo/5.1.72/skills/remove-ai-slops/SKILL.md`
- `programming`：同插件 `skills/programming/SKILL.md`，以及 `references/testing/README.md` 的四问门槛和 `references/testing/junk-classes.md`

本 diff 没有新增、改写或删除产品测试。证据脚本里的检查会在退出码、注册名、实时比、CSV 行数/端点、哈希或冻结输入不符时失败，不是删除证明、同义反复、实现镜像或文案钉死。`summarize.py` 对收据的解析是证据边界，不是产品内部的多余校验。未发现违反这两个技能视角的项。

## 范围

`git diff --name-only 9e66cdb..HEAD` 共 148 个路径。产品/测试/CMake/Actions/验收门槛文件命中为 0。非本轮证据目录的改动只有：

- `.omo/evidence/issue29-verification-index.md`
- `.omo/evidence/remaining-prototype-tasks-20261111/source-plan-audit/status.json`
- `.omo/plans/automotive-prototype-design-20261023.md`
- `.omo/ulw-execute/ledger.jsonl`
- `docs/REFERENCE_ENVIRONMENT.md`

计划 diff 只更新 Task 34 的 gap 与 QA happy 证据指针。Acceptance criteria 原文未改。复选框仍是 `[~]`。`docs/REFERENCE_ENVIRONMENT.md` 用标明日期的 2026-11-16 增量覆盖“当时未跑”的历史句，并保留 2026-11-14 定义。

## 实际使用的检查

未重跑构建、CTest、CFD 或六次 CLI。固定解释器：`/Users/wuray/Downloads/digit-cat/project/tools/python/cpython-3.12.6-macos-x86_64-none/bin/python3.12 -I -B`。

- `git rev-parse`、`git status --short`、`git diff --name-status/--name-only`、`git diff --check`、`git merge-base --is-ancestor`、`git branch -a --contains`
- 独立解析 `full-ctest.xml`、`registered-{all,fast,long}.json`、`execution-exits.json`、各阶段 `exit-code.txt`/`result.json`/`invocation.json`
- 解压并重算 10 份 `environment.jsonl.gz`；核对 `archive-manifest.json` 的压缩前后 SHA-256 与字节数，10/10 一致
- 重算六次 `realtime_ratio = simulated_time_s / wall_time_s`，核对 argv、顺序时间戳、manifest 状态/选项/字节
- 重哈希 `frozen-inputs.json` 的 95 个路径，0 缺失、0 不符
- 重哈希当前源计划，对照 `status.json` 顶层 `source_plan_sha256`
- 只读抽查 writer 构建树中的原始 CSV：六份字节数与 summary/manifest 一致；对 `legacy-1/run.csv` 独立数行并检查步长。未重哈希全部 2.86GB CSV
- 阅读 `prepare.py`、`run_verification.py`、`performance_run.py`、`summarize.py`、复用的 `monitor_run.py`，以及候选上的 `src/headless.cpp` 计时与 `src/manifest.cpp` 的 `runToCsv`/`attachCsv`

## 核对结果

| 门 | 独立结果 |
|---|---|
| 配置 / 构建 / format-check | exit 0 / 0 / 0。构建日志结束于 `[214/214]`。format 日志为 `clang-format --dry-run (read-only)` |
| 注册 | 379 = 372 fast + 7 long；无交叠；并集等于 all；XML 名集合等于注册名；无重名 |
| 全量 CTest | JUnit `tests=379 failures=0 skipped=0`；379 个 `status=run`，无 failure/error/skipped。`LastTest.log`：`100% tests passed, 0 tests failed out of 379`；无 Failed/Timeout/Skipped/Not Run。外层 exit 0。命令无测试名或标签筛选，`-j 1 --no-tests=error` |
| 墙钟 | 文本 `Total Test time (real) = 16503.52 sec`；monitor `elapsed_s=16503.85481293901`。报告区分了这两个口径 |
| long 原时限 | 两项 7200 s（`prototype_drive.coupled_pitch`、`suspension.refinement`），其余五项 3600 s；七项 `RUN_SERIAL=true`。本轮均在原时限内 PASS。JUnit 秒数与报告一致（2024.21、5797.42、672.003、295.437、298.907、829.276、6074.89） |
| 性能顺序 | CTest 结束 `2026-11-16T10:54:38.909663Z` 之后，legacy-1..3 再 extended-1..3，时间戳不重叠。每份 stdout 只有一行 `Completed`。`execution-exits.json` 七项均为 0。没有第二次 invocation，也没有用平均值抵消 |
| 协议 | 每次 argv 均为 `--model legacy\|extended --powertrain combustion --duration 600 --step-s 0.001`。`run.json`：`step_s=0.001`、`simulated_time_s=600`、`accepted_steps=600000`。六次比值与 `600/wall_time_s` 逐位相等，且均 ≥1 |
| 计时定义 | `src/headless.cpp:1441-1462`：`steady_clock` 包住 `runToCsv`，报告在 `attachCsv` 之前取走 `wallS`。`runToCsv` 逐步 `writer.write`。`attachCsv`（`src/manifest.cpp:604-608`）才做 CSV SHA-256。`timed_scope` 与此一致。全进程秒数大于 CLI 循环秒数 |
| RSS | `performance_run.py` 在唯一 `subprocess.run` 返回后读 `RUSAGE_CHILDREN`，字段写明 Darwin 字节。legacy-1 `1069056` 字节 = 1044 KiB；同期 `ps` 的 `vehicle_cli` rss 为 876 KiB。extended 峰值 1150976 字节，采样约 924–1052 KiB。单位没有标反。每次只有一个 `vehicle_cli` |
| CSV | 六份字节：legacy 各 200120884，extended 各 753956960，合计 2862233532，与报告一致。writer manifest 与入库 manifest 的 sha/bytes/completed 一致。同模型三份摘要哈希相同，报告已把它限定为重复性观察。`legacy-1` 独立数得 600001 行，时间 0 到 600，600000 个步长均为 0.001 s |
| 冻结输入 | 95/95 重哈希相符。构成是 93 个本轮构建产物（含 `vehicle_cli`）加 `CMakeLists.txt` 与 `src/component_suspension.cpp`。`version_file` 为 `git 9e66cdb`。这不是全树哈希；候选身份靠该 SHA 与“本提交不改产品文件”共同约束 |
| 环境 | CTest gzip 重算：1629 样，AC 1492，电池 137，区间 `2026-11-16T08:18:29.061099Z`–`08:41:33.834698Z`，最大 UTC 间隔 10.540864 s，>5 s 时钟断裂 0，查询失败 0。唯一 `CPU_Speed_Limit=20` 在 `09:36:00.649075Z`，落在 LastTest 的 coupled_pitch（PST 00:00–01:37）内。六次性能采样均为 AC 且 limit=100；legacy 各 2 样，extended 为 14/13/14。thermal 文本无温度/频率。`host.json` 保留沙箱 `sysctl` exit 1 与初始 therm 错误；`host-native.json` 另存成功的原生 sysctl（i9-9980HK，8 核/16 线程，34359738368 字节，`kern.hv_vmm_present=0`） |
| 计划哈希 | 当前计划 SHA-256 `04e2c76a1ab42bae91fbaf7d0602589b2daabea12812e2221519f3184e188ba7`，等于 `status.json` 顶层 `source_plan_sha256`。Task 34 仍为 `[~]`，`review` 仍为 `PENDING_FRESH_GROK`。这是复核前的正确状态，不是缺复核 |
| 科学/合并 | 报告、QA、账本、status、CLI stdout、manifest 均为 `unvalidated` / `EXCLUDED`，`merged=false`。0.1% 温度门未在本 diff 中改写或宣布通过 |
| `git diff --check` | 本范围 exit 2，原因是入库的 CTest/ctest-json 原文尾随空白。`archive-whitespace-check.json` 保留了该 exit 2。这不代替 C++ format-check；后者 exit 0 |

配置与报告一致：Release、`VEHICLE_DESKTOP=OFF`、`BUILD_TESTING=ON`、`VEHICLE_INTERNAL_ORIGINAL_BODY=ON`，三个可选测试开关 OFF。`package.install_layout` 在 379 中通过，报告没有把它说成 CPack 或干净系统部署。

复用监控 `monitor_run.py` 的 SHA-256 与 `registration.json` 的 `monitor_sha256` 一致。采样间隔字段为 10 s；查询在 `wait(timeout=10)` 之前，所以间隔可以略大于 10 s。观察到的最大间隔与此相符。

## 发现

### CRITICAL

无。

### HIGH

无。没有发现与退出码、测试数、时限、实时比、顺序、冻结哈希或环境限制相矛盾的通过声明。

### MEDIUM

无。没有为了本目标而新增的无用测试、实现镜像测试，或产品代码里的多余解析。

### LOW

1. `run_verification.py:36-64`：CTest 非 0 时仍继续六次性能，最后才用总退出码失败。本轮时间戳证明 CTest 先结束且 exit 0，所以没有造成虚报。以后若有人只看性能目录、不看 `execution-exits.json`，可能误读。不必为接受本轮证据而改脚本。
2. `session.json:9` 的 warning 仍写“six performance runs are already queued”，而同文件 `phase=COMPLETE`、`runner_exit=0`、`summary_exit=0`。以结构化字段为准即可，不构成假通过。

## 保留的限制（不是缺陷，报告已写出）

- 不是整轮持续 AC：CTest 有约 23 分钟电池区间。
- 一次 `CPU_Speed_Limit=20` 不能推出实际降频幅度或因果。
- 10 秒采样不能证明未采样瞬间没有事件。报告没有作这个保证。
- 实际 CPU 温度和频率不可用。
- 桌面/后台负载未隔离，不能声称独占或固定参考机。
- Qt、被关闭的可选套件、Linux 对应参考环境、CPack、干净系统与缺依赖负例、Windows 打包仍未完成。Task 34 保持 `[~]`。
- 同模型 CSV 哈希相同只说明本轮重复，不是科学正确性。
- extended 三份 CSV 未在本复核中重新逐行扫描；其行数结论来自已检查的 `summarize.py` 算法、exit 0 的汇总命令、字节数和 manifest 一致。legacy-1 已独立数行。

## 终审

APPROVE。当前候选 `9e66cdb7800cb3cb16fe9a4b5c013d28d5413b6d` 的本机 headless 工程证据成立：全量 379/379 CTest exit 0，原 3600/7200 s 未改，legacy 与 extended combustion 各连续三次 600 s / 0.001 s / 600000 步且逐次实时比 ≥1，环境限制没有被藏起来。证据提交 `de2f41ba3d2feff9e07e88fbc35ee48bf1376dda` 没有放宽门槛，也没有把结果写成科学验收或 main 合并。

不要求为未关闭的更宽 Task 34 门或科学验收而退回本轮证据。
