# DES-064：issue 44 整车能量边界与缺失闭合项

## 2026-12-02 修订（#97 / #48）

原稿及下列历史测量绑定 `6f454c53c8aeb72b80c0a4d9a6d5e5e667f8daff`，不作为当前运行证据。本次基线 `030cac07346da23d22d4e03107706cdecbc7b482`，执行模型 `gpt-6.1-sol/high`，会话 `01a23271-f943-7981-9e19-fb6023aa60a9`。只修订原三个文件，不改产品。

当前源码已包含 M39/M40 的电热 CLI：`src/headless.cpp:827` 按配置选择 `EduDcPower` 或 `IceFuelRate`，电池/热为显式可选对象；`src/prototype_joint_stage.cpp:75` 起用同阶段 DC 功率求电流、积分 SOC、draw/return 和欧姆热，边界 SOC 向外电流明确拒绝。因此下文旧基线“CLI 固定 ICE / 不填电池热 / #39 未合入”不再适用于本次基线。此为源码核对，非本次 CLI 运行或科学验收。

#43 当前代只交只读设计；联合层 `src/prototype_joint_stage.cpp:79` 对未准入负 DC 仍拒绝。外部 DC 台架域是准入约束，不是另一个库存或额外功端口。不能据电池低根公式与 CLI 电热接入宣称整车再生控制已实现。

oracle v2 的 assumed 再生对照：总机械吸收 500 W，反向传动输入 450 W、损耗 50 W、DC 回收 400 W，摩擦制动余量 50 W。2 s 时分别为 1000/900/100/800/100 J；反向损耗与摩擦余量有不同所有者。电池欧姆热继续由低电流根独立计算，不能再算作摩擦制动。该算例不是现有产品允许的反向传动模型。

`failure` 现在实际调用与 happy 相同的 LHV 拒绝函数；缺失/数值 LHV 若被错误放行，报告 `missed` 且退出 1。多加 50 J 欧姆热仍检出。复跑 `python tools/issue-44-energy-boundary-oracle.py happy`（预期 0）和 `failure`（预期 2）；缺命令或非法命令预期 1。新测与历史 CTest 分开见本次核算卡；#39/#43 后续所有权决策仍须正式需求/设计，不由代数 oracle 批准。

## 0. 交接身份

| 项 | 内容 |
|---|---|
| 任务 | GitHub issue #44；总清单 #46 的并行只读设计。标签 Agent-ENERGY-DESIGN |
| 编号 | 本文件创建时 `docs/design/` 最大已用编号是 DES-063。DES-064 由本 issue 占用，文件名含 `issue-44`，不与 #45 的证据或设计路径重叠 |
| 基线 | 认领时 `origin/main` 与本地 HEAD 都是 `c192e6ec07e956f601236f6691958c90b2a3360a`。远端没有 `codex/issue-44-energy-design`，也没有打开的 #44 PR |
| 分支 / 工作树 | `codex/issue-44-energy-design`；`/agent/repos/indigit-cat` |
| 会话 | `bc-50b861f8-8715-54a5-909b-8021c23a710c`。`cursor-cloud run-info` 报告的模型名是 `grok-4.7-high-fast`。MODEL_ROUTING 为 physics-architect 声明的模型是 `gpt-6.1-sol` / high。本文按实际会话记录，不把该声明写成已经发生的派发 |
| 复核 | 作者设计交接。没有另开独立复核会话，不声称已复核 |
| 写入 | 本文、`docs/evidence/issue-44-energy-accounting-card.md`、`tools/issue-44-energy-boundary-oracle.py`。不改 `src/`、`include/`、CMake、Actions、中央状态、ledger 或 `status.json` |
| 并行边界 | #39 在另一会话实现，分支名 `codex/issue-39-cli-joint`。认领时该分支不在 `origin`。本文只描述上述 main，不把 #39/#43 尚未合入的接口写成已完成 |
| 科学状态 | 科学验收保持 EXCLUDED。1% 细化门、2% CFD 门不改。0.1% 温度门未批准，本文不启用 |

