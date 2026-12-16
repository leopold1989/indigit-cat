"""Export answerer cards and score structured sheets against #130 fixtures."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.qa.rd72_question_facts import export_card, index_by_id, load_questions
from tools.qa.rd72_question_input import QuestionInputError, parse_answer_bytes
from tools.qa.rd72_question_score import score_one

DEFAULT_FIXTURE = Path("tests/design_study/fixtures/rd72_agent/questions.jsonl")


def _safe_name(path: Path) -> str:
    return path.name or "$input"


def score_sheet(questions: list[dict], sheet: dict) -> dict:
    by_id = index_by_id(questions)
    answers = {a["question_id"]: a for a in sheet["answers"]}
    results = []
    unknown_ids = []
    for qid, answer in answers.items():
        if qid not in by_id:
            unknown_ids.append(qid)
            results.append({"question_id": qid, "verdict": "unknown", "notes": ["question_id not in fixture"]})
            continue
        results.append(score_one(by_id[qid], answer))
    for q in questions:
        if q["id"] not in answers:
            results.append(score_one(q, None))
    results.sort(key=lambda r: (0 if r["question_id"] in by_id else 1, r["question_id"]))
    summary = {
        k: sum(1 for r in results if r.get("verdict") == k)
        for k in ("supported", "contradicted", "insufficient", "unknown")
    }
    return {
        "schema": "rd72-question-score-1",
        "fixture_questions": len(questions),
        "answers_submitted": len(answers),
        "unknown_question_ids": unknown_ids,
        "summary": summary,
        "results": results,
        "model_score_claim": "NOT_RUN",
        "notice": "Synthetic self-check sheets are not real model scores.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RD72 question card export / answer check")
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    sub = parser.add_subparsers(dest="cmd", required=True)
    export_p = sub.add_parser("export-cards")
    export_p.add_argument("--ids", nargs="*")
    check_p = sub.add_parser("check")
    check_p.add_argument("--answers", required=True)
    args = parser.parse_args(argv)
    fixture = Path(args.fixture)
    try:
        questions = load_questions(fixture)
    except QuestionInputError as error:
        print(json.dumps({"ok": False, "error": str(error), "fixture": _safe_name(fixture)}, ensure_ascii=False))
        return 2
    if args.cmd == "export-cards":
        selected = questions
        if args.ids:
            by_id = index_by_id(questions)
            missing = [i for i in args.ids if i not in by_id]
            if missing:
                print(json.dumps({"ok": False, "error": "unknown ids", "count": len(missing)}, ensure_ascii=False))
                return 1
            selected = [by_id[i] for i in args.ids]
        cards = [export_card(q) for q in selected]
        print(json.dumps({"ok": True, "cards": cards, "count": len(cards)}, ensure_ascii=False))
        return 0
    path = Path(args.answers)
    try:
        with path.open("rb") as stream:
            data = stream.read(262_144 + 1)
    except OSError:
        print(json.dumps({"ok": False, "error": "cannot_read_answers", "input": _safe_name(path)}, ensure_ascii=False))
        return 2
    if len(data) > 262_144:
        print(json.dumps({"ok": False, "error": "answer sheet exceeds byte budget", "input": _safe_name(path)}, ensure_ascii=False))
        return 1
    try:
        report = score_sheet(questions, parse_answer_bytes(data))
    except QuestionInputError as error:
        print(json.dumps({"ok": False, "error": str(error), "input": _safe_name(path)}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "report": report}, ensure_ascii=False, sort_keys=True))
    if report["summary"]["contradicted"] or report["unknown_question_ids"]:
        return 1
    if report["summary"]["supported"] == report["fixture_questions"] and report["summary"]["insufficient"] == 0:
        return 0
    if report["summary"]["supported"] == 0:
        return 3
    return 1


if __name__ == "__main__":
    sys.exit(main())
