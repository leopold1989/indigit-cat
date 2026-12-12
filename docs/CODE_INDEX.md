# 代码索引

<a id="top"></a>

按问题定位代码。原型配置从 ADAPTER06 进入，APP07 分派命令，APP06 推进会话，CORE10 至 CORE12 处理模型和研究。原生 Workbench 见 APP09，Studio 的 Qt、原生展示层和 Three.js 分别见 UI04、UI07、UI08。两版程序对比见 TEST04。

每条的“核对版本”指核对实现时的源码提交。首版基线为 `57de3ecedf66a86b331868b6159a65a25f015322`，详见 [首版核对记录](../specs/001-simplify-code-index/index-symbols.md) 和 [首版实施验证](../specs/001-simplify-code-index/validation.md)。本轮只更新所涉及的条目，见 [重构与回归记录](../specs/001-simplify-code-index/refactor-20261212.md)。

本页维护唯一一份导航数据。领域归属不改变依赖。C++20，内部 SI，右手 Z 向上，车体 X 向前、Y 向左。“已实现”表示源码已有对应行为。测试注册、实际执行、实车标定和独立留出验证分别记录。

[架构](ARCHITECTURE.md)、[环境](ENVIRONMENT.md)、[科学状态](PHYSICS_AERO_STATUS.md)、[验收](ACCEPTANCE_CONDITIONS.md) 各自维护对应结论。Chrono 独立工程与 SDK-free 契约分开。完整 VTK 主视图和实时 CFD 平台仍属计划项。

格式为六个固定 H2、稳定前缀数字 ID 的 H3、十个固定单行字段。只支持内联链接（空格目标用尖括号）、UTF-8 百分号路径及显式 ASCII 锚点。不支持引用式链接、图片、表格、嵌套目标和 fenced code。缺失写“缺失：具体原因”。外链只报告不访问。

从仓库根目录执行 `python -B tools/check_code_index.py --index docs/CODE_INDEX.md`。加 `--json` 即可在标准输出读取同一份解析结果。Python 3.12.6 标准库即可运行。索引路径相对调用目录，链接相对本文。工具只读，不执行文中的命令，不验证源码语义。

版本字段 `schemaVersion` 为整数 1。`entries` 按文档顺序列出 `id`、`title`、`domain`、`fields` 和 `paths`。十个中文原字段的缺项为 `null`。`paths.files`、`paths.entryPoints` 和 `paths.tests` 分别保存文件、入口和测试的仓内正斜杠路径及锚点。`counts` 汇总条目、各领域覆盖、错误及外链数。`errors` 与 `externalTargets` 保留诊断和外链。

退出 0 表示结构和本地引用通过。内容错误退出 1，JSON 模式仍有可解析的诊断。参数、读取或编码错误退出 2，诊断写入标准错误。按环境文档配置 `build` 后再运行各条目中的命令。Qt、Chrono 及可选 Python 测试有额外注册条件。

## 仿真核心