只读定位使用的实现文件：`src/prototype_joint_stage.cpp`、`src/prototype_powertrain.cpp`、`src/prototype_electrical.cpp`、`src/prototype_thermal.cpp`、`src/component_suspension.cpp`、`src/extended.cpp`、`src/fuel.cpp`、`src/rwd.cpp`、`src/dynamic_fuel.cpp`。槽位和结构体还读了对应头文件、`src/prototype_joint_internal.hpp`、`src/simulation.cpp`、`src/headless.cpp` 的 prototype 会话构造。哈希记在 issue-44 核算卡。动态燃油的积分写在 `extended.cpp`，`dynamic_fuel.cpp` 负责定义、桥接和步长预算。

参数来源只使用 `official_spec`、`measured`、`calibrated`、`estimated`、`assumed`。下面的工况数字都是 `assumed` 代数夹具，不是厂家数据，也不是实车精度。

## 1. 记账规则

四条链各有自己的系统边界。`workJ`、耗散和热残差不能跨 legacy、extended、dynamic、prototype 相加。同一焦耳只允许有一个所有者；诊断分解若已复原成那个所有者，就不能再作为额外端口入账。

坐标系：世界右手、Z 向上；车体 X 向前、Y 向左。legacy / extended 的纵向力沿道路切向 `+t`，法向支撑沿 `+n`，重力是世界 `-Z`，只进势能或沿路分力中的一处。prototype 机械功用世界系速度与车体 B 系的力/力矩约定，和 `component_suspension` 现有广义力一致。燃油轴和传动输入轴是命名标量轴，不是车体 Y。

单位：功和热为 J，功率为 W，力为 N，力矩为 N·m，电流为 A，电压为 V，电荷为 C，SOC 无量纲，温度为 K，燃油库存为 kg。燃油质量流率是 kg/s，不是 W。

符号约定只在各自边界内有效：

| 量 | 正号 | 所有者 |
|---|---|---|
| 电池电流 | 放电 | `BatteryModel` |
| 电池端功率 `Pdc` | 离开电池端子 | 电池账的 `dcNet`；`draw`/`return` 只是它的正负剖分 |
| 电池储存功率 `Voc*I` | 储存能量下降 | `storedEnergyJ` 的时间导数的相反数 |
| 欧姆功率 `I²R` | 热离开电芯、进入被点名的热端口 | 电池闭合式中的一项；若热节点收下它，合并边界时抵消 |
| 热端口功率 | 进入该节点 | 唯一 `ownerId` |
| 环境热功率 | 离开节点、进入边界温度库 | 单节点的 `environmentPowerW`，允许为负 |
| 机械驱动功 | 经相对自旋进入机械系统 | prototype `Wdrive`；不是绝对转子功率再记一次 |
| 耗散 | 离开机械储存 | 滑移、制动、悬架阻尼、径向阻尼各记一次 |

`Aexternal`（机械 `y[37]`）是各端口绝对功的尺度监视量。它不进入机械残差。

## 2. 四族边界

### 2.1 legacy

系统是 `vehicle::Experiment`：常质量质点沿固定坡度道路的 1 自由度。无悬架、无轮胎滑移、无转动惯量、无接触点力臂。驱动和制动作用于聚合接地点，气动和重力作用于质点。域反力 `domainReactionN` 只阻止倒退，实际功为零，不进积分。

储能只有平动动能 `m v²/2` 和势能 `m g z`，`z` 是沿路高度，初位参考使起点势能为 0。没有轮转动能、电池、燃油库存、热容。

| 端口 | 单位 | 符号 | 参考系 | 唯一所有者 |
|---|---|---|---|---|
| 驱动功 | J | 驱动力与位移同号时为正 | 道路 `+t` | `workJ` 的驱动部分 |
| 正气动功 | J | 气动力 `>0`（顺风推动）才进入 `workJ` | 道路 `+t` | `workJ` |
| 制动、滚动、负气动 | J | 积分保持非负 | 道路 `+t` | `dissipatedEnergyJ` |
| 重力 | J | 势能增加为上坡 | 世界 Z | `potentialEnergyJ`，不再计入 `workJ` |

残差是 `ΔK + U - work + dissipation`。ICE 与 EV 只是假定扭矩表，注释写明无发动机制动、换挡、再生、效率、燃油或 SOC。这条链没有化学闭合，也没有电池闭合。

### 2.2 extended

系统是 `ExtendedExperiment` 的非 dynamic 配置。车体平动加两条轴组转动，DP5(4) 同时积分运动和能量。气动默认是体轴阻力；显式地图气动另有六分量通道，侧向层不在这条纵向能量残差里。

