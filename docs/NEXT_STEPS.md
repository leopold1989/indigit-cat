# 下一阶段任务计划（NEXT_STEPS）

**更新时间：2026-10-14（Asia/Shanghai，已执行周期收尾）。作者：vehicle-lead。状态：执行事实记录；流程文件仍由用户审核。**

**当前口径以本页“本轮执行记录”为准；下方 W1/W2 与历次续执行记录原样保留，描述的是各自日期的观察和授权，不作为当前派发队列。** 本轮在隔离工作树 `C:/Users/94720/.codex/worktrees/president-cycle-20261014/数字汽车`、分支 `codex/president-cycle-20261014` 执行；P0-8 只更新本文件与 `docs/OWNER_ACTIONS.md`，不编辑原 `D:/数字汽车` 或其他车道文件。

## 本轮执行记录 A：交付基线与结论边界

| 维度 | 2026-10-14 执行事实 | 工件 / 核对依据与限制 |
|---|---|---|
| PR #11 工程收口 | 已合并到 main，合并提交 `a66b6325c0b97fee8a7788526cc5c337b96762d8`；合并前独立 Kimi 工程复核未发现具体阻塞 | `docs/reviews/REV-003.md`：CLEAR / APPROVE / blockers none；[PR #11](https://github.com/leopold1989/indigit-cat/pull/11)。仅工程结论，非科学验收 |
| CI 绑定 | run `38430894515` 在 head `7be82268d0e54a839e1f03d4e1aa59c1bd5f55d3` 报告 141/141、0 failed | 同上复核记录及[原始运行](https://github.com/leopold1989/indigit-cat/actions/runs/38430894515)；P0-8 重新读取 head/conclusion/原日志，未重跑构建。此结果不为后来的轮胎模块或本周期整树背书 |
| 本地 main 与整合 | 2026-10-14 本地 main fast-forward 到 `2881d7c53a62321df160e723b2f60239bb153eca`；本周期分支已包含此基线 | `git reflog show main --date=iso`、`git log`；`docs/design/DES-009.md` 编号核查亦记录 main `2881d7c`。轮胎 S0 已随 main 带入，合同为 `docs/requirements/REQ-014.md`、`docs/design/DES-008.md`；独立力律求值不等于已接整车或真实轮胎验证 |
| 数据落地 | main 同时带入 Argonne D3 子集（4 个 Extended TXT + XLSX summary）及 DrivAerNet 3 CSV + train/val/test splits | `docs/DATA_DOWNLOADS.md` §5/§7、`car-data/argonne-d3/raw/`、`car-data/drivaernet/`；O-005 部分下载，全量仍缺；O-011 下载已解决，转换/核准仍开放。当前 checkout 的4个D3 TXT及Areas CSV与各自SHA256SUMS原字节散列不符，不能据下载记录认证原件保真，见下方阻塞账本 |
| 科学结论 | 本周期没有执行真实车辆对照，没有科学状态变更；方法仍未冻结，M0/M5 不据此关闭 | `docs/evidence/EVD-003-method-draft.md`、`docs/evidence/status-change-drafts/VALIDATION-PATH-003.md`、`CYCLE-A5-003.md`。测试、重放、图像与独立文本复核均不替代科学证据卡 |

## 本轮执行记录 B：八项已批准任务的实际处置

“完成”仅指该项获授权的有界交付；阻塞交接和条件未启动均明确记录，不计作科学验收。

| 项 | 实际处置 | 工件路径与观察 | 等待原因 / 下一触发 |
|---|---|---|---|
| P0-1 当前工程交付收口 | **完成工程收口** | `docs/reviews/REV-003.md`；PR #11 → `a66b632`，CI `38430894515` 的141/141绑定 `7be8226`；本地main已快进 `2881d7c` | 工程收口不解除实车数据、方法或科学门 |
| P0-2 方法口径清理 | **完成修订与跨家族增量复核；未冻结** | `docs/evidence/EVD-003-method-draft.md`：v0.2 → v0.2.1；`docs/reviews/REV-001.md`：NEEDS-CHANGE，0 critical/0 high、6 medium；`docs/reviews/REV-002.md`：6 medium及2 low均解决，APPROVE仅限增量 | UNFROZEN保持；正式方法批准与独立科学把关仍缺。增量通过不追溯改草案正文的历史自查状态 |
| P0-3 官方身份与数据缺口核准 | **完成逐字段草案与阻塞交接；未核准输入** | `docs/evidence/status-change-drafts/EPA-SOURCE-003.md` G01–G10：Tesla标签→试验组→报告试验车/config/CD事件有部分官方链；drive mode、3R024/3R124冲突及事件轮胎未解；BMW label efid与试验组不匹配 | ETW、Target/Set、AC/DC、逐文件许可仍开放；§5外部联系请求为DRAFT / UNSENT，须明确发送授权及官方回复 |
| P0-4 可执行验证路径与预登记 | **完成预登记草案和循环复核记录；未获科学运行授权** | `docs/evidence/status-change-drafts/VALIDATION-PATH-003.md`：D0–D8封存表、13条NOT-RUNNABLE候选路径；`docs/evidence/status-change-drafts/CYCLE-A5-003.md`：独立精确分数复算一致，GIF/PNG像素复查零差 | A5仅公布显示精度一致；未舍入官方距离/舍入规则、可信构建来源及真实路径仍缺；车辆结论保持「未验证」 |
| P1-5 数据接入与首轮对照（条件任务） | **条件未满足，未启动** | `docs/evidence/status-change-drafts/VALIDATION-PATH-003.md` §3/§5/§7：全部13条候选均NOT-RUNNABLE；本周期未填参、未标定、未运行车辆误差对照 | 对应身份、许可、方法批准、模型/driver及标定/验证分离证据齐备才恢复；停止在缺输入时推进实施 |
| P1-6 内测候选包就绪检查 | **完成候选记录与O-007具体交接；干净机/许可阻塞** | `docs/evidence/status-change-drafts/BETA-PKG-001.md`：ZIP SHA-256核实，8次CLI/GUI记录重放exit 0；§6给出干净Windows命令、夹具哈希、GUI保护路径与应回传证据 | 本机无可用VM/Sandbox；开发机PATH限制不代表干净机器。ZIP属于较早构建 `7be8226`，不包含随后轮胎交付；许可证/notice未齐，不外发 |
| P1-7 M0剩余门槛与后端工作包 | **完成有界设计交接；未经独立复核，下游未实现** | `docs/design/DES-009.md`：Chrono共享后端/SolverDiagnostics、CFD资源/失败契约与三级网格证据工作包；DES-008已被REQ-014轮胎模块占用，故改号 | 需新编号REQ与有限工程批准；Chrono应用实现仍以首张有效纵向卡及lead确认为触发；CFD需授权外流基准及完整研究，E90/cavity不代验收 |
| P0-8 阶段复盘与再排期 | **完成本次执行收尾文档与阻塞账本** | `docs/NEXT_STEPS.md`本记录、`docs/OWNER_ACTIONS.md`：O-005改部分下载，O-007指向具体干净机交接；O-011原有已下载条目保持 | 下一轮按下表关闭证据触发，不承诺日历排期；本次自检不代替用户对流程文件的审核 |

## 本轮执行记录 C：剩余阻塞、负责人和关闭证据

| 阻塞 / 适用任务 | 负责人（owner） | 关闭所需证据 / 交接落点 |
|---|---|---|
| Tesla最终身份、驱动冲突、3R024/3R124、事件轮胎；BMW efid→试验组连接（P0-3/P1-5） | reference-researcher取证，twin-validation-pm判门；用户/授权外部联系人负责需认证或发送的请求 | 官方MY2024定义、更正或crosswalk，带事件/config/子配置/轮胎键、原件日期/哈希/页行；逐项关闭 `EPA-SOURCE-003.md` G01–G03/G09。已有请求未发送，不重复搜索已失败路径 |
| ETW/实际质量、Target/Set唯一场景角色、BEV CD/AC/DC参照与逐文件许可（P0-3/P1-5） | physics-architect负责物理适配；reference-researcher取官方原件，用户/数据授权负责人取得权限，twin-validation-pm核准 | `EPA-SOURCE-003.md` G04–G08/G10的事件设定、时序/phase/权重/SOC与墙端调整链、单文件权限账本；不由数值吻合选行或补参数 |
| 正式方法批准、真实地图/起停/换挡/科学driver、参照/尺度与标定验证分离（P0-2/P0-4/P1-5） | twin-validation-pm提出预登记，用户批准方法，vehicle-lead留档；requirements-analyst→physics-architect→唯一cpp-implementer→build-runner；其他家族分别把关 | `VALIDATION-PATH-003.md` D0–D8及路线特有门全部有非空证据；批准version/hash/签名、真实构建与完整实验/失败/重放记录；独立证据卡后才另案处理状态 |
| 循环公布精度之外的科学核对及构建身份（P0-4） | reference-researcher取得EPA未舍入参考/规则；build-runner负责可追溯隔离构建，cpp-implementer负责获批记录路径 | `VALIDATION-PATH-003.md` C01–C04、`CYCLE-A5-003.md` §7：官方原件、source→binary日志/hash、真实argv/CSV/manifest；保留EVD-004原日期限制，不把本次复算追溯升级为车辆验证 |
| D3全量缺失与车型适用性（O-005）；DrivAerNet转换/核准（O-011） | 用户/数据持有人取得受访问限制的数据；reference-researcher核对，twin-validation-pm判身份/许可；REQ-008流程负责转换 | D3缺失On-Road/DC Fast/其余Extended的原件、用途分离与2020 Dual Motor LR身份；不填US2024 RWD。DrivAerNet需合规多轴契约与许可核准；`DATA_DOWNLOADS.md` §5/§7、`OWNER_ACTIONS.md` O-005/O-011。O-011不重新列为下载待办 |
| 当前checkout的D3四TXT、DrivAerNet Areas CSV与SHA256SUMS字节散列不符 | reference-researcher核对下载原件/原散列；cpp-implementer在另案批准后处理原始字节保存规则，twin-validation-pm核准 | 重获可追溯原件或证明字节变化及保存策略，原件/工作副本分别hash并核准；收尾实测清单见下方自检审计 `capture.txt`。本任务只报告，不修复其他车道文件，不撤销已落地事实 |
| 无SDK干净Windows验证与候选包许可证（P1-6/O-007） | 所有者提供独立Windows环境并执行；build-runner收证；用户/许可负责人核准权限 | `BETA-PKG-001.md` §6全部实际GUI/CLI输出、系统/显卡信息、CSV/manifest/截图及失败记录；§5逐依赖license/notice/再分发清单。若验证当前整合版本须另建并绑定新commit/hash，不沿用旧ZIP认证新HEAD |
| Chrono共享应用、多体约束；CFD资源、外流三级网格与映射证据（P1-7） | requirements-analyst新REQ，physics-architect定稿，唯一cpp-implementer实现，build-runner测量；独立reviewer/PM把关，vehicle-lead确认触发 | `DES-009.md` §8 A1–A12实际原件；Chrono首卡依赖及新REQ批准，CFD授权基准/质量/资源/三级研究齐全；拟议F1/F2命令当前不存在，不记已运行 |
| 参考机完整演练/录屏、机构反馈、战略商业审核（O-008～010） | 所有者；agent在具备环境/授权后提供执行协助 | `OWNER_ACTIONS.md`既有操作与落点：实际演练和录屏、至少一家结构化反馈、所有者审核记录；候选包和此次收尾均不关闭这些历史待办 |

恢复顺序按证据依赖：先补来源/权限并核准方法与真实场景，再有编号REQ/DES及有限工程批准后接入，实际测量和两道独立把关后由证据卡支持状态处理。同一时间只有一个实现者；不以等待数据为由扩展车型或模型。

## 本轮执行记录 D：停机条件澄清与科学门

本轮用户明确澄清为 **“本轮计划完成后关机”**，且本轮计划完成**包括获准的条件未启动和阻塞交接结果**。此澄清取代下方历史记录中“完整M0科学验收后才关机”的当前执行效力；保留历史原文以说明当时授权。依据为本轮用户指令，不把其他车道“不授权停机”的科学草案当新的停机授权或否决。

这是本轮执行停止条件的调整，**没有放宽任何科学门**。P1-5未启动、方法未冻结、车辆未验证、干净机与许可未完成等事实继续保留；PRD/ACCEPTANCE门槛和状态列不改。P0-8的范围是文档收尾与自检，本文件不声称已经关机，也不建立关机任务。

## 本轮执行记录 E：P0-8自检与交付限制

本次逐份读取上述工件、核对Git提交/本地main reflog及GitHub PR/CI原始记录；直接重算候选ZIP与落地数据散列，保留不一致项。检查 `git diff --check`、重读实际diff、历史区逐字保留、O-011原行不变和其他已跟踪文件散列不变。审计根为 `C:/Users/94720/AppData/Local/Temp/vehicle-execute-20261014.e3bG9K/closeout/.omo/evidence/`，确切命令、二元观察、非空工件与清理回执见 `receipt.md`。

`omo-agent-toolkit ulw-loop status --json`不可用，未取得currentAttemptDir，审计放在获授权scratch下的`.omo/evidence/`。仅两份收尾文档写入仓库；跳过新REQ/DES、代码实现、构建/CTest、Qt重演与最终独立科学把关（纯文档收尾且不产生科学结论）。独立Kimi结论只按既有范围记录；协调者自检不审批自己的流程文件。没有外发、填参、发布车辆精度、更改科学状态或编辑其他车道交付物。

---

## 历史执行记录（保留原日期与结论；当前排期见上文）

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
| 可执行验收条件冻结 | 部分满足 | §2 帧预算与 §3 操作反馈/实时比已在参考机当前会话测量（PERF-001），主显示适配器仍未确认；高精度/CFD 资源字段待办 |
| Qt/3D 可行 | 满足（M0 原型级） | 应用帧预算 6 次 P95 ≤ 16.7 ms（参考机） |
| 多体后端（Chrono）通路 | **未满足** | Chrono 尚未接入应用；需用户决定接入时机 |
| CFD 执行通路 | 部分满足 | `tools/cfd` 可跑；无网格研究；AeroMap 导入契约已有但未接入物理 |
| 数据授权清单 / 基线参数冻结 | **部分完成，整车对照阻塞** | US 2024 两款后驱身份与 EPA 标签已建档；原始试验表已下载，但 Model 3 驱动字段矛盾、330i 多组系数及身份映射尚未核准；完整许可/工程参数仍缺 |
| 模型规格 | 部分满足 | 纵向/扩展/横向/载荷转移/AeroMap 契约有文档；参数全部 `assumed` |
| 验证案例 | 部分满足 | 解析/收敛/复现/导入已有；整车 ≤5% 对比阻塞 |

结论：**M0 未整体通过**，不能进入 M1 验收；阻塞项为完整基线参数与身份口径核准、Chrono 接入及未完成的 CFD 验收字段。参考机当前会话性能已测，但主显示适配器及渲染区域变化仍为开放限制。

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
- **工程接线完成（2026-10-13）**：REQ-004 / DES-001，仅显式 extended 启用，地图替换 Fx/Fy 并施加 CG Mz；默认无图行为不变。不支持 Cz/CMx/CMy、参考点诱发侧倾/俯仰及非仅零姿态域在装载时拒绝，不伪装六自由度。
- DP5 纵向保持 + RK4 横向分区，CSV 分别记录最终瞬时与区间实际输入；原始图 SHA/FNV/schema/policy/height 冻结入 schema2 清单，旧无图 schema1 重放保持。手写平面图只作 assumed 软件夹具，科学状态不变。
- 实际 Windows 构建/部署成功，完整检查 66/66；独立 runner 受影响选择器 19/19、format-check 0、EPA 转录 OK。Gemini 3.8 Flash/high 基于实际 diff/status 与新增文件独立复核，无阻塞接线缺陷。无真实气动图验证或 CFD 运行，地图路径未做性能验收。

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

### 2.12 本机 Windows 构建与数据下载（2026-10-12）

- 所有者本次选择：先执行本机 Windows 构建，GitHub CI 暂缓。本机 `gh` 未登录；未批准或启动远程 `windows-build`，O-001 保持待办。
- `.\tools\build.ps1`：MinGW/Qt 桌面与 CLI 编译完成，CTest **51/53 通过、2 项失败**，脚本退出 1，因此 Qt 部署步骤未执行。失败为 `cli.replay_determinism`、`cli.replay-export`，均报告 `Non-numeric CSV cell`；日志在 `build/Testing/Temporary/LastTest.log`。本机 CSV 为 CRLF，`src/manifest.cpp::readCsv` 以二进制读取且未去掉行尾 CR，数值全串检查拒绝末列。此处只记录，尚未修复。
- EPA Test Car List 与 UDDS/HWFET、FTP/US06、两份换挡参考共七个原始文件已下载；来源、哈希、循环统计见 `docs/DATA_DOWNLOADS.md` §2.1。O-004/O-006 的下载阻塞已解除，但车型参数提取、REQ-003 A5 独立核对及方法冻结尚未完成。未运行车辆能耗对照。
- `python tools\verify-baseline-epa.py` 本机退出 1：现有 `vehicles.csv` 原始字节哈希与归档预期不符（`b1ff0e30…` vs `33e3caeb…`）；只在内存中将 CRLF 转 LF 后，完整 SHA-256 恰与归档预期一致，定位为换行字节差异。原始数据换行策略须明确后再扩展参数转录；本次未改动该 CSV、参数文件或核对脚本。
- Argonne D3 页面再次返回 HTTP 403，O-005 仍需浏览器人工下载，不阻塞 EPA 路径。

### 2.13 原生多模型编排（2026-10-13）

- 所有者同意在 Opus 不可用时使用替代模型：GPT-6.1 Sol 负责主编排，沿用专业角色模型分工；未重新安装 OMO 插件。
- 新增 `requirements-analyst` / `twin-validation-pm` 原生 profile（Grok 4.7/high），更新 lead 的依赖、文件所有权、失败回交和两道独立把关协议。§2.8 的“尚未注册”是历史状态，现已解决。
- 新会话发现九个角色；已实际跑通 GPT 主编排向上述两个 Grok 角色的同步只读派发，运行事件确认模型/档位，退出 0。详见 `docs/MODEL_ROUTING.md` §8；中文返回乱码另行核查，不作为正式科学证据。
- 本轮只改编排配置和直接相关文档，未修复 §2.12 的 Windows 回放失败、CSV 哈希差异，也未运行车辆对比。跳过 simulation-reviewer；编排规则由所有者审核。

### 2.14 本轮执行结果与当前优先级（2026-10-13）

- **Windows 修复完成**：CRLF 行终止处理与末列空单元回归；EPA `vehicles.csv` 恢复核实过的 Git blob 字节，新增 `-text`，冻结 SHA-256 不变。Kimi `simulation-reviewer` 基于实际 diff/status 独立复核，无高置信缺陷；原 CSV 的 stat 标记已通过确认无内容差异后刷新。跨平台字节哈希仍不保证相同，未升级科学表述。
- **构建/部署与 smoke**：本机 `.\tools\build.ps1` 53/53、退出 0；`python tools\verify-baseline-epa.py` OK。`smoke-confirm-20261013` 真实应用退出 0，OpenGL/暂停冻结/单步/总体判据均 true，科学状态仍 `unvalidated`。
- **远程 CI**：`gh` 登录已可用，无需继续把当前失败当“待批准”。PR #3 / 修复提交 `8d3dd36` 的 push 运行 38281671483 与 PR 运行 38281680437 均成功，日志确认 53/53；旧 `0995122` 的失败与本机相同，未盲目重跑旧提交。
- **参考机性能已测**：延迟 3×1000 样本、legacy/extended 各 3×600 s、帧预算 3×600 帧均达到原门槛；原件在 `build/plan-perf-20261013/`，独立性能证据卡 `docs/evidence/PERF-001.md`。按该卡提案更新 ACCEPTANCE §2/§3，§4 科学状态不变。主显示适配器未确认；场景区域 1422×589 不与旧 1422×605 基线直接比较。
- **输入门禁未通过**：`docs/evidence/status-change-drafts/EPA-INPUT-001.md` 已保留所有候选差异。Model 3 RWD 行 3262/3263 名称与 `4-Wheel Drive` 字段冲突；BMW 后驱有 MFR/EPA 两组 Target/Set；id 与试验行的连接未核准。没有填 `.params`，没有运行整车对照。REQ-003 A5 仍需 EPA 公布距离及精度证据。
- **方法复核未通过**（Kimi，实际草案全文，非科学验收）：F1 结论档位冲突且 ACC 新档未批准；F2 V4 未覆盖附件能量区间，失败不能直接判“方法错误再调带”；F3 名称/最新时间不能绕过身份冲突，同一试验事件约束不足；F4 燃油链缺瞬时工况、φ、传动效率、怠速与负扭矩规则和实现前置。F5 条件带宽不能称全模型精度；F6 EV 参照列与 CD 循环口径未核准；F7 文献归属/措辞需修正；F8 冻结签名与方法版本引用缺失。未将“方法冻结”历史措辞当授权。
- **执行控制修正**：产品角色本轮缺少移动/删除工具却多次重试；父代理接管并删除截断旧副本。只读/编辑角色遇到不可用操作须立即报阻塞，不允许通过擦空源文件模拟删除；该规则已写入原生 profiles。

下一有界任务按真实依赖推进：

1. 核实适用于 2024 的官方字段定义、Drive Code `4` / `R`、Target/Set 与 ETW 口径、认证试验车连接键；保留全部候选，不用参照能耗的接近程度选输入。
2. 取得 EPA 公布循环距离与舍入精度后完成 REQ-003 A5；不新增运行后挑选的容差。
3. 按 F1–F8 修订未冻结方法版本；ACC-REV-001 只保留为所有者审核草案，不擅自落盘新声明类别。燃油链须先编号 REQ 与换挡 DES。
4. 身份与方法前置通过后，才写 REQ-002、提取参数并运行对照；否则明确维持未验证。Chrono 接入时机仍遵循第一张纵向证据卡之后的已记录决定，不绕过依赖。

## 3. 通用规则

本轮续执行记录（2026-10-13）：

- PR #3 已合并；本地修复基线位于 main。PR #4 的两个 Windows 构建检查均通过，编排/流程文件仍提交所有者审核，不将 CI 通过当成自我批准。
- 新归档两张 EPA 官方循环图与一份历史字段定义 PDF，哈希与实际 CLI 导入记录见 `docs/DATA_DOWNLOADS.md` §2.2。主协调器核对 UDDS 1369 s / 7.45 mi、HWFET 765 s / 10.26 mi 的公布显示精度；`EVD-004` 如实披露独立证据角色无法接收图像、未独立复算的限制，不宣布独立读图验收或整车验证。
- `EPA-SOURCE-002` 确认取回的 EPA-420-B-26-026 虽发布于 2026 年 8 月，标题仅覆盖 2000–2009 年款。不能用其历史 Drive/试验程序代码消除 2024 表内冲突；2024 适用定义、标签与试验配置连接以及 CD AC/DC 边界仍阻塞。专业研究角色无网页工具，获取由主协调器承担，不反复派发不可执行的网络任务。
- 所有者明确选择：**仅完整 M0 科学验收通过后关机，仍阻塞则不关机**。当前整车验证、多体约束、CFD 网格研究及方法冻结未通过；本轮不启动关机，也不建立绕过验收的延时关机任务。
- EVD-002 方法与效率文献已修订为 **v0.2 未冻结草案**，修正附件全区间反解、失败结果保留、身份与参照列前置及文献归属提示；先验中心/范围与整车 5% 门槛未变。同步修订不确定度技能，不能用技能授权对比。
- 独立复核：Kimi 完成现行全文数学核对，但指出实际 diff 交接被 PowerShell 数组序列化损坏，另有技能中间量、未证实插值误差、舍入等号及陈旧交叉引用四项。已修复工件及四项文本；应所有者速度反馈，实际冒烟确认 `gemini-3.8-flash/high` 当前入口可派发，再由 Gemini 读取完整 627 行实际 diff 并接续核对这些修复，结论无阻塞改动缺陷。没有重复整套数学复核，也没有因此批准方法冻结或科学验收。论文原文与官方输入门禁仍未解决。

- 小任务直接做；物理改动先 `physics-architect` 定稿；完成后由不同模型家族 reviewer 复核（`docs/AGENT_AUTOREVIEW.md`）。
- 执行授权（2026-10-13）：所有者只查看最终 Qt 效果；后续排期、技术决策、模型选择、任务分配与常规工程交付由主协调器负责。只有无法自动取得的数据或必须由所有者完成的认证/授权操作才集中提示。冻结门槛不放宽，独立复核与完整 M0 通过后才关机的约束不变。
- BMW 燃油链前置已形成 `docs/requirements/REQ-005.md`：覆盖瞬时工况、功率归属、怠速/DFCO、附件、换挡、缺失输入与试算原子记账。当前仅为待设计与独立复核的需求草案，不是实现授权或方法冻结；下一步先完成物理设计，再有界实现并复核，不解除 EPA 身份/参照阻塞。本次需求与排期文档变更未涉及代码，跳过构建及代码复核；实质物理设计仍须独立复核。
- 续执行：`DES-002` 已落盘，Gemini 基于实际 diff/status 与新增全文复核无阻塞缺陷。四项非阻塞建议分别以双端权威反拖解算、严格边界比较、怠速等值 Overrun 不可用和类型安全 availability 处理。现仅批准 S0 独立燃油映射/保持工况接受步记账及合成测试，尚未实现，不接现有 extended、Qt 或生产 CLI；S1/S2、真实填参和科学门禁仍保留。参数文件当前 BMW 18 项、Tesla 16 项 missing；这不含尚未入格式的燃油图/控制规则等能力输入。
- S0 后续工程交付完成：独立燃油映射、怠速/DFCO、类型安全不可用、冻结配置及保持工况 trial/accepted 记账，新增12项检查。独立runner完整Windows构建/部署78/78、format-check0。Gemini实现复核没有返回结论，转Grok4.7/high读取实际diff/status并核查核心代码及事务测试，无阻塞缺陷；不宣称完整需求或实车验证通过。下一有界任务为S1后驱定挡与双向损失接入设计；真实地图/规则仍missing，S1/S2未自动批准。
- S1代数子切片完成（DES-003）：后驱定挡双向/两权威端口、严格数值域及S0纯工况桥接，14项新增检查，总注册92项。完整Windows构建/部署92/92，Grok实际改动复核发现一处零轮速缺模式错误，修复后14/14与format-check0并获独立确认。动态阶段求积、机械联合事务、换挡及Qt/生产CLI尚未接入，不标完整S1或实车验证完成。下一步先设计与共享应用衔接的阶段事务，不以端点油耗冒充真实积分；EPA数据门禁继续阻塞。
- DES-004动态设计已完成：共享现有DP5后端，显式后驱固定挡配置、真实阶段WR/净转矩、燃油kg与附件/损失/端口work同阶段积分，完整公共步原子发布。Grok实际diff/status设计复核无阻塞，批准仅阶段A内存应用与合成动态检查；尚未实现/运行。先共同policy保默认，再真实动力装配、求积事务、共享内存应用及失败/细化证据，不再只交helper。L上限公式与D1/D2实际域/数值证据为交付前置，不能借旧性能或一阶推导当通过。生产导入/Qt新入口/换挡及科学门禁保留。
- 阶段A实现完成：真实ExtendedExperiment后驱固定挡、阶段燃油/附件/损失/端口work与误差控制，完整公共候选原子发布，共享内存记录。D1/D2原域/原.15s完成，独立runner完整103/103、部署成功；Grok实际源码/测试/模型文档复核无高置信阻塞。非阻塞项已处理：显式挡位索引不适用标记；容量失败lastAccepted/recording、拒绝audit和L非区间证书边界写明。修订后再次完整103/103及受影响25/25，format-check0。九项细化均处舍入级，全部UNVALIDATED/no order，不升级科学状态。新路径未接Qt/生产CLI/格式。
- 加速执行调整：减少中间交接与重复验证，采用单一实现者一次端到端交付、独立实质复核后一次发布，不缩减冻结门槛或忽略失败。下一有界任务为阶段B共享应用的生产配置/记录/重算边界设计，再安排显式Qt入口；不另复制solver。真实EPA口径与授权地图无法用缩短工程工期消除。
- 阶段B生产链完成（REQ-006 / DES-005）：严格单文件合成配置、共享唯一准备对象与同步125列记录、manifest3和类型化重算、显式CLI及Unicode路径。新增15项，总118项，独立runner完整Windows构建/部署118/118；Grok实际diff/status/新全文复核确认实际负反拖端口及estimated派生来源两设计阻塞关闭。旧replay错误码非阻塞回归修复并定向验证，未识别文件不因正文出现schema3字符串误判。默认Qt/旧CLI仍不变，不升级任何科学状态。
- Qt显式导入/展示切片已实现（REQ-013 / DES-007）：复用prepareDynamic及唯一DynamicInteractiveSession，不在界面计算燃油；desktop入口与manifest3一致，仅完整记录可封存，维持不可用/未验证/固定质量/未闭合警告。真实地图/EPA口径与科学验证仍阻塞，不能关机。
- 全分支整合（2026-10-13，所有者明确包含额外远端分支）：#4–#9已合并main；历史内测需求重编号REQ-009～012/DES-006，保留桌面前缀重算/审计/中性包而不覆盖dynamic/平面AeroMap。注册132项；额外资料/方法仅草案，旧EVD-002.md归档、现行v0.2未冻结，不能借合并批准六级来源或车型填参。阶段C外发/真实Qt动态入口尚未批准。
- 整合独立证据：实际Windows构建/部署132/132、format0；Qt真实smoke exit0、OpenGL/暂停/单步均true，11件产物位于`build/all-remote-integration-smoke/`。Grok实际完整diff复核无阻塞；非阻塞三项分别修正未冻结方法邀请口径、内部/外部包车身范围和部分导出UI提示。模型方程/科学状态不改，干净Windows与许可审核仍待办。
- 额外资料分支合并为草案：REQ-008与PRD-REV-001不批准实施或第六来源，单点数据不伪造AeroMap轴；BMW加拿大PDF标量仅候选，US2024适用身份/原件/许可缺失不填参数。O-007保留干净Windows；DrivAerNet++为O-011、BMW候选核准为O-012。资料文档冲突直接核对，未改代码/PRD/科学状态，跳过重复构建与代码复核。
- Qt工程证据：新增9项会话测试，共141项，独立runner完整Windows构建/部署141/141、format0；D1/D2真实Qt运行及151行导出由最新CLI重算最大差0。Grok首次实质复核指出失败后排队Start/Pause杀死worker、Reset假成功的阻塞，已窄修并以真实worker失败/重置失败/恢复回归覆盖，定向9/9与新D1/D2及旧演示smoke通过。动态模式隐藏旧演示数值，结构文字不回落直六/双涡轮；最终窄复核与发布状态见 `docs/DYNAMIC_FUEL_MODEL.md`。未执行新物理/标定设计或科学状态升级。
- Qt最终窄复核已完成：Grok确认worker恢复阻塞和两处文字gating关闭，无新高置信阻塞；未重跑二进制或全套，资源耗尽fatal仅代码核对。REQ-013有限工程交付结束，后续回到EPA身份/口径与授权地图数据门禁，不以新GUI替代科学验收。收尾状态文档属于小项，跳过重复设计、构建与代码复核。
- 禁止下载/提交厂家 CAD；外形为原创程序化几何（`docs/EXTERIOR_DESIGN_IP.md`）。
- 任何"通过"要有可复现命令与证据；`CTest 通过 ≠ 科学验收`。

## 本轮证据交付（2026-10-15，evidence-delivery-20261014）

本节由 vehicle-lead 记录本轮事实与数据止损安排；此前执行记录与历史原文保留。本轮工作树为 `C:/Users/94720/.codex/worktrees/evidence-delivery-20261014/数字汽车`。止损安排不放宽 PRD / ACCEPTANCE 冻结门槛，不批准预算、外部联系、路线切换或发布；流程与战略文件仍待用户审核。

### 本轮事实与结论边界

### 每任务状态与阶段结算（T13）

下表 PASS 仅表示本轮分配的有界任务交付完成；草案、预登记、工程运行和交接均不构成科学验收，也不使待签文本生效。证据路径相对本工作树；既有运行结果按其固定源码与场景记录，不为当前整树背书。

| 任务 | 状态 | 一句话证据与路径 |
|---|---|---|
| 1 | PASS | PR #13 的状态、head 与检查结果已核对，独立工程复核记录为 APPROVE；见 `build/evidence-delivery-next-20261014/task-1-pr.json`、`docs/reviews/REV-004.md`，合并决定仍待所有者。 |
| 2 | PASS | 五个原始文件字节恢复及散列核对已交付；见 `build/evidence-delivery-next-20261014/task-2/` 与 `car-data/argonne-d3/raw/SHA256SUMS.txt`、`car-data/drivaernet/SHA256SUMS.txt`，不核准身份或许可。 |
| 3 | PASS | `data.*` 正常散列与篡改、缺失、清单错误场景的校验入口及验收输出已交付；见 `build/evidence-delivery-next-20261014/task-3/acceptance.txt`、`build/evidence-delivery-next-20261014/task-3/ctest-ok.txt`。 |
| 4 | PASS | 黑/灰/白名单及“区间一致（未验证）”声明草案完成文档自检；见 `docs/requirements/prd-revision-drafts/ACC-REV-002-graylist.md`、`docs/requirements/prd-revision-drafts/ACC-REV-001-near-acceptance-claim-class.md`、`build/evidence-delivery-next-20261014/task-4-review.md`，文本待签批。 |
| 5 | PASS | D3 四试验字段/时基盘点、代理车预登记与能力缺口交接已落盘；见 `build/evidence-delivery-next-20261014/task-5/inventory.md`、`docs/evidence/EVD-005-proxy-method.md`、`docs/design/DES-010.md`、`docs/requirements/REQ-016.md`，未运行真实对照。 |
| 6 | NOT-STARTED | G2–G6 未获逐项签批，替代参数任务未启动；依据 `docs/requirements/prd-revision-drafts/ACC-REV-002-graylist.md` 灰名单批准栏，不以方向批准代替逐项授权。 |
| 7 | PASS | 固定源码中性包、148/148 CTest、导出/重放/篡改拒绝及 GUI 工程证据已交付；见 `build/evidence-delivery-next-20261014/package/REPORT.md`、`build/evidence-delivery-next-20261014/package/evidence-ledger.json`；format-check 预存失败转 [issue #14](https://github.com/leopold1989/indigit-cat/issues/14)，包其余门全过，格式门仍未通过。 |
| 8 | PASS | 第三方许可账本及干净机操作交接完成；见 `docs/evidence/status-change-drafts/LICENSE-LEDGER-001.md`、`build/evidence-delivery-next-20261014/task-8/task-8-check.txt`；干净机 **NOT-RUN**，按 O-007 交接环境/权限，许可仍待核。 |
| 9 | PASS | 数据请求草案与 EPA 缺口复查表完成；见 `docs/evidence/status-change-drafts/DATA-REQUEST-001.md`、`docs/evidence/status-change-drafts/EPA-SOURCE-003.md`、`build/evidence-delivery-next-20261014/task-9-check.txt`，请求保持 DRAFT / UNSENT。 |
| 10 | PASS | 数据缺失止损安排与本轮事实纠偏已记录；见本节、`docs/STRATEGY.md`、`docs/requirements/REQ-003.md`、`build/evidence-delivery-next-20261014/task-10-check.txt`，未授权外部联系或放宽冻结门槛。 |
| 11 | PASS | CFD 资源清单与外部任务失败契约需求完成文档自检；见 `docs/design/DES-009.md`、`docs/requirements/REQ-017.md`、`build/evidence-delivery-next-20261014/task-11-fix.txt`，未实现或执行 CFD 科学运行。 |
| 12 | PASS | 证据卡模板已补齐“区间一致（未验证）”声明字段及 ≤5% 边界；见 `docs/evidence/TEMPLATE.md`、`build/evidence-delivery-next-20261014/task-12-check.txt`，G11 文本待签批。 |

**T13＝本轮结算**：本状态表与 `docs/OWNER_ACTIONS.md` 的 O-013 构成本次阶段交接；自检工件为 `build/evidence-delivery-next-20261014/task-13-check.txt`。下一触发条件为用户逐项签批 **G2–G6 / G14**，以及 **G8 / G11 / G13 文本签批**；签批须按灰名单批准栏逐项留痕。PR #13 与本分支 PR 的合并均需用户明确同意，任务 PASS 不授权合并。

本次只做两文件文档结算，跳过需求设计、物理/数值设计、代码实现、构建测量及两道独立把关；文档自检不替代独立复核或科学验收，流程文件仍由用户审核。

### 既有事实明细

| 事项 | 本轮核对与交付 | 限制 / 下一触发 |
|---|---|---|
| PR #13 | `docs/reviews/REV-004.md` 记录独立工程复核 **APPROVE**、无 blockers；2026-10-15 直接查询 [PR #13](https://github.com/leopold1989/indigit-cat/pull/13) 仍为 OPEN、mergedAt=null | 未合并；APPROVE 是 REV-004 文档内的工程结论，不是 GitHub 正式审批或科学验收 |
| 5 个原始文件恢复 | D3 `62005011/12/19/21 Test Data.txt` 与 DrivAerNet `DrivAerNetPlusPlus_CarDesign_Areas.csv` 按 CRLF 恢复；本轮直接重算两目录 `SHA256SUMS.txt`，**11/11 匹配**。EPA UDDS/HWFET 与 2024 Test Car List 原件另与 `docs/DATA_DOWNLOADS.md` §2.1 SHA 逐项匹配 | 关闭原字节散列不符的当前阻塞，不追改历史观察；身份、参数转录、许可、方法与整车验证仍未核准 |
| `data.*` 校验入口 | `CMakeLists.txt` 已注册 `data.checksums`、`data.tamper`、`data.missing`、`data.malformed`、`data.traversal`（1 正向 + 4 负向，共 5 用例），入口为 `vehicle_data_checksum` 与 `tests/data_checksum_test.cmake`；运行方式 `ctest --test-dir <对应构建目录> -R '^data\.' --output-on-failure` | 本轮只核对接线与原件散列，不声称重跑这五项 CTest，也不升级科学状态 |
| ACC 修订草案 | `docs/requirements/prd-revision-drafts/ACC-REV-002-graylist.md`（当前 v0.1）列黑/灰/白名单与止损规则；`ACC-REV-001-near-acceptance-claim-class.md` **v0.2** 增补“区间一致（未验证）”声明档 | 均待用户文本签批；方向批准不等于文本生效，区间覆盖不等于 ≤5% 通过 |
| 代理车预登记 | `docs/evidence/EVD-005-proxy-method.md`、`docs/design/DES-010.md`、`docs/requirements/REQ-016.md` 已形成 2020 D3 双电机长续航代理车的方法/能力/需求交接 | 已由 REV-007 独立复核 APPROVE（2026-10-15）；未实现、未运行；代理车结果不能转作 2024 RWD 基线验证 |
| 许可账本 | `docs/evidence/status-change-drafts/LICENSE-LEDGER-001.md` 已登记第三方许可与干净 Windows 验收缺口 | 草案，许可材料与干净机证据仍待核，不是外发放行 |
| CFD 工程需求 | `docs/requirements/REQ-017.md` 已形成资源清单与外部任务失败契约 | 草案、未经独立复核；不授权实现或科学运行，不关闭 CFD 科学门 |
| 格式既有问题 | [issue #14](https://github.com/leopold1989/indigit-cat/issues/14) 为 OPEN：main 轮胎模块既有 `format-check` 退出 1 问题 | 本轮不修代码；保持 format-check 必须退出 0 的要求，不将 issue 存在计为修复 |

### 数据缺失止损表（对应 ACC-REV-002 G1–G8）

请求日期统一为 **2026-10-15 本轮登记请求（DRAFT / UNSENT）**，不表示已向外部发送或已获回复；现有 `DATA-REQUEST-001.md` 仍是请求草案。复查点为登记后 90 天 **2027-01-13** 或下次阶段结算，取先到者；实际外部发送须另行授权并记录实际日期。到期处置仅在复查确认仍缺失时记录“永久缺失（截至实际复查日期）”，不提前宣布数据永久不可取得。

| ID | 缺失数据 | 请求对象 | 请求日期 | 复查日期 | 到期处置 |
|---|---|---|---|---|---|
| G1 | 2024 事件级身份 crosswalk：BMW efid/试验组及 Tesla 3R024/3R124/config/drive mode 连接 | 用户 / 数据授权负责人向 EPA、BMW、Tesla 请求正式 crosswalk | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G2 | 真实试验质量、载荷与惯量记录；ETW 与实际质量的适用关系 | 用户 / 数据授权负责人向 EPA、试验机构与车型数据持有人请求 | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G3 | 唯一道路阻力 A/B/C 与事件设置、Target/Set 场景角色、BMW 两套配置适用关系 | 用户 / 数据授权负责人向 EPA、BMW、Tesla 与试验机构请求事件原件 | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G4 | 发动机扭矩/BSFC、电机/逆变器效率授权地图与适用域，独立验证数据 | 用户 / 数据授权负责人向 BMW、Tesla、动力系统供应商与测功机机构请求 | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G5 | 基线真实尺寸轮胎 MF 系数、授权试验数据及独立验证集 | 用户 / 数据授权负责人向轮胎供应商与轮胎试验机构请求 | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G6 | 质心、惯量、悬架硬点测量或授权资料 | 用户 / 数据授权负责人向 BMW、Tesla 与车辆测量机构请求 | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G7 | 基线真实六分量气动映射、风洞参考与适用性；合法通用参考几何及许可缺口 | 用户 / 数据授权负责人向风洞机构、气动数据持有人与通用几何权利人请求；不请求下载厂家 CAD | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |
| G8 | 两款基线整车授权实测（≤5% 对照）及独立验证集；D3 代理车不补基线缺口 | 用户 / 数据授权负责人向基线车实测持有人、Argonne 与车辆试验机构请求适用数据及许可 | 2026-10-15（登记；DRAFT / UNSENT） | 2027-01-13 或下次阶段结算，先到者 | 标“永久缺失（截至日期）”→该车整车验证 ACCEPTANCE §4 保持阻塞→仅按 PRD §7.2 发布未校准研究原型；重开：自测（需预算）/机构合作（需书面许可）/换车（属战略变更），均需用户另行决定 |

PRD §7.2 的“未校准研究原型”仅是缺授权参考数据时的声明上限；其余发布条件、许可和外发授权仍须满足，本表不宣称已可发布。取得新数据后按原身份、方法、许可及标定/验证分离门重开；旧替代结果和到期记录保留。

本轮为三文件文档事实纠偏与台账交付，跳过物理/数值设计、代码实现、构建测量及两道独立把关；文档自检不替代科学验收。自检工件：`build/evidence-delivery-next-20261014/task-10-check.txt`。
