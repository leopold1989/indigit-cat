# BETA-PKG-001：P1-6 中性车身候选包记录

2026-10-14，build-runner；执行记录，不是科学证据卡或状态批准。唯一仓库写入为本文件。未外发、未邀请、未提交 ZIP；未修改源代码、测试注册、冻结门槛、基线或科学状态。文档小任务跳过架构/实现及独立科学复核；本记录不给出把关 1/2 结论。

## 1. 身份与边界

工作根 W = `C:/Users/94720/.codex/worktrees/president-cycle-20261014/数字汽车`；以下 P = `W/build/next-cycle-20261014/package`，B = `P/neutral-release`，I = `P/zip-extracted/DigitalVehicle-0.1.0-Windows`，C = `I/bin/vehicle_cli.exe`，G = `I/bin/vehicle_desktop.exe`。下文命令变量均指这些完整路径；所有已有证据路径相对 P。

本次 scratch S = `C:/Users/94720/AppData/Local/Temp/vehicle-execute-20261014.e3bG9K/p1-6-record`。本次原始证据为 `S/verification.txt`、`S/direct-audit-final.txt`、`S/final-check.txt`、`S/cleanup-receipt.txt`；失败的首次来源比对保留于 `S/direct-audit.txt`。没有启动续跑循环：`omo-agent-toolkit ulw-loop status --json` 命令不可用，未能取得 currentAttemptDir；遵守本任务显式 scratch 范围，不另写 `.omo/evidence/`。

| 字段 | 精确值 / 证据 |
|---|---|
| 构建源码提交 | `7be82268d0e54a839e1f03d4e1aa59c1bd5f55d3`；`compiled-source-head.txt`、`source-before.csv`、`source-after.csv`、`source-final.csv` |
| 包内身份 | `VERSION.txt`: `DigitalVehicle 0.1.0` / `git 7be8226` |
| 配置 | Windows x64，Ninja，Release，GNU C++ 13.1.0，Qt 6.8.3；`VEHICLE_DESKTOP=ON`、`VEHICLE_INTERNAL_ORIGINAL_BODY=OFF`、`BUILD_TESTING=ON`；`configure.log`、`B/CMakeCache.txt` |
| 外形 | 仅中性车身；demo `original_body_available=false`；截图与报告见 §4 |
| CPack | `DigitalVehicle-0.1.0-Windows.zip`；ZIP 根为 `DigitalVehicle-0.1.0-Windows/`。实际名是 Windows，不是文档示例 win64 |
| 大小 | **16,789,901 bytes**（约 16.8 MB 十进制），本次 Get-Item 直接核实 |
| SHA-256 | **145F8C4EA6DBC27D4B4579F269221D59EC2BF7B3EB7387BB7F3FC01AFE6B71A2**；本次 Get-FileHash 直接核实，与 SHA256.txt 一致 |

并行期间 HEAD 已变为 `a1bd8d2d83a2020c18e1e97e56ea852658abdc2a`（本次观测）。逐项比对旧 source-before 的当前文件，发现 CMakeLists.txt 已变化：新增 tire.cpp / tire 测试；这不是本 lane 的改动，也没有回退。旧 ZIP **不代表当前 HEAD**，141 项 CTest 结果只属于上述旧构建；旧 source-final-check.txt 的“current HEAD”仅是当时事实。新加文件不在旧清单中，不能用旧清单给当前整树作完整性背书。

## 2. 构建、测试与格式：已有真实执行证据

这里记录已有运行及直接读取到的结果；本 lane 不重新构建，不向共享构建目录写入。完整原命令在各日志第一行及本文件末尾命令附录。构建者使用 R: 映射 W，V: 只读借用既有 SDK；未将 D:/数字汽车 作为输出目录。

