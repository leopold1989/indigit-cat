# EXEC-REV-001：Task15 happy 运行时间预算修订草案

| 字段 | 内容 |
|---|---|
| 版本 / 日期 | v0.2 / 2026-11-04（Asia/Shanghai）；按用户建议改为 3600 s / 1800 s |
| 状态 | **R1、R2 已由用户授权并实施（2026-11-04）**；v0.2 正文保留为审核前原稿，实施差异见 §6 |
| 适用范围 | 仅当前 Windows 机器的 Task15 单次 happy 全链路；不适用于 Task14、Task15 failure、Task20 或其他任务 |
| 修订对象 | [Task15 任务卡](../../../codex/tasks/copilot-three-qt-20261103/TASKS.md) §4B 的单次运行预算及其准入实现；原始计划和旧申请保留为历史 |
| 需求来源 | 用户要求先写修订草案审核；本机 `f6486aa8f470f4217ef2387e14b3b8090e7fc0ef` 的一次 happy 超时记录 |
| 审核决定 / 审核人 / 日期 | **授权实施 / 用户 / 2026-11-04**（见 §5） |

本稿提出两个可分别审核的时间变更：**R1：浏览器用例和外层监督时间**；**R2：单个原生 worker 的墙钟时间**。数值是有界工程候选，不是测得的完成时间或保证。**审核本稿不等于批准，批准时间方案也不自动授权再次运行或签发 grant/lease。** 审核前现有 600 s / 540 s 等约束继续有效。

## 1. 事实、缺口与更正

2026-11-04 仅启动一次 happy，未重试。内层 Node 命令于 `02:35:56.983Z` 启动，`02:45:57.005Z` 因 **600 s 超时**退出 124；外层 supervisor 未自身超时，但子进程退出 1，外层返回 5、判为 `CHILD_FAILED`。原回执报告清理确认且 owned job 剩余活动进程为 0。该次 lease 已消费，历史失败不因修订而变为通过。

原始代理索引有 1051 条 HTTP 响应，状态码均为 200；这**不证明**浏览器断言、任务验收或底层计算成功。第二个 run 的索引中有 279 次 `singleStep` 请求；最后一次状态读取为 `paused`、`acceptedStep=279`。其中一次单步是进入 611 次采集循环之前的准备动作；请求数不等于已验证的 611 个不同采样。后续完整采样、下载、矩阵和视觉结果均不能据此认定已完成。

对 279 个单步响应原件的**文件修改时间**做只读统计，首末相距约 526.8 s，278 个间隔的平均值约 1.895 s。此口径包含浏览器、代理、服务、文件写入及调度等影响，**不是** worker 求解时间或按钮到安全步 ACK 的性能测量。按此均值粗略外推，611 次约需 1158 s；这只是风险提示，不是完成时间预测，也不能证明增加任一预算后必然通过。慢点成因、完整后续阶段耗时和实际可达预算仍缺失。

**更正上次汇报：**首个 run 的 `cancelled.view.json` 明确为 `state=cancelled`、`recordingStatus=partial`，不是仿真正常完成；此前“第一个 run 完成”和“并非崩溃”的表述证据不足，应以取消状态和超时事实为准。不能仅凭 200 响应排除其他故障。

源码显示 `Worker` 的 `solverWallS` 从创建时计墙钟，包含等待和暂停；与整个 Node 用例的 600 s 是不同层。即使只延长用例时间，现有单 worker 540 s 仍可能先到期。已批准的 interactive profile 上界为单 worker `solverWallS ≤ 900 s`、单 job `batchWallS ≤ 1800 s`；Task15 目前另收紧为 540 s。依据分别见 [原计划](../../../codex/tasks/copilot-three-qt-20261103/approved-plan.snapshot.md)、`tools/workbench_service/application.py` 和 `tools/three_qa.py`。

### 原件索引

