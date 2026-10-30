# DES-004 / REQ-006：共享 DP5(4) 后驱动态燃油与生产记录

> 2026-10-30 阅读说明：下文“历史 BSFC 合同”中的“最小步 1e-12 s”已被末节“REQ-036-F04 / DES-030 任务 6：可表示短终段”取代。当前 [共享积分实现](../src/extended.cpp) 要求有限正步长使时间可表示前进且不越过边界，并无统一 `h<=1e-12` 拒绝规则；状态/求积/库存的非零增量丢失保护仍保留。历史 v0.1 与测试结果不代表当前运行身份或重新执行；现行身份见 [model_identity.hpp](../include/vehicle/model_identity.hpp)，跨模型入口见 [求解核心总览](design/SOLVER_CORE_OVERVIEW.md)。

## 2026-10-26：REQ-041 正功直接率增量

以下历史 BSFC 合同保留。新增 schema `vehicle-dynamic-fuel-config-2` 显式选择
`generic-rwd-epa-honda-l15b7-tier2-rate-v1`，模型版本
`exploratory-rwd-fixed-coupled-slip-direct-rate-v0.1`、CSV `dynamic-rwd-slip-direct-rate-1`、manifest3。
直接在规范化 kg/s 图上双线性插值，BSFC 与 directRate 互斥；仅 FiredCoupled，域外明确失败。
固定后驱实际轮速→轴端/附件→传动→接触/纵向运动→同 DP54 阶段燃油求积/原子库存提交已实现。
记录与 replay 依配置选择完整冻结身份；`identity::current` 保存合同副本，因此按版本值选择合同，不能比较地址。
旧 schema1 仍只接受合成身份，不放宽混合身份检查。

EPA L15B7 拼接图已用于本地窄域滚动，整车/控制/温度仍为 assumed；这不补齐 BMW/Tesla 真实参数。
2026-10-26 同源码构建的核心回归262/262、格式检查、三步长2秒滚动与3次原生重放已执行。
不支持新路径起步/怠速/换挡/循环油耗，化学能未闭合，实车验证 unvalidated，独立把关 pending。
来源/许可/具体构建绑定见 [POWERTRAIN-ROLLING-001](evidence/POWERTRAIN-ROLLING-001.md)，
复现入口见 [工具说明](../tools/powertrain_rolling/README.md)。

## 历史 BSFC 合同说明

本文件说明阶段 A 内存模型及下文阶段 B 生产配置/记录；不修改 DES/REQ 或科学状态。身份
`exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.1`。真实参数**缺失**，
整车、独立高精度时序对照、实时性能均 **unvalidated**。固定质量、开放
机械预算，不闭合燃油化学能、排气或发动机热。接触空间坐标仍未解决。

## 配置、边界与所有权

`DynamicFuelConfig` 是不同于 `ExtendedConfig` 的显式类型；从不转换成演示
配置。不支持起步、零轮速、倒车、换挡、断开、低于或等于怠速、动态曲轴、
发动机热/boost。阶段 B 支持显式生产 CLI/CSV/manifest/replay；
REQ-013 / DES-007 新增显式 Qt 动态导入，默认演示配置与默认会话保持原样。
新快照 `engineThermalAndBoostSupported=false`；发动机温度只指固定地图温度。
`config()` 对新对象拒绝；旧 CSV writer 对新快照拒绝。旧对象 fuel 是
`FuelNotSelected`，不是数值零。新成功燃油快照是不可变 `Available` 指针；
`UnavailableFuel` 类型无燃油数字。运行不可用直接失败，不发布成功样本。

动态快照 `gearIndexApplicable=false`，旧整数gear仅为演示索引占位，
不能读成真实1挡；实际固定挡标签与比值在冻结传动配置中。旧演示仍为true。

所有量 SI。车体 X 前/Y 左/Z 上，后轴正转约 +Y；输入轴为具名轴线。
前传动转矩零，但保留前接触、摩擦制动、滚阻及热。
净机械图站点 `EngineBrakeOutputBeforeExternalAccessories`，含内部损失，
不再追加拖曳图。每个真实阶段使用 **WR**：

```
omega = G*WR > explicitIdle
Tnet = bilinearMechanicalMap(omega, control, fixedTemperature)
Ts = Tnet - Pa/omega
bridge.resolveAndEvaluate(actualWR, ShaftAuthority(Ts), explicitMode, Pa)
```

桥接仍调用原 `rwd` resolver 和 S0 `FuelModel`；只在桥接加 Pa 一次，
实际有符号 Tr 进入共同轮轴方程。正向 `Dr=max(Tr,0)`，反拖
`Br=max(-Tr,0)` 互斥；这只是合法端口的符号分解，不是域钳位。
正交付 source 和 engineBrake 分属单一轮轴拥有者。轮端预算不再扣 Pa
或 transmissionLoss。地图节点/速度/温度/控制、接合、轮荷、燃油适用域
严格检查，不做 epsilon 吸附或域外缩步续算。

来源使用五类枚举。以下组来源适用于组内**每个明确字段**，组可用于
同一来源的合成配置，不代表可隐藏逐项缺失。来源声明不认证真实性。

| 组 | 显式量及单位 |
|---|---|
| chassis.base | m kg、R m、CdA m²、Crr/mu 1、duration/step s、control/brake 1、wind m/s |
| chassis 环境/轮胎 | ambient/road/optimal K、altitude m、pressure Pa、Ct J/K、I kg·m²、K N、regularization m/s |
| chassis 几何/横向 | wheelbase/CG/track m、前轴/侧倾份额 1、steer rad、crosswind m/s、sideCdA m²；lateral m kg、Iz kg·m²、a/b m、Cf/Cr N/rad |
| initial | arc/world位置 m、v/vy m/s、独立 WF/WR rad/s、轮角/heading rad、独立胎温/地图温度 K、yawRate rad/s |
| numerics | v/wheel/胎温紧域 m/s、rad/s、K；D 的 5 个对应 SI 尺度；maxStep s、fuelAtol kg、workAtol J、rtol 1、audit 显式布尔 |

