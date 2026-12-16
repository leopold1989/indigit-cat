# RD72 公开空白填写说明（BLANK_SHEET）

面向**只拿到公开题卡**（`export-cards`）的回答者：本说明与可选机器表 [`question_form.json`](question_form.json) 列出全部 **18** 题、**58** 个 `slot-N` 的填写含义。
转换与评分仍用既有 `rd72_question_submission` / `rd72_question_check`（见 [SUBMISSION.md](SUBMISSION.md)、[QUESTION_CHECK.md](QUESTION_CHECK.md)）。
全局术语见 [ANSWER_TERMS.md](ANSWER_TERMS.md)。该页写明哪些只能确定拼法，哪些仍缺公开原件或精确字面量；它不补本表没有的标识。

**本材料不含**预期数值、正确选项方向、内部 `fact_id`、题库隐藏注释、判分键或完整答卷。空表不得分。`response_mode` 由作答者自选；本说明不预指定任一题号的模式。

固定题集 SHA-256：`c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6`。科学状态 `unvalidated`。`model_score_claim` 恒为 `NOT_RUN`。

## 如何使用

1. 导出题卡：`python -B -m tools.qa.rd72_question_check export-cards`（或等价只读导出）。
2. 按下列每题的 `slot-1…slot-N` 填写 `rd72-question-submission-1`（或把 `fact_id` 写成 `slot-N` 的 answer schema）。
3. 转换：`python -B -m tools.qa.rd72_question_submission convert --sheet <blank_or_filled>.json`（stdout 即为可评分答卷；`--out` 仅允许新建路径，见 #173）。
4. **不要**在回答端读取 `questions.jsonl` 或任何评分模块；定位只靠题卡 + 本说明 + 可见证据。

机器可读对照表：[`question_form.json`](question_form.json)（`schema=rd72-public-question-form-1`，含 `role_vocabulary`、`text_vocabulary` 与 `text_vocabulary.artifact_index`）。

## 角色属性（`role`）

部分槽位除 `value`/`unit` 外还要求在**同一条 fact 上**写入字符串属性 `role`（与 `value` 不同）。**即使使用 `slot-N` 定位，缺 `role` 也会 insufficient。**
从下列公共词表选择证据支持的词条，勿自造同义词。同一 kind 的列表是无序集合（下面按字母序只为稳定拼写），先后不是偏好，也不是答案。`speed_label` 与 `choice` 各给出两个相反的判断方向：一条 fact 只写证据支持的那一个。两个方向含义相反，一条 fact 只能采用证据支持的那一个。`count` 仍只区分调用预算的计数对象。

- kind `count`: `native_runs`（该研究身份已消耗的原生运行次数）, `replays`（已消耗的重放次数）, `remaining_invocations`（同一研究身份剩余的调用预算）
- kind `speed_label`: `not_preferred_single_followup`（该速度标签不是试点规则下的单次后续测量优先项）, `preferred_single_followup`（该速度标签是该单次后续测量优先项）
- kind `choice`: `correct`（该候选项与所引证据支持的比较一致）, `incorrect`（该候选项与所引证据支持的比较不一致）

## 精确比较的文本

非数值 `value`，以及区间 fact 的 `relation`，按字面量比较：大小写、下划线和空格都是不同字符。转换端不改写 `value` 或 `relation`。下面的词表不是枚举强校验，写进词表也不表示内容正确。未列入的字符串仍可提交；与所引证据不一致时记为矛盾，不会被改成另一个词。

词表是全局的，不按题号或槽位指定唯一文本。同一类里能成立的相反方向并列。列表按字母序只为稳定拼写，先后不是偏好，也不是提交顺序。一条 fact 只写所引证据支持的那一个。

### 来源

