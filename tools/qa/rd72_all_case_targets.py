"""Operator-local targets that strictly cover every frozen initial-road-load row.

``all_case_targets(path)`` is the production entry. It reads one local pilot,
binds that snapshot to its plan, and returns two single-variable designs under
the nominal density and under the declared density endpoints. The teaching grid
is fixed at 1 kg and 0.001 m^2 from zero. There is no step argument, CLI,
solver, network call, or pilot write.

``place_teaching_grid`` only snaps one open critical onto that same grid. It
does not search a vehicle, a density, or a step. The frozen pilot does not
land on an exact grid critical and does not lack a grid point, so those cases
are tested through this helper alone.
"""

from __future__ import annotations

import os
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_equivalence_calculation import equivalent_reductions
from tools.qa.rd72_interval_math import (
    G,
    G_SOURCE,
    as_fraction,
    bind_study,
    saving_drag,
    saving_mass,
)
from tools.qa.rd72_proposal_input import (
    EXPECTED_IDENTITY,
    EXPECTED_SHA256,
    exact_quantity,
    load_pilot,
    parse_target,
    require_label,
)

SCHEMA = "rd72-all-case-targets-1"
MASS_STEP = Fraction(1)
CDA_STEP = Fraction(1, 1000)
_STEPS = {"mass-kg": MASS_STEP, "drag-area-m2": CDA_STEP}
_RANGE_LIMIT = 20000
_COAST = ("road-grade", "wind", "throttle", "brake")
_DESIGN = {
    "mass-kg": ("lighter", "lower_drag", "mass_against_unchanged_lower_drag", "kg"),
    "drag-area-m2": ("lower_drag", "lighter", "cda_against_unchanged_lighter", "m^2"),
}

_PROPOSAL_USE = (
    "Copy target_token into the existing command "
    "python -B -m tools.qa.rd72_proposal --input <local pilot> --mass-kg <token> "
    "or --drag-area-m2 <token>. "
    "A nominal proposal uses the nominal_density token. "
    "The declared_density_stress token is a teaching check of the declared density "
    "endpoints, not a measured uncertainty and not another execution. "
    "This function does not edit the pilot, authorize a run budget, or claim the "
    "target can be manufactured."
)


def _require(value: object, name: str) -> Fraction:
    if isinstance(value, bool) or type(value) is not Fraction:
        raise ValueError(name + " must be a Fraction")
    return value


def _token(value: Fraction) -> str:
    if value.denominator == 1:
        token = str(value.numerator)
    else:
        token = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
        if "." in token:
            token = token.rstrip("0").rstrip(".")
    if Fraction(Decimal(token)) != value:
        raise ValueError("decimal token does not preserve the rational")
    return token


def _quantized(value: Fraction) -> bool:
    try:
        dec, number = parse_target(_token(value), "$target")
    except (StudyError, ValueError, ArithmeticError):
        return True
    return not exact_quantity(dec, number)


def _exclusion(
    target: Fraction,
    critical: Fraction,
    *,
    low: Fraction,
    high: Fraction,
    baseline: Fraction,
    previous: Fraction,
) -> dict[str, Any] | None:
    """Syntax first. Equality is a performance miss, not an admissible target."""
    syntactic: str | None = None
    if target < low or target > high:
        syntactic = "outside the declared range"
    elif target >= baseline:
        syntactic = "not strictly below the baseline"
    elif target == previous:
        syntactic = "equals the current override"
    elif _quantized(target):
        syntactic = "not an exact JSON decimal"
    equality = target == critical
    performance = target >= critical
    if syntactic is None and not performance:
        return None
    if syntactic is not None:
        reason = syntactic
        kind = "syntactic"
    elif equality:
        reason = "strict critical falls on this grid point; equality fails"
        kind = "performance"
    else:
        reason = "does not strictly reduce the opponent's initial resistance power"
        kind = "performance"
    return {
        "exclusion": kind,
        "syntactic_exclusion": syntactic,
        "performance_not_met": performance,
        "equality_fails": equality,
        "reason": reason,
    }


def _at_or_below(value: Fraction, step: Fraction) -> Fraction:
    return Fraction((value / step).__floor__()) * step


def _strictly_below(value: Fraction, step: Fraction) -> Fraction:
    aligned = _at_or_below(value, step)
    if aligned >= value:
        aligned -= step
    return aligned


