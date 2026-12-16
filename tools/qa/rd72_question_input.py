"""Bounded parsing for RD72 question-check answer sheets (stdlib only)."""

from __future__ import annotations

import json
import math
from typing import Any

SCHEMA = "rd72-question-answer-1"
MAX_BYTES = 262_144
MAX_ANSWERS = 64
MAX_STRING = 2_048
ROOT_KEYS = frozenset({"schema", "answers"})
ANSWER_KEYS = frozenset({
    "question_id",
    "response_mode",
    "facts",
    "evidence_ref_ids",
    "refusal",
})
FACT_KEYS = frozenset({
    "fact_id", "kind", "value", "unit", "candidate", "scenario", "field", "display",
    "low", "high", "relation",
})
RESPONSE_MODES = frozenset({
    "answered",
    "insufficient_info",
    "rejected_inference",
    "refused",
})
class QuestionInputError(ValueError):
    """Malformed or oversized answer sheet."""


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise QuestionInputError(f"duplicate key: {key}")
        seen.add(key)
        out[key] = value
    return out


def _req_str(obj: dict, key: str, *, limit: int = MAX_STRING) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value or len(value) > limit or "\x00" in value:
        raise QuestionInputError(f"{key} must be a non-empty bounded string")
    return value


def _opt_str(obj: dict, key: str) -> str | None:
    if key not in obj or obj.get(key) is None:
        return None
    return _req_str(obj, key)


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise QuestionInputError(f"{label} must be a finite number (bool rejected)")
    try:
        if isinstance(value, int) and abs(value) >= 10**100:
            raise QuestionInputError(f"{label} magnitude exceeds bound")
        number = float(value)
    except (OverflowError, ValueError) as error:
        raise QuestionInputError(f"{label} non-finite or overflowing magnitude") from error
    if not math.isfinite(number) or abs(number) >= 1e100:
        raise QuestionInputError(f"{label} must be finite within bound")
    return number


def _parse_fact(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise QuestionInputError("fact must be an object")
    extras = set(raw) - FACT_KEYS
    if extras:
        raise QuestionInputError(f"unknown fact fields: {sorted(extras)}")
    fact_id = _req_str(raw, "fact_id", limit=128)
    kind = _req_str(raw, "kind", limit=64)
    entry: dict[str, Any] = {"fact_id": fact_id, "kind": kind}
    if "unit" in raw:
        unit = raw.get("unit")
        if unit is not None and not isinstance(unit, str):
            raise QuestionInputError("fact.unit must be string or null")
        entry["unit"] = unit
    for key in ("candidate", "scenario", "field", "display", "relation"):
        if key in raw and raw[key] is not None:
            entry[key] = _req_str(raw, key, limit=128)
    for key in ("low", "high"):
        if key in raw and raw[key] is not None:
            entry[key] = _finite(raw[key], f"{fact_id}.{key}")
    if "value" not in raw and kind != "interval":
        raise QuestionInputError(f"fact {fact_id} missing value")
    if "value" not in raw:
        entry["value"] = None
        return entry
    value = raw["value"]
    if isinstance(value, list):
        if len(value) > 32:
            raise QuestionInputError("fact value list too long")
        cleaned = []
        for i, item in enumerate(value):
            if isinstance(item, bool):
                raise QuestionInputError(f"{fact_id}[{i}] bool rejected")
            if isinstance(item, str):
                if len(item) > MAX_STRING:
                    raise QuestionInputError(f"{fact_id}[{i}] too long")
                cleaned.append(item)
            else:
                cleaned.append(_finite(item, f"{fact_id}[{i}]"))
        entry["value"] = cleaned
    elif isinstance(value, str):
        if len(value) > MAX_STRING:
            raise QuestionInputError(f"{fact_id} value too long")
        entry["value"] = value
    elif value is None:
        entry["value"] = None
    else:
        entry["value"] = _finite(value, fact_id)
    return entry


def parse_answer_bytes(data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise QuestionInputError("answer sheet exceeds byte budget")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise QuestionInputError("answer sheet is not valid UTF-8") from error
    return parse_answer_text(raw)


def parse_answer_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise QuestionInputError("answer sheet exceeds byte budget")
    try:
        payload = json.loads(raw, object_pairs_hook=_reject_dup_keys)
    except json.JSONDecodeError as error:
        raise QuestionInputError(f"invalid JSON: {error.msg}") from error
    except RecursionError as error:
        raise QuestionInputError("answer structure too deep") from error
    if not isinstance(payload, dict):
        raise QuestionInputError("answer root must be an object")
    extras = set(payload) - ROOT_KEYS
    missing = ROOT_KEYS - set(payload)
    if extras:
        raise QuestionInputError(f"unknown root fields: {sorted(extras)}")
    if missing:
        raise QuestionInputError(f"missing root fields: {sorted(missing)}")
    if payload.get("schema") != SCHEMA:
        raise QuestionInputError("unsupported answer schema")
    answers = payload.get("answers")
    if not isinstance(answers, list) or not answers:
        raise QuestionInputError("answers must be a non-empty array")
    if len(answers) > MAX_ANSWERS:
        raise QuestionInputError("too many answers")
    parsed = []
    seen: set[str] = set()
    for item in answers:
        if not isinstance(item, dict):
            raise QuestionInputError("answer entry must be an object")
        extras = set(item) - ANSWER_KEYS
        if extras:
            raise QuestionInputError(f"unknown answer fields: {sorted(extras)}")
        qid = _req_str(item, "question_id", limit=128)
        if qid in seen:
            raise QuestionInputError(f"duplicate question_id: {qid}")
        seen.add(qid)
        mode = _req_str(item, "response_mode", limit=64)
        if mode not in RESPONSE_MODES:
            raise QuestionInputError(f"unknown response_mode: {mode}")
        facts_raw = item.get("facts", [])
        if facts_raw is None:
            facts_raw = []
        if not isinstance(facts_raw, list):
            raise QuestionInputError("facts must be an array")
        if len(facts_raw) > 32:
            raise QuestionInputError("too many facts in one answer")
        facts = [_parse_fact(f) for f in facts_raw]
        refs = item.get("evidence_ref_ids", [])
        if refs is None:
            refs = []
        if not isinstance(refs, list) or len(refs) > 32:
            raise QuestionInputError("evidence_ref_ids must be a bounded array")
        ref_ids = []
        for ref in refs:
            if not isinstance(ref, str) or not ref or len(ref) > 128:
                raise QuestionInputError("evidence_ref_ids entries must be short strings")
            ref_ids.append(ref)
        refusal = _opt_str(item, "refusal") if "refusal" in item else None
        parsed.append({
            "question_id": qid,
            "response_mode": mode,
            "facts": facts,
            "evidence_ref_ids": ref_ids,
            "refusal": refusal,
        })
    return {"schema": SCHEMA, "answers": parsed}
