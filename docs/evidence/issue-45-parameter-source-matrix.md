# issue-45：物理模块参数来源、适用域与独立验证缺口矩阵

| 字段 | 内容 |
|---|---|
| 编号 | issue-45 专属盘点卡。未领取中央 `EVD-` 编号，不改 `ACCEPTANCE_CONDITIONS.md`、`PHYSICS_AERO_STATUS.md` 或其他中央状态列 |
| 对应需求 | 本卡不新开 REQ。未开发能力在获预算前保持缺口 |
| 作者 | Agent-DATA。运行元数据模型名 `grok-4.7-high-fast`。会话 `bc-53057838-6839-5121-8690-3614c05cd4fe`。该名称来自本轮运行元数据，不是提供方对模型家族的独立证明 |
| 结论 | **未验证**。科学验收保持 **EXCLUDED**。本文是 `c192e6ec07e956f601236f6691958c90b2a3360a` 上的只读盘点，不是整车精度、气动准入或 #39/#42/#43 的完成声明 |
| 独立复核 | 未做。本会话是执行者，不是把关 1 或把关 2 |

盘点日：2026-11-16。源码基线：main `c192e6ec07e956f601236f6691958c90b2a3360a`。工作树 `/agent/repos/indigit-cat`，分支 `codex/issue-45-data-matrix`。#44 的设计与其 `issue-44` 证据不在本卡写入范围内；本分支从上述 main 切出时，工作树中没有 `issue-44` 文件。

1% 细化门、2% CFD 门保持原文。0.1% 温度门未批准。不按测试个数、注册比例或代码行数给出完成百分比。下文的 97 与 379 只是 CTest 注册计数。

## 1. 本轮环境与已执行命令

本机是 Linux 云端执行环境，不是 `docs/ENVIRONMENT.md` 里的 Windows 参考机，也不是 #31 的用户 Mac。工具链以本轮命令输出为准。

| 项 | 本轮读数 |
|---|---|
| OS | Linux 6.12.113+，x86_64 |
| CPU | `Intel(R) Xeon(R) Processor`，4 核 |
| 内存 | `free -h`：总计 15 GiB，可用约 4.9 GiB。这是该命令的读数 |
| 磁盘 | `/` 可用约 246 GB（配置后 `df`） |
| 编译器 | `/usr/bin/c++` 为 Clang 18.1.3；另有 g++ 13.3.0。CMake 选用 Clang 18.1.3 |
| CMake / Ninja / Python | CMake 3.28.3；Ninja 1.11.1；Python 3.12.3 |
| clang-format | 不在 PATH。本轮未改 C++，`format-check` 为 NOT_RUN |

首次 `cmake -S . -B /tmp/issue45-ctest -G "Unix Makefiles" -DVEHICLE_DESKTOP=OFF` 在链接探测阶段失败：`/usr/bin/ld: cannot find -lstdc++`，CMake 打印 `Configuring incomplete, errors occurred!`。该残缺目录上的 `ctest -N` 曾打印 `Total Tests: 0`。这个 0 是配置失败，不是“物理测试不存在”，本卡不采用。

随后只在本虚拟机安装 `libstdc++-14-dev` `14.2.0-4ubuntu2~24.04.1` 与 `ninja-build` `1.11.1-2`，未写入仓库、未改依赖清单。重配命令：

```text
cmake -S /agent/repos/indigit-cat -B /tmp/issue45-ctest -G Ninja -DVEHICLE_DESKTOP=OFF
```

退出码 0，耗时 0.252 s。然后：

```text
ctest --test-dir /tmp/issue45-ctest -N -R '^(tire.|wheel_contact.|component.|component_dynamics.|suspension.|prototype_drive.|lateral.|extended.|prototype_electrical.|prototype_thermal.)'
```

退出码 0，`Total Tests: 97`，第二次计时约 0.013 s。标准输出对每个匹配项打印 `Could not find executable`，因为本轮没有编译二进制。这 97 个名字与生成的 `CTestTestfile.cmake` 用同一正则筛出的 97 个名字集合相同。全库注册 379 项。未执行这 97 项，也未执行其余测试。

EPA 转录核对：

```text
python3 tools/verify-baseline-epa.py
```

退出码 0，输出 `EPA baseline transcription: OK`。该脚本只核对归档 CSV 哈希和 `.params` 里已有 EPA 字段的重算，不证明车辆模型。

未下载厂家 CAD，未拉取 Figshare / Hugging Face 原件，未启动 CFD，未把第三方原件加入提交。

## 2. 标定与验证的划分

同一来源、同一样本不能兼作标定和独立验证。当前没有一份已准入的整车标定集，因此也没有把同一份数据同时放进验证集。

| 数据 | 本轮角色 | 可否改作另一角色 |
|---|---|---|
| `simulation.hpp` / `extended.hpp` 默认值，`tests/data/prototype/*.json`，`adapters/aero/examples/assumed-*.aeromap` | `assumed` 合成夹具。测试检查的是这些夹具自身的方程、拒绝路径和哈希 | 不能改标成 `measured` 整车验证。`prototype_validation_gate.hpp` 把标定集和合成集与实测整车保留集分开；冒充实测保留集会被拒绝 |
| `data/baseline/*.params` 中已填的 EPA 标签字段 | `official_spec`，只作 US 2024 身份与标签转录 | 动力学求解器不读这两份文件。它们不是动力学标定集，也不是动力学验证集 |
| 两份 `.params` 里值为 `missing` 的字段 | 缺失 | 保持缺失。不用 D3、G80、TORCS、VDrift、Chrono 示例或模型默认值填入 |
| Argonne D3 2020 Model 3 Dual Motor Long Range | 该身份自己的 `measured` / 标签记录 | 与 US 2024 Model 3 RWD 不是同一车。不进入该后驱基线的标定，也不进入其验证 |
| 仓库内 DrivAerNet / DrivAerNet++ 六份小表 | 已跟踪的 CFD 系数/设计表，`estimated` 元数据 | 不是 US 2024 量产车的标定或验证，也不是六分量地图准入 |
| Loughborough 风洞、AhmedML/DrivAerML `run_1`、历史 OpenFOAM `req033` | 本 checkout 原件缺失。#31 的 Mac 结论见 §4.7 | 未取得完整、同几何、同参考点的原件之前，不分配标定角色或验证角色 |
| TORCS、VDrift、Chrono 示例 | 第三方示例，许可分别为历史登记的 GPL-2.0、GPL-3.0、BSD-3-Clause | 不作为本项目基线的标定或验证 |