储能：平动动能、两条轴组转动能、道路势能 `m g s sinθ`。轮胎有两个热容节点，发动机有一个热容节点。这些热容不属于机械残差。

| 端口 | 状态槽 | 单位 | 符号 | 所有者 |
|---|---|---|---|---|
| 轮端驱动功 | `SOURCE` | J | `Tdrive * ω` 之和 | 机械 `workJ` 的源项。是轮端功率，不是燃油或电池功率 |
| 气动功 | `AERO` | J | `F_aero * v`，可正可负 | 同一 `workJ`。不按 legacy 拆成“正功/负耗散” |
| 滑移 | `SLIP` | J | `slipVelocity * Fx`，积分拒绝变负 | 机械耗散。全额离开机械账 |
| 制动、滚动、发动机制动 | `BRAKE`、`ROLL`、`ENGINEBRAKE` | J | 阻力矩乘轴速，积分拒绝变负 | 机械耗散 |
| 轮胎受热 | `TIREHEAT` | J | `0.8 * slipPower` | 轮胎节点输入。不是第二个滑移账 |
| 轮胎冷却 | `TIRECOOL` | J | 可因环境更热而为负 | 轮胎节点与环境 |
| 发动机受热 | `ENGINEHEAT` | J | 假定外源 `8000 + 0.30 * …` W | 外热源。不是 `mdot*LHV - Pshaft` |
| 发动机冷却 | `ENGINECOOL` | J | 随车速和温差 | 发动机节点与环境 |
| 域反力 | 不积分 | N | 静止且净力向后时出现 | 零功 |

机械残差含轮转动能：`K_trans + K_wheel - K0 - work + dissipation + U`。热残差是两条轮胎热容变化加发动机热容变化，减去轮胎净热、减去发动机净热。EV 分支把附件功率从可用驱动扭矩里扣除，注释写明这既不是电池功率也不是 SOC，且没有再生。

滑移功率全额进入机械耗散，同时只有 80% 进入轮胎节点。若系统边界含轮胎热容，那 80% 是内部转移，其余 20% 离开本模型、不再跟踪。把机械滑移耗散和轮胎受热再加一次，会把这 80% 算两次。

### 2.3 dynamic

dynamic 复用 extended 的机械和轮胎热槽，并另挂燃油桥。它不是 extended 账本的一个可相加后缀。

与 extended 的边界差异：

- 坡度为 0，不沿用 extended 的坡道势能通道。
- `frontFraction` 固定为 0，驱动和发动机制动只在后轴。
- `engineThermalAndBoostSupported=false`。热残差只有两条轮胎，不含发动机热容。
- 燃油、附件、传动损失、轴功、发动机机械功、后轴机械功是额外积分，不进入机械残差。
- 质量冻结。燃油库存下降不改变 `M`、质心或惯量。

曲轴顺序是：机械图净扭矩，减去 `P_accessory / ω`，得到传给 `FixedRwdModel` 的轴扭矩。燃油侧检查 `enginePower = net * ω = shaftPower + accessory`。附件焦耳的所有者是曲轴外机械负载，不是轮端 `SOURCE`，也不是燃油化学能。`AccessoryOwnership` 除 `ExternalCrankshaftMechanical` 以外在 `fuel.cpp` 被拒绝，包括 `FuelChemical`。

传动端口所有者是 `rwd.cpp`：`loss = Ps - Pr`，并拒绝负损失。驱动时输入功率是 `Ps`、输出是 `Pr`。反拖时输入是 `-Pr`、输出是 `-Ps`，损失仍为 `Ps - Pr`。D2 夹具的代数是 `Ps=-7308 W`、`Pr=-9744 W`、`loss=2436 W`。oracle 只重算这个代数，不把它当成重新跑过的 CTest。前轴传动扭矩恒为 0，不代表前轴接触力为零。

燃油账的所有者是 kg 和附件 J。BSFC 分支是 `kg/J * enginePower`，得到 kg/s；直接率分支本身就是 kg/s。两条路都不乘 LHV。DFCO 要求发动机机械功率域非正，且不能把负扭矩自动变成零油耗以外的化学热。

### 2.4 prototype