chassis 组合 SI 标识为
`kg;m;m^2;1;s;K;m;Pa;J/K;kg*m^2;N;m/s;rad;kg*m^2;N/rad`，
initial 为 `m;m/s;rad/s;rad;K;rad;m;m/s;rad/s`，
numerics 为 `m/s;rad/s;K;s;kg;J;1`。库存、附件、地图、传动/挡标签/能力
分别使用原有独立来源；原始完整配置按值冻结在不可变快照中。
数值端口源标为 `estimated`，引用参数依赖的数值推导，**不标 measured**；
原始参数各自类别不变。只接受 Exploratory，不解除真实数据缺失。
Available 另有不可改写的 `modelVersion`/`integrationIdentity`、
`fixedVehicleMass=true`、`chemicalEnergyClosureSupported=false`、
`scientificValidation=Unvalidated`，固定质量/开口预算限制不仅在文档中。

## 同阶段积分、误差与公共事务

共享 `src/extended.cpp` 的一份 tableau、阶段生成、重试循环、公共提交，
通过最小模板 policy 区分 Demo/NewFixedRwdFuel；没有另一个 solver、
端点后处理或 `FuelLedger`。原 0–19 坐标及 Demo 运算顺序、尺度保持。
新增 20–25 是公共步局部积分：Fuel kg、Accessory J、TransmissionLoss J、
signed Shaft/Engine/RearNetWork J。内部接受累计，公共成功才加历史账本。
第七阶段纯求值，b5/b4 都使用全部真实阶段。

新槽误差为 `abs(h*sum((b5-b4)*k))/(atol+rtol*max(abs(y5),abs(y4)))`；
各槽显式分类。夹具固定 atolFuel=1e-13 kg、atolWork=1e-7 J、
rtol=1e-8；旧 0–19 仍使用既有容差。燃油误差不能被库存/历史累计稀释。
负 RK 中间局部积分只要求有限，**不钳位**；b4 不提交。
非负槽 b5 微段增量负则 `NegativeQuadratureIncrement` 策略减半，
与 embeddedError 共用最多 40 次重试、最小步 1e-12 s、每公共步
最多 100000 接受微段。域外、不可用、非有限、库存不足、丢失非零增量
直接失败，不用重试隐藏。非零 delta 下溢、加累计完全丢失、扣库存完全
丢失都拒绝；库存从不钳零。

内部所有候选、warning capture、积分和计数只存于公共步局部。最后横向、
世界位置、轮荷、端点地图、库存/累计/计数检查，以及燃油/审计数据所有
分配先完成；`ExtendedSnapshot` 的 move assignment 有 noexcept 静态检查，
再一起发布。调用方没有 candidate/commit API，不可伪造事务。
异常只改变 Failed 生命周期；原接受指针、位置、积分、燃油、挡位、
generation、warning 和计数不变。`advance(n)` 是 n 次公共事务。

`vehicle::app::runDynamicToMemory(config, capacity)` 属于共享 application
库；构造冻结真实 `ExtendedExperiment`，记录 t=0 和每个公共接受样本。
容量满/分配失败显式标 recording Failed，保留已实际执行的接受步；
execution 与 recording 分开，不能将积分 Completed 误读为记录完成。
求解失败 execution Failed、recording Incomplete。配置失败仍抛异常。
不是生产科学文件格式，不声明阶段 B 的哈希或重放完成。

容量耗尽时最后实际接受步保留在 `lastAccepted`，不在已满的 `samples`；
调用方必须检查recording，不能只读取samples就宣称完整记录。阶段审计中
accepted=false条目只是拒绝诊断，不是成功阶段证据或接受警告历史。

## 冻结紧域 Jacobian 界（DES §8 实现前置）

不是沿用 Demo microstepCeiling。反馈坐标仅
`z=(v,WF,WR,TF,TR)`：轮角、位置、固定温度/boost、全部求积不反馈。
冻结正的紧域 v∈[vmin,vmax]、轮速 w_a∈[wamin,wamax]、胎温
T∈[Tmin,Tmax]；map 覆盖/燃油适用域是此域的额外严格交集。
**不是**把图拓展到整个盒子。任一实际阶段出图/盒/适用域立即公共失败。
vmin>0 排除了 sqrt 在零的奇异导数；CG高允许非零，但必须预先满足
下面 Nmin>0。映射气动不在本类型中，纯显式 CdA/风/密度代理有唯一拥有者。
无路况演示倍率，显式 mu 直接使用。标准干空气密度沿用共同公式，
altitude [-500,5000]m、ambient [223.15,333.15]K。

记 m,R,I,K,Ct、mu、Crr、p、hCG/lWB 为冻结显式量；
Vair=max(|vmin-wind|,|vmax-wind|)。常量 .1 m/s（被动转矩正则）、
45 K（胎温宽度）、.45/.55（grip）、.8（滑移入热比例）、35/20/
10（共同冷却律）沿用当前 tanh 轮胎模型，均是 assumed 模型常数，
不是厂家数据。正则 q=max(v,declaredRegularization)，qmin=max(vmin,reg)。

```
Amax = .5*rho*CdA*Vair²;  Av = rho*CdA*Vair
Ns_f = m*g*fFront; Ns_r = m*g*(1-fFront)
DeltaMax = hCG/lWB * (mu*m*g + Amax)
Nmax_a = Ns_a + DeltaMax
Nmin = min(Ns_f,Ns_r)-DeltaMax > 0  （不满足拒绝配置）
S_a = max(|R*wamin-vmax|, |R*wamax-vmin|)
```

每项导数界是五列非负向量；e_j 为单位列：

```
U_a = e_v + R*e_wa                    // slipVelocity 导数绝对界
Q_a = (1/qmin+S_a/qmin²)*e_v + R/qmin*e_wa // slipRatio
gamma = .55*sqrt(2/e)/45              // |grip'(T)| 全域最大
Bstatic_a = K*Q_a + mu*Ns_a*gamma*e_Ta
BN = hCG/lWB * (Bstatic_f+Bstatic_r+Av*e_v)
BF_a = K*Q_a + mu*BN + mu*Nmax_a*gamma*e_Ta
Fmax_a = mu*Nmax_a
bPassive = brake*mu + Crr*240000/p
BP_a = bPassive*R*(BN + Nmax_a*R/.1*e_wa)
```