`src/wheel_contact.cpp` 在来源为 `calibrated` 时拒绝相同的标定组与保留组、相同的两组哈希，以及同时出现在两组里的 run。同类检查还在装配、目录、约束和阶段端口的来源记录里。这些检查只在调用方提交 `calibrated` 记录时触发。当前夹具的 `calibration` 字段是 JSON `null`，来源是 `assumed`，所以它们现在没有一组“已划分的标定样本/验证样本”，只有“禁止将来重叠”的入口。

真实数据不足的参数保持 `assumed`，不确定度写 **缺失**。不编造厂家值。

## 3. 已有的受限模型，以及尚未开发的能力

下表“已有”指 `c192e6e` 源码里能被点名的实现。列入本表不构成继续开发的承诺。#39、#42、#43 的产品接入标为 **待定**，等那些 issue 的实际接口落地后再改本矩阵。

| 模块 | `c192e6e` 上已有的受限实现 | 尚未开发，本卡不承诺实现 |
|---|---|---|
| 纵向 | `Experiment`：单自由度、固定速比、无离合器/燃油/电池/再生。`ExtendedExperiment`：两轴组滑移、记忆性固定扭矩分配、演示换挡时间和集总热 | 把固定分配升级成物理差速器；把演示换挡升级成换挡控制 |
| 侧向 | 线性二自由度自行车模型，参数 `assumed`。扩展模型在接受步上耦合该层，并做准静态左右载荷诊断 | 非线性侧向、侧倾自由度、与 Magic Formula 联合滑移的整车操纵验证 |
| 四轮 | `ComponentVehicle`：FL/FR/RL/RR 参考几何与质量分解，不施加力、不提交运动状态。`FourWheelContact`：每级四轮求值 | 任意拓扑多体。参考几何不是多体求解器 |
| 悬架 | `component-guided-seven-vertical-1`：固定四轮导向、预载、径向轮胎、DP54。拓扑合同是固定的 | 任意拓扑、任意硬点机构 |
| 轮胎 | OCD MF 5.2 的 Fx/Fy 稳态求值；无目标轮胎默认值。接地输出一条接触扳手，`mfAligningMomentSupported = false`；温度和压力只做域检查 | 瞬态轮胎；MF 原生 My/Mz 六分量轮胎 |
| 气动 | AeroMap 导入与平面 Fx/Fy/Mz 消费；`prototype_aero` 只接受显式 `assumed` 的 `fixture_only` 扳手变换。DES-036 工程接口在 main 上为 FROZEN，质量方法仍为 PROPOSED / UNFROZEN，`map_eligible=false` | 真实 CFD 地图准入与 #42 的阶段气动 CLI 消费，**待定** |
| ICE | 一维演示扭矩表；扩展模型的假定涡轮/换挡时间；燃料模块按显式 kg/s 图做轴功记账，无化学闭合 | 厂家 MAP、标定油耗和与整车循环的独立对照 |
| EDU | 库内 `PowerMapKind::EduDcPower` 合同存在。当前 CLI `prototypeSession` 把每张图写成 `IceFuelRate`，单位串为 `rad/s;N*m;kg/s` | #39 的 CLI 电驱动/电池接入 **待定**。不能把库合同写成 CLI 已选 EDU 直流功率图 |
| 电池 | `BatteryModel`：准静态 Thevenin，默认 OCV 不随温度变化。`PrototypeSessionDefinition::battery` 是可选槽。`prototypeSession` 的返回语句不设置该槽 | CLI 电池联合积分是 #39，**待定**。再生联合链路是 #43，**待定**。老化、熵热不在本实现 |
| 热 | `ThermalModel`：单节点、一个热容、一个边界换热。扩展模型另有集总轮胎/发动机温度，热量来自假定外源。CLI 不设置 `thermal` 槽 | 多节点热管理。#39 的 CLI 热状态接入 **待定**。0.1% 温度门未批准，单节点阈值不是该门 |

`definition-ev.json` / `definition-ice.json` 的 `capabilities` 把 battery、thermal、regeneration、transient_cfd 等写成 `state: unverified`，原因是 “definition fixture only; runtime and measured sources missing”。这些条目是定义夹具里的未验证标记，不是已交付能力。

## 4. 参数、单位、来源与验证入口

适用坐标系：右手、Z 向上；车体 X 向前、Y 向左。下表单位均为该量的 SI 单位。许可栏写本轮能核对到的资产许可或“原创假定”；仓库根目录没有单独的项目 LICENSE 文件，`LICENSES-PENDING.txt` 仍是未关闭台账，本卡不补做许可批准。

### 4.1 纵向一维演示

源码 `include/vehicle/simulation.hpp` SHA-256 `f202fe54592d04f83d1bac95a836e8be81ef38e19865ace504b98308463d5107`；实现 `src/simulation.cpp` SHA-256 `2115fa9102f1d287d801b97428382b702d52013228e5288499d6f8624d36d227`。头文件写明 provenance `assumed`、validation `unvalidated`、无厂家归属。适用对象是未冻结身份的 M0 演示，不是 US 2024 330i 或 Model 3。不确定度：缺失。

