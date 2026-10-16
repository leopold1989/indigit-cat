---
name: tire-model-pacejka
description: |-
  Use when implementing, calibrating, fitting, or reviewing a Magic Formula Pacejka MF5.2/MF6.1 tire model for the C++20 vehicle digital twin. Covers pure longitudinal force Fx, pure lateral force Fy, self-aligning moment Mz, combined-slip weighting functions Gxa/Gyk, coefficient semantics (B stiffness, C shape, D peak, E curvature, Sh/Sv offsets, camber), fitting constraints (E <= 1, D proportional to Fz), ISO/SAE sign conventions, kN-to-SI unit conversion, and wiring tire forces into vehicle dynamics with explicit frame, application point, and provenance. Triggers: tire model, Pacejka, Magic Formula, MF5.2, MF6.1, slip angle, slip ratio, longitudinal slip, lateral slip, combined slip, cornering stiffness, self-aligning moment, pneumatic trail, tire force, tire fitting, tire coefficient, tire calibration.
  中文：用于为 C++20 车辆数字孪生实现、标定、拟合或复核 Magic Formula Pacejka MF5.2/MF6.1 轮胎模型。涵盖纯纵向力 Fx、纯侧向力 Fy、回正力矩 Mz、联合滑移加权函数 Gxa/Gyk、系数语义（B 刚度、C 形状、D 峰值、E 曲率、Sh/Sv 偏移、外倾）、拟合约束（E<=1，D 与 Fz 成正比）、ISO/SAE 符号约定、kN 到 SI 单位换算，以及把轮胎力接入车辆动力学并写明坐标系、作用点和来源。触发词：轮胎模型、Pacejka、Magic Formula、MF5.2、MF6.1、侧偏角、滑移率、纵向滑移、侧向滑移、联合滑移、侧偏刚度、回正力矩、气胎拖距、轮胎力、轮胎拟合、轮胎系数、轮胎标定。
compatibility: C++20
metadata:
  formula: Magic Formula MF5.2 / MF6.1 (Pacejka 2002, 2006)
  frame: body X forward, Y left, Z up (ISO Z-up tire axis)
  provenance: official_spec | measured | calibrated | estimated | assumed
---

# Magic Formula tire model (Pacejka MF5.2 / MF6.1)

Reference for coding agents working on the vehicle digital twin. The current repo
tire is a demo envelope `limit * tanh(tireStiffnessN * slipRatio / limit)`
(`src/extended.cpp:291`, `src/extended.cpp:316`), NOT calibrated Pacejka (see
`docs/PHYSICS_AERO_STATUS.md` section 2). This skill describes the scientific
target model for M2 combined-slip and its fit/validation discipline.

## 1. Frames and sign conventions

- Repo body frame (`docs/ARCHITECTURE.md` 4.2, AGENTS.md red line): right-handed,
  X forward, Y left, Z up. SI units. Left turn is positive yaw rate; positive
  slip angle generates a force in +Y in this frame.
- Tire axis (ISO Z-up): X rolling direction (forward), Y lateral (left), Z up.
  Matches the repo body frame when the tire points forward. SAE uses Y right
  (and Z down), so SAE tire data must be converted: `Fy -> -Fy`, `Mz -> -Mz`,
  `alpha -> -alpha` before use in this repo.
- Slip angle `alpha` (rad): `alpha = atan2(-v_y, |v_x|)` or linearized
  `alpha = -v_y / |v_x|`. The repo lateral layer uses
  `alpha_f = delta - (v_y + a*r)/v_x` (`docs/LATERAL_MODEL.md` section 1).
- Longitudinal slip ratio `kappa` (dimensionless), repo form
  (`src/extended.cpp:283-285`):
  `kappa = (r*omega - v) / max(|v|, slipRegularizationMps)`.
  Driving `kappa > 0` (wheel overspeeds body), braking `kappa < 0`.

## 2. Units and conversion (state every conversion)

Literature MF coefficients use kN forces, rad angles, Fz in kN. The repo stores
internal quantities in SI (N, rad, N for force). Convert once at import/fit time:

- force peak/shift: `D[N] = D[kN] * 1000`, `Sv[N] = Sv[kN] * 1000`.
- stiffness: `K[N/rad] = K[kN/rad] * 1000`.
- camber coefficient: `pKy3 [1/rad]` unchanged (dimensionless per radian).
- Fz0 nominal load: `Fz0[N] = Fz0[kN] * 1000`.
- Everything else (B, C, E, Sh, slip, angle) is dimensionless or rad, unchanged.

Never mix kN coefficients with N loads inside a physics step. Store the unit in
the parameter record and assert it on import.

## 3. Pure longitudinal force Fx

```
kx = kappa + Shx
Fx0 = Dx * sin(Cx * atan(Bx * kx - Ex * (Bx * kx - atan(Bx * kx)))) + Svx
```

- `Bx = Kxk / (Cx * Dx)`, longitudinal slip stiffness
  `Kxk = Fz * (pKx1 + pKx2*dfz) * exp(pKx3*dfz)`.
- `Cx` shape factor, fixed ~1.65 for longitudinal force.
- `Dx = (pDx1 + pDx2*dfz) * Fz`, peak factor proportional to load.
- `Ex` curvature, must satisfy `Ex <= 1`.
- `dfz = (Fz - Fz0) / Fz0` normalized load increment.
- Camber contribution enters through a `Kxk`/`Dx` modifier or a
  `gamma`-dependent shift when used.

## 4. Pure lateral force Fy

```
ay = alpha + Shy
Fy0 = Dy * sin(Cy * atan(By * ay - Ey * (By * ay - atan(By * ay)))) + Svy
```

- `By = Kya / (Cy * Dy)`, cornering stiffness
  `Kya = pKy1 * Fz0 * sin(2 * atan(Fz / (pKy2 * Fz0))) * (1 - pKy3 * |gamma|)`.
- `Cy` shape factor, fixed ~1.30 for lateral force.
- `Dy = (pDy1 + pDy2*dfz) * Fz`, peak factor proportional to load.
- `Ey <= 1`; `Shy`, `Svy` account for ply steer and conicity.
- `gamma` is camber angle (rad); positive camber in the chosen axis reduces
  cornering stiffness magnitude via `(1 - pKy3 * |gamma|)`.

## 5. Self-aligning moment Mz

```
t  = Dt * cos(Ct * atan(Bt * at - Et * (Bt * at - atan(Bt * at)))) * cos(alpha)
Mzr = Dr * cos(arctan(Br * ar))          # residual moment
Mz = -t * Fy0 + Mzr
```

- `t` is pneumatic trail (m), positive value; `-t * Fy0` is the aligning moment
  with the ISO sign convention (positive Mz tends to reduce slip angle).
- `Dt`, `Ct`, `Bt`, `Et` describe trail vs slip angle; `Dr`, `Br` describe the
  residual (ply steer/conicity) moment.

## 6. Combined slip (MF6.1)

Weighting functions reduce each pure force under combined slip:

```
alpha_s = alpha + SHxa
kappa_s = kappa + SHyk
Bxa = rBx1 * cos(arctan(rBx2 * kappa))
Gxa = cos(Cxa * atan(Bxa * alpha_s - Exa * (Bxa * alpha_s - atan(Bxa * alpha_s))))
Gyk = cos(Cyk * atan(Byk * kappa_s - Eyk * (Byk * kappa_s - atan(Byk * kappa_s))))
Fx = Gxa * Fx0
Fy = Gyk * Fy0
```

Alternative arctangent combination via theoretical slip quantities (verify sign
against the chosen axis before use):

```
sigx = kappa / (1 + kappa)
sigy = tan(alpha) / (1 + kappa)
sigma = sqrt(sigx^2 + sigy^2)
Fx = (sigx / sigma) * Fx0(sigma)
Fy = (sigy / sigma) * Fy0(sigma)
```

Combined-slip aligning moment also shifts with the longitudinal force:
`Mz = -t * Fy_combined + Mzr + s * Fx`, where `s` is a trail offset.

## 7. Coefficient semantics (summary)

