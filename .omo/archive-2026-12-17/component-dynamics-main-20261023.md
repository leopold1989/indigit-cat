# component-dynamics-main-20261023 - Work Plan

## TL;DR (For humans)

供后续开发者执行的组件动力与车身姿态计划：先修正已定位的物理和积分错误，再把轮胎、悬架与动力地图接成可调节、可记录、可复算的模型。

完成后，使用者可以比较同一车辆更换组件后的动力、能耗和姿态变化，看到每项参数来自哪里、模型适用于什么范围，以及哪些结论仍缺独立测量支持。

选择复用现有实现、独立版本的新组件后端与明确的力/能量所有权。不会扩展碰撞、麋鹿试验、厂家外形或以视觉效果代替物理；不会承诺缺少实测依据的整车精度。

**Effort:** XL

**Risk:** High，主要来自多自由度耦合、历史记录兼容、数据有效域和独立验证缺口。

本次只交付计划，不执行开发。计划包含原子提交、失败保存和后续补缺规则；实际工作由其他执行者接手。高精度双审因本机安全读取能力不足尚未完成，已如实记录。

---

> TL;DR (machine): XL / High；5 波次，28 项任务 + 4 项最终复核；plan-only；物理修复→组件耦合→数据/能量→应用贯通→证据/main 交付。

## Scope

### Affected user and ideal state

面向调节车辆组件的项目所有者、接手开发/构建的 agent、使用 Qt/CLI 比较实验的人，以及复核数据和公式的人。目标是让同一套组件参数实际影响动力与车身姿态，并能解释、记录和复算这种影响。

本次授权仅为制定计划并提交 main；本文件所有任务均未执行。开发由后续 agent 接手。本计划不批准 PRD/验收条件修订，也不改变现有科学状态。

| Row | Statement | Reason |
| --- | --- | --- |
| IS-1 | 一份版本化组件配置驱动轮端力、动力性能与 heave/roll/pitch；几何和质量定义一致。 | 组件调节是目标，车型品牌不是当前研发主线。 |
| IS-2 | 力、力矩、功率、热量各有坐标/作用点/单位/唯一所有者；域外输入明确失败。 | 可解释的物理结果比外观可信更重要。 |
| IS-3 | CLI、Qt、记录、回放和报告消费同一接受状态，显示真实模型/数据身份。 | 防止界面与求解器、历史记录脱节。 |
| IS-4 | 执行完成、数值验证、独立实测验证分别呈现；缺失数据不变成默认真值。 | 生成数据和多模型一致不等于科学验收。 |
| IS-5 | 每个可独立交付的增量可测试、可追溯地推送 main，不覆盖用户改动。 | 用户要求任务完成后保存到仓库。 |
| IS-6 | 收尾后形成有优先级、恢复条件和负责人角色的剩余问题清单。 | 持续改进有证据、有边界，不在外部阻塞上空转。 |
| GAP-1 | CG 气动力进入载荷转移、轴载截断、端点 ay、极短终段四项错误仍在源码。 | 先修基础可信度；任务 2–6。 |
| GAP-2 | 轴距/CG/静载定义分散；MF52 与主实验未连接；横向和纵向采用拆分状态。 | 组件耦合基础缺失；任务 8–10。 |
| GAP-3 | 主应用无动力反馈驱动的悬架/车身姿态；离线七自由度实验不是闭环后端。 | 需要真实状态而非姿态动画；任务 11–12、18、22。 |
| GAP-4 | EPA 电驱地图、动态燃油、热模型各有不同功率边界；ICE/EV 实测域和整车验证缺失。 | 避免重复损失和虚假节能结论；任务 13–16、23。 |
| GAP-5 | CFD 迭代/网格证据未准入；来源转换、holdout、独立测量不足。 | 资料包完整不能直接施力；任务 13、17、19、26。 |
| GAP-6 | 新组件能力尚无统一会话、记录/回放、CLI/Qt 与报告路径。 | 新求解器必须能实际使用；任务 20–24。 |
| GAP-7 | 当前机器缺参考 C++ 工具链；跨家族最终复核未完成，历史测试不可挪用。 | 建立新候选的证据；任务 1、25–28、F1–F4。 |
| GAP-8 | DES-023 M01 的一般采样密度不变要求与梯形 RMS 定义冲突。 | 修正提案内数学预期，不改变冻结门槛；任务 7。 |

### 基线与已核实事实

- 2026-10-23 已从 origin/main 快进到 `06d373a0bd0c177820600ec8be6f4289c940237f`；本计划引用行号均针对该提交。执行者先确认新的 main，若相关源码已变更，只重新核验受影响条目。
- 新 main 已含公共 `vehicle_common` 库、REQ-030–034、CFD/平均流提取、三份离线数据与 10 轮 UI 工作。不得重新合并旧工作树或重建已有模块。未跟踪的 `car-data/Mean Results/` 属用户数据，不纳入提交。
- `src/extended.cpp:440–449,854,1186–1188,1056–1058` 是四项修复入口；`src/dynamic_fuel.cpp:157–182` 的正载荷/Lipschitz 上界受载荷公式改动影响。
- `include/vehicle/extended.hpp` 默认轴距 2.85 m，与 `include/vehicle/lateral.hpp` 的 a+b=2.7 m 不一致；默认前静载比例也不能与 b/L 独立选择后仍声称同一几何。
- `include/vehicle/tire.hpp:54` 已定义 MF52 接触坐标和滑移符号；主实验尚未消费。`tools/simulation_data/ride.py` 的轮胎扫描与受规定激励的七自由度实验是分开的。
- A 电驱地图为 EPA 派生 `estimated`，B 轮胎/姿态为 `assumed`；C 为原创无轮矩形车身的实际离线 CFD，输入仍为 `assumed`。C 最后两级最大系数差约 7.07%，未满足 2%，且迭代误差未排除。保持 `map_eligible=false`。
- 完整 A/C 包在本机历史目录 `C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat/external-cfd/req033/` 可达，但不随 Git 交付。发现阶段清单逐文件长度/SHA256 匹配 A 27/27、B 32/32、C 728/728；不含 manifest 与 COMPLETE。执行时必须重新校验，不依赖这段文字。
- 当前 checkout 无 `tools/.venv`、Qt/MinGW、参考 LLVM；`C:/Python312/python.exe` 为 3.12.6，裸 `python` 为 3.14。工具清单和旧 203/203 等记录不是本候选的验证。本次未构建、未测试、未运行仿真。

### 已选方案及边界

1. 保留 legacy/extended/dynamic 的明确模型边界，先修其缺陷。新组件后端采用独立 opt-in `component` 模型；禁止默认替换已有实验或静默解释旧记录。发生输出语义变化的同一提交必须更新模型身份和消费者。
2. 新组件后端保持 C++20/std-only；四轮平面运动 + 小角度车身垂向/侧倾/俯仰及四个簧下垂向自由度。不是空间刚体碰撞或完整悬架多体。采用实际轮端力反馈，关闭被替代的准静态载荷转移公式；不把离线 prescribed-acceleration 再当外部力矩叠加。
3. 新模型支持前进行驶、从静止起步、制动至停、正常范围转向与平整/有界路面激励。反向行驶、腾空再接触、超出小角度/轮胎有效域必须拒绝。旧 grade 模式仍禁止转向、侧风、mapped aero；DynamicFuel 仍固定 RWD、平路。
4. 燃油路径复用现有动态燃油接口；电驱首先闭合 DC-link→EDU→轮端端口。电池电化学、充电墙端能量、真实 SOC/温度地图、真实再生制动、燃油消耗改变质量及完整燃烧热闭合仍列能力缺失，不宣称本计划完成整个 PRD。任务 28 为这些后续项形成编号需求建议，不能用常量伪装已实现。
5. 使用现有工具链及本地算力，不采购、不增加隐式必需库；Chrono 10.0.0/MSVC 为可选独立进程，Qt/MinGW 不能直接链接其 C++ 对象。离线 OpenFOAM 不进入交互步。缺少可选后端只阻塞该后端证据，不阻塞纯核心验证。
6. 探索配置可使用明确 `assumed/estimated` 参数；缺失实测参数/holdout 阻塞相应科学结论，不阻塞合成夹具下的软件开发。数据源许可、来源和适用域保留；非盈利不等于可任意再分发。

### Must have

- 同一时间只有一个 `cpp-implementer` 写工程代码；产品、设计、证据和独立复核按 AGENTS 的文件归属串行交接。
- 每项行为变更先有编号 REQ 和适用 DES；每个公式写适用假设、帧、作用点、SI、独立 oracle、误差尺度和失败域。
- 调参比较必须冻结除目标组件外的共同输入，记录不利指标和无改善结果，不用同一数据标定又验证。
- 每个任务的必要 QA 必须执行并保存真实退出码；允许减少重复全量测试，不允许省略针对性测试或把 NOT-RUN 写 PASS。

### Must NOT have (guardrails, anti-slop, scope boundaries)

- 不扩展碰撞/麋鹿试验、厂家 CAD、品牌精度营销、无关 UI 重做、实时 CFD 或双向高保真耦合。
- 不改 `docs/PRD.md`、`docs/ACCEPTANCE_CONDITIONS.md` 的冻结门槛；不直接改历史 EVD 为新结果；不以 GPT 互审冒充跨家族独立验收。
- 不删除/覆盖原始数据、已有工作树、输出包或用户文件；不全量 `git add .`，不 force push，不移动被其他任务使用的 V: 映射。
- 不凭数据下载成功、COMPLETE、截图、CI 绿灯或多模型一致提升科学状态；不把二维平均 PIV 外推成三维瞬态湍流。

### LangGPT 执行提示词（交给后续 agent）

**Role:** 数字汽车组件动力学执行协调者；按 AGENTS 选择需求、物理设计、唯一 C++ 实现者、构建及两道独立把关角色。

