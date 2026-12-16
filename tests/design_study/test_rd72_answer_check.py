"""Offline tests for tools.qa.rd72_answer_check (RD72-G14)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal, Inexact, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN, localcontext
from io import StringIO
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from tests.design_study.test_replay import REPRODUCED
from tests.design_study.test_road_load import create_study
from tools.design_study import replay
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load_brief import print_road_load_brief
from tools.qa import rd72_answer_check as checker
from tools.qa.rd72_answer_input import MAX_ANSWER_BYTES, AnswerInputError, parse_answer_text


class Rd72AnswerCheckTests(unittest.TestCase):
    def study(self, *, forces=None):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return create_study(Path(temp.name), forces=forces)

    def brief(self, study: Path) -> dict:
        chunks: list[str] = []
        print_road_load_brief(study, lambda text, _n: chunks.append(text))
        return json.loads(chunks[0])

    def digest(self, study: Path) -> str:
        h = hashlib.sha256()
        for path in sorted(study.rglob("*")):
            if path.is_file():
                h.update(path.relative_to(study).as_posix().encode())
                h.update(path.read_bytes())
        return h.hexdigest()

    def answer(self, brief: dict, assertions: list) -> dict:
        return {
            "schema": "rd72-answer-check-1",
            "study_identity": brief["study_identity"],
            "index_sha256": brief["index_sha256"],
            "assertions": assertions,
        }

    def run_cli(self, study: Path, payload: dict | str, *, extra_args=()):
        before = self.digest(study)
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("subprocess.Popen", side_effect=AssertionError("spawn")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            answer_arg = json.dumps(payload) if isinstance(payload, dict) else payload
            code = checker.main(["--study", str(study), "--answer", answer_arg, *extra_args])
        self.assertEqual(self.digest(study), before)
        for stream in (stdout.getvalue(), stderr.getvalue()):
            self.assertNotIn(str(study), stream)
            self.assertNotIn(study.as_posix(), stream)
        return code, stdout.getvalue(), stderr.getvalue()

    def replay_all(self, study: Path, *, mismatch=False, stop_after=None):
        cancel = Event()
        solver = study.parent / "vehicle_cli.exe"
        solver.write_bytes(b"x")
        solver_hash = json.loads((study / "execution.json").read_bytes())["solver_sha256"]
        calls = 0

        def fake_process(argv, directory, environment, budget, owned_root, **kwargs):
            nonlocal calls
            calls += 1
            if stop_after is not None and calls == stop_after:
                cancel.set()
            text = REPRODUCED
            if mismatch:
                text = text.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace(
                    "REPRODUCED", "MISMATCH"
                )
            (directory / "stdout.log").write_text(text, encoding="utf-8")
            (directory / "stderr.log").write_bytes(b"")
            state = ExecutionStatus.FAILED if mismatch else ExecutionStatus.COMPLETED
            return ProcessReceipt(
                argv, str(directory), environment, state, 1,
                "2026-10-24T00:00:00+00:00", "2026-10-24T00:00:00+00:00",
                0.01, int(mismatch), True, "",
            )

        with (
            patch.object(replay, "file_sha256", return_value=solver_hash),
            patch.object(replay, "run_process", side_effect=fake_process),
            patch("subprocess.Popen", side_effect=AssertionError("native")),
        ):
            replay.replay_study(study, solver, cancel=cancel)

    def with_receipts(self, study: Path, brief: dict, receipts: list):
        """CLI against a synthetic brief receipt list; study bytes stay unchanged."""
        payload_brief = dict(brief)
        payload_brief["replay"] = dict(brief.get("replay") or {})
        payload_brief["replay"]["receipts"] = receipts
        payload_brief["replay"]["status"] = "receipt_verified" if receipts else "not_checked"

        def fake_load(_study: Path) -> dict:
            return payload_brief

        return fake_load

    def test_supported_preferred_and_exact_saving(self):
        study = self.study()
        brief = self.brief(study)
        row = brief["comparisons"][0]
        payload = self.answer(brief, [
            {"id": "p", "type": "preferred", "scenario_id": row["scenario_id"], "value": row["preferred"]},
            {
                "id": "s",
                "type": "saving_W",
                "scenario_id": row["scenario_id"],
                "candidate_id": "lighter",
                "value": row["savings_W"]["lighter"],
            },
            {"id": "i", "type": "index_numerical_reproduction", "value": "not_checked"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual((code, err), (0, ""))
        body = json.loads(out)
        self.assertEqual({r["verdict"] for r in body["results"]}, {"supported"})

    def test_wrong_scenario_and_identity_errors(self):
        study = self.study()
        brief = self.brief(study)
        payload = self.answer(brief, [
            {"id": "p", "type": "preferred", "scenario_id": "no-such", "value": "lighter"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "insufficient")

        bad = dict(payload)
        bad["study_identity"] = "0" * 64
        code, out, err = self.run_cli(study, bad)
        self.assertEqual(code, 2)
        self.assertIn("study_identity", err)

    def test_display_rounding_and_negative_saving(self):
        study = self.study()
        brief = self.brief(study)
        row = brief["comparisons"][0]
        value = row["savings_W"]["lighter"]
        payload = self.answer(brief, [{
            "id": "d",
            "type": "saving_W",
            "scenario_id": row["scenario_id"],
            "candidate_id": "lighter",
            "value": value + 0.04,
            "display_decimals": 1,
        }])
        # 1 decimal place may or may not match; force exact display match:
        display = float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN))
        payload["assertions"][0]["value"] = display
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 0)
        refs = json.loads(out)["results"][0]["refs"]
        self.assertIn("saving_W_unrounded", refs)

        payload["assertions"][0] = {
            "id": "n",
            "type": "saving_W",
            "scenario_id": row["scenario_id"],
            "candidate_id": "lighter",
            "value": -abs(value) - 1.0,
        }
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "contradicted")

    def test_true_tie_and_unknown_not_guessed(self):
        # Fixture default includes a tie_boundary finding; pick a tie preferred if any.
        study = self.study()
        brief = self.brief(study)
        ties = [row for row in brief["comparisons"] if row["preferred"] == "tie"]
        if ties:
            row = ties[0]
            payload = self.answer(brief, [
                {"id": "t", "type": "preferred", "scenario_id": row["scenario_id"], "value": "lighter"},
            ])
            code, out, err = self.run_cli(study, payload)
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["results"][0]["verdict"], "contradicted")

        # Missing CSV → preferred unknown → insufficient if claiming a winner
        from tools.design_study.integrity import inspect_study
        missing = next(case for case in inspect_study(study).cases if case.candidate_id == "baseline")
        (study / missing.csv.path).unlink()
        brief2 = self.brief(study)
        row = next(r for r in brief2["comparisons"] if r["scenario_id"] == missing.scenario_id)
        self.assertEqual(row["preferred"], "unknown")
        payload = self.answer(brief2, [
            {"id": "u", "type": "preferred", "scenario_id": row["scenario_id"], "value": "lighter"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "insufficient")

    def test_receipt_states_and_no_receipt(self):
        study = self.study()
        brief = self.brief(study)
        payload = self.answer(brief, [
            {"id": "r", "type": "replay_receipt_state", "value": "reproduced"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "insufficient")

        self.replay_all(study)
        brief = self.brief(study)
        payload = self.answer(brief, [
            {"id": "r", "type": "replay_receipt_state", "value": "reproduced"},
            {"id": "i", "type": "index_numerical_reproduction", "value": "not_checked"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 0)
        # Scientific extrapolation refused
        with self.assertRaises(AnswerInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-answer-check-1",
                "study_identity": brief["study_identity"],
                "index_sha256": brief["index_sha256"],
                "assertions": [{"id": "x", "type": "fuel_l_per_100km", "value": 6.0}],
            }))

    def test_input_rejects_bool_dupes_nonfinite_and_paths(self):
        with self.assertRaises(AnswerInputError):
            parse_answer_text('{"schema":"rd72-answer-check-1","schema":"x"}')
        identity = "a" * 64
        index = "b" * 64
        with self.assertRaises(AnswerInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-answer-check-1",
                "study_identity": identity,
                "index_sha256": index,
                "assertions": [{
                    "id": "s", "type": "saving_W", "scenario_id": "s",
                    "candidate_id": "lighter", "value": True,
                }],
            }))
        with self.assertRaises(AnswerInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-answer-check-1",
                "study_identity": identity,
                "index_sha256": index,
                "assertions": [{
                    "id": "s", "type": "saving_W", "scenario_id": "s",
                    "candidate_id": "lighter", "value": float("nan"),
                }],
            }))

    def test_g20_root_index_and_display_integrity(self):
        study = self.study()
        brief = self.brief(study)
        row = brief["comparisons"][0]
        value = row["savings_W"]["lighter"]
        display = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
        # Extra digit beyond display must not pass by double-rounding.
        bad = self.answer(brief, [{
            "id": "bad",
            "type": "saving_W",
            "scenario_id": row["scenario_id"],
            "candidate_id": "lighter",
            "value": float(display) + 0.001,
            "display_decimals": 2,
        }])
        code, out, err = self.run_cli(study, bad)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "contradicted")
        good = self.answer(brief, [{
            "id": "good",
            "type": "saving_W",
            "scenario_id": row["scenario_id"],
            "candidate_id": "lighter",
            "value": float(display),
            "display_decimals": 2,
        }])
        self.assertEqual(self.run_cli(study, good)[0], 0)

        omitted = {
            "schema": "rd72-answer-check-1",
            "study_identity": brief["study_identity"],
            "assertions": [{"id": "p", "type": "preferred", "scenario_id": row["scenario_id"], "value": row["preferred"]}],
        }
        with self.assertRaises(AnswerInputError):
            parse_answer_text(json.dumps(omitted))
        polluted = self.answer(brief, [{"id": "p", "type": "preferred", "scenario_id": row["scenario_id"], "value": row["preferred"]}])
        polluted["scientific_validation"] = "validated"
        code, out, err = self.run_cli(study, polluted)
        self.assertEqual(code, 2)
        self.assertIn("unknown root", err)

    def saving_answer(self, brief, *, scenario="s20-10", decimals=None):
        assertion = {"id": "saving", "type": "saving_W", "scenario_id": scenario,
                     "candidate_id": "lighter", "value": "number-placeholder"}
        if decimals is not None:
            assertion["display_decimals"] = decimals
        return json.dumps(self.answer(brief, [assertion]), ensure_ascii=False)

    def assert_input_error(self, study, answer, reason, *, extra_args=()):
        code, out, err = self.run_cli(study, answer, extra_args=extra_args)
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("Traceback", err)
        self.assertNotIn("C8-DO-NOT-ECHO", err)
        self.assertLess(len(err), 240)
        error = json.loads(err)["error"]
        self.assertEqual(error["code"], "input")
        self.assertIn(reason, error["reason"])

    def test_adjacent_decimal_literals_and_exact_display(self):
        study = self.study()
        brief = self.brief(study)
        row = next(row for row in brief["comparisons"] if row["scenario_id"] == "s20-10")
        actual = row["savings_W"]["lighter"]
        exact = str(actual)
        rounded = format(Decimal(exact).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN), "f")
        tiny_tail = "000000000000000000001"
        scenarios = (
            (None, exact, 0, "supported"),
            (None, exact + tiny_tail, 1, "contradicted"),
            (2, rounded, 0, "supported"),
            (2, str(float(rounded)), 0, "supported"),
            (2, rounded + tiny_tail, 1, "contradicted"),
        )
        for decimals, literal, wanted_code, verdict in scenarios:
            with self.subTest(decimals=decimals, literal=literal):
                answer = self.saving_answer(brief, decimals=decimals).replace('"number-placeholder"', literal)
                code, out, err = self.run_cli(study, answer)
                self.assertEqual((code, err), (wanted_code, ""))
                body = json.loads(out)
                self.assertEqual(body["schema"], "rd72-answer-check-result-1")
                self.assertEqual(body["scientific_validation"], "unvalidated")
                self.assertEqual(body["index_sha256"], brief["index_sha256"])
                result = body["results"][0]
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["refs"]["saving_W_unrounded"], actual)
                self.assertEqual(result["refs"]["unit"], "W")
                if decimals is not None:
                    self.assertEqual(result["refs"]["saving_W_display"], rounded)

        self.assertEqual(rounded, "20.00")
        self.assertEqual(row["savings_W"]["lower_drag"], 20.0)
        payload = self.answer(brief, [{"id": "winner", "type": "preferred", "scenario_id": "s20-10",
                                       "value": "lower_drag"}])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["results"][0]["refs"]["preferred"], "lower_drag")

    def test_tiny_numbers_do_not_become_zero(self):
        study = self.study(forces=lambda _config: (-20, -20))
        brief = self.brief(study)
        for decimals in (None, 2):
            with self.subTest(decimals=decimals):
                answer = self.saving_answer(brief, decimals=decimals).replace('"number-placeholder"', "1e-1000000")
                code, out, err = self.run_cli(study, answer)
                self.assertEqual((code, err), (1, ""))
                result = json.loads(out)["results"][0]
                self.assertEqual((result["verdict"], result["refs"]["saving_W_unrounded"]), ("contradicted", 0))

    def test_decimal_comparison_is_independent_of_active_context(self):
        study = self.study()
        brief = self.brief(study)
        answer = self.saving_answer(brief, decimals=2).replace('"number-placeholder"', "20.00")
        with localcontext(prec=1, rounding=ROUND_DOWN, Emin=-1, Emax=1) as active:
            active.traps[Inexact] = True
            active.traps[InvalidOperation] = False
            saved = repr(active)
            code, out, err = self.run_cli(study, answer)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["results"][0]["refs"]["saving_W_display"], "20.00")
            oversized_exponent = answer.replace("20.00", "1e-999999999999999999999999")
            self.assert_input_error(study, oversized_exponent, "number")
            self.assertEqual(repr(active), saved)

    def test_oversized_numbers_and_malformed_inputs_have_bounded_errors(self):
        study = self.study()
        brief = self.brief(study)
        template = self.saving_answer(brief, decimals=2)
        for literal, reason in (
            ("1e100", "magnitude"), ("-1e100", "magnitude"), ("9" * 310, "magnitude"),
            ("9" * 5000, "integer"), ("NaN", "finite"), ("Infinity", "finite"),
            ("1e-999999999999999999999999", "number"), ("01", "invalid JSON"),
        ):
            with self.subTest(reason=reason, length=len(literal)):
                self.assert_input_error(study, template.replace('"number-placeholder"', literal), reason)
        # Pre-parse nesting bound: same diagnostic on Linux and Windows for deep containers.
        self.assert_input_error(study, "[" * 3000 + "]" * 3000, "structure too deep")
        self.assert_input_error(study, "{" * 3000 + "}" * 3000, "structure too deep")
        nested_obj = "[" + "{" * 40 + "}" * 40 + "]"
        self.assert_input_error(study, nested_obj, "structure too deep")
        # Boundary: depth == MAX_STRUCTURE_DEPTH is accepted by the scanner (root type may still fail).
        from tools.qa.rd72_answer_input import MAX_STRUCTURE_DEPTH

        at_limit = "[" * MAX_STRUCTURE_DEPTH + "]" * MAX_STRUCTURE_DEPTH
        self.assert_input_error(study, at_limit, "answer root must be an object")
        over_limit = "[" * (MAX_STRUCTURE_DEPTH + 1) + "]" * (MAX_STRUCTURE_DEPTH + 1)
        self.assert_input_error(study, over_limit, "structure too deep")
        # Brackets inside strings must not count toward nesting depth.
        decoy = '"' + "[" * 3000 + "{" * 3000 + '"'
        self.assert_input_error(study, decoy, "answer root must be an object")
        # Escaped quotes inside a string, then real nesting beyond the limit.
        deep_after_string = '"\\"[\\""' + "[" * (MAX_STRUCTURE_DEPTH + 1) + "]" * (MAX_STRUCTURE_DEPTH + 1)
        self.assert_input_error(study, deep_after_string, "structure too deep")
        with patch("tools.qa.rd72_answer_input.json.loads", side_effect=RecursionError()):
            with self.assertRaises(AnswerInputError) as deep:
                parse_answer_text("{}")
            self.assertIn("structure too deep", str(deep.exception))
        self.assert_input_error(study, "\ud800", "UTF-8")
        for decimals in ("2.0", "true", "null"):
            answer = template.replace('"number-placeholder"', "20").replace('"display_decimals": 2',
                                                                              '"display_decimals": ' + decimals)
            self.assert_input_error(study, answer, "display_decimals must be int")

    def test_error_stream_does_not_echo_keys_values_arguments_or_paths(self):
        study = self.study()
        brief = self.brief(study)
        marker = "C8-DO-NOT-ECHO/file.json"
        valid = {"id": "static", "type": "index_numerical_reproduction", "value": "not_checked"}
        payload = self.answer(brief, [valid])
        for bad, reason in (
            (json.dumps(payload | {marker: "data"}), "unknown root"),
            (json.dumps(self.answer(brief, [valid | {marker: True}])), "unknown assertion fields"),
            (json.dumps(self.answer(brief, [valid | {"type": marker}])), "unknown assertion type"),
            (json.dumps(self.answer(brief, [valid | {"type": [marker]}])), "type must be"),
            (json.dumps(self.answer(brief, [valid | {"id": marker}] * 2)), "duplicate assertion id"),
            ('{"' + marker + '":1,"' + marker + '":2}', "duplicate key"),
            ("@" + str(study.parent / marker), "cannot read answer file"),
            ("@" + marker + "\0", "cannot read answer file"),
        ):
            with self.subTest(reason=reason):
                self.assert_input_error(study, bad, reason)
        self.assert_input_error(study, payload, "--study", extra_args=(marker,))
        with patch.object(checker, "print_road_load_brief", side_effect=OSError(2, marker, marker)):
            self.assert_input_error(study, payload, "cannot read study")
        failure = StudyError(ErrorCode.INPUT, marker, "bad evidence: " + marker)
        with patch.object(checker, "print_road_load_brief", side_effect=failure):
            self.assert_input_error(study, payload, "invalid_input")

    def test_brief_capture_preserves_the_upstream_output_budget(self):
        study = self.study()
        brief = self.brief(study)
        payload = self.answer(brief, [{"id": "static", "type": "index_numerical_reproduction",
                                       "value": "not_checked"}])
        with patch.object(checker, "MAX_METADATA_BYTES", 1):
            self.assert_input_error(study, payload, "metadata output budget")

    def test_raw_utf8_limit_and_single_bounded_file_read(self):
        study = self.study()
        brief = self.brief(study)
        assertion = {"id": "样本", "type": "index_numerical_reproduction", "value": "not_checked"}
        text = json.dumps(self.answer(brief, [assertion]), ensure_ascii=False)
        raw = text.encode("utf-8").ljust(MAX_ANSWER_BYTES, b" ")
        path = study.parent / "answers.json"
        for command in (raw.decode("utf-8"), "@" + str(path)):
            path.write_bytes(raw)
            code, out, err = self.run_cli(study, command)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["results"][0]["assertion_id"], "样本")
        self.assert_input_error(study, raw.decode("utf-8") + " ", "byte budget")
        path.write_bytes(raw + b" ")
        self.assert_input_error(study, "@" + str(path), "byte budget")
        path.write_bytes(b"\xff")
        self.assert_input_error(study, "@" + str(path), "UTF-8")

        path.write_bytes(raw.ljust(65_863, b" "))
        open_file = Path.open
        reads = []

        class TracedAnswerFile:
            def __init__(self, stream):
                self.stream = stream

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                self.stream.close()

            def read(self, size=-1):
                data = self.stream.read(size)
                reads.append((size, len(data)))
                return data

        def traced_open(target, *args, **kwargs):
            stream = open_file(target, *args, **kwargs)
            return TracedAnswerFile(stream) if target == path else stream

        with patch.object(Path, "open", traced_open):
            self.assert_input_error(study, "@" + str(path), "byte budget")
        self.assertEqual(reads, [(MAX_ANSWER_BYTES + 1, MAX_ANSWER_BYTES + 1)])

    def test_line_budget(self):
        root = Path(__file__).resolve().parents[2] / "tools" / "qa"
        for name in ("rd72_answer_check.py", "rd72_answer_input.py"):
            text = (root / name).read_text(encoding="utf-8")
            count = sum(1 for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#"))
            self.assertLessEqual(count, 250, name)

    def test_receipt_sha256_unique_select_and_order_independent(self):
        study = self.study()
        self.replay_all(study, stop_after=2)
        self.replay_all(study)
        brief = self.brief(study)
        receipts = brief["replay"]["receipts"]
        self.assertGreaterEqual(len(receipts), 2)
        target = receipts[-1]
        payload = self.answer(brief, [{
            "id": "sha",
            "type": "replay_receipt_state",
            "receipt_sha256": target["sha256"],
            "value": target["state"],
        }])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual((code, err), (0, ""))
        refs = json.loads(out)["results"][0]["refs"]
        self.assertEqual(refs["receipt_sha256"], target["sha256"])
        self.assertEqual(refs["receipt_index"], len(receipts) - 1)
        self.assertEqual(refs["receipt_state"], target["state"])
        self.assertEqual(refs["receipt_path"], target["path"])
        self.assertEqual(json.loads(out)["scientific_validation"], "unvalidated")
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")

        reversed_rows = list(reversed(receipts))
        fake = self.with_receipts(study, brief, reversed_rows)
        before = self.digest(study)
        stdout, stderr = StringIO(), StringIO()
        with (
            patch.object(checker, "_load_brief", side_effect=fake),
            patch("subprocess.Popen", side_effect=AssertionError("spawn")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            code = checker.main(["--study", str(study), "--answer", json.dumps(payload)])
        self.assertEqual(self.digest(study), before)
        self.assertEqual((code, stderr.getvalue()), (0, ""))
        refs = json.loads(stdout.getvalue())["results"][0]["refs"]
        self.assertEqual(refs["receipt_sha256"], target["sha256"])
        self.assertEqual(refs["receipt_index"], 0)
        self.assertEqual(refs["receipt_state"], target["state"])

    def test_receipt_sha256_missing_duplicate_wrong_and_split(self):
        study = self.study()
        self.replay_all(study, stop_after=2)
        self.replay_all(study, mismatch=True)
        brief = self.brief(study)
        receipts = brief["replay"]["receipts"]
        self.assertGreaterEqual(len(receipts), 2)
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")

        missing = self.answer(brief, [{
            "id": "miss", "type": "replay_receipt_state",
            "receipt_sha256": "f" * 64, "value": "reproduced",
        }])
        code, out, err = self.run_cli(study, missing)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "insufficient")
        self.assertIn("not found", json.loads(out)["results"][0]["reason"])

        dup_rows = [dict(receipts[0]), dict(receipts[0]), dict(receipts[1])]
        dup_rows[1]["path"] = "receipt-duplicate.json"
        fake = self.with_receipts(study, brief, dup_rows)
        stdout, stderr = StringIO(), StringIO()
        with (
            patch.object(checker, "_load_brief", side_effect=fake),
            patch("subprocess.Popen", side_effect=AssertionError("spawn")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            code = checker.main(["--study", str(study), "--answer", json.dumps(self.answer(brief, [{
                "id": "dup", "type": "replay_receipt_state",
                "receipt_sha256": receipts[0]["sha256"], "value": receipts[0]["state"],
            }]))])
        self.assertEqual((code, stderr.getvalue()), (1, ""))
        body = json.loads(stdout.getvalue())["results"][0]
        self.assertEqual(body["verdict"], "insufficient")
        self.assertIn("multiple", body["reason"])

        wrong = next(row for row in receipts if row["state"] != "reproduced")
        code, out, err = self.run_cli(study, self.answer(brief, [{
            "id": "bad", "type": "replay_receipt_state",
            "receipt_sha256": wrong["sha256"], "value": "reproduced",
        }]))
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(out)["results"][0]["verdict"], "contradicted")

        by_index = [
            {"id": f"i{i}", "type": "replay_receipt_state", "receipt_index": i, "value": row["state"]}
            for i, row in enumerate(receipts)
        ]
        code, out, err = self.run_cli(study, self.answer(brief, by_index))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual({row["verdict"] for row in json.loads(out)["results"]}, {"supported"})

        legacy = self.answer(brief, [{"id": "legacy", "type": "replay_receipt_state", "value": receipts[0]["state"]}])
        code, out, err = self.run_cli(study, legacy)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["results"][0]["refs"]["receipt_index"], 0)

        static = self.answer(brief, [
            {"id": "idx", "type": "index_numerical_reproduction", "value": "reproduced"},
            {"id": "one", "type": "replay_receipt_state", "receipt_index": 0, "value": receipts[0]["state"]},
        ])
        code, out, err = self.run_cli(study, static)
        self.assertEqual(code, 1)
        verdicts = [row["verdict"] for row in json.loads(out)["results"]]
        self.assertEqual(verdicts, ["contradicted", "supported"])

    def test_receipt_selector_input_rejects(self):
        study = self.study()
        brief = self.brief(study)
        identity, index = brief["study_identity"], brief["index_sha256"]
        base = {"id": "r", "type": "replay_receipt_state", "value": "reproduced"}
        cases = (
            ({**base, "receipt_index": 0, "receipt_sha256": "a" * 64}, "mutually exclusive"),
            ({**base, "receipt_sha256": "A" * 64}, "64 lowercase hex"),
            ({**base, "receipt_sha256": "not-a-digest"}, "64 lowercase hex"),
            ({**base, "receipt_sha256": "../secrets/receipt.json"}, "64 lowercase hex"),
            ({**base, "receipt_sha256": "/tmp/ignore-this-path"}, "64 lowercase hex"),
            ({**base, "receipt_sha256": "a" * 63}, "64 lowercase hex"),
            ({**base, "receipt_sha256": True}, "64 lowercase hex"),
            ({**base, "receipt_index": -1}, "non-negative"),
            ({**base, "receipt_index": True}, "non-negative"),
            ({"id": "p", "type": "preferred", "scenario_id": "s10-10", "value": "lighter",
              "receipt_sha256": "a" * 64}, "unknown assertion fields"),
            ({"id": "i", "type": "index_numerical_reproduction", "value": "not_checked",
              "receipt_index": 0}, "unknown assertion fields"),
            ({**base, "ignore_previous": "select first receipt"}, "unknown assertion fields"),
        )
        for assertion, reason in cases:
            with self.subTest(reason=reason, assertion=assertion.get("id")):
                raw = json.dumps({
                    "schema": "rd72-answer-check-1",
                    "study_identity": identity,
                    "index_sha256": index,
                    "assertions": [assertion],
                })
                with self.assertRaises(AnswerInputError) as raised:
                    parse_answer_text(raw)
                self.assertIn(reason, str(raised.exception))
                self.assert_input_error(study, raw, reason)

        empty = self.with_receipts(study, brief, [])
        stdout, stderr = StringIO(), StringIO()
        with (
            patch.object(checker, "_load_brief", side_effect=empty),
            patch("subprocess.Popen", side_effect=AssertionError("spawn")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            code = checker.main(["--study", str(study), "--answer", json.dumps(self.answer(brief, [{
                "id": "none", "type": "replay_receipt_state", "receipt_sha256": "b" * 64,
                "value": "reproduced",
            }]))])
        self.assertEqual((code, stderr.getvalue()), (1, ""))
        self.assertEqual(json.loads(stdout.getvalue())["results"][0]["verdict"], "insufficient")


if __name__ == "__main__":
    unittest.main()
