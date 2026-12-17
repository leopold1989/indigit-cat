# 研究结论：代码精简与代码索引

日期：2026-10-28。依据：[需求规格](spec.md)。最终源码基线：`57de3ecedf66a86b331868b6159a65a25f015322`；实际 Git 分支为 `main`。初始研究基于 `3158a5b2fb6e5058a4bb12aed5651fad219bb7fe`，随后按用户提示安全快进并核对增量（见第 6 节）。本次没有构建、执行仿真或自行修改产品代码。候选文件未被该提交修改，下列候选行号仍有效，符号与文件是长期引用。

## 1. 已解决的设计问题

| 问题 | 决定 | 理由及排除的替代方案 |
|---|---|---|
| 是否另建公共库、重排目录 | 沿用已有 `vehicle_common` 和现有层次 | [CMakeLists.txt](../../CMakeLists.txt) 已有 common/core/config/recording/application 边界；另建全项目 utils 层没有必要 |
| 第一项 C++ 精简 | 报告模块复用公共路径转换，候选 C01 | 有两组同构实现和实际调用方；不需要移动解析器、改变公式或增加公共 API |
| 第二项工具精简 | 在设计研究 CLI 内集中相同 JSON 格式，候选 C02 | 九处相同序列化策略可集中一处；不把不同 JSON 协议统一成一种格式 |
| 长函数处理 | 记录维护障碍与风险，本轮保留 C04/C05 | 长度不是拆分证据，UI 生命周期与 CFD 进程所有权尚无完整等价性证明 |
| 导航载体 | 单入口 `docs/CODE_INDEX.md`，按六领域组织 | 仓库有架构文档与模块 README，本次查找未找到覆盖六领域的同类代码索引；不引入数据库、站点、向量检索或第二份 JSON 索引 |
| 链接防漂移 | 小型 Python 标准库检查器，加人工符号/职责核对 | Python 3.12.6 已登记且本机存在；不新增 Markdown 库、编译器插件或必需 LSP。词法命中不能证明调用关系 |
| 数值判据 | 同环境前后确定性结果完全相同 | 规格 FR-007/SC-005 比本功能需要的普通回放通过条件更严格；保留项目原有回放容差，不用它替代精简的零差异检查 |
| 是否运行外部求解器 | 不需要 | 选定候选只涉及路径转换与输出格式；Chrono/OpenFOAM/MCP live 不属于受影响执行链 |
| 宪章模板如何处理 | 不把模板当已批准原则，使用现行项目契约做规划检查 | [宪章](../../.specify/memory/constitution.md) 尚未填写；不在 plan 阶段擅自制定或批准新宪章 |

上述问题均已形成实施决定；后文“待验证”是实施验收状态，不是尚未选择的技术方案。

## 2. 候选证据与边界

### C01：报告路径转换重复，选入最小实施范围

- 位置：[experiment_report.cpp](../../src/experiment_report.cpp) 的 `utf8`（32）、`fromUtf8`（36）；[common/io.cpp](../../src/common/io.cpp) 的 `pathUtf8`（9）、`utf8Path`（13）。公共声明在 [io.hpp](../../include/vehicle/common/io.hpp)。
- 对照：前一组都取 `path.u8string()`，用相同迭代器构造 `std::string`；后一组都按输入字节构造 `std::u8string` 再构造 `filesystem::path`。局部函数接收 `const std::string&`，公共函数接收 `string_view`，均立即复制，不保存视图。没有新增校验、状态、异步操作或物理计算。
- 实际调用：报告 208 行两处文件名检查、210 行路径解析、358 行清单名显示，共四个调用表达式；[manifest.cpp](../../src/manifest.cpp) 已使用这两个公共函数。报告已包含公共头，现有链接依赖可达 `vehicle_common`。
- 计划范围：仅替换四个调用表达式并删除两个局部定义；不抽取或挪动裸文件名、父目录、绝对路径、canonical containment、哈希、大小、硬链接和 no-clobber 检查。
- 收益：两套转换实现收敛为已有公共实现；不新增库、公共接口或兼容层。
- 风险：编码边界/平台路径差异；需真实报告中文文件名覆盖。分配失败、路径异常保持原有传播边界。
- 现有验证：[common_tests.cpp](../../tests/common_tests.cpp) 的中文往返，注册 `common.files`；[experiment_report_tests.cpp](../../tests/experiment_report_tests.cpp) 的 `report.paths`、`report.single`、`report.schemas`、`report.output` 等；[报告 CLI 测试](../../tests/experiment_report_cli_test.cmake) 注册 `report.cli`。
- 结论：源码等价证据充分，计划实施；**基线、补充场景、前后比较未运行，尚不能标记已验证完成**。

