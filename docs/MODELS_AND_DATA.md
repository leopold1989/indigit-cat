# 车辆动力学模型与开源数据参考（MODELS_AND_DATA）

> 阅读范围：公式与候选模型参考，非已实现功能表或逐项科学核准。2026-10-18 依据量纲和仓内身份记录纠偏；外部文献、典型区间和许可标签未在本轮联网复核。当前模型见 [PHYSICS_AERO_STATUS](PHYSICS_AERO_STATUS.md)，真实基线缺项见 [BASELINE_PARAMETERS](BASELINE_PARAMETERS.md)。

本文档汇总本项目（数字汽车：车辆动力学 + 3D 可视化）所需的数学模型、典型参数
与开源数据源，并与 `car-data/` 目录中的实际下载内容对应。

> 模型扩展清单（制动/转向/传动/热/环境/指标/统计方法、视觉层判定与优先级）
> 见 `docs/MODELS_EXTENSIONS.md`。

> 约定：内部量一律 SI；世界/车体坐标右手系、Z 向上；车体 X 向前、Y 向左。
> 序列化姿态为 body-to-world 四元数 `[w,x,y,z]`。本约定以
> `docs/ARCHITECTURE.md` 为权威（已存在），并与 `.github/copilot-instructions.md` 一致。

参数来源标签（与仓库约定一致）：
`official_spec` / `measured` / `calibrated` / `estimated` / `assumed`。

---

## 1. 数学模型

### 1.1 纵向动力学

- 驱动力受附着限制：`Fx ≤ μ · Fz`（轮胎可产生的最大纵向力）
- 行驶阻力：`Fres = Crr·m·g·cosθ + ½ρ·v²·Cd·A + m·g·sinθ`
  （滚动阻力 + 空气阻力 + 坡度阻力）
- 动力总成限制：低速段 `F = T_max / r`（恒扭矩），高速段 `F = P_max / v`（恒功率）
- 滑移率（SAE 风格，用于 ABS/TC 模型）：

  `κ = (ω·r − v) / max(|v|, ε)`

  **符号约定：驱动滑转 κ > 0，制动 κ < 0。** 参考 μ–κ 曲线峰值（普通胎峰值
  出现在 |κ| ≈ 0.1–0.2），滑移率超过峰值后 μ 下降。

  注意：常见另一种定义 `s = (v − ω·r)/v`（制动为正）。**两种定义的符号相反，
  全项目必须统一**，实现时在轮胎力模块入口显式注明。

### 1.2 轮胎模型

- **Pacejka 魔法公式**（简化式，无水平/垂直偏移）：

  `Fy = D · sin( C · atan( B·α − E·( B·α − atan(B·α) ) ) )`
  （纵向同理，参数组 BF/CF/DF/EF；联合工况用附着椭圆或权重函数处理）

  参数含义：B 刚度因子、C 形状因子、D 峰值因子、E 曲率因子。
- 简化替代：Fiala（刷子模型，Chrono 内置）、Brush 模型（自研轻量）
- 瞬态效应：松弛长度（relaxation length）产生侧偏力的时滞；低速/停车工况需要
  滑移状态方程（Chrono 的 Fiala/TMeasy 实现即包含）。
- 需要参数：侧偏刚度 `Cα`、纵滑刚度 `Cκ`、峰值附着与负荷敏感性、回正刚度。
- 参考实现与示例参数文件见 `car-data/chrono/`（Pac89/Pac02/TMeasy/Fiala）与
  `car-data/vdrift/pacejka-default.txt`（VDrift Pacejka 编辑器默认参数表）。

### 1.3 横向与操纵动力学

- 线性二自由度（自行车）模型：

  `m·(v̇y + vx·r) = Fyf + Fyr`
  `Iz·ṙ = a·Fyf − b·Fyr`
  `αf = δ − atan( (vy + a·r) / vx )`，`αr = −atan( (vy − b·r) / vx )`

  a、b 为质心到前/后轴距离。该模型用于控制器设计、稳态增益与快速验证；
  高保真场景应升级为多体模型（见 1.8）。
