# 下一阶段任务计划（NEXT_STEPS）

**更新时间：2026-10-12（W1 收尾 + 阶段 B 证据卡方法冻结）。** 本文是给下一位 agent 的执行计划。角色与模型见 `docs/MODEL_ROUTING.md`；
每个任务给出负责人、输入、证据与停止条件。完成一项就更新本表与 `README.md` 状态。

## 0. W1 已完成（7 天计划 D1–D7）

证据环境说明：W1 在 Linux 沙箱完成（GCC，核心 `-DVEHICLE_DESKTOP=OFF`；桌面以 Qt 6.4 + Xvfb/Mesa 临时工程编译并跑 smoke）。**不是参考机证据**。

| 项 | 结果 | 证据 |
|---|---|---|
| D1.1 工作区清单 | 克隆干净；`vcpkg_installed/`（628 个文件）与 `tools/verify/*` 被纳入版本库；构建目录/日志已被 `.gitignore` 覆盖 | `git ls-files`；`vcpkg_installed/` 已加入 `.gitignore` 并从索引移除（2026-10-12，阶段 A；可由 `vcpkg.json` 重新生成） |
| D1.2 C2 全树格式化 | 纯格式提交，`format-check` 退出 0 | clang-format 18.1.3 |
| D1.3 C1 CI | `windows-build.yml` 运行 38159402886（主干 39cf2f5）成功：`subst V:` 成功、Qt 缓存命中、构建+CTest 约 47 s、37/37 | Actions 日志；W1 新增用例尚待 CI 复测 |
| D2 B2 收尾 | 已接受步世界 X/Y/航向原子提交；转弯轨迹（显示用环形缓冲）；"侧向仅扩展模型" | 转弯 smoke 截图、`extended.lateral_turn` |
| D3 侧向载荷转移 | 仅诊断左右轮荷；负轮荷显式失败；CSV schema 4 | `extended.lateral_load_transfer`（解析 ≤1e-10，h/2−h/4 单调收敛） |
| D4 AeroMap | 导入契约 + 适配器；未接入物理 | `aero.*` 3 项 |
| D5 性能入口 | 桌面 `--latency-dir`、CLI `--perf-report`；沙箱数据见 `ACCEPTANCE_CONDITIONS.md` §3 | 参考机未测 |
| D6 实验清单 | `manifest.json` + `--replay`；同二进制最大差 0 | `cli.manifest_roundtrip`/`replay_determinism`/`write_failure_explicit`/`replay-export` |
| D7 | CTest 45/45（Linux）；文档同步；kimi-k3 复核 | 本文、README |

已知问题：Xvfb 下桌面 smoke 的"暂停帧不变"判定偶发失败——在 W1 前的基线提交 39cf2f5 上 6 次中 3 次失败，W1 后 6 次均通过，属已有问题，原因未查（疑为软件渲染/抓帧时序），需在 Windows 参考机确认。

## 1. M0 → M1 进入条件核对（PRD §8）

M0 交付：技术原型、参考硬件、数据授权清单、验证案例、模型规格；退出：Qt/3D、多体后端、CFD 执行通路可行，冻结可执行验收条件。

| 条件 | 状态 | 证据 / 阻塞原因 |
|---|---|---|
| 技术原型（Qt 桌面 + 共用应用层的无界面 CLI） | 满足 | 桌面/CLI 共用内核；45 项 CTest；smoke |
| 参考硬件固定 | 满足 | `docs/reference-machine.json` |
| 可执行验收条件冻结 | 部分满足 | §2 帧预算已测；§3 操作反馈/实时比入口已实现但**参考机未测**；高精度/CFD 资源字段待办 |
| Qt/3D 可行 | 满足（M0 原型级） | 应用帧预算 6 次 P95 ≤ 16.7 ms（参考机） |
| 多体后端（Chrono）通路 | **未满足** | Chrono 尚未接入应用；需用户决定接入时机 |
| CFD 执行通路 | 部分满足 | `tools/cfd` 可跑；无网格研究；AeroMap 导入契约已有但未接入物理 |
| 数据授权清单 / 基线参数冻结 | **阻塞** | BMW 330i 市场/年款待用户决定；无授权实测数据 |
| 模型规格 | 部分满足 | 纵向/扩展/横向/载荷转移/AeroMap 契约有文档；参数全部 `assumed` |
| 验证案例 | 部分满足 | 解析/收敛/复现/导入已有；整车 ≤5% 对比阻塞 |

