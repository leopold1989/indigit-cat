# 项目状态摘要

当前产品用于车辆工程教学和设计实验。工程师可以定义假设、展开对照、读取原生记录，并从离线报告查到原始数据。已完成的示例包括[减重与降低风阻的四工况研究](https://github.com/leopold1989/indigit-cat/issues/111)。可复现步骤见[研究工具](../tools/design_study/README.md#rd72)。

## 1. 五类状态分别记录

| 关注点 | 已有依据 | 仍不能据此断言 |
|---|---|---|
| 源码交付 | [研究 CLI](../tools/design_study/cli.py)、[原生记录读取](../tools/design_study/road_load.py)、[离线报告](../tools/design_study/road_load_report.py)，另有 [Three.js 工作台](THREE_WORKBENCH.md) 与 Qt 参考实现 | 不同入口的记录、算法和车辆身份可以互换 |
| 工程执行 | [版本化状态表](CURRENT_STATUS.md)分列 #380 的离线检查、#117 的原生记录和重放，以及之前各阶段的结果 | 所有平台、所有版本和全部产品构建均已通过 |
| 科学有效性 | 原创参数标记 `assumed`。实车对照已经[退出现行基线](BASELINE_PARAMETERS.md)，方法、授权身份和独立留出集仍有缺口 | 达到真实车型精度、CFD 预测有效或单工况全向量已收敛 |
| 交付条件 | Python 组件可选安装已在源码树外核对。[Mac 与 Linux 核心包](REFERENCE_ENVIRONMENT.md)各有单独回执。历史桌面包另见[许可清单](evidence/status-change-drafts/LICENSE-LEDGER-001.md) | 桌面安装包通过干净机验证或已经获准外发 |
| 教学与商业 | [教学试点范围](requirements/prd-revision-drafts/PRD-REV-002-teaching-pilot-delivery.md)与[经营提案](business/BUSINESS_PLAN.md)已有记录 | 已有机构试用、复购、收入或可用预算 |

## 2. 如何理解设计结果

[四工况研究](NEXT_STEPS.md)的原生读数与独立解析对照已交付。结论仅适用于记录中的假设和初始时刻。实车验证仍需独立证据。适用边界见[物理与气动状态](PHYSICS_AERO_STATUS.md)。

## 3. 下一步从哪里接手

- 当前工作按用户本次请求或明确分配的开放工单确认。协作与回执看[接手说明](AGENT_HANDOFF.md)，既有批次看[完成记录](NEXT_STEPS.md)。
- 查实现看[代码索引](CODE_INDEX.md)，查工具链看[构建环境](ENVIRONMENT.md)。
- 产品方向看[战略](STRATEGY.md)，外发与费用看[所有者事项](OWNER_ACTIONS.md)。[PRD](PRD.md)与[验收条件](ACCEPTANCE_CONDITIONS.md)保留冻结范围。

## 4. 完整报告与历史取舍

[2026-10-18 的 `50ceeb4` 快照](archive/2026-12-16/PROJECT_SUMMARY.md)保留七轮功能交接、当时的验收缺口和建议。更早的[完整推进报告](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md)保留当时的问题归因与备选方案。

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="项目推进总结与优化建议"></a>[项目推进总结与优化建议](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#项目推进总结与优化建议)
- <a id="1-判断先完成一个可信的实验闭环"></a>[1. 判断：先完成一个可信的实验闭环](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#1-判断先完成一个可信的实验闭环)
- <a id="2-当前进度五类结果分别记录"></a>[2. 当前进度：五类结果分别记录](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#2-当前进度五类结果分别记录)
- <a id="3-推进中遇到的问题"></a>[3. 推进中遇到的问题](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#3-推进中遇到的问题)
- <a id="文档冲突的具体处理范围"></a>[文档冲突的具体处理范围](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#文档冲突的具体处理范围)
- <a id="4-缺少输入时各条路线怎样继续"></a>[4. 缺少输入时，各条路线怎样继续](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#4-缺少输入时各条路线怎样继续)
- <a id="5-建议的下一阶段顺序"></a>[5. 建议的下一阶段顺序](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#5-建议的下一阶段顺序)
- <a id="6-已沉淀为可复用技能"></a>[6. 已沉淀为可复用技能](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#6-已沉淀为可复用技能)
- <a id="7-本次交付范围与检查记录"></a>[7. 本次交付范围与检查记录](archive/2026-10-18/original/docs/PROJECT_SUMMARY.md#7-本次交付范围与检查记录)

</details>
