"""Run DES-065 with a candidate CLI and a result.csv from the pre-change CLI.

Usage: python tests/prototype_rear_damper_cli_test.py CLI BASELINE_CSV NEW_OUTPUT_DIR
"""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path


FIXTURE = Path(__file__).resolve().parent / "data/prototype/ev-assumed.json"
COMMON = b'    "damperNspm": 2000,\n'
REAR = b'    "rearDamperNspm": 2500,\n'
ARRAY = b'    "damperNspm": [2000, 2000, 2500, 2500],\n'
OUTPUT = "result.csv"
INPUT_SHA = "f3fca1b0c0828051cf51c8e394f74636077cf7d316f00efe1d14d91ec1475660"
DEFINITION_SHA = "5b6ffaa3c61fff358447ac0ff2cc80aea04a43679012266cc1bf2ef6afe84757"
DAMPER_KEYS = tuple(f"wheels[{index}].damperNspm" for index in range(4))
CHANGED_IDENTITIES = (
    "prototype_config_sha256",
    "mechanical_configuration_sha256",
    "configuration_sha256",
    "source_sha256",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def invoke(argv: Sequence[str | Path], cwd: Path, name: str) -> subprocess.CompletedProcess[bytes]:
    print(f"{name}: cwd={cwd} argv={[str(arg) for arg in argv]}", flush=True)
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, check=False, timeout=60)
    (cwd / f"{name}.stdout").write_bytes(proc.stdout)
    (cwd / f"{name}.stderr").write_bytes(proc.stderr)
    (cwd / f"{name}.exit").write_text(f"{proc.returncode}\n", encoding="ascii")
    print(f"{name}: exit={proc.returncode} {(proc.stderr or proc.stdout).decode().strip()}")
    return proc


def replay(cli: Path, manifest: Path, work: Path) -> None:
    proc = invoke([cli, "--replay", manifest], work, "replay")
    for marker in (b"hash_matches=1", b"structure_matches=1", b"-> REPRODUCED"):
        require(proc.returncode == 0 and marker in proc.stdout, f"replay failed: {manifest}")


def canonical_fields(data: bytes, prefix: bytes = b"", separator: bytes = b"") -> dict[str, bytes]:
    require(data.startswith(prefix), f"unexpected canonical schema: {prefix!r}")
    offset = len(prefix)

    def field() -> bytes:
        nonlocal offset
        colon = data.index(b":", offset)
        size = int(data[offset:colon])
        start = colon + 1
        offset = start + size
        require(size >= 0 and offset <= len(data), "invalid canonical field length")
        return data[start:offset]

    fields: dict[str, bytes] = {}
    while offset < len(data):
        key, value = field().decode("utf-8"), field()
        require(key not in fields, f"duplicate canonical record: {key}")
        require(data.startswith(separator, offset), f"missing canonical separator after {key}")
        fields[key] = value
        offset += len(separator)
    return fields


def verify_manifest(csv_path: Path, input_bytes: bytes, dampers: tuple[int, ...]) -> None:
    manifest_path = csv_path.with_suffix(".csv.manifest.json")
    manifest = json.loads(manifest_path.read_bytes())
    raw_csv = csv_path.read_bytes()
    require(manifest["manifest_schema"] == "prototype-run-1", "run schema changed")
    require(manifest["scientific_validation"] == "unvalidated", "scientific validation changed")
    require(manifest["scientific_acceptance"] == "EXCLUDED", "scientific acceptance changed")
    require(manifest["prototype_config"].encode() == input_bytes, "embedded config bytes changed")
    require(manifest["prototype_config_sha256"] == digest(input_bytes), "incorrect raw input identity")
    require(manifest["prototype_definition_sha256"] == DEFINITION_SHA, "definition identity changed")
    require(digest(manifest["prototype_definition"].encode()) == DEFINITION_SHA, "incorrect definition bytes")
    for key in ("electrical_configuration_sha256", "thermal_configuration_sha256"):
        require(manifest[key] == "", f"unexpected {key}")
    require(manifest["csv_file"] == OUTPUT, "baseline and candidate must use the same CSV name")
    require(manifest["csv_sha256"] == digest(raw_csv), "incorrect CSV identity")
    require(manifest["csv_bytes"] == len(raw_csv), "incorrect CSV byte count")

    session_bytes = bytes.fromhex(manifest["configuration_canonical_hex"])
    session = canonical_fields(session_bytes, b"prototype-joint-session-1")
    mechanical = canonical_fields(session["mechanical"], separator=b"\n")
    require(mechanical["schema"] == b"prototype-guided-mechanical-config-1", "mechanical schema changed")
    require(manifest["configuration_sha256"] == digest(session_bytes), "incorrect session identity")
    require(manifest["mechanical_configuration_sha256"] == digest(session["mechanical"]), "incorrect mechanical identity")
    actual = tuple(int(mechanical[key]) for key in DAMPER_KEYS)
    require(actual == dampers, f"{csv_path.parent.name}: expected {dampers}, got {actual}")
    for key in DAMPER_KEYS:
        require(mechanical[key + ".source.siUnits"] == b"N*s/m", f"{key}: damper units changed")
        require(mechanical[key + ".source.source"] == b"assumed", f"{key}: damper provenance changed")

    rows = list(csv.DictReader(row for row in raw_csv.decode().splitlines() if not row.startswith("#")))
    public_steps = [(int(row["accepted_step"]), float(row["time_s"])) for row in rows]
    require(public_steps == [(0, 0.0), (1, 0.001), (2, 0.002), (3, 0.003)], "public steps or times changed")
    initial = rows[0]["snapshot_sha256"]
    require(initial == manifest["initial_snapshot_sha256"] == session["initial"].decode(), "initial snapshot identity mismatch")
    accepted = [
        {"accepted_step": int(row["accepted_step"]), "time_s": float(row["time_s"]),
         "snapshot_sha256": row["snapshot_sha256"]}
        for row in rows[1:]
    ]
    require(accepted == manifest["accepted_steps"], "accepted steps differ between CSV and manifest")
    print(f"{csv_path.parent.name}: FL/FR/RL/RR={actual} N*s/m, public_steps={public_steps}, "
          f"initial={initial}, csv_sha256={digest(raw_csv)}, manifest_sha256={digest(manifest_path.read_bytes())}")


