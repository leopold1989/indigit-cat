import hashlib
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from . import prototype_backend as backend
from . import prototype_study
from .errors import LabError
from .files import seal, sha256
from .json_types import JsonObject
from .store import Store
from .store_types import Lease


def _check(check_id: str, refs: list[JsonObject],
           reference: str = backend.SCENARIO_KIND) -> JsonObject:
    return {"checkId": check_id, "version": 1,
            "methodHash": hashlib.sha256(check_id.encode()).hexdigest(), "status": "pass",
            "reason": "verified by fixed native manifest/hash/replay",
            "quantities": [], "normalizedError": 0.0, "scale": 1.0,
            "absoluteTolerance": 0.0, "threshold": 0.0,
            "frozenReference": reference, "artifactRefs": refs}


def artifact_rows(folder: Path, job_id: str, attempt: str, computed_by: JsonObject) -> list[JsonObject]:
    result: list[JsonObject] = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.is_symlink() or path.suffix == ".partial":
            continue
        relative = path.relative_to(folder).as_posix()
        media = "text/csv" if path.suffix == ".csv" else "application/json" if path.suffix == ".json" else "text/plain"
        result.append({"artifactId": str(uuid4()), "jobId": job_id, "attemptId": attempt,
                       "kind": relative, "relativeName": relative, "bytes": path.stat().st_size,
                       "sha256": sha256(path), "complete": True, "mediaType": media,
                       "createdAt": backend._utc(), "computedBy": computed_by})
    return result


def _record(data, started: str, attempt, runner, summary, artifacts) -> JsonObject:
    from .candidate import CLI_SHA256
    refs = [{"artifactId": item["artifactId"], "sha256": item["sha256"]} for item in artifacts]
    return {"schemaVersion": "prototype-record-1", "campaignId": data["campaignId"],
            "caseId": data["caseId"], "jobId": data["jobId"], "attemptId": attempt,
            "candidateId": runner.candidate.digest, "inputHash": data["inputHash"],
            "binaryHash": CLI_SHA256, "executionStatus": "succeeded",
            "recordingStatus": "complete", "scientificStatus": "unvalidated",
            "scientificAcceptance": "EXCLUDED", "sourceBasis": [{"sourceId": "assumed-teaching",
                "reference": "prototype CLI config", "provenance": "assumed"}],
            "prototypeConfigSha256": summary["configSha256"],
            "prototypeDefinitionSha256": summary["definitionSha256"],
            "manifestSha256": summary["manifestSha256"], "csvSha256": summary["csvSha256"],
            "nativeReplayExitCode": summary["replayExitCode"], "rows": summary["rows"],
            "qualityResults": [_check(check, refs) for check in backend.CHECKS],
            "artifacts": artifacts, "modelCallIds": [], "startedAt": started,
            "finishedAt": backend._utc(), "error": None}


def _study_record(data, started: str, attempt, runner, summary, artifacts) -> JsonObject:
    from .candidate import CLI_SHA256
    refs = [{"artifactId": item["artifactId"], "sha256": item["sha256"]} for item in artifacts]
    return {
        "schemaVersion": "prototype-study-record-1",
        "campaignId": data["campaignId"],
        "caseId": data["caseId"],
        "jobId": data["jobId"],
        "attemptId": attempt,
        "candidateId": runner.candidate.digest,
        "inputHash": data["inputHash"],
        "binaryHash": CLI_SHA256,
        "executionStatus": "succeeded",
        "recordingStatus": "complete",
        "scientificStatus": "unvalidated",
        "scientificAcceptance": "EXCLUDED",
        "sourceBasis": [{
            "sourceId": "assumed-teaching",
            "reference": "prototype CLI study",
            "provenance": "assumed",
        }],
        "studyConfigSha256": summary["studyConfigSha256"],
        "studyManifestSha256": summary["studyManifestSha256"],
        "studyIndexSha256": summary["studyIndexSha256"],
        "caseCount": summary["caseCount"],
        "nativeReplayExitCodes": summary["replayExitCodes"],
        "qualityResults": [
            _check(check, refs, prototype_study.STUDY_SCENARIO_KIND)
            for check in prototype_study.STUDY_CHECKS
        ],
        "artifacts": artifacts,
        "modelCallIds": [],
        "startedAt": started,
        "finishedAt": backend._utc(),
        "error": None,
    }


@dataclass(frozen=True, slots=True)
class Publication:
    store: Store
    lease: Lease
    attempt_id: str
    folder: Path
    record: JsonObject
    required_files: tuple[tuple[str, str], ...]