| 参数 | 值 | 单位 | 来源 |
|---|---:|---|---|
| massKg | 1600 | kg | assumed |
| wheelRadiusM | 0.32 | m | assumed |
| dragAreaM2 | 0.65 | m² | assumed |
| rollingCoefficient | 0.012 | 1 | assumed |
| frictionCoefficient | 0.9 | 1 | assumed |
| airDensityKgM3 | 1.225 | kg/m³ | assumed |
| gravity | 9.80665 | m/s² | 源码常量，演示用标准重力 |
| electricRatio / electricTorqueNm / electricPowerW | 9 / 260 / 90000 | 1 / N·m / W | assumed。扭矩在 `omega <= 90000/260` 时取 260，否则取 `90000/omega` |
| combustionRatio | 10 | 1 | assumed |
| engineRpm | 800, 1500, 2500, 4000, 5500, 6500 | 1/min | assumed |
| engineTorqueNm | 110, 160, 210, 220, 175, 0 | N·m | assumed。低于 800 1/min 夹在首点，不低于 6500 1/min 时输出 0 |
| durationS 上限 | 3600 | s | 演示运行界，不是车辆数据 |

无发动机倒拖、换挡、再生、效率、燃油或 SOC。独立验证入口：§5 G-LONG。本轮 NOT_RUN。

### 4.2 扩展纵向、固定分配与演示换挡

`include/vehicle/extended.hpp` SHA-256 `d07274e0edcee691595b4c8456609ab3d7d4d32d35a4bfb0e84dfe4b89698d80`。`assumedExtendedDemo` 使用 `ExtendedConfig` 默认值，只改动力类型；电动演示把 `frontDriveTorqueFraction` 设为 0。代码注释写明这是原创假定演示，并写明它不是 BMW 规格、厂家传动比或标定。头文件中的 “G80-inspired” 只是注释用词，不把任何数标成 BMW `official_spec`。`docs/BASELINE_PARAMETERS.md` §4 已拒绝用 G80 数字代替 330i。身份未冻结。不确定度：缺失。许可：原创假定。

| 参数 | 值 | 单位 |
|---|---:|---|
| payloadKg / accessoryPowerW / roofDragAreaM2 | 0 / 1000 / 0 | kg / W / m² |
| ambientTemperatureK / roadTemperatureK | 293.15 / 293.15 | K |
| tirePressurePa | 240000 | Pa |
| initialEngineTemperatureK / initialTireTemperatureK | 313.15 / 293.15 | K |
| tireHeatCapacityJPerK / engineHeatCapacityJPerK | 18000 / 85000 | J/K |
| tireGripOptimalTemperatureK / engineDerateTemperatureK | 333.15 / 383.15 | K |
| wheelInertiaKgM2 / tireStiffnessN | 2.4 / 70000 | kg·m² / N，每个轴组 |
| slipRegularizationMps | 1 | m/s |
| turboRiseTimeS / turboFallTimeS / shiftDurationS | 0.7 / 0.3 / 0.18 | s |
| finalDriveRatio | 3.46 | 1 |
| gearRatios | 4.8, 3.1, 2.2, 1.7, 1.3, 1.0, 0.82, 0.68 | 1 |
| wheelbaseM / cgHeightM / frontStaticLoadFraction | 2.85 / 0.50 / 0.50 | m / m / 1 |
| frontTrackM / rearTrackM / frontRollStiffnessFraction | 1.60 / 1.60 / 0.50 | m / m / 1 |
| crossWindDragAreaM2 | 1.6 | m² |
| frontDriveTorqueFraction | 燃油默认 0.35；电动工厂函数 0 | 1 |
| lateralAssumed | 见 §4.3 默认值 | 见 §4.3 |

固定分配是无记忆的理想比例，代码声明它不是中央差速器。`shiftDurationS` 与 `ShiftPhase` 是演示换挡时间，不是换挡控制器。发动机热流注释写明是假定外源，不是燃料化学。侧向层不进入 DP5 连续状态。独立验证入口：§5 G-LONG、G-LAT。

### 4.3 侧向

`include/vehicle/lateral.hpp` SHA-256 `8eaa98c5fdb7d12f57c36bfe0ae949d78110d76dcfa2b5888e75404075733c7a`。`docs/LATERAL_MODEL.md` 与头文件都把默认值标为 `assumed`，并写明它们不是任何车型的参数。适用域是常速、小侧偏、线性胎、无侧倾的解析模型。最低车速常量 0.5 m/s。不确定度：缺失。

| 参数 | 值 | 单位 |
|---|---:|---|
| massKg | 1500 | kg |
| yawInertiaKgM2 | 2500 | kg·m² |
| frontAxleToCgM / rearAxleToCgM | 1.2 / 1.5 | m |
| frontCorneringStiffnessNPerRad / rearCorneringStiffnessNPerRad | 60000 / 60000 | N/rad |

扩展模型接入时用配置总质量替换 `lateralAssumed.massKg`。轴距 1.2+1.5=2.7 m，与 §4.2 的 `wheelbaseM` 2.85 m 不是同一套底盘。`docs/LATERAL_MODEL.md` §6 已记录侧向几何与纵向几何不是同一套实测底盘。独立验证入口：§5 G-LAT。解析自检只证明代码实现了所写线性方程。

### 4.4 四轮参考几何与质量

`include/vehicle/component_vehicle.hpp` SHA-256 `977c74b14769eef55b8750ac07f7c6a897d77f1d7bbee30f4a00ace8f40661ff`。合同 `component-reference-geometry-1` / `component-mass-partition-1`。每个几何和惯量字段都要带 `SourceRecord`；缺参数、未知来源、非有限值会被拒绝。库不提供 US 2024 默认底盘。

`tests/data/prototype/definition-ev.json` SHA-256 `5b6ffaa3c61fff358447ac0ff2cc80aea04a43679012266cc1bf2ef6afe84757`，与 `ev-assumed.json` 内嵌的 `definitionSha256` 一致。`definition-ice.json` SHA-256 `bf1d6fd0a8da5a745b95f1cc891b5591dd2aa9cbe7728fb15a82caa343d16630`，与 `ice-assumed.json` 的内嵌哈希一致。两份定义的域说明是 “freeze and roundtrip only” 与 “not runtime, real vehicle, feasibility or scientific validation”。其中底盘 `massKg=1000`、车轮 `massKg=50`，来源 `assumed`，`sourceHash` `8daec1d7aa62a1a442732afb9f2a81c77428ef45420632d12ac6731db961c9de`，`uncertainty` 为 `missing`，`calibration` 为 `null`。这组 1000/50 kg 是数学夹具，不替代 §4.5 的运行夹具，也不替代 §4.12 的缺失整备质量。