| Symbol | Meaning | Constraint |
|---|---|---|
| B | stiffness factor, `B = K / (C * D)` | derived, not fit directly |
| C | shape factor | fixed per force type (~1.65 Fx, ~1.30 Fy) |
| D | peak factor, `D = (pD1 + pD2*dfz) * Fz` | `D > 0` for `Fz > 0` |
| E | curvature factor | `E <= 1` |
| Sh, Sv | horizontal / vertical shifts | offset ply steer, conicity, rolling resistance |
| gamma terms | camber dependence | rad, dimensionless-per-rad coefficients |

## 8. Fitting constraints and checks

- Peak factor must scale with load: `D = (pD1 + pD2*dfz) * Fz`; never a constant.
- Curvature `E <= 1`, else the curve folds back (negative slope at large slip)
  and is non-physical.
- Monotonicity: check `dFx/dkappa >= 0` and `dFy/dalpha >= 0` near the origin and
  through the operating slip range; reject sets that go non-monotonic inside the
  validity domain.
- `C` should not be freely fit to collapse into another parameter; hold it at the
  literature value for the force type.
- Sign convention: force outputs must match the repo frame (section 1). Test both
  slip signs and both camber signs.
- Fit on one dataset, validate on a disjoint holdout (AGENTS.md red line: the same
  data cannot be both calibration and validation).
- Report coefficient confidence intervals; do not claim engineering-grade accuracy
  from an unvalidated fit (PRD `docs/PRD.md` 5.4, 7.1).

## 9. C++20 snippet: pure lateral force Fy0

```cpp
// Pure lateral force (SI: N). alpha in rad, Fz in N.
#include <cmath>
#include <stdexcept>

namespace vehicle::tire {

struct FyCoeffs {
    double c = 1.30;   // shape factor (fixed for lateral)
    double d = 0.0;    // peak factor D = (pDy1 + pDy2*dfz) * Fz, N
    double e = 0.0;    // curvature factor, <= 1
    double sh = 0.0;   // horizontal shift, rad
    double sv = 0.0;   // vertical shift, N
};

double pureFy(double alphaRad, const FyCoeffs& k) {
    if (k.e > 1.0) {
        throw std::domain_error("curvature E must be <= 1");
    }
    const double ay = alphaRad + k.sh;
    const double bay = k.b * ay;                 // B supplied by caller as K/(C*D)
    const double core = k.d * std::sin(
        k.c * std::atan(bay - k.e * (bay - std::atan(bay))));
    return core + k.sv;
}

}  // namespace vehicle::tire
```

`k.b` is derived from cornering stiffness `Kya` and peak `D` as
`B = Kya / (C * D)`. Derive `Kya`, `Dy`, and camber reduction in the caller so
load and camber dependence stay explicit.

## 10. Project integration

- AGENTS.md red line: every tire force states its frame (vehicle or tire), its
  application point (contact patch), its unit, and is applied exactly once. The
  current placeholder applies the axle force once at the aggregated axle contact
  (`src/extended.cpp`); a Pacejka replacement must keep single ownership and never
  double-count against rolling/drive torques.
- Lateral integration: `docs/LATERAL_MODEL.md` uses linear tires
  `Fyf = Cf * alpha_f`, `Fyr = Cr * alpha_r` with cornering stiffness in N/rad
  (`include/vehicle/lateral.hpp:22-23`). A nonlinear MF layer replaces the linear
  cornering stiffness above ~5 deg slip / ~0.4 g lateral acceleration, beyond the
  linear model validity domain.
- Provenance (PRD `docs/PRD.md` 5.1.1, AGENTS.md): tire coefficients are
  `estimated` or `calibrated` only. No vendor data means `missing` (write "缺失"),
  never a fabricated `official_spec`. The repo has no authorized tire curve yet
  (`docs/BASELINE_PARAMETERS.md`).
- Validation status is independent of provenance: CTest/analytic pass is not
  vehicle validation. Vehicle-level <= 5% error needs authorized reference data,
  still blocked (`docs/ACCEPTANCE_CONDITIONS.md`).