| 场景 / 调用 | 二值可观测结果 | 捕获物（P 下） |
|---|---|---|
| configure：cmake -S R:/ -B B -G Ninja + §1 全部选项 | EXIT 0；cache 的原形开关 OFF | configure.log、neutral-release/CMakeCache.txt |
| build：cmake --build B --parallel 4 | EXIT 0，56 个构建步骤，CLI/desktop 生成 | build.log |
| CTest：ctest --test-dir B --output-on-failure --parallel 4 | EXIT 0，141/141 passed，0 failed，9.81 s | ctest.log；包括 package.install_layout |
| install：cmake --install B --prefix P/installed --config Release | EXIT 0 | install.log |
| ZIP：cpack --config B/CPackConfig.cmake -G ZIP -B P -C Release | EXIT 0，生成 §1 ZIP | cpack.log、ZIP |
| format 配置：cmake -S R:/ -B B -DCLANG_FORMAT_EXE=V:/tools/llvm/bin/clang-format.exe | EXIT 0 | format-target-configure.log |
| 配置内 format-check：cmake --build B --target format-check | EXIT 0，dry-run 只读 | format-check.log |
| 额外全树含 Chrono：clang-format --dry-run --Werror（精确文件列表见附录） | **EXIT 1**，adapters/chrono/vehicle_backend.hpp 与 vehicle_backend_main.cpp 格式诊断；没有修复权限，未声称通过 | format-check-all-including-chrono.log |

CPack/windeployqt 警告实际存在：translations/catalogs.json 无法打开（未部署翻译）、dxcompiler.dll / dxil.dll 未找到、Qt bin 无运行库而从 PATH 查找；qopensslbackend 被跳过。configure 有 WrapVulkanHeaders 缺失提示。运行成功只证明本机所走路径，不消除其他 GPU/系统风险。

## 3. 安装后 CLI：已有 export 与本次独立 replay

已有 export 调用环境：`PATH=I/bin;%SystemRoot%/System32;%SystemRoot%`，移除 GCC_EXEC_PREFIX、QT_PLUGIN_PATH、QT_QPA_PLATFORM_PLUGIN_PATH。**Development OS, PATH restricted to packaged bin + Windows; NOT a clean machine.** 中文工作树目录与中文 CSV 文件名确实经过 CLI。主记录 `installed-cli-transcript.txt`，逐场景日志及 CSV/manifest 在 installed-runs/。

| 场景 | 原调用（C 为安装后的 exe） | 结果 / 原捕获物 |
|---|---|---|
| legacy | `C --duration 0.1 --output P/installed-runs/legacy.csv` | export EXIT 0；replay EXIT 0，101 rows；legacy-export.log / legacy-replay.log |
| QUICKSTART EV | `C --model extended --powertrain electric --duration 10 --output P/installed-runs/ev.csv` | export EXIT 0；replay EXIT 0，10001 rows；quickstart-export.log / quickstart-replay.log |
| Unicode | `C --duration 0.01 --output P/installed-runs/中文记录.csv` | export EXIT 0；replay EXIT 0，11 rows；unicode-export.log / unicode-replay.log |
| D1 | `C --model dynamic --dynamic-config P/dynamic-d1.json --output P/installed-runs/dynamic-d1.csv` | export EXIT 0，t=0.15；replay EXIT 0，151 rows；dynamic-d1-export.log / dynamic-d1-replay.log |
| D2 | `C --model dynamic --dynamic-config P/dynamic-d2.json --output P/installed-runs/dynamic-d2.csv` | export EXIT 0，t=0.15；replay EXIT 0，151 rows；dynamic-d2-export.log / dynamic-d2-replay.log |
| 非法输入 | `C --duration nan` | EXIT 2，Invalid number for --duration；invalid-input.log |
| 不存在目录 | `C --duration 0.01 --output P/installed-runs/missing-directory/result.csv` | EXIT 3，iostream error；missing-directory.log |
| 篡改副本 | Copy ev.csv/manifest 到 installed-runs/tamper；Add-Content ev.csv '1,2,3'；`C --replay P/installed-runs/tamper/ev.csv.manifest.json` | EXIT 1，hash_matches=0 / structure_matches=0 / MISMATCH；tamper-replay.log |

