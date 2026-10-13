# 实验一：燃油车与电动车同场景对比（加速与能量去向）

> **每一节都适用的提示：参数为假设值（assumed），结果未验证（unvalidated）。** 本实验训练的是"建模—计算—核对能量—质疑结果"的方法，不是测量某款真实车的性能。

| 项 | 内容 |
|---|---|
| 学时 | 2 学时（课内 45 分钟 + 课后报告） |
| 先修 | 牛顿第二定律、功与能、空气阻力 `½ρC_dAv²`、滚动阻力 `f·m·g` |
| 软件 | 内测版 `vehicle_cli` / `vehicle_desktop`（见 `QUICKSTART.md`） |
| 交付 | 实验报告 + 4 个 CSV 及其 `manifest.json`（老师可用 `--replay` 检查） |

## 1. 实验目的

1. 在同一场景、同一口径下比较燃油（假设 8 挡、固定前 35%/后 65% 扭矩分配）与电动（后驱单速）两种动力总成的加速过程。
2. 用 CSV 中的能量预算列，说明轮端驱动功去了哪里（动能、气动、滚阻、滑移）。
3. 理解"可复现"与"已验证"的区别。

> 本节提示：参数为假设值，结果未验证。

## 2. 步骤

### 2.1 生成数据（4 次运行）

```powershell
.\bin\vehicle_cli.exe --model extended --powertrain electric   --throttle 1 --duration 20 --output ev-full.csv
.\bin\vehicle_cli.exe --model extended --powertrain combustion --throttle 1 --duration 20 --output ice-full.csv
.\bin\vehicle_cli.exe --model extended --powertrain electric   --throttle 1 --duration 20 --road wet --output ev-wet.csv
.\bin\vehicle_cli.exe --model extended --powertrain combustion --throttle 1 --duration 20 --road wet --output ice-wet.csv
```

### 2.2 读取的列（单位均为 SI）

| 列 | 含义 |
|---|---|
| `time_s`、`speed_x_m_s`、`position_x_m` | 时间、纵向车速、位移 |
| `source_work_J` | 轮端驱动功（**不是**燃油化学能或电池电能） |
| `body_kinetic_J`、`wheel_kinetic_J` | 车身平动动能、车轮转动动能 |
| `aero_work_J`、`rolling_J`、`slip_J` | 气动功（符号见 CSV 注释）、滚阻耗散、滑移耗散 |
| `mechanical_residual_J` | 机械能预算残差（数值检查用） |

> 本节提示：参数为假设值，结果未验证。

## 3. 数据处理

1. 求 0→100 km/h（27.78 m/s）用时：第一个 `speed_x_m_s ≥ 27.78` 的 `time_s`。
2. 在 t = 20 s 时，列出 `source_work_J` 与各去向，按 CSV 注释中的符号约定核对：驱动功 ≈ 动能增量 + 各项耗散，残差看 `mechanical_residual_J`。
3. 手算校核：取 t = 20 s 的车速，用 CSV 注释中的 `drag_area_m2` 与密度列 `density_kg_m3` 计算瞬时气动阻力，与 `aero_x_N` 比较。
4. 比较干/湿路面下的 `slip_J` 和 0→100 用时。

> 本节提示：参数为假设值，结果未验证。

### 参考：本版本示例输出（`--throttle` 默认 0.65、干路、20 s；仅用于核对是否算对，**不是车型性能**）

| 项 | 电动 | 燃油 |
|---|---|---|
| 0→100 km/h 用时 | 15.43 s | 10.20 s |
| t = 20 s 位移 | 395.2 m | 494.9 m |
| t = 20 s `source_work_J` | 1.031 MJ | 1.772 MJ |

（全油门 `--throttle 1` 的结果由学生自行计算。）

## 4. 思考题

1. 为什么燃油车 0→100 用时短于电动车？请到 CSV 注释中找出导致这一差异的**假设参数**，并说明如果参数换成真实车型数据，结论是否还成立。
2. `source_work_J` 能否直接换算成"油耗"或"电耗"？还缺哪些环节（传动效率、电机/发动机效率、电池、再生制动）？
3. 湿路面下 `slip_J` 变化多少？为什么滑移耗散会变成轮胎热（看 `front_tire_K`/`rear_tire_K`）？
4. 用 `--replay` 复现你的一份数据，然后故意改 CSV 中一个数再复现。复现成功能说明什么？不能说明什么？
5. 若要把本实验变成"已验证"的结论，需要哪些独立数据与方法审批？（提示：阅读`docs/evidence/EVD-002-method-draft.md`；历史EVD-002.md不是当前执行方法。）

> 本节提示：参数为假设值，结果未验证。

## 5. 报告要求

- 表格：两种动力 × 两种路面的 0→100 用时、20 s 位移、能量去向。
- 每个数字后注明"假设参数，未验证"。
- 附上 4 个 `manifest.json`；老师会用 `vehicle_cli --replay` 抽查。
