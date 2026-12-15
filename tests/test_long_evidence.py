"""Read-only matching of tagged engineering results. No build or simulation."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.qa import check_long_evidence as evidence


def digest(value):
    return hashlib.sha256(value).hexdigest()


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.run = {
            "cases": {name: {"status": "PASS"} for name in evidence.CASES},
            "trace_sha256": {name: digest(b"sample\n") for name in evidence.TRACES},
        }
        self.long = {
            "windows": self.run,
            "input_sha256_lf": {f"{i}.cpp": digest(b"source\n") for i in range(69)},
        }

    def lookup(self, pin=None):
        payload = json.dumps({"tag": evidence.TAG, "long": self.long}).encode()
        annotation = f"evidence-sha256 {pin or digest(payload)}\n".encode()
        with patch.object(evidence.subprocess, "check_output", side_effect=[annotation, payload]):
            return evidence.tagged_run(self.root, "windows")

    def test_annotated_pin_and_complete_run(self):
        self.assertEqual(self.lookup(), (self.long["input_sha256_lf"], self.run))
        with self.assertRaisesRegex(ValueError, "bind"):
            self.lookup(digest(b"unrelated"))

    def test_missing_evidence_is_not_a_match(self):
        self.run["cases"]["suspension.refinement"]["status"] = "TIMEOUT"
        with self.assertRaises(ValueError):
            self.lookup()
        self.run["cases"]["suspension.refinement"]["status"] = "PASS"
        del self.run["trace_sha256"]["drive-1.csv"]
        with self.assertRaises(ValueError):
            self.lookup()

    def test_source_line_endings_and_changed_inputs(self):
        path = self.root / "case.cpp"
        source = {path.name: digest(b"input\n")}
        path.write_bytes(b"input\r\n")
        (self.root / "ui.qml").write_bytes(b"layout")
        self.assertEqual(evidence.differences(self.root, source, sources=True), [])
        self.assertEqual(path.read_bytes(), b"input\r\n")
        path.write_bytes(b"other\n")
        self.assertEqual(evidence.differences(self.root, source, sources=True), [path.name])

    def test_trace_bytes_and_membership_are_exact(self):
        traces = self.run["trace_sha256"]
        for name in traces:
            (self.root / name).write_bytes(b"sample\n")
        self.assertEqual(evidence.differences(self.root, traces, sources=False), [])
        (self.root / "mode-2.csv").write_bytes(b"sample\r\n")
        (self.root / "drive-1-steps.csv").unlink()
        (self.root / "extra.csv").write_bytes(b"sample\n")
        self.assertCountEqual(evidence.differences(self.root, traces, sources=False),
                              ["mode-2.csv", "drive-1-steps.csv", "extra.csv"])

    def test_source_outside_checkout_does_not_match(self):
        subdir = self.root / "checkout"
        subdir.mkdir()
        (self.root / "case.cpp").write_bytes(b"case")
        outside = {"../case.cpp": digest(b"case")}
        self.assertEqual(evidence.differences(subdir, outside, sources=True), ["../case.cpp"])


if __name__ == "__main__":
    unittest.main()
