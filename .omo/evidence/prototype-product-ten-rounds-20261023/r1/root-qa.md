# R1 root manual QA

Candidate: 7040e83d4e3c051909149270b37b0d22395a4a9d; product tree 0cb2b6aa1fbea0b852218e28808a5eaf723dc046. Root ran the commands; thirteen Python/fixture file hashes were identical before/after the implementer's commit. C++ was unchanged from the actually built baseline64b096e.

| Scenario | Observation | Artifact |
|---|---|---|
| Actual validate CLI | exit0, valid study identity | happy.json |
| Actual plan twice | exit0 each, byte-identical, four cases, four rows per case, eight reserved native calls | happy.json |
| Actual invalid grade | exit2, empty stdout, out_of_domain at $.baseline.road-grade.value | failure.json |
| Malformed/duplicate/missing/null/over-budget inputs | actual subprocess cases in all18 unittest tests pass,6.533s | failure.json |
| Native recording/endpoint regression | six selected CTest cases pass,0.88s | regression.json |
| Editor diagnostics | Ruff0 diagnostics on10 implementation files after unused import removed | regression.json |

This is engineering behavior QA, not scientific validation or cross-family review. Scope ends at immutable planning; the solver execution and report workflow remains R3-R10. Native full baseline266/266 is recorded separately and not borrowed for changed code.

This evidence directory disables Git text conversion so captured artifact hashes survive checkout on other platforms. Original RED output retains its UTF-16 encoding; other JSON receipts passed explicit parsing. Source-file hashes describe the measured Windows working-copy bytes and are paired with the exact Git candidate, not asserted to equal differently normalized source checkouts.

Owned test subprocesses ended normally. Implementer no-solver-artifacts.json records the isolated negative working directory and teardown. Two ignored __pycache__ directories were retained after automatic deletion denial; root will not retry that denied operation. Existing EVD-030 and raw Mean Results remain untracked. No solver process was started by R1.

Root read the parser/planner paths and exact native domains/step counting; no correctness finding. One unused import was reported and fixed before this candidate. Task-scoped reviewer study_r1_review approved this exact candidate with no findings (code-review.md). Actual push/remote7040e83 is captured in delivery.json. Existing invalid input SHA256 was unchanged across rejection (sentinel.json). R1 is the first delivered engineering round; cross-family/scientific acceptance remains unverified.
