# GH86 local engineering supplement (2026-12-02)

The three seed files at 1f50f1a2a2d13e3bc0a64a37104428ddb16d03c9 retain their Git blob identities (checkout CRLF conversion allowed). This is a new Windows supplement; the original Mac SDK BLOCKED receipt remains valid. The later issue comment describes an external uncommitted package with hashes, not available source bytes; this candidate does not claim to reproduce that package or its model identity.

Run from the candidate root with standard-library Python 3.12.6:

~~~powershell
rtk python -B research/building_thermal/verify_1r1c.py
rtk python -B research/building_thermal/verify_transfer.py
~~~

The existing seed owns RK4 and hour/kW/Celsius conventions. The supplement imports evolve without copying the integrator, compares to an independent SI analytic oracle, and makes the unit bridge explicit. R=2 K/kW→0.002 K/W; C=.5 kWh/K→1800000 J/K; outside=10°C→283.15 K; start=20°C→293.15 K; supply=3 kW→3000 W; 1h→3600s. RC=3600s. The unit-label helper applies only to this frozen synthetic fixture and rejects absent/other labels; it is not a generic telemetry importer.

Boundary: one uniform zone, stored energy C(T−T0), heating into zone positive, outward conduction (T−Tout)/R positive, all source values assumed. Q is delivered thermal power, not electrical power. No ventilation, solar, humidity, HVAC COP or comfort model. dE/dt=Q−(T−Tout)/R. Analytic T∞=Tout+RQ; T=T∞+(T0−T∞)exp(−t/RC). The independent conductive integral uses expm1 to avoid cancellation. At 1h the analytic T is 290.6215177646858 K; storage −4551268.023566 J, supplied 10800000 J, conduction 15351268.023566 J. Seed quadrature closure alone shares stages with its temperature update, so the SI analytic integral is checked separately.

| Step h | Smooth error K | Unaligned switch error K | Event-aligned switch error K |
|---|---:|---:|---:|
| .25 | 5.90329412e-5 | .443765181093 | 1.10318721e-4 |
| .125 | 3.32300203e-6 | .0160256208284 | 7.75504674e-6 |
| .0625 | 1.97124507e-7 | .0160182310856 | 4.60438075e-7 |

Heating switches from 3kW to zero at 0.37h, away from every nominal grid. Unaligned steps hold left-endpoint supply and smear the event; error ratio between the finer two is approximately1.00046. Aligned integration ends a step at the event and then restarts; finer ratio approximately16.843. Exact comparison composes two SI analytic segments. Disabling the actual event-splitting branch makes the aligned-error assertion fail (exit1); original restored then exit0. The seed's existing 0.5h switch remains a distinct aligned control.

Negative cases also reject missing/wrong unit labels and show >170K error when outside Celsius is used as absolute kelvin. Two capacitances (.5 and 2kWh/K) share T∞=16°C but differ by >1.6K at1h: steady data cannot identify C. These are engineering falsifiers, not fitted building results.

| Transfer decision | Items |
|---|---|
| Reuse mathematics after unit conversion | First-order constant-input analytic solution; integrated storage/supply/loss identity |
| Reuse method, redefine contract | Smooth step refinement, exact event segmentation, input rejection, frozen identities, calibration/holdout separation |
| Rebuild | Envelope and ventilation physics, weather/solar/occupancy ports, HVAC heat boundary/COP, multizone/humidity and sensor dynamics |
| Cannot transfer | Vehicle component parameters/accuracy thresholds; comfort and energy-saving claims; full EnergyPlus equivalence |

Measured holdout design (not executed): collect synchronized zone/outside temperatures and delivered heat, weather/solar, occupancy, ventilation and HVAC mode/event timestamps; units, sensor uncertainty, sample interval and clock offsets must be explicit. Use a distinct excitation campaign with heating-off decay plus varied heating to fit R,C; fit only calibration days, freeze coefficients/model/clock corrections and hashes. Reserve complete unseen days and operating modes with heating switches and changed weather; do not randomly split adjacent time samples. Freeze metrics/limits from the actual experiment purpose and uncertainty before opening holdout. Report missing boundary inputs and model inadequacy instead of filling convenient defaults. Neither dataset is presently available.

Next step: acquire separate measured transient calibration and held-out campaigns. No EnergyPlus execution, real-building, comfort, saving-rate or product accuracy acceptance; independent cross-family review remains pending.
