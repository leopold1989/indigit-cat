# 可执行验收条件（ACCEPTANCE_CONDITIONS）

本文件把 `docs/PRD.md` §6.1（性能）与 §7.1（科学验证）中可执行的部分冻结为具体的测量方法与门槛。
每条标注状态：**已冻结并已测**、**已冻结待测**、**阻塞（需外部输入）**。
冻结后修改门槛必须修订本文件并说明原因（PRD §7.1 末段要求）。

## 1. 参考机（frozen）

- 指纹文件：`docs/reference-machine.json`，由 `tools/perf/capture-reference-machine.ps1` 生成
  （不含序列号、用户名、路径）。
- 当前参考机：AMD Ryzen 7 5800X（8 核 / 16 线程），64 GB 内存，NVIDIA GeForce RTX 3060 Ti。
- **已知注意**：系统同时存在虚拟显示适配器 `OrayIddDriver Device`。渲染测量前需确认主显示所在
  适配器；未确认前，性能结果只代表"当前桌面会话"，不代表独立显卡渲染。该项为待办。
- 任何硬件、驱动、电源计划或显示分辨率变更都需要重新采集指纹并重建基线。

## 2. 渲染帧预算（PRD §6.1 第一条）

| 项 | 冻结内容 |
|---|---|
| 分辨率 | 1920×1080（抓屏核验为 1920×1080） |
| 计时 | 每帧 `Render()` 的 CPU 墙钟时间，`steady_clock` |
| 样本 | 600 帧；**前 10 帧作为预热丢弃**；其余计算统计量 |
| 统计 | P50、P95、最大值；P95 按 `sorted[floor(0.95·n)]` |
| 重复 | 同机连续 3 次运行，**每次都必须满足门槛** |
| 门槛 | P95 ≤ 16.7 ms |
| 脚本 | `tools/perf/analyze-frames.ps1 -Csv <files>`；测量程序 `tools/verify/vtk` 的 `vtkqt_snapshot_bench` |

**实测（2026-10-11，参考机，VTK 快照基准，1920×1080）**：

| 运行 | P50 (ms) | P95 (ms) | 最大 (ms) | 门槛 |
|---|---|---|---|---|
| run1 | 6.817 | 8.603 | 13.036 | 通过 |
| run2 | 6.795 | 7.541 | 12.255 | 通过 |
| run3 | 6.780 | 8.100 | 12.880 | 通过 |

**实测（2026-10-12，参考机，应用场景，窗口 1920×1080）**：

| 运行 | P50 (ms) | P95 (ms) | 最大 (ms) | 门槛 |
|---|---|---|---|---|
| run1 | 1.678 | 12.173 | 20.107 | 通过（见下方说明） |
| run2 | 2.079 | 2.306 | 2.973 | 通过 |
| run3 | 1.656 | 1.874 | 2.349 | 通过 |
| run4 | 1.656 | 1.868 | 2.466 | 通过 |
| run5 | 1.654 | 1.861 | 2.622 | 通过 |
| run6 | 1.662 | 1.907 | 2.683 | 通过 |

以上为同一构建（含逐帧起始时间记录）的 6 次运行。run1 的 99 个帧超过 5 ms，全部位于第 447–599 帧
（约第 21–26 s），其余运行均无此现象。原因未查明（候选：虚拟显示适配器 `OrayIddDriver`、后台负载，均未测试）。
按冻结方法（P95 ≤ 16.7 ms）各次均通过，但该瞬时抖动必须作为**开放风险**记录，不得因通过而忽略。

- 入口：`vehicle_desktop.exe --bench-dir <dir> --bench-frames 600 --bench-size 1920x1080`；
  计时为 `VehicleScene::paintGL` 的 CPU 墙钟（`steady_clock`），逐帧写入 `frames.csv`，按本节方法统计。
- 测量时 GL 场景控件表面为 1422×605（窗口 1920×1080 由侧栏与曲线共享），默认扩展燃油模型。

**范围限制（必须一并记住）**：VTK 快照基准只绘制单个圆柱体并以 1 kHz 发布快照，**不是**应用场景帧预算；
应用场景（车身网格、力矢量、曲线、三张图）已按本节方法实测（见上表）。两处数字均为 CPU 提交墙钟，
**不含 GPU 完成时间**；且本次桌面会话主显示适配器未确认（存在 `OrayIddDriver` 虚拟适配器，见 §1），
数字只代表当前会话，不替代独立显卡下的复测。

## 3. 其他性能条款