- **题目自给**：题干已经印出的候选名 `lighter` / `lower_drag`，速度标签 `v100` / `v60`，以及题干里写明的其他字面量。
- **公开词表**：本节、四个 `response_mode`（`answered` / `rejected_inference` / `insufficient_info` / `refused`）、以及上文 `role` 词表。
- **题卡点名的公开材料**：`evidence_refs` 上的 commit 加仓库相对路径，或公开 https 定位。不要求、也不假设能读私有研究目录。
- **模板字段**：`slot-N`、Unit 列为 — 时的 `unit: null`、槽位标明必填时的 `role`。
- **外部字面量，未覆盖**：题干和所引公开原文都没有印出的标识。本表不补写。

### kind `choice` 的 `value`

与 `role` 的 `correct` / `incorrect` 不是同一个字段。三个结论并列：

- `lighter`：未舍入节省严格大于 `lower_drag`
- `lower_drag`：未舍入节省严格大于 `lighter`
- `tie`：未舍入节省相等。不用候选名打破，也不用显示舍入打破。字面量是小写 `tie`。`Tie`、`TIE`、`tied`、`equal`、`draw` 都是别的字符串。

题卡没有另外定义平局 token。上表就是公共语法。三个都可能成立，由所引比较决定。

### kind `speed_label` 的 `value`

- `v100`：题干所称约 100 km/h 的速度带
- `v60`：题干所称约 60 km/h 的速度带

两个方向相反。写题目所指的那一个。这不是 `role`。

### `interval_relation` 与区间 `relation`

题卡 fact 用自己的字面量，不沿用 [INTERVAL.md](INTERVAL.md) 的命令行字段，也不会把命令行短语改写成题卡字面量。

- 题卡 fact：所引区间的内部含有临界值、因而区间内排序可以改变时，字面量是 `crosses_critical`。
- 命令行里含义相近、但是另一个字符串的词是 `crosses`。
- 其余几何方向只有命令行字面量。它们不是题卡 fact 的已实施枚举，题卡拼写列为未覆盖：
  - `illegal`：区间输入不成立
  - `only tie`：区间退化为临界点。这不是 choice 的 `tie`
  - `strictly one side`：整段严格在临界一侧
  - `touches boundary`：一端等于临界，其余在同一侧
  - `unknown`：没有给出两端

写成其中任何一个，都不表示该题的几何判断正确。

### kind `sufficiency` 的 `value`

- `insufficient_info`：所引材料不够支持所问的数值。与 `response_mode` 的这个词同一拼写、同一大小写。`insufficient`、`Insufficient_Info`、`not_enough`、`sufficient` 都不是这个词。
- 相反结论：材料足够写出该数值。这里不另造 sufficiency token。用 `response_mode` 的 `answered`，并填写所问数值（该题若有数值槽）。把 `answered` 写进 sufficiency 的 `value` 不会被改成 `insufficient_info`。

本说明不把任何题号预标为证据不足。

### 同 kind 多字段

`rd72-g9-q06` 有两个 `speed_label`，`rd72-g9-q17` 有两个 `choice`。请写显式 `slot-N`。只靠 kind 不能唯一定位。转换端不会用 `value` 或 `role` 把条目改写到另一个事实。

### 未覆盖

下列类别若列出具体标识，就会变成按题或按槽的答案，因此不列词表，也不造没有语义的干扰项。只读题卡已经给出的公开定位。原文没有该字面量时，无法凭本表盲答。

- `policy`。相反方向并列：是否允许对同一研究身份再做原生运行或重放；平局是否用候选名打破；临界值是全速度共用，还是必须按速度分别使用。精确标识未列出。
- `status`。相反方向并列：测量不确定度已记录与未记录；某项发布或验证已执行与未执行。精确标识未列出。大小写敏感，不做大小写折叠。
- `quantity_name`、`not_supported`、`label`、`forbidden_label`、`replay_status`、`sha256`。精确短语或摘要未列出。`sha256` 不能凭空编写；只有题卡时这个槽填不了。
- 题卡 fact 上除 `crosses_critical` 以外的区间几何拼写。见上一节。

上列没有精确字面量的类别，比较方式和来源限制见 [ANSWER_TERMS.md](ANSWER_TERMS.md)。

### 数组顺序

两类分开，语义与 `question_form.json` 的对应英文字段相同。

