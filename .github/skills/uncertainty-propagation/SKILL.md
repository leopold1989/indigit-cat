---
name: uncertainty-propagation
description: |-
  Use when propagating uncertainty, estimating error bars, combining standard uncertainties, or bounding a result under assumed parameter ranges in C++20 vehicle dynamics. Trigger on: uncertainty propagation, standard uncertainty, combined uncertainty, expanded uncertainty, coverage factor, GUM, Type A, Type B, interval arithmetic, Monte Carlo, JCGM 101, corner enumeration, vertex enumeration, sensitivity band, error budget, efficiency-chain interval. Covers RSS of partials u_c^2(y) = SUM_i (df/dx_i)^2 u^2(x_i), k=2 expanded uncertainty, interval arithmetic rules, Monte Carlo propagation, and corner/vertex enumeration for bounded monotone factors, grounded in docs/evidence/EVD-002-method-draft.md.
  中文：用于在 C++20 车辆动力学中传播不确定度、估计误差棒、合成标准不确定度，或在假设的参数范围下界定结果。触发词：不确定度传播、标准不确定度、合成不确定度、扩展不确定度、覆盖因子、GUM、A 类、B 类、区间算术、蒙特卡洛、JCGM 101、角点枚举、顶点枚举、灵敏度带、误差预算、效率链区间。涵盖偏导数的 RSS u_c^2(y) = SUM_i (df/dx_i)^2 u^2(x_i)、k=2 扩展不确定度、区间算术规则、蒙特卡洛传播，以及有界单调因子的角点/顶点枚举，依据 docs/evidence/EVD-002-method-draft.md。
compatibility: C++20, CMake, Windows MinGW / Linux GCC (VEHICLE_DESKTOP=OFF); no runtime dependency
metadata:
  unit-system: SI
  frame: right-handed Z-up, body X forward, Y left
  status: active
---

# Uncertainty Propagation

Purpose: report an uncertainty interval, not only a bare point value, when any input is `assumed`/`estimated`/`calibrated` with a stated range. A band does not establish scientific validity. EVD-002 is an unfrozen method draft, not an approved execution or publication contract.

## 1. GUM framework (JCGM 100)

Two input-evaluation types. Combine them; do not mix a half-width `a` with a standard deviation directly.

### Type A (statistical)

From repeated observations x_1..x_n. Sample mean x_bar, sample standard deviation s, standard uncertainty of the mean:

```
x_bar = (1/n) * SUM_k x_k
s^2   = (1/(n-1)) * SUM_k (x_k - x_bar)^2
u_A   = s / sqrt(n)
```

Use Type A only when you actually have n >= ~10 repeated measurements. Never invent a repeat set to manufacture Type A.

### Type B (interval-from-spec, a priori)

From spec sheet, calibration certificate, handbook, or an `assumed` band. Convert a half-width `a` (or a stated expanded uncertainty) to a standard uncertainty by assumed PDF shape:

```
uniform (rectangular),  half-width a:  u = a / sqrt(3)
triangular,              half-width a:  u = a / sqrt(6)
normal, stated U and k:               u = U / k
```

Default choice in this repo: when only a symmetric range `[lo, hi]` is given and no shape is justified, treat it as uniform, `a = (hi - lo) / 2`, `u = a / sqrt(3)`. Say so explicitly.

## 2. Combined standard uncertainty (RSS of partials)

For a model `y = f(x_1, ..., x_n)` with uncorrelated inputs, first-order Taylor (GUM law of propagation):

```
u_c^2(y) = SUM_i (df/dx_i)^2 * u^2(x_i)
```

Partial derivatives `df/dx_i` are sensitivity coefficients; evaluate at the working point. Correlated inputs add covariance terms `2 * SUM_{i<j} (df/dx_i)(df/dx_j) u(x_i, x_j)`; in this repo inputs are treated as independent unless a correlation is documented.

Numerical sensitivity: compute `df/dx_i` by central difference `(f(x + h e_i) - f(x - h e_i)) / (2h)` when the analytic derivative is unavailable or error-prone. Pick `h` so the estimate is stable to a factor-2 change in `h`.

## 3. Expanded uncertainty

```
U = k * u_c
```

k=2 gives approximately 95% coverage for a near-normal output distribution; k=3 gives approximately 99.7%. This repo's gates are stated on the expanded, end-to-end sensitivity band, not on `u_c` alone (EVD-002 §6 V2 uses max/min error over the full enumerated band, not a sigma multiple).

## 4. Interval arithmetic (natural intervals)

For independent inputs x in [a,b], y in [c,d]:

```
x + y = [a+c, b+d]
x - y = [a-d, b-c]
x * y = [min(ac,ad,bc,bd), max(ac,ad,bc,bd)]
x / y = [min(a/c,a/d,b/c,b/d), max(a/c,a/d,b/c,b/d)]   (0 not in [c,d])
```

Interval arithmetic is a guaranteed enclosure for the true range when the expression uses each variable once (no dependency), and over-approximates otherwise. Use it for quick hand bounds; use corner enumeration (§6) for the exact range of a monotone model.

## 5. Monte Carlo propagation (JCGM 101, Supplement 1)

When the model is nonlinear, non-monotone, or has non-normal inputs, sample each input from its assigned PDF, evaluate `y_j = f(x_1j, ..., x_nj)` for N draws, sort, and read coverage quantiles:

```
95% coverage interval = [y at 2.5%, y at 97.5%] of sorted y_j
N >= 1e6 recommended; report N and the seed
```

Validation per JCGM 101: run both GUM (§2) and Monte Carlo on the same inputs. If the GUM coverage interval and the MC coverage interval agree within the numerical tolerance of the MC estimate, the GUM linearization is validated for that model. If they disagree, the nonlinearity is significant and the MC result governs.

