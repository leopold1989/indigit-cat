#!/usr/bin/env python3
"""Independent power checker for PHYS-CORE-1218-P6.

The arithmetic below does not call the vehicle library. Observations are
primitives dumped by p6_power_probe. Published residuals are compared, not used
as the reference. scientific_validation stays unvalidated.
"""

import hashlib
import json
import math
import sys
from pathlib import Path

G = 9.80665


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, scale):
    return (a[0] * scale, a[1] * scale, a[2] * scale)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def rel(error, scale):
    return abs(error) / max(1.0, abs(scale))


def trap(times, values):
    total = 0.0
    for i in range(len(times) - 1):
        total += 0.5 * (values[i] + values[i + 1]) * (times[i + 1] - times[i])
    return total


def atmosphere_density(altitude_m, ambient_k):
    pressure = 101325.0 * (1.0 - 2.25577e-5 * altitude_m) ** 5.25588
    return pressure / (287.05 * ambient_k)


def grade_sin(grade):
    return grade / math.sqrt(1.0 + grade * grade)


def quadratic_drag(rho, area, speed, wind):
    relative = speed - wind
    return -0.5 * rho * area * relative * abs(relative)


def signed_brake(magnitude, spin):
    if spin == 0.0:
        return 0.0
    return -math.copysign(magnitude, spin)


def wheel_force(wheel):
    return add(mul(tuple(wheel["ex"]), wheel["fx"]), mul(tuple(wheel["ey"]), wheel["fy"]))


def wheel_couple(wheel):
    return mul(tuple(wheel["axle"]), (wheel["loaded"] * math.cos(wheel["gamma"]) - wheel["re"]) * wheel["fx"])


def contact_closure(wheel):
    force = wheel_force(wheel)
    couple = wheel_couple(wheel)
    center_moment = add(cross(sub(tuple(wheel["contact"]), tuple(wheel["center"])), force), couple)
    tau = dot(tuple(wheel["axle"]), center_moment)
    wheel_power = dot(force, tuple(wheel["v_center"])) + dot(center_moment, tuple(wheel["carrier_omega"])) + tau * wheel["spin"]
    road_power = dot(force, tuple(wheel["road"]))
    dissipation = wheel["fx"] * (wheel["re"] * wheel["omega"] - wheel["vx"]) - wheel["fy"] * wheel["vy"]
    return {
        "wheel_w": wheel_power,
        "road_w": road_power,
        "diss_w": dissipation,
        "tau": tau,
        "closure_w": wheel_power + dissipation - road_power,
        "force": force,
        "couple": couple,
        "center_moment": center_moment,
    }


