---
name: linear-algebra-solvers
description: |-
  Use when solving linear systems, least-squares fits, matrix factorizations, pseudo-inverses, or condition-number checks in the vehicle digital-twin; when choosing a direct vs iterative solver; when a matrix is ill-conditioned, near-singular, or stiff; when scaling or preconditioning before a solve; when deciding between LU, Cholesky/LDLT, QR, SVD, CG, or GMRES in Eigen; when handling near-singular tire-slip Jacobians or calibration least-squares fits. Covers Eigen 3.4.1 usage, avoiding explicit matrix inverses, and the 1e-10 / 1e-6 / 1% acceptance tolerances.
  中文：用于在车辆数字孪生中求解线性方程组、最小二乘拟合、矩阵分解、伪逆或条件数检查；在直接法与迭代法之间选择；当矩阵病态、接近奇异或刚性时；在求解前做缩放或预处理；在 Eigen 的 LU、Cholesky/LDLT、QR、SVD、CG、GMRES 之间选择；处理接近奇异的轮胎滑移 Jacobian 或标定最小二乘拟合。涵盖 Eigen 3.4.1 用法、避免显式求逆，以及 1e-10 / 1e-6 / 1% 验收容差。
compatibility: requires C++20 and Eigen 3.4.1
metadata:
  version: "1.0"
  project: indigit-cat vehicle digital-twin
---

# Linear Algebra Solvers

Scope: pick and apply the correct solver for a small-to-medium dense linear problem
in the C++20 vehicle digital-twin. Internal quantities are SI. Right-handed Z-up,
vehicle frame X forward, Y left. Every matrix problem here is dense and small
(n <= 3 for dynamics, tens to hundreds for least-squares fits), so direct solvers
dominate. Iterative solvers matter only when a sparse or very large system appears
(multibody constraint solve via Chrono, future work).

Hard tolerances that bound solver accuracy choices (frozen in
`docs/ACCEPTANCE_CONDITIONS.md` §4, source `docs/PRD.md` §7.1):

- math/unit: double-precision normalized error <= 1e-10
- reproducibility: same-binary normalized max difference <= 1e-6
- numerical convergence: h, h/2, h/4 last-two-level difference <= 1%
- lateral analytic: relative error <= 0.1% vs closed form

A solver is "accurate enough" only if its forward/backward error stays under the
1e-10 math gate after residual check. Report condition number, not just the answer.

## Solver selection decision table

| Problem shape | Solver | Eigen type | Why |
|---|---|---|---|
| n x n dense, small fixed, well-conditioned | Partial Pivot LU | `Eigen::PartialPivLU<Matrix3d>` | general fallback, O(n^3) |
| SPD (inertia, mass, normal equations of full-rank least squares) | LDLT | `Eigen::LDLT<MatrixXd>` | no sqrt, stable for SPD, half Cholesky cost |
| SPD, explicitly positive definite, no pivoting needed | LLT (Cholesky) | `Eigen::LLT<MatrixXd>` | fastest SPD; fails hard if not PD |
| overdetermined least squares, full column rank | QR | `Eigen::HouseholderQR<MatrixXd>` | numerically better than normal equations |
| rank-deficient or near-rank-deficient fit | SVD | `Eigen::JacobiSVD<MatrixXd>` | gives min-norm solution and rank |
| pseudo-inverse / rank reveal | SVD | `Eigen::JacobiSVD<MatrixXd>` | `A^+ = V S^+ U^T` |
| large sparse SPD (future Chrono constraint solve) | CG | `Eigen::ConjugateGradient` | Krylov, SPD only |
| large sparse non-symmetric | GMRES | `Eigen::GMRES` (unsupported) | restarted Krylov |

Rule of thumb: n <= a few hundred and dense -> direct. Sparse or n >> 1000 ->
iterative with preconditioner. The vehicle kernel never builds a dense n x n with
large n, so direct solvers are the default.

## Direct solvers

LU: `A = P L U`. Use `Eigen::PartialPivLU` for a general square system. Partial
pivoting handles most ill-conditioning from row ordering; it does not rescue a
truly near-singular A. Always solve `A x = b` via `lu.solve(b)`, never form the
inverse and multiply.

