# Task24：既有 CFD runtime binding 与事务交接提案

2026-10-24；**PROPOSAL ONLY / 未经独立复核 / RuntimeEnabled=false**。只补 Task7 已存在的接口缝隙，不授权实现、环境应用或求解。
I=`C:/Users/94720/.codex/worktrees/cfd-runtime/数字汽车`，`codex/cfd-runtime-20261024`，HEAD=`bd0f4f40d9d1c382fc1f2f1525fccf0aca65ba63`。
B=`C:/Users/94720/.codex/worktrees/cfd-service/数字汽车`；下列源码行号均指 B 冻结实际文件，未导入或执行它们。E24=`C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-24`，48项输入快照及原路径/hash见 `e24-input-manifest.json`。

| 决策 | 最小选择 | 当前事实 / 放行条件 |
| --- | --- | --- |
| 权限 | 原 binding + 独立维护登记 + 实时身份读回 | job Artifact 的 approved/verified/布尔值不证明审批或全写者隔离 |
| 时间 | 原 block 起点 + guest 绝对 deadline 握手；三方 watchdog | 不能比较 Windows/Linux epoch，不能在 manager/helper 重开7200s |
| continue | 显式、同 study、父链核验、同 claim 下准备并发布新 job2 | 当前 `configured_action:760` 直接拒绝；中断只留不可运行 intent |
| 完成 | native 停写/退出证明 → Windows 完整接收 → 冻结 control/manifest → 外部 receipt | 当前 `verify_external_seal:550` 不确认完整执行；ACK/wsl exit均不足 |

## 1. 不可变输入与不改变的合同

