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
from tools.qa.rd72_question_facts import expected_response_mode, load_questions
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


if __name__ == "__main__":
    unittest.main()
