"""Short proposal, equivalence, crossover, and compare reports must not look successful.

A borrowed stream that accepts the whole payload keeps the parent document
bytes and the existing exit. A short, zero, refused, or failed write returns
non-zero and does not append another document or relabel the failure as
input_io. StringIO stays LF. A text wrapper translates every LF to its
newline. HTML is raw UTF-8 on the binary buffer. Compare uses a synthetic
success object and does not open a study directory.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.qa import rd72_compare, rd72_crossover, rd72_equivalence, rd72_measurement_check, rd72_proposal
from tools.qa.rd72_output import write_complete


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SYNTHETIC = {
    "schema": "rd72-compare-1",
    "command_status": "ok",
    "data_status": "complete_match_candidates",
    "value_status": "equal",
    "scientific_validation": "unvalidated",
    "note": "synthetic success object",
}
INCOMPLETE = {
    "schema": "rd72-compare-1",
    "command_status": "ok",
    "data_status": "no_pairs",
    "value_status": "unavailable",
    "scientific_validation": "unvalidated",
    "note": "synthetic incomplete result",
}
# Parent bc976c8e in-memory LF documents. Windows CRLF is a separate host check.
PARENT = {
    "proposal-json": (13060, "d50762395b79b1c7bf2976dd13836b261b69a60fe56caed7bb4025d910e821e3"),
    "proposal-html": (11272, "fb2cbc182ea816729e9371e8da0155ead43da663f0b875265c1ee2bd631f944e"),
    "equivalence-json": (10407, "b84c4f7ee3058b7c60bccc96937e3a179217d5020dde35cd2413909f0125e71a"),
    "equivalence-html": (36226, "e4524f1ba2a94935391b6b3d0ba580be273edf204494478e983fbc3764c4a7e1"),
    "crossover-json": (4713, "601218299d5d3f4e07b3de5511f22e725434b012d6cdacb6f3d75770f4d185c3"),
    "compare-synthetic": (198, "f43d1c2e33a05009806a7ee4ef22db76d1078cf4071efa5c0d49b3389ac140c9"),
}
SUCCESS = tuple(PARENT)


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _other_newline(newline: str) -> str:
    if newline == "\n":
        return "\r\n"
    if newline == "\r\n":
        return "\n"
    raise AssertionError(repr(newline))


_NO_FAULT = object()


class _Short:
    def __init__(self, limit=13, *, fault=_NO_FAULT, after=0, flush_error=None):
        super().__init__()
        self.limit = limit
        self.fault = fault
        self.after = after
        self.flush_error = flush_error
        self.calls = 0
        self.flushes = 0

    def write(self, value):
        self.calls += 1
        if self.fault is not _NO_FAULT and self.calls > self.after:
            if isinstance(self.fault, BaseException):
                raise self.fault
            return self.fault(value) if callable(self.fault) else self.fault
        if self.limit == 0:
            return 0
        return super().write(value[: self.limit])

    def flush(self):
        self.flushes += 1
        if self.flush_error is not None:
            raise self.flush_error
        return super().flush()


class ShortText(_Short, StringIO):
    pass


class ShortBytes(_Short, BytesIO):
    pass


class ReportOutputTests(unittest.TestCase):
    def _call(self, name, *, compare_result=None, argv=None):
        pilot = str(PILOT)
        if name == "proposal-json":
            return rd72_proposal.main(argv or ["--input", pilot, "--mass-kg", "1540"])
        if name == "proposal-html":
            return rd72_proposal.main(argv or ["--input", pilot, "--mass-kg", "1540", "--format", "html"])
        if name == "equivalence-json":
            return rd72_equivalence.main(argv or ["--input", pilot])
        if name == "equivalence-html":
            return rd72_equivalence.main(argv or ["--input", pilot, "--format", "html"])
        if name == "crossover-json":
            return rd72_crossover.main(argv or ["--input", pilot])
        if name == "compare-synthetic":
            result = SYNTHETIC if compare_result is None else compare_result
            with patch.object(Path, "open", side_effect=AssertionError("compare opened a file")), \
                 patch.object(rd72_compare, "compare", return_value=result) as compare:
                code = rd72_compare.main(["--study", "synthetic", "--reference-dir", "synthetic"])
            self.assertEqual([item.name for item in compare.call_args.args[:2]], ["synthetic", "synthetic"])
            return code
        raise AssertionError(name)

    def _run(self, name, stdout, stderr=None, **kw):
        err = stderr if stderr is not None else StringIO()
        binary = name.endswith("html")
        with patch("sys.stdout", stdout), patch("sys.stderr", err):
            code = self._call(name, **kw)
        raw = self._snapshot(stdout.buffer if binary else stdout)
        error = self._snapshot(err)
        return code, raw, error

    def _snapshot(self, stream):
        if getattr(stream, "closed", False) or not hasattr(stream, "getvalue"):
            return b""
        value = stream.getvalue()
        return value if isinstance(value, bytes) else value.encode("utf-8")

    def _stream(self, name, **kw):
        return ShortBytes(**kw) if name.endswith("html") else ShortText(**kw)

    def _stdout(self, name, stream):
        if name.endswith("html"):
            return SimpleNamespace(buffer=stream, encoding="utf-8")
        return stream

    def _reference(self, name):
        stream = BytesIO() if name.endswith("html") else StringIO()
        code, raw, err = self._run(name, self._stdout(name, stream))
        return code, raw, err

    def test_shared_writer_covers_text_and_bytes(self):
        self.assertIs(rd72_measurement_check.write_complete, write_complete)
        with self.assertRaises(ModuleNotFoundError):
            __import__("tools.qa.rd72_measurement_output")
        text, raw = StringIO(), BytesIO()
        self.assertTrue(write_complete(text, "ab\n"))
        self.assertTrue(write_complete(raw, b"ab\n"))
        self.assertEqual(text.getvalue(), "ab\n")
        self.assertEqual(raw.getvalue(), b"ab\n")
        self.assertFalse(text.closed)
        self.assertFalse(raw.closed)
        short_text, short_raw = ShortText(limit=1), ShortBytes(limit=1)
        self.assertTrue(write_complete(short_text, "xy"))
        self.assertTrue(write_complete(short_raw, b"xy"))
        self.assertEqual((short_text.getvalue(), short_raw.getvalue(), short_text.flushes), ("xy", b"xy", 1))
        for fault in (0, None, True, False, -1, 1.5, lambda value: len(value) + 1):
            for stream in (ShortText(fault=fault), ShortBytes(fault=fault)):
                self.assertFalse(write_complete(stream, "z" if isinstance(stream, StringIO) else b"z"))
                self.assertEqual(stream.getvalue(), "" if isinstance(stream, StringIO) else b"")
                self.assertEqual(stream.flushes, 0)
        with self.assertRaises(RuntimeError):
            write_complete(type("Boom", (), {
                "write": lambda self, data: (_ for _ in ()).throw(RuntimeError("not io")),
                "flush": lambda self: None,
            })(), "z")

    def test_complete_streams_keep_parent_bytes(self):
        for name in SUCCESS:
            with self.subTest(name=name):
                size, digest = PARENT[name]
                code, raw, err = self._reference(name)
                self.assertEqual((code, err, len(raw), _sha(raw)), (0, b"", size, digest))
                self.assertIn(b"\n", raw)
                self.assertNotEqual(raw, raw.replace(b"\n", b"\r\n"))
                self.assertNotEqual(raw, raw.replace(b"\n", b"\r"))
                if name.endswith("html"):
                    self.assertTrue(raw.startswith(b"<!doctype html>"))
                    self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
                else:
                    self.assertNotIn(b"\r", raw)
                    self.assertEqual(json.loads(raw)["command_status"], "ok")

    def test_short_writes_finish_the_same_bytes_and_keep_a_prefix(self):
        for name in SUCCESS:
            code, raw, err = self._reference(name)
            self.assertEqual((code, err, _sha(raw)), (0, b"", PARENT[name][1]))
            for step in (1, 13):
                with self.subTest(name=name, step=step):
                    stream = self._stream(name, limit=step)
                    prefix = b"PREFIX" if name.endswith("html") else "PREFIX"
                    (BytesIO.write if name.endswith("html") else StringIO.write)(stream, prefix)
                    again, got, err2 = self._run(name, self._stdout(name, stream))
                    expect = prefix + (raw if name.endswith("html") else raw.decode("utf-8"))
                    self.assertEqual(again, 0)
                    self.assertEqual(err2, b"")
                    self.assertEqual(stream.getvalue(), expect)
                    self.assertEqual(stream.flushes, 1)
                    self.assertEqual(stream.calls, -(-len(raw) // step))
                    self.assertFalse(stream.closed)

    def test_refused_counts_stop_without_another_document(self):
        faults = (0, None, True, False, -1, 1.5, lambda value: len(value) + 1)
        for name in SUCCESS:
            _code, raw, _err = self._reference(name)
            for fault in faults:
                with self.subTest(name=name, fault=fault if not callable(fault) else "over"):
                    stream = self._stream(name, fault=fault)
                    prefix = b"PREFIX" if name.endswith("html") else "PREFIX"
                    (BytesIO.write if name.endswith("html") else StringIO.write)(stream, prefix)
                    code, got, err = self._run(name, self._stdout(name, stream))
                    self.assertEqual(code, 1)
                    self.assertEqual(err, b"")
                    self.assertNotIn(b"input_io", err)
                    self.assertEqual(stream.getvalue(), prefix)
                    self.assertEqual(stream.calls, 1)
                    self.assertEqual(stream.flushes, 0)
                    self.assertFalse(stream.closed)
                    self.assertNotEqual(got, raw)
                    self.assertFalse(got.endswith(raw))

    def test_write_flush_and_closed_streams_fail_without_a_second_document(self):
        for name in SUCCESS:
            _code, raw, _err = self._reference(name)
            for label, make_error in (("OSError", lambda: OSError("full device")),
                                      ("BrokenPipeError", lambda: BrokenPipeError("closed reader"))):
                for after in (0, 1):
                    with self.subTest(name=name, error=label, after=after):
                        stream = self._stream(name, limit=13, fault=make_error(), after=after)
                        code, got, err = self._run(name, self._stdout(name, stream))
                        self.assertEqual((code, err, stream.flushes), (1, b"", 0))
                        self.assertNotIn(b"input_io", err)
                        self.assertEqual(len(stream.getvalue()), 13 if after else 0)
                        self.assertTrue(raw.startswith(got))
                        self.assertLess(len(got), len(raw))
                        self.assertEqual(got.count(raw), 0)
                with self.subTest(name=name, error="flush-" + label):
                    stream = self._stream(name, flush_error=make_error())
                    code, got, err = self._run(name, self._stdout(name, stream))
                    self.assertEqual((code, err, stream.flushes), (1, b"", 1))
                    self.assertEqual(got, raw)
                    self.assertEqual(stream.getvalue().count(raw if isinstance(stream, BytesIO) else raw.decode()), 1)
            with self.subTest(name=name, error="closed"):
                stream = BytesIO() if name.endswith("html") else StringIO()
                stream.close()
                code, _got, err = self._run(name, self._stdout(name, stream))
                self.assertEqual((code, err), (1, b""))
                self.assertTrue(stream.closed)
            with self.subTest(name=name, error="no-write"):
                bare = type("NoWrite", (), {"flush": lambda self: None, "encoding": "utf-8"})()
                code, _got, err = self._run(name, self._stdout(name, bare))
                self.assertEqual((code, err), (1, b""))

    def test_failed_stream_stays_usable_and_unknown_errors_propagate(self):
        for name in SUCCESS:
            with self.subTest(name=name, phase="recover"):
                _code, raw, _err = self._reference(name)
                failed = self._stream(name, fault=0)
                code, got, err = self._run(name, self._stdout(name, failed))
                self.assertEqual((code, err, got, failed.closed), (1, b"", b"", False))
                marker = b"NEXT" if name.endswith("html") else "NEXT"
                (BytesIO.write if name.endswith("html") else StringIO.write)(failed, marker)
                self.assertTrue(failed.getvalue().endswith(marker))
                again, restored, err2 = self._reference(name)
                self.assertEqual((again, err2, restored), (0, b"", raw))
            with self.subTest(name=name, phase="runtime"):
                boom = type("Boom", (), {
                    "encoding": "utf-8",
                    "write": lambda self, data: (_ for _ in ()).throw(RuntimeError("not io")),
                    "flush": lambda self: None,
                    "closed": False,
                })()
                with self.assertRaises(RuntimeError):
                    self._run(name, self._stdout(name, boom))

    def test_html_write_failure_does_not_fall_through_to_json(self):
        for name in ("proposal-html", "equivalence-html"):
            with self.subTest(name=name):
                stdout = StringIO()
                stdout.buffer = ShortBytes(fault=0)
                code, raw, err = self._run(name, stdout)
                self.assertEqual((code, raw, err, stdout.getvalue(), stdout.buffer.getvalue()),
                                 (1, b"", b"", "", b""))

    def test_rejections_incomplete_results_and_channels_stay_distinct(self):
        out, err = StringIO(), StringIO()
        with patch("sys.stdout", out), patch("sys.stderr", err):
            code = rd72_proposal.main(["--input", str(PILOT)])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("\r", err.getvalue())
        self.assertTrue(err.getvalue().endswith("\n"))
        self.assertNotEqual(err.getvalue(), err.getvalue().replace("\n", "\r\n"))
        rejection = json.loads(err.getvalue())
        self.assertEqual(rejection["error"]["code"], "invalid_input")
        self.assertEqual(rejection["error"]["path"], "$arguments")
        short = ShortText(limit=13)
        with patch("sys.stdout", StringIO()), patch("sys.stderr", short):
            again = rd72_proposal.main(["--input", str(PILOT)])
        self.assertEqual((again, short.getvalue(), short.flushes), (2, err.getvalue(), 1))
        zero = ShortText(fault=0)
        stdout = StringIO()
        with patch("sys.stdout", stdout), patch("sys.stderr", zero):
            failed = rd72_proposal.main(["--input", str(PILOT)])
        self.assertEqual((failed, stdout.getvalue(), zero.getvalue()), (1, "", ""))

        stdout, stderr = StringIO(), StringIO()
        with patch("tools.qa.rd72_proposal.load_pilot", side_effect=OSError("disk")), \
             patch("sys.stdout", stdout), patch("sys.stderr", stderr):
            code = rd72_proposal.main(["--input", str(PILOT), "--mass-kg", "1540"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(json.loads(stderr.getvalue())["error"],
                         {"code": "input_io", "path": "$input", "reason": "input read failed"})
        boom = type("Boom", (StringIO,), {"write": lambda self, data: (_ for _ in ()).throw(OSError("stdout"))})()
        stderr = StringIO()
        with patch("sys.stdout", boom), patch("sys.stderr", stderr):
            code = rd72_proposal.main(["--input", str(PILOT), "--mass-kg", "1540"])
        self.assertEqual((code, stderr.getvalue()), (1, ""))
        self.assertNotIn("input_io", stderr.getvalue())
        bad_err = type("Boom", (StringIO,), {"write": lambda self, data: (_ for _ in ()).throw(OSError("stderr"))})()
        stdout = StringIO()
        with patch("sys.stdout", stdout), patch("sys.stderr", bad_err):
            code = rd72_proposal.main(["--input", str(PILOT)])
        self.assertEqual((code, stdout.getvalue(), bad_err.getvalue()), (1, "", ""))

        for name, argv in (
            ("equivalence-json", ["--input", str(ROOT / "no-such-pilot.json")]),
            ("crossover-json", ["--input", str(ROOT / "no-such-pilot.json")]),
        ):
            with self.subTest(name=name, channel="rejection"):
                full, stderr = StringIO(), StringIO()
                with patch("sys.stdout", full), patch("sys.stderr", stderr):
                    code = self._call(name, argv=argv)
                self.assertEqual(code, 2)
                self.assertEqual(stderr.getvalue(), "")
                self.assertEqual(json.loads(full.getvalue())["command_status"], "failed")
                self.assertTrue(full.getvalue().endswith("\n"))
                short = ShortText(limit=13)
                with patch("sys.stdout", short), patch("sys.stderr", StringIO()):
                    again = self._call(name, argv=argv)
                self.assertEqual((again, short.getvalue()), (2, full.getvalue()))
                refused = ShortText(fault=0)
                with patch("sys.stdout", refused), patch("sys.stderr", StringIO()):
                    failed = self._call(name, argv=argv)
                self.assertEqual((failed, refused.getvalue()), (1, ""))

        missing = ROOT / "no-such-compare-study"
        full, stderr = StringIO(), StringIO()
        with patch("sys.stdout", full), patch("sys.stderr", stderr):
            code = rd72_compare.main(["--study", str(missing), "--reference-dir", str(missing)])
        self.assertEqual(code, 2)
        self.assertEqual(stderr.getvalue(), "")
        body = json.loads(full.getvalue())
        self.assertEqual(body["command_status"], "failed")
        self.assertNotIn("117", json.dumps(body))
        short = ShortText(limit=13)
        with patch("sys.stdout", short), patch("sys.stderr", StringIO()):
            again = rd72_compare.main(["--study", str(missing), "--reference-dir", str(missing)])
        self.assertEqual((again, short.getvalue()), (2, full.getvalue()))

        code, raw, err = self._run("compare-synthetic", StringIO(), compare_result=INCOMPLETE)
        self.assertEqual((code, err), (0, b""))
        self.assertEqual(json.loads(raw)["data_status"], "no_pairs")
        self.assertEqual(json.loads(raw)["command_status"], "ok")
        refused = ShortText(fault=0)
        failed, got, err = self._run("compare-synthetic", refused, compare_result=INCOMPLETE)
        self.assertEqual((failed, got, err, refused.getvalue()), (1, b"", b"", ""))

        usage_out, usage_err = StringIO(), StringIO()
        with patch("sys.stdout", usage_out), patch("sys.stderr", usage_err):
            code = rd72_compare.main([
                "--study", "synthetic", "--reference-dir", "synthetic", "--portable", "--extra",
            ])
        self.assertEqual((code, usage_out.getvalue(), usage_err.getvalue()),
                         (2, "", rd72_compare.PORTABLE_USAGE + "\n"))
        self.assertNotEqual(usage_err.getvalue(), usage_err.getvalue().replace("\n", "\r\n"))
        short = ShortText(limit=13)
        stdout = StringIO()
        with patch("sys.stdout", stdout), patch("sys.stderr", short):
            again = rd72_compare.main([
                "--study", "synthetic", "--reference-dir", "synthetic", "--portable", "--extra",
            ])
        self.assertEqual((again, stdout.getvalue(), short.getvalue()), (2, "", usage_err.getvalue()))
        bad_err = ShortText(fault=0)
        stdout = StringIO()
        with patch("sys.stdout", stdout), patch("sys.stderr", bad_err):
            failed = rd72_compare.main([
                "--study", "synthetic", "--reference-dir", "synthetic", "--portable", "--extra",
            ])
        self.assertEqual((failed, stdout.getvalue(), bad_err.getvalue()), (1, "", ""))

    def test_newlines_are_exact_for_text_translation_and_binary_html(self):
        logical = {}
        for name in ("proposal-json", "equivalence-json", "equivalence-html"):
            _code, raw, _err = self._reference(name)
            logical[name] = raw
            self.assertIn(b"\n", raw)
            self.assertNotIn(b"\r", raw)
        for name in ("proposal-json", "equivalence-json"):
            text = logical[name].decode("ascii")
            for newline in ("\n", "\r\n"):
                with self.subTest(name=name, newline=repr(newline)):
                    raw = BytesIO()
                    wrapper = TextIOWrapper(raw, encoding="utf-8", newline=newline)
                    with patch("sys.stdout", wrapper), patch("sys.stderr", StringIO()):
                        code = self._call(name)
                    self.assertFalse(wrapper.closed)
                    wrapper.flush()
                    data = raw.getvalue()
                    wrapper.close()
                    expected = text.replace("\n", newline).encode("utf-8")
                    other = text.replace("\n", _other_newline(newline)).encode("utf-8")
                    self.assertEqual(code, 0)
                    self.assertEqual(data, expected)
                    self.assertNotEqual(data, other)
                    self.assertNotEqual(data, text.encode("utf-8").replace(b"\n", b""))
        for newline in ("\n", "\r\n"):
            with self.subTest(name="equivalence-html", newline=repr(newline)):
                raw = BytesIO()
                wrapper = TextIOWrapper(raw, encoding="ascii", newline=newline)
                with patch("sys.stdout", wrapper), patch("sys.stderr", StringIO()):
                    code = self._call("equivalence-html")
                self.assertFalse(wrapper.closed)
                wrapper.flush()
                data = raw.getvalue()
                wrapper.close()
                self.assertEqual(code, 0)
                self.assertEqual(data, logical["equivalence-html"])
                self.assertNotEqual(data, logical["equivalence-html"].replace(b"\n", b"\r\n"))

    def test_real_processes_match_memory_and_leave_host_fds(self):
        before = tuple(os.fstat(fd).st_ino for fd in (0, 1, 2))
        commands = {
            "proposal-json": [sys.executable, "-B", "-m", "tools.qa.rd72_proposal",
                              "--input", str(PILOT), "--mass-kg", "1540"],
            "proposal-html": [sys.executable, "-B", "-m", "tools.qa.rd72_proposal",
                              "--input", str(PILOT), "--mass-kg", "1540", "--format", "html"],
            "equivalence-json": [sys.executable, "-B", "-m", "tools.qa.rd72_equivalence", "--input", str(PILOT)],
            "equivalence-html": [sys.executable, "-B", "-m", "tools.qa.rd72_equivalence",
                                 "--input", str(PILOT), "--format", "html"],
            "crossover-json": [sys.executable, "-B", "-m", "tools.qa.rd72_crossover", "--input", str(PILOT)],
        }
        for name, cmd in commands.items():
            _code, memory, _err = self._reference(name)
            for encoding in ("utf-8", "ascii"):
                with self.subTest(name=name, encoding=encoding):
                    env = os.environ.copy()
                    env.pop("PYTHONUTF8", None)
                    env["PYTHONIOENCODING"] = encoding
                    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env, check=False, timeout=60)
                    self.assertEqual(proc.returncode, 0)
                    self.assertEqual(proc.stderr, b"")
                    if name.endswith("html"):
                        self.assertEqual(proc.stdout, memory)
                        self.assertNotEqual(proc.stdout, memory.replace(b"\n", b"\r\n"))
                    else:
                        expected = memory.decode("ascii").replace("\n", os.linesep).encode("ascii")
                        other = memory.decode("ascii").replace("\n", _other_newline(os.linesep)).encode("ascii")
                        self.assertEqual(proc.stdout, expected)
                        self.assertNotEqual(proc.stdout, other)
        child = r"""