机械系统是 14 广义坐标的悬架整车。状态 38 项：`q[0..13]`、`v[14..27]`，然后

| 索引 | 名称 | 单位 | 残差中的符号 | 所有者 |
|---|---|---|---|---|
| 28 | `Wdrive` | J | 减去 | 相对自旋 `s_rel` 上的驱动扭矩 |
| 29 | `Waero` | J | 减去 | 参考点 Q 的体轴力/力矩功率 |
| 30 | `WroadTangent` | J | 减去 | 轮胎切向力点乘道路切向速度 |
| 31 | `Dslip` | J | 加上 | 接触滑移耗散 |
| 32 | `Dbrake` | J | 加上 | 制动矩乘相对自旋 |
| 33 | `Wsteer` | J | 减去 | 转向伺服矩乘转向速率 |
| 34 | `WroadNormal` | J | 减去 | 法向力乘路面升降速率 |
| 35 | `Dsusp` | J | 加上 | 悬架阻尼 |
| 36 | `Dradial` | J | 加上 | 径向阻尼 |
| 37 | `Aexternal` | J | 不进入 | 绝对功尺度，`max(1, excitationScale, Aexternal)` 用在既有机械预算 |

残差是 `E - E0 - Wdrive - Waero - WroadTangent + Dslip + Dbrake - Wsteer - WroadNormal + Dsusp + Dradial`，其中 `E = K + U`。`U` 含重力、弹簧和径向弹性。局部功率残差用同一组端口。既有接受检查把该残差限在 `0.001 * scale`。这是机械预算，不是未批准的 0.1% 温度门，本 issue 不改它。

`otherMechanicalLosses` 必须是 `explicitly-disabled-1`。没有另配的机械损失槽。

驱动功的共轭速度是相对自旋，不是绝对转子角速度。动力总成报告里的 `rotorAbsolutePower` 与 `carrierReactionPower` 之和等于 `T * s_rel`。两者是剖分，不是第三个输入。

#### 电池储存能、欧姆损耗：已经存在

`BatteryModel::storedEnergyJ(soc)` 存在。它是 `capacityC` 乘开路电压从 `socReference` 到 `soc` 的分段梯形积分，单位 J。电流方程是准静态 Thevenin：`I>0` 放电，`Vt = Voc - I R`，`Pdc = Vt I`，`Pohm = I² R`，`Pstored = Voc I = -dE/dt`。因此

```text
ΔE_stored + ΔdcNet + Δohmic = 0
```

`dcDraw` 与 `dcReturn` 满足 `dcDraw - dcReturn = dcNet`。把 `dcNet` 再加 `draw` 或再加 `return` 就是重复计入。低电流支 `I = 2 P / (Voc + sqrt(Voc² - 4 R P))` 在 `P=0` 连续。判别式为零被拒绝为光滑步。SOC 越界不夹持。温度依赖的 OCV 或容量被定义标志标出，且不进入 `storedEnergyJ`；一旦请求这种依赖，不能假装现有积分仍然闭合。

再生函数 `applyRegeneration` 存在，但只在负扭矩图已准入且电池端口功率为负时积分。机械吸收功率必须非负，且不得小于直流回收。差额记为摩擦制动焦耳，不是第二份电池充电。未准入时，只有显式 `regenDisabled`、摩擦制动足够且不要求再生，才保持库存并把回收记 0。这不是整车再生链路已经闭合。

#### 单节点热账：已经存在

`ThermalModel` 是一个节点：`C dT/dt = Σ Q_port - h (T - Tboundary)`。端口热必须非负，且每个 `ownerId` 唯一。环境功率 `h (T - Tboundary)` 向边界库为正，节点冷于边界时为负。常数热功率的闭式积分满足

```text
Σ Q_port,J - Q_environment,J - C ΔT = 0
```

纯冷却是 `Q_port=0`，不是一条负的损失端口。负端口热在实现里按所有权违规拒绝。

#### 当前联合向量是 49 项，不是 DES-062 的 50+n

`prototype_joint_internal.hpp` 的向量长度是 49。电池或热模型出现时，`preparePrototype` 把 `jointIntegrated` 设为真，并用这条向量同时积分机械 38 项和：

