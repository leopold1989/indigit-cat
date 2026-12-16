"""Offline checks for the RD72-G14 structured answer checker."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.design_study.test_replay import REPRODUCED
from tests.design_study.test_road_load import create_study, fixture_definition, write_json
from tools.design_study import replay
from tools.design_study.execution import run_study
from tools.design_study.integrity import inspect_study
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load_brief import print_road_load_brief
from tools.qa import rd72_answer_check as checker
from tools.qa.rd72_answer_input import MAX_ANSWER_BYTES, AnswerInputError, parse_answer_text


def _negative_process():
    import tests.design_study.test_road_load as mod
    source = inspect.getsource(mod.synthetic_process).replace(
        "rolling = -19.0000002 if speed == 20 else -19 if crr == 0.012 else -18",
        "rolling = -30",
    )
    namespace = dict(mod.__dict__)
    exec(source, namespace)  # fixture writer only; answer text is never executed
    return namespace["synthetic_process"]


class Rd72AnswerCheckTests(unittest.TestCase):
    def digest(self, study: Path) -> str:
        digest = sha256()
        for path in sorted(p for p in study.rglob("*") if p.is_file()):
            digest.update(path.relative_to(study).as_posix().encode())
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def study(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return create_study(Path(temp.name))

    def negative_study(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        write_json(root / "definition-input.json", fixture_definition())
        receipt = {"schema": "vehicle-cli-build-receipt-1", "solver_sha256": "a" * 64,
                   "source_commit": "b" * 40, "source_tree": "c" * 40}
        canonical = json.dumps(receipt)
        build = SimpleNamespace(**receipt, canonical_receipt=canonical,
                                receipt_sha256=sha256(canonical.encode()).hexdigest())
        study = root / "study"
        with (patch("tools.design_study.execution.load_build_receipt", return_value=build),
              patch("tools.design_study.execution.file_sha256", return_value=build.solver_sha256),
              patch("tools.design_study.execution.run_process", side_effect=_negative_process()),
              patch("subprocess.Popen", side_effect=AssertionError("native"))):
            execution = run_study(root / "definition-input.json", root / "not-a-solver", study, root / "mock-receipt")
        self.assertEqual(execution.status, "completed")
        return study

    def brief(self, study: Path) -> dict:
        chunks: list[str] = []
        print_road_load_brief(study, lambda text, _name: chunks.append(text))
        return json.loads(chunks[0])

    def answer(self, brief: dict, assertions: list) -> dict:
        return {"schema": "rd72-answer-check-1", "study_identity": brief["study_identity"],
                "index_sha256": brief["index_sha256"], "assertions": assertions}

    def run_cli(self, study: Path, payload: dict):
        before = self.digest(study)
        stdout, stderr = StringIO(), StringIO()
        with (patch("subprocess.Popen", side_effect=AssertionError("spawn")),
              patch("subprocess.run", side_effect=AssertionError("spawn")),
              patch("socket.socket", side_effect=AssertionError("online")),
              patch("socket.create_connection", side_effect=AssertionError("online")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            code = checker.main(["--study", str(study), "--answer", json.dumps(payload)])
        self.assertEqual(self.digest(study), before)
        home = str(Path.home())
        for stream in (stdout.getvalue(), stderr.getvalue()):
            self.assertNotIn(str(study.resolve()), stream)
            self.assertNotIn(study.as_posix(), stream)
            self.assertNotIn(home, stream)
        return code, stdout.getvalue(), stderr.getvalue()

    def verdicts(self, out: str) -> list[str]:
        return [row["verdict"] for row in json.loads(out)["results"]]

    def replay(self, study: Path, *, mismatch=False, stop_after=None):
        cancel, calls = Event(), 0
        solver = study.parent / "vehicle_cli.exe"
        solver.write_bytes(b"x")
        solver_hash = json.loads((study / "execution.json").read_bytes())["solver_sha256"]

        def fake_process(argv, directory, environment, budget, owned_root, **kwargs):
            nonlocal calls
            calls += 1
            if stop_after is not None and calls == stop_after:
                cancel.set()
            text = REPRODUCED
            if mismatch:
                text = text.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace("REPRODUCED", "MISMATCH")
            (directory / "stdout.log").write_text(text, encoding="utf-8")
            (directory / "stderr.log").write_bytes(b"")
            state = ExecutionStatus.FAILED if mismatch else ExecutionStatus.COMPLETED
            return ProcessReceipt(argv, str(directory), environment, state, 1,
                                  "2026-10-24T00:00:00+00:00", "2026-10-24T00:00:00+00:00",
                                  0.01, int(mismatch), True, "")

        with (patch.object(replay, "file_sha256", return_value=solver_hash),
              patch.object(replay, "run_process", side_effect=fake_process),
              patch("subprocess.Popen", side_effect=AssertionError("native"))):
            replay.replay_study(study, solver, cancel=cancel)

    def test_supported_choice_watts_and_static_index(self):
        study = self.study()
        brief = self.brief(study)
        row = next(item for item in brief["comparisons"] if item["scenario_id"] == "s10-10")
        self.assertEqual(row["preferred"], "lighter")
        payload = self.answer(brief, [
            {"id": "p", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"},
            {"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter",
             "unit": "W", "value": row["savings_W"]["lighter"]},
            {"id": "i", "type": "index_numerical_reproduction", "value": "not_checked"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual((code, err), (0, ""))
        body = json.loads(out)
        self.assertEqual(body["scientific_validation"], "unvalidated")
        self.assertEqual({row["verdict"] for row in body["results"]}, {"supported"})
        self.assertTrue(body["results"][0]["cases"])
        self.assertTrue(body["results"][0]["fields"])

    def test_true_tie_is_not_a_winner(self):
        study = self.study()
        brief = self.brief(study)
        row = next(item for item in brief["comparisons"] if item["preferred"] == "tie")
        self.assertEqual(row["savings_W"]["lighter"], row["savings_W"]["lower_drag"])
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "t", "type": "preferred", "scenario_id": row["scenario_id"], "value": "tie"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (0, ["supported"]))
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "w", "type": "preferred", "scenario_id": row["scenario_id"], "value": "lighter"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["contradicted"]))

    def test_display_same_value_does_not_reorder_preferred(self):
        study = self.study()
        brief = self.brief(study)
        row = next(item for item in brief["comparisons"] if item["scenario_id"] == "s20-10")
        light, drag = row["savings_W"]["lighter"], row["savings_W"]["lower_drag"]
        self.assertEqual(row["preferred"], "lower_drag")
        self.assertNotEqual(light, drag)
        self.assertEqual(checker._quantize(light, 3), checker._quantize(drag, 3))
        payload = self.answer(brief, [
            {"id": "p", "type": "preferred", "scenario_id": "s20-10", "value": "tie"},
            {"id": "d", "type": "saving_W", "scenario_id": "s20-10", "candidate_id": "lighter",
             "value": 20.0, "display_decimals": 3},
            {"id": "e", "type": "saving_W", "scenario_id": "s20-10", "candidate_id": "lighter", "value": 20.0},
        ])
        code, out, _err = self.run_cli(study, payload)
        self.assertEqual(code, 1)
        rows = {item["assertion_id"]: item for item in json.loads(out)["results"]}
        self.assertEqual(rows["p"]["verdict"], "contradicted")
        self.assertIn("unrounded", rows["p"]["reason"])
        self.assertEqual(rows["d"]["verdict"], "supported")
        self.assertEqual(rows["d"]["refs"]["saving_W_display"], "20.000")
        self.assertNotEqual(rows["d"]["refs"]["saving_W_unrounded"], 20.0)
        self.assertEqual(rows["e"]["verdict"], "contradicted")

    def test_negative_saving_matches_exactly(self):
        study = self.negative_study()
        brief = self.brief(study)
        row = next(item for item in brief["comparisons"] if item["scenario_id"] == "s10-10")
        saving = row["savings_W"]["lighter"]
        self.assertLess(saving, 0)
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "n", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter", "value": saving},
        ]))
        self.assertEqual((code, self.verdicts(out)), (0, ["supported"]))
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "bad", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter", "value": abs(saving)},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["contradicted"]))

    def test_null_and_unknown_do_not_invent_a_winner(self):
        study = self.study()
        missing = next(case for case in inspect_study(study).cases if case.candidate_id == "baseline")
        (study / missing.csv.path).unlink()
        brief = self.brief(study)
        row = next(item for item in brief["comparisons"] if item["scenario_id"] == missing.scenario_id)
        self.assertEqual(row["preferred"], "unknown")
        self.assertIsNone(row["savings_W"]["lighter"])
        payload = self.answer(brief, [
            {"id": "u", "type": "preferred", "scenario_id": row["scenario_id"], "value": "lighter"},
            {"id": "k", "type": "preferred", "scenario_id": row["scenario_id"], "value": "unknown"},
            {"id": "n", "type": "saving_W", "scenario_id": row["scenario_id"], "candidate_id": "lighter", "value": 1.0},
            {"id": "z", "type": "saving_W", "scenario_id": row["scenario_id"], "candidate_id": "lighter", "value": None},
        ])
        code, out, _err = self.run_cli(study, payload)
        self.assertEqual((code, self.verdicts(out)), (1, ["insufficient", "supported", "insufficient", "supported"]))

    def test_wrong_candidate_identity_and_unit(self):
        study = self.study()
        brief = self.brief(study)
        base = self.answer(brief, [
            {"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter",
             "value": brief["comparisons"][0]["savings_W"]["lighter"]},
        ])
        # The other candidate's watts are not this candidate's saving.
        other = next(row["savings_W"]["lower_drag"] for row in brief["comparisons"] if row["scenario_id"] == "s10-10")
        swapped = self.answer(brief, [
            {"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter", "value": other},
        ])
        code, out, _err = self.run_cli(study, swapped)
        self.assertEqual((code, self.verdicts(out)), (1, ["contradicted"]))
        for payload, needle in (
            ({**base, "assertions": [{**base["assertions"][0], "candidate_id": "baseline"}]}, "candidate_id"),
            ({**base, "study_identity": "0" * 64}, "study_identity"),
            ({**base, "index_sha256": "0" * 64}, "index_sha256"),
            ({**base, "assertions": [{**base["assertions"][0], "unit": "kW"}]}, "unit"),
        ):
            code, out, err = self.run_cli(study, payload)
            self.assertEqual(code, 2, payload)
            self.assertEqual(out, "")
            self.assertIn(needle, err)
            self.assertNotIn("supported", out)

    def test_tamper_rejects_before_any_supported_verdict(self):
        study = self.study()
        brief = self.brief(study)
        record = inspect_study(study).cases[0]
        csv = study / record.csv.path
        csv.write_bytes(csv.read_bytes() + b"\n")
        payload = self.answer(brief, [
            {"id": "p", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"},
        ])
        code, out, err = self.run_cli(study, payload)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertNotIn("supported", err)
        self.assertIn("evidence", err)

    def test_static_index_stays_separate_from_one_receipt(self):
        study = self.study()
        self.assertEqual(self.brief(study)["replay"]["status"], "not_checked")
        code, out, _err = self.run_cli(study, self.answer(self.brief(study), [
            {"id": "r", "type": "replay_receipt_state", "value": "reproduced"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["insufficient"]))
        self.replay(study)
        brief = self.brief(study)
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        self.assertEqual(brief["replay"]["receipts"][0]["state"], "reproduced")
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "i", "type": "index_numerical_reproduction", "value": "not_checked"},
            {"id": "r", "type": "replay_receipt_state", "receipt_sha256": brief["replay"]["receipts"][0]["sha256"],
             "value": "reproduced"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (0, ["supported", "supported"]))
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "i", "type": "index_numerical_reproduction", "value": "reproduced"},
            {"id": "r", "type": "replay_receipt_state", "value": "reproduced"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["contradicted", "supported"]))

    def test_split_receipts_are_not_combined(self):
        study = self.study()
        self.replay(study, stop_after=2)
        self.replay(study)
        brief = self.brief(study)
        receipts = brief["replay"]["receipts"]
        self.assertGreaterEqual(len(receipts), 2)
        self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "all", "type": "replay_receipt_state", "value": "reproduced"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["insufficient"]))
        self.assertIn("not combined", json.loads(out)["results"][0]["reason"])
        assertions = []
        for index, receipt in enumerate(receipts):
            assertions.append({"id": f"ok{index}", "type": "replay_receipt_state", "receipt_index": index,
                               "value": receipt["state"]})
        code, out, _err = self.run_cli(study, self.answer(brief, assertions))
        self.assertEqual(code, 0)
        self.assertEqual(set(self.verdicts(out)), {"supported"})
        mismatched = [row for row in receipts if row["state"] != "reproduced"]
        self.assertTrue(mismatched)
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "up", "type": "replay_receipt_state", "receipt_sha256": mismatched[0]["sha256"],
             "value": "reproduced"},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["contradicted"]))

    def test_scientific_extrapolation_is_refused(self):
        study = self.study()
        brief = self.brief(study)
        code, out, _err = self.run_cli(study, self.answer(brief, [
            {"id": "x", "type": "saving_W", "scenario_id": "v200_rr20", "candidate_id": "lighter", "value": 400.0},
        ]))
        self.assertEqual((code, self.verdicts(out)), (1, ["insufficient"]))
        self.assertIn("extrapolat", json.loads(out)["results"][0]["reason"])
        identity = brief["study_identity"]
        index = brief["index_sha256"]
        for raw in (
            {"schema": "rd72-answer-check-1", "study_identity": identity, "index_sha256": index,
             "assertions": [{"id": "f", "type": "fuel_L_per_100km", "value": 6.0}]},
            {"schema": "rd72-answer-check-1", "study_identity": identity, "index_sha256": index,
             "brief": {"preferred": "lighter"},
             "assertions": [{"id": "p", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"}]},
            {"schema": "rd72-answer-check-1", "study_identity": identity, "index_sha256": index,
             "assertions": [{"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter",
                             "value": 1.0, "tolerance": 1e-6}]},
        ):
            with self.assertRaises(AnswerInputError):
                parse_answer_text(json.dumps(raw))
            code, out, err = self.run_cli(study, raw)
            self.assertEqual(code, 2)
            self.assertEqual(out, "")
            self.assertNotIn("supported", err)

    def test_input_rejects_duplicates_bools_nonfinite_and_paths(self):
        with self.assertRaises(AnswerInputError):
            parse_answer_text('{"schema":"rd72-answer-check-1","schema":"x"}')
        with self.assertRaises(AnswerInputError):
            parse_answer_text(
                '{"schema":"rd72-answer-check-1","study_identity":"%s","index_sha256":"%s",'
                '"assertions":[{"id":"s","id":"t","type":"preferred","scenario_id":"s10-10","value":"tie"}]}'
                % ("a" * 64, "b" * 64)
            )
        identity, index = "a" * 64, "b" * 64
        samples = [
            {"schema": "rd72-answer-check-1", "study_identity": identity, "index_sha256": index,
             "assertions": [{"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter",
                             "value": True}]},
            json.loads('{"schema":"rd72-answer-check-1","study_identity":"%s","index_sha256":"%s",'
                       '"assertions":[{"id":"s","type":"saving_W","scenario_id":"s10-10","candidate_id":"lighter","value":NaN}]}'
                       % (identity, index)),
            json.loads('{"schema":"rd72-answer-check-1","study_identity":"%s","index_sha256":"%s",'
                       '"assertions":[{"id":"s","type":"saving_W","scenario_id":"s10-10","candidate_id":"lighter","value":Infinity}]}'
                       % (identity, index)),
        ]
        for sample in samples:
            with self.assertRaises(AnswerInputError):
                parse_answer_text(json.dumps(sample) if not isinstance(sample, str) else sample)
        huge = {"schema": "rd72-answer-check-1", "study_identity": identity, "index_sha256": index,
                "assertions": [{"id": "s", "type": "preferred", "scenario_id": "s10-10", "value": "tie"}]}
        raw = json.dumps(huge) + (" " * (MAX_ANSWER_BYTES + 8))
        with self.assertRaises(AnswerInputError):
            parse_answer_text(raw)
        with self.assertRaises(AnswerInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-answer-check-1", "study_identity": identity, "index_sha256": index,
                "assertions": [{"id": "p", "type": "preferred", "scenario_id": "/etc/passwd", "value": "lighter"}],
            }))

    def test_line_budget(self):
        root = Path(__file__).resolve().parents[2] / "tools" / "qa"
        for name in ("rd72_answer_check.py", "rd72_answer_input.py"):
            text = (root / name).read_text(encoding="utf-8")
            count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
            self.assertLessEqual(count, 250, name)


if __name__ == "__main__":
    unittest.main()
