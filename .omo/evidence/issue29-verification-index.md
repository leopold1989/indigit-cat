# Issue 29 本地验证与诊断证据索引

2026-11-15，实测源码 e31c22d8b5375b0972279c73999f667b195ee36f。此提交只归档已经完成、独立复核过的本轮证据，不改变测量结果。目录中“未提交/未合并”是当时快照；本索引记录用户随后授权提交并合并。小体积证据入库，大体积 Task13 原始轨迹只留本机，哈希见 trajectory-manifest.json。

- [全仓格式复核](../reviews/issue29-full-format/grok-gate-review.md)：e31c22d，格式 231 文件，fast 372/372；历史绑定，不推广至新代码。
- [七项 long 最终回执](../reviews/issue29-long/FINAL.md)：5 通过、2 超时，CTest exit8，未用历史结果替代。
- [两项超时诊断](issue29-timeout-diagnosis-20261115/REPORT.md)：22 个有界前缀、2 个独立采样、沙箱对照和 I/O 对照；原 7200 秒门不变。
- [Grok 独立诊断复核及修订复核](../reviews/issue29-timeout-diagnosis/FINAL.md)：APPROVE 只覆盖诊断证据准确性。

该历史 e31c22d 记录中，#29 未完成：coupled_pitch / suspension.refinement 超时，测试门 FAILED。科学验收 EXCLUDED。后续存储复用实验必须在独立分支，先数值等价与性能对照，再原门重跑。

本归档提交无源码、容差、测试注册或 Actions 修改；复用既有独立复核，跳过需求/设计/实现环节。

归档校验：原日志/补丁/复核原文带空白，git diff --check 对这些原件退出2；为保留已复核哈希未重新格式化。此结果不代表 C++ format-check，亦不宣称该归档检查通过。

## 2026-11-15 本机优化候选（UTC 2026-11-16 收尾）

独立分支 codex/issue-29-geometry-reuse，产品候选 30af133d36598204a535e615047005daf7a9c7d2；未合入 main。[本轮报告](issue29-geometry-reuse-20261115/REPORT.md) 与 long-summary.json 记录当前候选：35项非long通过，22组限定短前缀对照相同；持续唤醒 coupled_pitch 5985.43s/exit0、suspension.refinement 6006.88s/exit0，原7200门不变。原coupled合盖睡眠轮Timeout/exit8保留；同候选完整12份CSV逐字节一致。[Grok独立复核](../reviews/issue29-geometry-reuse/REVIEW.md) APPROVE/WATCH，无阻塞项；LOW临时对象生命周期观察保留。

#29仍未关闭：本轮不替代当前候选全仓/七项long、600s/1ms至少三次性能、完整参考环境/Qt与打包部署验证。科学验收EXCLUDED。

## 2026-11-16 当前候选全量与正式性能

候选 9e66cdb7800cb3cb16fe9a4b5c013d28d5413b6d，本轮全量 CTest 379/379（372 fast+7 long）、exit0；完整构建及全仓格式exit0。legacy/extended 各连续三次600s/1ms的本机数值门均通过，95份冻结输入不变。详见[本轮报告](issue29-full-perf-20261116/REPORT.md)、summary.json和原始退出码。CTest的电池区间、一次CPU限制下降及后台负载保留，性能六次采样均AC/100。[新会话Grok复核](../reviews/issue29-full-perf/REVIEW.md)APPROVE/CLEAR，无阻塞项；两条LOW处置和运行时/自述型号差异见sidecar与model-receipt。不合入main。Task34仍[~]，Qt、Linux参考环境和分发缺口未关闭，科学验收EXCLUDED。