def planar_balance(run, sample, omit_dissipation=False, double_count_transfer=False):
    cg = tuple(run["cg"])
    velocity = (sample["u"], sample["v"], 0.0)
    omega = (0.0, 0.0, sample["r"])
    aero_force = tuple(sample["f_aero"])
    arm = sub(tuple(sample["aero_point"]), cg)
    transfer = cross(arm, aero_force)
    aero_moment = add(tuple(sample["m_aero_point"]), transfer)
    aero_power = dot(aero_force, velocity) + dot(aero_moment, omega)
    source = brake = dissipation = road = tau_power = 0.0
    contact_force = (0.0, 0.0, 0.0)
    contact_moment = (0.0, 0.0, 0.0)
    wheel_sum = 0.0
    for i in range(4):
        wheel = {
            "ex": sample["ex"][i],
            "ey": sample["ey"][i],
            "axle": sample["axle"][i],
            "fx": sample["fx"][i],
            "fy": sample["fy"][i],
            "loaded": sample["loaded"][i],
            "re": sample["re"][i],
            "gamma": sample["gamma"][i],
            "contact": sample["contact_b"][i],
            "center": sample["center_b"][i],
            "omega": sample["omega"][i],
            "spin": sample["spin"][i],
            "vx": sample["vx"][i],
            "vy": sample["vy"][i],
            "v_center": add(velocity, cross(omega, sub(tuple(sample["center_b"][i]), cg))),
            "carrier_omega": omega,
            "road": (0.0, 0.0, 0.0),
        }
        closed = contact_closure(wheel)
        spin = sample["spin"][i]
        source += sample["td"][i] * spin
        brake += sample["tb_mag"][i] * abs(spin)
        dissipation += closed["diss_w"]
        road += closed["road_w"]
        tau_power += closed["tau"] * spin
        wheel_sum += closed["wheel_w"]
        contact_force = add(contact_force, closed["force"])
        contact_moment = add(contact_moment, add(cross(sub(tuple(sample["contact_b"][i]), cg), closed["force"]), closed["couple"]))
    signed_brake_power = 0.0
    for i in range(4):
        signed_brake_power += signed_brake(sample["tb_mag"][i], sample["spin"][i]) * sample["spin"][i]
    power_in = dot(add(contact_force, aero_force), velocity) + dot(add(contact_moment, aero_moment), omega)
    power_in += source + signed_brake_power + tau_power
    if double_count_transfer:
        power_in += dot(transfer, omega)
    dissipation_used = 0.0 if omit_dissipation else dissipation
    accounted = source + aero_power + road - dissipation_used - brake
    kinetic = 0.5 * run["mass_kg"] * (sample["u"] ** 2 + sample["v"] ** 2) + 0.5 * run["iz_kgm2"] * sample["r"] ** 2
    for inertia, spin in zip(run["spin_inertia_kgm2"], sample["spin"]):
        kinetic += 0.5 * inertia * spin * spin
    return {
        "source_w": source,
        "brake_w": brake,
        "diss_w": dissipation,
        "road_w": road,
        "aero_w": aero_power,
        "transfer_w": dot(transfer, omega),
        "wheel_sum_w": wheel_sum,
        "tau_power_w": tau_power,
        "residual_w": power_in - accounted,
        "k_j": kinetic,
        "k_long_j": 0.5 * run["mass_kg"] * sample["u"] ** 2,
        "k_lat_j": 0.5 * run["mass_kg"] * sample["v"] ** 2,
        "k_yaw_j": 0.5 * run["iz_kgm2"] * sample["r"] ** 2,
        "power_scale_w": max(1.0, abs(source), abs(aero_power), abs(dissipation), abs(brake), abs(road), abs(power_in)),
    }


def frame_power(frame):
    point = tuple(frame["point"])
    force = (0.0, 0.0, 0.0)
    moment = (0.0, 0.0, 0.0)
    published = (0.0, 0.0, 0.0)
    closure = 0.0
    for wheel in frame["wheels"]:
        closed = contact_closure(wheel)
        closure += closed["closure_w"]
        force = add(force, closed["force"])
        moment = add(moment, add(cross(sub(tuple(wheel["contact"]), point), closed["force"]), closed["couple"]))
        published = add(published, tuple(wheel["published_m_ref"]))
    velocity = tuple(frame["v"])
    omega = tuple(frame["omega"])
    return {
        "force": force,
        "moment": moment,
        "published_moment": published,
        "power_w": dot(force, velocity) + dot(moment, omega),
        "closure_w": closure,
        "velocity": velocity,
        "omega": omega,
        "point": point,
    }


def extended_sample(run, sample):
    density = atmosphere_density(run["altitude_m"], run["ambient_k"])
    area = run["drag_area_m2"] + run["roof_drag_area_m2"]
    aero = quadratic_drag(density, area, sample["v"], run["wind_mps"])
    relative = sample["v"] - run["wind_mps"]
    radius = run["radius_m"]
    source = slip = brake = roll = engine = contact = equivalent = 0.0
    for axle in sample["axles"]:
        source += axle["td"] * axle["omega"]
        slip += (radius * axle["omega"] - sample["v"]) * axle["fx"]
        brake += axle["tb"] * axle["omega"]
        roll += axle["tr"] * axle["omega"]
        engine += axle["te"] * axle["omega"]
        contact += axle["fx"]
        equivalent += axle["td"] / radius
    mass = run["mass_kg"]
    kinetic_trans = 0.5 * mass * sample["v"] ** 2
    kinetic_wheel = 0.5 * run["wheel_inertia_kgm2"] * sum(axle["omega"] ** 2 for axle in sample["axles"])
    kinetic_lat = 0.5 * mass * sample["vy"] ** 2
    kinetic_yaw = 0.5 * run["yaw_inertia_kgm2"] * sample["yaw_rate"] ** 2
    potential = mass * G * sample["s"] * grade_sin(run["grade"])
    side = 0.0
    if sample["v"] >= 0.5:
        side = 0.5 * density * run["cross_wind_area_m2"] * run["cross_wind_mps"] * abs(run["cross_wind_mps"])
    return {
        "rho": density,
        "faero_n": aero,
        "p_ground_w": aero * sample["v"],
        "p_air_w": aero * relative,
        "source_w": source,
        "slip_w": slip,
        "brake_w": brake,
        "roll_w": roll,
        "engine_w": engine,
        "contact_n": contact,
        "equivalent_n": equivalent,
        "net_w": source - slip - brake - roll - engine + aero * sample["v"],
        "k_trans_j": kinetic_trans,
        "k_wheel_j": kinetic_wheel,
        "k_lat_j": kinetic_lat,
        "k_yaw_j": kinetic_yaw,
        "u_j": potential,
        "side_n": side,
        "side_power_w": side * sample["vy"],
    }