def verify_changes(baseline: Path, candidate: Path, equivalent: Path) -> None:
    base = json.loads(baseline.read_bytes())
    rear = json.loads(candidate.read_bytes())
    equal = json.loads(equivalent.read_bytes())
    require(base.keys() == rear.keys() == equal.keys(), "manifest key set changed")
    require(rear["capability_sha256"] == base["capability_sha256"], "declaration identity changed")
    for key in CHANGED_IDENTITIES:
        require(rear[key] != base[key], f"rear override did not change {key}")
        print(f"{key}: {base[key]} -> {rear[key]}")
    require(base["prototype_config_sha256"] != equal["prototype_config_sha256"], "equal rear lost raw identity")
    for key in base.keys() - {"prototype_config", "prototype_config_sha256"}:
        require(base[key] == equal[key], f"equal rear changed {key}")

    base_input, rear_input = (json.loads(item["prototype_config"]) for item in (base, rear))
    require(rear_input["wheel"].pop("rearDamperNspm") == 2500, "unexpected override input")
    require(base_input == rear_input, "another input changed with the rear override")
    shares = rear_input["powertrain"]["transmission"]["wheelShares"]
    require(shares == [0, 0, 0.5, 0.5], f"unexpected wheel shares: {shares}")
    require(rear_input["wheel"]["spinInertiaKgM2"] == 2, "spin inertia input changed")

    base_session, rear_session = (
        canonical_fields(bytes.fromhex(item["configuration_canonical_hex"]), b"prototype-joint-session-1")
        for item in (base, rear)
    )
    require(base_session.keys() == rear_session.keys(), "canonical session key set changed")
    for key in base_session.keys() - {"mechanical", "sources", "initial"}:
        require(base_session[key] == rear_session[key], f"unrelated canonical session change: {key}")
    base_mech, rear_mech = (
        canonical_fields(item["mechanical"], separator=b"\n") for item in (base_session, rear_session)
    )
    require(base_mech.keys() == rear_mech.keys(), "canonical mechanical key set changed")
    changed = [key for key in base_mech if base_mech[key] != rear_mech[key]]
    require(changed == list(DAMPER_KEYS[2:]), f"unexpected canonical mechanical changes: {changed}")
    print(f"only mechanical canonical changes: {changed}; wheelShares={shares}")


