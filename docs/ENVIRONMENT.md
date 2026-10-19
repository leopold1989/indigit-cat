# 参考构建机器：环境与工具清单

> 阅读范围（2026-10-18 整理）：本文保留参考构建机及其日期/提交对应的实测清单，不代表每个 checkout 或当前机器重新验证。`7712c99` 的 158/158 与格式失败、[EVD-008](evidence/EVD-008.md) 的 `9965686` 记录、[EVD-009](evidence/EVD-009.md) 的后续 NOT-RUN 应分别读取；原始失败不因后续版本通过而删除。开发仍须先遵守本清单，当前任务见 [NEXT_STEPS](NEXT_STEPS.md)。

本机是本工程的参考构建机器。其他开发机及所有 agent 开发前必须阅读本文件；源码、脚本、生成流程与验证命令必须能在本机执行。

盘点日期：2026-10-16；源码基线：`7712c99`。本轮核对版本输出、安装元数据、现有安装脚本及构建记录，没有安装升级工具。固定声明见 `tools/versions.json`，Python 构建工具见 `tools/requirements.txt`。实测与声明不符时保留差异，不以目录名代替版本证据。

## 1. 开发约定

- 使用本清单已核实且适用于当前任务的工具。开发机可自选编辑器，但不得让构建、生成、测试或交付依赖构建机器没有的工具、插件、库或个人运行时。
- 已安装不等于已接入应用；可选组件不能自动成为默认依赖。MSVC/MinGW 产物不得混用。
- 必须新增或升级依赖时，先登记用途、原因、固定版本、来源/安装命令、项目内路径、许可和受影响的构建/验证入口，初始标记“待安装/未验证”。在构建机器安装并核实版本、跑通相关检查后，更新清单及依赖文件，再让工程依赖它。
- 无法在构建机器验证时保留“待安装/未验证”，不得报告为本机可构建；优先使用现有工具。安装方式须能由其他开发机复现，不能只写个人路径或 `latest`。
- 同一次依赖变更同步本文件、版本/包清单、安装入口及受影响说明。不得依赖恰好全局安装的 Python/npm 包。
- agent/编辑器自带运行时、连接器和浏览器自动化不是隐式工程依赖；如成为必需检查，先登记其环境和可复现安装方法。

## 2. 本机系统快照

| 项 | 2026-10-16 实测 | 说明 |
|---|---|---|
| OS | Windows 11 家庭中文版，x64，Build 26200 | 默认目标为 Windows x64 |
| CPU / RAM | Ryzen 7 5800X，8 核；可见内存 63.9 GiB | 机器快照，非最低配置 |
| GPU | NVIDIA GeForce RTX 3060 Ti；另有 Oray 虚拟显示驱动 | Qt/OpenGL 渲染需图形会话与驱动 |
| Windows PowerShell | `5.1.26100.9549` | 项目脚本兼容入口；保持 ASCII、无 BOM |
| 当前 agent PowerShell | `7.6.5`，宿主缓存提供 | 非项目依赖，不可硬编码宿主缓存路径 |
| Git / Git Bash | `2.38.1.windows.1` / Bash `5.1.16` | 本机 `C:/Program Files/Git`；裸 `bash` 可能指向 WSL |
| 仓库 / 构建路径 | `D:/数字汽车` / `V:/` | clone 路径可不同，必须保留空闲 `V:` |

首次安装需要网络。历史搭建建议预留至少 25 GB 空间，非本轮测得最低值。桌面截图需图形桌面，性能测量还需记录分辨率、GPU/驱动。无桌面的 Windows CI 未验证。

## 3. 默认 Qt 构建与质量工具

路径相对仓库根目录；以下版本来自程序输出或安装元数据。

