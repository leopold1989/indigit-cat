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

### 2026-11-07 私有帧缓冲的原截止与停止检查

父候选 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1` 的 `task20_protocol.py` 工作树字节 SHA256
`e11902dc3e6f2bfd1f3b41a6bc24ff1a68fc280fccd0a19b03e001fefe4fa767`。当 `pending` 已含完整帧时，
旧 `FdChannel.receive()` 不进入读取循环，因而可在原截止到期或读取器已停止后仍返回该帧。
在非 root WSL 中，真实 pipe 一次写入两帧、消费第一帧并等待真实单调时钟到期后，旧实现仍返回缓冲的第二帧。
同一最终测试对父源码的 Windows 结果为 6 项中 4 FAIL、1 PASS、1 SKIP，日志 SHA256
`91621047e6c1115a7bee9c15377962abaf16dbdb098024aad4a2809890c0f5d4`；
WSL 为 5 FAIL、1 PASS，日志
`c2c621d7197c98677e6b71f549e80cc637725aa0523dd8dee2026601343fb629`。
解析期间到期和停止的两项检查使用受控时钟或状态替身；真实 pipe 到期检查不替换时钟。

修复后在返回每个完整帧之前及 JSON 解析之后检查原截止与读取器停止状态；检查失败时不消费该缓冲帧。
正常帧次序和原有大小限制保留，中央 Task20 软件 QA 选择五项跨平台检查，Linux pipe 检查单独执行，
不以 Windows 上的 SKIP 冒充成功。此检查不保证最终检查与调用者后续操作之间没有调度间隙，
也不能中断正在执行的解析、持久化或其他阻塞操作。

最终候选 Windows 定向 **12 项：11 PASS、1 SKIP**，日志 SHA256
`4feab2e2ec6ee7b39a86b68d002a4df52dda715f41b10f549e4703250de7af60`；
Ubuntu-24.04 WSL uid 1000 定向 **50 项 PASS**，包括真实普通 pipe 和普通子进程，
日志 `262f00fac19c464054ea293df5d73e62fcee53d823b498548d38ac9cefbb329b`。
两端通过中央断言入口各执行 5 项、33 次断言，JSON 分别为
`401e3b28776439fe7ea484f9ccb46cdf39af007ff4e4078c4ff9b9c861419b2e` 和
`5a9f510bd417ca9fe1759543bd16ea80e689031489d222cb7e7dd7693f41e11d`；不是完整 QA grant。

更宽的中间候选 Windows 运行共 148 项、90 PASS、58 SKIP，日志
`a50e84a9a442c3251ee26a17a98b6d1f5d6167ddeff93d7c81c419ab7ab76c3a`；
WSL 共 158 项、147 PASS、11 ERROR，11 项均在 `MaintenanceTests` 初始化时因 Windows 绝对路径合同被拒绝，
日志 `2ee875a10cf3378875818850e94115477c513c6b39e5767a4a599070280bb757`。
该宽组早于最终真实时钟测试和选择器修改，不称为当前候选全套通过。
第一次 WSL 父源码读取因工作树 `.git` 指向 Windows 路径而失败，原日志
`e99cb36c55fb42acff6cc99cff9f834124036bcc0ebf50c2a8962f256e313098` 保留。Windows 从 HEAD
导出的 Git blob（LF，SHA256 `dad621f399e4c12228e3b1d1f58913aa928ace199ce58f77d35ef9e0dc4f4752`）
经 CRLF 恢复后，与上一候选实际工作树哈希一致；两端反例均使用恢复后的精确字节。

该截止修复候选的源码 SHA256（后续检查器增量前）：`task20_protocol.py` `8ee854c5796b661dea1a1350595488c18ba28330925ad4b0a73ff76b226b34d6`；
`test_task20_private_deadline.py` `ad1257aa984321e52945023eee1acc0d48832a79ece65f98e8787095b057b9c1`；
`test_task20_corrections.py` `1c16fc0c620586fc13629dfa76c45b8d11d5f98ab3ac8194c331c64decca1818`；
`three_qa_cfd.py` `ed5a88d1668951b9f0be973a52801faca49bdbb33b514777db5c3b0b2b645d73`；
`test_three_qa_cfd.py` `3481d34584d00718fa2e2677c35a2f2307a5aaa226687f411ee1de361956b8aa`。
原件位于 `.omo/results/task20-private-deadline-7c03a4cb6fc7480382b41b2d8ca02e1e/`。
受保护配置、unit、停止和持久化在相关管理器测试中仍是夹具，未执行 root transport、生产 registry、
挂载、CFD 或科学验证；两项完整原生覆盖门、Task20/25/26 与最终统一独立复核仍 OPEN，
本增量**未经独立复核**。

### 2026-11-07 主机启动与封存握手取消

在原截止接收器修复后，启动注册检查、manager 首次时钟采样和封存检查器首次采样的调用点仍未
传入原 `RunContext.check`，所以等待回复时不轮询取消；已收到采样但未检查取消也可能发送后续 grant。
父候选 Windows 4 项全失败：真实普通子进程收到采样请求后不回复，尽管夹具取消已到达，
主机仍等待到原 10 秒截止并报 `BlockBudgetExceeded`；非 root WSL 对 3 项合同均失败，
Windows-only pipe 项 SKIP。日志 SHA256 分别为
`2f9ac9dffade1cc1eae78b46e6a78ce0fea85ba55e7a9c1ed7852a0511539b79` 和
`725aee34d5c0156935295288b7138c3c9d57cb1787233fe1996616af0b982e95`。

三个接收调用现使用同一原 context 检查；已观察取消时不消费该回复，不发送后续 grant/封存请求。
Windows 相关定向 **68 项 PASS**，包括真实普通子进程、pipe 和 retained handle 上的等待取消；
该 pipe 另重复 10 次。非 root WSL 适用定向 **48 项：46 PASS、2 Windows-only SKIP**。
日志 SHA256 为 `920c4476d5a4e184dcbc36c0cf6d436d6449eec9be53dbd521d5de0ec5117a70` 和
`6ce11cd473e20ccef624c81009b1a8b4816d58b771d9fada5341354c51458fd8`；
两端中央断言入口各 4 项、29 次断言，不是完整 QA grant。注册授权、进程身份和封存操作的其余部分为夹具。

此候选源码 SHA256：`task20_context.py` `a930fe6858487282ee7b85e5e67288afe79367d8750fb36c2b2cdab6212f0387`；
`task20_dispatch.py` `96c27215b7e0e077ff215030afc6834646fe2ed5c56ee02dbcd7a96ba73f1bae`；
`test_task20_host_handshake_cancel.py` `ee48a12840be7810d9e48e134fe3e845c59860ab8e7c057a0adef210ce135df2`；
`three_qa_cfd.py` `d2624e8c90b93e3d847f2b528ccfc36e9f9a7198e42eef395ab74b296a23cc1b`；
`test_three_qa_cfd.py` `ea1f21b5721bde2322296f8ef7adddda2a8173217e4ac4bd3f761556de4741dc`。
原件在 `.omo/results/task20-host-frame-20261107-37a0d4f1/`。

该检查与后续发送之间仍存在调度间隙；manager/inspector 的 root unit 可能已在采样之前启动，
此软件检查不证明 unit 已停止或资源已清理。此候选的 `finish()` 进程等待和线程 join 当时仍须核查取消；
后续有界修复见“主机进程等待与线程收尾取消”。
本轮再次申请有界 root 身份探针时用户当前不可响应，未获得具体批准，故未执行；
生产 registry、CFD、HTTP/MCP、Qt/CTest、部署和科学验证均未运行。覆盖门及 Task20/25/26
仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 检查器控制帧交接

父候选在读取 inspection request 时可能同时缓冲后续取消，但随后新建的控制读取器没有接管该缓冲。
非 root WSL 普通子进程和真实 pipe 合并发送请求及取消后，旧实现实际以 0 退出并打印 `PAYLOAD_STARTED`；
受保护身份、配置、内核限额和 payload/reply 均为夹具。父候选 Windows 4 项为 2 FAIL、1 PASS、1 SKIP，
日志 SHA256 `87ddf482e8b5ddbc5737020fef3706e078d43379e42cd37066c9cb4ad14235ea`；
WSL 4 项为 3 FAIL、1 PASS，日志
`af77491c1a28dea2c415e88c7f3671aba4cca02ccff6653f2d2741b28556b007`。
原件位于 `.omo/results/task20-private-deadline-7c03a4cb6fc7480382b41b2d8ca02e1e/`。

当前检查器将剩余缓冲转移给唯一控制读取器，在检查工作开始前处理已缓冲或已可读的控制帧；
分片帧仍受原绝对截止约束。控制帧核对原 owner、闭合字段和有效取消期限，
陌生或未知帧明确拒绝；控制上限仍为 4096 字节，不随回复上限增大。
检查结束并等待读取线程退出后，再检查其残余缓冲或已可读控制；停止期间非预期读取错误不能静默变成成功。
最后一次检查与后续发送之间仍可能有调度间隙，且不承诺中断正在执行的阻塞操作。

最终候选 Windows 定向 **73 项：60 PASS、13 SKIP**，日志 SHA256
`ce79fa7cc3924e69802073567ff28f6f00a5f587124177599d81b8657e5c2bba`；
Ubuntu-24.04 WSL uid 1000 定向 **73 项 PASS**，日志
`f0b6713c782656d35ef81b1fd19abcb8bc5ab5f16ea138aac785f6dab5b2461a`。
其中 WSL 实际普通子进程/pipe 验证合并取消在工作前拒绝以及工作中取消停止进程；
其余保护边界和关闭竞态为夹具。两端中央断言入口各执行 13 项、70 次断言，
JSON SHA256 分别为 `bfb023c668f5cb01408d8e4429523a1f92cc501c3416d0dd737ac88ad9942742`
和 `f17d2a2425cb7c35a782ddfbde53a0c1f96e9c27e677a4d0a7a1f295b5a0aecd`；
不是完整 QA grant。中间夹具缺少线程 `name` 参数，Windows 和 WSL 各有 4 errors，
日志分别为 `5438fb89ef5a3c6a70e3d76db54179d60addfb6ebf85244317838432992fe8e2` 和
`c023532ec528cd3e4ac7076c1b5d180b25eef328a842151be4940b2864957763`；
修复后另一次夹具错误读取 mock 异常参数导致各 1 FAIL，随后修正断言。
本增量原件位于 `.omo/results/task20-inspector-control-20261107-7db8f6c2/`。

源码 SHA256：`task20_native_seal.py` `1fcdcd8449a98e2d34a342b0e5c525de9afd4b3562adb8925fdd70c49adf5fa6`；
`test_task20_inspector_control.py` `f31ac5d891f945a3d3401d342b2a99ea761166489c6f58d951eb5720c037b6b7`；
`three_qa_cfd.py` `bfbee8c844ba3abddbd849f1308e945de537648b2125145d6f0bb3ecb4225770`；
`test_three_qa_cfd.py` `5066b7e3385b9448949477b945eec9dd622d8c07f2bfd11aeb9855afef75d0bf`。
未运行受保护 root transport、生产 registry、CFD、HTTP/MCP、Qt/CTest、部署或科学验证；
两项完整原生覆盖门、Task20/25/26 和最终统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 主机私有回复帧的原截止与取消检查

父候选的 `OwnedExchange.receive()` 在已缓冲完整帧时绕过 pulse、读取错误和原截止检查，
并在 JSON 解析前消费帧。父候选 Windows 9 项全失败，包括真实普通子进程、私有 pipe
和保留进程句柄的取消反例；WSL 对同一软件合同为 8 FAIL、1 Windows-only SKIP。
两端日志 SHA256 分别为 `fa440f753da944ddc64e17d998bc05eb6d40775cde619314071bfa18066fc8a1`
和 `19d17cde487e494f992b531a80d5061dae01b8cc74c7c7a462be783b4ac36990`。

当前接收器在读取或返回缓冲帧前、JSON 解析后均检查 pulse、已记录的读取错误和原绝对截止；
检查或解析失败不消费该帧，及时有效帧保持顺序和既有大小上限。最终检查和返回之间仍有调度间隙，
不保证中断阻塞操作或完成取消链。新增合同也检查排队后取消、超长和解析失败。

Windows 相关定向 **60 项：57 PASS、3 SKIP**，日志 SHA256
`7d7753afa2726ed91100175ba93f5d864e72f6097346c87d728c15b9ad1343bb`；
其中真实 Windows 普通子进程与 retained-handle pipe 验证缓冲回复取消，另重复 20 次。
WSL 首次误选 Windows retained-handle 和 Windows 路径夹具，60 项报告 **4 FAIL、38 errors、1 SKIP**
（errors 包含子测试），失败日志
`85189ba457e342143afc1946e41556103eda623f0c41ddf2822c628d9b0cd195`；这些失败没有记为通过。
改为适用的非 root WSL 定向 **42 项：41 PASS、1 Windows-only SKIP**，日志
`226a8cd483cdd30f60f436d25abf37a4114f759bdd6e21a068373bbe08fe9a03`。
两端中央断言入口各执行 10 项、59 次断言，JSON SHA256 分别为
`abd6bf5c22d4e89aac2703db50e5b903156628c1b513210b1f35ddcffa49d73f` 和
`620a44dd59739fa95442bf5eef88ddaa8055890c9bd8672d01f9c90435dfd8e7`，不是完整 QA grant。

此候选源码 SHA256：`task20_channel.py` `67fe9e13e06f7dc7c2f9ce3848eca6da246c1e7cd64bdcdfe6bcce43369c9796`；
`test_task20_host_frame_deadline.py` `5f2e6f317e1a0cb434d442bee754978c629483fd1abad0f8c7974eb645ac14a5`；
`three_qa_cfd.py` `d3f6b1245bee587180672f8a738dadf048fb8a10168eef5b7925417f7e128927`；
`test_three_qa_cfd.py` `5815b64bc18a66f773d31aaaf6fda75425009331f3345e5669785fd72aa636ff`。
原件位于 `.omo/results/task20-host-frame-20261107-37a0d4f1/`。未运行受保护 root transport、
生产 registry、CFD、HTTP/MCP、Qt/CTest、部署或科学验证；覆盖门和 Task20/25/26 整体仍 OPEN，
本增量**未经独立复核**。

### 2026-11-07 主机进程等待与线程收尾取消

父候选的注册、manager 与封存路径在 `finish()` 等待原 Windows 进程句柄及 join 所有管道线程时
没有轮询取消。真实普通子进程在收到 stdin EOF 后继续运行 5 秒的反例中，主机直到进程退出后才
观察到夹具取消（实测约 5.11 秒）；线程 join 夹具则等到原截止并返回
`OwnershipOrRecoveryUnknown`。Windows 父候选 2 项 FAIL，非 root WSL 1 FAIL/1 Windows-only SKIP，
日志 SHA256 `f9980a6d3aae6b30a7f18da85a4100c10a8a82f049d81449f58cc9bae650502e` 和
`eae80dd77ea18dccee27375a994b7e7f5aa03e04bdabfa7da11b4b772ab37089`。

这三条调用现向 `finish()` 传入原 context 检查；有 pulse 时原进程句柄等待和线程 join 按至多
50 ms 的等待片段重新检查，仍使用原绝对截止，不重开期限。等待报错、取消、期限耗尽或收尾日志后
检查失败均不发布 `OwnedExchange.observation`；无 pulse 的已有调用保持原等待方式。
片段间的检查及关闭流、日志写入仍可能阻塞，50 ms 不是硬实时保证。

Windows 相关定向 **81 项 PASS**，包括真实普通子进程、pipe 和 retained handle；真实进程等待
取消另重复 10 次。非 root WSL 适用定向 **57 项：54 PASS、3 Windows-only SKIP**。
日志 SHA256 `3ef383a2c1e68807ea4c0170f2ac9a43a14ec5380b2745bbbedc59821a329018` 和
`4d4111dd1293fcf321d91a71b1009145934a641eb39ceed75d893876c93374bd`。
两端中央断言入口各 7 项、42 次断言，JSON SHA256 分别为
`826b1f9064644b6f991abebd8b35774b6dbc55b6848ca9ed2c9b3f8b328b889a` 和
`de76c6e71605341dc97dc482c6f960bf76e65f5a4aa2f0f24cfa3d6f5fcc3de9`，不是完整 QA grant。

候选源码 SHA256：`task20_observer.py` `b1b48d09eb541c674bba9751aea0b936fbeda542f09e79157d199e515939ff2a`；
`task20_channel.py` `ae77b3f72a4fb540cdacf225448dac1ed1a93447302e431dcf4e066eb7c59df4`；
`task20_context.py` `013121edf6e38ccd2090474a211ff7ab37c7f9d17fd9a2504ebab90387802e18`；
`task20_dispatch.py` `04e10941e0112356cbd7889730be9bccf8f7fc25f0450a06674c542052a90b12`；
`test_task20_finish_cancel.py` `aad2128efb0ab6a0ececbf06457e5c84530ff47d74b78c3ece9721ce89ed4b25`；
`three_qa_cfd.py` `a36e7bfbdbbfc6ee4338eb2c8a76ce7b1f9c9cf47e3310373ce7b5cf12ec91d7`；
`test_three_qa_cfd.py` `2c4d758650c86350ed3e81e65188feea3d6ae4a4375608ef6a3d5ec5bdee73ed`。
原件位于 `.omo/results/task20-host-frame-20261107-37a0d4f1/`。此修复不证明 root unit、
其后代或其他 actor 已停止；受保护 root transport 未获具体批准也未运行。
Task20/25/26、部署、科学和统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 主机阻塞控制写入与取消

旧版真实 Windows 满管道在约 0.15 秒出现夹具取消后仍等待原 2 秒截止，约 2.016 秒才返回；
原日志 `.omo\results\t20-write-baseline-5423a3d6\run.log` 的 SHA256 为
`6a141daef329d6856d1974897f4d361b1a9c1086756e10ee76d814f178088d42`。
该数值只描述私有控制写入的反例，不证明受保护 unit 的状态。

当前私有写入在等待原写入线程时分段调用原 context 检查，并在失败后阻止剩余分片、尝试取消
该线程的同步 I/O；结束期限不超过原期限及已观察的取消期限。写入失败使原 exchange 不可重试、
接收或完成；无法确认线程退出时保留原流和句柄并返回 `OwnershipOrRecoveryUnknown`。
普通 manager 帧使用原 context 检查，已观察取消后的专用取消帧使用原取消期限，避免递归发送。
读取器解除阻塞时若关闭已开始，不再写入新读出的私有日志字节。

其中期限回调及线程取消同时失败的注入反例在修复前分别于 Windows 与非 root WSL
暴露原始 `OSError`，没有返回所需的未知所有权状态；原日志 SHA256 分别为
`427ed3f18e08d79c87582033a057372fd8af717d6c10b5edba967bdd49444a94` 和
`858ef7c2871507c5fb763f5dc04f658cf98b5b1fd921486c2e58bfeb076f383c`。
现保留实际异常作为原因并明确返回 `OwnershipOrRecoveryUnknown`。

当前 Windows 定向 **96 项 PASS**，包括真实普通子进程、满管道、原 Windows 进程句柄、
实际 `AF_PIPE` 取消端点和取消写线程；非 root WSL 定向 **62 项：56 PASS、6 个 Windows-only SKIP**。
日志 SHA256 分别为 `bb32dcaa0d5572b72ce07d2464b01b1b8b6ea566f5b8c3da0e7450b27419f511`
及 `7d39cbf5574e7e52af60c025e8fa32fa60a0a906d28ee28532e6815e9c853c5b`。
真实端点连接满管道的检查另连续执行 8 次；其 caller、claim 和请求仍为测试夹具。
原始日志在 `.omo\results\t20-write-final-win-49a42b02\`、
`.omo\results\t20-write-final-wsl-05c19cfe\` 和
`.omo\results\t20-write-endpoint-repeat-14841881\`。

取消时控制帧可能已部分或全部送达；不可声明未送达或 unit、后代已停止。
日志、文件刷新及取消端点本身可能阻塞，分段检查不是硬实时保证。
未运行受保护 root transport、生产 registry、CFD、HTTP/MCP、Qt/CTest、部署或科学验证；
完整原生覆盖门、Task20/25/26 与统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 原生私有写入的期限竞态

提交 `7971aeef` 的 `FdChannel.send` 在 `select` 可写后没有再次核原截止，最后一次
`os.write` 返回后也未核截止。非 root WSL 使用真实 pipe、对可写返回和写入返回分别注入
延迟时，父实现对两个已过期场景均错误返回成功。父版本原始源码 SHA256 为
`dad621f399e4c12228e3b1d1f58913aa928ace199ce58f77d35ef9e0dc4f4752`，失败日志
`.omo\results\t20-native-send-parent-c2033c38\wsl.log` 的 SHA256 为
`fe0eae04b3287b131e84450b4e21fc765dba1a326b84b7f3188e062a11dc9afc`；
延迟是测试注入，不是实际内核调用耗时的测量。
首次在 WSL 直接读取 Git 父版本因 Windows 格式的 worktree gitdir 不可解析而失败，
保留 `.omo\results\t20-native-send-parent-18caef2b\wsl.log`；后续由 Windows Git
提取同一 HEAD 原件，再在非 root WSL 中执行上述反例。

当前实现于每次可写通知后、写入前以及每次写入后检查同一原截止；到期时明确返回
`BlockBudgetExceeded`，不继续后续分片。若写入已经完成，字节可能已部分或全部送达；
错误不是未送达证明。按期分片仍按原序发送，既有 pipe 安全块与限额不变。
分段检查也不能保证 OS 调度或阻塞系统调用的硬实时上界。

Windows 定向 **135 项：120 PASS、15 SKIP**，包括软件契约与平台限定检查；
非 root WSL uid 1000 定向 **105 项 PASS**，包括真实普通 pipe 和进程，受保护
unit、身份及存储仍是夹具。日志分别为
`.omo\results\t20-native-send-windows-978de95a\windows.log`（SHA256
`f30ab6849ff9c9454591d6fd4a3168381bce4ce6f4d7271c4841b95632556171`）和
`.omo\results\t20-native-send-wsl-71625b74\wsl.log`（SHA256
`ad56ddfced316fdc518b1fe0a3bc17db56815469f0ed2e2210c71d7e9b06568a`）。
不证明 root unit 停止、完整原生 actor 覆盖、Task20/25/26 或科学验收；
受保护 root transport、真实 CFD、Qt/CTest 和统一跨家族复核均未执行，
本增量**未经独立复核**。

### 2026-11-07 caller 握手与显式续跑的原期限

caller 的 bind 帧只有在读取线程结束、解析及原截止检查均完成后才进入保留帧；
父观察的最终身份检查后同样重新检查原截止。过期父检查不释放原 claim；
创建新 claim 前、持有 claim 后及续跑准备记录之间均核原截止，过期后不再创建
context 或继续写下一条记录。claim 初始化跨限时保留该实际 claim，不自动回收。

原 claim 的独占 Windows 句柄重命名前核期限；移动后如期限耗尽、身份核验或
目录 flush 失败，保留移动后的原件并报告 `OwnershipOrRecoveryUnknown`，不宣称
回滚。子目录发布前后分别检查 flush 和原截止；发布后失败保留数据及 claim 并报告
unknown。公共 CLI 对运行能力缺失、所有权未知与预算耗尽分别保留 3、8、124，
普通输入/契约错误仍为 2。单次系统调用、flush 与调度没有硬实时上界。

父候选 bind 的真实普通 pipe、身份及延迟夹具反例分别保存在
`.omo\results\t20-caller-parent-windows-7a542cff\windows.log`（SHA256
`69eae081e17ada27183053bcfe72eb8a0d7f2e354915aba857755caa2fcc276b`）和
`.omo\results\t20-caller-parent-wsl-a3d05021\wsl.log`（SHA256
`506a5c12dbc93fee9804f9d0b52fa4a58ee697f82fb391933d2fa67d74a3f2b3`）。
新增发布、flush 及 CLI 映射夹具对修复前的中间候选分别暴露 7 和 5 个失败；
Windows 原件 `.omo\results\t20-continue-extra-parent-win-4441d49c\windows.log`
SHA256 `d61131bd137c3c3bca2962288ee7c7fa881dfa8ac7a738d130d089d4234d35ae`，
WSL 原件 `.omo\results\t20-continue-extra-parent-wsl-86840831\wsl.log`
SHA256 `500e13bb166a46731fce857857c73c29c8059214c125143ddd4dbff114806557`。
这些注入延迟和失败不是实际系统调用耗时或故障发生率。

Windows 扩大定向 **196 项：193 PASS、3 SKIP**，包括真实临时 claim、
Windows 持有句柄 no-replace 移动和普通 pipe；目录 flush、身份及续跑主流程中的
部分能力为夹具。日志 `.omo\results\t20-continue-final-win-5af246f7\windows.log`
SHA256 `94fd86cfd47a429d6c9404698ff23223baa492a7cba59aef7b70ab019772db1e`。
非 root WSL uid 1000 适用定向 **94 项：86 PASS、8 Windows-only SKIP**，日志
`.omo\results\t20-continue-applicable-wsl-7f2988ca\wsl.log` SHA256
`a1600c8062898b2c21d624db620c73313aa10bced5bac0f7b89ff691673f699e`。
先前 WSL 误选 Windows retained-handle 测试，99 项中有 4 failures、1 error、
8 skips；其原日志 `.omo\results\t20-continue-final-wsl-1a90be1e\wsl.log`
SHA256 `d46844dc0a51a6d94a0f567fca23581a0127e070e212b930b8cc18b76a4c1ae`，
未把该次执行写成通过。

原 caller 的父观察发生于 `RunContext` 和取消端点创建之前；该早期阶段的取消
传播仍需单独验证。旧中央软件 QA 绑定的是更早源码，不自动适用于本增量。
本次未执行受保护 root transport、生产 registry、真实 CFD、HTTP/MCP、Qt/CTest、
部署或科学验证；完整 actor/写者覆盖、Task20/25/26 与统一跨家族复核均 OPEN，
本增量**未经独立复核**。

### 2026-11-07 service observer 并发中止

提交 `7971aeef` 的 service adapter 在构造、bind 和整个 `observe()` 等待期间持有同一锁，
使并发的 abort、状态查询和第二次 observe 无法及时进入。以该提交的原始
`task20_service_observer.py`（SHA256 `e871c56930bbd1834a9e2fafca8a534e68b0fad7eb880909ea64bdd8eea17a51`）
在内存中装入当前四项线程夹具，两端均实际得到 **4 FAIL**；Windows 日志
`.omo\results\t20-service-observer-abort-7e2a8b4d\baseline-windows.log` SHA256
`91c2fe5f9bf953805dd521401672c50b456cb16302f3c03f308f85544e42a147`，非 root WSL 日志
`baseline-wsl.log` SHA256 `9aaf127ff3ff2c8444e0f9f542cb95879e47cb5bab7f9790bd919d50985f728d`。
这验证的是 service 内线程合同，不是实际 HTTP/MCP 调用。

构造、bind 和 observe 不再全程持状态锁，期间保留单槽；中止在构造尚未返回时登记待处理意图，
随后不再绑定。bind 或 observe 已开始时只对原 Windows Job 调用 `TerminateJobObject`，
将原持有句柄标记为强制终止，并等执行中的观察返回后再释放；不能将此动作解释为
正常取消、native unit 停止或 cleanup 完成。重复 observe、重入 start 和已中止观察的成功
返回均拒绝。关闭服务时，原父观察在相关子操作和读取线程完成前仍保留，但不再向外提供。
原子进程或 capture 线程未在原截止与取消宽限的较早者内退出时，保留原句柄并返回
`OwnershipOrRecoveryUnknown`；退出后仍须显式重试关闭。系统调用及线程调度不具硬实时保证。

该中间候选的 Windows 扩大定向 **98 项 PASS**，包括真实普通子进程、独占 Job 和 held handle；
其中 service context 与阻塞读取器是有界夹具，不是完整部署。两个 Windows Job 生命周期
检查各另重复 10 次，20 项 PASS。该中间候选的非 root WSL uid 1000 适用定向 **66 项 PASS**，
service `ObserverContext` 为夹具。日志分别为
`.omo\results\t20-service-observer-abort-7e2a8b4d\windows-r2.log`（SHA256
`999006250d612384ec536f5d5d51f07af6da893da8f6143e4dc23dd20463ec49`）、
`wsl-r2.log`（`2012b7041a7b1f5c98489c31f4887ebdec34c696f08eb02fc33dd6e4a2e75d63`）及
`windows-repeat.log`（`c257ef474ee8b645a99d58aa3ccb7cbda7c38fe41b78c47821771332be916e97`）。
首次 WSL 命令使用不存在的用户名 `94720`，未启动测试；改用默认 uid 1000 后实际运行。
central software 选择器现覆盖 service 合同检查，真实 Windows Job 检查仍单独运行。

尚未验证原 caller 的父观察与受保护 native unit 之间的协作取消、root transport、
生产 registry、真实 CFD、HTTP/MCP、Qt/CTest、部署或科学；完整 actor/写者门、
Task20/25/26 及统一跨家族复核仍 OPEN，本增量**未经独立复核**。

### 2026-11-07 service observer 首次取消期限

继续检查上一中间候选发现：取消后 `observe()` 仍可能按原运行期限等待 child 或
capture；每次 `close()` 又从当前时间重新计算宽限，bind 与父回复的阻塞写入未轮询
取消，未退出的控制写入线程也未纳入句柄释放检查。对该候选的 observer 源码
SHA256 `db6baa80e2e658bc3c8ca90b4f31b0e65ee523e1720fbf5facada5250f4ae0ce`
和 service 源码 `0fd7802c5ccdca8aa60f2a5818298a2d2d6e9cc61db4380e26623336a79e6239`，
两组各四项有界夹具在 Windows 和非 root WSL 均分别为 **4 FAIL**。日志保存在
`.omo\results\t20-service-observer-abort-7e2a8b4d\`：
`deadline-baseline-windows.log` SHA256 `845c87d86bcec1b9aac74e06f0f94e849a6d71f5ddab96c648efe1412675638f`、
`deadline-baseline-wsl.log` `4939409a29a00ec3519027fe5a1cc6e2b65bd85fe5e609923e8bca15a856540c`、
`deadline-early-baseline-windows.log` `4780d90fabb71ebe9e1a298133d83589cf1e1ef860c5577aaa2f749b059a6a4a`、
`deadline-early-baseline-wsl.log` `9831091e7af587b48b0958573eaf71df1cd9be0c24958955f3154915522d583b`。

现在保存首次 abort 的单调时刻，清理截止取该时刻加原配置宽限与原运行截止的较早者；
重试不能重新获得宽限，超时后只有在原 child、capture 和控制写入线程已退出时才能
非阻塞释放原句柄。bind 和父回复的私有写入使用原控制线程登记、取消轮询和同一清理
截止；child 与 capture 等待也分段检查取消。终止或线程退出不能确认时保留句柄并报
`OwnershipOrRecoveryUnknown`。服务构造尚未返回时只能先登记首次请求；构造本身并未
被证明可中断，可能在请求后仍启动 child，返回后才对该原 Job 处理并使用原截止。
abort/close 的有限清理仍可能在状态锁内等待；系统调用和线程调度不提供硬实时保证。

修复中间候选的 Windows 定向 **60 项 PASS**，非 root WSL 定向 **40 项 PASS**，均无
skip；进一步覆盖 caller、continuation、finish 和 pipe 的 Windows **95 项 PASS**、
非 root WSL **79 项 PASS**，均无 skip；日志 `deadline-expanded-windows.log` SHA256
`52b4d35bdc998456f2e08be8868e981699fcf4dced9a425afee66263d6c473de`、
`deadline-expanded-wsl.log` `db608fdf40ead867622010c67a400937717871225bbfa768c5ed9881a5824838`。
中间候选的三个真实 Windows 检查各重复 10 次共 **30 项 PASS**；WSL 纯软件期限夹具重复
5 次共 **40 项 PASS**。中间候选日志分别为 `deadline-target-windows-r2.log` SHA256
`8c6df4fd46ce241089ba4c89c7a71add398c87c833f174f519e1f13483ad8fec`、
`deadline-target-wsl-r2.log` `60b8574bf5792face542332b1e4955f55d562bf331382c88107778b6e70e562e`、
`deadline-owned-windows-repeat.log` `86d56c2ae10fa6b751ad2f8cea32e329400f72d0643faa4edd5ea1753bc2bb99`、
`deadline-wsl-repeat.log` `8b91c4f90a9b78a91f9ec2ed3aaa00961ba338369e4db2afe0362355f8624a6f`。
Windows 首次修复测试为 24 PASS/1 FAIL：事件等待提前约 2 ms 返回时，测试误要求剩余时间
恰好为零；该失败原件 `deadline-target-windows-r1.log` SHA256
`9c05b0d29adbe3279048b481a9d2ea344dbb0b37241cab89bade1ee35214d431` 保留，
后续检查实际等待原截止后再验证重试，不改变生产截止。原 `eeabd349…` central context
绑定的是修改前源码，不能用作本候选结果。

追加检查发现，已登记但因 `Thread.start()` 失败而从未启动的控制写入线程不能调用
`join()`；中间候选在该夹具上得到 1 ERROR，原件 `deadline-unstarted-baseline.log`
SHA256 `af90d73c204849d21f887d55a88452c1bdc86f9801db5611b4e7f756265abc70`。
现对已启动线程才执行 join，未启动线程不阻止释放；仍拒绝释放任何活跃线程使用的句柄。
当前候选扩大定向 Windows **96 项 PASS**、非 root WSL **80 项 PASS**，均无 skip；
三个真实 Windows 检查各重复 10 次共 **30 项 PASS**，WSL 软件期限夹具重复 5 次共
**45 项 PASS**。对应日志 `deadline-expanded-windows-r2.log` SHA256
`6813d6f00bcd625ad01a892a475be8b4b717b6b2be9550b97f84d35745c86365`、
`deadline-expanded-wsl-r2.log` `9deb4db169f2c92862c00b11219f19b58b30aa4acc21007f4bdfce94f1b39335`、
`deadline-owned-windows-repeat-r2.log` `fecd3052d576d4f5168baf066f317080ca1e0c803ef4f00d7c8685b0910d836d`、
`deadline-wsl-repeat-r2.log` `ac80cbbf4e1de26729a5a2cb707acc0a7a8510911a65e9e73c789779e8401446`。

实际 Windows Job 检查使用普通 sleep 子进程和受控阻塞 pipe，不是生产 CFD；其他计时
和 service 反例使用夹具。未运行 root transport、HTTP/MCP、真实 CFD、Qt/CTest、
部署或科学验证，原 caller 早期父观察的端到端协作取消仍未证明。完整 Task20/25/26
和统一跨家族复核仍 OPEN，当前增量**未经独立复核**。

### 2026-11-07 单次授权的 root 传输观察

用户明确批准一次 Ubuntu-24.04 WSL root 临时服务及 slice 探针，本次许可已消费。
实际服务限制为 20 秒（不超过批准的 25 秒）、256 MiB、100% CPU、16 tasks，
文件大小软硬上限均为 8 MiB，文件描述符软硬上限均为 64。限额作用于临时服务，
不覆盖位于其 cgroup 之外的 root 启动器；本次未修改生产 registry、挂载或安装软件。

单次探针退出 0，限定 capability 检查 PASS。DynamicUser 实际 UID 63426，unit
InvocationID、MainPID、进程出生身份及 cgroup 匹配；root `systemd-run` 客户端
位于 `/sys/fs/cgroup/non-systemd`，双方三个 stdio pipe inode 一一对应。当前
`DirectChildWait4` 实际回收该直接子进程，返回退出码 0 和 CPU 0.00628 秒；服务
`cpu.stat` 的 `usage_usec` 从 17352 增至 47452。unit 属性、服务 cgroup 的
`memory.max=268435456`、`cpu.max=100000 100000`、`pids.max=16` 与上述 rlimit
均实际读回；不能将 wait4 与服务 cgroup 的数值直接相加。

完成后核对原 slice inode 和空状态，只停止本次空 slice；独立非 root 只读检查确认
service 为 `not-found/inactive`，slice 为 `loaded/inactive` 且 cgroup 已不存在。
总耗时约 0.425 秒。脚本
`task20-root-transport-probe-20261107.py` SHA256
`2fa2dec2b52c79df9f3fdaeeefff538f8dd2bd7628619101e0c2d6eac86eab02`，
原始日志 `task20-root-transport-probe-20261107.log` SHA256
`4a48824345d1519723b45f7176a7a46b25e65cb7f4f9d03230861d5b0cb1e864`，
均保存在本会话持久目录。候选为 HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`
的 dirty/untracked 工作区；脚本对实际使用的源码逐字节绑定并在执行后复核。

