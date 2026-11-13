# Task 16 — remaining active A5 quantities on macOS

**Engineering status: `RUN_REMAINING14_PARTIAL`.** Of the 14 active quantities previously lacking a clean witness, this round supplies one for all five priorities and four of the other nine. Cumulative cross-case coverage is **48/54**. Task 16 remains `[~]`: five active quantities still lack a clean witness, EDU battery regeneration remains unadmitted (`dc_return_J` is structural zero), and the union is not simultaneous full-vector convergence. The 0.1% temperature gate remains `UNRESOLVED / missing / pass=null`; scientific acceptance is `EXCLUDED`.

The [prior artifacts](prior-inputs.sha256) show left-rear unsprung position `z_u_rl_m` as the closest priority on the finest pair (0.859375 of the diagnostic screen in prior case 69, with maximum difference 6.106226635438361e-15 m). We began with left-rear vertical initial state and local road excitation. We then paired right-front and right-rear vertical inputs with asymmetric body and tire inputs, and exercised longitudinal/yaw response in an admitted low-speed moving-road case. [Pilot receipts](pilots/) record 72 exploratory runs, 51 completed and 21 rejected (20 exceeded the existing trial budget and one left the left-rear normal-load domain). A shorter shared public step was explored without altering the budget; the selected six formal cases all use the same 8 ms output spacing. Pilot results did not substitute for the final runs.

[Case definitions](case.json), [fixture source](joint_probe.cpp), [corner inputs](corner.inc), [right-front inputs](right-front.inc) and [low-speed inputs](low-speed.inc) bind the formal matrix. All parameters are assumed; no OEM, measured or calibrated data are claimed. Fresh macOS AppleClang Release build, Qt 6.8.3. Each case uses the exact same numeric initial state and physical inputs across its three levels and public times 0/8/16/24/32 ms, without interpolation. Internal step initial/max caps are 4/2/1 ms, rate divisors 1/2/4; actual accepted and rejected steps and all DP54 stage times are archived. There are no interior declared input time knots or accepted terminal events; the low-speed piecewise denominator changes branch between outputs (below). No product code, solver tolerance, budget, domain, capability admission or frozen policy changed.

| Case | Accepted h / h/2 / h/4 | Rejected h / h/2 / h/4 | Actual maximum accepted step (ms) | Worst finest-pair ratio |
| --- | --- | --- | --- | --- |
| 81 | 71 / 129 / 248 | 13 / 7 / 6 | 0.556654 / 0.278417 / 0.139253 | 1.291e-10 |
| 96 | 70 / 118 / 228 | 10 / 8 / 4 | 0.629606 / 0.316813 / 0.158407 | 1.921e-11 |
| 113 | 184 / 360 / 715 | 6 / 4 / 1 | 0.190040 / 0.095042 / 0.047532 | 5.583e-9 |
| 116 | 184 / 364 / 722 | 6 / 4 / 0 | 0.189353 / 0.094718 / 0.047364 | 2.176e-10 |
| 151 | 58 / 101 / 198 | 2 / 0 / 0 | 0.661317 / 0.352851 / 0.176426 | 5.940e-12 |
| 152 | 68 / 110 / 214 | 15 / 5 / 4 | 0.690423 / 0.352854 / 0.176428 | 2.455e-11 |

All 54 original quantities in each case satisfy the frozen finest-pair ratio `abs(coarser-finer)/max(abs(finer),1 SI) <= 0.01`. Temperature rise is a 55th diagnostic and is outside that count. For a per-column witness, both adjacent maxima must be distinguishable at their peak samples and decrease, with no pointwise increase above the screen and no resolved sign reversal. The [audit](audit-vector.py) keeps the original 32 ULP diagnostic and the inherited estimates for derived energy and load. It is a screening convention, not a proved error bound or an acceptance threshold.

| Priority | Example witness | Adjacent maximum differences | Finest difference / screen |
| --- | --- | --- | --- |
| Left-rear unsprung vertical position | 81 | 2.603e-13 → 8.660e-15 m | 1.219 |
| Right-rear unsprung vertical position | 96 | 1.206e-13 → 8.826e-15 m | 1.242 |
| Right-front unsprung vertical position | 151 | 3.106e-13 → 1.743e-14 m | 2.453 |
| Longitudinal velocity | 116 | 1.534e-12 → 7.612e-13 m/s | 53.56 |
| Yaw rate | 116 | 7.025e-13 → 3.507e-13 rad/s | 49.35 |

Case 96 also witnesses yaw rate without the low-speed transition in the sampled right-front contact speed (2.741e-13 → 1.232e-14 rad/s). Left-rear is repeated in cases 96 and 152; the right-rear example is corroborated by case 151, and right-front by case 152. The four additional witnesses are lateral velocity, both rear wheel angles and longitudinal position. Five active quantities remain: pitch, roll, lateral position, yaw angle and sprung body vertical position. [Target matrix](target-coverage.csv) records all six outcomes for all 14 quantities, including counterexamples; [coverage summary](coverage-summary.json) retains other columns' anomalies as well. This round's union with prior results describes coverage of different assumed cases, not one converging trajectory or a general result.

Case 116's right-front contact transport speed crosses from about 0.510 m/s at 16 ms to 0.486 m/s at 24 ms (the denominator is `max(abs(vx),0.5 m/s)`). In case 113 it crosses between 8 and 16 ms (0.519 to 0.496 m/s); the longitudinal and yaw-rate differences there grow and reverse sign above the screen at 16/24/32 ms. This comparison is a piecewise engineering witness for the sampled case, not a smooth-order benchmark. The contact CSVs report endpoint values only; they do not locate the exact transition time, establish its unique causal role, or imply that small ratios remove the counterexample.

The six formal processes exited 0. An independent process repeat of 81 reproduced ten CSVs byte for byte (three trajectories, three journals, trial history and three contact diagnostics). Related CTest passed **21/21**, and the legacy CLI replay reproduced with zero normalized difference. The [artifact manifest](artifacts.sha256) resolves here; [policy](policy.sha256) and prior inputs resolve from repository root. [Binary hashes](binaries.sha256) and the second half of [repeat hashes](repeat.sha256) also refer to the original build directory. Neither CTest nor engineering refinement establishes scientific acceptance.
