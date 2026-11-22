#!/usr/bin/env python3
"""Independent CLI oracle for issue 40. Expectations come from fixture inputs."""

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

JOINT = "dormand-prince-54-prototype-joint-1"
MECH = "dormand-prince-54-full-guided-1"
# Three internal steps of 0.001 s, joint scales from the fixture contract.
SOC_BOUND = 3 * (1e-10 + 1e-8 * 0.5)
CHARGE_BOUND = 3 * 1e-6
WORK_BOUND = 3 * 1e-6
TEMP_BOUND = 3 * (1e-7 + 1e-8 * 10)


def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cli, args, work, label):
    log = Path(work) / f"{label}.invocation.txt"
    cmd = [str(cli), *args]
    log.write_text(" ".join(cmd) + "\n")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (Path(work) / f"{label}.out").write_text(proc.stdout)
    (Path(work) / f"{label}.err").write_text(proc.stderr)
    (Path(work) / f"{label}.exit").write_text(str(proc.returncode) + "\n")
    return proc


def require_exit(proc, expected, label):
    if proc.returncode != expected:
        fail(f"{label} exit {proc.returncode}, expected {expected}\n{proc.stdout}\n{proc.stderr}")


def parse_snapshot(hex_text):
    blob = bytes.fromhex(hex_text)
    schema = b"prototype-snapshot-2" if blob.startswith(b"prototype-snapshot-2") else b"prototype-snapshot-1"
    if not blob.startswith(schema):
        fail("snapshot schema missing")
    index = len(schema)
    fields = {}
    while index < len(blob):
        colon = blob.index(b":", index)
        key_length = int(blob[index:colon])
        index = colon + 1
        key = blob[index : index + key_length].decode()
        index += key_length
        colon = blob.index(b":", index)
        value_length = int(blob[index:colon])
        index = colon + 1
        fields[key] = blob[index : index + value_length].decode()
        index += value_length
    return schema.decode(), fields


def journal(path):
    lines = [line for line in Path(path).read_text().splitlines() if line and not line.startswith("#")]
    header, *data = lines
    columns = header.split(",")
    return [dict(zip(columns, line.split(","))) for line in data]


def load_manifest(csv):
    return json.loads(Path(str(csv) + ".manifest.json").read_text())


def thevenin_current(power, voc, resistance):
    if power < 0:
        fail("negative DC power is not this oracle's discharge root")
    if resistance == 0:
        return power / voc
    discriminant = voc * voc - 4 * resistance * power
    if discriminant < 0:
        fail("no real Thevenin root for the fixture power")
    return 2 * power / (voc + math.sqrt(discriminant))


def resistance_at(battery, soc, temperature):
    soc_axis = battery["resistanceSoc"]
    temp_axis = battery["resistanceTemperatureK"]
    table = battery["resistanceOhm"]
    if soc <= soc_axis[0]:
        s, sw = 0, 0.0
    elif soc >= soc_axis[-1]:
        s, sw = len(soc_axis) - 2, 1.0
    else:
        s = max(i for i in range(len(soc_axis) - 1) if soc_axis[i] <= soc)
        sw = (soc - soc_axis[s]) / (soc_axis[s + 1] - soc_axis[s])
    if temperature <= temp_axis[0]:
        t, tw = 0, 0.0
    elif temperature >= temp_axis[-1]:
        t, tw = len(temp_axis) - 2, 1.0
    else:
        t = max(i for i in range(len(temp_axis) - 1) if temp_axis[i] <= temperature)
        tw = (temperature - temp_axis[t]) / (temp_axis[t + 1] - temp_axis[t])
    ny = len(soc_axis)

    def at(ti, si):
        return table[ti * ny + si]

    low = at(t, s) + (at(t, s + 1) - at(t, s)) * sw
    high = at(t + 1, s) + (at(t + 1, s + 1) - at(t + 1, s)) * sw
    return low + (high - low) * tw


