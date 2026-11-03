> 历史本机记录：下文“不包含/未推送”等状态仅适用于原编制时点。当前GitHub交付以README.md、bundle-manifest.json及实际分支为准。

# GitHub Copilot 执行交接：Three.js 完整迁移 Qt

**进展快照：2026-11-03（Asia/Shanghai）。项目目前暂停；本次只制作交接资料，没有恢复工程执行。**

用户将下方启动提示词交给 Copilot 并明确启动后，Copilot 接任本阶段协调者，按已经批准的范围推进。制作或阅读本文本身不启动任务。Codex 原会话保持暂停，避免两个协调者同时写文件。

入口：
- [额度不足/意外中断交还指引](QUOTA-HANDOFF.md)
- [可复制的交还模板](RETURN-HANDOFF.template.md)
- [机器可读状态快照](task-state.snapshot.json)
- [原始正式计划的逐字副本](approved-plan.snapshot.md)
- [交接核对说明](VERIFICATION.md)

## 1. 目标与当前完成度

目标：Three.js 通过同一原生 C++ 物理内核完整承接 Qt 已有能力；车身/装配/网格同源，A/B 默认只换颜色；持久实验、解释、数据导出、受控 CFD 以及 HTTP/MCP 接口可追溯。漂亮画面、模型意见和 fixture 不能代替真实计算或科学验收。

正式计划：three-qt-complete-physics-platform-20261031。批准件 SHA256：

~~~text
2803bdf12e816cc175adef41f41030ddd963a5cb6abffcb3dcf90ef87b776b20
~~~

**36 项实施任务中确认完成 12 项：1–7、9–13；尚未整体验收 24 项：8、14–36。F1–F4 全部待完成。** “未完成”包含已写代码、局部通过或因前置条件关闭的任务，不表示这些任务都从零开始。carried_completed 是继承证据，最终仍须结合当前候选做适用回归。

| 已有结果 | 实际证据范围 | 不能据此宣称 |
|---|---|---|
| 原生修复：8 条构建/验证命令通过 | 负零策略按 legacy/extended 与 dynamic 分离；对应候选与原始输出已绑定 | 全项目已回归或物理已校准 |
| 11 项真实 HTTP 场景通过 | legacy_flat 先通过，另10项产生372条HTTP响应；运行证据独立复核 CONFIRMED | Task15浏览器/UI通过 |
| UI 3 个验收适配文件已应用 | 90项纯逻辑/组件检查通过，源码复核 SOURCE_APPROVE / CLEAR | 真正的UI生命周期、下载和视觉验收已发生 |
| 格赖斯原则已落盘 | 全模型适用，Astra仅可豁免该沟通段；路由不变 | 科学、权限或验收要求被豁免 |

最近暂停时间：**2026-11-03 20:05:04 +08:00**（原件 2026-11-03T12:05:04.610Z）。最近两名执行/复核代理已交接并关闭；HTTP自有资源有清理回执，UI负责人报告未启动运行时且无自有活跃资源。历史 CFD guest 仍为 UNKNOWN，没有据此报告“整机所有资源已清理”。

## 2. 在哪里接手

推荐在**同一 Windows 机器、同一现有 checkout**启动 Copilot：

| 用途 | 路径 / 身份 |
|---|---|
| 主工作目录 ROOT | C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench |
| 分支 / 本次只读核实 HEAD | feat/three-workbench-20261030 / 0b3cab9964d7afb35cd43d32b2f2fa466ce40136 |
| 装配任务工作树 CHECKER | C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-renderer |
| 受保护原生对照 NATIVE | C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-reference |
| CORE（相对 ROOT） | .omo/ulw-execute/three-qt-complete-physics-platform-20261031/checkpoints/core-20261102T065702Z |
| 当前检查点（相对 ROOT） | .omo/ulw-execute/three-qt-complete-physics-platform-20261031/checkpoints/current-candidate-task15-acceptance-20261103T091437Z |
| E（相对 ROOT） | .omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z |

不要沿用旧 ambient cwd 的 cfd-a 路径。R: → D:/数字汽车/tools、V: → D:/数字汽车 为借用映射，不能删除或重绑。不要让默认 build.ps1 的路径假设破坏映射。

**当前工作区有大量未提交与未跟踪源码；.omo 计划/证据被 Git 忽略。只拉取 GitHub 上的分支或 HEAD 无法得到本次完整成果。** 本交接目录只带原始计划和状态摘要，不包含源码差异、原生二进制或全部原始证据。本次没有 commit/push/merge。

