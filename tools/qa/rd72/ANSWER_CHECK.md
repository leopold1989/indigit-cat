# RD72 answer check (G14)

Offline checker for a small set of structured assertions against a live
`road-load --format brief` snapshot. Does not score free text or call models.

## Call

```text
python -B -m tools.qa.rd72_answer_check --study <verified-study-dir> --answer '<json>'
python -B -m tools.qa.rd72_answer_check --study <verified-study-dir> --answer @answer.json
```

Answer schema id: `rd72-answer-check-1`. Result schema id: `rd72-answer-check-result-1`.

## Assertion types

| type | Fields | Meaning |
|---|---|---|
| `preferred` | `scenario_id`, `value` | Brief comparison preferred choice |
| `saving_W` | `scenario_id`, `candidate_id`, `value`, optional `display_decimals` | Initial resistance power saving vs baseline in **W** |
| `index_numerical_reproduction` | `value` | Static index field on the brief |
| `replay_receipt_state` | `value`, optional `receipt_index` (default 0) | One archived receipt's `state` |

Each result is `supported`, `contradicted`, or `insufficient` with refs and reason.
No fuel/range/vehicle-validation inferences. Ties / unknown / missing / partial
replay never invent `supported`.

## Display rounding

When `display_decimals` is set, both claimed and brief unrounded values are
quantized with `decimal.ROUND_HALF_EVEN` at that many fractional digits. Unrounded
values remain in `refs.saving_W_unrounded`. Display rounding is never used to
reorder winners; preferred checks use the brief's unrounded decision only.

## Exit codes

| Code | Meaning |
|---:|---|
| 0 | Every assertion `supported` |
| 1 | Any `contradicted` or `insufficient` |
| 2 | Input / identity / study-read error (stderr JSON `error`) |

## Supported example

Frozen identity + preferred matching the synthetic fixture scenario:

```json
{
  "schema": "rd72-answer-check-1",
  "study_identity": "<from brief>",
  "assertions": [
    {"id": "a1", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"}
  ]
}
```

## Counterexample

Wrong scenario, wrong unit story, or missing receipt → `insufficient` /
`contradicted` / exit 1 or 2. Example: claim `saving_W` in kW is rejected at
input; claiming a receipt state with empty `replay.receipts` yields `insufficient`.

## G20 integrity

Root object keys are exactly `schema`, `study_identity`, `index_sha256`, `assertions` — `index_sha256` is required. Display rounding rounds evidence only; the claimed number must equal that display Decimal (e.g. 136.201 with `display_decimals=2` is contradicted). `@file` inputs are bounded by raw UTF-8 bytes before decode.