`job.py`：56617B / `a917c5c9a62f102e12e7f387329301dff705170bf7c8f3793c76e81cf54268bf`；`linux_job.py`：65028B / `8acddb56f8282eac1b47e896b91306113094992456f2140dfe4f2b5f653e0a35`。Task24首稿捕获的10项源码均与 E7/recovery-handoff/source-manifest 一致；本次correction不重读移动源码。
四冻结契约 `contracts.py / cfd-job-2 / cfd-sixwrench-evidence-1 / aeromap-component-cell-2` SHA256依次为 `e221c666d418752f8ea7d349152a0d309f10653395f02a2548e80bfdf36c33a2 / f08b12cdeb7b441277568cb06df24030521ad2f9004177c2dad30475dce6e96b / 22f8846edfddb07211018dda6e1b244efe670f43fe46493c9d870a522f74adf9 / f487eba9ae5611b601c70f2dc366f1cbd7f08fc319092b53b101b315a2cdf473`；本提案不修改或默许修改它们。
权威为 [DES-009 §10](DES-009.md#10-cfd-task4自有作业有限执行块与可核查恢复)、[DES-026 §12](DES-026.md)、[DES-029](DES-029.md) 与 [job-lifecycle](cfd-contract-examples/job-lifecycle.json)；13态46边、D20、precommit/external-receipt方案保持。E7 runtime-interface-draft 旧 project-quota 候选不能覆盖当前代码/Task23。
预算保持：1case/1solver/0LLM/并发1，workers≤6、M≤34359738368B、output≤53687091200B、block≤7200s、solver≤1800s、log≤67108864B、grace≤5s。agent的4h是调度窗口，不是 CFD 预算；按父级C/task7-timing-clarification.json，Task7 attempt1为15:17:21.4536506+08:00起、**19:17:21.4536506+08:00截止**。此前17:17的说法混淆两种时限；历史报告保留。实际CFD执行块未启动、native solver runs=0；7200/1800上限不变，不重置或延长任何实际CFD计数。
Task23精确只读候选为45385B / `8e2b416da5630a126cf428b1e92611632a08f66ffe4ec37ea00303aba098626b`，候选2 DynamicUser+private persistent ext4 仅 **PROPOSED conditional**；须 fresh DS门及未来用户批准的 superseding Task19，当前 backendSelection=null。本文不自批候选或精确部署配置。

## 2. binding 的精确形状、来源与信任

沿 `linux_job.runtime_binding:600`，恰一个 input Artifact role=`service_runtime_binding`，真实 path、bytes/hash；不新增 job2顶层/结果/map/schema。下列均是**恰好这些键**，未知/缺键拒绝；外层 job2仍由冻结 parser负责。

| 对象 | 闭合键 / 值与来源 |
| --- | --- |
| binding | `mode,jobId,runId,generation,nonce,approvalRef,bridgeSha256,helperSha256,linuxSourceRoot,linuxJobPath,managerSha256,pythonSha256,windowsRoot,windowsPartition_bytes,diagnosticReserve_bytes,stopSealReserve_s,lease_s,storage,programs,libraries,environment,adapterEvidenceRef` |
| 身份/程序 | mode=`explicit_configured_manager`；job/run/generation等于job2；nonce为owner新建UUID文本（防陈旧关联，不是管理员身份认证）；helper/bridge/manager/python hash来自维护登记并核实读字节。SourceRoot固定冻结B，JobPath是该Windows包的精确Linux映射；无任意路径/命令 |
| storage | `backend,root,mountId,rootInode,device,backingFile,backingInode,allocatedLimit_bytes,perFileLimit_bytes,inodeLimit,partition_bytes,directoryLimit_bytes`；除backend/path外为严格正int；mount/device/inode/实际容量必须实时核，不把请求值当事实 |
| programs / libraries | programs键恰 `blockMesh,checkMesh,simpleFoam`；每项及libraries非空数组每项恰 `path,sha256`。固定OpenCFD v2606路径/依赖闭包，实际同句柄hash；拒重复路径、alias和可写祖先；MPI缺失拒绝请求，不fallback |
| environment | 恰 `WM_PROJECT_DIR,FOAM_ETC,LD_LIBRARY_PATH`；沿当前固定v2606绝对目录，逐个路径比登记，拒空段/穿越/动态注入；不继承shell环境 |
| 空间/时间 | W=windowsPartition_bytes、L=storage.partition_bytes；L+W≤requested output；diagnosticReserve在W内，0≤reserve<W。stopSealReserve_s为显式请求，grace≤它<wall；0<lease_s≤grace；无新增默认值/资源floor |
| approvalRef / adapterEvidenceRef | 分别为input Artifact的environment_authorization / installed_adapter_evidence；前者保留现有键 `decision,scope,jobId,runId,generation,helperSha256,runtimeBindingSha256`；后者保留 installed_adapter:682 的七键及固定版本。二者都是待验证原件，不自带审批权 |

输入统一 strict UTF-8、重复键拒绝、有限数、bool不作int、UUID/小写64hex、现有解析大小/深度上界；所有Ref唯一解析到本包Artifact，拒inline模拟审批、跨run、hash不符和未知路径。现有 path前缀字符串判断须改成逐组件/同句柄身份检查，不能靠 `.absolute()` 或字符串包含保证无alias。
**受信源选择（新增的是维护策略载荷，不是第二中央job schema）：**未来固定Linux `/etc/vehicle-cfd/runtime-policy.json`，root-owned普通文件、nlink=1、无symlink、无group/world写/额外可写ACL，祖先同样不可被非维护者改写；以打开句柄读身份/hash，检查前后未换。当前不存在可用登记的证据，配置/安装不在本任务内。登记读取结果的Artifact role=`runtime_authority_proof`，闭合键为`configId,registrySha256,entryIndex,jobId,runId,generation,bindingSha256,approvalSha256,evidence`，identity来自上述打开句柄/匹配entry；不写approved布尔值。
文件闭合键为 `entries`；每个entry恰 `configId,jobId,runId,generation,bindingSha256,approvalSha256,evidence`；evidence数组每项恰 `id,sha256`。configId是维护配置的非空唯一id（区别caseTable.configId几何配置hash），无自hash字段；entry精确匹配run、binding/approval原字节hash，并固定adapter、安装/隔离/Windows范围/发布能力证明原件的id/hash；不得让job指定策略文件位置、替代登记或选择一个“看起来相同”的entry。
唯一维护者在未来已获用户授权的安装/维护动作中登记这些字节；`decision=approved`只与登记比对，不解释为新的人类授权。Linux `runtime_main` 在inspect/execute/snapshot/cleanup各入口独立查登记；Windows `inspect_runtime`先作纯格式检查，再直接走原inspect桥取得可信读回，交给`validate_runtime_authorization(...,native_authority=读回)`交叉核对后才允许manager；避免inspect与validate互相递归。cancel/status沿原已冻结owner授权快照核同tuple且不重开block；只读查询及迟到安全清理采用下节独立action deadline，活动计算/导出/封存仍受原case deadline约束。无新密钥/签名/认证框架。
信任假设明确为本地获权operator、root/system manager和Windows配置维护者诚实；不承诺对恶意root/宿主管理员或篡改已受信协调器的防护。普通job JSON/LLM/fixture不在此边界；维护登记hash只能防job替换，不能证明内核已经实施限制。
Windows范围沿D20：固定 `%LOCALAPPDATA%/vehicle-cfd-offline-service` 下全部本job写者都受信且走同一LogicalWriter，包括claim/owner/journal/临时/失败/复制/receipt；登记协调器PID birth/exe及根、祖先、卷/file-id、ACL/alias、持有写句柄清单和固定helper写路由。claim只排除合作协调器；无法排除未登记job writer/alias或不明写句柄即blocked/3，运行后丢失则unknown/8；不声称全机外来进程硬排除或FS quota。

## 3. 候选存储与代码不兼容点（不据此启用）

继续使用现有 NativeStorageGuard / BoundedFilesystemGuard，不另建backend框架。其backend文本 `persistent_loop_ext4_inode_fsize_dirlimit_v1` 只能是待准入标签，不是已验证能力；候选2通过门后，binding解析/guard精确路径拟改为 `/var/lib/vehicle-cfd-owned/<runId>/payload.fs` 与同父`payload.img`，父root-owned0700，按候选2只映射该job根。当前`:628` flat paths、`:705/:774/:961` UID1000及`:484`所有权检查均不兼容，须明确改为manager分配的真实动态UID与私有映射核验，不能只删掉UID检查。
候选参数 P/N/f/d/C_linux/实际挂载、UID与filter、全增长API、kernel/FS版本及flush链均**缺失**；绑定预期值与实际事实分别保留。N取实际f_files；d=k*1024非零且按实际block size对齐；全写者hard FSIZE=f、初始文件≤f/目录≤d、禁其他类型/旁路/旧UID访问后，才可用 `L_bound=P+N*max(f,d)+C_linux≤L`；不是只检查supervisor rlimit就true。
Task23 repair-r2正在补全**所有helper合计**64MiB日志计数，本次不读取其移动提案，精确live proof仍待交接；per-file FSIZE不是aggregate log cap。内部grant如委派日志份额，只能从同run现有journal已持久预扣的`log_bytes`剩余额度划拨，sender扣除后receiver才能用；全部helper/bridge/manager/query/安全清理共用已记录用量与reservation，不能各进程重开64MiB。动作DA不重置日志账；剩余不足则明确诊断/保留unknown或partial，不假造日志完整性。
这些明细用既有Artifact role=`native_storage_proof`承载，其精确证明内容沿Task23 §8，不在本文复制一个存储schema；registry.evidence固定其hash，limits.disk数组中相应snapshot.writerIdentityRef及usage.storageProofRefs引用真实读回原件。`hardLimitVerified/logicalBoundVerified`由checker推导，用户声明不能驱动guard。当前guard漏C_linux、全写者/类型/增长/目录初值/UID复用证明，不能正向放行。
仅W/L及诊断reserve来自已接受DES009 §10.3.1；C_linux是候选2中L内的管理字节组成，不是新增partition/预算。P和导出raw副本并存分别计，镜像不退款；guest有限块不等于宿主VHD/NTFS物理硬quota。失败保留唯一raw。

## 4. 单调 deadline 握手与所有权

`execute:586`的host block_started是显式start/continue动作解析前起点；DH=Hstart+requested.wall_s。status/preflight及cancel控制动作不获得新执行块；重新start不能覆盖/重启原run。原BlockBudget改接受该started/deadline，不能构造时重置。`budget.solverCalls`按允许上限，实际槽来自journal/usage；此解释存在下述D24-01冻结validator冲突，解决前不得称首run可用。guest全程固定CLOCK_MONOTONIC，boot/time namespace身份一致；UTC只作审计。
查询/安全动作另由host `execute(action)`在解析前记录Ha；从该run已经冻结且核验的requested policy取得限额，status/preflight的DA=Ha+requested.wall_s，cancel的DA=Ha+min(requested.wall_s,requested.cancelGrace_s)。这是动作等待的上限，不创建case、不预扣solver槽、不改case Hstart/DH/DG/累计预算，也不刷新执行lease。无有效冻结policy时明确诊断/拒绝，不新增默认值。sealed/expired run仍可在DA内检查原件；不能用旧DH已过这一事实禁止报告读取。
caller顺序：`execute`先按原五动作分流，再调用`configured_action`相应只读/安全分支；status只读seal/control/live journal/退出证据，preflight只观察合同与当前能力，不把sealed/expired run当待新建case要求fresh空根，也不创建根、启动manager或进行新case deadline握手。`inspect_runtime(...,deadline=DA)`仅承载本动作查询等待；对活动start内部的preflight/inspect，传入的仍是原case DH而非新DA。`execute_configured`中的snapshot/execute/export/seal始终只用原DH/DG，过期禁止继续。
response责任：host返回tuple中的exit为本次操作观察结果；status完整读取可exit0，同时原record的execution/recording/contractExit仍保持原run事实；preflight缺能力仍3、无法核归属8，查询自身超时可124并在reason明确action超时。不得把查询exit0、cancel accepted或清理成功写成原run exit0、改其预算/质量结论；所有说明沿现有返回Record/reason/原control与journal原件，不加job2字段。
迟到orphan的cancel允许在DA内按原owner tuple及实读身份作**安全停止/核空**，即使旧DH已过；这不是继续计算/导出/完整封存的授权。host以reason/firstCause及既有live journal记录原caseBudgetExceeded与实际elapsed；身份/退出/旧记录不确定仍unknown/8，清理回执成功也不追认原预算通过。`configured_action(cancel)`负责选用该安全停止路径并核原manager身份，`inspect_native_cleanup`仍只读核空，不因查询而发信号；已有`_stop_owned`若复用，须显式接收`stop_deadline_s`，活动调用取原case最早截止、迟到安全调用取DA映射，不覆盖对象保存的原DG。旧seal/control不回写，新增安全动作证据只追加已有计费journal/原件；DA到限仍未核空保留unknown和占用，绝不重开solver。
新增帧限于当前inspect输出与execute stdin/stdout，不新建通信API。公共五动作和原lease/cancel五键保持；所有新帧均携带jobId/runId/generation/nonce，未知帧拒绝：

| 帧 | 除四项tuple外的闭合键 | 来源/规则 |
| --- | --- | --- |
| sample（inspect输出内） | `event="deadline_sample",sampleId,bootId,timeNamespaceInode,guestSample_s` | guest实时取G0；host记录请求前H0/收毕H1；sampleId一次性UUID，绑定登记的该run，换boot/namespace失效 |
| grant（execute首个stdin帧） | `action="deadline",sampleId,bootId,timeNamespaceInode,guestDeadline_s,hostRemaining_s,hostRoundTrip_s,clockAllowance_s` | R=DH-H1；DG=G0+R-e；RTT=H1-H0；e为有依据的时钟速率/读数误差上界，不从用户布尔值产生。所有量finite秒，R>0、RTT/e≥0；不传host绝对epoch |
| ACK（execute stdout） | `event="deadline_ack",sampleId,bootId,timeNamespaceInode,guestDeadline_s,guestNow_s` | guest核首帧/run/clock，立即读Gnow并冻结DG；同tuple重复只可相同或更早DG，不能延长；旧sample/grant拒绝 |

G0发生在H1前，故在校准时钟速率前提下 `DG`保守早于DH；grant传输、manager启动和快照延迟自然消耗`DG-Gnow`。不可在接收时做 `now+R`；不可把DH数值直接交guest。时钟漂移/暂停语义的可验证e、对应WSL实际调度条件目前**缺失**，没有依据就不宣称全阶段硬deadline已证明；不任设安全秒数。
Windows configured_action唯一拥有DH、总日志/接收/seal预算和cancel绝对时限；Linux OwnedSupervisor唯一拥有DG及stage/solver最早deadline；既有systemd manager独立兜底整个原owned control-group。`_bridge_argv`不再把完整wall给RuntimeMaxSec：在固定helper的runtime_main受信manager分相先核grant/登记，以当时DG-Gnow扣已登记stop/seal余量设置RuntimeMaxSec/TimeoutStopSec（grace内），再进入同一execute_configured非root相位；不新增常驻服务或自动下一块。
manager启动/ACK迟到必须读回实际unit invocation/计时范围，证明其最迟停止含grace≤DG；不满足即不启动stage并清理自有组。DG已过或host收ACK时Hnow≥DH-stopSealReserve，拒绝新工作；ACK不是完成。该分相沿同execute动作：root只校验/启动/等待原manager，service内同execute_configured按真实非root动态UID执行；root绝不进入solver，退出后只读导出原根。manager受信分相是当前尚缺的连接，未证明systemd启动延迟/停止上界就保持blocked，不能靠重设duration掩盖。
solver启动槽先持久预扣；Dsolve=min(GsolveStart+solverWall_s,DG-stopSealReserve)。manager分相沿同一root helper循环独立监视DG/Dsolve与lease；solver_slot_reserved原event补guestStart_s/guestDeadline_s，须manager先核并通过原stdin回`action="solver_deadline_ack"`加原四tuple及`guestDeadline_s`的闭合帧，guest收到相同/更早值才exec；丢帧/迟到不启动。manager崩溃时host与guest的原watchdog仍止工作，guest主supervisor退出由原KillMode=control-group停成员；三者同时失效或OS不响应属实证缺口，不能声称硬实时保证。所有等待/复制/线程join/校验均受当前剩余时间限制，manager/guest不能另加5s。活动case的取消由原host首次收到请求时HC固定，停止+证明截止≤min(HC+grace,DH)；Linux以保守映射后最早deadline收缩。若接请求时已过旧DH，则仅按上述DA进行迟到安全清理，原case已超时/unknown，不把DA反写成DH。lease丢失需留“检测时间+终止+核空”的总量≤grace，当前lease≤5本身不充分。
host丢失/bridge EOF→_Lease失效停止新stage；guest监督者停自有成员；监督者死→原manager停整组；host只可通过已登记manager身份路径查询/停止原unit，不按PID/名字扫杀。无bridge或迟到ACK不能取得空组/线程退出证明时unknown/8，保留claim/raw和实际超时量，不延期。现有阻塞readline/pipe write、队列put、listener.accept、join与_stop_owned须按caller传入的对应deadline有界：活动执行用原DH/DG，只读查询/迟到安全清理用DA及其保守guest映射；仅daemon标记不算退出证明。

## 5. 显式 continue 的一次提交

复用 `claim:380` 与 LogicalWriter；claim需在Windows持有真实不共享写/删除的打开句柄直至完成，持久active.claim内容+native_owner birth/exe核验。仅create-new文件后关句柄不是持锁证明。bootstrap须先持空claim句柄，计算并在新writer的有界journal预扣claim内容及journal自身后才写claim；旧claim重开必须核其历史收费。claim与外部receipt仍属W，LogicalWriter仅补固定service-control目标路由（active.claim、该run的seal临时/最终文件），沿同journal.rootId/file-id计费与重开，不另加账本。遗留claim必须先证明旧owner和全部writer已死、原native cleanup、卷/根/file-id一致，再在同一exclusive句柄内显式reconcile；不能unlink重建制造并发空窗。

| 顺序 | 持久数据与提交点 | 中断/冲突行为 |
| --- | --- | --- |
| C0 只读核父 | 显式continue原tuple；旧input/policy/case/parent chain、全Artifact hash、cleanup、journal连续seq/hash、reservation及实际长度核准；同study/case/输入及预算规则，checkpoint不复用 | 任何未知累计/身份、断链或活旧writer→unknown/8；父旧字节/状态不改，无新run发布 |
| C1 排他准备 | 同global claim下生成新UUID runId/nonce，generation=parent+1、parentRunId=旧run；fresh preflight及新授权登记；新`<runId>.partial`由同LogicalWriter写 | 不能用旧binding/approval冒充新run授权；预检失败保留原记录，无solver启动 |
| C2 冻结intent | 新input Artifact role=`continue_intent`，键恰 `opId,jobId,parentRunId,runId,generation,studyId,parentJournalHash,parentUsageRef,parentCleanupRef,inputInventoryHash,policySnapshotHash`；Ref指新包中逐字节复制的父usage/cleanup Artifact，计W；不存在新中央schema | intent及子journal只是prepared；无提交标识不允许start/status当有效子run；失败预扣不退款 |
| C3 发布子job | control.recovery沿原六键：action=explicit_continue、parentJournalHash/cleanupConfirmed及累计真实值；child job2沿原13顶层键。新policy保留相同maxima/requested/parallel/case，storageReservations随新run真实根更新并重新hash，不复用父根限额；全部冻结、flush/hash，再同FS no-replace将prepared运行目录发布为`<runId>`（与后续其内部package.partial封存分开），父目录durability确认是唯一commit点 | 不改父control、不改study清历史；existing目标/过期generation/ENOSPC保留prepared与claim；原子发布或durability不确定则unknown，不能假定未提交重试 |
| C4 执行边界 | 显式continue调用可在commit后进入同configured_action的start路径，仅一次；新块DH从本次动作起点算，准备耗时已消耗 | commit后崩溃不自动求解；重开仅查询/显式reconcile。opId/parent hash已提交则返回同child，不再创建第二child |

累计只从核准父链读：child.budget.cumulativeWall_s / cumulativeSolverCalls继承父**最终累计**，新BlockBudget只加本块实际wall/已预扣slot一次；失败启动仍占slot。usage.cumulativeCpu_s以原cgroup cpu.stat实际积分、cumulativeOutput_bytes以可核journal的实际正向字节历史累计；live/pending/未决reserve另列，不用累计量替代live容量。未知写入/CPU/停机区间不能填0或满预算伪造实测，须显式reconcile证据后才允许此严格continue。
父封存job不可追加修改；新intent保存父journal截点及复制原件hash，新recovery.parentJournalHash必须一致。跨故障计数不因换run或失败归零；未知reservation保留收费直到逐文件证明，禁止自动退款。多个失败块的末窗不能拼成收敛/质量pass。

## 6. native cleanup → Windows receipt → full seal

| 顺序 | 唯一负责者及证据 | 状态/数据限制 |
| --- | --- | --- |
| S0 停写/最终读取 | OwnedSupervisor wait全部stage；最后cpu/memory/disk/log/raw长度/hash持久化；sampler/lease/control线程有独立stop+join回执 | native `finished.cleanupConfirmed`只是候选，不证明supervisor自己退出 |
| S1 native退出证明 | host经原cleanup action调用inspect_native_cleanup：核boot、unit InvocationID、原PID birth、原cgroup inode及递归子组populated=0/cgroup.procs空，原组不存在时须manager记录和全部登记birth退出共同证明 | 动态UID须与原unit实读一致；当前helper只核subgroup、缺sampler/递归组和systemctl失败检查，须补齐；无权限/被替换/boot变→unknown |
| S2 完整接收 | 受信只读export helper在原持久根停写后读取；每个artifact_end与事先冻结native inventory逐项核长度/hash/唯一性/无漏多项；LogicalWriter预扣实际副本、journal与reserve | 当前导出在supervisor尚活时完成；可先传原始chunk作partial，S1后必须重验冻结清单。cleanup读取者/export自身也登记身份并wait退出，不要求它们在被观测旧组里 |
| S3 Windows receipt | host确认bridge/readers/controller/export/sampler退出并读最终资源。写既有Artifact role=`cleanup_receipt`，其闭合键为`jobId,runId,generation,nonce,nativeProofRef,windowsOwnerRef,processReceiptsRefs,threadReceiptsRefs,resourceRefs,inventoryRef,reason`；各Ref解析到同包冻结原件，不含自证布尔；control.cleanupRef指它，usage.storageProofRefs固定原件 | 不是一个用户可填verified=true；checker从实际原件推导；资源缺失保留native exit0但工程不COMPLETE |
| S4 冻结包 | 固定layout为run_root中的`package.partial`→`sealed`，live journal/claim/外部receipt在包外且仍计W；同LogicalWriter把全部输入、原场/日志、安装/权限/时钟/资源/cleanup、父链复制件和journal截点列入job2 Artifacts，按相对path排序，拒漏项/重复id/path。control=sealing、sealRef=null、completeness=full或partial | journalRef指**冻结截点副本**，封存control/manifest不得再被写；manifest不列自身或外部seal receipt；qualityRef独立，不填质量通过 |
| S5 发布 | partial内逐文件flush/close/重开同句柄核bytes/hash，manifest.tmp→manifest.json no-replace并同步目录；再partial目录→final sealed目录 no-replace，同FS、同步父目录、全引用重验 | 当前rename_no_replace:111只处理MoveFileExW/WRITE_THROUGH，目录持久性另缺；Linux分支未选，不能将函数存在当实际发布能力 |
| S6 外部提交 | `<runId>.seal.json`沿原10键：runId/generation/completeness/manifestPath/manifestBytes/manifestSha256/inputInventoryHash/policySnapshotHash/verified/reason；精确final manifest字节hash，exclusive临时写、flush/读回/no-replace/父目录同步后读取校验 | verified是checker输出而非输入权威；full+所有资源/退出/原件通过才承认execution=complete/recording=sealed；partial seal绝不completed |

同一journal不做自hash：S4封包的journal快照只到已持久截点；S5/S6操作继续记现有包外live journal并计W，最终读者结合外部receipt/live尾账核对，不把它倒写入manifest的journal hash。external receipt、manifest和journal追加本身均事前预扣。无第二账本；immutable包与持续记账文件范围必须由唯一writer固定。
S6的manifestPath沿当前verify_external_seal要求存manifest文件basename；receipt位置由固定run目录导出，核canonical父目录身份，不能接受任意同名文件。S3停的是旧工作/采样/读线程，host协调者仍在；从原controller有界交接到主循环非阻塞检查同一cancel管道，直到S6提交锁内最终判定取消/超时；不因封存关掉取消入口，也不启动新worker。raw/source不因导出退款或删除。publication capability必须来自真实目标卷/no-replace/目录与设备flush链及崩溃证明；当前这些是**缺失**，不能把一次重读或ACK当断电durable。
崩溃/ENOSPC/hash错/陈旧目标：保留partial与原raw/未决收费；发布final但没有有效receipt仍unknown；不能覆盖冲突目录或COMPLETE标记。firstCause/secondaryCauses保留，退出优先级沿DES009：8 > 5 > 124 > 4 > 2/3/6；quality/resource不完整另沿7，不重写native exit。只能显式reconcile已完整seal，不重跑solver。

## 7. 实际函数归属及最小签名变更（均为提议）

| 当前函数（B行号） | 精确责任/最小增量；caller |
| --- | --- |
| job.execute:585 / configured_action:721 / inspect_runtime:694 | execute持有活动case原Hstart/DH并按动作派生DA；inspect_runtime新增keyword `deadline:float`，由caller传DH或只读DA；configured_action先路由查询/安全分支，再走start/continue的case检查。continue按C0–C4，status不受旧DH封锁，迟到cancel仅安全清理；ACK/操作exit不改原run结论 |
| job.validate_runtime_authorization:683 / linux.runtime_binding:600 | 前者加必填keyword `native_authority:Record`并返回Record，inspect_runtime直接取得读回后调用；后者仍只解析当前binding；新增唯一窄helper `linux.read_runtime_policy(value,binding,package_root)->Record`，runtime_main每动作调用，禁止job注入路径 |
| job._bridge_argv:659 / linux.runtime_main:888 | _bridge_argv仍构造固定argv；execute从直接systemd-run改进同helper受信manager分相；只加 `linux.enter_configured_manager(value,binding,grant)->int` 组织原systemd-run调用，所有配置事先批准，无安装/mount接口 |
| BlockBudget:331 / linux.OwnedSupervisor:276 | BlockBudget构造新增keyword `started:float,deadline:float`；OwnedSupervisor用 `block_deadline_s:float`替换block_wall_s；均只接受对应本地clock域绝对值，不改solver/log/slot规则 |
| linux._Lease:725 / execute_configured:755 | _Lease增加上表grant首帧核验，握手完成才run_case；execute_configured新增keyword `deadline:float`，从grant取得并传入supervisor；snapshot/export/等待共享它，不能重新started+wall |
| claim:380 / LogicalWriter:129 | claim新增keyword `expected_owner:Record|None=None`支持显式原claim核验并持句柄；LogicalWriter复用write/_reopen，补固定目标`write_service_control(name:str,raw:bytes)->None`及既有operationKinds的rename/reconcile与外部receipt计费，无额外事务类 |
| job.preflight:445 | 当前`:473`无条件拒绝非空policy.storageReservations；需按既有BudgetPolicy定义核真实snapshot并接registered checker，不能保持拒绝后另绕preflight或放开schema |
| linux.storage_from_binding:670 / guard.verify:475 / CgroupBinding.verify_scope:200 | 保持API，改核可信登记+实际动态身份/全写者/limits与候选proof，guard不由布尔授权；只在23门及19替代提案获批后支持该实例 |
| linux.inspect_native_cleanup:955 / job.verify_external_seal:550 | 保持signature，前者补S1/线程原件，后者补完整Artifact inventory、资源/cleanup及尾账验证（包括cleanup_receipt的上述Ref，不信声明布尔）；成功必须返回executionVerified=true且contractExit=0，当前始终false不能沿用为成功 |

**契约delta审计：**载荷形状都走现有Artifact/control/policy及内部bridge，无schema新增键；但有一个必须先串行解决的语义validator冲突，不能笼统宣称四契约无需改。binding的path/UID策略、内部帧和函数实现需单独登记此提案后再修原文件。若冻结validate_job对新role、journal截点或precommit引用的实际约束不能表示这些载荷，须先报出具体pointer/现有拒绝分支并交串行合同补丁；禁止实现者自行改schema。已核`contracts.py:274–365`允许Artifact.role文本、原件bytes/hash与唯一Ref；`job.py:466–472`严格核JobControl/BudgetPolicy现有defs，新帧/receipt不塞进它们。`:473`是实现拒绝分支而非schema缺键，须在原job.py修。
**D24-01（必需的独立串行补丁决策，未采纳/未改）：**冻结`contracts.py:361–362`以`cumulativeSolverCalls < budget.solverCalls`拒绝。首run cap=1、尚未启动累计=0会被错拒；反之cap=0、累计=0目前可解析而OwnedSupervisor仍能启动1次。建议协调者明确budget.solverCalls是请求上限，批准后仅移除该跨上限/实际值的错误比较，实际累计不减约束移到job.py读取journal/usage逐项验证；并在job.py使solver上限0确实禁止launch。三个schema形状及预算数值不变。此语义修复现由sourceB独占合同实现写者另行处理；本角色不改四契约、不读取移动源码、不宣称其修复结果。本文保留E24首稿冻结分支作为问题依据，禁止预填累计1或把cap0当cap1绕过。
主资料仅复用已捕获原件：E19/primary-docs/systemd.resource-control.5.txt（DelegateSubgroup L1488起）、E23/man5-systemd.exec.5.gz.txt（DynamicUser/LimitFSIZE L1038起）及refinement-r1/fsync.2.gz.txt L69–74（文件fsync不保证父目录项），原字节/hash在E24快照；没有新外网研究或本机OS配置试验。
**尚需精确决策/证明：**23候选2门；用户批准19替代配置（精确UID/映射/filter/固定依赖及P/N/f/d/C_linux）；可信registry实际维护路径/权限与Windows全job writer清单；时钟e/manager启动停止界；全根/进程/线程退出及publish durability实证。它们不是“只等权限”：当前API的软件连接也确实未实现。

## 8. 独立设计算例、物理约束与有限交付

下表数值均为assumed synthetic夹具，与E7/E23脚本独立编写；仅运行E24整数/有理数/字节hash设计QA，不运行native、solver或旧测试套件。

| 正例 / 反例 | 可测判据 |
| --- | --- |
| clock offset | Hstart=100,DH=7300；H0=118,H1=122,G0=900000,e=0→DG=907178；guest在900005收grant只余7173s。负例用now+R得907183、或直接DH=7300，均拒绝；实际e缺失不可启用 |
| late ACK / cancel | reserve=10仅作夹具：Hnow=7291≥7290即不启动；HC=7298时最终停止证明必须≤7300，不能延至7303。ACK accepted且cleanup缺失仍unknown |
| cumulative crash | 父累计wall=143、slots=2、CPU=31、output历史=900；新块失败增wall=7、持久预扣slot=1、CPU=2、实际增长=40→150/3/33/940；未决写reserv=60保留收费，未核清不能continue；中断prepared不改父hash、不产生有效child |
| hash cycle / stale conflict | 先固定control(sealing/null)、journal截点和raw，manifest仅hash这些，receipt再hashmanifest，依赖图无环；把receipt列回manifest、将control.sealRef回写、旧generation receipt、existing final均拒绝 |
| authority / incomplete inventory | binding/approval任一字节替换而job自行重算hash，仍不匹配trusted registry；丢一个raw、伪空cgroup或仅wsl exit0均不得full seal；完整synthetic包仅通过设计字节校验，不证明OS能力 |

物理边界检查：SI、右手Z上/X前/Y左；气动力N、矩N·m且空气作用于车体，`M_CG=M_Q+(Q-CG)×F`只移一次，消费端ComponentAeroStageProvider唯一施加，显示不施力。`P=F·v_CG+M_CG·ω`同frame/共点；相对风决定q，有风可正功；拒绝步不提交燃油/热/能量，存储失败不能产生新接受物理样本。
本提案不选新积分器：降阶ODE、刚性轮胎/接触、多体约束、离线steady SIMPLE/RANS、回放分别处理；monotonic资源钟不是物理时间步。未来数值更改须显式/隐式稳定性、刚性/CFL、缩放线性系统条件数/残差核验，不能据本次clock算术认证。气动只在几何/姿态/Re/地面/车轮等有效域；轮胎只在获准载荷/滑移/温度/接触域；标定、惯量、轮胎参数和独立实验数据**缺失**，不补厂家数值。
未来验收仍需：独立坐标/力矩/功解析oracle归一化≤1e-10、光滑恒力位置/速度≤0.1%、封闭系统10s能漂≤0.1%、h/h2/h4末两级≤1%、同工况三级网格关键系数末两级≤2%，非单调/统计不稳定不得pass；匹配几何/Re/边界的独立实验holdout及冻结整车≤5%门另验，标定集不能复用为验证。本轮均NOT_RUN，不修改profile/来源/质量门。
有限DoneClaim仅为“此接口提案、冻结输入和独立设计算例已交付”；实现、可信配置、native时限/限额/取消/崩溃/持久化及科学验收均未完成。生产链实际会话metadata为gpt-6.1-sol/high（见E24 context）；fresh DeepSeek设计门待执行，不自审通过；后续两道DS门仍须标两关同族，第三审计disabled/reserved。本任务止于此文和E24证据。


## Task20 implementation supplement (2026-11-01, separate candidate)

This appendix does not revise the frozen proposal or approve a runtime. Current implementation candidate: tools/cfd/job.py, linux_job.py and task20_* helpers; bounded nonprivileged component evidence and concrete source/dependency/apply-rollback review bundle are under task-20/implementation/resume-2/implementation-continuation.

Protected registration, DynamicUser HELLO/kernel identity and single fresh-root FD handover, aggregate slice readbacks, original-clock/solver ACK gates, same-writer log grants and charged held claims, continue publication and receipt/seal byte checks are implementation candidates for review. The public start guard remains exit3/solverLaunches0. No root apply or native solver was run.

Production job/configuration, actual finite-image N/P/block/directory/external-object bounds, all-writer filter/FD proofs, measured clock/stop bounds and Windows publication/full flush-chain receipts remain missing. The numerical capacity example is explicitly assumed, not actual configuration. Root Task25 owns native apply/proof; root owns later serialized central QA. RuntimeEnabled/runtimeReady remain false, scientific status unvalidated and every frozen threshold remains unchanged. Independent Flash/high review is pending.


## Task20 resume continuation (2026-11-01, resume-20261101T051725Z)

Implementation candidate only; no environment authorization, runtime readiness or scientific acceptance. The existing startup helper now attaches one original LogicalWriter journal using an exact reviewed source/resource manifest and an already sampled absolute guest deadline. The root manager must match the live owned aggregate slice, PID birth, MainPID and InvocationID. Private initialize/probe/collect/rollback frames bind the same owner tuple and request hash; replay, extra deadline fields, replacement managers and log regrants refuse.

The CLI entry is tools.cfd.task20_initialization initialize --request <request> --journal-root <existing journal root> --manifest <manifest> --manifest-sha256 <reviewed bytes hash> --deadline-s <original guest end>. Later phases use its inherited private stdin. JSON cannot manufacture root authority or create/reset the journal. A finite non-root maintenance probe reuses the existing HELLO/ready/single-root handover and frozen sandbox properties; it has no solver route. All root helper/query/cancel output, native diagnostic bytes and control frames consume the original shared grant. Native owner session/group identifiers are actual kernel readbacks rather than PID-derived guesses.

The current review package and raw QA are under the workbench evidence directory three-qt-full/resume-20261101T051725Z/task-20; FINAL-BUNDLE.json names the current bundle. Numeric envelopes are requested values; UID, ACL, filesystem geometry, supported clock/stop bounds, full target namespace closure and flush-chain facts remain unavailable until authorized Task25 originals. Historical dependency stat metadata is retained only as historical input. Public start remains guarded. Structurally malformed outer JSON keeps the frozen parser exit2; well-shaped unauthorized/configured-start refusals remain exit3 with solverLaunches0. Independent review and central Task20 QA activation remain parent-owned and unperformed here.

## Controlled runtime source checkpoint (2026-11-03)

Status: **UNRESOLVED_CONTRACT; SOURCE_READY=false**, not full Task20 completion. Evidence: `.omo/evidence/three-qt-full/controlled-runtime-completion-20261102T223931Z/`. Local RED/GREEN repairs preserve the original absolute native deadline through preparation, snapshot and export, reject a zero solver cap before native inspection, retain unknown ownership when the original cgroup disappears, and reject unlisted seal payload. The same host BlockBudget can now attach an original start/end and retain preparation time and cumulative slots. These are software checks with simulated Linux boundaries; the public configured start/continue guards remain.

Two source interfaces still require a precise contract decision before full wiring: `inspect_runtime` transports decoded authority data while `finalize_receipt` requires the in-process protected-reader origin; `checked_cleanup` requires the Windows PID/birth to have exited while S3/S6 require its coordinator and held writer to remain alive through commit. `source-gate/observations.json` records executable software probes of both seams. No bridge JSON is promoted to authority and no live coordinator is declared exited. Fresh independent review, current production/G2 closure, actual kernel capability/cleanup/publication proof and Task25 maintainer authorization remain outstanding. This checkpoint neither selects a new proof format nor authorizes a future target capture.

## Adopted authority and seal implementation supplement (2026-11-03)

The parent authority/seal disposition of 2026-11-02T23:36:50.874Z adopts the following four wording deltas. Earlier checkpoints above remain historical. These deltas change proof placement and ordering; they waive no original guarantee, resource limit, scientific criterion or environment authorization.

1. Native authorization stays on the protected reader: `read_runtime_policy` and `require_reader_authority` execute there for the exact original private seal transaction. The host uses only the outcome of its admitted directly owned channel in the original live `RunContext`. Decoded or persisted authority JSON is evidence, never a capability. Authorization is a per-action snapshot at that protected read; observed drift invalidates consumption and later actions reread registration. Instantaneous cross-OS revocation is not promised.
2. At S3 all registered N/W payload/helper processes and auxiliary threads must have actually exited/joined. Exactly the original C remains explicitly `live_sealer`, with zero payload write handles and an enumerated retained sealing-only handle set. C remains in total accounting and has an outstanding actual final-exit obligation. A Boolean receipt cannot create this live state.
3. S6 publishes an immutable full-payload byte receipt with `verified=false` under C's original claim/deadline. C finishes its charged tail, flushes, closes and exits. Only the pre-existing read-only O may acknowledge public COMPLETE after observing the original held process handle, actual birth/image/exit, final cohort resources and exact sealed bytes/tail. O writes no job file. Cold files or copied observer JSON remain UNKNOWN without authoritative historical reconciliation.
4. S3 resource originals are final only for their enumerated stopped actors and cutoff. Whole-run checking adds the same-writer live tail and O's actual closure originals. Frozen prefixes are never rewritten; bounds, zero guesses and a live process snapshot never replace required actual counters.

Implemented source seams include configured dispatch, fixed private inspection, worker-free main-loop cancellation, explicit prepared-child continuation, sole-sealer publication and the existing Qt Operation observer. The Qt source is uncompiled and unrun in this lease. SOURCE_READY remains **false**: the current producer explicitly lacks final native activation/inspection transport accounting coverage, so `final_native_usage` refuses before full publication. Exact all-native exit/resource/FD coverage, production deployment and service observer identity/source closure, continuation preparation/reconciliation integration and target flush capabilities still require review and completion. The reusable Python observer is not yet an integrated HTTP/MCP service caller; that disjoint service ownership belongs to the later task. No CMake change is requested.

### 后续所有权身份软件增量

私有 owner、登记与 seal 响应、日志、显式 continue、外部 receipt 和 observer 的相关身份比较保留 JSON 类型：布尔值或浮点数不能替代整数 generation、日志序号、预算分区或进程身份；continue 的零 pending 和既有 child intent 亦须类型匹配。S3 软件检查还拒绝声明未 join 或仍存活的线程，以及类型不一致的进程和资源原件。该增量只收紧数据匹配；模拟数据或线程状态不能代替实际内核身份、join、清理及资源原件，也不授予 runtime 权限或改变上述未完成状态。

S3 的后续源码补充：caller 与 context 共用原线程登记列表；对登记的实际 Python 线程先拒绝未启动、仍存活或重复对象，再在原截止时间内逐个执行非阻塞 `join`。封存期间固定原对象和线程身份，并按顺序对照原始线程回执；新增、替换、重排或身份变化均拒绝，不能把可能复用的 native ID 当作唯一对象集合。取消帧复用 owner 的精确类型比较，数值别名得到否定 ACK。局部 Python 线程和本地命名管道测试不证明已部署运行中的完整线程、内核句柄、native actor/FD、最终资源或发布持久性；上述原生运行、独立复核和 Task25 前置仍未完成。

父运行观察回包、observer 原身份及封存 native originals 的 operation 字段按类型精确匹配；封存采样必须保持原整数时间 namespace 身份。这里仍只是拒绝别名的软件边界，不证明真实 observer 或 native transport 已部署。

管理器传输结束区分 native `finished` 与管理器尾部完成：在原有 grant 内先消费最后一条 payload 原件预记账，管理器实际等待 native 子进程并持久化原件后发送 `manager_finished`，主机匹配 owner、原生退出值和预记账字节数，记录管理器声明的原件 SHA-256（此时只校验格式，实际摘要比对在封存前由 protected reader 完成），再发送绑定同一字节数和摘要的 `manager_finish_ack`。管理器在原截止时间内接收 ACK、已排队的 lease 或取消；主机仍须等待原始进程句柄和全部管道线程退出，并拒绝剩余帧。native HELLO 和 owner 身份的数值字段也须与实际观测保持精确类型。

封存前，protected reader 报告其同一受保护句柄读取原件的实际字节数和摘要；主机与已结束的管理器传输记录及解析后的规范原件交叉比较，并逐项对照实际收到的 `stage_started`、管理器保存的有序 actor 集、原始 supervisor/manager 身份和 inspector 的退出观察。主机要求原生 owner 先出现，stage 按 `blockMesh`、`checkMesh`、`simpleFoam` 顺序登记，solver 启动前已预留其单一 slot，成功完成时实际登记数与 native 报告的三个 stage 一致。缺项、重排、类型别名或不同原件均拒绝。关联数据与摘要不是授权，也不证明原生端点部署或全部 native actor/FD/资源已经覆盖；当前缺失 transport 范围仍由 `final_native_usage` 拒绝，`SOURCE_READY=false` 和 Task25 前置均不变。

2026-11-07 计量门禁修正：旧 `transport_scope_coverage` 可将两个 stage 自报角色和两个非负数字视为全部 transport 已覆盖，其直接调用甚至接受正无穷；现有严格 JSON 接收器会先拒绝非有限值，但有限自报仍不足以建立活动者身份、完整性或内核最终计数。当前实际 `stage_started` 和 `finished` 生产链不生成 `transportRole` / `cpuScope`，故门禁现固定返回未覆盖和缺失原因；伪造这些字段亦不能放行。未来须提供绑定原 job、进程出生身份及生命周期的实际 activation/inspection transport 生产与最终计量，核实其与 aggregate slice 计量不漏计、不重复；在此之前不得声称 `SOURCE_READY` 或完整资源账。定向 fixture 回归不是原生运行或独立复核。

2026-11-07 后续原件读取保护：`final_native_usage` 对 `cgroup.events`、`cpu.stat`、`memory.events` 要求必需字段存在且数值为有效无符号内核计数，拒绝重复字段、负数、超范围或无效内容；`memory.peak` 也须是有效无符号值。特别是缺失的 `oom` 或 `oom_kill` 不再默认为零，重复的 `populated`、`usage_usec` 或 OOM 字段不能以后值覆盖前值。超大整数和非 ASCII 原件明确拒绝；OOM 非零仍报告阶段失败。读取前后分别核对 boot ID、cgroup inode 和空状态，但两次瞬时观察不能排除中间短暂出现活动者，也不能替代持久原生句柄或完整 actor 证明。此保护不改变现有 all-native 失败关闭门。

一次独立的非 root Ubuntu-24.04 `systemd-run --user --pipe --wait` 观察中，短时用户服务位于专属 user slice，实际 `systemd-run` 客户端位于 `/sys/fs/cgroup/non-systemd`，双方 stdio 的 pipe inode 对应；服务内 `cpu.stat` 增长，但客户端只采到仍在运行时的前缀计数。该观察支持“不能仅靠服务 slice 推断客户端全量 CPU”，不证明生产 root 单元、客户端最终 CPU 或 Task20 source-ready。独占用户服务自动释放，空 slice 在确认无进程/子组后停止；原始日志 SHA256 `30e6760e76d3388b9d856a0ca306a1afac5e78316be5d319415aca9827a57175` 和探针 SHA256 `8ca4b498103c3e4512dfe4c300cce7bf38ddbeac0086e0b4cfea492d22458e64` 保存在本会话。后续只读 UNC 与 Linux inode 对照时发现 WSL boot ID 已变化；不同 boot 的观察不能拼接成同一次计量。新的有限 root 传输探针已申请但尚未取得具体许可，未执行。

另一次非 root 观察由短时进程保持 `/sys/fs/cgroup/non-systemd` 存活，Linux 与 Windows UNC 在该次运行对上 boot ID 和 inode，并实际解析四种计数字段；这是活动中共享组的格式观察，不是空组最终计数或完整资源账。较早的 UNC 读取曾因原件中途缺失失败；另一次启动探针超时，独立诊断发现普通 WSL 参数会被 shell 解释，后续使用 `--exec` 完成观察，均不覆盖失败记录。成功日志 SHA256 `d87551a46307ceaf910a9df084079a46d55a453064aaec547dc947a970a71a1b`，探针 SHA256 `c3c825849c0a600a20ca37ae6d578e756235728848ad027907e9384b5aff8f07`，原件保存在本会话。

随后单次非 root 用户态探针让原始父进程 fork/exec `systemd-run` 并对该直接子进程调用 `wait4`：服务位于专属 user slice，客户端仍在 `/sys/fs/cgroup/non-systemd`；内核返回该客户端退出后的 rusage 总 CPU 为 `0.006801 s`，服务 `cpu.stat` 从 `21158` 增至 `101292` 微秒。客户端 birth、父子关系和服务单元均在观察时核对，本次空 slice 经身份核验后停止，并只读确认 unit inactive、cgroup 不存在。父观察进程本身仅记录到活跃时 CPU 前缀，退出后的最终 CPU 未计入；不能把一次 `wait4` 或两个数字相加当作完整 actor 清单、无重计资源账或生产 root 证明。原始日志 SHA256 `f8b773bfd50106e7ee65696e873a9e3dd86478f40109000f7082c420101c5b32`，脚本 SHA256 `a66ccb56a72494bd507d2a5b209a923569a7ce4afd93035a4a47ec9ba3ab7baf`，保存在本会话。

### 2026-11-07 隔离入口与正向历史边界

非 root、仅用户自有临时文件的修复前观察显示：主线程 Landlock 后，隔离前打开的可写句柄仍可 `ftruncate`，隔离前的另一线程仍可写根外文件；隔离后新打开的根外写入被拒绝。原始日志 SHA256 `70607f2a88f364181d73079cee6452f398e9a4be89fab467a2440eb3018e8568`，绑定当时的 `linux_job.py` SHA256 `a88eec30324bbbba612f0ac7ff428dda20f0c2c2abe04bca76e8754b93d8b845`。现仅允许单线程进入，拒绝隔离前已打开的未声明可写句柄（标准控制 pipe/socket 除外），隔离后才启动租约读取线程和后续子线程/进程；读不到线程或句柄清单时明确拒绝。bootstrap 的原 `FdChannel` 交给租约，避免丢弃已缓冲取消；部分帧不能延长已有租约。快照分块检查取消和 lease，solver slot 持久化期间的合法 ACK 可以接收，过早 ACK、已失效 lease 或过期原截止时间不能授权新启动。stage 在实际启动前再次检查已观察到的 owner/截止时间；这不是异步失效与进程创建之间零间隙的证明。

另一次非 root 临时文件观察中，Landlock 下 `fallocate(FALLOC_FL_COLLAPSE_RANGE)` 成功将文件从 8192 缩至 4096 字节，日志 SHA256 `cb6c5cb2531f8bc16bcba4ba2786587339102c8d53da0660efb6bd560baf5497`；它绑定中间候选，不是最终源码运行。单次有限 user-systemd 探针启用 `SystemCallFilter=~fallocate` 后，同类调用返回 `EPERM`、文件保持 8192 字节，uid 1000，unit 回读 `not-found/inactive`，日志 SHA256 `10032de253f4e3a4e1c2a01c75cce5291c3ac2311e93c88075589ec42b2d6707`；此前以可写 `/dev/null` 为标准输入的第一次尝试被入口拒绝，失败日志 SHA256 `c84afed36da50bc2cafe4989684d9edbb581bd9ca071e0ff1bb7a7c6f10c0cfc`。这些都不证明生产 root 单元、全部写者或全部增长 API 已覆盖。

因此 `finished.finalLogical_bytes` 只记录最终可见文件/目录长度，`positiveLogical_bytes` 和 `positiveHistoryMethod` 均为 `null`；管理器不生成 `positiveOutput_bytes`，`nativePayloadMonotone=false` 且 `allNativeTransportAndUnitActors=false`。最终生产计量继续失败关闭，不能用当前大小、用户态过滤观察或 stage 自报替代全部写者的正向历史和 transport 最终 CPU。

当前候选基于 `054a840ad6c699bbca500933a60ed5c1947661d2`，`linux_job.py` SHA256 `22592e6735afb7811544722d8e5e683f23ba20e7d366bfe018f636efef3fada0`，`task20_lease.py` SHA256 `9f1a9d0035282b1a2cb9ddc75dcba7ea9f263fba850064c5289052ef9c89a780`，`test_task20_landlock.py` SHA256 `80e1529545403d34987f768a0a32e8515835dd4bbf5fed48284e00cd2fb8cdb5`。Windows Python 3.12.6 定向 85 项为 81 PASS/4 Linux 内核项 SKIP，日志 SHA256 `b51a8d5c48ce07c82b3223b8a5e9adc7a0f0dd36054ecb45e5f4659b1f420a2d`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 71 项 PASS，包含 4 项实际内核检查，日志 SHA256 `d323cbff448a672ac31515006c2882e40bbca732dd12d5578151b008c5680e38`。中央断言入口直接执行 18 项软件检查、104 次断言，JSON SHA256 `3f06d4a96e1f95d5faad303f2f607ef19678cb864592c35dccca25e85bfdd908`；不是完整 happy/failure grant、root runtime 或 CFD。原件保存在本会话持久目录。此前较宽 WSL 候选 67 项有 5 errors，涉及 Windows 路径和 maintainer 准入，日志 SHA256 `c155c0cca308925ef75e92beea2374a109122bd35bb06967bf6e403326b78124`；本次未重跑该范围，不把定向通过写成全套通过。当前修复按用户决定待统一独立复核；Task20/25 整体、Task26、部署和科学验收均未关闭。

### 2026-11-07 直接子进程 wait4 观察

管理器现在仅对自己启动的 `systemd-run` 直接子进程创建 pidfd，核对父进程、出生身份、cgroup 和同一可执行文件句柄的固定 SHA256，再独占 `wait4` 回收；原截止时间、超时和外部回收均不产生虚构的零 CPU。完成后 `nativeLauncherWait4` 连同用户态/内核态和退出值写入原 root-private payload 原件，并在写入前计入同一个管理器日志 grant；后续 protected reader 只携带该字段，最终资源消费者不将其加入账本。该观察不证明所有生命周期、进程或后代的完整性，也不证明其与 aggregate slice 的 CPU 互不重叠；不得直接相加。最外层 WSL activation、inspection 客户端、管理器自身最终 CPU 及全部 actor 的范围仍需实际生产链证明，`nativePayloadMonotone=false` 和 `allNativeTransportAndUnitActors=false` 保持不变。

本增量以 `18d530b463694a11722b91d7a5b224df0e8ba718` 为基底；`task20_wait4.py` SHA256 `d002dd3b57139ea03559aa0435c7dd229d592d62b25cd5f5e5cafaec298dece9`，`test_task20_wait4.py` `b73fc66401f5d24ffaad94c475cfb9ab9a8a148bc5a0fa4cabc1a3e11c59c4e9`，`task20_execution.py` `1e2530a38bd78c7a9e0d2baa717f65425c9ea822f8fda31f8e61da6f5bbcb85f`，`test_task20_corrections.py` `a6d64cecf7ff17c3fabcceff11db320b560bdc1d4e210d1e7a73ba773eb73022`。Windows Python 3.12.6 定向 106 项为 94 PASS/12 Linux 内核项 SKIP，日志 SHA256 `45f379eeaaaa20961a5d21386b6107f429e73bc1db3fcb4751cd2424e7ec7bab`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 56 项 PASS，其中 8 项实际执行直接子进程内核检查、4 项执行 Landlock 检查，日志 SHA256 `cdfd9aa37fb590e634f9643541b4a37ed7509616d6c4603e5820fd89693a2b58`。中央断言入口直接执行 4 项软件检查、83 次断言，JSON SHA256 `e154aa8faac82c0fd7de874a66db9ced4ee5058d74227e037bb72434096d3400`；不是完整 happy/failure grant。

单次非 root 用户态探针以当前 `DirectChildWait4` 和 `bounded_launcher` 启动唯一短时 user-systemd 服务，核对实际 InvocationID、MainPID 和 UID；该客户端位于 `/sys/fs/cgroup/non-systemd`，实际 `wait4` 返回 `0.005802 s`，服务返回后同一 unit 只读显示 `not-found/inactive`。探针脚本 SHA256 `74a7b394bb37f5971f8e7037aeda1a841b184605e826a28dfda5757fc0810cc8`，日志 SHA256 `87d88fea3d9b4431034f0c064b5150d5b91bf09812fe219117da3d3ef2aed3bc`。它不运行 root manager、不写 registry、不挂载、不运行 CFD，不是生产原件或科学验收。

中间候选新增观察使 4096 字节 manager 夹具 grant 提前触发 `LogBudgetExceeded`，原 Windows 输出为 32 项、7 failures/1 error/6 SKIP，日志 SHA256 `4e4e13ca7e74958aa0aeae0994aadfe8bbff6743e899fd9ca751d6e9e0fd6d7c`；WSL 对同一中间候选也有 7 failures/1 error。后续只为需要继续到 ACK/封存的测试将夹具 grant 调整为 8192 字节，并新增 4096 字节仍拒绝的定向回归，实际生产 grant 没有放宽。此前较宽 WSL 的 5 个错误也未被本次定向结果覆盖。此次 root transport 探针尚无具体许可，未执行；本增量**未经独立复核**，Task20/25 整体、Task26、部署和科学验收仍 OPEN。

### 2026-11-07 已退出启动器的可读管道

在父候选 `3cbb00ae88be8e06196240993832d8d07f8a9791` 中，管理器循环只看子进程状态和 `FdChannel.pending`，子进程退出后即使 stdout 内核管道已有未读完成帧也会提前离开；没有完成帧的 EOF 同样不会在该处明确诊断。当前管理器在已退出且用户态没有完整帧时增加零等待的 stdout 可读检查，消费已经到达的帧；对 EOF/不完整帧继续使用现有 `FdChannel` 失败关闭。此检查不等待在检查之后才到达的数据，也不证明其他进程或原始服务的生命周期。

使用父提交的管理器源码、当前两个软件夹具在内存中执行反例：未读完整帧场景返回 8 而非 0，EOF 场景没有抛出预期异常；两项均失败，日志 SHA256 `252cac5ae2f14ea1a302b0f9be68074a69068791be210ee00287868afe6d9f2c`。当前非 root WSL 真实普通子进程测试分别确认进程回收后管道中仍有未读完整帧，以及 EOF 可读但并非完整帧；它们不执行 root 管理器。当前 `task20_execution.py` SHA256 `c23f8adf5cbed603ccf8c86470e22c60a50b0e2c71b91a57f6113c717e4b8708`，`test_task20_corrections.py` `11aa92c048a74511d452de34abd2968bf2f46818e26c78152cce51fe1f5373b0`，`test_task20_wait4.py` `8513d466b75cc86522e0714d4b96d6e50f42dcf36c2648378cb81e8a5dd595ff`。

Windows 定向 111 项为 97 PASS/14 Linux 内核项 SKIP，日志 SHA256 `9c47f9517c4d3dba8f8a37e9697faaaf3ff3a72ddaf694a3d519fd795fdf42c5`；非 root WSL 定向 60 项 PASS，其中 10 项直接子进程和 4 项 Landlock 内核检查，日志 SHA256 `7ee0cd8095147368f935934de5d1b7c71861e89e3d1fcf2ad80d97a5b02042aa`。中央断言入口选定 4 项、47 次断言，JSON SHA256 `f1b8101660a928d08b66bcab040fc20bec92249660ad384e4d975fb573d2140b`；不是完整 happy/failure grant。原件保存在本会话持久目录。没有新增 root、protected registry、挂载、CFD、部署或科学验证；覆盖门仍为 false，本增量**未经独立复核**。

### 2026-11-07 stderr EOF 的有限选择集

已关闭写端的 stderr 管道会持续表现为可读；父候选 `0535e87244dd0cccf961836c936ac03d33432ab4` 每次收到空读后仍将它加入下一次 `select`，在启动器尚活动而 stdout/host 暂无数据时可能空读忙循环。当前只在 stderr 首次返回 EOF 后从选择集中排除它，不关闭或重开任何其他通道；正常数据仍受原日志 grant 及期限约束。非 root WSL 普通子进程测试实际观察到子进程存活时 stderr 连续两次可读且 `read` 均返回空；管理器行为使用软件夹具验证，不是 root runtime。将父提交管理器源码与当前软件夹具在内存组合时，夹具观测到 EOF 描述符被重复选择并失败；原日志 SHA256 `91f945dca1ae3abe754b595425624905399226efc62c7e2bba0e812b2dbcd351`。

非空 stderr 软件夹具另检查先预记账再落盘、字节一致，以及超过原 grant 时拒绝且不创建 spool。最初该夹具引用了真实配置中的生产路径而在 Windows/WSL 报 `FileNotFoundError`；随后一次试图替换计算属性 `parent` 又报 `TypeError`。已将管理器的该单一路径在夹具内映射到专属测试目录并重跑，未修改生产配置或放宽限额；这些中间失败不代表真实 root runtime 失败或通过。

本增量 `task20_execution.py` SHA256 `0c3b4e0815b049dbea59d212569ba6d58bf60dfc40bf643d0ffc1a9902be0101`，`test_task20_corrections.py` `038cdd24c977730d85fd382dfe3dcae66f90e54ff3aad99bc9d56e9a244602b7`，`test_task20_wait4.py` `098b5e5dc1f0499684e8c01bd9f7ef57d407a9fb0001b9ab48aed7f1ebeaf96e`。Windows 定向 115 项为 100 PASS/15 Linux 内核项 SKIP，日志 SHA256 `773a28bb45d9d628ef6267b3b5eeee5a54a15020d7e667d80066e2f6f41ac9d2`；非 root WSL 定向 64 项 PASS，其中 11 项直接子进程和 4 项 Landlock 内核检查，日志 SHA256 `f11d01f2587e0ef9f957ca78d7d98626991e6584952409f45e9a16cc8c1c5bdd`。中央断言入口选定 5 项、107 次断言，JSON SHA256 `20e3a26f8f29d19a49432926cf94329e495e26ab9c322c1b5ba944c147375e41`；不是完整 happy/failure grant。没有新增 root、protected registry、挂载、CFD、部署或科学验证；覆盖门仍为 false，本增量**未经独立复核**。

### 2026-11-07 完成帧之后的启动器尾部

父候选收到 native `finished` 后即通知 host 并等待启动器退出，期间不再读取 stderr；管道被尾部日志填满时，启动器因写入阻塞而无法退出。管理器现先关闭 native stdin，在原租约和截止时间内继续消费 stderr，沿用同一 grant、先向 host 预记账再落盘，拒绝完成帧之后已有或新到达的 stdout 字节；等待 stdout/stderr EOF 和直接子进程 `wait4` 后才转发完成帧。host 看到完成帧之前的 stderr 预记账不再被当作最终 payload 预记账。取消、租约丢失、超额或额外输出明确失败，停止和等待沿用同一个不延长的 stop deadline。分片 host 控制帧及受阻的尾部预记账、完成帧发送使用原租约/截止时间；`FdChannel` 按 pipe 可写保证的安全块分段，避免一次大于 pipe 容量的阻塞写绕过期限。这不证明磁盘 `fsync` 或操作系统调度具有硬实时上界。

非 root WSL 中，当前管理器事件循环与普通子进程/真实 pipe 配合，实测 262144 字节尾部 stderr 被完整预记账并落盘，完成帧及 payload 记账顺序正确；分片控制、阻塞的 host 预记账和完成帧不能借 pipe 延长租约。配置、root 绑定、unit 身份及受保护存储均为夹具，不是 root runtime。另一对实际 pipe 检查验证合法 131182 字节 JSON 帧在读取方停止时按截止时间失败，并在并发读取时完整往返。普通子进程的真实 stdout/stderr 与 `wait4` 不证明全部 native actor 或安全清理。

父管理器源码配合普通子进程时实际等待约 20 秒超时；随后测试只终止自身普通子进程，日志 SHA256 `a72d0bf2503f51d947a4a1202beaf07044d99979edbb07f8d6afad01a7fbfbb8`，反例包装器退出 0 仅表示观察到预期错误。中间候选中，停止读取的 host 导致预记账等到总期限，测试 20 秒后失败，日志 `387d90e90060d9fed3a5d0060b5b51fb79f76db6e45f1d8f1550f1872df3aae9`。父 `FdChannel` 对符合 JSON 限制的 131182 字节帧在 0.5 秒截止后仍阻塞，测试 3 秒后只终止本次子进程，日志 `02ac4faa581e98062f74ecd9e54652ee2a255a12f17168454026c4dbbcdc3f5d`；包装器成功只代表观察到反例。

当前源码 SHA256：`task20_execution.py` `63454c5034e821b11088ace88832d3af216060606c4dda4f43d51cbe91c93bc7`，`task20_protocol.py` `e11902dc3e6f2bfd1f3b41a6bc24ff1a68fc280fccd0a19b03e001fefe4fa767`，`test_task20_launcher_tail.py` `10b781e955edafe9dbaeaff2f652c78ec63c4904cd97f0f6d1c930dfc7b44a1a`，`test_task20_corrections.py` `8128c201d7807a351c636439d1f1d90bca24d7775fd25e5e198033e2ef519a45`。Windows Python 3.12.6 定向 167 项为 145 PASS/22 Linux 项 SKIP，日志 SHA256 `1db170a8c7df677475816af9199f5f19326b9e337f004d411f35fd3af721c0f1`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 76 项 PASS，日志 `3aa95412ec63e68a8fd3e2c482561c16091b56ea5632905c69f23f4de4a48217`。中央断言入口直接执行 8 项、135 次断言，JSON `0f96664cf68c423593697693167c632b71ffc6911f3003a92ffe709fdceb0352`；不是完整 happy/failure grant。

失败历史保留：一次 WSL 73 项选择误含 Windows retained-handle 测试，72 项通过、1 error，日志 `49ca8d0f5005b2902fcf0f7d514b171d9d67e63d6374e071dd7eceaf2c190837`；之后 WSL 72 项中分片控制测试返回 `OwnershipOrRecoveryUnknown` 而非原断言的 `BlockBudgetExceeded`，当时未记录异常文本，无法断定具体原因，日志 `43c69f9de1e0140072f7543ac6e25a8cda314c6d583417c58938f98d63c16f44`。测试现仅接受超时或具有明确“尾部租约丢失”文本的该拒绝，重新选择通过不覆盖旧失败。中间 Windows 167 项有 3 errors，因 Windows 的 `select` 不提供 `PIPE_BUF`，日志 `3f901bf70db9fac5bf18cf758593a4983200ebd49404261aa110af712f8a043c`；现使用 POSIX 最小 512 字节作为该平台夹具的保守分块并重跑。大帧往返夹具首次使用单个超出 4096 字节上限的字符串被拒绝，日志 `c4b127394869c88b6c2eaa03b03b9774ba3be59b024e31e50db15f299df20d7c`；改为多个合规字符串后重新检查。原始日志保存在本会话持久目录。

没有运行新的 root transport、protected registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证。`nativePayloadMonotone=false` 和 `allNativeTransportAndUnitActors=false` 保持不变；root 探针仍需本次具体许可，Task20/25、Task26 与统一跨家族复核均未完成，本增量**未经独立复核**。

### 2026-11-07 维护探针的分片报告与尾部

父候选 `5afb76f4d83b99f7a35216f3aad2fa92e422adad` 的维护探针在 stdout 有不完整帧后只等待 stdout，无法同时排空 stderr；收到报告后又先等待子进程、后读 stderr，可能被管道背压卡住。stderr EOF 仍被反复选择，报告之后的 stdout 可能被忽略。当前维护探针在原截止时间内同时消费两条管道，EOF 后移除对应描述符；完整报告后关闭 stdin，排空 stderr 并使用原 native grant，拒绝且记账额外 stdout，两个管道 EOF 后再等待子进程。超限、无效或类型错误的报告不形成成功回执；异常时维持 UNKNOWN 和原 owner，停止与等待使用同一个不延长的 stop deadline。等待超时转为明确的合同错误。这些逻辑不证明 `fsync` 或调度的硬实时上界。

非 root WSL 测试使用真实普通子进程和 pipe：98304 字节 stderr 分别在分片报告期间和报告之后被完整读取，账面 native charge 与字节数一致；还覆盖 EOF、额外 stdout、有效/超长帧、超额、畸形报告及原 owner 保留。等待超时转换另有显式注入的 `TimeoutExpired` 夹具；停止失败测试的 unit 停止由夹具模拟。Windows 根路径映射、systemd、unit 身份与受保护存储在这些检查中均为夹具，不是 root runtime。维护失败的畸形报告回归已进入现有 central failure 选择集。

父候选配合同一真实 pipe 夹具的 5 项检查为 3 FAIL、2 ERROR：EOF 重选、额外 stdout 未拒绝、超额被总超时掩盖，以及分片/尾部背压超时；日志 SHA256 `5307aeb68455848923ee509f3c0760798cd1ef9fad0282464ace6d32b0e94740`。早期首次夹具因 Linux 路径不满足 Windows 合同而 5 ERROR（日志 `de94a3898cced588d81128e3ad5285db146917490cacfc6a874f26d99ba0fc78`）；随后 3 秒测试期限短于固定 5 秒 cancel grace，导致 2 FAIL、3 ERROR、未启动子进程（日志 `19b2f93326f2fb275feedca61b4b27b11ec1825f05b3c3dfdc1ce41997849c05`）。已在测试中显式映射路径并给原期限留足余量；这些失败不删除或冒称生产反例。

源码 SHA256：`task20_probe.py` `64549446a1e19a747e0253ce483e44b0fa2e720b2556155937a7a227efb8a91d`，`test_task20_maintenance.py` `a68f4187a54365b13a2a86b767cef7890bfad7cd0a57e45525b4698d77e1fc8c`，`test_task20_maintenance_tail.py` `b2adb9b02dbcf01c9a6b330a9360eddd089a011e404f7209032333792c407993`，`test_three_qa_cfd.py` `1b48bb5c936a9a85ec042f522809f86f918a082cdb4be58155fca8a08dc42281`。Windows Python 3.12.6 定向 95 项为 65 PASS/30 Linux 项 SKIP，日志 SHA256 `f8566083469ea262a64d3f232ed56692f200fd105c9de51ad835228045a9b089`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 30 项 PASS，日志 `629d6f3565f7d210f2649719dc6b154a1e6726804cfe8f1a84b734c22f551800`。central 断言入口直接执行 2 项、38 次断言，JSON `bd6380990a79920629ff436dc1a28e1723ee280bbcd3bcb1ba4414815143d524`，不是完整 happy/failure grant。原始日志保存在本会话持久目录。

本轮未运行 root transport、生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证；`nativePayloadMonotone` 和 `allNativeTransportAndUnitActors` 仍为 false。Task20/25、Task26、部署及科学验收保持 OPEN；按用户决定本增量**未经独立复核**，留待统一跨家族复核。

### 2026-11-07 HELLO 之前的启动器 stderr

父候选 `1c9aebcc2a9d01bcb601bda140e9f7761efc734f` 等待首个 HELLO 时只读 stdout；普通子进程先写半帧、再写满 stderr 时，双方阻塞至原截止时间。当前在首帧未完整时同时选择 stdout 与 stderr，按原 manager grant 先预记账再写 spool，stderr EOF 后从选择集移除；首帧 EOF、超长、预算耗尽和总截止超时仍失败关闭。此增量没有实现或证明 HELLO 前的 host 取消处理，也不证明阻塞的主机写入、磁盘 `fsync` 或调度具有硬实时上界。

非 root WSL 使用实际管理器函数、普通子进程和 pipe，验证分片 HELLO 与 262144 字节 stderr 能完成，所有 stderr 字节在最终完成帧前预记账并写入 spool；还验证在 HELLO 完成前关闭 stderr 后不重复选择 EOF。受保护配置、unit 身份、handover 及存储为夹具。早期预记账不必覆盖全部字节：HELLO 完整到达时剩余 stderr 可能仍在内核管道，随后仍在同一 grant 下记账。EOF、超长、超额和超时拒绝另用软件夹具，未冒充 root runtime。

父候选的真实管道反例在约 7 秒原截止时间耗尽并以 `OwnershipOrRecoveryUnknown` 结束，日志 SHA256 `c1f02c61b2f508e935a0ba44ff2f236669374559934a6eb01fa540c5d6b5a38f`。中间候选首次夹具错误要求所有 stderr 在 `ownership_ready` 之前记账，观察到 229376 而非 262144 字节，日志 `559d863089a9d49bdfe58e75774d3f6b7913e42d0a812baab5d66620af51bacc`；后改为要求至少部分在 ready 前记账、全部在 finished 前记账，未放宽真实配额。

源码 SHA256：`task20_execution.py` `bccb5cd0c706ccd8a59a6af217f138bd61a2f356e40f9171eb2f6b44ac2a1884`，`test_task20_launcher_tail.py` `874f74a7e4b78fb5b939a4a5e3e810f68d68d73c1de88836fa968f09fe96b3ea`，`test_task20_corrections.py` `5850e1a1c70d8e6b8fffbeaef42a5e781c3126e4e900de832c5191f587f5eecd`，`test_three_qa_cfd.py` `2694fa99b9276355f42786f9c8610802d4baba674a53e6c7c24fb1d94aec9839`。Windows Python 3.12.6 定向 78 项为 46 PASS/32 SKIP，日志 SHA256 `5e2f640a94ee024f6bded512c71668cf158dadd0a946ec6c12bb95ff11630d15`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 60 项 PASS，日志 `d84b9253e2ea04d709ea8cf5cfa2a22dcabfd646d549d1245e105d66e4dbb7bc`。中央断言入口选定 4 项、30 次断言，JSON SHA256 `686e790bac726790d4511f681e65eb6f8af60f91f6cc99fa079767e0911a8567`，不是完整 QA grant；原件保存在本会话持久目录。

本轮未运行 root transport、生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证；`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 保持 false。Task20/25、Task26 和最终跨家族独立复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 HELLO 之前的 host 取消

父候选 `5bf357872e81013d18d13d3a51deb922a286a536` 等待 HELLO 时不消费 host 控制，因此已发送的取消不能在启动阶段及时观察。当前同时读取控制管道：已缓冲的完整取消优先于已缓冲 HELLO；分片控制不延长原截止，只有校验原 owner 的 `cancel_deadline` 或 `cancel` 才触发取消，非法动作、EOF 或超长控制失败关闭。取消截止不晚于原截止；强制启动器退出时的等待使用两者较早值。此处尚无实际 unit 身份，启动客户端被强制停止仍报告 `OwnershipOrRecoveryUnknown`，不能由此声称原 unit 或后代已停止、清空或恢复。

非 root WSL 中，完整和分片取消均由真实 host pipe 发送，普通子进程停在分片 HELLO；管理器在收到取消后退出且未发布 ownership-ready。未完成的控制帧耗尽原 7 秒截止而非延长；另用忽略 SIGTERM 的本次普通子进程验证启动器停止等待不延长取消截止。保护配置、unit 身份和存储均为夹具。父候选的两个真实 pipe 反例均在约 7 秒原截止后未观察到取消，2 FAIL，日志 SHA256 `b9233ca9e639040dd79cb46f6afc85aadb10194c283c7906e03a33aaf735b110`。

源码 SHA256：`task20_execution.py` `29bd1bc82af15400ccf304ad25f22f50b894d27c9dfc6b6f4ecf2fa7ce62ebb9`，`task20_io.py` `15c8704587d1ac9d759989dc18c0b5bcc3127eed07ada98670824f1981751157`，`test_task20_launcher_tail.py` `7ba0a2f5e87e54d978b07103c3c8e3c5bf4ae48d1731a959185378af1ca56d63`，`test_task20_corrections.py` `3cfdd396cb4eaf008011c824f0429759dde3c1e36a90d79b5ee2ce684ecb67eb`，`test_task20_wait4.py` `5a9b710dbb701c938ba2ddbf618c7aabaf1cb14692486f6913119d1f74a8a645`，`test_three_qa_cfd.py` `81d7b5a36a9cc6f98b6c915957eec21ae55666a8a53ee87c84d50232be5f233e`。Windows Python 3.12.6 定向 88 项为 52 PASS/36 SKIP，日志 SHA256 `002c3d33cb3f939dafdfce1dc4121d1597961bc3780cabf73f9d8d39dd61fe96`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 70 项 PASS，日志 `59b90b1ce90681d0709b6134186891a3acf077fc0f590857382948f2e70204aa`。中央断言入口选定 6 项、57 次断言，JSON SHA256 `920930d91e04e80ea0b6ed7bf3f7d7ab7d7eb1eb742b7989b2666438f3241f87`；不是完整 QA grant。原始日志保存在本会话持久目录。

如果 host 不读取导致预记账写入阻塞，当前调用不能同时接收取消；HELLO 后身份查询、root binding 及运行期分片帧的相应生命周期也不由本增量证明。没有新增 root transport、生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证；两个覆盖门仍为 false。Task20/25、Task26、部署、科学和最终跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 root binding 阶段取消与原 unit 停止

父候选 `364435205d9df1e8e23fdf84b8d4ed9adfae0c26` 在等待 root binding 时把取消当作错误绑定处理，异常路径未主动调用已核对的原 unit 停止；真实普通 pipe 反例未观察到 `Cancelled`，日志 SHA256 `714b14ec8685a393096ca805804a58df882c4668865a4036fb39c28196b4bb4e`。当前等待时同时消费 host 控制及 stderr，匹配原 owner 的完整/分片取消在原或较短取消截止内失败关闭；绑定到达后和原件保存后再次检查已缓冲的控制，阻止已排队取消继续发送 native ready。

仅在 HELLO 与 `unit_identity` 观察一致后注册一次性原 unit 停止动作，handover、绑定和后续异常都会尝试该动作；身份不匹配不猜测 unit，停止失败不盲目重试。记录 native finished 不等于尾部已成功排空：即使启动客户端已退出，尾部失败仍尝试检查原 unit。停止及核空仍依赖实际受保护环境，超时、身份变化或无法核空须保留 UNKNOWN，不由客户端退出推导成功。身份查询、handover、fsync 和阻塞的 host 预记账写入不能保证被取消异步打断。

非 root WSL 实际执行管理器、普通子进程及管道，验证等待绑定期间的完整/分片取消、262144 字节 stderr 背压和原截止；`stop_original`、受保护配置、身份、handover 及存储为夹具。软件夹具另检查 handover/停止失败及原异常链、身份不匹配、绑定后或持久化时排队取消、旧/重放绑定及启动器已退出但尾部无效。Windows Python 3.12.6 定向 **85 项：58 PASS、27 SKIP**，日志 SHA256 `46e3a05d8007cabeabd8c9d06efb80c0164ab77af93bdc90918aad6119558038`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 适用定向 **73 项 PASS**，日志 `fb1ea60cf5ed691edcf15a2ca140b2d935202f345dd455314744658e141c4c70`。增加异常链断言之前的更宽 WSL 同组运行 85 项中 **6 errors**：5 项 Windows 路径/角色合同拒绝，1 项缺 Windows `_winapi`，日志 `26e6abb4a8f7622285ebfde1944fb1ee2ab3517022a880a20c43e192b2213bfb`；未更改合同或把该组写成通过。中央断言入口直接执行 9 项、94 次断言，JSON SHA256 `e374b20b8e2fa738469239b64d2e23633f5aaeca0aab09d855065b0a89a52fee`，不是完整 QA grant。

中间夹具首次将 `ownership_ready` 之前与绑定保存之后的 stderr 计数相加，遗漏现在可能在两事件之间读取的字节，得到 229376 而非 262144 并失败；日志 `a2011ad8f2b0ca3513aaa73bf157ad2ccbbf0ae2f28292eb22797e04115317fa`。后改为核对完成帧前全部 stderr 及 origin 的预记账总数，并分别核对实际 spool 字节；原 grant 未放宽。

尾部回归另以仅在内存中把 `finished_drained` 条件替换为 `finished_record is None` 的突变执行：启动器已退出且尾部含额外帧时，原 unit 停止调用数实际为 0、期望 1，测试按预期失败；日志 SHA256 `5c02576801dff29559e752ecdf6a792ccd5f6d92e532ebdfdcb4510e6bf51432`。这验证该软件测试能区分两个条件，不是 root unit 实测。

源码 SHA256：`task20_execution.py` `ae251a284e304d4b6d608b6ecbecb6e7c5821e26cc1ef8fe575d0a48bb21809c`；`test_task20_corrections.py` `7be355e0cb2c1722b1946dc10784d27b352c512edd527048c3a7d384ff681bc0`；`test_task20_launcher_tail.py` `3d9187b49a37c00cc2a39bfa7eddac8d318900468cf94fe280dca7454229854c`；`test_three_qa_cfd.py` `f9b3873a001e555314c66bb773588b6bbf7a4a77ac12458135862d9218eb97ce`。原始日志保存在本会话持久目录。

已重新申请单次有界 Task20 WSL root transport 探针，用户当前不可响应，并非批准，因此未执行。未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证；`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 仍为 false。Task20/25、Task26、部署、科学与最终统一跨家族复核仍 OPEN；本增量**未经独立复核**。

### 2026-11-07 运行期分片帧与逐帧边界

父候选 `c6a44ad61e78734a75589c9cd69b5b364964fbc8` 在运行期用阻塞帧接收读取可读管道：host 或 native 只发送半帧时，随后写入的 stderr 可能填满管道，阻塞继续发送、取消及租约检查。非 root WSL 的两个普通子进程反例在原截止内失败，日志 SHA256 `ff1b7d5fb33d974ac4b2e3ad49acf4b6cdca82e888b614b176713bfb02cd7222`；完成帧后的 host 半帧另以 Windows Git 提取的父源码字节在 WSL 内存中执行反例，日志 `7458cb9362b88fe4cc665e57e3ef71ecc83d56bdf0743bcca62d52b89ea6745c`。当前活动和完成后尾部循环只解析完整帧，半帧期间仍选择其他管道，并在刷新租约或转发取消前校验原 owner 与闭合字段。

每帧上限仍为 1048576 字节，含换行：正好达到上限的合法 host 帧可消费；合法 native 帧可到达原日志 grant 检查，不能绕过该 grant；缺少换行而超限及换行位于上限之后均拒绝。相邻帧在同一读取中合并时按首帧长度判断，不将下一帧首字节误计入前帧。修复前的软件边界反例将合法最大帧与下一帧首字节合计为超限，日志 SHA256 `495c87410a8e6b140640922a5edbee311857d9693b93deba05c9f97a0263555`；该场景使用 `os.read` 软件替身，非 kernel 边界证明。

WSL 定向初次有 1 error：半帧 EOF 用例并发发送 lease，而普通子进程已关闭 stdin，转发触发 `BrokenPipeError`；原失败日志保留为 `task20-active-fragment-suite-wsl-final.log`。现将 EOF 用例的 host 设为安静，并另用真实子进程验证关闭 native 控制管道时错误显式传播、原 unit 停止夹具仅调用一次且不发布完成帧；`linux_job.py` 现有入口会将 OS 错误报告为 `NativeOrStorageFailure`，该入口在此场景未实际运行。边界夹具初版还因单个字符串超 4096 字节而得到 `InvalidType`，日志 `task20-active-frame-boundary-wsl-r1.log`；改为多个合法字符串后才检查原日志 grant，不将首次结果写成通过。

Windows Python 3.12.6 定向 **89 项：50 PASS、39 SKIP**，日志 SHA256 `07d9c688f1f2b70d0a7787d783d18454878c6d995c4be8b73d78a8e096d0c17c`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 相同定向 **89 项 PASS**，日志 `13b6dfd6c8ee428f4566e5d99b90e6f2612ce4149bf52e217f4764f97ce3ff1a`。其中实际使用普通子进程、pipe 和 wait4；受保护配置、unit 身份、handover、停止及存储是夹具。8 个时序敏感真实管道用例另外连续执行 3 次，每次 PASS，日志 `6ca7c1b761dc1a47474e272f0aeee727757fb7c4904c30b69b00a97fea62adb8`。Windows 中央 QA 模块另执行 7 项 PASS；中央断言入口选定 4 项、32 次断言，JSON SHA256 `9922edd486ff4c39c55c3768498543ece664f52f3a5f798602e5f394c1c8ab29`，不是完整 QA grant。

源码 SHA256：`task20_execution.py` `bff08da5166c818d35288f67fdd5d861ef8ba78904177f3328f4cfd19841d2a9`；`test_task20_corrections.py` `5eb67ad6a0174af9c35786950c8cdf5542494d8da5047d8815ecaf35c5d10eaa`；`test_task20_launcher_tail.py` `0a07f49ed2899c8ae8527fff059e0903efa33f8e62fbf7835e6177e5ee390889`；`three_qa_cfd.py` `74c19227799fd68a5c0043ec29fbfc18635620dced5f2c53484d8b9d98cfcb75`；`test_three_qa_cfd.py` `c9c9f729014ea7cffc460abe4434a56b55ea6142db5b7350a2a19d9cbc3d55f0`。原始日志保存在本会话持久目录。

本增量不证明受阻的 host/native 写入、磁盘 `fsync` 或最终 manager-finish ACK 的完整租约生命周期具备硬实时上界。本次 root transport 具体许可未取得，未执行；未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证。`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 仍为 false；Task20/25、Task26、部署、科学和最终统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 活动期阻塞写入的期限

父候选 `364f21680b2b52e58bda99dce1336c9ea194452e` 在活动期检查租约后，向 host 或 native 写入仍可能等待总截止，而不是最近已观察租约或取消截止。非 root WSL 用真实普通子进程和满 pipe 复现 host 日志预记账、native lease、native solver ACK 受阻，各在约 7 秒原总截止时失败，而夹具租约为 1 秒；日志 SHA256 `6a1ed46478fe5704bd8142964c70453303dc504dad0562dc167e9b1384f42f77`。该次取消用例先因夹具的 `lease_s + stop_bound_s` 超出原取消预算而在准入前失败，不算作写入反例；修正夹具停止预算后，独立反例显示 0.4 秒取消截止仍被阻塞写入延长至约 7 秒，日志 `b7a4092f778edb56e2d8c8f89b826b04d206fe82553b324bd820ff0e55445c6f`。

当前活动期 host 事件/日志预记账和 native 控制/solver ACK 的每次写入，使用原截止、最近已观察 lease 过期时刻及已观察取消截止的最小值；写入异常后恢复通道原截止并失败关闭。5 个实际 pipe 检查分别填满 host 或 native 控制管道，核对日志预记账、普通事件、lease、solver ACK 和 cancel-deadline：传给写入的期限不晚于已观察租约，取消场景的期限等于收到的更早取消截止，且不发布完成帧。实际 `stop_original`、unit 身份、handover 和受保护存储仍是夹具；当取消截止已耗尽时只证明停止被尝试，不能推断原 unit 已核空。

Windows Python 3.12.6 定向 **98 项：54 PASS、44 SKIP**，日志 SHA256 `2dbd71d321b1caaa5e102375f18382eeb4bc993f0dc866e0be0473091913855f`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 适用定向 **94 项 PASS**，日志 `267b598f1c0cc270d4f9bbda270a8c26610c0ff91b8125a8fe80bc897c56fc0a`。5 个真实管道边界各连续执行 3 次，日志 `c17204b4687e84b4f356393d210f97f7d91dca0415ef22f1c893ef32a1c99523`。源码 SHA256：`task20_execution.py` `ede4c791a5ab446fb1f68f1632f593ebf99a50c197aed623da48088e7fb8f17f`；`test_task20_launcher_tail.py` `0243caf60ac41ec06a6139d2514214a9195f417b598e4370f02d169e960c7e30`。原件保存在本会话持久目录。

此限制不保证阻塞写入期间能同时读取新 lease、取消或 stderr，也不证明磁盘 `fsync`、最终 manager-finish ACK 或操作系统调度具有硬实时上界。root transport 的本次具体许可未取得、未执行；未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证。两个完整覆盖标志仍为 false；Task20/25、Task26、部署、科学和最终统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 最终 ACK 的租约生命周期

父候选 `a779e4188ee4637481e7dd2b665b3ea6539263a6` 在 native 完成后停止 host 租约，管理器等待最终 ACK 和最终持久化后的完成帧写入也未受最近已观察租约约束。非 root WSL 真实普通子进程/pipe 的无 ACK、分片 ACK、慢持久化反例均约 7 秒才失败，夹具租约为 1 秒；同组合法续租反例通过，原日志 SHA256 `fda443a3a0c08d3b6b15c1bab7ff474353587a7b4241fb1ec4afda8ff2101035`。Windows 原真实普通 peer 在 native 完成后等待新 lease，父 host 以 EOF 失败，日志 `fbe4ec286b130ea7150a54d17c77864af82ddbe7e98ed2f20890c35e658601ff`；seal 与实际 manager 内容是夹具。

当前 host 在每次读取前以及等待期间 pulse，并在 native 完成后继续发送原租约，直至管理器完成；不能仅依赖 `OwnedExchange.receive` 的等待回调，因为帧已缓冲时不会调用该回调。管理器的最终预记账及 `manager_finished` 写入、ACK 等待和接收后的校验受原截止、最近已观察租约和取消截止的最小值约束；使用同一次单调时钟读数检查和更新合法租约。检查中还发现活动期和启动器尾部的 lease 校验若被调度或验证延迟跨过期限，旧代码可以重新续租；注入 1.1 秒校验延迟的两项真实管道反例在修复前均失败，日志 `a5139a2ae74c60a045bad6a71a8dfc8746a59fb178a62ae21dc549efff00ecb7`。现三阶段均在刷新前核对前一租约和取消截止，不能事后复活。

首次定向回归中 Windows 121 项为 1 FAIL/53 SKIP，WSL 103 项为 1 FAIL；两次均为原夹具要求通道对象的截止永久缩短，而新实现恢复通道原截止。夹具改为检查接收取消帧时的实际截止、停止时的 gate 截止及通道恢复，未删除取消语义检查；原日志 SHA256 分别为 `99101913388c7a8b068f87da9527d25402e60b0af7b00c01887732b90d97e062` 和 `80e4bdab4874435795d2fe9a46814cb6d1e283b9d9b0c08b1510cfc14056be70`。

最终 Windows Python 3.12.6 定向 **124 项：68 PASS、56 SKIP**，日志 SHA256 `d2243de6d08ac2a3be10f841d8030d7268eb7ca8d8198aed72d604aa87df9739`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 适用定向 **106 项 PASS**，日志 `eda53d2845dd15122032b1a8f639affef9883ab4af422a48a6d2b03f4e89decd`。10 个真实 pipe 时序检查各重复 3 次，日志 `c42d8cbceea8f9ad23940cdd20e230ae53cf02ae096821796b042ea12a21c20e`；Windows 普通 peer 的两个 host 检查各重复 3 次，日志 `4a68ef21ab7b246b7cbb52d01be7e6738750b58f624883609c639275ece719bb`。中央断言入口选定 1 项、313 次断言，JSON SHA256 `8d32571c3104a6e11c22d57096ad24e86578c60f7c700a6d6c88c395b04dc865`，不是完整 QA grant。受保护配置、unit 身份、handover、停止及存储仍为夹具；管道和普通子进程为实际执行。

源码 SHA256：`task20_dispatch.py` `0033b8f2a9a6b8dc9d4ffc3645182dab8688aa375b64a3e82c8c6e1512d6db78`；`task20_execution.py` `65dbaffd3c62532977831abb7607ce98b0bcd26bf267807966277810a0a01a9e`；`test_task20_corrections.py` `4d19a2a82e141f732bcc5d1e836b8f197dec022fda24190b804ff54ad30598ac`；`test_task20_launcher_tail.py` `7181f74fd30f245855ab283df72a9e0fe20fe400072183a9fa0ab591f9d59696`；`test_task20_transport_tail.py` `7f496e56e3db2b24a9eeae88b965043e6f29d430670d0b7ae4e130f3840b32c5`。原件保存在本会话持久目录。

阻塞写入期间不能同时消费新租约或取消，持久化和 `fsync` 不会被此改动中途打断；持久化返回且已过期时拒绝发布管理器完成帧，不保证硬实时停止或清理。root transport 的本次具体许可未取得、未执行；未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证。`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 仍为 false，Task20/25、Task26、部署、科学和最终统一跨家族复核仍 OPEN；本增量**未经独立复核**。

### 2026-11-07 native 租约失效不可复活

父候选 `b020089b19da2b0f9fe6224fa6654a81052ffad3` 的 native 租约读取线程可以在旧租约失效后读取迟到的 lease，并直接刷新 `last`；预检在 owner 校验跨越旧租约时也会刷新。非 root WSL 的五项反例均失败，其中一项用真实普通 pipe 观察到迟到 lease 未产生失败，其余为控制时钟或状态的软件夹具；日志 SHA256 `114101856ca60130ecf41e0cbbe52ebb9d65af2d174421cb7671864c55564718`。Windows 四项软件反例均失败，日志 `d06eea612a201f74bb0af018d86cf924dca4c2804a1712677beb9ebcda4ec585`。

当前 native 在合法 lease 的 owner 和字段校验后，以同一次单调时钟读数检查原 session 截止、已观察取消与旧租约到期，再更新 `last`；预检无控制帧时也检查原截止。`valid()` 同时拒绝 session 已到期和 gate 已观察取消的情况。新增边界检查覆盖恰好到期、及时连续续租、取消和校验跨期；真实普通 pipe 检查迟到帧不能复活、及时帧可维持有效。首次 Windows 反例曾在非 socket 描述符上使用 `select` 而得到 `WinError 10038`，不是有效的旧逻辑反例；测试夹具修正后才得到上述四项失败，原日志 SHA256 `1ee4dca188e5a06065b4158dd54052c0536f9d03a86696adc0ac58c1db351ee7`。

最终 Windows Python 3.12.6 定向 **185 项：123 PASS、62 SKIP**，日志 SHA256 `76e19d35fb4115bf1e597fdf89b3b118657cf3925dc3723a63c905846286ff1f`；Ubuntu-24.04 WSL 非 root、Python 3.12.3 适用定向 **163 项 PASS**，日志 `6a6c9ea3508f761d5f468d7e91142ca2310074180e03634b2894e9c53a2dfe0e`。两个真实 pipe 时序检查各重复 3 次，日志 `98aacbf540717a69e1bbe3aa71287b93fbf871241745e2af301a876d5126140f`。中央断言入口用一个 `--unittest` 后跟五个选择器，实际执行 5 项、39 次断言调用，JSON SHA256 `173990241a42f775d28df0adde3dfffa7032639a37cfb1f324454a2c471f48ec`，不是完整 QA grant。先前重复传入该选项的调用仅执行最后 1 项、6 次断言，日志 `d015cd22f7fe7d6d92633f12ff9fb4cccd257974a4859a3602fc259948b35e32`；不能将其当成多个选择器均已执行。

源码 SHA256：`task20_lease.py` `74e058b8cc9203b76b053a10a73288b61fc33354805f78ba5ac5fd686fad0780`；`test_task20_landlock.py` `d70c207de3b0b17e6712c4f8133a6a58f60ea8650ab594479022c780307a4699`。原件保存在本会话持久目录。真实 pipe 不代表受保护配置、unit、handover 或存储已经运行；此修复也不保证调度、阻塞写入或持久化的硬实时上界。

root transport 的本次具体许可未取得、未执行；未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证。`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 仍为 false；Task20/25、Task26、部署、科学和最终统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 solver ACK 等待的租约和取消边界

父候选 `525e3e47fb854ea2a6801a6d6e7e8575b886c394` 的 native 在持久预留 solver slot 后，以完整 `lease_s` 等待 ACK，而不是剩余租约；已观察取消和读取失败也不能唤醒 `Queue.get`。非 root WSL 用真实普通 pipe 的五项检查得到三项失败、两项通过：剩余约 0.35 秒的旧租约及控制读取失败分别仍等待约 1 秒，取消被错误报告为无 ACK；及时续租/ACK 和固定超时对照通过。原日志 SHA256 `e9c4413639a773788d06bc7f007eccbbd069594851e42f4770529e5d6096a8f2`。这些检查的 slot 持久化、unit 和受保护身份是夹具。

当前 slot 已持久预留后，等待截止取原 session、预留 solver 截止、从等待开始计算的固定 ACK 窗口和最近已观察租约的最小值；新 lease 唤醒并更新租约界限，但不延长固定 ACK 窗口。取消、控制读取失败或关闭会唤醒等待并明确拒绝；及时 ACK 和持久化期间到达的合法 ACK 仍可接收。ACK 解析校验前后重新检查有效期、取消、读取状态和对方可收紧的 solver 截止。增加该后置检查前的中间候选在五个受控时钟/状态软件反例均错误返回成功，日志 SHA256 `0b7107fcb833cea2a9890c7976cf640ee94fa90af5a6e84894541371727321c5`；最终另覆盖对方提前的 solver 截止。

Windows Python 3.12.6 定向 **193 项：124 PASS、69 SKIP**，日志 SHA256 `e86851c16650d0f9437c3827981f5b75540023af144a2a78dd7d9a672df46b73`；Ubuntu-24.04 WSL 非 root、Python 3.12.3 适用定向 **171 项 PASS**，日志 `7068dc2d094bedfa8d92d59082862c0bc5555890c5a95393d885684196732b31`。七项实际普通 pipe 检查各重复 3 次，日志 `f9559fc8e003421483d06942281fe830e929c61e7917b29a31d1aceea00a42fb`。中央断言入口在 Windows 实际执行 3 项、46 次断言调用，JSON SHA256 `51b41d81d59b7d8895e330c171824d6b6212973ea96b900770216487e8648979`；WSL 执行 8 项、88 次断言调用，JSON `2bd3f1a5e59e3890cf48021b5773ef177b9a52009bded7f64af6eaaf81afc6bb`，均不是完整 QA grant。

源码 SHA256：`task20_lease.py` `66a1cfacd8f375712fc41664b0473d963aab16431280c76fa247e30c1a5c35e1`；`test_task20_landlock.py` `d351b423824124c56dfa02809c6a0b692ee936dbac2f71c919992e7e0f338516`。原件保存在本会话持久目录。slot 持久化不可中途打断；本改动只在其返回后拒绝失效，不保证硬实时调度、停止或清理。

已重新申请单次有界 Task20 WSL root 身份探针，用户当前不可响应，未取得具体许可，因此未执行。未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证；`nativePayloadMonotone` 和 `allNativeTransportAndUnitActors` 仍为 false。Task20/25、Task26、部署、科学及最终统一跨家族复核均 OPEN，本增量**未经独立复核**。

### 2026-11-07 solver ACK 单次消费

父候选 `c871c38cffad53e234fae1c524b034a39bbf9a8b` 仅靠长度为 1 的队列发现尚未消费的重复 ACK；第一帧出队之后，同一 solver slot 的重复 ACK 可重新入队且读取器仍有效。非 root WSL 软件夹具与真实普通 pipe 反例均失败，日志 SHA256 `6ad331387dca606e01d1049435e567c05e0862af1a796f235b86fbd179efc3f3`；Windows 软件反例失败，日志 `be33cb334398d0e87fef232de08ad01f50c0f810792e97e05fa93d97b55461d6`。受保护身份、slot 持久化及 solver 进程均未在该反例中运行。

当前 native 对原单一 slot 显式登记已收到的第一条 solver ACK，无论其是否出队，后续 ACK 都以 `OwnershipOrRecoveryUnknown` 拒绝；实际读取线程观察到重放后失败，`valid()` 不再允许后续工作。合法 ACK 仍可在 slot 持久化期间到达。Windows Python 3.12.6 定向 **196 项：126 PASS、70 SKIP**，日志 SHA256 `b777b12d2bb11327de857cc88ccbcb6b7d580a6493d7bbd1d8a6c41792a08070`；Ubuntu-24.04 WSL 非 root、Python 3.12.3 适用定向 **174 项 PASS**，日志 `9b3a334018af2940fd9c99f85336a52349d79d67a01728144ac628d9053addeb`。真实普通 pipe 重放检查重复 5 次，日志 `400ae4b8837033f9a45209d7e098269e820936f4b78c971c3e48139e5bc4650d`。中央断言入口选定 3 项、24 次断言调用，JSON SHA256 `301dd1354ab66adf677c0e3cdc2686a9572b6aae67316070af3d0c11e8c9055e`，不是完整 QA grant。

源码 SHA256：`task20_lease.py` `e0ec2a488771344e76a4e40f02151ce9cfd5cde1fa48ae684258e1441d1a52cf`；`test_task20_landlock.py` `65ba302d60b47c6335ffc299847acf91e263d20c8ad6bae526ba3e1fe34de5e2`。原件保存在本会话持久目录。该检查不保证重放与进程启动之间零调度间隙，也不证明生产 root transport 或完整 actor 计量。

Task20 root 身份探针未获本次具体许可、未执行；未运行生产 registry、挂载、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学验证。`nativePayloadMonotone` 和 `allNativeTransportAndUnitActors` 均保持 false；Task20/25、Task26、部署、科学与最终统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 wait4 CPU 范围和绑定时身份

父候选 `2b809844230a105c0d61e78efbc66e5d33064854` 的 `nativeLauncherWait4` 没有标明 CPU 或身份采样范围。非 root WSL 普通子进程实际等待 CPU 密集孙进程后，`wait4` 数值包含该已回收孙进程；另一个真实子进程绑定后 `exec` 为不同二进制，原 receipt 的可执行文件哈希仍是绑定时的哈希。两项针对新增范围字段的父候选检查分别因缺少 `cpuScope`、`executableScope` 失败，日志 SHA256 `5eea5765f538d1b44c49ce3a1a6fad4a5f0c8b4edca36201a6f7b73fe492bed9`；它们说明范围未标注，不是旧 CPU 数值本身被证明错误。

中间候选 `task20_wait4.py` SHA256 `1026765989f902cfdf2d04d9c4c0a74db96a84476bfeb782cb9905ba6ee53082` 的一次实测：孙进程目标 CPU 为 `0.30 s`，直接子进程自身 `process_time=0.014753469 s`，`wait4.total_s=0.326223 s`，日志 SHA256 `b07a0b2402a4485ea8b54a4bd3e49ad264db3b0f53312ed64d5a85b516d80a29`；该数值只属于该次中间候选与普通进程，不是最终 root 运行。

当前 receipt 保留原字段并新增 `cpuScope=child-and-waited-descendants`、`executableScope=sampled-at-bind` 和 `cgroupScope=sampled-at-bind`。`wait4` 可包含经完整等待链回收的后代，不覆盖仍存活、未等待或被重新托管的全部后代；pidfd 不监视后续 `exec` 或 cgroup 迁移。管理器的缺失项显式列出执行文件/cgroup 连续性和已回收后代 CPU 的重叠问题。该 receipt 仍只作为观察原件，不加入最终 CPU 账本，不能与聚合 slice 或其他 actor CPU 直接相加；两项覆盖布尔值继续为 false。

最终候选 Windows Python 3.12.6 定向 **118 项：60 PASS、58 SKIP**，日志 SHA256 `da2b73550af6a3c3bd525775cb0b5448c5e8a3e8ce0c5e508b08a9c36ac959e1`；Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 **118 项 PASS**，日志 `a6aedb937058725554327137afb8e8cdad5786e0a0585c3fe49d5a3a96fd5572`。非 root 两项普通进程检查各重复 3 次的日志 `78b3d6f27ef6b27bd7405145f18639135f6f1befcc00f40ac2be13076045c75a` 绑定中间测试候选。最终中央断言入口 Windows 执行 4 项、181 次断言，JSON SHA256 `01b2aadb71e7288ba9a61e2eb1f8228ec55dc748108f394a8c14ef43ca31bd08`；WSL 执行 3 项、58 次断言，JSON `a87ef4f87982f008f816d6c6b06f484ad57cb861c2c45786967d6f44fe9be36c`。其中管理器原件的受保护配置和持久化是夹具，均不是完整 QA grant。

当前源码另以唯一的非 root user-systemd 服务实测 `systemd-run` 收据携带三个范围字段，客户端 `wait4.total_s=0.005684 s`，结束后 unit 读回 `not-found/inactive`；日志 SHA256 `a4582bdcd9b3b83d490d79a4d7e3790a347b3c92d8c0b05c0a8118207170ed3f`。源码 SHA256：`task20_wait4.py` `818f29b37b191f18a4d6ac7f914faeaff3e2cf04964bf04dbe3dfd664733b88e`，`task20_execution.py` `e906c4924d2e60191c5f7fcfaf974eed35decc8d80a8ccd4bbe9c15a8a20c557`，`test_task20_wait4.py` `23b397de6cc2b19db8f7e5d9ad713e8a3c7d762e23c59bf898f7b332099a11f2`，`test_task20_launcher_tail.py` `a1b85dbcbeb287c7adcce2a7ddf12b9d5c19c81327460ca7f4dd9e55f8d7a4c8`。日志保存在本会话持久目录；WSL 断言 JSON 位于本工作树 `.omo/evidence/task20-wait4-scope-wsl-r3/`。

用户级服务不是 root manager、生产 transport 或 all-actor 证明。本轮没有执行 Task20 root 探针、生产 registry、挂载、CFD、HTTP/MCP、Qt/CTest、部署或科学验证；Task20/25、Task26 和最终统一跨家族复核仍 OPEN，本增量**未经独立复核**。
