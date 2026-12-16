from contextlib import ExitStack, redirect_stderr, redirect_stdout
from io import BytesIO, StringIO, TextIOWrapper
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.design_study.test_cli_output import BRANCHES, EXPECTED, Output
from tests.design_study.test_road_load import create_study
from tools.design_study.cli import main
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.road_load import road_load_summary
from tools.design_study.road_load_brief import _checked_inputs


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"


class ShortWrites:
    def __init__(self, limit=13, *, fault=None, after=0, flush_error=None):
        super().__init__()
        self.limit, self.fault, self.after = limit, fault, after
        self.flush_error = flush_error
        self.calls = self.flushes = 0

    def write(self, value):
        self.calls += 1
        if self.fault is not None and self.calls > self.after:
            if isinstance(self.fault, Exception):
                raise self.fault
            return self.fault(value)
        return super().write(value[:self.limit])

    def flush(self):
        self.flushes += 1
        if self.flush_error is not None:
            raise self.flush_error
        return super().flush()


class ShortText(ShortWrites, StringIO):
    pass


class ShortBytes(ShortWrites, BytesIO):
    pass


class CliWriteCompletenessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.study = create_study(Path(cls.temporary.name))
        cls.summary = road_load_summary(cls.study)
        cls.brief_inputs = _checked_inputs(cls.study)
        cls.requests = [(name, [name, "--input", str(PILOT)], False)
                        for name in ("validate", "plan", "preview")]
        cls.requests += [(fmt, ["road-load", "--study", str(cls.study), "--format", fmt], False)
                         for fmt in ("json", "brief", "html")]
        cls.requests.append(("html-binary", cls.requests[-1][1], True))

    def invoke(self, args, output, *, binary=False, function=None, result=None, error=None, cached=False):
        stderr = StringIO()
        stdout = SimpleNamespace(buffer=output) if binary else output
        with ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["design-study", *args]))
            stack.enter_context(redirect_stdout(stdout))
            stack.enter_context(redirect_stderr(stderr))
            stack.enter_context(patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch")))
            if cached:
                stack.enter_context(patch("tools.design_study.road_load.road_load_summary", return_value=self.summary))
                stack.enter_context(patch("tools.design_study.road_load_brief._checked_inputs", return_value=self.brief_inputs))
            if function is not None:
                stack.enter_context(patch("tools.design_study." + function, return_value=result, side_effect=error))
            status = main()
        self.assertFalse(output.closed)
        return status, stderr.getvalue()

    def assert_output_error(self, result):
        status, raw = result
        self.assertEqual(status, 1)
        error = json.loads(raw)["error"]
        self.assertEqual((error["code"], error["path"]), ("output_io", "$stdout"))
        self.assertTrue(error["reason"])

    def test_short_writes_complete_every_request_and_preserve_borrowed_prefix(self):
        for name, args, binary in self.requests:
            with self.subTest(name=name):
                normal = BytesIO() if binary else StringIO()
                self.assertEqual(self.invoke(args, normal, binary=binary), (0, ""))
                expected = normal.getvalue()
                output = ShortBytes() if binary else ShortText()
                prefix = b"caller prefix\n" if binary else "caller prefix\n"
                (BytesIO.write if binary else StringIO.write)(output, prefix)
                self.assertEqual(self.invoke(args, output, binary=binary), (0, ""))
                self.assertEqual(output.getvalue(), prefix + expected)
                self.assertGreater(output.calls, 1)
                self.assertEqual(output.flushes, 1)

    def test_invalid_write_counts_stop_at_first_failure_and_recover_on_next_call(self):
        faults = [lambda value, count=count: count for count in (0, None, True, False, -1, 1.5, "1")]
        faults.append(lambda value: len(value) + 1)
        for name, args, binary in self.requests:
            for fault in faults:
                for after in (0, 1):
                    with self.subTest(name=name, count=fault("x"), after=after):
                        output = (ShortBytes if binary else ShortText)(fault=fault, after=after)
                        self.assert_output_error(self.invoke(args, output, binary=binary, cached=True))
                        self.assertEqual(output.calls, after + 1)
                        self.assertEqual(len(output.getvalue()), 13 if after else 0)
                        self.assertEqual(output.flushes, 0)
        self.assertEqual(self.invoke(self.requests[0][1], ShortText()), (0, ""))

    def test_write_and_flush_io_failures_are_stdout_errors(self):
        for name, args, binary in self.requests:
            for error in (OSError("full device"), BrokenPipeError("closed reader")):
                for after in (0, 1):
                    with self.subTest(name=name, error=error, after=after):
                        output = (ShortBytes if binary else ShortText)(fault=error, after=after)
                        self.assert_output_error(self.invoke(args, output, binary=binary, cached=True))
                        self.assertEqual(output.calls, after + 1)
                        self.assertEqual(len(output.getvalue()), 13 if after else 0)
                with self.subTest(name=name, flush=error):
                    output = (ShortBytes if binary else ShortText)(flush_error=error)
                    self.assert_output_error(self.invoke(args, output, binary=binary, cached=True))
                    self.assertEqual(output.flushes, 1)
                    self.assertGreater(len(output.getvalue()), 13)

    def test_closed_borrowed_streams_report_stdout_without_reopening(self):
        for name, args, binary in self.requests:
            with self.subTest(name=name):
                output = BytesIO() if binary else StringIO()
                output.close()
                stderr = StringIO()
                with (patch.object(sys, "argv", ["design-study", *args]),
                      redirect_stdout(SimpleNamespace(buffer=output) if binary else output), redirect_stderr(stderr)):
                    result = main()
                self.assert_output_error((result, stderr.getvalue()))
                self.assertTrue(output.closed)

    def test_missing_stdout_and_binary_buffer_report_output_io(self):
        for name, args, _ in self.requests:
            with self.subTest(name=name):
                stderr = StringIO()
                with (patch.object(sys, "argv", ["design-study", *args]), redirect_stdout(None), redirect_stderr(stderr),
                      patch("tools.design_study.road_load.road_load_summary", return_value=self.summary),
                      patch("tools.design_study.road_load_brief._checked_inputs", return_value=self.brief_inputs)):
                    status = main()
                self.assert_output_error((status, stderr.getvalue()))
        stderr, text = StringIO(), StringIO()
        with (patch.object(sys, "argv", ["design-study", *self.requests[-1][1]]),
              redirect_stdout(SimpleNamespace(buffer=None, write=text.write, flush=text.flush)), redirect_stderr(stderr),
              patch("tools.design_study.road_load.road_load_summary", return_value=self.summary)):
            status = main()
        self.assert_output_error((status, stderr.getvalue()))
        self.assertEqual(text.getvalue(), "")

    def test_unrelated_programming_errors_are_not_converted_to_output_io(self):
        for fault in (ValueError("application bug"), TypeError("application bug"), RuntimeError("application bug")):
            for phase in ("write", "flush"):
                with self.subTest(fault=fault, phase=phase):
                    output = ShortText(**({"fault": fault} if phase == "write" else {"flush_error": fault}))
                    with self.assertRaisesRegex(type(fault), "application bug"):
                        self.invoke(self.requests[0][1], output)
        stream = SimpleNamespace(write=lambda value: int("application bug"))
        with self.assertRaises(ValueError):
            self.invoke(self.requests[0][1], stream)

    def test_failed_borrowed_stream_can_be_reused_and_encoding_failure_is_explicit(self):
        args = self.requests[0][1]
        expected = StringIO()
        self.invoke(args, expected)
        for output in (ShortText(fault=OSError("full"), after=1), ShortText(flush_error=OSError("full"))):
            with self.subTest(flush=output.flush_error):
                self.assert_output_error(self.invoke(args, output))
                prefix = output.getvalue()
                output.fault = output.flush_error = None
                self.assertEqual(self.invoke(args, output), (0, ""))
                self.assertEqual(output.getvalue(), prefix + expected.getvalue())
        output = ShortText(fault=UnicodeEncodeError("ascii", "中文", 0, 1, "unsupported character"))
        self.assert_output_error(self.invoke(args, output))

    def test_read_failures_keep_input_io_diagnostics(self):
        for name, args, binary in self.requests[3:]:
            with self.subTest(name=name):
                output = BytesIO() if binary else StringIO()
                function = "road_load_brief.road_load_summary" if name == "brief" else "road_load.road_load_summary"
                status, raw = self.invoke(args, output, binary=binary, function=function,
                                          error=OSError(5, "cannot read", str(self.study / "definition.json")))
                self.assertEqual(status, 2)
                self.assertEqual(json.loads(raw)["error"]["code"], "input_io")
                self.assertNotEqual(json.loads(raw)["error"]["path"], "$stdout")
                self.assertEqual(output.getvalue(), b"" if binary else "")

    def test_shared_bounded_callers_attribute_only_write_errors_to_stdout(self):
        for command, function, arguments in BRANCHES[-3:]:
            with self.subTest(command=command):
                args = [command, *arguments]
                output = ShortText()
                self.assertEqual(self.invoke(args, output, function=function, result=Output()), (0, ""))
                self.assertEqual(output.getvalue(), EXPECTED + "\n")
                self.assert_output_error(self.invoke(args, ShortText(fault=lambda value: 0),
                                                     function=function, result=Output()))
                status, raw = self.invoke(args, StringIO(), function=function, error=OSError("unavailable"))
                self.assertEqual(status, 1)
                self.assertEqual(json.loads(raw)["error"], {"code": "output_io", "path": "study", "reason": "unavailable"})
                status, raw = self.invoke(args, StringIO(), function=function,
                                          error=StudyError(ErrorCode.INPUT, "$.x", "bad input"))
                self.assertEqual(status, 2)
                self.assertEqual(json.loads(raw)["error"]["path"], "$.x")

    def test_unicode_text_translation_and_binary_html_bytes(self):
        args = self.requests[-1][1]
        expected = StringIO()
        self.assertEqual(self.invoke(args, expected), (0, ""))
        self.assertIn("未校准", expected.getvalue())
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                data = BytesIO()
                stream = TextIOWrapper(data, encoding="utf-8", newline=newline)
                try:
                    self.assertEqual(self.invoke(args, stream), (0, ""))
                    self.assertEqual(data.getvalue(), expected.getvalue().encode("utf-8"))
                    self.assertEqual(stream.encoding, "utf-8")
                finally:
                    stream.detach()
                data = BytesIO()
                stream = TextIOWrapper(data, encoding="utf-8", newline=newline)
                try:
                    self.assertEqual(self.invoke(self.requests[1][1], stream), (0, ""))
                    expected_plan = StringIO()
                    self.invoke(self.requests[1][1], expected_plan)
                    self.assertEqual(data.getvalue(), expected_plan.getvalue().replace("\n", newline).encode())
                finally:
                    stream.detach()
        with TextIOWrapper(BytesIO(), encoding="ascii") as stream:
            # HTML keeps its UTF-8 binary path even if the wrapper cannot encode CJK.
            self.assertEqual(self.invoke(args, stream), (0, ""))

    def test_incomplete_and_rejected_studies_keep_original_status_and_diagnostics(self):
        with TemporaryDirectory() as root:
            study = create_study(Path(root))
            missing = inspect_study(study).cases[0]
            (study / missing.csv.path).unlink()
            for fmt in ("json", "brief", "html"):
                args = ["road-load", "--study", str(study), "--format", fmt]
                normal, short = StringIO(), ShortText()
                self.assertEqual(self.invoke(args, normal), (1, ""))
                self.assertEqual(self.invoke(args, short), (1, ""))
                self.assertEqual(normal.getvalue(), short.getvalue())
        for name, args, binary in self.requests:
            rejected = args.copy()
            rejected[2] = str(self.study / "absent")
            output = BytesIO() if binary else StringIO()
            with self.subTest(name=name):
                status, raw = self.invoke(rejected, output, binary=binary)
                self.assertEqual((status, output.getvalue()), (2, b"" if binary else ""))
                self.assertEqual(json.loads(raw)["error"]["code"], "input_io")

    def test_real_cli_processes_preserve_normal_rejected_and_partial_results(self):
        for name, args, binary in self.requests[:-1]:
            with self.subTest(name=name):
                process = subprocess.run([sys.executable, "-B", "-m", "tools.design_study", *args],
                                         cwd=ROOT, capture_output=True, timeout=30)
                expected = BytesIO() if binary else StringIO()
                self.assertEqual(self.invoke(args, expected, binary=binary), (0, ""))
                raw = expected.getvalue()
                # Windows text stdout translates LF to CRLF; HTML writes original UTF-8 bytes.
                if name != "html" and sys.platform == "win32":
                    raw = raw.replace("\n", "\r\n")
                self.assertEqual((process.returncode, process.stdout, process.stderr), (0, raw.encode("utf-8"), b""))
        for args in (["preview", "--input", str(self.study / "absent")],
                     ["preview", "--inp", str(PILOT)]):
            process = subprocess.run([sys.executable, "-B", "-m", "tools.design_study", *args],
                                     cwd=ROOT, capture_output=True, timeout=30)
            self.assertEqual((process.returncode, process.stdout), (2, b""))
            self.assertIn(json.loads(process.stderr)["error"]["path"], (str(self.study / "absent"), "$arguments"))
        with TemporaryDirectory() as root:
            study = create_study(Path(root))
            (study / inspect_study(study).cases[0].csv.path).unlink()
            process = subprocess.run([sys.executable, "-B", "-m", "tools.design_study", "road-load", "--study", str(study)],
                                     cwd=ROOT, capture_output=True, timeout=30)
            self.assertEqual((process.returncode, process.stderr), (1, b""))
            self.assertFalse(json.loads(process.stdout)["record_integrity_complete"])

    def test_real_closed_pipe_is_confined_to_child_process(self):
        process = subprocess.Popen([sys.executable, "-B", "-m", "tools.design_study", "preview", "--input", str(PILOT)],
                                   cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            process.stdout.close()
            process.stdout = None
            _, stderr = process.communicate(timeout=30)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        self.assertNotEqual(process.returncode, 0)
        error = json.loads(stderr.splitlines()[0])["error"]
        self.assertEqual((error["code"], error["path"]), ("output_io", "$stdout"))
