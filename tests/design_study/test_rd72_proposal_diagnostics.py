"""Fixed proposal and screen errors stay intact when only the input name changes."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_proposal import main as propose_main
from tools.qa.rd72_proposal_input import scrub
from tools.qa.rd72_proposal_screen import main as screen_main
from tools.qa.rd72_proposal_screen import scrub as screen_scrub

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
_READ = "cannot read definition: "
_FIXED = (
    "no-op: target equals the current override",
    "target outside the original declared range [0.0, 1.0]",
    "absolute decimal number required; unit strings are rejected",
    "target must be strictly less than the baseline value",
    "plain absolute decimal required",
    "non-finite target",
    "change swallowed by precision/quantization",
    "local file required",
    "input SHA-256 does not match the frozen pilot",
    "input read failed",
)
_NAMES = ("a", "e", "kg", "target", "mass", "input", "pilot.json", "my secret.json", "机密 名称.json")
_FAILURES = (
    (["--mass-kg", "1550"], "no-op: target equals the current override", "invalid_input", "--mass-kg"),
    (["--drag-area-m2", "9"], "target outside the original declared range [0.0, 1.0]", "out_of_domain", "--drag-area-m2"),
    (["--mass-kg", "invalid"], "absolute decimal number required; unit strings are rejected", "invalid_input", "--mass-kg"),
)


def _absent(blob: str, secret: str) -> bool:
    escaped = json.dumps(secret, ensure_ascii=True)
    return secret not in blob and escaped[1:-1] not in blob


class ProposalDiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()

    def test_screen_reuses_the_input_scrub(self) -> None:
        self.assertIs(screen_scrub, scrub)

    def test_fixed_reasons_ignore_the_filename(self) -> None:
        for name in _NAMES:
            paths = (
                Path(name),
                Path("/tmp/rd72-secret") / name,
                Path("子 目录") / name,
                Path("C:secret") / name,
            )
            for path in paths:
                for reason in _FIXED:
                    with self.subTest(name=name, path=str(path), reason=reason):
                        self.assertEqual(scrub(reason, path), reason)
                        self.assertEqual(scrub(reason, None), reason)

    def test_read_name_and_real_path_spellings_are_redacted(self) -> None:
        for name in ("a", "e", "..", "my secret.json", "机密 名称.json"):
            leaked = _READ + name
            for path in (Path(name), Path("/tmp/rd72-secret") / name, Path("子 目录") / name):
                with self.subTest(path=str(path)):
                    self.assertEqual(scrub(leaked, path), _READ + "$input")
        self.assertEqual(scrub("equals a/e equals", Path("a/e")), "equals $input equals")
        self.assertEqual(scrub("open C:secret", Path("C:secret")), "open $input")
        self.assertEqual(scrub("keep/this", Path("/")), "keep/this")
        self.assertEqual(scrub(_FIXED[2], Path(".")), _FIXED[2])
        self.assertEqual(scrub(_FIXED[2], Path("..")), _FIXED[2])
        quoted = "controlled note mentions 机密 名称.json only"
        self.assertEqual(scrub(quoted, Path("机密 名称.json")), quoted)
        relative = Path("sub/target")
        absolute = str(relative.absolute())
        mixed = absolute + " and sub/target and the word target stays"
        redacted = scrub(mixed, relative)
        self.assertNotIn(absolute, redacted)
        self.assertNotIn("sub/target", redacted)
        self.assertNotIn(str(relative.absolute().parent.parent), redacted)
        self.assertIn("the word target stays", redacted)

    def test_native_and_forward_slash_paths_keep_public_text(self) -> None:
        relative = Path("子 目录") / "target"
        for path in (relative, relative.absolute(), Path("C:secret") / "target"):
            with self.subTest(path=str(path)):
                absolute = path.absolute()
                message = f"{absolute} {absolute.as_posix()} {path} {path.as_posix()} target --mass-kg"
                self.assertEqual(scrub(message, path), "$input $input $input $input target --mass-kg")
        if os.sep == "/":
            name = r"a\e"
            self.assertEqual(scrub(name, Path(name)), name)
            self.assertEqual(scrub(_READ + name, Path(name)), _READ + "$input")
        else:
            self.assertEqual(scrub(r"keep\this", Path("\\")), r"keep\this")

    def test_cli_fixed_errors_match_across_names(self) -> None:
        commands = (("proposal", propose_main), ("screen", screen_main))
        proposal_keys = {
            "schema", "command_status", "error", "scientific_validation", "pilot_write_approved",
            "results", "old_batch_remainder", "further_runs_authorized", "invocations_started",
            "newly_started",
        }
        screen_keys = proposal_keys - {"old_batch_remainder", "newly_started"}
        with tempfile.TemporaryDirectory(prefix="rd72-g147-diag-") as tmp:
            folder = Path(tmp)
            for name in ("pilot.json", "a", "target"):
                (folder / name).write_bytes(self.pilot_bytes)
            absolute = folder / "机密 目录" / "target"
            absolute.parent.mkdir()
            absolute.write_bytes(self.pilot_bytes)
            for command, main in commands:
                reference: dict[str, str] = {}
                for args, reason, code, flag in _FAILURES:
                    streams = {}
                    for name in ("pilot.json", "a", "target"):
                        status, out, err = _run(main, ["--input", name, *args], folder)
                        with self.subTest(command=command, args=args, name=name):
                            self.assertEqual((status, out), (2, ""))
                            payload = json.loads(err)
                            keys = proposal_keys if command == "proposal" else screen_keys
                            self.assertEqual(set(payload), keys)
                            self.assertEqual(set(payload["error"]), {"code", "path", "reason"})
                            self.assertEqual(payload["error"]["reason"], reason)
                            self.assertEqual(payload["error"]["code"], code)
                            self.assertEqual(payload["error"]["path"], flag)
                            self.assertIs(payload["pilot_write_approved"], False)
                            self.assertIs(payload["further_runs_authorized"], False)
                            self.assertEqual(payload["scientific_validation"], "unvalidated")
                            self.assertEqual(payload["results"], "unknown")
                            self.assertNotIn(str(folder), err)
                            streams[name] = err
                    self.assertEqual(streams["a"], streams["pilot.json"])
                    self.assertEqual(streams["target"], streams["pilot.json"])
                    reference[reason] = streams["pilot.json"]
                status, out, err = _run(main, ["--input", str(absolute), "--mass-kg", "1550"], folder)
                self.assertEqual((status, out), (2, ""))
                self.assertEqual(err, reference[_FAILURES[0][1]])
                self.assertTrue(_absent(err, "机密 目录"))
                self.assertNotIn(str(absolute), err)

    def test_cli_hides_missing_names_bad_bytes_and_keeps_a_normal_result(self) -> None:
        commands = (propose_main, screen_main)
        with tempfile.TemporaryDirectory(prefix="rd72-g147-read-") as tmp:
            folder = Path(tmp)
            secret = folder / "机密 目录" / "机密 名称.json"
            secret.parent.mkdir()
            missing = secret.parent / "a"
            body = "SECRET_BODY_请勿泄露\n".encode()
            secret.write_bytes(body)
            for main in commands:
                for path in (secret, missing, secret.parent):
                    status, out, err = _run(main, ["--input", str(path), "--mass-kg", "1540"], folder)
                    with self.subTest(path=path.name):
                        self.assertEqual((status, out), (2, ""))
                        payload = json.loads(err)
                        self.assertEqual(payload["error"]["path"], "$input")
                        self.assertIs(payload["pilot_write_approved"], False)
                        self.assertEqual(payload["scientific_validation"], "unvalidated")
                        self.assertTrue(_absent(err, "机密 目录"))
                        self.assertTrue(_absent(err, "机密 名称.json"))
                        self.assertTrue(_absent(err, "SECRET_BODY_请勿泄露"))
                        self.assertNotIn(str(folder), err)
                        if path is secret:
                            self.assertEqual(payload["error"]["code"], "invalid_input")
                            self.assertEqual(payload["error"]["reason"], "input SHA-256 does not match the frozen pilot")
                            self.assertEqual(path.read_bytes(), body)
                        else:
                            self.assertEqual(payload["error"]["code"], "input_io")
                            self.assertEqual(payload["error"]["reason"], _READ + "$input")
            good = secret.parent / "pilot.json"
            good.write_bytes(self.pilot_bytes)
            for main in commands:
                status, out, err = _run(main, ["--input", str(good), "--mass-kg", "1540"], folder)
                self.assertEqual((status, err), (0, ""))
                payload = json.loads(out)
                self.assertEqual(payload["scientific_validation"], "unvalidated")
                self.assertIs(payload["pilot_write_approved"], False)
                self.assertIs(payload["further_runs_authorized"], False)
                self.assertEqual(payload["results"], "unknown")
                self.assertTrue(_absent(out, "机密 目录"))
                self.assertNotIn(str(folder), out)
                self.assertEqual(good.read_bytes(), self.pilot_bytes)


def _run(main, args: list[str], cwd: Path) -> tuple[int, str, str]:
    previous = os.getcwd()
    os.chdir(cwd)
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(args)
    finally:
        os.chdir(previous)
    return code, stdout.getvalue(), stderr.getvalue()


if __name__ == "__main__":
    unittest.main()