这是合成短服务观察，不是生产 root manager 或受保护 runtime 证明。各 `systemctl`
客户端的 CPU 差值未绑定出生身份，最外层 WSL 客户端、root supervisor 的最终 CPU、
全部 actor 与写者正向历史仍缺失；`nativePayloadMonotone` 与
`allNativeTransportAndUnitActors` 均保持 false。未运行 CFD、HTTP/MCP、Qt/CTest、
部署或科学验证；Task20/25/26 整体及统一跨家族复核仍 OPEN。此次文档更新使先前
覆盖本文件的全仓源码清单成为历史候选，不将旧 central QA 冒称当前清单结果。

### 2026-11-07 维护辅助程序身份与 wait4 原件

针对 `run_pinned_helper` / `run_helper` 的维护路径，原实现只在启动前校验目标文件，
记录的程序哈希来自请求，退出使用 `Popen.wait()` 丢失最终 CPU。非 root 实际子进程
反例将启动边界替换为 `/usr/bin/cat` 而保留 Python 程序 pin：旧代码错误成功；另外两项
反例缺少最终 wait4 字段。该替换是测试注入，不是生产文件曾被替换的证据。

现在启动后用现有 `DirectChildWait4` 绑定直接子进程的 pidfd、出生身份及 `/proc/<pid>/exe`
的已审核 SHA256；双管道继续按原上限排空，原 owner 独占 `wait4`，实际退出和 CPU 回执
追加至原 `control/helper-events.jsonl`，全部字节仍占原 manager grant。失去 wait4、
不匹配、输出超限、授权清单变化和过期均不能报告成功；耗尽清理期限或强制结束仍按
原机制报告 `OwnershipOrRecoveryUnknown`。退出回执已经落盘后若原截止耗尽，回执只证明
已观察到的退出，不代表操作成功。短命进程若在绑定前退出会明确失败，不保证无竞态。

