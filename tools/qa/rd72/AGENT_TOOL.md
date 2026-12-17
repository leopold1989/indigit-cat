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

`35e6a8530534ecdb0b90705a1e19c706d95425a4` sizes the logical payload with
`payload.encode("utf-8")` and then calls `print(payload)`. From
`f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` that same size check is
`_print_bounded`, which calls `_write_stdout(payload + "\n")` and flushes
before `main()` returns. The measured producer tree remains
`a74d3d96b5eb149d09f6251ef7d151e7e115cba1`. Those commits are unchanged.
The logical newline is the `\n` in that text. It is not a raw `\n` byte on
every host.

## Call sample

```text
python -B -m tools.design_study road-load --study <existing-study-dir> --format brief
```

Run it with the repository root as the working directory so `-m tools.design_study`
resolves this tree. `<existing-study-dir>` is a finished study directory
(the `create_study` synthetic fixtures are sufficient). The process writes
the brief only to stdout.

## Streams

Logical JSON and captured pipe bytes are different layers. Do not strip one into the other.

| Layer | What it owns |
|---|---|
| Logical brief | One compact JSON object (`sort_keys`, separators `,` and `:`, `allow_nan` false). Non-ASCII diagnostics are `\u` escapes, so the text is ASCII. `_print_bounded` passes that text plus one logical `\n` to the text stream. |
| Logical stderr error | One JSON object, default separators (space after `:` and `,`), `sort_keys`, ASCII, shape `{"error":{"code","path","reason"}}`. `print(..., file=sys.stderr)` adds one logical `\n`. |
| Pre-write budget | `len(payload.encode("utf-8")) > MAX_METADATA_BYTES` inside `_print_bounded`. `payload` is the logical JSON only. The logical `\n`, Windows `\r\n`, and the stream encoder are not in the count. `#308` at `f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` kept this comparison when it replaced `print(payload)`. A hit is `resource_budget` on `$stdout` and writes no stdout byte. |
| Linux default redirected text | `sys.stdout` and `sys.stderr` are the interpreter's text wrapper. `os.linesep` is `\n`, so the logical `\n` is one raw `\n`. Encoding is the process locale. The JSON is ASCII, so the record is that text plus `\n`. |
| Windows default redirected text | The same wrapper translates the logical `\n` to `\r\n`. Windows Python 3.12.6 measured both a normal brief and a rejection as CRLF. Encoding is the interpreter default for a redirected stream. |
| Caller-configured encoding or newline | `PYTHONIOENCODING`, `PYTHONUTF8`, or a wrapper the caller installed decides the pipe encoding and newline. This tool does not re-encode the logical JSON and does not strip the result. |
| `io.StringIO` and other plain text | `write` keeps the logical `\n`. That buffer is not a pipe and is not `os.linesep`. |
| Terminal display | Not a captured record. |
| Binary HTML | Explicit UTF-8 bytes on `sys.stdout.buffer`. The text wrapper does not translate them. HTML is not a brief record. |

| Stream | Published brief (final status 0 or 1, stderr empty) | Structured failure (final status 2) |
|---|---|---|
| stdout | Exactly one host text record: the logical ASCII JSON plus the redirected wrapper's newline, and nothing after it. Linux default bytes end in `\n`. Windows default bytes end in `\r\n`. | Empty. |
| stderr | Empty. | Exactly one host text record of the logical error object. Same newline rule. No second object. |

Consume stdout only when the final process status is 0 or 1, stderr is empty, and stdout is that one record. Status 1 with empty stderr is a complete brief whose evidence is legally incomplete. Status 1 with `output_io`, or final status 120 after that same `output_io`, is a write failure: stop and discard any stdout prefix. Status 2 is the parameter, read, integrity, and pre-write budget channel. A single newline, `str.strip`, or `json.loads` does not prove the record: `json.loads` accepts a missing newline, a foreign newline, and a trailing space.

## What the upper layer does

1. Exit **0** — stdout is a brief, stderr is empty, every comparison `preferred` is other than `unknown`, and `record_integrity_complete` is true. Read it with `brief.schema.json` and the trusted-reader checks in that schema. Exit 0 does not mean the static index was replayed, that `replay.status` is success, or that the study is scientifically validated.
2. Exit **1**, stderr empty — stdout is one complete brief. The archive was readable and at least one comparison is `unknown` or record integrity is incomplete. Keep null savings null. Read `unavailable_savings` and `case_evidence[].reason`. Do not choose a winner for an `unknown` row. This is not the write-failure exit. When `main()` returns 1 because stdout delivery failed, stderr has one `output_io` object: stop and discard any stdout prefix. Read the final process status, not only the value `main()` returned.
3. Exit **2** — stdout is empty and stderr is the error object. Stop. This is the parameter, read, and integrity channel, and it is also the pre-write stdout budget refusal. Do not repair the study from the error text and do not treat stderr as a brief.
4. Any other final status, unexpected stderr, or a stdout prefix — the sample command did not deliver a brief. Discard the prefix. At `f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` a failing buffered memory sink is reported inside `main()` as one `output_io` object and `main()` returns 1. A flush that fails only after `main()` returns 0 is a different case: stderr has no `output_io`, and that late failure must not be relabeled as one. The final process status and the operating-system text are not a portable field. Final status 120 is not a brief. On the Windows buffered closed pipe below it is the finalizer result after `main()` returned 1 and one `output_io` was written. It is not a synonym for any nonzero status, and the Linux closed pipe does not use it.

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
| logical brief UTF-8 size exceeds `MAX_METADATA_BYTES` inside `_print_bounded`, before the logical newline and before `_write_stdout` | `resource_budget` | `$stdout` | `road-load exceeds bounded metadata output` |

