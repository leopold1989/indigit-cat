"""OS-backed streams for the proposal screen command.

The public pilot is the only study input. Captures stay in a new temporary
directory. Read-only files are opened O_RDONLY and inherited by a real
interpreter. Pipes are real OS pipes.

A StringIO passed straight into main keeps the characters main wrote, including
its ``\\n`` terminators. A real ``python -m`` text stream is the whole document
with this platform's one newline. HTML is raw UTF-8 and does not follow that
translation. This host is not a Windows measurement, and a Python object that
accepts the write is not another machine.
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
_EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
_HTML_SHA = "4640e8edd239437b1a7adec548707d95b97bab7f0f2805884856c9b2fafcc301"
# One digest per text translation. Callers select os.linesep; they do not accept either.
_JSON_SHA = {
    "\n": "3883218fee5b7974c7f2e07620db9181fa3692d4ca5cc3d68eddc7ac02a1c00b",
    "\r\n": "d620d38f4d8c4c96c3375579a8c57798c629e51ec3c0681f3dd6003d823f7216",
}
_REJECT_SHA = {
    "\n": "6a20923b01ad05bae74ede751ed642fd9540c0c909d4236bdfc88f95d43d1616",
    "\r\n": "8785d2409726017e580e025bc48650362f8f4acb6294d9bce7a8a113bd5456af",
}
_IO_SHA = {
    "\n": "f4e697304fd727b9b88540231497960d67d8c7e95a86ebedbffb985b7cdf4090",
    "\r\n": "3bb6d1ab97df4163f4f0dc8a189a9d0d52c9a13906e3570650623ab0b029f4f8",
}
_SENTINELS = ("sentinel_replaced_stdout", "sentinel_host_untouched", "sentinel_raise")


def sole_newline(blob):
    """Return the only newline sequence in blob, or raise.

    Uniform LF and uniform CRLF are both real text. A missing terminator, a
    bare CR, or a mixture is not a pass.
    """

    if not isinstance(blob, (bytes, bytearray)) or not blob:
        raise AssertionError("text bytes are empty")
    blob = bytes(blob)
    if blob.endswith(b"\r\n"):
        leftover = blob.replace(b"\r\n", b"")
        if b"\n" in leftover or b"\r" in leftover:
            raise AssertionError("mixed newlines")
        return b"\r\n"
    if b"\r" in blob:
        raise AssertionError("bare or mixed CR")
    if not blob.endswith(b"\n"):
        raise AssertionError("missing terminating newline")
    return b"\n"


def pipe_progress(count, filled):
    """Bytes accepted so far, or None when this write made no progress."""

    if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
        return None
    if not isinstance(filled, int) or isinstance(filled, bool) or filled < 0:
        return None
    return filled + count


def stdio_fingerprint():
    """Identity of this process's stdout and stderr.

    POSIX keeps the readlink target and inode. Windows uses the CRT OS handles.
    A zero inode, or the same inode on both streams, is recorded and is not the
    Windows proof. This does not dup2 onto descriptor 0, 1, or 2.
    """

    out = sys.stdout
    err = sys.stderr
    record = {
        "out_obj": out,
        "err_obj": err,
        "out_fd": 1,
        "err_fd": 2,
        "out_closed": bool(getattr(out, "closed", True)),
        "err_closed": bool(getattr(err, "closed", True)),
        "out_ino": os.fstat(1).st_ino,
        "err_ino": os.fstat(2).st_ino,
    }
    for key, stream in (("out_stream_fd", out), ("err_stream_fd", err)):
        try:
            record[key] = stream.fileno()
        except (OSError, ValueError, AttributeError):
            record[key] = None
    if os.name == "nt":
        import msvcrt

        record["kind"] = "windows-handle"
        record["out_handle"] = msvcrt.get_osfhandle(1)
        record["err_handle"] = msvcrt.get_osfhandle(2)
        record["out_link"] = None
        record["err_link"] = None
    else:
        record["kind"] = "posix-procfs"
        record["out_handle"] = None
        record["err_handle"] = None
        record["out_link"] = os.readlink("/proc/self/fd/1")
        record["err_link"] = os.readlink("/proc/self/fd/2")
    return record


def _valid_os_handle(value):
    return isinstance(value, int) and not isinstance(value, bool) and value not in (0, -1)


def fingerprints_match(before, after):
    if before.get("kind") != after.get("kind"):
        return False
    if before.get("out_obj") is not after.get("out_obj") or before.get("err_obj") is not after.get("err_obj"):
        return False
    if before.get("out_fd") != 1 or before.get("err_fd") != 2:
        return False
    if after.get("out_fd") != before.get("out_fd") or after.get("err_fd") != before.get("err_fd"):
        return False
    if before.get("out_stream_fd") != 1 or before.get("err_stream_fd") != 2:
        return False
    if after.get("out_stream_fd") != before.get("out_stream_fd") or after.get("err_stream_fd") != before.get("err_stream_fd"):
        return False
    if before.get("out_closed") or before.get("err_closed") or after.get("out_closed") or after.get("err_closed"):
        return False
    if before["kind"] == "posix-procfs":
        if not before.get("out_link") or not before.get("err_link"):
            return False
        return (
            before["out_link"] == after.get("out_link")
            and before["err_link"] == after.get("err_link")
            and before["out_ino"] == after.get("out_ino")
            and before["err_ino"] == after.get("err_ino")
        )
    if before["kind"] != "windows-handle":
        return False
    for key in ("out_handle", "err_handle"):
        if not _valid_os_handle(before.get(key)) or before.get(key) != after.get(key):
            return False
    return True


def assert_windows_inode_rule():
    """Equal zero inodes are not a Windows pass. A changed OS handle is."""

    sample = stdio_fingerprint()
    before = {
        "kind": "windows-handle",
        "out_obj": sample["out_obj"],
        "err_obj": sample["err_obj"],
        "out_fd": 1,
        "err_fd": 2,
        "out_stream_fd": 1,
        "err_stream_fd": 2,
        "out_closed": False,
        "err_closed": False,
        "out_ino": 0,
        "err_ino": 0,
        "out_handle": 0x110,
        "err_handle": 0x220,
        "out_link": None,
        "err_link": None,
    }
    if not fingerprints_match(before, dict(before)):
        raise AssertionError("g98-child-windows-handle-rejected")
    moved = dict(before)
    moved["out_handle"] = 0x330
    weak = before["out_ino"] == moved["out_ino"] == 0 and before["err_ino"] == moved["err_ino"] == 0
    if not weak or fingerprints_match(before, moved):
        raise AssertionError("g98-child-zero-inode-passed")
    same_ino = dict(before)
    same_ino["out_ino"] = 4
    same_ino["err_ino"] = 4
    moved_err = dict(same_ino)
    moved_err["err_handle"] = 0x440
    if same_ino["out_ino"] != moved_err["err_ino"] or fingerprints_match(same_ino, moved_err):
        raise AssertionError("g98-child-same-inode-passed")
    zero = dict(before)
    zero["out_handle"] = 0
    if fingerprints_match(zero, dict(zero)):
        raise AssertionError("g98-child-zero-handle-passed")


def release_private_stream(stream):
    """Close a private stream. Never dup2 or close host descriptors 0, 1, or 2."""

    try:
        fd = stream.fileno()
    except (OSError, ValueError, AttributeError):
        try:
            stream.close()
        except (OSError, ValueError, AttributeError):
            pass
        return
    if isinstance(fd, int) and fd < 3:
        return
    try:
        null = os.open(os.devnull, os.O_WRONLY)
    except OSError:
        return
    try:
        if isinstance(null, int) and null >= 3 and null != fd:
            try:
                os.dup2(null, fd)
            except OSError:
                pass
    finally:
        if isinstance(null, int) and null >= 3 and null != fd:
            try:
                os.close(null)
            except OSError:
                pass
    try:
        stream.close()
    except (OSError, ValueError):
        pass


def _close_fds(fds):
    for fd in fds:
        if isinstance(fd, int) and fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def sentinel_replaced_stdout():
    """One-shot child. Replaces only this process's descriptor 1.

    A failed assertion propagates as a non-zero exit and a traceback. The parent
    test process is not the process that calls dup2.
    """

    assert_windows_inode_rule()
    before = stdio_fingerprint()
    held = os.dup(1)
    read_fd, write_fd = os.pipe()
    try:
        if min(held, read_fd, write_fd) < 3:
            raise AssertionError("g98-child-stdio-collision")
        os.dup2(write_fd, 1)
        after = stdio_fingerprint()
        if fingerprints_match(before, after):
            raise AssertionError("g98-child-missed-replacement")
        if before["kind"] == "posix-procfs" and after["out_link"] == before["out_link"]:
            raise AssertionError("g98-child-link-unchanged")
        if before["kind"] == "windows-handle" and after["out_handle"] == before["out_handle"]:
            raise AssertionError("g98-child-handle-unchanged")
        token = b"rd72-g98-sentinel\n"
        written = os.write(1, token)
        if written != len(token):
            raise AssertionError("g98-child-sentinel-short-write")
        got = b""
        while len(got) < len(token):
            piece = os.read(read_fd, len(token) - len(got))
            if not piece:
                break
            got += piece
        if got != token:
            raise AssertionError("g98-child-sentinel-mismatch")
        now = stdio_fingerprint()
        if before["kind"] == "posix-procfs" and now["err_link"] != before["err_link"]:
            raise AssertionError("g98-child-stderr-replaced")
        if before["kind"] == "windows-handle" and now["err_handle"] != before["err_handle"]:
            raise AssertionError("g98-child-stderr-replaced")
        os.fstat(2)
        if sys.stderr.closed or sys.stderr.fileno() != 2:
            raise AssertionError("g98-child-stderr-unusable")
        os.write(2, b"replaced-stdout-detected\n")
        return 0
    finally:
        _close_fds((read_fd, write_fd, held))


def sentinel_host_untouched():
    """Closing a private stream must not replace this process's stdio."""

    before = stdio_fingerprint()
    release_private_stream(sys.stdout)
    release_private_stream(sys.stderr)
    read_fd, write_fd = os.pipe()
    private = os.fdopen(write_fd, "wb", buffering=0)
    try:
        if private.fileno() < 3:
            raise AssertionError("g98-child-private-collided")
        release_private_stream(private)
        after = stdio_fingerprint()
        if not fingerprints_match(before, after):
            raise AssertionError("g98-child-host-remapped")
        os.fstat(1)
        os.fstat(2)
        if sys.stdout.closed or sys.stderr.closed:
            raise AssertionError("g98-child-host-closed")
        if sys.stdout.fileno() != 1 or sys.stderr.fileno() != 2:
            raise AssertionError("g98-child-fd-moved")
        os.write(2, b"host-descriptors-kept\n")
        return 0
    finally:
        _close_fds((read_fd,))


