# 当前 Windows：原件、工具链与运行许可前置

本补充包针对用户确认的**当前 Windows 机器**。执行目录绑定为原交接 checkout：
C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench。

**原件和身份登记已补齐；实际运行未启动，新的 runtime grant/lease 尚未签发。** 两份grant-request和lease-request是带明确阻塞条件的申请，notExecutorInput=true、runtimeAuthorized=false、lease.status=NOT_ACQUIRED。它们不能通过改名或翻转布尔值变成运行授权。科学状态仍unvalidated。

## 1. 两份全量原始矩阵

| 原件 | 字节数 | SHA256 | 内容 |
|---|---:|---|---|
| [parity-row-ledger.json](matrices/parity-row-ledger.json) | 876388 | 59cab1bffc36c535f7b8e25ee56001b645396be2a324b83e58186c056946e7c6 | 777行来源/动作账本 |
| [domain-evidence-matrix.json](matrices/domain-evidence-matrix.json) | 33784 | c097d1bd9ebaac35bc51ea37ec1bc3ab60be59bea02c1b81ee8821d00b065bff | 12个域，合计777行；CFD域12行 |

均从本机保留的原件逐字节复制，没有根据当前代码重新生成。完整原始位置、仓内副本和恢复位置见 [matrix-identities.json](matrix-identities.json)。矩阵里的planned/unimplemented、UNMET_KNOWN是对应历史候选的状态，不能解释成真实CFD结果。

为避免只补全量矩阵后浏览器仍缺输入，同时提供实际Task15代码读取的两份冻结切片：

| 原件 | 字节数 | SHA256 | 内容 |
|---|---:|---|---|
| [tasks14-15-source-scope.json](matrices/tasks14-15-source-scope.json) | 962971 | 58f0780bedc81b6dbfe0d6f99626617373ecebfa6c8d7bc3db312195d9b58462 | Task14的213行与Task15的157行 |
| [task15-original-row-scope.json](matrices/task15-original-row-scope.json) | 380184 | 727e131271326012edcf06e254674455a31e62cc7afeb1964f84c40bdbc62a24 | Task15的157行与模型/拒绝域 |

已检查157个唯一ID及feature/domain逐行关联，0处不一致；拒绝域义务合计376。复制不升级任何验收状态。

当前原工作目录中的四份原件都存在。若Copilot另建了同机clone，只能按matrix-identities中的restoreRelativePath复制到该clone内，并校验哈希；目的文件存在且不同就停止，不能覆盖另一轮矩阵。原件恢复不授予运行许可。

## 2. 登记工具链

[toolchain.windows.json](toolchain.windows.json)记录当前字节身份、版本证据、宿主指纹及旧身份比较。

- Python 3.12.6、Node 24.20.0、Git 2.38.1.windows.1。
- CMake 3.31.6、Ninja 1.11.1.git.kitware.jobserver-1、MinGW g++ 13.1.0。
- Python、Node、Git、RTK实际exe、PowerShell、编译器、3份runtime DLL、5个现有native程序、TypeScript和omowright入口有路径/字节数/SHA256登记。
- 171项原生生产者源码逐项哈希匹配，5个原生二进制与原构建回执匹配；没有重新编译或执行它们。
- **Chrome发生变化**：当前文件版本156.0.8078.80，SHA256为46461accbdc87dc88a5bdd6d611be095dd6147db009863d794f742ca90662efa；旧值4132eb3e9c5b3978874eed48cb45c21debf343a0d383b6d2fb01a5fcf349ec65只能保留为历史。

