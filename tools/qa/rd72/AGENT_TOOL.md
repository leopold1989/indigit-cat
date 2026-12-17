# Agent tool contract — road-load brief

Read-only contract for one existing study directory. The producer is
`tools.design_study` at commit `35e6a8530534ecdb0b90705a1e19c706d95425a4`
(tree `a74d3d96b5eb149d09f6251ef7d151e7e115cba1`). The original measurement used
Python 3.12.3; the C9 regression uses the Windows reference Python 3.12.6 and
temporary synthetic studies. No native execution or numerical replay is needed
for these contract tests. Synthetic replay fixtures exercise only archive handling.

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

| Stream | Published brief (exit 0 or 1, stderr empty) | Structured failure (exit 2) |
|---|---|---|
| stdout | Exactly one UTF-8 line: compact JSON (`sort_keys`, separators `,` and `:`, `allow_nan` false) plus one `\n`. Non-ASCII diagnostics are `\u` escapes, so the bytes are ASCII. | Empty. |
| stderr | Empty. | Exactly one JSON object plus `\n`, default separators (space after `:` and `,`), `sort_keys`, ASCII. Shape `{"error":{"code","path","reason"}}`. |

Parse stdout only after exit 0 or 1 with empty stderr and one complete JSON brief.
An exit 1 with `output_io` on stderr is a write failure and has no consumable brief.
Exit 2 uses the structured error channel, including `resource_budget` refusals.

## What the upper layer does

1. Exit **0** — stdout is a brief, stderr is empty, every comparison `preferred` is other than `unknown`, and `record_integrity_complete` is true. Read it with `brief.schema.json` and the trusted-reader checks in that schema. Exit 0 does not mean the static index was replayed, that `replay.status` is success, or that the study is scientifically validated.
2. Exit **1**, stderr empty — stdout is one complete brief. The archive was readable and at least one comparison is `unknown` or record integrity is incomplete. Keep null savings null. Read `unavailable_savings` and `case_evidence[].reason`. Do not choose a winner for an `unknown` row. Exit **1** with an `output_io` error instead means stdout delivery failed: stop and discard any stdout prefix.
3. Exit **2** — stdout is empty and stderr is the error object. Stop. This is the parameter, read, and integrity channel, and it is also the pre-write stdout budget refusal. Do not repair the study from the error text and do not treat stderr as a brief.
4. Any other exit, unexpected stderr, or incomplete JSON — the sample command did not deliver a brief. Discard any stdout prefix. At `f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` a failing buffered memory sink is reported inside `main()` as one `output_io` object and `main()` returns 1. A flush that still fails only after `main()` returns is a separate case: the final process status and stderr govern delivery, and that exit value and operating-system message are not a portable contract.

`definition.json` in the study directory does not store `study_identity`. The brief copies the canonical identity that is already on `plan.json` and `execution.json`.

## Exit 0 and exit 1

Exit 0 requires both `record_integrity_complete == true` and every `comparisons[].preferred != "unknown"`.

Exit 1 with empty stderr is a published brief. Synthetic cases:

| Evidence | `record_integrity_complete` | Comparison |
|---|---|---|
| Case CSV removed | false | `preferred` `unknown`; `unavailable_savings.*.reason` is an object from the missing case |
| Manifest removed (record `partial`) | false | `preferred` `unknown`; case `status` `partial` |
| Execution failed, first case not completed, CSV and manifest retained consistently | false | Case `status` `partial`, hashes retained and `row_index` null; other cases may be `available`, but comparisons remain `unknown` |
| Flat-road precondition fails (metric `inapplicable`) while every planned record is `complete` | true | `preferred` `unknown`; `row_index` null; CSV and manifest hashes still present |
| Scenario removed from the comparison group only | true | `preferred` `unknown`; `unavailable_savings.*.reason` is a string; `status` `inapplicable` |
| A role (`baseline`, `lighter`, or `lower_drag`) is absent from the definition, with all remaining planned records complete | true | Missing role case id is null; dependent savings are null and `unknown`; every affected preference is `unknown` |

