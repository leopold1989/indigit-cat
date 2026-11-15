# Issue 29: current macOS seven-long run

Source: `e31c22d8b5375b0972279c73999f667b195ee36f` (draft PR #38, not merged).
Started: 2026-11-15T04:00:36Z; finished: 2026-11-15T08:48:32Z.
CTest and outer execution session both returned **8**. **5 passed / 2 timed out**, elapsed **17275.18 seconds**.
Test gate: **FAILED**. Scientific acceptance: **EXCLUDED**. Issue #29 remains incomplete.

| Test | Current result | Seconds |
|---|---|---:|
| prototype_powertrain.integration_refinement | PASSED | 1066.47 |
| prototype_drive.coupled_pitch | TIMEOUT | 7200.02 |
| suspension.static_equilibrium | PASSED | 643.761 |
| suspension.accel_brake | PASSED | 127.998 |
| suspension.left_right | PASSED | 118.471 |
| suspension.coupled_energy | PASSED | 918.391 |
| suspension.refinement | TIMEOUT | 7200.02 |

## Evidence and limitations

Full argv/cwd: invocation.json; command.txt uses <run_dir> as this directory. Raw evidence: long.log, long.xml, LastTest.log, ctest-exit-code.txt. Individual numeric child wait statuses were not separately captured: do not invent exit 124 or 0 for timeouts. Per-test results are the recorded CTest statuses.
identity.json and post-run-identity.json bind unchanged source HEAD, tracked files, and three executable hashes. trajectory-manifest.json indexes only this run; large CSVs stay in the build directory.
Both timeouts reached their original 7200-second cap. Two sh: /bin/ps: Operation not permitted messages are retained in raw output. A read-only process check after the suspension timeout confirmed the old PID exited. The permissions warning does not establish the runtime root cause. No claim that an uncompleted physical assertion passed or failed.
This was a local macOS Release/no-Qt run under the default sandbox. It does not cover Qt, Linux, performance or packaging, and does not close #29. No source, tolerance, timeout, test, or Actions change; no retry/restart, merge, push, or reuse of historical results.
The read-only progress monitor twice encountered an empty newly-created CSV (IndexError). It did not control the CTest process or result files; subsequent reads resumed normally.
Independent Grok evidence review is pending and will be recorded separately. Approval of an accurate failure report must not be presented as test-gate approval.
