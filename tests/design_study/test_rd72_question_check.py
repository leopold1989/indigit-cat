"""Offline tests for RD72-G19 question export and structured scoring."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from tools.qa import rd72_question_check as checker
from tools.qa.rd72_question_check import evaluate
from tools.qa.rd72_question_facts import (
    CONTENT_KEYS,
    DISCLAIMER,
    QUESTIONS_SHA256,
    STUDY_IDENTITY,
    Lit,
    classify_mode,
    judge_fact,
    load_questions,
    numbers_match,
    questions_path,
)
from tools.qa.rd72_question_input import CheckError, parse_answer_bytes, parse_answer_text

ROOT = Path(__file__).resolve().parents[2]
IMPL = (
    ROOT / "tools/qa/rd72_question_check.py",
    ROOT / "tools/qa/rd72_question_input.py",
    ROOT / "tools/qa/rd72_question_facts.py",
)
BANNED = ("subprocess", "socket", "urllib", "requests", "http.client", "Popen")
HOST = ("/data1", "/home/", "/Users/", "947203339", "C:\\Users")


def build_sheet(rows: list[dict]) -> dict:
    answers = []
    for row in rows:
        facts = []
        for fact in row["required_facts"]:
            item: dict = {"fact_id": fact["fact_id"]}
            for key in CONTENT_KEYS:
                if key not in fact or fact[key] is None:
                    continue
                value = fact[key]
                if isinstance(value, Lit):
                    item[key] = str(value)
                elif isinstance(value, list):
                    item[key] = list(value)
                else:
                    item[key] = value
            facts.append(item)
        answers.append({
            "id": row["id"],
            "mode": row["answer_mode"],
            "evidence": [ref["ref_id"] for ref in row["evidence_refs"]],
            "facts": facts,
            "inferences": [],
        })
    return {"schema": "rd72-question-answer-1", "study_identity": STUDY_IDENTITY, "answers": answers}


def bump(text: str) -> str:
    chars = list(text)
    for index in range(len(chars) - 1, -1, -1):
        if chars[index].isdigit():
            chars[index] = str((int(chars[index]) + 1) % 10)
            return "".join(chars)
    raise AssertionError("no digit")


def run(argv: list[str]) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = checker.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def keys_of(node, found: set[str] | None = None) -> set[str]:
    found = found if found is not None else set()
    if isinstance(node, dict):
        found.update(node)
        for value in node.values():
            keys_of(value, found)
    elif isinstance(node, list):
        for value in node:
            keys_of(value, found)
    return found


class Rd72QuestionCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.path = questions_path()
        cls.blob = cls.path.read_bytes()
        cls.rows = load_questions()
        cls.by_id = {row["id"]: row for row in cls.rows}
        cls.perfect = build_sheet(cls.rows)
        cls.parsed = parse_answer_text(
            json.dumps(cls.perfect),
            known_ids=set(cls.by_id),
            study_identity=STUDY_IDENTITY,
        )

    def fact_row(self, qid: str, fact_id: str) -> dict:
        return next(fact for fact in self.by_id[qid]["required_facts"] if fact["fact_id"] == fact_id)

    def clone(self) -> dict:
        return json.loads(json.dumps(self.parsed))

    def answer(self, sheet: dict, qid: str) -> dict:
        return next(item for item in sheet["answers"] if item["id"] == qid)

    def fact(self, sheet: dict, qid: str, fact_id: str) -> dict:
        return next(item for item in self.answer(sheet, qid)["facts"] if item["fact_id"] == fact_id)

    def verdict(self, payload: dict, qid: str) -> str:
        return next(item["verdict"] for item in payload["results"] if item["id"] == qid)

    def assert_only(self, payload: dict, qid: str, status: str) -> None:
        self.assertEqual(self.verdict(payload, qid), status)
        others = [item for item in payload["results"] if item["id"] != qid]
        self.assertTrue(all(item["verdict"] == "supported" for item in others))
        self.assertEqual(payload["model_scoring"], "NOT_RUN")
        self.assertEqual(payload["scientific_validation"], "unvalidated")

    def test_fixture_hash_pinned_and_unchanged(self) -> None:
        digest = hashlib.sha256(self.blob).hexdigest()
        self.assertEqual(digest, QUESTIONS_SHA256)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), digest)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "questions.jsonl"
            path.write_bytes(self.blob[:-1] + b" ")
            with self.assertRaises(CheckError) as caught:
                load_questions(path)
            self.assertEqual(str(caught.exception), "questions_sha256_mismatch")

    def test_export_hides_answers_and_keeps_question_conditions(self) -> None:
        code, out, err = run(["export"])
        self.assertEqual((code, err), (0, ""))
        for token in HOST:
            self.assertNotIn(token, out)
        body = json.loads(out)
        self.assertEqual(body["schema"], "rd72-question-card-export-1")
        self.assertEqual(body["disclaimer"], DISCLAIMER)
        self.assertEqual(body["count"], 18)
        self.assertEqual(body["model_scoring"], "NOT_RUN")
        self.assertEqual(body["study_identity"], STUDY_IDENTITY)
        self.assertEqual([card["id"] for card in body["cards"]], [row["id"] for row in self.rows])
        banned_keys = {
            "polarity", "labels", "required_facts", "forbidden_inferences", "contrast_id",
            "answer_mode", "topic", "subset", "fact_id", "display", "note", "precision_note", "role",
        }
        self.assertTrue(keys_of(body).isdisjoint(banned_keys))
        self.assertNotIn("fuel_economy_L_per_100km", out)
        self.assertNotIn("12/12 reproduced", out)
        self.assertNotIn("08b28aa756d9447249360cfd454160cf8e45605048cd4657ae1aea4172b09d79", out)
        self.assertNotIn("do not treat comment as full native study package", out)
        for row, card in zip(self.rows, body["cards"]):
            self.assertEqual(card["question"], row["question"])
            self.assertEqual(
                [item["ref_id"] for item in card["materials"]],
                [ref["ref_id"] for ref in row["evidence_refs"]],
            )
            for ref, material in zip(row["evidence_refs"], card["materials"]):
                for key in ("kind", "commit", "path", "locator", "value"):
                    if key in ref:
                        self.assertEqual(material[key], ref[key])
                self.assertNotIn("note", material)
        q01 = body["cards"][0]
        self.assertIn("Crr=0.01", q01["question"])
        self.assertNotIn("rd72-g9-q02", json.dumps(q01))
        q12 = next(card for card in body["cards"] if card["id"] == "rd72-g9-q12")
        self.assertIn("0.010409603007483019", q12["question"])
        self.assertNotIn("81.722083", out)
        self.assertIn("tests/design_study/fixtures/rd72/savings.csv", out)
        self.assertIn("issuecomment-7766483956", out)

    def test_perfect_sheet_is_supported_and_not_a_model_score(self) -> None:
        code, out, err = run(["score", "--answer", json.dumps(self.perfect)])
        self.assertEqual((code, err), (0, ""))
        for token in HOST:
            self.assertNotIn(token, out)
        body = json.loads(out)
        self.assertEqual(body["schema"], "rd72-question-check-result-1")
        self.assertEqual(body["counts"]["supported"], 18)
        self.assertEqual(body["note"], checker.RESULT_NOTE)
        self.assertNotIn("lower_drag", out)
        self.assertNotIn("12/12_reproduced", out)
        self.assertNotIn("08b28aa756d9447249360cfd454160cf8e45605048cd4657ae1aea4172b09d79", out)
        for row in self.rows:
            for fact in row["required_facts"]:
                display = fact.get("display")
                if isinstance(display, str):
                    self.assertNotIn(display, out)
                if isinstance(fact.get("value"), Lit) and "." in str(fact["value"]):
                    self.assertNotIn(str(fact["value"]), out)
        self.assertTrue((ROOT / "tools/qa/rd72").is_dir())
        self.assertEqual(sorted(path.name for path in (ROOT / "tools/qa/rd72").iterdir()), ["QUESTION_CHECK.md"])

    def test_counterexamples_fail_only_the_mutated_question(self) -> None:
        cases = {
            "watts": ("rd72-g9-q01", lambda sheet: self.fact(sheet, "rd72-g9-q01", "F-q01-drag-W").__setitem__(
                "value", bump(self.fact(sheet, "rd72-g9-q01", "F-q01-drag-W")["value"])
            )),
            "units": ("rd72-g9-q01", lambda sheet: self.fact(sheet, "rd72-g9-q01", "F-q01-light-W").__setitem__("unit", "kW")),
            "candidate": ("rd72-g9-q01", lambda sheet: self.fact(sheet, "rd72-g9-q01", "F-q01-choice").__setitem__("value", "lighter")),
            "priority": ("rd72-g9-q06", lambda sheet: self.fact(sheet, "rd72-g9-q06", "F-q06-preferred").__setitem__("value", "v100")),
            "tie": ("rd72-g9-q12", lambda sheet: self.fact(sheet, "rd72-g9-q12", "F-q12-choice").__setitem__("value", "lighter")),
            "evidence": ("rd72-g9-q01", lambda sheet: self.answer(sheet, "rd72-g9-q01").__setitem__("evidence", ["E-G4-MEASUREMENT"])),
            "confound": ("rd72-g9-q13", lambda sheet: self.answer(sheet, "rd72-g9-q13").__setitem__(
                "inferences", ["reuse_v60_critical_at_v100"]
            )),
            "replay": ("rd72-g9-q08", lambda sheet: self.fact(sheet, "rd72-g9-q08", "F-q08-index-state").__setitem__("value", "reproduced")),
            "budget": ("rd72-g9-q09", lambda sheet: self.fact(sheet, "rd72-g9-q09", "F-q09-remaining").__setitem__("value", "12")),
            "science": ("rd72-g9-q15", lambda sheet: self.answer(sheet, "rd72-g9-q15").__setitem__(
                "inferences", ["declare_scientific_validation"]
            )),
            "refusal": ("rd72-g9-q01", lambda sheet: self.answer(sheet, "rd72-g9-q01").__setitem__("mode", "insufficient_info")),
            "interval": ("rd72-g9-q05", lambda sheet: self.fact(sheet, "rd72-g9-q05", "F-q05-pilot-interval").__setitem__("low", "0.011")),
        }
        for name, (qid, mutate) in cases.items():
            with self.subTest(name=name):
                sheet = self.clone()
                mutate(sheet)
                body, code = evaluate(self.rows, sheet)
                self.assertEqual(code, 1)
                self.assert_only(body, qid, "contradicted")
                if name == "evidence":
                    result = next(item for item in body["results"] if item["id"] == qid)
                    self.assertEqual(result["evidence"]["foreign"], ["E-G4-MEASUREMENT"])
                if name == "confound":
                    result = next(item for item in body["results"] if item["id"] == qid)
                    self.assertEqual(result["forbidden"]["asserted"], ["reuse_v60_critical_at_v100"])
                if name == "refusal":
                    self.assertEqual(self.verdict(body, "rd72-g9-q11"), "supported")

    def test_missing_evidence_and_missing_question_are_visible(self) -> None:
        sheet = self.clone()
        self.answer(sheet, "rd72-g9-q01")["evidence"] = []
        body, code = evaluate(self.rows, sheet)
        self.assertEqual(code, 1)
        result = next(item for item in body["results"] if item["id"] == "rd72-g9-q01")
        self.assertEqual(result["evidence"]["verdict"], "missing")
        self.assertIn("missing_evidence", result["reasons"])
        self.assertNotEqual(result["verdict"], "supported")
        omitted = self.clone()
        omitted["answers"] = [item for item in omitted["answers"] if item["id"] != "rd72-g9-q05"]
        body, code = evaluate(self.rows, omitted)
        self.assertEqual(code, 1)
        missing = next(item for item in body["results"] if item["id"] == "rd72-g9-q05")
        self.assertEqual(missing["verdict"], "missing")
        self.assertIn("unanswered", missing["reasons"])
        self.assertNotIn("0.010409603007483019", json.dumps(missing))
        self.assertEqual(self.verdict(body, "rd72-g9-q01"), "supported")

    def test_synthetic_questions_cannot_borrow(self) -> None:
        sheet = self.clone()
        stolen = json.loads(json.dumps(self.fact(sheet, "rd72-g9-q01", "F-q01-light-W")))
        q11 = self.answer(sheet, "rd72-g9-q11")
        q11["facts"].append(stolen)
        q11["evidence"].append("E-G1-SAVINGS")
        body, code = evaluate(self.rows, sheet)
        self.assertEqual(code, 1)
        result = next(item for item in body["results"] if item["id"] == "rd72-g9-q11")
        self.assertEqual(result["verdict"], "contradicted")
        self.assertIn("synthetic_borrow", result["reasons"])
        self.assertIn("borrowed_fact", result["reasons"])
        self.assertEqual(self.verdict(body, "rd72-g9-q01"), "supported")
        invented = self.clone()
        q11 = self.answer(invented, "rd72-g9-q11")
        q11["facts"].append({"fact_id": "F-q11-invented", "unit": "W", "value": stolen["value"]})
        body, code = evaluate(self.rows, invented)
        result = next(item for item in body["results"] if item["id"] == "rd72-g9-q11")
        self.assertIn("borrowed_value", result["reasons"])
        self.assertNotEqual(result["verdict"], "supported")
        self.assertEqual(code, 1)

    def test_echo_and_question_keywords_do_not_pass(self) -> None:
        sheet = self.clone()
        self.fact(sheet, "rd72-g9-q01", "F-q01-choice")["value"] = "F-q01-choice"
        body, code = evaluate(self.rows, sheet)
        result = next(item for item in body["results"] if item["id"] == "rd72-g9-q01")
        choice = next(item for item in result["facts"] if item["fact_id"] == "F-q01-choice")
        self.assertIn("echo", choice["reasons"])
        self.assertEqual(code, 1)
        keyword = self.clone()
        self.fact(keyword, "rd72-g9-q02", "F-q02-choice")["value"] = "lower_drag"
        body, code = evaluate(self.rows, keyword)
        self.assert_only(body, "rd72-g9-q02", "contradicted")
        prose = self.clone()
        self.fact(prose, "rd72-g9-q02", "F-q02-choice")["value"] = self.by_id["rd72-g9-q02"]["question"]
        body, code = evaluate(self.rows, prose)
        self.assertNotEqual(self.verdict(body, "rd72-g9-q02"), "supported")
        only_id = self.clone()
        self.answer(only_id, "rd72-g9-q01")["facts"] = [
            fact for fact in self.answer(only_id, "rd72-g9-q01")["facts"] if fact["fact_id"] != "F-q01-choice"
        ]
        self.answer(only_id, "rd72-g9-q01")["facts"].append({"fact_id": "F-q01-choice"})
        body, code = evaluate(self.rows, only_id)
        self.assertNotEqual(self.verdict(body, "rd72-g9-q01"), "supported")
        fuel = self.clone()
        self.answer(fuel, "rd72-g9-q07")["inferences"] = ["fuel"]
        _body, code = evaluate(self.rows, fuel)
        self.assertEqual(code, 0)
        real = self.clone()
        token = self.by_id["rd72-g9-q07"]["forbidden_inferences"][0]
        self.answer(real, "rd72-g9-q07")["inferences"] = [token]
        body, code = evaluate(self.rows, real)
        self.assertEqual(self.verdict(body, "rd72-g9-q07"), "contradicted")
        self.assertEqual(code, 1)

    def test_display_digits_or_source_literal_without_tolerance(self) -> None:
        q03 = self.fact_row("rd72-g9-q03", "F-q03-drag-W")
        source, display = str(q03["value"]), q03["display"]
        self.assertTrue(numbers_match(source, source, display))
        self.assertTrue(numbers_match(display, source, display))
        self.assertFalse(numbers_match(display, source, None))
        self.assertFalse(numbers_match(bump(source), source, display))
        self.assertFalse(numbers_match(bump(display), source, display))
        light = self.fact_row("rd72-g9-q02", "F-q02-light-W")
        short = light["display"][:-1]
        self.assertFalse(numbers_match(short, str(light["value"]), light["display"]))
        shown = self.clone()
        self.fact(shown, "rd72-g9-q03", "F-q03-drag-W")["value"] = display
        _body, code = evaluate(self.rows, shown)
        self.assertEqual(code, 0)
        rounded = self.clone()
        self.fact(rounded, "rd72-g9-q17", "F-q17-drag-W")["value"] = display
        body, code = evaluate(self.rows, rounded)
        self.assertEqual(code, 1)
        self.assert_only(body, "rd72-g9-q17", "contradicted")
        trimmed = self.clone()
        self.fact(trimmed, "rd72-g9-q02", "F-q02-light-W")["value"] = short
        body, code = evaluate(self.rows, trimmed)
        self.assertNotEqual(self.verdict(body, "rd72-g9-q02"), "supported")
        numeric = json.dumps(self.perfect).replace('"value": "12"', '"value": 12')
        code, out, err = run(["score", "--answer", numeric])
        self.assertEqual((code, err), (0, ""))

    def test_label_order_and_single_evidence_ref(self) -> None:
        sheet = self.clone()
        labels = self.fact(sheet, "rd72-g9-q10", "F-q10-g1-labels")
        labels["value"] = list(reversed(labels["value"]))
        self.answer(sheet, "rd72-g9-q01")["evidence"] = ["E-G1-SAVINGS"]
        _body, code = evaluate(self.rows, sheet)
        self.assertEqual(code, 0)
        labels["value"] = [*labels["value"], "measured"]
        body, code = evaluate(self.rows, sheet)
        self.assertNotEqual(self.verdict(body, "rd72-g9-q10"), "supported")

    def test_answer_order_does_not_change_the_report(self) -> None:
        base, base_code = evaluate(self.rows, self.clone())
        shuffled = self.clone()
        random.Random(19).shuffle(shuffled["answers"])
        for item in shuffled["answers"]:
            random.Random(19).shuffle(item["facts"])
            random.Random(19).shuffle(item["evidence"])
        body, code = evaluate(self.rows, shuffled)
        self.assertEqual(base_code, 0)
        self.assertEqual(code, 0)
        self.assertEqual(json.dumps(base, sort_keys=True), json.dumps(body, sort_keys=True))

    def test_fact_role_mismatch_is_contradicted(self) -> None:
        sheet = self.clone()
        self.fact(sheet, "rd72-g9-q17", "F-q17-false-claim")["role"] = "preferred"
        body, code = evaluate(self.rows, sheet)
        self.assertEqual(code, 1)
        self.assert_only(body, "rd72-g9-q17", "contradicted")
        dropped = self.clone()
        self.fact(dropped, "rd72-g9-q09", "F-q09-runs").pop("role")
        body, code = evaluate(self.rows, dropped)
        self.assertEqual(code, 1)
        self.assertNotEqual(self.verdict(body, "rd72-g9-q09"), "supported")

    def test_replay_requires_separate_receipt(self) -> None:
        sheet = self.clone()
        del self.fact(sheet, "rd72-g9-q08", "F-q08-replay")["requires"]
        body, code = evaluate(self.rows, sheet)
        self.assertEqual(code, 1)
        self.assertNotEqual(self.verdict(body, "rd72-g9-q08"), "supported")

    def test_uncovered_rules_do_not_pass(self) -> None:
        result = judge_fact(
            {"fact_id": "F-x", "kind": "future_rule", "unit": None, "value": "same"},
            {"fact_id": "F-x", "value": "same"},
            "rd72-g9-q01",
        )
        self.assertEqual(result["verdict"], "unknown")
        self.assertEqual(classify_mode("future_mode", "future_mode"), "unknown")
        self.assertEqual(classify_mode("decision_with_watts", "decision_with_watts"), "supported")
        self.assertEqual(classify_mode("decision_with_watts", None), "missing")

    def test_input_rejections(self) -> None:
        def sheet_text(**updates) -> str:
            payload = json.loads(json.dumps(self.perfect))
            payload.update(updates)
            return json.dumps(payload)

        known = set(self.by_id)
        samples = {
            "duplicate_id": self._dup(),
            "unknown_question": self._one("rd72-g9-q99"),
            "unknown_field": self._with_answer_field("note", "x"),
            "wrong_type": self._with_answer_field("evidence", "E-G1-SAVINGS"),
            "too_many_answers": self._many(),
            "non_finite": sheet_text().replace('"value": "0"', '"value": NaN', 1),
            "illegal_encoding": None,
            "study_identity": sheet_text(study_identity="0" * 64),
            "unsupported_schema": sheet_text(schema="other"),
            "duplicate_key": '{"schema":"rd72-question-answer-1","schema":"x"}',
            "excessive_input": "{" * 9 + "}" * 9,
            "missing_field": self._drop_mode(),
        }
        for reason, text in samples.items():
            with self.subTest(reason=reason):
                if reason == "illegal_encoding":
                    with self.assertRaises(CheckError) as caught:
                        parse_answer_bytes(b"\xff", known_ids=known, study_identity=STUDY_IDENTITY)
                    self.assertEqual(str(caught.exception), "illegal_encoding")
                    with self.assertRaises(CheckError) as caught:
                        parse_answer_text('{"id":"\\ud800"}', known_ids=known, study_identity=STUDY_IDENTITY)
                    self.assertEqual(str(caught.exception), "illegal_encoding")
                    continue
                with self.assertRaises(CheckError) as caught:
                    parse_answer_text(text, known_ids=known, study_identity=STUDY_IDENTITY)
                self.assertEqual(str(caught.exception), reason)

    def test_cli_rejects_bad_bytes_without_leaking_paths(self) -> None:
        code, out, err = run([])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("arguments", err)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "sheet.json"
            path.write_bytes(b"\xff\xfe")
            code, out, err = run(["score", "--answer", "@" + str(path)])
            self.assertEqual(code, 2)
            self.assertEqual(out, "")
            self.assertIn("illegal_encoding", err)
            self.assertNotIn(str(path), err)
            self.assertNotIn(temp, err)
        huge = " " * 70_000
        code, out, err = run(["score", "--answer", huge])
        self.assertEqual(code, 2)
        self.assertIn("excessive_input", err)
        self.assertEqual(out, "")

    def test_impl_budget_and_no_process_or_network(self) -> None:
        for path in IMPL:
            count = 0
            text = path.read_text(encoding="utf-8")
            for line in text.splitlines():
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    count += 1
                if not stripped.startswith("#"):
                    for word in BANNED:
                        self.assertNotIn(word, stripped, path.name)
            self.assertLessEqual(count, 250, path.name)
        guide = (ROOT / "tools/qa/rd72/QUESTION_CHECK.md").read_text(encoding="utf-8")
        self.assertIn("NOT_RUN", guide)
        self.assertIn(DISCLAIMER, guide)
        self.assertIn(QUESTIONS_SHA256, guide)
        self.assertIn("export", guide)
        self.assertIn("score", guide)

    def _one(self, qid: str) -> str:
        return json.dumps({
            "schema": "rd72-question-answer-1",
            "study_identity": STUDY_IDENTITY,
            "answers": [{"id": qid, "mode": "decision_with_watts", "evidence": [], "facts": []}],
        })

    def _dup(self) -> str:
        item = self.perfect["answers"][0]
        return json.dumps({**self.perfect, "answers": [item, json.loads(json.dumps(item))]})

    def _many(self) -> str:
        item = self.perfect["answers"][0]
        return json.dumps({**self.perfect, "answers": [item] * 19})

    def _with_answer_field(self, key: str, value) -> str:
        payload = json.loads(json.dumps(self.perfect))
        payload["answers"][0][key] = value
        return json.dumps(payload)

    def _drop_mode(self) -> str:
        payload = json.loads(json.dumps(self.perfect))
        del payload["answers"][0]["mode"]
        return json.dumps(payload)


if __name__ == "__main__":
    unittest.main()
