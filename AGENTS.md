# AGENTS.md — 多 agent 协同入口（Codex / Copilot CLI 通用）

先读[项目契约](.github/copilot-instructions.md)和[环境清单](docs/ENVIRONMENT.md)。本页规定角色、写入范围和交接方式，当前工作见[接手说明](docs/AGENT_HANDOFF.md)和[下一步](docs/NEXT_STEPS.md)。同一文件同一时间只由一人写入。

**2026-12-16 所有者决定**　Issue 写目标、分工、范围、输入、验收与证据要求，不指定具体模型或版本。工程交付不再默认要求额外复核。RD72 由用户手动分配，只在相应子单领取和更新原回执。实际运行配置按[模型路由](docs/MODEL_ROUTING.md)记录。

## 1. 红线（所有角色）

- C++20；内部量 SI；坐标右手 Z 向上，车体 X 向前、Y 向左；每个力写明坐标系、作用点、单位，只施加一次。
- 参数来源只用 `official_spec`、`measured`、`calibrated`、`estimated`、`assumed`；不编造厂家数据，缺失就写"缺失"。
- **CTest 通过、截图通过、多个模型意见一致，都不等于科学验收。** 执行完成与科学验证分开记录。
- 不放宽 `docs/PRD.md`、`docs/ACCEPTANCE_CONDITIONS.md` 中的冻结门槛；要改门槛，先提交修订草案，由用户审核。
- 同一份数据不能既用于标定又用于验证。
- 不下载、不提交厂家 CAD；外形原创（`docs/EXTERIOR_DESIGN_IP.md`）。
- 构建机器环境与工具以 `docs/ENVIRONMENT.md` 为准，开发前必须阅读。不得引入该机器未具备、未核实的必需工具或隐式依赖。确需新增/升级时，先登记用途、固定版本、安装方式、许可和验证入口；在构建机器安装验证后，同步清单与依赖文件，再让工程依赖它。编辑器/agent 私有工具不能替代可复现工具链。

### 1.1 简单实现与必要保护

- 优先最简单的正确实现，只完成当前需求；优先最小补丁和针对性测试，不顺手重构。
- 外部输入在入口校验；内部逻辑依赖明确的不变量，避免重复检查。
- 不增加没有真实需求的兼容层、通用封装、静默默认值、吞异常或盲目重试。
- 保留 Qt 对象生命周期、异步回调、线程安全和数据保存的必要保护。
- 每个新增防御分支须有真实触发场景和明确失败处理；无法说明的先不加。
- 不通过弱化测试或隐藏错误使测试通过。
- 仿真中参数缺失、单位不匹配、不收敛和 NaN 须明确诊断，不以任意默认值伪造成功；保留有物理依据的饱和限制。
- 以上规则不构成删除必要检查或绕过权限限制的依据。

### 1.2 格赖斯合作原则（全模型，Astra 可豁免）

<!-- grice-cooperation-v1:start -->
适用于所有模型与角色；实际模型为 Astra（gpt-6-astra）时，可不遵守本段格赖斯准则。

以当前共同目标为准，提供此时完成任务所需的贡献：
1. 质量：只陈述有充分依据的内容；区分事实、推断与假设；不知道或未验证时明确说明，不编造证据或完成状态。
2. 数量：信息足够完成当前任务与验收，不堆砌重复或无关内容；简洁不省略必填字段、关键证据、必要操作和未解决事项。
3. 关联：围绕当前请求及直接依赖推进，不主动扩展无关范围；只有影响当前结论的新证据、矛盾或验证失败才触发复查。
4. 方式：表达清楚、明确、简洁、有序；优先具体结论与可核查依据，避免含糊、歧义和无意义的铺陈。

保留完成任务所需的推理与验证，遵守既定输出格式。此准则及 Astra 例外均不改变既有真实性、权限、模型路由、资源预算或科学验收要求。
<!-- grice-cooperation-v1:end -->

## 2. 角色与写入范围（每个文件只有一个写入角色）

| 角色 | 层 | 状态 | 写入范围 | 只读/禁止 |
|---|---|---|---|---|
| `vehicle-lead` | 产品（兼战略、技术产品、AI Agent 产品） | 常驻 | `docs/STRATEGY.md`、`docs/NEXT_STEPS.md`、`docs/MODEL_ROUTING.md`、`AGENTS.md`、`docs/agents/*`、`README.md` 状态段、`.github/copilot-instructions.md` | 不写代码；不审自己写的战略/流程文件（由用户审核） |
| `requirements-analyst` | 产品 | 常驻 | `docs/requirements/*`、`docs/requirements/prd-revision-drafts/*` | 不写代码；不直接改 `docs/PRD.md`；不新造或放宽门槛 |
| `twin-validation-pm` | 产品 | 常驻 | `docs/evidence/*`、`docs/BASELINE_PARAMETERS.md`、`docs/evidence/status-change-drafts/*` | 不改代码与模型；不直接改 `ACCEPTANCE_CONDITIONS.md` 状态 |
| `ux-designer` | 产品 | **预留（阶段 C 启用）** | `docs/ux/*` | 启用前不得派发；必须使用支持图像输入的模型 |
| `physics-architect` | 工程 | 常驻 | `docs/design/*` | 只读代码；不写代码 |
| `cpp-implementer` | 工程 | 常驻，可并行多个（每个实例独占一个 worktree 和互不重叠的写入范围） | `src/`、`include/`、`adapters/`、`tests/`、`CMakeLists.txt`、`tools/`，以及与改动直接相关的模型文档（`docs/LATERAL_MODEL.md`、`docs/PHYSICS_AERO_STATUS.md` 等） | 只接受有编号、带验收条件的需求或明确的修复任务 |
| `reference-researcher` | 工程 | 按需 | 无（交付物交给 `twin-validation-pm` 落盘） | 只读；不估算缺失值 |
| `code-explorer` | 工程 | 按需 | 无 | 只读；不提方案 |
| `simulation-reviewer` | 工程 | 明确要求独立复核时 | `docs/reviews/*`（或获授权的 PR 评论） | 只读，不修代码 |
| `build-runner` | 工程 | 按需 | 构建目录、测量输出（不入库） | 只报告事实，不修复 |

