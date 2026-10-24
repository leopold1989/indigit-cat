# 可选 CFD runtime 清单更新提案（task 2）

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

## Task 19：最小解除方案调查（2026-10-24，只读，D20确认后的单次提案修订，待gate19）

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