def publish_record(publication: Publication) -> str:
    store = publication.store
    lease = publication.lease
    attempt_id = publication.attempt_id
    folder = publication.folder
    record = publication.record
    raw = backend.canonical(record)
    if not record["artifacts"] or not all(item["complete"] for item in record["artifacts"]):
        raise LabError("recording_failed", "prototype record lacks complete artifacts")
    computed_by = {"candidateId": record["candidateId"], "binaryHash": record["binaryHash"],
                   "inputHash": record["inputHash"]}
    for item in record["artifacts"]:
        path = folder / item["relativeName"]
        backend._require(path.resolve().is_relative_to(folder.resolve()) and not path.is_symlink() and
                         path.stat().st_size == item["bytes"] and sha256(path) == item["sha256"],
                         "artifact_corrupt", "prototype artifact identity differs")
        backend._require(item["jobId"] == record["jobId"] and item["attemptId"] == attempt_id and
                         item["computedBy"] == computed_by,
                         "artifact_corrupt", "prototype artifact ownership differs")
    for relative, expected in publication.required_files:
        path = folder / relative
        backend._require(
            path.resolve().is_relative_to(folder.resolve())
            and not path.is_symlink()
            and sha256(path) == expected,
            "artifact_corrupt",
            f"prototype required artifact differs: {relative}",
        )
    seal(folder / "record.json", raw)
    with store.connect(transaction=True) as db:
        store._fence(db, lease, time.time())
        attempt = db.execute("SELECT * FROM attempts WHERE attemptId=?", (attempt_id,)).fetchone()
        job = db.execute("SELECT * FROM jobs WHERE jobId=?", (record["jobId"],)).fetchone()
        campaign = store._campaign(db, record["campaignId"])
        backend._require(attempt is not None and attempt["state"] == "running" and
                         attempt["ownerId"] == lease.owner_id and attempt["fence"] == lease.fence and
                         job is not None and job["inputHash"] == record["inputHash"] and
                         campaign["candidateId"] == record["candidateId"],
                         "recording_failed", "prototype record ownership/identity differs")
        state = "cancelled" if job["cancelRequested"] or campaign["cancelRequested"] else "succeeded"
        if state == "succeeded":
            store._runnable(campaign)
            for item in record["artifacts"]:
                db.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)",
                           (item["artifactId"], attempt_id, item["relativeName"], item["sha256"],
                            item["bytes"], 1, item["kind"]))
        record_hash = hashlib.sha256(raw).hexdigest()
        db.execute("UPDATE jobs SET state=?,recordHash=? WHERE jobId=?",
                   (state, record_hash if state == "succeeded" else None, record["jobId"]))
        db.execute("UPDATE attempts SET state=? WHERE attemptId=?", (state, attempt_id))
        store._event(db, record["jobId"], "published" if state == "succeeded" else "cancel_confirmed",
                     {"recordHash": record_hash, "schemaVersion": record["schemaVersion"]})
        return state


def publish_prototype(store, lease, attempt_id: str, folder: Path, record: JsonObject) -> str:
    return publish_record(Publication(
        store,
        lease,
        attempt_id,
        folder,
        record,
        (
            ("trajectory.csv", record["csvSha256"]),
            ("trajectory.csv.manifest.json", record["manifestSha256"]),
        ),
    ))


def run_prototype(runner, data, folder: Path, attempt: str) -> str:
    started = backend._utc()
    scenario = backend.parse_scenario(data["inputJson"])
    from .candidate import CLI_SHA256
    capability = backend.preflight(runner.candidate.cli, CLI_SHA256)
    seal(folder / "prototype-capability.json", backend.canonical(capability))
    prepared = backend.materialize(scenario, folder)
    solve = runner.execute([str(runner.candidate.cli), "--model", "prototype",
                            "--prototype-config", str(prepared.config),
                            "--output", str(folder / "trajectory.csv")],
                           folder, "solve", attempt, data["jobId"])
    if solve["nativeExitCode"] != 0:
        raise LabError("solver_failed", f"native prototype CLI exit {solve['nativeExitCode']}")
    replay = runner.execute([str(runner.candidate.cli), "--replay",
                             str(folder / "trajectory.csv.manifest.json")],
                            folder, "replay", attempt, data["jobId"])
    summary = backend.validate_output(scenario, prepared, folder, replay["nativeExitCode"])
    computed_by = {"candidateId": runner.candidate.digest, "binaryHash": CLI_SHA256,
                   "inputHash": data["inputHash"]}
    artifacts = artifact_rows(folder, data["jobId"], attempt, computed_by)
    record = _record(data, started, attempt, runner, summary, artifacts)
    return publish_prototype(runner.store, runner.lease, attempt, folder, record)


def run_study(runner, data, folder: Path, attempt: str) -> str:
    started = backend._utc()
    scenario = prototype_study.parse_scenario(data["inputJson"])
    from .candidate import CLI_SHA256
    capability = prototype_study.preflight(runner.candidate.cli, CLI_SHA256)
    seal(folder / "prototype-study-capability.json", backend.canonical(capability))

    def run(argv: list[str], cwd: Path, label: str) -> int:
        receipt = runner.execute(argv, cwd, label, attempt, data["jobId"])
        return receipt["nativeExitCode"]

    summary = prototype_study.execute(
        scenario,
        folder,
        runner.candidate.cli,
        CLI_SHA256,
        run,
    )
    computed_by = {
        "candidateId": runner.candidate.digest,
        "binaryHash": CLI_SHA256,
        "inputHash": data["inputHash"],
    }
    artifacts = artifact_rows(folder, data["jobId"], attempt, computed_by)
    record = _study_record(data, started, attempt, runner, summary, artifacts)
    return publish_record(Publication(
        runner.store,
        runner.lease,
        attempt,
        folder,
        record,
        (
            ("study/study.manifest.json", summary["studyManifestSha256"]),
            ("study/study-index.csv", summary["studyIndexSha256"]),
        ),
    ))


def run_prototype_job(runner, data, folder: Path, attempt: str) -> str:
    schema = backend.decode(data["inputJson"]).get("schemaVersion")
    match schema:  # noqa: MATCH_OK
        case backend.SCENARIO_KIND:
            return run_prototype(runner, data, folder, attempt)
        case prototype_study.STUDY_SCENARIO_KIND:
            return run_study(runner, data, folder, attempt)
        case _:
            raise LabError("version_unsupported", str(schema))