独立验证入口：§5 G-4W。

### 4.5 悬架与四轮运行夹具

`include/vehicle/component_suspension.hpp` SHA-256 `d870a2179452a6b4e89738f776eed21f7b99f1bbca6f513a879d3843ec931c19`。合同包括 `component-guided-seven-vertical-1`、`preloaded-guide-radial-1`、`dormand-prince-54-full-guided-1`。状态坐标是固定的 14 维导向模型，不是用户自定义拓扑。

当前 CLI 运行夹具：

| 文件 | 字节 | SHA-256 | 身份 |
|---|---:|---|---|
| `tests/data/prototype/ev-assumed.json` | 5983 | `f3fca1b0c0828051cf51c8e394f74636077cf7d316f00efe1d14d91ec1475660` | `assumed-definition-ev`，`configurationId=task30-ev-assumed-cli` |
| `tests/data/prototype/ice-assumed.json` | 5975 | `9c164a9f594149a7b185d078b13ea1ef8d0d383464d3ff5f87c564a0859d0d51` | `assumed-definition-ice`，`configurationId=task19-ice-assumed-cli` |

两份夹具的来源对象都是 `assumed`，`uncertainty` 为 `missing`，`licenseStatus` 为 `original assumption`，`calibration` 为 `null`。共同的运行数：

| 参数 | 值 | 单位 |
|---|---:|---|
| gravityMps2 | 9.80665 | m/s² |
| stepS / endTimeS | 0.001 / 0.003 | s |
| spinInertiaKgM2 | 2 | kg·m² |
| springRateNpm / damperNspm | 40000 / 2000 | N/m / N·s/m |
| radialRateNpm / radialDamperNspm | 200000 / 0 | N/m / N·s/m |
| installationLengthM | 0.5 | m |
| rotorMassKg / rotorTransverseInertiaKgM2 | 45 / 1 | kg / kg·m² |
| temperatureK / pressurePa | 300 / 240000 | K / Pa |
| contact.vEpsilonMps | 0.5 | m/s |
| transmission.ratio / forwardEfficiency | 2 / 0.9 | 1 / 1 |
| wheelShares | 0, 0, 0.5, 0.5 | 1 |
| requestedTorqueNm | 25 | N·m |
| longitudinalSpeedMps / pitchRateRadS | 6.4 / 0.2 | m/s / rad/s |

`headless.cpp` 的 `prototypeSession`（SHA-256 `e74935baceeb5da853a5cead440fd3ac9b544da1fc3bb3d4eeaf033b8e2100ec`）把传动拓扑写成 `equivalent-massless-fixed-share-1`。这是无质量的固定轮间份额。独立验证入口：§5 G-SUSP。

### 4.6 轮胎与接地

`include/vehicle/tire.hpp` SHA-256 `3cb1e75a34fec18d2f31cc899dae09e8dce82c77b0da324429140420ddef5cdb`。头文件标明它是 OCD `94f8fb187fb0ed22bba1d809bd74f66d1ff75af4` 的移植，文件头许可证 Apache-2.0。缺省系数是 NaN，求值前必须显式给出并带 provenance。力在接触点作用于车辆，单位 N。`kappa` 无量纲，`alpha_public` 与 `gamma` 为 rad。

`include/vehicle/wheel_contact.hpp` SHA-256 `028399ebaa21fdcea0a58b249bf44955b0c01527a811d5f7e011f87d5853cdfb`。系数约定 `OCD-94f8fb1-SI-N-rad`。温度与压力的模型标记是 `domain-only-1`。回正力矩支持标记为 false。`src/wheel_contact.cpp` SHA-256 `1d6b9e5b2a6d50b315a09d3f1ea47fd92d3600affbc1dc56730b5b91a6254eca`。

CLI 夹具里的 MF 系数是假定整数/零（例如 `FNOMIN=1000` N，多数形状系数为 0 或 ±1），域为法向载荷 100–10000 N、纵向速度 0–60 m/s、侧偏角 ±0.6 rad、温度 280–350 K、压力 180000–300000 Pa。这些数来自上述两份 JSON，不是轮胎试验。独立验证入口：§5 G-TIRE。

### 4.7 气动

`include/vehicle/aero.hpp` SHA-256 `e64a661c709778fe6ae3fa0f4bcd68a6919f5dd5b98ba0c9a0c7e4dcea51f929`。力 `F = q A [Cx,Cy,Cz]`，矩 `M = q A L [CMx,CMy,CMz]`，`q = 0.5 rho |v_rel|^2`，参考点到质心的力臂只转移一次。科学模式拒绝非零俯仰/侧倾。

`include/vehicle/prototype_aero.hpp` SHA-256 `f50a023b958fa134222fbf0acf0e06354e14f97bdb7ce546b1b0dc09f133ea01`。模块注释写明 DES-036 质量剖面仍是 PROPOSED / UNFROZEN，只接受显式假定的 `fixture_only`，不批准真实 CFD。main 上的 `docs/design/DES-036.md` SHA-256 `39a7a0ec7f4f962ca2e3416263f06fc4bef9b68111d9afea37382c1173538f77` 将工程接口标为 FROZEN，质量方法标为 PROPOSED / UNFROZEN，并保持 `map_eligible=false`。历史 C 摘要三网格 15132 / 51912 / 121056 单元，末两级最大约 7.07%，已越过 2% 门。本轮未重跑该包。

仓库内假定地图：

