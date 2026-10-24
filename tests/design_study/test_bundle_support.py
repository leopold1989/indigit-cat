from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

from tests.design_study.test_report_support import ReportFixture
from tools.design_study.cli import main
from tools.design_study.report import write_report


class BundleFixture(ReportFixture):
    def setUp(self) -> None:
        super().setUp()
        execution = json.loads((self.study / "execution.json").read_text())
        start = json.loads((self.study / "execution-start.json").read_text())
        for case in execution["cases"]:
            folder = self.study / "cases" / case["case_id"]
            (folder / "execution.json").write_text(json.dumps(case), encoding="utf-8")
            process = case["process"]
            (folder / "intent.json").write_text(json.dumps({"case_id": case["case_id"], "argv": process["argv"],
                "cwd": process["cwd"], "wall_s": start["reservation"]["invocation_timeout_s"]}), encoding="utf-8")
            for name in ("stdout.log", "stderr.log"):
                (folder / name).write_bytes(b"")
        write_report(self.study, self.study / "review 中文.html")
        self.output = self.root / "bundle 中文"
        self.rights = self.root / "rights.json"
        self.write_rights()

    def write_rights(self) -> None:
        declaration = {"redistribution": "granted", "basis": "original_content",
                       "authority": "synthetic fixture author/operator", "terms": "Permission to redistribute this synthetic test content"}
        artifacts = [{"path": path.relative_to(self.study).as_posix(), "size_bytes": path.stat().st_size,
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **declaration}
                     for path in sorted(self.study.rglob("*")) if path.is_file()
                     and path.name not in {"bundle.json", "bundle-rights.json", "RECONSTRUCT.txt"}]
        study_identity = json.loads((self.study / "execution.json").read_text())["study_identity"]
        self.rights.write_text(json.dumps({"schema": "longitudinal-design-rights-1", "study_identity": study_identity,
                                          "operator": "software fixture operator", "metadata_rights": declaration,
                                          "artifacts": artifacts}), encoding="utf-8")

    def invoke(self, arguments: list[str]):
        stdout, stderr = StringIO(), StringIO()
        with patch("sys.argv", ["design-study", *arguments]), redirect_stdout(stdout), redirect_stderr(stderr):
            status = main()
        return status, stdout.getvalue(), stderr.getvalue()

    def create(self):
        from tools.design_study.bundle import create_bundle
        return create_bundle(self.study, self.output, self.rights)

    def tree(self, root: Path):
        return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in root.rglob("*") if path.is_file()}
