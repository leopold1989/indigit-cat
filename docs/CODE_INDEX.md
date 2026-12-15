# 代码索引

<a id="top"></a>

按问题定位代码。原型配置从 ADAPTER06 进入，APP07 分派命令，APP06 推进会话，CORE10 至 CORE12 处理模型和研究。原生 Workbench 见 APP09，Studio 的 Qt、原生展示层和 Three.js 分别见 UI04、UI07、UI08。双车工作台与 Qt 对照见 UI09。风洞示意烟迹和切片展示见 UI06，二维流场的导入与示踪见 ADAPTER08。两版程序对比见 TEST04，已有长测的复用见 TEST05。

每条的“核对版本”指核对实现时的源码提交。首版基线为 `57de3ecedf66a86b331868b6159a65a25f015322`，详见 [首版核对记录](../specs/001-simplify-code-index/index-symbols.md) 和 [首版实施验证](../specs/001-simplify-code-index/validation.md)。本轮逐项复查了全部入口和测试。条件注册和实际执行的范围见 [第一阶段](../specs/001-simplify-code-index/refactor-20261212.md) 和 [第二阶段](../specs/001-simplify-code-index/refactor-20261215.md) 的重构记录。

本页维护唯一一份导航数据。领域归属不改变依赖。C++20，内部 SI，右手 Z 向上，车体 X 向前、Y 向左。“已实现”表示源码已有对应行为。测试注册、实际执行、实车标定和独立留出验证分别记录。

[架构](ARCHITECTURE.md)、[环境](ENVIRONMENT.md)、[科学状态](PHYSICS_AERO_STATUS.md)、[验收](ACCEPTANCE_CONDITIONS.md) 各自维护对应结论。Chrono 独立工程与 SDK-free 契约分开。完整 VTK 主视图和实时 CFD 平台仍属计划项。

格式为六个固定 H2、稳定前缀数字 ID 的 H3、十个固定单行字段。只支持内联链接（空格目标用尖括号）、UTF-8 百分号路径及显式 ASCII 锚点。不支持引用式链接、图片、表格、嵌套目标和 fenced code。缺失写“缺失：具体原因”。外链只报告不访问。

从仓库根目录执行 `python -B tools/check_code_index.py --index docs/CODE_INDEX.md`。加 `--json` 即可在标准输出读取同一份解析结果。Python 3.12.6 标准库即可运行。索引路径相对调用目录，链接相对本文。工具只读，不执行文中的命令，不验证源码语义。

版本字段 `schemaVersion` 为整数 1。`entries` 按文档顺序列出 `id`、`title`、`domain`、`fields` 和 `paths`。十个中文原字段的缺项为 `null`。`paths.files`、`paths.entryPoints` 和 `paths.tests` 分别保存文件、入口和测试的仓内正斜杠路径及锚点。`counts` 汇总条目、各领域覆盖、错误及外链数。`errors` 与 `externalTargets` 保留诊断和外链。

退出 0 表示结构和本地引用通过。内容错误退出 1，JSON 模式仍有可解析的诊断。参数、读取或编码错误退出 2，诊断写入标准错误。按环境文档配置 `build` 后再运行各条目中的命令。Qt、Chrono 及可选 Python 测试有额外注册条件。指定 CTest 用例时保留 `--no-tests=error`，以便在构建目录不对或未注册时显式失败。

## 仿真核心

