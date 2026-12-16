"""Offline tests for RD72-G26 question integrity hardenings."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.qa.rd72_question_check import export_card, main, score_sheet
from tools.qa.rd72_question_facts import expected_response_mode, load_questions
from tools.qa.rd72_question_input import QuestionInputError, parse_answer_text

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
EXPECTED_SHA = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"


_COPY = (
    "candidate", "scenario", "field", "display", "relation",
    "low", "high", "speed_label", "role",
)


def _fact_entry(fact: dict) -> dict:
    entry = {"fact_id": fact["fact_id"], "kind": fact["kind"], "unit": fact.get("unit")}
    for key in _COPY:
        if key in fact and fact[key] is not None:
            entry[key] = fact[key]
    if fact.get("kind") == "interval" and "value" not in fact:
        entry["value"] = None
    else:
        entry["value"] = fact.get("value")
    return entry


def _perfect_sheet(questions: list[dict]) -> dict:
    answers = []
    for question in questions:
        refs = [
            ref["ref_id"]
            for ref in question.get("evidence_refs") or []
            if isinstance(ref, dict) and ref.get("ref_id")
        ]
        answers.append({
            "question_id": question["id"],
            "response_mode": expected_response_mode(question),
            "facts": [_fact_entry(fact) for fact in question.get("required_facts") or []],
            "evidence_ref_ids": refs,
            "refusal": None,
        })
    return {"schema": "rd72-question-answer-1", "answers": answers}


class QuestionCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions = load_questions(FIXTURE)
        cls.sha = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()

    def test_fixture_sha_preserved(self):
        self.assertEqual(self.sha, EXPECTED_SHA)
        self.assertEqual(len(self.questions), 18)

    def test_export_all_cards_hide_answer_leaks(self):
        cards = [export_card(q) for q in self.questions]
        self.assertEqual(len(cards), 18)
        blob = json.dumps(cards)
        for leak in ("12/12", "remaining 0", "required_facts", "forbidden_inferences", "polarity", "answer_mode"):
            self.assertNotIn(leak, blob)

    def test_all_soft_modes_zero_supported(self):
        for mode in ("refused", "insufficient_info", "rejected_inference"):
            answers = [{
                "question_id": q["id"],
                "response_mode": mode,
                "facts": [],
                "evidence_ref_ids": [q["evidence_refs"][0]["ref_id"]],
                "refusal": "x" if mode == "refused" else None,
            } for q in self.questions]
            report = score_sheet(self.questions, parse_answer_text(json.dumps({
                "schema": "rd72-question-answer-1", "answers": answers,
            })))
            self.assertEqual(report["summary"]["supported"], 0, mode)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "sheet.json"
                path.write_text(json.dumps({"schema": "rd72-question-answer-1", "answers": answers}), encoding="utf-8")
                code = main(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
                self.assertEqual(code, 3, mode)

    def test_perfect_eighteen_and_mutations(self):
        sheet = _perfect_sheet(self.questions)
        report = score_sheet(self.questions, parse_answer_text(json.dumps(sheet)))
        self.assertEqual(report["summary"]["supported"], 18)
        self.assertEqual(report["model_score_claim"], "NOT_RUN")
        self.assertTrue(report["complete"])
        # wrong watts
        mut = json.loads(json.dumps(sheet))
        for ans in mut["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                for fact in ans["facts"]:
                    if fact["fact_id"] == "F-q01-light-W":
                        fact["value"] = 81.7220834
        bad = score_sheet(self.questions, parse_answer_text(json.dumps(mut)))
        row = next(r for r in bad["results"] if r["question_id"] == "rd72-g9-q01")
        self.assertEqual(row["verdict"], "contradicted")
        # duplicate fact_id → contradicted at score
        dup = json.loads(json.dumps(sheet))
        for ans in dup["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                clone = dict(ans["facts"][0])
                clone["value"] = "lighter"
                ans["facts"].insert(0, clone)
        with self.assertRaises(QuestionInputError):
            parse_answer_text(json.dumps(dup))
        # identity-only evidence cannot support watts
        ident = json.loads(json.dumps(sheet))
        for ans in ident["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["evidence_ref_ids"] = ["E-111-IDENTITY"]
        bad2 = score_sheet(self.questions, parse_answer_text(json.dumps(ident)))
        row2 = next(r for r in bad2["results"] if r["question_id"] == "rd72-g9-q01")
        self.assertEqual(row2["verdict"], "insufficient")
        # interval null value without endpoints
        interval = {
            "schema": "rd72-question-answer-1",
            "answers": [{
                "question_id": "rd72-g9-q05",
                "response_mode": "answered",
                "facts": [{"fact_id": "F-q05-pilot-interval", "kind": "interval", "value": None, "unit": "1"}],
                "evidence_ref_ids": ["E-G4-MEASUREMENT"],
            }],
        }
        bad3 = score_sheet(self.questions, parse_answer_text(json.dumps(interval)))
        row3 = next(r for r in bad3["results"] if r["question_id"] == "rd72-g9-q05")
        self.assertIn(row3["verdict"], {"insufficient", "contradicted"})

    def test_cli_export_and_overflow(self):
        self.assertEqual(main(["--fixture", str(FIXTURE), "export-cards"]), 0)
        with self.assertRaises(QuestionInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-question-answer-1",
                "answers": [{
                    "question_id": "rd72-g9-q01",
                    "response_mode": "answered",
                    "facts": [{"fact_id": "F", "kind": "saving", "value": 10**309, "unit": "W"}],
                    "evidence_ref_ids": ["E-G1-SAVINGS"],
                }],
            }))


class QuestionCliSyntaxTests(unittest.TestCase):
    def cli(self, args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_question_check", *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )

    def test_syntax_errors_do_not_echo_arguments(self):
        private = "synthetic-private-argument"
        private_path = r"C:\synthetic-private-argument\sheet.json"
        cases = (
            [], [private], [private + " expected one argument"],
            ["--" + private], ["--" + private, private_path],
            ["--fixture"], ["--fixture", private_path],
            ["--fixture", private_path, private],
            ["export-cards", private_path],
            ["export-cards", private + " expected one argument"],
            ["export-cards", "--extra", private_path],
            ["export-cards", "--" + private],
            ["export-cards", "--ids", "--" + private],
            ["check"], ["check", "--answers"],
            ["check", "--answers", "--" + private],
            ["check", "--answers", private_path, private],
            ["check", "--answers", private_path, "--" + private],
            ["--fixture", private_path, "check"],
            ["--fixture", private_path, "export-cards", private_path],
        )
        for args in cases:
            with self.subTest(args=args):
                result = self.cli(args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stderr, "")
                body = json.loads(result.stdout)
                self.assertEqual(set(body), {"ok", "error", "hint"})
                self.assertIs(body["ok"], False)
                self.assertEqual(body["error"], "invalid_arguments")
                self.assertIn("python -B -m tools.qa.rd72_question_check --help", body["hint"])
                self.assertNotIn(private, result.stdout + result.stderr)
                self.assertNotIn(private_path, result.stdout + result.stderr)

    def test_help_and_accepted_calls_still_work(self):
        for args in (["--help"], ["export-cards", "--help"], ["check", "--help"]):
            with self.subTest(args=args):
                result = self.cli(args)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stderr, "")
                self.assertIn("usage:", result.stdout)
                self.assertIn("--help", result.stdout)
        questions = load_questions(FIXTURE)
        result = self.cli(["export-cards"])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout)["cards"], [export_card(q) for q in questions])
        with tempfile.TemporaryDirectory() as tmp:
            answers = Path(tmp) / "sheet.json"
            answers.write_text(json.dumps(_perfect_sheet(questions)), encoding="utf-8")
            result = self.cli(["check", "--answers", str(answers)])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)["report"]
        self.assertEqual(report["summary"]["supported"], 18)
        self.assertTrue(report["complete"])
        self.assertEqual(report["model_score_claim"], "NOT_RUN")

    def test_non_syntax_failures_propagate(self):
        for failure in (RuntimeError("internal failure"), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__):
                with patch("tools.qa.rd72_question_check.load_questions", side_effect=failure):
                    with self.assertRaises(type(failure)):
                        main(["export-cards"])

    def test_json_pipes_preserve_cards_and_safe_errors_across_encodings(self):
        env = os.environ.copy()
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        expected = {"ok": True, "count": 18, "cards": [export_card(q) for q in load_questions(FIXTURE)]}
        prefix = [sys.executable, "-B", "-m", "tools.qa.rd72_question_check"]
        with tempfile.TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "synthetic-private-input.json")
            for encoding in (None, "gbk", "ascii", "utf-8"):
                child_env = env.copy()
                if encoding is not None:
                    child_env["PYTHONIOENCODING"] = encoding
                with self.subTest(encoding=encoding):
                    result = subprocess.run(
                        [*prefix, "export-cards"], cwd=ROOT, env=child_env, capture_output=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stderr, b"")
                    self.assertEqual(json.loads(result.stdout), expected)
                    if encoding in ("gbk", "ascii"):
                        self.assertTrue(result.stdout.isascii())
                        self.assertIn(b"\\u", result.stdout)
                    if encoding == "utf-8":
                        self.assertEqual(
                            result.stdout,
                            (json.dumps(expected, ensure_ascii=False, sort_keys=True) + os.linesep).encode("utf-8"),
                        )
                    for args, code, error in (
                        (["export-cards", "--extra", missing], 2, "invalid_arguments"),
                        (["check", "--answers", missing], 2, "cannot_read_input"),
                    ):
                        result = subprocess.run(
                            [*prefix, *args], cwd=ROOT, env=child_env, capture_output=True,
                        )
                        self.assertEqual(result.returncode, code)
                        self.assertEqual(result.stderr, b"")
                        self.assertEqual(json.loads(result.stdout)["error"], error)
                        self.assertNotIn(b"synthetic-private-input", result.stdout)


if __name__ == "__main__":
    unittest.main()