def place_teaching_grid(
    critical: Fraction,
    *,
    parameter: str,
    low: Fraction,
    high: Fraction,
    baseline: Fraction,
    previous: Fraction,
) -> dict[str, Any]:
    """Snap one open critical onto the fixed teaching grid.

    Not a solver: the step is selected only by ``parameter`` and cannot be
    passed in. ``critical`` must already be the open absolute bound.
    """
    if isinstance(parameter, bool) or not isinstance(parameter, str) or parameter not in _STEPS:
        raise ValueError("parameter must be mass-kg or drag-area-m2")
    critical = _require(critical, "critical")
    low = _require(low, "low")
    high = _require(high, "high")
    baseline = _require(baseline, "baseline")
    previous = _require(previous, "previous")
    step = _STEPS[parameter]
    if step <= 0:
        raise ValueError("teaching step must be positive")
    if high < low:
        raise ValueError("declared range is reversed")
    if high - low > step * _RANGE_LIMIT:
        raise ValueError("teaching grid does not search an unbounded range")
    ceiling = _strictly_below(critical, step)
    ceiling = min(ceiling, _at_or_below(high, step))
    ceiling = min(ceiling, _strictly_below(baseline, step))
    chosen: Fraction | None = None
    candidate = ceiling
    seen = 0
    while candidate >= low:
        seen += 1
        if seen > _RANGE_LIMIT:
            raise ValueError("teaching grid does not search an unbounded range")
        if _exclusion(
            candidate, critical, low=low, high=high, baseline=baseline, previous=previous,
        ) is None:
            chosen = candidate
            break
        candidate -= step
    less = None
    if chosen is not None:
        if (chosen / step).denominator != 1:
            raise ValueError("target is not aligned to 0")
        neighbor = chosen + step
        found = _exclusion(neighbor, critical, low=low, high=high, baseline=baseline, previous=previous)
        if found is None:
            raise ValueError("one-grid-less counterexample was admissible")
        less = {"target": neighbor, "target_token": _token(neighbor), **found}
    return {
        "status": "no_solution" if chosen is None else "target",
        "parameter": parameter,
        "step": step,
        "alignment": "multiple of the step from 0",
        "critical_absolute_target": critical,
        "inequality": "strictly_below",
        "critical_is_closed": False,
        "representable_target": chosen,
        "target_token": None if chosen is None else _token(chosen),
        "filled_default": None,
        "one_grid_less": less,
    }


def _as_path(value: object) -> Path:
    if isinstance(value, bool):
        raise ValueError("boolean is not a pilot path")
    if isinstance(value, (bytes, bytearray, dict, list, tuple, int, float)):
        raise ValueError("pass one local pilot path; unbound payload is rejected")
    if any(hasattr(value, name) for name in ("study_identity", "cases", "candidates", "baseline")):
        raise ValueError("pass one local pilot path; unbound definition or plan is rejected")
    if isinstance(value, Path):
        text = os.fspath(value)
        path = value
    elif type(value) is str:
        text = value
        path = Path(value)
    else:
        raise ValueError("pass one local pilot path; unbound payload is rejected")
    if text.startswith(("\\\\", "//")) or "://" in text:
        raise StudyError(ErrorCode.INPUT, "$input", "local file required")
    return path


def _one(parameters, name: str, path: str):
    found = [item for item in parameters if item.name == name]
    if len(found) != 1 or found[0].value is None:
        raise StudyError(ErrorCode.MISSING, path, "frozen parameter value is missing")
    item = found[0]
    require_label(item.source.value, item.calibration_status, path)
    return item


def _span(item, path: str) -> tuple[Fraction, Fraction]:
    low, high = as_fraction(item.range[0]), as_fraction(item.range[1])
    value = as_fraction(item.value)
    if high < low or not low <= value <= high:
        raise StudyError(ErrorCode.DOMAIN, path, "value outside the declared range")
    return low, high


def _intersect(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction], path: str) -> tuple[Fraction, Fraction]:
    low, high = max(left[0], right[0]), min(left[1], right[1])
    if high < low:
        raise StudyError(ErrorCode.DOMAIN, path, "declared ranges do not intersect")
    return low, high


def _options(case) -> dict[str, Fraction]:
    return {name: as_fraction(value) for name, value in case.options}


