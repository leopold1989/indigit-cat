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
