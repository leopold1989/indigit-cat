"""Map neutral slot tokens or public locators to required fact_id metadata only."""

from __future__ import annotations

import re
from typing import Any

from tools.qa.rd72_question_facts import required_fact_map

# ASCII only: slot-1 … slot-N with no leading zeros; digit run bounded.
SLOT_RE = re.compile(r"^slot-([1-9]\d{0,5})$")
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


def _require_slot_index(token: object, *, question_id: str) -> int:
    """Validate an explicit slot token; never fall back to semantic locators."""
    if type(token) is not str:
        raise SubmissionMapError(f"{question_id}: invalid or unknown slot")
    index = slot_index(token)
    if index is None:
        raise SubmissionMapError(f"{question_id}: invalid or unknown slot")
    return index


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


def _resolve_explicit_fact_id(
    question: dict,
    fid: object,
    required: list[dict],
    *,
    question_id: str,
) -> str:
    """Resolve a present fact_id key. Never repairs it or falls back to kind."""
    if type(fid) is not str or fid == "":
        raise SubmissionMapError(f"{question_id}: invalid or unknown fact_id")
    if fid.startswith("slot-"):
        # Answer-schema slot tokens: same strict rules; never semantic fallback.
        index = _require_slot_index(fid, question_id=question_id)
        if index > len(required):
            raise SubmissionMapError(f"{question_id}: slot out of range")
        return required[index - 1]["fact_id"]
    by_id = required_fact_map(question)
    if fid in by_id:
        return fid
    raise SubmissionMapError(f"{question_id}: unmapped fact_id")


def resolve_fact_id(question: dict, claimed: dict, *, question_id: str) -> str:
    """Resolve one claimed fact to a bank fact_id. Does not copy values from the bank."""
    if not isinstance(claimed, dict):
        raise SubmissionMapError(f"{question_id}: fact must be an object")
    required = _required_list(question)
    # Presence is raw key existence. Null, "", false, 0, and containers still count.
    has_slot = "slot" in claimed
    has_fact_id = "fact_id" in claimed
    if has_slot and has_fact_id:
        raise SubmissionMapError(f"{question_id}: mixed slot and fact_id")

    if has_slot:
        index = _require_slot_index(claimed.get("slot"), question_id=question_id)
        if index > len(required):
            raise SubmissionMapError(f"{question_id}: slot out of range")
        return required[index - 1]["fact_id"]

    if has_fact_id:
        return _resolve_explicit_fact_id(
            question, claimed.get("fact_id"), required, question_id=question_id,
        )

    # Semantic locator only when both slot and fact_id keys are completely absent.
    if "kind" not in claimed or type(claimed.get("kind")) is not str:
        raise SubmissionMapError(f"{question_id}: unmapped fact (need slot or kind)")
    hits = [row for row in required if _matches_locator(row, claimed)]
    if not hits:
        raise SubmissionMapError(f"{question_id}: unmapped locator kind={claimed.get('kind')}")
    if len(hits) > 1:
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
    seen_fact_ids: set[str] = set()
    facts_out = []
    for fact in facts_in:
        if isinstance(fact, dict):
            token = fact.get("slot")
            if token is None and isinstance(fact.get("fact_id"), str):
                token = fact.get("fact_id")
            if isinstance(token, str) and slot_index(token) is not None:
                if token in seen_slots:
                    raise SubmissionMapError(f"{qid}: duplicate slot")
                seen_slots.add(token)
        converted = convert_fact(question, fact, question_id=qid)
        mapped = converted.get("fact_id")
        if isinstance(mapped, str):
            if mapped in seen_fact_ids:
                raise SubmissionMapError(f"{qid}: duplicate fact mapping")
            seen_fact_ids.add(mapped)
        facts_out.append(converted)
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