### C02：设计研究 CLI JSON 格式重复，独立实施增量

- 位置：[cli.py](../../tools/design_study/cli.py) 的 `plan_document`（29）和 `main` 中 bundle/verify/report/sensitivity/compare/evaluate/inspect/replay（81/87/94/102/113/124/135/141）。九处均采用 `ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2`。
- 输入均在原调用位置组装为可序列化 payload；输出为不含末尾换行的 JSON 字符串。`print`、写文件追加换行、预算判断和退出码由调用者负责。
- 决定：增加一个模块内私有纯格式函数；`asdict`、plan 特有字段、输出调用、异常捕获范围、延迟导入顺序和三处 metadata 字节上限判断均留在原位置。辅助函数不负责打印、I/O、预算、重试或异常转换。
- 收益：九处格式策略收敛为一处。仅模块内部共用，不升级为跨工具“通用 JSON 库”。
- 差异边界：run/template/validate/错误输出使用不同的紧凑格式；[json_input.py](../../tools/design_study/json_input.py) 的 canonical JSON 用于身份；[record_io.py](../../tools/design_study/record_io.py) 等编码包含末尾换行。以上均不替换。
- 现有验证：[test_definition.py](../../tests/design_study/test_definition.py)、[test_report_cli.py](../../tests/design_study/test_report_cli.py)、[test_bundle_support.py](../../tests/design_study/test_bundle_support.py)、[test_report_snapshot.py](../../tests/design_study/test_report_snapshot.py)。现有 JSON 解析断言不足以证明字节不变，需先补固定输入的 CLI 文本/退出码特征测试。
- 风险：格式空白、Unicode 转义、非有限数拒绝、输出超限先后顺序。缺少这些运行证据前不报告行为保持。

### 保留与待确认项

| ID | 证据 | 具体障碍与处置 | 若以后实施还需什么 |
|---|---|---|---|
| C03 | [manifest.cpp](../../src/manifest.cpp) `quote` 与 [strict_json.cpp](../../adapters/dynamic/strict_json.cpp) `quote` | 后者编码前调用 UTF-8 验证；合并会改变非法字节拒绝行为，保留 | 分别明确公开输入域、错误语义及历史记录兼容；不能顺手统一 |
| C04 | [desktop.cpp](../../src/desktop.cpp) 的 `SimulationSession`、`MainWindow`、CFD 面板组装与 QQuickWidget 接入 | 同文件同时管理线程会话、控件和显示，阅读一条功能链要跨多个职责；没有证明拆分后的捕获/销毁/取消顺序等价，待确认并不实施 | 生命周期图、异步失败/取消/窗口关闭测试，原生 Qt 环境 |
| C05 | [tools/cfd/job.py](../../tools/cfd/job.py) `LogicalWriter`、`execute`、`configured_action` | 文件包含存储发布、所有权与外部任务调度；拆分可能改变失败清理和进程身份约束，待确认并不实施 | 调用/资源归属清单、平台失败注入、运行回执 |
| C06 | [quality.py](../../tools/cfd/quality.py) 与 [build_aeromap.py](../../tools/cfd/build_aeromap.py) 的 `number`/`require`，以及各自 `read_json`/`vector` | 标量辅助存在相同代码，但读取返回结构、向量诊断不同；本轮保留，避免扩张 CFD 校验范围 | 独立标量契约与边界测试；不得以相似性合并整组验证逻辑 |

没有将未搜索到调用方的代码认定为无用代码。测试辅助中的重复也不自动合并，以免削弱独立 oracle。

## 3. 六领域的索引种子及审计范围

以下是实际源码导航证据，后续 audit 仍须逐项登记检查范围与未覆盖项；不是“全仓库已完成审计”的声明。