- 稳态转向：`R = L / (δ − K·ay)`，K 为不足转向梯度；欠/过度转向判定。

### 1.4 垂向动力学与悬架

- 1/4 车模型（簧载 m_s + 非簧载 m_u，2 自由度）：

  `m_s·z̈_s = −k_s(z_s − z_u) − c_s(ż_s − ż_u)`
  `m_u·z̈_u = k_s(z_s − z_u) + c_s(ż_s − ż_u) − k_t(z_u − z_r)`

- 车身固有频率 `f = (1/2π)·√(k_s/m_s)`（乘用车 1.0–1.5 Hz）；
  阻尼比 ζ 典型 0.25–0.35（半主动悬架可调）。
- 全车模型增加俯仰/侧倾自由度与耦合；半主动控制（Skyhook、MPC）在此层实现。

### 1.5 载荷转移

- 纵向：`ΔFz = m·ax·hcg / L`（制动时前轴增载）
- 横向（总转移量）：`ΔFz_total = m·ay·hcg / tw`

  注意：横向载荷转移在前后轴之间的分配由**侧倾刚度分布**决定，上式仅为
  刚体总量；四轮独立载荷计算需结合 1/4 车/全车模型输出。

### 1.6 空气动力学

- 阻力：`Fd = ½·ρ·v²·Cd·A`；下压力/升力：`Fl = ½·ρ·v²·Cl·A`
- 侧风：横摆角引起的侧向力与横摆力矩（可用系数表或 CFD 气动图谱）
- 本项目的 CFD 产物是“经验证、带版本的气动图谱”，动力学步进中不得直接跑 CFD。

### 1.7 动力总成

- 燃油：发动机外特性/万有特性 MAP → 变速箱速比 → 主减速比 → 差速器（开放/限滑）
- 纯电：`T = min(T_max, P_max/ω)`（轴端角速度 ω>0，单位 rad/s；零速用恒扭矩支路，扭矩单位 N·m），加再生制动曲线与
  电池功率限制；单速减速器（9.04 仅为 2020 D3 Dual Motor 的历史参考，不能作为 US 2024 RWD 基线值，见 §3）
- 传动系动力学（可选）：轴系弹性、离合器/液力变矩器、换挡过程建模

### 1.8 整车多体动力学（高保真层）

- 6 自由度刚体（+ 悬架/转向/传动子系统约束），Newton–Euler 或拉格朗日方程，
  数值积分由物理引擎/多体求解器完成（Project Chrono 为推荐后端）。
- 接触：Hertz/JKR 或引擎内置轮胎-地面接触。
- 碰撞：冲量法 + 恢复系数，或引擎原生接触求解。

### 1.9 驾驶员/路径跟踪（如需自动驾驶输入）

- Pure Pursuit（几何）、Stanley（前视+横向误差）、MPC（最优控制）。

---

## 2. 典型参数（乘用车量级参考，非特定车型）

| 参数 | 典型值 | 备注 |
|---|---|---|
| 整备质量 m | 1400–1800 kg | 基线由具体车型冻结 |
| 质心高度 hcg | 0.45–0.65 m | SUV 偏上限 |
| 轴距 L / 轮距 tw | 2.7 m / 1.55 m | — |
| 滚动半径 | ≈0.32 m | 随胎压/载荷变化 |
| 转动惯量 Ixx/Iyy/Izz | 600 / 2500 / 2700 kg·m² | 见下方公式修正说明 |
| 轮胎侧偏刚度 Cα | 20–60 kN/rad/轮（乘用车） | 性能胎可到 60–100 |
| 滚动阻力 Crr | 0.010–0.015 | 沥青 |
| 附着系数 μ | 干 0.8–1.0 / 湿 0.4–0.6 / 雪 0.2–0.3 / 冰 0.05–0.15 | — |
| 空气密度 ρ | 1.225 kg/m³ | 15 ℃, 海平面 |
| Cd / 迎风面积 A | 0.25–0.40 / 2.0–2.5 m² | — |
| 转向传动比 | 15:1–18:1 | — |
| 悬架：簧载/非簧载 | 1300 kg / 4×40 kg（示例） | 与总质量一致 |
| 弹簧刚度（轮心） | 20–35 kN/m | 对应车身频率 1.0–1.5 Hz |
| 阻尼（线性等效） | 每角 1400–2000 N·s/m（ζ≈0.25–0.35） | 四轮合计 ≈5700–8000 N·s/m |