实际非 root Ubuntu-24.04 WSL（uid 1000）通过该生产 helper 执行了 10 次只读
`systemctl show systemd-journald.service`；10 个已审核程序哈希、身份绑定及退出回执
持久写入同一原 journal，单个回执 CPU 为 0.002998–0.004072 秒，manager 原 grant 实际
累计收费 10695 字节。脚本
`task20-helper-accounting-observe-20261107.py` SHA256
`7836d6c0f0c598a282e2c5a3da68c2557dc5200a8f45bcf685a2e6048ba1c014`；
日志 `task20-helper-observation-20261107.log` SHA256
`6cc64d45185f4bd176bcac754ce4d96860e8c2dffb61ad33cd82e6a924e49903`；
`task20-helper-observation-6311f58dafeb4c03a86f67aa563b970d/summary.json` SHA256
`7352b830901c10966c2200db8c3d0decfa29b634c1697165c22d3c2244d00c26`；
其中 `journal/control/helper-events.jsonl` SHA256
`0a6fcbb310628ed4cef588306fce6689432999545b11f3ec321374ac00741ca3`。
原件均在本会话持久目录。回执范围包含已等待回收的后代，且可与 cgroup CPU 重叠；
可执行文件和 cgroup 仅在绑定时采样，不能直接相加或宣称全程连续性。

本候选 Windows 定向 102 项为 64 PASS/38 SKIP，日志 SHA256
`b496b8fdd211ee2dd5012d1721142f34019bd1cef91f4d84314f7959b9168314`；
非 root WSL 适用定向 85 项 PASS、无 skip，日志 SHA256
`374b4f239d294d4706c0017258f8a8a9a650fb1eff9426c5678c062ebad699b1`。
另保留扩大 WSL 102 项中 15 个错误：`maintenance` / `preparation` 的既有夹具在
setup 中将 Linux 路径传给要求绝对 Windows 路径的契约而拒绝，相关夹具和路径契约与
HEAD 一致；失败日志 SHA256
`ce144b66f90ea3da1fe59cf068b4dfa4ee0cbe8ba819b4a23d37856dafe28909`。
85 项通过不覆盖这 15 项或证明整个 WSL suite 可用。

实现源码 SHA256：`task20_initialization.py`
`e6d82eb8880037f38f547a01cbe0a4025c2808fb238df3b7c5fbff21dbe3893e`；
`task20_wait4.py`
`dcf02a72ab6f424a8a70dc221dd3b6aff048dbe523a415bf70c8103db52ebde6`；
新测试 `test_task20_helper_wait4.py`
`fdb839283e2c6dc153020a14844e46f13b72c071afd37de9ce8fc07361fcb498`。
候选仍为 HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1` 的 dirty/untracked 工作区。
真实生产 root manager 的默认 `systemctl`、取消/停止路径、最外层 WSL 客户端及
manager 自身最终 CPU 尚未全部覆盖；两个完整覆盖标志保持 false。未重跑 central QA、
root 探针、生产 registry、挂载、CFD、HTTP/MCP、Qt/CTest、部署或科学验证；前一 root
探针和 central context 仅属于其原源码。Task20/25/26 和统一跨家族复核仍 OPEN，
本增量**未经独立复核**。

## 2026-11-07 维护取消时限与未绑定 unit 的未知归属

候选仍是 HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1` 的
dirty/untracked 工作区。维护私有通道在完整帧交付 `serve` 时取单调时刻；
有效原 owner/请求的首次取消在记录输入前冻结 `min(原截止, 首次观察 + grace)`。
校验、输入日志、管理器核验和取消记录耗时都消耗同一截止；日志失败不重置该时刻，
完成记录后已超时不能返回成功。无效 owner 或请求仍记录输入，但不能开始取消计时。
该截止仅在当前活体 session 内保存；日志失败不证明已持久化取消。

configured manager 启动直接子进程后、绑定原 unit 并注册清理前，身份、HELLO
或 wait4 绑定失败会明确报告 `OwnershipOrRecoveryUnknown`，异常链保留根因及待核资源，
不按名称盲停 unit。已绑定后的停止、空组证明或原 launcher `wait4` 若超时或 I/O
失败，同样报告未知并保留原因，不重开期限或重试。正常完成所属清理时仍保留原操作
错误；launcher 自然退出并不证明未观察到的 unit 已清理。若外层强制结束 launcher，
其未知状态可能覆盖上层诊断；异常链是否完整持久化尚未证明。

父候选软件反例保存在本会话 `files/`：取消计时日志
`task20-maintenance-cancel-before-20261107.log`（4 FAIL、1 ERROR、1 PASS）SHA256
`97a90614e8af80e5be2a2f677efb13bb232354b1648d30853e30e17765ab0a2e`；
取消输入记录失败时未冻结截止
`task20-cancel-input-failure-before-20261107.log` SHA256
`d7e0b8372e26055fdf966a07802721d0d267279f1700f6a2fac76ae549b45afb`；
原 unit 绑定失败误报预算耗尽的两项反例
`task20-manager-unowned-before-20261107.log` SHA256
`7cdd9ce93f9c163ae1536908634629d9c9fd326001346d33c857af0e907b8049`；
停止失败误归类的 1 FAIL/2 ERROR 原件
`task20-manager-stop-before-20261107.log` SHA256
`70a9a21d27fee8e8a466694a11e94337f19c2d69663a030bd16c32d5f77d83ea`。
以上均为软件注入，不是生产 unit 已发生泄漏的证据。

当前 Windows 定向 114 项为 83 PASS/31 平台 SKIP，日志 SHA256
`fe01caec40834cbd70f67b4c7a9b731cc7e7446767137a68aea3a844230e3baa`；
非 root WSL 适用定向 103 项 PASS、无 skip，日志 SHA256
`5bd9439264eb671936e8fc5124dc75e55249ae456ff86e9485f247da6c4653cc`。
WSL 包含真实普通 Python 直接子进程、pidfd/非消费 `waitid` 和管道；其 systemd
与受保护边界为夹具。Windows 中央 QA 选择/准备测试 20 项 PASS，WSL 选择合同
2 项 PASS；原件 SHA256 分别为
`98a9adde25453c0866a78f1bf5f2f418eeb26dbbbba80298f369a3fea8754f7b`、
`b4baeaf44914b434ffd4d55657ff64052dc87402ddf40a5600179d618e7b0d8a`。
首次将 QA 夹具输出错误放到仓外 session 目录导致 4 个 setup ERROR；移到原 `.omo`
拥有目录后通过，失败日志 SHA256
`c77215a9cd171c0eb65d02784b6cc15070b3bc5fe73b0b05140fae58c83491c7`。
两端中央断言入口各运行 16 项、176 次断言，JSON SHA256 分别为
`b1c8312e56c4e9697c7b5c35ad887fe275222c6efe2f58dd3ea23ed4cf73ef45`、
`b37fab41d4b60b85c40417e5adf963198c96f8f6a4c15b095615898df4b989d3`；
这不是完整 central grant 运行。

源码 SHA256：`task20_maintenance.py`
`c646d96277d7e7a5d46fe2df181327a2a5b8d29664bb759eddb84b606bc4bce8`；
`task20_execution.py`
`d0d43a30b579ce7d4d914583e5884e6eb7c02f2241f3ae89d34e20607b3e3adb`；
`test_task20_corrections.py`
`8606991310af3e4db76e7699a05c7cfca0312ee0035ae9301800be9a4c3206b6`；
新测试 `test_task20_maintenance_cancel.py`
`98a044ffe9681273551b68bf1b606149a8d7872cf84ddcd16f6f15843e4e03c2`、
`test_task20_unowned_startup.py`
`2c37316ae2f1e7e3706adb5a1ac697b5a390ac239aaa391568027fa09a9ecdb3`；
`three_qa_cfd.py`
`61557ee3a38bbdd6dc9a1a004691dc31665fb28d0c520cac2c259c63751b535a`；
`test_three_qa_cfd.py`
`7668ee42eafbf2ba9cd69a7372c42e759061ad1a9788e25cebdc364eb1305e4d`。

维护动作执行期间尚不能异步读取已进入 pipe 的取消；观测时刻不等于远端发送时刻。
同步日志/系统调用阻塞也不提供硬实时保证。configured manager 的检查和停止客户端
尚未全部绑定/计量；启动后、绑定前身份不可证明时只保留未知，不能宣称 unit 已停止。
两个完整覆盖标志保持 false。未重跑完整 central QA、root 探针、生产 registry、
挂载、真实 CFD、Qt/CTest、部署或科学验证；前次许可已消费，历史原件不自动绑定
本候选。Task20/25/26 与统一跨家族复核仍 OPEN，**未经独立复核**。
本轮 Basic Memory MCP `127.0.0.1:8765` 无监听、读取失败，任务记录待服务恢复后补写。

### 2026-11-08 Task20 封存原件固定字节及宿主确认

在非 root 临时目录夹具中，旧实现首次按 `readAt_s=9.9` 预记账 33 字节，
第二次生成 `readAt_s=10.0` 后实际写入 34 字节。这是软件反例，不是生产 root
运行故障的证明。当前 `persist_seal_origin` 接收首次预记账的不可变字节，重新观察
原 unit 和 admission，除允许时间前进的 `readAt_s` 外要求完整记录一致，然后写入
最初字节；时间倒退、身份变化、超额、已有文件和重检失败均拒绝。

随后发现仅向 host pipe 发送预记账帧不能证明原 host journal 已记账。当前 manager
发送绑定 owner、原 root hash、字节数和 SHA256 的 `seal_origin_precharge`，host
先将费用写入原 `SharedLogs` journal，并用同一 `LogicalWriter` 持久记录事件，再
发回相同身份的 `seal_origin_precharge_ack`。manager 验证确认及排队取消后才进行
第二次观察和持久化；返回长度须为同一整数，`root_binding_saved` 还须与该次确认
的字节数和哈希一致。拒绝提前、重复、跨 owner、错误根、长度/哈希不匹配和取消；
host 记账或事件写入失败时不发送确认，已记账费用不退还。确认不是跨崩溃事务、
连续身份监控或对已写入原件的独立受保护读回证明。

父候选的两项确认测试均失败：一项在写原件前仍只看到普通预记账，另一项在未收到
确认时没有观察到注入取消；Windows 软件反例日志 SHA256
`6be16c78859680695db75330c914c054ccf1e752622d27b8986ba4914cf3e10c`。
当前 Windows Python 3.12.6 定向 **101 项：93 PASS/8 Linux SKIP**，日志 SHA256
`19c691f2ddf04efb460952a6f653621aa2ec4b7f907f2c40d7a6b52275d78280`；
Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 **65 项 PASS**，日志 SHA256
`0bd1a4d64cb3ab4cd47e36c416d13cd96e46ccd25cc42fd85dad6e83146b1a6f`。
Windows 包含真实普通子进程/private pipe 与 journal，WSL 包含普通子进程、
真实 pipe、无确认及取消场景；unit、root 配置和受保护存储仍是夹具。
原首次固定字节增量的 Windows 79 项（71 PASS/8 SKIP）与 WSL 12 项 PASS
分别为 `361173065fcc9c1a525fedc1933ef214872d3820c9dd031e8ac3efbfe034426f`、
`8a2c23b5e3e956ae8d84fbdffbd610be26665a3292cf89a5e98e8c9b4e68c004`；
其首次 Windows 宽选择还有一次模块导入错误，已保留原日志并重跑。

本次测试时 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树混有其他
未提交工作；下列为适用源码/测试内容 SHA256，不能将全部 dirty 内容归于本增量：

| 文件 | SHA256 |
|---|---|
| `tools/cfd/task20_manager.py` | `3311bf32f8611f6400deb71408d41d70ce806af92f6860d314b0d9826b58bb2a` |
| `tools/cfd/task20_execution.py` | `459e48cdb146db2d617fa8bbf90bb19534f488523b2b257c31a7ae569a3c39b0` |
| `tools/cfd/task20_dispatch.py` | `bb2838c5099a3bf50834d7f2bb1eab32179d718a4e0370b9009ba23c4179bcb3` |
| `tools/cfd/tests/test_task20_corrections.py` | `9ee1b16d23a3284d9b459cfa4665ad4bed9dfac7628cf85c18d10c42ef3ef8ca` |
| `tools/cfd/tests/test_task20_seal_origin.py` | `04a309e77d361c1ebb0b2a915f50456f1cb5902013b9271a5b39f1d832a8ec86` |
| `tools/cfd/tests/test_task20_origin_ack_host.py` | `ad594ea5a2087afcdeb73f1b155f388dbc361e96b2611caa7da328edb8937ce2` |
| `tools/cfd/tests/test_task20_transport_tail.py` | `d2a80441340f3fbd963d6edb2075e2741ba7c85b8eafacb9d84da6f7f37f5f69` |
| `tools/cfd/tests/test_task20_launcher_tail.py` | `7580536a6451c92e996efb5fae0d2319b6d299e5fc000ed8627e9947e867e65a` |
| `tools/three_qa_cfd.py` | `813b9b1a80b4e0a84bb5143c81b6190ca16c953ae16bd38ab37bb5360ab22682` |
| `tests/test_three_qa_cfd.py` | `f6b657067fffd2893364b610f0dbb1be2093f4e02fb96bce8034ce6a43b05355` |

这次确认只覆盖 `seal-origin.json`，不覆盖 manager stderr 或
`native-payload-exit.json` 的其他远端预记账；configured manager 的 `systemctl`
检查/停止客户端、最外层 WSL 客户端、manager 最终 CPU 与全部 actor 仍缺实际绑定及
无重叠计量。`nativePayloadMonotone` 和 `allNativeTransportAndUnitActors` 仍为
false。未运行完整 central grant、root transport、受保护 registry、挂载、真实 CFD、
部署或科学验证；历史 root 许可已消费。Task20/25/26 和统一跨家族复核仍 OPEN，
本增量**未经独立复核**。Basic Memory MCP 的 `127.0.0.1:8765/mcp` 仍连接失败，
不能声称已写入 MCP。

### 2026-11-08 Task20 最终原件记账与外部容量增量

非 root 临时目录夹具复现两个独立缺口：旧 `persist_payload_exit` 只检查新记录自身长度，
未将既有外部文件计入 `C_linux`；第一次修订仍遗漏外部父目录自身的逻辑大小。两项反例
分别按预期失败，日志 SHA256 为
`52844b25fed29b2cf9379401b883468c9d321758e50eba35f75b33e3c252a726`、
`7da1baaca2bc0080d4f5315d008db5466d183d4676377922a9acfb94c425c1f6`。

管理器现发送绑定原 owner、root hash、字节数和 SHA256 的 `payload_exit_precharge`；
host 先在原 `SharedLogs` journal 扣费，并用同一 `LogicalWriter` 持久记录事件，
然后返回同身份 `payload_exit_precharge_ack`。管理器在原期限、已观察租约和取消
截止内验证确认、处理排队控制后，才持久化预记账的同一字节；拒绝重放、错根、长度、
哈希或 owner 不一致。host 验证最终帧与同一预记账一致，并在完成事件落盘后才发送
`manager_finish_ack`。日志或事件失败时不确认，已经产生的费用不退还；未收到 native
完成帧时允许对诊断原件预记账，但不能产生成功终态。

两种受保护原件现在共用外部目录测量，计入父目录和其他外部条目，排除独立计量的
payload FS/image，拒绝链接或特殊节点并显式传播遍历错误；创建空文件后再次测量，
目录增长导致超限时保留空文件且不写原件。该检查不是硬配额或并发写者完整证明；
`fsync` 无法被此逻辑中断，确认也不是跨崩溃事务或独立受保护读回。

当前 Windows Python 3.12.6 定向 **127 项：109 PASS/18 Linux SKIP**，日志 SHA256
`d9bc9419e3836480ce6a29bb6c72a2fb2df2966b5a313853dd3452190fe31c20`；
Ubuntu-24.04 WSL uid 1000、Python 3.12.3 定向 **143 项 PASS**，日志 SHA256
`1edc5d3cead4a617ded750b5de1e9cb659d8ec517ba3fafed25a6137603ad6f6`。
Windows 覆盖真实普通子进程/private pipe 和 journal；WSL 覆盖普通子进程、真实 pipe、
临时文件、租约与取消；unit、root 配置和受保护存储仍是夹具。Windows 首次宽选择因
`tests` 同名模块导入失败，第二次将 QA 原件放在 owned root 外被拒绝，原失败均保留；
随后使用仓库 tests 路径和专属 `.omo` 证据目录重跑。原件位于本会话 `files`。

测试时 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树另有既存改动；
以下仅绑定本增量相关文件的当时字节：

