import hashlib
import json
from pathlib import Path

from tools.design_study.report_render import render_report
from tools.design_study.report_snapshot import compose_report_snapshot

PRODUCT_FILES = ("tools/design_study/DESIGN.md", "tools/design_study/README.md", "tools/design_study/cli.py",
                 "tools/design_study/report.py", "tools/design_study/report_render.py", "tools/design_study/report_primitives.py",
                 "tools/design_study/report_style.py", "tools/design_study/report_sections.py", "tools/design_study/report_analysis.py",
                 "tests/design_study/test_report.py", "tests/design_study/test_report_html.py",
                 "tests/design_study/test_report_cli.py", "tests/design_study/test_report_support.py")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    evidence = Path(".omo/evidence/prototype-product-ten-rounds-20261023/r8/report")
    reports = []
    for name, filename in (("implementer native legacy 中文", "review 中文.html"),
                           ("implementer native ev 中文", "review 中文.html"), ("implementer malicious text", "review.html")):
        study = evidence / name
        snapshot = compose_report_snapshot(study)
        data = render_report(snapshot)
        existing = (study / filename).read_bytes()
        assert data == existing, "current renderer differs from actual CLI-generated HTML"
        decoded = existing.decode("utf-8", errors="strict")
        assert "未校准研究原型" in decoded and "\ufffd" not in decoded
        reports.append({"path": str(study / filename), "sha256": sha(study / filename), "bytes": len(existing),
                        "index_sha256": snapshot.index_sha256, "current_render_matches_cli_bytes": True, "strict_utf8": True})
    print(json.dumps({"source_sha256": {name: sha(Path(name)) for name in PRODUCT_FILES}, "reports": reports,
                      "native_cli_proof_sha256": sha(evidence / "implementer-native-cli.json"),
                      "native_launches": 0, "publication_repeated": False}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