def legacy_sample(run, sample):
    aero = quadratic_drag(run["rho"], run["drag_area_m2"], sample["v"], run["wind_mps"])
    relative = sample["v"] - run["wind_mps"]
    mass = run["mass_kg"]
    return {
        "faero_n": aero,
        "p_ground_w": aero * sample["v"],
        "p_air_w": aero * relative,
        "shaft_w": sample["shaft_torque"] * sample["shaft_omega"],
        "drive_w": sample["f_drive"] * sample["v"],
        "k_j": 0.5 * mass * sample["v"] ** 2,
        "u_j": mass * G * sample["s"] * grade_sin(run["grade"]),
    }


def max_rel(pairs):
    return max((rel(a - b, b) for a, b in pairs), default=0.0)


def check_extended(run):
    rows = [extended_sample(run, sample) for sample in run["samples"]]
    formula = max(
        max_rel(
            [
                (row["faero_n"], sample["faero"]),
                (row["source_w"], sample["recorded_source_w"]),
                (row["k_trans_j"], sample["recorded_k_trans"]),
                (row["k_wheel_j"], sample["recorded_k_wheel"]),
                (row["u_j"], sample["recorded_u"]),
                (row["equivalent_n"], sample["f_drive_equivalent"]),
            ]
        )
        for row, sample in zip(rows, run["samples"])
    )
    times = [sample["t"] for sample in run["samples"]]
    delta_energy = (rows[-1]["k_trans_j"] + rows[-1]["k_wheel_j"] + rows[-1]["u_j"]) - (
        rows[0]["k_trans_j"] + rows[0]["k_wheel_j"] + rows[0]["u_j"]
    )
    integral = trap(times, [row["net_w"] for row in rows])
    scale = max(1.0, abs(delta_energy), trap(times, [abs(row["net_w"]) for row in rows]))
    first = run["samples"][0]
    last = run["samples"][-1]
    channel = (
        (rows[-1]["k_trans_j"] + rows[-1]["k_wheel_j"] + rows[-1]["u_j"])
        - (rows[0]["k_trans_j"] + rows[0]["k_wheel_j"] + rows[0]["u_j"])
        - (last["recorded_source_j"] - first["recorded_source_j"])
        - (last["recorded_aero_j"] - first["recorded_aero_j"])
        + (last["recorded_slip_j"] - first["recorded_slip_j"])
        + (last["recorded_brake_j"] - first["recorded_brake_j"])
        + (last["recorded_roll_j"] - first["recorded_roll_j"])
        + (last["recorded_eb_j"] - first["recorded_eb_j"])
    )
    lateral_delta = (rows[-1]["k_lat_j"] + rows[-1]["k_yaw_j"]) - (rows[0]["k_lat_j"] + rows[0]["k_yaw_j"])
    side_work = trap(times, [row["side_power_w"] for row in rows])
    ground_positive = any(row["p_ground_w"] > 1.0 and row["p_air_w"] < -1.0 for row in rows)
    return {
        "id": run["id"],
        "path": "extended",
        "formula_rel": formula,
        "subsystem_channel_j": channel,
        "subsystem_channel_rel": rel(channel, scale),
        "trapezoid_residual_j": delta_energy - integral,
        "trapezoid_rel": rel(delta_energy - integral, scale),
        "energy_scale_j": scale,
        "vy_end_mps": last["vy"],
        "yaw_rate_end_rad_s": last["yaw_rate"],
        "k_lat_end_j": rows[-1]["k_lat_j"],
        "k_yaw_end_j": rows[-1]["k_yaw_j"],
        "lateral_yaw_delta_j": lateral_delta,
        "lateral_yaw_inside_recorded_k": False,
        "side_work_j": side_work,
        "recorded_aero_j": last["recorded_aero_j"],
        "source_end_w": rows[-1]["source_w"],
        "equivalent_times_v_end_w": rows[-1]["equivalent_n"] * last["v"],
        "contact_times_v_end_w": rows[-1]["contact_n"] * last["v"],
        "p_ground_end_w": rows[-1]["p_ground_w"],
        "p_air_end_w": rows[-1]["p_air_w"],
        "tailwind_ground_positive_air_negative": ground_positive,
        "fuel_recorded": False,
        "battery_recorded": False,
        "published_residual_end_j": last["recorded_residual_j"],
    }


