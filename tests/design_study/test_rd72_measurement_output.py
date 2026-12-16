"""Truncated measurement receipts must not be reported as success.

The single-record check, the default pair screen, and --explain-conditions
keep their existing JSON bytes and exit codes when the borrowed text stream
accepts the whole document. A short, zero, or refused write returns non-zero
and does not append a second object.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.design_study.test_rd72_measurement_check import _control
from tools.qa import rd72_measurement_check as check
from tools.qa import rd72_measurement_split as split

ROOT = Path(__file__).resolve().parents[2]
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SINGLE_SHA = "4e805af5453acac16b46ab8c2340917f44fa27b194697175985afcd1d34b15ac"
BATCH_SHA = "c58e0eb360a8cb9e1b61cda4d6205ccc19fcce9af7889460d3a8d055c5b8790f"
MISSING_SINGLE_SHA = "7f86fc2b56c5148e0891ba1cc74b9b3003e60607574c0eb807176a7d47daa158"
MISSING_BATCH_SHA = "6422013bf6c67e7a77a60dc4416da608dde358acbc8f8e9fd557f9dd23c2155d"
ILLEGAL_SINGLE_SHA = "f7a4e6d2faef94c4d7e47457f1592414786b162bcd75f582ec8154ed86c02bca"
ILLEGAL_BATCH_SHA = "4cd34dc08565c74e8aaeab5ae9b9ea5690021b1c229d184b9a95f4fccba50c9c"
SUBSEQUENT_SHA = "fec91031594c193c16469550e0f422feaae169dacf413496e439644f6c68fc32"
_NO_BAD = object()

RECORD_A = _control(record_id="synth-ctl-001", source_locator="locator-ctl-a")
RECORD_B = _control(record_id="synth-ctl-002", source_locator="locator-ctl-b")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


class _Raw:
    def __init__(self) -> None:
        self.writes = 0
        self.data = b""

    def write(self, payload):
        self.writes += 1
        self.data += bytes(payload)
        return len(payload)


class _Sink:
    """Borrowed text stream. Honest short writes advance; bad returns store nothing."""

    encoding = None

    def __init__(self, step: int | None = None, bad=_NO_BAD, bad_at: int = 1,
                 flush_error: bool = False, explode: bool = False) -> None:
        self.step = step
        self.bad = bad
        self.bad_at = bad_at
        self.flush_error = flush_error
        self.explode = explode
        self.text = ""
        self.chunks: list[str] = []
        self.writes = 0
        self.closed = False
        self.close_calls = 0
        self.detach_calls = 0
        self.flushed = False
        self.raw = _Raw()
        self.buffer = SimpleNamespace(raw=self.raw)
        self.accept = False

    def write(self, data):
        if not isinstance(data, str):
            raise AssertionError("receipt path wrote non-text")
        self.writes += 1
        self.chunks.append(data)
        if self.writes > 100000:
            raise RuntimeError("write did not advance")
        if self.closed:
            raise ValueError("I/O operation on closed file")
        if self.accept:
            self.text += data
            return len(data)
        if self.explode and (self.bad_at <= 1 or self.writes >= self.bad_at):
            raise OSError("write failed")
        if self.bad is not _NO_BAD and self.writes >= self.bad_at:
            return self.bad
        if self.step is None:
            self.text += data
            return len(data)
        count = min(self.step, len(data))
        self.text += data[:count]
        return count

    def flush(self) -> None:
        self.flushed = True
        if self.flush_error:
            raise OSError("flush failed")

    def close(self) -> None:
        self.close_calls += 1
        self.closed = True

    def detach(self):
        self.detach_calls += 1
        raise AssertionError("borrowed stream was detached")


class _NoWrite:
    encoding = None

    def flush(self) -> None:
        return None


class MeasurementOutputTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.a = root / "a.json"
        self.b = root / "b.json"
        self.bad = root / "bad.json"
        self.missing = root / "nope.json"
        self.a.write_text(json.dumps(RECORD_A), encoding="utf-8")
        self.b.write_text(json.dumps(RECORD_B), encoding="utf-8")
        self.bad.write_text("{", encoding="utf-8")
        self.single = ("single", ["--input", str(self.a)])
        self.batch = ("batch", ["--record", str(self.a), "--record", str(self.b)])
        self.explain = ("batch", ["--explain-conditions", "--record", str(self.a), "--record", str(self.b)])

    def _call(self, kind: str, args: list[str], stdout):
        err = io.StringIO()
        opened: list[tuple[str, str]] = []
        reads: list[str] = []
        real_open = Path.open

        def open_guard(path, mode="r", *pos, **kw):
            opened.append((Path(path).name, mode))
            return real_open(path, mode, *pos, **kw)

        def count(original):
            def inner(path, *pos, **kw):
                reads.append(Path(path).name)
                return original(path, *pos, **kw)
            return inner

        with (
            patch.object(Path, "open", open_guard),
            patch.object(check, "read_bounded_file", count(check.read_bounded_file)),
            patch.object(split, "read_bounded_file", count(split.read_bounded_file)),
            patch("sys.stdout", stdout),
            patch("sys.stderr", err),
        ):
            code = check.main(args) if kind == "single" else split.main(args)
            identity = sys.stdout is stdout
        return code, err.getvalue(), identity, opened, reads

    def _reference(self, kind: str, args: list[str]):
        stream = io.StringIO()
        code, err, identity, opened, reads = self._call(kind, args, stream)
        return code, err, stream.getvalue(), opened, reads, identity

    def _modes(self):
        return (
            ("single", *self.single, 0, SINGLE_SHA, 935),
            ("batch", *self.batch, 0, BATCH_SHA, 1457),
            ("explain", *self.explain, 0, BATCH_SHA, 1457),
        )

    def _assert_untouched(self, stream: _Sink, identity: bool) -> None:
        self.assertTrue(identity)
        self.assertEqual(stream.close_calls, 0)
        self.assertFalse(stream.closed)
        self.assertEqual(stream.detach_calls, 0)
        self.assertEqual(stream.raw.writes, 0)
        self.assertEqual(stream.raw.data, b"")

    def _assert_one_document(self, stream: _Sink, reference: str) -> None:
        self.assertEqual(stream.chunks[0], reference)
        for chunk in stream.chunks[1:]:
            self.assertTrue(reference.endswith(chunk))
            self.assertLess(len(chunk), len(reference))
        self.assertTrue(reference.startswith(stream.text))
        self.assertNotIn("delivered", stream.text)
        self.assertLessEqual(stream.text.count(reference), 1)

    def _assert_receipt_bytes(self, data: bytes, reference: bytes, newline: bytes, digest: str) -> None:
        # StringIO supplies the fixed LF document; only its final terminator
        # is translated by the text stream. Never infer the newline from data.
        self.assertIn(newline, (b"\n", b"\r\n"))
        self.assertTrue(reference.endswith(b"\n"))
        self.assertEqual(reference.count(b"\n"), 1)
        self.assertNotIn(b"\r", reference)
        self.assertEqual(_sha(reference), digest)
        self.assertEqual(data, reference[:-1] + newline)
        self.assertTrue(data.isascii())

    def test_short_writes_keep_the_original_success_bytes(self) -> None:
        for name, kind, args, status, digest, size in self._modes():
            with self.subTest(name=name):
                code, err, text, opened, reads, identity = self._reference(kind, args)
                raw = text.encode("utf-8")
                self.assertEqual((code, err, identity, len(raw), _sha(raw)), (status, "", True, size, digest))
                self.assertNotIn(self._tmp.name, text)
                self.assertNotIn("delivered", text)
                body = json.loads(text)
                self.assertIs(body["ok"], True)
                self.assertNotIn("output_complete", body)
                if kind == "single":
                    self.assertIs(body["report"]["pilot_write_approved"], False)
                    self.assertEqual(reads, ["a.json"])
                else:
                    self.assertIs(body["pilot_write_approved"], False)
                    self.assertEqual(body["scientific_validation"], "unvalidated")
                    self.assertEqual(reads, ["a.json", "b.json"])
                    self.assertNotIn("physical_reasons", body["records"][0])
                self.assertTrue(all(mode == "rb" for _name, mode in opened))
                self.assertEqual([item[0] for item in opened], reads)
                for step in (1, 13):
                    stream = _Sink(step=step)
                    again, err2, identity2, opened2, reads2 = self._call(kind, args, stream)
                    self.assertEqual((again, err2, stream.text, stream.flushed), (status, "", text, True))
                    self._assert_untouched(stream, identity2)
                    self.assertEqual(stream.writes, -(-len(text) // step))
                    self.assertEqual(reads2, reads)
                    self.assertEqual([item[0] for item in opened2], reads)

    def test_refused_counts_do_not_return_success(self) -> None:
        refused = (0, None, True, False, -1, 1.5, 10**9)
        for name, kind, args, status, digest, size in self._modes():
            _code, _err, text, _opened, reads, _identity = self._reference(kind, args)
            self.assertEqual(len(text.encode()), size)
            self.assertEqual(_sha(text.encode()), digest)
            for bad in refused:
                with self.subTest(name=name, bad=bad):
                    stream = _Sink(bad=bad)
                    code, err, identity, opened, got = self._call(kind, args, stream)
                    self.assertEqual(code, 1)
                    self.assertEqual(err, "")
                    self.assertEqual(stream.writes, 1)
                    self.assertEqual(stream.text, "")
                    self.assertFalse(stream.flushed)
                    self._assert_one_document(stream, text)
                    self._assert_untouched(stream, identity)
                    self.assertEqual(got, reads)
                    self.assertEqual(len(opened), len(reads))

    def test_partial_write_then_failure_keeps_a_single_prefix(self) -> None:
        for name, kind, args, *_rest in self._modes():
            _code, _err, text, _opened, reads, _identity = self._reference(kind, args)
            for label, kwargs in (
                ("zero", {"step": 13, "bad": 0, "bad_at": 2}),
                ("oserror", {"step": 13, "explode": True, "bad_at": 2}),
                ("over", {"step": 13, "bad": 10**9, "bad_at": 2}),
            ):
                with self.subTest(name=name, label=label):
                    stream = _Sink(**kwargs)
                    code, err, identity, _opened, got = self._call(kind, args, stream)
                    self.assertEqual((code, err, stream.writes, stream.text), (1, "", 2, text[:13]))
                    self.assertEqual(stream.chunks, [text, text[13:]])
                    self.assertFalse(stream.flushed)
                    with self.assertRaises(json.JSONDecodeError):
                        json.loads(stream.text)
                    self._assert_untouched(stream, identity)
                    self.assertEqual(got, reads)

    def test_flush_close_and_unsupported_streams_fail_without_a_second_object(self) -> None:
        for name, kind, args, status, *_rest in self._modes():
            _code, _err, text, _opened, reads, _identity = self._reference(kind, args)
            with self.subTest(name=name, label="flush"):
                stream = _Sink(flush_error=True)
                code, err, identity, _opened, got = self._call(kind, args, stream)
                self.assertEqual((code, err, stream.text, stream.writes, stream.flushed), (1, "", text, 1, True))
                self.assertEqual(stream.text.count(text), 1)
                self._assert_untouched(stream, identity)
                self.assertEqual(got, reads)
                self.assertNotEqual(code, status)
            with self.subTest(name=name, label="closed"):
                stream = _Sink()
                stream.close()
                code, err, identity, _opened, _got = self._call(kind, args, stream)
                self.assertEqual((code, err, stream.text, stream.close_calls), (1, "", "", 1))
                self.assertTrue(identity)
                self.assertEqual(stream.detach_calls, 0)
                self.assertEqual(stream.raw.writes, 0)
            with self.subTest(name=name, label="unsupported"):
                stream = _Sink(explode=True)
                code, err, identity, _opened, _got = self._call(kind, args, stream)
                self.assertEqual((code, err, stream.writes, stream.text), (1, "", 1, ""))
                self._assert_untouched(stream, identity)
            with self.subTest(name=name, label="no-write"):
                stream = _NoWrite()
                code, err, identity, _opened, _got = self._call(kind, args, stream)
                self.assertEqual((code, err, identity), (1, "", True))

    def test_missing_illegal_and_later_record_errors_keep_complete_bytes(self) -> None:
        cases = (
            ("single-missing", "single", ["--input", str(self.missing)], 2, MISSING_SINGLE_SHA, ["nope.json"]),
            ("single-illegal", "single", ["--input", str(self.bad)], 1, ILLEGAL_SINGLE_SHA, ["bad.json"]),
            ("batch-missing", "batch", ["--record", str(self.a), "--record", str(self.missing)], 2, MISSING_BATCH_SHA, ["a.json", "nope.json"]),
            ("batch-illegal", "batch", ["--record", str(self.bad), "--record", str(self.b)], 1, ILLEGAL_BATCH_SHA, ["bad.json"]),
            ("batch-subsequent", "batch", ["--record", str(self.a), "--record", str(self.bad)], 1, SUBSEQUENT_SHA, ["a.json", "bad.json"]),
            ("explain-missing", "batch", ["--explain-conditions", "--record", str(self.a), "--record", str(self.missing)], 2, MISSING_BATCH_SHA, ["a.json", "nope.json"]),
            ("explain-illegal", "batch", ["--explain-conditions", "--record", str(self.bad), "--record", str(self.b)], 1, ILLEGAL_BATCH_SHA, ["bad.json"]),
            ("explain-subsequent", "batch", ["--explain-conditions", "--record", str(self.a), "--record", str(self.bad)], 1, SUBSEQUENT_SHA, ["a.json", "bad.json"]),
        )
        for name, kind, args, status, digest, expected_reads in cases:
            with self.subTest(name=name, stream="complete"):
                code, err, text, opened, reads, identity = self._reference(kind, args)
                raw = text.encode("utf-8")
                self.assertEqual((code, err, identity, _sha(raw)), (status, "", True, digest))
                self.assertEqual(reads, expected_reads)
                self.assertEqual([item[0] for item in opened], expected_reads)
                self.assertNotIn(self._tmp.name, text)
                self.assertNotIn("delivered", text)
                body = json.loads(text)
                self.assertIs(body["ok"], False)
            with self.subTest(name=name, stream="short"):
                _code, _err, text, _opened, reads, _identity = self._reference(kind, args)
                stream = _Sink(step=13)
                code, err, identity, _opened, got = self._call(kind, args, stream)
                self.assertEqual((code, err, stream.text), (status, "", text))
                self._assert_untouched(stream, identity)
                self.assertEqual(got, reads)
            with self.subTest(name=name, stream="zero"):
                stream = _Sink(bad=0)
                code, err, identity, _opened, got = self._call(kind, args, stream)
                self.assertEqual((code, err, stream.text, stream.writes), (1, "", "", 1))
                self._assert_untouched(stream, identity)
                self.assertEqual(got, expected_reads)

    def test_single_record_reject_after_a_successful_read_stays_complete(self) -> None:
        neg = Path(self._tmp.name) / "neg.json"
        record = _control(record_id="synth-ctl-001", source_locator="locator-ctl-a")
        record["test_speed"] = -60
        neg.write_text(json.dumps(record), encoding="utf-8")
        args = ["--input", str(neg)]
        code, err, text, _opened, reads, identity = self._reference("single", args)
        self.assertEqual((code, err, identity, reads), (1, "", True, ["neg.json"]))
        body = json.loads(text)
        self.assertEqual(body["report"]["verdict"], "reject_structure")
        self.assertIs(body["report"]["pilot_write_approved"], False)
        stream = _Sink(step=13)
        again, err2, identity2, _opened, got = self._call("single", args, stream)
        self.assertEqual((again, err2, stream.text, got), (code, "", text, reads))
        self._assert_untouched(stream, identity2)
        refused = _Sink(bad=0)
        failed, err3, identity3, _opened, got3 = self._call("single", args, refused)
        self.assertEqual((failed, err3, refused.text, refused.writes, got3), (1, "", "", 1, reads))
        self._assert_untouched(refused, identity3)

    def test_explain_mode_adds_reason_codes_and_still_finishes_short_writes(self) -> None:
        left = Path(self._tmp.name) / "z-a.json"
        right = Path(self._tmp.name) / "z-b.json"
        left.write_text(json.dumps(_control(
            record_id="synth-ctl-001", source_locator="locator-ctl-a", vertical_force_per_tire=0,
        )), encoding="utf-8")
        right.write_text(json.dumps(_control(
            record_id="synth-ctl-002", source_locator="locator-ctl-b", vertical_force_per_tire=0,
        )), encoding="utf-8")
        default_args = ["--record", str(left), "--record", str(right)]
        explain_args = ["--explain-conditions", *default_args]
        plain_code, plain_err, plain, _o, plain_reads, _i = self._reference("batch", default_args)
        explain_code, explain_err, explained, _o, explain_reads, _i = self._reference("batch", explain_args)
        self.assertEqual((plain_err, explain_err, plain_code, explain_code), ("", "", plain_code, explain_code))
        self.assertNotEqual(plain, explained)
        self.assertNotIn("physical_reasons", plain)
        self.assertIn("physical_reasons", explained)
        self.assertEqual(json.loads(explained)["records"][0]["physical_reasons"], ["zero_load"])
        self.assertEqual(plain_reads, ["z-a.json", "z-b.json"])
        self.assertEqual(explain_reads, plain_reads)
        for args, text, status in ((default_args, plain, plain_code), (explain_args, explained, explain_code)):
            stream = _Sink(step=13)
            code, err, identity, _opened, got = self._call("batch", args, stream)
            self.assertEqual((code, err, stream.text, got), (status, "", text, plain_reads))
            self._assert_untouched(stream, identity)
            self.assertGreater(stream.writes, 1)

    def test_a_failed_delivery_leaves_the_stream_open_for_a_later_call(self) -> None:
        for name, kind, args, status, digest, size in self._modes():
            with self.subTest(name=name):
                stream = _Sink(step=13, bad=0, bad_at=2)
                code, err, identity, _opened, _reads = self._call(kind, args, stream)
                self.assertEqual(code, 1)
                self.assertEqual(err, "")
                self.assertTrue(identity)
                self.assertEqual(stream.close_calls, 0)
                stream.accept = True
                self.assertEqual(stream.write("NEXT"), 4)
                self.assertTrue(stream.text.endswith("NEXT"))
                follow = io.StringIO()
                again, err2, identity2, _opened, _reads = self._call(kind, args, follow)
                raw = follow.getvalue().encode()
                self.assertEqual((again, err2, identity2, len(raw), _sha(raw)), (status, "", True, size, digest))

    def test_non_io_errors_are_not_swallowed(self) -> None:
        class Boom:
            encoding = None

            def write(self, _data):
                raise RuntimeError("not an io failure")

            def flush(self) -> None:
                return None

        with self.assertRaises(RuntimeError):
            self._call("single", self.single[1], Boom())

    def test_ascii_and_narrow_encodings_keep_each_entry_convention(self) -> None:
        payload = {"label": "合成", "ok": True}
        utf8_text = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
        ascii_text = json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n"
        self.assertNotEqual(utf8_text, ascii_text)
        for encoding, expected in (("utf-8", utf8_text), ("ascii", ascii_text), ("gbk", utf8_text)):
            with self.subTest(entry="split", encoding=encoding):
                raw = io.BytesIO()
                wrapper = io.TextIOWrapper(raw, encoding=encoding, newline="\n")
                with patch("sys.stdout", wrapper):
                    delivered = split._emit(payload)
                    self.assertFalse(wrapper.closed)
                wrapper.flush()
                data = raw.getvalue()
                wrapper.close()
                self.assertTrue(delivered)
                self.assertEqual(data, expected.encode(encoding))
        check_payload = {"record_id": "合成", "ok": True}
        escaped = json.dumps(check_payload, ensure_ascii=True, sort_keys=True) + "\n"
        for encoding in ("utf-8", "ascii", "gbk"):
            with self.subTest(entry="check", encoding=encoding):
                raw = io.BytesIO()
                wrapper = io.TextIOWrapper(raw, encoding=encoding, newline="\n")
                with patch("sys.stdout", wrapper):
                    delivered = check._emit(check_payload)
                    self.assertFalse(wrapper.closed)
                wrapper.flush()
                data = raw.getvalue()
                wrapper.close()
                self.assertTrue(delivered)
                self.assertEqual(data, escaped.encode("ascii"))
                self.assertNotIn("合成".encode("utf-8"), data)

    def test_platform_newlines_stay_on_the_text_stream(self) -> None:
        for name, kind, args, status, digest, _size in self._modes():
            _code, _err, text, _opened, expected_reads, _identity = self._reference(kind, args)
            for newline in ("\n", "\r\n"):
                for encoding in ("utf-8", "ascii", "gbk"):
                    with self.subTest(name=name, newline=repr(newline), encoding=encoding):
                        raw = io.BytesIO()
                        wrapper = io.TextIOWrapper(raw, encoding=encoding, newline=newline)
                        code, err, identity, _opened, reads = self._call(kind, args, wrapper)
                        self.assertFalse(wrapper.closed)
                        wrapper.flush()
                        data = raw.getvalue()
                        wrapper.close()
                        self.assertEqual((code, err, identity, reads), (status, "", True, expected_reads))
                        self._assert_receipt_bytes(data, text.encode("ascii"), newline.encode("ascii"), digest)

    def test_receipt_bytes_reject_wrong_terminators_and_changed_content(self) -> None:
        for name, kind, args, _status, digest, _size in self._modes():
            _code, _err, text, *_rest = self._reference(kind, args)
            reference = text.encode("ascii")
            body = reference[:-1]
            for newline in (b"\n", b"\r\n"):
                other = b"\r\n" if newline == b"\n" else b"\n"
                for label, data in (
                    ("missing", body),
                    ("double", body + newline + newline),
                    ("wrong-platform", body + other),
                    ("crcrlf", body + b"\r\r\n"),
                    ("changed-body", body.replace(b'"ok": true', b'"ok": null', 1) + newline),
                    ("interior-lf", body[:1] + b"\n" + body[1:] + newline),
                    ("interior-cr", body[:1] + b"\r" + body[1:] + newline),
                ):
                    with self.subTest(name=name, newline=repr(newline), fault=label):
                        with self.assertRaises(AssertionError):
                            self._assert_receipt_bytes(data, reference, newline, digest)

    def test_subprocess_bytes_match_and_exit_fault_stays_off_the_host_fds(self) -> None:
        before = tuple(os.fstat(fd).st_ino for fd in (0, 1, 2))
        commands = (
            ("single", [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_check", "--input", str(self.a)], 0, SINGLE_SHA),
            ("batch", [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split", "--record", str(self.a), "--record", str(self.b)], 0, BATCH_SHA),
            ("explain", [sys.executable, "-B", "-m", "tools.qa.rd72_measurement_split", "--explain-conditions", "--record", str(self.a), "--record", str(self.b)], 0, BATCH_SHA),
        )
        for name, cmd, status, digest in commands:
            kind, args = {"single": self.single, "batch": self.batch, "explain": self.explain}[name]
            code, err, text, *_rest = self._reference(kind, args)
            self.assertEqual((code, err), (status, ""))
            for encoding in ("utf-8", "ascii", "gbk"):
                with self.subTest(name=name, encoding=encoding):
                    env = os.environ.copy()
                    env.pop("PYTHONUTF8", None)
                    env["PYTHONIOENCODING"] = encoding
                    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env, check=False, timeout=60)
                    self.assertEqual(proc.returncode, status)
                    self.assertEqual(proc.stderr, b"")
                    self._assert_receipt_bytes(proc.stdout, text.encode("ascii"), os.linesep.encode("ascii"), digest)
                    self.assertTrue(proc.stdout.isascii())
        child = """
import sys
from tools.qa.rd72_measurement_check import main
class Bad:
    encoding = None
    def write(self, data):
        return 0
    def flush(self):
        return None
sys.stdout = Bad()
raise SystemExit(main(["--input", sys.argv[1]]))
"""
        proc = subprocess.run(
            [sys.executable, "-B", "-c", child, str(self.a)],
            cwd=ROOT, capture_output=True, check=False, timeout=60,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(proc.stdout, b"")
        self.assertEqual(tuple(os.fstat(fd).st_ino for fd in (0, 1, 2)), before)


if __name__ == "__main__":
    unittest.main()