| 文件 | 字节 | SHA-256 | 来源 |
|---|---:|---|---|
| `adapters/aero/examples/assumed-planar.aeromap` | 1251 | `c6b3e6adeb1da9075cdbc854b0aa3f6f426a26bfb8f5783abc7d27288583e246` | assumed。参考面积 2 m²，参考长度 3 m，矩参考点 (0.7, 0.2, 0) m |
| `adapters/aero/examples/assumed-demo.aeromap` | 1335 | `b36de873aae34308fb651a17b5a0ffb997559595d70e254ff4d3fca1fe9e3d68` | assumed |
| `adapters/aero/examples/assumed-stage.aeromap.json` | 3673 | `3be09b5941ce49ac9658d34832dd7ca076e4314793cd72b58ad7e1ea7817f7d5` | assumed |
| `adapters/aero/examples/assumed-stage-approved.aeromap.json` | 5013 | `e07e9252daeb4b45faf8d2e764370edc921ebc458734afdd6c3e0c7fc15e7fcb` | 文件名里的 approved 只是夹具策略名。它不是真实地图获准 |
| `tests/data/model-identity/c939731/assumed-planar.aeromap` | 1283 | `e5325a55348c814f74ea42ff3ff5dc2932595420e49004daf2d077f55d9d7ef5` | assumed |

本 checkout 不存在 `car-data/Mean Results`、`external-cfd/req033`、`external-cfd/drivaer`。本轮没有搜索用户 Mac。沿用 #31 评论（2026-11-14）和已在 main 上的 `docs/design/DES-036-drivaer-sources.md`（SHA-256 `130e150e8de9bb92b74472e4c1438d110965813ac5f470255f25710cc2c12393`）：

| 资产 | #31 / DES-036 来源结论 | 本轮 |
|---|---|---|
| Loughborough 完整 `Mean Results`（105 文件，306,013,281 B，集合 SHA-256 `b9996663…109461`）与 ZIP（53,280,829 B，发布者 MD5 `9b8d0f86…dca66`） | Mac 未找到完整包 | 真实风洞准入 **blocked**。许可登记为 CC-BY-NC-4.0。部分文件曾在 Mac 上与登记哈希一致：三份力表与 `FASTBACK_Y=0_FlowField_Mean.dat`（8,605,768 B，SHA-256 `25a150c2…b7dc`）。部分命中不是完整集合，本卡不把它写成已准入测量 |
| AhmedML / DrivAerML `run_1` | Mac 未找到 | **缺失 / blocked**。登记许可 CC-BY-SA-4.0。`tools/cfd/dataset_registry.json` SHA-256 `c9a4f3c3bfb1a91116096024265c72ffe9a3c8ea73c389ab670b5c38ace1ab7f` 只保存预期哈希和 URL，文件本体不在本仓库 |
| 历史 OpenFOAM `external-cfd/req033` | Mac 未找到 | **缺失 / blocked**。即便历史摘要存在，末两级约 7.07% 已不满足 2% 门，不能当作已验证气动 |

`car-data/drivaernet/` 六份已跟踪小表与 `SHA256SUMS.txt` 逐项一致（本轮重算，6/6 MATCH）：面积表 197291 B `1b789ee3…3268f`，Cd 表 273749 B `0df89b29…09886`，参数表 1441150 B `95708266…6a7bd`，以及 test/train/val 设计号 17155 / 86235 / 17048 B。DES-036 来源文把 DrivAerNet++ 记为 `estimated` CFD 小表，并写明六分量、同几何三级网格和完整场没有闭合。它们不进入标定，也不进入验证。

#42 的阶段气动消费与 CLI 接入 **待定**。独立验证入口：§5 G-AERO。

### 4.8 ICE 与燃料

`include/vehicle/fuel.hpp` SHA-256 `03f0f47bfc0f480998c01e6c7e8945faca8bdaeb2f468eb0fc287cab10c52360`。S0 只做燃料求值和区间记账，单位 kg/s 与 W 按端口合同；没有化学能闭合，也没有整车质量。来源枚举含五类，但没有随本仓库进入求解器的厂家 MAP。

一维 ICE 扭矩表见 §4.1。扩展模型的挡位、终传和换挡时间见 §4.2，全部 `assumed`。CLI 夹具的 `values` `[0.0002, 0.001, 0.0002, 0.02]` 被 `prototypeSession` 固定解释为 `IceFuelRate`，单位 kg/s；轴为 40–400 rad/s 与 0–40 N·m。`ice-assumed.json` 与 `ev-assumed.json` 走同一解析。因此名为 EV 的 CLI 夹具在当前 main 上仍是燃料率图，不是 EDU 直流功率图。`allowDcReturn` 在两份夹具里都是 false。独立验证入口：§5 G-ICE。

### 4.9 EDU

`include/vehicle/prototype_powertrain.hpp` SHA-256 `89cc237a5f3ea3f5d1dcbafd395a36e3cadb29fbef57fe08f0ba8156588f77e3`。`EduDcPower` 的图值单位是 W，并可带固定电压和温度。头文件把 `dcBoundaryPowerW` 写成外部台架边界，并写明它不是电池存量。当前 CLI 不选择这条种类。#39 **待定**。独立验证入口：§5 G-EDU。

### 4.10 电池

`include/vehicle/prototype_electrical.hpp` SHA-256 `15688335482ffcd17a4809a900f90a871584fee1ff1551065c91736d68fd52a9`。合同 `prototype-electrical-thevenin-1`。容量单位是 C；安时只能经 `coulombsFromAmpereHours` 换算。电流向外为正。OCV 默认不依赖温度；容量默认不依赖温度。再生命令与 `UnsupportedRegeneration` 是拒绝/门控路径。库注释写明这不是实测电池包，也不是整车再生结论。

`src/prototype_application.cpp` SHA-256 `aa42be34a49a0937a4b03326de0d6f7d7679628e46c5cfae5a8ceafcc7fa9ca5` 在 `battery_` 或 `thermal_` 有值时走联合积分。`prototypeSession` 不填这两个可选对象，所以当前 CLI 会话没有电池模型。定义夹具把 battery 标为 unverified。没有 US 2024 Model 3 的可用能量、内阻或 OCV；`.params` 的 `battery_usable_energy` 仍是 `missing`。#39 与 #43 **待定**。独立验证入口：§5 G-BAT。

