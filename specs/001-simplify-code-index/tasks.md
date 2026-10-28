---
description: "数字汽车代码精简与代码索引的依赖有序实施任务"
---

# Tasks: 数字汽车项目代码精简与代码索引

**生成日期**：2026-10-28

**当前分支与规划基线**：main；57de3ecedf66a86b331868b6159a65a25f015322。任务执行前 T001 再核对源码，不把此编号视为永不变化的基线。

**输入**：[spec.md](spec.md)、[plan.md](plan.md)、[research.md](research.md)、[data-model.md](data-model.md)、[索引契约](contracts/code-index.md)、[行为保持契约](contracts/behavior-preservation.md)、[quickstart.md](quickstart.md)。

**阶段记录**：生成 tasks 时仅列出39项待办。2026-10-28 用户 continue 后完成只读一致性检查并进入实施；当前勾选只表示已取得实际证据的任务。C01 基线保护失败、人类导航与独立把关未完成，不修改产品科学验收状态。

**Tests**：规格 FR-007、SC-002—005 明确要求相关回归、零差异与导航验证，因此安排相应测试任务。数据模型中的实体是 Markdown 记录，不创建数据库或新的运行时模型。

**格式与路径**：所有实施任务使用 `- [ ] Tnnn [P?] [USn?] 描述及路径`；路径相对仓库根。列出的新文件仅为未来交付路径，不伪装为已存在的有效链接。

**[P] 语义**：表示同一就绪波次可并行的独立写入范围；必须先满足依赖表中的前置任务。默认由一个实施者串行推进。并行代码写入须按 AGENTS 使用独立 worktree、分支和输出目录；并行者不得共同改 audit.md、validation.md、CODE_INDEX.md 或中央 CMake。

**状态原则**：工具/人类参与/复核能力不足时记录 fail/not_run 和原因，对应验收任务不勾选；其他已满足依赖的任务可继续。正式 REQ/REV/EVD 编号在执行时分配，不预占，归档的同号文档不构成批准。

## 任务总览

| 范围 | 数量 | 任务 |
|---|---:|---|
| Setup | 3 | T001—T003 |
| Foundational | 3 | T004—T006 |
| US1 / P1 | 5 | T007—T011 |
| US2 / P1 | 9 | T012—T020 |
| US3 / P2 | 11 | T021—T031 |
| US4 / P2 | 4 | T032—T035 |
| Polish | 4 | T036—T039 |
| 合计 | 39 | 12 项带 [P]，其余含共用文件写入/汇总/把关 |

## Phase 1: Setup — 上下文与工作区

目标：绑定真实源码、保留用户资产并准备隔离执行位置。已有工程不重复初始化，不安装新依赖，不清理原始数据。

- [X] T001 核对当前 main 与计划基线 57de3ecedf66a86b331868b6159a65a25f015322 的差异，在 `specs/001-simplify-code-index/validation.md` 建立源码/工作树清单；列明 `.specify/feature.json`、本功能草稿及 `car-data/Mean Results/` 的保留范围，候选或测试已变化时先更新 `specs/001-simplify-code-index/research.md` 和 `specs/001-simplify-code-index/plan.md` 的依据，不覆盖他人改动。

- [X] T002 依据 `docs/ENVIRONMENT.md`、`CMakePresets.json` 和 `tools/versions.json` 核实 Python/CMake/CTest/Ninja/编译器/format 工具的路径与版本，将可用/缺失及构建机入口写入 `specs/001-simplify-code-index/validation.md`；Qt、Chrono、CFD 与 MCP live 单列可选条件，不使用 PATH 中未知版本或历史二进制冒充已就绪。

- [X] T003 从 T001 核对后的 main 创建隔离实施分支/worktree，将本功能的 spec/plan/research/data-model/contracts/quickstart/tasks 输入按白名单提供给新工作树并核对哈希，在 `specs/001-simplify-code-index/validation.md` 登记实际根目录与分支；需要 Spec Kit 上下文时仅同步必要的 `.specify/feature.json`、模板和脚本，不复制原始数据、旧 build 或他人输出。

