import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


def fail(message):
    raise SystemExit(message)


def sha256(path):
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def run(cli, args, expected):
    completed = subprocess.run([cli, *args], capture_output=True, text=True)
    if completed.returncode != expected:
        fail(
            f"exit={completed.returncode} expected={expected} args={args}\n"
            f"STDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"
        )
    return completed


def load_json(path):
    return json.loads(Path(path).read_text())


def snapshot_fields(blob):
    schema = b"prototype-snapshot-2" if blob.startswith(b"prototype-snapshot-2") else b"prototype-snapshot-1"
    if not blob.startswith(schema):
        fail("snapshot bytes do not start with a known schema")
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
    return fields


def public_rows(csv_path):
    rows = []
    for line in Path(csv_path).read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        rows.append(line.split(","))
    if len(rows) < 2:
        fail(f"no accepted rows in {csv_path}")
    header, *data = rows
    return [dict(zip(header, row)) for row in data]


def final_ohmic(csv_path):
    row = public_rows(csv_path)[-1]
    if row["temperature_k"] != "":
        fail("fixed-temperature journal published a thermal state")
    return float(snapshot_fields(bytes.fromhex(row["state_hex"]))["battery.ohmic"])


def replace_once(path, old, new):
    file = Path(path)
    raw = file.read_text()
    count = raw.count(old)
    if count != 1:
        fail(f"{path} contains {old!r} {count} times")
    file.write_text(raw.replace(old, new, 1))


def write_config(base, kelvin, path):
    config = json.loads(json.dumps(base))
    config["batteryTemperatureK"] = kelvin
    Path(path).write_text(json.dumps(config) + "\n")


