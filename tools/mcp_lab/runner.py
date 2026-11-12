import json
import threading
import time
from pathlib import Path

from .candidate import CLI_SHA256, ROOT, Candidate
from .contracts import canonical
from .errors import LabError
from .files import seal, sha256
from .json_types import JsonObject
from .native_process import run_managed
from .oracles import evaluate
from .recording import read_recording
from .runtime_store import attempt_job, bind_process, fail_attempt, job
from .store import Store
from .store_types import Lease, uid, utc

OPTIONS = {"massKg": "--mass-kg", "dragAreaM2": "--drag-area-m2", "rollingCoefficient": "--rolling-coefficient",
    "frictionCoefficient": "--friction-coefficient", "initialSpeedMps": "--initial-speed", "durationS": "--duration",
    "stepS": "--step-s", "throttle": "--throttle", "brake": "--brake", "windMps": "--wind",
    "roadGrade": "--road-grade", "airDensityKgM3": "--air-density-kg-m3", "ambientTemperatureK": "--ambient-k", "accessoryPowerW": "--accessory"}


class Runner:
    def __init__(self, store: Store, campaign_id: str, candidate: Candidate, lease: Lease, stop: threading.Event | None = None):
        self.store, self.campaign_id, self.candidate, self.lease = store, campaign_id, candidate, lease
        self.stop = stop or threading.Event()
        self.last_heartbeat = 0.0
        from .work_limits import WorkLimit
        self.work_limit = WorkLimit(store, lease.run_id)

    def tick(self, job_id: str) -> None:
        if self.stop.is_set():
            raise LabError("interrupted", "service stopping; preserve attempt")
        if job(self.store, job_id)["cancelRequested"]:
            raise LabError("cancelled", "persistent job cancellation requested")
        now = time.monotonic()
        if now - self.last_heartbeat >= 5:
            self.store.heartbeat(self.lease)
            self.last_heartbeat = now

    def run_next(self) -> str | None:
        self.store.heartbeat(self.lease)
        attempt = self.store.claim(self.campaign_id, self.lease)
        if attempt is None:
            return None
        data = attempt_job(self.store, attempt)
        folder = (self.store.path.parent / "cases" / data["caseId"] / attempt).resolve()
        folder.mkdir(parents=True, exist_ok=False)
        started = utc()
        try:
            self.candidate.check_binary()
            if data["operation"] == "replay_case":
                from .replay import run_replay
                return run_replay(self, data, folder, attempt)
            scenario = json.loads(data["inputJson"])
            from .batch_origins import origin_for
            generation_origin = origin_for(self.store, data['caseId'])
            if generation_origin:
                seal(folder / 'generation-origin.json', canonical(generation_origin))
            seal(folder / "scenario.json", data["inputJson"])
            seal(folder / "candidate.json", self.candidate.identity)
            if scenario.get("schemaVersion") in {
                "prototype-scenario-1",
                "prototype-study-scenario-1",
            }:
                from .prototype_jobs import run_prototype_job
                return run_prototype_job(self, data, folder, attempt)
            from .oracle_methods import registry
            seal(folder / "oracle-methods.json", canonical(registry()))
            params = {k: p["value"] for k, p in scenario["parameters"].items()}
            csv_path = folder / "trajectory.csv"
            if scenario["modelMode"] == "dynamic":
                template = ROOT / "tests/data" / f"dynamic-{scenario['templateId']}.json"
                dynamic = json.loads(template.read_bytes())
                dynamic["chassis"]["base"].update(durationS=params["durationS"], stepS=params["stepS"])
                seal(folder / "template.json", template.read_bytes())
                seal(folder / "input.json", canonical(dynamic))
                argv = [str(self.candidate.cli), "--model", "dynamic", "--dynamic-config", str(folder / "input.json")]
            else:
                argv = [str(self.candidate.cli), "--model", scenario["modelMode"], "--powertrain", scenario["powertrain"], "--wheel-radius-m", ".32"]
                for name, option in OPTIONS.items():
                    if name in params:
                        argv += [option, format(params[name], ".17g")]
            argv += ["--output", str(csv_path)]
            receipt = self.execute(argv, folder, "solve", attempt, data["jobId"])
            if receipt["nativeExitCode"] != 0:
                raise LabError("solver_failed", f"native CLI exit {receipt['nativeExitCode']}")
            recording = read_recording(csv_path, scenario)
            replay = self.execute([str(self.candidate.cli), "--replay", str(csv_path) + ".manifest.json"], folder, "replay", attempt, data["jobId"])
            if replay["nativeExitCode"] != 0:
                raise LabError("replay_mismatch", f"native replay exit {replay['nativeExitCode']}")
            checks = evaluate(recording, scenario)
            seal(folder / "frozen-options.json", canonical(recording.manifest["options"]))
            seal(folder / "checks.json", canonical(checks))
            artifacts = []
            for path in sorted(folder.iterdir()):
                if path.is_file() and not path.name.endswith(".partial"):
                    artifacts.append({"artifactId": uid(), "jobId": data["jobId"], "attemptId": attempt, "kind": path.name,
                        "relativeName": path.name, "bytes": path.stat().st_size, "sha256": sha256(path), "complete": True,
                        "mediaType": "text/csv" if path.suffix == ".csv" else "application/json" if path.suffix == ".json" else "text/plain",
                        "createdAt": utc(), "computedBy": {"candidateId": self.candidate.digest, "binaryHash": CLI_SHA256, "inputHash": data["inputHash"]}})
            record = {"schemaVersion": "record-1", "campaignId": self.campaign_id, "caseId": data["caseId"], "jobId": data["jobId"],
                "attemptId": attempt, "candidateId": self.candidate.digest, "inputHash": data["inputHash"], "binaryHash": CLI_SHA256,
                "modelMode": scenario["modelMode"], "powertrain": scenario["powertrain"], "applicableIdentity": scenario["applicableIdentity"],
                "executionStatus": "succeeded", "recordingStatus": "complete", "qualityResults": checks,
                "scientificStatus": "unvalidated", "sourceBasis": scenario["sourceBasis"], "parameterSnapshot": scenario["parameters"],
                "artifacts": artifacts, "modelCallIds": generation_origin['modelCallIds'] if generation_origin else [],
                "startedAt": started, "finishedAt": utc(), "error": None}
            document = self.store.parse(canonical(record), "record-1", input_hash=data["inputHash"])
            seal(folder / "record.json", document.canonical)
            return self.store.publish(attempt, self.lease, document)
        except (LabError, OSError, ValueError) as error:
            failure = error if isinstance(error, LabError) else LabError("recording_failed", str(error))
            seal(folder / "failure.json", canonical({"code": failure.code, "message": failure.message,
                 "attemptId": attempt, "jobId": data["jobId"], "scientificStatus": "unvalidated"}))
            return fail_attempt(self.store, self.lease, attempt, failure)

    def execute(self, argv: list[str], folder: Path, label: str, attempt: str, job_id: str) -> JsonObject:
        self.candidate.check_binary()
        return run_managed(argv, folder, label, lambda identity: bind_process(self.store, self.lease, attempt, identity),
                           lambda: self.tick(job_id), campaign_root=self.store.path.parent)