推导：F=H*tanh(K*s/H)，H=mu*grip*N>0。
`|∂F/∂s|=K*sech²(...)<=K`；
`∂F/∂H=tanh(a)-a*sech²(a)`，对 a>=0 从0单调增至1，
负 a 为奇函数，所以绝对值<=1。`grip∈[.45,1]`，
其高斯导数最大为 gamma。第一遍静态力决定 transfer；第二遍力用
BN 的链式界，因此不是省略轴荷反馈的一阶估计。
被动项 tanh(R*w/.1) 导数<=R/.1，合并摩擦/滚阻只用于取界，
实际方程仍分别记账。

机械图 speed 斜率 Momega 为所有相邻 speed 行、所有 control 节点的
`abs(T[i,j]-T[i-1,j])/(omega[i]-omega[i-1])` 最大；双线性固定 control
斜率是这些边斜率的凸组合。两向放大 E=max(etaD,1/etaB)：

```
BTrear = G*E*(G*Momega + Pa/(G*wrmin²))*e_WR
        = E*(G*(G*Momega) + (Pa/wrmin)/wrmin)*e_WR
```

Ts 的附件导数不是演示常数，也不省略反拖效率放大。实现先代数消去附件
导数中的 G，避免 G*wrmin² 溢出后将真实反馈伪变0；每项斜率/放大及
角速度域端点乘积检查有限。Tr=0 处两侧连续，以 max 两侧斜率取
Lipschitz 界。BSFC 无机械反馈，燃油/功率
求积只影响 embeddedError，不虚构一条燃油→转矩 Jacobian。

冷却 Hc=35*(T-road)+(20+10*sqrt(v))*(T-ambient)：

```
BC = 5/sqrt(vmin)*max(|Tmin-ambient|,|Tmax-ambient|)*e_v
     + (55+10*sqrt(vmax))*e_Ta
J_v  = (BF_f+BF_r+Av*e_v)/m
J_wa = (R*BF_a+BP_a+(a==rear ? BTrear : 0))/I
J_Ta = (.8*(S_a*BF_a+Fmax_a*U_a)+BC)/Ct
```

上式包括滑移功率 F*(R*w-v) 的**两项**导数及速度冷却反馈。
胎温原始符号冷却积分不要求非负。rho、Pa、control、风在本公共配置中
固定。所有域端点、参数、斜率、行和、尺度以及 final ceiling 要求有限。
配置另要求 `G*wrmin > explicitIdle`、两端 G*WR 有限；导数/尺度乘除的
非零下溢也拒绝，不将数值不可表示的反馈写成0。
D=diag(Dv,Dwf,Dwr,Dtf,Dtr)，每项显式>0；
`L_i=sum_j J_i,j*D_j/D_i`，`L=max_i L_i`，
`ceiling=min(explicitMaxInternalStep,.8/L)`；L=0 用显式最大步。
行和最终向 +∞ 调一个 ULP 防最后舍入向下；不是严格区间算术证书。
上述全域解析不等式为保守尺度行和估计；`.8/L` **不是**稳定性证明/
特征值结果，不宣称全域车辆数值验收。有限差分只作实现诊断，不能代替推导。

## 夹具、预登记测试与限制

D1/D2 完全使用 DES-004 数学夹具，D1 原 .15s、原图 [140,210]rad/s、
原库存 .017kg，不扩图、不缩时长。其余共同量显式：
pressure250000Pa、wheelbase2.7m、tracks1.55/1.57m、rollshare.46；
lateral m1420kg/Iz2300kg·m²/a1.25m/b1.45m/Cf57000/Cr61000 N/rad，
零 initial lateral/world/角度。无生产车型标签。
反馈盒 v[6,12]m/s、两轮速[20,35]rad/s、胎温[300,350]K，
D=(1m/s,1rad/s,1rad/s,1K,1K)、explicitMax=.001s。
该**新增显式紧域**不是默认演示域；地图仍独立严格限制。

数学 oracle、端口/预算误差 <=1e-10，预登记每 SI 物理尺度1。
`initial_oracle` 不调用 resolver/map/trial 生成参考值；验证独立 K0、
初始 F/Tr/油率、真实 k2 动力学。
`stage_quadrature` 读取真实阶段，独立数学燃油公式与 b5/b4 求积；
不是 HeldTrial。`negative_quadrature` 是独立对抗地图，不是 D1/D2，
证明正 rate 可形成负 b5、减半而非钳位。
`rejection_no_double_fuel` 显式收紧燃油容差而不改力学。
`late_atomicity` 包含晚横向、库存、丢失扣减、阶段地图及非有限失败，
比较完整接受数值及原不可变 allocation 身份。
库存检查在每个 b5 候选形成后、误差重试决定**之前**；即使候选同时超过
误差容差，也直接失败，不靠缩步绕过库存失效。

h/h2/h4 在 .15s 比較 x/v/WR/fuel/Ea/Eloss/Es/Ee/Er，公共步
.001/.0005/.00025s；同时内部上限 .0002/.0001/.00005s、
新求积容差每级除8，防同内部网格冒充细化。末两级 <=1%，SI尺度1，
若符号翻转/差为0则输出 `[UNVALIDATED]`，不报告光滑阶数。
这些仅是合成工程检查；不证明真实车型 <=5%、全域性能或生产重放。

## 实际执行记录（2026-10-13，Windows/MinGW Debug）

在已有 V: 项目映射、已有依赖和 `windows-mingw-debug` preset 下执行。
未安装新库/工具。以下先记录实现者定向验证；后续完整构建/部署见交付复核段。

```powershell
Set-Location V:\
$env:PATH="V:\tools\qt\Tools\mingw1310_64\bin;V:\tools\qt\6.8.3\mingw_64\bin;$env:PATH"
& .\tools\.venv\Scripts\cmake.exe --preset windows-mingw-debug
& .\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target vehicle_dynamic_fuel_tests vehicle_extended_tests vehicle_fuel_tests vehicle_rwd_tests vehicle_aeromap_integration_tests vehicle_manifest_tests vehicle_cli
& .\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^(dynamic_fuel\.|extended\.|fuel\.|rwd\.|aeromap_integration\.|cli\.(manifest_roundtrip|replay_determinism|export|extended-export|replay-export)$)' --output-on-failure
```

上述针对性构建 exit0，回归 **64/64**，42.08s；不是全套103项运行。
随后只针对新 policy 将库存检查前移至误差重试之前，补“同时库存/误差超限”
首候选即失败测试；最终命令如下，**11/11**，1.50s，format-check exit0：

