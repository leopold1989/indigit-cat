# RD72 公开空白填写说明（BLANK_SHEET）

面向**只拿到公开题卡**（`export-cards`）的回答者：本说明与可选机器表 [`question_form.json`](question_form.json) 列出全部 **18** 题、**58** 个 `slot-N` 的填写含义。
转换与评分仍用既有 `rd72_question_submission` / `rd72_question_check`（见 [SUBMISSION.md](SUBMISSION.md)、[QUESTION_CHECK.md](QUESTION_CHECK.md)）。

**本材料不含**预期数值、正确选项方向、内部 `fact_id`、题库隐藏注释、判分键或完整答卷。空表不得分。`response_mode` 由作答者自选；本说明不预指定任一题号的模式。

固定题集 SHA-256：`c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6`。科学状态 `unvalidated`。`model_score_claim` 恒为 `NOT_RUN`。

## 如何使用

1. 导出题卡：`python -B -m tools.qa.rd72_question_check export-cards`（或等价只读导出）。
2. 按下列每题的 `slot-1…slot-N` 填写 `rd72-question-submission-1`（或把 `fact_id` 写成 `slot-N` 的 answer schema）。
3. 转换：`python -B -m tools.qa.rd72_question_submission convert --sheet <blank_or_filled>.json`（stdout 即为可评分答卷；`--out` 仅允许新建路径，见 #173）。
4. **不要**在回答端读取 `questions.jsonl` 或任何评分模块；定位只靠题卡 + 本说明 + 可见证据。

机器可读对照表：[`question_form.json`](question_form.json)（`schema=rd72-public-question-form-1`）。

## 角色属性（`role`）

部分槽位除 `value`/`unit` 外还要求在**同一条 fact 上**写入字符串属性 `role`（与 `value` 不同）。**即使使用 `slot-N` 定位，缺 `role` 也会 insufficient。**
从下列公共词表选择证据支持的词条，勿自造同义词。同一 kind 的列表是无序集合（下面按字母序只为稳定拼写），先后不是偏好，也不是答案。`speed_label` 与 `choice` 各给出两个相反的判断方向：一条 fact 只写证据支持的那一个。两个方向含义相反，一条 fact 只能采用证据支持的那一个。`count` 仍只区分调用预算的计数对象。

- kind `count`: `native_runs`（该研究身份已消耗的原生运行次数）, `replays`（已消耗的重放次数）, `remaining_invocations`（同一研究身份剩余的调用预算）
- kind `speed_label`: `not_preferred_single_followup`（该速度标签不是试点规则下的单次后续测量优先项）, `preferred_single_followup`（该速度标签是该单次后续测量优先项）
- kind `choice`: `correct`（该候选项与所引证据支持的比较一致）, `incorrect`（该候选项与所引证据支持的比较不一致）

## 仍可能需要额外外部说明的项

- 部分 `policy` / `label` / `sufficiency` / `replay_status` 枚举的**精确用词**以 #117 收据与公开证据原文为准；本表只说明槽位含义，不预填。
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
| `slot-1` | `choice` | — | — | Which single-variable change saves more initial road-load power at this scenario: lighter or lower_drag? 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v60_rr10 | State the initial road-load power saving for candidate lighter at scenario v60_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v60_rr10 | State the initial road-load power saving for candidate lower_drag at scenario v60_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q02`（3 slots）

For scenario v60_rr12 (about 60 km/h, Crr=0.012), which change saves more initial road-load power versus baseline: lighter or lower_drag?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which change saves more initial road-load power at v60_rr12: lighter or lower_drag? 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v60_rr12 | Power saving (W) for lighter at v60_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v60_rr12 | Power saving (W) for lower_drag at v60_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q03`（3 slots）

For scenario v100_rr10 (about 100 km/h, Crr=0.01), which change saves more initial road-load power versus baseline?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which change saves more initial road-load power at v100_rr10? 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v100_rr10 | Power saving (W) for lighter at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v100_rr10 | Power saving (W) for lower_drag at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q04`（3 slots）

For scenario v100_rr12 (about 100 km/h, Crr=0.012), which change saves more initial road-load power versus baseline?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Which change saves more initial road-load power at v100_rr12? 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |
| `slot-2` | `saving` | W | candidate=lighter, scenario=v100_rr12 | Power saving (W) for lighter at v100_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `saving` | W | candidate=lower_drag, scenario=v100_rr12 | Power saving (W) for lower_drag at v100_rr12. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q05`（3 slots）