| 索引 | 内容 | 单位 |
|---|---|---|
| 38 | SOC | 1 |
| 39 | 放出电荷 | C |
| 40 | `dcNet` | J |
| 41 | `dcDraw` | J |
| 42 | `dcReturn` | J |
| 43 | 欧姆热 | J |
| 44 | 单节点温度 | K |
| 45 | `powertrain-source` 热 | J |
| 46 | `transmission` 热 | J |
| 47 | `battery-ohmic` 热 | J |
| 48 | 边界热，离开节点为正 | J |

热所有者只有这三个字符串。机械滑移、制动、悬架和径向阻尼不进入该节点。冻结身份文本是 `source+gear+battery-to-node;mechanical-losses-external`。

EDU 功率在 `sourceLossMultiplier = 1` 时是 `Pdc = Pshaft + Psource`、`Pshaft = Pwheel + Pgear`。热节点收下 `Psource`、`Pgear` 和 `Pohm`。合并电池与热节点后欧姆抵消：

```text
ΔE_stored + ΔU_thermal + ΔdcNet + Q_boundary - Q_source - Q_gear = 0
```

`sourceLossMultiplier ≠ 1` 时，热端口是 `m (Pmap - Pshaft)`，`Pdc` 不是 `Pmap`。把未缩放的图差再记成热，会重复或错记。`Pwheel` 进入机械 `Wdrive` 后，在含轮端的合并边界里与 `ΔdcNet` 中的对应部分抵消。机械耗散仍留在机械账外，不能再加进热节点。

正扭矩且 `forwardEfficiency ≠ 1` 时齿轮损失是 `(1-η) Pshaft`。负扭矩且效率不是 1 时，`PowertrainStagePort::evaluate` 直接 `UnsupportedShaftTopology`，不把正向效率反过来用。

`dcBoundaryPowerW` 的代码注释是外部台架域，不是电池库存。EDU 图要求这个域存在，联合积分又把同一个 `dcPowerW` 送进电池。本轮不能把台架和电池同时写成这份能量的所有者，也不能把域名写成已经有第二个积分槽。所有权等 #39 与 #43 的冻结合同，状态是待定。

## 3. 整车闭合还缺什么

以下每一项都还没有一条跨族、单所有者的整车闭合。库里已经有的电池和单节点热账不在此列。

1. legacy 没有转动能、热容、电储存或燃油。它的气动按符号拆进功和耗散，不能拿去填 extended 的有符号 `AERO`。
2. extended 的发动机热是外源，轮胎只收下 80% 滑移功率。缺燃料化学能、排气、电池和附件电能。
3. dynamic 有 kg 库存和曲轴附件功，没有 LHV、燃烧分担、排气焓，也不把缺的发动机热节点补上。传动损失有独立正值账，还没有热节点所有者。
4. prototype CLI 在 `headless.cpp` 的 `prototypeSession` 里固定 `PowerMapKind::IceFuelRate`，返回的会话定义不填 `battery` 和 `thermal`。联合积分只在这两个可选对象存在时启用。因此 main 上的 CLI 路径还没有电池或热账。库内会话测试可以构造联合对象；这不是 CLI 已经接入。#39 未合入。
5. 联合热节点不接收制动、滑移、阻尼。这些焦耳离开机械边界后不再有储存或环境端口。DES-062 的分配系数 `a_jl` 与显式外部汇没有落到这 49 个槽。
6. 没有 `Waux` 电能槽，没有 `Qexternal` 槽，没有 `mFuelUsed` 槽，也没有多节点导热。DES-062 写了这些目标，并写明 `evaluateJoint` / `trialJoint` / `advanceJoint` 是未来名字。当前符号是 `vehicle::app::joint::evaluate` 和 `advance`。不要把目标布局写成当前向量。
7. 载体反作用功率不是独立输入。绝对转子功率加载体反作用才回到 `Wdrive`。三份一起加会重复。
8. 再生的电池端口函数存在，但正向传动效率不能用于负扭矩，CLI 也还没有把负直流接进电池而不是外部域。#43 未开始，不能写成受限再生联合链路已经闭合。外部直流吸收不是电池再生。
9. 四族的 `workJ` 或等价功通道定义不同。oracle 用同一段假定力和位移得到 legacy 功 2000 J、extended 功 1500 J，机械能变化同为 1100 J。分开记账时变化一致，混用功通道则不一致。

