# 任务入口与已完成的设计研究

新任务以本次用户要求或实际获派的开放工单为准。[RD72 总单 #111](https://github.com/leopold1989/indigit-cat/issues/111#issuecomment-7793662025) 在 [PR #380](https://github.com/leopold1989/indigit-cat/pull/380) 合入后结案。下文保留当时的结果、使用限制与研究建议，不产生新的工作指令。版本证据见[当前状态](CURRENT_STATUS.md)。

## 已回答的设计问题

在 60 和 100 km/h 下，减重 50 kg 和降低 CdA 0.03 m² 分别节省多少初始阻力功率？滚阻系数从 0.010 改为 0.012 时排序是否改变？哪些条件下补测滚阻系数最有用？

原生读数和独立解析对照均已交付，已按 12 个案例、8 项同工况差量和 4 组排序核对，见 [#117 原回执](https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956)与 [#114 原回执](https://github.com/leopold1989/indigit-cat/issues/114#issuecomment-7764672280)。[首页结果表](../README.md#从一个设计问题开始)列出四工况读数。60 km/h 时，滚阻系数 0.010 下为降风阻领先，0.012 下为减重领先。100 km/h 两点均为降风阻领先。

优先补测 60 km/h 的滚阻系数，须控住空气密度、质量、路面、胎况、风和坡度。两个滚阻值是 `assumed`，不是实测。补测建议不授权新增原生调用。

功率取原生 CSV 数据行 0，`P = -(rolling_x_N + aero_x_N) × speed_x_m_s`，以同工况基准减方案，单位 W。本组车体纵向与世界 X 同向。四组排序与独立解析一致，功率及节省量最大绝对差各为 `9.094947017729282e-13 W`。这里只回答初始阻力功率，不外推真实油耗、续航或整段节能。

## 完成记录与适用范围

| 交接项 | 已有证据 | 接续边界 |
|---|---|---|
| 基础入口 | 已合入 `main` 的 `cc55f68575a76ee5ec44775e226d1b739ebb759b` 保留预览、取数、报告与安装修复 | [固定输入](../tools/qa/rd72/pilot.json)已入后续组合树，优先用源码路径，无须从 Issue 复制 |
| 解析与原生记录 | #114 已交付解析 CSV、推导和反例。#117 的 V0 构建核验、V1 单批运行和实际重放均已交付 | 原件只读。不以解析值补写原生，不把重放视作科学验收 |
| Python 组合树接收 | [#162 原回执](https://github.com/leopold1989/indigit-cat/issues/162#issuecomment-7779312514)对应[发布提交 `f190f12`](https://github.com/leopold1989/indigit-cat/commit/f190f128618520f2e52b97287a04d1bc5d6f060d)，Git 树 `77303e18b137593f75471880993a5b3f7f88a928`。Windows 离线 413/413，含 6 项安装测试，64 个可选组件文件一致 | 已随 [PR #380](https://github.com/leopold1989/indigit-cat/pull/380) 合入 `main`，该行仅描述 #162 的检查。本轮未执行该提交的原生构建和完整 CTest。新增原生运行与实际重放均为 0 |
| 整批接收 | [最终回执](https://github.com/leopold1989/indigit-cat/issues/111#issuecomment-7793662025)保留实际验收范围和未解决项 | 不将关闭工单解释为通过科学验证或外发审批 |

原批次已结束。历史分工不延续为自动轮询、实验、CI 或派发授权。新任务参照 [Agent 接手说明](AGENT_HANDOFF.md)。

## 核对既有材料时

1. **输入和版本**　从源码根目录用 Python 3.12.6 依次执行 `python -B -m tools.design_study validate --input tools/qa/rd72/pilot.json`、同输入的 `plan`、`preview`，均应 exit 0。Windows 解释器路径和完整命令见[首页](../README.md#从一个设计问题开始)。研究身份须为 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。本试点为 12 例、4 工况、48 行、8 对，区别于默认 9 例示例。预览 `invocations_started=0`。文件字节 SHA-256 为 `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`，与规范研究身份分列。
2. **历史构建与已用预算**　#117 回执绑定其实际源码树、构建命令和二进制。[收据校验](../tools/design_study/build_receipt.py)包括 `CMakeLists.txt`。不能把旧二进制标为 #162 提交的构建。历史已用 12 次原生运行、12 次实际重放，共 24/24，余额 0。禁止重复调用、补跑、删除账本或另建目录重置预算。本批仅只读原件。
3. **证据和安装边界**　沿[研究指南](../tools/design_study/README.md#rd72)只读查询，输出保存在研究目录外。核对 `case_id`、数据行 0、CSV 与 manifest 摘要，按未舍入值比较。静态索引保持 `not_checked`，单张独立重放回执为 `reproduced`，两者分列。QA 工具与固定输入从源码使用。可选 `design_study` 安装只包含其明确清单，不包含 QA 工具、Python 解释器或旧构建原件，见[安装说明](../tools/design_study/README.md#install)。对外发送前审查本机路径和再分发权限。
4. **未验证项**　离线合成答卷只检验工具行为，不是模型分数。真实外部模型及评分、最终树跨家族独立复核、独立科学验证均为 NOT_RUN。参数来源与验证状态分列，科学状态保持 `unvalidated`。无证据用 `unknown` 和原因，量值缺失用 `null`。冻结门槛不变。

## 当时的范围边界

- [Three.js 工作台](THREE_WORKBENCH.md)和 [Qt 桌面](MODEL_STUDIO.md)保留各自入口。本批只交付离线 HTML，不安排界面改造、外流 CFD 或车型标定。
- [长期路线与试点](STRATEGY.md)、[外发条件](OWNER_ACTIONS.md)和[冻结验收](ACCEPTANCE_CONDITIONS.md)分别管理。合并源码不改变科学状态。
- [10 月任务与授权记录](archive/2026-12-16/NEXT_STEPS.md)完整保留动力、Qt、气动、模型路由和旧优先级。按记录日期追溯，不沿用为本轮排期。

<a id="2026-10-22req-031-离线-cfd--风洞资料包执行授权"></a>
[REQ-031 的历史授权段落](archive/2026-12-16/NEXT_STEPS.md#2026-10-22req-031-离线-cfd--风洞资料包执行授权)供原需求引用。

[2026-10-18 完整计划](archive/2026-10-18/original/docs/NEXT_STEPS.md)与[旧版章节索引](https://github.com/leopold1989/indigit-cat/blob/42774b30b04552b7c1a1acb70680ccbb3957e37f/docs/NEXT_STEPS.md)只用于追溯早期任务。
