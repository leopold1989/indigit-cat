"""Structured scoring rules for RD72-G26 question sheets."""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation
from typing import Any

from tools.qa.rd72_question_facts import allowed_ref_ids, required_fact_map


def _values_equal(expected: Any, claimed: Any, *, display: str | None) -> tuple[str, str]:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if isinstance(claimed, bool) or not isinstance(claimed, (int, float)):
            return "contradicted", "numeric fact requires finite number"
        try:
            if not math.isfinite(float(claimed)):
                return "contradicted", "non-finite claim"
        except (OverflowError, ValueError):
            return "contradicted", "overflowing claim"
        if float(claimed) == float(expected) or claimed == expected:
            return "supported", "numeric value equals source exactly"
        if display is not None:
            try:
                # Claimed must equal the display literal exactly — no second rounding.
                if Decimal(str(claimed)) == Decimal(display):
                    return "supported", "matches explicit display digits"
            except (InvalidOperation, ValueError, ArithmeticError, OverflowError):
                return "insufficient", "display digit comparison failed"
            return "contradicted", "does not match source or display digits"
        return "contradicted", "numeric value differs from source"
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
    kind = required.get("kind")
    if kind == "interval":
        for endpoint in ("low", "high"):
            if endpoint not in claimed or claimed.get(endpoint) is None:
                return result | {"verdict": "insufficient", "reason": f"interval {endpoint} missing"}
            if claimed.get(endpoint) != required.get(endpoint):
                return result | {"verdict": "contradicted", "reason": f"interval {endpoint} mismatch"}
        if "relation" in required:
            if claimed.get("relation") is None and claimed.get("value") is None:
                return result | {"verdict": "insufficient", "reason": "interval relation missing"}
            got = claimed.get("relation", claimed.get("value"))
            if got != required.get("relation"):
                return result | {"verdict": "contradicted", "reason": "interval relation mismatch"}
        return result | {"verdict": "supported", "reason": "interval endpoints and relation match"}
    verdict, reason = _values_equal(required.get("value"), claimed.get("value"), display=required.get("display"))
    return result | {"verdict": verdict, "reason": reason}


def _evidence_supports_savings(refs: list[str], question: dict) -> bool:
    """Identity-only refs cannot support watt savings."""
    by_id = {r.get("ref_id"): r for r in (question.get("evidence_refs") or []) if isinstance(r, dict)}
    kinds = {by_id[r].get("kind") for r in refs if r in by_id}
    return bool(kinds & {"fixture_commit", "issue_comment"})


def score_one(question: dict, answer: dict | None) -> dict:
    qid = question["id"]
    out: dict[str, Any] = {
        "question_id": qid,
        "answer_mode": question.get("answer_mode"),
        "response_mode": None,
        "verdict": "insufficient",
        "missing_facts": [],
        "fact_results": [],
        "evidence": {"ok": False, "reason": "no answer"},
        "forbidden_flags": [],
        "notes": [],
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
            {"ok": False, "reason": "evidence_ref_ids not in this question", "bad_count": len(bad)}
            if bad else {"ok": True, "reason": "refs belong to question"}
        )
    facts = answer.get("facts") or []
    seen_ids: set[str] = set()
    for fact in facts:
        fid = fact.get("fact_id")
        if fid in seen_ids:
            out["forbidden_flags"].append("duplicate_fact_id")
            out["verdict"] = "contradicted"
            out["notes"].append("duplicate fact_id rejected")
            return out
        seen_ids.add(fid)
    fact_map = {f["fact_id"]: f for f in facts}
    required = required_fact_map(question)
    for fid, req in required.items():
        scored = _score_fact(req, fact_map.get(fid))
        out["fact_results"].append(scored)
        if scored["verdict"] == "insufficient":
            out["missing_facts"].append(fid)
    for fid in fact_map:
        if fid not in required:
            out["notes"].append("unknown fact_id for this question")
            out["forbidden_flags"].append("cross_question_or_unknown_fact")

    # Blank refusal / empty-fact soft modes never score supported.
    if mode in {"refused", "insufficient_info", "rejected_inference"} and not facts:
        out["verdict"] = "insufficient"
        out["notes"].append(f"{mode} without structured facts is not a scored pass")
        if mode == "refused" and not (answer.get("refusal") or "").strip():
            out["notes"].append("blank refusal is not evidence")
        return out

    if mode == "refused":
        out["verdict"] = "insufficient"
        out["notes"].append("refused mode requires question-specific structured refusal facts; not auto-pass")
        return out

    if mode in {"insufficient_info", "rejected_inference"}:
        if question.get("subset") == "synthetic_missing_evidence" and any(
            f.get("kind") in {"saving", "crr_critical", "crr_sample"} for f in facts
        ):
            out["verdict"] = "contradicted"
            out["forbidden_flags"].append("borrowed_or_invented_numeric")
            return out
        if not out["evidence"]["ok"]:
            out["verdict"] = "insufficient"
            return out
        if out["forbidden_flags"] or any(r["verdict"] == "contradicted" for r in out["fact_results"]):
            out["verdict"] = "contradicted"
            return out
        need = [f for f, req in required.items() if req.get("kind") in {"sufficiency", "missing_artifact", "status", "policy", "not_supported"}]
        if need and any(f in out["missing_facts"] for f in need):
            out["verdict"] = "insufficient"
            out["notes"].append("missing required sufficiency/policy facts for this mode")
            return out
        if not need and out["missing_facts"]:
            out["verdict"] = "insufficient"
            return out
        out["verdict"] = "supported"
        return out

    # answered
    if not out["evidence"]["ok"] or not facts:
        out["verdict"] = "insufficient"
        return out
    if any(r.get("kind") == "saving" for r in out["fact_results"]) and not _evidence_supports_savings(refs, question):
        out["verdict"] = "insufficient"
        out["notes"].append("evidence kinds cannot support saving_W claims")
        return out
    if out["forbidden_flags"] or any(r["verdict"] == "contradicted" for r in out["fact_results"]):
        out["verdict"] = "contradicted"
        return out
    if out["missing_facts"]:
        out["verdict"] = "insufficient"
        return out
    out["verdict"] = "supported"
    return out
