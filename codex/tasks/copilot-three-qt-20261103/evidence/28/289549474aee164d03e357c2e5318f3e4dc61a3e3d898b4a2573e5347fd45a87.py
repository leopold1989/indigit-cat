# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file> [format]
"""Source-only ownership, frozen predicate, grammar, formatting and hash evidence."""
from __future__ import annotations
import ast
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-renderer")
HERE = Path(__file__).resolve().parent
OWNED = {"include/vehicle/studio_assembly.hpp", "src/studio_assembly.cpp", "include/vehicle/studio_display.hpp", "src/studio_display.cpp", "include/vehicle/studio_geometry.hpp", "src/studio_geometry.cpp", "tests/studio_assembly_tests.cpp", "tests/studio_assembly_qa_test.py", "tests/studio_display_tests.cpp", "docs/design/DES-056-task8-domain-addendum.md"}


def main() -> int:
    assert datetime.now(timezone.utc) < datetime.fromisoformat("2026-11-03T07:04:35.002+00:00")
    base = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))
    contexts = []
    for p in Path("C:/Users/94720/.codex/sessions").rglob("*" + os.environ["CODEX_THREAD_ID"] + "*.jsonl"):
        with p.open(encoding="utf-8") as stream:
            for line in stream:
                r = json.loads(line)
                if r.get("type") == "turn_context":
                    contexts.append({"path": str(p), "timestamp": r["timestamp"], "model": r["payload"].get("model"), "effort": r["payload"].get("effort")})
    latest = max(contexts, key=lambda r: r["timestamp"])
    assert latest["model"] == "gpt-6-astra" and latest["effort"] == "high"
    snapshot = HERE / "source"
    snapshot.mkdir(exist_ok=True)
    changed, manifest, formatting, patch = [], [], [], []
    for row in base["sourceManifest"]:
        name = row["path"]
        before = (HERE / "baseline" / name.replace("/", "__")).read_bytes()
        after = (ROOT / name).read_bytes()
        assert hashlib.sha256(before).hexdigest() == row["sha256"]
        if before != after:
            assert name in OWNED, name
            changed.append(name)
            if name.endswith((".cpp", ".hpp")):
                spans = ["--lines=" + str(s + 1) + ":" + str(max(s + 1, e)) for tag, _a, _b, s, e in difflib.SequenceMatcher(None, before.decode("utf-8").splitlines(), after.decode("utf-8").splitlines(), autojunk=False).get_opcodes() if tag != "equal"]
                cmd = ["rtk", "R:/llvm/bin/clang-format.exe", *( ["-i"] if "format" in sys.argv[1:] else ["--dry-run", "--Werror"]), *spans, name]
                run = subprocess.run(cmd, cwd=ROOT, capture_output=True, check=False)
                formatting.append({"invocation": cmd, "exitCode": run.returncode, "stderr": run.stderr.decode("utf-8", errors="replace")})
                after = (ROOT / name).read_bytes()
            patch.extend(difflib.unified_diff(before.decode("utf-8").splitlines(True), after.decode("utf-8").splitlines(True), fromfile="before/" + name, tofile="coherent-construction/" + name))
        (snapshot / name.replace("/", "__")).write_bytes(after)
        manifest.append({"path": name, "beforeSha256": row["sha256"], "sha256": hashlib.sha256(after).hexdigest(), "bytes": len(after)})
    old = (HERE / "baseline/src__studio_geometry.cpp").read_text(encoding="utf-8")
    new = (ROOT / "src/studio_geometry.cpp").read_text(encoding="utf-8")
    assert old.split("bool materialDeadline", 1)[0] == new.split("bool materialDeadline", 1)[0]
    old_kernel = old.split("bool materialPair", 1)[1].split("bool materialConstruction", 1)[0]
    new_kernel = new.split("bool materialPair", 1)[1].split("bool materialConstruction", 1)[0]
    assert old_kernel.replace("unapproved wholly contained fixed material", "source patch inside target material") == new_kernel
    assert old.split("Vec studioWorldVertex", 1)[1] == new.split("Vec studioWorldVertex", 1)[1]
    a = (HERE / "baseline/src__studio_assembly.cpp").read_text(encoding="utf-8")
    b = (ROOT / "src/studio_assembly.cpp").read_text(encoding="utf-8")
    assert a.split("static AssemblyCaseConstruction", 1)[0] == b.split("static AssemblyCaseConstruction", 1)[0]
    assert a.split("std::vector<AssemblyClearance> assemblyMaterialClearances", 1)[1] == b.split("std::vector<AssemblyClearance> assemblyMaterialClearances", 1)[1]
    for path in [*HERE.glob("*.py"), ROOT / "tests/studio_assembly_qa_test.py"]:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    inputs = re.search(r"foreach\(display_input (.*?)\)", (ROOT / "CMakeLists.txt").read_text(encoding="utf-8"), re.S)[1].split()
    shas = {r["path"]: r["sha256"] for r in manifest}
    fingerprint = hashlib.sha256("".join(p + ":" + shas[p] + ";" for p in inputs).encode()).hexdigest()
    (HERE / "delta.patch").write_text("".join(patch), encoding="utf-8", newline="")
    report = {"scenario": "source-only scoped delta, frozen predicates/mechanism and syntax/format checks", "observedUtc": datetime.now(timezone.utc).isoformat(),
              "invocation": [sys.executable, *sys.argv], "cwd": str(ROOT), "route": latest, "changedPaths": changed, "sourceManifest": manifest,
              "sourceFingerprint": fingerprint, "predicatesUnchanged": True, "pairKernelUnchangedExceptNarrowDiagnosticWording": True,
              "exteriorGeometryUnchanged": True, "crankRodTimingAndContinuousClearancesUnchanged": True, "formatting": formatting,
              "pythonGrammar": "PASS", "compiled": False, "nativeRuns": 0, "qtRuns": 0, "browserRuns": 0,
              "passed": all(r["exitCode"] == 0 for r in formatting)}
    (HERE / "source-checks.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "changed": changed, "sourceFingerprint": fingerprint, "artifact": str(HERE / "source-checks.json")}))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
