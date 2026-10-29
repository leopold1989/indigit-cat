"""Reproduce the bounded SPEC002 preliminary experiment with the standard library.

This is an isolated research receipt, not a new application solver or calibration.
"""

import argparse
import csv
from dataclasses import dataclass
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import platform


@dataclass(frozen=True)
class Work:
    positive_J: float
    negative_J: float
    distance_m: float
    rolling_J: float
    aero_J: float
    delta_ke_J: float


def interval_work(
    v0: float, v1: float, dt: float, mass: float, rolling: float, drag_factor: float
) -> Work:
    """Exact wheel work for linearly prescribed speed, splitting at zero force."""
    values = (v0, v1, dt, mass, rolling, drag_factor)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Interval inputs must be finite")
    if min(v0, v1, rolling, drag_factor) < 0.0 or dt <= 0.0 or mass <= 0.0:
        raise ValueError("Need nonnegative speeds/losses and positive duration/mass")
    acceleration = (v1 - v0) / dt
    constant_force = mass * acceleration + rolling
    boundaries = [0.0, dt]
    if drag_factor > 0.0 and constant_force < 0.0 and acceleration != 0.0:
        root_speed = math.sqrt(-constant_force / drag_factor)
        root_time = (root_speed - v0) / acceleration
        if 0.0 < root_time < dt:
            boundaries.insert(1, root_time)
    positive, negative = [], []
    for start, end in zip(boundaries, boundaries[1:]):
        left, right = v0 + acceleration * start, v0 + acceleration * end
        distance = (end - start) * (left + right) / 2.0
        cubic_integral = (end - start) * (
            left**3 + left**2 * right + left * right**2 + right**3
        ) / 4.0
        work = constant_force * distance + drag_factor * cubic_integral
        (positive if work >= 0.0 else negative).append(work)
    distance = dt * (v0 + v1) / 2.0
    aero = drag_factor * dt * (v0**3 + v0**2 * v1 + v0 * v1**2 + v1**3) / 4.0
    return Work(
        math.fsum(positive), math.fsum(negative), distance, rolling * distance,
        aero, 0.5 * mass * (v1**2 - v0**2),
    )


def axle_loads(
    mass: float, gravity: float, front_fraction: float, acceleration: float,
    drag: float, cg_height: float, wheelbase: float,
) -> tuple[float, float]:
    """Quasi-static loads; drag at CG, tire forces at ground, no aerodynamic lift."""
    weight = mass * gravity
    transfer = (mass * acceleration + drag) * cg_height / wheelbase
    return weight * front_fraction - transfer, weight * (1.0 - front_fraction) + transfer


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_cycle(path: Path, expected_hash: str) -> list[tuple[float, float]]:
    if sha256(path) != expected_hash:
        raise ValueError(f"Source checksum mismatch: {path}")
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) < 4 or lines[1].strip() != "Test Time, secs Target Speed, mph":
        raise ValueError(f"Unexpected source header or units: {path}")
    points = []
    for row_number, line in enumerate(lines[2:], start=3):
        fields = line.split()
        if len(fields) != 2:
            raise ValueError(f"Expected time/speed pair at {path}:{row_number}")
        time, speed_mph = map(float, fields)
        if not math.isfinite(time) or not math.isfinite(speed_mph) or min(time, speed_mph) < 0:
            raise ValueError(f"Invalid time/speed at {path}:{row_number}")
        if points and time <= points[-1][0]:
            raise ValueError(f"Time must increase at {path}:{row_number}")
        points.append((time, speed_mph * 0.44704))
    return points