| 工具 | 实测版本 | 路径 / 用途 |
|---|---|---|
| 系统 Python | `3.12.6` | 首次 setup 必须已有 `python`，本机系统 Python312 |
| 项目 Python | `3.12.6` | `tools/.venv/Scripts/python.exe`，后续统一使用 |
| aqtinstall | `3.3.0` | venv 内；下载 SDK |
| CMake / CTest | `3.31.6` | `tools/.venv/Scripts/cmake.exe`、`ctest.exe` |
| Ninja | pip 包 `1.11.1.3`；程序 `1.11.1.git.kitware.jobserver-1` | `tools/.venv/Scripts/ninja.exe` |
| MinGW GCC | `13.1.0`，x86_64-posix-seh | `tools/qt/Tools/mingw1310_64/bin/g++.exe`，C++20 |
| Qt MinGW | `6.8.3` | `tools/qt/6.8.3/mingw_64`，Core/Gui/Widgets/OpenGL/OpenGLWidgets |
| Qt 部署 | 同一 SDK 的 windeployqt | `tools/qt/6.8.3/mingw_64/bin/windeployqt.exe` |
| OpenGL / QPA | Windows 图形驱动 / `qwindows.dll` | 部署后平台插件位于 `build/platforms` |
| clang-format / clang-tidy | LLVM `23.1.3` | `tools/llvm/bin`；质量检查工具，setup 不安装 |

`setup.ps1` 不安装 Python 本体；它使用已有 Python 创建 venv。当前 venv 另有 aqtinstall 传递依赖和 `psutil 7.2.2` 等包；只有 `requirements.txt` 三个固定包属于默认搭建契约，不能把额外包当成隐式前提。

默认桌面为 Qt + 自定义 OpenGL，不依赖 VTK、Chrono、HDF5、Eigen、OpenFOAM。

## 4. 新开发机与日常入口

先装 Git、Python 3.12（本机 3.12.6），确认 `python --version` 非 Store 占位程序。clone 后进入仓库，保留空闲 `V:`，用 Windows PowerShell 执行：

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

setup 安装固定 Python 包、Qt 6.8.3 qtbase 与 MinGW 13.1.0；不安装 LLVM、Node 或可选科学 SDK。build 核对/创建 V:、CMake --fresh、编译、CTest、Qt 部署；run 打开桌面程序。

```powershell
Set-Location V:\
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug --output-on-failure
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^pressure.qt_import_transaction$' --output-on-failure
```

预设为子进程注入 Qt/MinGW PATH 与 GCC_EXEC_PREFIX；使用 V: ASCII 路径规避中文 SDK 链接查找问题。不要裸调全局 g++/cmake/ninja。默认产物 build、科学演示 build-sci、MSVC build-msvc，相互隔离。构建中不改变 V:；停止使用后 `subst V: /D` 仅删映射。

### 已验证结果及缺口

- 基线 `7712c99` 最近 `build.ps1` 退出 0，158/158 CTest 通过（78.14 秒），Qt 部署完成并已启动真实主窗口。测试数是快照，以当前 CTest 注册为准。
- Windows 压力导入测试显式使用 windows 平台，非 Windows 保留 offscreen。本轮 build/platforms 仅 qwindows.dll；SDK 有 qoffscreen.dll 不等于已经部署。见 `docs/reviews/REV-015.md`。
- `.clang-format` 已存在；其中 18.1.3 是历史格式化版本，实际安装是 23.1.3。当前 format-check 在 `src/desktop.cpp:1764-1774` 有既有缩进违规，退出 1，未修复。格式门仍要求退出 0，不得写成已通过。
- 本轮不重跑全新机安装、科学 SDK、MSVC、Linux、WSL/CFD。工程测试不等于科学验收。

## 5. 按需开发辅助工具

