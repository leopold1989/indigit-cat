"""Stdin design target: one absolute value, impact from the original planner."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa import rd72_design_intent
from tools.qa.rd72_design_intent import main
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
MODULE = ROOT / "tools" / "qa" / "rd72_design_intent.py"
_OUT = "rd72-design-intent-review-1"
_IN = "rd72-design-intent-1"
_TARGET = __import__("re").compile(r"[0-9]+(?:\.[0-9]+)?\Z")
_PROJECTED = rd72_design_intent._PROJECTED
_MARKER = "PRIVATE_RD72_G65_NAME"
_REJECT = {
    code: (
        '{"schema":"rd72-design-intent-review-1","status":"rejected","error":"' + code + '"}\n'
    ).encode("ascii")
    for code in ("invalid_arguments", "invalid_intent", "rejected_proposal", "input_io")
}
_GRAMMAR_CASES = (
    ("mass-kg", "kg", (
        ("1540", "ok"), ("1540.0", "ok"), ("1540.00", "ok"),
        ("1000", "ok"), ("1000.0", "ok"), ("1000.00", "ok"),
        ("1549", "ok"), ("1599", "ok"),
        ("1550", "no-op"), ("1550.0", "no-op"), ("1550.00", "no-op"),
        ("1550.0000000000001", "swallowed"),
        ("1550.000000000000000001", "swallowed"),
        ("1540.000000000000000001", "swallowed"),
        ("1549.999999999999999999", "swallowed"),
        ("1000.000000000000000001", "swallowed"),
        ("1599.999999999999999999", "swallowed"),
        ("999", "outside"), ("999.9", "outside"),
        ("999.9999999999999999999999", "outside"),
        ("2001", "outside"), ("2000.000000000000000001", "outside"),
        ("1600", "strictly"), ("1600.0", "strictly"),
        ("1600.000000000000000001", "strictly"),
        ("1700", "strictly"), ("2000", "strictly"), ("2000.0", "strictly"),
    )),
    ("drag-area-m2", "m^2", (
        ("0.61", "ok"), ("0.610", "ok"), ("0.6100", "ok"), ("0.6400", "ok"),
        ("0", "ok"), ("0.0", "ok"), ("0.00", "ok"), ("0.5", "ok"), ("0.64", "ok"),
        ("0.62", "no-op"), ("0.620", "no-op"), ("0.6200", "no-op"),
        ("0.610000000000000000001", "swallowed"),
        ("0.619999999999999999999", "swallowed"),
        ("0.620000000000000000001", "swallowed"),
        ("0.649999999999999999999", "swallowed"),
        ("-0.01", "sign"), ("-0.000000000000000000001", "sign"),
        ("1.5", "outside"), ("1.000000000000000000001", "outside"),
        ("0.65", "strictly"), ("0.650", "strictly"), ("0.6500", "strictly"),
        ("0.650000000000000000001", "strictly"),
        ("0.7", "strictly"), ("1", "strictly"), ("1.0", "strictly"),
    )),
)
_CANON = (
    ("mass-kg", "kg", "1540"),
    ("drag-area-m2", "m^2", "0.61"),
)


def _intent(parameter: str, target: str, unit: str, **extra: object) -> bytes:
    body = {"schema": _IN, "parameter": parameter, "target": target, "unit": unit, **extra}
    return json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _project(proposal: dict) -> dict:
    return {key: proposal[key] for key in _PROJECTED}


class _Reader:
    def __init__(self, raw: bytes, *, tty: bool = False, fail: bool = False):
        self.raw = raw
        self.tty = tty
        self.fail = fail
        self.reads = 0
        self.limit = None

    def isatty(self) -> bool:
        return self.tty

    def read(self, limit: int) -> bytes:
        self.reads += 1
        self.limit = limit
        if self.fail:
            raise OSError("stdin")
        if self.reads != 1:
            raise AssertionError("second read")
        return self.raw[:limit]


class _Buffer:
    def __init__(self, *, fail: bool = False, short: bool = False):
        self.fail = fail
        self.short = short
        self.chunks: list[bytes] = []

    def write(self, data: bytes) -> int:
        if self.fail:
            raise OSError("stdout")
        self.chunks.append(data)
        return 1 if self.short else len(data)

    def flush(self) -> None:
        if self.fail:
            raise OSError("stdout")


class _Stream:
    def __init__(self, buffer):
        self.buffer = buffer


class DesignIntentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.names = sorted(path.name for path in (ROOT / "tools" / "qa" / "rd72").iterdir())

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    @classmethod
    def tearDownClass(cls) -> None:
        names = sorted(path.name for path in (ROOT / "tools" / "qa" / "rd72").iterdir())
        if names != cls.names:
            raise AssertionError("rd72 directory changed")

    def run_cli(self, args: list[str], raw: bytes, *, env: dict | None = None) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", *args],
            cwd=ROOT, input=raw, capture_output=True, env=env, check=False, timeout=60,
        )

    def run_main(self, args: list[str], raw: bytes, *, reader: _Reader | None = None, out=None, err=None):
        reader = reader or _Reader(raw)
        out = out or _Buffer()
        err = err or _Buffer()
        with patch.object(sys, "stdin", _Stream(reader)), patch.object(sys, "stdout", _Stream(out)), patch.object(sys, "stderr", _Stream(err)):
            code = main(args)
        return code, out, err, reader

    def assert_reject(self, result: subprocess.CompletedProcess[bytes], code: str) -> None:
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, _REJECT[code])
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertNotIn(str(ROOT).encode(), result.stderr)
        self.assertNotIn(b"pilot.json", result.stderr)

    def assert_proposed(self, result: subprocess.CompletedProcess[bytes], raw: bytes, proposal: dict) -> dict:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertLessEqual(len(result.stdout), 8192)
        self.assertTrue(result.stdout.isascii())
        self.assertEqual(result.stdout.count(b"\n"), 1)
        self.assertTrue(result.stdout.endswith(b"\n"))
        text = result.stdout.decode("ascii")
        payload = json.loads(text)
        rendered = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
        self.assertEqual(text, rendered)
        self.assertEqual(payload["schema"], _OUT)
        self.assertEqual(payload["status"], "proposed")
        self.assertEqual(payload["intent_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(set(payload), set(_PROJECTED) | {"schema", "status", "intent_sha256"})
        for key in _PROJECTED:
            self.assertEqual(payload[key], json.loads(json.dumps(proposal[key], allow_nan=False)))
        self.assertNotIn(b"pilot.json", result.stdout)
        self.assertNotIn(b"Traceback", result.stdout)
        self.assertNotIn(str(ROOT).encode(), result.stdout)
        return payload

    def test_source_budget_and_no_solver_entry(self) -> None:
        text = MODULE.read_text(encoding="utf-8")
        count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
        self.assertLessEqual(count, 250)
        for banned in ("subprocess", "Popen", "os.system", "vehicle_cli", "urlopen", "socket", "eval(", "exec("):
            self.assertNotIn(banned, text)
        self.assertIn("mass_kg=target", text)
        self.assertIn("drag_area_m2=target", text)

    def test_both_parameters_match_original_planner(self) -> None:
        for parameter, unit, target in _CANON:
            raw = _intent(parameter, target, unit)
            kwargs = {"mass_kg": target} if parameter == "mass-kg" else {"drag_area_m2": target}
            proposal = propose(PILOT, **kwargs)
            result = self.run_cli(["--input", "tools/qa/rd72/pilot.json"], raw)
            payload = self.assert_proposed(result, raw, proposal)
            self.assertEqual(payload["affected_case_count"], 4)
            self.assertEqual(payload["unchanged_case_count"], 8)
            self.assertEqual(payload["case_count"], 12)
            self.assertEqual(payload["estimated_rows"], 48)
            self.assertEqual(payload["estimated_runs"], 12)
            self.assertEqual(payload["estimated_replays"], 12)
            self.assertEqual(payload["estimated_invocations"], 24)
            self.assertEqual(payload["invocations_started"], 0)
            self.assertEqual(payload["newly_started"], 0)
            self.assertEqual(payload["old_batch_remainder"], 0)
            self.assertFalse(payload["further_runs_authorized"])
            self.assertEqual(payload["results"], "unknown")
            self.assertEqual(payload["scientific_validation"], "unvalidated")
            self.assertFalse(payload["pilot_write_approved"])
            self.assertEqual(payload["original"]["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(payload["original"]["source_sha256"], EXPECTED_SHA256)
            self.assertEqual(payload["original"]["study_id"], "planning_comparison_1216")
            self.assertNotEqual(payload["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(payload["parameter"]["name"], parameter)
            self.assertEqual(payload["parameter"]["unit"], unit)
            stored = payload["parameter"]["absolute_target"]
            self.assertEqual(Decimal(json.dumps(stored)), Decimal(target))
            self.assertNotIn("definition", payload)
            self.assertNotIn("notes", payload)
            self.assertNotIn("input", payload)

    def test_trailing_zero_literals_keep_distinct_bytes(self) -> None:
        pairs = (("mass-kg", "kg", "1540", "1540.0"), ("drag-area-m2", "m^2", "0.61", "0.610"))
        for parameter, unit, plain, padded in pairs:
            with self.subTest(parameter=parameter, padded=padded):
                left = _intent(parameter, plain, unit)
                right = _intent(parameter, padded, unit)
                kwargs_left = {"mass_kg": plain} if parameter == "mass-kg" else {"drag_area_m2": plain}
                kwargs_right = {"mass_kg": padded} if parameter == "mass-kg" else {"drag_area_m2": padded}
                plain_out = self.run_cli(["--input", str(PILOT)], left)
                padded_out = self.run_cli(["--input", str(PILOT)], right)
                plain_body = self.assert_proposed(plain_out, left, propose(PILOT, **kwargs_left))
                padded_body = self.assert_proposed(padded_out, right, propose(PILOT, **kwargs_right))
                self.assertNotEqual(plain_body["intent_sha256"], padded_body["intent_sha256"])
                self.assertEqual(plain_body["study_identity"], padded_body["study_identity"])
                self.assertEqual(Decimal(json.dumps(padded_body["parameter"]["absolute_target"])), Decimal(padded))

    def test_same_meaning_different_bytes_change_only_the_hash(self) -> None:
        raws = (
            _intent("mass-kg", "1540", "kg"),
            json.dumps(
                {"unit": "kg", "target": "1540", "parameter": "mass-kg", "schema": _IN},
                ensure_ascii=True, separators=(",", ":"),
            ).encode("ascii"),
            b'  {"schema": "rd72-design-intent-1", "parameter": "mass-kg", "target": "1540", "unit": "kg"}\n',
        )
        proposal = propose(PILOT, mass_kg="1540")
        hashes = []
        bodies = []
        for raw in raws:
            result = self.run_cli(["--input", str(PILOT)], raw)
            payload = self.assert_proposed(result, raw, proposal)
            hashes.append(payload["intent_sha256"])
            bodies.append({key: payload[key] for key in payload if key != "intent_sha256"})
        self.assertEqual(len(set(hashes)), 3)
        self.assertEqual(bodies[0], bodies[1])
        self.assertEqual(bodies[0], bodies[2])

    def test_filename_difference_is_not_emitted(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        with tempfile.TemporaryDirectory(prefix="rd72-g65-name-") as tmp:
            hidden = Path(tmp) / (_MARKER + ".json")
            hidden.write_bytes(self.pilot_bytes)
            renamed = self.run_cli(["--input", str(hidden)], raw)
            original = self.run_cli(["--input", str(PILOT)], raw)
        self.assertEqual(renamed.returncode, 0, renamed.stderr)
        self.assertEqual(renamed.stdout, original.stdout)
        blob = renamed.stdout + renamed.stderr
        self.assertNotIn(_MARKER.encode(), blob)
        self.assertNotIn(tmp.encode(), blob)
        self.assertNotIn(b"definition", renamed.stdout)

    def test_hash_covers_the_exact_stdin_bytes(self) -> None:
        raw = _intent("drag-area-m2", "0.61", "m^2") + b"\n"
        result = self.run_cli(["--input=tools/qa/rd72/pilot.json"], raw)
        payload = self.assert_proposed(result, raw, propose(PILOT, drag_area_m2="0.61"))
        self.assertEqual(payload["intent_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(payload["affected_case_count"], 4)
        self.assertEqual(payload["estimated_rows"], 48)

    def test_proposal_allow_and_reject_boundaries(self) -> None:
        for parameter, unit, rows in _GRAMMAR_CASES:
            for token, kind in rows:
                with self.subTest(parameter=parameter, token=token, kind=kind):
                    raw = _intent(parameter, token, unit)
                    result = self.run_cli(["--input", str(PILOT)], raw)
                    self.assertNotIn(str(PILOT).encode(), result.stdout + result.stderr)
                    if len(token) > 8:
                        self.assertNotIn(token.encode(), result.stdout + result.stderr)
                    grammatical = token.isascii() and 1 <= len(token) <= 64 and _TARGET.fullmatch(token) is not None
                    if not grammatical:
                        self.assertEqual(kind, "sign")
                        self.assert_reject(result, "invalid_intent")
                        continue
                    if kind == "ok":
                        kwargs = {"mass_kg": token} if parameter == "mass-kg" else {"drag_area_m2": token}
                        payload = self.assert_proposed(result, raw, propose(PILOT, **kwargs))
                        self.assertEqual(payload["affected_case_count"], 4)
                        self.assertEqual(payload["unchanged_case_count"], 8)
                        self.assertEqual(payload["estimated_rows"], 48)
                        self.assertEqual(payload["original"]["study_identity"], EXPECTED_IDENTITY)
                        self.assertEqual(Decimal(json.dumps(payload["parameter"]["absolute_target"])), Decimal(token))
                        continue
                    self.assert_reject(result, "rejected_proposal")

    def test_intent_shape_unit_and_size_rejections(self) -> None:
        core = _intent("mass-kg", "1540", "kg")
        exact = b" " * (4096 - len(core)) + core
        self.assertEqual(len(exact), 4096)
        accepted = self.run_cli(["--input", str(PILOT)], exact)
        self.assert_proposed(accepted, exact, propose(PILOT, mass_kg="1540"))
        oversized = self.run_cli(["--input", str(PILOT)], exact + b" ")
        self.assertEqual(len(exact) + 1, 4097)
        self.assert_reject(oversized, "invalid_intent")
        samples = (
            b"",
            b"   ",
            b"\xef\xbb\xbf" + core,
            b"\xff\xfe" + core,
            b"\x80\x80",
            b"\xff",
            core + b"\xff",
            b'{"a":' * 600 + b"1" + b"}" * 600,
            b"[]",
            b"null",
            b"{}",
            core + core,
            _intent("mass-kg", "1540", "kg", command="vehicle_cli --run"),
            _intent("mass-kg", "1540", "kg", speed="100", power="1", results="known"),
            b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":1540,"unit":"kg"}',
            b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":true,"unit":"kg"}',
            b'{"schema":"rd72-design-intent-1","schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}',
            _intent("mass-kg", "1540", "KG"),
            _intent("mass-kg", "1540", "Kg"),
            _intent("drag-area-m2", "0.61", "kg"),
            _intent("drag-area-m2", "0.61", "m2"),
            _intent("drag-area-m2", "0.61", "M^2"),
            _intent("Mass-kg", "1540", "kg"),
            _intent("mass-kg", "1540kg", "kg"),
            _intent("mass-kg", "1.54e3", "kg"),
            _intent("mass-kg", "+1540", "kg"),
            _intent("mass-kg", "1540.", "kg"),
            _intent("mass-kg", ".61", "kg"),
            _intent("mass-kg", "nan", "kg"),
            _intent("mass-kg", "Infinity", "kg"),
            _intent("mass-kg", "", "kg"),
            _intent("mass-kg", "1" * 65, "kg"),
            b'{"schema": "rd72-design-intent-1", "parameter": {"nested": true}, "target": "1540", "unit": "kg"}',
        )
        for raw in samples:
            with self.subTest(raw=raw[:48]):
                self.assertLessEqual(len(raw), 4096)
                result = self.run_cli(["--input", str(PILOT)], raw)
                self.assert_reject(result, "invalid_intent")
                self.assertNotIn(b"vehicle_cli", result.stderr)
                self.assertNotIn(b"1540kg", result.stderr)

    def test_cli_rejects_duplicates_typos_and_missing_input(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        shapes = (
            [],
            ["--input"],
            ["--in", str(PILOT)],
            ["--inputs", str(PILOT)],
            ["--Input", str(PILOT)],
            ["--help"],
            ["--input", str(PILOT), "--mass-kg", "1540"],
            ["--input", str(PILOT), "--output", "out.json"],
            ["--input", str(PILOT), "--input", str(PILOT)],
            ["--input=" + str(PILOT), "--input", str(PILOT)],
            ["--input", str(PILOT), "--input=" + str(PILOT)],
            ["--input", str(PILOT), "extra"],
        )
        for args in shapes:
            with self.subTest(args=args):
                result = self.run_cli(args, raw)
                self.assert_reject(result, "invalid_arguments")
                self.assertNotIn(b"usage:", result.stderr.lower())
                self.assertNotIn(_MARKER.encode(), result.stderr)

    def test_remote_changed_and_missing_pilot_stay_bounded(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        remote = (
            "\\\\" + _MARKER + "\\share\\pilot.json",
            "//" + _MARKER + "/share/pilot.json",
            "file://" + _MARKER + "/pilot.json",
            "http://" + _MARKER + ".invalid/pilot.json",
            "https://" + _MARKER + ".invalid/pilot.json",
        )
        for item in remote:
            with self.subTest(item=item):
                result = self.run_cli(["--input", item], raw)
                self.assert_reject(result, "rejected_proposal")
                blob = result.stdout + result.stderr
                self.assertNotIn(_MARKER.encode(), blob)
                self.assertNotIn(item.encode(), blob)
                self.assertNotIn(b"1540", blob)
        with tempfile.TemporaryDirectory(prefix="rd72-g65-pilot-") as tmp:
            mutated = Path(tmp) / (_MARKER + ".json")
            original = self.pilot_bytes + b"\n"
            mutated.write_bytes(original)
            missing = Path(tmp) / (_MARKER + "-missing.json")
            result = self.run_cli(["--input", str(mutated)], raw)
            absent = self.run_cli(["--input", str(missing)], raw)
            self.assert_reject(result, "rejected_proposal")
            self.assert_reject(absent, "rejected_proposal")
            self.assertEqual(mutated.read_bytes(), original)
            blob = result.stdout + result.stderr + absent.stdout + absent.stderr
            self.assertNotIn(_MARKER.encode(), blob)
            self.assertNotIn(tmp.encode(), blob)

    def test_environment_does_not_override_schema(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        env = os.environ.copy()
        env["RD72_DESIGN_INTENT_SCHEMA"] = "https://example.invalid/schema"
        env["RD72_MASS_KG"] = "9999"
        result = self.run_cli(["--input", str(PILOT)], raw, env=env)
        payload = self.assert_proposed(result, raw, propose(PILOT, mass_kg="1540"))
        self.assertEqual(payload["schema"], _OUT)
        self.assertEqual(payload["parameter"]["absolute_target"], 1540.0)

    def test_encoding_roundtrip_stays_ascii(self) -> None:
        raw = _intent("drag-area-m2", "0.61", "m^2")
        seen = {}
        for encoding in ("ascii", "utf-8"):
            env = os.environ.copy()
            env.pop("PYTHONUTF8", None)
            env["PYTHONIOENCODING"] = encoding
            result = self.run_cli(["--input", str(PILOT)], raw, env=env)
            payload = self.assert_proposed(result, raw, propose(PILOT, drag_area_m2="0.61"))
            seen[encoding] = payload
        self.assertEqual(seen["ascii"], seen["utf-8"])

    def test_mock_plans_once_and_does_not_write_or_spawn(self) -> None:
        fixture = {key: 0 for key in _PROJECTED}
        fixture["original"] = {"study_id": "synthetic", "study_identity": "abc", "source_sha256": "d" * 64}
        fixture["parameter"] = {"name": "mass-kg", "absolute_target": 1540.0, "unit": "kg"}
        fixture["affected_cases"] = []
        fixture["definition"] = {"secret": "DO_NOT_COPY"}
        fixture["input"] = _MARKER
        fixture["notes"] = ["free text command"]
        raw = _intent("mass-kg", "1540.0", "kg")
        reader = _Reader(raw)
        with patch("tools.qa.rd72_design_intent.propose", return_value=fixture) as planned, patch(
            "tools.design_study.planning.make_plan", side_effect=AssertionError("plan")
        ), patch("builtins.open", side_effect=AssertionError("open")), patch(
            "pathlib.Path.write_bytes", side_effect=AssertionError("write")
        ), patch("pathlib.Path.write_text", side_effect=AssertionError("write")):
            code, out, err, used = self.run_main(["--input", "synthetic-pilot.json"], raw, reader=reader)
        self.assertEqual(code, 0, err.chunks)
        self.assertEqual(err.chunks, [])
        self.assertEqual(planned.call_count, 1)
        self.assertEqual(planned.call_args.args, (Path("synthetic-pilot.json"),))
        self.assertEqual(planned.call_args.kwargs, {"mass_kg": "1540.0"})
        self.assertEqual(used.reads, 1)
        payload = json.loads(b"".join(out.chunks))
        self.assertEqual(payload["status"], "proposed")
        self.assertNotIn("definition", payload)
        self.assertNotIn(_MARKER, json.dumps(payload))
        self.assertNotIn("DO_NOT_COPY", json.dumps(payload))
        self.assertNotIn("free text", json.dumps(payload))
        drag = _intent("drag-area-m2", "0.610", "m^2")
        with patch("tools.qa.rd72_design_intent.propose", return_value=fixture) as planned:
            code, _out, _err, used = self.run_main(["--input", "synthetic-pilot.json"], drag, reader=_Reader(drag))
        self.assertEqual(code, 0)
        self.assertEqual(planned.call_count, 1)
        self.assertEqual(planned.call_args.kwargs, {"drag_area_m2": "0.610"})
        self.assertEqual(used.reads, 1)

    def test_invalid_intent_does_not_plan_or_read_twice(self) -> None:
        samples = (
            b"",
            b"\xef\xbb\xbf" + _intent("mass-kg", "1540", "kg"),
            _intent("mass-kg", "1540", "KG"),
            _intent("mass-kg", "1.54e3", "kg"),
            _intent("mass-kg", "-1", "kg"),
            b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":1540,"unit":"kg","command":"x"}',
            b'{"schema":"x","schema":"x","parameter":"mass-kg","target":"1540","unit":"kg"}',
            _intent("mass-kg", "1" * 65, "kg"),
            exact_oversize(),
        )
        for raw in samples:
            reader = _Reader(raw)
            with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")) as planned, patch(
                "builtins.open", side_effect=AssertionError("open")
            ):
                code, out, err, used = self.run_main(["--input", "synthetic-pilot.json"], raw, reader=reader)
            self.assertEqual(code, 2)
            self.assertEqual(out.chunks, [])
            self.assertEqual(b"".join(err.chunks), _REJECT["invalid_intent"])
            self.assertEqual(planned.call_count, 0)
            self.assertEqual(used.reads, 1)
            self.assertEqual(used.limit, 4097)

    def test_rejected_proposal_is_one_call(self) -> None:
        raw = _intent("mass-kg", "1550", "kg")
        with patch(
            "tools.qa.rd72_design_intent.propose",
            side_effect=StudyError(ErrorCode.INPUT, "$input", "no-op " + _MARKER),
        ) as planned, patch("tools.design_study.planning.make_plan", side_effect=AssertionError("plan")), patch(
            "builtins.open", side_effect=AssertionError("open")
        ):
            code, out, err, used = self.run_main(["--input", str(PILOT)], raw, reader=_Reader(raw))
        self.assertEqual(code, 2)
        self.assertEqual(out.chunks, [])
        self.assertEqual(b"".join(err.chunks), _REJECT["rejected_proposal"])
        self.assertNotIn(_MARKER.encode(), b"".join(err.chunks))
        self.assertEqual(planned.call_count, 1)
        self.assertEqual(planned.call_args.kwargs, {"mass_kg": "1550"})
        self.assertEqual(used.reads, 1)
        self.assertEqual(used.limit, 4097)
        wide = _intent("mass-kg", "1" * 64, "kg")
        with patch(
            "tools.qa.rd72_design_intent.propose",
            side_effect=StudyError(ErrorCode.DOMAIN, "$target", "non-finite"),
        ) as planned:
            code, out, err, used = self.run_main(["--input", str(PILOT)], wide, reader=_Reader(wide))
        self.assertEqual(code, 2)
        self.assertEqual(out.chunks, [])
        self.assertEqual(b"".join(err.chunks), _REJECT["rejected_proposal"])
        self.assertNotIn(b"1" * 64, b"".join(err.chunks))
        self.assertEqual(planned.call_args.kwargs, {"mass_kg": "1" * 64})
        sparse = {"schema": "other"}
        with patch("tools.qa.rd72_design_intent.propose", return_value=sparse):
            code, out, err, _used = self.run_main(["--input", str(PILOT)], raw, reader=_Reader(raw))
        self.assertEqual(code, 2)
        self.assertEqual(out.chunks, [])
        self.assertEqual(b"".join(err.chunks), _REJECT["rejected_proposal"])
        with patch("tools.qa.rd72_design_intent.propose", return_value=[]) as planned:
            code, out, err, _used = self.run_main(["--input", str(PILOT)], raw, reader=_Reader(raw))
        self.assertEqual(code, 2)
        self.assertEqual(b"".join(err.chunks), _REJECT["rejected_proposal"])
        self.assertEqual(planned.call_count, 1)

    def test_arguments_do_not_read_stdin(self) -> None:
        reader = _Reader(_intent("mass-kg", "1540", "kg"))
        with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")):
            code, out, err, used = self.run_main(
                ["--input", str(PILOT), "--input", str(PILOT)], b"", reader=reader
            )
        self.assertEqual(code, 2)
        self.assertEqual(b"".join(err.chunks), _REJECT["invalid_arguments"])
        self.assertEqual(out.chunks, [])
        self.assertEqual(used.reads, 0)

    def test_stdin_io_and_interactive_are_bounded(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        failed = _Reader(raw, fail=True)
        with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")):
            code, out, err, used = self.run_main(["--input", str(PILOT)], raw, reader=failed)
        self.assertEqual(code, 2)
        self.assertEqual(b"".join(err.chunks), _REJECT["input_io"])
        self.assertEqual(out.chunks, [])
        self.assertEqual(used.reads, 1)
        interactive = _Reader(raw, tty=True)
        with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")):
            code, out, err, used = self.run_main(["--input", str(PILOT)], raw, reader=interactive)
        self.assertEqual(code, 2)
        self.assertEqual(b"".join(err.chunks), _REJECT["invalid_intent"])
        self.assertEqual(used.reads, 0)
        missing = _Stream(None)
        with patch.object(sys, "stdin", missing), patch.object(sys, "stderr", _Stream(_Buffer())) as _err, patch.object(
            sys, "stdout", _Stream(_Buffer())
        ):
            code = main(["--input", str(PILOT)])
        self.assertEqual(code, 2)

    def test_write_failure_discards_success(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        fixture = {key: 0 for key in _PROJECTED}
        fixture["original"] = {}
        fixture["parameter"] = {}
        fixture["affected_cases"] = []
        with patch("tools.qa.rd72_design_intent.propose", return_value=fixture):
            code, out, err, _used = self.run_main(
                ["--input", "synthetic-pilot.json"], raw, reader=_Reader(raw), out=_Buffer(fail=True)
            )
        self.assertEqual(code, 1)
        self.assertEqual(out.chunks, [])
        self.assertEqual(err.chunks, [])
        with patch("tools.qa.rd72_design_intent.propose", return_value=fixture):
            code, out, err, _used = self.run_main(
                ["--input", "synthetic-pilot.json"], raw, reader=_Reader(raw), out=_Buffer(short=True)
            )
        self.assertEqual(code, 1)
        self.assertEqual(err.chunks, [])
        huge = dict(fixture)
        huge["results"] = "x" * 9000
        with patch("tools.qa.rd72_design_intent.propose", return_value=huge):
            code, out, err, _used = self.run_main(
                ["--input", "synthetic-pilot.json"], raw, reader=_Reader(raw)
            )
        self.assertEqual(code, 1)
        self.assertEqual(out.chunks, [])
        self.assertEqual(err.chunks, [])
        broken = _Buffer(fail=True)
        with patch.object(sys, "stdin", _Stream(_Reader(b""))), patch.object(sys, "stdout", _Stream(_Buffer())), patch.object(
            sys, "stderr", _Stream(broken)
        ):
            code = main(["--input", str(PILOT)])
        self.assertEqual(code, 1)
        self.assertEqual(broken.chunks, [])

    def test_nonfinite_projection_is_rejected_without_a_stack(self) -> None:
        raw = _intent("mass-kg", "1540", "kg")
        fixture = {key: 0 for key in _PROJECTED}
        fixture["results"] = float("nan")
        with patch("tools.qa.rd72_design_intent.propose", return_value=fixture):
            code, out, err, _used = self.run_main(["--input", str(PILOT)], raw, reader=_Reader(raw))
        self.assertEqual(code, 2)
        self.assertEqual(out.chunks, [])
        self.assertEqual(b"".join(err.chunks), _REJECT["rejected_proposal"])
        self.assertNotIn(b"nan", b"".join(err.chunks).lower())
        self.assertNotIn(b"Traceback", b"".join(err.chunks))


def exact_oversize() -> bytes:
    core = _intent("mass-kg", "1540", "kg")
    return b" " * (4096 - len(core)) + core + b" "
