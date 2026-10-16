---
name: numerical-stability
description: |-
  Use when diagnosing or preventing numerical instability, CFL violations, stiffness, ill-conditioned matrices, catastrophic cancellation, floating-point round-off, or NaN/Inf in the C++20 vehicle digital twin. Triggers: numerical stability, CFL condition, von Neumann, amplification factor, stability region, stiffness, stiffness ratio, condition number, conditioning, ill-conditioned, catastrophic cancellation, floating point, round-off, double precision, NaN, Inf, overflow, underflow, isfinite, Kahan summation, compensated summation, energy accounting, unstable, divergence, time step too small.
  中文：用于诊断或预防 C++20 车辆数字孪生中的数值不稳定、CFL 违例、刚性、病态矩阵、灾难性抵消、浮点舍入或 NaN/Inf。触发词：数值稳定性、CFL 条件、von Neumann、放大因子、稳定域、刚性、刚性比、条件数、条件、病态、灾难性抵消、浮点、舍入、双精度、NaN、Inf、溢出、下溢、isfinite、Kahan 求和、补偿求和、能量记账、不稳定、发散、时间步长过小。
compatibility: "Copilot CLI, Codex; C++20 project"
metadata:
  unit-system: SI
  frame: right-handed Z-up, body X forward, Y left
  status: active
---

# When to use

Diagnose or prevent numerical failure in physics evaluation and time stepping. Use
this when a run produces NaN/Inf, when results diverge under step refinement, when
an energy budget no longer balances, or when a solver stalls on an ill-conditioned
matrix. All internal quantities are SI and double precision.

# CFL condition

Explicit advection and diffusion steps are conditionally stable. The step must stay
below the Courant-Friedrichs-Lewy bound.

    advection : h <= C * dx / |v|      C ~ 1, v = fastest signal speed
    diffusion : h <= dx^2 / (2 * D)    D = diffusion coefficient

In vehicle dynamics the analogue is the fastest linear rate in the system. The repo
encodes this directly as a stiffness-derived microstep ceiling in `src/extended.cpp`
`microstepCeiling()`: compute the dominant rate (tire slip rate, thermal time
constant, turbo lag, engine-brake rate) and cap the step at `0.8 / rate`.

# von Neumann amplification factor

Linear stability of a scheme for the test problem y' = lambda y with z = lambda*h.
The scheme is stable where the amplification factor G satisfies |G| <= 1.

    explicit Euler : G = 1 + z
    RK4            : G = 1 + z + z^2/2 + z^3/6 + z^4/24
    backward Euler : G = 1 / (1 - z)      A-stable: |G| < 1 for all Re(z) < 0

A real negative eigenvalue lambda (decay) with |lambda| * h > 2 blows up explicit
Euler. Cross-check any new explicit scheme this way before trusting a step size.

# Stiffness ratio detection

    S = |lambda_max| / |lambda_min|     (Jacobian eigenvalue spread)

Stiff when S >> 1 (often 1e3 to 1e6) and the step is limited by stability, not
accuracy. Eigenvalues may be expensive to compute; in this repo the practical test
is rate-based: if the fastest rate times h exceeds the explicit stability bound, the
subsystem is stiff and needs a smaller microstep or an implicit method. See
`ode-integrator-selection` for the method switch.

# Matrix condition number

    kappa(A) = ||A|| * ||A^-1||

Condition number governs how much relative error in b or A is amplified in solving
A x = b:

    rel_error(x) ~ kappa(A) * (rel_error(A) + rel_error(b))

kappa near 1e15 in double precision means the solve is numerically singular. Before
blaming the solver, check whether the matrix itself is nearly singular (repeated
rows, unconstrained DOF, zero pivot). See `linear-algebra-solvers` for pivoting and
iterative refinement.

# Catastrophic cancellation

Subtracting two nearly equal numbers loses most significant digits. Relative error
amplifies when the true difference is small compared to the operands.

    a - b        dangerous when a ~= b
    b^2 - 4ac    discriminant near zero (quadratic roots)

Mitigations:

