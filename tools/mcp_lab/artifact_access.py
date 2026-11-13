import base64
import json
from pathlib import Path

from .errors import LabError
from .files import sha256
from .json_types import JsonObject
from .runtime_store import job
from .store import Store


def published(store: Store, job_id: str) -> tuple[JsonObject, JsonObject, Path]:
    data = job(store, job_id)
    if data["state"] != "succeeded" or not data["recordHash"]:
        raise LabError("recording_failed", "job has no published complete record")
    folder = store.path.parent / "cases" / data["caseId"] / data["activeAttemptId"]
    path = folder / ("replay-result.json" if data["operation"] == "replay_case" else "record.json")
    if sha256(path) != data["recordHash"]:
        raise LabError("artifact_corrupt", "published record hash differs")
    return data, json.loads(path.read_bytes()), folder


def get_job(store: Store, job_id: str) -> JsonObject:
    data = job(store, job_id)
    record = published(store, job_id)[1] if data["state"] == "succeeded" else None
    error = None
    if data["activeAttemptId"]:
        with store.connect() as db:
            attempt = db.execute("SELECT errorJson FROM attempts WHERE attemptId=?", (data["activeAttemptId"],)).fetchone()
        error = json.loads(attempt[0]) if attempt[0] else None
    if error is not None:
        error = {"code": error["code"], "message": error["message"], "campaignId": data["campaignId"], "jobId": job_id,
                 "stage": "solver", "simTimeS": None, "retryable": False, "evidenceRefs": [],
                 "details": {"field": None, "nativeExitCode": None, "reason": error["message"]}}
    return {"campaignId": data["campaignId"], "jobId": job_id, "requestHash": data["inputHash"],
            "executionStatus": data["state"], "recordingStatus": "complete" if record else "partial" if data["activeAttemptId"] else "not_started",
            "qualityResults": record.get("qualityResults", []) if record else [], "scientificStatus": "unvalidated",
            "stage": "terminal" if data["state"] in {"succeeded", "failed", "cancelled", "interrupted"} else data["state"],
            "attemptId": data["activeAttemptId"], "cancelRequested": bool(data["cancelRequested"]),
            "reason": error["message"] if error else None, "error": error,
            "artifactIds": [a["artifactId"] for a in record["artifacts"]] if record else []}


def get_artifact(store: Store, job_id: str, artifact_id: str, offset: int, limit: int) -> JsonObject:
    if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 65536:
        raise LabError("domain_invalid", "artifact page requires integer offset>=0 and limit 1..65536")
    data, record, folder = published(store, job_id)
    artifact = next((a for a in record["artifacts"] if a["artifactId"] == artifact_id), None)
    if artifact is None:
        raise LabError("auth_forbidden", "artifact unavailable")
    path = folder / artifact["relativeName"]
    if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise LabError("path_forbidden", "artifact escaped owned attempt")
    if path.stat().st_size != artifact["bytes"] or sha256(path) != artifact["sha256"]:
        raise LabError("artifact_corrupt", "sealed artifact differs from publication")
    if offset > artifact["bytes"]:
        raise LabError("domain_invalid", "artifact offset exceeds size")
    with path.open("rb") as stream:
        stream.seek(offset)
        content = stream.read(limit)
    next_offset = offset + len(content)
    return {"campaignId": data["campaignId"], "jobId": job_id, "requestHash": data["inputHash"],
            "artifactId": artifact_id, "data": base64.b64encode(content).decode("ascii"), "offset": offset,
            "nextOffset": next_offset if next_offset < artifact["bytes"] else None, "totalBytes": artifact["bytes"],
            "sha256": artifact["sha256"], "complete": True, "mediaType": artifact["mediaType"]}
