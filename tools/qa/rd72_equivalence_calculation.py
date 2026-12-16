"""Exact single-variable initial road-load equivalence; no integration or records."""

from fractions import Fraction

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_interval_math import (
    G, G_SOURCE, as_fraction, bind_study, json_float, saving_drag, saving_mass,
)


def equivalent_reductions(speed, crr, rho, delta_mass, delta_cda):
    """Return total reductions as Fractions, using the #148 power definitions."""
    values = tuple(as_fraction(value) for value in (speed, crr, rho, delta_mass, delta_cda))
    for name, value in zip(("initial-speed", "rolling-coefficient", "air-density-kg-m3",
                            "delta_mass_kg", "delta_cda_m2"), values, strict=True):
        if value <= 0:
            raise StudyError(ErrorCode.DOMAIN, "$calculation." + name, "positive value required")
    speed, crr, rho, delta_mass, delta_cda = values
    return (saving_drag(speed, rho, delta_cda) / saving_mass(crr, speed, Fraction(1)),
            saving_mass(crr, speed, delta_mass) / saving_drag(speed, rho, Fraction(1)))


def target_relation(value: Fraction, bounds: tuple[Fraction, Fraction]) -> str:
    """Closed declared range; compare exact values before JSON/display rounding."""
    lo, hi = bounds
    if value < lo:
        return "below_declared_range"
    if value > hi:
        return "above_declared_range"
    if value == lo or value == hi:
        return "on_declared_boundary"
    return "inside_declared_range"


def _design_point(total, original, base, bounds, unit_suffix):
    extra, target = total - original, base - total
    quantities = {
        "total_reduction_" + unit_suffix: total,
        "signed_extra_reduction_" + unit_suffix: extra,
        "target_" + unit_suffix: target,
    }
    return {
        **{key: json_float(value) for key, value in quantities.items()},
        "exact_rationals": {key: str(value) for key, value in quantities.items()},
        "extra_direction": "additional_reduction" if extra > 0 else "less_reduction" if extra < 0 else "tie",
        "declared_target_range": [json_float(value) for value in bounds],
        "target_range_relation": target_relation(target, bounds),
        "target_in_declared_range": bounds[0] <= target <= bounds[1],
        "point_status": "analytical_not_solved",
    }


def calculate(definition, plan) -> dict:
    """Bind verified pilot controls, then invert each actual scenario independently."""
    bound = bind_study(definition, plan)
    if definition.model != "legacy":
        raise StudyError(ErrorCode.INPUT, "$.model", "equivalence requires legacy density control")
    baseline = {item.name: item for item in definition.baseline}
    cases = {(case.candidate_id, case.scenario_id): case for case in plan.cases}
    if len(definition.scenarios) != 4 or len(cases) != 12:
        raise StudyError(ErrorCode.INPUT, "$.plan", "expected four scenarios and twelve controlled cases")
    rows = []
    for scenario in sorted(definition.scenarios, key=lambda item: item.id):
        selected = {name: cases.get((name, scenario.id)) for name in ("baseline", "lighter", "lower_drag")}
        if any(case is None for case in selected.values()):
            raise StudyError(ErrorCode.MISSING, "$.plan", "baseline/lighter/lower_drag case missing")
        options = {name: dict(case.options) for name, case in selected.items()}
        base = options["baseline"]
        for candidate, field in (("lighter", "mass-kg"), ("lower_drag", "drag-area-m2")):
            changed = {key for key in base if base[key] != options[candidate][key]}
            if changed != {field}:
                raise StudyError(ErrorCode.INPUT, "$.plan." + candidate, "single-variable control required: " + field)
        for field in ("road-grade", "wind", "throttle", "brake"):
            if base[field] != 0:
                raise StudyError(ErrorCode.DOMAIN, "$calculation." + field, "initial coast equivalence requires zero")
        speed, crr, rho = (as_fraction(base[key]) for key in
                           ("initial-speed", "rolling-coefficient", "air-density-kg-m3"))
        mass, cda = (as_fraction(base[key]) for key in ("mass-kg", "drag-area-m2"))
        dm = mass - as_fraction(options["lighter"]["mass-kg"])
        da = cda - as_fraction(options["lower_drag"]["drag-area-m2"])
        mass_eq, cda_eq = equivalent_reductions(speed, crr, rho, dm, da)
        mass_bounds = tuple(as_fraction(value) for value in baseline["mass-kg"].range)
        cda_bounds = tuple(as_fraction(value) for value in baseline["drag-area-m2"].range)
        mass_point = _design_point(mass_eq, dm, mass, mass_bounds, "mass_kg")
        cda_point = _design_point(cda_eq, da, cda, cda_bounds, "cda_m2")
        mass_point["fixed_cda_m2"] = json_float(cda)
        cda_point["fixed_mass_kg"] = json_float(mass)
        mass_point["range_source"] = "baseline.mass-kg.range"
        cda_point["range_source"] = "baseline.drag-area-m2.range"
        rows.append({
            "scenario_id": scenario.id,
            "case_ids": {name: case.case_id for name, case in selected.items()},
            "model_version": selected["baseline"].contract.model_version,
            "csv_schema": selected["baseline"].contract.csv_schema,
            "initial_speed_mps": json_float(speed), "rolling_coefficient_1": json_float(crr),
            "air_density_kg_m3": json_float(rho),
            "original_mass_reduction_kg": json_float(dm), "original_cda_reduction_m2": json_float(da),
            "original_mass_saving_W": json_float(saving_mass(crr, speed, dm)),
            "original_cda_saving_W": json_float(saving_drag(speed, rho, da)),
            "mass_to_match_original_cda": mass_point,
            "cda_to_match_original_mass": cda_point,
            "exact_power_residuals_W": {
                "mass_to_cda": str(saving_mass(crr, speed, mass_eq) - saving_drag(speed, rho, da)),
                "cda_to_mass": str(saving_drag(speed, rho, cda_eq) - saving_mass(crr, speed, dm)),
            },
        })
    return {
        "study_identity": bound["study_identity"], "study_id": bound["study_id"],
        "model": definition.model, "powertrain": definition.powertrain,
        "scenario_count": len(rows), "planned_case_count": bound["case_count"], "scenarios": rows,
        "constants": {"gravity_mps2": json_float(G), "gravity_source": G_SOURCE,
                      "gravity_provenance": "assumed", "air_density_kg_m3": json_float(bound["rho"]),
                      "air_density_source": "baseline.air-density-kg-m3.value",
                      "air_density_provenance": str(baseline["air-density-kg-m3"].source)},
        "numeric_basis": "Fraction(str(validated binary64)); same input convention as #148",
        "formulae": {"mass_saving_W": "delta_mass_kg * g * Crr * v",
                     "cda_saving_W": "rho * delta_cda_m2 * v^3 / 2",
                     "total_mass_reduction_kg": "rho * delta_cda_m2 * v^2 / (2 * g * Crr)",
                     "total_cda_reduction_m2": "2 * g * Crr * delta_mass_kg / (rho * v^2)",
                     "signed_extra": "equivalent total reduction - current proposal reduction"},
        "units": {"mass": "kg", "cda": "m^2", "speed": "m/s", "rolling_coefficient": "1",
                  "air_density": "kg/m^3", "gravity": "m/s^2", "power": "W"},
    }