```powershell
& .\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target vehicle_dynamic_fuel_tests
& .\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^dynamic_fuel\.' --output-on-failure
& .\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
git --no-pager diff --check
```

不能将前移库存检查后未重跑的53项旧路径回归写成“最终全部重跑”。
库存前移位于新类型的 constexpr 分支，旧 policy 不消费库存。
开发中两处补丁函数插入位置导致编译失败，已修正；首轮 ULP 用例因
十进制68Nm与真实浮点查询相差一个ULP未触发拒绝，改为在独立68Nm oracle
通过后对**实际查询**取 nextafter；生产域判定没有加 epsilon 或放宽。

新增 CTest 名称（前缀 `dynamic_fuel.`）：
`initial_oracle`、`dynamic_trace`、`stage_quadrature`、`bsfc_nodes_edges`、
`strict_domain_sources`、`backdrive_dfco`、`late_atomicity`、
`rejection_no_double_fuel`、`negative_quadrature`、`memory_compatibility`、
`bound_refinement`。分别覆盖 A1/A2 实际端口/动力学、A3 映射/阶段求积、
A5/A6 附件/怠速/来源拒绝、A10 公共事务；不关闭完整 A11/A12。
数学夹具测试不是整车验证。

最终测试日志实输出（L 是参数公式推导的数值，不是 measured 数据）：

| 项 | 结果 |
|---|---|
| D1 t=.15s | v=8.1025629236444381m/s、WR=27.595314730930045rad/s |
| D1 fuel | rate=.0014516153306241956kg/s、累计=.00021781016948645897kg |
| D1 L_i，顺序 v/WF/WR/TF/TR | 9.7040231405548223 / 667.10692613810909 / 668.61525713446349 / 1.714799186809246 / 1.7489512859864305 s⁻¹ |
| D1 L / ceiling | 668.61525713446349s⁻¹ / .001s（显式上限先约束） |
| D1 内段 | 275接受、0拒绝、min_h=.00050000000000000044s |
| D2 t=.15s | v=7.909746319744964m/s、WR=23.980458790775064rad/s、显式DFCO累计0kg |
| 燃油误差主动测试 | 89次拒绝、798真实阶段；首候选 kg error≈680102>1 |
| 负求积对抗，非D1 | 首b5≈−.0380163kg、1次拒绝、最终只累计接受值≈1.18099e−6kg |
| h/h2/h4 接受内段 | 875 / 1771 / 3567 |
| h/h2/h4 min_h | .00016666666666664831 / .000083333333333324155 / .000041666666666662078s |
| 9项末两级最大归一化差 | 1.524536138029315e−14 < .01 |

公共网格浮点差可使 ceil 分段比整数理想段数多，沿用共享固定切片逻辑；
不是丢弃尾段或冒充相同内部网格。9项差均在舍入量级：8项非单调、
1项同号但不收缩，**全部显式 UNVALIDATED/no order**。门槛差通过不等于
观察到五阶或独立动态精度已验证。原 .15s 与原地图未修改，无夹具修订请求。

## 交付复核

独立runner运行完整Windows构建/Qt部署、format-check与diff-check，均退出0。
主协调器核对本次LastTest.log：103项Test Passed、0项Test Failed，末项103/103。
未用陈旧Test.xml认证当前结果。

Grok4.7/high基于实际diff/status及全部新文件，核对共享阶段、端口预算、
求积/库存原子性、来源与紧域L公式，未发现高置信阻塞缺陷。非阻塞限制
已明确：容量失败最后接受步不在samples；拒绝审计不代表接受证据；
动态整数挡位索引不可用并添加显式标记；double行和上界不是逐操作外向舍入
的区间证书，最终一个nextafter不构成严格浮点包络证明。embedded误差控制
继续启用，稳定性/全域精度不作已验证声明。

挡位适用标记补充后，runner再次执行完整build/deploy103/103及受影响25/25。
其末尾误用PATH中的cmake及不存在的gitdiffcheck目标导致检查命令失败；
主协调器使用已存在的 `V:\tools\.venv\Scripts\cmake.exe` preset目标与
`git diff --check`重执行，均退出0。没有将失败命令记成成功。
Grok窄范围复核确认标记不改变旧格式，新动态对象不能伪装演示1挡。

**阶段A实现者中途交接（历史，已被上述最终独立复核取代）**：当时尚未执行独立runner/reviewer；
其后完成的实际验证/复核见上节。真实车型地图、独立时序参考、质量耦合/化学闭合与性能仍待验证。

## REQ-006 / DES-005 阶段 B 生产入口（2026-10-13）

本节取代上述阶段 A 对“尚无生产记录”的实现范围说明；不改变历史测量、
动力学、DP5(4)、公共事务、默认演示参数或任何科学验收门槛。
真实车型数据与独立精度对照仍**缺失 / unvalidated**。

### 单文件与共享应用

- 完整可运行合成文件：`tests/data/dynamic-d1.json`（正向 BSFC）、
  `tests/data/dynamic-d2.json`（反拖显式 DFCO）。两者保留原 .15 s、.001 s
  公共步、.017 kg 库存；不是品牌参数。全部数值和十字段来源显式给出。
- 格式 `vehicle-dynamic-fuel-config-1`；详细字段见 DES-005 §2–3。
  UTF-8 无 BOM；拒未知/重复嵌套键、缺项、非法 UTF-8/escape、非有限/溢出/
  非零下溢和类型替代。无 include、外部地图或补默认值。
- 输入仅允许 `Exploratory`、`des004-synthetic-only`、
  `estimated/assumed`；不接受 Scientific、真实车型身份、厂家/测量/标定声明，
  不把 330i 基线 `.params` 接入此链。原始/SI 单位必须与各组 SI 字符串精确一致；
  没有 rpm 等单位转换。
- `vehicle::app::prepareDynamic(path)`（`include/vehicle/dynamic_recording.hpp`）
  唯一装配真实 `ExtendedExperiment`。`PreparedDynamicRun` 不可复制，只有只读
  冻结配置/身份访问；`runDynamicToCsv(prepared, output)` 只消费一次。
  未来 Qt 可调用此入口，不需另建 solver；本次不接 Qt。