| 文件 | SHA256 |
|---|---|
| `tools/cfd/task20_manager.py` | `4a9036688228453259ab605ae9499b311f54699ed3cecf3325da2d22223e9740` |
| `tools/cfd/task20_execution.py` | `b734358e82614ec422b3e860aa4c9b6dbc638831fcce682b224b3f846945b8a3` |
| `tools/cfd/task20_dispatch.py` | `b5998b9ed98863ba4462ea79cae712c6dd0ca7f1a1d5c307516f21fe7e7e041f` |
| `tools/cfd/tests/test_task20_corrections.py` | `6473df45204cbca651f19f9ce9bca786ea5dc1e19c5b0d43f6356b6477c20fdc` |
| `tools/cfd/tests/test_task20_seal_origin.py` | `114e1906d2ff72fc672302f1c3557261a34d0fa3e0aa66b81f6cf8dc63207c0b` |
| `tools/cfd/tests/test_task20_payload_ack_host.py` | `f8046a118343f0ace9277b65c491017ce5761ae2b50a72664b54e8df2cfa0f7b` |
| `tools/cfd/tests/test_task20_transport_tail.py` | `a0e3a8844d4325b1adb56c5b9d1452d23980adfd1c21d0c9a7394ba8de1e7415` |
| `tools/cfd/tests/test_task20_launcher_tail.py` | `a6faac659d46cee5315ab4e2f44ed870fa54034304b16bd3d04ac2cc56586b29` |
| `tools/three_qa_cfd.py` | `40c6a4e68a74d486844130925a663a1ff6c3bd84d421f10e4bf1abfd568fcdf7` |
| `tests/test_three_qa_cfd.py` | `e7daab8504dcd6d83259a286e8de1c6c47880355a4e867b460d03627f09719bc` |

该增量不覆盖 `manager.stderr` 的持久确认，也不证明所有外部增长、`systemctl` 检查/
停止客户端、最外层 WSL 客户端、manager 最终 CPU 或全部 actor 的无重叠计量。
两项完整原生覆盖标志仍为 false。未重跑完整 central grant、root transport、
受保护 registry、挂载、真实 CFD、Qt/CTest、部署或科学验证；历史 root 许可已消费。
Task20/25/26 和统一跨家族复核仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 manager stderr 确认与完成帧顺序增量

旧普通子进程/private pipe 反例表明，host 未确认持久记账时 manager 仍可写
`manager.stderr`。现按块绑定原 owner、连续序号、字节数和 SHA256；host 在原
`SharedLogs` 中持久扣费并保存事件后才确认，manager 验证相同确认、截止与待处理
取消后追加。启动期允许暂存一个严格匹配的预期绑定/封存确认；活动期继续验证并转发
及时租约。追加使用 root-private 父目录、首次排他创建、后续同 inode/大小检查、
外部容量复测以及文件和目录 `fsync`。扣费失败、错误/重复确认或取消不产生成功确认，
已扣费用不退还。取消或超时发生于写入期间时已有字节可能保留；`write`/`fsync`
不能由此逻辑中断，身份和容量检查不是硬配额、连续监控或跨崩溃事务。

另一个真实普通管道反例发现，native 完成帧和 stderr 同时就绪时，先处理 stderr
可能在等待确认期间向已关闭的 native 输入转发租约。当前先处理已就绪的 native
帧，遇完成帧后再排空 stderr；host 控制仍优先。更早关闭 native 输入而尚未处理完成帧
的情况仍可能失败关闭，不能宣称所有时间交错均成功。
原无确认反例日志 SHA256 `7b1444f0a472b64ec9a1e32108eb34fab404c162cb6511994841f0200eaa069c`；
完成帧顺序反例及修正后 4 项针对性检查的日志 SHA256 分别为
`72e03bcb2fb100e8cba14fe8a975a752e3ca0ee0679e1a140e23c5f912c19183`、
`6a7a8b30b18ade9658c1b6d8b635e14079247720150d7d5101a1a7b7bcd515e9`。
首次新增对抗测试还有 1 FAIL/1 ERROR：确认交错断言和真实尾部夹具的阶段安排有误；
修正后的顺序反例独立保留，旧失败日志 SHA256
`631deb20b5369bb2e0fa72f6e684be2801de8374c95d8be9aa51889db91addcb`。

当前 Windows Python 3.12.6 定向 **221 项：126 PASS/95 Linux SKIP**，日志 SHA256
`9b5e6e76227069812a5908566f2700fbbfd4b015317be67bfe93528c45baa22e`；
Ubuntu-24.04 WSL uid 1000、Python 3.12.3 适用定向 **187 项 PASS**，日志 SHA256
`4460ea6638946f8ae5b145e925f79f25feb0d0009468ccb3ddb23398f6352feb`。
扩大 WSL 选择误含 Windows 专属 retained-handle host 测试，202 项中有 53 个
`RuntimeBlocked` 错误；失败原件 SHA256
`a9c46c6015fd9b650ae09c73be5a3b78db307e4eead2b3f9ca79a92cb7ce8f46`，
适用选择排除该模块后重跑。Windows 覆盖真实普通子进程/private pipe 与 journal；
WSL 覆盖普通子进程、pipe 和临时文件，root 身份、unit 和受保护存储仍为夹具。

测试时 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树另有既存改动；
以下仅绑定本增量相关文件的当时字节，新增测试文件尚未跟踪：

| 文件 | SHA256 |
|---|---|
| `tools/cfd/task20_execution.py` | `d16e98b58ef87f0948b41849365097b1decb8a52e826d786a6a7efbf484ff052` |
| `tools/cfd/task20_dispatch.py` | `cf59f815a7f8e76d8ea01ba1bfd7c8e6034c06c7c15d69bf4d883fefbf86f578` |
| `tools/cfd/task20_manager.py` | `49e6037acd13f3e7c713c9b9666ad9874543432637419775e19cb996d0b2141f` |
| `tools/cfd/tests/test_task20_launcher_tail.py` | `9ddc091653b1ba54058b65eb270080ea04b202a0e9af6ad0ee988c8afe2a6a77` |
| `tools/cfd/tests/test_task20_stderr_ack_host.py` | `8d5d5653cd6256dc70f9cab096c6191194531148024ff7dde06caf09beb8e75a` |
| `tools/cfd/tests/test_task20_transport_tail.py` | `8f06eeb9893465ce18d96b60d774737bdcdc6231091fb218f20560fe09025494` |
| `tools/cfd/tests/test_task20_seal_origin.py` | `75137670ed197922aa05e27171ec9574fd779262f6a42ff0e23f74c44e46bebd` |
| `tools/cfd/tests/test_task20_corrections.py` | `a1959fd17fcc8aaaace823877af56715932a6e18b41e5d6b0ad66bc159dce16a` |
| `tools/three_qa_cfd.py` | `c2d818e3541d876f6d5af69e1f23c7d0147849920ace847fdba59a8f885ab3da` |
| `tests/test_three_qa_cfd.py` | `459ec874a42ce3e37ee48cd52536a82523ee9a9e249b78cea9640f23e019dfd0` |

该增量仍不证明所有外部增长、configured manager 的 `systemctl` 检查/停止客户端、
最外层 WSL 客户端、manager 最终 CPU 或全部 actor 的无重叠计量；两项完整原生覆盖
标志仍为 false。完整 central grant、生产 root transport、受保护 registry、挂载、
真实 CFD、Qt/CTest、部署和科学验证均未重跑；历史 root 许可已消费。Task20/25/26
和统一跨家族复核仍 OPEN，**未经独立复核**。Basic Memory MCP 初始化传输失败，
任务进度尚未通过 MCP 写入；本记录不是正式复核。

### 2026-11-08 Task20 configured manager 辅助程序准入保护

configured manager 的 `systemctl` 检查和停止客户端仍缺少原 grant 计费与可靠回收；
不能把维护阶段的辅助程序夹具当作已接入的生产实现。运行配置现可选声明独立的
`managerHelper`：固定 `/usr/bin/systemctl` 声明路径、解析路径、字节数和 SHA256。
该描述随配置 artifact 绑定，但不加入 native 沙箱依赖或只读挂载闭包；解析成功不证明
受保护 registry 已授权，也不证明本机执行文件已经核验。旧配置仍可用于检查。

host 在启动 execute bridge 前、manager 在依赖检查和 launcher 启动前均明确失败关闭；
即使配置包含 `managerHelper`，当前也**无条件拒绝 configured 执行**。host 更早的
`inspect_start_registration()` 仍可能发生，此门禁不声称整个启动路径绝不产生进程。
`unit_identity` 和 `stop_original` 不再默认启动未计量的 `systemctl`，内部回调必须
显式提供，查询返回后重核原截止；回调存在本身不构成审核或计费证明。停止操作超限
时不报告成功，已经发出的信号仍可能送达。维护探针沿用其既有受限回调；既有协议
夹具显式 mock 准入门禁，不代表生产门禁通过。

Windows Python 3.12.6 定向 **262 项：166 PASS/96 SKIP**，日志
`task20-systemctl-guard-windows-suite-r3-20261108.log` SHA256
`0f41f3c6d6ffb44cda1c28fa302ed8420646c51274acba0632fb4e024c4740f5`；
Ubuntu-24.04 WSL uid 1000、Python 3.12.3 适用定向 **216 项：215 PASS/1 SKIP**，
日志 `task20-systemctl-guard-wsl-suite-r3-20261108.log` SHA256
`caf3361714ea753c190efabd3f2a8324992e48c32238672311b6859b15dd1ac8`。
WSL 首次较宽选择因测试 mock 增加静态嵌套层导致 Python 3.12.3 编译失败；
失败原件 SHA256 `5176a233bc4f9134c737a94e6b000c8986d5033732637c09b5c1e19835603512`，
合并 fixture patch 后重跑。原件位于本会话 `files`。

测试时 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树另有既存改动；
以下仅绑定本增量相关文件的当时字节，新增和既存未跟踪文件不视为已提交：

| 文件 | SHA256 |
|---|---|
| `tools/cfd/task20_configuration.py` | `dfeb6623cf92839d10627e62dfdffc2342c60ce8a545d9edeb76aeb4bc8a02a7` |
| `tools/cfd/task20_context.py` | `91d47e350186ba1a338f39023a18581a0e9645dab651115f70568105d28d7936` |
| `tools/cfd/task20_execution.py` | `73179bffacbfdafee77e6774412fb068d041efdbca8793401b10bcf4ca5622f6` |
| `tools/cfd/task20_manager.py` | `86d2f60785f53c441f03ca84f3c16a7d9ea9153143911c0202935ea367a72b99` |
| `tools/cfd/tests/test_task20_manager_helpers.py` | `243a19e743992cc85c55e48cfb8ffe190d6df1442641cc784901c2caea821056` |
| `tools/cfd/tests/test_task20_launcher_tail.py` | `dd3673f315610b95fe2d5e7a9807e555d95663dea30de3daa7a527d94ff79766` |
| `tools/cfd/tests/test_task20_corrections.py` | `12b57b52be073bf8495ed0e8c1736d95022f33a06cdfcc5fbf2caf36abb1a680` |
| `tools/cfd/tests/test_task20_unowned_startup.py` | `37c2b71356a73727bed3de673df9eebd24c3ca21de6caea4fe52114973ccea67` |
| `tools/three_qa_cfd.py` | `2530de983de1ca06356a70f0be8975ea1ca6e3412b8f33242cef88b4fc7ef80f` |
| `tests/test_three_qa_cfd.py` | `ff3b72d0a5ea76822fc0589de3452686894da739da821cb4b62492859909cb03` |

下一步须先设计 host/manager 双向控制和原 grant 持久计费，再将审核来源绑定的
helper 接入所有检查、交接、封存和停止调用；输出边界、直接子进程 `wait4`、
首次取消与清理截止、短命绑定失败和无法证明回收均需明确处理。取消后 host 若不再
读取事件，不能假设新的 ACK 一定可达。不要以本机自算哈希冒充生产授权，也不能
仅删除此门禁。当前没有重跑完整 central grant、生产 root transport、受保护 registry、
挂载、真实 CFD、Qt/CTest、部署或科学验证；历史 root 许可已消费。完整 native 覆盖
的两个标志仍为 false，Task20/25/26 和最终跨家族复核仍 OPEN，**未经独立复核**。
Basic Memory MCP 仍初始化失败；任务进度已经由 CLI 写入本地 main 项目的
`projects/indigit-cat/tasks/2026-11-08-task20-stderr-systemctl-0325.md`，不构成正式复核。

### 2026-11-08 Task20 维护辅助程序流与预记账截止修复

真实非 root 子进程反例显示，stdout 与 stderr 同时就绪时，第一个流的持久化耗尽
原截止，旧代码仍可读取和记账第二个流；另一个反例显示，持久预记账耗尽截止后，
旧 `SharedLogs.append` 仍会开始写目标流。现由辅助程序在每次读取前后、每次追加
前后检查原截止，并由 `SharedLogs.append` 的可选检查在获取锁后、预记账后和目标
写入后复核。预记账完成后超时保留原费用而不启动目标写入；目标写入已开始则可能
已经留下字节，写入及 `fsync` 不由此检查中断，也不会把超时报告为成功。已持久
的 birth 事件和既有费用保留，强制退出/回收不明时仍报告未知，不补造 wait4 回执。

两个修复前反例日志 SHA256 分别为
`ba39454d1f235d8ec33018abfdfb3be6294474bfe6015246e89858edcede2b8c`、
`fcd642232971f84b1fe429c9aa2477015f669d061b3238880120dbf7b5ecdcb0`。
该候选 Windows 定向 **52 项：38 PASS/14 SKIP**，日志 SHA256
`b81abfedde2dea7638fdb280280ca64eb58853561a5ec862c9688a04fd8d9ddc`；
Windows QA 选择器 **25 项 PASS**，日志 SHA256
`e9d6768184b5a4e4eb5b1f8330138e572507211880e9b873508bab162a1ead3c`；
非 root WSL 适用定向 **41 项：40 PASS/1 SKIP**，日志 SHA256
`4aa8d04c5733fc794e67886b6e07ce842c0abd2eed81fd2cb46f79a12c0881db`。
此前 WSL 宽选择误含 11 个需 Windows 路径的维护夹具，47 项中 11 ERROR；
失败原件 SHA256 `d0ff2c18a336c1f5f3f256a545e2df7eadf713c9da9929bcc1f90355c12e583b`，
适用选择排除该模块后重跑。原件位于本会话 `files`。

测试时 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树另有既存改动；
以下仅绑定本增量相关文件的当时字节：

| 文件 | SHA256 |
|---|---|
| `tools/cfd/task20_accounting.py` | `3e8971623f16a504cb93ccc26a704d50b6cf9f03c55389d1b4f32cf905778125` |
| `tools/cfd/task20_initialization.py` | `40d567286e804c50406039aed57529f91cc5ec0360afc0e9865845288e58323e` |
| `tools/cfd/tests/test_task20_helper_wait4.py` | `06e62d36a5c48371450e0119ea87d63f91cacb3ceba6286419c7202648099442` |
| `tools/cfd/tests/test_task20_runtime.py` | `f8f77e857b2f325c21cb5555857d61f379b995e66aa4ec72ef3efbae203f2acc` |
| `tests/test_three_qa_cfd.py` | `9352826807d9dd0e973e5573914f67e65177be178bf61dbee304f19a2f28c462` |

该修复不使维护操作能在 helper 运行期间异步读取取消，也不把维护日志转换为
configured manager 的 host grant；后者启动门禁仍无条件关闭。锁等待、系统调用和
持久写入本身没有可中断或硬实时证明。此前 central QA、root 运行与科学状态不因本次
软件检查更新；Task20/25/26 和最终跨家族复核仍 OPEN，**未经独立复核**。

随后将 `SharedLogs.append` 的通用检查回调收窄为可选的原 `Deadline`，只在锁内
检查单调时钟，避免以后传入会再次访问同一日志锁的回调而死锁；不改变预记账保留
或超时语义。此后续候选 Windows 定向 **55 项：41 PASS/14 SKIP**，日志 SHA256
`49825152ae3fe76c4ec8fcfec3dddb0de69d01b887ccc3bc79e46a24b86cd218`；
Windows QA 选择器 **25 项 PASS**，日志 SHA256
`7d6fbabf6aa5c9a715abe754cc4d1f257c9562c23b5134e568e972d3ccbd2480`；
非 root WSL 定向 **41 项：40 PASS/1 SKIP**，日志 SHA256
`3c88f9114e26a498ca25473b49a6c251db05e44ada779fa3d25c21c7302e6b34`。
该候选 `task20_accounting.py`、`task20_initialization.py`、
`test_task20_runtime.py` 的 SHA256 分别为
`106e972ba6997d6224d69817adacb3605f5242051060c93c8c4d61553e723d51`、
`76d10bb91d38f1353432b40148c1c69640bb9fe4f892f83321098d197d91b390`、
`a1cddf2c018f8cc2af9db40145936d2df297cd252aa1d19c4927b976e5e975be`；
上表其余测试字节未变。该改动不提供异步取消，前述运行和独立性限制不变。

### 2026-11-08 Task20 维护取消与原 unit 失败路径后续候选

维护 session 在活动 helper、初始化、采集、probe 及私有回复等待中轮询原控制帧，
以完整合法取消帧的接收时刻冻结首次截止；多个 `SharedLogs` 实例之间先排队，
待原 helper 展开后再从同一持久 grant 记账，避免在日志锁中重入。输入、阶段和
回复日志均把原 `Deadline` 交给 `SharedLogs.append`：预记账完成时已超限则保留
费用但不启动目标写入；目标写入已开始并跨限时可能留有字节，不能据此发送成功回复。
首个取消后继续使用同一截止，非法帧和已读未处理尾部按实际失败边界保留，不把
日志失败或写入部分成功伪装成完整处理。

probe 只在 HELLO 与实际身份一致后绑定待清理的 unit。启动器先退出不代表原 unit
或其后代已空：绑定后任何未完成清理证明的失败都会尝试在原停止截止内处理该 unit；
停止失败、身份改变或截止耗尽保持 `OwnershipOrRecoveryUnknown`。清理已证明后才
收到取消时不再重复停止；身份未绑定时不盲停同名 unit。停止回调和原 unit 在以下
探针测试中均为模拟，不证明真实 systemd 停止或清理。