### 4.11 热

`include/vehicle/prototype_thermal.hpp` SHA-256 `f14aaf1f4fef675cdbc4936839f6f980522afe478e2841063c3c11c72fc22848`。合同 `prototype-lumped-thermal-1`。状态是一个温度 K 和按端口记账的热量 J。`continuousTemperatureK` 是假定降额阈值。头文件写明它不是已批准的温度精度门。扩展模型的轮胎/发动机热容见 §4.2，是另一套集总假定，不与该单节点模型自动闭合。多节点冷却、冷却回路和 0.1% 温度门都不在本实现。#39 的 CLI 热状态 **待定**。独立验证入口：§5 G-TH。

### 4.12 基线标签字段（不进入动力学）

`docs/BASELINE_PARAMETERS.md` 在本轮编辑前 SHA-256 `5fe002a37c0786a35ea58dd38fa1321f7c0891ba26b8d053a754653e4e2053c5`。求解器继续使用 §4.1–§4.11 的 `assumed` 值，不读取这两份文件。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `data/baseline/bmw-330i-sedan-rwd-2024-us.params` | 2089 | `b806e97c6ca0c3f7f77366bc52582378798c3fd1233d914b034c5684840262d2` |
| `data/baseline/tesla-model3-rwd-2024-us.params` | 2051 | `54fff56aa90b29b63e91ddf43e0d960d36df4b6f4fca3ccc762f0dd4d5a6b174` |
| `car-data/epa/vehicles.csv` | 21752221 | `33e3caeb63f7161b4d46036b6d3cb48f50d4497e23cdb3d0b2f7ec15b7ac770a`，与文件内引用及核对脚本预期一致 |
| `car-data/epa/test-car-list/24-testcar-2025-05.xlsx` | 1533005 | `e3a5378fa5e6820861d705e36fd2f2046234be8d050026bcfde29f0b8e63a6f9`，与 §5 记录一致。本轮未打开工作表，未填 A/B/C 或试验质量 |

本轮从 id 46656 与 47909 重读的原始字段：

| 身份 | 原始字段 | 入库值 | 换算 |
|---|---|---|---|
| BMW 330i Sedan，2024，RWD，id 46656 | `drive=Rear-Wheel Drive`，`trany=Automatic (S8)`，`cylinders=4`，`displ=2.0`，`tCharger=T`，`fuelType=Premium` | 后驱；Automatic (S8)；8；0.002 m³；4；turbocharged=yes；Premium | `2.0 L × 1e-3 = 0.002 m³`。`fuelType1` 原文是 `Premium Gasoline`，入库用的是 `fuelType` 的 `Premium`。来源 `official_spec` |
| Tesla Model 3 RWD，2024，id 47909 | `drive=Rear-Wheel Drive`，`trany=Automatic (A1)`，`evMotor=192 kW ACPM 3-Phase`，`combE=25.4472`，`range=272` | 后驱；A1；192000 W；569.2376521 J/m；437741.568 m | `25.4472 × 3.6e6 / (100 × 1609.344) = 569.237652111668 J/m`。文件保存 569.2376521。`tools/verify-baseline-epa.py` 用相对容差 1e-9 接受该差，退出码 0。续航 `272 × 1609.344 = 437741.568 m`。192000 W 是 EPA 电机标签换算，不是峰值、持续或额定功率的已定义测量 |

许可：EPA `vehicles.csv` 的历史登记是美国联邦政府公开数据；`LICENSE-LEDGER-001` 仍要求逐文件核准，本卡不把该登记升级成新的再发布批准。不确定度：标签字段没有同时入库的测量不确定度，写缺失。不适用的空项保持 `missing`：质量、轴距、轮距、质心高、轴荷、CdA、轮胎、滚动半径、滑行 A/B/C、主减速比；BMW 另有挡位传动比、峰值功率/扭矩和扭矩曲线；Tesla 另有可用电池能量和电机峰值扭矩。

这组标签不参与标定，也不参与动力学验证。独立验证入口：数据仍 blocked，见 §5 G-LONG 的数据前置。

## 5. 验证缺口

每个缺口都给出工况、观测量、冻结门、数据前置、复跑命令和 blocked 条件。复跑属于数据准入之后的实现 issue。本轮没有产品或数据输入变更，这些命令均为 **NOT_RUN**。不要把 §6 的注册计数写成这些缺口已通过。

冻结门引用 `docs/ACCEPTANCE_CONDITIONS.md` §4 的现有文字：整车主要标量 ≤5% 仍阻塞；数值收敛末两级 ≤1%；封闭系统 10 s 能量漂移 ≤0.1%；CFD 三级网格关键系数末两级 ≤2%。0.1% 温度门未批准，不使用。归一化误差保持 `|计算−参考| / max(|参考|, 物理尺度)`，尺度须在运行前写定。

