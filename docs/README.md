# 文档导航与核对说明

从当前任务所需的模块开始。协作规则看 [AGENTS](../AGENTS.md)，进度以本次委派和对应开放工单为准。[已完成的四工况研究](https://github.com/leopold1989/indigit-cat/issues/111#issuecomment-7793662025)仅供追溯。长期目标见 [PRD](PRD.md) 和 [战略](STRATEGY.md)。

| 要解决的问题 | 入口 | 查到哪里为止 |
|---|---|---|
| 我想复现减重与减风阻的比较 | [研究指南](../tools/design_study/README.md#rd72) · [REQ-039](requirements/REQ-039.md) | 先校验、计划和预览。在已有研究上读取报告，按工况 ID 找案例和原始记录 |
| 哪些工作已交付，哪些还缺证据 | [项目摘要](PROJECT_SUMMARY.md) · [当前状态](CURRENT_STATUS.md) · [已完成研究](NEXT_STEPS.md) | 先分清源码、执行、科学与外发状态，再看相应提交和回执 |
| 我接手哪个任务，能写哪些文件 | [接手顺序](AGENT_HANDOFF.md) · [AGENTS](../AGENTS.md) | 核实子单、写入范围、原始输入与调用预算 |
| 我想使用工作台或运行原生程序 | [Three.js 与 Studio](THREE_WORKBENCH.md) · [构建指南](LOCAL_BUILD_GUIDE.md) · [环境](ENVIRONMENT.md) | 区分浏览器实验、教学造型、无桌面求解和 Qt 参考入口 |
| 如何定位代码与测试 | [代码索引](CODE_INDEX.md) · [架构](ARCHITECTURE.md) | 先看入口和记录合同，再查对应测试的运行前提 |

## 如何判断一条说明是否适用

- **要求与门槛**：以 PRD / ACCEPTANCE 和各修订批准栏为准；目录名含 `drafts` 不代表其中每项都未签批。
- **已实现**：只说明对应源码存在；是否运行、独立复核和科学有效分别看证据，不从设计、截图或测试定义推断。
- **测试与测量**：只适用于记录的提交、机器、命令及输入；不同版本的数量不能相加或互相覆盖。
- **设计、商业方案和外部资料**：按原日期和批准状态读取；本轮未重新核实外部产品、价格、法律、模型目录或下载 URL 的实时有效性。
- **历史记录**：保留当时的成功、失败、缺项与决定。后续变化通过当前入口链接，不回写原卡冒充重新执行。

文件路径与 REQ / DES / EVD / REV 编号保持稳定；分类通过本页和清单完成，不批量移动历史文档。查到旧段落时，先看它的日期、身份和后继交接。

[车身历史设计与现行编号映射](BODY_DESIGN_IDENTITIES.md)

## 当前管理与冻结契约

| 入口 | 用途 |
|---|---|
| [NEXT_STEPS](NEXT_STEPS.md) / [PROJECT_SUMMARY](PROJECT_SUMMARY.md) | 研究记录与后续建议 / 源码、执行、科学、交付、商业五类状态 |
| [STRATEGY](STRATEGY.md) / [OWNER_ACTIONS](OWNER_ACTIONS.md) | 既有决定与待审提案 / 需要具体环境、身份或授权的事项 |
| [PRD](PRD.md) / [ACCEPTANCE_CONDITIONS](ACCEPTANCE_CONDITIONS.md) | 产品范围、冻结门槛与适用条件 |
| [AGENTS](../AGENTS.md) / [项目指令](../.github/copilot-instructions.md) | 角色写入范围、物理与数据契约、按需复核和科学证据 |
| [ENVIRONMENT](ENVIRONMENT.md) / [MODEL_ROUTING](MODEL_ROUTING.md) | 参考机工具清单 / 分工、授权和历史入口限制 |
| [替代参考环境](REFERENCE_ENVIRONMENT.md) | Linux 与 Mac 的工具、核心包回执和复现步骤。独立干净机证据仍缺，Windows 打包延后 |
| [EXTERIOR_DESIGN_IP](EXTERIOR_DESIGN_IP.md) | 原创外形与对外使用边界；本轮不作新的法律结论 |

## 模型与工程实现

| 主题 | 当前说明 | 设计 / 交接的适用范围 |
|---|---|---|
| Agent 设计研究 | [预览、记录和报告](../tools/design_study/README.md#rd72) · [集成回执](https://github.com/leopold1989/indigit-cat/issues/116#issuecomment-7763185530) | 只读入口和合成集成测试已交付，试点原生结果须另查 #117 |
| 浏览器工作台与造型 | [Three.js](THREE_WORKBENCH.md) · [Studio](THREE_WORKBENCH.md#studio) · [测试入口](../workbench/tests/README.md) | 区分浏览器降阶模型、显示导出器和 C++ 原生研究，教学变换不进入工程网格 |
| 联合求解与设计反例 | [联合入口](https://github.com/leopold1989/indigit-cat/pull/49) · [工程验证](https://github.com/leopold1989/indigit-cat/pull/71) · [后轴输入](../examples/engineering/prototype-rear-suspension-ab/README.md) · [排名稳健性](../examples/engineering/sensitivity-robustness/README.md) | 工程证据按各自版本读取，探针被拒和排名翻转都保留原因 |
| 物理优先工作台改造计划（2026-10-30） | [需求](../specs/003-physics-first-workbench/spec.md)、[方案](../specs/003-physics-first-workbench/plan.md)、[42项任务](../specs/003-physics-first-workbench/tasks.md) | 先公式/数学、再稳定/性能、最后内容；按当时任务范围阅读，后续实现逐项查源码与交付记录 |
| 物理公式审计与无桌面验证（2026-10-30） | [检查、修复与验证记录](design/PHYSICS_AUDIT_2026-10-30.md) | 侧向数值保护、三轴气动姿态准入、公式核对与二维烟流检查；软件结果不替代独立科学验收 |
| 核心物理求解器工程报告（2026-11-13） | [11 月求解器报告](design/SOLVER_CORE_REPORT_2026-11-13.md) | 基于报告当时的源码与 macOS 工况 417；联合 A5 仍 partial，科学验收 EXCLUDED |
| 物理求解核心与 CLI（2026-10-30） | [求解核心总览与补齐计划](design/SOLVER_CORE_OVERVIEW.md) | `72baa10` 的历史源码核对；后继诊断查[当前状态](CURRENT_STATUS.md)，不继承科学验收 |
| 原创造型与 I4 工作台（2026-10-28） | [使用与构建](MODEL_STUDIO.md)、[本机路径](LOCAL_BUILD_GUIDE.md)、[REQ-053](requirements/REQ-053.md)、[DES-056](design/DES-056-model-studio.md) | 独立展示与教学视图；[工程证据](evidence/MODEL-STUDIO-001.md)及[代码复核](reviews/REV-077.md)不等于实车/CFD 科学验收 |
| 卡片与显示部件（2026-10-26） | [REQ-052](requirements/REQ-052.md)、[DES-054](design/DES-054.md)、[能力快照 DES-055](design/DES-055.md) | 已批准实施契约与基线源码快照；区分待交付显示功能、未合并根工作区车体实验和离线网格失败，不继承运行/科学验收结论 |
| 分层与技术路线 | [ARCHITECTURE](ARCHITECTURE.md)、[真实性状态](PHYSICS_AERO_STATUS.md) | 研究工具、原生求解、交互工作台、桌面参考和候选科研后端分开 |
| 双轨 AI-RAG 适配提案（2026-10-27） | [风洞与行驶模拟方案](design/dual-track-ai-rag.md) | 对照 main `30fb666`；复用现有 CLI/CFD/MCP 契约，明确两种 AeroMap 的消费缺口；RAG 待实现，本次未构建或测试 |
| 模型选型与因素 | [MODEL_SELECTION](MODEL_SELECTION.md)、[MODELS_AND_DATA](MODELS_AND_DATA.md)、[MODELS_EXTENSIONS](MODELS_EXTENSIONS.md)、[DRIVING_FACTORS](DRIVING_FACTORS.md) | 候选清单和公式参考，不是已实现或已核准参数表 |
| 燃油 / 后驱 / 动态接线 | [FUEL_MODEL](FUEL_MODEL.md)、[RWD_MODEL](RWD_MODEL.md)、[DYNAMIC_FUEL_MODEL](DYNAMIC_FUEL_MODEL.md) | S0/S1 历史切片与后续动态 CLI/Qt 记录分别读取 |
| 横向、轮胎与坡度 | [LATERAL_MODEL](LATERAL_MODEL.md)、[ROAD_GRADE_MODEL](ROAD_GRADE_MODEL.md)、[DES-008](design/DES-008.md) | 线性侧向、轮胎模块与 assumed 恒坡源码；不代表全车六自由度/实车验证 |
| AeroMap / 循环 / 参数 | [aero](../adapters/aero/README.md)、[cycle](../adapters/cycle/README.md)、[params](../adapters/params/README.md) | 格式导入、受限平面图消费、轮端循环积分各有独立边界 |
| Qt、风洞和内部结构 | [REQ-021](requirements/REQ-021.md)、[REQ-024](requirements/REQ-024.md)、[七轮交接](../tools/design-review/seven-round-handoff.md) | 原创外壳、共享结构与烟流示意；局部静态压力不等于实时 CFD 或整车下压力 |
| 风洞工况与圆角场景（2026-10-30） | [REQ-058](requirements/REQ-058.md)、[设计与分工](design/DES-060-tunnel-modes-studio.md)、[交付及验证边界](design/TUNNEL-STUDIO-2026-10-30.md) | 道路模拟 / 源坐标实测切片、24份登记DAT、圆角设施；本轮不构建或启动Qt，桌面与科学验收未完成 |
| 离线报告 / 双车 | [报告交接](../tools/design-review/experiment-report-handoff.md)、[双车交接](../tools/design-review/dual-vehicle-handoff.md)、[REQ-025](requirements/REQ-025.md) | 同动力配置、手工 assumed CdA；不推断真实外形 CdA，也不保证瞬时输出功率相同 |
| 候选视觉平台 | [DES-017](design/DES-017.md)、[DES-018](design/DES-018.md) | 设计快照；REQ-025 只承接有界子集，PBR/ROM/ThemeManager 等不能据此算已实现 |
| 独立技术原型 | [Chrono](../adapters/chrono/README.md)、[VTK](../tools/verify/vtk/README.md)、[CFD](../tools/cfd/README.md) | 有日期的独立工程记录，未接入应用；执行前读 ENVIRONMENT |
| 开源工程复用评估 | [DES-019](design/DES-019.md) | Chrono 离线候选、Open-Car-Dynamics 暂缓、OMEdit 工作流参考；含原型接入障碍，不代表已安装或已集成 |

## 数据与科学证据

历史数据检查见[2026-10-29 数据检查报告](evidence/DATA-CHECK-2026-10-29.md)及[结构化记录](evidence/data-checks/2026-10-29/report.json)。逐项区分格式、物理一致性、参考比对和科学验证，保留实际失败、数据缺项与未执行检查；此快照不更新冻结验收状态。

[汽车三维重建资料清单](CAR_3D_DATA_SOURCES.md)：多视图/RGB-D、汽车视频与厂家媒体资料、气动基准和生成工具入口，含其他主机获取清单；登记不代表已下载或已接入。

2026-12-02 起，产品路径使用原创 `assumed` 参数。两款 US 2024 实车对照已退役，详见[身份与参数缺项](BASELINE_PARAMETERS.md)。[下载记录](DATA_DOWNLOADS.md)和[原始样本](../car-data/README.md)保留来源与历史用途。[DOWNLOAD-MANIFEST-001](evidence/DOWNLOAD-MANIFEST-001.md) 是另行下载的元数据清单，不表示已下载或已使用。

2020 Argonne D3 Dual Motor 与 US 2024 Model 3 RWD 是不同身份。原件已取得、仓内散列一致、身份核准、使用许可、方法冻结和验证通过必须分别记录；不能用一个“已完成”替代六件事。

| 证据入口 | 正确读取方式 |
|---|---|
| [EVD-001](evidence/EVD-001.md)、[EVD-002 旧卡](evidence/EVD-002.md) | 历史试运行/已归档记录；不据后续原件出现改写当时观察 |
| [EVD-002 方法](evidence/EVD-002-method-draft.md)、[效率文献草案](evidence/EVD-002-efficiency-literature-draft.md)、[EVD-003 方法](evidence/EVD-003-method-draft.md) | 方法未冻结；ACC-REV-001 声明层级已签批不等于这些方法获批 |
| [EVD-004](evidence/EVD-004.md)、[EVD-005](evidence/EVD-005-proxy-method.md) | 工程/代理方法的限定范围；“区间一致（未验证）”是声明上限，不是已有实测结果 |
| [EVD-006](evidence/EVD-006.md)、[EVD-007](evidence/EVD-007.md)、[PERF-001](evidence/PERF-001.md) | 各自的软件或性能对象与显示路径限制，不能外推整车精度 |
| [EVD-008](evidence/EVD-008.md) | `9965686` 历史风洞 12/12、全套 190/192（两失败）及 format 退出 0 |
| [EVD-009](evidence/EVD-009.md) | `50ceeb4` 七轮源码交接；C++ / CTest / 原生 Qt / 性能未运行，未经跨家族最终复核 |
| [EPA-SOURCE-003](evidence/status-change-drafts/EPA-SOURCE-003.md)、[CYCLE-A5-003](evidence/status-change-drafts/CYCLE-A5-003.md)、[VALIDATION-PATH-003](evidence/status-change-drafts/VALIDATION-PATH-003.md) | 来源、循环与方法门的版本化材料，不能以“下载成功”关闭全部门 |
| [BETA-PKG-001](evidence/status-change-drafts/BETA-PKG-001.md)、[LICENSE-LEDGER-001](evidence/status-change-drafts/LICENSE-LEDGER-001.md) | 具体历史候选包与许可缺项，不代表当前 HEAD 已具备外发条件 |
| [DATA-REQUEST-001](evidence/status-change-drafts/DATA-REQUEST-001.md)、[OUTBOX-001](evidence/status-change-drafts/OUTBOX-001.md) | 后者登记 2026-10-15 两封请求 SENT、未登记回复；本轮未访问邮箱，未新增发送授权 |
| [WINDTUNNEL-LITERATURE-001](evidence/WINDTUNNEL-LITERATURE-001.md)、[CLAIMS-CHECK-001](evidence/CLAIMS-CHECK-001.md) | 文献与表述检查，不替代本产品求解/测量证据 |

[requirements](requirements/) → [design](design/) → [reviews](reviews/) → [evidence](evidence/) 是按原编号保留的交接链。编号间隙不补号，旧草案不改写成当前结论。

## 教学、商业、可视化与 agent 方法

| 分类 | 入口 | 边界 |
|---|---|---|
| 教学试点材料 | [beta/README](beta/README.md) | 快速上手、指导书、演示、反馈、协议与邀约；真实演练/试用另计 |
| 商业审阅稿 | [BUSINESS_PLAN.md](business/BUSINESS_PLAN.md)、[HTML](business/BUSINESS_PLAN.html)、[PDF](business/BUSINESS_PLAN.pdf)、[推广与 VC](business/PROMOTION_AND_VC_OUTREACH.md) | 同版历史材料与执行准备；日期内的工具/产品状态不作当前结论，本轮未核对 PDF 渲染或重新研究联系人 |
| 旧分析 | [ANALYSIS_REVIEW](ANALYSIS_REVIEW.md)、[ALIGNMENT](business/ALIGNMENT.md) | 已有日期的评估/对齐底稿，测试数量和外部工具观察保留历史含义 |
| 视觉与进度 HTML | [design-review/README](../tools/design-review/README.md)、[进度页](../tools/design-review/index.html)、[场景方案](../tools/design-review/scene-upgrade.html) | 静态快照/原型与源码交接，不是实时进度或原生 Qt 验收截图 |
| 角色与复核模板 | [docs/agents](agents/)、[native profiles](../.github/agents/)、[AGENT_AUTOREVIEW](AGENT_AUTOREVIEW.md) | Issue 写任务与验收条件，运行时按实际配置记录。复核模板按需使用 |
| 工程 skills | [技能目录](../.github/skills/README.md)、[simulation-project-delivery](../.github/skills/simulation-project-delivery/SKILL.md) | 辅助参考，不能覆盖项目契约、环境清单或冻结门槛；第三方/persona 资料另有原范围 |

## 本轮纠正了什么

2026-12-16 核对了研究命令、可选安装、车辆身份、工作台入口和任务分工。原来同一页混列的三类信息分别放在[工程证据](CURRENT_STATUS.md)、[研究结果与后续建议](NEXT_STEPS.md)和[有日期的旧记录](archive/2026-12-16/README.md)。本次整理未重算历史结果，也未改写冻结门槛或科学状态。

## 无损归档与维护

- [2026-12-17 历史计划、提示词与旧交接记录](archive/2026-12-17/README.md)按原版本保存。仅在追溯来源时查阅。新任务从[接手说明](AGENT_HANDOFF.md)开始。
- [2026-12-16 接手材料](archive/2026-12-16/README.md)保留旧排期、旧状态摘要与自动复核提案。历史命令不授予新的执行权限。
- [2026-10-18 整理前原文](archive/2026-10-18/README.md)、[当时的清单](archive/2026-12-17/DOCUMENTATION_INVENTORY-2026-10-18.csv)与[归档摘要](archive/2026-10-18/manifest.json)只覆盖当时的文件。[当时的修正记录](https://github.com/leopold1989/indigit-cat/blob/40b2c7790c520db00cfb2cf53e60890162e591cd/docs/README.md#本轮纠正了什么)和 [REV-021](reviews/REV-021.md)保留原审核范围。
- 后续更新时，操作命令写在对应模块说明，实测结果写在绑定版本的回执，任务变更写在子单。导航页只链接到这些来源。
