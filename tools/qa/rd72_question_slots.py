"""Map neutral slot tokens or public locators to required fact_id metadata only."""

from __future__ import annotations

import re
from typing import Any

from tools.qa.rd72_question_facts import required_fact_map

SLOT_RE = re.compile(r"^slot-([1-9]\d*)$")
# Attributes used to locate a required fact. Never match on answer values.
LOCATOR_KEYS = ("kind", "candidate", "scenario", "field", "speed_label", "role")
ANSWER_VALUE_KEYS = frozenset({"value", "display", "low", "high", "relation"})


class SubmissionMapError(ValueError):
    """Locatable conversion failure; message has question/slot context only."""


def slot_index(token: str) -> int | None:
    if type(token) is not str:
        return None
    match = SLOT_RE.fullmatch(token)
    if not match:
        return None
    return int(match.group(1))


def _required_list(question: dict) -> list[dict]:
    rows = []
    for fact in question.get("required_facts") or []:
        if isinstance(fact, dict) and isinstance(fact.get("fact_id"), str):
            rows.append(fact)
    return rows


def _locator_key(fact: dict) -> tuple[tuple[str, Any], ...]:
    items = []
    for key in LOCATOR_KEYS:
        if key in fact and fact.get(key) is not None:
            items.append((key, fact.get(key)))
    return tuple(items)


def _matches_locator(required: dict, claimed: dict) -> bool:
    if claimed.get("kind") != required.get("kind"):
        return False
    for key in LOCATOR_KEYS:
        if key == "kind":
            continue
        if key not in required or required.get(key) is None:
            continue
        if claimed.get(key) != required.get(key):
            return False
    return True


def resolve_fact_id(question: dict, claimed: dict, *, question_id: str) -> str:
    """Resolve one claimed fact to a bank fact_id. Does not copy values from the bank."""
    if not isinstance(claimed, dict):
        raise SubmissionMapError(f"{question_id}: fact must be an object")
    token = claimed.get("slot")
    if token is None:
        token = claimed.get("fact_id")
    index = slot_index(token) if isinstance(token, str) else None
    required = _required_list(question)
    if index is not None:
        if index > len(required):
            raise SubmissionMapError(f"{question_id} {token}: out of range")
        return required[index - 1]["fact_id"]
    if isinstance(claimed.get("fact_id"), str) and claimed["fact_id"]:
        # Non-slot id: identity pass-through only when it exists on this question.
        by_id = required_fact_map(question)
        if claimed["fact_id"] in by_id:
            return claimed["fact_id"]
        raise SubmissionMapError(f"{question_id}: unmapped fact_id")
    if "kind" not in claimed or type(claimed.get("kind")) is not str:
        raise SubmissionMapError(f"{question_id}: unmapped fact (need slot or kind)")
    hits = [row for row in required if _matches_locator(row, claimed)]
    if not hits:
        raise SubmissionMapError(f"{question_id}: unmapped locator kind={claimed.get('kind')}")
    if len(hits) > 1:
        # Prefer a stricter match when the claim carries distinguishing attrs.
        strict = []
        claim_key = _locator_key(claimed)
        for row in hits:
            row_key = _locator_key(row)
            if claim_key and claim_key == row_key:
                strict.append(row)
        if len(strict) == 1:
            return strict[0]["fact_id"]
        raise SubmissionMapError(
            f"{question_id}: ambiguous locator kind={claimed.get('kind')}"
        )
    return hits[0]["fact_id"]


def convert_fact(question: dict, claimed: dict, *, question_id: str) -> dict:
    fact_id = resolve_fact_id(question, claimed, question_id=question_id)
    out = {key: value for key, value in claimed.items() if key != "slot"}
    out["fact_id"] = fact_id
    # Strip accidental bank answer fields if a caller included them under other names.
    for key in ANSWER_VALUE_KEYS:
        if key in claimed:
            out[key] = claimed[key]
    return out


def convert_answer(question: dict, answer: dict) -> dict:
    qid = answer.get("question_id")
    if type(qid) is not str or not qid:
        raise SubmissionMapError("missing question_id")
    if question is None:
        raise SubmissionMapError(f"{qid}: question not in fixed set")
    facts_in = answer.get("facts") or []
    if not isinstance(facts_in, list):
        raise SubmissionMapError(f"{qid}: facts must be a list")
    seen_slots: set[str] = set()
    facts_out = []
    for fact in facts_in:
        if isinstance(fact, dict):
            token = fact.get("slot")
            if token is None and isinstance(fact.get("fact_id"), str):
                token = fact.get("fact_id")
            if isinstance(token, str) and slot_index(token) is not None:
                if token in seen_slots:
                    raise SubmissionMapError(f"{qid} {token}: duplicate slot")
                seen_slots.add(token)
        facts_out.append(convert_fact(question, fact, question_id=qid))
    out = {
        "question_id": qid,
        "response_mode": answer.get("response_mode"),
        "facts": facts_out,
        "evidence_ref_ids": list(answer.get("evidence_ref_ids") or []),
        "refusal": answer.get("refusal"),
    }
    return out


def convert_sheet(questions: list[dict], sheet: dict) -> dict:
    by_id = {
        q["id"]: q
        for q in questions
        if isinstance(q, dict) and isinstance(q.get("id"), str)
    }
    answers_in = sheet.get("answers")
    if not isinstance(answers_in, list) or not answers_in:
        raise SubmissionMapError("invalid answer sheet")
    seen: set[str] = set()
    answers_out = []
    for answer in answers_in:
        if not isinstance(answer, dict):
            raise SubmissionMapError("answer must be an object")
        qid = answer.get("question_id")
        if type(qid) is not str or not qid:
            raise SubmissionMapError("missing question_id")
        if qid in seen:
            raise SubmissionMapError(f"{qid}: duplicate question_id")
        seen.add(qid)
        question = by_id.get(qid)
        if question is None:
            raise SubmissionMapError(f"{qid}: question not in fixed set")
        answers_out.append(convert_answer(question, answer))
    return {"schema": "rd72-question-answer-1", "answers": answers_out}
