"""Closed-form coasting reference for the frozen public RD72 pilot.

Stdlib only. Loads ``tools/qa/rd72/pilot.json`` through ``load_definition`` and
``make_plan``. Speed literals stay the JSON decimals. Sample times are the
record grid: the start, two full steps, and the shortened final step.

Recompute from the repository root::

    python -B -m unittest tests.design_study.test_rd72_coast_reference

``coast_reference()`` returns 48 string rows. Coefficients ``a_m_s2`` and
``b_per_m`` are exact rational strings. ``time_s``, ``speed_m_s``,
``position_m`` and ``acceleration_m_s2`` are 20 decimal places, ROUND_HALF_UP.
The Taylor remainder on every published speed is below 1e-30 m/s. The 60-digit
closed form stays within 1e-26 of that series; that gap is evaluation rounding.
Matching the two analytic paths does not change ``scientific_validation``.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import subprocess
import sys
import unittest
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from math import comb, factorial
from pathlib import Path
from unittest.mock import patch

from tools.design_study.definition import load_definition
from tools.design_study.planning import make_plan


ROOT = Path(__file__).resolve().parents[2]
PILOT_PATH = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
REFERENCE_PATH = ROOT / "tools" / "qa" / "rd72" / "COAST_REFERENCE.md"
ATTRIBUTES_PATH = ROOT / "tools" / "qa" / "rd72" / ".gitattributes"
PILOT_SHA256 = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
GRAVITY = Fraction("9.80665")
PLACES = 20
ORDER = 12
REMAINDER_LIMIT = Fraction(1, 10**30)
# Gap between the rational series and the 60-digit closed form on this grid.
# It is decimal evaluation of tan/log, eight orders below the published digit.
ANALYTIC_ROUNDING = Decimal("1e-26")
ZERO_CONTROLS = ("road-grade", "wind", "throttle", "brake")
SAMPLE_KEYS = (
    "candidate_id",
    "scenario_id",
    "case_id",
    "sample_index",
    "time_s",
    "interval_kind",
    "speed_m_s",
    "position_m",
    "acceleration_m_s2",
    "a_m_s2",
    "b_per_m",
    "scientific_validation",
)


class CoastDomainError(ValueError):
    """The sample is outside the flat, positive-speed coast reduction."""


@dataclass(frozen=True, slots=True)
class BranchState:
    speed: Fraction
    position: Fraction
    acceleration: Fraction
    speed_remainder: Fraction
    position_remainder: Fraction
    acceleration_remainder: Fraction


@dataclass(frozen=True, slots=True)
class _Point:
    candidate_id: str
    scenario_id: str
    case_id: str
    index: int
    kind: str
    time: Fraction
    mass: Fraction
    a: Fraction
    b: Fraction
    v0: Fraction
    state: BranchState
    horizon: Fraction

    def row(self) -> dict[str, str]:
        return {
            "candidate_id": self.candidate_id,
            "scenario_id": self.scenario_id,
            "case_id": self.case_id,
            "sample_index": str(self.index),
            "time_s": publish(self.time),
            "interval_kind": self.kind,
            "speed_m_s": publish(self.state.speed),
            "position_m": publish(self.state.position),
            "acceleration_m_s2": publish(self.state.acceleration),
            "a_m_s2": _ratio(self.a),
            "b_per_m": _ratio(self.b),
            "scientific_validation": "unvalidated",
        }


def publish(value: Fraction, places: int = PLACES) -> str:
    """Decimal display of an exact rational. ROUND_HALF_UP, fixed places."""
    with localcontext() as ctx:
        ctx.prec = places + 40
        ctx.rounding = ROUND_HALF_UP
        number = Decimal(value.numerator) / Decimal(value.denominator)
        shown = number.quantize(Decimal(f"1e-{places}"))
        return format(shown, "f")


def _ratio(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _span_mul(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]) -> tuple[Fraction, Fraction]:
    products = (
        left[0] * right[0],
        left[0] * right[1],
        left[1] * right[0],
        left[1] * right[1],
    )
    return min(products), max(products)


def _span_add(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]) -> tuple[Fraction, Fraction]:
    return left[0] + right[0], left[1] + right[1]


def _span_scale(factor: Fraction, span: tuple[Fraction, Fraction]) -> tuple[Fraction, Fraction]:
    scaled = (factor * span[0], factor * span[1])
    return (scaled[0], scaled[1]) if factor >= 0 else (scaled[1], scaled[0])


def _jet(a: Fraction, b: Fraction, v0: Fraction, order: int) -> list[Fraction]:
    """Exact time derivatives 0..order of v at the initial instant."""
    derivatives = [v0, -(a + b * v0 * v0)]
    for n in range(1, order):
        total = Fraction(0)
        for k in range(n + 1):
            total += Fraction(comb(n, k)) * derivatives[k] * derivatives[n - k]
        derivatives.append(-b * total)
    return derivatives


def _derivative_bounds(a: Fraction, b: Fraction, v0: Fraction, instant: Fraction, order: int) -> list[tuple[Fraction, Fraction]]:
    """Interval bounds for derivatives 0..order on [0, instant]."""
    rate = a + b * v0 * v0
    floor = v0 - rate * instant
    bounds = [(floor, v0), (-rate, -(a + b * floor * floor))]
    for n in range(1, order):
        combined = (Fraction(0), Fraction(0))
        for k in range(n + 1):
            piece = _span_scale(Fraction(comb(n, k)), _span_mul(bounds[k], bounds[n - k]))
            combined = _span_add(combined, piece)
        bounds.append(_span_scale(-b, combined))
    return bounds


def _speed_sum(derivatives: list[Fraction], instant: Fraction, count: int) -> Fraction:
    total = Fraction(0)
    power = Fraction(1)
    divisor = 1
    for n in range(count):
        total += derivatives[n] * power / divisor
        power *= instant
        divisor *= n + 1
    return total


def _position_sum(derivatives: list[Fraction], instant: Fraction, count: int) -> Fraction:
    total = Fraction(0)
    power = instant
    divisor = 1
    for n in range(count):
        divisor *= n + 1
        total += derivatives[n] * power / divisor
        power *= instant
    return total


def positive_horizon(a: Fraction, b: Fraction, v0: Fraction) -> Fraction:
    """Lower bound, in seconds, of the time at which this branch can reach v=0."""
    if a <= 0 or b <= 0 or v0 <= 0:
        raise CoastDomainError("positive resisting branch needs a>0, b>0 and v0>0")
    return v0 / (a + b * v0 * v0)


def positive_branch(a: Fraction, b: Fraction, v0: Fraction, instant: Fraction) -> BranchState:
    """Speed, road displacement and acceleration for dv/dt = -(a + b v^2), v>0.

    ``instant`` is seconds from the recorded start. The call refuses t outside
    the proved positive interval, including the stop and every later instant.
    """
    horizon = positive_horizon(a, b, v0)
    if instant < 0:
        raise CoastDomainError("time is before the recorded start")
    if instant >= horizon:
        raise CoastDomainError("time is not inside the proved positive-speed interval")
    rate = a + b * v0 * v0
    if instant == 0:
        zero = Fraction(0)
        return BranchState(v0, zero, -rate, zero, zero, zero)
    derivatives = _jet(a, b, v0, ORDER)
    bounds = _derivative_bounds(a, b, v0, instant, ORDER)
    speed = _speed_sum(derivatives, instant, ORDER)
    position = _position_sum(derivatives, instant, ORDER)
    magnitude = max(abs(bounds[ORDER][0]), abs(bounds[ORDER][1]))
    speed_remainder = magnitude * instant**ORDER / factorial(ORDER)
    position_remainder = magnitude * instant ** (ORDER + 1) / factorial(ORDER + 1)
    acceleration_remainder = b * speed_remainder * (2 * v0 + speed_remainder)
    if speed_remainder >= REMAINDER_LIMIT or position_remainder >= REMAINDER_LIMIT:
        raise CoastDomainError("Taylor remainder does not certify the published digits")
    return BranchState(
        speed,
        position,
        -(a + b * speed * speed),
        speed_remainder,
        position_remainder,
        acceleration_remainder,
    )


def _dec(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _sin_cos(theta: Decimal) -> tuple[Decimal, Decimal]:
    if abs(theta) > 2:
        raise CoastDomainError("angle is outside the closed-form guard")
    sine = Decimal(0)
    cosine = Decimal(0)
    sin_term = theta
    cos_term = Decimal(1)
    square = theta * theta
    limit = Decimal(10) ** (-(getcontext_prec() + 2))
    n = 0
    while True:
        sine += sin_term
        cosine += cos_term
        sin_term *= -square / ((2 * n + 2) * (2 * n + 3))
        cos_term *= -square / ((2 * n + 1) * (2 * n + 2))
        n += 1
        if max(abs(sin_term), abs(cos_term)) <= limit or n > 80:
            break
    if n > 80 and max(abs(sin_term), abs(cos_term)) > limit:
        raise CoastDomainError("sine series did not converge")
    return sine, cosine


def getcontext_prec() -> int:
    from decimal import getcontext

    return getcontext().prec


def _atan(value: Decimal) -> Decimal:
    if value == 0:
        return Decimal(0)
    if value < 0:
        return -_atan(-value)
    reduced = value
    folds = 0
    half = Decimal("0.5")
    while reduced > half:
        reduced = reduced / (1 + (1 + reduced * reduced).sqrt())
        folds += 1
        if folds > 8:
            raise CoastDomainError("arctangent reduction failed")
    total = Decimal(0)
    term = reduced
    square = reduced * reduced
    limit = Decimal(10) ** (-(getcontext_prec() + 2))
    k = 0
    while True:
        total += (term if k % 2 == 0 else -term) / (2 * k + 1)
        k += 1
        term *= square
        if term <= limit or k > 200:
            break
    if k > 200 and term > limit:
        raise CoastDomainError("arctangent series did not converge")
    return total * (1 << folds)


def closed_form(a: Fraction, b: Fraction, v0: Fraction, instant: Fraction) -> tuple[Decimal, Decimal]:
    """Stable short-time form of the positive branch. Decimal evaluation, not a solver."""
    with localcontext() as ctx:
        ctx.prec = 60
        if instant == 0:
            return _dec(v0), Decimal(0)
        big_a, big_b, big_v, big_t = _dec(a), _dec(b), _dec(v0), _dec(instant)
        omega = (big_a * big_b).sqrt()
        kappa = (big_b / big_a).sqrt()
        theta = omega * big_t
        if theta <= 0 or theta > Decimal("0.01"):
            raise CoastDomainError("stable closed form is only for the short recorded steps")
        sine, cosine = _sin_cos(theta)
        tangent = sine / cosine
        speed = (big_v - tangent / kappa) / (1 + (kappa * big_v) * tangent)
        half_sine, _half_cosine = _sin_cos(theta / 2)
        small = (-2 * half_sine * half_sine) + (kappa * big_v) * sine
        position = (Decimal(1) + small).ln() / big_b
        return speed, position


def unstable_displacement(a: Fraction, b: Fraction, v0: Fraction, instant: Fraction, precision: int) -> Decimal:
    """Displacement via ln cos(phi-theta) - ln cos(phi). Short steps cancel in the subtraction."""
    with localcontext() as ctx:
        ctx.prec = precision
        big_a, big_b, big_v, big_t = _dec(a), _dec(b), _dec(v0), _dec(instant)
        omega = (big_a * big_b).sqrt()
        kappa = (big_b / big_a).sqrt()
        theta = omega * big_t
        phi = _atan(kappa * big_v)
        _sine_end, cosine_end = _sin_cos(phi - theta)
        _sine_start, cosine_start = _sin_cos(phi)
        return (cosine_end.ln() - cosine_start.ln()) / big_b


def inverted_time(a: Fraction, b: Fraction, v0: Fraction, speed: Fraction) -> Decimal:
    """Recover elapsed time from the endpoint speed. Stable atan difference."""
    with localcontext() as ctx:
        ctx.prec = 60
        big_a, big_b = _dec(a), _dec(b)
        kappa_sq = big_b / big_a
        numerator = kappa_sq.sqrt() * _dec(v0 - speed)
        denominator = Decimal(1) + kappa_sq * _dec(v0) * _dec(speed)
        return _atan(numerator / denominator) / (big_a * big_b).sqrt()


def log_displacement(a: Fraction, b: Fraction, v0: Fraction, speed: Fraction) -> Decimal:
    """Recover displacement from the endpoint speed by integrating v dv/(a+b v^2)."""
    with localcontext() as ctx:
        ctx.prec = 60
        small = b * (v0 - speed) * (v0 + speed) / (a + b * speed * speed)
        return (Decimal(1) + _dec(small)).ln() / (2 * _dec(b))


def binary64_closed_speed(a: Fraction, b: Fraction, v0: Fraction, instant: Fraction) -> float:
    if instant == 0:
        return float(v0)
    omega = math.sqrt(float(a) * float(b))
    kappa = math.sqrt(float(b) / float(a))
    tangent = math.tan(omega * float(instant))
    return (float(v0) - tangent / kappa) / (1 + kappa * float(v0) * tangent)


def require_flat_coast(literals: dict[str, str]) -> None:
    """Refuse controls outside flat road, zero wind, zero throttle and zero brake."""
    for name in ZERO_CONTROLS:
        if Fraction(literals[name]) != 0:
            raise CoastDomainError(f"{name} is outside the flat zero-control reduction")
    for name in (
        "mass-kg",
        "drag-area-m2",
        "rolling-coefficient",
        "air-density-kg-m3",
        "initial-speed",
        "duration",
        "step-s",
        "wheel-radius-m",
        "friction-coefficient",
    ):
        if Fraction(literals[name]) <= 0:
            raise CoastDomainError(f"{name} is outside the positive coast reduction")


def _literal(value: object) -> str:
    if isinstance(value, bool) or value is None or not isinstance(value, (int, str)):
        raise CoastDomainError("pilot value is not a decimal literal")
    return str(value)


def _token_rows(payload: dict) -> list[tuple[str, str, dict[str, str]]]:
    baseline = {name: _literal(spec["value"]) for name, spec in payload["baseline"].items()}
    rows = []
    for candidate in payload["candidates"]:
        for scenario in payload["scenarios"]:
            merged = dict(baseline)
            for source in (candidate["overrides"], scenario["overrides"]):
                for name, spec in source.items():
                    merged[name] = _literal(spec["value"])
            rows.append((str(candidate["id"]), str(scenario["id"]), merged))
    return rows


def record_times(step: Fraction, duration: Fraction, count: int) -> tuple[Fraction, ...]:
    """Same public grid as the record plan: min(i * step, duration)."""
    if count < 2 or step <= 0 or duration <= 0:
        raise CoastDomainError("record grid needs a positive step, duration and sample count")
    return tuple(min(Fraction(index) * step, duration) for index in range(count))


def _kind(index: int, times: tuple[Fraction, ...], step: Fraction, duration: Fraction) -> str:
    if index == 0:
        if times[0] != 0:
            raise CoastDomainError("record plan does not start at zero")
        return "start"
    width = times[index] - times[index - 1]
    if index < len(times) - 1:
        if width != step or times[index] >= duration:
            raise CoastDomainError("interior sample is not a full recorded step")
        return "full_step"
    if times[index] != duration or width <= 0 or width >= step:
        raise CoastDomainError("final sample is not the shortened end step")
    return "shortened_end"


def _coefficients(literals: dict[str, str]) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    mass = Fraction(literals["mass-kg"])
    area = Fraction(literals["drag-area-m2"])
    rolling = Fraction(literals["rolling-coefficient"])
    density = Fraction(literals["air-density-kg-m3"])
    speed = Fraction(literals["initial-speed"])
    return mass, rolling * GRAVITY, Fraction(1, 2) * density * area / mass, speed


def _evaluate(path: Path | None = None) -> tuple[_Point, ...]:
    pilot = PILOT_PATH if path is None else path
    raw = pilot.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise CoastDomainError("pilot bytes are not the locked LF document")
    payload = json.loads(raw.decode("utf-8"), parse_float=str)
    study = load_definition(pilot)
    plan = make_plan(study)
    if study.study_identity != STUDY_IDENTITY or study.model.value != "legacy":
        raise CoastDomainError("this reference is only the frozen public legacy pilot")
    if study.powertrain.value != "combustion":
        raise CoastDomainError("this reference does not retarget another powertrain")
    tokens = _token_rows(payload)
    if len(tokens) != len(plan.cases) or plan.estimated_rows != sum(case.expected_rows for case in plan.cases):
        raise CoastDomainError("plan binding does not match the pilot literals")
    points: list[_Point] = []
    for (candidate_id, scenario_id, literals), case in zip(tokens, plan.cases, strict=True):
        if (candidate_id, scenario_id) != (case.candidate_id, case.scenario_id):
            raise CoastDomainError("token order does not match the plan binding")
        if case.contract.model_version != "assumed-1d-v0.1" or case.contract.csv_schema != "longitudinal-demo-1":
            raise CoastDomainError("model contract is outside the flat legacy reduction")
        bound = dict(case.options)
        if set(bound) != set(literals):
            raise CoastDomainError("bound option names differ from the pilot")
        for name, literal in literals.items():
            if float(literal) != bound[name]:
                raise CoastDomainError("loader float is not the pilot literal")
        require_flat_coast(literals)
        mass, coeff_a, coeff_b, speed = _coefficients(literals)
        step = Fraction(literals["step-s"])
        duration = Fraction(literals["duration"])
        times = record_times(step, duration, case.expected_rows)
        rounding = 8 * (case.expected_rows - 1) * sys.float_info.epsilon * max(1.0, bound["duration"])
        horizon = positive_horizon(coeff_a, coeff_b, speed)
        for index, instant in enumerate(times):
            current = min(index * bound["step-s"], bound["duration"])
            if abs(current - float(instant)) > rounding:
                raise CoastDomainError("exact record time leaves the public grid")
            state = positive_branch(coeff_a, coeff_b, speed, instant)
            points.append(
                _Point(
                    candidate_id,
                    scenario_id,
                    case.case_id,
                    index,
                    _kind(index, times, step, duration),
                    instant,
                    mass,
                    coeff_a,
                    coeff_b,
                    speed,
                    state,
                    horizon,
                )
            )
    if len(points) != plan.estimated_rows:
        raise CoastDomainError("sample count differs from the record plan")
    return tuple(points)


def coast_reference(path: Path | None = None) -> tuple[dict[str, str], ...]:
    """Forty-eight public coast samples for the frozen pilot.

    Keys are ``SAMPLE_KEYS``. Call it with no arguments from a checkout that
    contains ``tools/qa/rd72/pilot.json``.
    """
    return tuple(point.row() for point in _evaluate(path))


def summary_block(path: Path | None = None) -> str:
    """Public extrema. One ``name=value`` line each, ending in a newline."""
    points = _evaluate(path)
    first = [point for point in points if point.case_id == points[0].case_id]
    expected_grid = (Fraction(0), Fraction(1, 100), Fraction(1, 50), Fraction(1, 40))
    if tuple(point.time for point in first) != expected_grid or len(points) != 48:
        raise CoastDomainError("summary does not match the twelve-case record grid")
    ends = [point for point in points if point.kind == "shortened_end"]
    starts = [point for point in points if point.kind == "start"]
    strongest = min(starts, key=lambda point: point.state.acceleration)
    largest_drop = max(ends, key=lambda point: point.v0 - point.state.speed)
    lowest = min(ends, key=lambda point: point.state.speed)
    farthest = max(ends, key=lambda point: point.state.position)
    horizons = min(points, key=lambda point: point.horizon)

    def gap(point: _Point) -> Fraction:
        power = point.mass * (point.a + point.b * point.v0 * point.v0) * point.v0
        kinetic = point.mass * (point.v0 * point.v0 - point.state.speed * point.state.speed) / 2
        return power * point.time - kinetic

    rectangle = max(ends, key=gap)
    lines = [
        "samples=48",
        "cases=12",
        "grid_s=0 0.01 0.02 0.025",
        "full_width_s=0.01",
        "last_width_s=0.005",
        f"strongest_initial_acceleration_m_s2={publish(strongest.state.acceleration)}",
        f"strongest_case={strongest.candidate_id}/{strongest.scenario_id}",
        f"largest_speed_drop_m_s={publish(largest_drop.v0 - largest_drop.state.speed)}",
        f"largest_drop_case={largest_drop.candidate_id}/{largest_drop.scenario_id}",
        f"lowest_end_speed_m_s={publish(lowest.state.speed)}",
        f"lowest_end_case={lowest.candidate_id}/{lowest.scenario_id}",
        f"farthest_position_m={publish(farthest.state.position)}",
        f"farthest_case={farthest.candidate_id}/{farthest.scenario_id}",
        f"largest_rectangle_gap_J={publish(gap(rectangle))}",
        f"rectangle_case={rectangle.candidate_id}/{rectangle.scenario_id}",
        f"shortest_positive_horizon_s={publish(horizons.horizon)}",
        f"horizon_case={horizons.candidate_id}/{horizons.scenario_id}",
        "max_speed_remainder_below_m_s=1e-30",
        "scientific_validation=unvalidated",
    ]
    return "\n".join(lines) + "\n"


def uniform_text(blob: bytes) -> str:
    """Accept one whole-file LF or CRLF translation. Reject CRCRLF and mixed endings."""
    if blob.startswith(b"\xef\xbb\xbf"):
        raise AssertionError("UTF-8 BOM")
    if b"\r\r\n" in blob:
        raise AssertionError("CRCRLF")
    if b"\r\n" in blob:
        residual = blob.replace(b"\r\n", b"")
        if b"\n" in residual or b"\r" in residual:
            raise AssertionError("mixed newlines")
        body = blob.replace(b"\r\n", b"\n")
    else:
        if b"\r" in blob:
            raise AssertionError("bare CR")
        body = blob
    if not body.endswith(b"\n"):
        raise AssertionError("missing final newline")
    return body.decode("utf-8")


def _summary_facts(block: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in block.splitlines())


class CoastReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with patch("subprocess.Popen", side_effect=AssertionError("native launch")):
            cls.points = _evaluate()
            cls.rows = tuple(point.row() for point in cls.points)
            cls.summary = summary_block()
        cls.note = uniform_text(REFERENCE_PATH.read_bytes())

    def test_binding_uses_the_locked_pilot_and_plan(self) -> None:
        raw = PILOT_PATH.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), PILOT_SHA256)
        self.assertNotIn(b"\r", raw)
        self.assertIn(b"pilot.json -text", ATTRIBUTES_PATH.read_bytes())
        self.assertEqual(len(self.rows), 48)
        self.assertEqual(len({row["case_id"] for row in self.rows}), 12)
        self.assertEqual(tuple(self.rows[0]), SAMPLE_KEYS)
        self.assertTrue(all(row["scientific_validation"] == "unvalidated" for row in self.rows))
        study = load_definition(PILOT_PATH)
        self.assertEqual(study.study_identity, STUDY_IDENTITY)
        self.assertEqual(study.study_identity[:8] + study.study_identity[-6:], "d4807a7af0c933")
        self.assertEqual(make_plan(study).estimated_rows, 48)
        self.assertEqual(make_plan(study).estimated_invocations, 24)

    def test_grid_is_start_two_full_steps_and_a_shortened_end(self) -> None:
        kinds = ("start", "full_step", "full_step", "shortened_end")
        times = (
            Fraction(0),
            Fraction(1, 100),
            Fraction(1, 50),
            Fraction(1, 40),
        )
        for offset in range(0, 48, 4):
            group = self.points[offset : offset + 4]
            self.assertEqual(tuple(point.kind for point in group), kinds)
            self.assertEqual(tuple(point.time for point in group), times)
            self.assertLess(group[-1].time - group[-2].time, group[1].time - group[0].time)
            self.assertEqual(group[-1].time - group[-2].time, Fraction(1, 200))
        self.assertNotEqual(record_times(Fraction(1, 100), Fraction(1, 40), 4)[-1], 3 * Fraction(1, 100))

    def test_closed_form_series_and_integral_agree(self) -> None:
        for point in self.points:
            speed, position = closed_form(point.a, point.b, point.v0, point.time)
            self.assertLess(abs(speed - _dec(point.state.speed)), ANALYTIC_ROUNDING)
            self.assertLess(abs(position - _dec(point.state.position)), ANALYTIC_ROUNDING)
            self.assertLess(abs(inverted_time(point.a, point.b, point.v0, point.state.speed) - _dec(point.time)), ANALYTIC_ROUNDING)
            self.assertLess(abs(log_displacement(point.a, point.b, point.v0, point.state.speed) - _dec(point.state.position)), ANALYTIC_ROUNDING)
            binary = binary64_closed_speed(point.a, point.b, point.v0, point.time)
            ulp = math.ulp(max(abs(binary), 1.0))
            self.assertLessEqual(abs(binary - float(point.state.speed)), 16 * ulp)
            self.assertLess(point.state.speed_remainder, REMAINDER_LIMIT)
            if point.time > 0:
                self.assertLess(point.state.speed, point.v0)
                self.assertGreater(point.state.position, 0)
                self.assertLess(point.state.acceleration, 0)
            else:
                self.assertEqual(point.state.speed, point.v0)
                self.assertEqual(point.state.position, 0)

    def test_short_time_log_subtraction_is_not_the_published_value(self) -> None:
        point = next(item for item in self.points if item.kind == "full_step" and item.index == 1)
        series = _dec(point.state.position)
        stable = closed_form(point.a, point.b, point.v0, point.time)[1]
        unstable = unstable_displacement(point.a, point.b, point.v0, point.time, 8)
        self.assertLess(abs(stable - series), ANALYTIC_ROUNDING)
        self.assertGreater(abs(unstable - series), Decimal("1e-8"))

    def test_equal_final_step_is_not_a_recorded_sample(self) -> None:
        point = next(item for item in self.points if item.kind == "shortened_end")
        equal_end = positive_branch(point.a, point.b, point.v0, 3 * Fraction(1, 100))
        self.assertNotEqual(publish(equal_end.position), point.row()["position_m"])
        self.assertGreater(abs(equal_end.position - point.state.position), Fraction(1, 20))
        self.assertGreater(abs(equal_end.position - point.state.position), point.state.position_remainder * 10**20)

    def test_dimension_error_exceeds_the_remainder(self) -> None:
        point = next(item for item in self.points if item.kind == "shortened_end")
        # a is m/s^2. Crr*m*g is the rolling force in newtons, and 1/2 rho CdA is not per mass.
        force_as_acceleration = point.a * point.mass
        first_order = abs(force_as_acceleration - point.a) * point.time
        self.assertGreater(first_order, 1)
        self.assertGreater(first_order, point.state.speed_remainder * 10**20)
        with self.assertRaises(CoastDomainError):
            positive_branch(force_as_acceleration, point.b * point.mass, point.v0, point.time)

    def test_aero_sign_error_is_rejected_and_changes_the_initial_acceleration(self) -> None:
        for point in self.points:
            if point.index != 0:
                continue
            resisting = -(point.a + point.b * point.v0 * point.v0)
            flipped = -(point.a - point.b * point.v0 * point.v0)
            self.assertEqual(point.state.acceleration, resisting)
            self.assertNotEqual(publish(resisting), publish(flipped))
            self.assertLess(resisting, 0)
            self.assertGreater(abs(flipped - resisting), point.b * point.v0 * point.v0)
        fast = next(item for item in self.points if item.scenario_id == "v100_rr10" and item.index == 0)
        self.assertGreater(-(fast.a - fast.b * fast.v0 * fast.v0), 0)
        with self.assertRaises(CoastDomainError):
            positive_branch(fast.a, -fast.b, fast.v0, fast.time)

    def test_display_speed_conversion_is_not_rounding(self) -> None:
        seen = set()
        for point in self.points:
            if point.scenario_id in seen or point.kind != "shortened_end":
                continue
            seen.add(point.scenario_id)
            shown = 60 if point.scenario_id.startswith("v60") else 100
            label = Fraction(shown) / Fraction("3.6")
            self.assertEqual(float(point.v0), float(label))
            self.assertNotEqual(point.v0, label)
            substituted = positive_branch(point.a, point.b, label, point.time)
            self.assertNotEqual(publish(substituted.speed), publish(point.state.speed))
            self.assertGreater(abs(substituted.speed - point.state.speed), point.state.speed_remainder * 10**6)
            displayed = positive_branch(point.a, point.b, Fraction(shown), point.time)
            self.assertGreater(abs(displayed.speed - point.state.speed), 1)

    def test_initial_power_times_duration_is_not_the_kinetic_loss(self) -> None:
        for point in self.points:
            if point.kind != "shortened_end":
                continue
            power = point.mass * (point.a + point.b * point.v0 * point.v0) * point.v0
            kinetic = point.mass * (point.v0 * point.v0 - point.state.speed * point.state.speed) / 2
            gap = power * point.time - kinetic
            uncertainty = point.mass * point.v0 * point.state.speed_remainder
            self.assertGreater(gap, 0)
            self.assertGreater(gap, uncertainty * 10**20)
            self.assertNotEqual(publish(power * point.time), publish(kinetic))

    def test_analytic_agreement_stays_unvalidated(self) -> None:
        self.assertTrue(all(row["scientific_validation"] == "unvalidated" for row in self.rows))
        self.assertIn("scientific_validation=unvalidated", self.summary)
        self.assertIn("unvalidated", self.note)
        self.assertNotIn("scientific_validation=validated", self.note)

    def test_domain_refuses_stop_grade_wind_throttle_and_brake(self) -> None:
        point = self.points[0]
        with self.assertRaises(CoastDomainError):
            positive_branch(point.a, point.b, point.v0, point.horizon)
        with self.assertRaises(CoastDomainError):
            positive_branch(point.a, point.b, point.v0, Fraction(-1, 1000))
        self.assertGreater(point.horizon, 60)
        self.assertLess(point.time, point.horizon)
        payload = json.loads(PILOT_PATH.read_bytes().decode("utf-8"), parse_float=str)
        _candidate, _scenario, literals = _token_rows(payload)[0]
        for name, bad in (("road-grade", "0.01"), ("wind", "1"), ("throttle", "0.2"), ("brake", "0.2")):
            edited = dict(literals)
            edited[name] = bad
            with self.assertRaises(CoastDomainError):
                require_flat_coast(edited)

    def test_newline_channels_and_native_stream(self) -> None:
        self.assertEqual(uniform_text(b"status=ok\n"), "status=ok\n")
        self.assertEqual(uniform_text(b"status=ok\r\n"), "status=ok\n")
        for blob in (b"status=ok\r\r\n", b"status=ok\r\nnext\n", b"status=ok\rstatus"):
            with self.assertRaises(AssertionError):
                uniform_text(blob)
        buffer = io.StringIO()
        print("status=ok", file=buffer)
        self.assertEqual(buffer.getvalue(), "status=ok\n")
        raw = io.BytesIO()
        wrapper = io.TextIOWrapper(raw, encoding="utf-8", newline="\r\n")
        wrapper.write("status=ok\n")
        wrapper.flush()
        self.assertEqual(raw.getvalue(), b"status=ok\r\n")
        binary = io.BytesIO()
        binary.write(b"status=ok\n")
        self.assertEqual(binary.getvalue(), b"status=ok\n")
        self.assertNotEqual(binary.getvalue(), b"status=ok\r\r\n")
        proc = subprocess.run(
            [sys.executable, "-I", "-c", "print('status=ok')"],
            capture_output=True,
            cwd=ROOT,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(proc.stdout, b"status=ok" + os.linesep.encode("ascii"))

    def test_note_states_the_entry_keys_and_summary(self) -> None:
        self.assertIn("coast_reference", self.note)
        for key in SAMPLE_KEYS:
            self.assertIn(key, self.note)
        begin = "<!-- coast-summary:start -->\n"
        end = "<!-- coast-summary:end -->"
        start = self.note.find(begin)
        finish = self.note.find(end)
        self.assertGreaterEqual(start, 0)
        self.assertGreater(finish, start)
        self.assertEqual(self.note[start + len(begin) : finish], self.summary)
        facts = _summary_facts(self.summary)
        for name in ("largest_drop_case", "strongest_case", "lowest_end_case", "farthest_case"):
            self.assertIn(facts[name], self.note)
        self.assertIn("9.80665", self.note)
        self.assertIn("ROUND_HALF_UP", self.note)
        self.assertIn("dv/dt", self.note)
        self.assertIn("simulation.cpp", self.note)
        self.assertIn(STUDY_IDENTITY, self.note)


if __name__ == "__main__":
    unittest.main()
