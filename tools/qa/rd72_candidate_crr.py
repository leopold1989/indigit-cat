"""Assumed per-candidate Crr margin for the frozen RD72 pilot.

`candidate_sensitivity` is a pure function. Callers pass the objects returned by
one `load_definition` and `make_plan` plus a dimensionless non-negative
`Fraction` bound. It does not open files, rebuild the plan, start the solver,
or read a proposal. The result is an analytical hypothesis: `source` is
`assumed`, `scientific_validation` is `unvalidated`, and `results` stays
`unknown`.
"""

from __future__ import annotations

from fractions import Fraction
from pathlib import PurePath
from typing import Any

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_interval_math import (
    G,
    G_SOURCE,
    REL_CROSS,
    REL_STRICT,
    REL_TIE,
    REL_TOUCH,
    as_fraction,
    bind_study,
    classify_interval,
    json_float,
    saving_drag,
    saving_mass,
)

SCHEMA = "rd72-candidate-crr-sensitivity-1"
EXPECTED_STUDY_IDENTITY = (
    "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
)
_SI = {
    "mass-kg": "kg",
    "drag-area-m2": "m^2",
    "initial-speed": "m/s",
    "rolling-coefficient": "1",
    "air-density-kg-m3": "kg/m^3",
    "road-grade": "1",
    "wind": "m/s",
    "throttle": "1",
    "brake": "1",
}
_COAST = ("road-grade", "wind", "throttle", "brake")
_RELATIONS = {REL_STRICT, REL_TOUCH, REL_CROSS, REL_TIE}


def candidate_sensitivity(definition, plan, bound: Fraction) -> dict[str, Any]:
    """Worst-case selection margin when each candidate's Crr can move independently.

    Nominal gap ``D = P_lighter - P_lower_drag`` uses each case's own mass and
    CdA. ``D > 0`` means lower_drag uses less power. With ``C_L = C + eL`` and
    ``C_D = C + eD``, the gap moves by ``v g (m_lighter eL - m_lower_drag eD)``
    for ``-bound <= eL, eD <= bound``. A shared shift is the special case
    ``eL = eD``. Comparisons stay exact ``Fraction`` values; JSON numbers are
    produced only for the returned payload. ``bound`` of 0 is legal. Bool and
    negative bounds are rejected. If any closed interval ``[C - bound, C + bound]``
    leaves the declared rolling-coefficient range, this raises ``StudyError``
    instead of clipping that interval.

    An out-of-range shared-Crr intersection does not mean an independent
    deviation cannot reverse the nominal choice. ``independent_tie_bound`` is the
    smallest ``b*`` at which the worst opposite deviations can tie, and
    ``independent_tie_in_range`` says whether ``C ± b*`` still lies in the
    declared range.
    """

    _reject_external(definition, plan)
    bound = _require_bound(bound)
    study = bind_study(definition, plan)
    if study["study_identity"] != EXPECTED_STUDY_IDENTITY:
        raise StudyError(
            ErrorCode.INPUT,
            "$.study_identity",
            f"study_identity {study['study_identity']} differs from frozen pilot {EXPECTED_STUDY_IDENTITY}",
        )
    if definition.model != "legacy":
        raise StudyError(ErrorCode.INPUT, "$.model", "legacy coast formula is required")
    _check_units(definition.baseline, "$.baseline")
    for candidate in definition.candidates:
        _check_units(candidate.overrides, f"$.candidates.{candidate.id}")
    for scenario in definition.scenarios:
        _check_units(scenario.overrides, f"$.scenarios.{scenario.id}")

    prepared = [_prepare(definition, _case_index(plan), scenario, study) for scenario in definition.scenarios]
    offenders = [
        item["scenario_id"]
        for item in prepared
        if item["crr"] - bound < study["declared_lo"] or item["crr"] + bound > study["declared_hi"]
    ]
    if offenders:
        names = ", ".join(item["scenario_id"] for item in prepared if item["scenario_id"] in set(offenders))
        raise StudyError(
            ErrorCode.DOMAIN,
            "$.baseline.rolling-coefficient.range",
            "closed Crr interval [C-b, C+b] exits the declared range for "
            f"{names}; not truncated",
        )

    prepared.sort(key=lambda item: (item["speed"], item["crr"], item["scenario_id"]))
    rows = [_row(item, bound, study["declared_lo"], study["declared_hi"]) for item in prepared]
    return {
        "schema": SCHEMA,
        "study_identity": study["study_identity"],
        "study_id": study["study_id"],
        "bound": json_float(bound),
        "source": "assumed",
        "scientific_validation": "unvalidated",
        "invocations_started": 0,
        "results": "unknown",
        "declared_crr_range": {
            "min": json_float(study["declared_lo"]),
            "max": json_float(study["declared_hi"]),
            "unit": "1",
        },
        "units": {
            "bound": "1",
            "crr": "1",
            "speed": "m/s",
            "power": "W",
            "force": "N",
            "mass": "kg",
            "cda": "m^2",
            "gravity": "m/s^2",
            "density": "kg/m^3",
        },
        "constants": {
            "gravity_mps2": json_float(G),
            "gravity_source": G_SOURCE,
            "air_density_kg_m3": json_float(study["rho"]),
        },
        "formulae": {
            "power_W": "(Crr * mass_kg * g + 0.5 * rho * CdA * v^2) * v",
            "gap_W": "P_lighter - P_lower_drag",
            "gap_deviation_W": "v * g * (m_lighter * e_lighter - m_lower_drag * e_lower_drag)",
            "tie_extra_lighter_N": "-(P_lighter - P_lower_drag) / v",
            "independent_tie_bound": "abs(nominal_gap_W) / (v * g * (m_lighter + m_lower_drag))",
            "common_tie_crr": "shared Crr at which the gap is zero; masses are the case masses, not the mass reduction",
        },
        "scenarios": rows,
    }


