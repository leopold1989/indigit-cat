# RD72 one-pair road-load trace

Offline QA helper for GitHub #128 (RD72-G7). Given an existing verified design-study directory, a scenario ID, and a candidate ID, print one stable JSON document that points at the baseline and candidate native records behind a single power comparison.

## Command

From the repository root:

```text
python -B -m tools.qa.road_load_trace --study <existing-study-dir> --scenario-id v60_rr12 --candidate-id lighter
```

Supported `--candidate-id` values are the road-load comparison variants already declared on main: `lighter` and `lower_drag`. Scenario IDs must already exist in the study; the example `v60_rr12` is a pilot label, not a hard-coded fixture.

## Constraints

- Pair records, powers, and savings come from `tools.design_study.road_load.road_load_summary`.
- No re-integration, replay, network access, or subprocess launch.
- Statuses knowable from that summary (`available`, `tampered`, `missing_record`, `unknown_id`, and the other summary results) are not overridden by another definition read.
- An undifferentiated inapplicable domain reason may be refined from expanded plan-case options. That second read counts only when study identity, plan case id, and index SHA-256 all match the summary. A failed, switched, or contradictory read keeps the summary facts and appends `condition_unbound`. It does not copy the other definition's grade reason or watts.
- `non_zero_grade` is never emitted together with an available saving. Grade is not inferred from exception text.
- Case CSV/manifest locations are `cases/<case_id>/result.csv` and `cases/<case_id>/result.csv.manifest.json`, derived from verified case ids. User text is never joined into filesystem paths.
- Illegal, overlong, and path-like request ids are rejected with `request_id_rejected` and `error.id_class` of `illegal`, `overlong`, or `path_like`. The raw text is omitted. Legal unknown ids stay in the readable error.
- Output contains study identity, index SHA-256, both case IDs, relative artifact IDs with SHA-256 digests, row index, speed with unit, signed forces, powers, and baseline-minus-candidate delta. Sign, domain, and varied-parameter text reuse the road-load rules. The tool does not invent fuel-economy or global-optimum claims.
- Absolute host paths, environment dumps, and unrelated scenarios are omitted.

## Status fields

| Field | Meaning |
| --- | --- |
| `command_status` | `ok` when `road_load_summary` returned; `failed` for usage/IO/`StudyError`/rejected request ids. |
| `data_status` | Evidence qualification for the requested pair only. |

`data_status` values:

| Value | When |
| --- | --- |
| `available` | Declared same-scenario baseline/candidate pair with usable powers and `saving_W`. Includes a true zero saving. |
| `unknown_id` | Unsupported candidate ID, scenario absent from verified cases, or a rejected request id. |
| `undeclared_comparison` | Scenario/candidate not covered by a baseline comparison group. |
| `missing_record` | Archived case record missing. |
| `non_zero_grade` | Bound plan options prove `road-grade != 0` for the requested pair. The saving is not available. |
| `tampered` | Invalid record bytes/hash or summary identity failure. |
| `incomplete_evidence` | Partial execution/record integrity. |
| `inapplicable` / `unavailable` | Other non-comparable reasons already reported by `road_load_summary`, or a domain condition other than grade. |

Exit code `0` means the command produced JSON with `command_status=ok` (data may still be unqualified). Exit code `2` means the command failed (bad arguments, rejected request id, missing study directory, or summary `StudyError`). Exit code is not a science pass/fail.

## Tests

```text
python -B -m unittest discover -s tests/design_study -p test_road_load_trace.py -v
```

Synthetic fixtures only. Do not copy test studies into archived pilot results.

## C10 diagnostic privacy

Diagnostic text replaces the resolved study root (including its escaped
Windows exception representation) with `$study`; record-relative references,
system error numbers, units and reasons remain visible. Rejected enum values
are omitted, with their field path and `unsupported value` retained. Missing CSV
remains `missing_record`; an available CSV with missing manifest remains
`incomplete_evidence`. Neither yields a power saving. Unrecognized CLI arguments
produce JSON `invalid_input` at `$arguments` on stderr without echoing values.

## G17 / G24 reason codes

`non_zero_grade` is used only when expanded plan-case options bound to the inspected summary prove `road-grade != 0` on the baseline or the candidate of the requested pair. Flat-road cases with non-zero wind, throttle, brake, or non-positive speed report `inapplicable` with that field named. Shared prose that mentions "flat road", and exception text, are not a grade proof.