**转动惯量修正**：
- 矩形板近似 `Izz ≈ m·(L_total² + W²)/12` 使用**全车长**（≈4.6 m），不是轴距。
- 更常用的两点质量近似：`Izz ≈ m·a·b`（a、b 为质心到前/后轴距离）。
  例：m=1500 kg、a=1.2 m、b=1.5 m → Izz ≈ 2700 kg·m²。

**阻尼修正**：以 m_s=325 kg/角、k=25 kN/m 为例，`ωn=8.77 rad/s (1.4 Hz)`，
单角临界阻尼 `c_crit = 2√(k·m_s) ≈ 5701 N·s/m`。ζ=0.25–0.35 对应
**单角 1400–2000 N·s/m**（不是“四轮合计 2400”）。真实减振器为非线性
压缩/复原不对称特性，模型中使用线性等效值时需在参数溯源中标注。

---

## 3. 车型身份与历史 D3 候选参数

当前两款 US 2024 基线的唯一参数状态入口为 [BASELINE_PARAMETERS](BASELINE_PARAMETERS.md)。下表原 D3 数字完整保留为 **2020 Dual Motor Long Range 独立候选**；并非后驱基线实测锚点，也未因归档自动核准为仿真输入。试验质量不直接等同 EPA 的 ETW 口径。

| 参数 | 2020 Tesla Model 3 Dual Motor LR（D3 历史摘要） | BMW 330i（原候选缺项备注） |
|---|---|---|
| 整备质量 | **1847 kg**（D3 实测，2020 Dual Motor LR，`car-data/argonne-d3/tesla-model-3-2020-summary.json`） | 待冻结，需官方规格表（`official_spec`） |
| 试验质量（D3 原口径） | 1928 kg（D3） | — |
| 驱动/动力 | 前 147 kW 感应 + 后 188 kW 永磁（D3，Dual Motor） | 2.0T 燃油，待规格冻结 |
| 主减速比 | 9.04（D3） | 待冻结 |
| 电池 | 2170 电芯，370 V，~75 kWh（D3） | — |
| EPA 能耗 | 121 mpge / 28 kWh/100mi（D3） | — |

原则：**不虚构缺失的厂商数据**；未核实值一律留空并在 M0 冻结流程中通过
官方技术规格表/维修手册核实后填入，并记录来源与获取日期。

---

## 4. 开源仿真实现对照

| 方案 | 许可 | 特点 | 本项目用法 |
|---|---|---|---|
| Project Chrono + Chrono::Vehicle | BSD-3 | 多体动力学，轮胎 Pacejka89/02、TMeasy、Fiala、FEA | 推荐科学后端 |
| CARLA | 代码 MIT / 资产 CC-BY | Unreal 场景 + OSM→OpenDRIVE + Chrono 车辆动力学集成（0.9.13+） | 场景/可视化参考 |
| VDrift（Vamos 引擎） | GPL-3.0 | 真实车型调校 `.car` 参数 | 参数示例（`car-data/vdrift/`） |
| TORCS（镜像：jeremybennett/torcs） | GPL-2.0 | 参数化车辆 XML | 参数结构参考（`car-data/torcs/`） |
| Bullet / Jolt / Rapier / cannon-es | 各自宽松许可 | 内置 RaycastVehicle/VehicleConstraint | 轻量自研路线可选 |

