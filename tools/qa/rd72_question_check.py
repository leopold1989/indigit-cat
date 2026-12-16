"""Export #130 question cards and score structured answer sheets."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from tools.qa.rd72_question_facts import (
    QUESTIONS_SHA256,
    STUDY_IDENTITY,
    classify_mode,
    export_document,
    judge_fact,
    load_questions,
    numeric_tokens,
)
from tools.qa.rd72_question_input import MAX_ANSWER_BYTES, CheckError, Lit, parse_answer_bytes, read_bounded

RESULT_NOTE = "Structured fact check against the fixed question set. Not a model score."


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CheckError("arguments")


def rollup(parts: list[str]) -> str:
    if "contradicted" in parts:
        return "contradicted"
    if "unknown" in parts:
        return "unknown"
    if "missing" in parts:
        return "missing"
    if parts and all(part == "supported" for part in parts):
        return "supported"
    return "unknown"


def _indexes(rows: list[dict]) -> tuple[dict[str, str], dict[str, set[Decimal]]]:
    owners: dict[str, str] = {}
    numbers: dict[str, set[Decimal]] = {}
    for row in rows:
        bucket: set[Decimal] = set()
        for fact in row["required_facts"]:
            owners[fact["fact_id"]] = row["id"]
            bucket |= numeric_tokens(fact)
        numbers[row["id"]] = bucket
    return owners, numbers


def _evidence(row: dict, cited_ids: list[str]) -> tuple[dict, str | None]:
    allowed = {ref["ref_id"] for ref in row["evidence_refs"]}
    cited = sorted(ref for ref in cited_ids if ref in allowed)
    foreign = sorted(ref for ref in cited_ids if ref not in allowed)
    if foreign:
        return {"cited": cited, "foreign": foreign, "verdict": "contradicted"}, "foreign_evidence"
    if not cited:
        return {"cited": [], "foreign": [], "verdict": "missing"}, "missing_evidence"
    return {"cited": cited, "foreign": [], "verdict": "supported"}, None


def _forbidden(row: dict, answer: dict, required: dict[str, dict]) -> tuple[dict, str | None]:
    banned = set(row["forbidden_inferences"])
    asserted = {token for token in answer["inferences"] if token in banned}
    for fact in answer["facts"]:
        value = fact.get("value")
        owner = required.get(fact["fact_id"])
        if isinstance(value, str) and not isinstance(value, Lit) and value in banned:
            if owner is None or owner.get("value") != value:
                asserted.add(value)
    if not asserted:
        return {"asserted": [], "verdict": "supported"}, None
    return {"asserted": sorted(asserted), "verdict": "contradicted"}, "forbidden_inference"


def _extras(
    answer: dict,
    required: dict[str, dict],
    qid: str,
    owners: dict[str, str],
    allowed: set[Decimal],
    foreign: set[Decimal],
) -> tuple[list[dict], list[str], list[str]]:
    extras: list[dict] = []
    reasons: list[str] = []
    borrowed: list[str] = []
    for fact in answer["facts"]:
        fact_id = fact["fact_id"]
        if fact_id in required:
            if (numeric_tokens(fact) - allowed) & foreign:
                borrowed.append(fact_id)
                reasons.append("borrowed_value")
            continue
        if owners.get(fact_id) not in (None, qid):
            reason = "borrowed_fact"
        elif numeric_tokens(fact) & foreign:
            reason = "borrowed_value"
        else:
            reason = "fact_not_in_question"
        extras.append({"fact_id": fact_id, "reasons": [reason], "verdict": "contradicted"})
        reasons.append(reason)
    extras.sort(key=lambda item: item["fact_id"])
    return extras, reasons, borrowed


def score_question(
    row: dict,
    answer: dict | None,
    owners: dict[str, str],
    numbers: dict[str, set[Decimal]],
) -> dict:
    qid = row["id"]
    required = {fact["fact_id"]: fact for fact in row["required_facts"]}
    reasons: list[str] = []
    if answer is None:
        mode = {"expected": row["answer_mode"], "got": None, "verdict": "missing"}
        facts = [judge_fact(fact, None, qid) for fact in row["required_facts"]]
        evidence = {"cited": [], "foreign": [], "verdict": "missing"}
        forbidden = {"asserted": [], "verdict": "supported"}
        reasons.append("unanswered")
    else:
        mode_verdict = classify_mode(row["answer_mode"], answer["mode"])
        mode = {"expected": row["answer_mode"], "got": answer["mode"], "verdict": mode_verdict}
        if mode_verdict != "supported":
            reasons.append("mode_mismatch" if mode_verdict == "contradicted" else "uncovered_mode")
        submitted = {fact["fact_id"]: fact for fact in answer["facts"]}
        facts = [judge_fact(fact, submitted.get(fact["fact_id"]), qid) for fact in row["required_facts"]]
        allowed = numbers[qid]
        foreign_nums = set().union(*numbers.values()) - allowed
        extras, extra_reasons, borrowed_ids = _extras(answer, required, qid, owners, allowed, foreign_nums)
        for fact in facts:
            if fact["fact_id"] in borrowed_ids and fact["verdict"] != "unknown":
                fact["verdict"] = "contradicted"
                if "borrowed_value" not in fact["reasons"]:
                    fact["reasons"] = [*fact["reasons"], "borrowed_value"]
        facts.extend(extras)
        reasons.extend(extra_reasons)
        evidence, evidence_reason = _evidence(row, answer["evidence"])
        if evidence_reason:
            reasons.append(evidence_reason)
        forbidden, forbidden_reason = _forbidden(row, answer, required)
        if forbidden_reason:
            reasons.append(forbidden_reason)
        if row.get("subset") == "synthetic_missing_evidence" and (
            {"borrowed_fact", "borrowed_value", "foreign_evidence"} & set(reasons)
        ):
            reasons.append("synthetic_borrow")
    parts = [mode["verdict"], evidence["verdict"], forbidden["verdict"]]
    parts.extend(fact["verdict"] for fact in facts)
    return {
        "answer_mode": mode,
        "evidence": evidence,
        "facts": facts,
        "forbidden": forbidden,
        "id": qid,
        "reasons": sorted(set(reasons)),
        "verdict": rollup(parts),
    }


def evaluate(rows: list[dict], sheet: dict) -> tuple[dict, int]:
    owners, numbers = _indexes(rows)
    by_id = {answer["id"]: answer for answer in sheet["answers"]}
    results = [score_question(row, by_id.get(row["id"]), owners, numbers) for row in rows]
    counts = {
        "contradicted": sum(item["verdict"] == "contradicted" for item in results),
        "missing": sum(item["verdict"] == "missing" for item in results),
        "questions": len(results),
        "supported": sum(item["verdict"] == "supported" for item in results),
        "unknown": sum(item["verdict"] == "unknown" for item in results),
    }
    payload = {
        "counts": counts,
        "model_scoring": "NOT_RUN",
        "note": RESULT_NOTE,
        "questions_sha256": QUESTIONS_SHA256,
        "results": results,
        "schema": "rd72-question-check-result-1",
        "scientific_validation": "unvalidated",
        "study_identity": STUDY_IDENTITY,
    }
    passed = counts["supported"] == counts["questions"] and counts["questions"] > 0
    return payload, 0 if passed else 1


def _emit(payload: dict) -> None:
    print(json.dumps(payload, allow_nan=False, ensure_ascii=True, separators=(",", ":"), sort_keys=True))


def _fail(reason: str) -> int:
    print(json.dumps({"error": {"code": "input", "reason": reason}}, sort_keys=True), file=sys.stderr)
    return 2


def _answer_bytes(spec: str) -> bytes:
    if spec.startswith("@") and len(spec) > 1:
        return read_bounded(Path(spec[1:]), MAX_ANSWER_BYTES)
    blob = spec.encode("utf-8")
    if len(blob) > MAX_ANSWER_BYTES:
        raise CheckError("excessive_input")
    return blob


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="python -B -m tools.qa.rd72_question_check")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("export")
    score = commands.add_parser("score")
    score.add_argument("--answer", required=True)
    try:
        args = parser.parse_args(argv)
        rows = load_questions()
        if args.command == "export":
            _emit(export_document(rows))
            return 0
        sheet = parse_answer_bytes(
            _answer_bytes(args.answer),
            known_ids={row["id"] for row in rows},
            study_identity=STUDY_IDENTITY,
        )
        payload, code = evaluate(rows, sheet)
    except CheckError as error:
        return _fail(str(error))
    _emit(payload)
    return code


if __name__ == "__main__":
    sys.exit(main())