- Reorder to add same-sign terms first.
- Use `std::hypot(x, y)` instead of `sqrt(x*x + y*y)`.
- Compute a difference in factored form, e.g. roots via
  `x1 = (-b - sign(b)*sqrt(D)) / (2a)` then `x2 = c / (a * x1)`.
- Accumulate long sums with compensated summation (below).

This matters for energy accounting: the residual is a difference of large
near-equal terms, `initialK - workJ + dissipatedEnergyJ`, in
`src/extended.cpp` (line 523-524). If the budget does not close to 1e-10, suspect
cancellation, not the integrator.

# Compensated (Kahan) summation

Reduces floating-point error in running sums from O(n) to O(1) terms. Use for
long energy or work accumulations.

```cpp
double kahan_sum(std::span<const double> xs)
{
    double sum = 0.0;
    double c = 0.0;               // running compensation for lost low bits
    for (double x : xs) {
        const double y = x - c;   // correct x by the lost part
        const double t = sum + y; // may round
        c = (t - sum) - y;        // recover what was lost
        sum = t;
    }
    return sum;
}
```

Neumaler / pairwise summation is a simpler alternative: sum adjacent pairs
recursively so operands stay close in magnitude.

# NaN / Inf triage ladder

When a run yields NaN/Inf, walk this ladder top to bottom before changing the math.

1. Check units. A mixed-unit input (e.g. km/h fed as m/s, kPa as Pa, kN as N)
   produces magnitudes that overflow or underflow. Every internal quantity is SI;
   conversions happen only at the adapter boundary (`adapters/`).

2. Check dt. A step that violates CFL or the stiffness ceiling explodes a
   derivative. Confirm the microstep ceiling, not the public 1 ms step, bounds the
   fastest rate.

3. Check conditioning. A near-singular matrix or a catastrophic cancellation turns
   a valid formula into noise. Inspect kappa and look for `a - b` with `a ~= b`.

4. Check the source. A bad parameter (negative mass, zero inertia, out-of-domain
   tire lookup) feeds a singular term into an otherwise stable formula. The repo
   validates parameters up front (`std::invalid_argument`) and guards state with
   `std::isfinite`.

# std::isfinite guards

Check finiteness before every commit, never after the fact. Repo convention:

- `src/lateral.cpp` lines 88-92: reject non-finite inputs and state.
- `src/extended.cpp` `checkState()` (lines 435-455): reject non-finite candidates,
  then enforce physical domains (speed [0,200] m/s, wheel [0,10000] rad/s,
  temperature [200,550] K, boost [0,1], non-negative energy integrals).

Pattern: evaluate a trial step, `std::isfinite` every component, domain-check, then
commit atomically. On failure, throw and retain the last accepted snapshot. Never
silently clamp a NaN into a plausible default.

# Project integration

- Unit/math gate: double-precision normalized error <= 1e-10
  (`docs/ACCEPTANCE_CONDITIONS.md` §4). Cancellation and rounding are the usual
  reason this gate fails on a correct-looking formula.

- Energy accounting: the extended model sums signed external work and dissipation
  and checks the residual closes (see `src/extended.cpp` lines 491, 523-524).
  Use compensated summation for these accumulations.

- Frame budget: P95 <= 16.7 ms (`docs/ACCEPTANCE_CONDITIONS.md` §2). Stability work
  must be bounded. No unbounded Newton/line-search iteration inside a frame; prefer
  the fixed-ceiling microstep or a direct solve with a fixed iteration cap.

- Real-time gate: 600 s at 1 ms step with ratio >= 1 (`docs/ACCEPTANCE_CONDITIONS.md`
  §3). A scheme that frequently shrinks h under error control can silently violate
  this; fixed-step explicit methods keep per-step cost constant.

# See also

- `ode-integrator-selection` - method choice, stiffness ratio, event detection
- `convergence-study` - refine h and confirm observed order instead of trusting one run
- `unit-dimensional-analysis` - SI consistency, dimensional homogeneity, unit checks
- `uncertainty-propagation` - round-off vs input uncertainty separation
- `linear-algebra-solvers` - condition number, pivoting, ill-conditioned solves
