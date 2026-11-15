# Issue #29 partial increment — independent review

verdict: APPROVE
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []
reportPath: /private/tmp/issue29-grok-review.md
jsonPath: /private/tmp/issue29-grok-review.json

Reviewed read-only worktree `/Users/wuray/.codex/worktrees/issue29-grok-review/project` at full head `7cd22adbc79fbdfdc27d07792a16fe6d706e0a41`, parent/base `4c38647c05bea0599fcf2f4d652aea68a111d839`. No repository edits, commits, pushes, merges, installs, or future runtime commands.

## Session receipt

This is a runtime configuration receipt from the local rollout, not an independent upstream provider attestation.

- Fresh review thread: `01a1db48-cade-76d1-8aa8-106de3a2b43c`
- Rollout: `/Users/wuray/.codex/sessions/2026/11/14/rollout-2026-11-14T10-19-03-01a1db48-cade-76d1-8aa8-106de3a2b43c.jsonl`
- `thread_settings_applied` at `2026-11-14T18:19:05.176Z`: model `ccs-xai/grok-4.7`, `model_provider_id` `openai` (read from that event)
- Same rollout `turn_context`: model `ccs-xai/grok-4.7`, effort `high`, `collaboration_mode.settings.reasoning_effort` `high`
- Parent-extracted receipt `/private/tmp/issue29-session-receipts.json` agrees on that thread, model, effort, and timestamp
- App/parent session id in the environment and session_meta: `01a1c837-4170-7cf0-9da5-ef496a2b8281` (not this review thread)
- Separate from production session `01a1db38-e9b9-7c10-b839-556ae99de39f` (`gpt-6.1-sol` / `medium` in the same receipt file)
- Role recorded in session_meta: `lazycodex-code-reviewer`
- `omo-agent-toolkit ulw-loop status` was unavailable. The assignment forbids repository writes, so this report is only the two `/private/tmp` artifacts, not `.omo/evidence/<goal>-code-review.md`.

## Skill-perspective check

Ran. Loaded `remove-ai-slops` and `programming`, including `programming/references/testing/README.md` and `junk-classes.md`.

The diff adds or edits no production code and no test file. There is no deletion-only test, removal-only test, tautological test, implementation-mirroring test, prose-pin test, untyped escape hatch, or production parsing/normalization added by this increment. `documentation-qa.json` is an evidence receipt for documentation checks, not a suite that can false-green runtime behavior. No skill-perspective violation.

## Scope verified

`git diff --name-status 4c38647c05bea0599fcf2f4d652aea68a111d839..HEAD`: 11 files, 1273 insertions, 3 deletions. All are docs, the Task 34 plan line, or `.omo/evidence/remaining-prototype-tasks-20261111/issue29-reference-environment/`. No `src/`, `include/`, `tests/`, `CMakeLists.txt`, Actions, tolerance, parameter, or dependency-file changes.

Worktree status reproduced: detached `HEAD`, `git status --short` empty. `/private/tmp/issue29-review.status` is 0 bytes, which matches a clean short status, not a dirty tree. `git diff --check` on the committed range exited 0.

## Goal breakdown

This increment is environment definition plus a Mac read-only inventory. It does not claim #29 is done. Whole-issue runtime NOT_RUN is permitted scope, not a reject.

| #29 item | This increment | Review |
|---|---|---|
| 1. Decision, date, Windows deferred | Recorded 2026-11-14 in `docs/REFERENCE_ENVIRONMENT.md`, `docs/ENVIRONMENT.md`, `docs/LOCAL_BUILD_GUIDE.md`, `docs/README.md`, and the plan | Holds. Windows packaging stays DEFERRED. Frozen ACC is not edited. |
| 2. Exact Linux toolchain and one-command repro entry | Candidate pin plus one Bash here-doc for configure/build; later CTest/format/perf/package commands are separate and labeled future | Definition delivered. Linux execution NOT_RUN, and the docs say so. |
| 3. Full CTest and 7 long finals | Named and marked NOT_RUN. Historical 372+7 is contrast only | Current `CMakeLists.txt` still registers exactly those 7 long tests. Not re-run. |
| 4. format exit 0 | BLOCKED_BY_14 / NOT_RUN | #14 head is not an ancestor. No format-check executed. |
| 5. At least three 600 s / 1 ms runs | Future script and field checks; NOT_RUN | Fields match `src/headless.cpp`. Not executed. |
| 6. Clean package and dependency-negative | Procedure written; NOT_RUN; no package hash | N/A cannot pass. See constraints. |
| 7. Unmerged PR | Explicitly not opened by this handbook; evidence README says PENDING | Docs do not claim a PR exists. |

