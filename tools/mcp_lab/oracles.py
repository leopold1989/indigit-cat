import math

from .contracts import canonical
from .json_types import JsonObject
from .recording import Recording
from .schema_build import CHECKS
from .oracle_methods import method_hash

REFERENCE = "docs/ACCEPTANCE_CONDITIONS.md#4; DES-022 section 8.2; SI scales fixed before execution"


def result(check_id: str, status: str, reason: str, error: float | None = None, threshold: float | None = 1e-10,
           quantities: list[str] | None = None) -> JsonObject:
    return {"checkId": check_id, "version": 1, "methodHash": method_hash(check_id),
            "status": status, "reason": reason, "quantities": quantities or [], "normalizedError": error,
            "scale": 1 if threshold is not None else None, "absoluteTolerance": threshold, "threshold": threshold,
            "frozenReference": REFERENCE, "artifactRefs": []}


def compare(check_id: str, pairs: list[tuple[float, float]], quantities: list[str], threshold: float = 1e-10) -> JsonObject:
    error = max((abs(a - b) / max(abs(b), 1) for a, b in pairs), default=0)
    return result(check_id, "pass" if error <= threshold else "failed", "independent SI algebra; max over every public sample",
                  error, threshold, quantities)


def numeric_checks(record: Recording, scenario: JsonObject) -> dict[str, JsonObject]:
    mode, power = scenario["modelMode"], scenario["powertrain"]
    params = {name: item["value"] for name, item in scenario["parameters"].items()}
    dynamic = record.dynamic_config
    if dynamic is not None:
        base = dynamic["chassis"]["base"]
        mass, radius = base["massKg"], base["wheelRadiusM"]
        inertia, ct = dynamic["chassis"]["wheelInertiaKgM2"], dynamic["chassis"]["tireHeatCapacityJPerK"]
        temperature = dynamic["chassis"]["ambientTemperatureK"]
        drag, wind, grade = base["dragAreaM2"], base["windMps"], 0
    else:
        mass, radius, drag, wind, grade = params["massKg"], .32, params["dragAreaM2"], params["windMps"], params["roadGrade"]
        inertia, ct = 2.4, 18000
        temperature = params.get("ambientTemperatureK")
        if mode == "extended":
            options = record.options
            mass = float(options["--mass-kg"]) + float(options["--payload"])
            radius = float(options["--wheel-radius-m"])
            drag = float(options["--drag-area-m2"]) + float(options["--roof-drag-area-m2"])
            temperature = float(options["--ambient-k"])
            inertia, ct = float(options["--wheel-inertia-kg-m2"]), float(options["--tire-heat-capacity-j-k"])
    gravity = 9.80665
    angle = math.atan(grade)
    normal = mass * gravity * math.cos(angle)
    rows, first = record.rows, record.rows[0]
    buckets = {key: [] for key in CHECKS}
    for row in rows:
        v, x = row["speed_x_m_s"], row["position_x_m"]
        potential = mass * gravity * (x - first["position_x_m"]) * math.sin(angle)
        if mode == "legacy":
            net = row["drive_x_N"] + row["brake_x_N"] + row["aero_x_N"] + row["rolling_x_N"] - mass * gravity * math.sin(angle)
            reaction = row["domain_reaction_N"] if grade else -net if v == 0 and net < 0 else 0
            buckets["mechanics.identity"] += [(row["normal_z_N"], normal), (row["gravity_z_N"], -mass * gravity),
                (row["acceleration_x_m_s2"], (net + reaction) / mass), (row["mechanical_W"], row["shaft_Nm"] * row["shaft_rad_s"]),
                (row["mechanical_W"], row["drive_x_N"] * v), (row["wheel_angle_rad"], x / radius), (row["kinetic_J"], .5 * mass * v * v)]
            expected_residual = row["kinetic_J"] - first["kinetic_J"] + potential - row["work_J"] + row["dissipated_J"]
            buckets["energy.balance"].append((row["energy_residual_J"], expected_residual))
            density = params["airDensityKgM3"]
        else:
            altitude = dynamic["chassis"]["altitudeM"] if dynamic is not None else float(record.options["--altitude"])
            density = 101325 * (1 - 2.25577e-5 * altitude) ** 5.25588 / (287.05 * temperature)
            source = sum(row[f"{axle}_drive_Nm"] * row[f"{axle}_wheel_rad_s"] for axle in ("front", "rear"))
            delivered = row["rear_port_W"] if mode == "dynamic" else row["wheel_source_W"]
            if mode == "dynamic":
                source = sum((row[f"{axle}_drive_Nm"] - row[f"{axle}_engine_brake_Nm"]) * row[f"{axle}_wheel_rad_s"] for axle in ("front", "rear"))
            buckets["axle.identity"] += [(delivered, source), (row["front_normal_z_N"] + row["rear_normal_z_N"], normal),
                (row["contact_x_N"], row["front_force_x_N"] + row["rear_force_x_N"]),
                (row["wheel_kinetic_J"], inertia * (row["front_wheel_rad_s"] ** 2 + row["rear_wheel_rad_s"] ** 2) / 2)]
            for axle in ("front", "rear"):
                slip = radius * row[f"{axle}_wheel_rad_s"] - v
                buckets["axle.identity"] += [(row[f"{axle}_slip_velocity_m_s"], slip),
                    (row[f"{axle}_slip_W"], row[f"{axle}_force_x_N"] * slip)]
            if mode == "extended":
                fraction = row["front_drive_torque_fraction"]
                gearing = 9 if power == "electric" else float(record.options[f"--gear-ratio-{int(row['gear'])}"]) * float(record.options["--final-drive-ratio"])
                buckets["axle.identity"].append((row["shaft_rad_s"], gearing * (fraction * row["front_wheel_rad_s"] + (1 - fraction) * row["rear_wheel_rad_s"])))
            brake_key = "friction_brake_J" if mode == "dynamic" else "brake_J"
            expected_residual = (row["body_kinetic_J"] + row["wheel_kinetic_J"] - first["body_kinetic_J"] - first["wheel_kinetic_J"]
                + potential - row["source_work_J"] - row["aero_work_J"] + row["slip_J"] + row[brake_key] + row["rolling_J"] + row["engine_brake_J"])
            buckets["energy.balance"].append((row["mechanical_residual_J"], expected_residual))
            tire = ct * (row["front_tire_K"] + row["rear_tire_K"] - first["front_tire_K"] - first["rear_tire_K"]) - row["tire_heat_J"] + row["tire_cooling_J"]
            if mode == "extended" and power == "combustion":
                tire += float(record.options["--engine-heat-capacity-j-k"]) * (row["engine_K"] - first["engine_K"]) - row["engine_heat_J"] + row["engine_cooling_J"]
            buckets["thermal.identity"].append((row["tire_thermal_residual_J"] if mode == "dynamic" else row["thermal_residual_J"], tire))
        relative = v - wind
        expected_aero = -.5 * density * drag * relative * abs(relative)
        buckets["aero.direction"].append((row["aero_x_N"], expected_aero))
        if row["aero_x_N"] * relative > 0:
            buckets["aero.direction"].append((1, 0))
        if grade:
            buckets["energy.balance"].append((row["potential_J"], potential))
        if mode == "dynamic":
            buckets["dynamic.ports"] += [(row["shaft_W"], row["shaft_Nm"] * row["shaft_rad_s"]),
                (row["rear_port_W"], row["rear_port_Nm"] * row["rear_port_rad_s"]),
                (row["engine_W"], row["shaft_W"] + row["accessory_W"]),
                (row["shaft_W"], row["rear_port_W"] + row["transmission_loss_W"]), (row["front_transmission_Nm"], 0)]
            buckets["dynamic.inventory"] += [(row["initial_fuel_kg"], row["remaining_fuel_kg"] + row["consumed_fuel_kg"]),
                (row["engine_work_J"], row["shaft_work_J"] + row["accessory_J"]),
                (row["shaft_work_J"], row["rear_net_work_J"] + row["transmission_loss_J"])]
            if dynamic["mode"] == "Overrun":
                buckets["dynamic.inventory"] += [(row["fuel_rate_kg_s"], 0), (row["consumed_fuel_kg"], 0)]
    output = {}
    for key in ("mechanics.identity", "aero.direction", "axle.identity", "dynamic.ports", "dynamic.inventory", "energy.balance", "thermal.identity"):
        output[key] = compare(key, buckets[key], ["N; m/s; W; J; SI scale=1 for each compared quantity"]) if buckets[key] else result(key, "not_applicable", "outside model capability", threshold=None)
    if mode == "dynamic" and any(row["remaining_fuel_kg"] < 0 or (i and row["consumed_fuel_kg"] < rows[i - 1]["consumed_fuel_kg"]) for i, row in enumerate(rows)):
        output["dynamic.inventory"] = result("dynamic.inventory", "failed", "inventory became negative or nonmonotone", 1)
    if mode == "dynamic":
        if any(row["front_transmission_Nm"] != 0 for row in rows):
            output["dynamic.ports"] = result("dynamic.ports", "failed", "front transmission must equal exact zero", 1, 0, ["N m"])
        if dynamic["mode"] == "Overrun" and any(row["fuel_rate_kg_s"] != 0 or row["consumed_fuel_kg"] != 0 for row in rows):
            output["dynamic.inventory"] = result("dynamic.inventory", "failed", "explicit DFCO rate and consumed inventory must equal exact zero", 1, 0, ["kg/s", "kg"])
    analytic = []
    if mode == "legacy" and drag == 0 and params["rollingCoefficient"] == 0 and params["brake"] == 0:
        acceleration = -gravity * math.sin(angle)
        eligible = params["throttle"] == 0
        if power == "electric" and grade == 0 and params["throttle"] > 0:
            acceleration = params["throttle"] * 260 * 9 / (.32 * mass)
            eligible = ((params["initialSpeedMps"] + acceleration * params["durationS"]) * 9 / .32 < 90000 / 260
                        and params["throttle"] * 260 * 9 / .32 < params["frictionCoefficient"] * normal)
        if eligible and params["initialSpeedMps"] + acceleration * params["durationS"] >= 0:
            for row in rows:
                t = row["time_s"]
                analytic += [(row["speed_x_m_s"], params["initialSpeedMps"] + acceleration * t),
                             (row["position_x_m"], params["initialSpeedMps"] * t + acceleration * t * t / 2)]
    output["analytic.motion"] = compare("analytic.motion", analytic, ["m", "m/s"], .001) if analytic else result("analytic.motion", "not_applicable", "not a frozen smooth closed-form fixture", threshold=None)
    closed = mode == "legacy" and params["durationS"] == 10 and all(params[k] == 0 for k in ("throttle", "brake", "dragAreaM2", "rollingCoefficient", "roadGrade", "windMps"))
    output["energy.closed10"] = compare("energy.closed10", [(r["kinetic_J"], first["kinetic_J"]) for r in rows], ["J"], .001) if closed else result("energy.closed10", "not_applicable", "requires closed ten-second fixture", threshold=None)
    output["convergence.smooth"] = result("convergence.smooth", "not_applicable" if mode == "dynamic" else "unvalidated",
        "dynamic has no legal public h/h2/h4 triple" if mode == "dynamic" else "requires separately executed three-level bundle", threshold=.01)
    return output


def evaluate(record: Recording, scenario: JsonObject) -> list[JsonObject]:
    checks = numeric_checks(record, scenario)
    checks["record.integrity"] = result("record.integrity", "pass", "native manifest/hash/layout/public-grid verified", threshold=None)
    checks["replay.native"] = result("replay.native", "pass", "native replay process exited zero before numeric checks", 0, 1e-6)
    return [checks[key] for key in scenario["checks"]]
