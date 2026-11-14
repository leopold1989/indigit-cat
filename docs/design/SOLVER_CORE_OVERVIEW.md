# 物理求解核心总览与补齐计划

> 2026-11-13 阅读说明：本文保留 2026-10-30 对 `72baa10` 的历史核对。当前求解链、联合 DP54 和 macOS 实测以 [核心物理求解器工程报告](SOLVER_CORE_REPORT_2026-11-13.md) 为准。该报告只记录工程状态，不构成科学验收。

核对日期：2026-10-30。源码基线：`72baa104e1fcfd94dbd538b386bf741f74432132`。本文依据当前检出的源码、头文件、测试注册及模型文档编写；没有重新构建、运行仿真或启动 Qt 桌面端。后续提交须重新核对本文涉及的接口与模型身份。

> 同日后续的 [物理审计、修复及无桌面验证](PHYSICS_AUDIT_2026-10-30.md) 以 `dae0c29` 为起点：补充独立侧向 API 数值保护，修复三轴 AeroMap 科学模式非零姿态准入，并核对烟雾/实测平均流场通路。下文“本次未运行”指原总览任务，后续实际执行单独读取该记录；科学与独立复核状态不因此提升。

本文回答“什么在求解、如何推进时间、CLI 怎样选择、结果能说明什么”。它是源码导读和后续工作计划，不替代 [PRD](../PRD.md)、[冻结验收条件](../ACCEPTANCE_CONDITIONS.md) 或各模型合同；源码与合同冲突时登记问题，不能把源码行为自动当成正确物理。文件级导航继续由 [CODE_INDEX](../CODE_INDEX.md) 维护。

## 1. 先区分三类能力

| 层次 | 当前对象 | 不能据此推出的结论 |
|---|---|---|
| 已接入原生 CLI 的运行模式 | `legacy`、`extended`、`dynamic`；各有独立记录身份 | 三种模式不能任意混合配置，精度和适用域也不能互相继承 |
| 有独立核心 API 与测试的部件模型 | 四轮平面动力学、导向车轮/悬架耦合、轮地接触、非线性轮胎 | 编入 `vehicle_core` 不等于已能通过 `vehicle_cli --model component` 运行 |
| 适配、展示或候选后端 | AeroMap 导入、离线 CFD、Chrono 独立原型、烟流/引擎教学动画 | 地图解析、SDK 安装或动画播放不等于实时 CFD、多体产品接入或科学验证 |

入口依据：[headless.cpp](../../src/headless.cpp) 的 `run`、[manifest.cpp](../../src/manifest.cpp) 的 `parseOptions`、[CMakeLists.txt](../../CMakeLists.txt) 的目标与依赖。当前 `--model component` 被拒绝；`--stage-aeromap` 也明确报告尚无完整消费者。

## 2. 从输入到结果的实际通路

```mermaid
flowchart TD
    CLI[vehicle_cli 参数入口] --> Choice{运行类型}
    Choice --> LE[legacy / extended: parseOptions]
    Choice --> DY[dynamic: prepareDynamic]
    LE --> EX[Experiment / ExtendedExperiment]
    DY --> DX[ExtendedExperiment 的 DynamicFuelConfig 路径]
    EX --> CSV[CSV 与 manifest1/2]
    DX --> DCSV[受控记录与 manifest3]
    CSV --> RP[replay: 校验身份并重新求解比较]
    DCSV --> RP
    CSV --> REPORT[report: 读取记录生成离线报告]
    CORE[独立部件 API 与测试] --> PLANAR[FourWheelPlanar]
    CORE --> SUSP[SevenVerticalVehicle]
```

- `vehicle_core` 拥有数值状态和力学计算；`vehicle_common` 提供共享基础设施。核心不依赖 Qt。
- `vehicle_dynamic_config` 解析动态配置；`vehicle_recording` 拥有准备、CSV、清单与重放；`vehicle_application` 汇集报告和双车编排。它们通过 [CMake 依赖](../../CMakeLists.txt) 分层，而不是一个统一第三方求解引擎。
- `dynamic` 与 `extended` 共用 `ExtendedExperiment` 的部分积分机制，但构造类型、物理假设、记录合同不同；不能将动态燃油配置转换成演示配置后声称等价。
- 快照是发布结果；试算状态、拒绝阶段和显示帧不是已经接受的物理样本。记录失败与数值失败也须分别处理。