- 原配置二进制只读一次，同缓冲计算原始 bytes/SHA-256 并解析，使用已有
  `vehicle::app::sha256`。规范快照从实际冻结领域配置导出，
  `dynamic-config-canonical-1`：ASCII 键字典序、数组原顺序、紧凑 JSON 末 LF、
  `max_digits10`、负零转零、不做 NFC、缺席可选对象不补 null。
  LF/CRLF 可以得到同一规范快照但不同 raw hash。准备后原文件改变不会改变本次运行身份。

### 已实现命令

已有 Windows 构建及 V: 映射下：

```powershell
Set-Location V:\
.\build\vehicle_cli.exe --model dynamic --dynamic-config .\tests\data\dynamic-d1.json --output .\build\new-dynamic-d1.csv
.\build\vehicle_cli.exe --replay .\build\new-dynamic-d1.csv.manifest.json
```

输出必须是未占用路径；再次执行需自行选择另一文件名。D2 只需显式换配置路径。
`--model dynamic`、`--dynamic-config`、`--output` 各一次且全部必需，顺序任意；
任何旧覆盖选项、其他模式、replay 或 help 混入都拒绝。独立 `--help` 保持。
Windows 使用 `wmain` 原生 Unicode 路径，配置/输出/重放路径可含中文与空格。
配置失败退出 2、记录/运行/封存失败退出 3，已识别schema3的重放失败/不一致退出1。
未识别或无法打开的清单保持旧错误路径（配置2、运行3），不是动态MISMATCH；正常比较不一致仍退出1。
旧合法 schema 1/2、legacy/extended、AeroMap 和桌面默认链未改成新格式。

### CSV、来源和实际端口

新 schema `dynamic-rwd-slip-fuel-1`，125 个固定列；两行 preamble 分别为
`# descriptor=<compact JSON>`、`# configuration=<complete canonical JSON>`，
随后表头、t=0 和每个公共接受步。std 同步 writer 逐行写入并 flush，写完才推进；
不先收集整场内存，也不丢样。CSV 字符串用标准双引号/引号加倍，数字使用 LF/
`max_digits10`、bool 0/1、uint64 十进制整数、枚举字符串。

- `shaft_W/Nm/rad_s` 直接来自 endpoint.mechanical 的
  `shaftPowerW/shaftTorqueNm/shaftOmegaRadS`；后轴列直接来自
  `rearPowerW/rearTorqueNm/query.actualRearWheelOmegaRadS.value`。
  `engine_W` 来自 `AvailableFuel.enginePowerW`；
  `front_transmission_Nm` 是真实端口精确 0。
  D2 初态 Ps=−7308 W、Pr=−9744 W，不用 drive-only 的 0 代替反拖。
- 接触 X 力是两轴实际接触力之和，不再施力；world Y 取 `lateralPositionM`。
  `source_work_J` 与 `shaft_work_J` 分别直接取 `ExtendedSnapshot.sourceWorkJ`
  和 `DynamicFuelAvailable.shaftWorkJ`，不可混用。
- descriptor 保存后端初态 operatingPoint.source 的**完整十字段**
  `derived_port_source`，类别 `estimated`、数值推导前缀与
  `siUnits=s;rad/s;N*m;K`。其 `originalUnits` 按真实后端保留机械图原来源
  `rad/s;1;N*m;K`，不是重新伪造输入来源。每行 `fuel_source_ids` 按真实
  `AvailableFuel.sources` 顺序绑定来源路径，并逐项检查完整 Metadata；
  另有 `port_provenance/reference/units` 离散列。
- t=0 为 ready/not_started、累计 0、库存初值，内部最小步为空；
  后续为真实接受积分。显式 DFCO 是 available/explicit_dfco 和数字 0，
  不可用直接失败，不输出成功燃油数值行。
- 固定质量 true、发动机热/boost false、挡位索引不适用且空，
  化学能/排气/发动机热能始终空；所有成功记录 scientific_validation=unvalidated。
  接触空间点仍未解析，不宣称化学/热闭合。

### 封存、失败与重算

原子 `create_directory(output.recording-lock)` 获取单写者预留，取得后再次检查
所有最终/partial/诊断文件。拒覆盖已有文件（含遗留 partial/lock），拒配置与输出
或清单相同/等价路径。不自动删遗留文件。先写 `.partial`，检查 flush/close/hash，
最终 CSV 发布后，最后才发布 `vehicle-experiment-manifest-3` 成功清单。
无成功清单的孤立 CSV **不是 Completed 实验**。

失败停止推进，尽力写 `<output>.failure.json`，只有原因、execution/recording 状态、
`lastAccepted` 与 `lastRecorded`（初写失败为 `not_started`），没有燃油速率/质量数字。
诊断介质也失败时 stderr 同时报告原错误和诊断错误。失败阶段可能保留本次 partial；
不能自动续跑或当作成功清单。标准库 flush/close/rename **不是断电持久化保证**。
取得输出所有权前的路径冲突/预检异常只向调用者或stderr报告，不碰已有诊断文件。

schema 3 强制完整字段/类型/能力/版本/来源/选项组合，bytes/rows 直接 uint64，
不经过 double。重放首先核对 CSV bytes/SHA-256，必须重新打开原配置并核对冻结 raw
身份、完整规范快照和真实后端 descriptor；**原文件丢失不得回退到内嵌快照**。
通过同一共享记录函数写独占临时目录，不发布新 completed manifest，清理只针对本次
实际创建的文件/锁。比较精确 preamble/表头/行数/空值/时间轴；枚举、计数、来源 ID、
能力精确相等。连续列按原记录整列 maxabs（全零取 1）归一化，最大差保持 ≤1e−6。
更新 CSV hash 后的离散篡改仍失败。哈希与来源字符串不是认证、签名或授权证据。

### 有界工程验证与交接

新增 15 个 CTest：`dynamic_config.*` 6 项、`dynamic_recording.*` 6 项、
`dynamic_cli.*` 3 项。覆盖 REQ-006 A1–A8，包括逐字段/来源变异、完整可选图冻结、
uint64 的 2^53 / 2^53+1 / 最大值、准备后改原文件、Unicode CLI、离散篡改更新哈希、
写入/flush/close/hash/清单阶段故障及双失败。窄 `vehicle::app::testing` I/O hook
仅在显式测试重载使用，不覆盖物理配置、积分或默认生产失败行为。
A8 用独立 raw CSV 解析和预登记 SI 尺度 1 / 1e−10 检查 D1/D2 每行 `P=T*omega`，
含上述手算初态，不调用生产地图/resolver 作为 oracle。

