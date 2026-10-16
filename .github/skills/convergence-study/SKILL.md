---
name: convergence-study
description: |-
  Use when verifying numerical convergence, choosing a time-step or grid resolution, computing observed order of accuracy, applying Richardson extrapolation or the grid convergence index (GCI), running manufactured-solution verification (MMS), or deciding a cost-vs-accuracy stopping point. Covers step refinement with ratio r>=1.3 (halving recommended), order estimation, extrapolated fine solutions, and this repo's frozen convergence gates in docs/ACCEPTANCE_CONDITIONS.md section 4.
  中文：用于验证数值收敛、选择时间步长或网格分辨率、计算实测精度阶、应用 Richardson 外推或网格收敛指数 (GCI)、运行制造解验证 (MMS)，或决定精度-代价的停止点。涵盖细化比 r>=1.3（推荐减半）的步长细化、阶数估计、外推细解，以及本仓库 docs/ACCEPTANCE_CONDITIONS.md 第 4 节的冻结收敛门槛。
compatibility: anthropics/skills open standard; GitHub Copilot CLI, OpenAI Codex, Claude Code
metadata:
  version: "1.0.0"
  author: "indigit-cat"
  project: "vehicle-digital-twin"
---

# Convergence Study

## When to use

Trigger on: "is the time step small enough", "grid convergence", "refinement study",
"order of accuracy", "Richardson", "GCI", "grid convergence index", "manufactured
solution", "MMS", "converged", "step size sensitivity". Use before accepting any
time-integrated or spatially discretized result as an engineering number.

## Repo gates (frozen, do not relax)

`docs/ACCEPTANCE_CONDITIONS.md` section 4, quoting `docs/PRD.md` section 7.1:

- 数值收敛 (numerical convergence): step `h`, `h/2`, `h/4`; last-two-level
  difference `<= 1%`.
- CFD: three grid levels; key coefficient last-two-level difference `<= 2%`.
- 解析力学 (analytic mechanics): position/velocity normalized max error `<= 0.1%`.
- 能量 (energy): closed system 10 s drift `<= 0.1%`.

Normalized error definition is frozen as:

```
err = |calc - ref| / max(|ref|, physical_scale)
```

The `physical_scale` and the absolute tolerance are written into the test before
running, never picked afterward. The repo test uses tolerance 0.01 with scale 1.0
for the 1% gate.

## Refinement ratio

Use a fixed geometric ratio `r >= 1.3` between consecutive levels. `r = 2`
(halving) is the default and is what the repo gate and test already use.

```
r = h_coarse / h_fine       must satisfy r >= 1.3

level 0: step h
level 1: step h / r
level 2: step h / r^2
```

Three levels are the minimum for an observed order. Two levels give a difference
but no way to estimate whether the sequence is converging or the rate.

## Observed order of accuracy

Given three solutions `f1`, `f2`, `f3` on steps `h`, `h/r`, `h/r^2`
(coarse, mid, fine), the observed order `p` is:

```
p = log( (f2 - f1) / (f3 - f2) ) / log(r)
```

Requirements:

- `(f2 - f1)` and `(f3 - f2)` must have the same sign. A sign flip means the
  sequence is not monotone; there is no valid order to report.
- `p` far from the formal order of the integrator (e.g. `~2` for midpoint,
  `~1` for Euler) signals an implementation bug, a non-smooth forcing term, or a
  discontinuity inside the interval, not a resolution problem.

C++20 sketch:

```cpp
#include <cmath>
#include <stdexcept>

// f1, f2, f3 = solutions on steps h, h/r, h/r^2 (coarse, mid, fine).
double observedOrder(double f1, double f2, double f3, double r) {
    const double d12 = f2 - f1;
    const double d23 = f3 - f2;
    if (d12 == 0.0 && d23 == 0.0) return 0.0;  // already exact to double precision
    if (d12 * d23 <= 0.0) throw std::domain_error("non-monotone: no order");
    return std::log(std::abs(d12 / d23)) / std::log(r);
}
```

## Richardson extrapolation

Two levels, known (or observed) order `p`, fine solution `f1` on step `h`, coarse
solution `f2` on step `r*h`:

```
f_exact ~= f1 + (f1 - f2) / (r^p - 1)
```

`f1` is the finer-grid solution, `f2` the coarser. The extrapolated value is a
higher-order estimate, not a measurement. It is not by itself acceptance evidence:
still record provenance and the gate pass/fail separately (red line: execution
completed is not scientific acceptance).

```cpp
double richardson(double fFine, double fCoarse, double r, double p) {
    return fFine + (fFine - fCoarse) / (std::pow(r, p) - 1.0);
}
```

## Grid convergence index (GCI)

Roache's GCI gives a % uncertainty band on the fine-grid solution.

```
e21   = |f2 - f1| / max(|f1|, physical_scale)     relative error, fine vs coarse
GCI   = Fs * e21 / (r^p - 1)

Fs = 1.25   three-grid, observed p
Fs = 3.0    two-grid, assumed p
```

Use `Fs = 1.25` only when `p` came from three levels. With two levels, assume the
formal order and use `Fs = 3.0`; the band is then a safety factor, not a proven
uncertainty. Report which case applied.

## Manufactured-solution verification (MMS)

MMS separates "is the discretization converging" from "is the code correct".
Procedure:

1. Pick a smooth analytic solution `u(x,t)` (no discontinuities in the domain).
2. Substitute it into the governing ODE/PDE; compute the forcing/source term
   `S = L(u)` analytically.
3. Run the solver on `S`; compare the numeric result to `u`.
4. Recover the order `p` across three levels.

If the recovered order matches the formal order, the implementation of the
operator is correct. If the order is wrong or the error plateaus, the bug is in
the code, not the mesh. For a vehicle model, MMS applies to the integrator and
force-accumulation operator (position/velocity/energy), not to empirical maps
that have no closed form.

## Cost-vs-accuracy stopping rule

Stop refining when both hold:

- The fine-grid GCI band (or the repo's last-two-level difference) is below the
  frozen gate (`1%` time step, `2%` CFD coefficient).
- The next level's cost exceeds its accuracy gain. Halving `dt` roughly doubles
  work per simulated second for longitudinal dynamics; halving each axis of a 3D
  grid multiplies cell count by 8.

Each extra level buys roughly a factor `r^p` of error reduction only while the
sequence is in the asymptotic range. If the observed order has not settled
(monotone and near formal `p`), do not extrapolate; refine further first.

## Repo convergence test (live reference)

`tests/simulation_tests.cpp`, function `convergence()`, registered as
`{"convergence", convergence}`. It is the executable form of the gate:

- Loops duration in `{1.013, 6.013}` and baseStep in `{0.01, 0.001}`.
- Steps `stepS = baseStep / 2^i` for `i = 0,1,2` (`h, h/2, h/4`).
- Quantities: `position_m`, `speed_m_s`, `work_J`, `dissipation_J`.
- Monotonicity: `fineDifference <= coarseDifference * 1.2 + 1e-8`.
- Gate: `near(results[1], results[2], 0.01, 1.0)` with message
  "h/h2/h4 last two levels differ <=1%".

Smooth benchmark (duration < 2.0 s) requires monotone refinement. The piecewise
torque law (duration 6.013 s) may be non-monotone; the test prints
"[UNVALIDATED] non-monotone torque/power transition; no smooth-order or
full-domain convergence claim" and does not treat it as a failure. A piecewise
transition is not a smooth-order benchmark: report it as unvalidated, never
claim a smooth order across the breakpoint.

## Evidence-card tie-in

Convergence results feed the evidence pre-registration pattern, not ad-hoc
acceptance. See `docs/evidence/EVD-002-method-draft.md` and
`docs/evidence/EVD-003-method-draft.md`:

- Freeze the method (quantities, tolerances, physical scale) before running.
  No post-hoc parameter tuning.
- Layered check: V1 center estimate -> V2 corner/band enumeration -> V4
  reverse-solve band self-consistency.
- Conclusions restricted to 达标 (pass) / 未验证 (unverified) / 诊断 (diagnostic).
  A non-monotone or order-mismatched run is 诊断 or 未验证, not a quiet pass.

Any precision claim about the twin must have an evidence card issued by
`twin-validation-pm` first (AGENTS.md independence rules).
