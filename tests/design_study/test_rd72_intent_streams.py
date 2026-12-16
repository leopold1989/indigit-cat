"""OS-backed streams for the model design-intent entry.

The public pilot is the only study input. Payloads and captures stay in a new
temporary directory. Read-only files are opened O_RDONLY and inherited by a
real interpreter. That is the failure Windows Python 3.12.6 reported as exit
120 and a shutdown OSError [Errno 9]. Non-blocking pipes are used when this
host can create them; otherwise the test records the OS error and does not
substitute a fake buffer.

The fd 1 sentinel file is opened in binary mode where the platform provides
that flag, so Windows text translation cannot turn the LF into CRLF. The two
cases that replace fd 1 run in one fresh interpreter. This process does not
replace its own standard descriptors or assign os.environ.
"""

from __future__ import annotations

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

from tools.qa import rd72_design_intent
from tools.qa.rd72_design_intent import main
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
_PROJECTED = rd72_design_intent._PROJECTED
_SEED = b"RD72-G77-KEEP\n"
_MASS = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
_DRAG = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}'
_REJECT = {
    "invalid_intent": b'{"schema":"rd72-design-intent-review-1","status":"rejected","error":"invalid_intent"}\n',
    "input_io": b'{"schema":"rd72-design-intent-review-1","status":"rejected","error":"input_io"}\n',
}
_RECLAIM = (b"Exception ignored", b"Traceback", b"OSError", b"BrokenPipeError", b"BlockingIOError")
_FD1_CHILD = "RD72_G93_ISOLATED_FD1"
_FD1_CASES = frozenset({"host-live", "raw-nonblocking"})


class IntentStreamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="rd72-g77-")
        self.dir = Path(self.tmp.name)
        self.readonly: list[Path] = []

    def tearDown(self) -> None:
        for path in self.readonly:
            try:
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
            except OSError:
                pass
        self.tmp.cleanup()
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def _command(self) -> list[str]:
        return [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", str(PILOT)]

    def _spawn(
        self,
        payload: bytes,
        *,
        stdout,
        stderr,
        stdin=None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        options: dict = {"stdout": stdout, "stderr": stderr, "cwd": ROOT, "check": False, "timeout": 60}
        if env is not None:
            options["env"] = env
        if stdin is None:
            options["input"] = payload
        else:
            options["stdin"] = stdin
        return subprocess.run(self._command(), **options)

    def _close(self, *fds: int) -> None:
        for fd in fds:
            if isinstance(fd, int) and fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass

    def _readonly_fd(self, name: str, seed: bytes = _SEED) -> tuple[Path, int]:
        path = self.dir / name
        path.write_bytes(seed)
        os.chmod(path, stat.S_IREAD)
        self.readonly.append(path)
        return path, os.open(path, os.O_RDONLY)

    def _reader(self, payload: bytes) -> io.TextIOWrapper:
        path = self.dir / f"stdin-{len(list(self.dir.iterdir()))}.bin"
        path.write_bytes(payload)
        raw = open(path, "rb", buffering=0)
        return io.TextIOWrapper(io.BufferedReader(raw), encoding="utf-8")

    def _writer(self, path: Path) -> io.TextIOWrapper:
        raw = open(path, "wb", buffering=0)
        return io.TextIOWrapper(io.BufferedWriter(raw), encoding="ascii", newline="\n")

    def _readonly_text(self, path: Path) -> io.TextIOWrapper:
        raw = os.fdopen(os.open(path, os.O_RDONLY), "wb", buffering=0)
        return io.TextIOWrapper(io.BufferedWriter(raw), encoding="ascii", newline="\n")

    def _quiet_close(self, stream) -> None:
        try:
            fd = stream.fileno()
        except (OSError, ValueError, AttributeError):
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

    def _assert_no_reclaim(self, blob: bytes) -> None:
        for token in _RECLAIM:
            self.assertNotIn(token, blob)

    def _assert_proposed(self, stdout: bytes, payload: bytes, kwargs: dict) -> None:
        self._assert_no_reclaim(stdout)
        self.assertLessEqual(len(stdout), 8192)
        self.assertTrue(stdout.isascii())
        self.assertTrue(stdout.endswith(b"\n"))
        self.assertEqual(stdout.count(b"\n"), 1)
        body = json.loads(stdout.decode("ascii"))
        rendered = json.dumps(body, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
        self.assertEqual(stdout.decode("ascii"), rendered)
        self.assertEqual(body["schema"], "rd72-design-intent-review-1")
        self.assertEqual(body["status"], "proposed")
        self.assertEqual(body["original"]["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(body["original"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(body["scientific_validation"], "unvalidated")
        self.assertEqual(body["intent_sha256"], hashlib.sha256(payload).hexdigest())
        self.assertNotIn(b"pilot.json", stdout)
        proposal = propose(PILOT, **kwargs)
        for key in _PROJECTED:
            self.assertEqual(body[key], json.loads(json.dumps(proposal[key], allow_nan=False)))

    def _assert_success(self, result: subprocess.CompletedProcess[bytes], payload: bytes, kwargs: dict) -> None:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self._assert_proposed(result.stdout, payload, kwargs)

    def _set_binary(self, fd: int) -> None:
        if not hasattr(os, "O_BINARY"):
            return
        import msvcrt

        msvcrt.setmode(fd, os.O_BINARY)

    def _open_probe(self, path: Path) -> int:
        flags = os.O_RDWR | os.O_CREAT | os.O_TRUNC
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        fd = os.open(path, flags, 0o600)
        self._set_binary(fd)
        return fd

    def _assert_probe_keeps_lf(self) -> None:
        probe = self.dir / "probe-open-mode.bin"
        fd = self._open_probe(probe)
        try:
            written = os.write(fd, b"PROBE-OK\n")
        finally:
            self._close(fd)
        self.assertEqual(written, len(b"PROBE-OK\n"))
        self.assertEqual(probe.read_bytes(), b"PROBE-OK\n")

    def _enter_fd1_case(self, case: str, test_name: str) -> bool:
        token = os.environ.get(_FD1_CHILD)
        if token == case:
            return True
        if token is not None:
            self.fail(f"isolated fd1 child {token!r} entered {test_name}")
        self._run_fd1_child(case, test_name)
        return False

    def _run_fd1_child(self, case: str, test_name: str) -> None:
        if os.environ.get(_FD1_CHILD):
            self.fail("isolated fd1 child tried to start another child")
        self._assert_probe_keeps_lf()
        env = os.environ.copy()
        env[_FD1_CHILD] = case
        command = [
            sys.executable,
            "-W",
            "error::ResourceWarning",
            "-B",
            "-m",
            "unittest",
            "-v",
            f"tests.design_study.test_rd72_intent_streams.IntentStreamTests.{test_name}",
        ]
        saved = os.dup(1)
        stdout, stderr = sys.stdout, sys.stderr
        try:
            same = (os.fstat(saved).st_dev, os.fstat(saved).st_ino)
            completed = subprocess.run(
                command,
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=120,
            )
            fd_same = (os.fstat(1).st_dev, os.fstat(1).st_ino) == same
            host_same = (
                sys.stdout is stdout
                and sys.stderr is stderr
                and not stdout.closed
                and not stderr.closed
                and _FD1_CHILD not in os.environ
            )
        finally:
            self._close(saved)
        out = completed.stdout
        err = completed.stderr
        shown = (
            "STDOUT:\n"
            + out.decode("utf-8", "backslashreplace")
            + "\nSTDERR:\n"
            + err.decode("utf-8", "backslashreplace")
        )
        if not fd_same or not host_same:
            self.fail(f"parent fd 1 or host streams changed during {test_name}\n{shown}")
        if completed.returncode != 0:
            self.fail(f"isolated {test_name} exit {completed.returncode}\n{shown}")
        if b"skipped" in err.lower():
            if b"non-blocking pipe unavailable" not in err:
                self.fail(f"isolated {test_name} skipped without a measured pipe limit\n{shown}")
            reason = "measured: non-blocking pipe unavailable"
            for line in err.decode("utf-8", "backslashreplace").splitlines():
                if "non-blocking pipe unavailable" in line:
                    reason = line.strip()
                    break
            self.skipTest(reason)
        if not err.rstrip().endswith(b"OK"):
            self.fail(f"isolated {test_name} did not report OK\n{shown}")

    def _guard_host(self, fn) -> None:
        if os.environ.get(_FD1_CHILD) not in _FD1_CASES:
            self.fail("fd 1 replacement is only allowed in an isolated child")
        host = (sys.stdin, sys.stdout, sys.stderr)
        probe = self.dir / "fd1-probe.bin"
        probe_fd = self._open_probe(probe)
        saved_out, saved_err = os.dup(1), os.dup(2)
        try:
            sys.stdout.flush()
        except (OSError, ValueError, AttributeError):
            pass
        os.dup2(probe_fd, 1)
        self._set_binary(1)
        try:
            fn()
            os.write(1, b"PROBE-OK\n")
        finally:
            sys.stdin, sys.stdout, sys.stderr = host
            os.dup2(saved_out, 1)
            os.dup2(saved_err, 2)
            self._close(saved_out, saved_err, probe_fd)
        self.assertEqual(probe.read_bytes(), b"PROBE-OK\n")
        self.assertIs(sys.stdout, host[1])
        self.assertIs(sys.stderr, host[2])
        self.assertFalse(host[1].closed)
        self.assertFalse(host[2].closed)

    def _rejected_pipe(self) -> tuple[int, int, int]:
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

    def test_success_matches_planner_and_repeats(self) -> None:
        cases = (
            (_MASS, {"mass_kg": "1540"}),
            (_DRAG, {"drag_area_m2": "0.61"}),
        )
        first = b""
        for payload, kwargs in cases:
            with self.subTest(target=kwargs):
                result = self._spawn(payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self._assert_success(result, payload, kwargs)
                if "mass_kg" in kwargs:
                    first = result.stdout
        again = self._spawn(_MASS, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(again.returncode, 0)
        self.assertEqual(again.stderr, b"")
        self.assertEqual(again.stdout, first)
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        plain = self._spawn(_MASS, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(plain.returncode, 0)
        self.assertEqual(plain.stderr, b"")
        self.assertEqual(plain.stdout, first)

    def test_syntax_rejection_exits_2(self) -> None:
        for payload in (b"{", b"", b"\xff", b"[]"):
            with self.subTest(payload=payload):
                result = self._spawn(payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(result.stderr, _REJECT["invalid_intent"])
                self._assert_no_reclaim(result.stderr)

    def test_stdin_write_only_exits_input_io(self) -> None:
        path = self.dir / "stdin-write-only.bin"
        path.write_bytes(b"KEEP-STDIN\n")
        fd = os.open(path, os.O_WRONLY)
        try:
            result = self._spawn(b"", stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=fd)
        finally:
            self._close(fd)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, _REJECT["input_io"])
        self._assert_no_reclaim(result.stdout)
        self._assert_no_reclaim(result.stderr)
        self.assertEqual(path.read_bytes(), b"KEEP-STDIN\n")

    def test_readonly_devices_exit_1_and_keep_bytes(self) -> None:
        cases = (
            ("stdout-valid", True, False, _MASS, None),
            ("stderr-invalid", False, True, b"{", None),
            ("both-valid", True, True, _MASS, None),
            ("both-invalid", True, True, b"{", None),
            ("unbuffered-stdout-valid", True, False, _MASS, "1"),
        )
        for name, stdout_ro, stderr_ro, payload, unbuffered in cases:
            with self.subTest(name=name):
                out_path, out_fd = self._readonly_fd(f"{name}-out.bin")
                err_path, err_fd = self._readonly_fd(f"{name}-err.bin")
                env = None
                if unbuffered is not None:
                    env = os.environ.copy()
                    env["PYTHONUNBUFFERED"] = unbuffered
                try:
                    result = self._spawn(
                        payload,
                        stdout=out_fd if stdout_ro else subprocess.PIPE,
                        stderr=err_fd if stderr_ro else subprocess.PIPE,
                        env=env,
                    )
                finally:
                    self._close(out_fd, err_fd)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(out_path.read_bytes(), _SEED)
                self.assertEqual(err_path.read_bytes(), _SEED)
                if not stdout_ro:
                    self.assertEqual(result.stdout, b"")
                    self._assert_no_reclaim(result.stdout)
                if not stderr_ro:
                    self.assertEqual(result.stderr, b"")
                    self._assert_no_reclaim(result.stderr)

    def test_unused_readonly_stream_keeps_original_exit(self) -> None:
        err_path, err_fd = self._readonly_fd("unused-err.bin")
        try:
            success = self._spawn(_MASS, stdout=subprocess.PIPE, stderr=err_fd)
        finally:
            self._close(err_fd)
        self.assertEqual(success.returncode, 0)
        self.assertIsNone(success.stderr)
        self._assert_proposed(success.stdout, _MASS, {"mass_kg": "1540"})
        self.assertEqual(err_path.read_bytes(), _SEED)

        out_path, out_fd = self._readonly_fd("unused-out.bin")
        try:
            rejected = self._spawn(b"{", stdout=out_fd, stderr=subprocess.PIPE)
        finally:
            self._close(out_fd)
        self.assertEqual(rejected.returncode, 2, rejected.stderr)
        self.assertEqual(rejected.stderr, _REJECT["invalid_intent"])
        self.assertEqual(out_path.read_bytes(), _SEED)
        self._assert_no_reclaim(rejected.stderr)

    def test_readonly_buffered_flush_is_ebadf(self) -> None:
        path, held = self._readonly_fd("flush.bin")
        self._close(held)
        raw = os.fdopen(os.open(path, os.O_RDONLY), "wb", buffering=0)
        buf = io.BufferedWriter(raw)
        try:
            self.assertEqual(buf.write(b"partial"), 7)
            with self.assertRaises(OSError) as caught:
                buf.flush()
            self.assertEqual(caught.exception.errno, errno.EBADF)
            self.assertEqual(path.read_bytes(), _SEED)
        finally:
            self._quiet_close(io.TextIOWrapper(buf, encoding="ascii"))

    def test_broken_pipe_exits_1_without_reclaim(self) -> None:
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            result = self._spawn(_MASS, stdout=write_fd, stderr=subprocess.PIPE)
        finally:
            self._close(write_fd)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, b"")
        self._assert_no_reclaim(result.stderr)

    def test_nonblocking_buffered_pipe_exits_1(self) -> None:
        try:
            read_fd, write_fd, filled = self._rejected_pipe()
        except OSError as exc:
            self.skipTest(f"measured: non-blocking pipe unavailable: {exc}")
        try:
            result = self._spawn(_MASS, stdout=write_fd, stderr=subprocess.PIPE)
        finally:
            self._close(read_fd, write_fd)
        self.assertEqual(result.returncode, 1, f"filled {filled} stderr {result.stderr!r}")
        self.assertEqual(result.stderr, b"")
        self._assert_no_reclaim(result.stderr)

    def test_raw_nonblocking_missing_count_returns_1(self) -> None:
        if self._enter_fd1_case("raw-nonblocking", "test_raw_nonblocking_missing_count_returns_1"):
            self._raw_nonblocking_missing_count_body()

    def _raw_nonblocking_missing_count_body(self) -> None:
        try:
            read_fd, write_fd, filled = self._rejected_pipe()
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
        stream = io.TextIOWrapper(raw, encoding="ascii", newline="\n")
        expected = self._spawn(_MASS, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._assert_success(expected, _MASS, {"mass_kg": "1540"})

        def scenario() -> None:
            err_path = self.dir / "raw-err.txt"
            err = self._writer(err_path)
            out_path = self.dir / "raw-ok.txt"
            try:
                self.assertNotEqual(stream.fileno(), 1)
                sys.stdin = self._reader(_MASS)
                sys.stdout = stream
                sys.stderr = err
                code = main(["--input", str(PILOT)])
                self.assertEqual(code, 1)
                self.assertIs(sys.stdout, stream)
                self.assertFalse(stream.closed)
                err.flush()
                self.assertEqual(err_path.read_bytes(), b"")
                good = self._writer(out_path)
                good_err = self._writer(self.dir / "raw-ok-err.txt")
                sys.stdin = self._reader(_MASS)
                sys.stdout = good
                sys.stderr = good_err
                again = main(["--input", str(PILOT)])
                self.assertEqual(again, 0)
                good.flush()
                good_err.flush()
                self.assertEqual(out_path.read_bytes(), expected.stdout)
                self.assertEqual((self.dir / "raw-ok-err.txt").read_bytes(), b"")
                good.close()
                good_err.close()
                err.close()
            finally:
                self._quiet_close(stream)

        try:
            self._guard_host(scenario)
        finally:
            self._quiet_close(stream)

    def test_host_streams_live_across_direct_calls(self) -> None:
        if self._enter_fd1_case("host-live", "test_host_streams_live_across_direct_calls"):
            self._host_streams_live_body()

    def _host_streams_live_body(self) -> None:
        expected = self._spawn(_MASS, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._assert_success(expected, _MASS, {"mass_kg": "1540"})
        ro_path, held = self._readonly_fd("life-out.bin")
        self._close(held)

        def scenario() -> None:
            opened: list = []
            failed = None
            try:
                first_out = self._writer(self.dir / "life-1.txt")
                first_err = self._writer(self.dir / "life-1-err.txt")
                opened.extend((first_out, first_err))
                sys.stdin = self._reader(_MASS)
                sys.stdout = first_out
                sys.stderr = first_err
                self.assertEqual(main(["--input", str(PILOT)]), 0)
                first_out.flush()
                first_err.flush()
                self.assertEqual((self.dir / "life-1.txt").read_bytes(), expected.stdout)
                self.assertEqual((self.dir / "life-1-err.txt").read_bytes(), b"")

                failed = self._readonly_text(ro_path)
                fail_err = self._writer(self.dir / "life-fail-err.txt")
                opened.extend((failed, fail_err))
                self.assertNotEqual(failed.fileno(), 1)
                self.assertNotEqual(fail_err.fileno(), 2)
                sys.stdin = self._reader(_MASS)
                sys.stdout = failed
                sys.stderr = fail_err
                self.assertEqual(main(["--input", str(PILOT)]), 1)
                self.assertIs(sys.stdout, failed)
                self.assertFalse(failed.closed)
                self.assertFalse(fail_err.closed)
                fail_err.flush()
                self.assertEqual((self.dir / "life-fail-err.txt").read_bytes(), b"")
                self._assert_no_reclaim((self.dir / "life-fail-err.txt").read_bytes())

                second_out = self._writer(self.dir / "life-2.txt")
                second_err = self._writer(self.dir / "life-2-err.txt")
                opened.extend((second_out, second_err))
                sys.stdin = self._reader(_MASS)
                sys.stdout = second_out
                sys.stderr = second_err
                self.assertEqual(main(["--input", str(PILOT)]), 0)
                second_out.flush()
                second_err.flush()
                self.assertEqual((self.dir / "life-2.txt").read_bytes(), expected.stdout)
                self.assertEqual((self.dir / "life-2-err.txt").read_bytes(), b"")
            finally:
                if failed is not None:
                    self._quiet_close(failed)
                for stream in opened:
                    if stream is failed or stream.closed:
                        continue
                    try:
                        stream.close()
                    except (OSError, ValueError):
                        self._quiet_close(stream)

        self._guard_host(scenario)
        self.assertEqual(ro_path.read_bytes(), _SEED)
