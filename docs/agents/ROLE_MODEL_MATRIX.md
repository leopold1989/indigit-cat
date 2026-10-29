# 角色卡、模型与技能矩阵

规则入口以 [MODEL_ROUTING](../MODEL_ROUTING.md) 为准；本表分工为 2026-10-24，2026-10-29 用户确认沿用且 GLM 在实验室也全面停用。允许模型为 GPT（`gpt-6.1-sol`，生产链难题 `gpt-6-astra`）与 DeepSeek（`deepseek-v4-flash`）；`deepseek-v4-pro` 与 GLM 已停用。本文记录配置设计及第 6.3 节列明的实际验证范围；未执行的角色任务不视为通过。`parallel-implementer` 仅表示可并行处理互不重叠的文件范围，不改变两道把关的家族边界；两关同族，不是彼此独立。

## 1. 设计原则

- 生产链（需求、设计、实现）统一使用 `gpt-6.1-sol`，复核链（代码复核、证据把关）统一使用 `deepseek-v4-flash`，使两道把关与设计者、实现者分属不同家族。生产链难题可显式升级到 `gpt-6-astra`。
- 只读、低风险、高频任务使用 `deepseek-v4-flash` low；需要物理/数值判断的复核同样使用 `deepseek-v4-flash` high（`deepseek-v4-pro` 与 GLM 已停用）。
- 每个角色只加载与职责直接相关的技能；构建执行和代码定位不加载领域技能，避免把专业判断带进只读执行角色。
- 角色卡的 `model` 是声明；每次派发仍须显式传兼容的 `reasoning_effort`，并核对实际模型，不能依赖继承或 Auto。

## 2. 角色矩阵

| 角色 | 职责 | 模型 | effort | 加载技能 | 写入范围 |
|---|---|---|---|---|---|
| `vehicle-lead` | 范围、依赖、派发、集成与最终报告 | `gpt-6.1-sol` | high | `simulation-project-delivery` | `docs/AGENTS`/战略/流程类文件；不写代码 |
| `requirements-analyst` | 编号需求、验收引用、排除项与依赖 | `gpt-6.1-sol` | high | `simulation-project-delivery`；`parameter-calibration`；`unit-dimensional-analysis` | `docs/requirements/*` |
| `physics-architect` | 物理假设、模型边界、数值方法与验收设计 | `gpt-6.1-sol` | high | `vehicle-aero`；`tire-model-pacejka`；`ode-integrator-selection`；`numerical-stability`；`linear-algebra-solvers`；`convergence-study` | `docs/design/*` |
| `cpp-implementer` | 有界 C++ 实现与直接相关测试 | `gpt-6.1-sol` | high | `tire-model-pacejka`；`ode-integrator-selection`；`numerical-stability`；`linear-algebra-solvers`；`unit-dimensional-analysis` | `src/`、`include/`、`tests/`、`adapters/`、`CMakeLists.txt`、`tools/` |
| `parallel-implementer` | 独立文件范围内的适配器、测试、脚本与机械改动 | `gpt-6.1-sol` | high | `unit-dimensional-analysis`；`parameter-calibration` | 仅限派发时登记的文件/目录；不得与其它实例重叠 |
| `simulation-reviewer` | 把关 1：独立检查代码与科学正确性 | `deepseek-v4-flash` | high | `convergence-study`；`numerical-stability`；`linear-algebra-solvers`；`tire-model-pacejka`；`vehicle-aero`；`unit-dimensional-analysis` | `docs/reviews/*` 或 PR 评论 |
| `twin-validation-pm` | 把关 2：参数来源、证据卡与状态草案 | `deepseek-v4-flash` | high | `parameter-calibration`；`uncertainty-propagation`；`convergence-study`；`spectral-analysis`；`simulation-project-delivery` | `docs/evidence/*`、`docs/BASELINE_PARAMETERS.md` |
| `reference-researcher` | 官方文档与可追溯车辆/模型资料 | `deepseek-v4-flash` | high | `vehicle-aero`；`unit-dimensional-analysis`；`parameter-calibration` | 无（交给 twin-validation-pm 落盘） |
| `code-explorer` | 代码位置与跨文件关系 | `deepseek-v4-flash` | low | 无 | 无 |
| `build-runner` | 执行既有构建、测试、格式检查并回报事实 | `deepseek-v4-flash` | low | 无 | 构建目录、测量输出 |
| `ux-designer` | 预留角色，尚未启用 | `gpt-6.1-sol` | high | 启用时另定 | `docs/ux/*` |

生产链难题升级使用 `gpt-6-astra` high；它属 GPT 家族，不用于把关 1/2。

`ux-designer` 按 AGENTS 仍为阶段 C 预留，本文不构成启用授权。

## 3. 技能加载说明

仓库技能位于 `.github/skills/`，按 `SKILL.md` 的 description 触发。上表是预期加载范围；角色卡正文已写入同样的清单，便于人工核对。若运行时没有自动加载，应由派发方在任务描述中点名技能并读取其 `SKILL.md`，不能假定技能已生效。

技能与模型的对应关系按判断难度划分，不按角色级别：

