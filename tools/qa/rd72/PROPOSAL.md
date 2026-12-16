# RD72-G48 offline design proposal

Draft one absolute mass or drag target from the frozen pilot. The command reads that file once, edits one candidate override in memory, and checks the draft with `load_definition` and `make_plan`. It does not write files, start solvers, or run validate, plan, preview, or `study_plan_diff`.

Labels stay `assumed` / `unvalidated`. `scientific_validation` stays `unvalidated`.

## Command

```text
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1540
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --drag-area-m2 0.61
```

Pass exactly one absolute target. `--mass-kg` edits candidate `lighter` / `mass-kg`. `--drag-area-m2` edits candidate `lower_drag` / `drag-area-m2`. The new value must be strictly below that parameter's baseline and inside the original declared range.

Exit 0 prints one ASCII JSON object on stdout. Exit 2 prints one ASCII JSON object on stderr and does not echo host paths or the rejected token.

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
| `affected_case_count` | planned cases whose effective option changed (4) |
| `unchanged_case_count` | other planned cases (8) |
| `case_count` | `len(plan.cases)` (12) |
| `case_id_changes` | same 4 cases; a case id does not change unless its option does |
| `estimated_runs` / `estimated_replays` | `len(plan.cases)` |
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

Both flags, neither flag, unit strings, exponents, non-finite tokens, values outside the declared range, values not strictly below baseline, a target equal to the current override, a delta that float formatting collapses back onto the current override or the baseline, a file that is not the frozen pilot, and a measured source or calibration on the edited override.
