# 任务、依赖与冻结门槛

本页摘录已保存的执行交接；ROOT现在指当前clone。旧CORE/E绝对引用通过EVIDENCE-INDEX.md或verify_handoff.py --resolve解析。原截止时间属于历史，不作为当前许可。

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
| 预算 | outer case 10800s（Node内测10770s，外层supervisor 11100s）；solver 3600s；CDP单命令300s；admission 10s；内存2GiB；清理30s；cancel grace 5s；interactive batch上限3600s。2026-11-04由用户授权自600s/540s放宽（[EXEC-REV-001](../../../docs/requirements/prd-revision-drafts/EXEC-REV-001-task15-happy-runtime-budget.md)），同日再放宽（[EXEC-REV-004](../../../docs/requirements/prd-revision-drafts/EXEC-REV-004-task15-cdp-and-case-budget.md)） |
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

- **2026-11-05 Task8 当前工程结果**：装配及机器门修复完成；固定 LLVM 全仓 format-check exit 0、完整 adapter 71/71、准入/清理回归 58/58，新目录 10 目标构建、11/11 定向 CTest、原生 recording-format、当前 source-bound happy/failure 均 PASS。[当前摘要](runtime-prerequisites-20261104/task8-machine-gates.summary.json)与[复核处置](../../../docs/reviews/task8-r3-engineering-review.md)。[R3 摘要](runtime-prerequisites-20261104/task8-r3.summary.json)、真实 Save/Cancel/返回/关闭及 8 张人工图像仍为原候选证据；新候选 69 captures 自动核验，不伪称人工复查。R3 同家族 `APPROVE_SOURCE` 不覆盖本轮自检为独立结论；用户最终跨家族复核待做，Task8 整体验收仍 OPEN，不能把 16/17 前置写成已验收。
- Task8 在 CHECKER 的旧候选保留。历史 engine-bay-closure-20261103T030435Z 已关闭未达标：material-controls 连续60s timeout/exit124，风扇支撑/散热器接触和detached反例当时未闭合。该失败不因当前 R3 通过而覆盖；R3 有新根因修复、独立源码绑定与实际命令，不是重复旧命令碰运气。旧 Astra 诊断仍只作历史提案。
- **2026-11-05 Task16 源码增量已启动**：用户允许可行时开始16/17；先修复同源装配读取的可变准入/缓冲区与最新 Task8 名义域证书兼容问题，34 项定向原生数据检查、16 项入口回归和 TypeScript 编译通过。[增量摘要](runtime-prerequisites-20261104/task16-source-start.summary.json)。这不是 Task8 独立验收豁免，亦非 Task16 中央 happy/failure 或 UI 验收通过；仅本会话串行修改 loader/直接相关测试，renderer 未改，最终跨家族门按用户决定保留，**未经独立复核**。
- **Task16 DeepSeek 复核处置**：用户提供的候选 `2cbc726c` 报告给出限定 `APPROVE_SOURCE` + 两项 Low；用户后明确确认外部 DeepSeek/Copilot 跨家族事实，按跨家族源码复核登记，具体 model/effort 未核实单独记录，不据此否定家族独立性。批准不覆盖 Task8 或修复后候选。已修 witness 域和 PASS 正计数检查；当时 50 项选定检查（含合成反例/边界）及 16 项入口回归、TypeScript 检查通过。[原报告与历史修复摘要](runtime-prerequisites-20261104/task16-review-fix.summary.json)。真实名义域证书仅 i4 nominal PASS 有覆盖，verified FAIL/UNKNOWN、EV 仍缺真实生产者证据；新修复差异待重新独立复核。
- **Task16 历史 Qt 契约增量**：已接通独立 Qt/legacy 原件路径，53 项选定契约检查通过，包含 114000 个实际 Qt 提交角点与当前 TS 变换的精确对照、两份真实 legacy UNKNOWN 及缺失机构语义；只读旧原件，不是新 Qt/UI 执行。[输入/状态摘要](runtime-prerequisites-20261104/task16-qt-contract.summary.json)。这份历史摘要不包含后续中央入口运行。
- **Task16 当前中央入口交付**：专用 happy/failure adapter、当前 shipping main 和公共 Node/CDP 已实际运行；重新构建/执行两个 exporter、只读核对保留 Qt canonical 原件，不重跑 Qt/Task15 或创建实验。真实入口发现批次 `assemblyRole/materialPart/materialSolid/constructionInstance/constructionCell` 契约缺口导致 HTTP 503，已修复并保留旧包显式无诊断语义。最终 happy 45 项浏览器断言 / 5 张图，failure 38 项 / 6 张图均 PASS；分组/预设/剖切/测距/爆炸/涂装/相机/真实下载及五种故障保留已执行，清理确认。另有 83 项中央回归、24 项显示/桥接检查、TypeScript 检查通过；计数不等于生产者证据数量。[当前源码与原件绑定摘要](runtime-prerequisites-20261104/task16-central-browser.summary.json)。`IMPLEMENTED` 仅表示入口；`wholeTaskAcceptance=false`。非零原生功率流、真实画布拾取、完整 Qt 配对截面、真实 verified FAIL/UNKNOWN/EV 与用户手动 DS 整体复核仍待闭合；科学 blocked，Task8/16 整体验收仍 OPEN，Task17 未启动。历史结果和门槛未改写。
- Task8最终门关闭后完成16验收 → 17，再补14；Task17尚未启动。14已发现实际Studio入口QTP-0015依赖16/17，213行仍未全验。15通过不意味着14通过。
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