以下原件仅位于历史执行根 `C:\Users\94720\Documents\Codex\2026-10-31\task\vehicle-three-workbench` 的 `.omo\evidence\three-qt-full\current-candidate-task15-acceptance-20261104T023436Z\execution`；未随本草案提交。其他 checkout 缺原件时不得声称已独立核验。

| 原件（相对上述 execution） | SHA-256 |
|---|---|
| `task15-outer-launches\bd12d2b7d1bcd77b51b24a299875bda591752a080ba81cb54d0b3be6dc3f364a.receipt.json` | `a550f5471dc3012e3b8312005c978684d11d8fc83e8a366597ee83df991038a6` |
| `happy\task-15-d1ef8782ded546518fad961b2ba72c48\receipt.json` | `ae6e128622f054c401497666af1cedde9f8e2bb9bb8d0f288a5746ce35dab3a5` |
| 同一 happy 目录的 `command-04.json` | `9f237e13dad6b5a405edeac52603ebbeaefbbb4446e8f229d03835cd813c9b5b` |
| `browser-c3fac6a1\cancelled.view.json` | `28521080596183387a57be2bca36a873f1ca076329e2dde13d4e615e092d7748` |
| `browser-c3fac6a1\raw-proxy\index.ndjson` | `f2dd17ced1aefc13dc69a61552c1b93337312f1e86e56d9f59ec38eac5e6eb5b` |

`browser-c3fac6a1` 路径以上一行 happy 目录为父目录；逐响应文件及其文件修改时间仍需随原件保留。提交内的 [交接记录](../../../codex/tasks/copilot-three-qt-20261103/sessions/20261103T164634Z-d75b466f/HANDOFF.md) 是摘要，不替代原始回执。

## 2. 拟议修订：R1 与 R2 分别签批

| 项 | 现行冻结值 | 拟议值 | 影响与审核边界 |
|---|---:|---:|---|
| **R1：Node 用例进程墙钟** `outerCaseSeconds` | 600 s | **3600 s** | 用户建议值。单次 Task15 happy；包括受监控的 Node/RTK 进程，不降低任何用例断言。相应 Python 进程 timeout 与 grant/context 绑定一致 |
| **R1：Node 内部测试 timeout** | 600 s | **最多 3570 s** | 与用例进程共用有界截止时间，确保进程剩余至少 30 s 用于内部结束与清理；不能简单把另一个独立计时器延到进程截止之后 |
| **R1：外层 supervisor** `outerLaunchSeconds` | 1500 s | **3900 s** | 推导值：保留 v0.1 中 Node 之外的 300 s 前置、审计和收尾预算；另保留 30 s 截止前清理余量。机器被占用的时间上限增加，非每个 worker 的 batch 预算 |
| **R2：单 worker 墙钟** `solverWallSeconds` | 540 s | **1800 s** | 用户建议值。单次申请中每个原生 worker 从创建起的墙钟，包含暂停；**超过**原 interactive profile 的单 worker 900 s 上界，须作为 Task15 专属例外单独批准。单 job `batchWallS ≤ 1800 s` 与资源上限不变 |

R1 的 3600 s 是允许多阶段 GUI 验收使用的候选上限，不是 Task24 的“600 s 仿真”性能指标，也不改变单 job 的 `batchWallS`。外层 3900 s 是包含多个任务内阶段的 QA 进程上限，**明确比现行外层上限长 2400 s**；本稿请求对这一 Task15 外壳例外单独审核，不把它解释成现有 1800 s 单 job 上限已经批准了整段 QA。最长占机时间约 65 分钟，仍在单个检查点最长 4 小时之内。

R2 的 1800 s 与单 job `batchWallS ≤ 1800 s` 数值相等，但计时对象不同。若 worker 所在 job 先达到 1800 s batch 上限，仍按 batch 上限终止并判失败；本稿不提高 batch 上限，也不允许以 worker 预算覆盖 batch 预算。若实现无法明确区分两者或需要同时放宽 batch 上限，返回审核。

