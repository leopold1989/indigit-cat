# Task 16 — single-case full-vector A5 check on macOS

**Engineering result: `RUN_SINGLE_VECTOR_COUNTEREXAMPLES`; Task 16 stays `[~]`.** Case 417 exercises all 53 active quantities on one aligned triple. All 54 selected quantities satisfy the frozen finest-pair 1% ratio, but only 14/53 active columns have two resolved and shrinking adjacent maxima without a pointwise exception. Single-case full-vector convergence remains **not established**. The earlier 53/53 cross-case witness union is historical context, not combined into this result. `dc_return_J` is structural zero because this positive DC EDU path does not admit battery regeneration. Temperature gate: `UNRESOLVED / missing / pass=null`. Scientific acceptance: `EXCLUDED`.

## Comparison and fixture choice

The three prior runs are kept separate; their tracked inputs are pinned by [prior-inputs.sha256](prior-inputs.sha256). The table uses each archived run's own grid and the same diagnostic screen. Ratios in the last two columns are the fine-pair absolute maximum divided by its local diagnostic screen.

| Prior case | Main excitation | Clean active columns | Pitch / roll / yaw / lateral position | Sprung vertical position |
| --- | --- | ---: | --- | ---: |
| 289 | Asymmetric camber, pitch moment and differential road input | 35/53 | 1.466 / 445.407 / 167.844 / 433.612, all four clean | 0.188 |
| 311 | Largely in-phase road rise, heave initial velocity and vertical wrench | 18/53 | 0.112 / 0.235 / 0.010 / 0.007 | 1.578, clean |
| 315 | Stronger common vertical input | 12/53 | 0.114 / 0.250 / 0.010 / 0.011 | 1.609, clean |

We used the case 289 configuration as a backbone, adding a common road-rise component and softer heave suspension from the 311/315 design, while retaining differential left/right and front/rear road input, lateral forcing, pitch torque and the assumed absolute-camber coefficient. The frozen case 417 uses 9.2 m/s initial longitudinal speed, -0.0035 rad initial roll, +0.31 m/s body vertical velocity, and a 118 ms road-height transition with common final rise and left/right/front/rear offsets; see [combined.inc](combined.inc) and [case.json](case.json) for the exact SI inputs. All parameters are assumed. No solver tolerance, budget, domain, admission or gate changed.

[Exploration](pilots/) contains 53 completed triples in four input families. The selection favored a case where both adjacent maxima were distinguishable for all five focus quantities, with as many as possible free of pointwise exceptions. For example, pilot 464 gave more clean columns overall but did not resolve pitch or heave on the finest pair. Case 417 gives four clean focus quantities and an explicit pitch counterexample. This is a targeted selection, not a statistical sample or proof no better fixture exists. We froze the exact configuration and comparison before the fresh formal and repeat processes; neither the pilot nor the previous cases substitutes for them.

## Single formal triple and pointwise results

Fresh macOS AppleClang Release build with Qt 6.8.3. Every resolution uses the same numeric initial state, physical inputs and exact 13 public samples from 0 to 93.75 ms at 7.8125 ms spacing. There is no interpolation. The 4/2/1 ms initial/max caps and rate divisors 1/2/4 are unchanged. The three levels accepted **143/181/347** steps and rejected **23/9/11** embedded-error trials; maximum accepted sizes were **0.804848/0.595471/0.297841 ms**. All declared time joins were outside the public window. Sampled transport speeds stayed above 8.47 m/s; all four signed cambers straddled zero between 7.8125 and 15.625 ms in each level. These endpoints do not localize the crossing or attribute a particular error to it. No smooth order is inferred.

The [full pointwise table](active-pointwise.csv) contains 689 rows (53 active columns × 13 samples, including the shared initial point). It records signed adjacent differences and the unchanged local diagnostic screen: 32 ULP with the inherited input-space estimates for mechanical delta energy and normal loads. It separately marks any raw increase in magnitude, an increase greater than the screen, and a sign reversal when both adjacent magnitudes exceed the screen. These screens are diagnostic, not new tolerances or rigorous error bounds. The [raw vector audit](formal-417/vector.json) separately includes the structural zero.

| Finding | Columns | Column/sample pairs |
| --- | ---: | ---: |
| Raw pointwise increase in magnitude | 28 | 69 |
| Increase greater than screen | 21 | 46 |
| Resolved sign reversal | 34 | 129 |

The last two rows overlap, and their column union is 37. Fifty active columns have two resolved, decreasing maxima, one has a resolved maximum that grows (right-front wheel angle, 1.723e-13 → 5.511e-13 rad), and two vary in time but both maximum differences stay within the screen (SOC and absolute temperature). Excluding all pointwise exceptions leaves **14/53** clean columns; full lists are in [single-summary.json](single-summary.json).

| Focus quantity | Within-case time span | Adjacent maximum differences | Pointwise outcome |
| --- | ---: | --- | --- |
| Pitch | 0.01454 rad | 3.669e-14 → 1.356e-14 rad | Resolved sign reversals at 62.5, 70.3125, 78.125, 85.9375, 93.75 ms |
| Roll | 0.01872 rad | 6.332e-12 → 4.922e-13 rad | Clean |
| Yaw | 0.03663 rad | 8.340e-13 → 4.559e-13 rad | Clean |
| Lateral position | 0.05779 m | 6.356e-12 → 4.867e-13 m | Clean |
| Sprung vertical position | 0.01311 m | 7.261e-14 → 1.232e-14 m | Clean |

All 54 frozen quantities satisfy `abs(coarser-finer)/max(abs(finer),1 SI) <= 0.01` on the finest pair. Worst is **4.1701096225e-9**, slip work at 15.625 ms. The [pair comparison](formal-417/differences.csv) reports all three pairs; the 55th temperature-rise column is diagnostic only. `dc_return_J` is exactly zero at all three levels and all public times and is not counted in the active-column result.

Both formal and repeat runs exited 0; ten raw CSVs (three trajectories, three journals, trial history, three contact files) matched byte for byte. The targeted CTest suite passed **21/21**. Legacy CLI replay reproduced with zero normalized difference. [Artifact](artifacts.sha256) and [frozen input](frozen-inputs.sha256) paths are relative here; policy and prior inputs resolve at repo root; binary and repeat manifests can be verified from the recorded live formal build directory. This evidence supports the reported engineering result only.
