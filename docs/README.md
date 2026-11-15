# 文档导航与核对说明

> 先读[版本化当前状态](CURRENT_STATUS.md)。以下为 2026-10-18 文档整理快照；[CSV 清单](DOCUMENTATION_INVENTORY.csv)仅覆盖该时点，不是现行全量清单。

更新：2026-10-18；核对基线 `8752261`，对应最新产品源码 `50ceeb4`。本轮整理文档、核对源码与仓内证据，未构建或运行产品。**文档中确有过期描述和可确认错误；下表列出已修正项，未核实部分仍明确保留边界。**

先读 [项目首页](../README.md) → [项目状态摘要](PROJECT_SUMMARY.md) → [当前推进计划](NEXT_STEPS.md)。开发接手按 [AGENT_HANDOFF](AGENT_HANDOFF.md) 的阅读顺序；当时逐文件分类见 [历史清单（CSV）](DOCUMENTATION_INVENTORY.csv)。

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
| [NEXT_STEPS](NEXT_STEPS.md) / [PROJECT_SUMMARY](PROJECT_SUMMARY.md) | 当前队列 / 源码、执行、科学、交付、商业五类状态 |
| [STRATEGY](STRATEGY.md) / [OWNER_ACTIONS](OWNER_ACTIONS.md) | 既有决定与待审提案 / 需要具体环境、身份或授权的事项 |
| [PRD](PRD.md) / [ACCEPTANCE_CONDITIONS](ACCEPTANCE_CONDITIONS.md) | 冻结范围与门槛，本轮逐字保留 |
| [AGENTS](../AGENTS.md) / [项目指令](../.github/copilot-instructions.md) | 角色写入范围、物理/数据契约与独立性 |
| [ENVIRONMENT](ENVIRONMENT.md) / [MODEL_ROUTING](MODEL_ROUTING.md) | 参考机工具清单 / 仓内模型声明及历史入口限制 |
| [替代参考环境](REFERENCE_ENVIRONMENT.md) | #29 / Task 34：Linux/Mac 定义、版本实测与 blocked 复跑条件；Windows 打包延后，非验收通过 |
| [EXTERIOR_DESIGN_IP](EXTERIOR_DESIGN_IP.md) | 原创外形与对外使用边界；本轮不作新的法律结论 |

## 模型与工程实现

| 主题 | 当前说明 | 设计 / 交接的适用范围 |
|---|---|---|
| 物理优先工作台改造计划（2026-10-30） | [需求](../specs/003-physics-first-workbench/spec.md)、[方案](../specs/003-physics-first-workbench/plan.md)、[42项任务](../specs/003-physics-first-workbench/tasks.md) | 先公式/数学、再稳定/性能、最后内容；本次仅任务规划，Qt与产品改造尚未执行 |
| 物理公式审计与无桌面验证（2026-10-30） | [检查、修复与验证记录](design/PHYSICS_AUDIT_2026-10-30.md) | 侧向数值保护、三轴气动姿态准入、公式核对与二维烟流检查；软件结果不替代独立科学验收 |
| 核心物理求解器工程报告（2026-11-13） | [当前求解器报告](design/SOLVER_CORE_REPORT_2026-11-13.md) | 按当前源码与 macOS 工况 417 实测整理；联合 A5 仍 partial，科学验收 EXCLUDED |
| 物理求解核心与 CLI（2026-10-30） | [求解核心总览与补齐计划](design/SOLVER_CORE_OVERVIEW.md) | `72baa10` 的历史源码核对；当前状态改读 2026-11-13 报告，不继承科学验收 |
| 原创造型与 I4 工作台（2026-10-28） | [使用与构建](MODEL_STUDIO.md)、[本机路径](LOCAL_BUILD_GUIDE.md)、[REQ-053](requirements/REQ-053.md)、[DES-056](design/DES-056-model-studio.md) | 独立展示与教学视图；[工程证据](evidence/MODEL-STUDIO-001.md)及[代码复核](reviews/REV-077.md)不等于实车/CFD 科学验收 |
| 卡片与显示部件（2026-10-26） | [REQ-052](requirements/REQ-052.md)、[DES-054](design/DES-054.md)、[能力快照 DES-055](design/DES-055.md) | 已批准实施契约与基线源码快照；区分待交付显示功能、未合并根工作区车体实验和离线网格失败，不继承运行/科学验收结论 |
| 分层与技术路线 | [ARCHITECTURE](ARCHITECTURE.md)、[真实性状态](PHYSICS_AERO_STATUS.md) | 当前 Qt/OpenGL 降阶应用与未来 VTK/Chrono/CFD 分开 |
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

