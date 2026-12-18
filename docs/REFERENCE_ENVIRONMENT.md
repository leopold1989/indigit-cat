# #29 / Task 34：替代参考环境与运行手册

**2026-12-16 核对。** [#29](https://github.com/leopold1989/indigit-cat/issues/29) 和 [#14](https://github.com/leopold1989/indigit-cat/issues/14) 已关闭。已有两份无 Qt 核心包的本机运行记录，独立干净目标机、缺依赖负例和 Windows 桌面发行仍缺证据。冻结的 [验收条件](ACCEPTANCE_CONDITIONS.md) 沿用原文。

| 记录 | 已核对的工程结果 | 边界 |
|---|---|---|
| [2026-11-14 初始盘点](../.omo/evidence/remaining-prototype-tasks-20261111/issue29-reference-environment/README.md) | 当时基线 `4c38647` 已有 [#23 测试分层](https://github.com/leopold1989/indigit-cat/issues/23#issuecomment-6852159213)，当时未执行参考构建和打包 | [旧版前置表述](https://github.com/leopold1989/indigit-cat/blob/40b2c7790c520db00cfb2cf53e60890162e591cd/docs/REFERENCE_ENVIRONMENT.md)保留了当时的阻塞。后来 [#32 已合入](https://github.com/leopold1989/indigit-cat/issues/14#issuecomment-6913744541)，#14 只验收指定八个文件 |
| [Mac 核心包回执](https://github.com/leopold1989/indigit-cat/issues/29#issuecomment-7232941459) | 源码 `189e17a`，Release 构建、18.1.3 格式检查、安装布局和 ZIP 检查通过。解包后 15/15 文件字节一致，11 行重放的最大归一化差为 0 | [证据提交](https://github.com/leopold1989/indigit-cat/blob/a7c440d69836a91fc6951aff08fa8f8eb64a844d/.omo/evidence/issue29-mac-core-package/REPORT.md)只覆盖当时的 Mac 和指定源码 |
| [WSL Ubuntu 24.04 最终回执](https://github.com/leopold1989/indigit-cat/issues/29#issuecomment-7318628264) | 源码 `14957c6`，390 项快测、7 项长测和 18.1.3 格式检查通过。600 s、1 ms 的两种模型各测三次，核心 ZIP 解包 15/15 文件一致 | [原记录](https://github.com/leopold1989/indigit-cat/blob/a5b0b8df79b6eb6b850488007fab7e7f2ea0e6d4/docs/evidence/local-issues-20261202/29.md)标为 PARTIAL。同一 WSL 中清空继承环境不能证明独立目标机可用 |

以下是 2026-11-14 为复跑保留的环境与命令。使用时重新核对提交、工具、目录、测试清单与授权。RD72 的 Windows Python 组件安装和全仓格式检查另见[环境清单](ENVIRONMENT.md)，不计作桌面分发验证。

## 1. 候选工具链与已测盘点

| 项目 | Linux 候选：待在目标机执行 | Mac：2026-11-14 只读实测 |
|---|---|---|
| OS、架构、资源 | Ubuntu **24.04 LTS x86_64**；候选基线发布前还须记录实际镜像标识/摘要、内核、CPU 型号与核数、可用内存和限制。采用 [ENVIRONMENT](ENVIRONMENT.md) 已记录的发行版系列；[历史 Linux 摘要](CURRENT_STATUS.md)只说明 Linux、4 CPU，未确认就是此镜像。 | macOS 26.7.3 (25G342)，Darwin 25.6.0 x86_64；MacBookPro16,1，Intel i9-9980HK、8 核 / 16 线程、32 GiB。 |
| 编译器、SDK | GCC/G++ **13.3.0**，C++20；发行版系统头与 libc，记录包版本。 | Apple clang **21.0.0**（clang-2100.1.1.101），macOS SDK **26.5**，CLT 安装回执 **26.6.0.0.1781586589**。 |
| CMake / CTest / CPack | **3.28.3**；编译器和 CMake 版本来自历史 Linux 摘要。 | **3.31.6**，共享工具根下 `.venv/bin/{cmake,ctest,cpack}`。 |
| Ninja | **1.11.1** 原生程序；历史 Linux 摘要只写 Ninja，固定版本是候选选择，依据现有工具清单的 1.11.1 系列。 | **1.11.1.git.kitware.jobserver-1**，`.venv/bin/ninja`，发行包 **1.11.1.3**。 |
| Python / clang-format | CPython **3.12.6**（历史 Linux Workbench 已用）；clang-format **18.1.3**（#14 固定验证版本）。候选机器与路径仍待核对。 | CPython **3.12.6**，`python/cpython-3.12.6-macos-x86_64-none/bin/python3.12`；常规工具根内未找到 formatter，已核验 #14 私有临时工具 `18.1.3` 可复用（版本和 SHA-256 匹配历史回执）。 |
| Node / npm | Workbench 可选；若执行，按 `workbench/package.json` 固定 **24.20.0 / 10.9.2**；不用于核心门。 | **24.20.0 / 10.9.2**，`node/bin/{node,npm}`；版本检查未读用户 npm 配置。 |
| 配置、Qt | `Release` + `VEHICLE_DESKTOP=OFF` + `BUILD_TESTING=ON`；无 Qt 依赖。 | 同配置仅为后续候选。共享工具根 `qt/6.8.3` 只有空目录，在限定范围内未找到 qmake、qtpaths、macdeployqt 或 CMake SDK 版本文件；Qt 6.8.3 未核实。 |

Mac 表中相对路径基于 `/Users/wuray/Downloads/digit-cat/project/tools`；其他查找根仅 `/usr/local` 和 `/Library/Frameworks`，系统探测使用 Apple 自带入口。缺失仅指这次查找的目录和深度。另按 #14 回执核对了既有私有路径 `/private/tmp/issue14-format-20261113/tool/clang_format/data/bin/clang-format`：版本为 **18.1.3**，SHA-256 为 `9a86b62fabad710562090621f7e75f6663b3455b3dc10b9625f78abdba85d9ac`，随附 wheel 元数据声明 `Apache 2.0`，`LICENSE.md` 和 `COPYING.md` 均存在。该路径为临时工具前缀，后续使用前重核版本、哈希和许可元数据。工具许可依据与原始回执见 [inventory.json](../.omo/evidence/remaining-prototype-tasks-20261111/issue29-reference-environment/environment-inventory.json) 和 [命令记录](../.omo/evidence/remaining-prototype-tasks-20261111/issue29-reference-environment/environment-commands.txt)。本轮未批准再分发。历史 Windows 盘点的 LLVM **23.1.3** 是另一版本，不用于 #14 门。

后续候选依赖登记：如 Linux 镜像缺工具，先固定镜像与 Ubuntu 已签名仓的 GCC/CMake/Ninja 包版本及来源，记录实际安装命令与包许可证；Python 按 CPython 3.12.6 官方源码归档固定校验值、PSF 许可和私有安装前缀；formatter 按 #14 记录的 `clang-format==18.1.3` 固定发行物、平台以及 SHA-256（LLVM Apache-2.0 with LLVM exceptions；wheel 自身随附许可另查），只在批准的私有工具前缀安装。Linux 与 macOS 的发行物不得共用哈希。优先复用已验证工具；安装后以实际二进制路径、`--version`、许可及本手册的对应门复核。若需要 Qt 开发，先登记同平台 Qt **6.8.3** 原生 SDK、具体模块归档/校验值、许可和部署入口；Qt 仅在桌面路径使用。本轮未安装、未变更依赖文件，也不需要 agent 私有运行时。

## 2. 后续 Linux 核心 Release：同一源码、同一构建树

**后续授权且前置满足后执行。** 在干净、已核对提交的 Ubuntu 24.04 x86_64 检出根运行下方一条 Bash here-doc。约定已验证的标准工具位于 `/usr/bin`，CPython 与 formatter 位于下列候选私有前缀；机器实际位置不同，先记录绝对路径、版本和来源，再替换这些显式绑定。固定 `EXPECTED_HEAD` 为获准执行的完整 SHA，使用未存在的专属输出目录。默认 CTest 集保持原有可选测试开关关闭。

```bash
EXPECTED_HEAD=实际获准的完整提交SHA bash <<'BASH'
set -euo pipefail
export LC_ALL=C
src="$PWD"
b="$src/build-reference-linux-core"
cmake=/usr/bin/cmake
cxx=/usr/bin/g++-13
ninja=/usr/bin/ninja
py="$HOME/.local/reference-tools/cpython-3.12.6/bin/python3.12"
fmt="$HOME/.local/reference-tools/clang-format-18.1.3/bin/clang-format"

test "$(git rev-parse HEAD)" = "${EXPECTED_HEAD:?必须记录验收源码 SHA}"
test -z "$(git status --porcelain)"
test ! -e "$b"
. /etc/os-release
test "$ID:$VERSION_ID:$(uname -m)" = 'ubuntu:24.04:x86_64'
test "$("$cxx" -dumpfullversion)" = 13.3.0
test "$("$cmake" --version | sed -n '1p')" = 'cmake version 3.28.3'
test "$("$ninja" --version)" = 1.11.1
test "$("$py" -I -B --version)" = 'Python 3.12.6'
test "$("$fmt" --version)" = 'clang-format version 18.1.3'

"$cmake" -S "$src" -B "$b" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON \
  -DVEHICLE_INTERNAL_ORIGINAL_BODY=OFF \
  -DCMAKE_CXX_COMPILER="$cxx" -DCMAKE_MAKE_PROGRAM="$ninja" \
  -DCLANG_FORMAT_EXE:FILEPATH="$fmt" -DPython3_EXECUTABLE:FILEPATH="$py"
"$cmake" --build "$b" --parallel 2
BASH
```

保存上述命令和退出码、源码 SHA/洁净状态、OS/CPU/内存/负载、工具绝对路径及版本、`CMakeCache.txt`、构建日志和 CLI/worker 的 SHA-256。默认核心集的 `prototype_cli.stage_aero_fixture` 使用配置时选定的解释器。若运行可选 Python CTest，在**另一个**构建树绑定同一个解释器并启用相应的 `VEHICLE_ENABLE_{WORKBENCH_WORKER,DESIGN_STUDY}_TESTS=ON`，单列结果。可选 Workbench 单列报告，已有批准的锁文件安装后，用 **Node/npm 已核对的 bin** 放在 PATH 首位，执行 `(cd workbench && WORKBENCH_PYTHON="$py" npm run check)`。历史 Windows 专属跳过项和 Node 版本告警不能冒充本次结果。

Mac 如获批试跑核心，使用新目录 `build-reference-macos-core`，同样显式绑定共享根 `.venv/bin` 下的 CMake/CTest/CPack/Ninja、`/usr/bin/clang++`、表中 Python 路径和经核实的 **18.1.3** formatter 绝对路径；另传 `-DCMAKE_OSX_SYSROOT="$(/usr/bin/xcrun --sdk macosx --show-sdk-path)"`。记录实际版本和指纹，结果单列。当时只完成了 Mac 盘点，后续执行证据见页首。

## 3. CTest 覆盖与格式

在索引确认基线后，后续 shell 从检出根执行。全部标签清单、两组实际执行及格式都要有独立退出码和日志；某组失败仍记下另一组结果，不用重试覆盖原件。

```bash
b="$PWD/build-reference-linux-core"
cmake=/usr/bin/cmake
ctest=/usr/bin/ctest
"$ctest" --test-dir "$b" --show-only=json-v1 > "$b/ctest-all.json"
"$ctest" --test-dir "$b" -L '^fast$' --show-only=json-v1 > "$b/ctest-fast.json"
"$ctest" --test-dir "$b" -L '^long$' --show-only=json-v1 > "$b/ctest-long.json"
"$ctest" --test-dir "$b" -L '^fast$' -j 2 --no-tests=error --output-on-failure --output-junit "$b/fast.xml"
"$ctest" --test-dir "$b" -L '^long$' -j 1 --no-tests=error --output-on-failure --output-junit "$b/long.xml"
"$cmake" --build "$b" --target format-check
```

用 JSON 名称核对 fast、long 不重叠，且两者并集等于全量注册；对照 JUnit 和 CTest 日志按实际给出总数、pass、fail、skip（包括 not run / timeout 的具体状态）。long 逐项记录最终断言结果和耗时：`prototype_drive.coupled_pitch`、`prototype_powertrain.integration_refinement`、`suspension.static_equilibrium`、`suspension.accel_brake`、`suspension.left_right`、`suspension.coupled_energy`、`suspension.refinement`。使用项目定义的串行和超时（3600 s，pitch/refinement 为 7200 s），保留 `Testing/Task13/ctest` 本次产物；超时或仅注册不能算通过。fast 包含 `package.install_layout`，会在构建树执行安装，因此本轮也未运行。历史 `a7e4f38` 的 379 项（372 fast + 7 long）仅用于对照，不能代填。格式只认全仓目标 exit 0；当前记 **BLOCKED #14**，不得用 23.1.3、文件子集或修饰输出代替。

## 4. ACC 软件性能：600 s、1 ms、每模型连续 3 次

按[冻结 §3](ACCEPTANCE_CONDITIONS.md#3-其他性能条款)和 [PERF-001](evidence/PERF-001.md)，同一已核对的 Release CLI、同一固定默认燃油场景，分别连续执行 legacy 和 extended，各三次。先记录 CPU、RAM、当时可用内存、VM 限制、供电/电源方案、存储位置和后台负载；在独占机器上运行，避免与 CTest/构建并行。下列脚本每次以独立 Python 进程记录整进程墙钟、CPU 时间、峰值 RSS（Linux 为 KiB）和前后宿主负载，CLI 自带报告另计。保留每次命令、stdout/stderr、CSV、manifest 和 JSON 及失败样本。

```bash
set -e
b="$PWD/build-reference-linux-core"
py="$HOME/.local/reference-tools/cpython-3.12.6/bin/python3.12"
mkdir "$b/perf"
for model in legacy extended; do
  for n in 1 2 3; do
    "$py" -I -B - "$b/vehicle_cli" "$model" "$b/perf/$model-$n" <<'PY'
import json, os, resource, subprocess, sys, time
from pathlib import Path

cli, model, path = sys.argv[1:]
out = Path(path)
out.mkdir()
argv = [cli, "--model", model, "--powertrain", "combustion", "--duration", "600",
        "--step-s", "0.001", "--output", str(out / "run.csv"),
        "--perf-report", str(out / "run.json")]
before = os.getloadavg()
with (out / "stdout.log").open("w") as stdout, (out / "stderr.log").open("w") as stderr:
    start = time.monotonic()
    process = subprocess.run(argv, stdout=stdout, stderr=stderr)
    elapsed = time.monotonic() - start
r = resource.getrusage(resource.RUSAGE_CHILDREN)
(out / "process.json").write_text(json.dumps(dict(
    argv=argv, cwd=os.getcwd(), exitcode=process.returncode, wall_s=elapsed,
    cpu_user_s=r.ru_utime, cpu_system_s=r.ru_stime, peak_rss_kib=r.ru_maxrss,
    load_avg_before=before, load_avg_after=os.getloadavg()), indent=2) + "\n")
sys.exit(process.returncode)
PY
  done
done
```

逐次检查 exit 0、manifest 完成、`step_s=0.001`、`simulated_time_s=600`、`accepted_steps=600000`、正且有限的 `wall_time_s`，并核对 `realtime_ratio = simulated_time_s / wall_time_s >= 1`。每次都达门；不能用平均值抵消失败。CLI 计时含逐步 CSV 写入，不含清单哈希；完整进程墙钟另记。Mac 若另测，RSS 单位为字节，须在采集时改字段并记录。核心候选不覆盖 ACC 图形帧预算、GUI 反馈或独显基线。

## 5. CPack / 干净环境 / Windows 恢复

Linux 核心只交 **ZIP 归档及安装布局软件证据**。在上面的中性核心构建树中使用 CMake 现有目标 `cmake --build "$b" --target package`（默认生成器可能另含 NSIS），或执行下方显式 ZIP 路径并把产物放入独占的 `packages/`；无需同时运行两种入口。CTest 的 `package.install_layout` 校验安装树并从安装后的 CLI 写 CSV / manifest 和重放；它不打开 CPack ZIP，故两者分别保留证据。

```bash
set -e
b="$PWD/build-reference-linux-core"
cmake=/usr/bin/cmake
cpack=/usr/bin/cpack
ctest=/usr/bin/ctest
"$ctest" --test-dir "$b" -R '^package\.install_layout$' --no-tests=error --output-on-failure
mkdir "$b/packages"
"$cpack" --config "$b/CPackConfig.cmake" -G ZIP -C Release -B "$b/packages"
zip="$b/packages/DigitalVehicle-0.1.0-Linux.zip" # 取实际 CPack 日志中的版本和名称
"$cmake" -E tar tf "$zip"
sha256sum "$zip"
```

在同架构的干净候选系统（无开发工具链、无 Qt SDK；系统运行库版本另记），以**该归档**解压到全新私有目录。核验 SHA-256 后从解压根执行下列入口；空白工作目录/开发 PATH 不能代替干净系统。用干净系统已有的 ZIP 解压工具，在全新私有目录解压并保留可执行权限；记录工具和方法，检查包内有两个二进制、基线参数、AeroMap、示例循环、获准的 beta 文档、`LICENSES-PENDING.txt` 和带实际 SHA 对应短哈希的 `VERSION.txt`；不得含 `vehicle_desktop`、Qt 运行库或仓库内部素材。另存实际 worker 文件权限和摘要；CLI 重放核对 `REPRODUCED` 与既有 ≤ 1e-6 门。若实际 ZIP 使用不同版本号，以 CPack 日志为准。

```bash
set -e
# 从归档所含顶级目录运行，输出目录需是新的私有目录。
test -x bin/vehicle_cli
test -x bin/vehicle_workbench_worker
mkdir smoke-output
./bin/vehicle_cli --duration 0.01 --output "$PWD/smoke-output/run.csv"
./bin/vehicle_cli --replay "$PWD/smoke-output/run.csv.manifest.json"
```

缺依赖负例：先记录包内动态依赖和实际加载路径（Linux 可在检查可信本地二进制时用 `ldd`，Mac 用 `otool -L`）。若归档包含必要的私有动态依赖，在全新**私有分发副本**中仅移走该文件，隔离开发环境搜索路径，从同一入口复现；留存移走的文件及其原路径、退出码、loader stderr（须能定位缺失依赖），以及未破坏包的正例。系统库和共享 SDK 永远只读。若核心归档没有必要的包内动态依赖，则记录“不适用于此核心包”，不得把人为删除系统库、误用 SDK 或缺软件文件当依赖负例；这只说明移走包内动态依赖的方法不适用；#29 的 Linux 缺依赖启动失败验收仍为 NOT_RUN / BLOCKED，须等待安全隔离的目标环境和可复现方法，桌面包的负例也须另验。

Windows **DEFERRED**：延后窗口内仅保留 Windows 现有 Qt/MinGW 主契约和历史证据。恢复须有获准的 Windows 参考与干净目标机、已固定 Qt 6.8.3/MinGW 工具链和 QPA/QML 模块；核对 SDK 同目录 `windeployqt`，用 `VEHICLE_DESKTOP=ON` 的独立 Release 构建树按 [ENVIRONMENT](ENVIRONMENT.md) 和 [历史 Windows 打包回执](evidence/status-change-drafts/BETA-PKG-001.md) 构建、部署和生成 ZIP（现有 CPack 仅在检测到 `makensis` 时追加 NSIS，不为此安装工具）。在无 Qt/MinGW 开发 PATH 的干净 Windows 上验证安装布局、启动真实桌面、CLI 重放、Qt 插件/运行库正例和私有副本负例，保存日志；图形性能仍按冻结指纹与门槛复测。Mac 的 Qt 安装包也未具备现有部署路径：仓库的自动 Qt 部署为 Windows 分支，core ZIP、Mac SDK 目录或手工复制程序都不能替代 Qt 安装包验收。
