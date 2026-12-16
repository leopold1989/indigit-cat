"""Shared case-inspection bytes, with an independent final re-read. Synthetic trees only."""

from collections import Counter
from dataclasses import asdict
import errno
import hashlib
import inspect
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.planning import make_plan
from tools.design_study.process import measured_bytes
from tools.design_study.record_io import MAX_MANIFEST_BYTES, local_path
from tools.design_study.records import read_native

ROOT = Path(__file__).resolve().parents[2]
METADATA = ("definition.json", "plan.json", "execution.json", "build-receipt.json", "execution-start.json")


class CaseInspectionBytesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="case-inspection-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def study(self, name="legacy"):
        fixture = json.loads((ROOT / "tests/design_study/fixtures" / ("native_" + name + ".json")).read_text(encoding="utf-8"))
        study = Path(tempfile.mkdtemp(prefix=name + "-", dir=self.root))
        for relative, content in fixture["files"].items():
            target = study / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
        return study

    def first_pair(self, study: Path):
        execution = json.loads((study / "execution.json").read_text(encoding="utf-8"))
        csv = study.resolve() / execution["cases"][0]["csv"]
        return csv, csv.with_name(csv.name + ".manifest.json")

    def posix_relatives(self, study: Path):
        execution = json.loads((study / "execution.json").read_text(encoding="utf-8"))
        case = execution["cases"][0]
        root = study.resolve()
        relatives = (case["csv"], case["manifest"])
        for relative in relatives:
            self.assertIsInstance(relative, str)
            self.assertNotIn("\\", relative)
            self.assertFalse(PurePosixPath(relative).is_absolute())
            located = local_path(root, relative)
            self.assertEqual(located, root / relative)
            self.assertTrue(located.is_file())
        return root, relatives[0], relatives[1]

    def windows_relative(self, relative: str) -> str:
        rendered = str(PureWindowsPath(*PurePosixPath(relative).parts))
        self.assertIn("\\", rendered)
        self.assertNotEqual(rendered, relative)
        return rendered

    def absent_file_error(self, root: Path, relative: str) -> FileNotFoundError:
        path = local_path(root.resolve(), relative)
        self.assertFalse(path.exists())
        try:
            path.stat()
        except FileNotFoundError as error:
            self.assertIs(type(error), FileNotFoundError)
            self.assertEqual(error.errno, errno.ENOENT)
            self.assertEqual(error.filename, str(path))
            self.assertEqual(getattr(error, "winerror", None), 2 if os.name == "nt" else None)
            return error
        self.fail("absent target did not raise FileNotFoundError")

    def refresh(self, csv: Path):
        path = csv.with_name(csv.name + ".manifest.json")
        raw = json.loads(path.read_text(encoding="utf-8"))
        data = csv.read_bytes()
        raw["csv_bytes"] = len(data)
        raw["csv_sha256"] = hashlib.sha256(data).hexdigest()
        path.write_text(json.dumps(raw), encoding="utf-8")

    def opens_during(self, study: Path):
        counts = Counter()
        original = Path.open

        def opened(path, *args, **kwargs):
            counts[Path(str(path)).name] += 1
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", opened):
            index = inspect_study(study)
        return counts, index

    def on_first_close(self, target: Path, action):
        original = Path.open

        def opened(path, *args, **kwargs):
            stream = original(path, *args, **kwargs)
            if Path(str(path)) == target and args == ("rb",):
                opened.count += 1
                if opened.count == 1:
                    real_close = stream.close

                    def close():
                        real_close()
                        action()

                    stream.close = close
            return stream

        opened.count = 0
        return opened

    def flip_same_size(self, path: Path):
        data = path.read_bytes()
        stamp = path.stat()
        flipped = bytearray(data)
        index = flipped.rfind(b"0")
        self.assertGreaterEqual(index, 0)
        flipped[index] = ord("1")
        self.assertEqual(len(flipped), len(data))
        path.write_bytes(bytes(flipped))
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        later = path.stat()
        self.assertEqual(later.st_size, len(data))
        self.assertEqual(later.st_mtime_ns, stamp.st_mtime_ns)

    def test_success_path_reads_each_case_file_twice_and_ignores_unrelated_bytes(self):
        study = self.study()
        (study / "unrelated.bin").write_bytes(b"not-a-case-record")
        counts, index = self.opens_during(study)
        self.assertTrue(index.complete)
        self.assertEqual(counts["result.csv"], 8)
        self.assertEqual(counts["result.csv.manifest.json"], 8)
        for name in METADATA:
            self.assertEqual(counts[name], 4, name)
        self.assertNotIn("unrelated.bin", counts)
        self.assertEqual(index.scientific_validation, "unvalidated")

    def test_next_inspect_rereads_and_does_not_reuse_the_previous_case(self):
        study = self.study()
        _, manifest = self.first_pair(study)
        before = inspect_study(study)
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        raw["replay_note"] = str(raw["replay_note"]) + " fresh"
        manifest.write_text(json.dumps(raw), encoding="utf-8")
        counts, after = self.opens_during(study)
        self.assertTrue(after.complete)
        self.assertEqual(counts["result.csv"], 8)
        self.assertEqual(counts["result.csv.manifest.json"], 8)
        self.assertEqual(after.cases[0].csv.sha256, before.cases[0].csv.sha256)
        self.assertNotEqual(after.cases[0].manifest.sha256, before.cases[0].manifest.sha256)
        self.assertEqual(after.cases[0].manifest.sha256, hashlib.sha256(manifest.read_bytes()).hexdigest())
        self.assertNotEqual(asdict(after.cases[0]), asdict(before.cases[0]))
        self.assertEqual([case.csv.sha256 for case in after.cases[1:]], [case.csv.sha256 for case in before.cases[1:]])

    def test_same_size_restored_mtime_change_between_reads_is_rejected(self):
        for which in ("csv", "manifest"):
            with self.subTest(which=which):
                study = self.study()
                csv, manifest = self.first_pair(study)
                target = csv if which == "csv" else manifest
                with patch.object(Path, "open", self.on_first_close(target, lambda: self.flip_same_size(target))):
                    index = inspect_study(study)
                case = index.cases[0]
                self.assertEqual(case.status, "invalid")
                self.assertIn("record bytes changed during inspection", case.reason)
                self.assertEqual(case.row_count, 0)
                self.assertFalse(case.semantic_matches)
                self.assertTrue(case.hash_matches)
                self.assertIsNotNone(case.csv)
                self.assertIsNotNone(case.manifest)
                self.assertTrue(all(other.status == "complete" for other in index.cases[1:]))

    def test_delete_between_shared_read_and_reread_keeps_the_parsed_record(self):
        study = self.study()
        root, csv_relative, _manifest_relative = self.posix_relatives(study)
        csv, _ = self.first_pair(study)
        self.assertEqual(local_path(root, csv_relative), csv)

        def unlink():
            csv.unlink()

        with patch.object(Path, "open", self.on_first_close(csv, unlink)):
            index = inspect_study(study)
        case = index.cases[0]
        missing = self.absent_file_error(root, csv_relative)
        self.assertEqual(case.status, "partial")
        self.assertEqual(case.reason, str(missing))
        self.assertEqual(Path(missing.filename), csv)
        self.assertEqual(case.row_count, 4)
        self.assertTrue(case.hash_matches)
        self.assertTrue(case.semantic_matches)
        self.assertIsNotNone(case.csv)
        self.assertIsNotNone(case.manifest)
        self.assertTrue(all(other.status == "complete" for other in index.cases[1:]))

    def test_missing_files_links_and_budget_keep_parent_outcomes(self):
        with self.subTest(stage="initial-csv-missing"):
            study = self.study()
            root, csv_relative, _manifest_relative = self.posix_relatives(study)
            csv, _manifest = self.first_pair(study)
            csv.unlink()
            case = inspect_study(study).cases[0]
            missing = self.absent_file_error(root, csv_relative)
            self.assertEqual((case.status, case.csv, case.manifest, case.hash_matches, case.row_count), ("missing", None, None, False, 0))
            self.assertEqual(case.reason, str(missing))
            self.assertEqual(Path(missing.filename), csv)

        with self.subTest(stage="initial-manifest-missing"):
            study = self.study()
            root, _csv_relative, manifest_relative = self.posix_relatives(study)
            _csv, manifest = self.first_pair(study)
            manifest.unlink()
            case = inspect_study(study).cases[0]
            missing = self.absent_file_error(root, manifest_relative)
            self.assertEqual(case.status, "partial")
            self.assertIsNotNone(case.csv)
            self.assertIsNone(case.manifest)
            self.assertFalse(case.hash_matches)
            self.assertEqual(case.row_count, 0)
            self.assertEqual(case.reason, str(missing))
            self.assertIn(manifest.name, case.reason)
            self.assertEqual(Path(missing.filename), manifest)

        with self.subTest(stage="link-rejected-at-entry"):
            study = self.study()
            csv, _ = self.first_pair(study)
            body = csv.read_bytes()
            csv.unlink()
            (csv.parent / "body.csv").write_bytes(body)
            csv.symlink_to("body.csv")
            with self.assertRaises(StudyError) as caught:
                inspect_study(study)
            self.assertEqual((caught.exception.code, caught.exception.reason), (ErrorCode.INPUT, "links/reparse points are not local evidence"))

        with self.subTest(stage="link-planted-during-measurement"):
            study = self.study()
            csv, _ = self.first_pair(study)

            def plant_link(root, limit):
                result = measured_bytes(root, limit)
                payload = csv.read_bytes()
                csv.unlink()
                (csv.parent / "body.csv").write_bytes(payload)
                csv.symlink_to("body.csv")
                return result

            with patch("tools.design_study.integrity.measured_bytes", side_effect=plant_link):
                case = inspect_study(study).cases[0]
            self.assertEqual(case.status, "invalid")
            self.assertIn("links/reparse points are not local evidence", case.reason)
            self.assertIsNone(case.csv)
            self.assertIsNone(case.manifest)
            self.assertFalse(case.hash_matches)
            self.assertEqual(case.row_count, 0)

        with self.subTest(stage="csv-budget"):
            study = self.study()
            csv, _ = self.first_pair(study)
            csv.write_bytes(b"x" * (1048576 + 1))
            with self.assertRaises(StudyError) as caught:
                inspect_study(study)
            self.assertEqual((caught.exception.code, caught.exception.reason), (ErrorCode.BUDGET, "CSV byte limit exceeded"))

        with self.subTest(stage="manifest-budget"):
            study = self.study()
            _, manifest = self.first_pair(study)
            manifest.write_bytes(b"{" * (MAX_MANIFEST_BYTES + 1))
            case = inspect_study(study).cases[0]
            self.assertEqual(case.status, "invalid")
            self.assertIn("artifact byte budget exceeded", case.reason)
            self.assertIsNotNone(case.csv)
            self.assertIsNone(case.manifest)
            self.assertFalse(case.hash_matches)
            self.assertEqual(case.row_count, 0)

    def test_invalid_manifest_keeps_visible_artifacts_and_hash_flag(self):
        samples = []

        study = self.study()
        _, manifest = self.first_pair(study)
        manifest.write_text(manifest.read_text(encoding="utf-8").replace('"model"', '"model": "x", "model"', 1), encoding="utf-8")
        samples.append((study, "duplicate object key", False))

        study = self.study()
        _, manifest = self.first_pair(study)
        manifest.write_bytes(b"\xff")
        samples.append((study, "can't decode byte 0xff", False))

        study = self.study()
        _, manifest = self.first_pair(study)
        manifest.write_bytes(b"{}")
        samples.append((study, "required field missing", False))

        study = self.study()
        _, manifest = self.first_pair(study)
        manifest.write_bytes(b"[]")
        samples.append((study, "object required", False))

        study = self.study()
        _, manifest = self.first_pair(study)
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        raw["csv_bytes"] = raw["csv_bytes"] + 1
        manifest.write_text(json.dumps(raw), encoding="utf-8")
        samples.append((study, "CSV byte/hash mismatch", False))

        study = self.study()
        _, manifest = self.first_pair(study)
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        raw["csv_sha256"] = "0" * 64
        manifest.write_text(json.dumps(raw), encoding="utf-8")
        samples.append((study, "CSV byte/hash mismatch", False))

        study = self.study()
        csv, _ = self.first_pair(study)
        csv.write_bytes(csv.read_bytes().replace(b"mass_kg=1600", b"mass_kg=1700"))
        self.refresh(csv)
        samples.append((study, "CSV configuration differs", True))

        study = self.study()
        csv, _ = self.first_pair(study)
        lines = csv.read_text(encoding="utf-8").splitlines()
        row = lines[-1].split(",")
        row[2] = " "
        lines[-1] = ",".join(row)
        csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.refresh(csv)
        samples.append((study, "finite numeric cell without whitespace required", True))

        study = self.study()
        csv, _ = self.first_pair(study)
        csv.write_bytes(csv.read_bytes().replace(b"# schema=", b"# schema=other-", 1))
        self.refresh(csv)
        samples.append((study, "CSV identity preamble mismatch", True))

        study = self.study()
        csv, _ = self.first_pair(study)
        original = csv.read_bytes().splitlines(keepends=True)
        comment = b"# " + b"x" * 65534 + b"\n"
        self.assertEqual(len(comment), 65537)
        csv.write_bytes(original[0] + comment + b"".join(original[1:]))
        self.refresh(csv)
        samples.append((study, "native CSV line limit exceeded", True))

        study = self.study()
        csv, _ = self.first_pair(study)
        csv.write_bytes(csv.read_bytes() + b"\xff")
        self.refresh(csv)
        samples.append((study, "can't decode byte 0xff", True))

        for study, fragment, hashes in samples:
            with self.subTest(fragment=fragment, hashes=hashes):
                case = inspect_study(study).cases[0]
                self.assertEqual(case.status, "invalid")
                self.assertIn(fragment, case.reason)
                self.assertEqual(case.hash_matches, hashes)
                self.assertFalse(case.semantic_matches)
                self.assertEqual(case.row_count, 0)
                self.assertIsNotNone(case.csv)
                self.assertIsNotNone(case.manifest)
                self.assertEqual(case.csv.sha256, hashlib.sha256((study / case.csv.path).read_bytes()).hexdigest())
                self.assertEqual(case.manifest.sha256, hashlib.sha256((study / case.manifest.path).read_bytes()).hexdigest())

    def test_partial_prefix_and_failed_execution_stay_partial(self):
        study = self.study()
        csv, manifest = self.first_pair(study)
        lines = csv.read_bytes().splitlines(keepends=True)
        csv.write_bytes(b"".join(lines[:-1]))
        self.refresh(csv)
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        raw["execution_status"] = "partial (accepted-step boundary)"
        raw["options"].append(["--stop-after-steps", "2"])
        manifest.write_text(json.dumps(raw), encoding="utf-8")
        case = inspect_study(study).cases[0]
        self.assertEqual(case.status, "partial")
        self.assertEqual(case.reason, "native accepted prefix or incomplete execution")
        self.assertEqual(case.row_count, 3)
        self.assertTrue(case.hash_matches)
        self.assertTrue(case.semantic_matches)
        self.assertTrue(all(metric.state in {"partial", "inapplicable"} for metric in case.metrics))

        study = self.study()
        path = study / "execution.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["status"] = "failed"
        raw["cases"][0]["status"] = "failed"
        raw["cases"][0]["reason"] = "native exit"
        path.write_text(json.dumps(raw), encoding="utf-8")
        index = inspect_study(study)
        case = index.cases[0]
        self.assertFalse(index.complete)
        self.assertEqual(index.execution_status, "failed")
        self.assertEqual(case.status, "partial")
        self.assertEqual(case.reason, "native exit")
        self.assertEqual(case.row_count, 4)
        self.assertTrue(case.hash_matches)
        self.assertTrue(case.semantic_matches)

    def test_read_native_still_reads_local_files_and_rejects_a_snapshot_argument(self):
        study = self.study()
        root, relative_csv, relative_manifest = self.posix_relatives(study)
        plan = make_plan(load_definition(root / "definition.json"))
        csv, manifest = self.first_pair(study)
        self.assertEqual(local_path(root, relative_csv), csv)
        self.assertEqual(local_path(root, relative_manifest), manifest)
        parameters = tuple(inspect.signature(read_native).parameters)
        self.assertEqual(parameters, ("root", "plan", "case", "csv_relative", "manifest_relative"))
        with self.assertRaises(TypeError):
            read_native(root, plan, plan.cases[0], relative_csv, relative_manifest, snapshot=b"trusted")
        rejected_csv = self.windows_relative(relative_csv)
        rejected_manifest = self.windows_relative(relative_manifest)
        for label, csv_arg, manifest_arg, rejected in (
                ("csv", rejected_csv, relative_manifest, rejected_csv),
                ("manifest", relative_csv, rejected_manifest, rejected_manifest)):
            with self.subTest(backslash=label):
                with self.assertRaises(StudyError) as caught:
                    read_native(root, plan, plan.cases[0], csv_arg, manifest_arg)
                self.assertEqual((caught.exception.code, caught.exception.reason),
                                 (ErrorCode.INPUT, "local relative path without traversal required"))
                self.assertEqual(caught.exception.path, rejected)
        counts = Counter()
        original = Path.open

        def opened(path, *args, **kwargs):
            counts[Path(str(path)).name] += 1
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", opened):
            recording = read_native(root, plan, plan.cases[0], relative_csv, relative_manifest)
        self.assertEqual(dict(counts), {"result.csv": 1, "result.csv.manifest.json": 1})
        self.assertEqual(recording.csv.sha256, hashlib.sha256(csv.read_bytes()).hexdigest())
        self.assertFalse(recording.partial)


if __name__ == "__main__":
    unittest.main()
