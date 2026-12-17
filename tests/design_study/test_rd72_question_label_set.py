"""label_set values compare as exact string sets. Other lists stay ordered."""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_question_check import score_sheet
from tools.qa.rd72_question_facts import NUMERIC_KINDS, expected_response_mode, load_questions
from tools.qa.rd72_question_input import QuestionInputError, parse_answer_text
from tools.qa.rd72_question_score import score_one
from tools.qa.rd72_question_slots import convert_sheet

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
DOC = ROOT / "tools" / "qa" / "rd72" / "QUESTION_CHECK.md"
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


def _to_submission(native: dict) -> dict:
    answers = []
    for item in native["answers"]:
        facts = []
        for index, fact in enumerate(item["facts"], start=1):
            row = {key: value for key, value in fact.items() if key != "fact_id"}
            row["slot"] = f"slot-{index}"
            facts.append(row)
        answers.append({**item, "facts": facts})
    return {"schema": "rd72-question-submission-1", "answers": answers}


def _replace_value(sheet: dict, question_id: str, fact_id: str, value) -> dict:
    updated = json.loads(json.dumps(sheet))
    for answer in updated["answers"]:
        if answer["question_id"] != question_id:
            continue
        for fact in answer["facts"]:
            if fact["fact_id"] == fact_id:
                fact["value"] = value
                return updated
    raise AssertionError("fact not on sheet")


def _answer(sheet: dict, question_id: str) -> dict:
    for answer in sheet["answers"]:
        if answer["question_id"] == question_id:
            return answer
    raise AssertionError("question not on sheet")


def _summary(report: dict) -> dict:
    return report["summary"]


def _row(report: dict, question_id: str) -> dict:
    return next(row for row in report["results"] if row.get("question_id") == question_id)


def _reason(report: dict, question_id: str, fact_id: str) -> str:
    row = _row(report, question_id)
    return next(item["reason"] for item in row["fact_results"] if item["fact_id"] == fact_id)


def _cli(module: str, flag: str, command: str, sheet: dict) -> subprocess.CompletedProcess[bytes]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sheet.json"
        path.write_text(json.dumps(sheet), encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-B", "-m", module, "--fixture", str(FIXTURE), command, flag, str(path)],
            cwd=ROOT,
            capture_output=True,
        )


class _SameText:
    """Not a str. str() equals the label so ordered coercion would accept it."""

    def __init__(self, text: str) -> None:
        self._text = text

    def __str__(self) -> str:
        return self._text


class LabelSetSemanticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.questions = load_questions(FIXTURE)
        cls.by_id = {question["id"]: question for question in cls.questions}
        cls.native = _perfect_sheet(cls.questions)
        found = []
        for question in cls.questions:
            facts = [
                fact for fact in question.get("required_facts") or []
                if fact.get("kind") == "label_set"
            ]
            if facts:
                found.append((question, facts[0]))
        if len(found) != 1:
            raise AssertionError("expected one label_set fact in the offline fixture")
        cls.question, cls.fact = found[0]
        cls.qid = cls.question["id"]
        cls.fid = cls.fact["fact_id"]
        labels = cls.fact.get("value")
        if not isinstance(labels, list) or len(labels) < 2:
            raise AssertionError("label_set fixture value is not a multi-element list")
        if any(type(item) is not str for item in labels):
            raise AssertionError("label_set fixture value is not an exact string array")
        if len(labels) != len(set(labels)):
            raise AssertionError("label_set fixture value repeats an element")
        cls.labels = list(labels)

    def _score(self, sheet: dict) -> dict:
        return score_sheet(self.questions, parse_answer_text(json.dumps(sheet)))

    def _score_submission(self, sheet: dict) -> dict:
        converted = convert_sheet(self.questions, _to_submission(sheet))
        return score_sheet(self.questions, converted)

    def test_doc_states_set_semantics_without_changing_threshold(self) -> None:
        text = DOC.read_text(encoding="utf-8")
        self.assertIn(EXPECTED_SHA, text)
        self.assertIn("NOT_RUN", text)
        self.assertIn("unvalidated", text)
        self.assertIn("`label_set`", text)
        self.assertIn("按集合比较", text)
        self.assertIn("有序序列", text)
        self.assertIn("不折叠大小写", text)
        self.assertIn("不去空白", text)
        self.assertIn("不能先去重", text)
        self.assertNotIn(json.dumps(self.labels, ensure_ascii=False), text)
        self.assertNotIn(json.dumps(list(reversed(self.labels)), ensure_ascii=False), text)

    def test_all_permutations_supported_on_scorer_and_submission(self) -> None:
        for permutation in itertools.permutations(self.labels):
            sheet = _replace_value(self.native, self.qid, self.fid, list(permutation))
            with self.subTest(entry="score", order=permutation != tuple(self.labels)):
                report = self._score(sheet)
                self.assertEqual(_summary(report)["supported"], 18)
                self.assertEqual(_summary(report)["contradicted"], 0)
                self.assertTrue(report["complete"])
                self.assertEqual(report["model_score_claim"], "NOT_RUN")
                self.assertEqual(_row(report, self.qid)["verdict"], "supported")
                self.assertEqual(_reason(report, self.qid, self.fid), "list value matches")
            with self.subTest(entry="submission", order=permutation != tuple(self.labels)):
                report = self._score_submission(sheet)
                self.assertEqual(_summary(report)["supported"], 18)
                self.assertEqual(_row(report, self.qid)["verdict"], "supported")
                self.assertEqual(report["model_score_claim"], "NOT_RUN")

    def test_duplicate_missing_and_extra_rejected(self) -> None:
        cases = {
            "duplicate": self.labels + [self.labels[0]],
            "missing": self.labels[:-1],
            "extra": self.labels + [self.labels[0] + " "],
        }
        for name, value in cases.items():
            sheet = _replace_value(self.native, self.qid, self.fid, value)
            for entry, report in (
                ("score", self._score(sheet)),
                ("submission", self._score_submission(sheet)),
            ):
                with self.subTest(entry=entry, case=name):
                    self.assertEqual(_summary(report)["supported"], 17)
                    self.assertEqual(_summary(report)["contradicted"], 1)
                    self.assertEqual(_row(report, self.qid)["verdict"], "contradicted")
                    self.assertEqual(_reason(report, self.qid, self.fid), "list value differs")
                    self.assertEqual(report["model_score_claim"], "NOT_RUN")

    def test_case_space_empty_null_and_types_rejected(self) -> None:
        changed = None
        for index, label in enumerate(self.labels):
            if any(character.isalpha() for character in label):
                chars = list(label)
                for position, character in enumerate(chars):
                    if character.isalpha():
                        chars[position] = character.swapcase()
                        break
                changed = list(self.labels)
                changed[index] = "".join(chars)
                self.assertNotEqual(changed[index], label)
                break
        self.assertIsNotNone(changed)
        spaced = list(self.labels)
        spaced[0] = f" {self.labels[0]} "
        self.assertNotEqual(spaced[0].strip(), spaced[0])
        cases = {
            "case": changed,
            "space": spaced,
            "empty": [],
            "null": None,
            "scalar": self.labels[0],
        }
        for name, value in cases.items():
            sheet = _replace_value(self.native, self.qid, self.fid, value)
            for entry, report in (
                ("score", self._score(sheet)),
                ("submission", self._score_submission(sheet)),
            ):
                with self.subTest(entry=entry, case=name):
                    self.assertEqual(_row(report, self.qid)["verdict"], "contradicted")
                    self.assertEqual(_reason(report, self.qid, self.fid), "list value differs")

        self.assertNotIn("0", self.labels)
        numbered = _replace_value(self.native, self.qid, self.fid, [0, *self.labels[1:]])
        report = self._score(numbered)
        self.assertEqual(_reason(report, self.qid, self.fid), "list value differs")

        with_null = _replace_value(self.native, self.qid, self.fid, [None, *self.labels[1:]])
        report = self._score(with_null)
        self.assertEqual(_reason(report, self.qid, self.fid), "list value differs")

        boolean = _replace_value(self.native, self.qid, self.fid, [True, *self.labels[1:]])
        with self.assertRaises(QuestionInputError):
            parse_answer_text(json.dumps(boolean))

        wrapped = list(self.labels)
        wrapped[0] = _SameText(self.labels[0])
        direct = json.loads(json.dumps(self.native))
        for fact in _answer(direct, self.qid)["facts"]:
            if fact["fact_id"] == self.fid:
                fact["value"] = wrapped
        scored = score_one(self.by_id[self.qid], _answer(direct, self.qid))
        self.assertEqual(scored["verdict"], "contradicted")
        self.assertEqual(
            next(item["reason"] for item in scored["fact_results"] if item["fact_id"] == self.fid),
            "list value differs",
        )

    def test_incomplete_evidence_still_insufficient(self) -> None:
        refs = [
            ref["ref_id"]
            for ref in self.question.get("evidence_refs") or []
            if isinstance(ref, dict) and isinstance(ref.get("ref_id"), str)
        ]
        self.assertGreaterEqual(len(refs), 1)
        reversed_labels = list(reversed(self.labels))
        one = json.loads(json.dumps(_replace_value(self.native, self.qid, self.fid, reversed_labels)))
        _answer(one, self.qid)["evidence_ref_ids"] = refs[:1]
        kept = self._score(one)
        self.assertEqual(_row(kept, self.qid)["verdict"], "supported")

        empty = json.loads(json.dumps(_replace_value(self.native, self.qid, self.fid, reversed_labels)))
        _answer(empty, self.qid)["evidence_ref_ids"] = []
        missing = self._score(empty)
        self.assertEqual(_row(missing, self.qid)["verdict"], "insufficient")
        self.assertEqual(_summary(missing)["supported"], 17)
        self.assertEqual(_summary(missing)["contradicted"], 0)
        self.assertIn(
            "cited evidence does not support this fact",
            {item["reason"] for item in _row(missing, self.qid)["fact_results"]},
        )

        foreign = json.loads(json.dumps(self.native))
        _answer(foreign, self.qid)["evidence_ref_ids"] = ["E-NOT-ON-THIS-QUESTION"]
        rejected = self._score(foreign)
        self.assertEqual(_row(rejected, self.qid)["verdict"], "insufficient")
        self.assertFalse(_row(rejected, self.qid)["evidence"]["ok"])

        omitted = json.loads(json.dumps(self.native))
        _answer(omitted, self.qid)["facts"] = [
            fact for fact in _answer(omitted, self.qid)["facts"] if fact["fact_id"] != self.fid
        ]
        gap = self._score(omitted)
        self.assertEqual(_row(gap, self.qid)["verdict"], "insufficient")
        self.assertIn(self.fid, _row(gap, self.qid)["missing_facts"])

    def test_forbidden_label_stays_exact_and_banned_token_still_flags(self) -> None:
        banned = [
            item for item in (self.question.get("forbidden_inferences") or [])
            if isinstance(item, str) and item
        ]
        self.assertTrue(banned)
        forbidden = next(
            fact for fact in self.question["required_facts"]
            if fact.get("kind") == "forbidden_label" and isinstance(fact.get("value"), str)
        )
        wrong = _replace_value(
            self.native, self.qid, forbidden["fact_id"], forbidden["value"] + "x",
        )
        report = self._score(wrong)
        self.assertEqual(_row(report, self.qid)["verdict"], "contradicted")
        self.assertEqual(_reason(report, self.qid, forbidden["fact_id"]), "value differs")
        self.assertEqual(_reason(report, self.qid, self.fid), "list value matches")

        contaminated = _replace_value(self.native, self.qid, self.fid, self.labels + [banned[0]])
        flagged = self._score(contaminated)
        self.assertEqual(_row(flagged, self.qid)["verdict"], "contradicted")
        self.assertIn("forbidden_inference_token", _row(flagged, self.qid)["forbidden_flags"])

    def test_other_lists_remain_ordered(self) -> None:
        ordered = None
        for question in self.questions:
            for fact in question.get("required_facts") or []:
                value = fact.get("value")
                if fact.get("kind") == "label_set" or not isinstance(value, list):
                    continue
                if list(reversed(value)) != list(value):
                    ordered = (question, fact, list(value))
                    break
            if ordered:
                break
        self.assertIsNotNone(ordered)
        question, fact, value = ordered
        sheet = _replace_value(self.native, question["id"], fact["fact_id"], list(reversed(value)))
        report = self._score(sheet)
        self.assertEqual(_row(report, question["id"])["verdict"], "contradicted")
        self.assertEqual(_reason(report, question["id"], fact["fact_id"]), "list value differs")
        submitted = self._score_submission(sheet)
        self.assertEqual(_row(submitted, question["id"])["verdict"], "contradicted")

    def test_role_unit_and_numeric_precision_unchanged(self) -> None:
        role = next(
            (question, fact)
            for question in self.questions
            for fact in question.get("required_facts") or []
            if isinstance(fact.get("role"), str) and fact["role"]
        )
        sheet = json.loads(json.dumps(self.native))
        for fact in _answer(sheet, role[0]["id"])["facts"]:
            if fact["fact_id"] == role[1]["fact_id"]:
                fact["role"] = fact["role"] + "x"
        report = self._score(sheet)
        self.assertEqual(_reason(report, role[0]["id"], role[1]["fact_id"]), "fact attribute mismatch")

        unit = next(
            (question, fact)
            for question in self.questions
            for fact in question.get("required_facts") or []
            if fact.get("unit") == "W"
        )
        sheet = _replace_value(self.native, unit[0]["id"], unit[1]["fact_id"], unit[1]["value"])
        for fact in _answer(sheet, unit[0]["id"])["facts"]:
            if fact["fact_id"] == unit[1]["fact_id"]:
                fact["unit"] = "kW"
        report = self._score(sheet)
        self.assertEqual(_reason(report, unit[0]["id"], unit[1]["fact_id"]), "unit mismatch")

        numeric = next(
            (question, fact)
            for question in self.questions
            for fact in question.get("required_facts") or []
            if fact.get("kind") in NUMERIC_KINDS and fact.get("value") is not None
        )
        token = str(numeric[1]["value"])
        self.assertTrue(token[-1].isdigit())
        bumped = token[:-1] + ("0" if token[-1] != "0" else "1")
        sheet = _replace_value(self.native, numeric[0]["id"], numeric[1]["fact_id"], bumped)
        report = self._score(sheet)
        self.assertEqual(_row(report, numeric[0]["id"])["verdict"], "contradicted")
        self.assertIn("differs", _reason(report, numeric[0]["id"], numeric[1]["fact_id"]))

    def test_cli_contrast_and_eighteen_positive(self) -> None:
        perfect = _cli(
            "tools.qa.rd72_question_check", "--answers", "check", self.native,
        )
        self.assertEqual(perfect.returncode, 0)
        self.assertEqual(perfect.stderr, b"")
        perfect_body = json.loads(perfect.stdout.decode("utf-8"))
        self.assertTrue(perfect_body["ok"])
        self.assertEqual(perfect_body["report"]["summary"]["supported"], 18)
        self.assertEqual(perfect_body["report"]["model_score_claim"], "NOT_RUN")

        reversed_sheet = _replace_value(self.native, self.qid, self.fid, list(reversed(self.labels)))
        checked = _cli(
            "tools.qa.rd72_question_check", "--answers", "check", reversed_sheet,
        )
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(checked.stderr, b"")
        checked_body = json.loads(checked.stdout.decode("utf-8"))
        self.assertEqual(checked_body["report"]["summary"], {
            "supported": 18, "contradicted": 0, "insufficient": 0, "unknown": 0,
        })

        duplicated = _replace_value(
            self.native, self.qid, self.fid, self.labels + [self.labels[0]],
        )
        bad = _cli("tools.qa.rd72_question_check", "--answers", "check", duplicated)
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stderr, b"")
        bad_body = json.loads(bad.stdout.decode("utf-8"))
        self.assertEqual(bad_body["report"]["summary"]["supported"], 17)
        self.assertEqual(bad_body["report"]["summary"]["contradicted"], 1)

        slot_reversed = _to_submission(reversed_sheet)
        slot_duplicated = _to_submission(duplicated)
        converted = _cli(
            "tools.qa.rd72_question_submission", "--sheet", "convert", slot_reversed,
        )
        self.assertEqual(converted.returncode, 0)
        self.assertEqual(converted.stderr, b"")
        self.assertTrue(converted.stdout.startswith(b"{"))

        submitted = _cli(
            "tools.qa.rd72_question_submission", "--sheet", "check", slot_reversed,
        )
        self.assertEqual(submitted.returncode, 0, submitted.stderr)
        self.assertEqual(submitted.stderr, b"")
        submitted_body = json.loads(submitted.stdout.decode("utf-8"))
        self.assertTrue(submitted_body["ok"])
        self.assertEqual(submitted_body["report"]["summary"]["supported"], 18)
        self.assertEqual(submitted_body["report"]["model_score_claim"], "NOT_RUN")

        submitted_bad = _cli(
            "tools.qa.rd72_question_submission", "--sheet", "check", slot_duplicated,
        )
        self.assertEqual(submitted_bad.returncode, 1)
        self.assertEqual(submitted_bad.stderr, b"")
        submitted_bad_body = json.loads(submitted_bad.stdout.decode("utf-8"))
        self.assertEqual(submitted_bad_body["report"]["summary"]["supported"], 17)
        self.assertEqual(submitted_bad_body["report"]["summary"]["contradicted"], 1)


if __name__ == "__main__":
    unittest.main()
