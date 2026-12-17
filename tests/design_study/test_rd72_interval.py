"""Stdlib tests for tools.qa.rd72_interval (RD72-G6). No native/network.

The frozen pilot is only this checkout's tools/qa/rd72/pilot.json.
"""

from __future__ import annotations

import copy
import errno
import hashlib
import inspect
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from fractions import Fraction
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from unittest.mock import patch

from tools.qa import rd72_interval as interval


ROOT = Path(__file__).resolve().parents[2]
_CHECKOUT_PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
PUBLIC_PILOT = _CHECKOUT_PILOT
_PILOT_SHA256 = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
EXPECTED_IDENTITY = interval.EXPECTED_STUDY_IDENTITY
_MISSING = "frozen pilot is missing from this checkout"
_UNREADABLE = "frozen pilot cannot be read from this checkout"
_NOT_LF = "frozen pilot checkout is not LF"
_BAD_BYTES = "frozen pilot bytes differ from the registered digest"
_BAD_IDENTITY = "frozen pilot identity differs from the registered identity"
_POISON = "PRIVATE_USER_PATH"
# Old load_pilot_path tried these names before the checkout. The live loader
# does not open them; legacy_pilot_choice only looks at caller-supplied bytes.
_LEGACY_CANDIDATE_NAMES = (
    "pilot.json",
    "pilot_from_issue.json",
    "G5/tools/qa/rd72/pilot.json",
    "checkout",
)
RHO = Fraction("1.225")
SPEED_V60 = Fraction("16.666666666666668")
SPEED_V100 = Fraction("27.77777777777778")


def legacy_pilot_choice(standins: dict[str, bytes]) -> str:
    """Old candidate order. `standins` are memory bytes, never a filesystem."""
    for name in _LEGACY_CANDIDATE_NAMES:
        if name in standins:
            return name
    raise FileNotFoundError(_MISSING)


def _pilot_identity(raw: bytes) -> str:
    from tools.design_study.definition import TOP_LEVEL
    from tools.design_study.json_input import canonical, fields, identity, parse_json

    try:
        document = parse_json(raw)
        selected = fields(
            document,
            TOP_LEVEL + (("sensitivities",) if isinstance(document, dict) and "sensitivities" in document else ()),
            "$",
        )
        return str(identity(canonical(selected)))
    except Exception:
        raise ValueError(_BAD_IDENTITY) from None


def load_pilot_path() -> Path:
    """Return this checkout's frozen pilot, or fail without another copy."""
    path = _CHECKOUT_PILOT
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise FileNotFoundError(_MISSING) from None
    except OSError:
        raise OSError(_UNREADABLE) from None
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise ValueError(_NOT_LF)
    if hashlib.sha256(raw).hexdigest() != _PILOT_SHA256:
        raise ValueError(_BAD_BYTES)
    if _pilot_identity(raw) != EXPECTED_IDENTITY:
        raise ValueError(_BAD_IDENTITY)
    return path


def _path_text(value: object) -> str | None:
    if isinstance(value, int):
        return None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return os.fsdecode(value)
    if isinstance(value, str):
        return value
    if isinstance(value, os.PathLike):
        try:
            return os.fspath(value)
        except TypeError:
            return None
    return None


def _is_checkout(value: object) -> bool:
    text = _path_text(value)
    if text is None:
        return False
    return os.path.normpath(text) == os.path.normpath(os.fspath(_CHECKOUT_PILOT))


def _suspicious(value: object) -> bool:
    """Same-named pilot candidates other than this checkout. No disk access."""
    if _is_checkout(value):
        return False
    text = _path_text(value)
    if text is None:
        return False
    return os.path.basename(os.path.normpath(text)) in {"pilot.json", "pilot_from_issue.json"}


def _writing_mode(mode: object) -> bool:
    return isinstance(mode, str) and any(flag in mode for flag in ("w", "a", "x", "+"))


def _poison(error: type[OSError], code: int) -> OSError:
    return error(code, _POISON, _POISON)


@contextmanager
def _stand_in_filesystem(checkout: str = "real", payload: bytes | None = None):
    """Serve same-named external pilots from memory so the real files stay unread."""
    probes = {"n": 0, "write": 0}
    trap = payload if payload is not None else b"stand-in\n"
    real_stat = os.stat
    real_lstat = os.lstat
    real_os_open = os.open
    real_io_open = io.open

    def note(value: object, *, write: bool = False) -> bool:
        if not _suspicious(value):
            return False
        probes["n"] += 1
        if write:
            probes["write"] += 1
        return True

    def stat(path, *args, **kwargs):
        if note(path):
            return real_stat(_CHECKOUT_PILOT)
        if _is_checkout(path) and checkout == "missing":
            raise _poison(FileNotFoundError, errno.ENOENT)
        if _is_checkout(path) and checkout == "permission":
            raise _poison(PermissionError, errno.EACCES)
        return real_stat(path, *args, **kwargs)

    def lstat(path, *args, **kwargs):
        if note(path):
            return real_lstat(_CHECKOUT_PILOT)
        if _is_checkout(path) and checkout == "missing":
            raise _poison(FileNotFoundError, errno.ENOENT)
        if _is_checkout(path) and checkout == "permission":
            raise _poison(PermissionError, errno.EACCES)
        return real_lstat(path, *args, **kwargs)

    def open_file(file, mode="r", *args, **kwargs):
        writing = _writing_mode(mode)
        if note(file, write=writing):
            if writing:
                raise AssertionError("frozen pilot was reconstructed")
            return BytesIO(trap)
        if _is_checkout(file) and writing:
            probes["write"] += 1
            raise AssertionError("frozen pilot was reconstructed")
        if _is_checkout(file) and checkout == "missing":
            raise _poison(FileNotFoundError, errno.ENOENT)
        if _is_checkout(file) and checkout == "permission":
            raise _poison(PermissionError, errno.EACCES)
        if _is_checkout(file) and checkout in {"altered", "crlf"}:
            return BytesIO(b"" if payload is None else payload)
        return real_io_open(file, mode, *args, **kwargs)

    def os_open(path, flags, *args, **kwargs):
        mutating = bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_TRUNC | os.O_CREAT))
        if note(path, write=mutating):
            raise OSError("upstream candidate probed")
        if _is_checkout(path) and mutating:
            probes["write"] += 1
            raise AssertionError("frozen pilot was reconstructed")
        if _is_checkout(path) and checkout == "missing":
            raise _poison(FileNotFoundError, errno.ENOENT)
        if _is_checkout(path) and checkout == "permission":
            raise _poison(PermissionError, errno.EACCES)
        if _is_checkout(path) and checkout in {"altered", "crlf"}:
            raise OSError("checkout bytes were read from disk")
        return real_os_open(path, flags, *args, **kwargs)

    with ExitStack() as stack:
        for target, wrapper in (
            ("os.stat", stat),
            ("os.lstat", lstat),
            ("os.open", os_open),
            ("io.open", open_file),
            ("builtins.open", open_file),
        ):
            stack.enter_context(patch(target, wrapper))
        try:
            yield probes
        finally:
            if probes["write"]:
                raise AssertionError("frozen pilot was reconstructed") from None
            if probes["n"]:
                raise AssertionError("upstream candidate probed") from None