## 4. ICE 化学项保持 unsupported

`PowertrainStagePort::requireChemicalClosure()` 始终以 `UnsupportedChemicalClosure` 失败，原因字符串是 `LHV/combustion/exhaust/inventory closure missing`。本设计不删除、不放宽、不给默认 LHV。

继续标为缺失、不得用本文件填数的量：

| 项 | 状态 | 原因 |
|---|---|---|
| 低位发热量 | 缺失 / unsupported | 没有 `official_spec` 或 `measured` 来源，也不允许 assumed 默认值冒充闭合 |
| 燃烧效率、排气焓、冷却分担 | 缺失 / unsupported | 没有燃烧或排气子模型 |
| 燃油化学库存能量 | 缺失 / unsupported | 现有库存是 kg，不是 J |
| 由 `mdot * LHV - Pshaft` 得到的发动机热 | unsupported | DES-035、DES-062 与 extended 外源热的现有禁令 |

燃油质量流率、BSFC、DFCO 和曲轴附件功可以继续按各自已有端口使用。它们不是化学闭合。

后续实现必须另立需求编号，本 issue 不分配新的 REQ。依赖关系是：

- 保持 DES-002 的“不做效率/LHV 反算”。
- 保持 DES-035 / DES-062 对 `mdot*LHV` 热源的禁止，直到有新的、经用户审核的需求明确打开化学边界。
- 在那之前，`requireChemicalClosure` 保持拒绝。
- 若只增加 kg 库存报告，仍须 `fuelChemicalClosure=false` 且 `massVariation=false`，并不得写入本热节点。

## 5. 假定工况与重复计入

可重跑检查是 `tools/issue-44-energy-boundary-oracle.py`。它只用 Python 标准库，不调用车辆二进制，也不注册成 CTest。命令：

```text
python3 tools/issue-44-energy-boundary-oracle.py happy
python3 tools/issue-44-energy-boundary-oracle.py failure
```

`happy` 应以退出码 0 结束。`failure` 应以内置的第二次欧姆计入和发明的 LHV 被检出而退出码 2。退出码 1 表示检查本身漏报。数值和退出码以核算卡为准。

| 工况 | 夹具 | 要核对的符号 | 重复计入时必须被拒绝 |
|---|---|---|---|
| 正功率 | `Voc=120 V`，`R=0.05 Ω`，`Pdc=1000 W`，`2 s` | `I>0`，`ΔE + dcNet + ohmic = 0`，`draw = dcNet` | `draw + dcNet` |
| 再生 | `Pdc=-400 W`，机械吸收 `500 W`，`2 s` | `I<0`，储存增加，回收 `= -dcNet`，摩擦制动是非负差额 | 吸收、回收和储存增量三项相加 |
| 纯冷却 | `Qport=0`，`C=1000 J/K`，`h=10 W/K`，`320 K → 300 K` 边界，`5 s` | 环境热离开节点，容量下降，闭合为 0 | 把容量下降再记成一份损失；用负端口冒充冷却 |
| 冷边界反向 | 节点 `290 K`，边界 `300 K`，端口仍为 0 | 环境热为负，闭合仍为 0 | 把负环境热夹成 0 |
| 边界功 | 驱动 100 J、气动 -20 J、滑移 30 J、制动 10 J、转向 5 J、悬架 15 J、径向 5 J | 机械残差为 0 | 把气动或转向折进滑移；把 `Aexternal` 减出残差 |
| 链路抵消 | `Pwheel=900`，`Pgear=100`，`Psource=190`，`Pohm=50`，环境 40，单位 W，时长 1 s | 欧姆在电池与热节点之间抵消 | 合并边界再加一次欧姆 |
| 损失缩放 | `m=0.5` | 热端口是缩放后的源损失 | 用未缩放的 `Pmap-Pshaft` 充当热端口 |
| 载体剖分 | 转子 1100 W、载体反作用 -200 W | 和为相对自旋功率 900 W | 三者再相加 |
| 账本拼接 | 同一力和 10 m 位移 | 两套账各自闭合，功通道 2000 J 对 1500 J | 把 legacy 耗散加到 extended 功上 |
| 反拖符号 | `Ps=-7308 W`，`Pr=-9744 W` | 损失 `+2436 W`，输入减输出等于损失 | 把负的轴功率当成负损失 |
| 化学 | LHV 缺失，以及任意数值 LHV | 两种都拒绝 | `mdot * 43 MJ/kg - Pshaft` 不得成为热端口 |