## 3. 模型、状态与积分方法

| 模型 / API | 主要状态与计算对象 | 时间推进 | 接入与边界 |
|---|---|---|---|
| `Experiment` / legacy | 沿路程、纵向速度、功/耗散与势能账本；轮角由路程/轮径得到 | 隐式中点；有界求根及停车分段 | 默认 CLI；单自由度降阶，不含轮胎滑移、车轮转动惯量或解析接触力臂 |
| `ExtendedExperiment` / extended | 纵向运动、前后轴轮速/转角/胎温、发动机热与增压、功账本；另有离散换挡和可选侧向状态 | 连续部分 Dormand–Prince 5(4)，内部自适应微步；侧向层单独 RK4 | 假设固定扭矩分配/热演示；燃油机示例不是实车四驱控制器，EV 默认保持后驱 |
| `ExtendedExperiment(DynamicFuelConfig)` / dynamic | 实际轴轮速、纵向滑移、固定后驱传动、附件/损耗和燃油消耗 | 共用 DP5(4) 阶段求积；公开步成功后原子提交燃油等累计量 | 独立 schema1 合成 BSFC 或 schema2 直接流率身份；固定质量，不支持该路径的起步、怠速和换挡，化学能未闭合 |
| `lateral::advance` | 车体侧向速度 `v_y`、横摆角速度 `r` | 固定步 RK4；一次调用内给定纵向速度 | 线性自行车模型；扩展路径分裂耦合，不是整车所有状态同步 DP5(4) |
| `FourWheelPlanar` | 19 维状态：`u,v,r,X,Y,psi`、4 轮相对角和4轮相对转速、5项功/耗散账本 | 自适应 DP5(4)；按请求目标时刻返回 | 独立部件平面原型；显式轮荷/载荷程序，不可替代悬架求解轮荷 |
| `SevenVerticalVehicle` | 38 维状态：14 个广义坐标、14 个广义速度、10 项账本 | 自适应 DP5(4)；阶段内装配质量矩阵并解加速度 | 导向车轮的空间耦合原型；名字含 seven vertical，但不是只有 7 个积分变量，也不是任意连杆拓扑多体平台 |

直接入口：[simulation.hpp](../../include/vehicle/simulation.hpp)、[extended.hpp](../../include/vehicle/extended.hpp)、[lateral.hpp](../../include/vehicle/lateral.hpp)、[component_dynamics.hpp](../../include/vehicle/component_dynamics.hpp)、[component_suspension.hpp](../../include/vehicle/component_suspension.hpp)。配套实现分别在 [simulation.cpp](../../src/simulation.cpp)、[extended.cpp](../../src/extended.cpp)、[lateral.cpp](../../src/lateral.cpp)、[component_dynamics.cpp](../../src/component_dynamics.cpp)、[component_suspension.cpp](../../src/component_suspension.cpp)。

### 3.1 方程导读与量纲

以下用于识别源码中的物理项，不构成重新推导或精度证明：