Task 34 checkbox remains `[~]` (`.omo/plans/automotive-prototype-design-20261023.md` status line). Completion, format, current runtime, and distribution stay unmet.

## Constraints

- Prerequisites, rechecked in this worktree, not re-fetched from GitHub:
  - `4c38647c05bea0599fcf2f4d652aea68a111d839` parents are `0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296` and `515863e22d300a3867926a3e0f2ac80443da6616`.
  - `7486397f84a263d3cd805d2657b503aa97b8f47e` is an ancestor of the base (`merge-base --is-ancestor` exit 0). Issue #23 remaining Open is not treated as “implementation unmerged.” Historical 372+7 is not current-candidate evidence.
  - `d2b0f6756b6d33acea1811a467dd479b95e6be0a` is not an ancestor (exit 1). Format and #29 completion stay blocked. Captured local #14 README (`environment-commands.txt` `[issue14_receipt]`) says eight in-scope files passed and repository-wide format-check still failed with 202 diagnostics in 36 other files. This review did not re-fetch that blob.
- Blocked portions stay blocked. The increment advances definitions and a Mac inventory only.
- No Actions, runtime code, test, or tolerance edits. `docs/ACCEPTANCE_CONDITIONS.md` and `docs/PRD.md` hashes match the QA “unchanged” receipts.
- Science remains EXCLUDED. No scientific acceptance is claimed.
- Dependency-negative N/A cannot pass: `docs/REFERENCE_ENVIRONMENT.md:150` says a core archive with no necessary in-package dynamic dependency must be recorded as not applicable, must not be faked by deleting system libraries or SDK files, and the #29 Linux missing-dependency startup acceptance stays NOT_RUN / BLOCKED.
- User authorization for this Grok/high review session is recorded above. `docs/MODEL_ROUTING.md` still lists the standing Sol/DeepSeek/Astra route; this review does not rewrite that file. The assignment explicitly authorized this replacement session.

## Source contract checks

Performance (`docs/REFERENCE_ENVIRONMENT.md:81-118` against `src/headless.cpp` around the `--perf-report` writer and `docs/ACCEPTANCE_CONDITIONS.md:73-78`):

- Flags `--model`, `--powertrain combustion`, `--duration 600`, `--step-s 0.001`, `--output`, `--perf-report` exist.
- Report fields are `step_s`, `accepted_steps`, `simulated_time_s`, `wall_time_s`, `realtime_ratio`, with timed scope “run loop incl. per-step CSV write; excludes manifest hashing.”
- Gate `realtime_ratio >= 1`, three runs each of legacy and extended, no average-out of a failure, matches frozen §3. GUI frame budget and latency are excluded from the core candidate, which matches the doc.
- Explicit `--powertrain combustion` is the way the current CLI reaches the named default-fuel scenario. Omitting the flag leaves `Config.powertrain` at Electric (`include/vehicle/simulation.hpp`). `Request.extended` starts as `assumedExtendedDemo()` (combustion, 0.35 split). The frozen ACC example command omits `--powertrain`; the new script does not. That is a disclosed scenario pin for a future candidate, not a claim that the 2026-10-13 command line was replayed. Not a blocker.
- No `CMAKE_RUNTIME_OUTPUT_DIRECTORY`. For the documented single-config Ninja tree, `$b/vehicle_cli` is the build-root binary.
- `TASK13_EVIDENCE_DIR` is `${CMAKE_CURRENT_BINARY_DIR}/Testing/Task13`, and `TASK13_QA_CHANNEL=ctest` is set on `prototype_drive.coupled_pitch`, so `Testing/Task13/ctest` is the pitch artifact path. Other long tests are not given that channel.

Package (`docs/REFERENCE_ENVIRONMENT.md:120-152` against `CMakeLists.txt` and `tests/package_install_test.cmake`):

- `project(DigitalVehicle VERSION 0.1.0 ...)`, `CPACK_PACKAGE_FILE_NAME "DigitalVehicle-${PROJECT_VERSION}-${CMAKE_SYSTEM_NAME}"`, NSIS appended only if `makensis` is found. `VEHICLE_INTERNAL_ORIGINAL_BODY=OFF` in the future configure command avoids the internal suffix. The doc says to take the actual name from the CPack log.
- `install(TARGETS vehicle_cli vehicle_workbench_worker RUNTIME DESTINATION bin)` matches `bin/vehicle_cli` and `bin/vehicle_workbench_worker`.
- `package.install_layout` runs `cmake --install` and an installed CLI `--duration 0.01` plus `--replay`. It does not open the CPack ZIP. Keeping both pieces of evidence is correct.
- Required layout includes baseline params, AeroMaps, `examples/sample-cycle.txt`, approved beta docs when present, `LICENSES-PENDING.txt`, and `VERSION.txt` with a short git hash. Replay tolerance is `replayTolerance = 1e-6` (`include/vehicle/manifest.hpp:126`).
- `package.install_layout` allows extra files under `bin/`. Absence of Qt runtimes is a manual check in the new doc, not something that CTest alone proves. The doc states that check. Not a defect.
- Linux negative case correctly cannot be passed by recording N/A.