失败原件保留在本会话 `files`：维护输入、阶段和回复预记账 4 个反例均失败，
`task20-maintenance-precharge-red-20261108.log` SHA256
`8e4006b17ce93a875b57cb59cd271478c77d47c53749d69cbdf348f33cd49be6`；
启动器先退出而未检查原 unit 的反例 1 FAIL，
`task20-probe-exited-launcher-red-20261108.log`
`19f9bf2ba342ae4df7459b19b025a9c95eec8c7ac6e356afb41476a077befd3f`；
身份和清理反例 3 FAIL/1 ERROR，
`task20-probe-ownership-red-20261108.log`
`6f856ca51b22d1bec9af132997e31182d6531d6b5bebc30d47f20eef18753e22`。
新的安全路径使 Windows 集成首跑 11 项中 1 项失败：旧夹具未模拟原 unit 停止，
因而得到未知归属而非原日志超额；保留
`task20-maintenance-integration-windows-20261108.log`
`3dee035430fcd7f8c8c47efcb79dcb5daf32e28c6afe9f88edae175f4b296a87`。
随后夹具显式模拟受控停止并断言调用，不能将该模拟当作系统验证。

候选 Windows Python 3.12.6 定向 **63 项：58 PASS/5 SKIP**，日志
`task20-maintenance-final-windows-20261108.log`
`9a832949cee12c95f61b2d353f566aba1f9892cb310d9d7d6d3b7f1fae7d07ce`；
QA 选择器 **26 项 PASS**，日志 `task20-qa-selector-final-20261108.log`
`50dd88eb4089ccc7b070731b0a12c6be9566bcc6e9a883166f1496a6c7c61f1a`。
Ubuntu-24.04 WSL2、非 root、Python 3.12.3 适用组合 **86 项：85 PASS/1 SKIP**，
日志 `task20-maintenance-final-wsl-20261108.log`
`a91b3e70dca4b1de0d163dbf4b0866dd119a75f56002211f8bceb0604540f167`；
单独的真实普通管道尾部夹具 **12 项 PASS**，日志
`task20-maintenance-tail-wsl-20261108.log`
`6a030ab1201cde40fa4fd6e8d72c4af6604f3fee2e1615d814dcd011b04ede3c`。
后者在上述最终组合前执行；本表中其依赖的 probe、maintenance 和尾部夹具字节未变。
两者均无 root、真实 systemd 单元或 CFD；未运行当前完整 central grant。

候选 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树含既有多项变更；
以下为相关文件的实际 SHA256，`??` 表示当时尚未跟踪：

| 文件 | SHA256 |
|---|---|
| `tools\cfd\task20_accounting.py` | `106e972ba6997d6224d69817adacb3605f5242051060c93c8c4d61553e723d51` |
| `tools\cfd\task20_maintenance.py` | `ec1094e4e3c4132b302926a9142f6369a3f1914fe05309b9140ba6da0097fa42` |
| `tools\cfd\task20_initialization.py` | `1418a17e4564b0ad6906064fd1712e774e5f7b4decce9dd1bcd02b272dd66d42` |
| `tools\cfd\task20_probe.py` | `b28041b68c7fc2e42e61039621a1db5b77e201e5980efda4b999e1698f2d41d8` |
| `tools\cfd\task20_collection.py` | `3466e462636f6f678396b2453b1e80e8af59ecfdfc0e9b27cf21823994e9960b` |
| `tools\cfd\task20_protocol.py` | `ec8048e65419c6db439904c0972d54539b68b0fcf7690fc88f899361ef3d760c` |
| `tools\cfd\task20_io.py` | `6f6cf649adda16a4a0a04295c343c38acb96407f50e5cb0dbee5c37c43a81b99` |
| `tools\cfd\task20_execution.py` | `73179bffacbfdafee77e6774412fb068d041efdbca8793401b10bcf4ca5622f6` |
| `tools\cfd\task20_manager.py` | `86d2f60785f53c441f03ca84f3c16a7d9ea9153143911c0202935ea367a72b99` |
| `tools\cfd\task20_wait4.py` | `dcf02a72ab6f424a8a70dc221dd3b6aff048dbe523a415bf70c8103db52ebde6` |
| `tools\cfd\tests\test_task20_maintenance.py` | `b9a05e5300918bc8def456afe46af0e2dfda6ac68e7215400d36d7249a2a1759` |
| `tools\cfd\tests\test_task20_maintenance_cancel.py` ?? | `4d2a63bf8fe002e0689373405696569024308dcbfb9a02472259cbe2ebee22f6` |
| `tools\cfd\tests\test_task20_maintenance_live_cancel.py` ?? | `aec589f043564022d3fc45b4a03614f864c4746c33cadbebf02631a971346873` |
| `tools\cfd\tests\test_task20_probe_live_cancel.py` ?? | `b4719ed7a10e62163890aaa16ff72b14f01964f5af77ce4aacb3584a5bc40a69` |
| `tools\cfd\tests\test_task20_helper_wait4.py` ?? | `34f9afcb754f5c190f61828acdaa73cbaf34e4ca6154ba4146c1453734098370` |
| `tools\cfd\tests\test_task20_maintenance_tail.py` | `b2adb9b02dbcf01c9a6b330a9360eddd089a011e404f7209032333792c407993` |
| `tools\cfd\tests\test_task20_private_deadline.py` ?? | `b17a2df727eeef78a468dce33a4e08f53c68048280afb1f726874d54cb1b5f08` |
| `tools\three_qa_cfd.py` | `d52db388af1c90a28cf103db6c6d16c872f0ec93792ed8787723695663645430` |
| `tests\test_three_qa_cfd.py` | `cc82767a81eaeeaa1f6aa92c469443287456975e5b2c5d8d0b73bb3d18f81d49` |

约 50 ms 的轮询不是硬实时保证；锁等待、系统调用、身份/依赖检查、写入和
`fsync` 不保证可被异步取消。被迫退出不证明全部 unit 或后代退出，也不能补造
最终 wait4 回执。configured manager 的 host grant、受审核客户端、所有调用点、
完整 actor/写者覆盖和双向取消尚未闭合；`nativePayloadMonotone` 与
`allNativeTransportAndUnitActors` 仍为 false，配置启动门禁不变。历史 root 许可已
消费；生产 root、受保护 registry、挂载、真实 CFD、部署及科学验证均未运行。
Task20/25/26 和最终跨家族复核仍 OPEN，本候选**未经独立复核**。Basic Memory MCP
初始化传输失败，本节是工程进度而不是正式复核。

### 2026-11-08 Task20 host 账本及外部写入截止后续候选

host 将原 `Deadline` 传入日志预记账和 `LogicalWriter`，取得 writer 锁后及首个
journal reservation 写入前再次检查。持久预记账跨截止不退款；目标写入或 journal
事务已经开始时，截止不能中断其系统调用，目标可能留下字节，但调用不得报告成功。
若首个 reservation 写入前已设置活体 writer 的 pending/poisoned 状态，随后检查
发现截止，则该活体 writer 保持 poisoned；不能据此声称已经产生了新的持久 reservation。
host 私有帧、取消和事件确认也沿用原截止；合法取消按处理完成的 AF_PIPE 读取结果
时的本地观察时刻冻结首次截止，不声称得到内核精确到达时间。

`persist_seal_origin` 将传入的 identity query 用于其持久化前第二次身份检查；
这只是接线点，不是审核或计量证明。`seal-origin.json`、`native-payload-exit.json`
及 `manager.stderr` 在目录打开后、最终写入后、各次 `fsync` 后和描述符关闭后
检查原截止：不在已知超时后启动下一次文件创建或 `fsync`，已写入字节保留。
写入、`fsync`、关闭和锁等待本身仍不可抢占，文件存在也不保证已持久化。

反例原件位于本会话 `files`：

| 反例日志 | 结果及 SHA256 |
|---|---|
| `task20-writer-lock-red.log` | 3 个锁等待子场景失败；`1043b1eb8c083be45a05731323e848d5ea382a8b7524c6c3ecac26012e3d4c2c` |
| `task20-origin-fsync-red.log` | 2 个原件 `fsync` 子场景失败；`876296fea9325db49493d8c82ca2f200e5455608f706546de327f95aba6aee7e` |
| `task20-external-io-deadline-red.log` | 三种文件各有目录打开、写入、关闭跨截止反例，共 9 个子场景失败；`c6febc3b446c1694f424a225a0f32742f83a5e522ab18fcdc47d2276e32dcb65` |

相同源码候选的 Windows Python 3.12.6 定向 **291 项：237 PASS/54 SKIP**，
`task20-external-io-final-windows.log`
`a6dc10c52dedb9a69f5b66c102e10a3af32067903849c7e9a17cda385e680404`；
Windows QA 选择器 **29 项 PASS**，`task20-external-io-final-qa.log`
`17166e29976e86fdf65663e697ad18a3c1c777e6a7c81932107a658af571b5c4`；
非 root Ubuntu-24.04 WSL Python 3.12.3 适用定向 **113 项：112 PASS/1 SKIP**，
`task20-external-io-final-wsl.log`
`078dd078b8bff513b0a1aca8f4a4b58e65e11dfb9307ed21be58ad37330b8272`。
外部文件测试在临时目录模拟 root 身份，未执行实际 root 受保护路径。

测试时 HEAD 为 `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`，工作树含既有多项
修改；以下仅绑定本增量相关文件的测试时字节，`??` 表示当时未跟踪：

| 文件 | SHA256 |
|---|---|
| `tools\cfd\job.py` | `b437510639da760ff4ed3df0ad7496cbf8e84b43119fbe622315829d2dcd6b35` |
| `tools\cfd\task20_accounting.py` | `9a62eecb81f3611bace18b17ca6fa5e8364d71dde491b4ebacda1a48d2daaba4` |
| `tools\cfd\task20_manager.py` | `2024705bfc223eb1db56dbd82cb14e8be925846412ef06ab7dd991a43a123d85` |
| `tools\cfd\task20_channel.py` | `68569a1bc71deec97d7dd0f12a3c067ad3b76eb9574a04fbf79d6bebd34c99fd` |
| `tools\cfd\task20_cancel.py` | `0735c413bb0d5fcab8171f4696e94bf1eeba26034e7687037d48558935c6f8a5` |
| `tools\cfd\task20_context.py` | `cfb7b3bfa0da4684cab33bb3f28900050e24807238439240f99b7cef906162b9` |
| `tools\cfd\task20_dispatch.py` | `52924d01c55c1c9ec437fd808595bd92690a77a7d54213d27cd822bff83cf639` |
| `tools\cfd\tests\test_task20_runtime.py` | `b4264f64616a03cee711ae2e7446216a1295b17826dc3833712a364cb9e0e2ca` |
| `tools\cfd\tests\test_task20_seal_origin.py` ?? | `375d8a0be85eb6bc022d68206ceeebcc92138b223c393b5925cafe76bdb3f0a5` |
| `tools\cfd\tests\test_task20_manager_helpers.py` ?? | `e04fefaa638b24e645953811a8ecf9f0d42045739cd71a8b586c7ca2ca1b1f96` |
| `tools\cfd\tests\test_task20_host_write_cancel.py` ?? | `78bd43a448cb4482fbb98eafae50e70670be53f158fa79d9b50ce18d6f1e0a3f` |
| `tools\cfd\tests\test_task20_host_precharge_deadline.py` ?? | `edb6cdc9e6502a582c8fa13d1c9a574996c366b18a74361c3bacbdd40cf1fd99` |
| `tools\cfd\tests\test_task20_host_cancel_deadline.py` ?? | `ebcbe8e35181fa263ce3b6cbe8d6de64a5e9a2a5eda35e44be9cfbb19c384028` |
| `tools\cfd\tests\test_task20_transport_tail.py` | `8a329758e44f5e3c9adfbcc65fb35fa82c3bd98d5d731b8d745686dace0186f4` |
| `tools\three_qa_cfd.py` | `93dc0ea0a876cebaf60e9ef3f8822fc28b727ac617cb6c17d81d8359ef7c39cb` |
| `tests\test_three_qa_cfd.py` | `d6344e0ff5301f0d91cbf736f6b106be0b121a9e667d12b0bc12fadb32a49395` |

`OwnedExchange._read` 尚无动态缩短的取消截止；configured manager 仍未接通同一
host grant、受审核 helper、所有检查/停止调用、双向取消及清理。启动门禁不变，
`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors` 仍为 false。本轮未运行
生产 root transport、受保护 registry、挂载、真实 CFD、部署或科学验证；历史 root
许可已消费。Task20/25/26 和统一跨家族复核仍 OPEN，本候选**未经独立复核**。
Basic Memory MCP 初始化传输失败，本节是工程进度而不是正式复核。

### 2026-11-08 Task20 私有读取动态取消截止后续候选

上一节中的 `OwnedExchange._read` 动态截止缺口属于较早候选。当前 host 为所有
原有私有 exchange 共享一个可收紧、不可延长的读取截止；`RunContext.cancel`
在首次合法取消后立即收紧该对象。reader 在阻塞读前后、EOF、队列投递和日志
预记账/实际 writer 锁边界复核它；`receive` 与 `finish` 也沿用该截止，等待子进程
及线程时持续检查。截止对象只保护时间值，不在日志锁中执行任意控制回调；取时间
在该对象锁之后再次读取单调时钟，避免等待锁期间使用旧时间。

队列投递或写入已经开始时仍可能留下已投递/已写字节；若投递后发现超时，
`receive` 不得把排队帧当作成功返回。非抢占 I/O、锁或线程调度仍可能跨限，
本增量不保证硬实时，也不能证明原 unit/后代已停止或补造最终资源回执。
host 取消后仍立即离开通常事件循环；面向 configured manager 的取消期间辅助
程序记账与清理协议仍未接通，不能只凭此动态截止解除启动门禁。

反例原件位于本会话 `files`：`task20-live-read-deadline-red.log` 为 3 FAIL，
SHA256 `2856a02886ee1deb01ab0262d3839dcd7377718c2f8758092b08baa55a16176c`；
`task20-live-deadline-lock-red.log` 为 1 FAIL，
`1eafefaae458a0b35cb6dcc512bc463ef5054ced59ebfc6e55c915fca97eecbe`；
`task20-live-read-tail-red.log` 为 2 FAIL，
`58205f9ae8aa4ee97a8b9914a5cf14b891ff49e5ed0216fff016c56922cc7f21`。
集成首轮有一个旧的 `__new__` 夹具缺少新截止对象，1 ERROR；其原件
`task20-live-read-try1-windows.log`
`6cfda0b10fe900c3ee433ca1d912ad197241046859d78676bcb24ecd9b2a1d95`；
夹具已显式构造该对象，未用静默默认值掩盖。

最终候选 Windows Python 3.12.6 定向 **368 项：314 PASS/54 SKIP**，
`task20-live-read-final-windows.log`
`c4263ce0502cd6801d15d1615285b0490e43577f725d729719828d1d09273f98`；
Windows QA 选择器 **30 项 PASS**，`task20-live-read-final-qa.log`
`fb00634e585ff6b03fd4013e1992cacd8b39117728b8d057e119ab6439fc4739`；
非 root Ubuntu-24.04 WSL Python 3.12.3 适用定向 **139 项：137 PASS/2 SKIP**，
`task20-live-read-final-wsl.log`
`37f9686ad0ecdf8dad505e78d0defeb8ff90d2b76544cc55c6deae2a063d18ff`。
真实普通 Windows 子进程私有管道的跨截止场景另重复 **10 次 PASS**，
`task20-live-read-pipe-final-repeat.log`
`2a3d9246d9767a0b19f2561f4f9d4bb51f8d3bd2f8a27bfefd9f98fd1153eae0`；
不等同于生产 root transport 或实际 unit 清理。

