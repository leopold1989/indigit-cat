"""HTML commands fail closed when the binary stdout interface cannot be taken.

Memory observes main's return or the original exception. An isolated process
observes an exit status and the streams it actually emitted. A missing, closed,
or refusing interface returns 1 and writes no second document. RuntimeError
still propagates. Input failures keep their original channel and exit.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.qa import rd72_equivalence, rd72_proposal
from tools.qa.rd72_output import binary_interface
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
PARENT = {
    "proposal": (11272, "fb2cbc182ea816729e9371e8da0155ead43da663f0b875265c1ee2bd631f944e"),
    "equivalence": (36226, "e4524f1ba2a94935391b6b3d0ba580be273edf204494478e983fbc3764c4a7e1"),
}
_CHILD = r"""
import os, sys
class Host:
    def __init__(self, kind):
        self.kind = kind
        self.text = bytearray()
    @property
    def buffer(self):
        if self.kind == "missing":
            raise AttributeError("buffer")
        if self.kind == "os":
            raise OSError("buffer refused")
        if self.kind == "value":
            raise ValueError("buffer refused")
        if self.kind == "runtime":
            raise RuntimeError("not io")
        raise AssertionError(self.kind)
    def write(self, data):
        self.text.extend(data.encode("utf-8"))
        return len(data)
    def flush(self):
        return None
kind, tool, pilot = sys.argv[1:]
host = Host(kind)
sys.stdout = host
if tool == "proposal":
    from tools.qa.rd72_proposal import main
    code = main(["--input", pilot, "--mass-kg", "1540", "--format", "html"])
else:
    from tools.qa.rd72_equivalence import main
    code = main(["--input", pilot, "--format", "html"])
if host.text:
    os.write(1, bytes(host.text))
