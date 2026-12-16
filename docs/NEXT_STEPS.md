# 下一阶段任务计划（NEXT_STEPS）

本页记录 2026-12-16 的任务顺序。领取、进度变更和原始回执以 [RD72 总单 #111](https://github.com/leopold1989/indigit-cat/issues/111) 及其子单为准。总单只作索引，无须领取。工程证据集中在[当前状态](CURRENT_STATUS.md)。

## 还需要回答什么

在 60 和 100 km/h 下，减重 50 kg 和降低 CdA 0.03 m² 分别节省多少初始阻力功率？滚阻系数从 0.010 改为 0.012 时排序是否改变？哪些条件下补测滚阻系数最有用？

已有预览、原生记录读取和离线报告。**尚缺试点的原生读数和独立解析对照。** 在两者到位前，保留缺项，不用单测夹具的 36、72 km/h 结果回答上述问题。

## 工作顺序与责任

| 任务 | 当前交接 | 下一步 |
|---|---|---|
| [#112 预览](https://github.com/leopold1989/indigit-cat/issues/112)、[#113 取数](https://github.com/leopold1989/indigit-cat/issues/113)、[#115 报告](https://github.com/leopold1989/indigit-cat/issues/115)、[#116 集成](https://github.com/leopold1989/indigit-cat/issues/116) | 已交付。[固定提交 `37ce672`](https://github.com/leopold1989/indigit-cat/commit/37ce67238f7c6db9ee0a49b9c114e162375d5084) 保留各来源提交 | 从[研究指南](../tools/design_study/README.md#rd72)复现预览和只读查询。不要重新领取已关闭的子单 |
| [#114 独立解析对照](https://github.com/leopold1989/indigit-cat/issues/114) | Grok Build 负责，待交付 | 从总单定义独立推导，提交 `reference.csv`、`savings.csv`、反例和摘要。不得用解析值补写原生记录 |
| [#117 V0](https://github.com/leopold1989/indigit-cat/issues/117) | 构建执行者负责，待核验 | 先查可复用结果、完整求解器 SHA-256、构建收据、源码树、原始命令和重放账本。V0 不启动批次 |
| [#117 V1](https://github.com/leopold1989/indigit-cat/issues/117) | 已有集成提交，须满足 V0 及总单条件 | 已有完整证据则只读复用。需要新运行时，仅由同一执行者按预算运行和重放。部分旧证据不能安全续跑时保留缺口 |
| [#111 汇总](https://github.com/leopold1989/indigit-cat/issues/111) | 待核对四个工况 | 按案例 ID 核对原生值、解析值与单位，解释差异，记录缺项与补测建议。#114 未交付时单列“解析对照未做” |

只有收到所有者手动分工后才在子单领取。复用本人原评论，保留首次时间，按 [Agent 接手说明](AGENT_HANDOFF.md) 回填。RD72 不启用定时领取、自动轮询、在线模型实验或新 CI 流程。

## 运行前与交付前核对

1. **输入和版本**　使用总单唯一的 `pilot.json`。三条只读命令的 `study_identity` 须为 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。核对 12 个案例、48 个数据行、8 对单变量比较。文件字节摘要与研究身份分列。
2. **构建与预算**　[收据校验](../tools/design_study/build_receipt.py)包括 `CMakeLists.txt`。安装清单有改动，不能把旧二进制标为新提交的构建。核对已有调用和失败记录，运行最多 12 次，重放最多 12 次。不能通过删除账本、重建目录或重试整批重置预算。
3. **证据**　用 `inspect` 读当前索引，`road-load` 的 JSON 与 HTML 保存在研究目录外。每行核对候选与基准的 `case_id`、第 0 行读数、CSV 和 manifest 摘要。节省量按未舍入值比较。执行、记录完整性、数值重放、解析差异、科学验证分别报告。
4. **结论**　只比较本次初始阻力功率。无证据时用 `unknown` 和原因，量值缺失用 `null`。不得据此推算真实油耗、续航或量产车精度。

## 不在本批次内的工作

- [Three.js 工作台](THREE_WORKBENCH.md)和 [Qt 桌面](MODEL_STUDIO.md)保留各自入口。本批只交付离线 HTML，不安排界面改造、外流 CFD 或车型标定。
- [长期路线与试点](STRATEGY.md)、[外发条件](OWNER_ACTIONS.md)和[冻结验收](ACCEPTANCE_CONDITIONS.md)分别管理。合并源码不改变科学状态。
- [10 月任务与授权记录](archive/2026-12-16/NEXT_STEPS.md)完整保留动力、Qt、气动、模型路由和旧优先级。按记录日期追溯，不沿用为本轮排期。

<a id="2026-10-22req-031-离线-cfd--风洞资料包执行授权"></a>
[REQ-031 的历史授权段落](archive/2026-12-16/NEXT_STEPS.md#2026-10-22req-031-离线-cfd--风洞资料包执行授权)供原需求引用。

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

