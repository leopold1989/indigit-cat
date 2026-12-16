# Agent tool contract — road-load brief

Read-only contract for one existing study directory. The producer is
`tools.design_study` at commit `35e6a8530534ecdb0b90705a1e19c706d95425a4`
(tree `a74d3d96b5eb149d09f6251ef7d151e7e115cba1`). Behavior below was measured
with `Python 3.12.3` by running that module. `docs/ENVIRONMENT.md` cites
Python 3.12.6 for the Windows reference; this measurement does not use 3.12.6.

The brief does not start a solver, Qt, a network service, or a replay. It
does not create `replays/` and it does not change study bytes.
`scientific_validation` on this producer is `unvalidated`.

## Call sample

```text
python -B -m tools.design_study road-load --study <existing-study-dir> --format brief
```

Run it with the repository root as the working directory so `-m tools.design_study`
resolves this tree. `<existing-study-dir>` is a finished study directory
(the `create_study` synthetic fixtures are sufficient). The process writes
the brief only to stdout.

## Streams

| Stream | Success (exit 0 or 1) | Structured failure (exit 2) |
|---|---|---|
| stdout | Exactly one UTF-8 line: compact JSON (`sort_keys`, separators `,` and `:`, `allow_nan` false) plus one `\n`. Non-ASCII diagnostics are `\u` escapes, so the bytes are ASCII. | Empty. |
| stderr | Empty. | Exactly one JSON object plus `\n`, default separators (space after `:` and `,`), `sort_keys`, ASCII. Shape `{"error":{"code","path","reason"}}`. |

Parse stdout only for exit 0 and exit 1. Parse stderr as that error object only for exit 2.

## What the upper layer does

1. Exit **0** — stdout is a brief, stderr is empty, every comparison `preferred` is other than `unknown`, and `record_integrity_complete` is true. Read it with `brief.schema.json` and the trusted-reader checks in that schema. Exit 0 does not mean the static index was replayed, that `replay.status` is success, or that the study is scientifically validated.
2. Exit **1** — stdout is still one brief, stderr is empty. The archive was readable and at least one comparison is `unknown` or record integrity is incomplete. Keep null savings null. Read `unavailable_savings` and `case_evidence[].reason`. Do not choose a winner for an `unknown` row.
3. Exit **2** — stdout is empty and stderr is the error object. Stop. This is the parameter, read, and integrity channel, and it is also the pre-write stdout budget refusal. Do not repair the study from the error text and do not treat stderr as a brief.
4. Any other exit, or stderr that is not that JSON object — the sample command did not deliver a brief. Discard both streams. The measured write-failure case is exit **120** (below).

`definition.json` in the study directory does not store `study_identity`. The brief copies the canonical identity that is already on `plan.json` and `execution.json`.

## Exit 0 and exit 1

Exit 0 requires both `record_integrity_complete == true` and every `comparisons[].preferred != "unknown"`.

Exit 1 is a published brief. Measured cases:

| Evidence | `record_integrity_complete` | Comparison |
|---|---|---|
| Case CSV removed | false | `preferred` `unknown`; `unavailable_savings.*.reason` is an object from the missing case |
| Manifest removed (record `partial`) | false | `preferred` `unknown`; case `status` `partial` |
| Flat-road precondition fails (metric `inapplicable`) while the record is `complete` | false | `preferred` `unknown`; `row_index` null; CSV and manifest hashes still present |
| Scenario removed from the comparison group only | true | `preferred` `unknown`; `unavailable_savings.*.reason` is a string; `status` `inapplicable` |

Exit 0 is also what the sample command returns when replay evidence is absent, interrupted, mismatched, or only partly receipted, as long as the road-load comparisons themselves are complete. Replay state is inside the brief, not in the exit code.

## Exit 2 — arguments, reads, integrity, budget

`ArgumentParser` raises `StudyError` (`invalid_input`, path `$arguments`). The sample command does not print argparse usage text.

Measured stderr reasons:

| Trigger | `code` | `path` | `reason` |
|---|---|---|---|
| `--study` omitted | `invalid_input` | `$arguments` | `the following arguments are required: --study` |
| `--format xml` | `invalid_input` | `$arguments` | `argument --format: invalid choice: 'xml' (choose from 'json', 'html', 'brief')` |
| unknown extra argument | `invalid_input` | `$arguments` | `unrecognized arguments: …` |
| missing study directory, empty directory, or `--study` pointing at a file | `input_io` | `definition.json` | `Cannot read archived study evidence; check the file and permissions.` |
| CSV bytes disagree with the manifest hash | `invalid_input` | case id | `CSV byte/hash mismatch; inspect the case CSV and manifest.` |
| replay receipt bytes disagree with `receipt-<sha256>.json` | `invalid_input` | `replays/receipt-<sha>.json` | `immutable replay receipt filename/hash mismatch` |
| receipt JSON identity does not match the study | `invalid_input` | `replays/receipt-<sha>.json` | `untrusted replay receipt identity or claim` |
| road-load index and replay-archive index disagree during the same read | `invalid_input` | `replays` | `Study or index identity changed between road-load and replay validation.` |
| brief UTF-8 size exceeds `MAX_METADATA_BYTES` before `print` | `resource_budget` | `$stdout` | `road-load exceeds bounded metadata output` |

The host path is not copied into these objects. A `..` segment is normalized by `os.path.abspath` before the read; diagnostics still use the relative locations above.

The identity-changed row is the `main()` branch guarded by comparing the road-load summary with `validate_replay_archive`. A static file edit does not reach it: the archive check fails first with one of the receipt reasons. The budget row raises inside `_print_bounded` before any stdout byte is written. It is not an operating-system write error.

Other nested `StudyError` values use the same exit 2 object. Stop on exit 2 regardless of `code`.

## Write failure — measured defect

The sample command is block-buffered when stdout is not a terminal. `io.DEFAULT_BUFFER_SIZE` is 8192. A 12-case synthetic brief is 7027 bytes including the newline, so `print` only fills the buffer. `main` returns 0. The interpreter then fails while flushing.

Minimal reproduction, study built by the synthetic `create_study` fixture:

```text
python -B -m tools.design_study road-load --study <study> --format brief >/dev/full
```

Measured result: exit **120**, stdout not delivered, stderr exactly:

```text
Exception ignored in: <_io.TextIOWrapper name='<stdout>' mode='w' encoding='utf-8'>
OSError: [Errno 28] No space left on device
```

There is no `output_io` object. A stdout pipe whose read end is already closed fails the same way: exit **120**, `BrokenPipeError: [Errno 32] Broken pipe`, same `Exception ignored` wrapper.

`python -u -B -m tools.design_study road-load --study <study> --format brief >/dev/full` is a different invocation. It was measured as exit **1**, empty stdout, stderr:

```text
{"error": {"code": "output_io", "path": "$stdout", "reason": "[Errno 28] No space left on device"}}
```

The sample command does not pass `-u`. Upper layer: exit 120, or any stderr that is not the exit-2 error object, means the brief was not delivered. Do not parse the ignored-exception text and do not keep a partial buffer. This issue does not change `cli.py`.

Running as root does not demonstrate permission-denied reads: mode `000` still succeeds for uid 0. The unreadable-directory row above is the measured read failure.

## After a brief parses

Apply `brief.schema.json`, then the trusted reader described there.

- `index_numerical_reproduction` is `not_checked` on every brief this producer emits, including when a receipt `state` is `reproduced`. Those two fields are allowed together.
- `replay.status` `receipt_verified` means at least one receipt file validated. It does not mean every case was reproduced, that several partial receipts can be concatenated, or that the static index was updated.
- `replay.status` `not_checked` means no receipt file was published. An interrupted replay can still show `invocations_consumed` 1, `lock_present` true, and sequence 1 in both `unreceipted_sequences` and `missing_result_sequences`.
- Unknown `schema`, a unit other than the constants, or a reader contradiction: stop. Do not infer a preferred candidate, a merged replay, or a scientific result.
