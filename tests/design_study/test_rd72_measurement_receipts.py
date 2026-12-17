"""Coverage of synthetic split stdout against a pre-fixed digest order.

Split runs only on temporary synthetic records outside this tree.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path

import tools.qa.rd72_measurement_receipts as receipt_module
from tools.qa.rd72_measurement_batches import build_plan
from tools.qa.rd72_measurement_receipts import (
    MAX_STDOUT_BYTES,
    SPLIT_LITERAL,
    check_receipts,
)
from tools.qa.rd72_measurement_split import MAX_RECORDS, SCHEMA as SPLIT_SCHEMA

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "tools" / "qa" / "rd72_measurement_receipts.py"
MANUAL = ROOT / "tools" / "qa" / "rd72" / "MEASUREMENT_RECEIPTS.md"
SPLIT = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split"]
ENV = os.environ.copy()
ENV["PYTHONIOENCODING"] = "utf-8"
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
INTAKE = "rd72-measurement-intake-1"
FIXED_ERROR_KEYS = {
    "schema",
    "ok",
    "error",
    "pilot_write_approved",
    "scientific_validation",
    "not_executed",
    "cannot_prove_independence",
}
SUCCESS_KEYS = {
    "schema",
    "ok",
    "pilot_write_approved",
    "scientific_validation",
    "not_executed",
    "cannot_prove_independence",
    "detects_fabricated_consistent_receipts",
    "count",
    "coverage_count",
    "unique_pairs",
    "pair_appearances",
    "repeated_coverage",
    "verdict_batch_counts",
    "reuse_warning_batches",
    "pending_review_batches",
    "reuse_warning_count",
    "pending_review_count",
    "finding_counts",
    "multi_index_group_count",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record(index: int, **overrides) -> dict:
    record = {
        "schema": INTAKE,
        "record_id": f"synth-{index:02d}",
        "source_locator": f"syn-page-{index:02d}",
        "source_category": "road_measurement",
        "test_type": "steady_force",
        "tire_identity": f"TIRE-{index:02d}",
        "tire_specification": f"205/55R16 synth {index}",
        "vertical_force_per_tire": 4000,
        "vertical_force_unit": "N",
        "inflation_pressure": 210,
        "inflation_pressure_unit": "kPa",
        "inflation_control": "capped",
        "ambient_temperature_C": 25,
        "thermal_steady_state": "steady",
        "test_speed": 60,
        "test_speed_unit": "km/h",
        "surface_or_drum": "flat_road",
        "surface_description": f"synthetic flat {index}",
        "observed_quantity": 0.011,
        "observed_unit": "1",
        "observed_detail": None,
        "correction_applied": False,
        "correction_method": None,
        "uncertainty_note": "synthetic uncertainty",
        "intended_use": "engineering_review",
        "notes": f"temporary synthetic {index}; not a published measurement",
    }
    record.update(overrides)
    return record


def _blob(index: int, **overrides) -> bytes:
    text = json.dumps(_record(index, **overrides), ensure_ascii=True, sort_keys=True) + "\n"
    return text.encode("ascii")


def _expected_batches(count: int) -> list[list[int]]:
    """Block schedule written out here, not imported from the planner."""
    if count <= 8:
        return [list(range(1, count + 1))]
    blocks: list[list[int]] = []
    start = 1
    while start <= count:
        stop = min(start + 3, count)
        blocks.append(list(range(start, stop + 1)))
        start = stop + 1
    batches: list[list[int]] = []
    for left in range(len(blocks)):
        for right in range(left + 1, len(blocks)):
            batches.append(blocks[left] + blocks[right])
    return batches


def _enumerate(batches: list[list[int]]) -> tuple[set[tuple[int, int]], int]:
    seen: set[tuple[int, int]] = set()
    appearances = 0
    for indices in batches:
        for left, right in combinations(indices, 2):
            seen.add((left, right) if left < right else (right, left))
            appearances += 1
    return seen, appearances


class _Probe:
    def __init__(self, items, limit: int):
        self._it = iter(items)
        self.calls = 0
        self.limit = limit

    def __iter__(self):
        return self

    def __next__(self):
        self.calls += 1
        if self.calls > self.limit:
            raise AssertionError("read past the allowed extra item")
        return next(self._it)


class ReceiptCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status = subprocess.run(
            ["git", "--no-optional-locks", "status", "--porcelain"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if status.returncode != 0:
            raise RuntimeError(status.stderr.decode("utf-8", "replace"))
        cls.git_status = status.stdout
        cls.tmp = tempfile.TemporaryDirectory(prefix="rd72-g101-")
        cls.workdir = Path(cls.tmp.name).resolve()
        if ROOT.resolve() in cls.workdir.parents or cls.workdir == ROOT.resolve():
            raise RuntimeError("synthetic directory is inside the source tree")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _write(self, name: str, count: int, blob_for) -> tuple[list[str], list[Path]]:
        folder = self.workdir / name
        folder.mkdir()
        order: list[str] = []
        paths: list[Path] = []
        for index in range(1, count + 1):
            blob = blob_for(index)
            path = folder / f"m{index:02d}.json"
            path.write_bytes(blob)
            paths.append(path)
            order.append(_sha(blob))
        return order, paths

    def _split(self, paths: list[Path]) -> subprocess.CompletedProcess:
        result = subprocess.run(
            SPLIT + [arg for path in paths for arg in ("--record", os.fspath(path))],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=ENV,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.stderr, b"", result.stderr)
        self.assertEqual(_sha(result.stderr), EMPTY_SHA)
        self.assertNotIn(str(self.workdir).encode("utf-8"), result.stdout)
        return result

    def _receipts(self, order: list[str], paths: list[Path]) -> tuple[list[dict], list[list[int]]]:
        count = len(order)
        batches = _expected_batches(count)
        planned = [item["indices"] for item in build_plan(count)["batches"]]
        self.assertEqual(planned, batches)
        receipts = []
        for number, indices in enumerate(batches, start=1):
            result = self._split([paths[index - 1] for index in indices])
            self.assertNotIn(b"temporary synthetic", result.stdout)
            self.assertNotIn(b"synth-", result.stdout)
            receipts.append({
                "batch": number,
                "exit_code": result.returncode,
                "stdout": result.stdout,
            })
        return receipts, batches

    def _assert_success(self, report: dict, count: int, batches: list[list[int]], order: list[str]):
        self.assertEqual(set(report), SUCCESS_KEYS)
        self.assertTrue(report["ok"])
        self.assertFalse(report["pilot_write_approved"])
        self.assertEqual(report["scientific_validation"], "unvalidated")
        self.assertTrue(report["not_executed"])
        self.assertTrue(report["cannot_prove_independence"])
        self.assertFalse(report["detects_fabricated_consistent_receipts"])
        self.assertEqual(report["schema"], "rd72-measurement-receipts-1")
        self.assertEqual(report["count"], count)
        self.assertEqual(report["coverage_count"], len(batches))
        seen, appearances = _enumerate(batches)
        universe = {(left, right) for left in range(1, count + 1) for right in range(left + 1, count + 1)}
        self.assertEqual(seen, universe)
        self.assertEqual(report["unique_pairs"], len(seen))
        self.assertEqual(report["unique_pairs"], count * (count - 1) // 2)
        self.assertEqual(report["pair_appearances"], appearances)
        self.assertEqual(report["repeated_coverage"], appearances - len(seen))
        self.assertEqual(sum(report["verdict_batch_counts"].values()), len(batches))
        self.assertEqual(report["reuse_warning_count"], len(report["reuse_warning_batches"]))
        self.assertEqual(report["pending_review_count"], len(report["pending_review_batches"]))
        self.assertEqual(report["reuse_warning_batches"], sorted(report["reuse_warning_batches"]))
        encoded = json.dumps(report, ensure_ascii=True)
        self.assertNotIn("synth-", encoded)
        self.assertNotIn("temporary synthetic", encoded)
        self.assertNotIn(str(self.workdir), encoded)
        for digest in order:
            self.assertNotIn(digest, encoded)
        pair_keys = sorted(key for key in report if "pair" in key)
        self.assertEqual(pair_keys, ["pair_appearances", "unique_pairs"])

    def _assert_error(self, report: dict, code: str, batch: int | None = None, index: int | None = None):
        self.assertFalse(report["ok"])
        self.assertEqual(report["error"], code)
        self.assertNotIn("unique_pairs", report)
        self.assertNotIn("coverage_count", report)
        self.assertNotIn("verdict_batch_counts", report)
        self.assertNotIn("finding_counts", report)
        self.assertFalse(report["pilot_write_approved"])
        self.assertEqual(report["scientific_validation"], "unvalidated")
        self.assertTrue(report["not_executed"])
        self.assertTrue(report["cannot_prove_independence"])
        if batch is not None:
            self.assertEqual(report["batch"], batch)
        if index is not None:
            self.assertEqual(report["index"], index)

    def _assert_fixed(self, report: dict, code: str, batch: int | None = None, index: int | None = None):
        self._assert_error(report, code, batch=batch, index=index)
        keys = set(FIXED_ERROR_KEYS)
        if batch is not None:
            keys.add("batch")
        if index is not None:
            keys.add("index")
        self.assertEqual(set(report), keys)
        self.assertEqual(report["schema"], "rd72-measurement-receipts-1")

    def test_shared_schema_literal_and_no_cli(self):
        source = MODULE.read_text(encoding="utf-8")
        self.assertEqual(SPLIT_SCHEMA, SPLIT_LITERAL)
        self.assertEqual(SPLIT_LITERAL, "rd72-measurement-split-1")
        self.assertEqual(MAX_RECORDS, 8)
        self.assertEqual(MAX_STDOUT_BYTES, 65536)
        self.assertIn("build_plan", source)
        self.assertIn("SPLIT_SCHEMA != SPLIT_LITERAL", source)
        self.assertIn("unsupported_mode", source)
        self.assertIn("unsupported_schema", source)
        for banned in (
            "argparse",
            "subprocess",
            "socket",
            "urlopen",
            "Popen",
            "os.walk",
            "rglob",
            "screen(",
            "diagnose(",
            "observation_relation",
            "list(",
        ):
            self.assertNotIn(banned, source, banned)
        imported = subprocess.run(
            [sys.executable, "-B", "-c", "import tools.qa.rd72_measurement_receipts"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=ENV,
            timeout=30,
            check=False,
        )
        self.assertEqual(imported.returncode, 0)
        self.assertEqual(imported.stdout, b"")
        self.assertEqual(imported.stderr, b"")
        ran = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_receipts", "--count", "60", "--record", "x.json"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=ENV,
            timeout=30,
            check=False,
        )
        self.assertEqual(ran.returncode, 0)
        self.assertEqual(ran.stdout, b"")
        self.assertEqual(ran.stderr, b"")
        self.assertNotIn(b"x.json", ran.stdout + ran.stderr)

    def test_manual_states_the_call_and_the_bounds(self):
        text = MANUAL.read_text(encoding="utf-8")
        for phrase in (
            "check_receipts",
            "batch",
            "exit_code",
            "stdout",
            "固定次序",
            "一基",
            "SHA-256",
            "65536",
            "64 KiB",
            "2..64",
            "105",
            "1770",
            "pair_appearances",
            "unique_pairs",
            "repeated_coverage",
            "多索引",
            "跨用途",
            "未执行",
            "不能证明独立",
            "unvalidated",
            "pilot_write_approved",
            "捏造",
            "命令行",
            "identical_raw_bytes",
            "中途换档",
            "少项",
            "不算查完",
            "输入错误",
            "anonymous_error",
            "single_batch",
            "block_pairs",
        ):
            self.assertIn(phrase, text, phrase)

    def test_two_clean_records_exit_zero(self):
        order, paths = self._write("c2", 2, _blob)
        receipts, batches = self._receipts(order, paths)
        self.assertEqual(receipts[0]["exit_code"], 0)
        body = json.loads(receipts[0]["stdout"].decode("utf-8"))
        self.assertEqual(body["verdict"], "no_definite_reuse_detected")
        self.assertEqual(body["schema"], SPLIT_SCHEMA)
        self.assertEqual(body["findings"], [])
        probe = _Probe(receipts, limit=2)
        report = check_receipts(order, probe)
        self.assertEqual(probe.calls, 2)
        self._assert_success(report, 2, batches, order)
        self.assertEqual(report["coverage_count"], 1)
        self.assertEqual(report["unique_pairs"], 1)
        self.assertEqual(report["pair_appearances"], 1)
        self.assertEqual(report["repeated_coverage"], 0)
        self.assertEqual(report["reuse_warning_batches"], [])
        self.assertEqual(report["pending_review_batches"], [])
        self.assertEqual(report["verdict_batch_counts"]["no_definite_reuse_detected"], 1)
        self.assertEqual(order, [_sha(path.read_bytes()) for path in paths])

    def test_duplicate_bytes_keep_one_reuse_group(self):
        blob = _blob(1, record_id="same-bytes", notes="same bytes")
        order, paths = self._write("c2dup", 2, lambda _index: blob)
        self.assertEqual(order[0], order[1])
        receipts, batches = self._receipts(order, paths)
        self.assertEqual(receipts[0]["exit_code"], 1)
        body = json.loads(receipts[0]["stdout"].decode("utf-8"))
        groups = [item for item in body["findings"] if item["code"] == "identical_raw_bytes"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["indices"], [1, 2])
        before_order = list(order)
        before_stdout = receipts[0]["stdout"]
        report = check_receipts(order, receipts)
        self.assertEqual(order, before_order)
        self.assertEqual(receipts[0]["stdout"], before_stdout)
        self._assert_success(report, 2, batches, order)
        self.assertEqual(report["finding_counts"]["identical_raw_bytes"], 1)
        self.assertEqual(report["reuse_warning_batches"], [1])
        self.assertEqual(report["multi_index_group_count"], 0)
        self.assertNotIn("cross_use_pairs", report)

    def test_exit_three_pending_and_exit_codes_do_not_count(self):
        order, paths = self._write(
            "c2pending",
            2,
            lambda index: _blob(index, intended_use="calibration" if index == 1 else "holdout"),
        )
        receipts, batches = self._receipts(order, paths)
        self.assertEqual(receipts[0]["exit_code"], 3)
        report = check_receipts(order, receipts)
        self._assert_success(report, 2, batches, order)
        self.assertEqual(report["verdict_batch_counts"]["insufficient_to_claim_independence"], 1)
        self.assertEqual(report["reuse_warning_batches"], [])
        self.assertEqual(report["pending_review_batches"], [1])

        mismatch = dict(receipts[0])
        mismatch["exit_code"] = 1
        self._assert_error(check_receipts(order, [mismatch]), "exit_verdict_mismatch", batch=1)
        unreadable = dict(receipts[0])
        unreadable["exit_code"] = 2
        self._assert_error(check_receipts(order, [unreadable]), "unreadable_not_counted", batch=1)
        other = dict(receipts[0])
        other["exit_code"] = 9
        self._assert_error(check_receipts(order, [other]), "exit_not_counted", batch=1)

        one = self._split(paths[:1])
        self.assertEqual(one.returncode, 1)
        one_body = json.loads(one.stdout.decode("utf-8"))
        self.assertFalse(one_body["ok"])
        self.assertEqual(one_body["error"], "need_at_least_two_records")
        self.assertNotIn(os.fspath(paths[0]).encode("utf-8"), one.stdout)
        refused = check_receipts(order, [{
            "batch": 1,
            "exit_code": one.returncode,
            "stdout": one.stdout,
        }])
        self._assert_error(refused, "input_error_not_counted", batch=1)
        self.assertNotIn("need_at_least_two_records", json.dumps(refused))
        self.assertNotIn(order[0], json.dumps(refused))

        unread = self._split([self.workdir, paths[0]])
        self.assertEqual(unread.returncode, 2)
        unread_body = json.loads(unread.stdout.decode("utf-8"))
        self.assertEqual(unread_body["error"], "cannot_read_input")
        self._assert_error(check_receipts(order, [{
            "batch": 1,
            "exit_code": unread.returncode,
            "stdout": unread.stdout,
        }]), "unreadable_not_counted", batch=1)

        anonymous = check_receipts(order, [{
            "batch": 1,
            "exit_code": 1,
            "stdout": b'{"ok": false}\n',
        }])
        self._assert_error(anonymous, "anonymous_error", batch=1)
        self.assertNotIn("ok", json.dumps({key: value for key, value in anonymous.items() if key != "ok"}))

    def test_eight_record_warnings_fit_and_stay_one_group(self):
        def blob_for(index: int) -> bytes:
            if index == 2:
                return blob_for(1)
            use = "calibration" if index <= 4 else "holdout"
            return _blob(
                index,
                record_id="shared-eight",
                source_locator="same-source",
                tire_identity="TIRE-SHARED",
                tire_specification="205/55R16 synth shared",
                surface_description="synthetic shared",
                intended_use=use,
                notes="same-bytes" if index == 1 else f"distinct-note-{index}",
            )

        order, paths = self._write("c8", 8, blob_for)
        self.assertEqual(order[0], order[1])
        self.assertEqual(len(set(order)), 7)
        receipts, batches = self._receipts(order, paths)
        self.assertEqual(len(batches), 1)
        self.assertEqual(len(batches[0]), 8)
        stdout = receipts[0]["stdout"]
        self.assertLessEqual(len(stdout), MAX_STDOUT_BYTES, len(stdout))
        body = json.loads(stdout.decode("utf-8"))
        self.assertEqual(receipts[0]["exit_code"], 1)
        reuse = [item for item in body["findings"] if item["code"] == "record_id_reuse_calibration_holdout"]
        identical = [item for item in body["findings"] if item["code"] == "identical_raw_bytes"]
        self.assertEqual(len(reuse), 1)
        self.assertEqual(len(reuse[0]["indices"]), 8)
        self.assertEqual(identical[0]["indices"], [1, 2])
        self.assertGreaterEqual(len(body["findings"]), 8)
        report = check_receipts(order, receipts)
        self._assert_success(report, 8, batches, order)
        self.assertEqual(report["unique_pairs"], 28)
        self.assertEqual(report["finding_counts"]["record_id_reuse_calibration_holdout"], 1)
        self.assertEqual(report["finding_counts"]["identical_raw_bytes"], 1)
        self.assertEqual(report["multi_index_group_count"], 1)
        self.assertEqual(report["reuse_warning_batches"], [1])
        self.assertNotEqual(report["finding_counts"]["record_id_reuse_calibration_holdout"], 28)

    def test_nine_records_keep_three_index_group_and_reject_a_late_change(self):
        def blob_for(index: int) -> bytes:
            if index in (1, 2, 9):
                return _blob(
                    index,
                    record_id="shared-cross",
                    intended_use="holdout" if index == 9 else "calibration",
                )
            return _blob(index)

        order, paths = self._write("c9", 9, blob_for)
        receipts, batches = self._receipts(order, paths)
        self.assertEqual(len(batches), 3)
        cross = batches[1]
        self.assertEqual(cross, [1, 2, 3, 4, 9])
        body = json.loads(receipts[1]["stdout"].decode("utf-8"))
        groups = [item for item in body["findings"] if item["code"] == "record_id_reuse_calibration_holdout"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["indices"]), 3)
        mapped = [cross[index - 1] for index in groups[0]["indices"]]
        self.assertEqual(mapped, [1, 2, 9])
        report = check_receipts(tuple(order), iter(receipts))
        self._assert_success(report, 9, batches, order)
        self.assertEqual(report["unique_pairs"], 36)
        self.assertEqual(report["finding_counts"]["record_id_reuse_calibration_holdout"], 1)
        self.assertEqual(report["multi_index_group_count"], 1)
        self.assertNotEqual(report["pair_appearances"], 3)

        changed = [dict(item) for item in receipts]
        mutated = json.loads(changed[1]["stdout"].decode("utf-8"))
        target = next(row for row in mutated["records"] if row["sha256"] == order[0])
        target["intended_use"] = "archive_only"
        changed[1]["stdout"] = (json.dumps(mutated, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")
        late = check_receipts(order, changed)
        self._assert_error(late, "metadata_changed", batch=2)
        self.assertNotIn(order[0], json.dumps(late))
        self.assertNotIn("archive_only", json.dumps(late))

        missing = check_receipts(order, receipts[:-1])
        self._assert_error(missing, "missing_batch", batch=3)
        extra_item = {"batch": 4, "exit_code": 0, "stdout": receipts[0]["stdout"]}
        probe = _Probe(list(receipts) + [extra_item, {"batch": 5, "exit_code": 0, "stdout": b"{}"}], limit=4)
        extra = check_receipts(order, probe)
        self.assertEqual(probe.calls, 4)
        self._assert_error(extra, "extra_batch", batch=4)
        swapped = [dict(receipts[1]), dict(receipts[0]), dict(receipts[2])]
        self._assert_error(check_receipts(order, swapped), "batch_out_of_order", batch=1)

    def test_receipt_mutations_and_the_byte_ceiling(self):
        order, paths = self._write("c2mut", 2, _blob)
        receipts, _batches = self._receipts(order, paths)
        stdout = receipts[0]["stdout"]
        self.assertEqual(receipts[0]["exit_code"], 0)

        def mutated(stdout_bytes: bytes, code: str, **expect):
            item = {"batch": 1, "exit_code": 0, "stdout": stdout_bytes}
            self._assert_error(check_receipts(order, [item]), code, **expect)
            encoded = json.dumps(check_receipts(order, [item]))
            self.assertNotIn(order[0], encoded)
            self.assertNotIn(order[1], encoded)

        mutated(stdout.replace(b"{", b'{"schema":"rd72-measurement-split-1",', 1), "duplicate_key", batch=1)
        mutated(stdout[: len(stdout) // 2], "truncated", batch=1)
        mutated(stdout.replace(b'"record_count": 2', b'"record_count": true', 1), "bool_as_int", batch=1)
        mutated(stdout.replace(b'"record_count": 2', b'"record_count": NaN', 1), "non_finite", batch=1)
        mutated(stdout.replace(b'"record_count": 2', b'"record_count": Infinity', 1), "non_finite", batch=1)

        bad_index = json.loads(stdout.decode("utf-8"))
        bad_index["records"][0]["index"] = 2
        mutated((json.dumps(bad_index, ensure_ascii=True) + "\n").encode("ascii"), "bad_index", batch=1)
        out_of_range = json.loads(stdout.decode("utf-8"))
        out_of_range["records"][0]["index"] = 99
        mutated((json.dumps(out_of_range, ensure_ascii=True) + "\n").encode("ascii"), "index_out_of_range", batch=1, index=99)

        digest = json.loads(stdout.decode("utf-8"))
        digest["records"][0]["sha256"] = "0" * 64
        refused = check_receipts(order, [{
            "batch": 1,
            "exit_code": 0,
            "stdout": (json.dumps(digest, ensure_ascii=True) + "\n").encode("ascii"),
        }])
        self._assert_error(refused, "digest_mismatch", batch=1, index=1)
        self.assertNotIn("0" * 64, json.dumps(refused))
        self.assertNotIn(order[0], json.dumps(refused))

        wrong_schema = json.loads(stdout.decode("utf-8"))
        wrong_schema["schema"] = "rd72-measurement-split-2"
        mutated((json.dumps(wrong_schema, ensure_ascii=True) + "\n").encode("ascii"), "unsupported_schema", batch=1)

        body = stdout.rstrip(b"\n")
        padded = body + b" " * (MAX_STDOUT_BYTES - len(body))
        self.assertEqual(len(padded), MAX_STDOUT_BYTES)
        self.assertEqual(json.loads(padded.decode("ascii"))["ok"], True)
        accepted = check_receipts(order, [{"batch": 1, "exit_code": 0, "stdout": padded}])
        self.assertTrue(accepted["ok"], accepted.get("error"))
        over = padded + b" "
        self.assertEqual(len(over), MAX_STDOUT_BYTES + 1)
        self.assertEqual(json.loads(over.decode("ascii"))["record_count"], 2)
        self._assert_error(check_receipts(order, [{
            "batch": 1,
            "exit_code": 0,
            "stdout": over,
        }]), "receipt_too_long", batch=1)

        buf = bytearray(stdout)
        snapshot = bytes(buf)
        rejected = check_receipts(order, [{"batch": 1, "exit_code": 0, "stdout": buf}])
        self._assert_error(rejected, "invalid_receipt", batch=1)
        self.assertEqual(bytes(buf), snapshot)
        self.assertTrue(check_receipts(order, [{"batch": True, "exit_code": 0, "stdout": stdout}])["error"] == "bool_as_int")

    def test_invalid_order_is_not_echoed_and_does_not_read_receipts(self):
        class Explode:
            def __iter__(self):
                return self

            def __next__(self):
                raise AssertionError("receipts were read")

        sample = "ab" * 32
        long_token = "f" * 10000
        cases = [
            [],
            [sample],
            [format(index, "064x") for index in range(65)],
            [sample, "F" * 64],
            [sample, long_token],
            sample + sample,
        ]
        for order in cases:
            with self.subTest(order=type(order).__name__, size=len(order) if not isinstance(order, str) else "str"):
                report = check_receipts(order, Explode())
                self._assert_error(report, "invalid_order")
                encoded = json.dumps(report)
                self.assertNotIn(long_token, encoded)
                self.assertNotIn("F" * 64, encoded)
                self.assertLess(len(encoded), 400)

    def test_sixty_and_sixty_four_match_an_independent_enumeration(self):
        for count, batch_count, unique in ((60, 105, 1770), (64, 120, 2016)):
            with self.subTest(count=count):
                order, paths = self._write(f"c{count}", count, _blob)
                receipts, batches = self._receipts(order, paths)
                self.assertEqual(len(batches), batch_count)
                self.assertTrue(all(item["exit_code"] == 0 for item in receipts))
                self.assertTrue(all(len(item["stdout"]) <= MAX_STDOUT_BYTES for item in receipts))
                probe = _Probe(receipts, limit=batch_count + 1)
                report = check_receipts(order, probe)
                self.assertEqual(probe.calls, batch_count + 1)
                self._assert_success(report, count, batches, order)
                self.assertEqual(report["coverage_count"], batch_count)
                self.assertEqual(report["unique_pairs"], unique)
                if count == 60:
                    self.assertEqual(report["pair_appearances"], 2940)
                    self.assertEqual(report["repeated_coverage"], 1170)
                    tail = {"batch": 106, "exit_code": 0, "stdout": b"G116-TAIL"}
                    surplus = _Probe(list(receipts) + [None, tail], limit=batch_count + 1)
                    late_none = check_receipts(order, surplus)
                    self.assertEqual(surplus.calls, batch_count + 1)
                    self._assert_fixed(late_none, "extra_batch")
                    encoded = json.dumps(late_none)
                    self.assertNotIn("G116-TAIL", encoded)
                    self.assertNotIn("106", encoded)
                    for digest in order:
                        self.assertNotIn(digest, encoded)
                self.assertEqual(report["verdict_batch_counts"]["no_definite_reuse_detected"], batch_count)
                self.assertEqual(report["reuse_warning_count"], 0)
                self.assertEqual(report["multi_index_group_count"], 0)

    def test_surplus_values_after_the_plan_are_extra_batch(self):
        order, paths = self._write("g116extra", 2, _blob)
        receipts, _batches = self._receipts(order, paths)
        self.assertEqual(receipts[0]["exit_code"], 0)
        valid = receipts[0]
        tail = {"batch": 2, "exit_code": 0, "stdout": b"G116-TAIL-PAYLOAD"}
        snapshot = list(order)
        stdout = valid["stdout"]

        def check_extra(extra, limit_reads: int = 2):
            probe = _Probe([valid, extra, tail], limit=limit_reads)
            report = check_receipts(order, probe)
            self.assertEqual(probe.calls, limit_reads)
            return report

        for label, extra in (
            ("none", None),
            ("none-then-valid", None),
            ("false", False),
            ("empty-list", []),
            ("empty-dict", {}),
            ("empty-tuple", ()),
        ):
            with self.subTest(extra=label):
                report = check_extra(extra)
                self._assert_fixed(report, "extra_batch")
                encoded = json.dumps(report)
                self.assertNotIn("G116-TAIL-PAYLOAD", encoded)
                self.assertNotIn(order[0], encoded)
                self.assertNotIn(str(self.workdir), encoded)

        for number in (0, -1, 100_001):
            with self.subTest(batch=number):
                report = check_extra({"batch": number, "exit_code": 0, "stdout": stdout})
                self._assert_fixed(report, "extra_batch")
                self.assertNotIn(f'"batch": {number}', json.dumps(report))

        ranged = check_extra({"batch": 9, "exit_code": 0, "stdout": b"{}"})
        self._assert_fixed(ranged, "extra_batch", batch=9)
        self.assertEqual(order, snapshot)
        self.assertEqual(valid["stdout"], stdout)

    def test_finding_code_containers_are_unknown_findings(self):
        shared = _blob(1, record_id="same-bytes", notes="same bytes")
        order, paths = self._write("g116code", 2, lambda _index: shared)
        self.assertEqual(order[0], order[1])
        receipts, batches = self._receipts(order, paths)
        self.assertEqual(receipts[0]["exit_code"], 1)
        original = receipts[0]["stdout"]
        body = json.loads(original.decode("utf-8"))
        self.assertGreaterEqual(len(body["findings"]), 1)
        legal = body["findings"][0]["code"]
        self.assertIsInstance(legal, str)
        clean = check_receipts(order, receipts)
        self._assert_success(clean, 2, batches, order)
        self.assertEqual(clean["finding_counts"]["identical_raw_bytes"], 1)
        self.assertEqual(receipts[0]["stdout"], original)

        def with_code(code):
            cloned = json.loads(original.decode("utf-8"))
            cloned["findings"][0]["code"] = code
            payload = (json.dumps(cloned, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")
            return {"batch": 1, "exit_code": 1, "stdout": payload}

        accepted = check_receipts(order, [with_code(legal)])
        self._assert_success(accepted, 2, batches, order)
        self.assertEqual(accepted["finding_counts"]["identical_raw_bytes"], 1)

        containers = (
            ("array", ["G116-ARRAY-PAYLOAD", {"nested": True}]),
            ("object", {"G116-OBJECT-PAYLOAD": "secret"}),
            ("null", None),
            ("true", True),
            ("false", False),
        )
        for label, code in containers:
            with self.subTest(code=label):
                report = check_receipts(order, [with_code(code)])
                self._assert_fixed(report, "unknown_finding", batch=1)
                encoded = json.dumps(report)
                self.assertNotIn("G116-ARRAY-PAYLOAD", encoded)
                self.assertNotIn("G116-OBJECT-PAYLOAD", encoded)
                self.assertNotIn("secret", encoded)
                self.assertNotIn(order[0], encoded)
                self.assertNotIn(str(self.workdir), encoded)
                self.assertNotIn("same-bytes", encoded)

        class RaisingMap(dict):
            def get(self, key, default=None):
                raise RuntimeError("unrelated-lookup")

        saved = receipt_module._FINDING_CONFIDENCE
        try:
            receipt_module._FINDING_CONFIDENCE = RaisingMap(saved)
            with self.assertRaises(RuntimeError) as caught:
                check_receipts(order, receipts)
            self.assertEqual(str(caught.exception), "unrelated-lookup")
        finally:
            receipt_module._FINDING_CONFIDENCE = saved
        self.assertTrue(check_receipts(order, receipts)["ok"])

        def blob_for(index: int) -> bytes:
            if index in (8, 9):
                return shared
            return _blob(index)

        late_order, late_paths = self._write("g116late", 9, blob_for)
        late_receipts, late_batches = self._receipts(late_order, late_paths)
        host = None
        for number, indices in enumerate(late_batches, start=1):
            if number > len(late_batches) / 2 and all(index in indices for index in (8, 9)):
                host = number
                break
        self.assertIsNotNone(host)
        self.assertGreater(host, len(late_batches) / 2)
        late_clean = check_receipts(tuple(late_order), iter(late_receipts))
        self._assert_success(late_clean, 9, late_batches, late_order)
        self.assertGreaterEqual(late_clean["finding_counts"].get("identical_raw_bytes", 0), 1)
        kept_stdout = late_receipts[host - 1]["stdout"]
        late_body = json.loads(kept_stdout.decode("utf-8"))
        self.assertGreaterEqual(len(late_body["findings"]), 1)
        late_body["findings"][0]["code"] = {"G116-LATE-PAYLOAD": ["path"]}
        changed = [dict(item) for item in late_receipts]
        changed[host - 1]["stdout"] = (
            json.dumps(late_body, ensure_ascii=True, sort_keys=True) + "\n"
        ).encode("ascii")
        probe = _Probe(changed, limit=host)
        late = check_receipts(late_order, probe)
        self.assertEqual(probe.calls, host)
        self._assert_fixed(late, "unknown_finding", batch=host)
        encoded = json.dumps(late)
        self.assertNotIn("G116-LATE-PAYLOAD", encoded)
        self.assertNotIn(late_order[0], encoded)
        self.assertNotIn(str(self.workdir), encoded)
        self.assertEqual(late_receipts[host - 1]["stdout"], kept_stdout)

    def test_sequence_length_is_fixed_before_receipts_are_read(self):
        first, second, third, fourth = ("ab" * 32, "cd" * 32, "ef" * 32, "12" * 32)
        huge = "Z" * 10000

        class Explode:
            def __init__(self):
                self.calls = 0

            def __iter__(self):
                return self

            def __next__(self):
                self.calls += 1
                raise AssertionError("receipts were read")

        def refuse(order, fetches: int | None = None, len_calls: int | None = None):
            boom = Explode()
            report = check_receipts(order, boom)
            self._assert_fixed(report, "invalid_order")
            self.assertEqual(boom.calls, 0)
            encoded = json.dumps(report)
            self.assertNotIn(first, encoded)
            self.assertNotIn(huge, encoded)
            self.assertLess(len(encoded), 400)
            if fetches is not None:
                self.assertEqual(order.fetches, fetches)
            if len_calls is not None:
                self.assertEqual(order.len_calls, len_calls)
            return report

        class Shrink(Sequence):
            def __init__(self):
                self.fetches = 0
                self.len_calls = 0

            def __len__(self):
                self.len_calls += 1
                if self.len_calls > 2:
                    raise AssertionError("unbounded len")
                return 3 if self.len_calls == 1 else 2

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > 4:
                    raise AssertionError("unbounded fetch")
                if index >= 2:
                    raise IndexError(index)
                return (first, second, third)[index]

        class ShortProduce(Sequence):
            def __init__(self):
                self.fetches = 0
                self.yields = 0

            def __len__(self):
                return 3

            def __getitem__(self, index):
                if index >= 3:
                    raise IndexError(index)
                return (first, second, third)[index]

            def __iter__(self):
                for index in range(2):
                    self.yields += 1
                    if self.yields > 4:
                        raise AssertionError("unbounded yield")
                    self.fetches += 1
                    yield (first, second)[index]

        class ReportedShrink(Sequence):
            def __init__(self):
                self.fetches = 0
                self.len_calls = 0

            def __len__(self):
                self.len_calls += 1
                if self.len_calls > 2:
                    raise AssertionError("unbounded len")
                return 3 if self.len_calls == 1 else 2

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > 4:
                    raise AssertionError("unbounded fetch")
                if index >= 3:
                    raise IndexError(index)
                return (first, second, third)[index]

        class ExtraItem(Sequence):
            def __init__(self):
                self.fetches = 0
                self.len_calls = 0

            def __len__(self):
                self.len_calls += 1
                if self.len_calls > 2:
                    raise AssertionError("unbounded len")
                return 3

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > 4:
                    raise AssertionError("unbounded fetch")
                if index >= 4:
                    raise IndexError(index)
                return (first, second, third, fourth)[index]

        class ReportedGrow(Sequence):
            def __init__(self):
                self.fetches = 0
                self.len_calls = 0

            def __len__(self):
                self.len_calls += 1
                if self.len_calls > 2:
                    raise AssertionError("unbounded len")
                return 3 if self.len_calls == 1 else 4

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > 4:
                    raise AssertionError("unbounded fetch")
                if index >= 3:
                    raise IndexError(index)
                return (first, second, third)[index]

        class Forever(Sequence):
            def __init__(self):
                self.fetches = 0
                self.len_calls = 0

            def __len__(self):
                self.len_calls += 1
                if self.len_calls > 2:
                    raise AssertionError("unbounded len")
                return 3

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > 4:
                    raise AssertionError("unbounded fetch")
                return first

        class HugeExtra(Sequence):
            def __init__(self):
                self.fetches = 0

            def __len__(self):
                return 2

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > 3:
                    raise AssertionError("unbounded fetch")
                if index >= 3:
                    raise IndexError(index)
                if index == 2:
                    return huge
                return (first, second)[index]

        refuse(Shrink(), fetches=3, len_calls=1)
        short = ShortProduce()
        refuse(short, fetches=2)
        self.assertEqual(short.yields, 2)
        refuse(ReportedShrink(), fetches=4, len_calls=2)
        refuse(ExtraItem(), fetches=4, len_calls=1)
        refuse(ReportedGrow(), fetches=4, len_calls=2)
        refuse(Forever(), fetches=4, len_calls=1)
        refuse(HugeExtra(), fetches=3)

        order, paths = self._write("g116stable", 2, _blob)
        receipts, batches = self._receipts(order, paths)
        snapshot = list(order)
        stdout = receipts[0]["stdout"]

        class Stable(Sequence):
            def __init__(self, items):
                self._items = items
                self.fetches = 0
                self.len_calls = 0

            def __len__(self):
                self.len_calls += 1
                if self.len_calls > 2:
                    raise AssertionError("unbounded len")
                return len(self._items)

            def __getitem__(self, index):
                if type(index) is not int:
                    raise AssertionError(type(index).__name__)
                self.fetches += 1
                if self.fetches > len(self._items) + 1:
                    raise AssertionError("unbounded fetch")
                return self._items[index]

        stable = Stable(order)
        probe = _Probe(receipts, limit=2)
        report = check_receipts(stable, probe)
        self.assertEqual(probe.calls, 2)
        self.assertEqual(stable.fetches, 3)
        self.assertEqual(stable.len_calls, 2)
        self._assert_success(report, 2, batches, order)
        self.assertEqual(order, snapshot)
        self.assertEqual(receipts[0]["stdout"], stdout)
        self.assertEqual(report["reuse_warning_count"], 0)

    def test_git_status_unchanged(self):
        after = subprocess.run(
            ["git", "--no-optional-locks", "status", "--porcelain"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(after.returncode, 0, after.stderr)
        self.assertEqual(after.stdout, self.git_status)
