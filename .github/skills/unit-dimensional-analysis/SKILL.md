---
name: unit-dimensional-analysis
description: |-
  Use when checking dimensional homogeneity of an equation, converting units to SI, applying the Buckingham Pi theorem, deriving or selecting dimensionless groups (Reynolds, Strouhal, Froude, Mach), or auditing magic numbers for missing unit provenance. Covers the SI-only internal rule, unit conversion traps (kWh/mi vs kWh/100mi, mph vs m/s, g vs kg, lb/hp-h vs g/kWh), and this repo's unit and provenance red lines in AGENTS.md and docs/PRD.md section 5.1.1.
  中文：用于检查方程的量纲齐次性、把单位换算成 SI、应用 Buckingham Pi 定理、推导或选择无量纲数（Reynolds、Strouhal、Froude、Mach），或审计缺少单位来源的魔法数字。涵盖仅 SI 的内部规则、单位换算陷阱（kWh/mi vs kWh/100mi、mph vs m/s、g vs kg、lb/hp-h vs g/kWh），以及本仓库 AGENTS.md 与 docs/PRD.md 第 5.1.1 节的单位与来源红线。
compatibility: anthropics/skills open standard; GitHub Copilot CLI, OpenAI Codex, Claude Code
metadata:
  version: "1.0.0"
  author: "indigit-cat"
  project: "vehicle-digital-twin"
---

# Unit & Dimensional Analysis

## When to use

Trigger on: "units", "dimension", "dimensional analysis", "Buckingham Pi",
"dimensionless", "Reynolds number", "unit conversion", "magic number", "SI",
"homogeneity". Use before writing any physics expression, before importing
external data, and before accepting a constant whose unit is undocumented.

## SI-only internal rule (red line)

AGENTS.md red line: internal quantities are SI. No imperial units inside the
model. Convert at the adapter boundary and keep the original value, unit, and
conversion documented next to the SI result.

Base dimensions for this repo (mass-based, not force-based):

```
M = kilogram  kg
L = metre     m
T = second    s
```

Use the MLT system, not FLT. Force is a derived unit `N = kg*m/s^2` via
`F = m*a`. Mixing force-based and mass-based dimensions is the classic source of
a stray `g` factor.

## Dimensional homogeneity check

Every additive term in an equation must carry the same dimension. You cannot add
`m/s` to `m`. Audit: replace each symbol with its `[dimension]` and reduce each
term to a single `[dimension]`.

Worked example, drag force (from `include/vehicle/simulation.hpp`):

```
aeroForceN = -rho * CdA * (v - w) * |v - w| / 2

[rho]   = kg / m^3
[CdA]   = m^2
[v - w] = m/s
[v - w] = m/s

kg/m^3 * m^2 * m/s * m/s = kg * m / s^2 = N
```

Term reduces to N, so the expression is homogeneous. If a term reduced to
`kg/s^2`, the code has a missing length or velocity factor.

## Buckingham Pi theorem

For `n` dimensional variables and `k` independent base dimensions
(mechanics: `k = 3`, mass, length, time), there are `n - k` independent
dimensionless groups.

Workflow:

1. List every variable and its dimensions in MLT.
2. Pick `k` repeating variables that are dimensionally independent (not
   dimensionless, no two that combine to zero dimension).
3. For each remaining variable, form a group
   `Pi_i = variable * (repeating_1^a * repeating_2^b * repeating_3^c)` and solve
   `a,b,c` so the group has zero net dimension.
4. Check the groups are independent and report them.

Mechanics repeating-variable choices: for aero use `rho` (kg/m^3), `V` (m/s),
`L` (m). For a pendulum use `g` (m/s^2), `L` (m), `m` (kg).

## Dimensionless groups for vehicle dynamics

```
Reynolds    Re = rho * V * L / mu         inertia vs viscosity; dominant for aero
Strouhal    St = f * L / V                unsteady shedding / wake frequency
Froude      Fr = V / sqrt(g * L)          inertia vs gravity; free surface / slosh
Mach        Ma = V / a                    compressibility; a ~= 343 m/s (sea level 20 C)
```

Vehicle relevance:

- `Re`: primary aero similarity group; scale-model tests match `Re` where
  possible.
- `St`: vortex shedding behind the body; relevant to unsteady aero and buffeting.
- `Fr`: rarely dominant for road vehicles (no free surface), but governs fuel
  slosh and any gravity-wave effects.