def rejection_cases(raw: bytes, rear: bytes) -> list[tuple[str, bytes, str]]:
    legacy_type = "dynamic JSON: expected finite number"
    missing = "dynamic JSON: missing field: damperNspm"
    common_type = "prototype config: damperNspm must be a finite scalar when rearDamperNspm is present"
    rear_type = "prototype config: rearDamperNspm must be a finite number"
    nonfinite = "dynamic JSON: nonfinite/unrepresentable number"
    domain = "preparePrototype: full:InvalidParameter:wheels"
    return [
        ("rear-array", raw.replace(COMMON, ARRAY), legacy_type),
        ("missing-common", rear.replace(COMMON, b""), missing),
        ("array-common-with-rear", rear.replace(COMMON, ARRAY), common_type),
        ("both-arrays", rear.replace(COMMON, ARRAY).replace(REAR, REAR.replace(b"2500", b"[2500]")), common_type),
        *[(f"rear-type-{kind}", rear.replace(REAR, b'    "rearDamperNspm": ' + value + b',\n'), rear_type)
          for kind, value in (("array", b"[2500]"), ("string", b'"2500"'), ("object", b"{}"),
                              ("boolean", b"true"), ("null", b"null"))],
        ("rear-overflow", rear.replace(REAR, REAR.replace(b"2500", b"1e309")), nonfinite),
        ("common-overflow", rear.replace(COMMON, COMMON.replace(b"2000", b"1e309")), nonfinite),
        ("bare-nan", rear.replace(REAR, REAR.replace(b"2500", b"NaN")), "dynamic JSON: invalid number"),
        ("rear-negative", rear.replace(REAR, REAR.replace(b"2500", b"-1")), f"{domain}[2].damperNspm:not positive/nonnegative"),
        ("common-negative", rear.replace(COMMON, COMMON.replace(b"2000", b"-1")), f"{domain}[0].damperNspm:not positive/nonnegative"),
        ("rear-outside-domain", rear.replace(REAR, REAR.replace(b"2500", b"100000001")), f"{domain}[2].damperNspm:outside frozen interval"),
        ("common-outside-domain", rear.replace(COMMON, COMMON.replace(b"2000", b"100000001")), f"{domain}[0].damperNspm:outside frozen interval"),
        ("unknown-wheel-key", rear.replace(REAR, REAR + b'    "rearSpringRateNpm": 40000,\n'), "dynamic JSON: unknown field: rearSpringRateNpm"),
        ("duplicate-rear", rear.replace(REAR, REAR + REAR), "dynamic JSON: duplicate key: rearDamperNspm"),
        ("duplicate-common", rear.replace(COMMON, COMMON + COMMON), "dynamic JSON: duplicate key: damperNspm"),
    ]


def run(cli: Path, baseline_csv: Path, out: Path) -> None:
    raw = FIXTURE.read_bytes()
    require(digest(raw) == INPUT_SHA and raw.count(COMMON) == 1, "DES-065 frozen fixture changed")
    out.mkdir()
    baseline_manifest = baseline_csv.with_suffix(".csv.manifest.json")
    baseline_bytes, manifest_bytes = baseline_csv.read_bytes(), baseline_manifest.read_bytes()
    verify_manifest(baseline_csv, raw, (2000, 2000, 2000, 2000))
    replay(cli, baseline_manifest, out)
    require(baseline_csv.read_bytes() == baseline_bytes and baseline_manifest.read_bytes() == manifest_bytes,
            "replay modified pre-change artifacts")

    rear = raw.replace(COMMON, COMMON + REAR)
    for name, config, dampers in (
        ("legacy", raw, (2000, 2000, 2000, 2000)),
        ("rear-key", rear, (2000, 2000, 2500, 2500)),
        ("equal-rear", rear.replace(REAR, REAR.replace(b"2500", b"2000")), (2000, 2000, 2000, 2000)),
        ("zero-rear", rear.replace(REAR, REAR.replace(b"2500", b"0")), (2000, 2000, 0, 0)),
        ("zero-common", raw.replace(COMMON, COMMON.replace(b"2000", b"0")), (0, 0, 0, 0)),
    ):
        work = out / name
        work.mkdir()
        input_path = FIXTURE
        if name != "legacy":
            input_path = work / "input.json"
            input_path.write_bytes(config)
            shutil.copyfile(FIXTURE.with_name("definition-ev.json"), work / "definition-ev.json")
        result = work / OUTPUT
        proc = invoke([cli, "--model", "prototype", "--prototype-config", input_path, "--output", result], work, "run")
        require(proc.returncode == 0, f"{name}: CLI should publish a successful run")
        verify_manifest(result, config, dampers)
        manifest = result.with_suffix(".csv.manifest.json")
        replay(cli, manifest, work)
        if name == "legacy":
            require(result.read_bytes() == baseline_bytes, "legacy CSV bytes changed")
            require(manifest.read_bytes() == manifest_bytes, "legacy manifest bytes changed")

    verify_changes(baseline_manifest, out / "rear-key/result.csv.manifest.json", out / "equal-rear/result.csv.manifest.json")
    for name, config, error in rejection_cases(raw, rear):
        work = out / name
        work.mkdir()
        input_path = work / "input.json"
        input_path.write_bytes(config)
        shutil.copyfile(FIXTURE.with_name("definition-ev.json"), work / "definition-ev.json")
        result = work / OUTPUT
        proc = invoke([cli, "--model", "prototype", "--prototype-config", input_path, "--output", result], work, "run")
        expected = f"Configuration error: {error}\n".encode()
        require(proc.returncode == 2 and proc.stderr == expected, f"{name}: expected exit 2 and {expected!r}")
        require(not result.exists() and not result.with_suffix(".csv.manifest.json").exists(),
                f"{name}: rejected input published an artifact")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
