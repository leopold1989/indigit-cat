# 环境依赖与全新机器搭建（ENVIRONMENT）

面向"在一台全新 Windows 机器上用 agent 接手开发"的最小可用环境。
本文件只列**实际需要**的依赖与命令；工具链固定版本见 `tools/versions.json`，状态口径见 README。

> 只做原型开发（默认构建 + 测试 + 桌面）只需要第 1–3 节。第 5 节的高保真/CFD 工具链
> 只有做 M1/M2/M3 相关任务时才需要，缺失不影响 `build.ps1`。

## 1. 硬性前提

| 项 | 要求 | 说明 |
|---|---|---|
| 操作系统 | Windows 10 / 11 x64 | 脚本用 PowerShell 5.1 |
| 磁盘 | ≥ 25 GB 空闲 | Qt + 三方库 + 构建目录都很大，且**不入库**（见 `.gitignore`） |
| 盘符 | 一个空闲的 `V:` | 构建脚本用 `subst V:` 映射项目根，规避中文路径下 MinGW 链接问题；已有其他用途的 `V:` 会让脚本拒绝运行 |
| 网络 | 首次安装需要 | `setup.ps1` 从 Qt/官方源下载 SDK |
| Git | 任意较新版本 | 仓库 `https://github.com/leopold1989/indigit-cat.git` |
| PowerShell | 5.1（系统自带） | 项目 `.ps1` 必须保持 **ASCII-only、无 BOM**；带中文的脚本在 GBK 控制台会误解析 |

## 2. 一次性的最小搭建（原型）

在项目根目录（`D:\数字汽车` 或 clone 出来的目录）执行：

```powershell
.\tools\setup.ps1     # 安装项目隔离的 Python venv、CMake/Ninja、Qt 6.8.3 + MinGW 13.1.0
.\tools\build.ps1     # 建 V: 映射 -> 配置 -> 构建 -> 跑 CTest -> 部署 Qt DLL
.\tools\run.ps1       # 打开桌面窗口
```

`setup.ps1` 的产物（均**不入库**）：

- `tools\.venv`：Python 3.12 虚拟环境，内含 CMake 3.31.6、Ninja、pip 依赖。
- `tools\qt\6.8.3\mingw_64`：Qt 6.8.3（MinGW 版）。
- `tools\qt\Tools\mingw1310_64`：MinGW GCC 13.1.0。

关键机制（不要绕开）：

- **`V:` 映射**：`build.ps1` 用 `subst V: <项目根>`，并设置 `GCC_EXEC_PREFIX` 指向 ASCII 工具链路径。
  直接 `g++` 编译（不经映射、缺 `GCC_EXEC_PREFIX`）会因 link 找不到 `crt` 文件而失败（0xC0000135）。
  映射由 `CMakePresets.json` 的 `base-mingw` 预设注入。清理：`subst V: /D`（只删映射，不删文件）。
- **不要混用 MSVC 与 MinGW 产物**：MinGW 构建在 `V:\build`，MSVC 构建在 `V:\build-msvc`，互不链接。

### 已装好后的日常命令

```powershell
Set-Location V:\
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug --output-on-failure
.\tools\build.ps1        # 全量：构建 + CTest（当前 37 项）
.\tools\build-sci.ps1    # 科学扩展构建：原型测试 + GoogleTest（当前 36 项）
```

## 3. Agent 开发所需的运行环境

- Python 3.12 由 `setup.ps1` 装进 `tools\.venv`，不要依赖系统 Python。
- 代码搜索/编辑工具（opencode / Copilot CLI / VS Code）任意；仓库级约束在
  `.github/copilot-instructions.md` 与 `docs/MODEL_ROUTING.md`。
- 运行桌面 smoke（会真实开窗、渲染、抓屏）需要**图形桌面会话**；无显示的环境只能跑无界面 CLI 与 CTest。
- 桌面基准需要 ≥1920×1080 的桌面分辨率。

## 4. 校验环境是否可用

```powershell
.\tools\build.ps1                                   # 期望：100% tests passed, 0 failed out of 35
Set-Location V:\
.\build\vehicle_desktop.exe --smoke-dir V:\build\smoke-env   # 期望退出码 0，生成 5 张 png + json
```

若 `build.ps1` 失败，按顺序检查：`V:` 是否被占用；`GCC_EXEC_PREFIX` 是否生效；
是否误把 `.ps1` 存成了 UTF-8 带 BOM 或含中文。

## 5. 可选：高保真 / 科学工具链（M1–M3 才需要）

以下均为**可选**，缺失不影响原型构建；它们是独立验证过的组件，尚未接入应用。

| 组件 | 版本 | 工具链 | 入口 / 状态 |
|---|---|---|---|
| MSVC Build Tools | VS 2022 17.14.41 | — | 服务 VTK / Chrono；装在本机固定路径 |
| VTK | 9.7.1 | MSVC | `tools\build-msvc.ps1 -Component vtk`；帧预算基准 |
| Project Chrono | 10.0.0 (core+vehicle) | MSVC | `tools\build-msvc.ps1 -Component chrono`；单车约束/轮胎适配器 |
| HDF5 | 1.14.6 | MinGW 源码构建 | `tools\verify\hdf5`；写读一致 |
| Eigen | 3.4.1 | header-only | `tools\thirdparty\src\eigen-3.4.1` |
| GoogleTest | 1.18.0 | MinGW | `tools\build-sci.ps1` 的 `gtest.demo` |
| LLVM clang-format / clang-tidy | 23.1.3 | 独立工具 | `tools\llvm\bin`；仓库暂无 `.clang-format` |
| vcpkg | 2026.07.29 | x64-windows (MSVC) | 根 `vcpkg.json` manifest |
| OpenFOAM | v2606 (OpenCFD) | WSL2 Ubuntu 24.04 | `tools\cfd\run-case.ps1`；外部 CFD 任务通路 |

WSL/OpenFOAM 注意：发行版在 `D:\wsl\Ubuntu2404`（仓库外）；`.wslconfig` 用 `networkingMode=mirrored`；
非 ASCII 路径不能可靠传给 `wsl.exe`，CFD 用例会先把算例落到 ASCII 临时目录
`%LOCALAPPDATA%\Temp\vehicle-cfd`。

## 6. 许可与合规

依赖许可证见 `tools/versions.json` 各项 `license` 字段（Qt LGPL/GPL、VTK/Chrono BSD、OpenFOAM GPL-3.0、
Eigen MPL-2.0 等）。正式发行前仍需单独完成依赖许可、部署与安全更新评估；不得下载或提交 BMW/厂家 CAD 资产。