| 工具 | 实测 | 边界 |
|---|---|---|
| Node.js / npm | `24.20.0` / `10.9.2` | 本机 `C:/Program Files/nodejs`，离线预览检查仅用标准模块 |
| ripgrep | `15.2.0` | 本机由 Codex 提供；普通 shell 未必有，其他机器可装独立 rg |
| GitHub CLI | `2.102.0` | GitHub 操作辅助，非编译依赖；不复制令牌 |
| Python 标准库 | 项目 Python 3.12.6 | 预览导出、EPA 文件核查、轮胎公式推导等 |

```powershell
.\tools\.venv\Scripts\python.exe .\tools\export_scene_preview.py
node .\tools\check_scene_preview.cjs
```

导出会修改预览文件，只在外观任务中执行；离线预览不替代 Qt/物理验证。本机可发现 Codex、Copilot CLI；它们的路由归 `docs/MODEL_ROUTING.md` 管理，不要求每台开发机安装同一 agent、编辑器或付费连接器。

## 6. 可选科学 SDK：安装不等于可直接依赖

本轮只查安装元数据/路径；历史验证来自 `tools/versions.json`，没有重跑。setup 不提供这些组件的首次安装；任务需要时先补齐固定来源和安装步骤，在构建机重验。

| 组件 | 本轮观察 | 状态 / 入口 |
|---|---|---|
| MSVC Build Tools | vswhere `17.14.37710.0`；VC 目录 `14.44.35207` | 本机 Program Files (x86)/Microsoft Visual Studio/2022/BuildTools；未运行 cl；历史 17.14.41 不是本次实测 |
| Qt MSVC | 包元数据 `6.8.3` | `tools/qt/6.8.3/msvc2022_64`，与 MinGW 隔离 |
| VTK | 包元数据 `9.7.1` | `tools/thirdparty/vtk-msvc-install`；历史 demo 验证未接主应用；build-msvc.ps1 -Component vtk |
| Chrono | 包元数据 `10.0.0` | `tools/thirdparty/chrono-msvc-install`；历史独立适配器未接主应用；build-msvc.ps1 -Component chrono |
| GoogleTest | 包元数据 `1.18.0` | `tools/thirdparty/gtest-install`；科学演示可选，tools/build-sci.ps1 |
| HDF5 | 头文件 `1.14.6` | `tools/thirdparty/hdf5-install`；历史 MinGW demo，tools/verify/hdf5 |
| Eigen | 目录 `tools/thirdparty/src/eigen-3.4.1`，Eigen/Version 为 **5.0.1-dev+master** | **身份不符，待核对**。冻结声明仍 3.4.1；使用前恢复固定包或走变更流程并重验，本轮不换包 |
| vcpkg | 程序 `2026-07-27-98d7cb0cf1f4686a3e43aa5672b6230c1d56bce8`；仓库 HEAD `9e593bb18ea69cc5095e012465dcd675a822ed0d` | `tools/vcpkg`；程序版本、仓库 baseline、port 版本分开记录 |
| WSL2 Ubuntu | 注册 Ubuntu-24.04、版本 2、停止状态 | 本轮未启动虚拟机 |
| OpenFOAM | 历史 OpenCFD v2606，`/usr/lib/openfoam/openfoam2606` | **本轮未核实可执行性**；历史 cavity 通路见 tools/cfd/README.md，非默认前提 |

MSVC 脚本生成的批处理调用裸 cmake/ninja，本机全局 PATH 没有这两个命令。调用可选入口前在当前会话显式补项目工具路径：

```powershell
$env:PATH = "V:\tools\.venv\Scripts;$env:PATH"
.\tools\build-msvc.ps1 -Component vtk -ConfigureOnly
```

上述可选命令本轮未执行。Linux 核心命令见 AGENTS.md；普通 Windows 开发不得隐式启动 WSL/CFD 或另装 VM。

### 6.1 REQ-028 隔离恢复记录（2026-10-20，本工作树）

为 REQ-028 前置条件，在本工作树恢复冻结 Eigen 3.4.1 并重建隔离 Chrono 10.0.0 MSVC SDK。共享 D:/数字汽车/tools 只读；不重映射 V:；不覆盖旧包；不写 adapters/chrono（另有唯一写入者）。

