"""Bounded parsing for RD72 question-check answer sheets (stdlib only)."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SCHEMA = "rd72-question-answer-1"
MAX_BYTES = 262_144
MAX_ANSWERS = 64
MAX_STRING = 2_048
MAX_DEPTH = 24
MAX_TOKEN = 64
ROOT_KEYS = frozenset({"schema", "answers"})
ANSWER_KEYS = frozenset({
    "question_id", "response_mode", "facts", "evidence_ref_ids", "refusal",
})
FACT_KEYS = frozenset({
    "fact_id", "kind", "value", "unit", "candidate", "scenario", "field",
    "display", "speed_label", "role", "low", "high", "relation",
})
RESPONSE_MODES = frozenset({
    "answered", "insufficient_info", "rejected_inference", "refused",
})
_NUM = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$")
_NONFINITE = frozenset({
    "nan", "infinity", "+infinity", "-infinity", "inf", "-inf", "+inf",
})
_TEXT_KEYS = ("candidate", "scenario", "field", "display", "speed_label", "role", "relation")


class QuestionInputError(ValueError):
    """Malformed or oversized answer sheet."""


class Num(str):
    """Exact JSON number spelling. Subclass of str so tokens stay comparable."""


def read_bounded(path: Path, limit: int) -> bytes:
    try:
        handle = path.open("rb")
    except OSError:
        raise QuestionInputError("cannot_read_input") from None
    try:
        blob = handle.read(limit + 1)
    except OSError:
        raise QuestionInputError("cannot_read_input") from None
    finally:
        handle.close()
    if len(blob) > limit:
        raise QuestionInputError("input exceeds byte budget")
    return blob


def _pairs(pairs: list[tuple[Any, Any]]) -> dict:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if not isinstance(key, str) or key in seen:
            raise QuestionInputError("duplicate key")
        seen.add(key)
        out[key] = value
    return out


def _depth_ok(text: str, limit: int = MAX_DEPTH) -> bool:
    depth = 0
    in_str = False
    esc = False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
            if depth > limit:
                return False
        elif ch in "]}" and depth:
            depth -= 1
    return True


def _req_str(obj: dict, key: str, *, limit: int = MAX_STRING) -> str:
    value = obj.get(key)
    if type(value) is not str or not value or len(value) > limit or "\x00" in value:
        raise QuestionInputError("invalid string")
    return value


def _number_token(token: str) -> str:
    if not isinstance(token, str) or token.lower() in _NONFINITE:
        raise QuestionInputError("non-finite number")
    if len(token) > MAX_TOKEN or not _NUM.match(token):
        raise QuestionInputError("number out of range")
    try:
        number = Decimal(token)
    except (InvalidOperation, ValueError, OverflowError):
        raise QuestionInputError("number out of range") from None
    if not number.is_finite():
        raise QuestionInputError("non-finite number")
    if number.adjusted() > 30:
        raise QuestionInputError("number out of range")
    return token


def _scalar(value: Any) -> Any:
    if isinstance(value, bool):
        raise QuestionInputError("bool rejected")
    if value is None:
        return None
    if isinstance(value, Num):
        return _number_token(str(value))
    if type(value) is str:
        if value.lower() in _NONFINITE:
            raise QuestionInputError("non-finite number")
        if _NUM.match(value):
            return _number_token(value)
        if len(value) > MAX_STRING or "\x00" in value:
            raise QuestionInputError("invalid string")
        return value
    if isinstance(value, int):
        try:
            token = str(value)
        except OverflowError:
            raise QuestionInputError("number out of range") from None
        return _number_token(token)
    if isinstance(value, float):
        raise QuestionInputError("non-finite number")
    raise QuestionInputError("invalid fact value")


def _parse_fact(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise QuestionInputError("fact must be an object")
    if set(raw) - FACT_KEYS:
        raise QuestionInputError("unknown field")
    kind = _req_str(raw, "kind", limit=64)
    entry: dict[str, Any] = {"fact_id": _req_str(raw, "fact_id", limit=128), "kind": kind}
    if "unit" in raw:
        unit = raw.get("unit")
        if unit is None:
            entry["unit"] = None
        else:
            entry["unit"] = _req_str(raw, "unit", limit=64)
    for key in _TEXT_KEYS:
        if key in raw and raw[key] is not None:
            entry[key] = _req_str(raw, key, limit=256)
    for key in ("low", "high"):
        if key in raw and raw[key] is not None:
            token = _scalar(raw[key])
            if not isinstance(token, str) or not _NUM.match(token):
                raise QuestionInputError("number out of range")
            entry[key] = token
    if "value" not in raw:
        if kind != "interval":
            raise QuestionInputError("invalid fact value")
        entry["value"] = None
        return entry
    value = raw["value"]
    if isinstance(value, list):
        if len(value) > 32:
            raise QuestionInputError("invalid fact value")
        entry["value"] = [_scalar(item) for item in value]
    else:
        entry["value"] = _scalar(value)
    return entry


def parse_answer_bytes(data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise QuestionInputError("input exceeds byte budget")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        raise QuestionInputError("invalid text") from None
    return parse_answer_text(raw)


def parse_answer_text(raw: str) -> dict:
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise QuestionInputError("input exceeds byte budget")
    if not _depth_ok(raw):
        raise QuestionInputError("answer structure too deep")
    try:
        payload = json.loads(raw, parse_float=Num, parse_int=Num, object_pairs_hook=_pairs)
    except QuestionInputError:
        raise
    except RecursionError:
        raise QuestionInputError("answer structure too deep") from None
    except OverflowError:
        raise QuestionInputError("number out of range") from None
    except json.JSONDecodeError:
        raise QuestionInputError("invalid JSON") from None
    if not isinstance(payload, dict):
        raise QuestionInputError("invalid answer sheet")
    if set(payload) - ROOT_KEYS or ROOT_KEYS - set(payload):
        raise QuestionInputError("unknown field")
    if payload.get("schema") != SCHEMA:
        raise QuestionInputError("unsupported answer schema")
    answers = payload.get("answers")
    if not isinstance(answers, list) or not answers or len(answers) > MAX_ANSWERS:
        raise QuestionInputError("invalid answer sheet")
    parsed = []
    seen: set[str] = set()
    for item in answers:
        if not isinstance(item, dict) or set(item) - ANSWER_KEYS:
            raise QuestionInputError("unknown field")
        qid = _req_str(item, "question_id", limit=128)
        if qid in seen:
            raise QuestionInputError("duplicate question_id")
        seen.add(qid)
        mode = _req_str(item, "response_mode", limit=64)
        if mode not in RESPONSE_MODES:
            raise QuestionInputError("unknown response_mode")
        facts_raw = item.get("facts", [])
        if facts_raw is None:
            facts_raw = []
        if not isinstance(facts_raw, list) or len(facts_raw) > 32:
            raise QuestionInputError("invalid answer sheet")
        facts = [_parse_fact(fact) for fact in facts_raw]
        fact_ids = [fact["fact_id"] for fact in facts]
        if len(fact_ids) != len(set(fact_ids)):
            raise QuestionInputError("duplicate fact_id")
        refs_raw = item.get("evidence_ref_ids", [])
        if refs_raw is None:
            refs_raw = []
        if not isinstance(refs_raw, list) or len(refs_raw) > 32:
            raise QuestionInputError("invalid answer sheet")
        refs = []
        for ref in refs_raw:
            if type(ref) is not str or not ref or len(ref) > 128:
                raise QuestionInputError("invalid answer sheet")
            refs.append(ref)
        refusal = None
        if "refusal" in item and item.get("refusal") is not None:
            refusal = _req_str(item, "refusal")
        parsed.append({
            "question_id": qid,
            "response_mode": mode,
            "facts": facts,
            "evidence_ref_ids": refs,
            "refusal": refusal,
        })
    return {"schema": SCHEMA, "answers": parsed}
