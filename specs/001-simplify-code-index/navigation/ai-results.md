# AI 导航原答案

参与者：`feature001_fresh_navigation`；模型/effort：`gpt-6.1-sol / high`（任务角色配置）。
工作树：`C:/Users/leiwu/.codex/worktrees/a344/indigit-cat`。
开始：`2026-10-28T16:36:17.1601304+08:00`；结束：`2026-10-28T16:37:26.7957288+08:00`。
索引 SHA256（起止一致）：`9b555666fc7a01d6ebf29b07bd40babc66fc805360c28faaefd4e56c9e77c68e`。

以下为 A1–A6 原答案。全程只读，未运行测试、求解器或检查器，未读取参考答案、其他参与者记录及本功能 audit/validation/交接文档。

**A1 仿真核心**

配置校验是 `src/dynamic_fuel.cpp:65` 的 `vehicle::validateDynamicFuel(const DynamicFuelConfig&)`，声明及配置结构在 `include/vehicle/dynamic_fuel.hpp`。实际推进并不在该文件：`src/extended.cpp:951` 的 `ExtendedExperiment(DynamicFuelConfig)` 构造时校验，`ExtendedExperiment::step()`（1050 行）分派到 `stepPolicy(*dynamic_)`，通过内部 `trial` 执行 DP54。

这是有界、探索性的动态燃油降阶模型：固定后驱、实际轴滑移、固定整车质量；schema1 合成 BSFC 与 schema2 正直接率使用不同身份。配置入口检查来源、SI 单位、身份一致、地图及数值有效域；不是实车标定模型，不支持燃油化学能闭合。燃油、附件及传动损失等累计量在公开接受步提交，试算或拒绝步不应重复扣账。

测试位于 `tests/dynamic_fuel_tests.cpp`，实际分派入口包括 `initial_oracle`、`stage_quadrature`、`strict_domain_sources`、`rejection_no_double_fuel`。`CMakeLists.txt:329` 起注册，例如：

`ctest --test-dir build -R "^dynamic_fuel\.initial_oracle$" --output-on-failure`

**A2 应用层**

内存运行入口是 `src/dynamic_application.cpp` 的 `vehicle::app::runDynamicToMemory(DynamicFuelConfig, std::size_t capacity)`。它创建 `ExtendedExperiment`，保存初始快照，调用 `start()`，循环 `step()`，收集接受快照并返回执行、记录和诊断状态。

应用层负责运行生命周期及有限容量记录；核心模型负责配置校验、动力学积分和接受状态提交。容量耗尽时应用层保留最后接受状态，区分“执行完成”与“记录完整”，不把记录失败伪装成成功。

从配置文件准备运行的另一入口是 `src/dynamic_recording.cpp:438` 的 `prepareDynamic`；交互会话的测试见 `tests/dynamic_session_tests.cpp`。

直接覆盖内存运行的是 `tests/dynamic_fuel_tests.cpp:532` 的 `memory_and_compatibility()`，分派名称为 `memory_compatibility`，实际 CTest 入口：

`ctest --test-dir build -R "^dynamic_fuel\.memory_compatibility$" --output-on-failure`

会话入口另有：

`ctest --test-dir build -R "^dynamic_session\.lifecycle$" --output-on-failure`

**A3 适配器**

这是 `adapters/chrono/CMakeLists.txt` 管理的独立工程。公共后端入口在 `adapters/chrono/vehicle_backend.hpp` 的 `vehicle_adapter::ChronoVehicleBackend`，实现生命周期及步进的是同目录 `vehicle_backend.cpp`。

SDK-free 模式使用 `CHRONO_ADAPTER_CONTRACT_ONLY=ON`：构建 `chrono_contract` 和 `chrono_contract_tests`，测试链接 `tests/fixture_model.cpp`；完成契约测试注册后直接 `return()`，不会构建真实 Chrono 可执行程序。需 `BUILD_TESTING=ON`。

测试文件为 `adapters/chrono/tests/contract_tests.cpp`，例如 `derivative()`，注册为 `chrono.contract.derivative`，标签 `sdk_free_fixture`。应对独立构建目录使用：

`ctest --test-dir <Chrono独立构建目录> -R "^chrono\.contract\.derivative$" --output-on-failure`

真实 SDK 路径使用 `CHRONO_ADAPTER_CONTRACT_ONLY=OFF`，要求隔离 MSVC、固定 Chrono `10.0.0`、Eigen `3.4.1`、`Chrono_DIR`、`EIGEN3_INCLUDE_DIR` 及 OpenMP；源码显式拒绝 MinGW 混用。该分支构建 `chrono_model.cpp` 与 `vehicle_backend_main.cpp`，生成 `vehicle_chrono_check`。真实测试注册为 `chrono.contract.frame_ref`（`tests/frame_ref.cpp`）及 `chrono.cli.real`（`tests/real_cli.cmake`），标签 `real_chrono`。

