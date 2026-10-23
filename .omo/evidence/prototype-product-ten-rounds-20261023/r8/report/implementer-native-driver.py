from dataclasses import asdict
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from tools.design_study.cli import plan_document
from tools.design_study.definition import load_definition
from tools.design_study.planning import make_plan
from tools.design_study.report_snapshot import compose_report_snapshot

BASE = Path.cwd()
EVIDENCE = BASE / ".omo/evidence/prototype-product-ten-rounds-20261023"
OUTPUT = EVIDENCE / "r8/report"
SOURCES = {"legacy": EVIDENCE / "r7/root native 中文 sensitivity",
           "ev": EVIDENCE / "r7/studies/implementer EV sensitivity"}


def hashes(root: Path):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


def invoke(study: Path, filename: str):
    argv = [sys.executable, "-m", "tools.design_study", "report", "--study", str(study), "--output", str(study / filename)]
    child = subprocess.run(argv, cwd=BASE, text=True, encoding="utf-8", capture_output=True, timeout=60, check=False)
    return {"argv": argv, "exit": child.returncode, "stdout": child.stdout, "stderr": child.stderr}


def main() -> None:
    source_before = {name: hashes(path) for name, path in SOURCES.items()}
    results = []
    archives = {}
    for name, source in SOURCES.items():
        study = OUTPUT / ("implementer native " + name + " 中文")
        shutil.copytree(source, study)
        before = hashes(study)
        snapshot = compose_report_snapshot(study)
        result = invoke(study, "review 中文.html")
        assert result["exit"] == 0, result
        receipt = json.loads(result["stdout"])
        after = hashes(study)
        assert {key: value for key, value in after.items() if key != receipt["artifact"]["path"]} == before
        results.append(result | {"before": before, "after": after, "snapshot_index": snapshot.index_sha256,
                                 "statuses": asdict(snapshot.statuses), "case_count": len(snapshot.records.cases),
                                 "sensitivity_states": [analysis.state for analysis in snapshot.sensitivities]})
        overwrite_before = hashes(study)
        overwrite = invoke(study, "review 中文.html")
        assert overwrite["exit"] == 1 and hashes(study) == overwrite_before, overwrite
        results.append(overwrite | {"unchanged": True})
        archives[name] = str(study)
    malicious = OUTPUT / "implementer malicious text"
    shutil.copytree(SOURCES["legacy"], malicious)
    definition_path = malicious / "definition.json"
    raw = json.loads(definition_path.read_text(encoding="utf-8"))
    injection = '<script>globalThis.reportInjected=true</script><img src="https://invalid.example/" onerror="alert(1)"> 中文'
    raw["title"] = raw["candidates"][0]["label"] = injection
    raw["baseline"]["mass-kg"]["reference"] = "https://invalid.example/" + injection
    definition_path.write_text(json.dumps(raw), encoding="utf-8")
    definition = load_definition(definition_path)
    (malicious / "plan.json").write_text(plan_document(make_plan(definition)), encoding="utf-8")
    for name in ("execution.json", "execution-start.json"):
        path = malicious / name
        metadata = json.loads(path.read_text(encoding="utf-8"))
        metadata["study_identity"] = definition.study_identity
        path.write_text(json.dumps(metadata), encoding="utf-8")
    before = hashes(malicious)
    result = invoke(malicious, "review.html")
    assert result["exit"] == 0, result
    after = hashes(malicious)
    assert {key: value for key, value in after.items() if key != "review.html"} == before
    results.append(result | {"before": before, "after": after, "classification": "synthetic software metadata over unchanged native CSV; not a pre-run scientific target"})
    tampered = OUTPUT / "implementer tampered native"
    shutil.copytree(SOURCES["ev"], tampered)
    execution = json.loads((tampered / "execution.json").read_text(encoding="utf-8"))
    csv = tampered / execution["cases"][0]["csv"]
    csv.write_bytes(csv.read_bytes() + b"\n")
    before = hashes(tampered)
    result = invoke(tampered, "rejected.html")
    assert result["exit"] == 2 and hashes(tampered) == before, result
    results.append(result | {"before": before, "unchanged": True})
    help_argv = [sys.executable, "-m", "tools.design_study", "report", "--help"]
    help_result = subprocess.run(help_argv, cwd=BASE, text=True, encoding="utf-8", capture_output=True, timeout=30, check=False)
    assert help_result.returncode == 0
    assert {name: hashes(path) for name, path in SOURCES.items()} == source_before
    print(json.dumps({"utc": datetime.now(UTC).isoformat(), "results": results, "archives": archives,
                      "original_sources_before_and_after": source_before, "originals_unchanged": True,
                      "help": {"argv": help_argv, "exit": help_result.returncode, "stdout": help_result.stdout, "stderr": help_result.stderr},
                      "native_launches": 0, "replay_launches": 0, "browser_qa": "root-owned Vessel; not claimed by this driver"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
