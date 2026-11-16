# 本轮续跑入口

全部本轮长测已结束；没有待继续的长测进程。不要重启 run-long.sh 或 run-awake-coupled.sh。

旧成果已合入并推送远端 main c192e6ec07e956f601236f6691958c90b2a3360a；原主目录旧脏改动未动。新优化在 codex/issue-29-geometry-reuse，产品候选 30af133d36598204a535e615047005daf7a9c7d2，未合 main。

本轮结果：35 项非 long、36 次短前缀运行与22组对照通过；suspension.refinement exit0/6006.88s，追加持续唤醒 coupled_pitch exit0/5985.43s。原 coupled 睡眠干扰轮保持 Timeout/exit8/31657.28s。原7200门不变，科学验收EXCLUDED。collect_long.py 已成功生成 long-summary.json，冻结输入与 baseline 构建哈希未变，两轮同候选12份CSV逐字节相同。

当前阶段：本轮工程增量已完成，fresh Grok 独立复核 APPROVE/WATCH，无阻塞项；被审提交 1715849a4481109341a12ea82a810fbf5cf88c72，会话 01a1e2c6-6eaa-7441-94f3-5a7f10f45f73，回执见 .omo/reviews/issue29-geometry-reuse/。含复核回执的52413c3已推送独立分支；最后仅同步发布状态。不要重跑长测，不合 main，不宣称科学验收。#29其余未完成门仍单列。