## 6. Corner / vertex enumeration (bounded factors)

For a model monotone in each of m bounded factors over a hyperrectangle, the extrema occur at the vertices. Enumerate all 2^m vertices:

```
for each vertex v in {lo, hi}^m:  y_v = f(v);  range = [min y_v, max y_v]
```

Rules for this repo:

- Prove or document monotonicity before trusting a 2-corner shortcut (EVD-002 §6 V2 asserts d/d(eta_pt) < 0, d/d(eta_regen) < 0, d/d(eta_ac) < 0 and adds a domain precondition).
- When monotonicity is unproven, enumerate all vertices. For a linear or multilinear model this is the exact range; for general nonlinear it is not guaranteed to be a strict bound, so state which regime applies.
- Forbidden shortcut (EVD-002 §6 V2): do NOT sum one-directional scan widths to form a "conservative" band. That bound is too small and misreports the reachable range. Enumerate jointly.

## 7. Project integration: efficiency-chain interval (EVD-002)

The proposed first vehicle evidence card's method is described in `docs/evidence/EVD-002-method-draft.md` v0.2, which remains unfrozen. Read §5.1, §5.2, §5.3, §6, §7 before touching these numbers. Identity, reference column/unit/energy boundary, independent review, and approval gates must pass before any vehicle comparison. This skill cannot authorize a run or freeze.

### 7.1 Structural identity (§5.1)

```
E_ref_total = (E+/eta_pt - eta_regen*|E-| + E_aux) / eta_ac
```

All energies here are total J, with `E_ref_total = e_ref * D` after converting `e_ref` to J/m. `eta_pt` is the assumed electric drive-chain discharge efficiency; `eta_regen` is assumed net recovery (not divided by `eta_pt` again). The proposed AC/DC boundary and the applicability of `eta_ac` to the actual EPA reference remain unverified.

### 7.2 Assumed efficiency band (§5.2, all `assumed`)

```
eta_pt   0.90  [0.82, 0.97]
eta_regen 0.60 [0.40, 0.80]
eta_ac   0.88  [0.80, 0.94]
E_aux    0     [0, 0.25 kWh] per cycle, center 0
```

Centers and intervals are fixed at freeze time and do not move after results come in (§5.2). Main scalar (§5.3):

```
e_label_sim = (E+/eta_pt - eta_regen*|E-| + E_aux) / (eta_ac * D)
e_net       = E+ / (eta_pt * D)          # discharge-side intermediate, not e_label_sim with regen disabled
e_raw       = E+ / D                     (uncorrected, structural-bias evidence only)
```

Proposed error definition (ACCEPTANCE_CONDITIONS.md §4 normalized-error form; the draft's physical scale is not approved or frozen):

```
err = |e_label_sim - e_ref| / max(|e_ref|, 0.15 kWh/mi)
```

### 7.3 V2: 32-corner joint enumeration (§6)

Proposed scan: eta 3-tuple extrema (2 corners) x E_aux ends (2) x A/B/C rounding corners (8) = 32 combos. Pair `E+` and `|E-|` from the same integration at each road-load corner. Report vertex samples, not a proven full uncertainty enclosure. The frozen vehicle error gate is 5%, but satisfying it with the current assumed chain does not authorize a validated vehicle claim.

For each fixed pair `E+ >= 0`, `N = |E-| >= 0`, check the minimum `Q` at `eta_pt_max`, `eta_regen_max`, `E_aux_min`. The two-efficiency-corner shortcut requires this minimum > 0 and `E+ > 0`, `D > 0`. Otherwise enumerate all 16 efficiency/auxiliary vertices per road-load corner (up to 128 samples). Neither scan automatically bounds the continuous A/B/C domain without a monotonicity or enclosure proof.

### 7.4 V4: reverse-solve band check (§6)

Use the complete auxiliary-energy prior, converting 0.25 kWh to 900000 J:

```
B = eta_ac * E_ref_total + eta_regen * N - E_aux
Eplus_candidate = eta_pt * B
# Enumerate all 16 vertices of eta_pt, eta_ac, eta_regen, E_aux.
# Raw min/max are exact for this multilinear map at fixed E_ref_total and N.
```

If `B` crosses zero, multiplying the minimum bracket by `eta_pt_min` is not a valid minimum shortcut. Report negative candidates explicitly; do not silently clip them or change priors. A nonnegative observed `E+` inside the range indicates prior compatibility only, not model accuracy or parameter identification. Outside: preserve the failed result; data, definitions, priors, or model inadequacy may be responsible. Do not tune against the same reference and then claim validation. Any future method revision needs independent review and approval before new runs, and cannot retroactively pass an old run.

### 7.5 Uncertainty budget (§7)

```
A/B/C file rounding        -> 8 corner combos, joined into V2
cycle interpolation (1 Hz) -> fixed method, not tracked as error
eta / eta_regen bands      -> V2 corner scan
E_aux band                 -> V2 two ends
integration analytic test  -> REQ-003 A3 software criterion, not vehicle interpolation error
```

Unit anchor: `1 kWh/mi = 3.6e6 J / 1609.344 m`, approximately `2236.94 J/m` for display only. Use the exact ratio for conversions. All internal quantities stay SI (J, m, s, W, N).

## 8. Report format

Every propagated quantity reports: input provenance classes, each input's range and its basis, the method (Type A / Type B / RSS / MC / corner), the number of samples or corners, and the resulting interval. A center value alone is a defect. Cite the actual method version and approval status. EVD-002 v0.2 remains an unfrozen proposal; do not re-derive the band after seeing a comparison result or claim a run is authorized by this skill.
