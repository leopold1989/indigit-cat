# 横向动力学模型（LATERAL_MODEL）

> 2026-10-30 阅读说明：本文描述线性自行车层及其扩展接线；下方“非线性轮胎与纵侧联合滑移待做”仅指该层，不能理解为全仓缺少这些模块。当前已有独立 [轮胎](../src/tire.cpp)、[轮地接触](../src/wheel_contact.cpp) 和 [四轮部件动力学](../src/component_dynamics.cpp)，不表示它们已替换 extended 的聚合轴模型。积分与接入边界见 [求解核心总览](design/SOLVER_CORE_OVERVIEW.md)。本文历史 compiled-verified/PASS 保留原意，不是当前 HEAD 重跑结果。

> 同日后续修复：独立侧向 API 现在拒绝非有限初态、力/导数/阶段/端点溢出及非法解析输入；稳态增益/半径在精确 `L+Kv²=0` 时明确诊断，稳定性判断在临界点仍返回 false，保留有限负分母的过多转向研究。新增九项测试含外载手算平衡与输入不变检查；公式、正常计算顺序和原门槛未改。实际执行范围及未解决项见 [物理审计记录](design/PHYSICS_AUDIT_2026-10-30.md)，不将软件回归视作实车验收。

**状态：已实现并通过解析验证（compiled-verified）；参数为假设值（`assumed`），未与任何实测数据比对。已作为扩展模型的可选层接入 GUI/CLI（见 §5），legacy 模型无侧向层。**

对应 PRD §5.6 的场景（恒定半径转弯、侧风）；线性轮胎对应 §5.4 的侧向滑移要求，但本模型仅线性、未含纵向/侧向联合滑移；并对应 ACCEPTANCE_CONDITIONS §4 的"横向动力学（稳态增益/不足转向梯度/解析圆周）"门槛。

## 1. 模型

线性二自由度自行车模型（Rajamani, *Vehicle Dynamics and Control*, 第 2 章），状态为车体横向速度 `v_y` 与横摆角速度 `r`，纵向速度 `v_x` 视为常数。

- 轴侧偏角：`α_f = δ − (v_y + a·r)/v_x`，`α_r = (b·r − v_y)/v_x`
- 轴侧向力（线性轮胎）：`F_yf = C_f·α_f`，`F_yr = C_r·α_r`
- 动力学：
  - `m (v̇_y + v_x r) = F_yf + F_yr`
  - `I_z ṙ = a F_yf − b F_yr`

约定（ARCHITECTURE §4.2）：SI；车体 X 向前、Y 向左、Z 向上；左转 `r > 0`，前轮转角左正。

积分：经典 RK4，固定步长。

## 2. 解析关系（实现于 `include/vehicle/lateral.hpp`）

- 不足转向梯度：`K = (m/L)(b/C_f − a/C_r)`，单位 rad/(m/s²)；`K>0` 不足转向，`K=0` 中性，`K<0` 过多转向。
- 稳态横摆增益：`r/δ = v / (L + K v²)`；稳态转弯半径：`R = (L + K v²)/δ`；稳态侧向加速度 `a_y = v·r`。
- 稳定性：特征多项式行列式 `= [C_f C_r L² − m v² (a C_f − b C_r)] / (m I_z v²)`，为正当且仅当 `L + K v² > 0`。过多转向车辆存在临界车速 `v_ch = √(L/|K|)`。

## 3. 验证（CTest `lateral.*`，6 项全部通过）

