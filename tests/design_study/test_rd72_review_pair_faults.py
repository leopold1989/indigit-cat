"""Unexpected projection faults stay the original object.

The two real intents are injected at _project only. MemoryError is raised
by hand and does not allocate. The command line still emits the fixed
rejection. Intent bytes do not start a run.
"""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa import rd72_design_intent
from tools.qa.rd72_design_intent import main, review_pair
from tools.qa.rd72_proposal_input import EXPECTED_SHA256

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
_MASS = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
_DRAG = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}'
_REJECT = b'{"schema":"rd72-design-intent-review-1","status":"rejected","error":"rejected_proposal"}\n'
_KINDS = (AssertionError, AttributeError, ZeroDivisionError, MemoryError)
_INTENTS = (("mass", _MASS), ("drag", _DRAG))


class _Reader:
    def __init__(self, raw: bytes) -> None:
        self.raw = raw
        self.reads = 0

    def read(self, limit: int) -> bytes:
        self.reads += 1
        if self.reads != 1:
            raise AssertionError("second read")
        return self.raw[:limit]


class _Buffer:
    def __init__(self) -> None:
        self.chunks: list[bytes] = []

    def write(self, data: bytes) -> int:
        self.chunks.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        return None


class _Stream:
    def __init__(self, buffer: _Buffer | _Reader) -> None:
        self.buffer = buffer


class ReviewPairFaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def test_two_intents_keep_the_injected_object(self) -> None:
        for intent, raw in _INTENTS:
            for kind in _KINDS:
                fault = kind("projection-fault")
                with self.subTest(intent=intent, fault=kind.__name__):
                    counts = {"propose": 0, "project": 0}
                    real_propose = rd72_design_intent.propose

                    def spy_propose(*args, _real=real_propose, **kwargs):
                        counts["propose"] += 1
                        return _real(*args, **kwargs)

                    def boom(_item, _fault=fault):
                        counts["project"] += 1
                        raise _fault

                    result = None
                    with patch("tools.qa.rd72_design_intent.propose", spy_propose), patch(
                        "tools.qa.rd72_design_intent._project", boom
                    ), patch(
                        "tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")
                    ) as rendered:
                        with self.assertRaises(kind) as caught:
                            result = review_pair(PILOT, raw)
                    self.assertIsNone(result)
                    self.assertIs(caught.exception, fault)
                    self.assertIs(type(caught.exception), kind)
                    self.assertEqual(caught.exception.args, ("projection-fault",))
                    self.assertNotIsInstance(caught.exception, ValueError)
                    self.assertEqual(counts, {"propose": 1, "project": 1})
                    self.assertEqual(rendered.call_count, 0)

    def test_command_keeps_the_fixed_rejection(self) -> None:
        for intent, raw in _INTENTS:
            for kind in _KINDS:
                fault = kind("projection-fault")
                with self.subTest(intent=intent, fault=kind.__name__):
                    reader, out, err = _Reader(raw), _Buffer(), _Buffer()
                    with patch("tools.qa.rd72_design_intent._project", side_effect=fault), patch.object(
                        sys, "stdin", _Stream(reader)
                    ), patch.object(sys, "stdout", _Stream(out)), patch.object(sys, "stderr", _Stream(err)):
                        code = main(["--include-screen", "--input", str(PILOT)])
                    stdout, stderr = b"".join(out.chunks), b"".join(err.chunks)
                    self.assertEqual(code, 2)
                    self.assertEqual(stdout, b"")
                    self.assertEqual(stderr, _REJECT)
                    blob = stdout + stderr
                    for banned in (
                        b"Traceback",
                        b"projection-fault",
                        b"AssertionError",
                        b"AttributeError",
                        b"ZeroDivisionError",
                        b"MemoryError",
                        b"1540",
                        b"0.61",
                        b"pilot.json",
                        str(PILOT).encode(),
                    ):
                        self.assertNotIn(banned, blob, banned)
                    self.assertEqual(reader.reads, 1)

    def test_overlapping_types_stay_on_the_existing_rejection(self) -> None:
        samples = (
            ValueError("marker-1540"),
            KeyError("marker-1540"),
            TypeError("marker-1540"),
            StudyError(ErrorCode.INPUT, "pilot.json", "marker-1540"),
        )
        for fault in samples:
            with self.subTest(fault=type(fault).__name__):
                result = None
                with patch("tools.qa.rd72_design_intent._project", side_effect=fault), patch(
                    "tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")
                ) as rendered:
                    with self.assertRaises(ValueError) as caught:
                        result = review_pair(PILOT, _MASS)
                self.assertIsNone(result)
                self.assertEqual(caught.exception.args, ("rejected_proposal",))
                self.assertIsNone(caught.exception.__cause__)
                self.assertTrue(caught.exception.__suppress_context__)
                self.assertIsNot(caught.exception, fault)
                self.assertNotIn("marker-1540", str(caught.exception))
                self.assertNotIn("1540", str(caught.exception))
                self.assertNotIn("pilot.json", str(caught.exception))
                self.assertEqual(rendered.call_count, 0)