- 复核与证据角色加载收敛、稳定性、线性代数、轮胎/气动、不确定度等会直接影响结论的技能。
- 实现角色加载实现时需要遵守的模型与单位规则，减少“代码能跑但物理约定错误”。
- 研究角色加载气动、单位与来源分类，主要用于核对资料，不生成标定值。
- 构建与定位角色不加载领域技能，避免越权解释结果。

## 4. 独立性与已知限制

- 设计者（`physics-architect`）与实现者（`cpp-implementer`）均为 GPT 家族（难题可用 `gpt-6-astra`）；把关 1（`simulation-reviewer`）与把关 2（`twin-validation-pm`）均为 DeepSeek 家族。两个把关都与生产链不同家族，满足“不得与设计者/实现者同族”。
- 两个把关彼此同属 DeepSeek 家族。当前只有两家族可选，这一点无法消除。评审与证据记录必须明确写“两关同族”，不得声称两关相互独立。
- `deepseek-v4-pro` 与 GLM 已停用，禁止派发、路由或静默回退；`gpt-6-astra` 属 GPT 家族，只用于生产链难题，不用于把关 1/2。第三审计模型保持 `disabled / reserved`。引入第三家族后应优先把把关 2 迁到该家族，使两关也彼此独立；在此之前，所有结论标“未经独立复核”，不得用“两个不同角色”冒充“两个不同家族”。
- 模型共识、CTest、截图和重放一致都不等于科学验收。

## 5. 派发约定

派发时显式给出角色、模型和 effort，例如：

```text
agent: cpp-implementer
model: gpt-6.1-sol
reasoning_effort: high
skills: tire-model-pacejka, ode-integrator-selection, numerical-stability,
        linear-algebra-solvers, unit-dimensional-analysis
```

复核与证据任务使用：

```text
agent: simulation-reviewer
model: deepseek/deepseek-v4-flash
reasoning_effort: high
```

```text
agent: twin-validation-pm
model: deepseek/deepseek-v4-flash
reasoning_effort: high
```

不要传 xhigh/max；effort 被拒绝时记录实际错误，改用该模型支持的 low/medium/high。模型不可用时报告阻塞，不静默换回生产链家族，除非明确记录并重新检查独立性。

## 6. 变更与验证状态

### 6.1 Codex 运行时与左侧显示

原生配置位于项目 `.codex/agents/*.toml`；用户级 `C:/Users/94720/.codex/agents/` 同步保存 9 个副本，供本机个人角色发现使用。每张卡含稳定的英文 `name`、中文 `description` / `developer_instructions`、ASCII `nickname_candidates`、固定模型与兼容 effort。

2026-10-19 已定位加载失败原因：Codex CLI `0.163.0-alpha.10.2` 会拒绝中文昵称，错误为 `nickname_candidates may only contain ASCII letters, digits, spaces, hyphens, and underscores`。此前 9 个角色因此全部被忽略；不是仅缺少重启。现已将内部昵称改为角色英文 ID，中文说明保留。

当前官方配置方式是独立 TOML 自动发现；本机已有的 `config.toml` 中 `[agents.<name>]` 登记作为兼容配置保留，不再视为独立 TOML 加载的必备条件。参考：[官方 Subagents 文档](https://learn.chatgpt.com/docs/agent-configuration/subagents)。

左侧子代理区域展示执行活动和会话，不能把“配置文件已保存”或“角色可派发”当成“中文常驻卡片已显示”。不再承诺重启就会显示卡片。本次没有用普通聊天冒充原生角色卡。

### 6.2 使用方式

在新会话中输入：

```text
以 vehicle-lead（项目负责人）负责本任务。
先读 AGENTS.md，并按角色卡和文件所有权派发必要任务。
任务：<具体目标>
```

如当前会话仍返回 `unknown agent_type`，先在新会话核对工具中的角色列表。文件修改不会证明已有会话的工具定义已刷新。不得自动降级到同家族复核。

技能必须先读取对应 `SKILL.md` 才算加载；清单本身不强制隔离继承的技能或工具。DeepSeek V4 Flash 在当前工具声明中支持 low/high，因此资料研究员改用 high；构建、定位仍为 low。其他工具是否接受同一模型别名应分别实测。

### 6.3 验证记录

- 修复前：本会话及全新 CLI 均返回 `unknown agent_type 'vehicle-lead'`；全新 CLI 明确输出 9 个非法中文昵称错误。
- 修复后：9/9 TOML 解析、ASCII 昵称、模型/effort 约束、技能文件存在性及项目/用户副本一致性检查通过；git diff --check 退出 0。
- 全新 CLI 会话 `01a14ff0-9d38-78c3-ade1-1160857659e2` 的工具定义发现全部 9 个角色，无非法角色定义错误。实际派发 vehicle-lead（medium）、reference-researcher（high）、simulation-reviewer（high），三个子代理均完成并返回 ROLE_OK，未覆盖模型配置；其余 6 个角色仅检查发现与静态配置，未单独执行。
- 冒烟日志仍出现本机 OCX 网关的 WebSocket HTTP 426，三个角色最终均返回成功。本次未调整网络或网关配置；不得把角色初始化测试当作传输稳定性测试。
- 本次仅修改角色配置与路由说明，跳过 REQ、DES、C++ 构建、物理复核及科学证据流程；不改变物理模型、测试或验收状态。
- 未提交、未推送。恢复时仅还原本次角色相关变更，保留其他工作者的改动。
