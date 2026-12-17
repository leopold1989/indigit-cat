# Implementation Plan: 数字汽车项目代码精简与代码索引

**Branch**: main（当前文档分支） | **Date**: 2026-10-28 | **Spec**: [spec.md](spec.md)

**Feature ID**: 001-simplify-code-index。setup-plan 返回的 BRANCH 是功能标识；实际 Git 分支仍为 main。

**Source baseline**: 57de3ecedf66a86b331868b6159a65a25f015322。按用户更新提示已从 3158a5b 快进 main 并核对增量；spec.md 保留其创建时的历史上下文，需求语义未变。研究依据：[research.md](research.md)。

## Summary

先交付有证据的六领域检查记录与 Markdown 索引，再完成两个可分别验收的小增量：报告模块复用已有公共 UTF-8 路径转换；设计研究 CLI 集中相同 JSON 格式规则。沿用已有库和模块边界，保留调用处的校验、预算、错误、生命周期及保存行为。

本次停在 Spec Kit Phase 1 设计，不生成 tasks.md、不修改产品代码。正式实施前仍需编号 REQ、当前基线和分工登记。

## Technical Context

**Language/Version**: C++20；工具及索引检查器使用 Python 3.12.6 标准库；UTF-8 Markdown 文档。

**Primary Dependencies**: 既有 CMake/CTest 3.31.6、Ninja 1.11.1.3、MinGW 13.1.0；桌面为 Qt 6.8.3 Widgets/OpenGLWidgets/Qml/Quick/QuickWidgets。选定候选不新增依赖，不要求 Chrono、VTK、OpenFOAM、MCP live 或 Node.js。

**Storage**: 保留现有 CSV/manifest/HTML/JSON 格式与文件发布机制；索引、审计与验证记录为 Markdown，无新数据库。

**Testing**: 既有 CTest、Python unittest；补报告端 Unicode 路径场景、CLI 精确文本特征测试和索引检查器反例。命令见 [quickstart.md](quickstart.md)。

**Target Platform**: Windows 为首要验证平台；已具备登记环境时复核 Linux headless。Linux 结果不能替代 Windows 路径及保存语义验证。

**Project Type**: C++ 库、CLI、Qt 桌面及可选 Python 离线工具；本功能不增加仿真能力。

**Performance Goals**: 不改变冻结性能指标，不新增求解步内处理、后台服务或运行时索引依赖，不设代码缩减比例。

**Constraints**: SI、右手 Z 向上、车体 X 向前/Y 向左；公式、求解顺序、模型身份、五类来源和冻结验收不变。同环境确定性关键数值差异为零，必要保护和诊断保留。

**Scale/Scope**: 六领域审计和索引，包含新 main 的共享中性车身、几何导出及 body_geometry 工具链；实现仍限 C01/C02、直接相关测试和索引检查器。C03—C06 保留/待确认，不因索引完成扩大重构。

**Current execution readiness**: Python 3.12.6 已实测；本工作树缺项目 CMake/CTest、MinGW 与 Qt SDK。规划可完成，C++ 实施验收须先满足构建前提；本轮不安装或借用工具链。

## Constitution Check

[宪章](../../.specify/memory/constitution.md) 仍为未批准模板，不把示例原则列为通过项。本规划按 FR-012 指定的 [AGENTS](../../AGENTS.md)、[项目契约](../../.github/copilot-instructions.md)、[PRD](../../docs/PRD.md)、[冻结验收](../../docs/ACCEPTANCE_CONDITIONS.md) 和 [环境清单](../../docs/ENVIRONMENT.md) 检查，不修改宪章。

| 门 | Phase 0 前 | Phase 1 后 | 实施时必须提供 |
|---|---|---|---|
| C++20/SI/坐标/公式/力唯一施加 | 通过：需求明确 | 设计通过：不触及求解计算 | 实际 diff 与零差异记录 |
| 分层与最小复杂度 | 通过：已有公共库 | 设计通过：复用公共函数与模块内纯函数 | 原依赖方向及公共 API 不变 |
| 校验、线程、生命周期、保存保护 | 通过：不可削减 | 设计通过：保护和调用位置保留 | 路径、篡改、超限、no-clobber 等失败测试 |
| 来源与冻结验收 | 通过：范围排除 | 设计通过：无状态文件/数据/公式改动 | 门槛及来源变更数为零 |
| 可复现工具链 | 规划通过：已读清单 | 规划通过；运行门待满足 | 实测版本、源码/输入/二进制哈希与当前基线 |
| 编号需求、单写者、独立复核 | 规划通过：不越过实现流程 | 设计通过：前置门已列明 | REQ、worktree/文件登记、实际复核及证据卡 |
| 完整验收 | 通过：FR/SC 可追溯 | 设计通过：见末尾映射 | 精简成果及真实人类/AI 导航结果 |

