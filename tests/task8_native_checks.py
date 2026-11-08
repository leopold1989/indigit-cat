"""Owned std-only Task8 checks; no installs, drive aliases, Qt or historical binaries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.three_qa import OwnedJob


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, output, timeout, env):
    started = time.monotonic()
    timed_out = False
    log = b""
    creation_time = None
    failure = None
    cleanup_errors = []
    cleanup_owner = None
    unexpected_children = active_after_cleanup = 0
    with OwnedJob() as job:
        # Do not let Popen.__exit__ perform an unbounded wait on a root that
        # failed birth/assignment while still CREATE_SUSPENDED.
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW | 0x4)
        attached = False
        try:
            creation_time = job.birth(process)
            job.attach(process)
            attached = True
            try:
                log, _ = process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                job.stop()
                log, _ = process.communicate(timeout=5)
            unexpected_children = job.settle()
            if unexpected_children:
                job.stop()
            active_after_cleanup = job.active()
        except BaseException as error:
            failure = error
            # attach() can raise after assignment but before resume. Query this
            # fresh Job rather than assuming an exception means "unattached".
            try:
                owned = attached or job.active() > 0
            except Exception as cleanup_error:
                cleanup_errors.append(repr(cleanup_error))
                owned = True  # Job close is also kill-on-close.
            cleanup_owner = "owned-job" if owned else "unattached-root"
            try:
                if owned:
                    job.stop()
                elif process.poll() is None:
                    process.kill()  # Retained handle for this specific root PID.
                process.wait(timeout=5)
            except Exception as cleanup_error:
                cleanup_errors.append(repr(cleanup_error))
                # A Job API failure must not leave the retained root suspended.
                try:
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=5)
                except Exception as root_error:
                    cleanup_errors.append(repr(root_error))
            try:
                active_after_cleanup = job.active()
            except Exception as cleanup_error:
                cleanup_errors.append(repr(cleanup_error))
                active_after_cleanup = None
    # Kill-on-close has now run, even if the explicit Job cleanup API failed.
    # Close the read pipe only after descendants can no longer retain writers.
    if process.stdout is not None:
        process.stdout.close()
    code = 124 if timed_out else process.returncode
    if failure and not code:
        code = 1
    output.with_suffix(".log").write_bytes(log)
    receipt = {"command": command, "cwd": str(ROOT), "pid": process.pid,
               "exitCode": code, "timedOut": timed_out,
               "timeoutSeconds": timeout, "creationFileTime": creation_time,
               "executableSha256": digest(ROOT / command[0]),
               "unexpectedActiveDescendants": unexpected_children,
               "ownedJobActiveAfterCleanup": active_after_cleanup,
               "failure": repr(failure) if failure else None,
               "cleanupOwner": cleanup_owner, "cleanupErrors": cleanup_errors,
               "rootReturnCodeAfterCleanup": process.returncode,
               "elapsedS": time.monotonic() - started, "logSha256": hashlib.sha256(log).hexdigest()}
    output.with_suffix(".json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(log.decode("utf-8", errors="replace"), end="")
    print(json.dumps(receipt), flush=True)
    if failure:
        raise failure
    if code or unexpected_children or active_after_cleanup:
        raise SystemExit(code or 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--registration", type=Path, required=True)
    parser.add_argument("--build", required=True)
    parser.add_argument("--test", choices=["hotspot", "geometry", "display", "model", "controls", "assembly"], required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    os.chdir(ROOT)
    build = Path(args.build)
    output = Path(args.output)
    for path in (build, output):
        if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != ".omo":
            parser.error("build/output must be owned .omo-relative paths")
        path.mkdir(parents=True, exist_ok=False)
    registration = json.loads(args.registration.read_bytes())
    tools = {entry["name"]: entry for entry in registration["buildAndQaDependencies"]}
    compiler = tools["mingw-g++"]
    if digest(Path(compiler["path"])) != compiler["sha256"]:
        raise RuntimeError("registered compiler bytes changed")
    origin = Path(compiler["path"]).parent.parent
    local = Path(".omo/task8-toolchain")
    # MinGW ld cannot open Unicode absolute library paths on this machine.
    # Copy existing verified tools locally and use RELATIVE prefixes, not V:,
    # junctions, a different compiler, or a dependency installation.
    if not local.exists():
        for directory in ("bin", "lib", "libexec", "include", "x86_64-w64-mingw32"):
            shutil.copytree(origin / directory, local / directory)
    for directory in ("bin", "lib", "libexec", "include", "x86_64-w64-mingw32"):
        for original in (origin / directory).rglob("*"):
            if original.is_file():
                copied = local / original.relative_to(origin)
                if not copied.is_file() or digest(original) != digest(copied):
                    raise RuntimeError(f"tool copy differs: {copied}")
    env = dict(os.environ)
    env["PATH"] = str((ROOT / local / "bin").resolve()) + os.pathsep + env["PATH"]
    env["GCC_EXEC_PREFIX"] = local.as_posix() + "/lib/gcc/"
    assembly = ["include/vehicle/studio_assembly.hpp", "src/studio_assembly.cpp", "include/vehicle/studio_model.hpp"]
    geometry = ["include/vehicle/studio_geometry.hpp", "src/studio_geometry.cpp", "include/vehicle/studio_model.hpp"]
    display = ["include/vehicle/studio_display.hpp", "src/studio_display.cpp", "src/studio_display_export.cpp",
               "include/vehicle/display_parts.hpp", "include/vehicle/studio_model.hpp", "include/vehicle/studio_geometry.hpp",
               "src/studio_geometry.cpp", "include/vehicle/studio_assembly.hpp", "src/studio_assembly.cpp",
               "include/vehicle/neutral_body.hpp", "src/model_studio.cpp", "src/vehicle_scene.cpp",
               "src/model_studio.hpp", "src/vehicle_scene.hpp", "include/vehicle/tunnel_presentation.hpp", "CMakeLists.txt"]
    sha = lambda paths: hashlib.sha256(":".join(digest(Path(p)) for p in paths).encode()).hexdigest()
    definitions = [f'-DVEHICLE_STUDIO_ASSEMBLY_SHA256="{sha(assembly)}"',
                   f'-DVEHICLE_STUDIO_SOURCE_SHA256="{sha(geometry)}"',
                   '-DVEHICLE_STUDIO_DISPLAY_SHA256="' +
                   hashlib.sha256("".join(f"{p}:{digest(Path(p))};" for p in display).encode()).hexdigest() + '"']
    tests = {"hotspot": "tests/studio_material_hotspot_tests.cpp", "geometry": "tests/studio_geometry_tests.cpp",
             "display": "tests/studio_display_tests.cpp", "model": "tests/studio_model_tests.cpp",
             "controls": "tests/studio_assembly_tests.cpp", "assembly": "tests/studio_assembly_tests.cpp"}
    sources = ["src/common/sha256.cpp", "src/common/io.cpp", "src/studio_assembly.cpp",
               "src/studio_geometry.cpp", "src/studio_display.cpp", tests[args.test]]
    (build / "source-hashes.json").write_text(json.dumps({p: digest(Path(p)) for p in set(display + assembly + geometry + sources + [__file__, "tools/three_qa.py"])}, indent=2))
    binary = build / f"studio_{args.test}_tests.exe"
    command = [str(local / "bin/g++.exe"), "-std=c++20", "-O3", "-DNDEBUG", "-Wall", "-Wextra", "-Wpedantic",
               "-Iinclude", "-B" + local.as_posix() + "/bin/", *definitions, *sources, "-o", str(binary)]
    run(command, build / "compile", 120, env)
    print("BINARY_SHA256=" + digest(binary), flush=True)
    (build / "binary-hash.json").write_text(json.dumps({"path": str(binary), "sha256": digest(binary),
                                                      "compilerSha256": compiler["sha256"]}, indent=2))
    invocation = [str(binary)]
    if args.test != "hotspot":
        invocation.append(str(output / "raw"))
    if args.test == "controls":
        invocation.append("--material-controls")
    # The existing tools/three_qa.py Task8 full native contract is 120 s.
    # Local material controls retain their separate 60 s ceiling.
    run(invocation, output / "run", 120 if args.test == "assembly" else 60, env)


if __name__ == "__main__":
    main()
