# 下一阶段任务计划（NEXT_STEPS）

<a id="rd-20261216"></a>

## 2026-12-16 起的四周研发安排

[产品战略](STRATEGY.md)把工程能力接入 AI Agent 列为近期主线。首轮面向汽车原型设计者，交付一次从提出方案、管理实验到解释结果的完整示范。研发排期按上海日期编排，代码起点为 [main 的 40b2c77](https://github.com/leopold1989/indigit-cat/commit/40b2c7790c520db00cfb2cf53e60890162e591cd)。[以往构建记录](CURRENT_STATUS.md)中的开发方向按其原日期读取。

### 工时分配

每个格子表示该方向该周占**四周可用研发总工时**的比例。每周按总量的四分之一排期。若团队四周共有 160 小时，则五项分别为 48、40、32、24、16 小时。160 小时仅为换算示例。复核与测试记入对应方向一次，算力、模型调用量和费用单独记录。

| 研发方向 | 第 1 周 | 第 2 周 | 第 3 周 | 第 4 周 | 合计 |
| --- | ---: | ---: | ---: | ---: | ---: |
| AI Agent 工程接入 | 12% | 8% | 5% | 5% | 30% |
| 仿真数据与验证数据库 | 5% | 5% | 11% | 4% | 25% |
| 物理求解与数值可靠性 | 5% | 5% | 5% | 5% | 20% |
| 自动优化与实验设计 | 2% | 6% | 3% | 4% | 15% |
| Qt 与 Three.js 可视化 | 1% | 1% | 1% | 7% | 10% |
| 合计 | 25% | 25% | 25% | 25% | 100% |

### 每周交付与依赖

| 周期 | 本周重点 | 交付与检查 |
| --- | --- | --- |
| 第 1 周，12 月 16–22 日 | 核准求解器和工具能力 | 对照 [MCP 候选检查](../tools/mcp_lab/candidate.py)、[工具接口](../tools/mcp_lab/service_api.py) 和 [提案约束](../tools/mcp_lab/prototype_assistant.py)。列出允许修改的参数、单位、来源、预算与取消方式。错误二进制、越权命令、伪造来源应在启动前被拒绝。 |
| 第 2 周，12 月 23–29 日 | 从提案生成有界实验 | 冻结下方候选、工况、指标和比较方法。先预览调用量，再用同一版本对照人工 CLI 和工具提交。重复提交只对应一个任务，取消和中断保留已用预算。已通过及缺结果的用例分列。 |
| 第 3 周，12 月 30 日至 2027 年 1 月 5 日 | 复用历史证据并识别补测目标 | 从配置、程序、输入来源、工况和检查方法定位原件。先按同工况比较。仅对具备兼容原型输入的实验，使用 [不确定性分析](../src/prototype_uncertainty.cpp) 和 [测量建议](../src/prototype_measurement_plan.cpp) 追踪方案排序变化。改参数、替换来源或缺少原件时标明受影响范围。证据不足时给出缺项。 |
| 第 4 周，2027 年 1 月 6–12 日 | 交付可复查的原型设计报告 | 用相同案例标识核对报告、[工作台](THREE_WORKBENCH.md) 与原始结果。演示成功、部分结果、取消和不支持的请求。比较人工与工具辅助的耗时、无效提交、实际求解数及可追溯的指标数。没有真实模型会话时只报告离线结果。 |

**责任分工**　`vehicle-lead` 负责工时取舍与集成顺序。`requirements-analyst` 对照 [REQ-038](requirements/REQ-038.md) 的 .14、.16–.17、.22–.23 与 [REQ-039](requirements/REQ-039.md) 确认范围。`physics-architect` 负责物理量、误差与可比条件。`cpp-implementer` 分模块实现，`build-runner` 记录实际运行。`simulation-reviewer` 复核改动，`twin-validation-pm` 核对证据和可用范围。分工沿用 [AGENTS](../AGENTS.md) 与 [模型路由](MODEL_ROUTING.md)，不代表已派单或已获独立复核。

**先核准命令行程序版本**　 [实验室默认记录](../tools/mcp_lab/csv-layouts.json)的二进制摘要以 `b09fb105` 开头，[上轮 Windows 交付记录](https://github.com/leopold1989/indigit-cat/blob/qa-refactor-20261215/specs/001-simplify-code-index/refactor-20261215-evidence.json)的摘要以 `476bedbe` 开头。先核对完整 SHA-256、构建回执、CLI 能力、CSV 布局和重放兼容性，再登记适用版本。尚未核准时可以做离线计划与拒绝用例，保留原版本检查。真实双模型实验仍按现行路由停用。

### 首个设计问题

在平路无风条件下，减重 50 kg 和降低风阻面积 CdA 0.03 m²，哪一项对降低指定车速下的行驶阻力功率更有利？轮胎滚阻改变时，结论是否改变？

- 用原创 `assumed` 输入。基准 1,600 kg、0.65 m²，轻量化候选仅改为 1,550 kg，低风阻候选仅改为 0.62 m²。取 60、100 km/h 两个初速，输入按 m/s 换算，分别配滚阻系数 0.010 和 0.012，空气密度固定 1.225 kg/m³。
- 按 [纵向研究工具](../tools/design_study/README.md) 的独立 `legacy` 计划在本地检查了 3 个候选 × 4 个工况。共 12 个不同案例，预留 12 次运行和 12 次重放。此次只做 `validate` 和 `plan`，没有发生求解或模型调用。该计划与 [MCP 原型研究](../tools/mcp_lab/prototype_study.py) 的输入契约各自独立。
- 比较初始采样点的阻力功率。按前进方向为正、无风、平路和给定正车速，用车体 X 向滚阻和气动力检查 `P = −(F_roll + F_aero) v`，力用 N、速度用 m/s、功率用 W。滑行末速、发动机机械功率或外观动画均不能代替此指标。缺少可用列时先报告缺项。比较限于所列假设，不推定真实整车能耗或全域最优。
- [上轮复用工具](https://github.com/leopold1989/indigit-cat/blob/qa-refactor-20261215/tools/qa/check_long_evidence.py)属于标签 `qa-refactor-20261215`，覆盖原有 7 项内嵌长测。该工具尚未合入上述 main 起点，不能把这 12 个新案例记成已有结果。

### 旧任务归档

2026-12-16，因研发方向调整，原有 42 个 GitHub Issue 均以 `not_planned` 关闭。回查时开放 Issue 为 0，保留 138 条评论。关闭只结束旧排期，历史失败、部分交付与待核实项仍按原记录解释。下表供查找原件，不作为新任务队列。

| 主题 | 原 Issue 编号 |
| --- | --- |
| 项目与工具链 | #22、#29、#82、#84、#94 |
| 自动派单与交接 | #53、#54、#55、#56、#58、#60、#62、#65、#67、#68、#70、#77、#78、#88、#109 |
| 求解与数值证据 | #41、#43、#44、#46、#72、#73、#74、#75、#97 |
| 气动与数据来源 | #31、#42、#45、#80、#91、#92、#103、#106 |
| 敏感度与方案比较 | #81、#83、#102 |
| 跨行业研究 | #85、#86 |

保留的 7 个开放 PR 为 [#47](https://github.com/leopold1989/indigit-cat/pull/47)、[#48](https://github.com/leopold1989/indigit-cat/pull/48)、[#79](https://github.com/leopold1989/indigit-cat/pull/79)、[#99](https://github.com/leopold1989/indigit-cat/pull/99)、[#101](https://github.com/leopold1989/indigit-cat/pull/101)、[#104](https://github.com/leopold1989/indigit-cat/pull/104)、[#107](https://github.com/leopold1989/indigit-cat/pull/107)。本轮未合并、关闭或改写 PR，未修改认领记录、自动轮询或 CI。后续采用其中的工作前，核对实际提交及它对新设计问题的适用性。

## 以往排期与交接记录

> 以下为历史任务记录，含当时路由和授权；先查[版本化当前状态](CURRENT_STATUS.md)，不要把旧模型选择、任务安排或机器路径当成现行指令。2026-10-29 用户已确认路由，现行规则见 [MODEL_ROUTING](MODEL_ROUTING.md)。

## 2026-10-26：动力单项收尾与顺序交接（历史记录，战略待审）

用户授权顺序：动力单项失败 → Qt 剩余功能验收 → 气动诊断 → 之前生成数据接入。本轮只执行动力，未接入 DES-042 或编辑 Qt/气动实现、未启动 CFD。

REQ-041 当前源码已包含合同副本按版本值判别的修复；重新构建后 `direct_rate.config_replay` 通过，核心回归262/262（含最小 EV）、format-check退出0。通用固定后驱2秒直接燃油率实验、h/h2/h4、3次原生 replay 及实际拒绝路径完成；来源标签修正后最新归档 `car-data/powertrain/req041-close-20261026-v1/inputs-03` / `rolling-02`。具体版本绑定与限制见 [动力复核](evidence/POWERTRAIN-ROLLING-001.md)。原75/76失败日志保留。工程执行完成不等于科学批准；两道异家族把关 pending，calibration/holdout仍缺失。

后续明确拆分：

1. 由规定复核家族审当前 patch/源码和归档，形成把关1、把关2；未经独立复核不可对外声称车辆精度。
2. 父任务按用户顺序完成 Qt 剩余验收，再推进气动诊断和旧数据接入；消费现有版本化动力 CSV/manifest，不能把 assumed 控制或图谱移植当作 BMW/Tesla 标定。
3. 新编号需求单独做起步/离合或变矩器、怠速耦合，须取得适用参数及状态/能量边界；然后单独做换挡和瞬态验证。
4. 前项证据充分后再定义完整循环燃油验收及独立实测 holdout；最后扩展电池侧损耗/SOC/再生与 EV 电耗，保留现有 EV 回归。

BMW 为后续验证候选，Tesla 实车深化延后，原数据和 PRD 需求不删除。分阶段修订文本见 [PRD-REV-003](archive/body-tools-uncommitted-20261025/docs/requirements/prd-revision-drafts/PRD-REV-003-powertrain-staging.md)（待用户审核，不改冻结门槛）。

## 2026-10-25：DrivAer 接入与 REQ-040 布局并入 main

用户要求收口 main：把已完成的 DrivAer 本地实测基准接入与 REQ-040 Qt 布局增量提交、合并并验证。本次实际完成：

- DrivAer 接入：`bea4431`（只读资料生成器 + Qt 证据页入口 + 说明/专项测试）、`cad9e64`（EVD-032 与 CFD-BENCHMARK-CANDIDATES-001 证据卡）。数据/派生 HTML 仍在 ignored `external-cfd/`，不进 Git/发行包；科学状态保持 unvalidated / map_eligible=false。
- REQ-040：批准需求 `843e67e`，实现分支 `codex/req040-qt-layout` 以合并提交 `d8550c6` 并入（冲突解决同时保留 `sceneDetails_`/`thermalScale_` 与 DrivAer 按钮）；`eb8ecc7` 按 REQ-040 §1.3 把本机无法兑现的客户区尺寸登记为受限而非通过。
- 本次验证（同一候选，MinGW 13.1/Qt 6.8.3 Debug，`W:\build`）：增量编译通过；完整 CTest **263/266 Passed**，`desktop.ui_layout`、`desktop.ui_layout_dpi125`、`desktop.ui_layout_dpi150` 依 REQ-040 §1.3 标 **Skipped（环境受限）**——本机屏幕 2560×1080，125%/150% 下的可用逻辑工作区仅 2048×864 / 1707×720，1920×1080 与 999/800 逻辑高度无法兑现；可兑现帧的全部断言（精确尺寸、比例≥60%、侧栏 360、四工作区/滚动、分隔条、对比度、字体 11 pt、语义不变）仍逐项检查。`format-check` 退出 0。未运行性能实测与干净机验证。
- 复核：`REV-073`（把关 1）无 Critical，2 项 Important 均已在 `eb8ecc7` 处理（DrivAer 就绪判定残余已写入 `tools/cfd/drive-integration.md`；合并只提交已暂存内容）；`EVD-032-INTEGRATION-001`（把关 2）确认无超出 EVD-032 的宣称、状态列不变。两关同属 DeepSeek 家族，结论仍为**未经独立复核**；第三审计模型 disabled/reserved。

仍不能宣称：REQ-040 高 DPI 矩阵在本机为 NOT-RUN（需足够工作区的显示器重测，不得放宽断言或缩小字体）；DrivAer 仍为 unvalidated、不得作 BMW 330i/Model 3 或原创车壳证据；Qt 入口只检查 index.html/COMPLETE 存在、不校验哈希，按本地可信文件管理；`external-cfd/drivaer/execution-receipt.json` 属本地未入库回执，其 `independentReview` 字段措辞不准确，勿对外引用。

本次**未包含** main 工作树中其他未提交改动：`docs/MODEL_ROUTING.md`、`GATE-INDEPENDENCE-001.md`、`tools/mcp_lab/*`、`tests/mcp_lab/*`（被拒模型响应安全取证相关），保持原样不扫入本次提交；未跟踪的 `build-qt-*`/`build-qt-review` 构建目录与 `.codex/config.toml`、`ulw_status.json` 也未提交。

## 2026-10-24：路由恢复 GPT 生产链

用户决定：现行允许模型为 `gpt-6.1-sol`（需求、设计、实现）与 `deepseek/deepseek-v4-flash`（复核、证据、资料研究与只读定位）；生产链难题可显式升级到 `gpt-6-astra` high。`gpt-6-astra` 属 GPT 家族，只用于生产链，不用于把关 1/2。`deepseek-v4-pro` 与 GLM 家族停用，禁止派发、路由或静默回退。第三审计模型保持 `disabled / reserved`；两关仍同属 DeepSeek 家族，结论继续标“未经独立复核”。配置同步见 [MODEL_ROUTING](MODEL_ROUTING.md) 与 [角色矩阵](agents/ROLE_MODEL_MATRIX.md)。

## 2026-10-24：低耗模式模型路由迁移

GPT 家族额度当前不可用，`deepseek-v4-pro` 按用户决定停用。现行路由改为：实现与设计链 `opencode-go/glm-5.3-flash` high，复核与证据链 `deepseek/deepseek-v4-flash` high；只读定位与构建仍为 low。第三审计模型保持 `disabled / reserved`，不参与现行链路。GPT 与 `deepseek-v4-pro` 禁止派发、路由或静默回退。

两关（`simulation-reviewer` 与 `twin-validation-pm`）同属 DeepSeek 家族，与设计/实现链不同族但彼此同族。GPT 额度恢复前，所有结论只能标“待 GPT 复核 / 未经独立复核”。科学状态仍为 `unvalidated`；fixture 与 live 证据严格分列；本轮验证上限为 2 个 fixture case 与 1 个 live batch。路由集中定义在 `tools/mcp_lab/current_routes.py`，现行列表明细见 [MODEL_ROUTING](MODEL_ROUTING.md)。

> 2026-10-24 更新：本段已被上方“路由恢复 GPT 生产链”取代；GPT-6.1 Sol 与 gpt-6-astra 现为允许模型，GLM 与 `deepseek-v4-pro` 停用。

## 2026-10-24：按用户要求提前集成已有研究成果

用户要求“之前的成果推送到main”。本次以远端main `503d49a` 为基线，合并已验证任务分支 `bf6c131`，合并提交为 `4a834d6`。保留上游MCP、并行协议和已入库EVD-030；唯一冲突为本文件顶部新增段落，双方内容均保留。原任务工作树的未提交EVD-030草稿和本地Mean Results不进入本次提交。

合并树重新执行研究工具127/127测试（42.631秒）、Ruff、真实CLI帮助/四例规划/非法坡度拒绝，以及四套实际原生归档的库级验证，均符合预期；61份研究源码/示例/测试文件与此前验证分支一致。证据见 [本次集成记录](../.omo/evidence/prototype-product-ten-rounds-20261023/integration-main-20261024/integration.json)。MCP模块原样保留上游，因本地缺少其隔离Python依赖，本次不跑MCP专项；C++源码未变，不宣称新构建或新CTest结果。

这是R1–R7和R8A已有成果的提前合并，**仍为7/10**；R8的HTML/Vessel、R9资料包和R10安装验证尚未完成，科学与异家族复核仍未关闭。下方“最终集成后进入main”为此前计划，本条更新为本次提前集成，不代表十轮总目标完成。

## 2026-10-23：按文件范围并行实现

用户明确要求取消“单一 cpp-implementer”瓶颈，用 `deepseek-v4-flash` 加速。项目契约已改为：多个实现者可以并行，但每个实例必须独占独立 worktree 和互不重叠的写入范围；`CMakeLists.txt`、公共头文件、中央 schema、共享测试夹具和状态文档由指定实例串行修改。物理/数值核心、能量账本、记录兼容和冻结门槛仍优先使用 `gpt-6.1-sol` 或 `deepseek-v4-pro` high；flash 用于边界清楚的适配器、测试、文档、脚本和机械改动。并行不改变测试、证据卡和跨家族复核门槛。

> 历史继承：2026-10-23 的上段路由先被 2026-10-24 的低耗模式取代，当时 GPT 和 `deepseek-v4-pro` 均停用；当日稍后的“路由恢复 GPT 生产链”又取代了低耗模式。此处保留各时点记录；2026-10-29 确认的规则见 [MODEL_ROUTING](MODEL_ROUTING.md)。

首批并行结果（2026-10-23）：

- 策略分支 `codex/parallel-implementation-policy-20261023` 已推送，并已合并 main `e4438fa`；后续 `15e038d` 仅补充派发标签说明。包含并行协议、模型路由和分派登记。
- TASK-009 已由 `deepseek-v4-flash` 工作单元完成，分支 `codex/task009-parallel-20261023` 的 `dc32868` 已合并 main `e4438fa`。五份方法原件在 `core.autocrlf=true` 的隔离检出中逐字节、字节数和 SHA-256 均匹配，`git diff --check` 退出 0。
- 原型计划任务 3 已由 `deepseek-v4-flash` 工作单元完成，分支 `codex/prototype-evd030-parallel-20261023` 的 `496a573` 已合并 main `e4438fa`。EVD-030 固定六项上游来源和许可边界；HolisticPowertrain 缺根项目许可、T3CO/FASTSim 版本不交叠均判 no-go；上游运行仍 NOT-RUN。
- TASK-007 只读分层报告见 `.omo/evidence/task007-readonly-test-analysis-20261023/report.md`；它观察到 `mcp-task007-clean` 工作树已有 16 个测试文件、41 行 gate 接线，后续不得再开第二个同范围写者，应基于该工作树的实际增量收口。
- 当前剩余任务卡为 TASK-006（最终增量复核）、TASK-008（响应结算/负例与最终复核）、TASK-007（测试分层实现收口）；TASK-009 已完成。两份大计划仍各自受独立复核和工具链前置约束。

## 2026-10-23：十轮纵向原型研究工作流

用户授权拉取 main、新分支实施十轮增量、每轮推送并将验证后的候选集成 main。[十轮计划](../.omo/plans/prototype-product-ten-rounds-20261023.md)、已批准的 [REQ-039](requirements/REQ-039.md) 和 [商业假设提案](business/PROTOTYPE_GO_TO_MARKET_20261023.md) 已随 `eb65117` 推送到 main 与 `codex/prototype-product-10rounds-20261023`。商业提案仍待用户审核，没有发送客户、投资人消息或改变项目许可。

本月增量为现有 C++ 纵向模型上的参数研究：严格定义与工况模板、受限真实求解、记录完整性及 replay、四态目标判定、可行方案 Pareto、预声明扰动敏感性、离线报告和可验证资料包。任意组件布置及完整热/悬架原型仍属于 [REQ-038](requirements/REQ-038.md)，不能用标量扫描冒充完成。当前工程交付轮次 **7/10**：R1 `7040e83` 严格定义及规划、R2 `fb3a654` 四套 ICE/EV 受控模板、R3 `0de9de8` + `35781b6` 有界原生执行、R4 `0daea88` 记录完整性/指标来源/有界数值重放、R5 `79275ea` 四态工程目标判定、R6 `854ee422` 可行方案 Pareto 比较、R7 `f0ad9d4` 预声明单因素敏感性均已推送任务分支。R3 开发复核发现的构建日志关联漏洞已修复；各轮同族复核通过，科学与独立把关未关闭。

R4 有69/69 Python、9/9原生定向回归及当前提交真实 CLI 证据：28项指标与原CSV吻合，四例重放通过；只改速度并刷新哈希后，完整性检查仍通过而数值重放正确报告不一致。原始扩展模型加速输入的 StepExhaustion 原因尚未建立、未修复，后续滑行正例不替代该失败；最终提交的扩展模型重放覆盖限制见 [R4复核](../.omo/evidence/prototype-product-ten-rounds-20261023/r4/code-review.md)。R5 最终84/84 Python、15/15定向测试及8例新原生执行通过；当前 CLI 明确区分pass/fail/unknown/inapplicable，缺记录和无必需目标不能成为可行方案，可选目标失败不推翻已通过的必需约束，见 [R5真实验收](../.omo/evidence/prototype-product-ten-rounds-20261023/r5/root-qa.md)。这些是事前声明的假设工程练习门槛，不是科学验收；本轮未新增C++构建或CTest。R6 最终98/98 Python、14/14定向测试通过，12例新原生执行支撑实际比较；根代理从原CSV独立复算的7组前沿、24项观测一致，四个研究目录未被分析修改。并列方案保留，失败工况和缺失记录不进入前沿；EV滑行轮功均为0J，不宣称观察到非平凡双目标取舍。见 [R6验收](../.omo/evidence/prototype-product-ten-rounds-20261023/r6/root-qa.md)。R7 最终117/117 Python、19/19定向测试通过，12例新原生运行支撑显式基准/真实扰动幅度、带单位差商和匹配家族排序；根代理独立CSV复算及缺基准反例均吻合。实际研究未观察到排序翻转，数值稳健性仍不可判定，见 [R7验收](../.omo/evidence/prototype-product-ten-rounds-20261023/r7/root-qa.md)。R8 离线报告尚待样式策略和Vessel验收覆盖选择；执行细节见 [检查点](../.omo/notepads/prototype-product-ten-rounds-20261023.md)。main 的并行 `09f2713` 证据文档更新已拉取保留，产品增量将在最终集成时进入 main。

R8A 报告数据层已以 `e2446bb` 推送任务分支：冻结快照中的目标、前沿和所有预声明敏感度共用同一份核验记录，篡改/未知格式拒绝，缺失/部分结果不升为成功。最终10/10定向及127/127 Python测试通过；根代理在四套真实归档上核对23条CSV观测和一条缺失记录、两个拒绝反例，六树读取前后不变，同族复核通过，见 [R8A验收](../.omo/evidence/prototype-product-ten-rounds-20261023/r8/snapshot/root-qa.md)。这是库级前置增量，**仍为7/10**，不是HTML报告或Vessel验收完成；完整R8仍等待样式及浏览器覆盖选择，R9/R10/main集成未完成。本次未新增原生求解、replay、C++构建或CTest。

本次实际基线为 `64b096e`：参考版本 MinGW/Qt 构建 113 项完成，CTest **266/266** 通过（67.81 秒），LLVM 23.1.3 `format-check` 退出 0。它只覆盖该基线，不自动覆盖后续增量或证明科学精度。当前账户拒绝 DeepSeek Flash/Pro 路由；可继续同族开发复核，但两道异家族最终把关仍为 **未经独立复核**。未改变冻结门槛、科学状态或后台定时任务；原始 `car-data/Mean Results` 继续保留本地。

## 2026-10-22：REQ-033 三份实际仿真数据交付

用户批准的三包计算已在独立分支`codex/simulation-data-triplet-20261022`执行，未合并main。A：EPA通用电驱派生地图2562点与10818行纵向时序；B：原创assumed轮胎1848点与14424行七自由度姿态时序；C：原创无轮矩形车身18例真实OpenFOAM三维计算、966780行单元场、完整六分量载荷。不是三份实车真值，也没有接入C++/Qt。

可审核的[实际产物](../tools/simulation_data/results/README.md)、[证据卡EVD-016](evidence/EVD-016.md)包含固定配置、源/代码/结果哈希、重复与失败记录。完整B数据已随代码入库；A/C大文件及第三方完整派生地图保留本地，Git含摘要和完整文件索引。所有最终包verify通过，A/B双次生成字节相同。新模块Windows26项通过、Linux取消1项在WSL通过；既有CFD68项通过。C++/Qt/参考LLVM未跑，不继承历史验收。

**下一阶段优先解决CFD数值可信度：** 网格末两级最大归一化差7.07%，超过2%；细网格末步压力initial residual约0.113，不能宣称收敛。保持冻结门槛，另立有界任务分析网格/尾流分辨率、边界与迭代稳定性；随后才考虑气动图准入及三维烟流接入。A仍缺燃油/电池热模型，B仍缺真实轮胎与悬架硬点、闭环车辆接入。

复核代理因额度中断，仅返回两项Important，均经RED→GREEN补修并推送；**完整开发复核与异家族两道最终把关仍未完成**，所有数据保持unvalidated/map_eligible=false。流程/自主范围判断由用户后续审核，不更新科学状态列，不创建或修改后台任务。

## 2026-10-22：自主交付与远程检查点

用户最新授权：自主执行后续工程任务，每个任务完成即推送，优先在额度耗尽前保存到仓库；可以降低重复测试频率。执行提示词见 [LangGPT 自主交付](agents/autonomous-cfd-delivery.langgpt.md)。此授权覆盖下方 S1 历史记录中的“不 push”，不授予自动合并 main、放宽科学门槛、跨家族验收或任意外部发布权限。

已有 CFD 分支 `codex/cfd-integration-design-20261022` 已成功推送；远程 SHA 实际核验为 `c85fbf5ff5f26f6ca2d3819624a6d15cad63c795`。推送前 Python 3.12.6 的 S1 套件 51/51 通过、`git diff --check` 退出 0。main 未改变，用户 `car-data/Mean Results` 保持本地。

vehicle-lead 根据本轮用户自主授权批准 [REQ-032](requirements/REQ-032.md) / [DES-027](design/DES-027.md) 的工程实施，按 [两任务计划](design/DES-027-implementation-plan.md) 顺序交付。REQ 草案中的待批准以本条为准；这是执行授权，不是完成验收。第一项固定 DAT 适配器，第二项独立离线二维实测平均流场烟流演示，不是已接入 Qt 的完整三维风洞。选择 Python 标准库和浏览器 Canvas，不增加 CFD 求解器或 npm 依赖；保留 -9999 掩码，不从 RMS 编造瞬态湍流。当前 Node 实测 24.14.1 与参考机历史 24.20.0 不同，Python 为 3.12.6；Chrome 155.0.8059.85 可供可选浏览器检查。版本差异不隐瞒、不静默升级，不替代参考机/Qt 验收。

流程文档由用户后续审核；本轮先执行小增量并留下判断记录。未取得跨家族最终复核，科学状态仍 `unvalidated`。

### 本轮最终交付（REQ-032）

固定 DAT 适配器和离线二维平均场烟流查看器两个任务的软件交付已完成；最终代码候选 `ddc284877c346bd306c48d3763abdfd1e6e09dba` 已推送到上述分支。两个任务复查、整分支 GPT 同族开发复查、一次集中补修及一次定向复核完成；四项 Minor 均已处理，无新增修复项，结论见 [REV-045](reviews/REV-045.md)。**这不是跨家族独立验收，也不批准合并 main。**

烟流现在可在本地打开：`C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat/external-cfd/verification-req032/smoke-fastback-delivery.html`，SHA256 `87b557966df78e595cc35bb1cbfe37e92cf424f23a57b08a2f5e3a9186511a0b`。它使用已下载实测平均速度驱动短烟丝，支持暂停、重置、慢放、缺测遮罩和来源显示；不是三维体积烟雾，**原 Qt 风洞未接入此数据**。源码/生成命令已推送，真实数据及派生 HTML、截图只保留本地，使用说明见 [mean-flow](../tools/cfd/mean-flow.md)。

最终相关执行：Python CFD **68/68**、Node **24/24**，命令退出 0；真实 Chrome 的导入/错误清空/控件/减少动态/焦点、320px 布局和放大文字已检查，页面 Runtime 异常 0、HTTP 请求 0。原画布比例、标签重叠、窄屏溢出和不触达目标分支的输出冲突测试均有保留的失败/修复记录；不以低频测试换取门槛放宽。详细工具版本、哈希、能力缺口和自主判断代价见 [S2 实施记录](design/DES-027-implementation-plan.md#2026-10-22-s2-软件执行记录)。

下一阶段须另立原生应用/三维接入需求，核实参考 Qt 工具链和几何/工况对应，并安排异家族最终复核。当前只有二维平均切面，不能补造第三速度分量、瞬态湍流或车辆载荷。REQ-032 两任务不再重复领取；用户仍需审核流程/战略文档，科学状态保持 `unvalidated` / `map_eligible=false`。没有新建或修改后台定时任务，不承诺会话结束后继续自动运行。

### 检查点历史（保留失败与修复过程）

REQ-032 Task 1 软件候选 `ab58092` 已推送并核验远程 SHA：固定 DAT 导出器、12 项新增单测及说明。Python CFD 全集 63/63 通过；真实 DAT 双次导出均退出 0，逐点核对 115275 点（46182 无效、69093 有效、5142 逆流），输出 2305784 bytes，SHA256 `03cae550724dc71b5e49c25043e0a1dc5dc10e68858d1dda01f4e66f71679de0`，字节一致。GPT 同族任务复查无 Critical/Important；一项非阻断建议：将真实输入已核对的“已有输出拒绝”补成准入后的自动回归。Task 2 可见烟流继续执行；这不是浏览器或 Qt 验收。

REQ-032 Task 2 软件候选 `4b0a8a8` 已形成：独立离线 Canvas 查看器、掩码安全双线性/RK2、HTML 包装器和测试。Node 24.14.1 的 20/20、Python CFD 68/68 通过；真实 Chrome 155.0.8059.85 检查暂停/重置/倍率、无数据入口/真实文件导入/错误清空、减少动态效果、键盘焦点、桌面/窄屏及浏览器大字号，观察到运行异常 0、页面 HTTP 请求 0。尚在任务与最终同族开发复查，不能写为独立验收。

本地可直接打开 `external-cfd/verification-req032/smoke-fastback-final.html`（SHA256 `fdc8871b18b3b755eed1e749de6b4ebb9156dc71f50fe0b58150f0545c854e7a`）；复现命令见 [mean-flow 说明](../tools/cfd/mean-flow.md)。真实数据、HTML 和截图均未提交。当前效果是局部二维短烟丝/示踪，默认 400 粒子；不是三维体积烟雾，Qt 风洞未改。自主设计补充：保存接受子步折线，避免帧起终点的直线穿过缺测区；有界增加内存和绘制工作。桌面 Z 轴标题间距、Canvas 标签随文字放大的适配还可完善，交最终复查定级。

任务复查发现窄屏独立限幅画布宽高会拉伸源坐标；已在 `c940af932874652ed0dbd3caa5c120d1dd9451a3` 修正为共同缩放，推送并核验远程同 SHA。两项新增反例先失败后通过，Node 22/22；JS 单独修复未重复 Python 全集。任务定向复查通过；整分支最终开发复查仍在进行。最新本地入口为 `external-cfd/verification-req032/smoke-fastback-r1.html`（SHA256 `477641719848cb9c38cab113cc6ca535bc825b9a20e155a3d0f85fea33978a86`），旧制品保留用于追溯。真实 Chrome 320px 与超大画布确认比例修正、运行异常/页面 HTTP 请求均 0。320px 截图仍可见横向滚动条，先前 `scrollWidth > innerWidth` 的探针不足以排除此问题；与紧凑 Canvas 标签一起交最终复查，不写为无缺陷或独立验收。

## 2026-10-22：REQ-031 离线 CFD / 风洞资料包执行授权

vehicle-lead 根据用户“按照你的建议继续工作”，批准 [REQ-031](requirements/REQ-031.md) 的 S1 七份固定 CSV 离线提取、来源绑定、缺失记录和软件反例测试，按 [DES-026 实施计划](design/DES-026-implementation-plan.md) 的 Task 1–3 顺序执行。仅使用已核实的 Python 3.12.6 标准库，在 `codex/cfd-integration-design-20261022` 隔离分支实施；本记录是工程范围授权，不是完成或科学验收结论。

不包括 PIV/二维流场界面、原创几何 CFD、环境安装、AeroMap/车辆求解接入、原始数据提交、push 或 merge。后续二维实测流场演示另立需求。跨家族最终复核仍缺失，所有资料包保持 `unvalidated`，不更改冻结科学门槛或状态列。本记录未取得用户对战略/流程文件的独立审核，不作为此类审核的替代。

S1 软件候选 `80c952f` 已实现：Python 3.12.6 的 51/51 定向套件通过；七份登记原件各提取两次（14 次 CLI，28 条原始观测），输入哈希、原数值、封存与重复字节均核对通过。额外真实文件验证确认大写/混合大小写 SHA256 准入成功，错误 hash 返回 2 且不创建输出。三任务及全分支 GPT 同族开发复核已完成，提出的 BOM 字节预算、哈希大小写及署名文案问题均已修复；不能替代独立把关。可复跑入口见 [工具说明](../tools/cfd/dataset-extraction.md)，执行口径见 [S1 实施记录](design/DES-026-implementation-plan.md#2026-10-22-s1-软件执行记录)。C++/Qt/CTest/LLVM 格式/渲染 NOT-RUN，风洞烟流与车辆受力未改。保留隔离分支，未合并；后续推送事实见上方新授权记录。

## 2026-10-21：REQ-029 双模型 MCP 实验室实施中

用户已授权 GPT / DeepSeek、LangGPT 指令、Codex 原生 MCP 与定时运行，以及无限预算策略；第三运行模型审计保持预留。任务范围见 [REQ-029](requirements/REQ-029.md)、[DES-022](design/DES-022.md) 与 [DES-024](design/DES-024.md)。无限预算不取消单批资源限制、取消/停止、所有权和失败记账。

固定 Codex 的实际项目配置、MCP 七工具、真实 C++ 求解与 replay 已通过，[REV-041](reviews/REV-041.md) 对固定宿主增量独立限定通过。当前继续实现被拒模型响应的安全取证，然后完成真实 A/B 预检和批次、本地调度与原生定时触发、最终软件证据；这些未完成项不得继承宿主小单元的通过状态。此处记录实际进度，不改变 ACCEPTANCE/PHYSICS 的状态列。

真实参照与冻结方法提案分别见 [EVD-012](evidence/EVD-012.md)、[EVD-013](evidence/EVD-013.md)、[EVD-014](evidence/EVD-014.md) 和 [DES-023](design/DES-023.md)。同源认证表不能作为独立验证，所需实测时序和不确定度仍缺失；合成数据保持来源标记，科学状态 `unvalidated`，新数值门槛待用户审核。

以下为 2026-10-18 的历史排期快照，保留原有版本和未运行结论，不代表 REQ-029 当前执行状态。

## 2026-10-18 历史排期

更新：2026-10-18。产品源码基线 `50ceeb4`，上次完整交接 `8752261`。本次仅整理文档，沿用既有任务优先级，不新增预算、外发或科学验收授权。

[文档分类](README.md) · [工程总结](PROJECT_SUMMARY.md) · [七轮交接](../tools/design-review/seven-round-handoff.md) · [完整历史计划](archive/2026-10-18/original/docs/NEXT_STEPS.md)

## 当前结论

- **源码：** 报告、受控双车比较、恒坡、局部压力、风洞显示和七轮工程改进已交接。主应用仍为 C++20 / Qt Widgets / custom OpenGL；外壳与烟流不会自动生成 CFD 或实车 CdA。
- **工程执行：** 当前源码的构建、CTest、原生 Qt、真实 QA、DPI/性能及参考 LLVM 格式门尚未执行。最新七轮只包含静态开发复查与纯 PowerShell 合成证据夹具自检，见 [EVD-009](evidence/EVD-009.md)。历史 `7712c99` 的158/158、`9965686` 的190/192与专项12/12属于各自版本。
- **科学/交付/商业：** 真实基线验证仍缺身份一致的参数/参照；跨家族最终把关、适用制品许可和外发前干净机验收未闭合。试点、价格和融资方案不等于真实客户/收入。证据与待办以相应编号记录为准。

## 下一批任务

| 顺序 | 负责人 | 可检查的交付 | 前置与缺失时的处理 |
|---|---|---|---|
| P0：当前候选工程收口 | build-runner → simulation-reviewer | 同一源码版本的新构建、全套实际测试集合/日志、参考格式门；首先定位 `paired.invalid`、`report.degenerate` 的源码修正是否真实通过 | 在允许构建的参考机阶段执行；本次不执行，也不拿旧二进制验证新源码 |
| P0：原生组合场景 | build-runner → simulation-reviewer | 双车等价/互换/同步/失败与导出；压力单位/图例/身份/GL状态；焦点内相机；紧凑告警和非CFD标签；两次独立完整风洞QA原件 | 使用[七轮交接中的实际命令](../tools/design-review/seven-round-handoff.md)；检查选定/执行/禁用清单、二进制哈希和实际截图，禁止借旧图补本次缺口 |
| P0：独立最终把关 | 不同家族 simulation-reviewer、twin-validation-pm | 对同一 diff/制品/日志的正确性复核及适用声明；有证据再提出状态变更 | 单一家族环境只做开发复查，保持“未经独立复核”；执行成功与科学有效分别记录 |
| P1：已有数据口径核准 | reference-researcher → twin-validation-pm | EPA车型行/单位/来源、循环完整性、D3代理身份与划分、DrivAerNet轴契约等有界证据 | 文件存在和哈希匹配只关闭取得/字节核对；不能补齐车型、许可、标定/验证划分。见[数据入口](README.md#数据与科学证据) |
| P1：一个完整教学任务 | vehicle-lead / requirements-analyst | 冻结共同动力 → 只改变假设CdA → 同步比较 → 导出 → 独立重算/报告；记录任务完成与反馈 | 没有真实数据时使用显式假设案例；正式外发前关闭对应制品验收，按已有约定取得发送授权 |
| 后续增量 | 对应需求/设计/实现角色 | 原计划中的参数扫描、课程模板、授权外部结果、CFD接线及更复杂动力学 | 由客户任务、可用数据与前序验收决定；DES-017/018蓝图不是全部已批准或已开发 |

当前授权范围内无需重复请求工程排期决定。只有实际需要用户提供的访问权限、预算、特定外部发送等事项集中登记在[OWNER_ACTIONS](OWNER_ACTIONS.md)；历史请求是否已发以具体 [OUTBOX](evidence/status-change-drafts/OUTBOX-001.md) 条目为准，不推导新增外发授权。

## 七轮源码交接摘要

| 轮次 | 结果 | 提交 |
|---|---|---|
| 1 | 成对输入按 legacy/extended 的真实合法域检查，A/B分别覆盖 | `393aa70` |
| 2 | 报告测试检查真实 SVG 数值，避免 `provenance` 被当作 `nan` | `1845f57` |
| 3 | Qt主题、QSS和绘制共用类型化颜色 | `3be6c24` |
| 4 | 独立纯压力标量映射：零中心、常值、非法与极值 | `bbc02f5` |
| 5 | 压力面元/图例同一映射，Pa与静态工况身份；紧凑回退告警修正 | `ebb1ca4`、`2e141b5` |
| 6 | 焦点内相机快捷键、边界与双窗同步；恢复紧凑非CFD标签 | `dfd551f`、`fb4a645` |
| 7 | A/B颜色+线型+标记；本次完整QA归档及二进制身份；独立CMake脚本策略修正 | `7820393`、`50ceeb4` |

需求/复查/声明边界：[REQ-025](requirements/REQ-025.md) → [REV-018](reviews/REV-018.md) / [REV-019](reviews/REV-019.md) / [REV-020](reviews/REV-020.md) → [EVD-009](evidence/EVD-009.md)。四个纯压力映射、相机键盘及受影响原生回归均未运行；直接执行的 PowerShell 合成夹具不等于 CTest 或真实风洞 QA。

## 数据不足时的既有预备方案

| 缺口 | 继续推进的范围 | 恢复原目标的条件 |
|---|---|---|
| 真实车辆参数/独立实测 | 通用教学、假设敏感性与记录/失败路径 | 同身份授权数据、明确物理口径及独立验证集 |
| CFD/工程几何/压力参考 | 原创车壳、参数化烟流、导入数据原工况检查 | 匹配几何/边界/参考量、网格收敛与来源证据 |
| 当前运行环境或执行授权 | 源码和静态检查、精确版本交接 | 获准且具备环境清单工具的参考机 |
| 客户、预算或交付条件 | 有界任务/反馈材料及内部演示 | 具名使用需求、适用制品验收和相应外发/预算授权 |

原八条路线、止损时间、G1–G8明细、所有者决策和各轮完整执行记录均在[整理前原文](archive/2026-10-18/original/docs/NEXT_STEPS.md)，不因摘要省略而撤销、完成或重启。冻结门槛继续以 [PRD](PRD.md) / [ACCEPTANCE](ACCEPTANCE_CONDITIONS.md) 为准。

## 本次文档整理

1. 核对代码、环境、证据与目录结构；区分错误、历史快照和未核实项。
2. 压缩当前入口，完整原文进入[历史归档](archive/2026-10-18/README.md)；数字编号的需求、设计、证据和复核原件继续保留原位置。
3. 用版本化清单、原文保全核对、相对链接/锚点和实际 diff 检查完成交接。本次不构建、不运行车辆程序、不改变科学状态。

整理的发现、分类与使用方式统一见[文档入口](README.md)。

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="七轮工程优化2026-10-18实施计划与交接台账"></a>[七轮工程优化（2026-10-18；实施计划与交接台账）](archive/2026-10-18/original/docs/NEXT_STEPS.md#七轮工程优化2026-10-18实施计划与交接台账)
- <a id="七轮范围接口与验收"></a>[七轮范围、接口与验收](archive/2026-10-18/original/docs/NEXT_STEPS.md#七轮范围接口与验收)
- <a id="重点复查与接口依赖"></a>[重点复查与接口依赖](archive/2026-10-18/original/docs/NEXT_STEPS.md#重点复查与接口依赖)
- <a id="风洞烟雾增强执行交接2026-10-18软件范围通过独立复核待完成"></a>[风洞烟雾增强执行交接（2026-10-18；软件范围通过，独立复核待完成）](archive/2026-10-18/original/docs/NEXT_STEPS.md#风洞烟雾增强执行交接2026-10-18软件范围通过独立复核待完成)
- <a id="项目总结与本次汇总提交2026-10-16"></a>[项目总结与本次汇总提交（2026-10-16）](archive/2026-10-18/original/docs/NEXT_STEPS.md#项目总结与本次汇总提交2026-10-16)
- <a id="同动力双车受控对比2026-10-16源码交接原生验收待执行"></a>[同动力双车受控对比（2026-10-16；源码交接，原生验收待执行）](archive/2026-10-18/original/docs/NEXT_STEPS.md#同动力双车受控对比2026-10-16源码交接原生验收待执行)
- <a id="竞品差距收敛与实验对比报告2026-10-16源码交接运行验收待执行"></a>[竞品差距收敛与实验对比报告（2026-10-16；源码交接，运行验收待执行）](archive/2026-10-18/original/docs/NEXT_STEPS.md#竞品差距收敛与实验对比报告2026-10-16源码交接运行验收待执行)
- <a id="qt-模块化外壳与局部压力观察2026-10-16源码交接原生验收待执行"></a>[Qt 模块化外壳与局部压力观察（2026-10-16；源码交接，原生验收待执行）](archive/2026-10-18/original/docs/NEXT_STEPS.md#qt-模块化外壳与局部压力观察2026-10-16源码交接原生验收待执行)
- <a id="钛灰概念车与蓝白风洞呈现2026-10-16设计与源码交接"></a>[钛灰概念车与蓝白风洞呈现（2026-10-16；设计与源码交接）](archive/2026-10-18/original/docs/NEXT_STEPS.md#钛灰概念车与蓝白风洞呈现2026-10-16设计与源码交接)
- <a id="qt-车体风洞展示与恒坡道路2026-10-15-启动2026-10-16-源码交接"></a>[Qt 车体、风洞展示与恒坡道路（2026-10-15 启动；2026-10-16 源码交接）](archive/2026-10-18/original/docs/NEXT_STEPS.md#qt-车体风洞展示与恒坡道路2026-10-15-启动2026-10-16-源码交接)
- <a id="创业阶段数据缺失预备方案2026-10-15原供-opus-55-审核2026-10-15-用户委派由-vehicle-lead-决定"></a>[创业阶段数据缺失预备方案（2026-10-15；原供 Opus 5.5 审核，2026-10-15 用户委派由 vehicle-lead 决定）](archive/2026-10-18/original/docs/NEXT_STEPS.md#创业阶段数据缺失预备方案2026-10-15原供-opus-55-审核2026-10-15-用户委派由-vehicle-lead-决定)
- <a id="经营判断与适用范围"></a>[经营判断与适用范围](archive/2026-10-18/original/docs/NEXT_STEPS.md#经营判断与适用范围)
- <a id="1-工程质量数据不足时仍须交付可靠的软件"></a>[1. 工程质量：数据不足时，仍须交付可靠的软件](archive/2026-10-18/original/docs/NEXT_STEPS.md#1-工程质量数据不足时仍须交付可靠的软件)
- <a id="2-状态与证据缺少历史原件时停止反复整理无法证明的结论"></a>[2. 状态与证据：缺少历史原件时，停止反复整理无法证明的结论](archive/2026-10-18/original/docs/NEXT_STEPS.md#2-状态与证据缺少历史原件时停止反复整理无法证明的结论)
- <a id="3-内测包环境或许可受阻时先验证使用价值"></a>[3. 内测包：环境或许可受阻时，先验证使用价值](archive/2026-10-18/original/docs/NEXT_STEPS.md#3-内测包环境或许可受阻时先验证使用价值)
- <a id="4-真实对照把首次证据目标收敛到数据真正支持的范围"></a>[4. 真实对照：把首次证据目标收敛到数据真正支持的范围](archive/2026-10-18/original/docs/NEXT_STEPS.md#4-真实对照把首次证据目标收敛到数据真正支持的范围)
- <a id="5-燃油主线优先建设通用案例减少对-bmw-私有数据的依赖"></a>[5. 燃油主线：优先建设通用案例，减少对 BMW 私有数据的依赖](archive/2026-10-18/original/docs/NEXT_STEPS.md#5-燃油主线优先建设通用案例减少对-bmw-私有数据的依赖)
- <a id="6-cfd分开安排执行工具与真实车辆气动研究"></a>[6. CFD：分开安排执行工具与真实车辆气动研究](archive/2026-10-18/original/docs/NEXT_STEPS.md#6-cfd分开安排执行工具与真实车辆气动研究)
- <a id="7-首家试用机构合作受阻时先确认需求是否存在"></a>[7. 首家试用：机构合作受阻时，先确认需求是否存在](archive/2026-10-18/original/docs/NEXT_STEPS.md#7-首家试用机构合作受阻时先确认需求是否存在)
- <a id="8-d3-双电机代理车设置明确的投入上限"></a>[8. D3 双电机代理车：设置明确的投入上限](archive/2026-10-18/original/docs/NEXT_STEPS.md#8-d3-双电机代理车设置明确的投入上限)
- <a id="缺失数据与声明边界"></a>[缺失数据与声明边界](archive/2026-10-18/original/docs/NEXT_STEPS.md#缺失数据与声明边界)
- <a id="分批投入与数据获取止损"></a>[分批投入与数据获取止损](archive/2026-10-18/original/docs/NEXT_STEPS.md#分批投入与数据获取止损)
- <a id="商业假设与近期验证方式"></a>[商业假设与近期验证方式](archive/2026-10-18/original/docs/NEXT_STEPS.md#商业假设与近期验证方式)
- <a id="交给-opus-55-的重点审阅项"></a>[交给 Opus 5.5 的重点审阅项](archive/2026-10-18/original/docs/NEXT_STEPS.md#交给-opus-55-的重点审阅项)
- <a id="本次文档交付范围"></a>[本次文档交付范围](archive/2026-10-18/original/docs/NEXT_STEPS.md#本次文档交付范围)
- <a id="历史执行记录原文2026-10-14-至-2026-10-15"></a>[历史执行记录原文（2026-10-14 至 2026-10-15）](archive/2026-10-18/original/docs/NEXT_STEPS.md#历史执行记录原文2026-10-14-至-2026-10-15)
- <a id="本轮执行记录-a交付基线与结论边界"></a>[本轮执行记录 A：交付基线与结论边界](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮执行记录-a交付基线与结论边界)
- <a id="本轮执行记录-b八项已批准任务的实际处置"></a>[本轮执行记录 B：八项已批准任务的实际处置](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮执行记录-b八项已批准任务的实际处置)
- <a id="本轮执行记录-c剩余阻塞负责人和关闭证据"></a>[本轮执行记录 C：剩余阻塞、负责人和关闭证据](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮执行记录-c剩余阻塞负责人和关闭证据)
- <a id="本轮执行记录-d停机条件澄清与科学门"></a>[本轮执行记录 D：停机条件澄清与科学门](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮执行记录-d停机条件澄清与科学门)
- <a id="本轮执行记录-ep0-8自检与交付限制"></a>[本轮执行记录 E：P0-8自检与交付限制](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮执行记录-ep0-8自检与交付限制)
- <a id="历史执行记录保留原日期与结论当前排期见上文"></a>[历史执行记录（保留原日期与结论；当前排期见上文）](archive/2026-10-18/original/docs/NEXT_STEPS.md#历史执行记录保留原日期与结论当前排期见上文)
- <a id="0-w1-已完成7-天计划-d1d7"></a>[0. W1 已完成（7 天计划 D1–D7）](archive/2026-10-18/original/docs/NEXT_STEPS.md#0-w1-已完成7-天计划-d1d7)
- <a id="1-m0--m1-进入条件核对prd-8"></a>[1. M0 → M1 进入条件核对（PRD §8）](archive/2026-10-18/original/docs/NEXT_STEPS.md#1-m0--m1-进入条件核对prd-8)
- <a id="2-下一周任务w2按优先级"></a>[2. 下一周任务（W2，按优先级）](archive/2026-10-18/original/docs/NEXT_STEPS.md#2-下一周任务w2按优先级)
- <a id="21-参考机实测build-runnergpt-5-minilow"></a>[2.1 参考机实测（build-runner，gpt-5-mini，low）](archive/2026-10-18/original/docs/NEXT_STEPS.md#21-参考机实测build-runnergpt-5-minilow)
- <a id="22-ci-复测-w1-新用例build-runner"></a>[2.2 CI 复测 W1 新用例（build-runner）](archive/2026-10-18/original/docs/NEXT_STEPS.md#22-ci-复测-w1-新用例build-runner)
- <a id="23-基线冻结reference-researchergpt-6-lunamedium需用户"></a>[2.3 基线冻结（reference-researcher，gpt-6-luna，medium；需用户）](archive/2026-10-18/original/docs/NEXT_STEPS.md#23-基线冻结reference-researchergpt-6-lunamedium需用户)
- <a id="24-chrono-单车-smokephysics-architect-设计--cpp-implementer需用户决定时机"></a>[2.4 Chrono 单车 smoke（physics-architect 设计 → cpp-implementer；需用户决定时机）](archive/2026-10-18/original/docs/NEXT_STEPS.md#24-chrono-单车-smokephysics-architect-设计--cpp-implementer需用户决定时机)
- <a id="25-aeromap-接入物理physics-architect--cpp-implementer"></a>[2.5 AeroMap 接入物理（physics-architect → cpp-implementer）](archive/2026-10-18/original/docs/NEXT_STEPS.md#25-aeromap-接入物理physics-architect--cpp-implementer)
- <a id="26-外观验收需用户看图"></a>[2.6 外观验收（需用户看图）](archive/2026-10-18/original/docs/NEXT_STEPS.md#26-外观验收需用户看图)
- <a id="27-小项"></a>[2.7 小项](archive/2026-10-18/original/docs/NEXT_STEPS.md#27-小项)
- <a id="28-产品层流水线试运行复盘2026-10-12"></a>[2.8 产品层流水线试运行复盘（2026-10-12）](archive/2026-10-18/original/docs/NEXT_STEPS.md#28-产品层流水线试运行复盘2026-10-12)
- <a id="29-阶段-a-进度2026-10-12agent-自主决策"></a>[2.9 阶段 A 进度（2026-10-12，agent 自主决策）](archive/2026-10-18/original/docs/NEXT_STEPS.md#29-阶段-a-进度2026-10-12agent-自主决策)
- <a id="210-阶段-b-准备req-003-循环能量2026-10-12"></a>[2.10 阶段 B 准备：REQ-003 循环能量（2026-10-12）](archive/2026-10-18/original/docs/NEXT_STEPS.md#210-阶段-b-准备req-003-循环能量2026-10-12)
- <a id="211-阶段-b-推进证据卡方法冻结与第三方数据2026-10-12agent-自主"></a>[2.11 阶段 B 推进：证据卡方法冻结与第三方数据（2026-10-12，agent 自主）](archive/2026-10-18/original/docs/NEXT_STEPS.md#211-阶段-b-推进证据卡方法冻结与第三方数据2026-10-12agent-自主)
- <a id="212-本机-windows-构建与数据下载2026-10-12"></a>[2.12 本机 Windows 构建与数据下载（2026-10-12）](archive/2026-10-18/original/docs/NEXT_STEPS.md#212-本机-windows-构建与数据下载2026-10-12)
- <a id="213-原生多模型编排2026-10-13"></a>[2.13 原生多模型编排（2026-10-13）](archive/2026-10-18/original/docs/NEXT_STEPS.md#213-原生多模型编排2026-10-13)
- <a id="214-本轮执行结果与当前优先级2026-10-13"></a>[2.14 本轮执行结果与当前优先级（2026-10-13）](archive/2026-10-18/original/docs/NEXT_STEPS.md#214-本轮执行结果与当前优先级2026-10-13)
- <a id="3-通用规则"></a>[3. 通用规则](archive/2026-10-18/original/docs/NEXT_STEPS.md#3-通用规则)
- <a id="本轮证据交付2026-10-15evidence-delivery-20261014"></a>[本轮证据交付（2026-10-15，evidence-delivery-20261014）](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮证据交付2026-10-15evidence-delivery-20261014)
- <a id="本轮事实与结论边界"></a>[本轮事实与结论边界](archive/2026-10-18/original/docs/NEXT_STEPS.md#本轮事实与结论边界)
- <a id="每任务状态与阶段结算t13"></a>[每任务状态与阶段结算（T13）](archive/2026-10-18/original/docs/NEXT_STEPS.md#每任务状态与阶段结算t13)
- <a id="既有事实明细"></a>[既有事实明细](archive/2026-10-18/original/docs/NEXT_STEPS.md#既有事实明细)
- <a id="数据缺失止损表对应-acc-rev-002-g1g8"></a>[数据缺失止损表（对应 ACC-REV-002 G1–G8）](archive/2026-10-18/original/docs/NEXT_STEPS.md#数据缺失止损表对应-acc-rev-002-g1g8)

</details>

