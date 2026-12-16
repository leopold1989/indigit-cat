# Agent tool contract — `road-load --format brief`

Read-only call for a verified study directory. Emits one JSON object on stdout
with schema id `longitudinal-road-load-brief-1` (see `brief.schema.json`).

## Call sample

```text
python -B -m tools.design_study road-load --study <existing-verified-study-dir> --format brief
```

Stdlib only. No network, no Qt, no native solver launch from this path. The
brief reuses in-process `road_load_summary` plus `validate_replay_archive`.

## Exit code × streams (actual CLI)

| Situation | stdout | stderr | exit | Upper-layer action |
|---|---|---|---:|---|
| All comparisons preferred ≠ `unknown` and `record_integrity_complete` | compact JSON brief | empty | **0** | Treat as normal; still check `scientific_validation` / replay fields before acting |
| Readable brief but incomplete evidence (missing/undeclared savings → `preferred=unknown`, or integrity incomplete) | compact JSON brief | empty | **1** | Use fields; do **not** invent a winner; surface `unavailable_savings` / findings |
| Parameter / read / integrity / identity / budget error (`StudyError`) | **empty** | one JSON `{"error":{code,path,reason}}` | **2** | Stop; do not parse stdout as brief; fix path or evidence |
| Write / oversized stdout (`BUDGET` on `$stdout`) | empty | error JSON | **2** | Stop; reduce payload or raise bound — not a silent truncate |
| Bad argv (unknown format, missing `--study`) | empty / help | argparse / error | **2** | Fix invocation |

Notes from observed behavior (`tools/design_study/cli.py`, `road_load_brief.py`):

- Exit **1** is still a successful *read*; it signals incomplete comparability, not a crash.
- Exit **2** never prints a brief on stdout.
- Absolute host paths are rewritten to study-relative or `$study` in diagnostics.
- `index_numerical_reproduction` can stay `not_checked` while `replay.status` is
  `receipt_verified` for one or more receipts — these are independent evidence layers.
- `receipt_verified` does **not** mean full numerical reproduction of every case.
- Scientific status stays whatever the study archived (`unvalidated` for RD72 pilots).

## Reference chain (for readers)

1. Comparison `case_ids.{baseline,lighter,lower_drag}` → `case_evidence[case_id]` →
   `row_index` + CSV/manifest SHA → files under `scope.case_*_path`.
2. Scenario row → baseline + two variants; savings in **W** under `units.savings_W`.
3. `replay.receipts[]` → `path` / `sha256` / `state` / `sequences` → budget via
   `invocations_consumed` / `invocations_remaining` / lock / unreceipted sequences.

## Schema vs trusted reader

`brief.schema.json` checks structure, types, enums, and required keys. A trusted
reader must still verify cross-field identity (study vs index vs receipts), that
every `case_ids` value exists in `case_evidence`, that unknown schema versions
stop inference, and that contradictory units/versions are rejected. No third-party
JSON Schema engine is required or shipped here.
