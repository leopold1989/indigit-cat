#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# Run: python3 tools/issue27_a5_diagnose.py [--root REPO] [--build BUILD]
"""Reproduce Task 16 A5 and run isolated controls; keep raw output outside the repo."""
from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from csv import DictReader
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import mkdtemp

from issue27_a5_controls import compile_commands, integrator_source, probe_source

ARCHIVE = ".omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112"


def receipt(path: Path) -> tuple[int, str]:
    with path.open("rb") as stream:
        return path.stat().st_size, file_digest(stream, "sha256").hexdigest()


def verify_archive(archive: Path) -> None:
    for name in ("frozen-inputs.sha256", "repeat.sha256"):
        for line in (archive / name).read_text().splitlines():
            digest, relative = line.split(maxsplit=1)
            if name == "repeat.sha256" and not relative.startswith("formal-417/"):
                continue
            if receipt(archive / relative)[1] != digest:
                raise RuntimeError(f"archived evidence hash mismatch: {relative}")


def run(
    argv: Sequence[str | Path], log: Path, cwd: Path, env: Mapping[str, str] | None = None,
) -> int:
    argv = [str(arg) for arg in argv]
    stdout, stderr = log.with_suffix(".stdout"), log.with_suffix(".stderr")
    with stdout.open("wb") as out, stderr.open("wb") as err:
        rc = subprocess.run(argv, cwd=cwd, env=env, stdout=out, stderr=err, check=False).returncode
    log.with_suffix(".json").write_text(json.dumps({
        "argv": argv, "cwd": str(cwd), "exit": rc, "stdout": receipt(stdout), "stderr": receipt(stderr),
        "controls": {k: v for k, v in (env or {}).items() if k.startswith("A5_")},
    }, indent=2) + "\n")
    print(f"{log.name}: exit {rc}", flush=True)
    if rc:
        print(stderr.read_text(errors="replace")[-1500:], file=sys.stderr, flush=True)
    return rc


def checked(argv: Sequence[str | Path], log: Path, cwd: Path) -> None:
    if run(argv, log, cwd):
        raise RuntimeError(f"failed: {log}.json")


