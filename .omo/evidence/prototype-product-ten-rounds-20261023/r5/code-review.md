# R5 / REQ-039.5 scoped development review

SPEC: PASS
QUALITY: Approved
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []

Same-family development review only: **未经独立复核**. Scientific validation remains UNVALIDATED. This fresh R5 verdict does not inherit R4 approval or constitute an independent/scientific gate.

## Exact candidate and scope

- Worktree: `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`.
- Base: `4b647e26548555fb88c2394dfa54e30fdd9c7002`.
- Candidate: `79275ea9a819e598edafbdeed593521316538438`.
- Tree: `6f217a7adbc278e470d9c5cc923d6d52b5a0a823`.
- Direct HEAD/tree checks matched. Actual base-to-candidate diff is five files, 453 additions / 3 deletions: targets.py, target_types.py, cli.py, README.md and test_targets.py.
- Actual `git status --short`: modified `.omo/notepads/prototype-product-ten-rounds-20261023.md`; untracked `docs/evidence/EVD-030.md`. Both are excluded owner/user work and were left unchanged.
- Read task-5-brief.md completely, REQ-039.5, the entire actual five-file diff, implementation report and raw root/final evidence. Checked the inherited metric registry and target parser for exact units, finite thresholds and fixed reduction semantics.

## Findings by severity

- CRITICAL: none established.
- HIGH: none established.
- MEDIUM: none established.
- LOW: none requiring action.

## Spec review

`targets.evaluate_study` is the archive-facing entry point. It reloads the definition, invokes current-record inspection instead of reading cached indexes, checks study identity, and checks definition bytes again before returning. Post-run target edits therefore cannot silently become the declared input for an existing run. The result binds definition/execution artifacts and the freshly computed index hash. The pure typed-record helpers are internal composition/test seams, not untrusted archive inputs.

Target evaluation uses the registry's exact SI units and fixed last-sample/sample-maximum reduction. Operators are inclusive direct comparisons with no epsilon, conversion or threshold adjustment. Each target is evaluated only for its declared scenario IDs, with native metric evidence retained. No cross-scenario numeric reduction is inferred.

Complete valid records with completed execution may produce pass/fail. Missing, invalid, partial or failed records stay unknown even when prefix evidence exists. Capability-inapplicable is taken from the genuine metric capability state only after the complete-record condition; it is not an exception fallback. Required unknown/fail/inapplicable all prevent feasibility. Optional failures remain visible without overriding required passes. No targets and optional-only sets are explicitly not_assessed/false, avoiding vacuous success.

Candidate aggregation lists its case/scenario scope and conservatively requires every scenario to be assessed and feasible. This matches the brief's ruling. R6 must use the appropriate per-case feasibility for same-scenario comparison, not this full-scenario aggregate as a global candidate filter.

CLI output is checked against the existing 16 MiB metadata bound before printing. The new branch has no solver/process invocation, ledger mutation, network call or file publication. Integrity, numerical reproduction and science are separate; target success does not upgrade not_checked or unvalidated. Existing CLI modes and frozen scientific thresholds are unchanged.

## Quality and skill-perspective review

Consulted the complete `programming` and `remove-ai-slops` instructions and Python reference, recovering truncated portions. Applied their production/test perspectives without running cleanup or delegation. The explicit repository stdlib mandate takes precedence over default third-party tooling recommendations.

No actionable violation of either perspective was identified. The implementation uses typed frozen/slotted records and exhaustive metric/operator matches, reuses existing parsing and inspection, and introduces no generic framework or speculative abstraction. Metric unit/method checks protect the interface between frozen targets and inspected metric evidence rather than reparsing arbitrary data in the calculation layer. Module responsibilities remain small and scoped.

Tests exercise actual decisions and CLI behavior: inclusive boundaries, numerical failure, partial/missing/invalid/failed records, real EV capability, absence of required targets, optional failure, scenario isolation, current-record/cache behavior, post-run target edits and structured input diagnostics. The native fixture provides input values for comparator tests rather than deriving expected verdicts from the evaluator. No deletion-only tests, prompt/prose pins, tautologies or production-constant-only oracle were found. TemporaryDirectory ownership is explicit; no new production resource ownership is introduced.

## Evidence inspected and independently checked

All paths below are relative to this report directory.

- `source-hashes.json`: independently hashed all 11 listed source/tool/evidence files; every hash matched. All five product hashes also match `final-verification.json` and `final-cli.json`; their recorded tested-source hash strings are equal. No post-test product edit is being assumed away.
- `final-verification.json`: targeted 15/15 in 3.853 seconds; full 84/84 in 29.486 seconds; Ruff and the 36-file programming audit exit 0. Inspected actual check outputs, not just the implementation summary. No suite was rerun by this reviewer.
- `final-cli.json`: final-byte happy 0, missing-output 1, bad-input 2, help 0. `cli-path-red.json` shows the missing-definition diagnostic failing with path `$` before the dedicated fix; the final test checks the actual input path.
- `root-qa.md`, `root-qa.json`, `root-evaluate-result.json`: committed four-case native study has required pass/feasible, required fail/infeasible, optional-only pass/not_assessed and real missing-capability inapplicable/infeasible. Whole evaluation exits 1. Root's independent CSV comparisons preserve value, zero-based row and hash, including explicit null capability evidence.
- `root-missing-result.json`: withholding one owned-copy CSV changes the corresponding required target to unknown/null and leaves the other scenario verdicts intact. Exit 1; original study is preserved.
- `root-happy-result.json`: real complete extended-EV coast records yield required pass plus optional fail/inapplicable for all four cases; all cases remain feasible and CLI exits 0. This confirms optional-result semantics on real data, not a mocked capability error.
- Independently compared `root-qa.json` before/after snapshots: the three study trees are exactly equal, each with 29 files and 5 directories. Recorded root native processes are completed/reaped and replay slots remain unconsumed. Evaluate has no new native launch path.
- Initial incorrect test-oracle expectations and the root checker's `row_index` to `row` correction are retained and explicitly separated from product failures. They are not counted as regression evidence. A reviewer summary command also initially assumed every snapshot field was a collection; it failed on the boolean `unchanged` field, was corrected, and made no file changes.

## Limits and handoff

- This is a read-only development review of the fixed candidate. No new tests, solver runs, product edits, historical evidence mutations, nested agents, commits or pushes were performed.
- Helpers consume trusted typed records; this review does not claim protection against an adversary fabricating arbitrary in-memory CaseRecord objects or coherently replacing an entire unsigned archive.
- Maximum-scale 200-case/64-target native work and the maximum-output boundary were not exercised by the supplied real CLI evidence. The bounded inputs and explicit output rejection remain code-reviewed, not load-tested claims.
- No new C++ build, CTest or native replay is claimed for R5. Original extended StepExhaustion remains unresolved. Numerical reproduction is not_checked; teaching thresholds are assumed engineering exercises, not scientific acceptance criteria or manufacturing guarantees.
- basedpyright/JSON LSP and a dedicated security scan were not run; no tool was installed. Security assessment here is source review of the small no-network/no-process read-only extension and inspected behavioral evidence.
- Root owns the main-checkout loop. The reviewer route previously established that the short loop-status command is unavailable; no loop was created, reset or mutated. This report is the task-local handoff artifact.
