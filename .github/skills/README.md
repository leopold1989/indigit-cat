# 车辆仿真工程技能

按任务选择方法，验收依据见[项目契约](../copilot-instructions.md)和[文档导航](../../docs/README.md)。技能说明不分配任务，也不授权调用外部服务。

## 仓库位置

本仓技能位于 `.github/skills/<name>/SKILL.md`。[opencode.json](../../opencode.json) 将此目录列为技能来源。其他工具能发现哪些技能，以当前工作区实际加载的清单为准。

## 清单

| Skill | 用途 | 对应项目红线/门槛 |
|---|---|---|
| [simulation-project-delivery](simulation-project-delivery/SKILL.md) | 仿真工程复盘、数据缺失后备方案、版本证据与迭代收口 | 沿用目标工程契约；分开记录源码、运行、科学、交付与商业证据 |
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
| [cross-model-synthetic-data](cross-model-synthetic-data/SKILL.md) | 合成数据的来源分级、区间与用途限制 | 仅供方法参考，旧运行流程停用，生成值不能作为科学验收证据 |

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

已移出技能目录的两个非工程条目及第三方 MIT 许可证见[历史归档](../../docs/archive/2026-12-17/README.md)。