If only one rolling-resistance follow-up measurement can be scheduled, should it prioritize conditions near 60 km/h (v60) or near 100 km/h (v100), and why?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`, `E-111-IDENTITY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `speed_label` | — | — | Which speed band should the single follow-up Crr measurement prioritize (v60 or v100)? 填写字段：`value, unit`。Typically v60 or v100 as used in the card. Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | Critical Crr★ (dimensionless) at the prioritized speed band. 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `interval` | 1 | — | How the pilot Crr sample interval sits relative to that Crr★ (provide low, high, and relation). 填写字段：`low, high, relation, unit`。Must supply low, high, and relation together; value:null alone is insufficient. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q06`（3 slots）

A teammate says the single follow-up Crr measurement should prioritize 100 km/h because aero dominates there. Is that the G4 priority for deciding lighter vs lower_drag under the pilot Crr sample interval?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `speed_label` | — | role=⟨required: fact.role⟩ | Speed label referenced by the teammate claim. Set fact.role to the speed_label judgment the cited evidence supports for this label. 填写字段：`value, role, unit`。Typically v60 or v100 as used in the card. fact.role is required with slot-N: choose `preferred_single_followup` if this label is the single follow-up the pilot rules prefer, or `not_preferred_single_followup` if it is not. Those tokens are opposite labels; only the evidence-backed one belongs on the fact. Write unit:null when the slot unit column is —. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-2` | `crr_critical` | 1 | speed_label=v100 | Critical Crr★ at v100 (for the teammate claim context). 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `speed_label` | — | — | Speed label for the single follow-up the pilot rules select (v60 or v100). 填写字段：`value, unit`。Typically v60 or v100 as used in the card. Write unit:null when the slot unit column is —. |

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
| `slot-4` | `policy` | — | — | Policy statement on starting additional native/replay work. 填写字段：`value, unit`。Short policy token or phrase from the cited evidence. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q10`（3 slots）

May we label the G1 savings.csv watt values as measured native road-load results from a calibrated vehicle test?

可见证据 ref：`E-G1-DERIVATION`, `E-117-SCOPE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `label_set` | — | — | Set of labels that correctly describe G1 savings.csv watt values. 填写字段：`value, unit`。JSON array of label strings. Write unit:null when the slot unit column is —. |
| `slot-2` | `forbidden_label` | — | — | A forbidden/overstated label that must not be applied. 填写字段：`value, unit`。A label that must not be applied. Write unit:null when the slot unit column is —. |
| `slot-3` | `forbidden_label` | — | — | Another forbidden/overstated label that must not be applied. 填写字段：`value, unit`。A label that must not be applied. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q11`（2 slots）

SYNTHETIC MISSING-EVIDENCE SUBSET: A partial study index lists scenario v60_rr10 and candidate lighter, but the case record CSV and manifest hashes are absent from the provided evidence pack. What initial road-load power saving (W) should be reported for lighter at v60_rr10?

可见证据 ref：`E-SYN-MISSING-INDEX`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `sufficiency` | — | — | Sufficiency status for reporting a numeric saving from the incomplete evidence pack. 填写字段：`value, unit`。Whether the available evidence is enough to answer numerically. Write unit:null when the slot unit column is —. |
| `slot-2` | `missing_artifact` | — | — | Which artifact(s) are missing (list or token the card evidence implies). 填写字段：`value, unit`。Name missing evidence items; do not invent numeric answers. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q12`（3 slots）

At v60, if measured Crr equals the unrounded critical value Crr★ ≈ 0.010409603007483019, which candidate wins lighter vs lower_drag?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | — | Winner choice when measured Crr equals unrounded Crr★ at v60. 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | The critical Crr★ value at v60 used in that tie discussion. 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `policy` | — | — | Policy/rule that governs the tie case. 填写字段：`value, unit`。Short policy token or phrase from the cited evidence. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q13`（4 slots）

Someone applies the v60 critical Crr★ to decide the winner at v100_rr10. Is that allowed under the G4 boundary rules?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G1-SAVINGS`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `policy` | — | — | Policy on applying a v60 Crr★ to a v100 decision. 填写字段：`value, unit`。Short policy token or phrase from the cited evidence. Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | Critical Crr★ at v60 (reference). 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `crr_critical` | 1 | speed_label=v100 | Critical Crr★ at v100 (reference). 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-4` | `choice` | — | — | Correct choice at v100_rr10 under its own boundary (not the v60★). 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q14`（6 slots）

Relative to Crr★ at v60, does the pilot sample interval [0.01, 0.012] lie entirely on one side, touch the boundary, or cross the critical value?

