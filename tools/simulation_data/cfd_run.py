"""WSL-only stdlib receipt writer for one fixed-version, single-core CFD case.

Run using the pre-registered Linux Python3.10.12. No shell interpolation,
no MPI, no commands from case data. Timeout/cancel kills the owned group.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import signal
import subprocess
import time


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("case symlinks forbidden")
        if p.is_file() and p.name != "receipt.json":
            result[p.relative_to(root).as_posix()] = sha(p)
    return result


def run_case(root):
    def cancel(signum, frame):
        # Repeated soft cancellation must not interrupt owned-child cleanup.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise InterruptedError("SIGTERM requested")

    previous = signal.signal(signal.SIGTERM, cancel)
    try:
        return _run_case(root)
    finally:
        signal.signal(signal.SIGTERM, previous)


def _run_case(root):
    root = Path(root).resolve(strict=True)
    if (root/"receipt.json").exists() or (root/"log.blockMesh").exists():
        raise ValueError("case already executed; prepare a new directory")
    receipt = {"status": "failed", "steps": [], "cores": 1,
               "helper_python": platform.python_version(), "helper_sha256": sha(__file__),
               "input_sha256": inventory(root)}
    env = dict(os.environ, WM_PROJECT_DIR="/usr/share/openfoam", FOAM_ETC="/usr/share/openfoam/etc",
               OMP_NUM_THREADS="1", WM_PROJECT_VERSION="v1912")
    started = time.monotonic()
    try:
        version = subprocess.run(["/usr/bin/dpkg-query", "-W", "-f=${Version}", "openfoam"],
                                 capture_output=True, text=True, check=True, timeout=10).stdout
        if version != "1912.200626-1":
            raise ValueError("wrong OpenFOAM version: "+version)
        receipt["openfoam_package"] = version
        receipt["binaries"] = {name: sha("/usr/bin/"+name)
                               for name in ("blockMesh","checkMesh","simpleFoam","postProcess")}
        for name, arguments in (("blockMesh", []), ("checkMesh", []), ("simpleFoam", []),
                                ("postProcess", ["-func","writeCellCentres","-latestTime"])):
            begin = time.monotonic()
            command = ["/usr/bin/"+name, "-case", str(root), *arguments]
            with (root/("log."+name)).open("x", encoding="utf-8") as log:
                child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                         env=env, start_new_session=True)
                try:
                    while child.poll() is None:
                        if time.monotonic()-started > 1800:
                            raise TimeoutError("case wall-time budget exceeded")
                        if (root/("log."+name)).stat().st_size > 64*1024*1024:
                            raise ValueError("solver log budget exceeded")
                        time.sleep(.2)
                except BaseException:
                    if child.poll() is None:
                        os.killpg(child.pid, signal.SIGTERM)
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            os.killpg(child.pid, signal.SIGKILL)
                            child.wait()
                    raise
            receipt["steps"].append({"name": name, "exit": child.returncode,
                                     "wall_s": time.monotonic()-begin})
            if child.returncode != 0:
                raise ValueError(name+" failed; see log")
            if name == "checkMesh" and "Mesh OK" not in (root/"log.checkMesh").read_text():
                raise ValueError("mesh quality gate failed")
        receipt["status"] = "complete"
    except BaseException as error:
        receipt["status"] = "failed"
        receipt["error"] = str(error)
        raise
    finally:
        receipt["wall_s"] = time.monotonic()-started
        receipt["peak_child_rss_KiB"] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        receipt["output_sha256"] = inventory(root)
        with (root/"receipt.json").open("x", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    run_case(parser.parse_args().case)
