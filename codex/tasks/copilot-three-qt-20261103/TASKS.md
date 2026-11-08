# 任务、依赖与冻结门槛

本页摘录已保存的执行交接；ROOT现在指当前clone。旧CORE/E绝对引用通过EVIDENCE-INDEX.md或verify_handoff.py --resolve解析。原截止时间属于历史，不作为当前许可。

**2026-11-08 Task20 当前断点**：inspector 查询预扣、原件复制/ACK、有效取消截止转发、
动态收紧及有限直接子进程停止已实现；未知账本仍拒绝成功。定向结果、候选绑定和未闭合边界见
[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)末节。没有证据证明真实 unit、
全部后代或全部写者已清理；configured 门禁、Task20/25/26 及统一跨家族复核仍 OPEN，
本增量**未经独立复核**。
无截止取消、错误 ACK 或 EOF 发生在活动查询时，仅在原总体截止内尝试停止原直接 helper；
传输或账本未确认仍不能生成成功记录。缺少原计费会话的独立公共 `cleanup` 入口
现在提前明确拒绝；已计费替代入口及完整真实清理仍未交付。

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
- **Task16 当前中央入口交付**：专用 happy/failure adapter、当前 shipping main 和公共 Node/CDP 已实际运行；重新构建/执行两个 exporter、只读核对保留 Qt canonical 原件，不重跑 Qt/Task15 或创建实验。真实入口发现批次 `assemblyRole/materialPart/materialSolid/constructionInstance/constructionCell` 契约缺口导致 HTTP 503，已修复并保留旧包显式无诊断语义。中央入口 happy 45 项浏览器断言 / 5 张图、failure 38 项 / 6 张图均 PASS；分组/预设/剖切/测距/爆炸/涂装/相机/真实下载及五种故障保留已执行，清理确认。2026-11-06 当前 shipping 页面另关闭屏幕热点捷径，以真实 CDP 鼠标事件命中投影的原生车身三角面并经 ray-cast 选中锚点：happy 47 项浏览器断言 / 75 项外层断言 / 5 张截图 PASS，清理确认。[当前入口摘要](runtime-prerequisites-20261104/task16-central-browser.summary.json)、[画布拾取摘要](runtime-prerequisites-20261104/task16-canvas-raypick.summary.json)。83 项中央回归、24 项显示/桥接检查及 TypeScript 检查通过；计数不等于生产者证据数量。`IMPLEMENTED` 仅表示入口；`wholeTaskAcceptance=false`。非零原生功率流当时尚未验证，后续有限运行见下一条；完整 Qt 配对截面、真实 verified FAIL/UNKNOWN/EV 生产者证据仍待闭合。用户报告整体跨家族复核完成，但未提供报告/结论/候选绑定，且画布拾取 QA 差异发生在该复核之后；本次差异仍待独立复核。科学 blocked，Task8/16 整体验收仍 OPEN，Task17 未启动。历史结果和门槛未改写。
- **2026-11-07 Task16 原生功率有限增量**：固定读取选定已提交步与侧的唯一 `sourcePowerW`，缺失/重复/错误单位/非有限值拒绝，避免把其他 W 量当作驱动功率；首次样本还会清除旧 unavailable 提示。假设 legacy 电动车运行实际提交 31 个样本（0 W → 88.50596993785989 W），当前 shipping 页面 63 项断言通过；本地 loopback CDP 为会话专用适配，不是中央 grant 运行。33 项定向软件检查通过，负功率方向只用合成输入；原始失败和清理见[限定摘要](runtime-prerequisites-20261104/task16-native-power.summary.json)。未重建 C++，未闭合完整 Qt/Three 截面、真实机构 FAIL/UNKNOWN/EV 生产者、宽范围 A/B、Task8/16 或科学验收；**未经独立复核**。
- **2026-11-07 Task16 双车功率有限检查**：一个仅改变假设 CdA（A 0.4、B 0.9 m²）的 legacy 电动车配对实际提交 151 个样本，配置读回匹配；首步两侧为 0 W，末步 A 442.5291680459608 W、B 442.52825677953314 W。当前 shipping 页面 70 项断言覆盖两侧源值、端点和零值回放，交互后原生状态及工件引用不变；单车缺 B 63 项、无 native 的 happy/failure 49/38 项也分别通过。直接会话 loopback CDP 非中央 grant，未重建 C++；失败原件、一次未确认清理的精确进程恢复和边界见[摘要](runtime-prerequisites-20261104/task16-paired-power.summary.json)。这是一个假设场景，不关闭 Qt/Three 截面、真实机构生产者、宽范围 A/B、Task8/16、科学或统一独立复核。
- **2026-11-07 Task16 剖切/爆炸互斥增量**：对照 Qt 主视图源码，Three shipping 控件在 A/B 两侧互斥切换剖切与爆炸，非法输入保留状态；无原生运行的 happy/failure 分别 57/43 项，一个假设双车原生运行 85 项，模式切换保留功率身份。该候选当时爆炸时保留测距/功率、Qt 对应操作会清除/关闭，结构视图亦有区别，不宣称全部交互一致。[原件及限制](runtime-prerequisites-20261104/task16-section-mutex.summary.json)。会话浏览器非中央 grant，Qt/C++ 未重跑，**未经独立复核**；完整 Qt/Three 截面、Task8/16 和科学验收仍 OPEN。
- **2026-11-07 Task16 原生结构显隐增量**：修复默认隐藏的发动机/传动/悬架批次无法随父分组开启，热点随实际显示状态变化；启用剖切显示可分离内部组件，合并组件保留共享归属。A/B 实际原生包各 3284 批次回放、shipping happy/failure 71/43 项与 38 项定向软件检查通过，浏览器及服务清理确认。现有 Qt 主窗口也实际执行并捕获 `X ≥ 0.8 m` 截面；因场景、传动状态、相机和布局不同，仅作有限语义观察，不能宣称完整 Qt/Three 配对或像素一致。[候选与原件](runtime-prerequisites-20261104/task16-structure-visibility.summary.json)。会话浏览器非中央 grant，**未经独立复核**；Task8/16 整体、Task17 前置及科学状态仍 OPEN。
- **2026-11-07 Task16 真实机构状态补充**：非 root WSL 实际原生生产者输出长连杆非名义 `FAIL/UNKNOWN` 和缺失机构 `UNKNOWN/UNKNOWN`；TS 回放上述原件及历史 Qt electric-bay/缺失机构侧车，校验源指纹与错误哈希拒绝。长连杆并非名义域碰撞证书，EV 不实例化 I4，不能用于科学验证。[原件、编译告警及限制](runtime-prerequisites-20261104/task16-mechanism-variants.summary.json)。固定 Windows 构建/格式门未运行，本增量**未经独立复核**；Task8/16 整体与 Task17 前置仍 OPEN。
- **2026-11-07 Task16 爆炸/测距交互增量**：开启爆炸清除两侧测距并关闭功率，重新选点恢复组装视图，功率须明确重新开启；真实画布射线和单车/假设双车原生运行均已覆盖。[候选、原件及限制](runtime-prerequisites-20261104/task16-explosion-measurement.summary.json)。复用旧原生 worker，会话浏览器非中央 grant，未重跑 Qt，**未经独立复核**；不关闭完整配对、Task8/16 或科学验收。
- **2026-11-07 Task16 同包剖切前置**：回放保留的真实原生包，校验同几何/装配/原生状态的 A/B、两种姿态、三轴及正反保留侧；每个场景覆盖 227212 个顶点及可见三角面截线。一项集成测试和 15 项相关回归通过。[候选、原件及限制](runtime-prerequisites-20261104/task16-native-section-replay.summary.json)。仅 CPU 算术检查，不是 Qt/WebGL 配对截图；**未经独立复核**，Task8/16、Task17 前置及科学状态不变。
- **2026-11-07 Task16 原生轮组显示增量**：A/B 轮角绑定已提交样本，缺失侧与新实验清除旧姿态；双车/单车 shipping 页面分别 90/84 项，无原生 happy/failure 66/41 项，42 项定向检查与同包轮组/剖切 CPU 回放通过。[候选、原件和限制](runtime-prerequisites-20261104/task16-native-wheel-motion.summary.json)。实际运行仅 legacy、复用旧 worker；extended/dynamic 为合成软件检查，会话 CDP 非中央 grant，该候选当时历史代切换未单独做浏览器验证；完整 Qt/Three 配对、Task8/16、Task17 前置和科学仍 OPEN，**未经独立复核**。
- **2026-11-07 Task16 同状态有界对照（前一候选）**：假设 legacy 燃油双车 A 侧已提交步在实际 Qt `VehicleScene` 与 shipping Three 页面采用同包、`X ≥ 0.8 m` 剖切；25 个 binary64 字段、3284 源包批次、部件矩阵和 2.8 m 原始热点距离经核对，实际截图与失败原件保留。[候选、结果和限制](runtime-prerequisites-20261104/task16-qt-three-matched-section.summary.json)。相机/像素、GPU 剖切和绘制批次数不据此宣称一致；非中央 grant，Task8/16、Task17 前置及科学仍 OPEN，**未经独立复核**。
- **2026-11-07 Task16 雕塑拾取与同包对照（前一候选）**：修复 Qt 三角面拾取、旧式爆炸右轮锚点及隐藏车体时的热点/测量显示，保留源测量和相机操作；QTP 源码及状态写入重绑定不改 Task15 冻结原件。最终 Qt 定向检查包括 12 种有界状态、263 条射线和局部标记像素；当时源码新建 worker 的工作台完整检查为 Node 432/432、Python reference 20/20。假设 legacy 燃油双车 A 侧已提交步实际 Qt/Three 同包对照、浏览器 90 项断言和旧包/缺轮角/符号零/PNG 篡改拒绝已记录。[历史摘要](runtime-prerequisites-20261104/task16-sculpt-pick-qtp-final.summary.json)。会话 CDP 非中央 grant，扩展/转向射线为合成输入，线点拾取及完整 GPU/产品 GUI 不在此范围；显示指纹遗漏头文件，摘要另绑头文件和二进制。Task8/16、Task17 前置、科学与统一独立复核仍 OPEN。
- **2026-11-07 Task16 历史代与状态隔离增量**：新实验和缺失侧清除旧车身位姿/力来源，历史代禁止执行当前代命令，命令确认时锁定代选择。真实假设 legacy 燃油运行覆盖双车历史、已封存单车及另一次 UI 单步/重置/取消；46 项浏览器断言、双车新实验 90 项及当前页面无原生运行的注入故障 41 项通过，工作台检查 Node 433/433、Python reference 20/20。[候选、失败原件和限制](runtime-prerequisites-20261104/task16-history-state.summary.json)。测试模板几何哈希是占位符，取消运行仅核对已提交前缀；会话 CDP 非中央 grant，Task8/16、Task17 前置、科学及最终独立复核仍 OPEN。
- **2026-11-07 Task16 中央入口与同状态对照（前一候选）**：头文件已纳入显示源码指纹并重建 Qt、导出器和 worker；中央 happy/failure 分别通过 94/69 项外层断言，浏览器、服务及 Job 清理确认。当时 worker 的历史代/同状态页面分别通过 46/90 项浏览器断言；假设 legacy 燃油样本的 Qt 测试宿主与 shipping Three 同包同状态比较 9852 个代表顶点，旧包、缺轮角、符号零及 PNG 篡改被拒绝。工作台 Node 438/438、Python reference 20/20，中央适配器外层 96/96；先前失败保留。[当时候选、原件哈希和限制](runtime-prerequisites-20261104/task16-current-central-matched.summary.json)。后续 Task20 源码和设计文档变更使旧 context 全仓 source inventory 失配，本轮未重跑 Task16；局部像素变化不表示跨渲染器一致，Task8/16、Task17 前置、部署、科学及统一独立复核仍 OPEN。
- Task8最终门关闭后完成16验收 → 17，再补14；Task17尚未启动。14已发现实际Studio入口QTP-0015依赖16/17，213行仍未全验。15通过不意味着14通过。
- 18依赖15、16，之后23；22依赖16。不要在这些前置未满足时启动全量性能/端到端验收。
- Task20可在互不重叠范围做受控运行代码补齐；历史38文件候选登记两个未决契约 T20-AUTHORITY-HANDOFF、T20-SEAL-COORDINATOR-LIFETIME。历史173通过/5跳过只是局部软件证据，不是当前源码检查；当前增量见下文，Qt/G2/25、完整native限额/CPU/持续执行/清理仍未闭合。
- **Task20 初始本地软件增量（2026-11-05，历史候选）**：共享测试证据根目录统一为绝对路径，输出绑定子进程复用入口；新增默认/相对根目录回归，并将两项 configured-start 测试绑定当时的缺失能力原件诊断，不改变生产门。该候选的63项定向及470项完整 Python 软件结果（465 PASS、5 SKIP）仅绑定先前源码字节。用户另明确授权唯一 Ubuntu-24.04 WSL 的非提权测试；最初51项有4 errors、1 skip。后续26项/30项回归均属前序夹具候选，不转成当前全套结果。该候选已获限范围 DeepSeek `APPROVE_SOURCE`，4项 Low 发现已在当前保护回归中处理。保留失败史；未执行 guest/runtime、root/systemd、挂载/loop/registry 写入或 CFD 求解。
- Task25需要对应环境授权和原生限额证据；Task26必须同时满足19、21、25。旧core状态只写“blocked by19,21”不是免除25，不能直接启动真实CFD。
- **Task20 当前保护回归**：上一候选已获 DeepSeek `APPROVE_SOURCE`，但有4项Low发现（详情见共享 Basic Memory 复核卡）。本轮补齐生产 `publish_prepared`/`publish_seal` 对已有目标的直接拒绝测试、Windows `LOCALAPPDATA` 缺失拒绝测试，并恢复精确 `unvalidated` 质量状态断言；42项 Windows、42项 WSL回归在当前候选通过。旧470项全套结果只绑定先前候选，未冒充当前全套重跑。新源码绑定与日志见摘要；修订候选待重新独立复核，Task20/25/26不因此关闭。
- 当前修订候选完整Windows Python suite **498项：首跑493 PASS、1 FAIL、4 SKIP；第二次494 PASS、4 SKIP**（`test_task20_transport_tail` 顺序依赖，隔离重跑PASS，第二次整套也PASS；按 flaky/order-sensitive 记录）；完整 WSL suite **490项：53 errors、4 failures、10 skips**。逐项traceback分组为：17项fixture setup的角色/路径合同拒绝，31项Windows retained-handle合同阻断，2项注册C: package身份拒绝，`_winapi`/`SystemRoot` 各1项环境依赖，1项生产Linux atomic no-replace按设计拒绝，4项LF/CRLF断言差异。此分类不证明单一根因，也不增加Linux runtime支持承诺。Task20直接受影响的43项在两平台均PASS；新增 Task25/ServiceObserver tests 另行运行；以上都不是Qt/CTest构建、runtime部署或科学验证。
- **Task20 当前软件 QA（2026-11-06）**：central `three-qa --task 20 --case happy|failure` 均 PASS（happy 58、failure 31 条断言）；receipt/context 绑定见 [Task20 software QA summary](runtime-prerequisites-20261104/task20-software-qa.summary.json)。当前保护回归在 Windows/WSL 各 **43项 PASS**（新增 Linux 继承 `LOCALAPPDATA` 的合成根回归），但 receipt 自报 `fullTask20=false`、`runtimeReady=false`、`actualRuntimeProof=false`；`task20_execution.py:242` 仍写 `allNativeTransportAndUnitActors=False`，最终 native actor 计量未完成。WSL DynamicUser/临时 ext4 loop 能力探针 PASS（[Task25 capability probe](runtime-prerequisites-20261104/task25-capability-probe.summary.json)），管理员能力已确认（High token），但受保护 registry/部署未执行：Task20 source-ready、Task25 实现包、Task20/25 整体仍 OPEN/BLOCKED。
- **Task25 finite runtime 修复（2026-11-06）**：修复 `record['limits']` KeyError、补无需 root 的 orchestration 回归和异常后 owned registry 空父目录清理。跨家族实际 root probe 彼时候选曾 **PASS**（uid 62791、cgroup limits、cleanup/registry rollback；证据 `.omo/evidence/task25-cross-family-20261106/probe-synthetic-marker.json` SHA256 `f38439d9…`）。Windows 20 项中 18 PASS/2 SKIP，非 root WSL 20 项中 19 PASS/1 SKIP。旧 probe 仅绑定历史摘要，不能覆盖当前源码。registry entry 含 `authorityKind=synthetic-capability-probe`，但仍不是真实 Task20 package/approval；full/source/runtime-ready 仍 false。2026-11-06 已增加 three-qa --task 25 --case happy|failure 软件入口：只运行无需 root 的有限测试，伪造的 full 或生产授权会被拒绝；root probe 与 POSIX rename 不在该入口内。all-writer 存储/计费/清理及部署验收仍 OPEN。
- **Task20 service observer 增量（2026-11-06）**：新增 `tools/cfd/task20_service_observer.py`，pre-existing service 持有单个 ObserverContext，支持 bind/observe/parent/abort/close；4 项 tests PASS。未接 HTTP/MCP transport，未产生 all-native actor counters；source-ready 仍 false。摘要 [task20-service-observer.summary.json](runtime-prerequisites-20261104/task20-service-observer.summary.json)。
- **Task20 计量并发修复（2026-11-06）**：`SharedLogs` 在 writer mutex 下读取 poisoned 状态，避免正常 write-ahead 事务中的临时 pending 被另一个线程误判为不可恢复；持久失败仍明确拒绝。确定性回归在旧逻辑失败、修复后通过，最终 Windows 39 项及非 root WSL 单项并发回归通过。较早修复候选完整 Windows 499 项为 495 PASS/4 SKIP；之后仅补测试子进程构造失败清理，最终候选未重跑完整套件。WSL 宽范围 retained-handle 合同拒绝仍保留，不宣称全绿。Task25 摘要已区分单测 root skip 与另行 CLI root probe。此增量未经独立复核，不关闭 Task20/25/source-ready；真实 producer 仍待实现。
- **Task20/25 复核发现收口（2026-11-06，后续候选）**：新增真实 `LogicalWriter.write` 事务交错回归；测试 peer 清理复用同一 terminate/wait/kill/finally-close 路径，构造与 exchange.close 失败也不跳过管道清理。Task25 新产物记录 runtime 源文件 SHA256（不是完整依赖/加载字节证明），旧 root probe 无内嵌源码绑定，保留为历史；最新源文件的 root probe NOT-RUN。最终 Windows CFD 软件套件 501 项为 497 PASS/4 SKIP；非 root WSL 选定 18 项为 17 PASS/1 SKIP，宽范围 WSL 未重跑。按用户决定暂停逐项复核，待整体统一复核；不改 Task20 all-native/source-ready 或 Task25 full 状态。已申请精确范围的有限 root 探针，用户当前不在线，未取得本次具体许可，未执行。
- **2026-11-06 后续 Task25 软件增量（基底 `b134839a`）**：消费 main 已提交的指针 parity、transport scope 与 mounted-file 开发后，补严格文件限额证明和路径引用；只接受边界写入后额外一字节的 `EFBIG`，其他错误不冒充限额成功。中央 QA 保留完整测试类/方法 ID，修复实际加载失败。Windows 32 项为 27 PASS/5 SKIP，非 root WSL 32 项为 31 PASS/1 SKIP；新 Linux 文件测试不代表 ext4/DynamicUser。有限软件 happy/failure 选择器直接执行为 9/8 项、83/19 断言，不代表新 grant 执行。摘要的当前哈希已更新，旧 root 失败和旧 PASS 原件仍按原候选保留；当前 root probe NOT-RUN、统一独立复核待做、Task20/25 整体保持 OPEN。生产 all-writer 容量/目录/计费/清理及授权 root 运行仍是下一门，不启动 Task26。
- **2026-11-07 Task25 单次有界 root 探针**：实现并撤销专属目录的 DynamicUser 最小权限交接；权限/所有权与停止状态不明时保留 mount/loop，不盲目卸载。真实 WSL root 运行有限 capability probe PASS：UID 64374 在自有 ext4 文件写满 8 MiB、下一字节返回 `EFBIG`，内存/CPU/tasks/NOFILE 读回符合本次限额；独立只读核对 registry、unit、image 和 loop 清理。Windows 40 项 32 PASS/8 SKIP，非 root WSL 40 项 39 PASS/1 SKIP；直接有限 QA selectors 9/13 项、86/40 断言。旧段的 root NOT-RUN 是对应 `2cf1987f` 的历史状态，不改写旧失败；当前证据与哈希见 [摘要](runtime-prerequisites-20261104/task25-runtime-implementation.summary.json)。单文件探针不是全部 writer/容量/计费/恢复的证明，Task20/25 整体、最终独立复核与 Task26 仍 OPEN。
- **2026-11-07 Task20 transport 计量门禁修正**：旧 helper 可用缺少内核来源的角色/数字自报将全 native 覆盖置 true，直接调用还接受 `+inf`；现不把任何此类自报视为完整原件，明确返回 false 和缺失项。正常 stage 事件与 finished 事件当前不生产这两类字段；`systemd-run` 启动/inspection 等客户端是否完整计入同一最终资源账仍需真实、身份绑定的生产链。Windows 41 项和非 root WSL 25 项定向软件回归通过，包括模拟 manager 伪造字段后仍拒绝封存；两个新增拒绝测试经 QA 断言计数入口实跑，分别 82/30 断言，选择器及准备包回归另 5 项通过。测试不证明真实 transport/CFD/部署。曾因新增 fixture 超过 4096 字节测试日志 grant 失败，将该测试 grant 改为 8192 后通过；既有超限拒绝测试未改。准备包回归首次将证据放到工作树外，被原有 owned-root 限制拒绝 4 项，改用专属 `.omo` 路径后通过。source-ready、Task20 整体及最终独立复核保持 OPEN。
- **2026-11-07 Task20 原件读取与非 root 观察**：最终计数读取拒绝缺失、重复、无效或超范围的 kernel counters，缺失 OOM 字段不再静默视为零；保持 all-native 门禁 false。读取前后核对 boot、inode 和空状态，但不能证明期间无短暂活动者。Windows 定向 54 项、非 root WSL 26 项及 Windows QA 适配器 5 项通过；新增拒绝测试经实际 QA 断言入口执行 126 次断言调用，模拟 UNC 文件树不冒称真实资源证明。一次独占 user-systemd 观察显示服务在专属 slice、`systemd-run` 客户端在 `/sys/fs/cgroup/non-systemd`；另一次直接父进程 `wait4` 实测客户端退出 CPU，但父观察进程最终 CPU 尚缺，不能声称覆盖所有 actor；两次空 slice 均核空并停止。活动共享组的 Linux/UNC 字段解析仅为格式观察。日志与脚本哈希、失败记录、boot 身份变化及范围见 [设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。申请的单次 root 传输身份探针尚无具体许可，未执行；生产 all-actor 最终计数、Task20/25 整体及统一独立复核仍 OPEN。
- **2026-11-07 Task20 隔离与租约修复**：入口拒绝隔离前已有线程和未声明可写句柄，在 Landlock 后启动租约线程，保留 bootstrap 缓冲帧并在快照和 stage 启动前检查原租约/取消/截止时间；合法 slot 持久化期间到达的 ACK 仍可接收。非 root 实测 Landlock 单独不能禁止 `fallocate` 缩短文件，故最终目录大小不是正向累计历史，`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 均保持 false。Windows 定向 85 项为 81 PASS/4 SKIP；非 root WSL 定向 71 项 PASS，其中 4 项为实际 Landlock 内核检查。中央断言入口直接执行新增软件检查 18 项、104 次断言，并非完整 grant 运行。此前较宽 WSL 67 项中 5 errors 未重跑或覆盖。源码/原件哈希、用户态观察和限制见 [设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)；本增量**未经独立复核**，Task20/25、Task26、部署和科学验收仍 OPEN。
- **2026-11-07 Task20 直接子进程 `wait4` 增量**：管理器为其启动的 `systemd-run` 子进程绑定 pidfd、出生身份及程序哈希，独占回收并在受保护原件记录用户态/内核态 CPU；失去回收权不以零替代，额外记录仍占原日志 grant。非 root 短时 user-systemd 探针实际观察一个客户端退出和 unit 释放，不证明 root 生产调用链。Windows 定向 106 项为 94 PASS/12 SKIP，非 root WSL 定向 56 项 PASS；中央断言入口选定 4 项、83 次断言，不是完整 QA grant。中间候选曾因新增原件超出 4096 字节夹具 grant 出现 7 failures/1 error；保留失败并为其他路径使用 8192 字节夹具，同时新增原 4096 grant 的明确超限拒绝回归，生产限额未放宽。源码与日志哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。直接子进程数值不能直接与 aggregate CPU 相加，host 启动及 inspection 计量尚未覆盖；两项覆盖标志仍 false，本增量**未经独立复核**。
- **2026-11-07 Task20 退出后未读帧修复**：已退出启动器的 stdout 内核管道若立即可读，管理器继续消费已到达帧；EOF 缺少完成帧明确拒绝。父候选在两个对应软件反例分别返回 8 和未抛错，原失败保留；WSL 另以真实普通子进程实测退出后未读帧与 EOF，不冒称真实管理器运行。当前 Windows 定向 111 项为 97 PASS/14 SKIP、WSL 定向 60 项 PASS；中央断言入口直接执行 4 项、47 次断言，并非完整 grant。源码及日志哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。不证明之后才到达的帧或完整 actor，root probe、全部覆盖门和统一独立复核仍 OPEN。
- **2026-11-07 Task20 stderr EOF 修复**：启动器仍活动但 stderr 已到 EOF 时，从后续 `select` 中移除该描述符，避免 EOF 持续可读造成空读忙循环；原日志预记账与 host/原截止时间路径不变。父候选软件夹具实际重选 EOF 并失败，非 root WSL 普通子进程实测 EOF 可反复读取而进程仍存活；非空数据预记账、写入和超限拒绝为夹具检查，不冒称 root 管理器运行。Windows 定向 115 项为 100 PASS/15 SKIP，WSL 定向 64 项 PASS；中央断言入口直接执行 5 项、107 次断言，不是完整 QA grant。原件哈希和夹具初次失败见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)；本增量**未经独立复核**，完整计量与各项验收仍 OPEN。
- **2026-11-07 Task20 启动器完成后尾部修复**：收到完成帧后先在原租约内排空 stderr、预记账并拒绝额外 stdout，再通知 host；受阻或分片的管道控制/发送受期限约束，大帧分块写入。非 root WSL 的管理器循环、普通子进程及 pipe 为实际执行，受保护配置、unit 和存储为夹具；Windows 定向 167 项为 145 PASS/22 SKIP，WSL 定向 76 项 PASS，中央入口选定 8 项、135 次断言，不代表完整 grant。旧版本的真实管道反例、测试失败、日志和哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。root transport 探针未获本次具体许可、未执行；本增量**未经独立复核**，两项完整覆盖门和 Task20/25/26、部署、科学验收仍 OPEN。
- **2026-11-07 Task20 维护探针管道修复**：并行处理分片报告和 stderr，EOF 后移除描述符；报告后先排空尾部并拒绝额外 stdout，再等待子进程，日志配额、总截止和停止期限不重开。无效报告、超限和超时失败且保留原 owner。Windows 定向 95 项为 65 PASS/30 SKIP；非 root WSL 定向 30 项 PASS，含真实普通子进程/pipe 和明确标识的 kernel/路径夹具；中央断言入口选定 2 项、38 次断言，不是完整 grant。父候选真实反例、早期夹具失败及哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)；本增量**未经独立复核**，覆盖门与 Task20/25/26、部署、科学验收仍 OPEN。
- **2026-11-07 Task20 HELLO 启动管道修复**：等待分片 HELLO 时并行排空 stderr，沿用原 grant 和截止时间，EOF 后停止选择；超额、超长、EOF 与超时有明确拒绝检查。非 root WSL 普通子进程和 pipe 为实际执行，保护配置、unit 身份与存储为夹具。Windows 定向 78 项为 46 PASS/32 SKIP，WSL 定向 60 项 PASS；中央断言入口选定 4 项、30 次断言，不是完整 grant。父候选反例、失败历史及哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。HELLO 前 host 取消和 root transport 未验证；本增量**未经独立复核**，完整覆盖和 Task20/25/26、部署、科学仍 OPEN。
- **2026-11-07 Task20 HELLO 前取消增量**：等待首帧期间接收原 host 的完整或分片取消，先于已缓冲 HELLO 检查 owner，并将启动客户端停止等待限制到原截止与取消截止的较早者；原 unit 身份未知时强制停止仍为 UNKNOWN。真实非 root pipe/普通子进程检查不代替 root unit 证明。Windows 定向 88 项为 52 PASS/36 SKIP，WSL 定向 70 项 PASS；中央断言入口选定 6 项、57 次断言，不是完整 grant。父候选反例、源码及日志哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。host 受阻写入、后续阶段、root transport 与最终统一独立复核仍 OPEN。
- **2026-11-07 Task20 root binding 取消与停止增量**：等待绑定期间接收原 owner 的完整/分片取消并排空 stderr；身份匹配后异常路径对原 unit 仅尝试一次停止，尾部失败不以客户端退出冒称 unit 已停止。真实非 root pipe/普通子进程配合保护配置、unit、handover 和存储夹具；Windows 定向 85 项为 58 PASS/27 SKIP，WSL 适用定向 73 项 PASS。先前较宽 WSL 同组 85 项有 6 个 Windows 专用路径/模块错误，原失败保留；中央断言入口 9 项、94 次断言，不是完整 grant。[反例、哈希和限制](../../../docs/design/cfd-runtime-binding-proposal.md)；root 探针本次具体许可未取得，完整计量和统一独立复核仍 OPEN。
- **2026-11-07 Task20 运行期分片帧增量**：host/native 半帧不阻塞 stderr、租约或取消读取，活动控制先校验闭合 schema；1 MiB 逐帧上限与相邻帧合并边界均有检查。非 root WSL 普通子进程和 pipe 为实际执行，保护配置、unit、handover、停止及存储为夹具；Windows 定向 89 项为 50 PASS/39 SKIP，WSL 对应定向 89 项 PASS，中央断言入口选定 4 项、32 次断言，不是完整 grant。[反例、哈希和限制](../../../docs/design/cfd-runtime-binding-proposal.md)；阻塞写入及最终 ACK 仍未证明，root transport 未获本次具体许可、未执行，统一独立复核和完整验收仍 OPEN。
- **2026-11-07 Task20 活动期写入限时增量**：host 事件/日志预记账及 native 控制/solver ACK 写入不延长原截止、已观察租约或取消截止，阻塞期间不保证及时读取新控制。Windows 定向 98 项为 54 PASS/44 SKIP，非 root WSL 适用定向 94 项 PASS；真实普通子进程/pipe 测试的受保护身份和停止为夹具。[反例、哈希和限制](../../../docs/design/cfd-runtime-binding-proposal.md)；`fsync`、最终 ACK、root transport 和统一独立复核仍 OPEN。
- **2026-11-07 Task20 最终 ACK 租约增量**：native 完成后 host 继续租约至管理器完成；最终预记账、完成帧和 ACK 等待受已观察租约及取消截止约束，活动期、尾部和最终阶段均拒绝校验中已过期的续租。Windows 定向 124 项为 68 PASS/56 SKIP，非 root WSL 适用定向 106 项 PASS；中央断言入口选定 1 项、313 次断言，不是完整 QA grant。普通子进程和真实 pipe 使用受保护身份、停止及存储夹具；持久化不能中途打断，超期返回后拒绝发布完成帧。[反例、失败历史及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量和统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 native 租约不可复活增量**：native 在刷新前核对原截止、已观察取消与旧租约，防止迟到帧或校验耗时使失效租约重新有效。Windows 定向 185 项为 123 PASS/62 SKIP，非 root WSL 适用定向 163 项 PASS；真实普通 pipe 的迟到和及时续租各重复 3 次，受保护配置与 unit 为夹具。中央断言入口选定 5 项、39 次断言调用，不是完整 QA grant。[反例、失败历史及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量和统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 solver ACK 等待增量**：等待受剩余租约、原 session、预留 solver 截止和固定 ACK 窗口约束，已观察取消/读取失败及时唤醒；校验后复核期限，续租不延长原 ACK 窗口。Windows 定向 193 项为 124 PASS/69 SKIP，非 root WSL 适用定向 171 项 PASS；七项真实普通 pipe 检查各重复 3 次，slot 持久化与受保护身份为夹具。[反例、边界及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量与统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 solver ACK 单次消费增量**：单一 slot 的 ACK 无论仍在队列或已被消费，重复帧均拒绝；真实普通 pipe 中重放会令读取器失败和租约失效。Windows 定向 196 项为 126 PASS/70 SKIP，非 root WSL 适用定向 174 项 PASS，重放管道检查重复 5 次；受保护身份和 slot 持久化为夹具。[反例及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量与统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 wait4 计量范围增量**：收据明确标注已等待回收的后代可能计入 CPU，执行文件与 cgroup 身份仅在绑定时采样；未证明连续身份或与其他 actor 不重叠。Windows 定向 118 项为 60 PASS/58 SKIP，非 root WSL 118 项 PASS；另观察当前源码的用户级临时 unit，原件中的受保护配置与持久化仍是夹具。[证据与限制](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量与统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 私有帧截止修复**：完整缓冲帧在读取器停止、原截止到期或解析耗尽期限时不再返回或消费，正常帧顺序保留；父候选真实非 root pipe 的第二帧在自然到期后仍被错误返回。最终 Windows 定向 12 项为 11 PASS/1 SKIP，WSL 50 项 PASS；两端中央断言入口各执行 5 项、33 次断言，不是完整 QA grant。较宽中间候选 WSL 158 项中有 11 个 Windows 路径夹具初始化错误，失败保留。[源码、原件和限制](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量及 Task20/25/26、科学与统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 检查器取消交接修复**：转移并检查已缓冲/已可读控制帧，停止读取器后再次检查残余帧；原 owner、截止及控制大小上限不变。非 root WSL 普通子进程/pipe 实测合并取消与工作中取消，受保护边界为夹具。Windows 定向 73 项为 60 PASS/13 SKIP，WSL 73 项 PASS；两端中央断言入口各 13 项、70 次断言，不是完整 QA grant。[父候选反例、失败历史和边界](../../../docs/design/cfd-runtime-binding-proposal.md)；root transport、完整计量与统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 主机回复帧修复**：缓冲帧及解析后检查取消、读取错误和原截止，失败不消费帧。Windows 定向 60 项为 57 PASS/3 SKIP，真实普通子进程与 retained-handle pipe 取消回归另重复 20 次；非 root WSL 适用定向 42 项为 41 PASS/1 Windows-only SKIP，两端中央入口各 10 项、59 次断言，不是完整 QA grant；WSL 误选 Windows 专用夹具的失败保留。[反例与限制](../../../docs/design/cfd-runtime-binding-proposal.md)；取消完整链、root transport 和统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 握手取消修复**：注册、manager 和封存采样接收轮询原 context，已观察取消后不发送后续 grant/封存请求。Windows 相关 68 项 PASS，含普通子进程和 retained-handle pipe；非 root WSL 适用 48 项为 46 PASS/2 SKIP，两端中央断言入口各 4 项、29 次断言，不是完整 QA grant。[反例与边界](../../../docs/design/cfd-runtime-binding-proposal.md)；root unit 停止与统一独立复核仍 OPEN，finish 等待后续已有有界修复，**未经独立复核**。
- **2026-11-07 Task20 收尾取消修复**：原 Windows 句柄等待及管道线程 join 分段检查原 context，失败不发布收尾 observation。Windows 相关 81 项 PASS、非 root WSL 适用 57 项为 54 PASS/3 SKIP，两端中央断言入口各 7 项、42 次断言，不是完整 QA grant。[反例与边界](../../../docs/design/cfd-runtime-binding-proposal.md)；阻塞操作、root unit 清理与统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 中央软件 QA 修复**：排除跨平台选择器中的 10 项 Linux-only pipe 检查，并修复 Windows 超长工作目录的合成子进程夹具；保留首次完整清单 1 项 `WinError 267` 失败及 WSL 宽范围 4 errors/1 SKIP。当时源码绑定的 Windows central happy/failure 分别通过 38/155 项组件检查、58/31 条外层断言，组件无 skip；WSL 适用定向 32 PASS/1 SKIP。原件和哈希见 [README](README.md)；只覆盖软件合同，root transport、Task20/25/26 整体、科学与统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 阻塞写入取消修复**：失败后禁止后续分片和重试，线程不能确认退出时保留流和句柄并报告未知所有权。Windows 定向 96 项 PASS，真实 `AF_PIPE` 取消端点与满管道检查另重复 8 次；非 root WSL 定向 62 项为 56 PASS/6 SKIP。当时候选源码绑定的 Windows central happy/failure 分别为 40/170 项组件检查、58/31 条外层断言且无组件 skip；历史 Qt 回执仅重新核对绑定。详见 [README](README.md) 与[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)；root unit 停止、完整原生覆盖、Task20/25/26、科学和统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 原生私有写入期限修复**：可写返回后和每次写入后核原截止，过期不继续分片或报告成功；已写字节可能送达。非 root 实际 pipe 的注入延迟反例、Windows 135 项（120 PASS/15 SKIP）及 WSL 105 项 PASS 见[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)。重新绑定源码后 central software happy/failure 分别通过 41/173 项组件和 58/31 条外层断言，组件无 skip；历史 Qt 回执仅重新核对绑定。详见 [README](README.md)。受保护 root transport、完整覆盖、Task20/25/26、科学和统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 caller 与续跑期限修复**：握手、父身份、claim 和子发布沿用原截止；移动/发布后超限或 flush 失败保留原件并报告未知所有权，公共 CLI 保留契约退出码。Windows 定向 196 项为 193 PASS/3 SKIP；非 root WSL 适用定向 94 项为 86 PASS/8 SKIP。当时候选源码绑定的 central software happy/failure 为 43/187 项组件及 58/31 条外层断言，均无组件 skip；历史 Qt 回执只核对绑定。前述 41/173 中央 QA 属于更早候选；误选 Windows 专属测试的 WSL 失败、原件和限制见[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)与 [README](README.md)。早期父观察取消、受保护 root transport、完整覆盖、Task20/25/26、科学与统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 service observer 取消与期限修复**：首次取消时刻和原清理截止贯穿观察及阻塞写入；原 child、capture 或控制写入线程未退出时保留句柄，重试不延长宽限。Windows 定向 96 项、非 root WSL 80 项 PASS，均无 skip；真实普通 Windows 子进程/Job 检查重复 30 项 PASS。当时 central software happy/failure 分别通过 45/210 项组件及 58/31 条外层断言，源码和历史 Qt 回执绑定、所属进程清理确认，未重跑 Qt/CTest；[原件和限制](README.md)、[反例与设计](../../../docs/design/cfd-runtime-binding-proposal.md)。构造本身未证明可中断，生产 root transport、HTTP/MCP、完整覆盖、Task20/25/26、科学和统一独立复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task20 单次 root 传输观察**：按用户授权在 WSL 启动唯一临时 DynamicUser 服务，实际核对非零 UID、三条 pipe、服务限额、cgroup CPU 增长和 root 启动器最终 `wait4`；所属 unit/slice 已停且原 cgroup 不存在。[原件、哈希和限制](../../../docs/design/cfd-runtime-binding-proposal.md)。限额不覆盖 cgroup 外启动器，此许可已消费；合成服务不构成生产 root manager、全部 actor/写者或整体验收。设计文档更新后前述 central context 是历史候选，未重跑；统一独立复核仍 OPEN。
- **2026-11-07 Task20 维护辅助程序计量**：实际子进程与审核程序绑定，独占 `wait4`，最终回执由原 manager grant 计费；短命进程绑定竞态、重叠 CPU 和失败后的未知所有权不隐藏。非 root WSL 保留 10 个真实只读 `systemctl` 客户端回执；Windows 定向 102 项为 64 PASS/38 SKIP，WSL 适用定向 85 项 PASS；扩大 WSL 运行的 15 个既有路径夹具错误另行保留。[原件、失败和限制](../../../docs/design/cfd-runtime-binding-proposal.md)。configured manager 全部检查/停止客户端、完整覆盖门、Task20/25/26 与统一独立复核仍 OPEN，本增量**未经独立复核**。
- **2026-11-07 Task20 取消时限及未知归属修复**：维护 session 从本地完整帧交付时固定首次取消截止；管理器身份未绑定、停止或回收未证明时报告未知而不盲停。Windows 定向 114 项为 83 PASS/31 SKIP，非 root WSL 103 项 PASS；中央断言入口两端各 16 项/176 次断言，非完整 grant。[反例、证据和限制](../../../docs/design/cfd-runtime-binding-proposal.md)。动作期间未异步读取取消，真实生产 root 与完整 actor 计量未验证；Task20/25/26 与统一复核仍 OPEN，**未经独立复核**。Basic Memory MCP 无监听，任务记录待补写。
- **2026-11-08 Task20 封存原件记账修复**：持久化首次预记账的同一字节并保留身份重检；host 持久记录原费用及 owner/root/字节数/哈希后确认，manager 才写原件。Windows 定向 101 项为 93 PASS/8 SKIP，非 root WSL 定向 65 项 PASS；[反例、源码哈希和范围](../../../docs/design/cfd-runtime-binding-proposal.md)。其他远端写入、检查/停止客户端、完整 central grant、root 运行、Task20/25/26 和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 最终原件记账与容量增量**：host 先持久记账并确认 owner/root/字节哈希，manager 才写同一 payload 原件；完成事件持久化后才发最终确认。外部容量计入父目录及既有条目，创建空原件后复测。Windows 定向 127 项为 109 PASS/18 SKIP，非 root WSL 143 项 PASS；[反例、源码哈希和范围](../../../docs/design/cfd-runtime-binding-proposal.md)。manager stderr、全部写者/客户端计量、完整 grant、root 运行、Task20/25/26 和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 stderr 确认及完成帧顺序增量**：host 对原 owner、序号、字节数和哈希持久扣费及确认后，manager 才检查文件身份/外部容量并追加；完成帧与 stderr 同时就绪时优先处理 native 帧，host 控制仍优先。Windows 定向 221 项为 126 PASS/95 SKIP，非 root WSL 适用定向 187 项 PASS；[反例、失败、源码哈希和限制](../../../docs/design/cfd-runtime-binding-proposal.md)。configured manager 检查/停止客户端、全部 actor/写者、完整 grant、root 运行、Task20/25/26 和统一复核仍 OPEN，**未经独立复核**；Basic Memory MCP 初始化传输失败。
- **2026-11-08 Task20 configured manager 辅助程序准入保护**：独立 `managerHelper` 可绑定配置，但声明不是授权或运行时核验；host 和 manager 均无条件拒绝 configured 执行，身份查询及停止不再默认启动未计量客户端。Windows 定向 262 项为 166 PASS/96 SKIP，非 root WSL 定向 216 项为 215 PASS/1 SKIP；[源码哈希、失败原件与限制](../../../docs/design/cfd-runtime-binding-proposal.md)。原 grant 计费、双向取消、所有调用点、生产 root、Task20/25/26 和统一复核仍 OPEN，**未经独立复核**。Basic Memory MCP 初始化失败；本地 main 任务进度 `projects/indigit-cat/tasks/2026-11-08-task20-stderr-systemctl-0325.md` 已写入并读回。
- **2026-11-08 Task20 维护辅助程序流与预记账截止修复**：每次流读取及日志追加复核原截止；预记账后超时保留费用、不启动目标写入，已开始的写入可能留下字节。Windows 定向 52 项为 38 PASS/14 SKIP、QA 选择器 25 项 PASS，非 root WSL 定向 41 项为 40 PASS/1 SKIP；[反例、误选失败和源码哈希](../../../docs/design/cfd-runtime-binding-proposal.md)。维护 helper 异步取消、configured manager host grant、生产 root、Task20/25/26 和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 日志截止后续候选**：锁内仅接受原 `Deadline` 而非通用回调，避免同一日志锁重入；Windows 定向 55 项为 41 PASS/14 SKIP、QA 选择器 25 项 PASS，非 root WSL 41 项为 40 PASS/1 SKIP，前述 52 项是历史候选。源码及日志哈希见[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)；异步取消与 configured manager grant 尚未接通。
- **2026-11-08 Task20 维护取消与 unit 失败路径后续候选**：活动维护 helper、probe 和私有回复轮询首次取消；日志预记账使用原截止。只有 HELLO 与原身份匹配后才尝试停止，启动器退出不证明 unit/后代清理；停止不明保留未知归属。Windows 定向 63 项为 58 PASS/5 SKIP、QA 选择器 26 PASS；非 root WSL 定向 86 项为 85 PASS/1 SKIP，另有真实管道尾部夹具 12 PASS，原 unit 和停止为模拟。源码、失败原件、哈希及非抢占限制见 `docs\design\cfd-runtime-binding-proposal.md`；configured 门禁、完整 grant、生产 root、Task20/25/26 与统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 host 账本及外部写入截止后续候选**：writer 锁与首个 journal reservation 前复核原截止，已记费用不退款；三类 manager 外部文件在目录打开、最后写入、`fsync` 和关闭后复核截止。Windows 定向 291 项为 237 PASS/54 SKIP，QA 选择器 29 PASS；非 root WSL 定向 113 项为 112 PASS/1 SKIP，root 身份为夹具。反例、候选哈希和非抢占限制见[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)。configured manager helper、双向取消和原 grant 未闭合，门禁不变；生产 root、Task20/25/26、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 私有读取动态取消截止**：原有 exchange 共享不可延长的截止；读取、预记账、队列、接收与完成等待复核首次取消后的较短截止。Windows 定向 368 项为 314 PASS/54 SKIP、QA 选择器 30 PASS；非 root WSL 定向 139 项为 137 PASS/2 SKIP，真实普通 Windows 管道场景重复 10 次 PASS。反例与候选哈希见[设计记录](../../../docs/design/cfd-runtime-binding-proposal.md)。系统调用不可抢占；configured manager helper 记账和取消清理、生产 root、Task20/25/26、科学与统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 native journal 记账候选**：原 journal 与阶段日志共享 native grant、预扣序号及分段；确认后写原段，预扣帧不递归写自身，失败后不得续写；guest 核原段，host 核并计量留存副本。Windows 定向 291 项为 216 PASS/75 SKIP，QA 选择器 33 PASS；此前非 root WSL 定向 71 项为 70 PASS/1 SKIP，另有普通管道夹具 2 PASS。后续 WSL 合并重跑卡在 ext4 journal 等待，无结果；进程随后退出。[候选、失败原件与限制](../../../docs/design/cfd-runtime-binding-proposal.md)。账本自身、全部写者/actor 和清理未闭合，configured 门禁、Task20/25/26、生产 root、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 native 日志清单收紧**：guest 和 host 拒绝未登记文件及子目录；清单在导出前后复核，ready-session snapshot 须保持空；未封存阶段日志保留原原因并明确失败，不发送完成帧。Windows 定向 236 项为 161 PASS/75 SKIP，非 root WSL 定向 88 项为 87 PASS/1 SKIP，QA 选择器 33 PASS；WSL 临时文件位于 tmpfs。[反例、候选哈希及限制](../../../docs/design/cfd-runtime-binding-proposal.md)。离散检查不证明完整写者排除或正增长；configured 门禁、Task20/25/26、生产 root、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 同一 writer 的共享日志账本**：共享锁和状态阻止各视图重复分配及使用陈旧计数超支；提交后异常按持久账本恢复，安全快照校验原 inode、长度和哈希并流式重放。Windows 定向 275 项为 209 PASS/66 SKIP，非 root WSL 定向 198 项为 196 PASS/2 SKIP，完整 QA 文件 38 PASS；[反例、候选哈希和限制](../../../docs/design/cfd-runtime-binding-proposal.md)。此锁不覆盖独立 writer 或跨进程，账本开销、全部写者/helper 及取消清理未闭合；configured 门禁、Task20/25/26、生产 root、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 原截止贯穿恢复与 claim 保留**：日志重放和 writer 重开逐行/逐块核原截止及原件身份，publication 先验哈希；原件检查在锁外轮询控制并在块间检查版本，claim 移动后未确认则保留原件/费用并报未知。Windows 定向 377 项为 320 PASS/57 SKIP，非 root WSL 定向 151 项为 149 PASS/2 SKIP，完整 QA 文件 40 PASS；[反例、误选失败和候选绑定](../../../docs/design/cfd-runtime-binding-proposal.md)。单次 I/O 不可抢占；全部 helper/actor、账本开销、取消清理、生产 root、Task20/25/26、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 wait4 截止与取消缺口**：wait/poll 遵守原动态截止，迟到的已回收 receipt 保留但不报及时成功；Windows 定向 135 项为 107 PASS/28 SKIP，非 root WSL 定向 135 项为 134 PASS/1 SKIP，完整 QA 文件 41 PASS、Windows retained-handle transport 16 PASS。完整 WSL launcher 的 71 个方法仍有 6 个取消失败条目，原 unit 停止未获确认；[反例、历史基线、候选与边界](../../../docs/design/cfd-runtime-binding-proposal.md)。不得把未知写成清理成功；configured 门禁、全部 actor/写者、Task20/25/26、生产 root、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 身份与取消截止后续**：严格校验 unit 属性、PID birth、cgroup 和已计费 query；native seal/直接 cleanup 缺计费 query 时显式阻断。取消截止单帧即触发停止并为停止预留投递时限。Windows 定向 185 项为 172 PASS/13 SKIP，非 root WSL tmpfs 185 项为 184 PASS/1 SKIP，QA 文件 42 PASS；WSL 默认 ext4 `/tmp` 同一选择仍有 1 ERROR，完整 launcher 73 个方法有 5 个取消失败条目。[证据及限制](../../../docs/design/cfd-runtime-binding-proposal.md)；原 unit/后代清理、全部 actor/写者、configured 门禁、Task20/25/26、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 预扣边界后续**：测试分别固定持久预扣完成后与 reservation 前的截止，不用短暂固定时长假设 ext4 I/O；先前 ext4 ERROR 保留。Windows 定向 186 项为 173 PASS/13 SKIP，非 root WSL 默认 ext4 及 tmpfs 均为 185 PASS/1 SKIP；host 取消及 ACK 选择分别为 Windows 111 PASS/10 SKIP、WSL 114 PASS/7 SKIP。完整 launcher 73 个方法仍有 5 个取消失败条目；[候选与边界](../../../docs/design/cfd-runtime-binding-proposal.md)。configured、Task20/25/26、科学和统一复核仍 OPEN，**未经独立复核**；Basic Memory MCP 初始化传输失败。
- **2026-11-08 Task20 未决 stderr 取消通知**：在其他账本状态明确时发送一次原截止帧，保留原预扣、不启动 helper 清理并继续报告未知；helper 未决/活动、发送失败等仍阻断。Windows host 定向 124 项为 114 PASS/10 SKIP、非 root WSL 为 116 PASS/8 SKIP，普通 Windows retained-handle 子进程收到通知重复 10 PASS；完整 WSL launcher 仍有 5 个取消失败条目。[证据及边界](../../../docs/design/cfd-runtime-binding-proposal.md)；configured 门禁、Task20/25/26、生产运行、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-08 Task20 stderr 交接及 cleanup 查询接缝**：原 stderr 预扣持久记账并在交接确认后才能尝试停止；精确只读查询与 native seal 透传接口就绪，真实 inspector/直接 cleanup 仍缺计费 query 并阻断，清理未确认保留未知。Windows 定向 192 项为 144 PASS/48 SKIP、非 root WSL tmpfs 为 189 PASS/3 SKIP，WSL launcher 78 PASS、ext4 四个夹具 4 PASS、Windows QA 42 PASS；unit/helper 为替身，ext4 两个顺序夹具固定时钟。[反例、历史 ext4 失败、候选与边界](../../../docs/design/cfd-runtime-binding-proposal.md)。完整 actor/写者和真实清理未证明，configured 门禁、Task20/25/26、科学和统一复核仍 OPEN，**未经独立复核**；本应用的 Basic Memory MCP 传输失败。
- **2026-11-08 Task20 inspector 首帧与跨帧身份**：检查原 run 的报告 UID、cgroup、时钟以及首帧/originals/reply 的完整一致性，并约束最终计数目标；这不是独立内核身份或清理证明。Windows 定向 273 项为 222 PASS/51 SKIP、非 root WSL tmpfs 为 269 PASS/4 SKIP，WSL launcher 78 PASS、ext4 四夹具 4 PASS、Windows QA 42 PASS；unit/helper 为替身，ext4 两个顺序夹具固定时钟。[反例、历史失败、候选与边界](../../../docs/design/cfd-runtime-binding-proposal.md)。实际计费 query、所有 actor/写者、真实清理、configured 门禁、Task20/25/26、科学和统一复核仍 OPEN，**未经独立复核**。
- **2026-11-07 Task25 unit 所有权修复**：对账户与 unit 先预检，不盲停或重置未证明拥有的 unit；超时、启动不明或非 inactive 时保留资源并明确失败，已完成且 inactive 才继续所属资源清理。请求的 25 秒运行加 5 秒停止宽限不是硬实时保证。旧源码在真实非 root user-systemd 夹具中误停同名 unit；当前源码只观察并保留该夹具，测试再按 InvocationID 清理。Windows 定向 49 项为 41 PASS/8 SKIP，非 root WSL 为 48 PASS/1 SKIP；直接有限 QA selectors 为 9/21 项、89/86 断言，并非完整 grant。当前源码 root probe NOT-RUN、旧 `b004d822…` root PASS 为历史证据；详情见 [摘要](runtime-prerequisites-20261104/task25-runtime-implementation.summary.json)。本增量**未经独立复核**，完整 Task20/25、Task26、部署与科学仍 OPEN。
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

原交接时用户仅允许启动唯一 Ubuntu-24.04 WSL 作项目非提权软件测试；后续单次许可和实际用户态观察以上述记录为准。各次管理员、受保护 registry、挂载/loop 或生产作业许可不得互相复用；本次 root 传输观察的单次许可已消费，任何后续 root 探针须另获适用许可。以前G3单次管理员链接测试已消耗，不可复用。未知guest作业不探测、不自动恢复。不得降低冻结门槛、禁用失败断言或将科学阻塞涂成已完成。
