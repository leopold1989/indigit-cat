"""Exact whole-vehicle rolling-force decision at one frozen-pilot speed.

Operator-local function. It does not install a CLI, read a measurement card
or a directory, call a model, or apply force to a vehicle. Supplied bounds are
not treated as proof that a measurement is authentic.
"""

from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_interval_input import BoundInputError, parse_crr_literal
from tools.qa.rd72_interval_math import (
    REL_CROSS,
    REL_STRICT,
    REL_TIE,
    REL_TOUCH,
    REL_UNKNOWN,
    as_fraction,
    bind_study,
    classify_interval,
    saving_drag,
)
from tools.qa.rd72_proposal_input import load_pilot

_SCENARIO_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_MAX_DECIMAL_DIGITS = 256
_MAX_BITS = 2048
_CLASSIFICATIONS = frozenset({
    "invalid_bound",
    "invalid_condition",
    "unbound_condition",
    "pilot_rejected",
})
_ASSUMPTIONS = (
    "zero wind and flat road",
    "positive initial speed in m/s, taken from the bound scenario value, not from its label",
    "initial coast: zero throttle and zero brake; not a driven cycle and not cycle energy",
    "fixed lighter and lower_drag designs",
    "S = R_roll,lower_drag - R_roll,lighter, whole-vehicle rolling magnitudes in N; negative S is allowed",
    "S already includes load, so the nominal mass rolling term is not added again",
    "rho is only the frozen pilot nominal; a different field density blocks a direct conclusion",
    "nominal Crr labels at the same speed are context, not a second measurement",
    "receiving S does not confirm that a measurement is authentic, complete, or independent",
    "no force is applied to a vehicle",
    "scientific_validation remains unvalidated",
)


class PairedForceRejected(Exception):
    """Rejection whose message is only a classification.

    The text does not include a filesystem path, a scenario id, or a bound.
    """

    classification: str

    def __init__(self, classification: str) -> None:
        if classification not in _CLASSIFICATIONS:
            classification = "pilot_rejected"
        self.classification = classification
        super().__init__(classification)


def paired_force(
    pilot: Path | str,
    scenario_id: str,
    s_lower: Any = None,
    s_upper: Any = None,
) -> dict[str, Any]:
    """Compare lighter and lower_drag at the speed bound to one existing scenario.

    ``s_lower`` and ``s_upper`` are the closed interval of engineer-supplied S in
    newtons. Both omitted: return the critical S and the conditional rule, with
    no selection. One side, a float, a bool, a reversed interval, or an unbound
    scenario is rejected.
    """

    try:
        return _paired_force(pilot, scenario_id, s_lower, s_upper)
    except PairedForceRejected as rejected:
        raise PairedForceRejected(rejected.classification) from None


def _paired_force(pilot, scenario_id, s_lower, s_upper) -> dict[str, Any]:
    _require_scenario_id(scenario_id)
    lower, upper = _require_bounds(s_lower, s_upper)
    path = _require_pilot_path(pilot)
    try:
        _data, digest, definition = load_pilot(path)
        plan = make_plan(definition)
        study = bind_study(definition, plan)
    except (StudyError, OSError, ValueError, ZeroDivisionError):
        raise PairedForceRejected("pilot_rejected")
    try:
        return _decide(definition, plan, study, digest, scenario_id, lower, upper)
    except PairedForceRejected:
        raise
    except (StudyError, OSError, ValueError, ZeroDivisionError, KeyError, TypeError, ArithmeticError):
        raise PairedForceRejected("pilot_rejected")