R1 和 R2 各自是对当前 Task15 申请的放宽。只批准 R1 时，worker 仍为 540 s；只批准 R2 时，用例仍为 600 s。任何部分批准都不能自动补齐另一项；若相互约束或新证据表明方案无法运行，先返回审核，不擅自扩大任何上限。§1 的粗略外推约 1158 s 低于拟议的 1800 s worker 上限，但它只覆盖单步阶段且口径不可靠，不能证明后续阶段或整次用例可在 3600 s 内完成；仍须先定位瓶颈，不能靠增加等待时间保证成功。

### R1 所含的截止与清理契约

- 外层启动前，新检查点的实际剩余时间至少 **3930 s**（3900 s supervisor + 30 s 最终清理）；不足则拒绝启动、不得 claim。
- 在消费 lease 前，以同一时钟及绝对截止时间核对：supervisor 剩余至少 **3750 s**（3600 s Node + 最多 120 s 现有审计预算 + 30 s postflight），检查点剩余至少 **3780 s**（再加 30 s 最终清理）。不足则明确拒绝，不启动 Node；若外层已 claim，仍不得复用该次授权。具体计时实现须避免不同时钟之间的换算误差。
- Node 启动前再次核对剩余预算；若消费 lease 后预算已不足，则保留失败和消费记录、清理并停止，不能复用或重试。
- Node 子测试的有效截止时间取其自身至多 3570 s 与父进程截止前 30 s 中较早者；进程启动开销也算在父进程预算内。若无法可靠实施这些嵌套截止，保持阻塞，不能删除或绕过任一 timeout。
- 任何超时、异常、审计或清理失败均保留原始状态并判失败；不能延期 deadline、续租、自动重试或以部分产物标记成功。以上余量是硬界，不是对后置阶段足够快的保证。

## 3. 不变的验收与安全边界

- 157 行、376 项领域义务、611 个实际不同 accepted 观察、250 ms 目标采集节拍、3 次导出意图与 9 个真实下载事件、六类语料、原始 journal、截图、视觉及完整清理要求不变；不能减采样、删断言、重用旧结果或降低覆盖。
- Task24 的 CPU 提交 P95 ≤16.7 ms、操作/安全步 P95 ≤100 ms，以及 600 s / 1 ms 实时比 ≥1 维持各自原方法和门槛。代理文件时间不是这些指标的测量，也不是其豁免。
- 16 个 native workers（7 application + 9 admission）、1 service、1 proxy、1 Chromium root、1 次前端编译；admission 10 s、内存及包各 ≤2 GiB、取消宽限 5 s、单 job batch ≤1800 s、清理 30 s，均不变。
- 仅一个 happy、`maxLaunches=1`、首个非预期失败停止、不自动重试；旧 grant、lease、clock、packet、输出目录和 Chrome 身份均不可复用。failure 须另有登记和授权，Task20 保持 HOLD。
- 不修改 [PRD](../../PRD.md)、[ACCEPTANCE_CONDITIONS](../../ACCEPTANCE_CONDITIONS.md) 的科学、收敛、记录或性能门槛，不改变任何科学状态；`unvalidated` 保持。工程通过也不等于整车或 CFD 验证。

## 4. 批准后的实施与再运行前置

以下是批准后的交接条件，**不是本轮执行许可**：

