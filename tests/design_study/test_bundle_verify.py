import hashlib
import json
from unittest.mock import patch

from tests.design_study.test_bundle_support import BundleFixture
from tools.design_study.errors import StudyError


class BundleVerifyTests(BundleFixture):
    def test_moved_bundle_verifies_without_original_or_process_execution(self) -> None:
        self.create()
        moved = self.root / "moved 中文 bundle"
        self.assertTrue(self.output.resolve().is_relative_to(self.root.resolve()))
        self.assertTrue(moved.absolute().is_relative_to(self.root.resolve()))
        self.output.rename(moved)
        self.study.rename(self.root / "original unavailable")
        from tools.design_study.bundle import verify_bundle
        before = self.tree(moved)
        with patch("subprocess.Popen", side_effect=AssertionError("pure bundle verification cannot execute")):
            receipt = verify_bundle(moved)
        self.assertEqual(receipt.status, "verified")
        self.assertEqual(receipt.numerical_reproduction, "not_checked")
        self.assertEqual(self.tree(moved), before)

    def test_every_included_byte_missing_entry_or_extra_file_is_rejected(self) -> None:
        self.create()
        from tools.design_study.bundle import verify_bundle
        manifest = json.loads((self.output / "bundle.json").read_text())
        for entry in manifest["files"]:
            path = self.output / entry["path"]
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            with self.subTest(path=entry["path"]), self.assertRaises(StudyError):
                verify_bundle(self.output)
            path.write_bytes(original)
        (self.output / "unlisted.txt").write_bytes(b"not in manifest")
        with self.assertRaises(StudyError):
            verify_bundle(self.output)

    def test_manifest_references_cannot_escape_or_alias_or_repeat(self) -> None:
        self.create()
        from tools.design_study.bundle import verify_bundle
        path = self.output / "bundle.json"
        original = json.loads(path.read_text())
        for defect in ("traversal", "absolute", "duplicate", "case_alias", "missing_entry", "unknown_schema"):
            raw = json.loads(json.dumps(original))
            if defect == "traversal":
                raw["files"][0]["path"] = "../private"
            elif defect == "absolute":
                raw["files"][0]["path"] = "C:/private"
            elif defect == "duplicate":
                raw["files"].append(raw["files"][0])
            elif defect == "case_alias":
                raw["files"].append(raw["files"][0] | {"path": raw["files"][0]["path"].upper()})
            elif defect == "missing_entry":
                raw["files"].pop()
            else:
                raw["schema"] = "future"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with self.subTest(defect=defect), self.assertRaises(StudyError):
                verify_bundle(self.output)

    def test_missing_csv_or_stale_report_reject_creation(self) -> None:
        csv = self.csv()
        original = csv.read_bytes()
        csv.unlink()
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())
        csv.write_bytes(original)
        (self.study / "review 中文.html").write_bytes(b"<script>bad report</script>")
        self.write_rights()
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())

    def test_archived_external_paths_remain_inert_but_structure_is_checked(self) -> None:
        build = self.study / "build-receipt.json"
        raw = json.loads(build.read_text())
        raw["source_root"], raw["build_directory"] = "Z:/not present source", "Z:/not present build"
        build.write_text(json.dumps(raw), encoding="utf-8")
        execution = self.study / "execution.json"
        raw = json.loads(execution.read_text())
        raw["build_receipt_sha256"] = hashlib.sha256(build.read_bytes()).hexdigest()
        execution.write_text(json.dumps(raw), encoding="utf-8")
        from tools.design_study.report_render import render_report
        from tools.design_study.report_snapshot import compose_report_snapshot
        (self.study / "review 中文.html").write_bytes(render_report(compose_report_snapshot(self.study)))
        self.write_rights()
        with patch("subprocess.Popen", side_effect=AssertionError("archived paths cannot activate tools")):
            result = self.create()
        self.assertEqual(result.status, "verified")
