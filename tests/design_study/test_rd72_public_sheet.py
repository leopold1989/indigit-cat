"""Offline checks for RD72 public blank fill guide (no answer key in public files)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_question_check import score_sheet
from tools.qa.rd72_question_facts import (
    KNOWN_KINDS,
    NUMERIC_KINDS,
    expected_response_mode,
    load_questions,
)
from tools.qa.rd72_question_slots import convert_sheet

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
BLANK = ROOT / "tools" / "qa" / "rd72" / "BLANK_SHEET.md"
FORM = ROOT / "tools" / "qa" / "rd72" / "question_form.json"
EXPECTED_SHA = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"
EXPECTED_QUESTIONS = 18
EXPECTED_SLOTS = 58

# Public materials must not embed these (values / internals / answer-leaning cues).
_BANNED_PUBLIC = (
    "F-q01-",
    "F-q09-",
    "F-q17-",
    "answer_mode",
    "required_facts",
    "forbidden_inferences",
    "81.722083",
    "393.840020",
    "may be omitted",
    "false claim",
    "must be identified as incorrect",
    "true winner",
    "q11/q16/q18",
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


def _perfect_native(questions: list[dict]) -> dict:
    answers = []
    for question in questions:
        answers.append({
            "question_id": question["id"],
            "response_mode": expected_response_mode(question),
            "facts": [_fact_entry(f) for f in question["required_facts"]],
            "evidence_ref_ids": [r["ref_id"] for r in question["evidence_refs"] if "ref_id" in r],
            "refusal": None,
        })
    return {"schema": "rd72-question-submission-1", "answers": answers}


def _to_slot_answer_sheet(native: dict, *, drop_listed_roles: bool = False) -> dict:
    """Build slot-N sheet. Optionally drop the five roles called out in #183."""
    drop_keys = {
        ("rd72-g9-q06", 1),
        ("rd72-g9-q09", 1),
        ("rd72-g9-q09", 2),
        ("rd72-g9-q09", 3),
        ("rd72-g9-q17", 1),
    }
    answers = []
    for item in native["answers"]:
        facts = []
        for index, fact in enumerate(item["facts"], start=1):
            row = {k: v for k, v in fact.items() if k != "fact_id"}
            row["slot"] = f"slot-{index}"
            if drop_listed_roles and (item["question_id"], index) in drop_keys and "role" in row:
                del row["role"]
            facts.append(row)
        answers.append({**item, "facts": facts})
    return {"schema": "rd72-question-submission-1", "answers": answers}


_JUDGMENT_DIRECTIONS = {
    "choice": frozenset({"correct", "incorrect"}),
    "speed_label": frozenset({
        "not_preferred_single_followup",
        "preferred_single_followup",
    }),
}


def _directions_balanced(tokens: dict, blank: str) -> bool:
    """Both public materials name every judgment direction. Order is irrelevant."""
    for kind, expected in _JUDGMENT_DIRECTIONS.items():
        if set(tokens.get(kind) or []) != expected:
            return False
        for token in expected:
            if f"`{token}`" not in blank:
                return False
    return True


def _set_roles(sheet: dict, changes: dict[tuple[str, str], str | None]) -> dict:
    body = json.loads(json.dumps(sheet))
    for answer in body["answers"]:
        for fact in answer["facts"]:
            key = (answer["question_id"], fact.get("slot"))
            if key not in changes:
                continue
            updated = changes[key]
            if updated is None:
                fact.pop("role", None)
            else:
                fact["role"] = updated
    return body


def _choice_vocabulary_complete(tokens: list, blank: str) -> bool:
    """All three choice conclusions are published. Order does not matter."""
    expected = {"lighter", "lower_drag", "tie"}
    if set(tokens) != expected:
        return False
    return all(f"`{token}`" in blank for token in expected)