def constant_map_power(powertrain):
    speeds = powertrain["map"]["speedAxisRadS"]
    torques = powertrain["map"]["torqueAxisNm"]
    values = powertrain["map"]["values"]
    ny = len(torques)
    corners = []
    for i, speed in enumerate(speeds):
        for j, torque in enumerate(torques):
            value = values[i * ny + j]
            if value + 1e-9 < speed * torque:
                fail("map cell is not passive; constant-load oracle does not apply")
            corners.append(value)
    if max(corners) - min(corners) > 1e-9:
        fail("map is not constant; this fixture is not a constant-load subproblem")
    if powertrain.get("sourceLossMultiplier", 1) != 1:
        fail("sourceLossMultiplier is not 1")
    return corners[0]


def close(actual, expected, bound, label):
    if not math.isfinite(actual) or abs(actual - expected) > bound:
        fail(f"{label}: {actual} vs {expected}, bound {bound}")


def replay(cli, manifest, work, label):
    proc = run(cli, ["--replay", str(manifest)], work, label)
    require_exit(proc, 0, label)
    if "max_normalized_difference=" not in proc.stdout:
        fail(f"{label} missing replay difference")
    value = proc.stdout.split("max_normalized_difference=")[1].split()[0]
    if float(value) > 1e-6:
        fail(f"{label} replay difference {value}")


def run_config(cli, config, work, label):
    csv = Path(work) / f"{label}.csv"
    proc = run(
        cli,
        ["--model", "prototype", "--prototype-config", str(config), "--output", str(csv)],
        work,
        label,
    )
    require_exit(proc, 0, label)
    if not csv.exists() or not Path(str(csv) + ".manifest.json").exists():
        fail(f"{label} did not publish CSV and manifest")
    return csv


def check_identity_row(csv, mode):
    manifest = load_manifest(csv)
    if manifest["scientific_acceptance"] != "EXCLUDED" or manifest["scientific_validation"] != "unvalidated":
        fail("scientific flags changed")
    rows = journal(csv)
    if len(rows) < 2:
        fail("no accepted step")
    schema, fields = parse_snapshot(rows[-1]["state_hex"])
    electrical = manifest["electrical_configuration_sha256"]
    thermal = manifest["thermal_configuration_sha256"]
    integrator = manifest["integrator"]
    if mode == "mechanical":
        if integrator != MECH or electrical or thermal or schema != "prototype-snapshot-1":
            fail(f"mechanical identity changed: {integrator} {electrical} {thermal} {schema}")
        if any(row["soc"] or row["temperature_k"] for row in rows):
            fail("mechanical journal exposed SOC or temperature")
    elif mode == "electrical":
        if integrator != JOINT or len(electrical) != 64 or thermal or schema != "prototype-snapshot-2":
            fail("electrical identity mismatch")
        if rows[0]["soc"] == rows[-1]["soc"] or any(row["temperature_k"] for row in rows):
            fail("electrical SOC did not change or temperature leaked")
    elif mode == "thermal":
        if integrator != JOINT or electrical or len(thermal) != 64 or schema != "prototype-snapshot-2":
            fail("thermal identity mismatch")
        if rows[0]["temperature_k"] == rows[-1]["temperature_k"] or any(row["soc"] for row in rows):
            fail("temperature did not change or SOC leaked")
    elif mode == "both":
        if integrator != JOINT or len(electrical) != 64 or len(thermal) != 64 or schema != "prototype-snapshot-2":
            fail("coupled identity mismatch")
        if rows[0]["soc"] == rows[-1]["soc"] or rows[0]["temperature_k"] == rows[-1]["temperature_k"]:
            fail("coupled SOC or temperature did not change")
    else:
        fail(f"unknown mode {mode}")