def write_json(document: dict, directory: Path, name: str = "sample.json") -> Path:
    path = directory / name
    path.write_text(json.dumps(document, ensure_ascii=True), encoding="utf-8")
    return path


class Rd72IntervalMathTests(unittest.TestCase):
    def test_critical_60_and_100_match_g4_text(self) -> None:
        expected = {
            SPEED_V60: "0.010409603007483019",
            SPEED_V100: "0.028915563909675052",
        }
        for speed, text in expected.items():
            critical = interval.crr_critical(speed, RHO)
            self.assertEqual(format(float(critical), ".17g"), text)
            self.assertEqual(interval.saving_mass(critical, speed), interval.saving_drag(speed, RHO))
            self.assertEqual(interval.preferred(critical, speed, RHO), "tie")

    def test_true_tie_exact_rational_without_name_breaker(self) -> None:
        speed = Fraction(10)
        critical = interval.crr_critical(speed, RHO)
        self.assertIsInstance(critical, Fraction)
        self.assertEqual(interval.saving_mass(critical, speed), interval.saving_drag(speed, RHO))
        self.assertEqual(interval.preferred(critical, speed, RHO), "tie")
        self.assertEqual(interval.classify_interval(critical, critical, critical), interval.REL_TIE)

    def test_neighbors_endpoints_and_display_equality(self) -> None:
        speed = SPEED_V60
        critical = interval.crr_critical(speed, RHO)
        below = critical - Fraction("1e-12")
        above = critical + Fraction("1e-12")
        self.assertEqual(interval.preferred(below, speed, RHO), "lower_drag")
        self.assertEqual(interval.preferred(above, speed, RHO), "lighter")
        left = float(interval.saving_mass(below, speed))
        right = float(interval.saving_drag(speed, RHO))
        self.assertNotEqual(left, right)
        self.assertEqual(round(left), round(right))
        self.assertEqual(
            interval.classify_interval(critical, critical + Fraction("1e-12"), critical),
            interval.REL_TOUCH,
        )
        self.assertEqual(
            interval.classify_interval(critical - Fraction("1e-12"), critical, critical),
            interval.REL_TOUCH,
        )
        self.assertEqual(interval.classify_interval(below, above, critical), interval.REL_CROSS)

    def test_classify_relations(self) -> None:
        critical = interval.crr_critical(SPEED_V60, RHO)
        self.assertEqual(interval.classify_interval(None, None, critical), interval.REL_UNKNOWN)
        self.assertEqual(interval.classify_interval(Fraction("0.01"), None, critical), interval.REL_ILLEGAL)
        self.assertEqual(
            interval.classify_interval(Fraction("0.012"), Fraction("0.01"), critical),
            interval.REL_ILLEGAL,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.01"), Fraction("0.0102"), critical),
            interval.REL_STRICT,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.011"), Fraction("0.012"), critical),
            interval.REL_STRICT,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.01"), Fraction("0.012"), critical),
            interval.REL_CROSS,
        )
        self.assertEqual(interval.classify_interval(critical, critical, critical), interval.REL_TIE)
        self.assertEqual(
            interval.classify_interval(critical, Fraction("0.012"), critical),
            interval.REL_TOUCH,
        )


