# PHYS-CORE-1218-P3 aero admission probe

Native probe of the unchanged `admitPrototypeAero` path. Inputs are assumed and `fixture_only`. `scientific_validation` stays `unvalidated`. This is not an RD72 study and it does not run CFD.

The independent wrench in `independent_reference.cpp` uses the DES-036 formulas `q = rho*U*U/2`, `F = q*A*C`, `M_Q = q*A*L*CM`, the source-to-body rotation, and the Q-to-S / Q-to-G moment transfer. It does not call `admitPrototypeAero`, `bodyWrench`, or `lookup`.

## Commands

From this checkout, with the evidence directory outside the tree:

```sh
tools/qa/physics_core/p3_aero_admission/run_probe.sh
```

That configures `/data1/physics-audit/P3-evidence/cmake-build` with `cmake -S . -B <build> -G Ninja -DVEHICLE_DESKTOP=OFF`, builds `vehicle_prototype_aero_tests`, and runs `prototype_aero.wrench_transform` and `prototype_aero.reject_unconverged`. The probe links those unchanged `libvehicle_core.a` and `libvehicle_common.a` archives:

```sh
cmake -S tools/qa/physics_core/p3_aero_admission -B /data1/physics-audit/P3-evidence/probe-build -G Ninja \
  -DVEHICLE_REPO="$PWD" -DVEHICLE_CORE_BUILD=/data1/physics-audit/P3-evidence/cmake-build
ninja -C /data1/physics-audit/P3-evidence/probe-build
/data1/physics-audit/P3-evidence/probe-build/p3_aero_admission_probe \
  tools/qa/physics_core/p3_aero_admission/inputs/normal_sample.json \
  tools/qa/physics_core/p3_aero_admission/results/compact.json \
  "$PWD"
```

Compact numbers are in `results/summary.md` and `results/compact.json`. Non-finite results are JSON strings (`not_a_number`, `positive_overflow`, `negative_overflow`), never bare non-numeric tokens. After every physical-input change the probe reseals with `canonicalAeroBytes` and SHA-256. The two digest controls do not reseal and are the rejection contrast.

## Execution and physical judgment

`execution_status` is whether this probe and the known fixture controls finished. A physical check can be `FAIL` while execution is `PASS`: that means the contract violation was reproduced.

On this run execution is `PASS`. The independent reference matches the DES-036 §8.1 table (worst normalized error about `4.6e-14` on slip power, scale 1 W). Every returned `AeroEvaluation.scientificValidated` is false.

## Normal sample and speed scale

Prescribed sample: `rho = 1.2 kg/m^3`, `A = 2 m^2`, `L = 2 m`, `Cx = -0.5`, query `20 m/s`, domain cap `20 m/s`, relative flow `|v_Q - w_Q| = 20 m/s`. Admitted `Fx = -240 N`. Body power matches the hand table `-790.08 W`.

DES-036 §2.1 defines one speed, `U = |u_Q|`. It does not allow a separate scale speed. Changing only `speedMps` to `40 m/s` leaves the query, the domain cap, and the relative flow at `20 m/s`. The implementation admits that sample. `Fx` becomes `-960 N`. The force ratio is `4` with unit `1` (`N/N`), which is `(40/20)^2`. The published force follows the scale speed, not the 20 m/s relative flow. Conditions: coefficient path, `directForce` false, same density, area, coefficients, frame, and kinematics.

## Consumption boundary

| input | throws | published wrench |
|---|---|---|
| not-a-number density, speed, area, or length | yes, `MissingWrench` at `scale` | none; the predicate is `value > 0` |
| positive overflow density, speed, or area | no | non-finite; `+overflow > 0` passes, and a zero in the source-to-body frame turns `0 * overflow` into not-a-number |
| positive overflow length | no | `Fx` stays `-240 N`; the moment is non-finite |
| not-a-number or positive-overflow coefficient | no | non-finite wrench. One bad component is enough. Power follows the contaminated body components |
| finite rho, area, length, coefficients, and `1e200 m/s` scale | no | product overflows; wrench is not-a-number |
| finite inputs whose moment product overflows (`length = 1e20 m`) | no | `Fx` about `-5e299 N` and finite; consumed moment is non-finite |
| not-a-number direct force | yes, `MissingWrench` at `directForce` | none |

The coefficient path has no finite-output gate. The direct-force path rejects a non-finite direct wrench before publication. A missing `Cz` flag is rejected on the coefficient path and is not rejected when `directForce` is true.

## Three sources

Same synthetic coarse/mid/fine histories where a grid is used. Direct force is `(+125, 0, 0) N`.

| case | gridQualified | admitted Cx | actual Fx | scientificValidated |
|---|---|---|---|---|
| coefficient only | true | -0.5 | -240 N | false |
| direct only | false | -0.5, copied and not consumed | +125 N | false |
| both | true | -0.5, fine window | +125 N | false |

`scientificValidated` stays false in all three and does not say which source produced `Fx`. In the combined case the qualified coefficients imply `-240 N` while the consumed force is the direct `+125 N`.

## Histories and the other two entries

- Three identical synthetic histories are marked `gridQualified`. The gate does not require distinct refinement, so repetition is not legal three-grid evidence.
- A missing coefficient component is rejected (`MissingWrench`).
- The checkpoint-drift sample is rejected (`IterationNotEstablished`).
- The distinct coarse/mid/fine synthetic sample is admitted with `scientificValidated` false. That is an assumed fixture, not real-grid evidence.
- Real package flag and `qualityProfile = PROPOSED_UNFROZEN` are rejected (`QualityProfileUnapproved`) before any grid is treated as real evidence. No CFD file was read. This probe does not conclude that real CFD is contaminated.
- The extended planar entry accepts an assumed map whose `Cz`, `CMx`, and `CMy` are zero (`Fx = -144 N` at `20 m/s` for the handwritten planar coefficients) and rejects each of those three components on its own. `LookupPolicy::Scientific` rejects a query outside the speed domain. That enum is not scientific validation. Exploratory mode sets `SpeedClamped` and still publishes a wrench; the dynamic pressure uses the kinematic `20 m/s`, not the `15 m/s` cap (`Fx = -110.4 N`).

## Smallest rule

One surface consumes exactly one source: the admitted coefficient wrench, the direct wrench, or the legacy planar/proxy drag. A second source is rejected. It is not added, and it is not left marked qualified after a silent replacement.

A coefficient source uses one speed `U = |v_Q - w_Q| = query speed`, with `F = (rho*U*U/2)*A*C_admitted` and `M_Q = F_scale*L*CM_admitted`. `gridQualified` requires that admitted set from three distinct refinement histories and requires direct force off. A direct source publishes the direct wrench, sets `gridQualified` false, and does not present coefficients as the consumed source. `scientific_validation` stays unvalidated for assumed `fixture_only`. A non-finite coefficient, scale, or product is rejected before publication.

## Not run

CFD, OpenFOAM, mesh generation, RD72, remeasurement of a real grid package, a full extended time step, and any scientific-validation campaign.