无需要豁免的规则违反项。“设计通过”不表示基线、实现或科学验收通过。研究代理不能替代最终独立把关。

## Project Structure

### Documentation (this feature)

~~~text
specs/001-simplify-code-index/
├── spec.md
├── checklists/requirements.md
├── plan.md
├── research.md
├── data-model.md
├── contracts/
│   ├── code-index.md
│   └── behavior-preservation.md
└── quickstart.md
~~~

后续 tasks 阶段才创建 tasks.md；实施阶段拟增加 audit.md、validation.md、delivery.md，分别记录候选覆盖、证据和交付状态，目前尚未生成。

### Source Code (repository root)

~~~text
include/vehicle/common/io.hpp        # 已有 API；保持不变
src/common/io.cpp                   # 已有转换实现；保持不变
src/experiment_report.cpp           # C01：移除局部重复
tools/design_study/cli.py            # C02：模块内格式函数
tests/experiment_report_tests.cpp   # C01 调用端覆盖
tests/design_study/                 # 拟增加 test_cli_output.py
docs/CODE_INDEX.md                  # 拟新增单一导航入口
tools/check_code_index.py           # 拟新增只读检查器
tests/test_code_index.py            # 拟新增检查器反例
CMakeLists.txt                      # 优先复用已有测试注册，非必要不改
~~~

**Structure Decision**: 不搬迁 src/include/adapters，不建立新公共库。索引按源码与实际注册描述状态，不复制架构文档中的未来能力。README 导航入口由 vehicle-lead 串行更新。

最新 main 已把中性车身回调抽取到 include/vehicle/neutral_body.hpp，由 Qt 和 src/geometry_export.cpp 共用；这是既有成果，不能再列成本功能精简收益。索引须覆盖 tools/body_geometry/package.py、对应 C++/Python 测试及可选预览工具。新归档中的 REQ/DES 历史编号不能替代同号正式文档或用来分配新编号，详见 [集成清单](../../docs/archive/2026-12-17/REMAINING_CODE_INTEGRATION.md)。

## 实施顺序与写入边界

以下是工作包及依赖，不是已执行任务清单。范围适合单一实现者顺序完成；若并行，须事先登记每个独立 worktree、分支、任务号及不重叠文件范围。

1. **需求与基线。** requirements-analyst 使用下一可用编号创建 REQ，引用本规格 FR/SC 和适用冻结条款，走现有批准流程，不预占或复用编号。纯工程改动可跳过物理 DES，在 REQ 说明无公式/数值设计变更。核对最新集成源码与本计划基线差异；候选若已被处理则重新评估。从核对后的 main 创建隔离实现分支，保留现有草稿、数据和其他任务产物。
2. **审计与索引。** 补齐六领域实际检查范围、候选调用关系与处置。创建 docs/CODE_INDEX.md 和只读检查器。每条包括职责、文件、入口用途、测试/命令、环境、状态及核对版本。检查器不能证明的定义和职责由代码核查补足，见 [索引契约](contracts/code-index.md)。
3. **C01。** 在未精简实现上先补并运行中文目录、CSV/清单/报告文件名场景；保留路径拒绝、已有输出、输入别名/硬链接及缺目录测试。再删除报告两个局部转换，替换四个调用表达式。公共转换、解析、校验和发布机制保持不变。运行 common.*、report.*、相关 CLI 回放及固定算例前后比较。
4. **C02。** 先补 test_cli_output.py，固定九处格式规则和八个命令的输出/退出码行为；再集中模块内纯格式函数。asdict、print、延迟导入、异常范围、三处字节预算及退出码原位保留。运行受影响设计研究测试，比较固定输入完整文本与数值。C01/C02 各自验证，可分别交付证据，不能把局部通过当作整体完成。
5. **集成与审核。** 同步索引、候选处置；当前源码重建后执行受影响集成测试、format-check、引用核对及十二项导航验收。simulation-reviewer 获取实际 diff/status（含未跟踪交付内容）；twin-validation-pm 形成适用证据卡。按真实模型身份标注独立性，不修无关历史问题或削弱门槛。
6. **交付。** delivery.md 对每个 SC 给出通过/失败/未运行及证据，C01/C02 记录维护点前后数量。必要验收未完成时不得宣称全功能完成。提交、推送和集成按后续授权执行；本次仅完成计划文档。

