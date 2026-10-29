# 物理模型与空气动力：真实性状态（PHYSICS_AERO_STATUS）

> 本页状态表按原基线保留。后续已有悬架和接触组件源码与测试入口，不能据此推断默认桌面接线或科学验收；具体执行边界见[当前状态](CURRENT_STATUS.md)。

> 阅读范围（2026-10-18）：本轮只纠正源码能力和数据获取描述，**下表“真实性”状态列及历史测试记录保持原文**，不新增科学结论。历史“通过”仅限当时测试范围；最新源码执行边界见 [EVD-009](evidence/EVD-009.md)。循环原件 O-004/O-006 已取得，完整性/身份/方法仍待核准；“真实性”栏中的旧下载待办按此说明读取。

回答："目前的汽车物理模型与空气动力到底有多真实？"
结论一句话：**方程与数值实现是真的、可测的；但参数是假设的，模型是降阶的，气动是近似的，气流动画纯属显示。**
没有任何整车实测对照，因此**当前不构成科学有效的车辆模型**。

## 1. 分级口径（与 PRD/ARCHITECTURE 一致）

- `official_spec` / `measured` / `calibrated` / `estimated` / `assumed`：参数来源。
- 验证状态：**解析自检** ≠ **科学验收**。当前所有科学验收项基本处于"已有解析测试"或"阻塞"。

## 2. 动力学

| 方面 | 现状 | 真实性 |
|---|---|---|
| 自由度 | legacy 为纵向 1 维；extended 为前后聚合轴组纵向 + 可选线性横向/横摆、航向与世界 XY 轨迹。“真实性”栏的早期无横摆描述不适用于已接入的侧向层（见下行） | 降阶。无横摆、无垂向、无侧倾/俯仰 |
| 载荷 | 准静态纵向载荷转移（`wheelbaseM/cgHeightM/frontStaticLoadFraction`）+ 准静态**侧向**左右轮荷分配（`frontTrackM/rearTrackM/frontRollStiffnessFraction`），均 assumed | 侧向分配仅为诊断/域检查，不改变轴附着预算；无载荷敏感性与动态侧倾 |
| 悬架/接触 | 无 | 无空间约束、无真实悬架 |
| 轮胎 | 假设滑移律 `μ Fz·tanh(C·κ/…)`，热反馈 | **不是**标定 Pacejka；系数 assumed |
| 横向 | `vehicle::lateral` 线性二自由度自行车模型，**已接入扩展模型**（接受步耦合、界面转弯/侧风场景、CLI/CSV） | 解析正确、`extended.lateral_turn` 通过；参数 assumed，未与实测比对（见 `LATERAL_MODEL.md`） |
| 数值 | 隐式中点 / DP5(4) 自适应，接受步原子提交 | 实现可测；分段点收敛显式未验证 |
| 循环能量计算（轮端，未接入效率，未验证） | `vehicle::cycle` + `adapters/cycle`：线性速度插值、功率过零分段精确积分、原文件 SHA-256；独立 CLI 模式，未接入已有仿真 | 合成夹具与解析/格式测试；不含效率、实际再生策略或 EPA 5 循环修正，导入/计算 ≠ 车辆验证；真实数据待 O-006/O-004 |
| 参数 | 官方标签已入库，真实工程参数仍有 missing、尚未接入动力学；见 [BASELINE_PARAMETERS](BASELINE_PARAMETERS.md) | **未冻结** |

## 3. 空气动力（气动模型）

| 方面 | 现状 | 真实性 |
|---|---|---|
| 阻力 | `F = −½·ρ·(CdA)·(v−v_wind)·|v−v_wind|`，纵向一维 | 二次阻力形式正确，但参数 assumed |
| 迎风面积 | legacy `dragAreaM2=0.65`；扩展加权 `+roofDragAreaM2` | **假设值**，非实测 CdA |
| 空气密度 | 标准大气压强/温度→密度 | 近似，未含真实湿度 |
| 风 | 平路 legacy 纵风沿 +X；无图 extended 使用纵向代理及车体 +Y 侧风，映射路径按航向旋转世界风；恒坡路径使用道路切向约定，见 [ROAD_GRADE_MODEL](ROAD_GRADE_MODEL.md) | legacy 无侧风侧向力 |
| 升力/俯仰/侧倾力矩 | 当前动力学不消费 Fz/Mx/My；可选平面图的 CG Mz 另见 AeroMap 行，旧总括不适用于该项 | 不做下压力/气动力矩 |
| 侧风 | 扩展模型：`F_y=½ρ·crossWindDragAreaM2·w|w|` 作用于 CG（`crossWindDragAreaM2=1.6`，assumed），横摆归横向层 | 假设代理量，非 Cy 实测 |
| AeroMap 导入与可选平面消费 | `adapters/aero` 保留六分量导入/坐标/参考点校验；REQ-004 显式 extended 接线替换 Fx/Fy 并施加 CG Mz，拒绝不支持分量；科研查表拒绝域外 | 软件接线与记录/重放已测、经独立代码复核；**无真实图谱或车辆气动验证**；示例表 assumed |
| CFD 耦合 | 无；CFD 通路仅"能跑"，未生成气动图谱 | 蓝图，未实现 |

