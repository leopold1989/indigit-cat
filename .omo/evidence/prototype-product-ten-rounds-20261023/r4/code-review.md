# R4 / REQ-039.4 scoped development review

SPEC: PASS
QUALITY: Approved
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []

Same-family development review only; **未经独立复核**. Scientific validation remains UNVALIDATED. This is neither the cross-family gate nor a scientific acceptance, and does not carry forward R3 approval or approve future rounds.

## Identity and scope

- Worktree: `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`.
- Base: `796c11692e60db8e3417eb79b1650dea9b51c133`.
- Candidate: `0daea88c9f3e3f73c03c1a470e882793be02e248`.
- Tree: `27a299414b05f109ba8e2ba007ac85bdb72db6a9`.
- Reviewed the supplied actual 21-file diff `review-796c116..0daea88.diff`, task-4 brief, REQ-039.4, implementation report, production modules/callers, both new test modules and native byte-fixture structures. Checked native model identities, CSV writers, manifest option serialization and CLI Replay output against their C++ sources.
- Direct `git rev-parse HEAD HEAD^{tree}` matched the candidate/tree. Direct `git status --short` showed only modified `.omo/notepads/prototype-product-ten-rounds-20261023.md`, modified `.omo/plans/prototype-product-ten-rounds-20261023.md`, and untracked `docs/evidence/EVD-030.md`. These are excluded, preserved owner/user work, not reviewed product changes.
- Independently hashed all 23 entries in `source-hashes.json`: all matched current bytes, including 21 product/test/doc files, the native executable and R3 build receipt. Native source is separately identified as `64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`; Python HEAD is not its compilation provenance.

## Findings by severity

- CRITICAL: none established.
- HIGH: none established.
- MEDIUM: none established.
- LOW: none requiring action.

## Spec compliance

The index binds definition, reconstructed plan, execution/start/build metadata and native records. Default inspect is read-only and does not dereference archived external build/source/solver locations. Explicit sealing rechecks freshness and uses exclusive, synced publication. Hash and semantic checks remain distinct from numerical reproduction.

The native boundary checks exact supported identity, option/default sets, duplicate options, ordered columns, required finite cells, row/time-grid/endpoint and coordinate/configuration preambles. Seven EV engine/gear cells remain truly empty. Missing or invalid records do not yield invented zero metrics; applicable accepted-prefix metrics are partial, while capability-inapplicable metrics remain null with an explanation and CSV binding where available. Metrics retain actual column, row, SI unit, endpoint, reduction and frame. Legacy work and extended delivered-wheel work are separate and do not claim fuel, SOC or battery energy.

Replay explicitly selects a matching trusted solver, invokes only the native replay interface, and checks the unique native output together with process status and exit code. Numerical tolerance remains 1e-6. Per-study exclusive ownership and synced pre-launch markers consume full reserved slots even if execution never starts or no result is published. Existing markers are counted without refund. Storage errors, interruption and ambiguous state fail closed. Process supervision is reused from R3; scratch belongs to the attempt and nonempty cleanup cannot be reported as reproduced. Original execution/CSV/manifest files are not overwritten.

No C++ physics change, threshold relaxation, new source kind, third-party runtime dependency, network runtime or outreach was introduced. Targets/frontiers/reports remain outside this round.

## Quality and test relevance

The `programming` and `remove-ai-slops` skill-perspective checks ran after loading their instructions (including the Python guidance). Applied to production and tests: no deletion-only or prompt-text tests, tautological checks, implementation-constant-only oracle, untyped escape hatch or unnecessary production extraction was identified that warrants a finding. Frozen typed result records, narrow boundary errors, argparse/json/unittest and stdlib follow the task constraints. Parsing is justified here by the actual archive-integrity/native-contract goal. Exact contract constants are deliberate versioned native compatibility checks, not a second physics implementation.

