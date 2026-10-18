> HISTORICAL SNAPSHOT / 历史原文：`docs/MODELS_EXTENSIONS.md` @ `8752261`. [归档说明](../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# 模型扩展分析（MODELS_EXTENSIONS）

回答"在 `docs/MODELS_AND_DATA.md` 之外，还有哪些数学模型可用"，并给出每项的
成熟度定位、实现依托（Chrono 原生 / 自研）与引入优先级。

> 选型思路与全景地图见 `docs/MODEL_SELECTION.md`；本文件是扩展模型清单与
> 优先级，选型判据与演进路径在那里。

> 分层沿用仓库约定：**M0** 交互式低阶模型（实时、确定性）→ **M1/M2** 高保真
> 多体（Project Chrono 后端）→ **M3** 离线科学计算（CFD、参数辨识、不确定性）。
> 优先级标记：**P0** = M0 即需要；**P1** = M1 闭环需要；**P2** = 提升可信度；
> **P3** = 后期/研究性。

---

## 1. 制动系统（P0–P1）

| 模型 | 公式/形态 | 说明 |
|---|---|---|
| 液压回路 | 一阶滞后 `ṗ = (p_cmd − p)/τ`，τ ≈ 50–200 ms | 踏板/助力器到卡钳压力 |
| 制动器扭矩 | `T = μ_brk · F_clamp · r_eff · N` | 盘式；N=作用面数 |
| 热衰退 | `μ_brk(T)` 折减曲线 | 见 §6 |
| ABS | 滑移目标控制（目标 κ≈0.1–0.2）+ 压力脉动 | 轮速含噪声需滤波 |
| EBD/比例阀 | 前/后压力分配函数（载荷相关） | 简单查表 |
| 再生制动融合 | `F_req = F_regen(受 SOC/温度/电机限制) + F_hyd` | EV 必须；注意 §5 |

## 2. 转向系统与助力（P0–P1）

- 齿条-齿轮机械模型：方向盘角 → 齿条位移（含变传动比曲线）
- 扭杆（torsion bar）作为助力信号源；EPS 助力曲线 `T_asst = f(v, T_driver)`
- 转向柱/齿条摩擦与惯量（回正手感）
- **Ackermann 几何**：`δ_i = atan(L/(R − tw/2))`，`δ_o = atan(L/(R + tw/2))`
- 手力模型（力反馈游戏手柄时可选）

## 3. 悬架运动学与柔性 K&C（P1–P2）

- K&C 查表：前束/外倾随轮跳曲线、侧倾中心高度、侧倾转向
- 抗点头/抗下蹲/抗抬升（anti-dive / anti-squat / anti-lift）几何
- 衬套（bushing）刚度：副车架/摆臂柔性影响稳态与舒适性
- 防倾杆：扭矩 = k_arb · (δ_L − δ_R)，叠加到四角弹簧
- 实现方式：多体（Chrono 悬架模板已含）或 M0 用等效侧倾/俯仰刚度压缩

## 4. 传动与四驱（P1）

- 限滑差速器：摩擦片式（预紧 + 速度敏感）或扭矩感应式（Torsen）
- 扭矩矢量分配：EV 双电机 F/R 分配（`T_f/(T_f+T_r)` 决策律，如按轴荷/稳定性）
- 半轴扭转刚度与惯量（传动系扭振，P2）
- AT 换挡动力学：离合器滑摩 + 压力建立（简化 2 状态，P2；演示换挡顿挫）

## 5. 能量与热（EV 必需，P1–P2）

- **电池等效电路**（2RC）：
  `v_term = OCV(SOC,T) − R0·i − v1 − v2`
  `v̇_k = −v_k/(R_k·C_k) + i/C_k`，`SOĊ = −i/(3600·Q_Ah)`
  典型量级：pack 内阻 ~20–60 mΩ，RC 时间常数秒级（需标定，来源标 `calibrated`）
- 电池热（lumped-C）：`C·Ṫ = i²·R0 − (T − T_cool)/R_th`
- 电机/逆变器热：`C·Ṫ = P_loss(η map) − (T − T_amb)/R_th` → 峰值功率时间限制
- 再生边界：SOC 上限、低温、电池温度对再生功率的折减 → 反馈到 §1 融合逻辑
- 能耗核算：CLTC（GB/T 38146.1）/WLTC/EPA 循环积分，与 EPA 28 kWh/100mi
  （Model 3，见 `car-data/argonne-d3/`）对齐做验证目标

## 6. 制动与轮胎温度（P2）

- 制动盘热：`m·c·Ṫ = P_brake − h·A·(T − T_amb)`（+ 辐射项可选）
- 胎温（简化）：`C·Ṫ = α·P_slip − h(T − T_road) − h_a(T − T_air)`，其中 `P_slip=F_x·(Rω−v)≥0` 单位 W；`∫P_slip dt` 是耗散能量 J，不能直接放入功率平衡。聚合轴组容量与力均按两轮合计，`α` 为进入轮胎的假设热分配比例。
- 胎温/胎压 → μ、Cα 调制（负荷敏感性已有，热敏项标 `estimated`）

## 7. 高级轮胎模型（P2–P3）

| 模型 | 状态 | 备注 |
|---|---|---|
| Pacejka MF 6.2（完整版） | 非开源（TNO MF-Tyre 商业授权） | 含外倾、转向滑移（turn slip）、驻车等；开源可用 Pac89/Pac02（Chrono 已含） |
| TMeasy / TMsimple | Chrono 原生 | 低速行为好，参数可由胎规格估计 |
| LuGre 刷毛模型 | Chrono 原生（ChLuGreTire） | 时域动摩擦，低速爬行/粘滑 |
| FEA 轮胎（ChFEATire / ANCF） | Chrono 原生 | 计算重，M3 研究用 |
| 水滑/泥滑修正 | 经验折减 | 水膜深度→μ 与阻力 |

## 8. 环境耦合（P1）

- **路面不平度谱（ISO 8608）**：`Gd(n) = Gd(n0)·(n/n0)^(−w)`，n0=0.1 c/m、w≈2；
  等级 A–H：`Gd(n0) = 16×10⁻⁶ … 262144×10⁻⁶ m³`（每级 ×4）。
  用滤波白噪声生成路面轮廓 → 激励 1/4 车/全车模型。
- **侧风阵风谱**：Dryden / von Karman（MIL-F-8785C 标准形），叠加到气动侧力。
- DEM 高程（已下载 `car-data/terrain/`）→ 坡度阻力 + 轮胎法向。
- 雨/雪/温度对 μ、Crr 的调制查表（来源标 `assumed`/文献值）。

## 9. 性能评价指标（P0–P2，验收用）

- 稳态操稳：不足转向梯度 `K = (m/L)·(b/Cαf − a/Cαr)`（deg/g；K>0 欠转向）、
  横摆增益 `r/δ = v/(L + K·v²)`、特征速度 `v_ch = √(L/K)`
- 制动距离 `d = v²/(2·μg)`（用于 PRD 验收阈值）
- 平顺性：ISO 2631-1 加权加速度 `a_w = √(∫ W_k²(f)·G(f) df)`（W_k 垂向 0.5–80 Hz）
- 侧翻指标：SSF = tw/(2·hcg)；动态 LTR = |Σ(Fz,left − Fz,right)|/ΣFz
- 能耗一致性：CLTC/WLTC 循环能耗 vs EPA 标定值

## 10. 数值与统计方法（P2–P3）

- 积分器：显式 RK4（M0 实时）→ 隐式/BDF（Chrono 高保真、刚性问题）
- 参数辨识：输出误差最小二乘（拟合 μ–κ、OCC/RC 参数）；数据可用 D3 实测
- 敏感性/不确定性：Sobol 指数、Morris 筛选；蒙特卡洛/LHS 扫参数
  → 对应仓库"实验记录含 seeds/溯源/验证状态"的约定

## 11. 驾驶员模型（P1–P2）

- 横向：Pure Pursuit（几何）、Stanley（`δ = atan(k·e/L) + ψ`）、MPC 跟踪
- 纵向：ACC（间距策略）、参考速度规划（CLTC 曲线跟踪）
- Chrono 自带驾驶员输入与路径跟随示例可作起点

## 12. 视觉模型：需要吗？

**结论：不需要 AI 视觉（感知）模型；需要的是图形学与科学可视化数学，且均可由框架承担。**

- **AI 感知（摄像头识别路面/障碍物）**：本项目是"参数→行驶物理→真实投影"，
  没有 ADAS 传感链路，引入 CV 模型（YOLO/CNN 等）无需求、无数据、无验收标准。
  除非未来做 CARLA 传感器仿真才重新评估。
- **图形学数学（渲染层，框架自带，无需自研模型训练）**：
  PBR（Cook-Torrance BRDF、GGX 分布、Fresnel-Schlick）、ACES 色调映射、
  透视相机 + 四元数 slerp、IBL/软阴影；车漆 clearcoat 用 glTF KHR 材质即可
  （`car-data/models/ToyCar.glb` 已是 CC0 PBR 测试资产）。
- **科学投影（真正属于"本项目"的视觉数学，需自研）**：
  g-g 图（纵/侧加速度包络）、四轮载荷条形/向量场、μ 椭圆与当前工作点、
  不足转向特征线、横摆/侧倾/俯仰时间历程、路面 DEM 网格 + 坡度着色。
- **音频（可选，简单函数）**：发动机转速谐波合成；轮胎滑移量→音量/频率映射。
- **架构约束（沿用仓库规则）**：UI 只消费不可变快照（immutable snapshots），
  渲染层不得持有可变求解器状态；科学录制与显示缓冲分离。

## 13. Chrono 原生能力对照（复用 vs 自研判定）

| 能力 | Chrono 状态 | 动作 |
|---|---|---|
| Pac89/Pac02/TMeasy/TMsimple/Fiala/LuGre/FEA 轮胎 | 原生（已核实） | 复用 |
| 刚性地形（高度图）/平地/颗粒地形 | 原生（FlatTerrain、GranularTerrain 已核实） | 复用 |
| 悬架/转向/传动多体模板 | 原生 | 复用 |
| 电池/热/再生融合 | 无 | 自研（§5） |
| ABS/ESC/TC 控制逻辑 | 无（仅有驾驶员输入接口） | 自研（§1–2） |
| MF 6.2 完整版 | 商业授权 | 不引入，用 Pac02/TMeasy |
| K&C 查表/衬套/防倾杆 | 部分原生 | 按需自研（§3） |

## 14. 引入优先级建议（按里程碑）

- **P0（M0）**：§1 液压/制动扭矩/EBD、§2 齿条+Ackermann、§9 指标、§12 科学投影
- **P1（M1）**：§3 K&C 简化、§4 差速/扭矩矢量、§5 电池+电机热、§8 路面谱+侧风、
  §7 TMeasy/LuGre（Chrono 原生）、§11 驾驶员
- **P2（M2）**：§1 ABS 完整、§6 胎温/制动热、§10 辨识与敏感性、§9 ISO 2631
- **P3（后期/研究）**：§7 FEA 轮胎、水滑、§10 贝叶斯不确定性

## 15. 来源

- Gillespie《Fundamentals of Vehicle Dynamics》（§9 稳态指标、K&C）
- Rajamani《Vehicle Dynamics and Control》（§1 ABS/§11 驾驶员）
- Pacejka《Tire and Vehicle Dynamics》（§7 MF 家族）
- Rill & Arrieta Castro《Road Vehicle Dynamics》（§5/§7 TMeasy；Chrono 实现即出自其公开算法）
- ISO 8608（路面谱）、ISO 2631-1（平顺性）、MIL-F-8785C（阵风谱）
- Project Chrono API 文档（§13 复用判定，已核实）
