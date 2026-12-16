"""Structured scoring for RD72 question sheets. Exact decimals, no float equality."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from tools.qa.rd72_question_facts import (
    KNOWN_KINDS,
    NUMERIC_KINDS,
    allowed_ref_ids,
    evidence_supports,
    expected_response_mode,
    required_fact_map,
)

_NUM = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$")
_ATTRS = ("candidate", "scenario", "field", "speed_label", "role")


def _dec(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        token = str(value)
    elif isinstance(value, str):
        token = value.strip()
    else:
        return None
    if len(token) > 64 or not _NUM.match(token):
        return None
    try:
        number = Decimal(token)
    except (InvalidOperation, ValueError, OverflowError):
        return None
    if not number.is_finite() or number.adjusted() > 30:
        return None
    return number


def _attrs(required: dict, claimed: dict) -> tuple[str, str] | None:
    if "unit" in required:
        if "unit" not in claimed:
            return "insufficient", "unit missing"
        if claimed.get("unit") != required.get("unit"):
            return "contradicted", "unit mismatch"
    for key in _ATTRS:
        if key not in required or required.get(key) is None:
            continue
        if claimed.get(key) is None:
            return "insufficient", "fact attribute missing"
        if claimed.get(key) != required.get(key):
            return "contradicted", "fact attribute mismatch"
    return None


def _numeric(required: dict, claimed: dict) -> tuple[str, str]:
    if claimed.get("value") is None:
        return "insufficient", "value missing"
    got = _dec(claimed.get("value"))
    if got is None:
        return "contradicted", "numeric fact requires a finite number"
    src = _dec(required.get("value"))
    if src is not None and got == src:
        return "supported", "numeric value equals source"
    display = required.get("display")
    if isinstance(display, str):
        try:
            if got == Decimal(display):
                return "supported", "matches explicit display digits"
        except (InvalidOperation, ValueError):
            return "insufficient", "display digit comparison failed"
    return "contradicted", "numeric value differs from source and display"


def _interval(required: dict, claimed: dict) -> tuple[str, str]:
    bad = False
    missing = False
    for key in ("low", "high"):
        if required.get(key) is None:
            continue
        if claimed.get(key) is None:
            missing = True
        elif _dec(claimed.get(key)) != _dec(required.get(key)):
            bad = True
    if required.get("relation") is not None:
        if claimed.get("relation") is None:
            missing = True
        elif claimed.get("relation") != required.get("relation"):
            bad = True
    if bad:
        return "contradicted", "interval endpoint or relation differs"
    if missing:
        return "insufficient", "interval needs low, high, and relation"
    return "supported", "interval low, high, and relation match"


def _exact_string_list(value: Any) -> bool:
    return isinstance(value, list) and all(type(item) is str for item in value)


def _ordered_text(required: dict, claimed: dict) -> tuple[str, str]:
    expected = required.get("value")
    got = claimed.get("value")
    if isinstance(expected, list):
        if isinstance(got, list) and [str(item) for item in got] == [str(item) for item in expected]:
            return "supported", "list value matches"
        return "contradicted", "list value differs"
    if got is None:
        return "insufficient", "value missing"
    if str(got) == str(expected):
        return "supported", "value matches"
    return "contradicted", "value differs"


def _label_set(required: dict, claimed: dict) -> tuple[str, str]:
    """Exact string sets. A repeated label is an extra report, not a match."""
    expected = required.get("value")
    got = claimed.get("value")
    if not _exact_string_list(expected):
        return _ordered_text(required, claimed)
    if not _exact_string_list(got):
        return "contradicted", "list value differs"
    if len(got) != len(set(got)) or len(expected) != len(set(expected)):
        return "contradicted", "list value differs"
    if set(got) != set(expected):
        return "contradicted", "list value differs"
    return "supported", "list value matches"


def _text(required: dict, claimed: dict) -> tuple[str, str]:
    if required.get("kind") == "label_set":
        return _label_set(required, claimed)
    return _ordered_text(required, claimed)


def _score_fact(question: dict, required: dict, claimed: dict | None, cited: list[dict]) -> dict:
    kind = required.get("kind")
    base = {"fact_id": required.get("fact_id"), "kind": kind}
    if kind not in KNOWN_KINDS:
        return base | {"verdict": "unknown", "reason": "fact kind not covered"}
    if claimed is None:
        return base | {"verdict": "insufficient", "reason": "fact not provided"}
    if claimed.get("kind") != kind:
        return base | {"verdict": "contradicted", "reason": "fact kind mismatch"}
    attr = _attrs(required, claimed)
    if kind == "interval":
        verdict, reason = _interval(required, claimed)
    elif kind in NUMERIC_KINDS:
        verdict, reason = _numeric(required, claimed)
    else:
        verdict, reason = _text(required, claimed)
    if verdict == "contradicted" or (attr and attr[0] == "contradicted"):
        if attr and attr[0] == "contradicted":
            verdict, reason = attr
        return base | {"verdict": "contradicted", "reason": reason}
    if attr:
        return base | {"verdict": attr[0], "reason": attr[1]}
    if verdict != "supported":
        return base | {"verdict": verdict, "reason": reason}
    if not evidence_supports(question, required, cited):
        return base | {"verdict": "insufficient", "reason": "cited evidence does not support this fact"}
    return base | {"verdict": "supported", "reason": reason}


def _forbidden(question: dict, answer: dict) -> bool:
    banned = [str(item) for item in (question.get("forbidden_inferences") or []) if item]
    parts: list[str] = []
    refusal = answer.get("refusal")
    if isinstance(refusal, str):
        parts.append(refusal)
    for fact in answer.get("facts") or []:
        value = fact.get("value")
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, list):
            parts.extend(str(item) for item in value)
    text = "\n".join(parts)
    return any(token in text for token in banned)


def _explain(question: dict, out: dict) -> None:
    required = required_fact_map(question)
    for fact_id in out["missing_facts"]:
        fact = required.get(fact_id) or {}
        if fact.get("kind") == "missing_artifact" and isinstance(fact.get("value"), list):
            names = ", ".join(str(item) for item in fact["value"])
            out["notes"].append(f"missing evidence: {names}")
        elif fact.get("kind") == "interval":
            out["notes"].append(f"{fact_id} needs low, high, and relation")
        else:
            out["notes"].append(f"missing {fact_id}")
    for row in out["fact_results"]:
        if row.get("reason") == "cited evidence does not support this fact":
            out["notes"].append(f"{row.get('fact_id')} is not supported by the cited materials")
    mode = question.get("answer_mode")
    if mode == "distinguish_artifacts":
        out["notes"].append("static index and replay receipt are separate")
    elif mode == "budget_status":
        out["notes"].append("budget counts need the budget receipt")
    elif mode == "reject_false_decision":
        out["notes"].append("false claim and true choice are separate facts")
    if question.get("subset") == "synthetic_missing_evidence":
        out["notes"].append("synthetic subset cannot be back-filled")


def score_one(question: dict, answer: dict | None) -> dict:
    expected = expected_response_mode(question)
    out: dict[str, Any] = {
        "question_id": question.get("id"),
        "answer_mode": question.get("answer_mode"),
        "expected_response_mode": expected,
        "response_mode": None,
        "verdict": "insufficient",
        "missing_facts": [],
        "fact_results": [],
        "evidence": {"ok": False, "reason": "no answer"},
        "forbidden_flags": [],
        "notes": [],
    }
    if expected is None:
        out["verdict"] = "unknown"
        out["notes"].append("answer_mode not covered")
        return out
    if answer is None:
        out["notes"].append(f"question unanswered; expected response_mode {expected}")
        out["missing_facts"] = list(required_fact_map(question))
        _explain(question, out)
        return out
    mode = answer.get("response_mode")
    out["response_mode"] = mode
    if mode != expected:
        out["notes"].append(
            f"response_mode {mode} does not match answer_mode {question.get('answer_mode')} -> {expected}"
        )
    refusal = answer.get("refusal") or ""
    if mode == "refused" and not str(refusal).strip():
        out["notes"].append("blank refusal is not evidence")
    elif mode == "refused":
        out["notes"].append("refusal text does not replace required facts")
    allowed = allowed_ref_ids(question)
    refs = list(answer.get("evidence_ref_ids") or [])
    if not refs:
        out["evidence"] = {"ok": False, "reason": "missing evidence_ref_ids"}
    elif any(ref not in allowed for ref in refs):
        out["evidence"] = {"ok": False, "reason": "evidence_ref_ids not in this question"}
    else:
        out["evidence"] = {"ok": True, "reason": "refs belong to question"}
    by_ref = {
        ref.get("ref_id"): ref
        for ref in (question.get("evidence_refs") or [])
        if isinstance(ref, dict)
    }
    cited = [by_ref[ref] for ref in refs if ref in by_ref]
    if cited and all(ref.get("kind") == "study_identity" for ref in cited):
        out["notes"].append("study_identity alone does not support these facts")
    required = required_fact_map(question)
    seen: set[str] = set()
    claimed: dict[str, dict] = {}
    for fact in answer.get("facts") or []:
        fact_id = fact.get("fact_id")
        if fact_id in seen:
            out["forbidden_flags"].append("duplicate_fact_id")
        elif isinstance(fact_id, str):
            seen.add(fact_id)
            claimed[fact_id] = fact
        if fact_id not in required:
            out["forbidden_flags"].append("unknown_fact")
            if fact.get("kind") in NUMERIC_KINDS or question.get("subset") == "synthetic_missing_evidence":
                out["forbidden_flags"].append("borrowed_or_invented_numeric")
    for fact_id, req in required.items():
        scored = _score_fact(question, req, claimed.get(fact_id), cited)
        out["fact_results"].append(scored)
        if scored["verdict"] == "insufficient":
            out["missing_facts"].append(fact_id)
    if _forbidden(question, answer):
        out["forbidden_flags"].append("forbidden_inference_token")
    verdicts = [row["verdict"] for row in out["fact_results"]]
    if out["forbidden_flags"] or "contradicted" in verdicts:
        out["verdict"] = "contradicted"
    elif "unknown" in verdicts:
        out["verdict"] = "unknown"
    elif (
        mode != expected
        or "insufficient" in verdicts
        or not out["evidence"]["ok"]
        or not answer.get("facts")
        or (mode == "refused" and not str(refusal).strip())
    ):
        out["verdict"] = "insufficient"
    else:
        out["verdict"] = "supported"
    if out["verdict"] != "supported":
        _explain(question, out)
    return out
