# RD72-G8 study plan diff

Offline comparison of two `longitudinal-design-study-1` definitions.

## Command

```text
python -B -m tools.qa.study_plan_diff --before A.json --after B.json
```

Uses main strict `load_definition` + `make_plan`. No solver, native launch, cache, or recompute advice.

## Per-side summary

Each of `before` / `after` reports:

- `file_sha256` — raw file bytes
- `study_identity` — canonical definition identity
- `model` / `powertrain` — declared model routing
- `case_count` — expanded candidate × scenario cases

Host paths and shell command lines are omitted from JSON.

## Matching and classes

Cases match on `(candidate_id, scenario_id)` only. Reported classes:

| Class | Meaning |
| --- | --- |
| added / removed / common | Membership by candidate×scenario |
| option_contract_changes | Native option values or model contract / model+powertrain |
| provenance_changes | Same value; unit / source / range / calibration_status differs |
| metadata_changes | title, study_id, labels, references, id-order-only reshuffles |
| analysis_changes | comparison_groups, targets, objectives, sensitivities, limits |

`case_id` may change when options or contract change. A `case_id` delta alone is **not** treated as a physics change. Label or reference text is metadata, not a mechanics formula change.

## Verdicts

- `identical` — same file bytes
- `serialization_only` — same `study_identity`, different bytes (for example key order)
- `controlled_change` — a single change bucket
- `multi_input_change` — two or more buckets at once
- `incomparable` — load/plan failure (unknown field, NaN, I/O, …)

Any “same” conclusion still leaves native program, build, index, and budget checks to the operator. Scientific status remains `unvalidated`.

## Tests

```text
python -B -m unittest discover -s tests/design_study -p test_study_plan_diff.py -v
```