def _index_cases(plan) -> dict[tuple[str, str], Any]:
    index: dict[tuple[str, str], Any] = {}
    for case in plan.cases:
        key = (case.candidate_id, case.scenario_id)
        if key in index:
            raise StudyError(ErrorCode.DUPLICATE, "$.plan", "duplicate case")
        index[key] = case
    return index


def _resistance(mass: Fraction, cda: Fraction, crr: Fraction, rho: Fraction, speed: Fraction) -> Fraction:
    rolling = saving_mass(crr, speed, mass)
    aero = saving_drag(speed, rho, cda)
    if rolling != crr * mass * G * speed:
        raise StudyError(ErrorCode.DOMAIN, "$calculation", "mass term drifted from standard gravity")
    if aero != Fraction(1, 2) * rho * cda * (speed ** 3):
        raise StudyError(ErrorCode.DOMAIN, "$calculation", "drag term drifted from the recorded formula")
    return rolling + aero


def _critical_pair(speed: Fraction, crr: Fraction, rho: Fraction, delta_mass: Fraction, delta_cda: Fraction):
    mass_eq, cda_eq = equivalent_reductions(speed, crr, rho, delta_mass, delta_cda)
    if saving_mass(crr, speed, mass_eq) != saving_drag(speed, rho, delta_cda):
        raise StudyError(ErrorCode.DOMAIN, "$calculation", "equivalent mass does not match opponent drag power")
    if saving_drag(speed, rho, cda_eq) != saving_mass(crr, speed, delta_mass):
        raise StudyError(ErrorCode.DOMAIN, "$calculation", "equivalent CdA does not match opponent mass power")
    return mass_eq, cda_eq


