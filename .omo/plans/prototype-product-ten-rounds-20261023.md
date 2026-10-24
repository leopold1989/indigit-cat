# Longitudinal design study: ten-round implementation plan

> For agentic workers: use subagent-driven-development, one cpp-implementer at a time. User explicitly authorized plan and execution, per-round push and verified main integration.

**Goal:** Deliver a reproducible local workflow from declared scalar design variants through existing C++ longitudinal simulation to target evaluation, trade-offs and an auditable portable report.

**Architecture:** Python 3.12.6 standard-library tooling orchestrates existing vehicle_cli, which remains the sole physical solver. Immutable typed definitions and plans cross into a bounded sequential executor; downstream analyses consume integrity-checked records, never invented physical outputs. No Qt or solver ownership change.

**Tech stack:** C++20 existing core, Python 3.12.6 stdlib, existing pinned CMake 3.31.6/MinGW 13.1/Qt 6.8.3/LLVM 23.1.3. No new mandatory dependencies.

**Spec:** [REQ-039](../../docs/requirements/REQ-039.md). Existing [REQ-038](../../docs/requirements/REQ-038.md) and the 36-task automotive-prototype plan remain outstanding in their original scope. This is not general component placement, integrated thermal/SOC or scientific validation.

## Global constraints

- Preserve C++20/SI, frozen PRD/ACCEPTANCE thresholds and existing CLI modes. Five source kinds only: official_spec, measured, calibrated, estimated, assumed. Source and validation status are independent.
- Stdlib Python takes precedence over programming-skill default third-party packages. Use typed dataclasses/enums, narrow boundary errors, argparse/json/unittest. Do not install uv/pytest/Pydantic/linters as implicit prerequisites.
- User data remains local. No shell invocation, network runtime, autonomous outreach or manufacturer CAD. Raw Mean Results is never staged.
- Complete only actual observed behavior. Same-family review is development review, not the repository's cross-family gate; record 未经独立复核 where applicable.
- Only one product-code writer. Requirements author owns REQ-039; lead owns plan/business/status. Retain EVD-030 and REQ-038 drafts unchanged until their own review.
- Each round includes failing-first behavior test, real CLI happy/failure proof, review, atomic commit and push. Plan/document commits do not count as product rounds.

## Review focus

1. Equal-looking configurations with different numeric notation or object-key order must have documented deterministic identities (R1).
2. Partial, failed, tampered or unsupported results cannot become feasible or win a frontier (R3–R6).
3. Labels, paths and schema fields are untrusted; malformed JSON, command injection, traversal and HTML injection must fail safely (R1/R3/R8/R9).
4. Comparison must preserve model, powertrain, scenario, time, units and mechanical-energy meaning (R4–R7).
5. Existing outputs, unrelated worktrees and user processes must survive cancellation, timeout and repeat invocation (R3/R9/R10).

## Source baseline and execution

Base is 64b096ecff7ff7f79b0549c781a0a4fd67de9eb5. Main was pulled ff-only. Branch: codex/prototype-product-10rounds-20261023, worktree C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat.

Pinned SDK is borrowed read-only from sibling f671/tools. Baseline build directory is build/ten-rounds-baseline. Source/SDK paths are ASCII; do not remap V:. Record explicit configure command/tool versions and actual outcomes under .omo/evidence/prototype-product-ten-rounds-20261023/.

Commands below use `PY=C:/Python312/python.exe` and `CLI=build/ten-rounds-baseline/vehicle_cli.exe`; run from worktree root with the pinned MinGW/Qt bin paths present. These variable names are explanatory; real transcripts must show resolved commands. All new files below are planned, not pre-existing evidence.

Dependency chain is R1 → R2 → R3 → R4 → R5 → R6 → R7 → R8 → R9 → R10. The same package CLI/contracts are shared, so implementations are serial; baseline build, requirement review and commercial research may proceed independently. A single native writer is a project constraint, not an invitation to dispatch ten conflicting writers.

## Schema and module decisions

R1 freezes `longitudinal-design-study-1` and documents its actual JSON in tools/design_study/README.md. Top-level fields: schema, study_id, title, model, powertrain, baseline, candidates, scenarios, comparison_groups, targets, objectives, limits. IDs are nonempty ASCII letters/digits/underscore/hyphen (max64), unique in their collection. Human labels support Unicode and are bounded. Model is legacy or extended; powertrain combustion or electric.

