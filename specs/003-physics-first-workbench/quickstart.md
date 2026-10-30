# 实施与验证入口（当前尚未执行）

这是未来任务的可复制入口，不是测试通过记录。本轮不构建/启动Qt。执行前先按T001核对候选与工具，所有输出使用自己独占的ignored构建目录。

## Spec Kit上下文

从仓库根目录执行；不要误选001/002：

```powershell
$env:SPECIFY_FEATURE_DIRECTORY = 'specs/003-physics-first-workbench'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .specify/scripts/powershell/setup-tasks.ps1 -Json
```

这里的执行策略参数仅用于该子进程内运行已检查的仓内脚本，不修改机器/用户策略。本轮默认Windows PowerShell直接执行曾因未签名失败；子进程运行成功。生成的 `.specify/feature.json` 是本地上下文，不入Git；其他检出用上面的显式路径即可。

## 无Qt：G1

以下使用仓库登记工具，`$workbenchSource`设为实际隔离源码根；主工作树工具与构建根可以作为明确的只读/私有目录分别传入。不存在的工具应报告缺失，不改用未知PATH版本。

```powershell
$workbenchSource = (Get-Location).Path
$workbenchTools = 'C:/Users/leiwu/indigit-cat/tools'
$workbenchBuild = 'C:/Users/leiwu/indigit-cat/build/spec003/core'
New-Item -ItemType Directory -Force -Path "$workbenchBuild/tmp" | Out-Null
$env:TEMP = "$workbenchBuild/tmp"
$env:TMP = "$workbenchBuild/tmp"
$env:PATH = "$workbenchTools/qt/Tools/mingw1310_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = "$workbenchTools/qt/Tools/mingw1310_64/lib/gcc/"
& "$workbenchTools/.venv/Scripts/cmake.exe" --fresh -S $workbenchSource -B $workbenchBuild -G Ninja -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON -DCMAKE_BUILD_TYPE=Release "-DCMAKE_CXX_COMPILER=$workbenchTools/qt/Tools/mingw1310_64/bin/g++.exe" "-DCMAKE_MAKE_PROGRAM=$workbenchTools/.venv/Scripts/ninja.exe" "-DCLANG_FORMAT_EXE=$workbenchTools/llvm/python/clang_format/data/bin/clang-format.exe"
& "$workbenchTools/.venv/Scripts/cmake.exe" --build $workbenchBuild --parallel 6
& "$workbenchTools/.venv/Scripts/ctest.exe" --test-dir $workbenchBuild -N
& "$workbenchTools/.venv/Scripts/ctest.exe" --test-dir $workbenchBuild -R '^(physics\.|extended\.|rwd\.|fuel\.|direct_rate\.|dynamic_fuel\.|cycle\.|lateral\.|tire\.|wheel_contact\.|component_dynamics\.|aero\.|aeromap_integration\.|flow\.mean_field$|pressure\.local_surface_integral$|scene\.studio_model$|scene\.tunnel_|presentation\.)' --output-on-failure --parallel 4 --timeout 600 --output-junit "$workbenchBuild/results-focused.xml"
& "$workbenchTools/.venv/Scripts/ctest.exe" --test-dir $workbenchBuild -R '^(dynamic_recording\.|cli\.replay_determinism$)' --output-on-failure --parallel 1 --output-junit "$workbenchBuild/results-recording.xml"
& "$workbenchTools/.venv/Scripts/cmake.exe" --build $workbenchBuild --target format-check
```

T017之前不存在`presentation.*`测试；新增后必须枚举确认`presentation.engine_phase`和`presentation.telemetry_samples`都被选中。任何零发现、构建/运行非零退出不能被后续命令掩盖；实际执行器逐条检查退出码，失败即停止依赖任务。

### 悬架独立成本与长测

```powershell
& "$workbenchBuild/vehicle_component_suspension_tests.exe" cost_trial
& "$workbenchTools/.venv/Scripts/ctest.exe" --test-dir $workbenchBuild -R '^suspension\.(static_equilibrium|coupled_energy|refinement)$' --output-on-failure --parallel 1 --timeout 7200 --output-junit "$workbenchBuild/results-suspension-long.xml"
& "$workbenchTools/.venv/Scripts/ctest.exe" --test-dir $workbenchBuild -R '^(suspension\.(ownership_oracle|double_transfer_guard|atomic_failure)|component_dynamics\.(closed_energy|rejected_stage_atomicity)|dynamic_fuel\.rejection_no_double_fuel)$' --output-on-failure --parallel 1
```

7200秒是起始执行预算，不是物理门槛或保证足够；超时记录未完成，再依据成本安排构建机预算，不缩短物理时长/样本或改变断言。`refinement`内部仍可能并发，必须记录。长作业异步执行并定期查看进度，不阻塞协调者数小时无反馈。

### 真实流场（可选本地检查，不是CTest必需输入）

