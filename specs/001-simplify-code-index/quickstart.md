# 实施后的验证指南

**状态：命令设计，尚未执行。** 本轮仅完成计划；索引、检查器、补充测试与精简代码尚未实现。以下供后续实现者/构建机执行，不能作为已通过记录。

## 1. 前提与记录

先读取 [ENVIRONMENT.md](../../docs/ENVIRONMENT.md)、[plan.md](plan.md) 和 [行为契约](contracts/behavior-preservation.md)。当前工作树只有 Python 3.12.6 路径已实测；项目 CMake/CTest、MinGW 和 Qt SDK 缺失。使用具备登记工具链的构建机，或按既有 tools/setup.ps1 安装并核实后再执行，不使用 PATH 中未知版本替代。

基线和候选各用隔离工作树、独立构建与证据目录，绑定提交号、补丁/输入哈希、OS、工具版本、构建选项及二进制哈希。同一批新增特征测试先在未精简实现通过，再用于候选。源码基线若不是已更新核对的 57de3ecedf66a86b331868b6159a65a25f015322，先检查候选是否仍成立。

命令从对应工作树根执行；例子假定 ASCII 路径。中文根目录按既有 tools/build.ps1 处理，不能覆盖已有其他用途的 V: 映射。以下安装/构建操作不由计划阶段执行。

## 2. C++ 基线与候选（各执行一次）

在已具备项目工具链的工作树中，用 PowerShell：

```powershell
$ErrorActionPreference = 'Stop'
$repoRoot = (Get-Location).Path
$cmake = Join-Path $repoRoot 'tools/.venv/Scripts/cmake.exe'
$ctest = Join-Path $repoRoot 'tools/.venv/Scripts/ctest.exe'
$compiler = Join-Path $repoRoot 'tools/qt/Tools/mingw1310_64/bin/g++.exe'
foreach ($toolPath in @($cmake, $ctest, $compiler)) {
    if (-not (Test-Path -LiteralPath $toolPath -PathType Leaf)) { throw "Missing registered tool: $toolPath" }
}
$env:PATH = (Join-Path $repoRoot 'tools/qt/Tools/mingw1310_64/bin') + ';' + $env:PATH
& $cmake --version
& $ctest --version
& $compiler --version
& $cmake --preset windows-mingw-debug -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON
if ($LASTEXITCODE -ne 0) { throw 'Configure failed' }
& $cmake --build --preset windows-mingw-debug
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$affected = '^(common\.|report\.|cli\.|physics\.grade_|physics\.determinism$|extended\.determinism$|aeromap_manifest\.|scene\.body_master_patches$)'
& $ctest --preset windows-mingw-debug -N -R $affected
if ($LASTEXITCODE -ne 0) { throw 'Test enumeration failed' }
& $ctest --preset windows-mingw-debug -R $affected --no-tests=error --output-on-failure
if ($LASTEXITCODE -ne 0) { throw 'Affected tests failed' }
```

核对实际注册列表包含 common.files、report.paths/single/schemas/output/cli 和相关回放；任何禁用/跳过项单列。report.paths 的符号链接分支可能因 Windows 权限无法创建，CTest 退出 0 不自动证明该分支执行，需记录该能力。新增 Unicode 场景须触达真实 CSV/清单文件解析与展示，而非只测试公共函数往返。

预期：基线和候选受影响测试全部通过，已有失败诊断和保存保护不变。日志完整归档至后续 validation.md 指向的运行目录。

## 3. 四组固定算例与字节比较

分别在基线/候选工作树执行下列命令。两个根目录中使用相同叶文件名；输出目录必须新建，禁止覆盖旧证据。

```powershell
$runRoot = Join-Path (Get-Location).Path 'build/feature-001-results'
if (Test-Path -LiteralPath $runRoot) { throw 'Choose a new evidence directory; prior evidence exists' }
New-Item -ItemType Directory -Path $runRoot | Out-Null
$solver = Join-Path (Get-Location).Path 'build/vehicle_cli.exe'
foreach ($model in @('legacy','extended')) {
    foreach ($powertrain in @('electric','combustion')) {
        $caseRoot = Join-Path $runRoot "$model-$powertrain"
        New-Item -ItemType Directory -Path $caseRoot | Out-Null
        $csv = Join-Path $caseRoot '记录 A.csv'
        & $solver --model $model --powertrain $powertrain --duration 0.1 --step-s 0.001 --output $csv
        if ($LASTEXITCODE -ne 0) { throw 'Export failed' }
        & $solver --replay "$csv.manifest.json"
        if ($LASTEXITCODE -ne 0) { throw 'Replay failed' }
        & $solver --report-a "$csv.manifest.json" --report-html (Join-Path $caseRoot '报告 A.html')
        if ($LASTEXITCODE -ne 0) { throw 'Report failed' }
    }
}
Get-FileHash -LiteralPath $solver -Algorithm SHA256
```

将两次运行目录的绝对路径填入下面两个变量，逐文件比对；这里没有数值容差或元数据排除。

```powershell
$baselineResults = 'C:/path/to/baseline/build/feature-001-results'
$candidateResults = 'C:/path/to/candidate/build/feature-001-results'
if (-not (Test-Path -LiteralPath $baselineResults) -or -not (Test-Path -LiteralPath $candidateResults)) {
    throw 'Set both actual evidence paths first'
}
@'
import pathlib, sys
a, b = map(pathlib.Path, sys.argv[1:])
x = {p.relative_to(a): p.read_bytes() for p in a.rglob('*') if p.is_file()}
y = {p.relative_to(b): p.read_bytes() for p in b.rglob('*') if p.is_file()}
differences = sorted(str(p) for p in x.keys() | y.keys() if x.get(p) != y.get(p))
print('baseline_files', len(x), 'candidate_files', len(y), 'differences', differences)
sys.exit(0 if len(x) == 12 and len(y) == 12 and not differences else 1)
'@ | & C:/Python312/python.exe -B - $baselineResults $candidateResults
if ($LASTEXITCODE -ne 0) { throw 'Exact artifact comparison failed' }
```

