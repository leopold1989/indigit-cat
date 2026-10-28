# 车体计划：已有WSL求解环境恢复诊断

2026-10-25；承接BODY-REFINEMENT-002。仅诊断执行入口，非CFD或科学验收。保留全部代码、几何、Library成果和未提交工作；没有恢复无关动力/MCP任务。

## 授权与执行边界

用户授权“恢复可用求解环境”，并限定先诊断已有安装/服务/发行版；允许在新授权下对原已知未执行的只读查询再核对一次。若仍拒绝，不重复、不换身份或提权规避；管理员/UAC、服务权限、安装、安全/网络/虚拟化变更必须另列操作及影响确认。

本轮在原有受限执行上下文仅执行 **一次** `C:/Windows/System32/wsl.exe --list --verbose`，没有调用另一份wsl.exe或改账户/执行权限。实际stdout保留在 `experiments/body-refinement-req043/environment-recovery-20261025/wsl-list.stdout.bin`；UTF-16LE解码为：

```text
拒绝访问。
错误代码: Wsl/E_ACCESSDENIED
```

原始stderr为空。WSL查询完成后的当前进程token诊断有一次ctypes HANDLE签名错误，导致首次诊断进程在保存子退出码前中止；原始stdout/stderr已保存。修正只读token接口签名后，直接读取已保存字节完成记录，**没有重跑WSL来补退出码**。故WSL子进程exitCode=null，不能把后续Python进程的退出1当作WSL退出码。

## 观察到的事实

- 当前进程自身token经只读Windows API核对：`TokenIsAppContainer=1`、`TokenElevationType=3`、`TokenIsElevated=0`；现有shell还观察到Low Mandatory Level。未修改任何token、权限或安全配置。
- 已有安装文件可读：`C:/Program Files/WSL/wsl.exe` 与 `wslservice.exe` 的FileVersion均3.0.1.0。系统入口文件为 `C:/Windows/System32/wsl.exe`，文件版本10.0.26100.8875；PowerShell命令发现视图的Version为10.0.26100.9549。两个版本视图分别保留，不当作已重装或损坏证据。
- 当前受限服务视图查询WslService、LxssManager、vmcompute、hns，均返回“Cannot find any service with service name …”。这不足以证明宿主没有安装/注册这些服务；没有据此安装、创建或重启服务。
- 三个相关事件日志查询 `Microsoft-Windows-Lxss/Operational`、`Microsoft-Windows-Subsystem-Linux/Operational`、`Microsoft-Windows-Hyper-V-Compute-Admin` 均返回UnauthorizedAccessException。没有提权读日志或改日志权限。
- 未取得当前发行版列表、实际运行状态、Linux工具路径/版本、内存和求解器自检。历史ENVIRONMENT的Ubuntu/OpenFOAM记录继续只作线索，不迁移成当前通过。

## 初次诊断结论与当时的用户最小操作（历史）

初次诊断时，证据更符合 **当前AppContainer执行入口受限**，尚不能判断宿主WSL/发行版是否损坏。普通启动无法在本入口实施，不能用重试、另一可执行路径或提权来“恢复”。没有任何恢复性系统操作已执行。以下用户步骤已得到后续证据，不再要求重复。

请用户在alpha上打开自己的**普通PowerShell（不以管理员身份运行）**，仅运行：

```powershell
wsl --list --verbose
```

此操作只核对宿主用户可见的发行版/状态，不启动发行版、不修改数据/服务。将输出交回后：

1. 若普通宿主终端成功，说明需解决/选择经用户批准的任务执行入口，而非直接修WSL；不要求改ACL、禁用沙盒或管理员提权。本轮不自行改变入口权限。
2. 若普通宿主终端同样拒绝，再根据该宿主错误提出最小服务/系统诊断；任何需要管理员、服务变更或安装的具体命令和影响，必须先另行确认。目前证据不支持盲目重装/重置/服务重启。

本轮**未请求或执行管理员/UAC、服务/网络/安全修改**；没有杀进程、shutdown、卸载、注销、重置发行版或安装软件。

## 宿主新证据与正式权限路径核对

父线程转交的用户普通PowerShell输出：

```text
* Ubuntu-24.04    Stopped         2

wsl -d Ubuntu-24.04 -- uname -a
Linux alpha 6.18.40.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Fri Jul 31 22:12:15 UTC 2026 x86_64 x86_64 x86_64 GNU/Linux
```

据此，**宿主Ubuntu-24.04确实存在，且用户普通终端可启动并运行Linux命令**；先前Stopped是列表查询当时状态，不能沿用为当前Stopped，也不能再把发行版当作未安装或宿主不能启动。当前任务AppContainer仍有已观察到的WSL访问拒绝；本轮没有再次调用任何WSL命令。OpenFOAM路径结果由父线程等待用户返回，不能据uname认定求解器已安装或可用。

