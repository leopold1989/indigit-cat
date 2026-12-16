"""Index plans that cover every measurement pair without reading records."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from itertools import combinations
from pathlib import Path

import tools.qa.rd72_measurement_batches as batch_mod
from tools.qa.rd72_measurement_batches import (
    COUNT_LIMIT,
    CoverageError,
    audit_coverage,
    build_plan,
    main,
)
from tools.qa.rd72_measurement_fields import SCHEMA
from tools.qa.rd72_measurement_split import MAX_RECORDS

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_batches"]
SPLIT = [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split"]
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
MODULE = ROOT / "tools" / "qa" / "rd72_measurement_batches.py"
SPLIT_SOURCE = ROOT / "tools" / "qa" / "rd72_measurement_split.py"
# Ordinary long tokens stay inside a CreateProcess command line. 32767 is the
# whole-line limit; these cases use at most 8192 characters in one argument.
_ORDINARY_ARGUMENT_LIMIT = 8192


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _run(argv: list[str], *, stdout=subprocess.PIPE, timeout: float = 30):
    return subprocess.run(
        CLI + argv,
        cwd=ROOT,
        stdout=stdout,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def _assert_shared_rejection(case, code: int, stdout: bytes, stderr: bytes, reference: bytes, argv: list[str]) -> None:
    case.assertEqual(code, 2, stderr)
    case.assertEqual(stderr, b"")
    case.assertEqual(_sha(stderr), EMPTY_SHA)
    case.assertNotEqual(stdout, b"")
    case.assertEqual(len(stdout), len(reference))
    case.assertEqual(stdout, reference)
    body = json.loads(stdout.decode("ascii"))
    case.assertEqual(body["ok"], False)
    case.assertEqual(body["error"], "invalid_arguments")
    case.assertFalse(body["pilot_write_approved"])
    case.assertEqual(body["scientific_validation"], "unvalidated")
    case.assertTrue(body["not_executed"])
    case.assertTrue(body["cannot_prove_independence"])
    case.assertNotIn("count", body)
    case.assertNotIn("batches", body)
    case.assertNotIn("unique_pairs", body)
    case.assertNotIn("pair_appearances", body)
    case.assertNotIn("repeated_coverage", body)
    case.assertNotIn("record_batch_counts", body)
    for token in argv:
        if len(token) > 2:
            encoded = token.encode("utf-8")
            case.assertNotIn(encoded, stdout)
            case.assertNotIn(encoded, stderr)


def _rejection_cases() -> list[tuple[str, list[str]]]:
    """Illegal argv values that stay short enough for CreateProcess on Windows."""
    return [
        ("missing", []),
        ("missing-value", ["--count"]),
        ("duplicate", ["--count", "60", "--count", "60"]),
        ("duplicate-different", ["--count", "60", "--count", "61"]),
        ("duplicate-equals", ["--count=60", "--count=60"]),
        ("abbrev-cou", ["--cou", "60"]),
        ("abbrev-c", ["--c", "60"]),
        ("short-c", ["-c", "60"]),
        ("help", ["--help"]),
        ("leading-zero", ["--count", "060"]),
        ("leading-zero-short", ["--count", "08"]),
        ("zeros", ["--count", "00"]),
        ("zero", ["--count", "0"]),
        ("one", ["--count", "1"]),
        ("sixty-five", ["--count", "65"]),
        ("ninety-nine", ["--count", "99"]),
        ("three-digits", ["--count", "100"]),
        ("float", ["--count", "1.5"]),
        ("exponent", ["--count", "6e1"]),
        ("plus", ["--count", "+60"]),
        ("minus", ["--count", "-1"]),
        ("space-before", ["--count", " 60"]),
        ("space-after", ["--count", "60 "]),
        ("newline", ["--count", "60\n"]),
        ("tab", ["--count", "60\t"]),
        ("empty", ["--count", ""]),
        ("fullwidth", ["--count", "６０"]),
        ("bool-word", ["--count", "True"]),
        ("hex", ["--count", "0x10"]),
        ("long-4096", ["--count", "9" * 4096]),
        ("long-8192", ["--count", "9" * 8192]),
        ("long-zeros", ["--count", "0" * 80 + "2"]),
        ("record-option", ["--count", "60", "--record", "x.json"]),
        ("file-option", ["--file", "pilot.json"]),
        ("positional", ["--count", "60", "extra"]),
        ("input-option", ["--count", "60", "--input", "tools/qa/rd72/pilot.json"]),
    ]


def _main_isolated(argv: list[str]) -> tuple[int, bytes, bytes, list[object]]:
    """Run main(argv) on private streams and record the token that reached the count gate."""
    seen: list[object] = []
    original = batch_mod._count_token

    def observe(token: object) -> int:
        seen.append(token)
        return original(token)

    out = io.StringIO()
    err = io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    batch_mod._count_token = observe
    try:
        sys.stdout = out
        sys.stderr = err
        code = main(list(argv))
    finally:
        batch_mod._count_token = original
        sys.stdout, sys.stderr = old_out, old_err
    return code, out.getvalue().encode("ascii"), err.getvalue().encode("ascii"), seen


def _expected_batches(count: int) -> list[list[int]]:
    if count <= MAX_RECORDS:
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


def _union(batches: list[list[int]]) -> tuple[set[tuple[int, int]], int]:
    seen: set[tuple[int, int]] = set()
    appearances = 0
    for batch in batches:
        for left, right in combinations(batch, 2):
            seen.add((left, right))
            appearances += 1
    return seen, appearances


class PlanCoverageTests(unittest.TestCase):
    def test_counts_2_through_64_cover_every_pair(self):
        previous: bytes | None = None
        for count in range(2, COUNT_LIMIT + 1):
            with self.subTest(count=count):
                first = _run(["--count", str(count)])
                second = _run(["--count", str(count)])
                self.assertEqual(first.returncode, 0)
                self.assertEqual(second.returncode, 0)
                self.assertEqual(first.stderr, b"")
                self.assertEqual(second.stderr, b"")
                self.assertEqual(_sha(first.stderr), EMPTY_SHA)
                self.assertEqual(first.stdout, second.stdout)
                self.assertEqual(_sha(first.stdout), _sha(second.stdout))
                self.assertNotEqual(first.stdout, previous)
                previous = first.stdout
                body = json.loads(first.stdout.decode("ascii"))
                self.assertEqual(body["ok"], True)
                self.assertEqual(body["count"], count)
                self.assertEqual(body["max_records"], 8)
                self.assertEqual(body["max_records"], MAX_RECORDS)
                self.assertFalse(body["pilot_write_approved"])
                self.assertEqual(body["scientific_validation"], "unvalidated")
                self.assertTrue(body["not_executed"])
                self.assertTrue(body["cannot_prove_independence"])
                self.assertNotIn("verdict", body)
                self.assertNotIn("findings", body)
                self.assertNotIn("sha256", body)
                self.assertNotIn("records", body)
                batches = [item["indices"] for item in body["batches"]]
                self.assertEqual([item["batch"] for item in body["batches"]], list(range(1, len(batches) + 1)))
                self.assertEqual(batches, _expected_batches(count))
                self.assertEqual(body["batch_count"], len(batches))
                for indices in batches:
                    self.assertEqual(indices, sorted(set(indices)))
                    self.assertLessEqual(len(indices), MAX_RECORDS)
                    self.assertGreaterEqual(len(indices), 2)
                expected_pairs = {(i, j) for i in range(1, count + 1) for j in range(i + 1, count + 1)}
                seen, appearances = _union(batches)
                self.assertEqual(seen, expected_pairs)
                self.assertEqual(body["unique_pairs"], len(seen))
                self.assertEqual(body["unique_pairs"], count * (count - 1) // 2)
                self.assertEqual(body["pair_appearances"], appearances)
                self.assertEqual(body["repeated_coverage"], appearances - len(seen))
                participation = [0] * count
                for indices in batches:
                    for index in indices:
                        participation[index - 1] += 1
                self.assertEqual(body["record_batch_counts"], participation)
                self.assertTrue(all(item >= 1 for item in participation))
                if count <= MAX_RECORDS:
                    self.assertEqual(body["mode"], "single_batch")
                    self.assertEqual(body["batch_count"], 1)
                    self.assertEqual(body["repeated_coverage"], 0)
                else:
                    self.assertEqual(body["mode"], "block_pairs")
                    self.assertGreater(body["batch_count"], 1)
                    blocks: list[list[int]] = []
                    start = 1
                    while start <= count:
                        stop = min(start + 3, count)
                        blocks.append(list(range(start, stop + 1)))
                        start = stop + 1
                    self.assertLessEqual(len(blocks[-1]), 4)
                    self.assertEqual(blocks[-1][-1], count)
                    for earlier in blocks[:-1]:
                        self.assertIn(earlier + blocks[-1], batches)

    def test_sixty_record_pointers(self):
        result = _run(["--count", "60"])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"")
        body = json.loads(result.stdout.decode("ascii"))
        self.assertEqual(body["batch_count"], 105)
        self.assertEqual(body["unique_pairs"], 1770)
        self.assertEqual(body["pair_appearances"], 2940)
        self.assertEqual(body["repeated_coverage"], 1170)
        self.assertEqual(body["record_batch_counts"], [14] * 60)
        self.assertTrue(all(len(item["indices"]) == 8 for item in body["batches"]))
        seen, appearances = _union([item["indices"] for item in body["batches"]])
        self.assertEqual(seen, {(i, j) for i in range(1, 61) for j in range(i + 1, 61)})
        self.assertEqual(appearances, 2940)
        self.assertEqual(len(seen), 1770)

    def test_equals_form_matches_space_form(self):
        spaced = _run(["--count", "60"])
        equals = _run(["--count=60"])
        self.assertEqual(spaced.returncode, 0)
        self.assertEqual(equals.stdout, spaced.stdout)
        self.assertEqual(equals.stderr, b"")
        direct = io.StringIO()
        old_out, old_err = sys.stdout, sys.stderr
        try:
            sys.stdout = direct
            sys.stderr = io.StringIO()
            code = main(["--count", "60"])
        finally:
            sys.stdout, sys.stderr = old_out, old_err
        self.assertEqual(code, 0)
        self.assertEqual(direct.getvalue().encode("ascii"), spaced.stdout)

    def test_main_uses_the_argument_list_not_sys_argv(self):
        old_argv = sys.argv
        old_out = sys.stdout
        out = io.StringIO()
        try:
            sys.argv = ["prog", "--count", "9", "--file", "leak.json"]
            sys.stdout = out
            code = main(["--count", "4"])
        finally:
            sys.argv = old_argv
            sys.stdout = old_out
        self.assertEqual(code, 0)
        body = json.loads(out.getvalue())
        self.assertEqual(body["count"], 4)
        self.assertEqual(body["mode"], "single_batch")
        self.assertNotIn("leak.json", out.getvalue())

    def test_import_does_not_emit_a_plan(self):
        result = subprocess.run(
            [sys.executable, "-B", "-c", "import tools.qa.rd72_measurement_batches"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"")

    def test_audit_rejects_a_missing_pair_and_an_oversized_batch(self):
        with self.assertRaises(CoverageError):
            audit_coverage(4, [[1, 2, 3]])
        with self.assertRaises(CoverageError):
            audit_coverage(9, [list(range(1, 10))])
        with self.assertRaises(CoverageError):
            audit_coverage(3, [[1, 3, 2]])
        with self.assertRaises(CoverageError):
            audit_coverage(2, [[True, 2]])
        stats = audit_coverage(3, [[1, 2, 3]])
        self.assertEqual(stats["unique_pairs"], 3)
        self.assertEqual(stats["repeated_coverage"], 0)

    def test_planner_does_not_execute_split_or_open_paths(self):
        source = MODULE.read_text(encoding="utf-8")
        self.assertIn("from tools.qa.rd72_measurement_split import MAX_RECORDS", source)
        self.assertNotIn("MAX_RECORDS =", source)
        for banned in ("subprocess", "socket", "urlopen", "Popen", "os.walk", "rglob", "screen("):
            self.assertNotIn(banned, source)
        self.assertIn("MAX_RECORDS = 8", SPLIT_SOURCE.read_text(encoding="utf-8"))


class RejectionTests(unittest.TestCase):
    def test_illegal_inputs_share_one_fixed_rejection(self):
        long_token = "9" * 100_000
        self.assertEqual(len(long_token), 100_000)
        self.assertEqual(set(long_token), {"9"})
        cases = _rejection_cases()
        reference = None
        for label, argv in cases:
            with self.subTest(label=label, mode="subprocess"):
                for token in argv:
                    self.assertLessEqual(len(token), _ORDINARY_ARGUMENT_LIMIT)
                result = _run(argv, timeout=15)
                if reference is None:
                    reference = result.stdout
                _assert_shared_rejection(self, result.returncode, result.stdout, result.stderr, reference, argv)
        self.assertIsNotNone(reference)
        self.assertNotEqual(reference, b"")
        self.assertNotIn(long_token.encode("ascii"), reference or b"")
        self.assertNotIn(b"060", reference or b"")
        self.assertNotIn(b"pilot.json", reference or b"")
        self.assertNotIn(b"x.json", reference or b"")
        hundred = ["--count", long_token]
        host_out, host_err = sys.stdout, sys.stderr
        with self.subTest(label="long-100000-main", mode="in-process"):
            self.assertIs(main, batch_mod.main)
            code, stdout, stderr, seen = _main_isolated(hundred)
            self.assertIs(sys.stdout, host_out)
            self.assertIs(sys.stderr, host_err)
            self.assertEqual(batch_mod._count_token.__name__, "_count_token")
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0], long_token)
            self.assertEqual(len(seen[0]), 100_000)
            _assert_shared_rejection(self, code, stdout, stderr, reference, hundred)
        # The 100000-character argument stays off CreateProcess. Windows returns
        # WinError 206 before the module starts. Platforms that can exec it still
        # pass the original long command, and a failed start is not caught here.
        if os.name != "nt":
            with self.subTest(label="long-100000-argv", mode="subprocess"):
                self.assertEqual(len(hundred[1]), 100_000)
                result = _run(hundred, timeout=30)
                _assert_shared_rejection(self, result.returncode, result.stdout, result.stderr, reference, hundred)


class ExistingLimitTests(unittest.TestCase):
    def test_split_still_rejects_nine_records(self):
        self.assertEqual(MAX_RECORDS, 8)
        argv = []
        for index in range(1, 10):
            argv.extend(["--record", f"r{index}.json"])
        result = subprocess.run(
            SPLIT + argv,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, b"")
        body = json.loads(result.stdout.decode("ascii"))
        self.assertEqual(body["error"], "too_many_records")
        self.assertNotIn("record_index", body)
        self.assertFalse(body["pilot_write_approved"])
        for index in range(1, 10):
            self.assertNotIn(f"r{index}.json".encode("ascii"), result.stdout)


class CrossBlockCounterexampleTests(unittest.TestCase):
    def test_real_split_catches_reuse_missed_by_sequential_eights(self):
        status_cmd = ["git", "--no-optional-locks", "status", "--porcelain"]
        before = subprocess.run(status_cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertEqual(before.returncode, 0, before.stderr)
        with tempfile.TemporaryDirectory(prefix="rd72-g95-") as tmp:
            tmp_path = Path(tmp).resolve()
            root = ROOT.resolve()
            self.assertNotEqual(tmp_path, root)
            self.assertNotIn(root, tmp_path.parents)
            files: dict[int, Path] = {}
            digests: dict[int, str] = {}
            uses = {1: "calibration", 2: "calibration", 9: "holdout"}
            for index in range(1, 17):
                record = {
                    "schema": SCHEMA,
                    "record_id": "shared-cross" if index in uses else f"synth-{index}",
                    "source_locator": f"syn-page-{index:02d}",
                    "source_category": "tire_bench",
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
                    "surface_or_drum": "drum",
                    "surface_description": f"synthetic drum {index}",
                    "observed_quantity": 10 + index,
                    "observed_unit": "N/kN",
                    "observed_detail": None,
                    "correction_applied": False,
                    "correction_method": None,
                    "uncertainty_note": "synthetic counterexample",
                    "intended_use": uses.get(index, "engineering_review"),
                    "notes": "temporary synthetic; not a published measurement",
                }
                blob = (json.dumps(record, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")
                path = tmp_path / f"m{index:02d}.json"
                path.write_bytes(blob)
                files[index] = path
                digests[index] = _sha(blob)
            plan = json.loads(_run(["--count", "16"]).stdout.decode("ascii"))
            sequential = [list(range(1, 9)), list(range(9, 17))]
            sequential_pairs, _ = _union(sequential)
            self.assertNotIn((1, 9), sequential_pairs)
            planned = next(
                item["indices"]
                for item in plan["batches"]
                if 1 in item["indices"] and 9 in item["indices"] and 2 in item["indices"]
            )
            self.assertLessEqual(len(planned), 8)

            def screen(indices: list[int]):
                result = subprocess.run(
                    SPLIT + [arg for index in indices for arg in ("--record", os.fspath(files[index]))],
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                )
                self.assertEqual(_sha(result.stderr), EMPTY_SHA)
                self.assertEqual(result.stderr, b"")
                self.assertNotIn(b"shared-cross", result.stdout)
                self.assertNotIn(b"syn-page-", result.stdout)
                self.assertNotIn(b"temporary synthetic", result.stdout)
                self.assertNotIn(str(tmp_path).encode("utf-8"), result.stdout)
                return result

            kept = []
            for group in sequential:
                result = screen(group)
                body = json.loads(result.stdout.decode("utf-8"))
                codes = {item["code"] for item in body["findings"]}
                self.assertNotIn("record_id_reuse_calibration_holdout", codes)
                kept.append((result.returncode, _sha(result.stdout), _sha(result.stderr)))
            self.assertEqual(kept[0][2], EMPTY_SHA)
            self.assertEqual(kept[1][2], EMPTY_SHA)
            self.assertEqual(len(kept[0][1]), 64)
            self.assertEqual(len(kept[1][1]), 64)
            first = screen(sequential[0])
            first_body = json.loads(first.stdout.decode("utf-8"))
            self.assertEqual(first.returncode, 1)
            self.assertEqual(_sha(first.stdout), kept[0][1])
            self.assertIn(
                "within_batch_duplicate_record_id",
                {item["code"] for item in first_body["findings"]},
            )
            caught = screen(planned)
            self.assertEqual(caught.returncode, 1)
            caught_body = json.loads(caught.stdout.decode("utf-8"))
            self.assertEqual(_sha(caught.stderr), EMPTY_SHA)
            findings = [
                item for item in caught_body["findings"]
                if item["code"] == "record_id_reuse_calibration_holdout"
            ]
            self.assertEqual(len(findings), 1)
            mapped = [planned[index - 1] for index in findings[0]["indices"]]
            self.assertEqual(mapped, [1, 2, 9])
            self.assertTrue(any(uses[left] == uses[right] for left, right in combinations(mapped, 2)))
            self.assertTrue(any({uses[left], uses[right]} == {"calibration", "holdout"} for left, right in combinations(mapped, 2)))
            self.assertEqual(len(caught_body["records"]), len(planned))
            for offset, plan_index in enumerate(planned):
                record = caught_body["records"][offset]
                self.assertEqual(record["index"], offset + 1)
                self.assertEqual(record["sha256"], digests[plan_index])
                self.assertIsInstance(record["index"], int)
                self.assertNotIsInstance(record["index"], bool)
        after = subprocess.run(status_cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertEqual(after.returncode, 0, after.stderr)
        self.assertEqual(before.stdout, after.stdout)


class StreamFailureTests(unittest.TestCase):
    def test_short_write_and_none_are_not_success(self):
        class Short:
            def write(self, text):
                return 0

            def flush(self):
                raise AssertionError("flush after short write")

        class ReturnsNone:
            def write(self, text):
                return None

            def flush(self):
                raise AssertionError("flush after None")

        for stream in (Short(), ReturnsNone()):
            err = io.StringIO()
            old_out, old_err = sys.stdout, sys.stderr
            try:
                sys.stdout = stream
                sys.stderr = err
                code = main(["--count", "4"])
            finally:
                sys.stdout, sys.stderr = old_out, old_err
            self.assertEqual(code, 1)
            body = json.loads(err.getvalue())
            self.assertEqual(body["error"], "output_io")
            self.assertNotIn("4", err.getvalue())

    def test_dev_full_does_not_exit_zero(self):
        if not Path("/dev/full").exists():
            self.skipTest("host has no /dev/full")
        with open("/dev/full", "wb") as sink:
            result = _run(["--count", "4"], stdout=sink)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertNotIn(b"Exception ignored", result.stderr)
        body = json.loads(result.stderr.decode("ascii"))
        self.assertEqual(body["error"], "output_io")
        self.assertNotIn(b"4", result.stderr)


class ManualTests(unittest.TestCase):
    def test_page_states_the_operating_rules(self):
        text = (ROOT / "tools" / "qa" / "rd72" / "MEASUREMENT_BATCHES.md").read_text(encoding="utf-8")
        for phrase in (
            "固定次序",
            "一基",
            "SHA",
            "少项",
            "重复",
            "中途",
            "不算查完",
            "多索引",
            "整批",
            "跨用途",
            "未执行",
            "不能证明独立",
            "原始资料",
            "pilot_write_approved",
            "unvalidated",
            "105",
            "1770",
            "14",
            "record_id_reuse_calibration_holdout",
            "pair_appearances",
            "unique_pairs",
            "repeated_coverage",
        ):
            self.assertIn(phrase, text)
        self.assertIn("也不能当成资料独立", text)