- `Ma`: road speeds give `Ma << 1`, so incompressible flow is a valid assumption.
  Do not carry `Ma` terms into a road-speed model without justification.

## Unit conversion traps (exact SI values)

```
1 kWh/mi     = 3.6e6 J / 1609.344 m          = 2236.94 J/m
1 kWh/100mi  = 22.3694 J/m                     (EPA energy-intensity convention)
1 mph        = 0.44704 m/s
100 km/h     = 27.7777... m/s
g            = 9.80665 m/s^2                  (standard gravity; not a mass unit)
1 lb/(hp*h)  = 608.277 g/kWh                  (specific fuel consumption)
1 rpm        = 2*pi/60 rad/s = 0.10472 rad/s
```

The worst trap is `kWh/100mi` vs `kWh/mi`, a factor of 100. EPA reports energy
intensity in `kWh/100mi`. This repo stores the Tesla Model 3 RWD 2024 EPA label
as `25.4472 kWh/100mi -> 25.4472 * 3.6e6 / 160934.4 = 569.2376521 J/m` in
`docs/BASELINE_PARAMETERS.md` section 5, backed by
`data/baseline/tesla-model3-rwd-2024-us.params`.

Other traps:

- `g` vs `kg`: a factor of 1000, plus `g` doubles as the gravity constant.
  Name the constant `GRAVITY_MPS2` or `g0`, never bare `g`; spell mass in `kg`.
- `mph` vs `m/s`: the repo README uses `--initial-speed 27.7777777778` for
  100 km/h; a bare `27.7` without unit is ambiguous.
- `lb/(hp*h)` vs `g/kWh`: turbo GDI best BSFC is `240-270 g/kWh` (31-35% thermal
  efficiency), gasoline cycle average `~322 g/kWh` (~25%). Feeding an imperial
  BSFC into an SI energy model is off by `608.277`.
- `J` vs `kWh`: `1 kWh = 3.6e6 J` (3600 s * 1000 W). `W` (power) vs `Wh`
  (energy) confusion is a separate factor-of-3600 error.
- `rpm` vs `rad/s`: shaft speed in the model is `shaftSpeedRadS`.

## Magic-number rule

Every numeric literal with a physical meaning carries its unit, either as a
comment or, better, as a unit-suffixed name. The repo convention is unit suffixes
in identifiers, from `include/vehicle/simulation.hpp`:

```
massKg, wheelRadiusM, dragAreaM2, airDensityKgM3, initialSpeedMps,
durationS, stepS, windMps
driveForceN, brakeForceN, aeroForceN, rollingForceN, normalForceN, gravityForceN
shaftSpeedRadS, shaftTorqueNm, wheelAngleRad
mechanicalPowerW, kineticEnergyJ, workJ, dissipatedEnergyJ, energyResidualJ
```

A literal like `0.001` is only acceptable with a unit comment `// s`; a literal
`1600` is only acceptable with `// kg`. Prefer named constants:

```cpp
constexpr double GRAVITY_MPS2 = 9.80665;      // m/s^2, standard gravity
constexpr double AIR_DENSITY_KGM3 = 1.225;    // kg/m^3, sea level 15 C
constexpr double STEP_S = 0.001;              // s, base integration step
```

## Repo ties

- AGENTS.md red line: internal quantities SI; each force/moment writes its
  coordinate frame, application point, and unit, and is applied exactly once.
  The `SimulationSnapshot` force fields (`gravityForceN` etc.) document frame
  and point in comments, never in a bare number.
- Provenance of unit-bearing constants: `docs/PRD.md` section 5.1.1 requires one
  of `official_spec` / `measured` / `calibrated` / `estimated` / `assumed`,
  plus unit and source. Missing data is written "缺失" (missing), never filled
  with a guessed manufacturer value.
- `docs/BASELINE_PARAMETERS.md` section 5 stores each value with a `unit` column
  in a five-column TSV (`name/value/unit/provenance/source`); dimensionless is
  `1`, missing is `missing`. The adapter rejects non-SI units, missing
  provenance, and non-finite numbers (`adapters/params/README.md`).
- The conversion `25.4472 * 3.6e6 / 160934.4 = 569.2376521 J/m` is recorded with
  its source and the original EPA value, so the arithmetic is re-checkable via
  `tools/verify-baseline-epa.py`.
