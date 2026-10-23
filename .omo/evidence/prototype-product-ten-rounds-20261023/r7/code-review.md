# R7 / REQ-039.7 scoped development review

SPEC: PASS
QUALITY: Approved
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []

Same-family development review only: **未经独立复核**. Scientific validation remains UNVALIDATED. This fresh R7 conclusion does not inherit any previous round's approval and is not a cross-family/scientific gate.

## Candidate and reviewed scope

- Worktree: `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`.
- Base: `7a1b458a34bdca8f9358cf0ed8aad65f35e4b5c7`.
- Candidate: `f0ad9d4c0c6a9fa8acc10f382a5d7205c1b73496`.
- Tree: `6c0e16f09826fac999a8da6b9f637b7183647d74`.
- Direct HEAD/tree checks matched. Reviewed the complete actual 14-file diff, 1224 additions / 5 deletions, including the fixture, tests and documentation. Recovered the truncated definition-test/documentation portion separately. `git diff --check` for this range exited 0.
- Read the complete task-7 brief, REQ-039.7 and task-7-report.md; verified its copy at r7/implementer-report.md has identical bytes. Inspected current code and raw final/root receipts.
- Actual `git status --short`: modified `.omo/notepads/prototype-product-ten-rounds-20261023.md`; untracked `docs/evidence/EVD-030.md`. These are excluded owner/user changes, preserved without modification.

## Findings by severity

- CRITICAL: none established.
- HIGH: none established.
- MEDIUM: none established.
- LOW: none requiring action.

## SPEC review

The new optional declaration freezes group, parameter, metric, explicit baseline level and complete family/level-to-candidate relationships before execution. Levels/families/declarations are bounded; duplicate, missing, extra and unknown references reject. Every group candidate is mapped exactly once. Planning validates within-family one-factor invariance after scenario expansion, while distinct families may retain their own design differences. Selection requires one frozen declaration, with an explicit ID to resolve ambiguity; it does not infer a baseline from order, names or the baseline parameter vector.

Absent declarations do not inject canonical fields. Existing case-ID construction is unchanged, and the backward-identity regression fixes historical study/case identities. New declarations participate in study identity. Planning still accounts for every predeclared candidate/scenario and its run/replay budget; analysis adds no solver calls or implicit points.

Archive analysis uses a fresh inspected index, reconstructs options from the same frozen definition and obtains metric evidence and R5 feasibility from the same records. It binds definition/plan/execution artifacts and the index hash, then checks definition bytes again. It does not read cached sensitivity results or execute archived commands. Declared sample lineage retains family, level, candidate, case, parameter value/unit, native metric row/column/hash, endpoint and record/execution status.

Local response is explicitly dimensioned finite-point arithmetic. Each point uses its own declared family's baseline and actual delta, so shared level labels do not imply equal perturbations. Zero perturbation, unavailable records and incompatible metric/endpoint evidence cannot produce a usable quotient. Input difference, output difference and quotient are separately checked for nonfinite results; the offending derived value is null with a reason. No epsilon denominator, clipping, confidence interval or relative percentage is invented. Complete nonfeasible records may provide a local response without being promoted to feasible ranking evidence.

Ranking compares the same matched families at the same scenario across declared levels, using only the frozen objective direction. Strict reversal requires both opposite strict orders. Exact ties, tie_changed and unchanged are separate; missing direction, incomplete/nonfeasible matching or incompatible evidence are undetermined. A nonmonotone single response or opposite orders in different scenarios is not counted as a family reversal. Numerical robustness remains independently undetermined, including when exact recorded differences are smaller than 1e-6.

Each level's front reuses R6 compatibility/exclusions and same-record feasibility. Case IDs are mapped back to family IDs before comparing membership, preventing a false change merely because level-specific candidate IDs differ. Local responses, ranking and feasible fronts remain separate outputs; incomplete analysis is non-successful but preserves available evidence.

The CLI has bounded JSON output and clear success/undetermined/admission exits. It introduces no write, network or native process path. Frozen SI/source/scientific contracts and existing CLI modes remain intact.

## QUALITY and skill-perspective review

Applied the loaded and consulted `programming`/Python and `remove-ai-slops` instructions to production and tests. Repository stdlib/argparse/json/unittest constraints take precedence over default third-party recommendations. No actionable violation of either perspective was identified.

