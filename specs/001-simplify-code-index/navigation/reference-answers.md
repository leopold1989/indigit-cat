# 导航参考答案（参与者不得提前读取）

事前核对：2026-10-28T16:32+08:00；索引 SHA256：9b555666fc7a01d6ebf29b07bd40babc66fc805360c28faaefd4e56c9e77c68e。允许同义且真实的替代测试入口；每题职责、实现、测试三项齐备才通过，不以关键词数量代替判断。

## H1

CORE01/02；Experiment::step 在 src/simulation.cpp，ExtendedExperiment::step 在 src/extended.cpp，声明各自 include/vehicle/{simulation,extended}.hpp；legacy 纵向与扩展热/滑移模型边界不同、均未标定。tests/simulation_tests.cpp / physics.constant_acceleration（或determinism等真实注册），tests/extended_tests.cpp / extended.energy（或determinism）。

## H2

APP04；include/vehicle/experiment_report.hpp 声明 writeExperimentReport，src/experiment_report.cpp 实现；读取记录输出 HTML、不重新求解。tests/experiment_report_tests.cpp 注册 report.paths/output/single；必须识别 Windows/MinGW 真实目录外符号链接失败，不能宣称保护完整。

## H3

ADAPTER02；adapters/cycle/cycle_import.hpp/.cpp 的 importCycle/parseCycle 解析速度轨迹并校验单位，与 src/cycle.cpp 的轮端能量/整车求解边界区分。tests/cycle_tests.cpp；cycle.import_rejects，其他能量 oracle 也可辅助。

## H4

UI05；qml/CardPanel.qml、src/card_panel_bridge.hpp/.cpp CardPanelBridge（command/number/flag 等），src/desktop.cpp 挂载 QQuickWidget/桥；src/card_panel_host.cpp 是状态/宿主支持。tests/card_panel_bridge_tests.cpp；desktop.card_bridge，需 Qt6.8.3、desktop=ON，主窗口原生操作另有QA。

## H5

DATA06/UI03；src/geometry_export.cpp main、include/vehicle/neutral_body.hpp visitNeutralBodyPatches；tools/body_geometry/package.py export/check_binding/main；tests/body_geometry_tests.cpp scene.body_master_patches、tools/body_geometry/test_package.py SurfaceTests。Python单测入口独立于design_study；身份相同仍非 solverReady/mapEligible 或 CFD科学验收。

## H6

TEST01及CMakeLists.txt add_test/foreach；headless BUILD_TESTING=ON、ctest --test-dir build；可选 VEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON 注册 design_study.python，Python3.12.6 与显式安装工具环境；直接 unittest discover -s tests/design_study -v 等价入口。注册存在不是已执行/通过。

## A1

CORE08及CORE02；src/dynamic_fuel.cpp validateDynamicFuel、include/vehicle/dynamic_fuel.hpp 配置/快照；src/extended.cpp ExtendedExperiment(DynamicFuelConfig)/step 实际DP54推进；固定质量/固定后驱、化学能未闭合、schema1合成BSFC与schema2直接率独立身份。tests/dynamic_fuel_tests.cpp、dynamic_fuel.initial_oracle或stage_quadrature等真实注册。

## A2

APP03；include/vehicle/dynamic_application.hpp 与 src/dynamic_application.cpp 的 app::runDynamicToMemory，处理容量/记录/执行状态，核心 ExtendedExperiment 推进，不是新的solver。tests/dynamic_session_tests.cpp dynamic_session.lifecycle等；dynamic_fuel.memory_compatibility亦有关。

参考稿勘误（导航后文档核对发现，2026-10-28）：交互journal的补充说明原误写为 `include/vehicle/dynamic_session.hpp/src/dynamic_session.cpp`，两文件不存在；正确为 `include/vehicle/dynamic_recording.hpp:63` 的 DynamicInteractiveSession 与 `src/dynamic_recording.cpp:618` 起的实现。原稿保存在本地 build/feature-001-evidence/navigation-reference-original.md。题目要求的内存运行主入口、职责和测试标准均未变化；AI原答案已自行找到正确入口，并未采用这两个错误路径。索引、题目和原答案未修改，不借勘误扩大给分标准。

## A3

ADAPTER04；adapters/chrono/CMakeLists.txt 的 CHRONO_ADAPTER_CONTRACT_ONLY=ON 只构建SDK-free chrono_contract/tests，tests/contract_tests.cpp 注册 chrono.contract.*及chrono.cli.contract；真实backend入口 vehicle_backend_main.cpp/vehicle_backend.cpp，需要独立MSVC、固定Chrono10/Eigen SDK，不等于接入默认Qt车辆。

## A4

UI03/UI02；include/vehicle/neutral_body.hpp visitNeutralBodyPatches 由 src/vehicle_scene.cpp 和 src/geometry_export.cpp 调用；tests/body_geometry_tests.cpp / scene.body_master_patches；原创显示master不是厂家CAD/封闭CFD边界，几何复用已是main既有实现。

## A5

DATA01；tools/design_study/cli.py main/plan_document/_pretty_json，命令编排/计划格式与受预算业务分离；tests/design_study/test_cli_output.py CliOutputTests、test_definition.py真实fixture，Python3.12.6；完整安装集成另需固定CMake/编译器/Ninja及env。

## A6

TEST03；tools/check_code_index.py main/check，tests/test_code_index.py CodeIndexTests；python -B tools/check_code_index.py --index docs/CODE_INDEX.md，以及python -B -m unittest discover -s tests -p test_code_index.py -v；只读结构/路径/锚点检查，不证明函数语义/职责/测试注册正确或科学准确，需逐项源码核对及真实导航。
