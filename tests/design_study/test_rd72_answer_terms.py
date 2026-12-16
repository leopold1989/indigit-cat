"""Lexical checks for the neutral RD72 answer terminology page.

No question ids, no filled sheet, and no vocabulary generated from the bank.
Ordinary text must be its LF bytes or one uniform CRLF checkout of those bytes.
A second LF-to-CRLF pass on CRLF bytes is CRCRLF and is not a checkout.
The question-bank JSONL stays byte-exact. Git is not consulted.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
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

# Canonical LF SHA-256. Seven files still match the pre-#235 bytes locked by
# G86 (34206478, parent #224 9dc6bb38). #235 authorized three replacements;
# those bytes are 844238dd and were already in #266 (88d66c01):
#
#   tools/qa/rd72/question_form.json
#     old 190a4a8eb60c831d83e8dae80f8d81f116d510ebcc5aa074bb92bdf52c2170f8
#     new 2710df96178ca2f5ab56e4106ff082be6e0ed7006c2451ee76514408f6f13291
#     source 844238dd. This task does not edit that file.
#   tests/design_study/test_rd72_public_sheet.py
#     old d364c27b7b554431dc3bf0283db95d7c0ae4fd503c53948c5615c81cd9d19872
#     new ec2a2cc91487e4623d0b6b12e10d5afe22f62b0722f86884702cfb02ef75faf0
#     source 844238dd. This task does not edit that file.
#   tools/qa/rd72/BLANK_SHEET.md
#     old e8aa3b2d0b2e449c84b711c470cf2cf46a14542099e89d73deae5044de1e2501
#     #235 6fca9bb8695abe841e37a065e0a618f5661bcb5fa9c4df07f18409e5118da78c
#     new 301bf8bf0b1aa9f2ffe51d67f2e41629abaa19881f6425d8933b34bbdcf00003
#     source this commit: local links to ANSWER_TERMS.md and id="artifact-index".
#
# The nine TEXT_LF paths are ordinary Git text. A checkout may be the LF bytes
# or the same bytes with every LF written as CRLF and no other change.
# Replacing LF with CRLF again on that CRLF buffer yields CRCRLF and is rejected.
# questions.jsonl is -text in
# tests/design_study/fixtures/rd72_agent/.gitattributes and must match exactly.
# This module does not read Git config, attributes, or the index.
TEXT_LF = {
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
    "tools/qa/rd72/BLANK_SHEET.md":
        "301bf8bf0b1aa9f2ffe51d67f2e41629abaa19881f6425d8933b34bbdcf00003",
    "tools/qa/rd72/question_form.json":
        "2710df96178ca2f5ab56e4106ff082be6e0ed7006c2451ee76514408f6f13291",
    "tests/design_study/test_rd72_public_sheet.py":
        "ec2a2cc91487e4623d0b6b12e10d5afe22f62b0722f86884702cfb02ef75faf0",
    "tools/qa/rd72/QUESTION_CHECK.md":
        "d497d399c2b7d206a58e0cbe634a08f7a48ed77abf9d0646dfd649aa771ed9f8",
}
EXACT_LF = {
    "tests/design_study/fixtures/rd72_agent/questions.jsonl":
        "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6",
}
_MARKDOWN_HREF = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_STALE_JOIN = (
    "另一分支",
    "以后再统一交叉引用",
    "等另一分支再接入",
    "本页不改那份空白表",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_uniform_crlf(data: bytes) -> bool:
    """True when every newline is CRLF. A bare CR or a bare LF is false."""
    if b"\n" not in data:
        return False
    index = 0
    size = len(data)
    while index < size:
        byte = data[index]
        if byte == 0x0D:
            if index + 1 >= size or data[index + 1] != 0x0A:
                return False
            index += 2
            continue
        if byte == 0x0A:
            return False
        index += 1
    return True


def canonical_lf_bytes(data: bytes) -> bytes | None:
    """LF bytes for a pure LF file or a uniform CRLF checkout of that file.

    Mixed CR, a BOM, or any other translation returns None. CR bytes are not
    stripped, and CRLF pairs are not replaced, unless the whole file is uniform.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        return None
    if b"\r" not in data:
        return data
    if not _is_uniform_crlf(data):
        return None
    restored = data.replace(b"\r\n", b"\n")
    if b"\r" in restored or restored.count(b"\n") != data.count(b"\n"):
        return None
    return restored


