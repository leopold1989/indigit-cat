"""Bind undifferentiated road-load domain reasons to one inspected summary.

Grade comes only from expanded plan-case options after the definition, plan
case id, and index all match that summary. Exception text is never a grade proof.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.planning import make_plan
from tools.design_study.record_io import encoded_index

GENERIC_DOMAIN = (
    "initial road load requires positive speed, flat road, no wind and zero throttle/brake"
)
_LEGAL = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_READ_ERRORS = (StudyError, OSError, ValueError, TypeError, KeyError, UnicodeError)


def id_kind(value: object) -> str | None:
    """Classify a request id. None means it may be echoed; other tokens must not be."""
    if not isinstance(value, str) or any(ord(char) < 32 for char in value):
        return "illegal"
    path_like = (
        "/" in value or "\\" in value or ".." in value or value.startswith(".")
        or (len(value) > 1 and value[1] == ":")
    )
    if path_like:
        return "path_like"
    if len(value) > 64:
        return "overlong"
    if _LEGAL.fullmatch(value) is None:
        return "illegal"
    return None


def rejected_ids(scenario_id: object, candidate_id: object) -> dict[str, str]:
    kinds = {}
    for name, value in (("scenario_id", scenario_id), ("candidate_id", candidate_id)):
        kind = id_kind(value)
        if kind:
            kinds[name] = kind
    return kinds


def _column(options: list[dict[str, Any]], name: str) -> list[float] | None:
    if any(name not in item for item in options):
        return None
    return [float(item[name]) for item in options]


def bound_domain(root: Path, summary: dict[str, Any], candidate_id: str, scenario_id: str) -> tuple[str, str] | None:
    """Specific domain status from plan-case options, or None when the read does not bind."""
    try:
        definition = load_definition(root / "definition.json")
        plan = make_plan(definition)
        index = inspect_study(root)
    except _READ_ERRORS:
        return None
    identity = summary.get("study_identity")
    if definition.study_identity != identity or plan.study_identity != identity or index.study_identity != identity:
        return None
    if hashlib.sha256(encoded_index(index)).hexdigest() != summary.get("index_sha256"):
        return None
    planned = {(case.candidate_id, case.scenario_id): case for case in plan.cases}
    seen = {(case.get("candidate_id"), case.get("scenario_id")): case for case in summary.get("cases") or []}
    indexed = {(case.candidate_id, case.scenario_id): case.case_id for case in index.cases}
    options: list[dict[str, Any]] = []
    for cid in ("baseline", candidate_id):
        key = (cid, scenario_id)
        plan_case, prior = planned.get(key), seen.get(key)
        if plan_case is None or prior is None or plan_case.case_id != prior.get("case_id"):
            return None
        if indexed.get(key) != plan_case.case_id:
            return None
        options.append(dict(plan_case.options))
    grade, speed, wind, throttle, brake = (
        _column(options, name) for name in ("road-grade", "initial-speed", "wind", "throttle", "brake")
    )
    if None in (grade, speed, wind, throttle, brake):
        return None
    if any(value != 0 for value in grade):
        return "non_zero_grade", "checked road-grade is non-zero for this scenario pair"
    if any(value <= 0 for value in speed):
        return "inapplicable", "initial-speed is not positive for this scenario pair"
    if any(value != 0 for value in wind):
        return "inapplicable", "wind is non-zero on flat road for this scenario pair"
    if any(value != 0 for value in throttle):
        return "inapplicable", "throttle is non-zero for this scenario pair"
    if any(value != 0 for value in brake):
        return "inapplicable", "brake is non-zero for this scenario pair"
    return None
