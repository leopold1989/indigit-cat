# 代码精简审计

源码：`57de3ecedf66a86b331868b6159a65a25f015322`。2026-10-28；实施前读取定义、调用与注册，范围如下。源码可实施判断不等于运行验证，不据文件长度删除代码。

## 六领域 ScopeRecord

共同 exclusions：第三方 SDK/venv、build*、external-cfd/、experiments/、docs/archive/、生成数据、car-data/Mean Results/ 原件；它们不是本次精简对象。source_revision 均为上述提交。下面仅列实际检查的入口与关系，未宣称全目录逐行审计。

| domain | included_paths 与检查内容 | findings | gaps |
|---|---|---|---|
| 仿真核心 | [simulation.cpp](../../src/simulation.cpp) Experiment::step、[extended.cpp](../../src/extended.cpp) ExtendedExperiment::step；[dynamic_fuel.hpp](../../include/vehicle/dynamic_fuel.hpp)、[component_dynamics.hpp](../../include/vehicle/component_dynamics.hpp)、[component_suspension.hpp](../../include/vehicle/component_suspension.hpp) 公开模型边界及相关 CMake 测试组 | 未发现可确认精简候选；不同模型身份、状态与积分责任不构成重复逻辑 | 没有逐公式重新推导，未审完所有 solver 分支；科学正确性不在本功能结论内 |
| 应用层 | [experiment_report.cpp](../../src/experiment_report.cpp) 转换、load/路径限制、details、发布；[common/io.cpp](../../src/common/io.cpp) 转换；[manifest.cpp](../../src/manifest.cpp) quote 与公共转换调用 | C01 基线失败后保留；C03 保留 | 本次只核对受影响路径，动态会话/配对执行依靠既有接口导航，不做全生命周期审计 |
| 适配器 | [strict_json.cpp](../../adapters/dynamic/strict_json.cpp) quote/utf8；[aero_import.hpp](../../adapters/aero/aero_import.hpp)、[cycle_import.hpp](../../adapters/cycle/cycle_import.hpp)、[baseline_params.hpp](../../adapters/params/baseline_params.hpp) 入口；[Chrono CMake](../../adapters/chrono/CMakeLists.txt) 条件构建 | C03 涉及不同 UTF-8 输入域，保留；其余入口未发现可确认重复 | Chrono SDK 与真实外部求解未运行；接口存在不证明已接入主应用 |
| 界面 | [desktop.cpp](../../src/desktop.cpp) SimulationSession、MainWindow 构造/销毁、Quick 错误回调；[vehicle_scene.cpp](../../src/vehicle_scene.cpp) 共享 body patch 调用；[neutral_body.hpp](../../include/vehicle/neutral_body.hpp) visitNeutralBodyPatches | C04 待确认；共享几何已在 main 抽取，不计本轮收益 | 未逐控件追踪全部回调与线程 interleaving，Qt 原生窗口未运行 |
| 数据处理 | [design_study/cli.py](../../tools/design_study/cli.py) plan_document/main 全部格式分支；[job.py](../../tools/cfd/job.py) LogicalWriter/execute/configured_action；[quality.py](../../tools/cfd/quality.py)、[build_aeromap.py](../../tools/cfd/build_aeromap.py) 标量/读取/向量；[package.py](../../tools/body_geometry/package.py) export/check_binding/main；[geometry_export.cpp](../../src/geometry_export.cpp) 与 [export_scene_preview.py](../../tools/export_scene_preview.py) 共享几何来源 | C02 可实施、C05 待确认、C06 保留；几何绑定不改 | 未启动 CFD/MCP live；未对全部数据工具做安全审计或重新标定 |
| 测试 | [CMakeLists.txt](../../CMakeLists.txt) common/report/cli/grade/scene 与条件 Qt/Python 注册；[common_tests.cpp](../../tests/common_tests.cpp)、[experiment_report_tests.cpp](../../tests/experiment_report_tests.cpp)、[test_definition.py](../../tests/design_study/test_definition.py)、[test_report_cli.py](../../tests/design_study/test_report_cli.py)、[body_geometry_tests.cpp](../../tests/body_geometry_tests.cpp)、[test_package.py](../../tools/body_geometry/test_package.py) 对应入口 | 未确认可安全合并的测试逻辑；保留独立 oracle；补 C01/C02 缺少的字节特征测试 | 注册不是执行结果；符号链接受平台能力影响；导航 human 需真实参与 |