结论：默认气动为纵向二次阻力与假设侧风代理；显式平面 AeroMap 可替换 Fx/Fy 并施加 CG Mz。真实六分量图谱、升力/俯仰/侧倾反馈与整车气动验证仍缺；手写示例图不补足这些缺口。渲染质量不证明气动精度。

### REQ-004 / DES-001 可选接线说明（工程复核完成，科学状态不变）

新增显式 extended AeroMap 路径，**只替换**代理 Fx/Fy 并施加关于 CG 的 Mz，不是六自由度。
无图公式与默认会话不变。六分量导入器仍通用；扩展消费方严格装载拒绝
非零 Cz/CMx/CMy、r.z 诱发 roll/pitch、以及非仅 0 的姿态有效域。
手写 `assumed-planar.aeromap` 仅是软件夹具；原六分量 assumed 示例不兼容该消费方。
Scientific 应用策略拒绝 assumed/estimated；探索必须显式告警，所有成功结果仍 unvalidated。
新增 SHA-256/FNV/schema/policy/height 冻结与重放核查不是数据真实性认证。

地图相对风按公开车体 vy/heading 旋转世界纵风；零风精确零 wrench、beta 定义位为 false，
配置验证仍执行。分区 DP5 阶段保持上一公开 vy/heading，RK4 取保持终点常量输入；
公开瞬时载荷按最终公开状态重算，CSV 同时记录实际区间输入，不能把两者混为一体。
低于 0.5 m/s 明确记录横向载荷未施加，无代理回退；气动功仍仅 Fx*vx 阶段积分。
失败候选不提交横向、位置、能量、换挡或计数，只改变运行状态。
保持耦合、线性轮胎、插值折点与 beta 分支限制仍在；没有真实图谱、CFD/升力反馈或整车精度结论。
上述接线说明不改变本文件科学状态列、既有车型参数或冻结验收门槛。
Gemini 3.8 Flash/high 已读取实际 diff/status 与新增文件，未发现阻塞接线缺陷；手写图不等于车辆验证数据。

## 4. 气流粒子动画

早期 `src/vehicle_scene.cpp::drawAirflow` 用相对风速驱动解析流线**显示**（后续烟流/腔体/相机源码见 [七轮交接](../tools/design-review/seven-round-handoff.md)，显示边界不变），不参与任何力计算，
也不代表 CFD 流线、压力场、边界层或温度场。动画使用**接受步位移**（`position - air·time`），
暂停/回放确定，不使用渲染帧数或墙钟。会让画面更好看，但**零物理真实性**。

## 5. 已具备的验证（仅解析/软件层）

- 原有 CTest 53 项（13 physics、14 extended、10 CLI、6 lateral、3 aero、3 params、4 cycle）：匀速/恒加速解析、滑行能量、制动/静止、顺风符号、收敛、确定性、非法配置、生命周期、
  纵向载荷转移（`extended.load_transfer`）、侧向接入（`extended.lateral_turn`）、侧向载荷转移（`extended.lateral_load_transfer`）、
  能量/功率关系、附着预算、双动力、失败原子性、CLI 导出、横向 6 项、AeroMap 导入契约 3 项、
  实验清单往返/重算复现/写盘失败（`cli.manifest_roundtrip`、`cli.replay_determinism`、`cli.write_failure_explicit`、`cli.replay-export`）、
  基线参数/来源/缺失拒绝（`params.*`）、循环轮端能量解析及导入拒绝（`cycle.*` 4 项）与 CLI 计算/错误路径（`cli.cycle-energy`，新增共 5 项）。
- 这些只证明"测试工况下软件与简化模型的性质"，**不等于整车科学验收**。
- REQ-004 新增 13 项：解析/单一拥有者/域与自由度拒绝/零风/失败原子性/分区细化/新清单重放与篡改/CLI 组合/完整记录/未验证声明；总计 **66 项，本机 Windows 66/66**。

## 6. 要变得"真实"需要什么（摘要，详见 `NEXT_STEPS.md`）

1. 冻结基线身份与官方/实测参数（整备质量、轴距、重心、惯量、CdA、轮胎曲线）。
2. 纵向→横向/垂向耦合；载荷转移；真实悬架/接触（Chrono 后端）。
3. 非线性/标定轮胎（Pacejka 或数据驱动）。
4. CFD 生成并导入气动图谱（含侧风侧向力、升力、力矩），再接入动力学。
5. 用授权试验数据做整车验证（≤5% 标量误差门槛）。
