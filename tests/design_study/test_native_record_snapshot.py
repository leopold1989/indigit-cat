"""One bounded native-record read binds hashes and values; outer checks stay live."""

from collections import Counter
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study import integrity
from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.json_input import parse_json, read_json
from tools.design_study.planning import make_plan
from tools.design_study.record_io import MAX_MANIFEST_BYTES, artifact, artifact_bytes, document
from tools.design_study.records import read_native

ROOT = Path(__file__).resolve().parents[2]


class NativeRecordSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="native-snapshot-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.unpack()

    def unpack(self, name="legacy"):
        fixture = json.loads((ROOT / "tests/design_study/fixtures" / ("native_" + name + ".json")).read_text(encoding="utf-8"))
        for relative, content in fixture["files"].items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode("utf-8"))
        self.plan = make_plan(load_definition(self.root / "definition.json"))
        case = json.loads((self.root / "execution.json").read_text(encoding="utf-8"))["cases"][0]
        self.csv_relative, self.manifest_relative = case["csv"], case["manifest"]
        self.csv, self.manifest = self.root / self.csv_relative, self.root / self.manifest_relative

    def read(self):
        return read_native(self.root, self.plan, self.plan.cases[0], self.csv_relative, self.manifest_relative)

    def manifest_value(self):
        return json.loads(self.manifest.read_text(encoding="utf-8"))

    def write_manifest(self, value):
        self.manifest.write_bytes(json.dumps(value, ensure_ascii=False).encode("utf-8"))

    def csv_bytes(self, data):
        self.csv.write_bytes(data)
        value = self.manifest_value()
        value.update(csv_bytes=len(data), csv_sha256=hashlib.sha256(data).hexdigest())
        self.write_manifest(value)

    def changed_csv(self):
        lines = self.csv.read_bytes().splitlines(keepends=True)
        row = lines[-1].rstrip(b"\r\n").split(b",")
        row[1] = str(float(row[1]) + 1).encode("ascii")
        return b"".join(lines[:-1]) + b",".join(row) + b"\n"

    def digests(self):
        return {path.relative_to(self.root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in self.root.rglob("*") if path.is_file()}

    def replace_csv_content(self):
        before = self.csv.read_bytes()
        replacement = self.changed_csv()
        self.assertNotEqual(replacement, before)
        self.assertNotEqual(len(replacement), len(before))
        self.csv.write_bytes(replacement)

    def replace_manifest_content(self):
        before = self.manifest.read_bytes()
        value = self.manifest_value()
        value["replay_note"] = value["replay_note"] + " swapped"
        self.write_manifest(value)
        self.assertNotEqual(self.manifest.read_bytes(), before)

    def flip_same_size(self, path):
        before = path.read_bytes()
        stamp = path.stat()
        flipped = bytearray(before)
        index = flipped.rfind(b"0")
        self.assertGreaterEqual(index, 0)
        flipped[index] = ord("1")
        self.assertEqual(len(flipped), len(before))
        path.write_bytes(bytes(flipped))
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        later = path.stat()
        self.assertEqual(later.st_size, stamp.st_size)
        self.assertEqual(later.st_mtime_ns, stamp.st_mtime_ns)
        self.assertNotEqual(path.read_bytes(), before)

    def mutate_target(self, kind):
        if kind == "csv-content":
            self.replace_csv_content()
            return self.csv_relative
        if kind == "manifest-content":
            self.replace_manifest_content()
            return self.manifest_relative
        if kind == "csv-same-size-mtime":
            self.flip_same_size(self.csv)
            return self.csv_relative
        if kind == "manifest-same-size-mtime":
            self.flip_same_size(self.manifest)
            return self.manifest_relative
        if kind == "unchanged":
            return None
        raise AssertionError(kind)

    def failure(self, code, path=None, reason=None):
        with self.assertRaises(StudyError) as caught:
            self.read()
        self.assertEqual(caught.exception.code, code)
        if path is not None:
            self.assertEqual(caught.exception.path, path)
        if reason is not None:
            self.assertIn(reason, caught.exception.reason)

    def test_one_real_open_per_file_with_raw_hash_and_all_rows(self):
        for name in ("legacy", "extended_ice", "extended_ev"):
            with self.subTest(name=name):
                self.unpack(name)
                expected_csv, expected_manifest = self.csv.read_bytes(), self.manifest.read_bytes()
                counts = Counter()
                original = Path.open
                def opened(path, *args, **kwargs):
                    counts[path] += 1
                    return original(path, *args, **kwargs)
                with patch.object(Path, "open", opened):
                    result = self.read()
                self.assertEqual(counts, {self.csv: 1, self.manifest: 1})
                self.assertEqual(result.csv.sha256, hashlib.sha256(expected_csv).hexdigest())
                self.assertEqual(result.manifest.sha256, hashlib.sha256(expected_manifest).hexdigest())
                self.assertEqual(result.csv.size_bytes, len(expected_csv))
                self.assertEqual(len(result.rows), self.plan.cases[0].expected_rows)
                self.assertFalse(result.partial)

    def test_lf_crlf_cr_mixed_and_unterminated_utf8_preserve_values_and_raw_hash(self):
        original = self.csv.read_bytes().decode("utf-8").splitlines()
        expected = self.read()
        for endings in (("\n",), ("\r\n",), ("\r",), ("\n", "\r\n", "\r"), ("",)):
            with self.subTest(endings=endings):
                lines = original[:2] + ["# review=原始字节与值"] + original[2:]
                if endings == ("",):
                    data = "\n".join(lines).encode("utf-8")
                else:
                    data = "".join(line + endings[i % len(endings)] for i, line in enumerate(lines)).encode("utf-8")
                self.csv_bytes(data)
                value = self.manifest_value()
                value["replay_note"] = "只读检查"
                self.write_manifest(value)
                actual = self.read()
                self.assertEqual(actual.rows, expected.rows)
                self.assertEqual(actual.columns, expected.columns)
                self.assertEqual(actual.csv.sha256, hashlib.sha256(data).hexdigest())
                self.assertEqual(actual.csv.size_bytes, len(data))
                self.assertEqual(actual.manifest, artifact(self.root, self.manifest_relative, MAX_MANIFEST_BYTES))

    def test_same_snapshot_survives_replacement_but_next_call_reads_new_bytes(self):
        expected = self.read()
        replacement = self.changed_csv()
        def captured(root, relative, maximum):
            result = artifact_bytes(root, relative, maximum)
            if relative == self.manifest_relative:
                self.csv_bytes(replacement)
            return result
        with patch("tools.design_study.records.artifact_bytes", side_effect=captured):
            actual = self.read()
        self.assertEqual(actual, expected)
        fresh = self.read()
        self.assertNotEqual(fresh.csv.sha256, expected.csv.sha256)
        self.assertNotEqual(fresh.manifest.sha256, expected.manifest.sha256)
        self.assertNotEqual(fresh.rows[-1], expected.rows[-1])
        self.assertEqual(fresh.csv.sha256, hashlib.sha256(replacement).hexdigest())
        self.csv.write_bytes(replacement + b"\n")
        self.failure(ErrorCode.INPUT, self.manifest_relative, "CSV byte/hash mismatch")

    def test_outer_inspection_still_rejects_change_after_native_read(self):
        kinds = ("csv-content", "manifest-content", "csv-same-size-mtime", "manifest-same-size-mtime", "unchanged")
        for kind in kinds:
            with self.subTest(kind=kind):
                self.unpack()
                self.inspect_after_real_parse(kind)

    def inspect_after_real_parse(self, kind):
        expected = self.read()
        before = self.digests()
        reads, state = Counter(), {"calls": 0, "own": False, "target": None}
        original_open = Path.open
        real_parse = integrity._native_from_bytes

        def opened(path, *args, **kwargs):
            if args == ("rb",) and not state["own"]:
                reads[Path(path).resolve()] += 1
            return original_open(path, *args, **kwargs)

        def after_parse(plan, case, csv_relative, manifest_relative, csv_info, csv_data, manifest_info, manifest_data):
            state["calls"] += 1
            recording = real_parse(plan, case, csv_relative, manifest_relative, csv_info, csv_data,
                                   manifest_info, manifest_data)
            if state["calls"] != 1:
                return recording
            # First record is parsed from the bytes just read. Neither freshness reread has run.
            self.assertEqual((csv_relative, manifest_relative), (self.csv_relative, self.manifest_relative))
            self.assertEqual(recording, expected)
            self.assertFalse(recording.partial)
            self.assertEqual(len(recording.rows), self.plan.cases[0].expected_rows)
            self.assertEqual((reads[self.csv.resolve()], reads[self.manifest.resolve()]), (1, 1))
            state["own"] = True
            try:
                self.assertEqual(self.csv.read_bytes(), csv_data)
                self.assertEqual(self.manifest.read_bytes(), manifest_data)
                state["target"] = self.mutate_target(kind)
                self.assertEqual((reads[self.csv.resolve()], reads[self.manifest.resolve()]), (1, 1))
                if state["target"] == self.csv_relative:
                    self.assertNotEqual(self.csv.read_bytes(), csv_data)
                    self.assertEqual(self.manifest.read_bytes(), manifest_data)
                elif state["target"] == self.manifest_relative:
                    self.assertEqual(self.csv.read_bytes(), csv_data)
                    self.assertNotEqual(self.manifest.read_bytes(), manifest_data)
                else:
                    self.assertIsNone(state["target"])
                    self.assertEqual(self.csv.read_bytes(), csv_data)
                    self.assertEqual(self.manifest.read_bytes(), manifest_data)
            finally:
                state["own"] = False
            return recording

        with patch.object(Path, "open", opened), patch.object(integrity, "_native_from_bytes", after_parse):
            result = inspect_study(self.root)
        self.assertGreaterEqual(state["calls"], 1)
        after = self.digests()
        self.assertEqual(set(after), set(before))
        target = state["target"]
        if target is None:
            self.assertEqual(after, before)
            self.assertTrue(result.complete)
            self.assertEqual(result.cases[0].status, "complete")
            self.assertEqual(result.cases[0].row_count, len(expected.rows))
            self.assertEqual(result.cases[0].end_time_s, expected.rows[-1][0])
            self.assertTrue(all(case.status == "complete" for case in result.cases))
            self.assertGreaterEqual(reads[self.csv.resolve()], 2)
            self.assertGreaterEqual(reads[self.manifest.resolve()], 2)
        else:
            self.assertEqual([key for key in sorted(before) if before[key] != after[key]], [target])
            self.assertEqual((result.cases[0].status, result.cases[0].row_count, result.cases[0].end_time_s, result.complete),
                             ("invalid", 0, None, False))
            self.assertIn("record bytes changed during inspection", result.cases[0].reason)
            self.assertFalse(result.cases[0].semantic_matches)
            self.assertTrue(result.cases[0].hash_matches)
            self.assertEqual(result.cases[0].csv.sha256, expected.csv.sha256)
            self.assertEqual(result.cases[0].manifest.sha256, expected.manifest.sha256)
            self.assertTrue(all(metric.value is None for metric in result.cases[0].metrics))
            self.assertGreaterEqual(len(result.cases), 2)
            for case in result.cases[1:]:
                self.assertEqual(case.status, "complete")
                self.assertGreater(case.row_count, 0)
                self.assertEqual(case.csv.sha256, before[case.csv.path])
                self.assertEqual(case.manifest.sha256, before[case.manifest.path])
            self.assertGreaterEqual(reads[self.csv.resolve()], 2)
            if kind.startswith("manifest"):
                self.assertGreaterEqual(reads[self.manifest.resolve()], 2)
        self.follow_up(kind, expected)

    def follow_up(self, kind, expected):
        follow = inspect_study(self.root)
        for case in follow.cases[1:]:
            self.assertEqual(case.status, "complete")
        if kind == "unchanged":
            self.assertEqual(follow, inspect_study(self.root))
            self.assertEqual(follow.cases[0].status, "complete")
            self.assertEqual(follow.cases[0].row_count, len(expected.rows))
            self.assertEqual(follow.cases[0].csv.sha256, expected.csv.sha256)
            return
        if kind == "manifest-content":
            self.assertTrue(follow.complete)
            self.assertEqual(follow.cases[0].status, "complete")
            self.assertEqual(follow.cases[0].row_count, len(expected.rows))
            self.assertEqual(follow.cases[0].csv.sha256, expected.csv.sha256)
            self.assertEqual(follow.cases[0].manifest.sha256, hashlib.sha256(self.manifest.read_bytes()).hexdigest())
            self.assertNotEqual(follow.cases[0].manifest.sha256, expected.manifest.sha256)
            return
        if kind in {"csv-content", "csv-same-size-mtime"}:
            self.assertEqual(follow.cases[0].status, "invalid")
            self.assertEqual(follow.cases[0].row_count, 0)
            self.assertIn("CSV byte/hash mismatch", follow.cases[0].reason)
            self.assertNotIn("record bytes changed during inspection", follow.cases[0].reason)
            self.assertEqual(follow.cases[0].csv.sha256, hashlib.sha256(self.csv.read_bytes()).hexdigest())
            self.assertNotEqual(follow.cases[0].csv.sha256, expected.csv.sha256)
            if kind == "csv-content":
                value = self.manifest_value()
                data = self.csv.read_bytes()
                value.update(csv_bytes=len(data), csv_sha256=hashlib.sha256(data).hexdigest())
                self.write_manifest(value)
                fresh = self.read()
                self.assertNotEqual(fresh.rows, expected.rows)
                later = inspect_study(self.root)
                self.assertEqual(later.cases[0].status, "complete")
                self.assertEqual(later.cases[0].row_count, len(fresh.rows))
                self.assertEqual(later.cases[0].csv.sha256, fresh.csv.sha256)
                position = next(metric for metric in later.cases[0].metrics if metric.name == "final_position_m")
                self.assertEqual(position.value, fresh.rows[-1][1])
                self.assertNotEqual(position.value, expected.rows[-1][1])
                self.assertTrue(all(case.status == "complete" for case in later.cases))
            return
        if kind == "manifest-same-size-mtime":
            self.assertEqual(follow.cases[0].status, "invalid")
            self.assertEqual(follow.cases[0].row_count, 0)
            self.assertNotIn("record bytes changed during inspection", follow.cases[0].reason)
            self.assertEqual(follow.cases[0].manifest.sha256, hashlib.sha256(self.manifest.read_bytes()).hexdigest())
            self.assertNotEqual(follow.cases[0].manifest.sha256, expected.manifest.sha256)
            self.assertEqual(follow.cases[0].csv.sha256, expected.csv.sha256)
            return
        raise AssertionError(kind)

    def test_accepted_prefix_remains_partial(self):
        lines = self.csv.read_bytes().splitlines(keepends=True)
        self.csv_bytes(b"".join(lines[:-1]))
        value = self.manifest_value()
        value["execution_status"] = "partial (accepted-step boundary)"
        value["options"].append(["--stop-after-steps", "2"])
        self.write_manifest(value)
        result = self.read()
        self.assertTrue(result.partial)
        self.assertEqual(len(result.rows), 3)
        self.assertEqual(result.rows[-1][0], 0.02)

    def test_csv_line_limit_counts_utf8_bytes_including_terminator(self):
        original = self.csv.read_bytes().splitlines(keepends=True)
        for size in (65536, 65537):
            with self.subTest(size=size):
                comment = b"# " + "字".encode("utf-8") * 21844 + b" " * (size - 65535) + b"\n"
                self.assertEqual(len(comment), size)
                self.csv_bytes(original[0] + comment + b"".join(original[1:]))
                if size == 65536:
                    self.assertEqual(len(self.read().rows), 4)
                else:
                    self.failure(ErrorCode.BUDGET, self.csv_relative, "line limit exceeded")

    def test_corrupt_utf8_rejects_even_when_hash_matches(self):
        self.csv_bytes(self.csv.read_bytes() + b"\xff")
        with self.assertRaises(UnicodeDecodeError):
            self.read()
        self.unpack()
        self.manifest.write_bytes(b"\xff")
        self.failure(ErrorCode.JSON, "$")

    def test_metadata_fields_duplicates_finiteness_and_object_stay_strict(self):
        original = self.manifest.read_bytes()
        cases = [
            (b'[]', ErrorCode.INPUT, self.manifest_relative),
            (b'{"model":1,"model":2}', ErrorCode.DUPLICATE, "$.model"),
            (b'{"options":[{"x":1,"x":2}]}', ErrorCode.DUPLICATE, "$.options[0].x"),
            (b'{"x":NaN}', ErrorCode.DOMAIN, "$.x"),
            (b'{"x":1e999}', ErrorCode.DOMAIN, "$.x"),
            (b'{"x":"\\ud800"}', ErrorCode.INPUT, "$.x"),
            (b'[' * 17 + b'0' + b']' * 17, ErrorCode.BUDGET, "$"),
            (original[:-2] + b',"unexpected":true}', ErrorCode.INPUT, self.manifest_relative + ".unexpected"),
            (b'{}', ErrorCode.MISSING, self.manifest_relative + ".manifest_schema"),
        ]
        for data, code, path in cases:
            with self.subTest(data=data[:48]):
                self.manifest.write_bytes(data)
                self.failure(code, path)

    def test_content_metadata_and_all_rows_are_still_checked(self):
        original = self.csv.read_bytes()
        lines = original.splitlines(keepends=True)
        corruptions = [b"".join(lines[:-1]), original + lines[-1],
                       original.replace(b"mass_kg=1600", b"mass_kg=1700"),
                       b"".join(lines[:-1]) + b"NaN," + lines[-1].split(b",", 1)[1]]
        for data in corruptions:
            with self.subTest(data=data[-80:]):
                self.csv_bytes(data)
                self.failure(ErrorCode.INPUT)
        self.csv.write_bytes(original)
        self.failure(ErrorCode.INPUT, self.manifest_relative, "CSV byte/hash mismatch")

    def test_budget_checked_before_open_and_after_real_file_growth(self):
        maximum = self.csv.stat().st_size
        self.plan = replace(self.plan, limits=replace(self.plan.limits, max_csv_bytes=maximum))
        self.assertEqual(self.read().csv.size_bytes, maximum)
        original = Path.open
        def grew(path, *args, **kwargs):
            if path == self.csv and args == ("rb",):
                with original(path, "ab") as stream:
                    stream.write(b"x")
            return original(path, *args, **kwargs)
        with patch.object(Path, "open", grew):
            self.failure(ErrorCode.BUDGET, self.csv_relative, "grew beyond byte budget")
        with patch.object(Path, "open", side_effect=AssertionError("oversize must fail before open")):
            self.failure(ErrorCode.BUDGET, self.csv_relative, "artifact byte budget exceeded")
        self.unpack()
        self.manifest.write_bytes(b" " * (MAX_MANIFEST_BYTES + 1))
        self.failure(ErrorCode.BUDGET, self.manifest_relative, "artifact byte budget exceeded")

    def test_path_and_missing_file_checks_are_not_bypassed(self):
        for relative in ("../outside.csv", "/absolute.csv", "C:/outside.csv", "cases\\outside.csv", "./result.csv"):
            with self.subTest(relative=relative), self.assertRaises(StudyError) as caught:
                read_native(self.root, self.plan, self.plan.cases[0], relative, self.manifest_relative)
            self.assertEqual(caught.exception.code, ErrorCode.INPUT)
        self.csv.unlink()
        with self.assertRaises(FileNotFoundError):
            self.read()

    def test_json_file_and_bytes_adapter_share_diagnostics_and_limits(self):
        path = self.root / "strict.json"
        for data, options in ((b'{"x":""}', {"allow_empty_strings": True}),
                              (b'{"x":1,"x":2}', {}), (b'"\\ud800"', {}),
                              (b'{}  ', {"max_bytes": 3}), (b'\xff', {})):
            with self.subTest(data=data):
                path.write_bytes(data)
                try:
                    expected = read_json(path, **options)
                except StudyError as error:
                    with self.assertRaises(StudyError) as caught:
                        parse_json(data, **options)
                    self.assertEqual((caught.exception.code, caught.exception.path, caught.exception.reason),
                                     (error.code, error.path, error.reason))
                else:
                    self.assertEqual(parse_json(data, **options), expected)
        path.write_bytes(b'[]')
        with self.assertRaises(StudyError) as caught:
            document(self.root, path.name)
        self.assertEqual((caught.exception.code, caught.exception.path), (ErrorCode.INPUT, path.name))


if __name__ == "__main__":
    unittest.main()
