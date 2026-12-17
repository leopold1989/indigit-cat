"""Request, review, and check must not report success on a short write.

Real entry points deliver the parent JSON only after write_complete finishes
and flushes. A refused count, a write or flush error, or a checker stdout
OSError is non-zero and does not add a second document. StringIO stays LF.
A text wrapper uses its own newline. Native text uses os.linesep. CRCRLF is
not a legal image. RuntimeError still leaves main without a return code.
"""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.design_study.test_rd72_answer_request import fill_request, snapshot
from tests.design_study.test_road_load import create_study
from tools.qa import rd72_answer_check as checker
from tools.qa import rd72_answer_request as request
from tools.qa import rd72_answer_review as review
from tools.qa.rd72_output import write_complete


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
_NO_FAULT = object()


def _other_newline(newline: str) -> str:
    if newline == "\n":
        return "\r\n"
    if newline == "\r\n":
        return "\n"
    raise AssertionError(repr(newline))


def _rejection(schema: str, classification: str) -> str:
    payload = {"schema": schema, "status": "rejected", "error": {"classification": classification}}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


class _Short:
    def __init__(self, limit=10**9, *, fault=_NO_FAULT, after=0, flush_error=None, store_none=False):
        super().__init__()
        self.limit = limit
        self.fault = fault
        self.after = after
        self.flush_error = flush_error
        self.store_none = store_none
        self.calls = 0
        self.flushes = 0

    def write(self, value):
        self.calls += 1
        if self.store_none and self.calls > self.after:
            super().write(value)
            return None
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


class AnswerOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.study = create_study(Path(cls.temp.name))
        cls.answer = fill_request(request.make_request(cls.study, "s10-10"))
        cls.answer_path = Path(cls.temp.name) / "answer.json"
        cls.answer_path.write_text(json.dumps(cls.answer), encoding="utf-8")
        wrong = deepcopy(cls.answer)
        choice = wrong["assertions"][2]
        choice["value"] = "lighter" if choice["value"] != "lighter" else "lower_drag"
        cls.wrong_path = Path(cls.temp.name) / "wrong.json"
        cls.wrong_path.write_text(json.dumps(wrong), encoding="utf-8")
        cls.wrong = wrong
        cls.study_snapshot = snapshot(cls.study)
        cls.ref = {}
        for kind, mode in (
            ("request", "ok"), ("request", "reject"),
            ("review", "ok"), ("review", "mismatch"), ("review", "reject"),
            ("check", "ok"), ("check", "mismatch"), ("check", "reject"),
        ):
            out, err = StringIO(), StringIO()
            code = cls._call(kind, mode, out, err)
            cls.ref[(kind, mode)] = (code, out.getvalue(), err.getvalue())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def _args(cls, kind, mode):
        study = str(cls.study)
        if kind == "request":
            scenario = "s10-10" if mode == "ok" else "missing"
            return ["--study", study, "--scenario-id", scenario]
        if kind == "review":
            scenario = "missing" if mode == "reject" else "s10-10"
            path = cls.wrong_path if mode == "mismatch" else cls.answer_path
            return ["--study", study, "--scenario-id", scenario, "--answer", str(path)]
        if mode == "reject":
            return ["--study", study, "--answer", "{}"]
        payload = cls.wrong if mode == "mismatch" else cls.answer
        return ["--study", study, "--answer", json.dumps(payload)]

    @classmethod
    def _call(cls, kind, mode, stdout, stderr):
        fn = {"request": request.main, "review": review.main, "check": checker.main}[kind]
        with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
            return fn(cls._args(kind, mode))

    def _run(self, kind, mode, stdout, stderr=None):
        err = stderr if stderr is not None else StringIO()
        code = self._call(kind, mode, stdout, err)

        def text(stream):
            if getattr(stream, "closed", False):
                return ""
            return stream.getvalue() if hasattr(stream, "getvalue") else ""

        return code, text(stdout), text(err)

    def test_complete_strings_keep_business_codes_and_emit_contract(self):
        expect = {
            ("request", "ok"): 0,
            ("request", "reject"): 3,
            ("review", "ok"): 0,
            ("review", "mismatch"): 1,
            ("review", "reject"): 4,
            ("check", "ok"): 0,
            ("check", "mismatch"): 1,
            ("check", "reject"): 2,
        }
        self.assertEqual(list(inspect.signature(request._emit).parameters), ["payload", "stream"])
        self.assertEqual(list(inspect.signature(review._emit).parameters), ["payload", "stream"])
        self.assertIs(request.write_complete, write_complete)
        self.assertIs(checker.write_complete, write_complete)
        for key, code in expect.items():
            got, out, err = self.ref[key]
            kind, mode = key
            self.assertEqual(got, code, key)
            self.assertNotIn("\r", out + err)
            self.assertNotIn(str(self.study), out + err)
            if mode == "reject":
                self.assertEqual(out, "")
                self.assertTrue(err.endswith("\n"))
                self.assertNotEqual(err, err.replace("\n", "\r\n"))
                self.assertNotEqual(err, err.replace("\n", "\r\r\n"))
                self.assertNotEqual(err, err.strip("\n"))
            else:
                self.assertEqual(err, "")
                self.assertTrue(out.endswith("\n"))
                self.assertNotEqual(out, out.replace("\n", "\r\n"))
                self.assertNotEqual(out, out.replace("\n", "\r\r\n"))
                self.assertNotEqual(out, out.strip("\n"))
                body = json.loads(out)
                self.assertEqual(body["scientific_validation"], "unvalidated")
        self.assertEqual(json.loads(self.ref[("review", "mismatch")][1])["status"], "content_mismatch")
        self.assertEqual(json.loads(self.ref[("check", "mismatch")][1])["results"][2]["verdict"], "contradicted")
        self.assertEqual(json.loads(self.ref[("check", "reject")][2])["error"]["code"], "input")
        self.assertEqual(json.loads(self.ref[("request", "reject")][2])["error"]["classification"], "unknown_scenario")
        payload = request.make_request(self.study, "s10-10")
        emitted = StringIO()
        with patch("builtins.open", side_effect=AssertionError("emit read a file")):
            request._emit(payload, emitted)
        self.assertEqual(emitted.getvalue(), self.ref[("request", "ok")][1])
        self.assertFalse(emitted.closed)
        reviewed, review_code = review.review(self.study, "s10-10", self.answer_path)
        emitted = StringIO()
        review._emit(reviewed, emitted)
        self.assertEqual((review_code, emitted.getvalue(), emitted.closed), (0, self.ref[("review", "ok")][1], False))

    def test_positive_segments_finish_the_same_bytes(self):
        for key, (code, out, err) in self.ref.items():
            kind, mode = key
            document = err if mode == "reject" else out
            for step in (1, 13):
                with self.subTest(kind=kind, mode=mode, step=step):
                    stream = ShortText(limit=step)
                    StringIO.write(stream, "PREFIX")
                    if mode == "reject":
                        again, stdout, stderr = self._run(kind, mode, StringIO(), stream)
                        self.assertEqual((again, stdout, stderr), (code, "", "PREFIX" + document))
                    else:
                        again, stdout, stderr = self._run(kind, mode, stream, StringIO())
                        self.assertEqual((again, stdout, stderr), (code, "PREFIX" + document, ""))
                    self.assertEqual(stream.flushes, 1)
                    self.assertEqual(stream.calls, -(-len(document) // step))
                    self.assertFalse(stream.closed)
                    self.assertEqual(stream.getvalue().count(document), 1)

    def test_refused_counts_do_not_return_success_or_a_second_document(self):
        faults = (
            ("zero", 0), ("none", None), ("true", True), ("false", False),
            ("neg", -1), ("float", 1.5), ("over", lambda value: len(value) + 1), ("limit0", "limit0"),
        )
        for key, (code, out, err) in self.ref.items():
            kind, mode = key
            document = err if mode == "reject" else out
            for name, fault in faults:
                with self.subTest(kind=kind, mode=mode, fault=name):
                    stream = ShortText(limit=0) if fault == "limit0" else ShortText(fault=fault)
                    StringIO.write(stream, "PREFIX")
                    if mode == "reject":
                        again, stdout, stderr = self._run(kind, mode, StringIO(), stream)
                        self.assertEqual(stdout, "")
                        self.assertEqual(stderr, "PREFIX")
                    else:
                        again, stdout, stderr = self._run(kind, mode, stream, StringIO())
                        self.assertEqual(stdout, "PREFIX")
                        if kind == "check":
                            self.assertEqual(stderr, "")
                            self.assertNotIn("input", stderr)
                        else:
                            self.assertEqual(stderr, _rejection(
                                request.SCHEMA if kind == "request" else review.SCHEMA, "output_io"))
                            self.assertNotIn("invalid_evidence", stderr)
                            self.assertNotIn("PREFIX", stderr)
                    self.assertEqual(again, 1)
                    self.assertNotEqual(stream.getvalue(), "PREFIX" + document)
                    self.assertEqual(stream.getvalue().count(document), 0)
                    self.assertEqual(stream.calls, 1)
                    self.assertEqual(stream.flushes, 0)
                    self.assertFalse(stream.closed)
                    self.assertNotIn("PRIVATE", stdout + stderr)

    def test_stored_none_keeps_one_copy_and_is_not_success(self):
        for kind, mode in (("request", "ok"), ("review", "ok"), ("check", "ok"), ("check", "mismatch")):
            code, out, _err = self.ref[(kind, mode)]
            stream = ShortText(store_none=True)
            StringIO.write(stream, "PREFIX")
            again, stdout, stderr = self._run(kind, mode, stream, StringIO())
            self.assertNotEqual(again, 0)
            self.assertEqual(stdout.count(out), 1)
            self.assertEqual(stream.calls, 1)
            self.assertEqual(stream.flushes, 0)
            self.assertFalse(stream.closed)
            if kind == "check":
                self.assertEqual(stderr, "")
                self.assertNotEqual(again, code) if code == 0 else self.assertEqual(again, 1)
            else:
                self.assertEqual((again, stderr), (1, _rejection(
                    request.SCHEMA if kind == "request" else review.SCHEMA, "output_io")))

    def test_progress_then_stall_keeps_the_prefix(self):
        class Stall(StringIO):
            def __init__(self):
                super().__init__()
                self.calls = 0
                self.flushes = 0

            def write(self, value):
                self.calls += 1
                if self.calls == 1:
                    super().write(value[:13])
                    return 13
                return 0

            def flush(self):
                self.flushes += 1
                return super().flush()

        for kind in ("request", "review", "check"):
            with self.subTest(kind=kind):
                stream = Stall()
                StringIO.write(stream, "PREFIX")
                again, stdout, stderr = self._run(kind, "ok", stream, StringIO())
                document = self.ref[(kind, "ok")][1]
                self.assertNotEqual(again, 0)
                self.assertEqual(stdout, "PREFIX" + document[:13])
                self.assertEqual(stream.calls, 2)
                self.assertEqual(stream.flushes, 0)
                self.assertFalse(stream.closed)
                self.assertEqual(stdout.count(document), 0)
                if kind == "check":
                    self.assertEqual(stderr, "")
                else:
                    self.assertEqual(again, 1)
                    self.assertIn("output_io", stderr)

    def test_write_and_flush_errors_keep_prefix_and_checker_has_no_new_format(self):
        for kind, mode in self.ref:
            document = self.ref[(kind, mode)][2 if mode == "reject" else 1]
            for label, fault in (("OSError", OSError("PRIVATE_PATH")), ("UnicodeError", UnicodeError("PRIVATE_PATH"))):
                with self.subTest(kind=kind, mode=mode, error=label):
                    stream = ShortText(fault=fault)
                    StringIO.write(stream, "PREFIX")
                    if mode == "reject":
                        again, stdout, stderr = self._run(kind, mode, StringIO(), stream)
                        self.assertEqual((again, stdout, stderr), (1, "", "PREFIX"))
                    else:
                        again, stdout, stderr = self._run(kind, mode, stream, StringIO())
                        self.assertEqual(stdout, "PREFIX")
                        self.assertNotEqual(again, 0)
                        if kind == "check":
                            self.assertEqual((again, stderr), (1, ""))
                        else:
                            self.assertEqual((again, stderr), (1, _rejection(
                                request.SCHEMA if kind == "request" else review.SCHEMA, "output_io")))
                    self.assertNotIn("PRIVATE", stdout + stderr)
                    self.assertNotIn("input_io", stderr)
                    self.assertEqual(stream.flushes, 0)
                    self.assertFalse(stream.closed)
                    self.assertEqual(stream.getvalue().count(document), 0)
            with self.subTest(kind=kind, mode=mode, error="flush"):
                stream = ShortText(flush_error=OSError("PRIVATE_FLUSH"))
                StringIO.write(stream, "PREFIX")
                if mode == "reject":
                    again, stdout, stderr = self._run(kind, mode, StringIO(), stream)
                    self.assertEqual((again, stdout, stderr), (1, "", "PREFIX" + document))
                else:
                    again, stdout, stderr = self._run(kind, mode, stream, StringIO())
                    self.assertEqual(stdout, "PREFIX" + document)
                    self.assertEqual(stdout.count(document), 1)
                    if kind == "check":
                        self.assertEqual((again, stderr), (1, ""))
                    else:
                        self.assertEqual((again, stderr), (1, _rejection(
                            request.SCHEMA if kind == "request" else review.SCHEMA, "output_io")))
                self.assertEqual(stream.flushes, 1)
                self.assertNotIn("PRIVATE", stdout + stderr)
                self.assertFalse(stream.closed)
            with self.subTest(kind=kind, mode=mode, error="closed"):
                stream = StringIO()
                stream.close()
                if mode == "reject":
                    again = self._call(kind, mode, StringIO(), stream)
                    self.assertEqual(again, 1)
                else:
                    err = StringIO()
                    again = self._call(kind, mode, stream, err)
                    self.assertEqual(again, 1)
                    if kind == "check":
                        self.assertEqual(err.getvalue(), "")
                    else:
                        self.assertEqual(err.getvalue(), _rejection(
                            request.SCHEMA if kind == "request" else review.SCHEMA, "output_io"))
                self.assertTrue(stream.closed)

    def test_stderr_failure_does_not_repeat_or_drop_a_prefix(self):
        for kind, schema in (("request", request.SCHEMA), ("review", review.SCHEMA)):
            with self.subTest(kind=kind, phase="reject-zero"):
                stream = ShortText(fault=0)
                StringIO.write(stream, "KEEP")
                again, stdout, stderr = self._run(kind, "reject", StringIO(), stream)
                self.assertEqual((again, stdout, stderr, stream.calls, stream.closed), (1, "", "KEEP", 1, False))
            with self.subTest(kind=kind, phase="both-fail"):
                stdout_stream = ShortText(fault=0)
                stderr_stream = ShortText(fault=0)
                StringIO.write(stdout_stream, "OUT")
                StringIO.write(stderr_stream, "ERR")
                again, stdout, stderr = self._run(kind, "ok", stdout_stream, stderr_stream)
                self.assertEqual((again, stdout, stderr), (1, "OUT", "ERR"))
                self.assertEqual((stdout_stream.calls, stderr_stream.calls), (1, 1))
                self.assertFalse(stdout_stream.closed or stderr_stream.closed)
                self.assertNotIn(schema, stderr)
        stream = ShortText(fault=0)
        StringIO.write(stream, "KEEP")
        again, stdout, stderr = self._run("check", "reject", StringIO(), stream)
        self.assertEqual((again, stdout, stderr), (1, "", "KEEP"))
        self.assertNotIn("input", stderr)
        self.assertNotEqual(again, 2)

    def test_cleared_fault_can_reuse_the_borrowed_stream(self):
        for kind, mode in (("request", "ok"), ("review", "mismatch"), ("check", "reject")):
            with self.subTest(kind=kind, mode=mode):
                _code, out, err = self.ref[(kind, mode)]
                document = err if mode == "reject" else out
                stream = ShortText(fault=0)
                StringIO.write(stream, "PREFIX")
                if mode == "reject":
                    failed, stdout, stderr = self._run(kind, mode, StringIO(), stream)
                    self.assertEqual((failed, stdout, stderr), (1, "", "PREFIX"))
                else:
                    failed, stdout, _stderr = self._run(kind, mode, stream, StringIO())
                    self.assertNotEqual(failed, 0)
                    self.assertEqual(stdout, "PREFIX")
                self.assertFalse(stream.closed)
                stream.fault = _NO_FAULT
                stream.limit = 10**9
                if mode == "reject":
                    again, stdout, stderr = self._run(kind, mode, StringIO(), stream)
                    self.assertEqual((again, stdout, stderr), (self.ref[(kind, mode)][0], "", "PREFIX" + document))
                else:
                    again, stdout, stderr = self._run(kind, mode, stream, StringIO())
                    self.assertEqual((again, stderr, stdout), (self.ref[(kind, mode)][0], "", "PREFIX" + document))
                self.assertFalse(stream.closed)
                self.assertGreaterEqual(stream.flushes, 1)

    def test_runtime_error_does_not_return_and_process_status_differs(self):
        child = r"""
import sys
mode, kind, study, answer, wrong = sys.argv[1:6]
class Bad:
    def write(self, data):
        if mode == "runtime":
            raise RuntimeError("not io")
        raise OSError("stdout")
    def flush(self):
        return None
sys.stdout = Bad()
if kind == "request":
    from tools.qa.rd72_answer_request import main
    raise SystemExit(main(["--study", study, "--scenario-id", "s10-10"]))
if kind == "review":
    from tools.qa.rd72_answer_review import main
    raise SystemExit(main(["--study", study, "--scenario-id", "s10-10", "--answer", answer]))
from tools.qa.rd72_answer_check import main
raise SystemExit(main(["--study", study, "--answer", open(answer, encoding="utf-8").read()]))
"""
        for kind in ("request", "review", "check"):
            with self.subTest(kind=kind, where="memory"):
                boom = ShortText(fault=RuntimeError("not io"))
                with self.assertRaises(RuntimeError):
                    self._run(kind, "ok", boom, StringIO())
                self.assertEqual(boom.getvalue(), "")
                self.assertFalse(boom.closed)
            for mode in ("runtime", "oserror"):
                with self.subTest(kind=kind, where="process", mode=mode):
                    proc = subprocess.run(
                        [sys.executable, "-B", "-c", child, mode, kind, str(self.study),
                         str(self.answer_path), str(self.wrong_path)],
                        cwd=ROOT, capture_output=True, check=False, timeout=60,
                    )
                    self.assertEqual(proc.returncode, 1)
                    self.assertEqual(proc.stdout, b"")
                    if mode == "runtime":
                        self.assertIn(b"Traceback", proc.stderr)
                        self.assertIn(b"RuntimeError", proc.stderr)
                        self.assertNotIn(b"output_io", proc.stderr)
                        self.assertNotIn(b"\"code\": \"input\"", proc.stderr)
                    elif kind == "check":
                        self.assertNotIn(b"Traceback", proc.stderr)
                        self.assertEqual(proc.stderr, b"")
                    else:
                        self.assertNotIn(b"Traceback", proc.stderr)
                        text = _rejection(request.SCHEMA if kind == "request" else review.SCHEMA, "output_io")
                        self.assertEqual(proc.stderr, text.replace("\n", os.linesep).encode("ascii"))

    def test_newlines_text_wrapper_binary_and_native_process(self):
        blob = subprocess.check_output(
            ["git", "rev-parse", "HEAD:tools/qa/rd72/pilot.json"], cwd=ROOT,
        ).strip()
        work = subprocess.check_output(["git", "hash-object", str(PILOT)], cwd=ROOT).strip()
        self.assertEqual(blob, work)
        attr = subprocess.check_output(
            ["git", "check-attr", "text", "--", "tools/qa/rd72/pilot.json"], cwd=ROOT,
        )
        self.assertIn(b"text: unset", attr)
        source = (ROOT / "tools/qa/rd72_answer_request.py").read_bytes()
        self.assertIn(b"def _emit", source.replace(b"\r\n", b"\n"))
        for key in (("request", "ok"), ("check", "reject"), ("review", "mismatch")):
            _code, out, err = self.ref[key]
            text = err if key[1] == "reject" else out
            lf = text.encode("ascii")
            crlf = text.replace("\n", "\r\n").encode("ascii")
            crcrlf = text.replace("\n", "\r\r\n").encode("ascii")
            mixed = lf[:-1] + b"\r\n\n"
            raw = BytesIO()
            raw.write(lf)
            self.assertEqual(raw.getvalue(), lf)
            self.assertNotEqual(raw.getvalue(), crlf)
            self.assertNotEqual(raw.getvalue(), crcrlf)
            self.assertNotEqual(lf, crlf)
            self.assertNotEqual(lf, crcrlf)
            self.assertNotEqual(lf, mixed)
            self.assertNotEqual(lf, text.strip("\n").encode("ascii"))
            binary = BytesIO()
            with self.assertRaises(TypeError):
                if key[1] == "reject":
                    self._call(key[0], key[1], StringIO(), binary)
                else:
                    self._call(key[0], key[1], binary, StringIO())
            self.assertEqual(binary.getvalue(), b"")
            self.assertFalse(binary.closed)
            channel = "stderr" if key[1] == "reject" else "stdout"
            for newline in ("\n", "\r\n"):
                with self.subTest(key=key, newline=repr(newline), channel=channel):
                    buffer = BytesIO()
                    wrapper = TextIOWrapper(buffer, encoding="ascii", newline=newline)
                    other = StringIO()
                    if channel == "stdout":
                        code = self._call(key[0], key[1], wrapper, other)
                        self.assertEqual(other.getvalue(), "")
                    else:
                        code = self._call(key[0], key[1], other, wrapper)
                        self.assertEqual(other.getvalue(), "")
                    self.assertEqual(code, self.ref[key][0])
                    self.assertFalse(wrapper.closed)
                    wrapper.flush()
                    data = buffer.getvalue()
                    wrapper.detach()
                    expected = text.replace("\n", newline).encode("ascii")
                    self.assertEqual(data, expected)
                    self.assertNotEqual(data, text.replace("\n", _other_newline(newline)).encode("ascii"))
                    self.assertNotEqual(data, crcrlf)
                    self.assertNotEqual(data, mixed)
        before = tuple(os.fstat(fd).st_ino for fd in (0, 1, 2))
        commands = {
            ("request", "ok"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_request",
                                "--study", str(self.study), "--scenario-id", "s10-10"],
            ("request", "reject"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_request",
                                    "--study", str(self.study), "--scenario-id", "missing"],
            ("review", "ok"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_review",
                               "--study", str(self.study), "--scenario-id", "s10-10",
                               "--answer", str(self.answer_path)],
            ("review", "mismatch"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_review",
                                     "--study", str(self.study), "--scenario-id", "s10-10",
                                     "--answer", str(self.wrong_path)],
            ("review", "reject"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_review",
                                   "--study", str(self.study), "--scenario-id", "missing",
                                   "--answer", str(self.answer_path)],
            ("check", "ok"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_check",
                              "--study", str(self.study), "--answer", json.dumps(self.answer)],
            ("check", "mismatch"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_check",
                                    "--study", str(self.study), "--answer", json.dumps(self.wrong)],
            ("check", "reject"): [sys.executable, "-B", "-m", "tools.qa.rd72_answer_check",
                                  "--study", str(self.study), "--answer", "{}"],
        }
        for key, cmd in commands.items():
            _code, out, err = self.ref[key]
            for encoding in ("utf-8", "ascii"):
                with self.subTest(key=key, encoding=encoding):
                    env = os.environ.copy()
                    env.pop("PYTHONUTF8", None)
                    env["PYTHONIOENCODING"] = encoding
                    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env, check=False, timeout=60)
                    self.assertEqual(proc.returncode, self.ref[key][0])
                    self.assertEqual(proc.stdout, out.replace("\n", os.linesep).encode("ascii"))
                    self.assertEqual(proc.stderr, err.replace("\n", os.linesep).encode("ascii"))
                    other = _other_newline(os.linesep)
                    if out:
                        self.assertNotEqual(proc.stdout, out.replace("\n", other).encode("ascii"))
                        self.assertNotEqual(proc.stdout, out.replace("\n", "\r\r\n").encode("ascii"))
                        self.assertNotEqual(proc.stdout, out.strip("\n").encode("ascii"))
                    if err:
                        self.assertNotEqual(proc.stderr, err.replace("\n", other).encode("ascii"))
                        self.assertNotEqual(proc.stderr, err.replace("\n", "\r\r\n").encode("ascii"))
                        self.assertNotEqual(proc.stderr, err.strip("\n").encode("ascii"))
        closed = r"""
import os, sys
os.close(1)
from tools.qa.rd72_answer_request import main
code = main(["--study", sys.argv[1], "--scenario-id", "s10-10"])
with open(sys.argv[2], "w", encoding="ascii", newline="\n") as handle:
    handle.write(str(code))
raise SystemExit(code)
"""
        marker = Path(self.temp.name) / "closed-stdout-main.txt"
        proc = subprocess.run(
            [sys.executable, "-B", "-c", closed, str(self.study), str(marker)],
            cwd=ROOT, capture_output=True, check=False, timeout=60,
        )
        text = _rejection(request.SCHEMA, "output_io").replace("\n", os.linesep).encode("ascii")
        # main returns 1. CPython then fails to flush the closed stdout and the
        # process status is 120, with one ignored OSError after the single diagnostic.
        self.assertEqual(marker.read_text(encoding="ascii"), "1")
        self.assertEqual(proc.returncode, 120)
        self.assertNotEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")
        self.assertTrue(proc.stderr.startswith(text))
        self.assertEqual(proc.stderr.count(b"output_io"), 1)
        self.assertIn(b"Exception ignored", proc.stderr)
        self.assertIn(b"Bad file descriptor", proc.stderr)
        self.assertEqual(tuple(os.fstat(fd).st_ino for fd in (0, 1, 2)), before)
        self.assertEqual(snapshot(self.study), self.study_snapshot)

    def test_checker_does_not_make_invalid_input_supported(self):
        code, out, err = self.ref[("check", "reject")]
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err)["error"]["code"], "input")
        self.assertEqual(self.ref[("check", "ok")][0], 0)
        self.assertEqual(self.ref[("check", "mismatch")][0], 1)
        self.assertEqual(self.ref[("review", "mismatch")][0], 1)
        self.assertEqual(self.ref[("request", "ok")][0], 0)


if __name__ == "__main__":
    unittest.main()