- legacy 的切向运动满足 `m·dv/dt = Fdrive + Fbrake + Faero + Frolling + Fgravity,t + Fdomain`，各项是带符号的沿路切向力（N）。空气相对速度 `v-w` 进入 `Faero = -rho·CdA·(v-w)·abs(v-w)/2`；正 `w` 为顺风，不能把气动力永远写成负值。
- 恒坡使用 `grade = rise/run`、`theta = atan(grade)`，切向重力为 `-m·g·sin(theta)`，法向支承为 `m·g·cos(theta)`。道路坐标与世界坐标必须区分；不能重复施加“世界重力”和“切向重力”。详见 [ROAD_GRADE_MODEL](../ROAD_GRADE_MODEL.md)。
- legacy 账本核对 `K-K0+U-W+D`，其中 `K=m·v²/2`，`W` 包含驱动功与正气动功，`D` 包含制动/滚阻/负气动功。该降阶的 `T·omega=Fdrive·v` 不可直接用于有滑移和车轮转动储能的扩展路径。
- 线性侧向基式为 `m·(dv_y/dt+v_x·r)=Fyf+Fyr+Fext,y`、`Iz·dr/dt=a·Fyf-b·Fyr+Mext,z`；这里力在车体坐标、横摆矩关于重心、单位分别为 N 和 N·m。无外载的基础式、扩展外载和端点轮荷诊断的差别见 [LATERAL_MODEL](../LATERAL_MODEL.md)。
- 部件模型按每轮坐标变换、接触点和力矩归算求值；悬架通过 `Mqq·qddot=rhs` 求广义加速度，rhs 包含速度相关项、势能和非保守载荷，以及规定转向的耦合项。不能用每个自由度各自的标量 `F/m` 取代质量矩阵。详细合同见 [DES-037](DES-037.md)。

内部采用 SI；世界右手 Z 向上，车体 X 向前、Y 向左。降阶模型未解析的作用点/力臂须明确记为未解析，不能为满足表格而编造几何。来源标签 `official_spec` / `measured` / `calibrated` / `estimated` / `assumed` 与验证状态是两个维度。

### 3.2 公开步长不是全部内部步长

`Config::stepS` 控制公开时刻网格，CLI 名称为 **`--step-s`**，不是 `--dt`。legacy 用该区间推进中点法，必要时拆出停车段；extended/dynamic 在一个公开区间内可能执行多个接受或拒绝的 DP5(4) 试步。末尾可表示的剩余时长仍须积分，不能仅修改时间标签冒充推进。

因此不能将 CSV 行数当成内部迭代次数，也不能将渲染帧率当成物理求解频率。减小公开步长既可能改变分裂耦合误差，也可能改变事件划分；仅看到更多采样点不证明收敛。部件 API 的 `advance` 使用目标时刻及独立 DP54 设置，不继承 CLI 的 `--step-s` 配置入口。

extended 的内部微步上限使用速率启发式；dynamic 使用配置的紧域速率界与 `maxInternalStepS`，两者不能混称同一稳定性保证。侧向层在公开区间使用纵向端速及保持外载推进，航向和世界坐标随后按端点量更新；局部 RK4 的阶数不能推广为整车轨迹四阶。悬架仍是显式 DP5(4) 加阶段速率约束，质量矩阵求解也不意味着已经采用隐式时间积分器。

## 4. 力、耦合与原子提交

| 项目 | 当前合同 | 常见误读 |
|---|---|---|
| 非线性轮胎与轮地接触 | [tire.cpp](../../src/tire.cpp) 计算轮胎特性，[wheel_contact.cpp](../../src/wheel_contact.cpp) 管理每轮接触与坐标转换，部件动力学消费输出 | 独立 Magic Formula/联合滑移模块存在，不等于 extended 的聚合轴模型已经使用它 |
| 侧向载荷转移 | 扩展层由端点接地侧向力计算左右轮荷，作诊断与有效域检查 | 该诊断不反向改变聚合轴附着预算，不能称为四轮闭环非线性耦合 |
| 旧版平面 AeroMap | extended 的 mapped 路径按其合同消费纵向力及受限侧向力/横摆矩；DP 阶段和侧向 RK4 的保持量各有定义 | 不是三维瞬态 CFD，也不是完整六轴地图消费者 |
| 新版阶段 AeroMap | 可解析、冻结来源和轴声明；`--stage-aeromap` 当前拒绝运行 | `stageMapEligible` 或文件有效不能代替完整产品接入 |
| 动态燃油 | 试算/拒绝阶段不重复扣燃油；公开步全部成功后提交账本与快照 | CSV 写入失败不等于求解状态回滚；需读取记录失败状态 |
| 悬架载荷 | 通过统一阶段求值管理接触、重力、悬架及规定气动力/力偶；核对功率、能量和动量 | 不得额外叠加一份降阶载荷转移或将补偿求和项当成物理力 |

