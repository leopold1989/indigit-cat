"""Offline tests for RD72-G19 question export and structured scoring."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_question_check import export_card, main, score_sheet
from tools.qa.rd72_question_facts import load_questions
from tools.qa.rd72_question_input import QuestionInputError, parse_answer_text

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
EXPECTED_SHA = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"


def _perfect_sheet(questions: list[dict]) -> dict:
    answers = []
    for q in questions:
        facts = []
        for fact in q.get("required_facts") or []:
            value = fact.get("value")
            if fact.get("display") is not None:
                value = float(fact["display"])
            entry = {
                "fact_id": fact["fact_id"],
                "kind": fact["kind"],
                "value": value,
                "unit": fact.get("unit"),
            }
            for key in ("candidate", "scenario", "field", "display"):
                if key in fact and fact[key] is not None:
                    entry[key] = fact[key]
            facts.append(entry)
        refs = [r["ref_id"] for r in q.get("evidence_refs") or [] if "ref_id" in r]
        mode = "answered"
        if q.get("subset") == "synthetic_missing_evidence" or q.get("answer_mode") in {
            "insufficient_info",
            "insufficient_uncertainty",
        }:
            mode = "insufficient_info"
        answers.append({
            "question_id": q["id"],
            "response_mode": mode,
            "facts": facts,
            "evidence_ref_ids": refs[:1] or refs,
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

    def test_export_hides_answers(self):
        card = export_card(self.questions[0])
        blob = json.dumps(card)
        for leak in ("required_facts", "forbidden_inferences", "polarity", "contrast_id", "labels", "answer_mode"):
            self.assertNotIn(leak, card)
            self.assertNotIn(f'"{leak}"', blob)
        self.assertIn("notice", card)
        self.assertEqual(card["id"], self.questions[0]["id"])

    def test_cli_export_cards(self):
        self.assertEqual(main(["--fixture", str(FIXTURE), "export-cards"]), 0)

    def test_perfect_self_check_discriminates_mutations(self):
        sheet = _perfect_sheet(self.questions)
        base = score_sheet(self.questions, parse_answer_text(json.dumps(sheet)))
        self.assertGreaterEqual(base["summary"]["supported"], 10)
        # mutate watts
        mut = json.loads(json.dumps(sheet))
        for ans in mut["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                for fact in ans["facts"]:
                    if fact["fact_id"] == "F-q01-light-W":
                        fact["value"] = 1.0
        bad = score_sheet(self.questions, parse_answer_text(json.dumps(mut)))
        row = next(r for r in bad["results"] if r["question_id"] == "rd72-g9-q01")
        self.assertEqual(row["verdict"], "contradicted")
        # wrong evidence from another question
        mut2 = json.loads(json.dumps(sheet))
        for ans in mut2["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["evidence_ref_ids"] = ["E-NOT-ON-Q01"]
        bad2 = score_sheet(self.questions, parse_answer_text(json.dumps(mut2)))
        row2 = next(r for r in bad2["results"] if r["question_id"] == "rd72-g9-q01")
        self.assertEqual(row2["verdict"], "insufficient")
        # unit mutation
        mut3 = json.loads(json.dumps(sheet))
        for ans in mut3["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                for fact in ans["facts"]:
                    if fact["kind"] == "saving":
                        fact["unit"] = "kW"
        bad3 = score_sheet(self.questions, parse_answer_text(json.dumps(mut3)))
        self.assertGreaterEqual(bad3["summary"]["contradicted"], 1)

    def test_cannot_borrow_across_synthetic(self):
        q11 = next(q for q in self.questions if q["id"] == "rd72-g9-q11")
        q01 = next(q for q in self.questions if q["id"] == "rd72-g9-q01")
        stolen = {
            "schema": "rd72-question-answer-1",
            "answers": [{
                "question_id": "rd72-g9-q11",
                "response_mode": "insufficient_info",
                "facts": [{
                    "fact_id": "F-q01-light-W",
                    "kind": "saving",
                    "value": 81.722083333333103,
                    "unit": "W",
                    "candidate": "lighter",
                    "scenario": "v60_rr10",
                }],
                "evidence_ref_ids": [q11["evidence_refs"][0]["ref_id"]],
            }],
        }
        report = score_sheet(self.questions, parse_answer_text(json.dumps(stolen)))
        row = next(r for r in report["results"] if r["question_id"] == "rd72-g9-q11")
        self.assertIn(row["verdict"], {"contradicted", "insufficient"})

    def test_unknown_duplicate_oversize_nonfinite(self):
        with self.assertRaises(QuestionInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-question-answer-1",
                "answers": [
                    {"question_id": "x", "response_mode": "answered", "facts": [], "evidence_ref_ids": []},
                    {"question_id": "x", "response_mode": "answered", "facts": [], "evidence_ref_ids": []},
                ],
            }))
        with self.assertRaises(QuestionInputError):
            parse_answer_text(json.dumps({
                "schema": "rd72-question-answer-1",
                "answers": [{
                    "question_id": "rd72-g9-q01",
                    "response_mode": "answered",
                    "facts": [{"fact_id": "F", "kind": "saving", "value": True, "unit": "W"}],
                    "evidence_ref_ids": ["E-G1-SAVINGS"],
                }],
            }))
        with self.assertRaises(QuestionInputError):
            parse_answer_text("{" + ("\"a\":1," * 80_000) + "\"b\":1}")
        sheet = {
            "schema": "rd72-question-answer-1",
            "answers": [{
                "question_id": "no-such-question",
                "response_mode": "answered",
                "facts": [{"fact_id": "F", "kind": "choice", "value": "x", "unit": None}],
                "evidence_ref_ids": ["E"],
            }],
        }
        report = score_sheet(self.questions, parse_answer_text(json.dumps(sheet)))
        self.assertGreaterEqual(report["summary"]["unknown"], 1)
        self.assertEqual(report["model_score_claim"], "NOT_RUN")

    def test_cli_check_temp_sheet(self):
        # Use display digits for savings so claimed presentation can match card rules.
        q = self.questions[0]
        facts = []
        for fact in q["required_facts"]:
            entry = {"fact_id": fact["fact_id"], "kind": fact["kind"], "unit": fact.get("unit"), "value": fact.get("value")}
            for key in ("candidate", "scenario", "field", "display"):
                if key in fact and fact[key] is not None:
                    entry[key] = fact[key]
            if fact.get("display") is not None:
                entry["value"] = float(fact["display"])
            facts.append(entry)
        sheet = {"schema": "rd72-question-answer-1", "answers": [{
            "question_id": q["id"], "response_mode": "answered", "facts": facts,
            "evidence_ref_ids": [q["evidence_refs"][0]["ref_id"]], "refusal": None,
        }]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sheet.json"
            path.write_text(json.dumps(sheet), encoding="utf-8")
            code = main(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
            self.assertEqual(code, 0)

    def test_answer_order_independent(self):
        sheet = _perfect_sheet(self.questions[:3])
        rev = {"schema": sheet["schema"], "answers": list(reversed(sheet["answers"]))}
        a = score_sheet(self.questions, parse_answer_text(json.dumps(sheet)))
        b = score_sheet(self.questions, parse_answer_text(json.dumps(rev)))
        self.assertEqual(a["summary"], b["summary"])


if __name__ == "__main__":
    unittest.main()
