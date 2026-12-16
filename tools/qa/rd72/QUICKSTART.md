# RD72 offline pilot — shortest flows

Frozen copy of the unique `#111` study JSON. Use this path instead of pasting from the issue.

Expected **file** SHA-256 (UTF-8, no BOM, LF, one trailing LF):

`8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`

Expected **study_identity** (normalized; independent of file-byte SHA-256):

`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`

Pilot shape (from `validate` / `plan` / `preview` on this file): **12** cases (3 candidates × **4** scenarios), **48** estimated rows, **8** single-variable comparison pairs, `estimated_runs` 12 + `estimated_replays` 12 = **24** reserved native slots, `invocations_started` = 0. Parameter sources are `assumed`; `scientific_validation` is `unvalidated`. Model scoring is **`NOT_RUN`**. Do not treat results as vehicle calibration.

Native budget for this pilot is **24/24 already consumed** by [`#117`](https://github.com/leopold1989/indigit-cat/issues/117). **Do not** issue `run` or `replay` against this pilot. Historical native path wording (operator-supplied SDK root, not a host-bound absolute path) lives in [`tools/design_study/README.md`](../../design_study/README.md#native-execution); that section is not an RD72 re-run recipe.

## Where each entry runs

| Entry | From source tree (repo root) | Optional `design_study` install component |
|---|---|---|
| `python -B -m tools.design_study` (`validate` / `plan` / `preview` / `inspect` / `road-load` / …) | Yes | Yes, after `cmake --install … --component design_study` and `PYTHONPATH=<prefix>/share/vehicle` ([LOCAL_BUILD_GUIDE](../../../docs/LOCAL_BUILD_GUIDE.md#design-study)) |
| `python -B -m tools.qa.*` (interval, plan diff, trace, answer check, question check, compare, …) | Yes only | **No** — not in the product install whitelist; keep as source-tree QA |
| `tests/design_study` fixtures / unittest readers | Source / test only | **Not** shipped with the install component |

Windows reference integration uses Python **3.12.6**. This receipt used **3.12.3** on Linux (stdlib only; no extra packages).

## A. No original study directory

Shortest offline path from the repository root (no solver, no Qt, no network):

```bash
python -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
python -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
python -B -m tools.design_study preview --input tools/qa/rd72/pilot.json
python -B -m tools.qa.rd72_interval --input tools/qa/rd72/pilot.json --crr-min 0.010 --crr-max 0.012
python -B -m tools.qa.rd72_question_check export-cards
```

Expect exit **0** on each. Identity must match the SHA-256 above. Interval on `[0.010, 0.012]`: `v60` → `crosses`, `v100` → `strictly one side` (with `out_of_domain_math` true for the critical). `export-cards` → `ok: true`, `count: 18` locator-only cards (`model_score_claim` stays `NOT_RUN`).

Optional smoke (still no study dir): compare the same pilot to itself via [PLAN_DIFF.md](PLAN_DIFF.md):

```bash
python -B -m tools.qa.study_plan_diff --before tools/qa/rd72/pilot.json --after tools/qa/rd72/pilot.json
```

## B. Verified local study directory already present

If you already hold a **readable, operator-verified** study directory from `#117` (do not download host data for this task), inspect without launching solvers:

```bash
python -B -m tools.design_study inspect --study /path/to/verified-study
python -B -m tools.design_study road-load --study /path/to/verified-study --format brief
```

`road-load --format brief` follows the [AGENT_TOOL.md](AGENT_TOOL.md) contract and [brief.schema.json](brief.schema.json). From the **source tree only**, you may also:

```bash
python -B -m tools.qa.road_load_trace --study /path/to/verified-study --scenario-id v60_rr12 --candidate-id lighter
python -B -m tools.qa.rd72_answer_check --study /path/to/verified-study --answer @answer.json
```

Without a local `#117` original on this machine, study-backed steps are **`NOT_RUN`** (no host download).

## Read-only tool docs (this directory)

| Doc | Module / subcommand |
|---|---|
| [AGENT_TOOL.md](AGENT_TOOL.md) | `tools.design_study road-load --format brief` |
| [INTERVAL.md](INTERVAL.md) | `tools.qa.rd72_interval` |
| [PLAN_DIFF.md](PLAN_DIFF.md) | `tools.qa.study_plan_diff` |
| [TRACE.md](TRACE.md) | `tools.qa.road_load_trace` |
| [ANSWER_CHECK.md](ANSWER_CHECK.md) | `tools.qa.rd72_answer_check` |
| [QUESTION_CHECK.md](QUESTION_CHECK.md) | `tools.qa.rd72_question_check export-cards` / `check` |

Broader design-study CLI (including historical native / install wording): [`tools/design_study/README.md`](../../design_study/README.md#rd72).

## Known open follow-ups (Issue links only)

- [`#160`](https://github.com/leopold1989/indigit-cat/issues/160) — portable compare output (host paths stripped for sharing)
- [`#161`](https://github.com/leopold1989/indigit-cat/issues/161) — answer sheet for card-only respondents
- [`#164`](https://github.com/leopold1989/indigit-cat/issues/164) — Linux read-only retest of the combined tree

Do not invent future CLI flags here. Do not change product install lists, CMake components, or solver packaging to use this example.
