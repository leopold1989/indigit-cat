# 可选 CFD runtime 清单更新提案（Task25 superseding Task19）

**当前唯一配置候选见文末 Task25：PROPOSED conditional / RuntimeEnabled=false / NOT EXECUTION READY / NOT APPLY READY。** Task2及Task19以下正文是历史调查/候选快照；其中固定 `User=1000`、未选存储后端及待gate19措辞不再表示当前设计选择，其argv不得用于当前审批或执行。Task25仅替代配置方向，不回写旧19已封存证据、审批历史或原始失败；23/24的接受是设计接受，不是部署授权。

## 历史 Task2：只读清单调查（原事实保留）

状态：本机事实已探测，**runtime blocked**；待有授权的清单维护者审阅。本提案不修改 `docs/ENVIRONMENT.md`，不授权安装或环境配置变更，不构成应用接入、数值准入或科学验收。

适用机器：`ALPHA`，Windows 11 / WSL2，探测日期 2026-10-24。源码根为 `C:/Users/94720/.codex/worktrees/cfd-runtime/数字汽车`，分支 `codex/cfd-runtime-20261024`。历史其他机器的 Ubuntu-22.04 / OpenFOAM 1912 记录继续保留，不能作为本机回执。

最终候选原件根 E：`C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-2/final/`。事实以 E 下 `runtime.json` 和 `runtime.json.raw/` 为准；父目录先前候选的内存门槛已修正，其回执仅留作失败历史。内存、磁盘及 CPU 用量是当次采样，不能作为下次启动的资源承诺。

| 项 | 本机现值 / 拟补充清单内容 | 原始回执（相对 E） |
| --- | --- | --- |
| Windows PowerShell | 5.1.26100.9549；项目入口兼容 5.1。Codex 自带 pwsh 不作为工程依赖 | `runtime.json` → windows.powerShell；`plan-happy/process.json` |
| WSL / kernel | WSL 3.0.1.0；Linux 6.18.40.1-microsoft-standard-WSL2 | `runtime.json.raw/wsl-version.stdout.bin`；`runtime.json.raw/linux-probe.stdout.bin` |
| 发行版 | 显式选择 Ubuntu-24.04、WSL2；Linux `/etc/os-release` 核验 Ubuntu 24.04 | `runtime.json.raw/wsl-list.stdout.bin`；Linux 原件 osRelease |
| OpenCFD 分支 | `/usr/lib/openfoam/openfoam2606`；只读解析安装 bashrc 的 `WM_PROJECT_VERSION=v2606`，不 source 任何 shell 文件 | Linux 原件 openFoam.bashrc / bashrcHash |
| 包的 rc 身份 | `openfoam2606:amd64`、`openfoam2606-common`、`openfoam2606-dev:amd64`、`openfoam2606-source`、`openfoam2606-tools:amd64` 均为 `2606.0~rc2-1`、install ok installed。tutorials 未安装单独保留 | Linux 原件 openFoam.packageProbe 的精确 argv、退出码及 dpkg 原文 |
| API / patch / build | META-INFO/api-info 实际为 `api=2606`、`patch=0`；build-info 原文及哈希独立记录。目录名、分支、API patch 和 Debian rc 包版本不得合并称为最终发布版 | Linux 原件 openFoam.apiInfo / apiInfoHash / buildInfo / buildInfoHash |
| 二进制身份 | simpleFoam、blockMesh、checkMesh、postProcess、decomposePar、reconstructPar 的唯一固定安装候选、解析后路径及 SHA256；不执行这些程序 | Linux 原件 openFoam.binaries |
| Python helper | 现有 `/usr/bin/python3` → python3.12，3.12.3，SHA256 随回执；`-I` 隔离模式，只有标准库；固定 helper 文本经 stdin 输入并留哈希 | Linux 原件 pythonHelper；`runtime.json.raw/linux-probe.stdin.py` / linux-probe.process.json |
| cgroup | UID 1000，`0::/non-systemd`；cpu/memory/pids 控制器存在，但当前目录和控制文件不可写，subtree_control 为空，cpu.max / memory.max 为 max；**未获得 CPU/内存委派，blocked** | Linux 原件 cgroup.self / controls / delegationObservable |
| CPU / 用量 | 16 个逻辑 CPU，affinity 0–15；cpu.stat、memory.current / memory.peak 与限额分别保存，不能把 affinity 当作 quota | Linux 原件 resources / cgroup.controls |
| 内存 | MemAvailable 实测低于 32 GiB；精确 Bytes 以本次回执为准。32 GiB 是每任务最大 quota，不是预留量或最小空闲要求，不因此阻塞 | Linux 原件 resources.memory / meminfo |
| 磁盘 | `/var/tmp` 所在 Linux 文件系统当次剩余空间超过 50 GiB；精确 Bytes 随回执。50 GiB 是最大自有输出，不是最小空闲要求。尚未选定未来 case/output 文件系统，启动时必须对实际目标再预检 | Linux 原件 resources.disk / coverage |
| MPI | 只读记录 `/usr/bin/mpirun` 路径/哈希或 null+原因；未验证执行版本和参数，不批准并行请求 | Linux 原件 mpi；并行必须另核 mpirun/decomposePar/reconstructPar 的版本/哈希/允许参数 |

拟由维护者在 ENVIRONMENT 的可选科学 SDK 条目追加此次带日期的事实与 blocked 原因，不覆盖 2026-10-11 的历史 cavity 记录。历史版本名 v2606 与本机 rc2 打包身份须同时保留。

## 固定依赖及后续处理

本次无需新增/升级依赖，未运行安装命令。以下是已有工具的用途与登记边界；未核实的安装来源不能作为已固定的可复现安装方案。

