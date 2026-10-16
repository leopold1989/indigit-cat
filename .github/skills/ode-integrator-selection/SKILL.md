---
name: ode-integrator-selection
description: |-
  Use when selecting or reviewing an ODE integrator for vehicle dynamics: choosing among explicit RK4, adaptive Dormand-Prince 5(4), implicit (BDF / backward Euler), and symplectic velocity-Verlet, estimating stiffness ratio, computing a step-doubling or embedded error estimate, or handling event detection. Triggers: integrator, ODE solver, time integration, time stepping, RK4, Runge-Kutta, Dormand-Prince, RK45, DP5, adaptive step, step size control, implicit, BDF, backward Euler, stiff, stiffness ratio, symplectic, velocity-Verlet, Verlet, energy drift, Hamiltonian, real-time, substepping, event detection, discontinuity, gear shift, torque cut, braking, zero-speed event.
  中文：用于为车辆动力学选择或复核 ODE 积分器：在显式 RK4、自适应 Dormand-Prince 5(4)、隐式（BDF / 后向欧拉）和辛 velocity-Verlet 之间选择，估计刚性比，计算步长加倍或嵌入误差估计，或处理事件检测。触发词：积分器、ODE 求解器、时间积分、时间步进、RK4、Runge-Kutta、Dormand-Prince、RK45、DP5、自适应步长、步长控制、隐式、BDF、后向欧拉、刚性、刚性比、辛、velocity-Verlet、Verlet、能量漂移、哈密顿、实时、子步进、事件检测、不连续、换挡、扭矩切断、制动、零速事件。
compatibility: "Copilot CLI, Codex; C++20 project"
metadata:
  unit-system: SI
  frame: right-handed Z-up, body X forward, Y left
  status: active
---

# When to use

Pick or review the time integrator for a vehicle dynamics ODE system. Use this when
choosing between explicit and implicit methods, sizing a fixed step, adding error
control, or deciding whether the problem is stiff or energy-critical. Applies to
longitudinal, lateral (bicycle), tire, thermal, and multibody states.

# Selection procedure

Walk this tree in order. The first branch that matches decides the method.

1. Energy conservation is the goal (Hamiltonian system, no dissipation, long-duration
   orbit or closed-system energy audit). Pick symplectic velocity-Verlet. It bounds
   energy drift linearly in time instead of letting it grow, and it preserves phase-space
   structure. Do not use it for dissipative tire/thermal states.

2. The system is stiff (fast decay mixed with slow dynamics, e.g. tire slip relaxation,
   thermal time constants, or high-rate constraint terms). Pick an implicit method
   (backward Euler, or BDF2+ for higher order). A-stable / L-stable methods allow the
   step to follow the slow physics instead of the fastest eigenvalue.

3. Real-time fixed step is required (interactive reduced-order mode, 1 ms public step).
   Pick explicit RK4, or adaptive Dormand-Prince 5(4) capped by a conservative
   stiffness-derived ceiling. No Newton solve, no unbounded iteration, deterministic
   per-step cost.

4. Smooth non-stiff general problem with a target tolerance. Pick adaptive
   Dormand-Prince 5(4) with embedded error control.

Default for this repo, reduced-order interactive: explicit RK4 (lateral, `include/vehicle/lateral.hpp`)
and Dormand-Prince 5(4) with a fixed stiffness ceiling (extended, `src/extended.cpp`).
Legacy 1DOF uses scalar implicit midpoint, `include/vehicle/simulation.hpp`.

# Key formulas (ASCII math)

Stiffness ratio (eigenvalue spread of the linearized Jacobian J = df/dy):

    S = |lambda_max| / |lambda_min|        (|.| = |Re| when using decay rates)

Rule of thumb: S > 1e3 to 1e6 means stiff. A system is stiff when the step needed
for stability is far smaller than the step needed for accuracy. Practical detection
in this repo is rate-based, not eigenvalue-based: see `microstepCeiling()` in
`src/extended.cpp`, which computes the fastest linear rate and caps the microstep at
`0.8 / rate`.

Stability function for a scalar test problem y' = lambda y with step h. Let z = lambda*h.

    explicit Euler : G(z) = 1 + z                stable iff |G| <= 1
    RK4            : G(z) = 1 + z + z^2/2 + z^3/6 + z^4/24
    backward Euler : G(z) = 1 / (1 - z)          |G| < 1 for all Re(z) < 0 (A-stable)

Explicit methods need |z| inside their stability region; implicit methods do not.
When |lambda_max| * h leaves the explicit region, switch to implicit or shrink h.

Embedded error estimate (Dormand-Prince 5(4), used in `src/extended.cpp` `trial()`):

    y5 = y + h * sum_j b5_j k_j
    y4 = y + h * sum_j b4_j k_j
    err = h * sum_j (b5_j - b4_j) k_j        (vector, per state)

Step-doubling error estimate (Richardson, alternative when no embedded pair exists):

    err = (y_{h} - y_{2h}) / (2^p - 1)      p = order of the method

Convergence order check (matches `docs/LATERAL_MODEL.md` §3 `convergence_order` test):

    ratio = e(dt) / e(dt/2)   ideally 2^p    RK4 -> 16, accepted >= 8