**检查点：基线/环境现状及工作树位置可追溯；缺工具被明确记录，不冒充已可构建。**

## Phase 2: Foundational — 共用前置条件

目标：补正式编号需求、单写者登记及证据格式。T004—T006 完成后才能进入各故事。这里要求环境现状明确，不要求为了只读 US1/US2 先安装整套 SDK；C01/C02 的运行门由 T021—T025 满足。

- [X] T004 由 requirements-analyst 按 `docs/requirements/TEMPLATE.md` 生成本功能正式编号 REQ，扫描 canonical `docs/requirements/` 分配不复用的下一编号，并把最终文件路径及 vehicle-lead 的批准记录写入 `specs/001-simplify-code-index/validation.md`；引用本规格 FR/SC 与现有冻结条款，不把归档同号文档当批准依据；注明纯工程精简跳过物理 DES 的理由，不改 PRD/ACCEPTANCE 门槛。

- [X] T005 在 `specs/001-simplify-code-index/validation.md` 登记实现者、文档写者、build-runner、复核/证据角色及各自 worktree、任务号、文件和输出目录；明确 `CMakeLists.txt`、`include/vehicle/common/io.hpp`、`docs/CODE_INDEX.md`、`README.md` 的串行写者，按 `docs/MODEL_ROUTING.md` 核实实际模型/effort；未登记不得并行写，DeepSeek 账号不可用不能静默退为同族最终把关。

- [X] T006 在 `specs/001-simplify-code-index/validation.md` 建立 VerificationRecord 记录格式并固定 `specs/001-simplify-code-index/contracts/behavior-preservation.md` 的结果集合；逐字段沿用原文：id/candidate_ids“唯一记录号与受影响候选”，baseline/candidate“提交号、补丁哈希、受影响文件和输入哈希”，environment“OS、工具版本、构建选项、二进制哈希、工作目录”，scenario/command“正常、边界、失败、数值或导航；实际命令和预期”，actual/artifacts“退出码、断言、stdout/stderr、原始结果位置”，comparison“比较字段/样本数、差异数、事先登记元数据排除清单”，result/reason“pass、fail、not_run；原因不得缺失”；排除清单默认为空，零发现用例不算 pass。

**检查点：批准的编号需求、明确的文件归属和 VerificationRecord 格式齐备。宪章仍为模板，按现行 AGENTS/项目契约约束执行，不在本功能补写宪章。**

## Phase 3: User Story 1 — 根据证据确定精简范围（P1，建议 MVP）

目标：形成六领域范围和有出处的候选处置，先提供不依赖代码修改的维护决策依据。

独立验收：只审 audit.md 及源码引用即可核对 SC-001；六领域均有范围/结论，每个候选具备完整字段，重复项至少两处，未确认项不标可安全删除。这里是文档/源码核查，不新增与实现镜像的测试。

- [X] T007 [US1] 在 `specs/001-simplify-code-index/audit.md` 建立 ScopeRecord：domain“六个值之一：仿真核心、应用层、适配器、界面、数据处理、测试”，source_revision“完整提交号；工作树有改动时另附补丁/文件哈希”，included_paths“实际检查的文件或模块，不能用目录存在冒充全目录已审计”，exclusions“外部依赖、生成文件、历史归档、原始数据及排除理由”，findings「候选 ID 列表，或“未发现可确认候选”及依据」，gaps“未读范围、不可用环境、缺失测试；不得留成无说明空白”；恰好六个领域范围记录，跨领域文件分别说明职责。

- [X] T008 [US1] 在 `specs/001-simplify-code-index/audit.md` 建立 C01—C06 候选条目并核对实际引用，Candidate 字段按原文：id/category“功能内 C01 等唯一 ID；重复逻辑、过长函数或职责混杂”，locations“文件、符号、基线行号；重复候选至少两处”，evidence/callers“代码证据及真实调用/数据流”，semantic_comparison“输入输出、边界、错误、状态、线程、生命周期、物理含义逐项对照；不适用也说明理由”，proposed_scope/benefit“精确文件和改动范围，维护点减少依据”，risk/required_checks“风险、现有测试、缺失测试和所需环境”，disposition“可实施、保留、待确认”，execution_status“未开始、实施中、待验证、验证失败、已验证”，reason/verification_ids“处置理由和验证记录引用”。