Parameter records contain value (finite JSON number or explicit null), unit, source, reference, range (two finite SI bounds), calibration_status. Missing required physical values reject planning; null must never become zero. Values and both endpoints must satisfy exact unit and model-option domains. JSON rejects duplicate keys, unknown fields, nonfinite numbers, booleans as numbers, excessive nesting and input over256KiB. Canonical form sorts object keys, preserves list order and documents normalization of equivalent numeric representations and negative zero.

Parameter names match existing CLI option names without leading `--`: mass-kg, wheel-radius-m, drag-area-m2, rolling-coefficient, friction-coefficient, air-density-kg-m3, initial-speed, duration, step-s, throttle, brake, wind, road-grade. All are explicit in the baseline; no wrapper-invented physical defaults. Extended nonselected defaults come from the pinned model contract and must be identified, not fabricated as official parameters. Unsupported steer/crosswind/aeromap/dynamic/prototype fields reject.

Each candidate/scenario has id, label and parameter-record overrides. Case is candidate × scenario. A field cannot be overridden by both candidate and scenario. comparison_groups declare id, candidate_ids, scenario_ids, varied_parameters; only declared candidate fields may differ within a group. Expected sample count includes initialization and the final partial step; enforce native replay row limit200000 and input/model bounds from src/simulation.cpp, include/vehicle/model_identity.hpp and src/recording_limits.hpp.

Targets use id, metric, unit, operator (`>=`/`<=`), threshold, required, scenario_ids. Objectives use metric and direction (`minimize`/`maximize`). Registry initially describes final_time_s(s), final_position_m(m), final_speed_mps(m/s), peak_speed_mps(m/s), peak_acceleration_mps2(m/s^2), and optional native mechanical/temperature metrics only when their current schema semantics are inspected. Unknown metrics/units reject; absence of actual output remains unknown. Do not infer fuel/SOC/range.

Limits are max_cases, max_invocations, case_timeout_s, total_timeout_s, max_csv_bytes, max_disk_bytes: positive, bounded by400/400/120/1800/67108864/2147483648 respectively. Candidate/scenario counts each at most20. Reserve native run plus replay invocations before execution. Resource defaults are engineering limits, never scientific tolerances. R3 must explicitly document the supported trusted native-process model and enforce the limits it advertises; no claim of arbitrary hostile-program sandboxing.

Public core interfaces: `load_definition(path: Path) -> StudyDefinition`; `make_plan(study: StudyDefinition) -> StudyPlan`; `StudyError` carries stable code, field path and reason. Domain containers are frozen typed values. JSON serialization stays at adapters. Stable IDs bind case inputs and scenario, not process timing. CLI returns0 on successful operation,2 for invalid input and1 for execution/integrity failure, with structured diagnostic JSON on stderr.

## Todos

### Task 1: Strict study definition and planning CLI

Files: create tools/design_study/{__init__,__main__,cli,definition,parameters,planning,errors}.py, tools/design_study/README.md, tests/design_study/test_definition.py and tests/design_study/fixtures/four_cases.json. Split parsing by responsibility if a file exceeds250 noncomment lines; no unrelated refactor.

Interfaces: the three public core interfaces above; `validate --input FILE` emits study identity and valid status; `plan --input FILE` emits deterministic JSON to stdout and never executes a solver. Freeze documented schema and help before implementing the later rounds.

- [x] Write assertions for exactly four expanded cases and deterministic key-order identity; malformed/duplicate/missing/null required values, nonfinite/bool, out-of-domain and over-budget cases fail with typed paths. Capture meaningful RED before implementation.
- [x] Implement immutable parser, allowlisted SI option metadata, bounded expansion and CLI. Include study/case identities, fully expanded scalar options and estimated rows/invocations in output.
- [x] Run `PY -m unittest discover -s tests/design_study -p test_definition.py -v`; real `PY -m tools.design_study validate --input tests/design_study/fixtures/four_cases.json` and `plan` twice must exit0 and yield four cases with identical identities. A supplied invalid-grade fixture must exit2 and create no solver outputs.
- [x] Review, commit `feat(study): add strict longitudinal study planning`, push branch. Evidence: .omo/evidence/prototype-product-ten-rounds-20261023/r1/. Delivered7040e83; same-family development review only, independent/scientific gates unverified.