| 工具 / 固定现值 | 用途 / 许可 | 安装与核验边界 |
| --- | --- | --- |
| Windows PowerShell 5.1.26100.9549、WSL 3.0.1.0 | Windows 系统脚本入口与可选 Linux 通道；Microsoft 产品各自许可 | 沿用现有系统组件，无安装；用系统 powershell.exe 执行下面命令，回执保存宿主版本与 wsl.exe SHA256 |
| Ubuntu 24.04、OpenCFD `2606.0~rc2-1` | 可选离线 CFD；OpenFOAM GPL-3.0，系统及传递依赖各自许可 | 现有包不更改。若以后需要重装，先由维护者核实并登记 OpenCFD apt 源、签名、全部精确包版本与下载 SHA256，再使用对应固定版本安装；本轮没有验证下载来源，不给出可直接执行的未核实安装指令。不得回退 Ubuntu-22.04 / 1912 |
| Ubuntu 现有 Python 3.12.3 | 只读标准库 helper；PSF 许可，发行补丁另按 Ubuntu 包条款 | 无 pip 包、无安装；解释器路径、版本及 SHA256 随实际 probe 保存，不要求安装 agent 私有 Python/pwsh |

当前阻塞的处理是受授权的资源/委派配置设计，而非安装另一个求解器。需先明确自有 job 的 cgroup 委派所有者及权限、CPU quota、memory.max 和实际 case/output 磁盘覆盖，再在 task 7 验证真正的每任务限制、终止与清理；本只读 probe 不建立/修改 cgroup。没有提供 case 或容量估算，回执 caseCapacityEstimate 明确为 null+原因；未来启动若要求容量判断，须绑定该 case 的估算与实际目标资源，不能从最大 quota 推导最小空闲量。不能改全局 WSL 限额影响其他工作，不能静默降低已批准预算。

资源策略仍为 `cfd-offline-budget-1`：并发 1、workers≤6、默认 ranks=1 / 每 rank 一线程、内存≤32 GiB、自有输出≤50 GiB、执行块≤7200 s、solver≤1800 s、solver 日志≤64 MiB。没有启动 solver/case，没有任务恢复、安装、全局 shutdown、默认发行版修改或其他发行版回退。

## 验证入口与结果解释

在实际源码根用 Windows PowerShell 5.1 调用（Output 的父目录必须已经存在，文件及其 `.raw` 目录必须全新）：

```powershell
& .\tools\cfd\probe-runtime.ps1 -Distro Ubuntu-24.04 -OpenFoamDir /usr/lib/openfoam/openfoam2606 -Output <E>/runtime.json
& .\tools\cfd\probe-runtime.ps1 -Distro cfd-intentionally-missing -OpenFoamDir /usr/lib/openfoam/openfoam2606 -Output <E>/missing-distro.json
```

`<E>` 替换为本次独占证据目录。结果 schema 为 `cfd-runtime-1`；首条本机实际因缺少可写 cgroup 委派退出 3，负例因发行版不存在退出 3。成功的工程 QA 指命令、事实和拒绝行为符合契约，不能把非零改称 runtime ready。若将来无阻塞，exit 0 仍只代表只读预检快照，实际 job 的限额、case 容量、求解执行和科学资格须分别核验。

每个固定子进程保存 argv/cwd/PID/退出码及 stdout/stderr 原始字节；WSL UTF-16 输出与 Linux UTF-8 JSON 分开处理。单个探测命令 30 s 有界等待；超时只终止自有 Windows launcher，Linux 后代退出未确认时明确记录未知，不宣称清理完成。旧输出或中断留下的 claim / raw 目录一律拒绝覆盖，重新探测须使用新路径。参数仅允许指定发行版、故意缺失的负例发行版和固定 OpenFOAM 路径。

默认 Qt/C++ 构建无新增依赖。五来源枚举、PRD/ACC 冻结门、DES-036 `PROPOSED/UNFROZEN`、科学与准入阻塞保持。两道最终 DeepSeek 复核仍须记录“两关同族／未经独立复核”；第三审计 disabled/reserved，本提案不替代独立复核。

## 历史 Task19：最小解除方案调查（原候选及待审措辞保留，由Task25替代当前配置方向）

**结论：提案可交gate19，runtime 继续 blocked，尚无可提交人批准的完整应用命令。** 采用已确认D20的 Windows `software_logical_byte_ledger` 契约，Linux native writer仍须实际硬限制及逻辑上界证明；已有systemd/cgroup-v2只提供CPU/内存候选。Code7监督者路径/hash、writer证明和Linux存储证明尚未就绪。不给出安装或扩大权限的猜测命令，不要求新增setup脚本。以下未来操作全部 **NOT EXECUTED / 固定前置齐备并经提案复核后才申请环境写入授权**；root调查不是默认用户就绪、运行回退或配置批准。

本节原件根 T：`C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-19/`。`inputs/proposal-before.md` 保存初次修改前字节；`input-manifest.json` 固定输入，批准计划独立为 `inputs/approved-plan.md`（SHA256 `ba0accb3156b34c6d735a0da2a503020a9af0c55207ee8e953f381e89459a42b`）。`inputs/progress-plan19.md` 只是进度快照，不冒充批准计划。下列D4旧副本标签表示**捕获当时pending design / not approved**，后来确认不回写旧回执：

| 冻结副本 | SHA256 |
| --- | --- |
| `inputs/design-pending.md`（DES-009 §10） | `85292740255388f338447e151591c196715cc42236086a4778dbd0aa48d212c4` |
| `inputs/lifecycle-pending.json`（job-lifecycle） | `3e12c079ef35f8b8f2e1735e558e1d73f049890283d10ebffa4862043961eb3a` |

现行资源合同采用协调者确认的gate20：设计提交`c086a2e63379f95678de12c9b71f6a09e676482c`，协调者报告已集成A`812be35`、B`9580b38`。本轮从该**不可变Git对象**捕获至 F=`T/refinement-r2/proposal-final/`：`inputs/D20-accepted-DES-009.md` SHA256=`8c244f4255b4eba8a4cf96b1ed9f4b74d101a17877b6d2768a7a979355cb182e`，`inputs/D20-accepted-job-lifecycle.json`=`4eaff57e75bdc63f32a6eb646dc7ad8322f8e75c09a9267eaedbe6a412cba0e2`。与r2捕获的待审副本仅CRLF/LF编码不同，哈希分别记录，不把规范化后文本冒充原字节。gate20确认的是设计，不是运行能力或gate19通过。

