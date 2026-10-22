# REQ-033 实际计算产物（2026-10-22）

科学状态均为 **unvalidated / 未经独立复核**；不是实测数据，不可直接准入主应用。完整事实见 [EVD-016](../../../docs/evidence/EVD-016.md)。

| 目录 | Git 内的内容 | 完整包位置（相对执行工作树） |
|---|---|---|
| A-powertrain | 配置、来源、生成代码哈希、数值摘要与完整本地包清单；不含第三方完整地图和派生时序 | `external-cfd/req033/A-powertrain-final` |
| B-tires-ride | 完整原创 assumed 数据包：1848轮胎点、14424行三步长姿态时序，以及全部元数据/清单 | `external-cfd/req033/B-tires-ride-final` |
| C-aerodynamics | 18例六分量气动表、配置、来源、收敛诊断、代码哈希与完整本地包清单；不含大型原始网格/场 | `external-cfd/req033/C-aerodynamics-final` |

完整执行工作树为 `C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat`。A/B已分别重新生成并重复，清单逐字节相同；C共16个工况加2个附加网格层、966780个单元记录、18000行载荷记录，完整包约530MB，只留本地。B是原创假设计算；A的原始/完整派生数据不因非盈利用途自动获得再分发许可。

A/C 的 `full-package-manifest.json` 和 `.sha256` 是**本地完整包的索引**，不是这些Git摘要目录的COMPLETE证书；因此它们不能作为完整包传给verify。B的全部文件在库内，可执行：

```powershell
& C:/Python312/python.exe -m tools.simulation_data verify tools/simulation_data/results/B-tires-ride
```

全部完整包的重算步骤见 [工具说明](../README.md)。不要修改这些快照；新实验应写新目录。生成文件关闭Git换行转换，以保留哈希。

CFD三级网格15132/51912/121056单元的末两级系数归一化差最大7.07%，**未通过2%网格检查**；且部分末步残差较大，1000次迭代不代表稳态收敛。原始不达标结果全部保留，没有换用旧结果或调低门槛。它们可用于研究后续网格与模型改进，不能当作真实整车精度证据。

本次helper取消处理已测试SIGTERM；不保证SIGKILL、主机崩溃或Windows宿主被硬杀时清理。所有CFD计算发生在取消补修前，旧回执没有helper_sha256字段，不补写历史身份；详见EVD-016。
