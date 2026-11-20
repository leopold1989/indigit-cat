# #39 后续审查与 #40 条件交接

本文件是 2026-11-16 回执核对增量，配合[原计划](audit-remediation-issue39-40-20261116.md)、[共同交接规则](audit-remediation-issue39-40-20261116-handoff.md)和[最新核对](../drafts/issue39-receipt-check-20261116.md)使用。总设计师只编写任务，不派发或代执行。

当前：H02 macOS 证据已核对；PR49 head `a9fee066b64118934bfd9abca0d6e6047cba0401`，仍 Draft、未合并。Windows 已由用户延期验证；Hy4 历史 REJECT 保留。#40 未释放。

## 可复制：H03 审查材料补齐

```text
你是 digit-cat #39 的审查交接会话，只认领 H03 的补证阶段，不写产品代码。项目 project。

先读项目及上级 AGENTS.md、docs/OMO_ROUTING.md，以及：
project/.omo/plans/audit-remediation-issue39-40-20261116-handoff.md
project/.omo/drafts/issue39-receipt-check-20261116.md

前置与当前证据：
- PR49 https://github.com/leopold1989/indigit-cat/pull/49
- 已验候选 a9fee066b64118934bfd9abca0d6e6047cba0401；核对时 main 4665a319b7f1d568a4cd339297456aab1428f29f。
- H02 执行会话 01a1e805-7288-7951-91a0-d9a5a63ee384；Hy4 会话 01a1e837-edba-7203-8f40-0c68ccdacb51。
- 本地证据 .omo/evidence/audit-remediation-20261116/task-2/attempt-1/。
- Hy4 原报告 Codex 工作树/issue39-h02-main/project/.omo/evidence/issue39-pr49-hy4-review-gate-review.md。
- 最终 head 的 macOS R39 39/39、构建、格式与重放已有证据，不因接手重复全套。
- 用户已明确暂不考虑 Windows CI 失败原因，后续自行在 Windows 构建；不安排根因追查、CI 重跑或 Actions 修改。保留 failure 历史、Windows NOT_VERIFIED。

工作顺序与范围：
1. 先只读确认最新 head/main/PR/issue、已有审查、作者家族和活动会话。候选变化不得沿用旧通过标签。
2. 准备 D1 的具体把关1人选、模型/effort与未参与本 PR 设计/实现的证据。原作者为 Grok，普通 Grok 分会话审查不能算独立把关1；Hy4 不重复计算成两关。未经所有者明确决定，不换审查角色/家族，不启动替代审查，不改共享模型配置。
3. 准备 Hy4 补充审查材料：用户 Windows 延期原文及时间、原 REJECT、同一 head 的 Mac 证据、F39-TEMP-ID 分拆建议。由获准审查者给出“Windows 未验证的限定工程范围”结论；不替审查者改写 APPROVE，也不把延期解释成全平台通过。
4. F39-TEMP-ID 单列兼容修复任务草案：有效固定温度必须进入身份、初态与记录兼容影响、290/310 成对回归、原始输入篡改与旧记录重放。列清是否阻本次 A-F、对下游消费者的约束和需所有者决定之处。本轮不修改 freezeIdentity、求解器或 schema。
5. 对齐回执口径：保留原始探针失败，将范围外 finding 与 A-F 分开；区分 macOS F PASS、Windows 未验证与总体审查；补审查模型运行证据 sidecar。向总设计师提交文档修订建议，不并行改总台账或覆盖历史审计。

验收：
- 每份结论绑定完整 head/main、作者及审查者实际身份；unknown 不伪填。
- 明确 D1 是否获批、独立把关1是否完成、Hy4 是否有新范围补充结论；缺一就保留对应未完成状态。
- Windows 记用户延期验证；不把 CI 原因猜成产品、资源或权限问题。
- F39-TEMP-ID 有缺陷证据、责任范围、兼容验收和明确的阻断/非阻断决定，未决定就标待决。
- 没有代码修改、测试口径放宽、重复全量测试、合并或 #40 启动。

回报格式：
任务/会话/实际模型与effort；核对时间；head/main及版本变化；每道审查身份、完整报告和结论；Windows延期依据；F39-TEMP-ID处置；文档差异；D1/D2及其他待决项；是否具备向用户提交“具体head合并批准材料”的条件。

本次交付到审查材料阶段为止。只有用户后续明确批准具体候选，才由集成执行者另行合入并回报真实 M39 与最新 main 包含关系。PR 保持 Draft，#40 不启动。
```

