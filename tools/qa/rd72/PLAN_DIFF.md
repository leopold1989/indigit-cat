# RD72-G8 study plan diff

Offline comparison of two `longitudinal-design-study-1` definitions.

## Command

```text
python -B -m tools.qa.study_plan_diff --before A.json --after B.json
```

Uses main strict `load_definition` + `make_plan`. No solver, native launch, cache, or recompute advice.

## Per-side summary

Each of `before` / `after` reports:

- `file_sha256` — SHA-256 of the **same** bounded ≤256 KiB byte snapshot used for parse
- `study_identity` — canonical definition identity
- `model` / `powertrain` — declared model routing
- `case_count` — expanded candidate × scenario cases

Inputs are read once under a 262144-byte cap. That same byte snapshot is parsed
through strict `load_definition` in memory. The tool does not write a temporary
definition or open the source path again, so a later edit of the file cannot
change the digest or the plan. Oversize inputs fail with `resource_budget` and
do not invent digests. Host paths are omitted from JSON. Cleanup does not
swallow `OSError`.

`independent_physics_changes` lists each **effective** physics edit (value change,
override add, or override delete) that alters at least one planned case option.
The effective owner is the scenario override, else the candidate override, else
baseline — the same merge `make_plan` uses. One parameter propagated across many
cases counts once. The same name on another candidate or scenario is a separate
entry and only lists the cases that owner actually supplies. Units come from the
definition; a missing unit is `null` (a declared dimensionless `1` is kept; it is
not invented when the unit is absent). `independent_physics_change_count >= 2`
forces top-level `verdict=multi_input_change` even when every edit sits in the
physics bucket. Two or more buckets still yield `multi_input_change`. Definition
edits that never change a common case option are listed under
`shadowed_definition_changes` with `reason` (`overridden`,
`override_added_no_effective_change`, or `override_removed_no_effective_change`)
and do **not** inflate the independent count.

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
- `controlled_change` — one effective change class (one bucket and fewer than two effective physics edits)
- `multi_input_change` — two or more buckets, or two or more effective physics edits inside one bucket
- `incomparable` — load/plan failure (unknown field, NaN, I/O, …)

Any “same” conclusion still leaves native program, build, index, and budget checks to the operator. Scientific status remains `unvalidated`.

## C10 diagnostic privacy

Rejected enum values are reported as `unsupported value` at the original field
(for example `$.model`), without echoing the rejected string. Input paths remain
file names; path-like unknown fields use `$input`. SI-unit and missing-parameter
reasons remain intact, including `kg/m^3`. Invalid CLI arguments produce a JSON
`invalid_input` diagnostic at `$arguments` on stderr, without unknown argument
values; required option names and `--help` remain available.

## Tests

```text
python -B -m unittest discover -s tests/design_study -p test_study_plan_diff.py -v
```
