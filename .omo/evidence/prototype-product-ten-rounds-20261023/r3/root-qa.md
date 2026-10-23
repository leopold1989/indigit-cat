# R3 controller QA

Candidate: 0de9de85637679a74f50f8959c6023d80fbe9bd4; tree: d7de2dd234e4093ab943085860c739338520c6e7.

The controller ran the committed CLI with the actual native solver in a Chinese/spaced output path: four cases completed, all exact child processes were reaped, and each CSV contains four data rows with the expected legacy flat/grade identity. The native source remains 64b096ecff7ff7f79b0549c781a0a4fd67de9eb5, tree a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13; these are not Python wrapper commit identities. See root-happy.json and the retained root native 中文 study directory.

The second CLI invocation against the existing output returned 1 and all 29 file hashes remained unchanged (root-failure.json). run --help returned 0. Output is intentionally retained as proof and an R4 input; no background task was started by root.

Root inspected the actual final implementation receipts and matched all seven committed product file hashes. Python: 47/47; native CTest: 266/266, 69.87 seconds; format-check: exit 0. Ruff and the programming audit exited 0. Strict type-checker validation was not run. Fault fixtures exercised timeout, cancellation, exit 7 and log limits with exact-process reaping and an unrelated fixture staying alive. Eight final native invocations cover original and byte-identical installed solver copies; the installed temporary directory was cleaned by its owner. See final-* receipts and root-regression.json. Earlier unprefixed and intermediate verified study artifacts are historical probes, not final candidate proof.

Build association is an operator record, not signed attestation. Source root is independent of wrapper location; the executed solver may be a byte-identical installed copy. Original build artifacts and executed bytes are independently checked. baseline-invocations.json recovers original commands from the local session log, with historical versus current measurement limits explicit.

Known boundaries: trusted single-process solver only; no hostile executable sandbox, descendant cleanup or parent-crash guarantee; polling storage limits are not hard quotas. R3 completed means execution and nonempty outputs, not recording integrity. R4 must validate records and append replay receipts without modifying these historical execution receipts.

Scientific state: UNVALIDATED. Cross-family final review: 未经独立复核.