def _prepare(definition, plan, bound) -> dict[str, Any]:
    if definition.model != "legacy":
        raise StudyError(ErrorCode.INPUT, "$.model", "legacy coast formula is required")
    if len(definition.scenarios) != 4 or len(plan.cases) != 12 or bound["case_count"] != 12:
        raise StudyError(ErrorCode.INPUT, "$.plan", "expected four scenarios and twelve controlled cases")
    if bound["study_identity"] != definition.study_identity:
        raise StudyError(ErrorCode.INPUT, "$.study_identity", "plan is not bound to this pilot")
    density = _one(definition.baseline, "air-density-kg-m3", "$.baseline.air-density-kg-m3")
    mass = _one(definition.baseline, "mass-kg", "$.baseline.mass-kg")
    cda = _one(definition.baseline, "drag-area-m2", "$.baseline.drag-area-m2")
    for item, unit, path in (
        (density, "kg/m^3", "$.baseline.air-density-kg-m3"),
        (mass, "kg", "$.baseline.mass-kg"),
        (cda, "m^2", "$.baseline.drag-area-m2"),
    ):
        if item.unit != unit:
            raise StudyError(ErrorCode.INPUT, path + ".unit", "frozen SI unit required")
    for name in _COAST:
        item = _one(definition.baseline, name, "$.baseline." + name)
        if as_fraction(item.value) != 0:
            raise StudyError(ErrorCode.DOMAIN, "$.baseline." + name, "initial coast resistance requires zero")
    rho = as_fraction(density.value)
    rho_lo, rho_hi = _span(density, "$.baseline.air-density-kg-m3")
    if rho != bound["rho"]:
        raise StudyError(ErrorCode.INPUT, "$.baseline.air-density-kg-m3", "bound density does not match the pilot")
    if rho_hi < rho_lo or not rho_lo <= rho <= rho_hi:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.air-density-kg-m3", "nominal density is outside the declared range")
    if rho_lo <= 0:
        raise StudyError(ErrorCode.DOMAIN, "$.baseline.air-density-kg-m3.range", "density endpoints must be positive")
    baseline_mass = as_fraction(mass.value)
    baseline_cda = as_fraction(cda.value)
    mass_span = _span(mass, "$.baseline.mass-kg")
    cda_span = _span(cda, "$.baseline.drag-area-m2")
    lighter = _one(
        next(item for item in definition.candidates if item.id == "lighter").overrides,
        "mass-kg", "$.candidates.lighter.overrides.mass-kg",
    )
    drag = _one(
        next(item for item in definition.candidates if item.id == "lower_drag").overrides,
        "drag-area-m2", "$.candidates.lower_drag.overrides.drag-area-m2",
    )
    if lighter.unit != "kg" or drag.unit != "m^2":
        raise StudyError(ErrorCode.INPUT, "$.candidates", "frozen SI unit required")
    lighter_mass = as_fraction(lighter.value)
    lower_cda = as_fraction(drag.value)
    if baseline_mass - lighter_mass != bound["delta_mass"] or baseline_cda - lower_cda != bound["delta_cda"]:
        raise StudyError(ErrorCode.INPUT, "$.candidates", "recorded reductions do not match the bound pilot")
    mass_limits = _intersect(mass_span, _span(lighter, "$.candidates.lighter.overrides.mass-kg"), "$.candidates.lighter")
    cda_limits = _intersect(cda_span, _span(drag, "$.candidates.lower_drag.overrides.drag-area-m2"), "$.candidates.lower_drag")
    index = _index_cases(plan)
    rows = []
    for scenario in sorted(definition.scenarios, key=lambda item: item.id):
        selected = []
        case_ids = {}
        for candidate_id in ("baseline", "lighter", "lower_drag"):
            case = index.get((candidate_id, scenario.id))
            if case is None:
                raise StudyError(ErrorCode.MISSING, "$.plan", "baseline, lighter, and lower_drag are required")
            selected.append(case)
            case_ids[candidate_id] = case.case_id
        parsed = [_options(case) for case in selected]
        speed = parsed[0]["initial-speed"]
        crr = parsed[0]["rolling-coefficient"]
        row_rho = parsed[0]["air-density-kg-m3"]
        for options in parsed:
            if options["initial-speed"] != speed or options["rolling-coefficient"] != crr or options["air-density-kg-m3"] != row_rho:
                raise StudyError(ErrorCode.INPUT, "$.scenarios." + scenario.id, "the two vehicles must share speed, Crr, and density")
            for name in _COAST:
                if options[name] != 0:
                    raise StudyError(ErrorCode.DOMAIN, "$.scenarios." + scenario.id + "." + name, "initial coast resistance requires zero")
        if row_rho != rho:
            raise StudyError(ErrorCode.INPUT, "$.scenarios." + scenario.id, "plan density does not match the bound pilot")
        base, light, lower = parsed
        changed_mass = {key for key in base if base[key] != light[key]}
        changed_cda = {key for key in base if base[key] != lower[key]}
        if changed_mass != {"mass-kg"} or changed_cda != {"drag-area-m2"}:
            raise StudyError(ErrorCode.INPUT, "$.scenarios." + scenario.id, "each candidate may change only its own variable")
        if light["mass-kg"] != lighter_mass or lower["drag-area-m2"] != lower_cda:
            raise StudyError(ErrorCode.INPUT, "$.scenarios." + scenario.id, "case override does not match the definition")
        if base["mass-kg"] != baseline_mass or base["drag-area-m2"] != baseline_cda:
            raise StudyError(ErrorCode.INPUT, "$.scenarios." + scenario.id, "case baseline does not match the definition")
        rows.append({
            "scenario_id": scenario.id,
            "speed": speed,
            "crr": crr,
            "plan_density": row_rho,
            "plan_case_ids": case_ids,
        })
    return {
        "rho": rho,
        "rho_lo": rho_lo,
        "rho_hi": rho_hi,
        "baseline_mass": baseline_mass,
        "baseline_cda": baseline_cda,
        "lighter_mass": lighter_mass,
        "lower_cda": lower_cda,
        "delta_mass": bound["delta_mass"],
        "delta_cda": bound["delta_cda"],
        "mass_limits": mass_limits,
        "cda_limits": cda_limits,
        "rows": rows,
    }


def _absolute(
    kind: str, prepared: dict[str, Any], speed: Fraction, crr: Fraction, rho: Fraction,
) -> tuple[Fraction, Fraction]:
    mass_eq, cda_eq = _critical_pair(speed, crr, rho, prepared["delta_mass"], prepared["delta_cda"])
    if kind == "mass-kg":
        critical = prepared["baseline_mass"] - mass_eq
        ours = (critical, prepared["baseline_cda"])
        other = (prepared["baseline_mass"], prepared["lower_cda"])
    else:
        critical = prepared["baseline_cda"] - cda_eq
        ours = (prepared["baseline_mass"], critical)
        other = (prepared["lighter_mass"], prepared["baseline_cda"])
    ours_power = _resistance(*ours, crr, rho, speed)
    opponent_power = _resistance(*other, crr, rho, speed)
    if ours_power - opponent_power != 0:
        raise StudyError(ErrorCode.DOMAIN, "$calculation", "critical target does not tie opponent resistance power")
    return critical, opponent_power


