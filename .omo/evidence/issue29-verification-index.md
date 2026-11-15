# Issue 29 本地验证与诊断证据索引

2026-11-15，实测源码 e31c22d8b5375b0972279c73999f667b195ee36f。此提交只归档已经完成、独立复核过的本轮证据，不改变测量结果。目录中“未提交/未合并”是当时快照；本索引记录用户随后授权提交并合并。小体积证据入库，大体积 Task13 原始轨迹只留本机，哈希见 trajectory-manifest.json。

- [全仓格式复核](../reviews/issue29-full-format/grok-gate-review.md)：e31c22d，格式 231 文件，fast 372/372；历史绑定，不推广至新代码。
- [七项 long 最终回执](../reviews/issue29-long/FINAL.md)：5 通过、2 超时，CTest exit8，未用历史结果替代。
- [两项超时诊断](issue29-timeout-diagnosis-20261115/REPORT.md)：22 个有界前缀、2 个独立采样、沙箱对照和 I/O 对照；原 7200 秒门不变。
- [Grok 独立诊断复核及修订复核](../reviews/issue29-timeout-diagnosis/FINAL.md)：APPROVE 只覆盖诊断证据准确性。

#29 保持未完成：coupled_pitch / suspension.refinement 超时尚未修复，测试门 FAILED。科学验收 EXCLUDED。后续存储复用实验必须在独立分支，先数值等价与性能对照，再原门重跑。

本归档提交无源码、容差、测试注册或 Actions 修改；复用既有独立复核，跳过需求/设计/实现环节。

归档校验：原日志/补丁/复核原文带空白，git diff --check 对这些原件退出2；为保留已复核哈希未重新格式化。此结果不代表 C++ format-check，亦不宣称该归档检查通过。
