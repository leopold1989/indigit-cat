# Final R10 and R9–R10 integration engineering review

SPEC PASS. QUALITY Approved. Final verdict APPROVE. codeQualityStatus: WATCH (nonblocking CMake diagnostic noted below). recommendation: APPROVE. Blockers: none.

Candidate: `ff7057020cd8f61e64359f4044afd3abb85f6d1e`.
Tree: `7dc654699e8184e9b31e0056b46fd2510f729c1f`.
Upstream base: `d3137c8cdc000f442c7ba0e4cc6cc9a987eab228`.
R10 product commit: `78e39741dfaa3a3351b4677d309cf9e9c7dc90e4`.
26-path product aggregate SHA256: `fca3b4db6aa79ba8cd510f4790210ae2031a78066adcc2e2edf7eccdbf1716b5`.

Same-family supplementary engineering gate only, using the explicitly authorized reused reviewer seat after the fresh-agent cap. Context reuse is disclosed; this is NOT cross-family independent or scientific acceptance. Scientific unvalidated, independent not_independently_reviewed/未经独立复核 and commercial not_assessed remain unchanged.

## Scope and source evidence

Reviewed the approved ten-round plan, REQ-039 contract, Task 10 brief, implementation handoff, R10 product diff, full branch product inventory, relevant install-gate caller/body and final raw QA evidence. R10 has exactly six product paths: CMakeLists.txt, tests/package_install_test.cmake, tests/design_study/test_end_to_end.py, tools/design_study/README.md and the two workflow JSON examples. R9's 20 other product paths independently hash-match the exact previously reviewed R9 bytes; README is the intentional shared changed path. Thus R9 approval was not blindly carried to changed runtime code: the unchanged runtime identity and its newly installed/current execution were both checked.

Independently recomputed all 26 working-file SHA256 values against `r10/source-binding.json`: all match. Archived `implementation/status.txt.gz` expands to empty status. Read-only archive inspection supplied the actual diffs without another checkout or branch operation. Decompressed branch-product diff SHA256 is `e4925aeb652bb40ace0fe17a048ee3e147fd3be8ea9b0c6d23feef235fee3e69` (124939 bytes); R10-only diff SHA256 is `38c2cf1997d72990d8f15f794749c5ee61c035517f89d2af54eabd6b31b2a40d` (44547 bytes). The branch inventory contains only the stated 26 product paths, not the unrelated upstream routing/MCP edits.

No product edits, full-suite repetition, new native/browser runs, SDK/V: changes, subagents, commits, push or cleanup were performed by this reviewer. This review file is the sole write.

## Strengths and specification checks

- `CMakeLists.txt:10`: both Python study flags default OFF. Install-only uses an explicit module/document/example registry at `:81`, without Python discovery or invocation. Python discovery occurs only in the explicit test branch at `:559`, requires BUILD_TESTING and exact Interpreter 3.12.6, and registers one bounded full unittest entry. Existing native runtime installation remains unchanged.
- `tests/package_install_test.cmake:11`: before recursive cleanup, the gate resolves and restricts its prefix to the exact owned build/install-layout. At `:26` and `:92`, every explicitly installed study file joins the non-runtime allowlist and is compared byte-for-byte by SHA256. The old non-runtime admission rule is not broadened to arbitrary Python files or directories. The test still runs the installed native binary using SDK-free Windows PATH.
- `tests/design_study/test_end_to_end.py:17`: real component configuration/install occurs in a temporary owned tree; optional nested tests are OFF, preventing recursive discovery. Installation is exercised with Python discovery disabled. Actual source-external subprocess entry, installed module origins, exact file/hash set, two six-case plans, missing input and wrong-solver rejection are checked. These are behavior tests, not source-string or mock substitutes.
- `tools/design_study/README.md:651`: accurately explains separate installation/test opt-ins, external interpreter, source-external cwd/PYTHONPATH, and retained local Git/source/build admission for actual runs. The original native build path is now inside source_root, consistent with the unchanged R3 guard; installed module location is not substituted for provenance. The complete sequence covers run through report, explicit rights, bundle/verify/replay and a new rights-bound package after replay.
- Both workflow examples use explicit assumed/unvalidated parameters and finite budgets, required targets, an objective and complete matched-family baseline/low/high declarations. Their parsed contents differ only in powertrain, study_id and title. The existing four templates are not changed. These short coast exercises do not imply a calibrated engine/battery model, multiobjective tradeoff discovery or scientific acceptance.
- R9 integration remains coherent: original identity-bound installed solver is supplied explicitly, verify is nonexecuting and works with empty PATH, immutable package seals reject after replay, new grants are required for repackaging, and six consumed/zero remaining slots survive transport. Original CSV/receipt and negative-case preservation checks are retained. No physics/native model/CMake numerical threshold or source-kind definition changed.

## Findings

### CRITICAL

None.

### HIGH

None.

### MEDIUM

None.

### LOW — R10-L1: expected fresh-prefix warning

`tests/package_install_test.cmake:12` calls REAL_PATH on the intentionally absent initial install-layout prefix. The raw LastTest log contains the resulting CMake developer warning. It is nonfatal, retained and not suppressed; the exact-prefix guard subsequently succeeds and the actual package gate passes. This is diagnostic noise, not evidence of unsafe cleanup or failed installation. A later small improvement may resolve the existing parent and append the owned leaf when absent, while retaining full resolution/rejection for an existing prefix; no change is required for this gate.