### 本次重验与权限边界

逐调用 argv、cwd、退出码、原始 stdout/stderr、stdin/hash 见 `probes/*.process.json`、`host-probes/*.process.json`、`primary-docs/process.json`；不以历史 task2 的 confirmed 代替本轮事实。固定 Windows 项目 Python 3.12.6，Linux 为 `/usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C ... /usr/bin/python3 -I -`；不 source shell/用户脚本。

| 本次观察 | 原件 / 解释 |
| --- | --- |
| 默认 UID1000，`0::/non-systemd`；cpu/memory 存在，该组 subtree_control 空、cpu.max=`max 100000`、memory.max=`max`，均不可写 | `host-probes/runtime.json` / `.raw/linux-probe.*`，真实退出3；六个 OpenCFD 二进制哈希及 `v2606` / 包 `2606.0~rc2-1` / API2606 / patch0 与冻结 task2 原件逐项比对。未执行它们 |
| 显式 `-d Ubuntu-24.04 -u root --cd / --exec ...` 只读调查成功；同属 `/non-systemd`，根 cgroup 已启用 `cpu memory pids`，root 的 access 检查为可写 | `probes/root-candidate-investigation-NOT-default-ready.*`；这是权限/能力位快照，**不证明创建、迁移、委派、隔离或限额生效**；没有写入验证 |
| PID1 为 systemd，统一层级；systemd-run/systemctl 实际255（`255.4-1ubuntu8.17`）；只读 show 返回 `/system.slice`、Delegate=no、CPU/MemoryAccounting=yes、现有限额 infinity | `primary-docs/stdout.bin`；没有启动 transient unit 或请求提权 |
| Linux `/` 是 `/dev/sdd` 的 ext4，`/var/tmp` 同设备；`/mnt/c`、`/mnt/d` 为9p/DrvFs | 两份 `probes/*capabilities*.stdout.bin` 的 mountinfo/statvfs。没有选定未来 case/spool 根；没有据 mount 字符串推断 quota 已启用或不支持 |
| quota 未安装，xfsprogs 无包记录；固定路径 setquota/repquota/xfs_quota/quotactl 不存在 | 同原件 tools/commands；dpkg-query 合并查询退出1及缺包 stderr 原样保留，不称全部查询通过；不安装、不以其它架构填空 |
| C/D 为 NTFS，GetVolumeInformationW 成功、报告 quota capability 位 | `host-volume-identity.json`；能力位不是有效配置。`fsutil quota query C:` / `D:` 均 exit1 / Error5 Access denied，见 `host-probes/quota-*.stdout.bin`；未提升或重复尝试，没有可验证的自有目录硬配额 |
| 默认发行版及注册集合仍仅 Ubuntu-24.04 / WSL2；探测使该目标从 Stopped 变 Running | `probes/wsl-list-before.*`、`host-probes/wsl-list-final.*`；没有默认值/发行版配置修改，不为恢复 Stopped 而关闭发行版；不宣称运行状态完全未变 |

本次原生 PowerShell5.1 首次继承环境找不到 Get-FileHash，exit1 原件保留在 `probes/default-runtime.*`。只对子进程设置标准系统 `PSModulePath=C:/Windows/System32/WindowsPowerShell/v1.0/Modules` 后，完整相关默认/非法目标/注入/重复参数场景重跑至 `host-probes/`；不写用户或系统环境配置。WSL 版本/诊断混合编码以原字节为准，不用乱码否认版本或掩盖错误。

### CPU/内存：每job新建自有顶层slice与UID1000 transient service候选

补充原件 R=`T/refinement-r2/` 的 `probes/default.stdout.bin` / `root-candidate-only.stdout.bin` 实测：根subtree=`cpu memory pids`，**共享system.slice的subtree只有`memory pids`**。因此本候选显式使用新顶层slice，不要求给system.slice启用CPU或修改共享`/non-systemd`。PID1在`/init.scope`；根cgroup.procs空，不能据共享父组procs空推断其后代空。root access可写仍不是实际创建/委派/限制证明。

依据R内已固定版本/hash的本机手册：`primary-docs/systemd.slice.5.txt:28`规定连字符编码父层级，无连字符的nonce slice位于`-.slice`下；`systemd-run.1.txt:156`规定显式`--slice=`，不使用`--slice-inherit`。`systemd.resource-control.5.txt:51`、1480说明祖先/兄弟控制器启用效应；CPUQuota/Period在262/286、MemoryMax/SwapMax在438/467、Delegate/Subgroup在1454/1488；`systemd.exec.5.txt:751`规定数字User，禁止任何`+`特权命令前缀。resource-control原gz SHA256=`d21771c04ab20d50afb6e6a72448af0b9d63b0029ba5af1cd8ddc4b189c32370`，其余见R/primary-docs-index.json。

精确未来对象为登记的nonce32（32位hex、**不含连字符**）组成的`cfdr2<nonce32>.slice`、`cfdjob<nonce32>.service`及manager实际返回的ControlGroup/inode。R/candidate-identities.json的具体草案nonce为`24d6e596ca834a9398f9a9b5a2634016`：slice只读show为隐式loaded/inactive且ControlGroup空、实际cgroup不存在，service为not-found/inactive；不是已启动或已占用的运行资源。真正run仍须fresh UUID、exclusive owner登记和实时无现有资源证明，不复用历史run。允许控制器变化的对象仅为这次新slice/service子树；根/system.slice/其他父兄弟必须保持原值，若实际需要改变共享组则blocked，不扩权修补。

