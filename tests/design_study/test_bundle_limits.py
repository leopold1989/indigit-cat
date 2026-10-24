import json
from unittest.mock import patch

from tests.design_study.test_bundle_support import BundleFixture
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.paths import scan_tree
from tools.design_study.report_render import render_report
from tools.design_study.report_snapshot import compose_report_snapshot


class BundleLimitTests(BundleFixture):
    def test_generated_wrapper_bytes_count_against_frozen_disk_budget(self) -> None:
        raw = json.loads((self.study / "definition.json").read_text())
        raw["limits"]["max_disk_bytes"] = 700000
        self.synthetic_envelope(raw)
        start = self.study / "execution-start.json"
        record = json.loads(start.read_text())
        record["limits"] = raw["limits"]
        start.write_text(json.dumps(record), encoding="utf-8")
        (self.study / "review 中文.html").write_bytes(render_report(compose_report_snapshot(self.study)))
        current = sum(path.stat().st_size for path in self.study.rglob("*") if path.is_file())
        first_log = next(self.study.glob("cases/*/stdout.log"))
        first_log.write_bytes(b"x" * (700000 - current - 1))
        self.assertLess(sum(path.stat().st_size for path in self.study.rglob("*") if path.is_file()), 700000)
        self.write_rights()
        with self.assertRaises(StudyError) as result:
            self.create()
        self.assertEqual(result.exception.code, ErrorCode.BUDGET)
        self.assertFalse(self.output.exists())

    def test_oversize_rights_and_tree_entry_limits_reject_without_output(self) -> None:
        self.rights.write_bytes(b" " * 16777217)
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())
        with patch("tools.design_study.paths.MAX_TREE_ENTRIES", 1), self.assertRaises(StudyError):
            scan_tree(self.study, 16777216)
        with patch("tools.design_study.paths.MAX_BUNDLE_FILES", 1), self.assertRaises(StudyError):
            scan_tree(self.study, 16777216)

    def test_per_case_execution_receipt_cannot_disagree_with_top_level(self) -> None:
        path = next(self.study.glob("cases/*/execution.json"))
        raw = json.loads(path.read_text())
        raw["status"] = "failed"
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.write_rights()
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())

    def test_missing_manifest_and_unknown_native_schema_reject(self) -> None:
        path = self.csv().with_name("result.csv.manifest.json")
        original = path.read_bytes()
        path.unlink()
        with self.assertRaises(StudyError):
            self.create()
        path.write_bytes(original)
        raw = json.loads(original)
        raw["csv_schema"] = "unknown-native-version"
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.write_rights()
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())

    def test_verify_cli_is_pure_and_help_is_available(self) -> None:
        self.create()
        before = self.tree(self.output)
        status, stdout, stderr = self.invoke(["verify", "--bundle", str(self.output)])
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["status"], "verified")
        self.assertEqual(before, self.tree(self.output))
        for command in ("bundle", "verify"):
            with self.assertRaises(SystemExit) as result:
                self.invoke([command, "--help"])
            self.assertEqual(result.exception.code, 0)
        (self.output / "bundle.json").write_bytes(b"not json")
        status, _, stderr = self.invoke(["verify", "--bundle", str(self.output)])
        self.assertEqual(status, 2)
        self.assertIn("error", json.loads(stderr))
