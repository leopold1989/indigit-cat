import hashlib
import json
from pathlib import Path
import subprocess
import sys

from tools.design_study.report_render import render_report
from tools.design_study.report_snapshot import compose_report_snapshot

PRODUCT_FILES = ("tools/design_study/DESIGN.md", "tools/design_study/README.md", "tools/design_study/cli.py",
                 "tools/design_study/report.py", "tools/design_study/report_render.py", "tools/design_study/report_primitives.py",
                 "tools/design_study/report_style.py", "tools/design_study/report_sections.py", "tools/design_study/report_analysis.py",
                 "tests/design_study/test_report.py", "tests/design_study/test_report_html.py",
                 "tests/design_study/test_report_cli.py", "tests/design_study/test_report_support.py")


def hashes(root: Path):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


def invoke(study: Path, name: str):
    argv = [sys.executable, "-m", "tools.design_study", "report", "--study", str(study), "--output", str(study / name)]
    child = subprocess.run(argv, text=True, encoding="utf-8", capture_output=True, timeout=60, check=False)
    return {"argv": argv, "exit": child.returncode, "stdout": child.stdout, "stderr": child.stderr}


def main() -> None:
    evidence = Path(".omo/evidence/prototype-product-ten-rounds-20261023/r8/report")
    results = []
    for name in ("implementer native legacy 中文", "implementer native ev 中文", "implementer malicious text"):
        study = evidence / name
        before = hashes(study)
        result = invoke(study, "review-v4.html")
        assert result["exit"] == 0, result
        after = hashes(study)
        assert {key: value for key, value in after.items() if key != "review-v4.html"} == before
        snapshot = compose_report_snapshot(study)
        data = (study / "review-v4.html").read_bytes()
        assert data == render_report(snapshot)
        assert "未校准研究原型" in data.decode("utf-8", errors="strict")
        results.append(result | {"before": before, "after": after, "current_render_matches_cli_bytes": True,
                                 "index_sha256": snapshot.index_sha256, "case_count": len(snapshot.records.cases)})
        repeated = invoke(study, "review-v4.html")
        assert repeated["exit"] == 1 and hashes(study) == after, repeated
        results.append(repeated | {"unchanged": True})
    tampered = evidence / "implementer tampered native"
    before = hashes(tampered)
    rejected = invoke(tampered, "rejected-v4.html")
    assert rejected["exit"] == 2 and hashes(tampered) == before, rejected
    results.append(rejected | {"unchanged": True})
    print(json.dumps({"source_sha256": {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in PRODUCT_FILES},
                      "results": results, "native_launches": 0, "replay_launches": 0}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
