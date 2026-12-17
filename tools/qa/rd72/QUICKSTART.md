# RD72 工程师入口：公开设计与本地档案

<a id="current-paths"></a>

## 本检出先选页

本节是本检出的选页目录。后文仍是历史固定命令基线，命令、身份、预算和链接都不改。`tools.qa` 只在含 `tools` 的源码工作树里，不是已安装组件。这里不授予运行、写回或调用模型。`scientific_validation` 保持 `unvalidated`。初始阻力功率可先离线判断；行程能耗须另有真实车辆或轮胎记录，不能直接声称。

| 我要做什么 | 手边已有的输入 | 先打开哪页 | 停止条件 |
|---|---|---|---|
| 交绝对质量或风阻 | 公开 [pilot.json](pilot.json) 加四字符串意图 | [DESIGN_INTENT.md](DESIGN_INTENT.md) | 无绝对数字、相对变化或单位混用则停，不生成调用 |
| 看四工况初始阻力功率 | 公开 pilot，一次只改质量或风阻 | [PROPOSAL_SCREEN.md](PROPOSAL_SCREEN.md) | 不是行程能耗。不要把多行筛选例贴进 Windows |
| 看越过临界是否换选型 | 公开 pilot 上的一个绝对目标 | [PROPOSAL_THRESHOLDS.md](PROPOSAL_THRESHOLDS.md) | 显示舍入不是精确等号 |
| 看滚阻区间或两载荷独立偏差 | 公开 pilot；区间和独立界是假设 | [INTERVAL.md](INTERVAL.md) | 假设不是测量，不能声称行程能耗 |
| 复核已有研究档案 | 操作者已核实的本机目录 | [MODEL_HANDOFF.md](MODEL_HANDOFF.md) | 没有目录就停，记 NOT_RUN。不读取、不上传、不调用模型 |
| 使用真实车辆或轮胎数据 | 试验人员自己的一条记录 | [MEASUREMENT_INTAKE.md](MEASUREMENT_INTAKE.md) | 预检不批准写入；没有记录就不能声称行程能耗 |

已核步骤：`python -B -m tools.qa.rd72_design_intent --input tools/qa/rd72/pilot.json`（意图只走 stdin），`python -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --mass-kg 1540`，`python -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --drag-area-m2 0.61`。路径不存在时停：`python -B -m tools.qa.rd72_answer_request --study <verified-study> --scenario-id v60_rr10`。