SDK-free fixture 只能验证接口、时间、坐标及失败等契约，不能证明真实 SDK 已构建或执行。真实后端也仍是独立原型，不属于默认主应用，更不自动构成车辆科学验证。

**A4 界面**

共享入口是 `include/vehicle/neutral_body.hpp:12` 的 `vehicle::display::visitNeutralBodyPatches(Visitor)`，基础曲面来自其包含的 `vehicle/display_geometry.hpp`。

两个调用方：

- `src/vehicle_scene.cpp:425` 的 `neutralShellGeometry()` 调用该回调生成 Qt 显示壳体。
- `src/geometry_export.cpp` 的 `main()` 在 56 行调用同一入口，生成离线导出网格；CMake 目标为 `vehicle_geometry_export`。

测试是 `tests/body_geometry_tests.cpp`，同样采样该共享入口；`CMakeLists.txt:430` 注册 `scene.body_master_patches`：

`ctest --test-dir build -R "^scene\.body_master_patches$" --output-on-failure`

该头文件明确约定 SI、车体 X 前/Y 左/Z 上。它是原创显示几何和离线工程检查几何，不是厂家 CAD，不是封闭 CFD 边界，也不定义动力学质量或轮地接触几何。共享头、导出程序及几何测试可 headless；Qt 显示路径需要桌面构建。

**A5 数据处理**

都位于 `tools/design_study/cli.py`：

- `main()`：解析子命令、分派研究操作，保留业务状态到退出码的映射，以及预算和异常处理。
- `plan_document(StudyPlan)`：生成 `longitudinal-design-plan-1` 文档，将 case options 转成字典并附加 assumed 原生默认值说明。
- `_pretty_json(payload)`：仅负责 JSON 文本格式，固定 `ensure_ascii=True`、排序键、禁止 NaN、两空格缩进。

定义读取入口另在 `tools/design_study/definition.py` 的 `load_definition`。该层组织有限预算的本地纵向研究及记录、比较、报告等操作；原生求解通过明确提供的 `vehicle_cli` 调用，不在 Python CLI 中实现整车动力学，也不是自动标定或科学验收。

输出测试为 `tests/design_study/test_cli_output.py` 的 `CliOutputTests`，包含精确文本与单换行、冻结 plan 文档、非有限数拒绝、预算边界、异常及失败退出码。例如：

`python -B -m unittest tests.design_study.test_cli_output -v`

定义相关测试在 `tests/design_study/test_definition.py`；完整发现命令：

`python -B -m unittest discover -s tests/design_study -v`

前提为 Python `3.12.6`。可选 CTest 注册 `design_study.python` 要求 `VEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON`、`BUILD_TESTING=ON`，CMake 查找精确 Python 版本，并传入 `VEHICLE_STUDY_CMAKE`、`VEHICLE_STUDY_CMAKE_CXX_COMPILER`、`VEHICLE_STUDY_CMAKE_MAKE_PROGRAM`。涉及安装集成的测试还依赖这些原生工具。

**A6 测试**

检查器是 `tools/check_code_index.py`，入口 `main()`，核心检查函数 `check()`；路径和锚点检查分别由 `exact_path()`、`anchors()` 负责。从仓库根目录执行：

`python -B tools/check_code_index.py --index docs/CODE_INDEX.md`

它检查六领域结构、稳定 ID、必需字段、状态及版本格式、本地路径存在及大小写、越界路径、显式 ASCII 锚点和受支持的链接语法。外链只报告，不访问；不会执行索引中的命令。退出码 `0` 表示检查通过，`1` 为内容错误，`2` 为参数、读取或编码错误。

反例位于 `tests/test_code_index.py` 的 `CodeIndexTests`：

`python -B -m unittest discover -s tests -p test_code_index.py -v`

源码包含缺字段、错误领域/前缀、路径缺失/大小写错误、越界和符号链接、错误锚点、非法编码、不支持的 Markdown、错误参数，以及“索引命令不执行”等测试。测试在临时目录建立夹具，比较执行前后文件哈希，检查 checker 不写文件。

这些静态检查不能确认 C++/Python 符号是否存在及职责是否正确、测试注册与运行前提是否准确、命令是否实际成功，也不能替代真人/AI 导航或物理科学验收；仍需分别核实。