Additional observed QA note: `native-only-attempt-1/configure.json` reports the deliberately supplied `CMAKE_DISABLE_FIND_PACKAGE_Python3` as unused. In the OFF-default branch no Python find occurs, so this warning is expected and does not contradict Python-free compatibility. Do not describe these logs as warning-free.

## Quality perspectives

Applied the previously loaded/consulted programming (Python) and remove-ai-slops criteria to the new source/tests. Project stdlib argparse/json/unittest and verified-environment rules override generic third-party defaults. No package installation or hidden new runtime prerequisite was added.

No material violation found: CMake changes are localized, the install registry is explicit, tests own temporary resources and use bounded real subprocesses, and the source-equality oracle is appropriate for a byte-preserving installation contract. There are no deletion-only tests, brittle natural-language prompt pins, unnecessary data normalization or new abstractions unrelated to this goal. Test assertions on objective/declaration identity pin documented machine-consumed selectors rather than prose. The one installation class shares its expensive setup without leaking a fixed shared temporary path. Direct unittest intentionally skips installation integration without the explicit CMake entry; the final CTest run actually enables and executes it.

## Raw QA audit

Paths below are under `.omo/evidence/prototype-product-ten-rounds-20261023/r10/`.

- `native-attempt-1/receipt.json`: exact candidate commit/tree, measured CMake/CTest 3.31.6, Ninja, MinGW13.1.0 and clang-format23.1.3. Independently recomputed all five referenced phase-result hashes. Original configure/build/CTest/format/install result files each record exit0. Configure finds exact Python3.12.6; build output reaches the final native targets; format executes clang-format dry-run.
- `native-attempt-1/ctest-result.json`: 250/250 CTest, zero failures. Decompressed `LastTest.log.gz` hashes exactly to recorded original `f16401f965802d73e0892fe562e08fd6ed71c319f2a35c8a96aba42a055ddb26`; its actual Python section says 185 tests in128.673s, OK. These are nested counts, not 435 distinct tests. The final optional package and Python entries really ran; registration alone is not used as proof.
- Independently rehashed original and installed solver files: both equal `a84bd608419a8766796f29ec776622d481360057f88f804318befcc88f16547d`. The fresh native receipt is associated with this candidate, not the old R9 solver. Original build/provenance artifacts remain available for the unchanged admission checks.
- `native-only-attempt-1/receipt.json`: independently checked hashes of all four command receipts. Fresh configure leaves both study flags at OFF, explicitly disables Python discovery; native build, install and installed SDK-free help exit0. No optional study files are asserted installed. This is the compatibility lane, distinct from the full optional build.
- `installed-attempt-1/receipt.json` and command records: 35 real CLI invocations/74 passing checks. Origin probe imports installed modules from installed-only PYTHONPATH using source-external cwd and no user-site fallback. ICE/EV each have six actual completed native cases, real positive evaluation/comparison/sensitivity, HTML and package creation, empty-PATH verification and six actual reproduced native replays. All12 replay outcomes show max normalized difference0 and reaped=true. Repackaged outputs retain consumed6/remaining0. Wrong solver/missing CSV/existing study/report overwrite/stale seal reject with expected exit codes and preservation checks. These checks exercise the integrated R9–R10 installation, not only prior R9 fixtures.
- `browser-attempt-1/receipt.json`: 44 captures,226 passing checks, zero recorded runtime errors,17 contained hash-bound source links per report, actual navigation/touch/source-link actions and browserClosed/profileRemoved=true. `viewed-images.json` identifies exactly20 root-viewed images. Root's manual report distinguishes the budget disclosure from the harness's generic metric-disclosure label and does not claim all44 images were manually reviewed. Reviewer audited evidence rather than rerunning browser input or asserting a new personal screenshot pass.
- `preparation-notes.md`: the outer MCP transport failure did not imply a failed/repeated native build. Original timestamped synchronous harness outputs and the exact compressed log provide the evidence. Earlier filename quoting, handoff hash and README-path preparation issues are disclosed; no native threshold or product test was weakened to obtain green.
- `r9/delivery.json` separately records pushed branch delivery `910e97cd96fa9ee88baa2ea633bc0aa5a13f2b3f` for R9 product `fcbf4c0...`, preservation of EVD drafts/raw data and same-family limits. The current review does not turn historical round records into new scientific evidence.

## Limitations and delivery boundary

Approval covers final engineering/spec/code/QA readiness of this exact candidate and integrated R9–R10 product bytes. Root must still observe and record final branch/main push identities and any exact owned-path cleanup; future delivery is not presumed complete by this report. The checked-in plan's pending R9/R10/final-wave boxes are historical bookkeeping, not a claim that push was observed by this reviewer.

R1–R9 historical approvals are not a re-review of every prior line; current full regression and installed chains cover integration. This does not complete the older36-task platform or REQ-038 scope. Headless Windows native build and report-browser QA are not a Qt desktop rebuild or universal portability/accessibility certification. Real devices/Safari, screen readers, print/PDF, actual browser zoom and exhaustive pixel inspection remain outside observed coverage.

Operator rights remain declarations, hashes are not signatures, and trusted-local-storage assumptions do not promise hostile-admin rollback defense, hard OS quota or power-loss transactions. Pure verify is not numerical replay; reproduced short coast runs are not calibration or vehicle accuracy. Scientific, cross-family independent and commercial gates remain unverified/not assessed. User data, SDK, old drafts and raw Mean Results were not modified by this review.

Final decision: APPROVE, no concrete blocker. Delivery pending root observation; no additional product changes or broad reruns requested.