| PRD 条款 | 冻结方法 | 状态 |
|---|---|---|
| 操作/暂停反馈 P95 ≤ 100 ms | 从 GUI 事件到下一个安全步边界的时间，1000 次采样 | **入口已实现，参考机待测**：`vehicle_desktop --latency-dir <目录> [--latency-samples 1000]`，GUI 线程交替发 Pause/Start（5 ms 间隔），计时 = `command()` 入队 → 工作线程在安全公共步边界应用并发布快照（`latency.csv`）；不含操作系统事件分发与下一帧渲染（渲染另由帧预算条款约束）。Linux 沙箱（Xvfb/Mesa，非参考机）3 次：P50 0.023 / 0.023 / 0.024 ms，P95 0.028 / 0.028 / 0.028 ms，最大 1.71 / 1.96 / 0.44 ms |
| 交互降阶 1 ms 步长，10 分钟仿真/墙钟 ≥ 1 | 固定场景连续 600 s 仿真，记录墙钟时间 | **入口已实现，参考机待测**：`vehicle_cli --duration 600 --output … --perf-report r.json`（计时含每步 CSV 写入，偏保守）。Linux 沙箱（AMD EPYC 2 vCPU，未开优化的默认构建，非参考机）3 次：legacy 实时比 102.2 / 102.6 / 102.8，extended（默认燃油场景）23.3 / 24.0 / 23.4 |
| 高精度模式报告计算速度、接受/拒绝步数、约束残差 | 由后端 `SolverDiagnostics` 输出，写入实验清单 | 阻塞：Chrono 尚未接入应用 |
| CFD 记录网格规模、核心数、峰值内存、运行时间 | 扩展 `tools/cfd/run-case.ps1` 清单字段 | 待办（当前仅记录步骤耗时） |

## 4. 科学验证门槛（PRD §7.1，冻结）

归一化误差定义（冻结）：`|计算值 − 参考值| / max(|参考值|, 物理尺度)`，物理尺度与绝对容差写入测试用例，**不得运行后挑选**。

| 层级 | 门槛（冻结） | 状态 |
|---|---|---|
| 数学/单位 | 双精度归一化误差 ≤ 1e-10 | 已有解析测试覆盖部分（`physics.*`） |
| 解析力学 | 位置/速度归一化最大误差 ≤ 0.1% | 已有（匀速/恒加速） |
| 能量 | 封闭系统 10 s 漂移 ≤ 0.1% | 已有（滑行能量等） |
| 数值收敛 | h, h/2, h/4 末两级差 ≤ 1% | 已有（光滑工况；分段点工况显式 UNVALIDATED） |
| 横向动力学（稳态增益/不足转向梯度/解析圆周） | 与解析式相对误差 ≤ 0.1%，收敛阶检查 | **已通过**：`lateral.*` 6 项 CTest（见 `docs/LATERAL_MODEL.md`）；参数为假设值，未与实测比对 |
| 多体约束 | 位置残差 ≤ 1e-5 m、角度残差 ≤ 1e-4 rad | 阻塞：待 Chrono 接入应用 |
| CFD 验证 | 三级网格、关键系数末两级差 ≤ 2% | 阻塞：待网格研究案例 |
| 数据导入 | 原坐标/转换坐标结果一致；拒绝缺单位数据 | **已有（AeroMap）**：`aero.import_reject_missing_units`、`aero.frame_conversion_equivalence`（力/CG 力矩归一化误差 ≤1e-10）、`aero.out_of_domain`；仅覆盖 AeroMap 导入契约，示例表为 assumed，不是气动验证 |
| 整车验证 | 主要标量误差 ≤ 5% | **阻塞：需授权参考数据**（见 `docs/BASELINE_PARAMETERS.md`） |
| 可复现性 | 同环境重复，关键时序归一化最大差 ≤ 1e-6 | 已有（确定性测试）；**实验清单重算**：`vehicle_cli --replay <manifest>` 校验 CSV SHA-256 后重算并逐列比较（归一化差 = \|重算−记录\|/列最大绝对值），`cli.replay_determinism`、`cli.replay-export`；同二进制实测最大差 0；变异检查（改写 1 个值 1e-5 并更新哈希）报告 MISMATCH。不覆盖跨平台/跨编译器 |
| 软件可靠性 | 非法配置、取消、写盘失败、发散 → 明确失败 | 已有（`cli.*`、生命周期测试；`cli.write_failure_explicit` 覆盖 CSV 与清单写盘失败抛错） |

## 5. 验收入口命令

```powershell
.\tools\build.ps1                      # 原型构建 + 45 项 CTest（13 physics、14 extended、9 cli、6 lateral、3 aero）
.\tools\build-sci.ps1                  # 科学扩展构建 + GoogleTest
.\tools\build-msvc.ps1 -Component vtk  # VTK 帧预算基准（部署后运行）
.\build\vehicle_desktop.exe --bench-dir V:\build\app-bench --bench-frames 600 --bench-size 1920x1080  # 应用场景帧预算
.\build\vehicle_desktop.exe --latency-dir V:\build\latency --latency-samples 1000   # 操作反馈（3 次）
.\build\vehicle_cli.exe --model extended --duration 600 --output V:\build\rt.csv --perf-report V:\build\rt.json  # 实时比（3 次）
.\tools\perf\analyze-frames.ps1 -Csv ...
.\tools\perf\capture-reference-machine.ps1
```
