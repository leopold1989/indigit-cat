# 本轮续跑入口

全部本轮长测已结束；没有待继续的长测进程。不要重启 run-long.sh 或 run-awake-coupled.sh。

旧成果已合入并推送远端 main c192e6ec07e956f601236f6691958c90b2a3360a；原主目录旧脏改动未动。新优化在 codex/issue-29-geometry-reuse，产品候选 30af133d36598204a535e615047005daf7a9c7d2，未合 main。

本轮结果：35 项非 long、36 次短前缀运行与22组对照通过；suspension.refinement exit0/6006.88s，追加持续唤醒 coupled_pitch exit0/5985.43s。原 coupled 睡眠干扰轮保持 Timeout/exit8/31657.28s。原7200门不变，科学验收EXCLUDED。collect_long.py 已成功生成 long-summary.json，冻结输入与 baseline 构建哈希未变，两轮同候选12份CSV逐字节相同。

当前阶段：整理并提交小体积证据和计划/账本；随后 fresh Grok high 独立会话复核固定提交。不得将两项工程测试通过推广为整个#29完成或科学验收。原始轨迹和构建只留本地，环境原件保留本地、无损gzip入库。
