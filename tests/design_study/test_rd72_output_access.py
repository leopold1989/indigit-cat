"""A refused write or flush attribute is an incomplete borrowed write.

Memory sees False, or the original exception when the called function fails
for a reason this helper does not own. A process sees an exit status. One
text caller and one HTML caller keep the parent bytes when the stream accepts
them, and they do not relabel a refused attribute as input_io.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import subprocess
import sys
import unittest
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from unittest.mock import patch

from tools.qa import rd72_equivalence, rd72_proposal
from tools.qa.rd72_output import binary_interface, write_complete


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
PARENT = {
    "text": (13060, "d50762395b79b1c7bf2976dd13836b261b69a60fe56caed7bb4025d910e821e3"),
    "html": (36226, "e4524f1ba2a94935391b6b3d0ba580be273edf204494478e983fbc3764c4a7e1"),
}
_CHILD = r"""
import sys
class Stream:
    def __init__(self):
        self.parts = []
        self.closed = False
        self.n = {"write": 0, "flush": 0}
        self.mode, self.target = sys.argv[1], sys.argv[2]
    def _gate(self, name, impl):
        self.n[name] += 1
        if name != self.target:
            return impl
        mode = self.mode
        if mode == "later-attr" and self.n[name] == 1:
            return impl
        if mode == "os":
            raise OSError("refused")
        if mode == "later-attr":
            raise AttributeError("later")
        if mode == "runtime":
            raise RuntimeError("not io")
        raise AssertionError(mode)
    @property
    def write(self):
        return self._gate("write", self._write)
    @property
    def flush(self):
        return self._gate("flush", self._flush)
    def _write(self, data):
        self.parts.append(data)
        return len(data)
    def _flush(self):
        return None
mode, target, entry, pilot = sys.argv[1:]
stream = Stream()
if entry == "html":
    class Host:
        def __init__(self, raw):
            self.buffer = raw
            self.encoding = "utf-8"
            self.closed = False
        def write(self, data):
            return len(data)
        def flush(self):
            return None
    sys.stdout = Host(stream)
    from tools.qa.rd72_equivalence import main
    code = main(["--input", pilot, "--format", "html"])
else:
    sys.stdout = stream
    from tools.qa.rd72_proposal import main
    code = main(["--input", pilot, "--mass-kg", "1540"])
