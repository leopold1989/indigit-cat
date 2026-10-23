# R3 revision-1 scoped re-review

SPEC: PASS.
QUALITY: Approved.
R3-H1: CLOSED for this candidate.
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []

Candidate: 35781b63a63b335ec9294fa0dc137ee0bbbd5a7b.
Tree: 6d86549ceed8882a0a6d74889ba72c25c9d09989.
Base: 0de9de85637679a74f50f8959c6023d80fbe9bd4.
Date: 2026-10-23.
Same-family development review only: 未经独立复核. Scientific state remains UNVALIDATED.

## Disposition and strengths

R3-H1 is fixed. tools/design_study/build_receipt.py:29 adds a frozen OriginalInvocation carrying argv, resolved result path and optional original hash. At :159 the parser requires the original result reference, resolves it relative to the invocation record directory and rejects anchored/escaping paths. At :183 each supplied phase result must match that original resolved path; an available original hash is checked before successful result contents are inspected.

This directly closes the previous demonstrated configure-result-for-build substitution. README.md:61 documents the path convention and optional historical hash without pretending current measurements are historical attestations. The existing source-root/installed-copy behavior remains covered and its production checks were not changed.

tests/design_study/test_build_receipt.py:89 exercises swapped result, missing original association and wrong original hash through run_study, with no output directory and a guarded solver entry. The real fixture has distinct configure/build result files and bytes, so these are meaningful negative tests. The approved test-only split retains the original Git/source-root/installed-copy assertions and reuses its fixture rather than discarding coverage.

## Findings by severity

CRITICAL: None.
HIGH: None remaining; R3-H1 closed.
MEDIUM: None.
LOW: None.

## Evidence reviewed

Read task-3-revision-1-brief.md, task-3-revision-1-report.md and the entire review-0de9de8..35781b6.diff. This is a review of the fix and directly affected boundaries using the original R3 review context, not a new whole-project review.

All evidence below is under .omo/evidence/prototype-product-ten-rounds-20261023/r3/revision-1/.

- red.json: all three intended defect subcases fail on the pre-fix implementation at the unexpected-solver-launch guard. These are behavioral failures, not missing imports.
- targeted.json: three receipt tests pass, exit 0.
- full-python.json: 48 tests pass in 10.883 s, exit 0.
- audit.json: programming audit reports no violations in three files; Ruff passes.
- source-final.json: independently compared all four current file SHA256 values with the recorded final hashes; all match.
- root-qa.md/json: committed CLI happy path exits 0 with four native invocations; inspected all four case receipts, completed/exit 0/reaped true.
- root-qa.json: swapped build result exits 2, invalid_input at $.commands.result, empty stdout; rejected_output_exists is false.
- root-qa.json: existing output exits 1; independently compared all 29 before/after file records, identical.
- The three tested production/document bytes and existing execution-test bytes match the earlier verification records. The new test file differs only by removal of one trailing LF; root recorded cryptographic reconstruction of its prior bytes and explicitly preserved the historical receipt. Current committed behavior also has independent real CLI proof. No unreported post-test logic change is inferred.

No tests were rerun: existing artifact-backed negative and positive coverage answered the original reproduction and the directly affected boundary checks. Unchanged native 266/266 and format results remain historical baseline evidence, not a fresh native build claim.

## Skill-perspective check

Applied the already loaded programming skill, Python README and remove-ai-slops skill. The explicit stdlib-only requirement overrides third-party defaults.

No substantive violation of either perspective was found in this revision. The new boundary parsing is required by R3-H1, not unnecessary data normalization. The typed original-invocation record carries a real semantic relationship. No untyped escape hatch, needless production abstraction, deletion-only test, prose pin, tautology or implementation-constant-only test was introduced. Tests protect result association and pre-execution rejection; moved tests preserve their observable assertions.

## Worktree, limitations and report handling

Actual git status --short --untracked-files=all before report edits:

```text
 M .omo/notepads/prototype-product-ten-rounds-20261023.md
?? docs/evidence/EVD-030.md
```

Notepad: .omo/notepads/prototype-product-ten-rounds-20261023.md. Both existing changes were untouched. No product edits, nested delegation, loop changes or broad suite reruns occurred.

Per controller authorization, only the historical r3/code-review.md extra blank line at EOF was removed; its original rejection, evidence and meaning are retained. This new report records the revised verdict without rewriting history.

Strict type checking is NOT-RUN. Result-path escape rejection is inspected in code, not separately fault-injected by this reviewer. Build association remains unsigned operator evidence; when the original record has no result hash, no historical hash is invented. R4 recording integrity/replay, portable archive verification and cross-family/scientific gates remain unverified. The original trusted single-process and measured storage-limit boundaries still apply.