### Task 2: Controlled ICE/EV templates

Files: tools/design_study/templates.py, examples/*.json, tests/design_study/test_templates.py; extend cli.py and README.
Interfaces: `template --name NAME --output NEW_JSON`; four names legacy-ice, legacy-ev, extended-ice, extended-ev. Explicit assumed mass/CdA variants and acceleration/coast-or-brake/grade scenarios; use actual supported model versions. Never overwrite.

- [x] RED tests distinguish declared from undeclared varied fields, duplicate overrides, incompatible powertrain and an existing output sentinel.
- [x] Implement templates and controlled-group validation reusing R1 typed records. Generate all four templates and validate/plan each through the actual CLI; compare identical inputs under different labels at the plan-option level, not fabricated solver results.
- [x] Run `PY -m unittest discover -s tests/design_study -p test_templates.py -v`; review, commit `feat(study): add controlled ICE and EV templates`, push. Evidence r2/. Delivered fb3a654;30/30 Python and6/6 adjacent native checks, same-family review approved; no scientific acceptance.

### Task 3: Bounded native solver execution

Files: execution.py, process.py, result_types.py; tests/design_study/test_execution.py; CLI/README.
Interfaces: `run --input FILE --solver EXE --output NEW_DIR --build-receipt FILE`. Build receipt binds compiled source identity, executable hash, tools and actual commands; cannot self-certify arbitrary Git strings. Publish definition.json, plan.json, execution.json and per-case outputs/logs in the owned directory.

- [x] PIN current native single-run/replay behavior. RED timeout, existing-output sentinel, budget counting and shell-field rejection tests. Fakes belong only in tests and do not count as native solver evidence.
- [x] Execute argv without shell; bound wall/log/CSV/disk resources, preserve case failures and partial state, and account for invocation reservations/replay. Own/reap started processes on cancellation/timeout; no unrelated process termination.
- [x] Actual `run` of four_cases against new CLI produces native CSV/manifests. Run a path containing spaces/Chinese and observe correct files; existing directory rejects unchanged. Targeted tests pass with no leftover owned child.
- [x] Review, commit `feat(study): execute bounded native solver studies`, push. Evidence r3/. Delivered0de9de8 plus35781b6; R3-H1 fixed and scoped re-review approved,48/48 Python and actual committed native positive/negative CLI proof. Remote SHA verified; science and cross-family gates unverified.

### Task 4: Integrity, replay and metrics

Files: records.py, metrics.py, integrity.py; tests/design_study/test_records.py; CLI.
Interfaces: `inspect --study DIR`; `replay --study DIR --solver EXE`; verified result records retain schema, column, unit, row and method. Replay consumes remaining frozen invocation/wall budget and never treats hash match as numerical validation.

- [x] RED real native CSV tamper, updated-hash semantic tamper, truncated/missing cells, unsupported schema and incomplete-endpoint tests.
- [x] Validate all identities/paths/counts/hash and planned effective options before summarizing native columns. Mark partial metrics as non-complete; missing remains unknown.
- [x] Run actual native replay for baseline cases and the tampered-copy negative. Targeted tests plus original native replay regression pass. Review, commit `feat(study): verify native records and summarize metrics`, push. Evidence r4/. Delivered0daea88;69Python/9native, committed root4positive+4negative replay attempts, same-family review approved; scientific/cross-family unverified.

### Task 5: Four-state design targets

Files: targets.py, tests/design_study/test_targets.py; CLI.
Interfaces: `evaluate --study DIR`; typed TargetResult contains status/evidence/reason. Evaluate only definitions frozen before run and verified result records.

- [x] RED hand-selected pass/fail/unknown/inapplicable targets and required-unknown/no-target cases. Exact unit mismatch rejects.
- [x] Implement statuses and strict feasibility aggregation; no-target and any required non-pass are never feasible. Genuine capability-inapplicable reason required.
- [x] Run evaluate on real small study and missing-output copy; inspect explicit states. Review, commit `feat(study): evaluate explicit engineering targets`, push. Evidence r5/. Delivered79275ea;84Python/15targeted,8fresh native cases across root/implementer, current CLI happy/mixed/missing/bad/help, same-family SPEC PASS/QUALITY Approved. Scientific/cross-family unverified.

R5 accepted interpretation: registered metric names freeze within-record reduction before execution; every target expands that method and retains original row/column/unit/hash. Evaluate candidate/scenario separately, with no cross-scenario numeric averaging. Optional-only/no-required-target cases are not_assessed/nonfeasible. Candidate aggregation explicitly names all scenarios and conservatively requires each to be assessed and feasible; R6 uses per-case feasibility for its actual comparison scenario.

### Task 6: Feasible-only Pareto comparison

Files: comparison.py, tests/design_study/test_comparison.py; CLI.
Interfaces: `compare --study DIR`; deterministic fronts per scenario/comparison group using frozen objective directions and compatible result identities.

- [x] RED five hand-authored points with dominated/trade-off/tied cases plus all-infeasible/unknown/incompatible units.
- [x] Implement finite-set dominance, stable IDs and exclusion reasons. No global-optimum claim and no mixed model/powertrain/time/energy boundaries.
- [x] Actual compare report is traceable to real study values; failure-only study has empty front. Review, commit `feat(study): compare feasible design tradeoffs`, push. Evidence r6/. Delivered854ee422;98Python/14targeted,12fresh native cases, root7fronts/24observations independently matched,4study trees unchanged. Same-family SPEC PASS/QUALITY Approved; science/cross-family gates unverified.

### Task 7: One-factor sensitivity and ranking stability

Files: sensitivity.py, tests/design_study/test_sensitivity.py; directly related definition/schema/planning validation, CLI/templates.
Interfaces: `sensitivity --study DIR --group ID --parameter NAME --metric NAME`. It selects an unambiguous pre-run declaration of baseline level and matched design-family/perturbation-level candidate IDs, bound to the frozen study identity. It analyzes actual predeclared candidate perturbations already in the study; it never starts unbudgeted new runs. Existing definitions without sensitivity declarations remain valid with unchanged canonical identities, but cannot claim undeclared ranking stability.

- [x] Freeze minimal explicit sensitivity declarations, validate complete matched families and within-family one-parameter invariance, and reject missing/ambiguous baseline or post-run inferred mappings. No first/middle/label heuristic.
- [x] RED one-variable invariance, zero perturbation, failed point and hand-constructed ranking-flip tests.
- [x] Implement differences/units and meaningful nonzero-input difference quotient. Only tested local points are described; numerical-noise ambiguity is retained and no confidence interval invented.
- [x] Run baseline/low/high study through C++ and sensitivity command; ensure every point has case/column/hash evidence. Review, commit `feat(study): analyze controlled parameter sensitivity`, push. Evidence r7/. Deliveredf0ad9d4;117Python/19targeted,12fresh native cases, independent CSV arithmetic and missing-baseline behavior matched; same-family review approved, remote verified. No scientific/robustness acceptance.

### Task 8: Offline review report

Files: report.py, tests/design_study/test_report.py; CLI/README. Load frontend/visual-QA skills before styling.
Interfaces: `report --study DIR --output NEW_HTML`; single self-contained escaped HTML with limits and separate engineering/scientific/commercial status.

Partial prerequisite R8A delivered at e2446bba2ad8f40d20918c50c4c852629da805bf, pushed and remote verified: immutable same-index report snapshot library,10targeted/127full Python tests, real committed library driver and fresh same-family scoped review approved. Evidence r8/snapshot/. This does not complete any full HTML/browser criterion below or increment the7/10 ledger; G010 remains open. On2026-10-24 user confirmed scoped DESIGN.md/reusable report primitives, then explicitly authorized another browser after actual Vessel Premium/scheme failures. R8 now uses installed isolated Chromium for fresh phone/DPR/touch and desktop light/dark coverage, with owned-profile cleanup and a fresh scoped review. Earlier unavailable-device allowances are not silently carried forward where coverage is now possible.

- [x] RED malicious text, stale/tampered records, missing optional results and overwrite tests; assert actual output behavior, not implementation source strings.
- [x] Build readable tables for cases, metrics, targets, fronts and sensitivity with source links inside the study; no external scripts/fonts/network.
- [x] Open actual generated files using the explicitly user-authorized isolated alternative Chromium, inspect values at desktop/narrow width and both themes, capture screenshot/action evidence and confirm script text inert. Browser QA is backed by actual browser actions and root manual inspection, not HTML parsing alone.
- [x] Review, commit `feat(study): export offline engineering review reports`, push. Delivered2812e19, remote SHA verified. Evidence r8/:153/153Python,36/36targeted;5actual report matrices,280metric bindings/79source links, root manual QA PASS; fresh same-family SPEC PASS/QUALITY Approved. R8 is engineering round8/10; R9/R10 and scientific/cross-family acceptance remain open.

### Task 9: Portable authorized study bundle

Files: bundle.py, paths.py, tests/design_study/test_bundle.py; CLI/README.
Interfaces: `bundle --study DIR --output NEW_DIR`; `verify --bundle DIR`. File allowlist, relative references, byte/hash manifest, explicit rights metadata. Do not execute bundled content or include native binaries/raw external data without authority.

- [x] RED traversal, absolute paths, symlink/reparse, missing CSV, tamper, existing output and unauthorized-source tests.
- [x] Implement bounded safe copy and nonexecuting verification. Package records, report, definitions, logs, identities and reconstruction instructions; external solver dependency is explicit.
- [x] Move only an owned bundle to a fresh path and verify without its original directory; use matching external CLI for replay. Review, commit `feat(study): package verifiable portable design studies`, push. Evidence r9/. Delivered fcbf4c0; evidence/push checkpoint 910e97c, 180 Python tests, 44 real commands / 186 checks and 226 browser checks. Same-family review approved; independent/scientific gates remain unverified.

### Task 10: Installed end-to-end handoff

Files: CMakeLists.txt, tools/design_study/README.md, tests/design_study/test_end_to_end.py, appropriate installed documentation. Do not make Python an implicit requirement for existing C++-only builds.
Interfaces: optional explicit verified Python test entry in CMake, installed tooling/examples and README; direct unittest remains available with Python3.12.6.

- [x] RED installed-location/module discovery and wrong solver/missing file failures; then install a new owned package and run the complete README command sequence with ICE/EV cases. Actual resolved paths, explicit Debug/jobs and additional negative checks are recorded; this is not a claim of running an unedited snippet.
- [x] Full current CTest and fixed-version format-check exit0; run complete design_study unittest suite and real installed chain through bundle/verify/replay. Capture source tree, executable, package hashes, test counts and limits. Frozen candidate ff705702: 250/250 CTest including 185/185 Python, 35 installed commands / 74 checks, default native-only build/install without Python discovery.
- [x] Obtain development review, cross-family status evidence, and actual GUI report inspection. Same-family APPROVE with nonblocking WATCH (R10-L1 CMake warning); 226 browser checks / 44 captures with 20 manually viewed. Scientific validation and independent review remain unverified.
- [x] Commit `feat(study): ship reproducible longitudinal study workflow`, push branch; refresh origin/main, integrate verified commits without overwriting unrelated changes and push main. Verified both remote refs at 86c5794d1133a7f3036c62697fd932a07a427f51. Product commit 78e3974; upstream integration/test candidate ff705702. Evidence r10/ and final-delivery.md.

## Final verification wave

- [x] F1. Every REQ-039 round has an actual artifact, happy/failure proof, review disposition and pushed commit; old36-task scope is not relabeled complete. See final-delivery.md and r1/ through r10/ evidence.
- [x] F2. Same frozen candidate's native regression, Python suite, installed CLI chain, browser report and portable bundle verification are recorded; owned browser/profile and seven R9/R10 temporary directories are cleaned. Native build/install trees are retained for receipt validity; previously denied cleanup targets are unchanged, not falsely recorded as removed.
- [x] F3. Main and task branch remote identities are verified; raw data and earlier drafts preserved; remaining scientific/cross-family/commercial gaps disclosed. Main checkout help and four portable packages verified after push; r10/delivery.json records both EVD hashes and raw-data inventory, r10/cleanup.json records actual cleanup.

Final worktree note: R9/R10 used `C:/Users/leiwu/.codex/worktrees/e28d/indigit-cat` on `codex/prototype-product-r9-r10-20261024`, preserving the earlier 72c1 worktree and its untracked EVD-030 draft. Final native evidence binds the newly built ff705702 candidate, not the historical R1-R9 executable. Delivery-record-only commits after 86c5794 do not change that tested product tree.

Stop immediately when all ten requested outcomes and delivery evidence are satisfied. No unrelated bonus refactor or auto outreach.