实现者已配置/构建定向目标，最终运行新生产测试 + 动态内存/求解回归 + schema 1/2/
AeroMap 清单回归 **37/37，18.23 s，exit 0**。首轮 13 项中有一个测试将真实
`internal_substeps=1` “篡改”为同值 1，未构成篡改而测试失败；修正为 2 后通过，
未放宽生产比较或容差。最终 `format-check` 和 `git diff --check` 均 exit 0；
`ctest -N` 实际确认新增 15、总计 118；不把未运行的全套写成已通过。

实际定向命令（使用已有依赖，没有执行 setup 或安装包）：

```powershell
Set-Location V:\
$env:PATH="V:\tools\qt\Tools\mingw1310_64\bin;V:\tools\qt\6.8.3\mingw_64\bin;$env:PATH"
& .\tools\.venv\Scripts\cmake.exe --preset windows-mingw-debug
& .\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target vehicle_dynamic_production_tests vehicle_cli vehicle_dynamic_fuel_tests vehicle_manifest_tests vehicle_aeromap_manifest_tests
& .\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^(dynamic_config\.|dynamic_recording\.|dynamic_cli\.|dynamic_fuel\.|aeromap_manifest\.|cli\.(manifest_roundtrip|replay_determinism|write_failure_explicit|export|extended-export|replay-export|unicode-export)$)' --output-on-failure
& .\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
git --no-pager diff --check
& .\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -N -R '^(dynamic_config\.|dynamic_recording\.|dynamic_cli\.)'
```

后续独立runner完整执行Windows构建/Qt部署、118/118、format-check与diff-check，均exit0。
Grok4.7/high读取实际diff/status及全部新增全文，确认两项设计阻塞关闭：
实际有符号端口绑定与完整estimated推导来源，无实质实现阻塞。

非阻塞意见处置：旧replay错误码回归已修复，只有字段确认为schema3才包装动态异常，
其余沿旧reader/打印/错误码；窄复核进一步指出原始子串会误判缺schema/截断文件，
已取消该提示并加入相应CLI回归。不改变重放容差或失败规则。
Grok最终窄复核确认该识别阻塞关闭，未发现新高置信错误；修复后20/20与format0再次通过。
上述阶段 B 当时只有 CLI 产品入口；后续 Qt 接线见下节，显式传入真实入口。
预检未取得文件所有权前的诊断为stderr-only限制已写明。

旧错误码修复后增量构建、20项受影响生产/旧CLI回归、format-check及diff-check均exit0；
不是将首轮118结果冒称修复后全量重跑。手动格式命令曾误用不存在的venv路径，
未进入构建，改用既有tools/llvm/bin/clang-format.exe后成功，没有安装额外工具。
本实现/重放/恒等式测试不证明实车精度、动态阶数、实时性能或S1/S2；
固定质量、化学能不闭合、真实参数缺失仍保留。

## REQ-013 / DES-007：显式 Qt 动态会话

`vehicle::app::DynamicInteractiveSession` 属于 std-only 应用/记录边界。
构造消费 `PreparedDynamicRun&&`，不从配置另建 preview 或工作实验；
worker 是同一实验的唯一可变访问者。GUI 只提交 start/pause/公共单步/reset，
读取值快照与不可变 fuel/configuration 指针。只读演示 Config getter 在动态
模式抛错，渲染直接取真实冻结动态字段，不通过 assumedExtendedDemo 装动力。

原生文件对话框可选择任意合法合成 JSON 文件名，Windows 路径用宽字符
filesystem 通道。准备、t0 和记录分配全部成功才交换会话；失败通知明确、
旧会话保持，运行/排队/在途时拒导入与重置。动态物理控件禁用，冻结原因
常驻文字可见；显式返回演示保留导入前原控件值。reset 调用原 experiment.reset，
开启新时间线，不再读源文件，不改变 raw/canonical 身份。

记录容量由应用构造显式给出，桌面沿用 60002。只记录 t0 与每次真实公共
接受步；手动单步先 start，在真实 Running 接受/记录后 pause，终步保持
Completed，因此与 headless 的 run_status 离散列相同。试探/拒绝不记录。
容量或 bad_alloc 失败停止、应用 Failed，保留 lastAccepted/lastRecorded
的差异，保存禁用，已接受物理/燃油不回滚。测试窄 journal hook 只在 append
前注入分配失败，不覆盖求解器。模型/积分失败记录不完整，不生成成功样本。

面板显示真实 available/bsfc 或 available/explicit_dfco（精确 0），Unavailable
分支不提供数值；展示 kg/s、kg、实际有符号轴端 Ps / 后轴 Pr（W）、初库存、
累计、剩余、generation、lastRecorded、固定挡标签、来源政策、配置 ID 与
raw/canonical hash。fixed mass、no chemical closure、unvalidated 常驻。
场景和曲线按真实快照 capability 禁止发动机热/boost/挡位索引伪值；固定地图
温度不是发动机热解。轮转、胎温和车身轨迹仍只消费接受快照，气流不是 CFD。

仅 Completed + 完整 journal + worker 稳定边界允许动态导出。
共享 `DynamicRecorder` 同一封存流程同步消费 headless 接受生成器或私有完成
journal；桌面不重算、不接受外部可写 snapshot 数组。检查冻结指针、t0、
generation、公共时间轴和末态；共享格式、锁、partial、逐行 flush、hash、
failure.json 与成功 manifest 最后发布。文件写失败通知与内存完整状态分开，
failure.json 的 lastAccepted 是真实实验末代，lastRecorded 是最后成功 flush 行。
旧演示暂停前缀导出保持原流程。

定型 `DynamicEntryPoint::{Cli,Desktop}`：CLI 默认 `cli`，descriptor 不新增
入口键，原 schema 3 字节/键约定保留；桌面 manifest.entry_point=`desktop`，
descriptor 同时有 `entry_point=desktop`。schema 3 不新增 events 或停止步数。
重放仅接受这两个入口，按声明同后端/同 writer 构造期望 descriptor；改入口
而不改 preamble 失败。原 raw 配置文件仍必需；改源后 reset 用旧冻结值，
但旧导出重放必须失败。重放通过不等于科学验证或签名认证。

