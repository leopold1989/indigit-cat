# 角色职责、技能与运行配置

按 [AGENTS](../../AGENTS.md) 分配责任，按[模型路由](../MODEL_ROUTING.md)核对运行配置。Issue 不指定模型或版本。历史版本表保留在 [2026 年 10 月分工快照](https://github.com/leopold1989/indigit-cat/blob/40b2c7790c520db00cfb2cf53e60890162e591cd/docs/agents/ROLE_MODEL_MATRIX.md)。

## 1. 设计原则

- 先确认目标和写入边界。能够直接完成的小任务无需拆分。`parallel-implementer` 只表示已登记的独立写入范围。
- 角色名称、配置声明和实际执行是三类信息。收到任务时核对授权和可用角色，需要委派时显式传入支持的 `reasoning_effort`。
- 工程交付按验收条件验证。RD72 已免除额外复核，科学状态变更和外部精度表述仍需要专门证据。

## 2. 角色矩阵

| 角色 | 职责 | effort | 加载技能 | 写入范围 |
|---|---|---|---|---|
| `vehicle-lead` | 范围、依赖、派发、集成与最终报告 | high | `simulation-project-delivery` | `AGENTS.md` 和战略、流程类文件，不写代码 |
| `requirements-analyst` | 编号需求、验收引用、排除项与依赖 | high | `simulation-project-delivery`；`parameter-calibration`；`unit-dimensional-analysis` | `docs/requirements/*` |
| `physics-architect` | 物理假设、模型边界、数值方法与验收设计 | high | `vehicle-aero`；`tire-model-pacejka`；`ode-integrator-selection`；`numerical-stability`；`linear-algebra-solvers`；`convergence-study` | `docs/design/*` |
| `cpp-implementer` | 有界实现与直接相关测试 | high | `tire-model-pacejka`；`ode-integrator-selection`；`numerical-stability`；`linear-algebra-solvers`；`unit-dimensional-analysis` | `src/`、`include/`、`tests/`、`adapters/`、`CMakeLists.txt`、`tools/` |
| `parallel-implementer` | 独立文件范围内的适配器、测试、脚本与机械改动 | high | `unit-dimensional-analysis`；`parameter-calibration` | 仅限派发时登记的文件/目录；不得与其它实例重叠 |
| `simulation-reviewer` | 按要求独立检查代码与科学正确性 | high | `convergence-study`；`numerical-stability`；`linear-algebra-solvers`；`tire-model-pacejka`；`vehicle-aero`；`unit-dimensional-analysis` | `docs/reviews/*` 或 PR 评论 |
| `twin-validation-pm` | 参数来源、证据卡与状态草案 | high | `parameter-calibration`；`uncertainty-propagation`；`convergence-study`；`spectral-analysis`；`simulation-project-delivery` | `docs/evidence/*`、`docs/BASELINE_PARAMETERS.md` |
| `reference-researcher` | 官方文档与可追溯车辆/模型资料 | high | `vehicle-aero`；`unit-dimensional-analysis`；`parameter-calibration` | 无（交给 twin-validation-pm 落盘） |
| `code-explorer` | 代码位置与跨文件关系 | low | 无 | 无 |
| `build-runner` | 执行既有构建、测试、格式检查并回报事实 | low | 无 | 构建目录、测量输出 |
| `ux-designer` | 预留角色，尚未启用 | high | 启用时另定 | `docs/ux/*` |

`ux-designer` 仍按阶段 C 预留。表中列出可能用到的技能，不构成启用角色或安装新依赖的授权。

## 3. 技能加载说明

仓库技能位于 `.github/skills/`，按 `SKILL.md` 的 description 触发。上表是预期加载范围；角色卡正文已写入同样的清单，便于人工核对。若运行时没有自动加载，应由派发方在任务描述中点名技能并读取其 `SKILL.md`，不能假定技能已生效。

技能与模型的对应关系按判断难度划分，不按角色级别：

- 复核与证据角色加载收敛、稳定性、线性代数、轮胎/气动、不确定度等会直接影响结论的技能。
- 实现角色加载实现时需要遵守的模型与单位规则，减少“代码能跑但物理约定错误”。
- 研究角色加载气动、单位与来源分类，主要用于核对资料，不生成标定值。
- 构建与定位角色不加载领域技能，避免越权解释结果。

## 4. 独立性与已知限制

如任务要求独立结论，核实设计者、实现者和检查者的实际模型家族。两位检查者同族时必须披露。同一模型切换角色不会产生独立证据。模型共识、CTest、截图和重放一致都不能证明科学验收通过。停用范围、实验室授权和第三审计模型状态见[路由规则](../MODEL_ROUTING.md)。

## 5. 派发约定

交接时给出角色、允许路径、任务基线、输入、验收步骤、证据路径和停止条件。按入口核实实际模型和推理强度。模型不可用或参数被拒时保留错误，不自动换模型或服务。RD72 的手动领取与回执格式见[接手说明](../AGENT_HANDOFF.md)。

## 6. 变更与验证状态

以下为 2026 年 10 月的本机记录。“当前”“本机”和“本次”均指当时的环境。配置示例与用户目录不能推定为其他机器的设置，不要求同步用户级副本。

### 6.1 Codex 运行时与左侧显示

原生配置位于项目 `.codex/agents/*.toml`；用户级 `C:/Users/94720/.codex/agents/` 同步保存 9 个副本，供本机个人角色发现使用。每张卡含稳定的英文 `name`、中文 `description` / `developer_instructions`、ASCII `nickname_candidates`、固定模型与兼容 effort。

2026-10-19 已定位加载失败原因：Codex CLI `0.163.0-alpha.10.2` 会拒绝中文昵称，错误为 `nickname_candidates may only contain ASCII letters, digits, spaces, hyphens, and underscores`。此前 9 个角色因此全部被忽略；不是仅缺少重启。现已将内部昵称改为角色英文 ID，中文说明保留。

当时记录的配置方式是独立 TOML 自动发现；本机已有的 `config.toml` 中 `[agents.<name>]` 登记作为兼容配置保留，不再视为独立 TOML 加载的必备条件。参考：[官方 Subagents 文档](https://learn.chatgpt.com/docs/agent-configuration/subagents)。

左侧子代理区域展示执行活动和会话，不能把“配置文件已保存”或“角色可派发”当成“中文常驻卡片已显示”。不再承诺重启就会显示卡片。本次没有用普通聊天冒充原生角色卡。

### 6.2 使用方式

在新会话中输入：

```text
以 vehicle-lead（项目负责人）负责本任务。
先读 AGENTS.md，并按角色卡和文件所有权派发必要任务。
任务：<具体目标>
```

如当前会话仍返回 `unknown agent_type`，先在新会话核对工具中的角色列表。文件修改不会证明已有会话的工具定义已刷新。不得自动降级到同家族复核。

技能必须先读取对应 `SKILL.md` 才算加载；清单本身不强制隔离继承的技能或工具。当时的工具声明中 DeepSeek V4 Flash 支持 low/high，因此资料研究员改用 high；构建、定位仍为 low。其他工具是否接受同一模型别名应分别实测。

### 6.3 验证记录

- 修复前：本会话及全新 CLI 均返回 `unknown agent_type 'vehicle-lead'`；全新 CLI 明确输出 9 个非法中文昵称错误。
- 修复后：9/9 TOML 解析、ASCII 昵称、模型/effort 约束、技能文件存在性及项目/用户副本一致性检查通过；git diff --check 退出 0。
- 全新 CLI 会话 `01a14ff0-9d38-78c3-ade1-1160857659e2` 的工具定义发现全部 9 个角色，无非法角色定义错误。实际派发 vehicle-lead（medium）、reference-researcher（high）、simulation-reviewer（high），三个子代理均完成并返回 ROLE_OK，未覆盖模型配置；其余 6 个角色仅检查发现与静态配置，未单独执行。
- 冒烟日志仍出现本机 OCX 网关的 WebSocket HTTP 426，三个角色最终均返回成功。本次未调整网络或网关配置；不得把角色初始化测试当作传输稳定性测试。
- 本次仅修改角色配置与路由说明，跳过 REQ、DES、C++ 构建、物理复核及科学证据流程；不改变物理模型、测试或验收状态。
- 未提交、未推送。恢复时仅还原本次角色相关变更，保留其他工作者的改动。