**Goal:** 依本计划优先修正已证实错误，再让轮胎、悬架、传动/动力组件变化通过可解释的力与功率路径影响动力和车身姿态；产出可复算实验、证据与逐增量 main 提交。

**Context:** 基线、边界、编号任务和 QA 均以本文及仓库契约为准。已有数据只按其来源和适用域使用；未知值保持缺失。你可以自主作出本文已经确定的工程判断，不得擅自扩大权限。

**Workflow:** 检查 main 与环境→登记 REQ/DES→写反例/实现/直接测试→独立 REV→EVD 和状态草案→核对差异并推送→审查剩余缺口。只并行独立只读/不同文档归属任务；所有代码写入串行。

**Output:** 每项报告 candidate SHA、输入哈希、命令/退出码、验收与失败证据、数据/模型状态、未解决问题、恢复条件、远端 SHA。失败如实保留；在会话/额度结束前优先保存并推送已通过验收的独立增量，不提交已知破坏 main 的半成品。

**Stop:** 本轮授权任务与验收完成即交接；剩余 in-scope 缺陷追加任务继续处理。缺外部数据/工具/不同家族复核时记录具体阻塞，继续无依赖工作，不无限重复相同失败，也不宣称全平台科学完成。

## Verification strategy

所有测试由执行 agent 运行；需要用户审核的策略/冻结门槛修订不以测试代替。修复和新物理采用 TDD，工程接线采用直接单测+端到端测试，文档任务采用结构/公式反例检查。失败预期是测试断言目标，不能把任意非零退出都算通过。

执行时建立一次性证据根 `.omo/evidence/component-dynamics/<candidate-sha>/<run-id>/`，本文记为 E。不得复用旧成功文件。每项生成 `task-N/commands.log`、输入/输出清单、工具版本、实际测试名、退出码；有图形行为再保存原生截图。E 不作为默认 Git 大文件交付；可复核结论和哈希写入新 REV/EVD。清单中的本机路径不是跨机器交付保证。

以下 PowerShell 函数只是本计划的命令简写；在任务 1 验证环境后于正确仓库根目录定义，不创建新的工程依赖。若 V: 被占用，先去其拥有者的构建环境执行，不能改映射。

```powershell
$ctest = (Resolve-Path tools/.venv/Scripts/ctest.exe).Path
$cmake = (Resolve-Path tools/.venv/Scripts/cmake.exe).Path
$python = (Resolve-Path tools/.venv/Scripts/python.exe).Path
function TC([string]$pattern) {
    & $ctest --preset windows-mingw-debug --output-on-failure --no-tests=error -R $pattern
    if ($LASTEXITCODE -ne 0) { throw "CTest failed: $pattern" }
}
function PY([string]$suite) {
    & $python -m unittest discover -s $suite -v
    if ($LASTEXITCODE -ne 0) { throw "Python suite failed: $suite" }
}
```

本文声明的新增 test 名由相应任务在 CMakeLists.txt 注册，属于待实现合同，不是当前存在或通过的测试。每次先增量编译 `& $cmake --build --preset windows-mingw-debug` 并检查退出码，再调用 TC。新选择器至少选中一项；预期的每项新测试都须出现在 `& $ctest --preset windows-mingw-debug -N` 清单中，防止只跑到旧用例。失败原子性测试比较完整最后接受状态、账本与记录，不只检查异常。

| 验证层 | 不可放宽的门槛/口径 |
| --- | --- |
| 数学/单位与解析机械 | 数学归一化误差 ≤1e-10；解析位置/速度 ≤0.1%，尺度按冻结 ACC/事前 DES 定义，不能运行后调分母。 |
| 能量/步长 | 封闭系统 10 s 漂移 ≤0.1%；h、h/2、h/4 最后两级关键量 ≤1%；分段事件单列，不从舍入误差或非单调差值宣称阶数。 |
| 线性侧向与多体 | 原线性稳态/收敛门仍适用；多体位置残差 ≤1e-5 m、角残差 ≤1e-4 rad，仅在实际有该约束定义时检查。 |
| CFD | 先排除迭代未收敛，再三网格；末两级关键系数 ≤2%，近零分量用事前固定尺度；不得删掉不通过的力矩分量。 |
| 记录复算 | 同环境归一化最大差 ≤1e-6，身份/哈希/列语义一致；不同物理版本必须拒绝或用保留旧算法复算。 |
| 外部精度 | 冻结且用途独立的参照支持主要标量 ≤5% 才能提出相应状态草案；没有参照就是 NOT-VALIDATED。 |
| 性能 | 按原 PRD/ACC 测量法执行，核心 1 ms / 600 s 实时比 ≥1；Qt 原生交互/布局采用仓库既定门，不自造放宽值。 |

全量核心/桌面 CTest、参考 LLVM format-check 在任务 25 和合并候选变更后执行；Python CFD/仿真数据全集在任务 17/25 集中执行。修改对应模块后仍必须跑其直接回归。测试数量以本候选实际注册和执行为准。

## Execution strategy

### Parallel execution waves

5 个波次、28 项开发/交接任务，最后 4 项复核。波次不是多名 C++ 写入者许可：任何时刻只有一个实现者。角色文件优先 `.github/agents/*.agent.md`；实际模型能力先探测，不把角色名当跨家族证据。

| 波次 | 任务 | 可并行的只读/文件互斥工作 | 交付点 |
| --- | --- | --- | --- |
| A 基础正确性 | 1–6 | 构建机预检、需求/设计、来源盘点可互不覆盖 | 四缺陷和身份修复，分次交付 |
| B 组件与姿态 | 7–12 | RMS 提案、悬架设计、数据调研 | 可直接测试的新组件核心 |
| C 数据与能量 | 13–18 | 来源复核、离线 CFD、核心设计；写工程代码仍串行 | 有明确准入状态的数据端口 |
| D 应用贯通 | 19–24 | 可选后端比较、CLI/Qt QA、性能测量 | 可操作、可导出/复算的实验 |
| E 集成收口 | 25–28 | 构建日志复核、不同家族审查、证据整理 | main 增量和剩余问题账本 |

一个编号任务内部不同角色只能依次交接各自文件。任务 2 的最低版本判别代码由唯一实现者提交；其余文档由各自角色写，不能让架构师直接改代码。当前最高编号 REQ-034 / DES-029 / EVD-017 / REV-046 仅为发现时快照；执行时扫描并原子认领下一个未用编号，拒绝复用历史缺号。

### Dependency matrix

| Todo | Depends on | Blocks | Can parallelize with |
| --- | --- | --- | --- |
| 1 | 无 | 2–6 的可执行验证、25 | 只读来源盘点 |
| 2 | 1 的清单；测试依赖可用构建机 | 3–24 | 13 的来源研究 |
| 3 | 2 | 4、8 | 7 的文档分析 |
| 4 | 3 | 8 | 13 的来源研究 |
| 5 | 2 | 8、10 | 只读设计 |
| 6 | 2 | 8、20 | 只读设计 |
| 7 | 2 | 23、26 | 3–6 的非共享文档 |
| 8 | 3–6 | 9、11、14、19 | 13 |
| 9 | 8 | 10 | 11 的设计 |
| 10 | 9、5 | 12、15 | 13 |
| 11 | 8 | 12 | 9 的只读复核 |
| 12 | 10、11 | 16、18–20 | 14 的来源核验 |
| 13 | 2 | 14、17、19、26 | A/B 的非共享文档 |
| 14 | 8、13 | 15 | 17 的离线计算 |
| 15 | 10、14 | 16、20 | 只读数据核验 |
| 16 | 12、15 | 20、23 | 17 的离线计算 |
| 17 | 13、8；力消费依赖 12 | 18 的状态标识、20、26 | 不共享源码的测量 |
| 18 | 12、17 的准入结论 | 22 | 19 的离线运行 |
| 19 | 8、12、13 | 26 | 20 的非共享测试 |
| 20 | 6、12、15–17 | 21、22 | 19 的只读比较 |
| 21 | 20 | 23 | 22 的只读 QA |
| 22 | 18、20 | 23 | 21 的只读 QA |
| 23 | 7、16、21、22 | 24–26 | 19 |
| 24 | 20–23 | 25 | 数据复核 |
| 25 | 1–24 的工程状态已明确 | 26、27 | 独立审查准备 |
| 26 | 25 | 27 的最终完成声明 | F1/F2 的独立阅读 |
| 27 | 对应增量 QA；最终收口依赖 25、26 | 28 | 无同时修改 main 的任务 |
| 28 | 27 | F1–F4 | 无重复实现 |

独立参照、可选 SDK、不同家族服务不可用时，相关条目记为 BLOCKED/NOT-RUN，并列恢复条件；依赖的是“明确状态”还是“通过”按任务正文区分。缺失不能勾成已通过的科学任务。后续无此依赖的工程任务可继续。

## Todos

> Implementation + Test = ONE todo. Never separate.
- [x] 1. 固定执行工作树、工具链与候选基线
  - Recommended task executor category: unspecified-low；vehicle-lead 协调，build-runner 只执行命令，低推理。
  - Closes: GAP-7。依赖：无。范围：任务专属工作树、构建目录、环境证据；不改产品代码。
  - References: AGENTS.md；docs/ENVIRONMENT.md；tools/setup.ps1；tools/build.ps1；CMakePresets.json；.github/workflows/windows-build.yml。
  - 行动：记录 `git status --short`、`git worktree list`、`git rev-parse HEAD`；建立从最新 main 派生的执行工作树。核实 Python 3.12.6、CMake/CTest 3.31.6、Ninja、Qt 6.8.3、MinGW 13.1、LLVM 23.1.3。setup 使用裸 python，须在该进程 PATH 优先放已核实 Python312；不得改全局 Python。构建脚本的 V: 已被占用则转交拥有该映射的构建机，不重映射。
  - Acceptance criteria: 工具绝对路径/版本、源码 SHA、脏文件、构建输出均有回执；缺工具写 NOT-RUN，不能用另一版本顶替。
  - QA happy: 在参考环境运行 `powershell -NoProfile -File tools/setup.ps1`、`powershell -NoProfile -File tools/build.ps1`，记录完整基线失败而非先修无关问题。QA failure: 用 `Test-Path tools/.venv/Scripts/ctest.exe` 和 `subst` 预检缺工具/占用映射，确认不会启动错环境或删除映射。Evidence: E/task-1/。
  - Commit: 无代码提交；日志摘要由后续 EVD 引用，不提交 SDK/构建产物。

