# RD72 one-pair road-load trace

Offline QA helper for GitHub #128 (RD72-G7). Given an existing verified design-study directory, a scenario ID, and a candidate ID, print one stable JSON document that points at the baseline and candidate native records behind a single power comparison.

## Command

From the repository root:

```text
python -B -m tools.qa.road_load_trace --study <existing-study-dir> --scenario-id v60_rr12 --candidate-id lighter
```

Supported `--candidate-id` values are the road-load comparison variants already declared on main: `lighter` and `lower_drag`. Scenario IDs must already exist in the study; the example `v60_rr12` is a pilot label, not a hard-coded fixture.

## Constraints

- Reads only through `tools.design_study.road_load.road_load_summary`.
- No re-integration, replay, network access, or subprocess launch.
- Available / tampered / missing / unknown statuses come from the inspected summary first. Condition re-reads are identity-bound to that summary and never splice another definition's grade reason onto available watts.
- Case CSV/manifest locations are derived from verified `case_id` values as `cases/<case_id>/result.csv` and `cases/<case_id>/result.csv.manifest.json`. User-supplied scenario/candidate text is never joined into filesystem paths; path-like or oversized IDs are replaced with constrained `<kind:len=N>` tokens.
- Output contains study identity, index SHA-256, both case IDs, relative artifact IDs with SHA-256 digests, row index, speed with unit, signed forces, powers, and baseline-minus-candidate delta. Sign, domain, and varied-parameter text reuse the road-load rules; the tool does not invent fuel-economy or global-optimum claims.
- Absolute host paths, environment dumps, and unrelated scenarios are omitted.

## Status fields

| Field | Meaning |
| --- | --- |
| `command_status` | `ok` when `road_load_summary` returned; `failed` for usage/IO/`StudyError`. |
| `data_status` | Evidence qualification for the requested pair only. |

`data_status` values:

| Value | When |
| --- | --- |
| `available` | Declared same-scenario baseline/candidate pair with usable powers and `saving_W`. Includes a true zero saving. |
| `unknown_id` | Unsupported candidate ID or scenario absent from verified cases. |
| `undeclared_comparison` | Scenario/candidate not covered by a baseline comparison group. |
| `missing_record` | Archived case record missing. |
| `non_zero_grade` | Initial road-load domain rejects non-flat / graded cases. |
| `tampered` | Invalid record bytes/hash or summary identity failure. |
| `incomplete_evidence` | Partial execution/record integrity. |
| `inapplicable` / `unavailable` | Other non-comparable reasons already reported by `road_load_summary`. |

Exit code `0` means the command produced JSON with `command_status=ok` (data may still be unqualified). Exit code `2` means the command failed (bad arguments, missing study directory, or summary `StudyError`). Exit code is not a science pass/fail.

## Tests

```text
python -B -m unittest discover -s tests/design_study -p test_road_load_trace.py -v
```

Synthetic fixtures only. Do not copy test studies into archived pilot results.

## G17 reason codes

`non_zero_grade` is used only when the archived definition proves `road-grade != 0` for the requested scenario pair. Flat-road cases with non-zero wind, throttle, brake, or non-positive speed report `inapplicable` with a specific reason — never by parsing shared diagnostic prose that mentions "flat road".