| 写入责任 | 后续范围 |
|---|---|
| requirements-analyst | 新编号 REQ，不改 PRD/ACCEPTANCE |
| cpp-implementer（一个登记实例） | C01/C02、相关测试、检查器及直接相关索引/审计/验证文档 |
| vehicle-lead | README 索引入口；状态更新只能依据证据草案 |
| build-runner | 构建目录和原始日志，不改源码 |
| simulation-reviewer / twin-validation-pm | 既有 REV/EVD 范围，独立性按实际执行报告 |

新增索引与 Spec Kit 交付文档是本编号需求的直接交付范围，须在任务登记中显式指定写者；本计划不自动扩大代理常驻权限。CMakeLists、公共头及 README 若必须修改，由登记的串行写者处理。

## 验证策略与停止条件

- [行为保持契约](contracts/behavior-preservation.md) 固定正常、边界与失败场景；同一组补充特征测试须先在未精简实现上通过。
- 每项绑定前后源版本/补丁、输入哈希、工具版本、构建选项、命令、退出码及产物。相关基线失败时停止该项验收，不能以历史通过代替。
- C01 固定 legacy/extended × electric/combustion 算例，CSV 全部列和全部样本前后字节一致，包含时间轴、能量与空单元格；固定输入/叶文件名时 manifest/HTML 精确一致。
- C02 比较实际输出文本、全部数值、状态与错误；特征测试固定时钟/路径。默认元数据排除清单为空，如完整运行确有非确定性字段，必须比较前逐字段登记且不得包含物理结果。
- 现有回放 1e-6 契约保持；仅回放通过不足以通过本功能的零差异门。
- 索引检查器核查结构和本地链接；符号及测试注册用源码/CTest 清单核对，不能以注释命中证明真实入口。
- format-check 必须退出 0；无关基线格式失败单列、整体门保持未通过，不自动全树格式化。
- 人类六项导航由真实开发者完成；缺参与者时 SC-003 未运行。AI 六项用新上下文，保留逐题答案。
- 错误语义、数值或资源归属变化时停止该增量并恢复其精简；不扩大容差、删断言或排除物理列。无安全候选时 SC-004 明确未完成。

## 需求与验收追溯

| 需求 | 设计/交付入口 | 最终证据 |
|---|---|---|
| FR-001—003 | research、后续 audit、C01—C06 处置 | 六领域范围、重复位置、等价性与风险；SC-001 |
| FR-004 | C01 公共函数复用、C02 私有格式函数 | 至少一项重复维护点归一且验证；SC-004 |
| FR-005—007 | 行为契约、前后基线、quickstart | 正常/边界/失败、精确数值及必要保护；SC-005/007 |
| FR-008—010 | 索引契约、检查器、导航试验 | 全部链接/入口及十二项任务；SC-002/003 |
| FR-011 | validation、delivery | 每项证据、处置与未解决问题；SC-006 |
| FR-012 | Constitution Check、编号/角色/环境门 | 冻结状态与来源保持，独立性分列；SC-007 |
| FR-013 | 当前仅规划产物 | 保留 specify 边界；本次单独授权 plan，实施未开始 |

## Complexity Tracking

无约束豁免。新增检查器直接服务 FR-010，只处理约定索引 Markdown 子集与本地引用；不解析 C++ AST、不执行文档命令、不产生第二份索引、不引入第三方解析器。超出此边界的需求另行论证。

## 本轮规划验证记录（2026-10-28）

- 六份规划产物已生成；102 个本地文档引用解析通过，无模板占位符残留；指南引用的八个既有 Python 测试模块均存在。
- quickstart 的七个 PowerShell 代码块通过本机 PowerShell Parser 语法检查，仅解析，未执行构建、测试或仿真。
- GPT-6.1 Sol/high 的需求角色完成只读可执行性检查；一项路径层级疑问经实际 Python Path 解析否定并撤回，无剩余具体问题。此检查不构成跨家族独立复核。
- before_plan/after_plan 检查均未发现 extensions.yml，因此没有需执行的扩展 hooks。tasks.md 尚未生成。
- main 与 origin/main 均为 57de3ecedf66a86b331868b6159a65a25f015322；tracked/staged diff 为空。新增规划位于既有未跟踪 specs 目录，未提交或推送；Spec Kit 文件和 Mean Results 原始数据保留。
- 运行基线、代码精简、索引成品、十二项导航、format-check 与最终独立把关均未执行，不计作本轮完成成果。
