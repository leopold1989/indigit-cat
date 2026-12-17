# 角色职责、技能与文件范围

按 [AGENTS](../../AGENTS.md) 分配责任，按[运行边界](../MODEL_ROUTING.md)核实授权。仓库角色不指定模型、版本和推理档位。

## 1. 设计原则

- 先确认目标和写入边界。能够直接完成的小任务无需拆分。`parallel-implementer` 只表示已登记的独立写入范围。
- 角色名称、配置声明和执行记录分别核对。只按当前任务确认所需的工具、能力与权限。
- 工程交付按验收条件验证。科学状态变更和对外精度表述仍需要证据卡。

## 2. 角色矩阵

| 角色 | 职责 | 加载技能 | 写入范围 |
|---|---|---|---|
| `vehicle-lead` | 范围、依赖、派发、集成与最终报告 | `simulation-project-delivery` | `AGENTS.md` 和战略、流程类文件，不写代码 |
| `requirements-analyst` | 编号需求、验收引用、排除项与依赖 | `simulation-project-delivery`；`parameter-calibration`；`unit-dimensional-analysis` | `docs/requirements/*` |
| `physics-architect` | 物理假设、模型边界、数值方法与验收设计 | `vehicle-aero`；`tire-model-pacejka`；`ode-integrator-selection`；`numerical-stability`；`linear-algebra-solvers`；`convergence-study` | `docs/design/*` |
| `cpp-implementer` | 有界实现与直接相关测试 | `tire-model-pacejka`；`ode-integrator-selection`；`numerical-stability`；`linear-algebra-solvers`；`unit-dimensional-analysis` | `src/`、`include/`、`tests/`、`adapters/`、`CMakeLists.txt`、`tools/` |
| `parallel-implementer` | 独立文件范围内的适配器、测试、脚本与机械改动 | `unit-dimensional-analysis`；`parameter-calibration` | 仅限派发时登记的文件/目录；不得与其它实例重叠 |
| `simulation-reviewer` | 按要求独立检查代码与科学正确性 | `convergence-study`；`numerical-stability`；`linear-algebra-solvers`；`tire-model-pacejka`；`vehicle-aero`；`unit-dimensional-analysis` | `docs/reviews/*` 或 PR 评论 |
| `twin-validation-pm` | 参数来源、证据卡与状态草案 | `parameter-calibration`；`uncertainty-propagation`；`convergence-study`；`spectral-analysis`；`simulation-project-delivery` | `docs/evidence/*`、`docs/BASELINE_PARAMETERS.md` |
| `reference-researcher` | 官方文档与可追溯车辆/模型资料 | `vehicle-aero`；`unit-dimensional-analysis`；`parameter-calibration` | 无（交给 twin-validation-pm 落盘） |
| `code-explorer` | 代码位置与跨文件关系 | 无 | 无 |
| `build-runner` | 执行既有构建、测试、格式检查并回报事实 | 无 | 构建目录、测量输出 |
| `ux-designer` | 预留角色，尚未启用 | 启用时另定 | `docs/ux/*` |

`ux-designer` 仍按阶段 C 预留。表中列出可能用到的技能，不构成启用角色或安装新依赖的授权。

## 3. 技能加载说明

仓库技能位于 `.github/skills/`，按 `SKILL.md` 的 description 触发。上表是预期加载范围；角色卡正文已写入同样的清单，便于人工核对。若运行时没有自动加载，应由派发方在任务描述中点名技能并读取其 `SKILL.md`，不能假定技能已生效。

按任务选用相关技能。

- 复核与证据角色加载收敛、稳定性、线性代数、轮胎/气动、不确定度等会直接影响结论的技能。
- 实现角色加载实现时需要遵守的模型与单位规则，减少“代码能跑但物理约定错误”。
- 研究角色加载气动、单位与来源分类，主要用于核对资料，不生成标定值。
- 构建与定位角色不加载领域技能，避免越权解释结果。

## 4. 独立性与已知限制

如任务要求独立结论，核实设计者、实现者和检查者的实际模型家族。两位检查者同族时必须披露。同一模型切换角色不会产生独立证据。模型共识、CTest、截图和重放一致都不能证明科学验收通过。停用范围、实验室授权和第三审计模型状态见[路由规则](../MODEL_ROUTING.md)。

## 5. 派发约定

交接时给出角色、允许路径、任务基线、输入、验收步骤、证据路径和停止条件。遇到拒绝时保留错误，不自动更换模型或服务。

## 6. 历史记录

[旧版角色配置和运行记录](https://github.com/leopold1989/indigit-cat/blob/42774b30b04552b7c1a1acb70680ccbb3957e37f/docs/agents/ROLE_MODEL_MATRIX.md#6-变更与验证状态)只供追溯，不作为新任务的运行条件。
