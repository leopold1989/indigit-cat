# 最新 Copilot 交还记录

[20261108T054100Z-codex](sessions/20261108T054100Z-codex/HANDOFF.md)（用户手动转交 Codex）

[20261103T164634Z-d75b466f](sessions/20261103T164634Z-d75b466f/HANDOFF.md)（原会话历史）

2026-11-04：Task15 运行时间预算[修订草案](../../../docs/requirements/prd-revision-drafts/EXEC-REV-001-task15-happy-runtime-budget.md)的 R1、R2 已于同日由用户授权实施（3600 s 用例 / 3570 s Node 内测 / 3900 s supervisor / 1800 s worker），见下文末节。

对上述交接记录末节的更正：首个 run 的原始状态为 `cancelled`、记录为 `partial`，不是正常完成；HTTP 200 和超时不足以排除其他故障。原始失败和科学 `unvalidated` 状态不变。

## 2026-11-04：Task15 离线存储扫描候选

- 已确认 `Worker` 读写路径多次调用 `tools/mcp_lab/native_process.py` 的全目录计费；历史 step 129/279 按帧大小及源码推算至少分别扫描 17/24 次，另有 recording 扫描。次数是结构下界，不是实测调用次数，也不能证明它是完整超时的唯一原因。按任务卡第 4 节的例外，本会话作为唯一写者修改直接相关的共享扫描器和测试，未改采样、限额或断言。
- 候选以 `os.scandir` 遍历，每项仍做实时 `os.stat`，目录另做实时 `os.lstat`；保留目录符号链接不递归、文件链接计费、三次重命名重扫。缺失根或不可访问目录现在明确失败，而不是可能返回少计值；类型不一致也触发重扫。此行为收紧须随源码一起复核。
- 对已结束的第二 run 目录交错各扫描 15 次，两种实现均为 **116,180,697 字节**；最初隔离测量旧/候选中位数为 **25.113/17.030 ms**，使用真实平台依赖两次测量分别为 **22.319/15.219 ms** 和 **24.063/16.703 ms**。这不是实时完整链路或 Task15 性能验收，也不保证满足 600 s。离线原件与逐次数据位于本会话 `files/task15-offline-performance-20261104.json`、`files/task15-scan-candidate-benchmark-20261104.json`、`files/task15-scan-benchmark-real-20261104.json` 和 `files/task15-scan-benchmark-real-final-20261104.json`；其他 checkout 未取得原件时不得声称独立核验。
- 原系统 Python 缺少 `pywintypes`，首次未桩测试无法导入。其后仅在本会话独立 venv 中，从 ENVIRONMENT 已核实的项目锁文件抽取 7 个原有固定包并以 `--require-hashes` 安装，`pip check` 通过；未修改项目依赖或主 checkout。使用 Python 3.12.6、pywin32 312 和 jsonschema 4.26.0，扫描器与 `Worker` 容量边界测试先为 15/15，新增实际目录重命名测试后为 **16/16**；实际小文件增长参与容量检查，单元测试中的 2 GiB 大小与 pipe 输入采用桩。真实 Windows junction 与硬链接夹具的旧/新结果均计 6 字节，普通符号链接场景仍为受控桩。当时源码、扫描器测试和容量测试 SHA-256 分别为 `1410b988c825683c0281a9fee66016016afeae0316cd8328c0e9588a2518c033`、`7037dded772fcfe1d59c4e4d9790c74663501503424547e9ec614ba7663b427a`、`7f5151a78bdaff4f27dbf331399b9bb0ebb4f9f266e1f3c92e7c3bda69db0e69`；此前扫描计时绑定的是新增该测试之前的测试文件，扫描器源码本身未变。日志为本会话 `files/task15-scan-budget-unittests-20261104.log`、`files/task15-scan-budget-unittests-rename-20261104.log` 和 `files/task15-real-junction-20261104.log`。
- 继续覆盖共享扫描器的报告发布调用者：新增扫描根为普通文件时的异常、报告容量恰好允许、超出 1 字节拒绝、缺失根及目录权限错误的测试；报告事实使用夹具，发布、计费与校验走实际代码。连同扫描器和 `Worker` 定向测试共 **21/21** 通过，日志为本会话 `files/task15-scan-report-capacity-final-20261104.log`。当前源码、扫描器测试、`Worker` 测试和报告测试的 SHA-256 分别为 `1410b988c825683c0281a9fee66016016afeae0316cd8328c0e9588a2518c033`、`de79d1f6c5b3615f3b3f907ebfa51e8dc5ba422452dfd97568eff0fe30212ed6`、`7f5151a78bdaff4f27dbf331399b9bb0ebb4f9f266e1f3c92e7c3bda69db0e69`、`afd1dccae50a89faccf4da25b95c53d5de00c9de9509a4aa1831702bb2f52639`。
- 报告边界另用实际 Windows 稀疏文件核验：目录实际逻辑大小 2,147,482,529 字节，加报告预留 1,119 字节恰好达到 2 GiB 时发布并核验原件；再多 1 字节则在发布前拒绝。两个夹具的物理文件占用均为 65,536 字节，事后清理；报告事实仍为夹具。脚本与日志在本会话 `files/task15-report-sparse-capacity.py`、`files/task15-report-sparse-capacity-20261104.log`。其他 `run_managed` 调用路径的完整进程生命周期仍 **NOT-RUN**。
- 补充使用真实 Windows 稀疏文件：实际文件长度恰为 2 GiB 时允许、超过 1 字节时拒绝；已有 2 GiB 时拒绝新输入、从 2 GiB−1 写入 1 字节后确认文件末字节。pipe 输入仍为桩，文件扩展后物理占用 0 字节、写入后 65,536 字节，临时文件已清理。首次使用 Python `truncate` 时物理占用 58,523,648 字节，超过预设 1 MiB 夹具上限而中止并清理；后改用 Windows `SetEndOfFile`，两次结果分别见本会话 `files/task15-sparse-capacity-real-20261104.log` 和 `files/task15-sparse-capacity-verified-20261104.log`。
- 实际空 Windows Job 验证保留了 kill-on-close 和 2 GiB 内存限制、单 Job 活动进程上限 2，计数为 0；未启动或归属任何进程。首次创建传 `None` 名称被 pywin32 拒绝，随后以随机名称及项目现有 ACL 成功；日志为本会话 `files/task15-empty-job-limits-real-20261104.log` 和 `files/task15-empty-job-limits-named-20261104.log`。完整 worker Job 生命周期、服务与浏览器集成仍 **NOT-RUN**。
- 后续只读回放历史响应：逐项核对原始响应长度和 SHA-256，以 `NativeClient.read` 重建 280 个已确认样本（step 0–279）；使用当前工作区遥测代码、模拟 GUI 历史和模拟 DOM，校验两侧图表 `data-points` 与真实样本投影一致。step 49/129/279 分别创建 100/260/560 个 SVG 圆点、665/825/1125 个总元素；各预热后 7 次纯 JS 构造中位数为 0.811/1.076/1.685 ms。该夹具不运行 Chromium、布局/绘制、服务或 worker，也不计真实 GUI 事件；不能据此否定浏览器开销、推断完整链路根因或声称 Task15 达标，未改 UI。脚本与日志在本会话 `files/task15-telemetry-offline.mjs`、`files/task15-telemetry-offline-20261104.log`。
- 本批次复核输入包含实际 diff、状态和三个未跟踪文件的完整副本，位于本会话 `files/task15-review-final-20261104.*` 与同名前缀的 `-report-test.py`、`-worker-test.py`、`-budget-draft.md`；后续文件变化须重新生成，不得将该材料当成已完成复核。
- 原 happy 仍为 **FAIL**、failure 为 **NOT-RUN**，候选仍为**未经独立复核**：按原 profile/high 派发 `simulation-reviewer` 返回 `Model 'deepseek-v4-flash' is not available`，未自动切换。未启动新的 worker、浏览器或验收，旧 lease 已消费。草案末尾的“只写文档”描述草案编写时点；R1、R2 仍分别待审，任何新 happy 仍须另行授权、重新绑定并生成新 grant/lease。

