from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from tools.design_study.paths import checked_path

ROOT = Path("C:/Users/leiwu/.codex/worktrees/e28d/indigit-cat")
OWNED = Path("C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-implementer.Vt0Jc3")
QA = OWNED / "native-cli-proof"
SOURCE = ROOT / ".omo/evidence/prototype-product-ten-rounds-20261023/r8/report/root-windows-copies"
SOLVER = Path("C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/build/ten-rounds-baseline/vehicle_cli.exe")
SDK = ("C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/qt/Tools/mingw1310_64/bin;"
       "C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/qt/6.8.3/mingw_64/bin")
assert checked_path(QA).is_relative_to(checked_path(OWNED)) and not QA.exists()
QA.mkdir()
environment = dict(os.environ)
environment["PATH"] = SDK + ";" + environment["PATH"]
records = []


def hashes(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*")) if path.is_file()}


def rights(study, path):
    grant = {"redistribution": "granted", "basis": "original_content",
             "authority": "repository synthetic QA authors and operator; software-only original-content declaration",
             "terms": "Permission to redistribute these self-authored synthetic native QA artifacts; no external measured data"}
    files = [{"path": relative, "sha256": digest, "size_bytes": (study / relative).stat().st_size, **grant}
             for relative, digest in hashes(study).items() if relative not in {"bundle.json", "bundle-rights.json", "RECONSTRUCT.txt"}]
    path.write_text(json.dumps({"schema": "longitudinal-design-rights-1", "study_identity": json.loads((study / "execution.json").read_text())["study_identity"],
                               "operator": "R9 implementation software QA operator", "metadata_rights": grant, "artifacts": files}), encoding="utf-8")


def cli(arguments, expected=0):
    command = [sys.executable, "-m", "tools.design_study", *map(str, arguments)]
    started = datetime.now(timezone.utc).isoformat()
    begin = time.monotonic()
    result = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, timeout=180, check=False)
    entry = {"argv": command, "cwd": str(ROOT), "started_utc": started, "elapsed_s": time.monotonic() - begin,
             "exit_code": result.returncode, "stdout": result.stdout.decode("utf-8"), "stderr": result.stderr.decode("utf-8")}
    records.append(entry)
    assert result.returncode == expected, entry
    return json.loads(entry["stdout"]) if result.returncode == 0 and "--help" not in arguments else None


originals = {name: hashes(SOURCE / name) for name in ("legacy", "ev")}
solver_hash = hashlib.sha256(SOLVER.read_bytes()).hexdigest()
assert solver_hash == "a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d"
results = {}
for name in ("legacy", "ev"):
    study = QA / (name + " owned source")
    shutil.copytree(SOURCE / name, study)
    grant = QA / (name + "-rights.json")
    rights(study, grant)
    package = QA / (name + " bundle 中文")
    created = cli(["bundle", "--study", study, "--output", package, "--rights", grant])
    moved = QA / (name + " moved 中文")
    assert checked_path(package).parent == checked_path(QA) and checked_path(moved).parent == checked_path(QA)
    package.rename(moved)
    hidden = QA / (name + " original unavailable")
    assert checked_path(study).parent == checked_path(QA) and checked_path(hidden).parent == checked_path(QA)
    study.rename(hidden)
    before = hashes(moved)
    verified = cli(["verify", "--bundle", moved])
    assert hashes(moved) == before
    results[name] = {"created": created, "moved_verified": verified, "files_before": before}
    if name == "legacy":
        replayed = cli(["replay", "--study", moved, "--solver", SOLVER])
        assert replayed["state"] == "reproduced" and replayed["invocations_remaining"] == 0
        cli(["verify", "--bundle", moved], 2)
        fresh = QA / "legacy-new-rights.json"
        rights(moved, fresh)
        repack = QA / "legacy repack 中文"
        result = cli(["bundle", "--study", moved, "--output", repack, "--rights", fresh])
        assert result["replay_consumed"] == replayed["invocations_consumed"] and result["replay_remaining"] == 0
        cli(["verify", "--bundle", repack])
        tampered = QA / "legacy tampered copy"
        shutil.copytree(repack, tampered)
        csv = next(tampered.glob("cases/*/result.csv"))
        csv.write_bytes(csv.read_bytes() + b"\n")
        cli(["verify", "--bundle", tampered], 2)
        results[name]["actual_native_replay"] = replayed
        results[name]["repack"] = result
    assert originals[name] == hashes(SOURCE / name)
for command in ("bundle", "verify"):
    cli([command, "--help"])
print(json.dumps({"schema": "r9-implementer-native-proof-1", "solver_sha256_current_measurement": solver_hash,
                  "native_source_commit": "64b096ecff7ff7f79b0549c781a0a4fd67de9eb5", "not_current_rebuild": True,
                  "runtime_path_prefix": SDK, "root_sources_unchanged": True, "results": results, "commands": records,
                  "retained_owned_resources": str(QA), "scientific_validation": "unvalidated"}, ensure_ascii=True, indent=2))