未来操作顺序：①核root已有cpu/memory、候选对象无活动归属、boot/PID/nonce与固定Code7身份；②经维护者授权由system manager创建该job的transient service，显式选择新slice，监督者与所有stage固定`User=1000`；③监督者先核其实际cgroup/所有权/限额、存储及预算，全部满足后才可启动native stage。此处**只给非可执行argv结构**，Code7绝对路径/hash/允许argv未冻结，不能用于审批或执行：

```text
[/usr/bin/systemd-run, --system, --no-ask-password,
 --unit=cfdjob<nonce32>.service, --slice=cfdr2<nonce32>.slice,
 --property=Type=exec, --property=User=1000,
 --property=CPUQuota=<workers*100>%, --property=CPUQuotaPeriodSec=100ms,
 --property=MemoryMax=<M_bytes>, --property=MemorySwapMax=0,
 --property=Delegate=cpu memory, --property=DelegateSubgroup=supervisor,
 --expand-environment=no, --wait, --pipe,
 /usr/bin/env, -i, PATH=/usr/bin:/bin, LC_ALL=C, OMP_NUM_THREADS=1,
 /usr/bin/python3, -I, <parent提供的已冻结Code7绝对监督者>, <其固定允许argv>]
```

每项为独立参数，`Delegate=cpu memory`为一个字符串，不经shell；不写永久unit/drop-in，不改默认用户/发行版/.wslconfig，不执行root solver。期望路径`/sys/fs/cgroup/<新slice>/<新service>`只能核对，不能代替manager实际回执。要求cpu.max=`workers*100000 100000`、memory.max=M、swap.max=0、memory.oom.group=1及全部supervisor/stages/ranks/samplers归属；上述argv**尚未给出oom.group=1的设置机制**，Code7须补其有主文档依据的自有组机制/回读证明，否则仍blocked。systemd-run exit0、root可写位都不能替代实际限额/无逃逸/清理验证。

### 存储：采用已确认D20软件总账，Linux硬限制仍是缺项

按DES-009 §10.3.1及接受的job-lifecycle：Windows选择`trusted_bounded_writer`，backend=`software_logical_byte_ledger`，不是OS/FS quota；Linux每个native外部writer仍为`verified_native_hard_limit`。预算口径`logical_file_bytes`：`0<L,W`、`L+W≤requestedOutput≤53687091200`，各根分区和复制同时占用都计入。输入快照、redirect/log、helper专用temp、失败partial、双份copy、control、journal自身、manifest临时/最终、external seal和诊断reserve均在同一总账；allocated观测另列，不声称限制NTFS内部metadata或物理allocation，不要求预分配50GiB。

Windows未来写入操作只可经Code7现有job控制通道的**唯一受信writer**：绑定job/run/generation、nonce锁、parent/volume/file-id和无alias/外部可写句柄证明→锁内按实际编码字节先计算数据增长、完整journal增长和未用reserve→满足`committedLogical + pendingReserved + unusedDiagnosticReserve + newDataGrowth + newJournalGrowth ≤ W`后先持久reservation→有界write/copy→核write返回量及句柄最终长度、flush/close后commit。未知长度流逐chunk先预扣；journal bootstrap/自计量也受W约束，不建第二账本。相同file-id rename只计一次，真实副本分别计；partial write、失败/取消/重开和bridge死亡不退款、不reset。仅显式reconcile确认旧writer/children退出、新exclusive锁、同root/file-id、连续journal hash/seq和实际长度后，释放已证明未写的部分；缺独占/计量证明preflight blocked，运行中身份/账本丢失unknown，确证存储失败failed。日志64MiB还须同时满足。该段是已批准合同，**不是Code7实现或writer证明已存在**。

Linux仍无已验证后端/实际root身份/limit、logicalBound、无逃逸及异常保留证据；不能把Windows软件writer、du/空闲量、单文件限长或Windows wsl.exe Job内存当Linux输出硬限制。r2已核现有mount/umount=util-linux2.39.3（包`2.39.3-9ubuntu6.6`，主GPL-2+）、systemd-mount/run=255（包`255.4-1ubuntu8.17`，主LGPL-2.1+），版本/help/全SHA256/逐文件版权均在R/probes/default.stdout.bin与R/primary-docs；没有新增依赖或安装动作。

**tmpfs仅是有文档与工具身份的未选定候选**：R/primary-docs/tmpfs.5.txt（Linux man-pages6.7，gz SHA256=`3390bb914279ffdd952180fa7c38d89b2728eefdcbfb4f4d0059003dffb2222a`）规定size整页取整/0解除限制、noswap和unmount丢失内容；`systemd.exec.5.txt:2001`规定TemporaryFileSystem的private namespace，PrivateTmp停止后会移除临时文件，不能用作唯一未封存原件根。R/handoff.md固定了只作用于新owned mountpoint的条件mount/umount草案与工具身份；本提案不选择/应用它：尚缺native文件范围logicalBound、tmpfs页/metadata/导出buffer与solver合计在**同一M≤32GiB**内的证明、service/bridge死亡后保留/reconcile/归属证明，以及全部唯一raw经W先预扣导出后flush/close/re读长度hash和有效partial/full seal才可普通umount的证据。导出/预算/时间不足、busy或身份不明必须保留原件和未决占用、failed/unknown，不force/lazy卸载腾空间。若须承受WSL/机器关闭后仍保留唯一raw，tmpfs不合格，继续blocked等合适持久后端，不默认引入VHD/remount/format/新框架。

### 维护者登记、条件验证与回滚