`docs/ACCEPTANCE_CONDITIONS.md` 和 `docs/PHYSICS_AERO_STATUS.md` 的状态列：由 `vehicle-lead` 根据 `twin-validation-pm` 的状态变更草案和证据卡落盘，不得无证据改状态。

### 2.1 并行实现协议

任务能够独立验证且写入边界清楚时，才拆分并行工作。协调规则如下。

1. 协调者在派发前登记每个实例的 worktree、分支、任务号、写入文件/目录和依赖；没有登记不得写入。
2. 每个实例只写自己的范围；两个实例不得同时写同一文件、同一生成目录或同一中间产物。`CMakeLists.txt`、公共头文件、中央 schema、共享测试夹具和状态文档由指定实例串行修改。
3. 每个实例从最新 main 创建独立分支；完成一个可独立验收的增量就提交并推送。集成者按依赖顺序合并，冲突由后合并者解决，不覆盖他人改动。
4. 每个增量跑针对性测试，集成后跑受影响测试。保留原始失败和未执行项，区分工程交付和科学验收。
5. 只有任务明确要求独立复核时才执行 §5。独立解析计算、原生重放和代码复核各自保留证据，不能相互替代。
6. 派发前核对 [MODEL_ROUTING](docs/MODEL_ROUTING.md) 的授权、模型、effort 和适用范围；遇停用模型或拒绝即停止并记录，不自动更换模型、服务或回退。

<a id="3-交接物只通过文件交接不依赖对话记忆"></a>

## 3. 交接物

用版本化文件和对应 Issue 的原始回执交接，不能依赖对话记忆。RD72 的手动领取、预算和固定输入见 [#111](https://github.com/leopold1989/indigit-cat/issues/111)。

| 交接物 | 路径 | 产出者 → 使用者 | 模板 |
|---|---|---|---|
| 需求条目 | `docs/requirements/REQ-xxx.md` | requirements-analyst → architect / implementer | `docs/requirements/TEMPLATE.md` |
| 物理/数值设计 | `docs/design/DES-xxx.md` | physics-architect → implementer | 见 `docs/agents/` 中架构说明 |
| 验证证据卡 | `docs/evidence/EVD-xxx.md` | twin-validation-pm → vehicle-lead | `docs/evidence/TEMPLATE.md` |
| 按需复核记录 | `docs/reviews/REV-xxx.md` 或获授权的 PR 评论 | simulation-reviewer → implementer / lead | [记录模板](docs/AGENT_AUTOREVIEW.md)，附实际差异和工作树状态 |

编号三位递增，不复用；被否决的条目保留并标"已否决"及理由。

## 4. 流水线

1. 战略阶段目标（`vehicle-lead`，`docs/STRATEGY.md`）
2. 需求条目（`requirements-analyst`，REQ）
3. 物理/数值设计（`physics-architect`，DES；纯工程改动可跳过并在 REQ 中说明）
4. 实现（`cpp-implementer`）
5. 构建与测量（`build-runner`）
6. 按任务验收条件记录结果、失败和未执行项。另有独立复核要求时使用 §5。
7. 涉及科学状态变更或对外精度表述时，由 `twin-validation-pm` 准备证据卡与状态草案。
8. 更新相关文档与交接记录。`vehicle-lead` 按证据维护状态，不自行批准新战略或新门槛。

明确的修复任务可按故障场景直接实施。文档和注释等小任务可直接完成，在提交说明中记录跳过的无关环节。

## 5. 独立性规则

- RD72 已免除额外复核，无须安排另一模型或环境补做。[#114](https://github.com/leopold1989/indigit-cat/issues/114) 的独立解析对照和 [#117](https://github.com/leopold1989/indigit-cat/issues/117) 的原生核验仍按分工交付。
- 如另行要求独立结论，代码与物理复核、科学证据把关都应由不同于设计和实现的模型家族承担。两者彼此同族时如实注明。没有实际执行或无法核实独立性时写“未经独立复核”。
- 对外的任何精度表述，都必须先有 `twin-validation-pm` 出具的证据卡。

## 6. 构建与验证命令（已核实）

- 设计研究工具、可选安装和 CTest 见[本地构建指南](docs/LOCAL_BUILD_GUIDE.md#design-study)。浏览器工作台和造型导出器见[启动说明](docs/THREE_WORKBENCH.md)。
- Windows Qt 参考构建使用 `.\tools\setup.ps1`、`.\tools\build.ps1`。单测例见 `.github/copilot-instructions.md`。
- Linux 核心（无 Qt）：`cmake -S . -B build-linux -G Ninja -DVEHICLE_DESKTOP=OFF && cmake --build build-linux && ctest --test-dir build-linux`
- 格式使用 [clang-format 18.1.3](docs/ENVIRONMENT.md#format-windows)。在源码根目录执行 `cmake --build build-linux --target format-check`，必须退出 0。