命令只针对提交 [`ccb86eb6`](https://github.com/leopold1989/indigit-cat/commit/ccb86eb6bb90909e4bbdf2cf546a4bd8c4c7502c)。在包含 `tools` 的源码根运行，使用已有标准库。本页示例不要求安装。

## 两条路

只有公开 [`pilot.json`](pilot.json) 时，可以做 `validate` / `plan` / `preview`、等效设计的 JSON 和 HTML，以及 `1540` kg 或 `0.61` m² 的单参数提案。不读取 #117 档案。

已经有操作者核实过的本机研究目录时，还可以做 brief、单工况 request、review、离线答卷核对和原始 `inspect` 预检。答卷由操作者保存并复核。本页不自动读取、不上传该目录。本机没有这份原件时，档案步骤记 **NOT_RUN**。

## 冻结试点

`#111` 的唯一研究 JSON 用这个路径，不要从议题正文粘贴。

文件字节 SHA-256（UTF-8、无 BOM、LF、末尾一个 LF）：

`8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`

规范化 **study_identity**（与文件字节摘要不是同一枚）：

`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`

`validate` / `plan` / `preview` 对这份文件：12 个案例（3 个候选 × 4 个工况），48 个预计行，8 对单变量比较。下面三项分开计，后文用同一组数字。

冻结规划：`estimated_runs` 12 + `estimated_replays` 12 = 24 个预留原生槽。这是 plan/preview 的规划值，`invocations_started` = 0，不是已经执行的次数。

#117 历史消耗：12 次运行 + 12 次重放，合计 24/24，剩余 0。这 24 次只由 [`#117`](https://github.com/leopold1989/indigit-cat/issues/117) 支配。不要再执行 `run` 或 `replay`，不要改预算，不要重写这段历史。

当前离线新增：0。当前预检不调用原生程序。本页的 validate、plan、preview、等效、提案、区间、计划差和题卡都不启动原生程序。

参数来源是 `assumed`，`scientific_validation` 是 `unvalidated`。模型评分是 **NOT_RUN**。退出 0 不是科学验收，也不能当成整车标定。静态索引状态与历史回执可以不同。[`tools/design_study/README.md`](../../design_study/README.md#rd72) 里已有的历史记录是：该试点静态索引为 `not_checked`，同一张完整回执记录 12 例 `reproduced`，重放剩余 0。`reproduced` 不是科学验证。

历史原生路径写法（操作者提供的 SDK 根，不是绑死本机的绝对路径）在 [`tools/design_study/README.md`](../../design_study/README.md#native-execution)，那一节不是 RD72 重跑配方。

## 入口落在哪

| 入口 | 纯源码 QA | 可选 `design_study` 安装 | 需要真档案 |
|---|---|---|---|
| `python -B -m tools.design_study` 的 `validate` / `plan` / `preview` | 是 | 是，`cmake --install … --component design_study` 且 `PYTHONPATH=<prefix>/share/vehicle`（[LOCAL_BUILD_GUIDE](../../../docs/LOCAL_BUILD_GUIDE.md#design-study)） | 否，公开 pilot 即可 |
| `inspect` / `road-load` / `report` | 是 | 同上，组件里有这些子命令 | 是 |
| `python -B -m tools.qa.*`（等效、提案、区间、计划差、题卡、答卷、trace、compare） | 仅源码树 | 否，不在产品安装白名单 | 见下面两条路线 |
| `tests/design_study` | 仅源码 / 测试 | 不随安装组件分发 | 否 |

文档中的 Windows 参考解释器是 Python **3.12.6**。请在自己的源码根核对解释器、退出码和 stderr。本页不表示读者的机器已经跑过这些命令。Windows PowerShell 5.1 的重定向限制见下一节。

## 哪些 stdout 是二进制 UTF-8

| 命令 | stdout |
|---|---|
| `validate` / `plan` / `preview`、等效设计的默认或 `--format json`、提案、区间、计划差 | 文本 `print` 的 ASCII JSON，不是二进制缓冲区 |
| `rd72_question_check export-cards` | 文本 JSON。编码放不下字符时整份改为 `\u` 转义，见 [QUESTION_CHECK.md](QUESTION_CHECK.md) |
| `python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format html` | 二进制 UTF-8，无 BOM，直接写 stdout 缓冲区 |
| `python -B -m tools.design_study road-load --study <verified-study> --format html` | 同样是二进制 UTF-8。需要真档案，此处 **NOT_RUN** |

Windows PowerShell 5.1 的 `>` 和 `Out-File` 会把 stdout 当文本再编码，可能改变上述两路 HTML 的字节，也可能盖掉已有文件。不要用它们保存或覆盖报告，不要改执行策略，不要把模型输出或答卷正文拼进 shell。

下面是保留原始字节、并且拒绝覆盖已有文件的最短例子。父目录必须已经存在。程序只在命令退出 0 之后用 `xb` 新建文件；目标已存在时原字节不动。完整的进程内写法见 [EQUIVALENCE.md](EQUIVALENCE.md) 的「无二次转码、拒绝覆盖的保存方法」，这里不复制。`road-load --format html` 的同类保存见 [`tools/design_study/README.md`](../../design_study/README.md#rd72)。

把程序存成仓库外的新文件 `exclusive_save.py`，再从源码根运行。参数是新的输出路径，不是已有报告：

```text
python -B exclusive_save.py ../outside/equivalence.html
```

```python
# rd72-quickstart-exclusive-save
import subprocess
import sys
from pathlib import Path

target = Path(sys.argv[1])
proc = subprocess.run(
    [sys.executable, "-B", "-m", "tools.qa.rd72_equivalence",
     "--input", "tools/qa/rd72/pilot.json", "--format", "html"],
    stdout=subprocess.PIPE,
    check=False,
)
if proc.returncode:
    sys.stdout.buffer.write(proc.stdout)
    raise SystemExit(proc.returncode)
try:
    with target.open("xb") as handle:
        handle.write(proc.stdout)
except FileExistsError:
    raise SystemExit("Output already exists; preserved unchanged")
```

## 路线一：公开设计

不需要研究目录，不启动求解器、Qt 或网络。三条设计命令的 `study_identity` 必须等于上面的内容身份，不要和文件字节 SHA-256 混用。

```text
python -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
python -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
python -B -m tools.design_study preview --input tools/qa/rd72/pilot.json
```

退出 0，stderr 为空。`validate` 的 `status` 为 `valid`、`case_count` 为 12。`plan` 为 12 个案例、`estimated_rows` 48、`estimated_invocations` 24。`preview` 为 8 对比较且都是 `single_variable`，`invocations_started` 0，`estimated_runs` 12，`estimated_replays` 12，`scientific_validation` 为 `unvalidated`。这里的 12 与 12 是冻结规划，`invocations_started` 0 是这一步的新增原生调用，不是 #117 历史消耗。

等效设计的 JSON 与 HTML，字段和拒绝条件见 [EQUIVALENCE.md](EQUIVALENCE.md)：

```text
python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json
python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format json
python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format html
```

默认和 `--format json` 的 stdout 字节相同：退出 0，stderr 为空，`schema` 为 `rd72-equivalence-1`，`command_status` 为 `ok`，`scenario_count` 4，`planned_case_count` 12，`native_invocations` 0，`scientific_validation` 为 `unvalidated`。`--format html` 才是上一节的二进制 UTF-8 页，开头是 `<!doctype html>`。输入被拒绝时即使写了 `--format html` 也只输出失败 JSON，退出 2，不生成 HTML。

单参数提案见 [PROPOSAL.md](PROPOSAL.md)。一次只改一个绝对目标，命令自己不写文件：

```text
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1540
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --drag-area-m2 0.61
```

退出 0，stderr 为空。`affected_case_count` 4，`unchanged_case_count` 8，`estimated_rows` 48，`invocations_started` 0，`pilot_write_approved` 为 false，`scientific_validation` 为 `unvalidated`。

同一条公开路线上仍可用的检查，细节分别在专页里：

```text
python -B -m tools.qa.rd72_interval --input tools/qa/rd72/pilot.json --crr-min 0.010 --crr-max 0.012
python -B -m tools.qa.study_plan_diff --before tools/qa/rd72/pilot.json --after tools/qa/rd72/pilot.json
python -B -m tools.qa.rd72_question_check export-cards
```

区间 `[0.010, 0.012]`：`v60` 为 `crosses`，`v100` 为 `strictly one side`，且 `v100` 的 `out_of_domain_math` 为 true。见 [INTERVAL.md](INTERVAL.md)。同一份 pilot 互比时 `command_status` 为 `ok`、`verdict` 为 `identical`。见 [PLAN_DIFF.md](PLAN_DIFF.md)。`export-cards` 为 `ok: true`、`count: 18` 的定位卡，卡上没有答案。`model_score_claim` 不在题卡上；它留在 `check` 的评分对象里，并且仍是 `NOT_RUN`。见 [QUESTION_CHECK.md](QUESTION_CHECK.md)。

公开无效例：两个提案标志一起给，退出 2，stdout 为空，不打开输入。

```text
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1540 --drag-area-m2 0.61
```

`--format` 不是 `json|html`，或输入文件不存在：退出 2，stdout 是失败 JSON 而不是 HTML。

```text
python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format xml
python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/does-not-exist.json
```

## 路线二：已核实的本地档案

把 `<verified-study>` 换成操作者已经核对过的目录。下面不读取、不上传私人研究；没有原件就不要运行。答卷文件由操作者自己保存和复核，不要把答卷正文贴进命令行。

| 步骤 | 真实入口 | 和旁边步骤的差别 | 能否产生 HTML |
|---|---|---|---|
| brief | `python -B -m tools.design_study road-load --study <verified-study> --format brief` | 整份档案的一行 JSON 合同。见 [AGENT_TOOL.md](AGENT_TOOL.md) 和 [brief.schema.json](brief.schema.json) | 否 |
| 单工况 request | `python -B -m tools.qa.rd72_answer_request --study <verified-study> --scenario-id v60_rr10` | 只抽出一个工况的未填写三处模板，不评分。见 [ANSWER_REQUEST.md](ANSWER_REQUEST.md) | 否 |
| review | `python -B -m tools.qa.rd72_answer_review --study <verified-study> --scenario-id v60_rr10 --answer filled-answer.json` | 操作者持有的答卷文件必须严格对应该工况模板，然后才用原判定。`--answer` 是路径，不是 `@文件`。见 [ANSWER_REVIEW.md](ANSWER_REVIEW.md) | 否 |
| 离线提交 | `python -B -m tools.qa.rd72_answer_check --study <verified-study> --answer @answer.json` | 操作者提交一组已填断言，对照当次 brief。不是 review 的三字段全卷，也不是不读档案的题库 `check`。见 [ANSWER_CHECK.md](ANSWER_CHECK.md) | 否 |
| 原始预检 | `python -B -m tools.design_study inspect --study <verified-study>` | 只读核对本地证据和指标，不调用原生程序，不使用构建绝对路径。不要加 `--seal`（那会写新索引） | 否。stdout 是 JSON |

同一条原版 `road-load` 命令只有显式 `--format html` 才把 HTML 写到二进制 stdout；默认和 `--format json` 是 JSON，`--format brief` 不是 HTML。`report` 能在研究目录内新建一个直接子级 `.html`，stdout 仍是 JSON 回执，已有目标会被拒绝；没有原件时不运行。单对 trace 见 [TRACE.md](TRACE.md)，原生与解析对照见 [COMPARE.md](COMPARE.md)。对照的已有命令是 `python -B -m tools.qa.rd72_compare --study <verified-study> --reference-dir tests/design_study/fixtures/rd72`，可加已有的 `--portable`。没有核实过的研究目录就不要运行，不要上传输出。这些都是源码树 QA，可选安装里没有 `tools.qa`。

题库 `check` 不读研究目录，答卷仍由操作者掌握：

```text
python -B -m tools.qa.rd72_question_check check --answers sheet.json
```

三项再对齐一次。冻结规划：`estimated_runs` 12 + `estimated_replays` 12 = 24 个预留原生槽。#117 历史消耗：12 次运行 + 12 次重放，合计 24/24，剩余 0。当前离线新增：0。当前预检不调用原生程序。不要对这份试点再执行 `run` 或 `replay`。静态索引状态与历史回执可以不同。`reproduced` 不是科学验证。上述退出码都不表示科学验收。`scientific_validation` 保持 `unvalidated`。

## 专页

| 文档 | 入口 |
|---|---|
| [EQUIVALENCE.md](EQUIVALENCE.md) | `tools.qa.rd72_equivalence` |
| [PROPOSAL.md](PROPOSAL.md) | `tools.qa.rd72_proposal` |
| [AGENT_TOOL.md](AGENT_TOOL.md) | `tools.design_study road-load --format brief` |
| [ANSWER_REQUEST.md](ANSWER_REQUEST.md) | `tools.qa.rd72_answer_request` |
| [ANSWER_REVIEW.md](ANSWER_REVIEW.md) | `tools.qa.rd72_answer_review` |
| [ANSWER_CHECK.md](ANSWER_CHECK.md) | `tools.qa.rd72_answer_check` |
| [INTERVAL.md](INTERVAL.md) | `tools.qa.rd72_interval` |
| [PLAN_DIFF.md](PLAN_DIFF.md) | `tools.qa.study_plan_diff` |
| [QUESTION_CHECK.md](QUESTION_CHECK.md) | `tools.qa.rd72_question_check export-cards` / `check` |
| [TRACE.md](TRACE.md) | `tools.qa.road_load_trace` |
| [COMPARE.md](COMPARE.md) | `tools.qa.rd72_compare` |
| [CROSSOVER.md](CROSSOVER.md) | `tools.qa.rd72_crossover`（公开 pilot，不读档案） |

设计研究命令的其余说明：[`tools/design_study/README.md`](../../design_study/README.md#rd72)。

## 来源链接

下面三个链接是稳定来源和历史参考。它们不记载议题开关，也不表示读者的机器已经验证。本页命令以正文示例和专页为准。

- [`#160`](https://github.com/leopold1989/indigit-cat/issues/160) — 解析对照中的主机路径。可用范围见 [COMPARE.md](COMPARE.md)：`python -B -m tools.qa.rd72_compare --study <verified-study> --reference-dir tests/design_study/fixtures/rd72`，以及同一命令已有的 `--portable`。没有操作者核实过的研究目录就不要运行，不要上传输出。
- [`#161`](https://github.com/leopold1989/indigit-cat/issues/161) — 题卡与答卷的历史参考。可用范围是本页已经写出的 `export-cards` 和 `check --answers`，见 [QUESTION_CHECK.md](QUESTION_CHECK.md)。
- [`#164`](https://github.com/leopold1989/indigit-cat/issues/164) — 组合树只读复查的历史参考，不是一条产品命令。当次平台和未跑项留在该次回执。

不要在这里发明还没有的命令行标志。不要为了跑这些例子去改产品安装列表、CMake 组件或求解器包装。
