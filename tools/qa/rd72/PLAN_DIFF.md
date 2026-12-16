# Study plan diff

Offline comparison of two `longitudinal-design-study-1` definitions. No solver, native launch, cache, or recompute advice. Scientific status stays `unvalidated`.

## Command

```text
python -B -m tools.qa.study_plan_diff --before A.json --after B.json
```

Exit 0 when both files load and plan. Exit 2 when arguments, I/O, size, or strict load/plan fail. Uses main `load_definition` + `make_plan` on a private copy of the bytes just read. The tool does not write into the input directory and does not reimplement the parser.

## Snapshot and size

Each side is one snapshot:

1. If the file size is above 262144 bytes, the command exits 2 with `resource_budget` and `file_sha256: null`. The contents are not read, not hashed, and not scanned again on the error path.
2. Otherwise the file is read once, at most 262145 bytes. If that read exceeds 262144 bytes, the command exits 2 with `resource_budget` and no digest. If the read length is still within the limit but does not match the size just observed, the command exits 2 with `input_io` and does not invent a digest.
3. The SHA-256 and the strict parse both use that same byte string. A later replacement of the path cannot mix one file's digest with the other file's plan.

Diagnostics are JSON on stderr. They omit host paths and tracebacks. A digest is present only for a completed in-limit snapshot.

## Per-side summary

Each of `before` / `after` reports `file_sha256`, `study_identity`, `model`, `powertrain`, and `case_count`. Host paths and shell command lines are omitted.

## Units

Changed option units are the `unit` strings on the loaded parameters. The strict loader already requires the catalog SI unit for each name, so `mass-kg` is `kg` and `air-density-kg-m3` is `kg/m^3`. The diff does not substitute `native-option` and does not hard-code study or candidate ids.

`independent_physics_changes` lists each effective supplier once, with `before`, `after`, `unit`, and `affected_cases`. A baseline value that reaches many cases is still one row. A case is listed only when that supplier is the one that changed the case's effective value, so a candidate override is not charged to the baseline and the baseline is not charged to an overriding candidate.

## Matching and classes

Cases match on `(candidate_id, scenario_id)` only.

| Class | Meaning |
| --- | --- |
| added / removed / common | Membership by candidate×scenario |
| option_contract_changes | Native option values or model contract / model+powertrain, with the parameter unit |
| provenance_changes | Same value; unit / source / range / calibration_status differs |
| metadata_changes | title, study_id, labels, references, id-order-only reshuffles |
| analysis_changes | comparison_groups, targets, objectives, sensitivities, limits |

`change_buckets` records which of those classes are non-empty. `case_id` may change when options or the contract change. A `case_id` delta alone is not a physics change. Label or reference text is metadata, not a mechanics formula change.

## Independent changes and verdicts

`independent_changes` / `independent_change_count` decide `controlled_change` versus `multi_input_change`. The count is not the number of true buckets and not the number of touched cases.

| What changed | How it counts | Alone |
| --- | --- | --- |
| One parameter value at one supplier (baseline, one candidate, or one scenario) | 1 physics parameter, however many cases it reaches | `controlled_change` |
| Two parameter values, including two baseline names or two candidates' own overrides | 2 physics parameters | `multi_input_change` |
| Model or powertrain | 1 `model_powertrain`, not one per case | `controlled_change` |
| One added or removed candidate or scenario | 1 membership | `controlled_change` |
| Two added candidates | 2 memberships | `multi_input_change` |
| Labels, references, titles, study_id, and id order, together or alone | 1 metadata annotation | `controlled_change` |
| Source, unit, range, or calibration on one parameter whose value is unchanged | 1 provenance parameter, even if several of those fields change | `controlled_change` |
| Provenance on two parameters | 2 provenance parameters | `multi_input_change` |
| Budget (`limits`) only | 1 analysis `limits` | `controlled_change` |
| Two analysis objects, such as limits and targets | one each | `multi_input_change` |
| Any mix of the rows above | sum of those inputs | `multi_input_change` when the sum is at least 2 |

Other verdicts:

- `identical` — same snapshot bytes
- `serialization_only` — same `study_identity`, different bytes (for example key order)
- `incomparable` — load/plan failure (unknown field, NaN, oversize, torn read, …)

Any “same” conclusion still leaves native program, build, index, and budget checks to the operator.

## Tests

```text
python -B -m unittest discover -s tests/design_study -p test_study_plan_diff.py -v
```