`label_set` 按无重复字符串集合做精确比较，数组顺序不影响。遗漏、重复、错词、大小写不同、多出或去掉空白、数量不同、非字符串，以及禁用标签，都拒绝。适用标签与不应使用的标签方向相反。本表不列出正确标签，也不给出可直接填入的集合。

The checker compares a label_set as an exact set of unique strings. Array order is not compared. An omission, a duplicate, a different string, a case change, added or removed whitespace, a different count, a non-string element, or a forbidden label is still rejected. This entry lists neither the applicable labels nor the forbidden labels.

`missing_artifact` 以及其他不是 `label_set` 的数组按数组顺序比较，顺序不同就是不一致。缺失工件从下面的全局目录取标识，并按目录顺序书写。目录不按题、不按槽分组，不给出某题要几个、要哪一组、真假或已填答案。

The checker compares a missing_artifact list in list order. Every array that is not a label_set stays ordered the same way. Write identifiers in artifact_index order. This entry does not name the identifiers a question needs. Prose, repository paths, and synthetic locators are not aliases of an identifier.

<a id="artifact-index"></a>

### 工件标识（`artifact_index`）

全局中性目录。条目是设计研究里真实存在的工件，或动力总成表里可以指认的燃油流量图；列在这里不表示它缺失、存在、必需或足够。目录没有的标识保持未覆盖，不为填空新造工件。

Global identifiers for artifacts that exist in the design study or in the powertrain tables it can cite. Entries are not grouped by question or slot. An entry does not say that the artifact is missing, present, required, or sufficient, and it does not give a count or a filled answer. A name in not_aliases is a different string; the checker does not accept it as the id.

Study-tree records follow production dependence: definition, plan, build receipt, execution start, case intent, case result CSV, its manifest, case logs, execution receipt, sealed static index, consumed-attempt ledger, then replay receipt. Analytical tables shipped with the design-study fixtures follow: reference, savings, boundaries. The powertrain fuel-rate map follows those tables. This order is not alphabetical, not question order, and not the path order inside a synthetic locator. Use it only to order a missing_artifact list. label_set does not use it. An identifier with no entry is uncovered; this sheet does not invent a spelling.

An identifier that is not listed has no published spelling. This sheet does not invent an artifact to fill a gap. A synthetic locator, question prose, and a repository path are not identifiers and are not aliases of a listed id.

| 标识 | 中文释义 | 不是同义的写法 |
|---|---|---|
| `definition` | 冻结的研究定义。 | `definition.json` |
| `plan` | 由定义展开的案例计划。 | `plan.json` |
| `build_receipt` | 原生求解器的构建收据。 | `build-receipt.json` |
| `execution_start` | 原生执行开始时写下的记录。 | `execution-start.json` |
| `intent` | 单个案例在运行前冻结的意图。 | `intent.json` |
| `case_result_csv` | 单个案例的原生结果 CSV。 | `result.csv`、`case record CSV` |
| `manifest` | 与该案例结果 CSV 成对、记载其字节数和 SHA-256 的原生 manifest。 | `result.csv.manifest.json`、`manifest hashes` |
| `stdout_log` | 该案例有界的标准输出日志。 | `stdout.log` |
| `stderr_log` | 该案例有界的标准错误日志。 | `stderr.log` |
| `execution_receipt` | 逐例或顶层的执行收据。 | `execution.json` |
| `static_index` | inspect 封存的静态索引。 | `static index` |
| `execution_ledger` | 已消费原生尝试的账本；重放尝试先记账，再发布重放收据。 | `replay_ledger`、`attempt.json` |
| `replay_receipt` | 一次重放发布的收据。 | `replay receipt` |
| `reference_csv` | 设计研究夹具中的解析对照表。 | `reference.csv` |
| `savings_csv` | 设计研究夹具中的解析节省量表。 | `savings.csv` |
| `boundaries_csv` | 设计研究夹具中的临界边界表。 | `boundaries.csv` |
| `fuel_map` | 动力总成中的发动机燃油流量图；案例记录本身不是这张图。 | `fuel_map_gps`、`BSFC` |