## #40 交接准备（未释放）

H04 接收者必须不同于 #39 CLI 实现者。完整技术矩阵仍采用原计划任务4的 Q40-A–G，不缩减现有 study、取消、重放、晚发失败及旧快照回归。

| 释放项 | 当前值 | 放行时需提供 |
|---|---|---|
| 实际合入 M39 | 不存在 | 用户指定 head 批准、实际合并记录及 main 包含关系；不使用合成预览 SHA |
| 独立审查 | D1 待决；Hy4 原 REJECT 待补充 | 两关真实身份、适用候选、结论及所有者明确的流程决定 |
| Windows | 用户延期验证 | 明确本轮平台范围、后续验证责任；不要求追查已延期 CI，也不宣称 Windows 通过 |
| 固定温度身份 | F39-TEMP-ID 已证实未修 | 分拆或阻断决定、已知限制和独立跟进入口 |
| 文件占用 | 需认领时刷新 | CMakeLists.txt、joint-* 测试夹具等串行写入交接 |

释放后可复制的执行补充：

```text
你是 #40 独立产品链验证会话，认领 H04。先读取原交接包 H04、原计划任务4及最新 #39 回执核对。先逐项检查本文件的释放表；M39或必要批准/审查仍为空，只回报缺项，不构建、不写测试、不启动正式验证。

满足条件后，从包含实际 M39 的最新 main 使用独立执行环境，记录会话、实际模型/effort、base/head/二进制/输入hash。产品源码只读。可修改 tests/prototype_joint_cli_test.cmake、独立 tests/data/prototype/joint-* 夹具、获交接的 CMakeLists.txt，必要时扩展 prototype_study_cli_test.cmake 的可观测检查。

执行原计划 Q40-A–G：四组合的独立解析/数值oracle；单跑/study逐case同口径对照与重放；真实接受/拒绝trial；机械/电/热晚发失败原子性与无伪成功产物；篡改、非法状态、已有输出；写入失败、取消和旧快照；至少一个能抓住真实错误实现的负例。先枚举测试，再执行完整R40；保存未跑/超时/失败，不删测试、不放宽门。

新增已知风险核对：对 battery-only 固定温度模式区分 prototype_config_sha256 原始输入绑定和 configuration_sha256 会话身份。继承 F39-TEMP-ID 的290/310输入及其独立物理预期；不能照抄产品输出作为oracle，不能把相同规范hash写成正确行为，不能偷偷修改只读产品源码。按获批处置将其记录为未修finding或独立修复后的回归；如影响Q40某项验收，明确标FAIL/受阻并交回实现者。保留旧记录兼容边界，不顺带迁移schema。

Windows按用户延期决定单列未验证；平台扩大须有相应执行条件。科学状态EXCLUDED，1%/2%/1e-6不变，0.1%温度门未批准。

回报：认领身份与独立性；M39及当前main包含关系；完整diff/写入交接；Q40-A–G逐项PASS/FAIL/NOT_RUN；oracle推导；命令、退出码、注册/执行数和原始产物hash；F39-TEMP-ID处置；实际模型与审查状态；Draft PR/head及剩余阻塞。不得自行合并、关闭issue或宣布39→40闭环。GitHub发帖须有明确外发授权。
```

## 所有者待拍板

- **D1：** 推荐保留跨家族要求，单次明确授权未参与设计/实现的非 xAI 把关1，Hy4 保留终核；需指明可实际派发的角色、模型和 effort。现有“启动一次 Hy4”的授权不自动覆盖此变更。
- **F39-TEMP-ID：** 推荐采纳 Hy4 建议，单列兼容修复，不把 #39 扩展成 schema 改造；保留对依赖规范 hash 的消费者的限制。若要求先修再合，则退回独立修复任务并重绑候选证据。
- **D2：** 现在不申请合并批准。补齐审查及上述处置后，再呈交具体 head 和范围供决定。
- **Windows：** 延期决定已确认，无需重复询问或催促排查；实际验证证据由用户后续提供。
