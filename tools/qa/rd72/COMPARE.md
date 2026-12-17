# RD72 native vs analytical compare

Offline QA helper for verified design-study road-load records against analytical `reference.csv` / `savings.csv`. Default output keeps absolute host paths for local traceability. Optional `--portable` replaces those host paths with stable logical refs for shareable review.

## Command

From the repository root:

```text
python -B -m tools.qa.rd72_compare --study DIR --reference-dir REF
python -B -m tools.qa.rd72_compare --study DIR --reference-dir REF --portable
```

- Prints one JSON document to stdout (`allow_nan=false`, sorted keys). No file outputs. No network.
- Exit `0` means a report was produced (`command_status=ok`); data may still be `diagnostic_only`.
- Exit `2` means a command error (missing/illegal directories, usage). Help (`-h`) still exits `0`.

## Default vs `--portable`

| Mode | Host paths | Intended use |
| --- | --- | --- |
| default | Absolute paths in `study.path`, `reference.directory`, and failure `error` / `diagnostics` | Local operator traceability |
| `--portable` | Paths become `<study>` and `<reference-dir>` (and `<study>/…` under the study root when applicable) | Human review before any share; still no upload |

`--portable` only removes host location information. Legal case IDs, SHA-256 digests, numeric deltas, rankings, units, source line numbers, qualification, and `diagnostic_only` status are unchanged and still require holder review before sharing with a model or third party.

Portable argument errors print a fixed usage line on stderr and exit `2` without echoing arbitrary unreviewed argv text. Do not treat slash-stripping of stdout as a substitute for this switch.

## Reading the report

- Deltas are **native minus analytical**, with no tolerance.
- Expect 12 cases, 8 savings rows, and 4 scenario rankings when pairs are complete.
- `qualification.status` is `qualified` only when study identity, reference bytes, pair completeness, and rankings all check out; otherwise `diagnostic_only` (never upgraded by `--portable`).
- Row fields retain analytical source line numbers and native case / manifest digests for per-line audit.

## Tests

```text
python -B -m unittest discover -s tests/design_study -p "test_rd72_compare*.py" -v
python -B -m unittest discover -s tests/design_study -p test_rd72_reference.py -v
```

Synthetic temporary studies only. Do not point this tool at private host originals, trial artifacts, or uploadable temp answers when collecting evidence.

## Scope

No native `run` / `replay`. Pilot study identity remains
`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`.
Scientific validation stays `unvalidated`.
