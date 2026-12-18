# PHYS-CORE-1218-P6 power balance

Independent accounting of drive torque, contact force, source output, and aerodynamic work on baseline `3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a`. The probe calls the unmodified C++ API. `check_power.py` recomputes power from the dumped primitives and does not treat a solver residual as the reference.

`scientific_validation` stays `unvalidated`. Every numeric input is assumed. This is not an RD72 study.

## Run

From the repository root, with an out-of-tree build under the evidence directory:

```bash
cmake -S . -B /data1/physics-audit/P6-evidence/build -G Ninja \
  -DVEHICLE_DESKTOP=OFF -DVEHICLE_INTERNAL_ORIGINAL_BODY=OFF
ninja -C /data1/physics-audit/P6-evidence/build \
  vehicle_core vehicle_extended_tests vehicle_component_dynamics_tests vehicle_wheel_contact_tests
ctest --test-dir /data1/physics-audit/P6-evidence/build --output-on-failure --no-tests=error \
  -R '^(extended\.energy|component_dynamics\.closed_energy|component_dynamics\.yaw_moment|wheel_contact\.four_wheel_frame)$'

cmake -S tools/qa/physics_core/p6_power_balance \
  -B /data1/physics-audit/P6-evidence/probe-build -G Ninja \
  -DP6_REPO_INCLUDE="$PWD/include" \
  -DP6_CORE_LIB=/data1/physics-audit/P6-evidence/build/libvehicle_core.a \
  -DP6_COMMON_LIB=/data1/physics-audit/P6-evidence/build/libvehicle_common.a
ninja -C /data1/physics-audit/P6-evidence/probe-build
/data1/physics-audit/P6-evidence/probe-build/p6_power_probe \
  /data1/physics-audit/P6-evidence/observations/p6_observations.json
python3 tools/qa/physics_core/p6_power_balance/check_power.py \
  /data1/physics-audit/P6-evidence/observations/p6_observations.json \
  tools/qa/physics_core/p6_power_balance/results
```

Assumed case list: `inputs/scenarios.json`. Compact table: `results/balance.tsv`. Full judgment: `results/summary.json`. The observation file stays in the evidence directory. Its SHA-256 for this run is `d286d3032b541ea836bd608fb13a81617c041dff0c444467ffdb7a21f3b7bc12`.

Frames are SI, body X forward, Y left, Z up. Extended and legacy gravity is 9.80665 m/s². The planar fixture uses an assumed 2.5 m/s² so that four 1000 N loads support 1600 kg. Do not compare a residual from one path with a residual from another.

## Energy boundaries

| Entry | What is inside the recorded balance | Applier and conjugate | Outside this balance |
|---|---|---|---|
| `Experiment` | ½mv² and mgs sinθ. Work stores drive plus positive aero. Dissipation stores brake, rolling, and negative aero. | Drive force and shaft torque are one ideal rolling reduction: Tω = F_drive v. Aero uses the configured density. | No wheel spin, slip, lateral, yaw, fuel, battery, or resolved contact point. Rest reaction does zero work. |
| `ExtendedExperiment` | Translation, two axle-group spins, grade potential, signed ground-frame aero work, source work, and slip, brake, rolling, and engine-drag dissipation. | Source power is Σ T_drive ω_axle. `driveForceN` is (Σ T_drive)/R, not the tire force. Tire Fx lives on the axle. | Lateral velocity, yaw rate, and crosswind side force are a separate RK4 layer and do not enter the DP5 residual. Fuel chemistry and battery energy are absent. Engine heat is an assumed external source. |
| `FourWheelContact` | One contact wrench. Power is F·v_center + M_center·ω_carrier + τ ω_spin. Dissipation is Fx(Re ω − vx) − Fy vy. Road power is F·v_road. | The tire force is applied once at the contact point. The radius couple (R_loaded cosγ − Re) Fx is inside that moment. | Closure of this subsystem is wheel power + dissipation − road power = 0. It is not whole-vehicle closure. |
| `FourWheelPlanar` | ½m(u²+v²) + ½Iz r² + Σ ½J s², so lateral and yaw are inside. Channels are source, aero, road, contact dissipation, and brake. | Aero moment is moved once: M_G = M_point + (p − G)×F. Power is F·v_G + M_G·ω. | Vertical motion is locked, so gravitational potential is not a state. Normal load is prescribed. No fuel or battery. The kinetic split is not the guided-suspension spin-cross partition. |
| `SevenVerticalVehicle` | Ten-channel ledger: drive, aero at Q, road tangent, slip, brake, steer, road normal, suspension damper, radial damper. | Read from `component_suspension.cpp`. Not executed. | Uncovered runtime. |
| Stage ports | A wheel-drive port owns rotor torque and may report shaft power, wheel power, gear loss, and optional DC power or fuel rate. A body wrench owns force and moment at one fixed point. | The two roles cannot carry each other's accounts. | No provider was executed. Chemical closure and battery regeneration stay flagged unsupported until a provider says otherwise. |

