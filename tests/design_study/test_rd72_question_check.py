"""Offline tests for RD72-G26 question integrity hardenings."""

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


def _fact_entry(fact: dict) -> dict:
    entry = {"fact_id": fact["fact_id"], "kind": fact["kind"], "unit": fact.get("unit")}
    for key in ("candidate", "scenario", "field", "display", "relation", "low", "high"):
        if key in fact and fact[key] is not None:
            entry[key] = fact[key]
    if fact.get("kind") == "interval":
        entry["value"] = fact.get("relation")
        return entry
    value = fact.get("value")
    if fact.get("display") is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
        value = float(fact["display"])
    entry["value"] = value
    return entry


def _perfect_sheet(questions: list[dict]) -> dict:
    answers = []
    for q in questions:
        facts = [_fact_entry(f) for f in q.get("required_facts") or []]
        refs = [r["ref_id"] for r in q.get("evidence_refs") or [] if "ref_id" in r]
        # Prefer non-identity ref first for savings support.
        ordered = sorted(refs, key=lambda r: 0 if r != "E-111-IDENTITY" else 1)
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
            "evidence_ref_ids": ordered[:2] or ordered,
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
        parsed_dup = parse_answer_text(json.dumps(dup))
        bad_dup = score_sheet(self.questions, parsed_dup)
        row_dup = next(r for r in bad_dup["results"] if r["question_id"] == "rd72-g9-q01")
        self.assertEqual(row_dup["verdict"], "contradicted")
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


if __name__ == "__main__":
    unittest.main()
