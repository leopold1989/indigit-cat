# 当前工程状态与接手边界

**2026-12-17 更新。** 按实际任务和[当前检出](AGENT_HANDOFF.md)核对版本。下列结果各自绑定原始提交、输入和执行条件，不能跨版本沿用。

## RD72 设计研究

[PR #380](https://github.com/leopold1989/indigit-cat/pull/380) 已合入 [main · 42774b30](https://github.com/leopold1989/indigit-cat/commit/42774b30b04552b7c1a1acb70680ccbb3957e37f)。[批次回执](https://github.com/leopold1989/indigit-cat/issues/111#issuecomment-7793662025)记录了 261 个已完成子单和 3 个不采用的提案。原工单不再派发。

- [原生记录](https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956)与[独立解析对照](https://github.com/leopold1989/indigit-cat/issues/114#issuecomment-7764672280)已交付。12 次运行和 12 次重放共使用 24/24 次预算。历史索引中的 `not_checked` 与独立回执的 `reproduced` 分开记录。保留原件，禁止重跑。
- [代码版本 0e869d5a](https://github.com/leopold1989/indigit-cat/commit/0e869d5af3676802e78dc37af92ec5ebc9f2f2a1) 的 Windows 离线测试 1,139 项通过，4 项条件跳过，0 失败。此后只加入 [EVD-039](evidence/EVD-039.md)，54 项复测通过。最终合并树与候选一致。该轮没有运行正式产品构建、Qt 或 CTest。
- [#346](https://github.com/leopold1989/indigit-cat/issues/346)、[#378](https://github.com/leopold1989/indigit-cat/issues/378) 的合成输出短写风险仅完成调查。科学状态仍为 `unvalidated`。需要核对结果时查阅[适用范围与读数](NEXT_STEPS.md)。

### 2026-12-16 首轮工程记录

实现从 [`40b2c77`](https://github.com/leopold1989/indigit-cat/commit/40b2c7790c520db00cfb2cf53e60890162e591cd) 出发。[集成提交 `37ce67238f7c6db9ee0a49b9c114e162375d5084`](https://github.com/leopold1989/indigit-cat/commit/37ce67238f7c6db9ee0a49b9c114e162375d5084) 是下表早期验证的源码身份。后续文档提交、分支名和合并提交都不能替代该身份。

| 检查项 | 结果与证据 | 适用范围 |
|---|---|---|
| 输入和预览 | [#112](https://github.com/leopold1989/indigit-cat/issues/112#issuecomment-7762002597) · `validate`、`plan`、`preview` 均退出 0 | 12 例、48 行、8 对单变量对照。预留运行与重放各 12 次，预览实际启动 0 次 |
| 原生记录读取 | [#113](https://github.com/leopold1989/indigit-cat/issues/113#issuecomment-7762003496) · 首行阻力、符号、功率及同工况差量 | 用合成记录覆盖缺失、错号、哈希变化和排序。分支上两项安装失败保留原记录，修复随 #116 集成 |
| 离线 HTML | [#115](https://github.com/leopold1989/indigit-cat/issues/115#issuecomment-7762980135) · 合成样例的 4 行、12 个来源、窄屏与桌面布局 | Vessel 检查 320、360、752、880、1280 px，打印仅验证样式模拟，未实测打印分页 |
| CLI 与可选安装 | [#116 完整回执](https://github.com/leopold1989/indigit-cat/issues/116#issuecomment-7763185530) · Windows，Python 3.12.6、CMake 3.31.6、MinGW 13.1.0、Ninja | 设计研究 220 项测试通过，0 跳过。63 个安装文件与源码逐字节一致，源码树外 JSON 与 HTML 一致。计数仅含 `tests/design_study` |
| 全仓格式（项目版本） | [Windows x64 工具与复现步骤](ENVIRONMENT.md#format-windows) · 2026-12-16 在固定提交 `37ce672` 使用 clang-format 18.1.3，`format-check` 退出 0 | 只读检查。未改动 C++ 源文件，未据此推断数值正确性 |
| 全仓格式（另一版本） | [#116 初次记录](https://github.com/leopold1989/indigit-cat/issues/116#issuecomment-7763185530) · clang-format 23.1.3，`format-check` 退出 1 | 与原 C++ 基线逐项相同的 22 处诊断。`src/desktop.cpp` 16、`src/wheel_contact.cpp` 4、`src/manifest.cpp` 1、`tests/tire_tests.cpp` 1 |
| 试点运行和重放 | [#117](https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956) 在此早期快照中为 0 次运行和 0 次重放 | 后续已完成，见本节顶部。旧快照不代表可用预算 |
| 独立解析对照 | [#114](https://github.com/leopold1989/indigit-cat/issues/114#issuecomment-7764672280) 在此早期快照中尚无差异结论 | 后续已完成，解析计算与代码复核分别记录 |
| 科学验收 | `unvalidated`，本轮科学验收 `EXCLUDED` | 参数为 `assumed`。未作实车校准、独立留出验证或科研发布审批 |

## 其他已合入的能力与限制

- **交互与造型**　[PR #110](https://github.com/leopold1989/indigit-cat/pull/110) 把已有造型与教学运动接到 [Workbench 的 `/studio`](THREE_WORKBENCH.md#studio)。机盖和 I4 的显示变换不修改闭合工程网格。PR 中的姿态耗时、整车冷导出和渲染帧间隔是不同测量。
- **车辆身份**　[PR #108](https://github.com/leopold1989/indigit-cat/pull/108) 于 2026-12-02 退役 US 2024 BMW 330i Sedan RWD 与 Tesla Model 3 RWD 两套实车基线。[参数文件与原始资料](BASELINE_PARAMETERS.md)保留作历史来源。G-LONG 仍受授权身份和独立留出数据限制。
- **联合求解**　[#39](https://github.com/leopold1989/indigit-cat/issues/39) 和 [#40](https://github.com/leopold1989/indigit-cat/issues/40) 的 prototype CLI 与工程检查已合入。[#27 诊断](https://github.com/leopold1989/indigit-cat/issues/27#issuecomment-6880698871)和 [#41 回执](https://github.com/leopold1989/indigit-cat/issues/41)未建立单工况全向量收敛。关闭调查不解除 Task 16 的限制，0.1% 温度门未批准。
- **对照算例**　[后轴单变量输入探针](../examples/engineering/prototype-rear-suspension-ab/README.md)记录输入被拒的边界，[离线灵敏度算例](../examples/engineering/sensitivity-robustness/README.md)展示排名不确定性。这些结果不能代替 RD72 的原始 CSV。

## 历史工程证据

[替代参考环境与执行记录](REFERENCE_ENVIRONMENT.md)列出 [Mac `189e17a`](https://github.com/leopold1989/indigit-cat/issues/29#issuecomment-7232941459) 和 [WSL `14957c6`](https://github.com/leopold1989/indigit-cat/issues/29#issuecomment-7318628264) 的无 Qt 核心包核验。WSL 的 390 项快测与 7 项长测全部通过。两份记录均未验证独立干净目标机。下面的 11 月 Linux 复验使用更早的检出。

以下结果只适用于各自记录的源码和机器。历史汇总使用过的 `0f823a2` 是当时合入前的主线提交。此处保留原始运行链接和失败记录。

2026-11-13 的 Linux 只读复验绑定 [`a7e4f38fc10fd59f4a452eb6243bfe5c2274d1cd`](https://github.com/leopold1989/indigit-cat/commit/a7e4f38fc10fd59f4a452eb6243bfe5c2274d1cd)。原始记录在 [Cursor 云端运行](https://cursor.com/agents/bc-01ad1c40-bacf-56bd-809e-ec64e2ad38e6) 与 Drive 摘要 [`verify_a7e4f38_summary.md`](https://drive.google.com/file/d/1tBHSxu9RsUUnpLGJ4lRcCyxdKcKaQmHT/view)（目录 [2026-11-13 复验](https://drive.google.com/drive/folders/1jLX_j72pFdCT0kyPwpb5k-m_j9rDLhdZ)）。仓库内没有该次构建日志副本。

| 状态 | 结论与可追溯证据 |
|---|---|
| Linux 核心构建 | `a7e4f38`：Linux、4 CPU、g++ 13.3.0、CMake 3.28.3、Ninja、Release 构建 87 s，退出 0。该摘要未记录 Qt 桌面构建。证据：上述云端运行与 Drive 摘要。 |
| Linux CTest | 同一轮：379 = 372 `fast` + 7 `long`，未标签 0。`fast` 372/372，71 s。`long` 7/7 均有最终断言并通过：`suspension.refinement` 7133 s，`prototype_drive.coupled_pitch` 6241 s，`suspension.coupled_energy` 1079 s，`prototype_powertrain.integration_refinement` 921 s，`suspension.static_equilibrium` 689 s，`suspension.accel_brake` 106 s，`suspension.left_right` 101 s。本机命令见[本机构建指南](LOCAL_BUILD_GUIDE.md)。证据同上。 |
| Linux Workbench | 同一提交 `a7e4f38` 的 Python 3.12.6 重跑：[云端运行](https://cursor.com/agents/bc-858ece60-e04a-5871-9b5e-1b6b747332f4)、[摘要 `verify_a7e4f38_py3126_summary.md`](https://drive.google.com/file/d/10ANyjk3KGLbPkStVkP36LMYl1JwAc3k2/view)、[日志 `wb-check-py3126.log`](https://drive.google.com/file/d/14JLprxJNfZ1ucbQZlJ-F3wvFOeFPBwUH/view)（目录 [2026-11-13 复验](https://drive.google.com/drive/folders/1jLX_j72pFdCT0kyPwpb5k-m_j9rDLhdZ)）。官方 CPython 3.12.6，`python --version` 为 `Python 3.12.6`。`cd workbench && npm ci && npm run check` 退出 0。`tsc` 通过；Node 报告 478 项、471 通过、0 失败、7 跳过（约 24.8 s）；`check-reference.mjs` 20 项 OK。此前 8 项失败现已通过。7 项跳过为 Windows 原生夹具（缺少 pywin32、MinGW、`taskkill`、`rtk`）。15 个 `.mjs` QA 文件仍不计入 Node 计数。`npm ci` 打印 EBADENGINE（包要求 Node 24.20.0，运行环境为 22.23.4），未使本次失败。该次 `a7e4f38` 记录的默认解释器是 PATH 上的 `python`，且须为 3.12.6。其后 `workbench/tests/records.test.ts` 与 `workbench/server.mjs` 改为与 [Workbench 测试说明](../workbench/tests/README.md) 及 `check-reference.mjs` 相同：有 `WORKBENCH_PYTHON` 就用它，否则 Windows 用 `python`、其他平台用 `python3`。`server.mjs` 仍要求所选解释器报告 Python 3.12.6。2026-11-14 Linux 复跑：PATH 没有 `python`，`python3` 为官方 CPython 3.12.6（源码包 MD5 `c2f1dd5c8807ee50b778684b7958ee28`），Node v22.23.4；`npm run check` 退出 0。`tsc` 通过；Node 478 项、471 通过、0 失败、7 跳过（约 22.8 s）；`check-reference.mjs` 20 项 OK。EBADENGINE 仍出现（包要求 Node 24.20.0，运行环境为 22.23.4），未使本次失败。 |
| 格式 | `a7e4f38` 未重跑 `format-check`，状态为未验证。当时关联的 [#14](https://github.com/leopold1989/indigit-cat/issues/14) 已关闭。证据：上述云端运行与 Drive 摘要未包含格式检查日志。 |
| 原型计划 / Task 16 | [源计划](../.omo/archive-2026-12-17/automotive-prototype-design-20261023.md) 与[账本状态](../.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/status.json)：closed **21** / partial **15** / open **0**。Task 16 为 **partial**，单工况全向量收敛未证实，**0.1% 温度门未批准**，科学验收 **EXCLUDED**。[macOS 21/21](../.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/qa.md) 是定向回归子集，不是 Linux 379 项全量。 |
| 当时的工作台定位 | 当时的交互开发面向 [Three.js Workbench](THREE_WORKBENCH.md)，Qt 桌面作参考。原生求解器也为当前设计研究提供记录。各入口边界见 [ARCHITECTURE](ARCHITECTURE.md)。 |

2026-11-13 核心求解器工程状态见 [核心物理求解器工程报告](design/SOLVER_CORE_REPORT_2026-11-13.md)：自写降阶求解器存在，联合 DP54 已接入 prototype；单工况全向量收敛未建立。Task 16 仍为 partial，0.1% 温度门未批准，科学验收 **EXCLUDED**。以下历史记录不覆盖该报告绑定的源码与实测身份。

### 2026 年 10 月的运行与部署记录

2026-10-29 数值修复交接记录：原 13 项悬架检查与新增 1 项回归实际通过；静平衡、完整耦合及细化的原始执行退出 0。长测试、集成源码及二进制身份见本机 `car-data/repair-validation/20261029-0602/FINAL-RESULTS.md`；本地证据不随其他 clone 自动提供。这些结果只适用于所记录版本和条件，不能当成当前全仓结果或科学验收。

同次 GUI/CLI 实际为 6 PASS、4 FAIL、4 SKIP；窗口 100%/125% 的尺寸检查通过，150% 显示面积不足。原生白屏原因、完整真实交互和实体显示观察尚未验收。后续提交的测试记录需单独核验版本及运行条件，不能据提交记录宣称白屏已解决。

当时 CI 平台账单/额度阻塞，steps=[]，未执行测试；独立科学复核、实车 holdout 和 CFD 准入均未完成。不得降低冻结门槛或把软件回归当成科学准确性。历史失败、超时、回执和不同基线的旧结果须保留。

[运行边界](MODEL_ROUTING.md)列出既有停用范围。实验室 A 无替代，live A/B 停用。历史配置和旧回执仅供追溯，实际调用仍须另有适用授权及可用性证据。

原始计划和有日期的任务记录仍保留，阅读时区分当时事实、现行契约和待实现需求。业务和策略草案不因记录在此而获得批准。


[REQ-029 实验室](requirements/REQ-029.md) 的旧宿主增量限于 [REV-041](reviews/REV-041.md) 所述范围。历史七轮代码与软件测试见 [EVD-008](evidence/EVD-008.md)、[EVD-009](evidence/EVD-009.md) 和 [REV-020](reviews/REV-020.md)。真实参照缺口、方法和误差提案见 [EVD-014](evidence/EVD-014.md) 与 [DES-023](design/DES-023.md)。历史提案未改变[冻结验收条件](ACCEPTANCE_CONDITIONS.md)。
