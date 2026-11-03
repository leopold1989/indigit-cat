# Agent 模型路由与配置边界

> 唯一现行规则入口。用户于 2026-10-29 14:37 UTC 确认：沿用 GPT-6.1 Sol 需求/设计/实现、DeepSeek V4 Flash 复核、Astra 仅生产链难题；GLM 全面停用，包含代理和 MCP 实验室。既有 DeepSeek V4 Pro 停用不变。此决定不授权自动启动、外部调用、费用或数据传输。

2026-10-24 已有角色分工，经 2026-10-29 用户确认继续沿用：允许模型为 `gpt-6.1-sol`（实现与设计链）、`deepseek/deepseek-v4-flash`（复核与证据链）和 `gpt-6-astra`（仅生产链难题升级）；生产与复核为 `high`，只读定位及构建为 `low`；`deepseek-v4-pro` 与 GLM 家族按用户决定停用。角色权限、流水线及交接物统一见 [AGENTS](../AGENTS.md)，项目契约见 [copilot-instructions](../.github/copilot-instructions.md)。

## 1. 仓库声明的配置

采用 Copilot CLI 原生 agents；不依赖旧 OMO 插件、OpenCode category 工具或其续跑机制。以下是仓内配置声明，不是本机运行成功或账号可用性的证明：

| 入口 | 管理内容 |
|---|---|
| [settings.json](../.github/copilot/settings.json) | 主模型 `gpt-6.1-sol`、`effortLevel: high`、`contextTier: default` |
| [原生 profiles](../.github/agents/) | 各角色的 model、`modelPolicy: required`、`reasoningEffort`、工具边界与 `include-custom-instructions: true` |
| [vehicle-lead profile](../.github/agents/vehicle-lead.agent.md) | 实际协调和派发协议 |
| [项目指令](../.github/copilot-instructions.md) | 项目契约、显式 effort 与独立复核要求 |

不要向仓库 settings 添加未经入口验证的 `subagents` 配置。模型目录、个人设置、托管策略和 CLI 版本可能影响实际行为；配置文件正确不等于运行时已按声明派发。

## 2. 现行角色模型与 effort

下表逐项对应现有九个原生 profile，保留既有决策；不是质量或成本排名。

| Agent ID | 声明模型 | effort |
|---|---|---|
| `vehicle-lead` | `gpt-6.1-sol` | high |
| `requirements-analyst` | `gpt-6.1-sol` | high |
| `physics-architect` | `gpt-6.1-sol` | high |
| `cpp-implementer` | `gpt-6.1-sol` | high |
| `parallel-implementer`（派发标签） | `gpt-6.1-sol` | high |
| `reference-researcher` | `deepseek-v4-flash` | high |
| `code-explorer` | `deepseek-v4-flash` | low |
| `simulation-reviewer` | `deepseek-v4-flash` | high |
| `build-runner` | `deepseek-v4-flash` | low |
| `twin-validation-pm` | `deepseek-v4-flash` | high |

生产链难题升级：`vehicle-lead`、`physics-architect`、`cpp-implementer` 可在有界难题上显式传 `model=gpt-6-astra`、`reasoning_effort=high`。`gpt-6-astra` 属 GPT 家族，只用于生产链，不用于把关 1/2。

`ux-designer` 仍为预留角色；启用条件见 AGENTS，届时选择支持图像输入且已核实的模型，原计划 effort 为 high。不能因存在角色提示词就派发。

## 3. 每次派发必须显式选择兼容 effort

- 每次 task 都传 `reasoning_effort`，包括通用 agent 和带 `model` 覆盖的调用；不能依赖 profile 或父会话继承。
- 并行实现不是角色替换：`parallel-implementer` 只处理登记过的独立文件范围；物理/数值核心仍由 `cpp-implementer`（GPT-6.1 Sol high，难题可升级 `gpt-6-astra`）负责。每个并行实例都必须声明 worktree、分支和互不重叠的写入范围。
- `parallel-implementer` 当前是派发标签，不是已注册的仓库原生 `agent_type`。在 Codex 中使用可用的 worker 角色并显式传 `model=gpt-6.1-sol`、`reasoning_effort=high`（难题用 `gpt-6-astra`）；宿主拒绝该组合时记录实际错误，不静默改回已停用的 GLM 或 `deepseek-v4-pro`。
- 定位/命令用 low；资料研究、需求/设计/实现/复核/证据一律 high；委派只用目标模型支持的 low/medium/high，不传 xhigh/max。DeepSeek V4 Flash 只支持 low/high；GPT 角色按 profile 使用 high。
- 模型不可用或 effort 被拒绝时停止该调用并记录错误；不得自动更换模型、服务或 fallback。任何替代须有适用的用户授权及当前入口兼容性证据，再显式选择并保持复核家族边界。
- 切换模型时同时核对 effort；旧日志支持列表不能保证当前入口兼容。显式兼容值仍被运行时覆盖时保留证据，不重复重试同一失败组合，也不省略 effort。
- 核对代理发现、实际 selected/configured 模型、effort 和权限；仅查看 Markdown 或选择 persona 不足以证明派发生效。

