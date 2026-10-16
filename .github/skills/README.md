# Agent Skills — Numerical & Physics

C++20 vehicle digital-twin 专用 agent skills。目标：扩展 GitHub Copilot CLI，格式遵守 anthropics/skills 开放标准，保持工具无关以便未来迁移 Codex。

## 发现机制（Discovery）

| 工具 | 仓内位置 | 用户级位置 |
|---|---|---|
| GitHub Copilot CLI | `.github/skills/<name>/SKILL.md`（本仓） | `~/.copilot/skills/` |
| Codex | `.agents/skills/<name>/SKILL.md`（本仓已用目录联接指向 `.github/skills`，随文件同步） | `~/.agents/skills/` |
| Claude Code / opencode | `.claude/skills/`、`.opencode/skills/` | 同左 |

本仓清单中的 10 个 skill 已随 Git 文件提供，无需另外下载或全局安装。Copilot CLI 自动发现项目技能；用 `copilot skill list` 检查实际加载及解析错误。新会话加载最新文件，已有会话可 `/restart` 重载。文末外部仓库仅为主题/结构参考，不是待安装依赖。

**迁移到 Codex**：仓库级发现路径是 `.agents/skills/`（本仓已建目录联接指向 `.github/skills`，无需拷贝，改动自动同步）；用户级是 `~/.agents/skills/`。`.codex/skills/` 属于 `$CODEX_HOME` 下的用户目录，不是仓库级位置。frontmatter 只用标准 6 字段（`name`、`description` 必需；`license`、`compatibility`、`metadata`、`allowed-tools` 可选），不含任何工具专属字段，故文件可原样搬运。

在仓库根目录运行 `codex debug prompt-input` 可打印模型实际收到的 skill 列表（含每个 skill 的解析路径）；Codex 从会话启动目录向上扫描 `.agents/skills`，因此以本仓库为工作目录的会话能看到全部 10 个 skill。

## 清单

| Skill | 用途 | 对应项目红线/门槛 |
|---|---|---|
| `ode-integrator-selection` | 车辆动力学 ODE 积分器选型 | 能量漂移 ≤0.1%/10s、实时比 ≥1 @1ms |
| `numerical-stability` | CFL/刚度/条件数/失效分诊 | 单位/数学误差 ≤1e-10、NaN/Inf 分诊 |
| `convergence-study` | Richardson 外推、观测阶、GCI | 末两步收敛 ≤1% |
| `unit-dimensional-analysis` | SI 内部量、量纲齐次、无量纲组 | AGENTS.md 红线（SI、坐标系、单位） |
| `uncertainty-propagation` | GUM 不确定度、区间、蒙特卡洛 | 效率链区间估计（EVD-002 V2 模式） |
| `parameter-calibration` | 参数来源等级、标定/验证分离 | PRD §5.1.1 provenance、同一数据不兼用 |
| `linear-algebra-solvers` | 直接/迭代求解器选型（Eigen） | 轮胎滑移迭代、最小二乘拟合 |
| `spectral-analysis` | FFT/PSD/加窗/采样定理 | 遥测与测功信号处理 |
| `tire-model-pacejka` | Magic Formula MF5.2/6.1 纯滑移+复合滑移 | 侧向模型、每个力一次施加 |
| `vehicle-aero` | 阻力/升力、参考面积、Cd 来源 | 气动系数只许 official_spec/measured |

## 格式规则

- 文件名为 `SKILL.md`，位于 `skills/<skill-name>/`，`name` 字段 == 目录名（小写连字符，≤64 字符）。
- `description` 承载全部触发面（第三人称 "Use when..."，触发词前置，≤1024 字符）。
- 描述含冒号加空格（如 `Triggers: ...`）时，使用 YAML 引号或 `description: >-` 缩进块，不能直接写成未加引号的单行值。
- 正文：密集技术参考，ASCII 数学放代码块，C++20 片段，只引用本仓真实文件路径。
- 禁止：emoji、营销语、编造引用、非 SI 单位、空泛建议。

## 版权

内容原创；分类学与主题选择参考（非逐字复制）以下 Apache-2.0 / MIT 开源先例：
- `HeshamFS/materials-simulation-skills`（Apache-2.0）— 数值法+V&V skill 结构
- `synthetic-sciences/openscience`（Apache-2.0）— 物理 skill 主题
- `K-Dense-AI/scientific-agent-skills`（MIT）— 单位与不确定度 skill 主题