## 2026-11-04：Task15 时间预算放宽实施

- 按用户要求“我不希望再出现用例时间限制导致超时任务失败”，实施 EXEC-REV-001 R1/R2：Python/JS 冻结运行时 `outerCaseSeconds=3600`、`solverWallSeconds=1800`；Node 内测 3570 s；`OUTER_CAP_S=3900`，启动前剩余 ≥3930 s，lease 消费前剩余 ≥3630 s（取检查点与 supervisor 实际截止中较早者）。`interactive-1` profile 的 `solverWallS` 上界 900→1800，对所有 interactive 请求生效。Task14 仍为 600 s；存储 2 GiB、batch 1800 s、仿真时长 ≤600 s 及全部断言不变。
- 历史 grant 申请未改写；测试按“原提案 + 两键修订”比对。Node `task15-tool-binding` 20/20；Python unittest 与 stash 基线对比无新增失败（剩余失败均为基线已有环境问题）。
- 时间放宽不保证通过。新 happy 仍未运行，须用户另行授权后重新生成 source gate、context、packet、grant 和 lease，单次、不自动重试。路由规定的 DeepSeek 复核模型不可用；改用 `simulation-reviewer`（gpt-6.1-sol/high）静态复核，发现 1 项 P2（lease 未受 supervisor 实际剩余时间约束）并已修正补测。实现与复核模型家族独立性无法确证，按规定仍标**未经独立复核**；科学状态 `unvalidated`。

