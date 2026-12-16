"""One operator flag returns the budget review and the four-scenario screen."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa import rd72_design_intent
from tools.qa.rd72_design_intent import main
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256
from tools.qa.rd72_proposal_screen import _project
from tools.qa.rd72_proposal_screen_math import evaluate, recorded

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
MODULE = ROOT / "tools" / "qa" / "rd72_design_intent.py"
DOC = ROOT / "tools" / "qa" / "rd72" / "INTENT_SCREEN.md"
_SCREEN = "rd72-design-intent-screen-1"
_MASS = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
_DRAG = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}'
_MASS_NEAR = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1599","unit":"kg"}'
_DRAG_NEAR = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.64","unit":"m^2"}'
_HISTORICAL = {
    _MASS: "7fa21a4802c8cce3a0eac22db8d9e66d9431038fb3e66c16a8a9153e124e6809",
    _DRAG: "68872836456f5be285f79dcbc80348d6a5f7772e5b8226bafb91ab7cd03b9a23",
}
_REJECT = {
    code: (
        '{"schema":"rd72-design-intent-review-1","status":"rejected","error":"' + code + '"}\n'
    ).encode("ascii")
    for code in ("invalid_arguments", "invalid_intent", "rejected_proposal", "input_io")
}
_CASES = (
    ("mass-kg", "1540", "kg", _MASS, {"mass_kg": "1540"}),
    ("drag-area-m2", "0.61", "m^2", _DRAG, {"drag_area_m2": "0.61"}),
    ("mass-kg", "1599", "kg", _MASS_NEAR, {"mass_kg": "1599"}),
    ("drag-area-m2", "0.64", "m^2", _DRAG_NEAR, {"drag_area_m2": "0.64"}),
)


def _intent(parameter: str, target: str, unit: str) -> bytes:
    body = {"schema": "rd72-design-intent-1", "parameter": parameter, "target": target, "unit": unit}
    return json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("ascii")


class _Reader:
    def __init__(self, raw: bytes, *, fail: bool = False):
        self.raw = raw
        self.fail = fail
        self.reads = 0
        self.limit = None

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


class IntentScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def run_cli(self, args: list[str], raw: bytes) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", *args],
            cwd=ROOT, input=raw, capture_output=True, check=False, timeout=60,
        )

    def run_pipe(self, args: list[str], raw: bytes) -> subprocess.CompletedProcess[bytes]:
        read_fd, write_fd = os.pipe()
        try:
            os.write(write_fd, raw)
            os.close(write_fd)
            write_fd = -1
            return subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", *args],
                cwd=ROOT, stdin=read_fd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=60,
            )
        finally:
            if write_fd >= 0:
                os.close(write_fd)
            os.close(read_fd)

    def run_main(self, args: list[str], raw: bytes, *, reader: _Reader | None = None, out=None, err=None):
        reader = reader or _Reader(raw)
        out = out or _Buffer()
        err = err or _Buffer()
        with patch.object(sys, "stdin", _Stream(reader)), patch.object(sys, "stdout", _Stream(out)), patch.object(
            sys, "stderr", _Stream(err)
        ):
            code = main(args)
        return code, out, err, reader

    def assert_reject(self, result: subprocess.CompletedProcess[bytes], code: str) -> None:
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, _REJECT[code])
        blob = result.stdout + result.stderr
        self.assertNotIn(b"Traceback", blob)
        self.assertNotIn(str(ROOT).encode(), blob)
        self.assertNotIn(b"pilot.json", blob)

    def assert_screen(self, stdout: bytes, raw: bytes, proposal: dict) -> dict:
        self.assertLessEqual(len(stdout), 16384)
        self.assertTrue(stdout.isascii())
        self.assertEqual(stdout.count(b"\n"), 1)
        self.assertTrue(stdout.endswith(b"\n"))
        payload = json.loads(stdout.decode("ascii"))
        rendered = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
        self.assertEqual(stdout.decode("ascii"), rendered)
        self.assertEqual(set(payload), {"schema", "review", "screen"})
        self.assertEqual(payload["schema"], _SCREEN)
        review = json.loads(json.dumps(rd72_design_intent._review(raw, proposal), allow_nan=False))
        screen = json.loads(json.dumps(_project(proposal), allow_nan=False))
        self.assertEqual(payload["review"], review)
        self.assertEqual(payload["screen"], screen)
        self.assertEqual(payload["review"]["intent_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(payload["review"]["original"]["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(payload["screen"]["original_study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(payload["review"]["original"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(payload["screen"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(payload["review"]["study_identity"], payload["screen"]["proposal_study_identity"])
        self.assertNotEqual(payload["review"]["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(payload["review"]["parameter"], payload["screen"]["parameter"])
        self.assertEqual(payload["review"]["affected_case_count"], 4)
        self.assertEqual(payload["review"]["unchanged_case_count"], 8)
        self.assertEqual(payload["review"]["case_count"], 12)
        self.assertEqual(payload["review"]["estimated_rows"], 48)
        self.assertEqual(payload["review"]["estimated_runs"], 12)
        self.assertEqual(payload["review"]["estimated_replays"], 12)
        self.assertEqual(payload["review"]["estimated_invocations"], 24)
        for item in (payload["review"], payload["screen"]):
            self.assertEqual(item["invocations_started"], 0)
            self.assertEqual(item["results"], "unknown")
            self.assertEqual(item["scientific_validation"], "unvalidated")
            self.assertIs(item["further_runs_authorized"], False)
            self.assertIs(item["pilot_write_approved"], False)
        self.assertEqual(payload["review"]["newly_started"], 0)
        self.assertEqual(payload["screen"]["source"], "assumed")
        self.assertEqual(payload["screen"]["scope"], "analytical_initial_road_load_only")
        self.assertEqual(payload["review"]["parameter"]["source"], "assumed")
        rows = payload["screen"]["scenarios"]
        cases = payload["review"]["affected_cases"]
        self.assertEqual(
            {(row["scenario_id"], row["before_case_id"], row["after_case_id"]) for row in rows},
            {(case["scenario_id"], case["before_case_id"], case["after_case_id"]) for case in cases},
        )
        self._assert_evaluate(payload, proposal)
        return payload

    def _assert_evaluate(self, payload: dict, proposal: dict) -> None:
        parameter = payload["screen"]["parameter"]
        name = parameter["name"]
        delta_before = recorded(parameter["baseline"]) - recorded(parameter["previous_override"])
        delta_after = recorded(parameter["baseline"]) - recorded(parameter["absolute_target"])
        definition = proposal["definition"]
        other_name = "drag-area-m2" if name == "mass-kg" else "mass-kg"
        other_id = "lower_drag" if name == "mass-kg" else "lighter"
        candidates = {item["id"]: item for item in definition["candidates"]}
        other_base = definition["baseline"][other_name]["value"]
        other_value = candidates[other_id]["overrides"][other_name]["value"]
        delta_other = recorded(other_base) - recorded(other_value)
        rho = recorded(definition["baseline"]["air-density-kg-m3"]["value"])
        scenarios = {item["id"]: item for item in definition["scenarios"]}
        self.assertEqual({row["scenario_id"] for row in payload["screen"]["scenarios"]}, set(scenarios))
        for row in payload["screen"]["scenarios"]:
            overrides = scenarios[row["scenario_id"]]["overrides"]
            speed = recorded(overrides["initial-speed"]["value"])
            crr = recorded(overrides["rolling-coefficient"]["value"])
            numbers = evaluate(name, delta_before, delta_after, delta_other, speed, crr, rho)
            for key, value in numbers.items():
                self.assertEqual(row[key], value)

    def test_operator_note_has_one_unwritten_example(self) -> None:
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("--include-screen", text)
        self.assertIn("rd72-design-intent-screen-1", text)
        self.assertIn("change_in_saving_W", text)
        self.assertIn("margin_after_W", text)
        self.assertIn("1540", text)
        self.assertIn("0.61", text)
        self.assertIn("1599", text)
        self.assertIn("0.64", text)
        self.assertIn("analytical_initial_road_load_only", text)
        self.assertNotIn("ExecutionPolicy", text)
        self.assertNotIn("Bypass", text)
        self.assertNotIn("Out-File", text)
        self.assertIn("不创建文件", text)

    def test_default_stdout_keeps_the_historical_contract(self) -> None:
        for raw, digest in _HISTORICAL.items():
            result = self.run_cli(["--input", str(PILOT)], raw)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            self.assertLessEqual(len(result.stdout), 8192)
            self.assertEqual(hashlib.sha256(result.stdout).hexdigest(), digest)
            self.assertNotIn(b"rd72-design-intent-screen-1", result.stdout)
            payload = json.loads(result.stdout.decode("ascii"))
            self.assertEqual(payload["schema"], "rd72-design-intent-review-1")
            self.assertEqual(set(payload), set(rd72_design_intent._PROJECTED) | {"schema", "status", "intent_sha256"})
        blank = self.run_cli(["--input", str(PILOT)], b"")
        flagged = self.run_cli(["--include-screen", "--input", str(PILOT)], b"")
        self.assert_reject(blank, "invalid_intent")
        self.assert_reject(flagged, "invalid_intent")
        self.assertEqual(blank.stderr, flagged.stderr)

    def test_public_and_near_baseline_cases_share_one_proposal(self) -> None:
        for parameter, target, _unit, raw, call in _CASES:
            with self.subTest(target=target):
                proposal = propose(PILOT, **call)
                args = ["--input", str(PILOT), "--include-screen"]
                piped = self.run_pipe(args, raw)
                self.assertEqual(piped.returncode, 0, piped.stderr)
                self.assertEqual(piped.stderr, b"")
                payload = self.assert_screen(piped.stdout, raw, proposal)
                again = self.run_cli(["--include-screen", "--input", str(PILOT)], raw)
                self.assertEqual(again.stdout, piped.stdout)
                self.assertEqual(again.stderr, b"")
                self.assertEqual(payload["review"]["parameter"]["name"], parameter)
                self.assertEqual(payload["review"]["parameter"]["absolute_target"], proposal["parameter"]["absolute_target"])
                stronger = payload["review"]["parameter"]["absolute_target"] < payload["review"]["parameter"]["previous_override"]
                changes = [row["change_in_saving_W"] for row in payload["screen"]["scenarios"]]
                after = [row["after_saving_W"] for row in payload["screen"]["scenarios"]]
                self.assertTrue(all(item > 0 for item in after))
                self.assertTrue(all(item > 0 for item in changes) if stronger else all(item < 0 for item in changes))
        mass = json.loads(self.run_pipe(["--include-screen", "--input", str(PILOT)], _MASS).stdout.decode("ascii"))
        high = next(row for row in mass["screen"]["scenarios"] if row["scenario_id"] == "v100_rr10")
        self.assertGreater(high["change_in_saving_W"], 0)
        self.assertLess(high["margin_after_W"], 0)
        self.assertEqual(high["preferred_after"], "lower_drag")
        drag = json.loads(self.run_pipe(["--include-screen", "--input", str(PILOT)], _DRAG_NEAR).stdout.decode("ascii"))
        drag_high = next(row for row in drag["screen"]["scenarios"] if row["scenario_id"] == "v100_rr10")
        self.assertLess(drag_high["change_in_saving_W"], 0)
        self.assertEqual(drag_high["preferred_after"], "lighter")
        self.assertGreater(drag_high["after_saving_W"], 0)

    def test_critical_neighbors_keep_exact_preference(self) -> None:
        def row_for(target: str, scenario: str, *, drag: bool = False) -> dict:
            parameter = "drag-area-m2" if drag else "mass-kg"
            unit = "m^2" if drag else "kg"
            result = self.run_cli(["--include-screen", "--input", str(PILOT)], _intent(parameter, target, unit))
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout.decode("ascii"))
            return next(row for row in payload["screen"]["scenarios"] if row["scenario_id"] == scenario)

        low = row_for("1547", "v60_rr10")
        high = row_for("1548", "v60_rr10")
        self.assertEqual((low["preferred_after"], low["preference_changed"]), ("lighter", True))
        self.assertEqual((high["preferred_after"], high["preference_changed"]), ("lower_drag", False))
        self.assertGreater(low["margin_after_W"], 0)
        self.assertLess(high["margin_after_W"], 0)
        near = row_for("1547.951984962585", "v60_rr10")
        self.assertEqual(near["preferred_after"], "lower_drag")
        self.assertNotEqual(near["preferred_after"], "tie")
        self.assertLess(near["margin_after_W"], 0)
        self.assertEqual(round(near["after_saving_W"], 6), round(near["other_saving_W"], 6))
        drag_low = row_for("0.615", "v60_rr12", drag=True)
        drag_high = row_for("0.616", "v60_rr12", drag=True)
        self.assertEqual(drag_low["preferred_after"], "lower_drag")
        self.assertEqual(drag_high["preferred_after"], "lighter")

    def test_rejected_neighbors_duplicate_flags_and_stdin_options(self) -> None:
        pilot = ["--include-screen", "--input", str(PILOT)]
        for parameter, target, unit in (
            ("mass-kg", "1550", "kg"),
            ("mass-kg", "1600", "kg"),
            ("mass-kg", "999", "kg"),
            ("drag-area-m2", "0.62", "m^2"),
            ("drag-area-m2", "0.65", "m^2"),
            ("drag-area-m2", "1.5", "m^2"),
        ):
            with self.subTest(target=target):
                result = self.run_cli(pilot, _intent(parameter, target, unit))
                self.assert_reject(result, "rejected_proposal")
                self.assertNotIn(target.encode("ascii"), result.stderr)
        for raw in (
            b"",
            b"   ",
            b"\n",
            b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg","include-screen":true}',
            b'{"schema":"rd72-design-proposal-1","parameter":"mass-kg","target":"1540","unit":"kg"}',
            b'{"schema":"rd72-design-intent-1","parameter":{"schema":"rd72-design-proposal-1"},"target":"1540","unit":"kg"}',
            b'{"schema":"rd72-design-intent-1","schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}',
        ):
            with self.subTest(raw=raw[:48]):
                result = self.run_cli(pilot, raw)
                self.assert_reject(result, "invalid_intent")
        shapes = (
            ["--include-screen", "--include-screen", "--input", str(PILOT)],
            ["--include-screen=true", "--input", str(PILOT)],
            ["--include-screen=false", "--input", str(PILOT)],
            ["--include-screen=0", "--input", str(PILOT)],
            ["--include", "--input", str(PILOT)],
            ["--include-scree", "--input", str(PILOT)],
            ["--Include-screen", "--input", str(PILOT)],
            ["--input", str(PILOT), "--include-screen", "true"],
            ["--input", str(PILOT), "--input", str(PILOT), "--include-screen"],
            ["--include-screen", "--input", str(PILOT), "--mass-kg", "1540"],
        )
        for args in shapes:
            with self.subTest(args=args):
                result = self.run_cli(args, _MASS)
                self.assert_reject(result, "invalid_arguments")
                self.assertNotIn(b"1540", result.stderr)

    def test_exact_bytes_one_propose_and_one_read(self) -> None:
        raw = _MASS + b"\r\n"
        proposal = propose(PILOT, mass_kg="1540")
        seen: list[dict] = []
        projected: list[dict] = []

        def spy(*args, **kwargs):
            value = propose(*args, **kwargs)
            seen.append(value)
            return value

        def spy_project(item):
            projected.append(item)
            return _project(item)

        reader = _Reader(raw)
        with patch("tools.qa.rd72_design_intent.propose", spy), patch(
            "tools.qa.rd72_design_intent._project", spy_project
        ), patch("tools.qa.rd72_proposal_screen.propose", side_effect=AssertionError("second propose")), patch(
            "pathlib.Path.write_bytes", side_effect=AssertionError("write")
        ), patch("pathlib.Path.write_text", side_effect=AssertionError("write")):
            code, out, err, used = self.run_main(["--include-screen", "--input", str(PILOT)], raw, reader=reader)
        self.assertEqual(code, 0, err.chunks)
        self.assertEqual(err.chunks, [])
        self.assertEqual(len(seen), 1)
        self.assertEqual(len(projected), 1)
        self.assertIs(projected[0], seen[0])
        self.assertEqual(used.reads, 1)
        self.assertEqual(used.limit, 4097)
        payload = self.assert_screen(b"".join(out.chunks), raw, proposal)
        self.assertEqual(payload["review"]["intent_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertNotEqual(payload["review"]["intent_sha256"], hashlib.sha256(_MASS).hexdigest())

    def test_default_mode_does_not_project_and_arguments_do_not_read(self) -> None:
        reader = _Reader(_MASS)
        with patch("tools.qa.rd72_design_intent._project", side_effect=AssertionError("screen")):
            code, out, err, used = self.run_main(["--input", str(PILOT)], _MASS, reader=reader)
        self.assertEqual(code, 0, err.chunks)
        self.assertEqual(hashlib.sha256(b"".join(out.chunks)).hexdigest(), _HISTORICAL[_MASS])
        self.assertEqual(used.reads, 1)
        for args in (
            ["--include-screen", "--include-screen", "--input", str(PILOT)],
            ["--include-screen=true", "--input", str(PILOT)],
            ["--include", "--input", str(PILOT)],
        ):
            idle = _Reader(_MASS)
            with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")):
                code, out, err, used = self.run_main(args, _MASS, reader=idle)
            self.assertEqual(code, 2)
            self.assertEqual(out.chunks, [])
            self.assertEqual(b"".join(err.chunks), _REJECT["invalid_arguments"])
            self.assertEqual(used.reads, 0)
        nested = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg","proposal":{}}'
        samples = (b"", b" ", nested, _MASS + b'{"schema":"rd72-design-proposal-1"}')
        for raw in samples:
            used_reader = _Reader(raw)
            with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")) as planned:
                code, out, err, used = self.run_main(
                    ["--include-screen", "--input", str(PILOT)], raw, reader=used_reader
                )
            self.assertEqual(code, 2)
            self.assertEqual(out.chunks, [])
            self.assertEqual(b"".join(err.chunks), _REJECT["invalid_intent"])
            self.assertEqual(planned.call_count, 0)
            self.assertEqual(used.reads, 1)
            self.assertEqual(used.limit, 4097)

    def test_missing_identity_and_exceptions_do_not_emit_review_only(self) -> None:
        proposal = propose(PILOT, mass_kg="1540")
        review_only = json.dumps(
            rd72_design_intent._review(_MASS, proposal), ensure_ascii=True, sort_keys=True, separators=(",", ":")
        ).encode("ascii")

        def mismatch(item):
            payload = _project(item)
            payload["original_study_identity"] = "0" * 64
            return payload

        def empty(_item):
            return {}

        def boom(_item):
            raise RuntimeError(str(PILOT) + " marker 1540")

        def study(_item):
            raise StudyError(ErrorCode.INPUT, str(PILOT), "marker 1540")

        def nonfinite(item):
            payload = _project(item)
            payload["pad"] = float("nan")
            return payload

        def odd(item):
            payload = _project(item)
            payload["pad"] = object()
            return payload

        for project in (mismatch, empty, boom, study, nonfinite, odd):
            with patch("tools.qa.rd72_design_intent.propose", return_value=proposal) as planned, patch(
                "tools.qa.rd72_design_intent._project", project
            ):
                code, out, err, used = self.run_main(
                    ["--include-screen", "--input", str(PILOT)], _MASS, reader=_Reader(_MASS)
                )
            self.assertEqual(code, 2)
            self.assertEqual(out.chunks, [])
            self.assertEqual(b"".join(err.chunks), _REJECT["rejected_proposal"])
            blob = b"".join(err.chunks)
            self.assertNotIn(review_only, blob)
            self.assertNotIn(b"1540", blob)
            self.assertNotIn(b"pilot.json", blob)
            self.assertNotIn(b"Traceback", blob)
            self.assertNotIn(b"nan", blob.lower())
            self.assertEqual(planned.call_count, 1)
            self.assertEqual(used.reads, 1)

    def test_output_bound_and_short_write_leave_no_success(self) -> None:
        proposal = propose(PILOT, mass_kg="1540")
        base = _project(proposal)
        review = rd72_design_intent._review(_MASS, proposal)

        def dumped(pad: str) -> bytes:
            payload = dict(base)
            payload["pad"] = pad
            body = {"schema": _SCREEN, "review": review, "screen": payload}
            return (
                json.dumps(body, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
            ).encode("ascii")

        lo, hi = 0, 20000
        while lo < hi:
            mid = (lo + hi) // 2
            if len(dumped("a" * mid)) < 16384:
                lo = mid + 1
            else:
                hi = mid
        exact = "a" * lo
        over = "a" * (lo + 1)
        self.assertEqual(len(dumped(exact)), 16384)
        self.assertEqual(len(dumped(over)), 16385)

        def project_pad(pad: str):
            def project(_item):
                payload = dict(base)
                payload["pad"] = pad
                return payload

            return project

        with patch("tools.qa.rd72_design_intent.propose", return_value=proposal), patch(
            "tools.qa.rd72_design_intent._project", project_pad(exact)
        ):
            code, out, err, _used = self.run_main(["--include-screen", "--input", str(PILOT)], _MASS)
        self.assertEqual(code, 0, err.chunks)
        self.assertEqual(b"".join(out.chunks), dumped(exact))
        self.assertEqual(err.chunks, [])
        with patch("tools.qa.rd72_design_intent.propose", return_value=proposal), patch(
            "tools.qa.rd72_design_intent._project", project_pad(over)
        ):
            code, out, err, _used = self.run_main(["--include-screen", "--input", str(PILOT)], _MASS)
        self.assertEqual(code, 1)
        self.assertEqual(out.chunks, [])
        self.assertEqual(err.chunks, [])
        self.assertNotIn(b"rd72-design-intent-review-1", b"".join(out.chunks))
        with patch("tools.qa.rd72_design_intent.propose", return_value=proposal), patch(
            "tools.qa.rd72_design_intent._project", lambda _item: base
        ):
            code, out, err, _used = self.run_main(
                ["--include-screen", "--input", str(PILOT)], _MASS, out=_Buffer(short=True)
            )
        self.assertEqual(code, 1)
        self.assertEqual(err.chunks, [])
        with patch("tools.qa.rd72_design_intent.propose", return_value=proposal), patch(
            "tools.qa.rd72_design_intent._project", lambda _item: base
        ):
            code, out, err, _used = self.run_main(
                ["--include-screen", "--input", str(PILOT)], _MASS, out=_Buffer(fail=True)
            )
        self.assertEqual(code, 1)
        self.assertEqual(out.chunks, [])
        self.assertEqual(err.chunks, [])