raise SystemExit(code)
"""


class _Stream:
    """One borrowed stream. write_mode and flush_mode select the attribute."""

    def __init__(self, binary=False):
        self.binary = binary
        self.parts = []
        self.closed = False
        self.flushes = 0
        self.lookups = {"write": 0, "flush": 0}
        self.write_mode = ("ok",)
        self.flush_mode = ("ok",)
        self.encoding = "utf-8"

    def value(self):
        if self.binary:
            return b"".join(self.parts)
        return "".join(self.parts)

    def _gate(self, name, impl):
        self.lookups[name] += 1
        mode = self.write_mode if name == "write" else self.flush_mode
        kind = mode[0]
        if kind == "missing":
            raise AttributeError(name)
        if kind == "uncallable":
            return 0
        if kind == "refuse" and self.lookups[name] > mode[2]:
            raise mode[1]
        if kind == "body":
            exc = mode[1]

            def boom(*_args):
                raise exc

            return boom
        if kind == "count":
            rule = mode[1]

            def counted(data, rule=rule):
                count = rule(data) if callable(rule) else rule
                if isinstance(count, int) and not isinstance(count, bool) and 0 < count <= len(data):
                    self.parts.append(data[:count])
                return count

            return counted
        return impl

    @property
    def write(self):
        return self._gate("write", self._write)

    @property
    def flush(self):
        return self._gate("flush", self._flush)

    def _write(self, data):
        self.parts.append(data)
        return len(data)

    def _flush(self):
        self.flushes += 1


class _Host:
    def __init__(self, raw):
        self.buffer = raw
        self.encoding = "utf-8"
        self.closed = False
        self.writes = []

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def flush(self):
        return None


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


class OutputAccessTests(unittest.TestCase):
    def _payload(self, binary):
        return b"abcd" if binary else "abcd"

    def _blank(self, binary):
        return b"" if binary else ""

    def _call(self, entry, stream):
        err = StringIO()
        if entry == "html":
            host = _Host(stream)
            with patch("sys.stdout", host), patch("sys.stderr", err):
                code = rd72_equivalence.main(["--input", str(PILOT), "--format", "html"])
            self.assertEqual(host.writes, [])
            self.assertFalse(host.closed)
        else:
            host = None
            with patch("sys.stdout", stream), patch("sys.stderr", err):
                code = rd72_proposal.main(["--input", str(PILOT), "--mass-kg", "1540"])
        raw = stream.value()
        return code, err.getvalue(), raw if isinstance(raw, bytes) else raw.encode("ascii"), host

    def _child(self, mode, target, entry):
        return subprocess.run(
            [sys.executable, "-B", "-c", _CHILD, mode, target, entry, str(PILOT)],
            cwd=ROOT, capture_output=True, check=False, timeout=60,
        )

    def test_signature_and_direct_refusal_return_false(self):
        signature = inspect.signature(write_complete)
        self.assertEqual(tuple(signature.parameters), ("stream", "payload"))
        self.assertEqual(signature.parameters["payload"].annotation, "str | bytes")
        self.assertEqual(signature.return_annotation, "bool")
        self.assertIs(rd72_equivalence.binary_interface, binary_interface)
        self.assertIs(rd72_proposal.binary_interface, binary_interface)
        refusals = (
            ("os", ("refuse", OSError("refused"), 0)),
            ("value", ("refuse", ValueError("refused"), 0)),
            ("broken", ("refuse", BrokenPipeError("refused"), 0)),
            ("attr", ("refuse", AttributeError("refused"), 0)),
            ("missing", ("missing",)),
            ("uncallable", ("uncallable",)),
        )
        for binary in (False, True):
            payload = self._payload(binary)
            for target, (label, mode) in ((name, item) for name in ("write", "flush") for item in refusals):
                with self.subTest(binary=binary, target=target, label=label):
                    stream = _Stream(binary=binary)
                    setattr(stream, target + "_mode", mode)
                    self.assertFalse(write_complete(stream, payload))
                    self.assertEqual(stream.value(), self._blank(binary))
                    self.assertEqual(stream.flushes, 0)
                    self.assertFalse(stream.closed)
                    if target == "write":
                        self.assertEqual(stream.lookups["flush"], 0)

    def test_later_lookup_keeps_a_prefix_and_the_same_stream_can_continue(self):
        for binary in (False, True):
            payload = self._payload(binary)
            with self.subTest(binary=binary, target="write"):
                stream = _Stream(binary=binary)
                stream.write_mode = ("refuse", AttributeError("later"), 1)
                self.assertFalse(write_complete(stream, payload))
                self.assertEqual(stream.value(), self._blank(binary))
                self.assertEqual(stream.flushes, 0)
                self.assertGreaterEqual(stream.lookups["write"], 2)
                stream.write_mode = ("ok",)
                self.assertTrue(write_complete(stream, payload))
                self.assertEqual(stream.value(), payload)
                self.assertEqual(stream.flushes, 1)
                self.assertFalse(stream.closed)
            with self.subTest(binary=binary, target="flush"):
                stream = _Stream(binary=binary)
                stream.flush_mode = ("refuse", OSError("later"), 1)
                self.assertFalse(write_complete(stream, payload))
                self.assertEqual(stream.value(), payload)
                self.assertEqual(stream.flushes, 0)
                self.assertFalse(stream.closed)
                stream.flush_mode = ("ok",)
                self.assertTrue(write_complete(stream, payload))
                self.assertEqual(stream.value(), payload + payload)
                self.assertEqual(stream.flushes, 1)

    def test_called_function_errors_stay_distinct_from_lookup(self):
        for binary in (False, True):
            payload = self._payload(binary)
            with self.subTest(binary=binary, where="write-body"):
                stream = _Stream(binary=binary)
                stream.write_mode = ("body", AttributeError("inside"))
                with self.assertRaises(AttributeError) as caught:
                    write_complete(stream, payload)
                self.assertEqual(str(caught.exception), "inside")
                self.assertEqual(stream.value(), self._blank(binary))
                self.assertFalse(stream.closed)
            with self.subTest(binary=binary, where="flush-body"):
                stream = _Stream(binary=binary)
                stream.flush_mode = ("body", AttributeError("inside"))
                with self.assertRaises(AttributeError) as caught:
                    write_complete(stream, payload)
                self.assertEqual(str(caught.exception), "inside")
                self.assertEqual(stream.value(), payload)
                self.assertEqual(stream.flushes, 0)
            with self.subTest(binary=binary, where="flush-body-os"):
                stream = _Stream(binary=binary)
                stream.flush_mode = ("body", OSError("inside"))
                self.assertFalse(write_complete(stream, payload))
                self.assertEqual(stream.value(), payload)
                self.assertEqual(stream.flushes, 0)
                self.assertFalse(stream.closed)
            with self.subTest(binary=binary, where="runtime"):
                stream = _Stream(binary=binary)
                stream.write_mode = ("refuse", RuntimeError("not io"), 0)
                with self.assertRaises(RuntimeError) as caught:
                    write_complete(stream, payload)
                self.assertEqual(str(caught.exception), "not io")
                self.assertEqual(stream.value(), self._blank(binary))

    def test_positive_segments_finish_and_bad_progress_does_not(self):
        for binary in (False, True):
            payload = self._payload(binary)
            with self.subTest(binary=binary, progress="step"):
                stream = _Stream(binary=binary)
                stream.write_mode = ("count", 1)
                self.assertTrue(write_complete(stream, payload))
                self.assertEqual(stream.value(), payload)
                self.assertEqual(stream.flushes, 1)
                self.assertEqual(stream.lookups["write"], 1 + len(payload))
            for label, rule in (("zero", 0), ("none", None), ("bool", True), ("over", lambda data: len(data) + 1)):
                with self.subTest(binary=binary, progress=label):
                    stream = _Stream(binary=binary)
                    stream.write_mode = ("count", rule)
                    self.assertFalse(write_complete(stream, payload[:1]))
                    self.assertEqual(stream.value(), self._blank(binary))
                    self.assertEqual(stream.flushes, 0)

    def test_text_and_html_callers_keep_the_parent_or_stop(self):
        for entry in PARENT:
            size, digest = PARENT[entry]
            stream = _Stream(binary=entry == "html")
            code, err, raw, _host = self._call(entry, stream)
            self.assertEqual((code, err, len(raw), _sha(raw)), (0, "", size, digest))
            self.assertNotIn(b"\r", raw)
            self.assertNotEqual(raw, raw.replace(b"\n", b"\r\n"))
            self.assertNotEqual(raw, raw.replace(b"\n", b"\r\r\n"))
            self.assertEqual(stream.flushes, 1)
            self.assertFalse(stream.closed)
            if entry == "text":
                self.assertEqual(json.loads(raw)["command_status"], "ok")
                self.assertEqual(json.loads(raw)["scientific_validation"], "unvalidated")
            else:
                self.assertTrue(raw.startswith(b"<!doctype html>\n"))
            for label, target, mode in (
                ("write-os", "write", ("refuse", OSError("refused"), 0)),
                ("flush-value", "flush", ("refuse", ValueError("refused"), 0)),
                ("write-later", "write", ("refuse", AttributeError("later"), 1)),
            ):
                with self.subTest(entry=entry, label=label):
                    refused = _Stream(binary=entry == "html")
                    setattr(refused, target + "_mode", mode)
                    code, err, raw, _host = self._call(entry, refused)
                    self.assertEqual(code, 1)
                    self.assertEqual(err, "")
                    self.assertNotIn("input_io", err)
                    self.assertEqual(raw, b"")
                    self.assertFalse(refused.closed)
            reused = _Stream(binary=entry == "html")
            reused.write_mode = ("refuse", OSError("refused"), 0)
            code, err, raw, _host = self._call(entry, reused)
            self.assertEqual((code, err, raw), (1, "", b""))
            reused.write_mode = ("ok",)
            code, err, raw, _host = self._call(entry, reused)
            self.assertEqual((code, err, len(raw), _sha(raw)), (0, "", size, digest))
            self.assertFalse(reused.closed)
        text = PARENT["text"]
        wrapper_raw = BytesIO()
        wrapper = TextIOWrapper(wrapper_raw, encoding="ascii", newline="\r\n")
        with patch("sys.stdout", wrapper), patch("sys.stderr", StringIO()):
            code = rd72_proposal.main(["--input", str(PILOT), "--mass-kg", "1540"])
        self.assertFalse(wrapper.closed)
        wrapper.flush()
        crlf = wrapper_raw.getvalue()
        wrapper.detach()
        self.assertEqual(code, 0)
        self.assertIn(b"\r\n", crlf)
        self.assertNotIn(b"\r\r\n", crlf)
        self.assertNotEqual(crlf, crlf.replace(b"\r\n", b"\n"))
        self.assertEqual(len(crlf), text[0] + crlf.count(b"\n"))

    def test_memory_return_and_process_exit_stay_distinct(self):
        before = tuple(os.fstat(fd).st_ino for fd in (0, 1, 2))
        stream = _Stream()
        stream.write_mode = ("refuse", RuntimeError("not io"), 0)
        with self.assertRaises(RuntimeError) as caught:
            self._call("text", stream)
        self.assertEqual(str(caught.exception), "not io")
        self.assertEqual(stream.value(), "")
        for entry in ("text", "html"):
            with self.subTest(entry=entry, mode="os"):
                proc = self._child("os", "write", entry)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, b"")
                self.assertEqual(proc.stderr, b"")
                self.assertNotIn(b"Traceback", proc.stderr)
                self.assertNotIn(b"input_io", proc.stderr)
        proc = self._child("later-attr", "flush", "html")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")
        self.assertEqual(proc.stderr, b"")
        self.assertNotIn(b"input_io", proc.stderr)
        proc = self._child("runtime", "write", "text")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")
        self.assertIn(b"Traceback (most recent call last):", proc.stderr)
        self.assertIn(b"RuntimeError: not io", proc.stderr)
        self.assertNotIn(b"input_io", proc.stderr)
        self.assertEqual(tuple(os.fstat(fd).st_ino for fd in (0, 1, 2)), before)


if __name__ == "__main__":
    unittest.main()