raise SystemExit(code)
"""


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _other_newline(newline: str) -> str:
    if newline == "\n":
        return "\r\n"
    if newline == "\r\n":
        return "\n"
    raise AssertionError(repr(newline))


class _Bytes(BytesIO):
    def __init__(self, initial=b""):
        super().__init__(initial)
        self.flushes = 0

    def flush(self):
        self.flushes += 1
        return super().flush()


class _Refuse(_Bytes):
    def __init__(self):
        super().__init__()
        self.block = True

    def write(self, value):
        if self.block:
            return 0
        return super().write(value)


class _Boom(_Bytes):
    def write(self, value):
        raise RuntimeError("not io")


class _Gate:
    def __init__(self, mode, raw=None):
        self.mode = mode
        self.raw = _Bytes() if raw is None else raw
        self.writes = []
        self.closed = False
        self.encoding = "utf-8"

    @property
    def buffer(self):
        if self.mode == "missing":
            raise AttributeError("buffer")
        if self.mode == "os":
            raise OSError("buffer refused")
        if self.mode == "value":
            raise ValueError("buffer refused")
        if self.mode == "broken":
            raise BrokenPipeError("closed reader")
        if self.mode == "runtime":
            raise RuntimeError("not io")
        if self.mode == "none":
            return None
        return self.raw

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def flush(self):
        return None


def _argv(tool, html):
    if tool == "proposal":
        argv = ["--input", str(PILOT), "--mass-kg", "1540"]
        return argv + ["--format", "html"] if html else argv
    if tool == "equivalence":
        argv = ["--input", str(PILOT)]
        return argv + ["--format", "html"] if html else argv
    raise AssertionError(tool)


def _call(tool, stdout, *, html=True, argv=None):
    err = StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", err):
        if tool == "proposal":
            code = rd72_proposal.main(argv if argv is not None else _argv(tool, html))
        else:
            code = rd72_equivalence.main(argv if argv is not None else _argv(tool, html))
    return code, err.getvalue()


def _child(tool, kind):
    return subprocess.run(
        [sys.executable, "-B", "-c", _CHILD, kind, tool, str(PILOT)],
        cwd=ROOT, capture_output=True, check=False, timeout=60,
    )


class HtmlOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = {}
        for tool, (size, digest) in PARENT.items():
            raw = _Bytes()
            host = _Gate("ok", raw)
            code, err = _call(tool, host)
            data = raw.getvalue()
            if code != 0 or err or host.writes or raw.flushes != 1 or host.closed or raw.closed:
                raise AssertionError((tool, code, err, host.writes, raw.flushes, host.closed, raw.closed))
            if (len(data), _sha(data)) != (size, digest) or b"\r" in data or not data.startswith(b"<!doctype html>\n"):
                raise AssertionError((tool, len(data), _sha(data)))
            if b"unvalidated" not in data or data.startswith(b"\xef\xbb\xbf"):
                raise AssertionError(tool)
            cls.reference[tool] = data

    def test_binary_interface_refuses_only_getter_io_errors(self):
        self.assertIs(rd72_equivalence.binary_interface, binary_interface)
        self.assertIs(rd72_proposal.binary_interface, binary_interface)
        raw = BytesIO()
        self.assertIs(binary_interface(SimpleNamespace(buffer=raw)), raw)
        self.assertIsNone(binary_interface(SimpleNamespace()))
        self.assertIsNone(binary_interface(SimpleNamespace(buffer=None)))
        for exc in (OSError("buffer refused"), ValueError("buffer refused"), BrokenPipeError("closed reader")):
            with self.subTest(exc=type(exc).__name__):
                self.assertIsNone(binary_interface(_Gate({OSError: "os", ValueError: "value", BrokenPipeError: "broken"}[type(exc)])))
        with self.assertRaises(RuntimeError):
            binary_interface(_Gate("runtime"))

    def test_success_binary_stays_lf_for_both_host_newlines(self):
        for tool, data in self.reference.items():
            crlf = data.replace(b"\n", b"\r\n")
            crcrlf = data.replace(b"\n", b"\r\r\n")
            self.assertNotEqual(data, crlf)
            self.assertNotEqual(data, crcrlf)
            self.assertNotIn(b"\r\r\n", data)
            for newline in ("\n", "\r\n"):
                with self.subTest(tool=tool, newline=repr(newline)):
                    raw = BytesIO()
                    wrapper = TextIOWrapper(raw, encoding="utf-8", newline=newline)
                    code, err = _call(tool, wrapper)
                    self.assertFalse(wrapper.closed)
                    wrapper.flush()
                    found = raw.getvalue()
                    wrapper.detach()
                    self.assertEqual((code, err, found), (0, "", data))
                    self.assertNotEqual(found, crlf)
                    self.assertNotEqual(found, crcrlf)
            for encoding in ("utf-8", "ascii"):
                with self.subTest(tool=tool, encoding=encoding, stream="native"):
                    env = os.environ.copy()
                    env.pop("PYTHONUTF8", None)
                    env["PYTHONIOENCODING"] = encoding
                    proc = subprocess.run(
                        [sys.executable, "-B", "-m", "tools.qa.rd72_" + tool, *_argv(tool, True)],
                        cwd=ROOT, capture_output=True, check=False, timeout=60, env=env,
                    )
                    self.assertEqual(proc.returncode, 0)
                    self.assertEqual(proc.stderr, b"")
                    self.assertEqual(proc.stdout, data)
                    self.assertNotEqual(proc.stdout, crlf)
                    self.assertNotEqual(proc.stdout, crcrlf)

    def test_json_text_keeps_lf_crlf_and_rejects_crcrlf(self):
        for tool in PARENT:
            memory = StringIO()
            code, err = _call(tool, memory, html=False)
            text = memory.getvalue()
            self.assertEqual((code, err), (0, ""))
            self.assertNotIn("\r", text)
            self.assertTrue(text.endswith("\n"))
            lf = text.encode("ascii")
            crlf = text.replace("\n", "\r\n").encode("ascii")
            crcrlf = text.replace("\n", "\r\r\n").encode("ascii")
            self.assertNotEqual(lf, crlf)
            self.assertNotEqual(lf, crcrlf)
            self.assertNotEqual(crlf, crcrlf)
            for newline in ("\n", "\r\n"):
                with self.subTest(tool=tool, newline=repr(newline)):
                    raw = BytesIO()
                    wrapper = TextIOWrapper(raw, encoding="utf-8", newline=newline)
                    code, err = _call(tool, wrapper, html=False)
                    self.assertFalse(wrapper.closed)
                    wrapper.flush()
                    found = raw.getvalue()
                    wrapper.detach()
                    expected = text.replace("\n", newline).encode("ascii")
                    self.assertEqual((code, err, found), (0, "", expected))
                    self.assertNotEqual(found, text.replace("\n", _other_newline(newline)).encode("ascii"))
                    self.assertNotEqual(found, crcrlf)
            env = os.environ.copy()
            env.pop("PYTHONUTF8", None)
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_" + tool, *_argv(tool, False)],
                cwd=ROOT, capture_output=True, check=False, timeout=60, env=env,
            )
            native = text.replace("\n", os.linesep).encode("ascii")
            other = text.replace("\n", _other_newline(os.linesep)).encode("ascii")
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, b"")
            self.assertEqual(proc.stdout, native)
            self.assertNotEqual(proc.stdout, other)
            self.assertNotEqual(proc.stdout, crcrlf)
            self.assertEqual(memory.getvalue().encode("ascii"), lf)
            self.assertNotEqual(memory.getvalue().encode("ascii"), crlf)

    def test_acquisition_refusal_writes_nothing_and_returns_1(self):
        for tool in PARENT:
            for mode in ("missing", "os", "value", "broken", "none"):
                with self.subTest(tool=tool, mode=mode):
                    host = _Gate(mode)
                    code, err = _call(tool, host)
                    self.assertEqual(code, 1)
                    self.assertEqual(err, "")
                    self.assertNotIn("input_io", err)
                    self.assertNotIn(str(PILOT), err)
                    self.assertEqual(host.writes, [])
                    self.assertEqual(host.raw.getvalue(), b"")
                    self.assertEqual(host.raw.flushes, 0)
                    self.assertFalse(host.closed)
                    self.assertFalse(host.raw.closed)

    def test_closed_stream_and_refused_write_leave_no_second_document(self):
        for tool in PARENT:
            with self.subTest(tool=tool, mode="closed-wrapper"):
                raw = BytesIO()
                wrapper = TextIOWrapper(raw, encoding="utf-8", newline="\n")
                wrapper.close()
                code, err = _call(tool, wrapper)
                self.assertEqual((code, err), (1, ""))
                self.assertTrue(wrapper.closed)
                self.assertNotIn("input_io", err)
            with self.subTest(tool=tool, mode="closed-buffer"):
                raw = _Bytes(b"PREFIX")
                raw.close()
                host = _Gate("ok", raw)
                code, err = _call(tool, host)
                self.assertEqual((code, err, host.writes, raw.flushes), (1, "", [], 0))
                self.assertTrue(raw.closed)
                self.assertFalse(host.closed)
            with self.subTest(tool=tool, mode="refuse-then-reuse"):
                raw = _Refuse()
                BytesIO.write(raw, b"PREFIX")
                host = _Gate("ok", raw)
                code, err = _call(tool, host)
                self.assertEqual((code, err, raw.getvalue(), raw.flushes, host.writes), (1, "", b"PREFIX", 0, []))
                self.assertFalse(raw.closed)
                raw.block = False
                again, err2 = _call(tool, host)
                self.assertEqual(again, 0)
                self.assertEqual(err2, "")
                self.assertEqual(raw.getvalue(), b"PREFIX" + self.reference[tool])
                self.assertEqual(raw.flushes, 1)
                self.assertEqual(host.writes, [])
                self.assertFalse(host.closed)

    def test_getter_refusal_can_be_cleared_and_reused(self):
        for tool in PARENT:
            with self.subTest(tool=tool):
                host = _Gate("os")
                code, err = _call(tool, host)
                self.assertEqual((code, err, host.raw.getvalue(), host.writes), (1, "", b"", []))
                self.assertFalse(host.closed)
                host.mode = "ok"
                again, err2 = _call(tool, host)
                self.assertEqual((again, err2, host.raw.getvalue(), host.raw.flushes),
                                 (0, "", self.reference[tool], 1))
                self.assertEqual(host.writes, [])
                self.assertFalse(host.closed)
                self.assertFalse(host.raw.closed)

    def test_unknown_runtime_differs_in_memory_and_in_a_process(self):
        for tool in PARENT:
            with self.subTest(tool=tool, where="memory-getter"):
                host = _Gate("runtime")
                with self.assertRaises(RuntimeError) as caught:
                    _call(tool, host)
                self.assertEqual(str(caught.exception), "not io")
                self.assertEqual(host.writes, [])
                self.assertEqual(host.raw.getvalue(), b"")
                self.assertFalse(host.closed)
            with self.subTest(tool=tool, where="memory-write"):
                host = _Gate("ok", _Boom())
                with self.assertRaises(RuntimeError):
                    _call(tool, host)
                self.assertEqual(host.writes, [])
                self.assertFalse(host.closed)
            with self.subTest(tool=tool, where="process"):
                proc = _child(tool, "runtime")
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, b"")
                self.assertIn(b"Traceback (most recent call last):", proc.stderr)
                self.assertIn(b"RuntimeError: not io", proc.stderr)
                self.assertNotIn(b"input_io", proc.stderr)
                self.assertNotIn(str(PILOT).encode(), proc.stderr)

    def test_process_refusal_exits_1_without_traceback(self):
        for tool in PARENT:
            for kind in ("missing", "os", "value"):
                with self.subTest(tool=tool, kind=kind):
                    proc = _child(tool, kind)
                    self.assertEqual(proc.returncode, 1)
                    self.assertEqual(proc.stdout, b"")
                    self.assertEqual(proc.stderr, b"")
                    self.assertNotIn(b"Traceback", proc.stderr)
                    self.assertNotIn(b"input_io", proc.stderr)
                    self.assertNotIn(str(PILOT).encode(), proc.stdout + proc.stderr)

    def test_illegal_input_keeps_its_channel_even_if_the_buffer_refuses(self):
        marker = "PRIVATE_G138_HTML_PATH"
        with tempfile.TemporaryDirectory(prefix="rd72-g138-") as tmp:
            private = Path(tmp) / marker / "pilot.json"
            out = _Gate("os")
            code, err = _call("equivalence", out, argv=["--input", str(private), "--format", "html"])
            self.assertEqual(code, 2)
            self.assertEqual(err, "")
            self.assertEqual(out.raw.getvalue(), b"")
            body = "".join(out.writes)
            self.assertNotIn(marker, body)
            self.assertNotIn(tmp, body)
            self.assertEqual(json.loads(body)["command_status"], "failed")
            self.assertNotIn("input_io", body)
            proposal_out = _Gate("os")
            proposal_err = StringIO()
            with patch("sys.stdout", proposal_out), patch("sys.stderr", proposal_err):
                proposal_code = rd72_proposal.main(["--input", str(private), "--format", "html"])
            self.assertEqual(proposal_code, 2)
            self.assertEqual(proposal_out.writes, [])
            self.assertEqual(proposal_out.raw.getvalue(), b"")
            diagnostic = proposal_err.getvalue()
            self.assertNotIn(marker, diagnostic)
            self.assertNotIn(tmp, diagnostic)
            self.assertEqual(json.loads(diagnostic)["error"]["code"], "invalid_input")
            self.assertNotIn("input_io", diagnostic)
        stdout, stderr = StringIO(), StringIO()
        with patch("tools.qa.rd72_proposal.load_pilot", side_effect=OSError("disk")), \
             patch("sys.stdout", stdout), patch("sys.stderr", stderr):
            code = rd72_proposal.main(["--input", str(PILOT), "--mass-kg", "1540", "--format", "html"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(json.loads(stderr.getvalue())["error"],
                         {"code": "input_io", "path": "$input", "reason": "input read failed"})
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_equivalence", "--input", str(ROOT / "no-such-pilot.json"),
             "--format", "html"],
            cwd=ROOT, capture_output=True, check=False, timeout=60,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr, b"")
        self.assertNotIn(b"Traceback", proc.stderr)
        self.assertNotIn(b"no-such-pilot.json", proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["command_status"], "failed")

    def test_render_errors_do_not_become_an_output_refusal(self):
        out = StringIO()
        with patch("tools.qa.rd72_equivalence_report.render_html", side_effect=ValueError("PRIVATE_MARKER")), \
             patch("sys.stdout", out), patch("sys.stderr", StringIO()):
            code = rd72_equivalence.main(["--input", str(PILOT), "--format", "html"])
        self.assertEqual(code, 2)
        self.assertNotIn("PRIVATE_MARKER", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["command_status"], "failed")
        with patch("tools.qa.rd72_proposal_report.render_html", side_effect=ValueError("not a buffer")), \
             patch("sys.stdout", StringIO()), patch("sys.stderr", StringIO()):
            with self.assertRaises(ValueError):
                rd72_proposal.main(["--input", str(PILOT), "--mass-kg", "1540", "--format", "html"])
        for name in ("rd72_equivalence_report", "rd72_proposal_report"):
            with self.subTest(module=name):
                tool = "equivalence" if "equivalence" in name else "proposal"
                with patch("tools.qa." + name + ".render_html", side_effect=RuntimeError("not io")), \
                     patch("sys.stdout", StringIO()), patch("sys.stderr", StringIO()):
                    with self.assertRaises(RuntimeError):
                        _call(tool, StringIO())

    def test_locked_pilot_blob_checkout_and_attributes_stay_distinct(self):
        blob = subprocess.check_output(
            ["git", "rev-parse", "HEAD:tools/qa/rd72/pilot.json"], cwd=ROOT, text=True,
        ).strip()
        work = subprocess.check_output(
            ["git", "hash-object", "--", "tools/qa/rd72/pilot.json"], cwd=ROOT, text=True,
        ).strip()
        self.assertEqual(blob, work)
        checkout = PILOT.read_bytes()
        self.assertEqual(hashlib.sha256(checkout).hexdigest(), EXPECTED_SHA256)
        self.assertEqual(EXPECTED_IDENTITY,
                         "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933")
        attributes = (ROOT / "tools/qa/rd72/.gitattributes").read_bytes()
        self.assertIn(b"pilot.json -text", attributes)
        self.assertNotEqual(checkout, checkout.replace(b"\n", b"\r\n"))


if __name__ == "__main__":
    unittest.main()