def _ends(kind: str, target: Fraction, prepared: dict[str, Any]) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    if kind == "mass-kg":
        return target, prepared["baseline_cda"], prepared["baseline_mass"], prepared["lower_cda"]
    return prepared["baseline_mass"], target, prepared["lighter_mass"], prepared["baseline_cda"]


def _margin(
    kind: str,
    target: Fraction,
    prepared: dict[str, Any],
    row: dict[str, Any],
    rho: Fraction,
    *,
    opponent: Fraction,
) -> tuple[Fraction, Fraction, Fraction]:
    """Return margin and both powers. ``opponent`` is the unchanged vehicle from this row."""
    ours_mass, ours_cda, _, _ = _ends(kind, target, prepared)
    speed, crr = row["speed"], row["crr"]
    ours = _resistance(ours_mass, ours_cda, crr, rho, speed)
    margin = opponent - ours
    if kind == "mass-kg":
        expected = saving_mass(crr, speed, prepared["baseline_mass"] - target) - saving_drag(
            speed, rho, prepared["baseline_cda"] - prepared["lower_cda"],
        )
    else:
        expected = saving_drag(speed, rho, prepared["baseline_cda"] - target) - saving_mass(
            crr, speed, prepared["baseline_mass"] - prepared["lighter_mass"],
        )
    if margin != expected:
        raise StudyError(ErrorCode.DOMAIN, "$calculation", "full resistance does not match the saving difference")
    return margin, ours, opponent


