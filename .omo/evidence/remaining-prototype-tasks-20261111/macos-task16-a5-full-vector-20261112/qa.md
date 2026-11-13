# Task 16 — macOS coupled A5 full-vector coverage

**Engineering status: `RUN_VECTOR_MATRIX_LIMITED`. Task 16 remains `[~]`.** All 54 selected quantities meet the frozen finest-pair numerical comparison in all four new assumed EV runs. This does not establish full-vector convergence. The 0.1% temperature gate remains `UNRESOLVED / missing / pass=null`. Scientific acceptance: `EXCLUDED`.

## Method and prior trajectory

- A fresh AppleClang Release build on macOS (Qt 6.8.3) of the commit and tree in [tested-base.txt](tested-base.txt) supplies the production joint integrator; only the off-tree [probe](joint_probe.cpp) and [excitation](excitation.inc) vary test inputs. No production code, tolerances, threshold, provenance rules or capability admissions changed. The test inputs are assumed, with no manufacturer data or calibration.
- In each frozen [case](case.json), all three resolutions share the same numeric initial conditions, physical inputs, public grid (0/4/8/12/16 ms), and event schedule (no interior joins or accepted terminal event). There is no interpolation. Initial and maximum internal step settings are 4/2/1 ms and rate-limit divisors 1/2/4; the **actual** accepted maxima and counts below establish realized refinement. Configuration and initial snapshot hashes include resolution-dependent identity; the 54 numeric initial values are compared directly, and only the solver step settings and resolution divisor change within a triple. The CLI replays the old recording as a separate regression, not as evidence for the new cases.
- The [prior inputs](prior-inputs.sha256) are the three published trajectories from the preceding front-angle round. Reclassifying those exact CSVs shows 7 exact constants, 23 time-varying columns at the screen on both adjacent comparisons, and 24 resolved decreasing maxima. The seven constants are `aero_J`, `brake_J`, `dc_return_J`, `radial_J`, `road_normal_J`, `road_tangent_J`, and `steer_J`. Of 42 columns with any raw pointwise increase, 18 have an increase above the diagnostic screen; slip work also has a resolved sign reversal at 8 ms. In particular, aligned times and decreasing column maxima alone cannot rule out local nonmonotonicity.
- [Comparison](compare_joint.py) uses `abs(a-b)/max(abs(b),1 SI)` for all three pairs; the limit on the finest pair remains 0.01. The separately reported 55th quantity, temperature rise, is diagnostic only. [Pointwise audit](audit-vector.py) computes both signed adjacent differences at every sample and uses a local 32 ULP screen at the three-value scale (minimum 1 SI), with larger input-space estimates for delta energy cancellation and normal load geometry. This is a diagnostic screen, not a rigorously proved roundoff bound, convergence order estimate or revised acceptance threshold. Exact constants and varying columns below the screen are separate. For each pair, maximum resolution is judged at the sample where its absolute difference is largest; pointwise increases and sign reversals are audited independently. An above-screen increase requires the difference of magnitudes to exceed the local screen; a resolved sign reversal requires both magnitudes above it.

## Exploratory inputs and formal results

Eighteen pilot receipts and classifications (15 successful) are under [pilots/](pilots/). Exploratory 48 ms cases 10–12 stopped at the frozen normal-load boundary with `ContactFailure`; these were not treated as successful or clipped. Cases 1, 3, 7 and 17 use complementary combinations of moving and uneven road, body wrench, steering, braking, radial damping, and assumed map/thermal coupling. The shared map was revised during pilot exploration (the final case 1 therefore differs from its first pilot). Every reported formal value comes from the freshly built executable and frozen final input files, not the pilot binaries or pilot numbers. Input hashes were captured before launching these four processes. The path in each receipt identifies the original output directory; archived copies use the same basenames.

| Case | Accepted h / h/2 / h/4 | Rejected h / h/2 / h/4 | Largest actual accepted step (ms) | Worst finest-pair ratio |
| --- | --- | --- | --- | --- |
| 1 | 104 / 207 / 411 | 1 / 1 / 0 | 0.162337 / 0.081172 / 0.040586 | 1.474e-10 |
| 3 | 75 / 149 / 297 | 0 / 0 / 0 | 0.228620 / 0.114327 / 0.057165 | 1.720e-12 |
| 7 | 44 / 71 / 135 | 8 / 4 / 7 | 0.509186 / 0.276959 / 0.138778 | 9.641e-10 |
| 17 | 45 / 68 / 129 | 8 / 10 / 5 | 0.530896 / 0.276084 / 0.138151 | 2.937e-11 |

| Case | Exact constant | Both pairs at screen | One pair at screen | Resolved shrinking maxima | Resolved nonshrinking maxima | Columns with raw / above-screen increase | Columns with resolved sign reversal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Prior | 7 | 23 | 0 | 24 | 0 | 42 / 18 | 1 |
| 1 | 1 | 36 | 11 | 6 | 0 | 26 / 0 | 1 |
| 3 | 1 | 32 | 10 | 11 | 0 | 21 / 0 | 2 |
| 7 | 1 | 12 | 16 | 24 | 1 | 7 / 1 | 0 |
| 17 | 1 | 14 | 15 | 24 | 0 | 8 / 0 | 2 |

- Every formal case has 53 time-varying quantities. Six formerly inactive work columns now have nonzero spans in every formal case. `dc_return_J` is the sole exact constant, zero: this probe uses the currently admitted positive DC EDU path. The EDU output has no admitted battery regeneration, and the joint stage rejects negative DC without that admission (`src/prototype_joint_stage.cpp`, `include/vehicle/prototype_stage_ports.hpp`, `src/prototype_powertrain.cpp`). This is a capability boundary; a zero time series is not a convergence witness.
- Case 7 absolute external work is the resolved nonmonotonic case: the two maximum adjacent differences at 8 ms are 2.795e-9 J and 5.935e-8 J; the above-screen increases occur at 8, 12, 16 ms. Cases 1, 3 and 17 have resolved sign reversals (absolute external work, road tangent work or slip work; exact times in the per-case audits). No claim is made that these signs or increases prove an underlying defect or that the low differences prove convergence.
- [Coverage](coverage.csv) counts a column if at least one case shows two resolved and shrinking maxima, no above-screen pointwise increase and no resolved sign reversal for that column. New matrix: 26/54; including the old evidence separately: 30/54. The 24 remaining (23 active and one structural constant) did not have both maxima resolved in any of these five cases. The missing columns and individual witnesses are enumerated in [matrix-summary.json](matrix-summary.json). This union is a map of where evidence exists. It is not a single joint convergence run, nor does it negate exceptions in other cases.

## Verification and traceability

All four simulation processes, configure, build, and probe compile exited 0. Each case directory contains five public rows per level, full stage journals, actual step histories, pair comparisons and pointwise audits. The [trace verifier](verify_trace.py) checked all trial decisions, contiguous accepted public prefixes, shared DP54 stage times, and actual reductions in accepted step size. [CTest](ctest.xml) passed 21/21 (session, electrical, thermal, recording, CLI and Qt desktop). The independent process repeat of case 7 matched all seven raw CSVs [byte-for-byte](recompute.sha256); the [old CLI replay](legacy-replay.stdout.log) had zero normalized difference. These are reproducibility and regression results.

Use `shasum -a 256 -c artifacts.sha256` from this directory; `policy.sha256` and `prior-inputs.sha256` resolve from repository root. Build and binary hashes identify this run; binaries are not included. Source plan, audit pointer and ledger writeback await independent Hy4 review of this frozen package.