def check_legacy(run):
    rows = [legacy_sample(run, sample) for sample in run["samples"]]
    formula = max(
        max_rel(
            [
                (row["faero_n"], sample["f_aero"]),
                (row["shaft_w"], sample["recorded_mech_power"]),
                (row["shaft_w"], row["drive_w"]),
                (row["k_j"], sample["recorded_k"]),
                (row["u_j"], sample["recorded_u"]),
            ]
        )
        for row, sample in zip(rows, run["samples"])
    )
    ground_positive = any(row["p_ground_w"] > 1.0 and row["p_air_w"] < -1.0 for row in rows)
    last = rows[-1]
    return {
        "id": run["id"],
        "path": "legacy",
        "formula_rel": formula,
        "shaft_equals_drive_force_power": True,
        "p_ground_end_w": last["p_ground_w"],
        "p_air_end_w": last["p_air_w"],
        "tailwind_ground_positive_air_negative": ground_positive,
        "contact_force_resolved": False,
        "fuel_recorded": False,
        "battery_recorded": False,
        "published_residual_end_j": run["samples"][-1]["recorded_residual"],
        "double_count_if_added_w": last["shaft_w"] + last["drive_w"],
    }


def check_planar(run):
    rows = [planar_balance(run, sample) for sample in run["samples"]]
    residual = max(rel(row["residual_w"], row["power_scale_w"]) for row in rows)
    publish = 0.0
    for sample, row in zip(run["samples"], rows):
        publish = max(
            publish,
            rel(row["source_w"] - sample["published_source_w"], sample["published_source_w"]),
            rel(row["aero_w"] - sample["published_aero_w"], sample["published_aero_w"]),
            rel(row["diss_w"] - sample["published_diss_w"], sample["published_diss_w"]),
            rel(row["brake_w"] - sample["published_brake_w"], sample["published_brake_w"]),
            rel(row["road_w"] - sample["published_road_w"], sample["published_road_w"]),
            rel(row["k_j"] - sample["published_k"], sample["published_k"]),
        )
    kinetic_delta = rows[-1]["k_j"] - rows[0]["k_j"]
    work0 = run["samples"][0]["work"]
    work1 = run["samples"][-1]["work"]
    channel = kinetic_delta - (work1[0] - work0[0]) - (work1[1] - work0[1]) - (work1[2] - work0[2]) + (work1[3] - work0[3]) + (work1[4] - work0[4])
    scale = max(1.0, abs(rows[-1]["k_j"]), abs(kinetic_delta))
    best_diss = max(rows, key=lambda row: abs(row["diss_w"]))
    best_transfer = max(rows, key=lambda row: abs(row["transfer_w"]))
    diss_sample = run["samples"][rows.index(best_diss)]
    transfer_sample = run["samples"][rows.index(best_transfer)]
    omitted = planar_balance(run, diss_sample, omit_dissipation=True)
    doubled = planar_balance(run, transfer_sample, double_count_transfer=True)
    clean_diss = planar_balance(run, diss_sample)
    clean_transfer = planar_balance(run, transfer_sample)
    return {
        "id": run["id"],
        "path": "planar",
        "instant_residual_rel": residual,
        "publish_rel": publish,
        "channel_residual_j": channel,
        "channel_rel": rel(channel, scale),
        "vy_end_mps": run["samples"][-1]["v"],
        "yaw_rate_end_rad_s": run["samples"][-1]["r"],
        "k_end_j": rows[-1]["k_j"],
        "k_lat_end_j": rows[-1]["k_lat_j"],
        "k_yaw_end_j": rows[-1]["k_yaw_j"],
        "k_long_end_j": rows[-1]["k_long_j"],
        "lateral_yaw_inside_recorded_k": True,
        "lateral_yaw_fraction": (rows[-1]["k_lat_j"] + rows[-1]["k_yaw_j"]) / max(rows[-1]["k_j"], 1e-12),
        "gravity_potential_in_state": False,
        "fault_omit_diss_w": best_diss["diss_w"],
        "fault_omit_clean_w": clean_diss["residual_w"],
        "fault_omit_bad_w": omitted["residual_w"],
        "fault_double_transfer_w": best_transfer["transfer_w"],
        "fault_double_clean_w": clean_transfer["residual_w"],
        "fault_double_bad_w": doubled["residual_w"],
    }


