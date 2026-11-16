# Manual QA — issue29 geometry reuse

Product candidate: `30af133d36598204a535e615047005daf7a9c7d2`; baseline: `c192e6ec07e956f601236f6691958c90b2a3360a`. Main session owns execution; fresh independent Grok verdict is APPROVE / WATCH (no blockers); see ../../reviews/issue29-geometry-reuse/REVIEW.md. Science EXCLUDED. Exact commands, timestamps and exit codes are retained in the listed artifacts.

| Scenario | Command / entry | Expected | Observed | Status | Evidence |
|---|---|---|---|---|---|
| Same-fixture numerical equivalence, translating/nontranslating mechanics | `run-pairs.sh screen`, `run-pairs.sh refinement`; `compare_pairs.py` | Same states, stage hashes, steps and counters at h/h2/h4 | All 22 comparison pairs exact; 36 executions exit 0 including separate allocation runs | PASS within 0.2s scope | comparison.json, run logs, build-identity.json |
| Runtime derivative regression | baseline/candidate `vehicle_component_suspension_tests derivative_diagnostics` | Existing 18-axis/153 mixed-pair/28x28 Jacobian checks pass | Both exit 0, stdout byte-identical | PASS bounded fixtures | baseline-derivatives/, candidate-derivatives/ |
| Rollback, rejection, contact/force ownership, adjacent suspension/session/drive behavior | Exact CTest invocation in targeted-fast/invocation.json | Existing assertions pass unchanged | 21/21, exit 0 | PASS | targeted-fast/, targeted-fast.xml |
| Powertrain/aero/electrical/thermal/recording callers | Exact CTest invocation in caller-regression/invocation.json | Existing assertions pass unchanged | 14/14, exit 0 | PASS | caller-regression/, caller-regression.xml |
| Paired local performance | ABBA 0.2s prefixes | Measure without changing numerics | Mean wall-time reduction 6.47–27.45%; small uncontrolled desktop sample | OBSERVED, not full-duration acceptance | comparison.json, screen-monitor/ |
| Allocation mechanism | Separate scalar-new instrumentation | Lower cumulative allocation with same numerical output | mode ~80.94GB→15.68GB, drive ~17.33GB→11.08GB cumulative requested bytes | CONFIRMED within instrumented scope; not peak RSS | allocation-summary.json, count-*.log |
| Comparison detects a changed accepted-step trace | Copy inputs, alter one h in private negative copy | Positive 0; changed input nonzero | 0 / 1 | PASS | comparator-control.json, comparator-positive.log, comparator-negative.log |
| Command monitor propagates failures and records repeated samples | true; sleep11 then exit7 | Real exit retained, repeated snapshots | 0 / 7; failure case two snapshots | PASS | monitor-success/, monitor-failure/ |
| Final source/build identity and formatting | final configure/build/format-check; hash assertion | No source/tolerance changes after comparison | exit 0, core byte hash unchanged; suspension diagnostic source label refreshed | PASS | final-*.log/exit, long-preflight-identity.json, build-settings.json |
| Original full coupled_pitch | run-long.sh first CTest, original7200 | Complete current run and record assertions/exit | CTest Timeout/exit8 at31657.28s; program stdout PASS; confirmed clamshell sleep and limit20 | FAIL; preserved; later awake result separate | long-coupled/, environment-interim.json, sleep-wake-events.log |
| Original full suspension.refinement | run-long.sh second CTest, original7200 | Complete current run and record assertions/exit | CTest Passed, exit0, 6006.88s | PASS | long-suspension/, long-suspension.xml |

| Awake full coupled_pitch | run-awake-coupled.sh, original7200 | Complete unchanged current candidate within original timeout | CTest Passed, exit0, 5985.43s; 592 environment samples; no observed clock discontinuity | PASS | long-coupled-awake/, long-coupled-awake.xml, long-summary.json |
| Frozen inputs and full same-candidate repeat | collect_long.py | Frozen hashes unchanged; compare all archived/current CSV | Frozen inputs and baseline artifacts unchanged; all 12 CSV byte-identical | PASS within candidate/candidate repeat scope | long-summary.json, sleep-interrupted-trajectories.json |

Timing limitations: the short harness includes sample serialization/stage hashing after initialization, so its wall times are not isolated kernel benchmarks. Cumulative allocation counters exclude initial setup and count only scalar operator new, including common harness allocations. Original test sources, tolerances, TIMEOUT and RUN_SERIAL remain unchanged. Current-candidate whole-repository CTest and all seven long tests were not rerun; historical counts are not promoted. No scientific acceptance or full-domain mathematical equivalence claim.

归档空白检查：git diff --cached --check 退出 2，原因仅为原始 CTest/pmset 输出的行尾空白或末尾空行；为保留原件未改写日志。该归档检查未通过，不混同已退出 0 的产品 format-check。详见 archive-diff-check.log/.exit。
