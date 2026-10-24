import hashlib
import json
from pathlib import Path

from .contracts import canonical
from .json_types import JsonObject
from .schema_build import CHECKS, DEFAULT_RESOURCES, PARAMETERS

CAMPAIGN_ID = "00000000-0000-4000-8000-000000000029"
SOURCE = {"sourceId": "des022-assumptions", "reference": "DES-022 synthetic engineering fixtures",
          "rawSha256": None, "locator": "section 2.1", "extractedAt": "2026-10-20T00:00:00Z",
          "licenseStatus": "project synthetic assumption; no manufacturer data", "originalUnit": "SI",
          "originalValue": None, "uncertainty": "missing; not measured"}


def campaign() -> JsonObject:
    return {"schemaVersion": "campaign-1", "campaignId": CAMPAIGN_ID, "purpose": "REQ-029 foundation template",
            "sourceBasis": [SOURCE], "seed": 29, "applicableIdentity": "assumed-demo-only", "liveEnabled": False,
            "budgetPolicy": {"mode": "unlimited", "currencyLimit": None, "launchLimit": None,
                "authorizationSource": "user REQ-029 explicit unlimited amount and launches authorization",
                "authorizedAt": "2026-10-20", "scope": "GLM + DeepSeek; finite batches; audit disabled"},
            "resources": DEFAULT_RESOURCES,
            "models": {"A": {"alias": "opencode-go/glm-5.3-flash", "family": "GLM", "effort": "high", "adapter": "fixture", "routeReceiptId": None},
                       "B": {"alias": "deepseek/deepseek-v4-flash", "family": "DeepSeek", "effort": "high", "adapter": "fixture", "routeReceiptId": None},
                       "audit": {"enabled": False, "alias": None, "family": None, "permissionVersion": "reserved-1", "outputSchemaVersion": None}},
            "domainVersion": "lab-domain-1", "checkRegistryHash": hashlib.sha256(canonical(CHECKS)).hexdigest(),
            "candidateId": "0" * 64,
            "schedule": {"kind": "codex-heartbeat", "enabled": False, "intervalMinutes": 30, "timezone": "Asia/Shanghai",
                         "automationId": None, "registrationReceiptId": None, "maxBatches": 1, "maxCases": 20}}


def scenario(mode: str = "legacy", powertrain: str = "electric", template: str | None = None) -> JsonObject:
    allowed = set(PARAMETERS) - ({"airDensityKgM3"} if mode == "extended" else {"ambientTemperatureK", "accessoryPowerW"})
    if mode == "dynamic":
        allowed = {"durationS", "stepS"}
    parameters = {}
    for name in sorted(allowed):
        unit, _, _, value = PARAMETERS[name]
        if mode == "dynamic":
            value = .15 if name == "durationS" else .001
        parameters[name] = {"value": value, "unit": unit, "provenance": "assumed", "range": [value, value],
            "sensitivity": {"method": "fixed", "levels": [value], "rationale": "frozen assumed template"},
            "sourceBasis": [SOURCE["sourceId"]], "applicability": "synthetic longitudinal fixture",
            "missingReason": None}
    return {"schemaVersion": "scenario-1", "campaignId": CAMPAIGN_ID,
            "caseId": "00000000-0000-4000-8000-000000000001", "seed": 29, "modelMode": mode,
            "powertrain": powertrain, "applicableIdentity": "des004-synthetic-only" if mode == "dynamic" else "assumed-demo-only",
            "purpose": "Assumed engineering input, scientific status unvalidated", "sourceBasis": [SOURCE],
            "parameters": parameters, "checks": ["record.integrity", "replay.native"], "parentCaseIds": [],
            "templateId": template or ("d1" if mode == "dynamic" else f"{mode}-{powertrain}")}


def main() -> None:
    root = Path(__file__).parent / "examples"
    root.mkdir(exist_ok=True)
    examples = {"fixture-campaign": campaign()}
    for mode in ("legacy", "extended"):
        for power in ("electric", "combustion"):
            examples[f"{mode}-{power}"] = scenario(mode, power)
    examples["dynamic-d1"] = scenario("dynamic", "combustion", "d1")
    examples["dynamic-d2"] = scenario("dynamic", "combustion", "d2")
    for name, data in examples.items():
        (root / f"{name}.json").write_bytes(canonical(data))
    invalid = scenario()
    invalid["parameters"]["massKg"]["provenance"] = "measured"
    (root / "invalid-forged-source.json").write_bytes(canonical(invalid))


if __name__ == "__main__":
    main()