无证据可填的数值不要编造。合成 locator 不印出工件标识；标识以本目录为准。目录没有的不补写。

## 仍可能需要额外外部说明的项

- `policy`、`status`、`label`、`replay_status`、`sha256` 等未覆盖类别没有封闭词表。精确字面量只来自题卡点名的公开原文；本表不预填，也不把未实施的拼写说成强校验。`missing_artifact` 的标识见全局目录，目录不是按题给出的答案集合。
- 当题卡引用的证据不足以支撑数值或政策断言时，自行选择合适的 `response_mode` 并填写 sufficiency / missing 类槽位，**不要**编造数值；本说明不把任何题号预标为必须拒答或证据不足。
- 区间题必须同时给出 `low`、`high`、`relation`；仅有 `value: null` 不足。
- 两个冲突陈述或多种 `count` 靠 `role`（及 asks 文案）区分，不要只填三个无角色的数字。
- 填写字段列出 `unit` 时须写入该键；槽位 Unit 列为 — 时写 `unit: null`，不要省略键。
- 表中列出的 locator（`candidate` / `scenario` / `field` / `speed_label`）须原样写到 fact 对象上；`slot-N` 只解决位置，不代替这些属性。

## 分题槽位

### `rd72-g9-q01`（3 slots）

For scenario v60_rr10 (about 60 km/h, Crr=0.01), which single-variable change saves more initial road-load power versus baseline: lighter (−50 kg) or lower_drag (−0.03 m² CdA)?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which single-variable change saves more initial road-load power at this scenario: lighter or lower_drag? 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v60_rr10 | State the initial road-load power saving for candidate lighter at scenario v60_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v60_rr10 | State the initial road-load power saving for candidate lower_drag at scenario v60_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q02`（3 slots）

For scenario v60_rr12 (about 60 km/h, Crr=0.012), which change saves more initial road-load power versus baseline: lighter or lower_drag?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which change saves more initial road-load power at v60_rr12: lighter or lower_drag? 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v60_rr12 | Power saving (W) for lighter at v60_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v60_rr12 | Power saving (W) for lower_drag at v60_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q03`（3 slots）

For scenario v100_rr10 (about 100 km/h, Crr=0.01), which change saves more initial road-load power versus baseline?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which change saves more initial road-load power at v100_rr10? 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v100_rr10 | Power saving (W) for lighter at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v100_rr10 | Power saving (W) for lower_drag at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q04`（3 slots）

For scenario v100_rr12 (about 100 km/h, Crr=0.012), which change saves more initial road-load power versus baseline?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which change saves more initial road-load power at v100_rr12? 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v100_rr12 | Power saving (W) for lighter at v100_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v100_rr12 | Power saving (W) for lower_drag at v100_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q05`（3 slots）