这些夹具不调整产品容差。产品测试仍用原断言。oracle 的 `1e-8` 只判断这份手写代数，不是新的科学门。

## 6. 开发项、参数项、验证项

### 6.1 开发项

| 编号 | 内容 | 依赖 | 本轮 |
|---|---|---|---|
| D44-1 | CLI 是否把 `dcPowerW` 交给电池，以及 `dcBoundaryPowerW` 是否只保留为域 | #39 冻结合同 | 待定，不实现 |
| D44-2 | 负扭矩、反向传动损失、机械制动与电池回收的唯一分配 | #43，且须在 #39 之后 | 待定，不实现 |
| D44-3 | 机械耗散进入热节点或显式外部汇，二者只选一种 | 新 REQ；不能提前占用 DES-062 未落地的 `a_jl` | 未完成 |
| D44-4 | 49 槽与 DES-062 的 50+n、`Waux`、燃油 kg 槽是否合并 | 新 REQ，且不得把未来 API 名写成已有符号 | 未完成 |
| D44-5 | 化学闭合 | 新 REQ 与用户审核；此前保持 `requireChemicalClosure` 拒绝 | 禁止在本 issue 实现 |

### 6.2 参数项

| 参数 | 本轮来源 | 缺口 |
|---|---|---|
| 原型 OCV、内阻、容量、热容、传热系数、边界温度 | 调用方提供的定义；测试夹具为 `assumed` | 不是实测电池包 |
| 传动效率、源损失倍率、轮端份额 | 动力总成定义 | 反向效率合同缺失 |
| LHV、燃烧效率、排气焓、燃料化学能 | 缺失 | 保持缺失 |
| 实车质量、轮胎、循环和热边界 | 缺失 | 不给实车误差 |

### 6.3 验证项

| 项 | 作用 | 不能证明 |
|---|---|---|
| issue-44 oracle 的 happy / failure | 符号和重复计入的代数 | 二进制、实车或科学验收 |
| issue 正则中的既有 CTest | 只在本轮实际重跑并记录退出码后，才算本轮回归 | 零匹配或历史日志不算新通过 |
| `prototype_session` 中已有的联合恒等式 | main 上库内夹具曾表达 `ΔE + dcNet + ohmic = 0` 和三热端口进入单节点 | 不证明 CLI 已走该分支，不证明 #39 完成 |

没有测量数据的任务保持未完成。本文不给出实车精度结论。

## 7. 阻塞

| 原因 | 后果 |
|---|---|
| #39 冻结合同未形成 | 电池端口与外部直流域的所有者待定 |
| #43 冻结合同未形成 | 再生不能从电池函数外推成整车链路 |
| 不允许发明化学或电化学子模型 | LHV、熵热、温度依赖容量保持 unsupported |
| 科学验收 EXCLUDED，且没有独立 holdout | 不能改验收状态，也不能写精度百分比 |
| 本会话不是独立复核 | 设计保持未复核 |

## 8. 状态变更草案

本节只存在于本文和 issue-44 核算卡。不修改 `docs/CURRENT_STATUS.md`、`docs/ACCEPTANCE_CONDITIONS.md`、`docs/PHYSICS_AERO_STATUS.md`、ledger 或 `status.json`。

| 文档与对象 | 草案所见状态 | 建议 | 本轮落盘 |
|---|---|---|---|
| 科学验收 | EXCLUDED | 保持 EXCLUDED | 否 |
| 1% 细化门、2% CFD 门 | 冻结 | 不改 | 否 |
| 0.1% 温度门 | 未批准 | 仍不批准 | 否 |
| 整车能量闭合 | 未闭合 | 仍未闭合。电池储存能、欧姆账和单节点热账保留为已有局部账 | 否 |
| ICE `requireChemicalClosure` | 拒绝 | 继续拒绝 | 否 |
| #39、#43 | 未合入本基线 | 依赖标为待定 | 否 |
| DES-064 | 新草稿 | 待独立复核；复核前不是已接受设计 | 仅本文件 |

草案结论：没有一条状态可以从“未验证”改成“已对比”或“已闭合”。
