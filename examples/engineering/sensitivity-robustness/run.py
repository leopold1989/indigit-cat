#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: python3 -B examples/engineering/sensitivity-robustness/run.py > report.json

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from itertools import combinations, pairwise
from math import isfinite, log, sqrt
from random import Random
from statistics import fmean
from typing import Final, Literal, NamedTuple, assert_never

SEEDS: Final = (27, 81)
SIZES: Final = (16, 256, 4096)
RADIUS: Final = 0.10
STEP: Final = 0.005
ALPHA: Final = 0.05
ROUND_OFF: Final = 1e-10
type Order = Literal["mass>damper", "damper>mass", "equal"]
type Reason = Literal["out_of_domain", "non_finite_response"]


class Point(NamedTuple):
    mass: float
    damper: float


class Interval(NamedTuple):
    mean: float
    low: float
    high: float


@dataclass(frozen=True, slots=True)
class Units:
    mass: str
    damper: str
    objective: str
    nominal: Point
    objective_nominal: float


SI: Final = Units("kg", "N*s/m", "s", Point(1500.0, 2000.0), 10.0)
CONVERTED: Final = Units("g", "kN*s/m", "ms", Point(1_500_000.0, 2.0), 10_000.0)


@dataclass(frozen=True, slots=True)
class Model:
    name: str
    linear: Point
    quadratic: Point = Point(0.0, 0.0)
    interaction: float = 0.0
    domain: float = 0.11
    inject_failure: bool = False

    def response(self, point: Point) -> float:
        """Return the response divided by its fixed nominal scale."""
        x, z = point
        if self.inject_failure and x > 0.04 and z < -0.04:
            return float("nan")
        return (1 + self.linear.mass * x + self.linear.damper * z
                + self.quadratic.mass * x**2 + self.quadratic.damper * z**2
                + self.interaction * x * z)


MODELS: Final = (
    Model("known_rank", Point(2.0, 0.5), Point(1.5, 0.75)),
    Model("near_tie", Point(1.0, 1.003), Point(3.0, 2.0)),
    Model("pure_interaction", Point(0.0, 0.0), interaction=40.0),
    Model("failed_samples", Point(2.0, 0.5), domain=0.10, inject_failure=True),
)


@dataclass(frozen=True, slots=True)
class Rejection:
    reason: Reason


@dataclass(frozen=True, slots=True)
class FailureSummary:
    reason: Reason
    count: int
    first_sample: int
    first_background: Point


@dataclass(frozen=True, slots=True)
class Ranking:
    mass: Interval
    damper: Interval
    paired_mass_minus_damper: Interval
    point_order: Order
    intervals_overlap: bool
    decision: Order | Literal["unresolved"]


@dataclass(frozen=True, slots=True)
class Result:
    size: int
    valid_samples: int
    failures: tuple[FailureSummary, ...]
    ranking: Ranking | None


@dataclass(frozen=True, slots=True)
class Run:
    case: str
    seed: int
    result: Result
    half_step: Result
    max_unit_delta: float | None
    max_half_step_delta: float | None


def sensitivities(model: Model, units: Units, point: Point, step: float) -> Point | Rejection:
    """Evaluate the four centered probes in the selected physical units."""
    m0, c0 = units.nominal
    m, c = m0 * (1 + point.mass), c0 * (1 + point.damper)
    ml, mh, cl, ch = m - m0 * step, m + m0 * step, c - c0 * step, c + c0 * step
    probes = ((ml, c), (mh, c), (m, cl), (m, ch))
    normalized = [Point(mp / m0 - 1, cp / c0 - 1) for mp, cp in probes]
    if any(max(abs(x), abs(z)) > model.domain for x, z in normalized):
        return Rejection("out_of_domain")
    yl_m, yh_m, yl_c, yh_c = [
        units.objective_nominal * model.response(at) for at in normalized
    ]
    if not all(map(isfinite, (yl_m, yh_m, yl_c, yh_c))):
        return Rejection("non_finite_response")
    return Point(
        ((yh_m - yl_m) / units.objective_nominal) / ((mh - ml) / m0),
        ((yh_c - yl_c) / units.objective_nominal) / ((ch - cl) / c0),
    )


def point_order(difference: float) -> Order:
    """Ignore round-off when assigning the sign of the point estimate."""
    if abs(difference) <= ROUND_OFF:
        return "equal"
    return "mass>damper" if difference > 0 else "damper>mass"


def mean_interval(values: list[float], bounds: tuple[float, float]) -> Interval:
    """Two-sided Hoeffding interval for an IID bounded sample mean."""
    mean = fmean(values)
    low, high = bounds
    half_width = (high - low) * sqrt(log(2 / ALPHA) / (2 * len(values)))
    return Interval(mean, max(low, mean - half_width), min(high, mean + half_width))


def rank(model: Model, effects: list[Point]) -> Ranking:
    """Rank mean absolute sensitivities and bound the paired difference."""
    spread = tuple(RADIUS * (2 * abs(q) + abs(model.interaction)) for q in model.quadratic)
    ml, cl = (max(0.0, abs(a) - width) for a, width in zip(model.linear, spread, strict=True))
    mh, ch = (abs(a) + width for a, width in zip(model.linear, spread, strict=True))
    mass = [abs(effect.mass) for effect in effects]
    damper = [abs(effect.damper) for effect in effects]
    m_ci = mean_interval(mass, (ml, mh))
    c_ci = mean_interval(damper, (cl, ch))
    paired = mean_interval([m - c for m, c in zip(mass, damper, strict=True)], (ml - ch, mh - cl))
    overlap = max(m_ci.low, c_ci.low) <= min(m_ci.high, c_ci.high)
    decision = "unresolved" if paired.low <= 0 <= paired.high else point_order(paired.mean)
    return Ranking(m_ci, c_ci, paired, point_order(paired.mean), overlap, decision)


