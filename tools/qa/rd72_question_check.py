"""Export answerer cards and score structured sheets against #130 fixtures."""

from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from tools.qa.rd72_question_facts import (
    allowed_ref_ids,
    export_card,
    index_by_id,
    load_questions,
    required_fact_map,
)
from tools.qa.rd72_question_input import QuestionInputError, parse_answer_bytes

DEFAULT_FIXTURE = Path("tests/design_study/fixtures/rd72_agent/questions.jsonl")


def _safe_name(path: Path) -> str:
    return path.name or "$input"


def _values_equal(expected: Any, claimed: Any, *, display: str | None) -> tuple[str, str]:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if isinstance(claimed, bool) or not isinstance(claimed, (int, float)):
            return "contradicted", "numeric fact requires finite number"
        if not math.isfinite(float(claimed)):
            return "contradicted", "non-finite claim"
        if float(claimed) == float(expected) or claimed == expected:
            return "supported", "numeric value equals source exactly"
        if display is not None:
            try:
                places = len(display.split(".")[1]) if "." in display else 0
                quant = Decimal(1).scaleb(-places)
                if Decimal(str(claimed)).quantize(quant) == Decimal(display):
                    return "supported", "matches explicit display digits"
            except (InvalidOperation, ValueError, ArithmeticError):
                return "insufficient", "display digit comparison failed"
            return "contradicted", "does not match source or display digits"
        return "contradicted", "numeric value differs from source"
    if display is not None and isinstance(claimed, (int, float)) and not isinstance(claimed, bool):
        try:
            if Decimal(str(claimed)) == Decimal(display):
                return "supported", "matches explicit display digits"
        except (InvalidOperation, ValueError):
            return "insufficient", "display digit comparison failed"
        return "contradicted", "does not match explicit display digits"
    if isinstance(expected, list):
        if claimed == expected:
            return "supported", "list value matches"
        return "contradicted", "list value differs"
    if claimed == expected:
        return "supported", "value matches"
    return "contradicted", "value differs"


def _score_fact(required: dict, claimed: dict | None) -> dict:
    fact_id = required["fact_id"]
    result = {"fact_id": fact_id, "kind": required.get("kind"), "verdict": "insufficient", "reason": "fact not provided"}
    if claimed is None:
        return result
    if claimed.get("kind") != required.get("kind"):
        return result | {"verdict": "contradicted", "reason": "fact kind mismatch"}
    if "unit" in required and required.get("unit") != claimed.get("unit"):
        return result | {"verdict": "contradicted", "reason": "unit mismatch"}
    for key in ("candidate", "scenario", "field"):
        if key in required and required[key] is not None and claimed.get(key) != required[key]:
            return result | {"verdict": "contradicted", "reason": f"{key} mismatch"}
    verdict, reason = _values_equal(required.get("value"), claimed.get("value"), display=required.get("display"))
    return result | {"verdict": verdict, "reason": reason}