| 测试 | 检验内容 | 门槛（测试中事先固定） | 结果 |
|---|---|---|---|
| `steady_gain_understeer` | 10/20/30 m/s 下积分稳态 `r` 与 `v·δ/(L+Kv²)` | 相对误差 ≤ 1e-3（尺度 1e-6 rad/s） | PASS |
| `neutral_steer` | 中性转向 `K=0`，稳态 `r = vδ/L` | `K` 相对 ≤ 1e-9（物理尺度 1e-3，即 `|K|` ≤ 1e-12）；`r` 相对误差 ≤ 1e-3 | PASS |
| `steady_radius` | 稳态半径公式与积分得到的 `v/r` 一致；`a_y = v²/R` | 相对误差 ≤ 1e-3 | PASS |
| `stability_boundary` | `K<0`，临界车速约 20.8 m/s：0.6 v_ch 扰动衰减，1.5 v_ch 扰动增长 | 衰减：`|r|` 小于初值；增长：超过初值 10 倍 | PASS |
| `convergence_order` | RK4 时间步收敛：误差比 `e(Δt)/e(Δt/2)` | 两级比值均 ≥ 8（理想 16） | PASS |
| `invalid_input` | 零质量、低于 0.5 m/s 车速、零转角求半径 | 必须抛出 `std::invalid_argument` | PASS |

一次测试失败的记录（已修正）：`neutral_steer` 最初使用 1e-12 作为 `K=0` 的物理尺度，导致数值零被判为失败。
K 的量纲与典型量级（约 1e-3）决定了尺度，修正后门槛不变（相对 1e-9，尺度 1e-3）。模型本身无需改动。

## 4. 适用范围与限制（必须一并记住）

- 小侧偏角（约 5° 以内）；侧向加速度约 0.4 g 以内，超出后线性轮胎不成立。
- 恒定纵向车速；不含纵向载荷转移、纵向滑移、驱动/制动对侧向力的耦合。
- 不含侧倾、悬架、轮胎回正力矩、非线性轮胎（Magic Formula）。
- 参数为 `assumed`（`Parameters` 的默认值只是为了可复现的数值检验，**不是**任何车型的参数）。
- 不是整车验证：PRD §7.1 的"整车验证 ≤5%"门槛仍需授权参考数据（见 `BASELINE_PARAMETERS.md`）。
- 解析测试证明的是"代码实现了所写的线性方程"，不证明模型与真车一致。

## 5. 后续

- 已接入扩展模型（B2，2026-10-12）：按接受步与纵向速度耦合；界面转弯/侧风场景；CLI `--steer/--crosswind`；CSV 侧向列；`extended.lateral_turn` 测试。局限：legacy 模型无侧向层（HUD 明示"侧向仅扩展模型"）；转弯时绘制已接受步世界轨迹（显示用，道路几何仍直线）。
- 准静态侧向载荷转移（W1 D3，2026-10-12）：见 §6。非线性轮胎与纵侧联合滑移（M2）待做。
- 与 Chrono 单车模型的跨模式一致性基准（ARCHITECTURE §6.2，对应 PRD §7.1 "跨模式一致性"行）。

## 6. 准静态侧向载荷转移（W1 D3）

- 公式：`M_contact=h·(F_yf+F_yr)=h·(m·ay_endpoint−FaY_applied)`；
  `Δ_f=M_contact·φ_f/t_f`，`Δ_r=M_contact·(1−φ_f)/t_r`；`F_L=F_axle/2−Δ`，`F_R=F_axle/2+Δ`。
  `a_y>0`（左转）向右轮转移。`F_axle` 为现有纵向载荷转移后的前/后轴荷，`h = cgHeightM`。
- 参数（全部 `assumed`）：`frontTrackM=1.60`、`rearTrackM=1.60`、`frontRollStiffnessFraction=0.50`；
  与纵向几何和自行车层参数不是一致的实测底盘。
- 耦合：在接受步终点用同一端点接地胎力计算，CG 侧向外力没有额外滚转力臂；无外侧向力时退化为 `m·ay_endpoint·h`。**只作诊断与域检查**，不改变聚合轴附着预算或轮胎力，
  因此无代数环、无重复施力；左右和恒等于轴荷。侧向状态、航向、世界位置与轮荷在快照成功生成后一并原子提交。
- 域：线性区、无侧倾/侧翻；任一轮 `F_z<=0` 或非有限显式失败（`lateral_load_transfer`），保留上一接受步。
- CSV：最初 schema4 新增 `world_x_m` 与四个 `*_left/right_normal_z_N` 列；当前 schema 为 `longitudinal-slip-thermal-8`，表头记录端点 ay、t0 无区间约定及轮距/重心/侧倾刚度分配。
- 测试 `extended.lateral_load_transfer`：解析力矩平衡与轴荷守恒（归一化 ≤1e-10，尺度 1 N，两个转向符号）；
  积分转弯每个接受步满足同一恒等式；h=4/2/1 ms 细化末两级差 ≤1%（本地实测约 3.8e-6，单调）；轮荷为负时显式失败且接受字段不变。