def _cover(kind: str, prepared: dict[str, Any], densities: tuple[Fraction, ...], aperture: str) -> dict[str, Any]:
    candidate_id, opponent_id, _name, unit = _DESIGN[kind]
    if kind == "mass-kg":
        low, high = prepared["mass_limits"]
        baseline = prepared["baseline_mass"]
        previous = prepared["lighter_mass"]
        fixed_name, fixed_value = "fixed_cda_m2", prepared["baseline_cda"]
        opponent_value_name, opponent_value = "opponent_cda_m2", prepared["lower_cda"]
    else:
        low, high = prepared["cda_limits"]
        baseline = prepared["baseline_cda"]
        previous = prepared["lower_cda"]
        fixed_name, fixed_value = "fixed_mass_kg", prepared["baseline_mass"]
        opponent_value_name, opponent_value = "opponent_mass_kg", prepared["lighter_mass"]
    unique: list[Fraction] = []
    for density in densities:
        if density not in unique:
            unique.append(density)
    evaluated = []
    for density in unique:
        for row in prepared["rows"]:
            critical, opponent_power = _absolute(kind, prepared, row["speed"], row["crr"], density)
            evaluated.append({
                "scenario_id": row["scenario_id"],
                "density_kg_m3": density,
                "speed_m_s": row["speed"],
                "crr": row["crr"],
                "plan_density_kg_m3": row["plan_density"],
                "plan_case_ids": dict(row["plan_case_ids"]),
                "critical_absolute_target": critical,
                "opponent_power_W": opponent_power,
            })
    if aperture == "declared_density_stress" and prepared["rho_lo"] != prepared["rho_hi"]:
        critical_at = {
            (item["scenario_id"], item["density_kg_m3"]): item["critical_absolute_target"]
            for item in evaluated
        }
        for row in prepared["rows"]:
            at_low = critical_at[(row["scenario_id"], prepared["rho_lo"])]
            at_high = critical_at[(row["scenario_id"], prepared["rho_hi"])]
            monotone = at_high <= at_low if kind == "mass-kg" else at_low <= at_high
            if not monotone:
                raise StudyError(
                    ErrorCode.DOMAIN,
                    "$.baseline.air-density-kg-m3.range",
                    "declared density endpoints are not a sufficient teaching check",
                )
    controlling = min(evaluated, key=lambda item: (item["critical_absolute_target"], item["scenario_id"], item["density_kg_m3"]))
    critical = controlling["critical_absolute_target"]
    placed = place_teaching_grid(
        critical, parameter=kind, low=low, high=high, baseline=baseline, previous=previous,
    )
    target = placed["representable_target"]
    rows = []
    for item in evaluated:
        row = {
            "scenario_id": item["scenario_id"],
            "speed_m_s": item["speed_m_s"],
            "crr": item["crr"],
            "density_kg_m3": item["density_kg_m3"],
            "plan_density_kg_m3": item["plan_density_kg_m3"],
            "plan_case_ids": item["plan_case_ids"],
            "critical_absolute_target": item["critical_absolute_target"],
            "controls_intersection": item is controlling,
        }
        source = next(entry for entry in prepared["rows"] if entry["scenario_id"] == item["scenario_id"])
        if target is not None:
            margin, candidate_power, opponent_power = _margin(
                kind, target, prepared, source, item["density_kg_m3"], opponent=item["opponent_power_W"],
            )
            if (target < item["critical_absolute_target"]) != (margin > 0):
                raise StudyError(ErrorCode.DOMAIN, "$calculation", "power margin disagrees with the open critical")
            row["candidate_power_W"] = candidate_power
            row["opponent_power_W"] = opponent_power
            row["power_margin_W"] = margin
        else:
            row["candidate_power_W"] = None
            row["opponent_power_W"] = None
            row["power_margin_W"] = None
        rows.append(row)
    rows.sort(key=lambda item: (item["scenario_id"], item["density_kg_m3"]))
    less = placed["one_grid_less"]
    worst = None
    if target is not None:
        if any(item["power_margin_W"] <= 0 for item in rows):
            raise StudyError(ErrorCode.DOMAIN, "$calculation", "grid target does not strictly cover every row")
        worst_row = min(rows, key=lambda item: (item["power_margin_W"], item["scenario_id"], item["density_kg_m3"]))
        worst = {
            "scenario_id": worst_row["scenario_id"],
            "density_kg_m3": worst_row["density_kg_m3"],
            "margin_W": worst_row["power_margin_W"],
            "candidate_power_W": worst_row["candidate_power_W"],
            "opponent_power_W": worst_row["opponent_power_W"],
        }
        if less is not None:
            less_margins = []
            for item in evaluated:
                source = next(entry for entry in prepared["rows"] if entry["scenario_id"] == item["scenario_id"])
                margin, _candidate_power, _opponent_power = _margin(
                    kind, less["target"], prepared, source, item["density_kg_m3"],
                    opponent=item["opponent_power_W"],
                )
                less_margins.append((margin, item["scenario_id"], item["density_kg_m3"]))
            worst_less = min(less_margins)
            less = {
                **less,
                "worst_margin_W": worst_less[0],
                "scenario_id": worst_less[1],
                "density_kg_m3": worst_less[2],
                "performance_not_met": any(item[0] <= 0 for item in less_margins),
                "equality_fails": any(item[0] == 0 for item in less_margins) or less["equality_fails"],
            }
            if less["syntactic_exclusion"] is not None:
                less["exclusion"] = "syntactic"
            elif less["performance_not_met"]:
                less["exclusion"] = "performance"
    if aperture == "nominal_density":
        endpoint = "nominal"
    elif prepared["rho_lo"] == prepared["rho_hi"]:
        endpoint = "both"
    elif controlling["density_kg_m3"] == prepared["rho_hi"]:
        endpoint = "high"
    elif controlling["density_kg_m3"] == prepared["rho_lo"]:
        endpoint = "low"
    else:
        endpoint = "endpoint"
    return {
        "parameter": kind,
        "candidate_id": candidate_id,
        "opponent_candidate_id": opponent_id,
        "opponent_unchanged": True,
        "unit": unit,
        "baseline": baseline,
        "previous_override": previous,
        "declared_range": [low, high],
        fixed_name: fixed_value,
        opponent_value_name: opponent_value,
        "status": placed["status"],
        "step": placed["step"],
        "alignment": placed["alignment"],
        "inequality": placed["inequality"],
        "critical_is_closed": False,
        "critical_absolute_target": critical,
        "controlling_scenario_id": controlling["scenario_id"],
        "controlling_density_kg_m3": controlling["density_kg_m3"],
        "controlling_endpoint": endpoint,
        "representable_target": target,
        "target_token": placed["target_token"],
        "reduction_from_baseline": None if target is None else baseline - target,
        "filled_default": None,
        "worst_power_margin_W": None if worst is None else worst["margin_W"],
        "worst_margin": worst,
        "one_grid_less": less,
        "rows": rows,
    }