- [X] T009 [US1] 逐项复查 `src/experiment_report.cpp` 与 `src/common/io.cpp` 的 C01 两组转换/四个调用，以及 `tools/design_study/cli.py` 的 C02 九个格式调用，填充 `specs/001-simplify-code-index/audit.md` 的输入输出/错误/所有权与精确修改白名单；明确 C01 不移动路径与发布保护、C02 不移动 asdict/print/预算/异常范围，源码等价只能支持可实施，不能标已验证。

- [X] T010 [US1] 完成六领域其余已登记范围的只读检查并更新 `specs/001-simplify-code-index/audit.md`：保留 `src/manifest.cpp` 与 `adapters/dynamic/strict_json.cpp` 的不同 quote 语义；记录 `src/desktop.cpp`、`tools/cfd/job.py` 的实际职责障碍与缺证据；核对 `tools/cfd/quality.py`/build_aeromap.py 的验证差异；补 `include/vehicle/neutral_body.hpp`、`src/geometry_export.cpp`、`tools/body_geometry/package.py` 及测试范围，已在 main 完成的共享几何抽取不得计作本轮收益。

- [X] T011 [US1] 逐条打开 `specs/001-simplify-code-index/audit.md` 的文件/符号/调用和测试出处，核对六领域结论与所有 Candidate 字段，向 `specs/001-simplify-code-index/validation.md` 记录 SC-001 的检查结果；无候选或缺少覆盖的领域明确写原因，不按行数、名称或未找到静态引用删除代码。

**检查点：US1 可作为独立 MVP 交付。C01/C02 的“可实施”不代表运行验证完成；C03—C06 不进入本轮重构。**

## Phase 4: User Story 2 — 从功能定位实现与测试（P1）

目标：交付单入口 Markdown 索引、只读检查器和可复核的导航结果。

独立验收：SC-002 的所有有效链接/声明入口核对通过，并按 SC-003 完成真实开发者六题与新上下文 AI 六题，合计十二题全部正确。结构检查与符号/职责核查均需完成。

顺序：新检查器的契约测试 T012 先于实现 T014；索引写作 T013 可与测试设计并行。导航等待不阻塞满足自身依赖的 US3。

- [X] T012 [P] [US2] 先在 `tests/test_code_index.py` 编写索引检查器契约测试：合法六领域、显式测试缺失、零条目/缺领域/重复 ID/缺字段、坏链接/锚点、中文/空格/百分号路径、大小写错误、仓外链接/符号链接、不支持语法、读取/编码/参数错误；断言退出 0/1/2、诊断定位及不写文件/不执行嵌入命令，使用临时夹具并记录新检查器尚不存在时的预期失败。

- [X] T013 [P] [US2] 按 `specs/001-simplify-code-index/contracts/code-index.md` 创建 `docs/CODE_INDEX.md`，覆盖六领域及最新几何链；IndexEntry 字段逐项沿用：“稳定唯一 ID、所属领域及真实模块名”“明确用途及边界，不推测能力”“文档相对路径链接；主要文件需具体到文件”“文件中的符号、用途；不得只列无出处名称”“测试文件、注册名或 unittest 入口；缺失显式标记”“平台、构建选项、可选依赖及是否要求原生窗口”“已实现、独立原型、计划项或待确认；与测试状态分开”“代码/注册依据、核对源码版本；不是运行通过证明”；使用约定三级条目和固定字段，ID 用六领域前缀加数字，计划路径只用纯文本。

- [X] T014 [US2] 实现 `tools/check_code_index.py` 的只读标准库 CLI，接受 --index，从脚本解析仓库根、按调用目录解析参数且按索引目录解析链接；验证六领域、唯一 ID/字段、仓内准确大小写路径、百分号解码和显式 ASCII 锚点，按契约返回 0/1/2 与条目/覆盖统计；未知格式明确报错，外部 URL 不访问，不做 AST/符号正确性推断；使 `tests/test_code_index.py` 的反例和合法夹具均符合预期。