def _decide(definition, plan, study, digest: str, scenario_id: str, lower, upper) -> dict[str, Any]:
    matches = [speed for speed, ids in study["speeds"].items() if scenario_id in ids]
    if len(matches) != 1:
        raise PairedForceRejected("unbound_condition")
    speed = matches[0]
    if speed <= 0:
        raise PairedForceRejected("pilot_rejected")
    rho = study["rho"]
    if not isinstance(rho, Fraction) or rho <= 0:
        raise PairedForceRejected("pilot_rejected")
    aero_gap = saving_drag(speed, rho)
    critical = aero_gap / speed
    relation = classify_interval(lower, upper, critical)
    cases = _design_cases(plan, scenario_id)
    context = _crr_context(definition, study["speeds"][speed], scenario_id)
    result: dict[str, Any] = {
        "schema": "rd72-paired-force-1",
        "scenario_id": scenario_id,
        "speed_m_s": speed,
        "speed_basis": "pilot_initial_speed_si",
        "rho_kg_m3": rho,
        "rho_source": "frozen_pilot_nominal",
        "field_density": "do_not_conclude_if_different",
        "critical_S_N": critical,
        "saving_drag_W": aero_gap,
        "conditions": {
            "below_critical": "lower_drag",
            "at_critical": "tie",
            "above_critical": "lighter",
        },
        "interval_relation": relation,
        "selection": None,
        "s_interval_N": None,
        "d_interval_W": None,
        "endpoint_choices": None,
        "case_ids": cases,
        "nominal_crr_context": context,
        "coast_inputs": _coast_inputs(definition),
        "study_identity": study["study_identity"],
        "source_sha256": digest,
        "units": {"S": "N", "D": "W", "speed": "m/s", "rho": "kg/m^3"},
        "definitions": {
            "S": "R_roll,lower_drag - R_roll,lighter",
            "D": "P_lighter - P_lower_drag",
            "formula": "saving_drag(v, rho) - v*S",
            "positive_S": "lighter has the smaller rolling magnitude",
            "positive_D": "lower_drag",
            "negative_D": "lighter",
        },
        "assumptions": _ASSUMPTIONS,
        "bounds_supplied": lower is not None,
        "measurement_verified": False,
        "authenticity_confirmed": False,
        "nominal_mass_term_added": False,
        "force_applied": False,
        "scientific_validation": "unvalidated",
        "source": "assumed",
        "labels": ("assumed", "analytical", "unvalidated"),
    }
    if lower is None:
        if relation != REL_UNKNOWN:
            raise PairedForceRejected("pilot_rejected")
        return result
    if relation not in {REL_STRICT, REL_TOUCH, REL_TIE, REL_CROSS}:
        raise PairedForceRejected("invalid_bound")
    d_at_lower = aero_gap - speed * lower
    d_at_upper = aero_gap - speed * upper
    low_choice = _choice(d_at_lower)
    high_choice = _choice(d_at_upper)
    if relation == REL_STRICT:
        result["selection"] = low_choice
    elif relation == REL_TIE:
        result["selection"] = "tie"
    result["s_interval_N"] = {"lower": lower, "upper": upper, "closed": True}
    result["d_interval_W"] = {
        "lower": d_at_upper,
        "upper": d_at_lower,
        "closed": True,
        "order": "reversed_from_S",
    }
    result["endpoint_choices"] = {
        "at_s_lower": {"S_N": lower, "D_W": d_at_lower, "choice": low_choice},
        "at_s_upper": {"S_N": upper, "D_W": d_at_upper, "choice": high_choice},
    }
    return result


def _choice(gap: Fraction) -> str:
    if gap > 0:
        return "lower_drag"
    if gap < 0:
        return "lighter"
    return "tie"