class Rd72IntervalCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot = load_pilot_path()
        if cls.pilot != PUBLIC_PILOT:
            raise AssertionError("pilot path left the checkout")
        cls.raw = json.loads(cls.pilot.read_text(encoding="utf-8"))

    def test_pilot_interval_60_crosses_100_strict(self) -> None:
        result = interval.analyze(self.pilot, 0.010, 0.012)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(result["constants"]["g_m_s2"], 9.80665)
        self.assertEqual(result["constants"]["rho_kg_m3"], 1.225)
        by_label = {row["speed_label"]: row for row in result["speeds"]}
        self.assertEqual(set(by_label), {"v60", "v100"})
        self.assertEqual(by_label["v60"]["interval_relation"], interval.REL_CROSS)
        self.assertTrue(by_label["v60"]["remeasure_priority"])
        self.assertEqual(by_label["v100"]["interval_relation"], interval.REL_STRICT)
        self.assertEqual(by_label["v100"]["stable_choice_in_interval"], "lower_drag")
        self.assertTrue(by_label["v100"]["out_of_domain_math"])
        self.assertFalse(by_label["v60"]["out_of_domain_math"])
        self.assertIn("v60", result["remeasure_priority_speeds"])
        ends = by_label["v60"]["endpoint_deltas_W"]
        self.assertEqual(ends["at_crr_min"]["preferred"], "lower_drag")
        self.assertEqual(ends["at_crr_max"]["preferred"], "lighter")
        self.assertGreater(ends["at_crr_min"]["drag_minus_mass_W"], 0.0)
        self.assertLess(ends["at_crr_max"]["drag_minus_mass_W"], 0.0)
        encoded = json.dumps(result, allow_nan=False, sort_keys=True)
        self.assertEqual(encoded, json.dumps(json.loads(encoded), allow_nan=False, sort_keys=True))

    def test_conditional_without_bounds(self) -> None:
        result = interval.analyze(self.pilot, None, None)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["interval_relation"], interval.REL_UNKNOWN)
        self.assertIsNone(result["crr_interval"])
        for row in result["speeds"]:
            self.assertEqual(row["interval_relation"], interval.REL_UNKNOWN)
            self.assertIn("conditional", row)

    def test_one_bound_nonfinite_reversed_out_of_range_fail(self) -> None:
        one = interval.analyze(self.pilot, 0.01, None)
        self.assertEqual(one["command_status"], "failed")
        self.assertEqual(one["interval_relation"], interval.REL_ILLEGAL)
        self.assertEqual(interval.analyze(self.pilot, 0.012, 0.01)["command_status"], "failed")
        self.assertEqual(interval.analyze(self.pilot, float("nan"), 0.012)["command_status"], "failed")
        self.assertEqual(interval.analyze(self.pilot, 0.0, 0.03)["command_status"], "failed")

    def test_wrong_identity_and_mixed_inputs_fail(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)

        altered = copy.deepcopy(self.raw)
        altered["study_id"] = "not_the_pilot"
        result = interval.analyze(write_json(altered, root, "wrong-id.json"), 0.01, 0.012)
        self.assertEqual(result["command_status"], "failed")
        blob = result.get("error", {}).get("path", "") + " ".join(result.get("diagnostics", []))
        self.assertIn("study_identity", blob)

        graded = copy.deepcopy(self.raw)
        graded["baseline"]["road-grade"]["value"] = 0.01
        self.assertEqual(
            interval.analyze(write_json(graded, root, "grade.json"), 0.01, 0.012)["command_status"],
            "failed",
        )

        windy = copy.deepcopy(self.raw)
        windy["baseline"]["wind"]["value"] = 1.0
        self.assertEqual(
            interval.analyze(write_json(windy, root, "wind.json"), 0.01, 0.012)["command_status"],
            "failed",
        )

        wrong_delta = copy.deepcopy(self.raw)
        wrong_delta["candidates"][1]["overrides"]["mass-kg"]["value"] = 1500
        self.assertEqual(
            interval.analyze(write_json(wrong_delta, root, "delta.json"), 0.01, 0.012)["command_status"],
            "failed",
        )

    def test_cli_exit_codes(self) -> None:
        ok_out, ok_err = StringIO(), StringIO()
        bad_out, bad_err = StringIO(), StringIO()
        oor_out, oor_err = StringIO(), StringIO()
        with patch("sys.stdout", new=ok_out), patch("sys.stderr", new=ok_err):
            code_ok = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.010", "--crr-max", "0.012"]
            )
        with patch("sys.stdout", new=bad_out), patch("sys.stderr", new=bad_err):
            code_bad = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.012", "--crr-max", "0.010"]
            )
        with patch("sys.stdout", new=oor_out), patch("sys.stderr", new=oor_err):
            code_oor = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.0", "--crr-max", "0.03"]
            )
        self.assertEqual(code_ok, 0)
        self.assertEqual(code_bad, 2)
        self.assertEqual(code_oor, 2)
        self.assertEqual(ok_err.getvalue(), "")
        self.assertEqual(bad_err.getvalue(), "")
        self.assertEqual(oor_err.getvalue(), "")
        ok_text = ok_out.getvalue()
        bad_text = bad_out.getvalue()
        oor_text = oor_out.getvalue()
        self.assertEqual(
            ok_text,
            json.dumps(interval.analyze(self.pilot, "0.010", "0.012"), allow_nan=False, sort_keys=True) + "\n",
        )
        self.assertEqual(
            bad_text,
            json.dumps(interval.analyze(self.pilot, "0.012", "0.010"), allow_nan=False, sort_keys=True) + "\n",
        )
        self.assertEqual(
            oor_text,
            json.dumps(interval.analyze(self.pilot, "0.0", "0.03"), allow_nan=False, sort_keys=True) + "\n",
        )
        self.assertEqual(json.loads(ok_text)["command_status"], "ok")
        self.assertEqual(json.loads(bad_text)["command_status"], "failed")
        self.assertEqual(json.loads(oor_text)["command_status"], "failed")
        self.assertFalse(hasattr(ok_out, "buffer"))

    def test_cli_precision_cross_reverse_and_ood_literals(self) -> None:
        """G15: float collapse must not merge distinct literals around critical / OOD."""
        cross_min = "0.0104096030074830191417"
        cross_max = "0.0104096030074830191419"
        from io import StringIO
        from contextlib import redirect_stdout, redirect_stderr

        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = interval.main(
                ["--input", str(self.pilot), "--crr-min", cross_min, "--crr-max", cross_max]
            )
        self.assertEqual(code, 0)
        body = json.loads(stdout.getvalue())
        self.assertEqual(body["interval_relation"], interval.REL_CROSS)
        self.assertEqual(body["crr_interval"]["min_text"], cross_min)
        self.assertEqual(body["crr_interval"]["max_text"], cross_max)
        self.assertNotEqual(body["crr_interval"]["min_text"], body["crr_interval"]["max_text"])
        self.assertNotIn(str(self.pilot.resolve()), stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "")

        with patch("sys.stdout", new=StringIO()) as out, patch("sys.stderr", new=StringIO()):
            code_rev = interval.main(
                ["--input", str(self.pilot), "--crr-min", cross_max, "--crr-max", cross_min]
            )
            rev = json.loads(out.getvalue())
        self.assertEqual(code_rev, 2)
        self.assertEqual(rev["command_status"], "failed")

        with patch("sys.stdout", new=StringIO()) as out, patch("sys.stderr", new=StringIO()):
            code_ood = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.01", "--crr-max", "0.0200000000000000001"]
            )
            ood = json.loads(out.getvalue())
        self.assertEqual(code_ood, 2)
        self.assertEqual(ood["error"]["code"], "out_of_domain")

        with patch("sys.stdout", new=StringIO()) as out, patch("sys.stderr", new=StringIO()):
            code_bad = interval.main(
                ["--input", str(self.pilot), "--crr-min", "not-a-number", "--crr-max", "0.01"]
            )
            bad = json.loads(out.getvalue())
        self.assertEqual(code_bad, 2)
        self.assertEqual(bad["command_status"], "failed")

    def test_synthetic_definition_with_direct_math(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        synthetic = copy.deepcopy(self.raw)
        synthetic["title"] = "synthetic G6 interval unit fixture"
        path = write_json(synthetic, root, "synthetic.json")
        from tools.design_study.definition import load_definition

        identity = load_definition(path).study_identity
        result = interval.analyze(path, 0.01, 0.012, expected_identity=identity)
        self.assertEqual(result["command_status"], "ok")
        v60 = next(row for row in result["speeds"] if row["speed_label"] == "v60")
        self.assertEqual(v60["interval_relation"], interval.REL_CROSS)
        expected_delta = float(
            interval.saving_drag(SPEED_V60, RHO) - interval.saving_mass(Fraction("0.01"), SPEED_V60)
        )
        self.assertEqual(v60["endpoint_deltas_W"]["at_crr_min"]["drag_minus_mass_W"], expected_delta)



    def test_missing_input_hides_host_paths_and_remeasure_note(self) -> None:
        missing = Path(self.pilot).resolve().parent / "PRIVATE_MARKER_DIR" / "missing-definition.json"
        result = interval.analyze(missing, None, None)
        blob = json.dumps(result)
        self.assertEqual(result["command_status"], "failed")
        self.assertNotIn("PRIVATE_MARKER_DIR", blob)
        self.assertNotIn(str(missing), blob)
        self.assertNotIn(str(missing.resolve()), blob)
        ok = interval.analyze(self.pilot, "0.01", "0.012")
        notes = [row.get("remeasure_note", "") for row in ok["speeds"] if row.get("remeasure_note")]
        self.assertTrue(notes)
        self.assertTrue(all("most likely" not in note.lower() for note in notes))

    def test_definition_io_diagnostics_distinguish_missing_permission_and_other_errors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="PRIVATE_IO_MARKER_") as temporary:
            filename = Path(temporary).resolve() / "missing-definition.json"
            missing = interval.analyze(filename, None, None)
            self.assertEqual(missing["error"], {
                "code": "io", "path": "$input", "reason": "definition file not found",
            })
            self.assertNotIn("PRIVATE_IO_MARKER_", json.dumps(missing))

            for failure, reason in (
                (PermissionError(errno.EACCES, "private system error text", filename),
                 "permission denied reading definition file"),
                (OSError(errno.EIO, "private system error text", filename), "could not read definition file"),
            ):
                with self.subTest(error=type(failure).__name__), patch.object(Path, "open", side_effect=failure):
                    result = interval.analyze(filename, None, None)
                    self.assertEqual(result["error"], {"code": "io", "path": "$input", "reason": reason})
                    payload = json.dumps(result)
                    self.assertNotIn("PRIVATE_IO_MARKER_", payload)
                    self.assertNotIn("private system error text", payload)

    def test_wrong_definition_unit_preserves_field_and_expected_si_unit(self) -> None:
        data = copy.deepcopy(self.raw)
        data["baseline"]["air-density-kg-m3"]["unit"] = "g/cm^3"
        with tempfile.TemporaryDirectory(prefix="PRIVATE_UNIT_MARKER_") as temporary:
            filename = write_json(data, Path(temporary))
            result = interval.analyze(filename, None, None)
        self.assertEqual(result["error"], {
            "code": "invalid_input", "path": "$.baseline.air-density-kg-m3.unit",
            "reason": "exact SI unit required: kg/m^3",
        })
        self.assertEqual(result["diagnostics"], [result["error"]["reason"]])
        self.assertNotIn("PRIVATE_UNIT_MARKER_", json.dumps(result))

    def test_definition_content_cannot_echo_paths_in_unknown_fields_or_enum_values(self) -> None:
        with tempfile.TemporaryDirectory(prefix="PRIVATE_VALUE_MARKER_") as temporary:
            folder = Path(temporary).resolve()
            unrelated_path = str(folder / "private-other-file.txt")
            for data, field, reason in (
                (self.raw | {unrelated_path: True}, "$input", "unknown field"),
                (self.raw | {"model": unrelated_path}, "$.model", "unsupported value"),
            ):
                with self.subTest(field=field):
                    filename = write_json(data, folder)
                    result = interval.analyze(filename, None, None)
                    self.assertEqual(result["error"], {"code": "invalid_input", "path": field, "reason": reason})
                    self.assertNotIn("PRIVATE_VALUE_MARKER_", json.dumps(result))

    def test_malformed_cli_arguments_report_structured_json_without_echoing_paths(self) -> None:
        unexpected = self.pilot.resolve().parent / "PRIVATE_CLI_MARKER" / "unexpected.json"
        for args in ([], ["--input"], ["--input", str(self.pilot), str(unexpected)]):
            with self.subTest(args=args), redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
                self.assertEqual(interval.main(args), 2)
                result = json.loads(stdout.getvalue())
                self.assertEqual(result["command_status"], "failed")
                self.assertEqual(result["error"]["code"], "invalid_input")
                self.assertEqual(result["error"]["path"], "$arguments")
                self.assertIn("--input", result["error"]["reason"])
                self.assertNotIn("PRIVATE_CLI_MARKER", stdout.getvalue())
                self.assertEqual(stderr.getvalue(), "")