同一 HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1` 上工作树仍含既有多项修改；
以下为本后续候选相关文件的测试时 SHA256，`??` 表示当时未跟踪：

| 文件 | SHA256 |
|---|---|
| `tools\cfd\job.py` | `9f638fc1085bd68dea1704815733331445ce054c86732df110427fc735e29d7e` |
| `tools\cfd\task20_accounting.py` | `dda8c861d883793254df83f2f48fdf23bd4f04d5ed4a1df9530fb173c9dc95f1` |
| `tools\cfd\task20_protocol.py` | `374415f53b71db00e7c6053115c9cada1a4a0069c2996dbc6495f23ba493b3dd` |
| `tools\cfd\task20_channel.py` | `cb4e2ab0728f363fba474d81beeee4869f06f9bc29b4bf30d4129025121fbfdd` |
| `tools\cfd\task20_context.py` | `32a1e81328ecd9d40d98936fc7018065bd9ed9eda93742941a0be8c122f4ae50` |
| `tools\cfd\task20_manager.py` | `2024705bfc223eb1db56dbd82cb14e8be925846412ef06ab7dd991a43a123d85` |
| `tools\cfd\tests\test_task20_live_read_deadline.py` ?? | `6bce9ac133279df591c64632efb739df4f13d1154a4954bf32b7f262ba23dbda` |
| `tools\cfd\tests\test_task20_host_write_cancel.py` ?? | `2cda534cc5e635e7a057ef5954923cf331e7eba09a7229b9414bd282c39d018b` |
| `tools\cfd\tests\test_task20_host_cancel_deadline.py` ?? | `fc51e38d7804fe413920a4e7f9058a41f760a3ea5415d7b7beb414156152feaa` |
| `tools\cfd\tests\test_task20_host_frame_deadline.py` ?? | `6f4e3e8874e8697537ca5041804c8553950c7e81abb0d10b6b866aedcd49633e` |
| `tools\cfd\tests\test_task20_finish_cancel.py` ?? | `9e1eb124fc7b73d5ec67e3149046c8f8b624c2bc177b54f033fdc9b157d2328b` |
| `tools\three_qa_cfd.py` | `583bd02d61063ddac343b95026b9ced0aceb519554856a492ac7c98cc9dfa121` |
| `tests\test_three_qa_cfd.py` | `80345c01bd27dac78bed8f90ef1f542467a881f8549344dc250f3527fd77cde2` |

配置执行仍无条件拒绝，`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors`
保持 false。完整 actor/写者覆盖、生产 root、Task20/25/26、部署、科学和最终
跨家族复核仍 OPEN；本候选**未经独立复核**。

### 2026-11-08 Task20 native journal 原段与宿主副本记账候选

`native.events.jsonl` 与阶段 stdout/stderr 共用原 native grant 和单调预扣序号；
每次最多 65536 字节，宿主持久预扣并确认相同 owner、序号、长度和哈希后，
native 才写对应原段并同步。预扣控制帧直接发送，不递归写入该 journal；
业务事件仅在原段同步成功后发送。同步或其他已捕获的记账/写入错误后，保留
原错误并禁止后续阶段记录续写，已预扣字节不退款，已开始的系统调用仍可能
留下字节。无 session 的路径仅用于现有模拟夹具，不是 configured 执行许可。

journal 和阶段日志均按原单文件限额分段，原段不以重命名或删除替代身份；
导出先完成其他文件及可能产生的 `required_output_captured` 事件，再封存
journal 分段。guest 依设备、inode、长度和哈希核原段，host 逐块核对留存
副本与预扣内容；后者不是 host 独立读取 guest 原 inode 的证明。已识别的
native 原段消耗 native grant，编码传输和 host 留存副本按现有规则消耗
manager grant；这不证明所有求解器输出或所有写者已被计量。

以本会话 `files` 中的原始日志为准：Windows Python 3.12.6 定向 **291 项，
216 PASS/75 SKIP**，`task20-journal-final-windows.log` SHA256
`5db58e7e80336f24a9d0c29d0bc582706b6829f7c2425a4c5bd76d7069ecca17`；
QA 选择器 **33 PASS**，`task20-journal-final-qa.log`
`41e83396199e32090d2a7f9a116ad6b01e1a22f57f88d2bc3fc0f002903c523`。
此前非 root Ubuntu-24.04 WSL 相关定向 **71 项，70 PASS/1 SKIP**，
`task20-journal-candidate-native-wsl.log`
`49ce8a2a669f5992803df281abf63d9596f06b2a00b9a6573801108e342dc084`；
之后另有 **2 PASS** 的普通 Linux 管道夹具，覆盖 journal 在首个 stage 前
预扣及原有 stderr 交错，`task20-journal-manager-pipe-wsl.log`
`35c83bd928f0fc2b805fbcd45fed59268a32f6c7cf72e4e14e1c1cedd04e0fb7`。
这两份 WSL 日志分别绑定当时的源码和测试夹具，不作为新的一次合并测试。
后续合并重跑在 ext4 journal 等待中受阻，没有形成结果；停止 Windows
命令包装后曾观察到该次 WSL 测试进程处于不可中断等待，状态原件
`task20-journal-wsl-interrupted-process.txt`
`e4cd9aa3e0fbed587a5d54144bdb35fd57bae547f110e60b955ffa60e4f1717a`，
随后原 PID 已不在进程表（`task20-journal-wsl-process-after.txt`
`d5481154d23e451ed209b6fbdaa933e1acfeb3ba553ed946fe31a534ea5995b5`），但没有
完成日志，不能声称该次通过。

第一次扩大的 Windows manager 回归为 170 项、3 ERROR/67 SKIP：新增复制费用
使三个正向路径夹具的 8192 字节 grant 不足；仅这三个非额度夹具改为 16384，
原超额反例未放宽。失败原件 `task20-journal-candidate-manager-windows.log`
`ee22c296c88c0d6d918dc6e0b00660109fe95949dfa63890fb925773e847ea8e`；
修正后 170 项为 103 PASS/67 SKIP。完整 QA discover 的一次外部证据路径运行
有 4 ERROR，原件 `task20-journal-qa-selection.log`；上述 33 PASS 只覆盖选择器，
不冒称该次完整 QA 通过。

测试候选位于 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`；
工作树含既有 tracked 修改及 untracked 文件。测试时 `git status --short`、
tracked diff 及 115 个 CFD/QA Python 文件（包括未跟踪文件）的 SHA256 清单为
`task20-journal-final.status`、`task20-journal-final.diff`、
`task20-journal-final-all-python-sha256.txt`，其文件哈希分别为
`95980a6e1fe68da74022ea60d6c1810c3729991b4b3b264ab88ecccd07f8ce52`、
`d3b1ca24979bfeaa52cafdca45c6e0914abdca1e7f3886e614e6413f22ce4914`、
`bccf71909a0fe648ca43f759d8a135e4faf3291a1dd7fe6a8d8a88ec161611ba`；
这些快照早于本段文档追加，不替代最终全工作树复核。

`control/log-grants.jsonl` 自身、`LogicalWriter` journal/bootstrap、目录/inode、
marker、其余 helper/actor 和取消后原 unit 清理仍未完整计量或证明；
configured manager 仍无条件拒绝，`nativePayloadMonotone` 和
`allNativeTransportAndUnitActors` 仍为 false。未运行新的 root/受保护 registry、
挂载、真实 CFD、部署或科学验证；Task20/25/26 和最终跨家族复核仍 OPEN，
本候选**未经独立复核**。

### 2026-11-08 Task20 native 日志清单拒绝增量

软件反例显示，先前 guest 可导出 `native-logs` 下未登记文件，host 验证器
也会忽略未知流；另一个文件可在首次枚举之后出现，ready-session 的空
snapshot 日志也可被追加而未在 guest 预扣。上述是夹具中的实际行为，
不表示已经运行受保护 manager 或真实 CFD。

当前 guest 对原 stage 分段及两个 snapshot 路径执行确切的目录清单检查，
拒绝未知文件、子目录、非普通文件或多链接；ready-session 的 snapshot
日志必须仍为空。检查在导出前、journal 封存后和所有导出结束后执行；
host 也拒绝 `native-logs/` 下不属于已登记流的导出，不能进入 seal。
阶段异常若导致原日志段未封存，现在保留原字节和原因，明确抛出
`OwnershipOrRecoveryUnknown` 而不导出或发送 `finished`；实际
`runtime_main` 将该诊断映射为退出码 8。这是失败路径的有意收紧，
不是将失败或不完整记录改成成功。

这些是有界时刻的目录观察，不能证明检查之间没有短暂写者或之后不会变化，
也不覆盖 `native-logs` 之外全部求解器写入；原文件系统独占、全部 actor
与单调正增长证明仍缺失，运行门禁继续关闭。

反例原件位于本会话 `files`：`task20-native-log-unknown-red.log`
为 3 FAIL，SHA256
`fa57b4961d3317776c12e5e0470ea07784ae3adc5fdbfe59851b718fe9f9721`；
`task20-native-log-late-red.log` 为 1 FAIL，
`33ed41d11684dfccec8e86d51aacab42e225f3199e72abf53746f09431515aae`；
`task20-native-log-snapshot-red.log` 为 1 FAIL，
`784a8aa9f25f63a5232afa7fd0d476d12b6bf66c41e1ecda203ccb2e08f8c58d`。
首个修订使用 Windows `DirEntry.stat` 的链接数而误拒正常文件，保留 2 ERROR
原件 `task20-native-log-unknown-green.log`
`69d00aa329e7a5cabca6f2acf7ab21b30e1366f7a66e3736f62e29b9d4af95f8`。
后续改为路径 `lstat`；扩大回归又发现旧测试期望未封存日志仍可导出，
两端各 1 ERROR，原件 `task20-native-log-closure-windows.log`
`914198a3a5f55bf9265b48abaeee5920e032844d5b0828ddb16f4cc2526c9581`、
`task20-native-log-closure-wsl.log`
`bf5c89cb54527c98bdaa203b1912039549ff6e83adad4e0f7f231930465571dd`。
测试现明确断言原失败原因、保留字节、不导出和不发送完成帧。

最终 Windows Python 3.12.6 定向 **236 项：161 PASS/75 SKIP**，
`task20-native-log-closure-windows-r2.log`
`de5b202a41ec9c5339da385e9dc56b48d0369e0b5d07d5695cd68c004c5aef24`；
非 root Ubuntu-24.04 WSL Python 3.12.3 定向 **88 项：87 PASS/1 SKIP**，
`task20-native-log-closure-wsl-r2.log`
`111a3637e81073db86593fca48fa166a1877ff85750cc4139a6c2b63b5db4ebc`；
Windows QA 选择器 **33 PASS**，`task20-native-log-closure-qa-final.log`
`123a53d1c955c4a2e9dcb9e45c5cf5955ecd5b18de5a9dfe3c2bc11d9ed9c267`。
WSL 本次临时目录为 `/dev/shm`，留存夹具在会话目录映射路径；这不是 ext4
持久性、root 或生产资源证明。初次受阻进程后来退出，但其被中断的合并
重跑依然无结果，不以此 88 项覆盖该历史结果。

测试候选同 HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`、原脏 worktree；
`task20-native-log-closure.status`、`task20-native-log-closure.diff`、
`task20-native-log-closure-source-sha256.txt` 为测试时 status、tracked diff
和 CFD/QA Python 源码（包括未跟踪文件）清单，其 SHA256 分别为
`95980a6e1fe68da74022ea60d6c1810c3729991b4b3b264ab88ecccd07f8ce52`、
`a610973f5b1d02f05ebda5fea45f618781c122d47e443be8ed41004549cb5cb7`、
`d75745e3ce751a149435b55a347db310622d78b3b6c95bc4779049b0b0c8c14b`；
快照早于本节追加。configured manager、完整 grant/清理、Task20/25/26、
生产 root、科学和统一跨家族复核仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 同一 writer 的共享日志账本

多个 `SharedLogs` 视图原可对同一个 `LogicalWriter` 重复分配额度，或以
过期计数串行及并发扣费；并发反例中两个 2000 字节写入均消耗同一
3072 字节 native grant。现由该 writer 的共享锁串行化分配、预扣和目标写入，
各视图共用状态；持久提交后内存更新前发生异常时，下次操作依照原账本
重放，不退款或重新授额。错误限额的重开不能污染后续正确重开。

安全决策使用 `snapshot()`：锁内按原设备、inode、长度和 SHA256 核账本，
逐行流式重放并按调用方截止检查，拒绝不完整或过长行；普通 properties
只返回上次同步计数的副本。初始化和 probe 在可能等待的快照后重查取消，
初始化 reservation 沿用原截止。快照只证明读取时点的原件；共享锁只覆盖
同一 writer 对象，不证明独立 writer、跨进程或不受信写者的排他性。锁与
单次 I/O、`fsync` 不可抢占，不能据此宣称硬实时或调用后原件持续不变。

保留本会话 `files` 中的反例：三个多视图反例
`task20-shared-log-view-red.log` SHA256
`156b00f1b78717e62cc2ff98ad609f0daa9bf95e809ead68ab8896759af0f520`；
同字节换 inode、大账本及不完整行反例
`task20-shared-log-view-stream-red.log`
`56d5a62b1095cc5f390edc809717220a02a5c4784344628986c835f51ae5debc`。
错误限额恢复、截止和快照后取消等反例亦保留在同目录。曾错误地在 WSL
运行要求 Windows 绝对路径的 `MaintenanceTests`，11 项 fixture 失败，
`task20-shared-log-view-maintenance-wsl.log`
`8fac6045cb64793194053aba47b9ec53493b0e3781769456c4907e7b63c92d37`；
未为此放宽生产路径合同。QA 使用工作树外证据根的失败也保留，最终 QA
改用本工作树 `.omo` 内独占证据根。

当前候选 Windows Python 3.12.6 定向 **275 项：209 PASS/66 SKIP**，
覆盖 accounting、maintenance、transport、helper、native ACK/export 和取消，
`task20-shared-log-view-final-win.log` SHA256
`4a36a87418bad6a43c4babac75bff860802993810c6216ac4feb9fae4aa1d568`；
非 root Ubuntu-24.04 WSL Python 3.12.3 兼容集合 **198 项：196 PASS/2 SKIP**，
`task20-shared-log-view-final-wsl.log`
`03a165598dba76002c6e05eb8791dec2df67b901723abd550b548527a032a3c3`；
完整 `test_three_qa_cfd.py` **38 PASS**，
`task20-shared-log-view-final-qa.log`
`885a452054bb910009492b2ac2c79c48e81c30d5edf5ce72db2d38aa555b3d95`。
WSL 临时目录为 `/dev/shm`，不是 ext4 持久性证明；未运行生产 root 或 CFD。

候选仍在 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`；
工作树含既有 tracked 修改及 untracked 文件。测试前记录的
`task20-shared-log-view-final.status`、`task20-shared-log-view-final.diff`、
`task20-shared-log-view-final-source-sha256.txt` 分别绑定状态、tracked diff
和 CFD/QA Python 源码（包括未跟踪文件），SHA256 依次为
`a043eba6f739ba7311645fe481029b5d2a5f4757b64530d905401e88156fc5cb`、
`15b81177b9330ca515404a2f4a9be1fba4389a3922029e30c33dc538c9195db7`、
`4707d407a624451072a93581f9ebee1d347d787dd9dde8d215768810e32f61e5`；
快照早于本节和入口摘要的文档追加。账本自身开销、bootstrap、marker、
目录/inode、所有 helper/actor 以及取消后原 unit 清理仍未完整计量或证明；
configured 门禁、Task20/25/26、生产 root、科学和统一跨家族复核仍 OPEN，
本候选**未经独立复核**。

### 2026-11-08 Task20 账本恢复、原件检查和 claim 保留的截止接线

`SharedLogs` 构造、分配、预扣和提交后重放现在沿用调用方的原截止；初始化、
维护、probe、收集和 receipt 的相关写入也传递该截止。`RunContext` 在日志视图
构造失败时关闭已固定的目录句柄。S3 线程登记测试改为隔离的日志视图夹具，
同时断言构造使用原动态截止；它不把假的 writer 当成真实账本。

重开 `LogicalWriter` 时，journal 逐行读取、解析和原件分块校验受同一截止
约束，包括空文件、服务控制文件、publication 重放与目录枚举。已提交文件
须匹配 journal 记录的设备/inode、长度和哈希；publication 原始字节须先核验，
再解释其事件。原件检查在锁外轮询控制回调，分块之间核对同一文件的 journal
版本和身份；等待 writer 锁、打开、EOF 和关闭后亦检查截止。不同文件的正常
写入仍可在块间进行，同一原件版本变化则拒绝。单次系统调用、句柄关闭和线程
调度不能抢占；此范围不证明跨独立 writer 或跨进程排他性，也不是硬实时保证。

有界 claim 保留现把原截止传到 intent、原件检查和最终 receipt；关句柄已过期
时不再开始移动。移动已发生后若期限、身份或收据未能确认，则保留实际原件与
费用并报告 `OwnershipOrRecoveryUnknown`，不回滚或报告成功。

反例保留于本会话 `files`：共享日志重放截止原反例
`task20-replay-deadline-red.log` SHA256
`aa4ce8e5099f522141f6fc4cbd2a164b2bb0ac851d9729b18f5b95a523060dfc`；
重开逐行/逐块/目录及同字节换 inode 的七项反例
`task20-reopen-deadline-red-corrected.log`
`6dd6ca6d9df6bcd7fd968049b327c47a03b5870ce6548757d522b2f6b1b2d282`；
未先核 publication 就解析的反例 `task20-reopen-publication-red.log`
`ed039ca460dcac7e8e42e963b6d5c5a4b4b00c5bc16e11166b80df8b23dfc9f6`；
原件检查六项反例 `task20-inspect-deadline-red.log`
`c0362232114ca063332eca7cf75342a09280996e7aa421245cf87bf4afed525c`；
claim 保留三项反例 `task20-claim-release-deadline-red.log`
`5a506c26aaec414cf233d34f29f4f538227b31e41e009467090106be170e123d`。

最终候选 Windows Python 3.12.6 定向 **377 项：320 PASS/57 SKIP**，包括
恢复、claim、账本、维护、辅助程序与取消；日志
`task20-recovery-claim-final-windows.log` SHA256
`49d729d40d618d0876dbd52d3416042dcca27761f063f4022072c0acc0b978d2`。
非 root Ubuntu-24.04 WSL（uid 1000、Python 3.12.3）兼容集合
**151 项：149 PASS/2 SKIP**，日志 `task20-recovery-claim-final-wsl.log`
`aa1bf14781cdf135e71f05dee083a1d1617d4f9792731338e4e39cf6890a9b09`。
完整 `test_three_qa_cfd.py` **40 PASS**，
`task20-recovery-claim-final-qa.log`
`fbc0eb81727566bfa4fbf7023657b65ef073590ab5bdccb0a59856e2f95eda17`。
实际文件以同目录日志和下述哈希清单为准。

保留两次误选：WSL 直接运行整个 Windows writer-security 集合时，有一项调用
按既有设计未在 Linux 选择的目录 no-replace 发布而失败，日志
`task20-reopen-deadline-wsl-initial.log`
`0daa2bba56f4db59a0ef9979471c33e7df8d5d4b0686e200e8c49046c6143ec3`；
以包模块名运行非包目录 `tests` 的 QA 命令出现导入错误，日志
`task20-inspect-reopen-qa-win-initial.log`
`dcb0d2389eb09ae481b9c1c36bfedff6620d6c0b7470bede9c04fa4eb522ffff`，
随后使用 unittest discovery。未改变 Linux 发布合同来掩盖误选。