def _design_cases(plan, scenario_id: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for case in plan.cases:
        if case.scenario_id == scenario_id and case.candidate_id in {"lighter", "lower_drag"}:
            if case.candidate_id in found:
                raise PairedForceRejected("pilot_rejected")
            found[case.candidate_id] = case.case_id
    if set(found) != {"lighter", "lower_drag"}:
        raise PairedForceRejected("pilot_rejected")
    return found


def _crr_context(definition, scenario_ids: list[str], selected: str) -> dict[str, Any]:
    labels = []
    for scenario in definition.scenarios:
        if scenario.id not in scenario_ids:
            continue
        nominal = None
        for item in scenario.overrides:
            if item.name == "rolling-coefficient":
                if item.value is None:
                    raise PairedForceRejected("pilot_rejected")
                nominal = as_fraction(item.value)
        if nominal is None:
            raise PairedForceRejected("pilot_rejected")
        labels.append({
            "scenario_id": scenario.id,
            "nominal_crr": nominal,
            "selected": scenario.id == selected,
            "used_in_S": False,
        })
    labels.sort(key=lambda item: item["scenario_id"])
    if not any(item["selected"] for item in labels):
        raise PairedForceRejected("unbound_condition")
    return {
        "absorbed_as_measurement": False,
        "same_speed_labels": tuple(labels),
    }


def _coast_inputs(definition) -> dict[str, Fraction]:
    found: dict[str, Fraction] = {}
    for item in definition.baseline:
        if item.name in {"wind", "road-grade", "throttle", "brake"}:
            if item.value is None:
                raise PairedForceRejected("pilot_rejected")
            found[item.name] = as_fraction(item.value)
    if set(found) != {"wind", "road-grade", "throttle", "brake"}:
        raise PairedForceRejected("pilot_rejected")
    return found


def _require_scenario_id(scenario_id: str) -> None:
    if not isinstance(scenario_id, str) or _SCENARIO_ID.fullmatch(scenario_id) is None:
        raise PairedForceRejected("invalid_condition")


def _require_pilot_path(pilot: Path | str) -> Path:
    if isinstance(pilot, bool) or isinstance(pilot, (bytes, bytearray)):
        raise PairedForceRejected("pilot_rejected")
    if isinstance(pilot, Path):
        return pilot
    if isinstance(pilot, str):
        if not pilot or len(pilot) > 4096:
            raise PairedForceRejected("pilot_rejected")
        return Path(pilot)
    raise PairedForceRejected("pilot_rejected")


def _require_bounds(lower: Any, upper: Any) -> tuple[Fraction | None, Fraction | None]:
    if lower is None and upper is None:
        return None, None
    lo = _one_bound(lower)
    hi = _one_bound(upper)
    if lo is None or hi is None or hi < lo:
        raise PairedForceRejected("invalid_bound")
    return lo, hi


def _one_bound(value: Any) -> Fraction | None:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise PairedForceRejected("invalid_bound")
    if isinstance(value, int):
        return _bounded_fraction(Fraction(value))
    if isinstance(value, Fraction):
        return _bounded_fraction(value)
    if isinstance(value, str):
        try:
            parsed = parse_crr_literal(value, field="S")
        except BoundInputError:
            raise PairedForceRejected("invalid_bound") from None
        if not isinstance(parsed, Fraction):
            raise PairedForceRejected("invalid_bound")
        return _bounded_fraction(parsed)
    raise PairedForceRejected("invalid_bound")


def _bounded_fraction(value: Fraction) -> Fraction:
    if value.numerator.bit_length() > _MAX_BITS or value.denominator.bit_length() > _MAX_BITS:
        raise PairedForceRejected("invalid_bound")
    if _decimal_digits(value.numerator) > _MAX_DECIMAL_DIGITS or _decimal_digits(value.denominator) > _MAX_DECIMAL_DIGITS:
        raise PairedForceRejected("invalid_bound")
    return value


def _decimal_digits(magnitude: int) -> int:
    if magnitude < 0:
        magnitude = -magnitude
    if magnitude < 1000000:
        return len(str(magnitude))
    digits = (magnitude.bit_length() * 30103) // 100000
    power = 10 ** digits
    if power > magnitude:
        while power > magnitude:
            power //= 10
            digits -= 1
        return digits + 1
    while power <= magnitude:
        power *= 10
        digits += 1
    return digits
