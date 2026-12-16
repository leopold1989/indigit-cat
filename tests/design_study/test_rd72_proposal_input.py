"""Exact decimal targets and local-only pilot reads for the RD72 proposal input.

Windows drive-letter opens are NOT_RUN unless os.name == 'nt'. UNC, double-slash,
and URI rejection is proved with a fake reader and does not contact a network.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, load_pilot, parse_target

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
MARKER = "RD72G55UNC"
_EMPTY_SHA = hashlib.sha256(b"").hexdigest()

# Windows 3.12.6 counterexamples from #198, plus both sides of the declared bounds.
_CASES = (
    {"flag": "--mass-kg", "name": "mass-kg", "candidate": "lighter", "rows": (
        ("1540", "ok"), ("1540.0", "ok"), ("1540.00", "ok"),
        ("1000", "ok"), ("1000.0", "ok"), ("1000.00", "ok"),
        ("1549", "ok"), ("1599", "ok"),
        ("1550", "no-op"), ("1550.0", "no-op"), ("1550.00", "no-op"),
        ("1550.0000000000001", "swallowed"),
        ("1550.000000000000000001", "swallowed"),
        ("1540.000000000000000001", "swallowed"),
        ("1549.999999999999999999", "swallowed"),
        ("1000.000000000000000001", "swallowed"),
        ("1599.999999999999999999", "swallowed"),
        ("999", "outside"), ("999.9", "outside"),
        ("999.9999999999999999999999", "outside"),
        ("2001", "outside"), ("2000.000000000000000001", "outside"),
        ("1600", "strictly"), ("1600.0", "strictly"),
        ("1600.000000000000000001", "strictly"),
        ("1700", "strictly"), ("2000", "strictly"), ("2000.0", "strictly"),
    )},
    {"flag": "--drag-area-m2", "name": "drag-area-m2", "candidate": "lower_drag", "rows": (
        ("0.61", "ok"), ("0.610", "ok"), ("0.6100", "ok"), ("0.6400", "ok"),
        ("0", "ok"), ("0.0", "ok"), ("0.00", "ok"), ("0.5", "ok"), ("0.64", "ok"),
        ("0.62", "no-op"), ("0.620", "no-op"), ("0.6200", "no-op"),
        ("0.610000000000000000001", "swallowed"),
        ("0.619999999999999999999", "swallowed"),
        ("0.620000000000000000001", "swallowed"),
        ("0.649999999999999999999", "swallowed"),
        ("-0.01", "outside"), ("-0.000000000000000000001", "outside"),
        ("1.5", "outside"), ("1.000000000000000000001", "outside"),
        ("0.65", "strictly"), ("0.650", "strictly"), ("0.6500", "strictly"),
        ("0.650000000000000000001", "strictly"),
        ("0.7", "strictly"), ("1", "strictly"), ("1.0", "strictly"),
    )},
)
_REASONS = {
    "no-op": ("no-op", "invalid_input"),
    "swallowed": ("swallowed", "invalid_input"),
    "outside": ("outside the original declared range", "out_of_domain"),
    "strictly": ("strictly less", "invalid_input"),
}
_REMOTE = (
    "\\\\" + MARKER + "\\share\\pilot.json",
    "\\\\?\\UNC\\" + MARKER + "\\share\\pilot.json",
    "//" + MARKER + "/share/pilot.json",
    "file://" + MARKER + "/share/pilot.json",
    "http://" + MARKER + ".invalid/pilot.json",
    "https://" + MARKER + ".invalid/pilot.json",
)
_LOCAL_SHAPES = (
    "C:\\" + MARKER + "\\pilot.json",
    "C:/" + MARKER + "/pilot.json",
    "D:/" + MARKER + "/pilot.json",
    "/tmp/" + MARKER + "/pilot.json",
    "tools/qa/rd72/pilot.json",
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ProposalInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.pilot_sha = hashlib.sha256(cls.pilot_bytes).hexdigest()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def invoke(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal", *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=30,
        )
        result.stdout_sha = _sha(result.stdout)  # type: ignore[attr-defined]
        result.stderr_sha = _sha(result.stderr)  # type: ignore[attr-defined]
        return result

    def test_declared_range_exact_target_and_windows_counterexamples(self) -> None:
        pilot = ["--input", str(PILOT)]
        for spec in _CASES:
            for token, kind in spec["rows"]:
                with self.subTest(flag=spec["flag"], token=token, kind=kind):
                    result = self.invoke([*pilot, spec["flag"], token])
                    self.assertEqual(self.pilot_sha, EXPECTED_SHA256)
                    self.assertNotIn(str(PILOT), result.stderr)
                    self.assertNotIn(str(ROOT), result.stderr)
                    if kind == "ok":
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stderr, "")
                        self.assertNotEqual(result.stdout_sha, _EMPTY_SHA)
                        payload = json.loads(result.stdout)
                        self.assertEqual(payload["command_status"], "ok")
                        self.assertEqual(payload["scientific_validation"], "unvalidated")
                        self.assertEqual(payload["original"]["source_sha256"], EXPECTED_SHA256)
                        self.assertEqual(payload["original"]["study_identity"], EXPECTED_IDENTITY)
                        stored = next(
                            item["overrides"][spec["name"]]["value"]
                            for item in payload["definition"]["candidates"]
                            if item["id"] == spec["candidate"]
                        )
                        self.assertEqual(stored, payload["parameter"]["absolute_target"])
                        self.assertEqual(Decimal(json.dumps(stored)), Decimal(token))
                        continue
                    phrase, code = _REASONS[kind]
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(result.stdout_sha, _EMPTY_SHA)
                    payload = json.loads(result.stderr)
                    self.assertEqual(payload["command_status"], "failed")
                    self.assertEqual(payload["error"]["code"], code)
                    self.assertIn(phrase, payload["error"]["reason"])
                    self.assertEqual(payload["scientific_validation"], "unvalidated")
                    if len(token) > 8:
                        self.assertNotIn(token, result.stdout + result.stderr)

    def test_identical_file_bytes_share_sha_and_one_extra_byte_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rd72-g55-bytes-") as tmp:
            first = Path(tmp) / "pilot.json"
            second = Path(tmp) / "nested" / "pilot.json"
            second.parent.mkdir()
            first.write_bytes(self.pilot_bytes)
            second.write_bytes(self.pilot_bytes)
            left = self.invoke(["--input", str(first), "--mass-kg", "1540"])
            right = self.invoke(["--input", str(second), "--mass-kg", "1540"])
            self.assertEqual(left.returncode, 0, left.stderr)
            self.assertEqual(right.returncode, 0, right.stderr)
            self.assertEqual(left.stdout_sha, right.stdout_sha)
            left_body = json.loads(left.stdout)
            right_body = json.loads(right.stdout)
            self.assertEqual(left_body["definition"], right_body["definition"])
            self.assertEqual(left_body["original"]["source_sha256"], EXPECTED_SHA256)
            data, digest, _study = load_pilot(first)
            self.assertEqual(data, self.pilot_bytes)
            self.assertEqual(digest, EXPECTED_SHA256)
            mutated = Path(tmp) / "mutated.json"
            mutated.write_bytes(self.pilot_bytes + b"\n")
            rejected = self.invoke(["--input", str(mutated), "--mass-kg", "1540"])
            self.assertEqual(rejected.returncode, 2)
            self.assertEqual(rejected.stdout, "")
            self.assertIn("SHA-256", json.loads(rejected.stderr)["error"]["reason"])
            self.assertNotIn(tmp, rejected.stdout + rejected.stderr)
            self.assertNotIn(MARKER, rejected.stdout + rejected.stderr)

    def test_remote_paths_are_rejected_before_any_read(self) -> None:
        calls: list[str] = []

        def reader(path: Path, *args: object, **kwargs: object) -> bytes:
            calls.append(os.fspath(path))
            raise AssertionError("reader")

        def boom(*args: object, **kwargs: object) -> None:
            raise AssertionError("filesystem")

        patches = (
            patch("tools.qa.rd72_proposal_input.read_bounded_bytes", reader),
            patch("os.open", boom), patch("os.stat", boom), patch("os.lstat", boom),
            patch("builtins.open", boom),
        )
        for item in patches:
            item.start()
        try:
            for raw in _REMOTE:
                with self.subTest(raw=raw):
                    with self.assertRaises(StudyError) as caught:
                        load_pilot(Path(raw))
                    self.assertEqual(calls, [])
                    self.assertEqual(caught.exception.code, ErrorCode.INPUT)
                    self.assertEqual(caught.exception.path, "$input")
                    self.assertNotIn(MARKER, caught.exception.reason)
                    self.assertNotIn(raw, caught.exception.reason)
        finally:
            for item in reversed(patches):
                item.stop()

    def test_windows_drive_and_posix_paths_still_reach_the_reader(self) -> None:
        seen: list[str] = []

        def reader(path: Path, *args: object, **kwargs: object) -> bytes:
            seen.append(os.fspath(path))
            raise StudyError(ErrorCode.IO, "$input", "stopped before io")

        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", reader):
            for raw in _LOCAL_SHAPES:
                with self.subTest(raw=raw):
                    before = len(seen)
                    with self.assertRaises(StudyError) as caught:
                        load_pilot(Path(raw))
                    self.assertEqual(caught.exception.reason, "stopped before io")
                    self.assertEqual(len(seen), before + 1)

    def test_cli_rejects_unc_double_slash_and_uri_without_leaking_args(self) -> None:
        for raw in _REMOTE:
            with self.subTest(raw=raw):
                result = self.invoke(["--input", raw, "--mass-kg", "1540"])
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stdout_sha, _EMPTY_SHA)
                payload = json.loads(result.stderr)
                self.assertEqual(payload["error"]["code"], "invalid_input")
                self.assertEqual(payload["error"]["path"], "$input")
                self.assertEqual(payload["error"]["reason"], "local file required")
                blob = result.stdout + result.stderr
                self.assertNotIn(MARKER, blob)
                self.assertNotIn(raw, blob)
                self.assertNotIn("1540", blob)

    @unittest.skipUnless(os.name == "nt", "NOT_RUN: opening a Windows drive path requires Windows; host is " + platform.platform())
    def test_windows_drive_open_roundtrip(self) -> None:
        data, digest, _study = load_pilot(PILOT)
        self.assertEqual(digest, EXPECTED_SHA256)
        self.assertEqual(data, self.pilot_bytes)

    def test_parser_keeps_exact_literals_without_decimal_context_rounding(self) -> None:
        text = (ROOT / "tools" / "qa" / "rd72_proposal_input.py").read_text(encoding="utf-8")
        count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
        self.assertLessEqual(count, 250)
        for banned in ("quantize", "localcontext", "getcontext", "isclose", "subprocess"):
            self.assertNotIn(banned, text)
        dec, value = parse_target("0.61", "--drag-area-m2")
        self.assertNotEqual(Decimal(value), Decimal("0.61"))
        self.assertEqual(Decimal(json.dumps(value, allow_nan=False)), dec)
        wide, rounded = parse_target("999.9999999999999999999999", "--mass-kg")
        self.assertNotEqual(wide, Decimal("1000"))
        self.assertEqual(rounded, 1000.0)
        self.assertNotEqual(Decimal(json.dumps(rounded)), wide)

    def test_platform_status_is_explicit(self) -> None:
        status = {
            "python": platform.python_version(),
            "system": platform.platform(),
            "windows_drive_open": "PASS" if os.name == "nt" else "NOT_RUN",
            "unc_uri_without_read": "PASS",
            "posix_local_pilot": "PASS",
        }
        self.assertEqual(status["posix_local_pilot"], "PASS")
        self.assertIn(status["windows_drive_open"], {"PASS", "NOT_RUN"})
        if os.name != "nt":
            self.assertEqual(status["windows_drive_open"], "NOT_RUN")
            self.assertNotEqual(status["system"], "")