def main():
    cli, data, work = sys.argv[1:]
    data = Path(data)
    work = Path(work)
    prototype = data / "prototype"
    base = load_json(prototype / "mechanical-electrical.json")
    base["definitionPath"] = str(prototype / "definition-ev.json")
    base["battery"]["resistanceOhm"] = [0.1, 0.1, 0.2, 0.2]
    cold_config = work / "fixed-290.json"
    hot_config = work / "fixed-310.json"
    write_config(base, 290, cold_config)
    write_config(base, 310, hot_config)
    cold_csv = work / "fixed-290.csv"
    cold_again = work / "fixed-290-again.csv"
    hot_csv = work / "fixed-310.csv"
    run(cli, ["--model", "prototype", "--prototype-config", str(cold_config), "--output", str(cold_csv)], 0)
    run(cli, ["--model", "prototype", "--prototype-config", str(cold_config), "--output", str(cold_again)], 0)
    run(cli, ["--model", "prototype", "--prototype-config", str(hot_config), "--output", str(hot_csv)], 0)
    if sha256(cold_csv) != sha256(cold_again):
        fail("same fixed-temperature input was not deterministic")

    cold_manifest = load_json(str(cold_csv) + ".manifest.json")
    hot_manifest = load_json(str(hot_csv) + ".manifest.json")
    if cold_manifest["backend"] != "prototype-joint-session-2" or hot_manifest["backend"] != "prototype-joint-session-2":
        fail(f"new fixed-temperature backend drifted: {cold_manifest['backend']} {hot_manifest['backend']}")
    cold_bytes = bytes.fromhex(cold_manifest["configuration_canonical_hex"])
    hot_bytes = bytes.fromhex(hot_manifest["configuration_canonical_hex"])
    if not cold_bytes.startswith(b"prototype-joint-session-2") or b"battery.fixedTemperature.K" not in cold_bytes:
        fail("current canonical identity does not bind the fixed temperature")
    if b"26:battery.fixedTemperature.K3:290" not in cold_bytes or b"26:battery.fixedTemperature.K3:310" not in hot_bytes:
        fail("canonical temperature decimal drifted")
    if cold_manifest["prototype_config_sha256"] == hot_manifest["prototype_config_sha256"]:
        fail("raw input identity did not fork")
    if cold_manifest["configuration_sha256"] == hot_manifest["configuration_sha256"]:
        fail("canonical identity did not fork")
    if cold_manifest["initial_snapshot_sha256"] != hot_manifest["initial_snapshot_sha256"]:
        fail("initial snapshot changed with fixed temperature")
    if cold_manifest["source_sha256"] != hot_manifest["source_sha256"]:
        fail("source identity changed with fixed temperature")
    cold_rows = public_rows(cold_csv)
    hot_rows = public_rows(hot_csv)
    if any(row["temperature_k"] != "" for row in cold_rows + hot_rows):
        fail("fixed temperature was published as a thermal state")
    if [row["snapshot_sha256"] for row in cold_rows] == [row["snapshot_sha256"] for row in hot_rows]:
        fail("accepted snapshots did not fork across temperature")
    cold_ohmic = final_ohmic(cold_csv)
    hot_ohmic = final_ohmic(hot_csv)
    resistance_ratio = (0.1 + 0.1 * (310 - 273.15) / 60) / (0.1 + 0.1 * (290 - 273.15) / 60)
    ohmic_ratio = hot_ohmic / cold_ohmic
    if not (hot_ohmic > cold_ohmic > 0 and abs(ohmic_ratio - resistance_ratio) / resistance_ratio < 0.02):
        fail(f"ohmic oracle failed ohmic={cold_ohmic},{hot_ohmic} ratio={ohmic_ratio} expected={resistance_ratio}")
    header = Path(cold_csv).read_text().splitlines()[1]
    if cold_manifest["configuration_sha256"] not in header:
        fail("CSV header does not carry the canonical identity")

    run(cli, ["--replay", str(cold_csv) + ".manifest.json"], 0)
    run(cli, ["--replay", str(hot_csv) + ".manifest.json"], 0)

    mixed = work / "mixed"
    mixed.mkdir()
    shutil.copy(str(hot_csv), mixed / "fixed-290.csv")
    manifest_text = Path(str(cold_csv) + ".manifest.json").read_text()
    manifest_text = manifest_text.replace(cold_manifest["csv_sha256"], sha256(mixed / "fixed-290.csv"), 1)
    manifest_text = manifest_text.replace(
        f'"csv_bytes":{cold_manifest["csv_bytes"]}',
        f'"csv_bytes":{(mixed / "fixed-290.csv").stat().st_size}',
        1,
    )
    (mixed / "fixed-290.csv.manifest.json").write_text(manifest_text)
    mixed_replay = run(cli, ["--replay", str(mixed / "fixed-290.csv.manifest.json")], 1)
    if "MISMATCH" not in mixed_replay.stdout:
        fail(f"mixed identity/artifact did not report MISMATCH:\n{mixed_replay.stdout}")

    swapped = work / "swapped-identity"
    swapped.mkdir()
    shutil.copy(cold_csv, swapped / "fixed-290.csv")
    swapped_text = Path(str(cold_csv) + ".manifest.json").read_text()
    swapped_text = swapped_text.replace(
        f'"configuration_sha256":"{cold_manifest["configuration_sha256"]}"',
        f'"configuration_sha256":"{hot_manifest["configuration_sha256"]}"',
        1,
    )
    swapped_text = swapped_text.replace(
        cold_manifest["configuration_canonical_hex"], hot_manifest["configuration_canonical_hex"], 1
    )
    (swapped / "fixed-290.csv.manifest.json").write_text(swapped_text)
    swap_replay = run(cli, ["--replay", str(swapped / "fixed-290.csv.manifest.json")], 3)
    if "forged or mixed fixed-temperature identity" not in swap_replay.stderr:
        fail(f"mixed canonical identity was not rejected:\n{swap_replay.stderr}")

    def tamper(name, mutate, expected, fragment):
        folder = work / name
        folder.mkdir()
        shutil.copy(cold_csv, folder / "fixed-290.csv")
        target = folder / "fixed-290.csv.manifest.json"
        shutil.copy(str(cold_csv) + ".manifest.json", target)
        mutate(target)
        completed = run(cli, ["--replay", str(target)], expected)
        raw = completed.stdout + completed.stderr
        if fragment not in raw:
            fail(f"{name} rejected without {fragment!r}:\n{raw}")

    def flip_sha(path):
        current = cold_manifest["configuration_sha256"]
        flipped = ("b" if current[0] == "a" else "a") + current[1:]
        replace_once(path, f'"configuration_sha256":"{current}"', f'"configuration_sha256":"{flipped}"')

    def flip_hex(path):
        current = cold_manifest["configuration_canonical_hex"]
        flipped = current[:-1] + ("b" if current[-1] != "b" else "c")
        replace_once(path, current, flipped)

    def uppercase_hex(path):
        current = cold_manifest["configuration_canonical_hex"]
        index = next(i for i, char in enumerate(current) if char in "abcdef")
        flipped = current[:index] + current[index].upper() + current[index + 1 :]
        replace_once(path, current, flipped)

    def legacy_backend(path):
        replace_once(path, '"backend":"prototype-joint-session-2"', '"backend":"prototype-joint-session-1"')

    def embedded_temperature(path):
        raw = Path(path).read_text()
        old = cold_manifest["prototype_config"]
        needle = '"batteryTemperatureK": 290'
        if needle not in old:
            fail("embedded temperature text missing")
        updated = old.replace(needle, '"batteryTemperatureK": 291', 1)
        escaped_old = needle.replace('"', '\\"')
        escaped_new = '"batteryTemperatureK": 291'.replace('"', '\\"')
        if escaped_old not in raw:
            fail("manifest does not contain the escaped fixed temperature")
        raw = raw.replace(escaped_old, escaped_new, 1)
        raw = raw.replace(
            f'"prototype_config_sha256":"{cold_manifest["prototype_config_sha256"]}"',
            f'"prototype_config_sha256":"{hashlib.sha256(updated.encode()).hexdigest()}"',
            1,
        )
        Path(path).write_text(raw)

    def damaged_csv(path):
        csv = path.parent / "fixed-290.csv"
        blob = bytearray(csv.read_bytes())
        blob[-2] = (blob[-2] + 1) % 256
        csv.write_bytes(blob)
        raw = path.read_text()
        raw = raw.replace(cold_manifest["csv_sha256"], hashlib.sha256(blob).hexdigest(), 1)
        raw = raw.replace(f'"csv_bytes":{cold_manifest["csv_bytes"]}', f'"csv_bytes":{len(blob)}', 1)
        path.write_text(raw)

    tamper("sha-only", flip_sha, 3, "configuration_sha256 does not match configuration_canonical_hex")
    tamper("hex-only", flip_hex, 3, "configuration_sha256 does not match configuration_canonical_hex")
    tamper("uppercase-hex", uppercase_hex, 3, "configuration_canonical_hex is not lowercase canonical bytes")
    tamper("legacy-backend", legacy_backend, 3, "forged or mixed fixed-temperature identity")
    tamper("embedded-temperature", embedded_temperature, 3, "forged or mixed fixed-temperature identity")
    tamper("damaged-csv", damaged_csv, 1, "MISMATCH")

    def reject_config(name, mutate, fragment):
        path = work / f"{name}.json"
        mutate(path)
        completed = run(
            cli,
            ["--model", "prototype", "--prototype-config", str(path), "--output", str(work / f"{name}.csv")],
            2,
        )
        if fragment not in completed.stderr:
            fail(f"{name} rejected without {fragment!r}:\n{completed.stderr}")
        if (work / f"{name}.csv").exists():
            fail(f"{name} published a CSV")

    def missing_temperature(path):
        config = json.loads(json.dumps(base))
        config["batteryTemperatureK"] = 290
        del config["batteryTemperatureK"]
        path.write_text(json.dumps(config) + "\n")

    def thermal_plus_fixed(path):
        config = load_json(prototype / "mechanical-thermal.json")
        config["definitionPath"] = str(prototype / "definition-ice.json")
        config["batteryTemperatureK"] = 300
        path.write_text(json.dumps(config) + "\n")

    def mechanical_plus_fixed(path):
        config = load_json(prototype / "ice-assumed.json")
        config["definitionPath"] = str(prototype / "definition-ice.json")
        config["batteryTemperatureK"] = 300
        path.write_text(json.dumps(config) + "\n")

    mutual = "batteryTemperatureK is the fixed battery temperature and is required exactly when a battery is present and the thermal module is absent"
    reject_config("missing-temperature", missing_temperature, mutual)
    reject_config("thermal-plus-fixed", thermal_plus_fixed, mutual)
    reject_config("mechanical-plus-fixed", mechanical_plus_fixed, mutual)

    def positive(name, config_name):
        csv = work / f"{name}.csv"
        run(cli, ["--model", "prototype", "--prototype-config", str(prototype / config_name), "--output", str(csv)], 0)
        manifest = load_json(str(csv) + ".manifest.json")
        if manifest["backend"] != "prototype-joint-session-1":
            fail(f"{name} backend drifted: {manifest['backend']}")
        canonical = bytes.fromhex(manifest["configuration_canonical_hex"])
        if not canonical.startswith(b"prototype-joint-session-1") or b"battery.fixedTemperature.K" in canonical:
            fail(f"{name} canonical identity changed")
        run(cli, ["--replay", str(csv) + ".manifest.json"], 0)

    positive("mechanical", "ice-assumed.json")
    positive("thermal", "mechanical-thermal.json")

    study_dir = work / "study-input"
    study_dir.mkdir()
    base_path = study_dir / "base.json"
    write_config(base, 300, base_path)
    study = {
        "schema": "prototype-study-1",
        "prototypeConfig": "base.json",
        "seed": 42,
        "charge": {"evaluations": 1, "modelCalls": 1, "diskBytes": 0, "wallTimeMilliseconds": 0},
        "limits": {
            "evaluations": 4,
            "modelCalls": 4,
            "retries": 0,
            "refinements": 0,
            "diskBytes": 0,
            "wallTimeMilliseconds": 0,
        },
        "matrix": {
            "candidates": [{"id": "electrical"}],
            "scenarios": [{"id": "fixed-temperature"}],
            "samples": [
                {"id": "temp-290", "patch": {"batteryTemperatureK": 290}},
                {"id": "temp-310", "patch": {"batteryTemperatureK": 310}},
            ],
        },
    }
    study_path = study_dir / "study.json"
    study_path.write_text(json.dumps(study) + "\n")
    study_out = work / "study-out"
    run(cli, ["--prototype-study", str(study_path), "--output-dir", str(study_out)], 0)
    report = study_out / "report.html"
    run(cli, ["--prototype-report", str(study_out / "study.manifest.json"), "--report-output", str(report)], 0)
    report_text = report.read_text()
    if "temp-290" not in report_text or "temp-310" not in report_text:
        fail("report did not keep both temperature cases")
    package = load_json(study_out / "study.manifest.json")
    commands = package["recompute"]["prototype_replays"]
    if len(commands) != 2:
        fail(f"study did not publish two replay commands: {commands}")
    case_configs = sorted(study_out.glob("case-*.prototype.json"))
    if len(case_configs) != 2:
        fail("study did not publish two case configs")
    left = load_json(case_configs[0])
    right = load_json(case_configs[1])
    ignored = {"configurationId"}
    diffs = sorted(
        key
        for key in set(left) | set(right)
        if key not in ignored and left.get(key) != right.get(key)
    )
    if diffs != ["batteryTemperatureK"] or left["batteryTemperatureK"] == right["batteryTemperatureK"]:
        fail(f"study cases differ beyond temperature: {diffs}")
    manifests = []
    initials = []
    for command in commands:
        manifest_name = command.split()[-1]
        if command not in report_text:
            fail(f"report omitted replay command {command}")
        manifest_path = study_out / manifest_name
        run(cli, ["--replay", str(manifest_path)], 0)
        manifest = load_json(manifest_path)
        manifests.append(manifest)
        csv_path = manifest_path.parent / manifest["csv_file"]
        blob = bytes.fromhex(public_rows(csv_path)[0]["state_hex"])
        if b"battery.fixedTemperature.K" in blob:
            fail("study initial snapshot stored the fixed temperature")
        initials.append(snapshot_fields(blob))
    if manifests[0]["configuration_sha256"] == manifests[1]["configuration_sha256"]:
        fail("study canonical identities did not fork")
    if manifests[0]["prototype_config_sha256"] == manifests[1]["prototype_config_sha256"]:
        fail("study raw inputs did not fork")
    # The study runner suffixes configurationId, so the initial snapshot hash forks with that
    # mechanical identity. The fixed temperature itself stays out of the snapshot.
    if initials[0]["configuration"] == initials[1]["configuration"]:
        fail("study case identity suffix did not reach the snapshot")
    for key in ("battery.soc", "battery.ohmic", "thermal.present", "thermal.temperature"):
        if initials[0][key] != initials[1][key]:
            fail(f"study initial state {key} changed with temperature: {initials[0][key]} {initials[1][key]}")

    print(
        "fixed-temperature-cli "
        f"input290={sha256(cold_config)} input310={sha256(hot_config)} "
        f"csv290={sha256(cold_csv)} csv310={sha256(hot_csv)} "
        f"canonical290={cold_manifest['configuration_sha256']} canonical310={hot_manifest['configuration_sha256']} "
        f"initial={cold_manifest['initial_snapshot_sha256']} source={cold_manifest['source_sha256']} "
        f"ohmic290={cold_ohmic:.17g} ohmic310={hot_ohmic:.17g}"
    )


if __name__ == "__main__":
    main()
