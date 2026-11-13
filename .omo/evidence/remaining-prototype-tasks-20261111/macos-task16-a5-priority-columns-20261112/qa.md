# Task 16 — priority columns and case-7 step arrangement on macOS

**Engineering status: `RUN_PRIORITY_COLUMNS_PARTIAL`. Task 16 stays `[~]`.** The five new assumed EV refinements give a clean column witness for nine of the 14 priority channels and none of the nine previously at the screen in both pairs. Across the preceding evidence and the five new cases, 39/54 columns have at least one such witness; this union does not establish full-vector convergence. The finest-pair 1% comparison is unchanged, the separate 0.1% temperature gate is `UNRESOLVED / missing / pass=null`, and scientific acceptance is `EXCLUDED`.

## Selection and controls

The prior four formal cases and their predecessor split the 23 outstanding active columns into 14 with a resolved coarse/mid maximum in at least one case but no resolved mid/fine maximum, and nine at the screen in both pairs in all previous cases. `dc_return_J` is outside those 23: it remains exactly zero because this EDU path does not admit battery regeneration. Prior inputs and the replay target are pinned in [prior-inputs.sha256](prior-inputs.sha256).

[Case definitions](case.json) and [source hashes](frozen-inputs.sha256) bind the new macOS Release build and test-only fixture. Within each triple the physical configuration, numeric initial state, events and exact public grid are shared. Case 36 uses 0/4/8/12/16 ms; the other four use 0/8/16/24/32 ms. There are no interior scheduled joins or accepted terminal events in these windows; no interpolated rows are used. Initial and maximum step caps are 4/2/1 ms with resolution divisors 1/2/4. There is no production code or acceptance-policy edit. Selected inputs are assumed and include asymmetric road and body excitations, steering and wheel motion, variable rear EDU load, and deliberately different test-only loss/suspension parameters. None are measured or calibrated.

[Exploratory receipts](pilots/) retain 78 runs: 43 completed and 35 failed (12 whole-function steering bounds, 12 whole-function road-height bounds, six road-velocity bounds and five joint trial-budget failures). Domain and budget checks were not bypassed. Case 31 covers DC/gear work and vertical motion, 36 body work, 69 source/gear loss and rear spin, while 61 and 73 explicitly retain the weaker/plateau responses. Successful pilots and previously completed runs were not substituted for the formal results. The final process batch was rerun after adding the four steering terms to the case-7 diagnostic output; the change only samples read-only endpoints and does not change any fixture or solver setting.

## Five formal triples

| Case | Accepted h / h/2 / h/4 | Rejected h / h/2 / h/4 | Actual maximum accepted step (ms) | Worst finest-pair ratio |
| --- | --- | --- | --- | --- |
| 31 | 61 / 119 / 235 | 0 / 0 / 0 | 0.669731 / 0.335641 / 0.167983 | 2.586e-12 |
| 36 | 120 / 195 / 352 | 36 / 38 / 31 | 0.211556 / 0.105778 / 0.052889 | 4.710e-9 |
| 61 | 144 / 286 / 568 | 0 / 0 / 0 | 0.248456 / 0.124228 / 0.062114 | 1.646e-12 |
| 69 | 70 / 128 / 247 | 8 / 8 / 7 | 0.552826 / 0.276580 / 0.138311 | 7.151e-12 |
| 73 | 73 / 128 / 246 | 10 / 9 / 5 | 0.540889 / 0.271355 / 0.135714 | 1.856e-10 |

All 54 frozen H quantities in each run meet `abs(coarser-finer)/max(abs(finer),1 SI) <= 0.01` on the finest pair; the 55th temperature-rise channel is diagnostic only. The unchanged [pointwise audit](audit-vector.py) uses the previous 32-ULP diagnostic screen, including its inherited upstream estimates for mechanical delta energy and normal load. A clean witness requires both maximum adjacent differences resolved and shrinking, with no above-screen pointwise increase or resolved sign reversal in that column's case. The screen diagnoses numerical distinguishability; it does not relax the gate, prove a roundoff bound, or establish convergence order.

- Nine newly witnessed priority columns: aerodynamic work; DC draw and DC net (identical for this positive-only path, not two independent physical tests); source and transmission heat; body vertical velocity; both rear wheel angular velocities; left-front unsprung vertical position. [Per-column outcomes](priority-coverage.csv) retain all five cases including those that do not resolve each target.
- Five priority columns still lack a clean witness: longitudinal velocity, yaw rate, and front-right, rear-left and rear-right unsprung vertical positions. The nine previous plateau columns also remain without a clean witness: pitch, roll, lateral velocity, both rear wheel angles, X/Y position, yaw angle, and sprung-body vertical position. [Machine summary](coverage-summary.json) lists every result and every case's pointwise increases and resolved sign reversals. Do not extrapolate a column from a different fixture or infer a simultaneous pass.

## Case 7 — same physics, different internal trial arrangement

The final `replay-7` is byte-identical to the published case 7 in seven files: three trajectories, three journals, and the full trial history. Only initial/max cap settings differ among controls. The resolution divisors, controller tolerances, port inputs, grid and numeric initial conditions are unchanged. The table shows actual endpoint alignment at 16 ULP, counting the four common public interval ends (it does not assert identical full meshes).

| Control | Initial/max base step, divided by 1/2/4 (ms) | Accepted / rejected (three levels) | Adjacent accepted endpoints matched | Max adjacent absolute-external work difference (J) |
| --- | --- | --- | --- | --- |
| Replay | 4 / 4 | 44/71/135; 8/4/7 | 4/44, 4/71 | 2.795e-9 → 5.935e-8 |
| Initial only | 0.14 / 4 | 49/72/140; 6/0/6 | 4/49, 4/72 | 2.708e-8 → 1.737e-8 |
| Initial and max | 0.125 / 0.125 | 130/258/513; 2/5/0 | 128/130, 255/258 | 1.194e-7 → 2.319e-8 |

Changing **only** the initial trial step reverses the maximum-difference trend and removes the above-screen pointwise increases for this column; the much more aligned third control still has resolved sign reversals at 8/12/16 ms. This demonstrates sensitivity to the realized step arrangement. It does not isolate size versus placement, or imply a generally monotone quantity. The [step/control data](case7-schedule.json) preserves per-point signs, first trial sizes and trace counts. Signed endpoint outputs reconstruct the sum of absolute external port powers (body wrench plus four each of drive, steer, normal road and tangential road power). In all three controls the right-front tangential road contribution is positive at 4 ms and negative at 8 ms (about +9.344 W and -0.307 W). An absolute-power sign crossing between public samples is a plausible source of mesh sensitivity; the endpoint check does not locate the exact crossing, identify an individual DP54 stage as the cause, or establish an error budget for it. The controls are diagnostic and not counted among the five new cases.

## Verification

Fresh configure/build, formal compile, all eight final triples and independent process repeat exited 0. The repeat of case 69 matched all seven raw trajectory/journal/trial files byte for byte. The frozen comparator and trace verifier checked all three pairings, exact public times, shared DP54 stages, accepted prefixes and rejection decisions. CTest on session, electrical, thermal, recording, CLI and Qt desktop: **21/21**. The legacy CLI replay returned zero normalized difference. Command receipts record exact argv, time and log hashes.

The [artifact manifest](artifacts.sha256) is relative to this directory; [policy](policy.sha256) and [prior inputs](prior-inputs.sha256) are relative to repository root. Binary and repeat manifests also reference the original build output directory; the formal raw files are archived here. This is scoped engineering evidence only.
