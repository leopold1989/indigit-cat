"""Offline checks for RD72-G39 public blank fill guide (no answer key in public files)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_question_check import score_sheet
from tools.qa.rd72_question_facts import expected_response_mode, load_questions
from tools.qa.rd72_question_input import parse_answer_text
from tools.qa.rd72_question_slots import convert_sheet

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
BLANK = ROOT / "tools" / "qa" / "rd72" / "BLANK_SHEET.md"
FORM = ROOT / "tools" / "qa" / "rd72" / "question_form.json"
EXPECTED_SHA = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"
EXPECTED_QUESTIONS = 18
EXPECTED_SLOTS = 58

# Public materials must not embed these (values / internals).
_BANNED_PUBLIC = (
    "F-q01-",
    "F-q09-",
    "F-q17-",
    "answer_mode",
    "required_facts",
    "forbidden_inferences",
    # Watt answers from the bank (not present on export-cards question text).
    "81.722083",
    "393.840020",
)


def _fact_entry(fact: dict) -> dict:
    entry = {"fact_id": fact["fact_id"], "kind": fact["kind"], "unit": fact.get("unit")}
    for key in (
        "candidate", "scenario", "field", "display", "relation",
        "low", "high", "speed_label", "role",
    ):
        if key in fact and fact[key] is not None:
            entry[key] = fact[key]
    if fact.get("kind") == "interval" and "value" not in fact:
        entry["value"] = None
    else:
        entry["value"] = fact.get("value")
    return entry


class PublicBlankSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions = load_questions(FIXTURE)
        cls.form = json.loads(FORM.read_text(encoding="utf-8"))
        cls.blank_text = BLANK.read_text(encoding="utf-8")
        cls.form_text = FORM.read_text(encoding="utf-8")

    def test_counts_stable_order_and_links(self):
        self.assertEqual(hashlib.sha256(FIXTURE.read_bytes()).hexdigest(), EXPECTED_SHA)
        self.assertEqual(self.form["schema"], "rd72-public-question-form-1")
        self.assertEqual(self.form["question_count"], EXPECTED_QUESTIONS)
        self.assertEqual(self.form["slot_count"], EXPECTED_SLOTS)
        self.assertEqual(len(self.form["questions"]), EXPECTED_QUESTIONS)
        self.assertEqual(len(self.questions), EXPECTED_QUESTIONS)
        self.assertIn("question_form.json", self.blank_text)
        self.assertIn("BLANK_SHEET", self.blank_text)
        self.assertIn(EXPECTED_SHA, self.blank_text)
        self.assertIn(EXPECTED_SHA, self.form_text)

        seen_ids: list[str] = []
        slot_total = 0
        for index, row in enumerate(self.form["questions"]):
            qid = row["question_id"]
            self.assertEqual(qid, self.questions[index]["id"])
            self.assertNotIn(qid, seen_ids)
            seen_ids.append(qid)
            slots = row["slots"]
            self.assertEqual(len(slots), row["slot_count"])
            for i, slot in enumerate(slots, start=1):
                self.assertEqual(slot["slot"], f"slot-{i}")
                self.assertTrue(slot.get("must_be_filled_by_answerer"))
                self.assertTrue(slot.get("asks"))
                self.assertTrue(slot.get("kind"))
                self.assertTrue(slot.get("fill_fields"))
            slot_total += len(slots)
            self.assertIn(f"`{qid}`", self.blank_text)
        self.assertEqual(slot_total, EXPECTED_SLOTS)
        self.assertEqual(seen_ids, [q["id"] for q in self.questions])

    def test_public_materials_have_no_answer_leaks(self):
        for blob_name, blob in (("BLANK", self.blank_text), ("FORM", self.form_text)):
            for token in _BANNED_PUBLIC:
                self.assertNotIn(token, blob, f"{blob_name} leaked {token!r}")
            # No internal fact_id pattern
            self.assertNotIn("F-q", blob, blob_name)

    def test_slots_align_with_bank_metadata_without_publishing_values(self):
        """Test-side required_facts order must match public slots (kind + public locators)."""
        locator_keys = ("candidate", "scenario", "field", "speed_label")
        for question, row in zip(self.questions, self.form["questions"]):
            facts = question.get("required_facts") or []
            self.assertEqual(len(facts), len(row["slots"]), question["id"])
            for fact, slot in zip(facts, row["slots"]):
                self.assertEqual(fact["kind"], slot["kind"], (question["id"], slot["slot"]))
                if fact.get("unit") is not None:
                    self.assertEqual(fact.get("unit"), slot.get("unit"))
                for key in locator_keys:
                    if fact.get(key) is not None:
                        self.assertEqual(
                            fact[key],
                            (slot.get("locators") or {}).get(key),
                            (question["id"], slot["slot"], key),
                        )
                # Public slot must not carry the expected value/display fields.
                self.assertNotIn("value", slot)
                self.assertNotIn("display", slot)
                dumped = json.dumps(slot)
                expected = fact.get("value")
                # Only reject embedded numeric/long answers; short option tokens may
                # appear in the public "asks" wording (lighter / lower_drag).
                if expected is not None and not isinstance(expected, (list, dict)):
                    text = str(expected)
                    if any(ch.isdigit() for ch in text) and len(text) >= 6:
                        self.assertNotIn(text, dumped)

    def test_empty_and_blank_form_do_not_score(self):
        empty = {
            "schema": "rd72-question-submission-1",
            "answers": [{
                "question_id": self.questions[0]["id"],
                "response_mode": "refused",
                "facts": [],
                "evidence_ref_ids": [],
                "refusal": "blank",
            }],
        }
        converted = convert_sheet(self.questions, empty)
        report = score_sheet(self.questions, converted)
        self.assertEqual(report["summary"]["supported"], 0)

        # Structurally complete empty slots (null values) must not become supported.
        q01 = self.form["questions"][0]
        facts = []
        for slot in q01["slots"]:
            row = {"slot": slot["slot"], "kind": slot["kind"], "value": None, "unit": slot.get("unit")}
            facts.append(row)
        hollow = {
            "schema": "rd72-question-submission-1",
            "answers": [{
                "question_id": q01["question_id"],
                "response_mode": "answered",
                "facts": facts,
                "evidence_ref_ids": list(q01["evidence_ref_ids"]),
                "refusal": None,
            }],
        }
        hollow_report = score_sheet(self.questions, convert_sheet(self.questions, hollow))
        self.assertNotEqual(
            next(r["verdict"] for r in hollow_report["results"] if r["question_id"] == q01["question_id"]),
            "supported",
        )

    def test_missing_or_duplicate_slot_in_form_would_fail_alignment(self):
        # Guard: deleting a slot or duplicating one breaks the 58 count / alignment contract.
        broken = json.loads(json.dumps(self.form))
        broken["questions"][0]["slots"].pop()
        self.assertNotEqual(
            sum(len(q["slots"]) for q in broken["questions"]),
            EXPECTED_SLOTS,
        )
        dup = json.loads(json.dumps(self.form))
        dup["questions"][0]["slots"].append(dup["questions"][0]["slots"][0])
        slots = [s["slot"] for s in dup["questions"][0]["slots"]]
        self.assertNotEqual(len(slots), len(set(slots)))

    def test_subprocess_fill_numeric_and_qualitative_without_runtime_bank_read_by_answerer(self):
        """
        Answerer-side sheet is built from public slot ids + test-injected values only
        inside this test process (simulating a human who read evidence). Convert via
        real CLI; wrong unit still fails.
        """
        # Test-side oracle for two questions only (not written into public files).
        q01 = next(q for q in self.questions if q["id"] == "rd72-g9-q01")
        q07 = next(q for q in self.questions if q["id"] == "rd72-g9-q07")
        native_q01 = {
            "question_id": q01["id"],
            "response_mode": expected_response_mode(q01),
            "facts": [_fact_entry(f) for f in q01["required_facts"]],
            "evidence_ref_ids": [r["ref_id"] for r in q01["evidence_refs"] if "ref_id" in r],
            "refusal": None,
        }
        native_q07 = {
            "question_id": q07["id"],
            "response_mode": expected_response_mode(q07),
            "facts": [_fact_entry(f) for f in q07["required_facts"]],
            "evidence_ref_ids": [r["ref_id"] for r in q07["evidence_refs"] if "ref_id" in r],
            "refusal": None,
        }

        def to_slots(item: dict) -> dict:
            facts = []
            for index, fact in enumerate(item["facts"], start=1):
                row = {k: v for k, v in fact.items() if k != "fact_id"}
                row["slot"] = f"slot-{index}"
                facts.append(row)
            return {**item, "facts": facts}

        sheet = {
            "schema": "rd72-question-submission-1",
            "answers": [to_slots(native_q01), to_slots(native_q07)],
        }
        # Ensure public blobs do not contain the numeric tokens we are about to submit.
        for fact in native_q01["facts"]:
            if fact.get("kind") == "saving" and fact.get("value") is not None:
                self.assertNotIn(str(fact["value"]), self.form_text)
                self.assertNotIn(str(fact["value"]), self.blank_text)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "filled.json"
            path.write_text(json.dumps(sheet), encoding="utf-8")
            converted = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(path)],
                cwd=ROOT, capture_output=True, check=False,
            )
            self.assertEqual(converted.returncode, 0, converted.stderr)
            body = json.loads(converted.stdout.decode("utf-8"))
            self.assertEqual(set(body), {"schema", "answers"})
            out = Path(tmp) / "answers.json"
            out.write_bytes(converted.stdout)
            graded = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_check",
                 "check", "--answers", str(out)],
                cwd=ROOT, capture_output=True, check=False,
            )
            report = json.loads(graded.stdout.decode("utf-8"))["report"]
            by_q = {r["question_id"]: r["verdict"] for r in report["results"]}
            self.assertEqual(by_q["rd72-g9-q01"], "supported")
            self.assertEqual(by_q["rd72-g9-q07"], "supported")

            # Wrong unit on a saving slot → not supported for q01.
            bad = json.loads(json.dumps(sheet))
            for fact in bad["answers"][0]["facts"]:
                if fact.get("kind") == "saving":
                    fact["unit"] = "kW"
                    break
            bad_path = Path(tmp) / "bad.json"
            bad_path.write_text(json.dumps(bad), encoding="utf-8")
            bad_conv = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(bad_path)],
                cwd=ROOT, capture_output=True, check=False,
            )
            self.assertEqual(bad_conv.returncode, 0)
            bad_out = Path(tmp) / "bad-answers.json"
            bad_out.write_bytes(bad_conv.stdout)
            bad_grade = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_check",
                 "check", "--answers", str(bad_out)],
                cwd=ROOT, capture_output=True, check=False,
            )
            bad_report = json.loads(bad_grade.stdout.decode("utf-8"))["report"]
            self.assertNotEqual(
                next(r["verdict"] for r in bad_report["results"] if r["question_id"] == "rd72-g9-q01"),
                "supported",
            )

    def test_docs_do_not_import_scoring_modules_at_answerer_runtime(self):
        # The public guide files are data/docs only; this test module may import scorers.
        self.assertTrue(BLANK.is_file())
        self.assertTrue(FORM.is_file())
        # Answerer workflow named in the markdown.
        for needle in ("export-cards", "slot-", "rd72_question_submission", "convert"):
            self.assertIn(needle, self.blank_text)


if __name__ == "__main__":
    unittest.main()