所有正常原 replay 的命令都是 `C --replay <上述 CSV>.manifest.json`；结果 `hash_matches=1 structure_matches=1 max_normalized_difference=0 tolerance=1e-06 -> REPRODUCED`，UNVALIDATED。

本次直接重新解压 ZIP 至 `S/extracted`，使用该新解压的 `bin/vehicle_cli.exe`，执行 `--replay P/<m>.manifest.json`，m 逐项为：installed-runs/legacy.csv、installed-runs/ev.csv、installed-runs/中文记录.csv、installed-runs/dynamic-d1.csv、installed-runs/dynamic-d2.csv、gui-demo/desktop.csv、gui-d1/desktop.csv、gui-d2/desktop.csv。8 次全为 EXIT 0；rows 分别 101 / 10001 / 11 / 151 / 151 / 1032 / 151 / 151，hash/structure 都为 1，最大归一差都为 0。完整绝对命令和真实 stdout 位于 `S/verification.txt`。本次没有重新 export 或 Qt 交互，不能称之为重新完整 GUI 演练。

## 4. 真 Qt/OpenGL surface 与保护路径

已有真实进程调用（非 mock/offscreen 替代）：

```text
G --smoke-dir P/gui-demo
G --dynamic-smoke-config P/dynamic-d1.json --smoke-dir P/gui-d1
G --dynamic-smoke-config P/dynamic-d2.json --smoke-dir P/gui-d2
```

均以 `Start-Process -WorkingDirectory C:/Users/94720/AppData/Local/Temp/vehicle-execute-20261014.e3bG9K/p1-6-package -WindowStyle Hidden` 启动并等待退出；GUI EXIT 0，报告 opengl_valid=true、frames=9。原调用/退出码在 gui-transcript.txt。另有无参数可见 Qt 交互启动，原 hidden 无可操作窗口被停止后换可见 PID 44564；gui-interactive-launch.txt、gui-os-actions.txt、os-initial-0.jpg、os-ledger-*.jpg、os-step-observed-0.jpg、gui-loaded-modules.csv 是该次捕获；不将其扩展为完整 O-008 15 分钟演练。

本 lane 用 view_image 直接看过已有 gui-demo/desktop.png、gui-d1/completed.png、gui-d2/completed.png；以下观察是截图复核，并非本 lane 再次操纵窗口。

| 场景 | 实際面板/保护可观测量 | 捕获物（P 下） |
|---|---|---|
| demo | 中性 GENERIC SEDAN、未验证警示、受力/轮胎/速度曲线；t=1.031、暂停；报告 pause_frame_frozen=true、single_step_verified=true、original_body_available=false | gui-demo/desktop.png、desktop-smoke.json；结构/内饰/车尾/中性外形 PNG；provenance-ledger.txt |
| D1 bsfc | available/bsfc；fuelRate 0.00145161533062 kg/s、consumed 0.000217810169486 kg、remaining 0.0167821898305 kg；shaft 10896.9338267 W、rear 8717.54706133 W；generation/lastRecorded=150、samples=151、t=.15 | gui-d1/completed.png、fuelpanel.png、dynamic-smoke.json、desktop.csv/manifest |
| D2 反拖 DFCO | available/explicit_dfco；fuelRate/consumed=0、remaining=.017 kg；shaft -6103.31010979 W、rear -8137.74681305 W；generation/lastRecorded=150、samples=151、t=.15 | gui-d2/completed.png、fuelpanel.png、dynamic-smoke.json、desktop.csv/manifest |
| D1/D2 边界 | frozen raw/canonical 身份；fixed mass 1420 kg、no chemical energy closure、engine thermal/boost unsupported、gear index not applicable；控件 disabled、demo config hidden、无发动机温度曲线 | 各 dynamic-smoke.json，initial/completed/structure.png |
| D1/D2 Ready/Running 防护 | ready_export_rejected、running_export_rejected、running_reset_rejected 均 true；running import notice 为 running/queued/in-flight rejected；bad_import_preserved=true、schema 缺失时旧会话保持 | 各 dynamic-smoke.json、bad-import.png；本次直接检查 premature.csv/running.csv 不存在 |
| D1/D2 暂停/单步/reset | pause=.001、single_step=.001；reset=0、保留 raw/canonical 配置，重置面板 generation=0/samples=1 | paused/single-step/reset.png、dynamic-smoke.json |
| D1/D2 文件失败 | 不存在父目录时记录封存失败，计算/内存完成不等于文件成功 | file-failure.png、file_failure_notice；本次直接检查 missing directory/result.csv 不存在 |