## 2026-11-04：Task15 happy 第二次运行（预算放宽后）

- 按 EXEC-REV-001 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T052828Z`，HEAD `68311ca6`），只运行 1 次、未重试：外层 1386.6 s，`timedOut=false`，退出 5 `CHILD_FAILED`，清理确认，owned 剩余进程 0；lease 已消费。结果 **FAIL**，非超时。
- 失败原因：observer `DeferredFiles` 累计计费超过 16 MiB（`B observer NONPASS: accounted JSON byte bound exceeded`）。证据与修订见 [EXEC-REV-002](../../../docs/requirements/prd-revision-drafts/EXEC-REV-002-task15-observer-file-capture-bound.md)：累计上限调为 1 GiB，单文件上限不变。科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-04：Task15 happy 第三次运行（observer 上限放宽后）

- 按 EXEC-REV-002 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T060054Z`，HEAD `8927f0be`），只运行 1 次、未重试：约 1396 s，`timedOut=false`，退出 5 `CHILD_FAILED`，清理确认；lease 已消费。结果 **FAIL**，非用例超时。observer 文件计费 17,390,076 字节，证实 EXEC-REV-002 必要。
- 失败位置：首次导出 context 请求触发客户端固定 15 s 超时（`UnknownOutcome · TimeoutError`）；离线实测服务端导出核验 >26 s。修订见 [EXEC-REV-003](../../../docs/requirements/prd-revision-drafts/EXEC-REV-003-task15-export-request-timeout.md)：导出链路时限（服务 300 s / 代理 305 s / 客户端 310 s）、测试等待 330/900 s、解码有限性检查等价加速。科学状态 `unvalidated`，**未经独立复核**。
## 2026-11-04：Task15 happy 第四次运行（导出链路修订后）