def root_estimates(trace: Path) -> list[float]:
    """Four-point local interpolant of fine accepted endpoint gamma; collapse rear duplicates."""
    ends = [[float(v) for v in line.split(",")[1:]] for line in trace.read_text().splitlines()
            if line.startswith("STEP,4,")]
    times = [ends[0][1], *(row[2] for row in ends)]
    roots = []
    for wheel in range(4):
        values = [ends[0][3 + wheel], *(row[12 + wheel] for row in ends)]
        crossing, = (i for i in range(len(times) - 1) if values[i] < 0 <= values[i + 1])
        ids = range(crossing - 1, crossing + 3)

        def interpolate(t: float) -> float:
            total = 0.
            for i in ids:
                term = values[i]
                for j in ids:
                    if i != j:
                        term *= (t - times[j]) / (times[i] - times[j])
                total += term
            return total

        left, right = times[crossing:crossing + 2]
        for _ in range(32):
            mid = (left + right) / 2
            if interpolate(mid) < 0:
                left = mid
            else:
                right = mid
        roots.append((left + right) / 2)
    return sorted(set(roots))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--build", type=Path, help="reuse a headless CMake build directory")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--cmake", default="cmake")
    parser.add_argument("--ninja", default="ninja")
    parser.add_argument("--clang-format", type=Path, help="compiler for the optional repository format-check")
    parser.add_argument("--full-ctest", action="store_true", help="run the full suite in a disposable checkout")
    args = parser.parse_args()
    root = args.root.resolve()
    work = Path(mkdtemp(prefix="issue27-runs-", dir="/tmp")).resolve()
    if work.is_relative_to(root):
        raise RuntimeError("temporary directory must be outside the checkout")
    print(work, flush=True)
    build = (args.build or work / "build").resolve()
    archive = root / ARCHIVE
    verify_archive(archive)
    if build.is_relative_to(root):
        raise RuntimeError("choose a build directory outside the checkout")
    cmake, ninja = (shutil.which(command) for command in (args.cmake, args.ninja))
    if not cmake or not ninja:
        raise RuntimeError("CMake and Ninja are required")
    ctest = Path(cmake).with_name("ctest")
    (work / "platform.txt").write_text(f"{platform.platform()}\nPython {platform.python_version()}\nRelease; Qt off\n")
    for item, cmd in {"head": ["git", "rev-parse", "HEAD"], "status": ["git", "status", "--short"],
                      "cmake": [cmake, "--version"], "ninja": [ninja, "--version"]}.items():
        checked(cmd, work / item, root)
    flags = [f"-DCLANG_FORMAT_EXE={args.clang_format.resolve()}"] if args.clang_format else []
    checked([cmake, "-S", root, "-B", build, "-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={ninja}",
             "-DVEHICLE_DESKTOP=OFF", "-DBUILD_TESTING=ON", "-DCMAKE_BUILD_TYPE=Release",
             "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", *flags], work / "configure", root)
    checked([cmake, "--build", build, "-j", str(args.jobs)], work / "build", root)
    link, = (line for line in subprocess.check_output(
        [ninja, "-C", str(build), "-t", "commands", "vehicle_prototype_session_tests"], text=True,
    ).splitlines() if " -o vehicle_prototype_session_tests " in line)
    orig, diag = work / "original-probe", work / "diagnostic-probe"
    orig.mkdir()
    diag.mkdir()
    for fixture in [archive / "joint_probe.cpp", *archive.glob("*.inc")]:
        shutil.copyfile(fixture, orig / fixture.name)
    commands = compile_commands(build, link, orig, orig / "joint_probe.cpp", None)
    checked([commands[0][0], "--version"], work / "compiler", root)
    for i, command in enumerate(commands):
        checked(command, work / f"compile-original-{i}", build)
    commands = compile_commands(build, link, diag, probe_source(archive, diag), integrator_source(root, diag))
    for i, command in enumerate(commands):
        checked(command, work / f"compile-diagnostic-{i}", build)
    env = {k: v for k, v in os.environ.items() if not k.startswith("A5_")}

    def trial(label: str, mode: str, mesh: str = "", sub: int = 32, joins: str = "", replay: str = "", wide: bool = False) -> int:
        out = work / label
        out.mkdir()
        binary = orig if label == "fresh-417" else diag
        return run([binary / "joint_probe", out, "417", mode], work / label, root, {
            **env, "A5_MESH": mesh, "A5_SUBDIVISIONS": str(sub), "A5_CAMBER_JOINS": joins, "A5_REPLAY_DIR": replay,
            **({"A5_WIDE_SUM": "1"} if wide else {}),
        })

    trials = [
        ("fresh-417", "a5"), ("trace-417", "a5"), ("initial-only", "initial"),
        ("tight", "tight"), ("half-public", "half-public"),
        ("no-camber-cusp", "no-camber-cusp"), ("nested", "fixed", "fixed"),
        ("offset", "fixed-offset", "offset"), ("reference", "reference", "fixed", 64),
    ]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = [pool.submit(trial, *case) for case in trials]
        test_pattern = [] if args.full_ctest else ["-R", r"^prototype_(session|recording|electrical|thermal)\."]
        tests = pool.submit(run, [ctest, "--test-dir", build, "--output-on-failure", "--no-tests=error",
                                 "-j", str(args.jobs), *test_pattern], work / "ctest", root)
        fmt = pool.submit(run, [cmake, "--build", build, "--target", "format-check"], work / "format-check", root
                          ) if args.clang_format else None
        if pending[1].result() == 0:
            roots = root_estimates(work / "trace-417.stderr")
            joins = " ".join(format(t, ".17g") for t in roots)
            replay = work / "replay-mesh"
            replay.mkdir()
            with (work / "trace-417/actual-step-history.csv").open(newline="") as stream:
                trace = list(DictReader(stream))
            for level, divisor in zip(("h", "h2", "h4"), (1, 2, 4), strict=True):
                (replay / str(divisor)).write_text("\n".join(
                    f'{r["time_s"]} {r["h_s"]}' for r in trace if r["level"] == level and r["decision"] == "accepted"
                ) + "\n")
            event_trials = [
                ("camber-joins", "a5", "", 32, joins, ""),
                ("mesh-replay", "a5", "replay", 32, "", str(replay)),
                ("mesh-split-joins", "a5", "replay", 32, joins, str(replay)),
                ("mesh-wide-sum", "a5", "replay", 32, "", str(replay), True),
            ]
            event_runs = [pool.submit(trial, *case) for case in event_trials]
            pending.extend(event_runs)
            trials.extend(event_trials)
        results = [f.result() for f in pending]
        validation = [tests.result()] + ([fmt.result()] if fmt else [])
    for label in ["fresh-417", "trace-417", *(case[0] for case in trials[2:])]:
        directory = work / label
        if not all((directory / f"{level}.csv").exists() for level in ("h", "h2", "h4")):
            continue
        checked([sys.executable, archive / "audit-vector.py", directory, directory / "vector.json"],
                work / f"audit-{label}", root)
    if not any(results):
        results.append(run([sys.executable, Path(__file__).with_name("issue27_a5_analyze.py"), archive, work],
                           work / "analysis", root))
    files = sorted(path for path in work.rglob("*") if path.is_file() and not path.is_relative_to(build))
    (work / "manifest.json").write_text(json.dumps({
        "archived": {str(path.relative_to(archive)): receipt(path) for path in
                     sorted((archive / "formal-417").iterdir()) if path.is_file()},
        "run": {str(path.relative_to(work)): receipt(path) for path in files},
        "diagnostic_tools": {path.name: receipt(path) for path in sorted(Path(__file__).parent.glob("issue27_a5_*.py"))},
        "original_fixture_manifest": sha256((archive / "frozen-inputs.sha256").read_bytes()).hexdigest(),
    }, indent=2) + "\n")
    print(f"Raw data and command receipts: {work}")
    if any([*results, *validation]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
