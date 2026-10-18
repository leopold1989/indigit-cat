> HISTORICAL SNAPSHOT / 历史原文：`.github/skills/README.md` @ `8752261`. [归档说明](../../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# Agent Skills — Numerical, Physics & Delivery

C++20 vehicle digital-twin 的数值、物理与工程交付 skills。格式遵守开放 SKILL.md 约定；工程交付技能可用于其他仿真和科学可视化项目。末节另列非工程技能（人物/元技能），不参与项目验收与把关。

## 发现机制（Discovery）

| 工具 | 仓内位置 | 用户级位置 |
|---|---|---|
| GitHub Copilot CLI | `.github/skills/<name>/SKILL.md`（本仓） | `~/.copilot/skills/` |
| Codex | `.agents/skills/<name>/SKILL.md`（需核对本地发现配置；Git 中的实际文件位于 `.github/skills`） | `~/.agents/skills/` |
| Claude Code / opencode | `.claude/skills/`、`.opencode/skills/` | 同左 |

下表 skill 文件随 Git 提供，无需另外下载或全局安装；文件存在与工具实际发现是两件事。Copilot CLI 的实际加载及解析错误可用 `copilot skill list` 检查。文末外部仓库仅为主题/结构参考，不是待安装依赖。

**本地发现配置**：2026-10-16 核查当前 checkout，未发现 `.agents/skills`；`.gitignore` 忽略 `/.agents/`，历史工作区的目录联接不会随 clone 自动建立。本次不创建或修改工具配置；按实际可用工具的技能清单确认发现状态，也可显式读取下表链接。frontmatter 使用 `name`、`description` 必需字段及受支持的可选字段，技能内容不绑定单一 agent 工具。

工程现状与本次技能的检查记录见[项目总结](../../docs/PROJECT_SUMMARY.md)。不同工作区的发现配置须分别核实，不能仅凭仓库有文件宣称技能已加载。

## 清单

| Skill | 用途 | 对应项目红线/门槛 |
|---|---|---|
| [simulation-project-delivery](../../../../../../.github/skills/simulation-project-delivery/SKILL.md) | 仿真工程复盘、数据缺失后备方案、版本证据与迭代收口 | 沿用目标工程契约；分开记录源码、运行、科学、交付与商业证据 |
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

## 非工程技能

不属于工程数值/交付清单，不参与项目红线判定；来源与限制单独标注。

| Skill | 用途 | 来源与限制 |
|---|---|---|
| [nuwa](../../../../../../.github/skills/nuwa/SKILL.md) | 女娲造人：人名/主题 → 深度调研 → 可运行的人物思维 Skill | 第三方技能逐字收录（MIT，花叔 Huashu），随附 LICENSE |
| [bobby-axelrod-perspective](../../../../../../.github/skills/bobby-axelrod-perspective/SKILL.md) | Bobby "Axe" Axelrod（《亿万》）视角的决策/博弈顾问（角色扮演） | 由本仓以 nuwa 流程生成；仅短引语与派生统计入库，原始字幕语料在仓外（`D:/axe-corpus`），不入库 |

## 格式规则

- 文件名为 `SKILL.md`，位于 `skills/<skill-name>/`，`name` 字段 == 目录名（小写连字符，≤64 字符）。
- `description` 承载全部触发面（第三人称 "Use when..."，触发词前置，≤1024 字符）。
- 描述含冒号加空格（如 `Triggers: ...`）时，使用 YAML 引号或 `description: >-` 缩进块，不能直接写成未加引号的单行值。
- 正文：与任务相关的技术参考或交付方法；数值技能用 ASCII 数学和适用的 C++20 片段，仓库引用使用真实相对路径。
- 禁止：emoji、营销语、编造引用、非 SI 单位、空泛建议。

## 版权

内容原创；分类学与主题选择参考（非逐字复制）以下 Apache-2.0 / MIT 开源先例：
- `HeshamFS/materials-simulation-skills`（Apache-2.0）— 数值法+V&V skill 结构
- `synthetic-sciences/openscience`（Apache-2.0）— 物理 skill 主题
- `K-Dense-AI/scientific-agent-skills`（MIT）— 单位与不确定度 skill 主题

工程清单之外另含第三方收录：`nuwa/` 为 alchaincyf/nuwa-skill（MIT，花叔 Huashu）的逐字收录，LICENSE 随目录保留；`bobby-axelrod-perspective/` 为经该技能流程生成的本仓内容，含《亿万》短引语与出处标注，原始转录语料不入库。
