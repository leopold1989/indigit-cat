# RD72-G48 offline design proposal

Draft one absolute mass or drag target from the frozen pilot. The command reads that file once, edits one candidate override in memory, and checks the draft with `load_definition` and `make_plan`. It does not write files, start solvers, or run validate, plan, preview, or `study_plan_diff`.

Labels stay `assumed` / `unvalidated`. `scientific_validation` stays `unvalidated`. The case list is the in-memory plan option diff only. It does not rank a winner, claim a power or energy effect, or mark the edited value measured. `results` stay `unknown`.

Decimal exactness of the CLI token versus the JSON number is checked by `rd72_proposal_input.py`. Accepted ranges and plain-decimal rules are unchanged.

## Command

```text
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1540
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --drag-area-m2 0.61
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1540 --format html
```

Pass exactly one `--input` and exactly one target flag, each once. `--mass-kg` edits candidate `lighter` / `mass-kg`. `--drag-area-m2` edits candidate `lower_drag` / `drag-area-m2`. The new value must be strictly below that parameter's baseline and inside the original declared range.

A repeated `--input`, `--mass-kg`, or `--drag-area-m2` is rejected even when the values match, and `--flag value` plus `--flag=value` count as two occurrences. Both targets, neither target, and a missing `--input` are the same rejection. Those argument errors exit 2 with empty stdout and one fixed finite JSON object on stderr. They do not echo the path or the token, and they do not open the input.

Default output and explicit `--format json` retain the original ASCII JSON bytes. `--format html` emits one UTF-8 Chinese page, without a BOM, directly to the binary stdout buffer. Each flag, including `--format`, is permitted once; only `json` and `html` are recognized. Invalid arguments or inputs exit 2 with empty stdout and the existing ASCII JSON diagnostic on stderr, before any HTML is emitted. No external proposal file is accepted. `--help` remains help text.

## 离线审阅页

HTML 使用同一份已校验提案对象，不重新读取输入、调用计划或启动求解器。它只展示参数值与参数差，不生成物理指标。原基准、原候选、拟议绝对目标分别列出；“从原基准到目标”是 `baseline - absolute_target`，“从原候选到目标”按 `absolute_target - previous_override` 标为“再减少”或“回调增加”。后者为正时，目标比原候选更接近基准，例如质量 1599 kg、CdA 0.64 m²，仍低于基准。kg 与 m² 不混用。

展示从原对象数值的最短十进制表示构造 Decimal，再计算输入差；保留全部有效数字，不用显示舍入判断相等。1549.9999999999998 kg 与 1550 kg 仍能区分，差量显示为 0.0000000000002 kg。此处有效数字不是科学精度承诺。原 JSON 的字段、二进制浮点运算、来源、单位和精度判定均保留。

四条案例各自列出工况 ID、候选、唯一变更选项、前后值与单位。可展开查看完整旧、新 case ID 和研究 SHA-256；核心未授权、结果未知、assumed、unvalidated、只读提案及不会写回 pilot 始终直接可见。列出 8 条未改变案例、预计 48 行、12 次运行和 12 次重放；已启动与历史剩余均为 0。执行需另行申请所有者授权及新预算。页面不显示源文件路径、文件名或无关原始表单。

版式延续离线等效报告的纸白背景、墨色文字、浅绿提示、系统中文字体和等宽数字。桌面三列值与两列变化说明，在 40rem 以下改为单列；网格使用 `minmax(0,1fr)`。数字与单位分别为行内块，长小数优先整体移到下一行，标题与三列数值采用响应字号；极长合法数字超出容器时才内部折行。64 位摘要用 `overflow-wrap:anywhere` 换行，不省略 ID。320–1440px 的实际浏览器效果须另用 Vessel 核验，解析测试不能代替该项。导航和展开控件可键盘访问且有可见焦点；打印对 `details::details-content` 设置 `content-visibility:visible`，同时展开子元素。旧版浏览器如仍隐藏详情，打印前手动展开全部详情。无脚本、外部资源、表单或网络依赖。

### PowerShell 5.1：原字节保存到新路径

先选择自己独占、父目录已存在的新路径。从源码根执行以下标准库保存示例。脚本本身为 ASCII，经 stdin 传给 Python，避免 PowerShell 5.1 转义内嵌多行 `-c` 代码的问题；**不要**用 `>`、`Out-File` 或文本管道转存 HTML。保存器接收子进程原始字节，只在成功后以 `xb` 创建新文件；保留 stderr 和非零退出，拒绝覆盖，写盘失败保留可能的部分文件。