### CORE01 纵向 legacy
- 领域：仿真核心
- 状态：已实现
- 职责：隐式中点纵向状态、停车与能量；默认 CLI legacy，参数 assumed，未车辆标定。
- 文件：[simulation.hpp](../include/vehicle/simulation.hpp)；[simulation.cpp](../src/simulation.cpp)
- 入口：[simulation.hpp](../include/vehicle/simulation.hpp) 中的 `Experiment` 持有纵向配置、当前快照和已接受的步数。
- 测试：[simulation_tests.cpp](../tests/simulation_tests.cpp)；`physics.constant_acceleration`。
- 执行：`ctest --test-dir build -R "^physics\.constant_acceleration$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[simulation.hpp](../include/vehicle/simulation.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE02 扩展动力与热状态
- 领域：仿真核心
- 状态：已实现
- 职责：DP54 扩展轴滑移、热和换挡演示；固定前后扭矩分配并非真实控制器。
- 文件：[extended.hpp](../include/vehicle/extended.hpp)；[extended.cpp](../src/extended.cpp)
- 入口：[extended.hpp](../include/vehicle/extended.hpp) 中的 `ExtendedExperiment` 用扩展或动态燃油配置建立实验，负责推进和读取状态快照。
- 测试：[extended_tests.cpp](../tests/extended_tests.cpp)；`extended.energy`。
- 执行：`ctest --test-dir build -R "^extended\.energy$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[extended.hpp](../include/vehicle/extended.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE03 平面侧向
- 领域：仿真核心
- 状态：已实现
- 职责：线性自行车 RK4；速度/侧偏有效域有限，不能宣称全工况。
- 文件：[lateral.cpp](../src/lateral.cpp)；[lateral.hpp](../include/vehicle/lateral.hpp)
- 入口：[lateral.cpp](../src/lateral.cpp) 中的 `advance` 返回横向积分的步末状态。
- 测试：[lateral_tests.cpp](../tests/lateral_tests.cpp)；`lateral.steady_gain_understeer`。
- 执行：`ctest --test-dir build -R "^lateral\.steady_gain_understeer$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[lateral.cpp](../src/lateral.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE04 轮胎和轮地接触
- 领域：仿真核心
- 状态：已实现
- 职责：Magic Formula 纯/联合滑移和轮地适配；来源与有效域受检，缺实车标定。
- 文件：[tire.cpp](../src/tire.cpp)、[wheel_contact.hpp](../include/vehicle/wheel_contact.hpp)、[wheel_contact.cpp](../src/wheel_contact.cpp)
- 入口：[tire.cpp](../src/tire.cpp) 中的 `evaluate` 从法向载荷、滑移率、侧偏角和外倾角计算轮胎纵横向力。[wheel_contact.hpp](../include/vehicle/wheel_contact.hpp) 中的 `FourWheelContact` 负责四轮接触层的载荷和状态输入。
- 测试：[tire_tests.cpp](../tests/tire_tests.cpp)、[wheel_contact_tests.cpp](../tests/wheel_contact_tests.cpp)，对应 `tire.analytic`、`wheel_contact.combined_slip`、`wheel_contact.out_of_domain`。
- 执行：`ctest --test-dir build -R "^(tire\.analytic|wheel_contact\.combined_slip|wheel_contact\.out_of_domain)$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[tire.cpp](../src/tire.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE05 部件车辆与平面动力学
- 领域：仿真核心
- 状态：独立原型
- 职责：ComponentVehicle 提供来源、质量和几何定义。FourWheelPlanar 保存模型和接触参数，平面状态由调用方传入。
- 文件：[component_dynamics.hpp](../include/vehicle/component_dynamics.hpp)、[component_dynamics.cpp](../src/component_dynamics.cpp)、[component_vehicle.cpp](../src/component_vehicle.cpp)
- 入口：[component_dynamics.hpp](../include/vehicle/component_dynamics.hpp) 中的 `FourWheelPlanar` 接受调用方传入的平面状态，评估阶段、试算或推进指定区间。
- 测试：[component_dynamics_tests.cpp](../tests/component_dynamics_tests.cpp)；`component_dynamics.straight_oracle`。
- 执行：`ctest --test-dir build -R "^component_dynamics\.straight_oracle$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[component_dynamics.hpp](../include/vehicle/component_dynamics.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE06 七垂向悬架
- 领域：仿真核心
- 状态：独立原型
- 职责：导向车轮和七垂向原型；载荷单所有者、事件及拒绝步不提交。
- 文件：[component_suspension.hpp](../include/vehicle/component_suspension.hpp)；[component_suspension.cpp](../src/component_suspension.cpp)
- 入口：[component_suspension.hpp](../include/vehicle/component_suspension.hpp) 中的 `SevenVerticalVehicle` 初始化全车状态并按给定状态计算运动学和机械阶段。
- 测试：[component_suspension_tests.cpp](../tests/component_suspension_tests.cpp)；`suspension.static_load_oracle`。
- 执行：`ctest --test-dir build -R "^suspension\.static_load_oracle$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[component_suspension.hpp](../include/vehicle/component_suspension.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE07 燃油与固定后驱
- 领域：仿真核心
- 状态：已实现
- 职责：燃油模型/接受区间账本，固定 RWD 端口和油耗可用性；化学能闭合及车辆验证缺失。
- 文件：[fuel.hpp](../include/vehicle/fuel.hpp)；[rwd.cpp](../src/rwd.cpp)
- 入口：[fuel.hpp](../include/vehicle/fuel.hpp) 中的 `FuelLedger` 将试算与提交分开，快照返回已接受的燃油账本。
- 测试：[fuel_tests.cpp](../tests/fuel_tests.cpp)；`fuel.hand_oracle`。
- 执行：`ctest --test-dir build -R "^fuel\.hand_oracle$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[fuel.hpp](../include/vehicle/fuel.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE08 动态燃油状态
- 领域：仿真核心
- 状态：已实现
- 职责：动态燃油 DP54 与 schema1/schema2 独立身份；直接率与合成 BSFC 不混用。
- 文件：[dynamic_fuel.cpp](../src/dynamic_fuel.cpp)；[dynamic_fuel.hpp](../include/vehicle/dynamic_fuel.hpp)
- 入口：[dynamic_fuel.cpp](../src/dynamic_fuel.cpp) 中的 `validateDynamicFuel` 核对配置标识、来源策略和量纲并返回数值边界。
- 测试：[dynamic_fuel_tests.cpp](../tests/dynamic_fuel_tests.cpp)；`dynamic_fuel.initial_oracle`。
- 执行：`ctest --test-dir build -R "^dynamic_fuel\.initial_oracle$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[dynamic_fuel.cpp](../src/dynamic_fuel.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE09 气动映射与行驶循环
- 领域：仿真核心
- 状态：已实现
- 职责：按给定速度循环计算轮端牵引能量。气动查询使用已有映射，科学模式拒绝超出有效域的输入。在物理步内不启动 CFD。
- 文件：[cycle.cpp](../src/cycle.cpp)；[aero.cpp](../src/aero.cpp)
- 入口：[cycle.cpp](../src/cycle.cpp) 中的 `tractiveEnergy` 按速度记录和道路负载计算正负轮端能量。[aero.cpp](../src/aero.cpp) 中的 `lookup` 按速度、侧偏和离地高度查表，处理姿态和有效域限制。
- 测试：[cycle_tests.cpp](../tests/cycle_tests.cpp)、[aero_tests.cpp](../tests/aero_tests.cpp)，对应 `cycle.constant_speed_analytic`、`aero.out_of_domain`、`aero.unsupported_attitude`。
- 执行：`ctest --test-dir build -R "^(cycle\.constant_speed_analytic|aero\.out_of_domain|aero\.unsupported_attitude)$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[cycle.cpp](../src/cycle.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE10 原型定义与装配
- 领域：仿真核心
- 状态：已实现
- 职责：`vehicle_core` 构造带来源与模型身份的原型定义，按装配层级核对部件、坐标变换和转子归属。
- 文件：[prototype_definition.hpp](../include/vehicle/prototype_definition.hpp)、[prototype_assembly.hpp](../include/vehicle/prototype_assembly.hpp)、[prototype_definition.cpp](../src/prototype_definition.cpp)、[prototype_assembly.cpp](../src/prototype_assembly.cpp)
- 入口：[prototype_definition.cpp](../src/prototype_definition.cpp) 中的 `PrototypeDefinition::PrototypeDefinition`。[prototype_assembly.cpp](../src/prototype_assembly.cpp) 中的 `PrototypeAssembly::PrototypeAssembly`、`PrototypeAssembly::validateRotorPartitions`。
- 测试：[prototype_assembly_tests.cpp](../tests/prototype_assembly_tests.cpp)，对应 `prototype_assembly.worked_values`、`prototype_assembly.rotor_partition`、`prototype_assembly.mount_transform_nested`。
- 执行：`ctest --test-dir build -R "^(prototype_assembly\.worked_values|prototype_assembly\.rotor_partition|prototype_assembly\.mount_transform_nested)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE11 原型机械、动力、电池与热端口
- 领域：仿真核心
- 状态：已实现
- 职责：`vehicle_core` 复用悬架机械状态，计算动力贡献、电池可行电流、热变化率和气动力准入。联合阶段由 APP06 编排。
- 文件：[prototype_dynamics.hpp](../include/vehicle/prototype_dynamics.hpp)、[prototype_dynamics.cpp](../src/prototype_dynamics.cpp)、[prototype_stage_ports.cpp](../src/prototype_stage_ports.cpp)、[prototype_powertrain.cpp](../src/prototype_powertrain.cpp)、[prototype_electrical.cpp](../src/prototype_electrical.cpp)、[prototype_thermal.cpp](../src/prototype_thermal.cpp)、[prototype_aero.cpp](../src/prototype_aero.cpp)
- 入口：[prototype_dynamics.cpp](../src/prototype_dynamics.cpp) 中的 `PrototypeDynamics::PrototypeDynamics`。[prototype_powertrain.cpp](../src/prototype_powertrain.cpp) 中的 `PowertrainStagePort::evaluate`。[prototype_electrical.cpp](../src/prototype_electrical.cpp) 中的 `BatteryModel::solveCurrent`。[prototype_thermal.cpp](../src/prototype_thermal.cpp) 中的 `ThermalModel::evaluateRate`。[prototype_aero.cpp](../src/prototype_aero.cpp) 中的 `admitPrototypeAero`。
- 测试：[prototype_drive_tests.cpp](../tests/prototype_drive_tests.cpp)、[prototype_powertrain_tests.cpp](../tests/prototype_powertrain_tests.cpp)、[prototype_electrical_tests.cpp](../tests/prototype_electrical_tests.cpp)、[prototype_thermal_tests.cpp](../tests/prototype_thermal_tests.cpp)、[prototype_aero_tests.cpp](../tests/prototype_aero_tests.cpp)，对应 `prototype_drive.general_static`、`prototype_powertrain.shaft_balance`、`prototype_electrical.energy_cycle`、`prototype_thermal.continuous_limit`、`prototype_aero.wrench_transform`。
- 执行：`ctest --test-dir build -R "^(prototype_drive\.general_static|prototype_powertrain\.shaft_balance|prototype_electrical\.energy_cycle|prototype_thermal\.continuous_limit|prototype_aero\.wrench_transform)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### CORE12 原型设计空间与研究预算
- 领域：仿真核心
- 状态：已实现
- 职责：`vehicle_core` 展开设计变量，按执行预算、取消信号和检查点运行研究，分析不确定性并生成测量优先级。CLI 读写见 APP07。
- 文件：[prototype_design_space.cpp](../src/prototype_design_space.cpp)、[prototype_constraints.cpp](../src/prototype_constraints.cpp)、[prototype_study.cpp](../src/prototype_study.cpp)、[prototype_uncertainty.cpp](../src/prototype_uncertainty.cpp)、[prototype_measurement_plan.cpp](../src/prototype_measurement_plan.cpp)
- 入口：[prototype_design_space.cpp](../src/prototype_design_space.cpp) 中的 `PrototypeDesignSpace::expand`。[prototype_study.cpp](../src/prototype_study.cpp) 中的 `PrototypeStudy::run`。[prototype_uncertainty.cpp](../src/prototype_uncertainty.cpp) 中的 `analyzeUncertainty`。[prototype_measurement_plan.cpp](../src/prototype_measurement_plan.cpp) 中的 `planMeasurements`。
- 测试：[prototype_study_tests.cpp](../tests/prototype_study_tests.cpp)、[prototype_uncertainty_tests.cpp](../tests/prototype_uncertainty_tests.cpp)、[prototype_measurement_tests.cpp](../tests/prototype_measurement_tests.cpp)，对应 `prototype_study.budget_cancel_resume`、`prototype_uncertainty.correlated_sources`、`prototype_measurement.traceable_priority`。
- 执行：`ctest --test-dir build -R "^(prototype_study\.budget_cancel_resume|prototype_uncertainty\.correlated_sources|prototype_measurement\.traceable_priority)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

## 应用层

