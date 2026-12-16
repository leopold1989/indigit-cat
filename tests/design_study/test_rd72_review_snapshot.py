"""Invocation-local evidence reuse and real file-change rejection, without a solver."""

from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
import unittest
from unittest.mock import patch

from tests.design_study.test_road_load import create_study
from tests.design_study.test_rd72_answer_request import fill_request, snapshot
from tools.design_study.integrity import inspect_study
from tools.design_study.record_io import encoded_index
from tools.design_study.road_load_brief import _brief_text, print_road_load_brief
from tools.qa import rd72_answer_check as check
from tools.qa import rd72_answer_review as review
from tools.qa import rd72_request_evidence as evidence
from tools.qa.rd72_answer_request import make_request


class ReviewSnapshotTests(unittest.TestCase):
    def setUp(self):
        output = os.environ.get("RD72_REVIEW_EVIDENCE")
        if output:
            self.root = Path(mkdtemp(prefix=self._testMethodName + "-", dir=output))
        else:
            temp = TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.root = Path(temp.name)
        self.study = create_study(self.root)
        self.request = make_request(self.study, "s20-10")
        self.answer = self.root / "answer.json"
        self.answer.write_text(json.dumps(fill_request(self.request)), encoding="utf-8")

    def assert_changed(self, action, *, after_evaluation=False):
        out, err = StringIO(), StringIO()
        original = review._evaluate_brief if after_evaluation else review._read_answer

        def changed(*args):
            value = original(*args)
            action()
            return value

        point = "_evaluate_brief" if after_evaluation else "_read_answer"
        with patch.object(review, point, side_effect=changed), redirect_stdout(out), redirect_stderr(err):
            code = review.main(["--study", str(self.study), "--scenario-id", "s20-10", "--answer", str(self.answer)])
        self.assertEqual((code, out.getvalue()), (5, ""))
        self.assertEqual(json.loads(err.getvalue()), {"schema": review.SCHEMA, "status": "rejected",
                                                     "error": {"classification": "invalid_evidence"}})
        if os.environ.get("RD72_REVIEW_EVIDENCE"):
            (self.root / "rejection.json").write_text(err.getvalue(), encoding="utf-8")

    def test_one_checked_source_per_review_and_original_decimal_projection(self):
        summary, archive = evidence.read_evidence(self.study)
        chunks = []
        print_road_load_brief(self.study, lambda text, _name: chunks.append(text))
        self.assertEqual(_brief_text(summary, archive), chunks[0])
        parsed = check._parse_brief(chunks[0])
        self.assertIsInstance(parsed["comparisons"][2]["savings_W"]["lighter"], Decimal)
        before = snapshot(self.study)
        with (patch.object(evidence, "read_evidence", wraps=evidence.read_evidence) as reads,
              patch.object(evidence, "_checked_inputs", wraps=evidence._checked_inputs) as checked,
              patch.object(check, "_load_brief", side_effect=AssertionError("duplicate brief read"))):
            for _ in range(2):
                payload, code = review.review(self.study, "s20-10", self.answer)
                self.assertEqual((code, payload["status"]), (0, "supported"))
            self.assertEqual((reads.call_count, checked.call_count), (2, 2))
        self.assertEqual(before, snapshot(self.study))

    def test_next_invocation_rereads_corrupted_evidence(self):
        self.assertEqual(review.review(self.study, "s20-10", self.answer)[1], 0)
        case = self.request["cases"]["baseline"]["case_id"]
        csv = self.study / "cases" / case / "result.csv"
        original = csv.read_bytes()
        csv.write_bytes(original + b"PRIVATE_CORRUPTION\n")
        with self.assertRaises(review.ReviewError) as caught:
            review.review(self.study, "s20-10", self.answer)
        self.assertEqual(caught.exception.classification, "invalid_evidence")
        csv.write_bytes(original)
        self.assertEqual(review.review(self.study, "s20-10", self.answer)[1], 0)

    def test_same_size_csv_change_with_restored_mtime_during_answer_read(self):
        case = self.request["cases"]["baseline"]["case_id"]
        csv = self.study / "cases" / case / "result.csv"
        original, info = csv.read_bytes(), csv.stat()

        def alter():
            changed = original.replace(b"-20", b"-21", 1)
            self.assertNotEqual(original, changed)
            self.assertEqual(len(original), len(changed))
            csv.write_bytes(changed)
            os.utime(csv, ns=(info.st_atime_ns, info.st_mtime_ns))

        self.assert_changed(alter)

    def test_definition_identity_drift_after_evaluation(self):
        definition = self.study / "definition.json"
        original = definition.read_bytes()

        def alter():
            value = json.loads(original)
            value["title"] += " changed"
            definition.write_text(json.dumps(value), encoding="utf-8")

        self.assert_changed(alter, after_evaluation=True)

    def test_manifest_disappears_during_answer_read(self):
        case = self.request["cases"]["baseline"]["case_id"]
        manifest = self.study / "cases" / case / "result.csv.manifest.json"
        self.assert_changed(manifest.unlink)

    def test_sealed_index_tamper_and_deletion_during_answer_read(self):
        data = encoded_index(inspect_study(self.study))
        directory = self.study / "indexes"
        directory.mkdir()
        index = directory / (hashlib.sha256(data).hexdigest() + ".json")
        for delete in (False, True):
            with self.subTest(delete=delete):
                index.write_bytes(data)
                self.assert_changed(index.unlink if delete else lambda: index.write_bytes(data + b" "))

    def test_replay_tree_addition_during_answer_read(self):
        def alter():
            directory = self.study / "replays"
            directory.mkdir()
            (directory / "PRIVATE.json").write_bytes(b"{}")

        self.assert_changed(alter)

    def test_independent_in_tree_answer_rename_and_windows_case_alias(self):
        data = self.answer.read_bytes()
        original_open = Path.open
        for name in ("answer.json", "renamed.json"):
            target = self.study / name
            self.answer.rename(target)
            self.answer = target
            # Path equality is case-insensitive on the reference Windows host.
            alias = target.with_name(name.upper()) if os.name == "nt" else target
            reads = []

            def traced(path, *args, **kwargs):
                if Path(os.path.abspath(path)) == target:
                    reads.append(args)
                return original_open(path, *args, **kwargs)

            self.assertEqual(make_request(self.study, "s20-10"), self.request)
            with patch.object(Path, "open", traced):
                self.assertEqual(review.review(self.study, "s20-10", alias)[1], 0)
            self.assertEqual(len(reads), 1)
            self.assertEqual(self.answer.read_bytes(), data)

    def test_same_basename_in_other_directory_is_still_hashed(self):
        target = self.study / "answer.json"
        self.answer.rename(target)
        self.answer = target
        notes = self.study / "notes"
        notes.mkdir()
        other = notes / "answer.json"
        other.write_bytes(b"old")
        self.assert_changed(lambda: other.write_bytes(b"new"))

    def test_in_tree_answer_renamed_during_read_rejects_before_reopening(self):
        target = self.study / "answer.json"
        self.answer.rename(target)
        self.answer = target
        moved = self.study / "renamed.json"
        original_open = Path.open
        reads = []

        def traced(path, *args, **kwargs):
            if path in (target, moved):
                reads.append(path)
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", traced):
            self.assert_changed(lambda: target.rename(moved))
        self.assertEqual(reads, [target])

    def test_controlled_evidence_cannot_be_exempted_by_answer_path(self):
        data = self.answer.read_bytes()
        self.answer = self.study / "definition.json"
        info = self.answer.stat()
        self.assertLess(len(data), info.st_size)
        data += b" " * (info.st_size - len(data))
        original = review._read_answer

        def replace_then_read(path):
            path.write_bytes(data)
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
            return original(path)

        out, err = StringIO(), StringIO()
        with patch.object(review, "_read_answer", side_effect=replace_then_read), redirect_stdout(out), redirect_stderr(err):
            code = review.main(["--study", str(self.study), "--scenario-id", "s20-10", "--answer", str(self.answer)])
        self.assertEqual((code, out.getvalue()), (5, ""))
        self.assertEqual(json.loads(err.getvalue())["error"]["classification"], "invalid_evidence")


if __name__ == "__main__":
    unittest.main()