首次 D1 GUI 后 replay 错用了 `gui-d1/dynamic.csv.manifest.json`，EXIT 3（Cannot open manifest），**不是模型成功证据**。修正为真实 `gui-d1/desktop.csv.manifest.json` 后 EXIT 0，见 gui-d1/replay-correction.log；本次新解压 exe 再次正确 replay EXIT 0。demo 与 D2 原 replay.log 分别 1032 / 151 rows；本次也全通过。

## 5. 包审计、依赖与未决许可

已有 `& P/audit-artifacts.ps1` 的 artifact-audit.txt：34 文件、所需 runtime/非 runtime 白名单检查，安装/ZIP 非 runtime 一致；demo 的 Reset→Start→Pause→Step accepted_step 单调；D1/D2 报告与拒绝输出存在性检查；8 replay 文本检查。该脚本本次仅阅读，未重执行到共享输出。

本次直接 `Expand-Archive` + 对 package-files-sha256.csv 每项 `Get-FileHash`：新解压 **34/34 哈希一致，实际文件数 34**；这将已有清单与真实 ZIP 绑定。D1/D2 的上述报告布尔值与禁止文件不存在均直接复核，见 S/direct-audit-final.txt。已有文字搜索 packaged-claim-search.txt 只命中 README 的禁用说明和 LAB 的复现/验证讨论句，没有把命中条数 4 写成“零匹配”；不构成科学或许可批准。

实际部署 runtime（逐文件 bytes/hash/version 在 package-files-sha256.csv）：

- bin/vehicle_cli.exe（954192 bytes）；vehicle_desktop.exe（1598001 bytes）。
- Qt 6.8.3.0：Qt6Core/Gui/Network/OpenGL/OpenGLWidgets/Widgets.dll。
- MinGW：libgcc_s_seh-1.dll、libstdc++-6.dll、libwinpthread-1.dll；D3Dcompiler_47.dll（10.0.26100.9549）。
- 插件：generic/qtuiotouchplugin.dll；imageformats/qgif/qico/qjpeg.dll；networkinformation/qnetworklistmanager.dll；platforms/qwindows.dll；styles/qmodernwindowsstyle.dll；tls/qcertonlybackend/qschannelbackend.dll。
- 非 runtime 13 件：LICENSES-PENDING.txt、README-BETA.md、VERSION.txt、两个 baseline params、sample-cycle.txt、两个 assumed aero 示例、docs/beta 的 README/QUICKSTART/LAB-01/BETA_AGREEMENT/FEEDBACK_FORM。无仓库 README、DEMO_SCRIPT、OUTREACH、CAD。D1/D2 JSON **不在 ZIP**，干净机动态交接需附独立夹具。

pe-imports.txt 为逐 PE 的 `objdump -p <exe/dll>` DLL Name 库存；CLI 直接依赖 libgcc/libstdc++ + Windows KERNEL32/msvcrt，desktop 直接依赖 Qt Core/Gui/OpenGLWidgets/Widgets + MinGW + Windows OPENGL32/SHELL32 等。Qt 与插件进一步依赖 Windows 图形、网络、TLS 和 API-set。gui-loaded-modules.csv 为实际可见 Qt 进程加载路径；静态 imports / 当前已加载模块不证明所有可选分支可用，也不证明干净机成立。