1. 用现有原件只读诊断 UI 单步、代理与服务/worker 的耗时，分别确定计时起止、阶段和样本数；不足以定位时保持缺失。若现有预算内可修复，优先保留原预算；优化不得削减真实观察、采样、导出或审计。
2. 仅针对明确获批的 R1/R2 形成新版本任务卡与新申请；原计划快照、旧 request 和失败证据保留。同步 Python/JS 的冻结预算、Node 两层计时、supervisor 和剩余时间检查、registry 与报告中的实际值；Task14 和其他 profile 不随之改变。不可仅修改 grant 数字绕过现有严格匹配。
3. 补充针对性测试：获批的精确预算组合可准入，未批准或与 request/packet 不一致的组合被拒绝；两层截止的边界与耗尽、worker 540/1800 的选择范围及 batch 1800 s 先到期、审计/postflight/清理余量不足、进程超时退出和清理、单次 claim/lease 消费、历史授权不可复用。不得删除原有负例来掩盖放宽。
4. 按实际最终 diff、`git status --short`（含新文件）和测试结果进行跨模型家族独立复核；无法证明独立性则继续标**未经独立复核**。源码或依赖有变化时重新登记完整 inventory、source gate、工具/worker/registry 身份和独占输出。
5. 确认性能与完整范围可在已批准预算内合理尝试后，另行取得用户对**一次**新 happy 的实际运行授权；再生成新的 context、packet、grant 和 ACQUIRED lease。若仍失败或超时，保留失败并停止，不自行提高预算或重跑。

审核替代方案是维持全部现行预算，只做离线诊断和针对性优化；无法提供可靠运行预算时保持阻塞，不放宽性能或科学验收要求。

## 5. 审核记录

| 条目 | 决定 | 审核人 / 日期 / 本稿版本或哈希 |
|---|---|---|
| R1：3600 s 用例、3570 s 内测上限、3900 s supervisor 及剩余时间契约 | 授权实施 | 用户 / 2026-11-04 / v0.2；原话：“我不希望再出现用例时间限制导致超时任务失败，当前项目工程比较复杂，请你看情况调整下” |
| R2：单 worker 540 s → 1800 s（Task15 专属，超过原 interactive 900 s 上界） | 授权实施 | 同上 |

本轮只写文档并只读检查既有原件；未修改源码、既有冻结文档或申请，未签发新 grant/lease，未启动仿真或浏览器。文档改动不需要代码/物理复核；原实现的独立复核状态不因本稿改变。

## 6. 实施记录（2026-11-04）

- `TASK15_FROZEN_RUNTIME`（Python/JS）：`outerCaseSeconds` 600→3600，`solverWallSeconds` 540→1800；其余键不变。Task15 shipping 设置与注册 worker 条目须严格为 `solverWallS=1800`、`outerCaseS=3600`，仿真时长仍 ≤600 s、内存 2 GiB。
- Python 启动 Node 的 timeout：Task15 取 3600 s，Task14 仍为 600 s；Node 内部测试 timeout：Task15 为 3570 s，Task14 仍为 600 s。
- 外层 supervisor `OUTER_CAP_S` 1500→3900；启动前检查点剩余须 ≥3930 s；消费 lease 前剩余须 ≥3630 s（3600 s 用例 + 30 s 清理），剩余时间取检查点 deadline 与 supervisor 经环境变量 `TASK15_SUPERVISOR_DEADLINE_UTC` 下传的实际截止时间中较早者，避免外层前置耗时后内层计时器越过外层截止（复核 P2 修正）。**与 §3 差异：**未单独实现 3750/3780 s 两级检查，审计/postflight 的剩余时间由外层 3900 s 硬界覆盖，超时仍判失败。
- **与 §2 R2 差异：**`interactive-1` 资源 profile 的 `solverWallS` 上界由 900 改为 1800（等于不变的 `batchWallS` 1800），因为 Task15 注册条目必须通过同一 profile 校验。该上界放宽对所有 interactive 请求生效，而不仅限于 Task15；各已注册条目实际值不变。
- 历史 grant 申请文件保持原样；测试按“原提案 + 本修订两键”比对。旧 grant/lease 仍不可复用；新的 happy 仍需新的 source gate、context、packet、grant 和 lease，且只运行一次、不自动重试。
- 时间放宽不能保证通过；性能和科学门槛不变，科学状态仍为 `unvalidated`。