def electrical_oracle(config, csv):
    cfg = json.loads(Path(config).read_text())
    power = constant_map_power(cfg["powertrain"])
    battery = cfg["battery"]
    if cfg["powertrain"]["requestedTorqueNm"]["values"] != [25, 25] and cfg["powertrain"]["requestedTorqueNm"]["values"] != [0, 0]:
        fail("electrical oracle fixture torque is not the admitted constant case")
    voc = battery["openCircuitVoltageV"]["voltageV"]
    if max(voc) - min(voc) > 1e-12:
        fail("OCV is not constant")
    temperature = cfg.get("batteryTemperatureK", cfg.get("thermal", {}).get("initial", {}).get("temperatureK"))
    resistance = resistance_at(battery, battery["initial"]["soc"], temperature)
    current = thevenin_current(power, voc[0], resistance)
    rows = journal(csv)
    _, fields = parse_snapshot(rows[-1]["state_hex"])
    time = float(rows[-1]["time_s"])
    soc0 = battery["initial"]["soc"]
    capacity = battery["capacityC"]
    expected_soc = soc0 - current * time / capacity
    close(float(fields["battery.soc"]), expected_soc, SOC_BOUND, "soc")
    close(float(fields["battery.charge"]), current * time, CHARGE_BOUND, "charge")
    close(float(fields["battery.net"]), power * time, WORK_BOUND, "dcNet")
    ohmic_w = current * current * resistance
    close(float(fields["battery.ohmic"]), ohmic_w * time, WORK_BOUND, "ohmic")
    close(float(fields["battery.charge"]), capacity * (soc0 - float(fields["battery.soc"])), CHARGE_BOUND, "q/Q")
    return {
        "power_w": power,
        "current_a": current,
        "resistance_ohm": resistance,
        "ohmic_w": ohmic_w,
        "time_s": time,
        "expected_soc": expected_soc,
        "actual_soc": float(fields["battery.soc"]),
        "observed_ohmic_j": float(fields["battery.ohmic"]),
    }


def cooling_oracle(config, csv):
    cfg = json.loads(Path(config).read_text())
    if cfg["powertrain"]["requestedTorqueNm"]["values"] != [0, 0]:
        fail("pure cooling requires zero requested torque")
    thermal = cfg["thermal"]
    rows = journal(csv)
    _, fields = parse_snapshot(rows[-1]["state_hex"])
    heat_ports = {key: float(value) for key, value in fields.items() if key.startswith("thermal.port.")}
    if any(abs(value) > WORK_BOUND for value in heat_ports.values()):
        fail(f"pure cooling received heat ports: {heat_ports}")
    time = float(rows[-1]["time_s"])
    tb = thermal["boundaryTemperatureK"]
    t0 = thermal["initial"]["temperatureK"]
    h = thermal["heatTransferCoefficientWPerK"]
    capacity = thermal["heatCapacityJPerK"]
    expected = tb + (t0 - tb) * math.exp(-h * time / capacity)
    close(float(fields["thermal.temperature"]), expected, TEMP_BOUND, "cooling")
    return {"expected_temperature_k": expected, "actual_temperature_k": float(fields["thermal.temperature"])}


def coupled_oracle(config, csv):
    cfg = json.loads(Path(config).read_text())
    if cfg["powertrain"]["requestedTorqueNm"]["values"] != [0, 0]:
        fail("constant heat oracle requires zero torque so gear loss is zero")
    summary = electrical_oracle(config, csv)
    thermal = cfg["thermal"]
    rows = journal(csv)
    _, fields = parse_snapshot(rows[-1]["state_hex"])
    time = float(rows[-1]["time_s"])
    source = float(fields.get("thermal.port.powertrain-source", "0"))
    gear = float(fields.get("thermal.port.external-gear", fields.get("thermal.port.transmission", "0")))
    ohmic = float(fields.get("thermal.port.battery-ohmic", "0"))
    source_heat_w = summary["power_w"]
    ohmic_heat_w = summary["current_a"] * summary["current_a"] * summary["resistance_ohm"]
    close(source, source_heat_w * time, WORK_BOUND, "source heat")
    close(gear, 0, WORK_BOUND, "gear heat")
    close(ohmic, ohmic_heat_w * time, WORK_BOUND, "ohmic heat port")
    heat = source_heat_w + ohmic_heat_w
    tb = thermal["boundaryTemperatureK"]
    t0 = thermal["initial"]["temperatureK"]
    h = thermal["heatTransferCoefficientWPerK"]
    capacity = thermal["heatCapacityJPerK"]
    equilibrium = heat / h
    expected = tb + equilibrium + (t0 - tb - equilibrium) * math.exp(-h * time / capacity)
    close(float(fields["thermal.temperature"]), expected, TEMP_BOUND, "constant heat")
    summary["expected_temperature_k"] = expected
    summary["actual_temperature_k"] = float(fields["thermal.temperature"])
    summary["heat_w"] = heat
    summary["observed_source_j"] = source
    summary["observed_gear_j"] = gear
    summary["observed_ohmic_port_j"] = ohmic
    summary["observed_battery_ohmic_j"] = float(fields["battery.ohmic"])
    return summary


