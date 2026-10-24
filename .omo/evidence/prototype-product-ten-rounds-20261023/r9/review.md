# Task 9 review

## Spec Compliance

- SPEC PASS — REQ-039.9 and the approved Task 9 continuation are satisfied within the trusted-local-storage contract.
- QUALITY Approved; recommendation APPROVE; codeQualityStatus CLEAR; blockers: none.
- Same-family supplementary engineering review only: 未经独立复核. Scientific status remains UNVALIDATED; this does not close independent-family, legal, scientific or commercial acceptance.
- Base `93de684ff03b5788e797e249d480dc53bae16b18`; candidate `fcbf4c0721ecf09f78083a8f0fafc4067a7fb9d1`; tree `6d067ac76330cc19b644111241b382e6c45bea8b`.
- Reviewed all 1,530 lines of `review-93de684..fcbf4c0.diff` once in four bounded segments through EOF: both commits, 21 files, 1263 additions/7 deletions. Diff-package SHA256: `0b8e3100b495e880cd47f4c96611f7722a5665d8da97427ea8a9c9707f873b90`.
- Final source aggregate: `825dee9553b2acb362619d78ed7552ddab5fe1078a38ff7382939d9ceef25a94`. Independently recomputed each of the 21 current file hashes: all match `r9/source-binding.json`. That receipt records the exact commit/tree and empty `git status --short`; per the bounded reviewer prompt, Git commands were not repeated. No product, index, HEAD, branch or other evidence was edited.

## Strengths and requirement checks

- `tools/design_study/bundle_rights.py:16` and `:44`: strict explicit operator grants bind every source path, byte count and hash, with no omissions/extras; source kind cannot substitute for redistribution basis. Metadata permission is separately required. `bundle_types.py:66` labels the result operator-declared rather than legally attested.
- `bundle_inventory.py:36`: required study and per-case artifacts are checked, unknown files/directories reject instead of being silently omitted, reports must equal the current verified renderer, and indexes/replay receipts retain content identities. Missing planned CSV/manifest cannot become a complete package. No solver binary, generic raw-data copy or CAD capability was introduced.
- `paths.py:32`, `:46`, `:66`: root and ancestors are checked before resolution; descendant reparse/symlink/special entries, traversal, device/stream forms and case/NFC aliases reject. Tree/file/path bounds are explicit. `bundle.py:58` counts generated rights, reconstruction and manifest bytes against the frozen total budget before creating output.
- `bundle.py:23`, `:38`: exclusive new destination, bounded copy with hash/length verification, flush/fsync, post-copy source/rights comparison and final verification. Expected failures clean only the newly owned destination; existing output is never admitted. No arbitrary parent creation or silently accepted partial copy.
- `bundle_verify.py:38`: exact tree membership, file bytes, rights, reconstruction, identity and replay accounting are rechecked without execution. `bundle_archive.py:63` validates archived build structure while retaining historical paths as inert text; it does not recreate the original build or activate its tools.
- `bundle_replay.py:34`: retained markers determine consumed slots; result and historical argv associations are checked; empty lock/scratch directories remain part of the manifest directory inventory. Old sealed manifests correctly reject after replay, and repackaging requires new current grants without refunding markers. `bundle_inventory.py:43` excludes only the complete known wrapper triplet for explicit repackaging.
- `process.py:39`: the authorized lifecycle fix tolerates only a genuinely disappeared enumerated entry, not permission errors, extant over-limit CSVs or reparse points. `replay.py:61`: zero bytes no longer means empty directory; retained scratch or cleanup I/O failure produces UNKNOWN and persists a diagnostic result rather than losing the result or claiming reproduction. No recursive scratch deletion or budget refund was added.
- `cli.py:66` and README R9 section: explicit bundle/verify interfaces, external Python/tool/solver requirements, retained budgets, no-overwrite behavior, legal/scientific limits and post-replay resealing workflow agree with implementation.

## Issues

### CRITICAL / Critical (must fix)

None.

### HIGH / Important (should fix)

None.

### MEDIUM

None.

### LOW / Minor

None requiring a change for this task. The implementer handoff's “commit none / root final QA pending” is explicitly a pre-integration handoff, not the final candidate identity; use source-binding and root final receipts for delivery.

## Quality and test relevance

Consulted the retained `programming`/Python and `remove-ai-slops` skill perspectives. The project's Python 3.12.6 stdlib, argparse/json/unittest requirements override generic package defaults. No third-party prerequisite was installed or inferred. Review-only mode did not activate cleanup/delegation instructions.

The module split follows concrete responsibilities: path admission/tree bounds, rights, archive structures, replay accounting, inventory, publication and verification. Frozen typed records and narrow I/O/input catches are appropriate. Boundary parsing is necessary for the newly admitted package data; no redundant physics implementation, speculative framework or untyped public escape hatch was introduced. No material violation of either skill perspective found.