- [X] T015 [US2] 对 `docs/CODE_INDEX.md` 运行检查器，并逐项核实符号定义、职责、CMake foreach 展开注册和 unittest 入口；在可用环境交叉核对 CTest -N，环境不可用如实标注而不伪造运行结论；将全部链接/入口核对与覆盖分母记入 `specs/001-simplify-code-index/validation.md`，不以注释字符串命中代替定义，满足 SC-002。

- [X] T016 [US2] 按 `specs/001-simplify-code-index/quickstart.md` 第 5 节创建十二题于 `specs/001-simplify-code-index/navigation/questions.md`，将事先源码核对的答案单独写入 `specs/001-simplify-code-index/navigation/reference-answers.md`；NavigationTrial 保留“任务 ID、领域、参与者类型（human/AI）、问题、预先核对的参考答案、实际答案、起止记录、索引版本、判定及证据”，遵循“十二项分别覆盖六领域 × 两类参与者；正确答案含职责、实现入口和测试入口或明确缺失状态”。

- [ ] T017 [P] [US2] 请真实开发者只根据 `docs/CODE_INDEX.md` 与题目完成六领域各一题，将逐题实际回答/参与者/时间/索引版本保存到 `specs/001-simplify-code-index/navigation/human-results.md`；严格遵守“没有真实 human 结果时保持 not_run，AI 不可代填”，缺参与者时本任务保持未完成并记录原因。

- [X] T018 [P] [US2] 使用未接触参考答案的新 AI 上下文，仅提供 `docs/CODE_INDEX.md` 与六个 AI 题目，完成六领域导航，将逐题原答案、模型身份/时间/索引版本保存到 `specs/001-simplify-code-index/navigation/ai-results.md`；“参考答案与题目分开保存，执行时只给索引入口与问题；两个参与者均可按索引打开源文件核对”。

- [ ] T019 [US2] 对照 `specs/001-simplify-code-index/navigation/reference-answers.md` 逐题评判 human-results.md 与 ai-results.md，将职责/实现/测试三项判定和总计写入 `specs/001-simplify-code-index/validation.md`；十二题全部正确才通过 SC-003，缺失、错误或未参与不能按通过计数，修订索引后受影响题需重验。

- [X] T020 [US2] 由 vehicle-lead 在 `README.md` 的开发导航位置加入指向 `docs/CODE_INDEX.md` 的单一入口，核对相对链接，不改变产品完成度、科学状态或战略；此项仅依赖已核对索引，不因等待人类导航而阻塞。

**检查点：索引可先交付使用，但没有真实 human 结果时 US2 的完整验收仍未完成；缺失标记不等于测试执行成功。**

## Phase 5: User Story 3 — 保持行为的最小精简（P2）

目标：分别完成 C01 公共路径转换复用与 C02 模块内 JSON 格式集中。

独立验收：对每项比较同环境基线与候选，相关正常/边界/失败测试通过、所有预先固定的确定性数值差异为零且维护点真实减少（SC-004/005/007）。至少一项满足 SC-004 的最低条件；本计划选择的两项均须有最终处置，单项成功不意味着全部计划完成。

顺序：T022/T023 是既有行为的特征测试，必须先在未精简实现上通过 T024/T025，再改产品代码。不能把新功能测试的“先失败”要求错误套成改变旧行为；测试需能捕捉契约变化且预期不由待测实现生成。

- [X] T021 [US3] 在 `specs/001-simplify-code-index/validation.md` 固定 C01/C02 基线/候选源版本、测试补丁、同环境工具链与 `specs/001-simplify-code-index/quickstart.md` 命令参数；由构建机满足登记工具条件，必要安装只能沿用已核实入口/版本，核对 CLANG_FORMAT_EXE、V: 归属及实际测试注册；为 C01/C02 分配独立 build/feature-001-evidence 输出目录，任何缺项阻止相应运行门，不借用历史绿灯。

- [X] T022 [P] [US3] 在 `tests/experiment_report_tests.cpp` 的现有报告分支补 Unicode/空格目录、CSV/manifest/report 叶文件名的真实读写/展示场景与固定输出特征，保留 paths/output/哈希/大小/schema/escaping 等拒绝与 no-clobber 检查；优先复用 CMake 已注册案例，禁止更改 `src/experiment_report.cpp` 行为来迎合特征测试。