现有可选候选身份已固定：Linux kernel `6.18.40.1-microsoft-standard-WSL2`；Python3.12.3（包`3.12.3-1ubuntu0.16`，PSF及发行版权条款）、env/coreutils9.4（包`9.4-3ubuntu6.3`，GPL-3.0+）、systemd255（包`255.4-1ubuntu8.17`，主许可LGPL-2.1+及包内例外）。`probes/default-capabilities.stdout.bin` 保存精确路径、解析路径、全SHA256和已安装版权文件/哈希：python3=`a92f0f95e883390c7256b2e441484aac06b1002dbe1d924141a77c8d82f96223`，env=`886e5fa8be716b03eeda48856e0f04493f2969fc148fb7812594ffac647fa050`，systemd-run=`dbc8b988a849d5c9d7ef2de7068a6f107021bc6c11e0d7864c73f373eef726a7`。Windows/WSL沿用既有系统组件许可；fsutil固定文件版本`10.0.26100.8115`及exe hash见 `host-probes/host-version.*`/quota process回执。没有安装或推荐未核实安装来源；可选能力需先由有权维护者登记 ENVIRONMENT 的用途/版本/许可/配置对象/验证入口，完成授权实测后才能成为工程前提。默认Qt不新增依赖。

**任何人批准/apply之前须先补齐**：由父协调者提供Code7实际Linux监督者**已冻结绝对路径、二进制/源码身份hash及固定允许argv**；当前B worker还在准备service/helper，不读取或绑定移动中的Code7源码为不可变输入。本只读stdin helper不是job监督者。还须有Code7的oom.group设置、stage前拒绝守卫/所有后代归属/取消崩溃QA，以及Windows全writer独占、无可写旁路/alias、并发先预扣、journal自计量、partial/flush失败、pending崩溃保留和reconcile证明。D20接受不补出这些实现；参数/Code7路径/hash/所选存储证明目前均**缺失**，本提案不填伪值。

后续验证入口是task7的**真实自有任务限额/归属/存储场景**：绑定新slice/service/cgroup/inode与PID/start/boot；确认共享root/system.slice控制器不变；读CPU quota/stat、memory max/swap/oom/current/peak/events和全部后代；Linux根`hardLimitVerified=true,logicalBoundVerified=true`，Windows软件根须`exclusiveWriterVerified=true,externalWritersPresent=false,aliasFree=true,logicalBoundVerified=true,hardLimitVerified=false`，带journal截点/seq/hash和实际长度、pending/reserve/复制重叠回读。超限写入、OOM、取消、bridge消失、ENOSPC/记录失败、崩溃重开必须只停止自有任务，保留partial并确认退出，不能仅凭probe/worker测试判限额就绪。启动缺身份/方法证明即blocked；运行身份/账本失效unknown，确证存储失败failed；禁止继续solver或静默回退。case内存/输出/复制估计**缺失**；32GiB、50GiB、workers≤6仅是上界。并发1、1case、solver≤1、LLM=0、block7200s、solver1800s、log64MiB、取消宽限5s均按D20原值，不推最低预留。

ENVIRONMENT有权维护者须登记本机可选systemd/cgroup及最终所选存储方法的用途、上述已有固定版本/许可、精确新自有对象/owner、Code7冻结身份、受影响验证入口和回滚范围；软件ledger必须明确标软件，不升级为FS quota。**代码/证明和提案独立审阅齐备后，精确环境写入授权才是最后一步**，不是本轮待点确认请求；安装/新工具不在本配置范围。授权后的真实创建/限额/写入/崩溃验证才可解除对应runtime阻塞，默认Qt仍无新增依赖。

未来回滚：只定位原nonce/boot/PID/start/manager cgroup身份的该service；停止其stage/采样、确认成员退出、冻结资源和partial记录；在所有唯一raw已安全保留后才由manager释放该service及新owned顶层slice，不stop/reconfigure根/system.slice，不递归chown/删除共享组、不关闭WSL。Windows账本不因停止而释放未决预扣，只按显式reconcile证明结算；存储后端未选定，不能承诺其应用/回滚。若将来选择r2保留型mount，先完成已验证导出/partial seal再只卸载精确owned mountID/namespace/root inode；不明、busy或唯一原件未保留就停并保留占用，不强卸载、不删除腾空间。当前无unit/cgroup/mount资源被创建，无回滚执行。

本轮仅这一次产品提案修订，新QA/输入/实际模型回执/最终diff-status追加在F，原22项QA及R的19项只读补充回执保留，不重跑冒充新结果、不改其捕获时标签。F核已接受D20的不可变source、原数值预算、原件/hash/调用和唯一产品文件范围；文字含义由source-based QA核对，不做镜像prose测试。gate19仍待父协调者fresh复核；不改变task7/17 live阻塞、机械交接、科学profile未批准或硬2%门。两道最终DS门仍“两关同族／未经独立复核”，第三审计disabled/reserved，整体cleanup仍NotDone，既有空目录不重试删除。

## Task25：唯一条件配置候选与有限维护交接（2026-10-24）

**PROPOSED conditional；RuntimeEnabled=false；NOT EXECUTION READY；NOT APPLY READY。** 这是独立文档后续，不是Task7重排队或继续实现。Task25首次派发19:00，4h截止23:00（均+08:00）不变；Task7原截止19:17:21.4536506不因本提案延后。当前修改根D=`C:/Users/94720/.codex/worktrees/cfd-design/数字汽车`，分支`codex/cfd-environment-followup-20261024`，基线HEAD=`9fd9ef0852fe85eafb6497f42852550e1e32a412`；唯一产品文件为本文。E25=`C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-25/repair-r1`；原Task25部分E保留，本次只使用一次harness repair。

### 25.1 已接受输入、旧方案的替代范围

以下原字节在D直接重算并快照到E25；接受范围按协调者交接及对应既有设计复核记录，本文不重新批准它们。

