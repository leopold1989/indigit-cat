# Task 16 — five remaining active body quantities on macOS

**Engineering status: `RUN_ACTIVE53_CROSS_CASE_WITNESSES`. Task 16 stays `[~]`.** All five previously unresolved active quantities have at least one clean per-column witness in the new matrix. Across the earlier and current evidence, 53 of 54 selected quantities have such a witness (53/53 active); the remaining quantity, `dc_return_J`, is structural zero on the current positive-DC EDU path without admitted battery regeneration. This is a union of scoped results, not a simultaneous full-vector convergence pass. The 0.1% temperature gate remains `UNRESOLVED / missing / pass=null`, and scientific acceptance is `EXCLUDED`.

## Selection and method

We first compared the five outstanding columns in the preceding six formal runs. Ranking by the largest fine-pair maximum relative to the screen among decreasing, pointwise-uncontradicted candidates, yaw angle was closest: case 116's two adjacent maxima were 1.158676 and 0.578613 times the screen (8.23289e-15 and 4.11129e-15 rad). The next candidates were roll 0.232046, pitch 0.194061, lateral position 0.175812, and sprung vertical position 0.15625. Case 113's yaw angle exceeded the screen but grew and reversed sign, so it did not qualify. The inputs are bound by [prior-inputs.sha256](prior-inputs.sha256); the ranking and new measurements are in [target-coverage.csv](target-coverage.csv).

We started with longer moving-road yaw pilots, then used prescribed body/road excitations and an assumed tire coefficient multiplying absolute camber. For heave we used four largely in-phase road inputs, independent initial sprung and unsprung velocities, and a prescribed vertical body force. These are assumed numerical fixtures; no calibrated, measured or OEM data are claimed. The [pilot archive](pilots/) retains 94 exploratory receipts (63 successful, 31 failed). Failures: 16 normal-load domain, 5 radial-travel domain, 3 spring-travel domain, one rejection budget and six probe grid assertions. The latter were from comparing cumulative decimal sample times to direct multiplication over a longer window; the heave runs instead use a common exactly representable 1/128 s grid. Production bounds, solver tolerances, budgets, admissions and policy were unchanged.

The [frozen formal cases](case.json) ran on a fresh macOS AppleClang Release build with Qt 6.8.3. All three levels in each case share the same physical inputs and numeric initial state, and the exact same public samples, with no interpolation. The four attitude cases use 0–64 ms in 8 ms intervals, and the two heave cases 0–93.75 ms in 7.8125 ms intervals. These windows end before declared input joins; nonlinear contact branches are not ruled out. The initial and max internal steps are 4/2/1 ms, with rate divisors 1/2/4. Actual accepted and rejected steps and joint DP54 stage times are archived. The final probe writes both signed camber and contact transport speed at public samples; after correcting the diagnostic writer, all six triples were rerun. All 42 principal trajectory, journal and trial-history files matched the first run byte for byte.

We used the frozen 54-column comparison `abs(coarser-finer)/max(abs(finer),1 SI) <= 0.01` on the finest pair, reporting all three pairs. Temperature rise is a separate 55th diagnostic. For a clean column witness, both adjacent maxima must exceed the same 32-ULP screen (with inherited upstream estimates for energy/load), shrink, and have no above-screen pointwise increase or resolved sign reversal. The screen is diagnostic; it is not a rigorous bound or an acceptance threshold. We did not infer a smooth order or use exploratory or historical trajectories in place of formal runs.

## Formal results

| Case | Accepted h / h/2 / h/4 | Rejected h / h/2 / h/4 | Actual maximum accepted step (ms) | Worst finest-pair ratio | Newly witnessed quantities |
| --- | --- | --- | --- | --- | --- |
| 275 | 116 / 190 / 370 | 21 / 12 / 4 | 0.705840 / 0.352920 / 0.176460 | 1.416e-8 | Yaw |
| 283 | 112 / 188 / 368 | 15 / 7 / 3 | 0.705685 / 0.352850 / 0.176425 | 3.306e-9 | Roll, lateral position |
| 289 | 115 / 196 / 377 | 16 / 13 / 17 | 0.705313 / 0.352767 / 0.176384 | 1.391e-8 | Yaw, roll, pitch, lateral position |
| 291 | 118 / 197 / 375 | 18 / 19 / 12 | 0.705305 / 0.352755 / 0.176378 | 7.977e-9 | None |
| 311 | 135 / 171 / 334 | 12 / 0 / 0 | 0.848202 / 0.593975 / 0.297037 | 6.648e-11 | Sprung vertical position |
| 315 | 140 / 171 / 334 | 12 / 0 / 0 | 0.844080 / 0.594488 / 0.297294 | 6.870e-11 | Sprung vertical position |

| Quantity | Example case | Adjacent maximum differences | Finest difference / screen |
| --- | --- | --- | --- |
| Yaw angle | 275 | 3.729e-13 → 1.160e-14 rad | 1.633 |
| Roll angle | 283 | 2.092e-12 → 7.128e-14 rad | 10.031 |
| Lateral position | 283 | 1.762e-12 → 1.333e-13 m | 18.765 |
| Pitch angle | 289 | 2.262e-14 → 1.042e-14 rad | 1.466 |
| Sprung vertical position | 311 | 3.075e-14 → 1.121e-14 m | 1.578 |

All 54 quantities satisfy the frozen ratio in each case. At case 291, yaw maximum differences grow, with resolved sign reversals; roll, pitch and lateral position also have resolved reversals. At case 289, the four attitude/lateral targets have clean witnesses but heave is below the fine-pair screen. Cases 311 and 315 independently exercise heave but do not resolve the other four. The [coverage summary](coverage-summary.json) retains all exceptions and each case's contributions. Signed camber and transport speed are endpoint diagnostics only; they do not identify an exact crossing time or imply a unique mechanism for the observed differences.

The six formal processes exited 0. An independent process repeat of case 311 matched ten CSVs byte for byte (three trajectories, three journals, actual trial history, and three contact diagnostic CSVs). The related CTest selection passed **21/21** and the legacy CLI replay reproduced with zero normalized difference. [Artifact](artifacts.sha256) and [frozen input](frozen-inputs.sha256) manifests are relative to this directory; policy and prior-input manifests resolve at repository root. Binary and repeat manifests also reference the live build directory. These are engineering and reproducibility results, not scientific acceptance.