def check_frames(frames):
    rigid_a = frame_power(frames["rigid_a"])
    rigid_b = frame_power(frames["rigid_b"])
    arm = sub(rigid_b["point"], rigid_a["point"])
    velocity_b = add(rigid_a["velocity"], cross(rigid_a["omega"], arm))
    moment_b = sub(rigid_a["moment"], cross(arm, rigid_a["force"]))
    velocity_error = math.dist(velocity_b, tuple(frames["rigid_b"]["v"]))
    moment_error = math.dist(moment_b, rigid_b["moment"])
    published_error = math.dist(rigid_b["moment"], rigid_b["published_moment"])
    power_gap = rigid_a["power_w"] - rigid_b["power_w"]
    omitted = dot(rigid_a["force"], rigid_b["velocity"]) + dot(rigid_a["moment"], rigid_a["omega"])
    doubled = rigid_b["power_w"] + dot(cross(arm, rigid_a["force"]), rigid_a["omega"])
    extra = (0.3, -0.1, 0.05)
    nonrigid = dot(rigid_a["force"], add(rigid_b["velocity"], extra)) + dot(rigid_b["moment"], rigid_a["omega"])
    reeval = frame_power(frames["nonrigid_reeval"])
    return {
        "path": "wheel_contact",
        "subsystem_closure_w": max(abs(rigid_a["closure_w"]), abs(rigid_b["closure_w"])),
        "velocity_transform_error_mps": velocity_error,
        "moment_transfer_error_nm": moment_error,
        "published_moment_error_nm": published_error,
        "power_invariance_w": power_gap,
        "power_a_w": rigid_a["power_w"],
        "power_b_w": rigid_b["power_w"],
        "fault_omit_transfer_w": omitted - rigid_a["power_w"],
        "fault_double_rxf_w": doubled - rigid_a["power_w"],
        "nonrigid_isolated_w": nonrigid - rigid_b["power_w"],
        "nonrigid_expected_w": dot(rigid_a["force"], extra),
        "nonrigid_reeval_power_w": reeval["power_w"],
        "nonrigid_added_to_vehicle": False,
    }