### APP01 原生命令行解析与调度
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_cli` 按原有顺序分派本机参数。配置类命令共享三项参数读取，研究与原型报告共享双路径读取。常规运行、循环、配对、回放各自处理输入和诊断。
- 文件：[headless.cpp](../src/headless.cpp)、[prototype_commands.hpp](../src/cli/prototype_commands.hpp)、[manifest.hpp](../include/vehicle/manifest.hpp)
- 入口：[headless.cpp](../src/headless.cpp) 中的 `wmain`、`main`、`run`、`runConfigured`、`runPrototypeFiles`、`runGeneral`、`replayRecording`。
- 测试：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake)、[manifest_tests.cpp](../tests/manifest_tests.cpp)，对应 `cli.native_arguments`、`cli.manifest_roundtrip`。
- 执行：`ctest --test-dir build -R "^(cli\.native_arguments|cli\.manifest_roundtrip)$" --no-tests=error --output-on-failure`。
- 前提：构建 `vehicle_cli` 并启用 `BUILD_TESTING=ON`。Windows 使用 `wmain`，其他平台使用 `main`。MinGW 13.1.0 可能在分派前展开 `\\?\` 路径前缀。CLI 优先传普通路径，限制见 [回归记录](../specs/001-simplify-code-index/refactor-20261212.md)。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP02 记录与回放
- 领域：应用层
- 状态：已实现
- 职责：冻结配置/身份输出 CSV+manifest，重新求解回放比较；重现性不等于准确性。
- 文件：[manifest.cpp](../src/manifest.cpp)；[manifest.hpp](../include/vehicle/manifest.hpp)
- 入口：[manifest.cpp](../src/manifest.cpp) 中的 `runToCsv` 按请求运行实验并生成时间序列与清单。
- 测试：[manifest_tests.cpp](../tests/manifest_tests.cpp)；`cli.replay_determinism`。
- 执行：`ctest --test-dir build -R "^cli\.replay_determinism$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[manifest.cpp](../src/manifest.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP03 动态运行与交互日志
- 领域：应用层
- 状态：已实现
- 职责：准备动态配置、不可变身份及单所有者交互会话；仅完整接受日志可导出。
- 文件：[dynamic_recording.cpp](../src/dynamic_recording.cpp)；[dynamic_application.cpp](../src/dynamic_application.cpp)
- 入口：[dynamic_recording.cpp](../src/dynamic_recording.cpp) 中的 `prepareDynamic` 解析配置路径并冻结运行所需的输入身份。
- 测试：[dynamic_session_tests.cpp](../tests/dynamic_session_tests.cpp)；`dynamic_session.lifecycle`。
- 执行：`ctest --test-dir build -R "^dynamic_session\.lifecycle$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[dynamic_recording.cpp](../src/dynamic_recording.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP04 实验报告与共享路径
- 领域：应用层
- 状态：已实现
- 职责：读取和核查记录后生成 HTML。CSV 必须与清单位于同一目录。Windows 同时核对文件句柄解析出的最终路径。保留原有路径转换与发布保护。
- 文件：[experiment_report.cpp](../src/experiment_report.cpp)、[report_path.hpp](../src/common/report_path.hpp)、[io.cpp](../src/common/io.cpp)
- 入口：[experiment_report.cpp](../src/experiment_report.cpp) 中的 `writeExperimentReport` 读取一份或两份记录后发布新的 HTML 文件。[report_path.hpp](../src/common/report_path.hpp) 中的 `sameDirectory` 检查目录。
- 测试：[experiment_report_tests.cpp](../tests/experiment_report_tests.cpp)，包括 `report.single`、`report.paths`、`report.output` 和 `report.comparison`。
- 执行：`ctest --test-dir build -R "^report\." --no-tests=error --output-on-failure`。加 `-V` 核对符号链接夹具是否真正创建。
- 前提：`BUILD_TESTING=ON`。Windows 创建链接需要系统授权。仅凭用例退出码不能确认权限受限的分支已执行。
- 依据：[原失败记录](../specs/001-simplify-code-index/blocked-c01.md)、[修复和真实链接复验](../specs/001-simplify-code-index/refactor-20261215.md)、[CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP05 配对实验
- 领域：应用层
- 状态：已实现
- 职责：配对同步步进、不可变帧与 bundle 导出；非自动标定器。
- 文件：[paired_experiment.hpp](../include/vehicle/paired_experiment.hpp)；[paired_experiment.cpp](../src/paired_experiment.cpp)
- 入口：[paired_experiment.hpp](../include/vehicle/paired_experiment.hpp) 中的 `PairedExperiment` 同步控制两侧的开始、暂停与推进，保留每一对接受帧。
- 测试：[paired_experiment_tests.cpp](../tests/paired_experiment_tests.cpp)；`paired.equality`。
- 执行：`ctest --test-dir build -R "^paired\.equality$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[paired_experiment.hpp](../include/vehicle/paired_experiment.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP06 原型会话、联合阶段与记录
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_recording` 从有类型的定义准备会话，计算机械、电气和热状态的联合阶段。只发布已完成会话的记录，拒步或取消保留上次接受状态。
- 文件：[prototype_application.hpp](../include/vehicle/prototype_application.hpp)、[prototype_application.cpp](../src/prototype_application.cpp)、[prototype_joint_internal.hpp](../src/prototype_joint_internal.hpp)、[prototype_joint_stage.cpp](../src/prototype_joint_stage.cpp)、[prototype_joint_integrator.cpp](../src/prototype_joint_integrator.cpp)、[prototype_recording.cpp](../src/prototype_recording.cpp)
- 入口：[prototype_application.cpp](../src/prototype_application.cpp) 中的 `preparePrototype`、`PrototypeInteractiveSession::step`。[prototype_joint_stage.cpp](../src/prototype_joint_stage.cpp) 中的 `evaluate`。[prototype_joint_integrator.cpp](../src/prototype_joint_integrator.cpp) 中的 `advance`。[prototype_recording.cpp](../src/prototype_recording.cpp) 中的 `exportPrototypeCompleted`。
- 测试：[prototype_session_tests.cpp](../tests/prototype_session_tests.cpp)、[prototype_joint_tests.cpp](../tests/prototype_joint_tests.cpp)，对应 `prototype_session.run_replay`、`prototype_session.joint_quadrature`、`prototype_session.joint_late_mechanical_rollback`、`prototype_recording.write_failure`。
- 执行：`ctest --test-dir build -R "^(prototype_session\.run_replay|prototype_session\.joint_quadrature|prototype_session\.joint_late_mechanical_rollback|prototype_recording\.write_failure)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP07 原型运行、重算、研究与报告
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_cli` 复用 ADAPTER06 配置语义和 APP06 会话。重算从记录内嵌定义恢复输入。研究逐案例记录结果，`vehicle_application` 负责报告及报告包。
- 文件：[prototype_commands.hpp](../src/cli/prototype_commands.hpp)、[prototype_run.cpp](../src/cli/prototype_run.cpp)、[prototype_study.cpp](../src/cli/prototype_study.cpp)、[prototype_report.cpp](../src/prototype_report.cpp)
- 入口：[prototype_run.cpp](../src/cli/prototype_run.cpp) 中的 `runPrototype`、`tryReplayPrototype`。[prototype_study.cpp](../src/cli/prototype_study.cpp) 中的 `runPrototypeStudy`。[prototype_report.cpp](../src/prototype_report.cpp) 中的 `writePrototypeReport`、`writePrototypeReportBundle`。
- 测试：[prototype_cli_test.cmake](../tests/prototype_cli_test.cmake)、[prototype_joint_cli_test.cmake](../tests/prototype_joint_cli_test.cmake)、[prototype_study_cli_test.cmake](../tests/prototype_study_cli_test.cmake)、[prototype_report_cli_test.cmake](../tests/prototype_report_cli_test.cmake)，对应 `prototype_cli.happy`、`prototype_cli.replay_dispatch`、`prototype_joint_cli.identity_oracle`、`prototype_study.matches_single_runs`、`prototype_report.cli_replay`。
- 执行：`ctest --test-dir build -R "^(prototype_cli\.happy|prototype_cli\.replay_dispatch|prototype_joint_cli\.identity_oracle|prototype_study\.matches_single_runs|prototype_report\.cli_replay)$" --no-tests=error --output-on-failure`。
- 前提：构建 `vehicle_cli` 并启用 `BUILD_TESTING=ON`。脚本直接调用 `python3`。在 Windows 用 `Get-Command python3` 核对解释器，避免选用 QGIS 附带的版本。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP08 原型教学实验
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_teaching` 读取课程、检查锁定字段并准备变体与会话配置。课程和配置读取复用同一组私有字段检查，教学比较沿用原型应用的运行和回放。
- 文件：[prototype_teaching.hpp](../include/vehicle/prototype_teaching.hpp)、[prototype_teaching.cpp](../src/prototype_teaching.cpp)、[prototype_teaching_internal.hpp](../src/prototype_teaching_internal.hpp)、[prototype_teaching_lesson.cpp](../src/prototype_teaching_lesson.cpp)、[prototype_teaching_config.cpp](../src/prototype_teaching_config.cpp)
- 入口：[prototype_teaching.cpp](../src/prototype_teaching.cpp) 中的 `readTeachingLesson`、`prepareTeachingVariant`。[prototype_teaching_lesson.cpp](../src/prototype_teaching_lesson.cpp) 中的 `readLesson`。[prototype_teaching_config.cpp](../src/prototype_teaching_config.cpp) 中的 `prepareVariant`。[prototype_teaching_internal.hpp](../src/prototype_teaching_internal.hpp) 中的 `require`、`field`、`text`。
- 测试：[prototype_teaching_tests.cpp](../tests/prototype_teaching_tests.cpp)，对应 `prototype_teaching.mass_position`、`prototype_teaching.drive_ratio`、`prototype_teaching.tire_grip`、`prototype_teaching.cooling_limited`。
- 执行：`ctest --test-dir build -R "^(prototype_teaching\.mass_position|prototype_teaching\.drive_ratio|prototype_teaching\.tire_grip|prototype_teaching\.cooling_limited)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### APP09 Workbench 原生会话与 Worker
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_application` 管理准备、命令顺序、样本与日志。`vehicle_workbench_worker` 在进程边界处理标准输入输出和可信配置。服务端检查见 DATA07。
- 文件：[workbench_session.hpp](../include/vehicle/workbench_session.hpp)、[workbench_session.cpp](../src/workbench_session.cpp)、[workbench_worker.cpp](../src/workbench_worker.cpp)
- 入口：[workbench_session.cpp](../src/workbench_session.cpp) 中的 `WorkbenchSession::prepare`、`WorkbenchSession::command`。[workbench_worker.cpp](../src/workbench_worker.cpp) 中的 `main`。
- 测试：[workbench_session_tests.cpp](../tests/workbench_session_tests.cpp)、[workbench_worker_test.py](../tests/workbench_worker_test.py)，对应 `workbench.session`、`workbench.worker`。
- 执行：`ctest --test-dir build -R "^(workbench\.session)$" --no-tests=error --output-on-failure`。另用 `ctest --test-dir build-optional -R "^workbench\.worker$" --no-tests=error --output-on-failure` 检查可选 Worker。
- 前提：默认注册 `workbench.session`。另在独立的 `build-optional` 目录中启用 `BUILD_TESTING=ON`、`VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS=ON` 和 Python 3.12.6，构建 Worker 与 CLI 后才可执行 `workbench.worker`。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