| 领域 | 已核对入口/职责 | 相关测试与状态边界 |
|---|---|---|
| 仿真核心 | [simulation.cpp](../../src/simulation.cpp) `Experiment::step`；[extended.cpp](../../src/extended.cpp) `ExtendedExperiment::step`；[dynamic_fuel.cpp](../../src/dynamic_fuel.cpp)、[component_dynamics.cpp](../../src/component_dynamics.cpp)、[component_suspension.cpp](../../src/component_suspension.cpp) 需在索引补齐各实际公开符号 | [simulation_tests.cpp](../../tests/simulation_tests.cpp)、[extended_tests.cpp](../../tests/extended_tests.cpp)、[dynamic_fuel_tests.cpp](../../tests/dynamic_fuel_tests.cpp)、[component_dynamics_tests.cpp](../../tests/component_dynamics_tests.cpp)、[component_suspension_tests.cpp](../../tests/component_suspension_tests.cpp)。保留各模型身份，不合并公式 |
| 应用层 | [manifest.hpp](../../include/vehicle/manifest.hpp) `parseOptions/runToCsv/replay`；[dynamic_application.hpp](../../include/vehicle/dynamic_application.hpp) `runDynamicToMemory`；[experiment_report.hpp](../../include/vehicle/experiment_report.hpp) `writeExperimentReport` | [manifest_tests.cpp](../../tests/manifest_tests.cpp)、[dynamic_session_tests.cpp](../../tests/dynamic_session_tests.cpp)、[experiment_report_tests.cpp](../../tests/experiment_report_tests.cpp)。回放是重算比较，报告不运行求解器 |
| 适配器 | [aero_import.hpp](../../adapters/aero/aero_import.hpp) `importAeroMap/importStageAeromap`；[cycle_import.hpp](../../adapters/cycle/cycle_import.hpp) `importCycle`；[baseline_params.hpp](../../adapters/params/baseline_params.hpp) `loadBaselineParams` | [aero_tests.cpp](../../tests/aero_tests.cpp)、[cycle_tests.cpp](../../tests/cycle_tests.cpp)、[params_tests.cpp](../../tests/params_tests.cpp)。[Chrono 工程](../../adapters/chrono/CMakeLists.txt) 独立且区分 SDK-free fixture 与真实 SDK 构建；参数库不据文件存在就认定已接入动力学 |
| 界面 | [desktop.cpp](../../src/desktop.cpp) `MainWindow`；[vehicle_scene.hpp](../../src/vehicle_scene.hpp)；[card_panel_bridge.hpp](../../src/card_panel_bridge.hpp)、[CardPanel.qml](../../qml/CardPanel.qml) | [desktop_workbench_tests.cpp](../../tests/desktop_workbench_tests.cpp)、[card_panel_bridge_tests.cpp](../../tests/card_panel_bridge_tests.cpp)、桌面 CMake QA。实际 Qt/OpenGL/Quick；渲染不证明实时 CFD 或多体能力 |
| 数据处理 | [design_study/cli.py](../../tools/design_study/cli.py) `main/plan_document`；[cfd/quality.py](../../tools/cfd/quality.py)；[cfd/mean_flow.py](../../tools/cfd/mean_flow.py) `parse_dat/extract`；[simulation_data/__main__.py](../../tools/simulation_data/__main__.py) `main` | [test_definition.py](../../tests/design_study/test_definition.py)、[test_quality.py](../../tools/cfd/tests/test_quality.py)、[CFD 测试目录](../../tools/cfd/tests/)、[生成器测试目录](../../tools/simulation_data/tests/)。MCP 实验室单列可选环境，不启动 live；原始数据不是代码精简对象 |
| 测试 | [CMakeLists.txt](../../CMakeLists.txt) 的 `add_test`/`foreach` 注册；[common_tests.cpp](../../tests/common_tests.cpp)、Python unittest 入口 | 默认 CTest、可选 `design_study.python`、独立 Chrono 测试和原生 Qt QA 分开记录；注册存在不等于当前执行通过 |

范围外：`car-data/Mean Results/` 等原始数据、`external-cfd/`/`experiments/` 运行产物、`build*`、第三方 SDK/venv、`docs/archive/`、已生成产物。源码中的实际模块需入检查范围，不能因为使用可选依赖而从索引中消失。

## 4. 工具与实测前提