当前数据排查入口：[2026-10-29 数据检查报告](evidence/DATA-CHECK-2026-10-29.md)及[结构化记录](evidence/data-checks/2026-10-29/report.json)。逐项区分格式、物理一致性、参考比对和科学验证，保留实际失败、数据缺项与未执行检查；此快照不更新冻结验收状态。

[汽车三维重建资料清单](CAR_3D_DATA_SOURCES.md)：多视图/RGB-D、汽车视频与厂家媒体资料、气动基准和生成工具入口，含其他主机获取清单；登记不代表已下载或已接入。

[BASELINE_PARAMETERS](BASELINE_PARAMETERS.md) 管真实基线身份与缺项；[DATA_DOWNLOADS](DATA_DOWNLOADS.md) 管获取入口与仓库存放；[car-data](../car-data/README.md) 管历史来源样本。[DOWNLOAD-MANIFEST-001](evidence/DOWNLOAD-MANIFEST-001.md) 是另行下载的元数据清单，不表示已下载或已使用。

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
| 角色与复核模板 | [docs/agents](agents/)、[native profiles](../.github/agents/)、[AGENT_AUTOREVIEW](AGENT_AUTOREVIEW.md) | 真实角色权限沿 AGENTS；`/review` 尚未作为仓内 prompt 文件安装 |
| 工程 skills | [技能目录](../.github/skills/README.md)、[simulation-project-delivery](../.github/skills/simulation-project-delivery/SKILL.md) | 辅助参考，不能覆盖项目契约、环境清单或冻结门槛；第三方/persona 资料另有原范围 |

## 本轮纠正了什么

| 问题 | 处理结果 |
|---|---|
| 入口混有旧“未提交/未实现/全部缺失” | 精简首页、计划、战略、交接、总结与路由；旧完整版本归档，当前状态指向对应证据 |
| 工具/能力描述过期 | 修正架构中的 37 项当前测试、无格式目标/无 baseline、无 replay/hash，以及坡度/侧向已实现源码描述 |
| 公式与车型身份 | EV 轴端扭矩从错误 `P/v` 改为 `P/ω`；不足转向梯度恢复 SI 单位；D3 AWD 数值与 RWD 基线拆开，原数值仍保留 |
| 候选计划被当作已有能力 | 模型阶梯 L 与项目里程碑 M 分开；暖机/附件区分 assumed 演示与真实标定；删除“无数据门槛”的误导表述 |
| 下载、散列与发送状态漂移 | D3/DrivAerNet 子集和两封请求按仓内记录更新；2026-10-18 只读重算两份散列清单 11/11 匹配，不升级身份/许可/科学结论 |
| 依赖与执行入口不准确 | 气动 skill 已纠正平面图接线与道路阻力分解的假设边界；cycle/params 实际直接依赖 application；ImportExcel 旧示例退出当前必需流程；Chrono 命令限定组件，历史 SDK 结果注明版本 |
| 历史证据与当前结论混用 | PRD/ACCEPTANCE、既有编号需求/设计/证据/复核保留原字节；真实性表的科学状态列不升级，旧事实冲突在当前描述与阅读说明中纠偏 |

本次是文档事实与结构整理，未逐公式重审全工程，也未重跑历史原件、截图、性能、外部链接或商业事实。当前源码运行、科学证据与跨家族复核缺口继续列在 NEXT_STEPS，不因文档整理关闭。

## 无损归档与维护

所有被修改的已有文档均保留[整理前完整原文](archive/2026-10-18/README.md)，[manifest.json](archive/2026-10-18/manifest.json) 记录源提交、源 SHA-256 与归档 SHA-256。归档只增加历史说明并调整 Markdown 相对链接以维持目标，不删原文段落、命令、数值、失败或决策。

现行长入口以链接替代重复正文；因此**阅读入口缩短，仓库总字节数因保留历史而增加**。旧章节锚点保留跳转入口。后续更新优先修改单一对应说明/证据，避免在多个首页追加相同进度流水。

本次六个主要入口（首页、NEXT_STEPS、STRATEGY、MODEL_ROUTING、AGENT_HANDOFF、PROJECT_SUMMARY）按 Git LF 字节计、包含旧锚点，由 249,253 字节减至 64,726 字节，减少 **74.0%**；28 份被改原文全部归档。数据两份 SHA-256 清单 11/11 匹配。全库本地文档引用检查无新增失效项；仍有 2 处第三方 nuwa 原文指向未随附的上游社区文件，已在[技能目录](../.github/skills/README.md)注明，第三方原文保持不变。

编辑复核与已修正的含义偏差见 [REV-021](reviews/REV-021.md)。该记录只审文档变更，不批准战略或签发科学结论。