小任务直接完成；只为足够大且独立的范围委派，明确文件所有权、输入、交付证据及停止条件。避免重复搜索、嵌套代理链、并发重叠写入和无界续跑。完整协调规则保留在 vehicle-lead profile。

## 4. 模型家族与最终把关

现行设计/实现为 GPT 家族（`gpt-6.1-sol`，生产链难题可升级 `gpt-6-astra`），把关 1 与把关 2 均为 DeepSeek 家族。两道把关均与设计者和实现者不同家族，但把关 1 与把关 2 彼此同族；评审记录必须写明“两关同族”，不得宣称两关彼此独立。实际模型身份与输入证据决定独立性，角色名或 provider 前缀不能替代核查。

`deepseek-v4-pro` 和 GLM 家族停用；GLM 禁止用于代理派发、MCP 实验室、显式请求和回退。实验室 A 无获准替代，故 live A/B 停用并拒绝，不能用其他模型自动填补。DeepSeek Flash B 保留配置身份，不证明可用或自动授权调用；requested/effective 及实际返回别名必须按实记录。`gpt-6-astra` 属 GPT 家族，只用于生产链难题，不得用于把关 1/2，否则会把复核拉回设计/实现家族。第三审计模型保持 `disabled / reserved`。在引入第三家族前，两道最终结论无法做到三家族互不相关，保持“未经独立复核”，不得报告为科学完成。模型共识、路由冒烟和 CTest 均不等于科学验收；对外精度表述仍须适用证据卡。

`vehicle-lead` 写的战略、AGENTS、角色流程及本文件由用户审核，不以编排者自检批准。2026-10-29 的用户确认只确定本页分工和 GLM 停用范围，不改变科学验收或授予外部调用。

## 5. 启动入口与使用前核对

以下保留现有启动形式；先按 [ENVIRONMENT](ENVIRONMENT.md) 核对实际 CLI，再检查当前账号目录、模型/effort 兼容性和权限，本次未重跑：

```powershell
copilot --agent vehicle-lead --model gpt-6.1-sol --reasoning-effort high
```

新会话加载项目配置；既有会话按该 CLI 支持的重载/角色选择方式操作，再核对实际模型。保持明确主模型，不假定 Auto 能保留逐角色模型分工；专项启动也应显式指定对应模型和 effort。本文件不要求修改用户级配置或安装特定插件。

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

当前 9 个 Codex 角色保留中文描述和指令，内部 `name` 与 `nickname_candidates` 使用 ASCII。此版本会拒绝中文昵称并忽略整张卡。配置文件不等于左侧常驻卡片；派发与验证记录见 [角色矩阵](agents/ROLE_MODEL_MATRIX.md)。

## OMO 路由同步记录（2026-10-24，历史）

以下仅记录当时配置，不授权修改用户级配置、改变当前会话模型或自动执行派发；现行规则以本页顶部为准。

用户要求增加 GPT 生产工作量。主会话默认 gpt-6.1-sol / high；plan、metis、三个 worker、default、qa-executor 及项目生产角色使用 gpt-6.1-sol / high。explorer、code-explorer、build-runner 使用 deepseek/deepseek-v4-flash / low；librarian、momus、代码/视觉/最终复核及证据角色使用 deepseek/deepseek-v4-flash / high。QA 场景设计与实现由 GPT 负责，按既定命令执行构建仍由 Flash low 负责。

gpt-6-astra / high 仅用于生产链难题显式升级，不设为默认。两道最终门继续按 §4 记录两关同族与未经独立复核。此次同步 .omo/omo.jsonc、用户级已安装角色、供给账本及根模型；保留角色指令和权限。配置检查不等于实际模型调用成功，已打开会话可能缓存旧配置，新会话须核对模型回执。

## 共享沟通准则（2026-11-03）

所有模型与角色遵守 [AGENTS §1.2](../AGENTS.md#12-格赖斯合作原则全模型astra-可豁免) 的格赖斯合作原则；Astra（gpt-6-astra）可不遵守该段准则。此例外不改变既有真实性、权限、模型路由、推理强度、启停范围、资源预算或科学验收要求。派发任务时须传达同一准则及 Astra 例外；既有 DeepSeek 六条范围/复查/停止约束继续保留。
