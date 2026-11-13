# Task 16 — macOS coupled mechanical/SOC/thermal A5

The previous transient's reported nonmonotonic wheel loads and energy were independently reconstructed with an instrumented replay: every original numeric CSV field, journal byte and trial byte was reproduced. The load differences (2.23e-11 to 6.68e-11 N front and 1.14e-11 to 3.32e-11 N rear) span 25–147 output ULPs, but are about 0.26–1.51 times the order-of-magnitude load sensitivity of 200000 N/m times one 1 m geometry ULP. The energy differences (1.46e-11 and 6.55e-11 J) are just 2 and 9 ULP of the approximately 33 kJ operands of E(t)-E0. This is compatible with propagated roundoff; deterministic replay and scaling do not uniquely prove the cause. [Quantification](prior-roundoff.json), [audit](roundoff-audit.py), [instrumented replay](prior/).

The new [frozen assumed case](case.json) uses temperature-dependent battery resistance and an explicit external front-wheel sin² torque input, in addition to the original rear EDU. Front actuation is not battery power and no whole-vehicle energy-closure claim is made. Exploration is separate under [pilots](pilots/): early road/vertical-velocity cases did not robustly resolve all target channels; pilot 8 variant 5 was selected for simultaneous signal on the targets, then independently compiled and rerun on the integrated tree. [Pre-run input hashes](frozen-inputs.sha256), [case code](joint_probe.cpp), [execution](formal.command.json).

| Quantity | Max coarse–mid | Max mid–fine | Fine max / predeclared noise screen |
|---|---:|---:|---:|
| FL wheel load (N) | 8.77e-10 | 3.22e-10 | 1.81 |
| FR wheel load (N) | 9.55e-10 | 3.11e-10 | 1.75 |
| RL wheel load (N) | 1.29e-9 | 4.77e-10 | 2.69 |
| RR wheel load (N) | 1.29e-9 | 4.55e-10 | 2.56 |
| Mechanical energy change (J) | 1.88e-9 | 5.68e-10 | 2.44 |
| SOC (fraction) | 1.49e-12 | 4.86e-13 | 68.4 |
| Node temperature (K) | 8.74e-9 | 2.83e-9 | 1554 |

Fixed identical physical inputs/initial numeric state, output 0/4/8/12/16 ms, no interpolation or interior events. The three nominal internal caps are 4/2/1 ms with rate divisors 1/2/4. Actual accepted steps 43/51/98, rejected 4/0/0, actual maximum h 0.5043/0.3438/0.1719 ms (adaptive, no exact geometric order assumed). All seven requested maxima clear their floors and decrease, with no sign reversal where both pair differences resolve; the 4 ms point has a larger fine-pair difference in six target channels, including SOC/T, so maxima reduction is not universal pointwise monotonicity. Full vector: all 54 selected columns below unchanged 1%, worst 1.95e-10, but two front wheel-angle columns have nonmonotonic maxima, so no blanket full-vector A5 pass or convergence order. [Target data](H/target-signal.json), [all comparisons](H/differences.csv), [step history](H/actual-step-history.csv).

macOS x86_64 AppleClang Release; 21/21 integrated CTests (including Qt, rollback and thermal), old CLI journal recompute passed, seven new cross-process files byte-identical. [JUnit](ctest.xml), [legacy replay](legacy-replay.stdout.log), [repeat](recompute.txt). The integration retains the existing remote main parent 38758e5 and the locally reviewed joint solver/dual-schema decoder from 1cc5f42; source bytes for its 16 relevant files are unchanged. Existing remote Qt consumer was rebuilt and tested; production frozen threshold docs unchanged from the remote parent.

Proposed status: `RUN_SEVEN_TARGETS_RESOLVED_FULL_VECTOR_LIMITED`, Task 16 `[~]`. 0.1% temperature gate `UNRESOLVED / missing / pass=null`. Scientific acceptance EXCLUDED.