def _reject_external(definition, plan) -> None:
    if isinstance(definition, (str, bytes, PurePath)) or isinstance(plan, (str, bytes, PurePath)):
        raise ValueError("pass definition and plan objects, not a file name or path")
    if isinstance(definition, (dict, list)) or isinstance(plan, (dict, list)):
        raise ValueError("pass definition and plan objects, not JSON")


def _require_bound(bound: Fraction) -> Fraction:
    if isinstance(bound, bool) or not isinstance(bound, Fraction):
        raise ValueError("bound must be a non-negative Fraction")
    if bound < 0:
        raise ValueError("bound must be a non-negative Fraction")
    return bound


def _check_units(parameters, path: str) -> None:
    for item in parameters:
        expected = _SI.get(item.name)
        if expected is not None and item.unit != expected:
            raise StudyError(ErrorCode.INPUT, f"{path}.{item.name}.unit", f"expected SI unit {expected}")


def _case_index(plan) -> dict[tuple[str, str], Any]:
    index: dict[tuple[str, str], Any] = {}
    for case in plan.cases:
        key = (case.candidate_id, case.scenario_id)
        if key in index:
            raise StudyError(ErrorCode.DUPLICATE, "$.plan", f"duplicate case for {key[0]} {key[1]}")
        index[key] = case
    return index


def _named(parameters, name: str):
    for item in parameters:
        if item.name == name:
            return item
    return None


def _resolved(definition, candidate_id: str, name: str) -> Fraction:
    baseline = _named(definition.baseline, name)
    candidate = next(item for item in definition.candidates if item.id == candidate_id)
    chosen = _named(candidate.overrides, name) or baseline
    if chosen is None or chosen.value is None:
        raise StudyError(ErrorCode.MISSING, f"$.candidates.{candidate_id}.{name}", f"missing {name}")
    return as_fraction(chosen.value)


