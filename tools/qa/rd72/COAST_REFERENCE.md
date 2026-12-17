# 连续滑行闭式参照

标签：`assumed` / `analytical` / `unvalidated`。

这是公开 pilot 上 12 个工况、记录计划 4 个时刻的连续滑行参照。它只使用 `tools/qa/rd72/pilot.json` 的十进制字面值和本树 legacy 平路力公式，不调用求解器，不读取 #117，也不读取隐式中点的步内位移。下面的数字不是实测、不是 C++ 结果、不是行程能耗，也不能把 `scientific_validation` 从 `unvalidated` 改掉。两条解析路径彼此相等，只说明公式算对了。

身份：`study_identity` `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`（登记缩写 `d4807a7af0c933`）。pilot SHA-256 `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`。`pilot.json` 在 `tools/qa/rd72/.gitattributes` 里是 `-text`，检出字节保持 LF。

## 坐标、力和适用域

右手坐标，Z 向上，车体 X 向前、Y 向左（`AGENTS.md` 第 9 行）。本参照只用 legacy、平路、正速度这一支。

路面是常坡度平面。路程 `s` 沿切向 +t，单位 m；高度是法向偏移，不是第二个姿态（`include/vehicle/road.hpp` 第 15–34 行）。坡度 0 时切向是世界 `(1,0,0)`，`point(s)` 为 `(s, 0, 0)`。平路 legacy CSV 把这一轴写成 `position_x_m`、`speed_x_m_s`（`src/experiment_report.cpp` 第 129 行）。legacy 力说明仍写 road tangent +t，不因为与车体 +X 重合就改成另一套车身（`src/workbench_session.cpp` 第 74、102–104 行）。

力只加一次，单位 N，作用在集总质心：

| 量 | 正速度、平路、零风时沿哪一轴 | 符号 | 出处 |
|---|---|---|---|
| 世界重力 | 世界 Z | `-m g`，g = `9.80665` m/s² | `src/simulation.cpp` 第 17、200 行；`road.hpp` 第 9 行 |
| 重力沿 +t | 路面切向 | 0 | `simulation.cpp` 第 131 行 |
| 法向支承 | 路面法向 +n | `m g` | `simulation.cpp` 第 130 行 |
| 滚阻 | 路面切向 +t | `-Crr m g`，不随速度变 | `simulation.cpp` 第 135–136、152 行 |
| 气阻 | 路面切向 +t | `-(1/2 ρ CdA) v²` | `simulation.cpp` 第 145–150 行 |
| 驱动、制动 | 路面切向 +t | 0 | 油门和制动字面值为 0，第 139–142、151 行 |

`v = 0` 时滚阻和制动会改成静平衡（第 154–174 行）。这一支在下面 48 个时刻进不去。加速度是净切向力除以平移质量，单位 m/s²（第 164–169 行）。动能只有 `(1/2) m v²`（第 178–180 行；`workbench_session.cpp` 第 108 行写明没有转动动能）。轮半径只进入轴转速显示，摩擦限只在驱动和静止抱死里出现；二者都不进入这条滑行方程。

12 个工况来自同一次加载和绑定：`load_definition`（`tools/design_study/definition.py` 第 18 行）然后 `make_plan`（`planning.py` 第 48–81 行）。候选覆盖和质量、风阻面积绑定，工况覆盖初速和滚阻系数，其余用基准字面值。合同是 `assumed-1d-v0.1` / `longitudinal-demo-1`。初速用 JSON 里的 `16.666666666666668` 和 `27.77777777777778`。`60/3.6 = 50/3` 和 `100/3.6 = 250/9` 是另一组有理数；binary64 会把它们收成同一个浮点数，参照仍用 JSON 十进制。

时刻来自记录计划，不是车速标签，也不另加实验点。行数含起点（`planning.py` 第 35–45 行）。第 `i` 个样本时刻是 `min(i * step, duration)`（`src/simulation.cpp` 第 417–420 行；`tools/design_study/records.py` 第 141 行）。本 pilot 的 `step-s` 是 `0.01`，`duration` 是 `0.025`，所以四时刻是 `0`、`0.01`、`0.02`、`0.025` s：起点、两个整步、末端缩短步 `0.005` s。等长末步会把末端放到 `0.03` s，那不是记录样本。

## 闭式解

正速度、上述力成立时

```text
dv/dt = -(a + b v²)
a = Crr * 9.80665          单位 m/s²
b = (1/2) * ρ * CdA / m    单位 1/m
```

初值 `v(0) = v0 > 0`，`x(0) = 0`。`a`、`b` 都为正。只要 `0 ≤ t < v0 / (a + b v0²)`，速度降不到 0：这段里 `|dv/dt| ≤ a + b v0²`。汇总里的 `shortest_positive_horizon_s` 是 12 个工况中这条下界的最小值，约 88 s。记录末端是 0.025 s，所以 48 个点都在正速度分支内。这个下界只证明这一点。参照不计算停车、负速、更长行程或其他车身。