def cycle_summary(
    points: list[tuple[float, float]], mass: float, rolling: float, drag_factor: float
) -> dict[str, float | int]:
    intervals = [
        interval_work(v0, v1, t1 - t0, mass, rolling, drag_factor)
        for (t0, v0), (t1, v1) in zip(points, points[1:])
    ]
    totals = {field: math.fsum(getattr(item, field) for item in intervals) for field in Work.__dataclass_fields__}
    delta_ke = 0.5 * mass * (points[-1][1] ** 2 - points[0][1] ** 2)
    residual = totals["positive_J"] + totals["negative_J"] - totals["rolling_J"] - totals["aero_J"] - delta_ke
    scale = max(totals["positive_J"], abs(totals["negative_J"]), 1.0)
    return {
        "samples": len(points),
        "duration_s": points[-1][0] - points[0][0],
        "maximum_speed_mps": max(speed for _, speed in points),
        **totals,
        "endpoint_delta_ke_J": delta_ke,
        "energy_residual_J": residual,
        "energy_residual_normalized": abs(residual) / scale,
    }


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    input_path = Path(__file__).with_name("inputs.json")
    document = json.loads(input_path.read_text(encoding="utf-8"))
    p: dict[str, float] = {}
    for name, item in document["parameters"].items():
        value = item["value"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Expected positive finite design value: {name}")
        if item["source"] != "assumed":
            raise ValueError(f"This experiment only accepts assumed design parameters: {name}")
        p[name] = float(value)
    mass, g = p["mass_kg"], p["gravity_mps2"]
    fraction = p["front_static_fraction"]
    if not 0.0 < fraction < 1.0:
        raise ValueError("Front fraction must be strictly between zero and one")
    tolerance = document["check_policy"]["normalized_tolerance"]
    mass_error = abs(mass - p["sprung_mass_kg"] - 4.0 * p["unsprung_mass_per_wheel_kg"])
    if mass_error / max(mass, 1.0) > tolerance:
        raise ValueError("Sprung and unsprung masses do not sum to total mass")
    rolling = mass * g * p["rolling_coefficient"]
    drag_factor = 0.5 * p["air_density_kgpm3"] * p["cda_m2"]
    nominal_front, nominal_rear = axle_loads(mass, g, fraction, 0.0, 0.0, p["cg_height_m"], p["wheelbase_m"])
    springs = []
    for axle, axle_fraction in [("front", fraction), ("rear", 1.0 - fraction)]:
        corner_mass = mass * axle_fraction / 2.0 - p["unsprung_mass_per_wheel_kg"]
        if corner_mass <= 0.0:
            raise ValueError(f"Nonpositive sprung corner mass: {axle}")
        stiffness = corner_mass * (2.0 * math.pi * p["ride_frequency_hz"]) ** 2
        springs.append({
            "axle": axle, "sprung_corner_mass_kg": corner_mass,
            "spring_rate_Npm": stiffness,
            "damping_Nspm": 2.0 * p["damping_ratio"] * math.sqrt(stiffness * corner_mass),
            "static_sag_m": corner_mass * g / stiffness,
        })
    rows = []
    sweep = document["sweep"]
    for cda, crr, speed, acceleration in product(
        sweep["cda_m2"], sweep["rolling_coefficient"], sweep["speed_mps"], sweep["acceleration_mps2"]
    ):
        if not all(math.isfinite(value) and value >= 0.0 for value in (cda, crr, speed, acceleration)):
            raise ValueError("Sweep requires finite nonnegative values")
        drag = 0.5 * p["air_density_kgpm3"] * cda * speed**2
        resistance = mass * g * crr + drag
        demand = mass * acceleration + resistance
        front, rear = axle_loads(mass, g, fraction, acceleration, drag, p["cg_height_m"], p["wheelbase_m"])
        rows.append({
            "cda_m2": cda, "crr": crr, "speed_mps": speed,
            "acceleration_mps2": acceleration, "drag_N": drag,
            "rolling_N": mass * g * crr, "tractive_demand_N": demand,
            "wheel_power_W": demand * speed, "total_wheel_torque_Nm": demand * p["effective_radius_m"],
            "no_slip_wheel_speed_radps": speed / p["effective_radius_m"],
            "front_load_N": front, "rear_load_N": rear,
            "rwd_mu_limit_N": p["tire_mu"] * rear,
            "rwd_traction_feasible_only": front > 0.0 and rear > 0.0 and demand <= p["tire_mu"] * rear,
        })
    if not rows:
        raise ValueError("Empty design sweep")
    cycles = []
    for source in document["cycles"]:
        source_path = args.sources / source["filename"]
        summary = cycle_summary(read_cycle(source_path, source["sha256"]), mass, rolling, drag_factor)
        cycles.append({"name": source["name"], "source_sha256": source["sha256"], "source_bytes": source_path.stat().st_size, **summary})
    force_error = max(abs(row["front_load_N"] + row["rear_load_N"] - mass * g) for row in rows)
    checks = {
        "mass_closure_normalized": mass_error / max(mass, 1.0),
        "axle_load_sum_error_normalized": force_error / max(mass * g, 1.0),
        "maximum_cycle_energy_error_normalized": max(cycle["energy_residual_normalized"] for cycle in cycles),
    }
    if any(error > tolerance for error in checks.values()):
        raise ValueError(f"Arithmetic or energy check failed: {checks}")
    if any(cycle["rolling_J"] < 0.0 or cycle["aero_J"] < 0.0 for cycle in cycles):
        raise ValueError("Negative dissipation")
    # Refuse overwriting an earlier receipt; reruns use a new output directory.
    args.output.mkdir(parents=True, exist_ok=False)
    grid_path = args.output / "demand-grid.csv"
    with grid_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    results = {
        "experiment_id": document["experiment_id"],
        "inputs_sha256": sha256(input_path), "calculator_sha256": sha256(Path(__file__)),
        "python_version": platform.python_version(),
        "execution": "completed_locally", "source": "assumed",
        "generation_method": "analytic_design_sweep_and_exact_piecewise_linear_cycle_work",
        "validation": {
            "format": "passed", "physics_consistency": "passed_for_stated_simplified_budget_only",
            "reference_agreement": "not_validated", "scientific_status": "not_validated",
            "independent_cross_family_review": "not_performed",
        },
        "limitations": [
            "Assumed generic prototype; not calibrated to any vehicle",
            "Demand is not achieved performance; no torque envelope, controller or slip simulation",
            "Cycle work excludes rotating inertia, wind, grade, auxiliaries and drivetrain losses",
            "Negative wheel work is not recoverable battery energy; no fuel or range result",
            "Springs are single-corner sizing, not coupled suspension modes",
            "Sensitivity bounds are design choices, not probabilities or verified uncertainty",
        ],
        "static_loads_N": {"front": nominal_front, "rear": nominal_rear},
        "rolling_resistance_N": rolling,
        "rolling_aero_crossover_speed_mps": math.sqrt(rolling / drag_factor),
        "spring_sizing": springs,
        "sensitivity_ratios": {
            "drag_for_speed_times_1_1": 1.1**2, "aero_power_for_speed_times_1_1": 1.1**3,
            "drag_for_cda_times_1_1": 1.1,
            "wheel_speed_and_fixed_torque_force_for_radius_times_1_1": 1.0 / 1.1,
        },
        "grid": {"rows": len(rows), "sha256": sha256(grid_path),
                 "rwd_traction_infeasible_rows": sum(not row["rwd_traction_feasible_only"] for row in rows)},
        "cycles": cycles, "checks": checks,
        "gpu": {"execution": "not_run", "reason": "SSH MCP denied Python preflight; no alternate execution attempted"},
    }
    write_json(args.output / "results.json", results)
    print(json.dumps({"output": str(args.output), "grid_rows": len(rows), "cycles": cycles, "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