| 当前设计依据 | 长度 / SHA256 | 本提案使用范围 |
| --- | --- | --- |
| [Task23 持久存储提案](../../docs/design/cfd-persistent-storage-proposal.md) | 54932 bytes / `7445b272df4402c1b62226196d295af686432abef1ab7f20f39b271ccc6b5ed4` | §8.2–8.7候选2及repair-r2；§1–7的固定UID候选1仍为历史 |
| [Task24 binding/事务提案](../../docs/design/cfd-runtime-binding-proposal.md) | 34845 bytes / `7eaafbbf5519284ecaab11e88e83d3e03819b0661a921e3b636803ed350b8560` | §2保护登记、§4原deadline/安全动作、§5 continue、§6 seal；其中旧代码行号、D24-01及“23修订中”均是其冻结时点，不能外推当前B |

唯一候选为23候选2的 **fresh DynamicUser + root私有持久有限ext4镜像 + 全写者hard FSIZE + 目录上限**，接24既有binding/registry和事务路径。DesignSelected仅为条件设计选择；实际backendSelection=null，未部署、未验证限额。旧19 `User=1000`及tmpfs草案不再是可选执行回退，不保留另一套当前service配置；动态凭据与固定User不得并用。

Task7按本次协调者交接：private B短HEAD `5309868`已包含reviewed deltas，既有全集217项中214 pass、3项OS blocked，**full Task7 NOT_DONE**。这是既有软件证据的有限上下文，本轮未重跑全集、未读取移动B源码，未生成/猜测其完整commit或helper hash。已接受23/24文档内的旧软件缺陷与行号只用来定位历史问题，不再断言它们在B仍未修复；也不能从补丁或217项结果推定root manager/权限/全写者/native storage/deadline/cleanup/seal已经实现可用。待实现者另给冻结身份与实际证明后才能逐项核销缺项。

Task19/22既有工具版本、hash、许可、手册事实沿用原件，不重新盘点：systemd255（255.4-1ubuntu8.17）、util-linux2.39.3（2.39.3-9ubuntu6.6）、e2fsprogs1.47.0（1.47.0-2.4~exp1ubuntu4.1）、Linux Python3.12.3及kernel6.18.40.1-microsoft-standard-WSL2均为当次捕获。Task22 `probe.stdout.bin` SHA256=`6288808d0f9242695707c92741e8952db95ab9ee839c28c0972a0ae746b71a12`、固定stdin脚本=`5dc11beb39641b4d5ca8577278cc7e7328f84ea617c7037e42c99801ae8c9195`；各工具全hash及混合许可见23 §1/原22 §3–9，Task19手册与23 §8主源不作新研究。它们不是当前安装状态或能力重验；没有新安装命令、工具、程序或隐式依赖。

### 25.2 单一owned资源与身份方案

沿Task19的新owned顶层slice/service，仅作用本job子树；根/system.slice/shared `/non-systemd`及父兄弟控制器必须不变。CPU quota按实际workers计算，period100ms；M≤32GiB、swap.max=0、oom.group=1及全部后代覆盖仍须实现和读回证明，不能从root access或systemd-run exit0推断。沿23 §8.5的非执行参数结构，采用DynamicUser、空cap/ambient、NoNewPrivileges及既定sandbox；不复制成一套可套用的apply脚本。24的固定manager只是Task19启动helper的有界分相职责，不引入新常驻manager框架。

H为fresh、root-owned0700的持久外父目录，image保持root-owned0600、nlink=1；其实际授权父路径、dev/inode/ACL目前缺失。24拟定的`/var/lib/vehicle-cfd-owned/<runId>/payload.img`及`payload.fs`只是待冻结位置，不是已创建路径。`RootDirectory=H/controller-root`只读bootstrap，内部`/`可遍历但不可写；`BindPaths=H/fs:/job:norbind`、`ReadWritePaths=+/job`，固定解释器/Code7/库/资源保持原绝对路径的只读映射；/tmp、/var/tmp、/dev/shm、/run及DrvFs/外部服务不得成为额外写根。PrivateMounts本身不阻止传播，须冻结映射并核所有实际FD/namespace/IPC接口。

交权只按23 §8.7：专有继承控制pipe、只传指定0/1/2端点；固定只读控制器HELLO并等ready，在此之前不打开/job写FD、不建payload、不启动stage/rank。manager从system manager实读MainPID/InvocationID，持pidfd核boot、startTicks、实际UID/GID、cgroup/inode及端点归属；拒静态user/group碰撞、UID1000、旧nonce/进程复用，不能信自报PID/UID。只从已持H目录FD打开本次fresh FS根FD，核UUID/mountID/loop/backing身份；仅对此根`fchown`/`fchmod(0700)`，fstat/fsync重核后发一次ready。不得递归改owner，不改H/image/旧raw，不随HELLO提供的路径操作。

native全部supervisor/stage/rank/写helper使用同一受限动态凭据、首次写前soft=hard=f；root初始化/只读导出分别限相、预算归属明确，root绝不运行solver或代写native payload。服务退出后原cgroup、后代、所有FD/namespace/绑定入口须证明解除；旧H仍root私有。新job只映射fresh根；即使数值UID回收，也不得映射、chown或凭UID认领旧raw。只有可信reconcile按旧owner tuple只读打开旧原件；退出/归属未知保留占用，禁止启动下一job。

### 25.3 存储与聚合日志：一个总账、一次预扣

沿23 §8.3，实际N=f_files（不是-N请求或空闲inode）；P为完整image逻辑长，b为实际块字节，`d=k*1024`，要求非零有效k、d≥b且d%b=0。**全部初始目录**（含root/lost+found）必须同时size≤d及size%b=0，已有普通文件≤f；只允许已冻结的按块目录append和受FSIZE限制的增长。未知增长API、symlink/hardlink/FIFO/device/文件socket/外部FD、跨根/resize/remount/别名均须在内核/权限边界禁止，不靠事后轮询；其他落盘类型o=0须有实际禁建证明。

```text
m=max(f,d,o); L_bound=P+N*m+C_linux <= L
B <= loop.sizelimit=P
L+W <= requestedOutput <= 53687091200
W_committed + W_pending + W_unused_diagnostic_reserve <= W
```