### CORE01 纵向 legacy
- 领域：仿真核心
- 状态：已实现
- 职责：隐式中点纵向状态、停车与能量；默认 CLI legacy，参数 assumed，未车辆标定。
- 文件：[simulation.hpp](../include/vehicle/simulation.hpp)；[simulation.cpp](../src/simulation.cpp)
- 入口：`Experiment` 位于 [simulation.hpp](../include/vehicle/simulation.hpp)，用于上述职责。
- 测试：[simulation_tests.cpp](../tests/simulation_tests.cpp)；`physics.constant_acceleration`。
- 执行：`ctest --test-dir build -R "^physics\.constant_acceleration$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[simulation.hpp](../include/vehicle/simulation.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE02 扩展动力与热状态
- 领域：仿真核心
- 状态：已实现
- 职责：DP54 扩展轴滑移、热和换挡演示；固定前后扭矩分配并非真实控制器。
- 文件：[extended.hpp](../include/vehicle/extended.hpp)；[extended.cpp](../src/extended.cpp)
- 入口：`ExtendedExperiment` 位于 [extended.hpp](../include/vehicle/extended.hpp)，用于上述职责。
- 测试：[extended_tests.cpp](../tests/extended_tests.cpp)；`extended.energy`。
- 执行：`ctest --test-dir build -R "^extended\.energy$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[extended.hpp](../include/vehicle/extended.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE03 平面侧向
- 领域：仿真核心
- 状态：已实现
- 职责：线性自行车 RK4；速度/侧偏有效域有限，不能宣称全工况。
- 文件：[lateral.cpp](../src/lateral.cpp)；[lateral.hpp](../include/vehicle/lateral.hpp)
- 入口：`advance` 位于 [lateral.cpp](../src/lateral.cpp)，用于上述职责。
- 测试：[lateral_tests.cpp](../tests/lateral_tests.cpp)；`lateral.steady_gain_understeer`。
- 执行：`ctest --test-dir build -R "^lateral\.steady_gain_understeer$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[lateral.cpp](../src/lateral.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE04 轮胎和轮地接触
- 领域：仿真核心
- 状态：已实现
- 职责：Magic Formula 纯/联合滑移和轮地适配；来源与有效域受检，缺实车标定。
- 文件：[tire.cpp](../src/tire.cpp)；[wheel_contact.cpp](../src/wheel_contact.cpp)
- 入口：`evaluate` 位于 [tire.cpp](../src/tire.cpp)，用于上述职责。
- 测试：[tire_tests.cpp](../tests/tire_tests.cpp)；`tire.analytic`。
- 执行：`ctest --test-dir build -R "^tire\.analytic$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[tire.cpp](../src/tire.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE05 部件车辆与平面动力学
- 领域：仿真核心
- 状态：独立原型
- 职责：ComponentVehicle 定义来源/质量几何，FourWheelPlanar 拥有平面求解状态；未接入全部产品模式。
- 文件：[component_dynamics.hpp](../include/vehicle/component_dynamics.hpp)；[component_vehicle.cpp](../src/component_vehicle.cpp)
- 入口：`FourWheelPlanar` 位于 [component_dynamics.hpp](../include/vehicle/component_dynamics.hpp)，用于上述职责。
- 测试：[component_dynamics_tests.cpp](../tests/component_dynamics_tests.cpp)；`component_dynamics.straight_oracle`。
- 执行：`ctest --test-dir build -R "^component_dynamics\.straight_oracle$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[component_dynamics.hpp](../include/vehicle/component_dynamics.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE06 七垂向悬架
- 领域：仿真核心
- 状态：独立原型
- 职责：导向车轮和七垂向原型；载荷单所有者、事件及拒绝步不提交。
- 文件：[component_suspension.hpp](../include/vehicle/component_suspension.hpp)；[component_suspension.cpp](../src/component_suspension.cpp)
- 入口：`SevenVerticalVehicle` 位于 [component_suspension.hpp](../include/vehicle/component_suspension.hpp)，用于上述职责。
- 测试：[component_suspension_tests.cpp](../tests/component_suspension_tests.cpp)；`suspension.static_load_oracle`。
- 执行：`ctest --test-dir build -R "^suspension\.static_load_oracle$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[component_suspension.hpp](../include/vehicle/component_suspension.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE07 燃油与固定后驱
- 领域：仿真核心
- 状态：已实现
- 职责：燃油模型/接受区间账本，固定 RWD 端口和油耗可用性；化学能闭合及车辆验证缺失。
- 文件：[fuel.hpp](../include/vehicle/fuel.hpp)；[rwd.cpp](../src/rwd.cpp)
- 入口：`FuelLedger` 位于 [fuel.hpp](../include/vehicle/fuel.hpp)，用于上述职责。
- 测试：[fuel_tests.cpp](../tests/fuel_tests.cpp)；`fuel.hand_oracle`。
- 执行：`ctest --test-dir build -R "^fuel\.hand_oracle$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[fuel.hpp](../include/vehicle/fuel.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE08 动态燃油状态
- 领域：仿真核心
- 状态：已实现
- 职责：动态燃油 DP54 与 schema1/schema2 独立身份；直接率与合成 BSFC 不混用。
- 文件：[dynamic_fuel.cpp](../src/dynamic_fuel.cpp)；[dynamic_fuel.hpp](../include/vehicle/dynamic_fuel.hpp)
- 入口：`validateDynamicFuel` 位于 [dynamic_fuel.cpp](../src/dynamic_fuel.cpp)，用于上述职责。
- 测试：[dynamic_fuel_tests.cpp](../tests/dynamic_fuel_tests.cpp)；`dynamic_fuel.initial_oracle`。
- 执行：`ctest --test-dir build -R "^dynamic_fuel\.initial_oracle$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[dynamic_fuel.cpp](../src/dynamic_fuel.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE09 气动映射与行驶循环
- 领域：仿真核心
- 状态：已实现
- 职责：规定速度循环牵引能量；气动查表属于有界降阶模型，不在物理步内运行 CFD。
- 文件：[cycle.cpp](../src/cycle.cpp)；[aero.cpp](../src/aero.cpp)
- 入口：`tractiveEnergy` 位于 [cycle.cpp](../src/cycle.cpp)，用于上述职责。
- 测试：[cycle_tests.cpp](../tests/cycle_tests.cpp)；`cycle.constant_speed_analytic`。
- 执行：`ctest --test-dir build -R "^cycle\.constant_speed_analytic$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[cycle.cpp](../src/cycle.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### CORE10 原型定义与装配
- 领域：仿真核心
- 状态：已实现
- 职责：`vehicle_core` 构造带来源与模型身份的原型定义，按装配层级核对部件、坐标变换和转子归属。
- 文件：[prototype_definition.hpp](../include/vehicle/prototype_definition.hpp)、[prototype_assembly.hpp](../include/vehicle/prototype_assembly.hpp)、[prototype_definition.cpp](../src/prototype_definition.cpp)、[prototype_assembly.cpp](../src/prototype_assembly.cpp)
- 入口：[prototype_definition.cpp](../src/prototype_definition.cpp) 中的 `PrototypeDefinition::PrototypeDefinition`。[prototype_assembly.cpp](../src/prototype_assembly.cpp) 中的 `PrototypeAssembly::PrototypeAssembly`、`PrototypeAssembly::validateRotorPartitions`。
- 测试：[prototype_assembly_tests.cpp](../tests/prototype_assembly_tests.cpp)，对应 `prototype_assembly.worked_values`、`prototype_assembly.rotor_partition`、`prototype_assembly.mount_transform_nested`。
- 执行：`ctest --test-dir build -R "^(prototype_assembly\.worked_values|prototype_assembly\.rotor_partition|prototype_assembly\.mount_transform_nested)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### CORE11 原型机械、动力、电池与热端口
- 领域：仿真核心
- 状态：已实现
- 职责：`vehicle_core` 复用悬架机械状态，计算动力贡献、电池可行电流、热变化率和气动力准入。联合阶段由 APP06 编排。
- 文件：[prototype_dynamics.hpp](../include/vehicle/prototype_dynamics.hpp)、[prototype_dynamics.cpp](../src/prototype_dynamics.cpp)、[prototype_stage_ports.cpp](../src/prototype_stage_ports.cpp)、[prototype_powertrain.cpp](../src/prototype_powertrain.cpp)、[prototype_electrical.cpp](../src/prototype_electrical.cpp)、[prototype_thermal.cpp](../src/prototype_thermal.cpp)、[prototype_aero.cpp](../src/prototype_aero.cpp)
- 入口：[prototype_dynamics.cpp](../src/prototype_dynamics.cpp) 中的 `PrototypeDynamics::PrototypeDynamics`。[prototype_powertrain.cpp](../src/prototype_powertrain.cpp) 中的 `PowertrainStagePort::evaluate`。[prototype_electrical.cpp](../src/prototype_electrical.cpp) 中的 `BatteryModel::solveCurrent`。[prototype_thermal.cpp](../src/prototype_thermal.cpp) 中的 `ThermalModel::evaluateRate`。[prototype_aero.cpp](../src/prototype_aero.cpp) 中的 `admitPrototypeAero`。
- 测试：[prototype_drive_tests.cpp](../tests/prototype_drive_tests.cpp)、[prototype_powertrain_tests.cpp](../tests/prototype_powertrain_tests.cpp)、[prototype_electrical_tests.cpp](../tests/prototype_electrical_tests.cpp)、[prototype_thermal_tests.cpp](../tests/prototype_thermal_tests.cpp)、[prototype_aero_tests.cpp](../tests/prototype_aero_tests.cpp)，对应 `prototype_drive.general_static`、`prototype_powertrain.shaft_balance`、`prototype_electrical.energy_cycle`、`prototype_thermal.continuous_limit`、`prototype_aero.wrench_transform`。
- 执行：`ctest --test-dir build -R "^(prototype_drive\.general_static|prototype_powertrain\.shaft_balance|prototype_electrical\.energy_cycle|prototype_thermal\.continuous_limit|prototype_aero\.wrench_transform)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### CORE12 原型设计空间与研究预算
- 领域：仿真核心
- 状态：已实现
- 职责：`vehicle_core` 展开设计变量，按执行预算、取消信号和检查点运行研究，分析不确定性并生成测量优先级。CLI 读写见 APP07。
- 文件：[prototype_design_space.cpp](../src/prototype_design_space.cpp)、[prototype_constraints.cpp](../src/prototype_constraints.cpp)、[prototype_study.cpp](../src/prototype_study.cpp)、[prototype_uncertainty.cpp](../src/prototype_uncertainty.cpp)、[prototype_measurement_plan.cpp](../src/prototype_measurement_plan.cpp)
- 入口：[prototype_design_space.cpp](../src/prototype_design_space.cpp) 中的 `PrototypeDesignSpace::expand`。[prototype_study.cpp](../src/prototype_study.cpp) 中的 `PrototypeStudy::run`。[prototype_uncertainty.cpp](../src/prototype_uncertainty.cpp) 中的 `analyzeUncertainty`。[prototype_measurement_plan.cpp](../src/prototype_measurement_plan.cpp) 中的 `planMeasurements`。
- 测试：[prototype_study_tests.cpp](../tests/prototype_study_tests.cpp)、[prototype_uncertainty_tests.cpp](../tests/prototype_uncertainty_tests.cpp)、[prototype_measurement_tests.cpp](../tests/prototype_measurement_tests.cpp)，对应 `prototype_study.budget_cancel_resume`、`prototype_uncertainty.correlated_sources`、`prototype_measurement.traceable_priority`。
- 执行：`ctest --test-dir build -R "^(prototype_study\.budget_cancel_resume|prototype_uncertainty\.correlated_sources|prototype_measurement\.traceable_priority)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

