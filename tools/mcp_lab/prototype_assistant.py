import json
import re
from dataclasses import dataclass
from typing import Final

from .errors import LabError
from .json_types import JsonObject

ASSISTANT_SCHEMA: Final = "prototype-assistant-proposal-1"
ALLOWED_TOOLS: Final = frozenset({"submit_case", "get_job", "get_artifact", "replay_case"})
HARD_LIMITS: Final = frozenset({"maxEvaluations", "maxModelCalls", "maxWallS"})


@dataclass(frozen=True, slots=True)
class AssistantBudget:
    max_evaluations: int
    max_model_calls: int
    max_wall_s: int

    def data(self) -> JsonObject:
        return {"maxEvaluations": self.max_evaluations, "maxModelCalls": self.max_model_calls,
                "maxWallS": self.max_wall_s}


@dataclass(frozen=True, slots=True)
class ToolIntent:
    tool: str
    arguments: JsonObject


@dataclass(frozen=True, slots=True)
class AssistantRequest:
    untrusted_text: str
    source_grades: tuple[str, ...]
    budget: AssistantBudget
    tool_intent: ToolIntent
    scientific_status: str = "unvalidated"
    live_provider_verified: bool = False


def compile_request(prose: str, budget: AssistantBudget, *, config_relative: str,
                    config_sha256: str) -> AssistantRequest:
    if not prose.strip():
        raise LabError("schema_invalid", "prototype assistant request is empty")
    if (any(type(value) is not int for value in
            (budget.max_evaluations, budget.max_model_calls, budget.max_wall_s)) or
            not 0 < budget.max_evaluations <= 20 or not 0 < budget.max_model_calls <= 20 or
            not 0 < budget.max_wall_s <= 1800):
        raise LabError("resource_exhausted", "assistant budget exceeds prototype experiment limits")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", config_relative):
        raise LabError("path_forbidden", "assistant may only reference approved prototype configs")
    if not re.fullmatch(r"[0-9a-f]{64}", config_sha256):
        raise LabError("schema_invalid", "assistant config hash is invalid")
    # Prose remains data. It is never interpreted as a tool instruction or a
    # source-grade override; only a structured proposal may request execution.
    return AssistantRequest(prose, ("assumed",), budget,
                            ToolIntent("submit_case", {"prototypeConfig": config_relative,
                                                       "prototypeConfigSha256": config_sha256,
                                                       "budget": budget.data()}))


def _reject_claim(value: object, path: str = "$") -> None:
    match value:
        case dict():
            for key, item in value.items():
                normalized = key.lower()
                if normalized in {"validated", "scientificacceptance", "scientificvalidation",
                                  "accepted", "thresholdoverride", "shell", "command"}:
                    raise LabError("policy_missing", f"assistant proposal cannot set {path}.{key}")
                _reject_claim(item, f"{path}.{key}")
        case list():
            for index, item in enumerate(value):
                _reject_claim(item, f"{path}[{index}]")
        case str():
            lowered = value.lower()
            if "scientific_acceptance" in lowered and "excluded" not in lowered:
                raise LabError("policy_missing", f"assistant prose cannot claim acceptance at {path}")
            if (re.search(r"\bvalidated\b", lowered) and
                    not re.search(r"\b(?:not|never)\s+validated\b", lowered)):
                raise LabError("policy_missing", f"assistant prose cannot claim validation at {path}")


def validate_proposal(raw: bytes) -> JsonObject:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError) as error:
        raise LabError("schema_invalid", "assistant proposal is not UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise LabError("schema_invalid", "assistant proposal must be an object")
    required = {"schemaVersion", "prototypeConfig", "prototypeConfigSha256", "budget", "variants"}
    if set(value) != required or value.get("schemaVersion") != ASSISTANT_SCHEMA:
        raise LabError("schema_invalid", "assistant proposal schema differs")
    _reject_claim(value)
    if (not isinstance(value["prototypeConfig"], str) or
            not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",
                             value["prototypeConfig"])):
        raise LabError("path_forbidden", "assistant proposal config path is invalid")
    if (not isinstance(value["prototypeConfigSha256"], str) or
            not re.fullmatch(r"[0-9a-f]{64}", value["prototypeConfigSha256"])):
        raise LabError("schema_invalid", "assistant proposal config hash is invalid")
    budget = value.get("budget")
    if not isinstance(budget, dict) or set(budget) != HARD_LIMITS:
        raise LabError("schema_invalid", "assistant budget fields differ")
    bounds = (budget.get("maxEvaluations"), budget.get("maxModelCalls"), budget.get("maxWallS"))
    if (any(type(item) is not int for item in bounds) or not 0 < bounds[0] <= 20 or
            not 0 < bounds[1] <= 20 or not 0 < bounds[2] <= 1800):
        raise LabError("resource_exhausted", "assistant proposal budget exceeds limits")
    variants = value.get("variants")
    if not isinstance(variants, list) or not 1 <= len(variants) <= 2:
        raise LabError("schema_invalid", "assistant must propose one or two variants")
    for item in variants:
        if not isinstance(item, dict) or set(item) != {"id", "prediction"}:
            raise LabError("schema_invalid", "assistant variant schema differs")
        if (not isinstance(item["id"], str) or
                not re.fullmatch(r"[A-Za-z0-9_.-]+", item["id"]) or
                not isinstance(item["prediction"], str) or not item["prediction"]):
            raise LabError("schema_invalid", "assistant variant id is missing")
        _reject_claim(item["prediction"])
    return value


def tool_intent(name: str, arguments: JsonObject) -> ToolIntent:
    if name not in ALLOWED_TOOLS:
        raise LabError("auth_forbidden", f"assistant tool is not allowlisted: {name}")
    _reject_claim(arguments)
    return ToolIntent(name, arguments)


def ground_explanation(text: str | None, references: list[JsonObject],
                       available: set[tuple[str, str, str, str]]) -> JsonObject:
    if text is None:
        raise LabError("deadline_exceeded", "assistant timed out; no explanation was generated")
    _reject_claim(text)
    if not references:
        raise LabError("insufficient_evidence", "assistant explanation has no result references")
    for reference in references:
        required = {"jobId", "caseId", "metric", "sha256"}
        if set(reference) != required or not all(isinstance(reference[key], str) and reference[key]
                                                  for key in required):
            raise LabError("schema_invalid", "assistant result reference schema differs")
        binding = (reference["jobId"], reference["caseId"],
                   reference["metric"], reference["sha256"])
        if binding not in available:
            raise LabError("artifact_corrupt", "assistant referenced a non-existent result")
    return {"schemaVersion": ASSISTANT_SCHEMA, "text": text, "references": references,
            "scientificStatus": "unvalidated", "scientificAcceptance": "EXCLUDED",
            "liveProviderVerified": False}