_NO_BAD = object()
_SHARED_JSON_SHA256 = "5c8bfd70e8fee8ac540b940b6b5fe2019dd91b51bd033c6659830ef9ca408f6c"
_CANDIDATE_JSON_SHA256 = "303466c583be0266cecf4aef05b3417df53e987845464f114b89723c158e3fef"
_DEFAULT_JSON_SHA256 = "a7705dedab0b1bebde5d6c02006570c3e744f8704a4ebd9fc42787599c071d51"
_REVERSED_JSON_SHA256 = "68885cfb57bc02b79ffec949b92cb7cde43fdc0726bc7aa1bf6d1ac91ad7b79f"
_HTML_SHA256 = "bf8c0766e432f36b75afd6c5d798ad7cb2fe8da97727ce88a7980ae6c4a6e503"
_HELP_SHA256 = "689ce6e0597179b980ba1cea196ab303f48d2f08a77be110e1b257f4a4f8e4cb"
# CRLF digests are the frozen LF documents with each LF replaced by CRLF.
# They are not taken from a subprocess and do not replace the LF digests.
_SHARED_JSON_CRLF_SHA256 = "426d01f4bab4ee17bf1a90df356fe91fa8acfee6753165ad5808d1c6b0ae020b"
_DEFAULT_JSON_CRLF_SHA256 = "41d18ce904d77af557d6404a64d6659722613107447c48590a83ec99d9588514"
_REVERSED_JSON_CRLF_SHA256 = "6091d6bf636136441d5d1eff5826503e0db902b25d82c0012284f8a7b289d727"
_CANDIDATE_JSON_CRLF_SHA256 = "ff17b4ac42c0e1b56bf80be37cff60c9934bfd17716247372c184ffde091a194"
_HELP_CRLF_SHA256 = "ab82f9a5fcba8ccf01adaa19e07e3dfe70c1726b537f5aa136dd88fbbb8754a6"
_HELP_COLUMNS = "80"
_LF_NEWLINE = "\n"
_CRLF_NEWLINE = "\r\n"
_SYNTHETIC_LF = "alpha\nbeta\n"
_SYNTHETIC_LF_SHA256 = "e49c81e2d2f84e259d40e2fb8192f3bcd198b355184845d76d8f58807d0d78ee"


def _canonical(payload: dict) -> str:
    return json.dumps(payload, allow_nan=False, sort_keys=True) + "\n"


def _sha256(payload: str | bytes) -> str:
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    return hashlib.sha256(raw).hexdigest()


def _platform_text_newline() -> str:
    """newline=None writes os.linesep. The choice is not taken from captured bytes."""
    newline = os.linesep
    if newline not in (_LF_NEWLINE, _CRLF_NEWLINE):
        raise AssertionError(f"platform newline is not LF or CRLF: {newline!r}")
    return newline


def _lf_reference(text: str, frozen: str) -> bytes:
    if "\r" in text:
        raise AssertionError("LF reference contains CR")
    raw = text.encode("utf-8")
    if _sha256(raw) != frozen:
        raise AssertionError("LF reference does not match the frozen digest")
    return raw


def _native_from_lf(lf: bytes, newline: str) -> bytes:
    if newline not in (_LF_NEWLINE, _CRLF_NEWLINE):
        raise AssertionError(f"newline policy is not predetermined: {newline!r}")
    if b"\r" in lf:
        raise AssertionError("LF reference contains CR")
    if newline == _LF_NEWLINE:
        return lf
    return lf.replace(b"\n", b"\r\n")