## 适配器

### ADAPTER01 动态配置与严格 JSON
- 领域：适配器
- 状态：已实现
- 职责：边界层解析 JSON、来源和单位；不向领域层引入存储格式。
- 文件：[dynamic_config.cpp](../adapters/dynamic/dynamic_config.cpp)；[strict_json.cpp](../adapters/dynamic/strict_json.cpp)
- 入口：[dynamic_config.cpp](../adapters/dynamic/dynamic_config.cpp) 中的 `decodeConfig` 绑定并验证动态燃油配置的字段。
- 测试：[dynamic_production_tests.cpp](../tests/dynamic_production_tests.cpp)；`dynamic_config.strict_json`。
- 执行：`ctest --test-dir build -R "^dynamic_config\.strict_json$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[dynamic_config.cpp](../adapters/dynamic/dynamic_config.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER02 气动和循环导入
- 领域：适配器
- 状态：已实现
- 职责：导入版本化映射并做坐标/单位转换；规定循环由 importCycle 导入。
- 文件：[aero_import.cpp](../adapters/aero/aero_import.cpp)；[cycle_import.cpp](../adapters/cycle/cycle_import.cpp)
- 入口：[aero_import.cpp](../adapters/aero/aero_import.cpp) 中的 `importAeroMap` 读取气动映射。[cycle_import.cpp](../adapters/cycle/cycle_import.cpp) 中的 `importCycle` 读取规定行驶循环。
- 测试：[aero_tests.cpp](../tests/aero_tests.cpp)、[cycle_tests.cpp](../tests/cycle_tests.cpp)，对应 `aero.frame_conversion_equivalence`、`cycle.import_rejects`。
- 执行：`ctest --test-dir build -R "^(aero\.frame_conversion_equivalence|cycle\.import_rejects)$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[aero_import.cpp](../adapters/aero/aero_import.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER03 基线参数
- 领域：适配器
- 状态：已实现
- 职责：读取带来源的基线参数。桌面以字节解析并显示来源统计，未据此认定车辆已标定。
- 文件：[baseline_params.cpp](../adapters/params/baseline_params.cpp)；[baseline_params.hpp](../adapters/params/baseline_params.hpp)
- 入口：[baseline_params.cpp](../adapters/params/baseline_params.cpp) 中的 `loadBaselineParams`、`parseBaselineParams` 分别负责有界读取和从字节解析。
- 测试：[params_tests.cpp](../tests/params_tests.cpp)；`params.baseline_files_valid`。
- 执行：`ctest --test-dir build -R "^params\.baseline_files_valid$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[baseline_params.cpp](../adapters/params/baseline_params.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER04 Chrono 独立工程
- 领域：适配器
- 状态：独立原型
- 职责：独立后端原型；SDK-free 契约与真实 Chrono 运行分开，不属于默认主应用。
- 文件：[vehicle_backend.hpp](../adapters/chrono/vehicle_backend.hpp)；[vehicle_backend.cpp](../adapters/chrono/vehicle_backend.cpp)
- 入口：[vehicle_backend.hpp](../adapters/chrono/vehicle_backend.hpp) 中的 `ChronoVehicleBackend` 初始化独立车辆后端并处理步进、取消和复位。
- 测试：[contract_tests.cpp](../adapters/chrono/tests/contract_tests.cpp)；`chrono.contract.derivative`。
- 执行：`cmake -S adapters/chrono -B build-chrono-contract -G Ninja -DCMAKE_BUILD_TYPE=Release -DCHRONO_ADAPTER_CONTRACT_ONLY=ON -DBUILD_TESTING=ON`，再执行 `cmake --build build-chrono-contract` 和 `ctest --test-dir build-chrono-contract -L sdk_free_fixture --no-tests=error --output-on-failure`。
- 前提：独立目录，C++20 和 CMake 3.25 以上。此命令只运行合成契约。真实 Chrono 10.0.0 另需隔离的 MSVC 环境，见 [README.md](../adapters/chrono/README.md)。
- 依据：[vehicle_backend.hpp](../adapters/chrono/vehicle_backend.hpp) 定义；[CMakeLists.txt](../adapters/chrono/CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER05 Qt CFD 作业客户端
- 领域：适配器
- 状态：已实现
- 职责：Qt 展示线程读取作业状态并调用外部 Python 工具；非实时 CFD 双向耦合。
- 文件：[cfd_job_client.hpp](../src/cfd_job_client.hpp)；[cfd_job_client.cpp](../src/cfd_job_client.cpp)
- 入口：[cfd_job_client.hpp](../src/cfd_job_client.hpp) 中的 `CfdJobClient` 提交请求。只用经身份复查的 replyReady 更新当前运行。
- 测试：[cfd_job_client_tests.cpp](../tests/cfd_job_client_tests.cpp)；`cfd.qt_client`。
- 执行：`ctest --test-dir build -R "^cfd\.qt_client$" --no-tests=error --output-on-failure`。
- 前提：启用 `BUILD_TESTING=ON`、`VEHICLE_DESKTOP=ON` 并设置 `VEHICLE_CFD_TEST_PYTHON` 为已存在的 Python 解释器绝对路径才会注册。使用 Qt 6.8.3。检查范围为作业客户端和真实 CLI。
- 依据：[cfd_job_client.hpp](../src/cfd_job_client.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER06 原型定义与会话 JSON
- 领域：适配器
- 状态：已实现
- 职责：`vehicle_prototype_import` 导入定义。`vehicle_prototype_session_config` 负责文件限额、相对路径、哈希和字段检查，将机械、动力、电气、热配置转换为 APP06 所用类型。嵌入式重算只解析给定字节。
- 文件：[prototype_import.cpp](../adapters/prototype/prototype_import.cpp)、[prototype_session_config.hpp](../adapters/prototype/prototype_session_config.hpp)、[prototype_session_config.cpp](../adapters/prototype/prototype_session_config.cpp)、[prototype_session_detail.hpp](../adapters/prototype/prototype_session_detail.hpp)、[prototype_session_mechanical.cpp](../adapters/prototype/prototype_session_mechanical.cpp)、[prototype_session_energy.cpp](../adapters/prototype/prototype_session_energy.cpp)
- 入口：[prototype_import.cpp](../adapters/prototype/prototype_import.cpp) 中的 `importDefinition`。[prototype_session_config.cpp](../adapters/prototype/prototype_session_config.cpp) 中的 `loadSessionConfig`、`parseSessionConfig`。[prototype_session_mechanical.cpp](../adapters/prototype/prototype_session_mechanical.cpp) 中的 `mechanicalSession`。[prototype_session_energy.cpp](../adapters/prototype/prototype_session_energy.cpp) 中的 `powertrainPorts`、`attachJoint`。
- 测试：[prototype_import_tests.cpp](../tests/prototype_import_tests.cpp)、[prototype_session_config_tests.cpp](../tests/prototype_session_config_tests.cpp)，对应 `prototype_import.roundtrip`、`prototype_session_config.loaded_mechanical`、`prototype_session_config.embedded_joint`、`prototype_session_config.reject_frozen`。
- 执行：`ctest --test-dir build -R "^(prototype_import\.roundtrip|prototype_session_config\.loaded_mechanical|prototype_session_config\.embedded_joint|prototype_session_config\.reject_frozen)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER07 边界共用的有界输入
- 领域：适配器
- 状态：已实现
- 职责：`vehicle_common` 预检常规文件和字节上限，再按实际读取字节检查总量及行长。Windows 扩展路径检查最终对象并拒绝设备、目录及重解析点。
- 文件：[io.hpp](../include/vehicle/common/io.hpp)、[io.cpp](../src/common/io.cpp)
- 入口：[io.cpp](../src/common/io.cpp) 中的 `readFileBounded`、`readBounded`。
- 测试：[common_tests.cpp](../tests/common_tests.cpp)、[workbench_worker_test.py](../tests/workbench_worker_test.py)，对应 `common.files`、`common.bounds`、`workbench.worker`。
- 执行：`ctest --test-dir build -R "^(common\.files|common\.bounds)$" --no-tests=error --output-on-failure`。另用 `ctest --test-dir build-optional -R "^workbench\.worker$" --no-tests=error --output-on-failure` 检查可选 Worker。
- 前提：默认检查 `common.files`、`common.bounds`。完整 Windows 长路径身份测试还需 APP09 所列可选构建和 Python。这里检查读取函数收到的实际路径。CLI 启动参数的限制见 APP01。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### ADAPTER08 二维平均流场与示踪
- 领域：适配器
- 状态：已实现
- 职责：`vehicle_mean_flow_import` 按来源哈希检查 DAT 原件，区分经过转换的 JSON 网格。流场采用源坐标系，X 顺流、Z 向上，速度为 m/s。只对指定切片内的有效单元插值，不能据此推断完整三维流场。
- 文件：[mean_flow_import.hpp](../adapters/flow/mean_flow_import.hpp)、[mean_flow_import.cpp](../adapters/flow/mean_flow_import.cpp)、[scene_fields.cpp](../src/scene_fields.cpp)
- 入口：[mean_flow_import.cpp](../adapters/flow/mean_flow_import.cpp) 中的 `loadMeanFlow`、`sample`、`trace` 分别负责文件读取、双线性插值和有步数限制的示踪。[scene_fields.cpp](../src/scene_fields.cpp) 中的 `VehicleScene::startMeanFlowImport` 调度后台导入。展示采样见 UI06。
- 测试：[mean_flow_tests.cpp](../tests/mean_flow_tests.cpp)，对应 `flow.mean_field`。
- 执行：`ctest --test-dir build -R "^(flow\.mean_field)$" --no-tests=error --output-on-failure`。
- 前提：`BUILD_TESTING=ON` 即可运行合成输入测试。实测原件另需核对来源与哈希。桌面展示见 UI06。
- 依据：[mean_flow_import.cpp](../adapters/flow/mean_flow_import.cpp) 的输入准入、掩码和有效域检查。测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