- [X] T023 [P] [US3] 新增 `tests/design_study/test_cli_output.py`，覆盖 plan_document 与八个格式调用命令的原文本/退出码/异常，含 Unicode、控制字符、空容器、负零、NaN/±Inf，三种预算的等于/超过上限及失败无成功 stdout；预期值手写或封存旧输出，不能由待测 helper 生成；受控依赖只隔离非确定性，保留真实 report/bundle/definition 等 fixture 覆盖。

- [ ] T024 [P] [US3] 由 build-runner 在未精简 C01 的基线中使用 T022 的同一测试补丁执行 `specs/001-simplify-code-index/quickstart.md` 第 2/3 节，封存 common/report/cli/grade/映射/partial replay 及 scene.body_master_patches 的实际结果、四个 0.1 s/0.001 s 算例的 12 个 CSV/manifest/HTML 原件和哈希至 `build/feature-001-evidence/c01-baseline/`；符号链接未触达须明示，相关失败时不能进入 C01 精简。

- [X] T025 [P] [US3] 由 build-runner 在未精简 C02 的基线使用 T023 同一测试补丁执行 `specs/001-simplify-code-index/quickstart.md` 第 4 节，完整 design_study unittest 发现须包括新特征与真实 fixture，并显式设置安装集成所需环境变量；封存所有原文本/数值/状态、测试数量、skip 和失败原件到 `build/feature-001-evidence/c02-baseline/`，不可用的安装集成记 not_run，不算基线通过。

- [ ] T026 [P] [US3] 仅在 `src/experiment_report.cpp` 用现有 common::pathUtf8/common::utf8Path 替换四个调用表达式并移除 utf8/fromUtf8 两个局部函数；`src/common/io.cpp`、公共 API、裸文件名/canonical/哈希/大小/硬链接/no-clobber/异常顺序保持不变，不新建公共库；独立分支先完成自身基线，集成者按 T030 同步索引后才能交付该增量。

- [X] T027 [P] [US3] 仅在 `tools/design_study/cli.py` 增加模块内私有纯格式函数，集中九处 ensure_ascii=True、sort_keys=True、allow_nan=False、indent=2；返回字符串、不加换行、不打印、不搬 asdict/延迟导入/三个预算/退出码/异常捕获；run/template/validate/错误紧凑输出及 canonical/持久化编码不变，按 T030 同步索引后交付。

- [ ] T028 [P] [US3] 在 C01 候选上重跑与 T024 相同测试/输入并将原件保存到 `build/feature-001-evidence/c01-candidate/`；按 `specs/001-simplify-code-index/quickstart.md` 精确比较两侧 12 个产物，CSV 全列/全时序、manifest/HTML 字节差异必须为零，既有 1e-6 replay 通过不足以代替；保留原诊断和用户文件保护证据，失败不得扩大容差。

- [X] T029 [P] [US3] 在 C02 候选上重跑与 T025 相同的新特征和完整 design_study 测试，将文本/数值/状态及零差异比较保存到 `build/feature-001-evidence/c02-candidate/`；核对发现数量、预算等于/超限、原异常/退出码、真实 fixture、安装集成和 skip，任何必要项失败/not_run 均不算验证完成。

- [ ] T030 [US3] 在独立增量合入集成分支时由登记的唯一写者同步 `docs/CODE_INDEX.md` 的报告公共路径入口及 CLI 私有格式入口，检查新符号/路径/测试并刷新 `specs/001-simplify-code-index/validation.md` 的版本与补丁引用；无索引修改时也记录核对依据，禁止交付仍把已删除局部符号当有效入口的增量。

- [ ] T031 [US3] 将两组前后证据汇入 `specs/001-simplify-code-index/validation.md`，更新 `specs/001-simplify-code-index/audit.md` 的候选执行状态、维护点数量及验证引用：C01 两套转换归一，C02 九处策略归一；至少一项有真实行为保持证据才满足 SC-004，所有已实施项均须满足 SC-005/007；独立把关尚未执行时明确待最终复核，不把仅回归通过标为整体已完成。

