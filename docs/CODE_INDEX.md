# 代码索引

<a id="top"></a>

初版按 `57de3ecedf66a86b331868b6159a65a25f015322` 核对，见[初版验证](../specs/001-simplify-code-index/validation.md)。浏览器与 RD72 条目按各自的“核对版本”追溯。新入口见 UI07、UI08、DATA01 和 DATA07。

这是唯一代码导航入口；领域归属不改变依赖。C++20、内部 SI、右手 Z 向上，车体 X 向前 Y 向左。“已实现”仅表示源码已有行为；模型未完成实车标定/独立留出验证。注册存在不等于测试通过，CTest 不等于科学验收。

[架构](ARCHITECTURE.md)、[环境](ENVIRONMENT.md)、[科学状态](PHYSICS_AERO_STATUS.md)、[验收](ACCEPTANCE_CONDITIONS.md) 保留各自权威范围。Chrono 独立工程与 SDK-free 契约分开；完整 VTK 主视图和实时 CFD 平台仍属计划项，拟议路径不作实现链接。

格式为六个固定 H2、稳定前缀数字 ID 的 H3、十个固定单行字段。只支持内联链接（空格目标用尖括号）、UTF-8 百分号路径及显式 ASCII 锚点。不支持引用式链接、图片、表格、嵌套目标和 fenced code。缺失写“缺失：具体原因”；外链只报告不访问。

检查：`python -B tools/check_code_index.py --index docs/CODE_INDEX.md`。Python 3.12.6 stdlib-only；脚本定位根，--index 相对调用 cwd，链接相对本文。退出 0 结构/本地引用通过，1 内容错误，2 参数/读取/编码错误。检查器严格只读，不执行文中命令、不解析源码语义。

执行字段供维护者手动使用；从根目录运行。CTest 先依环境文档配置 build，Qt/Chrono/可选 Python 条件注册不保证存在于 headless 枚举。逐项定义/注册记录见 [入口核对](../specs/001-simplify-code-index/index-symbols.md)；本页不是执行结果。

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

## 应用层