`record_integrity_complete` requires completed archived execution and complete
records for every planned case. It does not assert that all three road-load roles
exist, that a metric applies, or that numerical replay or scientific validation
passed. `execution.status`, case metric states, and comparison eligibility remain
separate fields.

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

## Write failure and buffered flush

Synchronous stdout `OSError` is caught by `main()`: exit **1**, stderr JSON with
`code: output_io`, `path: $stdout`, and the underlying diagnostic. No brief was
delivered; a real sink may have accepted a prefix before failing. The regression
uses a standard-library `RawIOBase` memory sink whose `write()` raises a tagged
`OSError`, then checks the actual CLI result. It also runs the CLI with `-u`
against a pipe whose reader is closed, checking the same structured failure
without matching operating-system language or errno. A default-buffered closed
pipe, and `/dev/full` only when that character device exists, are separate
checks. The memory sink does not open a device path.

`f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` flushes successful stdout before
`main()` returns. `BufferedWriter` over that failing `RawIOBase` therefore
fails inside the flush: one `output_io` object, `path` `$stdout`, reason
`rd72-write-failure`, `main()` returns 1, stdout empty, and the process
nonzero. `output_io` is not repeated. Text written while the interpreter
drops the buffer is not a second fault, and its wording is not portable.
The measured producer identity above stays
`35e6a8530534ecdb0b90705a1e19c706d95425a4`.

A separate text sink accepts the first `flush` and calls that same failing
`write()` only on the next `flush`, after `main()` has returned 0. The
process stdout stays empty, so the held prefix is not a brief. Stderr has
no `output_io` object. No particular shutdown exit number is required.

These failures differ from the pre-write budget check: exceeding the frozen
output limit returns **2** / `resource_budget` / `$stdout` before any brief byte.
The regression temporarily lowers the limit to reach that branch; it does not
raise the production limit. No production CLI behavior is changed here.

## After a brief parses

Apply `brief.schema.json`, then the trusted reader described there.

The schema and its documented standard-library subset only check structure;
this is not a full third-party JSON Schema validation. `read_brief(brief)` checks
internal references but cannot authenticate an index hash without a study.
`read_brief(brief, study)` additionally calls the existing read-only
`validate_replay_archive` and `inspect_study`: canonical definition/plan/execution,
recomputed index hash, case records, and replay results/receipts/accounting must
bind to that study. A well-shaped forged `index_sha256` is rejected there.
Absent planned roles are legitimate null references; they provide no savings or
winner. The reader is a test helper, not another production tool or trust anchor.

The bound reader also compares metric eligibility, row indices, scenario speed,
rolling coefficient, and savings with the existing read-only `road_load_summary`.
An available road-load sample must be data row 0 at `time_s == 0`, with the
initial speed and conditions of the validated plan. Correct file hashes do not
authorize a later row, a null or changed control, or an inapplicable metric.
The separate CSV force-times-speed calculation remains a cross-check on savings.
Missing required keys stop at the existing structural checker before archive access.
Replay continuity and coverage checks visit the actual supplied sequences; they
never allocate a range from an untrusted counter or sequence endpoint.
Every measurement finding must also match that summary's structured decision,
recommended parameter, speed, comparison group, differing inputs, and linked
scenarios. The complete multiset must match, so omission, duplication, and moving
a decision to other controls are rejected. Outer finding order and non-empty
`reason` wording are not identity fields; explanations may be revised without
changing the structured claim.

- `index_numerical_reproduction` is `not_checked` on every brief this producer emits, including when a receipt `state` is `reproduced`. Those two fields are allowed together.
- `replay.status` `receipt_verified` means at least one receipt file validated. It does not mean every case was reproduced, that several partial receipts can be concatenated, or that the static index was updated.
- `replay.status` `not_checked` means no receipt file was published. An interrupted replay can still show `invocations_consumed` 1, `lock_present` true, and sequence 1 in both `unreceipted_sequences` and `missing_result_sequences`.
- Unknown `schema`, a unit other than the constants, or a reader contradiction: stop. Do not infer a preferred candidate, a merged replay, or a scientific result.
