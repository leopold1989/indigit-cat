import json
from pathlib import Path
from .json_types import JsonObject


def obj(properties: JsonObject, required: list[str] | None = None) -> JsonObject:
    return {"type": "object", "properties": properties, "required": list(properties) if required is None else required,
            "additionalProperties": False}


def array(items: JsonObject, **limits: int) -> JsonObject:
    return {"type": "array", "items": items, **limits}


def ref(name: str) -> JsonObject:
    return {"$ref": f"#/$defs/{name}"}


TEXT = {"type": "string", "minLength": 1, "maxLength": 2048}
UUID = {"type": "string", "format": "uuid", "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"}
HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
TIME = {"type": "string", "format": "date-time", "pattern": "Z$"}
NUMBER = {"type": "number"}
NULL = {"type": "null"}
COUNT = {"type": "integer", "minimum": 1, "maximum": 9007199254740991}
SEED = {"type": "integer", "minimum": 0, "maximum": 9007199254740991}
BOOL = {"type": "boolean"}
MODE = {"enum": ["legacy", "extended", "dynamic"]}
POWER = {"enum": ["electric", "combustion"]}
IDENTITY = {"enum": ["assumed-demo-only", "des004-synthetic-only"]}
CHECKS = ["record.integrity", "replay.native", "mechanics.identity", "aero.direction", "axle.identity",
          "dynamic.ports", "dynamic.inventory", "energy.closed10", "energy.balance", "thermal.identity",
          "analytic.motion", "convergence.smooth"]
DEFAULT_RESOURCES = {"solverConcurrency": 1, "queueLimit": 128, "maxCasesPerBatch": 20, "batchWallS": 1800,
                     "solverWallS": 120, "modelWallS": 300, "inputBytes": 262144, "modelOutputBytes": 1048576,
                     "csvBytes": 67108864, "campaignBytes": 2147483648, "jobMemoryBytes": 2147483648,
                     "cancelGraceS": 5, "maxReductionAttempts": 10, "pauseAfterNoNewBatches": 3,
                     "pauseAfterFailures": 3}
PROTOTYPE_CHECKS = ["manifest.schema", "manifest.hash", "native.replay"]
PARAMETERS = {
    "massKg": ("kg", 500, 5000, 1600), "dragAreaM2": ("m^2", 0, 3, .65),
    "rollingCoefficient": ("1", 0, .05, .012), "frictionCoefficient": ("1", .05, 2, .9),
    "initialSpeedMps": ("m/s", 0, 60, 8), "durationS": ("s", .0005, 60, 1),
    "stepS": ("s", .0005, .01, .002), "throttle": ("1", 0, 1, .2), "brake": ("1", 0, 1, 0),
    "windMps": ("m/s", -40, 40, 0), "roadGrade": ("1", -.3, .3, 0),
    "airDensityKgM3": ("kg/m^3", .5, 1.5, 1.225), "ambientTemperatureK": ("K", 223.15, 333.15, 293.15),
    "accessoryPowerW": ("W", 0, 10000, 0),
}


