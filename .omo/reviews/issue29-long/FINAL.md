# #29 本轮七项 long 验证与独立复核

本轮已执行完毕：**5 项通过、2 项超时；CTest 退出码 8；测试门 FAILED；科学验收 EXCLUDED。**

源码为 `e31c22d8b5375b0972279c73999f667b195ee36f`，macOS Release / 无 Qt。UTC 2026-11-15 04:00:36 开始，08:48:32 收尾，CTest 总耗时 17275.18 秒。没有使用历史结果，没有重启或自动重试。

| 测试 | 本轮状态 | 秒 |
|---|---|---:|
| prototype_powertrain.integration_refinement | PASSED | 1066.470 |
| prototype_drive.coupled_pitch | TIMEOUT | 7200.020 |
| suspension.static_equilibrium | PASSED | 643.761 |
| suspension.accel_brake | PASSED | 127.998 |
| suspension.left_right | PASSED | 118.471 |
| suspension.coupled_energy | PASSED | 918.391 |
| suspension.refinement | TIMEOUT | 7200.020 |

## 独立复核

Grok 新会话 `01a1de67-e285-70b1-8b8f-5500050663a6`，实际运行模型 `ccs-xai/grok-4.7` / high，fork_context=false。证据准确性 **APPROVE / HIGH**，并明确测试门仍为 FAILED、#29 不可关闭。复核全文见 [grok-review.md](grok-review.md)，绑定回执见 [grok-sidecar.json](grok-sidecar.json)，实际模型和会话元数据见 [session-receipt.json](session-receipt.json)。

本轮原件和清单在 [RESULTS.md](../../evidence/issue29-long-20261115T040035Z/RESULTS.md)、[long.log](../../evidence/issue29-long-20261115T040035Z/long.log)、[long.xml](../../evidence/issue29-long-20261115T040035Z/long.xml)、[退出码](../../evidence/issue29-long-20261115T040035Z/ctest-exit-code.txt)。被复核的 18 份文件哈希保持不变；`results.json` 中 review=PENDING 是复核前快照，最终复核状态以本索引、sidecar 和 [ledger.json](ledger.json) 为准。

## 限制与下一缺口

- 两项在原 7200 秒上限被 CTest 判为超时，未完成组合不能算通过。当前证据不足以确定慢运行根因，也不能将超时等同于物理断言失败。
- 原始日志两条 `/bin/ps: Operation not permitted` 保留。辅助 ps 检查和只读进度监看 IndexError 只有执行会话记录，不属于复核者已独立核验的原始证据包。
- 逐个子进程的数字 wait 状态没有单独捕获；记录的是 CTest 逐项状态和实际总退出码 8。外层会话也返回同一调用传播的 8，并非第二次独立测量。
- `failure_xml` 是解析后序列化的 XML，空元素前空格由序列化产生，不是逐字引文；失败状态仍为 Timeout。
- 下一本机缺口是诊断这两项超时，区分运行环境影响与测试耗时，保留门槛并在明确原因后另立新一轮复跑。此任务没有修代码、放宽容差或延长超时。
- #29 的 Qt、Linux、性能和打包验证不由本轮覆盖。未合并、未推送；原始大轨迹仅在本地构建目录，约 78.4 MB；本次成果是本地证据与复核记录。