**检查点：每项有绑定版本的前后原件、零差异及保护证据；等待集成/复核的状态独立记录。发现数值、错误或生命周期变化时停止该项，不扩容差或删断言。**

## Phase 6: User Story 4 — 审核成果与剩余问题（P2）

目标：负责人可从交付说明判断实际改动、验证范围和剩余事项。

独立验收：将 delivery.md 每个结论追溯到候选、实际差异与验证记录（SC-006）；包括失败/未运行也必须准确完整。文档的可审核性可以单独验收，它不代替 US2/US3 或最后两道把关。

- [ ] T032 [US4] 创建 `specs/001-simplify-code-index/delivery.md` 的 DeliveryConclusion，字段原文完整保留：“交付源码版本、候选处置汇总、真实维护点减少、索引覆盖、SC-001—007 分项状态、验证引用、独立复核状态、科学状态和未解决事项/负责人/下一步”；先记录当前真实状态，尚未到来的集成和把关不得预填通过。

- [ ] T033 [US4] 对照实际 src/tools/tests diff 与 `specs/001-simplify-code-index/audit.md`，在 `specs/001-simplify-code-index/delivery.md` 逐项列 C01/C02 改动/收益及 C03—C06 保留/待确认原因，单列 main 已有的共享几何成果，核对变更白名单、接口/公式/来源/冻结门槛零变化和未被删除的必要保护。

- [ ] T034 [US4] 从 `specs/001-simplify-code-index/validation.md` 和 navigation/ 实际记录整理 `specs/001-simplify-code-index/delivery.md` 的失败、not_run、环境/人类参与/独立模型限制及负责人/下一步；按 SC-001—007 逐项判定，缺导航结果时 SC-003 未运行，禁止将同族研究、历史测试、文档检查或索引成功代替精简/科学完成。

- [ ] T035 [US4] 独立逐项追溯 `specs/001-simplify-code-index/delivery.md` 的结论到 audit/validation、原始产物和实际源码版本，核对每个实施项有前后证据、每个未实施项有原因；将交付文档可审核性检查写入 `specs/001-simplify-code-index/validation.md`，此项可判文档诚实完整，但不得把未完成的 SC 或把关自动改成通过。

**检查点：交付说明不夸大完成度，缺失的人类导航、运行环境或跨家族复核均保持明确状态。最终集成与把关结论在 T039 回填。**

## Phase 7: Polish — 最终集成、复核与交付

目标：在最终集成版本完成共用质量门并更新最终交付状态。不安排无关清理、架构重写或性能优化。

- [ ] T036 在最终集成源码上按 `specs/001-simplify-code-index/quickstart.md` 执行一次 headless CTest 全集、format-check、索引检查/反例及全部条目符号/测试核对，将源码/二进制/工具绑定和真实结果写入 `specs/001-simplify-code-index/validation.md`；同源码已有完整 Python 证据可引用，只有源码/条件变化才重跑；索引变化使旧导航失效时重做受影响题，格式/基线失败不弱化测试或全仓重排。

- [ ] T037 按 `docs/AGENT_AUTOREVIEW.md` 由不同于设计/实现家族的 simulation-reviewer 审核最终实际 git diff/status（含本功能未跟踪内容）、T036 证据和约束，生成下一可用编号 REV 于 `docs/reviews/` 并在 `specs/001-simplify-code-index/validation.md` 登记实际模型/输入版本与问题处置；模型不可用则本任务未完成并注明未经独立复核，不能用 GPT 研究替代；有修复须重跑受影响验证并复核新版本。

- [ ] T038 由 twin-validation-pm 按 `docs/evidence/TEMPLATE.md` 在 `docs/evidence/` 生成下一可用编号证据卡，将实际路径与输入版本写入 `specs/001-simplify-code-index/validation.md`；按 `docs/MODEL_ROUTING.md` 如实记录家族独立性及“两关同族”限制，工程证据不能改变科学状态或对外精度结论，条件不满足不得虚报关卡完成。