Cholesky / LDLT: for SPD matrices only. `A = L L^T` (LLT) or `A = P L D L^T P^T`
(LDLT). LDLT avoids the square root and is the preferred Eigen SPD solver when the
matrix might be merely semidefinite or has small pivots. Check `ldlt.info() ==
Eigen::Success`. SPD arises in mass/inertia matrices and in the normal equations
`A^T A x = A^T b` of a full-rank least-squares fit. Prefer QR over normal equations:
forming `A^T A` squares the condition number.

QR: `A = Q R`, Q orthogonal, R upper triangular. Least squares minimizes
`||A x - b||_2` by solving `R x = Q^T b`. `Eigen::HouseholderQR` is the default for
overdetermined fits (parameter calibration, `docs/PRD.md` §5.1.1). It stays stable
for condition numbers up to ~1e15 in double.

SVD: `A = U S V^T`, U and V orthogonal, S diagonal non-negative singular values.
`Eigen::JacobiSVD<MatrixXd> svd(A, Eigen::ComputeThinU | Eigen::ComputeThinV)`.
Use for:

- pseudo-inverse: `A^+ = V S^+ U^T`, with `S^+` inverting non-zero (above tolerance)
  singular values only
- rank: count singular values above `eps * max(singular value)`
- min-norm least-squares for rank-deficient fit

Set the rank tolerance explicitly, do not trust default `svd.rank()`.

## Condition number and scaling

Condition number `k(A) = ||A|| * ||A^-1||` (2-norm: `s_max / s_min`). Interpretation:

- k ~ 1 to 1e3: well conditioned, any stable solver is fine
- k ~ 1e3 to 1e8: ill-conditioned; expect loss of about `log10(k)` digits; use SVD
  or QR, never normal equations, never explicit inverse
- k > 1e12: effectively singular in double; the answer is noise, do not trust it,
  do not hand it to a physics step

Digits lost ~ `log10(k)`. Double has ~15-16 significant digits, so k = 1e12 leaves
~3 digits. The 1e-10 math gate is unreachable at that k, so detect and fail
explicitly (match `docs/PRD.md` §6.1: no NaN/Inf and no silent success).

Scaling / normalization before solve: mixed units destroy conditioning. Example:
a Jacobian with columns in m, m/s, and N with magnitudes 1e0, 1e2, 1e5 has a
meaningless condition number and poor pivoting. Row/column scale to comparable
magnitude first (diagonal scaling `D_r A D_c`), solve the scaled system, unscale the
result. In this repo SI already keeps magnitudes bounded, but tire slip vs normal
load vs velocity columns span many decades: scale before a Newton solve.

## Iterative solvers and preconditioning

CG: Krylov method for SPD systems, `Eigen::ConjugateGradient<MatrixXd, Lower|Upper,
IdentityPreconditioner>`. Convergence rate depends on `k(A)`; cost per iteration is
one matvec. Terminate on relative residual `||r||/||b|| <= tol`, tie tol to the
1e-10 gate but do not demand tighter than double can deliver.

GMRES: for non-symmetric systems. In Eigen it lives in the unsupported module,
include `<unsupported/Eigen/IterativeSolvers>`. Restart m controls memory vs
convergence; small restart (m ~ 20-50) may stall. Use only when the matrix is
sparse/large; for the dense small kernel matrices it is overkill.

Preconditioning: replace `A x = b` with `M^-1 A x = M^-1 b` where `M ~ A` and
`M^-1` is cheap. Diagonal (Jacobi) is the cheapest; incomplete LU (ILU) for sparse;
block-diagonal for coupled tire/suspension systems. A good preconditioner turns
k = 1e8 into effectively k ~ 1e3. Never solve an iterative problem without one when
k > 1e6.

## Avoid explicit inverse

Never write `x = A.inverse() * b`. Always `x = A.solve(b)` or a factorization
`lu.solve(b)`. Reasons:

- `inverse()` costs ~3x a solve and loses accuracy (extra floating-point roundoff)
- `A.inverse() * b` forms the full inverse matrix even when only one rhs is needed
- for near-singular A, the inverse is garbage while a pivoted solve still gives a
  residual-checkable answer

