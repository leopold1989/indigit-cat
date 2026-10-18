> HISTORICAL SNAPSHOT / 历史原文：`README.md` @ `8752261`. [归档说明](../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# 数字汽车 · C++ M0 原型

当前交付是 **未校准、假设参数的纵向+线性侧向降阶演示**，不是完整科研平台或 BMW/Tesla 厂家模型。展示采用 **原创快背轿车（个人研究 · 非商业）**、公路、热图、相对气流粒子与可选多因素模型；不替换 BMW 330i / Tesla Model 3 首期基线。

**2026-10-18 七轮源码交接：** 修正成对输入与报告退化场景的测试前提，统一 Qt 主题颜色，增加共用压力映射/图例和焦点内相机快捷键，改善双车曲线辨识，并将风洞 QA 改为每次独立、完整归档。轮次、提交和后续验证入口见[七轮台账](docs/NEXT_STEPS.md#七轮工程优化2026-10-18实施计划与交接台账)及[源码交接](../../../../tools/design-review/seven-round-handoff.md)。

按本轮用户要求未构建或运行 C++、CTest、Qt；纯 PowerShell 合成证据解析自检已运行，不能替代原生界面或风洞验证。当前仍为**未验证、未经独立复核**，具体证据边界见 [EVD-009](../../../evidence/EVD-009.md)。

## 运行

参考构建机已安装项目隔离的 Qt 6.8.3 / MinGW 13.1.0、CMake 3.31.6 和 Ninja（见环境清单）；其他 clone 不能据此假定工具已经安装。已有完整环境时重新打开窗口：

```powershell
.\tools\run.ps1
```

或直接打开 `build\vehicle_desktop.exe`。界面可选择燃油/电动示例、加速/滑行/制动，调整初始配置，运行、暂停、单步、重置、旋转/缩放相机和导出 CSV。运行期间配置冻结；修改配置需重置为新实验。默认实验 60 s、固定物理步长 1 ms，计算落后时不丢物理步骤。

**显式动态燃油入口（REQ-013 / DES-007）**：点击“打开合成动态 JSON…”，选择 `tests\data\dynamic-d1.json`（BSFC）或 `dynamic-d2.json`（显式 DFCO）。界面显示真实燃油率、累计/剩余库存、有符号轴端/后轴功率和冻结来源身份；支持运行、暂停、公共单步及冻结配置重置。仅完整 Completed 且记录完整时可导出 CSV + manifest3，再用 CLI 重算。旧演示配置组在动态模式隐藏，可显式返回演示；默认启动行为不变。这是合成、固定质量、化学能未闭合的后驱实验，不提供真实 BMW 油耗，也不支持发动机热/增压或换挡。

桌面默认使用扩展燃油示例；“求解模型”可切换旧版固定挡模型。燃油扩展为假设8挡、固定前35%/后65%的理想扭矩分配四驱；这不是 M xDrive 的中央差速器、离合器或控制模型。EV 保持后驱单速。扩展可设置干/湿/雪/冰附着、载荷、环境/路温、海拔、固定胎压、附件负载、引擎与轮胎初温。**气流 / 热图 / 结构透视**只改变显示，不改物理：透视查看座舱、前置直六、双涡轮与传动示意；胎温与引擎配色来自模型快照，气流为相对风解析示意，均不是 CFD 或真实表面温度场。轮胎正常温度不应理解为发光、燃烧或烟雾。

需要观察冷却/过热折减时，可显式设置较高初温重新实验；不要把该初始条件当成正常加速实测温度。外观与比例为原创教学示意，参考日本官网 G80 M3 Competition M xDrive 的风格，但不要求完全一致，不使用下载资产或厂家 CAD。年款、配置、轮胎、工程几何与热/动力标定数据尚未冻结，8挡传动比和扭矩分配亦全部假设。

风格参考：[BMW 日本 M3 Sedan（G80）官网](https://www.bmw.co.jp/ja/all-models/m-series/bmw-3-series-m-models/bmw-m3-sedan.html)。网页确认车型与8挡配置，不提供本原型的扭矩曲线、四驱分配、内部 CAD 或热参数。新燃油扩展的加速/温度输出不能与此前后驱7挡记录当成同一模型比较，必须保留 CSV 模型版本与冻结配置。

新环境需 Python 3.12、网络访问及空闲 `V:` 盘符：

开发前阅读 [参考构建机器环境与工具清单](docs/ENVIRONMENT.md)。工程依赖必须能在该机器执行；确需新工具时先登记、安装验证并同步清单，不能依赖开发机或 agent 私有环境。

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

`setup.ps1` 从 Qt 官方下载源安装固定版本的开发 SDK，工具位于 `tools\qt`，Python 依赖位于 `tools\.venv`，不修改系统 PATH。`build.ps1` 使用 `subst` 将当前目录映射到 `V:`，并设置 GCC 的搜索前缀，规避 MinGW 链接器对中文 SDK 路径的限制。该映射保留供增量构建；不使用时可执行 `subst V: /D`，只移除映射，不删除文件。正式发行前仍须完成依赖许可证、部署和安全更新评估。

## 无界面计算

GUI 和 CLI 共用 `vehicle::Experiment`（旧版）或 `ExtendedExperiment`（扩展），CLI 不加载 Qt。旧版保持默认；显式启用扩展：

```powershell
.\build\vehicle_cli.exe --powertrain electric --duration 10 --output build\electric.csv
.\build\vehicle_cli.exe --powertrain combustion --duration 10 --output build\combustion.csv
.\build\vehicle_cli.exe --throttle 0 --brake 0.7 --initial-speed 27.7777777778 --duration 10 --output build\braking.csv
.\build\vehicle_cli.exe --model extended --powertrain combustion --duration 60 --output build\g80-inspired-assumed.csv
.\build\vehicle_cli.exe --model extended --powertrain combustion --road wet --ambient 5 --payload 200 --altitude 1500 --accessory 4000 --tire-pressure 200 --duration 10 --output build\wet-load.csv
.\build\vehicle_cli.exe --replay build\electric.csv.manifest.json   # 按清单重算并比对，最大归一化差 ≤1e-6
.\build\vehicle_cli.exe --model extended --duration 600 --output build\rt.csv --perf-report build\rt.json  # 600 s / 1 ms 实时比
```

CSV 注释记录固定配置、来源 `assumed`、模型版本、单位、坐标、积分器和未验证状态；每个接受步写入一行。仿真 CLI 必须指定输出文件，错误返回非零，失败的文件可能不完整；GUI 导出要求先暂停，并以临时文件原子提交。

**最小实验清单（ARCHITECTURE §9 子集）**：CLI 与桌面导出都在 CSV 旁写 `<文件>.manifest.json`（legacy/extended共用 `include/vehicle/manifest.hpp` 应用层实现）：模型/CSV schema/版本、冻结的运行选项、步长/积分器/种子/线程、参数来源 `assumed`、CSV 字节数与 SHA-256、执行状态（与科学验证状态 `unvalidated` 分开记录）。`--replay` 先校验 CSV 哈希，再按清单重算并逐列比较（归一化差 = |重算−记录|/列最大绝对值，门槛 1e-6）；这只证明**同环境可复现**，不是科学验证。当前桌面legacy/extended记录包含冻结配置、已接受步前缀及审计命令事件，可交给CLI重算；审计事件不是新的求解输入。dynamic使用独立manifest3完整记录契约。仍无完整HDF5实验包或跨平台/跨编译器复现保证。

**离线实验报告（REQ-022，新增源码待参考机验收）**：Qt的“已导出实验 → 单实验 / A/B 报告…”入口读取已保存的A清单，可选B清单，再保存新的HTML文件。报告包括速度/加速度曲线、原始配置差异、来源、模型版本、记录摘要及各自执行/科学状态；不改变正在运行的实验。仅支持legacy/extended manifest1/2，dynamic manifest3明确不支持。报告查看不运行求解器，也不等同`--replay`重算或科学验证。

参考机构建新版本后，可对前述已导出记录执行：

```powershell
.\build\vehicle_cli.exe --report-a build\electric.csv.manifest.json --report-html build\electric-report.html
.\build\vehicle_cli.exe --report-a build\electric.csv.manifest.json --report-b build\combustion.csv.manifest.json --report-html build\comparison.html
```

CSV须与各自清单位于同一目录且内容校核匹配；输出必须是新文件，不覆盖已有报告或输入。报告内嵌CSS/SVG，可离线打开，不需要新增Python/npm包、CDN或PDF工具。输入限额与具体限制见 [REQ-022](../../../requirements/REQ-022.md)；本轮未构建/运行，使用方式不表示原生测试已经通过。

**同动力双车对比（REQ-023，新增源码待参考机验收）**：从主界面“**双车对比 · 当前冻结配置…**”打开独立Qt窗口，复制当前单车会话已冻结的动力与车辆条件；两车使用相同模型、传动、质量、轮胎、初态和输入，只允许基础CdA不同。默认A/B取相同CdA作为对照，可在Ready分别编辑假设值；更换Coupe/Fastback/Track只改变原创显示外壳。两边同一公共接受步完成后才发布，界面显示并排3D视窗、实际时间轴速度曲线及A−B速度/距离差。相同动力配置不意味着运行中的转速、挡位或轮端功率始终相等。

Qt新实验的共同对比时长默认`min(原冻结时长,20秒)`，可在Ready调整；原单车实验保持独立。CLI显式指定共同模型和A/B CdA，例如下面两边使用同一假设燃油动力，CdA仅为人工实验输入，非车型数据：

```powershell
.\build\vehicle_cli.exe --compare-dir build\body-comparison --model extended --powertrain combustion --cda-a-m2 0.588 --cda-b-m2 0.748 --duration 10
```

输出目录必须不存在。包内包含真实接受步的`A.csv`、`B.csv`、各自清单、`comparison.html`和最后完成标识`comparison.json`；可分别用既有`--replay`检查两份清单。报告和速度差不签发科学验证结论。支持普通legacy/extended受控直线，dynamic、mapped AeroMap、转向与横风明确拒绝。入口、操作与待运行检查见[双车源码交接](../../../../tools/design-review/dual-vehicle-handoff.md)；所选[概念图](../../../../tools/design-review/dual-vehicle-concept.png)仅为设计目标，不是Qt运行截图。

### 循环轮端能量（REQ-003）

独立计算模式，不要求 `--output`，且不能与仿真选项、`--replay` 或 `--perf-report` 混用：

```powershell
.\build\vehicle_cli.exe --cycle-energy tests\data\sample-cycle.txt --road-load 100,0,0 --mass 1000
```

该示例的循环与参数均为合成/假设，**不是 EPA 数据或厂家参数**。文件开头须声明速度单位
`mph` 或 `km/h`（大小写不敏感）；随后两列为秒、速度，以空格/制表符分隔，接受 CRLF。
`--road-load A,B,C` 使用 SI（N、N·s/m、N·s²/m²），允许有限的负系数；
`--mass` 为调用方给出的正有限等效质量（kg），不推断 EPA 质量口径或参数来源。
按线性速度插值，在功率过零处分段精确积分，输出 `cycle_sha256`（原文件字节）、
`duration_s`、`distance_m`、`positive_J`、`negative_J`（≤0）、`positive_J_per_m`，
以及 `scientific_validation=unvalidated`。格式错误报告行号，缺参/混用/读文件失败及零距离均明确失败。
**导入与轮端能量计算不等于车辆验证**：没有效率、实际再生制动策略或 EPA 5 循环标签修正，
负能量不是实际回收量。O-004/O-006 原始数据已下载（来源与哈希见 `docs/DATA_DOWNLOADS.md` §2.1）；
真实循环独立完整性核对、车型参数提取及单独的效率口径复核仍待办，尚未进行整车能耗比对。
接口与格式说明见 `adapters/cycle/README.md`。

### 可选平面 AeroMap（REQ-004 / DES-001）

仅显式 `--model extended` 配齐以下三个选项时装载；不增加桌面控件，默认 CLI/桌面与无图 extended 不变：

```powershell
.\build\vehicle_cli.exe --model extended --aeromap adapters\aero\examples\assumed-planar.aeromap --aero-policy exploratory --ride-height-m 0.15 --initial-speed 20 --duration 0.1 --output build\mapped.csv
.\build\vehicle_cli.exe --replay build\mapped.csv.manifest.json
```

该文件是手写 **assumed 软件夹具，不是厂家、风洞或 CFD 数据**。Scientific 策略拒绝 assumed/estimated；
探索策略必须显式给出，并在 stderr/CSV 告警，成功仍为 `scientific_validation=unvalidated`。
三个新选项各限一次、必须成组，只能用于 extended，与 cycle-energy/replay 混用失败。
图路径与 output 一样支持 Unicode。缺文件、坏导入、域错误、不支持分量、求解/写盘失败均非成功，不回退代理。

地图 **替换**（不叠加）原纵向面积阻力和侧风代理，只施加车体 Fx/Fy 和质心 Mz。
整个网格的 Cz/CMx/CMy 非零、r.z 诱发 roll/pitch 或 pitch/roll 有效域非仅 0 都装载拒绝。
旧 `assumed-demo.aeromap` 保留通用六分量导入用途，不能用于此降阶动力学。
横向低于 0.5 m/s 明确记录未施加 Fy/Mz，不偷偷使用代理；Fx 仍由地图拥有。

保持 DES 的分区算法而非共同积分：纵向 DP5 试算保持上一公开 vy/heading；
横向 RK4 使用候选 vx 上的保持终点常量载荷；发布瞬时力按最终公开 vy/heading 重算。
新 CSV `longitudinal-slip-thermal-aeromap-1` 保留旧列顺序并追加风矢量、beta 定义位、Fy/CG Mz、
严格零的未支持分量、高度/警告位、保持输入/终点载荷和实际区间侧向输入。气动功只积分 Fx*vx，
不把公开端点梯形或横摆/侧向功并入已有预算。
新清单 `vehicle-experiment-manifest-2` 冻结绝对 UTF-8 图路径、原字节 SHA-256/FNV-1a64、
同次导入 schema、policy、高度和来源；重放发现缺图/改图/矛盾字段即失败。
无图 CSV schema4 和清单 schema1 不加空列/空键。Gemini 3.8 Flash/high 已基于实际 diff/status 与新增文件独立复核，未发现阻塞接线缺陷；不作科学验收结论。
细节见 `adapters/aero/README.md`。

## 已实现边界

| 部分 | 当前能力 |
|---|---|
| 物理 | 旧版一维聚合力；扩展前后轴轮速、饱和纵向滑移、滑移热、静态轴荷、密度/附着/胎压/载荷 |
| 动力 | 旧版固定比；燃油扩展假设四驱8挡、增压迟滞、换挡断扭、发动机制动、附件负载、热折减；后驱电动对照保留 |
| 热与能量 | 胎温由实际滑移耗散输入；引擎为显式假设外部热源/冷却，不等于燃油化学能或油耗模型；记录机械与热预算 |
| 数值 | 旧版隐式中点不变；扩展轮速与热状态独立积分，接受步原子提交；固定物理时间与显示隔离 |
| 界面 | G80 风格原创近似壳体、四轮、座舱/发动机舱示意、道路/护栏、结构透视、温度配色、解析气流、载荷/车速与诊断 |
| 数据 | 配置冻结、显示最新快照、全部接受步的有界内存记录、CSV 导出 |

**未实现**：六自由度、纵横联合滑移、侧向载荷转移对轮胎力的反馈（当前左右轮荷仅为诊断输出）、悬架/侧倾与空间接触、动态曲轴/离合器、真实冷却回路/燃油热源、坡道场景、六分量 AeroMap 动力学/真实气动图验证（仅可选平面接线；无图侧风仍用 assumed 常量）、再生制动、电池/SOC、真实车型燃油消耗验证（合成动态燃油记账已实现）、μ-split/水滑/磨损/标准循环车辆验证（仅独立轮端能量计算已实现）、Chrono/VTK/CFD、正式车辆参数、完整实验包与跨平台回放。

旧版能量预算只含平动；扩展包含平动和前后轴轮组旋转动能、轮端驱动功、气动功及滑移/制动/滚阻/发动机制动耗散。四驱轮端功率为前后轴各自扭矩与轮速乘积之和，理想轴速采用同一分配权重；不等于轮胎接触功率、轴端燃油或电池功率。热预算单独记录假设热源与冷却。轮胎力参考点是聚合前/后轴接触，空间坐标未解析，渲染锚点仅示意。参数来自显式假设，不自动拼接 `car-data` 或把其他代际 M3 参数充当 G80。

## 验证

```powershell
.\tools\build.ps1
# build.ps1 创建 V: 映射后：
Set-Location V:\
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^physics\.constant_acceleration$'
.\build\vehicle_tests.exe convergence
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^extended\.' --output-on-failure
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^(aeromap_|cli\.aeromap)' --output-on-failure
```

现有 CTest 覆盖解析匀速/恒加速、滑行能量、制动/静止、顺风符号、步长细化、可复现性、非法配置、生命周期、终止时间/功率关系、附着预算、双动力模型、失败原子性、侧向接入与侧向载荷转移（`extended.lateral_turn`/`lateral_load_transfer`）、AeroMap 导入契约（`aero.*`）、实验清单往返/重算复现/写盘失败（`cli.manifest_roundtrip`/`replay_determinism`/`write_failure_explicit`/`replay-export`）、基线参数文件/来源约束/缺值不默认化（`params.*`）、循环能量解析/导入拒绝（`cycle.*` 4 项），以及 CLI 导出/非法输入/循环能量（`cli.cycle-energy`）。它们只证明测试工况下的软件与简化模型性质，**不等于整车科学验收**。

REQ-004 新增 13 项平面 AeroMap 接线/记录/重放/CLI 检查，当时共 **66 项**。本机 Windows 完整检查 66/66；独立命令角色受影响选择器 19/19、format-check 退出 0、EPA 转录核查 OK。默认地图未启用，不把此前性能证据当作新地图路径的性能或精度证据。

REQ-005 / DES-002 S0 新增独立 std-only 燃油映射与保持工况接受步记账，详见 `docs\FUEL_MODEL.md`。12项新检查使当时总数为 **78项**，Windows 完整构建/部署78/78、format-check退出0。Grok跨家族核心代码复核未发现阻塞缺陷；Gemini该次实现复核未返回结论。未接现有 extended、Qt 或生产CLI，不提供330i油耗，真实参数与科学状态不变。

DES-003 新增后驱定挡代数端口与S0纯工况桥接（`docs\RWD_MODEL.md`），14项新检查使当时注册总数为 **92项**。完整构建/部署92/92；独立复核发现的零轮速缺模式错误已修复，修复后受影响14/14、format-check0，并经独立复核确认解决。不将代数切片当完整S1或实车模型。

DES-004阶段A已接入真实ExtendedExperiment共享DP5：实际后轴滑移轮速、同阶段燃油/附件/损失求积和误差控制、公共步原子提交，以及共享内存应用，详见 `docs\DYNAMIC_FUEL_MODEL.md`。11项新增检查使当时总数 **103项**；完整Windows构建/部署103/103、format-check0，Grok实际改动独立复核无高置信阻塞。D1/D2为原创合成非恒速夹具，不是330i实车。舍入级非单调细化明确UNVALIDATED，不宣称阶数。新路径固定质量、无化学能闭合；默认演示不变，真实数据与科学门禁保留。

REQ-006 / DES-005阶段B已提供显式生产入口：

```powershell
.\build\vehicle_cli.exe --model dynamic --dynamic-config tests\data\dynamic-d1.json --output build\new-dynamic.csv
.\build\vehicle_cli.exe --replay build\new-dynamic.csv.manifest.json
```

合成配置全部字段/来源显式给出，不补车型参数；拒绝CLI物理覆盖和既有输出，原配置必须保留供重算。共享应用逐接受步同步记录125列、新manifest3冻结原始/规范配置身份，离散字段精确核对、连续列≤1e-6。15项新增检查使阶段B当时总数 **118项**，独立构建/复核已完成；实际反拖功率和estimated来源保留，失败不产成功清单。后续显式Qt入口见本页运行段，重算不是科学验证。

历史内测分支整合保留桌面稳定导出边界的前缀重算、审计事件、来源账本和中性演示车身；内测需求重编号REQ-009～012、桌面设计DES-006，不覆盖现有AeroMap/燃油文档。安装白名单/中性外发布构建与交叉回归使注册总数 **132项**。内部原创外形仅内部研究；对外包必须`VEHICLE_INTERNAL_ORIGINAL_BODY=OFF`，许可及干净Windows验证仍未完成，不自动授权外发。历史EVD-002.md仅归档，当前v0.2方法仍未冻结，科学状态不变。

REQ-013新增9项共享动态会话测试，当前注册总数 **141项**。独立runner完整Windows构建/部署141/141；后续worker失败恢复窄修完成定向9/9、真实Qt失败/重置恢复、D1/D2完整导出及旧演示前缀重算。记录失败保留真实lastAccepted/lastRecorded；重置仅在worker确认新Ready后提示成功。Qt工程交付复核见 `docs\DYNAMIC_FUEL_MODEL.md`，不得把这些软件证据当实车验证。

收敛检查包含光滑工况及跨越扭矩/功率分段点的工况，最后两级差值保留 PRD 的 ≤1% 门槛。分段点附近存在非单调细化，测试显式输出 `UNVALIDATED` 诊断；不声称整个适用域已验证收敛阶。2026-10-13 参考机当前会话已完成操作反馈、600 s 实时比与应用帧预算各 3 次测量（`docs/evidence/PERF-001.md`），均达到原性能门槛；主显示适配器未确认，不能替代独显会话复测。当前 GL 区域 1422×589，不与旧 1422×605 逐值比较；仍不构成整车验证。

桌面烟雾检查会实际创建窗口、运行、暂停、单步，并导出截图、CSV 和诊断后退出：

```powershell
$p = Start-Process .\build\vehicle_desktop.exe -ArgumentList '--smoke-dir','V:\build\smoke' -Wait -PassThru
$p.ExitCode
```

检查截图位于 `build\smoke\desktop.png`、`structure.png`、`bodywork.png`、`rear.png`、`interior.png`；诊断记录单步与暂停时帧不变。可加 `--legacy`、`--electric` 分别检查旧模型和 EV。`--hot-demo` 只显式设置高初温以检查热显示/冷却，不代表正常驾驶实测热状态。

实现与后续科学验收契约见 `docs\PRD.md`、`docs\ARCHITECTURE.md`。M0 中 Qt/VTK 对比、Chrono 后端和外部 CFD 通路尚未完成，不能把此原型标为完整 M0 验收通过。

## 科学工具链状态（2026-10-11 准备）

下表保留 2026-10-11 的声明与历史验证记录；当前构建机器的实际版本、Eigen 身份差异、工具可用性和检查缺口以 [ENVIRONMENT](docs/ENVIRONMENT.md) 为准，不能把历史记录当作本轮重验。

固定版本清单见 `tools\versions.json`；验证演示源码集中在 `tools\verify\`。状态口径：
**已安装** → **已编译验证**（构建成功并运行最小验证）→ **已接入应用**（用到本项目）→ **尚未实现**。

| 依赖 | 固定版本 | 安装位置 | 工具链 | 状态 |
|---|---|---|---|---|
| Eigen | 3.4.1 | `tools\thirdparty\src\eigen-3.4.1` | MinGW | 已编译验证 |
| GoogleTest | 1.18.0 | `tools\thirdparty\gtest-install` | MinGW | 已编译验证（未接入应用：仅 `vehicle_gtest` 演示目标） |
| HDF5 | 1.14.6 | `tools\thirdparty\hdf5-install` | MinGW 源码构建 | 已编译验证（写读一致 + units 属性）；未接入应用 |
| MSVC 工具链 | BuildTools 17.14.41 (14.44) | `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools` | — | 已安装 |
| Qt (MSVC) | 6.8.3 msvc2022_64 | `tools\qt\6.8.3\msvc2022_64` | MSVC | 已安装 |
| VTK | 9.7.1 | `tools\thirdparty\vtk-msvc-install` | MSVC | 已编译验证（Qt6 集成 demo 真实窗口+抓屏）；未接入应用 |
| Project Chrono | 10.0.0（core+vehicle 模块） | `tools\thirdparty\chrono-msvc-install` | MSVC | 已编译验证（官方 demo_CH_coords / demo_CH_powertrain / demo_VEH_Test_Accel 通过）；未接入应用 |
| OpenFOAM | v2606 (OpenCFD) | WSL2 Ubuntu 24.04.5，`D:\wsl\Ubuntu2404` | Linux GCC 13.3 | 已编译验证（icoFoam cavity 教程）；外部 CFD 执行通路未接任务管理器 |
| clang-format/clang-tidy | LLVM 23.1.3 | `tools\llvm\bin` | MSVC 构建的独立工具 | 已安装；.clang-format 已存在，当前检查缺口见 docs/ENVIRONMENT.md |
| vcpkg | 2026.07.29（baseline `9e593bb1`） | `tools\vcpkg` + 根 `vcpkg.json` | x64-windows (MSVC) | 已编译验证（eigen3 manifest 安装） |

新增入口（与现有 setup/build/run 并行，互不影响）：

```powershell
.\tools\build-sci.ps1            # 独立构建目录 build-sci：原型测试 + GoogleTest gtest.demo
.\tools\build-msvc.ps1           # MSVC 组件（-Component chrono|vtk|all）：Chrono 适配器 / VTK 基准
.\tools\cfd\run-case.ps1 -CasePath .\tools\cfd\cases\icoFoam-cavity   # WSL2+OpenFOAM 任务通路
.\tools\vcpkg\vcpkg.exe install --triplet x64-windows   # 根 vcpkg.json manifest 安装
wsl -d Ubuntu-24.04              # OpenFOAM 环境（source /usr/lib/openfoam/openfoam2606/etc/bashrc）
```

## P0 集成验证（M0 决策门证据，2026-10-11）

ARCHITECTURE §12 的三条通路均已取得**独立验证原型**（compiled-verified），尚未接入应用：

| 通路 | 产物 / 入口 | 结果 | 证据 |
|---|---|---|---|
| Chrono 单车约束/轮胎 + Windows 构建 | `adapters/chrono`（MSVC，`tools\build-msvc.ps1 -Component chrono`） | BMW_E90 + TMeasy：加速/制动/转向三场景 exit=0；制动**前轴 +4231 N / 后轴 −4184 N** 载荷转移 | `adapters/chrono/evidence/`、`adapters/chrono/README.md` |
| VTK 快照显示（帧预算/线程安全/部署） | `tools/verify/vtk`（MSVC，`-Component vtk`） | 600 帧、1 kHz 快照：帧时间 mean 7.49 / P50 6.80 / **P95 9.44 ms（≤16.7 ms）**；干净目录部署后启动 exit=0 | `tools/verify/vtk/evidence/`、`tools/verify/vtk/README.md` |
| WSL2/OpenFOAM 任务通路 | `tools/cfd/run-case.ps1` | cavity：blockMesh/icoFoam/checkMesh 全 exit=0、mesh-ok 400 cells、JSON 清单含 SHA256 与版本 | `external-cfd/manifests/`、`tools/cfd/README.md` |

要点：
- VTK/Chrono 为 MSVC 构建，不能链接进 MinGW 原型；MSVC 应用目标与构建预设待后续建立。
- WSL 发行版位于 `D:\wsl\Ubuntu2404`（用户指定 D 盘），`.wslconfig` 使用 `networkingMode=mirrored`。
- 大型依赖（`tools\qt`、`tools\thirdparty`、`tools\llvm`、`tools\vcpkg`、`build-*`）均不入库（见 `.gitignore`）；WSL 发行版文件在 `D:\wsl`（仓库外）。
- Chrono/VTK/OpenFOAM 验证通过**不等于**接入后端的科学验收；接入属于后续开发（PRD M0–M5）。

## P1 进展（2026-10-11）

本阶段（P1）三项工作，来源为 PRD §5.1.1、§5.4、§5.6、§6.1、§7.1（注意：`docs/MODELS_EXTENSIONS.md` 中的优先级标记 P1 指"M1 闭环需要"，与此处阶段代号含义不同）：

| 项 | 状态 | 文件 |
|---|---|---|
| 基线参数冻结（PRD §5.1.1） | 美国 2024 款 Model 3 RWD / 330i Sedan 后驱身份已按 STRATEGY §5 决定；EPA 标签字段已入库 `data/baseline/*.params`，其余显式缺失。O-004 原始 Test Car List 已下载，试验质量/滑行阻力 A/B/C 待身份与单位核对后提取；轮胎配置未冻结。**未接入动力学，导入成功≠验证**，模型继续使用 assumed 值 | `docs/BASELINE_PARAMETERS.md`、`adapters/params/README.md` |
| 验收条件冻结（PRD §6.1/§7.1） | 已冻结；参考机指纹已采集（R7 5800X / 64 GB / RTX 3060 Ti，并存在虚拟显示适配器）。1920×1080 基准 3 次运行 P95：VTK 快照 8.60 / 7.54 / 8.10 ms，应用场景 6 次运行 P95 为 1.87–2.31 ms，其中 1 次出现瞬时抖动（P95 12.17 ms、最大 20.1 ms，原因未查明，见 `docs/ACCEPTANCE_CONDITIONS.md`）；均 ≤16.7 ms，CPU 提交墙钟，不含 GPU。交互反馈、CFD 资源字段仍待测 | `docs/ACCEPTANCE_CONDITIONS.md`、`docs/reference-machine.json`、`tools/perf/` |
| 横向动力学（线性二自由度） | 已实现并通过 6 项解析 CTest，**已接入扩展模型**（`extended.lateral_turn`；界面转弯/侧风场景、HUD、CSV、前轮转角与航向可视化；转弯时以橙色线绘制已接受步世界轨迹，显示用有界环形缓冲 4096 点，道路本身仍为直线示意）。**侧向仅扩展模型；legacy 无侧向层**（HUD 明示）。参数为假设值，未与实测比对 | `include/vehicle/lateral.hpp`、`src/lateral.cpp`、`tests/lateral_tests.cpp`、`docs/LATERAL_MODEL.md` |

构建检查：CMake 注册 53 项 CTest（13 physics + 14 extended + 10 CLI + 6 lateral + 3 aero + 3 params + 4 cycle）。Linux 既有记录为 53/53；2026-10-13 修复 CRLF 回放与末列空值后，本机 `tools\build.ps1` **53/53、部署完成**，真实 desktop smoke 退出 0。PR #3 的 Windows push/PR CI 均成功（38281671483 / 38281680437），日志确认 **53/53**。EPA 标签转录核查 OK，原始数据哈希未放宽。这些是软件与复现检查，不是整车科学验证。输入身份矛盾与方法草案阻塞见 `docs/NEXT_STEPS.md` §2.14。

## 原生多模型编排

GPT-6.1 Sol 作为协调入口，按任务派发需求、设计、实现、研究、构建和独立复核；不依赖旧 OMO 插件：

```powershell
copilot --agent vehicle-lead --model gpt-6.1-sol --reasoning-effort medium
```

现有九个原生角色；需求分析与证据把关为 Grok 4.7，代码/科学正确性复核为 Kimi K3，其他专业角色与推理档位见 `docs/MODEL_ROUTING.md` §8。新角色需要新会话或 `/restart` 加载。Opus 当前不可用，此配置不称为 Opus 编排；模型派发成功不等于科学验证。

## 交接文档索引

供下一位 agent 快速定位：

| 文档 | 内容 |
|---|---|
| [项目推进总结](docs/PROJECT_SUMMARY.md) | 当前证据、推进问题、数据缺失后备方案与优先行动；含可复用交付 skill |
| `docs/ENVIRONMENT.md` | 全新机器搭建与依赖（原型最小集 + 可选高保真/CFD 工具链） |
| `docs/NEXT_STEPS.md` | 下一步开发计划（视觉美化、物理接入、CI 等，含负责人/证据/停止条件） |
| `docs/PHYSICS_AERO_STATUS.md` | 物理与气动的真实性分级（哪些是真实实现、哪些是假设、哪些是纯显示） |
| `docs/EXTERIOR_DESIGN_IP.md` | 外观与知识产权（为何不照抄 911 等受保护造型） |
| `docs/AGENT_AUTOREVIEW.md` | 如何让不同模型在任务结束后自动复核 |
| `docs/BASELINE_PARAMETERS.md` | 基线参数冻结状态与所需用户输入 |
| `docs/LATERAL_MODEL.md` | 线性二自由度横向模型与验证 |
| `docs/ACCEPTANCE_CONDITIONS.md` | 冻结的验收门槛与实测结果 |
| `docs/OWNER_ACTIONS.md` | **只能由所有者处理的待办**（CI 批准、合并、参考机实测、手动下载数据） |
| `AGENTS.md` | 多 agent 协同入口（Codex 等读取）：角色、写入范围、交接物、红线 |
| `docs/agents/` | 产品层角色定义与派单提示词 |
| `docs/STRATEGY.md` | 产品战略版本化记录（待用户审核） |
| `docs/requirements/`、`docs/evidence/` | 需求条目（REQ）与验证证据卡（EVD）及模板 |

### 近期变更（2026-10-12）

- **A0 外形**：快背车顶线（`fastbackZ`）、贯穿式前后灯带、整体下压更流线——大胆参考流行轿车比例的**原创**设计（个人研究、非商业，见 `docs/EXTERIOR_DESIGN_IP.md`）。
- **B2 横向接入**：线性二自由度模型接入扩展模型（接受步耦合）；界面新增"恒定半径转弯/侧风"预设与方向盘转角/侧风输入，HUD 显示横摆率/侧向加速度/半径/航向，相机随航向旋转、前轮转角可视化；CLI 新增 `--steer/--crosswind`；CSV 新增侧向列。新测试 `extended.lateral_turn`。
- 空气动力/车身材质/天空等细节见上轮变更。

### W1 变更（2026-10-12，7 天计划 D1–D7）

- **C2**：全树 clang-format（纯格式提交），`format-check` 退出 0。
- **B2 收尾**：已接受步世界 X/Y 与航向原子提交；转弯时绘制已行驶轨迹（显示用环形缓冲）；HUD/README/PRD 明示"侧向仅扩展模型"。
- **B3 侧向载荷转移**：准静态左右轮荷（仅诊断，不回馈轮胎力，避免代数环与重复施力），轮荷为负显式失败；CSV schema 4；`extended.lateral_load_transfer`（见 `docs/LATERAL_MODEL.md` §6）。
- **B4 AeroMap**：导入契约 + 纯 C++ 适配器（`adapters/aero`）、单位/坐标系/参考点/有效域/哈希校验，科研拒绝外插；**未接入物理步**，侧风侧向力仍为 assumed 常量。
- **D5 性能入口**：桌面 `--latency-dir`、CLI `--perf-report`。
- **D6 实验清单**：`manifest.json` + `vehicle_cli --replay`。

## 状态（2026-10-15）

- 灰名单与止损：ACC-REV-002 黑/灰/白名单及止损规则**已由用户全项签批（2026-10-15，委派判断）**；替代做法、声明上限与恢复条件生效，冻结数值门槛不变。
- 声明档：ACC-REV-001 v0.2“区间一致（未验证）”已签批，已落盘 `docs/ACCEPTANCE_CONDITIONS.md` §4 表下注释。
- 教学试点交付定义：PRD-REV-002 已签批；试点=免费、受控、中性车身、通用燃油教学实验 + 实验复现，**不称科研验证版**；阶段 C 门槛不变。
- 合并状态：PR #11/#13/#15 均已在 main；整车验证仍“阻塞：需授权参考数据”。