- [ ] T039 依据全部实际证据更新 `specs/001-simplify-code-index/delivery.md` 与 `specs/001-simplify-code-index/tasks.md` 的完成状态，核对 US2 导航、最终 REV/EVD、冻结文件和输入来源；未完成项保留未勾选及原因，全部必要验收满足才声明功能完成。整理本功能可审阅 diff 和提交范围，`car-data/Mean Results/`、SDK、日志/生成物和其他草稿不得混入；提交/推送/合并按届时授权处理，不把本次任务生成视为执行授权。

**检查点：全部必要验收及复核按现行规则满足才宣称本功能完成；任何未满足项保留未勾选，不能靠 tasks.md 全选制造完成。**

## Dependencies & Execution Order

任务编号表示建议阅读/串行顺序；实际调度以以下前置关系为准。不能因 T017 等待人类输入而阻断已满足前置的 T020/T021；最终完成仍要求 T019。

| 任务 | 直接前置 | 说明 |
|---|---|---|
| T001 | 无 | 单写者执行 |
| T002 | T001 | 单写者执行 |
| T003 | T002 | 单写者执行 |
| T004 | T003 | 单写者执行 |
| T005 | T004 | 单写者执行 |
| T006 | T005 | 单写者执行 |
| T007 | T006 | 单写者执行 |
| T008 | T007 | 单写者执行 |
| T009 | T008 | 单写者执行 |
| T010 | T009 | 单写者执行 |
| T011 | T010 | 单写者执行 |
| T012 | T011 | 前置满足后可在登记的独立文件/输出范围并行 |
| T013 | T011 | 前置满足后可在登记的独立文件/输出范围并行 |
| T014 | T012 | 单写者执行 |
| T015 | T013, T014 | 单写者执行 |
| T016 | T015 | 单写者执行 |
| T017 | T016 | 前置满足后可在登记的独立文件/输出范围并行 |
| T018 | T016 | 前置满足后可在登记的独立文件/输出范围并行 |
| T019 | T017, T018 | 单写者执行 |
| T020 | T015 | 单写者执行 |
| T021 | T011 | 单写者执行 |
| T022 | T021 | 前置满足后可在登记的独立文件/输出范围并行 |
| T023 | T021 | 前置满足后可在登记的独立文件/输出范围并行 |
| T024 | T022 | 前置满足后可在登记的独立文件/输出范围并行 |
| T025 | T023 | 前置满足后可在登记的独立文件/输出范围并行 |
| T026 | T024 | 前置满足后可在登记的独立文件/输出范围并行 |
| T027 | T025 | 前置满足后可在登记的独立文件/输出范围并行 |
| T028 | T026 | 前置满足后可在登记的独立文件/输出范围并行 |
| T029 | T027 | 前置满足后可在登记的独立文件/输出范围并行 |
| T030 | T028, T029, T015 | 单写者执行 |
| T031 | T030 | 单写者执行 |
| T032 | T031, T020 | 单写者执行 |
| T033 | T032 | 单写者执行 |
| T034 | T033 | 单写者执行 |
| T035 | T034 | 单写者执行 |
| T036 | T035 | 单写者执行 |
| T037 | T036 | 单写者执行 |
| T038 | T037 | 单写者执行 |
| T039 | T019, T038 | 单写者执行 |

### 用户故事依赖图

~~~mermaid
flowchart TD
  Setup[Setup T001-T003] --> Foundation[Foundation T004-T006]
  Foundation --> US1[US1 候选审计 T007-T011]
  US1 --> Index[US2 索引和检查器 T012-T016]
  Index --> Nav[US2 人类与AI导航 T017-T019]
  Index --> Readme[US2 README T020]
  US1 --> US3[US3 两项独立精简 T021-T029]
  Index --> Sync[索引同步 T030]
  US3 --> Sync
  Sync --> Evidence[US3 证据汇总 T031]
  Evidence --> US4[US4 交付说明 T032-T035]
  Readme --> US4
  US4 --> Gates[最终集成与把关 T036-T038]
  Gates --> Final[最终交付 T039]
  Nav --> Final
~~~

