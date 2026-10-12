# AeroMap 导入适配器（W1 D4）

**状态：导入与校验已实现并有 CTest（`aero.*`）；尚未接入任何物理步。导入成功 ≠ CFD/风洞验证。**

- 领域契约：`include/vehicle/aero.hpp`、`src/aero.cpp`（纯 C++，无 I/O、无 Qt）。
- 适配器：`aero_import.hpp/.cpp`，只用标准库解析 `schema=aeromap-1` 文本（`key=value` 头 + `[table]` CSV）。
- 示例：`examples/assumed-demo.aeromap`，`provenance=assumed`，手写示意数值，**不是** CFD、风洞或厂家数据。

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
未来接入 AeroMap 时必须**替换**该代理量而不是叠加；CFD 只在离线生成 AeroMap，绝不在物理步内运行。