已检查当前实际工具声明（不是私有配置或凭据）：`exec_command` 提供正式的单次沙箱外执行请求字段 `sandbox_permissions="require_escalated"`，配套 `justification`。工具语义为unsandboxed execution；没有使用Windows `runas`、Start-Process -Verb RunAs、UAC、任务计划、代理、另一账户或安全设置修改。当前审批审查器为 **auto_review**；存在接口不保证审查通过，也不保证出现人工确认界面或后续WSL一定成功。

建议父线程明确允许发起以下**单次、只读**请求后，再由执行者提交平台审批：

```json
{
  "cmd": "& 'C:\\Windows\\System32\\wsl.exe' --list --verbose",
  "sandbox_permissions": "require_escalated",
  "justification": "允许本次只读WSL发行版列表在沙箱外、当前宿主用户上下文执行吗？不请求Windows管理员/UAC，不改服务、权限、网络或发行版数据。",
  "yield_time_ms": 1000,
  "max_output_tokens": 1000
}
```

不提供 `prefix_rule`，避免把一次查询扩大成持久或泛化WSL许可；不自动切换模式或修改沙箱配置。审批通过才执行；若拒绝，保留具体拒绝理由并停止，不换入口/身份重试；若结果不确定，先核对状态，不重复发起。即使列表成功，后续Linux工具/求解器/小测试仍需另按授权边界执行和记录，不能自动启动CFD。

**当时仅报告路径，未提交require_escalated请求；随后已获授权并实际执行，见下节。** 不是Windows管理员提权请求，也不建议用户改ACL、重启服务、重装WSL或关闭安全保护。

## 正式请求实际执行结果（后续更新）

父线程明确允许提交前述单次正式请求；并追加用户2026-10-25 09:49:55 UTC的授权“给你权限，直接操作wsl”，范围仍为本车体/现有求解环境，不授权安装、重置或安全/网络变更。

- `exec_command(sandbox_permissions="require_escalated")` 的只读 `wsl --list --verbose` 请求成功执行，退出0；观察到Ubuntu-24.04、WSL2，列表时Stopped。无prefix_rule，无Windows runas/UAC或持久策略修改。
- 后续同样逐次正式请求成功运行Ubuntu24.04.5及安装/资源核对。原默认AppContainer没有被重新测试或改配置；**可用的是正式受审的逐命令执行路径**，不能解释为全局放开权限。
- 现有OpenFOAM环境加载退出0。实际二进制版本头：OpenFOAM-2606 (2606)、Build `_481094f-20260618`、label=32/scalar=64；平台linux64GccDPInt32Opt。包元数据为 `2606.0~rc2-1`，不得隐去rc2或冒充另一安装版本。
- simpleFoam、pimpleFoam、blockMesh、snappyHexMesh、checkMesh、surfaceCheck六个实际二进制路径均在该安装FOAM_APPBIN；各-help及ldd实际通过，无缺失动态库。当前非交互环境foamVersion/foamRun入口缺失，如实记录，没有安装/补造入口。
- 最初外加set-e的厂商初始化提前退出，随后普通Bash加载成功；stdin传送批处理曾有末尾解析错误，最终以固定UTF-8/LF脚本并隔离初始化stdin完成自检。原始失败回执保留，不与权限拒绝混为一谈，不把部分成功当最终通过。
- WSL资源快照：16个逻辑CPU、内存33615851520 bytes、available32553467904 bytes；根文件系统available1021942652928 bytes，D盘挂载available675844841472 bytes。不是CFD运行性能或容量保证。

进一步对三份原STL副本执行有限 `surfaceCheck -checkSelfIntersection`，每份60s/4GiB虚拟内存/单进程上限，全部工具退出0。但**Track检出5处自交，三配置均有极低质量瘦长三角面**，故体网格/流场仍不运行；不能用退出0宣布几何准入。详见BODY-GEOMETRY-003和结构化openfoam-surface-summary.json。

## 当前交接状态

- 阶段二三个封闭候选及Library文件保持原样；solverReady/mapEligible仍false。
- 完整实体/共享顶点重叠/包含/运动检查尚未独立关闭。
- 任务WSL/OpenFOAM基础访问及工具执行能力已通过正式路径恢复，后续仍逐命令受审。无需用户继续手输环境诊断；没有安装/权限/服务/网络变更。
- 新阻塞是实际几何质量：Track自交5处及三配置瘦长三角面；完整实体/接触/运动检查仍未关闭。体网格、流场短算例及科学验证not_run，solverReady/mapEligible仍false。

结构化诊断：`experiments/body-refinement-req043/environment-recovery-20261025/diagnosis.json`。没有把账户名、邮箱、完整SID或凭据写入诊断交付物。
