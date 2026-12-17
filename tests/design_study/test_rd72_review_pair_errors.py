"""Projection faults stay distinct from proposal rejection.

_write encodes text and writes those bytes to stream.buffer. review_pair's two
return values, the in-memory buffer, and the proposal HTML stay that LF image
on every host. StringIO(newline=None) keeps the characters it is given; it does
not write os.linesep and is not a host text stream. Host text is a TextIOWrapper
over BytesIO: newline="\\n" and newline="\\r\\n" are the two legal images, and
newline=None writes this process's text newline. CR, a mixed ending, and CRCRLF are not images
of the document. Ordinary source and Markdown may be uniform LF or one uniform
CRLF checkout. The pilot stays the locked LF blob. Comparisons use the raw
bytes. strip() collapses a single ending and is not acceptance.
"""

from __future__ import annotations

import hashlib
import inspect
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa import rd72_design_intent, rd72_proposal
from tools.qa.rd72_design_intent import main, review_pair
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256
from tools.qa.rd72_proposal_screen import _project
from tools.qa.rd72_proposal_screen_report import render_html

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
MODULE = ROOT / "tools" / "qa" / "rd72_design_intent.py"
DOC = ROOT / "tools" / "qa" / "rd72" / "INTENT_REVIEW_PAIR.md"
_MASS = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
_DRAG = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}'
_REJECT = b'{"schema":"rd72-design-intent-review-1","status":"rejected","error":"rejected_proposal"}\n'
_REAL_REJECTIONS = (
    ("mass-kg", "1550", "kg"),
    ("mass-kg", "1600", "kg"),
    ("mass-kg", "999", "kg"),
    ("drag-area-m2", "0.62", "m^2"),
)


def _intent(parameter: str, target: str, unit: str) -> bytes:
    body = {"schema": "rd72-design-intent-1", "parameter": parameter, "target": target, "unit": unit}
    return json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _uniform_crlf(data: bytes) -> bool:
    """True when every newline is CRLF. A bare CR or a bare LF is false."""
    if b"\n" not in data:
        return False
    index = 0
    size = len(data)
    while index < size:
        if data[index] == 0x0D:
            if index + 1 >= size or data[index + 1] != 0x0A:
                return False
            index += 2
            continue
        if data[index] == 0x0A:
            return False
        index += 1
    return True


