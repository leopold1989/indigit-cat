# 教学实验：空气阻力与燃油车加速

> 本页比较两种手动 CdA 下的**加速过程**。若要比较减重 50 kg 和降低 CdA 0.03 m² 对**初始阻力功率**的影响，请使用 [RD72 设计研究](../tools/design_study/README.md#rd72)。两项实验的输入、输出与记录不能互换。

本实验只研究当前简化模型对**手动假设**的阻力面积 `CdA` 的响应。A/B 使用同一燃油动力、质量、初态和环境；`CdA` 分别为 0.4 和 0.9 m²。两辆显示外壳均为 Coupe；外壳不计算或决定 CdA。车辆身份、真实阻力数据缺失，模型和输入为 assumed、未校准；动画不代表 CFD，结果不代表真实车辆性能或科学验收。

## 一页结果说明

在下述固定输入下，2026-10-30 的一次 CLI 实验记录了 0—5 s、每 0.001 s 一对接受状态。5 s 时，A 速度 16.118785 m/s、位置 34.482361 m；B 速度 16.052093 m/s、位置 34.404786 m。A−B 分别为 0.066692 m/s（约 0.240 km/h）和 0.077576 m。它们是**该次模型结果**，不是测量误差或实车性能指标，也不保证任何换挡/制动工况都单调。

这里风速为零、车顶附加面积为零。所用一维假设为 `F_air = -0.5 × ρ × CdA × v_rel × |v_rel|`，力沿道路切向，反对相对空气运动；ρ 单位 kg/m³，速度 m/s，面积 m²，力 N。结果中的 ρ 为 1.204118316 kg/m³；不是某个车型参数。在相同相对速度 10 m/s 时，解析值 A −24.082 N、B −54.185 N；20 m/s 时分别为 −96.329 N、−216.741 N。相同 CdA 与密度下速度加倍，阻力幅值变为四倍；同速下 B/A 阻力幅值比为 0.9/0.4 = 2.25。**A/B 在同一时刻的速度通常不相同，不能直接用同一时刻的力比验证 2.25。**

## 可复现 CLI 操作

从包含本文件的干净 checkout 构建 `vehicle_cli` 和 `vehicle_paired_tests`，使用项目 [环境清单](ENVIRONMENT.md) 已验证的 C++20、CMake/Ninja 工具链。先按环境清单配置编译器和运行时 PATH；在仓库根目录执行：

```powershell
cmake -S . -B build-cda -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=OFF
if ($LASTEXITCODE -ne 0) { throw 'Configuration failed' }
cmake --build build-cda --target vehicle_cli vehicle_paired_tests
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
ctest --test-dir build-cda -R '^paired\.(equality|swap|invalid|atomicity|lifecycle|limits|bundle|cli)$' --output-on-failure
if ($LASTEXITCODE -ne 0) { throw 'Paired tests failed' }
```

以下 PowerShell 示例的 `$cli` 必须指向**同一 checkout 实际构建**的可执行文件，`$root` 是有写权限的新证据父目录；首次运行时 `$root/ab` 必须不存在。不要覆盖先前实验。

```powershell
$cli = '<构建目录>/vehicle_cli.exe'
$root = '<新的证据父目录>'
New-Item -ItemType Directory -Path $root -Force | Out-Null
& $cli --compare-dir "$root/ab" --model extended --powertrain combustion --duration 5 --step-s 0.001 --cda-a-m2 0.4 --cda-b-m2 0.9 --body-a coupe --body-b coupe
if ($LASTEXITCODE -ne 0) { throw 'A/B run failed' }
& $cli --replay "$root/ab/A.csv.manifest.json"
if ($LASTEXITCODE -ne 0) { throw 'A replay failed' }
& $cli --replay "$root/ab/B.csv.manifest.json"
if ($LASTEXITCODE -ne 0) { throw 'B replay failed' }
& $cli --report-a "$root/ab/A.csv.manifest.json" --report-b "$root/ab/B.csv.manifest.json" --report-html "$root/reread-report.html"
if ($LASTEXITCODE -ne 0) { throw 'Report read failed' }
```

检查 `ab/comparison.json` 为 `completed`、`scientific_validation=unvalidated`、`accepted_steps=5000`、`samples=5001`；核对 A/B 的 `drag_area_m2`、`units`、`provenance`、CSV/manifest 哈希及共同冻结配置。`A.csv` 和 `B.csv` 是完整接受步记录；`comparison.html` 是基于这些记录的离线报告，重读报告不等于重算，重算一致也不等于实车验证。工具失败时保留退出码与标准错误，不把缺失字段补 0。

下面用独立 Python 标准库核验每一行的解析关系和导出成员哈希。所有必需字段必须存在、非空且有限，密度须大于零；本案例期望 `abs(actual - expected) <= 1e-9 * max(1, abs(expected))`。本容差仅用于核对该公式的文本输出，不修改项目冻结精度门槛。

```powershell
@'
import csv, hashlib, json, math, sys
from pathlib import Path
p = Path(sys.argv[1])
m = json.loads((p / 'comparison.json').read_text(encoding='utf-8'))
assert m['execution_status'] == 'completed' and m['scientific_validation'] == 'unvalidated'
assert m['accepted_steps'] == 5000 and m['samples'] == 5001
assert m['A']['drag_area_m2'] == 0.4 and m['B']['drag_area_m2'] == 0.9
assert m['A']['body'] == m['B']['body'] == 'coupe'
assert m['A']['provenance'] == m['B']['provenance'] == 'assumed'
sha = lambda q: hashlib.sha256(q.read_bytes()).hexdigest()
opts = {}
times = {}
for side, cda in [('A', 0.4), ('B', 0.9)]:
    assert sha(p / f'{side}.csv') == m[side]['csv_sha256']
    assert sha(p / f'{side}.csv.manifest.json') == m[side]['manifest_sha256']
    manifest = json.loads((p / f'{side}.csv.manifest.json').read_text(encoding='utf-8'))
    options = dict(manifest['options'])
    assert len(options) == len(manifest['options']), 'duplicate option'
    assert float(options.pop('--drag-area-m2')) == cda
    opts[side] = options
    with (p / f'{side}.csv').open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith('#')))
    assert len(rows) == 5001
    times[side] = []
    for row in rows:
        values = [row.get(k) for k in ('time_s', 'aero_x_N', 'density_kg_m3', 'relative_air_m_s')]
        assert all(v is not None and v.strip() for v in values), 'missing field'
        t, force, rho, velocity = map(float, values)
        assert all(map(math.isfinite, (t, force, rho, velocity))) and rho > 0
        times[side].append(t)
        expected = -0.5 * rho * cda * velocity * abs(velocity)
        assert abs(force - expected) <= 1e-9 * max(1, abs(expected))
    assert times[side][0] == 0 and times[side][-1] == 5
    assert all(a < b for a, b in zip(times[side], times[side][1:]))
assert opts['A'] == opts['B'] and times['A'] == times['B']
assert sha(p / 'comparison.html') == m['report_sha256']
print('PASS: identities, hashes, 5001 samples per side and analytic force')
'@ | python -B - "$root/ab"
if ($LASTEXITCODE -ne 0) { throw 'Analytic check failed' }
```

要复验交换与重复性，在全新目录执行相同命令，并分别交换 A/B 的 CdA 或保持原值；同一环境下逐个比较 CSV 字节哈希。不同编译器/机器的浮点输出不保证字节相同，应记录工具版本并用预先确定的数值准则比较。

```powershell
& $cli --compare-dir "$root/repeat" --model extended --powertrain combustion --duration 5 --step-s 0.001 --cda-a-m2 0.4 --cda-b-m2 0.9 --body-a coupe --body-b coupe
if ($LASTEXITCODE -ne 0) { throw 'Repeat failed' }
& $cli --compare-dir "$root/swap" --model extended --powertrain combustion --duration 5 --step-s 0.001 --cda-a-m2 0.9 --cda-b-m2 0.4 --body-a coupe --body-b coupe
if ($LASTEXITCODE -ne 0) { throw 'Swap failed' }
foreach ($pair in @(@('ab/A.csv','repeat/A.csv'), @('ab/B.csv','repeat/B.csv'), @('ab/A.csv','swap/B.csv'), @('ab/B.csv','swap/A.csv'))) {
    $a = (Get-FileHash "$root/$($pair[0])" -Algorithm SHA256).Hash
    $b = (Get-FileHash "$root/$($pair[1])" -Algorithm SHA256).Hash
    if ($a -ne $b) { throw "CSV differs: $($pair[0]) / $($pair[1])" }
}
```

## 桌面操作与检查范围

1. 使用同版本桌面程序，选择已应用的 extended / 燃油配置。确认质量 1600 kg、载荷 0 kg、油门 0.65、制动 0、初速和纵风 0、步长 0.001 s。默认配置仅为示例；若当前已应用配置不同，先恢复或明确记录差异。
2. 在“比较与报告”选择“双车对比 · 当前冻结配置…”。在“配置 / 数据 / 曲线”中将共同对比时长设为 5 s，两侧外壳均选择 Coupe，A/B CdA 分别设为 0.4/0.9 m²。核对共同条件；该窗口复制已应用配置，不使用未应用草稿。
3. 同步开始，暂停并确认共同时间停止；继续至完成，记录状态和曲线。导出到**不存在**的新目录；检查 `comparison.json`、两侧 CSV/manifest 和 HTML。重置后重新运行应生成新代次并导出到另一个新目录，不得把旧结果当成新结果。
4. 向已有目录导出应明确失败并保留原文件；取消选择不应导出。选取两份已导出 manifest 重新生成 HTML；报告是记录查看而非实时重算。2026-10-30 已实际手动运行不同 CdA 的暂停、恢复、完成、导出、重置及再运行；桌面记录重读和原生自动失败路径的覆盖边界见执行记录。

项目已有的原生自动冒烟检查启动、暂停、单步、重置、失败反馈和导出，但使用相同 CdA 且导出重置后的单点；它不能证明本页不同 CdA 的手动桌面完整流程。[本次执行记录](experiments/CDA_ACCELERATION_20261030.md) 区分已运行、失败与未执行。

## 失败、重跑与回退

目录已存在、无权限、缺字段、CSV/manifest 摘要不匹配、非法 CdA 或不支持的模型/工况时应停止并保留错误；不修改既有文件或静默改模型。修正原因后使用新目录重跑，保留旧日志及原件。无须修改源码即可回退：使用另一个干净 checkout/构建版本与新的输出目录，记录其源码和二进制哈希；不要覆盖历史结果。若涉及物理或 GUI 改动，先复现、执行关联回归并遵守 [003 规范关口](../specs/003-physics-first-workbench/plan.md)；未满足的关口不能标通过。
