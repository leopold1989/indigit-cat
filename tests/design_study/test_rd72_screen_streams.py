"""OS-backed streams for the proposal screen command.

The public pilot is the only study input. Captures stay in a new temporary
directory. Read-only files are opened O_RDONLY and inherited by a real
interpreter. Pipes are real OS pipes. This host is not a Windows measurement,
and a Python object that accepts the write is not another machine.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.qa import rd72_proposal_screen as cli
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256
from tools.qa.rd72_proposal_screen_report import render_html

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
_SEED = b"RD72-G88-KEEP\n"
_RECLAIM = (b"Exception ignored", b"Traceback", b"OSError", b"BrokenPipeError", b"BlockingIOError")
_VALID = ["--input", str(PILOT), "--mass-kg", "1540"]
_INVALID = ["--input", str(PILOT), "--mass-kg", "1540", "--mass-kg", "1530"]


class _RawFault(io.RawIOBase):
    def writable(self):
        return True

    def write(self, data):
        raise OSError(errno.EBADF, "Bad file descriptor")


class _Count:
    """Text stand-in used only to observe a returned count. Not an OS device."""

    def __init__(self, mode):
        self.mode = mode
        self.buffer = self
        self.closed = False
        self.writes = []

    def write(self, data):
        self.writes.append(data)
        if self.mode == "raise":
            raise OSError("write failed")
        if self.mode == "none":
            return None
        if self.mode == "short":
            return 0
        return len(data)

    def flush(self):
        if self.mode == "flush":
            raise OSError("flush failed")

    def close(self):
        self.closed = True


class ScreenStreamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot_bytes = PILOT.read_bytes()
        cls.snapshot = cli.screen(PILOT, mass_kg="1540")

    def setUp(self):
        self.cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory(prefix="rd72-g88-")
        self.dir = Path(self.tmp.name)
        self.readonly = []

    def tearDown(self):
        for path in self.readonly:
            try:
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
            except OSError:
                pass
        self.tmp.cleanup()
        self.assertEqual(os.getcwd(), self.cwd)
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def _command(self, args):
        return [sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen", *args]

    def _spawn(self, args, *, stdout, stderr, env=None):
        options = {"stdout": stdout, "stderr": stderr, "cwd": ROOT, "check": False, "timeout": 60}
        if env is not None:
            options["env"] = env
        return subprocess.run(self._command(args), **options)

    def _close(self, *fds):
        for fd in fds:
            if isinstance(fd, int) and fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass

    def _readonly_fd(self, name):
        path = self.dir / name
        path.write_bytes(_SEED)
        os.chmod(path, stat.S_IREAD)
        self.readonly.append(path)
        return path, os.open(path, os.O_RDONLY)

    def _quiet_close(self, stream):
        try:
            fd = stream.fileno()
        except (OSError, ValueError, AttributeError):
            try:
                stream.close()
            except (OSError, ValueError, AttributeError):
                pass
            return
        try:
            null = os.open(os.devnull, os.O_WRONLY)
        except OSError:
            return
        try:
            if null != fd:
                try:
                    os.dup2(null, fd)
                except OSError:
                    pass
        finally:
            if null != fd:
                self._close(null)
        try:
            stream.close()
        except (OSError, ValueError):
            pass

    def _assert_no_reclaim(self, blob):
        for token in _RECLAIM:
            self.assertNotIn(token, blob)

    def _output_io(self, blob):
        self._assert_no_reclaim(blob)
        self.assertTrue(blob)
        payload = json.loads(blob.decode("ascii"))
        self.assertEqual(payload["error"]["code"], "output_io")
        self.assertEqual(payload["error"]["path"], "$stdout")
        self.assertEqual(payload["command_status"], "failed")
        self.assertEqual(payload["schema"], "rd72-proposal-screen-1")
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertNotIn(b"pilot.json", blob)
        return payload

    def _rejection(self, blob):
        self._assert_no_reclaim(blob)
        self.assertTrue(blob.isascii())
        payload = json.loads(blob.decode("ascii"))
        self.assertEqual(payload["command_status"], "failed")
        self.assertEqual(payload["error"]["path"], "$arguments")
        self.assertNotIn("1530", blob.decode("ascii"))
        self.assertNotIn("pilot.json", blob.decode("ascii"))
        self.assertNotIn(str(self.dir), blob.decode("ascii"))
        return payload

    def _direct(self, args, stdout, stderr):
        host = (sys.stdin, sys.stdout, sys.stderr)
        sys.stdout = stdout
        sys.stderr = stderr
        try:
            return cli.main(args)
        finally:
            sys.stdin, sys.stdout, sys.stderr = host

    def _fd_identity(self):
        return (os.fstat(1).st_ino, os.fstat(2).st_ino, os.readlink("/proc/self/fd/1"), os.readlink("/proc/self/fd/2"))

    def test_subprocess_success_matches_on_both_streams(self):
        json_run = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        html_args = [*_VALID, "--format", "html"]
        html_run = self._spawn(html_args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        again = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(self._direct(_VALID, out, err), 0)
        self.assertEqual(json_run.returncode, 0)
        self.assertEqual(json_run.stderr, b"")
        self.assertEqual(json_run.stdout, out.getvalue().encode("ascii"))
        self.assertEqual(again.stdout, json_run.stdout)
        self.assertEqual(again.stderr, b"")
        body = json.loads(json_run.stdout.decode("ascii"))
        self.assertEqual(body["original_study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(body["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(body["scientific_validation"], "unvalidated")
        self.assertEqual(html_run.returncode, 0)
        self.assertEqual(html_run.stderr, b"")
        self.assertEqual(html_run.stdout, render_html(self.snapshot).encode("utf-8"))
        self.assertTrue(html_run.stdout.startswith(b"<!doctype html>\n"))
        self.assertNotIn(b"\r\n", html_run.stdout)

    def test_normal_rejection_stays_exit_2_on_both_streams(self):
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(self._direct(_INVALID, out, err), 2)
        expected = err.getvalue().encode("ascii")
        result = self._spawn(_INVALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, expected)
        self._rejection(result.stderr)
        self.assertEqual(out.getvalue(), "")
        self.assertFalse(out.closed)
        self.assertFalse(err.closed)

    def test_readonly_files_and_exit_codes(self):
        cases = (
            ("stdout-json", True, False, _VALID, None),
            ("stdout-html", True, False, [*_VALID, "--format", "html"], None),
            ("stderr-invalid", False, True, _INVALID, None),
            ("stderr-invalid-unbuffered", False, True, _INVALID, "1"),
            ("both-valid", True, True, _VALID, None),
            ("both-invalid", True, True, _INVALID, None),
            ("stdout-invalid-still-rejects", True, False, _INVALID, None),
        )
        for name, stdout_ro, stderr_ro, args, unbuffered in cases:
            with self.subTest(name=name):
                out_path, out_fd = self._readonly_fd(f"{name}-out.bin")
                err_path, err_fd = self._readonly_fd(f"{name}-err.bin")
                env = None
                if unbuffered is not None:
                    env = os.environ.copy()
                    env["PYTHONUNBUFFERED"] = unbuffered
                try:
                    result = self._spawn(
                        args,
                        stdout=out_fd if stdout_ro else subprocess.PIPE,
                        stderr=err_fd if stderr_ro else subprocess.PIPE,
                        env=env,
                    )
                finally:
                    self._close(out_fd, err_fd)
                self.assertEqual(out_path.read_bytes(), _SEED)
                self.assertEqual(err_path.read_bytes(), _SEED)
                if name == "stdout-invalid-still-rejects":
                    self.assertEqual(result.returncode, 2)
                    self._rejection(result.stderr)
                elif stdout_ro and not stderr_ro:
                    self.assertEqual(result.returncode, 1)
                    self._output_io(result.stderr)
                else:
                    self.assertEqual(result.returncode, 1)
                    if not stdout_ro:
                        self.assertEqual(result.stdout, b"")
                        self._assert_no_reclaim(result.stdout)
                    if not stderr_ro:
                        self._assert_no_reclaim(result.stderr)

    def test_unused_readonly_stderr_keeps_success(self):
        err_path, err_fd = self._readonly_fd("unused-err.bin")
        try:
            result = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=err_fd)
        finally:
            self._close(err_fd)
        self.assertEqual(result.returncode, 0)
        self.assertIsNone(result.stderr)
        self.assertEqual(err_path.read_bytes(), _SEED)
        body = json.loads(result.stdout.decode("ascii"))
        self.assertEqual(body["original_study_identity"], EXPECTED_IDENTITY)
        self._assert_no_reclaim(result.stdout)

    def test_closed_pipes(self):
        for fmt in (None, "html"):
            args = _VALID if fmt is None else [*_VALID, "--format", "html"]
            read_fd, write_fd = os.pipe()
            os.close(read_fd)
            try:
                result = self._spawn(args, stdout=write_fd, stderr=subprocess.PIPE)
            finally:
                self._close(write_fd)
            with self.subTest(fmt=fmt or "json"):
                self.assertEqual(result.returncode, 1)
                self._output_io(result.stderr)

        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            rejected = self._spawn(_INVALID, stdout=subprocess.PIPE, stderr=write_fd)
        finally:
            self._close(write_fd)
        self.assertEqual(rejected.returncode, 1)
        self.assertEqual(rejected.stdout, b"")

        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            kept = self._spawn(_INVALID, stdout=write_fd, stderr=subprocess.PIPE)
        finally:
            self._close(write_fd)
        self.assertEqual(kept.returncode, 2)
        self._rejection(kept.stderr)

    def test_direct_main_does_not_close_or_replace_host_streams(self):
        before = self._fd_identity()
        host_out, host_err = sys.stdout, sys.stderr

        class Boom(io.StringIO):
            def flush(self):
                raise OSError(errno.EBADF, "Bad file descriptor")

        boom = Boom()
        caught = io.StringIO()
        with contextlib.redirect_stdout(boom), contextlib.redirect_stderr(caught):
            code = cli.main(_VALID)
            self.assertIs(sys.stdout, boom)
        self.assertEqual(code, 1)
        self._output_io(caught.getvalue().encode("ascii"))
        self.assertFalse(boom.closed)
        self.assertIs(sys.stdout, host_out)
        self.assertIs(sys.stderr, host_err)
        self.assertFalse(host_out.closed)
        self.assertFalse(host_err.closed)
        self.assertEqual(self._fd_identity(), before)

        for fmt in ("json", "html"):
            wrapper = io.TextIOWrapper(io.BufferedWriter(_RawFault()), encoding="utf-8", newline="\n")
            args = _VALID if fmt == "json" else [*_VALID, "--format", fmt]
            caught = io.StringIO()
            try:
                with contextlib.redirect_stdout(wrapper), contextlib.redirect_stderr(caught):
                    code = cli.main(args)
                    self.assertIs(sys.stdout, wrapper)
                self.assertEqual(code, 1, fmt)
                self._output_io(caught.getvalue().encode("ascii"))
                self.assertFalse(wrapper.closed)
            finally:
                self._quiet_close(wrapper)
        self.assertEqual(self._fd_identity(), before)
        self.assertFalse(host_out.closed)
        self.assertFalse(host_err.closed)

    def test_direct_invalid_readonly_stderr_returns_1_and_stays_open(self):
        before = self._fd_identity()
        host_err = sys.stderr
        path, held = self._readonly_fd("direct-err.bin")
        self._close(held)
        raw = os.fdopen(os.open(path, os.O_RDONLY), "wb", buffering=0)
        err = io.TextIOWrapper(io.BufferedWriter(raw), encoding="utf-8", newline="\n")
        out = io.StringIO()
        try:
            code = self._direct(_INVALID, out, err)
            self.assertEqual(code, 1)
            self.assertIs(sys.stderr, host_err)
            self.assertFalse(err.closed)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(path.read_bytes(), _SEED)
            good = io.StringIO()
            good_err = io.StringIO()
            self.assertEqual(self._direct(_INVALID, good, good_err), 2)
            self._rejection(good_err.getvalue().encode("ascii"))
            self.assertFalse(good.closed)
            self.assertFalse(good_err.closed)
        finally:
            self._quiet_close(err)
        self.assertEqual(self._fd_identity(), before)
        self.assertFalse(sys.stdout.closed)
        self.assertFalse(sys.stderr.closed)

    def test_direct_failure_then_success_keeps_descriptors(self):
        before = self._fd_identity()
        expected = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(expected.returncode, 0)
        failed = io.TextIOWrapper(io.BufferedWriter(_RawFault()), encoding="utf-8", newline="\n")
        try:
            out_path = self.dir / "after.json"
            raw = open(out_path, "wb", buffering=0)
            good = io.TextIOWrapper(io.BufferedWriter(raw), encoding="utf-8", newline="\n")
            err = io.StringIO()
            try:
                self.assertEqual(self._direct(_VALID, failed, err), 1)
                self.assertFalse(failed.closed)
                self._output_io(err.getvalue().encode("ascii"))
                err2 = io.StringIO()
                self.assertEqual(self._direct(_VALID, good, err2), 0)
                good.flush()
                self.assertEqual(err2.getvalue(), "")
            finally:
                good.close()
            self.assertEqual(out_path.read_bytes(), expected.stdout)
        finally:
            self._quiet_close(failed)
        self.assertEqual(self._fd_identity(), before)

    def test_custom_count_behavior_and_real_nonblocking_pipe(self):
        # JSON print() ignores a text write() count when flush succeeds.
        # HTML checks the binary buffer count. A buffer-less text stream has no HTML path.
        observed = {}
        for fmt in ("json", "html"):
            for mode in ("none", "short", "flush", "raise", "full"):
                sink = _Count(mode)
                err = io.StringIO()
                args = _VALID if fmt == "json" else [*_VALID, "--format", "html"]
                try:
                    code = self._direct(args, sink, err)
                except AttributeError as exc:
                    code = exc
                observed[(fmt, mode)] = (code, sink.closed, err.getvalue())
                self.assertFalse(sink.closed)
        for mode in ("none", "short"):
            self.assertEqual(observed[("json", mode)][0], 0, mode)
            self.assertEqual(observed[("json", mode)][2], "")
            self.assertEqual(observed[("html", mode)][0], 1, mode)
            self.assertIn("output_io", observed[("html", mode)][2])
        for mode in ("flush", "raise"):
            for fmt in ("json", "html"):
                self.assertEqual(observed[(fmt, mode)][0], 1)
                self.assertIn("output_io", observed[(fmt, mode)][2])
        self.assertEqual(observed[("json", "full")][0], 0)
        self.assertEqual(observed[("html", "full")][0], 0)
        bare = io.StringIO()
        with self.assertRaises(AttributeError):
            self._direct([*_VALID, "--format", "html"], bare, io.StringIO())
        self.assertFalse(bare.closed)

        try:
            read_fd, write_fd, filled = self._filled_pipe()
        except OSError as exc:
            self.skipTest(f"measured: non-blocking pipe unavailable: {exc}")
        sample = b"0123456789abcdef"
        raw = os.fdopen(write_fd, "wb", buffering=0)
        try:
            try:
                measured = raw.write(sample)
            except OSError as exc:
                measured = exc
        finally:
            self._close(read_fd)
        rejected = measured is None or isinstance(measured, OSError) or (
            isinstance(measured, int) and measured < len(sample)
        )
        self.assertTrue(rejected, f"measured {measured!r} after filling {filled} bytes")
        self._quiet_close(io.TextIOWrapper(raw, encoding="ascii"))

        read_fd, write_fd, filled = self._filled_pipe()
        try:
            result = self._spawn(_VALID, stdout=write_fd, stderr=subprocess.PIPE)
        finally:
            self._close(read_fd, write_fd)
        self.assertEqual(result.returncode, 1, f"filled {filled} stderr {result.stderr!r}")
        self._output_io(result.stderr)

    def _filled_pipe(self):
        read_fd, write_fd = os.pipe()
        try:
            os.set_blocking(write_fd, False)
            if os.get_blocking(write_fd):
                raise OSError("handle stayed blocking")
            filled = 0
            chunk = b"x" * 65536
            while filled < 8 * 1024 * 1024:
                try:
                    filled += os.write(write_fd, chunk)
                except BlockingIOError:
                    return read_fd, write_fd, filled
            raise OSError(f"accepted {filled} bytes without blocking")
        except Exception:
            self._close(read_fd, write_fd)
            raise


if __name__ == "__main__":
    unittest.main()
