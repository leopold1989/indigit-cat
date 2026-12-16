# 本地构建入口

按任务选择入口。只做 [RD72 预览](../tools/design_study/README.md#rd72)时，无需编译 C++、安装 Qt 或启动服务。浏览器实验和造型见 [Three.js 工作台](THREE_WORKBENCH.md)。构建与分发的候选平台、已知阻塞和 Windows 打包恢复条件见 [Linux/Mac 替代参考环境](REFERENCE_ENVIRONMENT.md)。

<a id="design-study"></a>

## 验证并安装 Python 设计研究工具

从源码根目录运行。下面使用[已登记的 Windows 工具](ENVIRONMENT.md)，示例假设 SDK 在仓库的 `tools` 下。使用独立工作树时，将 `$sdk` 改为已核实的工具目录。选择本次独占的空构建目录和全新安装前缀，逐条检查退出码。

```powershell
$sdk = (Resolve-Path './tools').Path
$py = 'C:/Python312/python.exe'
$cmake = "$sdk/.venv/Scripts/cmake.exe"
$ctest = "$sdk/.venv/Scripts/ctest.exe"
$build = '../evidence/study-check'
$prefix = [IO.Path]::GetFullPath((Join-Path $PWD '../evidence/study-install'))
$env:PATH = "$sdk/qt/Tools/mingw1310_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = "$sdk/qt/Tools/mingw1310_64/lib/gcc/"
& $py --version
& $cmake -S . -B $build -G Ninja -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON -DVEHICLE_INSTALL_DESIGN_STUDY=ON -DVEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON -DPython3_EXECUTABLE="$py" -DCMAKE_CXX_COMPILER="$sdk/qt/Tools/mingw1310_64/bin/g++.exe" -DCMAKE_MAKE_PROGRAM="$sdk/.venv/Scripts/ninja.exe"
& $ctest --test-dir $build -R '^design_study\.python$' --output-on-failure --no-tests=error
& $cmake --install $build --prefix $prefix --component design_study
```

`VEHICLE_ENABLE_DESIGN_STUDY_TESTS` 与 `VEHICLE_INSTALL_DESIGN_STUDY` 相互独立，默认关闭。前者需要 `BUILD_TESTING=ON` 和 Python 3.12.6，注册一个 CTest 项，运行 `tests/design_study` 下的测试并提供安装检查所需的工具路径。只运行 `unittest discover` 可能跳过安装检查。后者复制显式文件清单，安装本身不需要 Python。

用同一个 PowerShell 从安装目录验证导入。`PYTHONPATH` 在示例结束时恢复。此检查不会启动求解器。

```powershell
$oldPath = $env:PYTHONPATH
Push-Location $prefix
try {
    $env:PYTHONPATH = Join-Path $prefix 'share/vehicle'
    & $py -B -m tools.design_study road-load --help
} finally {
    Pop-Location
    $env:PYTHONPATH = $oldPath
}
```

该组件不含解释器、`vehicle_cli` 或原生构建收据。完整构建和安装另见[工具说明](../tools/design_study/README.md#install)。

## 全仓格式检查

格式目标使用 clang-format 18.1.3。Windows 发行物和核验步骤见[环境清单](ENVIRONMENT.md#format-windows)，Linux/Mac 见[替代参考环境](REFERENCE_ENVIRONMENT.md)。在配置命令中显式指定 `-DCLANG_FORMAT_EXE=<已核验的绝对路径>`，再执行 `cmake --build <构建目录> --target format-check`。核对退出码和实际版本，避免从 PATH 误选工具。

## Linux：快速检查与长测

使用现有 CMake/Ninja 和 C++20 编译器，固定为 `Release`；下面的 Linux 配置不构建 Qt 桌面端：

```sh
cmake -S . -B build-linux -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON
cmake --build build-linux --parallel 2
ctest --test-dir build-linux -L '^fast$' -j 2 --output-on-failure --no-tests=error --output-junit fast.xml
ctest --test-dir build-linux -L '^long$' --output-on-failure --no-tests=error --output-junit long.xml
```

`a7e4f38` 的 Linux Release 复验注册 379 项：372 项 `fast`，7 项 `long`，未标签 0。该轮 `fast` 372/372、71 s；`long` 七项都得到最终断言并通过。机器、编译器和逐项耗时见[当前状态](CURRENT_STATUS.md)。可用 `ctest --test-dir build-linux -N -L '^fast$'` 和 `-N -L '^long$'` 查看实际清单；额外启用的组件会增加注册项。`long` 包含 `prototype_drive.coupled_pitch`、`prototype_powertrain.integration_refinement` 以及 `suspension` 的 `static_equilibrium`、`accel_brake`、`left_right`、`coupled_energy`、`refinement`。`CMakeLists.txt` 把这七项标为 `RUN_SERIAL`，默认超时 3600 秒，`coupled_pitch` 和 `refinement` 为 7200 秒。超时仍是未取得最终断言，不能记为通过。物理输入、步长、断言和容差均未修改。

`prototype_drive.coupled_pitch` 在 CTest 中设置 `TASK13_QA_CHANNEL=ctest`，中间轨迹写入该构建目录的 `Testing/Task13/ctest`（`CMakeLists.txt` 的 `TASK13_EVIDENCE_DIR`），不写入源码树里的历史证据。

## Windows Qt 本机编译与启动

> 以下是历史构建身份和路径。使用前核对目标工作树 HEAD、分支、修改、盘符映射及二进制身份；目录存在不证明仍在当时的分支或包含当时二进制。

### 本机查看版本记录（2026-10-28）

原创车身/I4 源码归档提交为 `b067c2e`；以下为本机路径与验证快照。最新 Git 集成状态以 main 历史为准。

- 源码：`C:\Users\94720\.codex\worktrees\vehicle-view-20261027`，分支 `feat/sculpted-body-teaching-engine-20261027`，基于本地 `main` 提交 `b6609c0`，包含本轮原创车身与 I4 工作台修改；不能再把该 exe 视为原始 `b6609c0` 二进制。
- 构建目录：`C:\Users\94720\.codex\worktrees\vehicle-view-20261027\build-view`。
- 程序：`build-view\vehicle_desktop.exe`。此版本包含 HUD 和顶栏“造型与发动机”入口，可用 `--model-studio` 直达新工作台；`D:\数字汽车` 工作目录中的其他未提交修改不在该版本中。
- 构建配置：Release、Ninja、MinGW GCC 13.1.0、Qt 6.8.3、CMake 3.31.6；桌面与新单测目标构建退出 0。2026-10-28 定向检查 `scene.studio_model`、`desktop.model_studio`、`desktop.inspection_qa` 三项通过，格式检查通过；未运行完整测试集。21 组工作台截图位于 `build-view/model-studio-qa/`。
- 本次 `R:` 指向 `D:\数字汽车\tools`。这是现有映射，使用前应核对其目标；不要覆盖已有盘符。该路径包含工具链，应保留。

### 重新配置与构建

在 PowerShell 中执行。下面的示例使用本次 ASCII 路径的检出和已经核对的 `R:` 映射；换机器或检出时须替换这两个路径。Unicode 项目路径和 MinGW SDK 的组合可能导致链接器路径问题。

```powershell
# 首先检查现有映射；R: 必须指向 D:\数字汽车\tools。
rtk subst
$src = 'C:/Users/94720/.codex/worktrees/vehicle-view-20261027'
$build = "$src/build-view"
$env:PATH = "R:\qt\6.8.3\mingw_64\bin;R:\qt\Tools\mingw1310_64\bin;$env:PATH"
$env:GCC_EXEC_PREFIX = 'R:/qt/Tools/mingw1310_64/lib/gcc/'

rtk R:/.venv/Scripts/cmake.exe -S $src -B $build -G Ninja `
  -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=ON `
  -DCMAKE_CXX_COMPILER=R:/qt/Tools/mingw1310_64/bin/g++.exe `
  -DCMAKE_MAKE_PROGRAM=R:/.venv/Scripts/ninja.exe `
  -DCMAKE_PREFIX_PATH=R:/qt/6.8.3/mingw_64
if ($LASTEXITCODE -ne 0) { throw 'CMake 配置失败' }
rtk R:/.venv/Scripts/cmake.exe --build $build --target vehicle_desktop vehicle_studio_model_tests --parallel 6
if ($LASTEXITCODE -ne 0) { throw '桌面程序构建失败' }
```

需要运行测试时，先构建相应目标。本轮命令为 `rtk R:/.venv/Scripts/ctest.exe --test-dir $build -R '^(scene.studio_model|desktop.model_studio|desktop.inspection_qa)$' --output-on-failure`；完整集需先构建全部测试目标。不能把历史测试结果当作本次结果。

### 启动

在以上 PowerShell 环境中：

```powershell
$env:QT_PLUGIN_PATH = 'R:\qt\6.8.3\mingw_64\plugins'
$env:QML2_IMPORT_PATH = 'R:\qt\6.8.3\mingw_64\qml'
rtk powershell -NoProfile -Command "Start-Process -FilePath '$build/vehicle_desktop.exe' -WorkingDirectory '$src' -ArgumentList --model-studio"
```

上述方式使用本机 Qt SDK，适用于开发机。交付给其他机器应按 `docs/ENVIRONMENT.md` 使用 `windeployqt` 并验证部署；不要只复制 exe。

### 构建目录清理边界

`build*` 目录中的 `CMakeFiles`、`.qt`、生成器缓存、目标程序和动态库可重新生成。历史 `Testing`、截图、报告、实验输出和其他证据可能与构建缓存同目录，清理时应先识别并保留；不要递归删除整个目录以免丢失这些原件。正在运行的程序对应构建目录、`tools/` 工具链和 `tools/thirdparty` 不属于本次清理对象。