Modules separate declaration parsing, frozen schemas, response arithmetic, ranking and orchestration; there is no generic framework or speculative abstraction. Typed immutable records and narrow errors follow existing patterns. Boundary parsing and lineage checks serve the declared input/integrity contract. Internal typed helpers are not exposed as archive-deserialization bypasses.

Tests distinguish crossing families, ties and tie transitions, different perturbation magnitudes, nonmonotone response, failed/missing/partial points, nonfeasible-but-complete response, overflow and tiny nonzero denominators, absent direction, incompatible endpoints, scenario isolation and selector ambiguity. The hand-authored crossing oracle is independent of native physics and correctly labeled. Historical identity pins are necessary compatibility assertions, not production-constant mirrors. No prompt/prose pins, deletion-only tests or tautological behavior oracles were found. Test resources are owned TemporaryDirectories; no new production resource lifecycle is introduced.

## Evidence inspected and verified

Paths below are relative to this report directory unless stated otherwise.

- Independently recomputed all 31 `source-hashes.json` entries: all matched. Final verification and final CLI contain identical 14-file source hash maps. The implementation report copies also match exactly.
- `final-verification.json`: targeted 19/19 in 2.664 seconds, full 117/117 in 37.749 seconds, Ruff exit 0 and programming audit exit 0 over 47 files. Read actual check outputs; did not rerun passing suites.
- `tie-cli-red.json`: actual pre-fix failures show missing CLI/help and tie-to-strict transition incorrectly labeled unchanged. Final tests exercise corrected behavior. Initial missing-function/schema RED is not represented as a numerical-solver regression.
- `final-cli.json`: final-byte native happy exit 0, missing CSV exit 1, post-run changed declaration exit 2, missing definition exit 2, help exit 0. The declaration mutation was on an owned copy, not a historical source archive.
- `root-happy-result.json`: committed legacy analysis reports four available dimensioned responses and unchanged matched-family order/front membership. The explicit baseline level is `reference`, listed after low/high, which supports that no middle-position heuristic is used.
- `root-missing-result.json`: missing low_drag baseline makes its two quotients unavailable/null, while the other family's two responses remain available. Ranking/frontier are undetermined and CLI exits 1. Original study is preserved.
- Inspected both the independent Node command and its raw result in `root-native-oracle-final.json`. It uses frozen definition/plan and actual native CSV columns/last rows, not product arithmetic/ranking functions. Eleven present observations plus one explicit missing observation, eight response states (six finite/two unavailable), and three positive level fronts/orders agree. All six original native children are completed/reaped, and six replay slots/60 seconds remain reserved.
- The root oracle initially treated metadata as the header, failed, and was corrected to skip native `#` preamble lines. This is retained as a checker error, not a product failure or fabricated regression.
- Independently compared snapshots in `root-qa.json`: both trees retain 41 files/7 directories across repeat analysis; the original tree's files/directories also match its pre-analysis snapshot. No historical proof directory was mutated by this review.

## Residual limits and handoff

- No native ranking reversal was observed. Native legacy and EV examples establish recorded local arithmetic/order; the crossing test establishes the ranking algorithm separately. Tiny exact differences do not establish numerical or physical significance.
- Maximum 200-case/20-declaration and 16 MiB output stress were not run. Bounds are code-reviewed, not maximum-scale certification. No cross-platform robustness claim is made.
- No new C++ build, CTest or native replay is claimed for R7. The native baseline source remains separately identified; original extended acceleration StepExhaustion is unresolved. Coast success does not fix it.
- Typed helper inputs are trusted composition objects. This review does not claim resistance to arbitrary fabricated in-memory records or external authenticity of a coherently replaced unsigned archive.
- No basedpyright/JSON LSP or dedicated security scan was run or installed. Security review is limited to inspected read-only, no-network/no-process behavior and supplied execution evidence.
- Reviewer actions were read-only source/evidence inspection and hashing, plus this report. No additional solver/test runs, product edits, nested agents, commits, pushes, cleanup or loop-state changes. Root owns loop/state/delivery.
- Scientific unvalidated, numerical reproduction not_checked, numerical robustness undetermined and independent review unverified remain separate. This approval covers development compliance only.
