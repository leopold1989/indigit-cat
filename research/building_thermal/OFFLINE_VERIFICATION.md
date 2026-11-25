# 1R1C thermal transfer: offline analytic verification

This supplementary verification was run by Dot using local Python. It is not a Mac Cursor #86 completion or a real-building validation. The original Cursor lease and BLOCKED receipt are unchanged. The work stays in the research branch only.

Run `python3 research/building_thermal/verify_1r1c.py`. No additional libraries are required.

| Step (h) | Final T (°C) | Absolute analytic error (K) | Heat loss (kWh) |
|---|---:|---:|---:|
| 0.25 | 17.4715767976 | 5.90329412e-5 | 4.2642116012 |
| 0.125 | 17.4715210877 | 3.32300203e-6 | 4.2642394562 |
| 0.0625 | 17.4715179618 | 1.97124514e-7 | 4.2642410191 |

The analytic limit is 17.4715177647 °C. Heat storage, supplied heat and computed loss close to floating-point precision in the discrete bookkeeping. Since both the temperature update and the loss integral use the same RK4 stage values, the independent analytic heat-loss integral is also compared; discrete closure alone is not independent verification.

The heating-to-off switch at 0.5 h was placed exactly on a segment boundary: 15.1107021638 °C versus 15.1107017230 °C from the piecewise analytic solution. Zero heating cooled toward outdoor temperature as expected; zero, negative, non-finite and step-misaligned inputs were rejected. The local benchmark exited 0. These results support port accounting and independent numerical verification as reusable engineering methods. They say nothing about actual efficiency, comfort, HVAC controller quality, or whether 1R1C is adequate in a real building. Steady state still cannot identify thermal capacitance; a separately held-out transient with measured boundary heat and temperatures is needed.