import sys
from unittest.mock import patch
class Bad:
    encoding = "utf-8"
    def write(self, data):
        return 0
    def flush(self):
        return None
bad = Bad()
bad.buffer = Bad()
sys.stdout = bad
kind, pilot = sys.argv[1], sys.argv[2]
if kind == "proposal-json":
    from tools.qa.rd72_proposal import main
    raise SystemExit(main(["--input", pilot, "--mass-kg", "1540"]))
if kind == "proposal-html":
    from tools.qa.rd72_proposal import main
    raise SystemExit(main(["--input", pilot, "--mass-kg", "1540", "--format", "html"]))
if kind == "equivalence-json":
    from tools.qa.rd72_equivalence import main
    raise SystemExit(main(["--input", pilot]))
if kind == "equivalence-html":
    from tools.qa.rd72_equivalence import main
    raise SystemExit(main(["--input", pilot, "--format", "html"]))
if kind == "crossover-json":
    from tools.qa.rd72_crossover import main
    raise SystemExit(main(["--input", pilot]))
if kind == "compare-synthetic":
    from tools.qa import rd72_compare
    result = {"schema": "rd72-compare-1", "command_status": "ok",
              "data_status": "complete_match_candidates", "value_status": "equal",
              "scientific_validation": "unvalidated", "note": "synthetic success object"}
    with patch.object(rd72_compare, "compare", return_value=result):
        raise SystemExit(rd72_compare.main(["--study", "synthetic", "--reference-dir", "synthetic"]))
raise SystemExit(99)
"""
        for kind in (*commands, "compare-synthetic"):
            with self.subTest(kind=kind, child="zero-write"):
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", child, kind, str(PILOT)],
                    cwd=ROOT, capture_output=True, check=False, timeout=60,
                )
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, b"")
                self.assertEqual(proc.stderr, b"")
                self.assertNotIn(b"input_io", proc.stderr)
        closed = r"""
import os, sys
os.close(1)
from tools.qa.rd72_equivalence import main
raise SystemExit(main(["--input", sys.argv[1]]))
"""
        proc = subprocess.run(
            [sys.executable, "-B", "-c", closed, str(PILOT)],
            cwd=ROOT, capture_output=True, check=False, timeout=60,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(tuple(os.fstat(fd).st_ino for fd in (0, 1, 2)), before)


if __name__ == "__main__":
    unittest.main()
