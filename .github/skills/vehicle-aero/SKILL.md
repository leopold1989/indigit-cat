---
name: vehicle-aero
description: |-
  Use when implementing, importing, or reviewing aerodynamic force and moment models for the C++20 vehicle digital twin. Covers drag, lift, and side-force coefficient equations (F = 0.5*rho*v^2*C*A), frontal reference-area convention, air density (ISA 1.225 kg/m^3 vs altitude/temperature), relative wind velocity, yaw and sideslip-beta dependence of Cd, Reynolds-number sensitivity, EPA coastdown decomposition into aero (v^2) and rolling (v) terms, Cd provenance rules, and center-of-pressure to center-of-gravity moment transfer for the AeroMap six-component import. Triggers: aero, aerodynamic, drag coefficient, Cd, CdA, lift coefficient, downforce, side force, air density, wind, sideslip, yaw, coastdown, road load, frontal area, center of pressure, AeroMap, aerodynamic moment.
  中文：用于为 C++20 车辆数字孪生实现、导入或复核气动力与力矩模型。涵盖阻力、升力和侧向力系数方程（F = 0.5*rho*v^2*C*A）、迎风参考面积约定、空气密度（ISA 1.225 kg/m^3 随海拔/温度）、相对风速、Cd 的偏航与侧偏角依赖、雷诺数敏感性、EPA 滑行分解为气动（v^2）与滚动（v）项、Cd 来源规则，以及 AeroMap 六分量导入中压心到质心的力矩传递。触发词：气动、空气动力、阻力系数、Cd、CdA、升力系数、下压力、侧向力、空气密度、风、侧偏、偏航、滑行、路面载荷、迎风面积、压心、AeroMap、气动力矩。
compatibility: C++20
metadata:
  reference-area: frontal area A (m^2)
  standard-density: 1.225 kg/m^3 (ISA sea level)
  provenance: official_spec | measured
---

# Vehicle aerodynamics model

Reference for coding agents working on the vehicle digital twin. Covers the
reduced-order aero model and the AeroMap six-component import contract
(`include/vehicle/aero.hpp`, `adapters/aero`, already implemented, CTest `aero.*`).

## 1. Core force equations

All forces are `F = q * A_ref * C`, with dynamic pressure
`q = 0.5 * rho * |v_rel|^2` and reference area `A_ref`:

```
F_drag  = 0.5 * rho * v^2 * Cd * A      # along body -X (backwards)
F_lift  = 0.5 * rho * v^2 * Cl * A      # along body +Z (Z up), negative = downforce
F_side  = 0.5 * rho * v^2 * Cs * A      # along body +Y (left)
```

`Cd`, `Cl`, `Cs` are dimensionless signed coefficients; `A` is the frontal area
(m^2); `rho` is air density (kg/m^3); `v` is the magnitude of the relative
velocity (m/s). Moment analogue (`include/vehicle/aero.hpp:8-10`):

```
M_ref = q * A_ref * L_ref * [CMx, CMy, CMz]
M_CG  = M_ref + r_ref x F
```

`L_ref` is the reference length (m), `r_ref` is the moment reference point
relative to the CG (body frame), and `x` denotes the cross product.

## 2. Reference area and density conventions

- Reference area `A` is the frontal projected area normal to the body X axis
  (m^2). Do not substitute planform, wetted, or floor area; they change the
  coefficient magnitude. The repo placeholder uses `dragAreaM2 = 0.65` (legacy)
  plus an extended roof term `roofDragAreaM2` (`docs/PHYSICS_AERO_STATUS.md`
  section 3), both `assumed`.
- Standard density `rho = 1.225 kg/m^3` is the ISA sea-level, 15 degC, dry-air
  value. For altitude use the ISA density model (density falls with altitude and
  rises with lower temperature); the extended model already feeds
  altitude/ambient into density. Humidity changes density by under ~1% at sea
  level and is usually ignored; do not claim true-gas precision without it.

## 3. Relative velocity and wind

Aero depends on the velocity of the vehicle relative to the air, not the ground
speed. Body-frame relative velocity (`include/vehicle/aero.hpp:11-12`):

```
v_rel = v_vehicle - v_air            # body frame
beta  = atan2(v_rel_y, v_rel_x)      # aero sideslip angle (rad)
```

The current one-dimensional drag (`docs/PHYSICS_AERO_STATUS.md:29`) is

```
F = -0.5 * rho * (Cd * A) * (v - v_wind) * |v - v_wind|
```

The signed `(v - v_wind) * |v - v_wind|` form preserves the direction of drag
under a tailwind or headwind. The extended-model crosswind side force is an
assumed proxy `0.5 * rho * crossWindDragAreaM2 * w * |w|` applied at the CG,
not a measured Cy (`docs/PHYSICS_AERO_STATUS.md` section 3).