2026-11-04 23:30（UTC+8）再次核验：下一次 Task15 签发因浏览器字节变化而停止，尚未签发或启动。当前已安装版本为 **156.0.8078.81**，4466840 bytes，SHA256 `314aca34afa8a04ef596a75d8beb3ddc29c58772004cba7dc92daea65437e378`；Authenticode `Valid`、签名者 Google LLC。`toolchain.windows.json` 仅重新登记 browser 身份和版本（其他工具原观察时间不变）；`.80` 及其运行结果保留为历史。未安装/升级软件，也未关闭更新；新身份的完整 Task15 兼容性与视觉验收仍为 NOT-RUN，必须绑定新 context。
- 浏览器未启动，兼容性/视觉验证NOT_RUN。omowright实际选择还受OMOWRIGHT_ROOT影响，执行前必须明确绑定；本次没有宣称完整传递依赖闭包或新机器安装成功。

版本查询和文件哈希读取不等于运行授权。执行时仍须核对实际命令、源码、工具、DLL与独占资源，使用新context，不能沿用旧Chrome身份。

## 3. Task15：为什么新日期还不能直接运行

三个当前适配文件固定绑定旧phase，其中Python/JavaScript还写死了
2026-11-03T09:14:37.158Z–2026-11-03T13:14:37.158Z：

- tools/three_qa.py：current_shipping，原line708、715。
- tools/three_qa_native_ui.py：shipping phase gate，原line402。
- workbench/tests/native-ui-integration.browser.test.mjs：phase/clock gate，原line62、81。

因此“把旧context日期改成今天”会被拒绝；保持旧日期运行又违背过期授权边界。**当前不存在可以诚实签发且被现有入口接受的新Task15运行grant。**

[task15.grant-request.json](task15.grant-request.json) 和 [task15.lease-request.json](task15.lease-request.json)已登记当前机器、矩阵、工具链与下一批happy范围。仍需闭合：

1. 最小修复上述三处的当前检查点绑定：使用与新grant/lease一致的有界登记；过期、不匹配、缺失登记继续拒绝，保留全部资源上限、SOURCE_APPROVE和use-time hash检查。不要增加无关兼容层或关闭guard。
2. 针对新时间窗/旧窗口拒绝/日期倒置/错误phase/错误grant身份/超预算做必要纯逻辑检查；获取与实际新字节绑定的独立源码复核。
3. 生成新的source inventory、source-gate、context、精确argv和packet哈希，绑定当前Chrome与已有qualified worker。登记外层OwnedJob及唯一所有者。
4. 在启动时确认执行授权、核心租约可获取、无不明自有作业，再实际签发一个happy grant/lease，写入实际firstClock/deadline。原暂停和旧失败记录不能覆盖。

下一次happy仍限16个native workers（7 application + 9 admission）、1服务/1代理/1浏览器根、600s外层、540s solver、10s admission、2GiB、清理30s、cancel grace5s。首个非预期失败停止；failure必须在happy证据/清理复核后另行登记，不自动追加。

## 4. Task20：Windows准备与真实guest运行分开

[task20.grant-request.json](task20.grant-request.json) 和 [task20.lease-request.json](task20.lease-request.json)保持HOLD。

历史交接原件 [task20-source-handoff.original.json](task20-source-handoff.original.json) 明确SOURCE_NOT_READY、sourceReady=false；对应[source-ready](task20-source-ready.original.json)与[done-claim](task20-done-claim.original.json)保留原字节。当时登记两个未决契约：

- T20-AUTHORITY-HANDOFF：decoded authority不等于受保护reader来源。
- T20-SEAL-COORDINATOR-LIFETIME：Windows PID已退出的cleanup条件与S3/S6仍需存活的协调者/写者要求未闭合。

