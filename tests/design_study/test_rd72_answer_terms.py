"""Lexical checks for the neutral RD72 answer terminology page.

No question ids, no filled sheet, and no vocabulary generated from the bank.
"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from tools.qa.rd72_question_facts import FIXED_FIXTURE_SHA256, load_questions
from tools.qa.rd72_question_score import _text

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "tools" / "qa" / "rd72" / "ANSWER_TERMS.md"
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
FORM = ROOT / "tools" / "qa" / "rd72" / "question_form.json"
SCORE = ROOT / "tools" / "qa" / "rd72_question_score.py"
FACTS = ROOT / "tools" / "qa" / "rd72_question_facts.py"

COVERED = frozenset({
    "policy", "replay_status", "status", "quantity_name", "label",
    "label_set", "forbidden_label", "not_supported",
})
# Public spellings this page may name without assigning them to a slot.
PUBLIC_SPELLING = frozenset({"unvalidated", "NOT_RUN"})
EXPECTED_QUESTIONS = 18
EXPECTED_SLOTS = 58
EXPECTED_ROLE_FACTS = frozenset({
    "native_runs", "replays", "remaining_invocations",
    "not_preferred_single_followup", "incorrect",
})

# Parent bytes. A change here means the grader, the bank, or a #235 file moved.
LOCKED = {
    "tools/qa/rd72_question_score.py":
        "1c2fe590c4b41df0b06d5c65b039ff792b67b79ff388d24ecb233f1013d055e2",
    "tools/qa/rd72_question_facts.py":
        "605eab90ecc926e3b3ca84a4eb2942f18b0c49be56f1d52f7516c35b364fbe8c",
    "tools/qa/rd72_question_check.py":
        "18809fd5a41a03618c579197f01ef6d901b55b1458e823b42fd7f0c74db206ef",
    "tools/qa/rd72_question_submission.py":
        "d2dc13c86cb415d50783889e688f96cf74910eb7ff8c8b0ae1442512e4f6c5b3",
    "tools/qa/rd72_question_slots.py":
        "9aabbcae4882ef691bf9d11af29857f52abe400f6a842464c43bcf5b6417da45",
    "tests/design_study/fixtures/rd72_agent/questions.jsonl":
        "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6",
    "tools/qa/rd72/BLANK_SHEET.md":
        "e8aa3b2d0b2e449c84b711c470cf2cf46a14542099e89d73deae5044de1e2501",
    "tools/qa/rd72/question_form.json":
        "190a4a8eb60c831d83e8dae80f8d81f116d510ebcc5aa074bb92bdf52c2170f8",
    "tests/design_study/test_rd72_public_sheet.py":
        "d364c27b7b554431dc3bf0283db95d7c0ae4fd503c53948c5615c81cd9d19872",
    "tools/qa/rd72/QUESTION_CHECK.md":
        "d497d399c2b7d206a58e0cbe634a08f7a48ed77abf9d0646dfd649aa771ed9f8",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay_status_token(reproduced: object, scheduled: object) -> str | None:
    """Question-fact spelling from cited counts. An unavailable source stays empty."""
    if type(reproduced) is not int or type(scheduled) is not int:
        return None
    if reproduced < 0 or scheduled < 0:
        return None
    return f"{reproduced}/{scheduled}_reproduced"


class Rd72AnswerTermsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.page = PAGE.read_text(encoding="utf-8")
        cls.questions = load_questions(FIXTURE)
        cls.form = json.loads(FORM.read_text(encoding="utf-8"))

    def test_page_states_rules_without_assigning_slots(self) -> None:
        text = self.page
        for kind in COVERED:
            self.assertIn(f"`{kind}`", text)
        self.assertIn("{reproduced}/{scheduled}_reproduced", text)
        self.assertIn("`2/3_reproduced`", text)
        self.assertIn("`2/3 reproduced`", text)
        self.assertIn("来源不可用时不要填写", text)
        self.assertIn("待补", text)
        self.assertIn("不是有效性检查", text)
        self.assertIn("不是枚举强校验", text)
        self.assertIn("不改写", text)
        self.assertIn("静态索引", text)
        self.assertIn("独立重放回执", text)
        self.assertIn("`numerical_reproduction`", text)
        self.assertIn("`not_checked`", text)
        self.assertIn("`reproduced`", text)
        self.assertIn("顺序不影响", text)
        self.assertIn("不能先去重", text)
        self.assertIn("#235", text)
        self.assertIn("`W`", text)
        self.assertIn("`unvalidated`", text)
        self.assertIn("`NOT_RUN`", text)
        self.assertIn("`saving_W`", text)
        self.assertIn("不把 `unvalidated` 或 `NOT_RUN` 分到题或槽", text)
        self.assertGreaterEqual(text.count("待补"), 5)
        self.assertNotIn("12/12", text)
        self.assertNotIn("rd72-g9-q", text)
        self.assertNotIn("slot-", text)
        self.assertNotIn("F-q", text)

    def test_fictional_counts_and_unavailable_source(self) -> None:
        self.assertEqual(replay_status_token(2, 3), "2/3_reproduced")
        self.assertIsNone(replay_status_token(None, 3))
        self.assertIsNone(replay_status_token(2, None))
        self.assertIsNone(replay_status_token(True, 3))
        self.assertIsNone(replay_status_token(-1, 3))
        self.assertIn("`2/3_reproduced`", self.page)
        self.assertNotIn("12/12_reproduced", self.page)

    def test_exact_compare_is_not_an_enum(self) -> None:
        """Fictional strings only. The bank's spellings are not the expected side."""
        replay = {"kind": "replay_status", "value": "2/3_reproduced"}
        self.assertEqual(_text(replay, {"value": "2/3_reproduced"})[0], "supported")
        for other in ("2/3 reproduced", "2/3-reproduced", "2 / 3_reproduced", "not_checked"):
            self.assertEqual(_text(replay, {"value": other})[0], "contradicted", other)
        labels = {"kind": "label_set", "value": ["blue", "red"]}
        self.assertEqual(_text(labels, {"value": ["red", "blue"]})[0], "supported")
        self.assertEqual(_text(labels, {"value": ["red", "red"]})[0], "contradicted")
        self.assertEqual(_text(labels, {"value": ["Red", "blue"]})[0], "contradicted")
        self.assertEqual(_text(labels, {"value": ["red", "blue "]})[0], "contradicted")
        self.assertEqual(_text(labels, {"value": ["red", 1]})[0], "contradicted")
        ordered = {"kind": "missing_artifact", "value": ["blue", "red"]}
        self.assertEqual(_text(ordered, {"value": ["red", "blue"]})[0], "contradicted")
        self.assertEqual(_text(ordered, {"value": ["blue", "red"]})[0], "supported")

    def test_page_does_not_publish_bank_answers(self) -> None:
        text = self.page
        seen = False
        for question in self.questions:
            for fact in question["required_facts"]:
                if fact.get("kind") not in COVERED:
                    continue
                raw = fact.get("value")
                items = raw if isinstance(raw, list) else [raw]
                for item in items:
                    if not isinstance(item, str) or item in PUBLIC_SPELLING:
                        continue
                    seen = True
                    self.assertNotIn(item, text, fact.get("kind"))
        self.assertTrue(seen)
        for banned in (
            "/data1", "/home/", "questions.jsonl", "08b28aa7",
            "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933",
        ):
            self.assertNotIn(banned, text)

    def test_bank_shape_roles_and_locked_bytes(self) -> None:
        self.assertEqual(FIXED_FIXTURE_SHA256, LOCKED[
            "tests/design_study/fixtures/rd72_agent/questions.jsonl"
        ])
        self.assertEqual(len(self.questions), EXPECTED_QUESTIONS)
        slots = sum(len(question["required_facts"]) for question in self.questions)
        self.assertEqual(slots, EXPECTED_SLOTS)
        roles = [
            fact["role"]
            for question in self.questions
            for fact in question["required_facts"]
            if fact.get("role")
        ]
        self.assertEqual(set(roles), EXPECTED_ROLE_FACTS)
        self.assertEqual(len(roles), 5)
        tokens = self.form["role_vocabulary"]["tokens"]
        self.assertEqual(tokens["count"], [
            "native_runs", "replays", "remaining_invocations",
        ])
        self.assertEqual(tokens["speed_label"], [
            "not_preferred_single_followup", "preferred_single_followup",
        ])
        self.assertEqual(tokens["choice"], ["correct", "incorrect"])
        score = SCORE.read_text(encoding="utf-8")
        self.assertIn("def _label_set", score)
        self.assertIn("set(got) != set(expected)", score)
        self.assertIn("Exact string sets", score)
        for relative, digest in LOCKED.items():
            self.assertEqual(_sha256(ROOT / relative), digest, relative)
        self.assertEqual(_sha256(FACTS), LOCKED["tools/qa/rd72_question_facts.py"])
