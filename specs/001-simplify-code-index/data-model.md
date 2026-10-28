# 数据模型：维护文档与验证记录

本功能不新增仿真运行时模型、数据库或持久化 schema。以下是 Markdown 交付物中的逻辑实体，依据 [spec.md](spec.md)；索引具体写法见 [契约](contracts/code-index.md)。

## 检查范围 ScopeRecord

| 字段 | 约束 |
|---|---|
| domain | 六个值之一：仿真核心、应用层、适配器、界面、数据处理、测试 |
| source_revision | 完整提交号；工作树有改动时另附补丁/文件哈希 |
| included_paths | 实际检查的文件或模块，不能用目录存在冒充全目录已审计 |
| exclusions | 外部依赖、生成文件、历史归档、原始数据及排除理由 |
| findings | 候选 ID 列表，或“未发现可确认候选”及依据 |
| gaps | 未读范围、不可用环境、缺失测试；不得留成无说明空白 |

恰好六个领域范围记录，可共享文件，但须分别说明其职责。范围版本失效时其候选和索引核对状态同时过期。

## 精简候选 Candidate

| 字段 | 约束 |
|---|---|
| id / category | 功能内 C01 等唯一 ID；重复逻辑、过长函数或职责混杂 |
| locations | 文件、符号、基线行号；重复候选至少两处 |
| evidence / callers | 代码证据及真实调用/数据流 |
| semantic_comparison | 输入输出、边界、错误、状态、线程、生命周期、物理含义逐项对照；不适用也说明理由 |
| proposed_scope / benefit | 精确文件和改动范围，维护点减少依据 |
| risk / required_checks | 风险、现有测试、缺失测试和所需环境 |
| disposition | 可实施、保留、待确认 |
| execution_status | 未开始、实施中、待验证、验证失败、已验证 |
| reason / verification_ids | 处置理由和验证记录引用 |

处置与执行状态分开：源码等价足以支持“可实施”，但不等于“已验证”。证据不全为待确认；确认语义不同为保留。实现后只有基线/候选相关测试、零差异比较和所需评审满足，才能标记对应完成范围。失败、源码漂移或补丁变化使旧验证失效；保留原失败记录。

## 代码索引条目 IndexEntry

| 字段 | 约束 |
|---|---|
| id / domain / module | 稳定唯一 ID、所属领域及真实模块名 |
| responsibility | 明确用途及边界，不推测能力 |
| files | 文档相对路径链接；主要文件需具体到文件 |
| entries | 文件中的符号、用途；不得只列无出处名称 |
| tests / execution | 测试文件、注册名或 unittest 入口；缺失显式标记 |
| prerequisites | 平台、构建选项、可选依赖及是否要求原生窗口 |
| implementation_state | 已实现、独立原型、计划项或待确认；与测试状态分开 |
| evidence / verified_revision | 代码/注册依据、核对源码版本；不是运行通过证明 |

“计划项”不得用不存在的链接冒充实现；使用纯文本拟议路径并说明。待确认入口不计入已核实入口。所有有效实现链接须存在且保持仓内相对可解析。

## 验证记录 VerificationRecord

| 字段 | 约束 |
|---|---|
| id / candidate_ids | 唯一记录号与受影响候选 |
| baseline / candidate | 提交号、补丁哈希、受影响文件和输入哈希 |
| environment | OS、工具版本、构建选项、二进制哈希、工作目录 |
| scenario / command | 正常、边界、失败、数值或导航；实际命令和预期 |
| actual / artifacts | 退出码、断言、stdout/stderr、原始结果位置 |
| comparison | 比较字段/样本数、差异数、事先登记元数据排除清单 |
| result / reason | pass、fail、not_run；原因不得缺失 |

测试必须实际执行且命中预期用例，零发现用例不能算 pass。基线与候选使用同一组补充特征测试和输入。数值比较不因产品回放容差而放松。路径/时钟等例外须事前逐字段登记，不允许整份 manifest 或所有时间字段笼统排除。

## 导航任务 NavigationTrial

字段：任务 ID、领域、参与者类型（human/AI）、问题、预先核对的参考答案、实际答案、起止记录、索引版本、判定及证据。十二项分别覆盖六领域 × 两类参与者；正确答案含职责、实现入口和测试入口或明确缺失状态。

没有真实 human 结果时保持 not_run，AI 不可代填。参考答案与题目分开保存，执行时只给索引入口与问题；两个参与者均可按索引打开源文件核对。

## 交付结论 DeliveryConclusion

字段：交付源码版本、候选处置汇总、真实维护点减少、索引覆盖、SC-001—007 分项状态、验证引用、独立复核状态、科学状态和未解决事项/负责人/下一步。

关系：一个 ScopeRecord 对应多个 Candidate/IndexEntry；一个 Candidate 对应多个 VerificationRecord；IndexEntry 参与 NavigationTrial；DeliveryConclusion 聚合全部记录。文档检查成功不使 Candidate 自动变成已验证，工程测试也不改变科学状态。
