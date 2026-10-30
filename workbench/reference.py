"""Independent standard-library reference for the assumed REQ-059 teaching model.

Usage: python reference.py < envelope.json.  Stdout is one JSON verdict; malformed
or inconsistent records are rejected with exit 0.  Agreement is an engineering
reproduction check, not calibration, real-vehicle accuracy or independent review.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import sys
from functools import lru_cache

MODEL = "generic-awd-1.0.0"
SOLVER = "rk4-fixed-1.0.0"
FORMAT = "three-workbench-envelope-1"
SCHEMA = "three-workbench-record-1"
FRAME = "RH_X_FORWARD_Y_LEFT_Z_UP"
G = 9.80665
REFERENCE_TOLERANCE = 1e-8
ENERGY_TOLERANCE = 2e-5
MAX_INPUT_BYTES = 30_000_000
UNITS = {
    "t": "s", "x": "m", "v": "m/s", "acceleration": "m/s^2",
    "driveForce": "N", "contactForce": "N", "drag": "N", "downforce": "N",
    "rollingForce": "N", "gradeForce": "N", "normalForce": "N",
    "gripLimit": "N", "wheelPower": "W", "sourcePower": "W",
    "driveEnergy": "J", "dragEnergy": "J", "rollingEnergy": "J",
    "gradeEnergy": "J", "energyResidual": "J", "holdForce": "N",
    "airSpeed": "m/s",
}
STATE_KEYS = ("x", "v", "driveEnergy", "dragEnergy", "rollingEnergy", "gradeEnergy")
CONFIG_RANGES = {
    "duration": (1, 120), "dt": (.001, .02), "sampleDt": (.02, .2),
    "initialSpeed": (0, 50), "density": (.8, 1.5), "headwind": (0, 30),
    "grade": (-.15, .15),
}
VEHICLE_RANGES = {
    "mass": (600, 3000), "wheelInertia": (0, 30), "wheelRadius": (.2, .5),
    "torque": (0, 1000), "power": (0, 500000), "ratio": (2, 15),
    "efficiency": (.5, 1), "friction": (.2, 1.4), "rolling": (0, .04),
    "cd": (0, .8), "frontalArea": (1, 4),
}


def exact_keys(value, expected, path):
    if type(value) is not dict or set(value) != set(expected):
        raise ValueError(f"{path}: missing or unknown fields")


def comparison_scale(sample, key):
    # A residual is a cancellation of large energy terms, not its own scale.
    # Local checks use recorded work terms; full replay uses independently
    # integrated work terms. Both include coastdown, with no input scale field.
    if key == "energyResidual":
        return max(1., *(abs(sample[k]) for k in
                         ("driveEnergy", "dragEnergy", "rollingEnergy", "gradeEnergy")))
    return max(1., abs(sample[key]))


def finite_number(value, path):
    # bool is an int subclass in Python, but is not a JSON number.
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{path}: expected a finite number (not boolean)")


def numeric_range(value, limits, path):
    finite_number(value, path)
    if not limits[0] <= value <= limits[1]:
        raise ValueError(f"{path}: outside [{limits[0]}, {limits[1]}]")


def validate_config(c):
    exact_keys(c, (*CONFIG_RANGES, "A", "B"), "config")
    for key, limits in CONFIG_RANGES.items():
        numeric_range(c[key], limits, f"config.{key}")
    for ratio, name in ((c["sampleDt"] / c["dt"], "sampleDt/dt"),
                        (c["duration"] / c["sampleDt"], "duration/sampleDt")):
        if abs(ratio - math.floor(ratio + .5)) > 1e-9:
            raise ValueError(f"config: {name} must be an integer")
    for label in ("A", "B"):
        p = c[label]
        exact_keys(p, (*VEHICLE_RANGES, "rear", "side"), label)
        for key, limits in VEHICLE_RANGES.items():
            numeric_range(p[key], limits, f"{label}.{key}")
        for name in ("rear", "side"):
            w = p[name]
            path = f"{label}.{name}"
            exact_keys(w, ("enabled", "area", "span", "angleDeg"), path)
            if type(w["enabled"]) is not bool:
                raise ValueError(f"{path}.enabled: expected boolean")
            numeric_range(w["area"], (.02, 1 if name == "rear" else .3), path + ".area")
            numeric_range(w["span"], (.5, 2) if name == "rear" else (.2, 1), path + ".span")
            numeric_range(w["angleDeg"], (0, 12), path + ".angleDeg")
            if not 1 <= w["span"] * w["span"] / w["area"] <= 16:
                raise ValueError(f"{path}: aspect ratio outside [1, 16]")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(token):
    raise ValueError(f"nonstandard JSON number: {token}")


def _parse_number(token):
    number = float(token)  # JavaScript JSON numbers are binary64, including integers.
    if not math.isfinite(number):
        raise ValueError(f"nonfinite JSON number: {token[:60]}")
    return number


def strict_loads(text):
    return json.loads(text, object_pairs_hook=_unique_object,
                      parse_int=_parse_number, parse_float=_parse_number,
                      parse_constant=_invalid_constant)


@lru_cache(maxsize=16384)
def js_number(value):
    """Binary64 shortest-roundtrip digits, with ECMAScript display thresholds.

    Python repr and ECMAScript choose shortest round-tripping decimal digits,
    nearest to the binary64 value (ties to even). Their notation rules differ:
    JS uses fixed notation for 1e-6 <= abs(x) < 1e21, no trailing '.0', and no
    leading zero in exponents. Never use default json.dumps for config hashes.
    """
    finite_number(value, "canonical number")
    value = float(value)
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    mantissa, _, exponent = repr(abs(value)).lower().partition("e")
    left, _, right = mantissa.partition(".")
    digits = (left + right).lstrip("0")
    power = int(exponent or "0") - len(right)
    while digits.endswith("0"):
        digits = digits[:-1]
        power += 1
    point = len(digits) + power
    if 0 < point <= 21:
        body = digits[:point] + "." + digits[point:] if point < len(digits) else digits + "0" * (point - len(digits))
    elif -6 < point <= 0:
        body = "0." + "0" * (-point) + digits
    else:
        body = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
        exp = point - 1
        body += "e" + ("+" if exp >= 0 else "-") + str(abs(exp))
    return sign + body


def _js_string(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    # JSON.stringify escapes isolated UTF-16 surrogates; ordinary Unicode stays literal.
    return "".join(f"\\u{ord(ch):04x}" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in encoded)


def canonical(value):
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is str:
        return _js_string(value)
    if type(value) in (int, float):
        return js_number(value)
    if type(value) is list:
        return "[" + ",".join(canonical(item) for item in value) + "]"
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise ValueError("canonical object keys must be strings")
        keys = sorted(value, key=lambda key: key.encode("utf-16-be", "surrogatepass"))
        return "{" + ",".join(_js_string(key) + ":" + canonical(value[key]) for key in keys) + "}"
    raise ValueError("unsupported JSON value")


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def vehicle_mass(p):
    mass = p["mass"]
    for name, count in (("rear", 1), ("side", 2)):
        wing = p[name]
        if wing["enabled"]:
            mass += count * (wing["area"] * 5 + 1.5)
    return mass


def initial_state(c):
    return dict(x=0., v=c["initialSpeed"], driveEnergy=0., dragEnergy=0.,
                rollingEnergy=0., gradeEnergy=0.)


def evaluate(c, p, state, time):
    """SI, body X forward, Z up. Rolling resistance is a body equivalent force.

    Wings affect total mass, body drag, total normal force and AWD grip. They do
    not produce an axle-load/roll/pitch solution in this reduced model.
    """
    mass = vehicle_mass(p)
    inertia_mass = p["wheelInertia"] / (p["wheelRadius"] * p["wheelRadius"])
    effective_mass = mass + inertia_mass
    speed = max(0., state["v"])
    air_speed = speed + c["headwind"]
    dynamic_pressure = .5 * c["density"] * air_speed * air_speed
    drag = dynamic_pressure * p["cd"] * p["frontalArea"]
    downforce = 0.
    for name, count in (("rear", 1), ("side", 2)):
        wing = p[name]
        if wing["enabled"]:
            aspect = wing["span"] * wing["span"] / wing["area"]
            lift_coefficient = 2 * math.pi * (wing["angleDeg"] * math.pi / 180) / (1 + 2 / (.82 * aspect))
            drag_coefficient = .018 + lift_coefficient * lift_coefficient / (math.pi * .82 * aspect)
            drag += count * dynamic_pressure * wing["area"] * drag_coefficient
            downforce += count * dynamic_pressure * wing["area"] * lift_coefficient
    angle = math.atan(c["grade"])
    normal = mass * G * math.cos(angle) + downforce
    rolling = p["rolling"] * normal
    grade_force = mass * G * math.sin(angle)
    resistance = drag + rolling + grade_force
    torque_force = p["torque"] * p["ratio"] * p["efficiency"] / p["wheelRadius"]
    power_force = p["power"] * p["efficiency"] / speed if speed > 1e-10 else torque_force
    command = 0. if p["power"] == 0 else min(torque_force, power_force)
    grip = p["friction"] * normal
    drive = command
    acceleration = (command - resistance) / effective_mass
    contact = command - inertia_mass * acceleration
    hold = 0.
    if contact > grip:
        acceleration = (grip - resistance) / mass
        drive = grip + inertia_mass * acceleration
        contact = grip
    if drive < -1e-8 or contact < -grip - 1e-8:
        raise ValueError("outside no-slip traction domain: negative drive or reverse grip")
    if speed <= 1e-10 and acceleration < 0:
        hold = resistance - drive
        acceleration = 0.
        contact = resistance
        if contact > grip + 1e-8:
            raise ValueError("parking constraint exceeds total tire grip")
    wheel_power = drive * speed
    kinetic_change = .5 * effective_mass * (speed * speed - c["initialSpeed"] * c["initialSpeed"])
    residual = state["driveEnergy"] - state["dragEnergy"] - state["rollingEnergy"] - state["gradeEnergy"] - kinetic_change
    return dict(state, v=speed, t=time, acceleration=acceleration, driveForce=drive,
                contactForce=contact, drag=drag, downforce=downforce,
                rollingForce=rolling, gradeForce=grade_force, normalForce=normal,
                gripLimit=grip, wheelPower=wheel_power,
                sourcePower=wheel_power / p["efficiency"], energyResidual=residual,
                holdForce=hold, airSpeed=air_speed)


def _derivative(c, p, state):
    force = evaluate(c, p, state, 0.)
    return (force["v"], force["acceleration"], force["wheelPower"],
            force["drag"] * force["v"], force["rollingForce"] * force["v"],
            force["gradeForce"] * force["v"])


def step(c, p, state):
    h = c["dt"]

    def offset(derivative, scale):
        return {key: state[key] + value * scale for key, value in zip(STATE_KEYS, derivative)}

    first = _derivative(c, p, state)
    second = _derivative(c, p, offset(first, h / 2))
    third = _derivative(c, p, offset(second, h / 2))
    fourth = _derivative(c, p, offset(third, h))
    result = {
        key: state[key] + h * (a + 2 * b + 2 * d + e) / 6
        for key, a, b, d, e in zip(STATE_KEYS, first, second, third, fourth)
    }
    if not all(math.isfinite(value) for value in result.values()):
        raise ValueError("integration produced nonfinite state")
    if result["v"] < -1e-8:
        raise ValueError("integration crossed stop event; reverse/stop dynamics are unsupported")
    if result["v"] > 100:
        raise ValueError("speed exceeds 100 m/s teaching-model domain")
    return result


def inspect_envelope(value):
    checks = []
    phase = "envelope"
    maximum_error = 0.

    def passed(code, detail):
        checks.append(dict(code=code, passed=True, detail=detail))

    try:
        outer_keys = ("format", "payloadJson", "sha256")
        if type(value) is dict and "review" in value:
            outer_keys += ("review",)
        exact_keys(value, outer_keys, "envelope")
        if value["format"] != FORMAT or type(value["payloadJson"]) is not str:
            raise ValueError("unsupported envelope format or payloadJson type")
        payload_json = value["payloadJson"]
        if len(payload_json) > 25_000_000:
            raise ValueError("payload exceeds 25 MB character limit")
        if type(value["sha256"]) is not str or sha256(payload_json) != value["sha256"]:
            raise ValueError("payload UTF-8 SHA-256 mismatch")
        payload = strict_loads(payload_json)
        if canonical(payload) != payload_json:
            raise ValueError("payloadJson is not canonical ECMAScript JSON")
        passed(phase, "Canonical JSON and payload SHA-256 match; historical review is not trusted")

        phase = "identity"
        exact_keys(payload, ("schema", "model", "solver", "runId", "createdAt",
                            "configHash", "config", "inputProvenance", "outputProvenance",
                            "scientificStatus", "frame", "units", "completion", "samples"), "payload")
        identities = dict(schema=SCHEMA, model=MODEL, solver=SOLVER, frame=FRAME,
                          inputProvenance="assumed", outputProvenance="estimated",
                          scientificStatus="unvalidated")
        for key, expected in identities.items():
            if type(payload[key]) is not str or payload[key] != expected:
                raise ValueError(f"{key}: unsupported identity/provenance (expected {expected})")
        if type(payload["runId"]) is not str or re.fullmatch(r"[a-zA-Z0-9-]{8,80}", payload["runId"]) is None:
            raise ValueError("runId: expected 8-80 ASCII letters, digits or hyphens")
        timestamp = payload["createdAt"]
        if type(timestamp) is not str:
            raise ValueError("createdAt: expected ISO timestamp with timezone")
        try:
            parsed_date = dt.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("createdAt: invalid ISO timestamp") from exc
        if parsed_date.tzinfo is None:
            raise ValueError("createdAt: timezone is required")
        if type(payload["units"]) is not dict or payload["units"] != UNITS:
            raise ValueError("units: exact SI unit contract is required")
        if payload["completion"] not in ("completed", "cancelled"):
            raise ValueError("completion: expected completed or cancelled")
        passed(phase, "Current schema/model/solver, SI frame/units and assumed/unvalidated provenance match")

        phase = "configuration"
        c = payload["config"]
        validate_config(c)
        if type(payload["configHash"]) is not str or sha256(canonical(c)) != payload["configHash"]:
            raise ValueError("configuration canonical SHA-256 mismatch")
        passed(phase, "Frozen configuration ranges, integer time grid and canonical SHA-256 match")

        phase = "samples"
        samples = payload["samples"]
        expected = math.floor(c["duration"] / c["sampleDt"] + .5) + 1
        if type(samples) is not list or not 1 <= len(samples) <= expected:
            raise ValueError("samples: missing or excess complete A/B samples")
        if (payload["completion"] == "completed" and len(samples) != expected
                or payload["completion"] == "cancelled" and len(samples) >= expected):
            raise ValueError("sample count is inconsistent with completion state")
        max_energy = 0.
        for index, pair in enumerate(samples):
            exact_keys(pair, ("A", "B"), f"samples[{index}]")
            for label in ("A", "B"):
                sample = pair[label]
                path = f"samples[{index}].{label}"
                exact_keys(sample, UNITS, path)
                for key, number in sample.items():
                    finite_number(number, f"{path}.{key}")
                if abs(sample["t"] - index * c["sampleDt"]) > 1e-10:
                    raise ValueError(f"{path}.t: duplicate, missing or off-grid sample time")
                if not 0 <= sample["v"] <= 100 or sample["x"] < 0:
                    raise ValueError(f"{path}: speed/distance outside forward-motion domain")
                if index == 0 and any(sample[key] != number for key, number in initial_state(c).items()):
                    raise ValueError(f"{path}: frozen initial state mismatch")
                local = evaluate(c, c[label], sample, sample["t"])
                for key in UNITS:
                    error = abs(sample[key] - local[key]) / comparison_scale(local, key)
                    if error > REFERENCE_TOLERANCE:
                        raise ValueError(f"{path}.{key}: local force/power/energy mismatch ({error:.6g})")
                max_energy = max(max_energy, abs(sample["energyResidual"]) /
                                 max(1., sample["driveEnergy"], abs(sample["gradeEnergy"])))
        if max_energy > ENERGY_TOLERANCE:
            raise ValueError(f"normalized energy residual {max_energy:.6g} exceeds {ENERGY_TOLERANCE}")
        passed(phase, f"{len(samples)} complete paired samples pass time, finite-value and force/energy checks; energy residual {max_energy:.6g}")

        phase = "reference"
        states = {label: initial_state(c) for label in ("A", "B")}
        substeps = math.floor(c["sampleDt"] / c["dt"] + .5)
        for index, pair in enumerate(samples):
            for label in ("A", "B"):
                expected_sample = evaluate(c, c[label], states[label], index * c["sampleDt"])
                for key in UNITS:
                    error = abs(pair[label][key] - expected_sample[key]) / comparison_scale(expected_sample, key)
                    maximum_error = max(maximum_error, error)
                    if error > REFERENCE_TOLERANCE:
                        raise ValueError(f"samples[{index}].{label}.{key}: independent RK4 mismatch {error:.6g} > {REFERENCE_TOLERANCE}")
            if index + 1 < len(samples):
                for _ in range(substeps):
                    for label in ("A", "B"):
                        states[label] = step(c, c[label], states[label])
        passed(phase, f"Independent Python RK4 recomputed every frozen substep; maximum normalized error {maximum_error:.6g} <= {REFERENCE_TOLERANCE}")
        status = "accepted" if payload["completion"] == "completed" else "quarantined"
        passed("completion", "Complete engineering record; scientific status remains unvalidated" if status == "accepted"
               else "Cancelled complete prefix retained in quarantine; not a completed experiment")
        return dict(status=status, checks=checks, maxReferenceError=maximum_error)
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError) as exc:
        checks.append(dict(code=phase, passed=False, detail=str(exc)))
        result = dict(status="rejected", checks=checks)
        if phase == "reference":
            result["maxReferenceError"] = maximum_error
        return result


def inspect_text(text):
    try:
        return inspect_envelope(strict_loads(text))
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError) as exc:
        return dict(status="rejected", checks=[dict(code="json", passed=False, detail=str(exc))])


def main():
    try:
        data = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        if len(data) > MAX_INPUT_BYTES:
            raise ValueError("input exceeds 30 MB transport limit")
        verdict = inspect_text(data.decode("utf-8"))
    except (ValueError, UnicodeError) as exc:
        verdict = dict(status="rejected", checks=[dict(code="json", passed=False, detail=str(exc))])
    sys.stdout.write(json.dumps(verdict, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
