# Copilot 接手入口：Three.js / Qt 未完成工程

本目录随 GitHub 分支 **handoff/copilot-three-qt-20261104** 交付，仓库为 [leopold1989/indigit-cat](https://github.com/leopold1989/indigit-cat)。用户已授权本次整理、提交和推送；main 不在本次写入范围。原 Codex 工程目标保持暂停，Copilot 被用户启动后接任唯一执行协调者。

这是可继续开发的 **WIP 交接候选**，不是完成或发布验收。源码基底为 0b3cab9964d7afb35cd43d32b2f2fa466ce40136；分支保存108个当前任务源码文件的差异、12个独立Task8候选文件及必要证据。历史HTTP通过和源码复核不等于完整UI或科学验收。

## 当前Windows运行前置补充（2026-11-04）

两份全量矩阵原件、Task15两份运行切片、工具身份及最初 grant/lease 申请见 [runtime-prerequisites-20261104](runtime-prerequisites-20261104/README.md)。其中最初 HOLD 与旧时间门是历史登记，后续修订和每次独立签发见 [LATEST](LATEST.md)，不能沿用旧许可。

**2026-11-05 当前进度：Task15 happy 与独立 failure 均已完整 PASS**。happy 第 16 次运行候选 `2beca4f6`，failure 单次运行候选 `ffc6466d`；两次浏览器、Python 校验器、外层退出均为 0，清理确认，无自动重试。[happy 摘要](runtime-prerequisites-20261104/task15-happy-run16.summary.json) 和 [failure 摘要](runtime-prerequisites-20261104/task15-failure-run1.summary.json) 绑定各自原件哈希，原件保留在执行机、未随摘要打包。两次均覆盖 157 行 / 376 领域义务、613 次 cadence distinct 和 9 个真实下载事件；分别有 201/203 张截图，不代表全部已人工检查。[happy 限定视觉复核](../../../docs/reviews/task15-happy-run16-evidence-review.md) 已批准，保留一项 P3 提示遮挡。[EXEC-REV-016](../../../docs/requirements/prd-revision-drafts/EXEC-REV-016-task15-separate-failure-admission-draft.md) 的独立 case 准入及单次签发保护已实现、源码复核，并在用户明确许可下实际运行 failure。**Task15 最终跨家族门禁仍待用户手动启动**，不是整项独立验收完成；科学状态仍 `unvalidated`、**未经独立复核**；Task20/25/26 权限边界不变。

## 1. 拉取后先做什么

**Task8 当前工程结果（2026-11-05）**：装配修复和机器门修复已完成。
固定 LLVM 23.1.3 的**全仓 format-check exit 0**，完整 adapter suite **71/71 PASS**，
准入/清理回归 **58/58 PASS**；独立新目录重新构建 Qt/CLI/worker 等 10 个目标，
**11/11 定向 CTest**、原生 recording-format 检查和新 source-bound Task8 happy/failure 均 PASS。
[当前机器门摘要](runtime-prerequisites-20261104/task8-machine-gates.summary.json) /
[复核及声明边界](../../../docs/reviews/task8-r3-engineering-review.md)。
R3 的 Save PNG+JSON / Cancel / 返回 / 关闭补充与 8 张人工查看保留为原候选证据；
当前 69 captures 已自动核验，但没有冒称重新人工查看或重做交互。
[R3 历史摘要](runtime-prerequisites-20261104/task8-r3.summary.json) 中的格式/完整 suite 失败不改写。
**工程执行完成不等于独立验收**：R3 `APPROVE_SOURCE` 是同家族限定源码结论，
本次机器门差异仅协调者自检；最终跨家族源码/证据/视觉复核按用户决定留待手动启动。
Task8 整体验收仍 OPEN，Task16/17 的验收前置尚未关闭；原失败、overlay 与科学状态保留。

**Task16 已开始源码增量（2026-11-05，非整体验收）**：按用户“如果能进行 task16/17 则开始”的授权，
先消费现有 Task8 工程产物，不豁免其最终独立复核。已修复异步加载期间准入哈希与原始缓冲区可变的问题，
并接入 Task8 `studioVerifiedAssemblyManifest` 的名义域几何证书：校验装配/材料身份、
证书来源/范围/状态及数据结构；保留原始 `PASS/FAIL/UNKNOWN`，科学状态仍 `blocked`，
`solverReady/mapEligible=false`。只读旧原件，不改写 Task8 结果；本次没有修改 renderer、求解器或实验时间。
[源码增量摘要](runtime-prerequisites-20261104/task16-source-start.summary.json) 记录 34 项定向原生数据检查、
16 项入口回归、TypeScript 编译及初次失败。当时真实浏览器逐工具、Qt 配对截面/坐标、PNG 交互和中央
`three-qa -Task 16` happy/failure 尚未执行；候选 `2cbc726c` 后获下述跨家族源码复核，Task16 整项仍 OPEN，
Task17 尚未启动。旧浏览器脚本包含历史固定身份与私有路径，不能直接当本候选验收入口。

**Task16 复核处置（2026-11-05）**：已接收用户提供的 DeepSeek 报告，原结论为候选 `2cbc726c`
的限定 `APPROVE_SOURCE`，附两项 Low。**用户于 2026-11-05 明确确认外部 DeepSeek 与 Copilot
属于跨家族复核**；据此登记原候选的跨家族源码复核事实。报告的具体型号/effort
未确认是路由核验缺口，不是否认跨家族事实的依据；不自动改变实际配置或追认 `max` 为允许值。原文与哈希保存在
[复核及修复摘要](runtime-prerequisites-20261104/task16-review-fix.summary.json)，不将该批准移用到修复后候选。
已补齐 engine `[0,720]` / hood `[0,65]` 的 witness 角度检查和 PASS 的正候选数/正认证单元数要求；
不要求 PASS 的组件名非空，也不限制 hood 认证单元数小于候选数。修复后 50 项选定检查和
16 项入口回归通过，TypeScript 检查通过；50 项包含人工变异反例及边界，不是 50 份真实生产者证据。
实际名义域证书覆盖仅 **i4 nominal PASS**；verified FAIL/UNKNOWN、EV 未取得真实生产者覆盖，
合成 FAIL/UNKNOWN 只说明读取语义。旧完整 integration 的输入缺口与浏览器/Qt/PNG 未运行状态保持。
两项 Low 已按“修代码 / 收窄证据声明”处置，修复差异尚未重新独立复核；Task16 仍 OPEN，
Task17 未启动，科学状态不变。

**当前验收判断及后续推进（2026-11-05）**：Task8 工程机器门已通过，但本次 DeepSeek 报告只覆盖
Task16 的 `2cbc726c`，不能移用为 Task8 整体复核；Task8 整体验收仍 OPEN。Task16 本轮接通已有原件的
独立路径，53 项选定契约检查通过：当前 TS 将同源几何变换后的 **114000 个三角角点**
与 Task8 保留的 Qt 实际提交坐标逐项精确比较，且两端 canonical 坐标原件字节一致；
两份真实 legacy `UNKNOWN`（long-rod/missing）保留语义，缺失机构仍明确 unavailable。
这不是新 Qt/浏览器运行，也不补齐真实 verified FAIL/UNKNOWN 或 EV 证据。
[本轮输入/证据与状态摘要](runtime-prerequisites-20261104/task16-qt-contract.summary.json)。
上述 Qt 契约增量交付时，中央适配仍 `NOT_IMPLEMENTED`、实际浏览器与 PNG 交互未执行；
后续当前结果见下一段，不能将这份旧摘要当作新运行。Task17 不抢跑依赖。
历史摘要和报告不改写，本轮声明以后续摘要为准。

**Task16 中央 QA / 当前真实页面增量已交付（2026-11-05 至 2026-11-06）**：
`three-qa` 现已注册 Task16 happy/failure 与专用适配器，使用当前编译的 shipping `index/main`、
独占进程 Job、公共 Node/CDP 驱动和固定 Chrome 身份；不再依赖旧浏览器脚本的私有路径。
当前源绑定的两个原生 exporter 已新构建并实际导出 A/B，Qt 的六份 canonical 原件和启动身份
只读复用、逐字节核对，**没有重跑 Qt 或 Task15，也没有创建物理实验**。
真实入口发现并修复 `display-loader` 不接受 Task8 新批次材料/装配标识导致 HTTP 503 的问题：
保留完整只读诊断标识；旧包完全无这些字段时明确为 `null`，部分字段缺失则拒绝，不产生科学认证。
最终 happy **45 项浏览器断言 / 5 张自动截图**、failure **38 项 / 6 张**均 PASS，
包括分组、预设、线框、双向剖切、热点测距、爆炸、A/B 涂装、六相机、真实 PNG/JSON 下载，
以及未知组件、非数值变换、错哈希、缺失资产、离线时保留上一有效场景；端口、进程及 profile 清理确认。
[当前源码、命令、原件哈希与失败历史摘要](runtime-prerequisites-20261104/task16-central-browser.summary.json)。
登记 `IMPLEMENTED` 只表示中央入口交付；报告明确 `wholeTaskAcceptance=false`。
2026-11-06 新增当前 shipping 页面画布 ray-pick：关闭屏幕热点捷径后，公共 CDP 实际派发鼠标按下/释放至原生车身三角面投影位置，由射线拾取选择原生表面锚点；
47 项浏览器断言、75 项外层断言、5 张截图均 PASS，浏览器及服务清理确认。
[画布拾取运行摘要](runtime-prerequisites-20261104/task16-canvas-raypick.summary.json)。
**Task16 整体验收仍 OPEN**：截至该次画布拾取，非零已提交原生功率流尚未验证（后续有限运行见下段）；
完整 Qt/Three 配对截面和真实 verified FAIL/UNKNOWN/EV 生产者证据仍未闭合。
用户报告整体跨家族复核已完成，但未提供报告/结论或候选绑定；且本次画布拾取测试差异发生在该复核之后，
因此不能把该复核声明扩展到当前差异或据此关闭验收门。
新 ray-pick 运行的自动截图未做独立人工图像复核；无 native service 的错误提示是本次
只读检查范围的真实状态。Task8/16 整体验收保持 OPEN，Task17 仍阻塞；科学状态不变。

**2026-11-07 Task16 原生功率有限增量**：显示只读取所选已提交步、所选 A/B 侧的唯一
`sourcePowerW`；缺失、重复、单位错误或非有限值明确 unavailable，不再误选其他 W 量。功率箭头标注为
示意，不是传动拓扑或燃油/电池输入；首次收到样本时会清除“尚无样本”的旧提示。
一个假设的 legacy 电动车运行实际提交 31 个样本，step 0 为 0 W、step 30 为 88.50596993785989 W；
shipping 页面通过 63 项断言，覆盖非零值、零值回放、B 侧缺失、切换恢复与清除。
本轮采用会话专用 loopback CDP 适配器，不是中央 `three-qa` grant 运行；先前管道握手、
适配器启动和静态车道断言失败均保留。33 项定向软件检查通过；负功率方向是合成测试，未声称真实回收。
[源码与原件绑定、清理和限制](runtime-prerequisites-20261104/task16-native-power.summary.json)。
仅限此假设运行与页面交互，未重建 C++，不闭合完整 Qt/Three 配对截面、真实机构 FAIL/UNKNOWN/EV
生产者、Task8/16 整体或科学验收；本增量**未经独立复核**，按用户要求留待统一复核。

**2026-11-07 Task16 双车原生功率有限检查**：一个假设的 legacy 电动车配对运行仅改变
CdA（A 0.4、B 0.9 m²），两侧原生配置读回匹配，151 个提交样本的首步均为 0 W，末步
A 为 442.5291680459608 W、B 为 442.52825677953314 W。当前 shipping 页面 70 项断言通过，
覆盖各侧独立功率、锚点和零值回放；界面操作后原生状态和工件引用不变。单车缺 B 侧及无原生运行的
happy/failure 页面也分别执行；[输入、原件哈希、失败恢复和限制](runtime-prerequisites-20261104/task16-paired-power.summary.json)。
结果仅属一个假设软件场景，不是实车对比或科学验证；会话专用 loopback CDP 不是中央 grant，
未重建 C++，Task8/16 整体与统一独立复核仍 OPEN。

**2026-11-07 Task16 剖切/爆炸互斥增量**：对照 Qt 主视图源码，Three 工作台启用爆炸时清除
A/B 剖切，启用剖切时还原 A/B 装配位置；控件同步并说明互斥，错误输入不改变上次有效状态。
无原生运行的 shipping 页面 happy/failure 分别核对 57/43 项；一个假设双车原生运行的页面
核对 85 项，包括模式切换时保留所选原生功率。会话 loopback CDP 非中央 grant；Qt 与 C++ 未重跑。
该候选当时保留爆炸时的原始坐标测距和功率示意，Qt 相应操作会清除测距并关闭功率；
Qt 剖切时启用的结构视图也不能简单等同 Three 线框，故不宣称全部交互一致。
[源码绑定、原件和限制](runtime-prerequisites-20261104/task16-section-mutex.summary.json)。
本增量**未经独立复核**；完整 Qt/Three 配对截面、Task8/16 整体和科学验收仍未关闭。

**2026-11-07 Task16 原生结构显隐增量**：原生生产者默认隐藏的发动机、传动及悬架批次，
此前只切换父分组无法显示；现保持原始包和初始有效可见性不变，并允许显隐、热点及启用剖切时
显示可分离内部组件。合并组件仍跟随其归属组，不自动改变其他组。A/B 实际原生包各 3284 批次
完成有效可见性回放，shipping 页面 happy/failure 分别核对 71/43 项并确认清理；38 项定向软件检查通过。
现有 Qt 主窗口程序另实际运行并捕获 `X ≥ 0.8 m` 截面。因 Qt/Three 场景、传动状态、相机和布局
不同，两图只支持有限截面语义观察，**不是完整配对或像素一致性验收**。
[候选、原件哈希、历史失败与限制](runtime-prerequisites-20261104/task16-structure-visibility.summary.json)。
会话 loopback CDP 不是中央 grant，本增量**未经独立复核**；Task8/16 整体、Task17 前置和科学状态不变。

**2026-11-07 Task16 真实机构状态补充**：非 root WSL 编译并运行实际机构测试生产者，
生成长连杆非名义 `FAIL/UNKNOWN` 与缺失机构 `UNKNOWN/UNKNOWN` 原件；当前 TypeScript
还回放了绑定历史 Qt 回执的真实 electric-bay 和缺失机构侧车，校验源指纹、身份与错误哈希拒绝。
长连杆拒绝不是名义域碰撞证书；EV 侧车显示 `instantiated=false`，不构成电驱模型验证。
[原件、编译告警与限制](runtime-prerequisites-20261104/task16-mechanism-variants.summary.json)。
这是有限软件证据而非新 Qt/浏览器验收；固定 Windows 构建和格式门未运行，**未经独立复核**，
Task8/16、Task17 前置及科学状态仍未关闭。

**2026-11-07 Task16 爆炸/测距交互增量**：开启爆炸时清除 A/B 测距并关闭功率示意；
在爆炸画面重新选点会恢复组装视图，测距仍使用原始车体坐标，功率须重新明确开启。
实际 shipping 页面覆盖无原生运行、单车和假设双车，并在爆炸状态下以真实画布射线拾取；
会话浏览器非中央 grant，复用已绑定的旧原生 worker，未重跑 Qt 或完整参考构建。
[候选、原件和限制](runtime-prerequisites-20261104/task16-explosion-measurement.summary.json)。
此增量**未经独立复核**，不关闭 Qt/Three 完整配对、Task8/16 或科学验收。

**2026-11-07 Task16 同包剖切前置**：对保留的真实原生显示包做 CPU 回放，A/B 的外观
manifest 不同但几何、装配与原生状态相同；在双侧、两种刚体姿态、三轴及正反保留侧下，
每个场景检查全部 227212 个原生顶点的裁剪半空间，并检查可见三角面截线和源包不变性。
一项集成测试和 15 项相关回归通过。[候选、原件和限制](runtime-prerequisites-20261104/task16-native-section-replay.summary.json)。
这不是 Qt 或 WebGL 实机配对截图，不将 CPU 算术差当成图形/科学精度；本增量**未经独立复核**，
Task8/16 整体、Task17 前置和科学状态仍未关闭。

**Task20 本地测试入口修复（2026-11-05，非 runtime 验收）**：
默认相对证据根目录导致 Task20 准备包绝对路径准入、子进程 cwd 和同父发布检查失败；
现将共享测试根目录先解析为绝对路径，输出绑定测试复用同一入口，并新增两项回归。
另修正两项测试对旧诊断文字的预期，核对当前更早的缺失能力原件门；保留 exit3、
零启动、原文件和累计历史不变的断言，生产准入逻辑未改。
初始候选63项定向检查 PASS；其完整本地 Python 软件检查为 **470 项运行，465 PASS、5 SKIP**，
失败日志保留，且不代表当前源码全套结果。[源码绑定与运行摘要](runtime-prerequisites-20261104/task20-local-path-regression.summary.json)。
现有源码已含 owned exchange 原生授权复查、活协调者封存和退出后只读观察路径；
旧 Task20 SOURCE_NOT_READY 原件是历史候选，不据此重复建设，也不因本次软件通过将其改写。
用户随后明确允许启动唯一 Ubuntu-24.04 WSL 作非提权软件测试；初始51项运行有4 errors、1 skip，原失败保留。平台路径和事务测试替身修复后，相关26项在 Windows/WSL 通过；再补非法路径拒绝、已有目标不覆盖及生产 Linux 发布仍拒绝的4项回归，当前30项在两端均通过。前述470项是此前候选的历史运行，不是当前源码的全套重跑。最新源码/日志哈希见摘要。
Task20 整体仍未验收，runtime/science 仍 blocked；未执行管理员、systemd、挂载、受保护registry写入或 CFD。空目标测试替身不证明原子无覆盖能力。
修订候选43项定向检查在Windows/WSL均PASS（新增 Linux 继承 `LOCALAPPDATA` 的合成根回归）；跨家族执行时完整Windows Python软件套件**498项：首跑493 PASS、1 FAIL、4 SKIP；第二次494 PASS、4 SKIP**。失败为 `test_task20_transport_tail` 的顺序依赖，隔离单测重跑PASS，第二次整套也PASS；仍不能宣称整套稳定全绿，按 flaky/order-sensitive 记录。完整WSL Python套件**490项：53 errors、4 failures、10 skips**：17项在fixture setup因角色/路径合同拒绝，31项因注册的Windows retained-handle观察合同阻断，另有2项拒绝非当前C: package身份、1项缺 `_winapi`、1项缺 `SystemRoot`，以及1项Linux生产atomic no-replace按设计fail-closed；4个FAIL是LF/CRLF期望不一致。以上是traceback分类，不证明统一根因或Linux运行支持；未为此放宽生产逻辑。完整运行日志及逐组解释见摘要；本地Python套件不等同Qt/CTest或runtime证明。
Basic Memory 中记录的 DeepSeek 复核对上一候选给出 `APPROVE_SOURCE`，仅限 Task20 测试/夹具增量，并列出4项 Low 发现。已补生产事务已有目标拒绝回归、Windows `LOCALAPPDATA` 必需断言、精确 `unvalidated` 质量状态断言，并拆分 Task20 复核包。2026-11-06 follow-up 独立复核结论为 **APPROVE_WITH_FINDINGS**（仅测试/夹具增量）；复核记录见共享 Basic Memory 的 `projects/indigit-cat/reviews/2026-11-05-task20-review-followup.md` 与 `task20-full-review.md`。
2026-11-06 已实际运行 Task20 central 软件 QA：happy/failure 均 PASS（happy 58 条断言、failure 31 条断言；receipt/context 绑定见 [Task20 software QA summary](runtime-prerequisites-20261104/task20-software-qa.summary.json)）。但 QA receipt 明确 `fullTask20=false`、`runtimeReady=false`、`applyReady=false`、`actualRuntimeProof=false`；`task20_execution.py:242` 仍写 `allNativeTransportAndUnitActors=False`，阻止最终 native actor 计量。WSL DynamicUser 与临时 ext4 loop 能力探针 PASS（[probe summary](runtime-prerequisites-20261104/task25-capability-probe.summary.json)），管理员能力已确认（High token），但受保护 registry/部署仍未执行：Task20 source-ready 未关闭，Task25 尚无实现/QA/registry 包；**Task20/25 整体、runtime、部署仍未验收**。
2026-11-06 Task25 finite protected-runtime 的**修复前历史候选**曾在 WSL root 完成 owned ext4 image/loop、root-private registry、DynamicUser 与限额回读；旧 probe PASS 仅绑定 [历史摘要](runtime-prerequisites-20261104/task25-runtime-implementation.summary.json)中的旧源码哈希，不能覆盖当前源码。跨家族执行彼时的候选（`task25_runtime.py` SHA256 `b0192fa7…`、tests `aa2ffaf1…`）的 root probe 曾 **PASS**：owned image/loop、synthetic registry、DynamicUser uid 62791、cgroup limits、cleanup/registry rollback 均成功；证据 `.omo/evidence/task25-cross-family-20261106/probe-synthetic-marker.json`（SHA256 `f38439d9…`）。Windows 20 项中 18 PASS/2 SKIP，非 root WSL 20 项中 19 PASS/1 SKIP。synthetic registry entry 含 `authorityKind=synthetic-capability-probe`，但仍不是 Task20 真实 package/approval authority；`fullTask25=false`、`runtimeReady=false`、`sourceReady=false`，完整 Task25 QA/部署仍 OPEN。
2026-11-06 新增 Task20 service-observer 适配器：[`tools/cfd/task20_service_observer.py`](../../../tools/cfd/task20_service_observer.py) 让一个 pre-existing service process 持有单个 `ObserverContext`，支持 bind/observe/retained-parent/abort/close，并拒绝 JSON/copy/pickle 权限；4 项 contract tests PASS。它仍 **未接入 HTTP/MCP transport**，也未产生 all-native actor counters；源码仍 non-source-ready。见 [service observer summary](runtime-prerequisites-20261104/task20-service-observer.summary.json)。

**2026-11-06 后续开发（以 `b134839a` 为基底）**：已消费 main 中的 QTP-0335 指针对照、
Task20 transport CPU scope 和 Task25 mounted-file 增量，未把源码提交当作整体验收。
本轮继续修复 Task25 的有限文件限额证明：要求 soft/hard 限额一致、写至边界、额外一字节必须返回
`EFBIG` 且文件大小不变；路径正确引用，已有文件不覆盖。另修复中央软件 QA 选择器遗漏测试类名、
实际无法加载测试的问题。Windows 32 项为 27 PASS/5 SKIP，非 root WSL 32 项为 31 PASS/1 SKIP；
三项新 Linux 测试是真实普通临时文件/子进程检查，不是 ext4/DynamicUser 证据。
有限 happy/failure 选择器直接执行为 9/8 项、83/19 断言，不代表新 central grant 运行。
当时 `2cf1987f` 源码的 root probe **NOT-RUN**；先前唯一许可的失败原件保留，不自动重用许可。
[当前源码绑定与限制](runtime-prerequisites-20261104/task25-runtime-implementation.summary.json)。
统一独立复核仍待进行；Task20/25 整体、Task26、部署与科学状态均不因此关闭。

**2026-11-07 Task25 有界 root 探针**：用户授权后，修复 DynamicUser 对专属挂载盘的权限交接，
并在单次 Ubuntu-24.04 WSL 运行中实测 64 MiB image/loop/mount、私有 synthetic registry、
动态 UID 64374、256 MiB/100% CPU/16 tasks/64 NOFILE，以及单文件 8 MiB 边界和 `EFBIG`。
registry 回滚、原 unit 停止及本次 image/loop 清理通过独立只读核对；旧失败原件未改。
[源码绑定、原件哈希、软件检查与范围](runtime-prerequisites-20261104/task25-runtime-implementation.summary.json)。
这是有限能力探针，不证明全 writer 容量/目录/计费、生产授权或完整 Task25；
Task20/25 整体、部署、科学与最终独立复核仍 OPEN。

**2026-11-07 Task20 原生计量门禁**：旧代码可仅凭 stage 自报角色和数字把
`allNativeTransportAndUnitActors` 标为 true，但真实 stage/finished 生产链没有输出这些字段，
角色标签和数值本身也不是内核来源及完整进程集合的证明。现保持 false 并列出缺失项；
伪造字段、非有限值与最终计量拒绝路径已做软件回归。真正的跨 WSL 启动/inspection
客户端生命周期及最终 CPU 计量生产者仍缺失，source-ready 和 Task20 整体不关闭。

**2026-11-07 Task20 原件读取保护与用户态观察**：最终资源读取不再将缺失 OOM
字段默认为零，重复或无效的 cgroup/CPU/内存计数字段明确拒绝；既有 all-native 门仍保持关闭。
读取前后核对 boot、inode 和空状态，但不能证明整个读取期间没有短暂活动者。
Windows 54 项、非 root WSL 26 项定向软件检查及 Windows QA 适配器 5 项通过，
新增拒绝用例经 QA 入口执行 126 次断言调用；模拟文件不代表内核运行证明。
一次非 root `systemd-run --user --pipe --wait` 观察中，
服务属于专属 slice 而客户端位于 `/sys/fs/cgroup/non-systemd`。另一次非 root
直接父进程 `wait4` 得到客户端退出 CPU，但父观察进程的最终 CPU 仍缺失，且不代表生产调用链；
活动共享组的 Linux/UNC 格式对照也不是最终资源账。具体观察、清理和跨 boot
限制见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。
新 root 传输探针许可尚未确认，Task20/25、部署和科学验收仍 OPEN，统一独立复核待做。

**2026-11-07 Task20 隔离与租约修复**：非 root 临时文件观察表明，Landlock 不约束隔离前
已存在的线程或可写文件描述符，且仅靠 Landlock 不能排除 `fallocate` 缩短文件。
现于隔离前拒绝这些线程和未声明可写句柄，再启动租约读取线程；保留 bootstrap 已缓冲的控制帧，
在准备、快照和启动前检查取消、租约与原截止时间。最终目录大小仅作为当前观察，
不再假报单调增长或累计正向字节；全写者与全 native transport 计量门均保持关闭。
Windows 定向 85 项中 81 PASS/4 Linux 内核项 SKIP；非 root WSL 定向 71 项 PASS，
其中 4 项实际执行内核隔离检查。新软件检查经中央断言入口执行 18 项、104 次断言，
不是新的完整 Task20 grant 运行；先前较宽 WSL 测试的 5 个错误仍保留。
原始观察、源码和日志哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。
本增量**未经独立复核**；真实 all-writer 历史、transport 身份与最终计数、Task20/25 整体、
部署和科学验收仍 OPEN。

**2026-11-07 Task20 直接子进程计量增量**：管理器现独占回收其启动的 `systemd-run`
直接子进程，在原截止时间内绑定出生身份、pidfd 和固定程序哈希，并将实际 `wait4` 结果写入
受保护原件；丢失回收权时明确失败，新增字节仍计入原有日志 grant。非 root WSL 的唯一短时
user-systemd 服务探针实测该观察并确认服务释放；这不是 root 生产调用链。
Windows 定向 106 项为 94 PASS/12 Linux 项 SKIP，WSL 定向 56 项 PASS；详细范围与
失败历史见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。这只是一个子进程的
观察，不能直接与 aggregate CPU 相加，也不覆盖 host 启动、inspection 或全部 actor。
两项完整覆盖门仍为 false；本增量**未经独立复核**，Task20/25 整体、部署与科学验收仍 OPEN。

**2026-11-07 Task20 退出后管道尾部修复**：启动器已经退出但 stdout 内核管道仍可读时，
管理器继续处理已有帧，而不是仅凭用户态缓冲区为空提前结束；缺少完成帧的 EOF 明确拒绝。
非 root WSL 已实测退出后未读管道及 EOF，管理器完整交互仍为软件夹具。
Windows 定向 111 项为 97 PASS/14 Linux 项 SKIP，WSL 定向 60 项 PASS；原候选反例和
源码绑定见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。这不证明晚于检查才到达的帧、
root runtime 或完整计量，本增量**未经独立复核**。

**2026-11-07 Task20 stderr EOF 修复**：启动器仍活动时若 stderr 已关闭，
管理器收到 EOF 后不再将该描述符加入 `select`，避免空读循环耗尽 CPU；
stdout、租约与原截止时间仍按既有协议处理。真实非 root 子进程确认 EOF 会持续可读，
管理器交互仍为夹具，并检查非空 stderr 的预记账、写入及超额拒绝。Windows 定向
115 项为 100 PASS/15 Linux 项 SKIP，WSL 定向 64 项 PASS；
详细原件见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。
本增量**未经独立复核**，不改变各项 runtime 和科学门禁。

**2026-11-07 Task20 完成帧后的启动器尾部修复**：管理器先排空并预记账
完成帧之后的 stderr，拒绝额外 stdout，再发送完成帧；分片控制帧、阻塞的预记账
和完成帧发送均使用原租约/截止时间，较大管道帧分块写入。非 root WSL 实际执行
管理器事件循环、普通子进程和管道，受保护配置、unit 身份及存储边界仍为夹具。
Windows 定向 167 项为 145 PASS/22 SKIP，WSL 定向 76 项 PASS；
中央断言入口选定 8 项、135 次断言，不是完整 QA grant。反例、失败历史、
哈希和范围见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。
root transport 探针尚无本次具体许可，受保护 runtime 未运行；
本增量**未经独立复核**，Task20/25、Task26、部署和科学验收仍 OPEN。

**2026-11-07 Task20 维护探针管道修复**：维护阶段现并行处理分片 stdout 和 stderr，
在报告后排空尾部并拒绝额外输出；沿用原日志配额、截止时间及停止期限。
畸形报告和等待超时明确失败，保留原 owner。非 root WSL 使用真实普通子进程和 pipe，
但路径映射、systemd、unit 身份及受保护存储为夹具。Windows 定向 95 项为
65 PASS/30 SKIP，WSL 定向 30 项 PASS；中央断言入口选定 2 项、38 次断言，
不是完整 QA grant。反例、失败历史和哈希见[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。
本增量**未经独立复核**，不改变 Task20/25、Task26、部署及科学验收状态。

**2026-11-07 Task20 HELLO 启动管道修复**：管理器等待分片 HELLO 时并行读取
stderr，沿用原日志 grant、先预记账再落盘，并在 stderr EOF 后移出选择集。
非 root WSL 使用真实普通子进程和 pipe；受保护配置、unit 身份及存储仍为夹具。
Windows 定向 78 项为 46 PASS/32 SKIP，WSL 定向 60 项 PASS；中央断言入口执行
4 项、30 次断言，不是完整 QA grant。反例和哈希见
[设计补充](../../../docs/design/cfd-runtime-binding-proposal.md)。HELLO 前的 host 取消
与真实 root transport 尚未验证；本增量**未经独立复核**，不关闭各项完整验收。

**2026-11-07 Task20 HELLO 前取消增量**：管理器在等待 HELLO 时消费原 host
控制帧，对已缓冲或分片的取消保持原 owner 和不延长的截止时间；未知原 unit
身份时，强制停止启动客户端仍报告 UNKNOWN，不冒称 unit 已清理。非 root WSL
真实 pipe 和普通子进程检查通过；Windows 定向 88 项为 52 PASS/36 SKIP，
WSL 定向 70 项 PASS，中央断言入口选定 6 项、57 次断言，不是完整 QA grant。
[反例、边界及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
阻塞 host 输出和 HELLO 后其他阶段仍未由本增量解决，统一复核和完整验收仍 OPEN。

**2026-11-07 Task20 root binding 阶段取消与停止增量**：管理器在等待绑定时同时
读取 host 控制和 stderr；原 owner 的完整或分片取消不延长原截止。只有 HELLO 与实际
观察身份一致后，失败路径才尝试一次停止该原 unit；身份不匹配不猜测清理，尾部排空失败也不将
启动客户端已退出当作 unit 已停止的证明。非 root WSL 实际执行普通子进程和 pipe，
受保护配置、unit、handover 及存储仍是夹具。Windows 定向 85 项为 58 PASS/27 SKIP；
WSL 适用定向 73 项 PASS。先前更宽 WSL 同组运行 85 项有 6 个 Windows 专用路径/模块错误，
失败保留，不能写成全平台通过；中央断言入口执行 9 项、94 次断言，不是完整 QA grant。
[原候选反例、边界及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
root transport 探针尚未取得本次具体许可，未执行。本增量**未经独立复核**，完整验收仍 OPEN。

**2026-11-07 Task20 运行期分片帧增量**：管理器在 host/native 半帧期间继续处理
stderr、租约与取消；完整帧按 1 MiB 上限分别检查，相邻帧合并读取不误判超限。
非 root WSL 使用普通子进程和真实管道，受保护配置、unit、handover 及存储仍为夹具。
Windows 定向 89 项为 50 PASS/39 SKIP；WSL 对应定向 89 项 PASS；中央断言入口
选定 4 项、32 次断言，不是完整 QA grant。[反例、边界及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
阻塞写入、持久化及最终 ACK 的完整租约生命周期未由本增量证明。root transport
未获本次具体许可、未执行；本增量**未经独立复核**，完整验收仍 OPEN。

**2026-11-07 Task20 活动期写入限时增量**：host 事件/日志预记账和 native 控制/solver
ACK 的写入期限取原截止、最近已观察租约与已观察取消截止的较早者；受阻写入失败关闭，
不保证阻塞期间能消费新租约或取消。Windows 定向 98 项为 54 PASS/44 SKIP，
非 root WSL 适用定向 94 项 PASS；真实 pipe 测试使用普通子进程，受保护配置和停止仍是夹具。
[反例及限制](../../../docs/design/cfd-runtime-binding-proposal.md)；`fsync`、最终 ACK、
root transport 和统一独立复核仍 OPEN。

**2026-11-07 Task20 最终 ACK 租约增量**：Windows host 在 native 完成后持续发送原
租约直至收到管理器完成帧；管理器的最终预记账、完成帧及 ACK 等待受原截止、最近已观察
租约和取消截止约束。活动期、启动器尾部和最终 ACK 阶段均拒绝在校验期间已过期的续租。
Windows 定向 124 项为 68 PASS/56 SKIP；非 root WSL 适用定向 106 项 PASS；
真实管道和普通子进程检查的保护配置、unit、停止及存储仍为夹具。持久化无法中途打断，
超期返回后不会发布管理器完成帧；这不是硬实时保证。中央断言入口选定 1 项、313 次断言，
不是完整 QA grant。[反例、失败历史及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
root transport 未获本次具体许可，完整计量和统一独立复核仍 OPEN，本增量**未经独立复核**。

**2026-11-07 Task20 native 租约不可复活增量**：native 在刷新租约前检查原截止、
已观察取消和前一租约；预检及运行期均不能让已失效的租约因迟到帧或校验耗时重新有效。
Windows 定向 185 项为 123 PASS/62 SKIP；非 root WSL 适用定向 163 项 PASS，
其中迟到和及时续租各以真实普通 pipe 连续执行 3 次。中央断言入口选定 5 项、
39 次断言调用，不是完整 QA grant；受保护配置和 unit 仍为夹具。
[父候选反例、失败历史及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
root transport 未获本次具体许可，完整计量和统一独立复核仍 OPEN，本增量**未经独立复核**。

**2026-11-07 Task20 solver ACK 等待增量**：等待不超过剩余原租约、原 session、
已预留 solver 截止及原固定 ACK 窗口；已观察的取消或控制读取失败会唤醒等待，
及时续租不会延长固定 ACK 窗口。ACK 校验完成后再次检查期限与取消。
Windows 定向 193 项为 124 PASS/69 SKIP，非 root WSL 适用定向 171 项 PASS；
七项真实普通 pipe 检查各重复 3 次，slot 持久化和受保护身份仍为夹具。
[父候选反例、边界及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
root transport 与完整计量仍 OPEN，本增量**未经独立复核**。

**2026-11-07 Task20 solver ACK 单次消费增量**：原单一 slot 的 ACK 被消费后，
后续重复 ACK 仍会使 native 控制读取失败并令租约无效；排队中重复同样拒绝。
Windows 定向 196 项为 126 PASS/70 SKIP，非 root WSL 适用定向 174 项 PASS；
真实普通 pipe 重放检查重复 5 次，受保护身份和 slot 持久化仍为夹具。
[父候选反例及哈希](../../../docs/design/cfd-runtime-binding-proposal.md)；
root transport 与完整计量仍 OPEN，本增量**未经独立复核**。

**2026-11-07 Task20 wait4 计量范围增量**：真实非 root 进程检查证实，wait4 可包含
已等待回收的后代 CPU，而执行文件和 cgroup 仅在绑定时采样；收据现明确标注范围，
并保留执行文件/cgroup 连续性及 CPU 重叠缺口。Windows 定向 118 项为 60 PASS/58 SKIP，
非 root WSL 118 项 PASS；用户级临时 unit 的当前收据和清理也已观察，生产 root 未运行。
[证据和限制](../../../docs/design/cfd-runtime-binding-proposal.md)；这不完成所有 actor
计量，两项覆盖门和统一独立复核仍 OPEN，本增量**未经独立复核**。

**2026-11-07 Task25 unit 所有权修复**：旧候选在真实非 root user-systemd 夹具中
错误停止同名活动 unit 并报告清理成功。现先拒绝已存在的账户/unit，不对未证明归属的
unit 执行 stop/reset；启动结果或停止状态不明时保留镜像、挂载和 loop，明确失败，
超时后即使看到 inactive 也不视为启动已结束。服务请求 25 秒运行上限和 5 秒停止宽限，
并非硬实时保证。Windows 定向 49 项为 41 PASS/8 SKIP，非 root WSL 为 48 PASS/1 SKIP；
同名 user-systemd 夹具保持原 InvocationID 活动且未被代码停止，随后由测试按已核身份清理。
当前源码 root probe **NOT-RUN**；旧 root PASS 仅属于 `b004d822…`。
[源码绑定、夹具与限制](runtime-prerequisites-20261104/task25-runtime-implementation.summary.json)；
完整 Task20/25、Task26、部署、科学与统一独立复核仍 OPEN。

新目录接手：

~~~powershell
rtk git clone --branch handoff/copilot-three-qt-20261104 --single-branch https://github.com/leopold1989/indigit-cat.git indigit-cat-copilot
rtk python indigit-cat-copilot/codex/tasks/copilot-three-qt-20261103/verify_handoff.py
~~~

校验工具仅需Python 3.12及以上标准库；使用接手机器已核实的解释器，项目构建仍按 [ENVIRONMENT](../../../docs/ENVIRONMENT.md) 固定工具链。对原交接快照，命令输出应为JSON，errors=0、files=checked=passed；否则停止修改并定位缺失/损坏文件。工具只读，不恢复作业、不执行旧命令。

**开发后的当前分支与历史 manifest 不同**：`bundle-manifest.json` 保留 `c48bc726` 的交接身份，不随后续源码更新改写。2026-11-05 **Task8 集成前**的只读核对为 2108 项中 2074 项匹配、34 个文件的大小/哈希不同（共 68 条诊断）：30 个 live 源码、3 个前置/入口文档、1 个任务文档；当时没有历史证据或 Task8 overlay mismatch。这个计数不是后续 Task8 集成/机器门提交的重新校验结果，也不是全量 PASS。当前执行身份以各次 context/source inventory 为准；先对照 Git 变更、最新执行 inventory 与原 manifest 分类，对历史证据不匹配或没有变更依据的源码漂移仍须停止，不能自动刷新哈希掩盖问题。

在已存在的clone中先保护本地改动，再fetch/switch该远端分支；不要在脏main上覆盖checkout。将当前checkout记为 ROOT，不沿用文档原件中的 C:/Users/...、D:/... 或 V:/ 路径。

先依序读取：

1. [AGENTS](../../../AGENTS.md) §1.1/§1.2、[项目契约](../../../.github/copilot-instructions.md)、[MODEL_ROUTING](../../../docs/MODEL_ROUTING.md)。
2. [当前状态快照](task-state.snapshot.json)、[任务和边界详述](TASKS.md)、[原始批准计划](approved-plan.snapshot.md)。
3. [仓内证据索引](EVIDENCE-INDEX.md) 和 [额度/中断交还指引](QUOTA-HANDOFF.md)。
4. 当前任务需要的设计、源码及证据。不要先从头重跑已通过且仍适用的检查。

## 2. 当前断点

- 原始36项实施任务确认完成12项：1–7、9–13；24项尚未整体验收：8、14–36。F1–F4全部待完成。
- 原生负零/记录修复已有8条真实构建/验证命令通过；11个真实HTTP场景通过独立运行复核。
- UI验收适配器3文件已经应用，90项纯逻辑/组件检查通过，源码复核 SOURCE_APPROVE / CLEAR。
- Task15 原交接时真实浏览器验收未跑；当前 happy 与独立 failure 工程执行均已 PASS，最终跨家族复核未闭合，不能把运行通过写成整项独立验收。
- Task8装配、Task20受控运行有保留候选与明确失败，科学状态仍unvalidated。第三模型disabled/reserved。

**最新结果：独立 failure 已获用户明确许可并于 2026-11-05 单次完整 PASS**，候选 `ffc6466d`；[failure 原件绑定摘要](runtime-prerequisites-20261104/task15-failure-run1.summary.json) 记录浏览器/Python/外层退出 0、清理确认、11456 检查、203 截图、157/376/533 覆盖、613 cadence 和 9 下载。旧段落中的许可 HOLD 是历史状态，不再是当前阻塞。

优先任务：**保留 Task15/Task8 原件，交由用户手动启动最终跨家族复核；Task8 工程修复、全仓格式及本轮机器检查已完成，待用户最终复核关闭适用前置后，再按依赖推进 Task16 → 17 → 14 → 18。** Task8 的旧 overlay 原件不覆盖，不靠延长旧失败命令认定通过。Task15 已知 P3 提示遮挡仍为非阻断、未修复；未重跑其已消费 grant，也不把旧候选运行重新标为当前源码验收；不放行 Task20。

## 3. 本分支带了什么

| 内容 | 位置 | 使用方式 |
|---|---|---|
| 当前原生/API/UI/CFD代码与测试 | 正常项目路径 | 108个改动文件按依赖分WIP提交；生产字节未因包装而改写 |
| Task8原始装配候选 | [candidates/task8](candidates/task8/README.md) | 历史12文件overlay、基底5cf21cf保留；当前修复已集成，最新结果见上方R3摘要，不把旧overlay覆盖回当前源码 |
| 原始批准计划 | [approved-plan.snapshot.md](approved-plan.snapshot.md) | SHA256 2803bdf12e816cc175adef41f41030ddd963a5cb6abffcb3dcf90ef87b776b20 |
| 状态、成功/失败原件、代码审核、清理回执 | evidence/ 与 [索引](EVIDENCE-INDEX.md) | 以内容哈希去重，manifest将历史路径映射到本分支文件 |
| 源码分组与排除说明 | [source-groups.json](source-groups.json) | 不把被排除的3个误重定向碎片当作缺失源码 |
| 完整性验证与来源映射 | verify_handoff.py、bundle-manifest.json | raw证据逐字节；源码hashMode=lf仅统一CRLF/LF供跨机比较 |
| 额度耗尽/异常交还 | [指引](QUOTA-HANDOFF.md)、[模板](RETURN-HANDOFF.template.md) | 每个有限批次持续保存，不等额度耗尽才整理 |

原交接所选历史证据随分支保存，无需原机器的 .omo 目录即可读取；后续 Task15 新实跑仅上传摘要和哈希，完整原件仍需执行机。原件中的绝对路径保留为历史来源，不伪改成新机器的运行回执。例如从证据里发现一个旧路径，使用：

~~~powershell
rtk python codex/tasks/copilot-three-qt-20261103/verify_handoff.py --resolve ".omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/PAUSE_HANDOFF.json"
~~~

返回的resolved.path是当前仓库内文件。也可直接点击EVIDENCE-INDEX。查不到的历史引用按“未随包交付”处理，不能伪称读过。

19份历史HTTP请求只在发布副本中替换Bearer认证值；[evidence-selection.json](evidence-selection.json)记录原哈希、脱敏后哈希和原因。427份后10项HTTP原始产物已逐项对照历史manifest匹配，软件证据与科学状态仍分开。完整运行数据库、SDK/编译产物、缓存、密钥、Task20大量资源压力填充数据未随包上传；现有失败和来源说明保留。

## 4. 新机器准备与权限

拉取后可以直接接手代码、诊断和任务推进；**不意味着自带Qt/MinGW/Chrome或允许直接复用本机运行授权。**

当前QA包含本机固定Python、Qt DLL和omowright缓存路径假设。先按ENVIRONMENT、实际CLI和任务源检查接手机器可用工具；不将agent私有缓存当作工程依赖。缺失时记录具体环境差异，优先做不依赖该环境的源码工作。必要新增依赖按项目规则登记固定来源/版本/许可并取得适用权限。

新机器必须重新构建/绑定适用native worker、工具与DLL、当前源码inventory、独占输出目录和资源清理路径。旧proposal的executionAllowed=false与parentGrant=null是事实；不能改字段冒充新授权。使用用户启动授权，在既定范围内由接任协调者登记新的有界检查点和运行租约；保留旧截止时间、失败次数和重复签名停止规则，不将新会话用于无限重试。

Task15首个happy提案的上限：600s外层、540s solver、10s admission、2GiB、清理30s、cancel grace 5s（2026-11-04经用户授权改为3600s用例/3900s supervisor/1800s solver，见EXEC-REV-001；同日再改为10800s用例/11100s supervisor/3600s solver及CDP单命令300s，见EXEC-REV-004）；16个native workers（7 application+9 admission）、1服务/1代理/1浏览器根。保持OwnedJob与进程身份监管，先判断是否已有可用外层执行入口；旧HTTP脚本不能直接当UI启动器。原Task15参数不是CFD授权。

Task25与26仍需实际环境权限/运行时和科学前置证明。G3单次管理员测试已用完；不自动执行WSL、CFD、安装、管理员操作，不自动恢复unknown作业。旧机器的R:/V:映射不要远程触碰，新机器根据自己的环境登记路径。

模型继续按MODEL_ROUTING：GPT-6.1 Sol high做设计/实现，DeepSeek V4 Flash high做复核/证据，定位/给定命令Flash low；Astra high仅生产难题。GLM/DeepSeek Pro禁用；两道DeepSeek同族如实标记。若Copilot当前账号不支持所需路由，记录实际错误并按交还指引处理，不自动切换。

## 5. Copilot 启动提示词

~~~text
你现在接手 handoff/copilot-three-qt-20261104 分支的未完成工程。
先读取 codex/tasks/copilot-three-qt-20261103/README.md、TASKS.md、
task-state.snapshot.json、QUOTA-HANDOFF.md和最新AGENTS/MODEL_ROUTING。
运行只读verify_handoff.py确认源码/证据完整；从EVIDENCE-INDEX读本分支内原件。
原Codex会话保持暂停，由你作为唯一协调者，先创建本次sessions/.../HANDOFF.md。

沿用原始36项+F1–F4计划与冻结科学门槛，不把WIP提交当验收通过。
优先完成Task15当前候选的真实UI happy/failure，先核实新机器工具和源码，
建立新上下文/有限租约；保留11个HTTP和90项纯检查的真实适用范围。
随后按TASKS.md依赖推进Task8/16/17/14/18和其余任务。
Task8 overlay在独占目录修复，Task20/25/26未获授权的环境/科学工作保持阻塞。
不运行历史命令，不复用旧grant，不放宽门槛，不自动恢复unknown。
遵守最新模型路由、DeepSeek范围/复查/停止提示词和格赖斯原则（Astra沟通段可豁免）。

每个有限批次落盘代码/命令/证据/清理结果；额度或上下文不足时按QUOTA-HANDOFF
停止派发并完成交还，让下一任无需聊天历史即可接续。
只在任务允许范围提交/推送工作分支，不合并main、不force-push。
~~~

用户本次明确授权的是整理并发布此交接分支；Copilot未来的执行/Git动作以其启动任务及现行仓库规则的实际授权为准，不能继承已消耗的环境授权。
