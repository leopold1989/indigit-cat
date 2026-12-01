# GH85 local engineering supplement (2026-12-02)

All values are assumed; no manufacturer data, equipment recommendation or safety limit. The seed three files at bcc210f3ca8719ed5ab5b1200489b4f974305360 retain their Git blob identities (checkout CRLF conversion allowed). This Windows supplement is separate from the inactive Mac Cursor dispatch in issue #85.

Run from this candidate root with Python 3.12.6, standard library only:

~~~powershell
rtk python -B research/industrial_pump/verify_operating_point.py
rtk python -B research/industrial_pump/verify_energy.py
~~~

The first command owns the analytical pump/system intersection and absent forward point. The second imports that function and adds a bounded synthetic efficiency curve: Q in [0.01,0.04] m³/s, knots (0.01,0.65), (0.02,0.75), (0.04,0.70), linear interpolation, no extrapolation. Pressure rise is assumed positive; this illustrative curve ignores pressure/speed dependence and is not a calibrated pump map. Motor efficiency is finite and in (0,1]. Zero/reverse flow, invalid pressure, invalid efficiencies and NaN/Inf are rejected. No efficiency is evaluated for the half-speed absent point.

Boundary: electrical input → motor shaft → hydraulic outlet, steady incompressible forward operation. Port powers in W, Q in m³/s, Δp in Pa. P_hyd=QΔp, P_shaft=P_hyd/η_p, P_elec=P_shaft/η_m. Motor owns P_elec−P_shaft and pump owns P_shaft−P_hyd. The aggregate loss is a diagnostic sum, never an additional sink. There is no stored-energy/transient term in this assumed model.

At Q=.020, Δp=150000, η_p=.75, η_m=.90, the independent reference is hydraulic 3000 W, shaft 4000 W, electrical 40000/9 W, pump loss 1000 W and motor loss 4000/9 W. Both losses are nonzero. Fault ledgers exercised through the residual produce +444.444444 W (omit motor loss), −1444.444444 W (double aggregate loss) and +6000 W (reverse hydraulic sign). A 150 Pa input can still close arithmetically: conservation alone cannot validate unit provenance; its hydraulic output is 1000 times smaller than the frozen 150 kPa reference.

Checks cover an interior interpolation point and both endpoints, invalid inputs, independently fixed reference values, residuals and integration with both admissible analytical operating points. Mutating the actual ledger's pump loss to zero causes exit1 at reference comparison; original bytes restored, exit0. This verifies error detection, not a physical validation.

| Transfer decision | Items |
|---|---|
| Reuse method | Port identity, SI conversion, single-owner loss ledger, config/source hashes, replay, independent oracles |
| Rebuild | Pump/pipe curves, speed/pressure-dependent efficiency map, motor losses, admissible domain, sensor model, transient storage |
| Cannot reuse | Tire slip, gear shifts, axle splits, vehicle parameters and vehicle accuracy thresholds |

Minimum measured-data plan (not executed): synchronize electrical real power, shaft torque/speed, volume flow, inlet/outlet pressure and fluid temperature/density; record pressure-tap elevations and velocity corrections. Freeze serial/model, fluid, units, sensor calibration/uncertainty and map limits. Fit curves using one campaign; freeze coefficients and hashes; hold out complete different-speed and different-pipe-resistance campaigns rather than adjacent samples. Predeclare comparison metrics and tolerances from sensor uncertainties before unblinding. No accepted accuracy target is invented here. Zero-flow, recirculation, reverse flow, cavitation, transients and emergency limits require separate models/measurements.

Next step: obtain synchronized measured calibration and held-out campaigns. Current result is engineering verification of an assumed model, unvalidated and without independent cross-family review.
