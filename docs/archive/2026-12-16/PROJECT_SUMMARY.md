> **历史记录** · 保存自 [2026-12-08 的 main](https://github.com/leopold1989/indigit-cat/blob/40b2c7790c520db00cfb2cf53e60890162e591cd/docs/PROJECT_SUMMARY.md)。请从[现行文档](../../README.md)确认当前任务、权限与验收条件。下文的日期、命令与判断保留当时语境。

# 项目状态摘要

> 此页为 `50ceeb4` 的历史状态快照；后续执行和未完成项见[版本化当前状态](../../CURRENT_STATUS.md)，不覆盖原结果。

更新：2026-10-18，按仓内源码与版本化证据整理；未构建、未运行 Qt，不签发科学或跨家族最终结论。源码快照为 `50ceeb4`，整理前文档交接为 `8752261`；后续文档提交不自动形成新的运行结果。分类入口见 [docs/README](../../README.md)，接手顺序见 [AGENT_HANDOFF](../../AGENT_HANDOFF.md)。

## 1. 五类状态分别记录

| 状态 | 当前依据与表述边界 |
|---|---|
| 源码交付 | C++20/Qt 降阶车辆原型、记录/重算、报告与双车流程已有源码；REQ-025 七轮工程和显示增量及静态修正已交接至 `50ceeb4`。源码交付不等于当前功能已运行，见 [源码交接](../../../tools/design-review/seven-round-handoff.md)、[EVD-009](../../evidence/EVD-009.md) |
| 工程执行 | EVD-009 的七轮 CMake/C++/CTest、Qt/真实QA、截图/性能均 **NOT-RUN**；仅纯 PowerShell 合成证据夹具直接自检退出0。历史 [EVD-008](../../evidence/EVD-008.md) 对 `9965686` 记录风洞 **12/12**、全套 **190/192**，`paired.invalid`、`report.degenerate` 失败；当前修正未重跑，不能写成192/192或沿用历史性能 |
| 科学有效 | 保持未验证；同身份授权整车参照、完整参数、事前冻结方法及不重叠标定/验证集仍缺。烟流、局部压力显示、同代码重算和软件测试不补足整车/CFD证据；冻结门槛保持 [ACCEPTANCE_CONDITIONS](../../ACCEPTANCE_CONDITIONS.md) 原文 |
| 可交付 | 有历史安装包、部署脚本、上手和内测材料；当前候选原生验收、逐依赖许可及外发前干净Windows检查仍未闭合。开发阶段干净机检查按既有用户决定暂缓；入库或推送main不等于批准外发，见 [OWNER_ACTIONS](../../OWNER_ACTIONS.md) |
| 商业成立 | 现有战略选择车辆工程课程/实验室为首个客户群；仓内未见足以核实使用、重复使用、签约或收入的证据。商业计划中的价格、客户数、融资与成本仍为假设，见 [STRATEGY](../../STRATEGY.md)、[商业计划](../../business/BUSINESS_PLAN.md)；这不推断公司实际收入为零 |

[ENVIRONMENT](../../ENVIRONMENT.md) 中 `7712c99` 的158/158与参考格式失败，EVD-008的风洞软件执行，EVD-009的七轮NOT-RUN各有独立版本范围，不能拼接为当前全绿。EVD-008历史原始日志/截图未在本工作树重新复核；本次也未重复签发历史性能结论。

## 2. 当前主要问题

| 问题 | 当前事实与处理入口 |
|---|---|
| 运行与最终复核缺口 | [REV-020](../../reviews/REV-020.md) 记录GPT家族内静态开发复查及R5-1/R6-1/R7-1源码关闭；CMake正常/拒绝入口、真实Qt/QA及回归未执行。两道最终跨家族把关仍缺，保持“未经独立复核”，细项见 EVD-009 §7 |
| 实车数据身份和用途未闭合 | [BASELINE_PARAMETERS](../../BASELINE_PARAMETERS.md) 的US2024 BMW330i后驱/Model3 RWD决策不等于完整参数冻结；D3的2020双电机长续航四驱不能补作该后驱验证。先核对已有原件的身份、单位、哈希、许可和标定/验证用途，缺失保持缺失 |
| 工具/产物/历史状态混用 | profile、测试注册、SDK目录和旧二进制都不证明当前可执行。按 ENVIRONMENT 区分参考机门禁与辅助检查；本轮文档分类和归档仅整理事实，不升级科学状态 |
| 显示与科学预测容易混淆 | 原创车壳、烟流、RGB LUT、相机和线型是显示选择；手动CdA不由外壳推导，静态局部压力导入不产生CFD场。范围见 [PHYSICS_AERO_STATUS](../../PHYSICS_AERO_STATUS.md)、[REQ-023](../../requirements/REQ-023.md)、[REQ-025](../../requirements/REQ-025.md) |
| 功能增量尚未形成客户证据 | 教学流程与经营假设需要真实任务完成、再次使用和支持工时证据；视觉演示和功能数量不能代替。当前建议、用户决策与待办分别见 STRATEGY、OWNER_ACTIONS、NEXT_STEPS |

## 3. 下一步从哪里接手

当前优先级及负责人统一见 [NEXT_STEPS](NEXT_STEPS.md)，本文不另立战略或重排计划：

- 工程验收：在获准执行的阶段按 ENVIRONMENT 与[七轮源码交接](../../../tools/design-review/seven-round-handoff.md)运行，保留真实失败、完整原件及被测版本；不能用合成夹具替代C++/Qt/真实QA。
- 最终把关：以实际diff/status、新文件和适用执行证据交付不同家族复核及证据角色；模型/effort与独立性见 [MODEL_ROUTING](../../MODEL_ROUTING.md)、[AGENTS](../../../AGENTS.md)。
- 数据与声明：按 BASELINE_PARAMETERS、[方法草案EVD-002](../../evidence/EVD-002-method-draft.md)、[方法草案EVD-003](../../evidence/EVD-003-method-draft.md)关闭适用缺口；同一数据不兼作标定与验证，不放宽冻结门槛。
- 教学与试点：沿用既有“共同动力配置、只改假设CdA”的受控实验范围；具备工程/许可/发送授权后才开展适用试点，实际使用证据与科学精度分别记录。

## 4. 完整报告与历史取舍

[2026-10-16 完整推进报告](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md) 保留当时五类状态、十类问题归因、文档冲突明细、缺输入后的后备路线、建议优先级、技能沉淀及全部检查记录。其 `main@ed7cec4`、REQ-022/023未运行等描述按当时快照阅读，不能替代上面的当前源码交接。

该报告中的流程/经营建议仍供用户审阅，不因本轮精简而获得新批准。可复用方法见 [simulation-project-delivery skill](../../../.github/skills/simulation-project-delivery/SKILL.md)；本轮只整理入口，跳过需求/设计、实现、构建/测量及两道最终把关，不改变模型、依赖或冻结状态列。

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="项目推进总结与优化建议"></a>[项目推进总结与优化建议](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#项目推进总结与优化建议)
- <a id="1-判断先完成一个可信的实验闭环"></a>[1. 判断：先完成一个可信的实验闭环](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#1-判断先完成一个可信的实验闭环)
- <a id="2-当前进度五类结果分别记录"></a>[2. 当前进度：五类结果分别记录](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#2-当前进度五类结果分别记录)
- <a id="3-推进中遇到的问题"></a>[3. 推进中遇到的问题](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#3-推进中遇到的问题)
- <a id="文档冲突的具体处理范围"></a>[文档冲突的具体处理范围](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#文档冲突的具体处理范围)
- <a id="4-缺少输入时各条路线怎样继续"></a>[4. 缺少输入时，各条路线怎样继续](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#4-缺少输入时各条路线怎样继续)
- <a id="5-建议的下一阶段顺序"></a>[5. 建议的下一阶段顺序](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#5-建议的下一阶段顺序)
- <a id="6-已沉淀为可复用技能"></a>[6. 已沉淀为可复用技能](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#6-已沉淀为可复用技能)
- <a id="7-本次交付范围与检查记录"></a>[7. 本次交付范围与检查记录](../../archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#7-本次交付范围与检查记录)

</details>