```powershell
$workbenchData = @(Get-ChildItem -LiteralPath 'C:/Users/leiwu/indigit-cat/car-data/Mean Results/FlowField_Mean' -Filter '*.dat' | Select-Object -ExpandProperty FullName)
& "$workbenchBuild/vehicle_mean_flow_tests.exe" @workbenchData
```

无本地资料则记录真实输入NOT-RUN，合成oracle照常运行；不得提交用户原始或真实派生数据。DAT/JSON身份与科学状态分别核对。

## Qt：仅在后续明确获准的构建机执行G2/G3

**当前不得执行本节命令。** 用户现有不构建/启动Qt约束持续有效；不能因为生成任务就认为已解除。待执行环境获得适用授权后，按 `docs/ENVIRONMENT.md` 和 `tools/build.ps1` 配置完整Windows包及实际原生会话，记录其源码和二进制hash。不要用历史exe、offscreen、浏览器图或仅编译声称完成。

| 范围 | 已存在入口 | 计划补充 |
|---|---|---|
| 桥/工作台/模型 | `desktop.card_bridge`, `desktop.workbench`, `desktop.card_ui`, `desktop.workbench_native`, `desktop.model_studio` | 含时间字段、缺失断线、100次循环及模式身份断言 |
| 压力/镜头 | `pressure.qt_import_transaction`, `scene.camera_keyboard` | 坏数据保留、保存失败与身份检查 |
| 风洞GL/生命周期 | `scene.smoke_qt_lifecycle`, `scene.smoke_qt_fallback`, `scene.smoke_qt_timing`, `scene.smoke_qt_hud`, `scene.smoke_qt_turbine` | 实测slice/worker取消及关闭交互覆盖 |
| 新导入Qt用例 | 当前不存在 | T027新增`flow.qt_import_lifecycle`，须真实QWidget/worker，不以stub代替 |
| DPI | `desktop.card_ui_dpi125`, `desktop.card_ui_dpi150`, `desktop.ui_layout_dpi125`, `desktop.ui_layout_dpi150` | 默认100%也覆盖关键流程 |

确认构建/部署完成并获准后，按CMake实际发现列表执行上述原生用例（不能用包含全部`scene.*`的表达式混淆无Qt和Qt）。坏输入先在旧实现上复现再修复；如果旧实现已满足就保留并记录无改动。

冻结性能命令模式（`$workbenchDesktop`必须绑定已核验候选包；各输出目录全新）：

```powershell
& $workbenchDesktop --bench-dir "$workbenchOutput/bench-1" --bench-frames 600 --bench-size 1920x1080
& $workbenchDesktop --bench-dir "$workbenchOutput/bench-2" --bench-frames 600 --bench-size 1920x1080
& $workbenchDesktop --bench-dir "$workbenchOutput/bench-3" --bench-frames 600 --bench-size 1920x1080
& $workbenchDesktop --latency-dir "$workbenchOutput/latency-1" --latency-samples 1000
& $workbenchDesktop --latency-dir "$workbenchOutput/latency-2" --latency-samples 1000
& $workbenchDesktop --latency-dir "$workbenchOutput/latency-3" --latency-samples 1000
```

使用 `tools/perf/analyze-frames.ps1` 对各实际CSV按原方法统计，记录窗口/GL尺寸、DPI和适配器。增加帧间隔、输入到可见反馈及资源计数观测，不冒称原CPU计时包含GPU/屏幕呈现。新图表、PiP和导入负载也要以固定组合独立测量，不能拿空场景成绩代替。

同候选CLI实时比可无Qt运行；以下把`$workbenchCli`绑定已核验CLI，输出根必须是登记的私有新目录。两个既有降阶模型各三次、每次600s/1ms，不替换成高精度悬架模型：

```powershell
foreach ($workbenchModel in @('legacy', 'extended')) {
    foreach ($workbenchRun in 1..3) {
        $workbenchRunDir = "$workbenchOutput/cli-$workbenchModel-$workbenchRun"
        New-Item -ItemType Directory -Path $workbenchRunDir -ErrorAction Stop | Out-Null
        & $workbenchCli --model $workbenchModel --duration 600 --step-s 0.001 --output "$workbenchRunDir/results.csv" --perf-report "$workbenchRunDir/run.json"
        if ($LASTEXITCODE -ne 0) { throw "CLI benchmark failed: $workbenchModel/$workbenchRun" }
    }
}
```

按原合同区分run-loop计时（含CSV写入、不含manifest哈希）和完整进程墙钟，各次实时比≥1；不能将600仿真秒视作600墙钟秒。性能改动前后用相同场景，首次基线在T024—T026修改前取得，不在优化后补造基线。

## 记录与关闭

每个任务保存 `pass/fail/not_run`、原始命令/退出码、候选与输入身份，写入本功能`validation.md`及对应故事结果文件；性能与科学状态分开。G2未完成不解锁P3生产增强。检查与问题均有处置后，按现有跨家族复核/证据流程记录限制，普通推送main并回读远端身份。
