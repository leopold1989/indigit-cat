"""Compare two vehicle_cli builds in one environment. Keep both runs in a new evidence directory."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Final

from prototype_session_cases import Rejection, write_case

DATA: Final = Path(__file__).resolve().parent / "data"
PROTOTYPE: Final = DATA / "prototype"
CASES: Final = (
    "ice-assumed",
    "ev-assumed",
    "mechanical-electrical",
    "mechanical-thermal",
    "mechanical-electrical-thermal",
    "joint-constant-electrical",
    "joint-constant-coupled",
    "joint-pure-cooling",
    "joint-rejection",
    "joint-temp-290",
    "joint-temp-310",
)
STUDIES: Final = ("study-small", "joint-study")
# Empty EDU time caused undefined behavior on main. Its exit-2 contract has a separate test.
REJECTIONS: Final = tuple(case for case in Rejection if case is not Rejection.EMPTY_TORQUE)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_inputs(root: Path) -> None:
    root.mkdir()
    ev = PROTOTYPE / "definition-ev.json"
    (root / ev.name).write_bytes(ev.read_bytes())
    source = (PROTOTYPE / "mechanical-electrical.json").read_text(encoding="utf-8")
    (root / "relative.json").write_text(source, encoding="utf-8")
    for case in REJECTIONS:
        write_case(case, PROTOTYPE, root / f"{case.value}.json")
    config = json.loads(source)
    config["definitionPath"] = "oversized.json"
    (root / "large-definition.json").write_text(json.dumps(config), encoding="utf-8")
    (root / "oversized.json").write_bytes(b" " * (256 * 1024 + 1))
    (root / "large-config.json").write_bytes(b" " * (1024 * 1024 + 1))


def run_suite(cli: Path, work: Path) -> int:
    work.mkdir()
    inputs = work.parent / "原型 inputs"
    transcript = work / "commands.jsonl"
    count = 0

    def check(expected: int, *args: str | Path) -> None:
        nonlocal count
        result = subprocess.run([cli, *args], cwd=work, capture_output=True, check=False)
        entry = [list(map(str, args)), result.returncode, result.stdout.hex(), result.stderr.hex()]
        with transcript.open("a", encoding="utf-8") as stream:
            print(json.dumps(entry), file=stream)
        count += 1
        if result.returncode != expected:
            raise SystemExit(f"{cli} {args}: expected {expected}, got {result.returncode}: {result.stderr!r}")

    for name in CASES:
        check(
            0,
            "--model",
            "prototype",
            "--prototype-config",
            PROTOTYPE / f"{name}.json",
            "--output",
            f"{name}.csv",
        )
        check(0, "--replay", f"{name}.csv.manifest.json")
    for name in STUDIES:
        check(0, "--prototype-study", PROTOTYPE / f"{name}.json", "--output-dir", name)
        manifest = f"{name}/study.manifest.json"
        check(0, "--prototype-report", manifest, "--report-output", f"{name}.html")
        check(0, "--prototype-bundle", manifest, "--output-dir", f"{name}-bundle")
    for model in ("legacy", "extended"):
        for powertrain in ("electric", "combustion"):
            csv = f"{model}-{powertrain}.csv"
            check(
                0,
                "--model",
                model,
                "--powertrain",
                powertrain,
                "--duration",
                "0.02",
                "--output",
                csv,
            )
            check(0, "--replay", csv + ".manifest.json")
    check(
        0,
        "--model",
        "dynamic",
        "--dynamic-config",
        DATA / "dynamic-d1.json",
        "--output",
        "dynamic.csv",
    )
    check(0, "--replay", "dynamic.csv.manifest.json")
    check(0, "--help")
    check(0, "--road-load", "100,0,0", "--cycle-energy", DATA / "sample-cycle.txt", "--mass", "1000")
    check(
        0,
        "--compare-dir",
        "paired",
        "--model",
        "legacy",
        "--cda-a-m2",
        "0.4",
        "--cda-b-m2",
        "0.9",
        "--duration",
        "0.0135",
    )
    check(
        0,
        "--report-a",
        "legacy-electric.csv.manifest.json",
        "--report-b",
        "legacy-combustion.csv.manifest.json",
        "--report-html",
        "实验 report.html",
    )
    check(3, "--report-a", "missing.json", "--report-html", "missing.html")
    check(2, "--选项", "1")
    check(2, "--duration", "１")
    for model in ("dynamic", "prototype"):
        check(2, "--model", model, f"--{model}-config", "", "--output", "bad.csv")
    check(
        0,
        "--output",
        "--前导 dash.csv",
        "--prototype-config",
        inputs / "relative.json",
        "--model",
        "prototype",
    )

    run = ("--model", "prototype", "--prototype-config")
    output = "相对路径 test.csv"
    check(0, *run, inputs / "relative.json", "--output", output)
    saved = (work / output).read_bytes()
    check(3, *run, inputs / "relative.json", "--output", output)
    if (work / output).read_bytes() != saved:
        raise SystemExit("existing output changed")
    check(0, "--replay", output + ".manifest.json")
    (work / output).write_bytes(saved + b"\n")
    check(1, "--replay", output + ".manifest.json")
    (work / output).write_bytes(saved)
    for label in (*(case.value for case in REJECTIONS), "large-config", "large-definition"):
        check(
            3 if label.startswith("large-") else 2,
            *run,
            inputs / f"{label}.json",
            "--output",
            "bad.csv",
        )
        if (work / "bad.csv").exists() or (work / "bad.csv.manifest.json").exists():
            raise SystemExit(f"{label}: rejected configuration published artifacts")
    return count


def inventory(root: Path) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())


def compare(reference: Path, candidate: Path, root: Path) -> None:
    root.mkdir()
    make_inputs(root / "原型 inputs")
    inputs = [PROTOTYPE / f"{name}.json" for name in (*CASES, *STUDIES, "definition-ice", "definition-ev")]
    inputs.extend((DATA / "dynamic-d1.json", DATA / "sample-cycle.txt"))
    inputs += sorted((root / "原型 inputs").glob("*.json"))
    with (root / "inputs.sha256").open("w", encoding="utf-8") as stream:
        for path in [reference, candidate, *inputs]:
            print(sha256(path), path, file=stream)

    # The same absolute output path keeps CLI diagnostics and embedded paths comparable.
    work = root / "run"
    before, after = root / "baseline", root / "candidate"
    count = run_suite(reference, work)
    work.rename(before)
    run_suite(candidate, work)
    work.rename(after)
    files = inventory(before)
    other = inventory(after)
    if files != other:
        raise SystemExit(f"artifact set differs: {sorted(set(files) ^ set(other))}")
    with (root / "outputs.sha256").open("w", encoding="utf-8") as stream:
        for name in files:
            if (before / name).read_bytes() != (after / name).read_bytes():
                raise SystemExit(f"byte mismatch: {name}")
            print(sha256(before / name), name, file=stream)
    with (root / "cross-replay.log").open("wb") as log:
        for name in CASES:
            subprocess.run(
                [candidate, "--replay", before / f"{name}.csv.manifest.json"],
                check=True,
                stdout=log,
                stderr=log,
            )
    print(
        f"PASS: {count} CLI invocations per build, {len(files)} identical files including transcript, "
        f"{len(CASES)} baseline manifests replayed by candidate"
    )


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: prototype_session_equivalence.py BASELINE_CLI CANDIDATE_CLI NEW_DIRECTORY")
    compare(
        Path(sys.argv[1]).resolve(strict=True),
        Path(sys.argv[2]).resolve(strict=True),
        Path(sys.argv[3]).resolve(),
    )