def _convert_subprocess(sheet: dict) -> dict:
    """Run the real converter. Return the answer sheet it emits."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sheet.json"
        path.write_text(json.dumps(sheet), encoding="utf-8")
        converted = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
             "--fixture", str(FIXTURE), "convert", "--sheet", str(path)],
            cwd=ROOT, capture_output=True, check=False,
        )
        if converted.returncode != 0:
            detail = (converted.stderr or converted.stdout).decode("utf-8", "replace")
            raise AssertionError(f"convert failed: {detail}")
        return json.loads(converted.stdout.decode("utf-8"))


def _edit_slot_value(sheet: dict, qid: str, slot: str, edit) -> dict:
    """Return a copy with one slot value replaced. The sheet is not written."""
    body = json.loads(json.dumps(sheet))
    for answer in body["answers"]:
        if answer["question_id"] != qid:
            continue
        for fact in answer["facts"]:
            if fact.get("slot") == slot:
                fact["value"] = edit(fact["value"])
                return body
    raise AssertionError(f"missing {qid} {slot}")


def _set_fact_fields(sheet: dict, qid: str, slot: str, **fields: object) -> dict:
    body = json.loads(json.dumps(sheet))
    for answer in body["answers"]:
        if answer["question_id"] != qid:
            continue
        for fact in answer["facts"]:
            if fact.get("slot") == slot:
                fact.update(fields)
                return body
    raise AssertionError(f"missing {qid} {slot}")


def _grade_subprocess(sheet: dict) -> tuple[int, dict]:
    """Convert a slot sheet and score it with the real grader process."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sheet.json"
        path.write_text(json.dumps(sheet), encoding="utf-8")
        converted = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
             "--fixture", str(FIXTURE), "convert", "--sheet", str(path)],
            cwd=ROOT, capture_output=True, check=False,
        )
        if converted.returncode != 0:
            detail = (converted.stderr or converted.stdout).decode("utf-8", "replace")
            raise AssertionError(f"convert failed: {detail}")
        out = Path(tmp) / "answers.json"
        out.write_bytes(converted.stdout)
        graded = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_question_check",
             "check", "--answers", str(out)],
            cwd=ROOT, capture_output=True, check=False,
        )
        payload = json.loads(graded.stdout.decode("utf-8"))
        return graded.returncode, payload["report"]