def text_checkout_matches(data: bytes, lf_digest: str) -> bool:
    view = canonical_lf_bytes(data)
    if view is None:
        return False
    return _sha256(view) == lf_digest


def exact_checkout_matches(data: bytes, digest: str) -> bool:
    return _sha256(data) == digest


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
        bank = "tests/design_study/fixtures/rd72_agent/questions.jsonl"
        self.assertEqual(FIXED_FIXTURE_SHA256, EXACT_LF[bank])
        self.assertEqual(len(TEXT_LF) + len(EXACT_LF), 10)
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
        for relative, digest in TEXT_LF.items():
            data = (ROOT / relative).read_bytes()
            self.assertTrue(text_checkout_matches(data, digest), relative)
            view = canonical_lf_bytes(data)
            self.assertIsNotNone(view, relative)
            assert view is not None
            self.assertEqual(_sha256(view), digest, relative)
        for relative, digest in EXACT_LF.items():
            data = (ROOT / relative).read_bytes()
            self.assertTrue(exact_checkout_matches(data, digest), relative)
            self.assertNotIn(b"\r", data, relative)
        self.assertTrue(text_checkout_matches(
            FACTS.read_bytes(), TEXT_LF["tools/qa/rd72_question_facts.py"],
        ))

    def test_checkout_counterexamples_on_copies_outside_the_tree(self) -> None:
        """Byte copies only. This is not a Windows checkout and does not touch Git.

        Disk bytes are accepted only after the whole file matches the locked
        digest as pure LF or as one uniform CRLF checkout. Copies are built
        from that confirmed LF content. LF-to-CRLF on bytes that are already
        CRLF is CRCRLF and is a negative example.
        """
        with tempfile.TemporaryDirectory(prefix="rd72-g99-checkout-bytes-") as tmp:
            temp = Path(tmp).resolve()
            self.assertFalse(temp.is_relative_to(ROOT.resolve()))
            for relative, digest in TEXT_LF.items():
                source = ROOT / relative
                disk = source.read_bytes()
                self.assertTrue(text_checkout_matches(disk, digest), relative)
                lf = canonical_lf_bytes(disk)
                self.assertIsNotNone(lf, relative)
                assert lf is not None
                self.assertNotIn(b"\r", lf, relative)
                self.assertTrue(lf.endswith(b"\n"), relative)
                self.assertGreaterEqual(lf.count(b"\n"), 2, relative)
                self.assertEqual(_sha256(lf), digest, relative)
                crlf = lf.replace(b"\n", b"\r\n")
                self.assertTrue(_is_uniform_crlf(crlf), relative)
                self.assertNotIn(b"\r\r", crlf, relative)
                self.assertEqual(crlf.count(b"\r\n"), lf.count(b"\n"), relative)
                self.assertNotEqual(_sha256(crlf), digest, relative)
                self.assertIn(disk, (lf, crlf), relative)
                dest = temp / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                self.assertFalse(dest.resolve().is_relative_to(ROOT.resolve()), relative)
                dest.write_bytes(lf)
                self.assertEqual(dest.read_bytes(), lf, relative)
                self.assertTrue(text_checkout_matches(dest.read_bytes(), digest), relative)
                dest.write_bytes(crlf)
                self.assertEqual(dest.read_bytes(), crlf, relative)
                self.assertTrue(text_checkout_matches(dest.read_bytes(), digest), relative)
                crcrlf = crlf.replace(b"\n", b"\r\n")
                self.assertIn(b"\r\r\n", crcrlf, relative)
                self.assertEqual(crcrlf.count(b"\r\r\n"), lf.count(b"\n"), relative)
                self.assertIsNone(canonical_lf_bytes(crcrlf), relative)
                dest.write_bytes(crcrlf)
                self.assertEqual(dest.read_bytes(), crcrlf, relative)
                self.assertFalse(text_checkout_matches(dest.read_bytes(), digest), relative)
                naive = disk.replace(b"\n", b"\r\n")
                self.assertEqual(naive, crlf if disk == lf else crcrlf, relative)
                dest.write_bytes(naive)
                self.assertEqual(dest.read_bytes(), naive, relative)
                self.assertEqual(
                    text_checkout_matches(dest.read_bytes(), digest), disk == lf, relative,
                )
                mixed = crlf.replace(b"\r\n", b"\n", 1)
                dest.write_bytes(mixed)
                self.assertEqual(_sha256(mixed.replace(b"\r\n", b"\n")), digest, relative)
                self.assertFalse(text_checkout_matches(dest.read_bytes(), digest), relative)
                isolated = crlf.replace(b"\r\n", b"\r\r\n", 1)
                dest.write_bytes(isolated)
                self.assertIn(b"\r\r\n", isolated, relative)
                self.assertEqual(_sha256(isolated.replace(b"\r", b"")), digest, relative)
                self.assertFalse(text_checkout_matches(dest.read_bytes(), digest), relative)
                dropped = disk[:-1]
                dest.write_bytes(dropped)
                self.assertFalse(text_checkout_matches(dest.read_bytes(), digest), relative)
                for bom in (
                    b"\xef\xbb\xbf" + disk,
                    b"\xef\xbb\xbf" + lf,
                    b"\xef\xbb\xbf" + crlf,
                ):
                    dest.write_bytes(bom)
                    self.assertFalse(text_checkout_matches(dest.read_bytes(), digest), relative)
                changed = bytearray(crlf)
                flipped = False
                for index, byte in enumerate(changed):
                    if 65 <= byte <= 90 or 97 <= byte <= 122:
                        changed[index] = byte ^ 1
                        flipped = True
                        break
                self.assertTrue(flipped, relative)
                changed_bytes = bytes(changed)
                self.assertEqual(len(changed_bytes), len(crlf), relative)
                dest.write_bytes(changed_bytes)
                self.assertFalse(text_checkout_matches(dest.read_bytes(), digest), relative)
                self.assertEqual(source.read_bytes(), disk, relative)
            bank = "tests/design_study/fixtures/rd72_agent/questions.jsonl"
            digest = EXACT_LF[bank]
            source = ROOT / bank
            disk = source.read_bytes()
            self.assertEqual(_sha256(disk), digest)
            self.assertNotIn(b"\r", disk)
            self.assertTrue(disk.endswith(b"\n"))
            self.assertGreaterEqual(disk.count(b"\n"), 2)
            dest = temp / bank
            dest.parent.mkdir(parents=True, exist_ok=True)
            self.assertFalse(dest.resolve().is_relative_to(ROOT.resolve()))
            dest.write_bytes(disk)
            self.assertEqual(dest.read_bytes(), disk)
            self.assertTrue(exact_checkout_matches(dest.read_bytes(), digest))
            crlf = disk.replace(b"\n", b"\r\n")
            self.assertNotIn(b"\r\r", crlf)
            dest.write_bytes(crlf)
            self.assertEqual(dest.read_bytes(), crlf)
            self.assertTrue(text_checkout_matches(dest.read_bytes(), digest))
            self.assertFalse(exact_checkout_matches(dest.read_bytes(), digest))
            crcrlf = crlf.replace(b"\n", b"\r\n")
            self.assertIn(b"\r\r\n", crcrlf)
            self.assertEqual(crcrlf.count(b"\r\r\n"), disk.count(b"\n"))
            dest.write_bytes(crcrlf)
            self.assertEqual(dest.read_bytes(), crcrlf)
            self.assertIsNone(canonical_lf_bytes(crcrlf))
            self.assertFalse(text_checkout_matches(dest.read_bytes(), digest))
            self.assertFalse(exact_checkout_matches(dest.read_bytes(), digest))
            mixed = crlf.replace(b"\r\n", b"\n", 1)
            dest.write_bytes(mixed)
            self.assertFalse(exact_checkout_matches(dest.read_bytes(), digest))
            dropped = disk[:-1]
            dest.write_bytes(dropped)
            self.assertFalse(exact_checkout_matches(dest.read_bytes(), digest))
            dest.write_bytes(b"\xef\xbb\xbf" + disk)
            self.assertFalse(exact_checkout_matches(dest.read_bytes(), digest))
            changed = bytearray(disk)
            flipped = False
            for index, byte in enumerate(changed):
                if 65 <= byte <= 90 or 97 <= byte <= 122:
                    changed[index] = byte ^ 1
                    flipped = True
                    break
            self.assertTrue(flipped)
            changed_bytes = bytes(changed)
            self.assertEqual(len(changed_bytes), len(disk))
            dest.write_bytes(changed_bytes)
            self.assertFalse(exact_checkout_matches(dest.read_bytes(), digest))
            self.assertEqual(source.read_bytes(), disk)
            self.assertEqual(_sha256(source.read_bytes()), digest)

    def test_public_fill_path_reaches_terms(self) -> None:
        blank_path = ROOT / "tools" / "qa" / "rd72" / "BLANK_SHEET.md"
        sub_path = ROOT / "tools" / "qa" / "rd72" / "SUBMISSION.md"
        blank = blank_path.read_text(encoding="utf-8")
        submission = sub_path.read_text(encoding="utf-8")
        for stale in _STALE_JOIN:
            self.assertNotIn(stale, self.page)
            self.assertNotIn(stale, blank)
            self.assertNotIn(stale, submission)
        self.assertIn("只能确定拼法", self.page)
        self.assertIn("仍缺公开原件或精确字面量", self.page)
        self.assertIn("不猜测别名", self.page)
        terms_from_blank = self._linked_file(blank_path, blank, "ANSWER_TERMS.md")
        terms_from_sub = self._linked_file(sub_path, submission, "ANSWER_TERMS.md")
        self.assertEqual(terms_from_blank, PAGE.resolve())
        self.assertEqual(terms_from_sub, PAGE.resolve())
        opened = terms_from_blank.read_text(encoding="utf-8")
        self.assertIn("# RD72 全局作答术语", opened)
        self.assertIn("只能确定拼法", opened)
        self.assertIn("仍缺公开原件或精确字面量", opened)
        sheet = self._linked_file(PAGE, self.page, "BLANK_SHEET.md")
        self.assertEqual(sheet, blank_path.resolve())
        artifact = self._linked_file(
            PAGE, self.page, "BLANK_SHEET.md", fragment="artifact-index",
        )
        self.assertEqual(artifact, blank_path.resolve())
        self.assertIn('id="artifact-index"', blank)
        self.assertIn("### 工件标识", blank)
        from_submission = self._linked_file(
            sub_path, submission, "BLANK_SHEET.md", fragment="artifact-index",
        )
        self.assertEqual(from_submission, blank_path.resolve())
        self._linked_file(PAGE, self.page, "SUBMISSION.md")

    def _linked_file(
        self,
        source: Path,
        text: str,
        name: str,
        fragment: str | None = None,
    ) -> Path:
        found: list[Path] = []
        for href in _MARKDOWN_HREF.findall(text):
            if "://" in href or href.startswith(("/", "\\")):
                continue
            path_part, _, frag = href.partition("#")
            if fragment is not None and frag != fragment:
                continue
            if path_part == "":
                continue
            target = (source.parent / path_part).resolve()
            self.assertTrue(target.is_file(), href)
            self.assertTrue(target.is_relative_to(ROOT.resolve()), href)
            if target.name == name:
                found.append(target)
        self.assertTrue(found, (source.name, name, fragment))
        return found[0]
