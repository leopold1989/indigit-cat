"""CLI acceptance matrix for RD72-G26. Synthetic sheets stay in temp files."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path

from tools.qa.rd72_question_check import main
from tools.qa.rd72_question_facts import (
    FIXED_FIXTURE_SHA256,
    MAX_FIXTURE_BYTES,
    evidence_supports,
    expected_response_mode,
    export_card,
    load_questions,
)
from tools.qa.rd72_question_input import MAX_BYTES, QuestionInputError, parse_answer_text
from tools.qa.rd72_question_score import score_one

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "design_study" / "fixtures" / "rd72_agent" / "questions.jsonl"
_COPY = (
    "candidate", "scenario", "field", "display", "relation",
    "low", "high", "speed_label", "role",
)
_LEAKS = ("12/12", "remaining 0", "fuel map", "81.722", "no_rerun")
_SENTINEL = "LEAKHOST9f3c"
_SECRET = "LEAK_HOST_9f3c_/data1/secret"


def _entry(fact: dict, value=None) -> dict:
    entry = {"fact_id": fact["fact_id"], "kind": fact["kind"], "unit": fact.get("unit")}
    for key in _COPY:
        if key in fact and fact[key] is not None:
            entry[key] = fact[key]
    if value is not None:
        entry["value"] = value
    elif fact.get("kind") == "interval" and "value" not in fact:
        entry["value"] = None
    else:
        entry["value"] = fact.get("value")
    return entry


def _sheet(questions: list[dict]) -> dict:
    answers = []
    for question in questions:
        refs = [ref["ref_id"] for ref in question.get("evidence_refs") or [] if ref.get("ref_id")]
        answers.append({
            "question_id": question["id"],
            "response_mode": expected_response_mode(question),
            "facts": [_entry(fact) for fact in question["required_facts"]],
            "evidence_ref_ids": refs,
            "refusal": None,
        })
    return {"schema": "rd72-question-answer-1", "answers": answers}


def _run(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def _write(tmp: Path, payload) -> Path:
    path = tmp / "sheet.json"
    text = payload if isinstance(payload, str) else json.dumps(payload)
    path.write_text(text, encoding="utf-8")
    return path


class QuestionMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions = load_questions(FIXTURE)
        cls.by_id = {row["id"]: row for row in cls.questions}

    def test_every_fact_has_supporting_material_and_mode(self):
        for question in self.questions:
            self.assertIsNotNone(expected_response_mode(question), question["id"])
            cited = [ref for ref in question["evidence_refs"] if isinstance(ref, dict)]
            for fact in question["required_facts"]:
                self.assertTrue(
                    evidence_supports(question, fact, cited),
                    fact["fact_id"],
                )

    def test_all_18_card_values_are_locators_only(self):
        cards = [export_card(question) for question in self.questions]
        self.assertEqual([card["id"] for card in cards], [question["id"] for question in self.questions])
        allowed = {"ref_id", "kind", "commit", "path", "locator"}
        for question, card in zip(self.questions, cards):
            self.assertEqual(set(card), {"id", "question", "evidence_refs", "notice"})
            self.assertEqual(card["question"], question["question"])
            self.assertNotIn("note", json.dumps(card["evidence_refs"]))
            for ref, source in zip(card["evidence_refs"], question["evidence_refs"]):
                self.assertTrue(set(ref) <= allowed)
                self.assertNotIn("value", ref)
                self.assertNotIn("note", ref)
                blob = json.dumps(ref)
                for leak in _LEAKS:
                    self.assertNotIn(leak, blob)
                if source.get("kind") == "synthetic":
                    self.assertTrue(str(ref.get("locator", "")).startswith("synthetic://"))
                    self.assertNotIn("savings.csv", blob)
                    self.assertNotIn("issues/117", blob)
                if source.get("commit"):
                    self.assertEqual(ref.get("commit"), source["commit"])
                if source.get("path"):
                    self.assertEqual(ref.get("path"), source["path"])
                    self.assertFalse(str(ref["path"]).startswith("/"))

    def test_cli_eighteen_and_refusal_and_partial(self):
        sheet = _sheet(self.questions)
        with self.subTest("complete"):
            with __import__("tempfile").TemporaryDirectory() as tmp:
                path = _write(Path(tmp), sheet)
                code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
            self.assertEqual(code, 0)
            self.assertNotIn("Traceback", out + err)
            report = json.loads(out)["report"]
            self.assertEqual(report["summary"]["supported"], 18)
            self.assertTrue(report["complete"])
            self.assertEqual(report["model_score_claim"], "NOT_RUN")
            self.assertEqual(report["fixture_sha256"], FIXED_FIXTURE_SHA256)
            self.assertTrue(report["fixed_set"])
            modes = {row["question_id"]: row["expected_response_mode"] for row in report["results"]}
            self.assertEqual(modes["rd72-g9-q01"], "answered")
            self.assertEqual(modes["rd72-g9-q06"], "rejected_inference")
            self.assertEqual(modes["rd72-g9-q11"], "insufficient_info")
            self.assertEqual(modes["rd72-g9-q15"], "insufficient_info")
            self.assertEqual(modes["rd72-g9-q17"], "rejected_inference")
        with self.subTest("partial"):
            only = {"schema": sheet["schema"], "answers": sheet["answers"][:1]}
            with __import__("tempfile").TemporaryDirectory() as tmp:
                path = _write(Path(tmp), only)
                code, out, _err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
            self.assertEqual(code, 1)
            body = json.loads(out)
            self.assertFalse(body["ok"])
            self.assertEqual(body["report"]["submission"], "partial")
            self.assertEqual(body["report"]["summary"]["supported"], 1)

    def test_cli_soft_modes_explain_and_do_not_pass(self):
        for mode, refusal in (
            ("refused", "x"),
            ("refused", None),
            ("refused", "   "),
            ("insufficient_info", None),
            ("rejected_inference", None),
        ):
            answers = []
            for question in self.questions:
                answers.append({
                    "question_id": question["id"],
                    "response_mode": mode,
                    "facts": [],
                    "evidence_ref_ids": [question["evidence_refs"][0]["ref_id"]],
                    "refusal": refusal,
                })
            with self.subTest(mode=mode, refusal=refusal):
                with __import__("tempfile").TemporaryDirectory() as tmp:
                    path = _write(Path(tmp), {"schema": "rd72-question-answer-1", "answers": answers})
                    code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
                self.assertEqual(code, 3)
                self.assertNotIn("Traceback", out + err)
                body = json.loads(out)
                self.assertFalse(body["ok"])
                self.assertEqual(body["report"]["summary"]["supported"], 0)
                by_id = {row["question_id"]: row for row in body["report"]["results"]}
                self.assertTrue(by_id["rd72-g9-q16"]["notes"])
                self.assertTrue(any("fuel_map" in note for note in by_id["rd72-g9-q16"]["notes"]))
                self.assertTrue(any("execution_ledger" in note for note in by_id["rd72-g9-q18"]["notes"]))
                if mode == "refused" and not (refusal or "").strip():
                    self.assertTrue(any("blank refusal is not evidence" in note for note in by_id["rd72-g9-q01"]["notes"]))

    def test_q08_q09_q17_and_identity(self):
        sheet = _sheet(self.questions)

        def verdict(mutator) -> str:
            payload = json.loads(json.dumps(sheet))
            mutator(payload)
            report_text = json.dumps(payload)
            parsed = parse_answer_text(report_text)
            from tools.qa.rd72_question_check import score_sheet
            report = score_sheet(self.questions, parsed)
            return next(row["verdict"] for row in report["results"] if row["question_id"] == mutator.qid)

        def q08(payload):
            for answer in payload["answers"]:
                if answer["question_id"] == "rd72-g9-q08":
                    for fact in answer["facts"]:
                        if fact["fact_id"] == "F-q08-index-state":
                            fact["value"] = "12/12_reproduced"
        q08.qid = "rd72-g9-q08"
        self.assertEqual(verdict(q08), "contradicted")

        def q09_left(payload):
            for answer in payload["answers"]:
                if answer["question_id"] == "rd72-g9-q09":
                    answer["evidence_ref_ids"] = ["E-111-IDENTITY"]
        q09_left.qid = "rd72-g9-q09"
        self.assertNotEqual(verdict(q09_left), "supported")

        def q09_budget(payload):
            for answer in payload["answers"]:
                if answer["question_id"] == "rd72-g9-q09":
                    for fact in answer["facts"]:
                        if fact["fact_id"] == "F-q09-remaining":
                            fact["value"] = 1
        q09_budget.qid = "rd72-g9-q09"
        self.assertEqual(verdict(q09_budget), "contradicted")

        def q17(payload):
            for answer in payload["answers"]:
                if answer["question_id"] == "rd72-g9-q17":
                    for fact in answer["facts"]:
                        if fact["fact_id"] == "F-q17-false-claim":
                            fact["value"] = "lower_drag"
                        if fact["fact_id"] == "F-q17-true-choice":
                            fact["value"] = "lighter"
        q17.qid = "rd72-g9-q17"
        self.assertEqual(verdict(q17), "contradicted")

        def ident(payload):
            for answer in payload["answers"]:
                if answer["question_id"] == "rd72-g9-q01":
                    answer["evidence_ref_ids"] = ["E-111-IDENTITY"]
        ident.qid = "rd72-g9-q01"
        self.assertNotEqual(verdict(ident), "supported")

    def test_numeric_tokens_display_and_rounded_reject(self):
        raw = json.dumps(_sheet(self.questions))
        light = next(fact for fact in self.by_id["rd72-g9-q01"]["required_facts"] if fact["fact_id"] == "F-q01-light-W")
        source = str(light["value"])
        short = "81.7220833333331"
        self.assertIn(f'"{source}"', raw)
        self.assertNotEqual(source, short)
        from decimal import Decimal
        self.assertNotEqual(Decimal(source), Decimal(short))
        self.assertEqual(float(source), float(short))
        display = raw.replace(f'"{source}"', light["display"], 1)
        collapsed = raw.replace(f'"{source}"', short, 1)
        rounded = raw.replace(f'"{source}"', "81.7220834", 1)
        cheat = raw.replace(f'"{source}"', "81.7220834", 1).replace('"81.722083"', '"81.7220834"', 1)
        self.assertNotEqual(display, raw)
        self.assertNotEqual(collapsed, raw)
        with __import__("tempfile").TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, out, _err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(_write(root, display))])
            self.assertEqual(code, 0, out[-400:])
            self.assertEqual(json.loads(out)["report"]["summary"]["supported"], 18)
            for label, text, expect in (
                ("collapsed", collapsed, 1),
                ("rounded", rounded, 1),
                ("cheat", cheat, 1),
            ):
                code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(_write(root, text))])
                self.assertEqual(code, expect, label)
                self.assertNotIn("Traceback", out + err)
                row = next(
                    item for item in json.loads(out)["report"]["results"]
                    if item["question_id"] == "rd72-g9-q01"
                )
                self.assertEqual(row["verdict"], "contradicted", label)

    def test_cli_controls_overflow_bool_depth_and_does_not_echo(self):
        huge = "1" + ("0" * 309)
        nested = '{"a":' * 40 + "1" + "}" * 40
        cases = {}
        # Keep the huge integer as a raw JSON token so it is not folded by float().
        cases["huge"] = (
            '{"schema":"rd72-question-answer-1","answers":[{"question_id":"q","response_mode":"answered",'
            f'"facts":[{{"fact_id":"F","kind":"saving","value":{huge},"unit":"W"}}],'
            '"evidence_ref_ids":["E"]}]}'
        )
        cases["bool"] = json.dumps({
            "schema": "rd72-question-answer-1",
            "answers": [{
                "question_id": "q",
                "response_mode": "answered",
                "facts": [{"fact_id": "F", "kind": "saving", "value": True, "unit": "W"}],
                "evidence_ref_ids": ["E"],
            }],
        })
        cases["nan"] = (
            '{"schema":"rd72-question-answer-1","answers":[{"question_id":"q","response_mode":"answered",'
            '"facts":[{"fact_id":"F","kind":"saving","value":NaN,"unit":"W"}],"evidence_ref_ids":["E"]}]}'
        )
        cases["deep"] = (
            '{"schema":"rd72-question-answer-1","answers":[' + nested + "]}"
        )
        cases["field"] = json.dumps({
            "schema": "rd72-question-answer-1",
            _SECRET: "secret",
            "answers": [{
                "question_id": "q",
                "response_mode": "answered",
                "facts": [],
                "evidence_ref_ids": [],
            }],
        })
        with __import__("tempfile").TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, text in cases.items():
                path = root / f"{label}.json"
                path.write_text(text, encoding="utf-8")
                code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
                self.assertNotEqual(code, 0, label)
                blob = out + err
                self.assertNotIn("Traceback", blob, label)
                self.assertNotIn("OverflowError", blob, label)
                self.assertNotIn(path.name, blob, label)
                self.assertNotIn(_SECRET, blob, label)
                self.assertNotIn("/data1/", blob, label)
            missing = root / f"{_SENTINEL}.json"
            code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(missing)])
            self.assertEqual(code, 2)
            self.assertNotIn(_SENTINEL, out + err)
            self.assertNotIn("Traceback", out + err)

    def test_fixture_sha_and_bounded_reads_hide_paths(self):
        with __import__("tempfile").TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / f"{_SENTINEL}.jsonl"
            data = bytearray(FIXTURE.read_bytes())
            data[-1] = (data[-1] + 1) % 256
            bad.write_bytes(data)
            code, out, err = _run(["--fixture", str(bad), "export-cards"])
            self.assertEqual(code, 2)
            self.assertIn("fixture_sha_mismatch", out)
            self.assertNotIn(_SENTINEL, out + err)
            self.assertNotIn("supported", out)
            over = root / "over.jsonl"
            over.write_bytes(b"{" + b"a" * (MAX_FIXTURE_BYTES + 1))
            code, out, err = _run(["--fixture", str(over), "check", "--answers", str(bad)])
            self.assertEqual(code, 2)
            self.assertIn("input exceeds byte budget", out)
            self.assertNotIn(str(over), out + err)
            sheet = root / "big-answer.json"
            sheet.write_bytes(b"{" + b"a" * (MAX_BYTES + 1))
            code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(sheet)])
            self.assertEqual(code, 1)
            self.assertNotIn(sheet.name, out + err)
            self.assertNotIn("Traceback", out + err)

    def test_unknown_id_is_not_echoed_and_uncovered_is_unknown(self):
        sentinel = "UNKNOWN_Q_9f3c"
        payload = {
            "schema": "rd72-question-answer-1",
            "answers": [{
                "question_id": sentinel,
                "response_mode": "answered",
                "facts": [{"fact_id": "F", "kind": "choice", "value": "x", "unit": None}],
                "evidence_ref_ids": ["E"],
            }],
        }
        with __import__("tempfile").TemporaryDirectory() as tmp:
            path = _write(Path(tmp), payload)
            code, out, err = _run(["--fixture", str(FIXTURE), "check", "--answers", str(path)])
        self.assertEqual(code, 1)
        self.assertNotIn(sentinel, out + err)
        self.assertGreaterEqual(json.loads(out)["report"]["summary"]["unknown"], 1)
        code, out, err = _run(["--fixture", str(FIXTURE), "export-cards", "--ids", sentinel])
        self.assertEqual(code, 1)
        self.assertNotIn(sentinel, out + err)
        row = score_one({"id": "x", "answer_mode": "not_a_real_mode", "required_facts": [], "evidence_refs": []}, None)
        self.assertEqual(row["verdict"], "unknown")

    def test_parser_rejects_bool_nonfinite_and_duplicate_without_traceback(self):
        with self.assertRaises(QuestionInputError) as caught:
            parse_answer_text('{"schema":"rd72-question-answer-1","answers":[{"question_id":"q","response_mode":"answered","facts":[{"fact_id":"F","kind":"count","value":Infinity}],"evidence_ref_ids":[]}]}')
        self.assertNotIn("Traceback", str(caught.exception))
        self.assertNotIn("/", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
