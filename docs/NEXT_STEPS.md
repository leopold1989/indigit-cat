# 下一阶段任务计划（NEXT_STEPS）

本页记录 2026-12-16 的任务顺序。领取、进度变更和原始回执以 [RD72 总单 #111](https://github.com/leopold1989/indigit-cat/issues/111) 及其子单为准。总单只作索引，无须领取。工程证据集中在[当前状态](CURRENT_STATUS.md)。

## 还需要回答什么

在 60 和 100 km/h 下，减重 50 kg 和降低 CdA 0.03 m² 分别节省多少初始阻力功率？滚阻系数从 0.010 改为 0.012 时排序是否改变？哪些条件下补测滚阻系数最有用？

原生读数和独立解析对照均已交付，已按 12 个案例、8 项同工况差量和 4 组排序核对，见 [#117 原回执](https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956)与 [#114 原回执](https://github.com/leopold1989/indigit-cat/issues/114#issuecomment-7764672280)。[首页结果表](../README.md#从一个设计问题开始)列出四工况读数。60 km/h 时，滚阻系数 0.010 下为降风阻领先，0.012 下为减重领先。100 km/h 两点均为降风阻领先。

优先补测 60 km/h 的滚阻系数，须控住空气密度、质量、路面、胎况、风和坡度。两个滚阻值是 `assumed`，不是实测。补测建议不授权新增原生调用。

功率取原生 CSV 数据行 0，`P = -(rolling_x_N + aero_x_N) × speed_x_m_s`，以同工况基准减方案，单位 W。本组车体纵向与世界 X 同向。四组排序与独立解析一致，功率及节省量最大绝对差各为 `9.094947017729282e-13 W`。这里只回答初始阻力功率，不外推真实油耗、续航或整段节能。

## 工作顺序与责任

| 交接项 | 已有证据 | 接续边界 |
|---|---|---|
| 基础入口 | 已合入 `main` 的 `cc55f68575a76ee5ec44775e226d1b739ebb759b` 保留预览、取数、报告与安装修复 | [固定输入](../tools/qa/rd72/pilot.json)已入后续组合树，优先用源码路径，无须从 Issue 复制 |
| 解析与原生记录 | #114 已交付解析 CSV、推导和反例。#117 的 V0 构建核验、V1 单批运行和实际重放均已交付 | 原件只读。不以解析值补写原生，不把重放视作科学验收 |
| Python 组合树接收 | [#162 原回执](https://github.com/leopold1989/indigit-cat/issues/162#issuecomment-7779312514)对应[发布提交 `f190f12`](https://github.com/leopold1989/indigit-cat/commit/f190f128618520f2e52b97287a04d1bc5d6f060d)，Git 树 `77303e18b137593f75471880993a5b3f7f88a928`。Windows 离线 413/413，含 6 项安装测试，64 个可选组件文件一致 | 尚未合入 `main`，合并由所有者决定。本轮未执行该提交的原生构建和完整 CTest。新增原生运行与实际重放均为 0 |
| 仍待交付 | 接收方填写协议、实测材料适用性、对外输出路径审查、干净检出说明、Linux 接收 | 由协调会话按 [#111 最新分工](https://github.com/leopold1989/indigit-cat/issues/111)派发和验收 |

只有收到所有者手动分工后才在子单领取。复用本人原评论，保留首次时间，按 [Agent 接手说明](AGENT_HANDOFF.md) 回填。RD72 不启用定时领取、自动轮询、在线模型实验或新 CI 流程。

## 运行前与交付前核对

1. **输入和版本**　从源码根目录用 Python 3.12.6 依次执行 `python -B -m tools.design_study validate --input tools/qa/rd72/pilot.json`、同输入的 `plan`、`preview`，均应 exit 0。Windows 解释器路径和完整命令见[首页](../README.md#从一个设计问题开始)。研究身份须为 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。本试点为 12 例、4 工况、48 行、8 对，区别于默认 9 例示例。预览 `invocations_started=0`。文件字节 SHA-256 为 `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`，与规范研究身份分列。
2. **历史构建与已用预算**　#117 回执绑定其实际源码树、构建命令和二进制。[收据校验](../tools/design_study/build_receipt.py)包括 `CMakeLists.txt`。不能把旧二进制标为 #162 提交的构建。历史已用 12 次原生运行、12 次实际重放，共 24/24，余额 0。禁止重复调用、补跑、删除账本或另建目录重置预算。本批仅只读原件。
3. **证据和安装边界**　沿[研究指南](../tools/design_study/README.md#rd72)只读查询，输出保存在研究目录外。核对 `case_id`、数据行 0、CSV 与 manifest 摘要，按未舍入值比较。静态索引保持 `not_checked`，单张独立重放回执为 `reproduced`，两者分列。QA 工具与固定输入从源码使用。可选 `design_study` 安装只包含其明确清单，不包含 QA 工具、Python 解释器或旧构建原件，见[安装说明](../tools/design_study/README.md#install)。对外发送前审查本机路径和再分发权限。
4. **未验证项**　离线合成答卷只检验工具行为，不是模型分数。真实外部模型及评分、最终树跨家族独立复核、独立科学验证均为 NOT_RUN。参数来源与验证状态分列，科学状态保持 `unvalidated`。无证据用 `unknown` 和原因，量值缺失用 `null`。冻结门槛不变。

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