### APP01 命令行组装
- 领域：应用层
- 状态：已实现
- 职责：解析 CLI 并分派 legacy/extended/dynamic、回放、报告；缺输入显式失败。
- 文件：[headless.cpp](../src/headless.cpp)；[manifest.hpp](../include/vehicle/manifest.hpp)
- 入口：`main` 位于 [headless.cpp](../src/headless.cpp)，用于上述职责。
- 测试：[manifest_tests.cpp](../tests/manifest_tests.cpp)；`cli.manifest_roundtrip`。
- 执行：`ctest --test-dir build -R "^cli\.manifest_roundtrip$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[headless.cpp](../src/headless.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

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

### UI07 浏览器实验与记录核查
- 领域：界面
- 状态：已实现
- 职责：编排主页面浏览器实验，导入和检查浏览器记录。独立于原生设计研究目录。
- 文件：[main.ts](../workbench/src/main.ts)、[records.ts](../workbench/src/records.ts)、[server.mjs](../workbench/server.mjs)
- 入口：[main.ts](../workbench/src/main.ts) 连接交互与记录，[records.ts](../workbench/src/records.ts) 的 `inspectEnvelope` 核查记录。
- 测试：[records.test.ts](../workbench/tests/records.test.ts)、[run-tests.mjs](../workbench/tests/run-tests.mjs)
- 执行：在 `workbench` 目录运行 `npm run check`，查看独立 QA 跳过清单。
- 前提：Node.js 24.20.0、npm 10.9.2、锁文件依赖和 Python 3.12.6。
- 依据：[主页面与记录边界](THREE_WORKBENCH.md)、[检查范围](../workbench/tests/README.md)
- 核对版本：40b2c7790c520db00cfb2cf53e60890162e591cd

### UI08 浏览器造型与教学运动
- 领域：界面
- 状态：已实现
- 职责：将整车机盖和独立直四姿态请求交给 C++ 展示导出器。输出仅用于显示。
- 文件：[studio-main.ts](../workbench/src/studio-main.ts)、[studio-service.mjs](../workbench/studio-service.mjs)、[studio_display_export.cpp](../src/studio_display_export.cpp)
- 入口：[studio-server.mjs](../workbench/studio-server.mjs) 启动独立服务。[studio-service.mjs](../workbench/studio-service.mjs) 的 `createStudioService` 和 `validateStudioPose` 处理请求。
- 测试：[studio-session.test.ts](../workbench/tests/studio-session.test.ts)、[studio-export.integration.ts](../workbench/tests/studio-export.integration.ts)、[studio-browser.integration.mjs](../workbench/tests/studio-browser.integration.mjs)
- 执行：在 `workbench` 目录运行 `npm test` 覆盖会话单测。两项集成测试需另行执行。
- 前提：使用锁定的 Node 工具链。展示集成另需 `vehicle_studio_display_export`，浏览器集成需 WebGL2。
- 依据：[教学造型](THREE_WORKBENCH.md#studio)、[姿态状态](../workbench/src/studio-session.ts)
- 核对版本：40b2c7790c520db00cfb2cf53e60890162e591cd

## 数据处理

### DATA01 设计研究 CLI
- 领域：数据处理
- 状态：已实现
- 职责：解析研究定义，按同一计划展开案例，预览单变量对照和预算。预览不调用求解器。
- 文件：[cli.py](../tools/design_study/cli.py)、[definition.py](../tools/design_study/definition.py)、[planning.py](../tools/design_study/planning.py)
- 入口：[cli.py](../tools/design_study/cli.py) 的 `main` 分派命令，`plan_document` 和 `preview_document` 共用 `_plan_payload`，`_print_bounded` 检查输出上限。
- 测试：[test_definition.py](../tests/design_study/test_definition.py)、[test_cli_output.py](../tests/design_study/test_cli_output.py)、[test_agent_preview.py](../tests/design_study/test_agent_preview.py)
- 执行：`python -B -m unittest discover -s tests/design_study -p test_agent_preview.py -v`。完整测试及安装见[本地构建指南](LOCAL_BUILD_GUIDE.md#design-study)。
- 前提：Python 3.12.6；可选安装集成另需固定 CMake/编译器和对应环境变量。
- 依据：[研究输入与预览](../tools/design_study/README.md#rd72)、[定义契约](../tools/design_study/definition.py)
- 核对版本：37ce67238f7c6db9ee0a49b9c114e162375d5084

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

### DATA07 初始阻力功率与离线对照
- 领域：数据处理
- 状态：已实现
- 职责：从已核验的原生研究记录提取首行阻力功率，按同工况基准计算差量，将结果及来源写到标准输出。
- 文件：[road_load.py](../tools/design_study/road_load.py)、[road_load_report.py](../tools/design_study/road_load_report.py)、[cli.py](../tools/design_study/cli.py)
- 入口：[road_load_summary](../tools/design_study/road_load.py) 组装摘要，[render_road_load](../tools/design_study/road_load_report.py) 按同一摘要生成离线 HTML。
- 测试：[test_road_load.py](../tests/design_study/test_road_load.py)、[test_road_load_report.py](../tests/design_study/test_road_load_report.py)、[test_road_load_cli.py](../tests/design_study/test_road_load_cli.py)
- 执行：`python -B -m unittest discover -s tests/design_study -p "test_road_load*.py" -v`。
- 前提：Python 3.12.6。单测使用合成记录，读取真实研究须有完整、符合对照条件的原生记录。
- 依据：[RD72 使用说明](../tools/design_study/README.md#rd72)、[可选安装清单](../CMakeLists.txt)
- 核对版本：37ce67238f7c6db9ee0a49b9c114e162375d5084

## 测试

### TEST01 核心注册与 CTest
- 领域：测试
- 状态：已实现
- 职责：foreach 展开注册核心、记录/错误护栏；枚举不代表通过。默认 headless CTest 与可选 design_study.python 分开，后者要求 VEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON、BUILD_TESTING=ON 和精确 Python 3.12.6，并显式传原生安装工具环境变量。
- 文件：[simulation_tests.cpp](../tests/simulation_tests.cpp)；[CMakeLists.txt](../CMakeLists.txt)
- 入口：`main` 位于 [simulation_tests.cpp](../tests/simulation_tests.cpp)，用于上述职责。
- 测试：[engineering_hardening_tests.cpp](../tests/engineering_hardening_tests.cpp)；`hardening.integers`。
- 执行：`ctest --test-dir build -R "^hardening\.integers$" --output-on-failure`。
- 前提：C++20；BUILD_TESTING=ON；无需 Qt。
- 依据：[simulation_tests.cpp](../tests/simulation_tests.cpp) 定义；[CMakeLists.txt](../CMakeLists.txt) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322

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

### TEST03 索引契约反例
- 领域：测试
- 状态：已实现
- 职责：只读结构/本地链接检查与临时夹具反例；符号语义、真人导航和科学验收独立。
- 文件：[check_code_index.py](../tools/check_code_index.py)；[test_code_index.py](../tests/test_code_index.py)
- 入口：`main` 位于 [check_code_index.py](../tools/check_code_index.py)，用于上述职责。
- 测试：[test_code_index.py](../tests/test_code_index.py)；`unittest discover: tests/test_code_index.py`。
- 执行：`python -B -m unittest discover -s tests -p test_code_index.py -v`。
- 前提：Python 3.12.6 stdlib-only；仅测试写临时目录，checker 自身严格只读。
- 依据：[check_code_index.py](../tools/check_code_index.py) 定义；[test_code_index.py](../tests/test_code_index.py) 注册/发现入口。未运行部分不据此判通过。
- 核对版本：57de3ecedf66a86b331868b6159a65a25f015322；本次新文件哈希见 [实施验证](../specs/001-simplify-code-index/validation.md)。
