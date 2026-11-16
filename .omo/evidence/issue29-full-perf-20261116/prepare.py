# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# How to run: use the fixed CPython 3.12.6 path in registration.json.
# Repository toolchain rules take precedence over installing script runtimes.
"""Build a fresh copy of the current candidate; preserve every command receipt."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Final

ROOT: Final = Path(__file__).resolve().parent
PROJECT: Final = ROOT.parents[2]
BUILD: Final = PROJECT / "build-issue29-full-perf-20261116"
TOOLS: Final = Path("/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin")
MONITOR: Final = PROJECT / ".omo/evidence/issue29-geometry-reuse-20261115/monitor_run.py"


def main() -> int:
    """Refuse reuse of an existing build; stop on a failed preparation stage."""
    BUILD.mkdir(exist_ok=False)
    commands = [
        ("configure", [str(TOOLS / "cmake"), "-S", str(PROJECT), "-B", str(BUILD),
                       "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DVEHICLE_DESKTOP=OFF",
                       "-DBUILD_TESTING=ON", "-DVEHICLE_INTERNAL_ORIGINAL_BODY=ON",
                       "-DVEHICLE_ENABLE_DESIGN_STUDY_TESTS=OFF", "-DVEHICLE_ENABLE_GTEST=OFF",
                       "-DVEHICLE_ENABLE_WORKBENCH_WORKER_TESTS=OFF",
                       "-DCMAKE_CXX_COMPILER=/Library/Developer/CommandLineTools/usr/bin/c++",
                       f"-DCMAKE_MAKE_PROGRAM={TOOLS / 'ninja'}",
                       "-DCMAKE_OSX_SYSROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk",
                       "-DCLANG_FORMAT_EXE:FILEPATH=/private/tmp/issue14-format-20261113/tool/clang_format/data/bin/clang-format"]),
        ("build", ["/usr/bin/caffeinate", "-i", str(TOOLS / "cmake"), "--build", str(BUILD), "--parallel", "2"]),
        ("format", [str(TOOLS / "cmake"), "--build", str(BUILD), "--target", "format-check"]),
    ]
    for label, command in commands:
        code = subprocess.run([sys.executable, "-I", "-B", str(MONITOR), str(ROOT / label), *command],
                              cwd=PROJECT, check=False).returncode
        print(f"{label}: exit {code}", flush=True)
        if code != 0:
            return code
    for label, selector in [("all", []), ("fast", ["-L", "^fast$"]), ("long", ["-L", "^long$"])]:
        command = [str(TOOLS / "ctest"), "--test-dir", str(BUILD), *selector, "--show-only=json-v1"]
        with (ROOT / f"registered-{label}.json").open("x") as output, (ROOT / f"registered-{label}.stderr").open("x") as error:
            code = subprocess.run(command, cwd=PROJECT, stdout=output, stderr=error, check=False).returncode
        (ROOT / f"registered-{label}.receipt.json").write_text(json.dumps({"argv": command, "exit": code}) + "\n")
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
