"""Export answerer cards and score structured sheets against the fixed #130 set."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.qa.rd72_question_facts import (
    FIXED_FIXTURE_SHA256,
    export_card,
    index_by_id,
    load_questions,
)
from tools.qa.rd72_question_input import MAX_BYTES, QuestionInputError, parse_answer_bytes, read_bounded
from tools.qa.rd72_question_score import score_one

DEFAULT_FIXTURE = Path("tests/design_study/fixtures/rd72_agent/questions.jsonl")


def score_sheet(questions: list[dict], sheet: dict) -> dict:
    by_id = index_by_id(questions)
    answers = {item["question_id"]: item for item in sheet["answers"]}
    results = []
    unknown = 0
    for qid, answer in answers.items():
        if qid not in by_id:
            unknown += 1
            results.append({
                "question_id": None,
                "verdict": "unknown",
                "notes": ["question not in fixed set"],
            })
            continue
        results.append(score_one(by_id[qid], answer))
    for question in questions:
        if question["id"] not in answers:
            results.append(score_one(question, None))
    results.sort(key=lambda row: (row.get("question_id") is None, row.get("question_id") or ""))
    summary = {
        name: sum(1 for row in results if row.get("verdict") == name)
        for name in ("supported", "contradicted", "insufficient", "unknown")
    }
    if unknown and summary["unknown"] < unknown:
        summary["unknown"] = unknown
    complete = (
        summary["supported"] == len(questions)
        and summary["contradicted"] == 0
        and summary["insufficient"] == 0
        and summary["unknown"] == 0
    )
    if summary["unknown"]:
        submission = "unknown"
    elif summary["contradicted"]:
        submission = "contradicted"
    elif complete:
        submission = "complete"
    elif summary["supported"] == 0:
        submission = "insufficient"
    else:
        submission = "partial"
    return {
        "schema": "rd72-question-score-1",
        "fixture_questions": len(questions),
        "answers_submitted": len(answers),
        "unknown_question_count": summary["unknown"],
        "summary": summary,
        "submission": submission,
        "complete": complete,
        "results": results,
        "model_score_claim": "NOT_RUN",
        "notice": "Synthetic self-check sheets are not real model scores.",
    }


def _emit(payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    try:
        text.encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(payload, ensure_ascii=True, sort_keys=True)
    print(text)


def _fail(error: str, code: int) -> int:
    _emit({"ok": False, "error": error})
    return code


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        _emit({
            "ok": False,
            "error": "invalid_arguments",
            "hint": "Run python -B -m tools.qa.rd72_question_check --help; "
                    "use export-cards [--ids ID ...] or check --answers FILE.",
        })
        self.exit(2)


def _exit_code(report: dict) -> int:
    summary = report["summary"]
    if summary["contradicted"] or summary["unknown"]:
        return 1
    if report["complete"]:
        return 0
    if summary["supported"] == 0:
        return 3
    return 1


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except QuestionInputError as error:
        return _fail(str(error), 1)
    except RecursionError:
        return _fail("answer structure too deep", 1)
    except OverflowError:
        return _fail("number out of range", 1)


def _main(argv: list[str] | None) -> int:
    parser = _ArgumentParser(description="RD72 question card export / answer check")
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    sub = parser.add_subparsers(dest="cmd", required=True)
    export_p = sub.add_parser("export-cards")
    export_p.add_argument("--ids", nargs="*")
    check_p = sub.add_parser("check")
    check_p.add_argument("--answers", required=True)
    args = parser.parse_args(argv)
    try:
        questions = load_questions(Path(args.fixture))
    except QuestionInputError as error:
        return _fail(str(error), 2)
    if args.cmd == "export-cards":
        selected = questions
        if args.ids:
            by_id = index_by_id(questions)
            missing = [item for item in args.ids if item not in by_id]
            if missing:
                return _fail("unknown_id", 1)
            selected = [by_id[item] for item in args.ids]
        cards = [export_card(question) for question in selected]
        _emit({"ok": True, "cards": cards, "count": len(cards)})
        return 0
    try:
        data = read_bounded(Path(args.answers), MAX_BYTES)
    except QuestionInputError as error:
        code = 2 if str(error) == "cannot_read_input" else 1
        return _fail(str(error), code)
    try:
        report = score_sheet(questions, parse_answer_bytes(data))
    except QuestionInputError as error:
        return _fail(str(error), 1)
    report["fixture_sha256"] = FIXED_FIXTURE_SHA256
    report["fixed_set"] = True
    code = _exit_code(report)
    _emit({"ok": code == 0, "report": report})
    return code


if __name__ == "__main__":
    sys.exit(main())