def _inverse_native(native: bytes, newline: str) -> bytes:
    """Recover LF only when every newline is exactly the predetermined policy."""
    if newline == _LF_NEWLINE:
        if b"\r" in native:
            raise AssertionError("LF stream contains CR")
        return native
    if newline != _CRLF_NEWLINE:
        raise AssertionError(f"newline policy is not predetermined: {newline!r}")
    restored = bytearray()
    index = 0
    limit = len(native)
    while index < limit:
        byte = native[index]
        if byte == 0x0D:
            if index + 1 >= limit or native[index + 1] != 0x0A:
                raise AssertionError("CR is not paired with LF")
            restored.append(0x0A)
            index += 2
            continue
        if byte == 0x0A:
            raise AssertionError("bare LF in a CRLF stream")
        restored.append(byte)
        index += 1
    text = bytes(restored)
    if text.replace(b"\n", b"\r\n") != native:
        raise AssertionError("CRLF inverse does not round-trip")
    return text


def _text_stream_errors(stdout: bytes, stderr: bytes, returncode: int, *,
                        lf_text: str, frozen: str, newline: str, status: int) -> list[str]:
    errors: list[str] = []
    if returncode != status:
        errors.append("returncode")
    if stderr != b"":
        errors.append("stderr")
    try:
        lf = _lf_reference(lf_text, frozen)
    except AssertionError:
        errors.append("reference")
        return errors
    try:
        expected = _native_from_lf(lf, newline)
    except AssertionError:
        errors.append("policy")
        return errors
    try:
        restored = _inverse_native(stdout, newline)
    except AssertionError:
        errors.append("translation")
        restored = None
    if stdout != expected:
        errors.append("native")
    if restored is None:
        return errors
    if restored != lf:
        errors.append("inverse")
    if _sha256(restored) != frozen:
        errors.append("digest")
    return errors


def _help_lf_text() -> str:
    width = int(_HELP_COLUMNS)
    with patch("shutil.get_terminal_size", return_value=os.terminal_size((width, 24))):
        text = interval.build_parser().format_help()
    if "\r" in text or len(text.encode("utf-8")) != 640 or _sha256(text) != _HELP_SHA256:
        raise AssertionError("help LF reference is not the established 640-byte document")
    return text


class _TextSink:
    """Borrowed text stream. Honest short writes advance; bad returns do not store a prefix."""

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
        self.flushed = False
        self.accept = False

    def write(self, data: str):
        if not isinstance(data, str):
            raise AssertionError("JSON path wrote non-text")
        self.writes += 1
        self.chunks.append(data)
        if self.writes > 100000:
            raise RuntimeError("write did not advance to completion")
        if self.accept:
            self.text += data
            return len(data)
        if self.explode:
            raise OSError("write failed")
        if self.bad is not _NO_BAD and self.writes >= self.bad_at:
            return self.bad
        if self.step is None:
            self.text += data
            return len(data)
        count = min(self.step, len(data))
        if count <= 0:
            raise RuntimeError("non-advancing write")
        self.text += data[:count]
        return count

    def flush(self) -> None:
        self.flushed = True
        if self.flush_error:
            raise OSError("flush failed")

    def close(self) -> None:
        self.closed = True


class _ByteSink:
    def __init__(self, step: int = 1) -> None:
        self.step = step
        self.data = b""
        self.writes = 0
        self.closed = False

    def write(self, payload):
        if not isinstance(payload, (bytes, bytearray)):
            raise AssertionError("HTML buffer received non-bytes")
        self.writes += 1
        if self.writes > 200000:
            raise RuntimeError("write did not advance to completion")
        count = min(self.step, len(payload))
        if count <= 0:
            raise RuntimeError("non-advancing write")
        self.data += bytes(payload[:count])
        return count

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True


class _TextWithBuffer:
    def __init__(self) -> None:
        self.text = ""
        self.buffer = _ByteSink()
        self.closed = False

    def write(self, data: str):
        if not isinstance(data, str):
            raise AssertionError("JSON path wrote non-text")
        self.text += data
        return len(data)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True


class _HtmlHost:
    def __init__(self, step: int = 1) -> None:
        self.buffer = _ByteSink(step)
        self.closed = False

    def write(self, data):
        raise AssertionError("HTML success used the text stream")

    def flush(self) -> None:
        raise AssertionError("HTML success flushed the text stream")

    def close(self) -> None:
        self.closed = True