def analyze(model: Model, backgrounds: list[Point], units: Units, step: float) -> Result:
    scores: list[Point] = []
    rejected: dict[Reason, list[tuple[int, Point]]] = {}
    for index, point in enumerate(backgrounds, start=1):
        match sensitivities(model, units, point, step):
            case Rejection(reason):
                rejected.setdefault(reason, []).append((index, point))
            case Point() as effect:
                scores.append(effect)
            case unreachable:
                assert_never(unreachable)
    failures = tuple(FailureSummary(reason, len(rows), *rows[0])
                     for reason, rows in sorted(rejected.items()))
    return Result(len(backgrounds), len(scores), failures, None if failures else rank(model, scores))


def audit(reference: Result, other: Result) -> float | None:
    """Require equivalent failure accounting, orders and reported intervals."""
    a, b = reference.ranking, other.ranking
    if reference.failures != other.failures or reference.valid_samples != other.valid_samples:
        raise SystemExit("failure accounting changed across units")
    if a is None or b is None:
        if a != b:
            raise SystemExit("ranking availability changed")
        return None
    if (a.point_order, a.intervals_overlap, a.decision) != (b.point_order, b.intervals_overlap, b.decision):
        raise SystemExit("ranking or interval decision changed")
    delta = max(
        abs(first - second)
        for left, right in ((a.mass, b.mass), (a.damper, b.damper),
                            (a.paired_mass_minus_damper, b.paired_mass_minus_damper))
        for first, second in zip(left, right, strict=True)
    )
    if delta > ROUND_OFF:
        raise SystemExit(f"normalized score or interval changed by {delta}")
    return delta


def draws(seed: int) -> list[Point]:
    """Share the same IID draws across cases, representations and size prefixes."""
    rng = Random(seed)
    return [Point(rng.uniform(-RADIUS, RADIUS), rng.uniform(-RADIUS, RADIUS))
            for _ in range(SIZES[-1])]


def interaction_probe(model: Model) -> tuple[Point, Point, Point, float]:
    """Observe the local sign change and the mixed derivative at the nominal point."""
    center, low, high = (sensitivities(model, SI, Point(0, z), STEP) for z in (0, -0.05, 0.05))
    if not (isinstance(center, Point) and isinstance(low, Point) and isinstance(high, Point)):
        raise SystemExit("interaction probes must be in domain")
    pp, pm, mp, mm = [model.response(Point(x, z)) for x in (STEP, -STEP) for z in (STEP, -STEP)]
    return center, low, high, (pp - pm - mp + mm) / (4 * STEP**2)


def main() -> None:
    samples = {seed: draws(seed) for seed in SEEDS}
    report_rows: list[Run] = []
    orders: dict[str, dict[tuple[int, int], Order]] = {}
    for model in MODELS:
        model_orders: dict[tuple[int, int], Order] = {}
        orders[model.name] = model_orders
        for seed, points in samples.items():
            for size in SIZES:
                subset = points[:size]
                result = analyze(model, subset, SI, STEP)
                units_delta = audit(result, analyze(model, subset, CONVERTED, STEP))
                half = analyze(model, subset, SI, STEP / 2)
                half_units_delta = audit(half, analyze(model, subset, CONVERTED, STEP / 2))
                half_step_delta = None
                if result.ranking is not None:
                    model_orders[seed, size] = result.ranking.point_order
                    half_step_delta = audit(result, half)
                unit_deltas = [delta for delta in (units_delta, half_units_delta) if delta is not None]
                report_rows.append(
                    Run(model.name, seed, result, half, max(unit_deltas, default=None), half_step_delta)
                )
    pairs = [((seed, a), (seed, b)) for seed in SEEDS for a, b in pairwise(SIZES)]
    pairs += [((a, size), (b, size)) for size in SIZES for a, b in combinations(SEEDS, 2)]
    flips = [
        {"case": name, "from_seed_n": a, "to_seed_n": b,
         "from_order": ranking[a], "to_order": ranking[b]}
        for name, ranking in orders.items() for a, b in pairs
        if a in ranking and b in ranking and {ranking[a], ranking[b]} == {"mass>damper", "damper>mass"}
    ]
    center, low, high, mixed = interaction_probe(MODELS[2])
    print(json.dumps({
        "source": "assumed", "scientific_acceptance": "EXCLUDED",
        "seeds": SEEDS, "sample_sizes": SIZES, "radius": RADIUS, "steps": [STEP, STEP / 2],
        "alpha_per_interval": ALPHA, "units": [asdict(SI), asdict(CONVERTED)],
        "unit_invariance": "passed", "numerical_tolerance": ROUND_OFF,
        "models": [asdict(model) for model in MODELS],
        "interaction_probe": {"center": center, "damper_offset_minus_0.05": low,
                              "damper_offset_plus_0.05": high, "mixed_derivative": mixed},
        "point_order_flips": flips,
        "runs": [asdict(row) for row in report_rows],
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