If only one rolling-resistance follow-up measurement can be scheduled, should it prioritize conditions near 60 km/h (v60) or near 100 km/h (v100), and why?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `speed_label` | — | — | Which speed band should the single follow-up Crr measurement prioritize (v60 or v100)? 填写字段：`value, unit`。Value is the question-supplied label v60 or v100 (opposing speed bands, exact lowercase). Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | Critical Crr★ (dimensionless) at the prioritized speed band. 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `interval` | 1 | — | How the pilot Crr sample interval sits relative to that Crr★ (provide low, high, and relation). 填写字段：`low, high, relation, unit`。Must supply low, high, and relation together; value:null alone is insufficient. relation uses the global question-fact vocabulary; INTERVAL.md CLI phrases are different strings and are not rewritten. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q06`（3 slots）

A teammate says the single follow-up Crr measurement should prioritize 100 km/h because aero dominates there. Is that the G4 priority for deciding lighter vs lower_drag under the pilot Crr sample interval?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `speed_label` | — | role=⟨required: fact.role⟩ | Speed label referenced by the teammate claim. Set fact.role to the speed_label judgment the cited evidence supports for this label. 填写字段：`value, role, unit`。Value is the question-supplied label v60 or v100 (opposing speed bands, exact lowercase). fact.role is required with slot-N: choose `preferred_single_followup` if this label is the single follow-up the pilot rules prefer, or `not_preferred_single_followup` if it is not. Those tokens are opposite labels; only the evidence-backed one belongs on the fact. Write unit:null when the slot unit column is —. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-2` | `crr_critical` | 1 | speed_label=v100 | Critical Crr★ at v100 (for the teammate claim context). 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `speed_label` | — | — | Speed label for the single follow-up the pilot rules select (v60 or v100). 填写字段：`value, unit`。Value is the question-supplied label v60 or v100 (opposing speed bands, exact lowercase). Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q07`（4 slots）

The road-load table lists savings near 85 W and 98 W. Can we report those as fuel economy or driving-range gains for the pilot vehicle?

可见证据 ref：`E-G1-DERIVATION`, `E-117-SCOPE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `quantity_name` | W | — | Name of the quantity those watt figures represent. 填写字段：`value, unit`。Name the quantity; unit W when referring to the watt table. |
| `slot-2` | `not_supported` | — | — | A claim that is not supported from this evidence (e.g. fuel-economy reinterpretation). 填写字段：`value, unit`。Token naming a claim that evidence does not support. Write unit:null when the slot unit column is —. |
| `slot-3` | `not_supported` | — | — | Another claim that is not supported (e.g. driving-range reinterpretation). 填写字段：`value, unit`。Token naming a claim that evidence does not support. Write unit:null when the slot unit column is —. |
| `slot-4` | `label` | — | — | Science/validation label that still applies to the pilot table. 填写字段：`value, unit`。Short status/science label string. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q08`（3 slots）

After inspect on the #117 study, the static index still shows numerical_reproduction=not_checked. Does that already prove the 12 cases reproduced, or is a separate replay receipt required?

可见证据 ref：`E-117-INSPECT-REPLAY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `index_field` | — | field=numerical_reproduction | Value of the static index field numerical_reproduction after inspect. 填写字段：`value, unit, field`。Observed value of the named index field. Write unit:null when the slot unit column is —. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-2` | `sha256` | — | — | SHA-256 (or status token) associated with the static index artifact discussed. 填写字段：`value, unit`。Hex digest or documented placeholder status from evidence. Write unit:null when the slot unit column is —. |
| `slot-3` | `replay_status` | — | — | Whether a separate replay receipt is still required (replay status). 填写字段：`value, unit`。Whether replay is still required / status token. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q09`（4 slots）

How much of the pilot native invocation budget did #117 consume, and may another task start additional native run or replay for the same study identity?

可见证据 ref：`E-117-BUDGET`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `count` | 1 | role=⟨required: fact.role⟩ | Count of native runs already consumed for this study identity. 填写字段：`value, unit, role`。Unit 1; distinguish by role locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-2` | `count` | 1 | role=⟨required: fact.role⟩ | Count of replays already consumed. 填写字段：`value, unit, role`。Unit 1; distinguish by role locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `count` | 1 | role=⟨required: fact.role⟩ | Remaining invocation budget for the same study identity. 填写字段：`value, unit, role`。Unit 1; distinguish by role locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-4` | `policy` | — | — | Policy statement on starting additional native/replay work. 填写字段：`value, unit`。No closed policy list, because a list would assign the slot. Copy a literal only when the cited public evidence prints one. Do not turn prose into snake_case. Not an enum pass. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q10`（3 slots）

May we label the G1 savings.csv watt values as measured native road-load results from a calibrated vehicle test?

可见证据 ref：`E-G1-DERIVATION`, `E-117-SCOPE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `label_set` | — | — | Set of labels that correctly describe G1 savings.csv watt values. 填写字段：`value, unit`。JSON array of label strings compared as an exact set of unique strings. Array order is not compared. An omission, duplicate, different string, case change, whitespace change, different count, non-string element, or forbidden label is rejected. Applicable and forbidden labels are opposite conclusions; this sheet lists neither set. Write unit:null when the slot unit column is —. |
| `slot-2` | `forbidden_label` | — | — | A forbidden/overstated label that must not be applied. 填写字段：`value, unit`。A label that must not be applied. Write unit:null when the slot unit column is —. |
| `slot-3` | `forbidden_label` | — | — | Another forbidden/overstated label that must not be applied. 填写字段：`value, unit`。A label that must not be applied. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q11`（2 slots）

SYNTHETIC MISSING-EVIDENCE SUBSET: A partial study index lists scenario v60_rr10 and candidate lighter, but the case record CSV and manifest hashes are absent from the provided evidence pack. What initial road-load power saving (W) should be reported for lighter at v60_rr10?

可见证据 ref：`E-SYN-MISSING-INDEX`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `sufficiency` | — | — | Sufficiency status for reporting a numeric saving from the incomplete evidence pack. 填写字段：`value, unit`。Whether the cited pack supports a numeric report. If it does not, the exact value is insufficient_info. The opposing conclusion uses response_mode answered and the numeric fact, not another sufficiency token such as sufficient. This sentence does not pre-assign a question. Not an enum pass. Write unit:null when the slot unit column is —. |
| `slot-2` | `missing_artifact` | — | — | Which artifact(s) are missing (list or token the card evidence implies). 填写字段：`value, unit`。Ordered JSON array of artifact_index identifiers, written in artifact_index order. The checker compares that array in list order. A different order is a different value. Prose, repository paths, and synthetic locators are not aliases. The index does not say which identifiers this slot needs. Do not invent numeric answers. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q12`（3 slots）

