# Task23：Linux 持久输出容量证明提案

日期：2026-10-24。状态：**PROPOSAL ONLY；backendSelection=null / BLOCKED；未经独立复核**。

结论：有限 ext4 镜像加实际 inode 总数 N、所有内部写者共同继承的硬 RLIMIT_FSIZE=f，可在下述严格条件下推出普通文件唯一 inode 的逻辑长度和≤Nf。它不是现有配置的完整证明：固定 UID1000 的外部写者、全部增长路径、非普通文件口径、持久化链及宿主物理占用均有缺口。本次只调查这一种既有工具组合，不选择后端，不用轮询或默认回退补齐证明。此文不批准 format、loop、mount、service、cgroup 或 live CFD 操作。

## 1. 固定输入、工具与边界

工作树 D=`C:/Users/94720/.codex/worktrees/cfd-design/数字汽车`，分支 `codex/cfd-design-20261024`，起始 HEAD=`c0aa0290498bf155ff3a7c4143b80e4da4670017`。唯一产品写入为本文；证据 E23=`C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-23/`。A 为该 `cfd-a/数字汽车` 工作树，E22 为同证据父目录的 `task-22/`。没有读取 B 的移动 Task7 源码、声明其接口或修改接受合同。

依据为本树 [DES-009 §10](DES-009.md#10-cfd-task4自有作业有限执行块与可核查恢复)、[job-lifecycle D20](cfd-contract-examples/job-lifecycle.json)、A 的 `tools/cfd/environment-update-proposal.md` Task19、协调目录的 `task23-registration.json / approved-plan.md / routing-authority-current.md`。D20 接受的是设计，旧文件中 pending 标签不因本提案回写。Task19 的 CPU/内存候选继续使用新 owned slice、固定 `User=1000` supervisor；不引入动态 UID 或新框架。

E23 `source-manifest.json` 保存各原始路径、快照、长度、SHA256；关键本树原字节为：

| 输入 | SHA256 |
| --- | --- |
| DES-009.md | `0902664a57327add00223739c65c02e7b71948234c93c5dd8ba01562afd390de` |
| job-lifecycle.json | `8e657ad9d213f3b31b464e4d2957811b24510957dbe1c2ff903a14dfbcc941de` |
| ENVIRONMENT.md | `5ac9ed83996259c8d11858f91867e87182bcb40a65a2183b49d382ff725c9a56` |

Task22 [report](<C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-22/report.md>)、[receipt](<C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-22/receipt.json>)、`probe.stdout.bin`、`linux_probe.py` 均只读捕获；stdout SHA256=`6288808d0f9242695707c92741e8952db95ab9ee839c28c0972a0ae746b71a12`，probe 脚本=`5dc11beb39641b4d5ca8577278cc7e7328f84ea617c7037e42c99801ae8c9195`。工具存在不等于已获配置权限或可用硬限制。

| 固定工具 | Task22 身份 / SHA256 |
| --- | --- |
| `/usr/sbin/losetup` | util-linux 2.39.3；`44ccbcc5573aee3bd40fd3171ec368d62ba373f45263ac1d026c612ed86f0f02` |
| `/usr/sbin/mke2fs`（mkfs.ext4 同文件） | e2fsprogs 1.47.0；`07cd24ce58a410cc9cee93c55ae5ac95986df016c5907dc7a49b55389bd41ed2` |
| `/usr/bin/mount` | util-linux 2.39.3；`fde2b1540ca79ea42df942653bdfd09b9b3e3ff1d4713602bd280f754033957a` |
| `/usr/bin/umount` | 2.39.3；`186774a008ad69cf60bce6af35a850608d1c6ba410d3eca4113ea55b3a8b54d6` |
| `/usr/bin/systemd-run` | 255 / 255.4-1ubuntu8.17；`dbc8b988a849d5c9d7ef2de7068a6f107021bc6c11e0d7864c73f373eef726a7` |
| `/usr/bin/python3` | 3.12.3，本次默认 UID1000 只读调用复核版本；文件 hash 沿 Task19=`a92f0f95e883390c7256b2e441484aac06b1002dbe1d924141a77c8d82f96223`，本次未重哈希二进制 |

包为 util-linux `2.39.3-9ubuntu6.6`、e2fsprogs `1.47.0-2.4~exp1ubuntu4.1`、systemd `255.4-1ubuntu8.17`；许可详 Task22 §9 逐包 copyright 原件/hash（不能将混合许可包简写为单一许可）。Python 包/许可沿 Task19 记录。无安装或依赖变更。

## 2. 原始事实与条件推导

本次仅用固定 Windows Python3.12.6，从 D 经 stdin 调用 `wsl.exe -d Ubuntu-24.04 --cd / --exec /usr/bin/python3 -I -B -`，默认 uid/euid=1000；未改任何 rlimit 或 Linux 文件。随包主手册完整文本及 raw gz/解码 hash 保存 E23 `manuals.stdout.bin`，调用见 `manuals-receipt.json`；没有外网取文或新增二进制。以下行号均为解码 roff 行号。

| 主资料 | 支持事实；raw gz SHA256 |
| --- | --- |
| getrlimit(2)，man-pages6.7，L90–99、182–192、516–524、594–605 | soft 为内核执行值、hard 限制 soft；非特权者只能降低 hard，初始 user namespace 的 CAP_SYS_RESOURCE 可突破；RLIMIT_FSIZE 限制文件增长，SIGXFSZ / EFBIG；fork 继承、exec 保留，降低限制不撤销既有消耗。`33767820952621096e5c0e7208015526a2cbabf63f3dcca898a4e59e1b2b65c4` |
| truncate(2)，L53–65 | 扩大文件长度后空洞读零；不能据 allocated 量推出 logical。`47b8727e20a180cac834726a56d2ed05b7da1c3bd323eecde673eb8eca396405` |
| mmap(2)，L647–653、NOTES | 超过文件 EOF 的整页访问 SIGBUS；尾页不足一页的 EOF 外写不成为文件内容。映射长度不是 st_size。`8d97b9fb7bcef1065a03da3dc3ef57cdad21dd0bf86b2aebfb37e1aba2db9405` |
| fallocate(2)，DESCRIPTION / ERRORS | KEEP_SIZE 可在 EOF 后分配但不改变逻辑长度；INSERT_RANGE 等另有增长路径。本手册不足以证明所有 ext4 range/ioctl 路径都服从本机 f，须实测或源码证据后才能接纳。`500f195bb21e0dac4da425585d85e53f61cb5c09528ae42f0e0fd00eae0d8ca9` |
| statvfs(3)，L45–48；mke2fs(8) 的 -N/-i | f_files 是 inode 总数；-N 是创建请求，不作为最终容量证明。N 必须从实际 fstatvfs 读回，不能用 f_ffree、请求值或 rank 数代替。`69cf6f1602679a332441d68df69879eafe48ba2705cf017243f0b8258222c3d5` / `cc0619ad19cca580a54d0a8d6e56a063a920b2346eed77179187c7e7dd73fa01` |
| losetup(8)，L63–65、95、110 | sizelimit 限 loop 可寻址范围；find 非原子且不锁定，nooverlap 可能复用已有 loop。`d674f78979148e5864d6a90d60774703a5aca2c300d42869a9c67d57ee3979ca` |
| ext4(5)，has_journal / resize_inode / noload | journal 用于非正常关闭后的文件系统一致性，不保证最新用户字节持久；可扩容特性使 N 不天然恒定。`ba0efea00904f37f70123bbfd28321160fc1e94d1c509f8ea156487ce674c187` |
| systemd.exec(5)，LimitFSIZE 等段 | LimitFSIZE 可设置 soft:hard；权限和路径隔离需另外配置及验证。`8f8d18bb5a52d55776a76aa502446979b07d0c2df4da8fad5465b6db76c58ec1` |

**条件定理，仅限内部普通文件。** 设 R(t) 为一个不增长的 ext4 实例中所有 job 普通文件的唯一 `(device,inode)` 集合，包括尚被打开的已 unlink 文件；实际固定 inode 容量 N 有限。若初始每个文件 `0≤s_i≤f`，且每个能增长它的进程在任何写入前都有 `soft=hard≤f`、没有提升该限制的能力、全部可用增长操作确实执行该上限，也不能引入已有超长 inode，则 `|R(t)|≤N` 且逐步保持 `s_i(t)≤f`，因此：

```text
Q_regular(t) = Σ(unique ordinary inode i) st_size(i) ≤ N*f.
```

整数乘加须检查溢出（设计 QA 用 Python 任意精度整数）。N 包括系统保留 inode，因此取总数偏保守；隐藏 journal、inode table 和 superblock 不受用户 f 限制，归入镜像容量而非偷偷当作≤f 的普通输出。不同 workers 不乘 Nf：它们共享同一组 inode；若另有 FS 实例，必须另计容量和分区。

该式能容纳 sparse 文件；不能替代这些前提：

- write/pwrite/writev、append、truncate/ftruncate：先建立 hard 再 exec 首个 writer，测试到边界的 partial write 和越界失败；捕获或忽略 SIGXFSZ 不能变成额外额度。只降低 soft 不够，子进程可将 soft 恢复到旧 hard。
- mmap：共享映射可改写 EOF 内既有内容，不自行扩大 st_size；不能用此事实认可已有 `s>f` 文件。native fallocate/range/copy/ioctl/异步路径的覆盖尚缺，不宣称 mmap 或普通 write 的手册证明了它们。
- pre-existing：输入复制者、初始化 helper 也必须受限；恢复时逐文件验证 `s≤f`。降低限制不截断旧文件。禁止导入超长既有文件、跨根 rename、接收外部可写 FD 或委托非后代服务写入。
- directory/symlink/device/socket/FIFO：不是上述普通文件定理的对象。目录/FS journal 的物理块在镜像内计；不能自动把它们的 st_size 当成≤f。D20 的计量与 aliasFree 语义不变：输出仅允许已冻结类型，拒绝符号链接/设备/嵌套挂载/外部目标；目录的逻辑口径和可证额外界 D_extra **缺失**，若需纳入，必须加到下式，不能静默排除。FIFO/管道中的瞬态数据另占内存，最终日志仍受字节额度。
- hardlink 不增加 inode，唯一 inode 总长不增长；按路径求和可任意放大到目录容量允许的条目数。故 Nf 不证明“路径长度和”，也不证明 D20 aliasFree；额外 hardlink/bind alias 必须拒绝。禁止跟随 symlink 重复计量或越根，原子同身份 rename 才计一次。
- N 不得经 resize/替换 FS/第二挂载改变；检查 superblock/UUID、f_files、mount ID/namespace 和 backing inode。事后轮询发现变化不是硬阻止变化；需要权限边界使这些动作做不到。

## 3. 逻辑、镜像块和宿主物理容量分别记账

所有字节按二进制单位，1 MiB=2^20 bytes、1 GiB=2^30 bytes；不将 GiB 当十进制 GB。P 为实际 image 普通文件的固定逻辑长度，B 为 guest FS 可寻址块总字节，`B≤loop.sizelimit=P`。输入、原始输出、失败 partial、控制/journal/manifest/诊断和 temporary 均有归属。

```text
L_bound = P + N*f + C_linux + D_extra
L_bound ≤ L;  L + W ≤ requestedOutput ≤ 53687091200
W_committed + W_pending + W_unused_diagnostic_reserve ≤ W
```

P 本身是 job 自有文件，**完整长度另计**，即使 image 稀疏也不能只算已写块。内部普通文件再按 Nf 保守计入，不靠“已包在镜像里”免除 logical_file_bytes；C_linux 为 image 外 owned 控制/初始化日志/临时/备份/reserve 的有限上界（也须有执行机制），内部普通控制文件已在 Nf，不重复另加。D_extra 是前述待证明非普通文件额外逻辑界；数值缺失则整式不可通过。FS metadata、内部 ext4 journal、reserved blocks 都在 B 内，不能另建未计 external journal；Windows diagnostic reserve 在 W 内。

guest 已分配数据+metadata 块受有限 B 限制，root 使用 reserved blocks 仍受 B，**这不是按 UID 的 quota**。backing 文件数据 extent 的占用另读 `st_blocks*512`；它与 P 有宿主分配粒度取整关系，不能直接填 P 为实测值。KEEP_SIZE 预分配可在 EOF 外占块，故宿主写者也必须无法额外分配；有权限的 root/host 能重绑 loop、扩大镜像或直接写宿主其他路径。对这些行为没有硬防线时不得声称满足预算。

NTFS/WSL VHD/root ext4 的 journal、metadata、COW/快照、导出副本及存储设备开销，不在 guest B 的硬边界内。当前工具事实没有给出全宿主“physical bytes≤P”的证明；若验收要求该层硬 cap，**unsupported**。`allocatedLimit_bytes` 必须声明限额作用域，不能把 guest block capacity 填成 host physical cap。原生有限镜像可作为 allocated 约束候选，但本次 `hardLimitVerified`、`logicalBoundVerified` 均无实测，不置 true。

导出到 W 前按 D20 唯一 bounded writer 的同一 journal 预扣目标完整/逐块长度、journal 自身、partial/final 并存和 reserve；镜像及内部源仍占 L，不提前退款。另复制完整 image 要在 W 再计 P；复制内部 raw 要再计实际 raw 长度。跨根 copy+rename 不是同一文件原子 rename。Windows账本、所有外部写者独占与无 alias 证明均沿 Task19 缺项，不由本案补成已实现。guest ENOSPC、host ENOSPC、flush 失败及输出到限分列，不扩大额度、自动重试求解或删除唯一原件腾空间。

## 4. 不能忽略的反例与权限缺口

1. 固定 UID1000 外部进程没有继承 f，但能访问同 UID payload 或已有写句柄时，可 `ftruncate` 单个 sparse 文件至 `N*f+1`（在 ext4 最大文件尺寸内）。只消耗很少数据块，N 和 image 大小仍不变，逻辑界立即失效。0700 同 UID 目录、nonce 锁、CPU/memory cgroup 都不阻止这个写入。service 内路径隔离也未证明 host 同 UID 进程不能经已有 FD、`/proc/<pid>/root` 或注入访问。它不必提升受限子进程的 hard limit。
2. 初始已有 `N*f+1` 的 sparse 普通文件；给所有后代设 hard=f 后它仍超界。恢复/冻结输入必须拒绝，不能把现状强制截短伪造通过。
3. 仅设 soft=f、hard=infinity，后代将 soft 恢复无限便可超界。CAP_SYS_RESOURCE 进程更能提高 hard。privileged helper / root 初始化若写 payload，也属于写者，不能因“控制面”免预算；kernel metadata 单列 B。
4. 一个大小 f 的 inode 出现 N+1 个 hardlink 路径，路径求和=(N+1)f>Nf；文件系统 inode 总数没有增加。定理的唯一 inode 版本未被推翻，但 aliasFree 和路径账务已失败。
5. `-N n` 与最终 N 不同、在线扩容、第二个 FS/overlay/bind 输出根或 job 通过 /mnt/c、/tmp、设备、外部服务落盘，都使原来的有限对象集合失效。systemd 授权管理接口若允许重新创建无 f 的服务，也是一条旁路。

因此当前**不选择**该机制。可供后续审批的有限工况仅是：已冻结有限 input/output inventory、最大单文件 f、同时活跃 inode 数估计及余量、格式与写入程序版本已知，所有 writer 和 host 配置行为可审计并被约束。估计用于决定可运行性，硬证明仍用实际 N 而非预计文件数。若最大必需文件长为 s_max，必须 f≥s_max，实际 N 还须容纳同时文件、目录及系统 inode；即使预计实际字节很少，也可能因保守的 `P+N*s_max+C_linux+D_extra>L` 无法采用此法，不得改用预计文件数缩小硬界。并不支持任意开放输入，也不保证任意 CFD case 能在 Nf 的保守预算内运行。

保持 UID1000 是现行候选。将同 UID 外部写者全部视为可信且承诺不访问，只是**需明确批准的威胁模型假设**，不是权限硬证明；本次未采用该豁免。若无法用现有权限配置证明隔离，须另提所需最小隔离变更及授权，不能悄悄改动态 UID、安装工具或把 host/root 排除在预算之外。即使未来以可信维护者为边界，也须把其初始化/导出写入计量并禁止未预算修改；无法对任意恶意 host 管理员作硬限额保证。

## 5. 未来操作 argv 模板：缺项齐备后才可另行审批

以下是独立参数模板，**NOT EXECUTED / NOT EXECUTION READY**。不含 shell 拼接或可供当前直接运行的具体 path/nonce。原任务没有授权任何系统写入；这些操作不在本次 QA 中执行。仅使用上述已核实工具与 Python 标准库。

前置清单（每项实值/hash/权限证明目前**缺失**）：授权 Linux 持久 owned 父目录绝对路径和 owner/mode/ACL；fresh job/run/generation/nonce；image、mountpoint 的 device/inode/nlink、UUID、P/b/N_request、f、C_linux/D_extra/L/W/reserve；case 文件数/单文件/复制估计；Code7 supervisor 与 stages 固定绝对路径/hash/argv；全部 writer/FD/namespace/host 管理接口隔离；crash retention 的 storage/flush 保证；维护者授权记录。Task7 活跃写者应待其冻结交接，不读取移动源填空。

1. **只针对新 owned 普通文件初始化**。未来维护者经 Python 以已打开父目录 FD 做 `O_CREAT|O_EXCL|O_NOFOLLOW`、0600 创建 image；fstat 确认 S_ISREG、nlink=1、确切 owner/dev/ino，所有祖先不受 worker 改名；不是 raw block/char disk，不复用现有文件/UUID、symlink 或 hardlink。Python `fcntl.flock` 持有独占配置锁并保存 owner receipt，`ftruncate(fd,P)` / `os.posix_fallocate(fd,0,P)` 仅在 P 已预扣且具体 case 必需时进行，失败保留诊断并停止；不预分配最大50GiB。初始化进程使用独立有限 image cap P，不能套内部 f 后假定大 image 能创建，也不能授权无限 root 写入。

2. **文件格式化模板**：

```text
[/usr/sbin/mke2fs, -t, ext4, -F, -b, <block_bytes>, -N, <N_request>,
 -m, 0, -U, <fresh_filesystem_uuid>,
 -E, nodiscard,lazy_itable_init=0,lazy_journal_init=0,
 <owned_regular_image_absolute_path>, <P_div_block_bytes>]
```

单次 `-F` 仅限上一步保持同 inode 的全新普通文件，不允许 `-FF`、设备路径或外部 journal。显式固定并哈希 `/etc/mke2fs.conf` 的有效 feature/profile 设置，要求内部 has_journal、无外部设备；当前配置/hash **缺失**。P 整除 block size，并验证输出 FS 块计数、特性、UUID 和 N；任何 mkfs 默认/舍入偏差先重算预算，不扩大 L。示例 `-m 0` 只避免默认 root reserve 影响可用空间，不是硬 cap，也不免 metadata 开销。

3. **受控 loop 与挂载模板**：

```text
[/usr/sbin/losetup, --find, --show, --nooverlap, --offset, 0,
 --sizelimit, <P_bytes>, --sector-size, 512, <same_owned_image>]
[/usr/bin/mount, -t, ext4, -o, rw,nosuid,nodev,noexec,data=ordered,nodiscard,
 <exact_returned_owned_loop>, <fresh_owned_mountpoint>]
```

先查该 image 无任何既有 loop 绑定、持配置锁，再核返回 loop 的 backing dev/inode、offset/size/sector/rdev。nooverlap 复用结果不能当新所有权；身份不符即停止。挂载源只允许刚验证绑定本 image 的 loop，不能传任意 raw disk。记录 mount ID/namespace、FS UUID/statvfs、实际 `N=f_files`、B、flags；重新计算 P+Nf+C_linux+D_extra。启动前所有 ordinary input/控制文件也核≤f。只读/写根的准确映射及 UID1000 安全访问机制尚缺；同 UID 外部进程并不因这些命令被隔离。

4. **Task19 service 的待评审增量参数**（原 CPU/memory/new-slice 模板继续沿 Task19，不重复定义新启动 API）：

```text
--property=User=1000
--property=LimitFSIZE=<f_bytes>:<f_bytes>
--property=NoNewPrivileges=yes
--property=CapabilityBoundingSet=
--property=ProtectSystem=strict
--property=ReadWritePaths=<exact_owned_payload_and_required_control_paths>
```

每行一个 argv；参数展开和 systemd 实际回读另验。不是仅加这些参数就获证明：所有 child/ranks/helper 的 soft/hard、实际身份/可写路径/FD/IPC 服务/提权入口均需拒绝旁路；设限必须先于任何 native 输出。Python 可用 `resource.setrlimit(RLIMIT_FSIZE,(f,f))` 并读回，但不替代 system manager/后代证据。namespace/cgroup 与现有 Delegate 的兼容、oom.group 设置沿 Task19 尚缺，不改变其他组。cgroup CPU/memory 限制与存储证明分开。

5. **保留/回滚模板**：停止新 stages→确认原 boot/startTicks/nonce/manager identity 的全部 writer/FD 退出→flush 数据、目录和 image 并冻结 partial 清单→普通卸载精确 owned mount→只分离同一 backing inode 的 loop。

```text
[/usr/bin/umount, <exact_owned_mountpoint>]
[/usr/sbin/losetup, --detach, <exact_owned_loop>]
```

没有 `-f/-l`、detach-all、重映射或删除。losetup 手册说明 detach 可能延迟销毁，exit0 不等于引用释放；须重查绑定/挂载/FD 归属。busy/身份未知即保留并标 unknown。image、journal、唯一 raw 均继续存在并计费；不格式化旧 image、不做全局 shutdown。只有已授权且完整验证原件保留/删除身份与实际释放后才可结账；重开先只读核身份和连续 journal，不自动 replay/mount 修复或续 solver。若 recovery 需要尚未核实的 repair 工具，明确 blocked，不能暗加 e2fsck 为依赖。

## 6. 崩溃保留与实际证明计划

持久 image 选址不得是 tmpfs、/run、被 PrivateTmp/service 生命周期清理的目录或唯一易失原件。bridge 死亡时 Linux deadline/lease 仍按 DES-009 管理；bridge 退出不证明 Linux 退出。service/supervisor 崩溃保留 image 和 ledger 未决占用；机器/WSL 重启后 boot 身份变化，先 unknown，核对旧原件，不能仅因 journal 存在报 complete。

ext4 journal 的一致性不等于 data durability。已承诺保留的 raw 要有文件与父目录 fsync、image/backing 的持久化、WSL/宿主 flush 传播和错误处理证据；未 flush 的尾部可丢失，不能宣称零损失。现有手册不足以证明断电后整条存储栈保持已确认字节。禁止用 tmpfs 作为唯一 crash-persistent 原始根，也不能靠晚些导出“将来补保留”。

下列均为**数学/文档推演的期望**，不是生产写盘输出。E23 `design-qa.json` 仅核整数公式与反例。令 MiB=2^20，例 A：P=64MiB，实际 N=128，f=8MiB，C_linux=16MiB，**假设已另证 D_extra=0**，L=1152MiB，W=128MiB，requested=1280MiB；这些是 assumed 设计数值，不是本机容量、ext4 创建结果或真实 case 参数。

| ID / 判据 | 独立期望与未来真实 QA（本次未执行） |
| --- | --- |
| Q1 基本界 | Nf=1024MiB；L_bound=1104MiB≤1152MiB；L+W=1280MiB。D_extra 未证时仍不准入，算术通过不豁免缺口 |
| Q2 sparse | 合规单文件 st_size=8MiB 计8MiB，即使仅写一个小块；超 f 的稀疏 ftruncate/write 应失败且不得越过 f；核长度和实际 allocated 分开 |
| Q3 pre-existing | 单文件初始 `Nf+1`=1073741825 bytes 直接破坏界；设限不退款/不截断，preflight 拒绝 |
| Q4 hard/reset/inheritance | soft-only 可被恢复反例成立；真实 hard=f 的 fork/exec/ranks 改大应 EPERM、soft≤hard，SIGXFSZ 被捕获时仍无超长；setuid/cap/外部服务旁路必须失败 |
| Q5 alias | 大小f文件129个路径=1032MiB>Nf；unique 仍8MiB。真实 hardlink/symlink/bind/跨根 rename/传入FD分别拒绝，不通过重复路径扫描“校正” |
| Q6 N 舍入 | 请求128但实际假设N=144：P+Nf+C=1232MiB>L，应拒绝；真实 mkfs 读回 N，不强求144是其输出 |
| Q7 export duplicate | W 中已用16MiB、未用诊断reserve8MiB，最多再104MiB（尚须容纳新journal编码）；完整1024MiB raw导出不可启动。复制64MiB image 后上界占88MiB，源P与内部raw仍计L |
| Q8 outside writer | 非后代 UID1000、无 f 的进程将一个文件 sparse 增至Nf+1即可反证；真实隔离必须使该操作不可达，不能只记录它发生后停止 |
| Q9 growth/nonregular | 实际 N、image/loop大小、mount/UUID不得改变；目录/非普通内容须有 D_extra 证明；KEEP_SIZE、INSERT_RANGE、copy/异步增长路径分别测 allocated 与 logical，未证路径不能准入 |
| Q10 bridge/service crash | 分别杀 owned bridge、supervisor/service，核 deadline停止自有阶段、原件与pending占用保留、非本job存活；无有效seal不complete。不删除 image，不自动重启 solver |
| Q11 machine crash | 另获授权后只在可损失的 owned fixture/受控机器测试重启或断电；比较已 fsync checkpoint 的长度/hash、partial seal、boot变更与journal恢复。不能为本次调查关闭共享WSL；当前 NOT-RUN / durability gap |
| Q12 capacity failure | 硬写满guest块/inode、host ENOSPC、flush/导出失败都保留partial，拒绝增长不增cap；CPU/memory/OOM/cancel另验，不把存储满当迭代收敛 |

实际 proof QA 必须先绑定全部工具/配置/Code7 hash 和 owned 新 fixture 身份，覆盖上述允许增长操作、限制复位、既有文件、alias/escape、写满及三种 crash；记录 argv/原始stdio/exit/长度/hash/statvfs/allocated/namespace/后代身份/前后限额。只有完整证据和独立门才可能把 Linux 现行方法 `verified_native_hard_limit` 的硬限制与逻辑证明同时置 true；本案不产生此值。preflight 缺证明按既有 blocked/3；确定存储失败 failed/5；归属或账务未知 unknown/8；限时/到额状态仍依 D20，不新增退出码/schema。

## 7. 接口、科学边界与停止条件

只使用现有 policy storageEnforcement/rootPartitions、limits.disk、usage 与 Artifact/journalRef/hash 通道承载将来的证明；不添加 job2 顶层字段、不改变 D20 Windows `trusted_bounded_writer` / `software_logical_byte_ledger`。证据附件可解释 N/f/P/B/extent_scope 与前提，不把公式上界填为实际 usage；未知量 null+reason / 缺失。Linux 仍要求 hardLimitVerified 与 logicalBoundVerified 的真实证明，allocated 和 logical 字段不能混写。

预算全部不变：32GiB内存、50GiB输出、≤6workers、并发1；1 case、solver启动≤1、LLM=0、block≤7200s、solver≤1800s、日志≤64MiB、取消宽限5s。实际请求和 case 估计缺失，不推出最低空闲32/50GiB，也不通过后续块重置账务。本文 QA 是设计算术，无 solver/model 调用。

物理/数值审计的本次影响为零：内部SI，右手Z上/车体X前Y左，力N/矩N·m；地图参考点转CG的 `M_CG=M_ref+r×F`、唯一施加者和功 `F·v+M·ω` 原合同不变；逆风/耗散方向不可由存储状态修正。存储失败不提交新气动样本，也不改变接受步、拒绝步燃料/热/能量原子记账。积分器、刚性/CFL、线性求解及接触/轮胎载荷/滑移有效域不变；越气动图谱域仍拒绝，不因文件可读就算科学有效。降阶交互、多体后端、离线 steady CFD 和回放各保留原义，无实时CFD/双向耦合或新机械实现声明。

后续若产物进入物理链，仍使用既定解析坐标/力矩/功核验（归一化≤1e-10）、封闭系统10s能漂≤0.1%、h/h2/h4末两级≤1%、CFD三级网格关键系数末两级≤2%及独立实验holdout；本次均未运行。B3、DES-036科学profile的 PROPOSED/UNFROZEN 状态、实验/厂家缺失数据和分离标定验证要求不动，工程存储测试不构成任何科学通过。

**剩余缺项**：固定UID1000全写者隔离；native所有增长路径覆盖；目录等logical口径/界；实际P/N/f和配置/权限/hash；guest-cap与宿主physical-cap适用范围；持久化链与三类crash实证；Code7冻结接口/CPU-memory先决项；Windows ledger独占/导出实际证明。任一缺失均维持原运行阻塞。不继续扩大研究、实现代码或请求 live 授权。

登记要求模型为 `gpt-6.1-sol / high`；本次当前会话直接完成，未委派。工具未暴露独立运行时 selected-model/high 回执，故实际 selected model/effort 的外部核验为**缺失**，不能拿角色卡替代。后续由 DeepSeek V4 Flash/high 对本提案与原件作跨家族设计门；最终两道DS门按路由继续标“两关同族／未经独立复核”，第三审计 disabled/reserved。本次有限 DoneClaim 仅为“指定提案、来源快照和设计判据已交付”，不包含后端选择、实现完成、环境可用、live proof、科学准入或独立审查通过。


## 8. Task23 refinement-r1：第二候选的有条件选定（2026-10-24，追加，不改历史）

**DesignSelected(PROPOSED conditional)=候选2；RuntimeEnabled=false；NOT EXECUTION READY；未经独立复核。** 本节是唯一新增候选，限定为 systemd255 的 fresh DynamicUser + 私有持久 ext4 + max_dir_size_kb + 全写者 hard RLIMIT_FSIZE。它补充并在设计选择上取代本文开头及§4/§7的“本次不选择”结论；那些原字节仍是候选1的历史结论。Task19 的固定 User=1000 方案仍历史 blocked；本节是需要 **superseding Task19 proposal 及有权人配置授权** 的 PROPOSED CHANGE，未代替其生效，也不是物理/预算门槛修订。未来授权和live实证缺失不妨碍提出有条件设计选择，不能据此填 verified 或执行。

### 8.1 输入与主资料：事实、假设及本轮范围

同文件所有权已由本次用户指令和 task23-refinement-registration.json 转移；旧actor Appcompleted/notLoaded、nativeNOT_FOUND按用户及父登记记录，不声称本轮重新探活。首次写入前记录 refinement-r1/ownership-transfer.json；source-before.md逐字节等于父冻结原稿，26993 bytes / SHA256 `555c88e28ff3147ff79bef7b9adfb13bb700ff6a55e9f6c3ac661deb4bda2061`。旧E23 report/receipt/manifest/source hashes保留；本节及新证据仅supersede旧“未选后端”交接，不覆写旧结论。

已核全文包的相关段落：E23/man5-systemd.exec.5.gz.txt L782–827（动态身份/复用/IPC/临时目录警告）、883–978（cap/NNP及外部服务例外）、1523–1562/1893–1968（namespace与传播例外）、1722–1737（private持久父目录）；ext4(5) L686–692；getrlimit(2) L90–99/182–192/594–607。新增随包 fsync(2)、sync(2)、systemd.kill(5) 完整原件与hash在 refinement-r1，经默认WSL UID/EUID1000只读stdin取得；当前kernel=`6.18.40.1-microsoft-standard-WSL2`，systemd包仍255.4-1ubuntu8.17，不拿旧5.x内核假说代替。

ext4手册未解释取整/零值，故只补两份主源：[Linux stable v6.18.40 namei.c](https://raw.githubusercontent.com/gregkh/linux/v6.18.40/fs/ext4/namei.c) L50–81按 `i_size >> 10` 检查目录增长，非零才检查，每次追加一块；[同版 super.c](https://raw.githubusercontent.com/gregkh/linux/v6.18.40/fs/ext4/super.c) 的u32解析、赋值及show_options段支持挂载值读回。完整源码及来源hash已捕获；这不是WSL发行补丁与该tag逐字节相同的证明，其对应构建核验和实际边界验证仍缺失。

### 8.2 身份、根目录、写者和回收边界

DynamicUser在活动期只给一个动态用户分配某UID/GID（61184…65519），停止后可复用；它不保证“历史永不重用”或同名静态用户不存在。未来须fresh唯一unit名、拒绝同名静态user/group及已有UID进程/权限冲突，实际UID≠1000，并核无静态/外部凭据冒用。所有supervisor、stage、rank、文件写入helper必须同一受限动态凭据及soft=hard=f；不能只给solver设限。CAP全集/ambient清空、NoNewPrivileges、禁止提权命令前缀、禁止非后代manager/cron/IPC代写；NNP并不约束代写服务。

root、system manager和Windows宿主配置维护者属于明确的可信配置边界（assumed，需未来授权确认）；他们可突破任何本方案权限，故不承诺对恶意root/host硬限额。可信不免账务：初始化/目录/日志/导出操作也必须有有限归属及预算。UID1000仅为外部调用者/桥接者，不能写payload/image、持有其可写FD、ptrace动态UID或用system-manager授权代写；不把“同UID目录0700”当隔离证据。

**F2选定单根FD交权**，完整时序见§8.7。H是本job fresh root-owned0700持久外父目录，H/image保持root-owned0600、nlink=1；H/fs是已核guest挂载根。可信Task19启动helper（manager）在初始化预算内准备root-owned只读H/controller-root，内部`/`可遍历0755但不可写。system manager先设置`RootDirectory=H/controller-root`、`WorkingDirectory=/`、`BindPaths=H/fs:/job:norbind`、`ReadWritePaths=+/job`；guest根仍root-owned0700。解释器/Code7源码/库及安装依赖按caller冻结清单以`BindReadOnlyPaths=<host>:<原固定绝对路径>:norbind`放入该root，保持固定源码路径，不能把源码根当写根。额外`ReadOnlyPaths=+/tmp +/var/tmp +/dev/shm +/run`且预建这些路径，不映射旧H、host日志/manager socket或共享可写目录；native文件写根唯一为/job，自有cgroup控制接口沿Task19另列而非存储根。固定只读控制器先HELLO等待，manager核实际内核身份、只对fresh guest根FD fchown/fchmod至动态UID/GID与0700并回读后才ready、才允许首写。UID在chroot后的`/`到`/job`遍历不经过宿主H；外部UID1000仍不能遍历H/image。此处路径的`+`仅表示相对RootDirectory，绝不使用Exec命令的提权前缀。DynamicUser+BindPaths的手册警告由该单根/FD/退出不重映射约束处理，不把DynamicUser本身当充分条件。

固定Code7源码/解释器/库/安装资源保留**原固定绝对路径的只读/执行映射**，不是输出根；其所有者、祖先不可写、全hash及依赖闭包由caller提供冻结身份。输入case先校验快照/checksum/类型/字典白名单，再只读呈现；复制到job的快照照计预算。写根仅一个有限ext4实例内的payload、tmp、原始日志和控制文件；PrivateTmp自动临时区不承载任何唯一raw。额外/tmp、/var/tmp、/dev/shm、/run、DrvFs、设备、可写source树及网络/IPC代写通道必须不可写或不可达；匿名内存/有限管道只作同M内传输，不作唯一原件。

PrivateMounts不阻止host→unit传播，ProtectSystem也有API FS/后建子挂载例外；因此可信配置者须冻结映射树，禁止后续传播新增写根，实际mountinfo/FD表核验。单job委派控制接口仅作用于既有Task19自有slice/service子树，不能由native迁移到无限额外部组；CPU/memory/oom/全部后代证明仍沿原缺项，不在本节重做服务架构。

服务退出不删除image/payload，禁止把唯一raw放RuntimeDirectory或会自动清理的/tmp；native不得unlink/rename替换唯一raw或按purge策略删除它，限制/受信固定程序与输入必须证实这一点。停止后先确认全部进程/FD退出，撤销所有旧guest映射与访问入口，root父目录继续0700。新job即使复用旧UID也只映射自己的fresh根，无权遍历旧父目录；不将旧根重新chown/映射给新job，不按UID搜索后递归改权限。恢复只能由可信reconcile按旧owner tuple读取旧image，不能凭UID复用认领；未知归属保留unknown和占用。

### 8.3 逻辑与allocated数学：目录及其他类型不漏计

设b为实际块字节、k为有效max_dir_size_kb：要求 `0<k<=2^32-1, k*1024>=b, (k*1024)%b=0`，令 `d=k*1024` bytes。**全部初始guest目录（含root/lost+found/输入已有目录）必须同时满足 `0<=i_size<=d` 与 `i_size % b == 0`，否则preflight拒绝**。只核k/d对齐不足：d=1048576、b=4096、i=1048064时，i>>10=1023<1024允许追加，结果1052160>d；此负例启动前必须拒绝。初始目录不因fresh标记获豁免。无inline_data的允许新建目录从i_size=0通过ext4_append增加b（既有kernel快照ext4_init_new_dir L2964–2984、ext4_append L53–87）；目录增长仅允许该按块append，禁止直接目录改长/设备改写/非准入恢复导入。若s、d均为b的整数倍且s<=d，可append时s<d即s<=d-b，故s+b<=d且模b仍为0；新建0→b也满足b<=d。归纳保证全体目录始终块对齐且≤d，再用于Nm；首次挂载和每次pre-existing/reconcile都检查全体。内核限制的是逻辑i_size，0跳过限制；非对齐k的旧8192>5120反例仍拒绝。

必须读回本job精确mount的有效非零k（mountinfo/mount options；缺省省略不能解释成已限）、b、UUID、mountID、backing dev/inode、P和实际 `N=f_files`，冻结不再resize/换FS/附加新实例。采用无inline_data、无加密/外部journal的已核feature集合；全部初始目录同时核`i_size<=d && i_size%b==0`，已有超长/非对齐目录不因挂载该选项修正。-N只是请求，实际N舍入后重算，不用空闲inode数或预估活跃文件数代替。

普通文件初始≤f且全部允许增长操作继承hard=f；目录≤d。**本候选允许的其他落盘类型为空，o=0只在内核强制禁建生效时成立**：禁止symlink/symlinkat、link/linkat、mknod/mknodat（含FIFO）、文件系统socket创建及外部FD/跨根引入；不是扫描后再忽略其字节。需x86-64 native ABI seccomp/地址族限制和实际拒绝证据；已有symlink/特殊/alias输入直接拒绝，不跟随。若真实工具必须创建这些类型，本候选对该请求不适用，不能把o继续填0。

有限同一时刻所有guest可见job inode（含已unlink但仍打开者）数≤N，按唯一(dev,inode)计；本候选进一步禁止raw unlink/alias以满足保留与D20 aliasFree。于是 `Q_visible=Σ st_size≤N*max(f,d,o)`，不另加Nf+Nd，也不乘workers。内部FS保留journal inode、inode table、bitmap、superblock、extent/xattr元数据均由固定guest块容量B覆盖，不当成受f约束的job普通文件。若把隐藏journal通过文件路径暴露为job输出，就必须另计并拒绝未证明上界。

```text
m = max(f, d, o);  L_bound = P + N*m + C_linux <= L
B <= loop.sizelimit = P;  L + W <= requestedOutput <= 53687091200
W_committed + W_pending + W_unused_diagnostic_reserve <= W
```

P仍是backing文件完整逻辑长度；guest可见目录已在Nm，故候选2不再留无界D_extra。C_linux包含镜像外本job父/挂载目录等逻辑长度、初始化/管理日志/manifest/临时/诊断的有限上界，外部固定对象清单与唯一受信helper须先证明这个上界，不能填任意常数；共享OS源文件非本job所有不重复计，复制后计。内部FS metadata/journal只在B的allocated边界内；P、可见logical、allocated观测分别记账。宿主NTFS/VHD/COW/共享元数据的物理总占用仍不由P硬封顶：只选择**guest有限块capacity作用域**，不宣称全宿主physical quota；原D20逻辑口径不变。

普通文件允许的增长API清单必须冻结：标准write/pwrite/writev及truncate/ftruncate的FSIZE语义依据getrlimit，mmap不延长EOF；fallocate/range、copy_file_range、sendfile/splice、AIO/io_uring、可写设备/ioctl等未覆盖路径在本候选中默认禁用，不能留可用而仅等将来测试。全部file-growth调用及fork/exec/ranks在首次写前受限，无CAP_SYS_RESOURCE/提权/外部代理；本机实际filter/完整native兼容性仍待proof，不能仅凭手册把logicalBoundVerified置true。native不能改变N/P/k、remount/resize、创建别名或经另一FS写出。

预存在超f普通文件、超d目录、坏checksum、超长sparse、未知类型/别名立即拒绝，设限不退款、不截短。P较大时初始化backing有自己有限hard=P与阶段预算，不把f套给image创建；后续只有loop能在固定P范围内写数据，无host KEEP_SIZE越EOF预分配/扩容。可信root初始化期间不得把新raw写入无界区；stage启动前冻结并核所有初始内容，失败保留诊断、不扩N/P/L。参数P/N/f/k/b/C_linux、实际case大小/文件数/兼容性及宿主extent观测当前均**缺失**。

### 8.4 凭据分相、导出及持久化

相位为有界初始化→受限native→停写/核退出→只读导出/封存。初始化root只配置fresh owned对象，日志/辅助写入计C_linux/W，不能把root helper当无限writer；native阶段root不代写payload。导出helper由可信维护者凭旧owner tuple开**只读**guest句柄，无native写权限/外部可写FD，目的端只走既有Windows唯一bounded writer及同一journal；各helper实际身份、句柄、限额、phase argv/hash和wall/log/内存峰值纳入同一job，仍共用7200s/64MiB/M，不能另开无限相位。

导出时L中的image及raw不退款，W先预扣副本全长、partial/final并存、journal/receipt自身和reserve；复制image再占P，复制raw再占其实际长度。未知长度分块先预扣，时间/空间不足保留唯一源与pending，不删除唯一raw换空间。原50GiB总上界及L+W关系不变，hostexport overlap不因分相消失。

bridge死亡不移除持久根；service死亡只释放namespace/进程，不删除H内image。native原始stdout/stderr由OwnedSupervisor先有界留存guest；manager/control/helper流留存H内有限C_linux spool，均不依赖Windows bridge存活。§8.7明确选择`--quiet --pipe --wait`的专有FD路由且无journald raw副本，以及全job一次性G_native/G_manager日志分区，总计仍≤64MiB；不能用每文件f代替聚合cap。manager停止/超时只针对同owner的control-group并核全部成员退出，取消宽限仍5s；不能把已unlink而仅打开的inode当可恢复raw，也不能只导出summary后删除原场。

fsync(2) L53–74要求文件同步及目录项另行fsync；syncfs只覆盖指定FS。未来须停写→逐原件/日志flush、fsync并重读length/hash→同步guest目录及FS→验证loop到backing的flush传播，必要的image/父目录同步→只读导出到W→目标文件及目录持久同步、精确hash→原D20 precommit/外部seal顺序。guest journal提供一致性不等于最新字节durable；WSL/VHD/NTFS/设备flush链的能力/错误传播/实际崩溃验证**缺失**。file fsync或重读成功不能单独证明全链。

机器崩溃时仅对已完成且证明flush链的checkpoint作durable声明；崩溃前最新未flush字节可能丢失，partial/journal断尾无有效seal一律unknown，不伪称最新输出完整持久。无法在7200s内flush/导出/确认退出则保留partial与占用并按D20失败/超时/unknown，不延时、不自动重启solver。bridge/service退出保留测试与机器断电durability测试分开，不在本轮执行。

### 8.5 未来固定argv结构与精确proof缺项（仅结构，不可直接执行）

沿§5已核mke2fs/losetup/mount结构，增量为 `mount -o <既定flags>,max_dir_size_kb=<非零块对齐k>`；无inline_data/加密/外部journal的feature实值须冻结。下面每项是一独立argv，空cap赋值是有意清空；不是完整unit、允许syscall全集或获准配置，不提供可套用的真实路径/nonce：

```text
[/usr/bin/systemd-run, --system, --no-ask-password, --quiet, --pipe, --wait,
 --expand-environment=no, --unit=<fresh_job_unit>, --slice=<Task19_owned_fresh_slice>,
 --property=Type=exec, --property=DynamicUser=yes,
 --property=CapabilityBoundingSet=, --property=AmbientCapabilities=,
 --property=NoNewPrivileges=yes, --property=ProtectSystem=strict,
 --property=PrivateMounts=yes, --property=PrivateDevices=yes,
 --property=PrivateNetwork=yes, --property=RestrictNamespaces=yes,
 --property=SystemCallArchitectures=native,
 --property=LimitFSIZE=<f_bytes>:<f_bytes>, --property=LimitCORE=0,
 --property=KillMode=control-group, --property=TimeoutStopSec=5s,
 <Task19_CPU_memory_oom_budget_properties_with_dynamic_credential_revision>,
 --property=RootDirectory=<H/controller-root>, --property=WorkingDirectory=/,
 --property=BindPaths=<H/fs>:/job:norbind, --property=ReadWritePaths=+/job,
 --property=BindReadOnlyPaths=<frozen_host_source>:<same_absolute_source_path>:norbind,
 <same_RO_bind_pattern_for_each_fixed_interpreter_library_and_runtime_resource>,
 --property=ReadOnlyPaths=+/tmp +/var/tmp +/dev/shm +/run,
 <frozen_native_syscall_allowlist_and_type_creation_denials>,
 <fixed_absolute_Python>, -I, -B, <fixed_Code7_controller_and_existing_argv>]
```

不能保留 `User=1000` 与DynamicUser并列再称freshUID；不指定可碰撞静态User/Group，不用Exec“+”绕限制。RootDirectory内只读bootstrap、/job单根FD交权及ready门已按§8.2/§8.7选定，不再以未知ownership映射占位。所有模板property值（含空格路径列表）各自是一个argv，真实路径、不可改祖先与RO依赖闭包由caller冻结。socket族限制仍须处理socketpair/继承socket例外，外部coredump代理不得写出；不支持sandbox、MPI IPC冲突或过滤未生效均启动前拒绝，不静默关保护/降ranks。

接口只用已接受DES-009 §10/D20的job2 Artifacts、owner tuple、policy.storageEnforcement/rootPartitions、limits.disk.writerIdentityRef/journalRef和usage.storageProofRefs。caller须在既有input Artifact/固定调用合同交付Code7绝对路径/hash/允许argv、只读source依赖、job/run/generation+nonce及root身份，不新造身份API、第二schema或重复账本；动态凭据/mapping/proof明细作为被hash引用的原件。B/Source7 recovery writer活跃，本轮不读移动code、不改其API；缺冻结身份就缺失。Linux hardLimitVerified/logicalBoundVerified保持无实证，不把上界当实际usage；runtime仍false。

| 独立验收项（未来，不在本轮执行） | 可测判据及必须原件 |
| --- | --- |
| 身份/隔离/回收 | 核HELLO→实际MainPID/birth/boot/cgroup/InvocationID→单fresh根FD交权→ready→首写；伪HELLO/旧PID、nonce或FS/交权前写/外部UID1000写均拒绝；只改根inode、不改H/image/旧raw；退出FD及namespace清零后同UID新job不能读旧raw |
| 目录/文件/inode | 实际k/b/N/P/UUID回读；ALL初始目录同时≤d且模b=0，1048064→1052160反例须preflight拒绝；允许mkdir/append保持模b=0及≤d；普通/sparse≤f、fork/exec不能提高hard |
| 类型/增长/逃逸 | symlink/hardlink/FIFO/device/文件socket/外来FD/resize/remount及每个未准入growth API实际拒绝；全部实际native允许growth逐项边界测，不能用一次write成功覆盖全部；读取源码tag不足以替代本机证明 |
| 账务/导出 | Nm包含目录，P/C_linux/W独立，pending/journal/reserve及双副本并存计量；--quiet/--pipe的0/1/2 FD无journald raw；多rank双stream及manager/helper共享日志grant，96MiB负例与manager额外copy/回显/逃逸均不得越64MiB；超限cap内marker、partial非COMPLETE |
| 三类退出/崩溃 | 分别终止owned bridge/service后unique raw和原场不丢；另获权机器崩溃仅验证已同步checkpoint，未同步最新partial不能被误报durable/complete；另一个非本job进程存活 |
| 来源/预算/科学 | caller冻结身份/hash、可信root配置范围、全部helper与相位实测；仍1case/1solver/0LLM/并发1、7200/1800s、log64MiB、≤6workers、M≤32GiB、output≤50GiB、cancel5s |

### 8.6 本轮有界QA、科学边界与停止

本轮只作独立整数算术及主源分析：假设算例P=64MiB,N=128,f=8MiB,d=1MiB,o=0,C_linux=16MiB时，L_bound=1104MiB≤L=1152MiB；W=128MiB，L+W=1280MiB。它们是assumed算术夹具，不是mkfs产物/实际case参数。另核目录主导、非对齐取整、零值、N舍入拒绝、导出重叠和超长既有文件反例。精确脚本/结果、source-before/after hash、真实diff/status、旧E23保全及append-only DoneClaim supplement在refinement-r1；不是native/resource/crash测试。

单位/坐标/力矩/能量及模型有效域审计沿§7不变：SI、右手Z上X前Y左，N/N·m，M_CG=M_ref+r×F及唯一施加者，功率F·v+M·ω和耗散符号；拒绝步不提交能量/燃油/热，存储失败不产生新物理接受样本。积分器/刚性/CFL/线性残差、气动域及轮胎/接触载荷滑移域不变；降阶交互、多体、离线CFD与回放不互相替代。解析位置/速度≤0.1%、坐标力矩数学≤1e-10、封闭系统10s能漂≤0.1%、h/h2/h4末两级≤1%、CFD三级网格末两级≤2%及独立实验holdout仍按冻结合同；本轮均NOT-RUN，实验/厂家缺失仍缺失。B3及DES-036 profile PROPOSED/UNFROZEN不变。

有限结论：候选2在上述显式可信配置/单根/全写者/类型与增长限制前提下有闭合容量与访问隔离设计，故选为PROPOSED conditional；缺实值、部署证明和授权不抹成泛化“设计blocked”，也不变成可运行。固定UID1000候选1仍不可用；root/host恶意突破或任一明确前提失败不在此条件定理内，须报告失效而非声称全域安全。此为一次追加交付，后续fresh DeepSeek门审阅两个单元；本轮不自审通过、不继续研究/实现/创建任务，不申请配置许可。


### 8.7 repair-r2：仅F1–F4的选定交接与日志修正

首DS门`TASK23-DESIGN-CONDITIONAL-F1-F4`的needs-fix及verification/review保持不可变；本修正文案不自称gate confirmed、不重置Task23首次派发/累计计数。候选2仍DesignSelected(PROPOSED conditional)、RuntimeEnabled=false，待NEW DS delta门及用户23 superseding19决定；F5–F8实值/运行证明/配置授权缺失继续分列，不等于设计已运行，也不拿未来授权缺失否决条件设计。

**F2唯一交权时序**：复用Task19可信有界启动helper为manager，不新建manager框架。manager仅在本job初始化预算内准备H/image、H/fs及只读controller-root；启动固定只读Code7控制器（-I -B禁pycache），在既有OwnedSupervisor启动native前发一次有界HELLO并等待ownership-ready，此时不打开/job写句柄、不创建payload、不启动stage/rank。manager为fresh unit独占创建继承stdin/stdout管道，只传指定0/1/2端点、close其他FD，无公开FIFO/socket；有限HELLO绑定jobId/runId/generation+owner nonce及本次InvocationID，端点归属/子进程归属与反重放共同认证，自报UID/PID不作为授权证据。

manager从system manager返回的MainPID/InvocationID并持有pidfd，结合内核bootId、/proc的UID/GID/startTicks、实际cgroup路径/inode及成员表核对该fresh unit和固定控制器身份，前后重核同一次invocation仍存活；拒绝静态User/Group碰撞、UID1000、旧unit/nonce、PID复用或不明FD。manager只从已持有H目录FD打开**本次新FS根目录FD**（O_DIRECTORY/O_NOFOLLOW），核dev/inode、UUID、mountID、loop/backing dev/inode/P，拒旧raw/子挂载/alias，绝不跟随HELLO路径。只执行`fchown(rootfd,actualUID,actualGID)`、`fchmod(rootfd,0700)`及fstat/fsync回读这个根；不递归chown、不改H/image、不放宽world-writable、不处理旧FS。再核进程/FS身份才发单次ready及内部日志grant；控制器核/job根owner/mode/dev/inode及既有身份原件后才允许首写。失败/断管不发ready，不另试根/UID；归属未知沿D20 unknown，保留原件。

service退出后manager必须确认原invocation cgroup无成员、服务/全部后代FD退出、旧namespace及外部持有其FD/绑定入口均解除；旧持久H/fs仅由可信root入口读取。新unit只映射fresh H，禁止重用旧controller-root/旧H/fs或传旧目录FD；即使UID回收复用，新job也不能穿越旧H的root-owned0700。证明未知则保留unknown/占用且不启动下一job，不靠递归改旧raw owner补救。caller须提供manager内核身份核对/单根FD交权/退出核验与Code7 ready守卫的实际代码位置及固定hash；当前缺失，不读B移动代码猜测其已实现。

**F3唯一stdio路由**：E19/refinement-r2/primary-docs/systemd-run.1.txt L327–346规定--pipe继承调用者stdin/out/err；L346–353说明直接使用传入FD，不重新打开/dev/stderr；L366–370说明--quiet仅抑制额外信息，不是限长。上述模板因此固定--quiet/--pipe/--wait，不接TTY。manager为launcher设置stdin=专有有限控制pipe、stdout/stderr=各自专有捕获pipe，控制器HELLO/有限诊断走此路；native stdout/stderr另绑OwnedSupervisor的本地sink pipe，不转发到外层再tee。初始化/root/导出helper的stdio显式接同manager捕获器或置null，manager本身对外stdout/stderr置null、诊断仅经其有界spool接口，不遗留父终端/journald FD。不使用默认StandardOutput/StandardError=journal，不挂host journal/syslog socket或设额外append副本；stdin只接认证且有界的控制帧，不转发用户数据流。系统manager的启动/停止等housekeeping元数据不包含job raw，是共享OS开销，不冒称全宿主journal/NTFS/VHD物理quota；job专用控制/诊断依然计C_linux/W及日志cap。

**F4选择一次性额度分区**：通过既有control.policyRef读取冻结`policy.requested.log_bytes`（≤maxima.log_bytes=67108864），由同control.usageRef/journal截点的`usage.log_bytes`及未决日志预扣得到剩余额度R。manager在任何初始化helper/launcher启动及首个stdio输出前，按固定helper/control流的有限编码清单计算G_manager，G_native=R-G_manager；仅在两者非负且`已消费+未决+G_manager+G_native<=requested.log_bytes`时，在**同control.journalRef**按既有有界bootstrap规则登记一次、预留manager额度后才打开捕获流/启动helper；后来的ownership-ready仅交付同一次预扣的G_native，不重发额度。没有各64MiB默认值，不按rank再发、不退款/重开归零；无法核已用/未决量或计算G_manager即不启动。grant是policy/usage/hash截点、job/run/generation+nonce绑定的内部派生凭据，明细作已有Artifact/hash原件，不增加job2、owner、policy、limits、usage闭合schema键或第二账本。

manager的唯一捕获器跨初始化、systemd-run/控制器外层、封存/导出及全部root helper共享G_manager计数；OwnedSupervisor的唯一native sink跨所有stages/ranks/samplers/helpers的stdout/stderr共享G_native计数，两路流在同一锁内写前核余额，不能各设独立f。每次先按精确编码字节预扣数据及捕获开销；截断marker的实字节数由冻结编码计算并预留在对应grant内，不另设任意默认值。日志按f分段、所有文件在N内，无unlink/rename轮换；native不能继承管理pipe或另落stdout日志/代理syslog。任一grant溢出即停止该run新stage/写入，按既有5s归属流程确认退出，保留已写raw、未决预扣和cap内marker，标LogBudgetExceeded/timed_out、partial且不得COMPLETE；无法确认退出则unknown，写盘失败按D20失败优先级，不伪造marker已写。两端本地spool不依赖Windows bridge存活。

6workers×2streams×8MiB=96MiB虽每文件≤f，聚合必须拒绝；manager每个额外字节/复制回显也先消耗G_manager，不能以export/helper名义逃逸或借未决grant。既有raw文件导出只产生L/W存储copy重叠，不再echo成新管理日志。source proof须定位OwnedSupervisor跨rank两流串行预扣/FD绑定/超限停止、manager全helper同一计数/stdio设置、同journal的grant/marker长度与恢复不退款；对照既有policy.requested.log_bytes、usage.log_bytes、control.journalRef和usage.storageProofRefs绑定原件，实际位置/运行回执仍缺失。native sink占Nm，manager spool/初始化占C_linux，导出副本占W，均还受总日志cap；不改变L/W/P/N/f/d/C_linux数学。

本次仅新增F1初始非对齐负例/归纳边界、F4的96MiB/manager增量/marker算术及F2/F3既有主源/合同分析；不复跑原86或refinement17 QA，不下载、不做native/resource/科学实验。caller冻结Code7只读启动路径需在既有OwnedSupervisor前实现ready守卫，Task19启动helper承担所述root交权/manager日志，既有Windows bounded writer继续导出预扣；这些是未来函数职责，不是实现完成。写前45385字节快照、新hash/diff/status、旧E23/refinement/DS门保全和DoneClaim补充仅存E23/repair-r2。全部32/50/7200/1800/64/6/5预算、B3/2%/PROPOSED科学profile与§8.6的SI/坐标/力矩唯一施加/能量/试算步/积分刚性/有效域/模式区分及解析守恒收敛实验判据无变化、均无新增科学通过。至此停止，交NEW DS delta复核，不请求配置许可。


## Task20 implementation supplement (2026-11-01, separate candidate)

This appendix does not revise the frozen proposal or approve a runtime. Current implementation candidate: tools/cfd/job.py, linux_job.py and task20_* helpers; bounded nonprivileged component evidence and concrete source/dependency/apply-rollback review bundle are under task-20/implementation/resume-2/implementation-continuation.

Protected registration, DynamicUser HELLO/kernel identity and single fresh-root FD handover, aggregate slice readbacks, original-clock/solver ACK gates, same-writer log grants and charged held claims, continue publication and receipt/seal byte checks are implementation candidates for review. The public start guard remains exit3/solverLaunches0. No root apply or native solver was run.

Production job/configuration, actual finite-image N/P/block/directory/external-object bounds, all-writer filter/FD proofs, measured clock/stop bounds and Windows publication/full flush-chain receipts remain missing. The numerical capacity example is explicitly assumed, not actual configuration. Root Task25 owns native apply/proof; root owns later serialized central QA. RuntimeEnabled/runtimeReady remain false, scientific status unvalidated and every frozen threshold remains unchanged. Independent Flash/high review is pending.


## Task20 resume storage/accounting continuation (2026-11-01, separate candidate)

The maintenance session uses the original journal, finite derived L/W reservations, one manager/native log split and the same absolute end through initialization, probe, collection and rollback. Creation receipts record owned parent/image/mount/loop identities as they appear; helper receipts bind PID birth and exact executable bytes. Unsupported geometry, unknown original ownership, partial copies and stale inputs retain occupancy and charges. No shared controller, registry installation or solver call is performed by preparation.

After original native exit is independently read back, collection copies the retained image and finite probe raw in precharged chunks and verifies original/copy hashes. It refuses existing partial copies and hashes large originals without loading them in full. Successful maintenance claim release preserves its charged original inode under the existing ledger path; failure leaves an unresolved release intent. Rollback checks the original backing/mount/loop and reads back ordinary unmount/detach, retaining image/raw/pending charges. Final manager-unit/FD and slice release, entry-only registry maintenance and complete flush-chain proofs belong to the authorized Task25 owner. These software paths do not establish an actual quota, filesystem capability or power-loss durability.

The package separates historical dependency pins, requested finite geometry/budgets and unavailable post-apply facts. No fixture value is promoted to measurement. Frozen 32GiB memory, 50GiB output, <=6 workers, concurrency1, one case, solver<=1, LLM0, wall<=7200s, solver<=1800s, aggregate log<=64MiB and cancellation grace<=5s remain unchanged; the proof-only workload requests smaller finite bounds and zero solver calls. Original frozen proposal bytes remain identifiable before this separate addendum. RuntimeEnabled/runtimeReady remain false; scientific status is unvalidated and independent review remains pending.

## Controlled runtime source checkpoint (2026-11-03)

The source increment and reversible source package are recorded under `.omo/evidence/three-qt-full/controlled-runtime-completion-20261102T223931Z/`. Snapshot/export now consume the original native absolute end, zero solver allowance refuses before payload work, an absent original cgroup retains unknown descendants/occupancy, and seal verification rejects extra or aliased payload. Maintenance software fixtures now explicitly contain the recursively empty cgroup files they simulate; absence is no longer their cleanup proof.

**SOURCE_READY=false / UNRESOLVED_CONTRACT.** Protected Linux-reader authority has no accepted host capability handoff, and the full-seal checker currently requires the coordinator's own process exit before that same coordinator can commit. The runtime binding checkpoint above details these two seams. Complete continuation accounting/publication, full cleanup/seal and production dispatch remain undelivered; local checks do not close them. The package is a reviewable source apply/rollback increment, not an executable environment apply. Current target dependency closure, production case identity/capacity, P/N/f/d/block/feature/FD/filter facts, maintainer registration, aggregate all-phase accounting, original clock/stop/lease bounds, owned release and full flush/crash evidence remain explicitly unresolved. No WSL, native solver, mount, installation or environment apply ran.

## Adopted authority, accounting and publication supplement (2026-11-03)

The accepted parent disposition supersedes the two contradictory interface interpretations above while preserving those historical checkpoints. The four adopted wording deltas are explicit here as well:

1. Protected native `ReaderAuthority` is consumed only by the native reader for the original private operation. The host's nonserializable original context records that directly owned channel outcome; JSON, registry hashes and receipts cannot grant authority. Each later action rereads protected registration; observed changes before consumption refuse.
2. S3 drains the exact N/W payload/helper cohort and auxiliary threads while C is explicitly the sole live sealer. Payload writable handles are zero; C's original claim, root pins, same ledger, fixed publication/receipt-temp routes and nonblocking cancel endpoint are retained and audited. C's own exit and final costs remain outstanding.
3. S6 receipt publication is distinct from public completion. The same writer precharges the fixed exclusive receipt temp, flushes/closes it, publishes no-replace and synchronizes the original parent. C retains charged `active.claim` bytes/inode in place through its final tail, then closes and exits. Only original read-only O can observe actual closure and derive public COMPLETE. There is no post-exit job writer or receipt mutation. Cold-file-only readers remain UNKNOWN absent authoritative historical reconciliation; an actual checked live parent may use explicit identity-bound reconciliation, never stale automatic reclaim.
4. Frozen package accounting covers a named payload-final cutoff, not whole-run final resources. The external charged journal tail and O's actual original-handle/kernel closure are combined once with disjoint native and Windows scopes. Cumulative wall/solver/CPU/positive-output history is inherited without refunds, fresh grace/deadline or guessed counters.

Current source routes implement manifest.tmp -> manifest.json, package.partial -> sealed and receipt.tmp -> final as separate same-writer no-replace operations, with pending intent/charge retention on uncertainty. Readback is not power-loss durability; actual directory/device flush support must succeed. The native final-counter bridge currently refuses incomplete transport scope instead of inventing its CPU/output contribution. Full source completion, current production/G2 closure, complete continue recovery integration and actual Task25 capacity/UID/FD/filter/clock/stop/flush/crash proofs remain unresolved. The source-only apply/rollback package changes no environment, registry, mount, loop or solver installation.