---

## 5. 数据源与许可

已下载数据与历史许可标签见 [car-data/README](../car-data/README.md)。以下是来源线索，公开获取或署名不等于逐文件再分发批准；当前用途/许可待办见 [EPA 来源门](evidence/status-change-drafts/EPA-SOURCE-003.md) 与 [许可台账](evidence/status-change-drafts/LICENSE-LEDGER-001.md)。要点：

- **EPA fueleconomy.gov**（`car-data/epa/vehicles.csv`，50,408 行）：含油耗、CO₂、
  发动机排量/缸数、变速箱、驱动型式、车辆级别、EV 电机与续航字段。
  **不含整备质量、轴距、质心**（已核实）。
- **NHTSA vPIC**（API 示例，`car-data/nhtsa/`）：VIN 解码与变量字典；规格类
  质量数据可在 vPIC/vspec 体系内查询。
- **Argonne D3**：实车测功机数据；**需署名**（见 `car-data/argonne-d3/README.md`），
  部分原始文件已归档；全量获取与适用性仍待核准，详见 [DATA_DOWNLOADS](DATA_DOWNLOADS.md) §5。
- **3D 模型**：Khronos glTF ToyCar（CC0）已下载；Kenney/Kenney 系 CC0；
  OpenGameArt/poly.pizza 为混合许可（CC0/CC-BY/CC-BY-SA/GPL），使用前逐个确认。
- **SuperTuxKart**：代码 GPLv3，**美术资产为混合许可**（GPL/CC-BY/CC-BY-SA/公有领域）。
- **道路**：OpenStreetMap（ODbL）→ OpenDRIVE 的可行工具：
  CARLA `carla.Osm2Odr`、SUMO `netconvert`（PyPI `osm-to-xodr`）、
  tier4 `autoware_lanelet2_to_opendrive`（Lanelet2→OpenDRIVE）、osm2cdr 服务。
- **高程**：SRTM（AWS 公开瓦片，已下载 1° 瓦片）与 Copernicus GLO-30。
- **气象**：Open-Meteo（免 key，已下载示例）；ERA5（CDS 注册免费）。
- **摩擦系数**：教科书/规范表值（干湿雪冰分级），按路面材质查表。

---

## 6. 早期分析中的已知错误（勿重复引入）

1. 滑移率定义与符号必须统一：`κ=(ωr−v)/|v|`（驱动为正）或 `s=(v−ωr)/v`
   （制动为正），二者符号相反，不可混用。
2. `Izz ≈ m(L²+tw²)/12` 中的 L 必须用**全车长**；用轴距会严重低估。
3. 减振器阻尼值需与阻尼比/簧载质量自洽（见第 2 节修正）。
4. EPA 数据不含整备质量；质量数据应查 NHTSA vPIC/vspec 或厂商规格。
5. “osm2xodr”不是主流工具名，使用第 5 节所列工具。
6. SuperTuxKart 资产并非全部 GPL；poly.pizza 并非全部 CC0。

---

## 7. 参考书目与免费资料

- Brian Beckman, *The Physics of Racing*（免费连载）
- Marco Monster, *Car Physics for Games*（免费）
- Gillespie, *Fundamentals of Vehicle Dynamics*
- Rajamani, *Vehicle Dynamics and Control*
- Pacejka, *Tire and Vehicle Dynamics*
- Milliken & Milliken, *Race Car Vehicle Dynamics*
- Rill & Arrieta Castro, *Road Vehicle Dynamics: Fundamentals and Modeling with MATLAB*
  （Chrono TMeasy 实现即基于其发表算法）

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="3-基线车型参数状态"></a>[3. 基线车型参数状态](archive/2026-10-18/original/docs/MODELS_AND_DATA.md#3-基线车型参数状态)

</details>