测试候选位于 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`；
既有 tracked 修改与 untracked 文件均保留。测试后、追加本节前的状态、
tracked diff 与 CFD/QA Python 源码哈希清单分别为
`task20-recovery-claim-final.status`、`.diff`、`-source-sha256.txt`，SHA256 依次为
`ee3352ac482953b11b22b0b750e293353f621c7cdf2facf35eb1920a2cbb65f2`、
`6dc7c20da8f035f0b5387ed19edd2713b232a91ccc5467d2a92ab6b7c18d9a56`、
`d67ad4f68b52094a63af273014a2c8c428beab5c7e169c38aa773b3284ff2db4`。
受影响 tracked 文件的 whitespace 检查按已入索引的 CRLF 文件使用
`core.whitespace=cr-at-eol`；新测试无尾部空白。

WSL 临时目录为 `/dev/shm`，不是 ext4 持久性证明；未运行新的生产 root、
systemd unit、受保护 registry、挂载、真实 CFD 或部署。账本自身开销、
bootstrap、marker、目录/inode、所有 helper/actor 以及取消后的原 unit 清理
仍未闭合；configured 门禁、Task20/25/26、科学和统一跨家族复核保持 OPEN，
本候选**未经独立复核**。

### 2026-11-08 Task20 原 wait4 截止与取消清理缺口

`DirectChildWait4.wait()` 及直接 `poll()` 在调用 `wait4` 前后核对原截止；
调用方的较短 wait timeout 亦不可被迟到的结果覆盖。等待持动态截止时最多以
50 ms 间隔重查；manager 的 wait4 和停止路径共享同一可缩短截止。若实际
wait4 已回收子进程但检查时已超时，保留其 receipt，不报告及时成功；
零 timeout 允许一次受原截止约束的非阻塞查询。pidfd 只固定直接子进程，
可执行文件和 cgroup 仅在绑定时采样，CPU 含已等待后代，不证明全部后代
或消除与 aggregate CPU 的重叠。单次系统调用和线程调度不可抢占，轮询
间隔不是硬实时保证。

保留反例：原 wait 反例 `task20-wait4-deadline-red.log` 为 7 项中 6 项失败，
SHA256 `1c3392ae75420ab153fbfde808c8dae0fdaed798f11bfcc7b50f19a9a2058a88`；
直接 poll 的四个新反例 `task20-poll-deadline-red.log` 为 10 项中 4 项失败，
`4e664b4bb0d658b1cdea188ce412d699d20752c2337a3dea8ba3aecfceee79dc`。

当前 Windows Python 3.12.6 定向 **135 项：107 PASS/28 SKIP**，
`task20-poll-deadline-windows.log`
`1bf0f306abe537b646e15dc82996a08a15537d6a371f6c044138b9ff166d9e4e`；
非 root Ubuntu-24.04 WSL（uid 1000、Python 3.12.3）相同选择
**135 项：134 PASS/1 SKIP**，包括真实普通直接子进程 wait4，
`task20-poll-deadline-wsl.log`
`1287d88f261409abf53f23d6abea6394d27a969a9468b0a4a1f7ee35ee0f2122`。
完整 CFD QA 选择器 **41 PASS**，`task20-poll-qa-final.log`
`1b20799fd621dc629e23ea6b1fa507c0a5e081b5ef905b5a0cce91620feeee0c`；
Windows retained-handle transport **16 PASS**，`task20-poll-transport-windows.log`
`81b0371242ce88af3e2adca6cf5140be872e19dac6101825c55ec4ff87a26706`。
WSL 临时目录是 `/dev/shm`，留存夹具在会话目录映射路径。

完整非 root WSL launcher 测试 **71 个测试方法，6 个失败条目涉及 5 个方法**，
`task20-poll-launcher-wsl.log`
`8c99b9089e40bbf75b55ceaad646082ca21071d935206d2630e4ee22eb85102e`。
三个条目是 stderr 预扣确认前、确认后或写入期间取消，两个是 native/host
分片期间取消，一个是取消帧写入阻塞。现均返回
`OwnershipOrRecoveryUnknown`，未确认原 unit 停止；不能将此当作取消清理
成功，也不能仅修改原测试期望。新加的三个兜底测试检查这六种情况在没有
停止尝试时明确报告未知、不发送完成帧；它们允许未来按原截止尝试停止，
并不证明停止或完整清理，`task20-poll-unknown-wsl.log`
`0da95622a5afa29cc38879a12b1dc58cd72ce1e9b190ac57490699b789b9ce80`。

为区分来源，使用运行时猴子补丁恢复本轮之前的 wait4 行为，原 launcher
基线 68 个方法出现相同的六个取消失败及另外三个失败条目，
`task20-wait4-wsl-baseline-all.log`
`ccf9c8ebb230140731671b8b6e00595d4539ad45144de6551062cebcfe64e962`。
后者来自三个帧边界夹具未完成现有 stderr 两阶段确认；补齐夹具后单独
3 PASS，`task20-wait4-wsl-stderr-ack.log`
`0e0e98673d3c5612474c06ce0d33e7cc9935d4b48c35ec6e7fb0d100d87a1a83`。
这不是原 unit 清理实现；原有六个失败条目仍保留。一次 Windows 合并
命令误用非包 `tests.test_three_qa_cfd` 导致 1 import ERROR，原件
`task20-wait4-windows-current.log`
`b074137a9ffd29a378f6727108f03f1dfa5bd83b11f3157d5e221c0fe1a5f50e`；
上述最终 QA 使用 discovery，未覆盖该失败。

测试候选位于 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`；
既有 tracked 修改与 untracked 文件保留。测试后、追加本节前，完整状态、
相对 HEAD 的 tracked diff 和包括未跟踪文件的 119 个 CFD/QA Python 源码
哈希清单依次为 `task20-poll-deadline-final.status`、`.diff`、
`-source-sha256.txt`，SHA256 分别为
`674ddced2bb4f67951cc55bc6cec20cfd3b3fcf0193c61e5e30f1e46afe2d6d1`、
`5d29de968e174198da767c2be0a09d1b87eb34b1ded54d0404623efaae2555ce`、
`98f66c92e7b3ed6069b4fc332d5ae44e31378bba28ab52293abff9003a152e7b`。
QA 选择器断言在其他代码测试后补充并单独重跑；源码清单包括此补充。

本轮未运行生产 root、systemd unit、受保护 registry、挂载、真实 CFD、
部署或科学验证。账本自身开销、bootstrap、marker、目录/inode、所有
helper/actor 和取消后原 unit/后代清理仍未闭合；
`nativePayloadMonotone` / `allNativeTransportAndUnitActors` 仍为 false，
configured 门禁、Task20/25/26 与统一跨家族复核保持 OPEN，**未经独立复核**。

### 2026-11-08 Task20 unit 身份、清理观察与取消投递截止

`systemctl show` 的属性解析拒绝无效 UTF-8、缺失、重复、未知或畸形字段；
unit 身份要求非空 InvocationID、有效 PID、`~` 系统调用 deny-list 和有效的
`/proc` UID/GID，读取末尾复核 PID birth。清理观察只接受原有已计费
query 回调与原截止，核对已登记 owner、unit/cgroup、父组及 supervisor 的
`populated`、递归进程和观察前后目录设备/inode。`stop_original()` 对原组
也检查身份及替换；异常或无效计数不产生清理成功。

`task20_native_seal.py` 尚未接入已计费 query，`linux_job.py cleanup` 直接入口
也没有这种回调，故两条真实路径目前显式阻断；测试替身中的 seal 成功不代表
真实 seal 可执行。只观察到的目录身份比较不排除 ABA、观察后的重新填充、
unit invocation 变化或系统调用间竞争。现有非 root systemd 的某些 readback
是展开的正向允许列表，当前实现只接受明确 deny-list；项目授权生产 unit 的
真实回读尚未验证，可能发生保守拒绝。

活动阶段收到 `cancel_deadline` 即开始停止，不依赖第二个 `cancel` 帧。
向 native 投递取消帧的子截止不超过剩余原取消时限的四分之一或 50 ms，超时
按交付未确认处理并在原截止内尝试已授权停止；投递及停止都不能抢占系统调用。
未确认的 stderr/native/helper 事务仍不允许冒称账本一致或清理成功。

保留反例：`task20-stop-cgroup-red.log`
`b4e3afa822e887fabc625762a3c80de1e68b4c39ccd548e559a7e12bd02d3812`、
`task20-stop-unit-identity-red.log`
`ec364a0d992ce10f52928cf9352c3ef128ec7943122190a54c1c215e4861eaf1`、
`task20-stop-unit-filter-red.log`
`16c962e0c31fe5847357f3dd50c28b02e106c12ad5a2369d3eb5beee82f7ee8c`、
`task20-cleanup-inspection-red-r2.log`
`3e1a2d0c96adeb95ecb8eb00141d1e4bda8bda253939dc64ed8f7f3ce0847fc9`、
`task20-cleanup-owner-red.log`
`6755ad15ed886873205684910acdc4b2a500d2813e44da9607ec71f8c4bb21eb`、
`task20-cancel-deadline-alone-red.log`
`ee2719c37ebd36c13e3276ceac55160db096af3ab0847fca3a8a5fa4ee26bb2d`。
清理观察最初的 `task20-cleanup-inspection-red.log` 含夹具错误，不作为干净反例。

当前 Windows Python 3.12.6 定向 **185 项：172 PASS/13 SKIP**，
`task20-cancel-reserve-final-win.log`
`3cb636e5fdbab5cefc3856054588e4489cc9f2b2b44f52f1ac32ccd0d1c59764`；
非 root Ubuntu-24.04 WSL（uid 1000、Python 3.12.3，`TMPDIR=/dev/shm`）
相同选择 **185 项：184 PASS/1 SKIP**，
`task20-cancel-reserve-tmpfs-wsl.log`
`6fcf964db6a9d5711af2834b884d0b9285537e86d6bed10270469e81c9de9d00`。
选择器包括 manager helpers、cleanup inspection、corrections、completion、
authority seal、wait4/caller deadline、finish cancel、helper protocol 和
inspector control；这些是单元/模拟检查，不是生产授权或真实 unit 停止。
四个普通 Linux 子进程/管道取消夹具各重复五次为 **20 PASS**，包括 120 ms
取消窗口；停止、身份和特权边界为模拟，
`task20-cancel-reserve-repeat-wsl.log`
`19ba6d2525afb23d424d9513f6f1f1dc12693d6d1202bb5b7813d63dfaf7c407`。
完整 CFD QA 文件 **42 PASS**，`task20-cancel-reserve-final-qa.log`
`d191da19a18d2a5812451d2545249a4a9699482d46cf8a5139944bedcf08a4e4`，
仅验证测试选择器，不是中央实际 grant。

完整非 root WSL launcher 为 **73 个测试方法，5 个失败条目涉及 4 个方法**：
stderr 预扣 ACK 前、ACK 后及写入期间取消，以及 native/host 分片期间取消。
结果为 `OwnershipOrRecoveryUnknown`，原 unit 停止未获确认；不改断言伪称通过。
`task20-cancel-reserve-launcher-wsl.log`
`2b70338fd58b6f84daf4617520a0b2e8b4aa170ba92ce6f6ddbb601912a17e77`。
相同 185 项选择在 WSL 默认 ext4 `/tmp` 上曾 **1 ERROR/1 SKIP**：
`test_late_durable_precharge_keeps_charge_and_cannot_write_spool` 的 0.2 s
窗口内留下未决原账本，重放明确报告 `OwnershipOrRecoveryUnknown`；
`task20-cancel-reserve-final-wsl.log`
`ac221c231adf4b01339e602c8b7a25aa71d5799e524103227ce8b5d6c2a2a65f`。
tmpfs 重跑不替代 ext4 证据，也不证明其原因或持久性；此项需进一步区分
测试前置耗时与原账本恢复。

另保留扩大选择误选：Windows `task20-cleanup-inspection-full-win.log`
`1b1856f26b3a9adace6bbf040e6509498cbf851653ca144a20ff4bf22338b8c1`
引用不存在的测试模块；WSL `task20-cleanup-inspection-full-wsl.log`
`47312e89aa88b9b0f951889ebd7c55d411bdeab9a7e92807e7925c9d943e87a6`
还误选了要求 Windows 路径合同的维护夹具。后续选择不是这些误选的通过证明。

本候选 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`。
本节及任务入口更新后的完整状态、相对 HEAD 的 tracked diff、全部未跟踪原件、
CFD/QA Python 源码哈希和日志哈希登记在会话目录的
`task20-cancel-reserve-candidate.status`、`.diff`、`-untracked.zip`、
`-sources.sha256` 与 `-manifest.json`；历史快照保留。
本轮未运行生产 root、systemd unit、受保护 registry、挂载、真实 CFD、部署、
CTest 或科学验证。账本开销、bootstrap、全部 actor/写者、最终资源和原 unit
清理仍未闭合；configured 门禁、Task20/25/26 和统一跨家族复核保持 OPEN，
**未经独立复核**。

### 2026-11-08 Task20 预扣测试的两个截止边界

此前 ext4 失败的测试用固定 0.2 s 等待，无法保证先完成持久预扣再制造截止。
现用真实可缩短截止在 `_event` 成功返回后确定性触发超时，仍检查费用保留、
原 helper spool 未写入及事务不可续用。另加反例夹具：在 writer 标记待决后、
reservation 打开前触发截止，要求保留 pending、拒绝原账本重放且不写 spool。
后者是注入场景，不能单独证明上次 ext4 失败的具体发生点。

相同定向选择现为 Windows **186 项：173 PASS/13 SKIP**，
`task20-precharge-boundaries-final-win.log`
`85e206cc84debd17ec3ff2bd83497198e6a1f4da52c9da2a2fabd61f0e95d52c`；
非 root WSL 默认 ext4 `/tmp` **186 项：185 PASS/1 SKIP**，
`task20-precharge-boundaries-ext4-wsl.log`
`1bdd706e7789f887615127ed3eff5c74f6f147251e205dcb1bc04615d95f06c8`；
WSL `/dev/shm` **186 项：185 PASS/1 SKIP**，
`task20-precharge-boundaries-tmpfs-wsl.log`
`88ca90f2841da89c69cb9ef1350e8f3df00d5c6b53ff3d127067d1e2f96de9a8`。
测试选择及替身范围与上一节相同；先前 ext4 的 ERROR 原件仍保留，
这些测试不证明生产目录的崩溃持久性。

补充 host 取消、预扣、ACK 和 deadline 选择：Windows **121 项：
111 PASS/10 SKIP**，`task20-cancel-transaction-final-win.log`
`de385164b8dc5ba29f443ca068f555a8b48b3c7511effc0533be2125709d4fff`；
非 root WSL `/dev/shm` **121 项：114 PASS/7 SKIP**，
`task20-cancel-transaction-final-wsl.log`
`7642f09d12161bda3205df85a90e9fdb192dbc3e75a4c31da6c6888eae1aaa77`。
当前完整 WSL launcher 仍为 **73 个方法、5 个失败条目涉及 4 个方法**，
`task20-precharge-boundaries-launcher-wsl.log`
`a48f29e7337215eecfb7dfde503a4b54a9429a489f8bb4dcafeccff6edb9038c`；
QA 文件 **42 PASS**，`task20-precharge-boundaries-final-qa.log`
`45e4ee42a22e0583f092a19172a1581dc9ffc13cba2132401a7d77ac370f723a`。
不得把这些通过选择与仍失败的完整 launcher 合并为整体通过。

候选仍在 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`。
完整状态、tracked diff、未跟踪原件、CFD/QA 源码与日志哈希登记在会话目录的
`task20-precharge-boundaries-candidate.status`、`.diff`、`-untracked.zip`、
`-sources.sha256` 和 `-manifest.json`；上一候选及失败原件不覆盖。
Basic Memory MCP 的 `127.0.0.1:8765` 初始化传输失败且端口未监听，
本次状态未写入 Basic Memory，不以本地快照冒称成功。
configured 门禁、取消清理、Task20/25/26、生产运行、科学和统一跨家族复核
仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 未决 stderr 的有界取消通知

host 在已持久预扣且 stderr 账本仍可用、native 账本无未决项、helper
账本既可用又无未决或活动子进程时，可向原管理器发送一次继承原取消截止的
`cancel_deadline`；原预扣及原件状态不被撤销或重置，随后仍报告
`OwnershipOrRecoveryUnknown`。通知失败不重试，也不发送第二个 `cancel`
或开始 helper 清理。若取消发生在 host 正处理事件、helper/native 状态不明、
writer 日志不确定或原截止已耗尽，现有保护仍阻止继续；通知送达不是 unit
停止或后代清理证明，也不修复下面的五个 launcher 失败。

两个针对性反例在修改前失败，
`task20-stderr-cancel-notification-red-r2.log`
`facecb71f03982f88c65e4980a5f297cbf0d3ca470540ccb27b416382a2a6b71`。
最初 `task20-stderr-cancel-notification-red.log` 含对既有 helper ACK 的
错误夹具断言，保留但不计为干净反例。当前 host 取消/预扣/ACK 定向选择：
Windows **124 项：114 PASS/10 SKIP**，
`task20-stderr-cancel-final-win.log`
`1184236c3e63a95660e5fc8aa26278c47666382435665d6977fb1484de2a8662`；
非 root WSL `/dev/shm` **124 项：116 PASS/8 SKIP**，
`task20-stderr-cancel-final-wsl.log`
`7b19f9f68000144de3bc5f166e1f7746ce45e344492251b335996919afa9c716`。
其中还验证 helper 未决或活动时不发送新通知，以及发送失败不重试。
Windows 普通直接子进程与实际 retained-handle/管道重复 **10 PASS**，只证明
测试子进程收到原截止帧，不证明真实管理器、systemd unit 或停止结果：
`task20-stderr-cancel-real-transport-repeat-win.log`
`b580188e040c46c432549343f6a8543bb6aae00c97e07366d2325a4fae9c4360`。

身份、清理及截止选择在 Windows 为 **186 项：173 PASS/13 SKIP**，
`task20-stderr-cancel-core-win.log`
`4a6525472f2d8591847e12e4b2adddad7317c887accf488f086eecf56b88885f`；
非 root WSL `/dev/shm` 为 **186 项：185 PASS/1 SKIP**，
`task20-stderr-cancel-core-wsl.log`
`4884846d309099331998060909bd6e3548a5261a972895915828212dec53ebe6`。
QA 文件 **42 PASS**，`task20-stderr-cancel-final-qa.log`
`37549a2dfc9ac3e9788d0993a45b6aa930df31ee58aa1a522190a2aeb522310d`。
完整非 root WSL launcher **73 个方法、5 个失败条目涉及 4 个方法**，
`task20-stderr-cancel-launcher-wsl.log`
`a185d27c40e94c4c443b81ccb0392cf622a7bcf870721999c06cf31f31009e15`；
其中三个涉及 stderr 取消，另两个涉及 host/native 分片，原 unit 停止未获确认。

候选仍在 worktree `leopold1989-special-disco`、branch
`leopold1989-three-qt-handoff`、HEAD `7971aeefde01d90eeee80ff4b081f4fdd058f3c1`。
完整状态、tracked diff、未跟踪原件、CFD/QA 源码及日志哈希登记在会话目录
`task20-stderr-cancel-candidate.status`、`.diff`、`-untracked.zip`、
`-sources.sha256` 和 `-manifest.json`；历史候选及失败原件保留。
Basic Memory MCP 仍因本地服务连接失败不可用。无新生产 root、systemd unit、
受保护 registry、挂载、真实 CFD、部署、CTest 或科学验证；configured 门禁、
完整取消清理、Task20/25/26 和统一跨家族复核仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 stderr 交接及 cleanup 查询接缝

在原 stderr 预扣已持久记账且其他事务状态允许的情况下，host 可保留该
预扣，并在持久记录带原预扣身份的 `manager_cleanup_begin` 后确认交接；
取消时已排队的单个 stderr 预扣也须使用原 grant 持久记账后再确认。
manager 先观察可能迟到的原 stderr ACK，收到身份与原取消截止匹配的
cleanup ACK 后才尝试停止；未决事务、错误身份及超出原截止的确认仍拒绝。
跨时钟截止转换逐步向负无穷保守舍入，并有精确分数反例覆盖。
预扣不退款；额外 stderr 管道字节可能在退出时丢失。交接确认或 helper
退出都不证明原 unit、其后代或其他 actor 已停止。