- Eigen 3.4.1（恢复）：官方 tag 3.4.1 == 提交 d71c30c47858effcbd39967097a2d99ee48db464（MPL-2.0），树对象 SHA-1 154248d5fb4b2b68cde0ce8d7252641ec590823c（40 位 Git 树对象，非 SHA256）。官方归档 URL（SHA256 f1d28c2205d015490a685b1e5a171c434da87f757746724de3cb85e69621dec2，大小 2719400）在本机对 curl 与项目 Python urllib 均返回 Cloudflare 403 挑战，改用官方 git smart-HTTP 拉取精确 tag 并校验提交与版本宏 = 3.4.1（无 Eigen/Version 5.x 标记）。恢复路径：C:/Users/94720/.codex/worktrees/chrono-offline-contract/chrono-offline-sdk/src/eigen-3.4.1（仅头文件）。原 tools/thirdparty/src/eigen-3.4.1 仍为 5.0.1-dev+master，身份不符结论不变。
- Chrono 10.0.0（隔离重建）：源码复制自固定不变 D:/数字汽车/tools/thirdparty/src/chrono-10.0.0 到 ASCII 任务根；现有 MSVC（vcvars64，BuildTools 17.14.37710.0）+ 项目 cmake 3.31.6 / ninja 1.11.1；core + vehicle + vehicle_models（CH_ENABLE_MODULE_VEHICLE=ON、CH_ENABLE_MODULE_VEHICLE_MODELS=ON；robot models 随 chrono_models 恒建）；BUILD_DEMOS=OFF、BUILD_TESTING=OFF、CH_USE_MSVC_STATIC_RUNTIME=OFF（/MD）、Release、共享库；-DEIGEN3_INCLUDE_DIR 指向上述恢复的 3.4.1。安装根：C:/Users/94720/.codex/worktrees/chrono-offline-contract/chrono-offline-sdk/install（data + include + lib + bin[DLL] + cmake）。旧 tools/thirdparty/chrono-msvc-install 的 DLL Eigen 构建身份未知，不得与新头文件混用。
- 复现脚本：tools/recover-chrono-offline.ps1（幂等；冻结身份、源码复制、配置/构建/安装）。脚本为 Windows PowerShell 5.1 兼容的 ASCII 无 BOM；非 ASCII 仓库路径由 $PSScriptRoot 在运行时推导，不在源码硬编码；CMake 路径参数统一前向斜杠，确保安装出的 ChronoConfig.cmake 可解析。证据在 .omo/evidence/；构建日志与 CMakeCache 在任务根 chrono-offline-sdk/logs 与 chrono-offline-sdk/build。

## 7. 未具备或未核实的前提

| 工具 | 本轮状态 | 处理 |
|---|---|---|
| Bun | PATH 未发现 | 优先用 Node/Python，确需则登记安装验证 |
| clangd | PATH 未发现，tools/llvm 只发现 format/tidy | 不能把 LSP 当成已具备检查 |
| OpenCode CLI | PATH 未发现 | opencode.json 不代表已安装程序 |
| 全局 CMake/Ninja | PATH 未发现 | 使用项目 venv 路径 |
| 浏览器自动化库、宿主额外 Python/Node 包 | 未作为项目依赖固定或盘点 | agent 可用不代表构建机器普通终端或其他开发机可用 |

PATH 未发现不等于磁盘任何位置都没有；使用前必须提供实际路径、版本与验证。

## 8. 新增依赖记录模板

每次补：日期、任务/用途/原因、旧版、新固定版、来源及安装命令、项目路径、许可、状态（待安装/已安装/已验证/已集成）、版本输出、验证命令和退出码。保留当前失败和身份差异，不用历史成功覆盖。许可标签参考 tools/versions.json；发行再单独核对再分发权，不下载或提交厂家 CAD。