- [x] 2. 登记编号需求/设计并先落实版本判别
  - Recommended task executor category: deep-high；requirements-analyst→physics-architect→唯一 cpp-implementer，各自只写授权文件，高推理。
  - Closes: GAP-1、GAP-6、GAP-7。依赖：1。范围：新 REQ/DES；manifest、extended/dynamic/road 版本定义、报告/布局和直接测试。
  - References: docs/requirements/TEMPLATE.md；docs/design/DES-023.md；include/vehicle/{extended,extended_csv,road,dynamic_fuel,dynamic_recording}.hpp；src/manifest.cpp:530–553,850–855；src/experiment_report.cpp:118–132；tools/mcp_lab/csv-layouts.json。
  - 行动：为 A–D 的变更建立编号需求及公式/接口设计，冻结端口、适用域、任务与验收映射。首个行为修复提交前先建立集中身份常量和真实旧 manifest 夹具；每个行为修复同步递增受影响版本、校验组合。默认策略为旧算法不保留时明确拒绝旧版本，不自动重标。未改变的 legacy 模型保持兼容。新模型的身份不得先冒用旧 CSV schema。
  - Acceptance criteria: 需求可追到每个任务；旧数据不会被新公式静默复算；错误必须指明模型/版本。DC-link、燃油化学、固定质量、SOC/再生等能力是否具备分别列明。纯文档不得替代这一最低代码接线。
  - QA happy: `TC '^(cli\.manifest_roundtrip|cli\.old_manifest_replay|dynamic_recording\.|report\.)'`。QA failure: 新增并运行 `TC '^identity\.(unsupported_version|mixed_contract|unchanged_legacy)$'`，断言旧/混合身份拒绝、未变 legacy 接受；`git diff --exit-code -- docs/PRD.md docs/ACCEPTANCE_CONDITIONS.md` 应为 0。Evidence: E/task-2/。
  - Commit: 是；`refactor(recording): make model identity changes explicit`，需求/设计分开原子提交但同一交付包含所需代码。

- [x] 3. 修正 CG 外力载荷转移并闭合准静态平衡
  - Recommended task executor category: ultrabrain；physics-architect 给出 DES，cpp-implementer 实现，高推理；同一物理问题整体处理。
  - Closes: GAP-1。依赖：2。范围：src/extended.cpp、src/dynamic_fuel.cpp、相关版本与 tests/extended_tests.cpp、tests/aeromap_integration_tests.cpp、tests/dynamic_fuel_tests.cpp。
  - References: src/extended.cpp:415–449,784–818,854；src/dynamic_fuel.cpp:157–211；tests/grade_tests.cpp:147；docs/ROAD_GRADE_MODEL.md。
  - 行动：平路 CG 无气动力矩时用接地力而非总加速度：Nf=N*b/L−h*Fx_contact/L、Nr=N−Nf；横向转移扣除实际 CG 侧向气动力。当前静载预测后单次重算不构成自洽求解；在阶段状态固定下解标量轴载平衡，先证明该域内根唯一，使用有界求根，最多 80 次，归一化残差 ≤1e-10；不能证明唯一/无正载荷根则失败。保持坡道重力所有权、CG Mx/My/Fz 拒绝策略。重推 DynamicFuel 载荷正性/Lipschitz 界，或给出仍保守的证明。
  - Acceptance criteria: 力/力矩平衡独立计算满足门槛；纯 CG drag/side-force 不产生虚构高度力臂；所有受影响导出更新身份。不要只删一个 aero 项便宣称平衡闭合。
  - QA happy: 新增 `TC '^extended\.(cg_aero_loads|contact_moment_balance)$'`；20 m/s、零驱动/制动/滚阻、初始轮速匹配，CdA=0/0.65 初始轮载相同。QA failure: `TC '^(aeromap_integration\.a10_unsupported|physics\.grade_|dynamic_fuel\.(bound_refinement|late_atomicity|rejection_no_double_fuel)|extended\.load_solver_reject)'`，无根/异常中间量不能发布。Evidence: E/task-3/。
  - Commit: 是；`fix(physics): balance contact loads without CG aero double counting`。

- [x] 4. 移除平路负轴载截断并锁定失效事务
  - Recommended task executor category: deep-low；cpp-implementer，高推理，修复域与状态事务。
  - Closes: GAP-1。依赖：3。范围：src/extended.cpp、版本消费者、tests/extended_tests.cpp、tests/grade_tests.cpp、tests/dynamic_fuel_tests.cpp。
  - References: src/extended.cpp:443–449,1261–1272；tests/extended_tests.cpp:945,1127。
  - 行动：初始化、试算、接受发布前要求所有适用轮/轴载严格 >0；取消分别 max(0,...) 后继续成功。当前模型不支持离地；不引入碰撞/再接触。失败保留最后接受状态、燃油/能量/时间/记录长度并进入 Failed。
  - Acceptance criteria: 正常支持力总和守恒；零/负载明确失败。新反例使用高 CG/短轴距/小前静载的驱动卸载，不能只依赖已被任务 3 修掉的纯气阻反例。
  - QA happy: `TC '^(extended\.load_transfer|physics\.grade_extended)$'`。QA failure: 新增 `TC '^extended\.(nonpositive_axle|zero_contact|load_failure_atomicity)$'`，断言触发的是指定接触域错误且快照/账本完全未变。Evidence: E/task-4/。
  - Commit: 是；`fix(physics): reject unsupported contact loss atomically`。

- [x] 5. 修正端点侧向加速度与施加/采样时刻
  - Recommended task executor category: deep-low；cpp-implementer，高推理。
  - Closes: GAP-1。依赖：2。范围：src/extended.cpp、相关版本、tests/extended_tests.cpp、tests/aeromap_integration_tests.cpp。
  - References: src/lateral.cpp:27–35；src/extended.cpp:1152–1166,1186–1222；docs/LATERAL_MODEL.md。
  - 行动：端点 ay 从同一端点轮胎力与该 RK4 区间实际 appliedY 求和/m；不能用平均 Δvy/h 加端点 vx*r。保持“区间已施加气动力”和“发布时重新采样气动力”两个字段语义，不用后者倒填前者。
  - Acceptance criteria: 瞬态独立力平衡满足数学门；左右对称、CG 侧风、轮载消费一致。平均加速度若保留，另命名，不冒充端点值。
  - QA happy: 新增 `TC '^extended\.(endpoint_ay|endpoint_ay_symmetry|endpoint_ay_refinement)$'`，20 m/s、steer=0.01 rad、初始 vy=r=0，独立手算端点轮胎力。QA failure: `TC '^aeromap_integration\.(applied_vs_sampled|a5_atomicity)$'`，变化的气动采样不能污染已施加输入。Evidence: E/task-5/。
  - Commit: 是；`fix(lateral): publish force-consistent endpoint acceleration`。

- [x] 6. 修正可表示的短终段，保留拒步保护和燃油积分
  - Recommended task executor category: deep-high；cpp-implementer，高推理，数值事件与公共步事务同改。
  - Closes: GAP-1。依赖：2。范围：src/extended.cpp、相关版本、tests/extended_tests.cpp、tests/partial_replay_tests.cpp、tests/dynamic_fuel_tests.cpp。
  - References: src/extended.cpp:67,1003–1007,1056–1058；CMakeLists.txt 的 cli.clipped_terminal_replay；docs/DYNAMIC_FUEL_MODEL.md。
  - 行动：区分原本很短的有限终段与连续拒步后步长耗尽；以可表示时间前进/拒步次数约束实现，不能忽略余量或只修改时间戳。终段实际积分位移、外功和燃油；不能重复提交。
  - Acceptance criteria: step=.001、duration=.001+5e-13 及更短合法 duration 到达精确请求终时；时间严格递增，行数和公共接受步一致。不能前进或拒步耗尽时有界失败。
  - QA happy: 新增 `TC '^(extended\.tiny_terminal|cli\.tiny_terminal_replay|dynamic_fuel\.tiny_terminal)$'`。QA failure: `TC '^(extended\.step_exhaustion|dynamic_fuel\.(stage_quadrature|negative_quadrature|rejection_no_double_fuel|late_atomicity))$'`，比较前后账本。Evidence: E/task-6/。
  - Commit: 是；`fix(solver): integrate representable terminal remainders`。

- [x] 7. 纠正 RMS 提案的采样密度断言
  - Recommended task executor category: writing；physics-architect 写设计、requirements-analyst 写相关修订提案，高推理；不更改冻结 ACC。
  - Closes: GAP-8。依赖：2。范围：docs/design/DES-023.md 与关联 PROPOSED 修订稿；若已有消费该规则的测试，由 cpp-implementer 同步。
  - References: DES-023 C03/M01；docs/requirements/prd-revision-drafts/ACC-REV-003-dual-model-lab-reference-gates.md；docs/evidence/EVD-015.md。
  - 行动：保留既有梯形离散 RMS 方法；将 M01 改为固定网格手算一致、常量残差采样密度不变、线性残差按求积误差收敛。不得暗改成分段精确平方积分；方法修订另走用户审核。
  - Acceptance criteria: d(t)=t、T=Vdrop=1 时，两点 sqrt(1/2)、三点 sqrt(3/8)、连续值 1/sqrt(3) 明确区分；提案仍未冻结。
  - QA happy: `& $python -c 'import math; assert abs(math.sqrt(0.5)**2-0.5)<1e-15; assert abs(math.sqrt(0.375)**2-0.375)<1e-15'`。QA failure: `& $python -c 'import math; assert not math.isclose(math.sqrt(0.5),math.sqrt(0.375),rel_tol=1e-10)'`；再运行 `git diff --exit-code -- docs/ACCEPTANCE_CONDITIONS.md docs/PRD.md`。Evidence: E/task-7/。
  - Commit: 是；`docs(numerics): correct proposed RMS sampling expectations`。