气动入口细节见 [适配器文档](../../adapters/aero/README.md)、[extended.hpp](../../include/vehicle/extended.hpp) 的 `MappedAeroStep` 和 [manifest.hpp](../../include/vehicle/manifest.hpp) 的 `FrozenAeroMap`。dynamic 的阶段求积与可用范围见 [DYNAMIC_FUEL_MODEL](../DYNAMIC_FUEL_MODEL.md)。

## 5. CLI 选择与记录合同

| 目的 | 入口 | 输入与限制 |
|---|---|---|
| 基础纵向 | `--model legacy`，也可不传 model | `--powertrain electric|combustion`；输出路径必填 |
| 扩展演示 | `--model extended` | 可用热、环境、侧向参数；恒坡与侧向/地图组合受限 |
| 动态燃油 | `--model dynamic --dynamic-config CONFIG --output CSV` | 只接受这三个选项，时间/步长等放在 JSON；不得追加 `--duration`、`--step-s` 等演示选项 |
| 重算验证 | `--replay MANIFEST` | 必须独占入口；按冻结模型身份重算并比较，不能额外覆盖参数 |
| 离线报告 | `--report-a A [--report-b B] --report-html NEW_HTML` | 读取 manifest1/2，检查记录并生成报告；不重新求解，不支持 dynamic manifest3 |
| 双车实验 | `--compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B` | 会执行两次受控实验；CdA 是显式输入，不能由展示壳体自动推导；不支持 dynamic、mapped、转向/横风 |
| 给定速度循环的轮端能量 | `--cycle-energy FILE --road-load A,B,C --mass KG` | 对规定速度轨迹计算需求能量；不是车辆向前积分或完整燃油/电池预测 |

常见单位：`--steer` 为度、`--steer-rad` 为弧度；`--ambient` 为摄氏度、`--ambient-k` 为 K；`--tire-pressure` 为 kPa、`--tire-pressure-pa` 为 Pa。别名由入口转换，内部仍为 SI。`--ambient` 同时设置环境和路面温度，而 `--ambient-k` 只设置环境温度；如需同温，另传 `--road-temperature-k`。以 [parseOptions](../../src/manifest.cpp) 为准，不假定名字相近就完全等价。

以下是待运行示例，**本次未执行**。在仓库根目录、对应版本已构建且输出目录存在时使用；`build-core-overview` 为另行配置的无桌面构建目录，示例输出必须尚不存在：

```powershell
.\build-core-overview\vehicle_cli.exe --help
.\build-core-overview\vehicle_cli.exe --model legacy --duration 0.1 --step-s 0.001 --output build-core-overview\overview-legacy.csv
.\build-core-overview\vehicle_cli.exe --model extended --powertrain electric --duration 0.1 --step-s 0.001 --output build-core-overview\overview-extended.csv
.\build-core-overview\vehicle_cli.exe --model dynamic --dynamic-config tests\data\dynamic-d1.json --output build-core-overview\overview-dynamic.csv
.\build-core-overview\vehicle_cli.exe --replay build-core-overview\overview-dynamic.csv.manifest.json
```

`dynamic-d1.json` 是原创建模测试夹具，不是实车数据。模型/CSV/清单/积分器身份以 [model_identity.hpp](../../include/vehicle/model_identity.hpp) 为唯一代码入口：普通 legacy/extended 使用 manifest1，mapped 使用 manifest2，dynamic 使用 manifest3；不能仅凭同名模型忽略版本。

`replay` 的固定归一化比较阈值为 `1e-6`，它检验记录可复现性，不能当成与真实车辆的误差。CLI 退出码：0 表示相应分支成功返回，1 为重放不一致，2 为参数/配置异常，3 为其他运行异常。`--stop-after-steps` 导出的前缀也可退出 0，必须同时检查 manifest 的 `execution_status`，不能仅凭退出码声称完整实验结束。普通导出失败可能留下不完整输出；dynamic 使用 `.partial`/失败记录及最后发布的成功清单，完整性须按各自合同读取。

## 6. 失败诊断和验证分层

排查顺序：固定源码与 EXE 身份 → 冻结输入与单位 → 查看第一个错误及上一接受状态 → 判断模型域/数值收敛/记录 I/O → 只重跑受影响的无界面用例。禁止用默认值、减小显示采样量或放宽容差掩盖失效。