C_linux包含外部owned目录、初始化/manager spool/控制/临时/诊断的有限清单与执行界，不能任填16MiB等算例。P及内部可见logical分别计，内部FS metadata/journal归有限B；guest块capacity不是host NTFS/VHD/COW物理quota。实际P/N/f/k/b/C_linux、有效mkfs features与配置hash、全增长过滤/程序兼容性、所有根/FD、flush链均缺失；不得将公式上界填成实际usage或把hardLimitVerified/logicalBoundVerified置true。

Windows仍为D20 `trusted_bounded_writer` / `software_logical_byte_ledger`，不是FS quota。唯一LogicalWriter在同journal先持久预扣数据、journal自身、claim、partial/final并存、manifest/receipt及reserve再写；unknown长度逐chunk预扣，副本与L中的image/raw同时收费。取消/崩溃/失败/重开不退款不归零，只有显式reconcile逐文件及原writer退出证明才能释放已证未写部分。全Windows job writer清单、独占/alias/卷file-id/外部句柄及计量证明尚缺。

聚合日志严格按23 §8.7与24 §3：从冻结requested.log_bytes、usage.log_bytes和同control.journalRef未决日志预扣得剩额R；在任何初始化helper、launcher或首个stdio前，计算有限编码清单G_manager并一次持久登记，G_native=R-G_manager，满足`已用+未决+G_manager+G_native<=requested.log_bytes<=67108864`。ready只交付同一次G_native，不重发；没有manager/native各64MiB或按rank重开、重启退款、第二账本。

manager捕获器跨初始化/root/systemd-run/控制器/查询/安全清理/导出/封存共享G_manager，native sink跨全部stage/rank/采样/helper双stream共享G_native，锁内写前计精确编码字节。marker实长在相应grant内预留；native日志按f分段且inode计N，不unlink轮换。显式`--quiet --pipe --wait`只规定路由；--quiet不是限长。native stdout/stderr只接本地sink；manager外部stdio置null、诊断走有界spool，helper接同捕获器或null，不保留journald/syslog raw副本或tee回显。6workers×2streams×8MiB=96MiB必须被聚合cap拒绝；导出原raw只计存储copy重叠，不echo成第二日志。bridge死亡本地spool及持久image仍保留。超额停止新stage，保留cap内marker/raw/pending及partial；无法证明退出为unknown，不产生COMPLETE。

### 25.4 受保护登记、原deadline及事务顺序

24 §2唯一可信registry候选为`/etc/vehicle-cfd/runtime-policy.json`，root-owned普通文件nlink=1、无symlink/group/world/ACL写权，祖先不可由非维护者替换；同打开句柄核身份/字节hash，精确匹配该run的binding/approval/evidence。它仍未安装/核验，维护者未指派。job只引用既有Artifact，`approved/verified=true`、自算hash、nonce及job JSON均无维护授权；不会新增schema、认证框架或默认批准。Windows全job writer范围和可信root/host诚实边界仍按24，不承诺对恶意管理员硬限制。

24 §4：Hstart是显式start/continue解析前起点，DH=Hstart+requested.wall_s；guest只用其单调clock。sample握手后R=DH-H1、DG=G0+R-e，传输/manager启动/ACK/导出/seal均消耗原剩额，不可在接收处now+R重开7200s或比较host/guest epoch。时钟误差e、WSL暂停/调度、manager启停含grace界及实际守卫代码/hash缺失；不任填安全秒数。Dsolve=min(GsolveStart+solverWall_s,DG-stopSealReserve)，slot先持久预扣且manager核原solver deadline ACK后才exec；host/guest/原manager三方看守同owner组，不能从systemd进程退出推断资源已空。

活动取消按首次HC固定，停止加核退出不晚于min(HC+grace,DH)，lease检测加停止加证明合计≤5s；ACK accepted只确认收请求，必须另有原invocation递归cgroup空/全部PID birth退出及线程join证明。status/preflight按24独立动作DA作只读观察，不能因旧DH过期拒绝读取，也不新建case/刷新lease/重置日志；迟到cancel只在其DA内停止/核空，记录原case超时，不追认旧run通过或继续计算/导出/full seal。封存直到S6提交锁仍检查同一cancel入口。

continue仅24 §5 C0–C4：先核父链、所有Artifact hash、父最终usage/cleanup/journal连续性与未决收费；同exclusive claim真实持句柄，生成fresh runId/nonce、generation+1及parentRunId；准备intent、同FS no-replace发布新run目录且父目录durability确认是唯一commit点。新run须fresh preflight/独立授权登记，继承真实wall/solver/CPU/output累计，准备也消耗本次原deadline；未知累计不填0或满预算。父封存记录不改，提交后崩溃不自动求解，同opId返回同child，未决reservation不退款。

完整记录仅24 §6 S0–S6：停写并最终资源读取→核原native/全部后代/线程退出→按冻结inventory完整接收并核长度/hash无漏多→Windows cleanup receipt引用实际原件→冻结control(sealing,sealRef=null)、journal截点、所有输入/原场/资源→manifest及package.partial→sealed同FS no-replace、目录同步→外部receipt hash精确manifest字节，最终读回。manifest不列自己/外部receipt；包外live journal尾账及claim/receipt仍计W，不反写冻结包形成hash环。native exit0、cancel ACK、wsl exit0、一次重读均不足；full+全部资源/退出/原件/发布能力通过才可能complete，partial不得COMPLETE。文件、目录、image/loop、WSL/VHD/NTFS/设备flush错误传播及崩溃证明尚缺，不声称断电durable。

### 25.5 有限owned candidate action manifest（未来职责，不是可执行命令）

每行都限于已接受23/24的既有路径。当前只有文档交付写者I-env25；**ENVIRONMENT writer仍unassigned**。下表owner为未来须明确登记的职责，不代表已派发或已有权限；不新增gate/框架/中央schema。所有实值/hash/代码/原生证明齐备后，由已指定维护者准备精确有限清单，环境写入授权才是最后一步；当前没有可批准apply对象，不请求配置许可。