## 界面

### UI01 桌面编排与求解线程
- 领域：界面
- 状态：已实现
- 职责：窗口投递命令并读取快照。私有 C++ 会话在工作线程内推进实验，维护记录、审计和命令队列。动态会话自动推进时可读上一份已发布的帧，可排队暂停。退出时停止并等待工作线程。
- 文件：[desktop.cpp](../src/desktop.cpp)、[desktop_workbench.hpp](../src/desktop_workbench.hpp)、[desktop_simulation_session.hpp](../src/desktop_simulation_session.hpp)、[desktop_simulation_session.cpp](../src/desktop_simulation_session.cpp)
- 入口：[desktop.cpp](../src/desktop.cpp) 中的 `MainWindow` 装配窗口。[desktop_simulation_session.hpp](../src/desktop_simulation_session.hpp) 中的 `SimulationSession` 定义会话。[desktop_simulation_session.cpp](../src/desktop_simulation_session.cpp) 中的 `SimulationSession::command`、`SimulationSession::run`、`SimulationSession::tryPresentation` 负责命令投递、推进和非阻塞读取。
- 测试：[desktop_simulation_session_tests.cpp](../tests/desktop_simulation_session_tests.cpp) 覆盖 `desktop_session.legacy`、`desktop_session.extended`、`desktop_session.dynamic`、`desktop_session.faults`、`desktop_session.queue`、`desktop_session.in_flight`、`desktop_session.capacity`、`desktop_session.shutdown`、`desktop_session.invalid_reset`。[desktop_workbench_tests.cpp](../tests/desktop_workbench_tests.cpp) 检查 `desktop.workbench` 控件。`desktop.workbench_native` 另测原生窗口。
- 执行：`ctest --test-dir build -R "^desktop_session\." --no-tests=error --output-on-failure`。在单独的 Qt 构建中用 `ctest --test-dir build-qt -R "^desktop\.workbench$" --no-tests=error --output-on-failure` 检查控件。
- 前提：真实会话线程测试只需 `BUILD_TESTING=ON`。控件和原生窗口测试另需 Qt 6.8.3 和 `VEHICLE_DESKTOP=ON`，原生窗口用例在非 Windows 平台禁用。
- 依据：[CMakeLists.txt](../CMakeLists.txt) 区分纯 C++ 会话和窗口目标。[本轮记录](../specs/001-simplify-code-index/refactor-20261215.md) 说明停机复现和对照范围。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI02 车辆场景与压力表面
- 领域：界面
- 状态：已实现
- 职责：场景负责原创壳体、显示部件和局部压力绘制。导入及兼容性检查与 GL 资源管理分开。局部积分仅适用于输入表面。
- 文件：[vehicle_scene.hpp](../src/vehicle_scene.hpp)、[vehicle_scene.cpp](../src/vehicle_scene.cpp)、[scene_fields.cpp](../src/scene_fields.cpp)、[pressure_surface_import.cpp](../src/pressure_surface_import.cpp)
- 入口：[vehicle_scene.cpp](../src/vehicle_scene.cpp) 中的 `VehicleScene::paintGL`、`VehicleScene::drawPressure` 负责显示。[scene_fields.cpp](../src/scene_fields.cpp) 中的 `VehicleScene::importPressure`、`VehicleScene::checkPressureCompatibility` 管理压力数据。[pressure_surface_import.cpp](../src/pressure_surface_import.cpp) 中的 `importPressureSurface` 解析表面文件。
- 测试：[pressure_import_tests.cpp](../tests/pressure_import_tests.cpp)；`pressure.qt_import_transaction`。
- 执行：`ctest --test-dir build -R "^pressure\.qt_import_transaction$" --no-tests=error --output-on-failure`。
- 前提：Qt 6.8.3，`BUILD_TESTING=ON` 和 `VEHICLE_DESKTOP=ON`。此项检查压力数据导入事务。
- 依据：[vehicle_scene.hpp](../src/vehicle_scene.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI03 共享中性车身与离线导出
- 领域：界面
- 状态：已实现
- 职责：中性 master callback 供 Qt 与 geometry_export 共同采样；body_geometry 检查，显示壳体非封闭 CFD 边界或厂家 CAD。
- 文件：[neutral_body.hpp](../include/vehicle/neutral_body.hpp)；[geometry_export.cpp](../src/geometry_export.cpp)
- 入口：[neutral_body.hpp](../include/vehicle/neutral_body.hpp) 中的 `visitNeutralBodyPatches` 用回调向渲染和导出代码提供同一套车身曲面。
- 测试：[body_geometry_tests.cpp](../tests/body_geometry_tests.cpp)；`scene.body_master_patches`。
- 执行：`ctest --test-dir build -R "^scene\.body_master_patches$" --no-tests=error --output-on-failure`。
- 前提：共享头/geometry_export/body_geometry 可 headless；Qt 路径需桌面，安装链见 TEST02。
- 依据：[neutral_body.hpp](../include/vehicle/neutral_body.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI04 模型工作室与显示部件
- 领域：界面
- 状态：已实现
- 职责：独立展示工作室、内饰和部件变换；不影响动力学质量、接触或热状态。
- 文件：[model_studio.cpp](../src/model_studio.cpp)；[display_parts.hpp](../include/vehicle/display_parts.hpp)
- 入口：[model_studio.cpp](../src/model_studio.cpp) 中的 `createModelStudio` 创建独立的模型工作室控件。
- 测试：[studio_model_tests.cpp](../tests/studio_model_tests.cpp)；`scene.studio_model`（纯数学几何）；Qt 工作室另由 `desktop.model_studio` 条件注册于 [CMakeLists.txt](../CMakeLists.txt)，本轮未运行。
- 执行：`ctest --test-dir build -R "^scene\.studio_model$" --no-tests=error --output-on-failure`。
- 前提：几何测试只需 `BUILD_TESTING=ON`。原生工作室测试另需 Windows、Qt 6.8.3 和 `VEHICLE_DESKTOP=ON`。
- 依据：[model_studio.cpp](../src/model_studio.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI05 Quick 卡片桥
- 领域：界面
- 状态：已实现
- 职责：Widgets/Quick 同窗口桥接与错误回退；GUI 线程与生命周期契约保留。
- 文件：[card_panel_bridge.hpp](../src/card_panel_bridge.hpp)；[card_panel_host.cpp](../src/card_panel_host.cpp)；[CardPanel.qml](../qml/CardPanel.qml)；[desktop.cpp](../src/desktop.cpp)
- 入口：[card_panel_bridge.hpp](../src/card_panel_bridge.hpp) 中的 `CardPanelBridge` 接收卡片命令，向 QML 提供界面状态和速度历史。
- 测试：[card_panel_bridge_tests.cpp](../tests/card_panel_bridge_tests.cpp)；`desktop.card_bridge`。
- 执行：`ctest --test-dir build -R "^desktop\.card_bridge$" --no-tests=error --output-on-failure`。
- 前提：Qt 6.8.3 的 Widgets、Quick 和 Test，启用 `BUILD_TESTING=ON` 与 `VEHICLE_DESKTOP=ON`。
- 依据：[card_panel_bridge.hpp](../src/card_panel_bridge.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI06 气流烟迹
- 领域：界面
- 状态：已实现
- 职责：风洞示意模式按喷口和障碍物生成、缓存烟迹。实测模式单独展示 ADAPTER08 的二维切片。两者均不提供车身六分量气动力。
- 文件：[smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp)、[tunnel_presentation.hpp](../include/vehicle/tunnel_presentation.hpp)、[vehicle_scene.cpp](../src/vehicle_scene.cpp)、[scene_fields.cpp](../src/scene_fields.cpp)、[scene_measured_slice.hpp](../src/scene_measured_slice.hpp)、[scene_measured_slice.cpp](../src/scene_measured_slice.cpp)
- 入口：[smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp) 中的 `generateSmoke`、`SmokeCache` 负责生成和复用烟迹。[scene_measured_slice.cpp](../src/scene_measured_slice.cpp) 中的 `prepareMeasuredSlice` 采样已校验的切片并准备示踪。[scene_fields.cpp](../src/scene_fields.cpp) 中的 `VehicleScene::playMeanFlow` 控制播放。[vehicle_scene.cpp](../src/vehicle_scene.cpp) 中的 `VehicleScene::drawSmoke`、`VehicleScene::drawMeasuredSlice` 绘制两种视图。
- 测试：[smoke_geometry_tests.cpp](../tests/smoke_geometry_tests.cpp)、[smoke_generation_tests.cpp](../tests/smoke_generation_tests.cpp)、[tunnel_presentation_tests.cpp](../tests/tunnel_presentation_tests.cpp)、[scene_measured_slice_tests.cpp](../tests/scene_measured_slice_tests.cpp)，对应 `scene.smoke_phase`、`scene.smoke_bounds`、`scene.smoke_geometry`、`scene.smoke_cache`、`scene.tunnel_presentation`、`scene.measured_slice`。
- 执行：`ctest --test-dir build -R "^scene\.(smoke_phase|smoke_bounds|smoke_geometry|smoke_cache|tunnel_presentation|measured_slice)$" --no-tests=error --output-on-failure`。
- 前提：所列生成、缓存和呈现逻辑测试均可关闭桌面运行。实际绘制另需 Qt 6.8.3 和 `VEHICLE_DESKTOP=ON`。
- 依据：[smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI07 原生 Studio 装配、几何、显示与导出
- 领域：界面
- 状态：已实现
- 职责：`vehicle_studio_assembly` 组织展示姿态，`vehicle_studio_geometry` 生成几何，`vehicle_studio_display` 构造、审计并序列化显示包，`vehicle_studio_display_export` 导出结果。显示数据不回写动力学。
- 文件：[studio_assembly.cpp](../src/studio_assembly.cpp)、[studio_geometry.cpp](../src/studio_geometry.cpp)、[studio_display.cpp](../src/studio_display.cpp)、[studio_display_audit.cpp](../src/studio_display_audit.cpp)、[studio_display_payload.cpp](../src/studio_display_payload.cpp)、[studio_display_internal.hpp](../src/studio_display_internal.hpp)、[studio_display_export.cpp](../src/studio_display_export.cpp)
- 入口：[studio_assembly.cpp](../src/studio_assembly.cpp) 中的 `makeStudioAssembly`。[studio_geometry.cpp](../src/studio_geometry.cpp) 中的 `makeStudioGeometry`、`auditStudioGeometry`。[studio_display.cpp](../src/studio_display.cpp) 中的 `makeStudioDisplay`。[studio_display_audit.cpp](../src/studio_display_audit.cpp) 中的 `auditStudioHoodPackaging`、`auditStudioEngineFixedMaterial`。[studio_display_payload.cpp](../src/studio_display_payload.cpp) 中的 `validateStudioDisplay`、`studioDisplayPayload`。[studio_display_export.cpp](../src/studio_display_export.cpp) 中的 `main`。
- 测试：[studio_assembly_tests.cpp](../tests/studio_assembly_tests.cpp)、[studio_geometry_tests.cpp](../tests/studio_geometry_tests.cpp)、[studio_display_tests.cpp](../tests/studio_display_tests.cpp) 对应 `studio.assembly`、`studio.geometry`、`studio.display`。显示来源另按[独立清单](../tests/data/studio-display-inputs.txt)核对。
- 执行：`ctest --test-dir build -R "^(studio\.assembly|studio\.geometry|studio\.display)$" --no-tests=error --output-on-failure`。
- 前提：启用 `BUILD_TESTING=ON`。这些 CTest 覆盖原生生成层，导出程序需单独构建。Qt 工作室见 UI04。
- 依据：[CMakeLists.txt](../CMakeLists.txt) 定义编译单元和来源指纹。[交接记录](../specs/001-simplify-code-index/refactor-20261215.md) 说明派生摘要及对照边界。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI08 Three.js Studio 交互
- 领域：界面
- 状态：已实现
- 职责：原生导出服务提供显示包。前端校验后建立 Three.js 装配，管理动作、局部姿态和对象释放。已显示的角度取自装入视图的铰链和运动件。双车会话与遥测见 UI09。
- 文件：[studio-server.mjs](../workbench/studio-server.mjs)、[studio-service.mjs](../workbench/studio-service.mjs)、[studio-main.ts](../workbench/src/studio-main.ts)、[studio-session.ts](../workbench/src/studio-session.ts)、[studio-assemble.ts](../workbench/src/studio-assemble.ts)、[studio-view.ts](../workbench/src/studio-view.ts)
- 入口：[studio-server.mjs](../workbench/studio-server.mjs) 中的 `startStudioServer`。[studio-service.mjs](../workbench/studio-service.mjs) 中的 `createStudioService`。[studio-main.ts](../workbench/src/studio-main.ts) 中的 `act`、`pump`。[studio-session.ts](../workbench/src/studio-session.ts) 中的 `reduceSession`。[studio-assemble.ts](../workbench/src/studio-assemble.ts) 中的 `assembleStudio`、`disposeAssembly`。[studio-view.ts](../workbench/src/studio-view.ts) 中的 `StudioView`。
- 测试：[studio-session.test.ts](../workbench/tests/studio-session.test.ts) 检查会话。[studio-export.integration.ts](../workbench/tests/studio-export.integration.ts) 检查真实导出、来源、装配运动、取消和 HTTP 服务。[studio-browser.integration.mjs](../workbench/tests/studio-browser.integration.mjs) 含原生包与局部角度的浏览器断言。
- 执行：`node --test workbench/tests/studio-session.test.ts`。从仓库根目录另行执行 `node --test workbench/tests/studio-export.integration.ts`。
- 前提：[package.json](../workbench/package.json) 固定 Node 24.20.0 和 npm 10.9.2。集成套件需工作台依赖和已构建的前端，将 `WORKBENCH_STUDIO_EXPORT` 设为同一检出的原生导出器绝对路径。取消测试期间单独运行导出器。
- 依据：[studio-source.ts](../workbench/tests/studio-source.ts) 从独立清单重算实际检出字节的来源摘要。[run-tests.mjs](../workbench/tests/run-tests.mjs) 的通用套件不含这两份集成测试。浏览器脚本绑定 Linux Chrome，本轮用 Vessel 单独核对交互，未跑该脚本。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### UI09 Three.js 双车工作台与 Qt 对照
- 领域：界面
- 状态：已实现
- 职责：原生持久会话展示 A/B 遥测和回放。历史 TypeScript 演示单独运行，含教学风洞。界面按 Qt 来源定位动作和解释项，显示状态不代表科学验收。
- 文件：[main.ts](../workbench/src/main.ts)、[renderer.ts](../workbench/src/renderer.ts)、[telemetry.ts](../workbench/src/ui/telemetry.ts)、[physics-panel.ts](../workbench/src/ui/physics-panel.ts)、[qt-parity-v1.json](../workbench/contracts/qt-parity-v1.json)
- 入口：[main.ts](../workbench/src/main.ts) 中的 `nativeMain`、`legacyMain` 分开处理两种客户端。[renderer.ts](../workbench/src/renderer.ts) 中的 `VehicleScene` 负责三维视图。[telemetry.ts](../workbench/src/ui/telemetry.ts) 中的 `renderTelemetry` 展示读数。[physics-panel.ts](../workbench/src/ui/physics-panel.ts) 中的 `observeQtRow`、`renderPhysicsPanel` 绑定解释项。
- 测试：[parity-contract.test.ts](../workbench/tests/parity-contract.test.ts)、[telemetry.test.ts](../workbench/tests/telemetry.test.ts)、[worker.test.ts](../workbench/tests/worker.test.ts)。
- 执行：`node --test workbench/tests/parity-contract.test.ts workbench/tests/telemetry.test.ts`。在工作台目录执行 `npm run check` 可另查构建、通用测试和 Python 复算。
- 前提：版本见 UI08。来源检查需要同一仓库中的 Qt、QML、适配器和工作台源码，不启动 Qt。Python 复算按环境文档配置 `WORKBENCH_PYTHON`。原生 Worker 见 APP09。
- 依据：[package.json](../workbench/package.json)、[运行清单](../workbench/tests/run-tests.mjs)、[Python 对照入口](../workbench/tests/check-reference.mjs)。浏览器和原生授权用例的运行前提另计。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

## 数据处理

### DATA01 设计研究 CLI
- 领域：数据处理
- 状态：已实现
- 职责：main 编排研究命令；plan_document 保持冻结摘要，load_definition 解析定义；私有 _pretty_json 只集中九处文本格式，预算/异常/业务编排仍在调用方。
- 文件：[cli.py](../tools/design_study/cli.py)；[definition.py](../tools/design_study/definition.py)
- 入口：[cli.py](../tools/design_study/cli.py) 中的 `main`、`plan_document`、`_pretty_json` 分别负责命令、计划和纯格式。
- 测试：[test_definition.py](../tests/design_study/test_definition.py)、[test_cli_output.py](../tests/design_study/test_cli_output.py)；`tests.design_study.test_cli_output.CliOutputTests` 验证精确文本/预算/状态。
- 执行：`python -B -m unittest tests.design_study.test_cli_output -v`；完整集成 `python -B -m unittest discover -s tests/design_study -v`。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[cli.py](../tools/design_study/cli.py) 定义；[test_definition.py](../tests/design_study/test_definition.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA02 研究执行与报告归档
- 领域：数据处理
- 状态：已实现
- 职责：受预算保护的研究调用；报告与 bundle 保留路径、哈希、权利及大小检查。
- 文件：[execution.py](../tools/design_study/execution.py)；[report.py](../tools/design_study/report.py)
- 入口：[execution.py](../tools/design_study/execution.py) 中的 `run_study` 按预算执行研究并处理超时、取消和输出保护。
- 测试：[test_execution.py](../tests/design_study/test_execution.py)；`unittest discover: tests/design_study/test_execution.py`。
- 执行：`python -B -m unittest discover -s tests/design_study -p test_execution.py -v`。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[execution.py](../tools/design_study/execution.py) 定义；[test_execution.py](../tests/design_study/test_execution.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA03 CFD 作业与质量门
- 领域：数据处理
- 状态：独立原型
- 职责：资源/身份/预算生命周期；configured_action start 仍可 blocked，不把调度外壳写成求解成功。
- 文件：[job.py](../tools/cfd/job.py)；[quality.py](../tools/cfd/quality.py)
- 入口：[job.py](../tools/cfd/job.py) 中的 `execute` 读取指定作业的状态和协议版本并分派允许的操作。
- 测试：[test_job.py](../tools/cfd/tests/test_job.py)；`unittest discover: tools/cfd/tests/test_job.py`。
- 执行：`python -B -m unittest discover -s tools/cfd/tests -p test_job.py -v`。
- 前提：项目 Python 3.12.6，`CFD_TEST_EVIDENCE` 可指定独立的夹具目录。软件测试只运行本地夹具。
- 依据：[job.py](../tools/cfd/job.py) 定义；[test_job.py](../tools/cfd/tests/test_job.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA04 CFD 气动映射构建
- 领域：数据处理
- 状态：独立原型
- 职责：验证工况/质量证据与权利后组装离线映射；真实求解需授权、工具链及独立验证。
- 文件：[build_aeromap.py](../tools/cfd/build_aeromap.py)；[quality.py](../tools/cfd/quality.py)
- 入口：[build_aeromap.py](../tools/cfd/build_aeromap.py) 中的 `build` 检查坐标轴、离地高度定义及工况资料并输出映射文件。
- 测试：[test_build_aeromap.py](../tools/cfd/tests/test_build_aeromap.py)；`unittest discover: tools/cfd/tests/test_build_aeromap.py`。
- 执行：`python -B -m unittest discover -s tools/cfd/tests -p test_build_aeromap.py -v`。
- 前提：项目 Python 3.12.6，`CFD_TEST_EVIDENCE` 可指定独立的夹具目录。软件测试只运行本地夹具。
- 依据：[build_aeromap.py](../tools/cfd/build_aeromap.py) 定义；[test_build_aeromap.py](../tools/cfd/tests/test_build_aeromap.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA05 可选 MCP 实验工具
- 领域：数据处理
- 状态：独立原型
- 职责：独立本地实验/编排服务和宿主隔离检查；非默认 C++ 路径，不自动发起模型或科学结论。
- 文件：[service.py](../tools/mcp_lab/service.py)；[host_list.py](../tools/mcp_lab/host_list.py)
- 入口：[service.py](../tools/mcp_lab/service.py) 中的 `Backend` 管理实验服务的生命周期。[host_list.py](../tools/mcp_lab/host_list.py) 中的 `evaluate_listing`、`require_isolated` 检查宿主枚举结果和隔离条件。
- 测试：[test_host_list_user_level.py](../tests/mcp_lab/test_host_list_user_level.py)；`unittest discover: tests/mcp_lab/test_host_list_user_level.py`。
- 执行：`python -B -m unittest discover -s tests/mcp_lab -p test_host_list_user_level.py -v`。
- 前提：按 [README.md](../tools/mcp_lab/README.md) 在独立 Windows x64 Python 3.12.6 环境安装 [requirements-win-cp312.lock](../tools/mcp_lab/requirements-win-cp312.lock)。使用该环境的解释器。此离线夹具依赖 pywin32，未启动服务或调用模型。
- 依据：[service.py](../tools/mcp_lab/service.py) 定义；[test_host_list_user_level.py](../tests/mcp_lab/test_host_list_user_level.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA06 车体几何包与绑定
- 领域：数据处理
- 状态：已实现
- 职责：从原生共享外形导出带来源指纹的几何包，检查 CFD 数据与包的身份；身份匹配仍返回 mapEligible=false/solverReady=false，不是科学验收。
- 文件：[package.py](../tools/body_geometry/package.py)；[geometry_export.cpp](../src/geometry_export.cpp)；[export_scene_preview.py](../tools/export_scene_preview.py)
- 入口：[package.py](../tools/body_geometry/package.py) 中的 `export`、`check_binding`、`main` 分别负责打包、核对绑定和分派命令。[geometry_export.cpp](../src/geometry_export.cpp) 中的 `main` 分派原生导出。[export_scene_preview.py](../tools/export_scene_preview.py) 中的 `export` 生成场景预览。
- 测试：[test_package.py](../tools/body_geometry/test_package.py) 的 `SurfaceTests`；[body_geometry_tests.cpp](../tests/body_geometry_tests.cpp) 注册 `scene.body_master_patches`；同目录其他 test_*.py 是单独发现范围。
- 执行：`python -B -m unittest discover -s tools/body_geometry -p test_package.py -v`；`ctest --test-dir build -R "^scene\.body_master_patches$" --no-tests=error --output-on-failure`。
- 前提：包测试用 Python 3.12.6 和合成输入。车身曲面测试需 `BUILD_TESTING=ON`。真实几何导出需另构建 `vehicle_geometry_export`。
- 依据：[package.py](../tools/body_geometry/package.py) 定义及 [test_package.py](../tools/body_geometry/test_package.py) 独立几何 oracle；[CMakeLists.txt](../CMakeLists.txt) 导出/测试注册。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA07 Workbench 配置与原生记录核查
- 领域：数据处理
- 状态：已实现
- 职责：Python 服务编排可信配置、原生 Worker 和记录验证。独立解析样本并报告残差，保留证据缺失和不支持的情形。
- 文件：[__main__.py](../tools/workbench_service/__main__.py)、[application.py](../tools/workbench_service/application.py)、[configurations.py](../tools/workbench_service/configurations.py)、[verification.py](../tools/workbench_service/verification.py)
- 入口：[__main__.py](../tools/workbench_service/__main__.py) 中的 `main`。[application.py](../tools/workbench_service/application.py) 中的 `Application`。[configurations.py](../tools/workbench_service/configurations.py) 中的 `Configurations`。[verification.py](../tools/workbench_service/verification.py) 中的 `verify`。
- 测试：[test_verification.py](../tests/workbench_service/test_verification.py)。
- 执行：`python -B -m unittest tests.workbench_service.test_verification`。
- 前提：Python 3.12.6。所列单测使用分析夹具，不要求启动服务或构建原生 Worker。
- 依据：[验证用例](../tests/workbench_service/test_verification.py) 中的合成输入只用于软件测试。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### DATA08 代理准入与实测留出核查
- 领域：数据处理
- 状态：已实现
- 职责：`vehicle_prototype_surrogate_admission` 检查代理准入依据，`vehicle_prototype_validation_gate` 区分实测留出不足、证据不合格与偏差超限。用例不能替代外部实测。
- 文件：[prototype_surrogate_admission.hpp](../include/vehicle/prototype_surrogate_admission.hpp)、[prototype_surrogate_admission.cpp](../src/prototype_surrogate_admission.cpp)、[prototype_validation_gate.hpp](../include/vehicle/prototype_validation_gate.hpp)、[prototype_validation_gate.cpp](../src/prototype_validation_gate.cpp)
- 入口：[prototype_surrogate_admission.cpp](../src/prototype_surrogate_admission.cpp) 中的 `surrogateAdmission`。[prototype_validation_gate.cpp](../src/prototype_validation_gate.cpp) 中的 `evaluateMeasuredHoldout`。
- 测试：[prototype_surrogate_admission_tests.cpp](../tests/prototype_surrogate_admission_tests.cpp)、[prototype_validation_gate_tests.cpp](../tests/prototype_validation_gate_tests.cpp)，对应 `prototype_surrogate.reject_unadmitted`、`prototype_validation.reject_fake_holdout`、`prototype_validation.retain_over_threshold`、`prototype_validation.missing_holdout_blocked`。
- 执行：`ctest --test-dir build -R "^(prototype_surrogate\.reject_unadmitted|prototype_validation\.reject_fake_holdout|prototype_validation\.retain_over_threshold|prototype_validation\.missing_holdout_blocked)$" --no-tests=error --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

## 测试

### TEST01 核心注册与 CTest 分组
- 领域：测试
- 状态：已实现
- 职责：`BUILD_TESTING` 控制原生测试。CTest 按 `fast` 和 `long` 分组，长测串行运行。`design_study.python` 和 `workbench.worker` 分别按开关注册。
- 文件：[simulation_tests.cpp](../tests/simulation_tests.cpp)、[CMakeLists.txt](../CMakeLists.txt)
- 入口：[simulation_tests.cpp](../tests/simulation_tests.cpp) 中的 `main`。
- 测试：[engineering_hardening_tests.cpp](../tests/engineering_hardening_tests.cpp)，对应 `hardening.integers`。
- 执行：`ctest --test-dir build -N` 枚举，`ctest --test-dir build -L fast --no-tests=error --output-on-failure` 与 `ctest --test-dir build -L long -j 1 --no-tests=error --output-on-failure` 分开执行。
- 前提：启用 `BUILD_TESTING=ON`。可选组分别要求 `VEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON` 或 `VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS=ON`，均要求 Python 3.12.6。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### TEST02 安装打包与共享几何链
- 领域：测试
- 状态：已实现
- 职责：几何工具维护导出来源指纹。打包测试检查已安装的 CLI、样例和回放，测试范围不含独立的几何导出程序与共享头。
- 文件：[geometry_export.cpp](../src/geometry_export.cpp)；[package_install_test.cmake](../tests/package_install_test.cmake)
- 入口：[geometry_export.cpp](../src/geometry_export.cpp) 中的 `main` 分派几何导出、身份查询与缓冲区审计。
- 测试：[package_install_test.cmake](../tests/package_install_test.cmake)；`package.install_layout`。
- 执行：`ctest --test-dir build -R "^package\.install_layout$" --no-tests=error --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[geometry_export.cpp](../src/geometry_export.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### TEST03 代码索引与机器读取契约
- 领域：测试
- 状态：已实现
- 职责：同一个只读解析器校验结构和本地链接，通过 `--json` 输出带版本号的条目及诊断。符号定义、实际导航和科学结论另行核对。
- 文件：[check_code_index.py](../tools/check_code_index.py)、[test_code_index.py](../tests/test_code_index.py)
- 入口：[check_code_index.py](../tools/check_code_index.py) 中的 `parse_index`、`check`、`main`。
- 测试：[test_code_index.py](../tests/test_code_index.py)。
- 执行：`python -B -m unittest discover -s tests -p test_code_index.py -v`。
- 前提：Python 3.12.6 标准库。测试在临时目录建立夹具，符号链接反例需要操作系统提供相应权限。
- 依据：[测试](../tests/test_code_index.py) 固定默认文本、JSON 字段和退出语义。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### TEST04 CLI 诊断和两版行为对比
- 领域：测试
- 状态：已实现
- 职责：`cli.native_arguments` 核对错误分支和优先级。共用输入生成器构造异常配置。两版对比检查退出码、标准流、文件清单、原始字节和跨版本重算。
- 文件：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake)、[prototype_session_cases.py](../tests/prototype_session_cases.py)、[prototype_session_equivalence.py](../tests/prototype_session_equivalence.py)
- 入口：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake) 中的 `reject`。[prototype_session_cases.py](../tests/prototype_session_cases.py) 中的 `write_case`。[prototype_session_equivalence.py](../tests/prototype_session_equivalence.py) 中的 `compare`。
- 测试：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake)、[prototype_cli_test.cmake](../tests/prototype_cli_test.cmake)、[prototype_session_equivalence.py](../tests/prototype_session_equivalence.py)，对应 `cli.native_arguments`、`prototype_cli.joint_empty_torque_time`。
- 执行：`ctest --test-dir build -R "^(cli\.native_arguments|prototype_cli\.joint_empty_torque_time)$" --no-tests=error --output-on-failure`。另用 `python -B tests/prototype_session_equivalence.py BASELINE_CLI CANDIDATE_CLI NEW_DIRECTORY` 比对。
- 前提：使用相同环境的两个 `vehicle_cli` 可执行文件和不存在的证据目录，替换下方三个参数。空扭矩时间数组单独测试，避免重放旧程序的越界访问。
- 依据：[CMakeLists.txt](../CMakeLists.txt) 注册单版检查，[两版对比](../tests/prototype_session_equivalence.py) 为显式命令。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92

### TEST05 历史长测输入核对
- 领域：测试
- 状态：已实现
- 职责：按平台读取 Git 标签绑定的长测记录。核对七个内嵌工况的代码输入，可选核对 12 份原始 CSV。不会启动求解器。
- 文件：[check_long_evidence.py](../tools/qa/check_long_evidence.py)
- 入口：[check_long_evidence.py](../tools/qa/check_long_evidence.py) 中的 `tagged_run` 核对标签和覆盖范围，`differences` 比较文件，`main` 处理参数与退出码。
- 测试：[test_long_evidence.py](../tests/test_long_evidence.py) 的 `unittest discover: test_long_evidence.py` 检查缺失证据、来源变更、换行和轨迹文件集合。
- 执行：`python -B -m unittest discover -s tests -p test_long_evidence.py -v`。查阅历史结果时执行 `python -B tools/qa/check_long_evidence.py --platform windows` 或选择 linux。
- 前提：Git 和 Python 3.12。历史查询需本地已有带说明的标签 `qa-refactor-20261215`。当前运行环境和科学状态需要单独判断。
- 依据：[复用边界和命令](../specs/001-simplify-code-index/refactor-20261215.md) 区分输入匹配、已有轨迹的原件核对和新执行。
- 核对版本：fa5a12804850efae03233d6624cc5d642a2c9d92