未解决许可项仅作库存，不作法律/许可证结论：Qt 模块/插件适用许可与 notices/对应源码义务；MinGW GCC/libstdc++/winpthreads 对应运行库许可与例外；D3Dcompiler_47 的再分发条件；插件包含的第三方代码（如 JPEG）与通知；工程本体与 beta 协议可分发权限。当前包仅有 325-byte LICENSES-PENDING.txt，第三方完整 license/notice 未归档，见 packaged-license-files.txt；“免费、非商业”文字不关闭这些事项。O-011 的 DrivAerNet++ 下载是另一数据任务，转换/核准待 REQ-008；本候选 ZIP 不包含该数据，不能将下载状态当成许可或气动验证。

## 6. O-007：无 Qt/MinGW/Python 的 Windows 10/11 人工交接

**未执行，仍待办。** clean-environment-probe.txt / environment-detection.txt 显示 Windows 11 家庭版 build 26200；无 WindowsSandbox.exe、vmms、Get-VM/Get-VMSwitch、VBoxManage、vmrun、docker 可用入口；vmcompute running / HypervisorPresent=true 并不提供可用干净机器。本次不装工具、不建 VM、不启用功能。开发机 PATH 限制结果不填入 O-007。

以下是所有者在独立、未装 Qt/MinGW/Python 的 Windows x64 机器上执行的具体步骤；不要求安装开发环境。候选文件内部交接仅供该检查，不是对外发布许可。

1. 带走精确 ZIP（§1）、本记录、以及 P/dynamic-d1.json / dynamic-d2.json。后两者可取 S 中同名副本。D1 SHA256=`E1B4EC4FF2463CD09829BCF2AFB0202AE69A8B47C916AFFAD325F09F481E1F06`；D2=`7FD1356E366FBEBF4D67ED49C349628A3805E9AC0DEAC5454A63E2ECE8C6375A`。夹具是假设数据，非厂家模型。
2. 将三文件放入 `$env:USERPROFILE\Downloads\P1-6`，在系统 PowerShell 执行以下命令。若目标目录已存在，选新的空目录；不覆盖旧输出。

```powershell
$inputDir = Join-Path $env:USERPROFILE 'Downloads\P1-6'
$zip = Join-Path $inputDir 'DigitalVehicle-0.1.0-Windows.zip'
Get-FileHash -LiteralPath $zip -Algorithm SHA256
(Get-Item -LiteralPath $zip).Length
$dest = Join-Path $env:USERPROFILE '数字汽车干净机检查'
if (Test-Path -LiteralPath $dest) { throw '请使用新的空目录' }
Expand-Archive -LiteralPath $zip -DestinationPath $dest
Set-Location (Join-Path $dest 'DigitalVehicle-0.1.0-Windows')
New-Item -ItemType Directory -Path evidence | Out-Null
Start-Transcript -Path .\evidence\clean-machine.txt
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber
Get-Command qmake,windeployqt,g++,python -ErrorAction SilentlyContinue
Get-Content .\VERSION.txt
Get-FileHash "$inputDir\dynamic-d1.json","$inputDir\dynamic-d2.json" -Algorithm SHA256
.\bin\vehicle_cli.exe --model extended --powertrain electric --duration 10 --output .\evidence\中文电动.csv
"export exit=$LASTEXITCODE"
.\bin\vehicle_cli.exe --replay .\evidence\中文电动.csv.manifest.json
"replay exit=$LASTEXITCODE"
foreach ($n in 'd1','d2') {
  .\bin\vehicle_cli.exe --model dynamic --dynamic-config "$inputDir\dynamic-$n.json" --output ".\evidence\dynamic-$n.csv"
  "dynamic export exit=$LASTEXITCODE"
  .\bin\vehicle_cli.exe --replay ".\evidence\dynamic-$n.csv.manifest.json"
  "dynamic replay exit=$LASTEXITCODE"
}
Stop-Transcript
Start-Process -FilePath .\bin\vehicle_desktop.exe
```

