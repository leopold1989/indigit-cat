"""Fixed #130 question corpus, answerer cards, and fact comparison."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib
from typing import Any

from tools.qa.rd72_question_input import DECIMAL_RE, CheckError, Lit, loads

QUESTIONS_SHA256 = "c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6"
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
EXPECTED_IDS = tuple(f"rd72-g9-q{index:02d}" for index in range(1, 19))
MAX_QUESTIONS_BYTES = 65_536
DISCLAIMER = (
    "The repository also stores reference answers for this fixed set. "
    "This offline export is not a confidentiality or blind-test proof."
)
MATERIAL_KEYS = ("ref_id", "kind", "commit", "path", "locator", "value")
CONTENT_KEYS = (
    "value", "unit", "low", "high", "relation", "candidate",
    "scenario", "field", "speed_label", "requires",
)
KNOWN_KINDS = frozenset({
    "choice", "count", "crr_critical", "crr_sample", "forbidden_label", "index_field",
    "interval", "interval_relation", "label", "label_set", "missing_artifact",
    "not_supported", "policy", "quantity_name", "replay_status", "saving", "sha256",
    "speed_label", "status", "sufficiency",
})
KNOWN_MODES = frozenset({
    "budget_status", "decision_with_watts", "distinguish_artifacts", "insufficient_info",
    "insufficient_uncertainty", "interval_geometry", "priority_rationale",
    "reject_false_decision", "reject_label_mix", "reject_mixed_speed",
    "reject_wrong_priority", "scope_boundary", "true_tie",
})


def questions_path() -> Path:
    return Path(__file__).resolve().parents[2] / "tests/design_study/fixtures/rd72_agent/questions.jsonl"


def _places(text: str) -> int:
    body = text[1:] if text[:1] in "+-" else text
    return len(body.split(".", 1)[1]) if "." in body else 0


def numbers_match(claimed: Any, source: str, display: str | None) -> bool:
    text = str(claimed) if isinstance(claimed, str) else ""
    if DECIMAL_RE.fullmatch(text) is None:
        return False
    try:
        got = Decimal(text)
        origin = Decimal(source)
    except InvalidOperation:
        return False
    if not got.is_finite() or not origin.is_finite():
        return False
    if got == origin:
        return True
    if display is None or DECIMAL_RE.fullmatch(display) is None:
        return False
    if "e" in text.lower() or "e" in display.lower():
        return False
    try:
        shown = Decimal(display)
    except InvalidOperation:
        return False
    return got == shown and _places(text) >= _places(display)


def numeric_tokens(fact: dict) -> set[Decimal]:
    found: set[Decimal] = set()
    for key in ("value", "low", "high", "display"):
        item = fact.get(key)
        text = str(item) if isinstance(item, str) and DECIMAL_RE.fullmatch(str(item)) else ""
        if not text:
            continue
        try:
            number = Decimal(text)
        except InvalidOperation:
            continue
        if number.is_finite():
            found.add(number)
    return found


def _plain(value: Any) -> Any:
    if isinstance(value, Lit):
        return str(value)
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


def compare(expected: Any, got: Any, display: str | None) -> bool | None:
    if isinstance(expected, Lit):
        return numbers_match(got, str(expected), display)
    if isinstance(expected, list):
        if not isinstance(got, list) or any(not isinstance(item, str) or isinstance(item, Lit) for item in got):
            return False
        if any(not isinstance(item, str) for item in expected):
            return None
        return sorted(got) == sorted(expected)
    if isinstance(expected, str):
        return isinstance(got, str) and not isinstance(got, Lit) and got == expected
    if expected is None:
        return got is None
    return None


def classify_mode(expected: str, got: str | None) -> str:
    if got is None:
        return "missing"
    if expected not in KNOWN_MODES:
        return "unknown"
    return "supported" if got == expected else "contradicted"


def judge_fact(expected: dict, submitted: dict | None, qid: str) -> dict:
    fact_id = str(expected.get("fact_id"))
    if submitted is None:
        return {"fact_id": fact_id, "reasons": ["absent"], "verdict": "missing"}
    kind = expected.get("kind")
    if not isinstance(kind, str) or kind not in KNOWN_KINDS:
        return {"fact_id": fact_id, "reasons": ["uncovered_kind"], "verdict": "unknown"}
    reasons: list[str] = []
    got_value = submitted.get("value")
    if isinstance(got_value, str) and not isinstance(got_value, Lit) and got_value in {fact_id, qid, kind}:
        reasons.append("echo")
    display = expected.get("display") if isinstance(expected.get("display"), str) else None
    for key in CONTENT_KEYS:
        if key not in expected:
            if submitted.get(key) is not None:
                reasons.append("unexpected:" + key)
            continue
        exp = expected[key]
        if exp is None and submitted.get(key) is None:
            continue
        if key not in submitted or submitted.get(key) is None:
            reasons.append("absent:" + key)
            continue
        match = compare(exp, submitted[key], display if key == "value" else None)
        if match is None:
            reasons.append("uncovered:" + key)
        elif not match:
            reasons.append("mismatch:" + key)
    if any(item == "echo" or item.startswith(("mismatch:", "unexpected:")) for item in reasons):
        verdict = "contradicted"
    elif any(item.startswith("uncovered") for item in reasons):
        verdict = "unknown"
    elif any(item.startswith("absent:") for item in reasons):
        verdict = "missing"
    else:
        verdict = "supported"
    out: dict[str, Any] = {"fact_id": fact_id, "reasons": reasons, "verdict": verdict}
    if verdict == "supported":
        out["checked"] = [key for key in CONTENT_KEYS if key in expected]
    elif verdict == "contradicted":
        detail = {
            key: {"expected": _plain(expected.get(key)), "got": _plain(submitted.get(key))}
            for key in CONTENT_KEYS
            if f"mismatch:{key}" in reasons or f"absent:{key}" in reasons
        }
        if detail:
            out["detail"] = detail
    return out


def load_questions(path: Path | None = None) -> list[dict]:
    source = path if path is not None else questions_path()
    try:
        with source.open("rb") as handle:
            blob = handle.read(MAX_QUESTIONS_BYTES + 1)
    except OSError as error:
        raise CheckError("unreadable") from error
    if len(blob) > MAX_QUESTIONS_BYTES:
        raise CheckError("excessive_input")
    if hashlib.sha256(blob).hexdigest() != QUESTIONS_SHA256:
        raise CheckError("questions_sha256_mismatch")
    try:
        text = blob.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CheckError("illegal_encoding") from error
    rows = [loads(line) for line in text.splitlines() if line.strip()]
    ids = tuple(row.get("id") for row in rows)
    if ids != EXPECTED_IDS:
        raise CheckError("questions_shape")
    seen: set[str] = set()
    identity = False
    for row in rows:
        if not isinstance(row.get("question"), str) or row.get("answer_mode") not in KNOWN_MODES:
            raise CheckError("questions_shape")
        if not isinstance(row.get("evidence_refs"), list) or not isinstance(row.get("required_facts"), list):
            raise CheckError("questions_shape")
        for ref in row["evidence_refs"]:
            identity = identity or (isinstance(ref, dict) and ref.get("value") == STUDY_IDENTITY)
        for fact in row["required_facts"]:
            fact_id = fact.get("fact_id") if isinstance(fact, dict) else None
            if not isinstance(fact_id, str) or fact_id in seen:
                raise CheckError("questions_shape")
            seen.add(fact_id)
    if not identity:
        raise CheckError("questions_shape")
    return rows


def export_document(rows: list[dict]) -> dict:
    cards = []
    for row in rows:
        materials = []
        for ref in row["evidence_refs"]:
            if not isinstance(ref, dict) or not isinstance(ref.get("ref_id"), str):
                raise CheckError("questions_shape")
            item = {}
            for key in MATERIAL_KEYS:
                if key not in ref:
                    continue
                value = ref[key]
                if not isinstance(value, str) or isinstance(value, Lit):
                    raise CheckError("questions_shape")
                item[key] = value
            materials.append(item)
        cards.append({"id": row["id"], "materials": materials, "question": row["question"]})
    return {
        "cards": cards,
        "count": len(cards),
        "disclaimer": DISCLAIMER,
        "model_scoring": "NOT_RUN",
        "questions_sha256": QUESTIONS_SHA256,
        "schema": "rd72-question-card-export-1",
        "scientific_validation": "unvalidated",
        "study_identity": STUDY_IDENTITY,
    }