Velocity-Verlet (symplectic, order 2). Positions x, velocities v, accelerations a = F/m:

    v(n+1/2) = v(n) + 0.5 * dt * a(x(n))
    x(n+1)   = x(n) + dt * v(n+1/2)
    a(n+1)   = F(x(n+1)) / m
    v(n+1)   = v(n+1/2) + 0.5 * dt * a(n+1)

# C++20 template snippet

Do not put `std::function` in the hot loop. Accept the derivative as a template
callable so the compiler inlines it. Concept-constrained, std::array state.

```cpp
#include <array>
#include <concepts>
#include <cstddef>

// Fixed-size state; DIM set at compile time so std::array is stack-allocated.
template <std::size_t N>
using State = std::array<double, N>;

// Any callable deriv(state, t) -> State<N>. No type erasure in the inner loop.
template <std::size_t N, typename Deriv>
    requires std::invocable<Deriv, const State<N>&, double>
State<N> rk4_step(const State<N>& y, double t, double h, Deriv&& deriv)
{
    const State<N> k1 = deriv(y, t);
    State<N> tmp{};
    for (std::size_t i = 0; i < N; ++i) tmp[i] = y[i] + 0.5 * h * k1[i];
    const State<N> k2 = deriv(tmp, t + 0.5 * h);
    for (std::size_t i = 0; i < N; ++i) tmp[i] = y[i] + 0.5 * h * k2[i];
    const State<N> k3 = deriv(tmp, t + 0.5 * h);
    for (std::size_t i = 0; i < N; ++i) tmp[i] = y[i] + h * k3[i];
    const State<N> k4 = deriv(tmp, t + h);
    State<N> out{};
    for (std::size_t i = 0; i < N; ++i)
        out[i] = y[i] + h * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]) / 6.0;
    return out;
}
```

This mirrors the fixed RK4 in `src/lateral.cpp` `advance()` (lines 84-108), which
inlines `derivatives()` directly instead of a lambda.

# Failure modes and triage

- Energy drift grows linearly with an explicit method on a conservative system.
  Symptom: closed-system energy error passes the 0.1%/10s gate only by shrinking h
  far below what the problem needs. Fix: velocity-Verlet for the Hamiltonian part.

- Step explosion on stiff states. Symptom: adaptive solver rejects almost every step,
  or the embedded error refuses to converge below the ceiling. Fix: implicit method,
  or the stiffness-derived fixed ceiling used in `src/extended.cpp`.

- Gear shift / torque cut discontinuities. Symptom: embedded error spikes at the
  piecewise point, refinement does not help monotonically. Do not claim convergence
  across the discontinuity. Evaluate the derivative after the event with a fresh
  start; report non-monotone refinement explicitly (see `docs/ACCEPTANCE_CONDITIONS.md`
  §4 convergence gate, UNVALIDATED at segment points).

- Braking zero-speed event stepped over. Symptom: speed changes sign in one step.
  Fix: bracketed event handling. Detect sign change of v, roll back to the previous
  accepted state, bisect the step to the zero-speed point, commit, then restart
  from the holding state. This matches the legacy implicit-midpoint stopping logic
  in `include/vehicle/simulation.hpp` (lines 82-85).

- Non-finite candidate state. Guard with `std::isfinite` on every stage result and
  before commit, as `src/lateral.cpp` lines 88-92 and `src/extended.cpp` `checkState()`
  do. Fail explicitly, retain the last accepted snapshot.

# Project integration

- Energy gate: closed system 10 s drift <= 0.1% (`docs/ACCEPTANCE_CONDITIONS.md` §4).
  Symplectic choice directly serves this gate for conservative subproblems.

- Convergence gate: h, h/2, h/4 last-two-step difference <= 1%
  (`docs/ACCEPTANCE_CONDITIONS.md` §4). RK4 on `docs/LATERAL_MODEL.md` targets
  observed order >= 8 (ideal 16).

- Real-time gate: 600 s simulation at 1 ms step with wall-clock ratio >= 1
  (`docs/ACCEPTANCE_CONDITIONS.md` §3). Fixed-step explicit methods with a bounded
  per-step cost satisfy this; Newton-solved implicit methods risk violating the
  16.7 ms frame budget (§2) if the iteration count is unbounded.

- Lateral model: fixed RK4, `include/vehicle/lateral.hpp` `advance()`, validated by
  `lateral.*` CTest cases (see `docs/LATERAL_MODEL.md`).

- Extended model: Dormand-Prince 5(4) with embedded error plus stiffness-derived
  fixed ceiling, `src/extended.cpp` `trial()` and `microstepCeiling()`. Per-state
  absolute tolerances are set inside `trial()` (1e-9 motion, 1e-7 thermal, 1e-5 energy).

# See also

- `numerical-stability` - CFL, von Neumann, stiffness detection, Kahan summation
- `convergence-study` - Richardson extrapolation, observed order, grid convergence index
- `unit-dimensional-analysis` - SI internal quantities, dimensional homogeneity
- `uncertainty-propagation` - error bars on time-integrated quantities
- `linear-algebra-solvers` - direct vs iterative solves for the implicit steps
