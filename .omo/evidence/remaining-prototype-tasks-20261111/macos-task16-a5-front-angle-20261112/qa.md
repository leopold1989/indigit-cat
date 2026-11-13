# Task 16: macOS joint A5 front wheel-angle investigation

This is an engineering refinement study on an assumed EV, not a measured vehicle, calibration or scientific validation. No production code, solver tolerances, rate scales, or frozen acceptance rules were changed. Build and regressions are bound to 98468249cc685c8d3dbfc00112f68437bdc71db8.

## Diagnose the earlier result

The old configuration was rerun: the three trajectory CSVs, three journals, and joint step history are byte-identical. Both adjacent-pair maxima of both angles are at exactly 8 ms on the same committed public grid, with no interpolation. The signed differences have the same sign, but the fine pair is 1.06% larger for FL and 0.86% for FR. The four differences are 1,513–1,901 ULP of the angle itself, or 5.91–7.43 times the diagnostic 32-ULP floor at 1 rad. This does not support explaining the old result solely by output rounding. On the 4–8 ms interval, accepted counts are 9/12/24; adjacent levels share no internal end time other than the common public endpoint.

Controlled diagnostic: keep the old case, public grid, tolerances and divisors and replace only nominal internal caps/initial steps by .25/.125/.0625 ms. The realized internal grids are nested to within 3.47e-18 s of i*h (64/128/256 accepts, no rejects). Both angle max differences now decrease, with fine-pair maxima 6.94e-16 and 3.05e-16 rad below the screening floor. This rules out public-grid mismatch and shows sensitivity to internal step sizing/placement; the intervention changes both size and nesting, so it does not isolate their individual contributions or prove zero accumulated roundoff. This is a separate diagnostic, not the formal A5.

[Old-case audit](prior-control/prior-angle-audit.json), [recompute](prior-control/prior-recompute.txt), [nested grid check](prior-control/aligned-mesh.json), [nested pair differences](prior-control/differences.csv).

## Formal case and outcome

[Case and rules](case.json) were hashed before the fresh build and formal execution. Pilot variant 6 was selected out of eight declared variants for nine resolved decreasing target maxima and no resolved sign reversals. The pilot data are preserved separately. The frozen case uses the original rear EDU and external front torque 700/570 N m with 21 ms sin² duration, initial wheel spins 20.4/20.6 rad/s and pitch rate 0.22 rad/s. Battery and thermal setup unchanged from the previous coupled case. The torque input is not an electrical battery load; no whole-vehicle energy-closure claim.

Same numeric initial state and fixed 0/4/8/12/16 ms public grid. No interior events or interpolation. Nominal caps 4/2/1 ms and rate divisors 1/2/4; actual accepts 52/58/108 and rejects 4/1/0, maximum accepted steps 0.3992/0.3008/0.1504 ms. The adaptive meshes do not imply an exact geometric ratio or a formal order estimate.

| Target | Max coarse–mid | Max mid–fine | Fine max / diagnostic floor |
|---|---:|---:|---:|
| FL angle (rad) | 7.30e-14 | 4.29e-14 | 6.04 |
| FR angle (rad) | 5.92e-14 | 3.49e-14 | 4.92 |
| FL load (N) | 3.22e-10 | 2.00e-10 | 1.13 |
| FR load (N) | 3.11e-10 | 2.66e-10 | 1.50 |
| RL load (N) | 4.11e-10 | 3.00e-10 | 1.69 |
| RR load (N) | 4.44e-10 | 3.00e-10 | 1.69 |
| Mechanical energy change (J) | 1.30e-9 | 7.13e-10 | 3.06 |
| SOC (fraction) | 3.97e-13 | 2.47e-13 | 34.77 |
| Temperature (K) | 2.37e-9 | 1.48e-9 | 814.38 |

All nine target maxima shrink and are distinguishable on both pairs with no resolved sign reversals. Some samples still increase (both front angles at 4 and 8 ms); this is not pointwise convergence. All 54 selected quantities stay below the frozen 1% numerical bound (worst 9.4145e-11); zero nonmonotonic component-wise maxima under the previous screen, but 30 of 55 comparison columns (including the diagnostic temperature rise column in the total count) are constant or roundoff-screened on both pairs. A universal full-vector convergence claim or convergence order is withheld per EVD-038 H. Proposed `RUN_NINE_TARGETS_RESOLVED_FULL_VECTOR_LIMITED`, Task 16 `[~]`, 0.1% temperature `UNRESOLVED / missing / pass=null`, scientific acceptance EXCLUDED.

[Actual trial history](H/actual-step-history.csv), [target samples](H/target-signal.json), [all pairwise differences](H/differences.csv). Fresh macOS Release build; 21/21 core and Qt regressions; prior CLI journal exact recompute; all seven formal run artifacts reproduced byte-identically in a new process. [Build receipt](build.command.json), [JUnit](ctest.xml), [legacy replay](legacy-replay.stdout.log), [repeat](recompute.txt).
