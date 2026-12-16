"""Caller-bound review; CLI subprocesses never execute the native solver."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import unittest
from unittest.mock import patch

from tests.design_study.test_road_load import create_study, fixture_definition
from tests.design_study.test_rd72_answer_request import fill_request, snapshot
from tools.qa import rd72_answer_review as review
from tools.qa.rd72_answer_check import evaluate
from tools.qa.rd72_answer_input import MAX_ANSWER_BYTES, parse_answer_bytes
from tools.qa.rd72_answer_request import make_request

ROOT = Path(__file__).resolve().parents[2]


class AnswerReviewTests(unittest.TestCase):
    def setUp(self):
        evidence = os.environ.get("RD72_REVIEW_EVIDENCE")
        if evidence:
            directory = Path(evidence)
            directory.mkdir(parents=True, exist_ok=True)
            self.root = Path(mkdtemp(prefix=self._testMethodName + "-", dir=directory))
        else:
            temp = TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.root = Path(temp.name)
        self.study = create_study(self.root)
        self.answer = fill_request(make_request(self.study, "s10-10"))
        self.counter = 0

    def cli(self, module, *args, env=None):
        self.counter += 1
        argv = [sys.executable, "-B", "-m", module, *map(str, args)]
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, env=env)
        if os.environ.get("RD72_REVIEW_EVIDENCE"):
            stem = self.root / f"cli-{self.counter:03d}"
            stem.with_suffix(".stdout").write_bytes(result.stdout)
            stem.with_suffix(".stderr").write_bytes(result.stderr)
            stem.with_suffix(".command.json").write_text(json.dumps({"argv": argv, "cwd": str(ROOT),
                "exit_code": result.returncode}, indent=2), encoding="utf-8")
        return result

    def issue(self, study, scenario):
        result = self.cli("tools.qa.rd72_answer_request", "--study", study, "--scenario-id", scenario)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        return json.loads(result.stdout)

    def run_review(self, answer=None, *, data=None, study=None, scenario="s10-10", env=None):
        path = self.root / f"answer-{self.counter:03d}.json"
        path.write_bytes(json.dumps(self.answer if answer is None else answer).encode() if data is None else data)
        before = path.read_bytes()
        result = self.cli("tools.qa.rd72_answer_review", "--study", study or self.study,
                          "--scenario-id", scenario, "--answer", path, env=env)
        self.assertEqual(path.read_bytes(), before)
        self.assertNotIn(str(self.root).encode(), result.stdout + result.stderr)
        self.assertNotIn(b"PRIVATE", result.stdout + result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertLessEqual(len(result.stdout), review.MAX_OUTPUT_BYTES)
        return result

    def assert_rejected(self, result, code, classification):
        self.assertEqual((result.returncode, result.stdout), (code, b""), result.stderr)
        self.assertEqual(json.loads(result.stderr), {"schema": review.SCHEMA, "status": "rejected",
                                                   "error": {"classification": classification}})

    def test_four_synthetic_scenarios_from_request_only_and_reordered(self):
        before = snapshot(self.study)
        for scenario in ("s10-10", "s10-12", "s20-10", "s20-12"):
            answer = fill_request(self.issue(self.study, scenario))
            answer["assertions"].reverse()
            result = self.run_review(answer, scenario=scenario)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            payload = json.loads(result.stdout)
            self.assertEqual([row["verdict"] for row in payload["results"]], ["supported"] * 3)
            self.assertEqual(payload["scientific_validation"], "unvalidated")
            self.assertEqual(payload["scenario_id"], scenario)
            self.assertEqual(len(payload["answer_sha256"]), 64)
            self.assertEqual(set(payload["cases"]), {"baseline", "lighter", "lower_drag"})
        self.assertEqual(snapshot(self.study), before)

    def test_old_checker_accepts_winner_only_and_other_complete_question(self):
        partial = deepcopy(self.answer)
        partial["assertions"] = partial["assertions"][2:]
        other = fill_request(self.issue(self.study, "s20-10"))
        for answer in (partial, other):
            old = self.cli("tools.qa.rd72_answer_check", "--study", self.study, "--answer", json.dumps(answer))
            self.assertEqual((old.returncode, old.stderr), (0, b""))
            self.assert_rejected(self.run_review(answer), 4, "scope_mismatch")

    def test_scope_changes_rejected_before_evaluation(self):
        mutations = []
        bad = deepcopy(self.answer)
        bad["assertions"][0]["id"] = "PRIVATE_ALIAS"
        mutations.append(bad)
        bad = deepcopy(self.answer)
        bad["assertions"][1]["candidate_id"] = "lighter"
        mutations.append(bad)
        bad = deepcopy(self.answer)
        bad["assertions"] += deepcopy(bad["assertions"][:1])
        bad["assertions"][-1]["id"] = "alias"
        mutations.append(bad)
        bad = deepcopy(self.answer)
        bad["assertions"][0]["scenario_id"] = "s20-10"
        mutations.append(bad)
        bad = deepcopy(self.answer)
        bad["assertions"][0] = {"id": "lighter_saving", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"}
        mutations.append(bad)
        bad = deepcopy(self.answer)
        bad["assertions"][0]["display_decimals"] = 0
        mutations.append(bad)
        for answer in mutations:
            self.assert_rejected(self.run_review(answer), 4, "scope_mismatch")
            path = self.root / "bound.json"
            path.write_text(json.dumps(answer), encoding="utf-8")
            with patch.object(review, "evaluate", side_effect=AssertionError("must not grade wrong scope")):
                with self.assertRaises(review.ReviewError):
                    review.review(self.study, "s10-10", path)

    def test_display_rounding_cannot_hide_wrong_watts_or_tie(self):
        answer = fill_request(self.issue(self.study, "s20-10"))
        for item in answer["assertions"][:2]:
            item.update(value=20, display_decimals=0)
        self.assertEqual(self.cli("tools.qa.rd72_answer_check", "--study", self.study,
            "--answer", json.dumps(answer)).returncode, 0)
        self.assert_rejected(self.run_review(answer, scenario="s20-10"), 4, "scope_mismatch")
        for item in answer["assertions"][:2]:
            del item["display_decimals"]
        result = self.run_review(answer, scenario="s20-10")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["status"], "content_mismatch")
        answer = fill_request(self.issue(self.study, "s20-10"))
        answer["assertions"][2]["value"] = "tie"
        self.assertEqual(self.run_review(answer, scenario="s20-10").returncode, 1)

    def test_identity_watts_winner_and_wrong_question_with_correct_answer(self):
        for key in ("study_identity", "index_sha256"):
            answer = deepcopy(self.answer)
            answer[key] = "0" * 64
            self.assert_rejected(self.run_review(answer), 3, "identity_mismatch")
        for index, value in ((0, 999), (2, "lower_drag")):
            answer = deepcopy(self.answer)
            answer["assertions"][index]["value"] = value
            result = self.run_review(answer)
            self.assertEqual((result.returncode, result.stderr), (1, b""))
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "content_mismatch")
            self.assertIn("contradicted", {row["verdict"] for row in payload["results"]})
            self.assertNotIn("value", result.stdout.decode())
        answer = deepcopy(self.answer)
        extra = fill_request(self.issue(self.study, "s20-10"))["assertions"]
        for item in extra:
            item["id"] += "_other"
        answer["assertions"] += extra
        self.assert_rejected(self.run_review(answer), 4, "scope_mismatch")

    def test_blank_duplicate_nonfinite_encoding_and_byte_boundary(self):
        valid = json.dumps(self.answer).encode()
        duplicate = valid.replace(b'"schema":', b'"schema":"PRIVATE", "schema":', 1)
        duplicate_id = deepcopy(self.answer)
        duplicate_id["assertions"][1]["id"] = duplicate_id["assertions"][0]["id"]
        bad_inputs = [b"", b"   ", b"[]", b"\xff", b"\xef\xbb\xbf" + valid,
                      valid.decode().encode("utf-16"), duplicate, json.dumps(duplicate_id).encode(),
                      json.dumps(make_request(self.study, "s10-10")["answer_template"]).encode(),
                      valid.replace(b'20.0', b'NaN'), b"[" * 1500, b" " * (MAX_ANSWER_BYTES + 1)]
        # Explicit numeric tokens independently cover infinity and extreme exponents.
        for token in ("NaN", "Infinity", "-Infinity", "1e999999", "true", "null"):
            answer = deepcopy(self.answer)
            answer["assertions"][0]["value"] = "TOKEN"
            bad_inputs.append(json.dumps(answer).replace('"TOKEN"', token).encode())
        for data in bad_inputs:
            self.assert_rejected(self.run_review(data=data), 2, "invalid_structure")
        padded = valid + b" " * (MAX_ANSWER_BYTES - len(valid))
        result = self.run_review(data=padded)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["answer_sha256"], hashlib.sha256(padded).hexdigest())
        self.assert_rejected(self.run_review(data=padded + b" "), 2, "invalid_structure")

    def test_wrong_paths_arguments_scenario_and_private_fields(self):
        for args in ((), ("--study", "C:/PRIVATE", "--answer", "PRIVATE"),
                     ("--stu", "PRIVATE", "--scenario-id", "s10-10", "--answer", "PRIVATE")):
            result = self.cli("tools.qa.rd72_answer_review", *args)
            self.assert_rejected(result, 2, "invalid_arguments")
        result = self.cli("tools.qa.rd72_answer_review", "--study", self.study, "--scenario-id", "s10-10",
                          "--answer", self.root / "PRIVATE-missing.json")
        self.assert_rejected(result, 2, "answer_io")
        self.assert_rejected(self.run_review(study=self.root / "PRIVATE-missing"), 5, "invalid_evidence")
        for scenario in ("unknown", "../PRIVATE", "x" * 65, "私密"):
            self.assert_rejected(self.run_review(scenario=scenario), 4, "invalid_scenario")
        for target in ("root", "assertion"):
            answer = deepcopy(self.answer)
            (answer if target == "root" else answer["assertions"][0])["PRIVATE_C:/注释"] = "PRIVATE"
            self.assert_rejected(self.run_review(answer), 2, "invalid_structure")

    def test_corrupt_archive_and_insufficient_evidence(self):
        execution = self.study / "execution.json"
        content = execution.read_bytes()
        payload = json.loads(content)
        payload["status"] = payload["cases"][0]["status"] = "failed"
        payload["cases"][0]["reason"] = "PRIVATE_REASON"
        execution.write_text(json.dumps(payload), encoding="utf-8")
        self.assert_rejected(self.run_review(), 5, "insufficient_evidence")
        execution.write_bytes(content)
        case = make_request(self.study, "s10-10")["cases"]["baseline"]["case_id"]
        csv = self.study / "cases" / case / "result.csv"
        csv.write_bytes(csv.read_bytes() + b"PRIVATE_CORRUPT\n")
        self.assert_rejected(self.run_review(), 5, "invalid_evidence")

    def test_one_read_raw_scope_guard_and_identity_during_evaluation(self):
        path = self.root / "once.json"
        path.write_text(json.dumps(self.answer), encoding="utf-8")
        original_open = Path.open
        reads = []

        def tracked_open(file, *args, **kwargs):
            if file == path:
                reads.append(args)
            return original_open(file, *args, **kwargs)

        with patch.object(Path, "open", tracked_open):
            self.assertEqual(review.review(self.study, "s10-10", path)[1], 0)
        self.assertEqual(len(reads), 1)
        raw = deepcopy(self.answer)
        raw["assertions"][2]["candidate_id"] = "PRIVATE"
        path.write_text(json.dumps(raw), encoding="utf-8")
        with patch.object(review, "parse_answer_bytes", return_value=parse_answer_bytes(json.dumps(self.answer).encode())):
            with self.assertRaises(review.ReviewError) as caught:
                review.review(self.study, "s10-10", path)
        self.assertEqual(caught.exception.classification, "scope_mismatch")
        path.write_text(json.dumps(self.answer), encoding="utf-8")

        def changed(study, answer):
            payload, code = evaluate(study, answer)
            payload["index_sha256"] = "0" * 64
            return payload, code

        with patch.object(review, "evaluate", side_effect=changed):
            with self.assertRaises(review.ReviewError) as caught:
                review.review(self.study, "s10-10", path)
        self.assertEqual((caught.exception.classification, caught.exception.code), ("identity_mismatch", 3))
        from tools.qa import rd72_answer_check as check
        brief = check._load_brief(self.study)
        for key in ("study_identity", "index_sha256"):
            changed_brief = brief | {key: "0" * 64}
            with patch.object(check, "_load_brief", return_value=changed_brief):
                with self.assertRaises(review.ReviewError) as caught:
                    review.review(self.study, "s10-10", path)
            self.assertEqual(caught.exception.classification, "identity_mismatch")
        insufficient = deepcopy(brief)
        insufficient["comparisons"][0]["preferred"] = "unknown"
        with patch.object(check, "_load_brief", return_value=insufficient):
            payload, code = review.review(self.study, "s10-10", path)
        self.assertEqual((code, payload["status"]), (5, "insufficient_evidence"))

    def test_no_process_network_or_writes_on_success_and_failure(self):
        path = self.root / "guarded.json"
        before = snapshot(self.study)
        for valid in (True, False):
            answer = deepcopy(self.answer)
            if not valid:
                answer["assertions"][0]["value"] += 1
            path.write_text(json.dumps(answer), encoding="utf-8")
            out, err = StringIO(), StringIO()
            with (patch("subprocess.Popen", side_effect=AssertionError("native process")),
                  patch("socket.socket", side_effect=AssertionError("network")),
                  redirect_stdout(out), redirect_stderr(err)):
                code = review.main(["--study", str(self.study), "--scenario-id", "s10-10", "--answer", str(path)])
            self.assertEqual((code, err.getvalue()), (0 if valid else 1, ""))
            self.assertNotIn("saving_W_unrounded", out.getvalue())
        self.assertEqual(before, snapshot(self.study))

    def test_restricted_encoding_private_evidence_and_output_failures(self):
        definition = fixture_definition()
        definition["title"] = "PRIVATE C:/路径"
        root = self.root / "private-fixture"
        root.mkdir()
        study = create_study(root, definition)
        answer = fill_request(self.issue(study, "s10-10"))
        result = self.run_review(answer, study=study, env=dict(os.environ, PYTHONIOENCODING="ascii:strict"))
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertTrue(result.stdout.isascii())
        path = self.root / "output.json"
        path.write_text(json.dumps(self.answer), encoding="utf-8")
        args = ["--study", str(self.study), "--scenario-id", "s10-10", "--answer", str(path)]
        for budget in (False, True):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                with (patch.object(review, "MAX_OUTPUT_BYTES", 100) if budget else
                      patch.object(out, "write", side_effect=OSError("PRIVATE"))):
                    code = review.main(args)
            self.assertEqual(code, 2 if budget else 1)
            self.assertEqual(json.loads(err.getvalue())["error"]["classification"], "output_budget" if budget else "output_io")
        lines = (ROOT / "tools/qa/rd72_answer_review.py").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(sum(bool(line.strip()) and not line.lstrip().startswith("#") for line in lines), 250)

    @unittest.skipUnless(os.environ.get("RD72_REVIEW_REAL_STUDY"), "explicit read-only #117 archive not selected")
    def test_real_four_scenarios_and_old_interface_counterexamples(self):
        study = Path(os.environ["RD72_REVIEW_REAL_STUDY"])
        before = snapshot(study)
        answers = {}
        for scenario in ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12"):
            answers[scenario] = fill_request(self.issue(study, scenario))
            result = self.run_review(answers[scenario], study=study, scenario=scenario)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertEqual([row["verdict"] for row in json.loads(result.stdout)["results"]], ["supported"] * 3)
        partial = deepcopy(answers["v60_rr10"])
        partial["assertions"] = partial["assertions"][2:]
        for answer in (partial, answers["v100_rr10"]):
            self.assertEqual(self.cli("tools.qa.rd72_answer_check", "--study", study,
                "--answer", json.dumps(answer)).returncode, 0)
            self.assert_rejected(self.run_review(answer, study=study, scenario="v60_rr10"), 4, "scope_mismatch")
        self.assertEqual(before, snapshot(study))


if __name__ == "__main__":
    unittest.main()