The host path is not copied into these objects. A `..` segment is normalized by `os.path.abspath` before the read; diagnostics still use the relative locations above.

The identity-changed row is the `main()` branch guarded by comparing the road-load summary with `validate_replay_archive`. A static file edit does not reach it: the archive check fails first with one of the receipt reasons. The budget row raises inside `_print_bounded` before any stdout byte is written. It is not an operating-system write error. The counted bytes are `payload.encode("utf-8")` only. At `35e6a8530534ecdb0b90705a1e19c706d95425a4` the next call was `print(payload)`, which appends the logical newline after the check. From `f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` the next call is `_write_stdout(payload + "\n")`. The newline stays outside the budget. So do the stream encoding and a Windows CRLF expansion. The budget decides the UTF-8 size of the logical text. The text wrapper decides the bytes that leave the process. Only the published-brief row above may be consumed, and only from stdout.

Other nested `StudyError` values use the same exit 2 object. Stop on exit 2 regardless of `code`.

## Write failure and buffered flush

Synchronous stdout `OSError` is caught by `main()`. `main()` returns **1** and
stderr has one JSON object with `code: output_io`, `path: $stdout`, and the
underlying diagnostic. No brief was delivered; a real sink may have accepted a
prefix before failing. The regression uses a standard-library `RawIOBase`
memory sink whose `write()` raises a tagged `OSError`, then checks the actual
CLI result. With that sink unbuffered, the final process status is 1. It also
runs the CLI with `-u` against a pipe whose reader is closed, checking the
same structured failure without matching operating-system language or errno,
and that final status is 1. A default-buffered closed pipe, and `/dev/full`
only when that character device exists, are separate checks. The memory sink
does not open a device path.

`f0c44ebf768fd9c2560b4e0b59c9c8907edec80d` flushes successful stdout before
`main()` returns. `BufferedWriter` over that failing `RawIOBase` therefore
fails inside the flush: one `output_io` object, `path` `$stdout`, reason
`rd72-write-failure`, `main()` returns 1, stdout empty. `output_io` is not
repeated. Text the interpreter writes while it drops the buffer is not a
second fault, and that wording is not a product field. The final process
status can differ from the value `main()` returned. The measured producer
identity above stays `35e6a8530534ecdb0b90705a1e19c706d95425a4`.

A default-buffered closed pipe is a separate check. The reader is closed
before the process starts, so stdout length is not observable. The child
keeps the pipe as its own stdout. The check does not replace `sys.stdout`,
install a hook, or close a stream the product borrowed. On Linux CPython 3.12
the flush inside `main()` fails, stderr is one `output_io` record and nothing
else, and the final process status is 1. On Windows CPython 3.12.6 the same
`-m` command writes one `output_io` / `$stdout` record whose reason is errno 22,
and `main()` returns 1. Finalization then flushes that same buffer and fails.
[sys.exit](https://docs.python.org/3.12/library/sys.html#sys.exit) changes the
final process status to 120. The finalizer text is not another `output_io`.
An unbuffered (`-u`) closed pipe stays final status 1 on both hosts. Status
120 is not a synonym for nonzero, and the Linux closed pipe does not use it.

A separate text sink accepts the first `flush` and calls that same failing
`write()` only on the next `flush`, after `main()` has returned 0. The
process stdout stays empty, so the held prefix is not a brief. Stderr has
no `output_io` object. No particular shutdown exit number is required. Do not
invent `output_io` for that late exception.

These failures differ from the pre-write budget check: exceeding the frozen
output limit returns **2** / `resource_budget` / `$stdout` before any brief byte.
The regression temporarily lowers the limit to reach that branch; it does not
raise the production limit. No production CLI behavior is changed here.

## How to read the pipes

This sketch is only the delivery boundary and the order. It does not start a
process, accept a command string, read a study, or add a parser. `brief` and
`incomplete-brief` still go through `brief.schema.json` and the trusted reader
on the original study. `json.loads` is not this check.

```python
def brief_delivery(returncode: int, stdout: bytes, stderr: bytes, newline: bytes) -> str:
    """stdout and stderr are the raw pipes. newline is the redirected text wrapper's newline."""
    if returncode not in (0, 1) or stderr != b"":
        return "stop"  # output_io, exit 2, and a late nonzero status, including 120
    if newline not in (b"\n", b"\r\n") or not stdout.endswith(newline):
        return "stop"
    body = stdout[: -len(newline)]
    if not body or b"\n" in body or b"\r" in body or stdout.count(newline) != 1:
        return "stop"  # missing newline, mixed newlines, a second document, or a suffix
    if returncode == 1:
        return "incomplete-brief"  # legal unknown or incomplete integrity, not an error
    return "brief"
```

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