如果改用另一台机器或仅能读 GitHub 的执行环境，先按 [异机转交指引](QUOTA-HANDOFF.md#5-git-和异机转交) 准备受控源码和证据包；缺原件时标“证据不可用”。不得直接重写路径字符串、继承 PASS 或使用本机已消耗的运行租约。

## 3. 最小阅读顺序与规则

1. [AGENTS.md](../../../AGENTS.md)，尤其 §1.1 简单实现与必要保护、§1.2 格赖斯原则。
2. [项目契约](../../../.github/copilot-instructions.md)、[模型路由](../../../docs/MODEL_ROUTING.md)、[环境清单](../../../docs/ENVIRONMENT.md)。
3. 本文、task-state.snapshot.json、CORE/RESUME.md、CURRENT_PROGRESS.json、当前检查点 state.json。
4. E/ui/PAUSE_HANDOFF.json、FINAL_APPLICATION_AND_EXECUTION_REQUEST.json，以及下面列出的真实结果。
5. 原始批准计划中当前任务的完整条目；后续任务再按需读取相应设计/验收文件，避免把全部历史日志灌入上下文。

模型沿用最新仓库规则：需求/设计/实现 GPT-6.1 Sol high；复核/证据 DeepSeek V4 Flash high；只读定位/已给定构建命令 Flash low；Astra high 仅限生产链难题。每次委派显式传兼容 effort，并核实实际返回身份。DeepSeek沿用已有六条任务范围、复查条件和停止条件提示词；不重复推导已有结论，不因假想风险反复复查。

GLM、DeepSeek V4 Pro 停用；第三审计模型 disabled/reserved。两个最终把关均为 DeepSeek，必须写明“两关同族”，不能夸大为三家族独立科学验收。若 Copilot 当前入口不能提供所需模型/effort，保存实际拒绝并交还，不自动切模型、服务或把协调者变成自己的独立审计者。本文未验证 Copilot 当前账号/模型可用性。

可参考仓库已有启动形式；在 ROOT 中执行前先核实本机 CLI 参数与实际模型。此命令不是本轮已执行证据：

~~~powershell
rtk copilot --agent vehicle-lead --model gpt-6.1-sol --reasoning-effort high
~~~

Copilot 使用仓库 .github/agents 原生 profiles；不要求加载旧 OMO 插件或恢复失效代理 ID。.omo 是历史计划、状态和证据目录，继续使用可读工件；无需启动旧续跑 hook。

所有 shell 命令带 rtk，并明确工作目录。PowerShell 读取文件用 rtk read；搜索优先 rtk rg。避免经 Windows RTK shim 使用包含竖线的单个正则，改为多个 -e；RTK输出只有确实不可用才用 rtk bypass。沿用现有固定工具，不私自安装/升级依赖。

## 4. 第一批任务：完成 Task15 的真实 UI 验收

**接手后优先完成一个可验收的小增量：核对现有候选 → 新的有限执行检查点/租约 → 一次 happy → 核查结果和清理 → 单独的 failure → 独立证据复核。**

### A. 就绪核对（不重复建设已有成果）

- 只读核对分支/HEAD、tracked/staged/untracked 差异、关键源码和工具哈希、最新暂停状态。关键源码 SHA 在 task-state.snapshot.json；这3个适配文件已应用，不要再次套补丁。
- 读取 E/ui/final-execution 下的执行 context、source-gate、源码清单、EXECUTION_PACKET.first-happy.json、COMPLETE_GRANT_PROPOSAL.json、CORE_LEASE_PROPOSAL.json。应用回执是 E/ui/APPLICATION_RECEIPT.json。
- 原 proposal 的 packet SHA 为 9dd29eb3818809384b2c31c4eeb68b0abb22f38d5c8aac072fa8fc5f70c7db53；它只绑定旧提案。复制/修改后的新包须重新计算身份，不能沿用该哈希。
- 原 context 的 executionAllowed=false、parentGrant/parentLease=null；这是真实未运行状态。**不得直接把 false 改 true、把 proposal 改名为 grant 来绕过核对。**
- 原检查点时间窗为 2026-11-03 17:14:37–21:14:37 +08:00。恢复时核实是否过期。保留旧记录，在用户启动授权范围内由接任协调者重新登记有限范围、时间、预算、计数、输入和所有者，再形成匹配的新 context/packet/grant/lease。不得覆写旧截止时间或把新检查点用于重试已触发停止的同一问题。
- 当前允许范围内的例行核对和新有限批次登记由接任协调者完成，无需为已授权同一范围重复问用户；涉及未授予的环境/管理员/CFD目标权限才保留阻塞。
- 本次新增交接文件可能进入全仓 candidate inventory；核对清单实际覆盖范围，按当前字节更新候选清单和绑定。不要拿旧1788文件清单覆盖当前文件，也不要因此把未变的90项检查虚构成重跑。对实际受影响范围安排验证。
- 新执行目录独占；先检查 CORE/native-resource-lease.json 和当前运行状态。暂停前 owner=null、newGrantsAllowed=false；只有用户启动后的协调权交接完成才能登记新的租约。

### B. 首次 happy 的已有边界（新包须核实相符）

| 项目 | 已准备提案 |
|---|---|
| case | 仅 Task15 happy，一次；不得顺带运行 failure |
| 进程计数 | 16 native workers = 7 application + 9 admission；1 service、1 proxy、1 Chromium root |
| 前端 | 1次TypeScript编译；不是C++/Qt/CFD重建许可 |
| 预算 | outer case 600s；solver 540s；admission 10s；内存2GiB；清理30s；cancel grace 5s；batch上限1800s |
| 退出规则 | 首个非预期失败停止，无自动重试；原max3及重复失败签名停止历史保留 |
| 监管 | 已验证的 OwnedJob/进程身份包装：挂起创建、入Job、再恢复；不能裸启动无归属shell |
| 证据 | receipt、原始native journal、observer原件、domain-coverage、shipping-summary、download-metric、截图和cleanup |

内层入口是 tools/three-qa.ps1 的 -Task 15 -Case happy -Context <新context>。**它不能替代外层受控进程启动。** 参考 E/http/execute_http_packet.py 中已实证的 OwnedJob 与 grant 检查机制；该脚本固定10项HTTP任务，不能直接拿它重跑HTTP或当作通用UI启动器。若尚无适用UI外层入口，先做最小适配并完成针对性检查/复核，再启动一次；不另造通用调度框架。

保持生产者171项原构建来源与当前207项仓库库存分离，36项额外文件不冒称已被原生构建编译。保留实际Chrome、RTK exe、Python、Node、worker以及DLL身份校验；shim身份不能代替实际exe。

### C. Task15 必须实际证明的结果

- 全部157行与376项重叠领域义务（合计533个槽位）绑定真实场景、数据和断言，不用一个 fixture 盖章全部覆盖。
- run → pause → step → resume → cancel 的原生序列/时间；暂停与渲染降频不推进物理时间；reset必须等确认；失败前已接受样本保留。
- 同一run/generation/side所需的真实accepted观察、611步SpeedPlot采样、各窗口/热/历史数据与原始journal一致。
- 3次导出意图 × 每次3类文件 = **9个真实浏览器下载事件**；下载文件逐字节对照原始数据。旧“3 events”字样仅是历史简写，不能删减到3个文件。
- 六类实际模型/动力/燃料语料，未建模字段明确unavailable；公式源、单位、坐标系、力作用点可追溯；实际RPM、教学RPM和风速不伪联动。
- 1366×900、1920×1080，light/dark，真实100%/200%缩放、键盘/焦点/CJK及HUD/作用点视觉证据；DOM单测不代替浏览器。
- happy清理与原件复核后，另登记单次failure：延迟旧快照、缺参数、重复step、未确认reset和故障恢复。不得自动恢复unknown或把fixture负例当成功运行。
- 交付实跑路径、哈希、退出码、未覆盖行和独立Flash复核。任何部分缺失，整项15仍为未验收。

当前专属适配范围是 tools/three_qa.py、tools/three_qa_native_ui.py、workbench/tests/native-ui-integration.browser.test.mjs；确有产品缺陷时先明确实际缺陷、相关调用链和新的唯一写者，再修改直接相关文件。renderer.ts 等已有改动应保留；禁止无证据扩展为视觉重写。

## 5. 后续任务与依赖

下表使用**原始批准计划的完整前置ID**，不是仅列尚未完成的阻塞。验收、允许文件和 happy/failure 细节以 [计划副本](approved-plan.snapshot.md) 对应任务为准；最新已证实的附加依赖仍需叠加。所有表中任务当前均未整体验收。

| ID | 任务 | 原始前置任务 |
|---|---|---|
| 8 | 实现同源发动机和整车机构装配 | 3, 6 |
| 14 | 迁移完整参数、场景和环境控制 | 2, 13 |
| 15 | 迁移运行控制、仪表和物理解释视图 | 12, 13 |
| 16 | 迁移同源车身与全部3D观察工具 | 7, 8, 13 |
| 17 | 迁移完整发动机教学工作台 | 8, 16 |
| 18 | 迁移双车实验、报告和原始记录导出 | 10, 13, 14, 15, 16 |
| 19 | 交付工程表面导出和网格准入门 | 7, 8, 12 |
| 20 | 补齐受控CFD运行代码和可审查配置包 | 5, 6 |
| 21 | 冻结CFD数值方法、参照和准入profile提案 | 3, 12, 19 |
| 22 | 迁移风洞、压力和均值流可视化 | 13, 16 |
| 23 | 接入持久数据池、旧记录迁移和恢复 | 10, 13, 18 |
| 24 | 建立浏览器性能测量和可访问性验收 | 14, 15, 16, 17, 18, 22, 23 |
| 25 | 落实受控runtime配置并证明原生限额 | 20 |
| 26 | 运行标准外流和同车三层网格求解 | 19, 21, 25 |
| 27 | 补齐六分量气动机械消费者 | 4, 12, 19 |
| 28 | 接通同几何AeroMap、原场与完整回放 | 13, 22, 26, 27 |
| 29 | 接入DeepSeek有限验证与证据工作流 | 12, 18, 19, 23, 28 |
| 30 | 交付通用HTTP与MCP模型接口 | 11, 18, 23, 28, 29 |
| 31 | 完成逐行Qt功能对照和回归闭环 | 14, 15, 16, 17, 18, 22, 23, 28, 30 |
| 32 | 汇总数值、实测和科学阻塞证据 | 12, 24, 26, 27, 28, 29, 31 |
| 33 | 交付可复现构建、启动和CI | 9, 11, 13, 23, 30 |
| 34 | 完成真实浏览器端到端和故障验收 | 24, 31, 33 |
| 35 | 交付功能地图、未完成清单和操作文档 | 31, 32, 33, 34 |
| 36 | 冻结集成候选并准备最终验证包 | 31, 32, 33, 34, 35 |

补充事实与推荐顺序：

- Task8 在 CHECKER 有保留候选。最近 engine-bay-closure-20261103T030435Z 已关闭未达标：material-controls 连续60s timeout/exit124，风扇支撑/散热器接触和detached反例未闭合。保留失败证据与源码；有新原因和有界修复后再验证，不能重复原命令碰运气。最新Astra诊断只作提案。
- Task8通过后推进16 → 17，再补14；14已发现实际Studio入口QTP-0015依赖16/17，213行仍未全验。15通过不意味着14通过。
- 18依赖15、16，之后23；22依赖16。不要在这些前置未满足时启动全量性能/端到端验收。
- Task20可在互不重叠范围做受控运行代码补齐，优先读已有38文件候选与两个未决契约 T20-AUTHORITY-HANDOFF、T20-SEAL-COORDINATOR-LIFETIME。173通过/5跳过只是局部软件证据；Qt客户端未编译，G2/25、完整native限额/CPU/持续执行/清理未闭合。
- Task25需要对应环境授权和原生限额证据；Task26必须同时满足19、21、25。旧core状态只写“blocked by19,21”不是免除25，不能直接启动真实CFD。
- F1计划/矩阵、F2代码/物理/数据、F3真实使用/交付、F4理想状态/科学边界全部待做。先满足36及适用实现证据，不能采用旧计划已打勾的最终审计作为本候选通过。

同一文件只有一个写者；共享CMake、schema、夹具、生成目录和状态由协调者串行管理。Task15运行期间冻结它所绑定的源码范围，不能并发改动导致验收对象漂移。已有合适工作树优先复用，禁止覆盖CHECKER或NATIVE中的其他工作。

## 6. 冻结门槛与明确限制

| 层面 | 已冻结门槛 |
|---|---|
| 数学/单位/力矩变换 | 归一化误差≤1e-10，近零绝对尺度预登记 |
| 光滑解析力学 | 位置/速度误差≤0.1% |
| 能量 | 封闭系统10s漂移≤0.1%；耗散按外功/损失预算 |
| 时间收敛 | h/h2/h4末两级≤1%；非单调/roundoff/不收敛照实报告 |
| 约束 | 位置≤1e-5m；角度≤1e-4rad，限适用消费者 |
| CFD | 至少3网格；统计稳定与不确定度；末两级关键系数≤2% |
| 整车 | 授权同身份/同工况独立holdout主要标量≤5%；缺参照继续blocked |
| 重放 | 同环境关键时序归一化最大差≤1e-6，时间轴一致 |
| 性能 | CPU提交P95≤16.7ms；操作/安全步P95≤100ms；1ms步长600s实时比≥1 |

性能采样数量、三次通过、near-zero尺度和适用域等完整细节见原始计划；浏览器性能方法修订须按原门批准，不能用rAF/GPU时长冒充CPU提交。第三模型disabled；不得用标定数据做holdout。

当前不具备新的 WSL/CFD目标/管理员/安装授权。以前G3单次管理员链接测试已消耗，不可复用。未知guest不探测、不自动恢复。不得降低冻结门槛、禁用失败断言或将科学阻塞涂成已完成。

## 7. 证据导航与 Git 包装

以下均相对 ROOT，详尽引用及关键哈希见 task-state.snapshot.json：

| 事实 | 原件入口 |
|---|---|
| 全局暂停、任务状态 | CORE/RESUME.md、state.json、CURRENT_PROGRESS.json |
| 原始完整暂停快照 | E/pause-2026-11-03T12-05-04-610Z/PAUSED_STATE.json |
| UI交接/源应用/纯检查/审核 | E/ui/PAUSE_HANDOFF.json、APPLICATION_RECEIPT.json、revision-03/COMBINED_PURE_READY.json、revision-03/review/adversarial-verify.json |
| 后10项真实HTTP及独立验收 | E/http/FINAL_RUNTIME_HANDOFF.json、LEASE_YIELD_READY.json、runtime-gate/FINAL_RUNTIME_VERDICT.json |
| 先前legacy_flat真实HTTP | .omo/evidence/three-qt-full/native-signed-zero-http-harness-repair-20261103T083408Z/FINAL_RUNTIME_VERDICT.json |
| 原生负零修复构建/运行 | .omo/evidence/three-qt-full/native-signed-zero-repair-20261103T063030Z/LEASE_YIELD_READY.json |
| 当前提交边界盘点 | E/git/COMMIT_BOUNDARY.json |

未归属的 setRange、x.trim()、{console.error(e.message) 保留；名称可疑不等于允许删除。renderer.ts保留其现有视觉差异。负零2文件补丁依赖脏native-v2基线，不能对HEAD整文件stage后说“只提交小修复”；N0/N1/N2/P0/P1需按真实依赖包装，UI/QA另分。

每个可独立验收增量保存源码、测试、复核和交还文件。后续确有用户Git授权时再提交/推送指定分支；本文不授予merge main、force push或清理其他改动。

## 8. 直接交给 Copilot 的启动提示词

~~~text
你接手本项目已批准的 three-qt-complete-physics-platform-20261031 执行工作。
请先完整读取 codex/tasks/copilot-three-qt-20261103/README.md、
QUOTA-HANDOFF.md、task-state.snapshot.json，以及最新 AGENTS.md、
.github/copilot-instructions.md 和 docs/MODEL_ROUTING.md。

这是用户启动的执行交接；原 Codex 会话保持暂停，由你担任唯一协调者。
沿用现有模型路由和 DeepSeek 新版范围/复查/停止提示词；格赖斯原则适用，
Astra仅豁免该沟通段。模型不可用时如实交还，不自动切换。

先登记会话HANDOFF和基线，核对当前源码、脏工作区、原件、工具和租约。
优先完成Task15：保留已通过的HTTP/源码证据，重新登记有界运行包，
先单次真实happy，清理/复核后再单独failure；不能复用旧授权或改标志绕过前置。
随后按原始计划及实际依赖处理8、16、17、14、18等任务；
20/25/26涉及的未获授权环境与科学阻塞保持明确，不偷跑CFD。
每项完成以本候选实际验收和独立复核为准，不用历史复选框代替证据。

所有shell命令带rtk，明确工作目录；仅修改登记范围，保留他人改动。
不自动提交、推送或合并main。本轮授权不包含安装、管理员操作或新增CFD环境权限。
每一小批结束就更新本地HANDOFF；若额度/上下文不足或调用被拒绝，
立即按QUOTA-HANDOFF.md停止派发、清理自有资源并保存可接续记录，
最后告诉用户交接路径、真实完成项、未完成项和下一项唯一动作。
~~~
