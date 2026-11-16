# 本轮 QA 记录

候选 9e66cdb7800cb3cb16fe9a4b5c013d28d5413b6d；Science EXCLUDED。独立复核另行记录。

| 项目 | 本轮实测 | 证据 |
|---|---|---|
| 配置 / 完整构建 / 全仓格式 | 三项 exit0 | configure/、build/、format/ |
| 注册与覆盖 | 379=372 fast+7 long，不交叠且全覆盖；无缺项、重名、跳过或失败 | coverage-registration.json、full-ctest.xml、summary.json |
| 原 long 门 | 7/7 PASS；原3600/7200不变 | registered-long.json、full-ctest/LastTest.log |
| 全量 CTest | 379/379，exit0，16503.52s | full-ctest/command.log、result.json |
| legacy 600s/1ms | 连续3次，逐次exit0且实时比≥1 | perf/legacy-* |
| extended 600s/1ms | 连续3次，逐次exit0且实时比≥1 | perf/extended-* |
| CSV与manifest | 每份600001行，0至600s，严格递增，完成/字节/哈希/固定选项全部一致 | summary.json、各run.csv.manifest.json |
| 冻结输入 | 95份SHA-256不变；汇总脚本exit0 | frozen-inputs.json、summary-command.json |
| 运行条件 | 电池区间与1次CPU限制20保留；六次性能采样均AC/100；实际温度频率不可用；后台负载未隔离 | environment.jsonl.gz、ctest-power-limit-events.json |
| 范围边界 | 仅当前macOS headless本机数值门；Qt/可选集/完整参考环境/分发未关闭，Task34仍[~] | REPORT.md、源计划 |
| 独立复核 | APPROVE / CLEAR，2 LOW已记录，无阻塞 | ../../reviews/issue29-full-perf/sidecar.json |
