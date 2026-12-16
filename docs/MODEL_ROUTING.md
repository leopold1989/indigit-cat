# Agent 模型路由与配置边界

**2026-12-16 更新**　仓库的 [Issue](https://github.com/leopold1989/indigit-cat/issues/111) 记录任务，不限定模型版本。分工按用户指派和[文件所有权](../AGENTS.md)执行。用户已取消工程交付的默认复核要求。独立解析计算、数值重放和科学证据各有验收条件，继续分别交付。

## 1. 仓库声明的配置

先查任务所在环境。以下文件能证明检出时的配置内容，不能证明正在执行的会话、账号权限或服务端可用版本。

| 入口 | 用途 |
|---|---|
| [Copilot CLI 设置](../.github/copilot/settings.json) | 保存该入口的默认模型、effort 与上下文设置。文件中的 `gpt-6.1-sol` 是现有配置值，不用来判断最新版本 |
| [Copilot 原生角色](../.github/agents/) 与 [Codex 原生角色](../.codex/agents/) | 两套格式分别维护。角色的模型、权限和工具限制按实际加载配置核对 |
| [协调者说明](../.github/agents/vehicle-lead.agent.md)和[项目契约](../.github/copilot-instructions.md) | 写入范围、委派前提、验收与证据 |
| [角色矩阵](agents/ROLE_MODEL_MATRIX.md) | 根据任务选择职责和技能，查阅旧环境的验证记录 |

本次整理保留原生配置文件的模型字段。不要向项目设置添加未经验证的 `subagents` 配置，不要据旧示例改动个人配置。2026-10-29 的[旧版分工和命令](https://github.com/leopold1989/indigit-cat/blob/40b2c7790c520db00cfb2cf53e60890162e591cd/docs/MODEL_ROUTING.md)仅供追溯。

<a id="2-现行角色模型与-effort"></a>

## 2. 任务分配与运行回执

- **Issue**　写设计问题、负责人或所需角色、允许路径、唯一输入、依赖、预算、验收条件与交付物。模型升级不应导致任务失效。不要把旧配置表、运行命令或推荐版本复制成领取条件。
- **执行**　按授权使用实际会话。需要委派时核对可用角色、配置约束、账号权限、兼容的 effort 和授权范围。不能从“Codex”或其他执行器名称推断模型版本。`parallel-implementer` 是独立写入范围的分工标签，不保证存在同名原生角色。`ux-designer` 仍预留，启用前须确认图像输入能力。
- **回执**　按子单记录真实版本、工作树、提交、修改、测试和证据。要求记录模型与 effort 时只写可核实的运行信息，缺失填 `unknown`。声明值、运行值与拒绝原因分开写。不能把配置声明当成调用成功。

## 3. 每次派发必须显式选择兼容 effort

仅在有明确分工且各自能独立验收时委派。先登记写入范围、输入、停止条件和交接物，共享文件只由一人修改。每次派发显式传 `reasoning_effort`，不依赖父会话继承。定位与命令执行用 low，需求、资料、设计、实现、按需复核与证据判断用 high。只用目标入口支持的 low、medium 或 high，不传 xhigh 或 max。

模型不可用、权限不足或 effort 被拒时，停止该调用并保留原始原因。不得静默换模型、切换服务或回退。实际需要替代时，须有适用的用户授权和目标入口兼容性证据。

<a id="4-模型家族与最终把关"></a>

## 4. 复核、科学声明与停用范围

工程交付依据任务要求和实际检查。RD72 无须额外复核。[#114](https://github.com/leopold1989/indigit-cat/issues/114) 独立推导解析对照，[#117](https://github.com/leopold1989/indigit-cat/issues/117) 核验原生记录及重放。二者都不承担默认评审职责。

若用户另行要求独立结论，按 [AGENTS §5](../AGENTS.md#5-独立性规则) 核对实际模型家族。两项把关彼此同族时必须披露。证据不足时标明未经独立复核。外部精度表述仍须有对应证据卡。协调者不能自行批准自己撰写的战略或流程变更。

`deepseek-v4-pro` 与 GLM 家族继续停用。GLM 禁令覆盖代理、MCP 实验室、显式请求和回退。实验室 A 无获准替代，在线 A/B 仍停用。保留 B 的配置不构成调用授权。Astra 仅限获授权的生产难题，不承担独立把关。第三审计模型仍未启用。

## 5. 启动入口与使用前核对

先读[环境清单](ENVIRONMENT.md)和[接手说明](AGENT_HANDOFF.md)。核对当前检出中的角色文件与实际运行时可见角色。历史命令、个人缓存、旧 OMO 插件和 OpenCode 工具都不是本轮依赖。RD72 只在指定的 GitHub 子单手动领取，不启动模型实验或自动领单流程。

## 6. 历史证据与原文入口

[整理前完整原文（第 1–9 节）](archive/2026-10-18/original/docs/MODEL_ROUTING.md) 保留以下可追溯细节，均按原日期阅读：

| 原文范围 | 历史内容与边界 |
|---|---|
| §1–6（2026-10-11 起） | 旧插件停用/恢复、ACP 目录、七角色冒烟、成本字段、专项启动和官方参考；不表示当前账号/机器可用，不是价格承诺 |
| §2.1（2026-10-12 后） | Gemini xhigh 的云端 HTTP400，以及本地 high 亦被拒绝的证据；不证明托管任务已修复 |
| §7–8（2026-10-12/13） | 产品层角色新增、九角色发现及 Grok/high 派发；当时无 Claude/Opus，不能外推当前目录或称为 Opus 编排 |
| §9（2026-10-14） | Codex/LazyCodex 个人路由、目录/SDK、用户级备份恢复和 bootstrap 命令；只属历史个人配置，不是现行仓库配置或安装指引 |

本轮未核实旧目录、SDK 或插件运行状态，未测成本/质量。历史个人根模型、上下文和计划 effort 不覆盖上面的仓库声明；不据此修改用户 `CODEX_HOME` 或运行 bootstrap。所有构建工具前提仍以 ENVIRONMENT 为准。

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="copilot-cli-原生多模型分工"></a>[Copilot CLI 原生多模型分工](archive/2026-10-18/original/docs/MODEL_ROUTING.md#copilot-cli-原生多模型分工)
- <a id="1-方案与配置范围"></a>[1. 方案与配置范围](archive/2026-10-18/original/docs/MODEL_ROUTING.md#1-方案与配置范围)
- <a id="2-推荐角色与模型"></a>[2. 推荐角色与模型](archive/2026-10-18/original/docs/MODEL_ROUTING.md#2-推荐角色与模型)
- <a id="21-云端失败证据与限制"></a>[2.1 云端失败证据与限制](archive/2026-10-18/original/docs/MODEL_ROUTING.md#21-云端失败证据与限制)
- <a id="3-已核实的模型目录"></a>[3. 已核实的模型目录](archive/2026-10-18/original/docs/MODEL_ROUTING.md#3-已核实的模型目录)
- <a id="4-使用方式"></a>[4. 使用方式](archive/2026-10-18/original/docs/MODEL_ROUTING.md#4-使用方式)
- <a id="5-项目阶段分工与成本控制"></a>[5. 项目阶段分工与成本控制](archive/2026-10-18/original/docs/MODEL_ROUTING.md#5-项目阶段分工与成本控制)
- <a id="6-官方依据与兼容性"></a>[6. 官方依据与兼容性](archive/2026-10-18/original/docs/MODEL_ROUTING.md#6-官方依据与兼容性)
- <a id="61-本机运行证据"></a>[6.1 本机运行证据](archive/2026-10-18/original/docs/MODEL_ROUTING.md#61-本机运行证据)
- <a id="7-产品层角色与多-agent-协同2026-10-12-新增"></a>[7. 产品层角色与多 agent 协同（2026-10-12 新增）](archive/2026-10-18/original/docs/MODEL_ROUTING.md#7-产品层角色与多-agent-协同2026-10-12-新增)
- <a id="8-原生编排入口与执行协议2026-10-13"></a>[8. 原生编排入口与执行协议（2026-10-13）](archive/2026-10-18/original/docs/MODEL_ROUTING.md#8-原生编排入口与执行协议2026-10-13)
- <a id="81-本轮运行证据"></a>[8.1 本轮运行证据](archive/2026-10-18/original/docs/MODEL_ROUTING.md#81-本轮运行证据)
- <a id="9-codex--lazycodex-编排配置2026-10-14"></a>[9. Codex / LazyCodex 编排配置（2026-10-14）](archive/2026-10-18/original/docs/MODEL_ROUTING.md#9-codex--lazycodex-编排配置2026-10-14)
- <a id="91-配置位置与生效方式"></a>[9.1 配置位置与生效方式](archive/2026-10-18/original/docs/MODEL_ROUTING.md#91-配置位置与生效方式)
- <a id="92-角色与模型"></a>[9.2 角色与模型](archive/2026-10-18/original/docs/MODEL_ROUTING.md#92-角色与模型)
- <a id="93-与独立性规则的关系"></a>[9.3 与独立性规则的关系](archive/2026-10-18/original/docs/MODEL_ROUTING.md#93-与独立性规则的关系)
- <a id="94-本轮证据与限制"></a>[9.4 本轮证据与限制](archive/2026-10-18/original/docs/MODEL_ROUTING.md#94-本轮证据与限制)

</details>

## Codex 原生角色配置（2026-10-19）

Codex 使用项目 `.codex/agents/*.toml` 和本机 `~/.codex/agents/*.toml`，Copilot CLI 使用 `.github/agents/*.agent.md`。两种格式分别维护；Markdown 角色卡不能直接当作 Codex TOML。

当时的 9 个 Codex 角色保留中文描述和指令，内部 `name` 与 `nickname_candidates` 使用 ASCII。当时的 CLI 版本会拒绝中文昵称并忽略整张卡。配置文件不等于左侧常驻卡片；派发与验证记录见 [角色矩阵](agents/ROLE_MODEL_MATRIX.md)。

## OMO 路由同步记录（2026-10-24，历史）

以下仅记录当时配置，不授权修改用户级配置、改变当前会话模型或自动执行派发；现行规则以本页顶部为准。

用户要求增加 GPT 生产工作量。主会话默认 gpt-6.1-sol / high；plan、metis、三个 worker、default、qa-executor 及项目生产角色使用 gpt-6.1-sol / high。explorer、code-explorer、build-runner 使用 deepseek/deepseek-v4-flash / low；librarian、momus、代码/视觉/最终复核及证据角色使用 deepseek/deepseek-v4-flash / high。QA 场景设计与实现由 GPT 负责，按既定命令执行构建仍由 Flash low 负责。

gpt-6-astra / high 仅用于生产链难题显式升级，不设为默认。当时的两道把关同属一个家族，沿用原记录的独立性限制。此次同步 .omo/omo.jsonc、用户级已安装角色、供给账本及根模型；保留角色指令和权限。配置检查不等于实际模型调用成功，已打开会话可能缓存旧配置，新会话须核对模型回执。

## 共享沟通准则（2026-11-03）

所有模型与角色遵守 [AGENTS §1.2](../AGENTS.md#12-格赖斯合作原则全模型astra-可豁免) 的格赖斯合作原则；Astra（gpt-6-astra）可不遵守该段准则。此例外不改变既有真实性、权限、模型路由、推理强度、启停范围、资源预算或科学验收要求。派发任务时须传达同一准则及 Astra 例外；既有 DeepSeek 六条范围/复查/停止约束继续保留。
