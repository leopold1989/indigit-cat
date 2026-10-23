# task-4 manualQa

Verdict: confirmed for source-gap document delivery only. Candidate `0065ea75b6c18137502c20537447528aad4449d7`; EVD-031 SHA256 `5c255056fa937770385f4fdf20ee62fa1ee8be10510127749816f3fc3004831f`. Cross-family scientific gate remains open.

Exact commands and raw output are stored once in [adversarial-review.json](adversarial-review.json), records R1–R4. The JSON `manualQa` is the complete machine-readable matrix. Read-only loop status was unavailable (command not found); caller evidence directory used.

| Scenario | Criterion | Surface / exact invocation | Verdict | artifactRefs |
|---|---|---|---|---|
| QA-01 | task4 Acceptance; IS-8; Must-have provenance/data/state contracts | Markdown QA-by-read with source definitions; Complete literal read commands in JSON manualQa.surfaceEvidence[0] | PASS | A1, A2, A3 |
| QA-02 | task4 QA happy original→entry→domain; Must-have source-family | Tracked JSON data, Python standard library; R2.command (complete literal command in this artifact) | PASS | A1, A2, A4 |
| QA-03 | task4 QA failure; missing-value and same-source constraints | In-memory CSV/DAT identities and actual D1 missing fields; R2.command | PASS | A1, A4 |
| QA-04 | task4 actual candidate/dirty-tree/exit claims | Git CLI; R1.command; R2.command; R3.command | PASS | A1, A2 |

| Scenario | Criterion | Adversarial class | Expected behavior / reason | Verdict | artifactRefs |
|---|---|---|---|---|---|
| QA-A01 | task4; nine-class strategy | malformed_input | Missing complete inertia/price stay null; duplicate trial formats must reject | PASS | A1, A4 |
| QA-A02 | task4; nine-class strategy | stale_state | Current source/candidate must match pinned evidence, historical expected not actual | PASS | A1, A2, A3 |
| QA-A03 | task4; nine-class strategy | dirty_worktree | Preserve sibling changes; do not stage source materials | PASS | A1 |
| QA-A04 | task4; nine-class strategy | misleading_success_output | Do not equate exit0 or empty sets with scientific/product success | PASS | A1, A2 |
| QA-A05 | task4; nine-class strategy | prompt_injection | Static local document audit; no external content execution or model ingestion feature changed. | not_applicable | A1, A2 |
| QA-A06 | task4; nine-class strategy | cancel_resume | No persistent runtime/study/session or cancellation state is implemented by this document change. | not_applicable | A1 |
| QA-A07 | task4; nine-class strategy | hung_commands | Change adds a static document, no runtime command orchestration; actual finite read/QA commands returned without timeout. | not_applicable | A1 |
| QA-A08 | task4; nine-class strategy | flaky_tests | No runtime tests or nondeterministic feature added; single deterministic data audit is not claimed as product tests. | not_applicable | A1 |
| QA-A09 | task4; nine-class strategy | repeated_interruptions | No interrupt/recovery state machine exists in the static document scope. | not_applicable | A1 |

| id | kind | description | path |
|---|---|---|---|
| A1 | independent-command-receipt-and-read-review | R1–R4 raw results and independent C01–C13 review | C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/.omo/evidence/prototype/wave-a/task-4/adversarial-review.json |
| A2 | candidate-markdown | Full 158-line EVD031; SHA256 verified in R2 | C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/docs/evidence/EVD-031.md |
| A3 | source-contract | Baseline, DES035, component header and two params inspected; key hashes in R2 | C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/docs/design/DES-035.md |
| A4 | tracked-source-json | Original mathematical fixture, tracked and SHA256 verified; no copy staged | C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/tests/data/dynamic-d1.json |

C01–C13 in JSON record the actual manual review of all 10 component field groups, provenance/rights, family/trial independence, and engineering/scientific/commercial status separation. R2 returned 0; R3 returned 1 with only LF→CRLF warning. Neither is a product format gate. The reported historical first whitespace exit3 has no diagnostic stdout in executor artifacts and is not independently certified. No temporary resources, source copies, downloads, services, ports or Git mutations were created by this reviewer.