- 已完整阅读 [ENVIRONMENT.md](../../docs/ENVIRONMENT.md)。C++20、Qt 6.8.3、MinGW 13.1.0、CMake/CTest 3.31.6、Python 3.12.6 按其登记使用；本功能不升级依赖。
- 2026-10-28 本机 `C:/Python312/python.exe --version` 实际输出 `Python 3.12.6`。本工作树缺少 `tools/.venv/Scripts/cmake.exe`、`ctest.exe`、`tools/qt/Tools/mingw1310_64/bin/g++.exe`、Qt6Quick 配置。PATH 另有 Python314 下的 CMake，不作为已登记项目工具链的替代证据。
- 当前 C++ 前后验证未运行。后续须在已具备登记工具链的构建机，或按既有安装入口补齐并核实的隔离工作树中执行；不能借用旧二进制/历史通过结果。Windows `V:` 映射不得覆盖其他用途。
- [CMakeLists.txt](../../CMakeLists.txt) 的 format 注释仍提 18.1.3；[ENVIRONMENT.md](../../docs/ENVIRONMENT.md) 登记 LLVM 23.1.3。实施以环境清单为准，记录实际版本及 `CLANG_FORMAT_EXE`；已有全树格式失败不能隐藏、放宽或通过全仓格式化扩张本功能。
- `setup-plan.ps1` 首次被用户级 `RemoteSigned` 拒绝；MachinePolicy/UserPolicy 均 Undefined。读取脚本后使用单次进程 `-ExecutionPolicy Bypass` 成功，未修改持久执行策略。脚本返回的 `BRANCH=001-simplify-code-index` 是功能目录标识；`git status` 确认实际分支仍为 `main`。

## 5. 研究与验收的区别

Spec Kit 要求派发研究代理。两次 `code-explorer`（DeepSeek V4 Flash / low）均被运行环境拒绝：`The 'deepseek/deepseek-v4-flash' model is not supported when using Codex with a ChatGPT account.` 随后明确改用项目允许的 `physics-architect`（GPT-6.1 Sol / high）完成 C++ 生产链研究，主线程复查关键源码。没有静默回退到停用模型。

这不是跨家族独立复核。实施后的把关 1/2 仍须按 [AGENTS.md](../../AGENTS.md) 与 [MODEL_ROUTING.md](../../docs/MODEL_ROUTING.md) 执行并记录真实模型身份；不可用时标“未经独立复核”。本轮没有改变科学状态，也没有运行开发者/AI 十二项导航验收。

## 6. 最新 main 的增量核对

用户提示 main 更新后，执行 fetch 和 `git merge --ff-only origin/main`，由 3158a5b 快进到 57de3ec，新增一项 geometry 集成提交（94 文件，6838 行新增/51 行删除）。未跟踪的规格草稿、Spec Kit 文件与 Mean Results 原始数据保持原位。

- C01/C02 的源码、公共转换、相关测试，以及 AGENTS、项目契约和 ENVIRONMENT 在两提交间无差异；两个选定精简边界仍成立。CMake 新增目标与测试，不能沿用旧测试总数。
- [neutral_body.hpp](../../include/vehicle/neutral_body.hpp) 的 `visitNeutralBodyPatches` 已被 [vehicle_scene.cpp](../../src/vehicle_scene.cpp) 和 [geometry_export.cpp](../../src/geometry_export.cpp) 共用。原生导出目标 `vehicle_geometry_export` 不依赖 Qt/CFD；`vehicle_body_preview` 是 desktop 条件下 EXCLUDE_FROM_ALL 的额外目标。这项公共抽取是新 main 既有成果，不算本功能收益。
- 界面/数据处理索引须补充这一共享回调链，以及 [package.py](../../tools/body_geometry/package.py) 的 `export/check_binding/main`、[export_scene_preview.py](../../tools/export_scene_preview.py) 的 `export`。几何 ID/源哈希绑定与独占输出是应保留的实际契约，本次不改几何/网格算法或文件格式。
- 测试索引须增加 [body_geometry_tests.cpp](../../tests/body_geometry_tests.cpp) 的 `scene.body_master_patches`，以及 [test_package.py](../../tools/body_geometry/test_package.py) 和 body_geometry 同目录其他 test_*.py；它们不在 tests/design_study 的发现范围内。Python 几何模块、可选 Qt 预览和实际外部网格/CFD 任务分列。
- [body_geometry README](../../tools/body_geometry/README.md) 明确区分未封闭 display master、独立 sealed candidate 和局部 repair。源码集成、几何哈希相同或 synthetic fixture 通过不等于 CFD 边界完备或 mapEligible。
- [集成清单](../../docs/archive/2026-12-17/REMAINING_CODE_INTEGRATION.md) 的历史构建/测试通过与剩余失败只作原作者记录，本次未复跑。归档到 docs/archive 的 REQ/DES/EVD/REV 不作为当前批准文件；索引须保留完整归档路径，避免同号误认。
- 新源码进入六领域审计/导航范围；新归档与生成数据仍排除精简。未因这次更新增加第三项实现或启动 CFD/几何计算。
