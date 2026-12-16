"""Load the fixed #130 question set and export locator-only cards."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from tools.qa.rd72_question_input import Num, QuestionInputError, read_bounded

MAX_FIXTURE_BYTES = 512_000
FIXED_FIXTURE_SHA256 = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"
ANSWER_MODE_MAP = {
    "decision_with_watts": "answered",
    "priority_rationale": "answered",
    "scope_boundary": "answered",
    "distinguish_artifacts": "answered",
    "budget_status": "answered",
    "true_tie": "answered",
    "interval_geometry": "answered",
    "reject_wrong_priority": "rejected_inference",
    "reject_label_mix": "rejected_inference",
    "reject_mixed_speed": "rejected_inference",
    "reject_false_decision": "rejected_inference",
    "insufficient_info": "insufficient_info",
    "insufficient_uncertainty": "insufficient_info",
}
KNOWN_KINDS = frozenset({
    "choice", "saving", "speed_label", "crr_critical", "crr_sample", "interval",
    "interval_relation", "policy", "quantity_name", "not_supported", "label",
    "label_set", "forbidden_label", "index_field", "sha256", "replay_status",
    "count", "sufficiency", "missing_artifact", "status",
})
NUMERIC_KINDS = frozenset({"saving", "crr_critical", "crr_sample", "count"})
_BOUNDARY = frozenset({
    "speed_label", "crr_critical", "crr_sample", "interval", "interval_relation",
    "policy", "status",
})
_DERIVE = frozenset({
    "quantity_name", "not_supported", "label", "label_set", "forbidden_label",
})
_NOTICE = (
    "Repository still stores answer fields for offline scoring; "
    "this export is not a blind-test or confidentiality proof."
)


def expected_response_mode(question: dict) -> str | None:
    mode = question.get("answer_mode")
    if not isinstance(mode, str):
        return None
    return ANSWER_MODE_MAP.get(mode)


def load_questions(path: Path) -> list[dict]:
    data = read_bounded(path, MAX_FIXTURE_BYTES)
    if hashlib.sha256(data).hexdigest() != FIXED_FIXTURE_SHA256:
        raise QuestionInputError("fixture_sha_mismatch")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise QuestionInputError("invalid fixture") from None
    rows: list[dict] = []
    seen: set[str] = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line, parse_float=Num, parse_int=Num)
        except (json.JSONDecodeError, RecursionError, OverflowError):
            raise QuestionInputError("invalid fixture") from None
        if not isinstance(obj, dict) or type(obj.get("id")) is not str or obj["id"] in seen:
            raise QuestionInputError("invalid fixture")
        seen.add(obj["id"])
        rows.append(obj)
    if not rows:
        raise QuestionInputError("invalid fixture")
    return rows


def _relative(path: str) -> bool:
    if not path or path.startswith(("/", "\\")) or ":" in path:
        return False
    return ".." not in path.replace("\\", "/").split("/")


def _locator(ref: dict) -> str | None:
    loc = ref.get("locator") if isinstance(ref.get("locator"), str) else ref.get("url")
    if not isinstance(loc, str):
        return None
    if loc.startswith(("https://", "http://", "synthetic://")):
        return loc
    return None


def export_card(question: dict) -> dict[str, Any]:
    """Card is id, question, and a locator. Notes and answer values stay off the card."""
    refs = []
    for ref in question.get("evidence_refs") or []:
        if not isinstance(ref, dict):
            continue
        entry: dict[str, Any] = {}
        if isinstance(ref.get("ref_id"), str):
            entry["ref_id"] = ref["ref_id"]
        if isinstance(ref.get("kind"), str):
            entry["kind"] = ref["kind"]
        commit = ref.get("commit")
        path = ref.get("path")
        if isinstance(commit, str) and len(commit) == 40:
            entry["commit"] = commit
        if isinstance(path, str) and _relative(path):
            entry["path"] = path
        loc = _locator(ref)
        if loc:
            entry["locator"] = loc
        refs.append(entry)
    return {
        "id": question.get("id"),
        "question": question.get("question"),
        "evidence_refs": refs,
        "notice": _NOTICE,
    }


def index_by_id(questions: list[dict]) -> dict[str, dict]:
    return {q["id"]: q for q in questions if isinstance(q, dict) and isinstance(q.get("id"), str)}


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


def _ref_supports(question: dict, ref: dict, kind: str) -> bool:
    ref_kind = ref.get("kind")
    path = str(ref.get("path") or "")
    ref_id = str(ref.get("ref_id") or "")
    if ref_kind == "study_identity":
        return False
    if ref_kind == "synthetic":
        return kind in {"sufficiency", "missing_artifact", "status"}
    if ref_kind == "fixture_commit":
        if path.endswith("savings.csv"):
            return kind in {"saving", "choice"}
        if path.endswith("DERIVATION.md"):
            return kind in _DERIVE
        if path.endswith(("MEASUREMENT.md", "boundaries.csv")):
            if kind == "choice":
                has_savings = any(
                    str(item.get("path") or "").endswith("savings.csv")
                    for item in (question.get("evidence_refs") or [])
                    if isinstance(item, dict)
                )
                return not has_savings
            return kind in _BOUNDARY
        return False
    if ref_kind != "issue_comment":
        return False
    if ref_id == "E-117-TABLE":
        return kind in {"saving", "choice"}
    if ref_id == "E-117-INSPECT-REPLAY":
        return kind in {"index_field", "sha256", "replay_status"}
    if ref_id == "E-117-BUDGET":
        return kind in {"count", "policy"}
    if ref_id == "E-117-SCOPE":
        return kind in _DERIVE or kind == "status"
    if ref_id == "E-117-SCIENCE":
        return kind in {"status", "label"}
    return False


def evidence_supports(question: dict, fact: dict, cited: list[dict]) -> bool:
    kind = fact.get("kind")
    if kind not in KNOWN_KINDS:
        return False
    return any(_ref_supports(question, ref, str(kind)) for ref in cited)
