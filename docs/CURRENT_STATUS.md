# 当前工程状态与接手边界

本页是接手索引，不代替各次验证的原始记录或冻结验收。先核对当前检出的 `git status`、HEAD、工作树和每项证据绑定的源码/二进制，不能把不同版本的测试结果拼成一次全套通过。

**合入基线（PR 目标 `main` 的父版本）：`b72f0531bd0fc49d2c720eb348171d377a18e753`。** 这是状态更新前核对的 `main` HEAD；合并前由审阅者确认目标分支未前移。下面逐项注明实际验证版本，不能用此 SHA 替换测试日志的源码身份。

| 状态 | 结论与可追溯证据 |
|---|---|
| Linux 核心构建 | [Cursor 云端基线 `96c8416`](https://github.com/leopold1989/indigit-cat/commit/96c84161652534649ef85b016c28f609c616ba3b)：g++ 13.3 构建成功，未设置 `CMAKE_BUILD_TYPE`。该轮未构建 Qt 桌面。验证环境和结果见 [#23](https://github.com/leopold1989/indigit-cat/issues/23) 与 [#24](https://github.com/leopold1989/indigit-cat/issues/24)。 |
| Linux CTest | `96c8416` 为 372/379，剩余 7 项因长积分超时或被中止，没有最终断言。新版 Release 快测与夜间长测入口见[本机构建指南](LOCAL_BUILD_GUIDE.md)；当前候选的 Linux 耗时与逐项结果须按 [Linux CI](../.github/workflows/linux-verification.yml) 对应提交的日志核对。 |
| Linux Workbench | `96c8416` 的 TypeScript 编译通过；Node 测试 398/438，`npm run check` 失败，见 [#22](https://github.com/leopold1989/indigit-cat/issues/22)。新版检查入口及按平台/受控工件分开的 QA 见 [Workbench 测试说明](../workbench/tests/README.md)；候选 Linux 状态以对应 CI 日志为准。 |
| 格式 | 上述云端格式检查失败；已知失败及其原始范围见 [#14](https://github.com/leopold1989/indigit-cat/issues/14)，未记为修复。 |
| 原型计划 / Task 16 | [源计划](../.omo/plans/automotive-prototype-design-20261023.md) 与[账本状态](../.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/status.json)：closed **21** / partial **15** / open **0**。Task 16 为 **partial**，单工况全向量收敛未证实，**0.1% 温度门未批准**，科学验收 **EXCLUDED**。[macOS 21/21](../.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/qa.md) 是定向回归子集，不是 Linux 379 项全量。 |
| 架构与模型路由 | 当前开发方向是独立的 [Three.js Workbench](THREE_WORKBENCH.md)；Qt/C++ 保留为原生参考和对照。各模式及科学边界见 [ARCHITECTURE](ARCHITECTURE.md)。[MODEL_ROUTING](MODEL_ROUTING.md) 记录 GLM 已退役。 |

以下是有日期的历史交接，不能覆盖上表的验证身份。

2026-10-29 数值修复交接记录：原 13 项悬架检查与新增 1 项回归实际通过；静平衡、完整耦合及细化的原始执行退出 0。长测试、集成源码及二进制身份见本机 `car-data/repair-validation/20261029-0602/FINAL-RESULTS.md`；本地证据不随其他 clone 自动提供。这些结果只适用于所记录版本和条件，不能当成当前全仓结果或科学验收。

同次 GUI/CLI 实际为 6 PASS、4 FAIL、4 SKIP；窗口 100%/125% 的尺寸检查通过，150% 显示面积不足。原生白屏原因、完整真实交互和实体显示观察尚未验收。后续提交的测试记录需单独核验版本及运行条件，不能据提交记录宣称白屏已解决。

当时 CI 平台账单/额度阻塞，steps=[]，未执行测试；独立科学复核、实车 holdout 和 CFD 准入均未完成。不得降低冻结门槛或把软件回归当成科学准确性。历史失败、超时、回执和不同基线的旧结果须保留。

模型路由：用户于 2026-10-29 确认沿用既有 GPT/DeepSeek 分工并全面停用 GLM；唯一规则见 [MODEL_ROUTING](MODEL_ROUTING.md)。实验室 A 无替代，live A/B 停用。历史配置和旧回执仅供追溯，实际调用仍须另有适用授权及可用性证据。

原始计划和有日期的任务记录仍保留，阅读时区分当时事实、现行契约和待实现需求。业务和策略草案不因记录在此而获得批准。