## 4. Yaw, sideslip, and Reynolds dependence

- `Cd`, `Cl`, `Cs`, and the moment coefficients all depend on the aero sideslip
  angle `beta`. The AeroMap import stores coefficients on a grid over speed,
  `beta`, and ride height (`include/vehicle/aero.hpp:35-43`) and interpolates
  trilinearly. Beyond the declared validity domain, Scientific mode throws
  `std::domain_error` (no extrapolation); Exploratory mode clamps and flags.
- Reynolds-number caveat: `Cd` is Reynolds dependent. Wind-tunnel results at
  reduced scale or reduced speed do not transfer to full scale without Re
  matching. Full-scale CFD uses full-scale Re. Report the mesh/Re/turbulence
  model with the map (PRD `docs/PRD.md` 5.5); solver exit 0 is not a validity
  check.

## 5. EPA coastdown decomposition

EPA road-load force is a quadratic in speed:

```
F_road_load = A + B * v + C * v^2
A   (N)        constant: rolling resistance + driveline/bearing drag
B * v          speed-proportional mechanical losses
C * v^2        aerodynamic drag = 0.5 * rho * Cd * A * v^2
```

Only under the explicitly assumed decomposition above is
`C = 0.5 * rho * Cd * A` and `Cd * A = 2 * C / rho`. A fitted road-load polynomial
alone does not identify each physical loss term; do not turn its coefficients
into measured aerodynamic parameters without a justified separation method.
The cycle-energy CLI consumes total road-load A/B/C in SI
(N, N*s/m, N*s^2/m^2); see [cycle adapter](../../../adapters/cycle/README.md).
The EPA test-car original is acquired (O-004); baseline row identity, units,
coefficient interpretation and permitted use remain unresolved. See
[baseline status](../../../docs/BASELINE_PARAMETERS.md).

## 6. Provenance rules

- `Cd`, `Cl`, `Cs`, and moment coefficients may only come from
  `official_spec` (manufacturer data) or `measured` (wind tunnel). Never invent
  a coefficient. Missing data is recorded as missing (write "缺失"), not padded
  with an example value (AGENTS.md red line, PRD `docs/PRD.md` 5.1.1).
- A single Cd does not replace a six-component map (PRD `docs/PRD.md` 5.1.1).
  The `adapters/aero` example map is `provenance=assumed`, handwritten, not CFD,
  wind-tunnel, or manufacturer data (`adapters/aero/README.md`).

## 7. Application point: center of pressure vs CG

Aero lift and drag act at the center of pressure (CP), not the CG. The resulting
pitch (and roll/yaw) moment about the CG is the force times the lever arm from
CP to CG. In the AeroMap contract this is `M_CG = M_ref + r_ref x F`, where
`r_ref = CP - CG` (`include/vehicle/aero.hpp:10`, `src/aero.cpp:128-130`). Drag
acts in the body-X frame at the stated point, applied exactly once. A
CP ahead of or above the CG produces a pitch moment that must be added, not
folded into a modified Cd.

## 8. Project integration

- The six-component importer and opt-in extended planar consumer are implemented.
  REQ-004 replaces proxy Fx/Fy and applies CG Mz once; it rejects unsupported
  Fz/Mx/My and attitude domains. Default no-map behavior remains unchanged.
  Replace `crossWindDragAreaM2` when using the map; never add both force sources.
  See [current capability limits](../../../docs/PHYSICS_AERO_STATUS.md) and
  [adapter contract](../../../adapters/aero/README.md). Historical `aero.*` test
  results do not establish current execution or real-map validation.
- CFD runs offline to produce the map; it never runs inside a physics step
  (PRD `docs/PRD.md` 5.5, unidirectional coupling).
- `bodyWrench` (`src/aero.cpp:121-131`) already implements
  `qa = 0.5 * rho * v^2 * A`, force `qa * [cx, cy, cz]`, and moment transfer with
  `ql = qa * L_ref`. Reuse it; do not re-implement the cross product.
- Every aero force/moment states its frame (body), application point, and unit,
  applied once (AGENTS.md red line). Import converts SAE `Y right / Z down` to the
  body frame via `R = diag(1, -1, -1)` with `beta -> -beta`
  (`adapters/aero/README.md`).
- Vehicle-level aero validation (<= 5%) needs an authorized aero model through
  the full CFD + map workflow; still blocked (`docs/ACCEPTANCE_CONDITIONS.md`,
  `docs/PHYSICS_AERO_STATUS.md` section 6).