## C01 — 重复路径转换

- id/category：C01；重复逻辑。
- locations：[experiment_report.cpp](../../src/experiment_report.cpp) `utf8` L32、`fromUtf8` L36；[common/io.cpp](../../src/common/io.cpp) `pathUtf8` L9、`utf8Path` L13；[公共声明](../../include/vehicle/common/io.hpp)。
- evidence/callers：两组分别调用 path.u8string 后按迭代器构造 string、输入字节构造 u8string 再构造 path。报告 L208 两个检查、L210 canonical 输入、L358 清单显示，共四个调用表达式。manifest 已直接使用公共转换；报告已 include 公共头。
- semantic_comparison：输入 UTF-8 字节/路径、输出路径/UTF-8 字节一致；公共 string_view 立即复制不保存；空值、非法编码和分配/路径异常仍传播原边界；无共享状态/线程/异步/对象生命周期或物理量变化。
- proposed_scope/benefit：只改 src/experiment_report.cpp 四个调用并删两局部定义，测试只扩展 tests/experiment_report_tests.cpp；两套维护实现归为已有一套，不新增公共 API。CMake/common 头只读。
- risk/required_checks：保留裸文件名、canonical containment、大小/哈希、转义、独占发布/硬链接/no-clobber/清理与异常顺序；common.files、report.*、相关 cli/grade/映射/partial replay、scene.body_master_patches；新增中文+空格实际目录和三类叶文件名；四算例12原件逐字节相等。
- disposition：保留（真实基线保护失败，暂缓产品替换）。
- execution_status：验证失败；尝试产品补丁已撤回，新增特征测试保留。
- reason/verification_ids：常规62项与12原件零差异均通过，但真实目录外CSV符号链接被错误接受；V004及[失败记录](blocked-c01.md)，维护收益计0。

## C02 — CLI 格式策略重复

- id/category：C02；重复逻辑。
- locations：[cli.py](../../tools/design_study/cli.py) plan_document L29、main 中 bundle L81、verify L87、report L94、sensitivity L102、compare L113、evaluate L124、inspect L135、replay L141。
- evidence/callers：九处均 json.dumps 的 ensure_ascii=True、sort_keys=True、allow_nan=False、indent=2；python -m tools.design_study 经 __main__ 调用 main；plan 使用 plan_document。
- semantic_comparison：输入为调用方已组装 payload，输出无末尾换行字符串；空容器、排序、Unicode/控制字符/负零保持；非有限数仍拒绝并保持原异常范围。函数无 I/O/状态/线程/所有权/物理计算。print 唯一换行留原处。
- proposed_scope/benefit：tools/design_study/cli.py 新增一个私有纯格式函数，九处策略归一；tests/design_study/test_cli_output.py 补特征测试。不改 asdict、延迟 import、返回状态、try/except、三 metadata 预算、run/template/validate/错误紧凑格式或 canonical 身份。
- risk/required_checks：精确字节、失败 stdout、原错误文本和退出码；plan 与八命令、嵌套/空值/特殊字符/NaN/±Inf；三预算的等于和超过上限；旧实现先通过新特征测试及完整 tests/design_study（显式启用原生安装集成），同输入候选重跑。
- disposition：可实施。
- execution_status：已验证（工程回归/精确输出；未经独立复核）。
- reason/verification_ids：九处格式策略收敛为私有一处；两侧完整194项通过、无skip，16条输出记录零差异；V005，未改变科学状态。

## C03 — JSON quote 看似重复