Native fixture records and mutation-based tests provide meaningful oracles. Replay process mocks exercise failure ownership/accounting, not physics; they are correctly distinguished from real native evidence. Tests cover refreshed-hash semantic corruption, wrong frame, schema/options, missing/whitespace cells, EV zeros, partial/missing output, portability, stale sealing, bounded metadata, replay contradiction, timeout, lock conflict, missing results, storage failures and deadline exhaustion. Crash/lock tests are focused fault injection, not proof against hostile races or filesystem power loss.

## Evidence inspected

Paths below are relative to this report directory unless otherwise stated.

- `verification.json`: 69/69 unittest tests, exit 0; ruff exit 0; programming audit exit 0 over 33 files. This suite preceded removal of one trailing blank line in `native_contracts.py`; it is not labeled a postcommit suite. No redundant suite was rerun by this reviewer.
- `inspect-semantic-red.json`, `coordinate-frame-red.json`, `metric-binding-red.json`: recorded meaningful failures before their fixes. `replay-red.json` records missing replay implementation. The initial setup failure is not treated as behavioral RED.
- `root-qa.md` and `root-qa.json`: committed CLI run/inspect/replay and help succeed; nonexistent study exits 1; exhausted replay exits 2. Independently compared recorded snapshots: inspect leaves all 29 original files unchanged, replay retains those originals, and the exhausted request leaves all 47 file snapshots unchanged. This is a file-byte assertion, not a claim that no lock directory was created on rejection.
- Root's separate CSV calculation contains 28 matching native metric/value/row/hash checks. Four committed legacy flat/grade replay outcomes have zero normalized difference, exit 0 and reaped=true.
- Root's fresh numeric mutation changes only final `speed_x_m_s` by +0.5 and refreshes manifest byte/hash fields. Inspect remains complete, but actual native replay returns mismatch/exit 1, normalized difference 0.933065, worst column `speed_x_m_s`, tolerance 1e-6. The other three attempts reproduce and all are reaped. This specifically demonstrates numerical evidence beyond byte hashes.
- `root-failed-inspect.json`: original extended ICE/EV failures remain incomplete/exit 1. Missing-manifest cases have no verified row/endpoint metrics; they are not represented as plausible accepted prefixes.
- `root-native-regression.json`: 9/9 targeted native tests passed on the unchanged baseline binary in 5.82 seconds. This is not a fresh C++ build or a full 266-test claim.

## Residual and cannot-verify coverage

- Earlier extended ICE/EV coast native replay evidence predates the final stricter metadata/frame/binding checks. Final extended inspect and the 69-test suite cover those changes, while postcommit actual replay evidence covers legacy positive and numerical-negative cases. No final-candidate extended native replay is claimed here.
- Original extended acceleration StepExhaustion is unresolved. Coast fixtures demonstrate schema compatibility and are not a fix, diagnosis or validation of that failed input.
- Archive checks are not signed provenance or re-authentication of the old build supply chain. Replay trusts the explicitly selected hash-matching executable; this is not a hostile-program sandbox.
- Byte budgets are detection-and-stop limits, not hard disk quotas. Persistent accounting covers the retained study tree, not administrator deletion/copying, power-loss rollback or automatic crash recovery. Interrupted locks require deliberate operator handling.
- Windows evidence does not establish all-platform behavior, maximum-size 200-case native execution, scientific precision or independent cross-family approval.

## Reviewer actions and routing

Only read-only source/evidence inspection and hashing were performed; no new test/solver run, mutation probe, product edit, nested delegation, commit or cleanup. Existing root proof directories were not changed. Shell inspection used the available OMO Git Bash route after discovery. The required read-only `omo-agent-toolkit ulw-loop status --json` lookup returned command-not-found; no task-worktree loop was created/reset. Root owns main-checkout loop state. This task-local report is the handoff, with `REQ-039.4-code-review.md` as a reviewer-routing pointer in the same evidence scope.