- 局限：无载荷敏感性、无联合滑移、无动态侧倾、无气动下压力；不是整车验证。


任务 4 增量（REQ-036-F02 / DES-030）：`advanceWithStages` 返回同一次 RK4 的
四个纯候选阶段与端点，原 `advance` 使用其端点；线性方程/系数/旧几何未改。
耦合消费者以该区间固定轴载和瞬时接地胎力 `h*(Fyf+Fyr)` 检查每个阶段及端点
严格正单轮载荷，CG 气动不另造力臂。不修改独立线性模型的解析用途，也不以
载荷调整 Cf/Cr。检查无副作用，失败在任何公共状态/燃油/科学记录提交之前。

任务4时，初始化保留 t=0 无完成横向区间、ay=0/左右各半约定并检查严格正半轴载。
该里程碑发布 ay 仍沿旧平均斜率语义，发布轮载也保留该算法并增加严格正域检查。
以下任务5增量替换其端点诊断。pure quasiStaticWheelLoads
仍是无域检查的代数查询；它不等于可接受的实验状态。

## REQ-036-F03 / DES-030 任务5增量

完成的 RK4 区间使用纵向端速及同一横向端点 vy/r，按 §1 计算 Fyf/Fyr，发布
`ay_endpoint=(Fyf+Fyr+FaY_applied)/m_total`。不保留旧平均 Δvy/h 与端点 vx*r 的混用。
轮载直接消费同一 `h*(Fyf+Fyr)`，避免从包含 CG 外力的总 ay 制造额外力臂。
原 RK4 线性方程、阶段守卫、参数和历史几何不变，轮载不反馈 Cf/Cr。

mapped 的 DP54 hold、RK4 hold-endpoint 恒定输入、最终发布重采样仍分别保存。
`mappedAeroStep.appliedY/appliedMz` 是真实输入；`mappedAero` 仅为最终 vy/heading 的采样，
不能倒填已施加输入或用于本区间 ay。proxy 侧风同样使用该区间恒定 CG 力。
t0 没有已完成区间，仍发布 ay=0/左右各半；vx<0.5 m/s 时未施加横向输入，vy/r/ay
及 applied 字段保持 0，不从重采样侧风产生轮载。DynamicInitial 非零状态不伪造历史区间。

任务5里程碑 E/G/A/D 为 7/4/4/4，CSV 和 backend version 同步，受影响 integrator 与 dynamic
integration identity 在既有标签后追加 `;ay=force_endpoint_v1`，legacy 不变。
修改前 ec7aae8 的真实七组原件封存在
`.omo/evidence/component-dynamics/ec7aae8/run-01/task-5/prechange/`，不可重标。

任务6当前 E/G/A/D 为 8/5/5/5，再追加 `;terminal=representable_v1`。
可表示极短终段实际积分；RK4 仍使用该完整公共区间的输入和端点，未改变侧向方程。
时间与燃油库存表示性分别检查，失败保留最后接受快照；详见 DYNAMIC_FUEL_MODEL 的任务6合同。

直接测试为 `extended.endpoint_ay/endpoint_ay_symmetry/endpoint_ay_refinement` 和
`aeromap_integration.applied_vs_sampled`，沿 DES O4/O5 的独立 2×2 仿射 RK4 矩阵多项式，
不调用生产 advance/derivative/胎力 helper 产生参考；数学归一化 1e-10，vy/r/ay 尺度
分别 1 m/s、1 rad/s、g，力 mg、矩 mgL。4/2/1 ms 在同一终时细化，末两级 1% 门；
mapped 测试让 Cy/CMz 随 beta 变化，实际 applied/sample 不等，检查二者不可互换。
这些合成数学夹具不构成实车验证；任务6短终段及全部既有科学限制仍未关闭。