| ID | 工况与观测量 | 数据前置 | blocked 条件 | 准入后的复跑命令 |
|---|---|---|---|---|
| G-LONG | 身份分别固定为 US 2024 330i RWD 与 Model 3 RWD。平路滑行 10 s，以及一条事先冻结的加速/制动速度轨迹。观测量：速度 m/s、路程 m、轴荷 N、能量残差 J | 试验质量 kg、CdA m²、滚动半径 m、滑行 A/B/C 的 SI 定义，以及与标定样本不重叠的实测保留组。`.params` 仍缺这些字段，且求解器不读该文件 | 任一前置缺失、身份与 D3 2020 双电机混用、或用 §4.1 的 assumed 默认值充当参考 | 在对应实现 issue 的独占构建上重跑受影响的 `physics.` 与 `extended.` |
| G-LAT | 常速、固定小转角。观测量：稳态横摆增益、不足转向梯度、轨迹半径 | 与纵向同一身份的轴距、质心纵横向位置、横摆惯量和侧偏刚度；标定与保留样本分离。当前 1500 kg / 2.7 m 与扩展模型 1600 kg / 2.85 m 不能拼成一套车 | 没有同身份实测；线性域外的工况不能用本模型报通过 | 重跑 `lateral.` 与 `extended.lateral_turn`、`extended.lateral_load_transfer` |
| G-4W | 静止四轮载荷。观测量：FL/FR/RL/RR 法向力 N，左右和等于轴荷 | 轮心、触地点、簧上质量与惯量的 `SourceRecord`，单位 m、kg、kg·m² | `ComponentVehicle` 仍无 US 2024 定义；1000 kg 数学夹具不能当试验质量 | 重跑 `component.` |
| G-SUSP | 夹具已有的静止、加减速、单侧凸起和左右载荷，但参考值必须来自保留测量，而不是同一份 assumed JSON | 弹簧 N/m、阻尼 N·s/m、预载、质量、惯量的测量或官方来源，外加不重叠的保留工况 | 当前 0.003 s 夹具是合成自检。没有道路测量前不能报悬架精度 | 重跑 `suspension.` 与 `prototype_drive.`。`suspension.refinement` 在 CMake 中 COST 1000，须单独记录耗时 |
| G-TIRE | 固定载荷、速度、侧偏角和纵向滑移的 Fx、Fy。观测量 N | 一份带 provenance 的轮胎系数或试验表，以及另一份未用于拟合的工况 | 系数仍是夹具整数；温度/压力只作域检查；回正力矩标记为 false | 重跑 `tire.` 与 `wheel_contact.` |
| G-AERO | 与参考数据同一几何、同一地板/车轮/散热器边界、同一参考面积、长度和矩点。观测量六分量系数 | 完整可核哈希的风洞或合格三网格 CFD，许可允许内部使用，且不与调参样本重叠 | 完整 Loughborough 包、DrivAerML `run_1`、req033 原件在 #31 的 Mac 盘点中未找到；本 checkout 也没有。历史 7.07% 不满足 2% 门。#42 **待定** | 由 #42 在数据准入后重跑受影响气动测试。本 issue 不启动 CFD |
| G-ICE | 冻结转速–扭矩点的燃油率 kg/s 与轴功 W | 厂家或台架 MAP，以及未参与拟合的保留点。US 2024 330i 的峰值功率、扭矩曲线和挡位比仍缺失 | CLI 把 EV 夹具也解析成 kg/s 燃料图；没有化学闭合 | 重跑 `fuel.`、`dynamic_fuel.`、`rwd.` 中受新 MAP 影响的项 |
| G-EDU | 冻结转速、扭矩、电压、温度下的直流功率 W | EDU 台架图，保留点不与拟合点重叠 | 当前 CLI 不选择 `EduDcPower`。#39 **待定** | #39 落地并准入数据后，重跑该 issue 指定的 EDU/CLI 测试 |
| G-BAT | 恒定直流功率下的 SOC、电荷 C、直流能量 J，以及一次事先声明的再生吸收 | 容量 C、OCV(SOC)、内阻，以及独立的充放电保留段。`battery_usable_energy` 仍缺失 | CLI 不构造 `BatteryModel`。外部直流边界不能代替电池存量。#39、#43 **待定** | #39/#43 落地后重跑 `prototype_electrical.` 及它们新增的联合用例 |
| G-TH | 单节点已知热流下的温度 K 与端口热量 J | 热容 J/K、边界温度、换热系数，以及独立温度测量。多节点冷却需要另立 REQ/DES 和预算 | 单节点阈值不是 0.1% 温度门。CLI 不构造 `ThermalModel`。#39 **待定** | #39 落地后重跑 `prototype_thermal.` 及受影响联合用例 |

以上任一前置未满足时，结论保持 blocked，不改科学验收。

## 6. 测试三列

列定义：存在 = 本轮 `ctest -N` 注册；归档 = 中央文档里的历史语句，不是本轮执行；本轮 = 本次会话是否运行该测试。二进制未编译，所以“存在”不等于“本轮可执行文件已生成”。

| 家族 | 存在（本轮注册数） | 归档通过 | 本轮执行 |
|---|---:|---|---|
| `tire.` | 7 | 无本轮可绑定到 `c192e6e` 二进制的通过记录 | NOT_RUN |
| `wheel_contact.` | 9 | 同上 | NOT_RUN |
| `component.` | 8 | 同上 | NOT_RUN |
| `component_dynamics.` | 8 | 同上 | NOT_RUN |
| `suspension.` | 14 | 同上 | NOT_RUN |
| `prototype_drive.` | 6 | 同上 | NOT_RUN |
| `lateral.` | 15 | `ACCEPTANCE_CONDITIONS.md` §4 写有历史 “`lateral.*` 6 项已通过”，且参数为假设值。当前注册是 15 项，该“6 项”与本轮名单不一致，不能外推 | NOT_RUN |
| `extended.` | 25 | 文档有历史解析/细化叙述。未绑定本轮二进制 | NOT_RUN |
| `prototype_electrical.` | 3 | 同上 | NOT_RUN |
| `prototype_thermal.` | 2 | 同上 | NOT_RUN |
| 合计 | 97 | 不汇总成通过率 | NOT_RUN |

注册名与 CTest 编号：