def definitions() -> JsonObject:
    source = obj({"sourceId": TEXT, "reference": TEXT, "rawSha256": {"anyOf": [HASH, NULL]}, "locator": TEXT,
                  "extractedAt": TIME, "licenseStatus": TEXT, "originalUnit": TEXT,
                  "originalValue": {"type": ["null", "number", "string"]},
                  "uncertainty": {"type": ["null", "string"], "minLength": 1}})
    parameter = obj({"value": {"type": ["number", "null"]},
                     "unit": {"enum": ["1", "kg", "m^2", "m/s", "s", "kg/m^3", "K", "W"]},
                     "provenance": {"enum": ["official_spec", "measured", "calibrated", "estimated", "assumed"]},
                     "range": {"anyOf": [array(NUMBER, minItems=2, maxItems=2), NULL]},
                     "sensitivity": obj({"method": {"enum": ["fixed", "one_at_a_time"]},
                                         "levels": array(NUMBER, maxItems=20), "rationale": TEXT}),
                     "sourceBasis": array(TEXT, minItems=1, uniqueItems=True), "applicability": TEXT,
                     "missingReason": {"type": ["null", "string"], "minLength": 1}})
    policy = obj({"mode": {"const": "unlimited"}, "currencyLimit": NULL, "launchLimit": NULL,
                  "authorizationSource": TEXT, "authorizedAt": {"const": "2026-10-20"}, "scope": TEXT})
    model = obj({"alias": TEXT, "family": {"enum": ["GLM", "DeepSeek"]}, "effort": {"const": "high"},
                 "adapter": {"enum": ["fixture", "codex-exec"]}, "routeReceiptId": {"anyOf": [UUID, NULL]}})
    artifact_ref = obj({"artifactId": UUID, "sha256": HASH})
    artifact = obj({**artifact_ref["properties"], "jobId": UUID, "attemptId": UUID, "kind": TEXT,
                    "relativeName": {"type": "string", "pattern": "^[A-Za-z0-9_-]+(?:\\.[A-Za-z0-9_-]+)*$", "maxLength": 128},
                    "bytes": {"type": "integer", "minimum": 0}, "complete": BOOL, "mediaType": TEXT, "createdAt": TIME,
                    "computedBy": obj({"candidateId": HASH, "binaryHash": HASH, "inputHash": HASH})})
    error = obj({"code": TEXT, "message": TEXT, "campaignId": {"anyOf": [UUID, NULL]},
                 "jobId": {"anyOf": [UUID, NULL]}, "stage": TEXT, "simTimeS": {"type": ["number", "null"]},
                 "retryable": BOOL, "evidenceRefs": array(ref("ArtifactRef")),
                 "details": obj({"field": {"type": ["string", "null"]},
                                 "nativeExitCode": {"type": ["integer", "null"]}, "reason": TEXT})})
    check = obj({"checkId": {"enum": CHECKS}, "version": COUNT, "methodHash": HASH,
                 "status": {"enum": ["pass", "failed", "not_applicable", "unvalidated", "pending_method"]},
                 "reason": TEXT, "quantities": array(TEXT), "normalizedError": {"type": ["number", "null"]},
                 "scale": {"type": ["number", "null"]}, "absoluteTolerance": {"type": ["number", "null"]},
                 "threshold": {"type": ["number", "null"]}, "frozenReference": TEXT,
                 "artifactRefs": array(ref("ArtifactRef"))})
    return {"Source": source, "Parameter": parameter, "Policy": policy, "Model": model,
            "ArtifactRef": artifact_ref, "Artifact": artifact, "Error": error, "CheckResult": check}


