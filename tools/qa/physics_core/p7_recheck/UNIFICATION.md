# Follow-ups, in dependency order

No product change is made here. Each item is one later patch, with one owning path. A regression named below fails on the current library and should pass after that patch only. Old recordings stay byte-for-byte playable until a schema or model version changes; do not rewrite them in place.

The order is impact, then what must exist first. It is not a vote among P1–P6.

## 1. One geometry owner

Impact: every mixed load, yaw gain, and steady `ay` that uses both extended and lateral fields. Nothing else has to land first.

Smallest edit: the extended configuration check in `src/extended.cpp`, at the validation that already accepts `assumedExtendedDemo`. Do not edit both headers.

Owning path: one of `ExtendedConfig::wheelbaseM` plus `frontStaticLoadFraction`, or `lateral::Parameters` `frontAxleToCgM` plus `rearAxleToCgM`. The other pair is derived at the point of use. `ComponentVehicle` already derives `L=a+b` and rejects a redundant disagreement; it is not a second owner for the extended demo.

Regression that fails before the fix: construct `assumedExtendedDemo` and observe `wheelbaseM=2.85`, `a+b=2.7`, front load `W/2`, and stored lateral mass 1500 kg after a step. That is `p4_extended_identity`. It succeeds today.

Expected after: either that factory call is rejected, or exactly one pair is an input and the other is computed. This recheck does not choose the pair. Choosing `L=2.85`, `f=0.5` keeps today's extended loads and changes lateral gain. Choosing `a=1.2`, `b=1.5` keeps today's lateral gain and changes extended loads by `871.7 N` at 1600 kg.

Old-result compatibility: a recording that stored the field explicitly keeps that value. A recording that omitted the field replays the header default. Changing a default changes those omitted recordings. Do not change the default in the same patch as the check.

## 2. Low-speed RK4, stable modes only

Impact: a 10 ms step at 0.5 m/s, which the lateral API and the extended public-step range both allow, amplifies a mode the continuous model damps. Independent of item 1 because `advance` receives its parameters.

Smallest edit: `lateral::advanceWithStages` in `src/lateral.cpp`. Extended and the direct API both go through it.

Owning path: that function. Do not also change `minimumSpeedMps` or the extended freeze below 0.5 m/s in the same patch. The freeze publishes zeros; it does not fix the accepted 0.5 m/s step.

Regression that fails before the fix: `p1_low_speed_step`. `vy` grows from `0.001` to `1.8277333333333334e-3`. The independent exponential is `4.0762203978366214e-5`.

Expected after: for every mode with `Re(λ)≤0`, the step count `n` is large enough that `|R(hλ/n)|≤1`, and `n=1` stays the current RK4. On this sample `n=2` stops the growth and still leaves a large local error; further substeps are accuracy, not the stability patch. A positive real eigenvalue is left alone. The alternative, rejecting the step, also removes the amplification and turns today's accepted `(0.5 m/s, 0.01 s)` call into a failure.

Old-result compatibility: calls already inside the root `z=-2.7852935634052818` stay bit-identical if `n=1` is unchanged. Calls outside that root are no longer replay truth. The 5 m/s, 10 ms control `p1_moderate_speed_step` is inside for the excited `vy` mode.

## 3. Flat-road world increment

Impact: `0.0241755219137616 m` at an allowed 10 ms step, and a column that is easy to read as world X. Do this after item 2 if both patches touch the same public step; otherwise the world series moves twice. The straight-line bug itself does not need item 1.

Smallest edit: the flat-road branch in `src/extended.cpp` that advances heading by `r_end * h` and then adds the endpoint velocity times `h`. Leave the grade branch on `road.point`.

Owning path: that flat-road update only. Do not also change the DP5 arc-length state in the same patch.

Regression that fails before the fix: `p5_accel`. World minus arc is `0.0241755219137616 m`, and world minus `Σ v_end Δt` is 0. `p5_uniform` stays at roundoff (`-6.679e-13 m`) and must still pass.

Expected after: a straight accelerating run no longer carries the rectangle-versus-trapezoid gap of about 24 mm. The remaining arc-versus-public-trapezoid difference on this sample is `-1.404e-5 m`, which a public-endpoint rule cannot remove. Turning pose and grade were not rerun here; the predecessor found the grade publication already matches the geometric projection, so a flat-road patch must not replace that branch.

Old-result compatibility: existing world columns were produced by the rectangle. Adopting a trapezoid changes them by more than `replayTolerance` (`1e-6` relative; this gap is about 963 times that on the 25 m coordinate). Bump the csv schema and model version together. Do not rewrite old files. Energy columns can stay still on a run with no aero map, and the world column will still fail replay. That is the point of the regression.

## 4. One aero speed and one source

Impact: a coefficient sample at relative flow 20 m/s is admitted at scale speed 40 m/s with `Fx=-960 N` instead of `-240 N`. This path is not the extended `CdA` drag. It does not wait on items 1–3.

Smallest edit: the dynamic-pressure scale inside `admitPrototypeAero` in `src/prototype_aero.cpp`.

