# 参考构建机器：环境与工具清单

Linux 与 Mac 是构建、性能和分发的替代参考环境，Windows 桌面打包延后。[参考环境手册](REFERENCE_ENVIRONMENT.md)区分 2026-11-14 的初始盘点、后续指定提交的工程证据和独立干净机缺口。

旧结果只适用于对应的提交与工具。`7712c99` 的 158/158 与格式失败、[EVD-008](evidence/EVD-008.md) 的 `9965686` 记录和 [EVD-009](evidence/EVD-009.md) 的后续 NOT-RUN 都保留原结论。当前任务见[下一步](NEXT_STEPS.md)。

开发前须阅读本文件，并核实任务机器上的版本、可执行文件路径与依赖。下面的 Windows 快照用于复现当时的构建，不能推定其他检出具有相同盘符、解释器或 SDK。

**2026-12-16 的验证范围**　[设计研究工具](LOCAL_BUILD_GUIDE.md#design-study)在 Windows 使用 `C:/Python312/python.exe`（3.12.6）、CMake 3.31.6、Ninja 和 MinGW 13.1.0 作离线测试及可选组件安装。先运行 `& 'C:/Python312/python.exe' --version` 核对路径。PATH 上的 `python` 可能指向其他版本。纯预览与记录读取仅用标准库。测试通过范围见[工程记录](CURRENT_STATUS.md)，Windows 整包分发仍按[参考环境](REFERENCE_ENVIRONMENT.md)处理。

<a id="format-windows"></a>

## Windows 全仓格式检查（2026-12-16）

[项目样式文件](../.clang-format)与 [CMake 目标](../CMakeLists.txt)记录的版本为 18.1.3。以下是在独占目录验证 [PyPI clang-format 18.1.3](https://pypi.org/project/clang-format/18.1.3/) Windows x64 发行物的步骤。系统工具和应用依赖保持原样。

- 发行物为 `clang_format-18.1.3-py2.py3-none-win_amd64.whl`，SHA-256 为 `b27f14d3ab4533de798bebd1480650a9d703d009d22e34caacc8b9bcc6b1cc2c`。工具目录内有 `COPYING.md` 与 `LICENSE.md`，后者为 Apache License 2.0。未批准再分发。
- 通过已核实的 Python 3.12.6 运行 `-m pip download --only-binary=:all: --no-deps --dest <独占下载目录> clang-format==18.1.3`，核对文件名和 SHA-256。仅从核实过的本地文件执行 `-m pip install --no-index --no-deps --no-compile --target <独占工具目录> <wheel路径>`。
- 核实 `clang_format/data/bin/clang-format.exe --version` 返回 18.1.3，可执行文件 SHA-256 为 `2d52ef1919f991a33b8a78d7a9b650ff2c38f092870a9a77c5c05ab7b828b936`。在新的构建目录配置 `-DCLANG_FORMAT_EXE=<绝对路径>` 后执行 `cmake --build <构建目录> --target format-check`。Linux 与 macOS 发行物的摘要另行核对。
- 固定集成提交 [`37ce672`](https://github.com/leopold1989/indigit-cat/commit/37ce67238f7c6db9ee0a49b9c114e162375d5084) 的全仓目标退出 0。23.1.3 的检查退出 1，保留在[版本化结果](CURRENT_STATUS.md)。不能用不同版本的结论相互覆盖。

## 历史 Windows 清单的适用范围

下列清单最初盘点于 2026-10-16，对应源码 `7712c99`。当时核对了版本输出、安装元数据、安装脚本及构建记录。固定声明见 `tools/versions.json` 和 `tools/requirements.txt`。实测与声明不符时保留差异，不以目录名代替版本证据。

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
| Qt MinGW | `6.8.3` | `tools/qt/6.8.3/mingw_64`，qtbase + qtdeclarative；Core/Gui/Widgets/OpenGL/OpenGLWidgets、Qml/Quick/QuickWidgets、Controls/Templates/Layouts |
| Qt 部署 | 同一 SDK 的 windeployqt | `tools/qt/6.8.3/mingw_64/bin/windeployqt.exe` |
| OpenGL / QPA | Windows 图形驱动 / `qwindows.dll` | 部署后平台插件位于 `build/platforms` |
| clang-format / clang-tidy | LLVM `23.1.3` | `tools/llvm/bin`；质量检查工具，setup 不安装 |

`setup.ps1` 不安装 Python 本体；它使用已有 Python 创建 venv。当前 venv 另有 aqtinstall 传递依赖和 `psutil 7.2.2` 等包；只有 `requirements.txt` 三个固定包属于默认搭建契约，不能把额外包当成隐式前提。

默认桌面为 Qt + 自定义 OpenGL，不依赖 VTK、Chrono、HDF5、Eigen、OpenFOAM。

## 4. 新开发机与日常入口

先装 Git、Python 3.12（本机 3.12.6），确认 `python --version` 非 Store 占位程序。clone 后进入仓库，确认 `V:` 空闲或已映射到同一检出，用 Windows PowerShell 执行：

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

setup 安装固定 Python 包、Qt 6.8.3 qtbase + qtdeclarative 与 MinGW 13.1.0；不安装 LLVM、Node 或可选科学 SDK。qmake 存在不再代表 SDK 完整：setup 检查模块 CMake 版本均为 6.8.3、链接 DLL、QML qmldir/plugin 和部署工具；缺失或版本不符重新安装固定的两个归档，安装后仍不完整则明确失败。build 核对/创建 V:、CMake --fresh、编译、CTest、Qt 部署；source/qml 存在时传入 `windeployqt --qmldir <source>/qml` 扫描 imports。qrc 打包不替代运行时 imports/plugins；run 打开桌面程序。

日常增量构建与定向检查：

```powershell
Set-Location V:\
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug --output-on-failure
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^pressure.qt_import_transaction$' --output-on-failure
```

预设为子进程注入 Qt/MinGW PATH 与 GCC_EXEC_PREFIX；使用 V: ASCII 路径规避中文 SDK 链接查找问题。不要裸调全局 g++/cmake/ninja。默认产物 build、科学演示 build-sci、MSVC build-msvc，相互隔离。构建中不改变 V:；停止使用后 `subst V: /D` 仅删映射。

### REQ-052 固定 Quick 模块与隔离验证（2026-10-26）

用途：同窗口保留 QOpenGLWidget 并嵌入 QQuickWidget 卡片；不升级 Qt、不引入 Quick 3D 或第三方 UI。固定 Python 3.12.6、aqtinstall 3.3.0、GCC 13.1.0、CMake 3.31.6、Ninja 1.11.1.3。Qt 官方包 `qt.qt6.683.win64_mingw` 版本 `6.8.3-0-202503201308` 的 qtdeclarative 归档包含 Qml/Quick/QuickWidgets、QuickControls2/QuickTemplates2/QuickLayouts 及导入依赖；实际安装集合固定为 qtbase + qtdeclarative，编译器由原有 install-tool 入口单独安装。

```powershell
.\tools\.venv\Scripts\python.exe -m aqt list-qt windows desktop --archives 6.8.3 win64_mingw
.\tools\.venv\Scripts\python.exe -m aqt install-qt windows desktop 6.8.3 win64_mingw -O <private-empty-prefix> --archives qtbase qtdeclarative
```

新前缀验证使用已有项目 Python 和只读 MinGW；不能向共享 SDK 重装。SDK 头文件/库/模块存在只证明安装状态，应用链接、qrc 和卡片行为由后续集成任务验证。启动须在首个 Quick 窗口前调用 `QQuickWindow::setGraphicsApi(QSGRendererInterface::OpenGL)`；同一顶层窗口只允许一种图形 API。OpenGL 2.1 请求与实际兼容上下文版本分别记录，不能把驱动提供的更高版本写成严格 2.1 上下文验证。QML 源/导入错误可在进程内诊断并回到 Widgets；缺链接 DLL 发生在加载进程时，是部署失败，不能声称经典回退。

原生卡片 QA 的条件构建契约：CTest 的 `BUILD_TESTING` 默认 `ON`，桌面目标定义 `VEHICLE_DESKTOP_NATIVE_QA=1` 并在查找 Test 组件后显式链接 `Qt6::Test`；`BUILD_TESTING=OFF` 时定义为 `0`，不查找或链接 QtTest，普通卡片与经典界面不依赖 Test，任务 7 的新 QA 命令行入口须明确诊断不可用。QtTest 来自已固定的 Qt 6.8.3 qtbase，不新增工具或版本。任务 7 接入并启用新原生 QA 后的程序以 `Qt6Test.dll` 为实际运行时依赖，由现有 `windeployqt` 按 PE 依赖自动部署；实际候选的 DLL 集合及干净目录启动须由任务 7/12 验证。任务 17 仅验证构建宏和链接注册，不将旧主窗口构建或部署 dry-run 当作新 QA 运行证明。

许可边界：6.8.3 模块头文件读回 `LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`；归档中的工具、Qt GPL exception 和第三方代码保留各自许可证，再分发仍须单独核对。aqtinstall 为 MIT；不扩大原有 SDK 使用/再分发许可。

来源：[Qt 6.8.3 官方包元数据](https://download.qt.io/online/qtsdkrepository/windows_x86/desktop/qt6_683/qt6_683/Updates.xml)、[aqt 3.3.0 archives 选项](https://aqtinstall.readthedocs.io/en/v3.3.0/cli.html)、[QQuickWidget 图形 API](https://doc.qt.io/qt-6.8/qquickwidget.html)、[Windows QML 部署](https://doc.qt.io/qt-6.8/windows-deployment.html)。

实测状态：共享 SDK 与私有空前缀均读回上述 14 个模块为 6.8.3。首次下载在镜像端截断，aqt 退出 1，保留失败原件；改用 Qt 官方列出的 `https://qt.mirror.constant.com`，相同固定两个归档全新安装退出 0。两个受控下载中断后，qmake 存在的部分 SDK 仍被拒绝；执行实际 setup 的 Qt 安装段完成修复。私有 CMake PoC 在同一窗口运行 2.1 兼容传统 GL 与 Quick OpenGL（驱动实际 4.6）；缩放/隐藏显示、坏 qrc/坏 import 的诊断回退与恢复均通过。实际 build 部署段生成 140 个文件；清除 SDK PATH 并用部署内 qt.conf 限定 imports 后完整场景两次退出 0。移走真实 QML 插件得到 Error/Widgets 回退；移走链接 DLL 得到 `0xC0000135`，未进入 main、没有回退声明。未运行整个应用构建或 CTest；仅本任务隔离验证，不继承历史结果或科学验收。task-2 verify-1（源码 `b39ac45948d46188d41934e3d9dc87c601cf4b7c`）已确认固定模块安装、部署与有界 PoC；严格 OpenGL 2.1-only 硬件未验证，最终 MainWindow/真实完整应用与科学验收仍未完成。证据 `.omo/evidence/card-parts-capability-20261026/task-2/attempt-1/`：`identity.json`、`install-clean-exit.json`、`sdk-private.json`、`repair.json`、`gui-verified/poc.json`、`missing-linked-dll.json` 和清理回执。

### 已验证结果及缺口

- 基线 `7712c99` 最近 `build.ps1` 退出 0，158/158 CTest 通过（78.14 秒），Qt 部署完成并已启动真实主窗口。测试数是快照，以当前 CTest 注册为准。
- Windows 压力导入测试显式使用 windows 平台，非 Windows 保留 offscreen。本轮 build/platforms 仅 qwindows.dll；SDK 有 qoffscreen.dll 不等于已经部署。见 `docs/reviews/REV-015.md`。
- `.clang-format` 已存在；其中 18.1.3 是历史格式化版本，实际安装是 23.1.3。该次 format-check 在 `src/desktop.cpp:1764-1774` 有缩进违规，退出 1。新版本的诊断见[当前状态](CURRENT_STATUS.md)。格式门仍要求退出 0，不得写成已通过。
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

### REQ-033 可选三数据包计算环境（2026-10-22，先登记）

当前任务机器 `C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat`：Python `C:/Python312/python.exe` 输出3.12.6；68项既有CFD Python测试通过。当前注册WSL为Ubuntu-22.04（Linux5.15.146.1），不是上文历史Ubuntu24.04；尚无OpenFOAM、Chrono。默认Qt工具链不在本工作树，不能挪用历史结果。

拟新增**仅离线实验使用** Ubuntu官方jammy/universe包 `openfoam=1912.200626-1` / `libopenfoam=1912.200626-1`（GPL-3.0，传递系统库另有各自许可证）；不是升级/替代历史OpenCFD v2606依赖。用途：REQ-033原创简化车身三维RANS计算。安装入口为 `wsl -d Ubuntu-22.04 -u root -- apt-get install --no-install-recommends openfoam=1912.200626-1 libopenfoam=1912.200626-1`；不升级整个系统、不改默认发行版或网络设置。预计26个新包，apt模拟显示0升级/0移除。

来源 `http://archive.ubuntu.com/ubuntu/pool/universe/o/openfoam/`；apt元数据SHA256：openfoam `8aef2ca77087a8390afec06d5704a6f25d361c0eb8df60cf2220f1ad22b76d1f`、libopenfoam `05f26f9ad862436a3f92068f2d865e5033c8d5152bb7bba489769d3383252916`。固定记录 `tools/simulation_data/runtime.json`。路径预期 `/usr/bin/{blockMesh,checkMesh,simpleFoam}` 与发行版库目录，必须安装后核对。验证入口：版本/ldd、原创case的blockMesh→checkMesh→simpleFoam；受影响仅 `tools/simulation_data` 可选CFD命令，A/B只需已验证Python标准库。

初始状态：待安装/未验证。后续实际结果追加，不以本登记代替可执行性证明。

第一次安装失败：旧 apt 索引引用的 `libevent-pthreads-2.1-7=2.1.12-stable-1ubuntu0.1` 返回404；原始失败不算安装通过。刷新索引后唯一必需已有包升级为 `libevent-core-2.1-7` 的 `.1`→`2.1.12-stable-1ubuntu0.2`，新pthread配套同版本；登记后固定这两个版本再安装，OpenFOAM固定版本不变，其余93个可升级项不升级。此系统库仅因MPI的已声明依赖引入；不更改网络或WSL默认配置。WSL已有Python3.10.12（PSF）仅作标准库进程计时/资源回执助手；主生成器仍Python3.12.6，helper不引入pip包。

第二次安装退出0：26新包、1个上述配套库升级，约465MB；`dpkg-query`核实固定版本，完整27包版本清单见runtime.json。裸simpleFoam首次报缺etc/controlDict；根因是Debian安装布局需要显式`WM_PROJECT_DIR=/usr/share/openfoam`与`FOAM_ETC=/usr/share/openfoam/etc`，不依赖用户shell启动文件。设置后`simpleFoam -help`为1912/patch200626，ldd未见缺失库。源码使用这些显式环境变量，单核执行。

实际原创case `H1.2-V20-B5-h0.15-m1`：blockMesh→checkMesh→simpleFoam→postProcess(writeCellCentres)全部退出0，Mesh OK、15132cells、1000迭代；墙钟30.868s、子进程峰值RSS118436KiB；六分量力/矩和p/U/k/omega/C场存在且已解析。回执在`external-cfd/req033/cfd-cases-r1/`，不是历史v2606复验、不是主应用接入或CFD科学达标。Windows主机WSL警告stderr采用非UTF8编码；路径助手仅解码Linux stdout，保留诊断字节，不把混合编码当作路径。

### REQ-029 / DES-022 可选实验室 runtime（2026-10-20）

初始登记为待安装/未验证；下方保留本机实际安装验证结果。仅用于 `tools/mcp_lab`，不进入默认 C++/Qt 构建。
解释器固定项目 Python 3.12.6；目标 Windows x64 cp312；隔离位置
`experiments/mcp-lab-runtime/.venv`。直接候选：

| 固定包 | 用途 | 固定来源 | 许可 |
|---|---|---|---|
| mcp==2.3.0 | 官方 SDK v2 / 现代 server/discover；HTTP 随 SDK 实际依赖 | https://pypi.org/project/mcp/2.3.0/ | MIT |
| pywin32==312 | Windows Job Object 及进程身份检查 | https://pypi.org/project/pywin32/312/ | PSF-2.0（发行元数据另核） |
| jsonschema==4.26.0 | JSON Schema 2020-12 严格契约 | https://pypi.org/project/jsonschema/4.26.0/ | MIT |

安装入口拟为 `tools/mcp_lab/install.ps1`；解析入口
`tools/mcp_lab/runtime_lock.py`，保留 pip report 原件，完整传递依赖版本、下载来源、
SHA256 与许可写入本模块锁文件，安装使用 `pip install --require-hashes`，随后
`pip check`、`python -m tools.mcp_lab doctor --offline --json` 和 unittest。
首次解析与本机验证结果在本节后续追加，未核实前不称已接入或 live 通过。

本机执行结果（原件 `experiments/mcp-lab-qa/foundation/20261020T042137859Z/`）：
项目 Python 3.12.6 建独立 venv，pip 24.2；官方 PyPI 完整解析 29 个二进制包，
锁为 `requirements-win-cp312.lock`（SHA256 `6feea4633bec30ba2f377824e17d9ea2c5a608d1e33433e6a8eb701c05e9725c`）。
`pip install --require-hashes` 与 `pip check` 均退出0；未升级 pip，未静默改直接候选。
HTTP 实际为 httpx2/httpcore2 2.15.1；全部发行 URL/hash/许可标签和许可文件哈希在
`tools/mcp_lab/runtime-packages.json`。pywin32 发行元数据许可为 PSF。

第三轮自动 QA：离线 doctor、39/39 unittest、真实基础 CLI/DB 和 git diff --check
均退出0；后续补入固定 Codex CLI 身份/Host与Origin拒绝/并发领取专项后的 final 原件另存同根。
doctor 的现代链为官方 SDK v2.3.0 + httpx2 ASGI 诊断，实际 `server/discover`，
不是应用服务或宿主协议验收。现有 vehicle_cli 只运行 --help 并记录 hash，
没有把既有二进制当成本 candidate 新构建。Codex 原生 exe 仅 --version/hash，
身份固定于 `tools/mcp_lab/codex-cli.json`；宿主实际 legacy 接入/live/heartbeat 均 not_run。

原始失败保留：首次 doctor 的空 Job Object 名 API 错；第二轮 Host 无端口 421；
35项测试/13错误（lease INSERT占位符与冻结异常 traceback）；锁生成的 CRLF/hash 差异；
两个逻辑 Python 命令因 venv redirector 实际成为四个 OS 进程。修正后按 Job Object
实际活动进程数0确认清理，不按假定两个PID判成功。Host/Origin保护始终保留默认严格校验，
诊断使用实际端口127.0.0.1:8765，不做泛域或关闭保护。独立实现复核/科学验收尚未执行。

G003 无模型集成与 CLI 收尾实测（2026-10-20；不覆盖上述历史）：
`experiments/mcp-lab-qa/integration/20261020T065524Z/final-full-v2/` 的当前全集
76/76 unittest，329.317 秒；`doctor --offline --json`、`pip check` 及 13 条基础
CLI/DB 检查均符合预期，整体 QA 退出0。定向真实 CLI/资源 7 项先通过；首次全集
75项/1error（受控短命子进程映像查询 WinError5）及此前 D4 反例完整保留同根。
QA 全集子进程超时显式扩大为600秒，普通 QA 命令仍180秒；生产120/300/1800秒限额不改。

当前可选工具已接已实证新构建 C++ CLI（SHA256
`d6c10daf971fbf299936e7c6b9b6b24de34c7fddb3ee99e22f7964957e2ac745`）、
五路径（dynamic d1/d2分别执行）的 CSV/manifest/native replay、按模式 oracle 与实际三网格
绑定/源码方法哈希/最多10次且计入配额的归约、管理员本地 source-approve 原件与许可审批
哈希核准。假 catalog 只在隔离软件 fixture，不是 baseline/科学来源。
共享 MCP 使用官方 SDK2.3.0 streamableHTTP/真实 TCP 双客户端；现代2026-07-28与
官方SDK legacy2025-11-25（仅已核验mcp/0.1.0）分列，不能据此宣称 Codex host 兼容。
独立 CLI 已实跑 create→不打印token的issue-token→serve --host 127.0.0.1→真实HTTP
submit/get/replay；本地run-pending、status --job-id完整结果和replay有界等待/幂等均实测。
全局mutex被占用时本地worker入口拒绝，不偷接另一campaign；服务内通过HTTP走同store。

Windows JOB_LIST 原子入Job、挂起后绑定身份再Resume、KILL_ON_CLOSE、实际内存/日志/CSV/
存储/取消/硬崩溃清理已测试。D4修复后receipt.complete仅在native退出0、根/全部受控句柄退出
和Job active=0且无错误时成立；真实C++退出0但注入最终确认不可用的反例返回未确认且complete=false。
观察子进程先对同一打开句柄确认Job归属并读创建FILETIME；映像查询拒绝时null+原因并重查，
不填白名单哈希；根进程持久身份、恢复与共享doctor仍严格要求实际映像/哈希。
当前CLI服务QA采用作业终态后受控Job终止，再本地对账；G004 stop/优雅停止未实现/未验收。

该轮197个PID/创建身份无活动自有项、8个端口空、8个Store子进程join完毕，4个实际CLI库
integrity=ok/runningAttempts=0/ownedLeases=0/modelCalls=0；清理原件resource-cleanup.json。
父线程同C++源码/二进制的203/203和format0原件可复用：
`experiments/mcp-lab-qa/integration/cpp-regression/20261020T062434Z/`，本轮未重复build。
REV-035只覆盖固定parent snapshot；本轮CLI/回执增量交独立delta复核，科学状态仍unvalidated。
LangGPT prompts、模型/live、宿主隔离与heartbeat仍未实现或not_run；后续heartbeat每30分钟
一有限批次、第三模型disabled，不将内容草稿/入口假设计作运行证据。

### TASK-008 新 CLI 身份与存储容量统计竞态修复（2026-10-23）

`tools/mcp_lab` 的 TASK-008 增量：新固定原生 CLI 身份、缺失 exe 检查与存储容量统计扫描竞态修复，及 `test_processes.py` 崩溃夹具对 `create_suspended` 新增 `environment` 关键字的兼容。模型单家族（DeepSeek Pro/high），第三模型 disabled，`scientificStatus=unvalidated`。
测量时 Candidate 4b139371391de96bc0c8864fb942f2d0cff899e98f2785f4c30a3d8ce899323b。
最终跨家族复核待办：父线程独立测量不替代跨家族独立复核门（AGENTS.md 把关 1/2），本增量暂标单家族 unvalidated。

新 CLI 身份（`tools/mcp_lab/codex-cli.json`）。旧 `0.163.0-alpha.10.2` / 相对路径
`896a0166b774037a` / SHA256 `f6dbf48cb7…` 身份保留为历史证据，未覆盖：

| 项 | 实测 |
|---|---|
| 相对路径 | `OpenAI/Codex/bin/a96ca4c1eee0cf35/codex.exe` |
| 版本输出 | `codex-cli 0.163.0-alpha.11.1` |
| SHA256 | `e757246b4de87359e660647fa9514955a0971ff6a30affdd8c145d1d5ece7b84` |

实际 exe 存在且 hash/version 吻合（`doctor --offline` 的 `codexCli.status=pass`）。
`model_isolation.fixed_cli()` 与 `doctor.codex_cli_probe()` 增加缺失 exe 检查，均抛
`dependency_missing`；错误文本分别区分 missing / hash changed / version mismatch，避免 CLI
不存在时错误 hash/version 测试假通过。固定 CLI 未知参数实测退出 2 拒绝
（`task008-parent-cli-compat-01/unknown-option.process.json`，Job active0 / rootExitConfirmed=true）；
`task008-parent-cli-compat-01/doctor.command.json` 仅证明离线 doctor exit0。

存储容量统计竞态修复（`native_process.py`）：`stored_bytes` 原先用 `path.is_file()`，在 rglob
枚举出 `.partial` 后发生 rename 时 `is_file` 内部吞掉 FileNotFoundError 返回 False，导致退出
时最终检查确定性低估存储为 0。改为每项一次严格 `path.stat()` + `S_ISREG` 判定，缺失冒泡给
有界重扫：最多 3 次 FileNotFoundError 重扫，仍不稳定抛 `resource_exhausted`（不返回低估数字）；
`PermissionError` 等其它错误冒泡，不放宽账务与存储上限。

测试兼容（`test_processes.py`）：`atomic_crash_owner` 的 `hard_crash` 原签名未接收
`create_suspended` 新增的 `environment` 关键字，抛 TypeError 后 observer EOF、崩溃注入未触达；
改为 `hard_crash(argv, directory, handles, job_handle, *, environment=None)` 并原样转发
`environment=environment`，保留原挂起原子入 Job 后 `os._exit` 崩溃点与全部断言。fixtureSHA
`f15daa1007c81a427c2c7f6e35a7e7a65d2745bd9b39e5660206fcad95f87923`。

实测结果（父线程独立执行）：
- 身份 5/5（0.965s）、存储 4/4（0.007s）exit0：`experiments/mcp-lab-qa/task008-parent-regression-01/`。
- 22 项 native 两模式最终：普通 22/22（245.903s，`task008-parent-native-normal-01`）、
  保留 22/22（260.123s，`task008-parent-native-preserved-01`），运行前后源码与 tests 稳定，均绑
  定 Candidate `4b139…323b`。
- 崩溃夹具定向补验：普通 + 保留各 1/1 exit0（`task008-parent-crash-fixture-01`）。
- host-02 exit0（`task008-parent-host-02`，campaign `ad759e88-7ea4-4380-8579-068c78f6c0da`，
  DB integrity ok / running0 / leases0 / modelCalls0，项目 config 原先不存在现已恢复不存在，
  8765 closed；actualProtocolVersion 2026-07-28，receiptId `a02a874b-0800-4706-a22a-1924c489a561`）。
  host-01（`task008-parent-host-01`）为旧候选历史。
- 最终清理（`task008-parent-final-cleanup-01/audit.stdout`）：73 回执，170 身份
  （166 absent、4 已复用非自有），活动自有 0，8765 closed。

保留的 RED（修复动机，不被后续通过覆盖）：
- rename RED（确定性低估 0）：`task008-parent-rename-red-01/rename-old-behavior.*`，旧行为确定性返回 0 而实际
  应为 5000，expected exit1。
- 保留证据模式原始 2 errors（`task008-local-01/native-preserved.*`）：FileNotFoundError
  （扫描中 `.partial` 被 rename 时抛错），不是低估 0；低估 0 是上面独立的确定性 rename RED。
- 20 项受影响进程/协议回归：原批次 19 pass + 1 旧夹具不兼容
  （`task008-parent-affected-01/affected-20.stderr`，非运行时存储修复失败）；定向修复后仅重跑该
  单用例普通+保留各 1/1，不伪称整组 20 重跑。

### TASK-010 原生 CLI 自动更新身份再登记（2026-10-23）

Codex CLI 自动更新后旧身份登记路径 `OpenAI/Codex/bin/a96ca4c1eee0cf35/codex.exe`（`codex-cli 0.163.0-alpha.11.1`）已被删除，原登记不再存在。仅更新身份登记，不改原生协议、模型路由或 live 门。

| 项 | 新实测 |
|---|---|
| 相对路径 | `OpenAI/Codex/bin/37f54d68e5533a51/codex.exe` |
| 版本输出 | `codex-cli 0.163.0-alpha.11.2` |
| SHA256 | `c81ed464e5e7cafd09a5fa26af390c480bed8e9fab2a87a54b285fbd56e7122a` |

- 来源：Codex 自动更新（无安装命令，本机自动轮换）。
- 许可：沿用 `codex-cli` 的 MIT。
- `2d8a5d5756dbf318` 目录无 exe，不登记。
- 用途/边界不变：仅离线 version/hash 核对；host 协议、模型身份与 live 隔离仍 not_run。

### TASK-011 新 CLI 用户级 MCP 枚举的宿主兼容评估（2026-10-23）

只读证据：新 CLI（`37f54d68e5533a51`，11.2）在本机执行 `codex mcp list --json` 返回 7 项：6 项启用（context7=streamable_http https://mcp.context7.com/mcp；grep_app=streamable_http https://mcp.grep.app；cua_repl、node_repl、git_bash、lsp 均为 stdio）+ 1 项禁用（codex_app）。原始字节 7210、SHA-256 `c2fb9774e204f7ecd915432d0670dce13188e5841983146be653c0a7cac4be4e`，归档于 `experiments/mcp-lab-qa/task011-impl-01/`。用户级 `~/.codex/config.toml` 的 `mcp_servers` 仅 `node_repl`，其余来自插件/应用/内置来源。

判定：不添加白名单。6 个启用项中含两份外部 HTTPS（context7、grep_app）与两份第三方插件（git_bash、lsp），不满足“本地/本地主机/静态 CLI 内置类目全部认可”的前提；`foreignEnabledCount != 0` 的严格拒绝语义保持不变，按 ARCH 记录，未削弱任何既有断言。

实现：`host_list.py` 仅把原有解析/拒绝逻辑拆为纯函数 `evaluate_listing`/`require_isolated`（行为与顺序不变）；新增 `tests/mcp_lab/test_host_list_user_level.py` 与 `host_mcp_list_user_level.json`，固定 7 项枚举、外部传输类别、`host_incompatible` 与 `native MCP list did not expose registered project target` 文本，并验证“仅项目目标通过、任一未登记启用项仍拒绝”。

验证（真实 LOCALAPPDATA，固定 Python）：`test_host_native` 普通模式 exit 1（`mcp-list.projection.json` 观测 `targetCount=0, foreignEnabledCount=0`，命中同一 host_incompatible）；保留证据模式 exit 0（`targetCount=1, foreignEnabledCount=0`）。受影响子集普通/保留均 exit 0：`test_host_origin`、`test_host_config`、`test_host_probe`、`test_host_rpc_notifications`、`test_host_auth_acl`、`test_host_list_user_level`。新护栏 4/4 exit 0。未跑 schedule/campaign/automation，未派生代理，未发起真实模型调用；科学状态 unvalidated。

每次补：日期、任务/用途/原因、旧版、新固定版、来源及安装命令、项目路径、许可、状态（待安装/已安装/已验证/已集成）、版本输出、验证命令和退出码。保留当前失败和身份差异，不用历史成功覆盖。许可标签参考 tools/versions.json；发行再单独核对再分发权，不下载或提交厂家 CAD。

### REQ-059 Three.js 独立工作台（2026-10-30，安装前登记）

本阶段使用新隔离副本与 `workbench/`，不替换默认 C++/Qt 工具链。用户明确要求 Three.js 迁移。当前本机重新读取 Node.js `v24.20.0`、npm `10.9.2`、Python `3.12.6`；后两者与本页历史参考一致。Node标准库用于本地服务/测试，Python标准库用于独立计算核验，不需第三方Python包。

| 固定候选依赖 | 用途 | 许可 | 来源 / 路径 |
|---|---|---|---|
| `three@0.180.0` | Three.js三维渲染运行时 | MIT | npm官方registry / `workbench/node_modules` |
| `@types/three@0.180.0` | Three.js TypeScript类型 | MIT | 同上 |
| `typescript@5.9.3` | 编译与静态类型检查 | Apache-2.0 | 同上 |

安装入口（在 `workbench/`）：`npm install --save-exact three@0.180.0`、`npm install --save-dev --save-exact @types/three@0.180.0 typescript@5.9.3`。传递依赖和完整性由 `package-lock.json` 固定；干净检出使用 `npm ci --ignore-scripts`。不得假设agent浏览器或未固定全局npm包是项目构建前提。

初始状态：待安装/未验证。拟定检查入口 `npm run build`、`npm test`、Python独立reference测试，实际脚本与退出码随后记录。真实界面另用本机浏览器交互核验；浏览器连通工具只是本轮QA设施，不进入工程依赖。

安装阶段实测：普通沙箱npm解析DNS报 `ENOTFOUND`，正规网络权限升级后固定包安装成功（10包），没有换源或升级版本。根线程随后在 `workbench/` 执行 `npm ls --depth=0` 退出0，读回 three0.180.0、@types/three0.180.0、typescript5.9.3；`package-lock.json`记录官方registry URL/integrity及传递依赖许可。此时仅证明安装/版本，不代替后续构建和应用验证。Node直接执行新model默认30s案例产生601对样本，计算正常返回；完整软件与界面检查另见本轮执行记录。

最终集成实测（REQ-059，源码a34b162）：`npm run check`退出0，TypeScript通过、Node24/24、Python20/20；独立源码归档解压目录中`npm ci --ignore-scripts --no-audit --no-fund`安装10个固定包、`npm run build`退出0。Node本地服务与Python真实HTTP复算12项通过；本机浏览器已核验初轮运行/暂停/继续/模式切换，但下载等待被用户中断，最终GUI全流程未完成。依赖状态为已安装/已验证/已集成；科学状态不变。详见 [最终交付记录](experiments/THREE_WORKBENCH_FINAL_20261030.md) 的实际命令、源身份、失败与证据，不将工程依赖集成等同科学验收。