helper argv 清单现仅额外允许对原 unit 的四属性只读查询；native seal 的
内部读取函数可透传 `query`、原 deadline 和 `pulse` 给 cleanup。夹具覆盖
查询身份、原 spool、wait4 账本、截止与精确 argv；这是接口接缝，不是
真实 inspector 计费调用链。`serve_private_inspection()` 尚未提供该 query，
直接 cleanup 入口亦缺少计费 query；两者继续显式阻断。host 在 sample、
originals 和 reply 阶段保留 inspector 的错误原因，同时因清理未确认保留
`OwnershipOrRecoveryUnknown`。错误透传不得掩盖未知归属。

最终候选执行结果（Windows Python 3.12.6；非 root Ubuntu-24.04 WSL
Python 3.12.3；日志在本会话 `files`）：

| 选择 | 结果 | 原始日志 SHA-256 |
|---|---|---|
| Windows 定向 | 192 项，144 PASS / 48 SKIP | `task20-query-handoff-candidate-win-r2.log` `03fe944656b0e66e561b34e2c748846495ad941314b4bfba16c4866786206e77` |
| WSL `/dev/shm` 定向 | 192 项，189 PASS / 3 SKIP | `task20-query-handoff-candidate-tmpfs-wsl-r2.log` `675cab03d40dae3e86b27cc42db03c824ad65a3dc26f7b7321fd088245d4706a` |
| Windows QA 文件 | 42 PASS | `task20-query-handoff-candidate-qa-win-r2.log` `3db65e1f6d9550f87d5cc0365408141744b4307d9cd75b4afe6aab8b16dca91a` |
| WSL launcher | 78 PASS | `task20-query-handoff-candidate-launcher-wsl-r2.log` `7e7cd69239e5a79125887ad7bb36f83b5177d4b81411747de52afc04cdd3a3b8` |
| WSL `/tmp` ext4 截止与交接 | 4 PASS | `task20-query-handoff-candidate-ext4-wsl-r2.log` `393dc2d4330286ad7883f7f9e1fcf7c3bf751d13c1ceb24e45d2379a2ee2cfab` |

launcher 使用普通子进程和 pipe，受保护 unit、helper、部分 wait4 和 host
transport 仍为替身。ext4 的两个成功顺序夹具固定了时钟以避免把短时 I/O
当作前提；另外两个确定性注入越过截止并验证拒绝。四项通过不证明实际
文件系统或真实取消在期限内完成。保留此前 ext4 的 23 项中 1 failure /
1 SKIP（`task20-clock-and-handoff-wsl-r3.log`
`4aa88994fac3969037781e3204c6024b1ee7d2c4f46dff656166a049409d7a0d`）
及单项 failure（`task20-handoff-ext4-target-wsl-r1.log`
`276c2c1f311ce58f198a2944f183c9902eb65f6bebd533f59184e33da2cb440e`）；
两者均出现 `BlockBudgetExceeded`，根因尚未确定。接口修改前反例
`task20-cleanup-query-seam-red-win.log`
`30c897cb6d34861df015f858a9d734d80fd61044514d79e60094c3514443c8e3`；
未知归属分类反例 `task20-inspector-error-unknown-red-win.log`
`b450f4297a19b8da01664cf519114ba9a7c3d3e8c7c7a480437ef17ac060b316`。

候选绑定仍为 branch `leopold1989-three-qt-handoff`、HEAD
`7971aeefde01d90eeee80ff4b081f4fdd058f3c1` 的脏 worktree；状态、
相对 HEAD 的完整 tracked diff、全部未跟踪原件、CFD/QA 源码及日志哈希
以会话目录 `task20-query-handoff-candidate-r2` 前缀的快照为准。
共享日志锁只覆盖同一 writer；独立 inspector cgroup、其父子/wait4、
独立 spool、原 grant、单读者 ACK/取消，以及全部 actor/写者、账本开销、
目录/inode 和真实清理仍未闭合。`require_accounted_unit_clients()` 仍
拒绝 configured 执行，`nativePayloadMonotone` 与
`allNativeTransportAndUnitActors` 仍为 `false`。

本机 Basic Memory 服务的 loopback MCP 初始化返回 HTTP 200，但当前应用内
MCP 客户端仍报初始化传输失败；任务状态通过已安装的本地 CLI 保存，不是
正式复核。无新生产 root、systemd unit、受保护 registry、挂载、真实 CFD、
部署、CTest 或科学验证；Task20/25/26、生产运行、科学和统一跨家族复核
仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 inspector 首帧及跨帧身份绑定

inspector 在时钟采样响应中提供完整 `readerIdentity`，并在发送前检查
canonical run UUID、报告的 root UID、该 run 的精确 inspector cgroup 路径
及原 boot/time namespace。host 在发送 deadline grant 前检查首帧身份；
后续 originals 的 `nativeInspectorPending` 和 seal reply 的
`readerIdentity` 必须与首帧逐字段、逐类型一致。originals 的最终计数目标
须为同一 inspector 路径的聚合父组、正整数 inode 和相同 boot/time namespace。
畸形或不一致的身份拒绝并明确 inspector 清理未确认。中央软件 QA 的 failure
选择包含首帧拒绝及 host 跨帧反例。

这些是自报数据及软件夹具的一致性检查，不是对实际 inspector 内核身份、
聚合父组 inode、unit/后代退出或原 FD 清理的独立证明；首帧处理和采样本身
也仍需纳入完整启动/transport 成本。`serve_private_inspection()` 和直接
cleanup 仍缺实际计费 query，不能据此开放 configured 门禁。

当前候选执行结果（Windows Python 3.12.6；非 root Ubuntu-24.04 WSL
Python 3.12.3；原始日志在本会话 `files`）：

| 选择 | 结果 | 原始日志 SHA-256 |
|---|---|---|
| Windows 定向 | 273 项，222 PASS / 51 SKIP | `task20-inspector-sample-final-win.log` `f12cb9d7f35178282be7482a6a38c0e297020d4f303e6d347416490bbf376edd` |
| WSL `/dev/shm` 定向 | 273 项，269 PASS / 4 SKIP | `task20-inspector-sample-final-wsl.log` `05c47aff8d76d2eb97a5b933f4f2d47071673b5e448f89221d4b5845eeb9b0d7` |
| Windows QA 文件 | 42 PASS | `task20-inspector-sample-final-qa-win.log` `498d7d6bfebe4efb208d93c337cf3ecfba440bf2ba13eb93e8caaa005d50364d` |
| WSL launcher | 78 PASS | `task20-inspector-sample-final-launcher-wsl.log` `582709523f6ba82a530fc3f30d137c99e97c61e376ffaade9f143e03ae66ba0b` |
| WSL `/tmp` ext4 截止与交接 | 4 PASS | `task20-inspector-sample-final-ext4-wsl.log` `a00ae0f4aa7538b039b54fa6256b7334fb9dbcaec2a32236a1cf7d5cbffa517a` |

launcher 使用普通子进程和 pipe，unit、helper、部分 wait4 和 host transport
为替身。非 root inspector pipe 中的 root/cgroup 身份也是替身。ext4 的两个
顺序夹具固定时钟，另两个注入越过截止；不能证明实际 I/O、取消期限或清理。
上一节的 ext4 `BlockBudgetExceeded` 失败及未知根因继续保留。

修改前首帧反例分别为 Windows 两个方法 6 个失败
（`task20-inspector-sample-binding-red-win.log`
`7fade37b8a7c4a7c4f865270237cafdd4357a2a9e2ecae4ee5526b6997c49dd2`）、
非 root WSL pipe 两个失败（`task20-inspector-sample-pipe-red-wsl.log`
`8426e1243ddc33ea8e9b54c474a9367751d5cf5cbe408b79f81c0c4874f6d930`）
和 native 首帧前拒绝的七个失败
（`task20-inspector-sample-native-reject-red-win.log`
`46ab98d7ddf565d8dafa623c3856b94b367dacedff8d591a0cb4846ac8d6adcc`）。
此前身份、计数目标及未知归属分类反例分别保留
`task20-inspector-identity-red-win-r2.log`、
`task20-inspector-target-red-win.log`、
`task20-inspector-reply-unknown-red-win.log`；旧 payload 夹具缺身份字段的
两份 error 日志亦保留，修正夹具后才执行上述 273 项选择。

候选绑定为 branch `leopold1989-three-qt-handoff`、HEAD
`7971aeefde01d90eeee80ff4b081f4fdd058f3c1` 的脏 worktree；状态、
相对 HEAD 的 tracked diff、全部未跟踪原件、CFD/QA 源码及日志哈希以
会话目录 `task20-inspector-sample-candidate-r2` 前缀快照为准。首次 `r1`
源码清单遗漏 `tools/three_qa.py`，原件保留，`r2` 补入并重新核对。快照含其他
任务的既有改动，不表示这些改动均属本增量。独立 inspector cgroup 的原
grant、独立 spool 清单和容量、父子/wait4、单读者 ACK/取消、全部
actor/写者、账本开销及真实清理仍未闭合；`nativePayloadMonotone` 与
`allNativeTransportAndUnitActors` 仍为 `false`。Basic Memory 应用内 MCP
初始化传输仍失败；本地任务笔记不替代正式复核。Task20/25/26、生产运行、
科学和统一跨家族复核仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 inspector 查询记账及取消边界

在上一首帧身份候选之后，inspector 的两次固定只读 `systemctl` 查询使用固定 helper
身份、独立 spool 和同一不可退款 manager grant。host 先预扣并复制原事件，再发送严格
匹配的 ACK；未完成两次成功查询不能发布 originals。单一控制读取者负责 ACK 与取消，
活动查询期间有效 `cancel_deadline` 只能收紧原 guest 截止；host 在已发送请求且 ACK
传输不处于未知状态时，按原时钟采样保守换算并在同一 grant 内转发。

inspector 显式启用的取消路径可在已验证截止内使用 pidfd 向原直接 helper 发送
`SIGKILL`，由原 wait4 owner 回收；已退出、过期截止、收紧、信号和 wait4 失败均有
定向反例。控制读取者与 helper 共享可收紧截止，但检查与内核调用并非原子，也不是
硬实时保证。未确认预扣或输出不重放、不补发成功 receipt，仍返回
`OwnershipOrRecoveryUnknown`。该路径不扩展到维护操作的其他 helper。

前一候选 Windows Python 3.12.6、非 root Ubuntu-24.04 WSL Python 3.12.3 的原始日志
保存在本会话 `files`；实际身份、unit 和 cgroup 的关键部分仍为夹具：

| 选择 | 结果 | 原始日志 SHA-256 |
|---|---|---|
| Windows 定向 | 265 项，233 PASS / 32 SKIP | `task20-inspector-query-cancel-final-win.log` `bc6214daa53b87783c409fbd1be31cf2e4508996743ba64ebf34298adb6c2044` |
| WSL `/dev/shm` 定向 | 287 项，286 PASS / 1 SKIP | `task20-inspector-query-cancel-final-wsl.log` `5d5653a75906989d17bb9e8fe8f5aed4b15a9cea00a74d88112c6203871ae835` |
| Windows QA 选择 | 44 PASS | `task20-inspector-query-cancel-final-qa.log` `eff5f246f54a542b176ca7b2b1d24cedf70ccfde3690a008288b2ef8b214b990` |
| WSL launcher | 78 PASS | `task20-inspector-query-cancel-final-launcher-wsl.log` `142c032920f163e5f5bc3dcef0def90d7d2190c06cd5c51ac25a3764d296b313` |
| Windows→WSL 实管道 | 1 PASS | `task20-inspector-query-cancel-final-cross-win-wsl.log` `ec0caa94ea970196614dc0140bac5db27a6e510b0072737ebfcf1db584e7e203` |

`task20-inspector-helper-cancel-orphan-red-wsl.log` 保留旧路径在有效取消后直接 helper
仍活动的反例；`task20-inspector-pidfd-cancel-red-wsl.log` 保留忽略 TERM 的 helper
未及时退出反例。此前完整 launcher 的五个失败条目仍是历史事实，当前 78 项通过
仅覆盖相应替身及未知状态处理，不证明实际停止。完整候选身份、tracked diff、
未跟踪原件及源码哈希以本会话 `task20-inspector-query-cancel-final` 快照为准。

首帧身份是软件自报和一致性检查，真实 root/cgroup、unit、后代、全部 actor/写者、
账本自身开销及独立 cleanup CLI 的 query 仍未闭合。无有效截止的取消、畸形控制、
EOF 及 ACK 交付未知路径仍可能遗留未确认 helper；launcher 强制清理不证明原 unit
或后代清理，且其截止检查和系统调用非原子。`SharedLogs` 不证明独立或跨进程写者
排他；CPU receipt 也不证明与 aggregate CPU 不重叠。`require_accounted_unit_clients()`
仍拒绝 configured 执行，`nativePayloadMonotone` 与 `allNativeTransportAndUnitActors`
仍为 `false`。未运行新的生产 root/systemd unit、受保护 registry、挂载、真实 CFD、
部署、CTest 或科学验证；Task20/25/26 和统一跨家族复核仍 OPEN，**未经独立复核**。

### 2026-11-08 Task20 活动查询的控制故障

活动查询收到无截止取消、身份/格式错误 ACK 或控制管道 EOF 时，单一读取者将故障
传给原查询；没有可信取消截止时只能使用已建立的原总体截止，不生成新的 grace。
helper 路径尝试对原 pidfd 发 `SIGKILL` 并由其 wait4 owner 回收；读取器在控制流
不可继续时等待查询退出，截止耗尽则仍强制失败。故障不成为 ACK，也不提交未知输出
或成功 receipt；返回 `OwnershipOrRecoveryUnknown`。若故障不发生在活动查询期间，
仍保持原有失败退出。无论哪种路径，调度、系统调用和 launcher 强制退出均不能证明
期限内完成，更不能证明后代或整个 unit 清理。

修改前的非 root 实管道反例覆盖无截止取消、错误类型 ACK、EOF 后 inspector 退出而
原直接 helper 仍存活，3 个子场景均失败：
`task20-inspector-control-fault-orphan-red-wsl.log`
`c5edb7488b7d38268509a9382d7969faed6f3bcbe7fecf415ce3746f440e1d10`。
第一版还错误地忽略关闭时真实 reader 异常，Windows 与 WSL 各 1 项失败；
`task20-inspector-control-fault-r1-win.log` / `-wsl.log` 保留，随后修正该错误路径。

前一候选 Windows Python 3.12.6、非 root Ubuntu-24.04 WSL Python 3.12.3 的原始日志
保存在本会话 `files`：

| 选择 | 结果 | 原始日志 SHA-256 |
|---|---|---|
| Windows 定向 | 266 项，234 PASS / 32 SKIP | `task20-inspector-control-fault-final-win.log` `6d405750900007f1e117d4d91cad5693228f99c5db697d2717f176404341b952` |
| WSL `/dev/shm` 定向 | 288 项，287 PASS / 1 SKIP | `task20-inspector-control-fault-final-wsl.log` `59767212b4e9aa62061575a6c697020aeac8c62643233ed797d4d1764414f5ac` |
| Windows QA 选择 | 44 PASS | `task20-inspector-control-fault-final-qa.log` `0a5e493306ef66b9adcf626d4d213f454e765b18a3a0fcbeeafafbe0fe9bd188` |
| WSL launcher | 78 PASS | `task20-inspector-control-fault-final-launcher-wsl.log` `64300a9fbf4585fe03c950a9dde74b24b226badb0383a8514e74d3ca00216e6c` |
| Windows→WSL 实管道 | 1 PASS | `task20-inspector-control-fault-final-cross-win-wsl.log` `300996f9d881b81449255eb988f895d9c218eb0648887df23759889a037de7e0` |

真实 root/cgroup 身份、unit、后代、全部 actor/写者、账本开销及独立 cleanup CLI
已计费 query 仍未闭合；ACK 投递未知及无法及时停止/回收继续报告未知。configured
执行门禁不变，两项覆盖标志仍为 `false`。未运行新的生产 root/systemd unit、
受保护 registry、挂载、真实 CFD、部署、CTest 或科学验证。候选 status、相对 HEAD
diff、全部未跟踪原件和源码哈希以本会话 `task20-inspector-control-fault-final` 快照
为准；Task20/25/26、科学和最终统一跨家族复核仍 OPEN，**未经独立复核**。

### 2026-11-08 公共 cleanup 入口提前拒绝

独立公共 `cleanup` 没有原始 manager grant、已计费 query 或 guest 截止，
原实现即使完成其他准入检查，也会先同步读取标准输入，再被
`inspect_native_cleanup()` 拒绝，可能无限等待。现在该公开 action 在读取 job 或
stdin 前明确返回 `RuntimeBlocked`；这是对原已阻断功能的提前拒绝，也有意改变了
无 job 输入时的错误优先级。已绑定原会话的私有 inspector 和其他已计费调用不因此
变成公共 cleanup，也不能据此开放 configured 执行。

修改前两个子场景分别暴露错误优先级与实际调用无界 stdin 读取：
`task20-public-cleanup-early-rejection-red-r2-win.log`
`083b2cfaef31172a5afc0a790af59dc8cfdfd2776195c881c30ca1d83f5206bc`。
修改后另以实际子进程和保持打开的 stdin 管道确认入口可退出，未运行生产操作。

| 选择 | 结果 | 本会话 `files` 原始日志 SHA-256 |
|---|---|---|
| Windows 定向 | 268 项，236 PASS / 32 SKIP | `task20-public-cleanup-final-win.log` `aabeca342b660f115d0ab65b836579f0826154e63d817f82dd5f4f31891b77f5` |
| WSL `/dev/shm` 定向 | 290 项，289 PASS / 1 SKIP | `task20-public-cleanup-final-wsl.log` `4caddfbf1a3373b5ba12c3151d3e342d1d170a32459426ab85c91f2787dc5447` |
| Windows QA 选择 | 44 PASS | `task20-public-cleanup-final-qa.log` `b799e7553ada3c07437d62fd2e145f1711055c2928c1141b24c521083bc887a0` |
| Windows→WSL 实管道 | 1 PASS | `task20-public-cleanup-final-cross-win-wsl.log` `39a43c5ba22dbe83fa546f39ac3d95547a1df74d707d7b30b525cd4eb7594431` |

前一候选的 launcher 78 PASS 未针对本入口变更重跑；历史失败亦保留。当前 status、
相对 HEAD diff、全部未跟踪原件和源码哈希以本会话 `task20-manual-codex-handoff-final`
快照为准；`task20-public-cleanup-final` 保留为手动交接说明修改前的历史快照。
独立已计费 cleanup、真实 unit/后代清理、全部 actor/写者、科学和最终
统一跨家族复核仍 OPEN；**未经独立复核**。
