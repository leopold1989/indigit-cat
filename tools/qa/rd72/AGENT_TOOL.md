# Agent tool contract — `road-load --format brief`

Read-only call for one existing study directory. Emits one JSON object on
stdout with schema id `longitudinal-road-load-brief-1` (`brief.schema.json`).

Measured with Python 3.12.3. `docs/ENVIRONMENT.md` cites Python 3.12.6 for
the Windows reference environment; this measurement does not use 3.12.6.
The producer is `tools.design_study` at
`35e6a8530534ecdb0b90705a1e19c706d95425a4`. This contract does not change
that producer.

Stdlib only. No network, no Qt, no native solver, and no replay launch.
The brief reuses in-process `road_load_summary` and `validate_replay_archive`.
`scientific_validation` stays `unvalidated`.

## Call sample

```text
python -B -m tools.design_study road-load --study <existing-verified-study-dir> --format brief
```

Run from the repository root. `<existing-verified-study-dir>` is a finished
study directory. Synthetic `create_study` fixtures are sufficient.

## Exit code × streams

| Situation | stdout | stderr | exit | Upper layer |
|---|---|---|---:|---|
| Every comparison `preferred` is other than `unknown`, and `record_integrity_complete` is true | one compact JSON brief | empty | **0** | Normal read. Still not a scientific pass and not a full replay. |
| Complete read, not comparable. At least one `preferred` is `unknown`, or record integrity is incomplete. | one compact JSON brief | empty | **1** | Use the fields. Do not invent a winner. Read `unavailable_savings` and `case_evidence`. |
| `OSError` while writing stdout. Code `output_io`, path `$stdout`. | empty | one error JSON object | **1** | The brief was not delivered. Do not parse stdout. This is not the row above. |
| Frozen stdout bound exceeded before `print`. Code `resource_budget`, path `$stdout`. | empty | one error JSON object | **2** | Stop. Do not widen `MAX_METADATA_BYTES`. This is not an OS write error. |
| Parameter, read, integrity, or identity `StudyError`, including bad argv | empty | one error JSON object | **2** | Stop. Do not parse stdout as a brief. |

Exit **1** is two different outcomes. Separate them by the streams:

- stderr empty and stdout is the brief: the study was read and the comparisons are not eligible. Examples are below.
- stderr is `{"error":{"code":"output_io","path":"$stdout","reason":...}}` and stdout is empty: the write failed. There is no brief.

Exit **2** with `resource_budget` and path `$stdout` is the pre-write size check inside `_print_bounded`. It fires before any brief byte is printed. Do not treat it as `output_io`, and do not widen the frozen bound to make the check pass.

A flush that fails after `main` has already returned (block-buffered stdout, a closed pipe, or a full device) is outside this table. The numeric process status of that flush is platform-dependent and is not a contract exit. The write failure this CLI catches is exit 1, `output_io`, path `$stdout`.

Evidence for separating write failure from the output bound: issue #139, first `g13-matrix/results.json`, SHA-256 `4d628ddae8f9cdfcf809dfaae41c2313bb012ea3375ed122254d495ee22ec18f`.

## Measured exit 1 briefs

Case `status` is the `MetricState` value: `available`, `partial`, `unknown`, or `inapplicable`. The brief does not use `unavailable` as a metric state.

| Evidence | Integrity | What the brief shows |
|---|---|---|
| Case CSV removed | false | That case is `record_status` `missing` and `status` `unknown`. `preferred` is `unknown`. `row_index` is null. |
| First execution case marked not completed, CSV and manifest left consistent | false | That case is `record_status` `partial` and `status` `partial`. Hashes remain. `row_index` is null. Execution `status` is `failed`. Other cases can stay `available`. |
| Baseline `road-grade` 0.05 | true | All 12 cases are `record_status` `complete` and `status` `inapplicable`. Hashes remain. `row_index` is null. `preferred` is `unknown`. |
| Planned `lighter` candidate omitted | true | `case_ids.lighter` is null. `unavailable_savings.lighter.status` is `unknown`. Eight cases remain. |

Exit 0 still happens when replay receipts are absent, partial, mismatched, or split, as long as the road-load comparisons themselves are complete. Replay state is inside the brief, not in the exit code.

Absolute host paths in diagnostics are rewritten to a study-relative path or `$study`.

## Static index and receipts

`index_numerical_reproduction` is `not_checked`. `scientific_validation` is `unvalidated`. The schema rejects any other value, including a forged `reproduced` or `validated`.

`replay.status` is `not_checked` when `receipts` is empty and `receipt_verified` when `receipts` is non-empty. An empty list paired with `receipt_verified` is rejected. A non-empty list is not a finished judgment: the reader still checks each receipt's `state`, `sequences`, path, and bytes. `state` may be `reproduced`, `mismatch`, or `unknown`. Partial stops and split batches are not full index reproduction, and they do not change the static index. `receipt_verified` is not scientific validation.

`definition.json` does not store `study_identity`. The brief copies the identity already on the plan and execution records.

## Schema versus the trusted reader

`brief.schema.json` checks structure, types, required keys, constants, enums, and the empty-receipt coupling above. The schema version is `longitudinal-road-load-brief-1`. Any other version stops inference.

The reader still verifies cross-field identity (study, index, and receipts), that every non-null `case_ids` value exists in `case_evidence`, and each receipt on its own. The stdlib tests assert these rules directly. They do not ship or run a general JSON Schema engine, and they do not import `jsonschema`.

## Reference chain

1. `case_ids.{baseline,lighter,lower_drag}` → `case_evidence[case_id]` → `row_index` plus the CSV and manifest SHA when the metric is `available` → files under `scope.case_*_path`.
2. A scenario row names the baseline and two variants. Savings are in **W** (`units.savings_W`).
3. `replay.receipts[]` carries `path`, `sha256`, `state`, and `sequences`. The budget is `invocations_consumed`, `invocations_remaining`, the lock, and unreceipted sequences.
