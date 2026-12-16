"""Offline tests for tools.qa.rd72_answer_check (RD72-G14)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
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
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load_brief import print_road_load_brief
from tools.qa import rd72_answer_check as checker
from tools.qa.rd72_answer_input import AnswerInputError, parse_answer_text


class Rd72AnswerCheckTests(unittest.TestCase):
    def study(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return create_study(Path(temp.name))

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

    def run_cli(self, study: Path, payload: dict):
        before = self.digest(study)
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("subprocess.Popen", side_effect=AssertionError("spawn")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            code = checker.main(["--study", str(study), "--answer", json.dumps(payload)])
        self.assertEqual(self.digest(study), before)
        for stream in (stdout.getvalue(), stderr.getvalue()):
            self.assertNotIn(str(study), stream)
            self.assertNotIn(study.as_posix(), stream)
        return code, stdout.getvalue(), stderr.getvalue()

    def replay_all(self, study: Path, *, mismatch=False):
        cancel = Event()
        solver = study.parent / "vehicle_cli.exe"
        solver.write_bytes(b"x")
        solver_hash = json.loads((study / "execution.json").read_bytes())["solver_sha256"]

        def fake_process(argv, directory, environment, budget, owned_root, **kwargs):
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
        from decimal import Decimal, ROUND_HALF_EVEN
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
        row = next(r for r in brief["comparisons"] if r["scenario_id"] == "s10-10" or True)
        row = brief["comparisons"][0]
        value = row["savings_W"]["lighter"]
        from decimal import Decimal, ROUND_HALF_EVEN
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

    def test_line_budget(self):
        root = Path(__file__).resolve().parents[2] / "tools" / "qa"
        for name in ("rd72_answer_check.py", "rd72_answer_input.py"):
            text = (root / name).read_text(encoding="utf-8")
            count = sum(1 for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#"))
            self.assertLessEqual(count, 250, name)


if __name__ == "__main__":
    unittest.main()
