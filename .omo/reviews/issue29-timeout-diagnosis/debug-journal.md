# Issue 29 timeout diagnosis journal

Source: e31c22d8b5375b0972279c73999f667b195ee36f. macOS x86_64; native C++20 Release.
User scope: diagnose coupled_pitch and suspension.refinement; measure environmental versus workload effects; fresh Grok review. No timeout/tolerance changes, merge or science claim.

References: debugging native-binary.md (macOS section), 00-setup.md, 02-investigate.md; git-master STATUS; project ENVIRONMENT and copilot instructions.

Hypotheses:
- H1 build mismatch/unoptimized code: distinguish actual Ninja compile flags and binary/core hashes; no rebuild of original artifacts.
- H2 CPU/power/scheduling/sandbox impact: fixed-initial-state, fixed 0.2s prefix, ABBA default/unrestricted execution, wall/CPU and system power/thermal observations. Present observations cannot prove past thermal state.
- H3 intrinsic solver workload: rate ceiling versus requested max h; accepted/rejected counts across divisors 1/2/4; bounded sampling profile and per-step cost.
- H4 trajectory I/O: same prefix with/without buffered step CSV writing; identical numerical rows required.

Artifact plan (registered before creation):
- .omo/evidence/issue29-timeout-diagnosis-20261115/: retain small diagnostic source, command/exit receipts, timing/state logs, report and manifests at user's request; separate from immutable prior long run.
- .omo/evidence/issue29-timeout-diagnosis-20261115/prefix.cpp: diagnostic harness includes unchanged original test fixture source and links unchanged Release core. Runs 10 public samples (0.2s) only; never counts as full test pass. No production seam or threshold change.
- build-format-macos/issue29-diagnostic/: temporary diagnostic executables and step output; remove after hash/summary capture; never touch Testing/Task13/ctest or prior evidence.
- Native sample output retained as diagnostic evidence if available; profiler runs separated from timing arms.
- Any caffeinate assertion is scoped to diagnostic process only and ends with that process.
- .debug-journal.md: archive into diagnostic evidence at cleanup, then remove root journal.
- Independent review worktree: managed create/archive; no source edits.

Initial observations: actual relevant Ninja flags -O3 -DNDEBUG; current AC, lowpowermode 0, CPU_Speed_Limit 100, CPU_Scheduler_Limit 100. These do not establish prior-run power state. No diagnostic run started yet.

Additional registered experiment: isolated CTest timeout control under build-format-macos/issue29-diagnostic/ctest-{sandbox,native}. CMake -E sleep 3, private test timeout 1 second, unchanged project timeouts. Purpose: discriminate sandbox cleanup /bin/ps warning from solver cost. Keep fixture and raw receipts in evidence; remove generated CTest scratch with other diagnostic binaries. This is a reproducer of the timeout warning, not a repository regression test or acceptance claim.
Pilot failures retained: initial probe compile missed libvehicle_common and full_test namespace; fixed only diagnostic harness. /usr/bin/time -l denied kern.clockrate under sandbox and returned 1 after a completed prefix; switch to -p with internal std::clock for accepted ABBA measurements. All prior pilot logs remain.

Completed diagnostic observations:
- 22 unprofiled 0.2s prefixes exit0; 2 separately profiled prefixes and samplers exit0. No full long tests rerun.
- ABBA native/sandbox ratios 1.0044 suspension, 1.0174 prototype: no large sandbox compute overhead demonstrated in bounded prefix. Native thermal snapshots readable; sandbox pmset error means unavailable fields, not measured normal state.
- Rate cap first step matches 0.9*0.2/Rfast; 3220/6435/12867 accepted, no rejects. Original full-run mode work totals 1,149,304 steps and 6915.54s internal wall.
- Allocation/copy hot spots likely optimization candidates, historical thermal/load contribution unresolved. No product fix or tolerance/timeout change.
- Fresh Grok ccs-xai/grok-4.7 high, session 01a1dff8-e1e3-7852-97f6-0d77b33f1e5d approved diagnostic evidence with 3 LOW wording notes. Preserved exact review plus v1 report/manifest; fixed thermal scope, budget estimate wording, pilot -lp spelling.
- Fresh delta review 01a1e003-7592-7960-bf56-cb82835aa290 running. Original 5 pass/2 timeout gate FAILED, science EXCLUDED.
- Duplicate IO CSVs have identical SHA and are retained once as lossless gzip in review folder.

Cleanup: final fresh Grok delta APPROVE, zero remaining notes. All 214 manifest files and recorded source/core/test/probe hashes verified before removal. Retained one deduplicated lossless IO CSV archive. Removed only this run's issue29-diagnostic directory; original build and long run evidence preserved. Archived this journal and removed root copy.