预期：哈希/字节数与 §1 一致、VERSION git 7be8226；导出产生 CSV + manifest，export/replay 全 EXIT 0，EV 10001 rows，D1/D2 各 151 rows，hash_matches=1、structure_matches=1、max_normalized_difference ≤ 1e-6、REPRODUCED、UNVALIDATED。Get-Command 无输出只是辅助；人必须确认机器从未安装这些 SDK/工具，记录系统/架构/显卡与驱动信息，不用 PATH 裁剪代替。

3. GUI 人工：确认启动没有缺 DLL/Qt platform 错误，中性车身与“未验证”；选电动/加速，运行、暂停，等待画面确认时间冻结，单步只前进 .001 s；打开数据来源账本；导出到 evidence/gui-中文.csv，执行 `./bin/vehicle_cli.exe --replay ./evidence/gui-中文.csv.manifest.json`，保存完整输出与截图。暂停的 demo 导出可为 accepted-prefix，不能要求 Completed 才 replay。
4. 用“打开合成动态 JSON”分别选择 inputDir 中 D1/D2：Ready 阶段尝试导出应拒绝且无文件；运行中导出/reset/import 应被拒绝；暂停/单步 .001 s，再继续到 .15 s，观察 generation=150 / samples=151、D1 bsfc 正燃油、D2 explicit_dfco 零燃油、冻结身份、热/boost 不支持。完成后导出新的 gui-d1.csv/gui-d2.csv 并 replay，各 151 rows / EXIT 0。暂停/完成时 reset 应保留原身份并回到 generation=0 / samples=1；坏 JSON import 必须保留旧会话；导出到不存在父目录必须显示封存失败而非成功。
5. 篡改保护（只改副本）：

```powershell
New-Item -ItemType Directory .\evidence\tamper | Out-Null
Copy-Item .\evidence\中文电动.csv,.\evidence\中文电动.csv.manifest.json .\evidence\tamper
Add-Content -LiteralPath .\evidence\tamper\中文电动.csv -Value '1,2,3'
.\bin\vehicle_cli.exe --replay .\evidence\tamper\中文电动.csv.manifest.json 2>&1 | Tee-Object .\evidence\tamper-replay.txt
"exit=$LASTEXITCODE" | Add-Content .\evidence\tamper-replay.txt
```

预期 EXIT 1、hash_matches=0、MISMATCH。不得改良好原件。所有人工成功/失败、GUI replay、截图、CSV/manifest、缺依赖信息归档到该机 evidence/；返回所有者/lead，由其记录 O-007 结论。任何启动/导出失败即保留失败，不以本机结果补写通过。O-008 参考机演练、独立复核、许可审查、真实数据/化学闭合/整车精度均未由本记录完成。

## 7. 本 lane 验证与清理

本次重哈希/新解压库存/8 replay 见 S/verification.txt。首次在限制 PATH 内调用 git 未找到命令，日志中的 EXIT:0 是旧值，**不能作 git 成功证据**；随后正常环境真实 `git diff --check` EXIT 0，见 S/direct-audit-final.txt。落盘后 git diff --check EXIT 0；untracked 文档 git diff --no-index --check 的 EXIT 1 表示新文件差异，未输出 whitespace 错误（仅 LF→CRLF 提示），首次误把 1 当错误而停止后已核明；最终检查见 S/final-check.txt 与 S/final-check-confirmed.txt。

本 lane 未创建进程、驱动映射或服务；没有停止其他 lane GUI 或删除原包/原证据。自动审批拒绝含删除 S/extracted 的清理命令（blocked by policy，未执行），因此保留临时解压树、验证日志与 D1/D2 交接副本；未声称删除成功。保留清单与拒绝事实写入 S/cleanup-receipt.txt。不移除其他 lane 的 scratch；不提交、不 push、不 merge。原 D:/数字汽车 未被本 lane 写入。

## 原始构建/格式命令附录