- 按 EXEC-REV-003 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T064541Z`，HEAD `146ebeba`），只运行 1 次、未重试：约 1563 s，`timedOut=false`，退出 5 `CHILD_FAILED`，清理确认；lease 已消费。结果 **FAIL**，非用例超时。导出 context/create/分页读取成功，证实 EXEC-REV-003 有效。
- 失败位置：extended-ice cadence 后的终态 `flushDeferred(true)` 单次 `page.evaluate` 超过测试 CDP 命令上限 20 s（`CDP command timeout: Runtime.callFunctionOn`，视图计费约 228 MB）。extended-ice 单样本约 1500 s，6 个样本剩 5 个。修订见 [EXEC-REV-004](../../../docs/requirements/prd-revision-drafts/EXEC-REV-004-task15-cdp-and-case-budget.md)：CDP 单命令 300 s、用例 10800 s / Node 10770 s / supervisor 11100 s、solver 及 interactive batch 3600 s。科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-04：Task15 happy 第五次运行（CDP/用例预算修订后）

- 按 EXEC-REV-004 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T073234Z`，HEAD `aadc746c`），只运行 1 次、未重试；lease 已消费，清理确认。结果 **FAIL**，非用例超时。
- 失败位置同第 4 次：终态 `flushDeferred(true)` 单次 `page.evaluate` 超过 CDP 300 s。实测 omowright pipe 读取单条大消息为 O(n²)（256 MB 单次 179.9 s，分块 9.4 s）。修订见 [EXEC-REV-005](../../../docs/requirements/prd-revision-drafts/EXEC-REV-005-task15-chunked-cdp-transfer.md)：大结果页内序列化后 4 Mi 字符分块读取，并在失败信息中标注阶段。不排除其他页内因素。科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-04：Task15 happy 第六次运行（分块传输修订后）

- 按 EXEC-REV-005 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T084217Z`，HEAD `8473b3ca`，复核记录 R8），只运行 1 次、未重试；lease 已消费。结果 **FAIL**（exit 5），非用例超时。
- 失败位置：终态导出在独立读取完成后，页面连 10 s 阶段探针亦无响应（`probe-timeout`）；推断渲染进程堆压力导致阻塞或崩溃，未证实。渲染进程堆上限 3586 MiB 无法调高。修订见 [EXEC-REV-006](../../../docs/requirements/prd-revision-drafts/EXEC-REV-006-task15-staged-export-and-diagnostics.md)：导出拆分为逐阶段、逐部分的 CDP 命令并释放页内引用，增加堆与目标/进程有界诊断。科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-04：Task15 happy 第七次运行（分阶段导出修订后）

- 按 EXEC-REV-006 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T095720Z`，HEAD `abf1ac09`，复核记录 R9），只运行 1 次、未重试；lease 已消费。分阶段导出未再出现问题；结果 **FAIL**（exit 5），非用例超时、非存储上限。
- 失败位置：extended-ice cadence 第 118 步。服务已提交 step 120，但随后的 run GET 在浏览器网络层 `TypeError: Failed to fetch`，产品失败关闭为“结果未知”，并把该错误再抛出为未处理 rejection。根因未证实。修订见 [EXEC-REV-007](../../../docs/requirements/prd-revision-drafts/EXEC-REV-007-task15-transport-fault-recovery.md)：产品不再把已显示的传输失败再抛出；harness 对 cadence 读取故障通过产品“只读刷新”有界恢复（≤3，POST 故障仍失败）。科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-04：Task15 happy 第八次运行（传输恢复修订后）

- 按 EXEC-REV-007 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T102340Z`，HEAD `8f35629f`，复核记录 R10），只运行 1 次、未重试；lease 已消费。cadence 完成，未出现传输故障；结果 **FAIL**（exit 5），非存储上限、非堆耗尽。
- 失败位置：extended-ice 终态导出的第 2 个 capture 阶段页面停顿 ≥620 s（CDP `callFunctionOn` 300 s + `releaseObject` 300 s，随后探针仍无响应）；堆约 318 MB，主机内存充足。根因未证实。修订见 [EXEC-REV-008](../../../docs/requirements/prd-revision-drafts/EXEC-REV-008-task15-export-stage-cdp-and-stall-forensics.md)：导出阶段单命令独立时限 1800 s（全局 300 s 不变），停顿期间浏览器级进程采样，失败时记录 GPU 信息与 Chrome 日志尾部。科学状态 `unvalidated`，**未经独立复核**。
## 2026-11-04：Task15 happy 第九次运行（导出阶段修订后）

- 按 EXEC-REV-008 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T112731Z`，HEAD `94c1a626`，复核记录 R11），只运行 1 次、未重试；lease 已消费。cadence 与终态独立读取完成后，harness 于 19:55:38（UTC+8）以 V8 `NewSpace::EnsureCurrentCapacity Allocation failed - JavaScript heap out of memory` 异常终止，结果 **FAIL**（exit 5）。非时限超时、非磁盘存储上限；当时 harness 整棵进程树（Node、Chromium、Qt、service、worker）共用 2 GiB Job 提交量上限，推断为最可能原因，崩溃进程与根因未证实。修订见 [EXEC-REV-009](../../../docs/requirements/prd-revision-drafts/EXEC-REV-009-task15-node-heap-and-fatal-report.md)：harness 命令 Job 上限 2 GiB→32 GiB（新冻结键 `harnessJobMemoryBytes`，其他命令与 native worker 仍 2 GiB）、Node 堆上限 16 GiB、致命错误报告、10 s 内存采样。科学状态 `unvalidated`，**未经独立复核**。
## 2026-11-04：Task15 happy 第十次运行（Job/堆修订后）