def _override(scenario, name: str) -> Fraction | None:
    item = _named(scenario.overrides, name)
    if item is None:
        return None
    if item.value is None:
        raise StudyError(ErrorCode.MISSING, f"$.scenarios.{scenario.id}.{name}", f"missing {name}")
    return as_fraction(item.value)


def _coast(options: dict, path: str) -> None:
    for name in _COAST:
        if name not in options:
            raise StudyError(ErrorCode.MISSING, f"{path}.{name}", f"missing {name}")
        if as_fraction(options[name]) != 0:
            raise StudyError(ErrorCode.DOMAIN, f"{path}.{name}", "initial coast resistance requires zero")


def _shared_option(light: dict, drag: dict, name: str, path: str) -> Fraction:
    if name not in light or name not in drag:
        raise StudyError(ErrorCode.MISSING, f"{path}.{name}", f"missing {name}")
    left, right = as_fraction(light[name]), as_fraction(drag[name])
    if left != right:
        raise StudyError(ErrorCode.INPUT, f"{path}.{name}", "lighter and lower_drag cases disagree")
    return left


def _matches(path: str, name: str, actual: Fraction, expected: Fraction) -> None:
    if actual != expected:
        raise StudyError(ErrorCode.INPUT, f"{path}.{name}", "case value differs from the frozen definition")


def _prepare(definition, index: dict[tuple[str, str], Any], scenario, study: dict[str, Any]) -> dict[str, Any]:
    path = f"$.scenarios.{scenario.id}"
    light = index.get(("lighter", scenario.id))
    drag = index.get(("lower_drag", scenario.id))
    if light is None or drag is None:
        raise StudyError(ErrorCode.MISSING, path, "lighter and lower_drag cases are required")
    light_options, drag_options = dict(light.options), dict(drag.options)
    _coast(light_options, path + ".lighter")
    _coast(drag_options, path + ".lower_drag")
    speed = _shared_option(light_options, drag_options, "initial-speed", path)
    crr = _shared_option(light_options, drag_options, "rolling-coefficient", path)
    rho = _shared_option(light_options, drag_options, "air-density-kg-m3", path)
    speed_expected = _override(scenario, "initial-speed")
    if speed_expected is None:
        speed_expected = _resolved(definition, "lighter", "initial-speed")
    crr_expected = _override(scenario, "rolling-coefficient")
    if crr_expected is None:
        crr_expected = _resolved(definition, "lighter", "rolling-coefficient")
    rho_expected = _override(scenario, "air-density-kg-m3")
    if rho_expected is None:
        rho_expected = _resolved(definition, "lighter", "air-density-kg-m3")
    _matches(path, "initial-speed", speed, speed_expected)
    _matches(path, "rolling-coefficient", crr, crr_expected)
    _matches(path, "air-density-kg-m3", rho, rho_expected)
    if rho != study["rho"]:
        raise StudyError(ErrorCode.INPUT, path + ".air-density-kg-m3", "case density differs from the baseline")
    m_l = as_fraction(light_options["mass-kg"])
    m_d = as_fraction(drag_options["mass-kg"])
    cda_l = as_fraction(light_options["drag-area-m2"])
    cda_d = as_fraction(drag_options["drag-area-m2"])
    _matches(path + ".lighter", "mass-kg", m_l, _resolved(definition, "lighter", "mass-kg"))
    _matches(path + ".lower_drag", "mass-kg", m_d, _resolved(definition, "lower_drag", "mass-kg"))
    _matches(path + ".lighter", "drag-area-m2", cda_l, _resolved(definition, "lighter", "drag-area-m2"))
    _matches(path + ".lower_drag", "drag-area-m2", cda_d, _resolved(definition, "lower_drag", "drag-area-m2"))
    if speed <= 0 or rho <= 0 or m_l <= 0 or m_d <= 0 or m_l == m_d:
        raise StudyError(ErrorCode.DOMAIN, path, "need positive speed, density, and two different positive masses")
    return {
        "scenario_id": scenario.id,
        "lighter_case_id": light.case_id,
        "lower_drag_case_id": drag.case_id,
        "speed": speed,
        "crr": crr,
        "rho": rho,
        "m_l": m_l,
        "m_d": m_d,
        "cda_l": cda_l,
        "cda_d": cda_d,
    }


