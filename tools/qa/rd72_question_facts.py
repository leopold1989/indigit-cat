"""Load #130 question fixtures and export answerer-safe cards."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tools.qa.rd72_question_input import QuestionInputError

MAX_FIXTURE_BYTES = 512_000
CARD_REF_KEYS = frozenset({"ref_id", "kind", "note"})


def load_questions(path: Path) -> list[dict]:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise QuestionInputError("cannot read question fixture") from error
    if len(data) > MAX_FIXTURE_BYTES:
        raise QuestionInputError("question fixture exceeds byte budget")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise QuestionInputError("question fixture is not valid UTF-8") from error
    rows: list[dict] = []
    seen: set[str] = set()
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as error:
            raise QuestionInputError(f"fixture line {line_no}: invalid JSON") from error
        if not isinstance(obj, dict) or "id" not in obj:
            raise QuestionInputError(f"fixture line {line_no}: expected question object")
        qid = obj["id"]
        if not isinstance(qid, str) or qid in seen:
            raise QuestionInputError(f"fixture line {line_no}: bad or duplicate id")
        seen.add(qid)
        rows.append(obj)
    if not rows:
        raise QuestionInputError("question fixture is empty")
    return rows


def export_card(question: dict) -> dict[str, Any]:
    """Export answerer-facing card: no answers, polarity, facts, or scoring."""
    refs = []
    for ref in question.get("evidence_refs") or []:
        if not isinstance(ref, dict):
            continue
        entry = {"ref_id": ref.get("ref_id"), "kind": ref.get("kind")}
        note = ref.get("note")
        if isinstance(note, str) and note:
            # Keep locator-free note only; drop commit/path/value payloads from card.
            entry["note"] = note[:240]
        refs.append(entry)
    return {
        "id": question["id"],
        "question": question.get("question"),
        "evidence_refs": refs,
        "notice": (
            "Repository still stores answer fields for offline scoring; "
            "this export is not a blind-test or confidentiality proof."
        ),
    }


def index_by_id(questions: list[dict]) -> dict[str, dict]:
    return {q["id"]: q for q in questions}


def allowed_ref_ids(question: dict) -> set[str]:
    return {
        ref["ref_id"]
        for ref in (question.get("evidence_refs") or [])
        if isinstance(ref, dict) and isinstance(ref.get("ref_id"), str)
    }


def required_fact_map(question: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for fact in question.get("required_facts") or []:
        if isinstance(fact, dict) and isinstance(fact.get("fact_id"), str):
            out[fact["fact_id"]] = fact
    return out
