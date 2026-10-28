"""Local REQ-041 commands; no downloads, provider calls, or alternate solver."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from .source import configuration, interpolate, load_sources, write_json

SCALES = {"position_m": 1., "speed_m_s": 1., "consumed_fuel_kg": .001, "shaft_work_J": 1.}


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def native_sources(root):
    paths = [root / "CMakeLists.txt", root / "CMakePresets.json"]
    for folder in ("src", "include", "adapters", "tests", "cmake"):
        paths += [p for p in (root / folder).rglob("*") if p.is_file() and p.suffix in (".cpp", ".hpp", ".cmake")]
    return {p.relative_to(root).as_posix(): file_hash(p) for p in sorted(paths)}


def invoke(argv, cwd, output, timeout=60, env=None):
    begin = time.time()
    try:
        p = subprocess.run([str(v) for v in argv], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=timeout, check=False)
        result = {"argv": [str(v) for v in argv], "cwd": str(cwd), "exit_code": p.returncode,
                  "stdout": p.stdout.decode("utf-8", errors="replace"),
                  "stderr": p.stderr.decode("utf-8", errors="replace"), "timed_out": False}
    except subprocess.TimeoutExpired as error:
        result = {"argv": [str(v) for v in argv], "cwd": str(cwd), "exit_code": None,
                  "stdout": (error.stdout or b"").decode("utf-8", errors="replace"),
                  "stderr": (error.stderr or b"").decode("utf-8", errors="replace"), "timed_out": True}
    result.update(start_unix_s=begin, elapsed_s=time.time() - begin)
    write_json(output, result)
    if result["exit_code"] != 0 or result["timed_out"]:
        raise ValueError("native command failed; original evidence: " + str(output))
    return result


def build(args):
    # resolve() dereferences Windows SUBST drives back to a Unicode checkout;
    # MinGW's linker then loses its runtime paths. Keep the verified ASCII alias.
    root, out = Path(os.path.abspath(args.source)), Path(os.path.abspath(args.out))
    if not str(root).isascii() or not str(out).isascii():
        raise ValueError("MinGW build requires an existing ASCII source/output alias; no drive mapping is changed")
    out.mkdir(parents=True, exist_ok=False)
    native = out / "native"
    before = native_sources(root)
    write_json(out / "source-before.json", before)
    git = invoke(["git", "rev-parse", "HEAD"], root, out / "git-head.json")
    invoke(["git", "status", "--short"], root, out / "git-status.json")
    invoke(["git", "diff", "--no-ext-diff", "--binary", "--", "src", "include", "adapters", "tests", "CMakeLists.txt"], root, out / "git-diff.json")
    locations = {"cmake": root / "tools/.venv/Scripts/cmake.exe", "ctest": root / "tools/.venv/Scripts/ctest.exe",
                 "ninja": root / "tools/.venv/Scripts/ninja.exe", "cxx": root / "tools/qt/Tools/mingw1310_64/bin/g++.exe",
                 "clang_format": root / "tools/llvm/bin/clang-format.exe"}
    tools = {}
    for name, path in locations.items():
        version = invoke([path, "--version"], root, out / ("version-" + name + ".json"))
        tools[name] = {"path": str(path), "sha256": file_hash(path), "version": version["stdout"].splitlines()[0]}
    env = dict(os.environ)
    env["GCC_EXEC_PREFIX"] = (root / "tools/qt/Tools/mingw1310_64/lib/gcc").as_posix() + "/"
    env["PATH"] = str(locations["cxx"].parent) + os.pathsep + str(root / "tools/qt/6.8.3/mingw_64/bin") + os.pathsep + env.get("PATH", "")
    invoke([locations["cmake"], "--preset", "windows-mingw-debug", "-S", root, "-B", native,
            "-DVEHICLE_DESKTOP=" + ("OFF" if args.headless else "ON"), "-DBUILD_TESTING=ON"], root, out / "configure.json", 120, env)
    invoke([locations["cmake"], "--build", native, "--parallel", "4"], root, out / "build.json", 300, env)
    after = native_sources(root)
    write_json(out / "source-after.json", after)
    if before != after:
        raise ValueError("native sources changed during build; binary cannot be bound")
    solver = native / "vehicle_cli.exe"
    receipt = {"schema": "req041-local-build-receipt-1", "source_root": str(root), "source_commit": git["stdout"].strip(),
               "source_files": before, "solver": str(solver), "solver_sha256": file_hash(solver), "tools": tools,
               "artifacts": {name: file_hash(native / name) for name in ("CMakeCache.txt", "build.ninja")},
               "desktop_enabled": not args.headless,
               "provenance": "actual-local-operator-record; dirty source files hashed; not third-party attestation"}
    write_json(out / "build-receipt.json", receipt)
    print(json.dumps({"build": "passed", "receipt": str(out / "build-receipt.json"), "solver_sha256": receipt["solver_sha256"]}))


def prepare(args):
    transcript = load_sources(args.map_zip, args.test_zip)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "source-transcript.json", transcript)
    files = {}
    for label, step in (("h", .002), ("h2", .001), ("h4", .0005)):
        path = out / (label + ".json")
        write_json(path, configuration(transcript, args.fixture, step))
        files[path.name] = file_hash(path)
    files["source-transcript.json"] = file_hash(out / "source-transcript.json")
    write_json(out / "inputs.json", {"schema": "req041-rolling-inputs-1", "files": files,
                                     "refinement_scales_si": SCALES, "refinement_gate": .01,
                                     "source_family": transcript["source_family"], "holdout": None,
                                     "fixture_sha256": file_hash(args.fixture),
                                     "generator_files": {p.name: file_hash(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
                                     "python_version": sys.version.split()[0],
                                     "provenance": "estimated source maps; assumed vehicle/control/thermal conditions"})
    print(json.dumps({"inputs": str(out), "source_node_checks": len(transcript["xlsx_node_checks"]), "scientific_validation": "unvalidated"}))


def table(path):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        descriptor_line, config_line = stream.readline(), stream.readline()
        if not descriptor_line.startswith("# descriptor=") or not config_line.startswith("# configuration="):
            raise ValueError("unsupported native CSV preamble")
        descriptor = json.loads(descriptor_line.removeprefix("# descriptor="))
        config = json.loads(config_line.removeprefix("# configuration="))
        return descriptor, config, list(csv.DictReader(stream))


def near(actual, expected):
    if not math.isfinite(actual) or abs(actual - expected) / max(1., abs(expected)) > 1e-10:
        raise ValueError(f"port/unit/source oracle mismatch: {actual!r} vs {expected!r}")


def rate_oracle(config, omega, torque):
    m = config["fuelModel"]["directRate"]
    ws, ts, rates = m["speedAxisRadS"], m["torqueAxisNm"], m["fuelRateKgS"]
    at_t = [interpolate(ts, rates[i * len(ts):(i + 1) * len(ts)], torque) for i in range(len(ws))]
    return interpolate(ws, at_t, omega)


def analyze(path, config):
    descriptor, saved_config, rows = table(path)
    if saved_config != config or descriptor["applicable_identity"] != config["applicableIdentity"]:
        raise ValueError("recorded configuration/identity mismatch")
    base = config["chassis"]["base"]
    expected = round(base["durationS"] / base["stepS"]) + 1
    if len(rows) != expected:
        raise ValueError("incomplete scientific record")
    ratio = config["transmission"]["gearRatio"]["value"] * config["transmission"]["finalDriveRatio"]["value"]
    max_residual = 0
    old_fuel = 0
    for i, r in enumerate(rows):
        v = lambda k: float(r[k])
        if r["fuel_branch"] != "direct_rate" or r["scientific_validation"] != "unvalidated":
            raise ValueError("incorrect fuel/scientific branch")
        near(v("time_s"), min(i * base["stepS"], base["durationS"]))
        near(v("shaft_rad_s"), ratio * v("rear_wheel_rad_s"))
        near(v("shaft_W"), v("shaft_rad_s") * v("shaft_Nm"))
        near(v("rear_port_W"), v("rear_port_rad_s") * v("rear_port_Nm"))
        near(v("engine_W"), v("shaft_W") + v("accessory_W"))
        near(v("shaft_W"), v("rear_port_W") + v("transmission_loss_W"))
        near(v("front_transmission_Nm"), 0)
        near(v("front_drive_Nm"), 0)
        near(v("rear_drive_Nm"), v("rear_port_Nm"))
        near(v("acceleration_m_s2"), (v("contact_x_N") + v("aero_x_N")) / base["massKg"])
        near(v("fuel_rate_kg_s"), rate_oracle(config, v("shaft_rad_s"), v("engine_net_Nm")))
        near(v("initial_fuel_kg"), v("remaining_fuel_kg") + v("consumed_fuel_kg"))
        near(v("engine_work_J"), v("shaft_work_J") + v("accessory_J"))
        near(v("shaft_work_J"), v("rear_net_work_J") + v("transmission_loss_J"))
        if v("transmission_loss_W") < 0 or v("consumed_fuel_kg") < old_fuel:
            raise ValueError("negative loss/decreasing fuel consumption")
        old_fuel = v("consumed_fuel_kg")
        max_residual = max(max_residual, abs(v("mechanical_residual_J")))
    return {"rows": len(rows), "last": {key: float(rows[-1][key]) for key in
            ("time_s", "position_m", "speed_m_s", "consumed_fuel_kg", "remaining_fuel_kg", "shaft_work_J", "transmission_loss_J")},
            "max_open_mechanical_residual_J": max_residual, "port_source_inventory_checks": "passed"}, rows


def run(args):
    inputs, solver, out = args.inputs.resolve(), args.solver.resolve(), args.out.resolve()
    manifest = json.loads((inputs / "inputs.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != "req041-rolling-inputs-1" or manifest.get("refinement_scales_si") != SCALES:
        raise ValueError("unsupported/unfrozen experiment plan")
    for name, sha in manifest["files"].items():
        if Path(name).name != name or file_hash(inputs / name) != sha:
            raise ValueError("input bytes changed")
    generators = {p.name: file_hash(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
    if manifest.get("generator_files") != generators:
        raise ValueError("input generator identity missing or changed; prepare a new version")
    receipt = json.loads(args.build_receipt.read_text(encoding="utf-8"))
    root = Path(receipt["source_root"])
    if receipt.get("schema") != "req041-local-build-receipt-1" or solver.name != "vehicle_cli.exe" or file_hash(solver) != receipt["solver_sha256"]:
        raise ValueError("solver/build identity mismatch")
    if native_sources(root) != receipt["source_files"]:
        raise ValueError("source changed since actual build")
    out.mkdir(parents=True, exist_ok=False)
    results, grids = {}, {}
    env = dict(os.environ)
    env["PATH"] = str(Path(receipt["tools"]["cxx"]["path"]).parent) + os.pathsep + str(root / "tools/qt/6.8.3/mingw_64/bin") + os.pathsep + env.get("PATH", "")
    for label in ("h", "h2", "h4"):
        config_file, csv_file = inputs / (label + ".json"), out / (label + ".csv")
        invoke([solver, "--model", "dynamic", "--dynamic-config", config_file, "--output", csv_file], root, out / (label + "-run.json"), env=env)
        invoke([solver, "--replay", str(csv_file) + ".manifest.json"], root, out / (label + "-replay.json"), env=env)
        config = json.loads(config_file.read_text(encoding="utf-8"))
        results[label], grids[label] = analyze(csv_file, config)
    differences = {}
    for key, scale in SCALES.items():
        fine, middle = grids["h4"][::2], grids["h2"]
        if len(fine) != len(middle):
            raise ValueError("refinement time grid mismatch")
        differences[key] = max(abs(float(a[key]) - float(b[key])) / max(abs(float(a[key])), scale) for a, b in zip(fine, middle))
    summary = {"schema": "req041-rolling-result-1", "execution": "completed", "scientific_validation": "unvalidated",
               "independent_review": "not_independently_reviewed", "calibration_set": None, "holdout": None,
               "build_receipt_sha256": file_hash(args.build_receipt), "solver_sha256": file_hash(solver),
               "inputs_sha256": file_hash(inputs / "inputs.json"), "results": results,
               "last_two_levels_max_normalized_difference": differences,
               "refinement_gate_passed": max(differences.values()) <= manifest["refinement_gate"],
               "limitations": ["fixed mass", "open mechanical budget; no chemical closure", "assumed control and chassis",
                               "no start/idle/shift/DFCO/cycle fuel economy", "not a complete Honda/BMW/Tesla vehicle",
                               "source-family checks are not independent real-world validation"]}
    if file_hash(solver) != receipt["solver_sha256"] or native_sources(root) != receipt["source_files"]:
        raise ValueError("source or solver changed during experiment")
    write_json(out / "summary.json", summary)
    files = {p.name: file_hash(p) for p in out.iterdir() if p.is_file()}
    write_json(out / "files.json", files)
    print(json.dumps(summary, ensure_ascii=False))
    if not summary["refinement_gate_passed"]:
        raise ValueError("frozen refinement check failed; preserve result")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--source", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--headless", action="store_true", help="Build applicable core tests without Qt")
    a = sub.add_parser("prepare")
    for name in ("map-zip", "test-zip", "out"):
        a.add_argument("--" + name, type=Path, required=True)
    a.add_argument("--fixture", type=Path, default=Path("tests/data/dynamic-d1.json"))
    r = sub.add_parser("run")
    for name in ("inputs", "solver", "build-receipt", "out"):
        r.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    try:
        {"build": build, "prepare": prepare, "run": run}[args.command](args)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