结论：**M0 未整体通过**，不能进入 M1 验收；阻塞项为基线冻结、Chrono 通路、参考机性能实测。

## 2. 下一周任务（W2，按优先级）

### 2.1 参考机实测（`build-runner`，gpt-5-mini，low）
- 在参考机上：`tools\build.ps1`（应为 45/45）、`--latency-dir` ×3、`--perf-report`（legacy 与 extended，600 s）×3、应用帧预算 ×3，原样报告 P50/P95/最大值；记录主显示适配器（是否 `OrayIddDriver`）。
- **停止条件**：`ACCEPTANCE_CONDITIONS.md` §3 两项改为"已测"或记录未达标事实。

### 2.2 CI 复测 W1 新用例（`build-runner`）
- 触发 `windows-build.yml`，确认 45/45 与 Windows 下 `manifest`/`--replay` 的 Unicode 路径（`cli.unicode-export` 已写清单）。
- 现状（2026-10-12）：由 Copilot 推送触发的运行（run 38201624475）状态为 `action_required`，需仓库所有者在 Actions 页面批准后才会执行；**Windows 45/45 尚未在 CI 确认**。

### 2.3 基线冻结（`reference-researcher`，gpt-6-luna，medium；**需用户**）
- 用户指定 330i 市场/年款后，按 `docs/BASELINE_PARAMETERS.md` 收集带来源等级的参数；随后 `cpp-implementer` 写版本化参数文件（D5.3 顺延），参数哈希进入清单。

### 2.4 Chrono 单车 smoke（`physics-architect` 设计 → `cpp-implementer`；**需用户决定时机**）
- `adapters/chrono` 最小单车，输出 `SolverDiagnostics`（接受/拒绝步、约束残差）写入清单。

### 2.5 AeroMap 接入物理（`physics-architect` → `cpp-implementer`）
- 用 Cy 表或显式 `assumed` 常量替换 `crossWindDragAreaM2`；明确侧向力作用点与横摆力矩归属；科研模式拒绝外插。