- [x] 8. 建立单一组件/底盘几何与来源合同
  - Recommended task executor category: deep-high；physics-architect→cpp-implementer，高推理。
  - Closes: GAP-2。依赖：3–6。新增范围：include/vehicle/component_vehicle.hpp、src/component_vehicle.cpp、tests/component_vehicle_tests.cpp；配置适配器留在应用层。
  - References: include/vehicle/{extended,lateral,display_geometry,simulation}.hpp；docs/ARCHITECTURE.md；docs/BASELINE_PARAMETERS.md；CMakeLists.txt。
  - 行动：统一 a、b、L=a+b、前后轮距、CG 高度、总/簧上/四簧下质量、惯量、有效半径；静态前载由 b/L 派生。输入同时给冗余字段则检查一致，不能默默挑一个。参数附单位、来源枚举、源 hash、适用域；冻结车型基线不改成假设通用车。已有模型通过显式适配保持其历史身份。
  - Acceptance criteria: 质量不重复计入、坐标一致；core 不依赖 Qt/JSON/Chrono；用户改动 a/b 后所有消费者使用同一轴距/静载。
  - QA happy: 新增 `TC '^component\.(geometry|mass_partition|provenance|immutable_config)$'`。QA failure: `TC '^component\.(inconsistent_geometry|invalid_inertia|missing_parameter|unknown_source)$'`，缺值/NaN/非正惯量/不一致均拒绝。Evidence: E/task-8/。
  - Commit: 是；`feat(core): define versioned component vehicle contracts`。

- [x] 9. 接入四轮 MF52 适配器与低速合同
  - Recommended task executor category: deep-high；cpp-implementer，高推理；先获得对应 DES。
  - Closes: GAP-2。依赖：8。新增范围：include/vehicle/wheel_contact.hpp、src/wheel_contact.cpp、tests/wheel_contact_tests.cpp；复用现有 tire 模块。
  - References: include/vehicle/tire.hpp:54–73；src/tire.cpp；tests/tire_tests.cpp；docs/design/DES-008.md。
  - 行动：FL/FR/RL/RR 接地点速度由车体平移和旋转求得，转向旋转一次，alpha 符号转换一次，力施加一次。新模型低速采用明示 assumed 正则化：v_eps=0.5 m/s，den=max(abs(vx),v_eps)，kappa=(R*omega−vx)/den，alpha=atan2(−vy,den)；超过阈值恢复原前进定义。vx<0 的接地点超出当前模型则拒绝；不擅自宣称 MF52 原始低速测量适用性。不额外套摩擦圆导致重复缩放；用已定义联合滑移公式和参数域。
  - Acceptance criteria: 静止/起步有限且连续，跨阈值无额外符号翻转；模型身份记录正则化；正/负轮胎功符合端口约定。
  - QA happy: 新增 `TC '^wheel_contact\.(four_wheel_frame|combined_slip|standstill|speed_transition)$'` 并跑 `TC '^tire\.'`。QA failure: `TC '^wheel_contact\.(reverse_rejected|nonpositive_load|out_of_domain|missing_coefficients)$'`。Evidence: E/task-9/。
  - Commit: 是；`feat(tires): connect four-wheel combined-slip contact forces`。

- [x] 10. 统一四轮平面动力学与阶段积分
  - Recommended task executor category: deep-high；cpp-implementer，高推理。
  - Closes: GAP-2。依赖：9、5。新增范围：include/vehicle/component_dynamics.hpp、src/component_dynamics.cpp、tests/component_dynamics_tests.cpp；只抽取确需共用的 DP54 内核。
  - References: src/extended.cpp；src/lateral.cpp；tests/lateral_tests.cpp；include/vehicle/manifest.hpp；include/vehicle/dynamic_application.hpp。
  - 行动：同一阶段积分 vx、vy、r、世界 X/Y/yaw、四轮 omega 及能量累计；满足 m*(dvx−r*vy)=ΣFx、m*(dvy+r*vx)=ΣFy、Iz*dr=ΣMz。接地点力矩含 r×F，气动力矩按参考点转移一次。删除新模型中的旧拆分推进；不改变旧线性模型的解析用途。
  - Acceptance criteria: 低滑移回归线性自行车、直行回归纵向；动能包括横向/偏航/轮转，外功含 Fx*vx+Fy*vy+Mz*r；轨迹与角度使用同阶段积分而非末值矩形法。
  - QA happy: 新增 `TC '^component_dynamics\.(straight_oracle|small_slip_limit|yaw_moment|closed_energy|refinement)$'`。QA failure: `TC '^component_dynamics\.(domain_exit|rejected_stage_atomicity|nonfinite_force)$'`。Evidence: E/task-10/。
  - Commit: 是；`feat(dynamics): integrate coupled planar and wheel states`。

- [x] 31. 修正任务 10 设计/自检说明的两处非阻塞文字差异
  - Owner：physics-architect 修正 DES-034 §9.3 的 80 项余项索引；simulation-reviewer 跨家族复核；vehicle-lead 仅在 .omo 记录 CMake 行数勘误，保留原自检与日志。
  - 依赖：10 已交付；实现与冻结门槛不变。REV-066 §5 已核对测试采用有效保守界 `exp(x)*x^80/81!`，原设计的 `x^81/82!` 下标应修正；CMake 实际是 1 行替换加 5 行新增，共 6 行。
  - 验收：独立标准库核算正确尾界和原测试 1e-12 余项条件，DES 与已测测试一致；math/physics 门不放宽，不重写原始运行记录，不为该文字修正重复产品全套测试。
  - 本项在任务 10 收口后执行，不能以文档修改替代任务 29/30 或其他未通过门。

- [x] 11. 冻结悬架/车身力与功的唯一所有权设计
  - Recommended task executor category: writing；physics-architect 写新 DES，高推理；不写代码。
  - Closes: GAP-3。依赖：8。范围：docs/design/ 新编号设计，与任务 12 REQ 交接。
  - References: tools/simulation_data/ride.py:37–82；src/extended.cpp:420–449,854–861；docs/ARCHITECTURE.md；任务 8–10 合同。
  - 行动：明确七个垂向自由度、静平衡预载、簧上/簧下重力、四角弹簧/阻尼/轮胎径向力和几何力臂。任务 12 接入时替换而非叠加旧准静态载荷转移；离线模型 prescribed Mx/My 只用于隔离 oracle。由同一动能/势能和耗散定义推导广义力，给出道路输入功，列出忽略的高阶耦合项与小角度有效域；需要的水平/角运动反作用必须成对纳入，不能用外功掩盖内部能量泄漏。
  - Acceptance criteria: 每个力/矩/功都有唯一生产者和消费点，静平衡方程独立可解，定量域限进入配置/运行检查。未通过能量/力矩推导不得启动 12。
  - QA happy: 唯一实现者将 DES 的独立解析 oracle 落为 tests/component_suspension_tests.cpp，新增并运行 `TC '^suspension\.static_load_oracle$'`，核对四角静载/弹簧预压与总支承。QA failure: 新增 `TC '^suspension\.ownership_oracle$'`，故意双计一次载荷转移，测试必须断言力矩或能量残差超过冻结数学门。此测试不要求任务 12 实现存在，使用独立手算夹具。Evidence: E/task-11/。
  - Commit: 是；`docs(physics): specify suspension force and work ownership`；直接 oracle 测试由实现者单独提交。

- [ ] 12. 实现动力反馈驱动的车身/悬架状态
  - Recommended task executor category: ultrabrain；cpp-implementer，高推理，完整耦合问题单一所有者。
  - Closes: GAP-3。依赖：10、11。新增范围：include/vehicle/component_suspension.hpp、src/component_suspension.cpp、tests/component_suspension_tests.cpp，并扩展 component_dynamics。
  - References: 任务 11 DES；tools/simulation_data/ride.py；tools/simulation_data/tests/test_ride.py；include/vehicle/display_geometry.hpp。
  - 行动：集成 heave、roll、pitch、四簧下位移/速度，轮端真实纵横力激发姿态，接触垂向力反馈轮胎；静平衡初始化，参数冻结。接触卸载、悬架行程/角度越界或能量不闭合明确失败，不用动画限幅维持成功。
  - Acceptance criteria: 改弹簧/阻尼/CG 会改变响应；轮胎与悬架/动力闭环运行。对称静态零姿态、直线加速/制动俯仰反向、左右转向侧倾反向、单轮凸起具有因果延迟；封闭能量/带路面功的账本与步长门通过。
  - QA happy: 新增 `TC '^suspension\.(static_equilibrium|accel_brake|left_right|single_bump|coupled_energy|refinement)$'`。QA failure: `TC '^suspension\.(lift_rejected|travel_limit|angle_domain|double_transfer_guard|atomic_failure)$'`，完整失败原子性。Evidence: E/task-12/。
  - Commit: 是；`feat(dynamics): couple suspension and body attitude to wheel forces`。