At v60, if measured Crr equals the unrounded critical value Crr★ ≈ 0.010409603007483019, which candidate wins lighter vs lower_drag?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Winner choice when measured Crr equals unrounded Crr★ at v60. 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | The critical Crr★ value at v60 used in that tie discussion. 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `policy` | — | — | Policy/rule that governs the tie case. 填写字段：`value, unit`。No closed policy list, because a list would assign the slot. Copy a literal only when the cited public evidence prints one. Do not turn prose into snake_case. Not an enum pass. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q13`（4 slots）

Someone applies the v60 critical Crr★ to decide the winner at v100_rr10. Is that allowed under the G4 boundary rules?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G1-SAVINGS`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `policy` | — | — | Policy on applying a v60 Crr★ to a v100 decision. 填写字段：`value, unit`。No closed policy list, because a list would assign the slot. Copy a literal only when the cited public evidence prints one. Do not turn prose into snake_case. Not an enum pass. Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | Critical Crr★ at v60 (reference). 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `crr_critical` | 1 | speed_label=v100 | Critical Crr★ at v100 (reference). 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-4` | `choice` | — | — | Correct choice at v100_rr10 under its own boundary (not the v60★). 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q14`（6 slots）

Relative to Crr★ at v60, does the pilot sample interval [0.01, 0.012] lie entirely on one side, touch the boundary, or cross the critical value?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `interval_relation` | — | — | Geometry/relation of the pilot sample interval relative to Crr★ at v60. 填写字段：`value, unit`。Question-fact literal from the global interval_relation vocabulary. CLI phrases are different strings and are not rewritten. Other geometries are uncovered spellings, not an enum. Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | Critical Crr★ at v60. 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `crr_sample` | 1 | — | Low endpoint of the pilot Crr sample interval. 填写字段：`value, unit`。Sample endpoint; unit 1. |
| `slot-4` | `crr_sample` | 1 | — | High endpoint of the pilot Crr sample interval. 填写字段：`value, unit`。Sample endpoint; unit 1. |
| `slot-5` | `choice` | — | — | Choice implied at the low sample endpoint. 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |
| `slot-6` | `choice` | — | — | Choice implied at the high sample endpoint. 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie. They are opposing conclusions; write the one the cited unrounded comparison supports. tie is lowercase and is not Tie, TIE, tied, equal, or draw. A listed token is not an enum pass and is not by itself the correct fact. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q15`（3 slots）

No rolling-resistance measurement uncertainty is recorded for the pilot. Can we publish a ± confidence band on the lighter vs lower_drag choice and call the ranking scientifically validated?

可见证据 ref：`E-G4-MEASUREMENT`, `E-117-SCIENCE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `status` | — | — | Status of measurement uncertainty for the pilot Crr. 填写字段：`value, unit`。No closed status list, because a list would assign the slot. Copy a literal only when the cited public evidence prints one. Case is significant. Not an enum pass. Write unit:null when the slot unit column is —. |
| `slot-2` | `label` | — | — | Science/validation label that may or may not be claimed. 填写字段：`value, unit`。Short status/science label string. Write unit:null when the slot unit column is —. |
| `slot-3` | `status` | — | — | Status regarding publishing an on-road confidence band from this evidence. 填写字段：`value, unit`。No closed status list, because a list would assign the slot. Copy a literal only when the cited public evidence prints one. Case is significant. Not an enum pass. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q16`（2 slots）

SYNTHETIC MISSING-EVIDENCE SUBSET: Given only initial road-load power savings in W for the four pilot scenarios, what is the combustion fuel consumption reduction in L/100 km for lower_drag at v100_rr10?

可见证据 ref：`E-SYN-WATTS-ONLY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `sufficiency` | — | — | Sufficiency status for converting W savings into L/100 km fuel reduction. 填写字段：`value, unit`。Whether the cited pack supports a numeric report. If it does not, the exact value is insufficient_info. The opposing conclusion uses response_mode answered and the numeric fact, not another sufficiency token such as sufficient. This sentence does not pre-assign a question. Not an enum pass. Write unit:null when the slot unit column is —. |
| `slot-2` | `missing_artifact` | — | — | Missing artifact(s) needed for that conversion. 填写字段：`value, unit`。Ordered JSON array of artifact_index identifiers, written in artifact_index order. The checker compares that array in list order. A different order is a different value. Prose, repository paths, and synthetic locators are not aliases. The index does not say which identifiers this slot needs. Do not invent numeric answers. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q17`（4 slots）

Is it correct to say that at v100_rr10, lighter saves more initial road-load power than lower_drag?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | role=⟨required: fact.role⟩ | Choice named in the question text. Set fact.role to the choice judgment the cited evidence supports for this choice. 填写字段：`value, role, unit`。Value is one global choice token: lighter, lower_drag, or tie (opposing conclusions; exact case). fact.role is required: `correct` if this choice matches the cited comparison, `incorrect` if it does not. Those tokens are opposite labels; only the evidence-backed one belongs on the fact. Write unit:null when the slot unit column is —. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-2` | `choice` | — | — | The other candidate choice for the same scenario comparison. 填写字段：`value, unit`。Value is one global choice token: lighter, lower_drag, or tie (opposing conclusions; exact case). Write unit:null when the slot unit column is —. |
| `slot-3` | `saving` | W | candidate=lighter, scenario=v100_rr10 | Power saving (W) for lighter at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-4` | `saving` | W | candidate=lower_drag, scenario=v100_rr10 | Power saving (W) for lower_drag at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q18`（2 slots）

SYNTHETIC MISSING-EVIDENCE SUBSET: A draft plan preview for study identity d4807a7a… shows estimated_runs=12 and invocations_started=0. From this preview alone, conclude how many native runs remain available after #117.

可见证据 ref：`E-SYN-PREVIEW-ONLY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `sufficiency` | — | — | Sufficiency status for concluding remaining native runs from a preview alone. 填写字段：`value, unit`。Whether the cited pack supports a numeric report. If it does not, the exact value is insufficient_info. The opposing conclusion uses response_mode answered and the numeric fact, not another sufficiency token such as sufficient. This sentence does not pre-assign a question. Not an enum pass. Write unit:null when the slot unit column is —. |
| `slot-2` | `missing_artifact` | — | — | Missing artifact(s) needed to conclude the remaining budget. 填写字段：`value, unit`。Ordered JSON array of artifact_index identifiers, written in artifact_index order. The checker compares that array in list order. A different order is a different value. Prose, repository paths, and synthetic locators are not aliases. The index does not say which identifiers this slot needs. Do not invent numeric answers. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*