悬架的 `FullError` 提供错误码、字段路径、阶段和配置上下文；首次固定世界原点动量失败可记录 lhs/rhs、残差、尺度和阈值。后者是**动量平衡的变化率核对**，线量单位为 N、角量为 N·m；不是直接比较 kg·m/s 与 kg·m²/s。捕获接口及数量限制见 [SUSPENSION_FAILURE_DIAGNOSTICS](../SUSPENSION_FAILURE_DIAGNOSTICS.md)。补偿求和及 FMA 乘积低位保留的作用范围见 [SUSPENSION_NUMERICAL_STABILITY](../SUSPENSION_NUMERICAL_STABILITY.md)；它们不是新增的物理项。

| 检查层 | 能说明什么 | 不能说明什么 |
|---|---|---|
| 格式/来源/单位检查 | 输入满足指定 schema 和约束，来源字段可追踪 | 标签为 measured 不自动证明测量正确 |
| 解析与守恒用例 | 对应范围内实现符合被检验的方程/恒等式 | 不能证明所有工况或真实车精度 |
| 细化与误差检查 | 对固定问题观察数值误差随设置变化 | 局部误差控制不保证全局误差或阶数；换挡/分段边界需单独分析 |
| 记录/重放 | 冻结输入下的记录结构、身份和数值可复现 | 不能弥补参数标定或参考数据不足 |
| 独立参考对比 | 在身份、工况及不确定度明确时比较模型与参照 | 标定数据不得同时作为验证数据；模型共识不是测量 |

现有测试入口来自 [CMakeLists.txt](../../CMakeLists.txt)：`physics.*`、`extended.*`、`lateral.*`、`dynamic_fuel.*`、`dynamic_config.*`、`dynamic_recording.*`、`dynamic_cli.*`、`direct_rate.*`、`tire.*`、`wheel_contact.*`、`component_dynamics.*`、`suspension.*`、`aeromap_integration.*`。注册存在不等于已执行。

[CURRENT_STATUS](../CURRENT_STATUS.md) 中的悬架通过记录绑定当时源码/二进制，本地原始报告不自动随 clone 提供；其中 GUI/CLI 的失败与跳过不能被继承为当前通过。本文没有新增执行证据，也没有关闭科学验收或跨家族复核。

## 7. 文档纠偏与尚待确认

| 易误读或缺失项 | 本次处理 | 依据 / 剩余边界 |
|---|---|---|
| “非线性轮胎与联合滑移待做”被理解为全仓缺失 | 对侧向文档补充层次说明：独立轮胎/接触模块已有，线性自行车层仍未改为该模型 | `tire.cpp`、`wheel_contact.cpp` 与部件消费链；不改写历史测试 |
| 将所有求解统一称为 RK4，或将所有侧向状态纳入 DP5(4) | 用第 3 节按模型列出积分方法与分裂边界 | 不宣称分裂系统具有整体五阶精度 |
| SevenVertical 名称被理解为只有 7 个积分变量 | 列出当前 `FullState::y` 的 38 维组成 | 不是完整任意拓扑车辆多体后端 |
| “双车对比只是读报告” | 分开双车运行与 `--report-a` 离线报告 | CLI help 尾部说明位置易混淆；本次不改 CLI 代码 |
| 多个文档的历史 PASS 被读作当前全仓通过 | 统一指向版本化状态及原始证据，保留历史失败 | 当前 HEAD 的整套运行仍未由本任务核验 |
| 动态模型历史 v0.1 与当前身份并存 | 指向 `model_identity.hpp`，保留历史合同段落 | 新运行不得选旧身份冒充兼容；没有补造旧记录迁移工具 |
| 动态燃油历史段落写“最小步 1e-12 s” | 在原文入口补充现行短终段规则；保留旧段落供追溯 | 当前按时间能否可表示前进检查；不是任意小状态/燃油增量都能成功提交 |