| 顺序 / owner职责 | 有限动作与owned范围 | 必须读回 / STOP |
| --- | --- | --- |
| A0 协调者 / 冻结实现交付者 | 给出现有root启动helper、只读Code7控制器、解释器/库/程序全部固定路径/hash/允许argv、软件连接及23/24实际证明；任务号/写范围另登记 | 缺一个真实身份、ready/计量/时限/退出连接或native证明就STOP；不从B短HEAD推演hash，不修本任务外代码 |
| A1 被指定的清单维护者（当前unassigned） | 登记现有工具用途/固定版本/来源/逐包许可、精确H父目录/registry/owned slice/service及回滚范围；冻结C_linux/P/N/f/d/L/W/余量和case需求 | 同19/22原件核身份；未来当前目标读回由获权任务承担。参数、实际能力、可信边界或授权未知即STOP；不写ENV或job自批 |
| A2 获明确授权的root配置维护者 | 只初始化fresh H/image/mountpoint/有限FS与controller-root，使用23 §5/§8.5既有结构、配置锁和新owner tuple；按24维护精确registry entry | image普通/nlink1/owner/dev/ino、无既有loop，UUID/mountID/实际N/P/b/k/features及L_bound；任何别名、共享组变化、超界、舍入失败即STOP，保留原件；不得格式化设备/共享文件或装工具 |
| A3 原启动helper的受信manager / 非root控制器 | 同一原动作先预扣manager/native日志，再建新owned slice/service；核24登记/deadline及23 HELLO→单根FD→ready；之后受限native阶段 | 实际动态UID/InvocationID/PID birth/cgroup/FD/单写根、全后代CPU/memory/oom/FSIZE/filter、原DG及stop界、总日志grant；任一失败不发ready、不启动stage，按原owner停止核空 |
| A4 原OwnedSupervisor / Windows唯一writer | 在同块内执行获准case阶段、边界限额/取消/bridge故障/ENOSPC等23/24已定义的未来验收场景，最后停写/读资源/只读导出 | 全writer实测与账务、L/W副本重叠、raw完整性、所有进程/FD/线程退出及flush原件；无时间/空间/证明则partial/failed/unknown，禁止扩额/静默降workers/自动重跑 |
| A5 原host协调器 / 既有seal checker | 只按24 S0–S6及C0–C4核读取/显式continue或seal，所有receipt/manifest/journal收费 | 原件逐项hash、no-replace/父目录durability/取消最后检查；陈旧generation、缺项、发布不确定即unknown/保留claim，不覆盖原包/伪full |
| A6 原资源owner / 配置维护者 | 停止精确原invocation自有成员，核退出、保全raw/partial与账务，再释放原新service/slice和owned mount/loop | 下段回滚读回全部满足才能释放；任何busy/身份/flush/唯一raw未知即STOP并保留占用，不触共享root/system.slice或全WSL |

回滚严格沿23 §5/§8.4及24原owner流程：按nonce/run/generation、boot/InvocationID、PID birth、cgroup inode、mountID/namespace/backing dev/inode定位，先停新stage/采样并证明全部自有成员与FD退出，冻结资源/partial/journal，验证唯一raw持久保全及已计费导出；再普通卸载精确owned mount、仅detach同一backing loop并读回引用释放，最后释放该新service/slice。不得force/lazy卸载、detach-all、扫描UID/PID/名字杀进程、递归chown/删旧raw、删除pending账或关闭WSL。registry如须撤销只限本次已授权entry并保留维护前原件/hash及追加撤销回执，不整文件回滚覆盖其他run；缺旧字节/entry归属即STOP。image及原始日志不因回滚、导出或UID回收删除，未知收费留待显式reconcile。当前未创建这些资源，未执行回滚。

### 25.6 明确缺项与本次DoneClaim边界

当前缺失事实逐项为：root helper及Code7实际冻结路径/源码或binary hash/允许argv与只读依赖闭包；HELLO/ready/单根FD交权和旧UID隔离实现证明；manager/native同journal聚合日志、所有Windows/native writer/FD/filter/增长路径证明；真实H/registry安装/ACL/维护者；P/N/f/k/b/C_linux和case容量、实际CPU/memory/oom/存储硬限制；时钟e、manager启停/lease/取消含核空界、线程退出；continue一次发布/累计核验、完整接收/no-replace/seal与全链持久化及三类崩溃原件；明确环境维护授权。以上不是只差点击授权，更不由设计hash或软件测试补足。23/24的条件设计接受保留，实际证明缺失分列；本次不创建新的放行门。

冻结值不变：内存32GiB（34359738368B）、输出50GiB（53687091200B）、workers≤6、并发1、1case/solver启动≤1/LLM=0、block≤7200s、solver≤1800s、总日志64MiB（67108864B）、取消宽限≤5s；不推出最低空闲32/50GiB。B3、CFD三级网格末两级硬2%、DES-036科学profile PROPOSED/UNFROZEN、厂家/实验/profile缺失不变；标定与验证数据分离，科学状态unvalidated。SI/坐标/力矩唯一施加/能量及拒绝步原子性沿合同，本次无物理代码或科学实验。

本次仅交付此一提案的条件配置一致性、定向设计QA/原字节hash/真实diff/status及E25 REPORT/DoneClaim；19/22工具事实只复用，旧19封存E及原25部分E不回写。未执行root/WSL/安装/配置/求解器或Task7全集，不更改ENVIRONMENT/合同/schema/代码，不声称registry已安装、native capacity/all-writer/auth ready或运行完成。Task25新提案待root安排DeepSeek复核，当前**未经独立复核**；既有23/24设计接受不替代本delta审阅。后续两道DS门仍须标两关同族，第三审计disabled/reserved。到此仅一次harness修复停止，若provider429复发则如实harness-blocked并STOP，不换模、不重试派发。
