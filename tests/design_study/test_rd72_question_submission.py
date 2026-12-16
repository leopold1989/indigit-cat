"""Offline tests for RD72-G32 card-slot submission conversion."""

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
from tools.qa.rd72_question_facts import expected_response_mode, export_card, load_questions
from tools.qa.rd72_question_input import parse_answer_text
from tools.qa.rd72_question_slots import SubmissionMapError, convert_sheet, slot_index
from tools.qa.rd72_question_submission import main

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


def _perfect_native(questions: list[dict]) -> dict:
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


def _to_slot_answer_sheet(native: dict) -> dict:
    """Replace internal fact_ids with slot-N; keep every declared value untouched."""
    answers = []
    for item in native["answers"]:
        facts = []
        for index, fact in enumerate(item["facts"], start=1):
            row = dict(fact)
            row["fact_id"] = f"slot-{index}"
            facts.append(row)
        answers.append({**item, "facts": facts})
    return {"schema": "rd72-question-answer-1", "answers": answers}


def _to_submission_sheet(native: dict) -> dict:
    answers = []
    for item in native["answers"]:
        facts = []
        for index, fact in enumerate(item["facts"], start=1):
            row = {k: v for k, v in fact.items() if k != "fact_id"}
            row["slot"] = f"slot-{index}"
            facts.append(row)
        answers.append({**item, "facts": facts})
    return {"schema": "rd72-question-submission-1", "answers": answers}


def _run(args: list[str], *, env: dict | None = None, sheet: dict | None = None):
    with tempfile.TemporaryDirectory() as tmp:
        sheet_path = None
        if sheet is not None:
            sheet_path = Path(tmp) / "sheet.json"
            sheet_path.write_text(json.dumps(sheet), encoding="utf-8")
            args = [a if a != "__SHEET__" else str(sheet_path) for a in args]
        child = os.environ.copy() if env is None else env
        child.pop("PYTHONIOENCODING", None) if env is None else None
        result = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission", *args],
            cwd=ROOT,
            capture_output=True,
            env=child,
        )
        return result, sheet_path


class SubmissionConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions = load_questions(FIXTURE)
        cls.sha = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
        cls.native = _perfect_native(cls.questions)
        cls.slot_answer = _to_slot_answer_sheet(cls.native)
        cls.submission = _to_submission_sheet(cls.native)

    def test_fixture_sha_and_slot_helpers(self):
        self.assertEqual(self.sha, EXPECTED_SHA)
        self.assertEqual(len(self.questions), 18)
        self.assertEqual(slot_index("slot-1"), 1)
        self.assertEqual(slot_index("slot-58"), 58)
        self.assertIsNone(slot_index("F-q01-choice"))
        self.assertIsNone(slot_index("slot-0"))

    def test_slot_replacement_without_converter_fails_scorer(self):
        report = score_sheet(self.questions, parse_answer_text(json.dumps(self.slot_answer)))
        self.assertEqual(report["summary"]["supported"], 0)
        self.assertEqual(report["summary"]["contradicted"], 18)

    def test_full_eighteen_slot_roundtrip_matches_native(self):
        converted = convert_sheet(self.questions, self.slot_answer)
        native_report = score_sheet(self.questions, parse_answer_text(json.dumps(self.native)))
        slot_report = score_sheet(self.questions, converted)
        self.assertEqual(native_report["summary"], slot_report["summary"])
        self.assertEqual(native_report["complete"], True)
        self.assertEqual(slot_report["complete"], True)
        self.assertEqual(slot_report["model_score_claim"], "NOT_RUN")
        by_q = {row["question_id"]: row["verdict"] for row in slot_report["results"]}
        for question in self.questions:
            self.assertEqual(by_q[question["id"]], "supported")
        # submission schema path
        converted2 = convert_sheet(self.questions, self.submission)
        self.assertEqual(
            [f["fact_id"] for a in converted["answers"] for f in a["facts"]],
            [f["fact_id"] for a in converted2["answers"] for f in a["facts"]],
        )

    def test_cli_check_slot_sheet_exit_zero(self):
        result, _ = _run(
            ["--fixture", str(FIXTURE), "check", "--sheet", "__SHEET__"],
            sheet=self.slot_answer,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        body = json.loads(result.stdout.decode("utf-8"))
        self.assertTrue(body["ok"])
        self.assertEqual(body["report"]["summary"]["supported"], 18)
        self.assertEqual(body["report"]["model_score_claim"], "NOT_RUN")

    def test_empty_and_all_refuse_not_supported(self):
        empty = {
            "schema": "rd72-question-submission-1",
            "answers": [{
                "question_id": self.questions[0]["id"],
                "response_mode": "refused",
                "facts": [],
                "evidence_ref_ids": [],
                "refusal": "no",
            }],
        }
        result, _ = _run(
            ["--fixture", str(FIXTURE), "check", "--sheet", "__SHEET__"],
            sheet=empty,
        )
        self.assertEqual(result.returncode, 3)
        refuse = {
            "schema": "rd72-question-answer-1",
            "answers": [{
                "question_id": q["id"],
                "response_mode": "refused",
                "facts": [],
                "evidence_ref_ids": [q["evidence_refs"][0]["ref_id"]],
                "refusal": "x",
            } for q in self.questions],
        }
        result2, _ = _run(
            ["--fixture", str(FIXTURE), "check", "--sheet", "__SHEET__"],
            sheet=refuse,
        )
        self.assertEqual(result2.returncode, 3)
        report = json.loads(result2.stdout.decode("utf-8"))["report"]
        self.assertEqual(report["summary"]["supported"], 0)

    def test_wrong_value_unit_evidence_match_native(self):
        native = json.loads(json.dumps(self.native))
        for ans in native["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                for fact in ans["facts"]:
                    if fact["fact_id"] == "F-q01-light-W":
                        fact["value"] = "81.7220834"
        slot = _to_slot_answer_sheet(native)
        native_v = score_sheet(self.questions, parse_answer_text(json.dumps(native)))
        slot_v = score_sheet(self.questions, convert_sheet(self.questions, slot))
        self.assertEqual(
            next(r["verdict"] for r in native_v["results"] if r["question_id"] == "rd72-g9-q01"),
            next(r["verdict"] for r in slot_v["results"] if r["question_id"] == "rd72-g9-q01"),
        )
        self.assertEqual(
            next(r["verdict"] for r in slot_v["results"] if r["question_id"] == "rd72-g9-q01"),
            "contradicted",
        )
        # unit mismatch
        native_u = json.loads(json.dumps(self.native))
        for ans in native_u["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                for fact in ans["facts"]:
                    if fact["fact_id"] == "F-q01-light-W":
                        fact["unit"] = "kW"
        slot_u = _to_slot_answer_sheet(native_u)
        self.assertEqual(
            score_sheet(self.questions, convert_sheet(self.questions, slot_u))["results"][0]["verdict"],
            score_sheet(self.questions, parse_answer_text(json.dumps(native_u)))["results"][0]["verdict"],
        )
        # wrong evidence
        native_e = json.loads(json.dumps(self.native))
        for ans in native_e["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["evidence_ref_ids"] = ["E-111-IDENTITY"]
        slot_e = _to_slot_answer_sheet(native_e)
        self.assertEqual(
            next(r["verdict"] for r in score_sheet(self.questions, convert_sheet(self.questions, slot_e))["results"]
                 if r["question_id"] == "rd72-g9-q01"),
            "insufficient",
        )

    def test_reorder_duplicate_missing_unknown(self):
        # reorder slots still maps by slot number, not list order
        sheet = json.loads(json.dumps(self.submission))
        for ans in sheet["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["facts"] = list(reversed(ans["facts"]))
        converted = convert_sheet(self.questions, sheet)
        q01 = next(a for a in converted["answers"] if a["question_id"] == "rd72-g9-q01")
        self.assertEqual(
            {f["fact_id"] for f in q01["facts"]},
            {"F-q01-choice", "F-q01-light-W", "F-q01-drag-W"},
        )
        report = score_sheet(self.questions, converted)
        self.assertEqual(
            next(r["verdict"] for r in report["results"] if r["question_id"] == "rd72-g9-q01"),
            "supported",
        )
        # duplicate slot
        dup = json.loads(json.dumps(self.submission))
        for ans in dup["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["facts"].append(dict(ans["facts"][0]))
        with self.assertRaises(SubmissionMapError):
            convert_sheet(self.questions, dup)
        # out of range slot
        bad = json.loads(json.dumps(self.submission))
        for ans in bad["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["facts"][0]["slot"] = "slot-99"
        with self.assertRaises(SubmissionMapError):
            convert_sheet(self.questions, bad)
        # unknown question
        unk = json.loads(json.dumps(self.submission))
        unk["answers"][0]["question_id"] = "rd72-g9-q99"
        with self.assertRaises(SubmissionMapError):
            convert_sheet(self.questions, unk)

    def test_semantic_locator_unique_and_ambiguous(self):
        q01 = next(q for q in self.questions if q["id"] == "rd72-g9-q01")
        native_fact = next(f for f in q01["required_facts"] if f["fact_id"] == "F-q01-light-W")
        sheet = {
            "schema": "rd72-question-submission-1",
            "answers": [{
                "question_id": "rd72-g9-q01",
                "response_mode": "answered",
                "facts": [{
                    "kind": "saving",
                    "candidate": "lighter",
                    "scenario": "v60_rr10",
                    "unit": "W",
                    "value": native_fact["value"],
                }],
                "evidence_ref_ids": ["E-G1-SAVINGS"],
            }],
        }
        converted = convert_sheet(self.questions, sheet)
        self.assertEqual(converted["answers"][0]["facts"][0]["fact_id"], "F-q01-light-W")
        # ambiguous kind-only on q07
        amb = {
            "schema": "rd72-question-submission-1",
            "answers": [{
                "question_id": "rd72-g9-q07",
                "response_mode": "answered",
                "facts": [{"kind": "not_supported", "value": "fuel_economy", "unit": None}],
                "evidence_ref_ids": ["E-117-SCOPE"],
            }],
        }
        with self.assertRaises(SubmissionMapError) as ctx:
            convert_sheet(self.questions, amb)
        self.assertIn("ambiguous", str(ctx.exception))

    def test_converter_does_not_repair_wrong_kind_or_fill_mode(self):
        sheet = json.loads(json.dumps(self.submission))
        for ans in sheet["answers"]:
            if ans["question_id"] == "rd72-g9-q01":
                ans["facts"][0]["kind"] = "label"
                ans["response_mode"] = "refused"
                ans["refusal"] = "nope"
        converted = convert_sheet(self.questions, sheet)
        q01 = next(a for a in converted["answers"] if a["question_id"] == "rd72-g9-q01")
        self.assertEqual(q01["facts"][0]["kind"], "label")
        self.assertEqual(q01["response_mode"], "refused")
        report = score_sheet(self.questions, converted)
        self.assertNotEqual(
            next(r["verdict"] for r in report["results"] if r["question_id"] == "rd72-g9-q01"),
            "supported",
        )

    def test_answerer_view_uses_cards_only_for_public_fields(self):
        cards = [export_card(q) for q in self.questions]
        blob = json.dumps(cards)
        for leak in (
            "required_facts", "forbidden_inferences", "polarity", "answer_mode",
            "F-q01-light-W", "F-q01-choice", "golden",
        ):
            self.assertNotIn(leak, blob)
        # Build a submission using only card ids/refs + slot tokens (values still
        # come from the dynamic bank helper in this test process, not a committed key).
        card_by_id = {c["id"]: c for c in cards}
        native = _perfect_native(self.questions)
        answers = []
        for item in native["answers"]:
            card = card_by_id[item["question_id"]]
            public_refs = {ref["ref_id"] for ref in card["evidence_refs"] if "ref_id" in ref}
            refs = [r for r in item["evidence_ref_ids"] if r in public_refs]
            facts = []
            for index, fact in enumerate(item["facts"], start=1):
                row = {k: v for k, v in fact.items() if k != "fact_id"}
                row["slot"] = f"slot-{index}"
                facts.append(row)
            answers.append({
                "question_id": card["id"],
                "response_mode": item["response_mode"],
                "facts": facts,
                "evidence_ref_ids": refs,
                "refusal": None,
            })
        sheet = {"schema": "rd72-question-submission-1", "answers": answers}
        self.assertNotIn("F-q01", json.dumps(sheet))
        report = score_sheet(self.questions, convert_sheet(self.questions, sheet))
        self.assertEqual(report["summary"]["supported"], 18)

    def test_synthetic_missing_and_path_privacy(self):
        marker = "synthetic-private-submission-path"
        private = Path(tempfile.gettempdir()) / f"{marker}.json"
        result = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
             "check", "--sheet", str(private)],
            cwd=ROOT, capture_output=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, b"")
        self.assertNotIn(marker.encode(), result.stdout)
        self.assertEqual(json.loads(result.stdout.decode("utf-8"))["error"], "cannot_read_input")

    def test_encoding_pipes_and_syntax(self):
        env = os.environ.copy()
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sheet.json"
            path.write_text(json.dumps(self.submission), encoding="utf-8")
            for encoding in ("utf-8", "gbk", "ascii"):
                child = env.copy()
                child["PYTHONIOENCODING"] = encoding
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                     "--fixture", str(FIXTURE), "convert", "--sheet", str(path)],
                    cwd=ROOT, capture_output=True, env=child,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                body = json.loads(result.stdout)
                self.assertEqual(set(body), {"schema", "answers"})
                self.assertEqual(body["schema"], "rd72-question-answer-1")
                self.assertEqual(len(body["answers"]), 18)
                if encoding in ("gbk", "ascii"):
                    self.assertTrue(result.stdout.isascii())
            bad = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "convert", "--extra", "synthetic-private-argument"],
                cwd=ROOT, capture_output=True, env=env,
            )
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(bad.stderr, b"")
            self.assertNotIn(b"synthetic-private-argument", bad.stdout)
            self.assertEqual(json.loads(bad.stdout)["error"], "invalid_arguments")

    def test_convert_protects_existing_and_feeds_grader(self):
        """#173 Windows false-passes: no clobber; stdout is check-ready."""
        one = {
            "schema": "rd72-question-answer-1",
            "answers": [self.slot_answer["answers"][0]],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            synth = tmp_path / "synth.json"
            existing = tmp_path / "existing.json"
            sentinel = b"SENTINEL-DO-NOT-OVERWRITE\n"
            synth.write_text(json.dumps(one), encoding="utf-8")
            existing.write_bytes(sentinel)
            before_existing = hashlib.sha256(existing.read_bytes()).hexdigest()
            before_synth = hashlib.sha256(synth.read_bytes()).hexdigest()

            # Existing --out must fail without mutating the sentinel.
            clash = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(synth),
                 "--out", str(existing)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(clash.returncode, 1, clash.stdout)
            self.assertEqual(json.loads(clash.stdout.decode("utf-8"))["error"], "output_exists")
            self.assertEqual(existing.read_bytes(), sentinel)
            self.assertEqual(hashlib.sha256(existing.read_bytes()).hexdigest(), before_existing)

            # Same path as --sheet must not truncate the input.
            self_out = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(synth),
                 "--out", str(synth)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(self_out.returncode, 1)
            self.assertEqual(json.loads(self_out.stdout.decode("utf-8"))["error"], "output_exists")
            self.assertEqual(hashlib.sha256(synth.read_bytes()).hexdigest(), before_synth)

            # Soft link to an existing file also refuses.
            link = tmp_path / "alias.json"
            try:
                link.symlink_to(existing)
            except OSError:
                link = None
            if link is not None:
                linked = subprocess.run(
                    [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                     "--fixture", str(FIXTURE), "convert", "--sheet", str(synth),
                     "--out", str(link)],
                    cwd=ROOT, capture_output=True,
                )
                self.assertEqual(linked.returncode, 1)
                self.assertEqual(json.loads(linked.stdout.decode("utf-8"))["error"], "output_exists")
                self.assertEqual(existing.read_bytes(), sentinel)

            # Hard link name that already exists.
            hard = tmp_path / "hard.json"
            try:
                os.link(existing, hard)
            except OSError:
                hard = None
            if hard is not None:
                hard_run = subprocess.run(
                    [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                     "--fixture", str(FIXTURE), "convert", "--sheet", str(synth),
                     "--out", str(hard)],
                    cwd=ROOT, capture_output=True,
                )
                self.assertEqual(hard_run.returncode, 1)
                self.assertEqual(json.loads(hard_run.stdout.decode("utf-8"))["error"], "output_exists")
                self.assertEqual(existing.read_bytes(), sentinel)

            # Exclusive create on a new path + stdout pipe into the existing grader.
            fresh = tmp_path / "fresh-answers.json"
            converted = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(synth),
                 "--out", str(fresh)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(converted.returncode, 0, converted.stderr)
            stdout_body = json.loads(converted.stdout.decode("utf-8"))
            file_body = json.loads(fresh.read_text(encoding="utf-8"))
            self.assertEqual(stdout_body, file_body)
            self.assertEqual(set(stdout_body), {"schema", "answers"})
            self.assertNotIn("ok", stdout_body)
            self.assertNotIn("notice", stdout_body)
            self.assertNotIn("fixture_sha256", stdout_body)
            self.assertNotIn("model_score_claim", stdout_body)

            piped = tmp_path / "from-stdout.json"
            piped.write_bytes(converted.stdout)
            graded = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_check",
                 "check", "--answers", str(piped)],
                cwd=ROOT, capture_output=True,
            )
            # Pre-fix wrapper keys caused unknown field / exit 1 before scoring.
            # After fix the sheet must parse; partial (1/18) still exits non-zero.
            grade_body = json.loads(graded.stdout.decode("utf-8"))
            self.assertNotEqual(grade_body.get("error"), "unknown field", grade_body)
            self.assertIn("report", grade_body)
            report = grade_body["report"]
            self.assertEqual(report["summary"]["supported"], 1)
            self.assertEqual(report["answers_submitted"], 1)
            self.assertEqual(
                next(r["verdict"] for r in report["results"] if r["question_id"] == "rd72-g9-q01"),
                "supported",
            )
            # Same score path via submission check on the converted file.
            via_file = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_check",
                 "check", "--answers", str(fresh)],
                cwd=ROOT, capture_output=True,
            )
            file_report = json.loads(via_file.stdout.decode("utf-8"))["report"]
            self.assertEqual(file_report["summary"], report["summary"])

            # Second exclusive create on the same fresh path must still fail.
            again = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(synth),
                 "--out", str(fresh)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(again.returncode, 1)
            self.assertEqual(json.loads(again.stdout.decode("utf-8"))["error"], "output_exists")

            # Docs mention exclusive create / no clobber.
            docs = (ROOT / "tools" / "qa" / "rd72" / "SUBMISSION.md").read_text(encoding="utf-8")
            self.assertIn("O_CREAT|O_EXCL", docs)
            self.assertIn("output_exists", docs)

    def test_invalid_slot_never_falls_back_to_kind(self):
        """#179: slot-unknown must not silently map via kind=choice."""
        sheet = {
            "schema": "rd72-question-submission-1",
            "answers": [{
                "question_id": "rd72-g9-q01",
                "response_mode": "answered",
                "facts": [{
                    "slot": "slot-unknown",
                    "kind": "choice",
                    "value": "synthetic-wrong-choice",
                    "unit": None,
                }],
                "evidence_ref_ids": ["E-G1-SAVINGS"],
                "refusal": None,
            }],
        }
        with self.assertRaises(SubmissionMapError) as ctx:
            convert_sheet(self.questions, sheet)
        self.assertIn("invalid or unknown slot", str(ctx.exception))
        self.assertNotIn("synthetic-wrong-choice", str(ctx.exception))
        self.assertNotIn("slot-unknown", str(ctx.exception))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-slot.json"
            path.write_text(json.dumps(sheet), encoding="utf-8")
            existing = Path(tmp) / "existing.json"
            existing.write_text("SENTINEL\n", encoding="utf-8")
            before = existing.read_bytes()
            result = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(path),
                 "--out", str(Path(tmp) / "new-out.json")],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(result.returncode, 1)
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertEqual(body["error"], "unmapped_or_ambiguous")
            self.assertNotIn("synthetic-wrong-choice", result.stdout.decode("utf-8"))
            self.assertFalse((Path(tmp) / "new-out.json").exists())
            # Clash path still protected on failure.
            clash = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(path),
                 "--out", str(existing)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(clash.returncode, 1)
            self.assertEqual(existing.read_bytes(), before)

        # Leading zero / zero / mixed locators / duplicate mapping.
        for bad in ("slot-0", "slot-01", "slot-", "slot--1", "slot-9999999"):
            with self.assertRaises(SubmissionMapError):
                convert_sheet(self.questions, {
                    "schema": "rd72-question-submission-1",
                    "answers": [{
                        "question_id": "rd72-g9-q01",
                        "response_mode": "answered",
                        "facts": [{"slot": bad, "kind": "choice", "value": "x", "unit": None}],
                        "evidence_ref_ids": ["E-G1-SAVINGS"],
                    }],
                })
        with self.assertRaises(SubmissionMapError):
            convert_sheet(self.questions, {
                "schema": "rd72-question-submission-1",
                "answers": [{
                    "question_id": "rd72-g9-q01",
                    "response_mode": "answered",
                    "facts": [{
                        "slot": "slot-1",
                        "fact_id": "F-q01-choice",
                        "kind": "choice",
                        "value": "x",
                        "unit": None,
                    }],
                    "evidence_ref_ids": ["E-G1-SAVINGS"],
                }],
            })
        # Two semantic claims that resolve to the same fact_id.
        q01 = next(q for q in self.questions if q["id"] == "rd72-g9-q01")
        choice = next(f for f in q01["required_facts"] if f["fact_id"] == "F-q01-choice")
        with self.assertRaises(SubmissionMapError):
            convert_sheet(self.questions, {
                "schema": "rd72-question-submission-1",
                "answers": [{
                    "question_id": "rd72-g9-q01",
                    "response_mode": "answered",
                    "facts": [
                        {"slot": "slot-1", "kind": "choice", "value": choice["value"], "unit": None},
                        {"kind": "choice", "value": choice["value"], "unit": None},
                    ],
                    "evidence_ref_ids": ["E-G1-SAVINGS"],
                }],
            })

    def test_raw_key_presence_rejects_blank_null_and_mixed_locators(self):
        """#189: explicit slot/fact_id keys count even when null or empty.

        Windows counterexamples on the #179 tree exited 0 and mapped kind=choice
        to the first choice. Presence is raw key existence, so those inputs and
        other malformed explicit locators must fail in real convert and check.
        """
        q01 = next(q for q in self.questions if q["id"] == "rd72-g9-q01")
        light = next(f for f in q01["required_facts"] if f["fact_id"] == "F-q01-light-W")

        def q01_sheet(facts):
            if isinstance(facts, dict):
                facts = [facts]
            return {
                "schema": "rd72-question-submission-1",
                "answers": [{
                    "question_id": "rd72-g9-q01",
                    "response_mode": "answered",
                    "facts": facts,
                    "evidence_ref_ids": ["E-G1-SAVINGS"],
                    "refusal": None,
                }],
            }

        choice = {"kind": "choice", "value": "synthetic-wrong-choice", "unit": None}
        light_fields = {
            "kind": light["kind"],
            "candidate": light["candidate"],
            "scenario": light["scenario"],
            "unit": light["unit"],
            "value": light["value"],
        }

        def assert_rejected(sheet):
            for cmd in ("convert", "check"):
                result, _ = _run(
                    ["--fixture", str(FIXTURE), cmd, "--sheet", "__SHEET__"],
                    sheet=sheet,
                )
                self.assertEqual(result.returncode, 1, (cmd, result.stdout, result.stderr))
                self.assertEqual(result.stderr, b"")
                body = json.loads(result.stdout.decode("utf-8"))
                self.assertFalse(body["ok"])
                self.assertEqual(body["error"], "unmapped_or_ambiguous")
                text = result.stdout.decode("utf-8")
                self.assertNotIn("rd72-question-answer-1", text)
                self.assertNotIn("F-q01-choice", text)
                self.assertNotIn("F-q01-light-W", text)
                self.assertNotIn("synthetic-wrong-choice", text)

        # Direct mapper: same rules when the CLI parser is bypassed.
        for raw_fact in (
            {**choice, "slot": ""},
            {**choice, "slot": None},
            {**choice, "fact_id": None},
            {**choice, "fact_id": ""},
            {**choice, "slot": "slot-1", "fact_id": None},
            {**choice, "slot": None, "fact_id": "F-q01-choice"},
        ):
            with self.assertRaises(SubmissionMapError):
                convert_sheet(self.questions, q01_sheet(raw_fact))

        # Windows counterexamples: blank slot, null slot, legal slot + null fact_id.
        assert_rejected(q01_sheet({**choice, "slot": ""}))
        assert_rejected(q01_sheet({**choice, "slot": None}))
        assert_rejected(q01_sheet({**choice, "slot": "slot-1", "fact_id": None}))

        slot_rejects = (
            False, True, 0, 1, 1.5, [], {},
            " ", "\t", "\n", " slot-1", "slot-1 ", "slot-1\n",
            "xslot-1", "slot-1x", "slot-0", "slot-01",
            "slot-\u0661", "slot-\uff11", "slot-1a", "slot-1\uff11",
        )
        for bad in slot_rejects:
            assert_rejected(q01_sheet({**choice, "slot": bad}))

        fact_rejects = (
            False, True, 0, 1, 1.5, [], {},
            " ", "\t", " F-q01-choice", "F-q01-choice ", "xF-q01-choice",
            "F-q01-choicex", "slot-\u0661", "slot-\uff11", "slot-1a", "slot-1 ",
            "slot-0", "slot-01",
        )
        for bad in fact_rejects:
            assert_rejected(q01_sheet({**choice, "fact_id": bad}))

        assert_rejected(q01_sheet({**choice, "slot": "", "fact_id": ""}))
        assert_rejected(q01_sheet({**choice, "slot": None, "fact_id": None}))
        assert_rejected(q01_sheet({
            **choice, "slot": "slot-1", "fact_id": "F-q01-choice",
        }))

        def assert_mapped(sheet, fact_id):
            for cmd in ("convert", "check"):
                result, _ = _run(
                    ["--fixture", str(FIXTURE), cmd, "--sheet", "__SHEET__"],
                    sheet=sheet,
                )
                self.assertNotEqual(result.returncode, 2, (cmd, result.stderr, result.stdout))
                self.assertEqual(result.stderr, b"")
                body = json.loads(result.stdout.decode("utf-8"))
                if cmd == "convert":
                    self.assertEqual(result.returncode, 0, result.stdout)
                    self.assertEqual(body["schema"], "rd72-question-answer-1")
                    fact = body["answers"][0]["facts"][0]
                    self.assertEqual(fact["fact_id"], fact_id)
                    self.assertNotIn("slot", fact)
                    self.assertEqual(fact["kind"], light["kind"])
                    self.assertEqual(fact["candidate"], light["candidate"])
                    self.assertEqual(fact["scenario"], light["scenario"])
                    self.assertEqual(fact["unit"], light["unit"])
                    self.assertIn("value", fact)
                else:
                    self.assertNotEqual(body.get("error"), "unmapped_or_ambiguous", body)
                    self.assertIn("report", body)

        # Valid explicit locators keep public attributes.
        assert_mapped(q01_sheet({**light_fields, "slot": "slot-2"}), "F-q01-light-W")
        assert_mapped(q01_sheet({**light_fields, "fact_id": "F-q01-light-W"}), "F-q01-light-W")
        assert_mapped(q01_sheet({**light_fields, "fact_id": "slot-2"}), "F-q01-light-W")
        # Both keys absent: unique public metadata may resolve.
        assert_mapped(q01_sheet(dict(light_fields)), "F-q01-light-W")
        self.assertNotIn("slot", light_fields)
        self.assertNotIn("fact_id", light_fields)

        dup = q01_sheet([
            {**choice, "slot": "slot-1"},
            {**choice, "slot": "slot-1", "value": "synthetic-other"},
        ])
        for cmd in ("convert", "check"):
            result, _ = _run(
                ["--fixture", str(FIXTURE), cmd, "--sheet", "__SHEET__"],
                sheet=dup,
            )
            self.assertEqual(result.returncode, 1, result.stdout)
            body = json.loads(result.stdout.decode("utf-8"))
            self.assertEqual(body["error"], "unmapped_or_ambiguous")
            self.assertIn("duplicate", body.get("detail", ""))
            self.assertNotIn("rd72-question-answer-1", result.stdout.decode("utf-8"))

        env = os.environ.copy()
        env.pop("PYTHONUTF8", None)
        for encoding in ("ascii", "gbk"):
            child = env.copy()
            child["PYTHONIOENCODING"] = encoding
            ok, _ = _run(
                ["--fixture", str(FIXTURE), "convert", "--sheet", "__SHEET__"],
                sheet=q01_sheet(dict(light_fields)),
                env=child,
            )
            self.assertEqual(ok.returncode, 0, (encoding, ok.stderr, ok.stdout))
            if encoding == "ascii":
                self.assertTrue(ok.stdout.isascii())
            mapped = json.loads(ok.stdout.decode("ascii" if encoding == "ascii" else "utf-8"))
            self.assertEqual(mapped["answers"][0]["facts"][0]["fact_id"], "F-q01-light-W")
            bad, _ = _run(
                ["--fixture", str(FIXTURE), "convert", "--sheet", "__SHEET__"],
                sheet=q01_sheet({**choice, "slot": ""}),
                env=child,
            )
            self.assertEqual(bad.returncode, 1, (encoding, bad.stdout))
            self.assertTrue(bad.stdout.isascii())
            self.assertEqual(json.loads(bad.stdout.decode("ascii"))["error"], "unmapped_or_ambiguous")

        blank = q01_sheet({**choice, "slot": ""})
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sheet_path = tmp_path / "blank-slot.json"
            payload = json.dumps(blank).encode("utf-8")
            sheet_path.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            missing = tmp_path / "missing-out.json"
            existing = tmp_path / "existing.json"
            sentinel = b"SENTINEL-DO-NOT-OVERWRITE\n"
            existing.write_bytes(sentinel)
            failed = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(sheet_path),
                 "--out", str(missing)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(failed.returncode, 1, failed.stdout)
            self.assertEqual(json.loads(failed.stdout.decode("utf-8"))["error"], "unmapped_or_ambiguous")
            self.assertFalse(missing.exists())
            self.assertEqual(sheet_path.read_bytes(), payload)
            self.assertEqual(hashlib.sha256(sheet_path.read_bytes()).hexdigest(), digest)
            clash = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_question_submission",
                 "--fixture", str(FIXTURE), "convert", "--sheet", str(sheet_path),
                 "--out", str(existing)],
                cwd=ROOT, capture_output=True,
            )
            self.assertEqual(clash.returncode, 1)
            self.assertEqual(existing.read_bytes(), sentinel)
            self.assertEqual(hashlib.sha256(sheet_path.read_bytes()).hexdigest(), digest)

        # Submission-schema CLI still scores the same 18 as the direct mapper.
        scored, _ = _run(
            ["--fixture", str(FIXTURE), "check", "--sheet", "__SHEET__"],
            sheet=self.submission,
        )
        self.assertEqual(scored.returncode, 0, scored.stdout[-400:] if scored.stdout else scored.stderr)
        report = json.loads(scored.stdout.decode("utf-8"))["report"]
        self.assertEqual(report["summary"]["supported"], 18)
        self.assertEqual(report["model_score_claim"], "NOT_RUN")

    def test_oversized_sheet_exit_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.json"
            path.write_bytes(b"{" + b"a" * 300_000)
            code = main(["--fixture", str(FIXTURE), "convert", "--sheet", str(path)])
            self.assertEqual(code, 1)

    def test_docs_mention_exit_split_and_no_committed_key(self):
        sub = (ROOT / "tools" / "qa" / "rd72" / "SUBMISSION.md").read_text(encoding="utf-8")
        qcheck = (ROOT / "tools" / "qa" / "rd72" / "QUESTION_CHECK.md").read_text(encoding="utf-8")
        self.assertIn("262144", sub)
        self.assertIn("退出", sub)
        self.assertIn("SUBMISSION.md", qcheck)
        self.assertIn("答卷", qcheck)
        self.assertIn("262144", qcheck)
        # committed test module must not embed a reusable full answer key blob
        source = Path(__file__).read_text(encoding="utf-8")
        banned = [
            "81.722083" + "3333331",
            "393.840020" + "57613179",
        ]
        for token in banned:
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