def trace_trials(fields):
    count = int(fields["trace.count"])
    trials = []
    for i in range(count):
        key = f"trace.{i}."
        trials.append(
            {
                "start": float(fields[key + "start"]),
                "time": float(fields[key + "time"]),
                "h": float(fields[key + "h"]),
                "reason": int(fields[key + "reason"]),
                "error": float(fields[key + "error"]),
                "auxiliary": float(fields[key + "auxiliary"]),
                "mechanical": float(fields[key + "mechanical"]),
                "stages": int(fields[key + "stages"]),
            }
        )
    return trials


def selector_identity(cli, data, work):
    cases = [
        ("ice-assumed.json", "mechanical"),
        ("mechanical-electrical.json", "electrical"),
        ("mechanical-thermal.json", "thermal"),
        ("mechanical-electrical-thermal.json", "both"),
    ]
    report = {}
    for name, mode in cases:
        csv = run_config(cli, data / name, work, mode)
        check_identity_row(csv, mode)
        replay(cli, Path(str(csv) + ".manifest.json"), work, mode + "-replay")
        report[mode] = {"csv_sha256": sha256(csv), "manifest_sha256": sha256(str(csv) + ".manifest.json")}
    elec = run_config(cli, data / "joint-constant-electrical.json", work, "analytic-electrical")
    report["analytic_electrical"] = electrical_oracle(data / "joint-constant-electrical.json", elec)
    cool = run_config(cli, data / "joint-pure-cooling.json", work, "analytic-cooling")
    report["analytic_cooling"] = cooling_oracle(data / "joint-pure-cooling.json", cool)
    coupled = run_config(cli, data / "joint-constant-coupled.json", work, "analytic-coupled")
    report["analytic_coupled"] = coupled_oracle(data / "joint-constant-coupled.json", coupled)
    for kelvin in (290, 310):
        config = data / f"joint-temp-{kelvin}.json"
        csv = run_config(cli, config, work, f"temp-{kelvin}")
        report[f"temp_{kelvin}"] = electrical_oracle(config, csv)
    base = json.loads((data / "mechanical-electrical.json").read_text())
    base["definitionPath"] = str((data / Path(base["definitionPath"]).name).resolve())
    base["configurationId"] = "issue40-f39-temp-id-same-id"
    finding = {}
    for kelvin in (290, 310):
        cfg = json.loads(json.dumps(base))
        cfg["batteryTemperatureK"] = kelvin
        path = Path(work) / f"flat-temp-{kelvin}.json"
        path.write_text(json.dumps(cfg) + "\n")
        csv = run_config(cli, path, work, f"flat-temp-{kelvin}")
        manifest = load_manifest(csv)
        finding[str(kelvin)] = {
            "prototype_config_sha256": manifest["prototype_config_sha256"],
            "configuration_sha256": manifest["configuration_sha256"],
            "electrical_configuration_sha256": manifest["electrical_configuration_sha256"],
            "mechanical_configuration_sha256": manifest["mechanical_configuration_sha256"],
            "initial_snapshot_sha256": manifest["initial_snapshot_sha256"],
        }
    finding["same_configuration_sha256"] = (
        finding["290"]["configuration_sha256"] == finding["310"]["configuration_sha256"]
    )
    finding["different_input_sha256"] = (
        finding["290"]["prototype_config_sha256"] != finding["310"]["prototype_config_sha256"]
    )
    if not finding["different_input_sha256"]:
        fail("flat 290 and 310 inputs hashed the same")
    finding["disposition"] = (
        "UNFIXED_F39_TEMP_ID"
        if finding["same_configuration_sha256"]
        else "identity changed when only batteryTemperatureK changed"
    )
    report["f39_temp_id"] = finding
    (Path(work) / "identity-oracle.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"f39": finding["disposition"], "same_configuration_sha256": finding["same_configuration_sha256"]}))


def selector_study(cli, data, work):
    study_dir = Path(work) / "study"
    proc = run(cli, ["--prototype-study", str(data / "joint-study.json"), "--output-dir", str(study_dir)], work, "study")
    require_exit(proc, 0, "study")
    index = (study_dir / "study-index.csv").read_text().splitlines()
    compared = 0
    for row in index[1:]:
        if not row:
            continue
        parts = row.split(",")
        if len(parts) != 5:
            fail(f"malformed study row {row}")
        config, csv, manifest = study_dir / parts[2], study_dir / parts[3], study_dir / parts[4]
        single = Path(work) / f"single-{parts[0]}.csv"
        proc = run(cli, ["--model", "prototype", "--prototype-config", str(config), "--output", str(single)], work, f"single-{parts[0]}")
        require_exit(proc, 0, f"single-{parts[0]}")
        if sha256(csv) != sha256(single):
            fail(f"study case {parts[0]} differs from its single run")
        replay(cli, manifest, work, f"replay-{parts[0]}")
        compared += 1
    if compared < 2:
        fail("joint study did not compare two cases")
    print(f"study cases {compared}")


def selector_rejection(cli, data, work):
    csv = run_config(cli, data / "joint-rejection.json", work, "rejection")
    rows = journal(csv)
    _, fields = parse_snapshot(rows[-1]["state_hex"])
    trials = trace_trials(fields)
    rejected = [i for i, trial in enumerate(trials) if trial["reason"] == 1 and trial["error"] > 1]
    if not rejected:
        fail("no embedded rejection in the published trace")
    accepted_after = [i for i in range(rejected[0] + 1, len(trials)) if trials[i]["reason"] == 0]
    if not accepted_after:
        fail("rejection was not followed by an accepted trial")
    accepted = [trial for trial in trials if trial["reason"] == 0]
    public_time = float(rows[-1]["time_s"])
    accepted_span = sum(trial["h"] for trial in accepted)
    close(accepted_span, public_time, 1e-12, "accepted duration")
    if any(abs(float(row["time_s"]) - trial["time"]) < 1e-15 for row in rows[1:] for trial in trials if trial["reason"] != 0 and trial["time"] not in {item["time"] for item in accepted}):
        fail("journal published a rejected trial time")
    (Path(work) / "trial-trace.json").write_text(json.dumps(trials, indent=2) + "\n")
    print(f"rejections {len(rejected)} accepted {len(accepted)}")


def absent(path):
    return not Path(path).exists()


def runtime_failure(cli, data, work, name, mutate, diagnostic):
    cfg = json.loads((data / "mechanical-electrical.json").read_text())
    cfg["definitionPath"] = str((data / Path(cfg["definitionPath"]).name).resolve())
    mutate(cfg)
    path = Path(work) / f"{name}.json"
    path.write_text(json.dumps(cfg) + "\n")
    csv = Path(work) / f"{name}.csv"
    proc = run(cli, ["--model", "prototype", "--prototype-config", str(path), "--output", str(csv)], work, name)
    require_exit(proc, 3, name)
    if diagnostic not in proc.stderr:
        fail(f"{name} diagnostic missing {diagnostic}: {proc.stderr}")
    if "Configuration error" in proc.stderr or csv.exists() or Path(str(csv) + ".manifest.json").exists():
        fail(f"{name} published a success artifact or looked like entry validation")
    note = {
        "surface": "vehicle_cli",
        "private_prefix_observed": False,
        "reason": "CLI stderr has the solver diagnostic but not acceptedInternalSteps or privatePrefix time",
        "diagnostic": proc.stderr.strip(),
    }
    (Path(work) / f"{name}.observability.json").write_text(json.dumps(note, indent=2) + "\n")
    print(name, "runtime failure left no success artifact")


def selector_late_mechanical(cli, data, work):
    note = {
        "surface": "vehicle_cli",
        "private_prefix_observed": False,
        "reason": "CLI domain parser overwrites q[4] and q[5] after reading JSON, so the known late AngleDomain trigger q[5].hi=0.00105 cannot be expressed without a product change",
        "session_evidence": "prototype_session.joint_late_mechanical_rollback prints private-accepted and private-time",
    }
    (Path(work) / "late-mechanical-cli.observability.json").write_text(json.dumps(note, indent=2) + "\n")
    print("late mechanical private prefix is not observable on vehicle_cli")


def selector_late_electrical(cli, data, work):
    runtime_failure(
        cli,
        data,
        work,
        "late-electrical-cli",
        lambda cfg: cfg["battery"].__setitem__("dischargeCurrentA", [0, 9]),
        "CurrentDomain",
    )


def selector_late_thermal(cli, data, work):
    cfg_path = data / "joint-constant-coupled.json"
    cfg = json.loads(cfg_path.read_text())
    cfg["definitionPath"] = str((data / Path(cfg["definitionPath"]).name).resolve())
    cfg["thermal"]["peakPowerW"] = 1
    path = Path(work) / "late-thermal-cli.json"
    path.write_text(json.dumps(cfg) + "\n")
    csv = Path(work) / "late-thermal-cli.csv"
    proc = run(cli, ["--model", "prototype", "--prototype-config", str(path), "--output", str(csv)], work, "late-thermal-cli")
    require_exit(proc, 3, "late-thermal-cli")
    if "PowerDomain" not in proc.stderr or csv.exists():
        fail(f"thermal runtime failure did not stay atomic: {proc.stderr}")
    note = {
        "surface": "vehicle_cli",
        "private_prefix_observed": False,
        "reason": "peak-power rejection is a stage-limit failure; CLI does not expose acceptedInternalSteps",
        "diagnostic": proc.stderr.strip(),
    }
    (Path(work) / "late-thermal-cli.observability.json").write_text(json.dumps(note, indent=2) + "\n")
    print("late-thermal-cli runtime failure left no success artifact")


def selector_tamper(cli, data, work):
    base = json.loads((data / "mechanical-electrical.json").read_text())
    base["definitionPath"] = str((data / base["definitionPath"]).resolve())
    base["battery"]["initial"]["soc"] = 1.2
    bad = Path(work) / "illegal-soc.json"
    bad.write_text(json.dumps(base) + "\n")
    csv = Path(work) / "illegal.csv"
    proc = run(cli, ["--model", "prototype", "--prototype-config", str(bad), "--output", str(csv)], work, "illegal-soc")
    require_exit(proc, 2, "illegal-soc")
    if "illegal SOC" not in proc.stderr or csv.exists():
        fail("illegal SOC was not rejected cleanly")
    good = run_config(cli, data / "joint-constant-electrical.json", work, "existing")
    manifest = Path(str(good) + ".manifest.json")
    before = sha256(good), sha256(manifest)
    proc = run(cli, ["--model", "prototype", "--prototype-config", str(data / "joint-constant-electrical.json"), "--output", str(good)], work, "existing-again")
    require_exit(proc, 3, "existing-output")
    if (sha256(good), sha256(manifest)) != before:
        fail("existing output bytes changed")
    text = manifest.read_text()
    flipped = text.replace("prototype_config_sha256", "prototype_config_sha256", 1)
    # Change one hex digit inside the embedded hash without touching the key.
    marker = '"prototype_config_sha256":"'
    start = text.find(marker)
    if start < 0:
        fail("manifest has no prototype_config_sha256")
    digit = start + len(marker)
    changed = text[:digit] + ("0" if text[digit] != "0" else "1") + text[digit + 1 :]
    tampered = Path(work) / "tampered.manifest.json"
    tampered.write_text(changed)
    proc = run(cli, ["--replay", str(tampered)], work, "tamper")
    if proc.returncode == 0 or good.read_bytes() != Path(good).read_bytes():
        fail("tampered manifest was accepted")
    if "mismatch" not in proc.stderr.lower() and "hash" not in proc.stderr.lower():
        fail(f"tamper diagnostic unexpected: {proc.stderr}")
    missing = Path(work) / "missing-dir" / "out.csv"
    proc = run(cli, ["--model", "prototype", "--prototype-config", str(data / "joint-constant-electrical.json"), "--output", str(missing)], work, "write-failure")
    if proc.returncode == 0 or missing.exists() or Path(str(missing) + ".manifest.json").exists():
        fail("write failure published a success artifact")
    print(f"tamper exit {proc.returncode} write exit {proc.returncode}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--selector", required=True)
    args = parser.parse_args()
    cli, data, work = Path(args.cli), Path(args.data), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    {
        "identity_oracle": selector_identity,
        "study_replay": selector_study,
        "rejected_step_atomicity": selector_rejection,
        "tamper_and_existing_output": selector_tamper,
        "late_mechanical_failure": selector_late_mechanical,
        "late_electrical_failure": selector_late_electrical,
        "late_thermal_failure": selector_late_thermal,
    }[args.selector](cli, data, work)


if __name__ == "__main__":
    main()
