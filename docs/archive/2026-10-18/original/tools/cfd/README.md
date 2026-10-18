> HISTORICAL SNAPSHOT / 历史原文：`tools/cfd/README.md` @ `8752261`. [归档说明](../../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# 外部 CFD 任务通路（WSL2 + OpenFOAM）

**状态：已编译验证（compiled-verified）——通路可执行；未接入应用（任务管理器/气动映射适配层待开发）。**

M0 决策门证据：ARCHITECTURE §12.1 "WSL2/Linux CFD 任务通路"。本目录提供最小可复现通路：
显式步骤 + 每步退出码 + 日志 + JSON 清单 + 建议性网格质量门。**不做**物理步内 CFD、不做
双向耦合、不代表科学验证。

## 用法

```powershell
.\tools\cfd\run-case.ps1 -CasePath .\tools\cfd\cases\icoFoam-cavity -CaseName cavity-smoke
```

- `-Solver`（默认 `icoFoam`）、`-SkipCheckMesh`、`-KeepWork`、`-ManifestDir`、`-WorkRoot` 可选。
- 清单输出到 `external-cfd/manifests/<taskId>.json`；每次运行的 `log.*` 回写到案例目录旁。

## 实现要点（两个已解决的坑）

1. **非 ASCII 路径**：PowerShell → `wsl.exe` 的参数无法可靠携带中文，因此案例先暂存到
   ASCII 工作根（默认 `%LOCALAPPDATA%\Temp\vehicle-cfd\<taskId>\`），在 WSL 侧运行；
   日志与清单再回写仓库路径。路径转换统一经 `wslpath`，不做手工字符串拼接。
2. **多引号层转义**：bash 命令写入 `.sh` 文件后以 `wsl bash <file>` 调用，避免
   PowerShell→wsl→bash 三层引号/转义错误。

## 案例来源与许可

`cases/icoFoam-cavity/` 取自 OpenFOAM 官方源码镜像
`gitlab.com/openfoam/core/openfoam`（tag `OpenFOAM-v2606`）的
`tutorials/incompressible/icoFoam/cavity`。OpenFOAM 由 OpenCFD/Keysight 以 **GPL-3.0** 发布；
案例文件仅作通路自检用途，随附本说明。

## 验证证据（2026-10-11）

| 项 | 结果 |
|---|---|
| 环境 | WSL 2.7.12.0 / Ubuntu 24.04.5 LTS / OpenFOAM v2606 (`/usr/lib/openfoam/openfoam2606`) |
| blockMesh | exit=0（约 1.3 s） |
| icoFoam | exit=0（约 2.7 s，仿真到 Time=0.5） |
| checkMesh | exit=0；质量门 `mesh-ok`，cells=400 |
| 清单 | `external-cfd/manifests/cavity-channel-final-*.json`（含输入 SHA256、WSL/OpenFOAM 版本、每步退出码） |

## 限制

- 质量门仅解析 `Mesh OK` 与单元数，**不是** PRD §7.1 的 CFD 验证（载荷统计/网格收敛未做）。
- 未实现：任务并发限制、取消语义、场数据引用、气动映射（AeroMap）导入——属 M4 范围。
- deb 仓库当前为 `2606.0~rc2-1` 打包，`WM_PROJECT_VERSION=v2606`；如需最终 tgz 可后补。