def sentinel_raise():
    raise AssertionError("g98-child-assertion-failed")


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
        if len(self.writes) > 4:
            raise RuntimeError("busy write")
        if self.mode == "raise":
            raise OSError("write failed")
        if self.mode == "none":
            return None
        if self.mode == "short":
            return 0
        if self.mode == "partial":
            return 1 if len(data) > 1 else 0
        if self.mode == "bool":
            return True
        if self.mode == "float":
            return float(len(data))
        if self.mode == "over":
            return len(data) + 1
        if self.mode == "neg":
            return -1
        if self.mode == "text":
            return "bad"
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
        _close_fds(fds)

    def _readonly_fd(self, name):
        path = self.dir / name
        path.write_bytes(_SEED)
        os.chmod(path, stat.S_IREAD)
        self.readonly.append(path)
        return path, os.open(path, os.O_RDONLY)

    def _quiet_close(self, stream):
        release_private_stream(stream)

    def _assert_no_reclaim(self, blob):
        for token in _RECLAIM:
            self.assertNotIn(token, blob)

    def _output_io(self, blob):
        self._assert_no_reclaim(blob)
        self.assertTrue(blob)
        self.assertIn(sole_newline(blob), (b"\n", b"\r\n"))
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
        self.assertIn(sole_newline(blob), (b"\n", b"\r\n"))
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

    def _stringio(self, args):
        out, err = io.StringIO(), io.StringIO()
        code = self._direct(args, out, err)
        return code, out.getvalue(), err.getvalue()

    def _logical_success(self):
        code, out, err = self._stringio(_VALID)
        self.assertEqual((code, err), (0, ""))
        self._assert_stringio_text(out)
        return out

    def _logical_rejection(self):
        code, out, err = self._stringio(_INVALID)
        self.assertEqual((code, out), (2, ""))
        self._assert_stringio_text(err)
        self._rejection(err.encode("ascii"))
        return err

    def _logical_output_io(self):
        err = io.StringIO()
        code = self._direct(_VALID, _Count("none"), err)
        self.assertEqual(code, 1)
        text = err.getvalue()
        self._assert_stringio_text(text)
        self._output_io(text.encode("ascii"))
        return text

    def _assert_stringio_text(self, logical):
        self.assertIsInstance(logical, str)
        self.assertTrue(logical.isascii())
        self.assertNotIn("\r", logical)
        self.assertTrue(logical.endswith("\n"))
        self.assertNotEqual(logical.encode("ascii"), logical.replace("\n", "\r\n").encode("ascii"))

    def _platform_ending(self):
        ending = os.linesep.encode("ascii")
        self.assertIn(ending, (b"\n", b"\r\n"))
        return ending

    def _platform_bytes(self, logical):
        self._assert_stringio_text(logical)
        if self._platform_ending() == b"\n":
            return logical.encode("ascii")
        return logical.replace("\n", "\r\n").encode("ascii")

    def _foreign_bytes(self, logical):
        self._assert_stringio_text(logical)
        if os.linesep == "\n":
            return logical.replace("\n", "\r\n").encode("ascii")
        return logical.encode("ascii")

    def _assert_platform_text(self, blob, logical):
        expected = self._platform_bytes(logical)
        foreign = self._foreign_bytes(logical)
        self.assertEqual(blob, expected)
        self.assertNotEqual(blob, foreign)
        self.assertEqual(sole_newline(blob), self._platform_ending())
        self.assertNotEqual(hashlib.sha256(blob).hexdigest(), hashlib.sha256(foreign).hexdigest())

    def _assert_empty_bytes(self, blob):
        self.assertEqual(blob, b"")
        self.assertEqual(hashlib.sha256(blob).hexdigest(), _EMPTY_SHA)

    def _assert_command_streams(self, stdout, stderr, logical_out, logical_err):
        # An empty error stream is still compared. It does not waive stdout.
        if logical_err == "":
            self._assert_empty_bytes(stderr)
        else:
            self._assert_platform_text(stderr, logical_err)
        if logical_out == "":
            self._assert_empty_bytes(stdout)
        else:
            self._assert_platform_text(stdout, logical_out)

    def _assert_locked_digest(self, blob, table):
        self.assertEqual(set(table), {"\n", "\r\n"})
        self.assertIn(os.linesep, table)
        chosen = table[os.linesep]
        foreign = table["\r\n" if os.linesep == "\n" else "\n"]
        self.assertNotEqual(chosen, foreign)
        digest = hashlib.sha256(blob).hexdigest()
        self.assertEqual(digest, chosen)
        self.assertNotEqual(digest, foreign)

    def _assert_html_bytes(self, blob):
        expected = render_html(self.snapshot).encode("utf-8")
        self.assertEqual(blob, expected)
        self.assertTrue(blob.startswith(b"<!doctype html>\n"))
        self.assertTrue(blob.endswith(b"\n"))
        self.assertNotIn(b"\r", blob)
        self.assertEqual(hashlib.sha256(blob).hexdigest(), _HTML_SHA)
        translated = blob.replace(b"\n", b"\r\n")
        self.assertNotEqual(blob, translated)
        self.assertNotEqual(hashlib.sha256(translated).hexdigest(), _HTML_SHA)

    def _fd_identity(self):
        found = stdio_fingerprint()
        shared = (
            found["kind"],
            found["out_obj"],
            found["err_obj"],
            found["out_fd"],
            found["err_fd"],
            found["out_stream_fd"],
            found["err_stream_fd"],
            found["out_closed"],
            found["err_closed"],
        )
        if found["kind"] == "posix-procfs":
            return shared + (found["out_link"], found["err_link"], found["out_ino"], found["err_ino"])
        return shared + (found["out_handle"], found["err_handle"])

    def _assert_host_usable(self):
        self.assertFalse(sys.stdout.closed)
        self.assertFalse(sys.stderr.closed)
        self.assertEqual(sys.stdout.fileno(), 1)
        self.assertEqual(sys.stderr.fileno(), 2)
        os.fstat(1)
        os.fstat(2)

    def _child(self, name):
        self.assertIn(name, _SENTINELS)
        script = (
            "import tests.design_study.test_rd72_screen_streams as streams\n"
            f"raise SystemExit(streams.{name}())\n"
        )
        env = os.environ.copy()
        previous = env.get("PYTHONPATH")
        env["PYTHONPATH"] = str(ROOT) if not previous else str(ROOT) + os.pathsep + previous
        return subprocess.run(
            [sys.executable, "-W", "error::ResourceWarning", "-B", "-c", script],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
            check=False,
        )

    def test_subprocess_success_matches_on_both_streams(self):
        logical = self._logical_success()
        json_run = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        html_args = [*_VALID, "--format", "html"]
        html_run = self._spawn(html_args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        again = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(json_run.returncode, 0)
        self._assert_command_streams(json_run.stdout, json_run.stderr, logical, "")
        self._assert_locked_digest(json_run.stdout, _JSON_SHA)
        self.assertEqual(hashlib.sha256(self._foreign_bytes(logical)).hexdigest(), _JSON_SHA["\r\n" if os.linesep == "\n" else "\n"])
        self.assertEqual(again.stdout, json_run.stdout)
        self._assert_empty_bytes(again.stderr)
        body = json.loads(json_run.stdout.decode("ascii"))
        self.assertEqual(body["original_study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(body["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(body["scientific_validation"], "unvalidated")
        self.assertEqual(html_run.returncode, 0)
        self._assert_empty_bytes(html_run.stderr)
        self._assert_html_bytes(html_run.stdout)

    def test_normal_rejection_stays_exit_2_on_both_streams(self):
        logical_err = self._logical_rejection()
        result = self._spawn(_INVALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 2)
        self._assert_command_streams(result.stdout, result.stderr, "", logical_err)
        self._assert_locked_digest(result.stderr, _REJECT_SHA)
        self._rejection(result.stderr)

    def test_readonly_files_and_exit_codes(self):
        logical_io = self._logical_output_io()
        logical_reject = self._logical_rejection()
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
                    self._assert_platform_text(result.stderr, logical_reject)
                    self._assert_locked_digest(result.stderr, _REJECT_SHA)
                elif stdout_ro and not stderr_ro:
                    self.assertEqual(result.returncode, 1)
                    self._output_io(result.stderr)
                    self._assert_platform_text(result.stderr, logical_io)
                    self._assert_locked_digest(result.stderr, _IO_SHA)
                else:
                    self.assertEqual(result.returncode, 1)
                    if not stdout_ro:
                        self._assert_empty_bytes(result.stdout)
                        self._assert_no_reclaim(result.stdout)
                    if not stderr_ro:
                        self._assert_no_reclaim(result.stderr)

    def test_unused_readonly_stderr_keeps_success(self):
        logical = self._logical_success()
        err_path, err_fd = self._readonly_fd("unused-err.bin")
        try:
            result = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=err_fd)
        finally:
            self._close(err_fd)
        self.assertEqual(result.returncode, 0)
        self.assertIsNone(result.stderr)
        self.assertEqual(err_path.read_bytes(), _SEED)
        self._assert_platform_text(result.stdout, logical)
        self._assert_locked_digest(result.stdout, _JSON_SHA)
        body = json.loads(result.stdout.decode("ascii"))
        self.assertEqual(body["original_study_identity"], EXPECTED_IDENTITY)
        self._assert_no_reclaim(result.stdout)

    def test_closed_pipes(self):
        logical_io = self._logical_output_io()
        logical_reject = self._logical_rejection()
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
                self._assert_platform_text(result.stderr, logical_io)
                self._assert_locked_digest(result.stderr, _IO_SHA)

        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            rejected = self._spawn(_INVALID, stdout=subprocess.PIPE, stderr=write_fd)
        finally:
            self._close(write_fd)
        self.assertEqual(rejected.returncode, 1)
        self._assert_empty_bytes(rejected.stdout)

        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            kept = self._spawn(_INVALID, stdout=write_fd, stderr=subprocess.PIPE)
        finally:
            self._close(write_fd)
        self.assertEqual(kept.returncode, 2)
        self._rejection(kept.stderr)
        self._assert_platform_text(kept.stderr, logical_reject)
        self._assert_locked_digest(kept.stderr, _REJECT_SHA)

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
        self._assert_stringio_text(caught.getvalue())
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
                self._assert_stringio_text(caught.getvalue())
                self.assertFalse(wrapper.closed)
            finally:
                self._quiet_close(wrapper)
        self.assertEqual(self._fd_identity(), before)
        self.assertFalse(host_out.closed)
        self.assertFalse(host_err.closed)
        self._assert_host_usable()

    def test_direct_invalid_readonly_stderr_returns_1_and_stays_open(self):
        before = self._fd_identity()
        host_err = sys.stderr
        logical_reject = self._logical_rejection()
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
            self.assertEqual(good_err.getvalue(), logical_reject)
            self._assert_stringio_text(good_err.getvalue())
            self._rejection(good_err.getvalue().encode("ascii"))
            self.assertFalse(good.closed)
            self.assertFalse(good_err.closed)
        finally:
            self._quiet_close(err)
        self.assertEqual(self._fd_identity(), before)
        self.assertFalse(sys.stdout.closed)
        self.assertFalse(sys.stderr.closed)
        self._assert_host_usable()

    def test_direct_failure_then_success_keeps_descriptors(self):
        before = self._fd_identity()
        logical = self._logical_success()
        expected = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(expected.returncode, 0)
        self._assert_platform_text(expected.stdout, logical)
        self._assert_empty_bytes(expected.stderr)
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
                self._assert_stringio_text(err.getvalue())
                err2 = io.StringIO()
                self.assertEqual(self._direct(_VALID, good, err2), 0)
                good.flush()
                self.assertEqual(err2.getvalue(), "")
            finally:
                good.close()
            # newline="\\n" keeps the StringIO characters. The subprocess uses the platform newline.
            self.assertEqual(out_path.read_bytes(), logical.encode("ascii"))
            self.assertNotEqual(out_path.read_bytes(), logical.replace("\n", "\r\n").encode("ascii"))
            if os.linesep == "\n":
                self.assertEqual(out_path.read_bytes(), expected.stdout)
            else:
                self.assertNotEqual(out_path.read_bytes(), expected.stdout)
        finally:
            self._quiet_close(failed)
        self.assertEqual(self._fd_identity(), before)
        self._assert_host_usable()

    def test_custom_count_behavior_and_real_nonblocking_pipe(self):
        # A text or buffer count other than the exact character or byte length is a failed delivery.
        # The same triggers as the prior observation now reject. One write, then a later normal call.
        before = self._fd_identity()
        host_out, host_err = sys.stdout, sys.stderr
        logical = self._logical_success()
        logical_reject = self._logical_rejection()
        json_run = self._spawn(_VALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        html_args = [*_VALID, "--format", "html"]
        html_run = self._spawn(html_args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        rejection_run = self._spawn(_INVALID, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(json_run.returncode, 0)
        self.assertEqual(html_run.returncode, 0)
        self.assertEqual(rejection_run.returncode, 2)
        self._assert_command_streams(json_run.stdout, json_run.stderr, logical, "")
        self._assert_html_bytes(html_run.stdout)
        self._assert_empty_bytes(html_run.stderr)
        self._assert_command_streams(rejection_run.stdout, rejection_run.stderr, "", logical_reject)

        observed = {}
        for fmt in ("json", "html"):
            for mode in ("none", "short", "partial", "flush", "raise", "full"):
                sink = _Count(mode)
                err = io.StringIO()
                args = _VALID if fmt == "json" else html_args
                code = self._direct(args, sink, err)
                observed[(fmt, mode)] = (code, sink.closed, err.getvalue(), list(sink.writes))
                self.assertFalse(sink.closed)
        for mode in ("none", "short", "partial"):
            for fmt in ("json", "html"):
                code, closed, err, writes = observed[(fmt, mode)]
                self.assertEqual(code, 1, (fmt, mode))
                self.assertFalse(closed)
                self.assertEqual(len(writes), 1, (fmt, mode))
                self._output_io(err.encode("ascii"))
                self._assert_stringio_text(err)
        for mode in ("flush", "raise"):
            for fmt in ("json", "html"):
                code, closed, err, writes = observed[(fmt, mode)]
                self.assertEqual(code, 1, (fmt, mode))
                self.assertFalse(closed)
                self.assertEqual(len(writes), 1, (fmt, mode))
                self._output_io(err.encode("ascii"))
                self._assert_stringio_text(err)
        self.assertEqual(observed[("json", "full")][0], 0)
        self.assertEqual(observed[("json", "full")][3], [logical])
        self.assertEqual(len(logical), len(observed[("json", "full")][3][0]))
        self.assertTrue(logical.endswith("\n"))
        self.assertNotIn("\r", logical)
        self.assertEqual(observed[("json", "full")][2], "")
        self.assertEqual(observed[("html", "full")][0], 0)
        self.assertEqual(observed[("html", "full")][3], [html_run.stdout])
        self.assertEqual(observed[("html", "full")][2], "")

        for mode in ("bool", "float", "over", "neg", "text"):
            for fmt in ("json", "html"):
                sink = _Count(mode)
                err = io.StringIO()
                args = _VALID if fmt == "json" else html_args
                with self.subTest(fmt=fmt, mode=mode):
                    self.assertEqual(self._direct(args, sink, err), 1)
                    self.assertFalse(sink.closed)
                    self.assertEqual(len(sink.writes), 1)
                    self._output_io(err.getvalue().encode("ascii"))
                    self._assert_stringio_text(err.getvalue())

        bare = io.StringIO()
        bare_err = io.StringIO()
        self.assertEqual(self._direct(html_args, bare, bare_err), 1)
        self._output_io(bare_err.getvalue().encode("ascii"))
        self._assert_stringio_text(bare_err.getvalue())
        self.assertFalse(bare.closed)
        self.assertNotIn("AttributeError", bare_err.getvalue())

        for mode in ("none", "short", "partial", "bool", "float", "over", "neg", "text"):
            sink = _Count(mode)
            out = io.StringIO()
            with self.subTest(stream="stderr", mode=mode):
                self.assertEqual(self._direct(_INVALID, out, sink), 1)
                self.assertEqual(out.getvalue(), "")
                self.assertFalse(sink.closed)
                self.assertEqual(len(sink.writes), 1)
        counted = _Count("full")
        self.assertEqual(self._direct(_INVALID, io.StringIO(), counted), 2)
        self.assertEqual(counted.writes, [logical_reject])
        self.assertTrue(logical_reject.endswith("\n"))
        self.assertNotIn("\r", logical_reject)
        self.assertFalse(counted.closed)

        for mode in ("none", "short"):
            with self.subTest(both=mode):
                out, err = _Count(mode), _Count(mode)
                self.assertEqual(self._direct(_VALID, out, err), 1)
                self.assertEqual(len(out.writes), 1)
                self.assertEqual(len(err.writes), 1)
                self.assertFalse(out.closed)
                self.assertFalse(err.closed)

        closed_out = io.StringIO()
        closed_out.close()
        closed_err = io.StringIO()
        self.assertEqual(self._direct(_VALID, closed_out, closed_err), 1)
        self._output_io(closed_err.getvalue().encode("ascii"))
        self._assert_stringio_text(closed_err.getvalue())
        self.assertTrue(closed_out.closed)
        closed_diag = io.StringIO()
        closed_diag.close()
        left = io.StringIO()
        self.assertEqual(self._direct(_INVALID, left, closed_diag), 1)
        self.assertEqual(left.getvalue(), "")
        self.assertTrue(closed_diag.closed)

        class _EncodeFail:
            def __init__(self):
                self.closed = False
                self.writes = 0

            def write(self, data):
                self.writes += 1
                raise UnicodeEncodeError("ascii", "\u2603", 0, 1, "ordinal not in range")

            def flush(self):
                raise AssertionError("flush after encoding failure")

        encoded = _EncodeFail()
        encode_err = io.StringIO()
        self.assertEqual(self._direct(_VALID, encoded, encode_err), 1)
        self.assertEqual(encoded.writes, 1)
        self.assertFalse(encoded.closed)
        self._output_io(encode_err.getvalue().encode("ascii"))
        self._assert_stringio_text(encode_err.getvalue())
        self.assertNotIn("ordinal", encode_err.getvalue())

        missing_err = io.StringIO()
        self.assertEqual(self._direct(_VALID, None, missing_err), 1)
        self._output_io(missing_err.getvalue().encode("ascii"))
        self._assert_stringio_text(missing_err.getvalue())
        self.assertEqual(self._direct(_INVALID, io.StringIO(), None), 1)
        self.assertEqual(self._direct(_VALID, None, None), 1)

        recovered_out, recovered_err = io.StringIO(), io.StringIO()
        self.assertEqual(self._direct(_VALID, recovered_out, recovered_err), 0)
        self.assertEqual(recovered_out.getvalue(), logical)
        self.assertNotEqual(recovered_out.getvalue().encode("ascii"), logical.replace("\n", "\r\n").encode("ascii"))
        self._assert_platform_text(json_run.stdout, recovered_out.getvalue())
        self.assertEqual(recovered_err.getvalue(), "")
        self._assert_empty_bytes(json_run.stderr)
        again_out, again_err = io.StringIO(), io.StringIO()
        self.assertEqual(self._direct(_INVALID, again_out, again_err), 2)
        self.assertEqual(again_out.getvalue(), "")
        self.assertEqual(again_err.getvalue(), logical_reject)
        self._assert_platform_text(rejection_run.stderr, again_err.getvalue())
        self._assert_empty_bytes(rejection_run.stdout)
        html_buffer = io.BytesIO()
        html_wrapper = io.TextIOWrapper(html_buffer, encoding="utf-8", newline="\n")
        html_err = io.StringIO()
        try:
            self.assertEqual(self._direct(html_args, html_wrapper, html_err), 0)
            self.assertEqual(html_err.getvalue(), "")
            html_wrapper.flush()
            self.assertEqual(html_buffer.getvalue(), html_run.stdout)
            self._assert_html_bytes(html_buffer.getvalue())
        finally:
            self._quiet_close(html_wrapper)
        self.assertIs(sys.stdout, host_out)
        self.assertIs(sys.stderr, host_err)
        self.assertFalse(host_out.closed)
        self.assertFalse(host_err.closed)
        self.assertEqual(self._fd_identity(), before)
        self._assert_host_usable()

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
            isinstance(measured, int) and not isinstance(measured, bool) and measured < len(sample)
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
        self._assert_platform_text(result.stderr, self._logical_output_io())

    def test_pipe_write_without_progress_stops(self):
        self.assertIsNone(pipe_progress(0, 10))
        self.assertIsNone(pipe_progress(None, 10))
        self.assertIsNone(pipe_progress(True, 10))
        self.assertEqual(pipe_progress(4, 10), 14)
        calls = {"n": 0}

        def stall(_fd, _chunk):
            calls["n"] += 1
            if calls["n"] > 3:
                raise AssertionError("pipe fill spun after a zero write")
            return 0

        filled = 0
        while filled < 8 * 1024 * 1024 and calls["n"] < 3:
            updated = pipe_progress(stall(0, b"x"), filled)
            if updated is None:
                break
            filled = updated
        self.assertEqual(calls["n"], 1)
        self.assertEqual(filled, 0)

    def test_foreign_platform_bytes_and_replaced_handles_fail(self):
        logical = self._logical_success()
        logical_reject = self._logical_rejection()
        logical_io = self._logical_output_io()
        native = self._platform_bytes(logical)
        foreign = self._foreign_bytes(logical)
        self.assertNotEqual(native, foreign)
        self.assertEqual(sole_newline(native), self._platform_ending())
        self.assertNotEqual(sole_newline(foreign), self._platform_ending())
        self.assertIn(sole_newline(foreign), (b"\n", b"\r\n"))
        with self.assertRaises(AssertionError):
            self._assert_platform_text(foreign, logical)
        mixed = native.replace(b"\n", b"\r\n", 1) if os.linesep == "\n" else native.replace(b"\r\n", b"\n", 1)
        with self.assertRaises(AssertionError):
            sole_newline(mixed)
        with self.assertRaises(AssertionError):
            self._assert_platform_text(mixed, logical)
        dropped = native[: -len(self._platform_ending())]
        with self.assertRaises(AssertionError):
            sole_newline(dropped)
        with self.assertRaises(AssertionError):
            self._assert_platform_text(dropped, logical)
        stripped = native.replace(b"\r\n", b"").replace(b"\n", b"")
        with self.assertRaises(AssertionError):
            sole_newline(stripped)
        pair = {
            hashlib.sha256(logical.encode("ascii")).hexdigest(),
            hashlib.sha256(logical.replace("\n", "\r\n").encode("ascii")).hexdigest(),
        }
        self.assertEqual(pair, set(_JSON_SHA.values()))
        self.assertIn(hashlib.sha256(foreign).hexdigest(), pair)
        self._assert_locked_digest(native, _JSON_SHA)
        with self.assertRaises(AssertionError):
            self._assert_locked_digest(foreign, _JSON_SHA)
        with self.assertRaises(AssertionError):
            self._assert_command_streams(foreign, b"", logical, "")
        self._assert_locked_digest(self._platform_bytes(logical_reject), _REJECT_SHA)
        self._assert_locked_digest(self._platform_bytes(logical_io), _IO_SHA)
        with self.assertRaises(AssertionError):
            self._assert_locked_digest(self._foreign_bytes(logical_reject), _REJECT_SHA)
        with self.assertRaises(AssertionError):
            self._assert_locked_digest(self._foreign_bytes(logical_io), _IO_SHA)

        before = self._fd_identity()
        detected = self._child("sentinel_replaced_stdout")
        self.assertEqual(detected.returncode, 0, detected.stderr.decode("utf-8", "replace"))
        self.assertIn(b"replaced-stdout-detected", detected.stderr)
        self.assertNotIn(b"rd72-g98-sentinel", detected.stdout)
        kept = self._child("sentinel_host_untouched")
        self.assertEqual(kept.returncode, 0, kept.stderr.decode("utf-8", "replace"))
        self.assertIn(b"host-descriptors-kept", kept.stderr)
        blown = self._child("sentinel_raise")
        self.assertNotEqual(blown.returncode, 0)
        self.assertIn(b"AssertionError", blown.stderr)
        self.assertIn(b"g98-child-assertion-failed", blown.stderr)
        self.assertEqual(self._fd_identity(), before)
        self._assert_host_usable()

    def test_windows_zero_inodes_are_not_identity(self):
        assert_windows_inode_rule()
        sample = stdio_fingerprint()
        self.assertEqual(sample["out_stream_fd"], 1)
        self.assertEqual(sample["err_stream_fd"], 2)
        if sample["kind"] == "posix-procfs":
            self.assertTrue(sample["out_link"])
            self.assertTrue(sample["err_link"])
            self.assertNotIn("windows-handle", sample["kind"])
        else:
            self.assertTrue(_valid_os_handle(sample["out_handle"]))
            self.assertTrue(_valid_os_handle(sample["err_handle"]))
            self.assertIsNone(sample["out_link"])
            self.assertIsNone(sample["err_link"])

    def _filled_pipe(self):
        read_fd, write_fd = os.pipe()
        try:
            os.set_blocking(write_fd, False)
            if os.get_blocking(write_fd):
                raise OSError("handle stayed blocking")
            filled = 0
            chunk = b"x" * 65536
            limit = 8 * 1024 * 1024
            while filled < limit:
                try:
                    count = os.write(write_fd, chunk)
                except BlockingIOError:
                    count = 0
                updated = pipe_progress(count, filled)
                if updated is None:
                    if filled <= 0:
                        raise OSError("pipe write made no progress")
                    return read_fd, write_fd, filled
                filled = updated
            raise OSError(f"accepted {filled} bytes without blocking")
        except Exception:
            self._close(read_fd, write_fd)
            raise


if __name__ == "__main__":
    unittest.main()
