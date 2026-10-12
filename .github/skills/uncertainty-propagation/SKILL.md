---
name: uncertainty-propagation
description: "Use when propagating uncertainty, estimating error bars, combining standard uncertainties, or bounding a result under assumed parameter ranges in C++20 vehicle dynamics. Trigger on: uncertainty propagation, standard uncertainty, combined uncertainty, expanded uncertainty, coverage factor, GUM, Type A, Type B, interval arithmetic, Monte Carlo, JCGM 101, corner enumeration, vertex enumeration, sensitivity band, error budget, efficiency-chain interval. Covers RSS of partials u_c^2(y) = SUM_i (df/dx_i)^2 u^2(x_i), k=2 expanded uncertainty, interval arithmetic rules, Monte Carlo propagation, and corner/vertex enumeration for bounded monotone factors, grounded in docs/evidence/EVD-002-method-draft.md."
compatibility: C++20, CMake, Windows MinGW / Linux GCC (VEHICLE_DESKTOP=OFF); no runtime dependency
metadata:
  unit-system: SI
  frame: right-handed Z-up, body X forward, Y left
  status: active
---

# Uncertainty Propagation

Purpose: give every computed quantity an uncertainty interval, never a bare point value, when any input is `assumed`/`estimated`/`calibrated` with a stated range. A result without a band is not publishable in this repo (PRD §7.1 requires error reported by explicit sampling and statistic; EVD-002 §0 pre-registers the method before any number is produced).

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

The first evidence card's uncertainty method is pre-registered in `docs/evidence/EVD-002-method-draft.md`. Read §5.1, §5.2, §5.3, §6, §7 before touching these numbers.

### 7.1 Structural identity (§5.1)

```
E_ref ~= (E+/eta_pt - eta_regen*|E-| + E_aux) / eta_ac
```

Wheel-end positive traction `E+`, recoverable negative-traction cap `|E-|`, aux energy `E_aux`, AC wall-side reference `E_ref`. `eta_pt` is the electric drive chain (motor+inverter+reducer+battery discharge) combined efficiency; `eta_regen` is regen net recovery (wheel-end recoverable mechanical -> battery net recovered, already includes regen chain + battery charge + SOC cutback, NOT divided by eta_pt again); `eta_ac` maps model DC side to EPA wall-side AC.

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
e_net       = E+ / (eta_pt * D)          (eta_regen = 0 baseline)
e_raw       = E+ / D                     (uncorrected, structural-bias evidence only)
```

Error definition (ACCEPTANCE_CONDITIONS.md §4 normalized-error rule, physical scale frozen):

```
err = |e_label_sim - e_ref| / max(e_ref, 0.15 kWh/mi)
```

### 7.3 V2: 32-corner joint enumeration (§6)

Scan = eta 3-tuple extrema (2 corners) x E_aux ends (2) x A/B/C rounding corners (8) = 32 combos. Take max/min error over all 32 as the sensitivity band. Gate: max err <= 5%. If the band crosses the reference value, min err = 0 and is not judged.

Monotonicity precondition: `Q = E+/eta_pt - eta_regen*|E-| + E_aux` must be > 0 at every scanned corner. If not, eta_ac monotonicity fails and the scan degrades to full 128-combination enumeration.

### 7.4 V4: reverse-solve band check (§6)

Solve the §5.1 identity for `E+` with `E_aux = 0`:

```
E+/eta_pt - eta_regen*|E-| = eta_ac * E_ref
E+ = eta_pt * (eta_ac * E_ref + eta_regen * |E-|)

E+ in [eta_pt_min*(eta_ac_min*E_ref + eta_regen_min*|E-|),
       eta_pt_max*(eta_ac_max*E_ref + eta_regen_max*|E-|)]
```

`E+` (J) must land inside this band. Inside = direction self-consistent. Outside = method or reference definition is wrong; fix the method (v0.2) before judging data; do not push toward compliance.

### 7.5 Uncertainty budget (§7)

```
A/B/C file rounding        -> 8 corner combos, joined into V2
cycle interpolation (1 Hz) -> fixed method, not tracked as error
eta / eta_regen bands      -> V2 corner scan
E_aux band                 -> V2 two ends
interpolation energy error -> measured <= 1e-10, negligible
```

Unit anchor: `1 kWh/mi = 3.6e6 J / 1609.344 m = 2236.94 J/m`. All internal quantities stay SI (J, m, s, W, N).

## 8. Report format

Every propagated quantity reports: input provenance classes, each input's range and its basis, the method (Type A / Type B / RSS / MC / corner), the number of samples or corners, and the resulting interval. A center value alone is a defect. Cite the frozen method doc; do not re-derive the band after seeing the result (EVD-002 §6 pre-registration).