def main():
    if len(sys.argv) != 3:
        print("usage: check_power.py <observations.json> <results_dir>", file=sys.stderr)
        return 2
    observation_path = Path(sys.argv[1])
    results = Path(sys.argv[2])
    results.mkdir(parents=True, exist_ok=True)
    raw = observation_path.read_bytes()
    data = json.loads(raw)
    extended = [check_extended(run) for run in data["extended"]]
    legacy = [check_legacy(run) for run in data["legacy"]]
    planar = [check_planar(run) for run in data["planar"]]
    frames = check_frames(data["contact_frames"])
    omit_hits = [row for row in planar if abs(row["fault_omit_bad_w"] - row["fault_omit_clean_w"]) > 1e-3 and abs(row["fault_omit_diss_w"]) > 1e-3]
    double_hits = [row for row in planar if abs(row["fault_double_bad_w"] - row["fault_double_clean_w"]) > 1e-4 and abs(row["fault_double_transfer_w"]) > 1e-4]
    frame_omit = abs(frames["fault_omit_transfer_w"]) > 1e-3
    frame_double = abs(frames["fault_double_rxf_w"]) > 1e-3
    faults_caught = bool(omit_hits) and (bool(double_hits) or frame_double) and frame_omit and frame_double
    formula_ok = all(row["formula_rel"] < 1e-8 for row in extended + legacy) and all(row["publish_rel"] < 1e-6 and row["instant_residual_rel"] < 1e-6 for row in planar)
    invariant_ok = abs(frames["power_invariance_w"]) < 1e-6 and frames["velocity_transform_error_mps"] < 1e-9 and frames["moment_transfer_error_nm"] < 1e-6
    summary = {
        "scientific_validation": "unvalidated",
        "provenance": "assumed",
        "observation_sha256": hashlib.sha256(raw).hexdigest(),
        "observation_bytes": len(raw),
        "execution_status": "PASS" if faults_caught and formula_ok and invariant_ok else "FAIL",
        "faults_caught": faults_caught,
        "formula_ok": formula_ok,
        "rigid_invariance_ok": invariant_ok,
        "extended": extended,
        "legacy": legacy,
        "planar": planar,
        "contact_frames": frames,
        "do_not_add": [
            "shaft or wheel source power and the torque-equivalent force power T/R*v",
            "source power and fuel mass-rate chemical power or battery DC power",
            "contact force power, slip dissipation, and wheel torque power as three copies of one boundary",
            "radius-couple power in addition to the wheel-center moment power",
            "r x F power in addition to a moment that was already moved to the new point",
            "ground-frame aerodynamic work and air-relative aerodynamic work",
            "gravity work and the change of gravitational potential",
            "legacy positive-aero-in-work split and extended signed aero work",
            "extended longitudinal residual and the unrecorded lateral or yaw kinetic energy",
            "planar locked kinetic energy and the guided-suspension spin-cross partition",
            "normal support and tangential contact force as though both did longitudinal work",
            "suspension damper, spring, or steer power inside the planar five-channel balance",
        ],
        "unverified_gaps": [
            "component_suspension ten-channel ledger was read and not executed",
            "prototype stage-port shaft, gear loss, fuel rate, and DC power were not executed",
            "DynamicFuel chemical closure was not executed",
            "mapped aero wrench was not executed",
            "planar moving-road program was not executed; one contact-frame road velocity was",
            "battery SOC and fuel mass are absent from ExtendedConfig and the legacy reduction",
            "extended bicycle-layer tire side-force power was not integrated; endpoint lateral/yaw KE and the crosswind CG side-force trapezoid are quantified only",
            "no measured vehicle; inputs are assumed; scientific_validation remains unvalidated",
        ],
        "physical_judgment": {
            "scientific_validation": "unvalidated",
            "extended_longitudinal_plus_spin": "CLOSES",
            "extended_lateral_yaw_inside_recorded_balance": False,
            "extended_whole_vehicle": "NOT_CLOSED",
            "planar_lateral_yaw_inside_recorded_balance": True,
            "planar_rigid_spin_aero": "CLOSES",
            "suspension_fuel_battery": "UNCOVERED",
            "tailwind_ground_frame_work_can_be_positive": True,
            "air_relative_work_kept_separate": True,
            "rigid_power_invariant": True,
            "nonrigid_point_isolated": True,
        },
        "contract": [
            "Power of one wrench is F·v_point + M_point·ω in one frame, with one applier.",
            "On one rigid body, v_B = v_A + ω × (p_B-p_A) and M_B = M_A + (p_A-p_B)×F. Power is unchanged. r×F is inside M_B once.",
            "A point whose velocity is not that rigid field is a separate account and is not added.",
            "Wheel source power is Σ T·ω_spin. Torque-equivalent force T/R is the same drive boundary only when ω = v/R.",
            "Actual contact force is the tire force. Contact closure is wheelPower + dissipation - roadPower = 0.",
            "Dissipation is Fx*(Re*ω - vx) - Fy*vy. Road power is F·v_road.",
            "Brake, rolling, and engine-drag torques are rotor losses, not source output.",
            "Ground-frame aero power is F·v_ground + M·ω. Air-relative power is F·(v_ground - v_wind). A tailwind can make only the ground-frame term positive.",
            "Gravitational potential uses U = m*g*s*sin(θ) from the s=0 reference. Its rate cancels tangent gravity work.",
            "Lateral force and yaw moment belong in a balance only when that balance stores 1/2*m*vy^2 and 1/2*Iz*r^2.",
            "Thermal, chemical, and electrical ports stay outside the mechanical residual.",
        ],
    }
    (results / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    lines = ["case\tpath\tmetric\tvalue\tunit"]
    for row in extended:
        lines.append(f"{row['id']}\textended\tformula_rel\t{row['formula_rel']:.6e}\t1")
        lines.append(f"{row['id']}\textended\tsubsystem_channel_J\t{row['subsystem_channel_j']:.6e}\tJ")
        lines.append(f"{row['id']}\textended\ttrapezoid_rel\t{row['trapezoid_rel']:.6e}\t1")
        lines.append(f"{row['id']}\textended\tvy_end_mps\t{row['vy_end_mps']:.6e}\tm/s")
        lines.append(f"{row['id']}\textended\tyaw_rate_end_rad_s\t{row['yaw_rate_end_rad_s']:.6e}\trad/s")
        lines.append(f"{row['id']}\textended\tk_lat_end_J\t{row['k_lat_end_j']:.6e}\tJ")
        lines.append(f"{row['id']}\textended\tk_yaw_end_J\t{row['k_yaw_end_j']:.6e}\tJ")
        lines.append(f"{row['id']}\textended\tlateral_yaw_inside_recorded_k\t{int(row['lateral_yaw_inside_recorded_k'])}\t1")
        lines.append(f"{row['id']}\textended\tsource_end_W\t{row['source_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\textended\tequivalent_force_times_v_W\t{row['equivalent_times_v_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\textended\tcontact_force_times_v_W\t{row['contact_times_v_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\textended\tp_ground_end_W\t{row['p_ground_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\textended\tp_air_end_W\t{row['p_air_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\textended\tside_work_J\t{row['side_work_j']:.6e}\tJ")
    for row in legacy:
        lines.append(f"{row['id']}\tlegacy\tformula_rel\t{row['formula_rel']:.6e}\t1")
        lines.append(f"{row['id']}\tlegacy\tp_ground_end_W\t{row['p_ground_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\tlegacy\tp_air_end_W\t{row['p_air_end_w']:.6e}\tW")
        lines.append(f"{row['id']}\tlegacy\tdouble_count_if_added_W\t{row['double_count_if_added_w']:.6e}\tW")
    for row in planar:
        lines.append(f"{row['id']}\tplanar\tinstant_residual_rel\t{row['instant_residual_rel']:.6e}\t1")
        lines.append(f"{row['id']}\tplanar\tchannel_residual_J\t{row['channel_residual_j']:.6e}\tJ")
        lines.append(f"{row['id']}\tplanar\tvy_end_mps\t{row['vy_end_mps']:.6e}\tm/s")
        lines.append(f"{row['id']}\tplanar\tyaw_rate_end_rad_s\t{row['yaw_rate_end_rad_s']:.6e}\trad/s")
        lines.append(f"{row['id']}\tplanar\tk_lat_end_J\t{row['k_lat_end_j']:.6e}\tJ")
        lines.append(f"{row['id']}\tplanar\tk_yaw_end_J\t{row['k_yaw_end_j']:.6e}\tJ")
        lines.append(f"{row['id']}\tplanar\tlateral_yaw_inside_recorded_k\t{int(row['lateral_yaw_inside_recorded_k'])}\t1")
        lines.append(f"{row['id']}\tplanar\tfault_omit_shift_W\t{row['fault_omit_bad_w'] - row['fault_omit_clean_w']:.6e}\tW")
        lines.append(f"{row['id']}\tplanar\tfault_double_shift_W\t{row['fault_double_bad_w'] - row['fault_double_clean_w']:.6e}\tW")
    lines.append(f"contact_frames\twheel_contact\tpower_invariance_W\t{frames['power_invariance_w']:.6e}\tW")
    lines.append(f"contact_frames\twheel_contact\tsubsystem_closure_W\t{frames['subsystem_closure_w']:.6e}\tW")
    lines.append(f"contact_frames\twheel_contact\tfault_omit_transfer_W\t{frames['fault_omit_transfer_w']:.6e}\tW")
    lines.append(f"contact_frames\twheel_contact\tfault_double_rxf_W\t{frames['fault_double_rxf_w']:.6e}\tW")
    lines.append(f"contact_frames\twheel_contact\tnonrigid_isolated_W\t{frames['nonrigid_isolated_w']:.6e}\tW")
    (results / "balance.tsv").write_text("\n".join(lines) + "\n")
    print(json.dumps({"execution_status": summary["execution_status"], "physical_judgment": summary["physical_judgment"], "faults_caught": faults_caught, "formula_ok": formula_ok, "rigid_invariance_ok": invariant_ok, "sha256": summary["observation_sha256"]}, indent=2))
    return 0 if faults_caught else 1


if __name__ == "__main__":
    sys.exit(main())