预期：每侧 4 个 case × CSV/manifest/HTML = 12 个文件，差异列表为空。保存原件和比较日志；CSV 全列/全时序一致覆盖确定性关键结果，不仅比较最终速度。产品 replay 的通过只作额外证据。

## 4. Python CLI 基线与候选

固定解释器；先运行既有真实 fixture 测试与新增输出特征测试。以下新模块仅在实现后存在：

```powershell
& C:/Python312/python.exe -B -m unittest tests.design_study.test_definition tests.design_study.test_report_cli tests.design_study.test_report_snapshot tests.design_study.test_bundle_verify tests.design_study.test_records tests.design_study.test_targets tests.design_study.test_comparison tests.design_study.test_sensitivity tests.design_study.test_cli_output -v
if ($LASTEXITCODE -ne 0) { throw 'Design-study affected tests failed' }
```

test_cli_output 必须覆盖 [行为契约](contracts/behavior-preservation.md) 的九处格式、八个命令、三种 metadata 预算边界以及原异常/退出码，不仅检查 json.loads 等价。真实 fixture 对应数值和记录保持，受控测试不能代替原生仿真证据。

候选集成时执行完整设计研究测试。显式配置已核实工具，避免 test_end_to_end 因环境变量缺失静默跳过：

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:VEHICLE_STUDY_CMAKE = $cmake
$env:VEHICLE_STUDY_CMAKE_CXX_COMPILER = $compiler
$env:VEHICLE_STUDY_CMAKE_MAKE_PROGRAM = Join-Path $repoRoot 'tools/.venv/Scripts/ninja.exe'
& C:/Python312/python.exe -B -m unittest discover -s tests/design_study -v
if ($LASTEXITCODE -ne 0) { throw 'Design-study integration failed' }
```

核对实际测试数量、失败、错误和 skip；缺工具则明确 not_run，不能把 skip 数进已通过。CMake 的可选注册 design_study.python 也能提供此入口，但默认未开启，不能声称普通 CTest 已覆盖它。

新 main 的几何工具不是 design_study 套件的一部分。索引核对其真实入口时，记录 `python -B -m unittest discover -s tools/body_geometry -p 'test_*.py' -v` 和 CTest `scene.body_master_patches` 的各自前提/状态；不能用前者推断原生导出器或 Qt 预览已经执行。C01/C02 不改该几何模块，其历史通过次数不并入本轮结果。

## 5. 索引检查与导航验收（实现后）

```powershell
& C:/Python312/python.exe -B -m unittest discover -s tests -p test_code_index.py -v
if ($LASTEXITCODE -ne 0) { throw 'Index checker tests failed' }
& C:/Python312/python.exe -B tools/check_code_index.py --index docs/CODE_INDEX.md
if ($LASTEXITCODE -ne 0) { throw 'Index structure or links failed' }
```

预期：六领域覆盖、无坏链接/锚点或缺项，反例检查确实失败。随后逐条核对符号定义、职责和测试注册，并记录核对版本。上述命令不证明人类可正确使用索引。

预先准备以下十二题及独立参考答案；执行时只给索引与题目，不给参考答案：

| 领域 | 开发者任务 | AI 任务 |
|---|---|---|
| 仿真核心 | 找 legacy 前进一步与确定性测试 | 找扩展模型接受步与相应测试 |
| 应用层 | 找实验报告读取/生成入口及路径保护测试 | 找 manifest 重算回放入口及篡改/确定性测试 |
| 适配器 | 找 AeroMap 导入及单位/坐标校验测试 | 找速度循环导入及其测试 |
| 界面 | 找卡片面板桥接及原生测试前提 | 找桌面会话/工作台入口及对应测试 |
| 数据处理 | 找设计研究 CLI 输出格式及测试 | 找 CFD 质量评估入口及质量测试 |
| 测试 | 找公共 I/O 测试注册和单独运行命令 | 找设计研究完整测试注册及防漏跑条件 |

每题答案必须同时给出职责、实现入口与真实测试入口或明确缺失。开发者与 AI 各六题全对，逐题留存。开发者尚未参与时 SC-003 保持未运行，不由 AI 代做。

## 6. 最终集成与记录

C01/C02 与索引集成后，在同一最终源码版本执行一次适用的 headless 全集及格式门：

```powershell
& $ctest --preset windows-mingw-debug --no-tests=error --output-on-failure
if ($LASTEXITCODE -ne 0) { throw 'Integrated CTest failed' }
& $cmake --build --preset windows-mingw-debug --target format-check
if ($LASTEXITCODE -ne 0) { throw 'Format gate failed' }
```

先核实 CMakeCache 中 CLANG_FORMAT_EXE 对应环境清单的工具版本。目标不存在或历史格式失败均记录阻塞，不算通过，也不通过全树改格式掩盖本轮范围。

本范围没有改变 Qt 控件/线程/渲染和物理公式；无需新增 GUI 截图、CFD 计算或科学试验。若实现越过这些边界，先重新分析并增加对应原生验证，不能以 headless 通过替代。

后续 validation.md 记录命令/原件/基线与候选绑定；delivery.md 汇总 SC-001—007、两项精简收益、保留候选、失败/not_run、独立复核状态与科学状态。最终复核需要真实 diff/status，运行证据不等于科学验收。