class Rd72IntervalJsonWriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if load_pilot_path() != PUBLIC_PILOT:
            raise AssertionError("pilot path left the checkout")
        cls.shared_args = ["--input", str(PUBLIC_PILOT), "--crr-min", "0.010", "--crr-max", "0.012"]
        cls.candidate_args = ["--input", str(PUBLIC_PILOT), "--candidate-crr-bound", "0.00001"]
        cls.reversed_args = ["--input", str(PUBLIC_PILOT), "--crr-min", "0.012", "--crr-max", "0.010"]
        cls.exclusive_args = ["--input", str(PUBLIC_PILOT), "--candidate-crr-bound", "0.00001", "--crr-min", "0.010"]
        cls.default_args = ["--input", str(PUBLIC_PILOT)]
        cls.shared = _canonical(interval.analyze(PUBLIC_PILOT, "0.010", "0.012"))
        cls.reversed_text = _canonical(interval.analyze(PUBLIC_PILOT, "0.012", "0.010"))
        cls.default = _canonical(interval.analyze(PUBLIC_PILOT, None, None))
        cls.candidate_code, cls.candidate = cls._capture(cls.candidate_args)
        cls.exclusive_code, cls.exclusive = cls._capture(cls.exclusive_args)

    @staticmethod
    def _capture(args: list[str]) -> tuple[int, str]:
        stdout, stderr = StringIO(), StringIO()
        with patch("sys.stdout", new=stdout), patch("sys.stderr", new=stderr):
            code = interval.main(args)
        if stderr.getvalue():
            raise AssertionError(stderr.getvalue())
        return code, stdout.getvalue()

    def _call(self, args: list[str], stdout) -> tuple[int, str, bool]:
        stderr = StringIO()
        with patch("sys.stdout", new=stdout), patch("sys.stderr", new=stderr):
            code = interval.main(args)
            identity = sys.stdout is stdout
        return code, stderr.getvalue(), identity

    def test_public_documents_keep_the_original_bytes(self) -> None:
        self.assertEqual(self.candidate_code, 0)
        self.assertEqual(self.exclusive_code, 2)
        self.assertEqual((_sha256(self.shared), len(self.shared.encode())), (_SHARED_JSON_SHA256, 3646))
        self.assertEqual((_sha256(self.candidate), len(self.candidate.encode())), (_CANDIDATE_JSON_SHA256, 5659))
        self.assertEqual((_sha256(self.default), len(self.default.encode())), (_DEFAULT_JSON_SHA256, 2609))
        self.assertEqual((_sha256(self.reversed_text), len(self.reversed_text.encode())), (_REVERSED_JSON_SHA256, 438))
        self.assertEqual(json.loads(self.shared)["command_status"], "ok")
        self.assertEqual(json.loads(self.candidate)["schema"], "rd72-candidate-crr-sensitivity-1")
        self.assertEqual(json.loads(self.reversed_text)["command_status"], "failed")
        self.assertEqual(json.loads(self.exclusive)["command_status"], "failed")
        self.assertEqual(json.loads(self.default)["scientific_validation"], "unvalidated")

    def test_stringio_and_unused_buffer_receive_the_whole_text(self) -> None:
        cases = (
            ("shared", self.shared_args, self.shared, 0),
            ("candidate", self.candidate_args, self.candidate, 0),
            ("reversed", self.reversed_args, self.reversed_text, 2),
            ("exclusive", self.exclusive_args, self.exclusive, 2),
            ("default", self.default_args, self.default, 0),
        )
        for name, args, expected, status in cases:
            with self.subTest(name=name, stream="StringIO"):
                stdout = StringIO()
                self.assertFalse(hasattr(stdout, "buffer"))
                code, err, identity = self._call(args, stdout)
                self.assertEqual(code, status)
                self.assertEqual(err, "")
                self.assertTrue(identity)
                self.assertFalse(stdout.closed)
                self.assertEqual(stdout.getvalue(), expected)
            with self.subTest(name=name, stream="buffer-ignored"):
                host = _TextWithBuffer()
                code, err, identity = self._call(args, host)
                self.assertEqual((code, err, identity, host.closed), (status, "", True, False))
                self.assertEqual(host.text, expected)
                self.assertEqual(host.buffer.writes, 0)
                self.assertEqual(host.buffer.data, b"")

    def test_one_character_and_thirteen_character_writes_complete(self) -> None:
        cases = (
            ("shared", self.shared_args, self.shared, 0),
            ("candidate", self.candidate_args, self.candidate, 0),
            ("reversed", self.reversed_args, self.reversed_text, 2),
            ("exclusive", self.exclusive_args, self.exclusive, 2),
        )
        for name, args, expected, status in cases:
            for step in (1, 13):
                with self.subTest(name=name, step=step):
                    stream = _TextSink(step=step)
                    code, err, identity = self._call(args, stream)
                    self.assertEqual(code, status)
                    self.assertEqual(err, "")
                    self.assertTrue(identity)
                    self.assertFalse(stream.closed)
                    self.assertTrue(stream.flushed)
                    self.assertEqual(stream.text, expected)
                    self.assertGreater(stream.writes, 1)
                    self.assertEqual(stream.writes, -(-len(expected) // step))

    def test_short_write_then_zero_keeps_one_prefix(self) -> None:
        cases = (
            ("shared", self.shared_args, self.shared),
            ("candidate", self.candidate_args, self.candidate),
            ("reversed", self.reversed_args, self.reversed_text),
            ("exclusive", self.exclusive_args, self.exclusive),
        )
        for name, args, expected in cases:
            with self.subTest(name=name):
                stream = _TextSink(step=13, bad=0, bad_at=2)
                code, err, identity = self._call(args, stream)
                self.assertEqual(code, 1)
                self.assertEqual(err, "")
                self.assertTrue(identity)
                self.assertFalse(stream.closed)
                self.assertEqual(stream.writes, 2)
                self.assertEqual(stream.chunks[0], expected)
                self.assertEqual(stream.chunks[1], expected[13:])
                self.assertEqual(stream.text, expected[:13])

    def test_invalid_returns_exceptions_and_flush_do_not_append_another_object(self) -> None:
        cases = (
            ("shared", self.shared_args, self.shared),
            ("candidate", self.candidate_args, self.candidate),
            ("reversed", self.reversed_args, self.reversed_text),
            ("exclusive", self.exclusive_args, self.exclusive),
        )
        invalid = (0, None, True, False, -1, 10**9, 1.5)
        for name, args, expected in cases:
            for bad in invalid:
                with self.subTest(name=name, bad=bad):
                    stream = _TextSink(bad=bad)
                    code, err, identity = self._call(args, stream)
                    self.assertEqual(code, 1)
                    self.assertEqual(stream.writes, 1)
                    self.assertEqual(stream.text, "")
                    self.assertEqual(stream.chunks, [expected])
                    self.assertFalse(stream.closed)
                    self.assertTrue(identity)
                    self.assertEqual(err, "")
            with self.subTest(name=name, bad="exception"):
                stream = _TextSink(explode=True)
                code, err, identity = self._call(args, stream)
                self.assertEqual((code, stream.writes, stream.text, stream.closed, identity, err),
                                 (1, 1, "", False, True, ""))
            with self.subTest(name=name, bad="flush"):
                stream = _TextSink(flush_error=True)
                code, err, identity = self._call(args, stream)
                self.assertEqual(code, 1)
                self.assertEqual(stream.writes, 1)
                self.assertEqual(stream.text, expected)
                self.assertEqual(stream.text.count(expected.strip()), 1)
                self.assertFalse(stream.closed)
                self.assertTrue(identity)
                self.assertEqual(err, "")

    def test_caller_keeps_the_same_open_stream_and_a_later_call_still_completes(self) -> None:
        cases = (
            ("shared", self.shared_args, self.shared, 0),
            ("candidate", self.candidate_args, self.candidate, 0),
            ("reversed", self.reversed_args, self.reversed_text, 2),
        )
        for name, args, expected, status in cases:
            with self.subTest(name=name):
                stream = _TextSink(step=13, bad=0, bad_at=2)
                stderr = StringIO()
                with patch("sys.stdout", new=stream), patch("sys.stderr", new=stderr):
                    code = interval.main(args)
                    self.assertIs(sys.stdout, stream)
                    self.assertFalse(stream.closed)
                    stream.accept = True
                    self.assertEqual(stream.write("NEXT"), 4)
                self.assertEqual(code, 1)
                self.assertEqual(stderr.getvalue(), "")
                self.assertEqual(stream.text, expected[:13] + "NEXT")
                follow = StringIO()
                again, err, identity = self._call(args, follow)
                self.assertEqual((again, err, identity, follow.closed), (status, "", True, False))
                self.assertEqual(follow.getvalue(), expected)

    def test_platform_newlines_use_the_text_stream(self) -> None:
        lf = _lf_reference(self.shared, _SHARED_JSON_SHA256)
        platform = _platform_text_newline()
        translated = (
            ("\n", _LF_NEWLINE),
            ("\r\n", _CRLF_NEWLINE),
            (None, platform),
        )
        for wrapper_newline, policy in translated:
            with self.subTest(newline=repr(wrapper_newline), policy=repr(policy)):
                expected = _native_from_lf(lf, policy)
                raw = BytesIO()
                wrapper = TextIOWrapper(raw, encoding="utf-8", newline=wrapper_newline)
                code, err, identity = self._call(self.shared_args, wrapper)
                self.assertFalse(wrapper.closed)
                wrapper.flush()
                data = raw.getvalue()
                wrapper.detach()
                self.assertEqual(code, 0)
                self.assertEqual(err, "")
                self.assertTrue(identity)
                self.assertEqual(data, expected)
                self.assertEqual(_inverse_native(data, policy), lf)
                self.assertEqual(_sha256(lf), _SHARED_JSON_SHA256)

    def test_crlf_references_come_from_the_frozen_lf_documents(self) -> None:
        help_text = _help_lf_text()
        rows = (
            (self.shared, _SHARED_JSON_SHA256, _SHARED_JSON_CRLF_SHA256, 3646, 3647),
            (self.default, _DEFAULT_JSON_SHA256, _DEFAULT_JSON_CRLF_SHA256, 2609, 2610),
            (self.reversed_text, _REVERSED_JSON_SHA256, _REVERSED_JSON_CRLF_SHA256, 438, 439),
            (self.candidate, _CANDIDATE_JSON_SHA256, _CANDIDATE_JSON_CRLF_SHA256, 5659, 5660),
            (help_text, _HELP_SHA256, _HELP_CRLF_SHA256, 640, 655),
        )
        for text, lf_digest, crlf_digest, lf_size, crlf_size in rows:
            with self.subTest(lf_digest=lf_digest):
                lf = _lf_reference(text, lf_digest)
                crlf = _native_from_lf(lf, _CRLF_NEWLINE)
                self.assertEqual((_sha256(lf), len(lf)), (lf_digest, lf_size))
                self.assertEqual((_sha256(crlf), len(crlf)), (crlf_digest, crlf_size))
                self.assertEqual(_inverse_native(crlf, _CRLF_NEWLINE), lf)
                self.assertEqual(_native_from_lf(lf, _LF_NEWLINE), lf)
                self.assertNotEqual(crlf, lf)

    def test_html_one_byte_writes_match_the_original_document(self) -> None:
        from tools.qa.rd72_interval_report import render_html

        expected = render_html(interval.analyze(PUBLIC_PILOT, "0.010", "0.012")).encode("utf-8")
        self.assertEqual((_sha256(expected), len(expected)), (_HTML_SHA256, 11440))
        host = _HtmlHost(step=1)
        code, err, identity = self._call(self.shared_args + ["--format", "html"], host)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertTrue(identity)
        self.assertFalse(host.closed)
        self.assertFalse(host.buffer.closed)
        self.assertEqual(host.buffer.data, expected)
        self.assertEqual(host.buffer.writes, len(expected))

    def test_subprocess_stdout_matches_the_original_bytes(self) -> None:
        from tools.qa.rd72_interval_report import render_html

        html = render_html(interval.analyze(PUBLIC_PILOT, "0.010", "0.012")).encode("utf-8")
        self.assertEqual((_sha256(html), len(html)), (_HTML_SHA256, 11440))
        self.assertNotIn(b"\r", html)
        self.assertIn(b"\n", html)
        self.assertNotEqual(_sha256(html.replace(b"\n", b"\r\n")), _HTML_SHA256)
        newline = _platform_text_newline()
        help_text = _help_lf_text()
        columns_before = os.environ.get("COLUMNS")
        cases = (
            ("shared", self.shared_args, 0, self.shared, _SHARED_JSON_SHA256, False),
            ("explicit-json", self.shared_args + ["--format", "json"], 0, self.shared, _SHARED_JSON_SHA256, False),
            ("default", self.default_args, 0, self.default, _DEFAULT_JSON_SHA256, False),
            ("reversed", self.reversed_args, 2, self.reversed_text, _REVERSED_JSON_SHA256, False),
            ("candidate", self.candidate_args, 0, self.candidate, _CANDIDATE_JSON_SHA256, False),
            ("help", ["--help"], 0, help_text, _HELP_SHA256, True),
        )
        for name, args, status, lf_text, digest, pin_columns in cases:
            with self.subTest(name=name, newline=repr(newline)):
                env = None
                if pin_columns:
                    env = os.environ.copy()
                    env["COLUMNS"] = _HELP_COLUMNS
                process = subprocess.run(
                    [sys.executable, "-B", "-m", "tools.qa.rd72_interval", *args],
                    cwd=ROOT,
                    capture_output=True,
                    timeout=60,
                    check=False,
                    env=env,
                )
                errors = _text_stream_errors(
                    process.stdout, process.stderr, process.returncode,
                    lf_text=lf_text, frozen=digest, newline=newline, status=status,
                )
                self.assertEqual(errors, [])
        with self.subTest(name="html"):
            process = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_interval", *self.shared_args, "--format", "html"],
                cwd=ROOT,
                capture_output=True,
                timeout=60,
                check=False,
            )
            self.assertEqual(process.returncode, 0)
            self.assertEqual(process.stderr, b"")
            self.assertEqual(process.stdout, html)
            self.assertEqual(_sha256(process.stdout), _HTML_SHA256)
        self.assertEqual(os.environ.get("COLUMNS"), columns_before)

    def test_both_newline_policies_reject_synthetic_anomalies(self) -> None:
        text = _SYNTHETIC_LF
        frozen = _SYNTHETIC_LF_SHA256
        lf = _lf_reference(text, frozen)
        self.assertEqual(lf, b"alpha\nbeta\n")
        for policy in (_LF_NEWLINE, _CRLF_NEWLINE):
            good = _native_from_lf(lf, policy)
            with self.subTest(policy=repr(policy), case="exact"):
                self.assertEqual(_text_stream_errors(
                    good, b"", 0, lf_text=text, frozen=frozen, newline=policy, status=0,
                ), [])
            other = _CRLF_NEWLINE if policy == _LF_NEWLINE else _LF_NEWLINE
            alien = _native_from_lf(lf, other)
            self.assertNotEqual(alien, good)
            samples = {
                "other-policy": alien,
                "mixed": b"alpha\r\nbeta\n",
                "crcrlf": b"alpha\r\r\nbeta\r\r\n",
                "missing-tail": good[:-len(policy.encode("ascii"))],
                "extra-blank": good + policy.encode("ascii"),
                "wrong-body": good.replace(b"beta", b"BETA", 1),
            }
            broken_translation = {"other-policy", "mixed", "crcrlf"}
            for case, payload in samples.items():
                with self.subTest(policy=repr(policy), case=case):
                    errors = _text_stream_errors(
                        payload, b"", 0, lf_text=text, frozen=frozen, newline=policy, status=0,
                    )
                    self.assertIn("native", errors)
                    if case in broken_translation:
                        self.assertIn("translation", errors)
                    else:
                        self.assertNotIn("translation", errors)
                        self.assertIn("digest", errors)
            with self.subTest(policy=repr(policy), case="returncode"):
                errors = _text_stream_errors(
                    good, b"", 2, lf_text=text, frozen=frozen, newline=policy, status=0,
                )
                self.assertEqual(errors, ["returncode"])
            with self.subTest(policy=repr(policy), case="stderr"):
                errors = _text_stream_errors(
                    good, b"leak", 0, lf_text=text, frozen=frozen, newline=policy, status=0,
                )
                self.assertEqual(errors, ["stderr"])
            with self.subTest(policy=repr(policy), case="swapped-streams"):
                errors = _text_stream_errors(
                    b"", good, 0, lf_text=text, frozen=frozen, newline=policy, status=0,
                )
                self.assertIn("stderr", errors)
                self.assertIn("native", errors)


def _failure_is_quiet(exc: BaseException, message: str) -> bool:
    if exc.args != (message,):
        return False
    if getattr(exc, "filename", None) not in (None, ""):
        return False
    if exc.__cause__ is not None:
        return False
    if exc.__context__ is not None and not exc.__suppress_context__:
        return False
    text = str(exc)
    if text != message:
        return False
    banned = ("/", "\\", _POISON, "stand-in", "{", _PILOT_SHA256, EXPECTED_IDENTITY, "longitudinal")
    return not any(item in text for item in banned)


def _require_quiet(exc: BaseException, message: str) -> None:
    if not _failure_is_quiet(exc, message):
        raise AssertionError("failure exposed a path or original content") from None


class Rd72IntervalPilotSourceTests(unittest.TestCase):
    def test_legacy_choice_uses_memory_standins_only(self) -> None:
        def deny(*args, **kwargs):
            raise AssertionError("legacy helper probed the filesystem")

        order = _LEGACY_CANDIDATE_NAMES
        standins = {name: f"stand-in-{index}".encode("ascii") for index, name in enumerate(order)}
        with (
            patch("os.stat", deny),
            patch("os.lstat", deny),
            patch("os.open", deny),
            patch("io.open", deny),
            patch("builtins.open", deny),
        ):
            available = dict(standins)
            for expected in order:
                with self.subTest(expected=expected):
                    self.assertEqual(legacy_pilot_choice(available), expected)
                    self.assertEqual(available[expected], standins[expected])
                    del available[expected]
            with self.assertRaises(FileNotFoundError) as caught:
                legacy_pilot_choice(available)
            self.assertEqual(legacy_pilot_choice({"checkout": b"stand-in-checkout"}), "checkout")
        _require_quiet(caught.exception, _MISSING)
        self.assertNotIn("legacy_pilot_choice", inspect.getsource(load_pilot_path))

    def test_module_source_names_no_historical_absolute_pilot(self) -> None:
        historical = os.sep.join(("", "data1", "rd72", ""))
        text = Path(__file__).read_text(encoding="utf-8")
        if historical in text:
            raise AssertionError("historical absolute pilot path returned")
        loader = inspect.getsource(load_pilot_path)
        upstream = tuple(name for name in _LEGACY_CANDIDATE_NAMES if name != "checkout")
        for name in upstream:
            if name in loader:
                raise AssertionError("live loader still names an upstream candidate")

    def test_existing_upstream_standins_are_not_probed(self) -> None:
        original = _CHECKOUT_PILOT.read_bytes()
        def deny(*args, **kwargs):
            raise AssertionError("loader consulted the process environment")

        with (
            patch("os.getcwd", deny),
            patch.object(Path, "cwd", deny),
            patch("subprocess.run", deny),
            patch("subprocess.Popen", deny),
            patch("subprocess.check_output", deny),
        ):
            with _stand_in_filesystem(payload=original):
                found = load_pilot_path()
        if found != _CHECKOUT_PILOT:
            raise AssertionError("pilot path left the checkout")
        if hashlib.sha256(found.read_bytes()).hexdigest() != _PILOT_SHA256:
            raise AssertionError(_BAD_BYTES)

    def test_directory_change_keeps_the_checkout_pilot(self) -> None:
        original = _CHECKOUT_PILOT.read_bytes()
        previous = os.getcwd()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in _LEGACY_CANDIDATE_NAMES:
                if relative == "checkout":
                    relative = os.path.join("tools", "qa", "rd72", "pilot.json")
                dest = root / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"stand-in-cwd\n")
            os.chdir(root)
            try:
                with _stand_in_filesystem(payload=original):
                    found = load_pilot_path()
            finally:
                os.chdir(previous)
        if found != _CHECKOUT_PILOT:
            raise AssertionError("pilot path left the checkout")
        if os.getcwd() != previous:
            raise AssertionError("working directory was not restored")

    def test_missing_checkout_does_not_substitute_or_reconstruct(self) -> None:
        original = _CHECKOUT_PILOT.read_bytes()
        with self.assertRaises(FileNotFoundError) as caught:
            with _stand_in_filesystem("missing", original):
                load_pilot_path()
        _require_quiet(caught.exception, _MISSING)
        if not _CHECKOUT_PILOT.is_file():
            raise AssertionError("missing checkout was reconstructed")

    def test_same_identity_different_bytes_are_not_swapped(self) -> None:
        original = _CHECKOUT_PILOT.read_bytes()
        altered = original.replace(b"\n", b"\n ", 1)
        if hashlib.sha256(altered).hexdigest() == _PILOT_SHA256:
            raise AssertionError("fixture did not change the bytes")
        if _pilot_identity(altered) != EXPECTED_IDENTITY:
            raise AssertionError("fixture lost the registered identity")
        if b"\r" in altered or not altered.endswith(b"\n"):
            raise AssertionError("fixture broke the LF checkout")
        with self.assertRaises(ValueError) as caught:
            with _stand_in_filesystem("altered", altered):
                load_pilot_path()
        _require_quiet(caught.exception, _BAD_BYTES)

    def test_crlf_checkout_fails_closed(self) -> None:
        crlf = _CHECKOUT_PILOT.read_bytes().replace(b"\n", b"\r\n")
        with self.assertRaises(ValueError) as caught:
            with _stand_in_filesystem("crlf", crlf):
                load_pilot_path()
        _require_quiet(caught.exception, _NOT_LF)

    def test_unreadable_checkout_hides_the_path(self) -> None:
        original = _CHECKOUT_PILOT.read_bytes()
        with self.assertRaises(OSError) as caught:
            with _stand_in_filesystem("permission", original):
                load_pilot_path()
        _require_quiet(caught.exception, _UNREADABLE)


if __name__ == "__main__":
    unittest.main()