## 应用层

### APP01 原生命令行解析与调度
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_cli` 保留原生路径和参数分派顺序。配置类命令共享三项参数读取，研究与原型报告共享双路径读取。常规运行、循环、配对、回放各自处理输入和诊断。
- 文件：[headless.cpp](../src/headless.cpp)、[prototype_commands.hpp](../src/cli/prototype_commands.hpp)、[manifest.hpp](../include/vehicle/manifest.hpp)
- 入口：[headless.cpp](../src/headless.cpp) 中的 `wmain`、`main`、`run`、`runConfigured`、`runPrototypeFiles`、`runGeneral`、`replayRecording`。
- 测试：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake)、[manifest_tests.cpp](../tests/manifest_tests.cpp)，对应 `cli.native_arguments`、`cli.manifest_roundtrip`。
- 执行：`ctest --test-dir build -R "^(cli\.native_arguments|cli\.manifest_roundtrip)$" --output-on-failure`。
- 前提：构建 `vehicle_cli` 并启用 `BUILD_TESTING=ON`。Windows 使用 `wmain`，其他平台使用 `main`。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### APP02 记录与回放
- 领域：应用层
- 状态：已实现
- 职责：冻结配置/身份输出 CSV+manifest，重新求解回放比较；重现性不等于准确性。
- 文件：[manifest.cpp](../src/manifest.cpp)；[manifest.hpp](../include/vehicle/manifest.hpp)
- 入口：`runToCsv` 位于 [manifest.cpp](../src/manifest.cpp)，用于上述职责。
- 测试：[manifest_tests.cpp](../tests/manifest_tests.cpp)；`cli.replay_determinism`。
- 执行：`ctest --test-dir build -R "^cli\.replay_determinism$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[manifest.cpp](../src/manifest.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### APP03 动态运行与交互日志
- 领域：应用层
- 状态：已实现
- 职责：准备动态配置、不可变身份及单所有者交互会话；仅完整接受日志可导出。
- 文件：[dynamic_recording.cpp](../src/dynamic_recording.cpp)；[dynamic_application.cpp](../src/dynamic_application.cpp)
- 入口：`prepareDynamic` 位于 [dynamic_recording.cpp](../src/dynamic_recording.cpp)，用于上述职责。
- 测试：[dynamic_session_tests.cpp](../tests/dynamic_session_tests.cpp)；`dynamic_session.lifecycle`。
- 执行：`ctest --test-dir build -R "^dynamic_session\.lifecycle$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[dynamic_recording.cpp](../src/dynamic_recording.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### APP04 实验报告与共享路径
- 领域：应用层
- 状态：已实现
- 职责：校验记录写 HTML，不重新求解；报告仍有局部转换，C01 替换已撤回。Windows/MinGW 的目录外 CSV 符号链接拒绝存在 [已复现失败](../specs/001-simplify-code-index/blocked-c01.md)，未宣称保护完整。
- 文件：[experiment_report.cpp](../src/experiment_report.cpp)；[io.cpp](../src/common/io.cpp)
- 入口：`writeExperimentReport` 位于 [experiment_report.cpp](../src/experiment_report.cpp)，用于上述职责。
- 测试：[experiment_report_tests.cpp](../tests/experiment_report_tests.cpp)；`report.single`、`report.paths`、`report.output`；中文特征已补，MinGW 符号链接条件分支跳过须看日志。
- 执行：`ctest --test-dir build -R "^report\." --output-on-failure`；真实链接复现步骤见上述失败记录。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[experiment_report.cpp](../src/experiment_report.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### APP05 配对实验
- 领域：应用层
- 状态：已实现
- 职责：配对同步步进、不可变帧与 bundle 导出；非自动标定器。
- 文件：[paired_experiment.hpp](../include/vehicle/paired_experiment.hpp)；[paired_experiment.cpp](../src/paired_experiment.cpp)
- 入口：`PairedExperiment` 位于 [paired_experiment.hpp](../include/vehicle/paired_experiment.hpp)，用于上述职责。
- 测试：[paired_experiment_tests.cpp](../tests/paired_experiment_tests.cpp)；`paired.equality`。
- 执行：`ctest --test-dir build -R "^paired\.equality$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[paired_experiment.hpp](../include/vehicle/paired_experiment.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### APP06 原型会话、联合阶段与记录
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_recording` 从有类型的定义准备会话，计算机械、电气和热状态的联合阶段。只发布已完成会话的记录，拒步或取消保留上次接受状态。
- 文件：[prototype_application.hpp](../include/vehicle/prototype_application.hpp)、[prototype_application.cpp](../src/prototype_application.cpp)、[prototype_joint_internal.hpp](../src/prototype_joint_internal.hpp)、[prototype_joint_stage.cpp](../src/prototype_joint_stage.cpp)、[prototype_joint_integrator.cpp](../src/prototype_joint_integrator.cpp)、[prototype_recording.cpp](../src/prototype_recording.cpp)
- 入口：[prototype_application.cpp](../src/prototype_application.cpp) 中的 `preparePrototype`、`PrototypeInteractiveSession::step`。[prototype_joint_stage.cpp](../src/prototype_joint_stage.cpp) 中的 `evaluate`。[prototype_joint_integrator.cpp](../src/prototype_joint_integrator.cpp) 中的 `advance`。[prototype_recording.cpp](../src/prototype_recording.cpp) 中的 `exportPrototypeCompleted`。
- 测试：[prototype_session_tests.cpp](../tests/prototype_session_tests.cpp)、[prototype_joint_tests.cpp](../tests/prototype_joint_tests.cpp)，对应 `prototype_session.run_replay`、`prototype_session.joint_quadrature`、`prototype_session.joint_late_mechanical_rollback`、`prototype_recording.write_failure`。
- 执行：`ctest --test-dir build -R "^(prototype_session\.run_replay|prototype_session\.joint_quadrature|prototype_session\.joint_late_mechanical_rollback|prototype_recording\.write_failure)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### APP07 原型运行、重算、研究与报告
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_cli` 复用 ADAPTER06 配置语义和 APP06 会话。重算从记录内嵌定义恢复输入。研究逐案例记录结果，`vehicle_application` 负责报告及报告包。
- 文件：[prototype_commands.hpp](../src/cli/prototype_commands.hpp)、[prototype_run.cpp](../src/cli/prototype_run.cpp)、[prototype_study.cpp](../src/cli/prototype_study.cpp)、[prototype_report.cpp](../src/prototype_report.cpp)
- 入口：[prototype_run.cpp](../src/cli/prototype_run.cpp) 中的 `runPrototype`、`tryReplayPrototype`。[prototype_study.cpp](../src/cli/prototype_study.cpp) 中的 `runPrototypeStudy`。[prototype_report.cpp](../src/prototype_report.cpp) 中的 `writePrototypeReport`、`writePrototypeReportBundle`。
- 测试：[prototype_cli_test.cmake](../tests/prototype_cli_test.cmake)、[prototype_joint_cli_test.cmake](../tests/prototype_joint_cli_test.cmake)、[prototype_study_cli_test.cmake](../tests/prototype_study_cli_test.cmake)、[prototype_report_cli_test.cmake](../tests/prototype_report_cli_test.cmake)，对应 `prototype_cli.happy`、`prototype_cli.replay_dispatch`、`prototype_joint_cli.identity_oracle`、`prototype_study.matches_single_runs`、`prototype_report.cli_replay`。
- 执行：`ctest --test-dir build -R "^(prototype_cli\.happy|prototype_cli\.replay_dispatch|prototype_joint_cli\.identity_oracle|prototype_study\.matches_single_runs|prototype_report\.cli_replay)$" --output-on-failure`。
- 前提：构建 `vehicle_cli` 并启用 `BUILD_TESTING=ON`。脚本使用 `python3` 及仓库测试输入。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### APP08 原型教学实验
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_teaching` 读取课程、检查锁定字段并准备变体与会话配置。课程和配置读取复用同一组私有字段检查，教学比较沿用原型应用的运行和回放。
- 文件：[prototype_teaching.hpp](../include/vehicle/prototype_teaching.hpp)、[prototype_teaching.cpp](../src/prototype_teaching.cpp)、[prototype_teaching_internal.hpp](../src/prototype_teaching_internal.hpp)、[prototype_teaching_lesson.cpp](../src/prototype_teaching_lesson.cpp)、[prototype_teaching_config.cpp](../src/prototype_teaching_config.cpp)
- 入口：[prototype_teaching.cpp](../src/prototype_teaching.cpp) 中的 `readTeachingLesson`、`prepareTeachingVariant`。[prototype_teaching_lesson.cpp](../src/prototype_teaching_lesson.cpp) 中的 `readLesson`。[prototype_teaching_config.cpp](../src/prototype_teaching_config.cpp) 中的 `prepareVariant`。[prototype_teaching_internal.hpp](../src/prototype_teaching_internal.hpp) 中的 `require`、`field`、`text`。
- 测试：[prototype_teaching_tests.cpp](../tests/prototype_teaching_tests.cpp)，对应 `prototype_teaching.mass_position`、`prototype_teaching.drive_ratio`、`prototype_teaching.tire_grip`、`prototype_teaching.cooling_limited`。
- 执行：`ctest --test-dir build -R "^(prototype_teaching\.mass_position|prototype_teaching\.drive_ratio|prototype_teaching\.tire_grip|prototype_teaching\.cooling_limited)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### APP09 Workbench 原生会话与 Worker
- 领域：应用层
- 状态：已实现
- 职责：`vehicle_application` 管理准备、命令顺序、样本与日志。`vehicle_workbench_worker` 在进程边界处理标准输入输出和可信配置。服务端检查见 DATA07。
- 文件：[workbench_session.hpp](../include/vehicle/workbench_session.hpp)、[workbench_session.cpp](../src/workbench_session.cpp)、[workbench_worker.cpp](../src/workbench_worker.cpp)
- 入口：[workbench_session.cpp](../src/workbench_session.cpp) 中的 `WorkbenchSession::prepare`、`WorkbenchSession::command`。[workbench_worker.cpp](../src/workbench_worker.cpp) 中的 `main`。
- 测试：[workbench_session_tests.cpp](../tests/workbench_session_tests.cpp)、[workbench_worker_test.py](../tests/workbench_worker_test.py)，对应 `workbench.session`、`workbench.worker`。
- 执行：`ctest --test-dir build -R "^(workbench\.session|workbench\.worker)$" --output-on-failure`。
- 前提：默认注册 `workbench.session`。另在 `BUILD_TESTING=ON` 时配置 `VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS=ON` 和 Python 3.12.6，构建 Worker 与 CLI 后才可执行 `workbench.worker`。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

## 适配器

### ADAPTER01 动态配置与严格 JSON
- 领域：适配器
- 状态：已实现
- 职责：边界层解析 JSON、来源和单位；不向领域层引入存储格式。
- 文件：[dynamic_config.cpp](../adapters/dynamic/dynamic_config.cpp)；[strict_json.cpp](../adapters/dynamic/strict_json.cpp)
- 入口：`decodeConfig` 位于 [dynamic_config.cpp](../adapters/dynamic/dynamic_config.cpp)，用于上述职责。
- 测试：[dynamic_production_tests.cpp](../tests/dynamic_production_tests.cpp)；`dynamic_config.strict_json`。
- 执行：`ctest --test-dir build -R "^dynamic_config\.strict_json$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[dynamic_config.cpp](../adapters/dynamic/dynamic_config.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### ADAPTER02 气动和循环导入
- 领域：适配器
- 状态：已实现
- 职责：导入版本化映射并做坐标/单位转换；规定循环由 importCycle 导入。
- 文件：[aero_import.cpp](../adapters/aero/aero_import.cpp)；[cycle_import.cpp](../adapters/cycle/cycle_import.cpp)
- 入口：`importAeroMap` 位于 [aero_import.cpp](../adapters/aero/aero_import.cpp)，用于上述职责。
- 测试：[aero_tests.cpp](../tests/aero_tests.cpp)；`aero.frame_conversion_equivalence`。
- 执行：`ctest --test-dir build -R "^aero\.frame_conversion_equivalence$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[aero_import.cpp](../adapters/aero/aero_import.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### ADAPTER03 基线参数
- 领域：适配器
- 状态：已实现
- 职责：读取带来源的基线；未直接接入动力学，缺失不得默认为厂家值。
- 文件：[baseline_params.cpp](../adapters/params/baseline_params.cpp)；[baseline_params.hpp](../adapters/params/baseline_params.hpp)
- 入口：`loadBaselineParams` 位于 [baseline_params.cpp](../adapters/params/baseline_params.cpp)，用于上述职责。
- 测试：[params_tests.cpp](../tests/params_tests.cpp)；`params.baseline_files_valid`。
- 执行：`ctest --test-dir build -R "^params\.baseline_files_valid$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[baseline_params.cpp](../adapters/params/baseline_params.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### ADAPTER04 Chrono 独立工程
- 领域：适配器
- 状态：独立原型
- 职责：独立后端原型；SDK-free 契约与真实 Chrono 运行分开，不属于默认主应用。
- 文件：[vehicle_backend.hpp](../adapters/chrono/vehicle_backend.hpp)；[vehicle_backend.cpp](../adapters/chrono/vehicle_backend.cpp)
- 入口：`ChronoVehicleBackend` 位于 [vehicle_backend.hpp](../adapters/chrono/vehicle_backend.hpp)，用于上述职责。
- 测试：[contract_tests.cpp](../adapters/chrono/tests/contract_tests.cpp)；`chrono.contract.derivative`。
- 执行：`未提供：须先按 adapters/chrono/README.md 配置独立构建目录，再运行 chrono.contract.derivative，不能使用主工程 build。`。
- 前提：独立 adapters/chrono 工程；SDK-free 契约可单独构建；真实运行需匹配 MSVC、Chrono 10.0.0。
- 依据：[vehicle_backend.hpp](../adapters/chrono/vehicle_backend.hpp) 定义；[CMakeLists.txt](../adapters/chrono/CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### ADAPTER05 Qt CFD 作业客户端
- 领域：适配器
- 状态：已实现
- 职责：Qt 展示线程读取作业状态并调用外部 Python 工具；非实时 CFD 双向耦合。
- 文件：[cfd_job_client.hpp](../src/cfd_job_client.hpp)；[cfd_job_client.cpp](../src/cfd_job_client.cpp)
- 入口：`CfdJobClient` 位于 [cfd_job_client.hpp](../src/cfd_job_client.hpp)，用于上述职责。
- 测试：[cfd_job_client_tests.cpp](../tests/cfd_job_client_tests.cpp)；`cfd.qt_client`。
- 执行：`ctest --test-dir build -R "^cfd\.qt_client$" --output-on-failure`。
- 前提：Qt 6.8.3、MinGW 13.1.0、VEHICLE_DESKTOP=ON；纯几何测试可 headless。
- 依据：[cfd_job_client.hpp](../src/cfd_job_client.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### ADAPTER06 原型定义与会话 JSON
- 领域：适配器
- 状态：已实现
- 职责：`vehicle_prototype_import` 导入定义。`vehicle_prototype_session_config` 负责文件限额、相对路径、哈希和字段检查，将机械、动力、电气、热配置转换为 APP06 所用类型。嵌入式重算只解析给定字节。
- 文件：[prototype_import.cpp](../adapters/prototype/prototype_import.cpp)、[prototype_session_config.hpp](../adapters/prototype/prototype_session_config.hpp)、[prototype_session_config.cpp](../adapters/prototype/prototype_session_config.cpp)、[prototype_session_detail.hpp](../adapters/prototype/prototype_session_detail.hpp)、[prototype_session_mechanical.cpp](../adapters/prototype/prototype_session_mechanical.cpp)、[prototype_session_energy.cpp](../adapters/prototype/prototype_session_energy.cpp)
- 入口：[prototype_import.cpp](../adapters/prototype/prototype_import.cpp) 中的 `importDefinition`。[prototype_session_config.cpp](../adapters/prototype/prototype_session_config.cpp) 中的 `loadSessionConfig`、`parseSessionConfig`。[prototype_session_mechanical.cpp](../adapters/prototype/prototype_session_mechanical.cpp) 中的 `mechanicalSession`。[prototype_session_energy.cpp](../adapters/prototype/prototype_session_energy.cpp) 中的 `powertrainPorts`、`attachJoint`。
- 测试：[prototype_import_tests.cpp](../tests/prototype_import_tests.cpp)、[prototype_session_config_tests.cpp](../tests/prototype_session_config_tests.cpp)，对应 `prototype_import.roundtrip`、`prototype_session_config.loaded_mechanical`、`prototype_session_config.embedded_joint`、`prototype_session_config.reject_frozen`。
- 执行：`ctest --test-dir build -R "^(prototype_import\.roundtrip|prototype_session_config\.loaded_mechanical|prototype_session_config\.embedded_joint|prototype_session_config\.reject_frozen)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### ADAPTER07 边界共用的有界输入
- 领域：适配器
- 状态：已实现
- 职责：`vehicle_common` 预检常规文件和字节上限，再按实际读取字节检查总量及行长。Windows 扩展路径检查最终对象并拒绝设备、目录及重解析点。
- 文件：[io.hpp](../include/vehicle/common/io.hpp)、[io.cpp](../src/common/io.cpp)
- 入口：[io.cpp](../src/common/io.cpp) 中的 `readFileBounded`、`readBounded`。
- 测试：[common_tests.cpp](../tests/common_tests.cpp)、[workbench_worker_test.py](../tests/workbench_worker_test.py)，对应 `common.files`、`common.bounds`、`workbench.worker`。
- 执行：`ctest --test-dir build -R "^(common\.files|common\.bounds|workbench\.worker)$" --output-on-failure`。
- 前提：默认检查 `common.files`、`common.bounds`。完整 Windows 长路径身份测试还需 APP09 所列可选构建和 Python。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

## 界面

### UI01 桌面编排与求解线程
- 领域：界面
- 状态：已实现
- 职责：MainWindow 编排窗口，SimulationSession 拥有求解状态；UI 消费快照与命令。
- 文件：[desktop.cpp](../src/desktop.cpp)；[desktop_workbench.hpp](../src/desktop_workbench.hpp)
- 入口：`MainWindow` 位于 [desktop.cpp](../src/desktop.cpp)，用于上述职责。
- 测试：[desktop_workbench_tests.cpp](../tests/desktop_workbench_tests.cpp)；`desktop.workbench`（控件测试）；MainWindow 原生路径另由 `desktop.workbench_native` 条件注册于 [CMakeLists.txt](../CMakeLists.txt)，本轮未运行。
- 执行：`ctest --test-dir build -R "^desktop\.workbench$" --output-on-failure`。
- 前提：Qt 6.8.3、MinGW 13.1.0、VEHICLE_DESKTOP=ON；纯几何测试可 headless。
- 依据：[desktop.cpp](../src/desktop.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### UI02 车辆场景与压力表面
- 领域：界面
- 状态：已实现
- 职责：QOpenGLWidget 绘制原创壳体/显示部件/局部压力；局部积分不是全车 CFD。
- 文件：[vehicle_scene.hpp](../src/vehicle_scene.hpp)；[pressure_surface_import.cpp](../src/pressure_surface_import.cpp)
- 入口：`VehicleScene` 位于 [vehicle_scene.hpp](../src/vehicle_scene.hpp)，用于上述职责。
- 测试：[pressure_import_tests.cpp](../tests/pressure_import_tests.cpp)；`pressure.qt_import_transaction`。
- 执行：`ctest --test-dir build -R "^pressure\.qt_import_transaction$" --output-on-failure`。
- 前提：Qt 6.8.3、MinGW 13.1.0、VEHICLE_DESKTOP=ON；纯几何测试可 headless。
- 依据：[vehicle_scene.hpp](../src/vehicle_scene.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### UI03 共享中性车身与离线导出
- 领域：界面
- 状态：已实现
- 职责：中性 master callback 供 Qt 与 geometry_export 共同采样；body_geometry 检查，显示壳体非封闭 CFD 边界或厂家 CAD。
- 文件：[neutral_body.hpp](../include/vehicle/neutral_body.hpp)；[geometry_export.cpp](../src/geometry_export.cpp)
- 入口：`visitNeutralBodyPatches` 位于 [neutral_body.hpp](../include/vehicle/neutral_body.hpp)，用于上述职责。
- 测试：[body_geometry_tests.cpp](../tests/body_geometry_tests.cpp)；`scene.body_master_patches`。
- 执行：`ctest --test-dir build -R "^scene\.body_master_patches$" --output-on-failure`。
- 前提：共享头/geometry_export/body_geometry 可 headless；Qt 路径需桌面，安装链见 TEST02。
- 依据：[neutral_body.hpp](../include/vehicle/neutral_body.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### UI04 模型工作室与显示部件
- 领域：界面
- 状态：已实现
- 职责：独立展示工作室、内饰和部件变换；不影响动力学质量、接触或热状态。
- 文件：[model_studio.cpp](../src/model_studio.cpp)；[display_parts.hpp](../include/vehicle/display_parts.hpp)
- 入口：`createModelStudio` 位于 [model_studio.cpp](../src/model_studio.cpp)，用于上述职责。
- 测试：[studio_model_tests.cpp](../tests/studio_model_tests.cpp)；`scene.studio_model`（纯数学几何）；Qt 工作室另由 `desktop.model_studio` 条件注册于 [CMakeLists.txt](../CMakeLists.txt)，本轮未运行。
- 执行：`ctest --test-dir build -R "^scene\.studio_model$" --output-on-failure`。
- 前提：Qt 6.8.3、MinGW 13.1.0、VEHICLE_DESKTOP=ON；纯几何测试可 headless。
- 依据：[model_studio.cpp](../src/model_studio.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### UI05 Quick 卡片桥
- 领域：界面
- 状态：已实现
- 职责：Widgets/Quick 同窗口桥接与错误回退；GUI 线程与生命周期契约保留。
- 文件：[card_panel_bridge.hpp](../src/card_panel_bridge.hpp)；[card_panel_host.cpp](../src/card_panel_host.cpp)；[CardPanel.qml](../qml/CardPanel.qml)；[desktop.cpp](../src/desktop.cpp)
- 入口：`CardPanelBridge` 位于 [card_panel_bridge.hpp](../src/card_panel_bridge.hpp)，用于上述职责。
- 测试：[card_panel_bridge_tests.cpp](../tests/card_panel_bridge_tests.cpp)；`desktop.card_bridge`。
- 执行：`ctest --test-dir build -R "^desktop\.card_bridge$" --output-on-failure`。
- 前提：Qt 6.8.3、MinGW 13.1.0、VEHICLE_DESKTOP=ON；纯几何测试可 headless。
- 依据：[card_panel_bridge.hpp](../src/card_panel_bridge.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### UI06 气流烟迹
- 领域：界面
- 状态：已实现
- 职责：确定性显示烟迹、缓存/避障；示意流线，不是求解器速度场。
- 文件：[smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp)；[smoke_generation_tests.cpp](../tests/smoke_generation_tests.cpp)
- 入口：`SmokeCache` 位于 [smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp)，用于上述职责。
- 测试：[smoke_geometry_tests.cpp](../tests/smoke_geometry_tests.cpp)；`scene.smoke_phase`。
- 执行：`ctest --test-dir build -R "^scene\.smoke_phase$" --output-on-failure`。
- 前提：Qt 6.8.3、MinGW 13.1.0、VEHICLE_DESKTOP=ON；纯几何测试可 headless。
- 依据：[smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### UI07 原生 Studio 装配、几何、显示与导出
- 领域：界面
- 状态：已实现
- 职责：`vehicle_studio_assembly` 组织展示姿态，`vehicle_studio_geometry` 构造并检查几何，`vehicle_studio_display` 生成显示包，`vehicle_studio_display_export` 导出结果。显示数据不回写动力学。
- 文件：[studio_assembly.cpp](../src/studio_assembly.cpp)、[studio_geometry.cpp](../src/studio_geometry.cpp)、[studio_display.cpp](../src/studio_display.cpp)、[studio_display_export.cpp](../src/studio_display_export.cpp)
- 入口：[studio_assembly.cpp](../src/studio_assembly.cpp) 中的 `makeStudioAssembly`。[studio_geometry.cpp](../src/studio_geometry.cpp) 中的 `makeStudioGeometry`、`auditStudioGeometry`。[studio_display.cpp](../src/studio_display.cpp) 中的 `makeStudioDisplay`。[studio_display_export.cpp](../src/studio_display_export.cpp) 中的 `main`。
- 测试：[studio_assembly_tests.cpp](../tests/studio_assembly_tests.cpp)、[studio_geometry_tests.cpp](../tests/studio_geometry_tests.cpp)、[studio_display_tests.cpp](../tests/studio_display_tests.cpp)，对应 `studio.assembly`、`studio.geometry`、`studio.display`。
- 执行：`ctest --test-dir build -R "^(studio\.assembly|studio\.geometry|studio\.display)$" --output-on-failure`。
- 前提：启用 `BUILD_TESTING=ON`。这些 CTest 覆盖原生生成层，导出程序需单独构建。Qt 工作室见 UI04。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### UI08 Three.js Studio 交互
- 领域：界面
- 状态：已实现
- 职责：本地 Studio 服务请求展示制品，前端按动作更新会话，再由视图绘制。此处列出的测试只覆盖状态和姿态计算。
- 文件：[studio-server.mjs](../workbench/studio-server.mjs)、[studio-service.mjs](../workbench/studio-service.mjs)、[studio-main.ts](../workbench/src/studio-main.ts)、[studio-session.ts](../workbench/src/studio-session.ts)、[studio-view.ts](../workbench/src/studio-view.ts)
- 入口：[studio-server.mjs](../workbench/studio-server.mjs) 中的 `startStudioServer`。[studio-service.mjs](../workbench/studio-service.mjs) 中的 `createStudioService`。[studio-main.ts](../workbench/src/studio-main.ts) 中的 `act`。[studio-session.ts](../workbench/src/studio-session.ts) 中的 `reduceSession`。[studio-view.ts](../workbench/src/studio-view.ts) 中的 `StudioView`。
- 测试：[studio-session.test.ts](../workbench/tests/studio-session.test.ts)。
- 执行：`node --test workbench/tests/studio-session.test.ts`。
- 前提：[package.json](../workbench/package.json) 固定 Node 24.20.0 和 npm 10.9.2。单测无需浏览器，完整应用还需前端依赖、构建和原生制品。
- 依据：[run-tests.mjs](../workbench/tests/run-tests.mjs) 发现 TypeScript 单测，浏览器验收另行组织。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

## 数据处理

### DATA01 设计研究 CLI
- 领域：数据处理
- 状态：已实现
- 职责：main 编排研究命令；plan_document 保持冻结摘要，load_definition 解析定义；私有 _pretty_json 只集中九处文本格式，预算/异常/业务编排仍在调用方。
- 文件：[cli.py](../tools/design_study/cli.py)；[definition.py](../tools/design_study/definition.py)
- 入口：`main`、`plan_document`、`_pretty_json` 位于 [cli.py](../tools/design_study/cli.py)，分别负责命令、计划和纯格式。
- 测试：[test_definition.py](../tests/design_study/test_definition.py)、[test_cli_output.py](../tests/design_study/test_cli_output.py)；`tests.design_study.test_cli_output.CliOutputTests` 验证精确文本/预算/状态。
- 执行：`python -B -m unittest tests.design_study.test_cli_output -v`；完整集成 `python -B -m unittest discover -s tests/design_study -v`。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[cli.py](../tools/design_study/cli.py) 定义；[test_definition.py](../tests/design_study/test_definition.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### DATA02 研究执行与报告归档
- 领域：数据处理
- 状态：已实现
- 职责：受预算保护的研究调用；报告与 bundle 保留路径、哈希、权利及大小检查。
- 文件：[execution.py](../tools/design_study/execution.py)；[report.py](../tools/design_study/report.py)
- 入口：`run_study` 位于 [execution.py](../tools/design_study/execution.py)，用于上述职责。
- 测试：[test_execution.py](../tests/design_study/test_execution.py)；`unittest discover: tests/design_study/test_execution.py`。
- 执行：`python -B -m unittest discover -s tests/design_study -p test_execution.py -v`。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[execution.py](../tools/design_study/execution.py) 定义；[test_execution.py](../tests/design_study/test_execution.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### DATA03 CFD 作业与质量门
- 领域：数据处理
- 状态：独立原型
- 职责：资源/身份/预算生命周期；configured_action start 仍可 blocked，不把调度外壳写成求解成功。
- 文件：[job.py](../tools/cfd/job.py)；[quality.py](../tools/cfd/quality.py)
- 入口：`execute` 位于 [job.py](../tools/cfd/job.py)，用于上述职责。
- 测试：[test_job.py](../tools/cfd/tests/test_job.py)；`unittest discover: tools/cfd/tests/test_job.py`。
- 执行：`python -B -m unittest discover -s tools/cfd/tests -p test_job.py -v`。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[job.py](../tools/cfd/job.py) 定义；[test_job.py](../tools/cfd/tests/test_job.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### DATA04 CFD 气动映射构建
- 领域：数据处理
- 状态：独立原型
- 职责：验证工况/质量证据与权利后组装离线映射；真实求解需授权、工具链及独立验证。
- 文件：[build_aeromap.py](../tools/cfd/build_aeromap.py)；[quality.py](../tools/cfd/quality.py)
- 入口：`build` 位于 [build_aeromap.py](../tools/cfd/build_aeromap.py)，用于上述职责。
- 测试：[test_build_aeromap.py](../tools/cfd/tests/test_build_aeromap.py)；`unittest discover: tools/cfd/tests/test_build_aeromap.py`。
- 执行：`python -B -m unittest discover -s tools/cfd/tests -p test_build_aeromap.py -v`。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[build_aeromap.py](../tools/cfd/build_aeromap.py) 定义；[test_build_aeromap.py](../tools/cfd/tests/test_build_aeromap.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### DATA05 可选 MCP 实验工具
- 领域：数据处理
- 状态：独立原型
- 职责：独立本地实验/编排服务和宿主隔离检查；非默认 C++ 路径，不自动发起模型或科学结论。
- 文件：[service.py](../tools/mcp_lab/service.py)；[host_list.py](../tools/mcp_lab/host_list.py)
- 入口：`Backend` 位于 [service.py](../tools/mcp_lab/service.py)，用于上述职责。
- 测试：[test_host_list_user_level.py](../tests/mcp_lab/test_host_list_user_level.py)；`unittest discover: tests/mcp_lab/test_host_list_user_level.py`。
- 执行：`python -B -m unittest discover -s tests/mcp_lab -p test_host_list_user_level.py -v`。
- 前提：可选 MCP 独立工具；依赖/宿主隔离见 tools/mcp_lab/README.md 与固定 lock；只静态核对，未启动服务/网络/模型。
- 依据：[service.py](../tools/mcp_lab/service.py) 定义；[test_host_list_user_level.py](../tests/mcp_lab/test_host_list_user_level.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

### DATA06 车体几何包与绑定
- 领域：数据处理
- 状态：已实现
- 职责：从原生共享外形导出带来源指纹的几何包，检查 CFD 数据与包的身份；身份匹配仍返回 mapEligible=false/solverReady=false，不是科学验收。
- 文件：[package.py](../tools/body_geometry/package.py)；[geometry_export.cpp](../src/geometry_export.cpp)；[export_scene_preview.py](../tools/export_scene_preview.py)
- 入口：`export`、`check_binding`、`main` 位于 [package.py](../tools/body_geometry/package.py)；原生 `main` 在 [geometry_export.cpp](../src/geometry_export.cpp)，预览 `export` 在 [export_scene_preview.py](../tools/export_scene_preview.py)。
- 测试：[test_package.py](../tools/body_geometry/test_package.py) 的 `SurfaceTests`；[body_geometry_tests.cpp](../tests/body_geometry_tests.cpp) 注册 `scene.body_master_patches`；同目录其他 test_*.py 是单独发现范围。
- 执行：`python -B -m unittest discover -s tools/body_geometry -p test_package.py -v`；`ctest --test-dir build -R "^scene\.body_master_patches$" --output-on-failure`。
- 前提：Python 3.12.6；原生导出另需 C++20 vehicle_geometry_export，本轮只核对入口；预览与外部 CFD 执行分开。
- 依据：[package.py](../tools/body_geometry/package.py) 定义及 [test_package.py](../tools/body_geometry/test_package.py) 独立几何 oracle；[CMakeLists.txt](../CMakeLists.txt) 导出/测试注册。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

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
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### DATA08 代理准入与实测留出核查
- 领域：数据处理
- 状态：已实现
- 职责：`vehicle_prototype_surrogate_admission` 检查代理准入依据，`vehicle_prototype_validation_gate` 区分实测留出不足、证据不合格与偏差超限。用例不能替代外部实测。
- 文件：[prototype_surrogate_admission.hpp](../include/vehicle/prototype_surrogate_admission.hpp)、[prototype_surrogate_admission.cpp](../src/prototype_surrogate_admission.cpp)、[prototype_validation_gate.hpp](../include/vehicle/prototype_validation_gate.hpp)、[prototype_validation_gate.cpp](../src/prototype_validation_gate.cpp)
- 入口：[prototype_surrogate_admission.cpp](../src/prototype_surrogate_admission.cpp) 中的 `surrogateAdmission`。[prototype_validation_gate.cpp](../src/prototype_validation_gate.cpp) 中的 `evaluateMeasuredHoldout`。
- 测试：[prototype_surrogate_admission_tests.cpp](../tests/prototype_surrogate_admission_tests.cpp)、[prototype_validation_gate_tests.cpp](../tests/prototype_validation_gate_tests.cpp)，对应 `prototype_surrogate.reject_unadmitted`、`prototype_validation.reject_fake_holdout`、`prototype_validation.retain_over_threshold`、`prototype_validation.missing_holdout_blocked`。
- 执行：`ctest --test-dir build -R "^(prototype_surrogate\.reject_unadmitted|prototype_validation\.reject_fake_holdout|prototype_validation\.retain_over_threshold|prototype_validation\.missing_holdout_blocked)$" --output-on-failure`。
- 前提：C++20，启用 `BUILD_TESTING=ON` 并构建测试目标。无需 Qt。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

## 测试

### TEST01 核心注册与 CTest 分组
- 领域：测试
- 状态：已实现
- 职责：`BUILD_TESTING` 控制原生测试。CTest 按 `fast` 和 `long` 分组，长测串行运行。`design_study.python` 和 `workbench.worker` 分别按开关注册。
- 文件：[simulation_tests.cpp](../tests/simulation_tests.cpp)、[CMakeLists.txt](../CMakeLists.txt)
- 入口：[simulation_tests.cpp](../tests/simulation_tests.cpp) 中的 `main`。
- 测试：[engineering_hardening_tests.cpp](../tests/engineering_hardening_tests.cpp)，对应 `hardening.integers`。
- 执行：`ctest --test-dir build -N` 枚举，`ctest --test-dir build -L fast --output-on-failure` 与 `ctest --test-dir build -L long -j 1 --output-on-failure` 分开执行。
- 前提：启用 `BUILD_TESTING=ON`。可选组分别要求 `VEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON` 或 `VEHICLE_ENABLE_WORKBENCH_WORKER_TESTS=ON`，均要求 Python 3.12.6。
- 依据：目标依赖和测试注册见 [CMakeLists.txt](../CMakeLists.txt)。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### TEST02 安装打包与共享几何链
- 领域：测试
- 状态：已实现
- 职责：导出来源指纹绑定 display_geometry/neutral_body/导出源码；package.install_layout 检查已安装 CLI/样例和回放，不安装或验收 geometry_export/共享头，非再分发许可验收。
- 文件：[geometry_export.cpp](../src/geometry_export.cpp)；[package_install_test.cmake](../tests/package_install_test.cmake)
- 入口：`main` 位于 [geometry_export.cpp](../src/geometry_export.cpp)，用于上述职责。
- 测试：[package_install_test.cmake](../tests/package_install_test.cmake)；`package.install_layout`。
- 执行：`ctest --test-dir build -R "^package\.install_layout$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[geometry_export.cpp](../src/geometry_export.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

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
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c

### TEST04 CLI 诊断和两版行为对比
- 领域：测试
- 状态：已实现
- 职责：`cli.native_arguments` 核对错误分支和优先级。共用输入生成器构造异常配置。两版对比检查退出码、标准流、文件清单、原始字节和跨版本重算。
- 文件：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake)、[prototype_session_cases.py](../tests/prototype_session_cases.py)、[prototype_session_equivalence.py](../tests/prototype_session_equivalence.py)
- 入口：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake) 中的 `reject`。[prototype_session_cases.py](../tests/prototype_session_cases.py) 中的 `write_case`。[prototype_session_equivalence.py](../tests/prototype_session_equivalence.py) 中的 `compare`。
- 测试：[cli_native_arguments.cmake](../tests/cli_native_arguments.cmake)、[prototype_cli_test.cmake](../tests/prototype_cli_test.cmake)、[prototype_session_equivalence.py](../tests/prototype_session_equivalence.py)，对应 `cli.native_arguments`、`prototype_cli.joint_empty_torque_time`。
- 执行：`ctest --test-dir build -R "^(cli\.native_arguments|prototype_cli\.joint_empty_torque_time)$" --output-on-failure`。另用 `python -B tests/prototype_session_equivalence.py BASELINE_CLI CANDIDATE_CLI NEW_DIRECTORY` 比对。
- 前提：使用相同环境的两个 `vehicle_cli` 可执行文件和不存在的证据目录，替换下方三个参数。空扭矩时间数组单独测试，避免重放旧程序的越界访问。
- 依据：[CMakeLists.txt](../CMakeLists.txt) 注册单版检查，[两版对比](../tests/prototype_session_equivalence.py) 为显式命令。
- 核对版本：d73eac4fa9575c68fc9a6713f82e839eb9ea284c
