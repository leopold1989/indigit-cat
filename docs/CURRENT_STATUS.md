# 当前工程状态与接手边界

本页是接手索引，不代替各次验证的原始记录或冻结验收。先核对当前检出的 `git status`、HEAD、工作树和每项证据绑定的源码/二进制，不能把不同版本的测试结果拼成一次全套通过。

**合入基线（PR 目标 `main` 的父版本）：`0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296`。** 这是本次合并前核对的 `main` HEAD（此前记录的 `b72f0531bd0fc49d2c720eb348171d377a18e753` 已前移）。下面逐项注明实际验证版本，不能用此 SHA 替换测试日志的源码身份。

2026-11-13 的 Linux 只读复验绑定 [`a7e4f38fc10fd59f4a452eb6243bfe5c2274d1cd`](https://github.com/leopold1989/indigit-cat/commit/a7e4f38fc10fd59f4a452eb6243bfe5c2274d1cd)。原始记录在 [Cursor 云端运行](https://cursor.com/agents/bc-01ad1c40-bacf-56bd-809e-ec64e2ad38e6) 与 Drive 摘要 [`verify_a7e4f38_summary.md`](https://drive.google.com/file/d/1tBHSxu9RsUUnpLGJ4lRcCyxdKcKaQmHT/view)（目录 [2026-11-13 复验](https://drive.google.com/drive/folders/1jLX_j72pFdCT0kyPwpb5k-m_j9rDLhdZ)）。仓库内没有该次构建日志副本。

| 状态 | 结论与可追溯证据 |
|---|---|
| Linux 核心构建 | `a7e4f38`：Linux、4 CPU、g++ 13.3.0、CMake 3.28.3、Ninja、Release 构建 87 s，退出 0。该摘要未记录 Qt 桌面构建。证据：上述云端运行与 Drive 摘要。 |
| Linux CTest | 同一轮：379 = 372 `fast` + 7 `long`，未标签 0。`fast` 372/372，71 s。`long` 7/7 均有最终断言并通过：`suspension.refinement` 7133 s，`prototype_drive.coupled_pitch` 6241 s，`suspension.coupled_energy` 1079 s，`prototype_powertrain.integration_refinement` 921 s，`suspension.static_equilibrium` 689 s，`suspension.accel_brake` 106 s，`suspension.left_right` 101 s。本机命令见[本机构建指南](LOCAL_BUILD_GUIDE.md)。证据同上。 |
| Linux Workbench | 同一提交 `a7e4f38` 的 Python 3.12.6 重跑：[云端运行](https://cursor.com/agents/bc-858ece60-e04a-5871-9b5e-1b6b747332f4)、[摘要 `verify_a7e4f38_py3126_summary.md`](https://drive.google.com/file/d/10ANyjk3KGLbPkStVkP36LMYl1JwAc3k2/view)、[日志 `wb-check-py3126.log`](https://drive.google.com/file/d/14JLprxJNfZ1ucbQZlJ-F3wvFOeFPBwUH/view)（目录 [2026-11-13 复验](https://drive.google.com/drive/folders/1jLX_j72pFdCT0kyPwpb5k-m_j9rDLhdZ)）。官方 CPython 3.12.6，`python --version` 为 `Python 3.12.6`。`cd workbench && npm ci && npm run check` 退出 0。`tsc` 通过；Node 报告 478 项、471 通过、0 失败、7 跳过（约 24.8 s）；`check-reference.mjs` 20 项 OK。此前 8 项失败现已通过。7 项跳过为 Windows 原生夹具（缺少 pywin32、MinGW、`taskkill`、`rtk`）。15 个 `.mjs` QA 文件仍不计入 Node 计数。`npm ci` 打印 EBADENGINE（包要求 Node 24.20.0，运行环境为 22.23.4），未使本次失败。该次 `a7e4f38` 记录的默认解释器是 PATH 上的 `python`，且须为 3.12.6。其后 `workbench/tests/records.test.ts` 与 `workbench/server.mjs` 改为与 [Workbench 测试说明](../workbench/tests/README.md) 及 `check-reference.mjs` 相同：有 `WORKBENCH_PYTHON` 就用它，否则 Windows 用 `python`、其他平台用 `python3`。`server.mjs` 仍要求所选解释器报告 Python 3.12.6。2026-11-14 Linux 复跑：PATH 没有 `python`，`python3` 为官方 CPython 3.12.6（源码包 MD5 `c2f1dd5c8807ee50b778684b7958ee28`），Node v22.23.4；`npm run check` 退出 0。`tsc` 通过；Node 478 项、471 通过、0 失败、7 跳过（约 22.8 s）；`check-reference.mjs` 20 项 OK。EBADENGINE 仍出现（包要求 Node 24.20.0，运行环境为 22.23.4），未使本次失败。 |
| 格式 | `a7e4f38` 未重跑 `format-check`，状态为未验证。开放任务见 [#14](https://github.com/leopold1989/indigit-cat/issues/14)。证据：上述云端运行与 Drive 摘要未包含格式检查日志。 |
| 原型计划 / Task 16 | [源计划](../.omo/plans/automotive-prototype-design-20261023.md) 与[账本状态](../.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/status.json)：closed **21** / partial **15** / open **0**。Task 16 为 **partial**，单工况全向量收敛未证实，**0.1% 温度门未批准**，科学验收 **EXCLUDED**。[macOS 21/21](../.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/qa.md) 是定向回归子集，不是 Linux 379 项全量。 |
| 架构与模型路由 | 当前开发方向是独立的 [Three.js Workbench](THREE_WORKBENCH.md)；Qt/C++ 保留为原生参考和对照。各模式及科学边界见 [ARCHITECTURE](ARCHITECTURE.md)。[MODEL_ROUTING](MODEL_ROUTING.md) 记录 GLM 已退役。 |

2026-11-13 核心求解器工程状态见 [核心物理求解器工程报告](design/SOLVER_CORE_REPORT_2026-11-13.md)：自写降阶求解器存在，联合 DP54 已接入 prototype；单工况全向量收敛未建立。Task 16 仍为 partial，0.1% 温度门未批准，科学验收 **EXCLUDED**。以下历史记录不覆盖该报告绑定的源码与实测身份。

以下是有日期的历史交接，不能覆盖上表的验证身份。

2026-10-29 数值修复交接记录：原 13 项悬架检查与新增 1 项回归实际通过；静平衡、完整耦合及细化的原始执行退出 0。长测试、集成源码及二进制身份见本机 `car-data/repair-validation/20261029-0602/FINAL-RESULTS.md`；本地证据不随其他 clone 自动提供。这些结果只适用于所记录版本和条件，不能当成当前全仓结果或科学验收。

同次 GUI/CLI 实际为 6 PASS、4 FAIL、4 SKIP；窗口 100%/125% 的尺寸检查通过，150% 显示面积不足。原生白屏原因、完整真实交互和实体显示观察尚未验收。后续提交的测试记录需单独核验版本及运行条件，不能据提交记录宣称白屏已解决。

当时 CI 平台账单/额度阻塞，steps=[]，未执行测试；独立科学复核、实车 holdout 和 CFD 准入均未完成。不得降低冻结门槛或把软件回归当成科学准确性。历史失败、超时、回执和不同基线的旧结果须保留。

模型路由：用户于 2026-10-29 确认沿用既有 GPT/DeepSeek 分工并全面停用 GLM；唯一规则见 [MODEL_ROUTING](MODEL_ROUTING.md)。实验室 A 无替代，live A/B 停用。历史配置和旧回执仅供追溯，实际调用仍须另有适用授权及可用性证据。

原始计划和有日期的任务记录仍保留，阅读时区分当时事实、现行契约和待实现需求。业务和策略草案不因记录在此而获得批准。