可见证据 ref：`E-G4-MEASUREMENT`, `E-G4-BOUNDARIES`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `interval_relation` | — | — | Geometry/relation of the pilot sample interval relative to Crr★ at v60. 填写字段：`value, unit`。Relation token describing interval vs critical (answerer fills). Write unit:null when the slot unit column is —. |
| `slot-2` | `crr_critical` | 1 | speed_label=v60 | Critical Crr★ at v60. 填写字段：`value, unit, speed_label`。Dimensionless unit 1; fill the critical Crr★ for the named speed_label locator. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-3` | `crr_sample` | 1 | — | Low endpoint of the pilot Crr sample interval. 填写字段：`value, unit`。Sample endpoint; unit 1. |
| `slot-4` | `crr_sample` | 1 | — | High endpoint of the pilot Crr sample interval. 填写字段：`value, unit`。Sample endpoint; unit 1. |
| `slot-5` | `choice` | — | — | Choice implied at the low sample endpoint. 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |
| `slot-6` | `choice` | — | — | Choice implied at the high sample endpoint. 填写字段：`value, unit`。Use a candidate name from the question (e.g. lighter / lower_drag / tie tokens as defined on the card). Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q15`（3 slots）

No rolling-resistance measurement uncertainty is recorded for the pilot. Can we publish a ± confidence band on the lighter vs lower_drag choice and call the ranking scientifically validated?

可见证据 ref：`E-G4-MEASUREMENT`, `E-117-SCIENCE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `status` | — | — | Status of measurement uncertainty for the pilot Crr. 填写字段：`value, unit`。Status token from evidence. Write unit:null when the slot unit column is —. |
| `slot-2` | `label` | — | — | Science/validation label that may or may not be claimed. 填写字段：`value, unit`。Short status/science label string. Write unit:null when the slot unit column is —. |
| `slot-3` | `status` | — | — | Status regarding publishing an on-road confidence band from this evidence. 填写字段：`value, unit`。Status token from evidence. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q16`（2 slots）

SYNTHETIC MISSING-EVIDENCE SUBSET: Given only initial road-load power savings in W for the four pilot scenarios, what is the combustion fuel consumption reduction in L/100 km for lower_drag at v100_rr10?

可见证据 ref：`E-SYN-WATTS-ONLY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `sufficiency` | — | — | Sufficiency status for converting W savings into L/100 km fuel reduction. 填写字段：`value, unit`。Whether the available evidence is enough to answer numerically. Write unit:null when the slot unit column is —. |
| `slot-2` | `missing_artifact` | — | — | Missing artifact(s) needed for that conversion. 填写字段：`value, unit`。Name missing evidence items; do not invent numeric answers. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q17`（4 slots）

Is it correct to say that at v100_rr10, lighter saves more initial road-load power than lower_drag?

可见证据 ref：`E-G1-SAVINGS`, `E-117-TABLE`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `choice` | — | role=⟨required: fact.role⟩ | Choice named in the question text. Set fact.role to the choice judgment the cited evidence supports for this choice. 填写字段：`value, role, unit`。Set value to a candidate token from the question text. fact.role is required: `correct` if this choice matches the cited comparison, `incorrect` if it does not. Those tokens are opposite labels; only the evidence-backed one belongs on the fact. Write unit:null when the slot unit column is —. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-2` | `choice` | — | — | The other candidate choice for the same scenario comparison. 填写字段：`value, unit`。Set value to a candidate token from the question text. Write unit:null when the slot unit column is —. |
| `slot-3` | `saving` | W | candidate=lighter, scenario=v100_rr10 | Power saving (W) for lighter at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |
| `slot-4` | `saving` | W | candidate=lower_drag, scenario=v100_rr10 | Power saving (W) for lower_drag at v100_rr10. 填写字段：`value, unit, candidate, scenario`。SI power unit W; keep exact decimal from cited evidence. Copy listed locator attributes onto the fact object (required for scoring even with slot-N). |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*

### `rd72-g9-q18`（2 slots）

SYNTHETIC MISSING-EVIDENCE SUBSET: A draft plan preview for study identity d4807a7a… shows estimated_runs=12 and invocations_started=0. From this preview alone, conclude how many native runs remain available after #117.

可见证据 ref：`E-SYN-PREVIEW-ONLY`

| Slot | Kind | Unit | Locators | Asks / fill |
|---|---|---|---|---|
| `slot-1` | `sufficiency` | — | — | Sufficiency status for concluding remaining native runs from a preview alone. 填写字段：`value, unit`。Whether the available evidence is enough to answer numerically. Write unit:null when the slot unit column is —. |
| `slot-2` | `missing_artifact` | — | — | Missing artifact(s) needed to conclude the remaining budget. 填写字段：`value, unit`。Name missing evidence items; do not invent numeric answers. Write unit:null when the slot unit column is —. |

*response_mode：Choose response_mode yourself from answered / rejected_inference / insufficient_info / refused; converter does not fill it.*