The pseudo-inverse `A^+ b` is also a solve: use `svd.solve(b)`, not an explicit
`V S^+ U^T` product, unless you need the pseudo-inverse matrix itself.

## Eigen snippets (verified against Eigen 3.4.1 at tools/thirdparty/src/eigen-3.4.1)

Eigen is compiled-verified in this repo but NOT wired into CMakeLists.txt (see
`tools/thirdparty/src/eigen-3.4.1`; vcpkg has an eigen3 manifest in the root
`vcpkg.json`). Add Eigen via vcpkg manifest to use it in a target; do not modify
CMakeLists.txt without an owner-approved task.

```cpp
#include <Eigen/Dense>
#include <unsupported/Eigen/IterativeSolvers> // GMRES, if ever needed

// Small fixed dense: 3x3 inertia or rotation, stack-allocated, no heap.
Eigen::Matrix3d A;          // SI inertia tensor or rotation matrix
Eigen::Vector3d b, x;
x = A.partialPivLu().solve(b);   // general 3x3
x = A.ldlt().solve(b);           // SPD 3x3 (inertia about CG is SPD)

// Least squares fit: overdetermined full-rank. Prefer QR over normal equations.
Eigen::MatrixXd design(n, p);          // n observations, p parameters
Eigen::VectorXd y(n);
Eigen::VectorXd beta = design.householderQr().solve(y);

// Rank-deficient fit: SVD gives min-norm solution and explicit rank.
Eigen::JacobiSVD<Eigen::MatrixXd> svd(design,
    Eigen::ComputeThinU | Eigen::ComputeThinV);
svd.setThreshold(1e-12);               // singular-value cutoff for rank
Eigen::VectorXd beta2 = svd.solve(y);
double rcond = svd.singularValues()(svd.singularValues().size()-1)
             / svd.singularValues()(0); // 1/k(A), small = ill-conditioned

// Condition number (2-norm) from SVD: s_max / s_min.
double sMax = svd.singularValues()(0);
double sMin = svd.singularValues()(svd.singularValues().size()-1);
double kappa = sMax / sMin;

// Always check success and residual.
if (svd.info() != Eigen::Success) { /* fail explicitly, no silent default */ }
double relResidual = (design * beta - y).norm() / y.norm();
```

## Project ties

Tire slip iteration (`include/vehicle/extended.hpp`, `src/extended.cpp`):
longitudinal slip with low-speed regularization `slipRegularizationMps = 1`
(`include/vehicle/extended.hpp:37`). Slip-force relations are smooth but saturate;
a Newton or fixed-point solve of the slip state can hit a near-singular Jacobian at
zero wheel speed (division by speed in slip ratio) and at full saturation (flat
slope). Trap: regularize the slip ratio denominator, clamp the step, and check the
Jacobian condition number before accepting a Newton step. If k explodes, fall back
to bisection or a damped step, never accept a NaN slip.

Lateral model (`include/vehicle/lateral.hpp`, `docs/LATERAL_MODEL.md`): the linear
2-DOF bicycle model is a 2x2 linear system in `[v_y, r]`. Its steady-state gain
`r/delta = v / (L + K v^2)` is the closed-form solve of that 2x2 system; the
stability boundary is the sign of the characteristic determinant
`[C_f C_r L^2 - m v^2 (a C_f - b C_r)] / (m I_z v^2)`. When you replace the analytic
form with a numeric solve, verify against this closed form at the 0.1% lateral gate
(`docs/LATERAL_MODEL.md` §3). Do not invert the 2x2 by hand in new code; keep the
analytic solution as the reference.

Calibration least-squares fits (`docs/PRD.md` §5.1.1, sibling skill
`parameter-calibration`): road-load A/B/C, tire curve fits, aero coefficient fits
are overdetermined -> `HouseholderQR`. If the design matrix is rank-deficient
(collinear regressors), use SVD and report the rank. Same data must not be used for
both calibration and independent validation (red line, `AGENTS.md` §1).

Aero frame conversion (`adapters/aero`, `aero.frame_conversion_equivalence` test):
force/CG moment transforms use rotation matrices (orthogonal). Verify orthogonality
`R^T R = I` at the 1e-10 gate and use `R.transpose()` for the inverse, never a
numerical inverse of an orthogonal matrix.
