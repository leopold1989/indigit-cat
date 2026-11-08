# Codex 接手：Task20 受控 CFD 未完成项

## 当前状态

- 用户最新指令：“你只需要写一个交接文档,我会交给codex继续任务”。本文件由用户手动转交；不要自动再次启动 Codex。此前用户要求持续推进、未完成前置由执行者处理，逐项复核暂缓，全部任务完成后统一跨模型家族复核。
- 交接时间：2026-11-08T05:41Z（Asia/Shanghai 13:41）。本次 Copilot Auto 实际模型家族与 effort 未核实。
- 当前工作树：`C:\Users\94720\.copilot\repos\copilot-worktrees\数字汽车\leopold1989-special-disco`；分支 `leopold1989-three-qt-handoff`；HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`。
- 当前代码和文档均未提交；存在大量继承的 tracked 与 untracked 改动，staged 为空。绝不可 reset、clean、覆盖或把其他任务的变更当成本轮独有。
- 原 36 项中历史完成 1–7、9–13；8、14–36 及 F1–F4 尚未整体验收。Task8/15/16 存在不同候选的工程证据，但最终独立验收未关闭；Task20/25/26、生产运行和科学验收仍 OPEN。
- 本次有界软件增量已收口；完整计划未完成。**未经独立复核**，历史 DeepSeek 结论不能移用到当前差异。无新生产 root、systemd unit、受保护 registry、挂载/loop、真实 CFD、部署、CTest 或科学验证。

## 源码及证据

- 本机完整交接候选快照：`C:\Users\94720\.copilot\session-state\d75b466f-301e-4b33-b389-13144271f264\files\task20-manual-codex-handoff-final` 前缀的 `.status`、`.diff`、`-untracked.zip`、`-sources.sha256` 和 `-manifest.json`。manifest 包含各文件及日志哈希；这些文件不属于 Git，换机时必须先取得并核验。`task20-public-cleanup-final` 是修改本交接文档前的历史快照。
- 状态笔记：Basic Memory `main/projects/indigit-cat/tasks/2026-11-08-task20-stderr-handoff-1141.md`。本机官方 CLI 可用；应用内 MCP `http://127.0.0.1:8765/mcp` 初始化传输失败，非已确认的认证问题。任务笔记不替代正式复核：按仓库规则正式复核前搜索历史，完成后须经 MCP 持久化；MCP 不可用要明确报告。
- 本轮查询、取消、故障及公共入口增量、历史失败、命令结果和日志哈希见 `docs\design\cfd-runtime-binding-proposal.md` 最后三节。当前摘要亦在本分支 `README.md`、`TASKS.md`；历史摘要和旧候选不重写。
- 当前有界软件检查：Windows 定向 268 项（236 PASS、32 SKIP），非 root WSL 定向 290 项（289 PASS、1 SKIP），QA 文件 44 PASS，Windows→WSL 实管道 1 PASS。前一候选的 WSL launcher 为 78 PASS；公共 cleanup 入口变更后未重跑该 launcher，不能将旧通过冒称当前重跑。夹具并不证明真实 systemd 或科学有效性。
- 本轮触及 `tools\cfd\task20_initialization.py`、`task20_native_seal.py`、`linux_job.py`、相关 `tools\cfd\tests\test_task20_*`、`tools\three_qa_cfd.py`、`tests\test_three_qa_cfd.py` 及直接相关文档。完整 tracked/index 和全部未跟踪文件以实际 status 和快照为准，不能仅凭该概述恢复。
- 全仓 `git diff --check` 当前有大量现有差异的空白告警；本轮所检查的 tracked 代码/QA 文件子集通过，未跟踪文件不在该 Git 检查内。未为消除告警批量改写其他人的内容。

## 已实现但不能夸大的范围

- inspector 两次固定只读查询使用独立 spool、原非退款 manager grant、预扣/原件复制/ACK 和单读者。host 在满足原事务条件时保守换算并转发取消截止；同一动态截止只能缩短。
- 有效取消以及活动查询期间的无截止取消、错误 ACK、EOF 会触发对原 pidfd-bound 直接 helper 的有限停止尝试，由原 wait4 owner 回收；缺少可信取消截止时只使用既有总体截止，不创造 grace。账本、原件、传输或回收未确认时仍返回 `OwnershipOrRecoveryUnknown`，不提交成功 receipt。
- `linux_job.py cleanup` 缺少原始计费会话，现于读取 job/stdin 前直接 `RuntimeBlocked`；这是对已阻断功能提前拒绝，改变无 job 的错误优先级，不是已计费公共 cleanup 的实现。私有 inspector 与已有计费调用保持独立。
- 上述是软件和有限实管道证据。identity/cgroup/unit 的关键部分为夹具；pidfd 检查与系统调用非原子，强制退出不证明原期限内完成、真实 unit 或全部后代清理，wait4 CPU 也不能证明与 aggregate CPU 不重叠。ACK 交付未知及全部 actor/写者、账本自身开销仍未闭合。
- `require_accounted_unit_clients()` 仍无条件拒绝 configured 执行；`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 仍为 `false`。禁止为了让运行通过而放宽这些门或冻结的 PRD/验收门槛。

## 资源和授权

- 测试自行关闭所拥有的进程/管道。此前短暂启动的 Codex 线程已遵照用户最新指令停止；停止后、修改本交接文件前，HEAD、status 和 tracked diff 与原快照一致，未发现该线程仍有进程。该观察不证明生产 unit 或历史 CFD guest 清理；未知 guest 保持 UNKNOWN，不自动探测、重放或恢复。
- 过去的 Task25 root 探针为一次性许可，已消费。新的 root、受保护 registry、挂载/loop、真实 CFD 或部署必须先取得新的具体有界许可；不复用旧 grant、lease 或截止。非 root 软件开发与有界测试按用户现有继续授权推进。
- 不安装新的必需依赖；先阅读 `docs\ENVIRONMENT.md`。不触碰共享 `R:`/`V:` 映射，不按进程名称全局终止。

## Codex 下一步

1. 在当前工作树先只读核对分支、HEAD、`git status --short --untracked-files=all`、staged diff 和快照 manifest；核对状态笔记及 `docs\design\cfd-runtime-binding-proposal.md` 末节。若在另一 checkout，先核对差异与所有者，不盲目应用 patch 或覆盖其他工作。
2. 继续 Task20：以独立公共 cleanup 的原计费会话为入口，核对实际调用者、原 owner/manager 生命周期、同一 grant、唯一 control reader、预扣/原件/ACK、原 guest 截止及失败清理，再设计并实现一个有界、可测试的接入或记录具体阻塞。不要把当前提前拒绝当成已计费实现；不要绕过拒绝或新建无归属 query。
3. 接着处理所有 actor/写者及账本本身开销、独立/跨进程 writer 排他、受保护 unit 与后代清理、真实内核资源闭包；保留 `UNKNOWN` 而不是伪造完成。其余任务按 `TASKS.md` 的依赖推进。
4. 每个增量保留候选绑定、原始失败、针对性验证及授权范围。最终依用户要求统一做跨模型家族独立复核，按规则将结果持久化到 Basic Memory；不要把本任务状态笔记标成复核。

不提交、推送、合并 main 或启动新的特权作业，除非另有适用的明确用户授权。
