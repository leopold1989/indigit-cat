> HISTORICAL SNAPSHOT / 历史原文：`docs/FUEL_MODEL.md` @ `8752261`. [归档说明](../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# 独立燃油模块：REQ-005 / DES-002 S0

本实现仅为批准的 **S0 std-only 领域模块与合成测试**，不连接 extended、Qt、生产 CLI 或 manifest。所有现实车辆参数仍为 `missing`，不提供 330i 数字；现有默认行为不变。源码为 `include/vehicle/fuel.hpp`、`src/fuel.cpp`，针对性测试为 `tests/fuel_tests.cpp`。

执行成功、来源策略许可和科学验证是三回事：本模块所有可用结果与账本快照均为 `ScientificValidation::Unvalidated`。通过 CTest 不代表整车验证，不关闭 REQ-005 A1–A12 整体，不解除授权数据、方法冻结或 ≤5% 科学门禁。

## 1. 内存 API 与缺失

命名空间 `vehicle::fuel`：

- `FuelModelDefinition`：显式配置标识、适用身份、`SourcePolicy`、可缺失的怠速参数、BSFC 图、独立怠速图、DFCO 规则。只有 BSFC 一条正功率消耗路径；没有 φ、效率或热值反算接口。
- `FuelModel(definition)`：验证所有已提供的字段，冻结按值副本。复制模型共享同一不可变配置身份；重新构造模型（即使公开标识相同）是另一个配置实例。
- `ExplicitOperatingPoint`：时间、模式、发动机/输入轴转速、输入轴转矩、温度、来源、附件和 DFCO 控制输入均显式提供。必需字段用 `optional` 表示缺失，不能继承演示值。S0 挡位、传动比、效率与换挡上下文一律 `not_applicable`，不计算这些量。
- `evaluate(point)`：纯求值，返回 `variant<UnavailableFuel, AvailableFuel>`。不可用分支只有原因，没有可读取的默认燃油数值；可用分支带有限燃油率、机械站点、分支、使用的来源及 `unvalidated`。
- 缺字段/地图/适用 DFCO 是诊断不可用；已提供但损坏的配置、元数据、来源、单位、非有限值或非法模式以 `invalid_argument` / `domain_error` 明确失败。正功率及怠速图域外是异常，探索也不允许外推或钳位。调用方必须处理异常/不可用，不能替换为上次结果或 0。

来源枚举只接受 `OfficialSpec / Measured / Calibrated / Estimated / Assumed`，分别对应契约五类。`Scientific` 来源策略拒绝 estimated/assumed，包括输入点、附件、控制和初始燃油的来源；`Exploratory` 必须显式选择。不提供升级科学验证的 API。即使声明 measured/official，也只是结构许可，不鉴定来源真实性或授权证据。

`Metadata` 要求非空的来源引用、模型版本、适用身份、原单位、SI 单位、提取日期、许可状态、不确定度描述和数据身份。适用身份须与定义一致；怠速图转速须与已提供的怠速参数一致。数据身份是调用方声明的标识，不是经过文件验证的哈希，更不认证真实性/许可。原单位可记录边界单位，但内存数值及 `siUnits` 必须符合下表；S0 不做文件导入或单位转换。

| 对象 | `siUnits` 精确声明 |
|---|---|
| 怠速参数 | `rad/s` |
| BSFC 图 | `rad/s;N*m;K;kg/J` |
| 怠速图 | `rad/s;W;K;kg/s` |
| DFCO 规则 | `rad/s;W;K;1` |
| 工况点 | `s;rad/s;N*m;K` |
| 附件 / DFCO 控制 / 初始燃油 | `W` / `1` / `kg` |

## 2. 机械站点与分支

所有量 SI；具名轴线正方向由输入端口声明的正转方向决定，正转下正转矩输出功率，负转矩吸收功率。S0 不施加任何力/转矩，不推导接触 `F*v` 或实际后轴速度。

只接受 `ExternalCrankshaftMechanical` 附件：

```
P_shaft = T_shaft * omega_shaft
P_engine = P_shaft + P_accessory
T_engine = P_engine / omega_engine
```

附件有限非负，显式 0 合法，缺失不可用。化学附加或独立通道明确 `UnsupportedAccessoryOwnership`，不以零或效率替代。BSFC 站点固定为 `EngineBrakeOutputBeforeExternalAccessories`：净机械输出、外部机械附件扣除之前；不再追加附件燃油或内部摩擦。

| 模式 | 规则 |
|---|---|
| `FiredCoupled` | 发动机与输入轴转速严格相等且不低于声明怠速。仅正发动机功率/转矩调用 BSFC：`fuelRateKgS = bsfcKgJ * P_engine`。零/负功率不可用，不自行转 DFCO。 |
| `DecoupledIdle` | 发动机严格等于声明怠速、输入轴转矩为 0；断开轴可独立旋转。按附件功率在独立怠速图中线性插值 kg/s，附件使发动机功率为正也不走 BSFC。 |
| `Overrun` | 接合且不低于怠速。必须严格高于怠速、发动机功率非正，并在显式规则的转速/功率/附件/温度域和节气门条件内，才有 `ExplicitDfco` 标记的精确 0。等于怠速、控制缺失或无适用规则均不可用。 |

接合低于怠速明确 `UnsupportedSubIdleCoupling`；不 `max(idle,speed)`、不自动断开、不制造离合器滑移。

BSFC 图是严格递增正转速/正转矩矩形网格，节点有限正 kg/J，布局 `[speed][torque]`，域内双线性插值。单节点轴只支持该轴精确节点；两个单节点只支持该点。怠速图轴为非负附件功率，节点有限正 kg/s。图均声明温度域。所有边界使用严格 double 比较：精确边界允许，`nextafter` 的域外点拒绝，不使用 epsilon 吸附。DFCO 域外表示无适用规则而非断油。

## 3. 保持工况 trial 与接受账本

`FuelLedger(model, InitialFuel, requiredModes)` 是单一状态拥有者，不可复制/移动。初始化要求有限非负的显式时间、燃油存量及来源，并要求显式非空、无重复的模式集合及其所需怠速/地图/规则。只请求怠速或 DFCO 不要求无关 BSFC；请求全部模式而缺图则初始化失败。每个 interval 的必需输入仍须在 trial 提供，缺失不能生成成功样本。

```
auto trial = ledger.makeHeldTrial(point, endTimeS);
// point 的全部工况与控制在 [point.timeS, endTimeS] 保持不变
// 丢弃 trial = 拒绝；无副作用
ledger.commit(trial);
auto snapshot = ledger.snapshot(); // 按值的独立快照
```

`deltaFuelKg = fuelRateKgS * dt`，`deltaAccessoryEnergyJ = accessoryPowerW * dt`。这是保持工况的积分，不是任意动力学的起点采样法或求解器阶段求积。状态保存配置标识、generation、接受时间、初始/剩余/累计燃油、附件累计能量、最后接受工况/分支/来源、覆盖状态与 `unvalidated`。覆盖只表示从初始时间起全部已接受的保持区间完整，不意味着未来运行完成。

候选只由账本私有构造，所有成员私有，接口只读；调用方不能设置数值或拼装任意候选。候选携带账本身份、共享冻结配置身份、base generation 和时间区间。提交再次从冻结配置/原点求值和计算增量，检查同账本/配置、当前 generation、起始时间严格等于已接受时间、有限且严格推进的终点、完整可用及库存/累计量合法。重复、stale、跨配置、其他账本提交全部拒绝；公开配置标签相同也不能绕过实例身份。

所有检查及下一不可变状态的分配完成后才一次发布；异常保留所有接受字段，包括来源、工况、分支和 coverage。数值乘积/累计溢出、下溢为伪零、累计增量被舍入吞没或燃油耗尽都明确失败；不钳位负存量。精确消耗到零可接受，下一非零消耗失败。没有默认无限油箱，不将不可用区间计作 0。

## 4. 针对性测试与范围

新增 CTest：`fuel.hand_oracle`、`fuel.bilinear`、`fuel.strict_domain`、`fuel.idle`、`fuel.dfco`、`fuel.unavailable`、`fuel.metadata`、`fuel.invalid_input`、`fuel.held_atomicity`、`fuel.candidate_identity`、`fuel.failure_atomicity`、`fuel.initialization`。

合成 fixture 明确 assumed，与车型参数无关。DES-002 手算点：怠速 67 rad/s、轴速 125 rad/s、转矩 48 N*m、附件 425 W、BSFC 417 g/kWh、保持 2 s、初始 0.093 kg。独立 oracle：6000 W、6425 W、51.4 N*m、`0.417*6425/3600000` kg/s、其两倍燃油、850 J 附件能量。另有非常数二维节点/边/内部手算、单轴单点、严格 ULP 边界、独立怠速/断油、缺失/元数据/有限性、候选身份、重复接受和失败后全字段相等检查。数值 oracle 使用 REQ-005 预先固定 SI 尺度 1 和归一化误差 ≤1e-10；不是车型精度。

不实现 S1 后驱传动/双向损失或 S2 换挡/导入/清单重算/应用装配；无发动机动态惯量、启动/冷启动/启停、变矩器或离合器。车辆质量变化和燃油化学能**未支持，不是 0**；附件能量单独记账，不宣称发动机或整车能量闭合。不做收敛或整车对照结论。

2026-10-13 工程交付：Windows 完整构建/部署，78/78 CTest 与 format-check 退出0。Gemini 实现复核未返回结论；Grok 4.7/high 基于实际 diff/status，独立核对核心求值/事务代码及相关测试，核心范围未发现阻塞缺陷。来源真实性、文件/应用接入、未来传动及实车数据不在该结论内。