以下逐行来自对应原日志，保留实际 SDK 路径与完整文件参数；结果在 §2。
```text

configure.log

COMMAND: V:/tools/.venv/Scripts/cmake.exe -S R:/ -B R:/build/next-cycle-20261014/package/neutral-release -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=V:/tools/qt/Tools/mingw1310_64/bin/g++.exe -DCMAKE_MAKE_PROGRAM=V:/tools/.venv/Scripts/ninja.exe -DCMAKE_PREFIX_PATH=V:/tools/qt/6.8.3/mingw_64 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DVEHICLE_DESKTOP=ON -DVEHICLE_INTERNAL_ORIGINAL_BODY=OFF -DBUILD_TESTING=ON

build.log

COMMAND: V:/tools/.venv/Scripts/cmake.exe --build R:/build/next-cycle-20261014/package/neutral-release --parallel 4

ctest.log

COMMAND: V:/tools/.venv/Scripts/ctest.exe --test-dir R:/build/next-cycle-20261014/package/neutral-release --output-on-failure --parallel 4

install.log

COMMAND: V:/tools/.venv/Scripts/cmake.exe --install R:/build/next-cycle-20261014/package/neutral-release --prefix R:/build/next-cycle-20261014/package/installed --config Release

cpack.log

COMMAND: V:/tools/.venv/Scripts/cpack.exe --config R:/build/next-cycle-20261014/package/neutral-release/CPackConfig.cmake -G ZIP -B R:/build/next-cycle-20261014/package -C Release

format-target-configure.log

COMMAND: V:/tools/.venv/Scripts/cmake.exe -S R:/ -B R:/build/next-cycle-20261014/package/neutral-release -DCLANG_FORMAT_EXE=V:/tools/llvm/bin/clang-format.exe

format-check.log

COMMAND: V:/tools/.venv/Scripts/cmake.exe --build R:/build/next-cycle-20261014/package/neutral-release --target format-check

format-check-all-including-chrono.log

COMMAND: V:/tools/llvm/bin/clang-format.exe --dry-run --Werror adapters/aero/aero_import.cpp adapters/aero/aero_import.hpp adapters/chrono/vehicle_backend.cpp adapters/chrono/vehicle_backend.hpp adapters/chrono/vehicle_backend_main.cpp adapters/cycle/cycle_import.cpp adapters/cycle/cycle_import.hpp adapters/dynamic/dynamic_config.cpp adapters/dynamic/dynamic_config.hpp adapters/dynamic/strict_json.cpp adapters/dynamic/strict_json.hpp adapters/params/baseline_params.cpp adapters/params/baseline_params.hpp include/vehicle/aero.hpp include/vehicle/csv_writer.hpp include/vehicle/cycle.hpp include/vehicle/detail/fuel_metadata.hpp include/vehicle/dynamic_application.hpp include/vehicle/dynamic_fuel.hpp include/vehicle/dynamic_recording.hpp include/vehicle/extended.hpp include/vehicle/extended_csv.hpp include/vehicle/fuel.hpp include/vehicle/lateral.hpp include/vehicle/manifest.hpp include/vehicle/rwd.hpp include/vehicle/simulation.hpp src/aero.cpp src/cycle.cpp src/desktop.cpp src/dynamic_application.cpp src/dynamic_fuel.cpp src/dynamic_recording.cpp src/extended.cpp src/fuel.cpp src/headless.cpp src/lateral.cpp src/manifest.cpp src/rwd.cpp src/simulation.cpp src/vehicle_scene.cpp src/vehicle_scene.hpp tests/aero_tests.cpp tests/aeromap_integration_tests.cpp tests/aeromap_manifest_tests.cpp tests/aeromap_test_helpers.hpp tests/cycle_tests.cpp tests/dynamic_fuel_tests.cpp tests/dynamic_production_tests.cpp tests/dynamic_session_tests.cpp tests/extended_tests.cpp tests/fuel_tests.cpp tests/gtest_demo.cpp tests/lateral_tests.cpp tests/manifest_tests.cpp tests/params_tests.cpp tests/partial_replay_tests.cpp tests/rwd_tests.cpp tests/simulation_tests.cpp
```
