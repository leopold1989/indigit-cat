import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tests.design_study.test_report_support import ParsedReport, ReportFixture


class ReportPublicationTests(ReportFixture):
    def module(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.report"), "offline report publication missing")
        from tools.design_study import report
        return report

    def test_new_direct_child_html_preserves_sources_and_reports_actual_artifact(self) -> None:
        module = self.module()
        before = self.hashes()
        output = self.study / "工程 report.html"
        receipt = module.write_report(self.study, output)
        self.assertEqual(receipt.artifact.path, output.name)
        self.assertEqual(receipt.artifact.sha256, hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertEqual(receipt.artifact.size_bytes, output.stat().st_size)
        after = self.hashes()
        self.assertEqual({name: value for name, value in after.items() if name != output.name}, before)
        self.assertEqual(ParsedReport(output.read_bytes()).attributes("html", "lang"), ("zh-CN",))

    def test_existing_destination_is_never_overwritten(self) -> None:
        module = self.module()
        output = self.study / "review.html"
        output.write_bytes(b"prior user document")
        before = self.hashes()
        with self.assertRaises(FileExistsError):
            module.write_report(self.study, output)
        self.assertEqual(self.hashes(), before)

    def test_invalid_output_locations_leave_study_unchanged(self) -> None:
        module = self.module()
        for output in (self.root / "outside.html", self.study / "nested/new.html", self.study / "bad.txt",
                       self.study / "nested/../escape.html", self.study):
            with self.subTest(output=output):
                before = self.hashes()
                with self.assertRaises(StudyError):
                    module.write_report(self.study, output)
                self.assertEqual(self.hashes(), before)
                self.assertFalse((self.study / "nested").exists())

    def test_tampered_csv_cannot_publish_html(self) -> None:
        module = self.module()
        self.csv().write_bytes(self.csv().read_bytes() + b"\n")
        before = self.hashes()
        with self.assertRaises(StudyError):
            module.write_report(self.study, self.study / "review.html")
        self.assertEqual(self.hashes(), before)

    def test_unknown_result_schema_cannot_publish_html(self) -> None:
        module = self.module()
        path = self.csv().with_name(self.csv().name + ".manifest.json")
        raw = json.loads(path.read_text())
        raw["csv_schema"] = "future"
        path.write_text(json.dumps(raw), encoding="utf-8")
        before = self.hashes()
        with self.assertRaises(StudyError):
            module.write_report(self.study, self.study / "review.html")
        self.assertEqual(self.hashes(), before)

    def test_existing_directory_is_rejected_without_changes(self) -> None:
        module = self.module()
        output = self.study / "review.html"
        output.mkdir()
        before = self.hashes()
        with self.assertRaises(FileExistsError):
            module.write_report(self.study, output)
        self.assertEqual(self.hashes(), before)
        self.assertTrue(output.is_dir())

    def test_reparse_output_is_rejected_before_existing_file_handling(self) -> None:
        module = self.module()
        output = self.study / "review.html"
        output.write_bytes(b"preserved")
        lstat = Path.lstat
        def injected_reparse(path):
            info = lstat(path)
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400) if path == output else info
        with patch.object(Path, "lstat", injected_reparse), self.assertRaises(StudyError):
            module.write_report(self.study, output)
        self.assertEqual(output.read_bytes(), b"preserved")

    def test_oversize_html_rejected_before_creation(self) -> None:
        module = self.module()
        before = self.hashes()
        with patch.object(module, "MAX_HTML_BYTES", 128), self.assertRaises(StudyError) as raised:
            module.write_report(self.study, self.study / "review.html")
        self.assertEqual(raised.exception.code, ErrorCode.BUDGET)
        self.assertEqual(self.hashes(), before)

    def test_report_counts_against_frozen_disk_budget(self) -> None:
        module = self.module()
        from tools.design_study.report_snapshot import compose_report_snapshot
        snapshot = compose_report_snapshot(self.study)
        used = sum(path.stat().st_size for path in self.study.rglob("*") if path.is_file())
        (self.study / "retained.bin").write_bytes(b"x" * (snapshot.definition.limits.max_disk_bytes - used - 1))
        before = self.hashes()
        with self.assertRaises(StudyError) as raised:
            module.write_report(self.study, self.study / "review.html")
        self.assertEqual(raised.exception.code, ErrorCode.BUDGET)
        self.assertEqual(self.hashes(), before)

    def test_source_change_during_render_rejects_publication(self) -> None:
        module = self.module()
        render = module.render_report
        def render_then_change(snapshot):
            result = render(snapshot)
            self.csv().rename(self.csv().with_suffix(".omitted"))
            return result
        with patch.object(module, "render_report", side_effect=render_then_change), self.assertRaises(StudyError):
            module.write_report(self.study, self.study / "review.html")
        self.assertFalse((self.study / "review.html").exists())

    def test_sync_failure_cleans_only_new_partial_output(self) -> None:
        module = self.module()
        before = self.hashes()
        with patch.object(module.os, "fsync", side_effect=OSError("injected sync failure")), self.assertRaises(OSError):
            module.write_report(self.study, self.study / "review.html")
        self.assertEqual(self.hashes(), before)

    def test_destination_created_after_admission_is_preserved(self) -> None:
        module = self.module()
        output = self.study / "review.html"
        render = module.render_report
        def render_then_race(snapshot):
            data = render(snapshot)
            output.write_bytes(b"another writer")
            return data
        with patch.object(module, "render_report", side_effect=render_then_race), self.assertRaises(FileExistsError):
            module.write_report(self.study, output)
        self.assertEqual(output.read_bytes(), b"another writer")