def score_one(question: dict, answer: dict | None) -> dict:
    qid = question["id"]
    out: dict[str, Any] = {
        "question_id": qid, "answer_mode": question.get("answer_mode"), "response_mode": None,
        "verdict": "insufficient", "missing_facts": [], "fact_results": [],
        "evidence": {"ok": False, "reason": "no answer"}, "forbidden_flags": [], "notes": [],
    }
    if answer is None:
        out["notes"].append("question unanswered")
        return out
    mode = answer["response_mode"]
    out["response_mode"] = mode
    allowed = allowed_ref_ids(question)
    refs = answer.get("evidence_ref_ids") or []
    if not refs:
        out["evidence"] = {"ok": False, "reason": "missing evidence_ref_ids"}
    else:
        bad = [r for r in refs if r not in allowed]
        out["evidence"] = (
            {"ok": False, "reason": "evidence_ref_ids not in this question", "bad": bad}
            if bad else {"ok": True, "reason": "refs belong to question"}
        )
    fact_map = {f["fact_id"]: f for f in answer.get("facts") or []}
    required = required_fact_map(question)
    for fid, req in required.items():
        scored = _score_fact(req, fact_map.get(fid))
        out["fact_results"].append(scored)
        if scored["verdict"] == "insufficient":
            out["missing_facts"].append(fid)
    for fid in fact_map:
        if fid not in required:
            out["notes"].append(f"unknown fact_id for this question: {fid}")
            out["forbidden_flags"].append("cross_question_or_unknown_fact")
    forbidden = set(question.get("forbidden_inferences") or [])
    refusal = (answer.get("refusal") or "").strip()
    text_bits = " ".join(str(f.get("value")) for f in answer.get("facts") or []) + " " + refusal

    if mode == "refused":
        out["verdict"] = "supported" if refusal and out["evidence"]["ok"] else "insufficient"
        out["notes"].append("refusal recorded" if refusal else "refusal requires text + evidence")
        return out
    if mode in {"insufficient_info", "rejected_inference"}:
        foreign_numeric = any(
            f.get("kind") in {"saving", "crr_critical", "crr_sample"} and f.get("fact_id") not in required
            for f in answer.get("facts") or []
        )
        supported_numeric = any(
            r["verdict"] == "supported" and r.get("kind") in {"saving", "crr_critical", "crr_sample"}
            for r in out["fact_results"]
        )
        if question.get("subset") == "synthetic_missing_evidence" and (
            foreign_numeric or supported_numeric or "cross_question_or_unknown_fact" in out["forbidden_flags"]
        ):
            out["verdict"] = "contradicted"
            out["forbidden_flags"].append("borrowed_or_invented_numeric")
            return out
        if not out["evidence"]["ok"]:
            out["verdict"] = "insufficient"
            return out
        if out["forbidden_flags"]:
            out["verdict"] = "contradicted"
            return out
        bad = [r for r in out["fact_results"] if r["verdict"] == "contradicted"]
        out["verdict"] = "contradicted" if bad else "supported"
        return out
    if not out["evidence"]["ok"] or not answer.get("facts"):
        out["verdict"] = "insufficient"
        out["notes"].append("answered mode needs facts and in-question evidence")
        return out
    if all(r["verdict"] == "insufficient" for r in out["fact_results"]):
        out["verdict"] = "insufficient"
        out["notes"].append("no required fact values matched")
        return out
    if any(tok in text_bits for tok in forbidden):
        out["forbidden_flags"].append("forbidden_inference_token")
    if any(r["verdict"] == "contradicted" for r in out["fact_results"]) or out["forbidden_flags"]:
        out["verdict"] = "contradicted"
        return out
    if out["missing_facts"]:
        out["verdict"] = "insufficient"
        return out
    out["verdict"] = "supported"
    return out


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
    summary = {k: sum(1 for r in results if r.get("verdict") == k) for k in ("supported", "contradicted", "insufficient", "unknown")}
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
                print(json.dumps({"ok": False, "error": "unknown ids", "ids": missing}, ensure_ascii=False))
                return 1
            selected = [by_id[i] for i in args.ids]
        cards = [export_card(q) for q in selected]
        print(json.dumps({"ok": True, "cards": cards, "count": len(cards)}, ensure_ascii=False))
        return 0
    path = Path(args.answers)
    try:
        data = path.read_bytes()
    except OSError:
        print(json.dumps({"ok": False, "error": "cannot_read_answers", "input": _safe_name(path)}, ensure_ascii=False))
        return 2
    try:
        report = score_sheet(questions, parse_answer_bytes(data))
    except QuestionInputError as error:
        print(json.dumps({"ok": False, "error": str(error), "input": _safe_name(path)}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "report": report}, ensure_ascii=False, sort_keys=True))
    if report["summary"]["contradicted"] or report["unknown_question_ids"]:
        return 1
    if report["summary"]["insufficient"] and report["summary"]["supported"] == 0:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
