# RD72 initial-road-load screen

Estimate one absolute mass or drag edit against the frozen pilot. The command calls `rd72_proposal.propose` once and reads only that result: the original identity, the checked parameter, the prechecked definition, the four affected cases, and the fixed `vehicle` comparison. It does not reopen the pilot, accept a proposal document, copy the planner, or start a solver.

Positive saving is the initial resistance-power reduction versus the original baseline. `change_in_saving_W` is after minus before and may be negative. `margin_after_W` is the edited candidate's after-saving minus the unchanged candidate's saving. `preferred_before` and `preferred_after` are `lighter`, `lower_drag`, or `tie` by exact Fraction comparison. A six-decimal display tie is not a tie.

Deltas use the shortest decimal of each accepted number, especially speed and the absolute target. `parameter.absolute_reduction` is copied with the full proposal parameter and is not the delta: binary64 `0.65 - 0.61` is not `0.04`.

Mass saving is `delta_mass_kg * 9.80665 * Crr * v`. Drag saving is `rho * delta_cda_m2 * v^3 / 2`. This is the initial instant only: legacy model, flat road, calm wind, positive speed, zero throttle and brake, one changed variable. It is not a combined edit, a trip-energy total, a measurement, a vehicle efficiency, or an economic result. `scientific_validation` stays `unvalidated`.

## Command

```text
python -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --mass-kg 1540
python -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --drag-area-m2 0.61
```

Pass one local `--input` and one of `--mass-kg` or `--drag-area-m2`, each once. Repeated flags, abbreviations, a missing flag, both targets, a remote or URI path, a no-op equal to the current override, a value outside the declared range, a value not strictly below baseline, and a target that cannot round-trip as a JSON number are the same rejections as the proposal command.

For default or explicit `--format json`, exit 0 writes one deterministic ASCII JSON object to stdout and leaves stderr empty. Exit 2 writes nothing to stdout and one bounded ASCII JSON object to stderr, also when HTML was requested. The error does not echo the input, the path, or the rejected token. JSON is key-sorted, finite, indented, with the original host newline behavior and one trailing newline, at most 16384 bytes. A stdout write or flush failure returns 1 with `output_io` / `$stdout` on stderr; if stderr is also unavailable, the nonzero exit remains the diagnostic. A stream failure may leave a partial output prefix, which is not a successful report.

## Fields

| Field | Value |
| --- | --- |
| `schema` | `rd72-proposal-screen-1` |
| `original_study_identity` | frozen pilot identity |
| `source_sha256` | SHA-256 of that one pilot read |
| `proposal_study_identity` | identity after the one checked edit |
| `parameter` | full proposal parameter, including its recorded reduction fields |
| `precision` | `decimal-as-recorded` |
| `scope` | `analytical_initial_road_load_only` |
| `source` | `assumed` |
| `scientific_validation` | `unvalidated` |
| `results` | `unknown` |
| `invocations_started` | 0 |
| `further_runs_authorized` | false |
| `pilot_write_approved` | false |
| `scenarios` | four rows sorted by `scenario_id` |

Each scenario row carries `scenario_id`, `before_case_id`, `after_case_id`, `candidate_id`, `other_candidate_id`, `speed_m_s`, `crr`, `rho_kg_m3`, `before_saving_W`, `after_saving_W`, `change_in_saving_W`, `other_saving_W`, `margin_after_W`, `preferred_before`, `preferred_after`, and `preference_changed`. Case ids are the proposal's before and after ids for that scenario. Speed, rolling resistance, and density are the recorded scenario and baseline values. The initial-speed domain is the open-closed pilot range `(0, 30]` m/s; rolling resistance is `[0, 0.02]`; air density is `[1, 1.3]` kg/m^3.

Recompute a row from those recorded decimals and the formulae above. Do not treat the JSON numbers as a measurement.

## 中文离线审阅（RD72-C29）