2026-11-05 当前源码检查与本地测试入口修复见 [Task20 本地回归摘要](task20-local-path-regression.summary.json)：
现有源码包含 owned exchange 原生授权复查、活 sole-sealer 封存与 retained-handle 只读退出观察；
本轮仅修测试根目录和旧诊断断言，470 项软件检查中 465 PASS、5 SKIP。
不改写上述历史原件，不将源码接线或软件通过作为实际部署/整体验收；
该初始候选其后获限范围 DeepSeek `APPROVE_SOURCE`，原 request/lease 保持 HOLD；本次发现的4项Low建议已对应补测，但修订字节仍待复核。
之后用户明确允许启动唯一 Ubuntu-24.04 WSL，仅用于非提权软件回归。初始51项运行出现4 errors、1 skip，原因是测试夹具硬编码 Windows 路径及事务单测调用了生产 Linux 原子 no-replace 的 fail-closed 实现；测试专用平台路径和空目标发布替身修复后，相关26项 Windows 与26项 WSL 测试通过。该替身不证明 Linux 生产原子发布能力。
当前再补4项保护回归：Windows/WSL路径等价、外来盘符/根目录拒绝、已有文件/目录不覆盖、生产Linux发布仍拒绝。Windows与WSL各30项通过；旧26项和470项属于各自历史候选，不沿用为当前全套通过。Windows缺失LOCALAPPDATA仍报错，Linux只使用显式合成Windows目录数据；生产代码未改。

针对当前修订候选，新增42项定向检查在Windows与WSL均PASS。完整Windows Python套件477项，472 PASS、5 SKIP；完整WSL套件469项，53 errors、4 failures、9 skips。WSL错误traceback按模块计数：17项fixture setup因角色/路径合同拒绝；31项因Windows retained-handle观察合同阻断；2项拒绝非当前C: package身份；`_winapi`与`SystemRoot`依赖各1项；生产Linux atomic no-replace按设计拒绝1项。另有4个FAIL为fixture断言CRLF而Linux子进程输出LF。该分类是对日志结果的逐项归组，不证明单一根因或Linux runtime支持目标；没有为宽范围失败放宽生产行为。详见`.omo/results/task20-review-followup-full-wsl.log`及摘要中的逐组记录/哈希。没有遗留本次失败运行的警告子进程。

真正执行还缺新的environment_authorization、Task25受保护registry登记、G2当前源码/依赖闭包，以及guest/kernel/OpenFOAM/case/profile、原生限额与完整清理证据。历史guest仍UNKNOWN，不可探测或自动恢复。

有界Windows preparation可作为后续单独登记的步骤：固定Python执行tools.cfd.task20_preparation prepare，wall120s、solverCalls=0、modelCalls=0、1worker、256MiB；它只生成准备工件，不满足fullTask20。若要做Qt configure/编译/QCoreApplication软件测试，需独立绑定最终CMake和工具字节的有限包；不能从已有PREPARED_NOT_GRANTED_NOT_RUN推导授权。

用户仅授权启动 Ubuntu-24.04 WSL 并运行非提权 Python 软件测试；这不授予 guest/runtime 执行、root/systemd、挂载/loop/registry写入、CFD求解、安装或管理员操作权限。同机确认不是这些权限的替代。G3单次管理员授权不可重用。

## 5. 后续状态更正

本节原任务卡 **CP-PREREQ-001** 是2026-11-04的历史交接，不再是当前待办。随后 `LATEST.md` 已记录 Task15 的有界准入实现、happy 与 failure 各自单次运行以及证据；当前 gate 是用户安排的最终跨家族源码/证据/视觉复核，不得复用旧时间窗或 grant。实际运行结果和边界以 `LATEST.md` 及各自哈希绑定摘要为准。

Task20 当前修订仍待独立复核；其 runtime/Task25/26 和科学状态保持阻塞。Task25 历史 runtime 摘要保留旧源码与 probe 绑定，不适用于当前 KeyError/回滚修复候选；跨家族执行当前候选的实际 root probe **PASS**（证据 `.omo/evidence/task25-cross-family-20261106/probe-synthetic-marker.json` SHA256 `f38439d9…`），Windows/非 root WSL 定向软件回归为 18 PASS/2 SKIP 与 19 PASS/1 SKIP。synthetic registry entry 含 `authorityKind=synthetic-capability-probe`，但仍不是 Task20 生产 authority；fullTask25/sourceReady/runtimeReady 仍 false。不要因本节旧任务卡重复改 Task15 adapter，或在本复核进行期间改动其绑定候选。Task17/14 等下游任务须遵循 `TASKS.md` 与当前状态快照的依赖门。
