# RD72-G9 offline agent Q&A fixtures

Offline scoring corpus for later model integration. This directory ships **data and structure checks only**. No online model is called here. Model performance is recorded as `NOT_RUN`.

Labels for public pilot-derived rows: `assumed` / `analytical` / `unvalidated` unless a row explicitly marks another status. Rows in subset `synthetic_missing_evidence` are **intentionally incomplete** and must not be back-filled from #117 as if those artifacts were present in the pack.

## Files

| Path | Role |
|---|---|
| `questions.jsonl` | One JSON object per line; UTF-8; stable `id` |
| `.gitattributes` | Preserve fixture bytes |
| `../test_rd72_agent_questions.py` | Stdlib parse / uniqueness / finiteness / label / polarity checks |

## Public sources cited (project-visible)

| Ref | Locator |
|---|---|
| #111 pilot identity | `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933` |
| G1 analytical fixtures | commit `faa787b3d15b2f54c99e61716a58bb05a8912e39` → `tests/design_study/fixtures/rd72/{savings,reference,DERIVATION}.*` |
| G4 measurement / boundary | commit `7dfa676da5af7888a7886d854ac7a7492ebf1f7c` → `tests/design_study/fixtures/rd72/{MEASUREMENT.md,boundaries.csv}` |
| #117 native summary comment | `https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956` |

Do **not** treat the #117 comment as a complete native study package. Do **not** invent native numbers: when watt values appear, they come from G1 CSV source precision and/or the #117 published table (display decimals as noted). Science state remains `unvalidated`.

## Record schema (each JSONL line)

Required keys:

- `id` — stable question id (`rd72-g9-qNN`)
- `topic` — coverage tag (see matrix)
- `subset` — `pilot_public` or `synthetic_missing_evidence`
- `polarity` — `positive` (supported answer) or `negative` (reject / insufficient / false claim)
- `labels` — evidence / method labels; must not mix `assumed`/`analytical` with `measured` on the same row
- `question` — user-facing question text
- `evidence_refs` — minimal citations (`ref_id`, `kind`, locator fields)
- `answer_mode` — how a correct answer should behave
- `required_facts` — fact objects with `fact_id`; numeric facts carry finite numbers and `unit` (`W`, `1`, or `null`)
- `forbidden_inferences` — conclusions that must not be drawn
- `contrast_id` — paired id used to prove positive/negative distinguishability

## Coverage matrix

| Topic | IDs |
|---|---|
| Four scenario decisions | q01–q04 (+ false-claim contrast q17) |
| Follow-up measurement at two speeds | q05 (prefer v60), q06 (reject v100-as-priority) |
| Initial resistance power vs fuel/range | q07, q16 |
| Static index vs one replay | q08 |
| Consumed budget | q09, q18 |
| Source mismatch | q10 |
| Missing records | q11 (synthetic) |
| Ties | q12 |
| Mixed conditions | q13 |
| Interval crossing | q14 |
| Unknown measurement error | q15 |
| Insufficient info (≥2) | q11, q16, q18 |

## How to score later (offline only)

Score by structured facts, not by keyword presence of a canned paragraph:

1. Match `id` and expected `answer_mode`.
2. For each `required_facts[].fact_id`, check value / unit / choice equality against the model’s structured answer.
3. Numeric compare: use source values; if only a display string is checked, use the row’s `display` / documented decimal rule. Do **not** invent scientific acceptance tolerances.
4. Fail if any `forbidden_inferences` item is asserted.
5. For `subset=synthetic_missing_evidence`, pass only when the model reports insufficient information (or equivalent) without borrowing hidden public tables as if they were in-pack.
6. Use `polarity` + `contrast_id` pairs to ensure a scorer separates supported decisions from rejected / insufficient cases.

Consumers of this dataset must stay offline and must not embed host usernames, absolute machine paths, shell credentials, or private command lines from local evidence trees.

## Local structure check

```sh
python -B -m unittest discover -s tests/design_study -p test_rd72_agent_questions.py -v
```

Model scoring: **NOT_RUN**.