新增 9 个 `dynamic_session.*` CTest：生命周期/显示不重算、D1/D2 混合调度
完整重放、改源与冻结 reset、容量失败、bad_alloc、求解失败、旧 CLI/入口篡改、
文件锁/partial/lastAccepted 与 flushed lastRecorded 分离。端口恒等式仍用
既有 1e-10 / SI 尺度 1，重放仍数值 ≤1e-6、离散精确，不改数值域或容差。

有界真实 Qt 自动入口：

```powershell
Set-Location V:\
$env:PATH="V:\tools\qt\Tools\mingw1310_64\bin;V:\tools\qt\6.8.3\mingw_64\bin;$env:PATH"
& .\build\vehicle_desktop.exe --dynamic-smoke-config <显式合成JSON路径> --smoke-dir <新输出目录>
& .\build\vehicle_cli.exe --replay <输出目录>\desktop.csv.manifest.json
```

两参数必须搭配；未传 dynamic-smoke-config 时旧 smoke 不变。动态 smoke 走同一
GUI load、真实按钮命令、控件能力和导出 handler，保存 initial/fuelpanel、
single-step、paused、reset、bad-import、file-failure、completed PNG 与真实
widgets/frame 的 JSON 报告。自动化不驱动原生对话框选点，路径直接传给同一个
加载 handler；交互入口仍为原生对话框。15 s 只是防挂死上限，不是性能门槛。
报告数值不硬编码，D1/D2 仍为原 .15 s / 原图 / 原 dt，未上传图片。

实现者 Windows 应用/记录定向构建及 **48/48 回归，26.30 s，exit 0**，自有 C++ 文件
`clang-format --dry-run --Werror` 与 `git diff --check` exit 0；真实 Qt D1/D2 smoke 各 exit 0，
各 151 行 desktop 导出由 CLI 重放，归一化最大差 0、离散匹配。
旧默认 extended 与 legacy 的真实 Qt smoke/暂停前缀导出也各 exit 0，
CLI 重放最大差 0；缺 --smoke-dir 的动态 smoke 参数组合 exit 4。
随后仅 Qt 显示来源标签、时间线曲线清理与 worker 失败保存 guard 调整，
末次增量构建、自有格式、**9/9 会话测试（2.70 s）**、D1/D2 真实 Qt smoke
及 CLI 重放再次 exit 0。末次证据在 `build/req013-qt-evidence/D1` 与 `D2`：
各 generation=150、samples=151、stageEvaluations=1925；single-step 与 paused
PNG 的实际 SHA256 相同。旧 smoke 证据在 `build/req013-qt-delivery/demo` 与
`legacy`，不冒称最后 Qt-only guard 后再次运行旧 smoke。
后续独立 runner 已完整执行 Windows 构建/Qt部署141/141、format-check与diff-check，
均exit 0，并以最新CLI重算上述两组桌面输出，151行、归一化最大差0。
Grok首次实际diff/UI复核发现下节worker失败恢复阻塞及两项非阻塞显示问题，
不把该次复核当作通过；科学状态保持 unvalidated。

### Qt worker 失败恢复窄修（2026-10-14）

`SimulationSession` 的动态命令异常不再退出 worker：先发布真实应用快照和
lastAccepted / lastRecorded，必要时停止运行节奏，再明确发布桥接 Failed 与
命令诊断。同批剩余 Start / Pause / Step 被丢弃，队列和在途计数回到稳定边界；
后续 Reset 仍由同一 worker 执行。应用内捕获的求解/记录失败也走这个队列清理。
已接受物理步、累计燃油与最后记录代不回滚。若快照发布等资源本身异常使 worker
无法继续，则清空队列/计数，明确停止并拒绝后续命令，不空转、不假装 Reset 可执行；
稳定边界仍可显式替换会话。

Reset 入队只提示“已请求”。refresh 在命令完成的稳定边界重新读取真实状态，
只有新 Ready、time=0、generation=0、t0 唯一记录且无失败诊断才提示“重置完成”；
Reset 的 t0 写入失败明确提示失败。动态模式隐藏旧演示配置组，返回演示恢复原控件。
结构文字按真实 fuel variant / capability 显示“假设机械源 / 固定后驱示意”，
不回落 legacy 直六 / 双涡轮；默认模型、结构几何与不支持发动机热的 gating 不变。

新增真实 Qt worker 回归入口（不是新增 solver / test backend）：

```powershell
Set-Location V:\
$env:PATH="V:\tools\qt\Tools\mingw1310_64\bin;V:\tools\qt\6.8.3\mingw_64\bin;$env:PATH"
& .\build\vehicle_desktop.exe --dynamic-failure-smoke-config .\tests\data\dynamic-d1.json --smoke-dir <新目录>
```

窄 enqueue seam 只用一个 mutex 排批次，不注入成功状态或修改求解器。现有 journal
容量设为 1，使合法 t0 后的第一步真实接受但记录失败；Step/Pause/Start 同批后必须
Failed 且 stable，lastAccepted=1 / lastRecorded=0。现有 journal hook 再注入 Reset
t0 写入失败，确认不会报成功；移除失败后，同一 worker 必须恢复 Ready/generation=0，
允许导入和返回演示。另以 Start/Step/Pause 批次直接覆盖命令异常和后续 Reset。

最终窄验证证据：`build/req013-final-fix-evidence/20261014-worker-fix-02/`。
只定向构建 `vehicle_desktop vehicle_dynamic_session_tests vehicle_cli`，不重跑 full141；
9/9 `dynamic_session.*`、format-check、diff-check 与失败恢复 Qt smoke 均 exit 0。
没有新增 CTest 注册，总数仍为 141；新增的是上述 Qt worker smoke。
D1/D2 正常 smoke、结构 PNG、151 行完整导出及 CLI replay 均 exit 0，最大归一化差 0；
旧默认 extended / legacy smoke 和暂停前缀 replay 也均 exit 0、最大差 0。
缺目录导出的诊断是正常 smoke 中的预期失败检查，不被记为文件成功。
Grok 4.7/high 基于实际 diff/status、新增文件及真实 JSON/PNG 做最终窄复核，
明确确认 **worker失败恢复阻塞关闭**，两项显示问题也已关闭，无新的高置信阻塞。
该复核没有重跑二进制、CTest或format；执行证据来自上述实际构建和smoke。
快照发布资源耗尽的fatal停止guard仅经代码核对，未做实际资源耗尽注入。
Qt工程交付独立复核完成；本节末尾的交付状态更新属于文档小项，跳过重复代码复核。
这只是失败恢复/兼容性软件证据，科学状态不变，仍 unvalidated。


