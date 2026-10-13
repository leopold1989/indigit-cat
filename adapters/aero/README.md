# AeroMap 导入适配器（W1 D4）

**状态：导入与校验保留通用六分量能力（`aero.*`）；REQ-004 / DES-001 新增显式 opt-in 扩展平面接线（Fx/Fy/CG Mz）。Gemini 3.8 Flash/high 基于实际改动独立复核，无阻塞接线缺陷；始终 unvalidated。导入成功 ≠ CFD/风洞验证。**

- 领域契约：`include/vehicle/aero.hpp`、`src/aero.cpp`（纯 C++，无 I/O、无 Qt）。
- 适配器：`aero_import.hpp/.cpp`，只用标准库解析 `schema=aeromap-1` 文本（`key=value` 头 + `[table]` CSV）。
- 示例：`examples/assumed-demo.aeromap`，`provenance=assumed`，手写示意数值，**不是** CFD、风洞或厂家数据。
- 平面夹具：`examples/assumed-planar.aeromap`，2×2×2 常系数、`r.z=0`、姿态有效域仅 0，
  `provenance=assumed`；只是手写软件集成夹具，**不是车辆数据**，只允许显式 exploratory 应用策略。
  原六分量示例仍可通用导入，但含非零不支持分量，扩展动力学会拒绝它。

## 契约要点

| 项 | 规定 |
|---|---|
| 单位 | 必须写 `units=SI;speed=m/s;angle=rad;length=m;area=m2;coefficients=dimensionless`，缺失或不同即拒绝 |
| 坐标系 | `BODY_X_FORWARD_Y_LEFT_Z_UP`（领域系）或 `SAE_X_FORWARD_Y_RIGHT_Z_DOWN`；后者在适配器中用 `R=diag(1,-1,-1)` 转换系数、参考点，`β→−β` 并重排轴；其他坐标系拒绝 |
| 系数 | `Cx,Cy,Cz,CMx,CMy,CMz`，作用在车上的有符号力/力矩；`F=q·A·C`，`M_ref=q·A·L·CM`，`M_CG=M_ref+r_ref×F`，`q=½ρ|v_rel|²`，`v_rel`=车相对空气 |
| 查表轴 | 车速 `|v_rel|`、气动侧偏角 `β=atan2(v_rel,y, v_rel,x)`、离地高度；三线性插值；每轴 ≥2 个严格递增节点，网格必须完整且无重复 |
| 姿态 | 声明 `pitch_valid_rad`/`roll_valid_rad`；当前无姿态轴，扩展需新版 schema（ARCHITECTURE §6.3） |
| 有效域 | 科研模式越界抛 `std::domain_error`（不外插）；探索模式夹到边界并返回逐轴警告位 |
| 来源/哈希 | `provenance` 五级之一、`source_reference`、`quality_evidence_reference`；导入时对原始字节计算 FNV-1a 64（标识，不是加密认证） |

## 与现有侧风模型的关系

`ExtendedConfig::crossWindDragAreaM2=1.6` 仍是显式 `assumed` 常量，侧向力作用于 CG、无直接横摆力矩，横摆动力学归线性横向层。
无图路径仍使用这个代理。显式装载地图后，地图 Fx **替换**纵向 `dragAreaM2 + roofDragAreaM2` 阻力，
地图 Fy/CG Mz **替换**侧风代理；不叠加、不重复 `bodyWrench` 的一次 `r×F`。
CFD 只在离线生成 AeroMap，绝不在物理步内运行。

## 平面消费与记录（REQ-004 / DES-001）

扩展消费方（不是通用导入器）在构造前检查**整个转换后网格**：
`Cz/CMx/CMy` 必须精确为 0，pitch/roll 有效域必须 `[0,0]`。
`r.z!=0 && Cy!=0` 或 `r.z!=0 && Cx!=0` 也拒绝（含下溢乘积），诊断节点、分量与参考点。
没有垂向、侧倾、俯仰或六自由度求解，也没有升力到轮胎/轮荷的反馈。

共享 `vehicle_application` 完成一次导入、来源许可、消费验证与冻结：
绝对 UTF-8 路径、解析原始字节 SHA-256（并与 `sha256File` 比对）、16 位十六进制 FNV-1a64、
同次解析的 schema、显式 policy 和有限 SI ride height。
Scientific 拒绝 assumed/estimated 与越界；Exploratory 显式警告，逐轴夹紧位进入 CSV。
缺参、坏文件、不支持分量、域/求解/写盘失败不回退代理或写成零载荷成功。

相对风使用 `ux=vx-wind*cos(heading)`、`uy=vy+wind*sin(heading)-crosswind`，
质心车体速度不含横摆叉乘。`U=hypot(ux,uy)`；非零时 `beta=atan2(uy,ux)`。
精确零风不查表、不调用 atan2，wrench 精确零；beta 数值槽 0 附 `beta_defined=0`，并非定义了零角。
零风也不能绕过装载/来源/高度/兼容性验证。

分区算法保留 DP5(4) 纵向与 RK4 横向：纵向阶段保持上一**公开** vy/heading；
横向区间常输入取候选 vx 与该保持值；最终公开风/力重新按公开 vy/heading 求值。
CSV 分别记录瞬时值、保持输入、保持终点值及实际区间 Fy/Mz，不能混称平均载荷。
低于 0.5 m/s 不推进横向、不回退代理；仍记录瞬时 Fy/Mz，实际区间侧向输入 0、原因 1。
t=0 无区间原因 2。气动功只用 DP5 阶段积分 `Fx*vx`，不含 Fy*vy 或 Mz*yaw。
全部候选、能量、热、位置、换挡与计数只在完整检查后提交；失败仅改变运行状态。

有图版本：CSV `longitudinal-slip-thermal-aeromap-1`，
模型 `assumed-fixed-split-slip-thermal-aeromap-v0.1`，清单 `vehicle-experiment-manifest-2`。
无图版本/列义及 schema1 清单不变。重放先核对 CSV 字节数/SHA，再核对地图完整字段、options、
原始 SHA/FNV/schema/来源和构建设置，逐列比较全部新旧列（≤1e-6），不重新授权或验证车辆。
13 个新增选择器覆盖 A1–A12 与分区步长细化；结果只说明软件接线，不是气动精度证据。