Tests exercise observable publication, preservation, byte tampering across included artifacts, missing/denied/stale rights, real Windows junction admission, portable reads, metadata budgets, interrupted/exhausted replay and source/copy faults. They are not deletion-only, prompt-prose or constant-mirroring tests. Lifecycle fakes are explicitly not native proof; the real subprocess test and actual root replay receipts complement the deterministic fault seams. No broader test rerun was needed or performed.

## Named checks outside the diff

- Risk: moved packages could reset or misassociate durable replay slots. Read `replay_ledger.py:18` only for this interface: contiguous numbered entries and each marker's case/index/execution/solver/CSV/manifest/wall charge are checked independently of historical filesystem locations; missing/incomplete marker data fails closed.
- Risk: the new archive path could invoke live build checks or historical executables via its unchanged reader. Read `execution_evidence.py:111` and its local helpers: archived identities and planned associations are checked from package bytes; historical argv/environment/path strings are compared as data, not executed or opened. Existing wider inspection/snapshot behavior was not re-reviewed as a whole new round; Task 9's explicit execution tripwire and moved-bundle evidence cover the integration.
- No changed file was reread outside the complete diff; no broad repository crawl, new probes, solver runs or browser action.

## QA evidence audit

Evidence paths below are relative to `.omo/evidence/prototype-product-ten-rounds-20261023/r9/` unless stated otherwise.

- `final-verification-1/full-python.json`: actual Python stdout/stderr and exit0, 180 tests in 128.652 seconds, OK. `receipt.json` source bindings and cleanup retained. Its receipt SHA256 matches `source-binding.json`. This supersedes the historical 176-test candidate, not its historical failures.
- Implementer `C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-implementer.Vt0Jc3/revision-1-verification.json`: deterministic revision RED records four tests with one failure/two errors; final focused GREEN records 31 tests/OK. Ruff exit0, 76-file programming audit exit0 and diff-check exit0. No unexpected final warning was observed; earlier failures remain evidence rather than being relabelled passes.
- `root-cli-attempt-2/receipt.json`: inspected all 44 command labels, exit codes and timeout flags and all 186 check verdicts; no failed check. ICE/EV moved pure verification ran with empty PATH; repeated output, missing/tampered content, invalid grants/path aliases, old seal and exhausted/interrupted replay reject. Three actual junction scenarios reject and junction cleanup is recorded. Existing-output refusal is exit1; input/rights/integrity refusals exit2.
- The same receipt contains 12 actual native replay attempts: each exit0/reaped=true, reproduced, matching hash/structure, four rows and max normalized difference 0 at tolerance 1e-6. Each study consumes six slots with zero remaining. This is numerical reproduction of those small retained studies using the historical matching solver, not a current native rebuild or physical validation. Repackaging/lock-preservation checks do not manufacture new slots.
- `browser-attempt-3/receipt.json`: 44 captures, 226 checks, all pass, no runtime errors; profile removed/browser closed. Mobile emulation, DPR/touch, desktop themes, section navigation, disclosure and local source-link transport are recorded. `manual-qa.md` lists exactly 28 manually opened PNGs; the other 16 are not called manually inspected. Reviewer audited these receipts, not a new personal pixel/browser pass.
- `root-cli-attempt-1` retains the real WinError145 failure. The authorized deterministic fixes address two mechanisms without claiming the original race's exact timing was captured. Failed browser attempts remain harness failures, not silently substituted product success.

## Cannot verify / deliberately excluded

- Legal redistribution authority remains an explicit operator assertion, not independent permission verification or generic secret detection. Hashes are not signatures, rollback protection or proof against an administrator rewriting all evidence.
- Trusted local storage is not an adversarial concurrent-filesystem sandbox or OS-enforced disk quota. Hard crash/power-loss transactions and maximum-scale performance are not established by these receipts.
- R10 clean installation/fresh native build/CTest and final delivery workflow are outside Task 9. Pure verify does not execute replay; replay requires the explicitly matching external binary/runtime and changes the static seal. Current-renderer report equality is intentional; arbitrary historical renderer migration is not supplied.
- Physical mobile devices, Safari, screen readers, print/PDF and browser zoom remain untested. No new UI design was introduced; R8 visual approval is not being reissued.
- Independent cross-family review, scientific accuracy/calibration, manufacturer-data claims and commercial approval remain unverified. No PRD/acceptance threshold was changed.

## Assessment

Task quality: Approved. The implementation binds authorized portable bytes and retained replay state, validates without activating historical paths, and limits publication/cleanup to the owned new tree. Final source-bound regression and real moved-study evidence support Task 9 engineering approval; no blockers were located.