def _aperture(name: str, role: str, prepared: dict[str, Any], densities: tuple[Fraction, ...]) -> dict[str, Any]:
    return {
        "name": name,
        "density_role": role,
        "densities_kg_m3": list(densities),
        "not_a_measured_uncertainty": True,
        "not_an_additional_execution": True,
        "designs": {
            "mass_against_unchanged_lower_drag": _cover("mass-kg", prepared, densities, name),
            "cda_against_unchanged_lighter": _cover("drag-area-m2", prepared, densities, name),
        },
    }


def all_case_targets(path: Path | str) -> dict[str, Any]:
    """Return both absolute targets for every frozen row, at both density apertures.

    Input is only the operator's local pilot path. The result contains
    ``Fraction`` values. ``target_token`` is the exact decimal to type into the
    existing proposal command. Nothing is written and no run is started.
    """
    pilot = _as_path(path)
    _data, digest, definition = load_pilot(pilot)
    plan = make_plan(definition)
    bound = bind_study(definition, plan)
    if digest != EXPECTED_SHA256 or definition.study_identity != EXPECTED_IDENTITY:
        raise StudyError(ErrorCode.INPUT, "$input", "input is not the frozen pilot")
    prepared = _prepare(definition, plan, bound)
    nominal = _aperture(
        "nominal_density",
        "baseline.air-density-kg-m3.value; this aperture uses that fixed recorded density",
        prepared,
        (prepared["rho"],),
    )
    stress = _aperture(
        "declared_density_stress",
        "baseline.air-density-kg-m3.range endpoints, checked by monotonicity; "
        "a teaching stress test, not a measured uncertainty, not a probability, and not an additional execution",
        prepared,
        (prepared["rho_lo"], prepared["rho_hi"]),
    )
    apertures = {"nominal_density": nominal, "declared_density_stress": stress}
    tokens = {
        name: {design["parameter"]: design["target_token"] for design in aperture["designs"].values()}
        for name, aperture in apertures.items()
    }
    return {
        "schema": SCHEMA,
        "original_identity": {
            "source_sha256": digest,
            "meaning": "SHA-256 of the single bounded byte read; line endings are part of the identity",
        },
        "canonical_identity": {
            "study_identity": definition.study_identity,
            "study_id": definition.study_id,
            "meaning": "content identity of the canonical definition, distinct from the file-byte SHA-256",
        },
        "source": "assumed",
        "scientific_validation": "unvalidated",
        "results": "unknown",
        "pilot_write_approved": False,
        "further_runs_authorized": False,
        "invocations_started": 0,
        "proposal_use": _PROPOSAL_USE,
        "proposal_tokens": tokens,
        "teaching_grid": {
            "mass-kg": MASS_STEP,
            "drag-area-m2": CDA_STEP,
            "alignment": "multiple of the step from 0",
        },
        "units": {
            "mass": "kg",
            "cda": "m^2",
            "speed": "m/s",
            "rolling_coefficient": "1",
            "air_density": "kg/m^3",
            "gravity": "m/s^2",
            "power": "W",
        },
        "constants": {
            "gravity_mps2": G,
            "gravity_source": G_SOURCE,
            "gravity_provenance": "assumed",
        },
        "assumptions": [
            "initial instant only: legacy model, flat road, calm wind, positive speed, zero throttle and brake",
            "one variable changes and the opponent candidate stays at its frozen override",
            "both vehicles share each row's speed, rolling resistance, and the density of that aperture",
            "nominal density is the recorded baseline value",
            "declared density endpoints are a teaching stress test, not a measurement and not an extra execution",
            "a grid point is admissible only when every checked row is a strict power reduction",
            "no trajectory, fuel, battery, manufacturing, budget, or scientific-validation claim",
        ],
        "formulae": {
            "resistance_power_W": "saving_mass(crr, speed, mass) + saving_drag(speed, rho, cda)",
            "expanded_power_W": "(crr * mass * g + rho * cda * v^2 / 2) * v",
            "intersection": "minimum open absolute critical across every scenario and every density in the aperture",
            "margin_W": "opponent resistance power minus candidate resistance power; positive means the candidate is strictly lower",
            "grid": "greatest 1 kg or 0.001 m^2 multiple from 0 that is strictly below the intersection, inside the declared range, below the baseline, and different from the current override",
        },
        "numeric_basis": "Fraction of the recorded SI decimal; display rounding and binary64 subtraction are not used to choose the target",
        "apertures": apertures,
    }