def schemas() -> dict[str, JsonObject]:
    context = {"campaignId": UUID, "seed": SEED, "modelMode": MODE, "powertrain": POWER,
               "applicableIdentity": IDENTITY, "purpose": TEXT, "sourceBasis": array(ref("Source"), minItems=1),
               "parameters": obj({k: ref("Parameter") for k in PARAMETERS}, []),
               "checks": array({"enum": CHECKS}, minItems=1, uniqueItems=True),
               "parentCaseIds": array(UUID, uniqueItems=True)}
    campaign = obj({"campaignId": UUID, "purpose": TEXT, "sourceBasis": array(ref("Source"), minItems=1),
                    "seed": SEED, "applicableIdentity": IDENTITY, "liveEnabled": BOOL, "budgetPolicy": ref("Policy"),
                    "resources": obj({k: {"type": "integer", "const": v} for k, v in DEFAULT_RESOURCES.items()}),
                    "models": obj({"A": ref("Model"), "B": ref("Model"), "audit": obj({"enabled": {"const": False},
                        "alias": NULL, "family": NULL, "permissionVersion": {"const": "reserved-1"}, "outputSchemaVersion": NULL})}),
                    "domainVersion": {"const": "lab-domain-1"}, "checkRegistryHash": HASH, "candidateId": HASH,
                    "schedule": obj({"kind": {"const": "codex-heartbeat"}, "enabled": BOOL,
                        "intervalMinutes": {"const": 30}, "timezone": {"const": "Asia/Shanghai"},
                        "automationId": {"type": ["null", "string"]}, "registrationReceiptId": {"anyOf": [UUID, NULL]},
                        "maxBatches": {"const": 1}, "maxCases": {"const": 20}})})
    scenario = obj({**context, "caseId": UUID, "templateId": {"enum": ["legacy-electric", "legacy-combustion",
                    "extended-electric", "extended-combustion", "d1", "d2"]}})
    challenge_item = obj({k: v for k, v in context.items() if k not in {"campaignId", "seed", "purpose", "sourceBasis"}} | {
        "challengeId": UUID, "rationale": TEXT})
    # Optional only for legacy/extended compatibility. Dynamic challenges must
    # select d1/d2 explicitly; contracts.parse enforces the mode binding.
    challenge_item['properties']['templateId'] = scenario['properties']['templateId']
    challenge = obj({"campaignId": UUID, "batchNo": COUNT, "role": {"const": "B"}, "seed": SEED,
                     "purpose": TEXT, "sourceBasis": array(ref("Source"), minItems=1),
                     "challenges": array(challenge_item, maxItems=20)})
    assessment = obj({"campaignId": UUID, "batchNo": COUNT, "role": {"enum": ["A", "B"]},
                      "stage": {"const": "assessment"}, "inputBundleHash": HASH,
                      "findings": array(obj({"caseId": UUID, "checkId": {"enum": CHECKS}, "claim": TEXT,
                          "artifactRefs": array(ref("ArtifactRef")),
                          "disposition": {"enum": ["agree", "disagree", "insufficient_evidence"]}})),
                      "disagreements": array(TEXT), "nextSuggestions": array(TEXT)})
    record = obj({"campaignId": UUID, "caseId": UUID, "jobId": UUID, "attemptId": UUID, "candidateId": HASH,
                  "inputHash": HASH, "binaryHash": HASH, "modelMode": MODE, "powertrain": POWER,
                  "applicableIdentity": IDENTITY, "executionStatus": {"enum": ["succeeded", "failed", "cancelled", "interrupted"]},
                  "recordingStatus": {"enum": ["complete", "partial", "failed"]},
                  "qualityResults": array(ref("CheckResult")), "scientificStatus": {"const": "unvalidated"},
                  "sourceBasis": array(ref("Source"), minItems=1),
                  "parameterSnapshot": context["parameters"], "artifacts": array(ref("Artifact")),
                  "modelCallIds": array(UUID, uniqueItems=True), "startedAt": TIME, "finishedAt": TIME,
                  "error": {"anyOf": [ref("Error"), NULL]}})
    result = {}
    prototype = obj({"schemaVersion": {"const": "prototype-scenario-1"}, "campaignId": UUID,
                     "caseId": UUID, "seed": SEED, "purpose": TEXT,
                     "prototypeConfig": {"type": "string", "pattern": "^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$",
                                         "maxLength": 256},
                     "prototypeConfigSha256": HASH,
                     "checks": {"type": "array", "items": {"enum": PROTOTYPE_CHECKS},
                                "prefixItems": [{"const": value} for value in PROTOTYPE_CHECKS],
                                "minItems": 3, "maxItems": 3, "uniqueItems": True}})
    prototype_study = obj({
        "schemaVersion": {"const": "prototype-study-scenario-1"},
        "campaignId": UUID,
        "caseId": UUID,
        "purpose": TEXT,
        "study": {"type": "string", "pattern": "^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$",
                  "maxLength": 256},
        "studySha256": HASH,
        "checks": {
            "type": "array",
            "items": {"enum": ["study.manifest", "study.cases", "native.replay"]},
            "prefixItems": [
                {"const": "study.manifest"},
                {"const": "study.cases"},
                {"const": "native.replay"},
            ],
            "minItems": 3,
            "maxItems": 3,
            "uniqueItems": True,
        },
    })
    for kind, body in {"campaign-1": campaign, "scenario-1": scenario, "challenge-1": challenge,
                       "assessment-1": assessment, "record-1": record,
                       "prototype-scenario-1": prototype,
                       "prototype-study-scenario-1": prototype_study}.items():
        body["properties"]["schemaVersion"] = {"const": kind}
        if "schemaVersion" not in body["required"]:
            body["required"].append("schemaVersion")
        if kind in {"prototype-scenario-1", "prototype-study-scenario-1"}:
            result[kind] = {"$schema": "https://json-schema.org/draft/2020-12/schema",
                            "$id": f"urn:vehicle:lab:{kind}", **body}
            continue
        result[kind] = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": f"urn:vehicle:lab:{kind}",
                        **body, "$defs": definitions()}
    return result


def main() -> None:
    root = Path(__file__).parent / "schemas"
    root.mkdir(exist_ok=True)
    for kind, body in schemas().items():
        (root / f"{kind}.json").write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