## REQ-036-F01 / DES-030 任务 3 增量

当前动态身份为 `exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.2`，CSV 为
`dynamic-rwd-slip-fuel-2`。积分器和 integration identity 追加
`;load=contact_root_v1`；manifest3 容器及输入 JSON 字段不变。
历史段落/运行记录不代表本候选结果。c939731 真实旧动态/extended 原件明确拒绝，
两条未变 legacy 保持兼容；集中合同为 `include/vehicle/model_identity.hpp`。

共享阶段先解 `n-f*N+q*(Ff(n)+Fr(N-n))=0`。独立制造根和无根、零边界、
非有限、二进制停滞反例见 `extended.contact_moment_balance/load_solver_reject`。
严格正根是任务 3 求解必要条件；完整轮载初始化/阶段/发布守卫仍归任务 4。
求根接受还要求 `abs(R)/(N*dmin)<=1e-13`（强于冻结 1e-10），动态按相对容差
及 workAtol 的千分之一预算进一步收紧；不可表示时明确失败，不宣称积分阶数。

紧域保留旧 `transferMax=q*(mu*N+Amax)` 正载保守预检，但气动不进入实际根式。
令 `d0=1-2*q*mu`，固定载荷导数界为 Bi,j，则
`Hi,j=q*(Bf,j+Br,j)/d0`，总胎力导数界为 `Bi,j+mu*Hi,j`。
温度斜率用 `.55/45 K^-1`、轴载上界用 nstat+transferMax。
五维速度/轮速/温度 Jacobian 行和的每个非负加乘除使用向外 1 ULP 包络，
分母与最小载荷向下包络，非零项下溢/非有限明确 `NumericBoundUnrepresentable`。
sqrt 候选以向外商不等式有界核验，不以默认 libm 舍入冒充证明。
rho 与 RHS 使用相同冻结库计算值；不宣称机器形式化验证。
`0.8/L` 只作速率微步启发式，不是 DP54 非线性稳定域证明。
非动态微步同样包含配置下界 `1-2*q*mu_max` 的反馈放大。

任务 3 只从原横向滚转诊断扣除本 RK4 区间实际 appliedY；不把发布时重采样的
mapped 气动倒填。现存 ay 的平均斜率/端点混用留任务 5，旧 lateral 几何仍为
2.7 m，纵向几何仍为 2.85 m。所有科学状态保持 unvalidated。


## REQ-036-F02 / DES-030 任务 4 增量

当前动态身份为 `exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.3`，CSV 为
`dynamic-rwd-slip-fuel-3`，integrator/integration identity 再追加
`;contact=strict_positive_v1`，backend_version 同步。此前任务 3 段落为该里程碑
记录；manifest3 容器和输入字段没有改变。

在初始化/纵向试算/横向 RK4 四阶段与端点/发布之前检查适用轴/轮载有限且严格>0。
任务 3 的根与界未重写；新增的是单轮域、阶段守卫与公共接触错误分类。RK4 阶段
使用该区间固定纵向轴载、旧 lateral 几何和瞬时接地侧向力，零/负/非有限轮载
为 NonPositiveWheelLoad，不通过重试缩步制造成功。公开 ay 语义仍留任务 5。

失败仅改变生命周期/诊断；当前 fuel Available 共享指针、库存/累计、接受状态及
科学 journal 长度均保留。直接反例在先接受三步燃油后，第四步 RK4 k4 退出域；
内存记录和真实 DynamicInteractiveSession 均检查未追加该候选。失败记录不能
exportCompleted，不发布成功 manifest。固定质量与化学不闭合限制不变。

任务5里程碑身份为 `exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.4`、CSV
`dynamic-rwd-slip-fuel-4`，追加 `;ay=force_endpoint_v1`，backend version 同步。
共享发布层 ay 改为同一 RK4 端点胎力加实际区间 CG 侧向输入后除以总质量，
轮载使用同端点接地胎力；RK4、燃油阶段积分/提交和输入 schema 不变。
t0 无区间及低速未施加约定沿 DES-030，详见 LATERAL_MODEL。

## REQ-036-F04 / DES-030 任务 6：可表示短终段

当前 E/G/A/D 为 **8/5/5/5**；dynamic 为
`exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.5` / `dynamic-rwd-slip-fuel-5`。
集中 integrator 与 dynamic integration identity 在现有 load/contact/ay 标签后追加
`;terminal=representable_v1`，backend version 同步；manifest 容器和输入 schema 不变。
旧物理记录明确拒绝，legacy 两条合同继续兼容。

公共网格仍为 `min(duration,(acceptedSteps+1)*step)`，请求终时指解析为 double 的值。
每个有限正余段只要时间可表示前进，就实际执行完整 DP54 七阶段，包含位移、轮角、
热、外功和燃油积分；不存在 `h<=1e-12` 的一律拒绝、时间戳补齐或丢余量分支。
连续精度/非负求积拒绝仍最多40次；半步须严格变小并推进时间，否则 StepExhaustion。
停止事件定位仍最多55次，未分辨出正时间括区间或中点停滞明确失败。
既有每公共步100000微段和36000000公共步上限保留。

可表示时间不保证状态或库存扣减可表示。非零积分下溢、状态增量消失、累计不变的
既有守卫保留；应扣燃油但库存不变时报 LostInventoryDecrement，不假提交。
库存不足不是精度拒步，不能减半隐藏。完整候选快照、燃油 Available、能量和计数
只在整个公共步成功后提交一次；失败保留最后接受记录，不发布成功 manifest。

直接测试覆盖 .001+5e-13 s 和从零5e-13 s；O7 的独立匀速/外功与事前 ULP 差分预算、
独立阶段 BSFC/功率与七权求积、局部二次率解析积分、库存真扣减和初始加接受步行数。
合成燃油夹具热容1000 J/K，明确保证短段非零温升可表示；并非任意正 duration 都可成功。
另有库存不可扣减、连续40拒步、停止事件无法定位和原有负求积/晚期失败原子性测试。
这些是软件/数值证据；固定质量、化学不闭合、缺实车 holdout 与 unvalidated 状态保留。
