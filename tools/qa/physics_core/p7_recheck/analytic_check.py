#!/usr/bin/env python3
"""Independent checks for the P7 implementation rerun.

This file does not import the vehicle library and does not treat a solver
residual as the reference. Observations are inputs and measured outputs.
Formulas below are re-derived from the stated model, not from solver return values.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path


def load_observations(path: Path) -> dict:
    groups: dict[str, dict] = {}
    lines = path.read_text().splitlines()
    if not lines or lines[0].split("\t") != ["id", "predecessor", "role", "entry", "question", "key", "value"]:
        raise SystemExit(f"unexpected observations header: {lines[:1]}")
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) != 7:
            raise SystemExit(f"bad observation row: {line!r}")
        ident, predecessor, role, entry, question, key, value = parts
        item = groups.setdefault(ident, {
            "id": ident,
            "predecessor": predecessor,
            "role": role,
            "entry": entry,
            "question": question,
            "values": {},
        })
        item["values"][key] = value
    return groups


def load_steps(path: Path) -> list[dict]:
    lines = path.read_text().splitlines()
    header = lines[0].split("\t")
    rows = []
    for line in lines[1:]:
        parts = line.split("\t")
        row = {}
        for key, value in zip(header, parts):
            row[key] = int(value) if key == "i" else float(value)
        rows.append(row)
    return rows


def num(item: dict, key: str) -> float:
    return float(item["values"][key])


def text(item: dict, key: str) -> str:
    return item["values"][key]


def finite(value: float) -> bool:
    return math.isfinite(value)


class Report:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, **row) -> None:
        self.rows.append(row)


def rel_abs(actual: float, expected: float) -> tuple[float, float]:
    error = actual - expected
    scale = max(1.0, abs(expected))
    return error, abs(error) / scale


def close(actual: float, expected: float, abs_tol: float, rel_tol: float) -> bool:
    error = abs(actual - expected)
    return error <= abs_tol or error <= rel_tol * max(1.0, abs(expected))


def rk4_stability_root() -> float:
    """Largest negative z with R(z)=1. On this side of the root |R| exceeds 1."""

    def excess(z: float) -> float:
        return z + z * z / 2 + z**3 / 6 + z**4 / 24

    lo, hi = -3.0, -2.5
    if not (excess(lo) > 0 > excess(hi)):
        raise SystemExit("RK4 stability-root bracket failed")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if excess(mid) > 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def rk4_linear(mass, inertia, a, b, cf, cr, speed, vy, yaw, steer, step):
    def deriv(vy_state, yaw_state):
        alpha_f = steer - (vy_state + a * yaw_state) / speed
        alpha_r = (b * yaw_state - vy_state) / speed
        front = cf * alpha_f
        rear = cr * alpha_r
        return (front + rear) / mass - speed * yaw_state, (a * front - b * rear) / inertia

    k1 = deriv(vy, yaw)
    k2 = deriv(vy + 0.5 * step * k1[0], yaw + 0.5 * step * k1[1])
    k3 = deriv(vy + 0.5 * step * k2[0], yaw + 0.5 * step * k2[1])
    k4 = deriv(vy + step * k3[0], yaw + step * k3[1])
    return (
        vy + step / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]),
        yaw + step / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]),
    )


def amplification(z: float) -> float:
    return 1 + z + z * z / 2 + z**3 / 6 + z**4 / 24


def vec(item: dict, prefix: str) -> tuple[float, float, float]:
    return (num(item, prefix + "_x_m" if prefix in {"source", "origin", "sprung", "total", "point"} else prefix + "_x_mps"),
            num(item, prefix + "_y_m" if prefix in {"source", "origin", "sprung", "total", "point"} else prefix + "_y_mps"),
            num(item, prefix + "_z_m" if prefix in {"source", "origin", "sprung", "total", "point"} else prefix + "_z_mps"))


def dot(left, right) -> float:
    return left[0] * right[0] + left[1] * right[1] + left[2] * right[2]


def cross(left, right):
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def add(left, right):
    return (left[0] + right[0], left[1] + right[1], left[2] + right[2])


def sub(left, right):
    return (left[0] - right[0], left[1] - right[1], left[2] - right[2])


def rotate(matrix, value):
    return (
        matrix[0] * value[0] + matrix[1] * value[1] + matrix[2] * value[2],
        matrix[3] * value[0] + matrix[4] * value[1] + matrix[5] * value[2],
        matrix[6] * value[0] + matrix[7] * value[1] + matrix[8] * value[2],
    )


def coefficient_wrench(item: dict, speed: float) -> dict:
    rho = num(item, "rho_kg_m3")
    area = num(item, "area_m2")
    length = num(item, "length_m")
    pressure = 0.5 * rho * speed * speed
    force_scale = pressure * area
    moment_scale = force_scale * length
    force_source = (force_scale * num(item, "cx"), force_scale * num(item, "cy"), force_scale * num(item, "cz"))
    moment_source = (moment_scale * num(item, "cmx"), moment_scale * num(item, "cmy"), moment_scale * num(item, "cmz"))
    matrix = [num(item, f"r{i}") for i in range(9)]
    force = rotate(matrix, force_source)
    moment = rotate(matrix, moment_source)
    origin = (num(item, "origin_x_m"), num(item, "origin_y_m"), num(item, "origin_z_m"))
    source = (num(item, "source_x_m"), num(item, "source_y_m"), num(item, "source_z_m"))
    point = add(origin, rotate(matrix, source))
    sprung = (num(item, "sprung_x_m"), num(item, "sprung_y_m"), num(item, "sprung_z_m"))
    total = (num(item, "total_x_m"), num(item, "total_y_m"), num(item, "total_z_m"))
    moment_sprung = add(moment, cross(sub(point, sprung), force))
    moment_total = add(moment, cross(sub(point, total), force))
    velocity = (num(item, "vq_x_mps"), num(item, "vq_y_mps"), num(item, "vq_z_mps"))
    omega = (num(item, "omega_x_rad_s"), num(item, "omega_y_rad_s"), num(item, "omega_z_rad_s"))
    wind = (num(item, "wind_x_mps"), num(item, "wind_y_mps"), num(item, "wind_z_mps"))
    relative = sub(velocity, wind)
    return {
        "relative_speed": math.sqrt(dot(relative, relative)),
        "fx": force[0],
        "fy": force[1],
        "fz": force[2],
        "mx": moment[0],
        "my": moment[1],
        "mz": moment[2],
        "mx_sprung": moment_sprung[0],
        "my_sprung": moment_sprung[1],
        "mz_sprung": moment_sprung[2],
        "mx_total": moment_total[0],
        "my_total": moment_total[1],
        "mz_total": moment_total[2],
        "body_power": dot(force, velocity) + dot(moment, omega),
        "air_power": dot(force, relative) + dot(moment, omega),
        "wind_power": dot(force, wind),
    }


def grip(temperature=293.15) -> float:
    offset = (temperature - 333.15) / 45.0
    return 0.45 + 0.55 * math.exp(-offset * offset)


def steady_ay(mass, a, b, cf, cr, speed, steer) -> tuple[float, float]:
    length = a + b
    gradient = (mass / length) * (b / cf - a / cr)
    return speed * speed * steer / (length + gradient * speed * speed), gradient


def quadrature(steps: list[dict]) -> dict:
    rectangle = 0.0
    trapezoid = 0.0
    previous = steps[0]["v_mps"]
    for row in steps[1:]:
        rectangle += row["v_mps"] * row["dt_s"]
        trapezoid += 0.5 * (previous + row["v_mps"]) * row["dt_s"]
        previous = row["v_mps"]
    world = steps[-1]["world_x_m"] - steps[0]["world_x_m"]
    arc = steps[-1]["arc_m"] - steps[0]["arc_m"]
    return {
        "rectangle": rectangle,
        "trapezoid": trapezoid,
        "world": world,
        "arc": arc,
        "world_minus_arc": world - arc,
        "world_minus_rectangle": world - rectangle,
        "arc_minus_trapezoid": arc - trapezoid,
    }


def combined_force(normal, slip, angle) -> tuple[float, float]:
    denominator = math.sqrt((1 + slip * slip) * (1 + angle * angle))
    return normal * slip / denominator, normal * angle / denominator


def check_lateral(report: Report, item: dict, amplified: bool) -> None:
    mass = num(item, "mass_kg")
    inertia = num(item, "yaw_inertia_kg_m2")
    a = num(item, "a_m")
    b = num(item, "b_m")
    cf = num(item, "cf_n_per_rad")
    cr = num(item, "cr_n_per_rad")
    speed = num(item, "vx_mps")
    vy0 = num(item, "vy0_mps")
    yaw0 = num(item, "r0_rad_s")
    steer = num(item, "steer_rad")
    step = num(item, "h_s")
    lam = -(cf + cr) / (mass * speed)
    factor = amplification(step * lam)
    analytic_vy = vy0 * math.exp(lam * step)
    rk_vy, rk_yaw = rk4_linear(mass, inertia, a, b, cf, cr, speed, vy0, yaw0, steer, step)
    scalar_vy = vy0 * factor
    actual = num(item, "vy_mps")
    threw = text(item, "threw") == "1"
    report.add(
        predecessor=item["predecessor"], item=item["id"], question=item["question"], kind="independent_analytic",
        expected=scalar_vy, actual=rk_vy, abs_error=rk_vy - scalar_vy,
        judgment="AGREE" if close(rk_vy, scalar_vy, 1e-15, 1e-12) else "DISAGREE",
        note="symmetric scalar RK4 factor versus an independent 2DOF RK4",
    )
    report.add(
        predecessor=item["predecessor"], item=item["id"], question=item["question"], kind="implementation_rerun",
        expected=rk_vy, actual=actual, abs_error=actual - rk_vy,
        judgment="REPRODUCED" if (not threw and close(actual, rk_vy, 1e-14, 1e-12)) else "NOT_REPRODUCED",
        note="lateral::advance versus independent RK4; the library is not the reference",
    )
    grows = abs(actual) > abs(vy0) and analytic_vy * vy0 > 0 and abs(analytic_vy) < abs(vy0)
    if amplified:
        judgment = "REPRODUCED" if grows and abs(factor) > 1 else "NOT_REPRODUCED"
        note = "continuous decay versus one RK4 step with |R|>1"
    else:
        judgment = "REPRODUCED" if (not threw and abs(factor) < 1 and abs(actual) < abs(vy0)) else "NOT_REPRODUCED"
        note = "same vehicle and step at 5 m/s, |R|<1, state decays"
    report.add(
        predecessor=item["predecessor"], item=item["id"], question=item["question"], kind="independent_analytic",
        expected=analytic_vy, actual=actual, abs_error=actual - analytic_vy,
        judgment=judgment, note=note,
    )


def main() -> int:
    observations = Path(sys.argv[1])
    identity_path = Path(sys.argv[2])
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    items = load_observations(observations / "observations.tsv")
    identity = json.loads(identity_path.read_text())
    report = Report()
    open_questions = []

    root = rk4_stability_root()
    report.add(
        predecessor="P1", item="p1_rk4_root", question="low_speed", kind="independent_analytic",
        expected=-2.7852935634052818, actual=root, abs_error=root + 2.7852935634052818,
        judgment="AGREE" if abs(root + 2.7852935634052818) < 1e-12 else "DISAGREE",
        note="largest negative root of R(z)=1 for classical RK4; predecessor receipt is the comparison, not a library call",
    )
    check_lateral(report, items["p1_low_speed_step"], True)
    check_lateral(report, items["p1_moderate_speed_step"], False)
    floor = items["p1_below_floor"]
    floor_ok = text(floor, "threw") == "1" and "minimumSpeedMps" in text(floor, "error")
    report.add(
        predecessor="P1", item="p1_below_floor", question="low_speed", kind="implementation_rerun",
        expected=1, actual=1 if floor_ok else 0, abs_error=0 if floor_ok else 1,
        judgment="REPRODUCED" if floor_ok else "NOT_REPRODUCED",
        note="speed just below 0.5 m/s is already rejected; this is a domain control, not the amplification case",
    )

    dry = items["p2_dry_coast"]
    ice = items["p2_ice_coast"]
    mass = num(dry, "mass_total_kg")
    ay_dry = num(dry, "ay_mps2")
    ay_ice = num(ice, "ay_mps2")
    same_ay = abs(ay_dry - ay_ice)
    report.add(
        predecessor="P2", item="p2_ice_coast", question="combined_friction", kind="implementation_rerun",
        expected=ay_dry, actual=ay_ice, abs_error=ay_ice - ay_dry,
        judgment="REPRODUCED" if same_ay <= 1e-12 and text(dry, "error") == "none" and text(ice, "error") == "none" else "NOT_REPRODUCED",
        note="coasting Dry and Ice publish the same ay; expected equality is the other road's rerun, not an ice measurement",
    )
    friction = num(dry, "friction_coefficient")
    steady, gradient = steady_ay(
        mass, num(dry, "a_m"), num(dry, "b_m"), num(dry, "cf_n_per_rad"), num(dry, "cr_n_per_rad"),
        num(dry, "v0_mps"), num(dry, "steer_rad"),
    )
    report.add(
        predecessor="P2", item="p2_dry_coast", question="combined_friction", kind="independent_analytic",
        expected=steady, actual=ay_dry, abs_error=ay_dry - steady,
        judgment="NEAR_STEADY" if abs(ay_dry - steady) < 0.05 else "NOT_NEAR_STEADY",
        note=f"constant-speed bicycle steady ay at the initial speed; K={gradient:.16e}. Transient residual is not a failed recompute",
    )
    weight = mass * 9.80665
    for item, factor, outside in (
        (dry, num(dry, "road_factor_assumed"), False),
        (ice, num(ice, "road_factor_assumed"), True),
    ):
        mu = friction * factor * grip()
        demand = mass * num(item, "ay_mps2")
        budget = mu * weight
        solver_mu = num(item, "front_mu")
        report.add(
            predecessor="P2", item=item["id"], question="combined_friction", kind="independent_analytic",
            expected=mu, actual=solver_mu, abs_error=solver_mu - mu,
            judgment="AGREE" if close(solver_mu, mu, 1e-12, 1e-12) else "DISAGREE",
            note="mu = friction * road factor * cold grip envelope; temperature held at the 293.15 K factory start",
        )
        screen = demand > budget
        report.add(
            predecessor="P2", item=item["id"], question="combined_friction", kind="independent_analytic",
            expected=budget, actual=demand, abs_error=demand - budget,
            judgment=("REPRODUCED" if screen == outside else "NOT_REPRODUCED"),
            note=("outside isotropic mu*weight" if outside else "inside isotropic mu*weight") + "; screen is not a tire measurement",
        )
    zero = items["p2_zero_steer"]
    zero_ok = abs(num(zero, "ay_mps2")) < 1e-12 and abs(num(zero, "yaw_rate_rad_s")) < 1e-12
    report.add(
        predecessor="P2", item="p2_zero_steer", question="combined_friction", kind="implementation_rerun",
        expected=0, actual=num(zero, "ay_mps2"), abs_error=num(zero, "ay_mps2"),
        judgment="REPRODUCED" if zero_ok else "NOT_REPRODUCED",
        note="zero steer on the same coast setup stays at ay=0",
    )
    tire = items["p2_combined_slip"]
    if text(tire, "threw") == "0":
        fx, fy = combined_force(1000, 0.02, 0.02)
        report.add(
            predecessor="P2", item="p2_combined_slip", question="combined_friction", kind="independent_analytic",
            expected=fx, actual=num(tire, "fx_combined_n"), abs_error=num(tire, "fx_combined_n") - fx,
            judgment="AGREE" if close(num(tire, "fx_combined_n"), fx, 1e-9, 1e-12) and close(num(tire, "fy_combined_n"), fy, 1e-9, 1e-12) else "DISAGREE",
            note="closed form Fz*slip/sqrt((1+k^2)(1+a^2)) for the DES032-Z reduction; this entry is not the extended ice tire",
        )
    else:
        report.add(
            predecessor="P2", item="p2_combined_slip", question="combined_friction", kind="implementation_rerun",
            expected=0, actual=1, abs_error=1, judgment="NOT_REPRODUCED", note=text(tire, "error"),
        )

    prescribed = items["p3_prescribed"]
    wrench = coefficient_wrench(prescribed, num(prescribed, "speed_mps"))
    flow = wrench["relative_speed"]
    pairs = [
        ("fx_n", "fx"), ("fy_n", "fy"), ("fz_n", "fz"),
        ("mx_q_nm", "mx"), ("my_q_nm", "my"), ("mz_q_nm", "mz"),
        ("mx_sprung_nm", "mx_sprung"), ("my_sprung_nm", "my_sprung"), ("mz_sprung_nm", "mz_sprung"),
        ("body_power_w", "body_power"), ("air_power_w", "air_power"),
    ]
    prescribed_ok = text(prescribed, "threw") == "0" and text(prescribed, "scientific_validated") == "0"
    worst = 0.0
    for actual_key, expected_key in pairs:
        error = abs(num(prescribed, actual_key) - wrench[expected_key])
        worst = max(worst, error)
    report.add(
        predecessor="P3", item="p3_prescribed", question="reference_point", kind="independent_analytic",
        expected=wrench["fx"], actual=num(prescribed, "fx_n"), abs_error=num(prescribed, "fx_n") - wrench["fx"],
        judgment="AGREE" if prescribed_ok and worst < 1e-8 and close(flow, 20, 1e-9, 1e-12) else "DISAGREE",
        note=f"coefficient wrench, source-to-body rotation, and Q-to-CG moment transfer; worst absolute component error {worst:.3e}; scientificValidated stays false",
    )
    split = items["p3_scale_split"]
    by_scale = coefficient_wrench(split, num(split, "speed_mps"))
    by_flow = coefficient_wrench(split, by_scale["relative_speed"])
    actual_fx = num(split, "fx_n")
    matches_scale = close(actual_fx, by_scale["fx"], 1e-8, 1e-12)
    matches_flow = close(actual_fx, by_flow["fx"], 1e-6, 1e-6)
    report.add(
        predecessor="P3", item="p3_scale_split", question="aero_admission", kind="independent_analytic",
        expected=by_flow["fx"], actual=actual_fx, abs_error=actual_fx - by_flow["fx"],
        judgment="REPRODUCED" if matches_scale and not matches_flow and text(split, "threw") == "0" else "NOT_REPRODUCED",
        note=f"relative flow {by_scale['relative_speed']:.16e} m/s would give {by_flow['fx']:.16e} N; scale speed gives {by_scale['fx']:.16e} N. Actual follows the scale speed",
    )
    nan = items["p3_nan_density"]
    nan_ok = text(nan, "threw") == "1" and text(nan, "error_code") == "MissingWrench"
    report.add(
        predecessor="P3", item="p3_nan_density", question="aero_admission", kind="implementation_rerun",
        expected=1, actual=1 if nan_ok else 0, abs_error=0 if nan_ok else 1,
        judgment="REPRODUCED" if nan_ok else "NOT_REPRODUCED",
        note="non-finite density is rejected; the scale-speed split above is not rejected",
    )

    geo = items["p4_extended_identity"]
    g = 9.80665
    total_mass = num(geo, "mass_total_kg")
    weight_force = total_mass * g
    half = 0.5 * weight_force
    lateral_length = num(geo, "a_m") + num(geo, "b_m")
    lateral_fraction = num(geo, "b_m") / lateral_length
    lateral_front = lateral_fraction * weight_force
    front = num(geo, "front_fz_n")
    stored_gap = abs(num(geo, "wheelbase_m") - lateral_length) > 0.1 and abs(num(geo, "front_static_fraction") - lateral_fraction) > 0.01
    load_follows_extended = close(front, half, 1e-9, 1e-12) and not close(front, lateral_front, 1.0, 1e-4)
    mass_stays = close(num(geo, "lateral_mass_after_step_kg"), num(geo, "lateral_mass_stored_kg"), 0, 0)
    report.add(
        predecessor="P4", item="p4_extended_identity", question="geometry", kind="independent_analytic",
        expected=half, actual=front, abs_error=front - half,
        judgment="REPRODUCED" if stored_gap and load_follows_extended and mass_stays else "NOT_REPRODUCED",
        note=f"extended front load matches W/2; lateral a,b imply {lateral_front:.16e} N. Stored lateral mass stays {num(geo, 'lateral_mass_stored_kg')} after a step. Wheelbase gap {num(geo, 'wheelbase_m') - lateral_length:.16e} m",
    )
    consistent = items["p4_component_consistent"]
    derived_l = num(consistent, "a_m") + num(consistent, "b_m")
    derived_f = num(consistent, "b_m") / derived_l
    component_ok = text(consistent, "threw") == "0" and close(num(consistent, "derived_wheelbase_m"), derived_l, 1e-12, 1e-12) and close(num(consistent, "derived_front_fraction"), derived_f, 1e-12, 1e-12)
    report.add(
        predecessor="P4", item="p4_component_consistent", question="geometry", kind="independent_analytic",
        expected=derived_l, actual=num(consistent, "derived_wheelbase_m") if text(consistent, "threw") == "0" else math.nan,
        abs_error=(num(consistent, "derived_wheelbase_m") - derived_l) if text(consistent, "threw") == "0" else math.nan,
        judgment="REPRODUCED" if component_ok else "NOT_REPRODUCED",
        note="ComponentVehicle derives L=a+b and f=b/L. This fixture is not the extended demo",
    )
    rejected = items["p4_component_reject"]
    reject_ok = text(rejected, "threw") == "1" and text(rejected, "error_code") == "InconsistentGeometry"
    report.add(
        predecessor="P4", item="p4_component_reject", question="geometry", kind="implementation_rerun",
        expected=1, actual=1 if reject_ok else 0, abs_error=0 if reject_ok else 1,
        judgment="REPRODUCED" if reject_ok else "NOT_REPRODUCED",
        note=f"asserting wheelbase 2.85 m on a=1.2, b=1.5 is rejected at {text(rejected, 'error_path') if 'error_path' in rejected['values'] else 'n/a'}",
    )

    for ident, expect_split in (("p5_accel", True), ("p5_uniform", False)):
        item = items[ident]
        steps = load_steps(observations / text(item, "step_file"))
        quad = quadrature(steps)
        if expect_split:
            ok = abs(quad["world_minus_rectangle"]) < 1e-9 and abs(quad["world_minus_arc"]) > 1e-3
            note = "accelerating public steps: world X matches the endpoint rectangle and not the arc length"
        else:
            ok = abs(quad["world_minus_arc"]) < 1e-9 and abs(num(item, "speed_mps") - num(item, "v0_mps")) < 1e-8
            note = "zero-resistance coast: world increment and arc increment agree at roundoff"
        report.add(
            predecessor="P5", item=ident, question="motion_integration", kind="independent_analytic",
            expected=0 if not expect_split else quad["rectangle"] - quad["arc"],
            actual=quad["world_minus_arc"],
            abs_error=quad["world_minus_arc"] if not expect_split else quad["world_minus_rectangle"],
            judgment="REPRODUCED" if ok and text(item, "error") == "none" else "NOT_REPRODUCED",
            note=note + f"; world-arc={quad['world_minus_arc']:.16e} m, world-rectangle={quad['world_minus_rectangle']:.16e} m, arc-trapezoid={quad['arc_minus_trapezoid']:.16e} m",
        )
        same_fields = abs(num(item, "world_x_m") - num(item, "world_x_motion_m"))
        report.add(
            predecessor="P5", item=ident, question="motion_integration", kind="implementation_rerun",
            expected=0, actual=same_fields, abs_error=same_fields,
            judgment="AGREE" if same_fields == 0 else "DISAGREE",
            note="worldXPositionM and motion.worldXPositionM",
        )

    def powers(item: dict) -> dict:
        source = num(item, "front_drive_torque_nm") * num(item, "front_omega_rad_s") + num(item, "rear_drive_torque_nm") * num(item, "rear_omega_rad_s")
        equivalent = num(item, "drive_force_n") * num(item, "speed_mps")
        contact = (num(item, "front_fx_n") + num(item, "rear_fx_n")) * num(item, "speed_mps")
        return {"source": source, "equivalent": equivalent, "contact": contact, "published": num(item, "source_power_w")}

    coast = items["p6_coast"]
    coast_power = powers(coast)
    coast_ok = (
        abs(coast_power["published"]) < 1e-8
        and abs(coast_power["contact"]) < 1e-6
        and abs(num(coast, "mechanical_residual_j")) < 1e-8
        and close(num(coast, "speed_mps"), num(coast, "v0_mps"), 1e-9, 1e-12)
        and close(coast_power["published"], coast_power["source"], 1e-8, 1e-12)
    )
    report.add(
        predecessor="P6", item="p6_coast", question="power_account", kind="independent_analytic",
        expected=0, actual=num(coast, "mechanical_residual_j"), abs_error=num(coast, "mechanical_residual_j"),
        judgment="REPRODUCED" if coast_ok else "NOT_REPRODUCED",
        note="no drive, drag, or rolling: source, contact, and residual stay at roundoff. This is subsystem closure",
    )
    drive = items["p6_drive"]
    drive_power = powers(drive)
    spread = max(drive_power.values()) - min(drive_power["source"], drive_power["equivalent"], drive_power["contact"])
    drive_ok = (
        close(drive_power["published"], drive_power["source"], 1e-6, 1e-12)
        and spread > 1
        and abs(num(drive, "mechanical_residual_j")) < 1e-6
    )
    report.add(
        predecessor="P6", item="p6_drive", question="power_account", kind="independent_analytic",
        expected=drive_power["source"], actual=drive_power["published"], abs_error=drive_power["published"] - drive_power["source"],
        judgment="REPRODUCED" if drive_ok else "NOT_REPRODUCED",
        note=f"published source matches sum(T*omega)={drive_power['source']:.16e} W; (T/R)*v={drive_power['equivalent']:.16e} W; Fx*v={drive_power['contact']:.16e} W. Spread {spread:.6e} W. Do not add them",
    )
    turn = items["p6_turn"]
    lateral_mass = num(turn, "mass_total_kg")
    stored_mass = num(turn, "lateral_mass_stored_kg")
    inertia = num(turn, "yaw_inertia_kg_m2")
    k_lat = 0.5 * lateral_mass * num(turn, "vy_mps") ** 2
    k_lat_stored = 0.5 * stored_mass * num(turn, "vy_mps") ** 2
    k_yaw = 0.5 * inertia * num(turn, "yaw_rate_rad_s") ** 2
    k_long = 0.5 * lateral_mass * num(turn, "speed_mps") ** 2
    recorded = num(turn, "kinetic_energy_j")
    turn_ok = (
        k_lat + k_yaw > 0.01
        and close(recorded, k_long, 1e-6, 1e-10)
        and abs(num(turn, "mechanical_residual_j")) < 1e-6
        and abs(num(turn, "vy_mps")) > 1e-4
    )
    report.add(
        predecessor="P6", item="p6_turn", question="power_account", kind="independent_analytic",
        expected=k_long, actual=recorded, abs_error=recorded - k_long,
        judgment="REPRODUCED" if turn_ok else "NOT_REPRODUCED",
        note=f"recorded K matches 1/2 m v^2. Lateral KE {k_lat:.6e} J at runtime mass and {k_lat_stored:.6e} J at the stored lateral mass; yaw KE {k_yaw:.6e} J. Neither is inside recorded K. Residual {num(turn, 'mechanical_residual_j'):.6e} J",
    )

    anchors = [
        ("P1", "p1_low_speed_step", "vy_mps", 1.8277333333333334e-3, "P1 one-step receipt"),
        ("P3", "p3_prescribed", "fx_n", -240.0, "P3 prescribed Fx"),
        ("P3", "p3_scale_split", "fx_n", -960.0, "P3 scale-speed Fx"),
        ("P4", "p4_extended_identity", "front_fz_n", 7845.3199999999997, "P4 initial front load"),
        ("P5", "p5_accel", "world_minus_arc", 0.0241755219137616, "P5 10 ms world-arc gap"),
        ("P2", "p2_dry_coast", "ay_mps2", 3.0894581744515364, "P2 2 s coast ay"),
        ("P6", "p6_drive", "source_power_w", 31499.999999999996, "P6 drive source power"),
    ]
    for predecessor, ident, key, expected, label in anchors:
        if key == "world_minus_arc":
            steps = load_steps(observations / text(items[ident], "step_file"))
            actual = quadrature(steps)["world_minus_arc"]
        else:
            actual = num(items[ident], key)
        report.add(
            predecessor=predecessor, item=ident, question="receipt", kind="receipt_agreement",
            expected=expected, actual=actual, abs_error=actual - expected,
            judgment="AGREE" if close(actual, expected, 1e-9, 1e-9) else "DISAGREE",
            note=label + "; predecessor number, not an independent truth",
        )

    open_questions.extend([
        "No second platform, compiler, or floating-point format was executed. Cross-platform identity is unknown.",
        "No measured ice tire, cornering stiffness, load sensitivity, or grid package was supplied. scientific_validation stays unvalidated.",
        "P5 grade projection and the turning pose were not rerun. The straight-line pair is the representative check.",
        "P6's public-step trapezoid integral was not recomputed. The endpoint power split and the published residual were.",
        "P3's non-finite coefficient publication, duplicate-source admission, and planar clamp were not rerun. The scale-speed split and the NaN-density rejection were.",
        "Dynamic fuel, seven-degree suspension, Wet, and Snow were not run. There is no demo dynamic-fuel default.",
        "Extended stores two geometries. This recheck does not choose which pair is the vehicle.",
        "Runtime lateral mass is 1600 kg while the stored lateral mass remains 1500 kg. Lateral kinetic energy therefore has two possible masses.",
        "This recheck is not a whole-vehicle scientific acceptance and not an RD72 study.",
    ])

    counts = {}
    for item in items.values():
        if item["role"] == "meta":
            continue
        bucket = counts.setdefault(item["predecessor"], {"counterexample": 0, "normal_control": 0, "domain_control": 0, "items": []})
        bucket[item["role"]] = bucket.get(item["role"], 0) + 1
        bucket["items"].append(item["id"])

    evidence = out / "evidence.tsv"
    with evidence.open("w") as handle:
        handle.write("predecessor\titem\tquestion\tkind\texpected\tactual\tabs_error\tjudgment\tnote\n")
        for row in report.rows:
            handle.write(
                f"{row['predecessor']}\t{row['item']}\t{row['question']}\t{row['kind']}\t"
                f"{row['expected']:.16e}\t{row['actual']:.16e}\t{row['abs_error']:.16e}\t{row['judgment']}\t{row['note']}\n"
            )

    failed = [row for row in report.rows if row["judgment"] in {"NOT_REPRODUCED", "DISAGREE"}]
    receipt = out / "receipt.md"
    lines = [
        "# PHYS-CORE-1218-P7 receipt",
        "",
        "scientific_validation: unvalidated",
        "study_identity: not an RD72 study",
        "whole_vehicle_acceptance: no",
        f"identity_ready: {identity.get('ready')}",
        f"product_tree_single: {identity.get('product_identity', {}).get('single_solver_tree')}",
        f"digest_gaps: {len(identity.get('digest_gaps', []))}",
        "",
        "Execution status is whether this recheck finished. Physical judgment is per row in `evidence.tsv`. A reproduced counterexample is an execution success and a physical failure of that use.",
        "",
        "## Recompute counts",
        "",
        "| predecessor | counterexample reruns | normal-control reruns | extra domain controls |",
        "|---|---:|---:|---:|",
    ]
    for predecessor in ("P1", "P2", "P3", "P4", "P5", "P6"):
        bucket = counts[predecessor]
        lines.append(
            f"| {predecessor} | {bucket['counterexample']} | {bucket['normal_control']} | {bucket['domain_control']} |"
        )
    lines.extend(["", "## Per-item judgments", ""])
    for row in report.rows:
        lines.append(
            f"- `{row['item']}` {row['kind']}: {row['judgment']}. expected {row['expected']:.16e}, actual {row['actual']:.16e}, abs {row['abs_error']:.16e}. {row['note']}"
        )
    lines.extend(["", "## Open questions", ""])
    for question in open_questions:
        lines.append(f"- {question}")
    if identity.get("digest_gaps"):
        lines.extend(["", "## Digest gaps", ""])
        for gap in identity["digest_gaps"]:
            lines.append(f"- {gap}")
    if failed:
        lines.extend(["", "## Rows that did not agree", ""])
        for row in failed:
            lines.append(f"- `{row['item']}` {row['kind']}: {row['judgment']}. {row['note']}")
    receipt.write_text("\n".join(lines) + "\n")
    print(f"rows={len(report.rows)} disagreements={len(failed)}")
    for row in failed:
        print(f"DISAGREE {row['item']} {row['kind']} {row['note']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