记 `ω = sqrt(a b)`，`κ = sqrt(b/a)`，`θ = ω t`。短时刻用下面两式，避免 `ln cos(φ-θ) - ln cos φ` 在 θ 很小时把两个接近的对数相减：

```text
v(t) = (v0 - tanθ / κ) / (1 + κ v0 tanθ)
x(t) = (1/b) ln(1 - 2 sin²(θ/2) + κ v0 sinθ)
```

`t = 0` 时两式给出 `v0` 和 `0`。从端点速度回代，不沿用上面的时间参数化：

```text
t = atan( κ (v0-v) / (1 + κ² v0 v) ) / ω
x = (1/(2b)) ln( 1 + b (v0-v)(v0+v) / (a + b v²) )
```

发布值来自初值处的有理泰勒级数，截断 12 阶。余项用拉格朗日形式，导数界来自区间 `[0, t]` 上 `v ∈ [v0 - (a+b v0²) t, v0]` 的递推。每个样本的速度余项都小于 `1e-30` m/s。60 位十进制闭式和这条级数相差不超过 `1e-26`；这是 `tan`、`ln` 的计算舍入。把相消形式只保留 8 位有效数字时，路程会离开级数 `1e-8` m 以上，那个差不是舍入。

`time_s`、`speed_m_s`、`position_m`、`acceleration_m_s2` 是上述有理数的 20 位十进制，`ROUND_HALF_UP`。末位的半个单位是 `5e-21`。`a_m_s2` 和 `b_per_m` 是未舍入的 `分子/分母`。复算请走函数，不要用展示出来的 20 位系数回代。

binary64 的 `tan` 闭式和有理级数可以差几个 ulp。那仍是同一公式的浮点舍入。等长末步、把牛顿当 m/s²、气阻改号、以及按 `v60`/`v100` 的展示值换算初速，移动的都是这个舍入带外面的量。

初始功率乘以全程不是这段耗散。`P0 = m (a + b v0²) v0`，`P0 * 0.025` 比动能损失 `(1/2) m (v0² - v²)` 大；差值在汇总的 `largest_rectangle_gap_J`。速度下降后功率也下降，矩形高估了这段损耗。这个差也不是隐式中点账本。

## 复算

在源码根目录：

```text
python -B -m unittest tests.design_study.test_rd72_coast_reference
```

函数是 `tests.design_study.test_rd72_coast_reference.coast_reference`。无参数时读本树 pilot，经 `load_definition` 与 `make_plan` 绑定。返回 48 个字典，顺序是方案、工况、然后样本下标。键为：

`candidate_id`，`scenario_id`，`case_id`，`sample_index`，`time_s`，`interval_kind`，`speed_m_s`，`position_m`，`acceleration_m_s2`，`a_m_s2`，`b_per_m`，`scientific_validation`。

`interval_kind` 取 `start`、`full_step`、`shortened_end`。`case_id` 是计划里的案例身份，不进入微分方程。`scientific_validation` 固定为 `unvalidated`。

普通 Markdown 和 Python 源文件可以整份是 LF，也可以整份是 CRLF。混有 CRCRLF 的不是这份说明。pilot 原文字节不跟着转换。

## 汇总

最坏工况按记录末端的速度下降最大来取，是 `lighter/v100_rr12`。同一工况也有最强的初加速度和最大的矩形功率差。末端最慢的是 `lighter/v60_rr12`。末端路程最远的是 `lower_drag/v100_rr10`。正速度证明下界最短的仍是 `lighter/v100_rr12`。

<!-- coast-summary:start -->
samples=48
cases=12
grid_s=0 0.01 0.02 0.025
full_width_s=0.01
last_width_s=0.005
strongest_initial_acceleration_m_s2=-0.31587026196734371948
strongest_case=lighter/v100_rr12
largest_speed_drop_m_s=0.00789534829444900604
largest_drop_case=lighter/v100_rr12
lowest_end_speed_m_s=16.66194146318394730036
lowest_end_case=lighter/v60_rr12
farthest_position_m=0.69435657843969551144
farthest_case=lower_drag/v100_rr10
largest_rectangle_gap_J=0.10894399659664324757
rectangle_case=lighter/v100_rr12
shortest_positive_horizon_s=87.94046519216040825014
horizon_case=lighter/v100_rr12
max_speed_remainder_below_m_s=1e-30
scientific_validation=unvalidated
<!-- coast-summary:end -->

## 局限

参照停在这 48 个时刻。不外推到停车、负速、坡道、侧风、油门、制动、转动惯量、extended 车身或整段行程能量。轮半径和摩擦系数只作为已绑定、未进入方程的标量保留。`9.80665` 来自源码里的标准重力，pilot JSON 没有这个字段。不要把初始功率乘时间当成真实耗散，也不要新增或改动冻结验收容差。Windows 3.12.6、#117 档案、原生求解、重放和 Qt 都不在这份 Linux 参照里运行。