def _canonical_lf(data: bytes) -> bytes | None:
    """LF bytes, or the LF bytes behind one uniform CRLF checkout.

    A BOM, a bare CR, mixed endings, or CRCRLF returns None. CR bytes are not
    stripped unless the whole buffer is uniform CRLF.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        return None
    if b"\r" not in data:
        return data
    if not _uniform_crlf(data):
        return None
    restored = data.replace(b"\r\n", b"\n")
    if b"\r" in restored or restored.count(b"\n") != data.count(b"\n"):
        return None
    return restored


def _stringio_text(logical: str, newline: str | None) -> str:
    buffer = io.StringIO(newline=newline)
    buffer.write(logical)
    return buffer.getvalue()


def _wrapper_bytes(logical: str, newline: str | None) -> bytes:
    raw = io.BytesIO()
    wrapper = io.TextIOWrapper(raw, encoding="utf-8", newline=newline)
    wrapper.write(logical)
    wrapper.flush()
    return raw.getvalue()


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


class ReviewPairErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def _cli(self, raw: bytes) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--include-screen", "--input", str(PILOT)],
            cwd=ROOT, input=raw, capture_output=True, check=False, timeout=60,
        )

    def _main(self, raw: bytes) -> tuple[int, bytes, bytes, _Reader]:
        reader, out, err = _Reader(raw), _Buffer(), _Buffer()
        with patch.object(sys, "stdin", _Stream(reader)), patch.object(sys, "stdout", _Stream(out)), patch.object(
            sys, "stderr", _Stream(err)
        ):
            code = main(["--include-screen", "--input", str(PILOT)])
        return code, b"".join(out.chunks), b"".join(err.chunks), reader

    def _text_checkout(self, data: bytes, label: str) -> str:
        view = _canonical_lf(data)
        if view is None:
            self.fail(f"{label} is not uniform LF or CRLF")
        self.assertNotIn(b"\r", view, label)
        self.assertIn(b"\n", view, label)
        crlf = view.replace(b"\n", b"\r\n")
        crcrlf = crlf.replace(b"\n", b"\r\n")
        mixed = crlf.replace(b"\r\n", b"\n", 1)
        self.assertTrue(_uniform_crlf(crlf), label)
        self.assertEqual(_canonical_lf(crlf), view, label)
        self.assertIn(data, (view, crlf), label)
        self.assertIn(b"\r\r\n", crcrlf, label)
        self.assertIsNone(_canonical_lf(crcrlf), label)
        self.assertNotEqual(crcrlf, view, label)
        self.assertNotEqual(crcrlf, crlf, label)
        self.assertIsNone(_canonical_lf(mixed), label)
        self.assertNotIn(mixed, (view, crlf), label)
        return view.decode("utf-8")

    def _lock_lf(self, blob: bytes, *, single_line: bool) -> None:
        self.assertIsInstance(blob, bytes)
        self.assertNotIn(b"\r", blob)
        self.assertTrue(blob.endswith(b"\n"))
        logical = blob.decode("utf-8")
        lf = logical.encode("utf-8")
        crlf = lf.replace(b"\n", b"\r\n")
        crcrlf = crlf.replace(b"\n", b"\r\n")
        self.assertEqual(blob, lf)
        held = io.StringIO(newline="\n")
        held.write(logical)
        self.assertEqual(held.getvalue().encode("utf-8"), blob)
        character = io.StringIO(newline=None)
        character.write(logical)
        self.assertEqual(character.getvalue().encode("utf-8"), blob)
        self.assertNotIn("\r", character.getvalue())
        crlf_io = io.StringIO(newline="\r\n")
        crlf_io.write(logical)
        bare = io.StringIO(newline="\r")
        bare.write(logical)
        crlf_bytes = crlf_io.getvalue().encode("utf-8")
        cr_bytes = bare.getvalue().encode("utf-8")
        self.assertEqual(crlf_bytes, crlf)
        self.assertEqual(_stringio_text(logical, "\r\n").encode("utf-8"), crlf_bytes)
        self.assertNotEqual(blob, crlf_bytes)
        self.assertNotEqual(blob, cr_bytes)
        self.assertNotEqual(blob, crcrlf)
        self.assertNotEqual(hashlib.sha256(blob).hexdigest(), hashlib.sha256(crlf_bytes).hexdigest())
        self.assertNotEqual(hashlib.sha256(blob).hexdigest(), hashlib.sha256(cr_bytes).hexdigest())
        self.assertNotEqual(_sha256(blob), _sha256(crcrlf))
        self.assertIn(b"\r\r\n", crcrlf)
        self.assertIsNone(_canonical_lf(crcrlf))
        self.assertEqual(_canonical_lf(crlf), lf)
        self.assertEqual(_wrapper_bytes(logical, "\n"), lf)
        self.assertEqual(_wrapper_bytes(logical, "\r\n"), crlf)
        probe = _wrapper_bytes("\n", None)
        self.assertIn(probe, (b"\n", b"\r\n"))
        host = _wrapper_bytes(logical, None)
        self.assertEqual(host, logical.replace("\n", probe.decode("ascii")).encode("utf-8"))
        self.assertEqual(character.getvalue().encode("utf-8") == host, probe == b"\n")
        if probe == b"\r\n":
            self.assertEqual(host, crlf)
            self.assertNotEqual(blob, host)
        else:
            self.assertEqual(host, lf)
            self.assertNotEqual(host, crlf)
        binary = io.BytesIO()
        self.assertEqual(binary.write(lf), len(lf))
        self.assertEqual(binary.getvalue(), blob)
        other = io.BytesIO()
        self.assertEqual(other.write(crlf), len(crlf))
        self.assertEqual(other.getvalue(), crlf)
        self.assertNotEqual(binary.getvalue(), other.getvalue())
        translated = io.TextIOWrapper(io.BytesIO(crcrlf), encoding="utf-8", newline=None).read()
        self.assertNotEqual(translated, logical)
        self.assertNotEqual(translated.encode("utf-8"), lf)
        self.assertNotEqual(translated.encode("utf-8"), crlf)
        kept = io.TextIOWrapper(io.BytesIO(crcrlf), encoding="utf-8", newline="").read()
        self.assertEqual(kept.encode("utf-8"), crcrlf)
        self.assertNotEqual(kept, logical)
        if lf.count(b"\n") >= 2:
            mixed = lf.replace(b"\n", b"\r\n", 1)
            self.assertIsNone(_canonical_lf(mixed))
            self.assertNotEqual(blob, mixed)
            self.assertNotEqual(mixed, lf)
            self.assertNotEqual(mixed, crlf)
        if single_line:
            self.assertEqual(blob.count(b"\n"), 1)
            self.assertEqual(logical.count("\n"), 1)
            self.assertEqual(blob.strip(), crlf_bytes.strip())
            self.assertEqual(blob.strip(), cr_bytes.strip())
            self.assertEqual(blob.strip(), crcrlf.strip())
            self.assertNotEqual(blob, crcrlf)

    def test_boundary_stays_on_project_and_the_note_names_each_class(self) -> None:
        self.assertEqual(tuple(inspect.signature(review_pair).parameters), ("source", "raw"))
        source = self._text_checkout(MODULE.read_bytes(), "module")
        bundle = source.split("def _bundle", 1)[1].split("def _error_text", 1)[0]
        command = source.split("def main", 1)[1].split("def review_pair", 1)[0]
        pair = source.split("def review_pair", 1)[1]
        self.assertEqual(source.count("except (Exception, SystemExit)"), 1)
        self.assertIn("except (Exception, SystemExit)", bundle)
        self.assertNotIn("except (Exception, SystemExit)", command)
        self.assertNotIn("except Exception", command)
        self.assertIn("_bundle(raw, proposal)", command)
        self.assertNotIn("keep_faults", command)
        self.assertIn("keep_faults=True", pair)
        text = self._text_checkout(DOC.read_bytes(), "note")
        attributes = self._text_checkout(
            (ROOT / "tools" / "qa" / "rd72" / ".gitattributes").read_bytes(), "attributes"
        )
        self.assertIn("pilot.json -text linguist-generated", attributes.splitlines())
        self.assertNotIn(b"\r", self.pilot_bytes)
        self.assertIn(b"\n", self.pilot_bytes)
        self.assertEqual(_sha256(self.pilot_bytes), EXPECTED_SHA256)
        pilot_crlf = self.pilot_bytes.replace(b"\n", b"\r\n")
        pilot_crcrlf = pilot_crlf.replace(b"\n", b"\r\n")
        self.assertEqual(_canonical_lf(pilot_crlf), self.pilot_bytes)
        self.assertNotEqual(pilot_crlf, self.pilot_bytes)
        self.assertNotEqual(_sha256(pilot_crlf), EXPECTED_SHA256)
        self.assertIn(b"\r\r\n", pilot_crcrlf)
        self.assertIsNone(_canonical_lf(pilot_crcrlf))
        self.assertNotEqual(_sha256(pilot_crcrlf), EXPECTED_SHA256)
        for phrase in (
            "RuntimeError",
            "SystemExit",
            "rejected_proposal",
            "bounded output",
            "StudyError",
            "_project",
            "review_pair",
            "故障注入",
            "真实输入",
            "编程故障的适用对象",
            "不返回 JSON 或 HTML",
            "异常对象",
            "堆栈",
            "绝对路径",
            "unvalidated",
            "16384",
            "4096",
        ):
            self.assertIn(phrase, text, phrase)
        for banned in ("subprocess", "python -c", "ExecutionPolicy", "os.system", "/data1", "SKSJPT", "keep_faults"):
            self.assertNotIn(banned, text, banned)

    def test_one_snapshot_legal_bytes_and_two_newline_counterexamples(self) -> None:
        cases = (("mass", _MASS), ("drag", _DRAG))
        for name, raw in cases:
            with self.subTest(name=name):
                counts = {"propose": 0, "load": 0, "project": 0, "html": 0}
                real_propose = rd72_design_intent.propose
                real_load = rd72_proposal.load_pilot
                real_project = rd72_design_intent._project

                def spy_propose(*args, _real=real_propose, **kwargs):
                    counts["propose"] += 1
                    return _real(*args, **kwargs)

                def spy_load(path, _real=real_load):
                    counts["load"] += 1
                    self.assertIs(path, PILOT)
                    return _real(path)

                def spy_project(proposal, _real=real_project):
                    counts["project"] += 1
                    return _real(proposal)

                def spy_html(screen, _real=render_html):
                    counts["html"] += 1
                    return _real(screen)

                with patch("tools.qa.rd72_design_intent.propose", spy_propose), patch(
                    "tools.qa.rd72_proposal.load_pilot", spy_load
                ), patch("tools.qa.rd72_design_intent._project", spy_project), patch(
                    "tools.qa.rd72_proposal_screen_report.render_html", spy_html
                ), patch("tools.qa.rd72_proposal_screen.screen", side_effect=AssertionError("second screen")), patch(
                    "tools.qa.rd72_proposal_screen.propose", side_effect=AssertionError("second propose")
                ):
                    review, html = review_pair(PILOT, raw)
                self.assertEqual(counts, {"propose": 1, "load": 1, "project": 1, "html": 1})
                self.assertIs(type(review), bytes)
                self.assertIs(type(html), bytes)
                self.assertNotEqual(review, html)
                proc = self._cli(raw)
                self.assertEqual(proc.returncode, 0)
                self.assertIs(type(proc.stdout), bytes)
                self.assertIs(type(proc.stderr), bytes)
                self.assertEqual(proc.stderr, b"")
                self.assertEqual(proc.stdout, review)
                code, out, err, reader = self._main(raw)
                self.assertEqual(code, 0)
                self.assertEqual(out, review)
                self.assertEqual(err, b"")
                self.assertEqual(reader.reads, 1)
                self._lock_lf(review, single_line=True)
                self._lock_lf(html, single_line=False)
                self._lock_lf(proc.stdout, single_line=True)
                sink = _Stream(_Buffer())
                rd72_design_intent._write(sink, review.decode("ascii"))
                written = b"".join(sink.buffer.chunks)
                self.assertEqual(written, review)
                self.assertNotIn(b"\r", written)
                self.assertTrue(written.endswith(b"\n"))
                payload = json.loads(review.decode("ascii"))
                self.assertEqual(payload["review"]["scientific_validation"], "unvalidated")
                self.assertIs(payload["review"]["pilot_write_approved"], False)
                self.assertEqual(payload["review"]["original"]["study_identity"], EXPECTED_IDENTITY)
                self.assertEqual(payload["review"]["intent_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertNotIn(b"\r", proc.stdout)
                self.assertNotIn(b"\r", html)

        review, html = review_pair(PILOT, _MASS)
        for ending, label in ((b"\r\n", "crlf"), (b"\r", "cr")):
            with self.subTest(ending=label):
                foreign = _MASS + ending
                self.assertEqual(foreign.strip(), _MASS)
                self.assertNotEqual(foreign, _MASS)
                other, page = review_pair(PILOT, foreign)
                self.assertNotEqual(hashlib.sha256(foreign).hexdigest(), hashlib.sha256(_MASS).hexdigest())
                self.assertNotEqual(other, review)
                self.assertEqual(page, html)
                self.assertEqual(json.loads(other.decode("ascii"))["review"]["intent_sha256"], hashlib.sha256(foreign).hexdigest())
                proc = self._cli(foreign)
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout, other)
                self.assertEqual(proc.stderr, b"")
                self._lock_lf(proc.stdout, single_line=True)

    def test_real_inputs_stay_on_the_rejection_contract(self) -> None:
        for parameter, target, unit in _REAL_REJECTIONS:
            raw = _intent(parameter, target, unit)
            with self.subTest(target=target):
                result = None
                with self.assertRaises(ValueError) as caught:
                    result = review_pair(PILOT, raw)
                self.assertIsNone(result)
                self.assertEqual(caught.exception.args, ("rejected_proposal",))
                self.assertIsNone(caught.exception.__cause__)
                self.assertTrue(caught.exception.__suppress_context__)
                self.assertNotIn(target, str(caught.exception))
                self.assertNotIn("pilot.json", str(caught.exception))
                self.assertNotIsInstance(caught.exception, RuntimeError)
        for raw in (b"", b"\r\n", b"\r", _MASS + b"\r\n" + _DRAG):
            with self.subTest(raw=raw):
                with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")) as planned:
                    result = None
                    with self.assertRaises(rd72_design_intent._Intent):
                        result = review_pair(PILOT, raw)
                self.assertIsNone(result)
                self.assertEqual(planned.call_count, 0)
        for target, unit, parameter in (("1550", "kg", "mass-kg"), ("0.62", "m^2", "drag-area-m2")):
            proc = self._cli(_intent(parameter, target, unit))
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, b"")
            self.assertEqual(proc.stderr, _REJECT)
            self._lock_lf(proc.stderr, single_line=True)
            self.assertNotIn(target.encode("ascii"), proc.stderr)
            self.assertNotIn(b"pilot.json", proc.stderr)
            self.assertNotIn(b"Traceback", proc.stderr)

        proposal = propose(PILOT, mass_kg="1540")

        def mismatch(item):
            payload = _project(item)
            payload["proposal_study_identity"] = "0" * 64
            return payload

        def study(_item):
            raise StudyError(ErrorCode.INPUT, "$screen", "marker 1540")

        def odd(item):
            payload = _project(item)
            payload["pad"] = object()
            return payload

        for project in (mismatch, study, odd):
            with patch("tools.qa.rd72_design_intent.propose", return_value=proposal), patch(
                "tools.qa.rd72_design_intent._project", project
            ), patch("tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")) as rendered:
                result = None
                with self.assertRaises(ValueError) as caught:
                    result = review_pair(PILOT, _MASS)
            self.assertIsNone(result)
            self.assertEqual(caught.exception.args, ("rejected_proposal",))
            self.assertIsNone(caught.exception.__cause__)
            self.assertNotIn("1540", str(caught.exception))
            self.assertNotIn(str(PILOT), str(caught.exception))
            self.assertEqual(rendered.call_count, 0)

    def test_injected_runtime_error_propagates_without_a_partial_pair(self) -> None:
        samples = (
            ("mass", _MASS, RuntimeError("projection-fault")),
            ("drag", _DRAG, RuntimeError(str(PILOT) + " marker 1540")),
            ("subclass", _MASS, NotImplementedError("projection-fault")),
        )
        for name, raw, fault in samples:
            with self.subTest(name=name):
                counts = {"load": 0, "project": 0}
                real_load = rd72_proposal.load_pilot

                def spy_load(path, _real=real_load):
                    counts["load"] += 1
                    return _real(path)

                def boom(_item, _fault=fault):
                    counts["project"] += 1
                    raise _fault

                result = None
                with patch("tools.qa.rd72_proposal.load_pilot", spy_load), patch(
                    "tools.qa.rd72_design_intent._project", boom
                ), patch("tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")) as rendered:
                    with self.assertRaises(type(fault)) as caught:
                        result = review_pair(PILOT, raw)
                self.assertIsNone(result)
                self.assertIs(type(caught.exception), type(fault))
                self.assertEqual(caught.exception.args, fault.args)
                self.assertNotIsInstance(caught.exception, ValueError)
                self.assertEqual(counts, {"load": 1, "project": 1})
                self.assertEqual(rendered.call_count, 0)

    def test_injected_system_exit_is_an_abort(self) -> None:
        samples = (
            ("mass-code", _MASS, SystemExit(3)),
            ("drag-zero", _DRAG, SystemExit(0)),
            ("mass-text", _MASS, SystemExit(str(PILOT) + " marker 1540")),
            ("drag-empty", _DRAG, SystemExit()),
        )
        for name, raw, fault in samples:
            with self.subTest(name=name):
                counts = {"load": 0}

                def spy_load(path, _real=rd72_proposal.load_pilot):
                    counts["load"] += 1
                    return _real(path)

                result = None
                with patch("tools.qa.rd72_proposal.load_pilot", spy_load), patch(
                    "tools.qa.rd72_design_intent._project", side_effect=fault
                ), patch("tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")) as rendered:
                    with self.assertRaises(SystemExit) as caught:
                        result = review_pair(PILOT, raw)
                self.assertIsNone(result)
                self.assertIs(type(caught.exception), SystemExit)
                self.assertEqual(caught.exception.code, fault.code)
                self.assertNotIsInstance(caught.exception, ValueError)
                self.assertEqual(counts["load"], 1)
                self.assertEqual(rendered.call_count, 0)

    def test_cli_keeps_the_fixed_rejection_for_injected_faults(self) -> None:
        faults = (
            ("runtime", RuntimeError(str(PILOT) + " marker 1540")),
            ("subclass", NotImplementedError(str(PILOT) + " marker 1540")),
            ("exit-code", SystemExit(3)),
            ("exit-text", SystemExit(str(PILOT) + " marker 1540")),
        )
        for name, fault in faults:
            for raw in (_MASS, _DRAG):
                with self.subTest(name=name, parameter=raw[20:40]):
                    counts = {"load": 0}
                    real_load = rd72_proposal.load_pilot

                    def spy_load(path, _real=real_load):
                        counts["load"] += 1
                        return _real(path)

                    reader, out, err = _Reader(raw), _Buffer(), _Buffer()
                    with patch("tools.qa.rd72_proposal.load_pilot", spy_load), patch(
                        "tools.qa.rd72_design_intent._project", side_effect=fault
                    ), patch.object(sys, "stdin", _Stream(reader)), patch.object(
                        sys, "stdout", _Stream(out)
                    ), patch.object(sys, "stderr", _Stream(err)):
                        code = main(["--include-screen", "--input", str(PILOT)])
                    stdout, stderr = b"".join(out.chunks), b"".join(err.chunks)
                    self.assertEqual(code, 2)
                    self.assertEqual(stdout, b"")
                    self.assertEqual(stderr, _REJECT)
                    self._lock_lf(stderr, single_line=True)
                    blob = stdout + stderr
                    self.assertNotIn(str(PILOT).encode(), blob)
                    self.assertNotIn(b"pilot.json", blob)
                    self.assertNotIn(b"1540", blob)
                    self.assertNotIn(b"0.61", blob)
                    self.assertNotIn(b"Traceback", blob)
                    self.assertNotIn(b"RuntimeError", blob)
                    self.assertNotIn(b"SystemExit", blob)
                    self.assertNotIn(b"projection", blob)
                    self.assertEqual(reader.reads, 1)
                    self.assertEqual(counts["load"], 1)
                    self.assertNotIn(b"rd72-design-intent-screen-1", blob)
