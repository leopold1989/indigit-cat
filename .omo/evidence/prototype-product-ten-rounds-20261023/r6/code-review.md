# R6 / REQ-039.6 scoped development review

SPEC: PASS
QUALITY: Approved
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []

Same-family development review only: **未经独立复核**. Scientific validation remains UNVALIDATED. This is a fresh R6 verdict, not an inherited approval or a cross-family/scientific gate.

## Identity and scope

- Worktree: `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`.
- Base: `2073e795a71b8aa7a63e7ce016fc2cef4c229c5a`.
- Candidate: `854ee422b494016b048168f330650538bef45293`.
- Tree: `82fbb2b424be8b7b5cca6753fdf3fb5891d2a938`.
- Direct HEAD/tree checks matched. Reviewed the entire actual five-file diff: comparison.py, comparison_types.py, cli.py, README.md and test_comparison.py; 532 additions / 7 deletions.
- Read the complete task-6 brief, including same-snapshot and whole-group incompatibility rulings, REQ-039.6, implementation report, root QA and raw evidence.
- Actual `git status --short` showed modified `.omo/notepads/prototype-product-ten-rounds-20261023.md` and untracked `docs/evidence/EVD-030.md`. These excluded owner/user files were not changed.

## Findings by severity

- CRITICAL: none established.
- HIGH: none established.
- MEDIUM: none established.
- LOW: none requiring action.

## Spec and correctness review

The archive entry point loads the frozen definition and obtains one current inspected index. It computes R5 per-case feasibility directly from each corresponding CaseRecord and obtains objective metrics from that same record. It neither combines independently changing inspections nor trusts cached fronts/feasibility. Definition identity and final bytes are checked, and the output binds definition/plan/execution artifacts and that index's SHA256.

Group/scenario filtering uses per-case feasibility, not the conservative all-scenario candidate aggregate. Required nonpass, missing/incomplete/failed records and unavailable/nonfinite objectives are explicit exclusions. An objective need not also be a target. No numeric sentinel or manufactured zero supplies missing evidence.

Eligible objective evidence is checked against the metric registry for unit, column, reduction and frame, plus case/hash/row/actual-endpoint lineage. Model, powertrain, model version, schema, scenario, endpoint and objective semantics are then compared across eligible points. Multiple incompatible fingerprints reject the whole comparison with an empty front and differing-field reasons; the code does not choose the first cohort as an implicit reference. Legacy work and extended wheel work remain distinct capabilities and mechanical meanings.

Dominance is correctly finite and strict: every objective is no worse in its frozen direction and at least one is strictly better. The direction match is exhaustive. Self-comparison and identical vectors do not dominate; exact ties remain. Stable sorting of group/scenario/case IDs gives deterministic entries, front and dominator lists. No epsilon, weighting, duration normalization or unstated tie preference is introduced.

No-groups, no-objectives, empty scope, no-feasible, no-comparable and incompatible outcomes are explicit and non-successful. The top-level result retains successful local comparisons even when another scenario prevents overall success. CLI output is bounded before printing, and complete integrity, numerical reproduction and scientific validation remain separate. There are no new solver/network/write paths in comparison and no C++ model or frozen threshold changes.

## Quality and skill perspectives

Applied the loaded and consulted `programming`/Python and `remove-ai-slops` instructions to this diff and its tests; the repository's stdlib mandate overrides third-party defaults. No actionable violation of either perspective was identified. Frozen/slotted typed records, narrow StudyError propagation, registry reuse and small domain-specific functions fit the existing architecture. The scope checks and evidence validation implement this round's explicit compatibility boundary rather than gratuitous normalization or data extraction.

The five hand-authored vectors independently distinguish domination, tradeoff and ties; permutation checks observable determinism. Additional tests cover nonfinite/missing/partial values, units/method/frame/column/lineage, incompatible endpoint/model/schema/powertrain, scenario isolation, absent declarations, current-record reads, post-run edits and real CLI exits. These are behavioral tests, not prose pins, deletion-only tests or implementation-constant mirrors. The no-groups mock is a focused composition branch test, not proof of real archive validity; the definition-change mock injects an actual post-inspection byte change. Temporary files are owned by TemporaryDirectory. No unnecessary abstraction, untyped escape hatch or broad exception swallowing was found.

## Inspected evidence and independent checks

Evidence paths below are relative to this report directory.

- Independently recomputed all 23 hashes in `source-hashes.json`: all matched, including the five product files, native executable, build receipt and listed evidence. Final verification and final CLI record identical five-file tested hash maps. The first reviewer summary assumed the prior round's `files` list schema and stopped with KeyError; inspection of this receipt's actual `sha256` map corrected the read-only check. No files changed.
- `final-verification.json`: targeted 14/14 in 3.871 seconds; full 98/98 in 33.131 seconds; Ruff exit 0 and programming audit exit 0 over 39 files. Read actual check outputs; no redundant suites were rerun.
- `empty-groups-red.json` records the explicit no_groups regression before its fix. Initial absent-implementation RED and the missing owned parent setup failure are not conflated with native numerical failures.
- `final-cli.json`: final-source happy exit 0, all-target-fail empty front exit 1, bad input exit 2 with actual definition path, help exit 0.
- `root-mixed-result.json`: flat retains both light/light_twin IDs and marks base dominated; uphill is no_feasible_candidates with an empty front; overall exit 1. `root-aggregate-result.json` independently shows all three global candidate aggregates false, confirming that valid flat comparisons were not incorrectly filtered by them.
- `root-missing-result.json`: the withheld light-flat CSV is explicitly excluded; the twin remains the flat front. Other scenario outcomes remain intact. `root-happy-result.json` and `root-empty-result.json` show real EV positive and all-required-fail negative comparisons, exits 0 and 1 respectively.
- Inspected the command and raw result in `root-native-oracle.json`. Its Node calculation reads frozen definitions/plan and original CSV values, derives required-target feasibility and dominance independently of product comparison code. All 7 scenario fronts and all 24 objective observations agree (23 present plus one explicit missing observation). Source/frozen-input bindings and six completed/reaped root native processes are recorded.
- Independently compared root QA before/after snapshots: all four trees match exactly, with 41/29/17/41 files and 7/5/3/7 directories. No comparison-created index or replay activity is asserted; code inspection confirms no such path.

## Residual limits and handoff

- EV coast wheel work is zero at every observed point. These native records demonstrate integration/lineage, not an observed nontrivial two-objective tradeoff. Tradeoff arithmetic is separately supported by the hand-selected points; real legacy ties are observed independently.
- Maximum 200-case/20-group and 16 MiB output stress were not exercised. The bounded quadratic finite comparison is appropriate to the frozen caps; this is not a maximum-scale performance certification.
- Typed helpers are trusted composition surfaces, not arbitrary-object or hostile archive security APIs. Unsigned archive integrity is not external supply-chain authenticity; a changed source tree after a completed read is not made immutable by this snapshot report.
- No new C++ build, CTest or native replay is claimed. Original extended StepExhaustion remains unresolved. Numerical reproduction stays not_checked; finite assumed-input membership is not global optimality, manufacturing feasibility, vehicle precision or scientific acceptance.
- No basedpyright/JSON LSP or dedicated security scan was run or installed. Security conclusions are scoped to inspected no-network/no-process/read-only source and supplied behavior evidence.
- Reviewer performed only source/evidence reads and hashing: no product edit, solver/test rerun, mutation probe, historical cleanup, nested agent, commit or push. Root retains main-checkout loop ownership; no loop state was created/reset/changed. This task-local report is the handoff artifact.