def _power(crr: Fraction, mass: Fraction, cda: Fraction, speed: Fraction, rho: Fraction) -> Fraction:
    return saving_mass(crr, speed, mass) + saving_drag(speed, rho, cda)


def _range_relation(value: Fraction, lo: Fraction, hi: Fraction) -> str:
    if value < lo:
        return "below_declared_range"
    if value > hi:
        return "above_declared_range"
    if value == lo or value == hi:
        return "on_declared_boundary"
    return "inside_declared_range"


def _preference(gap: Fraction) -> str:
    if gap > 0:
        return "lower_drag"
    if gap < 0:
        return "lighter"
    return "tie"


def _row(item: dict[str, Any], bound: Fraction, declared_lo: Fraction, declared_hi: Fraction) -> dict[str, Any]:
    speed, crr = item["speed"], item["crr"]
    m_l, m_d = item["m_l"], item["m_d"]
    gap = _power(crr, m_l, item["cda_l"], speed, item["rho"]) - _power(crr, m_d, item["cda_d"], speed, item["rho"])
    spread = saving_mass(bound, speed, m_l + m_d)
    min_gap, max_gap = gap - spread, gap + spread
    relation = classify_interval(min_gap, max_gap, Fraction(0))
    if relation not in _RELATIONS:
        raise StudyError(ErrorCode.INPUT, f"$.scenarios.{item['scenario_id']}", "gap interval could not be classified")
    lighter_tie = crr - gap / saving_mass(Fraction(1), speed, m_l)
    drag_tie = crr + gap / saving_mass(Fraction(1), speed, m_d)
    common_tie = crr - gap / saving_mass(Fraction(1), speed, m_l - m_d)
    b_star = Fraction(0) if gap == 0 else abs(gap) / saving_mass(Fraction(1), speed, m_l + m_d)
    return {
        "scenario_id": item["scenario_id"],
        "case_ids": {"lighter": item["lighter_case_id"], "lower_drag": item["lower_drag_case_id"]},
        "speed_m_s": json_float(speed),
        "nominal_crr": json_float(crr),
        "lighter_mass_kg": json_float(m_l),
        "lower_drag_mass_kg": json_float(m_d),
        "lighter_cda_m2": json_float(item["cda_l"]),
        "lower_drag_cda_m2": json_float(item["cda_d"]),
        "nominal_gap_W": json_float(gap),
        "min_gap_W": json_float(min_gap),
        "max_gap_W": json_float(max_gap),
        "tie_extra_lighter_N": json_float(-gap / speed),
        "lighter_only_tie_crr": json_float(lighter_tie),
        "lighter_only_tie_in_range": declared_lo <= lighter_tie <= declared_hi,
        "lighter_only_tie_range_relation": _range_relation(lighter_tie, declared_lo, declared_hi),
        "lower_drag_only_tie_crr": json_float(drag_tie),
        "lower_drag_only_tie_in_range": declared_lo <= drag_tie <= declared_hi,
        "lower_drag_only_tie_range_relation": _range_relation(drag_tie, declared_lo, declared_hi),
        "common_tie_crr": json_float(common_tie),
        "common_tie_in_range": declared_lo <= common_tie <= declared_hi,
        "common_tie_range_relation": _range_relation(common_tie, declared_lo, declared_hi),
        "independent_tie_bound": json_float(b_star),
        "independent_tie_in_range": declared_lo <= crr - b_star and crr + b_star <= declared_hi,
        "nominal_preferred": _preference(gap),
        "relation": relation,
        "perturbed_crr_min": json_float(crr - bound),
        "perturbed_crr_max": json_float(crr + bound),
    }