```text
11 component_dynamics.straight_oracle
12 component_dynamics.small_slip_limit
13 component_dynamics.yaw_moment
14 component_dynamics.closed_energy
15 component_dynamics.refinement
16 component_dynamics.domain_exit
17 component_dynamics.rejected_stage_atomicity
18 component_dynamics.nonfinite_force
28 prototype_electrical.energy_cycle
29 prototype_electrical.reject_infeasible
30 prototype_electrical.reject_unmapped_negative_dc
31 prototype_thermal.continuous_limit
32 prototype_thermal.rollback
41 prototype_drive.general_static
42 prototype_drive.rotated_carrier
43 prototype_drive.prescribed_work
44 prototype_drive.coupled_pitch
45 prototype_drive.rejected_stage
46 prototype_drive.invalid_inputs
47 suspension.momentum_cancellation
48 suspension.static_load_oracle
49 suspension.ownership_oracle
50 suspension.static_equilibrium
51 suspension.accel_brake
52 suspension.left_right
53 suspension.single_bump
54 suspension.coupled_energy
55 suspension.refinement
56 suspension.lift_rejected
57 suspension.travel_limit
58 suspension.angle_domain
59 suspension.double_transfer_guard
60 suspension.atomic_failure
61 wheel_contact.general_provider
62 wheel_contact.four_wheel_frame
63 wheel_contact.combined_slip
64 wheel_contact.standstill
65 wheel_contact.speed_transition
66 wheel_contact.reverse_rejected
67 wheel_contact.nonpositive_load
68 wheel_contact.out_of_domain
69 wheel_contact.missing_coefficients
70 component.geometry
71 component.mass_partition
72 component.provenance
73 component.immutable_config
74 component.inconsistent_geometry
75 component.invalid_inertia
76 component.missing_parameter
77 component.unknown_source
168 tire.analytic
169 tire.invalid_inputs
170 tire.provenance
171 tire.golden
172 tire.combined_slip
173 tire.combined_denominator
174 tire.pac02_smoke
263 extended.launch_slip
264 extended.thermal_cooling
265 extended.engine_warmup
266 extended.shift_boost
267 extended.environment
268 extended.energy
269 extended.convergence
270 extended.endpoint_ay
271 extended.endpoint_ay_symmetry
272 extended.endpoint_ay_refinement
273 extended.tiny_terminal
274 extended.step_exhaustion
275 extended.nonpositive_axle
276 extended.zero_contact
277 extended.load_failure_atomicity
278 extended.cg_aero_loads
279 extended.contact_moment_balance
280 extended.load_solver_reject
281 extended.lifecycle_invalid
282 extended.determinism
283 extended.braking_rest
284 extended.load_transfer
285 extended.lateral_turn
286 extended.lateral_load_transfer
287 extended.ev
289 lateral.steady_gain_understeer
290 lateral.neutral_steer
291 lateral.steady_radius
292 lateral.stability_boundary
293 lateral.convergence_order
294 lateral.invalid_input
295 lateral.nonfinite_state
296 lateral.stage_overflow
297 lateral.endpoint_overflow
298 lateral.radius_nonfinite_steer
299 lateral.gradient_invalid_parameters
300 lateral.analytic_overflow
301 lateral.singular_steady_state
302 lateral.analytic_reference
303 lateral.external_equilibrium
```

issue 给出的正则里 `.` 未转义。在本份 `CTestTestfile.cmake` 上，它筛出的 97 项与十个家族的点号前缀集合相同，没有扫进家族外的测试。`component.` 会同时覆盖 `component.` 与 `component_dynamics.`，二者都在 issue 的表达式里，CTest 对每个测试只计一次。

`physics.`、`fuel.`、`rwd.`、`dynamic_fuel.`、`aero.`、`prototype_aero.`、`prototype_cli.` 不在这条正则内。它们本轮也是 NOT_RUN。不把“未列入该正则”写成“不存在”。

## 7. 复用的既有结论

| 来源 | 本卡采用的结论 | 本卡不采用的外推 |
|---|---|---|
| #31 评论，2026-11-14 | 完整 Loughborough 包、DrivAerML/AhmedML `run_1`、历史 `req033` 在该次 Mac 搜索范围未找到。三份力表与一份 Fastback DAT 哈希匹配，但是部分文件 | 不把部分文件写成完整风洞包，也不在本 Linux 环境假装重做了 Mac 磁盘搜索 |
| #28，已进入 main 的 DES-036 正文与来源附录 | 工程接口与质量方法分开；2% 门不变；`map_eligible=false`；真实六分量前置未闭合 | 不把 M1 文档写成气动验证通过。科学验收仍为 EXCLUDED |
| #25，main 上 `docs/requirements/REQ-038.md` SHA-256 `0cc283887eb27b231a003140b20e53f9a0dc92af723e3687057e43b0e27f3824` | 该关闭是需求覆盖与文档 QA | 不提供本矩阵的测量参数，也不关闭整车验证 |
| #26，main 上 `docs/design/DES-062.md` SHA-256 `e9a825dc558013675e9a99149da07b5417f3b4ade7c634108b734c465ab3ae53` | 该关闭是设计算例 QA，文档字节仍是该哈希 | 不是运行时车辆参数，也不是科学验收 |

## 8. 待定依赖与发现

- **#39 待定。** 库有电池和单节点热模型，会话定义有可选槽；`prototypeSession` 不填充它们，并把动力图固定为 `IceFuelRate`。矩阵里的 CLI 电池、热和联合积分随 #39 的实际补丁更新。
- **#42 待定。** 真实气动消费保持 blocked。夹具扳手变换是已有的假定接口。
- **#43 待定。** 再生联合链路没有在当前 CLI 上作为电池存量闭合运行。`allowDcReturn=false`，且直流台架边界不是电池再生。
- **发现 F1。** `ev-assumed.json` 的名字是 EV，解析种类是 ICE 燃料率 kg/s。这是当前 main 的行为。本卡不改代码。
- **发现 F2。** 侧向默认轴距 2.7 m、质量 1500 kg，与扩展演示轴距 2.85 m、质量 1600 kg 并存。二者都是 assumed，不能合成一辆 US 2024 车。
- **发现 F3。** `ACCEPTANCE_CONDITIONS.md` 的 “lateral 6 项已通过” 与本轮 15 个注册名不一致。状态草案建议先不要改中央状态列。
- **发现 F4。** Tesla 综合能耗入库值 569.2376521 J/m 短于重算值 569.237652111668 J/m。现有核对脚本接受该差。本轮不改 `.params`。

状态变更草案在 `docs/evidence/issue-45-status-change-draft.md`。建议维持中央状态不变。