```powershell
$saveProposal = @'
import subprocess, sys
result = subprocess.run([sys.executable, '-B', '-m', 'tools.qa.rd72_proposal', *sys.argv[2:]], capture_output=True)
sys.stderr.buffer.write(result.stderr)
if result.returncode:
    sys.stdout.buffer.write(result.stdout)
    raise SystemExit(result.returncode)
try:
    with open(sys.argv[1], 'xb') as target:
        target.write(result.stdout)
except FileExistsError:
    raise SystemExit('Output already exists; preserved unchanged')
except OSError:
    raise SystemExit('Output write failed; any partial file is retained')
'@
$saveProposal | & C:/Python312/python.exe -B - 'C:/owned/new-mass.html' --input tools/qa/rd72/pilot.json --mass-kg 1540 --format html
if ($LASTEXITCODE -ne 0) { throw "Proposal export failed: $LASTEXITCODE" }
```

该保存示例也支持 `--drag-area-m2 0.61` 或质量 `1599`；每次使用新的输出路径。不会保存失败诊断为 HTML，也不会写回 pilot。

专项检查（Python 3.12.6 标准库，不构建产品、不启动原生求解或重放）：

```powershell
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_proposal.py -v
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_proposal_input.py -v
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_proposal_report.py -v
```

测试覆盖四类目标、合法邻近小数、Windows 默认/GBK/ASCII 输出、重复格式和参数、非法输入、结构/离线资源/转义、只读输入与保存保护。浏览器与打印实际效果另行记录；工程测试不构成科学验收，科学状态保持 `unvalidated`。

## Frozen pilot

Input bytes must match `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`. Parsed `study_identity` must match `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`. Any other file is rejected before a second read.

## Field trace

| Field | Source |
| --- | --- |
| `schema` | `rd72-design-proposal-1` |
| `original.study_id` | pilot `study_id` |
| `original.study_identity` | pilot canonical identity |
| `original.source_sha256` | SHA-256 of the single bounded read |
| `proposal_study_id` | suggestion only; not stored in `definition.study_id` |
| `study_identity` | identity after the one value edit |
| `definition_study_id` | unchanged pilot `study_id` |
| `parameter.name` / `candidate_id` | `mass-kg`+`lighter` or `drag-area-m2`+`lower_drag` |
| `parameter.absolute_target` | parsed absolute CLI value |
| `parameter.previous_override` | current candidate override |
| `parameter.baseline` | baseline value of that parameter |
| `parameter.absolute_reduction` | `baseline - absolute_target` |
| `parameter.relative_reduction` | `(baseline - absolute_target) / baseline` |
| `parameter.unit` / `source` / `calibration_status` / `range` | frozen override; source `assumed`, calibration `unvalidated` |
| `affected_cases` | the 4 common cases whose options differ, ordered by `candidate_id` then `scenario_id` |
| `affected_cases[].scenario_id` / `candidate_id` | plan case key |
| `affected_cases[].before_case_id` / `after_case_id` | case id before and after the one option change |
| `affected_cases[].option` | the only changed option name |
| `affected_cases[].before` / `after` / `unit` | old value, new value, and frozen unit of that option |
| `affected_case_count` | planned cases whose effective option changed (4) |
| `unchanged_case_count` | other planned cases (8) |
| `case_count` | `len(plan.cases)` (12) |
| `case_id_changes` | same 4 cases; a case id does not change unless its option does |
| `estimated_runs` / `estimated_replays` | `len(plan.cases)` |
| `estimated_rows` | `StudyPlan.estimated_rows` (sum of case `expected_rows`; mass and drag do not change it) |
| `estimated_invocations` | `plan.estimated_invocations` (run + replay reservation) |
| `limits.max_cases` / `limits.max_invocations` | frozen plan limits |
| `invocations_started` / `newly_started` | 0 |
| `old_batch_remainder` | 0 |
| `further_runs_authorized` | false |
| `results` | `unknown` |
| `scientific_validation` | `unvalidated` |
| `pilot_write_approved` | false |
| `definition` | full study JSON for the caller to save elsewhere |

Scenarios, comparison groups, model, powertrain, other parameters, sources, ranges, references, and limits are copied. Saving `definition` and running validate, plan, preview, or `study_plan_diff` is the caller's step.

## Rejections

Repeated flags (same or different values, including mixed `--flag value` and `--flag=value`), both target flags, neither target flag, a missing `--input`, unit strings, exponents, non-finite tokens, values outside the declared range, values not strictly below baseline, a target equal to the current override, a delta that float formatting collapses back onto the current override or the baseline, a file that is not the frozen pilot, and a measured source or calibration on the edited override. Argument-shape rejections happen before the input is opened. Value-range checks still use the frozen pilot and its original declared ranges.