def _sheet_from_public_form(form: dict, native_by_id: dict) -> dict:
    """Fill only attributes the public form lists (plus response_mode/evidence from oracle)."""
    answers = []
    for row in form["questions"]:
        qid = row["question_id"]
        native = native_by_id[qid]
        native_facts = native["facts"]
        facts = []
        for slot, native_fact in zip(row["slots"], native_facts):
            entry = {"slot": slot["slot"], "kind": slot["kind"]}
            for field in slot.get("fill_fields") or []:
                # Include explicit nulls (e.g. unit:null) when listed as fill fields.
                if field in native_fact:
                    entry[field] = native_fact[field]
                elif field == "unit" and slot.get("unit") is None:
                    entry["unit"] = None
                elif field == "role":
                    entry["role"] = native_fact.get("role")
            facts.append(entry)
        answers.append({
            "question_id": qid,
            "response_mode": native["response_mode"],
            "facts": facts,
            "evidence_ref_ids": list(row.get("evidence_ref_ids") or native["evidence_ref_ids"]),
            "refusal": None,
        })
    return {"schema": "rd72-question-submission-1", "answers": answers}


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
        self.assertIn("role_vocabulary", self.form)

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
            lower = blob.lower()
            for token in _BANNED_PUBLIC:
                self.assertNotIn(token.lower() if token.islower() or " " in token else token, lower if token.islower() or " " in token else blob, f"{blob_name} leaked {token!r}")
            self.assertNotIn("F-q", blob, blob_name)

    def test_role_required_when_bank_requires_role(self):
        for question, row in zip(self.questions, self.form["questions"]):
            for fact, slot in zip(question.get("required_facts") or [], row["slots"]):
                if fact.get("role") is None:
                    continue
                self.assertIn("role", slot.get("fill_fields") or [], (question["id"], slot["slot"]))
                role_loc = (slot.get("locators") or {}).get("role")
                self.assertIsInstance(role_loc, dict)
                self.assertTrue(role_loc.get("required"))
                self.assertNotIn("may be omitted", json.dumps(slot))
                # Do not publish the exact bank role token as a fixed locator value.
                self.assertNotEqual(role_loc.get("value"), fact.get("role"))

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
                self.assertNotIn("value", slot)
                self.assertNotIn("display", slot)
                dumped = json.dumps(slot)
                expected = fact.get("value")
                if expected is not None and not isinstance(expected, (list, dict)):
                    text = str(expected)
                    if any(ch.isdigit() for ch in text) and len(text) >= 6:
                        self.assertNotIn(text, dumped)

    def test_omit_role_counterexample_insufficient(self):
        native = _perfect_native(self.questions)
        keep = score_sheet(self.questions, convert_sheet(self.questions, _to_slot_answer_sheet(native)))
        self.assertEqual(keep["summary"]["supported"], 18)
        dropped = _to_slot_answer_sheet(native, drop_listed_roles=True)
        report = score_sheet(self.questions, convert_sheet(self.questions, dropped))
        self.assertEqual(report["summary"]["supported"], 15)
        self.assertEqual(report["summary"]["insufficient"], 3)
        bad = {r["question_id"] for r in report["results"] if r["verdict"] != "supported"}
        self.assertEqual(bad, {"rd72-g9-q06", "rd72-g9-q09", "rd72-g9-q17"})

    def test_public_form_fields_sufficient_for_full_support(self):
        native = _perfect_native(self.questions)
        by_id = {a["question_id"]: a for a in native["answers"]}
        sheet = _sheet_from_public_form(self.form, by_id)
        # Every role-required slot must carry role in the synthesized sheet.
        for answer, row in zip(sheet["answers"], self.form["questions"]):
            for fact, slot in zip(answer["facts"], row["slots"]):
                if "role" in (slot.get("fill_fields") or []):
                    self.assertIsNotNone(fact.get("role"), (row["question_id"], slot["slot"]))
        report = score_sheet(self.questions, convert_sheet(self.questions, sheet))
        self.assertEqual(report["summary"]["supported"], 18)

    def test_blank_and_form_agree_on_role_vocabulary(self):
        for tokens in self.form["role_vocabulary"]["tokens"].values():
            for token in tokens:
                self.assertIn(f"`{token}`", self.blank_text)
        self.assertIn("即使使用 `slot-N`", self.blank_text)
        self.assertIn("fact.role", self.blank_text)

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

    def test_judgment_directions_are_balanced_and_regress_if_either_missing(self):
        tokens = self.form["role_vocabulary"]["tokens"]
        meanings = self.form["role_vocabulary"]["meanings"]
        self.assertEqual(
            tokens["count"],
            ["native_runs", "replays", "remaining_invocations"],
        )
        self.assertEqual(set(meanings["count"]), set(tokens["count"]))
        self.assertTrue(_directions_balanced(tokens, self.blank_text))
        self.assertIn("unordered", self.form["role_vocabulary"]["description"])
        self.assertIn("无序集合", self.blank_text)
        for gloss in (
            "该速度标签不是试点规则下的单次后续测量优先项",
            "该速度标签是该单次后续测量优先项",
            "该候选项与所引证据支持的比较一致",
            "该候选项与所引证据支持的比较不一致",
        ):
            self.assertIn(gloss, self.blank_text)
        self.assertNotIn("not the preferred follow-up", self.blank_text)
        self.assertNotIn("not the preferred follow-up", self.form_text)
        self.assertNotIn("equally correct", self.blank_text.lower())
        self.assertNotIn("equally correct", self.form_text.lower())
        required = []
        for question, row in zip(self.questions, self.form["questions"]):
            self.assertEqual(row["question"], question["question"])
            self.assertIn(question["question"], self.blank_text)
            for slot in row["slots"]:
                role = (slot.get("locators") or {}).get("role")
                if isinstance(role, dict) and role.get("required"):
                    required.append((row["question_id"], slot["slot"]))
        self.assertEqual(required, [
            ("rd72-g9-q06", "slot-1"),
            ("rd72-g9-q09", "slot-1"),
            ("rd72-g9-q09", "slot-2"),
            ("rd72-g9-q09", "slot-3"),
            ("rd72-g9-q17", "slot-1"),
        ])
        for kind, expected in _JUDGMENT_DIRECTIONS.items():
            self.assertEqual(tokens[kind], sorted(expected))
            self.assertEqual(set(meanings[kind]), expected)
            glosses = list(meanings[kind].values())
            self.assertEqual(len(set(glosses)), 2)
            for gloss in glosses:
                self.assertIn(gloss, self.form_text)
                self.assertGreater(len(gloss), 20)
            for token in expected:
                self.assertIn(f"`{token}`", self.blank_text)
                self.assertIn(f'"{token}"', self.form_text)
                reduced = {key: list(value) for key, value in tokens.items()}
                reduced[kind] = [item for item in reduced[kind] if item != token]
                self.assertFalse(_directions_balanced(reduced, self.blank_text), token)
                self.assertFalse(
                    _directions_balanced(tokens, self.blank_text.replace(f"`{token}`", "")),
                    token,
                )

    def test_subprocess_role_flips_and_public_fill(self):
        native = _perfect_native(self.questions)
        perfect = _to_slot_answer_sheet(native)
        q06 = ("rd72-g9-q06", "slot-1")
        q17 = ("rd72-g9-q17", "slot-1")
        cases = (
            ("perfect", perfect, 0, 18, 0, 0, set()),
            (
                "q06-preferred",
                _set_roles(perfect, {q06: "preferred_single_followup"}),
                1, 17, 1, 0, {"rd72-g9-q06"},
            ),
            (
                "q17-correct",
                _set_roles(perfect, {q17: "correct"}),
                1, 17, 1, 0, {"rd72-g9-q17"},
            ),
            (
                "both-flipped",
                _set_roles(perfect, {
                    q06: "preferred_single_followup",
                    q17: "correct",
                }),
                1, 16, 2, 0, {"rd72-g9-q06", "rd72-g9-q17"},
            ),
            (
                "drop-both-roles",
                _set_roles(perfect, {q06: None, q17: None}),
                1, 16, 0, 2, {"rd72-g9-q06", "rd72-g9-q17"},
            ),
        )
        for name, sheet, code, supported, contradicted, insufficient, bad_ids in cases:
            got_code, report = _grade_subprocess(sheet)
            summary = report["summary"]
            self.assertEqual(got_code, code, name)
            self.assertEqual(summary["supported"], supported, name)
            self.assertEqual(summary["contradicted"], contradicted, name)
            self.assertEqual(summary["insufficient"], insufficient, name)
            if bad_ids:
                kind = "insufficient" if insufficient else "contradicted"
                found = {row["question_id"] for row in report["results"] if row["verdict"] == kind}
                self.assertEqual(found, bad_ids, name)

        by_id = {item["question_id"]: item for item in native["answers"]}
        code, report = _grade_subprocess(_sheet_from_public_form(self.form, by_id))
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["supported"], 18)
        self.assertEqual(report["summary"]["contradicted"], 0)
        self.assertEqual(report["summary"]["insufficient"], 0)

    def test_docs_do_not_import_scoring_modules_at_answerer_runtime(self):
        self.assertTrue(BLANK.is_file())
        self.assertTrue(FORM.is_file())
        for needle in ("export-cards", "slot-", "rd72_question_submission", "convert"):
            self.assertIn(needle, self.blank_text)

    def test_exact_text_vocabulary_is_global_and_names_both_directions(self):
        vocab = self.form["text_vocabulary"]
        kinds = vocab["kinds"]
        text_kinds = set(KNOWN_KINDS - NUMERIC_KINDS)
        self.assertEqual(set(kinds), text_kinds)
        comparison = vocab["comparison"]
        self.assertTrue(comparison["case_sensitive"])
        self.assertTrue(comparison["literal"])
        self.assertFalse(comparison["enum_enforced"])
        self.assertFalse(comparison["membership_means_correct"])
        self.assertFalse(comparison["converter_rewrites_value"])
        self.assertIn("不是枚举强校验", self.blank_text)
        self.assertIn("不改写", self.blank_text)
        self.assertIn("私有研究目录", self.blank_text)
        self.assertIn("不把任何题号预标", self.blank_text)
        self.assertNotIn("#210", self.blank_text)
        self.assertNotIn("#210", self.form_text)
        self.assertNotIn("Issue 210", self.form_text)
        self.assertNotIn("不改判定器", self.blank_text)
        self.assertNotIn("按数组顺序做字面比较", self.blank_text)
        self.assertIn("无重复字符串集合", self.blank_text)
        self.assertIn("数组顺序不影响", self.blank_text)
        self.assertIn(kinds["label_set"]["order"], self.blank_text)
        self.assertIn(kinds["missing_artifact"]["order"], self.blank_text)
        self.assertNotIn("as defined on the card", self.blank_text)
        self.assertNotIn("as defined on the card", self.form_text)

        choice = kinds["choice"]
        self.assertEqual(choice["tokens"], ["lighter", "lower_drag", "tie"])
        self.assertEqual(set(choice["meanings"]), set(choice["tokens"]))
        self.assertTrue(_choice_vocabulary_complete(choice["tokens"], self.blank_text))
        self.assertFalse(_choice_vocabulary_complete(
            [token for token in choice["tokens"] if token != "tie"], self.blank_text,
        ))
        self.assertFalse(_choice_vocabulary_complete(
            choice["tokens"], self.blank_text.replace("`tie`", ""),
        ))
        for alias in choice["not_aliases"]:
            self.assertNotIn(alias, choice["tokens"])
            self.assertIn(f"`{alias}`", self.blank_text)
        bank_choice = {
            fact["value"]
            for question in self.questions
            for fact in question["required_facts"]
            if fact["kind"] == "choice"
        }
        self.assertEqual(bank_choice, set(choice["tokens"]))
        self.assertIn("correct/incorrect", choice["distinct_from"])

        speed = kinds["speed_label"]
        self.assertEqual(speed["tokens"], ["v100", "v60"])
        for token in speed["tokens"]:
            self.assertIn(f"`{token}`", self.blank_text)
            self.assertIn(f'"{token}"', self.form_text)

        relation = kinds["interval_relation"]
        self.assertEqual(relation["question_fact_tokens"], ["crosses_critical"])
        self.assertEqual(relation["cli_tokens_not_aliases"], [
            "crosses", "illegal", "only tie", "strictly one side",
            "touches boundary", "unknown",
        ])
        self.assertTrue(set(relation["cli_tokens_not_aliases"]).isdisjoint(
            relation["question_fact_tokens"],
        ))
        for token in relation["question_fact_tokens"] + relation["cli_tokens_not_aliases"]:
            self.assertIn(f"`{token}`", self.blank_text)
            self.assertIn(json.dumps(token), self.form_text)
        head, marker, slots = self.blank_text.partition("## 分题槽位")
        self.assertEqual(marker, "## 分题槽位")
        self.assertIn("`crosses_critical`", head)
        self.assertNotIn("crosses_critical", slots)
        bank_relation = {
            fact["value"]
            for question in self.questions
            for fact in question["required_facts"]
            if fact["kind"] == "interval_relation"
        }
        bank_interval_relation = {
            fact.get("relation")
            for question in self.questions
            for fact in question["required_facts"]
            if fact["kind"] == "interval"
        }
        self.assertEqual(bank_relation, set(relation["question_fact_tokens"]))
        self.assertEqual(bank_interval_relation, set(relation["question_fact_tokens"]))

        sufficiency = kinds["sufficiency"]
        self.assertEqual(sufficiency["tokens"], ["insufficient_info"])
        self.assertEqual(sufficiency["opposing_response_mode"], "answered")
        self.assertNotIn("answered", sufficiency["tokens"])
        self.assertIn("`insufficient_info`", self.blank_text)
        self.assertIn("`answered`", self.blank_text)
        for alias in sufficiency["not_aliases"]:
            self.assertIn(f"`{alias}`", self.blank_text)
            self.assertNotIn(alias, sufficiency["tokens"])
        bank_sufficiency = {
            fact["value"]
            for question in self.questions
            for fact in question["required_facts"]
            if fact["kind"] == "sufficiency"
        }
        self.assertEqual(bank_sufficiency, set(sufficiency["tokens"]))

        self.assertEqual(
            vocab["explicit_slot"]["question_ids"],
            ["rd72-g9-q06", "rd72-g9-q17"],
        )
        self.assertIn("显式 `slot-N`", self.blank_text)
        for qid, kind, minimum in (
            ("rd72-g9-q06", "speed_label", 2),
            ("rd72-g9-q17", "choice", 2),
        ):
            count = sum(
                1
                for fact in next(q for q in self.questions if q["id"] == qid)["required_facts"]
                if fact["kind"] == kind
            )
            self.assertGreaterEqual(count, minimum)
            self.assertIn(f"`{qid}`", head)

        for name, meta in kinds.items():
            if meta["covered"]:
                continue
            self.assertEqual(meta["tokens"], [], name)
            self.assertGreaterEqual(len(meta["opposing_directions"]), 2, name)
            self.assertIn("evidence_refs", meta["acquisition"])
            self.assertIn("private study directory", meta["acquisition"])
        self.assertIn("exact set of unique strings", kinds["label_set"]["order"])
        self.assertIn("Array order is not compared", kinds["label_set"]["order"])
        self.assertIn("list order", kinds["missing_artifact"]["order"])
        self.assertIn("artifact_index order", kinds["missing_artifact"]["order"])
        self.assertNotIn("Issue 210", kinds["label_set"]["order"])
        self.assertEqual(kinds["index_field"]["tokens"], [])

        blank_plain = self.blank_text.replace("`", "")
        for row in self.form["questions"]:
            for slot in row["slots"]:
                self.assertIn(slot["fill_notes"], blank_plain, (row["question_id"], slot["slot"]))

    def test_uncovered_exact_text_is_not_published(self):
        index = self.form["text_vocabulary"]["artifact_index"]
        index_ids = set(index["order"])
        index_blob = json.dumps(index)
        questions_blob = json.dumps(self.form["questions"])
        for question in self.questions:
            self.assertNotIn(question["id"], index_blob)
        head, marker, slots = self.blank_text.partition("## 分题槽位")
        self.assertEqual(marker, "## 分题槽位")
        slots_residual = slots
        residual = self.blank_text + "\n" + self.form_text
        for question in self.questions:
            residual = residual.replace(question["question"], "")
            slots_residual = slots_residual.replace(question["question"], "")
        published_kinds = {"choice", "speed_label", "sufficiency", "interval_relation"}
        for question in self.questions:
            for fact in question["required_facts"]:
                kind = fact["kind"]
                if kind in published_kinds or kind in NUMERIC_KINDS:
                    continue
                raw = fact.get("value")
                items = raw if isinstance(raw, list) else [raw]
                for item in items:
                    if not isinstance(item, str) or item in {"unvalidated", "NOT_RUN"}:
                        continue
                    if kind == "missing_artifact" and item in index_ids:
                        self.assertNotIn(json.dumps(item), questions_blob)
                        self.assertNotIn(f"`{item}`", slots_residual)
                        self.assertIn(f"`{item}`", head)
                        continue
                    quoted = f'"{item}"' in residual or f"`{item}`" in residual
                    distinctive = "_" in item or any(ch.isdigit() for ch in item) or len(item) >= 12
                    self.assertFalse(quoted or (distinctive and item in residual), (question["id"], kind, item))
        status_blob = json.dumps(self.form["text_vocabulary"]["kinds"]["status"])
        policy_blob = json.dumps(self.form["text_vocabulary"]["kinds"]["policy"])
        self.assertNotIn("NOT_RUN", status_blob)
        self.assertNotIn("unknown_measurement_error", status_blob)
        self.assertNotIn("unknown_measurement_error", residual)
        for token in ("no_rerun_no_reset", "no_name_breaker", "speed_specific_critical_required"):
            self.assertNotIn(token, policy_blob)
            self.assertNotIn(token, residual)

    def test_flipped_role_and_text_stay_submittable(self):
        native = _perfect_native(self.questions)
        perfect = _to_slot_answer_sheet(native)

        def located(kind: str, predicate) -> tuple[str, str, object]:
            for answer in perfect["answers"]:
                for fact in answer["facts"]:
                    if fact.get("kind") == kind and predicate(fact):
                        return answer["question_id"], fact["slot"], fact.get("value")
            raise AssertionError(kind)

        winner_q, winner_slot, _winner = located("choice", lambda fact: fact.get("value") != "tie")
        tie_q, tie_slot, tie_value = located("choice", lambda fact: fact.get("value") == "tie")
        self.assertEqual(tie_value, "tie")
        relation_q, relation_slot, relation_value = located(
            "interval_relation", lambda fact: fact.get("value") == "crosses_critical",
        )
        sufficiency_q, sufficiency_slot, sufficiency_value = located(
            "sufficiency", lambda fact: fact.get("value") == "insufficient_info",
        )
        role_q, role_slot, role_value = "rd72-g9-q17", "slot-1", None
        for answer in perfect["answers"]:
            if answer["question_id"] != role_q:
                continue
            for fact in answer["facts"]:
                if fact.get("slot") == role_slot:
                    role_value = fact.get("value")
                    role_now = fact.get("role")
        self.assertIsNotNone(role_value)
        other_role = "correct" if role_now != "correct" else "incorrect"
        other_choice = "tie" if role_value != "tie" else "lighter"

        self.assertEqual(relation_value, "crosses_critical")
        self.assertEqual(sufficiency_value, "insufficient_info")
        cases = (
            ("perfect", perfect, None, None, None, None),
            ("choice-to-tie", _set_fact_fields(perfect, winner_q, winner_slot, value="tie"),
             winner_q, winner_slot, "tie", None),
            ("tie-to-lighter", _set_fact_fields(perfect, tie_q, tie_slot, value="lighter"),
             tie_q, tie_slot, "lighter", None),
            ("relation-cli-spelling", _set_fact_fields(
                perfect, relation_q, relation_slot, value="crosses"),
             relation_q, relation_slot, "crosses", None),
            ("sufficiency-opposite", _set_fact_fields(
                perfect, sufficiency_q, sufficiency_slot, value="answered"),
             sufficiency_q, sufficiency_slot, "answered", None),
            ("sufficiency-case", _set_fact_fields(
                perfect, sufficiency_q, sufficiency_slot, value="Insufficient_Info"),
             sufficiency_q, sufficiency_slot, "Insufficient_Info", None),
            ("choice-case", _set_fact_fields(perfect, winner_q, winner_slot, value="Tie"),
             winner_q, winner_slot, "Tie", None),
            ("role-and-value", _set_fact_fields(
                perfect, role_q, role_slot, value=other_choice, role=other_role),
             role_q, role_slot, other_choice, other_role),
        )
        for name, sheet, qid, slot, value, role in cases:
            converted = _convert_subprocess(sheet)
            code, report = _grade_subprocess(sheet)
            summary = report["summary"]
            if name == "perfect":
                self.assertEqual(code, 0, name)
                self.assertEqual(summary["supported"], 18, name)
                self.assertEqual(summary["contradicted"], 0, name)
                continue
            self.assertEqual(code, 1, name)
            self.assertEqual(summary["supported"], 17, name)
            self.assertEqual(summary["contradicted"], 1, name)
            self.assertEqual(
                {row["question_id"] for row in report["results"] if row["verdict"] == "contradicted"},
                {qid},
                name,
            )
            got = next(answer for answer in converted["answers"] if answer["question_id"] == qid)
            fact = got["facts"][int(slot.split("-")[1]) - 1]
            self.assertEqual(fact.get("value"), value, name)
            if role is not None:
                self.assertEqual(fact.get("role"), role, name)

    def test_artifact_index_is_global_and_matches_ordered_checker(self):
        index = self.form["text_vocabulary"]["artifact_index"]
        order = index["order"]
        entries = index["entries"]
        self.assertEqual(list(entries), order)
        self.assertNotEqual(order, sorted(order))
        self.assertIn(index["description"], self.blank_text)
        self.assertIn(index["sort"], self.blank_text)
        self.assertIn(index["uncovered"], self.blank_text)
        head, marker, _slots = self.blank_text.partition("## 分题槽位")
        self.assertEqual(marker, "## 分题槽位")
        positions = []
        for item in order:
            positions.append(head.index(f"`{item}`"))
            entry = entries[item]
            self.assertIn(entry["gloss_zh"], head)
            self.assertIn(entry["gloss_zh"], self.form_text)
            self.assertGreaterEqual(len(entry["not_aliases"]), 1)
            for alias in entry["not_aliases"]:
                self.assertNotEqual(alias, item)
                self.assertNotIn(alias, order)
                self.assertIn(alias, head)
                self.assertIn(json.dumps(alias), self.form_text)
        self.assertEqual(positions, sorted(positions))
        rank = {item: place for place, item in enumerate(order)}
        saw_uncovered = False
        for question in self.questions:
            for fact in question["required_facts"]:
                if fact.get("kind") != "missing_artifact" or not isinstance(fact.get("value"), list):
                    continue
                covered = [item for item in fact["value"] if item in rank]
                self.assertEqual(covered, sorted(covered, key=rank.__getitem__))
                for item in fact["value"]:
                    if item in rank:
                        continue
                    saw_uncovered = True
                    self.assertNotIn(item, self.blank_text)
                    self.assertNotIn(item, self.form_text)
        self.assertTrue(saw_uncovered)
        for qid in (row["question_id"] for row in self.form["questions"]):
            self.assertNotIn(qid, json.dumps(index))

    def test_label_set_reorder_passes_and_ordered_artifact_reorder_fails(self):
        native = _perfect_native(self.questions)
        perfect = _to_slot_answer_sheet(native)

        def locate(kind: str) -> tuple[str, str, list]:
            for answer in perfect["answers"]:
                for fact in answer["facts"]:
                    value = fact.get("value")
                    if fact.get("kind") == kind and isinstance(value, list) and len(value) >= 2:
                        return answer["question_id"], fact["slot"], value
            raise AssertionError(kind)

        def grade(sheet: dict, qid: str, supported: int) -> None:
            code, report = _grade_subprocess(sheet)
            summary = report["summary"]
            self.assertEqual(code, 0 if supported == 18 else 1)
            self.assertEqual(summary["supported"], supported)
            self.assertEqual(summary["contradicted"], 0 if supported == 18 else 1)
            if supported != 18:
                bad = {row["question_id"] for row in report["results"] if row["verdict"] == "contradicted"}
                self.assertEqual(bad, {qid})

        label_q, label_slot, labels = locate("label_set")
        self.assertGreater(len(labels), 1)
        self.assertTrue(any(labels[i] != labels[-1 - i] for i in range(len(labels))))
        grade(_edit_slot_value(perfect, label_q, label_slot, lambda value: list(reversed(value))), label_q, 18)
        grade(_edit_slot_value(perfect, label_q, label_slot, lambda value: [value[0], *value]), label_q, 17)
        grade(_edit_slot_value(perfect, label_q, label_slot, lambda value: value[:-1]), label_q, 17)
        grade(_edit_slot_value(perfect, label_q, label_slot, lambda value: ["not_a_label", *value[1:]]), label_q, 17)
        grade(_edit_slot_value(perfect, label_q, label_slot, lambda value: [value[0] + " ", *value[1:]]), label_q, 17)
        grade(_edit_slot_value(perfect, label_q, label_slot, lambda value: [1, *value[1:]]), label_q, 17)
        first = labels[0]
        flipped = (first[0].upper() if first[0].islower() else first[0].lower()) + first[1:]
        self.assertNotEqual(flipped, first)
        grade(
            _edit_slot_value(perfect, label_q, label_slot, lambda value, new=flipped: [new, *value[1:]]),
            label_q, 17,
        )
        forbidden = next(
            fact.get("value")
            for answer in perfect["answers"] if answer["question_id"] == label_q
            for fact in answer["facts"]
            if fact.get("kind") == "forbidden_label" and isinstance(fact.get("value"), str)
        )
        self.assertNotIn(forbidden, labels)
        grade(
            _edit_slot_value(
                perfect, label_q, label_slot, lambda value, banned=forbidden: [banned, *value[1:]],
            ),
            label_q, 17,
        )

        prose = "case record CSV"
        prose_q = next(question["id"] for question in self.questions if prose in question["question"])
        prose_row = next(row for row in self.form["questions"] if row["question_id"] == prose_q)
        prose_slot = next(slot["slot"] for slot in prose_row["slots"] if slot["kind"] == "missing_artifact")
        prose_sheet = _edit_slot_value(perfect, prose_q, prose_slot, lambda value: [prose, *value[1:]])
        converted = _convert_subprocess(prose_sheet)
        got = next(answer for answer in converted["answers"] if answer["question_id"] == prose_q)
        got_fact = got["facts"][int(prose_slot.split("-")[1]) - 1]
        self.assertEqual(got_fact.get("value")[0], prose)
        grade(prose_sheet, prose_q, 17)

        artifact_q, artifact_slot, artifacts = locate("missing_artifact")
        self.assertTrue(any(artifacts[i] != artifacts[-1 - i] for i in range(len(artifacts))))
        grade(
            _edit_slot_value(perfect, artifact_q, artifact_slot, lambda value: list(reversed(value))),
            artifact_q, 17,
        )
        grade(
            _edit_slot_value(perfect, artifact_q, artifact_slot, lambda value: [value[0], *value]),
            artifact_q, 17,
        )
        grade(
            _edit_slot_value(perfect, artifact_q, artifact_slot, lambda value: value[:-1]),
            artifact_q, 17,
        )


if __name__ == "__main__":
    unittest.main()