US2 依赖 US1 的实际模块/候选范围；US3 仅需 US1 的候选确认及自己的基线门，不需等待人类导航。T030 为共享索引的串行集成点，前后写者必须交接。US4 可记录尚未通过的导航/复核状态；最终完整功能依赖所有必要证据。

### 每个用户故事的并行示例

| 故事 | 可执行安排 | 串行边界 |
|---|---|---|
| US1 | 同一任务内可并行只读搜索 src/include 与 adapters/tools/tests，结果由同一审计写者落盘 | T007—T011 均写 audit/validation，因此不标 [P]、不并行写 |
| US2 | T011 后 T012 测试夹具与 T013 索引文档分开写；T016 后 T017 人类与 T018 AI 结果写各自文件 | T014 等 T012；T015 合并核查；T019 统一评分 |
| US3 | T021 后 C01 链 T022→T024→T026→T028 与 C02 链 T023→T025→T027→T029 可在两个登记工作树并行 | 每条链先旧实现特征通过再精简；T030/T031 串行合入、同步索引与证据 |
| US4 | 可并行只读核对 diff、原件和候选出处 | T032—T035 共写 delivery/validation，故无并行写任务；REV 与 EVD 也按输入依赖串行 |

C01/C02 并行时各从同一核对基线建立工作树、独占自己的测试和源码，保留独立原始证据；公共索引由集成者在每个交付增量合入时同步。不得在共享 build 目录同时配置/运行，不得覆盖另一个实例的补丁。没有满足这些条件则采用编号顺序串行执行。

## 实体、契约与验收映射

| 来源 | 对应任务 | 验收覆盖 |
|---|---|---|
| ScopeRecord / Candidate | T007—T011、T031、T033 | FR-001—004；SC-001/004 |
| IndexEntry / 索引接口契约 | T012—T015、T020、T030、T036 | FR-008—010；SC-002 |
| NavigationTrial | T016—T019、T036、T039 | SC-003；真实人类与 AI 分列 |
| VerificationRecord / 行为保持契约 | T006、T021—T031、T036 | FR-005—007；SC-005/007 |
| DeliveryConclusion | T032—T039 | FR-011；SC-006，全 SC 汇总 |
| 编号、角色、工具与冻结规则 | T001—T006、T037—T039 | FR-012；工程/科学状态分开 |
| 阶段边界 | 本文生成说明 | FR-013 保留历史阶段边界，当前不实施 |

## Implementation Strategy

### MVP：先交付 US1

完成 T001—T011，即交付有真实位置、六领域覆盖、语义对照和候选处置的 audit.md。其验收无需先构建 C++；T002 的缺工具记录不能冒充运行通过。这个 MVP 解决维护者如何安全选择范围的问题，不宣称已交付代码索引或精简成果。

### 增量交付

1. US1 审计先交付。
2. US2 索引/检查器可单独发布供使用；人类导航未完成时保持完整验收待办。
3. C01/C02 各完成特征基线→最小改动→同条件验证，与索引同步形成可审阅增量；不因源码短就跳过错误/保存路径。
4. US4 整理证据与未解决项，最终做一次集成检查及适用复核，更新 SC 分项结论。没有新改动/失败/未解决风险不机械重跑相同大套件。
5. 只有实际结果符合条件才更新复选框。当前任务生成不运行任何上述任务，不自动提交、推送或合并。

### 角色与未解决条件

正式 REQ 由 requirements-analyst 编写，README 由 vehicle-lead 修改；实现和直接相关文档按登记范围交给 cpp-implementer，build-runner 只产出原始结果。REV/EVD 使用现行角色及模型路由；当前已知 ChatGPT 账号拒绝 DeepSeek profile，执行前必须核实实际能力，不能以同家族替代或用角色名伪装独立性。两关同族限制和未经独立复核状态按现行 MODEL_ROUTING 记录。

工具链、原始证据或真实人类参与缺失时保留具体原因与后续动作，先完成其他可独立工作；冻结门槛、来源、数学/物理公式、保护行为和 C03—C06 保留边界始终不变。原始数据、厂家 CAD、旧实验产物和无关任务均不进入精简提交范围。