- 按 EXEC-REV-009 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T121344Z`，HEAD `7175413d`，复核记录 R12），只运行 1 次、未重试；lease 已消费。harness Job 上限 32 GiB 生效，未再堆耗尽，extended-ice 终态导出完成（已观测 heapUsed 最大约 212 MiB）。结果 **FAIL**（exit 5），非时限超时、非存储上限。
- 失败位置：首次执行到的图表行断言 `QTP-0161 … native-only graph contract`。harness 要求文本含 `native` 与 `600`，但产品 GUI 观察历史文本为 `SpeedPlot n / 600 …`，QTP-0770 为 `Card n / 120 …`，规则不可满足，属 harness 期望错误。修订见 [EXEC-REV-010](../../../docs/requirements/prd-revision-drafts/EXEC-REV-010-task15-chart-row-contract.md)：期望改由已接受样本的侧集合与实际渲染的 GUI 历史面板计数确定：存在侧必须 available 且文本与面板计数完全相等（legacy 温度 0），缺失侧必须 unavailable 并声明不从 journal 补造；产品不改。科学状态 `unvalidated`，**未经独立复核**。
## 2026-11-04：Task15 happy 第十一次运行（图表行修订后）

- 按 EXEC-REV-010 签发新 grant/lease（phase `current-candidate-task15-acceptance-20261104T125430Z`，HEAD `cdb1e40f`，复核记录 R13），只运行 1 次、未重试；lease 已消费。图表行断言通过。结果 **FAIL**（exit 5），约 28 min，非时限、非存储、非内存。
- 失败位置：缩放矩阵 1366×900 light 200% 场景，`genuine zoom must change devicePixelRatio`。harness 用 omowright `press('Control+=')` 未触发 Chrome 浏览器缩放（DPR 仍为 1）；隔离实验证实同一 Chrome 对原始 Windows 按键事件（Ctrl + VK 187 / VK 48）执行真实缩放（DPR 1→2→1、页面缩放 1）。修订见 [EXEC-REV-011](../../../docs/requirements/prd-revision-drafts/EXEC-REV-011-task15-browser-zoom-accelerator-delivery.md)：仅改按键投递，并断言 Ctrl+0 后 DPR 恢复 1；缩放判据不变，产品不改。科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-04：Task15 happy 第十二次运行（真实缩放投递修订后）

- phase `current-candidate-task15-acceptance-20261104T133226Z`，HEAD `a88443c9`，R14；单次运行、未重试，lease 已消费。结果 **FAIL**（returnCode 5），约 33 min；非时间/存储/内存上限，清理已确认。真实缩放矩阵断言通过，32 张截图已产出，尚不代表人工视觉验收。
- extended/legacy 四例及 dynamic-bsfc 已进入行核验；切换 dynamic-rate 时新实验保留 dynamic 模型，harness 填写被产品合法禁用的坡度输入，报 `Element is disabled`。修订见 [EXEC-REV-012](../../../docs/requirements/prd-revision-drafts/EXEC-REV-012-task15-dynamic-specimen-transition.md)：先经模型控件切回 extended，再设零坡度并进入 dynamic；产品及验收判据不变。完整 happy 仍未通过，failure 未执行；科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-05：Task15 happy 第十三次运行（动态切换修订后）

- phase `current-candidate-task15-acceptance-20261104T153647Z`，HEAD `f8b7167c`，R15，Chrome `.81`；单次运行、未重试，lease 已消费。结果 **FAIL**（returnCode 5），harness 约 30 min，非时间/存储/内存上限，清理已确认。六类 specimen 与两次单位拒绝均已执行，覆盖账本已生成（157 行 / 376 领域义务 / 533 槽位），不等于整项通过。
- 首个失败为原始响应严格比对中的负零：分阶段传输的普通 JSON.stringify 将观察值 `-0` 写成 `0`，与代理原件解析结果不同。修订见 [EXEC-REV-013](../../../docs/requirements/prd-revision-drafts/EXEC-REV-013-task15-signed-zero-observer-transfer.md)：仅对 QA 证据转移使用可保留数值负零的标准 JSON 序列化，保留严格对象和原件哈希检查，不归一化参考、不改产品。完整 happy 仍未通过，failure 未执行；科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-05：Task15 happy 第十四次运行（负零传输修订后）

- phase `current-candidate-task15-acceptance-20261104T163118Z`，HEAD `c09c8b57`，R16；单次运行、未重试。浏览器子测试首次 **PASS**（11655 项检查、201 张截图，613 个 cadence distinct，9 个真实下载事件，157/376/533 覆盖账本），原始响应严格核验通过；整次外层仍 **FAIL**（returnCode 5），不能报告 happy 验收通过。
- Python 校验器拒绝证据 identity：Node 的 `…browser-dir/QTP-0019.proof.json` 与 Windows 原生路径字符串不同，实际文件长度/哈希相同。修订见 [EXEC-REV-014](../../../docs/requirements/prd-revision-drafts/EXEC-REV-014-task15-native-artifact-paths.md)：统一证据 binding 的生产路径为原生绝对路径，保留完整严格核验；历史 FAIL 不改写。failure 与视觉证据复核未完成；科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-05：Task15 happy 第十五次运行（证据原生路径修订后）

- phase `current-candidate-task15-acceptance-20261104T170636Z`，HEAD `681c35fa`，R17；单次运行、未重试。浏览器子层 **PASS**（11646 项检查、201 张截图），Python 文件 identity 路径核验通过；整次外层仍 **FAIL**（returnCode 5），不能报告 happy 验收通过。
- 失败为浏览器响应数值语义差异：2981 条响应中 1294 条在 FILETIME 字段与 Python 任意精度整数不同，所有 raw SHA256/字节数正确，其余字段无差异。修订见 [EXEC-REV-015](../../../docs/requirements/prd-revision-drafts/EXEC-REV-015-task15-browser-json-number-semantics.md)：仅对两侧浏览器解析值作有限 binary64 精确比较，不加容差，不改原始身份或监管；历史 FAIL 保留。failure 与视觉证据复核未完成；科学状态 `unvalidated`，**未经独立复核**。

## 2026-11-05：Task15 happy 第十六次运行——完整工程执行 PASS

- phase `current-candidate-task15-acceptance-20261104T174123Z`，候选 `2beca4f69e8ad757f9123e30af72faf532129ebe`，R18，Chrome 156.0.8078.81；02:41:30–03:10:56（UTC+8）。单次启动、未自动重试，lease 已消费；浏览器 PASS、Python receipt PASS exit 0、外层 COMPLETED returnCode 0，`timedOut=false`、清理确认、OwnedJob 活跃数 0。
- 11650 项检查（7770 behavior）、201 张截图；7 application / 9 admission；cadence distinct 613；157 行 / 376 领域义务 / 533 槽位；3 次导出意图 / 9 个真实下载事件 / 9 保存文件；8 个真实缩放场景；0 次传输恢复。运行原件位置与哈希见 [机器生成摘要](runtime-prerequisites-20261104/task15-happy-run16.summary.json)；原件未随摘要打包，不把此提交后的文档或新逻辑冒称该次运行验证。
- **Task15 整项仍未完成**：独立 failure 为 NOT-RUN，happy-only 准入尚不允许启动 failure。[EXEC-REV-016](../../../docs/requirements/prd-revision-drafts/EXEC-REV-016-task15-separate-failure-admission-draft.md) 仅为待审草案，未实施、未签发 failure grant；未继续宣称 Task8/16/17/14/18 通过。视觉证据复核结果另列；科学状态 `unvalidated`，**未经独立复核**，Task20 HOLD 不变。
- [run16 证据及限定视觉复核](../../../docs/reviews/task15-happy-run16-evidence-review.md)：`APPROVE_HAPPY_EVIDENCE`；实际查看 35 张（含全部 32 张矩阵），不是全部 201 张。发现 P3 操作提示与「适配视图」按钮局部重叠，保留为未修复非阻断缺陷；无 P1/P2 阻断项。同家族复核不关闭跨家族门禁。

## 2026-11-05：EXEC-REV-016 独立 failure 准入已实现，运行仍 HOLD

- context/packet 显式登记 happy/failure，grant、精确 Python argv、Python execute 和 Node 实际场景必须一致；重复/错配 case 拒绝，旧包不获得新权限。外层 marker、lease 消费、资源预算和全量覆盖义务不变。
- R1 两项阻断已修复并经 R2 源码复核：稳定用户授权 ID 只能原子兑换一份 issuance，领取后不释放、不自动重试；受审哈希覆盖原三适配器、launcher 和 runtime issuer，同 HEAD 的源码变化也拒绝签发。[复核记录及处置](../../../docs/reviews/task15-failure-admission-exec-rev-016.md)；协调者 Python 81/81、Node 39/39。
- 单次 failure 许可询问未取得用户明确批准；工具返回暂不可响应、要求自主推进。没有把该通用指示替代旧 happy-only 边界，未签发 failure grant、未领取 live 授权 marker、未启动 failure。Task15 仍 open，科学状态 `unvalidated`、**未经独立复核**；未放行后续任务或 Task20。

## 2026-11-05：Task15 独立 failure 单次完整 PASS，待用户最终跨家族复核

- 用户于 10:10:03（UTC+8）明确授予独立 failure 运行许可，并决定最后手动启动家族复核。新 phase `current-candidate-task15-acceptance-20261105T021021Z`、候选 `ffc6466db21998700a5cae94990f899aa2c734f1`；单独授权 ID 已领取，新 grant/lease 与 case 专用 packet 一致，未复用 happy 许可。
- 实跑 10:10:31–10:41:15（UTC+8），一次启动，无自动重试；浏览器 PASS、Python receipt PASS exit 0、outer CHILD_SUCCEEDED returnCode 0；未超时，清理确认，OwnedJob 清理后 0。11456 检查（7738 behavior）、203 截图；7 application / 9 admission、613 cadence、157 行 / 376 领域义务 / 533 槽位、3 意图 / 9 浏览器下载事件 / 9 文件；2830 原始响应核验、2 预期 negative deliveries、0 传输故障或恢复。[failure 证据摘要](runtime-prerequisites-20261104/task15-failure-run1.summary.json) 绑定原件路径、大小与 SHA256；原件留在执行机。
- 缺参数、延迟旧 GET、重复 step、未匹配 reset ACK 和缓存 GET 不能确认 reset 均完成实际场景；独立取消确认后 GUI 保留 generation 1 / committedStep 2，后台 reset 已至 generation 2，GUI `unknown` 保持只读而未自动恢复。
- happy 在 `2beca4f6`、failure 在 `ffc6466d`；后者改动限 case 准入及签发保护，不将两个不同候选伪装成同候选双次运行。历史 FAIL 和旧 HOLD 不覆盖。最终跨家族源码/证据/视觉复核由用户手动启动，**Task15 整项仍待最终门禁**、科学状态 `unvalidated`、**未经独立复核**；P3 操作提示遮挡保留，尚未修复。203 张仅为自动截图数量，不宣称已全部人工复核。

## 2026-11-05：Task8 R3 集成与真实工程运行 PASS，整体验收仍 OPEN

- 隔离修复已集成到当前分支，保留原 overlay、失败和后续 native-v2 变化；重复面、极小面下溢、非流形顶点、重复面见证及异常启动清理均有修复和直接反例。同 GPT 家族 R3 `APPROVE_SOURCE`；[复核处置与适用范围](../../../docs/reviews/task8-r3-engineering-review.md)。
- 固定工具 Qt/CLI/native 真实构建部署通过，最终 R3 增量构建 21.812 s、定向 CTest **5/5 PASS / 84.360 s**。注册 happy `task-8-26739e376a9f42b59cf93ae89307614b` **112.532 s / exit 0**，failure `task-8-f5a2f07c4bb44207a92ae0b4a04cce59` **59.141 s / exit 0**；未超时，cleanup confirmed、OwnedJob 活跃数 0。测试 assertions 分别为 happy 125+322397+799、failure 112，不能把 adapter 数量与测试计数混写。
- 当前 Qt 69 captures 自动核验，协调者实际查看 8 张；另以真实 QFileDialog 完成完整车身 PNG+JSON 保存、Cancel 不生成文件、返回与正常关闭，没有启动仿真。交互补充不是 OwnedJob case，也不是发动机对象保存。1390/981 个产物 binding 和文档编辑前的 1792 候选/208 native 文件已核验；[原件绑定摘要](runtime-prerequisites-20261104/task8-r3.summary.json)，完整原件留在执行机。
- 中文路径/旧 context preflight/完整 adapter suite 失败原件保留；固定 LLVM 的**全仓 format-check 仍 FAIL**，修改 C++ dry-run PASS 不替代它。最终跨家族源码/证据/视觉复核由用户手动启动；Task8 整项、Task16/17 验收前置均未关闭。科学 UNVALIDATED / 未经独立复核，solverReady=false、mapEligible=false；Task20/25/26 权限边界不变。

## 2026-11-05：Task8 必要机器门修复完成，最终独立复核由用户手动启动

- 固定 LLVM 23.1.3 全仓 **format-check exit 0**；八文件仅机械格式化，非空白代码字节未变（一个文件另加 formatter namespace 关闭注释）。旧 FAIL 原件不改写。
- 补齐两条 recording-v2 worker 和一条 HTTP export 的 QA 注册；旧 Task15 fixture 改为证明未授权/未限定 producer 的 Release 必须拒绝，生产缺失 proof 抛明确 QaError，未放宽 grant/lease、历史 hash 或 shipping 条件。使用已有注册 runtime，完整 adapter **71/71 PASS**，准入/清理回归 **58/58 PASS**；无安装、无 Task15 live 重跑。
- 新独占 build 重新构建 10 个目标 **184.860 s / exit 0**，真实部署通过；定向 CTest **11/11 PASS / 91.079 s**，原生 recording-format **exit 0**。当前 Task8 happy `task-8-b7dd12de3ccd47b2a060b5affa6684e2` **112.437 s / exit 0**、failure `task-8-3d911c81d3e04902bbe4bb0469b98194` **59.375 s / exit 0**；无超时/自动重试、清理确认。1390/981 个产物 binding 全部核验，[当前机器门摘要](runtime-prerequisites-20261104/task8-machine-gates.summary.json)绑定原件，旧 R3 binary/artifacts 不覆盖。
- 新候选 69 captures 自动核验，display/body/engine identity 与 R3 一致；本轮人工图像 0 张，不继承为新的视觉复核或交互保存。临时 W: 已清理、R:/V: 未改。当前 diff 仅协调者自检，不伪称新的独立 APPROVE_SOURCE。
- **本轮获授权工程修复和机器检查完成**；最终跨家族源码/证据/视觉复核按用户决定排除在本轮自动执行之外，留待手动启动。Task8 独立整体验收仍 OPEN、Task16/17 前置验收不关闭；科学 UNVALIDATED / 未经独立复核与 Task20/25/26 权限边界不变。