- id/category：C03；重复逻辑候选。
- locations：[manifest.cpp](../../src/manifest.cpp) quote L105；[strict_json.cpp](../../adapters/dynamic/strict_json.cpp) quote L235。
- evidence/callers：manifest 的字段/选项序列化调用前者，strict_json compact 的字符串与对象键调用后者；后者先调用 utf8(s)，前者逐字节转义。
- semantic_comparison：有效 UTF-8 常见输出相似；非法输入域/错误行为不同；无共同可替代契约。状态/线程/生命周期不适用，影响记录身份与可读性而非物理公式。
- proposed_scope/benefit：本轮零代码改动；没有确认可安全消除的维护点。
- risk/required_checks：统一可能改变历史记录拒绝行为；若后续推进需分别明确编码/异常域，覆盖 dynamic_config.strict_json、dynamic_recording.string_encoding、cli.manifest_roundtrip。
- disposition：保留。
- execution_status：未开始（有意不实施）。
- reason/verification_ids：存在实质语义差异；V002 源码核对。

## C04 — 桌面职责集中

- id/category：C04；职责混杂/长函数。
- locations：[desktop.cpp](../../src/desktop.cpp) SimulationSession L103、MainWindow L815、Quick 接入 L1846、析构 L1884。
- evidence/callers：main 构建窗口；窗口编排仿真会话、控件和场景；QQuickWidget 回调捕获 this/alive 并有错误回退；会话析构涉及停止/线程责任。
- semantic_comparison：不存在已证明等价的第二实现；输入命令、快照、Qt 生命周期/异步线程有交叉依赖；物理求解不应迁入 UI。
- proposed_scope/benefit：零代码改动，不能把少行数作为收益。
- risk/required_checks：需生命周期图、关闭/取消/异常回调场景及 desktop.card_*、desktop.workbench_native 等原生 Qt 环境；截图不能替代这些条件。
- disposition：待确认。
- execution_status：未开始。
- reason/verification_ids：缺等价拆分证据与完整生命周期测试；V002。

## C05 — CFD 调度/资源归属

- id/category：C05；职责混杂/长函数。
- locations：[job.py](../../tools/cfd/job.py) LogicalWriter L130、execute L702、configured_action L838。
- evidence/callers：execute 解析/预检后选择 configured_action；LogicalWriter 管理序列化日志与预算、文件身份。configured_action start 目前明确 blocked，并非真实求解成功。
- semantic_comparison：无等价第二实现；输入 job/runtime binding、输出状态、持久预算/互斥、失败清理/进程身份均有关联；不改变 solver 能力或状态。
- proposed_scope/benefit：零代码改动；先保留完整所有权边界。
- risk/required_checks：后续需资源清单、故障注入、平台进程/文件身份与真实运行回执；现有 tools/cfd/tests 范围不能凭目录存在认为覆盖完整。
- disposition：待确认。
- execution_status：未开始。
- reason/verification_ids：缺完整调用/资源等价证明；V002。

## C06 — CFD 验证辅助

- id/category：C06；重复逻辑候选。
- locations：[quality.py](../../tools/cfd/quality.py) require L41、number L55、read_json L46、vector L69；[build_aeromap.py](../../tools/cfd/build_aeromap.py) require L45、number L50、read_json L64、vector L59。
- evidence/callers：各模块 profile/映射构建调用本地辅助；number 同样拒绝 bool/非有限值并可要求正值，但 read_json 返回值和 vector 默认长度/错误文本不同。
- semantic_comparison：纯标量部分相同；读文件的锁/哈希返回契约、向量错误语义不同；全组不可互换。物理值有效域验证必须保留；无新增所有权假设。
- proposed_scope/benefit：本轮不抽取；避免扩大 CFD 数据校验影响面。
- risk/required_checks：后续标量独立契约和错误文本边界；tools/cfd/tests/test_quality.py 及 build_aeromap 对应测试需重新影响分析。
- disposition：保留。
- execution_status：未开始（本轮不实施）。
- reason/verification_ids：有限标量重复不值得本轮扩大验证面；V002。

## 本轮来源核对

V002：上述位置在固定基线逐项读取，调用用 rg 定位后读取上下文，测试通过 CMake add_test/foreach 核对。六领域各有范围、排除、发现和缺口；C01/C02 写入白名单固定。所有运行状态由 [validation.md](validation.md) 后续实际记录决定，索引还需逐入口核对。没有删除未确认代码，没有改变物理/数值/数据来源或冻结门槛。
