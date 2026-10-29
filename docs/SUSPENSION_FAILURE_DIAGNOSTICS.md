# Suspension first-failure diagnostics (stage A)

This integration preserves the local diagnostic increment prepared on 2026-10-29
against a236290fac9c20eea7bed5b93666c22d94611efc. It does not repair or relax the
fixed-world-origin momentum gate. Physical equations, inputs, integration controls,
thresholds and test expectations are unchanged. Scientific status remains UNVALIDATED;
this increment has not received independent cross-family review.

## Recorded information

On a momentum.fixedWorldOrigin failure, FullError carries a FailureRecord. The test
harness also prints diag_first_failure_records, diag_record and six diag_axis lines.
Each axis contains signed lhs, rhs and residual, max(1, abs(lhs), abs(rhs)) scale,
1e-10 * scale threshold, exceedance ratio and exceeded verdict. Force is in N;
angular momentum rate and external moment about the fixed world origin are in N*m.
All components use world X/Y/Z.

Records identify selector, source short HEAD, executable path and SHA-256,
configuration hash, request/scenario, trial/stage, simulated time, resolution divisor
and worker. Where available, h and accepted/rejected/total trial counters are included;
step_captured=0 means these counters are unavailable, not zero observed work.
Capture is bounded to one first failure per worker thread and at most 16 records per
process. The registry is process-lifetime state; configure harness labels once before
starting workers. Returned ordering is capture/lock order, not simulated-time order.
Run each selector in a fresh process.

## Build and use

Use the verified Windows toolchain in ENVIRONMENT.md and an isolated Release build.
The CMake target is vehicle_component_suspension_tests. Reconfigure after committing
so VEHICLE_SOURCE_HEAD reflects the intended commit; separately record full HEAD,
dirty patch and executable SHA-256. An embedded short HEAD alone does not identify
uncommitted source. The executable preserves the existing selectors, for example:

```powershell
# Run only when a long diagnostic calculation has separately been authorized.
& '<isolated-build>/vehicle_component_suspension_tests.exe' coupled_energy
# Or refinement (includes independent workers and can take several hours).
```

These are existing selectors, not new short reproductions or a new diagnostics flag.
Retain stdout AND stderr, native process handle, OS exit code, start/end UTC and EXE
hash. Preserve the original registered timeout result; longer runs are separate
extended diagnostic evidence. CPU activity alone is not numerical progress.

## Limits and prior results

The new capture/throw/print path has not yet been exercised by a failing diagnostic
run. No full 38-dimensional state, anchor, force/moment term decomposition,
solve residual or condition number is recorded. Other FullError paths still expose
only their existing message at the test boundary. Long-run overhead is unmeasured.

Historical a236290 evidence remains: ten suspension cases passed; static equilibrium
printed passing assertions but OS exit code was not captured; coupled_energy and
the driven refinement branch failed momentum.fixedWorldOrigin. The undriven
refinement result alone does not validate the full vehicle. GUI's four failures and
three skips under insufficient display client area remain unresolved. Neither this
merge nor quick guard/oracle checks close those failures or scientific acceptance.