A tailwind can do positive work on the body in the ground frame. Air-relative power for this quadratic drag is F·(v − w) = −½ρCdA|v−w|³ and stays dissipative. Those two powers are not added.

On the extended drive sample the three drive-side powers differ: source ΣTω = 31500 W, torque-equivalent force times speed = 30375 W, and actual contact force times speed = 28038 W. Adding any pair double-counts one boundary. Brake source power is 0 while contact force times speed is −118161 W; the brake account is the rotor dissipation, not that contact power.

## Same-path results

Extended longitudinal-plus-spin channel residuals are at or below a few 10⁻⁹ J. The public-step trapezoid of the independently formed power stays within 3×10⁻⁵ relative on the driven and braked runs. Closed coast is exact.

Left and right extended turns at ±0.04 rad finish at vy = ±0.0712 m/s and r = ±0.0943 rad/s. The missing kinetic energy is 4.05 J lateral and 11.12 J yaw. Recorded kinetic energy remains ½mv² = 115200 J, and the longitudinal residual stays 0. That is subsystem closure. It is not whole-vehicle closure.

The planar yaw-hold case stores 27.10 J of lateral kinetic energy and 7.37 J of yaw kinetic energy inside the recorded K, and the five-channel residual still closes to about 10⁻¹² J. A short steered planar turn moves only about 0.006 J into those terms because the steer and the interval are small; the sign of vy and r still reverses between left and right. Lateral and yaw therefore enter the planar balance and do not enter the extended balance. The paths do not share a tire, a speed, or a yaw inertia, so the joule values are not a cross-model error.

Extended tailwind, v ≈ 8.01 m/s and wind = 30 m/s: ground-frame aero power +1516 W, air-relative power −4159 W, recorded aero work +181.9 J. Legacy tailwind: ground-frame +920 W, air-relative −1953 W. Legacy books positive aero in `workJ` and negative aero in `dissipatedEnergyJ`; extended books signed aero work. Do not add the two conventions.

Contact frames at two body-fixed points, with v_B = v_A + ω×(p_B−p_A) and M_B = M_A − (p_B−p_A)×F, give the same power, 2152.94 W, to 10⁻¹² W or better. The subsystem closure residual is 2×10⁻¹³ W. A non-rigid velocity increment on the same wrench changes the power by F·v_extra = 217.29 W. That increment is reported alone. Re-evaluating the contact with an inconsistent point rate produces a different wrench (3348.65 W) and is not added either.

## Faults in the checker only

No product source was edited.

Omitting contact dissipation on the planar brake sample moves the independent residual by −502.06 W. Counting the aero moment transfer a second time on the offset-aero sample moves it by +0.57 W. On the contact frames, dropping the moment transfer and adding (r×F)·ω again each move the power by −2.64 W. The clean residuals stay at roundoff, so both injected failures are visible.

## Contract

- One account is one frame, one point, one force, one moment, one linear velocity, one angular velocity, one applier, and one sign. Power is F·v + M·ω.
- On one rigid body the point change above leaves that power unchanged. r×F is inside the moved moment once.
- A velocity that is not the rigid field is a different account.
- Source output is ΣTω at the rotor or shaft actually used by that model. T/R is not a second force.
- Contact closure is wheel power + dissipation − road power. It does not include body kinetic energy.
- Brake, rolling, and engine drag are losses. They are not source output and they are not fuel or battery consumption.
- Ground-frame aero work and air-relative aero work stay apart.
- ΔU and tangent gravity work cancel; they are not both added. The rest reaction does no work.
- Lateral force and yaw moment are in a balance only when that balance stores ½m vy² and ½Iz r².

Do not add: source power with T/R·v; source power with fuel or battery power; contact power with slip dissipation and with wheel torque; radius-couple power on top of the wheel moment; r×F on top of a transferred moment; the two aero work conventions; the extended longitudinal residual with the unrecorded lateral or yaw kinetic energy; the planar kinetic split with the suspension spin-cross split; suspension damper or steer power with the planar five channels.

Unverified: guided-suspension runtime, stage-port shaft/fuel/DC providers, DynamicFuel chemical closure, mapped aero, a moving-road planar program, and an integrated bicycle-layer side-force power. Endpoint lateral and yaw energy and the crosswind CG side-force trapezoid are reported; that is not a lateral subsystem closure.
