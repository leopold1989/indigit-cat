# Task 1 — 旧计划逐项承接

工作树：`C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`。候选 HEAD `04640e2b5294740a00579f8ee0ab2933ddfd876f`，tree `87344a6e624ec65ff77ac9d56bb5fcce1ca59dd8`。旧计划：`.omo/plans/component-dynamics-main-20261023.md`；新计划：`.omo/plans/automotive-prototype-design-20261023.md`。

本表覆盖旧计划全部32个数字任务及F1–F4。旧勾选状态直接读自当前旧计划；`delivered-reuse`只指保留现有交付和适用边界，不等于本候选复跑或批准旧日志。当前产品路径相对 `996823c` 的 `git diff --exit-code` 实测为0；源码边界和输入哈希见 baseline.json。旧EVD仅读取文档核身份，原始历史运行未在本轮复核，计数/通过不得迁移。

| 旧任务 | 旧标记 | 承接类别 | 新计划去向 | 限制与动作 |
|---|---|---|---|---|
| 1 | [x] | delivered-reuse | 1, 34 | 旧环境仅历史；本任务重新盘点，不复用旧构建通过。 |
| 2 | [x] | delivered-reuse | 2, 12, 18, 19 | 复用 REQ-037 和 model_identity.hpp 的显式身份边界；新 prototype 另有身份。 |
| 3 | [x] | delivered-reuse | 5, 13, 31, 34 | 保留接触载荷求根与 CG 外力边界；当前源码身份已核，无运行复验。 |
| 4 | [x] | delivered-reuse | 13, 18, 31, 34 | 保留正载荷/失败原子性合同，生产悬架仍待实现。 |
| 5 | [x] | delivered-reuse | 13, 26, 31, 34 | 保留端点力一致 ay 及 applied/sample 区分。 |
| 6 | [x] | delivered-reuse | 18, 19, 31, 34 | 保留可表示终段和公共步提交语义。 |
| 7 | [x] | delivered-reuse | 6, 22, 32 | 复用 DES-023 RMS 提案修正；提案不是冻结验收门。 |
| 8 | [x] | delivered-reuse | 5, 7, 8, 12 | component_vehicle v1 固定分区/CG=(0,0,h)/对称轮位；一般装配仍缺。 |
| 9 | [x] | delivered-reuse | 13, 31 | 复用 wheel_contact/MF52 有界接触；无真实低速验证声明。 |
| 10 | [x] | delivered-reuse | 5, 13, 18, 31 | FourWheelPlanar 19 状态、prescribed_reference_support；EVD-027 历史 core-only。 |
| 11 | [x] | delivered-reuse | 5, 13 | DES-033/DES-037 和独立悬架 oracle 复用；不当生产悬架已交付。 |
| 12 | [ ] | unfinished-carry | 13 | 旧生产悬架任务明确由新13承接，依新5联合设计实施。 |
| 13 | [~] | external-blocked-preserve | 保留旧13；新4只登记限制 | 原自动审批 blocked by policy 清理拒绝保持；不重试、不重排队、不改状态、不准入旧未完成材料。 |
| 14 | [~] | external-blocked-preserve | 4, 14 | 旧依赖13保持阻塞；新源图工作须独立来源准入，assumed只验接口。 |
| 15 | [~] | external-blocked-preserve | 14, 15, 18 | 旧依赖14/13保持；ICE/EDU端口、DC/SOC能力待新任务，不冒用已完成。 |
| 16 | [~] | external-blocked-preserve | 15, 16, 18 | 旧依赖15/13保持；热/机械账本及化学未闭合限制转入联合状态工作。 |
| 17 | [~] | external-blocked-preserve | 4, 17 | 旧依赖13保持；DES-036仅设计预检，六分量气动准入/运行仍待新17。 |
| 18 | [~] | external-blocked-preserve | 25, 26, 27 | 旧依赖17保持；新Qt使用接受姿态和诚实烟流来源标识。 |
| 19 | [~] | external-blocked-preserve | 3, 33 | 旧依赖13及可选SDK缺口保持；新33另审共享可表达量，不能用模型一致代替实测。 |
| 20 | [~] | external-blocked-preserve | 12, 18 | 旧依赖15/16/17保持；当前是dynamic会话，prototype会话/记录尚未生产接线。 |
| 21 | [~] | external-blocked-preserve | 19, 24, 28 | 旧依赖20保持；新CLI/报告/MCP承接，旧legacy/extended/dynamic兼容保留。 |
| 22 | [~] | external-blocked-preserve | 25, 26 | 旧依赖18/20保持；Qt组件编辑仍未交付。 |
| 23 | [~] | external-blocked-preserve | 20, 21, 22, 31 | 旧依赖16/21/22保持；新研究与参考场景重新绑定输入及QA。 |
| 24 | [~] | external-blocked-preserve | 18, 20, 28, 31, 34 | 旧依赖20–23保持；长运行/资源边界没有本轮PASS，正式600s门不缩短。 |
| 25 | [ ] | unfinished-carry | 34 | 当前候选全门重新运行；本task1只inventory，缺参考工具写unavailable/NOT-RUN。 |
| 26 | [ ] | unfinished-carry | 6, 35, F2, F4 | 跨家族实现与证据门保留；历史REV/EVD不能迁移为新候选批准。 |
| 27 | [ ] | unfinished-carry | 36 | 新路线继续逐增量main交付规程；本任务不commit/push，旧最终交付尚未收口。 |
| 28 | [ ] | unfinished-carry | 36, F1, F4 | 缺口/恢复条件/知识回流延续，禁止以工程结果抵消科学阻塞。 |
| 29 | [x] | delivered-reuse | 25, 26, 34 | EVD-028记录受控focus修复；原task3精确原因UNKNOWN，当前未跑Qt。 |
| 30 | [x] | delivered-reuse | 34 | EVD-029历史纯格式修复保留；当前参考LLVM缺失，当前格式门NOT-RUN。 |
| 31 | [x] | delivered-reuse | 5, 6 | DES-034尾界勘误和CMake计数勘误为既有文档；不改公式或历史日志。 |
| 32 | [x] | delivered-reuse | 6, 35 | EVD-028终审措辞保留预检SHA和最终交付身份；不重开29。 |
| F1 | [ ] | unfinished-carry | F1, 35, 36 | 最终计划符合性需新候选完整证据；缺日志不得APPROVE。 |
| F2 | [ ] | unfinished-carry | F2, 35 | 新候选跨家族代码/数值审核；本元数据自检不关闭此门。 |
| F3 | [ ] | unfinished-carry | F3, 31, 34 | 真实CLI与Qt人工QA待新实现/当前工具；注册与截图历史不等于执行。 |
| F4 | [ ] | unfinished-carry | F4, 32, 35, 36 | 理想状态与科学宣称审核保留；同源holdout/合成即实测必须拒绝。 |

旧13的外部清理拒绝明确保留。新任务4/14等可以按新合同处理独立证据或assumed接口，不授权重试旧清理、变更旧13状态或准入未完成材料。旧12 → 新13是唯一明确生产悬架承接，现有悬架测试仅oracle。

性能解释以 ACC §2 原文为准：600总帧，丢弃前10帧，590帧统计，同机连续3次每次达门。新计划基线措辞“预热10帧后600帧”可能歧义，已交root修正；本任务不改计划或性能门。

QA-by-read：逐行对照旧计划任务正文、依赖和新计划任务标题/范围；不存在把旧阻塞转成已完成的映射。结构验证读取全部旧任务ID并与本表比较，命令及二值结果记录在 verification.json。产品测试未运行：这是限定元数据任务，构建/全套/SDK安装均在范围外。