原命令新增可选 `--format json|html`，每次最多一个；不提供新的命令或外部 JSON 输入。
默认及显式 JSON 保留原字段、排序、错误对象和原始换行。
HTML 直接消费本次唯一 `screen` 的同一份已校验快照，不重读 pilot，不另算阻力，
不改变 Fraction 选型或案例身份，不启动求解器。重复/非法格式和参数在报告输出前拒绝。

```powershell
C:/Python312/python.exe -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
C:/Python312/python.exe -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
C:/Python312/python.exe -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --mass-kg 1540 --format html
C:/Python312/python.exe -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --drag-area-m2 0.61 --format json
```

HTML 为单文件 UTF-8、无 BOM、LF；不依赖终端编码。页面按 60、100 km/h 排序，
每种速度包含两个滚阻工况，展开区保留原 SI 车速。图的四行使用同一个对称线性尺度和零线，
单位 W，**新候选节省减去固定对照节省**：正值为新候选节省更多，负值为固定对照节省更多。
轴范围按本页最大绝对差值向上取整到整数瓦；不同报告的轴范围可能不同，须读轴端数值。
不设置图条最小宽度，不把临界附近的微小差值放大；非零小值以带符号有效数字显示。
名义占优只取 `preferred_after`，是否反转只取 `preference_changed`，不按显示舍入重新判断。

每行同时给出相对原候选的增量 `change_in_saving_W`，用“节省增加/减少”解释方向。
展开区完整保留 before / after / other 的原始结果数字；这三项均以原基准为零点，
不同于图中比较两候选的零点。目标弱于原候选时明确提示初始阻力功率上升、但仍优于原基准。
每个工况的旧/新 `case_id`、两候选名称和空气密度，以及原/新研究内容身份、原输入 SHA-256 可逐项核对。

无需脚本、远程字体、资源、表单或外链。章节锚点、键盘焦点、原生 `details` 可用，
窄屏会将选型文字移至图条下方；颜色之外同时有符号、文字和空间方向。
打印样式展开详情；旧浏览器如仍折叠，请打印前手动展开。
始终标注 assumed、初始静风平路、零油门/制动、无运行及写回授权、结果 unknown、
科学 unvalidated；解析预估不能代替实测、原生运行、重放或独立复核。

### 保留 UTF-8 原字节并拒绝覆盖

Windows PowerShell 5.1 的 `>` 可能转码。以下使用已核实 Python 标准库，
仅在命令成功后以独占新文件保存原始 stdout；失败不会生成看似成功的 HTML。

```powershell
$saveScreen = @'
from pathlib import Path
import subprocess
import sys

result = subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen", *sys.argv[2:]], capture_output=True)
if result.returncode:
    sys.stderr.buffer.write(result.stderr)
    raise SystemExit(result.returncode)
try:
    with Path(sys.argv[1]).open("xb") as output:
        output.write(result.stdout)
except FileExistsError:
    sys.stderr.write("output exists; preserved unchanged\n")
    raise SystemExit(1)
except OSError:
    sys.stderr.write("output save failed; any partial file is not a complete report\n")
    raise SystemExit(1)
'@
C:/Python312/python.exe -B -c $saveScreen mass.html --input tools/qa/rd72/pilot.json --mass-kg 1540 --format html
```

人工审阅建议同时保留以下五组 JSON/HTML：1540 kg（强化减重）、0.61 m²（强化降风阻）、
1570 kg（合法但弱于原候选）、1547.951984962585 kg（60 km/h、Crr 0.01 的临界近邻）、
0.6499999999999999 m²（紧邻基准且仍合法的微小降风阻）。极小数值不是测量精度声明。

```powershell
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p 'test_rd72_proposal*.py' -v
```

新增测试固定父版 `7f4a68e8` 在 Windows Python 3.12.6 真实命令的双流 SHA-256，
比较默认/显式 JSON 的成功及失败字节；覆盖五目标、四案例映射、单次读取/筛选、
近零符号与同尺度、不重算选型、动态文本转义、无活动资源、输入失败与输出写入/flush 失败。
该工程测试和浏览器检查都不构成科学验收。
