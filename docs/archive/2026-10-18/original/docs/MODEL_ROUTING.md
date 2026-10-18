> HISTORICAL SNAPSHOT / 历史原文：`docs/MODEL_ROUTING.md` @ `8752261`. [归档说明](../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# Copilot CLI 原生多模型分工

## 1. 方案与配置范围

采用 Copilot CLI 原生自定义 agents，不依赖 `oh-my-openagent-copilot`。角色设计借鉴 OMO 的协调、研究、实现和复核分工，但不复制其 OpenCode 专用 category 工具、动态路由或循环机制。

- `.github/copilot/settings.json`：本项目主模型、默认推理强度和上下文档位。
- `.github/agents/*.agent.md`：每个角色的模型、推理强度、工具边界和项目约束。
- `.github/copilot-instructions.md`：项目契约和委派规则。

没有修改用户级模型配置或认证。迁移检查发现旧 OMO 插件的 `preToolUse` hook 报错，阻断原生代理调用；本机对裸插件名和直接安装来源尝试项目级禁用后仍未生效，因此未保留未经证实有效的禁用配置。已通过官方命令 `copilot plugin disable oh-my-openagent-copilot` 停用该插件，保留安装，未关闭其他 hooks。

此插件停用是用户级变化，会影响当前用户的其他项目；新会话生效，当前会话需要重启。若需恢复旧插件，可执行 `copilot plugin enable oh-my-openagent-copilot`，但重新启用后应先解决其 hook 错误再使用原生派发。

官方配置参考列出的仓库可覆盖字段不包含 `subagents`。因此不把 `subagents.agents` 写入项目 settings 后声称生效，而用原生 agent frontmatter 设置逐角色模型。

## 2. 推荐角色与模型

| Agent ID | 模型 | 推理强度 | 工作范围 |
|---|---|---|---|
| `vehicle-lead` | `gpt-6.1-sol` | medium | 默认入口、范围控制、任务拆分、整合与最终验收 |
| `physics-architect` | `gpt-6.1-sol` | high | 只读物理/数值设计，坐标、能量、求解和验证方案 |
| `cpp-implementer` | `gpt-6.1-sol` | high | 有界 C++ 实现及直接相关测试 |
| `reference-researcher` | `gpt-6-luna` | medium | 官方技术文档和车型数据核查，只读 |
| `code-explorer` | `gpt-5.4-mini` | low | 代码定位和关系检索，只读 |
| `simulation-reviewer` | `kimi-k3` | high | 不同模型家族的独立正确性/科学有效性复核，只读 |
| `build-runner` | `gpt-5-mini` | low | 执行已有验证命令，返回事实和错误日志 |

这是按任务风险与当前目录设计的初始分配，不是已完成质量基准测试后的排名。关键物理设计与实现不优先使用轻量模型；复核采用不同模型家族以增加独立视角，但模型之间意见一致不能替代解析测试、收敛研究和试验数据。

各角色声明 `modelPolicy: required`，按官方语义要求使用声明模型；模型不可用时应显式处理，不能假定锁在所有版本/入口都生效。所有角色声明 `include-custom-instructions: true`，使子代理也接收本项目指引。只读角色不授予 edit/execute；执行角色的命令范围还受 CLI 权限控制。

本机检查发现：只声明 profile 的 `reasoningEffort` 时，子代理可能继承主会话推理强度，而不是应用表中的目标强度。`vehicle-lead` 因此在 task 调用中显式传入 `reasoning_effort`；已验证对物理设计与 Kimi 复核的显式 high 派发生效。不要仅通过查看 Markdown 宣称推理档位已经应用。

此规则适用于**每次 task 调用**，包括通用 agent 和显式 `model` 覆盖：定位/命令用 `low`，研究用 `medium`，设计/实现/复核用 `high`，且必须符合目标模型支持范围。委派不使用 `xhigh`/`max`，不继承父会话档位；切换模型时也须显式选择兼容档位，不能只换模型。

### 2.1 云端失败证据与限制

2026-10-12 的 [Copilot job 114691502078](https://github.com/leopold1989/indigit-cat/actions/runs/38213096477/job/114691502078) 因 `gemini-3.8-flash` 收到 `reasoning_effort: xhigh` 返回 HTTP 400，随后整个会话以退出码 1 结束；日志明确列出支持值为 `low medium high`。这是模型/推理档位不兼容，不是 C++ 构建失败。项目 settings 的默认 `medium` 不能保证覆盖运行中会话或子代理继承的档位，因此每次派发都必须显式传值。

仓库指令只能约束派发行为，不能修补托管 Copilot 运行时；若显式兼容档位仍被运行时覆盖，应保留实际请求/错误证据并向 Copilot 反馈，不反复重试同一不支持的组合。此修正不改变模型家族独立性要求，也不构成车辆科学验证。

本次修复在当前 task 工具中显式派发 `gemini-3.8-flash` + `high`，却在模型切换阶段收到 `Reasoning effort 'high' is not supported for model 'gemini-3.8-flash'`，未执行 prompt。因此旧日志的支持列表不能当作当前入口的兼容保证，Gemini 冒烟检查未通过。遇到此情况，按角色表选择当前入口支持的模型/显式档位，并保留跨家族复核；不要省略档位来恢复继承，也不要宣称托管 job 已修复或已重跑成功。

## 3. 已核实的模型目录

2026-10-11 使用本机登录账号，通过 Copilot CLI ACP 的 `initialize` 和 `session/new` 查询模型目录；未发送推理 prompt。以下是返回的 enabled 模型快照，不代表所有 Copilot 账号的统一列表。

| 分组 | 模型 ID |
|---|---|
| Auto | `auto` |
| GPT-6 | `gpt-6.1-sol`、`gpt-6-sol`、`gpt-6-luna`、`gpt-6-astra` |
| GPT-5.6 | `gpt-5.6-sol`、`gpt-5.6-terra`、`gpt-5.6-luna` |
| 其他 GPT | `gpt-5.5`、`gpt-5.4`、`gpt-5.4-mini`、`gpt-5.3-codex`、`gpt-5-mini` |
| MAI | `mai-code-1.1-flash` |
| Gemini | `gemini-3.8-flash`、`gemini-3.7-flash` |
| Grok | `grok-4.7`、`grok-4.6`、`grok-4.5` |
| Kimi | `kimi-k3` |

Claude 出现在 CLI 静态帮助的候选枚举中，但未出现在本次账号实际可用目录，因此不将其写入配置。订阅名称不能替代账号级模型查询。

服务元数据本次对 `gpt-5-mini` 返回 `copilotUsage: 0x`，对 `gpt-5.4-mini` 返回 `0.33x`，对 Gemini Flash 返回 `14x`。这些字段不是 token 单价，也不是固定账单承诺；不因模型名称带 Flash 就假设它在当前账号更便宜。实际消耗、限制和未来变更以 `/usage`、`/limits` 和当前模型目录为准。

## 4. 使用方式

从项目根目录重新启动 CLI，以加载新的 agents 和项目配置：

```powershell
copilot --agent vehicle-lead --model gpt-6.1-sol --reasoning-effort medium
```

在已有交互会话中，可使用 `/restart` 重载，再通过 `/agent` 选择 `vehicle-lead`。`/subagents` 可查看模型分配和模型锁；模型来自各 agent 的定义，不需要把全局 defaults 全部改成昂贵模型。

需要单一专项任务时可直接启动对应角色：

```powershell
copilot --agent physics-architect --model gpt-6.1-sol --reasoning-effort high
copilot --agent reference-researcher --model gpt-6-luna --reasoning-effort medium
copilot --agent cpp-implementer --model gpt-6.1-sol --reasoning-effort high
copilot --agent simulation-reviewer --model kimi-k3 --reasoning-effort high
```

直接选择 agent 的 ACP 检查中，切换 persona 没有同时切换主会话模型/推理档位，因此单角色启动命令显式传入两者。交互界面切换角色后也应核对 `/model`，不能把 root persona 选择当作已验证的子代理派发。

保持主模型为明确的 `gpt-6.1-sol`，而不是 Auto。官方参考说明 Auto 会影响子代理模型继承，不能在 Auto 下假定逐角色模型仍按此表执行。个人 `/subagents`、显式调用参数、托管策略及工具版本也会影响行为；发生冲突时以实际配置/错误为准，不宣称无条件强制路由。

原生工具负责运行代理；这些文件不是自动调用全部角色的固定流水线。角色名称出现在说明中不会自行产生并行任务。

## 5. 项目阶段分工与成本控制

| 当前任务 | 分工 | 必须取得的证据 |
|---|---|---|
| M0 数据准备 | lead + researcher | BMW 330i / Model 3 后驱的准确身份、官方来源、缺失项与许可状态 |
| 物理/求解器决策 | lead + architect；重大决策再 reviewer | 方程/假设、数据需求、解析与收敛验收案例 |
| C++ 功能落地 | 一个 implementer；需要时 runner | 实际改动、可执行的针对性验证和失败处理 |
| 高风险物理改动 | implementer + 独立 reviewer | 对具体 diff 的复核，以及测试/基准结果 |
| 代码位置问题 | 直接处理；复杂独立检索再 explorer | 文件/行号和关系，不生成架构猜测 |
| 编译/测试日志 | runner | 实际命令和退出结果；没有源码时明确不可执行 |

- 小任务直接完成，不走“研究 → 规划 → 审核 → 实现 → 再审核”的全套流水线。
- 只对独立、足够大的任务分配独立上下文；避免父代理重复搜索同一范围。
- 默认一次一个实现者；有明确不同文件/模块所有权时才并行写入。
- 不启动嵌套代理链，不默认启用 fleet、工作流或无限续跑。并发约束是委派策略，不伪装成已配置的运行时硬上限。
- 上下文默认档位，不默认启用 long_context 或 max 推理；需要升级时先明确证据不足或复杂度原因。
- 研究代理交付值、单位、车型身份与来源；轻量模型失败时由主代理接手，不让其猜测填空。
- 当前仍是蓝图；构建/测试代理不能将架构中的未来命令当作已存在的工具链。

## 6. 官方依据与兼容性

- [Copilot CLI 自定义 agents 创建与使用](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/create-custom-agents-for-cli)
- [Copilot CLI agent frontmatter 与模型优先级](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-agents-reference)
- [用户与仓库 settings 支持范围](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference)
- [Copilot 插件格式](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/about-cli-plugins)

### 6.1 本机运行证据

- CLI 已发现全部七个原生角色，且所有配置模型都在本次账号 enabled 目录中。
- 无项目读写的微型派发检查中，`subagent.started/configured/completed` 事件证实 `code-explorer` 使用 `gpt-5.4-mini`、研究角色使用 `gpt-6-luna`、复核角色使用 `kimi-k3`、命令角色使用 `gpt-5-mini`。
- `physics-architect` 使用 `gpt-6.1-sol`；显式 `reasoning_effort: high` 后，物理角色与复核角色的 configured 事件均报告 high。
- 停用旧 OMO 后，上述调用成功完成；未运行车辆仿真、C++ 构建或科学精度验证。

这些证据验证模型路由与配置兼容性，不证明所选模型在项目上的质量最优。仅 JSON/YAML 语法正确不足以证明实际派发；配置变更后重新检查代理发现、所选模型和权限，并记录限制。

## 7. 产品层角色与多 agent 协同（2026-10-12 新增）

角色清单、写入范围和交接物以根目录 `AGENTS.md` 为准；详细提示词见 `docs/agents/`。产品层分工：

| 岗位 | 处理方式 | 承担者 |
|---|---|---|
| 产品战略经理 | 兼任，阶段门评审时启用 | `vehicle-lead` |
| 技术产品经理 | 兼任（与原调度职责重叠） | `vehicle-lead` |
| AI Agent 产品经理 | 兼任，低频（换模型或流程出问题时） | `vehicle-lead` |
| 产品需求分析经理 | 独立 agent | `requirements-analyst` |
| 汽车数字孪生产品经理（收窄为验证与数据产品负责人） | 独立 agent | `twin-validation-pm` |
| 用户体验设计经理 | 预留；历史内测计划仅保存候选，不绕过AGENTS启用条件 | `ux-designer` |

| Agent ID | 计划模型 | 当前可用替代 | 推理强度 |
|---|---|---|---|
| `requirements-analyst` | `grok-4.7` | 不静默替换 | high |
| `twin-validation-pm` | `grok-4.7` | 不静默替换 | high |
| `ux-designer`（预留） | 启用时选支持图像输入的已核实模型 | — | high |

- **模型核实（2026-10-13 更新）：** 本机 CLI 1.0.95 的 ACP `initialize` / `session/new` 实时目录仍无 Claude/Opus；所有者已同意使用其他模型替代。主编排继续使用 `gpt-6.1-sol`，两个产品角色已创建 `.github/agents/*.agent.md` 原生 profile，均使用目录中 enabled 的 `grok-4.7`。这是可用性选择，**未做质量基准**；不得称为 Opus 编排。将来切换 Opus 须先核实目标入口目录、推理兼容性和实际派发，不能只改模型字符串。
- **独立性：** 把关 1（`simulation-reviewer`，`kimi-k3`）和把关 2（`twin-validation-pm`）都与 GPT 家族的设计者和实现者不同家族；两道把关之间也尽量不同家族。
- **Codex 等单一家族环境：** 如果环境只能使用一个模型家族，可以在其中完成需求、设计、实现和构建；但两道把关的最终结论必须在能选择其他家族的环境（例如 Copilot CLI）中重新执行，结论写进 PR。做不到时，该改动标为"未经独立复核"，不得报告为完成。Codex 中实际可用的模型须在该环境实测，本文件不预设。
- **`vehicle-lead` 兼任的约束：** 它写的 `docs/STRATEGY.md`、`AGENTS.md`、`docs/agents/*` 和本文件不由自己复核，由用户审核。

## 8. 原生编排入口与执行协议（2026-10-13）

这是类似 OMO 的角色分工与编排方式，不是安装旧插件或复刻其运行时。实际调度由 Copilot CLI 的原生 task 子代理执行，协调规则位于 `.github/agents/vehicle-lead.agent.md`。

```powershell
copilot --agent vehicle-lead --model gpt-6.1-sol --reasoning-effort medium
```

使用新会话加载新增角色；旧会话可 `/restart` 后选择 `/agent vehicle-lead`，并核对 `/model`。不修改用户级设置、不写仓库 `subagents` 配置、不自动打开全权限或无限续跑。

| 工作 | 派发角色 | 默认模型 / 显式 effort |
|---|---|---|
| 拆分、依赖、所有权、结果整合 | vehicle-lead | GPT-6.1 Sol / medium |
| 需求条目 | requirements-analyst | Grok 4.7 / high |
| 物理与数值设计、C++ 实现 | physics-architect / cpp-implementer | GPT-6.1 Sol / high |
| 官方来源研究 | reference-researcher | GPT-6 Luna / medium |
| 代码定位 | code-explorer | GPT-5.4 mini / low |
| 构建与测量 | build-runner | GPT-5 mini / low |
| 独立代码/科学正确性复核 | simulation-reviewer | Kimi K3 / high |
| 独立证据卡与状态提案 | twin-validation-pm | Grok 4.7 / high |

协调者按任务选角色，默认沿用 profile 模型；不得为了“多模型”把小任务拆碎。多步任务使用会话 todo 和真实依赖；独立只读工作可并行，同一时刻一个实现者。专业角色不再派发下一层。

科学功能按 REQ → 必要的 DES → 实现 → 构建/测量 → 代码复核 → 证据卡 → 状态更新执行；明确修复任务可不新建 REQ，小文档任务可跳过无关阶段。复核必须收到实际 diff/status 与新增文件内容。失败后只将具体问题回交同目标实现者，重新执行受影响检查并复核更新后的 diff；没有新证据时停止重复重试。

每次 task 显式传入兼容的 low/medium/high；模型不可用或 effort 不兼容时明确阻塞。任何临时换模必须基于当前入口证据、显式传 `model`，且保持复核/证据把关与设计及实现家族独立。子代理返回结果须读取，执行证据、代码复核和科学验证分别记录。

### 8.1 本轮运行证据

- CLI 1.0.95 的新 ACP 会话发现九个原生角色，含新增 `requirements-analyst` / `twin-validation-pm`；路由表使用的六个模型均在实时目录中。
- 使用 `--agent vehicle-lead --model gpt-6.1-sol --reasoning-effort medium` 执行只读派发冒烟，禁止写文件、shell 和 URL 工具；主模型发出恰好两次同步 task，均显式 `reasoning_effort=high`，未覆盖 `model`。
- JSONL 实际事件中，两个子代理的 `subagent.started` / `subagent.configured` / `subagent.completed` 均匹配：`requirements-analyst` → `grok-4.7/high`、`twin-validation-pm` → `grok-4.7/high`。父代理读取两项结果后退出 0，未改变项目文件。
- 本轮只证明发现和派发，不是完整开发流水线验收或科学验证。模板中文在冒烟返回中出现乱码，中文读取/输出编码需另行核查；不将该输出作为正式证据卡。
- 本轮没有修改物理、数值、测试或 UI；跳过 simulation-reviewer。编排规则仍需所有者审核，不把编排者自检当作独立复核。

## 9. Codex / LazyCodex 编排配置（2026-10-14）

第 1–8 节是 Copilot CLI 的原生 agent 分工。本节记录 Codex 侧用 LazyCodex（omo 插件 5.1.32）实现的同类分工：角色名是 LazyCodex 原生角色，模型从 Codex 的 `opencodex-catalog.json` enabled 目录中选取。用户要求编排用 `gpt-6-astra` 保证质量，其余工作按已有模型目录下沉分配。

### 9.1 配置位置与生效方式

| 项 | 位置 | 说明 |
|---|---|---|
| 角色路由 | `D:\数字汽车\.omo\omo.jsonc` | 项目级配置，`[codex].agents.<角色>` 覆盖；`.omo/` 已在 `.gitignore` 中，只在本机生效 |
| 编排器模型 | `%CODEX_HOME%\config.toml` 根设置 | Codex 主会话就是 LazyCodex 的协调者，设为 `gpt-6-astra` |
| 落盘结果 | `%CODEX_HOME%\agents\*.toml`、`.lazycodex-agent-models.json` | 由 omo bootstrap 供给写入，运行时不再读 `omo.jsonc` |

`omo.jsonc` 只在 omo 的 bootstrap 供给流程里被消费（`components/bootstrap/dist/cli.js` 的 `linkBundledAgentsStep` → `applyAgentOverride`）。改完必须重跑一次供给，否则已安装的 agent 定义不变。工作目录为本仓库，用 Codex 自带的 Node：

```powershell
$env:PLUGIN_ROOT = "$env:USERPROFILE\.codex\plugins\cache\sisyphuslabs\omo\5.1.32"
$env:PLUGIN_DATA = "$env:USERPROFILE\.codex\plugins\data\omo-sisyphuslabs"
$env:CODEX_HOME  = "$env:USERPROFILE\.codex"
node "$env:PLUGIN_ROOT\components\bootstrap\dist\cli.js" worker --once
```

### 9.2 角色与模型

| LazyCodex 角色 | 模型 | 强度 | 职责与理由 |
|---|---|---|---|
| 编排器（Codex 主会话） | `gpt-6-astra` | high（计划模式 xhigh） | 任务拆分、依赖与所有权判断、结果整合；按用户要求用最强模型保证质量 |
| `plan` | `gpt-6.1-sol` | high | 设计尚未收敛时的规划顾问，产出可执行计划 |
| `explorer` | `gpt-6-luna` | low | 只读代码定位，低成本高频 |
| `librarian` | `gpt-6-luna` | medium | 外部文档与开源实现研究 |
| `lazycodex-worker-low` | `gpt-6-luna` | low | 单点修复、样板、配置类小改动 |
| `lazycodex-worker-medium` | `gpt-6.1-sol` | medium | 既有层次内的常规功能 |
| `lazycodex-worker-high` | `gpt-6.1-sol` | high | 大改动、跨模块重构 |
| `default`（未指定角色的回退） | `gpt-6.1-sol` | medium | 由 `worker-medium` 派生，不能单独覆盖 |
| `metis` | `github-copilot/grok-4.7` | high | 计划前的矛盾、歧义与执行风险分析 |
| `momus` | `github-copilot/kimi-k3` | high | 计划可执行性复核 |
| `lazycodex-code-reviewer` | `github-copilot/kimi-k3` | high | 代码与测试的独立复核（把关 1） |
| `lazycodex-gate-reviewer` | `github-copilot/grok-4.7` | high | 交付前的最终把关复核（把关 2） |
| `lazycodex-qa-executor` | `gpt-6.1-sol` | high | 真实场景手动 QA 与证据记录 |
| `lazycodex-clone-fidelity-reviewer` | `github-copilot/kimi-k3` | high | 克隆与设计保真复核 |

### 9.3 与独立性规则的关系

设计与实现（`plan`、`worker-*`、`qa-executor`、`default`）都在 GPT 家族；`lazycodex-code-reviewer`（Kimi K3）和 `lazycodex-gate-reviewer`（Grok 4.7）都不与实现同家族，两道把关之间也不同家族，符合 AGENTS.md 第 5 节。

主会话的 `gpt-6-astra` 同属 GPT 家族，因此编排者自检不算独立复核；对外的精度表述仍必须先有 `twin-validation-pm` 的证据卡。

这是可用性与成本的分配，不是质量基准测试结果。模型之间意见一致不能替代解析测试、收敛研究和试验数据。

### 9.4 本轮证据与限制

写入 `.omo/omo.jsonc` 后重跑一次 bootstrap 供给，`%CODEX_HOME%\agents\*.toml` 与 `.lazycodex-agent-models.json` 按上表改写，共 12 个角色。

会话内的 `spawn_agent` 角色目录实时报告各角色的模型与强度：explorer → gpt-6-luna/low、librarian → gpt-6-luna/medium、plan → gpt-6.1-sol/high、metis → grok-4.7/high、momus → kimi-k3/high、worker-low → gpt-6-luna/low、worker-medium → gpt-6.1-sol/medium、worker-high → gpt-6.1-sol/high、code-reviewer → kimi-k3/high、clone-fidelity-reviewer → kimi-k3/high、qa-executor → gpt-6.1-sol/high、gate-reviewer → grok-4.7/high、default → gpt-6.1-sol/medium，并标注这些设置不可在调用时更改，即确实来自角色定义。这验证了路由配置被 Codex 读取，不等于已经做过质量评估。

根模型改为 `gpt-6-astra`、`model_context_window = 600000`、`model_reasoning_effort = "high"`、`plan_mode_reasoning_effort = "xhigh"`，与插件管理的 `model-catalog.json` 当前档一致，避免后续供给把根模型判为待迁移配置。`model_context_window` 在 Codex 二进制中存在（26 处），不是未知键。

根模型是用户级改动，影响本账号的所有项目；备份为 `%CODEX_HOME%\config.toml.backup-before-lazycodex-routing-20261014`，要回退可恢复该文件。

本轮没有运行车辆仿真、C++ 构建或科学精度验证，也没有测量耗时或成本变化；不给更快或更好的量化结论。

改动留在工作区，与仓库里已有的其他在途改动分开，由所有者决定是否入库。