- [~] 13. 封存来源、原件可达性和标定/验证分组
  - Gap：首次正式派发 2026-10-22T19:22:37Z，23:23:37Z 四小时界已过；QA 自有副本/脚本清理被 automatic approval `blocked by policy` 拒绝且三路径仍在。内容证据 EVD-019/REV-051 留在 WaveA 未入库；未完成 cleanup gate，不能记 PASS。依赖语义已按矩阵及各任务正文核对，25–28/最终复核的明确状态边保留；REV-064 内容审计自身也有待外部清理副本，未称 FullyDone、未入库。本轮不重新排队这些阻塞项，独立工程任务继续。
  - Recommended task executor category: unspecified-high；reference-researcher 只读交付，twin-validation-pm 写 docs/evidence/；物理/证据高推理。
  - Closes: GAP-4、GAP-5。依赖：2；可提前只读。范围：新 EVD、来源登记草案；提取器变更归 cpp-implementer。
  - References: tools/simulation_data/results/*/{sources,validation}.json；tools/cfd/dataset_registry.json；docs/design/DES-026-sources.md；docs/evidence/EVD-013.md、EVD-015.md、EVD-016.md；car-data/Mean Results/ 只读。
  - 行动：记录 URL/版本/许可/单位/帧/工况/原件哈希/不确定度/用途。按共同原始 run/source 分组冻结 calibration 与 holdout；CSV/DAT 同源表达不独立，已看过的数据不是盲测。A/C 历史工作树可达则校验原件，不移动/删除；跨机器缺包时提供明确下载/提取/校验步骤。
  - Acceptance criteria: 缺轮胎试验、悬架硬点/柔顺性、惯量、ICE 参照、匹配几何风洞等逐项写“缺失”；已有 assumed/estimated 不升级 calibrated。Loughborough 八个 PIV Plane 不当八个地图节点；25% 缩比/固定地面/开冷却边界保留。
  - QA happy: `& $python -m tools.simulation_data verify tools/simulation_data/results/B-tires-ride`，并对实际 A/C 原件分别执行同一 verify 子命令。QA failure: `PY 'tools/simulation_data/tests'`、`PY 'tools/cfd/tests'` 的 hash/tamper/domain 负例；在新复制测试夹具中故意校验失败，不修改原件。Evidence: E/task-13/。
  - Commit: 是；`docs(data): freeze provenance and independent reference gaps`；第三方原件不入 Git。

- [~] 14. 提取 EPA 动力地图并统一端口定义
  - Gap：blocked by 13；独立来源/端口设计预检已保存，不等于提取实现或真实地图准入完成。
  - Recommended task executor category: unspecified-high；reference-researcher 提供来源，cpp-implementer 实现 tools/simulation_data/ 与直接测试，高推理。
  - Closes: GAP-4。依赖：8、13。范围：复用 powertrain.py，新增 ICE 提取路径/测试及小型 assumed 夹具，原件留忽略目录。
  - References: tools/simulation_data/powertrain.py、README.md；src/fuel.cpp；docs/DYNAMIC_FUEL_MODEL.md；下方官方来源。
  - 行动：复用 Generic IPM 150 kW EDU 2023-04-06 包；ICE 首选 EPA 2016 Honda 1.5L L15B7 Tier 2 2019-02-04 包，核验官方源和原始字节后登记，获取失败保持缺失而非临时换身份。仅解析表格/文本，不执行下载 MATLAB/宏。固定转速、扭矩、燃油率/损失与端口单位，怠速、DFCO、负扭矩缺项分别标记。EDU 已含齿轮损失，不能再乘同一传动效率。
  - Acceptance criteria: 节点/插值手算一致，域外拒绝，动力图身份保留为来源支持的等级；无许可证据不再分发原图。源不可达仍可完成 assumed 夹具接口，但真实地图接入状态保持 BLOCKED。
  - QA happy: `PY 'tools/simulation_data/tests'`，新增 ICE 节点/边界/单位 oracle；`& $python -m tools.simulation_data powertrain --source external-cfd/req033-sources/epa-generic-ipm-150kw.zip --output external-cfd/plan-powertrain-new`，输出必须不存在。QA failure: 新增坏单位/不完整 idle/乱序网格/域外/重复齿轮损失断言并运行同一 suite。Evidence: E/task-14/。
  - Commit: 是；`feat(data): import bounded ICE and EDU map contracts`。

- [~] 15. 将 ICE/EDU 地图接入组件驱动与累计端口
  - Gap：blocked by 14（根阻塞 13）。
  - Recommended task executor category: deep-high；cpp-implementer，高推理。
  - Closes: GAP-4。依赖：10、14。范围：component_dynamics、现有 fuel/rwd 接口的显式适配、新 tests/component_powertrain_tests.cpp；不改旧模型身份下的行为。
  - References: src/dynamic_fuel.cpp；include/vehicle/dynamic_fuel.hpp；src/fuel.cpp；tests/rwd_tests.cpp；tests/dynamic_fuel_tests.cpp；任务 14 数据合同。
  - 行动：以实际各驱动轮 T*omega 求源端机械功和相容轴速，记录挡位/传动比/效率的作用边界。ICE 燃油率走实际积分阶段；EDU 消费 DC 输入和已含齿轮的损失，不重复减损。制动与驱动反拖用显式端口，未定义再生时不能显示回收电量。切换挡位按事前事件定义处理，不把 rejected stage 的燃油/DC 能量提交。
  - Acceptance criteria: 理想无损端口功率守恒；地图节点、怠速/DFCO/反拖支持状态准确；同轮端扭矩降低损失只降低 DC 消耗，不凭空提高加速度。缺地图使用显式 assumed 配置，不能隐式降级。
  - QA happy: 新增 `TC '^component_powertrain\.(ice_nodes|edu_ports|gear_power|loss_variant|stage_integrals)$'`。QA failure: `TC '^component_powertrain\.(unsupported_regeneration|map_domain|rejection_atomicity|duplicate_loss)$'`，并跑 `TC '^(rwd\.|dynamic_fuel\.)'`。Evidence: E/task-15/。
  - Commit: 是；`feat(powertrain): couple map power ports to wheel dynamics`。

- [~] 16. 统一轮胎/传动热与机械能账本
  - Gap：blocked by 15（根阻塞 13）。
  - Recommended task executor category: deep-high；cpp-implementer，高推理。
  - Closes: GAP-4。依赖：12、15。范围：新增 include/vehicle/component_energy.hpp、src/component_energy.cpp、tests/component_energy_tests.cpp，组件快照/阶段积分。
  - References: src/extended.cpp 的滑移耗散/热状态；tests/extended_tests.cpp:389,601,643；tools/simulation_data/powertrain.py；任务 11 能量设计。
  - 行动：明确轮胎滑移、阻尼、制动、传动损失与环境换热的唯一归属；使用 Qdot=Clumped*dT/dt，发热与散热符号独立测试。轮胎经验式若支持温度/压力修正必须带假设域；没有数据时不暗加温敏增益。账本区分机械闭合、DC 边界、未闭合燃油化学，不能称全车能量守恒。
  - Acceptance criteria: 封闭机械 10 s 门通过；带风/坡道/路面/热端口的开系统残差有完整项和单位；热容/导热等缺值明确拒绝，冷却不会增温，所有阶段提交一次。
  - QA happy: 新增 `TC '^component_energy\.(mechanical_closed|road_work|wind_power|thermal_cooling|loss_partition)$'`。QA failure: `TC '^component_energy\.(negative_capacity|invalid_heat_flow|double_commit|incomplete_chemistry_label)$'`。Evidence: E/task-16/。
  - Commit: 是；`feat(energy): account for component work losses and heat`。

- [~] 17. 以有限离线计算建立 CFD 质量门和受限地图准入
  - Gap：blocked by 13；此前独立派发的 DES-036 仅设计预检，不能代替本任务实现、运行或准入结论。
  - Recommended task executor category: deep-high；physics-architect 定判据，cpp-implementer 写工具/适配器，build-runner 跑固定命令，高推理设计、低推理执行。
  - Closes: GAP-5。依赖：13、8；车辆施力消费依赖 12。范围：tools/simulation_data/cfd*.py、tools/cfd/、adapters/aero/、相关测试与新 DES/EVD。
  - References: tools/simulation_data/runtime.json、README.md、results/C-aerodynamics/validation.json；docs/evidence/EVD-016.md；adapters/aero/README.md；NASA 官方来源。
  - 行动：先区分 1912/Ubuntu-22.04 的当前生成器与 v2606 的历史 cavity 通路，不混用版本。先固定同一原创几何/工况/边界，分别检查质量、迭代残差与载荷稳定，再三网格。预算为最多 3 批试点，每批 3 网格，每例 1800 s、日志 64 MiB、串行，即最多 9 次/16200 solver-seconds；每批保留失败原件。不得自动扩大网格数量/预算。通过试点不等于完整工况网格已通过；未覆盖工况仍禁止插值准入。
  - 行动：增加完整 wrench 的单位/坐标/参考点转换和质量报告，按已证明适用的工况单元构建版本化地图。保留 Fz/Mx/My，不能删列或归零迁就旧平面消费者。新组件若尚未覆盖 pitch/roll/高度域，查询必须拒绝；不可外推或自动退回 Cd。
  - Acceptance criteria: 工程交付是准入器正确接受合格夹具并拒绝不合格资料，实际 C 若仍不收敛保持 false/BLOCKED，不伪造 PASS。新数值通过也只建立数值证据，独立实测精度另列。
  - QA happy: `PY 'tools/simulation_data/tests'`，新增 grid/iteration/wrench/eligibility 断言；实际命令仍为 `& $python -m tools.simulation_data cfd-prepare --output external-cfd/plan-cfd-new`、`cfd-run --cases external-cfd/plan-cfd-new --case H1.2-V20-B5-h0.15-m1`（后两命令前缀同前；case ID 必须实际由 prepare 生成）。在实现批量试点入口后固定同一命令清单再运行三网格，不将单例 collect 成完整包。
  - QA failure: 新增 `TC '^aeromap_gate\.(unconverged|missing_wrench|wrong_frame|unsupported_attitude|outside_cell|single_application)$'`；截断日志/非有限结果/身份不匹配均禁止准入。Evidence: E/task-17/，含预算用量、失败恢复条件。
  - Commit: 是；`feat(cfd): gate aerodynamic maps on traceable numerical evidence`；大场文件不入 Git。

- [~] 18. 贯通姿态显示和既有烟流的证据标签
  - Gap：blocked by 17；本轮未交付任务 17 的准入器结论，既有“不准入”摘要不能冒充该交接已完成。
  - Recommended task executor category: visual-engineering；cpp-implementer 是唯一代码写入者，高推理；未启用 ux-designer 角色。
  - Closes: GAP-3、GAP-6。依赖：12、17 的准入状态。范围：现有 scene/desktop 渲染适配、tests/smoke_*、tests/scene_geometry_tests.cpp，不重做 10 轮 UI。
  - References: tools/cfd/mean-flow.md；tools/cfd/smoke_viewer.js；tests/smoke_generation_tests.cpp；tests/smoke_geometry_tests.cpp；docs/EXTERIOR_DESIGN_IP.md。
  - 行动：车体姿态和轮心运动来自接受快照，body-to-world quaternion [w,x,y,z] 转换一次；不能让显示反写物理。保留演示烟雾、二维 measured 平均切面、离线 CFD 场三个模式标签及来源/域限制。无准入场时保留演示标识，不生成假瞬态湍流。
  - Acceptance criteria: 同一快照重复显示姿态一致；改变渲染帧率不改变动力结果；烟雾不施力，错误/过期场不会继续显示旧数据为新结果。
  - QA happy: `TC '^(scene\.smoke_|scene\.airflow_)'`；新增 `TC '^scene\.(component_pose|frame_rate_independence|flow_source_badge)$'`。QA failure: 新增 `TC '^scene\.(stale_flow_rejected|invalid_pose|missing_field_label)$'`；真实 Qt 窗口保存姿态/标签截图，不以 offscreen 代替原生渲染。Evidence: E/task-18/。
  - Commit: 是；`feat(view): render accepted component pose with honest flow provenance`。

- [~] 19. 建立可选 Chrono 离线比较桥，不混用编译器 ABI
  - Gap：blocked by 13。
  - Recommended task executor category: unspecified-high；cpp-implementer 写适配、build-runner 执行、twin-validation-pm 解释证据，高推理/低推理按角色。
  - Closes: GAP-5。依赖：8、12、13。范围：adapters/chrono/、独立比较夹具和文档；默认 core 不依赖 Chrono。
  - References: adapters/chrono/README.md、adapters/chrono/CMakeLists.txt、adapters/chrono/vehicle_backend.hpp；docs/design/DES-020.md；docs/ENVIRONMENT.md 的隔离 SDK 身份。
  - 行动：通过独立 MSVC exe + 版本化文件边界比较共同可表达工况；逐项报告无法映射的组件字段。现有 BMW E90/TMeasy 只是 assumed 不同模型，不是本车验证。保留 REF/COM、force_kinematics_time/force_report_time、实际轮角与驾驶请求区别；不把两模型相似当实测精度。
  - Acceptance criteria: SDK-free 合同可在已核实环境重跑；真实 SDK 缺失则明确 NOT-RUN，不能以合成夹具替代。仅同参数/同边界的可比量作差，其余显示 not comparable。
  - QA happy: 在 docs/ENVIRONMENT.md 已核实 vcvars64 与固定 SDK 上按 adapters/chrono/README.md 构建，`& $ctest --test-dir build-chrono-contract --no-tests=error --output-on-failure`；实际目录在任务 1 回执绑定。QA failure: SDK-free 新增身份/时间错位/组件不可映射用例；真实 SDK 不可用也必须执行 `Test-Path` 并记录路径缺失，不能输出真实轨迹。Evidence: E/task-19/。
  - Commit: 是；`feat(adapter): compare component runs through isolated Chrono contracts`；可选实际运行仍可标 BLOCKED。

- [~] 20. 建立组件会话、记录 schema 和公共应用入口
  - Gap：blocked by 15、16、17（根阻塞 13）。
  - Recommended task executor category: deep-high；cpp-implementer，高推理。
  - Closes: GAP-6。依赖：6、12、15–17。新增范围：include/vehicle/component_session.hpp、src/component_session.cpp、include/vehicle/component_recording.hpp、src/component_recording.cpp、tests/component_session_tests.cpp、tests/component_recording_tests.cpp。
  - References: include/vehicle/dynamic_recording.hpp；src/dynamic_recording.cpp；src/desktop.cpp:77,294–301；tests/dynamic_session_tests.cpp；vehicle_common IO/hash 接口。
  - 行动：新增显式 component 模型/CSV/manifest 版本，不挪用 dynamic3；冻结组件、源包、积分器、正则化、状态域、能力标识。应用层唯一持有可变 solver；UI/CLI 只调用同一 session。科学记录完整写入/背压或失败，显示可丢旧帧。公共步成功后一次提交 journal，reset 必须确认并新 runId。
  - Acceptance criteria: 记录含所有声明可复算输入和接受状态，旧文件版本检查仍由任务 2 保证；写入失败不能报告成功，目标独占不覆盖用户文件。
  - QA happy: 新增 `TC '^(component_session\.(lifecycle|frozen_config|reset)|component_recording\.(schema|roundtrip|recompute))$'`。QA failure: `TC '^(component_session\.(capacity|late_failure)|component_recording\.(tamper|write_failure|existing_target|unknown_version))$'`。Evidence: E/task-20/。
  - Commit: 是；`feat(application): add component sessions and typed recordings`。

- [~] 21. 增加 CLI 配置、回放与可比较报告
  - Gap：blocked by 20（根阻塞 13）。
  - Recommended task executor category: unspecified-high；cpp-implementer，高推理。
  - Closes: GAP-6。依赖：20。范围：src/headless.cpp、src/experiment_report.cpp、组件配置适配器/测试、tools/mcp_lab/csv-layouts.json。
  - References: src/headless.cpp:158–201；tests/dynamic_cli_test.cmake；tests/experiment_report_tests.cpp；docs/requirements/REQ-022.md、REQ-023.md。
  - 行动：提供 `--model component --component-config <file> --output <new.csv>`，严格参数/未知字段/来源/单位检查。`--replay <manifest>` 复算，不只是播放 CSV。报告支持组件模型，跨模型/不同端口/不同配置基准拒绝强行配对；动态 manifest3 仍不支持的地方必须准确显示，不趁机静默兼容。
  - Acceptance criteria: CLI 从零可跑通合法 assumed 示例、导出、复算、比较；报告同时显示动力和姿态、不利指标、科学状态；非法输入不生成成功结果。
  - QA happy: 新增 `TC '^component_cli\.(run|unicode|replay|paired_report)$'`，由 CMake 脚本实际启动 vehicle_cli。QA failure: `TC '^component_cli\.(unknown_option|invalid_config|incompatible_report|failed_output|tampered_replay)$'`；继续跑 `TC '^(report\.|paired\.cli|dynamic_cli\.)'`。Evidence: E/task-21/。
  - Commit: 是；`feat(cli): run replay and report component experiments`。

- [~] 22. 在现有 Qt 工作台开放有边界的组件编辑
  - Gap：blocked by 18、20（根阻塞 13）。
  - Recommended task executor category: visual-engineering；cpp-implementer，高推理，沿用 Qt 布局/设计规范。
  - Closes: GAP-3、GAP-6。依赖：18、20。范围：现有 desktop/workbench、组件配置编辑与直接 Qt 测试；不启用未授权新设计角色。
  - References: src/desktop.cpp:2704,2725,2883；tests/desktop_workbench_tests.cpp；tests/desktop_workbench_test.cmake；docs/requirements/REQ-034.md。
  - 行动：增加轮胎、悬架、CG/质量/惯量、传动/动力图选择与来源/能力卡；运行中的配置冻结，编辑成为下一次实验草稿，reset 后确认才切换。未知/缺失参数显示缺失，不用滑块默认值伪装来源。显示四轮力/滑移、heave/roll/pitch、能量端口和域警告，原有键盘/DPI/导出交互保持。
  - Acceptance criteria: 同一配置 Qt 与 CLI 接受序列可比较；实际按键改变下一次实验结果且 UI 有状态反馈；未更改 frozen 参数与实际模型一致。模型不支持的模式不能点击后暗退回 legacy。
  - QA happy: 新增 `TC '^desktop\.component_(edit|run|reset|export|cli_parity)$'`，并运行 `TC '^desktop\.(workbench|workbench_native|ui_layout.*)$'`；保存真实 Windows 窗口操作前后截图。QA failure: 新增 `TC '^desktop\.component_(missing_data|domain_failure|frozen_edit|late_reset)$'`；确认失败状态和旧 run 身份不会混合。Evidence: E/task-22/。
  - Commit: 是；`feat(ui): expose reproducible component tuning experiments`。

- [~] 23. 建立动力/姿态调参场景与敏感性比较
  - Gap：blocked by 16、21、22（根阻塞 13）。
  - Recommended task executor category: unspecified-high；physics-architect 冻结指标，cpp-implementer 写场景工具，twin-validation-pm 解释结果，高推理。
  - Closes: GAP-4、GAP-6。依赖：7、16、21、22。新增范围：tools/component_scenarios/、tests/component_scenarios_tests.cpp 或标准库工具测试；小型 assumed 配置，不提交第三方原图。
  - References: tools/simulation_data/ride.py、tools/simulation_data/powertrain.py；src/paired_experiment.cpp；docs/requirements/REQ-022.md；任务 7、12、15–16。
  - 行动：固定六类场景：直线起步、恒速/给定驱动力、制动至停、小转角恒定输入、单轮有界凸起、明确气动输入。每组仅改一个组件量：胎参数、弹簧/阻尼、CG、传动比、损失、气阻。事前固定末速/耗能、轮载/滑移、姿态峰值/稳定时间与凸起加速度；同时报告 trade-off，不以“更硬=更好”替代指标。
  - Acceptance criteria: 零改动相同、正负/量级响应符合解析因果，步长细化门通过；结果标注 synthetic/assumed 事实但 provenance 枚举仍只用允许的五类。不把共同生成模型当独立验证。
  - QA happy: 新增 `TC '^component_scenarios\.(baseline_equal|one_factor|power_attitude|refinement|tradeoff_report)$'`，CLI 真实生成新输出并复算。QA failure: `TC '^component_scenarios\.(mixed_inputs|domain_exit|holdout_leak|false_improvement)$'`，故意混改共同输入/把标定数据放验证组必须拒绝。Evidence: E/task-23/。
  - Commit: 是；`feat(experiments): compare component effects with frozen metrics`。

- [~] 24. 检查长运行、资源所有权与输入边界
  - Gap：blocked by 20–23（根阻塞 13）。
  - Recommended task executor category: deep-low；cpp-implementer 修复、build-runner 测量，高推理/低推理按角色。
  - Closes: GAP-6、GAP-7。依赖：20–23。范围：此次新增 core/application/adapter 路径与直接测试；复用 vehicle_common，不做无关全库重构。
  - References: include/vehicle/common/；src/common/；tests/common_tests.cpp；tests/engineering_hardening_tests.cpp；src/desktop.cpp 的 worker 生命周期。
  - 行动：审查 RAII、线程所有权、取消/reset/析构、异常与 IO 原子性、输入计数/字节上限；600 s/1 ms 测实时比、记录内存/缓冲增长、重复启动停止资源是否回收。使用已登记工具，不把未装 sanitizer/LSP/valgrind 当必需门或宣称跑过。
  - Acceptance criteria: 无未归属对象/重复释放/越界/静默丢科学样本；失败和中止释放 task-owned 资源且不清理外部目录。内存上界由实际缓冲合同给定，不随接受步无限缓存。
  - QA happy: 新增 `TC '^component_runtime\.(long_run|repeated_lifecycle|bounded_buffers)$'`；测量 600 s 仿真真实墙钟及峰值工作集。QA failure: `TC '^component_runtime\.(cancel_write|reset_race|allocation_failure|oversized_input|foreign_output)$'` 并跑 `TC '^(common\.|hardening\.)'`。Evidence: E/task-24/。
  - Commit: 是；`fix(runtime): bound component experiment resources and failure paths`。

- [x] 29. 修复既有 Qt smoke lifecycle 渲染不稳定（集成门前补缺）
  - 依赖：任务 3 独立复核已明确非物理回归；必须在任务 25 前完成。角色：唯一 cpp-implementer；范围：src/vehicle_scene.cpp 对应测试入口、tests/smoke_qt* 及直接注册，不放宽已有断言或时间/性能门槛。
  - 证据：task3 acceptance-full 222/223，scene.smoke_qt_lifecycle native exit4，lifecycle snapshot controls failed；REV-052 指向 legacy 手动快照路径，与 task3 物理无关。
  - 验收：先保存可重复或负载敏感反例，定位真实 GUI/事件/资源所有权；有效修复后原生测试和对应并行全量环境通过，保留首次失败。独立复核，不以单独重试通过替代修复。
  - QA：精确运行 ctest --test-dir B --no-tests=error --output-on-failure -R '^scene\.smoke_qt_lifecycle$'；按实际失败环境复现并验证，截图/控制诊断绑定候选。清理自有 Qt 进程/映射。无法复现则保存限度与停止规则，不伪造 PASS。

- [x] 32. 清理 EVD-028 已终审证据卡的历史预检措辞
  - Owner：twin-validation-pm，仅 docs/evidence/EVD-028.md；依赖29已确认交付，不重开29。
  - 范围：最终工程允许保存的结论已有效，保留原预检时间/旧 SHA 为历史；把当前仍标“进行中/PRELIMINARY/WORKING”的标题与家族记录改为终审状态，明确 tests/tunnel_qt_test.cmake 未修改，当前交付112e350及冻结源/二进制分别绑定。
  - 验收：根会话核对实际 REV-069/DoneClaim/交付 SHA，diff仅文案，不更改证据数值、门、原始日志或最终科学未验证结论。纯文档措辞跳过代码实现、构建和产品重测，提交说明记录原因。

- [x] 30. 清理基线格式违规使固定 LLVM 格式门通过（集成门前补缺）
  - 依赖：唯一代码写入者空闲；必须在任务 25 前完成。角色：cpp-implementer；范围仅 src/desktop.cpp 和 src/desktop_workbench.hpp 的 43 处既有格式违规，纯格式不改行为。
  - 证据：task1/task2/task3 format-check 原始 exit1，desktop.cpp40 + desktop_workbench.hpp3。
  - 验收：参考 LLVM23.1.3 format-check 实际 exit0；差异只涉及格式，未放宽门或禁用检查。使用已有直接 Qt 回归证实无行为变化，不新增镜像测试。
  - QA：W:/tools/.venv/Scripts/cmake.exe --build B --target format-check；原生工作台直接回归；git diff --check，独立复核后原子交付。

- [ ] 25. 构建机全门验证与现有 CI 观察
  - Recommended task executor category: unspecified-low；build-runner 只执行和记录，低推理；失败交回唯一实现者。
  - Closes: GAP-7。依赖：1–24 的工程状态明确。范围：构建目录/测量输出，无工程代码写入。
  - References: docs/ENVIRONMENT.md；tools/build.ps1；CMakeLists.txt；.github/workflows/windows-build.yml；本计划验证矩阵。
  - 行动：在精确候选上重建桌面与无 Qt 核心，执行所有 CTest、相关 Python 全集和固定 LLVM format-check；按原生 Qt 表面检查。现有 CI 仅查看本 SHA 的实际 run，不把旧结果迁移；当前 workflow 的工具固定/格式门不足单列，任何 workflow 写入须先明确 AGENTS 未列范围的负责角色，本计划不擅自改其权限。
  - Acceptance criteria: 全部工程门新日志可追；失败即 FAIL，工具/平台不可达即 NOT-RUN；不写“测试注册即通过”。可选 Chrono/CFD 的阻塞单列，不隐去其缺失。
  - QA happy: `powershell -NoProfile -File tools/build.ps1`；`& $cmake --build --preset windows-mingw-debug --target format-check`；`PY 'tools/simulation_data/tests'`；`PY 'tools/cfd/tests'`；Linux 参考环境执行 `cmake -S . -B build-linux -G Ninja -DVEHICLE_DESKTOP=OFF`、`cmake --build build-linux`、`ctest --test-dir build-linux --output-on-failure --no-tests=error`。QA failure: 校验日志 SHA/工具版本/实际测试总数，缺日志或不匹配候选时拒绝沿用 PASS；所有发现回填对应任务并重跑受影响门。Evidence: E/task-25/。
  - Commit: 无代码；证据由 26 落盘。

- [ ] 26. 跨家族代码复核与独立证据卡
  - Recommended task executor category: deep-high；simulation-reviewer 与 twin-validation-pm 分别把关，高推理；不能由实现/设计同家族关闭。
  - Closes: GAP-5、GAP-7。依赖：25。范围：新 docs/reviews/REV-xxx.md、新 docs/evidence/EVD-xxx.md/状态草案；不修代码、不直接改 ACC 状态。
  - References: AGENTS.md §4–5；docs/MODEL_ROUTING.md；docs/AGENT_AUTOREVIEW.md；docs/evidence/TEMPLATE.md；本候选实际 diff/status。
  - 行动：给 reviewer 完整 `git diff <base>...HEAD`、`git status --short`（含未跟踪）及原始日志。把关 1 检查公式/实现/测试/资源；把关 2 检查参数身份、数据独立性、可宣称范围。记录实际模型家族和能力回执；当前账户 DeepSeek 不可用则移交可用环境，GPT fallback 只能辅助，不能关闭独立门。
  - Acceptance criteria: 所有 finding 有处置和对应重测；科学状态由证据草案支持，缺实测/未独立复核保持显式。最终 gate 无法执行时任务标 BLOCKED，工程产物可按 27 保存但不得称 independently complete。
  - QA happy: 复核者逐项读取本候选产物并复跑任务 25 中相关 TC/CLI；记录 diff/status SHA256 和判定。QA failure: 对“旧 SHA 日志”“同源标定/验证”“相同模型家族”“无原件精度结论”四个审查夹具给出明确拒绝，附实际核验命令/证据；不能只填模板。Evidence: E/task-26/ + REV/EVD。
  - Commit: 是；`docs(evidence): record component dynamics review and validation limits`。

- [ ] 27. 原子增量交付 main 并验证远端身份
  - Recommended task executor category: git；vehicle-lead 协调，唯一提交者；加载 git-master，低推理执行。
  - Closes: GAP-7。依赖：每个增量直接 QA；最终候选另依赖 25、26 的明确结论。范围：已验收任务文件，不包含原件/SDK/构建目录/用户数据。
  - References: 本文 Commit strategy；AGENTS.md；任务 1 dirty-worktree 清单。
  - 行动：本项是每个可交付任务完成时反复应用的交付规程，不是等到第 27 项才首次推送。逐路径暂存，审 `git diff --cached --check`、`git diff --cached --stat`、`git status --short`；原子提交后 fetch。main 已前进就基于新 main 集成并重跑影响门，禁用 force。分支保护拒绝时保留提交和证据并报告，不改变保护规则或自建未授权 PR。
  - Acceptance criteria: `git push origin HEAD:main` 成功；`git ls-remote origin refs/heads/main` 与已推送候选一致。若远端随后又前进，取回确认候选是其祖先，不误报丢失。提交描述明确未独立复核/数据未准入，不把科学阻塞标完成。
  - QA happy: 执行上述 git 命令并留提交/远端回执。QA failure: 提交前运行 `git diff --name-only <base>...HEAD` 与允许路径清单比较，发现用户数据/无关改动拒绝暂存；非快进拒绝不强推。Evidence: E/task-27/。
  - Commit: 是；各任务指定消息；最终文档收口 `docs(handoff): record component dynamics delivery status`。

- [ ] 28. 复盘剩余问题并形成后续 agent 队列
  - Recommended task executor category: writing；vehicle-lead 协调，需求/设计/证据由各自角色写，高推理判定。
  - Closes: GAP-7，并证明 IS-6。依赖：27。范围：docs/NEXT_STEPS.md、对应新 REQ/DES/EVD；策略与状态文件只能在原权限范围更新。
  - References: docs/NEXT_STEPS.md、docs/STRATEGY.md、docs/PRD.md、docs/ACCEPTANCE_CONDITIONS.md；全部任务实际证据。
  - 行动：按“错误影响→可复现实验缺口→数据/能力提升”排序。未满足本计划 IS 的代码缺陷追加连续任务编号、角色、反例和 QA 后继续执行；每个新增增量同样推 main。数据/外部工具/不同家族不可用列缺失原件、最小恢复条件和负责人，不重复无变化的失败。明确后续真实胎/悬架数据、SOC/再生、燃油质量变化、化学闭合、独立风洞/实车验证的优先级，不伪装本轮完成。
  - Acceptance criteria: 每个缺口有工程/科学两个状态、下一动作和停止条件；新发现的问题不藏在“优化完成”措辞中。原目标之外的新增能力只提出需求，不自动扩张本轮授权。
  - QA happy: vehicle-lead 将 `git log --oneline <base>..HEAD`、任务/REQ/REV/EVD 与 success 表逐项核对，保存一致性表。QA failure: 删除任一任务证据引用的审查夹具必须被 F1/F4 判为未完成；外部阻塞不得被勾成 PASS。Evidence: E/task-28/。
  - Commit: 是；`docs(roadmap): prioritize evidence-backed residual gaps`。

## Final verification wave

在所有可执行任务收口后并行只读复核；代码修复仍回唯一实现者。四项必须明确 APPROVE / CHANGES / BLOCKED，不能把未执行写批准。最终面向用户的范围/科学声明由用户审核；既有逐任务推送授权不因此变成每次重复询问。审查短板追加编号任务并回到相关验证。

- [ ] F1. Plan compliance audit
  - Owner: 非实现者的 requirements-analyst。核对本计划 28 行及新增行、REQ/DES、diff、实际日志和禁止项；运行 `git diff <base>...HEAD --stat`、`git status --short`，确认冻结门槛和用户数据未被更改。成功场景逐行有证据；负例缺日志/假 PASS 必须判 CHANGES。Evidence: E/F1/compliance.md。
- [ ] F2. Code quality review
  - Owner: 不同模型家族 simulation-reviewer。复查力/力矩/功率所有权、DynamicFuel 界、积分事件、输入/资源/记录原子性；核对真实 diff 后复跑相关 TC，不仅 grep。成功场景独立 oracle 一致；负例双计力/错时刻/静默版本替换应被测试捕获。Evidence: E/F2/review.md、新 REV。
- [ ] F3. Real manual QA
  - Owner: build-runner，低推理。真实 CLI 配置→运行→导出→复算→报告、原生 Qt 编辑→reset→运行→导出和失败诊断；运行任务 21/22/25 命令，截图绑定 candidate SHA/运行配置。成功和缺数据/域外/输出失败场景全部覆盖；offscreen、mock 或旧截图不能代替真实窗口。Evidence: E/F3/。
- [ ] F4. Ideal-state fidelity
  - Owner: twin-validation-pm，与设计/实现不同家族。按下面 IS 表一一核验动力和姿态确由组件状态产生、所有来源/科学限制可见、main 保存真实成果。核验反例“合成数据=实测”“两模型一致=验证”“同源 holdout”均被拒绝；缺独立资料明确 BLOCKED。Evidence: E/F4/fidelity.md、新 EVD/状态草案。

## Commit strategy

本次仅提交本计划及计划审查记录；不实施上述任务。执行期每项可交付增量在直接测试通过后保存并推 main；不会为了“每任务推送”把已知破坏构建/行为的半成品塞入 main。研究/设计/源数据不具备科学准入时可提交有明确限制的工具和文档，不能更新为科学通过。

- 文档、需求、设计、实现、证据按单一文件归属交接；原子提交保持可审阅，每次写清跳过的环节及原因。新增 REQ/DES 必须先落盘，独立 REV/EVD 不由实现者代签。
- 当前存在 ignored `.omo/`；本计划用精确路径 `git add -f .omo/plans/component-dynamics-main-20261023.md`。不得 force-add 整个 `.omo/`。后续日志/原始资料不用这种方式入库。
- 新工作树保持任务隔离；集成前 fetch origin main，不重写他人历史。若 main 前进影响公式/身份/共享文件，重新检查相关条目和直接测试；当前 SHA 验证不等于新 SHA 验证。
- 科学独立门不可用时可交付明确“未经独立复核”的工程增量；不能宣称已最终独立完成。最终证据由具备不同模型家族的环境补齐。
- 未完成/失败的大结果保留在 task-owned 输出目录并列恢复说明，不覆盖上一有效包。任何恢复性操作先验证精确目标，不删除用户 `car-data/Mean Results/`。

### 计划生成与复核状态

发现阶段三条只读线分别审了核心公式、集成表面、数据证据；主代理核对关键源码和官方来源。Metis 预审提出的五项缺口已体现在任务 2、9、11、15–17、26、28。随后 `/root/plan_gap_metis` 读取成稿并复核关键源码/命令，返回 **APPROVE WITH NOTES**：五项缺口闭合，未发现依赖环、现有命令不可执行或写入角色冲突。该结论仅为计划可执行性复核，不满足下面的高精度双审或跨家族科学门。

主代理结构检查通过：8 个模板章节顺序正确；28 项任务与 4 项最终复核均为列首任务行；28 节点依赖图无环；每项都有执行类别、引用、验收、正/负 QA、证据和提交规则；79 个展开后的既有引用路径存在。新增文件/测试均标为待实现合同，不算已存在或已通过。

ULW 高精度双审的安全读取预检在本机原生 Windows/Python 3.12.6 返回 `dir_fd_open=False`、`O_NOFOLLOW=False`、`O_DIRECTORY=False`。技能要求不能用路径检查替代逐层 descriptor/no-follow 读取，因此双审在启动前记为 **INCONCLUSIVE / 未完成**，未伪造 Momus 或独立 CLI 批准回执。本计划仍按用户“只制定计划并提交 main”的要求交付；后续环境可补齐计划双审，再进入执行。该限制不改变仓库本来的两道跨家族代码/证据门。

### 官方参考与使用边界

- [EPA eMotor ALPHA 地图](https://www.epa.gov/vehicle-and-fuel-emissions-testing/combining-data-complete-emotor-alpha-maps)：完整地图包含推导/估计，EDU 包括 inverter、motor、drive gearing；避免重复算齿轮损失。
- [EPA engine ALPHA 地图](https://www.epa.gov/vehicle-and-fuel-emissions-testing/combining-data-complete-engine-alpha-maps)：提供表格及构造说明，覆盖 idle/motoring/WOT/redline；源数据不是本项目车辆标定。
- [NASA 网格收敛方法](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)：用于区分离散/迭代误差与物理验证；不采用其示例门槛替换本仓库 2% 门。
- Chrono 模型语义以项目固定 10.0.0 源码和 adapters/chrono/ 契约为准，不能用在线最新文档替换已固定 SDK 身份。

## Success criteria

本次计划交付完成不等于下列开发任务完成。执行者逐项举证；数据/后端/科学门的阻塞保留，不以工程实现抵消。主用户能调组件并看到有来源、有域限制的动力/姿态变化，是工程完成的核心体验。

| IS | Delivering todo(s) | Proving QA scenario | Evidence |
| --- | --- | --- | --- |
| IS-1 | 8–12、15、22–23 | component.geometry、suspension.accel_brake、component_scenarios.one_factor、desktop.component_run | E/task-8,12,22,23/；F4 |
| IS-2 | 3–6、9–12、16–17、24 | contact_moment_balance、endpoint_ay、tiny_terminal、coupled_energy、double_transfer_guard、aeromap_gate.single_application | E/task-3–6,12,16,17,24/；F2 |
| IS-3 | 2、18、20–22 | identity.mixed_contract、component_recording.recompute、component_cli.replay、desktop.component_cli_parity | E/task-2,18,20–22/；F3 |
| IS-4 | 7、13–17、19、26 | 来源/holdout 分组复核、false_improvement、unconverged、incomplete_chemistry_label；缺证据必须显示缺失 | E/task-7,13–17,19,26/；REV/EVD；F4 |
| IS-5 | 1、24–27 | 精确工具/候选的全门、记录原子失败、git push/ls-remote 身份及无用户数据暂存 | E/task-1,24–27/；F1 |
| IS-6 | 28 | 任务→证据→缺口→恢复条件完整映射；外部阻塞不重复空跑、不标通过 | E/task-28/；docs/NEXT_STEPS.md；F1/F4 |

最终报告分三段：已推送工程能力与 commit；实测过的门与 NOT-RUN/FAIL；科学状态和剩余数据/工具/独立复核缺口。不得报告一个合并百分比掩盖上述差别。
