> HISTORICAL SNAPSHOT / 历史原文：`docs/RWD_MODEL.md` @ `8752261`. [归档说明](../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# DES-003 后驱定挡代数与 S0 纯工况桥接

本模块实现已批准的 **独立 std-only 工程切片**，承接 REQ-005 / DES-002 S0。
源码为 `include/vehicle/rwd.hpp`、`src/rwd.cpp`，测试为 `tests/rwd_tests.cpp`。
所有结果仍为 `unvalidated`，合成夹具不是车型参数或实车验证；完整动态 S1 尚未完成。
默认 extended、Qt、生产 CLI、CSV/manifest 均未接入或改变。

## 1. 冻结模型、端口与来源

`FixedRwdModel` 构造时验证并冻结定义副本：固定挡标签及来源、挡比 g、主减速比 f、
两向效率、实际轮速能力，以及适用身份、模型版本、配置实例标签和来源策略。
`G = g*f` 必须有限且正；`g,f>0`，`0<eta<=1`，没有默认效率、可配置效率下界或换挡接口。
改挡位/比例需要新建模型，不代表运行中换挡。

内部 SI，车体右手 Z 上、X 前、Y 左。`TransmissionInput` 为具名正轴线；
`RearAxleCombined` 为后轴两轮合计前进正转（约车体 +Y）驱动/发动机制动端口。
不含摩擦制动、滚阻、接触反力，不施加三维载荷，不假定输入轴实际空间方向。
前轴本传动转矩精确为 0，不表示前轴其他力为 0。
无传动惯量、弹性、空载旋转损失、差速器动力学、变矩器或离合器滑移。

查询只能给实际后轴轮速和 `variant<ShaftTorque,RearTorque>` 中的一个转矩权威。
不存在车速 v、半径 R、前轴轮速、第二轴速/转矩或独立功率覆盖字段。
能力仅来自冻结定义：`ActualWithSlip` 或 `ExplicitNoSlipConstraint`；
`Unknown`、`DisplayOnly` 与非法枚举在构造时拒绝。能力标签不认证调用方数据真实性。
不接受通过 v/R 或演示 35/65 加权轮速补值。

复用 fuel 的 `Metadata` / `SourcePolicy`；唯一内部 helper
`vehicle::fuel::detail::validateMetadata` 提取自原 S0 校验，不复制元数据函数。
仍逐项检查来源、单位、五类 provenance 和适用身份；科学来源策略拒绝 assumed/estimated。
来源引用、许可和 dataIdentity 字符串均不是认证。三种身份分开：
适用对象、数据/模型版本、冻结配置实例；版本与实例标签不必跨模块相同，
相同字符串标签也不证明同一冻结实例。

## 2. 固定运算顺序与数值域

`omega_shaft = G*actualRearWheelOmega`。轮速有限且非负；方向严格由权威转矩符号决定，
负零也为 Zero，不从可能下溢的功率判断方向。
轮速为 0 且转矩为 0 是合法机械零端口；轮速为 0 且非零转矩拒绝
`UnsupportedStaticLoadedPort`，不模拟起步/堵转。

| 方向 | 轴端权威，解析后轴 | 后轴权威，解析轴端 |
|---|---|---|
| Drive | `(etaD*Ts)*G` | `(Tr/G)/etaD` |
| Backdrive | `(Ts/etaB)*G` | `(Tr/G)*etaB` |
| Zero | 两端转矩 0 | 两端转矩 0 |

括号即执行次序。每个必需中间乘积/商必须有限；非零输入结果舍入为 0 明确失败。
不因另一种重排可成功而临时改算法，也不先计算 `G*Ts` 导致本可避免的溢出。
非零、有限次正规值允许，未启用 FTZ/fast-math。

记录 `Ps=Ts*omega_shaft`、`Pr=Tr*omega_rear`、唯一 `loss=Ps-Pr`。
Drive 输入/输出为 Ps/Pr；Backdrive 为 -Pr/-Ps。
报告效率只从记录功率计算：Drive 为 Pr/Ps，Backdrive 为 Ps/Pr；
不再扣损，输入效率与报告效率字段分开。Zero 的两效率字段缺席，不除零。
两向配置效率的完整元数据仍保留在冻结定义中。

损失为负或非有限明确失败，不 max/clamp/epsilon。
活动方向 eta<1 而 loss 舍入为 0 拒绝 `NumericallyUnresolvedLoss`；
eta=1 时要求两端记录功率完全一致，否则以 `NumericallyUnresolvedLoss` 拒绝，包括负残差。
这是公开的保守 **数值可表示域限制**，不是新物理验收门槛。
可表示的非零次正规损失不因数值小而拒绝。

## 3. 纯 fuel bridge

`RwdFuelBridge` 持有两个模型的副本，模型定义由只读共享副本冻结；
构造时要求适用身份和 SourcePolicy 一致。
`evaluate` 每次从原始 `MechanicalQuery` 重新解析，不能接受调用方拼出的解析结果。
结果携带完整只读机械配置、原始查询值副本、解析端口/方向/比例/效率、
生成的 `ExplicitOperatingPoint` 和原 S0 `FuelEvaluation`。
工况标成 measured 不会抹掉 assumed 机械来源；不可用燃油也保留机械元数据。
返回值是调用方独立值副本，不是提交权限或可编辑模型状态。

- FiredCoupled / Overrun：发动机速度与输入轴速度等于解析轴速。
  已有怠速时接合低于怠速拒绝 `UnsupportedSubIdleCoupling`，不取怠速地板。
- DecoupledIdle：解析轴端转矩必须为 0，发动机为声明怠速；
  输入轴仍保留实际解析转速，不把发动机断开解释成传动空挡。
- 缺怠速时不编造断开发动机转速；完整调用方工况的该项缺失报告
  `MissingIdleSpeed`，其他缺工况仍保留 S0 的 `MissingOperatingInput`。
  所有已给字段先经原 S0 校验。

传给 S0 的 `shaftTorqueNm` 始终是 Ts，**绝不是**附件调整后的 Tengine。
只调用原 `FuelModel::evaluate`，不复制 BSFC/idle/DFCO 或发动机除速计算。
S0 唯一附件路径为 `Pe=Ps+Paccessory`、`Te=Pe/omega_engine`；
不再削减后轴转矩、不额外扣效率、不再加第二份燃油。
机械 Zero 或 Backdrive 不自动意味着 0 燃油；附件可使发动机功率转正，
是否可用、走哪分支仍由显式模式及原 S0 地图/规则严格决定。

## 4. 试算与尚未支持

resolver / bridge 完全纯求值，不扣油、不推进时间/挡位/历史，不新增 ledger。
调用方固定同一 bridge，将结果工况交既有
`FuelLedger.makeHeldTrial` / `commit` 测保持区间；接受前多次求值、失败或丢弃 trial 无副作用。
S0 ledger 只校验自身燃油冻结实例/拥有者/代次，**没有机械配置联合事务**，
也不保存全部机械来源。需要由调用方另外保留完整桥接结果，不能只存 S0 来源后声称机械链完整。
提交前换机械配置再宣称联合动态事务不被支持。

不增加 solver、不接 extended 阶段求积；保持区间不推广成动态起点/端点采样积分。
未来动态接入须同一真实阶段权重积分燃油/附件/损失并参与误差控制，
公共步最终一次提交。车辆质量/燃油化学能闭合未支持而非 0。
真实挡比、双向损失/域、轮速测量/能力、怠速/DFCO、附件、BSFC 和独立验证数据仍缺失；
不填基线或 EPA 候选，不宣称完成整条 REQ-005 或整车 ≤5% 验收。

## 5. 合成测试与可执行检查

DES-003 oracle：g=5/4、f=4、G=5、etaD=etaB=7/8、实际后轴 25 rad/s。
Drive：Ts=48、Tr=210、Ps=6000、Pr=5250、loss=750；
Backdrive：Ts=-42、Tr=-240、Ps=-5250、Pr=-6000、loss=750。
两方向分别测两个权威及逆解。报告效率 7/8，前轴本传动转矩 0。
S0：idle=67、附件=425 W、350 K、417 g/kWh，Drive Pe=6425 W、Te=51.4 Nm，
rate=`0.417*6425/3600000` kg/s；保持 2 s，附件 850 J。
以上全为 assumed 数学夹具，归一化误差 ≤1e-10，SI 物理尺度事先固定 1；
严格域、来源、枚举、可用性精确判断，次正规可表示性直接精确检查。

新增 CTest `rwd.*`：`drive_authorities`、`backdrive_authorities`、`slip_capability`、
`strict_configuration`、`strict_query`、`numeric_extremes`、`loss_resolution`、
`metadata_policy`、`source_freeze`、`bridge_oracle`、`bridge_zero_idle`、
`bridge_dfco_unavailable`、`bridge_strict_domain`、`held_atomicity`。
另运行全部原 `fuel.*` 回归及全树 `format-check`。
Windows 使用现有 V: 映射，在 `V:\` 运行（预设提供 GCC_EXEC_PREFIX / PATH）：

```powershell
.\tools\.venv\Scripts\cmake.exe --preset windows-mingw-debug
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target vehicle_rwd_tests vehicle_fuel_tests
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^(rwd|fuel)\.'
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
```

这些命令只构建/检查独立切片，不运行生产入口或现实车辆验证。独立复核须由父协调器
取得实际 diff/status 后另行完成；实现者自查和 CTest 不是独立复核。
# 工程交付记录

2026-10-13：新增14项rwd检查，修复前完整Windows构建/部署92/92、format-check0。Grok跨家族实际diff/status复核发现零轮速缺模式错误；已修正并补0/-0用例，修复后rwd目标构建、14/14与format-check0，独立修复复核确认阻塞已解决。完整92项未在该修复后重复执行。该结论不认证车型数据或动态动力总成接入。
