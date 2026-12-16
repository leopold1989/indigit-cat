"""Load #130 question fixtures and export answerer-safe cards."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from tools.qa.rd72_question_input import QuestionInputError

MAX_FIXTURE_BYTES = 512_000
EXPECTED_FIXTURE_SHA256 = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"
_LEAK_RE = re.compile(
    r"(?i)(\b12/12\b|\bremaining\s*0\b|\breproduced\b|\bnot_checked\b|"
    r"\b81\.|\b85\.|\b98\.|\blighter\b|\blower_drag\b|ΔP|saving)"
)


def read_bounded_bytes(path: Path, *, limit: int = MAX_FIXTURE_BYTES) -> bytes:
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError as error:
        raise QuestionInputError("cannot read question fixture") from error
    if len(data) > limit:
        raise QuestionInputError("question fixture exceeds byte budget")
    return data


def load_questions(path: Path, *, expect_sha256: str | None = EXPECTED_FIXTURE_SHA256) -> list[dict]:
    import hashlib

    data = read_bounded_bytes(path)
    digest = hashlib.sha256(data).hexdigest()
    if expect_sha256 is not None and digest != expect_sha256:
        raise QuestionInputError("fixture SHA-256 is not the fixed #130 set")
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


def _safe_note(ref: dict) -> str | None:
    note = ref.get("note")
    if not isinstance(note, str) or not note.strip():
        return None
    if _LEAK_RE.search(note):
        return None
    # Keep only short locator-ish notes without numeric answers.
    text = note.strip()
    if len(text) > 120:
        text = text[:120]
    return text


def export_card(question: dict) -> dict[str, Any]:
    """Export answerer-facing card: no answers, polarity, facts, or scoring leaks."""
    refs = []
    for ref in question.get("evidence_refs") or []:
        if not isinstance(ref, dict):
            continue
        entry: dict[str, Any] = {"ref_id": ref.get("ref_id"), "kind": ref.get("kind")}
        if ref.get("kind") == "fixture_commit" and isinstance(ref.get("commit"), str):
            entry["commit"] = ref["commit"]
        if ref.get("kind") == "fixture_commit" and isinstance(ref.get("path"), str):
            entry["path"] = ref["path"]
        if ref.get("kind") == "issue_comment" and isinstance(ref.get("locator"), str):
            entry["locator"] = ref["locator"]
        note = _safe_note(ref)
        if note:
            entry["note"] = note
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