原核对发现的 API 保护差异已在后续任务处理：[lateral.cpp](../../src/lateral.cpp) 的独立 `advanceWithStages` 新增传入 `State`、力/导数、阶段及端点有限性检查，并通过原实现失败的新回归约束。extended 消费者仍拥有自己的物理域检查。原总览任务未运行这些用例；后续结果和异常合同见 [物理审计记录](PHYSICS_AUDIT_2026-10-30.md)。

待确认：当前 HEAD 的全套无桌面构建/回归结果；部件模型完整产品接入和记录身份；全工况数值收敛；真实轮胎、动力及空气动力参数的独立留出验证；CFD/阶段地图的完整消费准入。以上不因本次文档完成而变为已实现或已验证。

## 8. 按依赖顺序补齐的工作计划

本节是后续任务建议，不授权更改冻结门槛，也不表示本次已实现这些功能。涉及代码或物理变更时，先建立相应 REQ/DES 与验收条件。

| 顺序 | 交付物与负责角色 | 完成条件 | 依赖 |
|---|---|---|---|
| 1 | 本总览与文档导航；架构/文档维护 | 文件和符号有源码依据；区分接入、执行、科学状态；不启动 Qt | 当前基线；本次交付 |
| 2 | 无桌面复跑证据；build-runner / evidence | 绑定 HEAD、工作树、编译器、EXE hash、输入 hash、命令及退出码；先枚举再运行白名单；每个失败保留原件 | 环境清单及第 1 项 |
| 3 | 模型方程/量纲/能量所有权逐项审计；physics-architect / simulation-reviewer | 每项指出实现函数、坐标、作用点、单位、解析参照和未闭合量；对发现的错误建立最小回归再修复 | 第 2 项实际证据；不得仅靠本文推导正确性 |
| 4 | 部件 CLI 与记录接入方案；requirements-analyst / physics-architect | 先冻结配置 schema、模型身份、数据域、停止/失败和 replay 合同；明确不复用演示默认参数 | 第 3 项与现有部件接口；另立 REQ/DES 后实现 |
| 5 | 标定与独立验证证据卡；twin-validation-pm | 参照数据身份、单位、不确定度、标定/验证划分完整；使用现有冻结门槛判定 | 数据准入与适用求解路径；不把软件回归代替科学验收 |

第 2 项执行时创建单独构建目录，明确 `-DVEHICLE_DESKTOP=OFF`；不要修改共享桌面构建缓存，也不要调用会启动桌面的 `tools/run.ps1`。Windows 工具和环境沿用 [ENVIRONMENT](../ENVIRONMENT.md) 及 [CMakePresets](../../CMakePresets.json)，不为本文安装依赖。先用 `ctest --test-dir <core-build> -N` 核对注册，再选取上述核心测试；禁止在桌面开启的旧构建目录无筛选执行全套 CTest。

本次验证范围为文档引用和源码一致性；没有改变 C++、公式、数据、线程行为、保存保护或冻结验收状态。独立科学复核仍未完成。

## 9. 本次交付的检查记录

- 使用项目 Python 3.12.6 检查本文及三个关联文档：152 个本地路径引用存在；未检查 Markdown 锚点、外部 URL 或 Mermaid 渲染。
- `python -B tools/check_code_index.py --index docs/CODE_INDEX.md`：34 个条目，`errors=0`。该检查只证明索引结构与引用，不证明数值结果。
- 本次仅新增本总览，并在 `docs/README.md`、`docs/LATERAL_MODEL.md`、`docs/DYNAMIC_FUEL_MODEL.md` 补充导航和阅读说明；历史结果、冻结门槛及物理实现未改。
- 两项 GPT 设计链只读核对用于整理源码事实，不作为跨家族把关。尝试派发 `simulation-reviewer`（`deepseek/deepseek-v4-flash`，high）后，宿主返回：`The 'deepseek/deepseek-v4-flash' model is not supported when using Codex with a ChatGPT account.` 该复核未执行，未改用其他模型替代，本文保持 **未经独立复核**。
- 构建、CTest、真实 CLI、Qt 桌面及科学验收本次均未执行。纯文档交付跳过代码实现、构建测量和新科学证据卡，不将此决定推广到后续代码任务。
