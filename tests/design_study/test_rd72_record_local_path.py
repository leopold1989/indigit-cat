"""One non-following lstat per evidence-path component, with live rechecks.

Real filesystem checks, real symlink checks, and in-memory stand-ins are
separate. A missing symlink privilege records NOT_RUN for the real symlink
sub-item only. It does not skip the module, and it is not a Windows result.
"""

import errno
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.record_io import artifact_bytes, local_path

# Same absence set as Path.exists / Path.is_symlink, and as local_path.
_ABSENCE_ERRNOS = (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP)
_ABSENCE_WINERRORS = (21, 123, 1921)
# CreateSymbolicLinkW: ERROR_PRIVILEGE_NOT_HELD. Other Windows errors stay failures.
_SYMLINK_PRIVILEGE_WINERROR = 1314
# Host pathlib ValueError texts. The control on this interpreter selects one.
# POSIX CPython: "embedded null byte". Windows 3.12.6: "stat: embedded null character in path".
_NUL_MESSAGES = frozenset({
    "embedded null byte",
    "stat: embedded null character in path",
})
_LINK_REASON = "links/reparse points are not local evidence"


class RealSymlinkNotRun(Exception):
    """The process cannot create a symlink. The real symlink sub-item is NOT_RUN."""

    def __init__(self, error: OSError) -> None:
        self.errno = error.errno
        self.winerror = getattr(error, "winerror", None)
        super().__init__(
            "NOT_RUN real symlink capability: "
            f"errno={self.errno} winerror={self.winerror}"
        )


def _missing_symlink_privilege(error: OSError) -> bool:
    winerror = getattr(error, "winerror", None)
    if winerror == _SYMLINK_PRIVILEGE_WINERROR:
        return True
    if winerror is not None:
        return False
    return error.errno in (errno.EPERM, errno.EACCES)


def _symlink(link: Path, target) -> None:
    try:
        link.symlink_to(target)
    except OSError as error:
        if _missing_symlink_privilege(error):
            raise RealSymlinkNotRun(error) from error
        raise


class RecordLocalPathTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="rd72-g151-")
        self.addCleanup(temporary.cleanup)
        self.sandbox = Path(temporary.name)
        self.root = self.sandbox / "study"
        self.outside = self.sandbox / "outside"
        (self.root / "sub" / "nested").mkdir(parents=True)
        self.outside.mkdir()
        self.note = self.root / "sub" / "nested" / "note.txt"
        self.note.write_bytes(b"AAAA")
        (self.root / "sub" / "leaf.txt").write_bytes(b"leaf")
        (self.root / "file-parent").write_bytes(b"not-a-directory")
        (self.outside / "target.txt").write_bytes(b"outside-bytes")

    def _host_lstat(self, candidate: Path) -> OSError:
        try:
            candidate.lstat()
        except OSError as error:
            return error
        self.fail(f"lstat succeeded for {candidate}")

    def _assert_absence_component(self, relative: str, candidate: Path) -> None:
        error = self._host_lstat(candidate)
        absent = (
            error.errno in _ABSENCE_ERRNOS
            or getattr(error, "winerror", None) in _ABSENCE_WINERRORS
        )
        self.assertTrue(absent, repr(error))
        again = self._host_lstat(candidate)
        self.assertEqual(type(again), type(error))
        self.assertEqual(again.errno, error.errno)
        self.assertEqual(getattr(again, "winerror", None), getattr(error, "winerror", None))
        found = local_path(self.root, relative)
        self.assertEqual(found, candidate)
        self.assertFalse(found.exists())

    def test_real_chain_returns_the_file_without_exists_or_is_symlink(self) -> None:
        relative = "sub/nested/note.txt"
        seen: list[Path] = []
        real_lstat = Path.lstat

        def counting_lstat(path: Path):
            seen.append(path)
            return real_lstat(path)

        with (patch.object(Path, "exists", side_effect=AssertionError("exists")),
              patch.object(Path, "is_symlink", side_effect=AssertionError("is_symlink")),
              patch.object(Path, "lstat", counting_lstat)):
            found = local_path(self.root, relative)
            again = local_path(self.root, relative)
        self.assertEqual(found, self.note)
        self.assertEqual(again, self.note)
        self.assertEqual(seen, [self.root / "sub", self.root / "sub" / "nested", self.note] * 2)
        artifact, data = artifact_bytes(self.root, relative, 16)
        self.assertEqual(data, b"AAAA")
        self.assertEqual(artifact.path, relative)
        self.assertEqual(artifact.size_bytes, 4)
        self.assertEqual(artifact.sha256, hashlib.sha256(b"AAAA").hexdigest())

    def test_missing_final_and_middle_components_return_the_new_path(self) -> None:
        final = self.root / "sub" / "nested" / "absent.txt"
        middle = self.root / "sub" / "absent" / "leaf.txt"
        self._assert_absence_component("sub/nested/absent.txt", final)
        self._assert_absence_component("sub/absent/leaf.txt", middle)
        final_error = self._host_lstat(final)
        middle_error = self._host_lstat(middle)
        self.assertIsInstance(final_error, FileNotFoundError)
        self.assertIsInstance(middle_error, FileNotFoundError)
        self.assertEqual(final_error.errno, errno.ENOENT)
        self.assertEqual(middle_error.errno, errno.ENOENT)

    def test_repeated_separators_keep_the_collapsed_path(self) -> None:
        self.assertEqual(local_path(self.root, "sub//nested/note.txt"), self.note)
        self.assertEqual(local_path(self.root, "sub///nested///note.txt"), self.note)
        self.assertEqual(local_path(self.root, "sub/nested/"), self.note.parent)
        self.assertEqual(local_path(self.root, "sub/nested//"), self.note.parent)

    def test_parent_regular_file_is_returned_and_is_not_a_link_error(self) -> None:
        candidate = self.root / "file-parent" / "child.txt"
        error = self._host_lstat(candidate)
        self.assertIsInstance(error, (FileNotFoundError, NotADirectoryError))
        self.assertIn(error.errno, (errno.ENOENT, errno.ENOTDIR))
        again = self._host_lstat(candidate)
        self.assertEqual(type(again), type(error))
        self.assertEqual(again.errno, error.errno)
        self.assertEqual(getattr(again, "winerror", None), getattr(error, "winerror", None))
        found = local_path(self.root, "file-parent/child.txt")
        self.assertEqual(found, candidate)
        self.assertTrue((self.root / "file-parent").is_file())
        self.assertFalse(found.exists())
        self.assertNotIsInstance(error, StudyError)

    def _probe_symlink_capability(self) -> None:
        probe = self.sandbox / "symlink-capability"
        _symlink(probe, "missing-target")
        if not probe.is_symlink():
            raise AssertionError("symlink capability probe did not create a symlink")
        probe.unlink()

    def _assert_real_symlink_rejections(self) -> None:
        (self.root / "broken").symlink_to("missing-target")
        (self.root / "outside-link").symlink_to(self.outside / "target.txt")
        (self.root / "sub" / "inner-link").symlink_to("leaf.txt")
        (self.root / "sub" / "mid-link").symlink_to(self.outside / "target.txt")
        relatives = (
            "broken",
            "broken/leaf.txt",
            "outside-link",
            "sub/inner-link",
            "sub/mid-link/leaf.txt",
        )
        for relative in relatives:
            with self.subTest(relative=relative):
                with self.assertRaises(StudyError) as caught:
                    local_path(self.root, relative)
                self.assertEqual(
                    (caught.exception.code, caught.exception.path, caught.exception.reason),
                    (ErrorCode.INPUT, relative, _LINK_REASON),
                )
                self.assertNotIsInstance(caught.exception, RuntimeError)
        self.assertEqual((self.outside / "target.txt").read_bytes(), b"outside-bytes")

        self.note.unlink()
        self.note.symlink_to(self.outside / "target.txt")
        with self.assertRaises(StudyError) as caught:
            local_path(self.root, "sub/nested/note.txt")
        self.assertEqual(
            (caught.exception.code, caught.exception.path, caught.exception.reason),
            (ErrorCode.INPUT, "sub/nested/note.txt", _LINK_REASON),
        )

    def test_real_symlink_rejections_when_the_process_can_create_them(self) -> None:
        try:
            self._probe_symlink_capability()
        except RealSymlinkNotRun as marker:
            self.skipTest(str(marker))
        self._assert_real_symlink_rejections()

    def test_illegal_and_empty_relatives_do_not_query_metadata(self) -> None:
        relatives = ("", ".", "..", "sub/../nested/note.txt", "sub/./note.txt", "sub\\note.txt",
                     "/tmp/not-ours", "C:note.txt", "C:/note.txt")
        with patch("os.stat", side_effect=AssertionError("metadata")):
            for relative in relatives:
                with self.subTest(relative=relative):
                    with self.assertRaises(StudyError) as caught:
                        local_path(self.root, relative)
                    self.assertEqual((caught.exception.code, caught.exception.reason),
                                     (ErrorCode.INPUT, "local relative path without traversal required"))
                    self.assertEqual(caught.exception.path, relative)

    def test_posix_permission_and_other_errors_are_not_absence(self) -> None:
        target = self.root / "sub" / "leaf.txt"
        real_stat = os.stat
        for number, exception_type in ((errno.EACCES, PermissionError), (errno.EIO, OSError)):
            with self.subTest(errno=number):
                def injected(path, *, follow_symlinks=True, number=number):
                    if Path(path) == target:
                        raise OSError(number, "injected posix metadata failure")
                    return real_stat(path, follow_symlinks=follow_symlinks)

                with patch("os.stat", injected):
                    with self.assertRaises(exception_type) as caught:
                        local_path(self.root, "sub/leaf.txt")
                self.assertEqual(caught.exception.errno, number)
                self.assertFalse(isinstance(caught.exception, StudyError))

    def _injected_stat(self, target: Path, *, errno_number: int | None = None, winerror: int | None = None):
        real_stat = os.stat

        def injected(path, *, follow_symlinks=True):
            if Path(path) == target:
                if winerror is not None:
                    error = OSError(0, "injected windows metadata failure")
                    error.winerror = winerror
                    raise error
                raise OSError(errno_number, "injected posix absence")
            return real_stat(path, follow_symlinks=follow_symlinks)

        return injected

    def _assert_stat_injection(self, *, errno_number: int | None = None, winerror: int | None = None,
                               expected: str) -> None:
        target = self.root / "sub" / "leaf.txt"
        injected = self._injected_stat(target, errno_number=errno_number, winerror=winerror)
        with patch("os.stat", injected):
            try:
                control = target.resolve()
            except Exception as exc:
                control_error: Exception | None = exc
            else:
                control_error = None
                self.assertEqual(control, target)
        with patch("os.stat", injected):
            if expected == "return":
                self.assertIsNone(control_error)
                self.assertEqual(local_path(self.root, "sub/leaf.txt"), target)
            else:
                self.assertIsInstance(control_error, RuntimeError)
                self.assertEqual(str(control_error), "Symlink loop from None")
                with self.assertRaises(RuntimeError) as caught:
                    local_path(self.root, "sub/leaf.txt")
                self.assertEqual(str(caught.exception), str(control_error))
                self.assertNotIsInstance(caught.exception, StudyError)

    def _assert_reparse_injection(self) -> None:
        target = self.root / "sub" / "leaf.txt"
        preserved = target.read_bytes()
        info = target.lstat()
        self.assertFalse(stat.S_ISLNK(info.st_mode))
        self.assertEqual(getattr(info, "st_file_attributes", 0) & 0x400, 0)
        real_lstat = Path.lstat

        def reparse(path: Path):
            current = real_lstat(path)
            if path == target:
                return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
            return current

        with patch.object(Path, "lstat", reparse):
            with self.assertRaises(StudyError) as caught:
                local_path(self.root, "sub/leaf.txt")
        self.assertEqual(caught.exception.reason, _LINK_REASON)
        self.assertEqual(target.read_bytes(), preserved)
        self.assertFalse(stat.S_ISLNK(target.lstat().st_mode))

    def _assert_nul_matches_host_pathlib(self) -> None:
        relative = "sub/\x00leaf.txt"
        control_path = self.root / "sub" / "\x00leaf.txt"
        with self.assertRaises(ValueError) as control:
            control_path.resolve()
        with self.assertRaises(ValueError) as caught:
            local_path(self.root, relative)
        self.assertEqual(str(caught.exception), str(control.exception))
        self.assertIn(str(control.exception), _NUL_MESSAGES)
        self.assertNotIsInstance(caught.exception, StudyError)

    def test_simulated_windows_reparse_and_winerrors_differ_from_posix(self) -> None:
        self._assert_reparse_injection()
        for winerror, expected in ((21, "return"), (123, "return"), (1921, "RuntimeError")):
            with self.subTest(winerror=winerror):
                self._assert_stat_injection(winerror=winerror, expected=expected)

    def test_ignored_posix_stat_errors_still_reach_resolve(self) -> None:
        for number, expected in ((errno.EBADF, "return"), (errno.ELOOP, "RuntimeError")):
            with self.subTest(errno=number):
                self._assert_stat_injection(errno_number=number, expected=expected)

    def test_nul_relative_matches_host_pathlib(self) -> None:
        self._assert_nul_matches_host_pathlib()

    def test_equal_length_rewrite_and_replacement_are_seen_on_the_next_call(self) -> None:
        relative = "sub/nested/note.txt"
        first, first_bytes = artifact_bytes(self.root, relative, 16)
        self.note.write_bytes(b"BBBB")
        second, second_bytes = artifact_bytes(self.root, relative, 16)
        self.assertEqual(first_bytes, b"AAAA")
        self.assertEqual(second_bytes, b"BBBB")
        self.assertEqual(first.size_bytes, second.size_bytes)
        self.assertNotEqual(first.sha256, second.sha256)
        self.assertEqual(sorted(path.name for path in self.note.parent.iterdir()), ["note.txt"])

        replacement = self.note.parent / "replacement.txt"
        replacement.write_bytes(b"CCCC")
        os.replace(replacement, self.note)
        third, third_bytes = artifact_bytes(self.root, relative, 16)
        self.assertEqual(third_bytes, b"CCCC")
        self.assertNotEqual(third.sha256, second.sha256)
        self.assertEqual([path.name for path in self.note.parent.iterdir()], ["note.txt"])
        self.assertFalse(self.note.is_symlink())

    def test_standin_missing_symlink_privilege_still_runs_non_link_and_injection(self) -> None:
        """Memory stand-in only. This method is not a Windows run and not a Windows pass."""

        def denied(path: Path, target, target_is_directory: bool = False) -> None:
            error = OSError(errno.EPERM, "simulated missing symlink privilege")
            error.winerror = _SYMLINK_PRIVILEGE_WINERROR
            raise error

        with patch.object(Path, "symlink_to", denied):
            with self.assertRaises(RealSymlinkNotRun) as marker:
                self._probe_symlink_capability()
            self.assertEqual(marker.exception.winerror, _SYMLINK_PRIVILEGE_WINERROR)
            self.assertIn("NOT_RUN", str(marker.exception))
            found = local_path(self.root, "sub/nested/note.txt")
            self.assertEqual(found, self.note)
            _, data = artifact_bytes(self.root, "sub/nested/note.txt", 16)
            self.assertEqual(data, b"AAAA")
            self.note.write_bytes(b"BBBB")
            _, rewritten = artifact_bytes(self.root, "sub/nested/note.txt", 16)
            self.assertEqual(rewritten, b"BBBB")
            replacement = self.note.parent / "replacement.txt"
            replacement.write_bytes(b"CCCC")
            os.replace(replacement, self.note)
            _, replaced = artifact_bytes(self.root, "sub/nested/note.txt", 16)
            self.assertEqual(replaced, b"CCCC")
            self._assert_absence_component(
                "sub/nested/absent.txt", self.root / "sub" / "nested" / "absent.txt")
            self._assert_reparse_injection()
            self._assert_stat_injection(winerror=21, expected="return")
            self._assert_stat_injection(winerror=1921, expected="RuntimeError")
            self._assert_stat_injection(errno_number=errno.EBADF, expected="return")
            self._assert_stat_injection(errno_number=errno.ELOOP, expected="RuntimeError")
            self._assert_nul_matches_host_pathlib()

        def denied_posix(path: Path, target, target_is_directory: bool = False) -> None:
            raise OSError(errno.EACCES, "simulated missing symlink privilege")

        with patch.object(Path, "symlink_to", denied_posix):
            with self.assertRaises(RealSymlinkNotRun) as marker:
                self._probe_symlink_capability()
            self.assertIsNone(marker.exception.winerror)
            self.assertEqual(marker.exception.errno, errno.EACCES)
            self.assertIn("NOT_RUN", str(marker.exception))

    def test_standin_non_privilege_symlink_errors_are_not_not_run(self) -> None:
        def no_space(path: Path, target, target_is_directory: bool = False) -> None:
            raise OSError(errno.ENOSPC, "simulated no space")

        def io_failure(path: Path, target, target_is_directory: bool = False) -> None:
            raise OSError(errno.EIO, "simulated io failure")

        def access_denied(path: Path, target, target_is_directory: bool = False) -> None:
            error = OSError(errno.EACCES, "simulated access denied")
            error.winerror = 5
            raise error

        def runtime(path: Path, target, target_is_directory: bool = False) -> None:
            raise RuntimeError("simulated symlink failure")

        cases = (
            ("ENOSPC", no_space, OSError),
            ("EIO", io_failure, OSError),
            ("winerror-5", access_denied, OSError),
            ("RuntimeError", runtime, RuntimeError),
        )
        for label, standin, exception_type in cases:
            with self.subTest(label=label):
                with patch.object(Path, "symlink_to", standin):
                    with self.assertRaises(exception_type) as caught:
                        self._probe_symlink_capability()
                self.assertNotIsInstance(caught.exception, RealSymlinkNotRun)
                if isinstance(caught.exception, OSError):
                    self.assertNotEqual(getattr(caught.exception, "winerror", None),
                                        _SYMLINK_PRIVILEGE_WINERROR)

    def test_lf_crlf_and_crcrlf_bytes_stay_distinct(self) -> None:
        relative = "sub/nested/note.txt"
        payloads = (b"A\nB", b"A\r\nB", b"A\r\r\nB")
        hashes = []
        for payload in payloads:
            self.note.write_bytes(payload)
            artifact, data = artifact_bytes(self.root, relative, 16)
            self.assertEqual(data, payload)
            self.assertEqual(artifact.sha256, hashlib.sha256(payload).hexdigest())
            hashes.append(artifact.sha256)
        self.assertEqual(len(set(hashes)), 3)


if __name__ == "__main__":
    unittest.main()