### 2.6 外观验收（**需用户看图**）
- 查看 `build\smoke-a0\` 与转弯 smoke 截图后给出意见，再安排外形改动。

### 2.7 小项
- 侧向载荷转移回馈轮胎力（需新设计，注意代数环）；桌面交互命令记录为事件以使桌面清单可重放。

### 2.8 产品层流水线试运行复盘（2026-10-12）
- 试运行 REQ-001 / EVD-001 由 `vehicle-lead` 在同一会话按角色文档代写，**不是独立模型执行**；以后须由独立 agent 重跑。
- 有效之处：EVD 模板的"车辆身份核对"在实现前拦下了问题——Argonne D3 归档车辆是 2020 款双电机长续航四驱，与 RWD 基线不符，且无原始时序；结论如实为"未验证"。
- 失真风险：`claude-opus-5` 未在本账号目录中核实，两个新角色暂用 `grok-4.7`；新角色尚未注册为 Copilot CLI 原生 profile（需在用户机器上的 `.github/agents/` 添加）。
- 闲置：`ux-designer` 按计划未启用；`requirements-analyst` 与 `twin-validation-pm` 暂不合并，待第二轮试运行后再评估。
- 阶段 A 第一项任务：重新执行 D4–D6 的跨家族复核（原复核结果未读取即丢失）。**已完成（2026-10-12）**：`simulation-reviewer`（kimi-k3，high）复核 `b9520ed..dd34fd9` 实际 diff，结论"无高置信缺陷"；备注 `--replay` 只证明同一二进制的确定性与篡改检测，不证明跨平台复现（文档已如实限定）。这是代码复核（把关 1），不是科学验证。

### 2.9 阶段 A 进度（2026-10-12，agent 自主决策）
- 已完成：D4–D6 跨家族复核；`vcpkg_installed/` 移出版本库；基线身份冻结为美国 2024 款 Model 3 RWD / 330i Sedan RWD；`data/baseline/*.params` 参数文件（仅 EPA `official_spec` 字段，其余为缺失）+ 标准库加载器 + 3 项 `params.*` CTest（Linux 48/48）；`tools/verify-baseline-epa.py` 可重复核对转录。
- 复核：`simulation-reviewer`（kimi-k3，high）发现 2 项：①转录核对不可复现 → 新增核对脚本；②`rear_motor_rated_power` 越界解读 EPA 标签 → 改名为 `epa_motor_label_power`。均已处理。
- 只能由所有者处理的事项见 `docs/OWNER_ACTIONS.md`（O-001…O-005）。
- 下一步（agent）：拿到 O-004 后填入试验质量与 A/B/C，并让纵向模型可选读取参数文件（新需求 REQ-002）；在此之前准备 EPA 城市/公路循环（UDDS/HWFET）工况输入与能耗计算口径（REQ-003），为第一张证据卡做好除数据外的全部准备。

### 2.10 阶段 B 准备：REQ-003 循环能量（2026-10-12）
- 已完成：`adapters/cycle` 循环文件导入、`vehicle::cycle::tractiveEnergy`（按功率过零分段精确积分）、`vehicle_cli --cycle-energy`、5 项新 CTest（Linux 53/53，format-check 0）。
- 复核：`simulation-reviewer`（kimi-k3，high）结论"无高置信缺陷"；低严重度 2 项：①单位声明规则比 REQ 宽松 → 已在 REQ-003 中澄清口径；②以数字开头的表头行会被显式拒绝 → 拿到 O-006 的真实 EPA 文件后验证，若被拒再修。
- 阻塞：真实 UDDS/HWFET（O-006）与 2024 Test Car List（O-004），网址见 `docs/OWNER_ACTIONS.md`。
- 下一步（agent）：EVD-002 方法草案已完成（见 §2.11），待 O-004/O-006 到位后写 REQ-002（参数文件接入纵向模型）并按方法出第一张证据卡。

### 2.11 阶段 B 推进：证据卡方法冻结与第三方数据（2026-10-12，agent 自主）
- 完成：`docs/evidence/EVD-002-method-draft.md`（Model 3 RWD 第一卡方法：效率链身份、预登记、V1–V4 门槛、I1–I4 身份核对、11 步执行清单）；`docs/evidence/EVD-002-efficiency-literature-draft.md`（η 带宽文献依据：TU München WEVJ 2024 效率图谱实测 + Argonne SAE 2026-01-0453）；`docs/evidence/EVD-003-method-draft.md`（BMW 330i 燃油卡：燃油质量三场景口径冻结、R1/R2/R3 决策树、8 项阻塞清单）及其 §10 第三方候选数据（ZF 8HP51 齿轮比多源一致 `estimated`、外特性四段参数化合成、BSFC 区间先验 `assumed`）；`docs/STRATEGY.md` §5 改"证据卡并行推进"（EVD-002/003/D3 并列，顺序非依赖，编号按创建）。
- 独立性质检：两卡均"撰审分离"，跨模型复核后冻结（同族预复核先行，跨家族把关在 Copilot CLI kimi-k3 重做，否则标"未经独立复核"）。
- 阻塞不变：O-004/O-006（第一卡数据）、O-005（第二卡）。330i 卡新增待办：final drive 2.813 车型级核实、换挡策略 DES（physics-architect）、外特性合成 REQ（cpp-implementer）。

## 3. 通用规则

- 小任务直接做；物理改动先 `physics-architect` 定稿；完成后由不同模型家族 reviewer 复核（`docs/AGENT_AUTOREVIEW.md`）。
- 禁止下载/提交厂家 CAD；外形为原创程序化几何（`docs/EXTERIOR_DESIGN_IP.md`）。
- 任何"通过"要有可复现命令与证据；`CTest 通过 ≠ 科学验收`。
