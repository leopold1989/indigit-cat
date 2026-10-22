# 三份离线仿真数据（REQ-033）

设计与事前范围：[DES-028](../../docs/design/DES-028.md)。只用已核验 Python 3.12.6 标准库；CFD 有单独的可选后端，见 `runtime.json`。本目录不改默认 C++/Qt 构建。

## A：电驱与纵向

从 EPA 官方页下载固定 Generic IPM 150kW EDU 2023-04 ZIP，保存到本地忽略目录；URL、版本、SHA256 见设计。无需 MATLAB/Excel，不执行下载源码。例：

```powershell
& C:/Python312/python.exe -m tools.simulation_data powertrain --source external-cfd/req033-sources/epa-generic-ipm-150kw.zip --output external-cfd/req033/A-new
& C:/Python312/python.exe -m tools.simulation_data verify external-cfd/req033/A-new
& C:/Python312/python.exe -m unittest discover -s tools/simulation_data/tests -v
```

输出必须是不存在的新目录；失败保留诊断，绝不覆盖上轮结果。`COMPLETE` 只表示包计算/归档完成，不代表数值收敛、科学验证或应用接入。`verify` 核对清单、每文件字节/哈希、失败标记及禁止准入状态，不是物理验收。

EDU 的 EPA 派生功率地图已经包含传动影响，效率不是附加乘数。降低15%损失为显式 assumed 改装场景；同扭矩下速度不变、DC能耗下降是模型定义的结果，不是新电机实测或整车节能承诺。原始/派生第三方地图不提交Git。

## B：轮胎曲线与姿态

```powershell
& C:/Python312/python.exe -m tools.simulation_data ride --output external-cfd/req033/B-new
& C:/Python312/python.exe -m tools.simulation_data verify external-cfd/req033/B-new
```

1848个假设轮胎扫描点；基础/刚度阻尼变体各含平衡、加速、侧向激励、单侧凸起4个场景，每个保留三步长。轮胎曲线和七自由度垂向模型是两类离线实验，尚未组合为闭环转向/驱动后端。载荷、位移、速度和能量是真实数值积分输出，不是姿态动画。

## C：三维离线CFD

先按ENVIRONMENT的固定版本安装/核验可选环境；所有安装都是显式步骤，CLI不会自动安装。当前WSL发行版契约为Ubuntu-22.04，实际包版本固定在runtime.json。

```powershell
& C:/Python312/python.exe -m tools.simulation_data cfd-prepare --output external-cfd/req033/C-cases-new
& C:/Python312/python.exe -m tools.simulation_data cfd-run --cases external-cfd/req033/C-cases-new
& C:/Python312/python.exe -m tools.simulation_data cfd-collect --cases external-cfd/req033/C-cases-new --output external-cfd/req033/C-new
& C:/Python312/python.exe -m tools.simulation_data verify external-cfd/req033/C-new
```

先单例验证可给`cfd-run`附加`--case H1.2-V20-B5-h0.15-m1`。再次run只核验并跳过已有成功回执，失败case不能覆盖，须新建案例目录。每例单核、最长1800s、日志上限64MiB；超时/捕获的中断（含SIGTERM）终止该helper拥有的求解进程组；不保证SIGKILL、主机崩溃或Windows宿主硬杀清理。生成器不修改系统调度任务。

准备16个工况和2个附加网格层。`cfd-collect`在完整18例、哈希匹配、冻结ID对应的全部初始字典逐字节匹配、网格先检查、求解/场导出成功之前不能产生完整包。收敛、实测精度与应用准入仍单列；1000次迭代不是1000秒瞬态。默认无轮矩形车身、固定地面、固定roll/pitch，不能代表真实整车。

新格式完整wrench保留Z力及roll/pitch力矩，故不会为了适配现有平面消费者而删列或归零；主应用未接入。场文件/原始日志很大，只保留在本地忽略目录，提交生成器、哈希清单和小型摘要。

实际产物见 [results](results/README.md) 与 [EVD-016](../../docs/evidence/EVD-016.md)。三包已生成，但C的2%网格检查失败且残差未支持稳态收敛；完整代码复核中断。不得把包完整性或测试通过写成科学验收。

所有包都保留 `unvalidated`、`map_eligible=false`、独立实测缺失。源码/假设/数值改进不等于现实精度自我提升。无后台心跳、无限运行或自动准入。
