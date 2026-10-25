# GATE-INDEPENDENCE-001：把关独立性登记（两关同族 / DeepSeek）

| 字段 | 内容 |
|---|---|
| 编号 / 版本 / 日期 | GATE-INDEPENDENCE-001 / v0.1 / 2026-10-20（Asia/Shanghai） |
| 作者与授权 | twin-validation-pm（deepseek-v4-pro，high）；本次仅登记独立性事实与证据现状，不代其他家族复核，不签发科学验收 |
| 结论 | 把关 1（simulation-reviewer）与把关 2（twin-validation-pm）当前均配置为 DeepSeek 家族，两关同族；不得声称两关跨家族独立。本环境内两道把关均为 DeepSeek 的任何结论，须标"未经独立复核"，待可在其他家族运行的环境按同一 diff / 制品 / 日志重新执行并写入 PR 后，方可改标 |

本登记只记录模型家族配置与由此产生的独立性结论，不修改模型、参数、PRD.md、ACCEPTANCE_CONDITIONS.md 或任何验收状态列。配置事实依据为当前工作区 docs/MODEL_ROUTING.md 第 2/4 节与 docs/agents/ROLE_MODEL_MATRIX.md 第 2/4 节（由 vehicle-lead 维护），本次由 twin-validation-pm 作为复核记录落盘，不代 vehicle-lead 批准其路由决策。

## 1. 独立性判定

| 角色 | 职责 | 声明模型 | 家族 |
|---|---|---|---|
| simulation-reviewer | 把关 1：代码与科学正确性 | deepseek-v4-pro | DeepSeek |
| twin-validation-pm | 把关 2：参数来源 / 证据卡 / 状态草案 | deepseek-v4-pro | DeepSeek |
| physics-architect / cpp-implementer / requirements-analyst / vehicle-lead | 生产链（设计 / 实现 / 需求 / 战略） | gpt-6.1-sol | GPT |

判定：

- 两道把关均与生产链（GPT）不同家族，满足 AGENTS.md 第 5 节"不得与设计者/实现者同家族"这一半。
- 两道把关彼此同属 DeepSeek 家族，当前仅具备 GPT / DeepSeek 两家族，无法在两道把关之间做到跨家族。MODEL_ROUTING 第 4 节与 ROLE_MODEL_MATRIX 第 4 节已明确"不得宣称两关彼此独立"。
- 因此本环境内任何只经两道 DeepSeek 把关的改动，其最终结论保持"未经独立复核"；不得以"两个不同角色"冒充"两个不同家族"，也不得以角色名或 provider 前缀替代实际模型身份核查。

## 2. 门 2 对当前证据状态的核查（2026-10-20，只读）

本轮按门 2 职责核查了参数来源、车辆身份、验证数据隔离与实际证据，依据 docs/BASELINE_PARAMETERS.md（当前第 1–6 节）、docs/evidence/EVD-009.md 及 docs/evidence/status-change-drafts/VALIDATION-PATH-003.md。结论与这些文件保持一致，未发现可签发科学验证的新证据。

| 核查项 | 现状 | 门 2 判定 |
|---|---|---|
| 参数来源（provenance） | 已入库 official_spec 仅 EPA 标签字段：Tesla Model 3 RWD 6 项、BMW 330i Sedan RWD 7 项；其余字段保持 missing / estimated / assumed | 来源五类标签用法符合 PRD 第 5.1.1 节；未发现编造厂家数据补齐缺口的情况 |
| 车辆身份 | 已冻结美国 2024 款 BMW 330i Sedan 后驱（EPA id 46656）与 Tesla Model 3 RWD（EPA id 47909）；轮胎规格、试验质量仍缺失 | 身份决策已记录，但完整参数未冻结，D3 2020 双电机数据不转用为该基线 |
| 验证数据隔离 | 未建立标定集 / 验证集划分，无 train / holdout，无独立实测车辆对照 | 未实现标定-验证分离；不得宣称"已分离" |
| 实际证据 | 参数导入成功不等于科学验证；params 相关 CTest 只查格式 / 来源 / 缺值不被默认化；当前无整车或 CFD 科学对照结果 | 无新的科学验证证据，维持"未验证" |

docs/BASELINE_PARAMETERS.md 第 5 节记录的 EPA 转录核对（tools/verify-baseline-epa.py，2026-10-12 输出 OK）是历史记录，本轮未重跑该命令；本轮只读核查，不把历史"OK"重新签为本轮科学结论。试验质量、滑行阻力 A/B/C、轮胎、主减速比、发动机 / 电机扭矩曲线等仍为缺失，未从 XLSX 候选行转录，未从 D3 / G80 / 示例模型搬用。

## 3. 状态变更建议

| 文档与行 | 当前状态 | 建议状态 | 依据 |
|---|---|---|---|
| ACCEPTANCE_CONDITIONS / PHYSICS_AERO_STATUS 各状态列 | 保持原状 | 不变 | 本轮无新科学运行、无新实测参照、无新标定-验证结果，不出具状态升级草案 |
| 独立性结论（评审记录） | 两关同族，本环境结论标"未经独立复核" | 按本登记表述写进后续 PR / 评审 | 两道把关均为 DeepSeek，无法跨家族互证 |

## 4. 适用范围与限制

- 本登记只约束"最终把关独立性"的表述，不改变任何冻结门槛，不授权任何新运行或数据获取。
- 若未来引入第三家族（优先将 twin-validation-pm 迁出 DeepSeek），需由 vehicle-lead 更新路由与矩阵并记录；此前本结论持续有效。
- 技能加载：parameter-calibration、uncertainty-propagation、convergence-study、spectral-analysis、simulation-project-delivery 五个 SKILL.md 本轮均已读取，路径存在，无缺失报告。
- 本轮未运行任何命令（构建 / 测试 / 仿真 / 校验脚本），未提交、未推送、未外发；只读核查与新建本草案。

## 5. 2026-10-24 路由更新（补充登记）

2026-10-24 docs/MODEL_ROUTING.md 与 AGENTS.md 更新模型路由：deepseek-v4-pro 与 GLM 家族按用户决定停用，禁止派发 / 路由 / 静默回退。现行允许模型为 gpt-6.1-sol（实现与设计链）、deepseek/deepseek-v4-flash（复核与证据链）、gpt-6-astra（仅生产链难题升级，属 GPT 家族，不得用于把关 1/2）。把关 1 与把关 2 现均声明为 deepseek-v4-flash，仍同属 DeepSeek 家族。

本登记的独立性结论不变：两道把关与生产链（GPT）不同家族，但两关彼此同族，本环境结论保持"未经独立复核"；第三审计模型保持 disabled / reserved，在引入第三家族前不得宣称两关相互独立或科学完成。原第 1 节表中 simulation-reviewer / twin-validation-pm 的 deepseek-v4-pro 由本补充取代为 deepseek-v4-flash。