Owning path: coefficient admission. A direct wrench is a different source and is not added to `qAC`.

Regression that fails before the fix: `p3_scale_split` is admitted with `Fx=-960`. `p3_prescribed`, where the scale speed equals the relative flow, returns `Fx=-240` and must stay bit-identical, including the one CG moment transfer. `p3_nan_density` already throws `MissingWrench` and must keep throwing.

Expected after: scale speed and `|v_Q-w_Q|` are the same speed, or the call is rejected. A second source is rejected rather than swapped in while the unused coefficients stay qualified. `scientificValidated` stays false for an assumed fixture.

Old-result compatibility: fixtures that already set one speed and one source keep their wrench. The 40 m/s split is not a result to preserve.

## 5. Power-account rules before any extra term

Impact: the driven sample can be closed to `1e-9 J` and still offer three drive powers, `31500 W`, `30374.641496392233 W`, and `28038.160131151562 W`. The steered sample closes with `15.176 J` of lateral plus yaw kinetic energy outside `K` if the runtime mass is used. A code change that adds those joules depends on item 1, because 1500 kg and 1600 kg give `3.800 J` and `4.053 J` for the same `vy`, and `Iz` is not the assembly inertia.

Smallest edit, when a code change is actually warranted: the extended residual assembly in `src/extended.cpp`, and only to add `½ m vy²` and `½ Iz r²` together with the conjugate power of that same lateral step. Until that power is an explicit term, do not change the residual.

Owning path: the extended ledger alone. Do not fold it into the planar five-channel ledger or the contact-wrench ledger.

Regression that fails before a bad patch and must keep failing: a check that adds source power to `Fx v`, or that adds lateral kinetic energy onto the residual while leaving the lateral power out. `p6_drive` and `p6_turn` are the samples. `p6_coast` stays an exact zero and must remain one.

Expected after a correct patch: the residual still closes, the three drive powers remain distinct printed channels, and lateral kinetic energy is inside `K` only with its power. Expected without a patch: the rejection rules above, and no formula edit.

Old-result compatibility: today's residual and `K` stay the definition of this model version. Adding states changes the energy columns and needs a model version. Do not add the numbers onto old csv files.

## 6. One wheel wrench, after a measured tire exists

Impact: ice and dry currently share `ay` because the lateral layer does not read the road. Replacing that with a combined-slip wrench is the large modeling change. It waits on item 1 for a single `Fz`, and it waits on measured coefficients. Editing `Cf` when the road enum changes would hide the gap.

Smallest edit, later: the single force evaluation that both the extended axle group and the linear `Cf` would call. Not both `tire::evaluate` and the extended `tanh`, and not a second lateral force from the load transfer.

Owning path: one contact wrench per wheel. Brake torque stays on the spin residual. The wrench is summed once onto the body.

Regression that fails before that replacement, and should keep failing until the replacement exists: `p2_ice_coast` matches dry `ay` while demand exceeds `μ W` by `3757.6259446714716 N`. `p2_combined_slip` matches the DES032-Z closed form and is a property of that reduction, not of the extended ice path. It must remain a separate test.

Expected after: ice and dry can differ because each wheel's `Fz`, `κ`, and `α` enter one tire definition that names its surface. Expected now: leave the linear bicycle and the axle `tanh` as the models they are.

Old-result compatibility: current extended `ay` remains the linear-bicycle output for this model version. A wrench replacement changes `ay`, loads, and power together and needs a model version.

## What to reject now

Already rejected, and this recheck saw it again: longitudinal speed just below 0.5 m/s in `lateral::advance`; a non-finite aero density; a component wheelbase that disagrees with `a+b`.

Reject at the use site now, without a solver edit: a 10 ms lateral step at 0.5 m/s as a stable sample; extended `ay` as an ice measurement; `position_x_m` read as world X; source power added to contact power; the extended residual read as whole-vehicle energy once `vy` or `r` is nonzero; a coefficient aero sample whose scale speed is not the relative flow; two stored geometries used as one chassis.

## Numerical algorithms to correct

Item 2, the low-speed RK4 substep or the fail-closed rejection. Item 3, the flat-road endpoint rectangle. Item 4, the aero scale speed. These three are algorithm or admission corrections. They do not choose a chassis and they do not create an ice tire.

## Reduced-order approximations to keep

The linear bicycle, as the answer to small-slip lateral motion at one speed, with no friction ellipse inside it. The extended axle `tanh`, as a longitudinal slip model with no `Fy`. The legacy one-degree longitudinal balance. The grade projection on its current geometric update. The planar balance on its own fixture, including its own gravity and inertia. The DES032-Z closed form, as a statement about that coefficient reduction only.

## Parameters that need measurement

One set of wheelbase, axle distances, front fraction, CG height, mass, and yaw inertia. Cornering stiffness. An ice or wet tire definition, including load sensitivity if the tire has it. A real aero grid if coefficient force is going to be called evidence. None of those measurements are in this recheck, and none are implied by agreement between a formula and the current assumed code.
