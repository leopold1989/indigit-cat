# RD72 answer check (G14)

Offline checker for a small set of structured assertions against a live
`road-load --format brief` snapshot. Does not score free text or call models.

## Call

```text
python -B -m tools.qa.rd72_answer_check --study <verified-study-dir> --answer '<json>'
python -B -m tools.qa.rd72_answer_check --study <verified-study-dir> --answer @answer.json
```

The answer schema is `rd72-answer-check-1` and requires exactly `schema`,
`study_identity`, `index_sha256` and `assertions`. Copy both lowercase SHA-256
values from the brief for the same study. Supply 1–32 assertions with unique
non-empty string IDs. Inline and `@file` answers allow up to 16,384 raw UTF-8
bytes. The file reader requests at most 16,385 bytes and rejects oversized files
before decoding. Container nesting deeper than 32 levels is rejected as
`answer structure too deep` before `json.loads` (string contents are skipped so
literal brackets inside strings do not count). Duplicate keys, undeclared fields
and invalid types are input errors. A non-object root still fails as
`answer root must be an object` when nesting stays within the bound.

The result schema is `rd72-answer-check-result-1`.

## Assertion types

| type | Fields | Meaning |
|---|---|---|
| `preferred` | `scenario_id`, `value` | Brief comparison preferred choice |
| `saving_W` | `scenario_id`, `candidate_id`, `value`, optional `display_decimals` | Initial resistance power saving vs baseline in **W** |
| `index_numerical_reproduction` | `value` | Static index field on the brief |
| `replay_receipt_state` | `value`, optional `receipt_index` **or** `receipt_sha256` (not both) | One archived receipt's `state` |

`replay_receipt_state` selects exactly one brief receipt. Omit both selectors to
keep the published default of `receipt_index` 0. Give `receipt_index` for an
array position, or `receipt_sha256` (64 lowercase hex, same form as other
evidence digests) for a stable digest. The digest is never treated as a path or
used to read other files. A SHA selector must match exactly one receipt; missing
or duplicate matches are `insufficient` and do not fall back to the first entry.
Results echo the cited digest when given, plus the resolved `receipt_index`,
`receipt_state`, `receipt_sha256`, and brief-relative `receipt_path`. A matching
receipt state never upgrades static index status, scientific validation, or a
partial batch into a full replay.

Each assertion also requires `id` and `type`. Each result is `supported`,
`contradicted` or `insufficient` and includes evidence references and a reason.
An unknown comparison winner or a missing receipt yields `insufficient`.
The result preserves the brief's `unvalidated` scientific status.

## Display rounding

The claimed `saving_W.value` must be a finite JSON number with magnitude below
`1e100`. Exact mode compares it to the decimal number written in the machine
brief. With integer `display_decimals` from 0 to 12, the checker rounds the brief
value with `ROUND_HALF_EVEN` and compares that result to the original claimed
number. For example, 20.0 and 20.00 are equal at two places, while
20.000000000000000000001 is a different claim. `refs.saving_W_unrounded`
preserves the brief's original numeric value, and `refs.saving_W_display` records
the rounded value as text when requested. `preferred` uses the brief's decision.

## Exit codes

| Code | Meaning |
|---:|---|
| 0 | Every assertion `supported` |
| 1 | Any `contradicted` or `insufficient` |
| 2 | Input / identity / study-read error (stderr JSON `error`) |

Exit 0 and exit 1 return result JSON on stdout. Exit 2 emits no result and uses
fixed diagnostics that omit rejected keys, values and local paths.

## Supported example

Substitute the two digests from the brief generated from the synthetic fixture.

```json
{
  "schema": "rd72-answer-check-1",
  "study_identity": "<study_identity from brief>",
  "index_sha256": "<index_sha256 from brief>",
  "assertions": [
    {"id": "a1", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"}
  ]
}
```

## Counterexample

Use a `scenario_id` absent from the brief in the example above to get
`insufficient` and exit 1. A `unit` field on a `saving_W` assertion is an
undeclared field and exits 2. The assertion type always uses watts.

For `replay_receipt_state`, giving both `receipt_index` and `receipt_sha256`,
or a path-like `receipt_sha256`, exits 2. A digest with zero or several brief
hits is `insufficient` (exit 1) and never selects the first receipt by default.

## Minimal SHA selector example

After a study brief lists at least one receipt, assert that digest only:

```json
{
  "id": "r1",
  "type": "replay_receipt_state",
  "receipt_sha256": "<brief.replay.receipts[i].sha256>",
  "value": "reproduced"
}
```

Omit the selector to keep index `0`. Do not pass a model-authored brief.