Inventory scope (`environment-inventory.json` against `environment-commands.txt`):

- macOS 26.7.3 (25G342), Darwin 25.6.0 x86_64, MacBookPro16,1, i9-9980HK, 8/16, 34359738368 bytes, Apple clang 21.0.0 (clang-2100.1.1.101), SDK 26.5, CLT receipt 26.6.0.0.1781586589, CMake/CTest/CPack 3.31.6, Ninja `1.11.1.git.kitware.jobserver-1` / wheel 1.11.1.3, Python 3.12.6, Node v24.20.0, npm 10.9.2: each matches a logged successful command.
- Search roots and maxdepth 10 match the find invocation. Qt 6.8.3 listing printed only the directory. Formatter/Qt tool find printed no paths. The doc limits “missing” to that search. Correct.
- clang-format 18.1.3 SHA-256 `9a86b62fabad710562090621f7e75f6663b3455b3dc10b9625f78abdba85d9ac` matches both the captured #14 README and the logged `shasum -a 256`. License metadata in the log is Apache 2.0 with LICENSE.md and COPYING.md. Redistribution is not approved. Correct.
- Linux GCC 13.3.0 / CMake 3.28.3 / Ubuntu 24.04 are attributed to the historical summary (`docs/CURRENT_STATUS.md`, README) and `docs/ENVIRONMENT.md` series, not to a new Linux run. Ninja 1.11.1 is disclosed as a candidate pin, not a measured Linux binary. `workbench/package.json` engines are `24.20.0` / `10.9.2`.

## QA reproduction

Recomputed every `utf8_lf` and `unchanged` SHA-256 in `documentation-qa.json`: 0 mismatches. Check count is 46, all `pass_check` true, `failed` 0. Receipt hash `8f7e39444a0dda65d3eea0d6aa1f9c0857d61b4abf303cafe553ece2d9ce11e2` matches both this review worktree and `/private/tmp/issue29-ledger.json` (parent ledger, treated as untrusted until this hash match).

Local markdown links in the changed docs and evidence README resolve. Heading `## 3. 其他性能条款` exists. `docs/evidence/PERF-001.md` and `docs/evidence/status-change-drafts/BETA-PKG-001.md` exist.

Five fenced Bash blocks: `/bin/bash -n` exit 0. Embedded Python: `compile()` succeeded. Those commands were not executed. `not_run` in the QA receipt still lists configure, build, CTest, format-check, performance, package, and scientific acceptance.

First `sysctl` in the command log exited 1 (`Operation not permitted`). Published CPU/RAM numbers come from the later successful `cpu_ram_allowed` probe in the same log. First npm invocation exited 1 because `/dev/null` was loaded as both user and global config; the later isolated invocation printed `10.9.2`. The published text says the version check did not read user npm config. Neither failed probe is hidden, and neither published number contradicts the successful probe.

## Findings

### CRITICAL

None.

### HIGH

None.

### MEDIUM

None.

### LOW

1. `docs/README.md:30` — index cell “Linux/Mac 定义、版本实测” can be read as if the Linux candidate versions were measured on the target machine. The linked handbook and `docs/ENVIRONMENT.md` banner say Linux execution is future and Mac inventory is the only new measurement. Not a false gate pass.
2. `docs/REFERENCE_ENVIRONMENT.md:83` says retain every failure sample; the perf loop at lines 86-91 uses `set -e`, so the first non-zero CLI exit stops later runs. Fail-closed for a future gate, and this increment does not claim the runs happened. It will not collect the later failure samples the sentence promises.

## Known limits

- No configure, build, CTest, format-check, 600 s performance, package, or install was run. That is the assigned scope.
- GitHub pages and Safari PR state were not re-fetched. Prerequisite git facts were rechecked locally. The #14 8-file / 36-file numbers are taken from the command log’s local README cat, not a new blob fetch.
- Parent ledger `/private/tmp/issue29-ledger.json` still has the independent lane PENDING; this review is that lane’s result. Its note that remote main is still `4c38647` and that no PR was found for the branch was not re-queried here. The docs already say the handbook is not an open PR.
- Model/effort above is local session configuration. It is not a provider-signed attestation that the weights or routing were Grok.

## Recommendation

APPROVE. No concrete goal or constraint failure in the authorized definition/inventory increment. Do not treat this approval as #29 completion, format 0, current CTest, performance, package acceptance, or scientific acceptance.
